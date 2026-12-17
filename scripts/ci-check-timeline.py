#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ci-check-timeline.py — 長く赤い GitHub Actions の回の log を全部読み、 落ちた検査ごとに「最初に落ちた回・最後に落ちた回・何回か・続けてか」 を 1 行ずつ出す (1 本の赤の上に別の原因の赤が積もっているときに、 原因を 1 つずつ分ける)。 打ち切りの回の数と、 検査ごとの所要時間・job に分けたときの見積もりも出す。 --selftest 内蔵

ci-red-streak.py との分担: あちらは赤の起点の 1 回と、 それを持ち込んだ commit を名指す。 赤が続く間に別の検査が落ち始めても、
起点は動かないので見えない。 こちらは全部の回を読んで検査ごとの線を引く。 規約 = conventions/debugging-discipline.md#red-hides-new-reds。

対象の log の形: 1 本の集計の script (run-all-checks のような runner) が、 検査の始まりに `── <検査の名>` を、 終わりに集計の行
(`run-all-checks: PASS=… FAIL=…`) と、 その後に `  ✗ <落ちた検査の名>` を並べる形。 ほかの形は --label-re / --summary-re / --fail-re。

使い方:
  ci-check-timeline.py --repo OWNER/REPO [--workflow checks.yml] [--branch main] [--limit 100] [--cache DIR]
      回の結果の数 (打ち切り = cancelled も数える) と、 落ちた検査ごとの行。 log は --cache (既定 = 一時 dir) に置き、 在れば取り直さない
  ci-check-timeline.py --repo OWNER/REPO --timings RUN_ID [--top 20] [--shards 3]
      その回の検査ごとの所要秒 (次の検査の始まりまで) の上位。 --shards N = 宣言の順の番号を N で割って job に分けたときの、 job ごとの秒
  ci-check-timeline.py --selftest

読み方:
  - 打ち切りの回には集計の行が無い = 落ちた検査の名が出ない。 その数は別に出す (多ければ、 先に時間の上限を疑う)
  - 新しい打ち切り 5 回は log も読み、 検査に届いていたか (最後に始まった検査)・準備の段で止まっていたか (そのとき動いていた段) を出す。
    後者は検査の速さと関係が無い (外からの取得の詰まりなど) = その段だけに短い上限と取り直しを付ける
  - 終わった回の所要時間の中央値は、 上限より短く済んだ回だけの中央値 (打ち切りの回が入らない分、 実際より短い)
  - 「とびとび」 = 間に通った回がある = いつも落ちる検査とは別の原因 (順序・時刻・負荷) を疑う
  - 所要秒は runner の速さで 2 割ほど揺れる (実測) = 前後を比べるなら、 変えていない検査の合計も並べる

exit: 0 = 出した / 2 = gh か引数の失敗 (取れなかった log が在れば件数を出す)
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

LABEL_RE = r"^── (.+)$"
SUMMARY_RE = r"run-all-checks.*: PASS=\d+ FAIL=\d+"
FAIL_RE = r"^\s+✗ (.+)$"
STAMP = re.compile(r"^\ufeff?(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z ?(.*)$")
TRIES, TIMEOUT, WORKERS = 4, 150, 5


def gh(args: list[str]) -> bytes | None:
    for _ in range(TRIES):
        try:
            r = subprocess.run(["gh", "api", *args], capture_output=True, timeout=TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0 and r.stdout:
            return r.stdout
    return None


def job_logs(blob: bytes) -> list[list[tuple[float | None, str]]]:
    """zip の中の job ごとの log (top の `<N>_<job>.txt`) = [(時刻の秒, 行), …] の list。"""
    out = []
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for n in sorted(z.namelist()):
            if not re.match(r"^\d+_[^/]*\.txt$", n):
                continue
            rows = []
            for ln in z.read(n).decode("utf-8", "replace").splitlines():
                m = STAMP.match(ln)
                rows.append((datetime.fromisoformat(m[1]).timestamp() + float(m[2] or 0), m[3]) if m else (None, ln))
            out.append(rows)
    return out


def parse(blob: bytes, label_re=LABEL_RE, summary_re=SUMMARY_RE, fail_re=FAIL_RE) -> dict:
    """{"fails": 落ちた検査の名, "summaries": 集計の行の数, "timings": [(秒, 名)…] 宣言の順}。"""
    lab, summ, fail = re.compile(label_re), re.compile(summary_re), re.compile(fail_re)
    fails, n_sum, timings = [], 0, []
    for rows in job_logs(blob):
        marks, after, end = [], False, None
        for t, s in rows:
            if t is not None:
                end = t
            if summ.search(s):
                after, n_sum = True, n_sum + 1
                if t is not None:
                    marks.append((t, None))
            elif after:
                m = fail.match(s)
                if m and m[1] not in fails:
                    fails.append(m[1])
            else:
                m = lab.match(s)
                if m and t is not None:
                    marks.append((t, m[1]))
        if marks and marks[-1][1] is not None and end is not None:
            marks.append((end, None))
        timings += [(marks[i + 1][0] - t, n) for i, (t, n) in enumerate(marks[:-1]) if n is not None]
    return {"fails": fails, "summaries": n_sum, "timings": timings}


def where_cut(blob: bytes, label_re=LABEL_RE, summary_re=SUMMARY_RE) -> list[str]:
    """打ち切られた回の job のうち、 集計の行に届かなかったものが、 どこで止まっていたか。"""
    lab, summ, out = re.compile(label_re), re.compile(summary_re), []
    for rows in job_logs(blob):
        if any(summ.search(s) for _, s in rows):
            continue
        checks = [m[1] for _, s in rows for m in [lab.match(s)] if m]
        steps = [s[len("##[group]Run "):] for _, s in rows if s.startswith("##[group]Run ")]
        out.append(f"検査 {len(checks)} 件目の途中 ({checks[-1]})" if checks else f"検査に届かず、 準備の段で ({steps[-1] if steps else '?'})")
    return out


def timeline(runs: list[tuple[str, list[str]]]) -> list[dict]:
    """runs = [(回の札, 落ちた検査)…] 古い順 → 検査ごとの {"check", "n", "first", "last", "gaps"} (落ち始めの順)。"""
    seen: dict[str, list[int]] = {}
    for i, (_, fails) in enumerate(runs):
        for f in fails:
            seen.setdefault(f, []).append(i)
    return [{"check": f, "n": len(ii), "first": runs[ii[0]][0], "last": runs[ii[-1]][0], "gaps": ii[-1] - ii[0] + 1 - len(ii)}
            for f, ii in sorted(seen.items(), key=lambda kv: (kv[1][0], kv[0]))]


def shard_seconds(timings: list[tuple[float, str]], n: int) -> list[float]:
    out = [0.0] * n
    for i, (sec, _) in enumerate(timings):
        out[i % n] += sec
    return out


def list_runs(repo: str, workflow: str, branch: str, limit: int) -> list[dict] | None:
    runs: list[dict] = []
    for page in range(1, (limit - 1) // 100 + 2):
        raw = gh([f"repos/{repo}/actions/workflows/{workflow}/runs?branch={branch}&per_page=100&page={page}"])
        if raw is None:
            return None
        got = json.loads(raw)["workflow_runs"]
        runs += got
        if len(got) < 100:
            break
    # 終わった回だけにするのは手元で。 API に status=completed を渡すと、 終わっている回の一部が一覧から抜ける (実測)
    uniq = {r["id"]: r for r in runs if r["status"] == "completed"}
    return sorted(uniq.values(), key=lambda r: r["run_started_at"])[-limit:]


def fetch(repo: str, run_id: int, cache: Path) -> bytes | None:
    f = cache / repo.replace("/", "__") / f"{run_id}.zip"
    if f.is_file() and f.stat().st_size:
        return f.read_bytes()
    raw = gh([f"repos/{repo}/actions/runs/{run_id}/logs"])
    if raw is not None:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(raw)
    return raw


def minutes(r: dict) -> float:
    a, b = (datetime.fromisoformat(r[k].replace("Z", "+00:00")) for k in ("run_started_at", "updated_at"))
    return (b - a).total_seconds() / 60


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo")
    ap.add_argument("--workflow", default="checks.yml")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--timings", type=int, metavar="RUN_ID")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--shards", type=int, default=0)
    ap.add_argument("--label-re", default=LABEL_RE)
    ap.add_argument("--summary-re", default=SUMMARY_RE)
    ap.add_argument("--fail-re", default=FAIL_RE)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.repo:
        ap.error("--repo OWNER/REPO が要る")
    cache = a.cache or Path(tempfile.gettempdir()) / "ci-check-timeline"
    res = (a.label_re, a.summary_re, a.fail_re)

    if a.timings:
        raw = fetch(a.repo, a.timings, cache)
        if raw is None:
            print(f"log を取れない: {a.repo} の run {a.timings}", file=sys.stderr)
            return 2
        tm = parse(raw, *res)["timings"]
        print(f"run {a.timings}: 検査 {len(tm)} 件、 合計 {sum(s for s, _ in tm):.0f} 秒")
        for sec, name in sorted(tm, reverse=True)[:a.top]:
            print(f"  {sec:7.1f}  {name}")
        if a.shards > 1:
            print(f"  宣言の順に {a.shards} 本へ分けた見積もり (秒、 準備は別): " + " / ".join(f"{x:.0f}" for x in shard_seconds(tm, a.shards)))
        return 0

    runs = list_runs(a.repo, a.workflow, a.branch, a.limit)
    if runs is None:
        print(f"回の一覧を取れない: {a.repo} {a.workflow}", file=sys.stderr)
        return 2
    if not runs:
        print("終わった回が無い")
        return 0
    count = collections.Counter(r["conclusion"] for r in runs)
    print(f"{a.repo} {a.workflow}: {len(runs)} 回 ({runs[0]['run_started_at'][:16]} 〜 {runs[-1]['run_started_at'][:16]} UTC) = "
          + "、 ".join(f"{k} {v}" for k, v in count.most_common()))
    done = sorted(minutes(r) for r in runs if r["conclusion"] in ("success", "failure"))
    cut = [minutes(r) for r in runs if r["conclusion"] in ("cancelled", "timed_out")]
    if done:
        print(f"  終わった回の所要: 中央値 {done[len(done) // 2]:.1f} 分・最長 {done[-1]:.1f} 分"
              + (f" / 打ち切り {len(cut)} 回 (最長 {max(cut):.1f} 分) = 落ちた検査の名は出ていない" if cut else ""))
    for r in [r for r in runs if r["conclusion"] in ("cancelled", "timed_out")][-5:]:
        b = fetch(a.repo, r["id"], cache)
        for w in (where_cut(b, a.label_re, a.summary_re) if b else ["log を取れない"]):
            print(f"    打ち切り {r['run_started_at'][:16]} {r['head_sha'][:8]}: {w[:150]}")
    want = [r for r in runs if r["conclusion"] in ("success", "failure")]
    with ThreadPoolExecutor(WORKERS) as ex:
        blobs = list(ex.map(lambda r: fetch(a.repo, r["id"], cache), want))
    rows, no_name = [], []
    for r, b in zip(want, blobs):
        if b is None:
            continue
        p = parse(b, *res)
        tag = f"{r['run_started_at'][:16]} {r['head_sha'][:8]}"
        rows.append((tag, p["fails"]))
        if r["conclusion"] == "failure" and not p["fails"]:
            no_name.append(f"{tag} (run {r['id']})")
    missing = sum(b is None for b in blobs)
    print(f"  読んだ log {len(rows)} 回" + (f" / 取れなかった log {missing} 回" if missing else ""))
    for t in timeline(rows):
        kind = f"とびとび (間に通った回 {t['gaps']})" if t["gaps"] else ("1 回だけ" if t["n"] == 1 else "続けて")
        print(f"  ✗ {t['check']}\n      {t['n']} 回・{kind}: {t['first']} → {t['last']}")
    for x in no_name:
        print(f"  ? 失敗したのに落ちた検査の名が無い = 検査の前の段か、 log の形が違う: {x}")
    return 0


def selftest() -> int:
    ok = True

    def expect(label: str, cond: bool) -> None:
        nonlocal ok
        print(("  PASS: " if cond else "  FAIL: ") + label)
        ok = ok and cond

    def blob(*jobs: list[tuple[int, str]]) -> bytes:
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for i, job in enumerate(jobs):
                z.writestr(f"{i}_checks.txt", "\n".join(f"2026-01-01T00:{s // 60:02d}:{s % 60:02d}.5000000Z {t}" for s, t in job))
            z.writestr("checks/1_step.txt", "── この段の写しは数えない")
        return b.getvalue()

    one = blob([(0, "── a"), (10, "  ✗ 検査の中の行 (集計の前)"), (12, "── b"), (70, " run-all-checks (x): PASS=1 FAIL=1"), (70, ""), (70, "  ✗ b"), (99, "後始末")])
    p = parse(one)
    expect("集計の行の後の ✗ だけを落ちた検査と読む", p["fails"] == ["b"] and p["summaries"] == 1)
    expect("所要秒 = 次の検査の始まりまで、 最後の検査は集計の行まで (後始末を足さない)", [(round(s), n) for s, n in p["timings"]] == [(12, "a"), (58, "b")])
    cut = parse(blob([(0, "── a"), (5, "── b"), (900, "##[error]The operation was canceled.")]))
    expect("打ち切りの log = 落ちた検査の名が無い、 集計の行も無い", cut["fails"] == [] and cut["summaries"] == 0)
    expect("打ち切りの回は、 最後に始まった検査を言う", where_cut(blob([(0, "── a"), (5, "── b"), (900, "##[error]The operation was canceled.")])) == ["検査 2 件目の途中 (b)"])
    stuck = blob([(0, "##[group]Run checkout"), (3, "##[group]Run apt-get install x"), (912, "##[error]The operation was canceled.")],
                 [(0, "── a"), (3, "run-all-checks: PASS=1 FAIL=0")])
    expect("検査に届かなかった job は準備の段の名を言い、 終わった job は並べない", where_cut(stuck) == ["検査に届かず、 準備の段で (apt-get install x)"])
    two = parse(blob([(0, "── a"), (3, "run-all-checks: PASS=1 FAIL=0")], [(0, "── c"), (4, "run-all-checks: PASS=0 FAIL=1"), (4, "  ✗ c")]))
    expect("job が複数の回は、 全部の job の分を合わせる", two["fails"] == ["c"] and two["summaries"] == 2 and len(two["timings"]) == 2)
    tl = timeline([("r1", ["x"]), ("r2", ["x", "y"]), ("r3", ["x"]), ("r4", ["x", "y", "z"])])
    expect("検査ごとに最初・最後・回数を出す (落ち始めの順)", [(t["check"], t["n"], t["first"], t["last"]) for t in tl]
           == [("x", 4, "r1", "r4"), ("y", 2, "r2", "r4"), ("z", 1, "r4", "r4")])
    expect("間に通った回がある検査は、 続けて落ちている検査と分かる", [t["gaps"] for t in tl] == [0, 1, 0])
    expect("job に分けた見積もり = 宣言の順の番号で配る", shard_seconds([(5, "a"), (1, "b"), (2, "c")], 2) == [7, 1])
    expect("ほかの形の log は印を渡して読む", parse(blob([(0, "== t1"), (2, "TOTAL 1 failed"), (2, "  - t1")]), r"^== (.+)$", r"^TOTAL", r"^\s+- (.+)$")["fails"] == ["t1"])
    print("ci-check-timeline selftest: " + ("ALL PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
