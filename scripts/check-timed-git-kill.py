#!/usr/bin/env python3
"""check-timed-git-kill.py — Python の道具が、 lock を取る git を時間切れつきの subprocess.run で呼んでいる所を見つける (= 時間切れで git を即座に殺し、 index.lock を残しうる形): commit の警告 (--staged) と棚卸し (--paths / --tree)。

規約 (症状・直し方) = conventions/multi-session-coordination.md#stale-index-lock-blocks-clone。 直し方 = 止め方の部品
scripts/lib/stop_first.py の run (subprocess.run と同じ呼び方で、 時間切れは終了の合図 SIGTERM が先) を通す。 掲示板の engine は
board_transport.run_stop_first。
由来 (実測): 作業 tree を書いている途中の git を時間切れで即座に殺した道具が、 空の index.lock と書きかけの file を残し、 clone の
最新化が何十時間も止まった。 同じ形の呼び出しは道具のあちこちにあり (直す前は 19 か所)、 新しく書く道具でもまた入る。

述語 (Python の AST で読む):
  subprocess.run / check_output / call / check_call を timeout= つきで呼び、 第 1 引数が "git" で始まる list / tuple の文字列で:
  (a) 直の呼び出し = その list の文字列に lock を取る操作 (下の LOCK_VERBS) がある
  (b) git を包む関数 = その list に `*args` (展開) があり、 同じ file の中のその関数の呼び元が lock を取る操作を渡す
      (呼び元の引数の文字列 = 位置引数の文字列と、 位置引数に渡した list / tuple の中の文字列。 最初に現れた git の操作の語で判定)
  lock を取る操作 = index・作業 tree・ref を書く操作 (merge checkout switch restore reset rebase pull cherry-pick revert stash
  commit add rm mv am read-tree update-index update-ref fetch push gc repack prune pack-refs worktree) と、 index を書き直すために
  optional lock を取る `status`・作業 tree との `diff`。 ただし git の argv に `--no-optional-locks` があれば status / diff は除き、
  diff は `--cached` / `--staged` / `--no-index` のどれかがあれば除く。
  試験の中は見ない = 時間切れの呼び出しか呼び元が、 名前に `selftest` を含むか `test` で始まる関数の中にあるとき、 と file の名が
  `test_*.py` / `*_test.py` / `*.test.py` のとき (一時の repo で動くので、 lock が残っても害が無い)。
  見ない (受け入れる取り逃し): `branch` / `tag` / `remote` / `config` / `symbolic-ref` (道具では読む形がほとんど) / 操作の語が
  文字で書かれていない呼び元 (変数で渡す) / 別の file から呼ぶ包む関数 / `Popen(...).communicate(timeout=...)` / shell script
  (`timeout` は既定で SIGTERM を送る = 対象外)。

面:
  --staged [--repo DIR]   commit の警告。 stage した .py を index の blob で読み (smudge を通す = git-crypt の path も
                          unlock 済みなら平文、 層1 hook-authoring.md#blob-read-git-crypt。 復号できない・UTF-8 でない file は
                          その 1 本だけ外し、 件数と例を 1 行出す)、 当たりのうち、 呼び出しの行か包む関数の
                          時間切れの行が、 この commit で足した行 (`git diff --cached -U0`) に入るものだけを出す。 commit は
                          止めない = 見出し `check-timed-git-kill: 警告` と当たりを stderr に出して exit 0。 呼び元 =
                          scripts/pre-commit-bib と scripts/public-precommit-runner.sh (見出しの無い非 0 = 異常終了の 1 行)
  --paths FILE...         与えた file の全文を見て当たりを全部出す (exit 0)
  --tree DIR              棚卸し。 DIR が git repo ならその repo、 そうでなければ直下の各 git repo の、 track 済みの .py を見る
                          (exit 0)
exit: 0 = 走った (当たりの有無に依らない) / 3 = 検査が走っていない (git repo でない・git が失敗・内部の例外)。
escape hatch: CLAUDE_TIMED_GIT_KILL_GUARD=0 (--staged だけ)
selftest: python3 check-timed-git-kill.py --selftest / mutants: check-timed-git-kill.mutants.json (check-foil-teeth.py が読む)
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from git_blob import read_blob  # noqa: E402  (ほかの commit の検査と同じ読み口 = git-crypt の path も unlock 済みなら平文)

HEADING = "check-timed-git-kill:"
WARN_HEADING = HEADING + " 警告"
NOT_RUN = HEADING + " 検査が走っていない"
ENV_SKIP = "CLAUDE_TIMED_GIT_KILL_GUARD"
DOC = "conventions/multi-session-coordination.md#stale-index-lock-blocks-clone"
FUNCS = {"run", "check_output", "call", "check_call"}
LOCK_VERBS = {"merge", "checkout", "switch", "restore", "reset", "rebase", "pull", "cherry-pick", "revert", "stash", "commit",
              "add", "rm", "mv", "am", "read-tree", "update-index", "update-ref", "fetch", "push", "gc", "repack", "prune",
              "pack-refs", "worktree", "status", "diff"}
OTHER_VERBS = {"show", "log", "rev-parse", "rev-list", "ls-files", "ls-tree", "cat-file", "diff-tree", "merge-base", "for-each-ref",
               "blame", "grep", "check-attr", "merge-file", "name-rev", "shortlog", "diff-index", "diff-files", "hash-object",
               "write-tree", "commit-tree", "count-objects", "var", "check-ignore", "ls-remote", "show-ref", "cherry",
               "format-patch", "archive", "fsck", "mktree", "branch", "tag", "remote", "config", "symbolic-ref", "describe",
               "clean", "apply", "init", "clone", "notes", "reflog", "submodule", "interpret-trailers", "version", "help"}
ALL_VERBS = LOCK_VERBS | OTHER_VERBS


def _strs(node) -> list:
    """list / tuple の要素の文字列 (文字列でない要素は "?"、 展開は "*")。 list / tuple でなければ None。"""
    if isinstance(node, (ast.List, ast.Tuple)):
        out = []
        for e in node.elts:
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                out.append(e.value)
            elif isinstance(e, ast.Starred):
                out.append("*")
            else:
                out.append("?")
        return out
    return None


def _is_timed_subprocess(c) -> bool:
    if not isinstance(c, ast.Call):
        return False
    f = c.func
    return (isinstance(f, ast.Attribute) and f.attr in FUNCS and isinstance(f.value, ast.Name)
            and f.value.id == "subprocess" and any(k.arg == "timeout" for k in c.keywords) and bool(c.args))


def _lock_verb(words: list, argv_extra: list) -> str:
    """words (git の操作の語を含む文字列の並び) の最初の操作の語が lock を取るなら、 その語。 違えば ""。
    argv_extra = 時間切れの呼び出しの argv の文字列 (--no-optional-locks の有無を見る)。"""
    verb = next((w for w in words if w in ALL_VERBS), "")
    if verb not in LOCK_VERBS:
        return ""
    no_opt = "--no-optional-locks" in argv_extra or "--no-optional-locks" in words
    if verb in ("status", "diff") and no_opt:
        return ""
    if verb == "diff" and any(w in ("--cached", "--staged", "--no-index") for w in words):
        return ""
    return verb


def _call_words(c) -> list:
    """呼び元の引数の文字列 = 位置引数の文字列と、 位置引数に渡した list / tuple の中の文字列 (順に)。"""
    out = []
    for a in c.args:
        if isinstance(a, ast.Constant) and isinstance(a.value, str):
            out.append(a.value)
        else:
            s = _strs(a)
            if s:
                out.extend(x for x in s if x not in ("?", "*"))
    return out


def _test_file(path: str) -> bool:
    b = os.path.basename(path or "")
    return b.startswith("test_") or b.endswith("_test.py") or b.endswith(".test.py")


def findings(src: str, path: str = "") -> list:
    """当たりの一覧: dict(line = 報告する行, timed_line = 時間切れの呼び出しの行, verb, kind = direct|wrapper, func)。"""
    if _test_file(path):
        return []
    tree = ast.parse(src)
    out = []
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]

    def in_test(line) -> bool:
        for f in funcs:
            if f.lineno <= line <= (f.end_lineno or f.lineno):
                n = f.name.lower()
                if "selftest" in n or "self_test" in n or n.startswith("test"):
                    return True
        return False

    def innermost(line):
        best = None
        for f in funcs:
            if f.lineno <= line <= (f.end_lineno or f.lineno):
                if best is None or f.lineno >= best.lineno:
                    best = f
        return best

    for c in ast.walk(tree):
        if not _is_timed_subprocess(c) or in_test(c.lineno):
            continue
        argv = _strs(c.args[0])
        if not argv or argv[0] != "git":
            continue
        lits = [w for w in argv if w not in ("?", "*")]
        if "*" not in argv:
            v = _lock_verb(lits[1:], lits)
            if v:
                out.append(dict(line=c.lineno, timed_line=c.lineno, verb=v, kind="direct", func=""))
            continue
        v = _lock_verb(lits[1:], lits)      # 包む関数の argv 自体に操作の語がある形 (`["git", "fetch", *args]`)
        if v:
            out.append(dict(line=c.lineno, timed_line=c.lineno, verb=v, kind="direct", func=""))
            continue
        fn = innermost(c.lineno)
        if fn is None:
            continue
        for site in ast.walk(tree):
            if not isinstance(site, ast.Call) or site is c:
                continue
            f = site.func
            name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
            if name != fn.name or in_test(site.lineno):
                continue
            v = _lock_verb(_call_words(site), lits)
            if v:
                out.append(dict(line=site.lineno, timed_line=c.lineno, verb=v, kind="wrapper", func=fn.name))
    out.sort(key=lambda d: (d["line"], d["timed_line"]))
    return out


def _git(repo, *args, text=True):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=text, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {(p.stderr or '').strip()[:160]}")
    return p.stdout


def added_lines(repo, path: str) -> set:
    """この commit で足した行の番号 (index の側)。"""
    out, cur = set(), None
    for ln in _git(repo, "diff", "--cached", "-U0", "--no-color", "--no-ext-diff", "--", path).splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", ln)
        if m:
            start, n = int(m.group(1)), int(m.group(2) or "1")
            out.update(range(start, start + n))
    return out


def _fmt(path: str, f: dict) -> str:
    if f["kind"] == "direct":
        return f"  {path}:{f['line']} git {f['verb']} を時間切れつきの subprocess で直に呼ぶ"
    return (f"  {path}:{f['line']} git {f['verb']} を包む関数 {f['func']} に渡す (時間切れの呼び出し = {path}:{f['timed_line']})")


FIX = (f"  → 時間切れの git は止め方の部品 scripts/lib/stop_first.py の run を通す (subprocess.run と同じ呼び方。 時間切れは SIGTERM が先 ="
       f" 殺された git が index.lock を残さない)。 規約 = {DOC}。 commit は止めない (警告だけ)")


def cmd_staged(repo: str) -> int:
    if os.environ.get(ENV_SKIP) == "0":
        return 0
    try:
        top = _git(repo, "rev-parse", "--show-toplevel").strip()
        names = [p for p in _git(top, "-c", "core.quotepath=off", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
                 .split("\0") if p.endswith(".py")]
        lines, unread = [], []
        for p in names:
            rc, data = read_blob(f":{p}", cwd=top, timeout=60)
            if rc != 0:
                unread.append(p)
                continue
            try:
                src = data.decode("utf-8")
            except UnicodeDecodeError:
                unread.append(p)  # 復号できない暗号文 (lock 中の clone) か UTF-8 でない: この 1 本だけ外す (検査の全体は止めない)
                continue
            try:
                fs = findings(src, p)
            except SyntaxError:
                continue
            if not fs:
                continue
            added = added_lines(top, p)
            lines += [_fmt(p, f) for f in fs if f["line"] in added or f["timed_line"] in added]
    except Exception as exc:  # noqa: BLE001 — 検査が走らなかったことを 1 行で言う
        print(f"{NOT_RUN} ({type(exc).__name__}: {str(exc)[:160]})", file=sys.stderr)
        return 3
    if unread:
        print(f"{HEADING} 読めなかった .py {len(unread)} 件はこの commit で見ていない (例 {unread[0]}。 git-crypt の lock 中か UTF-8 でない)",
              file=sys.stderr)
    if lines:
        print(WARN_HEADING + " lock を取る git を時間切れで即座に殺す形 (" + str(len(lines)) + " 件)", file=sys.stderr)
        for ln in lines:
            print(ln, file=sys.stderr)
        print(FIX, file=sys.stderr)
    return 0


def _report(items, unread: int = 0) -> int:
    n = 0
    for path, src in items:
        try:
            fs = findings(src, path)
        except SyntaxError:
            continue
        for f in fs:
            print(_fmt(path, f))
            n += 1
    tail = f" (読めずに外した {unread} 件 = 無い file・git-crypt の lock 中・UTF-8 でない)" if unread else ""
    print(f"{HEADING} 当たり {n} 件{tail}")
    return 0


def cmd_paths(paths) -> int:
    items, unread = [], 0
    for p in paths:
        try:
            items.append((p, Path(p).read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            unread += 1
    return _report(items, unread)


def cmd_tree(root: str) -> int:
    r = Path(root)
    repos = [r] if (r / ".git").exists() else sorted(d for d in r.iterdir() if (d / ".git").exists())
    items, unread = [], 0
    try:
        for repo in repos:
            for p in _git(repo, "-c", "core.quotepath=off", "ls-files", "-z", "--", "*.py").split("\0"):
                if not p:
                    continue
                try:
                    items.append((f"{repo.name}/{p}", (repo / p).read_text(encoding="utf-8")))
                except (OSError, UnicodeDecodeError):
                    unread += 1
    except Exception as exc:  # noqa: BLE001
        print(f"{NOT_RUN} ({type(exc).__name__}: {str(exc)[:160]})", file=sys.stderr)
        return 3
    return _report(items, unread)


# ---------------- selftest ----------------

SAMPLES = {
    "direct_merge": ('import subprocess\n'
                     'subprocess.run(["git", "-C", "r", "merge", "--ff-only", "@{u}"], capture_output=True, timeout=10)\n', ["merge"]),
    "direct_log": ('import subprocess\n'
                   'subprocess.run(["git", "log", "-1"], capture_output=True, timeout=10)\n', []),
    "untimed_merge": ('import subprocess\n'
                      'subprocess.run(["git", "merge", "x"], capture_output=True)\n', []),
    "wrapper_reset": ('import subprocess\n'
                      'def g(repo, *a):\n'
                      '    return subprocess.run(["git", "-C", repo, *a], capture_output=True, timeout=30)\n'
                      'g("r", "rev-parse", "HEAD")\n'
                      'g("r", "reset", "-q", "--", "f")\n', ["reset"]),
    "wrapper_list_arg": ('import subprocess\n'
                         'def _git(args, cwd):\n'
                         '    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=30)\n'
                         '_git(["checkout", "-q", "--", "f"], ".")\n', ["checkout"]),
    "wrapper_read_only": ('import subprocess\n'
                          'def g(*a):\n'
                          '    return subprocess.run(["git", *a], capture_output=True, timeout=30)\n'
                          'g("show", "HEAD:x")\n'
                          'g("ls-files", "-z")\n', []),
    "wrapper_stop_first": ('import subprocess\n'
                           'from stop_first import run as _run_stop_first\n'
                           'def g(*a):\n'
                           '    return _run_stop_first(["git", *a], capture_output=True, timeout=30)\n'
                           'g("merge", "--ff-only", "@{u}")\n', []),
    "status_no_optional_locks": ('import subprocess\n'
                                 'def g(*a):\n'
                                 '    return subprocess.run(["git", "--no-optional-locks", *a], capture_output=True, timeout=30)\n'
                                 'g("status", "--porcelain")\n', []),
    "status_plain": ('import subprocess\n'
                     'def g(*a):\n'
                     '    return subprocess.run(["git", *a], capture_output=True, timeout=30)\n'
                     'g("status", "--porcelain")\n', ["status"]),
    "diff_cached": ('import subprocess\n'
                    'subprocess.run(["git", "diff", "--cached", "--name-only"], capture_output=True, timeout=30)\n', []),
    "diff_worktree": ('import subprocess\n'
                      'subprocess.run(["git", "diff", "--name-only"], capture_output=True, timeout=30)\n', ["diff"]),
    "verb_in_wrapper_argv": ('import subprocess\n'
                             'def fetch(*a):\n'
                             '    return subprocess.run(["git", "fetch", *a], capture_output=True, timeout=30)\n', ["fetch"]),
    "in_selftest": ('import subprocess\n'
                    'def _selftest():\n'
                    '    subprocess.run(["git", "commit", "-q", "-m", "x"], capture_output=True, timeout=30)\n', []),
    "site_in_test": ('import subprocess\n'
                     'def g(*a):\n'
                     '    return subprocess.run(["git", *a], capture_output=True, timeout=30)\n'
                     'def test_it():\n'
                     '    g("push", "origin", "main")\n', []),
    "branch_read": ('import subprocess\n'
                    'def g(*a):\n'
                    '    return subprocess.run(["git", *a], capture_output=True, timeout=30)\n'
                    'g("branch", "-r", "--contains", "HEAD")\n', []),
}


def selftest() -> int:
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        print(("  PASS " if cond else "  FAIL ") + label)
        ok, fail = ok + bool(cond), fail + (not cond)

    for name, (src, want) in SAMPLES.items():
        got = [f["verb"] for f in findings(src)]
        check(got == want, f"述語: {name} = {want} (got {got})")
    check(findings(SAMPLES["direct_merge"][0], "scripts/test_tool.py") == [] and bool(findings(SAMPLES["direct_merge"][0], "scripts/tool.py")),
          "述語: 試験の file の名 (test_*.py) は見ない、 同じ中身の道具は見る")
    with tempfile.TemporaryDirectory(prefix="timed-git-kill-") as td:
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        os.environ.pop(ENV_SKIP, None)

        def g(*a):
            subprocess.run(["git", "-C", td, *a], env=env, capture_output=True, check=True)
        g("init", "-q", "-b", "main")
        old = SAMPLES["wrapper_reset"][0]
        Path(td, "tool.py").write_text(old)
        g("add", "tool.py")
        g("commit", "-q", "-m", "base", "--no-verify")
        me = os.path.abspath(__file__)

        def staged():
            p = subprocess.run([sys.executable, me, "--staged", "--repo", td], capture_output=True, text=True, env=env)
            return p.returncode, p.stderr
        Path(td, "tool.py").write_text(old + "# a comment line\n")
        g("add", "tool.py")
        rc, err = staged()
        check(rc == 0 and WARN_HEADING not in err, "--staged: 既存の当たりは、 触っていない行なら出さない (足した行だけを出す)")
        Path(td, "tool.py").write_text(old + 'g("r", "stash", "push")\n')
        g("add", "tool.py")
        rc, err = staged()
        check(rc == 0 and WARN_HEADING in err and "git stash" in err and "tool.py:6" in err,
              "--staged: 足した呼び元が lock を取る操作を渡す = 警告を出し、 exit 0 (止めない)")
        env2 = dict(env, **{ENV_SKIP: "0"})
        p = subprocess.run([sys.executable, me, "--staged", "--repo", td], capture_output=True, text=True, env=env2)
        check(p.returncode == 0 and not p.stderr.strip(), "--staged: escape hatch (CLAUDE_TIMED_GIT_KILL_GUARD=0) で何も出さない")
        p = subprocess.run([sys.executable, me, "--staged", "--repo", os.path.join(td, "nope")], capture_output=True, text=True, env=env)
        check(p.returncode == 3 and NOT_RUN in p.stderr, "--staged: git repo でない = 走っていない (exit 3、 見出しつき)")

        # git-crypt の path (層1 hook-authoring.md#blob-read-git-crypt): index の blob は暗号文 (先頭 \0GITCRYPT\0 + UTF-8 で
        # ない byte)、 smudge を通すと平文。 git-crypt の無い機械でも同じ形を作れるよう、 clean で頭を付け smudge で外す filter と、
        # 差分を平文で見せる textconv (git-crypt の diff=git-crypt と同じ役) を一時 repo に置く
        cr = os.path.join(td, "crypt")
        os.makedirs(os.path.join(cr, "private"))
        fc = os.path.join(td, "fakecrypt.py")
        Path(fc).write_text('import sys\nH = b"\\0GITCRYPT\\0\\xbb"\nm = sys.argv[1]\n'
                            'd = open(sys.argv[2], "rb").read() if m == "textconv" else sys.stdin.buffer.read()\n'
                            'sys.stdout.buffer.write((d if d.startswith(H) else H + d) if m == "clean" else (d[len(H):] if d.startswith(H) else d))\n')

        def gc(*a):
            subprocess.run(["git", "-C", cr, *a], env=env, capture_output=True, check=True)
        gc("init", "-q", "-b", "main")
        for k, mode in (("filter.fakecrypt.clean", "clean"), ("filter.fakecrypt.smudge", "smudge"), ("diff.fakecrypt.textconv", "textconv")):
            gc("config", k, f'"{sys.executable}" "{fc}" {mode}')
        Path(cr, ".gitattributes").write_text("private/** filter=fakecrypt diff=fakecrypt\n")
        Path(cr, "README.md").write_text("base\n")
        gc("add", ".gitattributes", "README.md")
        gc("commit", "-q", "-m", "base", "--no-verify")
        for rel in ("private/tool.py", "tool.py"):
            Path(cr, rel).write_text(SAMPLES["direct_merge"][0])
        gc("add", "-A")
        raw = subprocess.run(["git", "-C", cr, "show", ":private/tool.py"], env=env, capture_output=True).stdout
        try:
            raw.decode("utf-8")
            undecodable = False
        except UnicodeDecodeError:
            undecodable = True
        check(raw.startswith(b"\0GITCRYPT\0") and undecodable, "fixture: 暗号化の path の index の blob は暗号文 (UTF-8 で読めない)")
        p = subprocess.run([sys.executable, me, "--staged", "--repo", cr], capture_output=True, text=True, env=env)
        check(p.returncode == 0 and "  private/tool.py:2 git merge" in p.stderr,
              "--staged: 暗号化の path の .py も平文で読み、 当たりを平文の行番号で出す")
        check("  tool.py:2 git merge" in p.stderr, "--staged: 同じ commit の平文の .py も見る (1 本の暗号文で検査の全体を落とさない)")
        check(NOT_RUN not in p.stderr and "Error" not in p.stderr, "--staged: 暗号化の path で内部の例外を出さない")
        gc("config", "--unset", "filter.fakecrypt.smudge")       # 復号できない clone (lock 中) の形
        gc("config", "--unset", "diff.fakecrypt.textconv")
        p = subprocess.run([sys.executable, me, "--staged", "--repo", cr], capture_output=True, text=True, env=env)
        check(p.returncode == 0 and "読めなかった .py 1 件" in p.stderr and "private/tool.py" in p.stderr and NOT_RUN not in p.stderr,
              "--staged: 復号できない .py はその 1 本だけ外し、 件数と例を 1 行出す (exit 0)")
        check("  tool.py:2 git merge" in p.stderr, "--staged: 復号できない .py があっても平文の .py は見る")
        p = subprocess.run([sys.executable, me, "--paths", os.path.join(cr, "tool.py"), fc + ".nope"], capture_output=True, text=True, env=env)
        check(p.returncode == 0 and "当たり 1 件" in p.stdout and "読めずに外した 1 件" in p.stdout,
              "--paths: 読めずに外した file の数を最後の行に出す")
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 0 if fail == 0 else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--paths", nargs="+")
    g.add_argument("--tree")
    g.add_argument("--selftest", action="store_true")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.staged:
        return cmd_staged(a.repo)
    if a.paths:
        return cmd_paths(a.paths)
    return cmd_tree(a.tree)


if __name__ == "__main__":
    sys.exit(main())
