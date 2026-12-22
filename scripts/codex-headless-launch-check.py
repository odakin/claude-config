#!/usr/bin/env python3
"""codex-headless-launch-check.py — 盲検の判定 session と掲示板の依頼の worker を、 本人に見えない形 (Codex の `codex exec`、 Claude の `claude -p` / `claude --bg`) で起こす Bash を起動の前に止め、 本人の app の一覧に出る起こし方を出す (本人の発言を引けば通す。 hook の engine)

Why (実測):
  - Codex (CLI 0.159.2): `codex exec` の thread は Codex アプリのどこにも出ない (状態 DB に source=exec で入り、 アプリの
    一覧は対話の種類だけを出す)。 本人が見ようとした Codex の仕事がアプリに何も出ず、 別の機械の session が同じ仕事を
    起こしかけた。
  - Claude: `claude -p` は一覧のどこにも出ず、 `claude --bg` は Remote Control を入れない限り出ない。 盲検の判定の窓を
    「隔離のため」 に見えない形で起こし、 起こした後に「一覧には出ません」 と伝えて済ませる形が繰り返された。 見えないことは
    隔離の手段ではない (ai-collaboration conventions/cold-eyes-isolation.md#visible-judge-window)。

述語 (PreToolUse の Bash):
  - 起動 = command の語としての `codex … exec` / `codex … e`、 `claude … -p` / `--print` / `--bg` / `--background`。
    引用符の中・heredoc の本文は数えない = commit message や文書の中の言及は起動でない (二重引用符の中の `$(…)` は
    実行されるので数える)。 `caffeinate -i` / `nohup` / `env -u X` / `timeout N` / 変数代入の後ろ、 path つきの形も拾う。
  - 盲検の判定に見える: command か、 `$(cat <file>)` / `< <file>` で渡す起動文に盲検の印 (`REVIEW-SPEC`・`RECHECK-SPEC`・
    `ROUND<n>-SPEC`・`review-sandbox`) がある / 作業 dir (`-C` / `--cd` / 前の `cd <dir>` / hook の cwd) に依頼書
    (SPEC_FILES) があるか、 封じた作業場の中 (lib/sealed_sandbox.py) / `exec resume <id>` の thread の作業 dir が同じ。
  - 掲示板の worker に見える: 同じ所に hand-off の印 (`handoff.txt`・"board worker"・`role-<…>`) がある。
  - 通す条件:
    · 本人の発言 = command の頭の `CLAUDE_HEADLESS_OWNER='<本人の発言そのまま>'` (Codex の起動でも同じ名)。 その文字列が、
      この会話の本人の最後の入力 (lib/owner_turn.py の latest_input = 本人が打って turn を始めた最後の文と、 その後に
      打った文) に在るときだけ通す。 言い換え・別の窓の発言・前の問いへの発言は通さない。 起こす側が書いた理由でも通さない
      (止めたかった回は毎回「隔離のため」 という理由を持っていた = 自由に書ける理由の欄では止まらない)。
    · Codex の掲示板の worker だけは、 依頼元が書いた理由でも通す: `CODEX_EXEC_REASON='<理由>'` (掲示板の `--surface
      background --headless-reason` が出す行の形) か `# [codex-exec-ok: <理由>]` (アプリの無い機械がある)。
    · 掲示板の worker を起こす手打ちの `claude --bg` は、 起動の行で Remote Control を入れていれば通す
      (`remoteControlAtStartup: true` / `--remote-control` = 本人が見ている一覧に出る)。
    · 封じた作業場で道具を試すだけなら `# [headless-test: <何を試すか>]`。 盲検の依頼書がある作業場・起動文が依頼書を
      指すときは効かない。
    後の 3 つは盲検の判定の起動には効かない。
  - 人のいない session (CLAUDE_CODE_ENTRYPOINT が sdk-*) では Claude の起動を判定しない (聞く相手がいない)。
  - 止めるときは exit 2、 stderr に代わりの起こし方を出す。

見えないもの: script の中・`bash -c` / `ssh` の引用符の中から起こす形、 印の無い起動文、 定期実行 (launchd が script を起こす =
Bash の呼び出しでない)。 掲示板の道具が中で起こす worker は、 掲示板の側が同じ条件を求める
(ai-collaboration board/CONTRACT.md#background-owner-words)。

故障は通す (読めない入力・例外 = exit 0)。 規約 = ai-collaboration cold-eyes-isolation.md#visible-judge-window /
board/CONTRACT.md#codex-worker-launch / conventions/multi-session-coordination.md#worker-surface-visibility。
env: CODEX_HEADLESS_LAUNCH_CHECK_DISABLE=1 (一時無効)。
self-test: python3 scripts/codex-headless-launch-check.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
try:
    import codex_threads as ct  # noqa: E402
except Exception:  # pragma: no cover - partial checkout
    ct = None
try:
    import owner_turn as ot  # noqa: E402
except Exception:  # pragma: no cover - partial checkout
    ot = None
try:
    import sealed_sandbox as ss  # noqa: E402
except Exception:  # pragma: no cover - partial checkout
    ss = None

RULE = "ai-collaboration/board/CONTRACT.md#codex-worker-launch"
BLIND_RULE = "ai-collaboration/conventions/cold-eyes-isolation.md#visible-judge-window"
SURFACE_RULE = "claude-config/conventions/multi-session-coordination.md#worker-surface-visibility"
LAUNCHER = os.path.join(HERE, "codex-app-launch.py")
SANDBOX_TOOL = os.path.join(os.path.dirname(os.path.dirname(HERE)), "ai-collaboration", "scripts", "make-review-sandbox.py")
PREFILTER = re.compile(r"codex|claude", re.I)
QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"|'[^']*'")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)
SEP = re.compile(r"&&|\|\||;|\||&|\(|\)|\n")
LEADING = {"do", "then", "else", "elif", "if", "while", "until", "{", "!", "time", "command", "builtin", "exec", "env", "nohup", "nice"}
WRAP_WITH_ARG = {"timeout": 1, "gtimeout": 1}
WRAP_WITH_FLAGS = {"caffeinate", "xargs"}
ENV_VALUE_FLAGS = {"-u", "-C", "-S"}
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
VALUE_OPTS = {"-c", "--config", "-m", "--model", "-p", "--profile", "-s", "--sandbox", "-C", "--cd", "-a", "--ask-for-approval",
              "--enable", "--disable", "-i", "--image", "--add-dir", "--remote", "--remote-auth-token-env", "--local-provider",
              "-o", "--output-last-message", "--output-schema", "--color", "--thread-source"}
CODEX_WORD = re.compile(r"^(?:\S*/)?codex$")
CLAUDE_WORD = re.compile(r"^(?:\S.*/)?claude(?:\.exe)?$|^\$\{?CLAUDE(?:_BIN|_CLI)?\}?$")
CLAUDE_HIDDEN = {"-p", "--print", "--bg", "--background"}
# subcommands and information flags of the claude CLI: they start no session
CLAUDE_SUB = {"auth", "mcp", "agents", "attach", "logs", "stop", "kill", "rm", "update", "doctor", "plugin", "config", "install",
              "remote-control", "setup-token", "daemon", "respawn", "project"}
CLAUDE_INFO = {"--help", "-h", "--version", "-v"}
BOARD_MARK = re.compile(r"handoff\.txt|board worker|(?<![\w/-])role-[a-z0-9][a-z0-9-]{2,}")
SPEC_MARK = re.compile(r"REVIEW-SPEC|RECHECK-SPEC|ROUND\d+-SPEC")
BLIND_MARK = re.compile(SPEC_MARK.pattern + r"|review-sandbox")
SPEC_FILES = ("REVIEW-SPEC.md", "RECHECK-SPEC.md")
VALUE = r"(\"[^\"]*\"|'[^']*'|[^\s;&|]+)"
REASON = re.compile(r"(?:^|[\s;&|(])CODEX_EXEC_REASON=" + VALUE)
OWNER = re.compile(r"(?:^|[\s;&|(])CLAUDE_HEADLESS_OWNER=" + VALUE)
OK_MARK = re.compile(r"\[codex-exec-ok:\s*([^\]]*?)\s*\]")
TEST_MARK = re.compile(r"\[headless-test:\s*([^\]]*?)\s*\]")
REMOTE_ON = re.compile(r"remoteControlAtStartup\\?[\"']?\s*:\s*true|(?<![\w-])--remote-control(?![\w-])")
CWD_OPT = re.compile(r"(?:^|\s)(?:-C|--cd)(?:\s+|=)(\"[^\"]*\"|'[^']*'|\S+)")
CD_CMD = re.compile(r"(?:^\s*|[;&|({]\s*|\n\s*|\b(?:then|do|else)\s+)(?:[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|[^\s;&|]*)\s+)*"
                    r"(?:cd|pushd)\s+(?:--\s+)?(\"[^\"]*\"|'[^']*'|[^\s;&|)]+)")
PROMPT_FILE = re.compile(r"\$\(\s*cat\s+(\"[^\"]*\"|'[^']*'|[^\s)]+)\s*\)|(?:^|\s)<\s*(\"[^\"]*\"|'[^']*'|[^\s<>;&|]+)")
VAR = re.compile(r"\$\{?([A-Za-z_]\w*)\}?")
VAR_SET = re.compile(r"(?:^|[\s;&|(])([A-Za-z_]\w*)=(\"[^\"`]*\"|'[^']*'|[^\s;&|\"'`()]+)")


def _unq(s: str) -> str:
    s = (s or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    return os.path.expanduser(s)


def blanked(cmd: str) -> str:
    """Heredoc bodies and quoted strings blanked; a quoted value right after `=` stays one word (`X='a b'` → `X=Q`), and a
    quoted path to the claude / codex binary stays the command word it is."""
    def one(m: re.Match) -> str:
        if m.group(1):
            return "=Q"
        body = m.group(2)[1:-1]
        if CODEX_WORD.match(body):
            return " codex "
        return " claude " if CLAUDE_WORD.match(body) and len(body) < 300 else " Q "
    return re.sub(r"(=)?(" + QUOTED.pattern + ")", one, HEREDOC.sub(" HEREDOC ", cmd))


def substitutions(cmd: str) -> list[str]:
    """The bodies of `$(…)` inside double quotes (they run, unlike the rest of a quoted string), outermost level."""
    out = []
    for m in QUOTED.finditer(HEREDOC.sub(" HEREDOC ", cmd)):
        q = m.group(0)
        i = q.find("$(") if q[0] == '"' else -1
        while i >= 0:
            depth, j = 1, i + 2
            while j < len(q) and depth:
                depth += {"(": 1, ")": -1}.get(q[j], 0)
                j += 1
            out.append(q[i + 2:j - 1])
            i = q.find("$(", j)
    return out


def command_words(cmd: str):
    """(command word, the tokens after it) of every segment that runs, past control words, assignments and wrappers."""
    for part in [cmd] + substitutions(cmd):
        for seg in SEP.split(blanked(part)):
            toks = seg.split()
            i = 0
            while i < len(toks):
                t, base = toks[i], os.path.basename(toks[i])
                if base == "env":
                    i += 1
                    while i < len(toks) and toks[i].startswith("-"):
                        i += 2 if toks[i] in ENV_VALUE_FLAGS else 1
                elif t in LEADING or ASSIGN.match(t):
                    i += 1
                elif base in WRAP_WITH_FLAGS:
                    i += 1
                    while i < len(toks) and toks[i].startswith("-"):
                        i += 1
                elif base in WRAP_WITH_ARG:
                    i += 1 + WRAP_WITH_ARG[base]
                else:
                    yield t, toks[i + 1:]
                    break


def exec_segments(cmd: str) -> list[list[str]]:
    """Token lists (after `exec`/`e`) of every `codex … exec` command word in the command."""
    found = []
    for word, toks in command_words(cmd):
        if not CODEX_WORD.match(word):
            continue
        j = 0
        while j < len(toks) and toks[j].startswith("-"):
            opt = toks[j]
            j += 2 if (opt in VALUE_OPTS and "=" not in opt) else 1
        if j < len(toks) and toks[j] in ("exec", "e"):
            found.append(toks[j + 1:])
    return found


def claude_launches(cmd: str) -> list[str]:
    """The hidden form (`-p`, `--bg`, …) of every `claude` command word that starts a session listed nowhere."""
    found = []
    for word, rest in command_words(cmd):
        if not CLAUDE_WORD.match(word) or (rest and rest[0] in CLAUDE_SUB) or any(t in CLAUDE_INFO for t in rest):
            continue
        forms = [t for t in rest if t in CLAUDE_HIDDEN]
        if forms:
            found.append(forms[-1])
    return found


def reason(cmd: str) -> str:
    m = REASON.search(cmd)
    if m and _unq(m.group(1)).strip():
        return _unq(m.group(1)).strip()
    m = OK_MARK.search(cmd)
    return m.group(1).strip() if m and m.group(1).strip() else ""


def owner_words(cmd: str) -> str:
    m = OWNER.search(HEREDOC.sub(" HEREDOC ", cmd))
    return " ".join(_unq(m.group(1)).split()) if m else ""


def owner_said(words: str, transcript: str) -> bool:
    """Whether the words stand in the owner's latest input of this conversation (a paraphrase, another window's words and
    words from before the owner's last prompt do not count: those answered something else)."""
    if not words or not transcript or ot is None:
        return False
    r = ot.find_quote(transcript, words)
    return bool(r.get("found") and r.get("in_latest"))


def _expand(path: str, cmd: str) -> str:
    """`$VAR` / `${VAR}` in a path, from the assignments written in the same command, then from the environment."""
    if "$" in path:
        local = {m.group(1): _unq(m.group(2)) for m in VAR_SET.finditer(cmd)}
        for _ in range(3):
            path = VAR.sub(lambda m: local.get(m.group(1)) or os.environ.get(m.group(1)) or m.group(0), path)
    return os.path.expanduser(path)


def launch_cwd(cmd: str, hook_cwd: str, codex: bool = True) -> str:
    """Where the started session works: codex's own `-C`, else the `cd`s of the command, else the hook's cwd (`-C` in a
    command that starts claude belongs to another tool, e.g. `git -C`)."""
    base = hook_cwd or os.getcwd()
    m = CWD_OPT.search(cmd) if codex else None
    if m:
        return os.path.join(base, _expand(_unq(m.group(1)), cmd))
    for d in CD_CMD.findall(HEREDOC.sub(" HEREDOC ", cmd)):
        base = os.path.join(base, _expand(_unq(d), cmd))   # join keeps an absolute d as it is
    return base


def prompt_texts(cmd: str, cwd: str) -> list[str]:
    out = []
    for m in PROMPT_FILE.finditer(cmd):
        p = _expand(_unq(m.group(1) or m.group(2) or ""), cmd)
        if not p:
            continue
        p = p if os.path.isabs(p) else os.path.join(cwd, p)
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                out.append(fh.read(65536))
        except OSError:
            continue
    return out


def resume_cwds(segments: list[list[str]]) -> list[str]:
    cwds = []
    for toks in segments:
        if "resume" not in toks or ct is None:
            continue
        rest = toks[toks.index("resume") + 1:]
        ids = [t for t in rest if re.fullmatch(r"[0-9a-f][0-9a-f-]{7,35}", t)]
        for tid in ids[:1]:
            try:
                full = ct.resolve(tid)
                rows = ct.thread_rows([full]) if full else []
                if rows and rows[0].get("cwd"):
                    cwds.append(rows[0]["cwd"])
            except Exception:
                pass
    return cwds


def spec_dir(d: str) -> bool:
    return bool(d) and any(os.path.isfile(os.path.join(d, n)) for n in SPEC_FILES)


def judge(cmd: str, hook_cwd: str = "", transcript: str = "") -> tuple[bool, str, dict]:
    """(block?, why, facts). Blocks a start its owner does not see (codex exec, claude -p / --bg) of a sealed-review judge
    or a board worker; the ways through are listed in the module docstring."""
    if not cmd or not PREFILTER.search(cmd):
        return False, "", {}
    segs, claude = exec_segments(cmd), claude_launches(cmd)
    if claude and os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
        claude = []
    if not segs and not claude:
        return False, "", {}
    cwd = launch_cwd(cmd, hook_cwd, codex=bool(segs))
    texts = [cmd] + prompt_texts(cmd, cwd)
    why, blind = [], False
    if any(BLIND_MARK.search(t) for t in texts):
        why.append("盲検の spec か作業場 (REVIEW-SPEC / review-sandbox) を渡している")
        blind = True
    else:   # a directory is looked at only when the words do not already say it
        for d in [cwd] + resume_cwds(segs):
            if spec_dir(d) or (d and ss is not None and ss.sealed(d)):
                why.append(f"作業 dir {d} が盲検の封じた作業場")
                blind = True
                break
    board = any(BOARD_MARK.search(t) for t in texts)
    if board:
        why.append("掲示板の worker の起動文 (hand-off) を渡している")
    facts = {"vendor": "claude" if claude else "codex", "blind": blind, "board": board, "quote": owner_words(cmd)}
    if not why or owner_said(facts["quote"], transcript):
        return False, "", facts
    if not blind and all((not segs or reason(cmd), not claude or REMOTE_ON.search(cmd))):
        return False, "", facts
    if blind and not any(SPEC_MARK.search(t) for t in texts) and not spec_dir(cwd):
        m = TEST_MARK.search(cmd)
        if m and m.group(1).strip():
            return False, "", facts
    return True, "、 ".join(why), facts


def find_issues(command: str, cwd: str = "") -> list[str]:
    """The predicate in the shape scripts/calibrate-bash-command-pattern.py calls (command → list, empty = pass). Without
    the hook's cwd, a launch that names the sandbox only through the session's working directory is not seen here."""
    block, why, _ = judge(command, cwd)
    return [why] if block else []


def message(why: str, facts: dict | None = None) -> str:
    f = facts or {}
    claude, blind = f.get("vendor") == "claude", bool(f.get("blind"))
    what = "盲検の判定の窓" if blind else "掲示板の worker"
    ways = []
    if claude:
        head = (f"⛔ Claude の{what}を、 本人に見えない形 (claude -p / --bg) で起こそうとしている ({why})。 この起動は本人の app の"
                "左の一覧に出ない = 進み具合も中身も本人が見られない (実測)。 見えないことは隔離の手段ではない。 代わりに:")
        ways.append(f"  - 見える窓で起こす: python3 {SANDBOX_TOOL} launch <slug> --model <m> --effort <e> が、 start_session の引数の"
                    "全部と `go` までの手順を出す (作業場がまだ無ければ先に create)" if blind else
                    "  - 掲示板の依頼の worker: board.py request (既にある依頼は launch --request <id>) --surface desktop が出す引数で start_session")
    else:
        head = (f"⛔ headless の codex exec で Codex の{what}を起こそうとしている ({why})。 codex exec の thread は Codex アプリの"
                "どこにも出ない = 本人が見られない (実測)。 代わりに:")
        if not blind:
            ways.append("  - 掲示板の依頼の worker: board.py request --to codex --to-session role-… (既定でアプリに出る形で起こす。"
                        " 別の機械なら --launch-host <機械>、 その機械の session が board.py launch --request <id>)")
        ways.append(f"  - 盲検の判定 session: python3 {LAUNCHER} start --sealed --cwd <sandbox> --prompt-file <起動文の file>"
                    " --model <m> --effort <e> [--network] (sandbox の外の指示 file を読むなら止まる)")
    ways.append("  - 見えない形がよければ、 起こす前に本人に聞く (「見えない形で起こしてよいですか。 理由 = …」)。 本人が選んだら、"
                " その発言をそのまま command の頭に書く: CLAUDE_HEADLESS_OWNER='<本人の発言>' " + ("claude …" if claude else "codex exec …")
                + " (この会話の本人の最後の入力と照らす。 起こす側が書いた理由では通らない)")
    if f.get("quote"):
        ways.append(f"    ⚠️ 引いた「{f['quote'][:60]}」 は、 この会話の本人の最後の入力に無い")
    if not claude and not blind:
        ways.append("  - 依頼元が headless を選ぶ事情があるなら (アプリの無い機械など): CODEX_EXEC_REASON='<理由>' codex exec …"
                    " (または # [codex-exec-ok: <理由>])。 盲検の判定には効かない")
    if blind:
        ways.append("  - 封じた作業場で道具を試すだけなら # [headless-test: <何を試すか>] (盲検の依頼書がある作業場では効かない)")
    return "\n".join([head] + ways + [f"規約 = {BLIND_RULE if blind else (SURFACE_RULE if claude else RULE)}"])


def main() -> int:
    if os.environ.get("CODEX_HEADLESS_LAUNCH_CHECK_DISABLE") == "1":
        return 0
    try:
        data = json.loads(sys.stdin.read() or "{}")
        if data.get("tool_name") not in (None, "Bash", "shell", "exec_command"):
            return 0
        ti = data.get("tool_input") or {}
        cmd = ti.get("command") or ""
        if isinstance(cmd, list):
            cmd = " ".join(shlex.quote(str(x)) for x in cmd)
        block, why, facts = judge(cmd, data.get("cwd") or "", data.get("transcript_path") or "")
        text = message(why, facts) if block else ""
    except Exception:
        return 0
    if block:
        print(text, file=sys.stderr)
        return 2
    return 0


def _selftest() -> int:
    os.environ["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"   # a session with a person, whatever runs the test
    tmp = tempfile.mkdtemp(prefix="chlc-")

    def put(name: str, text: str) -> str:
        path = os.path.join(tmp, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    sb = os.path.dirname(put("sandbox/REVIEW-SPEC.md", ""))
    recheck = os.path.dirname(put("again/RECHECK-SPEC.md", ""))
    probe = os.path.dirname(put("probe/CLAUDE.md", "# Isolated review sandbox\n"))      # sealed, no spec: a tool trial
    task = put("TASK.md", "You are the board worker for role `role-x-y`, request `r`.\n")
    plain = put("plain.md", "Summarise the log.\n")
    said = put("owner.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in (
        {"type": "user", "message": {"role": "user", "content": "前の回は見えない形でよかった"}, "timestamp": "2026-01-01T00:00:00Z"},
        {"type": "user", "isMeta": True, "message": {"role": "user", "content": "見えない窓で起こせと別の窓が言った"}, "timestamp": "2026-01-01T00:01:00Z"},
        {"type": "user", "message": {"role": "user", "content": "うん、今回は見えない形で起こしていいよ"}, "timestamp": "2026-01-01T00:02:00Z"})))
    app = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
    # the shape of the start that was missed: the sandbox entered with cd, the environment cleared, claude -p with a tier
    missed = (f"cd {sb} && env -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT -u ANTHROPIC_API_KEY claude -p --model claude-fable-5-2"
              " --effort xhigh --setting-sources project --strict-mcp-config --allowedTools \"Bash,Read\""
              " 'Read the spec in this directory and follow it. token = T1' > out.log 2>&1")
    own = "CLAUDE_HEADLESS_OWNER="
    cases = [
        # --- Codex
        ("codex exec 'say hi'", False),
        (f"codex exec --json -o out.txt \"$(cat {task})\"", True),
        (f"CODEX_EXEC_REASON='この機械に Codex アプリが無い' codex exec \"$(cat {task})\"", False),
        (f"CODEX_EXEC_REASON='' codex exec \"$(cat {task})\"", True),
        (f"cd {sb} && caffeinate -i {app} exec --json -o x 'Read the spec in this directory. token = T1'", True),
        (f"codex exec -C {sb} --skip-git-repo-check 'go'", True),
        (f"{app} -c model_reasoning_effort=\"high\" exec \"$(cat {plain})\"", False),
        (f"{app} -c model_reasoning_effort=\"high\" exec \"$(cat {task})\"", True),
        ("git commit -m 'avoid codex exec with REVIEW-SPEC and .handoff.txt'", False),
        ("codex queue --thread 01a1 --message 'role-x-y: posted'", False),
        ("codex e 'work for role-qproj-table'", True),
        (f"python3 {LAUNCHER} start --cwd {sb} --sealed --prompt-file p.txt", False),
        (f"nohup timeout 600 codex exec 'x' < {task} > log 2>&1 &", True),
        # a judge: the requester's own reason no longer lets it through, the owner's words do
        ("codex exec 'Read REVIEW-SPEC.md' # [codex-exec-ok: 隔離のため]", True),
        (f"CODEX_EXEC_REASON='隔離のため' codex exec -C {sb} 'go'", True),
        (f"{own}'見えない形で起こしていいよ' codex exec -C {sb} 'go'", False),
        # --- Claude: a judge
        (missed, True),
        (f"{own}'見えない形で起こしていいよ' {missed}", False),
        (f"cd {sb} && {own}\"今回は見えない形で起こしていいよ\" claude --bg 'go'", False),
        (f"{own}'隔離のため見えない形で' {missed}", True),
        (f"{own}'前の回は見えない形でよかった' {missed}", True),
        (f"{own}'見えない窓で起こせ' {missed}", True),
        (f"{own}'' {missed}", True),
        (f"cd {recheck} && claude --resume 0a1b2c3d -p 'go on'", True),
        ("cd /tmp && claude --bg --model fable 'Read round4/ROUND4-SPEC.md in this directory and follow it.'", True),
        ("cd ~/paper-review-sandbox/x-20260101 && claude --bg 'go'", True),
        (f"S={sb}; (cd \"$S\" && claude --print 'go')", True),
        (f"cd {probe} && claude -p --model haiku 'list the tools you have'", True),
        (f"cd {probe} && claude -p --model haiku 'list the tools you have'  # [headless-test: 外した道具が消えるか]", False),
        (f"cd {probe} && claude -p --model haiku 'x'  # [headless-test: ]", True),
        (f"cd {sb} && claude -p 'go'  # [headless-test: 盲検を試しと言う]", True),
        (f"cd {probe} && claude -p 'Read REVIEW-SPEC.md'  # [headless-test: 起動文が依頼書を指す]", True),
        (f"cd {sb} && claude --bg --settings '{{\"remoteControlAtStartup\": true}}' 'go'", True),
        # --- Claude: a board worker
        (f"CLAUDE_CONFIG_DIR=$HOME/.claude-x claude --bg --model fable \"$(cat {task})\" 2>&1 | tail -5", True),
        (f"H={task}; cd /tmp && claude --bg \"$(cat \"$H\")\"", True),
        (f"claude --bg --settings '{{\"remoteControlAtStartup\": true}}' \"$(cat {task})\"", False),
        (f"claude --bg --settings '{{\"remoteControlAtStartup\": false}}' \"$(cat {task})\"", True),
        (f"{own}'今回は見えない形で起こしていいよ' claude --bg \"$(cat {task})\"", False),
        (f"CODEX_EXEC_REASON='Codex の欄の理由' claude --bg \"$(cat {task})\"", True),
        # --- Claude: neither (tool trials, other subcommands, mentions)
        ("cd /tmp && env -u ANTHROPIC_API_KEY timeout 90 claude -p --model haiku 'Reply with exactly: OK' 2>&1 | tail -3", False),
        (f"claude -p \"$(cat {plain})\"", False),
        (f"cd {sb} && ls && git log -p -1", False),
        (f"cd {sb} && claude mcp list && mkdir -p notes", False),
        ("claude stop 0a1b2c3d; claude attach 0a1b2c3d  # role-x-y の worker", False),
        ("git commit -m \"docs: claude --bg で REVIEW-SPEC を読ませない\"", False),
        ("cat > note.md <<'EOF'\ncd ~/paper-review-sandbox/x && claude -p 'Read REVIEW-SPEC.md'\nEOF\nwc -l note.md", False),
        ("echo \"claude -p 'Read REVIEW-SPEC.md'\" | tee note.md", False),
        # a substitution inside double quotes runs; a quoted path is still the command word
        ("OUT=\"$(cd ~/paper-review-sandbox/x && claude -p 'go')\"", True),
        (f"cd {sb} && \"/opt/x/Application Support/Claude/claude.app/Contents/MacOS/claude\" -p 'go'", True),
    ]
    fails = 0
    for cmd, want in cases:
        got, why, facts = judge(cmd, hook_cwd=tmp, transcript=said)
        ok = got == want and (not got or "代わりに:" in message(why, facts))
        fails += not ok
        print(("PASS " if ok else "FAIL ") + f"{'block' if want else 'pass '} | {cmd.replace(tmp, '$TMP')[:300]}".replace("\n", "⏎") + (f"  [{why}]" if got else ""))

    def check(ok: bool, label: str) -> None:
        nonlocal fails
        fails += not ok
        print(("PASS " if ok else "FAIL ") + label)

    facts = {"vendor": "claude", "blind": True, "quote": "隔離のため"}
    check("codex-app-launch.py start --sealed" in message("x"), "Codex を止める文に、 アプリに出る起こし方がある")
    check(all(w in message("x", facts) for w in ("make-review-sandbox.py launch", "CLAUDE_HEADLESS_OWNER", "本人の最後の入力に無い")),
          "Claude の判定の窓を止める文に、 見える窓の起こし方・聞き方・引いた文が在らないことがある")
    check("CODEX_EXEC_REASON" not in message("x", {"vendor": "codex", "blind": True}), "Codex の判定の窓を止める文は、 理由の欄を勧めない")
    check(judge(missed, tmp, "")[0] and judge(f"{own}'見えない形で起こしていいよ' {missed}", tmp, "")[0], "会話記録が渡らなければ、 引いた発言は数えない")
    os.environ["CLAUDE_CODE_ENTRYPOINT"] = "sdk-cli"
    check(not judge(missed, tmp, said)[0] and judge(f"codex exec -C {sb} 'go'", tmp, said)[0], "人のいない session では Claude の起動を判定しない (Codex は今までどおり)")
    print("ALL PASS" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--selftest"]:
        raise SystemExit(_selftest())
    raise SystemExit(main())
