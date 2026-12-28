"""Runs the real supervisor against a scripted `claude`. No model calls. `python3 -m unittest` in this directory."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import harness_loop
from harness_loop import Loop, limit_until

FAKE = r'''#!/usr/bin/env python3
import json, os, pathlib, sys, time
root = pathlib.Path(__file__).parent
prompt = sys.stdin.read()
phase = next(k for k, v in {"plan": "단계: 계획", "approve": "단계: 승인", "implement": "단계: 구현", "fix": "단계: 수정", "review": "단계: 독립"}.items() if v in prompt)
queue = root / "script.json"
steps = json.loads(queue.read_text())
step = steps.pop(0)
queue.write_text(json.dumps(steps))
with open(root / "calls.jsonl", "a") as calls:
    calls.write(json.dumps({"phase": phase, "argv": sys.argv[1:], "token": "GH_TOKEN" in os.environ, "prompt": prompt}) + "\n")
assert step["phase"] == phase, (step["phase"], phase)
for name, text in step.get("write", {}).items():
    pathlib.Path(name).write_text(text)
time.sleep(step.get("sleep", 0))
if "limits" in step:
    print(json.dumps({"type": "rate_limit_event", "rate_limit_info": step["limits"]}))
if "answer" in step:
    print(json.dumps({"type": "result", "is_error": False, "structured_output": step["answer"]}))
elif "error" in step:
    print(json.dumps({"type": "result", "is_error": True, "result": step["error"]}))
if step.get("last"):
    (root / "STOP").touch()
'''
CHECK = '#!/bin/sh\n! grep -q BROKEN app.txt || exit 1\necho "$(grep -c test tests.txt) passed"\n'
PLAN = {"has_task": True, "title": "앱 고치기", "problem": "문제", "evidence": "app.txt:1", "change": "변경",
        "acceptance": ["조건"], "files": ["app.txt"], "backlog": ["다음 일"]}


def step(phase, answer=None, **extra):
    answers = {"plan": PLAN, "approve": {"approved": True, "reason": "", "conditions": ["승인 조건"]},
               "implement": {"done": True, "summary": "구현 요약", "unverified": ["임의로 정한 값"]}, "fix": {"done": True, "summary": "", "unverified": []},
               "review": {"blocking": [], "notes": ["리뷰 후보"], "summary": ""}}
    return {"phase": phase, **({} if "error" in extra else {"answer": answer or answers[phase]}), **extra}


class LoopTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.tree = Path(folder.name, "root"), Path(folder.name, "작업 폴더")
        self.root.mkdir()
        self.tree.mkdir()
        for name, text in {"app.txt": "one\n", "tests.txt": "test 1\ntest 2\n", "PRD.md": "요구\n"}.items():
            (self.tree / name).write_text(text)
        self.git("init", "-qb", "loop/demo")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        for name, text in {"claude": FAKE, "check": CHECK}.items():
            (self.root / name).write_text(text)
            (self.root / name).chmod(0o755)
        (self.root / "config.json").write_text(json.dumps({
            "name": "demo", "goal": "목표", "worktree": str(self.tree), "branch": "loop/demo", "claude": str(self.root / "claude"),
            "protected": ["PRD.md"], "context": ["PRD.md"], "checks": [{"name": "unit", "count": r"(\d+) passed"}]}))

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.tree, check=True, capture_output=True, text=True).stdout.strip()

    def go(self, *steps):
        (self.root / "script.json").write_text(json.dumps(steps))
        loop = Loop(self.root)
        with mock.patch.dict(os.environ, {"GH_TOKEN": "x"}):
            loop.loop()
        self.assertEqual(json.loads((self.root / "script.json").read_text()), [], "unused steps")
        return loop

    def calls(self):
        return [json.loads(line) for line in (self.root / "calls.jsonl").read_text().splitlines()]

    def commits(self):
        return int(self.git("rev-list", "--count", "HEAD")) - 1

    def test_reviewed_change_is_committed_and_notes_feed_the_backlog(self):
        loop = self.go(step("plan"), step("approve"), step("implement", write={"app.txt": "two\n", "tests.txt": "test 1\ntest 2\ntest 3\n"}), step("review", last=True))
        self.assertEqual(self.git("show", "HEAD:app.txt"), "two")
        self.assertEqual(self.commits(), 1)
        self.assertEqual(loop.state["floors"], {"unit": 3})
        self.assertEqual(loop.state["backlog"], ["리뷰 후보", "다음 일"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("승인 조건", self.calls()[2]["prompt"])
        self.assertIn("구현 요약", self.calls()[3]["prompt"])
        self.assertIn("임의로 정한 값", self.git("log", "-1", "--format=%B"))

    def test_only_implementation_may_write_and_secrets_are_not_passed(self):
        self.go(step("plan"), step("approve"), step("implement", write={"app.txt": "two\n"}), step("review", last=True))
        for call in self.calls():
            self.assertEqual("Write(./**)" in call["argv"], call["phase"] == "implement", call["phase"])
            self.assertIn("dontAsk", call["argv"])
            self.assertFalse(call["token"])

    def test_one_fix_then_commit(self):
        self.go(step("plan"), step("approve"), step("implement", write={"app.txt": "BROKEN\n"}),
                step("fix", write={"app.txt": "two\n"}), step("review", last=True))
        self.assertEqual(self.commits(), 1)

    def test_second_failure_discards_the_change_and_keeps_a_patch(self):
        block = {"blocking": ["권한 노출"], "notes": [], "summary": ""}
        loop = self.go(step("plan"), step("approve"), step("implement", write={"app.txt": "two\n", "new.txt": "x"}), step("review", block),
                       step("fix", write={"app.txt": "three\n"}), step("review", block, last=True))
        self.assertEqual(self.commits(), 0)
        self.assertEqual((self.tree / "app.txt").read_text(), "one\n")
        self.assertFalse((self.tree / "new.txt").exists())
        self.assertIn("three", (self.root / "cycles/001/discarded.patch").read_text())
        self.assertEqual(loop.history()[-1]["result"], "discarded")

    def test_fewer_passing_tests_or_protected_edits_never_reach_review(self):
        for change in ({"tests.txt": "test 1\n"}, {"PRD.md": "쉬운 요구\n"}):
            with self.subTest(change):
                self.go(step("plan"), step("approve"), step("implement", write=change), step("fix", last=True))
                self.assertEqual(self.commits(), 0)
                (self.root / "STOP").unlink()

    def test_rejected_plan_is_not_implemented(self):
        loop = self.go(step("plan"), step("approve", {"approved": False, "reason": "범위 초과", "conditions": []}, last=True))
        self.assertEqual((loop.history()[-1]["result"], self.commits()), ("rejected", 0))

    def test_usage_limit_waits_for_the_reset_and_retries_the_phase(self):
        reset = time.time() + 1
        limits = {"status": "rejected", "resetsAt": reset, "unifiedWindows": {}}
        with mock.patch.object(harness_loop, "MIN", 0.5):
            self.git("status")
            loop = Loop(self.root)
            loop.config["phase_timeout_min"] = 60
            (self.root / "script.json").write_text(json.dumps([
                step("plan", error="You've hit your limit", limits=limits),
                step("plan"), step("approve"), step("implement", write={"app.txt": "two\n"}), step("review", last=True)]))
            loop.save(started=time.time(), deadline=time.time() + 600, failures=0)
            loop.loop()
        self.assertGreater(time.time(), reset)
        self.assertEqual(self.commits(), 1)

    def test_interrupted_run_recovers_from_a_clean_tree(self):
        loop = Loop(self.root)
        loop.save(cycle=4, phase="implement", plan=PLAN, started=time.time(), deadline=time.time() + 600, floors={"unit": 2})
        (self.tree / "app.txt").write_text("half\n")
        loop = self.go(step("plan"), step("approve"), step("implement", write={"app.txt": "two\n"}), step("review", last=True))
        self.assertIn("half", (self.root / "cycles/004/discarded.patch").read_text())
        self.assertEqual([h["result"] for h in loop.history()], ["interrupted", "committed"])

    def test_foreign_changes_or_wrong_branch_stop_the_loop_untouched(self):
        (self.tree / "app.txt").write_text("user edit\n")
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertEqual((self.tree / "app.txt").read_text(), "user edit\n")
        self.git("checkout", "-qfb", "other")
        with self.assertRaises(RuntimeError):
            self.go()

    def test_stop_during_a_phase_kills_it_quickly(self):
        (self.root / "script.json").write_text(json.dumps([step("plan", sleep=60)]))
        process = subprocess.Popen([sys.executable, harness_loop.__file__, "run", str(self.root)], stdout=subprocess.DEVNULL)
        while not (self.root / "calls.jsonl").exists():
            time.sleep(0.1)
        second = subprocess.run([sys.executable, harness_loop.__file__, "run", str(self.root)], capture_output=True, text=True)
        self.assertIn("already running", second.stderr)
        (self.root / "STOP").touch()
        self.assertEqual(process.wait(timeout=10), 0)

    def test_deadline_ends_the_run(self):
        loop = Loop(self.root)
        loop.save(cycle=0, phase="idle", started=0, deadline=time.time() + 1.5, floors={"unit": 2})
        loop = self.go(step("plan", {**PLAN, "has_task": False}, sleep=2))
        self.assertIn("기한 종료", loop.state["status"])


class LimitTest(unittest.TestCase):
    def test_windows_are_compared_with_their_caps(self):
        caps = {"five_hour": 0.9, "seven_day": 0.8}
        def info(session, week, status="allowed"):
            return {"status": status, "resetsAt": 200, "unifiedWindows": {
                "five_hour": {"utilization": session, "resetsAt": 200, "status": "allowed"},
                "seven_day": {"utilization": week, "resetsAt": 900, "status": "allowed"}}}
        self.assertIsNone(limit_until(info(0.89, 0.79), caps, 100))
        self.assertEqual(limit_until(info(0.9, 0.1), caps, 100), 200)
        self.assertEqual(limit_until(info(0.9, 0.8), caps, 100), 900)
        self.assertIsNone(limit_until(info(1.0, 0.1), caps, 300))
        self.assertEqual(limit_until(info(0.1, 0.1, "rejected"), caps, 100), 200)
        self.assertIsNone(limit_until({}, caps, 100))


if __name__ == "__main__":
    unittest.main()
