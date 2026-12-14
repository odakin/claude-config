#!/usr/bin/env python3
"""calendar_attendance.py — 予定表の持ち主がその予定を欠席 (declined) にしているかの判定 (python3 calendar_attendance.py で selftest)

招待客の居る予定を持ち主が消すと、 予定は消えずに持ち主の欠席として残ることがある (実測)。 残った予定は
status = confirmed のままで、 attendees の self: true の人の responseStatus だけが declined になる。 status しか
見ない道具は、 持ち主が消したつもりの予定を一覧・空き・重なり・近い知らせに生きた予定として出す。
規約と仕組みの候補 = conventions/google-api-direct-access.md#calendar-self-declined。

読む道具の使い方 (判定はここ 1 か所。 道具ごとに attendees を読み直さない):
- 重なり・空き・近い知らせ・出欠の候補: counts_as_live(event) が False の予定を数えない
- 人が読む一覧: 消さずに mark_title(title, event) で印を付けて出す (消したつもりの予定が残っていると分かるように。
  黙って隠さない)
- 予定の記録を扱う操作 (重複探し・削除の対象選び・別の写しとの突き合わせ): 記録としては在るので、 外すかは道具ごとに決める

受け取る形 (どちらでもよい):
- Google Calendar API の event (events.list / events.get の item) = attendees の self: true の人の responseStatus
- 読む道具が正規化した dict の "self_status" (Google の responseStatus と同じ語 = accepted / declined / tentative /
  needsAction)。 attendees を持たない形はこの欄で渡す。 欄が無ければ判定しない (= 生きた予定)
- attendees が名前の文字列の list (cal-export の書き出しの形) は判定に使わない (自分が誰かが分からない)

⚠️ self は「この写しが載っている calendar」 を指す (Google の定義)。 同じ予定が別の calendar にも載っていれば、
その写しはその calendar の参加の状態で決まる。
"""
from __future__ import annotations

DECLINED = "declined"
DECLINED_MARK = "(欠席)"


def self_response(event) -> str | None:
    """その写しの持ち主の参加の状態 (Google の語)。 分からなければ None。"""
    if not isinstance(event, dict):
        return None
    st = event.get("self_status")
    if isinstance(st, str) and st:
        return st
    for a in event.get("attendees") or []:
        if isinstance(a, dict) and a.get("self"):
            rs = a.get("responseStatus")
            return rs if isinstance(rs, str) and rs else None
    return None


def is_self_declined(event) -> bool:
    return self_response(event) == DECLINED


def is_cancelled(event) -> bool:
    return isinstance(event, dict) and event.get("status") == "cancelled"


def counts_as_live(event) -> bool:
    """重なり・空き・近い知らせ・出欠の候補に数えるか (消された予定と、 持ち主が欠席の予定は数えない)。"""
    return not (is_cancelled(event) or is_self_declined(event))


def mark_title(title, event) -> str:
    """人が読む一覧の題。 持ち主が欠席の予定だけ頭に印を付ける (二重には付けない)。"""
    t = str(title or "")
    if not is_self_declined(event) or t.startswith(DECLINED_MARK):
        return t
    return f"{DECLINED_MARK} {t}" if t else DECLINED_MARK


def selftest() -> int:
    fails = 0

    def check(cond, label):
        nonlocal fails
        print(("PASS: " if cond else "FAIL: ") + label)
        fails += 0 if cond else 1

    declined = {"status": "confirmed", "summary": "収録",
                "attendees": [{"email": "guest@example.com", "responseStatus": "needsAction"},
                              {"email": "cal@example.com", "self": True, "organizer": True, "responseStatus": "declined"}]}
    accepted = {"status": "confirmed", "summary": "会議",
                "attendees": [{"email": "me@example.com", "self": True, "responseStatus": "accepted"},
                              {"email": "guest@example.com", "responseStatus": "declined"}]}
    no_attendees = {"status": "confirmed", "summary": "自分だけの予定"}
    cancelled = {"status": "cancelled", "summary": "消した予定"}
    check(is_self_declined(declined) and not counts_as_live(declined), "T1 自分が declined の予定は数えない")
    check(counts_as_live(accepted) and not is_self_declined(accepted), "T2 自分が accepted なら数える (招待客の declined は見ない)")
    check(counts_as_live(no_attendees) and self_response(no_attendees) is None, "T3 attendees の無い予定は数える")
    check(not counts_as_live(cancelled) and not is_self_declined(cancelled), "T4 cancelled は数えないが欠席の印は付けない")
    check(mark_title("収録", declined) == "(欠席) 収録", "T5 欠席の予定の題に印")
    check(mark_title("(欠席) 収録", declined) == "(欠席) 収録", "T6 印は二重に付けない")
    check(mark_title("会議", accepted) == "会議" and mark_title("消した予定", cancelled) == "消した予定", "T7 欠席でない題はそのまま")
    check(is_self_declined({"title": "x", "self_status": "declined"}), "T8 正規化した dict の self_status")
    check(counts_as_live({"title": "x", "self_status": "accepted"}), "T9 self_status accepted は数える")
    check(counts_as_live({"title": "x", "attendees": ["相手の名前"]}), "T10 名前の文字列の attendees (cal-export の形) は判定に使わない")
    check(counts_as_live({"attendees": [{"self": True}]}), "T11 responseStatus の無い self は判定しない")
    check(counts_as_live(None) and mark_title(None, None) == "", "T12 dict でないものは数える側に倒す (読み手の既存の扱いを変えない)")
    print(f"calendar_attendance selftest: {12 - fails}/12 passed")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(selftest())
