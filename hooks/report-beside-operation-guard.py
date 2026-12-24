#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""report-beside-operation-guard.py — PreToolUse(SendMessage): 掲示板の submit・accept・revise と、 それを「済んだ」 と書いた便を同じ応答に並べた形を止める

Why:
  並べた呼び出しは、 前の結果を見ずに走る。 操作が断られても「提出しました」 が相手に届く (実測: ほとんどが掲示板の操作で、
  規則の文ができた後も続いた = 文を足しても減らなかった)。 規則の正本 = conventions/multi-session-coordination.md#report-after-result。
  commit・push は見ない (広げると止まる便が大きく増え、 防げるものはほとんど増えなかった、 実測)。

述語 (3 つがそろったら止める):
  1. 便の文が、 掲示板の操作を済んだと言う (「提出しました」「受け取りました」「差し戻しました」・submitted / accepted など)。 言わない便は
     ここで通す = 待たせない
  2. 同じ応答 (会話記録の message.id が同じ) に、 同じ種類の操作の Bash がある (提出の便 × submit、 受け取りの便 × accept、 差し戻しの便 × revise)
  3. 便が名指す event の id が、 前の応答の結果に「posted」 と出ていない (出ていれば、 前に確かめた操作の知らせ)

会話記録を待つ:
  hook が走る瞬間には、 並んだ呼び出しも自分の呼び出しも、 まだ会話記録に載っていない (実測)。 応答が書き終わると 0.1〜0.6 秒で
  まとめて載る (実測、 desktop の窓でも同じ順) ので、 自分の tool_use_id が載るまで最大 WAIT_S 秒待って読む。 載らなければ通す。

出力: exit 2 + 直し方 (model に届く)。 止める手間 = 次の応答で送り直すだけ。 読めない入力・記録は黙って通す (fail-open)。
部品: 会話記録の末尾 TAIL_BYTES だけを読む。
opt-out: なし (言い方を変えて通さず、 結果を読んでから送る)。
self-test: python3 hooks/report-beside-operation-guard.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

WAIT_S = float(os.environ.get("REPORT_BESIDE_WAIT_S") or 2.0)      # 試験用に縮められる
TAIL_BYTES = 3_000_000
SAYS = {
    "submit": re.compile(r"(?:再?提出|submit)[^。\n]{0,25}?(?:しました|した[。、 ]|した$|済み|済ませ)|\b(?:re)?submitted\b", re.I | re.M),
    "accept": re.compile(r"(?:受け取り|受領|accept)[^。\n]{0,12}?(?:ました|した[。、 ]|した$|済み)|\baccepted\b", re.I | re.M),
    "revise": re.compile(r"(?:差し?戻|revise)[^。\n]{0,12}?(?:ました|した[。、 ]|した$|済み)|\b(?:revised|returned for)\b", re.I | re.M),
}
WORDS = re.compile(r"""board\.py["']?((?:[ \t]+(?:"[^"]*"|'[^']*'|[^\s;|&"']+)){1,60})""")
EVENT = re.compile(r"\b\d{8}T\d{6}Z-[a-z]+-[0-9a-f]{6}\b")


def operations(cmd):
    """command の中の board.py の起動のうち、 submit・accept・revise の種類。 要約の文に書いた語は数えない (最初の位置引数だけを見る)"""
    out = set()
    for m in WORDS.finditer(cmd.replace("\\\n", " ")):
        words, n = re.findall(r"""\"[^\"]*\"|'[^']*'|[^\s"']+""", m.group(1)), 0
        while n < len(words) and words[n].startswith("-"):
            n += 1 if "=" in words[n] else 2
        if n < len(words) and words[n] in SAYS:
            out.add(words[n])
    return out


def tail(path):
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        n = f.tell()
        f.seek(max(0, n - TAIL_BYTES))
        raw = f.read()
    return raw.decode("utf-8", "replace").splitlines()[1 if n > TAIL_BYTES else 0:]


def records(path):
    for line in tail(path):
        if '"tool_use"' not in line and '"tool_result"' not in line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        m = r.get("message") if isinstance(r, dict) else None
        if r.get("type") in ("assistant", "user") and isinstance(m, dict) and isinstance(m.get("content"), list):
            yield r["type"], m.get("id"), [b for b in m["content"] if isinstance(b, dict)]


def beside(path, own):
    """自分の呼び出しが載っていれば (同じ応答の操作の種類の集合, 前の結果に posted と出た event の id の集合)、 まだなら None"""
    mine, ops, posted = None, {}, set()
    for kind, mid, blocks in records(path):
        for b in blocks:
            if kind == "assistant" and b.get("type") == "tool_use":
                if b.get("id") == own:
                    mine = mid
                if b.get("name") == "Bash":
                    ops.setdefault(mid, set()).update(operations(str((b.get("input") or {}).get("command") or "")))
            elif b.get("type") == "tool_result":
                c = b.get("content")
                t = c if isinstance(c, str) else " ".join(str(x.get("text", "")) for x in c or [] if isinstance(x, dict))
                posted.update(EVENT.findall(" ".join(re.findall(r"posted [^\n]*", t))))
    return None if mine is None else (ops.get(mine, set()), posted)


def verdict(d, wait=None):
    """止める操作の種類 (無ければ "")"""
    text = str((d.get("tool_input") or {}).get("message") or "")
    said = {k for k, rx in SAYS.items() if rx.search(text)}
    if not said or not d.get("tool_use_id") or not d.get("transcript_path"):
        return ""
    end = time.monotonic() + (WAIT_S if wait is None else wait)
    while True:
        got = beside(d["transcript_path"], d["tool_use_id"])
        if got is not None:
            break
        if time.monotonic() >= end:
            return ""
        time.sleep(0.1)
    ops, posted = got
    if posted & set(EVENT.findall(text)):
        return ""
    return "・".join(sorted(said & ops))


def main():
    try:
        hit = verdict(json.load(sys.stdin))
    except Exception:  # noqa: BLE001 - 案内の hook が便を落とさない
        return 0
    if not hit:
        return 0
    print(f"[report-beside-operation-guard] 掲示板の {hit} と、 それを済んだと書いた便が同じ応答に並んでいるので、 便を止めた (送っていない)。\n"
          "並べた呼び出しは結果を見ずに走る = 操作が断られても「済んだ」 が届く。\n"
          f"直し方: {hit} の出力を読み、 posted と出たのを確かめてから、 次の応答で同じ便を送る。\n"
          "規則 = claude-config/conventions/multi-session-coordination.md#report-after-result", file=sys.stderr)
    return 2


def selftest():
    import tempfile
    import threading
    bad = 0

    def check(ok, name):
        nonlocal bad
        bad += not ok
        print(("PASS " if ok else "FAIL ") + name)

    B = "python3 ~/x/board/board.py"
    EV = "20260101T000000Z-claude-abc123"

    def use(i, name, **inp):
        return {"type": "tool_use", "id": i, "name": name, "input": inp}

    def run(text, others, before=(), delay=0.0, wait=1.0, write=True, own="S1"):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "t.jsonl")
            rows = list(before) + [{"type": "assistant", "message": {"id": "m9", "content": [b]}} for b in others] + \
                [{"type": "assistant", "message": {"id": "m9", "content": [use(own, "SendMessage", to="x", message=text)]}}]
            open(p, "w").close()

            def put():
                with open(p, "a", encoding="utf-8") as f:
                    f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            t = threading.Timer(delay, put)
            if write:
                t.start()
            t0 = time.monotonic()
            got = verdict({"tool_name": "SendMessage", "tool_use_id": "S1", "transcript_path": p, "tool_input": {"to": "x", "message": text}}, wait)
            took = time.monotonic() - t0
            if write:
                t.join()
            return got, took

    submit = use("B1", "Bash", command=f"{B} submit --root /r --session s --request q --summary 'x' 2>&1 | tail -3")
    accept = use("B2", "Bash", command=f"cd /r && {B} --root /r accept --request q \\\n --reference r")
    push = use("B3", "Bash", command="git push -q")
    long = use("B5", "Bash", command=f"{B} note --summary '" + "board.py -a " * 4000 + "' --request q")
    note = use("B4", "Bash", command=f"{B} note --summary 'submit した後の note'")
    check(run("X を提出しました (スレッド a)。", [submit])[0] == "submit", "提出と「提出しました」 が並ぶ → 止める")
    check(run("4 点を直して再提出しました。", [submit])[0] == "submit", "「再提出しました」 → 止める")
    check(run("X を受け取りました。", [accept])[0] == "accept", "受け取りと「受け取りました」 → 止める (option が前に在る形・行の継続も)")
    check(run("I submitted the candidate.", [submit])[0] == "submit", "英語の submitted → 止める")
    check(run("X を提出しました。", [submit], delay=0.5)[0] == "submit", "記録が 0.5 秒遅れて載る → 待って止める")
    got, took = run("X を提出しました。", [submit], wait=0.3, write=False)
    check(got == "" and 0.25 < took < 1.0, "記録に載らない → 決めた時間だけ待って通す")
    got, took = run("これから見ます。", [submit], wait=1.0, write=False)
    check(got == "" and took < 0.1, "済んだと言わない便 → 待たずに通す")
    check(run("受け取りました。 これから直します。", [submit])[0] == "", "依頼を受け取った返事 × 提出 = 種類が違う → 通す")
    check(run("push しました。 提出しました。", [push, note])[0] == "", "並ぶのが push と note だけ → 通す")
    t0 = time.monotonic()
    check(run("X を提出しました。", [long])[0] == "" and time.monotonic() - t0 < 2.0, "長い要約の note → 詰まらずに通す")
    earlier = [{"type": "assistant", "message": {"id": "m1", "content": [accept]}},
               {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "B2", "content": f"event_id={EV}\nposted {EV}\n"}]}}]
    check(run("X を提出しました。", [], before=[{"type": "assistant", "message": {"id": "m1", "content": [submit]}}])[0] == "", "操作が前の応答 → 通す")
    check(run(f"X を受け取りました (accept {EV})。", [accept], before=earlier)[0] == "", "前の結果で posted と出た id を名指す便 → 通す")
    check(run("X を受け取りました (accept 20260101T000000Z-claude-ffffff)。", [accept], before=earlier)[0] == "accept", "まだ posted と出ていない id を名指す便 → 止める")
    check(verdict({"tool_input": {"message": "提出しました。"}}) == "", "記録の path の無い入力 → 通す")
    print(f"\n{'OK' if not bad else 'NG'}: {bad} failure(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest() if sys.argv[1:] == ["--selftest"] else main())
