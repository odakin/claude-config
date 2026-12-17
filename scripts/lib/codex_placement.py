#!/usr/bin/env python3
"""codex_placement.py — where the Codex app lists a window: start one under a named local project without widening what it may write, and read which open windows are outside it.

Why (measured, app 26.1212 / CLI 0.178): the app lists a window under a local project when the window carries an
explicit assignment, or when its working folder is EXACTLY one of the project's registered folders. It does not walk up
to a parent folder, so a worker started in `<project folder>/<repository>` is listed outside the project. Two ways into
the project widen what the window may write: every window the app assigned to a project also had the whole project
folder as a writable folder, and a window started in the project folder with the plain workspace-write sandbox writes
every repository under it. So a placed window starts IN the project folder, with the built-in `:workspace` permission
and its own workspace folders (the repository it works in and the directories named for it): the project folder itself
stays read-only. Measured on a real window: turns run by the app and a turn sent by `codex queue` kept it, writes to the
named repository and its git dir passed, and writes to the project folder and to a neighbouring repository were refused.

Two forms that look equivalent do not hold: a permission profile defined only in the window's own config is refused when
the app reopens the window (the window never starts working), and legacy `sandbox` settings with the same folders came
back read-only or with the window's folder writable, depending on whether Codex trusts the folder.

The listing rule is read from the app's own code, not documented: RULE_VERSIONS names the app versions it was read in. On
another version a verdict is a guess until the app's own listing (its `list_threads` tool) agrees once.

Used by codex-app-launch.py (start / check-self) and check-codex-window-placement.py. Reads only; Codex's databases are
opened read-only, and a layout it cannot read raises LookupError, never an empty answer.
CLI: codex_placement.py --selftest | --live-check
  --live-check asks the installed Codex CLI itself, in a throwaway CODEX_HOME (no model call, no window in the app): a
  window made with start_params() and then reopened by a second process must come back with the same write folders. Run it
  after the app was updated; exit 0 = kept, 1 = changed, 2 = cannot tell (no CLI, a request the CLI no longer takes).
"""
from __future__ import annotations

import json
import os
import plistlib
import sqlite3
import sys
from pathlib import Path

RULE_VERSIONS = {"26.1029.61003", "26.1212.42035"}
APP_PLIST = "/Applications/ChatGPT.app/Contents/Info.plist"
PERMISSION = ":workspace"


def real(path) -> str:
    return os.path.realpath(os.path.expanduser(str(path)))


# ---------------------------------------------------------------- starting a window under a project

def project_folder(projects, name: str, work: str | None = None) -> str:
    """The registered folder a placed window starts in, from the app-server's `project/list` rows. ValueError when the
    project is not registered here, is registered twice, or has no folder on this machine. With several folders, the one
    that holds the work directory, else the first."""
    found = [p for p in projects or [] if p.get("name") == name]
    if len(found) != 1:
        raise ValueError(f"アプリのプロジェクト「{name}」 がこの機械に{'無い' if not found else f' {len(found)} つある'}")
    folders = [real(r.get("path") if isinstance(r, dict) else r) for r in found[0].get("roots") or []]
    folders = [f for f in folders if os.path.isdir(f)]
    if not folders:
        raise ValueError(f"アプリのプロジェクト「{name}」 の登録フォルダがこの機械に無い")
    inside = [f for f in folders if work and (real(work) + os.sep).startswith(f + os.sep)]
    return max(inside, key=len) if inside else folders[0]


def write_folders(folder: str, work: str | None, roots) -> list[str]:
    """The folders a placed window may write: the work directory and the named ones, never the project folder itself nor
    a directory above it."""
    out = []
    for path in [*([work] if work else []), *(roots or [])]:
        p = real(path)
        if p not in out and not (folder + os.sep).startswith(p.rstrip(os.sep) + os.sep):
            out.append(p)
    if not out:
        raise ValueError("書ける場所が 1 つも無い = 作業する repo か、 書く dir を名指す")
    return out


def start_params(folder: str, write: list[str], model, effort, approval: str) -> dict:
    out = {"cwd": folder, "permissions": PERMISSION, "runtimeWorkspaceRoots": write, "approvalPolicy": approval}
    if effort:
        out["config"] = {"model_reasoning_effort": effort}
    if model:
        out["model"] = model
    return out


def readback(response: dict, folder: str, write: list[str]) -> list[str]:
    """What the made window differs in from what was asked ([] = as asked)."""
    wrong = []
    if real(response.get("cwd") or "/") != folder:
        wrong.append(f"作業フォルダ {response.get('cwd')} (頼んだ {folder})")
    profile = (response.get("activePermissionProfile") or {}).get("id")
    if profile != PERMISSION:
        wrong.append(f"権限 {profile} (頼んだ {PERMISSION})")
    got = {real(p) for p in (response.get("sandbox") or {}).get("writableRoots") or []}
    if got != set(write):
        wrong.append(f"書ける場所 {sorted(got)} (頼んだ {write})")
    return wrong


def turn_writes(context: dict) -> tuple[str, list[str]]:
    """(working folder, folders the turn may write) of one `turn_context` record. LookupError when it does not say."""
    entries = ((context.get("permission_profile") or {}).get("file_system") or {}).get("entries")
    if not context.get("cwd") or not isinstance(entries, list):
        raise LookupError("turn の権限の記録が読めない")
    write = []
    for entry in entries:
        path = entry.get("path") or {}
        if entry.get("access") != "write":
            continue
        if path.get("type") == "path":
            write.append(real(path.get("path")))
        elif (path.get("value") or {}).get("kind") == "root":
            write.append(os.sep)
    return real(context["cwd"]), sorted(set(write))


def folder_writable(folder: str, write: list[str]) -> bool:
    """Can the turn write the window's folder itself (and so everything under it)?"""
    return any((folder + os.sep).startswith(w.rstrip(os.sep) + os.sep) for w in write)


# ---------------------------------------------------------------- which windows are listed under the project

def verdict(thread_id: str, cwd: str, folders, project_ids, assigned: dict, projectless) -> tuple[str, str]:
    """('inside' | 'outside' | 'unknown', why) by the app's order: explicit assignment, 'no project' mark, exact folder."""
    if thread_id in assigned:
        return ("inside" if assigned[thread_id].get("projectId") in project_ids else "outside"), "明示の所属"
    if thread_id in projectless:
        return "outside", "プロジェクトなしの指定"
    if real(cwd) in folders:
        return "inside", "作業フォルダ = 登録フォルダ"
    if f"{os.sep}.codex{os.sep}worktrees{os.sep}" in cwd:
        return "unknown", "アプリの worktree"
    return "outside", "作業フォルダが登録フォルダと違う"


def app_version(plist: str = APP_PLIST) -> str | None:
    try:
        with open(plist, "rb") as f:
            return plistlib.load(f).get("CFBundleShortVersionString")
    except (OSError, ValueError):
        return None


def _read(path: Path):
    if not path.is_file():
        raise LookupError(f"{path} が無い")
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1)
        db.row_factory = sqlite3.Row
        return db
    except sqlite3.Error as exc:
        raise LookupError(f"{path}: {exc}") from exc


def open_windows(project: str, home: str | None = None) -> list[dict]:
    """Every window the app lists on this machine, with the verdict for `project`. LookupError when the project or the
    local records cannot be read."""
    base = Path(home or os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        state, settings_db = _read(base / "state_5.sqlite"), _read(base / ".codex-global-state.sqlite")
        folders = {real(r["path"]) for r in state.execute(
            "select r.path from project_roots r join projects p on p.id=r.project_id where p.name=?", (project,))}
        settings = {r["key"]: json.loads(r["value"]) for r in settings_db.execute(
            "select key,value from settings where scope='global' and key in "
            "('local-projects','thread-project-assignments','projectless-thread-ids')")}
        rows = [dict(r) for r in state.execute(
            "select id,coalesce(nullif(name,''),title) as name,cwd from threads where source='vscode' and archived=0 "
            "and preview<>'' and attached_thread_parent_id is null order by created_at")]
    except (sqlite3.Error, ValueError) as exc:
        raise LookupError(f"Codex の手元の記録が読めない: {exc}") from exc
    ids = {k for k, v in (settings.get("local-projects") or {}).items() if v.get("name") == project}
    if not folders or not ids:
        raise LookupError(f"プロジェクト「{project}」 の登録が読めない")
    for row in rows:
        row["verdict"], row["why"] = verdict(row["id"], row["cwd"], folders, ids,
                                             settings.get("thread-project-assignments") or {},
                                             set(settings.get("projectless-thread-ids") or []))
    return rows


# ---------------------------------------------------------------- the installed CLI keeps the permission on a reopen

def live_check(cli: str | None = None, params=start_params) -> tuple[int, str]:
    import shutil
    import subprocess
    import tempfile
    import threading
    if cli is None:
        try:
            import codex_threads
            cli = codex_threads.codex_binary()
        except Exception:  # pragma: no cover - partial checkout
            cli = shutil.which("codex")
    if not cli:
        return 2, "Codex の CLI が無い"
    base = real(tempfile.mkdtemp(prefix="codex-placement-live-"))
    top, repo = os.path.join(base, "top"), os.path.join(base, "top", "repo")
    git = os.path.join(repo, ".git")
    os.makedirs(git)
    os.makedirs(os.path.join(base, "home"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CODEX", "OPENAI"))}

    def ask(*requests):
        """The answers of one app-server process, in order."""
        p = subprocess.Popen([cli, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, cwd=top, env=dict(env, CODEX_HOME=os.path.join(base, "home")))
        timer = threading.Timer(90, p.kill)
        timer.start()
        out = []
        try:
            first = ("initialize", {"clientInfo": {"name": "codex-placement", "title": "c", "version": "1"},
                                    "capabilities": {"experimentalApi": True}})
            for n, (method, body) in enumerate((first, *requests), 1):
                body = body(out) if callable(body) else body
                p.stdin.write(json.dumps({"id": n, "method": method, "params": body}) + "\n")
                if n == 1:
                    p.stdin.write(json.dumps({"method": "initialized"}) + "\n")
                p.stdin.flush()
                for text in p.stdout:
                    got = json.loads(text) if text.lstrip().startswith("{") else {}
                    if got.get("id") == n:
                        break
                else:
                    raise LookupError(f"{method}: 答えが無い")
                if "error" in got:
                    raise LookupError(f"{method}: {got['error'].get('message')}")
                out.append(got["result"])
        finally:
            timer.cancel()
            p.stdin.close()
            p.wait(timeout=30)
        return out[1:]

    item = {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "x"}]}
    try:
        made = ask(("thread/start", params(top, [repo, git], None, None, "never")),
                   ("thread/inject_items", lambda out: {"threadId": out[-1]["thread"]["id"], "items": [item]}))[0]
        wrong = readback(made, top, [repo, git])
        if wrong:
            return 1, "作った窓が頼んだ値と違う: " + " / ".join(wrong)
        again = ask(("thread/resume", {"threadId": made["thread"]["id"]}))[0]
        wrong = readback(again, top, [repo, git])
        return (1, "開き直した窓が違う: " + " / ".join(wrong)) if wrong else (0, "開き直しても、 書ける場所は頼んだとおり")
    except (OSError, LookupError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        return 2, f"確かめられない: {exc}"
    finally:
        shutil.rmtree(base, ignore_errors=True)


# ---------------------------------------------------------------- selftest

def _selftest() -> int:
    import shutil
    import tempfile
    checks = []
    tmp = real(tempfile.mkdtemp(prefix="codex-placement-"))
    top, repo, other = (os.path.join(tmp, p) for p in ("top", "top/repo", "top/other"))
    for d in (repo, other):
        os.makedirs(os.path.join(d, ".git"))

    def refused(fn, *args):
        try:
            fn(*args)
        except (ValueError, LookupError) as exc:
            return str(exc) or "refused"
        return ""

    one = [{"name": "P", "roots": [{"path": top}]}, {"name": "Q", "roots": [{"path": other}]}]
    checks.append(("登録フォルダを名前で引く", project_folder(one, "P", repo) == top))
    checks.append(("登録が無ければ断る", "無い" in refused(project_folder, one, "R")))
    checks.append(("同じ名前が 2 つなら断る", "2 つ" in refused(project_folder, one + one[:1], "P")))
    checks.append(("登録フォルダがこの機械に無ければ断る",
                   "登録フォルダ" in refused(project_folder, [{"name": "P", "roots": [{"path": tmp + "/gone"}]}], "P")))
    checks.append(("登録フォルダが複数なら作業先を含む方",
                   project_folder([{"name": "P", "roots": [{"path": other}, {"path": top}]}], "P", repo) == top))
    git = os.path.join(repo, ".git")
    checks.append(("書ける場所 = 作業先と名指した dir だけ", write_folders(top, repo, [git, repo]) == [repo, git]))
    checks.append(("登録フォルダ自体とその上は書ける場所に入れない", write_folders(top, top, [tmp, "/", repo]) == [repo]))
    checks.append(("書ける場所が無ければ断る", bool(refused(write_folders, top, top, []))))
    p = start_params(top, [repo], "m", "xhigh", "never")
    checks.append(("起動の値: 登録フォルダ・組み込みの権限・窓ごとの書ける場所、 旧い sandbox の欄は渡さない",
                   p["cwd"] == top and p["permissions"] == ":workspace" and p["runtimeWorkspaceRoots"] == [repo]
                   and "sandbox" not in p and p["config"] == {"model_reasoning_effort": "xhigh"}))
    good = {"cwd": top, "activePermissionProfile": {"id": ":workspace"}, "sandbox": {"writableRoots": [repo]}}
    checks.append(("読み戻し: 頼んだとおりなら空", readback(good, top, [repo]) == []))
    for label, bad in (("作業フォルダ", dict(good, cwd=repo)), ("権限", dict(good, activePermissionProfile=None)),
                       ("書ける場所が広い", dict(good, sandbox={"writableRoots": [repo, top]})),
                       ("書ける場所が無い", dict(good, sandbox={}))):
        checks.append((f"読み戻し: {label}の違いを出す", len(readback(bad, top, [repo])) == 1))

    def context(*write, cwd=top, root="read"):
        return {"cwd": cwd, "permission_profile": {"file_system": {"entries": [
            {"path": {"type": "special", "value": {"kind": "root"}}, "access": root},
            *({"path": {"type": "path", "path": w}, "access": "write"} for w in write)]}}}

    checks.append(("turn の記録: 作業先だけなら登録フォルダは書けない", not folder_writable(*turn_writes(context(repo)))))
    checks.append(("turn の記録: 登録フォルダが書けるのを見つける", folder_writable(*turn_writes(context(repo, top)))))
    checks.append(("turn の記録: 全部書けるのも見つける", folder_writable(*turn_writes(context(root="write")))))
    checks.append(("turn の記録: 権限の欄が無ければ読めないと言う", bool(refused(turn_writes, {"cwd": top}))))

    home = os.path.join(tmp, "home")
    os.makedirs(home)
    db = sqlite3.connect(os.path.join(home, "state_5.sqlite"))
    db.executescript("create table projects(id,name);create table project_roots(project_id,position,path);"
                     "create table threads(id,name,title,cwd,source,archived,preview,attached_thread_parent_id,created_at);")
    db.execute("insert into projects values('s','P')")
    db.execute("insert into project_roots values('s',0,?)", (top,))
    for i, (tid, cwd, source, archived) in enumerate((("in", top, "vscode", 0), ("out", repo, "vscode", 0),
                                                      ("given", repo, "vscode", 0), ("none", top, "vscode", 0),
                                                      ("tree", "/u/.codex/worktrees/a/repo", "vscode", 0),
                                                      ("closed", repo, "vscode", 1), ("hidden", repo, "exec", 0))):
        db.execute("insert into threads values(?,?,?,?,?,?,'x',null,?)", (tid, "", tid, cwd, source, archived, i))
    db.commit()
    db.close()
    db = sqlite3.connect(os.path.join(home, ".codex-global-state.sqlite"))
    db.execute("create table settings(scope,key,value)")
    for key, value in (("local-projects", {"l": {"name": "P"}}), ("projectless-thread-ids", ["none"]),
                       ("thread-project-assignments", {"given": {"projectId": "l"}})):
        db.execute("insert into settings values('global',?,?)", (key, json.dumps(value)))
    db.commit()
    db.close()
    got = {r["id"]: r["verdict"] for r in open_windows("P", home)}
    checks.append(("開いている窓だけを判定: フォルダの一致 = 中、 子フォルダ = 外、 明示の所属 = 中、 なしの指定 = 外", got == {
        "in": "inside", "out": "outside", "given": "inside", "none": "outside", "tree": "unknown"}))
    checks.append(("登録の無い名前は「読めない」 と言う", bool(refused(open_windows, "Z", home))))
    checks.append(("記録の無い機械は「読めない」 と言う", bool(refused(open_windows, "P", tmp))))
    shutil.rmtree(tmp, ignore_errors=True)
    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    print(f"codex_placement selftest: {len(checks) - len(failed)}/{len(checks)}")
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(_selftest())
    if sys.argv[1:] == ["--live-check"]:
        code, words = live_check()
        print({0: "✅ ", 1: "⛔ ", 2: "分からない: "}[code] + words)
        sys.exit(code)
    print(__doc__)
