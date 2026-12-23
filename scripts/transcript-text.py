#!/usr/bin/env python3
"""transcript-text.py — 1 つの session の会話記録から、 話した文だけを時刻順に全部出す (止まった窓・締めずに終わった窓を頭から読むため)。--selftest 内蔵。

なぜ: 別の窓の締めを会話記録から回す・止まった窓の続きを継ぐときは、 語で探す (search-agent-transcripts.py) のでなく頭から読む。
記録は 1 行が長い JSON で、 file の中身・画像・控えの写しが混じり、 そのままでは読めない (実測: 1 日に 3 つの窓が、 ほぼ同じ抜き出しの
script を別々に書いた)。

出すもの (時刻は手元の時刻、 発言の頭に誰の文かを付ける):
  本人        本人が打った文。 作業中に打った文 (queued) も。 見分け方 = lib/owner_turn.py の owner_text
  別の窓      別の session の message (送り手の名つき)
  起動の文    この窓を起こした依頼文 (掲示板の hand-off・card の文)
  道具の知らせ hook の差し戻し・harness の行・圧縮の要約 (頭の --notice 字だけ、 既定 300。 0 = 出さない)
  Claude      assistant の文。 --tools を付けると、 道具の名と入力の頭も (結果は出さない)
出さないもの: 道具の結果・画像・思考・API へ送った控えの写し (api-request-blob)・subagent の中の会話。 出さなかった行の種類の数は最後に書く。

使い方:
  transcript-text.py <session id か先頭の数文字> [--owner] [--tools] [--since T] [--until T] [--notice N] [--out <一時 dir の file>]
    --owner   本人の文だけ    --since / --until   UTC の YYYY-MM-DD か YYYY-MM-DDTHH:MM (その時点を含む)
終了値: 0 / 2 = 記録が見つからない・頭の数文字が 2 つ以上の窓に当たる・出す文が 0 件 (読めたとは言わない)
⚠️ 出力は会話の中身 (mail の本文・個人の値) を含みうる = 一時 dir に置き、 repo に入れない。 本人の発言が記録に在るかの照合は
  owner-words-in-record.py、 記録に写した引用が原文どおりかは check-attributed-quotes.py。
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import claude_config_dirs as ccd  # noqa: E402
import owner_turn as ot  # noqa: E402

REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
PEER = re.compile(r"<cross-session-message\b([^>]*)>(.*?)(?:</cross-session-message>|$)", re.S)
PEER_NAME = re.compile(r'from-name="([^"]*)"')
TOOL_HEAD = 400


def text_of(e: dict) -> str:
    if e.get("type") == "attachment":
        a = e.get("attachment") or {}
        c = a.get("prompt") if a.get("type") == "queued_command" else ""
    else:
        c = (e.get("message") or {}).get("content")
    if isinstance(c, list):
        c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return c if isinstance(c, str) else ""


def pieces(e: dict, first: bool, after_api_error: bool, tools: bool) -> list[tuple[str, str]]:
    """(who, text) of one transcript entry; `first` = nothing has been said in this window yet."""
    kind = e.get("type")
    if kind == "assistant":
        out = []
        for b in (e.get("message") or {}).get("content") or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and b.get("text", "").strip():
                out.append(("Claude", b["text"].strip()))
            elif b.get("type") == "tool_use" and tools:
                out.append(("道具", f"{b.get('name')} {json.dumps(b.get('input'), ensure_ascii=False)[:TOOL_HEAD]}"))
        return out
    if kind not in ("user", "attachment") or e.get("isSidechain"):
        return []
    raw = REMINDER.sub("", text_of(e)).strip()
    peers = [(f"別の窓「{(PEER_NAME.search(a) or [None, '名なし'])[1]}」", t.strip()) for a, t in PEER.findall(raw)]
    if peers:
        return peers
    said = ot.owner_text(e, after_api_error)
    # the brief a window was started with (another window wrote it, the reader above does not take it as the person's): in full
    opened = first and raw and (e.get("turnOrigin") == "host_synthetic" or not said and not ot.harness_line(e))
    if opened or said:
        return [("起動の文", raw) if opened else ("本人", said)]
    return [("道具の知らせ", raw)] if raw else []


def read(path: str, tools: bool = False) -> tuple[list[tuple[str, str, str]], collections.Counter]:
    """([(UTC time, who, text)], how many entries of each kind gave no text)."""
    out, skipped, api_error = [], collections.Counter(), False
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                skipped["読めない行"] += 1
                continue
            if not isinstance(e, dict):
                continue
            got = pieces(e, not any(w != "道具の知らせ" for _t, w, _x in out), api_error, tools)
            if e.get("type") == "assistant":
                api_error = bool(e.get("isApiErrorMessage"))
            if not got:
                skipped[str(e.get("type"))] += 1
            out += [(str(e.get("timestamp") or ""), w, x) for w, x in got]
    return out, skipped


def local(ts: str) -> str:
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%m/%d %H:%M")
    except ValueError:
        return "時刻なし"


def render(rows, notice: int) -> str:
    out = []
    for ts, who, x in rows:
        if who == "道具の知らせ":
            if not notice:
                continue
            x = x if len(x) <= notice else x[:notice] + f" … (全 {len(x)} 字)"
        out.append(f"### {who}  {local(ts)}\n{x}\n")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session", nargs="?")
    ap.add_argument("--owner", action="store_true")
    ap.add_argument("--tools", action="store_true")
    ap.add_argument("--since", default="")
    ap.add_argument("--until", default="")
    ap.add_argument("--notice", type=int, default=300)
    ap.add_argument("--out", default="")
    ap.add_argument("--projects-dir", default="", help="この dir だけを探す (既定 = 全部の設定 dir の projects/)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.session or not re.fullmatch(r"[0-9a-f][0-9a-f-]{3,}", a.session):
        print("session の id か、 先頭 4 字以上を渡す", file=sys.stderr)
        return 2
    roots = [os.path.expanduser(a.projects_dir)] if a.projects_dir else None
    found = {}
    for _lab, p in ccd.transcript_files(f"*/{a.session}*.jsonl", roots=roots):
        sid = os.path.basename(p)[:-6]
        if sid not in found or os.path.getsize(p) > os.path.getsize(found[sid]):  # a mirrored copy may be older
            found[sid] = p
    if len(found) != 1:
        print("この機械に記録が見つからない (別の機械の窓なら、 そこの記録か共有の写しを引く)" if not found
              else "2 つ以上の窓に当たる = もっと長い id を渡す: " + " ".join(sorted(found)), file=sys.stderr)
        return 2
    path = next(iter(found.values()))
    rows, skipped = read(path, a.tools)
    total = len(rows)
    rows = [r for r in rows if (not a.since or r[0] >= a.since) and (not a.until or r[0][:len(a.until)] <= a.until)
            and (not a.owner or r[1] == "本人")]
    body = render(rows, a.notice)
    count = collections.Counter(re.sub("「.*", "", w) for _t, w, _x in rows)
    tail = (f"{path}\n出した文 {len(rows)} / 全 {total} (" + "・".join(f"{k} {v}" for k, v in count.most_common()) + ")、 文の無い行 "
            + ("・".join(f"{k} {v}" for k, v in skipped.most_common(6)) or "0"))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(body)
        print(f"書いた: {a.out} ({len(body.splitlines())} 行)")
    else:
        print(body)
    print(tail, file=sys.stderr)
    return 0 if rows else 2


def selftest() -> int:
    bad = []

    def ok(label: str, cond: bool) -> None:
        print(("ok: " if cond else "NG: ") + label)
        if not cond:
            bad.append(label)

    def u(ts, content, **kw):
        return dict({"type": "user", "timestamp": f"2026-01-01T{ts}:00.000Z", "message": {"role": "user", "content": content}}, **kw)

    sid = "0a0a0a0a-0000-4000-8000-000000000001"
    es = [
        u("00:01", "Background (from the session that started this one): 表を直す依頼", turnOrigin="host_synthetic"),
        {"type": "assistant", "timestamp": "2026-01-01T00:02:00.000Z", "message": {"content": [
            {"type": "thinking", "thinking": "秘密の思考"}, {"type": "text", "text": "表を直します。"},
            {"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": "ls tables"}}]}},
        u("00:02", [{"type": "tool_result", "tool_use_id": "t", "content": "道具の結果の本文"}]),
        {"type": "attachment", "timestamp": "2026-01-01T00:03:00.000Z", "attachment": {
            "type": "queued_command", "commandMode": "prompt", "origin": {"kind": "human"}, "prompt": "列の順も直して"}},
        u("00:04", '<system-reminder>Linked sessions</system-reminder>\nAnother Claude session sent a message: '
                   '<cross-session-message from="local_x" from-name="親の窓">急ぎません</cross-session-message>', turnOrigin="peer"),
        u("00:05", "Stop hook feedback: " + "あ" * 500, isMeta=True),
        u("00:06", "<system-reminder>x</system-reminder>ありがとう。 これで終わり"),
        {"type": "api-request-blob", "timestamp": "2026-01-01T00:06:00.000Z", "message": {"content": "控えの写し"}},
    ]
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "-w"))
        with open(os.path.join(td, "-w", sid + ".jsonl"), "w", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in es) + "{壊れた行\n")

        def run(*args):
            o, e = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
                rc = main([*args, "--projects-dir", td])
            return rc, o.getvalue(), e.getvalue()

        rc, out, err = run("0a0a0a0a")
        heads = [x.split("  ")[0][4:] for x in out.splitlines() if x.startswith("### ")]
        ok("in time order, each with who said it", rc == 0 and heads == ["起動の文", "Claude", "本人", "別の窓「親の窓」", "道具の知らせ", "本人"])
        ok("no tool result, thinking, reminder or request copy", not any(
            x in out for x in ("道具の結果の本文", "秘密の思考", "Linked sessions", "控えの写し", "ls tables")))
        ok("a notice is cut and says how long it was", "(全 5" in out and "あ" * 400 not in out)
        ok("what gave no text is counted, a broken line too", "読めない行 1" in err and "api-request-blob 1" in err)
        ok("--owner: only what the person typed, the queued one too", (
            lambda o: "列の順も直して" in o and "これで終わり" in o and "急ぎません" not in o and "表を直" not in o)(run("0a0a0a0a", "--owner")[1]))
        ok("--tools: the call's name and input", "Bash {" in run("0a0a0a0a", "--tools")[1])
        ok("--since / --until include the minute", (lambda o: "列の順も直して" in o and "急ぎません" in o and "これで終わり" not in o)(
            run("0a0a0a0a", "--since", "2026-01-01T00:03", "--until", "2026-01-01T00:04")[1]))
        ok("--notice 0: no notices", "道具の知らせ" not in run("0a0a0a0a", "--notice", "0")[1])
        ok("nothing to show is not success", run("0a0a0a0a", "--since", "2027-01-01")[0] == 2)
        ok("no such window → 2, in words", run("ffffffff")[0] == 2 and "見つからない" in run("ffffffff")[2])
        with open(os.path.join(td, "-w", sid[:-1] + "2.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(es[0], ensure_ascii=False) + "\n")
        ok("two windows share the prefix → 2, with both ids", run("0a0a0a0a")[0] == 2 and run("0a0a0a0a")[2].count("0a0a0a0a-") == 2)
        out_f = os.path.join(td, "o.txt")
        ok("--out writes the text to the file", run(sid, "--out", out_f)[0] == 0 and "列の順も直して" in open(out_f, encoding="utf-8").read())
    print("selftest: " + ("PASS" if not bad else f"{len(bad)} FAIL"))
    return 1 if bad else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
