#!/usr/bin/env python3
"""check-codex-window-placement.py — この機械の Codex アプリで開いている窓のうち、 決めたプロジェクトの下に並ばないものを名指す (読むだけ)

Why (実測): Codex の子を `<登録フォルダ>/<repo>` で起こすと、 アプリはプロジェクトの外に並べる。 起動は成功し、 進行も見えるので、
一覧を見る人のほかは気づかない。 掲示板と起動の道具 (codex-app-launch.py --app-project) は起こす時に
防ぐが、 それを通らない窓 (アプリの中から作った子・手で開いた窓) は見えない。

判定の規則・版・読み方 = lib/codex_placement.py (アプリの一覧の作り方の写しで、 公式の API ではない)。 読んでいない版のアプリでは
行にそう書く = 公式の一覧 (アプリの list_threads) と照らしてから動く。 窓は動かさない: アプリの移動の道具は、 所属の分からない窓を
断り、 所属が付くと登録フォルダ全体への書き込みが付く (実測) = 仕事が終わったら閉じ、 続きは直した起動で起こす。

  check-codex-window-placement.py (--project NAME | --board DIR) [--all | --surface]
    既定・--surface  外に在る窓だけ。 無ければ何も出さず exit 0、 在れば 1 行と exit 1
    --all            開いている窓の全部と判定
    --board DIR      掲示板の控えから、 その窓を起こした依頼の id を添える。 --project が無ければ、 その掲示板の設定 (board.json か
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
    if a.all:
        print(f"アプリ {version or '?'}" + ("" if version in cp.RULE_VERSIONS else " (並べ方を読んでいない版)"))
        for r in rows:
            mark = {"inside": "中", "outside": "外", "unknown": "分からない"}[r["verdict"]]
            sealed = " (封じた sandbox)" if r["verdict"] == "outside" and r not in stray else ""
            print(f"  {mark}{sealed}  {r['id'][:8]}  {short(r['cwd'])}  {r['why']}  {r['name'][:40]}")
        return 1 if stray else 0
    if not stray:
        return 0
    try:
        requests = requests_of(a.board) if a.board else {}
    except (OSError, subprocess.SubprocessError):
        requests = {}
    print(line(stray, a.project, requests, version))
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
        checks.append(("1 行に窓の id・題・依頼・表示先", all(w in text for w in ("011aaaaa", "窓 1", "依頼 req-1", "「P」 の外")) and "\n" not in text))
        checks.append(("読んだ版なら断り書きを付けない", "読んでいない" not in text))
        checks.append(("読んでいない版なら断り書きを付ける", "読んでいない" in line(stray, "P", {}, "99.1")))
        real = cp.open_windows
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
        cp.open_windows = real
        checks.append(("終了値: 外がある = 1、 無い = 0、 読めない = 2 (--surface は黙って 0)", all(x for x, _ in out)))
        checks.append(("無いときは何も出さない", all(y for _, y in out)))
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    failed = [n for n, ok in checks if not ok]
    print(f"check-codex-window-placement selftest: {len(checks) - len(failed)}/{len(checks)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
