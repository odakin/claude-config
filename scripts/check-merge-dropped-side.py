#!/usr/bin/env python3
"""2 親の merge commit のうち、 片方の親だけが変えた file を、 その親の版で持っていないものを並べる (= 上流の変更を黙って巻き戻した merge を見つける)。 読むだけ。

なぜ要るか: 並列の session が 1 つの clone を共有していると、 途中で死んだ `git merge` が `.git/MERGE_HEAD` だけを残すことがある。
index は merge の前のままなので、 次に誰かが打った素の `git commit` は、 上流の変更を 1 つも持たないのに、 上流を親に持つ merge commit になる。
behind は 0 になり、 作業 tree も汚れず、 push も通る = どの検査にも出ずに、 上流の変更が消える。
直し方と、 残った印の扱い = conventions/multi-session-coordination.md#leftover-merge-head。

見方: 2 つの親の merge base から、 片方の親だけが変えた file は、 merge の後もその親の版 (中身と mode。 消したなら無いこと) のはず。
違えば 1 行出す。 衝突を手で解いた merge や、 わざと片方を捨てた merge も出る = 出た行は `git show <merge>` で読んで決める。
両方の親が変えた file は、 正しい答えが機械で決まらないので見ない (件数だけ出す)。
親が 3 つ以上の merge と、 merge base が 1 つに決まらない merge も見ない (件数だけ出す)。

使い方:

    python3 check-merge-dropped-side.py                          # 今の repo の、 直近 2 日の merge
    python3 check-merge-dropped-side.py --repo <dir> --since 2026-01-31T12:00
    python3 check-merge-dropped-side.py --selftest

終了値: 0 = 出た行は無い / 1 = 在った / 2 = 読めなかった。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def git(repo: str, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE")}
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, env=env)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout.decode(errors="surrogateescape")


def changed(repo: str, a: str, b: str) -> dict:
    """path -> (mode, blob) on the side of b; ("000000", 000…) when b does not have it"""
    f = git(repo, "diff-tree", "-r", "-z", "--no-renames", "--no-abbrev", a, b).split("\0")
    return {f[i + 1]: (f[i].split()[1], f[i].split()[3]) for i in range(0, len(f) - 1, 2)}


def check(repo: str, since: str) -> tuple:
    rows, n, both, skipped = [], 0, 0, 0
    for line in git(repo, "log", "--merges", f"--since={since}", "--format=%H %P").splitlines():
        m, *parents = line.split()
        if len(parents) != 2:
            skipped += 1
            continue
        bases = git(repo, "merge-base", "--all", *parents).split()
        if len(bases) != 1:
            skipped += 1
            continue
        n += 1
        side = [changed(repo, bases[0], p) for p in parents]
        both += len(side[0].keys() & side[1].keys())
        for i in (0, 1):
            only = side[i].keys() - side[1 - i].keys()
            differs = changed(repo, parents[i], m).keys() if only else ()
            rows += [(m, i + 1, parents[i], p) for p in sorted(only & set(differs))]
    return rows, n, both, skipped


def selftest() -> int:
    ident = ["-c", "user.name=a", "-c", "user.email=a@example.invalid", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
    ok = True
    with tempfile.TemporaryDirectory() as t:
        def g(d: str, *a: str) -> str:
            return git(str(Path(t) / d), *ident, *a)

        def build(name: str) -> Path:
            up, d = Path(t) / f"up-{name}", Path(t) / name
            up.mkdir()
            g(up.name, "init", "-q", "-b", "main")
            for f in ("共有.txt", "gone.txt", "mine.txt"):
                (up / f).write_text("old\n", encoding="utf-8")
            g(up.name, "add", ".")
            g(up.name, "commit", "-qm", "base")
            git(t, "clone", "-q", str(up), str(d))
            (up / "共有.txt").write_text("new\n", encoding="utf-8")
            (up / "gone.txt").unlink()
            g(up.name, "commit", "-qam", "upstream")
            (d / "mine.txt").write_text("mine\n", encoding="utf-8")
            g(name, "commit", "-qam", "local")
            g(name, "fetch", "-q")
            return d

        build("good")
        g("good", "merge", "-q", "--no-edit", "origin/main")
        d = build("bad")
        (d / ".git" / "MERGE_HEAD").write_text(g("bad", "rev-parse", "origin/main"))
        (d / "other.txt").write_text("staged by someone else\n")
        g("bad", "add", "other.txt")
        g("bad", "commit", "-qm", "an ordinary commit")
        for name, want in (("good", []), ("bad", ["gone.txt", "共有.txt"])):
            # 日付だけを渡すと git は今の時刻を足す: 1970-01-01 は、 UTC より進んだ時間帯の朝に負の時刻になり、 どの commit も数えない (実測)
            rows, n, _, _ = check(str(Path(t) / name), "1970-01-02T00:00:00Z")
            behind = g(name, "rev-list", "--count", "HEAD..origin/main").strip()
            got = sorted(r[3] for r in rows)
            good = got == want and n == 1 and behind == "0" and all(r[1] == 2 for r in rows)
            ok &= good
            print("ok " if good else "NG ", name, "merges", n, "behind", behind, "found", got)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--since", default="2 days ago", help="git log --since に渡す時刻 (既定 = 2 日前)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    try:
        rows, n, both, skipped = check(a.repo, a.since)
    except RuntimeError as e:
        print(f"読めなかった: {e}", file=sys.stderr)
        return 2
    for m, i, p, f in rows:
        print(f"{m[:9]}  親 {i} ({p[:9]}) だけが変えた file が、 その版でない: {f}")
    print(f"見た merge {n} 本 (見なかった {skipped} 本 = 親が 3 つ以上か merge base が 1 つでない)、 片方だけの変更が落ちた file {len(rows)} 個、 両方が変えたので見ていない file {both} 個")
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
