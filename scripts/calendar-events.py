#!/usr/bin/env python3
"""calendar-events.py — Google Calendar の event を機械で読む / 足す / 直す / 消す。

MCP の create_event が使えない session (= server 未接続 / bulk) と、
学会の聴講計画のように **数十 event を一度に組み立てる** 用途のための CLI。

設計動機 (= 実測。 この種の操作は使い捨て script で書き散らされやすい):
  - OAuth の load → build → insert が毎回同じ 20 行の写経になる
  - **削除に dry-run が無い** ものをその場で書くと、 保護対象 (他の予定・終日 event)
    を巻き込む事故と紙一重になる
  - 「空き時間」 の計算を ad hoc に書くと、 block event が窓を占有する問題
    (= 下記 gaps の docstring) に気づけない
  - 既存 event の時刻や説明を 1 か所直すだけでも、 道具に無いと OAuth の写経が
    また始まる (= patch)
  - **範囲が空 (--to <= --from) の list は黙って 0 件を返し、 「予定なし」 と
    読み違える** (= 1 日分を見るつもりで --from と --to に同じ日付を渡すと、
    --to は排他なので空になる)。 空の範囲はエラーにする
  - **複数日の予定を開始日だけで出すと、 開始日だけの予定と読み、 期間の途中の日を
    空きとして人に出す** (= 実測)。 list は終わりの日も出し (例 2030-01-07〜01-11)、
    add の前の同じ日の一覧と gaps は期間に入る日すべての予定として扱う (= event_days)
  - **API は時刻を calendar の timeZone で返す** ので、 timeZone が UTC の calendar
    (import した calendar など) では時刻も日付も UTC のまま出る (= 実測、 9 時間ずれ、
    朝の予定は前の日に載る)。 読むときも CLAUDE_CALENDAR_TZ を timeZone として渡す
  - **招待客の居る予定を持ち主が消すと、 消えずに持ち主の欠席 (declined) として残る**
    ことがあり、 status だけを見ると消したつもりの予定を生きた予定として出す (= 実測)。
    list と add の前の同じ日の一覧は「(欠席)」 の印を付けて出し、 gaps は空きの計算に
    入れず見出しの下に出す。 dups と delete は予定の記録として扱う (印だけ付ける)。
    判定 = lib/calendar_attendance.py (conventions/google-api-direct-access.md#calendar-self-declined)

⚠️ **layer 1 なので calendar id も token path も持たない**。 呼び出し側 (= 個人層) が
   env で渡す。 個人の calendar id は layer 3 の SoT に置く (= 公開 repo に焼かない)。

env:
  CLAUDE_CALENDAR_ID         書き先 calendar の id                      (必須)
  CLAUDE_CALENDAR_TOKEN_DIR  credentials.json + gcp-oauth.keys.json の dir (必須)
  CLAUDE_CALENDAR_CRED_NAME  credential file 名 (default credentials.json)
  CLAUDE_CALENDAR_TZ         timeZone (default Asia/Tokyo)。 書く予定の timeZone と、 読む時刻の表し方の両方

使い方:
  calendar-events.py list   --from 2030-01-10 --to 2030-01-14 [--ids] [--desc] [--show-lines '<正規表現>']
  calendar-events.py gaps   --from 2030-01-10 --to 2030-01-14 \
                            --windows 09:00-12:30,13:30-17:30
  calendar-events.py dups   --from 2030-01-10 --to 2030-01-14
  calendar-events.py add    --spec talks.yaml [--apply]
  calendar-events.py patch  --id <event id> [--start/--end 2030-01-10T13:00] \
                            [--summary '…'] [--append-description '…'] \
                            [--replace '説明の中の古い文=>新しい文' (繰り返し可)] \
                            [--reminders 0,15,60] \
                            [--recurrence 'RRULE:…' --recurrence 'EXDATE;TZID=…:…'] [--apply]
  calendar-events.py delete --from 2030-01-10T14:45 --to 2030-01-11 \
                            --match '学会' --protect '打合せ|会期' [--apply]
  calendar-events.py --selftest

add / patch / delete は **既定 dry-run**。 実行は --apply。
--to は**排他** (日付だけなら その日の 0:00)。 1 日分を見るなら --to に翌日を渡す。
event id は `list --ids` で引く。 patch の説明は置き換えず末尾に足す。

繰り返しの予定: add の spec に recurrence (RRULE / EXDATE / RDATE の行の list) を書く。
  recurrence:
    - "RRULE:FREQ=WEEKLY;BYDAY=WE;UNTIL=20300327T145959Z"        # UNTIL は UTC (Z つき)
    - "EXDATE;TZID=Asia/Tokyo:20300116T160000,20300213T160000"   # 時刻は予定の開始時刻と同じ
EXDATE の時刻が開始時刻と違うと、 休みにした日が黙って残る = 送る前に止める。 patch で開始時刻だけを変えると、 EXDATE・RDATE の時刻と
UNTIL の終わりの日も合わせて書き直す (変える行は dry-run に出る)。 日付をずらすときは --recurrence で行を全部書く (今の行を置き換える)。
繰り返しの 1 回だけの id には使えない (= 親の予定の id に当てる)。
list の行の形 (日時欄・場所・要約の並び) は、 他の repo の道具が正規表現で読んでいる。 形を変えたら、 呼び元を
`calendar-events` で grep し、 直す前と後の出力を比べる (実測: 複数日の行を足したとき、 読む側の正規表現に合わない行ができた)。
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from calendar_attendance import counts_as_live, mark_title  # noqa: E402  (自分が欠席の予定の判定 = 1 か所)

def _yaml_safe_load(stream):  # yaml.safe_load と同じ結果を C 版 (libyaml) で返す = 約 10 倍速 (2026-09-23)
    import yaml
    return yaml.load(stream, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


warnings.filterwarnings("ignore")

JST = datetime.timezone(datetime.timedelta(hours=9))
DEFAULT_REMINDERS = [0, 5, 15]


# ---------------------------------------------------------------- 純関数群
# (= API を叩かない。 selftest の契約はここ)

def parse_window(s: str) -> tuple[int, int]:
    """'09:00-12:30' → (540, 750) 分単位。"""
    a, b = s.split("-")
    return hhmm_to_min(a), hhmm_to_min(b)


def hhmm_to_min(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def min_to_hhmm(x: int) -> str:
    return f"{x // 60:02d}:{x % 60:02d}"


def _next_day(d: str) -> str:
    return (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()


def last_day(start: str, end: str) -> str:
    """予定が掛かる最後の日 ('YYYY-MM-DD')。

    終日の予定の end は排他 (= 最後の日の翌日) なのでその前日。 時刻つきは end の日、
    ただし 0:00 ちょうどに終わるならその前日 (= 22:00-24:00 は 1 日の予定)。
    end が無い・読めない・start より前なら開始日。
    """
    s0 = start[:10]
    if not end or end[:10] <= s0:
        return s0
    if "T" in end and end[11:16] != "00:00":
        return end[:10]
    try:
        prev = (datetime.date.fromisoformat(end[:10]) - datetime.timedelta(days=1)).isoformat()
    except ValueError:
        return s0
    return max(prev, s0)


def event_days(start: str, end: str) -> list[str]:
    """予定が掛かる日 ('YYYY-MM-DD') を開始日から最後の日まで並べる。"""
    if not start:
        return []
    days, d, last = [], start[:10], last_day(start, end)
    try:
        while d <= last:
            days.append(d)
            d = _next_day(d)
    except ValueError:      # 日付として読めない start = 開始日の文字列だけを返す
        return [start[:10]]
    return days


def _md(d: str, ref: str) -> str:
    """ref と同じ年なら 'MM-DD'、 年をまたぐなら 'YYYY-MM-DD'。"""
    return d[5:10] if d[:4] == ref[:4] else d[:10]


def format_when(start: str, end: str) -> str:
    """list の日時欄。 1 日の予定は '2030-01-10 09:00-10:30' / '2030-01-10    終日     '、
    複数日の予定は終わりの日も出す = '2030-01-07〜01-11 終日' / '2030-01-10 22:00〜01-11 02:00'。
    """
    last = last_day(start, end)
    if "T" in start:
        if last == start[:10]:
            return f"{start[:10]} {start[11:16]}-{end[11:16]}"
        return f"{start[:10]} {start[11:16]}〜{_md(end, start)} {end[11:16]}"
    if last == start[:10]:
        return f"{start[:10]}    終日     "
    return f"{start[:10]}〜{_md(last, start)} 終日"


def span_head(start: str, end: str) -> str:
    """日付を省いた短い日時 (= 日ごとの一覧の見出し)。 1 日の予定は 'HH:MM' / '終日'、
    複数日の予定は期間 = '12-07 09:00〜12-08 17:00' / '終日 12-07〜12-11'。
    """
    last = last_day(start, end)
    if "T" in start:
        if last == start[:10]:
            return start[11:16]
        return f"{start[5:10]} {start[11:16]}〜{_md(end, start)} {end[11:16]}"
    return "終日" if last == start[:10] else f"終日 {start[5:10]}〜{_md(last, start)}"


def day_busy(items: list[dict]) -> tuple[dict[str, list[tuple[int, int]]], dict[str, list[str]]]:
    """gaps 用に (日ごとの busy 区間 〔分〕, 日ごとの終日の予定の見出し) を返す。

    時刻つきの予定は掛かる日すべてで busy にする (開始日は開始時刻から 24:00、 間の日は 1 日中、
    最後の日は 0:00 から終了時刻)。 終日の予定は busy に入れない (= 会期・学年暦などの印で窓を
    埋めない) が、 掛かる日すべてに期間つきの見出しを返す = 「空き」 と並べて見せる。
    持ち主が欠席 (declined) の時刻つきの予定も busy に入れず、 「(欠席)」 の印つきの見出しで返す
    (= 消したつもりの予定が窓を埋めない。 黙って消さない)。
    """
    busy: dict[str, list[tuple[int, int]]] = {}
    allday: dict[str, list[str]] = {}
    for e in items:
        st, en = e.get("start", ""), e.get("end", "")
        days = event_days(st, en)
        if "T" in st and not counts_as_live(e):
            when = f"{st[11:16]}-{en[11:16]}" if last_day(st, en) == st[:10] else span_head(st, en)
            label = f"{when} {mark_title((e.get('summary') or '').strip(), e)}"
            for d in days:
                allday.setdefault(d, []).append(label)
        elif "T" in st:
            for d in days:
                b0 = hhmm_to_min(st[11:16]) if d == st[:10] else 0
                b1 = hhmm_to_min(en[11:16]) if d == en[:10] else 24 * 60
                busy.setdefault(d, []).append((b0, b1))
        else:
            label = f"{span_head(st, en)} {mark_title((e.get('summary') or '').strip(), e)}"
            for d in days:
                allday.setdefault(d, []).append(label)
    return busy, allday


def compute_gaps(busy: list[tuple[int, int]], window: tuple[int, int]) -> list[tuple[int, int]]:
    """window 内で busy 区間に覆われていない帯を返す (分単位)。

    ⚠️ **これは「予定が入っていない時間」 であって「やることが無い時間」 ではない**。
    session 丸ごとを 1 event にした block が置いてあると、 その窓は busy 扱いになり
    **窓の中の個別トークが候補検討の射程から丸ごと落ちる** (= 実測で、
    複数の窓が sweep 射程外だった)。 学会の聴講計画のように「重なってもよいから内容で
    選びたい」 用途では gaps を入口にせず、 **プログラム全体を走査**すること。
    正本 = conventions/jps-talk-submission.md#candidate-calendar-discipline
    """
    w0, w1 = window
    clipped = sorted((max(b0, w0), min(b1, w1)) for b0, b1 in busy if b1 > w0 and b0 < w1)
    merged: list[list[int]] = []
    for b0, b1 in clipped:
        if merged and b0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b1)
        else:
            merged.append([b0, b1])
    out, cur = [], w0
    for b0, b1 in merged:
        if b0 > cur:
            out.append((cur, b0))
        cur = max(cur, b1)
    if cur < w1:
        out.append((cur, w1))
    return out


def find_duplicates(items: list[dict]) -> list[tuple[str, list[str]]]:
    """(開始時刻, 会場, 要約) が同一の event を重複として返す。

    「同じ時刻に別の候補」 は重複ではない (= 選択肢)。 **完全に同じ講演が 2 件**だけを
    重複とみなす (= block を split する際、 元が単一トークの event を二重に作りやすい)。
    """
    seen: dict[tuple, list[str]] = {}
    for e in items:
        key = (e.get("start", ""), e.get("location") or "", (e.get("summary") or "").strip())
        seen.setdefault(key, []).append(e.get("id", ""))
    return [(f"{k[0]} {k[2][:40]}", v) for k, v in sorted(seen.items()) if len(v) > 1]


def same_day_existing(specs: list[dict], existing: list[dict]) -> list[tuple[str, list[str]]]:
    """足す予定が掛かる日ごとに、 その日に既に在る予定 (終日・複数日を含む) を返す
    = [(足す予定の要約, [既存の 'HH:MM 要約' / '終日 要約' / '終日 12-07〜12-11 要約'])]。

    足す前に同じ日を見ないと、 学年暦などから入っている終日の予定と同じものを時刻つきで二重に足す
    (実測: 確認の list と add を 1 つの command で流し、 list の結果を読む前に add が走った)。
    複数日の既存の予定は期間に入る日すべてで期間つきで出す。 足す予定が複数日なら既存の予定に日付を付ける。
    重複かどうかの判定はしない (要約の言い回しが違う = 機械では決められない) = 並べて見せるだけ。
    """
    by_day: dict[str, list[str]] = {}
    for e in existing:
        st, en = e.get("start", ""), e.get("end", "")
        label = f"{span_head(st, en)} {mark_title((e.get('summary') or '').strip(), e)}"
        for day in event_days(st, en):
            by_day.setdefault(day, []).append(label)
    out = []
    for s in specs:
        st, en = str(s.get("start") or ""), str(s.get("end") or "")
        days = event_days(st, en)
        if len(days) > 1:
            head = f"{days[0]}〜{_md(days[-1], days[0])}"
            found = [f"{d[5:]} {x}" for d in days for x in by_day.get(d, [])]
        else:
            head, found = st[:10], by_day.get(st[:10], [])
        if found:
            out.append((f"{head} {str(s.get('summary', ''))[:50]}", found))
    return out


def select_for_delete(items: list[dict], match: str | None, protect: str | None,
                      cutoff: str | None) -> tuple[list[dict], list[tuple[dict, str]]]:
    """削除対象と保護対象に仕分ける。 **保護側の理由も返す** (= 消さない根拠を出す)。

    - 終日 event (start に 'T' が無い) は常に保護 (= 会期・記念日を巻き込まない)
    - protect 正規表現に当たる summary は保護 (= 同じ窓の別種の予定)
    - match 正規表現が指定されていれば、 当たらない summary は保護
    - cutoff ('YYYY-MM-DDTHH:MM') より前に始まる event は保護
    """
    kill, keep = [], []
    for e in items:
        s = e.get("start", "")
        sm = e.get("summary", "") or ""
        if "T" not in s:
            keep.append((e, "終日 event"))
        elif protect and re.search(protect, sm):
            keep.append((e, "protect に一致"))
        elif match and not re.search(match, sm):
            keep.append((e, "match に不一致"))
        elif cutoff and s[:16] < cutoff:
            keep.append((e, "cutoff より前"))
        else:
            kill.append(e)
    return kill, keep


RECUR_LINE = re.compile(r"^(RRULE|EXDATE|RDATE)((?:;[^:]+)?):(.+)$")
WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def _recur_dates(params: str, value: str, tz: str) -> list[datetime.datetime]:
    """EXDATE / RDATE の値を、 予定の timeZone の時刻の list にする (日付だけの値は ValueError)。"""
    m = re.search(r"TZID=([^;]+)", params)
    src = ZoneInfo(m.group(1)) if m else ZoneInfo(tz)
    out = []
    for x in value.split(","):
        x = x.strip()
        if not re.fullmatch(r"\d{8}T\d{6}Z?", x):
            raise ValueError(f"時刻つきの予定の除外日は YYYYMMDDTHHMMSS で書く: {x!r}")
        d = datetime.datetime.strptime(x[:15], "%Y%m%dT%H%M%S")
        d = d.replace(tzinfo=datetime.timezone.utc if x.endswith("Z") else src)
        out.append(d.astimezone(ZoneInfo(tz)).replace(tzinfo=None))
    return out


def check_recurrence(lines, start: str, tz: str) -> list[str]:
    """繰り返しの行を確かめて返す。 start = 'YYYY-MM-DDTHH:MM'。 API に送る前に止めるのは、 送ると黙って違う予定になる形 3 つ:

    - EXDATE の時刻が開始時刻と違う (= 除外が効かず、 休みの日に予定が残る)
    - UNTIL が UTC (Z つき) でない (= 終わりの日の解釈が揺れる)
    - 毎週の BYDAY に開始日の曜日が無い (= 1 回目だけ別の曜日に入る)
    """
    lines = [lines] if isinstance(lines, str) else list(lines or [])
    st = datetime.datetime.strptime(start[:16], "%Y-%m-%dT%H:%M")
    if not any(str(x).startswith("RRULE") for x in lines):
        raise ValueError("recurrence に RRULE の行が無い")
    for x in lines:
        m = RECUR_LINE.match(str(x))
        if not m:
            raise ValueError(f"recurrence の行は RRULE: / EXDATE…: / RDATE…: で始める: {x!r}")
        kind, params, value = m.groups()
        if kind == "RRULE":
            f = dict(kv.split("=", 1) for kv in value.split(";") if "=" in kv)
            if "FREQ" not in f:
                raise ValueError(f"RRULE に FREQ が無い: {x!r}")
            if "UNTIL" in f and not re.fullmatch(r"\d{8}T\d{6}Z", f["UNTIL"]):
                raise ValueError(f"UNTIL は UTC の時刻 (YYYYMMDDTHHMMSSZ) で書く: {f['UNTIL']!r}")
            days = f["BYDAY"].split(",") if f.get("BYDAY") else []
            if f["FREQ"] == "WEEKLY" and days and WEEKDAYS[st.weekday()] not in days:
                raise ValueError(f"開始日 {start[:10]} の曜日 ({WEEKDAYS[st.weekday()]}) が BYDAY={f['BYDAY']} に無い "
                                 "(1 回目だけ別の曜日に入る)")
        elif kind == "EXDATE":
            bad = [d for d in _recur_dates(params, value, tz) if (d.hour, d.minute) != (st.hour, st.minute)]
            if bad:
                raise ValueError(f"EXDATE の時刻 {bad[0]:%Y-%m-%d %H:%M} が開始時刻 {start[11:16]} と違う (除外が効かない)")
        else:
            _recur_dates(params, value, tz)
    return [str(x) for x in lines]


def retime_recurrence(lines: list[str], old: str, new: str, tz: str) -> list[str]:
    """開始時刻だけを old → new に変えたときの繰り返しの行。 除外日・追加日の時刻と、 UNTIL の終わりの日を保つ。

    日付が変わるときは ValueError (= 曜日の指定と除外日を、 どうずらすかは書く人が決める)。
    """
    if old[:10] != new[:10]:
        raise ValueError("繰り返しの予定の日付をずらすときは、 --recurrence で行を全部書く (曜日と除外日もずれる)")
    if old[11:16] == new[11:16]:
        return list(lines)
    zone = ZoneInfo(tz)
    t0, t1 = (datetime.datetime.strptime(x[11:16], "%H:%M").time() for x in (old, new))
    out = []
    for x in lines:
        m = RECUR_LINE.match(x)
        if not m:
            out.append(x)
            continue
        kind, params, value = m.groups()
        if kind == "RRULE":
            u = re.search(r"UNTIL=(\d{8}T\d{6})Z", value)
            if u:
                loc = datetime.datetime.strptime(u.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=datetime.timezone.utc).astimezone(zone)
                if (loc.time() >= t0) != (loc.time() >= t1):   # 終わりの日の 1 回が、 時刻の変更で消える / 増える
                    day = loc.date() if loc.time() >= t0 else loc.date() - datetime.timedelta(days=1)
                    end = datetime.datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=zone).astimezone(datetime.timezone.utc)
                    value = value.replace(u.group(0), f"UNTIL={end:%Y%m%dT%H%M%S}Z")
            out.append(f"RRULE{params}:{value}")
        else:
            ds = [d.replace(hour=t1.hour, minute=t1.minute) if d.time() == t0 else d
                  for d in _recur_dates(params, value, tz)]
            out.append(f"{kind};TZID={tz}:" + ",".join(f"{d:%Y%m%dT%H%M%S}" for d in ds))
    return out


def build_event_body(spec: dict, tz: str, default_reminders=None) -> dict:
    """spec (dict) → Calendar API の event body。 必須欄が無ければ ValueError。

    spec: summary / start / end (ISO 'YYYY-MM-DDTHH:MM') は必須。
          location / description / reminders (分の list) / recurrence (RRULE などの行の list) は任意。
    """
    for k in ("summary", "start", "end"):
        if not spec.get(k):
            raise ValueError(f"spec に {k} が無い: {spec!r}")
    if spec["end"] <= spec["start"]:
        raise ValueError(f"end <= start: {spec['start']} .. {spec['end']}")
    mins = spec.get("reminders", default_reminders if default_reminders is not None else DEFAULT_REMINDERS)
    body = {
        "summary": spec["summary"],
        "start": {"dateTime": f"{spec['start']}:00+09:00", "timeZone": tz},
        "end": {"dateTime": f"{spec['end']}:00+09:00", "timeZone": tz},
        "reminders": {"useDefault": False,
                      "overrides": [{"method": "popup", "minutes": m} for m in mins]},
    }
    if spec.get("location"):
        body["location"] = spec["location"]
    if spec.get("description"):
        body["description"] = spec["description"]
    if spec.get("recurrence"):
        body["recurrence"] = check_recurrence(spec["recurrence"], str(spec["start"]), tz)
    return body


def _norm_bound(x: str) -> str:
    """'YYYY-MM-DD' / 'YYYY-MM-DDTHH:MM' を比較できる 'YYYY-MM-DDTHH:MM' に揃える。"""
    return x[:16] if "T" in x else f"{x}T00:00"


def check_range(frm: str, to: str) -> None:
    """--to <= --from なら ValueError (= 空の範囲で「0 件」 を返して読み違えさせない)。"""
    if _norm_bound(to) <= _norm_bound(frm):
        raise ValueError(
            f"範囲が空: --from {frm} --to {to} (--to は排他。 1 日分なら --to に翌日を渡す)")


def build_patch_body(current: dict, tz: str, start: str | None = None, end: str | None = None,
                     summary: str | None = None, append_description: str | None = None,
                     reminders: list[int] | None = None, replace: list | None = None,
                     recurrence: list[str] | None = None) -> dict:
    """既存 event (API の dict) と変更の指定 → events.patch の body。

    指定した欄だけを入れる。 時刻は 'YYYY-MM-DDTHH:MM'。 変更後の end <= start は ValueError。
    append_description は**置き換えず末尾に足す** (= 前の記録を消さない)。 replace = [(古い文, 新しい文)] は、 説明の中に
    1 か所だけ在る文を差し替える (0 か所・2 か所以上は ValueError = 別の所を黙って変えない)。 指定が 1 つも無ければ ValueError。
    """
    body: dict = {}
    if start:
        body["start"] = {"dateTime": f"{start}:00+09:00", "timeZone": tz}
    if end:
        body["end"] = {"dateTime": f"{end}:00+09:00", "timeZone": tz}
    new_s = start or current.get("start", {}).get("dateTime", "")[:16]
    new_e = end or current.get("end", {}).get("dateTime", "")[:16]
    if (start or end) and new_s and new_e and new_e <= new_s:
        raise ValueError(f"変更後の end <= start: {new_s} .. {new_e}")
    if summary:
        body["summary"] = summary
    for old, new in replace or []:
        cur = body.get("description", current.get("description") or "")
        if not old or cur.count(old) != 1:
            raise ValueError(f"説明の中に、 差し替える文が {cur.count(old) if old else 0} か所 (1 か所だけのとき差し替える): {old[:40]!r}")
        body["description"] = cur.replace(old, new)
    if append_description:
        cur = (body.get("description", current.get("description")) or "").rstrip()
        body["description"] = f"{cur}\n\n{append_description}" if cur else append_description
    if reminders is not None:
        body["reminders"] = {"useDefault": False,
                             "overrides": [{"method": "popup", "minutes": m} for m in reminders]}
    if recurrence:
        if current.get("recurringEventId"):
            raise ValueError(f"これは繰り返しの 1 回だけの id = 親の予定 {current['recurringEventId']} に当てる")
        body["recurrence"] = check_recurrence(recurrence, new_s, tz)
    elif start and current.get("recurrence"):
        old = current.get("start", {}).get("dateTime", "")[:16]
        moved = retime_recurrence(current["recurrence"], old, start, tz)
        if moved != current["recurrence"]:
            body["recurrence"] = moved
    if not body:
        raise ValueError("変更する欄が指定されていない")
    return body


# ---------------------------------------------------------------- API 層

def _cfg(name: str, required: bool = True) -> str:
    v = os.environ.get(name, "")
    if required and not v:
        sys.exit(f"環境変数 {name} が未設定 (= layer 1 script なので個人の値は持たない)。\n"
                 f"  個人層の SoT から export すること。")
    return v


def get_service():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    d = Path(_cfg("CLAUDE_CALENDAR_TOKEN_DIR")).expanduser()
    cred_name = os.environ.get("CLAUDE_CALENDAR_CRED_NAME", "credentials.json")
    cd = json.loads((d / cred_name).read_text())
    keys = json.loads((d / "gcp-oauth.keys.json").read_text())["installed"]
    c = Credentials(
        token=cd.get("access_token"), refresh_token=cd.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=keys["client_id"], client_secret=keys["client_secret"],
        scopes=cd.get("scope", "").split(),
    )
    if c.expired and c.refresh_token:
        # refresh は in-memory のみ (= file に書き戻すと git churn / cross-machine conflict)
        c.refresh(Request())
    return build("calendar", "v3", credentials=c, cache_discovery=False)


def fetch(svc, cal: str, frm: str, to: str) -> list[dict]:
    def iso(x, end=False):
        if "T" in x:
            return f"{x}:00+09:00" if len(x) == 16 else x
        return f"{x}T{'00:00' if not end else '00:00'}:00+09:00"

    tz = os.environ.get("CLAUDE_CALENDAR_TZ", "Asia/Tokyo")   # 無いと calendar の timeZone (UTC もある) で返る
    out, token = [], None
    while True:
        r = svc.events().list(calendarId=cal, timeMin=iso(frm), timeMax=iso(to, True),
                              singleEvents=True, orderBy="startTime", timeZone=tz,
                              pageToken=token, maxResults=2500).execute()
        for e in r.get("items", []):
            out.append({
                "id": e["id"],
                "start": e["start"].get("dateTime", e["start"].get("date", "")),
                "end": e["end"].get("dateTime", e["end"].get("date", "")),
                "summary": e.get("summary", ""),
                "location": e.get("location") or "",
                "description": e.get("description") or "",
                "created": e.get("created") or "",
                # この calendar の持ち主の参加の状態 (attendees の self の responseStatus、 無ければ None)。
                # 読む側は lib/calendar_attendance.py の counts_as_live / mark_title で判定する
                "self_status": next((a.get("responseStatus") for a in e.get("attendees") or []
                                     if isinstance(a, dict) and a.get("self")), None),
            })
        token = r.get("nextPageToken")
        if not token:
            return out


# ---------------------------------------------------------------- コマンド

def desc_lines(e: dict) -> list[str]:
    """list --desc が予定の行の下に足す行 (作られた時刻と説明欄の空でない行)。

    予定の行そのもの (日時欄・場所・要約) は変えない = 他の repo の道具がその形を正規表現で読む
    (--ids の行と同じく、 字下げした続きの行だけを足す)。 説明欄は切らずに全行を出す
    (説明欄の接続情報・出所・前例の判断を読むための口。 実測: 口が無いと API を叩く使い捨ての code を毎回書いた)。
    """
    pad = f"{'':>17}  "
    out = [f"{pad}created={e['created']}"] if e.get("created") else []
    out += [f"{pad}| {ln}" for ln in (e.get("description") or "").splitlines() if ln.strip()]
    return out


def matched_lines(e: dict, rx) -> list[str]:
    """list --show-lines が予定の行の下に足す行 = 説明欄のうち正規表現に当たる行だけ (形は --desc と同じ字下げ)。

    題と場所だけの一覧では、 説明欄に書いた当日の事実 (持ち物・接続情報など) が読まれない。 どの行を出すかは呼び側が語で決める。
    説明欄が HTML (画面で直した予定) なら、 改行の tag を改行に直してから見る。
    """
    text = re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>|</(?:p|li|div)>", "\n", e.get("description") or ""))
    return [f"{'':>17}  | {ln.strip()}" for ln in text.splitlines() if ln.strip() and rx.search(ln)]


def cmd_list(a) -> int:
    try:
        rx = re.compile(a.show_lines) if a.show_lines else None
    except re.error as ex:
        sys.exit(f"--show-lines の正規表現が壊れている: {ex}")
    svc = get_service()
    for e in fetch(svc, _cfg("CLAUDE_CALENDAR_ID"), a.frm, a.to):
        # 持ち主が欠席の予定は題の頭に「(欠席)」 (行の形 = 日時欄・場所・題の並びは変えない)
        print(f"{format_when(e['start'], e['end'])}  {e['location'][:22]:<22} {mark_title(e['summary'], e)[:62]}")
        if a.ids:
            print(f"{'':>17}  id={e['id']}")
        if a.desc:
            for ln in desc_lines(e):
                print(ln)
        elif rx:
            for ln in matched_lines(e, rx):
                print(ln)
    return 0


def cmd_gaps(a) -> int:
    svc = get_service()
    items = fetch(svc, _cfg("CLAUDE_CALENDAR_ID"), a.frm, a.to)
    windows = [parse_window(w) for w in a.windows.split(",")]
    busy, allday = day_busy(items)
    lo, hi = a.frm[:10], _norm_bound(a.to)
    for d in sorted(x for x in set(busy) | set(allday) if lo <= x and f"{x}T00:00" < hi):
        print(f"\n== {d} ==")
        for label in allday.get(d, []):
            print(f"   {label[:60]}   ← 空きの計算に入れていない")
        for w in windows:
            for g0, g1 in compute_gaps(busy.get(d, []), w):
                print(f"   空き {min_to_hhmm(g0)}-{min_to_hhmm(g1)}")
    print("\n⚠️ 「空き」 = 予定が入っていない時間。 block event が窓を占有していると"
          "\n   その中の個別候補は検討されない (docstring 参照)。"
          "\n   終日の予定 (複数日を含む) は空きの計算に入れず、 掛かる日の見出しの下に出す。")
    return 0


def cmd_dups(a) -> int:
    svc = get_service()
    d = find_duplicates(fetch(svc, _cfg("CLAUDE_CALENDAR_ID"), a.frm, a.to))
    for label, ids in d:
        print(f"  {label}")
        for i in ids:
            print(f"       id={i}")
    print(f"\n重複 {len(d)} 組" if d else "重複なし")
    return 0


def cmd_add(a) -> int:
    import yaml
    specs = _yaml_safe_load(Path(a.spec).read_text())
    if isinstance(specs, dict):
        specs = specs.get("events", [])
    tz = os.environ.get("CLAUDE_CALENDAR_TZ", "Asia/Tokyo")
    bodies = [build_event_body(s, tz) for s in specs]      # 先に全件 validate
    # 同じ日の既存の予定を dry-run でも apply でも見せる (= 重複は dry-run の出力で気づく。 読めなければ 1 行で言う)
    svc = None
    try:
        svc = get_service()
        days = sorted({d for s in specs for d in event_days(str(s["start"]), str(s["end"]))})
        hits = same_day_existing(specs, fetch(svc, _cfg("CLAUDE_CALENDAR_ID"), days[0], _next_day(days[-1])))
        for label, ex in hits:
            print(f"  ⚠️ 同じ日に既に在る予定 ({label} を足す前に見る): " + " / ".join(x[:56] for x in ex))
    except Exception as e:   # 読めなくても add 自体は止めない (見られなかったことは言う)
        print(f"  ⚪ 同じ日の既存の予定を読めなかった ({type(e).__name__}) = 重複は未確認")

    def when(b):   # 1 日の予定は開始だけ、 日をまたぐ予定は終わりも
        s, e = b["start"]["dateTime"], b["end"]["dateTime"]
        return s[:16] if last_day(s, e) == s[:10] else f"{s[:16]}〜{_md(e, s)} {e[11:16]}"

    if any(b.get("recurrence") for b in bodies):
        print("  ⚪ 繰り返しの予定の 2 回目より後は、 同じ日の既存の予定と比べていない")
    if not a.apply:
        for b in bodies:
            print(f"  + {when(b)} {b['summary'][:66]}")
            for x in b.get("recurrence", []):
                print(f"      {x}")
        print(f"\n(dry-run: {len(bodies)} 件。 --apply で実行)")
        return 0
    svc = get_service()
    cal = _cfg("CLAUDE_CALENDAR_ID")
    for b in bodies:
        ev = svc.events().insert(calendarId=cal, body=b).execute()
        print(f"  + {when(b)} {ev['id']}  {b['summary'][:52]}")
    return 0


def cmd_patch(a) -> int:
    svc = get_service()
    cal = _cfg("CLAUDE_CALENDAR_ID")
    tz = os.environ.get("CLAUDE_CALENDAR_TZ", "Asia/Tokyo")
    cur = svc.events().get(calendarId=cal, eventId=a.id, timeZone=tz).execute()   # 読む時刻を書く時刻の timeZone に揃える
    rem = [int(x) for x in a.reminders.split(",")] if a.reminders else None
    if any("=>" not in x for x in a.replace):
        sys.exit("--replace は '古い文=>新しい文' の形で書く")
    body = build_patch_body(cur, tz, start=a.start, end=a.end, summary=a.summary,
                            append_description=a.append_description, reminders=rem,
                            replace=[tuple(x.split("=>", 1)) for x in a.replace], recurrence=a.recurrence)
    s0 = cur["start"].get("dateTime", cur["start"].get("date", ""))
    e0 = cur["end"].get("dateTime", cur["end"].get("date", ""))
    rng = f"{s0[:16]}-{e0[11:16]}" if last_day(s0, e0) == s0[:10] else format_when(s0, e0)
    print(f"  対象: {cur.get('summary', '')}  {rng}")
    for k, v in body.items():
        if k in ("start", "end"):
            print(f"  {k}: {cur.get(k, {}).get('dateTime', '')[:16]} → {v['dateTime'][:16]}")
        elif k == "reminders":
            print(f"  reminders → {[o['minutes'] for o in v['overrides']]}")
        elif k == "recurrence":
            for x in cur.get("recurrence", []):
                print(f"  recurrence - {x}")
            for x in v:
                print(f"  recurrence + {x}")
        elif k == "description":
            for x in a.replace:
                print(f"  description を差し替え: {x}")
            if a.append_description:
                print(f"  description の末尾に追記: {a.append_description!r}")
        else:
            print(f"  {k}: {cur.get(k, '')!r} → {v!r}")
    if not a.apply:
        print("\n(dry-run。 --apply で実行)")
        return 0
    ev = svc.events().patch(calendarId=cal, eventId=a.id, body=body).execute()
    if "description" in body and (ev.get("description") or "").rstrip() != body["description"].rstrip():
        print("  ⚠️ 書いた後の説明が、 送った文と違う = 予定を開いて確かめる", file=sys.stderr)
        return 1
    print(f"  ✅ patched {ev['id']}")
    return 0


def cmd_delete(a) -> int:
    svc = get_service()
    cal = _cfg("CLAUDE_CALENDAR_ID")
    items = fetch(svc, cal, a.frm[:10], a.to)
    kill, keep = select_for_delete(items, a.match, a.protect, a.frm if "T" in a.frm else None)
    print("=== 残すもの ===")
    for e, why in keep:
        print(f"  {span_head(e['start'], e['end']):>5}  {mark_title(e['summary'], e)[:56]}   [{why}]")
    print("\n=== 消すもの ===")
    for e in kill:     # 日をまたぐ予定は期間も出す (= 前の日から続く予定を消すと気づける)。 欠席の予定も記録なので対象のまま、 印だけ付ける
        print(f"  {span_head(e['start'], e['end']):>5}  {mark_title(e['summary'], e)[:56]}")
    if not a.apply:
        print(f"\n(dry-run: {len(kill)} 件が対象。 --apply で実行)")
        return 0
    print()
    for e in kill:
        svc.events().delete(calendarId=cal, eventId=e["id"]).execute()
        print(f"  ✅ deleted {e['start'][11:16]} {e['id']}")
    print(f"\n{len(kill)} 件削除")
    return 0


# ---------------------------------------------------------------- selftest

def selftest() -> int:
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS: {label}")
        else:
            fail += 1
            print(f"  FAIL: {label}")

    w = parse_window("09:00-12:30")
    check(w == (540, 750), "T1: parse_window")
    check(compute_gaps([], w) == [(540, 750)], "T2: 予定ゼロなら窓全体が空き")
    check(compute_gaps([(540, 600)], w) == [(600, 750)], "T3: 頭が埋まる")
    check(compute_gaps([(700, 750)], w) == [(540, 700)], "T4: 尻が埋まる")
    check(compute_gaps([(600, 630), (660, 690)], w) == [(540, 600), (630, 660), (690, 750)],
          "T5: 中抜け 2 つ")
    check(compute_gaps([(600, 660), (630, 700)], w) == [(540, 600), (700, 750)],
          "T6: 重なる busy は merge される")
    check(compute_gaps([(500, 800)], w) == [], "T7: 窓を覆う block は空きゼロ (= 汚染の再現)")
    check(compute_gaps([(300, 400)], w) == [(540, 750)], "T8: 窓外の予定は無視")

    items = [
        {"id": "a", "start": "2030-01-12T16:30", "location": "A101", "summary": "X"},
        {"id": "b", "start": "2030-01-12T16:30", "location": "A101", "summary": "X"},
        {"id": "c", "start": "2030-01-12T16:30", "location": "A102", "summary": "Y"},
    ]
    d = find_duplicates(items)
    check(len(d) == 1 and sorted(d[0][1]) == ["a", "b"], "T9: 完全同一のみ重複")
    check(all("c" not in ids for _, ids in d), "T10: 同時刻の別候補は重複でない")

    ev = [
        {"id": "1", "start": "2030-01-10", "summary": "学会 会期"},
        {"id": "2", "start": "2030-01-10T14:30", "summary": "🎧 学会 甲講演"},
        {"id": "3", "start": "2030-01-10T15:15", "summary": "🎧 学会 乙講演"},
        {"id": "4", "start": "2030-01-10T21:00", "summary": "夜の打合せ"},
    ]
    kill, keep = select_for_delete(ev, match="学会", protect=None, cutoff="2030-01-10T14:45")
    kids = [e["id"] for e in kill]
    check(kids == ["3"], "T11: cutoff 後の一致分のみ削除対象")
    check("1" in [e["id"] for e, _ in keep], "T12: 終日 event は常に保護")
    check("4" in [e["id"] for e, _ in keep], "T13: match 外の別予定は保護")
    check("2" in [e["id"] for e, _ in keep], "T14: cutoff 前は保護")
    kill2, _ = select_for_delete(ev, match=None, protect="打合せ", cutoff=None)
    check("4" not in [e["id"] for e in kill2], "T15: protect 正規表現が効く")

    b = build_event_body({"summary": "s", "start": "2030-01-10T10:00",
                          "end": "2030-01-10T10:15"}, "Asia/Tokyo")
    check(b["reminders"]["overrides"][0]["minutes"] == 0, "T16: 既定 reminder が入る")
    check("location" not in b, "T17: 任意欄は無ければ入れない")
    try:
        build_event_body({"summary": "s", "start": "2030-01-10T10:00",
                          "end": "2030-01-10T09:00"}, "Asia/Tokyo")
        check(False, "T18: end<=start は ValueError")
    except ValueError:
        check(True, "T18: end<=start は ValueError")
    try:
        build_event_body({"start": "2030-01-10T10:00", "end": "2030-01-10T10:15"}, "Asia/Tokyo")
        check(False, "T19: summary 欠落は ValueError")
    except ValueError:
        check(True, "T19: summary 欠落は ValueError")

    try:
        check_range("2030-01-10", "2030-01-10")
        check(False, "T20: 同じ日付の --from/--to は空の範囲としてエラー")
    except ValueError:
        check(True, "T20: 同じ日付の --from/--to は空の範囲としてエラー")
    try:
        check_range("2030-01-10T14:45", "2030-01-11")
        check_range("2030-01-10", "2030-01-11")
        check(True, "T21: 正しい範囲は通る (時刻つきと日付だけの混在も)")
    except ValueError:
        check(False, "T21: 正しい範囲は通る (時刻つきと日付だけの混在も)")

    cur = {"summary": "s", "description": "前の記録",
           "start": {"dateTime": "2030-01-10T12:30:00+09:00"},
           "end": {"dateTime": "2030-01-10T13:10:00+09:00"}}
    pb = build_patch_body(cur, "Asia/Tokyo", end="2030-01-10T13:00", append_description="追記")
    check(pb["end"]["dateTime"].startswith("2030-01-10T13:00") and "start" not in pb,
          "T22: patch は指定した欄だけ入れる")
    check(pb["description"] == "前の記録\n\n追記", "T23: 説明は置き換えず末尾に足す")
    pb = build_patch_body(cur, "Asia/Tokyo", replace=[("前の", "今の"), ("今の記", "次の記")], append_description="追記")
    check(pb["description"] == "次の記録\n\n追記", "T23b: 説明の中の 1 か所の文を順に差し替え、 追記はその後に付く")
    for bad, desc in (("無い文", "前の記録"), ("", "前の記録"), ("同じ", "同じ。同じ。")):
        try:
            build_patch_body(dict(cur, description=desc), "Asia/Tokyo", replace=[(bad, "x")])
            check(False, f"T23c: {bad!r} の差し替え (0 か所か 2 か所) は ValueError")
        except ValueError:
            check(True, f"T23c: {bad!r} の差し替え (0 か所か 2 か所) は ValueError")
    try:
        build_patch_body(cur, "Asia/Tokyo", end="2030-01-10T12:00")
        check(False, "T24: 変更後の end <= start は ValueError")
    except ValueError:
        check(True, "T24: 変更後の end <= start は ValueError")
    try:
        build_patch_body(cur, "Asia/Tokyo")
        check(False, "T25: 指定なしの patch は ValueError")
    except ValueError:
        check(True, "T25: 指定なしの patch は ValueError")

    ex = [{"start": "2030-01-20", "summary": "式典 (学年暦)"}, {"start": "2030-01-20T09:00:00+09:00", "summary": "会議"},
          {"start": "2030-01-21", "summary": "別の日"}]
    hits = same_day_existing([{"start": "2030-01-20T10:00", "summary": "式典の手伝い"},
                              {"start": "2030-01-22T10:00", "summary": "空いている日"}], ex)
    check(len(hits) == 1 and hits[0][1] == ["終日 式典 (学年暦)", "09:00 会議"],
          "T26: add の前に同じ日の既存の予定 (終日と時刻つき) を並べる、 別の日と空いている日は出さない")

    # 複数日の予定 (実測: 開始日だけを出した一覧から、 期間の途中の日を空きとして人に出した)
    check(format_when("2030-01-10T09:00:00+09:00", "2030-01-10T10:30:00+09:00") == "2030-01-10 09:00-10:30",
          "T27: 1 日の時刻つきの予定の表示は変わらない")
    check(format_when("2030-01-10", "2030-01-11") == "2030-01-10    終日     ",
          "T28: 1 日の終日の予定の表示は変わらない")
    check(format_when("2030-01-07", "2030-01-12") == "2030-01-07〜01-11 終日",
          "T29: 複数日の終日の予定は終わりの日も出す (API の end は排他 = その前日が最後の日)")
    check(format_when("2030-01-10T22:00:00+09:00", "2030-01-11T02:00:00+09:00")
          == "2030-01-10 22:00〜01-11 02:00", "T30: 複数日の時刻つきの予定は終わりの日と時刻も出す")
    check(format_when("2030-01-10T22:00:00+09:00", "2030-01-11T00:00:00+09:00") == "2030-01-10 22:00-00:00",
          "T31: 翌日 0:00 ちょうどに終わる予定は 1 日の予定のまま")
    check(format_when("2030-12-30", "2031-01-03") == "2030-12-30〜2031-01-02 終日",
          "T32: 年をまたぐ予定は終わりの日に年も出す")
    check(event_days("2030-01-07", "2030-01-12")
          == ["2030-01-07", "2030-01-08", "2030-01-09", "2030-01-10", "2030-01-11"]
          and event_days("2030-01-10T22:00:00+09:00", "2030-01-11T00:00:00+09:00") == ["2030-01-10"],
          "T33: 予定が掛かる日 = 開始日から最後の日まで")
    ex2 = [{"start": "2030-01-07", "end": "2030-01-12", "summary": "集中の行事"},
           {"start": "2030-01-20T22:00:00+09:00", "end": "2030-01-21T02:00:00+09:00", "summary": "夜通しの作業"}]
    hits2 = same_day_existing([{"start": "2030-01-09T10:00", "end": "2030-01-09T11:00", "summary": "期間の途中"},
                               {"start": "2030-01-12T10:00", "end": "2030-01-12T11:00", "summary": "期間の翌日"},
                               {"start": "2030-01-21T09:00", "end": "2030-01-21T10:00", "summary": "翌朝"}], ex2)
    check([h[1] for h in hits2] == [["終日 01-07〜01-11 集中の行事"], ["01-20 22:00〜01-21 02:00 夜通しの作業"]],
          "T34: add の前の一覧は、 複数日の既存の予定を期間に入る日すべてで期間つきで出す (翌日には出さない)")
    hits3 = same_day_existing(
        [{"start": "2030-01-08T23:00", "end": "2030-01-09T01:00", "summary": "日をまたぐ"}],
        [{"start": "2030-01-09T09:00:00+09:00", "end": "2030-01-09T10:00:00+09:00", "summary": "翌日の会議"}])
    check(hits3 == [("2030-01-08〜01-09 日をまたぐ", ["01-09 09:00 翌日の会議"])],
          "T35: 足す予定が複数日なら、 掛かる日すべての既存の予定を日付つきで出す")
    busy, allday = day_busy([
        {"start": "2030-01-10T09:00:00+09:00", "end": "2030-01-12T12:00:00+09:00", "summary": "3 日の合宿"},
        {"start": "2030-01-20T22:00:00+09:00", "end": "2030-01-21T00:00:00+09:00", "summary": "夜"},
        {"start": "2030-01-07", "end": "2030-01-12", "summary": "集中の行事"}])
    check(busy.get("2030-01-10") == [(540, 1440)] and busy.get("2030-01-11") == [(0, 1440)]
          and busy.get("2030-01-12") == [(0, 720)] and compute_gaps(busy.get("2030-01-11", []), w) == [],
          "T36: gaps は複数日の時刻つきの予定を掛かる日すべてで busy にする (間の日は 1 日中)")
    check(busy.get("2030-01-20") == [(1320, 1440)] and "2030-01-21" not in busy,
          "T37: 翌日 0:00 に終わる予定は開始日の 24:00 まで busy、 翌日には掛けない")
    check(all(allday.get(d) == ["終日 01-07〜01-11 集中の行事"] for d in event_days("2030-01-07", "2030-01-12"))
          and "2030-01-09" not in busy,
          "T38: 終日の予定は busy に入れず、 掛かる日すべてに期間つきの見出しを出す")

    class _Svc:   # events().list(**kw).execute() の kw を記録するだけの偽物 (API は叩かない)
        def __init__(self):
            self.calls: list[dict] = []
        def events(self):
            return self
        def list(self, **kw):
            self.calls.append(kw)
            return self
        def execute(self):
            return {"items": []}
    fs, saved = _Svc(), os.environ.pop("CLAUDE_CALENDAR_TZ", None)
    try:
        fetch(fs, "cal", "2030-01-10", "2030-01-11")
    finally:
        if saved is not None:
            os.environ["CLAUDE_CALENDAR_TZ"] = saved
    check(bool(fs.calls) and fs.calls[0].get("timeZone") == "Asia/Tokyo",
          "T39: 読むときも timeZone を渡す (無いと calendar の timeZone で返り、 UTC の calendar は 9 時間ずれる)")

    dl = desc_lines({"created": "2030-01-09T03:00:00.000Z", "description": "出所: 甲\n\n接続: 乙\n"})
    check(dl == [f"{'':>17}  created=2030-01-09T03:00:00.000Z", f"{'':>17}  | 出所: 甲", f"{'':>17}  | 接続: 乙"],
          "T40: list --desc は作られた時刻と説明欄の空でない行を、 字下げした続きの行で出す")
    check(desc_lines({"description": "", "created": ""}) == [], "T41: 説明欄も時刻も無ければ行を足さない")
    check(all(ln.startswith(" ") for ln in dl), "T42: --desc の行はどれも字下げで始まる (予定の行の形を読む呼び元が拾わない)")
    ml = matched_lines({"description": "出所: 甲<br>持ち物: 乙\n\n接続: 丙\n"}, re.compile("持ち物"))
    check([ln.strip() for ln in ml] == ["| 持ち物: 乙"] and all(ln.startswith(" ") for ln in ml)
          and matched_lines({"description": ""}, re.compile("持ち物")) == [],
          "T43: --show-lines は説明欄の当たる行だけを、 字下げした行で出す (HTML の改行も行に切る)")

    # 持ち主が欠席 (declined) の予定 (= 招待客の居る予定を持ち主が消した形、 実測)。 4 つの形 = 欠席 / 出席 / attendees 無し /
    # cancelled (cancelled は events.list が既定で返さない = fetch の段で既に無い。 ここでは来ても数えないことだけ見る)
    fe = _Svc()
    fe.execute = lambda: {"items": [
        {"id": "d", "status": "confirmed", "summary": "収録", "start": {"dateTime": "2030-01-14T21:00:00+09:00"},
         "end": {"dateTime": "2030-01-14T22:00:00+09:00"},
         "attendees": [{"email": "guest@example.com", "responseStatus": "needsAction"},
                       {"email": "cal@example.com", "self": True, "organizer": True, "responseStatus": "declined"}]},
        {"id": "a", "status": "confirmed", "summary": "会議", "start": {"dateTime": "2030-01-14T10:00:00+09:00"},
         "end": {"dateTime": "2030-01-14T11:00:00+09:00"},
         "attendees": [{"email": "cal@example.com", "self": True, "responseStatus": "accepted"}]},
        {"id": "n", "status": "confirmed", "summary": "自分だけ", "start": {"dateTime": "2030-01-14T13:00:00+09:00"},
         "end": {"dateTime": "2030-01-14T14:00:00+09:00"}},
    ]}
    got = fetch(fe, "cal", "2030-01-14", "2030-01-15")
    st = {e["id"]: e["self_status"] for e in got}
    check(st == {"d": "declined", "a": "accepted", "n": None}, "T43: fetch は持ち主の参加の状態 (self_status) を持たせる")
    busy, allday = day_busy(got + [{"id": "c", "status": "cancelled", "summary": "消した予定",
                                    "start": "2030-01-14T15:00:00+09:00", "end": "2030-01-14T16:00:00+09:00"}])
    check(sorted(busy.get("2030-01-14", [])) == [(600, 660), (780, 840)],
          "T44: gaps の busy に欠席・cancelled の予定は入らず、 出席と attendees 無しは入る")
    check(allday.get("2030-01-14") == ["21:00-22:00 (欠席) 収録", "15:00-16:00 消した予定"],
          "T45: 欠席の予定は「(欠席)」 の印つきの見出しで、 空きの計算に入れていない側に出る")
    sd = same_day_existing([{"summary": "新しい予定", "start": "2030-01-14T18:00", "end": "2030-01-14T19:00"}], got)
    check(sd and "21:00 (欠席) 収録" in sd[0][1] and "10:00 会議" in sd[0][1],
          "T46: add の前の同じ日の一覧は欠席の予定を消さずに印を付けて出す")
    check([mark_title(e["summary"], e) for e in got] == ["(欠席) 収録", "会議", "自分だけ"],
          "T47: list の題は欠席の予定にだけ「(欠席)」 が付く")

    # 繰り返し (実測: EXDATE の時刻が開始時刻と違うと、 除外が黙って効かない)
    def raises(fn, *x, **k):
        try:
            fn(*x, **k)
        except ValueError:
            return True
        return False
    tz9 = "Asia/Tokyo"
    rr = "RRULE:FREQ=WEEKLY;BYDAY=WE;UNTIL=20300327T070000Z"
    ex9 = "EXDATE;TZID=Asia/Tokyo:20300116T160000,20300213T160000"
    sp = {"summary": "s", "start": "2030-01-09T16:00", "end": "2030-01-09T17:00", "recurrence": [rr, ex9]}

    def bad(*lines):
        return raises(build_event_body, dict(sp, recurrence=list(lines)), tz9)
    check(build_event_body(sp, tz9)["recurrence"] == [rr, ex9], "T48: spec の recurrence はそのまま body に入る")
    check("recurrence" not in build_event_body({k: v for k, v in sp.items() if k != "recurrence"}, tz9),
          "T49: 無ければ body に入れない")
    check(not bad(rr, "EXDATE:20300116T070000Z"), "T50: UTC で書いた除外日も、 開始時刻に直して同じなら通る")
    check(bad(rr, ex9.replace("T1600", "T1635")), "T51: 除外日の時刻が開始時刻と違えば止める")
    check(bad(ex9), "T52a: RRULE の行が無ければ止める")
    check(bad(rr, "FREQ=WEEKLY"), "T52b: 行の形が違えば止める")
    check(bad(rr.replace("T070000Z", "")), "T52c: UTC の時刻でない UNTIL は止める")
    check(bad(rr.replace("BYDAY=WE", "BYDAY=TH")), "T52d: 開始日の曜日が BYDAY に無ければ止める")
    check(bad(rr, "EXDATE;VALUE=DATE:20300116"), "T52e: 日付だけの除外日は止める")
    ser = {"summary": "s", "start": {"dateTime": "2030-01-09T16:00:00+09:00"},
           "end": {"dateTime": "2030-01-09T17:00:00+09:00"}, "recurrence": [rr, ex9]}
    pb = build_patch_body(ser, tz9, start="2030-01-09T16:35", end="2030-01-09T17:35")
    check(pb.get("recurrence") == [rr.replace("T070000Z", "T145959Z"), ex9.replace("T1600", "T1635")]
          and check_recurrence(pb["recurrence"], "2030-01-09T16:35", tz9) == pb["recurrence"],
          "T53: 開始時刻だけを変えると、 除外日の時刻も動き、 終わりの日の 1 回は消えない")
    pb = build_patch_body(dict(ser, recurrence=[rr.replace("T07", "T05")]), tz9, start="2030-01-09T13:00")
    check(pb.get("recurrence") == ["RRULE:FREQ=WEEKLY;BYDAY=WE;UNTIL=20300326T145959Z"],
          "T54: 前から入っていない終わりの日は、 早い時刻に変えても増えない")
    check("recurrence" not in build_patch_body(ser, tz9, end="2030-01-09T17:30"),
          "T55: 終わりの時刻だけなら繰り返しの行に触らない")
    check(raises(build_patch_body, ser, tz9, start="2030-01-10T16:00", end="2030-01-10T17:00"),
          "T56: 日付をずらすのに行の指定が無ければ止める")
    check(raises(build_patch_body, dict(ser, recurringEventId="p"), tz9, recurrence=[rr]),
          "T57: 繰り返しの 1 回だけの id に行を書かない")

    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 1 if fail else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--selftest", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    def common(q):
        q.add_argument("--from", dest="frm", required=True)
        q.add_argument("--to", required=True)

    q = sub.add_parser("list"); common(q); q.add_argument("--ids", action="store_true")
    q.add_argument("--desc", action="store_true", help="作られた時刻と説明欄を、 予定の行の下に字下げした行で出す")
    q.add_argument("--show-lines", dest="show_lines", metavar="REGEX",
                   help="説明欄のうち当たる行だけを、 予定の行の下に字下げした行で出す (--desc があれば全文が出るので使わない)")
    q = sub.add_parser("gaps"); common(q)
    q.add_argument("--windows", default="09:00-12:30,13:30-17:30")
    q = sub.add_parser("dups"); common(q)
    q = sub.add_parser("add")
    q.add_argument("--spec", required=True); q.add_argument("--apply", action="store_true")
    q = sub.add_parser("patch")
    q.add_argument("--id", required=True)
    q.add_argument("--start"); q.add_argument("--end"); q.add_argument("--summary")
    q.add_argument("--append-description", dest="append_description")
    q.add_argument("--replace", action="append", default=[], metavar="古い文=>新しい文", help="説明の中に 1 か所だけ在る文を差し替える")
    q.add_argument("--reminders", help="分の list (例 0,15,60,120,1440)")
    q.add_argument("--recurrence", action="append", metavar="RRULE:…",
                   help="繰り返しの行を全部書いて置き換える (RRULE / EXDATE / RDATE、 行ごとに 1 回)")
    q.add_argument("--apply", action="store_true")
    q = sub.add_parser("delete"); common(q)
    q.add_argument("--match"); q.add_argument("--protect")
    q.add_argument("--apply", action="store_true")

    a = p.parse_args()
    if a.selftest:
        return selftest()
    if not a.cmd:
        p.print_help()
        return 1
    if a.cmd in ("list", "gaps", "dups", "delete"):
        try:
            check_range(a.frm, a.to)
        except ValueError as e:
            print(f"❌ {e}", file=sys.stderr)
            return 2
    return {"list": cmd_list, "gaps": cmd_gaps, "dups": cmd_dups,
            "add": cmd_add, "patch": cmd_patch, "delete": cmd_delete}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
