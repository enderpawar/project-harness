#!/usr/bin/env python3
"""Unattended improvement loop: plan, approve, test, implement, integrate, check, review, judge, commit.

Every model phase is a fresh process that receives only the records it needs, so context is compacted
at each phase boundary. The supervisor, not a model, owns records, checks, git and limits.
Models named `omp:<model>` run read-only through omp, `codex:<model>` through the Codex CLI sandbox, and
all others through Claude Code. While one provider is unavailable the other takes over its phases.
"""
import argparse
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"
MIN = 60
DEFAULTS = {
    "hours": 24,
    "models": {"plan": "omp:openai-codex/gpt-6.3-astra", "approve": "claude-opus-5-6",
               "tests": "omp:openai-codex/gpt-6.3-astra", "implement": "claude-sonnet-5-6",
               "integrate": "claude-opus-5-6", "review": "claude-opus-5-6",
               "judge": "omp:openai-codex/gpt-6.3-astra"},
    "alternates": {"codex": "claude-opus-5-6", "claude": "codex:gpt-6.3-astra"},
    "test_dirs": {},
    "session_cap": 0.90,
    "weekly_cap": 0.80,
    "phase_timeout_min": 60,
    "protected": [],
    "context": [],
}
TEXT = {"type": "string"}
TEXTS = {"type": "array", "items": TEXT}


def schema(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


SCHEMAS = {
    "plan": schema(has_task={"type": "boolean"}, title=TEXT, problem=TEXT, evidence=TEXT, change=TEXT,
                   acceptance=TEXTS, files=TEXTS, backlog=TEXTS),
    "approve": schema(approved={"type": "boolean"}, reason=TEXT, conditions=TEXTS),
    "tests": schema(files={"type": "array", "items": schema(path=TEXT, content=TEXT)}, summary=TEXT),
    "implement": schema(done={"type": "boolean"}, summary=TEXT, unverified=TEXTS),
    "integrate": schema(done={"type": "boolean"}, summary=TEXT, unverified=TEXTS),
    "review": schema(blocking=TEXTS, notes=TEXTS, summary=TEXT),
    "judge": schema(score={"type": "number"}, problems=TEXTS, reason=TEXT),
}
WRITERS = {"implement", "integrate"}
PASS_SCORE, ESCALATE_SCORE = 90, 75


class Stop(Exception):
    """The run must end now: stop requested or time is up."""


class LimitReached(Exception):
    def __init__(self, until):
        super().__init__(f"usage limit until {stamp(until)}")
        self.until = until


class PhaseFailed(Exception):
    pass


def provider(model):
    return "codex" if model.startswith(("omp:", "codex:")) else "claude"


def stamp(seconds):
    return datetime.fromtimestamp(seconds).astimezone().strftime("%Y-%m-%d %H:%M %Z")


def write_atomic(path, text):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def limit_until(info, caps, now):
    """When to resume, or None while both usage windows are below their caps."""
    windows = info.get("unifiedWindows") or {}
    waits = [w["resetsAt"] for name, cap in caps.items() if (w := windows.get(name))
             and w["resetsAt"] > now and (w["utilization"] >= cap or w.get("status") == "rejected")]
    if info.get("status") == "rejected" and info.get("resetsAt", 0) > now:
        waits.append(info["resetsAt"])
    return max(waits, default=None)


class Loop:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.configure()
        self.tree = Path(self.config["worktree"]).resolve()
        self.state_path = self.root / "state.json"
        self.history_path = self.root / "history.jsonl"
        self.stop_path = self.root / "STOP"
        self.state = json.loads(self.state_path.read_text(encoding="utf-8")) if self.state_path.exists() else {}

    def configure(self):
        config = DEFAULTS | json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        config["models"] = DEFAULTS["models"] | config["models"]
        self.config = config

    # --- records ---

    def save(self, **changes):
        self.state.update(changes)
        write_atomic(self.state_path, json.dumps(self.state, ensure_ascii=False, indent=1))
        write_atomic(self.root / "STATE.md", self.report())

    def history(self):
        if not self.history_path.exists():
            return []
        return [json.loads(line) for line in self.history_path.read_text(encoding="utf-8").splitlines()]

    def report(self):
        s, done = self.state, self.history()
        committed = [h for h in done if h["result"] == "committed"]
        lines = [f"# {self.config['name']} · 지속 개선 루프", "",
                 f"- 상태: {s.get('status', '준비')}",
                 f"- 기간: {stamp(s['started'])} → {stamp(s['deadline']) if s['deadline'] else '중지할 때까지'}"
                 if "started" in s else "- 기간: 시작 전",
                 f"- 현재: {s.get('cycle', 0)}회차 · {s.get('phase', '-')} · {s.get('plan', {}).get('title', '-')}",
                 f"- 커밋 {len(committed)}건 · 폐기나 보류 {len(done) - len(committed)}건",
                 "- 모델: " + ", ".join(f"{k} {v.rsplit('/', 1)[-1]}" for k, v in self.config["models"].items()),
                 *(["- 이번 회차 담당: " + ", ".join(f"{k} {v.rsplit('/', 1)[-1]}" for k, v in s["actors"].items())]
                   if s.get("actors") else []),
                 *(f"- {name} 쉬는 중: {held['why']} → {stamp(held['until'])}에 재시도"
                   for name, held in s.get("held", {}).items() if held["until"] > time.time()),
                 f"- 작업 폴더: `{self.tree}` · 브랜치 `{self.config['branch']}`", "", "## 회차", ""]
        lines += [f"- {h['cycle']}. [{h['result']}] {h['title']} — {h['detail']}" for h in reversed(done)] or ["- 없음"]
        lines += ["", "## 다음 후보", ""] + [f"- {item}" for item in s.get("backlog", [])]
        return "\n".join(lines) + "\n"

    def cycle_dir(self):
        path = self.root / "cycles" / f"{self.state['cycle']:03}"
        path.mkdir(parents=True, exist_ok=True)
        return path

    # --- time ---

    def expired(self, grace=0):
        deadline = self.state["deadline"]
        return deadline is not None and time.time() >= deadline + grace

    def guard(self):
        if self.stop_path.exists():
            raise Stop("사용자 중지 요청")
        if self.expired(grace=60 * MIN):
            raise Stop("기한 종료")

    def pause(self, until, why):
        self.save(status=f"대기 중 ({why}) → {stamp(until)}")
        while time.time() < until:
            self.guard()
            if self.expired():
                raise Stop("대기 중 기한 종료")
            time.sleep(min(15, max(0, until - time.time())))
        self.save(status="실행 중")

    # --- git: only ever the dedicated worktree and branch ---

    def git(self, *args):
        run = subprocess.run(["git", *args], cwd=self.tree, capture_output=True, text=True)
        if run.returncode:
            raise RuntimeError(f"git {args[0]}: {run.stderr.strip()}")
        return run.stdout.strip()

    def assert_worktree(self):
        if Path(self.git("rev-parse", "--show-toplevel")).resolve() != self.tree:
            raise RuntimeError("worktree must be a repository root")
        if self.git("branch", "--show-current") != self.config["branch"]:
            raise RuntimeError(f"worktree is not on {self.config['branch']}")

    def snapshot(self):
        self.git("add", "-A")
        return self.git("write-tree")

    def changed(self):
        self.git("add", "-A")
        return [p for p in self.git("diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD").split("\0") if p]

    def discard(self):
        self.assert_worktree()
        if self.changed():
            patch = subprocess.run(["git", "diff", "--cached", "--binary", "HEAD"], cwd=self.tree,
                                   capture_output=True, check=True).stdout
            (self.cycle_dir() / "discarded.patch").write_bytes(patch)
        self.git("reset", "--hard", "HEAD")
        self.git("clean", "-fd")

    # --- processes ---

    def run(self, command, log, timeout, env=None, stdin=None):
        """Run in its own process group so a timeout or stop leaves nothing behind."""
        with open(log, "wb") as out:
            process = subprocess.Popen(command, cwd=self.tree, stdout=out, stderr=subprocess.STDOUT, env=env,
                                       stdin=subprocess.PIPE if stdin else subprocess.DEVNULL, start_new_session=True)
            try:
                if stdin:
                    process.stdin.write(stdin.encode())
                    process.stdin.close()
                end = time.time() + timeout
                while process.poll() is None:
                    self.guard()
                    if time.time() > end:
                        raise PhaseFailed(f"{timeout / MIN:.0f}분 시간 초과: {Path(log).name}")
                    time.sleep(0.5)
                return process.returncode
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()

    @staticmethod
    def environment():
        return {k: v for k, v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD", k)}

    @staticmethod
    def events(log):
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                yield event

    def omp(self, role, model, prompt, log):
        """Read-only by construction: the session has no tool that writes files or runs commands."""
        command = [self.config.get("omp", "omp"), "-p", "--model", model, "--thinking", "high", "--no-session",
                   "--no-extensions", "--no-skills", "--no-rules", "--no-context-files", "--no-tools",
                   "--tools", "read,grep,glob", "--mode", "json", "--output-schema", json.dumps(SCHEMAS[role])]
        code = self.run(command, log, self.config["phase_timeout_min"] * MIN, self.environment(), prompt)
        answer, error = None, ""
        for event in self.events(log):
            if event.get("type") == "tool_execution_end" and event.get("toolName") == "yield" and not event.get("isError"):
                answer = event["result"]["details"]["data"]
            message = event.get("message")
            if isinstance(message, dict) and message.get("errorMessage"):
                error = message["errorMessage"]
        if code or answer is None:
            self.codex_failed(model, code, error)
        return answer

    def codex(self, role, model, prompt, log):
        """Codex CLI in its own sandbox: writers may change only the worktree, and nothing reaches the network."""
        shape, last = log.with_suffix(".schema.json"), log.with_suffix(".last")
        shape.write_text(json.dumps(SCHEMAS[role]), encoding="utf-8")
        command = [self.config.get("codex", "codex"), "exec", "--json", "--ephemeral", "--ignore-user-config",
                   "--ignore-rules", "--sandbox", "workspace-write" if role in WRITERS else "read-only",
                   "--model", model, "-c", 'model_reasoning_effort="high"', "-c", 'web_search="disabled"',
                   "-c", "project_doc_max_bytes=0", "--output-schema", str(shape), "-o", str(last), "-"]
        code = self.run(command, log, self.config["phase_timeout_min"] * MIN, self.environment(), prompt)
        error = ""
        for event in self.events(log):
            if event.get("type") == "turn.failed":
                error = event["error"]["message"]
        try:
            answer = json.loads(last.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            answer = None
        if code or not isinstance(answer, dict):
            self.codex_failed(model, code, error)
        return answer

    @staticmethod
    def codex_failed(model, code, error):
        if re.search(r"usage.limit", error, re.I):
            raise LimitReached(time.time() + 30 * MIN)
        raise PhaseFailed(f"{model} 종료 코드 {code}: {error[:160] or '결과 없음'}")

    def codex_until(self, now):
        """When Codex is below its caps again. None when it already is or its usage cannot be read."""
        if not self.config.get("codex_usage"):
            return None
        try:
            # Orca reports null until it has read the account once, for example right after a reboot.
            usage = json.loads(subprocess.run(self.config["codex_usage"], capture_output=True, text=True, timeout=60).stdout) or {}
        except (ValueError, OSError, subprocess.TimeoutExpired):
            return None
        caps = {"session": self.config["session_cap"], "weekly": self.config["weekly_cap"]}
        return max((w["resetsAt"] / 1000 for name, cap in caps.items() if (w := usage.get(name))
                    and w["usedPercent"] >= cap * 100 and w["resetsAt"] / 1000 > now), default=None)

    def claude(self, role, model, prompt, log):
        checker = str(self.root / "check")
        # Reads inside the worktree need no rule; dontAsk denies everything not listed here.
        tools = [f"Bash({checker}:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)"]
        builtin = "Read,Glob,Grep,Bash"
        if role in WRITERS:
            tools += ["Edit(./**)", "Write(./**)"]
            builtin += ",Edit,Write"
        command = [self.config.get("claude", "claude"), "-p", "--model", model,
                   "--permission-mode", "dontAsk", "--permission-prompts", "none", "--setting-sources", "",
                   "--strict-mcp-config", "--tools", builtin, "--allowedTools", *tools,
                   "--json-schema", json.dumps(SCHEMAS[role]), "--output-format", "stream-json", "--verbose"]
        env = self.environment() | {"CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "60"}
        self.run(command, log, self.config["phase_timeout_min"] * MIN, env, prompt)
        result = None
        for event in self.events(log):
            if event.get("type") == "rate_limit_event":
                self.state["limits"] = event["rate_limit_info"]
            elif event.get("type") == "result":
                result = event
        if result and not result.get("is_error") and result.get("structured_output"):
            return result["structured_output"]
        text = str((result or {}).get("result", ""))
        if (result or {}).get("api_error_status") == 429 or re.search(r"(usage|session|weekly|hit your) limit", text, re.I):
            until = limit_until(self.state.get("limits", {}), self.caps(), time.time())
            raise LimitReached(until or time.time() + 30 * MIN)
        raise PhaseFailed(text[:300] or f"결과 없음: {log.name}")

    def caps(self):
        return {"five_hour": self.config["session_cap"], "seven_day": self.config["weekly_cap"]}

    def blocked_until(self, name):
        now = time.time()
        held = self.state.get("held", {}).get(name, {}).get("until", 0)
        limit = self.codex_until(now) if name == "codex" else limit_until(self.state.get("limits", {}), self.caps(), now)
        return max(limit or 0, held if held > now else 0) or None

    def hold(self, name, until, why):
        self.save(held=self.state.get("held", {}) | {name: {"until": until, "why": why}})

    def choose(self, model):
        """The assigned model, or the other provider's while its own is unavailable. Waits only when both are."""
        while True:
            waits = []
            for option in (model, self.config["alternates"][provider(model)]):
                until = self.blocked_until(provider(option))
                if until is None:
                    return option
                waits.append(until)
            self.pause(min(waits) + MIN, "Claude와 Codex 모두 사용 한도")

    def ask(self, phase, **values):
        """One model phase in a fresh context. A provider at its limit hands over to the other one; a phase
        that crashes three times fails."""
        role = "implement" if phase == "fix" else phase
        values |= {"NAME": self.config["name"], "GOAL": self.config["goal"], "CHECK": self.root / "check",
                   "CHECKS": ", ".join(c["name"] for c in self.config["checks"]),
                   "CONTEXT": "\n".join(f"- {p}" for p in self.config["context"]),
                   "PROTECTED": ", ".join(self.config["protected"]) or "없음"}
        prompt = (PROMPTS / "common.md").read_text(encoding="utf-8") + "\n" + (PROMPTS / f"{phase}.md").read_text(encoding="utf-8")
        prompt = re.sub(r"\{\{(\w+)\}\}", lambda m: self.render(values[m[1]]), prompt)
        crashes = 0
        while True:
            self.guard()
            model = self.choose(self.config["models"][role])
            self.save(actors=self.state.get("actors", {}) | {phase: model})
            attempt = len(list(self.cycle_dir().glob(f"{phase}-*.jsonl"))) + 1
            log = self.cycle_dir() / f"{phase}-{attempt}.jsonl"
            runner, _, name = model.rpartition(":")
            try:
                answer = {"omp": self.omp, "codex": self.codex, "": self.claude}[runner](role, name, prompt, log)
            except LimitReached as limit:
                self.hold(provider(model), limit.until + MIN, "사용 한도")
            except PhaseFailed as failure:
                crashes += 1
                if crashes == 3:
                    raise
                if provider(model) == "codex":
                    self.hold("codex", time.time() + 30 * MIN, str(failure))
                else:
                    self.pause(time.time() + crashes * 5 * MIN, f"{phase} 재시도: {str(failure)[:80]}")
            else:
                write_atomic(log.with_suffix(".json"), json.dumps(answer, ensure_ascii=False, indent=1))
                return answer

    @staticmethod
    def render(value):
        return value if isinstance(value, str) else str(value) if isinstance(value, Path) else json.dumps(value, ensure_ascii=False, indent=1)

    # --- regression tests written by a session that cannot write files itself ---

    def add_tests(self, files):
        """Store the tests, then run them before the change so their first result is evidence."""
        targets = []
        for item in files:
            path = (self.tree / item["path"]).resolve()
            folder = next((d for d in self.config["test_dirs"] if path.is_relative_to(self.tree / d)), None)
            if folder is None or path == self.tree / folder:
                raise PhaseFailed(f"테스트 폴더 밖의 경로: {item['path']}")
            targets.append((path, folder, item["content"]))
        for path, _, content in targets:
            path.parent.mkdir(parents=True, exist_ok=True)
            before = path.read_text(encoding="utf-8").rstrip("\n") + "\n\n\n" if path.exists() else ""
            path.write_text(before + content.strip("\n") + "\n", encoding="utf-8")
        results = []
        for path, folder, _ in targets:
            name, relative = self.config["test_dirs"][folder], str(path.relative_to(self.tree))
            log = self.cycle_dir() / f"before-{path.stem}.log"
            code = self.run([str(self.root / "check"), name, relative], log, 15 * MIN)
            results.append({"path": relative, "before_change": "통과" if code == 0 else "실패",
                            "output": log.read_text(encoding="utf-8", errors="replace")[-1500:]})
        return results

    # --- verification ---

    def check(self):
        """Run every required check. Counted checks may never drop below the last commit."""
        floors, counts, failures = self.state.get("floors", {}), {}, []
        for item in self.config["checks"]:
            log = self.cycle_dir() / f"check-{item['name']}.log"
            try:
                code = self.run([str(self.root / "check"), item["name"]], log, item.get("timeout_min", 20) * MIN)
            except PhaseFailed as failure:
                failures.append(f"{item['name']}: {failure}")
                continue
            output = log.read_text(encoding="utf-8", errors="replace")
            if code:
                failures.append(f"{item['name']}: 종료 코드 {code}\n{output[-3000:]}")
            elif "count" in item:
                found = re.findall(item["count"], output)
                counts[item["name"]] = int(found[-1]) if found else 0
                if counts[item["name"]] < max(1, floors.get(item["name"], 1)):
                    failures.append(f"{item['name']}: 통과 {counts[item['name']]}건, 기준 {floors.get(item['name'], 1)}건보다 적음")
        return counts, failures

    def verify(self, plan, built, tested):
        """Checks, an independent review and a scored verdict on one pinned tree."""
        changed = self.changed()
        if not changed:
            return None, {}, ["변경된 파일이 없음"], []
        broken = [p for p in changed if any(p == q or p.startswith(q.rstrip("/") + "/") for q in self.config["protected"])]
        if broken:
            return None, {}, [f"보호된 파일 변경: {', '.join(broken)}"], []
        tree = self.snapshot()
        counts, problems = self.check()
        notes = []
        if not problems:
            self.save(phase="review")
            review = self.ask("review", PLAN=plan, RESULT=built, FILES=changed, COUNTS=counts)
            problems, notes = review["blocking"], review["notes"]
            if not problems:
                self.save(phase="judge")
                verdict = self.ask("judge", PLAN=plan, RESULT=built, TESTS=tested, REVIEW=review, FILES=changed, COUNTS=counts)
                self.save(score=verdict["score"])
                if verdict["score"] < ESCALATE_SCORE:
                    raise PhaseFailed(f"판정 ESCALATE {verdict['score']}점: {verdict['reason']}")
                problems = verdict["problems"]
                if verdict["score"] < PASS_SCORE and not problems:
                    problems = [f"{verdict['score']}점: {verdict['reason']}"]
        if self.snapshot() != tree:
            problems = [*problems, "검사나 리뷰 중 대상 파일이 바뀜"]
        return tree, counts, problems, notes

    # --- cycle ---

    def finish(self, result, title, detail):
        with open(self.history_path, "a", encoding="utf-8") as out:
            out.write(json.dumps({"cycle": self.state["cycle"], "result": result, "title": title,
                                  "detail": " ".join(detail.split())[:400], "at": int(time.time())}, ensure_ascii=False) + "\n")
        failures = 0 if result == "committed" else self.state.get("failures", 0) + 1
        self.save(phase="idle", plan={}, failures=failures)

    def cycle(self):
        fixed = {key: self.config[key] for key in ("worktree", "branch")}
        self.configure()  # goal, checks and models may be steered between cycles
        self.config |= fixed
        self.save(cycle=self.state.get("cycle", 0) + 1, phase="plan", plan={}, actors={}, status="실행 중")
        plan = self.ask("plan", HISTORY=self.history()[-30:], BACKLOG=self.state.get("backlog", []))
        self.save(backlog=plan.pop("backlog")[:30], plan=plan)
        if not plan["has_task"]:
            return self.finish("idle", "할 일 없음", plan["problem"])
        self.save(phase="approve")
        approval = self.ask("approve", PLAN=plan, HISTORY=self.history()[-10:])
        if not approval["approved"]:
            return self.finish("rejected", plan["title"], approval["reason"])
        plan["approval_conditions"] = approval["conditions"]
        self.save(phase="tests", plan=plan)
        tested = self.add_tests(self.ask("tests", PLAN=plan, TEST_DIRS=list(self.config["test_dirs"]))["files"])
        self.save(phase="implement")
        built = self.ask("implement", PLAN=plan, TESTS=tested)
        tree, counts, problems, notes = self.integrate(plan, built, tested, [])
        if problems:
            self.save(phase="fix")
            built = self.ask("fix", PLAN=plan, PROBLEMS=problems)
            tree, counts, problems, notes = self.integrate(plan, built, tested, problems)
        if problems:
            self.discard()
            return self.finish("discarded", plan["title"], problems[0])
        self.assert_worktree()
        unverified = "\n".join(f"- {item}" for item in built["unverified"]) or "- 없음"
        self.git("commit", "-m", plan["title"], "-m", plan["problem"], "-m", f"가정과 미확인:\n{unverified}",
                 "-m", "담당: " + ", ".join(f"{k} {v.rsplit('/', 1)[-1]}" for k, v in self.state["actors"].items()),
                 "-m", f"Improvement-Cycle: {self.state['cycle']}")
        if self.git("rev-parse", "HEAD^{tree}") != tree:
            raise RuntimeError("committed tree differs from the reviewed tree")
        self.save(floors=counts, backlog=[*notes, *self.state["backlog"]][:30])
        self.finish("committed", plan["title"], f"{self.git('rev-parse', '--short', 'HEAD')} · {self.state['score']}점 · 검사 {counts}")

    def integrate(self, plan, built, tested, problems):
        self.save(phase="integrate")
        # A Codex writer cannot open sockets, so it hands over without having seen every check.
        writer = self.state["actors"]["fix" if problems else "implement"]
        failing = self.check()[1] if provider(writer) == "codex" else []
        merged = self.ask("integrate", PLAN=plan, RESULT=built, TESTS=tested, PROBLEMS=problems, FAILING=failing)
        built["unverified"] = merged["unverified"]
        built["integration"] = merged["summary"]
        self.save(phase="check")
        return self.verify(plan, built, tested)

    def loop(self):
        self.assert_worktree()
        hours = self.config["hours"]  # null runs until stopped
        if "deadline" not in self.state or self.expired() or (self.state["deadline"] is None) != (hours is None):
            now = time.time()
            self.save(started=now, deadline=None if hours is None else now + hours * 60 * MIN, failures=0)
        if self.state.get("phase", "idle") != "idle":
            title = self.state.get("plan", {}).get("title", "계획 중")
            self.discard()
            self.finish("interrupted", title, f"{self.state['phase']} 도중 프로세스가 끝나 처음부터 다시 진행")
        elif self.changed():
            raise RuntimeError("worktree has changes the loop did not make; commit or move them first")
        reason = "기한 종료"
        try:
            if not self.state.get("floors"):
                self.state.setdefault("cycle", 0)
                self.save(status="기준 검사 중")
                counts, failures = self.check()
                if failures:
                    raise RuntimeError("baseline checks failed: " + failures[0])
                self.save(floors=counts)
            while not self.expired():
                self.guard()
                try:
                    self.cycle()
                except PhaseFailed as failure:
                    title = self.state.get("plan", {}).get("title", "계획 중")
                    self.discard()
                    self.finish("failed", title, str(failure))
                if self.state["failures"] >= 3:
                    self.pause(time.time() + min(60, 10 * (self.state["failures"] - 2)) * MIN, "연속 실패 후 휴식")
        except Stop as stop:
            reason = str(stop)
            if self.state.get("phase", "idle") != "idle":
                title = self.state.get("plan", {}).get("title", "계획 중")
                self.discard()
                self.finish("interrupted", title, reason)
        self.save(status=f"종료: {reason}")


def describe(event):
    """Short lines for a person watching a phase log from either CLI."""
    if event.get("type") == "tool_execution_start":
        return [f"  > {event['toolName']} {json.dumps(event.get('args'), ensure_ascii=False)[:150]}"]
    item = event.get("item") or {}
    if event.get("type") == "item.started" and item.get("type") == "command_execution":
        return [f"  > {item['command'][:150]}"]
    if event.get("type") == "item.completed" and item.get("type") == "agent_message":
        return ["  " + " ".join(item["text"].split())[:300]]
    message = event.get("message")
    if event.get("type") not in ("assistant", "message_end") or not isinstance(message, dict) or message.get("role") != "assistant":
        return []
    lines = []
    for part in message.get("content") or []:
        if part.get("type") == "text" and part["text"].strip():
            lines.append("  " + " ".join(part["text"].split())[:300])
        elif part.get("type") == "tool_use":
            lines.append(f"  > {part['name']} {json.dumps(part['input'], ensure_ascii=False)[:150]}")
    return lines


def watch(root):
    """Follow the running loop. Only reads files, so closing it never affects the loop."""
    shown, finished, current, stream, rest = None, None, None, None, ""
    while True:
        loop = Loop(root)
        s, history = loop.state, loop.history()
        if finished is None:
            print(loop.report().split("\n## 다음 후보")[0], flush=True)
        for entry in history[finished if finished is not None else len(history):]:
            print(f"\n=== {entry['cycle']}회차 결과: [{entry['result']}] {entry['title']}\n    {entry['detail']}", flush=True)
        finished = len(history)
        head = (s.get("status"), s.get("cycle"), s.get("phase"))
        if head != shown:
            print(f"\n[{time.strftime('%H:%M:%S')}] {s.get('cycle', 0)}회차 · {s.get('phase')} · {s.get('plan', {}).get('title', '')} · {s.get('status')}", flush=True)
            shown = head
        logs = sorted((loop.root / "cycles" / f"{s.get('cycle', 0):03}").glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
        if logs and logs[-1] != current:
            if stream:
                stream.close()
            current, rest = logs[-1], ""
            stream = open(current, encoding="utf-8", errors="replace")
            print(f"--- {current.stem}", flush=True)
        if stream:
            *lines, rest = (rest + stream.read()).split("\n")
            for line in lines:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                for text in describe(event) if isinstance(event, dict) else []:
                    print(text, flush=True)
        time.sleep(1)


UNIT = """[Unit]
Description=Improvement loop {name}
StartLimitIntervalSec=0

[Service]
ExecStart=/usr/bin/systemd-inhibit --what=sleep:idle --who=harness-loop --why="improvement loop" {python} "{script}" run "{root}"
Environment="PATH={path}"
Restart=on-failure
RestartPreventExitStatus=3
RestartSec=60

[Install]
WantedBy=default.target
"""


def unit_name(loop):
    return f"harness-loop-{re.sub(r'[^A-Za-z0-9_-]', '-', loop.config['name'])}.service"


def start(loop):
    models = [*loop.config["models"].values(), *loop.config["alternates"].values()]
    for name in {m.rpartition(":")[0] or "claude" for m in models}:
        name = loop.config.get(name, name)
        if not shutil.which(name):
            sys.exit(f"{name} not found on PATH")
    loop.assert_worktree()
    loop.stop_path.unlink(missing_ok=True)
    unit = Path.home() / ".config/systemd/user" / unit_name(loop)
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(UNIT.format(name=loop.config["name"], python=sys.executable, script=Path(__file__).resolve(),
                                root=loop.root, path=os.environ["PATH"].replace("%", "%%")), encoding="utf-8")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", unit.name], check=True)
    print(f"started {unit.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "stop", "status", "watch", "run"])
    parser.add_argument("root", help="directory holding config.json and the check script")
    args = parser.parse_args()
    loop = Loop(args.root)
    if args.command == "start":
        start(loop)
    elif args.command == "stop":
        loop.stop_path.touch()
        subprocess.run(["systemctl", "--user", "disable", unit_name(loop)], check=False)
        print("stop requested; the current phase ends within seconds and its unfinished change is saved as a patch")
    elif args.command == "status":
        print(loop.report())
    elif args.command == "watch":
        try:
            watch(args.root)
        except KeyboardInterrupt:
            pass
    else:
        with open(loop.root / "lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                sys.exit("this loop is already running")
            try:
                loop.loop()
            except RuntimeError as error:  # setup or invariant broken: a restart cannot fix it
                loop.save(status=f"오류로 중단: {error}")
                print(error, file=sys.stderr)
                sys.exit(3)
        subprocess.run(["systemctl", "--user", "disable", unit_name(loop)], check=False, capture_output=True)


if __name__ == "__main__":
    main()
