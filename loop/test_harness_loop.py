"""Runs the real supervisor against scripted `claude`, `omp` and `codex`. No model calls. `python3 -m unittest` in this directory."""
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
phase = next(k for k, v in {"plan": "단계: 계획", "approve": "단계: 승인", "tests": "단계: 회귀", "implement": "단계: 구현", "integrate": "단계: 통합", "fix": "단계: 수정", "review": "단계: 독립", "judge": "단계: 최종"}.items() if v in prompt)
cli = pathlib.Path(__file__).name
if cli == "omp" and (root / "omp-down").exists():
    sys.exit("usage limit")
queue = root / "script.json"
steps = json.loads(queue.read_text())
step = steps.pop(0)
queue.write_text(json.dumps(steps))
with open(root / "calls.jsonl", "a") as calls:
    calls.write(json.dumps({"phase": phase, "cli": cli, "argv": sys.argv[1:], "token": "GH_TOKEN" in os.environ, "prompt": prompt}) + "\n")
assert step["phase"] == phase, (step["phase"], phase)
for name, text in step.get("write", {}).items():
    pathlib.Path(name).write_text(text)
time.sleep(step.get("sleep", 0))
if "limits" in step:
    print(json.dumps({"type": "rate_limit_event", "rate_limit_info": step["limits"]}))
if "answer" in step and cli == "omp":
    print(json.dumps({"type": "tool_execution_end", "toolName": "yield", "isError": False, "result": {"details": {"data": step["answer"]}}}))
elif "answer" in step and cli == "codex":
    pathlib.Path(sys.argv[sys.argv.index("-o") + 1]).write_text(json.dumps(step["answer"]))
elif "answer" in step:
    print(json.dumps({"type": "result", "is_error": False, "structured_output": step["answer"]}))
elif "error" in step and cli == "codex":
    print(json.dumps({"type": "turn.failed", "error": {"message": step["error"]}}))
    sys.exit(1)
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
               "tests": {"files": [], "summary": ""}, "judge": {"score": 95, "problems": [], "reason": ""},
               "implement": {"done": True, "summary": "구현 요약", "unverified": []}, "fix": {"done": True, "summary": "", "unverified": []},
               "integrate": {"done": True, "summary": "", "unverified": ["임의로 정한 값"]},
               "review": {"blocking": [], "notes": ["리뷰 후보"], "summary": ""}}
    return {"phase": phase, **({} if "error" in extra else {"answer": answer or answers[phase]}), **extra}


def begin(write, tests=()):
    """Everything up to the first integration."""
    files = {"files": [{"path": p, "content": c} for p, c in tests], "summary": ""}
    return [step("plan"), step("approve"), step("tests", files), step("implement", write=write), step("integrate")]


def end():
    return [step("review"), step("judge", last=True)]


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
        for name, text in {"claude": FAKE, "omp": FAKE, "codex": FAKE, "check": CHECK}.items():
            (self.root / name).write_text(text)
            (self.root / name).chmod(0o755)
        (self.root / "config.json").write_text(json.dumps({
            "name": "demo", "goal": "목표", "worktree": str(self.tree), "branch": "loop/demo", "claude": str(self.root / "claude"),
            "omp": str(self.root / "omp"), "codex": str(self.root / "codex"), "test_dirs": {"cases": "unit"},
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
        loop = self.go(*begin({"app.txt": "two\n", "tests.txt": "test 1\ntest 2\ntest 3\n"}), *end())
        self.assertEqual(self.git("show", "HEAD:app.txt"), "two")
        self.assertEqual(self.commits(), 1)
        self.assertEqual(loop.state["floors"], {"unit": 3})
        self.assertEqual(loop.state["backlog"], ["리뷰 후보", "다음 일"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("승인 조건", self.calls()[3]["prompt"])
        self.assertIn("구현 요약", self.calls()[5]["prompt"])
        self.assertIn("임의로 정한 값", self.git("log", "-1", "--format=%B"))

    def test_only_implementation_may_write_and_secrets_are_not_passed(self):
        self.go(*begin({"app.txt": "two\n"}), *end())
        for call in self.calls():
            self.assertEqual("Write(./**)" in call["argv"], call["phase"] in ("implement", "integrate"), call["phase"])
            self.assertEqual(call["cli"], "omp" if call["phase"] in ("plan", "tests", "judge") else "claude")
            if call["cli"] == "omp":
                self.assertEqual(call["argv"][call["argv"].index("--tools") + 1], "read,grep,glob")
            else:
                self.assertIn("dontAsk", call["argv"])
            self.assertFalse(call["token"])

    def test_unavailable_astra_is_replaced_and_retried_after_the_cooldown(self):
        (self.root / "omp-down").touch()
        loop = self.go(*begin({"app.txt": "two\n"}), *end())
        self.assertEqual({call["cli"] for call in self.calls()}, {"claude"})
        self.assertIn("codex 쉬는 중", loop.report())
        (self.root / "omp-down").unlink()
        (self.root / "STOP").unlink()
        loop.save(held={})
        self.go(*begin({"app.txt": "three\n"}), *end())
        self.assertEqual(self.calls()[-1]["cli"], "omp")

    def test_codex_caps_hand_over_and_unknown_usage_does_not(self):
        config = json.loads((self.root / "config.json").read_text())
        def usage(session, week):
            later = (time.time() + 600) * 1000
            return json.dumps({"session": {"usedPercent": session, "resetsAt": later}, "weekly": {"usedPercent": week, "resetsAt": later}})
        for spent, cli in ((usage(0, 80), "claude"), (usage(90, 0), "claude"), (usage(89, 79), "omp"), ("null", "omp"), ("", "omp")):
            with self.subTest(spent):
                (self.root / "config.json").write_text(json.dumps({**config, "codex_usage": ["echo", spent]}))
                self.go(step("plan"), step("approve", {"approved": False, "reason": "", "conditions": []}, last=True))
                self.assertEqual(self.calls()[-2]["cli"], cli)
                (self.root / "STOP").unlink()

    def test_codex_takes_over_every_claude_phase_at_the_limit(self):
        limits = {"status": "rejected", "resetsAt": time.time() + 600, "unifiedWindows": {}}
        steps = begin({"app.txt": "two\n"})
        self.go(steps[0], step("approve", error="You've hit your limit", limits=limits), *steps[1:], *end())
        self.assertEqual(self.commits(), 1)
        for call in self.calls()[2:]:
            self.assertEqual(call["cli"], "omp" if call["phase"] in ("tests", "judge") else "codex")
            if call["cli"] == "codex":
                sandbox = call["argv"][call["argv"].index("--sandbox") + 1]
                self.assertEqual(sandbox, "workspace-write" if call["phase"] in ("implement", "integrate") else "read-only")

    def test_prepared_tests_run_before_the_change_and_stay_in_test_folders(self):
        (self.tree / "app.txt").write_text("BROKEN\n")
        self.git("commit", "-qam", "defect")
        loop = Loop(self.root)
        loop.save(cycle=0, phase="idle", started=time.time(), deadline=time.time() + 600, floors={"unit": 2})
        self.go(*begin({"app.txt": "two\n"}, [("cases/a.txt", "case")]), *end())
        self.assertEqual(self.git("show", "HEAD:cases/a.txt"), "case")
        self.assertIn('"before_change": "실패"', self.calls()[3]["prompt"])
        (self.root / "STOP").unlink()
        bad = step("tests", {"files": [{"path": "cases/../PRD.md", "content": "x"}], "summary": ""}, last=True)
        loop = self.go(step("plan"), step("approve"), bad)
        self.assertEqual(loop.history()[-1]["result"], "failed")
        self.assertEqual((self.tree / "PRD.md").read_text(), "요구\n")

    def test_low_score_is_revised_once_and_a_failing_score_is_discarded(self):
        low = {"score": 80, "problems": [], "reason": "중복"}
        self.go(*begin({"app.txt": "two\n"}), step("review"), step("judge", low),
                step("fix", write={"app.txt": "three\n"}), step("integrate"), *end())
        self.assertEqual(self.git("show", "HEAD:app.txt"), "three")
        (self.root / "STOP").unlink()
        loop = self.go(*begin({"app.txt": "four\n"}), step("review"), step("judge", {**low, "score": 60}, last=True))
        self.assertIn("ESCALATE", loop.history()[-1]["detail"])
        self.assertEqual((self.tree / "app.txt").read_text(), "three\n")

    def test_goal_can_be_steered_between_cycles(self):
        config = json.loads((self.root / "config.json").read_text())
        steered = json.dumps({**config, "goal": "새 목표", "worktree": "/nonexistent"})
        self.go(step("plan"), step("approve", {"approved": False, "reason": "", "conditions": []}, write={str(self.root / "config.json"): steered}),
                *begin({"app.txt": "two\n"}), *end())
        self.assertNotIn("새 목표", self.calls()[1]["prompt"])
        self.assertIn("새 목표", self.calls()[2]["prompt"])
        self.assertEqual(self.commits(), 1)

    def test_watch_describes_both_clis(self):
        claude = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "읽는 중"}, {"type": "tool_use", "name": "Read", "input": {"file_path": "a"}}]}}
        self.assertEqual(harness_loop.describe(claude), ["  읽는 중", '  > Read {"file_path": "a"}'])
        self.assertEqual(harness_loop.describe({"type": "tool_execution_start", "toolName": "read", "args": {"path": "a"}}), ['  > read {"path": "a"}'])
        self.assertEqual(harness_loop.describe({"type": "user", "message": {"role": "user", "content": "x"}}), [])

    def test_one_fix_then_commit(self):
        self.go(*begin({"app.txt": "BROKEN\n"}), step("fix", write={"app.txt": "two\n"}), step("integrate"), *end())
        self.assertEqual(self.commits(), 1)

    def test_second_failure_discards_the_change_and_keeps_a_patch(self):
        block = {"blocking": ["권한 노출"], "notes": [], "summary": ""}
        loop = self.go(*begin({"app.txt": "two\n", "new.txt": "x"}), step("review", block),
                       step("fix", write={"app.txt": "three\n"}), step("integrate"), step("review", block, last=True))
        self.assertEqual(self.commits(), 0)
        self.assertEqual((self.tree / "app.txt").read_text(), "one\n")
        self.assertFalse((self.tree / "new.txt").exists())
        self.assertIn("three", (self.root / "cycles/001/discarded.patch").read_text())
        self.assertEqual(loop.history()[-1]["result"], "discarded")

    def test_fewer_passing_tests_or_protected_edits_never_reach_review(self):
        for change in ({"tests.txt": "test 1\n"}, {"PRD.md": "쉬운 요구\n"}):
            with self.subTest(change):
                self.go(*begin(change), step("fix"), step("integrate", last=True))
                self.assertEqual(self.commits(), 0)
                (self.root / "STOP").unlink()

    def test_rejected_plan_is_not_implemented(self):
        loop = self.go(step("plan"), step("approve", {"approved": False, "reason": "범위 초과", "conditions": []}, last=True))
        self.assertEqual((loop.history()[-1]["result"], self.commits()), ("rejected", 0))

    def test_waits_for_the_reset_only_while_both_are_limited(self):
        reset = time.time() + 2
        with mock.patch.object(harness_loop, "MIN", 0.5):
            loop = Loop(self.root)
            loop.save(started=time.time(), deadline=time.time() + 600, failures=0,
                      limits={"status": "rejected", "resetsAt": reset, "unifiedWindows": {}},
                      held={"codex": {"until": reset, "why": "사용 한도"}})
            self.go(*begin({"app.txt": "two\n"}), *end())
        self.assertGreater(time.time(), reset)
        self.assertEqual(self.commits(), 1)

    def test_interrupted_run_recovers_from_a_clean_tree(self):
        loop = Loop(self.root)
        loop.save(cycle=4, phase="implement", plan=PLAN, started=time.time(), deadline=time.time() + 600, floors={"unit": 2})
        (self.tree / "app.txt").write_text("half\n")
        loop = self.go(*begin({"app.txt": "two\n"}), *end())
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

    def test_null_hours_runs_until_stopped_and_can_be_bounded_again(self):
        config = json.loads((self.root / "config.json").read_text())
        rejected = step("approve", {"approved": False, "reason": "", "conditions": []}, last=True)
        Loop(self.root).save(cycle=0, phase="idle", started=0, deadline=time.time() + 600, floors={"unit": 2})
        for hours in (None, None, 24):
            (self.root / "config.json").write_text(json.dumps({**config, "hours": hours}))
            loop = self.go(step("plan"), rejected)
            self.assertEqual(loop.state["deadline"] is None, hours is None)
            self.assertEqual("중지할 때까지" in loop.report(), hours is None)
            self.assertIn("사용자 중지 요청", loop.state["status"])
            (self.root / "STOP").unlink()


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
