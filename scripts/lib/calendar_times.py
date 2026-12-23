#!/usr/bin/env python3
"""calendar_times.py — Mac の現地時刻で書き出した予定を、 決めた時間帯の時刻に直す (共有の部品)。

なぜ在るか:
    Calendar.app (EventKit) の書き出しは「その Mac の今の時間帯」 の日付と HH:MM で、 時間帯を持たない。 Google の API の予定
    (offset つき) や、 時間帯の決まっている時間割と突き合わせる道具は、 Mac が別の時間帯に居る間 (旅先) だけ全部ずれる
    = 食い違いが並び、 重なりが誤って出る。 比べる前にこの部品で揃える (人が今日の予定を読む画面は現地時刻のままでよい)。

使い方:
    from calendar_times import in_zone
    events = in_zone(events, timezone(timedelta(hours=9)))
    python3 calendar_times.py --selftest

予定の形: {"date": "YYYY-MM-DD", "start": "HH:MM", "end": "HH:MM", "end_date": "YYYY-MM-DD" (最後の日、 その日を含む), "all_day": bool}。
終日の予定は日付だけの約束 = 直さない。 時刻の読めない予定はそのまま返す。 現地の時刻が既にその時間帯なら同じ値になる。
夏時間の切り替わりはその日の offset で直す (local を省くと OS の時間帯を使う)。
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone, tzinfo


def _shift(day: str, hhmm: str, tz: tzinfo, local: tzinfo | None) -> datetime:
    naive = datetime.strptime(f"{str(day)[:10]} {hhmm}", "%Y-%m-%d %H:%M")
    return (naive.replace(tzinfo=local) if local is not None else naive.astimezone()).astimezone(tz)


def in_zone(events: list[dict], tz: tzinfo, local: tzinfo | None = None) -> list[dict]:
    """events の日付と時刻を tz に直した写し。 local = 書き出した Mac の時間帯 (省くと、 この機械の時間帯)。"""
    out = []
    for e in events or []:
        try:
            if e.get("all_day") or not e.get("start"):
                raise ValueError("終日・時刻なし")
            s = _shift(e["date"], e["start"], tz, local)
            new = dict(e, date=s.date().isoformat(), start=s.strftime("%H:%M"))
            if e.get("end"):
                f = _shift(e.get("end_date") or e["date"], e["end"], tz, local)
                if f < s:          # 「最後の日」 は 0 時ちょうどに終わる予定で前の日になる
                    f += timedelta(days=1)
                new["end"] = f.strftime("%H:%M")
                last = f - timedelta(minutes=1) if f > s else f
                if "end_date" in e:
                    new["end_date"] = last.date().isoformat()
            out.append(new)
        except (KeyError, TypeError, ValueError):
            out.append(e)
    return out


def _selftest() -> int:
    jst, cet = timezone(timedelta(hours=9)), timezone(timedelta(hours=1))
    fails = []

    def check(name, cond):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    e = {"title": "x", "date": "2030-01-10", "end_date": "2030-01-10", "start": "03:00", "end": "04:30", "all_day": False}
    check("現地 03:00 (UTC+1) は 11:00 (UTC+9)", in_zone([e], jst, cet) == [dict(e, start="11:00", end="12:30")])
    late = dict(e, start="20:00", end="21:00")
    check("日付をまたぐ", in_zone([late], jst, cet) == [dict(late, date="2030-01-11", end_date="2030-01-11", start="04:00", end="05:00")])
    midnight = dict(e, start="15:00", end="16:00")
    got = in_zone([midnight], jst, cet)[0]
    check("直した後に 0 時で終わる予定の最後の日は前の日", (got["start"], got["end"], got["date"], got["end_date"])
          == ("23:00", "00:00", "2030-01-10", "2030-01-10"))
    src = dict(e, start="23:00", end="00:00")
    got = in_zone([src], jst, cet)[0]
    check("現地で 0 時に終わる予定 (最後の日 = 前の日) も長さが保たれる", (got["start"], got["end"]) == ("07:00", "08:00"))
    allday = {"title": "y", "date": "2030-01-10", "end_date": "2030-01-12", "all_day": True}
    odd = {"title": "z", "date": "2030-01-10", "start": "朝", "all_day": False}
    check("終日と、 時刻の読めない予定はそのまま", in_zone([allday, odd], jst, cet) == [allday, odd])
    check("同じ時間帯なら変わらない", in_zone([e, late, src], jst, jst) == [e, late, src])
    print(f"--- {'ALL PASS' if not fails else str(len(fails)) + ' FAILED'} ---")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_selftest() if "--selftest" in sys.argv[1:] else (print(__doc__) or 0))
