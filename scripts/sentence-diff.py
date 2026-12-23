#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sentence-diff.py — 1 行が数千字の文書 (規約の箇条・表の行) の変更を、 文ごとに「消えた文・増えた文」 で出す。--selftest 内蔵 (network 不要)。

なぜ要るか: 行の差分は、 1 文を足しただけでも数千字の行を 2 本並べる = 何が変わったかを人も agent も読み取れない。
`git diff --word-diff-regex` は環境によって日本語を byte で切る (conventions/shell-multibyte-truncation.md#git-word-diff-regex-bytes)。
この道具は文の終わり (。 と、 空白の前の . ! ?) と改行で切り、 前後の多重集合の差を取る = 動いただけの文は出ない。

使い方:
  sentence-diff.py <repo> <commit> <path>             その commit が変えた文 (親との比べ)
  sentence-diff.py <repo> <ref>..<ref> <path>         2 つの版の間
  sentence-diff.py --files <前の file> <後の file>     手元の 2 つの file (検収に出された候補と今の版、 など)
  --max N   1 文に出す字数 (既定 1200、 0 = 全部)。 切った文には残りの字数を書く

読み方:
  - 文の順が変わっただけ・段が移っただけの変更は「変わった文は無い」 と出る = 移したかどうかは行の差分で見る
  - 版が読めない (path の誤り・まだ無い file) ときは、 空の版として扱い、 その旨を 1 行で出す (黙って「全部増えた」 にしない)
  - 終了値: 0 = 比べた / 2 = 両方の版が読めない・引数の誤り
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter

CUT = re.compile(r"(?<=。)|(?<=[.!?])(?=\s)|\n")


def sentences(text):
    return [s.strip() for s in CUT.split(text) if s and s.strip()]


def changed(old, new):
    """(消えた文, 増えた文)。 同じ文が何度も在れば、 数の差の分だけ。 順は元の文書の順。"""
    a, b = Counter(old), Counter(new)
    gone, come = a - b, b - a

    def pick(seq, left):
        out = []
        for s in seq:
            if left[s] > 0:
                left[s] -= 1
                out.append(s)
        return out
    return pick(old, gone), pick(new, come)


def git_text(repo, ref, path):
    r = subprocess.run(["git", "-C", repo, "show", "--textconv", f"{ref}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def file_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def report(old, new, names, limit):
    """出力の行と終了値。"""
    out = []
    for text, name in ((old, names[0]), (new, names[1])):
        if text is None:
            out.append(f"⚠️ 読めない版: {name} (空の版として比べる)")
    if old is None and new is None:
        return out + ["両方の版が読めない (path は repo の根からの形か)"], 2
    gone, come = changed(sentences(old or ""), sentences(new or ""))

    def show(mark, s):
        more = len(s) - limit if limit else 0
        return f"  {mark} " + (s if more <= 0 else f"{s[:limit]} …(あと {more} 字)")
    out.append(f"消えた文 {len(gone)} / 増えた文 {len(come)}  ({names[0]} → {names[1]})")
    out += [show("-", s) for s in gone] + [show("+", s) for s in come]
    if not gone and not come:
        out.append("変わった文は無い (順の入れ替え・段の移しだけなら、 行の差分で見る)")
    return out, 0


def selftest():
    # 数千字の 1 行に 1 文を足した形
    base = "前の文である。" * 3 + "数は 1.5 倍になる。It holds at 0.3 % (see Eq. 2). Next one."
    more = base.replace("数は 1.5 倍", "数は 1.6 倍") + " 足した文。"
    gone, come = changed(sentences(base), sentences(more))
    assert gone == ["数は 1.5 倍になる。"], gone                      # 小数点では切らない
    assert come == ["数は 1.6 倍になる。", "足した文。"], come
    # 同じ文の数の差・順だけの違い
    assert changed(["a。", "a。", "b。"], ["b。", "a。"]) == (["a。"], [])
    assert changed(["a。", "b。"], ["b。", "a。"]) == ([], [])
    # 字数で切るときは残りの字数を書く / 0 は全部
    out, rc = report("", "あ" * 30 + "。", ("前", "後"), 10)
    assert rc == 0 and out[-1].endswith("…(あと 21 字)"), out
    assert report("", "あ" * 30 + "。", ("前", "後"), 0)[0][-1].endswith("あ。")
    # 読めない版を黙って「全部増えた」 にしない
    out, rc = report(None, "x。", ("前", "後"), 0)
    assert rc == 0 and out[0].startswith("⚠️ 読めない版: 前"), out
    assert report(None, None, ("前", "後"), 0)[1] == 2
    # git の版
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(k, None)

        def git(*a):
            subprocess.run(["git", "-C", d, *a], check=True, env=env, capture_output=True)
        git("init", "-q")
        for text in ("一つ目。二つ目。", "一つ目。三つ目。"):
            with open(os.path.join(d, "r.md"), "w", encoding="utf-8") as f:
                f.write(text)
            git("add", "r.md")
            git("commit", "-q", "-m", "x")
        assert changed(sentences(git_text(d, "HEAD~1", "r.md")), sentences(git_text(d, "HEAD", "r.md"))) == (["二つ目。"], ["三つ目。"])
        assert git_text(d, "HEAD", "no.md") is None
    print("sentence-diff selftest: OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("args", nargs="*", metavar="<repo> <commit|ref..ref> <path>")
    ap.add_argument("--files", nargs=2, metavar=("OLD", "NEW"))
    ap.add_argument("--max", type=int, default=1200)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.files:
        out, rc = report(file_text(a.files[0]), file_text(a.files[1]), a.files, a.max)
    elif len(a.args) == 3:
        repo, ref, path = a.args
        old, new = ref.split("..", 1) if ".." in ref else (ref + "~1", ref)
        out, rc = report(git_text(repo, old, path), git_text(repo, new or "HEAD", path), (old, new or "HEAD"), a.max)
    else:
        ap.error("<repo> <commit> <path> か --files <前> <後> を渡す")
    print("\n".join(out))
    return rc


if __name__ == "__main__":
    sys.exit(main())
