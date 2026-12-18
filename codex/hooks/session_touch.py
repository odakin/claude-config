#!/usr/bin/env python3
"""Track repositories touched by Codex and enforce the completion Git gate.

This is a turn-end forcing function, not an auto-commit or auto-push engine.
PreToolUse captures repository baselines before Bash/apply_patch work and
records when each tool call ran. Stop counts only the dirty paths this thread
could have written (a tracked write, or a file whose ctime falls inside one of
its tool calls that could write there; a command that outlived its call ends
when the rollout records its exit), drops a path another session's transcript names at that moment, or
wrote through a script it ran then, while this thread's never names it, and
counts a commit only when its
Agent-Session trailer or its time is this thread's. Other sessions' changes
in a shared checkout get one notice a day and never hold the turn
(odakin-prefs plans/2026-12-09-codex-window-cannot-close-policy.md, measured:
three windows could not close for other windows' untracked files). It then
checks the repositories whose own state changed, compares local HEAD with the
configured upstream's live remote head (every repository is asked at the same
time, a slow query gets a second connection, and no answer within the check's
own time limit is unresolved, never a pass), and
asks Codex for one continuation when unresolved Git state remains. The head
comparison is skipped when the upstream is a local non-bare checkout that has
the tracked branch checked out and refuses a push to it (Git's default), because
no push can land there; a review copy cloned from a local working tree is the
usual case. Task-created dirt is still reported.

Semantic rule: CONVENTIONS.md#completion-git-gate.
Codex coverage: codex/PARITY.md#completion-git-gate-hook.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shlex
import signal
import stat
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Generator, NamedTuple

try:
    import fcntl
except ImportError:
    fcntl = None  # Legacy gate still runs where locking is unavailable.

PRUNE_AGE_SECONDS = 30 * 24 * 60 * 60
PATCH_PATH_RE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.MULTILINE)
ACK_RE = re.compile(r"git-gate-ack ([0-9a-f]{64})")
GRACE_SECONDS = 5.0          # ctime and hook clocks on one machine; covers the write just before the hook returns
MAX_INTERVALS = 4000         # tool-call intervals kept per thread (oldest dropped)
OVERLAP_SECONDS = 10.0       # another session's call naming a path within this distance of its ctime
CALL_SLACK_SECONDS = 1.0     # another session's call around a ctime (its transcript stamps the call, not the write)
OVERLAP_BUDGET_SECONDS = 3.0 # transcript reading time per Stop; unread = the path stays this thread's
TRANSCRIPT_TAIL_BYTES = 4 * 1024 * 1024  # read from the end of each recently written transcript
# A command that leaves work running after the call returns: everything later counts until the thread ends.
BACKGROUND_RE = re.compile(r"(?:^|[\s;(|])(?:nohup|setsid|disown|launchctl|osascript|screen|tmux|open)\s"
                           r"|(?<![&>|<0-9])&(?![&>])")
SNAPSHOT_BYTES = 16 * 1024 * 1024
STOP_SECONDS = 9.5           # all of one Stop check; hooks.json kills the hook at 12 s, and a killed hook checks nothing
HEDGE_SECONDS = 3.0          # a live remote query still unanswered after this gets a second, unshared connection
# Quoted text where the shell reads it: a backslash outside quotes takes the next character along.
QUOTED_RE = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"", re.DOTALL)
# With the quoted texts replaced by Q: a comment or $'...', whose quote can pair with a later one and hide what lies
# between (a comment's own start is still seen).
HIDING_RE = re.compile(r"(?:^|[\s;&|()<>])#|\$Q")
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2[ \t]*$", re.DOTALL | re.MULTILINE)
# A quoted text or here-document that a shell runs, or that starts processes it need not wait for.
SHELL_BODY_RE = re.compile(r"(?:^|[\s;&|(/])(?:(?:ba|z|da|k)?sh|eval)(?=[\s<;|&)]|$)"
                           r"|\b(?:Popen|child_process|posix_spawn|os\.(?:system|spawn)|shell\s*=\s*True)")
# An exec result inside a tool output that still names its session: the process outlived the call. The chunk id tells
# a result from a later copy of it, and a process number that is used again from the first process.
EXEC_SESSION_RE = re.compile(r'(?:\\*"chunk_id\\*":\s*\\*"(\w+)\\*"[^{}]*?)?\\*"session_id\\*":\s*(\d+)')
CELL_RUNNING_RE = re.compile(r'Script running with cell ID ([^\s\\"]+)')
CELL_WAIT_RE = re.compile(r'"cell_id"\s*:\s*"([^"]+)"')
# Codex code-mode tool calls that change no file in a checkout. exec_command is judged by its command.
HARMLESS_TOOLS = {"update_plan", "view_image", "mcp__codex_app__list_threads", "mcp__codex_app__list_projects",
                  "mcp__codex_app__read_thread", "mcp__codex_app__wait_threads", "mcp__codex_app__set_thread_archived",
                  "mcp__codex_app__set_thread_title", "mcp__codex_app__send_message_to_thread"}
JS_TOOL_RE = re.compile(r"\btools\.([A-Za-z_]\w*)")
JS_STRING_RE = re.compile(r"""\"(?:[^"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`""", re.DOTALL)
# exec_command({cmd: "a literal", other: plain values}), nothing else in the object.
JS_EXEC_RE = re.compile(rf"""\btools\.exec_command\(\s*\{{(?:\s*\w+\s*:\s*(?:{JS_STRING_RE.pattern}|[\w.]+)\s*,)*?"""
                        rf"""\s*cmd\s*:\s*(?P<cmd>{JS_STRING_RE.pattern})\s*"""
                        rf"""(?:,\s*\w+\s*:\s*(?:{JS_STRING_RE.pattern}|[\w.]+)\s*)*,?\s*\}}\s*\)""", re.DOTALL)
# The sed scripts that print lines, drop them from the output or substitute in it.
SED_READ_RE = re.compile(r"""(?:[\s;]*(?:(?:\d+|\$|/[^/]*/)(?:,(?:\d+|\$|/[^/]*/))?\s*[pdq]"""
                         r"""|s([/|\#,])(?:(?!\1).)*\1(?:(?!\1).)*\1[gp\d]*(?=[\s;]|$)))+[\s;]*""")
# Programs that only read (their options that write are refused in reading_command).
READING_PROGRAMS = {"cat", "head", "tail", "wc", "rg", "grep", "ls", "stat", "date", "hostname", "shasum", "cut", "sort",
                    "uniq", "tr", "echo", "printf", "print", "test", "[", "true", "false", "jq", "cd", "pwd", "sleep", "diff",
                    "cmp", "nl", "basename", "dirname", "which", "sed", "find", "file", "exit"}
# Git commands that leave the working tree as it is (push and fetch move refs, not files).
READING_GIT = {"status", "log", "show", "diff", "rev-parse", "rev-list", "ls-remote", "ls-files", "ls-tree", "merge-base",
               "cat-file", "for-each-ref", "check-ignore", "check-attr", "blame", "grep", "describe", "push", "fetch"}
# A simple argv or a chain of simple Git commands only. Shell expansions,
# redirects, variables, and unfamiliar forms cannot establish path ownership.
SHELL_SPECIAL = re.compile(r"[\n\r;&|<>$`*?{}()~#\\]")
GIT_COMMIT_RE = re.compile(r"(?:^|[;&|]\s*|\s)git(?:\s+-C\s+\S+)?\s+commit(?:\s|$)")
GIT_PUSH_RE = re.compile(r"(?:^|[;&|]\s*|\s)git(?:\s+-C\s+\S+)?\s+push(?:\s|$)")


def read_event() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def state_dir() -> Path:
    value = os.environ.get("CODEX_SESSION_TOUCH_STATE_DIR")
    return Path(value) if value else Path.home() / ".codex" / "state" / "claude-config-session-touch"


def state_key(event: dict[str, Any]) -> str:
    session_id = str(event.get("session_id", ""))
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


def state_path(event: dict[str, Any]) -> Path:
    return state_dir() / f"{state_key(event)}.json"


def _load_stop_first():
    """git の止め方の部品 (claude-config の scripts/lib/stop_first.run = subprocess.run と同じ呼び方で、 時間切れは終了の合図
    SIGTERM が先 = 作業 tree・index・ref を書いている途中で殺された git が lock を残さない)。 読めなければ subprocess.run。"""
    import os as os_
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_stop_first", os_.path.join(os_.path.dirname(os_.path.realpath(__file__)), os_.pardir, os_.pardir, "scripts", "lib", "stop_first.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run
    except Exception:
        return subprocess.run


_run_stop_first = _load_stop_first()


def run_git(root: str | Path, *args: str, timeout: int = 8) -> subprocess.CompletedProcess[str] | None:
    try:
        return _run_stop_first(
            ["git", "-C", str(root), *args],
            check=False,
            capture_output=True,
            text=True,
            errors="surrogateescape",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def git_root(path: Path) -> Path | None:
    candidate = path if path.is_dir() else path.parent
    while not candidate.exists() and candidate.parent != candidate:
        candidate = candidate.parent
    result = run_git(candidate, "rev-parse", "--show-toplevel", timeout=3)
    if result is None or result.returncode != 0:
        return None
    value = result.stdout.strip()
    return Path(value) if value else None


def command_text(event: dict[str, Any]) -> str:
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""
    value = tool_input.get("command", tool_input.get("patch", ""))
    return value if isinstance(value, str) else ""


def command_paths(command: str, cwd: Path) -> set[Path]:
    paths: set[Path] = set()
    try:
        tokens = shlex.split(command, comments=False, posix=True)
    except ValueError:
        tokens = command.split()
    for index, token in enumerate(tokens[:-1]):
        if token in {"-C", "cd"}:
            value = Path(tokens[index + 1])
            paths.add(value if value.is_absolute() else cwd / value)
    return paths


def command_directory(event: dict[str, Any]) -> Path:
    tool_input = event.get("tool_input")
    workdir = tool_input.get("workdir") if isinstance(tool_input, dict) else None
    return Path(workdir if isinstance(workdir, str) else str(event.get("cwd", "."))).resolve()


def target_repositories(event: dict[str, Any]) -> set[Path]:
    cwd = command_directory(event)
    command = command_text(event)
    paths: set[Path] = {cwd}
    if event.get("tool_name") == "apply_patch":
        for target in PATCH_PATH_RE.findall(command):
            path = Path(target)
            paths.add(path if path.is_absolute() else cwd / path)
    elif event.get("tool_name") == "Bash":
        paths.update(command_paths(command, cwd))
    return {root for path in paths if (root := git_root(path.resolve())) is not None}


def literal_git_inspection(verb: str, args: list[str]) -> bool:
    if verb == "status":
        return all(arg in {"--short", "--branch", "-sb", "-s", "-b", "--porcelain", "--porcelain=v1",
                           "--porcelain=v2", "--untracked-files=all"} for arg in args)
    if verb == "rev-parse":
        return args in (["HEAD"], ["--verify", "HEAD"], ["--abbrev-ref", "HEAD"], ["--show-toplevel"],
                        ["--absolute-git-dir"], ["--is-inside-work-tree"])
    if verb == "ls-remote":
        args = args[1:] if args[:1] == ["--exit-code"] else args
        return (len(args) == 2 and args[0] == "origin"
                and re.fullmatch(r"refs/heads/[A-Za-z0-9_./-]+", args[1]) is not None)
    return False


def secondary_git_inspection(event: dict[str, Any], roots: set[Path], primary: Path) -> Path | None:
    """Recognize literal Git inspections confined to one provably secondary worktree."""
    if event.get("tool_name") != "Bash":
        return None
    try:
        cwd = command_directory(event)
        target = None
        for component in command_text(event).split("&&"):
            if SHELL_SPECIAL.search(component):
                return None
            words = shlex.split(component)
            if words[:1] != ["git"]:
                return None
            directory = cwd
            args = words[1:]
            if len(args) >= 3 and args[0] == "-C":
                directory = (cwd / args[1]).resolve()
                args = args[2:]
            if not args or not literal_git_inspection(args[0], args[1:]):
                return None
            root = git_root(directory)
            if root not in roots or root == primary or (target is not None and target != root):
                return None
            target = root
        return target
    except (OSError, RuntimeError, ValueError):
        return None


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _close_open_call(state: dict[str, Any], now: float) -> None:
    start = state.pop("open_call", None)
    if isinstance(start, (int, float)) and now >= start:
        calls = state.setdefault("calls", [])
        calls.append([float(start), float(now)])
        del calls[:-MAX_INTERVALS]


def leaves_work_running(command: str) -> bool:
    """Whether the command leaves work running after the call returns. The marks count where the shell reads them: not
    inside a quoted text or a here-document, unless a shell runs that text or the text starts processes."""
    if not BACKGROUND_RE.search(command):
        return False
    if SHELL_BODY_RE.search(command):
        return True
    bare = QUOTED_RE.sub("Q", HEREDOC_RE.sub(r"\3", command))
    return bool(BACKGROUND_RE.search(bare) or HIDING_RE.search(bare))


def record_call(state: dict[str, Any], event: dict[str, Any], before: bool, now: float | None = None) -> None:
    """Remember when this thread could write: a PreToolUse opens a call, the next hook event closes it."""
    now = time.time() if now is None else now
    _close_open_call(state, now)
    if before:
        state["open_call"] = now
        if leaves_work_running(command_text(event)):
            prior = state.get("open_ended_from")
            state["open_ended_from"] = min(prior, now) if isinstance(prior, (int, float)) else now


def rollout_path(event: dict[str, Any]) -> Path | None:
    """The thread's own rollout: the event's transcript_path when supplied, else the file named by its session id."""
    given = event.get("transcript_path")
    if isinstance(given, str) and given:
        return Path(given)
    session = event.get("session_id")
    if not isinstance(session, str) or not re.fullmatch(r"[0-9A-Za-z-]{8,}", session):
        return None
    value = os.environ.get("CODEX_SESSION_TOUCH_ROLLOUT_DIRS")
    names = value.split(os.pathsep) if value is not None else ["~/.codex/sessions"]
    for base in names:
        try:
            for path in Path(os.path.expanduser(base)).rglob(f"rollout-*{session}*.jsonl"):
                return path
        except OSError:
            continue
    return None


class Call(NamedTuple):
    start: float
    end: float
    text: str
    cwd: str


def rollout_calls(event: dict[str, Any], now: float) -> list[Call] | None:
    """The thread's own calls from its rollout. None when it cannot be read (the hook-time windows apply)."""
    path = rollout_path(event)
    if path is None:
        return None
    try:
        size = path.stat().st_size
        with path.open("rb") as stream:
            stream.seek(max(0, size - TRANSCRIPT_TAIL_BYTES))
            lines = stream.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    return session_calls(lines, now)


def session_calls(lines: list[str], now: float) -> list[Call]:
    """Every tool call in a Codex rollout or a Claude transcript, with the time it could still act. A Codex command
    that outlived its call (the output names its exec session) ends at its recorded exit, or at a later poll that
    returned its exit code; a code cell that outlived its call ends at the `wait` that returned its result. Without
    that, or without an output yet, the call runs to now."""
    started: dict[str, tuple[float, str, str, str]] = {}
    done: list[tuple[float, float, str, str, str, str]] = []
    exits: dict[str, list[float]] = {}
    for line in lines:
        if not any(mark in line for mark in ('"tool_use', '"tool_result"', '_call', '"CommandExecution"')):
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        at = _iso_seconds(record.get("timestamp"))
        payload, message = record.get("payload"), record.get("message")
        if at is None:
            continue
        if isinstance(message, dict) and isinstance(message.get("content"), list):
            for part in message["content"]:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_use" and isinstance(part.get("id"), str):
                    started[part["id"]] = (at, json.dumps(part.get("input"), ensure_ascii=False),
                                           str(record.get("cwd") or ""), "")
                elif part.get("type") == "tool_result" and part.get("tool_use_id") in started:
                    start, text, cwd, name = started.pop(part["tool_use_id"])
                    done.append((start, at, text, cwd, name, ""))
        if not isinstance(payload, dict):
            continue
        if payload.get("type") == "item_completed":
            item, stop = payload.get("item"), payload.get("completed_at_ms")
            if isinstance(item, dict) and item.get("process_id") is not None and isinstance(stop, (int, float)):
                exits.setdefault(str(item["process_id"]), []).append(stop / 1000)
        elif record.get("type") == "response_item" and isinstance(payload.get("call_id"), str):
            call, kind = payload["call_id"], payload.get("type")
            if kind in {"custom_tool_call", "function_call"}:
                started[call] = (at, str(payload.get("input") or payload.get("arguments") or ""), "",
                                 str(payload.get("name") or ""))
            elif kind in {"custom_tool_call_output", "function_call_output"} and call in started:
                start, text, cwd, name = started.pop(call)
                done.append((start, at, text, cwd, name, json.dumps(payload.get("output"), ensure_ascii=False)))
    return _ended_calls(done, exits, now) + [Call(start, now, text, cwd) for start, text, cwd, _ in started.values()]


def _ended_calls(done: list[tuple[float, float, str, str, str, str]], exits: dict[str, list[float]],
                 now: float) -> list[Call]:
    """Give each call the end of what it started. A `wait` continues the call that started its cell, and a poll
    (write_stdin) the call that started its process, so neither opens a window of its own while that call is known.
    A process number can be used again: a call's process ends at the first exit after the call began."""
    out: list[list[Any]] = []            # [start, end of the call or its cell (None = running), text, cwd]
    processes: list[tuple[int, str]] = []   # (index in out, process number)
    cells: dict[str, int] = {}
    seen: set[tuple[str, str]] = set()
    known: set[str] = set()
    for start, at, text, cwd, name, output in sorted(done, key=lambda call: call[0]):
        waited = CELL_WAIT_RE.search(text) if name == "wait" else None
        cell = CELL_RUNNING_RE.search(output)
        results = EXEC_SESSION_RE.findall(output)
        polled = set(re.findall(r"\d+", text)) & known if _only_polls(name, text) else set()
        for number in polled:
            if "exit_code" in output and cell is None and number not in {n for _, n in results}:
                exits.setdefault(number, []).append(at)
        if waited is not None and waited.group(1) in cells:
            row = cells[waited.group(1)]
            out[row][1] = None if cell else at
        elif polled and all(number in known for _, number in results) and cell is None:
            continue
        else:
            row = len(out)
            out.append([start, None if cell else at, text, cwd])
        if cell is not None:
            cells[cell.group(1)] = row
        for chunk, number in results:
            if (chunk, number) not in seen:
                seen.add((chunk, number))
                known.add(number)
                processes.append((row, number))
    ends: dict[int, list[float | None]] = {}
    for row, number in processes:
        later = [stop for stop in exits.get(number, []) if stop >= out[row][0]]
        ends.setdefault(row, []).append(min(later) if later else None)
    calls = []
    for row, (start, end, text, cwd) in enumerate(out):
        stops = [end, *ends.get(row, [])]
        calls.append(Call(start, now if None in stops else max(stops), text, cwd))
    return calls


def _only_polls(name: str, text: str) -> bool:
    return name == "write_stdin" or set(JS_TOOL_RE.findall(text)) == {"write_stdin"}


def cannot_write(text: str, root: Path) -> bool:
    """True only when everything a call ran is known to change no file under root: each tool is in the list, and each
    exec_command is a literal command that only reads. Anything built at run time counts as able to write."""
    try:
        arguments = json.loads(text)
    except ValueError:
        arguments = None
    if isinstance(arguments, dict):
        command = arguments.get("cmd")
        return isinstance(command, str) and "shell" not in arguments and reading_command(command, root)
    tools = JS_TOOL_RE.findall(text)
    if not tools or len(re.findall(r"\btools\b", text)) != len(tools) or re.search(r"\b(?:eval|load|Function)\s*\(", text):
        return False
    if any(tool != "exec_command" and tool not in HARMLESS_TOOLS for tool in tools):
        return False
    calls = list(JS_EXEC_RE.finditer(text))
    if len(calls) != tools.count("exec_command"):
        return False    # an argument that is not an object of plain values: its command is not seen here
    for call in calls:
        names = re.findall(r"(\w+)\s*:", JS_STRING_RE.sub("Q", call.group(0)))
        if names.count("cmd") != 1 or "shell" in names:
            return False
        literal = call.group("cmd")
        escapes = re.findall(r"\\(.)", literal[1:-1], re.DOTALL)
        if any(escape.isalnum() and escape not in "ntr" or escape == "\n" for escape in escapes):
            return False    # \x26, \u003e and the like
        if literal[0] == "`" and re.search(r"(?<!\\)\$\{", literal):
            return False
        command = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)),
                         literal[1:-1], flags=re.DOTALL)
        if not reading_command(command, root):
            return False
    return True


def reading_command(command: str, root: Path) -> bool:
    """Whether a shell command only reads, as far as the files under root go: simple commands joined by ; && || | or a
    newline, each a listed program, with no substitution, here-document, comment or redirection into a file."""
    if any(mark in command for mark in ("`", "$(", "<(", ">(", "<<", "\\\n")) or leaves_work_running(command):
        return False
    bare = QUOTED_RE.sub("Q", command)
    if HIDING_RE.search(bare) or re.search(r"(?<!@)\{", bare):
        return False    # what a quote hides is not seen; a brace expands into other words
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    try:
        tokens = list(lexer)
    except ValueError:
        return False
    words: list[str] = []
    skip = False
    for index, token in enumerate([*tokens, ";"]):
        if skip:
            skip = False
        elif token and not token.strip("();<>|&\n"):
            if ">" in token or "<" in token:
                if not re.fullmatch(r"&?[<>]{1,2}[&|]?", token):
                    return False
                target = tokens[index + 1] if index + 1 < len(tokens) else ""
                if ">" in token and target != "/dev/null" and not (token.endswith("&") and re.fullmatch(r"\d|-", target)):
                    return False
                if words and re.fullmatch(r"\d", words[-1]):
                    words.pop()    # the descriptor of 2>/dev/null
                skip = True
            else:
                if not _reading_words(words, root):
                    return False
                words = []
        else:
            words.append(token)
    return True


def _reading_words(words: list[str], root: Path) -> bool:
    while words and re.fullmatch(r"(?:GIT_OPTIONAL_LOCKS|LC_\w+|LANG|TZ|(?!path=)[a-z_]\w*)=.*", words[0], re.DOTALL):
        words = words[1:]
    if not words:
        return True
    if "/" in words[0] and not re.match(r"/(?:usr/(?:local/)?|opt/homebrew/)?s?bin/[^/]+$", words[0]):
        return False    # a script of the same name
    program, args = words[0].rsplit("/", 1)[-1], words[1:]
    if program not in {"echo", "printf", "print", "test", "[", "cd", "sed"} and any(re.search(r"\$[\w{@*]", arg) for arg in args):
        return False    # the variable can hold an option that writes
    if program == "git":
        while args and args[0].startswith("-"):
            if args[0] == "-C":
                args = args[2:]
            elif args[0] in {"--no-pager", "--no-optional-locks", "-P"}:
                args = args[1:]
            else:
                return False
        # Git takes a long option by any unambiguous beginning.
        return bool(args) and args[0] in READING_GIT and not any(
            arg.startswith(("--ou", "--up", "--rec", "--exe", "--ext", "--op", "-O")) for arg in args)
    if program == "python3":
        return bool(args) and f"/{args[0]}".endswith("/ai-collaboration/board/board.py") and _other_board(args[1:], root)
    if program not in READING_PROGRAMS:
        return False
    if program == "sort":
        return not any(re.match(r"--?[A-Za-z-]*o", arg) for arg in args)
    if program == "uniq":
        return all(arg.startswith("-") for arg in args)    # its second operand is an output file
    if program == "rg":
        return not any(arg.startswith(("--pre", "--hostname-bin")) for arg in args)
    if program == "sed":
        scripts = [arg for arg in args if not arg.startswith("-")][:1]
        return (all(re.fullmatch(r"-[nEr]+", arg) for arg in args if arg.startswith("-"))
                and all(SED_READ_RE.fullmatch(arg) for arg in scripts)
                and not any(re.match(r"\$[\w{@*]", arg) for arg in args))
    return not (program == "find" and any(arg.startswith(("-exec", "-ok", "-delete", "-fprint", "-fls")) for arg in args))


def _other_board(args: list[str], root: Path) -> bool:
    """The board engine writes in its own board only, unless it starts other work: True when that board is outside root."""
    options = [arg.split("=")[0] for arg in args if re.match(r"--\w", arg)]
    selects = [name for name in options if any(full.startswith(name) for full in (
        "--root", "--board", "--all-boards", "--workspace", "--launch"))]
    if selects != ["--root"] or "--root" not in args[:-1] or "launch" in args:
        return False
    board = Path(args[args.index("--root") + 1])
    if not board.is_absolute():
        return False
    board, here = board.resolve(), root.resolve()
    return board != here and here not in board.parents


def call_windows(state: dict[str, Any], now: float, calls: list[Call] | None = None,
                 root: Path | None = None) -> list[tuple[float, float]] | None:
    """The thread's tool-call intervals, the open call and any background tail up to now. None for state from a
    hook version that did not record calls (then the old whole-repository comparison applies). A Bash call's end is
    not a hook event, so its hook window runs to the next event; the rollout's own call/output times replace those
    windows when it could be read (`calls`), without the calls that cannot change a file under `root`. The grace
    before a window is for hook clocks: a call the rollout stamps cannot write before its stamp."""
    if "calls" not in state and "open_call" not in state:
        return None
    out = [(float(a), float(b)) for a, b in state.get("calls", [])
           if isinstance(a, (int, float)) and isinstance(b, (int, float))]
    start = state.get("open_call")
    if isinstance(start, (int, float)):
        out.append((float(start), now))
    if calls is not None and out:
        since = min(a for a, _ in out) - 60
        late = max(0.0, GRACE_SECONDS - CALL_SLACK_SECONDS)
        out = [(start + late, end) for start, end, text, _ in calls
               if start >= since and not (root is not None and cannot_write(text, root))]
    tail = state.get("open_ended_from")
    if isinstance(tail, (int, float)):
        out.append((float(tail), now))
    return out


def written_during_calls(root: Path, rel: str, windows: list[tuple[float, float]]) -> tuple[bool, float | None]:
    """Whether the path changed inside one of the windows. ctime, not mtime: copy -p, mv and tar keep an old mtime,
    and nothing a user runs sets ctime back. A deleted path is read from its parent directory (any change there
    counts = the safe side). Unreadable = written here."""
    target = root / rel
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        try:
            info = os.lstat(target.parent)
        except OSError:
            return True, None
    except OSError:
        return True, None
    changed = info.st_ctime
    return any(a - GRACE_SECONDS <= changed <= b + GRACE_SECONDS for a, b in windows), changed


def transcript_dirs() -> list[Path]:
    value = os.environ.get("CODEX_SESSION_TOUCH_TRANSCRIPT_DIRS")
    names = value.split(os.pathsep) if value is not None else ["~/.claude/projects", "~/.codex/sessions"]
    return [Path(os.path.expanduser(name)) for name in names if name]


def _iso_seconds(value: Any) -> float | None:
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _call_texts(record: dict[str, Any]) -> list[str]:
    """Tool-call inputs of one transcript line (Claude tool_use, Codex custom_tool_call / function_call)."""
    texts = []
    message = record.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), list):
        for part in message["content"]:
            if isinstance(part, dict) and part.get("type") == "tool_use":
                texts.append(json.dumps(part.get("input"), ensure_ascii=False))
    payload = record.get("payload")
    if isinstance(payload, dict) and payload.get("type") in {"custom_tool_call", "function_call"}:
        texts.append(str(payload.get("input") or payload.get("arguments") or ""))
    return texts


def other_writers(root: Path, changed: dict[str, float], session: str,
                  budget: float = OVERLAP_BUDGET_SECONDS) -> set[str]:
    """Paths another session's tool call named within OVERLAP_SECONDS of the path's ctime while this thread's calls
    did not (one direction only: a path this thread also named stays its own). Reads transcripts modified since the
    earliest ctime, from the end, within a time budget; what is not read stays this thread's."""
    if not changed or not session:
        return set()
    deadline = time.monotonic() + budget
    earliest = min(changed.values()) - OVERLAP_SECONDS
    named: dict[str, set[str]] = {rel: set() for rel in changed}
    files = []
    for base in transcript_dirs():
        try:
            for path in base.rglob("*.jsonl"):
                try:
                    if path.stat().st_mtime >= earliest:
                        files.append(path)
                except OSError:
                    continue
                if time.monotonic() > deadline:
                    return set()
        except OSError:
            continue
    for path in files:
        who = "self" if session in path.name else path.name
        try:
            size = path.stat().st_size
            with path.open("rb") as stream:
                stream.seek(max(0, size - TRANSCRIPT_TAIL_BYTES))
                data = stream.read()
        except OSError:
            return set()
        lines = data.decode("utf-8", errors="replace").splitlines() if any(os.fsencode(rel) in data for rel in changed) else []
        for line in reversed(lines):
            if time.monotonic() > deadline:
                return set()
            if not any(rel in line for rel in changed):
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            at = _iso_seconds(record.get("timestamp")) if isinstance(record, dict) else None
            if at is None:
                continue
            if at < earliest:
                break
            for text in _call_texts(record):
                for rel, ctime in changed.items():
                    if abs(at - ctime) <= OVERLAP_SECONDS and (rel in text or str(root / rel) in text):
                        named[rel].add(who)
    found = {rel for rel, who in named.items() if who and "self" not in who}
    left = {rel: ctime for rel, ctime in changed.items() if rel not in found and not named[rel]}
    return found | script_writers(root, left, session, files, deadline)


def script_writers(root: Path, changed: dict[str, float], session: str, files: list[Path],
                   deadline: float) -> set[str]:
    """Paths another session wrote through a script: the path's ctime falls inside one of that session's calls, the
    session had named the file in that call or before it (writing the script, reading the file), and this thread had
    not. The name is the full path, or the file name in a call made in or about this repository (SESSION.md alone
    could be any repository's). Every file is read before anything is dropped: out of time, or a transcript that
    cannot be read, drops nothing."""
    if not changed:
        return set()
    names = {rel: re.compile(r"(?<![\w.-])" + re.escape(Path(rel).name) + r"(?![\w-])") for rel in changed}
    about = re.compile(r"(?<![\w.-])" + re.escape(root.name) + r"(?![\w-])")
    writers: set[str] = set()
    own: set[str] = set()
    for path in files:
        mine = session in path.name
        try:
            size = path.stat().st_size
            with path.open("rb") as stream:
                stream.seek(max(0, size - TRANSCRIPT_TAIL_BYTES))
                data = stream.read()
        except OSError:
            return set()
        if time.monotonic() > deadline:
            return set()
        if not any(os.fsencode(Path(rel).name) in data for rel in changed):
            continue
        calls = session_calls(data.decode("utf-8", errors="replace").splitlines(), time.time())
        if time.monotonic() > deadline:
            return set()
        for rel, ctime in changed.items():
            here = str(root / rel)
            known = [start for start, _, body, cwd in calls
                     if here in body
                     or (names[rel].search(body) and (mine or about.search(body) or cwd == str(root)
                                                      or cwd.startswith(str(root) + os.sep)))]
            if mine:
                if any(start <= ctime + OVERLAP_SECONDS for start in known):
                    own.add(rel)
            elif (any(start <= ctime for start in known)
                  and any(start - CALL_SLACK_SECONDS <= ctime <= end + CALL_SLACK_SECONDS
                          for start, end, _, _ in calls)):
                writers.add(rel)
    return writers - own


def own_commits(root: Path, base: str, head: str, session: str, windows: list[tuple[float, float]]) -> bool | None:
    """Whether base..head holds a commit of this thread: its Agent-Session trailer names the thread, or it has no
    such trailer and its committer time falls inside a call. None when the range cannot be read."""
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", base or "") or base == head:
        return False if base == head else None
    result = run_git(root, "log", "--format=%ct%x00%B%x1e", f"{base}..{head}", timeout=3)
    if result is None or result.returncode:
        return None
    for entry in result.stdout.split("\x1e"):
        if not entry.strip():
            continue
        stamp, _, body = entry.strip("\n").partition("\x00")
        trailers = re.findall(r"^Agent-Session:\s*(\S+)", body, re.MULTILINE)
        if trailers:
            if any(session and session in t for t in trailers):
                return True
            continue
        try:
            when = float(stamp)
        except ValueError:
            return True
        if any(a - GRACE_SECONDS <= when <= b + GRACE_SECONDS for a, b in windows):
            return True
    return False


def _load_dispositions():
    """stale-worktree-changes.py dispositions (claude-config scripts/): {path: disposition or None}."""
    try:
        here = os.path.dirname(os.path.realpath(__file__))
        source = os.path.join(here, os.pardir, os.pardir, "scripts", "stale-worktree-changes.py")
        spec = importlib.util.spec_from_file_location("_stale_worktree_changes", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return lambda repo, rels: module.dispositions(module.load_config(), repo, rels)
    except Exception:
        return None


def recorded_dispositions(root: Path, rels: set[str]) -> set[str]:
    """Paths whose current content carries a keep / handoff / revert-ok in the stale-worktree ledger."""
    if not rels:
        return set()
    reader = _load_dispositions()
    if reader is None:
        return set()
    try:
        found = reader(str(root), sorted(rels))
    except Exception:
        return set()
    return {rel for rel, value in (found or {}).items() if value}


def file_stamp(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def literal_rel(root: Path, value: str) -> str:
    """Validate the path without following symlinks into another tree."""
    path = Path(value)
    if path.is_absolute():
        path = path.relative_to(root)
    if not path.parts or any(part in (".", "..", ".git") for part in path.parts):
        raise ValueError("not a literal worktree path")
    full = root / path
    if full.resolve() != full:
        raise ValueError("path has a symlink component")
    return path.as_posix()


def file_snapshot(root: Path, rel: str, remaining: int) -> tuple[list[Any], tuple[int, ...] | None, int]:
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise ValueError("safe file reads are unavailable")
    directories = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    parent = os.open(root, directories)
    try:
        *folders, name = Path(rel).parts
        for folder in folders:
            child = os.open(folder, directories, dir_fd=parent)
            os.close(parent)
            parent = child
        try:
            before = os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return ["absent"], None, 0
        if not stat.S_ISREG(before.st_mode) or before.st_size > remaining:
            raise ValueError("unsupported or oversized worktree file")
        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, "rb") as fh:
            stamp = file_stamp(before)
            if file_stamp(os.fstat(fh.fileno())) != stamp:
                raise ValueError("file changed while opening")
            contents = fh.read(before.st_size + 1)
            if len(contents) != before.st_size or file_stamp(os.fstat(fh.fileno())) != stamp:
                raise ValueError("file changed while reading")
        return ["regular", stat.S_IMODE(before.st_mode), hashlib.sha256(contents).hexdigest()], stamp, len(contents)
    finally:
        os.close(parent)


def status_output(root: Path, *, require_quiet: bool = False) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "--no-optional-locks", "status", "--porcelain=v2",
             "-z", "--no-renames", "--untracked-files=all"],
            capture_output=True, timeout=1,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode or (require_quiet and result.stderr):
        return None
    return os.fsdecode(result.stdout)


def clean_gitlink_head(root: Path, rel: str) -> str:
    child = root / literal_rel(root, rel)
    if git_root(child) != child:
        raise ValueError("submodule checkout is unavailable")
    head = run_git(child, "rev-parse", "--verify", "HEAD", timeout=1)
    if (head is None or head.returncode or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", head.stdout.strip())
        or status_output(child) != ""):
        raise ValueError("submodule checkout is not verifiably clean")
    return head.stdout.strip()


def repo_signature(root: Path, *, with_identity: bool = False) -> dict[str, Any] | None:
    head = run_git(root, "rev-parse", "--verify", "HEAD", timeout=1)
    raw = status_output(root)
    if head is None or head.returncode or raw is None:
        return None
    rows = raw.split("\0")[:-1]
    identity = worktree_identity(root) if with_identity and rows else None
    result = {"head": head.stdout.strip(), "status_hash": digest(raw),
              "dirty_count": len(rows), "paths": None}
    paths: dict[str, str] = {}
    stamps: dict[str, tuple[int, ...] | None] = {}
    gitlinks: dict[str, str] = {}
    remaining = SNAPSHOT_BYTES
    try:
        for row in rows:
            # v2 ordinary entries include all HEAD and index modes and blob IDs.
            # A clean submodule checked out at a different commit is readable
            # as Git metadata. Conflicts and dirty submodule contents stay loud.
            if row.startswith("1 "):
                parts = row.split(" ", 8)
                if len(parts) != 9:
                    return result
                meta, name = parts[:8], parts[8]
                if parts[1:6] == [".M", "SC..", "160000", "160000", "160000"] and parts[6] == parts[7]:
                    rel = literal_rel(root, name)
                    if rel != name or rel in paths:
                        return result
                    gitlinks[rel] = clean_gitlink_head(root, rel)
                    paths[rel] = digest([meta, gitlinks[rel]])
                    continue
                if parts[2] != "N..." or any(
                    mode not in {"000000", "100644", "100755"} for mode in parts[3:6]
                ):
                    return result
            elif row.startswith("? "):
                meta, name = ["?"], row[2:]
            else:
                return result
            rel = literal_rel(root, name)
            if rel != name or rel in paths:
                return result
            worktree, stamp, size = file_snapshot(root, rel, remaining)
            remaining -= size
            paths[rel] = digest([meta, worktree])
            stamps[rel] = stamp
        # A changed listing or a file changed while a sibling was hashed makes
        # this snapshot unusable. Always validate HEAD again when there is dirt.
        if rows:
            if status_output(root) != raw:
                return result
            check_head = run_git(root, "rev-parse", "--verify", "HEAD", timeout=1)
            if check_head is None or check_head.returncode or check_head.stdout != head.stdout:
                return result
            for rel, before in stamps.items():
                try:
                    after = file_stamp((root / literal_rel(root, rel)).lstat())
                except FileNotFoundError:
                    after = None
                if before != after:
                    return result
            if any(clean_gitlink_head(root, rel) != oid for rel, oid in gitlinks.items()):
                return result
    except (OSError, RuntimeError, ValueError):
        return result
    result["paths"] = paths
    if gitlinks:
        result["gitlinks"] = {rel: paths[rel] for rel in gitlinks}
    if identity is not None and worktree_identity(root) == identity:
        result["identity"] = identity
    return result


def worktree_identity(root: Path) -> list[Any] | None:
    branch = run_git(root, "symbolic-ref", "--quiet", "HEAD", timeout=1)
    gitdir = run_git(root, "rev-parse", "--absolute-git-dir", timeout=1)
    if branch is None or branch.returncode or gitdir is None or gitdir.returncode:
        return None
    try:
        if git_root(root) != root:
            return None
        git_path = Path(gitdir.stdout.rstrip("\n")).resolve(strict=True)
        git_stat, root_stat = git_path.stat(), root.stat()
        return [str(root), root_stat.st_dev, root_stat.st_ino, str(git_path),
                git_stat.st_dev, git_stat.st_ino, branch.stdout.strip()]
    except (OSError, RuntimeError):
        return None


def forget_secondary_inspection(entry: dict[str, Any]) -> None:
    entry.pop("secondary_inspection", None)
    entry.pop("secondary_behind_notice", None)


def inspection_context(
    event: dict[str, Any], repos: dict[str, Any], roots: set[Path] | None = None,
) -> tuple[Path | None, list[Any] | None]:
    tracked = [entry for entry in repos.values()
               if isinstance(entry, dict) and "secondary_inspection" in entry]
    if roots is None and not tracked:
        return None, None
    primary = None
    cwd = event.get("cwd")
    if isinstance(cwd, str):
        try:
            directory = Path(cwd)
            if directory.is_absolute() and directory.is_dir():
                primary = git_root(directory.resolve())
        except (OSError, RuntimeError, ValueError):
            pass
    inspected = secondary_git_inspection(event, roots, primary) if primary and roots else None
    anchor = worktree_identity(primary) if primary and (tracked or inspected) else None
    for entry in tracked:
        scope = entry["secondary_inspection"]
        # Losing the anchor ends this inspection period even if a later Stop
        # comes from the old working directory again.
        if not isinstance(scope, dict) or anchor is None or scope.get("anchor") != anchor:
            forget_secondary_inspection(entry)
    return inspected, anchor


def git_paths_from_tool(event: dict[str, Any], roots: set[Path]) -> dict[str, set[str]] | None:
    """Paths a supported tool invocation can write, or None when uncertain."""
    command = command_text(event)
    data = event.get("tool_input")
    cwd = Path(str((data.get("workdir") if isinstance(data, dict) else None)
                   or event.get("cwd", "."))).resolve()
    touched: dict[str, set[str]] = {}
    def remember(values: list[str], directory: Path) -> None:
        for value in values:
            if not value or value.startswith(("-", ":")) or SHELL_SPECIAL.search(value):
                raise ValueError("nonliteral path")
            full = directory / value
            root = git_root(full)
            if root is None or root not in roots or full.is_dir():
                raise ValueError("unresolved path")
            touched.setdefault(str(root), set()).add(literal_rel(root, str(full)))
    try:
        if event.get("tool_name") == "apply_patch":
            targets = PATCH_PATH_RE.findall(command)
            if not targets or not command.startswith("*** Begin Patch\n"):
                return None
            remember(targets, cwd)
            return touched
        for component in command.split("&&"):
            if SHELL_SPECIAL.search(component):
                return None
            words = shlex.split(component)
            if not words or words[0] != "git":
                return None
            base = cwd
            if words[1:2] == ["-C"] and len(words) >= 4:
                base = (cwd / words[2]).resolve()
                words = [words[0], *words[3:]]
            verb, *args = words[1:]
            if verb in {"status", "diff", "log", "rev-parse", "ls-remote", "show",
                        "branch", "remote", "fetch", "push"}:
                # branch and remote have mutating forms; only accept their
                # explicit read-only forms here. Checkout changes are unknown.
                if verb == "branch" and args not in ([], ["--show-current"]):
                    return None
                if verb == "remote" and args not in ([], ["-v"]):
                    return None
                if any(arg.startswith(("--ext-diff", "--textconv", "--output",
                                       "--exec", "--receive-pack", "--upload-pack")) for arg in args):
                    return None
            elif verb == "add":
                remember(args[1:] if args[:1] == ["--"] else args, base)
                if not args or args == ["--"]:
                    return None
            elif verb == "commit" and args[:1] == ["-m"] and len(args) >= 2:
                if len(args) > 2:
                    if args[2] != "--" or len(args) < 4:
                        return None
                    remember(args[3:], base)
                else:
                    staged = run_git(base, "diff", "--cached", "--name-only", "--no-renames", "-z", timeout=1)
                    if staged is None or staged.returncode:
                        return None
                    root = git_root(base)
                    if root is None:
                        return None
                    remember(staged.stdout.split("\0")[:-1], root)
            else:
                return None
        return touched
    except (OSError, RuntimeError, ValueError):
        return None


def receipt_manifest(session: str, root: Path, entry: dict[str, Any],
                     current: dict[str, Any]) -> dict[str, Any] | None:
    paths = current.get("paths")
    own_paths = entry.get("own_paths", [])
    baseline = entry.get("baseline")
    identity = current.get("identity")
    if (not session or not isinstance(paths, dict) or not isinstance(own_paths, list)
        or not all(isinstance(p, str) for p in own_paths)
        or not isinstance(baseline, dict) or not isinstance(identity, list)
        or not identity or identity[0] != str(root)):
        return None
    # A legacy tracker has no epoch or per-path history. Bind to its original
    # baseline instead. An explicit owner confirmation is required either way.
    epoch = entry.get("epoch") or digest(baseline)
    day = datetime.datetime.now().astimezone().date().isoformat()
    # A gitlink observation identifies a warning, not reviewed file content.
    if current.get("gitlinks"):
        return None
    eligible = {path: value for path, value in paths.items() if path not in own_paths}
    return ({"session": session, "worktree": identity, "epoch": epoch,
             "day": day, "paths": eligible} if eligible else None)


def acknowledged_paths(session: str, root: Path, entry: dict[str, Any],
                       current: dict[str, Any]) -> set[str]:
    receipt = entry.get("receipt")
    if not isinstance(receipt, dict) or set(receipt) != {"digest", "manifest", "invalidated"}:
        return set()
    stored = receipt["manifest"]
    invalidated = receipt["invalidated"]
    if (not isinstance(stored, dict) or digest(stored) != receipt["digest"]
        or not isinstance(stored.get("paths"), dict) or not isinstance(invalidated, list)
        or not all(isinstance(path, str) for path in invalidated)):
        return set()
    fresh = receipt_manifest(session, root, entry, current)
    keys = ("session", "worktree", "epoch", "day")
    comparable = fresh is not None and all(stored.get(key) == fresh[key] for key in keys)
    unchanged = {path for path, fingerprint in stored["paths"].items()
                 if comparable and fresh["paths"].get(path) == fingerprint and path not in invalidated}
    # Record observed changes, even if bytes later return to the reviewed value.
    receipt["invalidated"] = sorted(set(stored["paths"]) - unchanged)
    return unchanged


def load_state(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"version": 1, "repos": {}}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(value, dict) or not isinstance(value.get("repos"), dict):
        return None
    return value


def save_state(path: Path, state: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + "." + secrets.token_hex(8) + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(state, stream, sort_keys=True)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextlib.contextmanager
def state_lock(path: Path):
    if fcntl is None:
        yield False
        return
    # A separately stored lock remains valid across atomic state replacement.
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield True


def prune_stale_state(directory: Path) -> None:
    cutoff = time.time() - PRUNE_AGE_SECONDS
    try:
        entries = list(directory.iterdir())
    except OSError:
        return
    for path in entries:
        try:
            if path.suffix == ".json" and path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def track(event: dict[str, Any]) -> int:
    if event.get("hook_event_name") not in {"PreToolUse", "PostToolUse"}:
        return 0
    if event.get("tool_name") not in {"Bash", "apply_patch"}:
        return 0
    roots = target_repositories(event)
    before = event.get("hook_event_name") == "PreToolUse"
    command = command_text(event)
    split_commit = bool(GIT_COMMIT_RE.search(command) and not GIT_PUSH_RE.search(command))
    directory = state_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        prune_stale_state(directory)
        path = state_path(event)
        with state_lock(path) as locked:
            state = load_state(path)
            if state is None:
                return 0
            repos = state["repos"]
            record_call(state, event, before)
            writes = git_paths_from_tool(event, roots) if locked else None
            inspected, anchor = inspection_context(event, repos, roots if writes == {} else None)
            for root in roots:
                key = str(root)
                entry = repos.get(key)
                if not isinstance(entry, dict):
                    signature = repo_signature(root)
                    entry = {
                        "baseline": signature,
                        "post_only_fallback": not before,
                        "commit_without_push": False,
                        "epoch": secrets.token_hex(16),
                        "unknown_write": not before,
                        "own_paths": [],
                    }
                    if (before and anchor and root == inspected and signature is not None
                        and signature["paths"] == {} and status_output(root, require_quiet=True) == ""
                        and (identity := worktree_identity(root))):
                        entry["secondary_inspection"] = {"anchor": anchor, "target": identity}
                    repos[key] = entry
                if split_commit:
                    entry["commit_without_push"] = True
            if inspected is None:
                # Work in this repository ends inspection-only tracking. An
                # unresolved command could do that outside its reported cwd.
                affected = repos if writes is None else map(str, roots)
                for key in affected:
                    entry = repos[key]
                    if isinstance(entry, dict):
                        forget_secondary_inspection(entry)
                        if writes is None:
                            entry["unknown_write"] = True
            if writes is not None:
                for key, names in writes.items():
                    entry = repos[key]
                    own_paths = entry.setdefault("own_paths", [])
                    if isinstance(own_paths, list) and all(isinstance(path, str) for path in own_paths):
                        entry["own_paths"] = sorted(set(own_paths) | names)
                    else:
                        entry["unknown_write"] = True
                        entry["receipt"] = None
            if repos:
                save_state(path, state)
    except OSError:
        pass
    return 0


RETIRED_ACK = ("The owner acknowledgement (git-gate-ack) is retired: the gate counts only this thread's writes, and a "
               "change it leaves is resolved by commit, revert or a stale-worktree ledger disposition "
               "(scripts/stale-worktree-changes.py). Nothing was recorded.")


def record_foreign(path: Path, found: dict[str, list[str]]) -> None:
    """Keep beside the state what this Stop did not count (other sessions' changes), and show nothing. The Codex app
    draws a Stop hook's systemMessage as a warning box over the composer even when the turn ends normally, and an
    owner read that box as a Git error. Old changes without an owner are listed by scripts/stale-worktree-changes.py.
    The second line names the files, so the check that closes a finished thread (scripts/codex-thread-close.py) does not
    hold it for changes this check has already found to be another window's (measured: it did, 25 seconds later)."""
    if not found:
        return
    at = datetime.datetime.now().astimezone()
    detail = ", ".join(f"{Path(root).name} {len(names)}" for root, names in sorted(found.items()))
    names = json.dumps({"at": at.timestamp(), "paths": found})  # ASCII: a name that is not text must not stop the check
    try:
        path.with_suffix(".foreign").write_text(f"{at.isoformat(timespec='seconds')} not counted: {detail}\n{names}\n", encoding="utf-8")
    except OSError:
        pass


def review(event: dict[str, Any]) -> int:
    """Retired: the owner acknowledgement is no longer offered (policy 2026-12-09-codex-window-cannot-close-policy)."""
    print(RETIRED_ACK, file=sys.stderr)
    return 2


def _legacy_review(event: dict[str, Any]) -> int:
    """Print the current candidate for one explicit repo without recording it."""
    session = event.get("session_id")
    requested = event.get("cwd")
    if not isinstance(session, str) or not session or not isinstance(requested, str):
        return 2
    root = git_root(Path(requested).resolve())
    state = load_state(state_path(event))
    entry = state["repos"].get(str(root)) if state is not None else None
    if root is not None and isinstance(entry, dict) and fcntl is not None:
        current = repo_signature(root, with_identity=True)
        manifest = receipt_manifest(session, root, entry, current) if current is not None else None
        if manifest is not None:
            emit({"repository": str(root), "branch": manifest["worktree"][-1],
                  "paths": manifest["paths"],
                  "review": ("Confirm only after checking the exact current diff and verifying that"
                             " every listed path belongs to someone else."),
                  "tracking_incomplete": (entry.get("unknown_write", True)
                                          or not isinstance(entry["baseline"].get("paths"), dict)),
                  "owner_prompt": "git-gate-ack " + digest(manifest)})
            return 0
    print("No reviewable Git gate exception for this repository and session.", file=sys.stderr)
    return 2


def acknowledge(event: dict[str, Any]) -> int:
    """Retired: a pasted git-gate-ack line records nothing and says so (the hook entry stays until hooks.json next
    changes, so the owner re-trusts the hooks once)."""
    prompt = event.get("prompt")
    if (event.get("hook_event_name") == "UserPromptSubmit" and isinstance(prompt, str)
            and ACK_RE.fullmatch(prompt.strip())):
        emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": RETIRED_ACK}})
    return 0


def _legacy_acknowledge(event: dict[str, Any]) -> int:
    """Record an exact manifest only from the native user prompt lifecycle."""
    prompt = event.get("prompt")
    session = event.get("session_id")
    if (event.get("hook_event_name") != "UserPromptSubmit" or not isinstance(prompt, str)
        or not isinstance(session, str) or not session or not (match := ACK_RE.fullmatch(prompt.strip()))):
        return 0
    path = state_path(event)
    found = False
    try:
        with state_lock(path) as locked:
            state = load_state(path)
            matches = []
            for key, entry in state["repos"].items() if locked and state is not None else ():
                if not isinstance(entry, dict):
                    continue
                root = Path(key)
                current = repo_signature(root, with_identity=True)
                manifest = receipt_manifest(session, root, entry, current) if current is not None else None
                if manifest is not None and digest(manifest) == match[1]:
                    matches.append((entry, manifest))
            if len(matches) == 1:
                entry, manifest = matches[0]
                entry["receipt"] = {"digest": match[1], "manifest": manifest, "invalidated": []}
                save_state(path, state)
                found = True
    except OSError:
        pass
    message = ("Recorded the reviewed Git gate state for this session." if found else
               "Git gate acknowledgement did not match a currently reviewable snapshot. No exception recorded.")
    emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}})
    return 0


def upstream_info(root: Path) -> tuple[str, str, str] | None:
    branch_result = run_git(root, "symbolic-ref", "--quiet", "--short", "HEAD", timeout=3)
    if branch_result is None or branch_result.returncode != 0:
        return None
    branch = branch_result.stdout.strip()
    remote_result = run_git(root, "config", "--get", f"branch.{branch}.remote", timeout=3)
    merge_result = run_git(root, "config", "--get", f"branch.{branch}.merge", timeout=3)
    if (
        remote_result is None
        or merge_result is None
        or remote_result.returncode != 0
        or merge_result.returncode != 0
    ):
        return None
    return branch, remote_result.stdout.strip(), merge_result.stdout.strip()


def direct_ssh_environment(root: Path) -> dict[str, str]:
    """The environment for a query on its own connection: a shared SSH connection (ControlMaster) that hangs holds
    every Git command on it (conventions/repo-history-growth.md#stalled-control-master)."""
    environment = dict(os.environ)
    base = environment.get("GIT_SSH_COMMAND")
    if not base and not environment.get("GIT_SSH"):
        configured = run_git(root, "config", "--get", "core.sshCommand", timeout=1)
        base = configured.stdout.strip() if configured is not None and configured.returncode == 0 else ""
        base = base or "ssh"
    if base:
        environment["GIT_SSH_COMMAND"] = base + " -o ControlMaster=no -o ControlPath=none"
    return environment


def stop_queries(queries: list[subprocess.Popen[str]]) -> None:
    """End every query with its children (each is its own process group), all at once: at most half a second.
    ls-remote takes no lock."""
    for sign in (signal.SIGTERM, signal.SIGKILL):
        for query in queries:
            with contextlib.suppress(OSError):
                os.killpg(query.pid, sign) if hasattr(os, "killpg") else query.send_signal(sign)
        until = time.monotonic() + 0.25
        while time.monotonic() < until and any(query.poll() is None for query in queries):
            time.sleep(0.01)
    for query in queries:
        for stream in (query.stdout, query.stderr):
            if stream is not None:
                stream.close()


def live_remote_head(root: Path, remote: str, merge_ref: str,
                     deadline: float | None = None) -> tuple[str | None, str | None]:
    """The branch head the remote reports now. A query unanswered after HEDGE_SECONDS, or failed, gets a second one
    on its own connection; the first good answer counts. No answer before the deadline is an error, never a pass."""
    deadline = time.monotonic() + STOP_SECONDS if deadline is None else deadline
    command = ["git", "-C", str(root), "ls-remote", "--exit-code", remote, merge_ref]
    if deadline - time.monotonic() < 1:
        return None, "no time was left in this Stop check to ask the remote"
    hedge = time.monotonic() + HEDGE_SECONDS
    queries: list[subprocess.Popen[str]] = []
    stuck: list[subprocess.Popen[str]] = []   # ended, but a child still holds the output
    error = None

    def ask(environment: dict[str, str] | None) -> None:
        queries.append(subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, errors="surrogateescape",
                                        start_new_session=True))

    asked = 1
    try:
        ask(None)
        while time.monotonic() < deadline:
            for query in [q for q in queries if q.poll() is not None]:
                queries.remove(query)
                try:   # a child that still holds the output must not hold this check past the hook's limit
                    stdout, stderr = query.communicate(timeout=max(0.1, min(1.0, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    stuck.append(query)
                    error = "the query ended but its output did not"
                    continue
                fields = stdout.split()
                if query.returncode == 0 and fields:
                    return fields[0], None
                detail = (stderr or stdout).strip().splitlines()
                error = detail[-1] if detail else (f"git ls-remote exited {query.returncode}" if query.returncode
                                                   else f"remote ref {merge_ref} was not found")
            if asked == 1 and (not queries or time.monotonic() >= hedge):
                ask(direct_ssh_environment(root))
                asked = 2
            if not queries:
                return None, error
            time.sleep(0.02)
    except OSError:
        return None, "remote query could not start"
    finally:
        stop_queries(queries + stuck)
    return None, "remote query timed out" + (f"; the other attempt said: {error}" if error else "")


def tracking_counts(root: Path, revision_range: str = "HEAD...@{u}") -> tuple[int, int] | None:
    result = run_git(root, "rev-list", "--left-right", "--count", revision_range, timeout=3)
    if result is None or result.returncode != 0:
        return None
    try:
        ahead, behind = (int(value) for value in result.stdout.split())
    except (TypeError, ValueError):
        return None
    return ahead, behind


def fetch_url_digest(root: Path, remote: str) -> str | None:
    result = run_git(root, "remote", "get-url", remote, timeout=3)
    if result is None or result.returncode or result.stderr or not result.stdout.strip():
        return None
    return digest(result.stdout.strip())


def secondary_behind_notice(
    root: Path, entry: dict[str, Any], current: dict[str, Any], upstream: tuple[str, str, str],
    remote_head: str, counts: tuple[int, int], remote_url: str,
) -> str | None:
    """Fingerprint a clean secondary worktree and a verified behind-only relation."""
    local_head = current["head"]
    if counts[0] != 0 or counts[1] <= 0:
        return None
    upstream_head = run_git(root, "rev-parse", "--verify", "@{upstream}", timeout=3)
    if (upstream_head is None or upstream_head.returncode or upstream_head.stderr
        or upstream_head.stdout.strip() != remote_head
        or tracking_counts(root, f"{local_head}...{remote_head}") != counts):
        return None
    scope = entry["secondary_inspection"]
    identity = scope.get("target")
    if not isinstance(identity, list):
        return None
    head = run_git(root, "rev-parse", "--verify", "HEAD", timeout=1)
    if (head is None or head.returncode or head.stderr or head.stdout.strip() != local_head
        or status_output(root, require_quiet=True) != "" or worktree_identity(root) != identity
        or upstream_info(root) != upstream or fetch_url_digest(root, upstream[1]) != remote_url):
        return None
    return digest([scope, upstream, remote_url, local_head, remote_head, counts])


def remote_count(root: Path) -> int | None:
    result = run_git(root, "remote", timeout=3)
    if result is None or result.returncode != 0:
        return None
    return len([line for line in result.stdout.splitlines() if line])


def local_push_target(root: Path, remote: str) -> Path | None:
    """Return the directory a remote's push URL names when it is on this machine."""
    result = run_git(root, "remote", "get-url", "--push", remote, timeout=3)
    if result is None or result.returncode != 0:
        return None
    url = result.stdout.strip()
    if url.startswith("file://"):
        url = url[len("file://"):]
    elif "://" in url or re.match(r"^[^/]+:", url):
        return None
    path = Path(url).expanduser()
    if not path.is_absolute():
        path = root / path
    return path if path.is_dir() else None


def push_refused_by_checkout(root: Path, remote: str, merge_ref: str) -> bool:
    """True when the upstream is a local non-bare checkout whose checked-out branch
    is the push target and which refuses that push, so a push cannot land."""
    target = local_push_target(root, remote)
    if target is None:
        return False
    bare = run_git(target, "rev-parse", "--is-bare-repository", timeout=3)
    if bare is None or bare.returncode != 0 or bare.stdout.strip() != "false":
        return False
    head = run_git(target, "symbolic-ref", "--quiet", "HEAD", timeout=3)
    if head is None or head.returncode != 0 or head.stdout.strip() != merge_ref:
        return False
    deny = run_git(target, "config", "--get", "receive.denyCurrentBranch", timeout=3)
    value = deny.stdout.strip().lower() if deny is not None and deny.returncode == 0 else ""
    return value in ("", "refuse", "true")


def repo_issues(root: Path, entry: dict[str, Any], session: str = "",
                observation: dict[str, Any] | None = None,
                windows: list[tuple[float, float]] | None = None,
                deadline: float | None = None) -> list[str]:
    """One repository's unresolved state, asking its remote here (a Stop asks all its repositories at once)."""
    check = repo_check(root, entry, session, observation, windows)
    try:
        remote, merge_ref = next(check)
        check.send(live_remote_head(root, remote, merge_ref, deadline))
    except StopIteration as done:
        return done.value
    raise RuntimeError("a repository check asks its remote once")


def repo_check(root: Path, entry: dict[str, Any], session: str, observation: dict[str, Any] | None,
               windows: list[tuple[float, float]] | None) -> Generator[tuple[str, str], tuple[str | None, str | None],
                                                                       list[str]]:
    """The checks of one repository. It yields (remote, branch ref) at most once, when the live remote head is
    needed, is sent live_remote_head's answer, and returns the issues."""
    current = repo_signature(root, with_identity=observation is not None or "receipt" in entry)
    if observation is not None:
        observation["snapshot"] = current
    baseline = entry.get("baseline")
    if current is None or not isinstance(baseline, dict):
        return [f"{root}: Git state could not be read"]
    paths, initial_paths = current.get("paths"), baseline.get("paths")
    own: set[str] | None = None
    own_listed = entry.get("own_paths") if isinstance(entry.get("own_paths"), list) else []
    if windows is not None and isinstance(paths, dict) and not current.get("gitlinks"):
        timed: dict[str, float] = {}
        own = set()
        for rel in paths:
            during, ctime = written_during_calls(root, rel, windows)
            if rel in own_listed or ctime is None:
                own.add(rel)
            elif during:
                own.add(rel)
                timed[rel] = ctime
        own -= other_writers(root, timed, session)
        if observation is not None:
            observation["foreign_paths"] = sorted(set(paths) - own)
            observation["own_paths"] = sorted(own)
    if own is not None:
        # Only this thread's paths: pre-existing dirt and other sessions' changes are not its state to resolve.
        before = initial_paths if isinstance(initial_paths, dict) else {}
        changed_status = any(paths[rel] != before.get(rel) for rel in own)
    elif isinstance(paths, dict) and isinstance(initial_paths, dict):
        changed_status = paths != initial_paths
    elif "paths" not in baseline:
        # Preserve version 1's original baseline comparison. Only a fresh,
        # explicitly acknowledged manifest can establish exact path evidence.
        status = run_git(root, "status", "--porcelain=v1", "--untracked-files=all", timeout=1)
        if status is None or status.returncode:
            return [f"{root}: Git state could not be read"]
        changed_status = hashlib.sha256(status.stdout.encode("utf-8", errors="surrogateescape")).hexdigest() != baseline.get("status_hash")
    else:
        changed_status = bool(current.get("dirty_count")) or current.get("status_hash") != baseline.get("status_hash")
    had_receipt = "receipt" in entry
    accepted = acknowledged_paths(session, root, entry, current) if had_receipt else set()
    if own is not None:
        accepted |= recorded_dispositions(root, own - accepted)
    if observation is not None:
        observation["accepted_paths"] = sorted(accepted)
    if not current.get("dirty_count"):
        entry.pop("receipt", None)
    own_paths = entry.get("own_paths")
    own_dirty = isinstance(paths, dict) and isinstance(own_paths, list) and any(
        isinstance(path, str) and path in paths for path in own_paths
    )
    dirty_here = len(own) if own is not None else current.get("dirty_count", 0)
    unresolved_dirt = (changed_status or own_dirty or had_receipt
                       or not isinstance(paths, dict)
                       or bool(current.get("gitlinks"))
                       or bool(entry.get("post_only_fallback")))
    head_moved = current.get("head") != baseline.get("head")
    if head_moved and own is not None and windows is not None:
        # Another session's commit in a shared checkout is not this thread's publication duty.
        mine = own_commits(root, str(baseline.get("head") or ""), str(current.get("head") or ""), session, windows)
        head_moved = mine is not False
    changed = (head_moved or changed_status
               or bool(dirty_here and unresolved_dirt)
               or bool(entry.get("post_only_fallback")) or bool(entry.get("commit_without_push")))
    if not changed:
        return []
    issues: list[str] = []
    unacknowledged = (len(own - accepted) if own is not None
                      else current.get("dirty_count", 0) - len(accepted))
    if unacknowledged and unresolved_dirt:
        detail = "exact dirty state could not be read"
        if own is not None:
            linked = len((own - accepted).intersection(own_listed))
            detail = (f"written by this thread: {linked} tracked write(s), "
                      f"{unacknowledged - linked} changed during its tool calls")
        elif isinstance(paths, dict):
            if isinstance(own_paths, list) and all(isinstance(name, str) for name in own_paths):
                linked = len((paths.keys() - accepted).intersection(own_paths))
                detail = f"tracked write attempts: {linked} path(s)"
                if linked < unacknowledged:
                    detail += ", ownership of the rest unverified"
            else:
                detail = "path ownership could not be checked"
        issues.append(f"{root}: dirty ({unacknowledged} unacknowledged current path(s); {detail})")

    def finish(verified_upstream: tuple[str, str, str] | None = None) -> list[str]:
        if issues or not (accepted or verified_upstream):
            return issues
        latest = repo_signature(root, with_identity=observation is not None or had_receipt)
        if own is not None and isinstance(latest, dict) and isinstance(latest.get("paths"), dict):
            same = (latest.get("head") == current.get("head")
                    and all(latest["paths"].get(rel) == paths.get(rel) for rel in own))
        else:
            same = latest == current
        if (not same or
            (verified_upstream is not None and upstream_info(root) != verified_upstream)):
            if had_receipt:
                acknowledged_paths(session, root, entry, latest or {})
            issues.append(f"{root}: Git state changed during verification; retry the check")
        return issues

    remotes = remote_count(root)
    if remotes is None:
        issues.append(f"{root}: configured remotes could not be read")
        return issues
    if remotes == 0:
        return finish()
    upstream = upstream_info(root)
    if upstream is None:
        issues.append(f"{root}: remote exists but the current branch has no configured upstream")
        return issues
    branch, remote, merge_ref = upstream
    if push_refused_by_checkout(root, remote, merge_ref):
        return finish()
    remote_url = None
    if (observation is not None and entry.get("secondary_inspection")
        and entry.get("own_paths") == [] and entry.get("unknown_write") is False
        and entry.get("post_only_fallback") is False and entry.get("commit_without_push") is False
        and not had_receipt and not issues and initial_paths == paths == {}
        and notice_baseline_valid(baseline)):
        remote_url = fetch_url_digest(root, remote)
    remote_head, remote_error = yield remote, merge_ref
    local_head = str(current.get("head", ""))
    if remote_error:
        issues.append(f"{root}: live remote head could not be verified ({remote_error}); ask again with "
                      f"`git -C {shlex.quote(str(root))} ls-remote --exit-code {remote} {merge_ref}` and compare it "
                      f"with HEAD {local_head[:12]}")
        return issues
    if local_head == remote_head:
        return finish(upstream)

    counts = tracking_counts(root)
    if own is not None and not issues and counts == (0, 0):
        # The remote already acknowledged this HEAD (a push or fetch set the tracking ref to it), and it answered now
        # with a later one: other sessions' pushes, not work this thread has left to deliver.
        return finish(upstream)
    if counts is None:
        relation = "local and live remote heads differ; fetch is required to classify direction"
    else:
        ahead, behind = counts
        relation = f"ahead={ahead}, behind={behind} against the local tracking ref (which may be stale)"
    split = " commit and push were split into separate calls;" if entry.get("commit_without_push") else ""
    issues.append(
        f"{root}: local HEAD {local_head[:12]} != {remote}/{branch} {str(remote_head)[:12]};"
        f"{split} {relation}"
    )
    if remote_url and remote_head and counts is not None and observation is not None:
        observation["secondary_behind_notice"] = secondary_behind_notice(
            root, entry, current, upstream, remote_head, counts, remote_url,
        )
    return issues


def notice_paths_valid(paths: Any) -> bool:
    if not isinstance(paths, dict):
        return False
    for name, fingerprint in paths.items():
        if (not isinstance(name, str) or not name or "\x00" in name
            or not Path(name).parts or Path(name).is_absolute()
            or Path(name).as_posix() != name or any(p in {".", "..", ".git"} for p in Path(name).parts)
            or not isinstance(fingerprint, str) or re.fullmatch(r"[0-9a-f]{64}", fingerprint) is None):
            return False
    return True


def notice_baseline_valid(baseline: Any, *, legacy_gitlink: bool = False) -> bool:
    if (not isinstance(baseline, dict)
        or not isinstance(baseline.get("head"), str)
        or re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", baseline["head"]) is None
        or not isinstance(baseline.get("status_hash"), str)
        or re.fullmatch(r"[0-9a-f]{64}", baseline["status_hash"]) is None
        or type(baseline.get("dirty_count")) is not int or baseline["dirty_count"] < 0):
        return False
    # Older hooks could not snapshot a lone checkout mismatch. On upgrade,
    # deduplicate that verified warning after it has been emitted once.
    if legacy_gitlink and baseline.get("paths") is None and baseline["dirty_count"] == 1:
        return True
    return "paths" not in baseline or (notice_paths_valid(baseline["paths"])
                                      and len(baseline["paths"]) == baseline["dirty_count"])


def notice_receipt_valid(receipt: Any) -> bool:
    if (not isinstance(receipt, dict) or set(receipt) != {"digest", "manifest", "invalidated"}
        or not isinstance(receipt["manifest"], dict)
        or set(receipt["manifest"]) != {"session", "worktree", "epoch", "day", "paths"}):
        return False
    manifest = receipt["manifest"]
    identity = manifest["worktree"]
    if (not isinstance(manifest["session"], str) or not manifest["session"] or "\x00" in manifest["session"]
        or not isinstance(identity, list) or len(identity) != 7
        or not all(isinstance(identity[i], str) and "\x00" not in identity[i]
                   and Path(identity[i]).is_absolute() for i in (0, 3))
        or not all(type(identity[i]) is int and identity[i] >= 0 for i in (1, 2, 4, 5))
        or not isinstance(identity[6], str) or "\x00" in identity[6] or not identity[6].startswith("refs/heads/")
        or len(identity[6]) <= len("refs/heads/")
        or not isinstance(manifest["epoch"], str)
        or re.fullmatch(r"[0-9a-f]{32}(?:[0-9a-f]{32})?", manifest["epoch"]) is None
        or not isinstance(manifest["day"], str) or not notice_paths_valid(manifest["paths"])
        or not isinstance(receipt["invalidated"], list)
        or not all(isinstance(p, str) and p in manifest["paths"] for p in receipt["invalidated"])
        or digest(manifest) != receipt["digest"]):
        return False
    try:
        return datetime.date.fromisoformat(manifest["day"]).isoformat() == manifest["day"]
    except ValueError:
        return False


def dirty_notice_manifest(
    session: str, observations: list[tuple[Path, dict[str, Any], dict[str, Any], list[str]]],
) -> dict[str, Any] | None:
    """Identify a repeated notification, never an approved dirty-state exception.

    Full snapshots must still be readable and stable. Only the unresolved
    path set and repository scope identify repeated dirt notifications.
    Changes to HEAD, content, index, or mode do not re-arm the same paths.
    Other Git issues remain loud.
    """
    if not session or fcntl is None:
        return None
    repos: dict[str, Any] = {}
    for root, entry, observation, issues in observations:
        if not issues:
            continue
        current = observation.get("snapshot")
        own_paths = entry.get("own_paths", [])
        receipt = entry.get("receipt")
        gitlinks = current.get("gitlinks", {}) if isinstance(current, dict) else {}
        legacy_gitlink = bool(gitlinks) and current.get("dirty_count") == len(gitlinks) == 1
        if (not notice_baseline_valid(entry.get("baseline"), legacy_gitlink=legacy_gitlink)
            or ("epoch" in entry and (not isinstance(entry["epoch"], str)
                or re.fullmatch(r"[0-9a-f]{32}(?:[0-9a-f]{32})?", entry["epoch"]) is None))
            or ("receipt" in entry and not notice_receipt_valid(receipt))):
            continue
        accepted = observation.get("accepted_paths")
        if (not issues[0].startswith(f"{root}: dirty (")
            or not isinstance(current, dict) or not isinstance(current.get("paths"), dict)
            or not isinstance(current.get("identity"), list)
            or not isinstance(own_paths, list) or not all(isinstance(p, str) for p in own_paths)
            or not isinstance(accepted, list) or not all(isinstance(p, str) for p in accepted)
            or not set(accepted) <= set(current["paths"])
            or repo_signature(root, with_identity=True) != current):
            continue
        counted = observation.get("own_paths")
        counted = set(counted) if isinstance(counted, list) else set(current["paths"])
        repos[str(root)] = {"worktree": current["identity"],
                            "unresolved_paths": sorted(counted - set(accepted)),
                            "epoch": entry.get("epoch") or digest(entry.get("baseline"))}
        if gitlinks:
            repos[str(root)]["gitlinks"] = gitlinks
        if len(issues) > 1:
            # Repeat the dirty detail once when moving between a dirty-only
            # notice and one accompanied by a publication issue.
            repos[str(root)]["with_publication_issue"] = True
    return {"version": 1, "session": session,
            "day": datetime.datetime.now().astimezone().date().isoformat(), "repos": repos}


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def nudge(event: dict[str, Any]) -> int:
    if event.get("hook_event_name") != "Stop":
        return 0
    path = state_path(event)
    state = load_state(path)
    session = event.get("session_id")
    issues: list[str] = []
    observations = []
    duplicates: set[str] = set()
    if state is None:
        issues.append("Git gate state could not be read")
        state = {"repos": {}}
    # The remote query can take time. Never hold the tracker lock while
    # probing it; if a tracker changed the state meanwhile, leave it intact.
    before = digest(state)
    deadline = time.monotonic() + STOP_SECONDS
    now = time.time()
    calls = rollout_calls(event, now)
    inspection_context(event, state["repos"])
    foreign: dict[str, list[str]] = {}
    # A repository's remote is asked as soon as its local checks are done, while the next one's run: each query has
    # the rest of the time limit, whatever the others take.
    checks: list[tuple[Path, dict[str, Any], dict[str, Any], Any, Any]] = []
    with ThreadPoolExecutor(max_workers=8) as remotes:
        for root_value, entry in state["repos"].items():
            if not (isinstance(root_value, str) and isinstance(entry, dict)):
                issues.append("Git gate repository state is malformed")
                continue
            root = Path(root_value)
            observation: dict[str, Any] = {}
            check = repo_check(root, entry, session if isinstance(session, str) else "", observation,
                               call_windows(state, now, calls, root))
            try:
                remote, merge_ref = next(check)
                asked = remotes.submit(live_remote_head, root, remote, merge_ref, deadline)
            except StopIteration as done:
                check, asked = None, done.value
            checks.append((root, entry, observation, check, asked))
        for root, entry, observation, check, asked in checks:
            found = asked
            if check is not None:
                try:
                    check.send(asked.result())
                except StopIteration as done:
                    found = done.value
            if observation.get("foreign_paths"):
                foreign[str(root)] = observation["foreign_paths"]
            issues.extend(found)
            observations.append((root, entry, observation, found))
    notice = (dirty_notice_manifest(session if isinstance(session, str) else "", observations)
              if type(state.get("version")) is int and state["version"] == 1 else None)
    keep = any(isinstance(entry, dict) and "receipt" in entry for entry in state["repos"].values())
    last_notice = state.get("last_dirty_notice")
    keep_notice = (isinstance(last_notice, dict)
                   and last_notice.get("session") == session
                   and last_notice.get("day") == datetime.datetime.now().astimezone().date().isoformat())
    if path.exists() or state["repos"]:
        try:
            with state_lock(path) as locked:
                if digest(load_state(path)) != before:
                    issues.append("Git gate state changed during verification; retry the check")
                elif locked:
                    if notice is not None:
                        for _, entry, observation, found in observations:
                            current = observation.get("secondary_behind_notice")
                            if current is None:
                                entry.pop("secondary_behind_notice", None)
                            elif current == entry.get("secondary_behind_notice"):
                                duplicates.add(found[0])
                            else:
                                entry["secondary_behind_notice"] = current
                        previous = last_notice.get("repos") if keep_notice and last_notice.get("version") == 1 else None
                        if not isinstance(previous, dict):
                            previous = {}
                        # Repositories not visited in this tracking period have no
                        # new evidence to invalidate a previously displayed notice.
                        tracked = state["repos"]
                        for key, prior in previous.items():
                            if key not in tracked and isinstance(prior, dict):
                                notice["repos"][key] = prior
                        for root, entry, observation, found in observations:
                            key = str(root)
                            prior = previous.get(key)
                            if not isinstance(prior, dict):
                                continue
                            now = notice["repos"].get(key)
                            if now is None:
                                if not found and (observation.get("snapshot") or {}).get("dirty_count") == 0:
                                    notice["repos"][key] = prior
                                    # The next tracked write begins a new epoch even if
                                    # another repository still has unresolved work.
                                    tracked.pop(key, None)
                            elif ({**prior, "epoch": now["epoch"]} == now
                                  and (prior.get("epoch") == now["epoch"]
                                       or not set(now["unresolved_paths"]).intersection(entry.get("own_paths", [])))):
                                duplicates.add(found[0])
                                notice["repos"][key] = prior
                    has_notice = notice is not None and bool(notice["repos"])
                    if has_notice:
                        state["last_dirty_notice"] = notice
                    else:
                        state.pop("last_dirty_notice", None)
                    if not issues and not keep:
                        if not has_notice:
                            path.unlink(missing_ok=True)
                            record_foreign(path, foreign)
                            emit({})
                            return 0
                        state["repos"] = {}
                    if digest(state) != before:
                        save_state(path, state)
        except OSError:
            duplicates.clear()
            issues.append("Git gate state could not be verified")
    issues = [issue for issue in issues if issue not in duplicates]
    if not issues:
        record_foreign(path, foreign)
        emit({})
        return 0

    detail = " | ".join(issues)
    reason = (
        "Completion Git gate found unresolved repository state: "
        f"{detail}. Before reporting completion, inspect dirty/ahead/behind state, "
        "commit the authorized task paths (`git -C <repository>` on each `git add` and `git commit`), "
        "and push in the very next call with "
        "`git push origin <branch>` alone (the installed push rule matches no longer command: "
        "codex/PARITY.md#normal-git-push-rule); then "
        "verify local HEAD equals the live remote branch head. Only paths this thread wrote "
        "(tracked writes and files changed during its tool calls) and its own commits are "
        "counted; other sessions' changes are not. A file you changed and leave uncommitted "
        "needs an owner and a date in the stale-worktree ledger (scripts/stale-worktree-changes.py "
        "handoff --request <board request id> or keep --until <date> --reason <why>), which this "
        "gate then reads as resolved; content preserved elsewhere is a reason to revert "
        "(revert-ok --preserved-in <ref>), not to leave it. See CONVENTIONS.md#completion-git-gate and "
        "conventions/multi-session-coordination.md#apply-with-commit."
    )
    if event.get("stop_hook_active") is True:
        emit({"systemMessage": reason + " Stop hooks resume a turn at most once; unresolved state remains."})
    else:
        emit({"decision": "block", "reason": reason})
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"track", "nudge", "review", "acknowledge"}:
        return 2
    event = read_event()
    return {"track": track, "nudge": nudge, "review": review, "acknowledge": acknowledge}[sys.argv[1]](event)


if __name__ == "__main__":
    raise SystemExit(main())
