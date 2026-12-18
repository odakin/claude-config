#!/usr/bin/env python3
"""candidates-remerge.py — 平らな名の全文の候補の束を、 元の版が動いた後の今の版へ 3-way で載せ直し、 新しい dir に置く

なぜ:
  全文の候補 (`<repo>__<dir>__<file>`、 掲示板の提出と守られた file の当ての `--candidate`) は、 作った時の版を土台に持つ。
  提出から当てるまでに同じ file へ別の commit が入ると、 候補をそのまま当てればその commit を黙って消す
  (手順の正本 = conventions/multi-session-coordination.md#full-text-candidate-remerge)。 載せ直しは file ごとに
  `git merge-file -p <候補> <元の版> <今の版>` を打ち、 自分の変更分が前後で同じかを数え、 SHA-256 を出し直す手間で、
  1 つの依頼の間に何度も要る (実測: 承認を待つ間に元の版が 3 回動いた)。 この道具はそれを束で 1 回にする。

使い方:
  python3 candidates-remerge.py --candidates <候補の dir> --base <repo>=<候補を作った commit> [--base …] --out <新しい dir>
                                [--onto <ref>] [--root <作業ルート>]
  --onto の既定 = origin/main (各 repo で `git fetch` を先に打つ)。 --root の既定 = ~/Claude。
  --out は無いか空の dir (掲示板の提出は、 その提出の file だけを持つ新しい dir に置く = CONTRACT.md#edit-approval)。
  python3 candidates-remerge.py --selftest

出力: 1 file 1 行。 「同じ元」 = 元の版から今の版まで動いていない (そのまま写す) / 「載せ直し」 = 3-way で載り、 自分の
  変更分 (足した行・消した行の並び) が前後で同じ / 「新しい」 = 元の版にも今の版にも無い file / 「衝突」・「変更分が変わった」・
  「今の版に後から在る」 = 書かない。 どの行にも候補の SHA-256 の頭 (前 → 後) が付く = 承認を取り直す値。
終了値: 0 = 全部置いた / 1 = 書かなかった file がある (その file だけ手で直す) / 2 = 使い方の誤り。
名の読み方: `<repo>__` の後の `__` を `/` に読む。 末尾の `.txt` は、 その名の file が元の版に無く `.txt` を外した file が在るときだけ外す。
名の中に `__` を持つ file (`__init__.py`) は、 今の版の tree の path と照らして決める。
OS: macOS / Linux / Windows (Git Bash) で同じ (標準 library と git だけ)。
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def git(repo: Path, *args: str) -> tuple[int, bytes]:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return p.returncode, p.stdout


def blob(repo: Path, rev: str, rel: str) -> bytes | None:
    rc, out = git(repo, "cat-file", "--filters", f"{rev}:{rel}")
    return out if rc == 0 else None


def head(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def target(repo: Path, rest: str, revs: list[str]) -> str:
    """平らな名の残り (repo の後) が指す repo の中の path。"""
    plain = rest.replace("__", "/")
    tails = [rest] + ([rest[:-4]] if rest.endswith(".txt") else [])
    for t in tails:
        p = t.replace("__", "/")
        if any(blob(repo, r, p) is not None for r in revs):
            return p
    for r in revs:
        rc, out = git(repo, "ls-tree", "-r", "-z", "--name-only", r)
        for p in out.decode("utf-8", "replace").split("\0") if rc == 0 else []:
            if p and p.replace("/", "__") in tails:
                return p
    return plain


def delta(a: bytes, b: bytes) -> list[str]:
    """a → b で足した行・消した行の並び (行の場所は見ない = 土台が動いても同じ変更なら同じ並び)。"""
    return [x for x in difflib.unified_diff(a.decode("utf-8", "replace").splitlines(), b.decode("utf-8", "replace").splitlines(),
                                            lineterm="", n=0)
            if x[:1] in "+-" and not x.startswith(("+++", "---"))]


def remerge(cand: Path, repo: Path, rel: str, base: str, onto: str) -> tuple[str, bytes | None]:
    """(判定, 書く中身 = None なら書かない)。"""
    mine = cand.read_bytes()
    old, new = blob(repo, base, rel), blob(repo, onto, rel)
    if old is None and new is None:
        return "新しい", mine
    if old is None:
        return "今の版に後から在る (元の版に無い file が今の版に在る = 手で合わせる)", None
    if new is None:
        return "今の版に無い (元の版の後に消えた・名が変わった = 手で合わせる)", None
    if old == new:
        return "同じ元", mine
    with tempfile.TemporaryDirectory() as td:
        f = {k: Path(td) / k for k in ("mine", "old", "new")}
        f["mine"].write_bytes(mine)
        f["old"].write_bytes(old)
        f["new"].write_bytes(new)
        p = subprocess.run(["git", "merge-file", "-p", str(f["mine"]), str(f["old"]), str(f["new"])], capture_output=True)
    if p.returncode != 0:
        return f"衝突 ({p.returncode} か所)", None
    if delta(old, mine) != delta(new, p.stdout):
        return "変更分が変わった (載せた後の差分が前と違う = 手で見る)", None
    return "載せ直し", p.stdout


def run(cands: Path, bases: dict[str, str], out: Path, onto: str, root: Path) -> int:
    if out.exists() and any(out.iterdir()):
        print(f"--out は空の新しい dir にする: {out}", file=sys.stderr)
        return 2
    files = sorted(p for p in cands.iterdir() if p.is_file() and "__" in p.name)
    if not files:
        print(f"平らな名の候補が無い: {cands}", file=sys.stderr)
        return 2
    missing = sorted({p.name.split("__", 1)[0] for p in files} - set(bases))
    if missing:
        print(f"--base の無い repo: {', '.join(missing)} (`--base <repo>=<候補を作った commit>`)", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    bad = 0
    for c in files:
        name, rest = c.name.split("__", 1)
        repo = root / name
        if not (repo / ".git").exists():
            print(f"{c.name}: repo が無い ({repo})", file=sys.stderr)
            return 2
        rel = target(repo, rest, [bases[name], onto])
        verdict, data = remerge(c, repo, rel, bases[name], onto)
        before = head(c.read_bytes())
        if data is None:
            bad += 1
            print(f"✗ {verdict}  {c.name}  {before}")
            continue
        dst = out / c.name
        dst.write_bytes(data)
        shutil.copymode(c, dst)
        after = head(data)
        print(f"{'✓' if after == before else '↻'} {verdict}  {c.name}  {before}" + ("" if after == before else f" → {after}"))
    print(f"置いた: {len(files) - bad} / {len(files)} file (--out = {out})" + (f"、 書かなかった {bad} file" if bad else ""))
    return 1 if bad else 0


def selftest() -> int:
    ok = True

    def check(cond: bool, msg: str) -> None:
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + msg)
        ok = ok and cond

    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid")

    def g(repo: Path, *a: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *a], check=True, env=env, capture_output=True, text=True).stdout.strip()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        repo = root / "work"
        (repo / "board").mkdir(parents=True)
        lines = [f"line {i}\n" for i in range(1, 21)]
        (repo / "board" / "a.py").write_text("".join(lines), encoding="utf-8")
        (repo / "board" / "b.md").write_text("one\ntwo\n", encoding="utf-8")
        (repo / "board" / "c.py").write_text("x = 1\n", encoding="utf-8")
        (repo / "board" / "d.md").write_text("keep\n", encoding="utf-8")
        g(repo, "init", "-q")
        g(repo, "add", "-A")
        g(repo, "commit", "-qm", "base", "--no-verify")
        base = g(repo, "rev-parse", "HEAD")
        cands = root / "cand"
        cands.mkdir()
        mine = lines[:]
        mine[1] = "line 2 mine\n"
        (cands / "work__board__a.py").write_text("".join(mine), encoding="utf-8")
        (cands / "work__board__a.py").chmod(0o755)
        (cands / "work__board__b.md").write_text("one\nTWO\n", encoding="utf-8")
        (cands / "work__board__c.py").write_text("x = 2\n", encoding="utf-8")
        (cands / "work__board__new.py").write_text("new\n", encoding="utf-8")
        (cands / "work__board__d.md.txt").write_text("keep\nmore\n", encoding="utf-8")
        (cands / "notes.txt").write_text("not a candidate\n", encoding="utf-8")
        theirs = lines[:]
        theirs[15] = "line 16 theirs\n"
        (repo / "board" / "a.py").write_text("".join(theirs), encoding="utf-8")
        (repo / "board" / "c.py").write_text("x = 3\n", encoding="utf-8")
        g(repo, "commit", "-qam", "theirs", "--no-verify")
        out = root / "out"
        rc = run(cands, {"work": base}, out, "HEAD", root)
        a = (out / "work__board__a.py").read_text(encoding="utf-8") if (out / "work__board__a.py").exists() else ""
        check("line 2 mine" in a and "line 16 theirs" in a, "載せ直し = 自分の変更と後から入った変更の両方が残る")
        check(os.access(out / "work__board__a.py", os.X_OK), "実行の bit を引き継ぐ")
        check((out / "work__board__b.md").read_text(encoding="utf-8") == "one\nTWO\n", "元が動いていない file はそのまま写す")
        check(not (out / "work__board__c.py").exists(), "衝突した file は書かない")
        check((out / "work__board__new.py").exists(), "どちらの版にも無い file は新しい file として写す")
        check((out / "work__board__d.md.txt").read_text(encoding="utf-8") == "keep\nmore\n", "末尾の .txt は、 外した名の file が在れば外して読む")
        check(not (out / "notes.txt").exists(), "平らな名でない file は読まない")
        check(rc == 1, f"書かなかった file があれば終了値 1 ({rc})")
        check(run(cands, {"work": base}, out, "HEAD", root) == 2, "空でない --out には書かない")
        check(run(cands, {}, root / "out2", "HEAD", root) == 2, "--base の無い repo は使い方の誤り")
        v, _ = remerge(cands / "work__board__a.py", repo, "board/a.py", base, "HEAD")
        check(v == "載せ直し", f"判定の語 {v}")
        # 載せた後の変更分が変わる形 (自分が消した行を、 後の commit が書き換えていた)
        mine2 = lines[:]
        del mine2[15]
        (cands / "work__board__a.py").write_text("".join(mine2), encoding="utf-8")
        v, data = remerge(cands / "work__board__a.py", repo, "board/a.py", base, "HEAD")
        check(data is None, f"同じ行を両方が変えた形は書かない ({v})")
        check(delta(b"a\nb\n", b"a\nc\n") == delta(b"z\na\nb\n", b"z\na\nc\n"), "変更分の比べは行の場所を見ない")
    print("selftest:", "OK" if ok else "FAIL")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--candidates", required=True, type=Path)
    ap.add_argument("--base", action="append", default=[], help="<repo>=<候補を作った commit> (repo ごと)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--onto", default="origin/main")
    ap.add_argument("--root", type=Path, default=Path(os.path.expanduser("~/Claude")))
    a = ap.parse_args(argv)
    bases = {}
    for b in a.base:
        k, sep, v = b.partition("=")
        if not sep or not k or not v:
            print(f"--base は <repo>=<commit>: {b}", file=sys.stderr)
            return 2
        bases[k] = v
    return run(a.candidates.resolve(), bases, a.out.resolve(), a.onto, a.root.resolve())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
