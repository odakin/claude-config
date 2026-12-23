#!/usr/bin/env python3
"""intersect-sync.py — 遅れているだけの clone で、 未 commit の変更が upstream の変更と同じ file に当たって最新化できない形を、 相手の変更を保ったまま解く道具 (--trial = 読むだけ・結果を machine-local の記録に / --apply = 手で / --report = 記録の集計、 --selftest)

使い方:
  intersect-sync.py --trial <repo> [<repo> ...] [--log] [--line] [--source NAME]
      読むだけ (repo の file・index・ref に触らない)。 既定の出力 = 1 repo 1 行の JSON (path は hash)。
      --line = sweep の A 行に添える日本語 1 行だけ / --log = machine-local の記録に足す (CLAUDE_INTERSECT_SYNC_LOG、
      既定 ~/.claude/state/intersect-sync-trial.jsonl) / --source = 記録に残す呼び元の名前 (sweep / heartbeat / manual)
  intersect-sync.py --apply <repo> [--min-age-min N]
      ①〜⑤ を同期の sweep と同じ lock の内側で行う。 判定が clean でなければ何もしない。 終了値 0 = 最新化した /
      3 = しなかった (理由を 1 行) / 2 = 使い方の誤り。 持ち主の居る未 commit (N 分以内に書かれた file) には触らない (既定 30)
  intersect-sync.py --auto <repo> [--held-lock-owner OWNER] [--min-age-min N] [--source NAME]
      同期 (scripts/repo-sync-sweep.sh / scripts/fleet-heartbeat.py) が呼ぶ自動の解き方 (lib/intersect_sync.auto)。 交差した file を
      upstream が全部含み・N 分以上書かれておらず、 untracked の写しが upstream と同じ中身の時だけ、 写しを消して fast-forward する。
      落ちた git の残りと確かめた index.lock (空・1 時間より古い・開いている process なし・その repo で git が動いていない) は、
      その条件のまま repo の外の退避の dir (CLAUDE_STALE_LOCK_DIR、 既定 ~/.claude/state/stale-locks) へ移してから続ける。
      終了値 0 = 最新化した / 3 = しなかった (理由を 1 行)。 --held-lock-owner = 呼び元が既に持つ同期の lock の owner の文字列
      (sweep は lock の内側から呼ぶ = 取り直すと自分の lock に阻まれる)
  intersect-sync.py --report [--days N]   試走の記録を集計 (既定 7 日)
  intersect-sync.py --selftest
手順と考え方の正本 = conventions/multi-session-coordination.md#owner-gone-intersect-sync、 実装 = lib/intersect_sync.py。
⚠️ 同期が呼ぶのは trial (試走 = 記録だけ) と auto (安全と分かる形だけ書き換える、 2026-12-01 の owner の裁定)。
   手元だけの行が残る clean を書き戻す --apply は手で使う = 持ち主が居ない (閉じた session・無人の job の取り残し) と分かったときだけ。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import intersect_sync as isync  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--trial", nargs="+", metavar="REPO")
    g.add_argument("--apply", metavar="REPO")
    g.add_argument("--auto", metavar="REPO")
    g.add_argument("--report", action="store_true")
    g.add_argument("--selftest", action="store_true")
    ap.add_argument("--log", action="store_true")
    ap.add_argument("--line", action="store_true")
    ap.add_argument("--source", default="manual")
    ap.add_argument("--min-age-min", type=int, default=isync.MIN_AGE_MIN)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--held-lock-owner", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.report:
        print(isync.report(a.days))
        return 0
    if a.auto:
        res = isync.auto(a.auto, min_age_min=a.min_age_min, held_owner=a.held_lock_owner)
        isync.record(res, mode="auto", source=a.source)
        print(("✓ " if res.get("applied") else "✗ ") + f"{res.get('repo', a.auto)}: {res.get('reason', '')}")
        return 0 if res.get("applied") else 3
    if a.apply:
        res = isync.apply(a.apply, min_age_min=a.min_age_min)
        isync.record(res, mode="apply", source=a.source)
        print(("✓ " if res.get("applied") else "✗ ") + f"{res.get('repo', a.apply)}: {res.get('reason', '')}")
        return 0 if res.get("applied") else 3
    for repo in a.trial:
        try:
            res = isync.trial(repo)
        except Exception as exc:  # 試走は呼び元 (sweep・heartbeat) を止めない
            res = {"repo": Path(repo).name, "verdict": "error", "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
        if a.log:
            isync.record(res, mode="trial", source=a.source)
        if a.line:
            line = isync.one_line(res)
            if line:
                print(line)
        else:
            print(json.dumps(isync.public(res), ensure_ascii=False, sort_keys=True))
    return 0


# ---------------- selftest ----------------

def selftest() -> int:
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        print(("  PASS: " if cond else "  FAIL: ") + label)
        ok, fail = ok + bool(cond), fail + (not cond)

    td = Path(tempfile.mkdtemp(prefix="intersect-sync-test-"))
    saved = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
                                            "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "CLAUDE_INTERSECT_SYNC_LOG", "HOME",
                                            "CLAUDE_STALE_LOCK_DIR")}
    try:
        (td / "home").mkdir()
        os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
                          GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                          GIT_COMMITTER_EMAIL="t@example.invalid", CLAUDE_INTERSECT_SYNC_LOG=str(td / "trial.jsonl"),
                          HOME=str(td / "home"))

        def g(repo, *args, ok_rc=(0,)):
            p = subprocess.run(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=main",
                                *args], capture_output=True, text=True)
            if p.returncode not in ok_rc:
                raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
            return p.stdout

        base_ledger = "".join(f"- id: e{i}\n  status: open\n" for i in range(1, 11))

        # S0 欠けの照合 (②): 両側が足した行が合わせた版から消えたら数える / 同じ行を両側が足しただけなら欠けではない
        bb, tt, uu = b"a\nb\n", b"a\nb\nX\n", b"Y\na\nb\n"
        check(isync.lost_lines(bb, tt, uu, b"Y\na\nb\nX\n") == 0, "S0 両側の足した行が残る = 欠け 0")
        check(isync.lost_lines(bb, tt, uu, b"Y\na\nb\n") == 1 and isync.lost_lines(bb, tt, uu, b"a\nb\nX\n") == 1,
              "S0 手元の行・upstream の行のどちらが消えても欠け 1")
        check(isync.lost_lines(bb, tt, tt, tt) == 0, "S0 同じ行を両側が足した (1 つに合わさる) = 欠けではない")

        def world(name, setup_extra=None):
            """remote (bare) + clone a (遅れる側) + clone b (push する側)。"""
            w = td / name
            w.mkdir()
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(w / "remote.git")], check=True)
            for c in ("a", "b"):
                pass
            g(w, "clone", "-q", str(w / "remote.git"), "a")
            a = w / "a"
            (a / "ledger.yaml").write_text(base_ledger)
            (a / "notes.md").write_text("# notes\nline 1\n")
            (a / "bin.dat").write_bytes(b"\x00\x01\x02 data\n")
            (a / "gone.txt").write_text("to be removed\n")
            if setup_extra:
                setup_extra(a)
            g(a, "add", "-A")
            g(a, "commit", "-q", "-m", "init")
            g(a, "push", "-q", "origin", "HEAD:main")
            g(w, "clone", "-q", str(w / "remote.git"), "b")
            return w, a, w / "b"

        def push_b(b, mutate, msg="upstream change"):
            mutate(b)
            g(b, "add", "-A")
            g(b, "commit", "-q", "-m", msg)
            g(b, "push", "-q", "origin", "HEAD:main")

        def age(p, minutes):
            t = time.time() - minutes * 60
            os.utime(p, (t, t))

        def edit(p, old, new):
            s = p.read_text()
            assert old in s, old
            p.write_text(s.replace(old, new, 1))

        # S1 同じ変更が両側に在る (live copy・二重の記録) → clean・subsumed、 apply で手元は upstream と同じになる
        w, a, b = world("s1")
        (a / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n")
        push_b(b, lambda r: (r / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n"))
        g(a, "fetch", "-q")
        r = isync.trial(a)
        check(r["verdict"] == "clean" and r["files"] and r["files"][0].get("subsumed") is True,
              f"S1 同じ変更が両側 = clean・upstream が全部含む (got {r['verdict']})")
        age(a / "ledger.yaml", 60)
        x = isync.apply(a, min_age_min=30)
        st = g(a, "status", "--porcelain")
        check(x.get("applied") and g(a, "rev-parse", "HEAD") == g(a, "rev-parse", "@{u}") and "ledger.yaml" not in st,
              f"S1 apply: HEAD = upstream、 ledger は差分なし ({x.get('reason')})")

        # S2 別の行を変えた → clean、 apply で両方の変更が残り、 diff は手元の変更だけ
        w, a, b = world("s2")
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
        g(a, "fetch", "-q")
        r = isync.trial(a)
        check(r["verdict"] == "clean" and r["files"][0].get("lost") == 0 and r["files"][0].get("subsumed") is False,
              f"S2 別の行 = clean・欠けなし (got {r['verdict']})")
        idx = a / ".git" / "index"
        before = (idx.stat().st_mtime_ns, idx.read_bytes())
        r2 = isync.trial(a)
        after = (idx.stat().st_mtime_ns, idx.read_bytes())  # (下の git status は optional lock を取って index を書きうる = 先に比べる)
        check(after == before and g(a, "status", "--porcelain").strip() == "M ledger.yaml" and r2["state"] == r["state"],
              "S2 trial は repo に触らない (index の中身と時刻が同じ・status 同じ・2 回目も同じ状態の鍵)")
        age(a / "ledger.yaml", 60)
        x = isync.apply(a)
        txt = (a / "ledger.yaml").read_text()
        d = g(a, "diff", "--", "ledger.yaml")
        check(x.get("applied") and "e2\n  status: done" in txt and "e9\n  status: waiting" in txt
              and "+  status: done" in d and "waiting" not in d.replace("e9\n  status: waiting", ""),
              f"S2 apply: 両方の変更が残り、 diff は手元の変更だけ ({x.get('reason')})")

        # S3 同じ行を別々に変えた → conflict、 apply は何もしない
        w, a, b = world("s3")
        edit(a / "ledger.yaml", "- id: e5\n  status: open", "- id: e5\n  status: done")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e5\n  status: open", "- id: e5\n  status: dropped"))
        g(a, "fetch", "-q")
        head0, file0 = g(a, "rev-parse", "HEAD"), (a / "ledger.yaml").read_text()
        r = isync.trial(a)
        age(a / "ledger.yaml", 60)
        x = isync.apply(a)
        check(r["verdict"] == "conflict" and not x.get("applied") and g(a, "rev-parse", "HEAD") == head0
              and (a / "ledger.yaml").read_text() == file0, "S3 衝突 = conflict、 apply は HEAD も file も変えない")
        check("人が解く" in isync.one_line(r), "S3 sweep に添える 1 行 = 道具では解けない")

        # S4 stage 済み → staged
        w, a, b = world("s4")
        edit(a / "notes.md", "line 1", "line 1 (local)")
        g(a, "add", "notes.md")
        push_b(b, lambda r: (r / "notes.md").write_text("# notes\nline 1\nline 2\n"))
        g(a, "fetch", "-q")
        check(isync.trial(a)["verdict"] == "staged", "S4 交差した file が stage 済み = staged (戻すと相手の stage を消す)")

        # S5 binary / S6 削除
        w, a, b = world("s5")
        (a / "bin.dat").write_bytes(b"\x00\x01\x03 local\n")
        push_b(b, lambda r: (r / "bin.dat").write_bytes(b"\x00\x09 upstream\n"))
        g(a, "fetch", "-q")
        check(isync.trial(a)["verdict"] == "binary", "S5 binary = 扱わない")
        w, a, b = world("s6")
        (a / "gone.txt").write_text("to be removed\nlocal note\n")
        push_b(b, lambda r: (r / "gone.txt").unlink())
        g(a, "fetch", "-q")
        check(isync.trial(a)["verdict"] == "deleted", "S6 upstream が消した file = deleted")

        # S7 最近書かれた file には apply が触らない (持ち主が作業中かもしれない)
        w, a, b = world("s7")
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
        g(a, "fetch", "-q")
        head0 = g(a, "rev-parse", "HEAD")
        x = isync.apply(a, min_age_min=30)
        check(not x.get("applied") and "作業中" in x.get("reason", "") and g(a, "rev-parse", "HEAD") == head0,
              f"S7 30 分以内に書かれた file = apply しない ({x.get('reason')})")

        # S8 手元にだけ在る commit = ahead (通常の分岐は別の手順)
        w, a, b = world("s8")
        (a / "notes.md").write_text("# notes\nline 1\nlocal commit\n")
        g(a, "commit", "-q", "-am", "local")
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
        g(a, "fetch", "-q")
        check(isync.trial(a)["verdict"] == "ahead", "S8 手元にだけ在る commit = ahead")

        # S13 途中で止まった最新化 (index と作業 tree は upstream の commit X、 HEAD は元のまま) → interrupted、 apply で仕上げる
        def interrupted_world(name):
            w, a, b = world(name)
            push_b(b, lambda r: ((r / "ev").mkdir(), (r / "ev" / "x1.json").write_text('{"i": 1}\n')), "x1")
            x1 = g(b, "rev-parse", "HEAD").strip()
            push_b(b, lambda r: (r / "ev" / "x2.json").write_text('{"i": 2}\n'), "x2")
            g(a, "fetch", "-q")
            g(a, "read-tree", "-m", "-u", "HEAD", x1)          # merge の checkout の段だけを済ませた形
            age(a / "ev" / "x1.json", 60)
            return a, x1

        a, x1 = interrupted_world("s13")
        head0 = g(a, "rev-parse", "HEAD")
        r = isync.trial(a)
        check(r["verdict"] == "interrupted" and r.get("target") == x1[:12] and g(a, "rev-parse", "HEAD") == head0,
              f"S13 index が upstream の commit の木 = interrupted (got {r['verdict']})、 trial は HEAD に触らない")
        check("仕上げられる" in isync.one_line(r), "S13 sweep に添える 1 行 = 道具で仕上げられる")
        x = isync.apply(a)
        check(x.get("applied") and g(a, "rev-parse", "HEAD") == g(a, "rev-parse", "@{u}")
              and not g(a, "status", "--porcelain", "--untracked-files=no").strip(),
              f"S13 apply: HEAD を X へ進めて upstream まで ff、 tracked は clean ({x.get('reason')})")
        a, x1 = interrupted_world("s13b")
        (a / "notes.md").write_text("# notes\nline 1\nsomeone's unstaged edit\n")
        check(isync.trial(a)["verdict"] != "interrupted", "S13 未 stage の変更が乗っている = interrupted にしない (誰かの作業)")
        a, x1 = interrupted_world("s13c")
        age(a / "ev" / "x1.json", 1)
        head0 = g(a, "rev-parse", "HEAD")
        x = isync.apply(a, min_age_min=30)
        check(not x.get("applied") and "待つ" in x.get("reason", "") and g(a, "rev-parse", "HEAD") == head0,
              f"S13 stage 済みの file が 30 分以内 = 最新化が進行中かもしれない、 触らない ({x.get('reason')})")

        # S9 ff が通らない (upstream が足した file と同じ名の未追跡 file) → 控えから戻す
        w, a, b = world("s9")
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
        (a / "new.txt").write_text("untracked local\n")

        def m9(r):
            edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting")
            (r / "new.txt").write_text("tracked upstream\n")
        push_b(b, m9)
        g(a, "fetch", "-q")
        age(a / "ledger.yaml", 60)
        head0, file0 = g(a, "rev-parse", "HEAD"), (a / "ledger.yaml").read_text()
        x = isync.apply(a)
        check(not x.get("applied") and "控えから" in x.get("reason", "") and g(a, "rev-parse", "HEAD") == head0
              and (a / "ledger.yaml").read_text() == file0, f"S9 ff が通らない = 控えから戻す ({x.get('reason')})")

        # S10 lock を別の生きている process が持っている → apply しない
        w, a, b = world("s10")
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
        g(a, "fetch", "-q")
        age(a / "ledger.yaml", 60)
        lk = Path(g(a, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / isync.LOCK_NAME
        lk.mkdir()
        (lk / "owner").write_text(f"{os.getppid()} {int(time.time())} test\n")
        x = isync.apply(a)
        check(not x.get("applied") and "処理中" in x.get("reason", ""), "S10 sweep の lock が生きている = apply しない")
        (lk / "owner").write_text(f"999999 {int(time.time()) - 10} test\n")
        x = isync.apply(a)
        check(x.get("applied") and not lk.exists(), f"S10 持ち主の死んだ古い lock は除いて進む ({x.get('reason')})")

        # S11 記録と集計: path も中身も書かない
        w, a, b = world("s11")
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: SECRET-VALUE")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
        g(a, "fetch", "-q")
        rc = main(["--trial", str(a), "--log", "--source", "selftest", "--line"])
        logtxt = Path(os.environ["CLAUDE_INTERSECT_SYNC_LOG"]).read_text()
        check(rc == 0 and '"verdict": "clean"' in logtxt and "ledger" not in logtxt and "SECRET-VALUE" not in logtxt,
              "S11 記録に path と中身を書かない (hash と数だけ)")
        rep = isync.report(7)
        check("詰まり" in rep and "clean" in rep and "s11" not in rep.split("\n")[0], "S11 集計が出る")

        # A1〜A7 auto (同期が呼ぶ自動の解き方): upstream が全部含む交差・同じ中身の untracked の写しだけを解く
        w, a, b = world("a1")                       # A1 同じ変更が両側 (= subsumed) → 解く
        (a / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n")
        push_b(b, lambda r: (r / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n"))
        g(a, "fetch", "-q")
        age(a / "ledger.yaml", 60)
        x = isync.auto(a)
        check(x.get("applied") and x.get("code") == "applied" and g(a, "rev-parse", "HEAD") == g(a, "rev-parse", "@{u}")
              and not g(a, "status", "--porcelain").strip(), f"A1 subsumed の交差 = 解いて HEAD = upstream、 clean ({x.get('reason')})")
        w, a, b = world("a2")                       # A2 手元だけの行が残る clean → 自動では解かない
        edit(a / "ledger.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
        push_b(b, lambda r: edit(r / "ledger.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
        g(a, "fetch", "-q")
        age(a / "ledger.yaml", 60)
        head0, file0 = g(a, "rev-parse", "HEAD"), (a / "ledger.yaml").read_text()
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "not-subsumed" and g(a, "rev-parse", "HEAD") == head0
              and (a / "ledger.yaml").read_text() == file0, f"A2 手元だけの行が残る = not-subsumed、 触らない ({x.get('reason')})")
        w, a, b = world("a3")                       # A3 subsumed でも最近書かれた → 待つ
        (a / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n")
        push_b(b, lambda r: (r / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n"))
        g(a, "fetch", "-q")
        head0 = g(a, "rev-parse", "HEAD")
        x = isync.auto(a, min_age_min=30)
        check(not x.get("applied") and x.get("code") == "young" and g(a, "rev-parse", "HEAD") == head0,
              f"A3 30 分以内 = young、 触らない ({x.get('reason')})")
        w, a, b = world("a4")                       # A4 同じ中身の untracked の写しだけ (交差なし) → 消して ff
        push_b(b, lambda r: (r / "new.yaml").write_text("same\n"))
        (a / "new.yaml").write_text("same\n")
        age(a / "new.yaml", 60)
        g(a, "fetch", "-q")
        x = isync.auto(a)
        check(x.get("applied") and g(a, "rev-parse", "HEAD") == g(a, "rev-parse", "@{u}")
              and (a / "new.yaml").read_text() == "same\n" and not g(a, "status", "--porcelain").strip(),
              f"A4 同じ中身の写し = 消して ff、 file は upstream の版として残る ({x.get('reason')})")
        w, a, b = world("a5")                       # A5 中身の違う写し → 触らない
        push_b(b, lambda r: (r / "new.yaml").write_text("upstream\n"))
        (a / "new.yaml").write_text("local\n")
        age(a / "new.yaml", 60)
        g(a, "fetch", "-q")
        head0 = g(a, "rev-parse", "HEAD")
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "untracked-differs" and (a / "new.yaml").read_text() == "local\n"
              and g(a, "rev-parse", "HEAD") == head0, f"A5 中身の違う写し = untracked-differs、 触らない ({x.get('reason')})")
        for name, copies, want in (                 # A5b 止められた ff の書きかけの末尾 = 0 バイトの 1 つだけを、 写しの続きと数える
                ("a5b", {"n1.txt": "one\n", "n2.txt": ""}, "applied"),
                ("a5c", {"n1.txt": "", "n2.txt": "two\n"}, "untracked-differs"),   # 途中の path が空
                ("a5d", {"n1.txt": ""}, "untracked-differs"),                       # 空の file だけ
                ("a5e", {"n1.txt": "one\n", "n2.txt": "tw"}, "untracked-differs"),  # 途中まで書けている = 人が見る
                ("a5f", {"n1.txt": "one\n", "n2.txt": "", "n3.txt": ""}, "untracked-differs")):
            w, a, b = world(name)

            def add_n(r):
                for i, t in enumerate(("one", "two", "three"), 1):
                    (r / f"n{i}.txt").write_text(t + "\n")
            push_b(b, add_n)
            for n, text in copies.items():
                (a / n).write_text(text)
                age(a / n, 60)
            g(a, "fetch", "-q")
            x = isync.auto(a)
            left = {n: (a / n).read_text() for n in copies}
            good = left == copies if want != "applied" else (a / "n2.txt").read_text() == "two\n" and "0 バイト" in x.get("reason", "")
            check(x.get("code") == want and good, f"{name.upper()} 書きかけの末尾の見分け = {want} ({x.get('reason')})")
        w, a, b = world("a5g")                      # A5g 末尾の 0 バイトが、 写しと離れた時刻に置かれた = 数えない
        push_b(b, lambda r: [(r / f"n{i}.txt").write_text(f"{i}\n") for i in (1, 2)])
        (a / "n1.txt").write_text("1\n")
        (a / "n2.txt").write_text("")
        age(a / "n1.txt", 90)
        age(a / "n2.txt", 60)
        g(a, "fetch", "-q")
        x = isync.auto(a)
        check(x.get("code") == "untracked-differs" and (a / "n2.txt").stat().st_size == 0, f"A5G 離れた時刻の空の file = 触らない ({x.get('reason')})")
        w, a, b = world("a6")                       # A6 今回の事故の形: subsumed の交差 + 同じ中身の写し → まとめて解く

        def m6(r):
            (r / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n")
            (r / "month.yaml").write_text("- m: 1\n")
        push_b(b, m6)
        (a / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n")
        (a / "month.yaml").write_text("- m: 1\n")
        age(a / "ledger.yaml", 60)
        age(a / "month.yaml", 60)
        g(a, "fetch", "-q")
        r6 = isync.trial(a)
        x = isync.auto(a)
        check(r6["verdict"] == "clean" and x.get("applied") and g(a, "rev-parse", "HEAD") == g(a, "rev-parse", "@{u}")
              and not g(a, "status", "--porcelain").strip(), f"A6 交差 + 写し = まとめて解く ({x.get('reason')})")
        w, a, b = world("a7")                       # A7 呼び元が持つ lock の owner が合う時だけ進む
        (a / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n")
        push_b(b, lambda r: (r / "ledger.yaml").write_text(base_ledger + "- id: e11\n  status: open\n"))
        g(a, "fetch", "-q")
        age(a / "ledger.yaml", 60)
        lk = Path(g(a, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / isync.LOCK_NAME
        lk.mkdir()
        own = f"{os.getpid()} {int(time.time())} beef"
        (lk / "owner").write_text(own + "\n")
        x1 = isync.auto(a)
        x2 = isync.auto(a, held_owner="999 1 dead")
        check(not x1.get("applied") and x1.get("code") == "locked" and not x2.get("applied") and x2.get("code") == "locked",
              "A7 lock を別の者が持つ・owner が合わない = locked")
        x3 = isync.auto(a, held_owner=own)
        check(x3.get("applied") and lk.exists() and (lk / "owner").read_text().strip() == own,
              f"A7 owner が合えば進み、 呼び元の lock は消さない ({x3.get('reason')})")
        rc = main(["--auto", str(a), "--source", "selftest"])
        check(rc == 3, "A7 CLI: 別の者が lock を持つ (持ち主の process が生きている) = 終了値 3")

        # A8〜A16 落ちた git の残りの index.lock (空・古い・開いている process なし・動いている git なし) だけを退避して続ける
        os.environ["CLAUDE_STALE_LOCK_DIR"] = str(td / "stale-locks")

        def killed_ff_world(name, copies=("e1.json", "e2.json"), lock_age=120, lock_bytes=b""):
            """upstream が e1〜e3 を足した後、 途中で殺された fast-forward の跡 (空の index.lock + 書き終えた分の file) を置く。"""
            w, a, b = world(name)

            def add3(r):
                for i in (1, 2, 3):
                    (r / f"e{i}.json").write_text(f"event {i}\n")
            push_b(b, add3)
            g(a, "fetch", "-q")
            for n in copies:
                (a / n).write_text(f"event {n[1]}\n")
                age(a / n, lock_age)
            lk = a / ".git" / "index.lock"
            lk.write_bytes(lock_bytes)
            age(lk, lock_age)
            return a, lk

        def synced(a):
            return g(a, "rev-parse", "HEAD") == g(a, "rev-parse", "@{u}") and not g(a, "status", "--porcelain").strip()

        a, lk = killed_ff_world("a8")               # A8 事故の形 = 空の古い lock + 同じ中身の書きかけ → lock を移して揃える
        x = isync.auto(a)
        kept = list((td / "stale-locks").glob("a-index.lock.*"))
        check(x.get("applied") and x.get("lock_moved") and synced(a) and not lk.exists() and len(kept) == 1
              and kept[0].stat().st_size == 0, f"A8 落ちた fast-forward の跡 = lock を repo の外へ移して揃える ({x.get('reason')})")
        rows = [json.loads(ln) for ln in (td / "trial.jsonl").read_text().splitlines()] if (td / "trial.jsonl").exists() else []
        isync.record(x, mode="auto", source="selftest")
        rows2 = [json.loads(ln) for ln in (td / "trial.jsonl").read_text().splitlines()]
        check(len(rows2) == len(rows) + 1 and rows2[-1].get("verdict") == "none" and rows2[-1].get("code") == "applied"
              and rows2[-1].get("lock_moved"), "A8 重なりの無い回でも auto の結果は記録に残る")
        a, lk = killed_ff_world("a9", lock_age=10)   # A9 新しい lock → 触らない
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists() and (a / "e1.json").exists(),
              f"A9 1 時間より新しい lock = locked、 触らない ({x.get('reason')})")
        n0 = len((td / "trial.jsonl").read_text().splitlines())
        isync.record(x, mode="auto", source="selftest")
        check(len((td / "trial.jsonl").read_text().splitlines()) == n0 + 1, "A9 止まった回 (locked) も記録に残る")
        a, lk = killed_ff_world("a10", lock_bytes=b"DIRC")   # A10 中身の在る lock → 触らない
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists() and lk.read_bytes() == b"DIRC",
              f"A10 空でない lock = locked、 触らない ({x.get('reason')})")
        a, lk = killed_ff_world("a11")              # A11 lock を開いている process が在る → 触らない
        holder = subprocess.Popen([sys.executable, "-c", "import sys, time; f = open(sys.argv[1]); print('up', flush=True); time.sleep(60)",
                                   str(lk)], stdout=subprocess.PIPE)
        try:
            holder.stdout.readline()
            x = isync.auto(a)
        finally:
            holder.kill()
            holder.wait()
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists(),
              f"A11 lock を開いている process が在る = locked、 触らない ({x.get('reason')})")
        a, lk = killed_ff_world("a12")              # A12 この repo で git が動いている → 触らない
        runner = subprocess.Popen(["git", "-C", str(a), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            time.sleep(0.3)
            x = isync.auto(a)
        finally:
            runner.kill()
            runner.wait()
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists(),
              f"A12 この repo で git が動いている = locked、 触らない ({x.get('reason')})")
        a, lk = killed_ff_world("a13")              # A13 中身の違う file が 1 つ → 触らない
        (a / "e2.json").write_text("something else\n")
        age(a / "e2.json", 120)
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "untracked-differs" and lk.exists()
              and (a / "e2.json").read_text() == "something else\n", f"A13 中身の違う写しが在る = lock にも触らない ({x.get('reason')})")
        a, lk = killed_ff_world("a14")              # A14 stage 済みの変更が在る → 触らない
        (a / "notes.md").write_text("# notes\nline 1\nstaged by someone\n")
        idx = a / ".git" / "index.lock"
        idx.rename(a / ".git" / "index.lock.aside")
        g(a, "add", "notes.md")
        (a / ".git" / "index.lock.aside").rename(idx)
        age(idx, 120)
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists() and "stage" in (x.get("reason") or ""),
              f"A14 stage 済みの変更が在る = lock に触らない ({x.get('reason')})")
        a, lk = killed_ff_world("a15")              # A15 upstream が含まない未 commit の変更が在る → 触らない
        (a / "notes.md").write_text("# notes\nline 1\nsomeone is writing\n")
        age(a / "notes.md", 120)
        x = isync.auto(a)
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists()
              and (a / "notes.md").read_text().endswith("someone is writing\n"),
              f"A15 upstream が含まない未 commit の変更が在る = lock に触らない ({x.get('reason')})")
        a, lk = killed_ff_world("a16", copies=())   # A16 file を書く前に落ちた (lock だけ) → lock を移して fast-forward
        x = isync.auto(a)
        check(x.get("applied") and x.get("lock_moved") and synced(a) and not lk.exists(),
              f"A16 lock だけが残った形 = lock を移して fast-forward ({x.get('reason')})")
        saved_which = isync._lock_holders           # A16b 開いている process を調べられない機械 (lsof が無い) → 触らない
        isync._lock_holders = lambda lk_: None
        try:
            a, lk = killed_ff_world("a16b")
            x = isync.auto(a)
        finally:
            isync._lock_holders = saved_which
        check(not x.get("applied") and x.get("code") == "locked" and lk.exists(),
              f"A16b lock を開いている process を調べられない = 触らない ({x.get('reason')})")

        # T1〜T2 時間切れの止め方: 終了の合図が先。 合図で止まった git は index.lock を残さない
        marker = td / "term-marker"
        t0 = time.time()
        try:
            isync.run_term([sys.executable, "-c",
                            "import signal, sys, time, pathlib\n"
                            "signal.signal(signal.SIGTERM, lambda *a: (pathlib.Path(sys.argv[1]).write_text('term'), sys.exit(0)))\n"
                            "time.sleep(60)\n", str(marker)], 1, capture_output=True)
            raised = False
        except subprocess.TimeoutExpired:
            raised = True
        check(raised and marker.exists() and time.time() - t0 < 10, "T1 時間切れ = 終了の合図 (SIGTERM) が届き、 TimeoutExpired が上がる")
        # T2 遅い復号の filter を持つ repo で、 時間切れにした fast-forward の後に lock が残らない
        w, a, b = world("t2", setup_extra=lambda r: (r / ".gitattributes").write_text("slow/** filter=slow\n"))
        g(a, "config", "filter.slow.smudge", 'sh -c "sleep 0.05; cat"')
        g(a, "config", "filter.slow.clean", "cat")

        def add_slow(r):
            (r / "slow").mkdir()
            for i in range(120):
                (r / "slow" / f"f{i:03d}.txt").write_text(f"{i}\n")
        push_b(b, add_slow)
        g(a, "fetch", "-q")
        try:
            isync.git(a, "merge", "--ff-only", "-q", "@{u}", timeout=2)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        time.sleep(0.5)
        written = len(list((a / "slow").glob("*.txt"))) if (a / "slow").exists() else 0
        check(timed_out and not (a / ".git" / "index.lock").exists() and 0 < written < 120,
              f"T2 時間切れで止めた fast-forward = index.lock が残らない (書きかけ {written}/120)")
        for f in (a / "slow").glob("*.txt"):
            age(f, 60)
        x = isync.auto(a)
        check(x.get("applied") and synced(a), f"T2 書きかけの file は次の auto が同じ中身と確かめて消し、 揃える ({x.get('reason')})")
        # S12 git-crypt の file (鍵のある clone) = 平文で 3-way し、 index には暗号文のまま入る
        if shutil.which("git-crypt"):
            w = td / "s12"
            w.mkdir()
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(w / "remote.git")], check=True)
            g(w, "clone", "-q", str(w / "remote.git"), "a")
            a = w / "a"
            subprocess.run(["git-crypt", "init"], cwd=a, capture_output=True, check=True)
            (a / ".gitattributes").write_text("secret.yaml filter=git-crypt diff=git-crypt\n")
            (a / "secret.yaml").write_text(base_ledger)
            g(a, "add", "-A")
            g(a, "commit", "-q", "-m", "init")
            g(a, "push", "-q", "origin", "HEAD:main")
            key = w / "key"
            subprocess.run(["git-crypt", "export-key", str(key)], cwd=a, capture_output=True, check=True)
            g(w, "clone", "-q", str(w / "remote.git"), "b")
            b = w / "b"
            subprocess.run(["git-crypt", "unlock", str(key)], cwd=b, capture_output=True, check=True)
            edit(a / "secret.yaml", "- id: e2\n  status: open", "- id: e2\n  status: done")
            push_b(b, lambda r: edit(r / "secret.yaml", "- id: e9\n  status: open", "- id: e9\n  status: waiting"))
            g(a, "fetch", "-q")
            r = isync.trial(a)
            check(r["verdict"] == "clean" and r["files"][0].get("enc") is True, f"S12 git-crypt の file も平文で clean (got {r['verdict']})")
            age(a / "secret.yaml", 60)
            x = isync.apply(a)
            raw = subprocess.run(["git", "-C", str(a), "show", "HEAD:secret.yaml"], capture_output=True).stdout
            txt = (a / "secret.yaml").read_text()
            check(x.get("applied") and raw.startswith(b"\x00GITCRYPT") and "e2\n  status: done" in txt
                  and "e9\n  status: waiting" in txt, f"S12 apply: 作業 tree は平文で両方の変更、 HEAD は暗号文 ({x.get('reason')})")
        else:
            print("  SKIP: S12 (git-crypt が無い)")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(td, ignore_errors=True)
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
