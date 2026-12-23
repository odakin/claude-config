#!/usr/bin/env python3
r"""check-py-escapes.py — .py に書いた無効な escape (`"\d"` など) を、 新しく足す commit で止める / 木ぜんぶで数える (--staged / --tree / --selftest)

なぜ (実測): 古い Python (macOS の system python 3.9 など) は無効な escape に既定では何も言わず、 CI の新しい Python (3.12 以上) は
初回の compile で stderr に `SyntaxWarning: invalid escape sequence` を出す。 手元では緑のまま、 「hook・道具が何も出力しない」 ことを
確かめる試験が CI でだけ落ちた。 docstring の中の正規表現や path の例で起きやすい。 直し方の規約 =
conventions/debugging-discipline.md#runner-image-vs-commit。

見方: compile() が出す警告を拾う (古い Python でも DeprecationWarning として出る = 既定で隠れているだけ)。 正規表現で文字列を
探さないので、 raw 文字列・f-string・bytes の区別は Python 自身のもの。 file は実行も import もしない。
見ないもの: .sh の heredoc に書いた Python、 文法の誤りで compile できない file (ほかの検査の仕事 = 1 行出して通す)。

使い方:
  check-py-escapes.py --staged        これから入る .py のうち、 HEAD の版より無効な escape が増えたものを出して exit 1 (前から在る分では
                                      止めない)。 3 = 検査が走らなかった。 1 回だけ通す = CLAUDE_PY_ESCAPE_GUARD=0
  check-py-escapes.py --tree DIR...   git に登録された .py を全部見て列挙 (あれば exit 1)
  check-py-escapes.py --selftest
標準 library だけ、 macOS / Linux / Windows で同じ。
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

INVALID_RE = re.compile(r"invalid (?:octal )?escape sequence")


def findings(src, name):
    """[(行, 警告の文)]。 compile できない file は None。"""
    with warnings.catch_warnings(record=True) as got:
        warnings.simplefilter("always")
        try:
            compile(src, name, "exec", dont_inherit=True)
        except (SyntaxError, ValueError):
            return None
    return [(w.lineno, str(w.message).split(". ")[0]) for w in got if INVALID_RE.search(str(w.message))]


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=60)


def blob(spec, cwd=None):
    # --filters = smudge 済みの中身 (git-crypt の repo の .py も平文で読む)。 無い版 (新しい file の HEAD) は None
    r = git("cat-file", "--filters", spec, cwd=cwd)
    return r.stdout if r.returncode == 0 else None


def staged(cwd=None, out=print):
    if os.environ.get("CLAUDE_PY_ESCAPE_GUARD") == "0":
        return 0
    r = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", "--", "*.py", cwd=cwd)
    if r.returncode != 0:
        print(f"[py-escapes] 検査が走らなかった: {r.stderr.decode('utf-8', 'replace').strip()[:200]}", file=sys.stderr)
        return 3
    bad = 0
    for rel in filter(None, r.stdout.decode("utf-8", "surrogateescape").split("\0")):
        now = blob(f":{rel}", cwd)
        got = findings(now, rel) if now is not None else None
        if got is None:
            out(f"⚠️ [py-escapes] {rel}: 読めないか compile できない = 見ていない")
            continue
        if not got:
            continue
        old = blob(f"HEAD:{rel}", cwd)
        if len(got) <= len((findings(old, rel) or []) if old is not None else []):
            continue
        bad += 1
        for ln, msg in got:
            out(f"❌ [py-escapes] {rel}:{ln}  {msg}")
    if bad:
        out("   → 正規表現や path の例なら raw 文字列 (r\"…\"・r\"\"\"…\"\"\") に、 ほかの escape も使う文字列ならその \\ だけを \\\\ にする。"
            " 新しい Python はこの形に警告を出し、 出力の無いことを見る試験が CI でだけ落ちる。 1 回だけ通す = CLAUDE_PY_ESCAPE_GUARD=0")
    return 1 if bad else 0


def tree(dirs, out=print):
    n = files = 0
    for d in dirs:
        r = git("ls-files", "-z", "--", "*.py", cwd=d)
        if r.returncode != 0:
            print(f"[py-escapes] git の repo でない: {d}", file=sys.stderr)
            return 3
        for rel in filter(None, r.stdout.decode("utf-8", "surrogateescape").split("\0")):
            p = Path(d) / rel
            try:
                got = findings(p.read_bytes(), rel)
            except OSError:
                continue
            files += 1
            for ln, msg in got or []:
                n += 1
                out(f"{p}:{ln}  {msg}")
    out(f"py-escapes: {files} file、 無効な escape {n} か所")
    return 1 if n else 0


def selftest():
    fails = []

    def check(cond, label):
        print(("  PASS: " if cond else "  FAIL: ") + label)
        if not cond:
            fails.append(label)

    bs = "\\"
    check(findings(f'x = "{bs}d"\n', "a.py") and not findings(f'x = r"{bs}d"\n', "a.py"), "無効な escape を拾い、 raw 文字列は拾わない")
    check(not findings(f'x = "{bs}n{bs}t{bs}{bs}d"\n', "a.py"), "有効な escape と、 二重にした逆斜線は拾わない")
    check(bool(findings(f'"""説明 {bs}d+"""\n', "a.py")), "docstring の中も拾う")
    check(findings("def (\n", "a.py") is None, "compile できない file は None")
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("GIT_") or k == "CLAUDE_PY_ESCAPE_GUARD"}
    try:
        with tempfile.TemporaryDirectory() as td:
            def g(*a):
                r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null", *a],
                                   cwd=td, capture_output=True)
                assert r.returncode == 0, r.stderr
            said = []
            g("init", "-q")
            (Path(td) / "old.py").write_text(f'x = "{bs}d"\n', encoding="utf-8")
            g("add", "-A")
            check(staged(td, said.append) == 1 and "old.py:1" in said[0], "--staged: 新しい file の無効な escape で exit 1、 行を名指す")
            g("commit", "-qm", "0")
            (Path(td) / "old.py").write_text(f'x = "{bs}d"\ny = 1\n', encoding="utf-8")
            g("add", "-A")
            check(staged(td, said.append) == 0, "--staged: 前から在る分では止めない")
            (Path(td) / "old.py").write_text(f'x = "{bs}d"\ny = "{bs}w"\n', encoding="utf-8")
            check(staged(td, said.append) == 0, "--staged: stage していない変更は見ない")
            g("add", "-A")
            check(staged(td, said.append) == 1, "--staged: 1 つ増えれば止める")
            os.environ["CLAUDE_PY_ESCAPE_GUARD"] = "0"
            check(staged(td, said.append) == 0, "--staged: 逃げ道の環境変数で通る")
            del os.environ["CLAUDE_PY_ESCAPE_GUARD"]
            (Path(td) / "old.py").write_text("def (\n", encoding="utf-8")
            g("add", "-A")
            said.clear()
            check(staged(td, said.append) == 0 and "見ていない" in said[0], "--staged: compile できない file は 1 行出して通す")
            check(tree([td], said.append) == 0 and "1 file" in said[-1], "--tree: 数を出す")
        with tempfile.TemporaryDirectory() as td:
            check(staged(td, print) == 3, "--staged: git の repo でなければ 3 (検査が走らなかった)")
    finally:
        os.environ.update(saved)
    print("==== RESULT:", "ALL PASS" if not fails else f"FAIL={len(fails)}")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--tree", nargs="+", metavar="DIR")
    g.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    return staged() if a.staged else tree(a.tree)


if __name__ == "__main__":
    sys.exit(main())
