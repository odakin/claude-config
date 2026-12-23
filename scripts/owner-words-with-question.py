#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""owner-words-with-question.py — ある session で本人が打った発言を、 その時に画面に出ていた問いとボタン、 直前の返事と並べて出す (裁定・決定を台帳に写す係の 1 行)。--selftest 内蔵。

なぜ: 本人の答えは「その形にする」「入れる」 のように短く、 何への答えかは画面の問いと直前の返事にしかない。 台帳に写す窓は答えた窓と
別のことが多く、 渡しの message に書かれた問いは言い換えになりうる。 会話記録から 3 つ (発言・問い・返事) を一緒に引く code を、 写すたびに
その場で書いていた (実測)。

使い方:
  owner-words-with-question.py <session id か先頭の数文字> [<session> …] [--since <時刻>] [--last N] [--reply N]
    --since   この時刻から後の発言だけ (この機械の時刻 "2026-01-31 14:05" か、 +00:00・Z つきの ISO)
    --last    後ろから N 件だけ
    --reply   直前の返事を頭から N 字出す (既定 600、 0 = 全文、 -1 = 出さない)
  owner-words-with-question.py --selftest

出すもの (1 件ごと): 時刻 / 発言の全文 (そのまま) / 問い = その前に最後に出た箱 (`*__wrap_up`) の ask とボタン、 出た時刻 / 直前の返事の頭
⚠️ 問いは「最後に出た箱」 で、 答えの相手とは限らない。 箱の後に自動の turn (別の session の message・背景の知らせ) が始まっていれば
   「箱はその後で画面から消えた」 と書く = 発言が答えているのは返事の本文の問いかもしれない。 写す前に返事を読む。
発言の読み方の正本 = scripts/lib/owner_turn.py (本人が打った文だけ。 turn の途中に打った文も入る)。
記録に無い発言を数えるのは owner-words-in-record.py、 答えの無い箱を並べるのは session-open-questions-report.py。
終了値: 0 / 1 = 発言が 0 件 / 2 = 会話記録が見つからない・使い方の誤り
"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import owner_turn  # noqa: E402


def when(ts):
    try:
        return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_since(s):
    t = when(s)
    if t is None:
        raise ValueError("--since が時刻として読めない: %s" % s)
    return t if t.tzinfo else t.astimezone()


def scan(path):
    """[{ts, text, ask, buttons, asked, gone, reply}] 時刻順"""
    out, box, reply = [], None, ""
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("isSidechain"):
            continue
        if e.get("type") == "assistant":
            content = (e.get("message") or {}).get("content")
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and str(b.get("text", "")).strip():
                    reply = b["text"].strip()
                elif b.get("type") == "tool_use" and str(b.get("name", "")).endswith("wrap_up"):
                    given = b.get("input") or {}
                    box = {"ask": str(given.get("ask") or "").strip(), "asked": e.get("timestamp"), "gone": False,
                           "buttons": [str(a.get("label") or a.get("action") or "") for a in given.get("actions") or [] if isinstance(a, dict)]}
            continue
        said = owner_turn.owner_text(e)
        if said.strip():
            out.append(dict({"ts": e.get("timestamp"), "text": said.strip(), "reply": reply},
                            **(box or {"ask": "", "asked": None, "gone": False, "buttons": []})))
        elif e.get("type") == "user" and box and _starts_turn(e):
            box = dict(box, gone=True)
    return out


def _starts_turn(e):
    """本人の発言でない turn の入口か (道具の結果と hook の差し戻しは同じ turn の続き)"""
    content = (e.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return False
        content = "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict))
    text = str(content or "").lstrip()
    return bool(text) and "Stop hook feedback" not in text[:400] and not e.get("isCompactSummary")


def local(ts):
    t = when(ts)
    return t.astimezone().strftime("%Y-%m-%d %H:%M:%S") if t else "?"


def render(items, reply_chars, out=None):
    out = out or sys.stdout
    for x in items:
        print("── %s" % local(x["ts"]), file=out)
        print("発言: 「%s」" % x["text"], file=out)
        if x["ask"]:
            print("画面の問い (%s): 「%s」  ボタン = %s%s" % (local(x["asked"])[11:], x["ask"], " / ".join(b for b in x["buttons"] if b) or "無し",
                  "\n  ⚠️ 箱はその後で画面から消えた (自動の turn が始まった)" if x["gone"] else ""), file=out)
        else:
            print("画面の問い: 無し" + (" (最後の箱に問いが無い)" if x["asked"] else ""), file=out)
        if reply_chars >= 0 and x["reply"]:
            r = x["reply"] if reply_chars == 0 else x["reply"][:reply_chars]
            print("直前の返事%s:\n    %s" % ("" if len(r) == len(x["reply"]) else " (頭 %d 字 / 全 %d 字)" % (len(r), len(x["reply"])),
                                     r.replace("\n", "\n    ")), file=out)
        print(file=out)


def selftest():
    bad = []

    def ok(name, cond):
        print(("ok   " if cond else "FAIL ") + name)
        if not cond:
            bad.append(name)

    def human(t, ts):
        return {"type": "user", "origin": {"kind": "human"}, "timestamp": ts, "message": {"content": t}}

    def say(t, ts, ask=None, labels=()):
        c = [{"type": "text", "text": t}]
        if ask is not None:
            c.append({"type": "tool_use", "name": "mcp__x__wrap_up", "input": {"recap": "r", "ask": ask, "actions": [{"label": l} for l in labels]}})
        return {"type": "assistant", "timestamp": ts, "message": {"content": c}}

    rows = [
        human("案を出して", "2026-01-01T00:00:00Z"),
        say("案 A と案 B。", "2026-01-01T00:01:00Z", "案 A にしますか？", ["A にする", "まだ"]),
        {"type": "user", "timestamp": "2026-01-01T00:01:01Z", "message": {"content": [{"type": "tool_result", "content": "box shown"}]}},
        human("A にする", "2026-01-01T00:02:00Z"),
        say("当てました。", "2026-01-01T00:03:00Z", "次は図を直しますか？", ["直す"]),
        {"type": "user", "origin": {"kind": "peer"}, "timestamp": "2026-01-01T00:04:00Z", "message": {"content": "Another Claude session sent a message: x"}},
        say("別の窓の便を読みました。", "2026-01-01T00:05:00Z"),
        human("それで\nいい", "2026-01-01T00:06:00Z"),
    ]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.jsonl")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\nbroken\n")
        got = scan(p)
    ok("本人の発言だけを 3 件", [x["text"] for x in got] == ["案を出して", "A にする", "それで\nいい"])
    ok("最初の発言には問いが無い", got and got[0]["ask"] == "" and got[0]["asked"] is None)
    ok("答えに、 画面の問いとボタンが付く", got[1]["ask"] == "案 A にしますか？" and got[1]["buttons"] == ["A にする", "まだ"] and not got[1]["gone"])
    ok("道具の結果は、 箱を消したと数えない", not got[1]["gone"])
    ok("別の session の便の後は、 箱が消えたと書く", got[2]["ask"] == "次は図を直しますか？" and got[2]["gone"])
    ok("直前の返事", got[1]["reply"] == "案 A と案 B。" and got[2]["reply"] == "別の窓の便を読みました。")
    import io
    buf = io.StringIO()
    render(got[1:], 3, buf)
    ok("出力 = 発言は全文、 返事は頭だけ", "発言: 「それで\nいい」" in buf.getvalue() and "(頭 3 字 / 全 " in buf.getvalue() and "消えた" in buf.getvalue())
    ok("時刻の読み", parse_since("2026-01-01T00:00:00Z") == parse_since("2026-01-01T09:00:00+09:00") and parse_since("2026-01-01 09:00").tzinfo is not None)
    print("ALL PASS" if not bad else "%d FAILED" % len(bad))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session", nargs="*")
    ap.add_argument("--since")
    ap.add_argument("--last", type=int, default=0)
    ap.add_argument("--reply", type=int, default=600)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.session:
        ap.error("session の id が要る")
    try:
        since = parse_since(a.since) if a.since else None
    except ValueError as e:
        ap.error(str(e))
    n = 0
    for s in a.session:
        path = owner_turn.transcript_for(s)
        if not path:
            print("会話記録が見つからない (か 1 つに決まらない): %s" % s, file=sys.stderr)
            return 2
        items = [x for x in scan(path) if since is None or (when(x["ts"]) and when(x["ts"]) >= since)]
        items = items[-a.last:] if a.last else items
        print("記録: %s (%d 件)\n" % (path, len(items)))
        render(items, a.reply)
        n += len(items)
    return 0 if n else 1


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8")
    sys.exit(main())
