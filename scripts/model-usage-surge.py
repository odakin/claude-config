#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""model-usage-surge.py — ある model (既定 fable) の直近 24 時間の使用量が、 前の 7 日の 1 日の平均の何倍かを会話記録から数え、 越えたら「どの窓が、 だれの便で」 を 1 行で知らせる (止めない)。

用途: 値段の高い model の窓は、 ほかの窓の便で起こされるたびに長い会話を読み直す。 1 通ずつは軽く見えるので、 1 日で何日分も
使ったことに、 使用枠が尽きるまで誰も気づかない (実測)。 1 時間に 1 回ほど回し、 出た 1 行を、 便を出している側の窓が読む。
script を書いた・file を直したことでは鳴らさない (仕事の中身は見ない、 量だけ)。

数え方:
  - 重み = 応答ごとに、 その model の定価の比で入力 token に換算 (scripts/lib/token_prices.py)。 単位 = 100 万 token
  - 「だれの便で」 = その応答の番を始めた user の行の origin (別の窓の便 = その窓の名、 本人、 背景の作業の終わり)。
    subagent の記録は、 親の窓の「子の agent」。 圧縮の続き・画面の操作の行では変えない
  - 同じ応答 (message.id) は 1 回だけ、 最も早い時刻で (分岐・再開で写された記録を二重に数えない)
  - 鳴る条件 = 直近 24 時間 ≥ --factor (既定 3) × 前の 7 日の 1 日の平均、 かつ ≥ --floor (既定 25。 使わない日が続いた後は、
    普通に忙しい 1 日でも何倍にも見える = 実測で 22 の日が 3 倍を越えた)
  - 同じ山で繰り返し鳴らさない: 前に知らせてから 24 時間たつか、 その時の 2 倍に増えるまで黙る
  - 前の 7 日の記録がそろっていない (数え始めが 7 日より後) ときも、 在る記録で数える = 平均は低めに出る

読み方は前回の続きだけ (state に file ごとの読んだ位置と、 9 日分の行を持つ)。 初回だけ 9 日分を全部読む。 書くのは state だけ。

usage:
  model-usage-surge.py                      # 数えて、 鳴れば 1 行 (終了値 0)、 鳴らなければ何も出さず 1
  model-usage-surge.py --status             # 鳴る・鳴らないに依らず今の数を出す (知らせた印は付けない)
  model-usage-surge.py --replay 2026-01-02T00:00:00Z 2026-01-05T00:00:00Z   # 過去の 1 時間ごとに回していたら、 いつ鳴ったか
  model-usage-surge.py --selftest
  共通: --model <名の一部>  --factor N  --floor N  --state <file>  --config-dir <dir> (繰り返し可)  --now <UTC>
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import json
import os
import re
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import claude_config_dirs as _ccd  # noqa: E402
import time_bound as _tb  # noqa: E402
import token_prices as _tp  # noqa: E402

DAY = 24
BASE_DAYS = 7
KEEP_HOURS = (BASE_DAYS + 2) * DAY
RETELL = 2.0
OWNER, TASK, HOOK, CHILD, UNKNOWN = "本人", "背景の作業の終わり", "返事の検査", "子の agent", "不明"
_NAME = re.compile(r'<cross-session-message[^>]*\bfrom-name="([^"]*)"')


def _hour(ts: str) -> int:
    """Hours since the epoch of a transcript timestamp (UTC), or -1."""
    try:
        return int(dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() // 3600)
    except ValueError:
        return -1


def starter(d: dict) -> str:
    """Who began the turn this user row opens: another window's name, the owner, a background task, a hook; '' = not a start."""
    content = (d.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        content = " ".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    text = str(content or "")
    origin = d.get("origin") if isinstance(d.get("origin"), dict) else {}
    kind = origin.get("kind")
    if kind == "peer" or "<cross-session-message" in text[:400]:
        m = _NAME.search(text)
        return (m.group(1) if m else str(origin.get("name") or "")) or "別の窓"
    if kind == "task-notification":
        return TASK
    if kind == "human":
        return OWNER
    if text.startswith("Stop hook feedback"):
        return HOOK
    return ""


def scan(dirs, state: dict, model_sub: str, since_hour: int) -> None:
    """Read what the transcripts gained since the last call into state['rows'] = {message id: [hour, session, starter, weight, model]}."""
    files, rows = state.setdefault("files", {}), state.setdefault("rows", {})
    marker = model_sub.encode()
    alive = set()
    for root in dirs:
        for path in glob.glob(os.path.join(root, "projects", "**", "*.jsonl"), recursive=True):
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_mtime < since_hour * 3600:
                continue
            alive.add(path)
            pos, who = files.get(path, (0, ""))
            if st.st_size < pos:   # the file was rewritten: read it again (ids keep it from counting twice)
                pos, who = 0, ""
            if st.st_size == pos:
                continue
            sub = "subagents" in path[len(root):].split(os.sep)
            with open(path, "rb") as fh:
                fh.seek(pos)
                for line in fh:
                    if not line.endswith(b"\n"):
                        break   # still being written
                    pos += len(line)
                    if b'"usage"' in line and marker in line:
                        _response(line, rows, model_sub, since_hour, CHILD if sub else who)
                    elif not sub and b'"type":"user"' in line and b'"tool_use_id"' not in line:
                        try:
                            who = starter(json.loads(line)) or who
                        except ValueError:
                            pass
            files[path] = (pos, who)
    for path in [p for p in files if p not in alive]:
        del files[path]
    for mid in [m for m, r in rows.items() if r[0] < since_hour]:
        del rows[mid]


def _response(line: bytes, rows: dict, model_sub: str, since_hour: int, who: str) -> None:
    try:
        d = json.loads(line)
    except ValueError:
        return
    m = d.get("message")
    if not isinstance(m, dict) or model_sub not in str(m.get("model") or "") or not isinstance(m.get("usage"), dict):
        return
    mid, hour = str(m.get("id") or d.get("uuid") or ""), _hour(str(d.get("timestamp") or ""))
    old = rows.get(mid)   # a copy in a forked transcript: the earliest one, and one whose starter is known, wins
    if hour < since_hour or (old and (old[0], old[2] == UNKNOWN) <= (hour, not who)):
        return
    rows[mid] = [hour, str(d.get("sessionId") or ""), who or UNKNOWN,
                 round(_tp.weight(m["model"], _tp.tokens(m["usage"])) / 1e6, 5), m["model"]]


def measure(rows, now_hour: int):
    """(weight of the last 24 hours, average day of the 7 days before, the rows of the last 24 hours)."""
    last = [r for r in rows if now_hour - DAY <= r[0] < now_hour]
    base = sum(r[3] for r in rows if now_hour - DAY * (1 + BASE_DAYS) <= r[0] < now_hour - DAY)
    return sum(r[3] for r in last), base / BASE_DAYS, last


def due(today: float, average: float, now_hour: int, told, factor: float, floor: float) -> bool:
    if today < floor or today < factor * average:
        return False
    return not told or now_hour - told[0] >= DAY or today >= RETELL * told[1]


def title_of(session: str) -> str:
    try:
        import desktop_sessions
        rec = desktop_sessions.find(session)
    except Exception:  # noqa: BLE001 - a name is a convenience, the line goes out without it
        rec = None
    return (rec or {}).get("title") or session[:8]


def line_of(model_sub: str, today: float, average: float, last, names=title_of) -> str:
    windows, starters = collections.Counter(), collections.defaultdict(collections.Counter)
    for _h, sid, who, w, _m in last:
        windows[sid] += w
        starters[sid][who] += w
    parts = []
    for sid, w in windows.most_common(4):
        by = "・".join(f"{k} {100 * v / w:.0f}%" for k, v in starters[sid].most_common(3)) if w else ""
        parts.append(f"{names(sid)} {100 * w / today:.0f}% (起こしたのは {by})")
    times = f"{today / average:.1f} 倍" if average else "前の 7 日は 0"
    out = (f"📈 {model_sub} の使用量: 直近 24 時間 = {today:.0f}、 前の 7 日の 1 日の平均 = {average:.0f} ({times}。 重み = 入力 100 万 token)。"
           f" 多い窓: " + " / ".join(parts))
    miss = _tp.unknown_line({r[4] for r in last})
    return out + ("\n" + miss if miss else "")


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path: str, state: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(tmp, path)


def replay(rows, start: int, end: int, factor: float, floor: float):
    """What an hourly run would have measured: [(hour, today, average, told)]."""
    told, out = None, []
    for h in range(start, end + 1):
        today, average, _last = measure(rows, h)
        rang = due(today, average, h, told, factor, floor)
        told = (h, today) if rang else told
        out.append((h, today, average, rang))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="fable")
    ap.add_argument("--factor", type=float, default=3.0)
    ap.add_argument("--floor", type=float, default=25.0, help="直近 24 時間がこれより少なければ鳴らさない (入力 100 万 token)")
    ap.add_argument("--state", help="既定 = ~/.claude/state/model-usage-surge-<model>.json")
    ap.add_argument("--config-dir", action="append")
    ap.add_argument("--now", type=_tb.bound_utc)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--replay", nargs=2, type=_tb.bound_utc, metavar=("SINCE", "UNTIL"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    dirs = [os.path.expanduser(d) for d in a.config_dir] if a.config_dir else _ccd.config_dirs()

    def hour(bound: str) -> int:
        return _hour((bound + "T00:00:00" if len(bound) == 10 else bound + ":00:00" if len(bound) == 13 else bound) + "+00:00")

    if a.replay:
        start, end = hour(a.replay[0]), hour(a.replay[1])
        state: dict = {}
        scan(dirs, state, a.model, start - DAY * (1 + BASE_DAYS))
        for h, today, average, rang in replay(state["rows"].values(), start, end, a.factor, a.floor):
            t = dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%HZ")
            print(f"{t}  24h={today:7.1f}  平均={average:6.1f}  {today / average if average else 0:5.1f} 倍{'  🔔' if rang else ''}")
        return 0
    now = hour(a.now) if a.now else int(time.time() // 3600) + 1
    path = a.state or os.path.expanduser(f"~/.claude/state/model-usage-surge-{re.sub(r'[^A-Za-z0-9.-]', '_', a.model)}.json")
    state = load(path)
    scan(dirs, state, a.model, now - KEEP_HOURS)
    today, average, last = measure(state["rows"].values(), now)
    rang = due(today, average, now, state.get("told"), a.factor, a.floor)
    if rang and not a.status:
        state["told"] = [now, today]
    save(path, state)
    if (rang or a.status) and last:
        print(line_of(a.model, today, average, last))
    return 0 if rang or a.status else 1


def selftest() -> int:
    fails = 0

    def check(name, got, want=True):
        nonlocal fails
        ok = got == want
        print(("ok: " if ok else "FAIL: ") + name + ("" if ok else f"  got {got!r}, want {want!r}"))
        fails += not ok

    def at(h):
        return dt.datetime.fromtimestamp(h * 3600 + 60, dt.timezone.utc).isoformat().replace("+00:00", "Z")

    t0 = _hour("2026-01-10T00:00:00Z")

    def says(h, mid, out, model="claude-fable-5-2", sid="s1"):
        return json.dumps({"type": "assistant", "timestamp": at(h), "sessionId": sid, "message": {
            "id": mid, "model": model, "usage": {"input_tokens": 0, "output_tokens": out}}}, separators=(",", ":"))

    def told_by(text, **origin):
        return json.dumps({"type": "user", "origin": origin or None, "message": {"content": text}}, separators=(",", ":"))

    peer = 'Another Claude session sent a message:\n<cross-session-message from="uds:/x" from-name="指揮所 A [opus]">見て</cross-session-message>'
    with tempfile.TemporaryDirectory() as root:
        proj = os.path.join(root, "projects", "-p")
        os.makedirs(os.path.join(proj, "s1", "subagents"))
        main_f = os.path.join(proj, "s1.jsonl")
        # an ordinary week: 1 (million input tokens) a day, asked by the owner; then a day of 8, mostly woken by another window
        rows = [told_by("お願い", kind="human")] + [says(t0 - DAY * d, f"w{d}", 200_000) for d in range(1, 8)]
        rows += [told_by(peer, kind="peer"), says(t0 + 2, "a1", 1_000_000), says(t0 + 2, "a1", 1_000_000),
                 json.dumps({"type": "user", "message": {"content": "This session is being continued from a previous conversation"}}, separators=(",", ":")),
                 says(t0 + 3, "a2", 200_000), told_by("続けて", kind="human"), says(t0 + 4, "a3", 200_000),
                 says(t0 + 4, "o1", 9_000_000, model="claude-opus-5-6")]
        with open(main_f, "w", encoding="utf-8") as fh:
            fh.write("\n".join(rows) + "\n")
        with open(os.path.join(proj, "copy.jsonl"), "w", encoding="utf-8") as fh:   # a fork carries the same responses
            fh.write(says(t0 + 2, "a1", 1_000_000, sid="fork") + "\n")
        with open(os.path.join(proj, "s1", "subagents", "agent-x.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(says(t0 + 5, "c1", 200_000) + "\n")
        for f in glob.glob(os.path.join(root, "projects", "**", "*.jsonl"), recursive=True):
            os.utime(f, (t0 * 3600 + 9 * 3600,) * 2)
        state: dict = {}
        scan([root], state, "fable", t0 - KEEP_HOURS)
        today, average, last = measure(state["rows"].values(), t0 + 10)
        check("each response once, other models out", round(today, 3), 8.0)
        check("the average of the seven days before", round(average, 3), 1.0)
        by = collections.Counter()
        for r in last:
            by[r[2]] += r[3]
        check("who began the turn; a compaction keeps it", {k: round(v, 3) for k, v in by.items()},
              {"指揮所 A [opus]": 6.0, OWNER: 1.0, CHILD: 1.0})
        check("rings over three times the average", due(today, average, t0 + 10, None, 3, 5))
        check("not under the floor", due(today, average, t0 + 10, None, 3, 20), False)
        check("not again for the same peak", due(today * 1.9, average, t0 + 11, (t0 + 10, today), 3, 5), False)
        check("again when it doubled", due(today * 2, average, t0 + 11, (t0 + 10, today), 3, 5))
        check("again after a day", due(today, average, t0 + 34, (t0 + 10, today), 3, 5))
        line = line_of("fable", today, average, last, names=lambda s: f"窓 {s}")
        check("the line names the window and who woke it", "窓 s1 100% (起こしたのは 指揮所 A [opus] 75%" in line and "8.0 倍" in line, True)
        check("an ordinary day does not ring", [x[3] for x in replay(state["rows"].values(), t0 - 30, t0 - 1, 3, 0.5)].count(True), 0)
        check("replay rings once for the peak", [x[0] - t0 for x in replay(state["rows"].values(), t0 - 1, t0 + 12, 3, 5) if x[3]], [3])
        # only what is new is read, a half-written line waits, a rewritten file does not count twice
        before = dict(state["files"])
        with open(main_f, "a", encoding="utf-8") as fh:
            fh.write(says(t0 + 6, "a4", 200_000) + "\n" + says(t0 + 6, "a5", 200_000)[:40])
        scan([root], state, "fable", t0 - KEEP_HOURS)
        check("a new complete line is counted, a half line is not", round(measure(state["rows"].values(), t0 + 10)[0], 3), 9.0)
        check("the position moved by the complete line only", state["files"][main_f][0] - before[main_f][0],
              len(says(t0 + 6, "a4", 200_000).encode()) + 1)
        with open(main_f, "w", encoding="utf-8") as fh:
            fh.write("\n".join(rows[:12]) + "\n")
        scan([root], state, "fable", t0 - KEEP_HOURS)
        check("a rewritten file does not count twice", round(measure(state["rows"].values(), t0 + 10)[0], 3), 9.0)
        sp = os.path.join(root, "st", "s.json")
        argv = ["--config-dir", root, "--state", sp, "--floor", "5", "--now", "2026-01-10T10:00:00Z"]
        sys.stdout.flush()
        devnull = os.dup(1), os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull[1], 1)
        try:
            codes = [main(argv), main(argv), main(argv + ["--status"])]
            sys.stdout.flush()
        finally:
            os.dup2(devnull[0], 1)
        check("the command: 0 and a mark the first time, 1 the second, --status always 0", codes, [0, 1, 0])
        with open(sp, "w") as fh:
            fh.write("{broken")
        check("a broken state file is read as empty", load(sp), {})
    print("selftest:", "OK" if not fails else f"{fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
