#!/usr/bin/env python3
"""owner-answer-after-shown.py — 本人の答えが、 file の名と値 (SHA-256 の頭など) を見せた返事の後に来たかを、 会話記録で照らす

守られた file を本人の答えで当てた提出の検収で使う。 「当てて」「両方当てる」 のような短い答えは、 何を見せた後の
発言かで意味が決まる = 発言が在ること (scripts/lib/owner_turn.py --quote) だけでなく、 その直前の返事が当てた物を
名指していたかを会話記録で確かめる。 当てる段では守りの道具が同じことを照らす (agent-rule-ownership.md#approval)。 この道具は、
その記録が手元に無い検収係が、 提出の言う答えを後から確かめるためのもの。

判定: --answer の語を含む本人の発言ごとに、 1 つ前の本人の発言とその答えの間にある返事を読み、 --shown の語が全部
1 つの返事に揃っていれば「見せた後」。 返事 = 本人に見えた文 1 つ (返事の本文の 1 かたまりか、 次の一手の欄の recap と
ask)。 tool の入力と思考は含めない。 名が 1 つの返事・値が別の返事にあっても、 揃ったことにしない。
終了値: 最後に当たった答えが見せた後 = 0 / 見せていない = 1 / 会話記録か発言が無い = 2。 返事の本文は出さない
(時刻と、 揃った語だけ)。

読むだけ。 会話記録のある機械でだけ回る (本人の発言の見分け = lib/owner_turn.py の owner_entries)。
使い方:
  python3 owner-answer-after-shown.py --session <窓の id の頭> --answer 両方当てる --shown cbde1e8b --shown 4fc886c0
  python3 owner-answer-after-shown.py --selftest
"""
import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "lib"))
import owner_turn  # noqa: E402


def replies(path):
    """(時刻, 本人に見えた文 1 つ) を順に。"""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict) or e.get("type") != "assistant" or e.get("isSidechain"):
                continue
            ts, content = e.get("timestamp") or "", (e.get("message") or {}).get("content") or []
            for c in [{"type": "text", "text": content}] if isinstance(content, str) else content:
                if not isinstance(c, dict):
                    continue
                text = ""
                if c.get("type") == "text":
                    text = str(c.get("text") or "")
                elif c.get("type") == "tool_use" and str(c.get("name", "")).endswith("__wrap_up"):
                    inp = c.get("input") if isinstance(c.get("input"), dict) else {}
                    text = " ".join(str(inp.get(k) or "") for k in ("recap", "ask"))
                if text.strip():
                    yield ts, text


def judge(path, answer, shown):
    """[(答えの時刻, 見せた返事の時刻 か None)]"""
    own = owner_turn.owner_entries(path)
    said = list(replies(path))
    out = []
    for i, e in enumerate(own):
        if answer not in e["text"]:
            continue
        start = own[i - 1]["ts"] if i else ""
        hit = [ts for ts, text in said if start < ts < e["ts"] and all(w in text for w in shown)]
        out.append((e["ts"], hit[-1] if hit else None))
    return out


def selftest():
    ok = True

    def user(ts, text):
        return {"type": "user", "timestamp": ts, "origin": {"kind": "human"}, "promptSource": "typed",
                "message": {"role": "user", "content": text}}

    def reply(ts, *texts, **kw):
        return dict({"type": "assistant", "timestamp": ts, "message": {"role": "assistant", "content": [
            {"type": "text", "text": t} for t in texts]}}, **kw)

    def box(ts, recap, ask):
        return {"type": "assistant", "timestamp": ts, "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "x", "name": "mcp__x__wrap_up", "input": {"recap": recap, "ask": ask}}]}}

    def case(name, want, *rows):
        nonlocal ok
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.jsonl")
            with open(p, "w", encoding="utf-8") as fh:
                fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            got = [bool(h) for _, h in judge(p, "当てて", ["a.py", "abc12345"])]
        if got != want:
            ok = False
            print("FAIL", name, got)

    t = "2000-01-01T00:0{}:00Z".format
    case("見せる前・見せた後・前の答えより前に見せただけ", [False, True, False],
         user(t(0), "直して"), reply(t(1), "直します"), user(t(2), "当てて"), reply(t(3), "a.py (abc12345) を当てます"),
         user(t(4), "当てて"), reply(t(5), "b.py の値は後で"), user(t(6), "当てて"))
    case("次の一手の欄で見せた", [True], user(t(0), "直して"), box(t(1), "a.py の直し", "候補 abc12345 を当てますか"), user(t(2), "当てて"))
    case("名と値が別の返事", [False], user(t(0), "直して"), reply(t(1), "a.py の件です", "値は abc12345"), user(t(2), "当てて"))
    case("sub-agent の文は見せたことにしない", [False], user(t(0), "直して"), reply(t(1), "a.py abc12345", isSidechain=True), user(t(2), "当てて"))
    print("selftest:", "OK" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--session", help="会話記録の窓の id (頭 8 字でよい)")
    ap.add_argument("--answer", help="本人の発言に含まれる語")
    ap.add_argument("--shown", action="append", default=[], help="1 つの返事に揃っているべき語 (file の名・SHA-256 の頭、 複数可)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not (a.session and a.answer and a.shown):
        ap.error("--session・--answer・--shown が要る")
    path = owner_turn.transcript_for(a.session)
    if not path:
        print("会話記録が引けない:", a.session)
        return 2
    rows = judge(path, a.answer, a.shown)
    if not rows:
        print("その語を含む本人の発言が無い")
        return 2
    for ts, hit in rows:
        print(f"答え {ts} ← " + (f"見せた返事 {hit} ({'・'.join(a.shown)})" if hit else "見せた返事が無い"))
    return 0 if rows[-1][1] else 1


if __name__ == "__main__":
    sys.exit(main())
