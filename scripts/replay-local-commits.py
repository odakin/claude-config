#!/usr/bin/env python3
"""replay-local-commits.py — 手元だけの commit を、 作業木に触れずに upstream の先端へ載せ直して push し、 手元の clone を揃える

使う場面: 何本もの session が同じ clone で働き、 自分の commit の後に upstream も進んでいて (分岐)、 ほかの session の未 commit の
変更があるので `git pull --rebase` が始まらないとき。 手順の正本 = conventions/multi-session-coordination.md#ordinary-divergence-replay
(退避 → 載せ直し → 揃える を 1 回で回す)。 まだ commit していない変更を出すなら commit-from-origin-worktree.py。

  replay-local-commits.py [--repo DIR]            載せ直す commit と、 できるかどうかだけを出す (何も変えない)
  replay-local-commits.py [--repo DIR] --apply    載せ直して push し、 手元を揃える
      --include-others   ほかの session の commit (trailer の Agent-Session が自分と違うもの) も一緒に出す。 書き手に聞いてから付ける
  replay-local-commits.py --selftest

すること / しないこと:
  - 一時の index で tree を組む = 作業木・本物の index・ほかの session の書きかけに触れない。 file は blob のまま差し替える = 暗号化した
    file (git-crypt) もそのまま運ぶ。 行の merge はしない = 載せ直す file が upstream でも変わっていたら、 何もせずに止まる (終了値 3)
  - `git merge-tree --merge-base` を使わない (git 2.40 から。 2.39 は `unknown option` で止まる = 実測)
  - 同じ中身が upstream に在る commit は飛ばす。 merge の commit が混じっていたら止まる
  - 揃える前に、 元の先端を branch `backup/diverged-<日時>` に残す (消すのは本人)。 揃えるのは `git reset --keep` = 未 commit の変更が
    upstream の変更と重なれば git が断る。 揃えた前後で、 書きかけの file の数と中身の hash を比べて出す
  - push の後に手元の HEAD が動いていたら、 揃えずに止まる (commit はもう出ている)
終了値: 0 = 出した・出すものが無い / 1 = git が断った / 2 = 使い方 / 3 = 自動では載せ直せない (理由を出す)
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time


class Stop(Exception):
    pass


def git(repo, *args, env=None, check=True, text=True, data=None):
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", *args], capture_output=True, input=data,
                       env={**os.environ, **(env or {})})
    out = r.stdout.decode("utf-8", "surrogateescape") if text else r.stdout
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args[:3])}: " + r.stderr.decode("utf-8", "replace").strip()[:400])
    return out.strip() if text else out


def blob(repo, rev, path):
    """(mode, sha) か None (その版に無い)。"""
    line = git(repo, "ls-tree", rev, "--", path)
    if not line:
        return None
    mode, _, sha = line.split("\t", 1)[0].split()
    return mode, sha


def changed(repo, commit):
    return [p for p in git(repo, "diff", "--name-only", "--no-renames", "-z", f"{commit}^", commit).split("\0") if p]


def replay(repo, commits, base):
    """commits を base の上に載せ直した先端を返す。 載せ直せなければ Stop。"""
    tip = base
    for c in commits:
        with tempfile.TemporaryDirectory() as t:
            env = {"GIT_INDEX_FILE": os.path.join(t, "index")}
            git(repo, "read-tree", tip, env=env)
            for p in changed(repo, c):
                if blob(repo, tip, p) != blob(repo, f"{c}^", p):
                    raise Stop(f"upstream でも変わっている file: {p} (commit {c[:9]}) = 中身を読んで手で合わせる")
                new = blob(repo, c, p)
                if new:
                    git(repo, "update-index", "--add", "--cacheinfo", f"{new[0]},{new[1]},{p}", env=env)
                else:
                    git(repo, "update-index", "--force-remove", "--", p, env=env)
            tree = git(repo, "write-tree", env=env)
        name, mail, date = git(repo, "show", "-s", "--format=%an%x00%ae%x00%aI", c).split("\0")
        msg = git(repo, "show", "-s", "--format=%B", c, text=False)
        tip = git(repo, "commit-tree", tree, "-p", tip, data=msg,
                  env={"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": mail, "GIT_AUTHOR_DATE": date})
    return tip


def wip(repo):
    """未 commit・未追跡の file → 中身の hash (書きかけが 1 つも変わらないのを確かめるため)。"""
    names = set(git(repo, "diff", "--name-only", "-z", "HEAD").split("\0")) | set(
        git(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0"))
    out = {}
    for n in sorted(x for x in names if x):
        full = os.path.join(repo, n)
        out[n] = git(repo, "hash-object", "--no-filters", "--", full) if os.path.isfile(full) else "(無い)"
    return out


def run(repo, apply=False, others=False, me=None, say=print):
    repo = git(repo, "rev-parse", "--show-toplevel")
    git(repo, "fetch", "-q")
    up = git(repo, "rev-parse", "--abbrev-ref", "@{u}")
    remote, branch = up.split("/", 1)
    old, base = git(repo, "rev-parse", "HEAD"), git(repo, "rev-parse", "@{u}")
    behind = int(git(repo, "rev-list", "--count", "HEAD..@{u}"))
    rows = [r.split(" ", 1) for r in git(repo, "cherry", "@{u}", "HEAD").splitlines()]
    todo = [c for sign, c in rows if sign == "+"]
    if git(repo, "rev-list", "--merges", "@{u}..HEAD"):
        raise Stop("手元だけの commit に merge が混じっている = 手で見る")
    mine = me if me is not None else (os.environ.get("CLAUDE_CODE_SESSION_ID") or "")
    foreign = []
    for c in todo:
        who = git(repo, "show", "-s", "--format=%(trailers:key=Agent-Session,valueonly)", c)
        other = bool(who) and not (mine and mine in who)
        foreign += [c] if other else []
        say(f"  {c[:9]} {git(repo, 'show', '-s', '--format=%s', c)[:80]}" + (f"  ← 別の session ({who.split(':')[-1][:8]})" if other else ""))
    say(f"手元だけ {len(todo)} 本 (upstream に同じ中身が在る {len(rows) - len(todo)} 本は飛ばす) / upstream だけ {behind} 本")
    if not rows:
        return 0
    if foreign and not others:
        raise Stop(f"別の session の commit が {len(foreign)} 本 = 書き手に聞いてから --include-others")
    tip = replay(repo, todo, base) if behind else old
    if not apply:
        say("載せ直せる (何も変えていない)。 出すなら --apply")
        return 0
    if tip != base:
        git(repo, "push", "-q", remote, f"{tip}:refs/heads/{branch}")
        say(f"push した: {base[:9]}..{tip[:9]} -> {up}")
    if not behind:
        return 0
    git(repo, "fetch", "-q")
    if git(repo, "rev-parse", "HEAD") != old:
        raise Stop("その間に手元の HEAD が動いた = 揃えずに止める (commit は upstream に出ている)")
    keep = "backup/diverged-" + time.strftime("%Y%m%d-%H%M%S")
    git(repo, "branch", keep, old)
    before = wip(repo)
    git(repo, "reset", "--keep", "@{u}")
    after = wip(repo)
    diff = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    say(f"手元を {up} に揃えた (元の先端 = {keep})。 書きかけの file {len(before)} → {len(after)}、 変わったもの {len(diff)}" +
        (": " + ", ".join(diff[:5]) if diff else ""))
    return 1 if diff else 0


def selftest():
    quiet = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@x",
             "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@x"}
    os.environ.update(quiet)
    hush = lambda *_: None

    def put(d, name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def commit(d, name, text, msg):
        put(d, name, text)
        git(d, "add", "--", name)
        git(d, "commit", "-q", "-m", msg, "--", name)
        return git(d, "rev-parse", "HEAD")

    def pair(t, tag):
        hub, a, b = (os.path.join(t, tag + x) for x in ("hub", "a", "b"))
        git(t, "init", "-q", "--bare", "-b", "main", hub)
        git(t, "clone", "-q", hub, a)
        git(a, "checkout", "-q", "-B", "main")
        for n in ("x", "y", "日本 語"):
            commit(a, n, n, "init " + n)
        git(a, "push", "-q", "-u", "origin", "main")
        git(t, "clone", "-q", hub, b)
        return a, b

    def expect(word, **kw):
        try:
            run(a, me="me", say=hush, **kw)
        except Stop as e:
            assert word in str(e), e
            return
        raise AssertionError("止まるはず: " + word)

    with tempfile.TemporaryDirectory() as t:
        t = os.path.realpath(t)
        a, b = pair(t, "1")
        commit(b, "y", "upstream", "up")
        git(b, "push", "-q")
        commit(a, "日本 語", "mine", "mine\n\nAgent-Session: claude:me")
        git(a, "rm", "-q", "--", "x")
        git(a, "commit", "-q", "-m", "del")
        put(a, "new", "書きかけ")
        put(a, "日本 語", "別の窓の書きかけ")
        head = git(a, "rev-parse", "HEAD")
        assert run(a, say=hush, me="me") == 0 and git(a, "rev-parse", "HEAD") == head      # 見るだけ = 何も変えない
        assert run(a, apply=True, say=hush, me="me") == 0
        assert git(a, "rev-parse", "HEAD") == git(a, "rev-parse", "@{u}")
        assert git(a, "show", "HEAD:y") == "upstream" and git(a, "show", "HEAD:日本 語") == "mine" and blob(a, "HEAD", "x") is None
        assert open(os.path.join(a, "日本 語")).read() == "別の窓の書きかけ" and open(os.path.join(a, "new")).read() == "書きかけ"
        assert git(a, "log", "-2", "--format=%s") == "del\nmine" and "Agent-Session: claude:me" in git(a, "log", "-2", "--format=%b")
        assert git(a, "rev-parse", git(a, "branch", "--list", "backup/*", "--format=%(refname:short)")) == head
        assert run(a, apply=True, say=hush, me="me") == 0                                     # 2 回目 = 出すものが無い

        a, b = pair(t, "2")                                                                   # 同じ file が両方で変わった
        commit(b, "y", "upstream", "up")
        git(b, "push", "-q")
        head = commit(a, "y", "mine", "mine")
        expect("upstream でも変わっている", apply=True)
        assert git(a, "rev-parse", "HEAD") == head and git(b, "ls-remote", "origin", "main").split()[0] != head

        a, b = pair(t, "3")                                                                   # 別の session の commit
        commit(b, "y", "upstream", "up")
        git(b, "push", "-q")
        commit(a, "x", "theirs", "theirs\n\nAgent-Session: claude:them")
        expect("別の session", apply=True)
        assert run(a, apply=True, others=True, say=hush, me="me") == 0 and git(a, "show", "@{u}:x") == "theirs"

        a, b = pair(t, "4")                                                                   # 書きかけが upstream の変更と重なる = git が断る
        commit(b, "y", "upstream", "up")
        git(b, "push", "-q")
        commit(a, "x", "mine", "mine")
        put(a, "y", "書きかけ")
        try:
            run(a, apply=True, say=hush, me="me")
            raise AssertionError("断られるはず")
        except RuntimeError:
            pass
        assert open(os.path.join(a, "y")).read() == "書きかけ" and git(a, "show", "@{u}:x") == "mine"
    print("selftest: ok")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--include-others", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    try:
        return run(a.repo, a.apply, a.include_others)
    except Stop as e:
        print(f"止めた: {e}")
        return 3
    except RuntimeError as e:
        print(f"git が断った: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
