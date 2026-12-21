#!/usr/bin/env python3
"""send-text-shown-check.py — 外に送る本文 (と添付の名前) が、 本人の直前の発言より前の Claude の返事に全文で出ていたかを会話記録で判定する (送信の門の hook が呼ぶ)。

なぜ: 外への発信は「送る全文を本人に見せ、 本人の OK を取ってから送る」 が規則だが、 Claude が「報告して」 のような依頼を
自分の書いた文の承認と読み、 文面を見せずに送った (実測)。 確認の dialog に出るのは送信の command の文字だけで、 宛先は
数字の id、 本文は file の中にあり、 本人は何をどこへ送るかを dialog から読めなかった。 そこで、 本文が本人に見えた返事に
出ていたかを機械で確かめ、 出ていなければ送信を止めて文面を見せ直させる (正本 = conventions/discord-bot.md#send-text-shown-before-send)。

判定:
  - 本人の発言 = owner_turn.owner_text が空でない行 (tool の結果・hook の差し戻し・別の session の message は数えない)。
    最後の本人の発言より前の Claude の返事 (assistant の text block) だけを見る = 本人の発言の後に書いた途中の文は、
    本人に見えたとは言えないので数えない (途中の text は表示されないことがある = conventions/mid-turn-text-visibility.md)
  - 本文の照合 = Discord の mention の印 (<@123>・<@!123>・<@&123>・<#123>) を除き、 空白を 1 つに詰めて、 1 つの返事の
    text に部分文字列として入っているか (code block の中に出したものも数える)
  - 本文を引用の形 (行の頭に「>」) で見せた返事は、 続いた引用の行のかたまりごとに (間の空行はつなぐ)、 印を外から 1 段
    落とした中身とも照らす。 本文の全部が 1 つのかたまりの中に、 同じ段で入っているときだけ「出ていた」 = 一部だけを
    引用にして見せたもの、 引用のある本文を印なしで見せたものは、 誰の言葉かが違って見えるので数えない。
    コードの囲みの中と字下げのコードの「>」 は書いてあるとおりに見える印なので、 落とさない
  - 添付 = 各 file の名前 (basename) が、 同じ範囲の返事のどれかに出ているか
終了値: 0 = 出ていた / 1 = 出ていない (足りないものを stdout に書く) / 3 = 判定できない (会話記録・本文が読めない。
  呼ぶ側は従来の確認に倒す = 送信を止めっぱなしにしない)。

使い方:
  send-text-shown-check.py --transcript <jsonl> --command '<送信の command>' [--cwd <dir>] [--summary]
      command から discord-post.py の --content / --content-file / --attach を読む (--content-file は --cwd 基準)
  send-text-shown-check.py --transcript <jsonl> --text-file <file> [--attach <file> ...]
  send-text-shown-check.py --selftest
--summary = 出ていたときに、 確認の dialog に添える 1 行 (宛先の id・本文の頭・添付の名前) を stdout に書く。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
try:
    from owner_turn import owner_text  # noqa: E402
except Exception:  # 部品が読めなければ判定できない
    owner_text = None

MENTION = re.compile(r"<(?:@[!&]?|#)\d+>")
QUOTE = re.compile(r" {0,3}>[ \t]?")  # 引用の印 1 段 (4 つ以上の字下げはコード)
FENCE = re.compile(r" {0,3}(?:(?:[-*+]|\d+[.)])[ \t]+)*(`{3,}(?=[^`]*$)|~{3,})")  # コードの囲みの始まり (箇条書きの行も)


def norm(s: str) -> str:
    return " ".join(MENTION.sub(" ", s).split())


def quoted_parts(text: str) -> list[str]:
    """続いた引用の行のかたまりごとに、 印を外から 1 段落とした中身。 コードの囲みの中の行は引用に数えない。"""
    parts: list[list[str]] = []
    joined, fence = False, ""
    for ln in text.split("\n"):
        m = None if fence else QUOTE.match(ln)
        if m:
            if not joined:
                parts.append([])
            parts[-1].append(ln[m.end():])
            joined = True
        elif ln.strip():
            joined = False
            if not fence:
                f = FENCE.match(ln)
                fence = f.group(1) if f else ""
            elif re.fullmatch(" {0,3}" + re.escape(fence) + re.escape(fence[0]) + "*[ \t]*", ln):
                fence = ""
    return ["\n".join(x) for x in parts]


def shown_in(body: str, reply: str) -> bool:
    """body (norm 済み) が、 返事そのものか、 引用のかたまり 1 つの中身 (入れ子は 1 段ずつ) に入っているか。"""
    if body in norm(reply):
        return True
    parts = quoted_parts(reply)
    for p in parts:  # 足した分も順に見る
        parts.extend(quoted_parts(p))
    # 頭の行だけに引用の印が残る中身は、 残りの行と段が違うので数えない
    whole = re.compile("(?<!>)(?<!> )" + re.escape(body))
    return any(whole.search(norm(p)) for p in parts)


def parse_command(command: str, cwd: str | None) -> tuple[str | None, list[str], str | None]:
    """discord-post.py の引数から (本文, 添付の path, channel) を読む。 本文が読めなければ None。"""
    try:
        words = shlex.split(command, posix=True)
    except ValueError:
        return None, [], None
    try:
        start = next(i for i, w in enumerate(words) if w.endswith("discord-post.py"))
    except StopIteration:
        return None, [], None
    text, attaches, channel = None, [], None
    i = start + 1
    stop = {"|", "&&", "||", ";", "&"}
    while i < len(words) and words[i] not in stop:
        w = words[i]
        nxt = words[i + 1] if i + 1 < len(words) else None
        if w == "--content" and nxt is not None:
            text = nxt; i += 2; continue
        if w.startswith("--content="):
            text = w.split("=", 1)[1]; i += 1; continue
        if w == "--content-file" and nxt is not None:
            p = os.path.expanduser(nxt)
            if cwd and not os.path.isabs(p):
                p = os.path.join(cwd, p)
            try:
                with open(p, encoding="utf-8") as f:
                    text = f.read()
            except OSError:
                return None, [], channel
            i += 2; continue
        if w == "--attach" and nxt is not None:
            attaches.append(nxt); i += 2; continue
        if w == "--channel" and nxt is not None:
            channel = nxt; i += 2; continue
        i += 1
    return text, attaches, channel


def shown_texts(transcript: str) -> list[str] | None:
    """最後の本人の発言より前の Claude の返事の text (1 返事 1 要素)。 読めなければ None。"""
    if owner_text is None:
        return None
    try:
        fh = open(transcript, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return None
    texts: list[str] = []
    last_owner = -1
    api_error = False
    with fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            if e.get("type") == "assistant":
                api_error = bool(e.get("isApiErrorMessage"))
                c = (e.get("message") or {}).get("content")
                parts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"] if isinstance(c, list) else []
                t = "\n".join(p for p in parts if p)
                if t:
                    texts.append(t)
                continue
            if owner_text(e, after_api_error=api_error):
                last_owner = len(texts)
    return texts[:last_owner] if last_owner >= 0 else []


def judge(transcript: str, text: str | None, attaches: list[str]) -> tuple[int, list[str]]:
    if text is None or not norm(text):
        return 3, ["本文が読めない"]
    before = shown_texts(transcript)
    if before is None:
        return 3, ["会話記録が読めない"]
    body = norm(text)
    missing = []
    if not any(shown_in(body, t) for t in before):
        missing.append("本文の全文")
    joined = "\n".join(before)
    for a in attaches:
        name = os.path.basename(a)
        if name and name not in joined:
            missing.append(f"添付の名前 {name}")
    return (1, missing) if missing else (0, [])


def summary(text: str, attaches: list[str], channel: str | None) -> str:
    head = norm(text)[:120]
    att = "、 添付 = " + ", ".join(os.path.basename(a) for a in attaches) if attaches else ""
    return f"Discord に送信: channel {channel or '?'}、 本文の頭 = {head}{att}"


def _selftest() -> int:
    ok = True
    def entry_user(t): return {"type": "user", "message": {"role": "user", "content": t}}
    def entry_asst(t): return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": t}]}}
    with tempfile.TemporaryDirectory() as d:
        msg = os.path.join(d, "msg.txt")
        with open(msg, "w", encoding="utf-8") as f:
            f.write("<@1> <@2>\n架空の報告です。\n・一行目\n")
        with open(os.path.join(d, "quoted.txt"), "w", encoding="utf-8") as f:
            f.write("> 架空の問いです。\n架空の答えです。 5 > 3\n")
        def run(entries, cmd):
            tp = os.path.join(d, "t.jsonl")
            with open(tp, "w", encoding="utf-8") as f:
                for e in entries:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
            text, att, ch = parse_command(cmd, d)
            return judge(tp, text, att)[0]
        cmd = "python3 x/claude-config/scripts/discord-post.py --channel 9 --content-file msg.txt --attach /a/b/proof.pdf --send"
        shown = "送る文:\n```text\n架空の報告です。\n・一行目\n```\n添付 = proof.pdf"
        plain = "python3 x/discord-post.py --channel 9 --content-file msg.txt --send"
        quoted = "python3 x/discord-post.py --channel 9 --content-file quoted.txt --send"
        def talk(reply): return [entry_user("見せて"), entry_asst(reply), entry_user("送って")]
        cases = [
            ("文面を見せて本人が OK", [entry_user("報告して"), entry_asst(shown), entry_user("送って")], cmd, 0),
            ("文面を見せずに送る", [entry_user("報告して"), entry_asst("送ります")], cmd, 1),
            ("本人の発言の後に途中で見せただけ", [entry_user("報告して"), entry_asst(shown)], cmd, 1),
            ("添付の名前を見せていない", [entry_user("報告して"), entry_asst("送る文:\n架空の報告です。\n・一行目"), entry_user("送って")], cmd, 1),
            ("引用の形で全文を見せた", talk("送る文です。\n\n> 送り先は #架空\n>\n> 架空の報告です。\n> ・一行目"), plain, 0),
            ("空行を挟んだ引用で見せた", talk("> 架空の報告です。\n\n> ・一行目"), plain, 0),
            ("入れ子の引用で見せた", talk("> 前の返事:\n> > 架空の報告です。\n> > ・一行目"), plain, 0),
            ("箇条書きの下げた行で引用した", talk("- 送る文\n  > 架空の報告です。\n  > ・一行目"), plain, 0),
            ("引用の中のコードの囲みで見せた", talk("> ```text\n> 架空の報告です。\n> ・一行目\n> ```"), plain, 0),
            ("閉じた囲みの後の引用で見せた", talk("```text\n前の版\n```\n\n> 架空の報告です。\n> ・一行目"), plain, 0),
            ("引用の形で一部だけ見せた", talk("> 架空の報告です。\n> …"), plain, 1),
            ("引用の形で別の文を見せた", talk("> 別の報告です。\n> ・一行目"), plain, 1),
            ("地の文と引用に分けて見せた", talk("架空の報告です。\n> ・一行目"), plain, 1),
            ("引用と入れ子の引用に分けて見せた", talk("> 架空の報告です。\n> > ・一行目"), plain, 1),
            ("頭の行だけ 1 段深い引用で見せた", talk("> > 架空の報告です。\n>\n> ・一行目"), plain, 1),
            ("地の文で切れた 2 つの引用で見せた", talk("> 架空の報告です。\n\n続きです。\n\n> ・一行目"), plain, 1),
            ("コードの囲みの中に印つきで見せた", talk("```text\n> 架空の報告です。\n> ・一行目\n```"), plain, 1),
            ("コードの囲みの中で一部の行だけ印つき", talk("```text\n架空の報告です。\n> ・一行目\n```"), plain, 1),
            ("引用の中の囲みに、 さらに印つきで見せた", talk("> ```text\n> > 架空の報告です。\n> > ・一行目\n> ```"), plain, 1),
            ("長い囲みの中の短い囲みの後に印つきで見せた",
             talk("````text\n```\n> 架空の報告です。\n> ・一行目\n````"), plain, 1),
            ("箇条書きの中の囲みに印つきで見せた", talk("- ```text\n  > 架空の報告です。\n  > ・一行目\n  ```"), plain, 1),
            ("字下げのコードに印つきで見せた", talk("例:\n\n    > 架空の報告です。\n    > ・一行目"), plain, 1),
            ("引用のある本文をコードの囲みで見せた", talk("```text\n> 架空の問いです。\n架空の答えです。 5 > 3\n```"), quoted, 0),
            ("引用のある本文を引用の形で見せた", talk("> > 架空の問いです。\n> 架空の答えです。 5 > 3"), quoted, 0),
            ("引用のある本文を、 引用の印を落として見せた", talk("架空の問いです。\n架空の答えです。 5 > 3"), quoted, 1),
            ("行の途中の「>」 が落ちた文を引用の形で見せた", talk("> > 架空の問いです。\n> 架空の答えです。 5 3"), quoted, 1),
            ("本文が読めない", [entry_user("x")], "python3 x/discord-post.py --content-file nope.txt --send", 3),
        ]
        for name, entries, c, want in cases:
            got = run(entries, c)
            print(("PASS" if got == want else "FAIL") + f" {name}: {got} (want {want})")
            ok &= got == want
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcript")
    ap.add_argument("--command")
    ap.add_argument("--cwd")
    ap.add_argument("--text-file")
    ap.add_argument("--attach", action="append", default=[])
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if not a.transcript:
        print("会話記録が渡されていない"); return 3
    channel = None
    if a.command:
        text, attaches, channel = parse_command(a.command, a.cwd)
    else:
        try:
            with open(a.text_file, encoding="utf-8") as f:
                text = f.read()
        except (OSError, TypeError):
            text = None
        attaches = a.attach
    rc, missing = judge(a.transcript, text, attaches)
    if rc == 0 and a.summary:
        print(summary(text, attaches, channel))
    for m in missing:
        print(m)
    return rc


if __name__ == "__main__":
    sys.exit(main())
