#!/usr/bin/env python3
"""find-unsaved-files.py — 一時 dir (scratchpad・共有の notes フォルダ) の file のうち、 中身がどの repo にも無いものを数えて並べる。 --selftest 内蔵。

なぜ要るか: 締め・別の機械への引っ越しの前に「この機械にしか無いもの」 を残すには、 一時 dir の file を 1 つずつ
「もう repo に在るか」 と照らす。 名前で照らすと、 写した先で名前を変えた file を「無い」 と数え、 書き直した file を「在る」 と
数える (実測)。 この道具は中身 (git の blob の hash) で照らす。 会話の中で書いた script だけを見る
`session-scripts-report.py` と違い、 別の session が置いた file・PDF・文案も数える。

判定 (file ごと):
  push済み   同じ中身が、 どれかの repo の remote の branch の履歴 (今の版でも昔の版でも) か、 push 済みの path の作業木に在る
  手元だけ   同じ中身が在るのは、 push していない commit か、 commit していない変更だけ
  無い       どの repo にも無い。 同じ名の file が在れば「中身は違う」 と添える (書き直した版か、 古い版)

使い方:
  python3 scripts/find-unsaved-files.py <dir> [<dir> …] [--repo <repo>]… [--root ~/Claude] [--all] [--json] [--strict]
  python3 scripts/find-unsaved-files.py --selftest
  --repo を付けなければ --root の直下の repo を全部見る (既定の root = この repo の親)。 --all は「push済み」 の行も出す。
  組版の副産物 (.aux .log .nav .snm .toc .out .synctex.gz など) は数だけ出す = .out は script の出力のこともあるので、
  同じ名の .tex が隣にあるときだけ副産物に数える。 .git と __pycache__ の中・symlink・空の file は見ない。

exit: 0 = 照らし終えた (無い file が在っても 0) / 3 = --strict で「無い」 か「手元だけ」 が在る / 2 = 引数の誤り

⚠️ 限界:
- git-crypt の path は、 履歴の blob が暗号文なので中身で引けない。 unlock した作業木の今の版とだけ照らす = 昔の版と同じ中身は
  「無い」 と出る。
- 「無い」 は「残すべき」 ではない。 残すかは 1 件ずつ決める (closing-sweep.md#evidence-scripts)。
- 今の機械に clone してある repo だけを見る。 remote の状態は最後に fetch した時のもの。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

BYPRODUCT = {".aux", ".log", ".nav", ".snm", ".toc", ".fls", ".fdb_latexmk", ".vrb", ".lof", ".lot", ".bcf", ".blg", ".pyc"}
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}


def blob_hash(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def git(repo, *args, inp=None) -> bytes:
    r = subprocess.run(["git", "-C", str(repo), *args], input=inp, capture_output=True)
    return r.stdout if r.returncode == 0 else b""


def is_byproduct(p: Path) -> bool:
    if p.name.endswith(".synctex.gz") or p.suffix in BYPRODUCT:
        return True
    return p.suffix == ".out" and p.with_suffix(".tex").exists()


def collect(dirs):
    """[(dir, path, hash, size)] と、 副産物の数。"""
    files, by = [], 0
    for d in dirs:
        for top, ds, fs in os.walk(d):
            ds[:] = sorted(x for x in ds if x not in SKIP_DIRS)
            for f in sorted(fs):
                p = Path(top) / f
                if p.is_symlink() or not p.is_file():
                    continue
                if is_byproduct(p):
                    by += 1
                    continue
                data = p.read_bytes()
                if data:
                    files.append((d, p, blob_hash(data), len(data)))
    return files, by


def history_paths(repo, wanted, *revs):
    """revs から届く履歴に在る wanted の blob → 1 つの path。"""
    found = {}
    for line in git(repo, "rev-list", "--objects", *revs).split(b"\n"):
        h, _, path = line.partition(b" ")
        h = h.decode("ascii", "replace")
        if path and h in wanted:
            found.setdefault(h, path.decode("utf-8", "replace"))
    return found


def scan_repo(repo: Path, wanted: dict, names: set):
    """(push 済み {hash: path}, 手元だけ {hash: path}, 同じ名 {名: [path]})。 wanted = {hash: size}。"""
    pushed, local, same = {}, {}, {}
    # 履歴を全部たどるのは、 object が在る repo だけ
    ask = "\n".join(wanted).encode()
    have = {ln.split()[0].decode() for ln in git(repo, "cat-file", "--batch-check", inp=ask).split(b"\n")
            if ln and not ln.endswith(b"missing")}
    if have:
        pushed.update(history_paths(repo, have, "--remotes"))
        rest = have - set(pushed)
        if rest:
            local.update(history_paths(repo, rest, "--all"))
    # 作業木 (git-crypt の path は、 ここでだけ平文と照らせる)
    dirty = {x[3:] for x in git(repo, "-c", "core.quotepath=off", "status", "--porcelain", "-z", "-uall").decode("utf-8", "replace").split("\0") if len(x) > 3}
    head_pushed = not git(repo, "rev-list", "-n1", "HEAD", "--not", "--remotes").strip() and bool(git(repo, "remote").strip())
    sizes = set(wanted.values())
    tracked = [x for x in git(repo, "ls-files", "-z").decode("utf-8", "replace").split("\0") if x]
    for rel in tracked + sorted(dirty - set(tracked)):
        name = os.path.basename(rel)
        if name in names:
            same.setdefault(name, []).append(rel)
        p = repo / rel
        try:
            if p.is_symlink() or p.stat().st_size not in sizes:
                continue
            h = blob_hash(p.read_bytes())
        except OSError:
            continue
        if h in wanted and h not in pushed:
            if rel not in dirty and head_pushed:
                pushed[h] = rel
                local.pop(h, None)
            else:
                local.setdefault(h, rel + (" (未 commit)" if rel in dirty else ""))
    return pushed, local, same


def run(dirs, repos):
    files, by = collect(dirs)
    wanted = {h: n for _, _, h, n in files}
    names = {p.name for _, p, _, _ in files}
    where, same = {}, {}
    for repo in repos:
        pushed, local, s = scan_repo(repo, wanted, names) if wanted else ({}, {}, {})
        for h, rel in pushed.items():
            if where.get(h, ("", ""))[0] != "push済み":
                where[h] = ("push済み", f"{repo.name}:{rel}")
        for h, rel in local.items():
            where.setdefault(h, ("手元だけ", f"{repo.name}:{rel}"))
        for n, rels in s.items():
            same.setdefault(n, []).extend(f"{repo.name}:{r}" for r in rels)
    rows = []
    for d, p, h, n in files:
        state, at = where.get(h, ("無い", ""))
        near = same.get(p.name, []) if state == "無い" else []
        rows.append({"dir": str(d), "file": str(p.relative_to(d)), "size": n, "state": state, "at": at, "same_name": near[:3]})
    return rows, by


def report(rows, by, repos, show_all):
    for d in dict.fromkeys(r["dir"] for r in rows):
        mine = [r for r in rows if r["dir"] == d]
        c = Counter(r["state"] for r in mine)
        print(f"## {d}\n   file {len(mine)}: push済み {c['push済み']} / 手元だけ {c['手元だけ']} / 無い {c['無い']}")
        ext = Counter(os.path.splitext(r["file"])[1] or "(拡張子なし)" for r in mine if r["state"] == "無い")
        if ext:
            print("   無いものの種類: " + "、 ".join(f"{k} {v}" for k, v in ext.most_common()))
        for r in mine:
            if r["state"] == "push済み" and not show_all:
                continue
            tail = f"  ← {r['at']}" if r["at"] else (f"  (同じ名で中身の違う file: {', '.join(r['same_name'])})" if r["same_name"] else "")
            print(f"   {r['state']}  {r['size']:>9}  {r['file']}{tail}")
    print(f"見た repo {len(repos)} 個、 組版などの副産物 {by} 個は数えていない。 「無い」 は「残すべき」 ではない = 1 件ずつ決める")


def selftest() -> int:
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        print(("PASS " if cond else "FAIL ") + name)

    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    for k in ("NAME", "EMAIL"):
        env[f"GIT_AUTHOR_{k}"] = env[f"GIT_COMMITTER_{k}"] = "t@example.invalid"

    def g(repo, *a):
        subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, env=env)

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        subprocess.run(["git", "init", "-q", "--bare", str(t / "remote.git")], check=True, env=env)
        repo = t / "root" / "proj"
        repo.mkdir(parents=True)
        g(repo, "init", "-q", "-b", "main")
        g(repo, "remote", "add", "origin", str(t / "remote.git"))
        (repo / "renamed.py").write_text("print(1)\n")
        (repo / "note.md").write_text("old version\n")
        g(repo, "add", "."), g(repo, "commit", "-qm", "a")
        (repo / "note.md").write_text("new version\n")
        g(repo, "commit", "-qam", "b"), g(repo, "push", "-q", "origin", "main")
        (repo / "ahead.txt").write_text("only committed here\n")
        g(repo, "add", "."), g(repo, "commit", "-qm", "c")
        (repo / "draft.txt").write_text("not committed\n")
        s = t / "scratch dir"
        (s / "sub").mkdir(parents=True)
        for name, text in {"check.py": "print(1)\n", "old.md": "old version\n", "note.md": "third version\n", "a.txt": "only committed here\n",
                           "b.txt": "not committed\n", "sub/日本語.md": "nowhere\n", "deck.tex": "\\x\n", "deck.out": "bookmarks\n",
                           "run.out": "42\n", "empty": ""}.items():
            (s / name).write_text(text, encoding="utf-8")
        rows, by = run([s], [repo])
        st = {r["file"]: r for r in rows}
        check("名前が違っても中身が同じなら push済み", st["check.py"]["state"] == "push済み" and st["check.py"]["at"] == "proj:renamed.py")
        check("昔の版と同じ中身も push済み", st["old.md"]["state"] == "push済み")
        check("同じ名でも中身が違えば 無い + 同じ名の file を出す", st["note.md"]["state"] == "無い" and st["note.md"]["same_name"] == ["proj:note.md"])
        check("push していない commit だけなら 手元だけ", st["a.txt"]["state"] == "手元だけ")
        check("commit していない file だけなら 手元だけ", st["b.txt"]["state"] == "手元だけ" and "未 commit" in st["b.txt"]["at"])
        check("どこにも無い file (日本語の名)", st["sub/日本語.md"]["state"] == "無い")
        check("tex の隣の .out は副産物、 script の .out は数える", "deck.out" not in st and st["run.out"]["state"] == "無い" and by == 1)
        check("空の file は見ない", "empty" not in st)
        g(repo, "push", "-q", "origin", "main")
        check("push した後は push済み", {r["file"]: r for r in run([s], [repo])[0]}["a.txt"]["state"] == "push済み")
        # 履歴の blob が平文でない path (暗号化の代わりに clean filter で書き換える) は、 作業木の平文と照らす
        g(repo, "config", "filter.up.clean", "tr a-z A-Z"), g(repo, "config", "filter.up.smudge", "tr A-Z a-z")
        (repo / ".gitattributes").write_text("secret.txt filter=up\n")
        (repo / "secret.txt").write_text("plain words\n")
        g(repo, "add", ".gitattributes", "secret.txt"), g(repo, "commit", "-qm", "d"), g(repo, "push", "-q", "origin", "main")
        (s / "copy.txt").write_text("plain words\n")
        check("filter の掛かる path は作業木の平文と照らす", {r["file"]: r for r in run([s], [repo])[0]}["copy.txt"]["state"] == "push済み")
    print(f"selftest {sum(ok)}/{len(ok)}")
    return 0 if all(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="一時 dir の file のうち、 中身がどの repo にも無いものを並べる")
    ap.add_argument("dirs", nargs="*", type=Path)
    ap.add_argument("--repo", action="append", type=Path, default=[], help="見る repo (何度でも)。 無ければ --root の直下を全部")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--all", action="store_true", help="push済み の行も出す")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="無い・手元だけ が在れば exit 3")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    bad = [str(d) for d in a.dirs if not d.is_dir()]
    if not a.dirs or bad:
        ap.error("dir を渡す" + (f" (無い: {', '.join(bad)})" if bad else ""))
    repos = [r.expanduser().resolve() for r in a.repo] or sorted(p.parent for p in a.root.expanduser().glob("*/.git"))
    rows, by = run([d.expanduser() for d in a.dirs], repos)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        report(rows, by, repos, a.all)
    return 3 if a.strict and any(r["state"] != "push済み" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
