#!/usr/bin/env python3
"""session_background_tasks.py — 1 つの Claude Code session が仕掛けて今も生きている背景の作業 (Bash の run_in_background・前景から背景へ移った command・Monitor) を並べ、 見張りか・Monitor の残り秒を付ける (照合の道具 child-wrap-check.py と締めの手順 conventions/closing-sweep.md#stop-own-watches の共通の部品。 `<id|self>` で CLI)。

Why (実測): desktop app は、 session の背景の作業が生きている間はその session の archive を断る。 断りの文は
「agent の作業・Remote Control・配達待ちの message・背景の作業」 を並べるだけで、 どれかを言わない。 背景の作業を
session の記憶で数えると漏れる (Monitor は turn が終わっても期限まで生き、 期限が来ると session を起こす。 閉じた依頼に
仕掛けた掲示板の watch は何時間も終わらない)。 親が照合の道具で「畳んでよい」 と読んだ直後に app が断る食い違いの元。

How:
  - 生きている作業 = session の engine の process (live の registry の pid) の直下の shell。 command の形は 2 つある (実測、
    同じ版の窓に並ぶ): `<sh> -c source …/shell-snapshots/snapshot-…` (shell の snapshot がある窓) と
    `<sh> -c -l … && eval '…' < /dev/null && pwd -P >| …` (無い窓 = login shell で起こす)。 形に依らず、 fd 1 が
    `tasks/<id>.output` の子も作業と数える。 呼んだ側の process の祖先 (前景で走っているこの command) は数えない。
  - 作業でない子 = MCP の server・hook・git の補助。 どれも fd 0 が engine とつながった socket か pipe (実測)。 作業の
    shell の fd 0 は /dev/null。 だから、 fd 0 が socket でも pipe でもないのに上のどちらの形でもない子は「見分けられない」
    として 1 件に数え、 「無い」 と言わない (形が次に変わったときも黙って「無い」 にならないため。 実測: 2 つめの形を
    知らなかった版は、 見張りが動いている窓に「無い」 と答えた)。 すぐ終わる子を拾わないよう、 1 秒後にも居るものだけ。
  - 名前 = 会話記録: Bash の結果「Command running in background with ID: <id>」「moved to the background (ID: <id>)」、
    Monitor の結果「Monitor started (task <id>, expires in …|timeout <n>ms|persistent …)」。 終わり = task の知らせの
    <status> (completed / failed / killed / stopped) と TaskStop の「Successfully stopped task: <id>」。
  - shell と作業の対応: shell の fd 1 が `tasks/<id>.output` (背景の Bash は生きている間開いている。 前景の command も
    同じ形で開く = 会話記録に背景の記録が無ければ前景)。 Monitor の file は終わるまで作られない = shell の
    `eval '<command>'` を Monitor の command と照合する。 `ps` は command を vis(3) の形で出す (tab・改行 = `\\011`・
    `\\012`、 backslash = `\\\\`、 日本語の byte = `M-f`・`M^W`、 実測) ので、 記録の command を同じ形にしてから比べる
    (生の文字列で比べると、 複数行の Monitor が一致しない = 実測)。
  - subagent の Bash・Monitor も session の engine の直下に並び、 記録は subagent の会話記録
    (`<session>/subagents/agent-<id>.jsonl`) にある = 両方を読み、 どれが仕掛けたかを `by` に出す。 `self` は
    subagent から回しても親の session を指す (env の session id が親の)。
  - 見張り = Monitor と、 command の形が WATCH_FORMS (掲示板の watch・touching --wait、 照合の --wait / --wait-due、
    起動の確かめの --wait-first-turn、 一般形 = `*-watch.sh` の script と、 `.py` の道具の名の直後の `watch` の段) のもの
    (引用符の中の語は見ない)。 ほかは計算などとして「止めない」 側に出す。
  - session が turn の途中 (registry の status が busy / waiting) なら、 出力の file を持つのに会話記録に背景の記録の
    無い shell (= 前景の command) は数えない。 file を持たず照合できない shell は数える (照合し損ねた Monitor を落とさない)。
読めないとき (ps・lsof が無い、 registry に pid が無い) は None = 「無い」 と言わない。 見ないもの: workflow・cron の
予約・Remote Control・keep awake (app は数えるが engine 直下の shell にならない or 形を確かめていない)。
Usage:
  session_background_tasks.py <self|local_…|transcript id> [--json]
      exit 0 = 生きている背景の作業なし / 1 = ある (見張りには TaskStop の 1 行が付く) / 2 = 数えられない /
      3 = 作業と分かるものは無いが、 見分けられない子が在る = 「無い」 とは言えない (畳む側は「残す」 と読む)
  session_background_tasks.py --selftest
"""
from __future__ import annotations

import calendar
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import session_model as sm  # noqa: E402

START_BG = re.compile(r"Command running in background with ID: (\w+)")
MOVED_BG = re.compile(r"moved to the background \(ID: (\w+)\)")
MON_START = re.compile(r"Monitor started \(task (\w+), ([^)]*)\)")
NOTE_BLOCK = re.compile(r"<task-notification>(.*?)</task-notification>", re.S)
NOTE_ID = re.compile(r"<task-id>(\w+)</task-id>")
NOTE_END = re.compile(r"<status>(completed|failed|killed|stopped)</status>")
STOPPED = re.compile(r"Successfully stopped task: (\w+)")
# The two command forms of the shells the Bash tool and Monitor start: with a shell snapshot, and without one (a login
# shell; no snapshot path anywhere, so the first form alone counted a window with two live watches as "none", measured).
SHELL = re.compile(r"^(?:\S*/)?(?:zsh|bash|sh)\s+-c\s+.*(?:shell-snapshots/snapshot-|\beval '.*\bpwd -P >\|)", re.S)
SHELL_C = re.compile(r"^(?:\S*/)?(?:zsh|bash|sh)\s+-c\s")
HELPERS = re.compile(r"^(?:\S*/)?caffeinate(?:\s|$)")  # the engine's own helper with stdin on /dev/null (keeps the machine awake)
EVAL_BODY = re.compile(r"\beval '((?:[^']|'\\\\?'')*)'")
QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"|'[^']*'")
# The watches this layer's tools start (the same command segment; quoted strings are blanked first, so a summary that
# says "watch" is not one). A Monitor is always a watch.
# COORDINATION_FORMS = the coordination watches (the board, the close check, the launch check): every worker runs one,
# they wait on the board or on another window, and they say nothing about whether the worker still has work. The fold
# judgment (child-wrap-check --finished) does not count them as work. Any other live background work (computing, or a
# watch on something outside the board, such as the owner folding a section in an app) keeps the child from the fold
# (measured: a worker's watch that waited for the owner to fold a section was live, the fold judgment read
# the worker as idle, and the requester stopped the watch and folded the worker; nothing noticed the owner's fold after).
COORDINATION_FORMS = (
    re.compile(r"\bboard\.py\b[^\n|;&]*?\swatch(?:\s|$)"),
    re.compile(r"\bboard\.py\b[^\n|;&]*?\stouching\b[^\n|;&]*?\s--wait\b"),
    re.compile(r"\bchild-wrap-check\.py\b[^\n|;&]*?\s--wait(?:-due)?\b"),
    re.compile(r"\bsession-launch-check\.py\b[^\n|;&]*?\s--wait-first-turn\b"),
)
WATCH_FORMS = COORDINATION_FORMS + (
    # the general forms of the other layers' watches: a `*-watch.sh` script and a tool's `watch` subcommand right after
    # its name (measured: an inbox watch script and another tool's `watch` run, both started in the background, were
    # sorted as "not a watch", so the closing step left them running and they blocked the requester's archive)
    re.compile(r"\b[\w.-]+-watch\.sh\b"),
    re.compile(r"\b[\w.-]+\.py['\"]?\s+watch(?:\s|$)"),
)
SOON_S = 60  # a watch that expires within this many seconds: wait instead of asking anyone to stop it


def _epoch(ts: str) -> float:
    try:
        return float(calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")))
    except (ValueError, TypeError):
        return 0.0


def _duration(spec: str) -> tuple[float | None, bool]:
    """(seconds, persistent) from the Monitor start's parenthesis: 'expires in 4m 30s …' / 'timeout 15000ms' / 'persistent …'."""
    s = (spec or "").strip()
    if s.startswith("persistent"):
        return None, True
    m = re.match(r"timeout (\d+)ms", s)
    if m:
        return int(m.group(1)) / 1000, False
    m = re.match(r"expires in ((?:\d+\s*[hms]\s*)+)", s)
    if m:
        unit = {"h": 3600, "m": 60, "s": 1}
        return float(sum(int(n) * unit[u] for n, u in re.findall(r"(\d+)\s*([hms])", m.group(1)))), False
    return None, False


def _texts(e: dict) -> list[str]:
    """Texts of one transcript entry where a task notification can arrive (not tool results, not the assistant)."""
    out = []
    a = e.get("attachment")
    if isinstance(a, dict) and isinstance(a.get("prompt"), str):
        out.append(a["prompt"])
    if isinstance(e.get("content"), str):
        out.append(e["content"])
    if e.get("type") == "user":
        c = (e.get("message") or {}).get("content")
        if isinstance(c, str):
            out.append(c)
        elif isinstance(c, list):
            out += [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
    return out


def _result_text(b: dict) -> str:
    c = b.get("content")
    if isinstance(c, list):
        return " ".join(x.get("text", "") for x in c if isinstance(x, dict))
    return str(c or "")


def scan_transcript(path: str) -> dict[str, dict]:
    """task id -> {kind: bash|monitor, command, description, started (ISO), expires_at (epoch|None), persistent, ended}."""
    uses: dict[str, dict] = {}
    tasks: dict[str, dict] = {}
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return tasks
    with fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            ts = str(e.get("timestamp") or "")
            content = (e.get("message") or {}).get("content")
            if e.get("type") == "assistant" and isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        uses[str(b.get("id") or "")] = {"name": str(b.get("name") or ""), "input": b.get("input") or {}}
                continue
            if e.get("type") == "user" and isinstance(content, list):
                for b in content:
                    if not (isinstance(b, dict) and b.get("type") == "tool_result"):
                        continue
                    text, use = _result_text(b), uses.get(str(b.get("tool_use_id") or ""), {})
                    inp = use.get("input") or {}
                    m = START_BG.search(text) or MOVED_BG.search(text)
                    if m and use.get("name") == "Bash":
                        tasks[m.group(1)] = {"kind": "bash", "command": str(inp.get("command") or ""),
                                             "description": str(inp.get("description") or ""), "started": ts,
                                             "expires_at": None, "persistent": False, "ended": ""}
                    m = MON_START.search(text)
                    if m and use.get("name") == "Monitor":
                        dur, persistent = _duration(m.group(2))
                        tasks[m.group(1)] = {"kind": "monitor", "command": str(inp.get("command") or ""),
                                             "description": str(inp.get("description") or ""), "started": ts,
                                             "expires_at": (_epoch(ts) + dur) if dur is not None and ts else None,
                                             "persistent": persistent, "ended": ""}
                    for sid in STOPPED.findall(text) if use.get("name") == "TaskStop" else []:
                        if sid in tasks:
                            tasks[sid]["ended"] = ts or "stopped"
            for t in _texts(e):
                for blk in NOTE_BLOCK.findall(t):
                    if NOTE_END.search(blk):
                        for sid in NOTE_ID.findall(blk):
                            if sid in tasks:
                                tasks[sid]["ended"] = ts or "ended"
    return tasks


def _ps() -> dict[int, dict] | None:
    try:
        out = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,command="], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    procs = {}
    for ln in out.splitlines():
        parts = ln.strip().split(None, 2)
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            procs[int(parts[0])] = {"ppid": int(parts[1]), "command": parts[2] if len(parts) > 2 else ""}
    return procs


def _stdio(pids: list[int]) -> tuple[dict[int, str], dict[int, str]]:
    """(pid -> what fd 0 is, pid -> the path fd 1 writes to). fd 0 = "link" (a socket or a pipe: the engine talks to it) or
    the path. lsof (its full path too: a hook's PATH may lack /usr/sbin), else /proc; ({}, {}) when neither can be read."""
    if not pids:
        return {}, {}
    stdin, files = {}, {}
    for exe in ("lsof", "/usr/sbin/lsof"):
        try:
            out = subprocess.run([exe, "-a", "-d", "0,1", "-Fftn", "-p", ",".join(map(str, pids))],
                                 capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        cur, fd, typ = None, "", ""
        for ln in out.splitlines():
            if ln.startswith("p") and ln[1:].isdigit():
                cur, fd, typ = int(ln[1:]), "", ""
            elif ln.startswith("f"):
                fd, typ = ln[1:], ""
            elif ln.startswith("t"):
                typ = ln[1:]
            elif ln.startswith("n") and cur is not None:
                if fd == "0":
                    stdin[cur] = "link" if typ.lower() in ("unix", "pipe", "fifo", "sock", "ipv4", "ipv6") else ln[1:]
                elif fd == "1":
                    files[cur] = ln[1:]
        return stdin, files
    for p in pids:
        for fd, into in (("0", stdin), ("1", files)):
            try:
                name = os.readlink(f"/proc/{p}/fd/{fd}")
            except OSError:
                continue
            into[p] = "link" if fd == "0" and name.startswith(("pipe:", "socket:")) else name
    return stdin, files


def _task_id(path: str) -> str:
    """The background task id in an fd 1 path `…/tasks/<id>.output`; '' for anything else."""
    head, base = os.path.split(path or "")
    return base[:-len(".output")] if base.endswith(".output") and os.path.basename(head) == "tasks" else ""


def _unknown(command: str, stdin: str | None, readable: bool) -> bool:
    """A direct child of the engine that is in neither shell form and has no task output file: may it be background work?
    Servers, hooks and git helpers have a socket or a pipe on fd 0, a background shell has /dev/null (measured). With no
    fd to read at all (no lsof, no /proc), only a `<sh> -c` child counts as unknown."""
    if HELPERS.match(command):
        return False
    if stdin is None:
        return not readable and bool(SHELL_C.match(command))
    return stdin != "link"


def _ancestors(procs: dict[int, dict], pid: int) -> set[int]:
    out, seen = set(), 0
    while pid in procs and seen < 64:
        out.add(pid)
        pid, seen = procs[pid]["ppid"], seen + 1
    return out


def vis(text: str) -> str:
    """The command as macOS `ps` prints it (vis(3)): backslash = `\\\\`, tab / newline / other control bytes = `\\ooo`,
    a byte >= 0x80 = `M-c` or `M^c` (measured: `\\011`, `\\012`, `M-fM^WM-%` for a Japanese character). Comparing in this
    form matches a multi-line Monitor command, which the raw text never equals (measured)."""
    out = []
    for b in (text or "").encode("utf-8", "replace"):
        if b == 0x5C:
            out.append("\\\\")
        elif b < 0x20 or b == 0x7F:
            out.append(f"\\{b:03o}")
        elif b >= 0x80:
            c = b & 0x7F
            out.append("M^" + chr(c ^ 0x40) if c < 0x20 or c == 0x7F else "M-" + chr(c))
        else:
            out.append(chr(b))
    return "".join(out)


VIS_TOKEN = re.compile(r"\\\\|\\[0-7]{3}|M-.|M\^.", re.S)


def unvis(text: str) -> str:
    """vis(3) back to the text. `ps` writes control bytes as `\\ooo` and backslash as `\\\\` in any locale, and bytes
    >= 0x80 as `M-c` / `M^c` only when the locale is not UTF-8 (measured: the Bash tool's shell, no LANG, printed
    `M-gM-5…`; a Python child, whose locale Python coerces to UTF-8, printed the Japanese as is). Both forms come back."""
    out = bytearray()
    pos = 0
    for m in VIS_TOKEN.finditer(text or ""):
        out += text[pos:m.start()].encode("utf-8", "replace")
        t = m.group(0)
        if t == "\\\\":
            out.append(0x5C)
        elif t[0] == "\\":
            out.append(int(t[1:], 8) & 0xFF)
        elif t[1] == "-":
            out.append((ord(t[2]) | 0x80) & 0xFF)
        else:
            out.append(((ord(t[2]) ^ 0x40) | 0x80) & 0xFF)
        pos = m.end()
    out += (text or "")[pos:].encode("utf-8", "replace")
    return out.decode("utf-8", "replace")


def eval_body(command: str) -> str:
    """The eval'd command of a Bash-tool shell as `ps` shows it (vis form, the shell's `'\\''` quoting undone)."""
    m = EVAL_BODY.search(command or "")
    return m.group(1).replace("'\\\\''", "'").replace("'\\''", "'") if m else ""


def transcripts(path: str) -> list[tuple[str, str]]:
    """(source, path): the session's transcript and its subagents' (`<session>/subagents/agent-<id>.jsonl`): a subagent's
    Bash and Monitor run under the session's engine, but are recorded in the subagent's own transcript (measured)."""
    out = [("", path)] if path else []
    if path and path.endswith(".jsonl"):
        for p in sorted(glob.glob(os.path.join(path[:-len(".jsonl")], "subagents", "agent-*.jsonl"))):
            out.append(("subagent " + os.path.basename(p)[len("agent-"):-len(".jsonl")][:8], p))
    return out


def recorded_tasks(path: str) -> dict[str, dict]:
    """task id -> its scan_transcript record with `by` (whose transcript recorded it: '' or 'subagent <id>')."""
    recorded: dict[str, dict] = {}
    for source, p in transcripts(path):
        for tid, rec in scan_transcript(p).items():
            recorded.setdefault(tid, dict(rec, by=source))
    return recorded


def _has_form(command: str, forms: tuple) -> bool:
    masked = QUOTED.sub(" ", command or "")
    return any(p.search(masked) for p in forms)


def is_watch(kind: str, command: str) -> bool:
    return kind == "monitor" or _has_form(command, WATCH_FORMS)


def is_coordination_watch(kind: str, command: str) -> bool:
    """A board / close-check / launch-check watch (COORDINATION_FORMS). A Monitor is not one (it watches anything)."""
    return kind != "monitor" and _has_form(command, COORDINATION_FORMS)


def tasks_at(path: str, as_of: str) -> list[dict]:
    """The session's background work live at `as_of` (ISO), read from its transcripts only (a replay: started before,
    not ended or ended after, a Monitor not expired). The same keys as list_tasks; pid is None. A task whose end the
    transcript does not record (the session was closed mid-task) counts as live."""
    at = as_of[:19]
    out = []
    for tid, rec in recorded_tasks(path).items():
        if not rec["started"] or rec["started"][:19] > at:
            continue
        end = rec["ended"]
        if end and (not end[:1].isdigit() or end[:19] <= at):
            continue
        if rec["expires_at"] is not None and rec["expires_at"] <= _epoch(as_of):
            continue
        kind, cmd = rec["kind"], rec["command"]
        out.append({"id": tid, "kind": kind, "pid": None, "by": rec["by"],
                    "what": rec["description"] or " ".join(cmd.split())[:90],
                    "watch": is_watch(kind, cmd), "coordination": is_coordination_watch(kind, cmd),
                    "persistent": rec["persistent"],
                    "expires_in": max(0, int(rec["expires_at"] - _epoch(as_of))) if rec["expires_at"] else None,
                    "note": "会話記録からの再生"})
    return out


def _session_row(target: str) -> dict | None:
    t = (target or "").strip()
    if t == "self":
        t = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if not t:
        return None
    try:
        rows = [r for r in sm.resolve(t) if r.get("pid")]
    except Exception:
        return None
    return rows[0] if len(rows) == 1 else None


def why_uncountable(target: str = "") -> str:
    """Why list_tasks returned None, as one sentence naming the cause (measured: three causes shared one line, and a
    window closing itself could not tell which of them it had to fix)."""
    t = (target or "").strip()
    t = (os.environ.get("CLAUDE_CODE_SESSION_ID") or "") if t == "self" else t
    if not t:
        return "session の id が分からない (環境変数 CLAUDE_CODE_SESSION_ID が無い) = 完全な id を渡す"
    try:
        rows = [r for r in sm.resolve(t) if r.get("pid")]
    except Exception as exc:
        return f"動いている窓の一覧 (registry) を読めない ({type(exc).__name__})"
    if not rows:
        return "動いている窓の一覧 (registry) に、 この session の process が無い = 窓は終わっているか、 別の機械に在る"
    if len(rows) > 1:
        return (f"同じ id に当たる process が {len(rows)} つある (pid " + "・".join(str(r["pid"]) for r in rows)
                + ") = どれか 1 つに決まらない。 要らない方が終わっているかを ps で見る")
    return "ps か lsof が使えない" if _ps() is None else "数え直すと数えられる (読んだ瞬間だけ読めなかった)"


def list_tasks(target: str = "", *, row: dict | None = None, path: str | None = None, procs: dict | None = None,
               files: dict | None = None, now: float | None = None, me: int | None = None,
               stdin: dict | None = None) -> list[dict] | None:
    """The session's live background work: [{id, kind, what, watch, expires_in, persistent, pid, note}], None = cannot count.
    A direct child that cannot be told apart is a row of kind "unknown" (not a watch, not coordination): every caller that
    asks "is anything alive" then keeps the window. `row` / `path` / `procs` / `files` / `stdin` / `me` are for tests
    (default: the live registry, ps, lsof, this process)."""
    row = row or _session_row(target)
    if not row or not isinstance(row.get("pid"), int):
        return None
    live = procs is None
    procs = _ps() if live else procs
    if procs is None:
        return None
    now = time.time() if now is None else now
    path = path if path is not None else (row.get("path") or sm.transcript_path(row["sessionId"]) or "")
    recorded = recorded_tasks(path)
    mine = _ancestors(procs, os.getpid() if me is None else me)
    kids = [p for p, d in procs.items() if d["ppid"] == row["pid"] and p not in mine]
    if files is None:
        stdin, files = _stdio(kids)
    stdin = stdin or {}
    shells = [p for p in kids if SHELL.match(procs[p]["command"]) or _task_id(files.get(p, ""))]
    odd = [p for p in kids if p not in shells and _unknown(procs[p]["command"], stdin.get(p), bool(stdin or files))]
    if odd and live:  # a child that ends at once is not background work: keep only those still there a second later
        time.sleep(1)
        again = _ps() or {}
        odd = [p for p in odd if (again.get(p) or {}).get("command") == procs[p]["command"]]
    busy = str(row.get("status") or "") in ("busy", "waiting")
    out = []
    for p in sorted(shells):
        body = eval_body(procs[p]["command"])
        tid = _task_id(files.get(p, ""))
        rec = recorded.get(tid) if tid else None
        if rec is None and not tid:  # no output file = a Monitor (or a background Bash not yet matched): match by command
            text = unvis(body).strip()
            hits = [(k, r) for k, r in recorded.items() if r["command"].strip() and not r["ended"]
                    and (r["command"].strip() == text or vis(r["command"]).strip() == body.strip())]
            hits.sort(key=lambda kr: (kr[1]["kind"] == "monitor", kr[1]["started"]))  # a Monitor first, then the latest
            if hits:
                tid, rec = hits[-1]
        if rec is None and tid and busy:
            continue  # an output file with no background record while the session is mid-turn = its foreground command
        kind = rec["kind"] if rec else "bash"
        cmd = rec["command"] if rec else unvis(body or procs[p]["command"])
        exp = rec.get("expires_at") if rec else None
        out.append({"id": tid or f"pid {p}", "kind": kind, "pid": p, "by": (rec or {}).get("by", ""),
                    "what": (rec.get("description") if rec else "") or " ".join(cmd.split())[:90],
                    "watch": is_watch(kind, cmd), "coordination": is_coordination_watch(kind, cmd),
                    "persistent": bool(rec and rec.get("persistent")),
                    "expires_in": max(0, int(exp - now)) if exp else None,
                    "note": "" if rec else "会話記録に背景の記録が無い (前景から移った command か、 記録の前に読んだ)"
                            if tid else "会話記録と照合できない shell"})
    for p in sorted(odd):
        out.append({"id": f"pid {p}", "kind": "unknown", "pid": p, "by": "", "what": " ".join(unvis(procs[p]["command"]).split())[:90],
                    "watch": False, "coordination": False, "persistent": False, "expires_in": None,
                    "note": "背景の作業かどうか見分けられない子 = 「無い」 とは言えない"})
    return out


def exit_code(rows: list[dict] | None) -> int:
    """0 = none / 1 = some are alive / 2 = cannot count / 3 = only children that cannot be told apart (not "none")."""
    if rows is None:
        return 2
    return 0 if not rows else 1 if any(t["kind"] != "unknown" for t in rows) else 3


def describe(t: dict) -> str:
    if t["kind"] == "unknown":
        return f"{t['id']}  「{t['what']}」  {t['note']}"
    kind = "Monitor" if t["kind"] == "monitor" else "Bash"
    bits = [f"{t['id']}  {kind}「{t['what']}」" + (f" ({t['by']} が仕掛けた)" if t.get("by") else "")]
    if t["watch"]:
        left = ("期限なし (TaskStop まで)" if t["persistent"] else f"あと {t['expires_in']} 秒で期限切れ"
                if t["expires_in"] is not None else "")
        bits.append("見張り" + (f"・{left}" if left else ""))
    else:
        bits.append("見張りでない (計算など) = 止めない")
    if t.get("note"):
        bits.append(t["note"])
    return "  ".join(bits)


def headline(tasks: list[dict]) -> str:
    """What the rows say in one phrase: work is alive, or only that "none" cannot be said."""
    if any(t["kind"] != "unknown" for t in tasks):
        return "背景の作業が生きている (app は archive を断る)"
    return "背景の作業が無いとは言えない (見分けられない子の process が在る)"


def child_next_step(tasks: list[dict]) -> str:
    """The parent's next move for a child whose background work is still alive (one line)."""
    watches = [t for t in tasks if t["watch"]]
    odd = [t for t in tasks if t["kind"] == "unknown"]
    others = [t for t in tasks if not t["watch"] and t["kind"] != "unknown"]
    out = []
    if watches:
        soon = [t for t in watches if t["expires_in"] is not None and t["expires_in"] <= SOON_S]
        if len(soon) == len(watches):
            out.append(f"見張りは {max(t['expires_in'] for t in soon)} 秒以内に期限切れ = 子に message を送らずに待ってから畳む")
        else:
            ids = " ".join(t["id"] for t in watches)
            out.append(f"子に 1 通で頼む:「背景の見張り {ids} を TaskStop で止めて、 ほかは何もせず turn を終えて」"
                       " (止めた後に `--wait` で turn の終わりを待つ)")
    if others:
        out.append("見張りでない背景の作業 (" + ", ".join(t["id"] for t in others) + ") は終わるまで待つ"
                   " (動いている間は app が archive を断る。 子の報告にその名前と、 止めてよいかがあるかを見る)")
    if odd:
        out.append("見分けられない子 (" + ", ".join(t["id"] for t in odd) + ") は残す = 子に「動かしている背景の作業は何か」 を 1 行で聞き、"
                   " 形を session_background_tasks.py の SHELL か HELPERS に足す")
    return " / ".join(out)


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__.split("Usage:")[1].strip())
        return 2
    rows = list_tasks(args[0])
    if rows is None:
        print(f"⚠️ {args[0]} の背景の作業を数えられない: {why_uncountable(args[0])}。 「無い」 とは言えない")
        return 2
    if "--json" in argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    elif not rows:
        print(f"🔎 {args[0]} の背景の作業: 生きているものは無い")
    elif exit_code(rows) == 3:
        print(f"⚠️ {args[0]} の背景の作業は分からない: 見分けられない子が {len(rows)} 件 = 「無い」 とは言えないので、 窓を残す: "
              + " / ".join(describe(t) for t in rows))
    else:
        print(f"🔎 {args[0]} の背景の作業: {len(rows)} 件が生きている")
        for t in rows:
            print("  - " + describe(t) + (f"  → TaskStop {t['id']}" if t["watch"] and not t["id"].startswith("pid ") else ""))
        if any(t["watch"] for t in rows):
            print("  見張りは TaskStop で止める。 見張りでないものは止めずに、 依頼元への報告に名前を書く")
    return exit_code(rows)


def selftest() -> int:
    import tempfile

    fails = []

    def ok(label: str, cond: bool) -> None:
        print(("ok: " if cond else "NG: ") + label)
        if not cond:
            fails.append(label)

    def use(i: str, name: str, inp: dict, ts: str) -> str:
        return json.dumps({"type": "assistant", "timestamp": ts, "message": {"content": [
            {"type": "tool_use", "id": i, "name": name, "input": inp}]}})

    def res(i: str, text: str, ts: str) -> str:
        return json.dumps({"type": "user", "timestamp": ts, "message": {"content": [
            {"type": "tool_result", "tool_use_id": i, "content": text}]}})

    def note(tid: str, status: str | None, ts: str) -> str:
        body = f"<task-notification>\n<task-id>{tid}</task-id>\n" + (f"<status>{status}</status>\n" if status else "<event>x</event>\n")
        return json.dumps({"type": "attachment", "timestamp": ts, "attachment": {"type": "queued_command", "prompt": body + "</task-notification>"}})

    watch_cmd = "python3 ~/b/board.py watch --root /r --agent claude --session s --request R1"
    calc_cmd = "python3 long_calc.py --n 9"
    mon_cmd = "until test -f /tmp/x; do\n\tsleep 5\ndone; echo 完了"  # multi-line, a tab, a Japanese word (measured form)
    lines = [
        use("u1", "Bash", {"command": watch_cmd, "description": "Watch the board request", "run_in_background": True}, "2026-01-01T00:00:00.000Z"),
        res("u1", "Command running in background with ID: bwatch01. Output is being written to: /t/tasks/bwatch01.output", "2026-01-01T00:00:01.000Z"),
        use("u2", "Bash", {"command": calc_cmd, "description": "Run the long calculation"}, "2026-01-01T00:00:02.000Z"),
        res("u2", "Command did not complete within its 120s timeout and was moved to the background (ID: bcalc002).", "2026-01-01T00:02:02.000Z"),
        use("u3", "Monitor", {"command": mon_cmd, "description": "wait for the file", "timeout_ms": 300000}, "2026-01-01T00:03:00.000Z"),
        res("u3", "Monitor started (task bmon0003, expires in 5m unless the source ends first; you get one notice at expiry)", "2026-01-01T00:03:00.000Z"),
        use("u4", "Monitor", {"command": "tail -f /x | grep --line-buffered E", "description": "old monitor", "timeout_ms": 60000}, "2026-01-01T00:03:10.000Z"),
        res("u4", "Monitor started (task bmon0004, expires in 1m unless the source ends first)", "2026-01-01T00:03:10.000Z"),
        note("bmon0004", "completed", "2026-01-01T00:04:10.000Z"),
        note("bmon0003", None, "2026-01-01T00:04:20.000Z"),  # an event only: the monitor keeps running
        use("u5", "Bash", {"command": "sleep 999", "description": "stopped one", "run_in_background": True}, "2026-01-01T00:05:00.000Z"),
        res("u5", "Command running in background with ID: bstop005.", "2026-01-01T00:05:01.000Z"),
        use("u6", "TaskStop", {"task_id": "bstop005"}, "2026-01-01T00:05:30.000Z"),
        res("u6", "Successfully stopped task: bstop005 (sleep 999)", "2026-01-01T00:05:31.000Z"),
        use("u7", "Bash", {"command": "python3 board.py note --summary 'we watch it later'", "run_in_background": True}, "2026-01-01T00:06:00.000Z"),
        res("u7", "Command running in background with ID: bnote007.", "2026-01-01T00:06:01.000Z"),
        use("u8", "Monitor", {"command": "sleep 20; echo ok", "description": "short probe", "timeout_ms": 45000}, "2026-01-01T00:06:30.000Z"),
        res("u8", "Monitor started (task bmon0008, expires in 45s unless the source ends first)", "2026-01-01T00:06:30.000Z"),
    ]
    with tempfile.TemporaryDirectory() as td:
        tr = os.path.join(td, "s.jsonl")
        with open(tr, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.makedirs(os.path.join(td, "s", "subagents"))
        with open(os.path.join(td, "s", "subagents", "agent-abcdef1234567890.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(use("v1", "Bash", {"command": "sleep 300", "description": "subagent's wait", "run_in_background": True},
                         "2026-01-01T00:06:40.000Z") + "\n"
                     + res("v1", "Command running in background with ID: bsub0009.", "2026-01-01T00:06:41.000Z") + "\n")
        rec = scan_transcript(tr)
        ok("background Bash, moved-to-background Bash and Monitors are recorded", set(rec) >= {"bwatch01", "bcalc002", "bmon0003", "bmon0004", "bstop005"})
        ok("a Monitor's expiry is its start + 'expires in 5m'", rec["bmon0003"]["expires_at"] == _epoch("2026-01-01T00:03:00") + 300)
        ok("a notification with a status ends the task", bool(rec["bmon0004"]["ended"]))
        ok("an event-only notification does not end the monitor", rec["bmon0003"]["ended"] == "")
        ok("TaskStop's success ends the task", bool(rec["bstop005"]["ended"]))
        ok("durations: '4m 30s' / 'timeout 15000ms' / persistent", _duration("expires in 4m 30s unless") == (270.0, False)
           and _duration("timeout 15000ms") == (15.0, False) and _duration("persistent — runs until TaskStop") == (None, True))

        def sh(body: str) -> str:  # as `ps` prints a Bash-tool shell: the shell's quoting, then vis(3)
            return vis("/bin/zsh -c source /h/.claude/shell-snapshots/snapshot-zsh-1-x.sh 2>/dev/null || true && eval '"
                       + body.replace("'", "'\\''") + "' < /dev/null && pwd -P >| /tmp/claude-1-cwd")
        ok("vis matches the measured ps form (tab, newline, backslash, a Japanese character)",
           vis('echo "a\tb \\ 日"\nsleep 1') == 'echo "a\\011b \\\\ M-fM^WM-%"\\012sleep 1')
        ok("unvis brings back both ps forms (meta notation, and the UTF-8 locale's raw Japanese)",
           unvis('echo "a\\011b \\\\ M-fM^WM-%"\\012x') == 'echo "a\tb \\ 日"\nx' == unvis('echo "a\\011b \\\\ 日"\\012x'))
        procs = {
            100: {"ppid": 1, "command": "claude --output-format stream-json"},
            201: {"ppid": 100, "command": sh(watch_cmd)},
            202: {"ppid": 100, "command": sh(calc_cmd)},
            203: {"ppid": 100, "command": sh(mon_cmd)},
            204: {"ppid": 100, "command": "node /x/server.mjs"},
            205: {"ppid": 100, "command": sh("git status")},          # a foreground command (no background record)
            206: {"ppid": 100, "command": sh("python3 me.py")},       # this process's own shell (an ancestor)
            207: {"ppid": 206, "command": "python3 me.py"},
            208: {"ppid": 100, "command": sh("python3 board.py note --summary 'we watch it later'")},
            209: {"ppid": 100, "command": sh("sleep 20; echo ok")},
            210: {"ppid": 100, "command": sh("sleep 300")},                                # the subagent's background Bash
            211: {"ppid": 100, "command": sh("tail -f /y | grep --line-buffered Z")},     # no file, no record
        }
        utf8 = dict(procs)  # the same shells as a UTF-8 locale's ps prints them: control bytes octal, Japanese as is
        utf8[203] = {"ppid": 100, "command": sh(mon_cmd).replace(vis("完了"), "完了")}
        files = {201: "/t/tasks/bwatch01.output", 202: "/t/tasks/bcalc002.output", 205: "/t/tasks/bfg00005.output",
                 206: "/t/tasks/bme00006.output", 208: "/t/tasks/bnote007.output", 210: "/t/tasks/bsub0009.output"}
        now = _epoch("2026-01-01T00:07:00")
        idle = {"sessionId": "s", "pid": 100, "status": "idle"}
        got = list_tasks(row=idle, path=tr, procs=procs, files=files, now=now, me=207)
        by = {t["id"]: t for t in got or []}
        ok("the board watch is a watch", by.get("bwatch01", {}).get("watch") is True)
        ok("the general forms: a *-watch.sh script and a tool's watch subcommand are watches",
           is_watch("bash", "bash ~/x/scripts/inbox-desk-watch.sh role-a") and is_watch("bash", "python3 ~/x/scripts/desk-tool.py watch --desk d1"))
        ok("... a calculation, a watch word as an option value, and one inside a quoted summary are not",
           not is_watch("bash", "python3 heavy.py --n 3") and not is_watch("bash", "python3 tool.py run --mode watch")
           and not is_watch("bash", "python3 board.py note --summary 'watch it'"))
        ok("the moved-to-background calculation is not a watch", by.get("bcalc002", {}).get("watch") is False)
        ok("the Monitor (no file) is matched by its command, with seconds left",
           by.get("bmon0003", {}).get("kind") == "monitor" and by["bmon0003"]["expires_in"] == 60)
        ok("an MCP server is not a background task", not any(t["pid"] == 204 for t in got))
        ok("this command's own shell is not counted", not any(t["pid"] == 206 for t in got))
        ok("'watch' inside a quoted summary is not a watch", by.get("bnote007", {}).get("watch") is False)
        ok("an idle session's shell with no record is still listed (with a note)", any(t["pid"] == 205 and t["note"] for t in got))
        busy = dict(idle, status="busy")
        got_b = list_tasks(row=busy, path=tr, procs=procs, files=files, now=now, me=207)
        ok("a busy session's foreground command is not counted", not any(t["pid"] == 205 for t in got_b or []))
        ok("a busy session's background tasks are still counted", {"bwatch01", "bcalc002", "bmon0003"} <= {t["id"] for t in got_b or []})
        ok("a busy session's shell with no file and no record is counted (a Monitor the match missed is not dropped)",
           any(t["pid"] == 211 for t in got_b or []))
        ok("the multi-line Monitor is matched in the ps (vis) form", by.get("bmon0003", {}).get("pid") == 203)
        got_u = list_tasks(row=busy, path=tr, procs=utf8, files=files, now=now, me=207)
        ok("... and in the UTF-8 locale's form (Japanese not escaped)",
           any(t["id"] == "bmon0003" and t["pid"] == 203 for t in got_u or []))
        ok("a subagent's background task is counted and says who started it",
           by.get("bsub0009", {}).get("by") == "subagent abcdef12" and "subagent abcdef12" in describe(by["bsub0009"]))
        ok("no registry pid = cannot count (None), not 'none'", list_tasks(row={"sessionId": "s", "status": "idle"}, path=tr, procs=procs, files=files) is None)
        step = child_next_step([by["bwatch01"], by["bcalc002"]])
        ok("next step names the watch to stop and says to wait for the calculation", "bwatch01" in step and "TaskStop" in step
           and "bcalc002" in step and "終わるまで待つ" in step)
        soon = list_tasks(row=idle, path=tr, procs={100: procs[100], 209: procs[209]}, files={}, now=_epoch("2026-01-01T00:07:00"), me=1)
        ok("a short probe Monitor (45 s) about to expire = wait, no message",
           len(soon or []) == 1 and soon[0]["expires_in"] == 15 and "待ってから畳む" in child_next_step(soon))
        ok("describe says how long a watch has left", "あと 60 秒" in describe(by["bmon0003"]))
        ok("the board watch is a coordination watch; a calculation, a Monitor and a general *-watch.sh are not",
           by["bwatch01"]["coordination"] is True and by["bcalc002"]["coordination"] is False
           and by["bmon0003"]["coordination"] is False and not is_coordination_watch("bash", "bash x/fold-trial-watch.sh"))
        # the form without a shell snapshot (a login shell), and children that cannot be told apart
        def sh2(body: str) -> str:
            return vis("/bin/zsh -c -l ${BASH_VERSINFO+false}${ZSH_VERSION+false} || { \\builtin [ \"$PWD\" = \"${X-}\" ] || \\builtin exit 126; };"
                       " \\builtin setopt NO_EQUALS 2>/dev/null || true && { \\builtin unalias -- 'which'; } >/dev/null 2>&1 || true && eval '"
                       + body.replace("'", "'\\''") + "' < /dev/null && pwd -P >| /tmp/claude-1-cwd")
        new = {100: procs[100], 204: procs[204],
               301: {"ppid": 100, "command": sh2(watch_cmd)}, 302: {"ppid": 100, "command": sh2(mon_cmd)},
               303: {"ppid": 100, "command": sh2("git status")}, 304: {"ppid": 100, "command": "bash /h/.claude/hooks/x.sh"}}
        nfiles = {301: "/t/tasks/bwatch01.output", 303: "/t/tasks/bfg00005.output"}
        nstdin = {204: "link", 301: "/dev/null", 302: "/dev/null", 303: "/dev/null", 304: "link"}
        got_n = {t["id"]: t for t in list_tasks(row=busy, path=tr, procs=new, files=nfiles, stdin=nstdin, now=now, me=1) or []}
        ok("the form without a shell snapshot: the board watch and the Monitor are counted, with their names",
           set(got_n) == {"bwatch01", "bmon0003"} and got_n["bwatch01"]["watch"] is True and got_n["bmon0003"]["kind"] == "monitor")
        ok("... a server and a hook (a socket on fd 0) are not, and the foreground command of a busy session is not", len(got_n) == 2)
        ok("both forms side by side are counted", {"bwatch01", "bcalc002"} <= {t["id"] for t in list_tasks(
            row=idle, path=tr, procs={100: procs[100], 202: procs[202], 301: new[301]}, now=now, me=1,
            files={202: files[202], 301: nfiles[301]}, stdin={}) or []})
        odd = {100: procs[100], 204: procs[204], 401: {"ppid": 100, "command": "/bin/zsh --new-form run 'sleep 9'"},
               402: {"ppid": 100, "command": "/x/wrapper --task sleep 300"}, 403: {"ppid": 100, "command": "/usr/bin/caffeinate -i -t 300"}}
        ostdin = {204: "link", 401: "/dev/null", 402: "/dev/null", 403: "/dev/null"}
        got_o = list_tasks(row=idle, path=tr, procs=odd, files={402: "/t/tasks/bsub0009.output"}, stdin=ostdin, now=now, me=1) or []
        kinds = {t["pid"]: t for t in got_o}
        ok("a child in no known form with /dev/null on fd 0 is reported as unknown, not dropped", kinds.get(401, {}).get("kind") == "unknown")
        ok("a child in no known form that writes a task's output file is that task", kinds.get(402, {}).get("id") == "bsub0009")
        ok("the engine's keep-awake helper and a server are not unknown", set(kinds) == {401, 402})
        only = [kinds[401]] if 401 in kinds else []
        ok("exit codes: none 0 / alive 1 / cannot count 2 / only unknown 3",
           [exit_code(x) for x in ([], got_o, None, only)] == [0, 1, 2, 3])
        ok("the headline does not say an unknown child is work", "無いとは言えない" in headline(only) and "生きている" in headline(got_o))
        ok("an unknown child is neither a watch nor coordination, and the next step says to keep the window",
           bool(only) and only[0]["watch"] is False and only[0]["coordination"] is False
           and "見分けられない" in describe(only[0]) and "残す" in child_next_step(only) and "TaskStop" not in child_next_step(only))
        blind = {100: procs[100], 204: procs[204], 401: {"ppid": 100, "command": "/bin/sh -c some-new-form"}}
        ok("with no fd readable at all, a `sh -c` child in no known form is unknown (a server is not)",
           [t["pid"] for t in list_tasks(row=idle, path=tr, procs=blind, files={}, stdin={}, now=now, me=1) or []] == [401])
        ended, began = rec["bstop005"]["ended"], rec["bstop005"]["started"]
        ok("replay: a stopped task is live from its start until its stop, not before or after",
           "bstop005" in {t["id"] for t in tasks_at(tr, began)} and "bstop005" not in {t["id"] for t in tasks_at(tr, ended)}
           and tasks_at(tr, "2025-01-01T00:00:00") == [])
        ok("replay: a subagent's task is read too", any(t["by"] == "subagent abcdef12" for t in tasks_at(tr, "2026-01-01T23:00:00")))
    # why nothing could be counted: each cause has its own sentence, and two processes under one id are named
    real, sid = sm.resolve, os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    try:
        ok("why: no session id → says so", "CLAUDE_CODE_SESSION_ID" in why_uncountable("self"))
        sm.resolve = lambda t: [{"pid": None, "status": "(not live)"}]
        ok("why: no process for the session → the window ended or runs elsewhere", "process が無い" in why_uncountable("abcd1234"))
        sm.resolve = lambda t: [{"pid": 11}, {"pid": 22}]
        ok("why: two processes under one id → both pids named", "11・22" in why_uncountable("abcd1234"))

        def broken(t):
            raise OSError("x")
        sm.resolve = broken
        ok("why: an unreadable registry → says so", "読めない" in why_uncountable("abcd1234"))
    finally:
        sm.resolve = real
        if sid is not None:
            os.environ["CLAUDE_CODE_SESSION_ID"] = sid
    print(("selftest: FAIL " + ", ".join(fails)) if fails else "selftest: all pass")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
