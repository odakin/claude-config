#!/usr/bin/env python3
"""check-codex-window-placement.py — この機械の Codex アプリで開いている窓のうち、 決めたプロジェクトの下に並ばないもの・掲示板から起こしたのに登録フォルダ全体に書ける形に広がったものを名指す (読むだけ)

Why (実測): Codex の子を `<登録フォルダ>/<repo>` で起こすと、 アプリはプロジェクトの外に並べる。 起動は成功し、 進行も見えるので、
一覧を見る人のほかは気づかない。 掲示板と起動の道具 (codex-app-launch.py --app-project) は起こす時に
防ぐが、 それを通らない窓 (アプリの中から作った子・手で開いた窓) は見えない。

判定の規則・版・読み方 = lib/codex_placement.py (アプリの一覧の作り方の写しで、 公式の API ではない)。 読んでいない版のアプリでは
行にそう書く = 公式の一覧 (アプリの list_threads) と照らしてから動く。 窓は動かさない: アプリの移動の道具は、 所属の分からない窓を
断り、 所属が付くと登録フォルダ全体への書き込みが付く (実測) = 仕事が終わったら閉じ、 続きは直した起動で起こす。

広がった窓 (実測、 1 例): 掲示板が登録フォルダで起こした窓は、 その窓の repo などだけに書ける形で始まる。 アプリが窓を
開き直すとき、 前に覚えた設定の名前 (`:workspace`) を送ると、 Codex がそれを窓の作業フォルダ = 登録フォルダごと書ける形に解き直し、
以後の turn と窓の保存値 (state_5.sqlite の threads.sandbox_policy) に残った。 起こした窓だけを見る (--board の起動の控えに在る窓。
本人がアプリで開いた窓は登録フォルダ全体に書けるのが元の形なので数えない)。 名指すだけで窓は止めない。

  check-codex-window-placement.py (--project NAME | --board DIR) [--all | --surface]
    既定・--surface  外に在る窓と広がった窓だけ。 無ければ何も出さず exit 0、 在れば種類ごとに 1 行と exit 1
    --all            開いている窓の全部と判定 (広がった窓は「広」)
    --board DIR      掲示板の控えから、 その窓を起こした依頼の id を添える (広がった窓を見るのもこの控えがある時だけ)。 --project が無ければ、 その掲示板の設定 (board.json か
                     board.options.json) の codex_app_project から名前を読む (設定が無い・この機械が hosts に無いなら何も出さず exit 0)
  封じた review の sandbox (作業フォルダに REVIEW-SPEC.md が在る) は外に在るのが正しいので数えない。
  Codex の手元の記録が読めない機械 (アプリが無い・登録が無い) は、 --surface では黙って exit 0、 ほかは exit 2。
  --selftest
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import codex_placement as cp  # noqa: E402

SEALED_MARK = "REVIEW-SPEC.md"


def requests_of(board) -> dict:
    """{thread id: request id} from the board's local launch records (never posted, so only this machine's starts)."""
    board = Path(board).expanduser()
    if (board / ".local").is_dir():
        outbox = board / ".local" / "outbox"
    else:
        got = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=board,
                             capture_output=True, text=True, timeout=10)
        outbox = Path(got.stdout.strip() or os.devnull) / "board-outbox" / "root"
    out = {}
    for path in outbox.glob("*.launch.json") if outbox.is_dir() else ():
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("codex_thread"):
            out[record["codex_thread"]] = record.get("request_id") or ""
    return out


def board_project(board) -> str | None:
    """The project this machine's workers open under, as the board itself decides it."""
    board = Path(board).expanduser()
    files = [board / "board.json"] + [p for p in (board / "board.options.json",) if p.is_file()]   # the setting stands in one of the two
    cfg = next((c for c in (json.loads(p.read_text(encoding="utf-8")).get("codex_app_project") for p in files) if c), {})
    hosts = {str(h).lower().split(".")[0].replace(" ", "-") for h in cfg.get("hosts") or []}
    here = (os.environ.get("CODEX_PLACEMENT_HOST") or socket.gethostname()).lower().split(".")[0].replace(" ", "-")
    return cfg.get("name") if not hosts or here in hosts else None


def short(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def outside(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["verdict"] == "outside" and not os.path.isfile(os.path.join(r["cwd"], SEALED_MARK))]


def widened(rows: list[dict], requests: dict, home: str | None = None) -> list[dict]:
    """The windows the board started (its launch records) that are listed under the project, whose first turn could not
    write their own folder (the project folder) and whose saved permission now can. A window started before placed starts
    existed wrote the whole folder from its first turn: that is how it was made, not a widening. A saved value or a first
    turn that cannot be read is not named."""
    started = [r for r in rows if r["id"] in requests and r["verdict"] == "inside"]
    if not started:
        return []
    base = Path(home or os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        db = cp._read(base / "state_5.sqlite")
        saved = {r["id"]: db.execute("select sandbox_policy,rollout_path from threads where id=?", (r["id"],)).fetchone()
                 for r in started}
    except (LookupError, sqlite3.Error):
        return []
    out = []
    for row in started:
        got = saved.get(row["id"])
        try:
            folder, write = cp.turn_writes({"cwd": row["cwd"], "permission_profile": json.loads(got[0] or "{}")})
        except (LookupError, TypeError, ValueError, AttributeError):
            continue
        if cp.folder_writable(folder, write) and first_turn_narrow(got[1]):
            out.append(row)
    return out


def first_turn_narrow(rollout) -> bool:
    """Could the window's first turn NOT write its own folder? False when the record cannot be read."""
    try:
        with open(rollout, encoding="utf-8") as f:
            for n, text in enumerate(f):
                if n > 200:
                    return False
                rec = json.loads(text)
                if rec.get("type") == "turn_context":
                    return not cp.folder_writable(*cp.turn_writes(rec.get("payload") or {}))
    except (OSError, TypeError, ValueError, LookupError, AttributeError):
        return False
    return False


def wide_line(rows: list[dict], project: str, requests: dict) -> str:
    names = " / ".join(f"{r['id'][:8]} 「{r['name'][:30]}」 ({short(r['cwd'])}"
                       + (f"、 依頼 {requests[r['id']]}" if requests.get(r["id"]) else "") + ")" for r in rows)
    return (f"🪟 掲示板から起こした Codex の窓 {len(rows)} つが「{project}」 の登録フォルダ全体に書ける形に広がっている: {names}。"
            " 止めない = 仕事が終わっていれば締めて閉じ、 続きは掲示板から起こす (アプリが開き直した窓に起きる。"
            " 層1 conventions/codex-desktop-triage.md#window-widened-after-reopen)")


def line(rows: list[dict], project: str, requests: dict, version) -> str:
    """One line for a list read by a session; its first mark is not one that a notifier turns into a push."""
    names = " / ".join(f"{r['id'][:8]} 「{r['name'][:30]}」 ({short(r['cwd'])}"
                       + (f"、 依頼 {requests[r['id']]}" if requests.get(r["id"]) else "") + ")" for r in rows)
    note = "" if version in cp.RULE_VERSIONS else f" ⚠️ アプリ {version or '?'} の並べ方は読んでいない = 公式の一覧と照らしてから動く。"
    return (f"🪟 Codex の窓 {len(rows)} つがアプリの「{project}」 の外にある: {names}。{note}"
            " 動かさない (移すと書ける場所が広がる) = 仕事が終わっていれば締めて閉じ、 続きは掲示板から起こす")


def main(argv=None) -> int:
    if (argv if argv is not None else sys.argv[1:])[:1] == ["--selftest"]:
        return _selftest()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", help="アプリのローカルプロジェクトの名前")
    ap.add_argument("--board", help="掲示板の dir (起こした依頼の id を添える。 名前もここの設定から読める)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true")
    mode.add_argument("--surface", action="store_true")
    a = ap.parse_args(argv)
    if not a.project and not a.board:
        ap.error("--project か --board が要る")
    try:
        a.project = a.project or board_project(a.board)
    except (OSError, ValueError) as exc:
        if a.surface:
            return 0
        print(f"分からない: 掲示板の設定が読めない ({exc})", file=sys.stderr)
        return 2
    if not a.project:
        return 0
    try:
        rows = cp.open_windows(a.project)
    except LookupError as exc:
        if a.surface:
            return 0
        print(f"分からない: {exc}", file=sys.stderr)
        return 2
    version, stray = cp.app_version(), outside(rows)
    try:
        requests = requests_of(a.board) if a.board else {}
    except (OSError, subprocess.SubprocessError):
        requests = {}
    wide = widened(rows, requests)
    if a.all:
        print(f"アプリ {version or '?'}" + ("" if version in cp.RULE_VERSIONS else " (並べ方を読んでいない版)"))
        for r in rows:
            mark = {"inside": "中", "outside": "外", "unknown": "分からない"}[r["verdict"]]
            sealed = " (封じた sandbox)" if r["verdict"] == "outside" and r not in stray else ""
            spread = " 広 (登録フォルダ全体に書ける)" if r in wide else ""
            print(f"  {mark}{sealed}{spread}  {r['id'][:8]}  {short(r['cwd'])}  {r['why']}  {r['name'][:40]}")
        return 1 if stray or wide else 0
    if not stray and not wide:
        return 0
    if stray:
        print(line(stray, a.project, requests, version))
    if wide:
        print(wide_line(wide, a.project, requests))
    return 1


def _selftest() -> int:
    import tempfile
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        sealed, plain = Path(tmp, "sandbox"), Path(tmp, "repo")
        sealed.mkdir()
        plain.mkdir()
        (sealed / SEALED_MARK).write_text("x", encoding="utf-8")
        row = lambda i, cwd, v: {"id": f"01{i}aaaaaaaa", "cwd": str(cwd), "name": f"窓 {i}", "verdict": v, "why": "w"}
        rows = [row(1, plain, "outside"), row(2, sealed, "outside"), row(3, plain, "inside"), row(4, plain, "unknown")]
        stray = outside(rows)
        checks.append(("外の窓だけを名指す (封じた sandbox・中・分からない は数えない)", [r["id"] for r in stray] == ["011aaaaaaaa"]))
        board = Path(tmp, "board")
        (board / ".local" / "outbox").mkdir(parents=True)
        (board / ".local" / "outbox" / "r1.launch.json").write_text(
            json.dumps({"codex_thread": "011aaaaaaaa", "request_id": "req-1"}), encoding="utf-8")
        (board / ".local" / "outbox" / "r2.launch.json").write_text("{", encoding="utf-8")
        found = requests_of(board)
        checks.append(("起こした依頼を控えから引く (壊れた控えは飛ばす)", found == {"011aaaaaaaa": "req-1"}))
        got = []
        os.environ["CODEX_PLACEMENT_HOST"] = "fixture-mac.local"
        for cfg in ({}, {"name": "P"}, {"name": "P", "hosts": ["Fixture-Mac"]}, {"name": "P", "hosts": ["other"]}):
            (board / "board.json").write_text(json.dumps({"codex_app_project": cfg}), encoding="utf-8")
            got.append(board_project(board))
        (board / "board.json").write_text("{}", encoding="utf-8")
        (board / "board.options.json").write_text(json.dumps({"codex_app_project": {"name": "Q", "hosts": ["Fixture-Mac"]}, "later": 1}), encoding="utf-8")
        got.append(board_project(board))
        (board / "board.options.json").unlink()
        os.environ.pop("CODEX_PLACEMENT_HOST")
        checks.append(("名前を掲示板の設定から読む (設定なし・別の機械なら None、 board.options.json に在ればそこから)",
                       got == [None, "P", "P", None, "Q"]))
        known = sorted(cp.RULE_VERSIONS)[0]
        text = line(stray, "P", found, known)
        home = Path(tmp, "codex")
        home.mkdir()
        db = sqlite3.connect(home / "state_5.sqlite")
        db.execute("create table threads(id,sandbox_policy,rollout_path)")

        def policy(*write):
            return json.dumps({"file_system": {"entries": [{"access": "write", "path": {"type": "path", "path": str(w)}}
                                                           for w in write]
                                                          + [{"access": "read", "path": {"type": "special", "value": {"kind": "root"}}}]}})
        top = Path(tmp, "top")
        top.mkdir()
        def rollout(tid, *write):
            path = Path(tmp, f"{tid}.jsonl")
            ctx = {"cwd": str(top), "permission_profile": json.loads(policy(*write))}
            path.write_text(json.dumps({"type": "session_meta", "payload": {}}) + "\n"
                            + json.dumps({"type": "turn_context", "payload": ctx}) + "\n", encoding="utf-8")
            return str(path)
        for tid, pol, first in (("w1", policy(plain, top), rollout("w1", plain)), ("w2", policy(plain), rollout("w2", plain)),
                                ("w3", policy(plain, top), rollout("w3", plain)), ("w4", "{", rollout("w4", plain)),
                                ("w5", policy(plain, top), rollout("w5", plain)),
                                ("w6", policy(plain, top), rollout("w6", plain, top)),
                                ("w7", policy(plain, top), str(Path(tmp, "gone.jsonl")))):
            db.execute("insert into threads values(?,?,?)", (tid, pol, first))
        db.commit()
        db.close()
        win = lambda i, v="inside": {"id": i, "cwd": str(top), "name": f"窓 {i}", "verdict": v, "why": "w"}
        started = {"w1": "req-w1", "w2": "req-w2", "w4": "req-w4", "w5": "req-w5", "w6": "req-w6", "w7": "req-w7"}
        got = widened([win("w1"), win("w2"), win("w3"), win("w4"), win("w5", "outside"), win("w6"), win("w7")],
                      started, str(home))
        checks.append(("広がった窓: 起こした窓で、 最初の turn は狭く今は登録フォルダに書けるものだけ (狭い・本人の窓・読めない保存値・"
                       "外の窓・最初から広い窓・最初の turn が読めない窓は数えない)", [r["id"] for r in got] == ["w1"]))
        checks.append(("広がった窓: 控えが無ければ見ない、 記録が読めなければ名指さない",
                       widened([win("w1")], {}, str(home)) == [] and widened([win("w1")], started, str(Path(tmp, "none"))) == []))
        wide_text = wide_line(got, "P", started)
        checks.append(("広がった窓の 1 行に id・題・依頼・止めない", all(w in wide_text for w in ("w1", "窓 w1", "依頼 req-w1", "止めない"))
                       and "\n" not in wide_text))
        checks.append(("1 行に窓の id・題・依頼・表示先", all(w in text for w in ("011aaaaa", "窓 1", "依頼 req-1", "「P」 の外")) and "\n" not in text))
        checks.append(("読んだ版なら断り書きを付けない", "読んでいない" not in text))
        checks.append(("読んでいない版なら断り書きを付ける", "読んでいない" in line(stray, "P", {}, "99.1")))
        real, real_wide = cp.open_windows, widened
        out = []
        for value, args, want in ((rows, [], 1), (rows[1:], [], 0), (rows[1:], ["--all"], 0), (rows, ["--all"], 1),
                                  (LookupError("x"), ["--surface"], 0), (LookupError("x"), [], 2)):
            def fake(project, value=value):
                if isinstance(value, Exception):
                    raise value
                return value
            cp.open_windows = fake
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                rc = main(["--project", "P", *args])
            out.append((rc == want, bool(buf.getvalue()) == (want == 1 or "--all" in args)))
        globals()["widened"] = lambda rows, requests, home=None: [rows[2]] if requests else []
        cp.open_windows = lambda project: rows
        (board / "board.json").write_text(json.dumps({"codex_app_project": {"name": "P"}}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc_wide = main(["--board", str(board), "--surface"])
        cp.open_windows = lambda project: rows[1:]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc_none = main(["--project", "P", "--surface"])
        globals()["widened"] = real_wide
        cp.open_windows = real
        checks.append(("広がった窓だけでも 1 行と exit 1 (外の窓の行と別に)、 控えの無い --project では見ない",
                       rc_wide == 1 and "広がっている" in buf.getvalue() and "外にある" in buf.getvalue() and rc_none == 0))
        checks.append(("終了値: 外がある = 1、 無い = 0、 読めない = 2 (--surface は黙って 0)", all(x for x, _ in out)))
        checks.append(("無いときは何も出さない", all(y for _, y in out)))
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    failed = [n for n, ok in checks if not ok]
    print(f"check-codex-window-placement selftest: {len(checks) - len(failed)}/{len(checks)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
