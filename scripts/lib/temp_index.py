#!/usr/bin/env python3
"""temp_index.py — 一時 index (GIT_INDEX_FILE) を、 実 index の写しから作る部品 (file の大きさ・時刻の控えを引き継ぐ = 後の git が全 file を読み直さない)。 --selftest 内蔵。

なぜ: `git read-tree <tree>` だけで作った index には、 file の大きさ・時刻の控え (stat) が無い。 その index で走る `git commit` と
hook の `git diff`・`git status` は、 変わったかを決めるために追跡 file を全部読み、 filter の掛かる path では file ごとに filter の
process を起こす。 git-crypt の repo (約 3,500 file) の実測: `git diff --quiet` が 161 秒 → 写しから作れば 0.1 秒。 1 回の commit に
何分もかかり、 その間に別の session の commit で HEAD が動いてやり直しになる。 error は出ない (遅いだけ) ので気づきにくい。

形: 実 index を写す → `git read-tree --reset -i <tree>`。 中身 (path・mode・blob) は `read-tree <tree>` と同じになり、 blob が実 index と
同じ path は控えが残る。
- **`-m` でなく `--reset -i`**: 相手が stage した後に作業 tree をまた変えた file が在ると、 `-m` は「not uptodate. Cannot merge」 で
  止まる。 merge の途中 (unmerged) の index でも止まる。 `--reset` は止まらず、 `-i` は作業 tree を見ない (どちらも作業 tree に書かない)。
- **index の更新時刻も写す**: git は、 更新時刻が index 以降の file を「index を書いたのと同じ時に変わったかもしれない」 と見て
  中身まで比べる。 写しの時刻を今にするとこの判定が外れ、 同じ大きさの書き換えを見落とす。

使う所 = 一時 index で `git commit` か hook を走らせる道具。 `update-index --cacheinfo` と `write-tree` だけに使う index は作業 tree と
比べないので、 `read-tree <tree>` のままでよい。 作業 tree の全部を写し取る道具 (`add -A` = 控えを取るもの) には使わない: 実 index の
assume-unchanged / skip-worktree の印も引き継ぐので、 印の付いた file の変更が写しから漏れる。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

READ_TREE = ("read-tree", "--reset", "-i")


def _copy(src: Path, dest: Path) -> None:
    """中身と更新時刻を、 1 回開いた同じ file から取る (git は index を rename で差し替えるので、 開き直すと別の版の時刻が付きうる)。"""
    with open(src, "rb") as f:
        st = os.fstat(f.fileno())
        data = f.read()
    dest.write_bytes(data)
    os.utime(dest, ns=(st.st_atime_ns, st.st_mtime_ns))


def seed(repo, dest, tree: str, git) -> bool:
    """dest に tree の index を、 repo の実 index の写しから作る。 git(*args) = GIT_INDEX_FILE を dest にして repo で git を打ち、
    通ったかを返す関数 (呼び手の env と時間切れで打つ)。 作れなければ (実 index が無い・読めない) dest を消して False =
    呼び手は `read-tree <tree>` で作る (遅いが中身は同じ)。 実 index・作業 tree には書かない。"""
    dest = Path(dest)
    try:
        p = subprocess.run(["git", "-C", str(repo), "rev-parse", "--git-path", "index"], capture_output=True)
        if p.returncode != 0:
            return False
        _copy(Path(repo) / os.fsdecode(p.stdout.rstrip(b"\r\n")), dest)     # 絶対 path が返れば / の右側だけが残る
        if git(*READ_TREE, tree):
            return True
    except OSError:
        pass
    dest.unlink(missing_ok=True)
    return False


# ---------------- selftest ----------------

def selftest() -> int:
    import shutil
    import tempfile
    fails = 0

    def check(label: str, cond: bool, extra: str = "") -> None:
        nonlocal fails
        fails += not cond
        print(f"{'PASS' if cond else 'FAIL'} {label}{(': ' + extra) if extra and not cond else ''}")

    root = Path(tempfile.mkdtemp(prefix="temp-index-selftest-"))
    base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    base.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(base)
    old = 1_600_000_000

    def g(top, *args, index=None):
        env = dict(os.environ, GIT_INDEX_FILE=str(index)) if index else None
        return subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True, env=env)

    def new_repo(name: str) -> tuple:
        """filter の掛かる file 6 個の repo。 file の時刻は index より前に揃える (直後に作った file は控えが在っても中身を比べる)。"""
        top, log = root / name, root / f"{name}.log"
        g(root, "init", "-q", "-b", "main", str(top))
        g(top, "config", "filter.count.clean", f"echo %f >> '{log.as_posix()}'; cat")
        g(top, "config", "core.autocrlf", "false")
        (top / ".gitattributes").write_text("*.txt filter=count\n")
        for n in "abcdef":
            (top / f"{n}.txt").write_text(f"{n}\n")
        for f in [top / ".gitattributes", *top.glob("*.txt")]:
            os.utime(f, (old, old))
        g(top, "add", ".")
        g(top, "commit", "-q", "-m", "P")
        log.write_text("")
        return top, log

    def build(top, name="idx") -> tuple:
        """(seed の戻り値, 一時 index, 中身が read-tree だけの index と同じか)。"""
        dest, plain = root / f"{top.name}.{name}", root / f"{top.name}.{name}.plain"
        ok = seed(top, dest, "HEAD", lambda *a: g(top, *a, index=dest).returncode == 0)
        g(top, "read-tree", "HEAD", index=plain)
        same = dest.exists() and g(top, "ls-files", "-s", index=dest).stdout == g(top, "ls-files", "-s", index=plain).stdout
        return ok, dest, same

    try:
        top, log = new_repo("r1")
        ok, dest, same = build(top)
        rc = g(top, "diff", "--quiet", index=dest).returncode
        check("控えを引き継ぐ = 変わっていない file に filter を掛けない", ok and same and rc == 0 and log.read_text() == "",
              f"ok={ok} same={same} rc={rc} filter={log.read_text().split()}")
        g(top, "diff", "--quiet", index=root / "r1.idx.plain")
        check("対照: read-tree だけの index では全 file に filter が掛かる", len(set(log.read_text().split())) == 6, log.read_text())

        # 相手の stage (変えた・足した・消した・add -N) が居て、 stage の後に作業 tree もまた変わっている
        top, log = new_repo("r2")
        (top / "a.txt").write_text("a staged\n")
        (top / "n.txt").write_text("new\n")
        g(top, "add", "a.txt", "n.txt")
        (top / "a.txt").write_text("a staged, then changed\n")
        (top / "i.txt").write_text("intent\n")
        g(top, "add", "-N", "i.txt")
        g(top, "rm", "-q", "--cached", "b.txt")
        real, work = (top / ".git" / "index").read_bytes(), (top / "a.txt").read_text()
        log.write_text("")
        ok, dest, same = build(top)
        names = set(g(top, "diff", "--name-only", index=dest).stdout.split())
        check("相手の stage が居ても作れ、 中身は tree のとおり (相手の stage は入らない)", ok and same and names == {"a.txt"},
              f"ok={ok} same={same} names={names}")
        check("相手の stage が居ても、 触られていない file に filter を掛けない",
              not set(log.read_text().split()) & {"c.txt", "d.txt", "e.txt", "f.txt"}, log.read_text())
        check("実 index と作業 tree は変わらない", (top / ".git" / "index").read_bytes() == real and (top / "a.txt").read_text() == work)

        # merge の途中 (unmerged の entry)
        top, log = new_repo("r3")
        g(top, "checkout", "-q", "-b", "side")
        (top / "a.txt").write_text("side\n")
        g(top, "commit", "-q", "-a", "-m", "side")
        g(top, "checkout", "-q", "main")
        (top / "a.txt").write_text("main line\n")
        g(top, "commit", "-q", "-a", "-m", "main")
        g(top, "merge", "side")
        unmerged = g(top, "ls-files", "-u").stdout
        ok, dest, same = build(top)
        check("merge の途中の index からでも作れる", bool(unmerged) and ok and same, f"unmerged={unmerged!r} ok={ok} same={same}")

        # index と同じ時刻・同じ大きさの書き換え (ctime を見ない設定にして 「同じ時に変わった」 を決定的に作る)
        top, log = new_repo("r4")
        g(top, "config", "core.trustctime", "false")
        os.utime(top / ".git" / "index", (old, old))
        with open(top / "a.txt", "r+") as f:
            f.write("z")
        os.utime(top / "a.txt", (old, old))
        ok, dest, same = build(top)
        names = g(top, "diff", "--name-only", index=dest).stdout.split()
        check("index と同じ時刻に同じ大きさで書き換えた file を見落とさない", ok and same and names == ["a.txt"],
              f"ok={ok} same={same} names={names}")

        # linked worktree は自分の index を持つ
        top, log = new_repo("r5")
        wt = root / "r5-wt"
        g(top, "worktree", "add", "-q", "-b", "wt", str(wt))
        for f in wt.glob("*.txt"):
            os.utime(f, (old, old))
        g(wt, "update-index", "-q", "--refresh")
        log.write_text("")
        ok, dest, same = build(wt)
        g(wt, "diff", "--quiet", index=dest)
        check("linked worktree ではその worktree の index を写す", ok and same and log.read_text() == "",
              f"ok={ok} same={same} filter={log.read_text().split()}")

        # 写せない時は False で、 dest を残さない (呼び手が read-tree で作る)
        top, log = new_repo("r6")
        (top / ".git" / "index").unlink()
        gone = build(top, "gone")
        (top / ".git" / "index").write_bytes(b"broken")
        broken = build(top, "broken")
        check("実 index が無い・壊れているなら False で、 dest を残さない",
              not gone[0] and not gone[1].exists() and not broken[0] and not broken[1].exists(), f"{gone} {broken}")
    finally:
        os.environ.clear()
        os.environ.update(saved)
        shutil.rmtree(root, ignore_errors=True)
    print("ALL PASS" if not fails else f"{fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv[1:]:
        raise SystemExit(selftest())
    print(__doc__.strip().splitlines()[0])
