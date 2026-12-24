#!/usr/bin/env python3
"""form_links.py — mail の本文に在る Google フォームのリンクの拾い方と、 台帳の entry に書く `forms:` 欄の書式・状態の読み方 (書き手と読み手の単一 home)。

なぜ存在するか (一般形):
  「フォームに答えてください」 の便は、 答えに要る様式・別紙・対象の一覧がフォームの先のページにしか無いことがある。
  本文だけを読んで「フォームに答える」 と記録すると、 締切の直前まで誰もフォームを開かず、 様式が要ることも、 どんな様式かも
  分からない (実測 = 本文に「様式はフォームの回答欄から」 と書いてあり、 記録にも写したのに、 開かなかった)。
  書き手 (scripts/record-reply.py) は、 フォームのリンクのある便の記録を「読んだ (様式の在り処)」 か「読まない理由」 が無いと止め、
  結果をこの書式で `forms:` に書く。 読み手 (scripts/check-unsaved-attachments.py) は同じ述語で「読んでいないフォーム」 を出す。
  フォームを読む道具 = scripts/google-form-outline.py。 規約 = conventions/mail-thread-ledger.md#forms-behind-link。

書式 (= value_for が書く):
  読んだ:        "読んだ: <URL>, <URL> → <様式の在り処、 無ければ「様式は無い」>"
  読まない:      "読まない (<理由>): <URL>"
  開かずに記録:  "未読 (<誰がなぜ開いていないか>): <URL>"   = 拾った人が読むまで読み手が出し続ける
  フォームが無い: 欄を書かない

state_of (欄の値 → 状態): pending (「未読」 の部分が 1 つでも残る) / absent (欄が無い・空) / skipped / read / noted (人が手で書いた文)
"""
from __future__ import annotations

import base64
import html
import re

READ, SKIPPED, PENDING = "読んだ", "読まない", "未読"
JOIN = " / "
FORM_RE = re.compile(r"https://(?:forms\.gle/[A-Za-z0-9_-]+|docs\.google\.com/(?:a/[^/\s\"'<>]+/)?forms/d/(?:e/)?[A-Za-z0-9_-]+)")
QUOTE_START_RE = re.compile(r"^\s*(?:-{3,}\s*(?:Original Message|元のメッセージ|Forwarded message)|On .{5,120} wrote:\s*$|.{4,120}(?:<[^>]+@[^>]+>|さん)[^\n]{0,20}:\s*$)")


def strip_quoted(text: str) -> str:
    """返信の引用を落とす (= 相手の便を引用した返事で、 前に読んだフォームをもう一度求めない)。 転送の中身は残す。"""
    out = []
    for ln in (text or "").splitlines():
        if ln.lstrip().startswith(">"):
            continue
        m = QUOTE_START_RE.match(ln)
        if m and "orward" not in ln:
            break
        out.append(ln)
    return "\n".join(out)


def links(text: str) -> list[str]:
    """text の中のフォームの URL (出現順・重なりなし。 docs の形は /viewform に揃える)。"""
    out: list[str] = []
    for u in FORM_RE.findall(html.unescape(text or "")):
        if "docs.google.com" in u:
            u += "/viewform"
        if u not in out:
            out.append(u)
    return out


def _decode(part: dict) -> str:
    data = (part.get("body") or {}).get("data")
    if not data:
        return ""
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    except ValueError:
        return ""


def from_payload(payload: dict) -> list[str]:
    """message の payload からフォームの URL を拾う。 text/plain を読み、 そこに無ければ text/html の href も読む
    (HTML だけの便は、 本文を字だけにするとリンクの先が消える)。"""
    plain, markup = [], []

    def walk(p: dict) -> None:
        if not p.get("filename"):
            if p.get("mimeType") == "text/plain":
                plain.append(_decode(p))
            elif p.get("mimeType") == "text/html":
                markup.append(_decode(p))
        for c in p.get("parts", []) or []:
            walk(c)

    walk(payload or {})
    got = links(strip_quoted("\n".join(plain)))
    if got:
        return got
    h = re.sub(r"(?is)<blockquote\b.*?</blockquote>", " ", "\n".join(markup))
    if links("\n".join(plain)):      # 字の版では引用の中にだけ在る = HTML の版でも引用とみなす
        return []
    return links(h)


def value_for(urls: list[str], read: str | None = None, skip_reason: str | None = None, pending_reason: str | None = None) -> str:
    joined = ", ".join(urls)
    if pending_reason is not None:
        return f"{PENDING} ({pending_reason.strip()}): {joined}"
    if skip_reason is not None:
        return f"{SKIPPED} ({skip_reason.strip()}): {joined}"
    return f"{READ}: {joined} → {(read or '').strip()}"


def state_of(value) -> str:
    s = str(value or "").strip()
    if not s:
        return "absent"
    parts = [p.strip() for p in s.split(JOIN)]
    if any(p.startswith(PENDING) for p in parts):
        return "pending"
    if all(p.startswith(SKIPPED) for p in parts):
        return "skipped"
    return "read" if any(p.startswith(READ) for p in parts) else "noted"


def selftest() -> int:
    fails = []

    def expect(label, cond):
        print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
        if not cond:
            fails.append(label)

    def b64(s: str) -> str:
        return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")

    a, b = "https://forms.gle/AbC-12_x", "https://docs.google.com/forms/d/e/1FAIsynthetic_-x/viewform"
    expect("短い形・長い形・重なり・句点", links(f"回答は {a}。 もう一度 {a} と {b}?usp=sf_link まで") == [a, b])
    expect("編集の URL・組織の付いた URL も同じ形に揃える", links("https://docs.google.com/a/example.org/forms/d/e/1FAIsynthetic_-x/viewform") == [b.replace("com/forms", "com/a/example.org/forms")])
    expect("フォームでない Google の URL は拾わない", links("https://docs.google.com/spreadsheets/d/xyz https://drive.google.com/file/d/x") == [])
    expect("返信の引用の中は拾わない", links(strip_quoted(f"承知しました。\n> 回答は {a}\n")) == [] and
           links(strip_quoted(f"承知しました。\n\n2026年1月5日(月) 9:00 架空課 <a@example.org>:\n\n回答は {a}\n")) == [] and
           links(strip_quoted(f"了解です\nOn Mon, Jan 5, 2026 at 9:00 AM Office <a@example.org> wrote:\n{a}")) == [])
    expect("転送の中身は拾う", links(strip_quoted(f"転送します。\n---------- Forwarded message ---------\nFrom: x\n{a}")) == [a])
    plain = {"mimeType": "text/plain", "body": {"data": b64(f"回答フォーム {a}")}}
    only_html = {"mimeType": "text/html", "body": {"data": b64(f'<p><a href="{b}?usp=x&amp;y=1">こちら</a></p>')}}
    quoted_html = {"mimeType": "text/html", "body": {"data": b64(f'<p>了解</p><blockquote><a href="{b}">x</a></blockquote>')}}
    expect("payload: 字の版", from_payload({"mimeType": "multipart/alternative", "parts": [plain, only_html]}) == [a])
    expect("payload: HTML だけの便 = href から", from_payload(only_html) == [b])
    expect("payload: HTML の引用の中は拾わない", from_payload(quoted_html) == [])
    expect("payload: 字の版で引用の中だけ → HTML で拾い直さない",
           from_payload({"parts": [{"mimeType": "text/plain", "body": {"data": b64(f"了解\n> {b}")}}, only_html]}) == [])
    expect("payload: 添付の text は本文でない・空", from_payload({"parts": [dict(plain, filename="a.txt")]}) == [] and from_payload({}) == [])
    v_read, v_skip, v_pend = value_for([a], read="様式は無い"), value_for([a, b], skip_reason="本人が回答済み"), value_for([b], pending_reason="当番は開かない")
    expect("値の書式", v_read == f"読んだ: {a} → 様式は無い" and v_skip == f"読まない (本人が回答済み): {a}, {b}" and v_pend == f"未読 (当番は開かない): {b}")
    expect("state_of", [state_of(x) for x in (None, "", v_read, v_skip, v_pend, "手で書いた文")] == ["absent", "absent", "read", "skipped", "pending", "noted"])
    expect("state_of: 継ぎ足した値は、 1 つでも未読が残れば pending", state_of(v_read + JOIN + v_pend) == "pending" and state_of(v_read + JOIN + v_skip) == "read")
    print("form_links selftest:", "ALL PASS" if not fails else f"FAIL {len(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    import sys
    sys.exit(selftest())
