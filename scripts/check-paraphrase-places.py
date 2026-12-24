#!/usr/bin/env python3
"""check-paraphrase-places.py — 原文を写さず要約で引いた文書の、 要約ごとの場所の印を確かめる = 場所の表 (印・文献・URL・節・探す語) の語がもとの頁に在るか・何頁か・1 か所に決まるかと、 文書の印に抜けと余りが無いか (原物は保存しない、 --selftest)。

なぜ: 逐語の引用は原文と機械で照らせるが、 要約は照らす相手の文が決まらない。 節の名だけを添えた要約は、 後の人が同じ文を
見つけられず、 言い換えで強くなっていても気づけない。 原文に在る短い語 (探す語) を場所の印にすれば、 語が在ることは機械で、
要約の強さは人がその文を開いて確かめられる。 規則の正本 = ai-collaboration/conventions/physics-verification-cycle.md
#paraphrase-with-place。 逐語の引用を照らす道具は別 = check-note-quotes.py / check-attributed-quotes.py。

場所の表 (TSV、 `#` の行は飛ばす): 印 <TAB> 文献 <TAB> URL か手元の file (読めないなら -) <TAB> 節か段落 <TAB> 探す語
  探す語は `|` で並べると、 先に見つかったものを使う。 探す語は 3 語ほど (頁に 1 か所しか無い並び)。
文書の側: 要約の後に「要約 3b」「(要約 9d・9f)」 のように印を書く (印の前の語は --word で変えられる)。

使い方:
  check-paraphrase-places.py --places places.tsv                      探す語を頁に当て、 頁を出す
  check-paraphrase-places.py --places places.tsv --note note.md       文書の印の抜け・余りも見る (--note は複数可)
  check-paraphrase-places.py --places places.tsv --note note.md --no-fetch    文書の側だけ (network に出ない)
  … --unmarked '書く|挙げ|述べ'     この正規表現に当たるのに、 印も引用符も無い文を並べる (知らせるだけ)
  … --skip-lines '^. 根拠'          当たる行は印を見ない (「要約」 を欄の名に使う行など)
  … --json out.json                印ごとの頁を JSON で書く (文書の終わりに場所の一覧を付けるとき)
終了値: 0 = 直す所なし / 1 = 見つからない語・2 つ以上の頁に在る語・印の抜けか余り / 2 = 使い方の誤り。
限界: 語が在ることしか見ない。 要約が原文より強いか、 別の量の文を指していないかは、 その頁を開いて人が読む。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

PAGE_TEXT = Path(__file__).resolve().parent / "page-text.py"
KEY = r"\d{1,3}[a-z]{1,2}"
KEY_RE = re.compile(rf"(?<![0-9A-Za-z.]){KEY}(?![0-9A-Za-z])")


def flat(t: str) -> str:
    """改行・空白・行末のハイフン・合字・大文字小文字の違いを畳む。"""
    t = unicodedata.normalize("NFKC", t).replace("\0", "").replace("\u00ad", "")
    t = re.sub(r"[\u2010-\u2015\u2212]", "-", t)
    return re.sub(r"\s+", "", t).lower().replace("-", "")


def split_pages(text: str) -> list[tuple[int | None, str]]:
    cut = re.split(r"(?m)^--- p(\d+)\s*$", text)
    if len(cut) == 1:
        return [(None, flat(text))]
    return [(int(cut[i]), flat(cut[i + 1])) for i in range(1, len(cut), 2)]


def read_source(src: str) -> list[tuple[int | None, str]]:
    r = subprocess.run([sys.executable, str(PAGE_TEXT), src], capture_output=True, text=True, errors="replace")
    return split_pages(r.stdout) if r.returncode == 0 else []


def read_places(text: str) -> list[dict]:
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != 5 or not re.fullmatch(KEY, cells[0]):
            raise ValueError(f"{n} 行目: 印 (数字 + 英字)・文献・URL・節・探す語 の 5 欄でない")
        out.append(dict(zip(("key", "source", "url", "part", "words"), cells)))
    keys = [p["key"] for p in out]
    twice = sorted({k for k in keys if keys.count(k) > 1})
    if twice:
        raise ValueError(f"同じ印が 2 回ある: {twice}")
    return out


def locate(places: list[dict], texts: dict) -> list[str]:
    """探す語を頁に当てて page と state を書き込み、 直す所を返す。"""
    problems = []
    for p in places:
        p["page"], p["state"] = None, "読めない"
        if p["url"] == "-":
            continue
        pages = texts.get(p["url"]) or []
        if not pages:
            problems.append(f"{p['key']}: 頁を読めない: {p['url']}")
            continue
        p["state"] = "見つからない"
        for words in p["words"].split("|"):
            hits = [n for n, t in pages for _ in range(t.count(flat(words)))]
            if hits:
                p["page"], p["state"], p["words"] = hits[0], "在る", words
                if len(set(hits)) > 1:
                    p["state"] = "2 つ以上の頁"
                    problems.append(f"{p['key']}: {sorted(set(hits))} 頁に在る = 語を足して 1 つの頁に決める: {words}")
                elif len(hits) > 1:
                    p["state"] = f"同じ頁に {len(hits)} か所" if hits[0] is not None else f"頁の無い写しに {len(hits)} か所"
                break
        else:
            problems.append(f"{p['key']}: もとの頁に無い: {p['words']}")
    return problems


def check_note(name: str, text: str, known: set, word: str, skip: str | None = None) -> tuple[list[str], set]:
    problems, used = [], set()
    for n, line in enumerate(text.splitlines(), 1):
        if skip and re.search(skip, line):
            continue
        for m in re.finditer(re.escape(word), line):
            if not re.match(rf"\s*{KEY}(?![0-9A-Za-z])", line[m.end():]):
                problems.append(f"{name}:{n}: 印の無い{word}: …{line[max(0, m.start() - 30):m.end() + 12]}…")
                continue
            used |= set(KEY_RE.findall(re.split(r"[)）]", line[m.end():])[0]))
    problems += [f"{name}: 場所の表に無い印: {k}" for k in sorted(used - known)]
    return problems, used


def unmarked(text: str, claim: str, word: str) -> list[str]:
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        whole = re.sub(r"[(（][^()（）]*[)）]", lambda m: re.sub(r"。\s*", "。", m.group(0)), line)
        for s in re.split(r"(?<=。) |(?<=。)(?=[^)） ])", whole):
            if re.search(claim, s) and word not in s and not re.search(r"[“「\"]", s):
                out.append(f"{n}: {s.strip()[:160]}")
    return out


def selftest() -> int:
    ok = True

    def expect(label, cond):
        nonlocal ok
        print(("ok   " if cond else "FAIL ") + label)
        ok &= bool(cond)

    table = ("# 印\t文献\tURL\t節\t語\n1a\tA\tu\t要旨\tblue lamp may\n1b\tA\tu\t結論\tred lamp\n1c\tA\tu\t2 節\tsuﬃcient light\n"
             "1d\tA\tu\t2 節\tgreen lamp\n1e\tB\t-\t要旨\tnot read here\n1f\tC\tv\t序論\tno such|old lamps\n")
    doc = "--- p1\nThe blue lamp\nmay be old. A red lamp.\n--- p2\nsuffi-\ncient light; the red lamp again\n"
    texts = {"u": split_pages(doc), "v": split_pages("some old lamps here")}
    P = read_places(table)
    probs = locate(P, texts)
    got = {p["key"]: (p["page"], p["state"]) for p in P}
    expect("行をまたぐ語を見つけて頁を出す", got["1a"] == (1, "在る"))
    expect("2 つの頁に在る語を知らせる", got["1b"][1] == "2 つ以上の頁" and any(x.startswith("1b") for x in probs))
    expect("合字と行末のハイフンを畳む", got["1c"] == (2, "在る"))
    expect("無い語を知らせる (陰性対照)", got["1d"][1] == "見つからない" and any(x.startswith("1d") for x in probs))
    expect("読めない印 (-) は直す所に数えない", got["1e"][1] == "読めない" and not any(x.startswith("1e") for x in probs))
    R = read_places("1a\tA\tu\ts\tred lamp\n")
    expect("同じ頁の 2 か所は知らせるだけで直す所にしない",
           locate(R, {"u": split_pages("--- p1\nred lamp, red lamp")}) == [] and "2 か所" in R[0]["state"])
    expect("頁の切れ目の無い写しは頁なし、 2 番目の語も試す", got["1f"] == (None, "在る"))
    keys = {p["key"] for p in P}
    note = "弱く書く (要約 1a・1b。 図 3c ではない)。\n要約だけの文。\n別の文 (要約 9z)。\n著者は古いと書く。 “old” と書く。\n"
    bad, used = check_note("n", note, keys, "要約")
    expect("印の無い要約を知らせる", any("n:2" in x for x in bad))
    expect("表に無い印を知らせる", any("9z" in x for x in bad))
    expect("--skip-lines の行は見ない", not any("n:2" in x for x in check_note("n", note, keys, "要約", "^要約だけ")[0]))
    expect("括弧の中の印を全部拾う", {"1a", "1b"} <= used)
    expect("印も引用符も無い文だけを並べる", [x[:2] for x in unmarked(note, "と書く", "要約")] == ["4:"])
    for t, label in (("1a\tA\tu\t節\n", "欄の足りない行を断る"), ("1a\tA\tu\ts\tw\n1a\tA\tu\ts\tw\n", "同じ印の 2 行を断る")):
        try:
            read_places(t)
            expect(label, False)
        except ValueError:
            expect(label, True)
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="要約で引いた文書の、 場所の印を確かめる")
    ap.add_argument("--places", type=Path, help="場所の表 (TSV)")
    ap.add_argument("--note", type=Path, action="append", default=[], help="印の付いた文書 (複数可)")
    ap.add_argument("--word", default="要約", help="印の前に書く語 (既定 = 要約)")
    ap.add_argument("--skip-lines", metavar="REGEX", help="当たる行は印を見ない (「要約」 を欄の名に使う行など)")
    ap.add_argument("--unmarked", metavar="REGEX", help="当たるのに印も引用符も無い文を並べる (知らせるだけ)")
    ap.add_argument("--no-fetch", action="store_true", help="もとの頁を読まない")
    ap.add_argument("--json", type=Path, help="印ごとの頁を書く file")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.places:
        ap.error("--places が要る")
    try:
        places = read_places(a.places.read_text(encoding="utf-8"))
    except ValueError as e:
        print(f"{a.places}: {e}", file=sys.stderr)
        return 2
    problems = []
    if not a.no_fetch:
        urls = sorted({p["url"] for p in places if p["url"] != "-"})
        with cf.ThreadPoolExecutor(5) as ex:
            problems += locate(places, dict(zip(urls, ex.map(read_source, urls))))
        for p in places:
            if " か所" in p["state"]:
                print(f"知らせ {p['key']}: {p['state']} (一覧の行を指すなら構わない。 1 つの文を指すなら語を足す): {p['words']}")
        unread = sum(p["url"] == "-" for p in places)
        print(f"場所 {len(places)}: 在る {sum(p['state'] not in ('読めない', '見つからない') for p in places)}"
              f" (頁つき {sum(p['page'] is not None for p in places)})、 機械で読めない印 {unread}")
    used = set()
    for f in a.note:
        text = f.read_text(encoding="utf-8")
        bad, u = check_note(f.name, text, {p["key"] for p in places}, a.word, a.skip_lines)
        problems += bad
        used |= u
        for s in unmarked(text, a.unmarked, a.word) if a.unmarked else []:
            print(f"印も引用符も無い文 {f.name}:{s}")
    if a.note:
        problems += [f"どの文書も使っていない印: {p['key']}" for p in places if p["key"] not in used]
    if a.json:
        a.json.write_text(json.dumps(places, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for m in problems:
        print("直す:", m)
    print(f"直す所 {len(problems)} 件")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
