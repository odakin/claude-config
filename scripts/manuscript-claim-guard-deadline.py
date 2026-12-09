#!/usr/bin/env python3
"""manuscript-claim-guard-deadline.py — 守りの道具 (PreToolUse) を自分の期限で打ち切り、 止める側に倒す部品

# agent-authority:file

なぜ: PreToolUse の hook は settings の timeout を越えると harness に打ち切られ、 その tool call は検査なしで通る
(conventions/hook-authoring.md#pretooluse-timeout-fail-open。 Claude Code では実測、 Codex は未測定)。 会話記録に、 原稿と
規則の守りがこの形で打ち切られて守られた file への Edit が通った回が繰り返し残っていた (実測)。 この部品は harness の
期限より前 (既定 20 秒。 settings の timeout は 30 秒) に自分で判定を打ち切り、 書き込みの形の呼び出しを「混んでいるのでもう
一度」 で止める (deny)。 読むだけと言い切れる Bash (ls・grep・kill・git status など) は通す = 負荷の元を止める操作を塞がない。
打ち切りは state の timeouts.jsonl に 1 行残す (turn の終わりの網と一覧が読む)。 harness の打ち切りの扱いに依らないので、
挙動を測っていない Codex でも同じに効く。

使い方 (adapter から):
    dl = load_module(<この file の path>)   # 読めなければ None = 今までどおり期限なしで回す
    dl.run_guarded(body, raw_stdin, guard="manuscript-claim-guard", vendor="claude")
body は engine を回す関数 (runpy)。 run_guarded は stdin を raw の写しに、 stdout を buffer に差し替えて body を回し、 期限内に
終われば buffer をそのまま出す。 期限が来たら buffer を捨て、 止めるか通すかを入力の形だけで決めて出し、 process を終える
(engine の子の git は殺さない = 読むだけの git が index.lock を残す形にならない)。 期限の判定と engine の出力の書き出しは
lock で 1 つにする = 2 つの JSON が並んで出ることはない。

env: MANUSCRIPT_CLAIM_GUARD_DEADLINE = 期限の秒 (試験用。 既定 20 秒より短くだけできる = 長くして harness の打ち切りに
     戻すことはできない)
     MANUSCRIPT_CLAIM_GUARD_STATE_DIR = 記録の置き場 (engine と同じ、 既定 ~/.claude/state/manuscript-claim-guard)
--selftest = 期限・止める形の判定・記録を、 遅い偽の本体を子 process で回して確かめる
"""
from __future__ import annotations

import datetime
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

DEFAULT_SECONDS = 20.0
DEADLINE_ENV = "MANUSCRIPT_CLAIM_GUARD_DEADLINE"
STATE_ENV = "MANUSCRIPT_CLAIM_GUARD_STATE_DIR"
LOG_NAME = "timeouts.jsonl"
EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch"})
SHELL_TOOLS = frozenset({"Bash", "shell", "exec_command", "local_shell"})
# 時間切れのときに通してよい command (file を書く形を持たないもの)。 ここに無い command は止める = 通す側を狭く書く
READ_ONLY = frozenset({
    "ls", "cat", "head", "tail", "grep", "egrep", "fgrep", "rg", "wc", "ps", "pgrep", "kill", "pkill", "killall",
    "uptime", "top", "vm_stat", "iostat", "echo", "printf", "pwd", "which", "type", "date", "sleep", "true", "false",
    "stat", "du", "df", "diff", "cmp", "jq", "file", "id", "whoami", "hostname", "test", "[", "basename", "dirname",
    "realpath", "readlink", "shasum", "uname", "lsof", "nproc", "printenv", "cut", "tr", "comm", "column", "od",
    "hexdump", "strings", "md5",
})
READ_ONLY_GIT = frozenset({
    "status", "log", "diff", "show", "fetch", "rev-parse", "rev-list", "ls-files", "ls-tree", "cat-file", "blame",
    "describe", "shortlog", "grep", "help", "version", "merge-base",
})
GIT_OPTS_WITH_ARG = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"})
GIT_OPTS_ALONE = frozenset({"--no-pager", "-P", "--paginate", "-p", "--no-replace-objects", "--literal-pathspecs",
                            "--no-optional-locks", "--glob-pathspecs", "--noglob-pathspecs", "--icase-pathspecs"})
ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
OPERATOR_CHARS = set(";&|()")
REDIRECT_CHARS = set("<>&|")
# escape-hatch-guard の時間切れ: commit の門を外す形の印が command のどこかにあれば止める (その guard の述語の上位集合)
ESCAPE_SIGNS = re.compile(r"no-verif|hookspath|_GUARD|GIT_CONFIG|CLAUDE_STUDENT_IDENTITY|CLAUDE_PII|STATE_DIR|"
                          r"(?:^|[\s;&|(])(?:export\s+|declare\s+-x\s+)?HOME=", re.I)


def deadline_seconds() -> float:
    raw = os.environ.get(DEADLINE_ENV, "")
    try:
        value = float(raw) if raw else DEFAULT_SECONDS
    except ValueError:
        return DEFAULT_SECONDS
    return value if 0 < value < DEFAULT_SECONDS else DEFAULT_SECONDS


def state_dir() -> Path:
    return Path(os.environ.get(STATE_ENV) or Path.home() / ".claude" / "state" / "manuscript-claim-guard")


def _git_read_only(args: list[str]) -> bool:
    i = 0
    while i < len(args):
        a = args[i]
        if a in GIT_OPTS_WITH_ARG:
            i += 2
            continue
        if a in GIT_OPTS_ALONE or a.startswith(("--git-dir=", "--work-tree=", "--namespace=")):
            i += 1
            continue
        if a.startswith("-"):
            return False
        rest = args[i + 1:]
        return a in READ_ONLY_GIT and not any(x.startswith("--output") for x in rest)
    return True  # `git` だけ = 使い方の表示


def _segment_read_only(seg: list[str]) -> bool:
    words: list[str] = []
    i = 0
    while i < len(seg):
        t = seg[i]
        nxt = seg[i + 1] if i + 1 < len(seg) else ""
        if t.isdigit() and nxt and set(nxt) <= REDIRECT_CHARS:  # `2>` の fd の番号
            i += 1
            continue
        if t and set(t) <= REDIRECT_CHARS and ">" in t:  # 書き出しの redirect: /dev/null と fd の複製だけを通す
            if not (nxt == "/dev/null" or (t.endswith("&") and (nxt.isdigit() or nxt == "-"))):
                return False
            i += 2
            continue
        if t and set(t) <= set("<"):  # 入力の redirect
            i += 2
            continue
        words.append(t)
        i += 1
    while words:  # 前置きの代入と、 中の command をそのまま走らせる wrapper を剥がす
        w, base = words[0], os.path.basename(words[0])
        if ASSIGN.match(w):
            words = words[1:]
        elif base == "env":
            words = words[1:]
            while words and words[0].startswith("-"):
                if words[0] in ("-u", "--unset"):
                    words = words[2:]
                elif words[0] in ("-i", "--ignore-environment", "-0", "--null"):
                    words = words[1:]
                else:
                    return False  # -S などは中の command が読めない
        elif base == "time":
            words = [x for x in words[1:2] if x != "-p"] + words[2:]
        elif base == "timeout":
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[2:] if words[0] in ("-s", "-k", "--signal", "--kill-after") else words[1:]
            words = words[1:]  # 時間
        elif base == "command":
            if len(words) > 1 and words[1] in ("-v", "-V"):
                return True
            words = words[1:]
        else:
            break
    if not words:
        return True
    base = os.path.basename(words[0])
    if base == "git":
        return _git_read_only(words[1:])
    return base in READ_ONLY


def read_only_command(cmd: str) -> bool:
    """時間切れのときに通してよい Bash か (file を書く形を持たないと言い切れるか)。 迷う形はすべて False (= 止める)。"""
    if not cmd.strip():
        return True
    if any(s in cmd for s in ("`", "$(", "<(", ">(", "<<")) or re.search("hookspath", cmd, re.I):
        return False
    try:
        lex = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    segments: list[list[str]] = []
    cur: list[str] = []
    for t in tokens:
        if t and set(t) <= OPERATOR_CHARS:
            if cur:
                segments.append(cur)
            cur = []
            continue
        cur.append(t)
    if cur:
        segments.append(cur)
    return all(_segment_read_only(s) for s in segments)


def _command_of(event: dict) -> str:
    ti = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    cmd = ti.get("command")
    if isinstance(cmd, list):
        return " ".join(str(x) for x in cmd)
    return cmd if isinstance(cmd, str) else ""


def blocks_on_timeout(event: dict) -> bool:
    """原稿と規則の守り: 編集・patch は止め、 Bash は読むだけと言い切れる形だけを通す。 形の分からない入力も止める。"""
    tool = str(event.get("tool_name") or "")
    if tool in SHELL_TOOLS:
        return not read_only_command(_command_of(event))
    return True


def escape_blocks_on_timeout(event: dict) -> bool:
    """escape-hatch-guard: commit の門を外す印が command にあるときだけ止める (Bash 以外はその guard の対象外)。"""
    if str(event.get("tool_name") or "") != "Bash":
        return False
    cmd = _command_of(event)
    return bool(ESCAPE_SIGNS.search(cmd)) or ("commit" in cmd and re.search(r"(?:^|\s)-[A-Za-z]*n", cmd) is not None)


def deny_payload(guard: str, seconds: float) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"{guard}: 検査が {seconds:g} 秒で終わらなかったので止めました (機械が混んでいる)。 同じ操作をそのまま"
                " やり直してください。 続くなら負荷の元 (並列の build・負荷の再現) を止めてから。 打ち切りの記録 = "
                f"{state_dir() / LOG_NAME} (claude-config/conventions/hook-authoring.md#pretooluse-timeout-fail-open)")}}


def record(event: dict, guard: str, vendor: str, seconds: float, decision: str) -> None:
    ti = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    target = ti.get("file_path") or _command_of(event)
    row = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "guard": guard,
           "vendor": vendor, "session": str(event.get("session_id") or ""), "tool": str(event.get("tool_name") or ""),
           "tool_use_id": str(event.get("tool_use_id") or ""), "target": str(target)[:300], "decision": decision,
           "seconds": seconds}
    try:
        path = state_dir() / LOG_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass  # 記録できなくても判定 (止める側) は変えない


def run_guarded(body, raw: str, *, guard: str, vendor: str, blocks=blocks_on_timeout) -> None:
    try:
        event = json.loads(raw) if raw.strip() else {}
    except ValueError:
        event = {}
    if not isinstance(event, dict):
        event = {}
    seconds = deadline_seconds()
    real_out, old_in = sys.stdout, sys.stdin
    lock = threading.Lock()
    done = [False]

    def on_timeout() -> None:
        with lock:
            if done[0]:
                return
            block = blocks(event)
            record(event, guard, vendor, seconds, "deny" if block else "pass")
            if block:
                real_out.write(json.dumps(deny_payload(guard, seconds), ensure_ascii=False) + "\n")
            real_out.flush()
            os._exit(0)

    timer = threading.Timer(seconds, on_timeout)
    timer.daemon = True
    buf = io.StringIO()
    sys.stdin, sys.stdout = io.StringIO(raw), buf
    timer.start()
    try:
        body()
    finally:
        with lock:
            done[0] = True
        timer.cancel()
        sys.stdin, sys.stdout = old_in, real_out
        out = buf.getvalue()
        if out:
            real_out.write(out)
            real_out.flush()


# ---------------------------------------------------------------- turn の終わりの網 (Stop)
# 自分の期限より先に harness が打ち切った回 (機械の sleep・python の起動の遅れ) は、 hook が何も出せないまま通る。 Claude の
# 会話記録には `hook_cancelled`・`timedOut: true` が残る (実測) ので、 turn の終わりにそれを拾い、 その file に今も保護の差分が
# 残っていれば 1 回だけ差し戻す。 同じ呼び出しは二度出さない (state の NET_STATE)。 Codex の記録の形は確かめていないので Claude だけ。
NET_STATE = "timeout-net-shown.json"
EDIT_PATH_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})


def _is_human_turn_start(e: dict) -> bool:
    if e.get("type") != "user" or e.get("isMeta"):
        return False
    content = (e.get("message") or {}).get("content")
    if isinstance(content, list):
        return not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
    return isinstance(content, str)


def unchecked_calls(transcript_path: str, guard_names: tuple[str, ...] = ("manuscript-claim-guard",)) -> list[dict]:
    """今の turn (最後の本人の発言の後) で、 守りの道具の PreToolUse が harness に打ち切られた tool call。"""
    entries: list[dict] = []
    with open(transcript_path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                entries.append(e)
    start = max((i for i, e in enumerate(entries) if _is_human_turn_start(e)), default=0)
    uses: dict[str, tuple[str, dict]] = {}
    cancelled: list[str] = []
    for e in entries[start:]:
        content = (e.get("message") or {}).get("content")
        for b in content if isinstance(content, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                uses[str(b.get("id") or "")] = (str(b.get("name") or ""), b.get("input") if isinstance(b.get("input"), dict) else {})
        a = e.get("attachment")
        if (isinstance(a, dict) and a.get("type") == "hook_cancelled" and a.get("timedOut") is True
                and a.get("hookEvent") == "PreToolUse" and any(g in str(a.get("command") or "") for g in guard_names)):
            cancelled.append(str(a.get("toolUseID") or ""))
    out = []
    for tid in dict.fromkeys(cancelled):
        name, inp = uses.get(tid, ("", {}))
        cmd = inp.get("command")
        out.append({"id": tid, "tool": name, "path": str(inp.get("file_path") or inp.get("notebook_path") or ""),
                    "command": " ".join(map(str, cmd)) if isinstance(cmd, list) else str(cmd or "")})
    return out


def _scan(engine_path: str, path: str) -> tuple[bool, str]:
    """(保護の差分が残るか、 説明)。 確かめられなければ残る側に倒す。"""
    try:
        p = subprocess.run([sys.executable, engine_path, "scan", path], capture_output=True, text=True, timeout=120,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        return True, f"保護の差分を確かめられない ({type(exc).__name__})"
    if p.returncode != 0:
        return True, f"保護の差分を確かめられない (scan の終了値 {p.returncode})"
    rows = [x.strip() for x in p.stdout.splitlines() if x.strip()]
    return bool(rows), " / ".join(rows[:3]) + (f" ほか {len(rows) - 3}" if len(rows) > 3 else "")


def net_stop(event: dict, engine_path: str) -> str | None:
    """Stop の event を受け、 差し戻すなら Stop の block JSON を返す (返さなければ通す)。"""
    tp, sid = str(event.get("transcript_path") or ""), str(event.get("session_id") or "")
    if not tp or not os.path.isfile(tp):
        return None
    calls = unchecked_calls(tp)
    if not calls:
        return None
    state_path = state_dir() / NET_STATE
    try:
        shown = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        shown = {}
    if not isinstance(shown, dict):
        shown = {}
    seen = set(shown.get(sid) or [])
    new = [c for c in calls if c["id"] not in seen]
    if not new:
        return None
    lines = []
    for c in new:
        record({"session_id": sid, "tool_name": c["tool"], "tool_use_id": c["id"],
                "tool_input": {"file_path": c["path"]} if c["path"] else {"command": c["command"]}},
               "manuscript-claim-guard", "claude", 0, "harness-timeout")
        if c["tool"] in EDIT_PATH_TOOLS and c["path"]:
            left, why = _scan(engine_path, c["path"])
            if left:
                lines.append(f"- {c['tool']} {c['path']}: {why}")
        elif c["tool"] in SHELL_TOOLS:
            if not read_only_command(c["command"]):
                lines.append(f"- Bash `{c['command'][:160]}`: 検査されずに走った (commit なら git の pre-commit が同じ engine で"
                             " 検査している。 pre-commit の無い clone 〔Overleaf の clone など〕 では手で確かめる)")
        else:
            lines.append(f"- {c['tool'] or '(tool 不明)'}: 検査されずに通った")
    shown[sid] = sorted(seen | {c["id"] for c in new})
    if len(shown) > 200:  # 古い session から捨てる
        for k in list(shown)[:-200]:
            shown.pop(k, None)
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(shown, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, state_path)
    except OSError:
        pass
    if not lines:
        return None
    reason = ("manuscript-claim-guard: この turn で守りの検査が時間切れで打ち切られ、 検査されずに通った操作がある"
              " (harness の timeout は打ち切った呼び出しを通す)。 今も保護の差分が残る:\n" + "\n".join(lines) +
              "\n確かめ方 = git diff -- <file>。 意図しない変更なら戻す。 本人の承認が要る変更なら、 戻してから approve を記録して当て直す。"
              " 返事にこの結果を 1 行書く (この知らせは同じ呼び出しについて 1 回だけ)。"
              " 正本 = claude-config/conventions/hook-authoring.md#pretooluse-timeout-fail-open")
    return json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False)


def load_module(path: str):
    """adapter が読む入口。 読めなければ None (= 期限なしで今までどおり)。"""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("manuscript_claim_guard_deadline", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return mod
    except Exception:  # noqa: BLE001 — 部品が壊れていても守りの本体は回す
        return None


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, ok: bool) -> None:
        print(("PASS: " if ok else "FAIL: ") + name)
        if not ok:
            failures.append(name)

    reads = ["ls -la", "git status --short", "git -C /x --no-pager log -1 -- a", "ps aux | grep yes", "kill 123 456",
             "pkill -f yes; uptime", "grep -c x f 2>/dev/null", "cat a > /dev/null 2>&1", "timeout 60 git fetch -q",
             "FOO=1 env -u BAR git diff --stat", "command -v python3", "time git rev-list --count HEAD..@{u}", ""]
    writes = ["git commit -m x", "echo x > a.md", "cat a >> b", "sed -i '' s/a/b/ f", "python3 -c 'open(1)'",
              "cp a b", "mv a b", "rm a", "tee a < b", "git -c core.hooksPath=/dev/null status", "git push",
              "ls; git commit -am x", "echo $(rm a)", "env -S 'rm a'", "git diff --output=x", "find . -delete",
              "git stash pop", "x=1\nrm a", "grep '>' f", "printf x >| a", "git checkout -- a", "sort -o a b",
              "bash -c 'rm a'", "cat <<EOF > a\nx\nEOF", "unterminated 'quote"]
    check("読むだけの Bash は時間切れでも通す: " + " / ".join(repr(c) for c in reads if not read_only_command(c)),
          all(read_only_command(c) for c in reads))
    check("書きうる Bash は時間切れで止める: " + " / ".join(repr(c) for c in writes if read_only_command(c)),
          not any(read_only_command(c) for c in writes))
    ev = lambda tool, **ti: {"tool_name": tool, "tool_input": ti, "session_id": "s-1"}  # noqa: E731
    check("編集・patch・形の分からない入力は止める",
          blocks_on_timeout(ev("Edit", file_path="/r/a.md")) and blocks_on_timeout(ev("apply_patch", command="x"))
          and blocks_on_timeout({}) and not blocks_on_timeout(ev("Bash", command="ls")))
    check("escape-hatch-guard の時間切れ: 門を外す印のある Bash だけを止める",
          escape_blocks_on_timeout(ev("Bash", command="git commit --no-verify -m x"))
          and escape_blocks_on_timeout(ev("Bash", command="git commit -nm x"))
          and escape_blocks_on_timeout(ev("Bash", command="CLAUDE_LEAK_GUARD=0 git commit -m x"))
          and escape_blocks_on_timeout(ev("Bash", command="HOME=/tmp git commit -m x"))
          and not escape_blocks_on_timeout(ev("Bash", command="git commit -m 'x'"))
          and not escape_blocks_on_timeout(ev("Bash", command="ls -n"))
          and not escape_blocks_on_timeout(ev("Edit", file_path="/r/a")))
    os.environ.pop(DEADLINE_ENV, None)
    check("期限は既定 20 秒、 env では短くだけできる", deadline_seconds() == 20.0)
    for raw, want in (("1.5", 1.5), ("60", 20.0), ("0", 20.0), ("x", 20.0)):
        os.environ[DEADLINE_ENV] = raw
        if deadline_seconds() != want:
            check(f"期限の env {raw!r} → {want}", False)
    os.environ.pop(DEADLINE_ENV, None)

    # 子 process で遅い偽の本体を回す (os._exit を試すため)
    driver = (
        "import importlib.util, json, sys, time\n"
        "spec = importlib.util.spec_from_file_location('dl', sys.argv[1]); m = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(m)\n"
        "delay, out = float(sys.argv[2]), sys.argv[3]\n"
        "def body():\n"
        "    json.load(sys.stdin)\n"
        "    time.sleep(delay)\n"
        "    if out: print(out)\n"
        "m.run_guarded(body, sys.stdin.read(), guard='test-guard', vendor='claude')\n")
    me = os.path.realpath(__file__)
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, **{DEADLINE_ENV: "1", STATE_ENV: td})

        def run(event: dict, delay: float, out: str = "") -> tuple[str, float]:
            t = time.time()
            p = subprocess.run([sys.executable, "-c", driver, me, str(delay), out], input=json.dumps(event),
                               capture_output=True, text=True, env=env, timeout=60)
            return p.stdout, time.time() - t

        out, dt = run(ev("Edit", file_path="/r/hooks/x.sh"), 5)
        check(f"遅い本体の Edit: 期限 (1 秒) で deny を出して終わる ({dt:.1f} 秒)",
              '"permissionDecision": "deny"' in out and "1 秒で終わらなかった" in out and dt < 4)
        out, dt = run(ev("Bash", command="git commit -m x"), 5)
        check(f"遅い本体の git commit: 期限で deny ({dt:.1f} 秒)", '"deny"' in out and dt < 4)
        out, dt = run(ev("Bash", command="pkill -f yes"), 5)
        check(f"遅い本体の読むだけの Bash: 期限で何も出さずに通す ({dt:.1f} 秒)", out.strip() == "" and dt < 4)
        verdict = '{"hookSpecificOutput": {"permissionDecision": "deny", "permissionDecisionReason": "engine said no"}}'
        out, dt = run(ev("Edit", file_path="/r/a.md"), 0, verdict)
        check("期限内に終わった本体の出力はそのまま 1 つだけ出る", out.strip() == verdict)
        out, dt = run(ev("Edit", file_path="/r/a.md"), 0)
        check("期限内に何も出さない本体 (通す) は何も出さない", out.strip() == "")
        rows = [json.loads(x) for x in (Path(td) / LOG_NAME).read_text().splitlines()]
        check("打ち切りは 1 回 1 行記録される (止めた 2 回・通した 1 回、 期限内の 2 回は記録しない)",
              [r["decision"] for r in rows] == ["deny", "deny", "pass"] and rows[0]["target"] == "/r/hooks/x.sh"
              and rows[0]["session"] == "s-1" and rows[2]["target"] == "pkill -f yes")

    # 網: 合成の repo と会話記録。 本人の発言の後に harness が打ち切った呼び出し 3 つ (守られた file・普通の file・読むだけの
    # Bash) と、 発言の前の 1 つ。 守られた file に差分が残る 1 つだけを、 1 回だけ差し戻す
    engine = str(Path(me).parent / "manuscript-claim-guard.py")
    if not os.path.isfile(engine):
        print("SKIP: 網の試験 (engine が隣に無い)")
    else:
        saved = dict(os.environ)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            repo = root / "repo"
            repo.mkdir()
            os.environ.update({STATE_ENV: str(root / "state"), "GIT_CONFIG_GLOBAL": os.devnull,
                               "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
            try:
                # 守られた file = 全体を守る印のある code (承認なしで通る言い直しの形は scan が何も出さない = 網も出さない)
                locked, plain, before = "gate.py", "README.md", "old.py"
                for name in (locked, before):
                    (repo / name).write_text("# agent-authority:file\nx = 1\n", encoding="utf-8")
                (repo / plain).write_text("Old value.\n", encoding="utf-8")
                g = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, check=True)  # noqa: E731
                g("init", "-q")
                g("add", "-A")
                g("commit", "-qm", "init")
                for name in (locked, before):
                    (repo / name).write_text("# agent-authority:file\nx = 2\n", encoding="utf-8")
                (repo / plain).write_text("New value.\n", encoding="utf-8")
                cmd = "~/.claude/hooks/manuscript-claim-guard.py"

                def use(tid, tool, **inp):
                    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": tool,
                                                                          "input": inp}]}}

                def cut(tid):
                    return {"type": "attachment", "attachment": {"type": "hook_cancelled", "toolUseID": tid,
                            "hookEvent": "PreToolUse", "command": cmd, "durationMs": 20050, "timedOut": True}}
                rows = [use("old", "Edit", file_path=str(repo / before)), cut("old"),
                        {"type": "user", "message": {"content": "直して"}},
                        use("t1", "Edit", file_path=str(repo / locked)), cut("t1"),
                        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}},
                        use("t2", "Edit", file_path=str(repo / plain)), cut("t2"),
                        use("t3", "Bash", command="ps aux | grep yes"), cut("t3"),
                        {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback: x"}}]
                tr = root / "t.jsonl"
                tr.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
                ev_stop = {"session_id": "net-1", "transcript_path": str(tr)}
                calls = unchecked_calls(str(tr))
                check("網: 今の turn の打ち切りだけを拾う (本人の発言の前の 1 つと、 Stop の差し戻しの境は数えない)",
                      [c["id"] for c in calls] == ["t1", "t2", "t3"])
                first = net_stop(ev_stop, engine)
                reason = json.loads(first)["reason"] if first else ""
                check("網: 守られた file に差分が残る打ち切りを差し戻す (普通の file と読むだけの Bash は出さない)",
                      locked in reason and plain not in reason and "ps aux" not in reason
                      and before not in reason)
                check("網: 同じ呼び出しは二度差し戻さない", net_stop(ev_stop, engine) is None)
                logged = [json.loads(x) for x in (root / "state" / LOG_NAME).read_text().splitlines()]
                check("網: 拾った打ち切りは timeouts.jsonl に harness-timeout として残る",
                      [r["decision"] for r in logged] == ["harness-timeout"] * 3)
                (repo / locked).write_text("# agent-authority:file\nx = 1\n", encoding="utf-8")
                rows.append({"type": "user", "message": {"content": "次"}})
                rows += [use("t4", "Edit", file_path=str(repo / locked)), cut("t4")]
                tr.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
                check("網: 戻されて差分の無い file は出さない", net_stop(ev_stop, engine) is None)
            finally:
                os.environ.clear()
                os.environ.update(saved)
    print(f"manuscript-claim-guard-deadline selftest: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    print(__doc__)
    sys.exit(2)
