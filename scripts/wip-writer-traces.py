#!/usr/bin/env python3
"""wip-writer-traces.py — 会話記録に跡の無い未 commit の変更を、 どの道具が書いたかを時刻の跡で絞る (読むだけ)。

使う場面: `search-agent-transcripts.py` で未 commit の変更の固有の語を引いても、 この機械のどの session の記録にも出ない時。
クラウド側の agent がこの機械の実行の口 (アプリの remote executor) を通して書くと、 file は変わるのに手元の会話記録は残らない。
それでも道具は走るたびに一時 dir などの跡を残すので、 「書いた時刻のすぐ前に跡が在るか」 を全部の file で数え、 でたらめな時刻なら
何割当たるか (偶然の割合) と並べる。 手順と読み方 = conventions/multi-session-coordination.md#writer-without-transcript。

使い方:
  wip-writer-traces.py --root ~/Claude --since 2030-01-06            # 直下の全 repo の未 commit を照らす
  wip-writer-traces.py --repo ~/Claude/x --since 2030-01-06          # repo を名指し (繰り返せる)
  wip-writer-traces.py … --control-day 2030-01-04                    # 対照 = 手元の窓が動いた日の跡が、 窓の動きと重なる割合
  wip-writer-traces.py --selftest
  --marks-dir DIR / --marks-regex RE   跡の置き場と名前の形 (既定 = 利用者の一時 dir の `.tmpXXXXXX` = Codex の CLI が走ると残る空の dir)
  --window MIN                         跡をこの分数以内なら「当たり」 と数える (既定 3)
  --sessions DIR                       手元の会話記録 (各行に "timestamp" を持つ jsonl) の dir (繰り返せる。 既定 = ~/.codex の 2 つ)

出力: file ごとの行 (書いた時刻・一番近い跡までの分・その時刻に手元の窓が動いていたか) と、 当たりの数・偶然の割合・対照。
終了値 0 = 出した / 2 = 使い方の誤り・跡が 1 つも無い (跡の無い機械で「当たり 0」 を書き手の否定に読まない)。

⚠️ 当たるのは「その道具が走った」 までで、 どの agent・どの会話かは分からない。 手元の窓が動いていない時刻に当たりが揃えば、 残る候補は
   手元に記録を残さない口だけ = 消去の結論なので、 書き手のアプリの履歴か本人に確かめてから断定する。
⚠️ 更新時刻は git の操作 (別の窓の commit・checkout) でも付け直る = 1 つだけずれる file は、 同じ時刻の commit を見る。
"""
from __future__ import annotations

import argparse
import bisect
import glob
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REGEX = r"\.tmp[A-Za-z0-9]{6}"
STAMP = re.compile(r'"timestamp":\s*"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)')


def born(path) -> float:
    st = os.lstat(path)
    return min(getattr(st, "st_birthtime", st.st_mtime), st.st_mtime)


def user_tmp() -> str:
    try:
        r = subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except OSError:
        pass
    return tempfile.gettempdir()


def marks(d, regex) -> list:
    rx = re.compile(regex)
    out = []
    for n in os.listdir(d):
        if rx.fullmatch(n):
            try:
                out.append(born(os.path.join(d, n)))
            except OSError:
                pass
    return sorted(out)


def activity(dirs, since) -> list:
    out = []
    for d in dirs:
        for f in glob.glob(os.path.join(os.path.expanduser(d), "**", "*.jsonl"), recursive=True):
            try:
                if os.stat(f).st_mtime < since:
                    continue
                with open(f, errors="replace") as fh:
                    for line in fh:
                        m = STAMP.search(line[:400])
                        if m:
                            out.append(datetime.strptime(m[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
            except OSError:
                pass
    return sorted(out)


def nearest(ts, t):
    """一番近い跡までの秒 (負 = 書いた時刻より前)。 跡が無ければ None。"""
    if not ts:
        return None
    i = bisect.bisect_left(ts, t)
    return min((x - t for x in ts[max(0, i - 1):i + 1]), key=abs)


def within(ts, t, before, after) -> bool:
    i = bisect.bisect_left(ts, t - before)
    return i < len(ts) and ts[i] <= t + after


def chance(ts, a, b, window) -> float:
    """[a, b] のでたらめな時刻が、 跡から window 秒以内に入る割合 (区間の和の長さ / 全体)。"""
    if b <= a:
        return 0.0
    cov, end = 0.0, a
    for x in ts:
        lo, hi = max(x - window, end), min(x + window, b)
        if hi > lo:
            cov += hi - lo
            end = hi
    return cov / (b - a)


def changed(repo) -> list:
    r = subprocess.run(["git", "-C", str(repo), "status", "--porcelain=v1", "-z", "-uall", "--no-renames"], capture_output=True)
    if r.returncode != 0:
        return []
    out = []
    for e in r.stdout.decode("utf-8", "replace").split("\0"):
        if len(e) > 3 and (Path(repo) / e[3:]).is_file():
            out.append((e[:2], e[3:]))
    return out


def day(s) -> float:
    return time.mktime(time.strptime(s, "%Y-%m-%d"))


def report(repos, since, ts, act, window, control=None, now=None) -> dict:
    now = time.time() if now is None else now
    rows = []
    for repo in repos:
        for st, p in changed(repo):
            m = os.stat(Path(repo) / p).st_mtime
            if m < since:
                continue
            g = nearest(ts, m)
            rows.append({"repo": Path(repo).name, "st": st, "path": p, "mtime": m, "gap": g,
                         "hit": g is not None and abs(g) <= window, "local": within(act, m, 600, 120)})
    res = {"rows": rows, "hits": sum(r["hit"] for r in rows), "local": sum(r["local"] for r in rows),
           "chance": chance([x for x in ts if since - window <= x <= now + window], since, now, window)}
    if control is not None:
        c = [x for x in ts if control <= x < control + 86400]
        res["control"] = (sum(within(act, x, 120, 120) for x in c), len(c))
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root")
    ap.add_argument("--repo", action="append", default=[])
    ap.add_argument("--since")
    ap.add_argument("--marks-dir")
    ap.add_argument("--marks-regex", default=DEFAULT_REGEX)
    ap.add_argument("--window", type=float, default=3.0)
    ap.add_argument("--sessions", action="append")
    ap.add_argument("--control-day")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.since or not (a.root or a.repo):
        ap.error("--since と、 --root か --repo が要る")
    repos = [Path(os.path.expanduser(r)) for r in a.repo]
    if a.root:
        root = Path(os.path.expanduser(a.root))
        repos += sorted(d for d in root.iterdir() if (d / ".git").exists())
    ts = marks(a.marks_dir or user_tmp(), a.marks_regex)
    if not ts:
        print("跡が 1 つも無い (置き場か名前の形が違う) = 書き手については何も言えない", file=sys.stderr)
        return 2
    since = day(a.since)
    ctl = day(a.control_day) if a.control_day else None
    act = activity(a.sessions or ["~/.codex/sessions", "~/.codex/archived_sessions"], min(since, ctl or since))
    res = report(repos, since, ts, act, a.window * 60, ctl)
    for r in sorted(res["rows"], key=lambda r: r["mtime"]):
        gap = "跡なし" if r["gap"] is None else f"{r['gap'] / 60:+.1f} 分"
        print(f"{time.strftime('%m-%d %H:%M:%S', time.localtime(r['mtime']))}  {'○' if r['hit'] else '×'} {gap:>9}  "
              f"手元の窓{'あり' if r['local'] else 'なし'}  {r['repo']} {r['st']} {r['path']}")
    n = len(res["rows"])
    print(f"当たり {res['hits']} / {n} ({a.window:g} 分以内)、 でたらめな時刻が当たる割合 {res['chance']:.3f}、 "
          f"手元の窓が動いていた {res['local']} / {n}")
    if "control" in res:
        print(f"対照 {a.control_day}: 跡 {res['control'][1]} のうち、 手元の窓の動きの前後 2 分に入るもの {res['control'][0]}")
    return 0


def selftest() -> int:
    bad = []

    def check(c, label):
        print(("ok   " if c else "FAIL ") + label)
        if not c:
            bad.append(label)

    check(nearest([], 5) is None, "跡が無ければ None (0 分と読まない)")
    check(nearest([100, 200], 130) == -30 and nearest([100, 200], 190) == 10, "前と後の近い方を符号つきで返す")
    check(abs(chance([50], 0, 100, 10) - 0.2) < 1e-9, "偶然の割合 = 区間の長さ")
    check(abs(chance([50, 55], 0, 100, 10) - 0.25) < 1e-9, "重なる区間を二重に数えない")
    check(abs(chance([0, 100], 0, 100, 10) - 0.2) < 1e-9, "端からはみ出した分を数えない")
    check(within([100], 150, 60, 0) and not within([100], 170, 60, 0) and not within([100], 90, 5, 5), "手元の窓の前後の幅")
    with tempfile.TemporaryDirectory() as td:
        repo, md, sd = Path(td) / "r", Path(td) / "m", Path(td) / "s"
        for d in (repo, md, sd):
            d.mkdir()
        g = lambda *x: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *x],
                                      capture_output=True, check=True)
        g("init", "-q", "-b", "main")
        (repo / "a.md").write_text("1\n")
        g("add", "a.md")
        g("commit", "-q", "-m", "x")
        t0 = day("2030-01-06") + 3600
        (repo / "a.md").write_text("2\n")
        (repo / "日本 語.md").write_text("n\n")
        (repo / "old.md").write_text("o\n")
        os.utime(repo / "a.md", (t0, t0))
        os.utime(repo / "日本 語.md", (t0 + 7200, t0 + 7200))
        os.utime(repo / "old.md", (t0 - 9e6, t0 - 9e6))
        ts = [t0 - 60]
        res = report([repo], day("2030-01-06"), ts, [t0 + 7200 - 30], 180, control=day("2030-01-06"), now=t0 + 86400)
        by = {r["path"]: r for r in res["rows"]}
        check(set(by) == {"a.md", "日本 語.md"}, "変更と未追跡を拾い、 since より古い物は外す (空白と日本語の path)")
        check(by["a.md"]["hit"] and not by["日本 語.md"]["hit"], "跡の近くだけが当たり")
        check(by["日本 語.md"]["local"] and not by["a.md"]["local"], "手元の窓の動きを file ごとに見る")
        check(res["control"] == (0, 1), "対照は、 窓の動きと重ならない跡を数えない")
        (md / ".tmpAbC123").mkdir()
        (md / ".tmpAbC1234").mkdir()
        (md / "tmpAbC123").mkdir()
        check(len(marks(md, DEFAULT_REGEX)) == 1, "跡は名前の全体の一致だけ")
        (sd / "x.jsonl").write_text('{"timestamp":"2030-01-05T16:00:00.000Z","a":1}\nこわれた行\n')
        check(activity([str(sd)], 0) == [datetime(2030, 1, 5, 16, tzinfo=timezone.utc).timestamp()], "会話記録の時刻を UTC で読む")
        e = Path(td) / "empty"
        e.mkdir()
        rc = main(["--repo", str(repo), "--since", "2030-01-06", "--marks-dir", str(e), "--sessions", str(sd)])
        check(rc == 2, "跡の無い置き場は終了値 2 (当たり 0 と書かない)")
    print("FAILED: " + ", ".join(bad) if bad else "all ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
