#!/usr/bin/env python3
"""組版された PDF の版面を実測する — 「指定したのに効いていない」 を目視でなく数値で捕まえる (用紙・罫線・ラベルの位置、 log の無い PDF で本文の枠を越える行・番号だけの行の式番号).

対象は LaTeX に限らない。 error も warning も出さずに指定が無視される型
(用紙サイズ・表の幅指定・ラベルの縦位置・格子の間隔) は、 出力を測らないと
気づけない。 規約側の正本 = conventions/latex.md#silent-typesetting-traps。

できること:

  --size    用紙サイズと A4 / Letter 判定 (documentclass の指定が PDF に
            届いていない型の一発診断)
  --rules   水平罫線の y と、 罫線で区切られた各行の高さ。 表の行が意図した
            高さになっているか、 複数頁で揃っているかを見る
  --labels  与えた正規表現に一致する語について、 それが属する行の中心から
            どれだけずれているかを pt で出す (ラベルの縦中央合わせの調整用)
  --edges   描画物の右端・下端と、 紙の縁までの余白
  --overhang  LaTeX の log が無い PDF で、 本文の枠 (左右の端) を越える行・語間の
            開きすぎた行・番号だけの行にある式番号を、 位置つきで数える (査読で
            渡された PDF、 配布物)。 log があるなら latex-pdf-audit.py の数の方が正確

⚠️ 「点線の格子の 1 目盛を測る」 機能は持たない。 点線は dash 属性つきの 1 本の
stroke path として出てくるので、 個別の点を数える素朴な実装では表の縦罫線を
拾ってしまう (2026-09-12 に実測で判明し、 推測で測る機能を載せるより持たない方を
選んだ)。 目盛を測るなら描画の dash 情報まで見る別実装が要る。

罫線と図の座標軸はどちらも「幅があって高さがほぼゼロ」 なので、 幅の閾値
(--rule-min-width) で切り分ける。 既定は表の罫線を拾い図の軸を捨てる側に倒してある。

--overhang の読み方:
- 枠は PDF 自身から取る = 紙幅の 0.6 倍 (--block-row-min) より長い行の、 いちばん多い
  左端と右端。 1 段組の文書が対象で、 2 段組には使わない (段ごとの枠を持たない)。
- 「開きすぎ」 = 両端に届く行の語間の中央値が 0.69 em (--loose-em) を超える。 0.69 em は、
  語間 0.333 em・伸び 0.166 em の書体で TeX の badness (100 r^3) が 1000 を超える値で、
  書体の語間が違えば目安になる。 1 つだけ飛び抜けた空き (5 em 超) を持つ行は、 目次や
  見出しの右寄せなので数えない。
- 字の箱は送り幅で、 インクの端ではない。 出た位置は頁の画像で確かめてから使う。
  欠陥かどうかはこの道具は言わない (長い式の番号が下の行に回るのは amsmath の標準)。

使い方:
    measure-pdf-layout.py FILE.pdf --overhang
    measure-pdf-layout.py FILE.pdf --size --rules --edges
    measure-pdf-layout.py FILE.pdf --page 2 --labels '^Fig'
    measure-pdf-layout.py --selftest
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter

PAPERS = {(595.28, 841.89): "A4", (612.0, 792.0): "Letter",
          (841.89, 1190.55): "A3", (420.94, 595.28): "A5"}


def _fitz():
    try:
        import fitz  # PyMuPDF
    except ImportError:
        sys.exit("PyMuPDF が要る: pip3 install --user pymupdf")
    return fitz


def paper_name(w: float, h: float, tol: float = 1.5) -> str:
    for (pw, ph), name in PAPERS.items():
        if abs(w - pw) < tol and abs(h - ph) < tol:
            return name
        if abs(w - ph) < tol and abs(h - pw) < tol:
            return name + " (横)"
    return "不明"


def horizontal_rules(page, min_width: float, max_height: float = 1.2) -> list[float]:
    """水平罫線の y 座標 (昇順・重複除去)。幅の閾値で図の座標軸を除外する。"""
    ys = {round(d["rect"].y0, 1) for d in page.get_drawings()
          if d["rect"].height < max_height and d["rect"].width > min_width}
    return sorted(ys)


def label_offsets(page, pattern: str, rules: list[float]):
    """pattern に一致する語の、属する行の中心からのずれ (pt)。"""
    rx = re.compile(pattern)
    out = []
    for w in page.get_text("words"):
        if not rx.search(w[4]):
            continue
        c = (w[1] + w[3]) / 2
        above = [r for r in rules if r < c]
        below = [r for r in rules if r > c]
        if above and below:
            mid = (max(above) + min(below)) / 2
            out.append((w[4], round(c, 1), round(mid, 1), round(c - mid, 1)))
    return out


EQ_NUMBER = re.compile(r"^\(\w*\.?\d+[a-z]?\)$")


def visual_rows(page, tol: float = 2.5) -> list[dict]:
    """頁の文字を、 同じ高さの断片どうしでまとめた行 (上から順)。 数式の行は複数の断片に割れて出る。"""
    frags = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [s for s in line["spans"] if s["text"].strip()]
            if spans:
                size = Counter(round(s["size"], 1) for s in spans for _ in s["text"]).most_common(1)[0][0]
                frags.append({"x0": min(s["bbox"][0] for s in spans), "x1": max(s["bbox"][2] for s in spans),
                              "y0": min(s["bbox"][1] for s in spans), "y1": max(s["bbox"][3] for s in spans),
                              "size": size, "text": "".join(s["text"] for s in spans).strip()})
    rows: list[dict] = []
    for f in sorted(frags, key=lambda f: (f["y0"] + f["y1"], f["x0"])):
        yc = (f["y0"] + f["y1"]) / 2
        row = next((r for r in rows if abs(r["yc"] - yc) < tol), None)
        if row is None:
            row = {"yc": yc, "parts": []}
            rows.append(row)
        row["parts"].append(f)
    for r in rows:
        r["parts"].sort(key=lambda f: f["x0"])
        r["x0"], r["x1"] = min(f["x0"] for f in r["parts"]), max(f["x1"] for f in r["parts"])
        r["y0"], r["y1"] = min(f["y0"] for f in r["parts"]), max(f["y1"] for f in r["parts"])
        r["size"] = max(r["parts"], key=lambda f: f["x1"] - f["x0"])["size"]
        r["text"] = " ".join(f["text"] for f in r["parts"])
    return rows


def text_block(doc, row_min: float = 0.6):
    """本文の枠 (左端, 右端)。 紙幅 × row_min より長い行の、 いちばん多い端 (0.5 pt 刻み)。 長い行が無ければ None。"""
    rows = [r for page in doc for r in visual_rows(page) if r["x1"] - r["x0"] > row_min * page.rect.width]
    if not rows:
        return None
    return tuple(Counter(round(r[k] * 2) / 2 for r in rows).most_common(1)[0][0] for k in ("x0", "x1"))


def overhang(doc, row_min: float = 0.6, loose_em: float = 0.69) -> dict:
    """枠を越える行 (右 / 左)・語間の開きすぎた行・番号だけの行の式番号。 値は (頁, y, 量, 行の頭)。"""
    block = text_block(doc, row_min)
    out: dict = {"block": block, "right": [], "left": [], "loose": [], "lone": []}
    if block is None:
        return out
    left, right = block
    for no, page in enumerate(doc, start=1):
        rows, words = visual_rows(page), page.get_text("words")
        for r in rows:
            y, head, last = round(r["yc"]), r["text"][:60], r["parts"][-1]
            numbered = bool(EQ_NUMBER.match(last["text"].split()[-1])) and abs(last["x1"] - right) < 1.5
            if (numbered and EQ_NUMBER.match(r["text"])
                    and not any(q is not r and q["y0"] + 1 < r["yc"] < q["y1"] - 1 for q in rows)):
                out["lone"].append((no, y, r["text"]))
            body = max([f["x1"] for f in r["parts"][:-1]] + [left]) if numbered else r["x1"]
            if body - right > 0.2:
                out["right"].append((no, y, round(body - right, 1), head))
            if left - r["x0"] > 1.0:
                out["left"].append((no, y, round(left - r["x0"], 1), head))
            if abs(r["x0"] - left) < 1.0 and abs(r["x1"] - right) < 1.0 and not numbered:
                ws = sorted((w for w in words if r["y0"] - 1 <= (w[1] + w[3]) / 2 <= r["y1"] + 1), key=lambda w: w[0])
                gaps = sorted(b[0] - a[2] for a, b in zip(ws, ws[1:]) if b[0] - a[2] > 0.5)
                mid = gaps[len(gaps) // 2] / r["size"] if gaps else 0.0
                if len(ws) >= 5 and gaps[-1] <= 5 * r["size"] and mid > loose_em:
                    out["loose"].append((no, y, round(mid, 2), head))
    return out


def print_overhang(found: dict) -> None:
    if found["block"] is None:
        print("本文の枠が取れない (長い行が無い。 --block-row-min を下げる)")
        return
    left, right = found["block"]
    print(f"本文の枠: 左 {left:.1f} / 右 {right:.1f} pt (幅 {right - left:.1f} pt)")
    for key, name in (("right", "右端を越える行 (頁, y, 越えた量 pt, 行の頭)"),
                      ("left", "左端より外で始まる行 (頁, y, 出た量 pt, 行の頭)"),
                      ("loose", "語間の開きすぎた行 (頁, y, 語間の中央値 em, 行の頭)"),
                      ("lone", "番号だけの行にある式番号 (頁, y, 番号)")):
        print(f"{name}: {len(found[key])}")
        for item in found[key]:
            print("  " + "  ".join(str(x) for x in item))


def selftest_overhang(fitz) -> bool:
    """語を 1 つずつ置いて両端揃えの行を作り、 越えた行・開きすぎた行・番号だけの行を 1 つずつ混ぜる。"""
    doc = fitz.open()
    page = doc.new_page(width=595.28, height=841.89)
    left, right = 72.0, 523.0
    words = "the quick brown fox jumps over the lazy dog and runs away from the old barn again to see what is new".split()

    def justified(y, ws, x1):
        wd = [fitz.get_text_length(w, fontsize=10) for w in ws]
        gap, x = (x1 - left - sum(wd)) / (len(ws) - 1), left
        for w, d in zip(ws, wd):
            page.insert_text((x, y), w, fontsize=10)
            x += d + gap

    def at_right(y, text):
        page.insert_text((right - fitz.get_text_length(text, fontsize=10), y), text, fontsize=10)

    for k in range(12):
        justified(100 + 14 * k, words, right)
    justified(300, words, right + 6)                    # 右へ 6 pt 越える
    justified(320, words[:14], right)                   # 語が少なく語間が開く
    page.insert_text((200, 340), "E = m c2 + something long", fontsize=10)
    at_right(340, "(7)")                                # 式と同じ行の番号
    at_right(380, "(8)")                                # 番号だけの行
    page.insert_text((left, 420), "3", fontsize=10)     # 目次の形 = 語が少なく、 番号の後の空きが語間の中央値になる
    page.insert_text((left + 16, 420), "The second part", fontsize=10)
    at_right(420, "11")
    page.insert_text((200, 460), "F = m a", fontsize=10)
    page.insert_text((right + 0.7 - fitz.get_text_length("(9)", fontsize=10), 460), "(9)", fontsize=10)   # 番号の端の小さな出
    made = fitz.open("pdf", doc.tobytes())
    got = overhang(made)
    ok = True

    def check(name, hit):
        nonlocal ok
        ok &= bool(hit)
        print(f"  {name}: {'OK' if hit else 'NG ' + str(got)}")

    check("本文の枠を行から取る", got["block"] and abs(got["block"][0] - left) <= 0.5 and abs(got["block"][1] - right) <= 0.5)
    check("越えた行は 1 本、 量は 6 pt (式番号の端は数えない)", len(got["right"]) == 1 and abs(got["right"][0][2] - 6) < 0.3 and not got["left"])
    check("開きすぎは 1 本 (目次の行は数えない)", len(got["loose"]) == 1 and got["loose"][0][3].startswith("the"))
    check("番号だけの行は (8) だけ", [i[2] for i in got["lone"]] == ["(8)"])
    check("語間の閾値を上げると開きすぎは 0", overhang(made, loose_em=9.0)["loose"] == [])
    blank = fitz.open()
    blank.new_page()
    check("文字の無い PDF は枠なし", overhang(blank)["block"] is None)
    return ok


def run(args) -> int:
    fitz = _fitz()
    doc = fitz.open(args.pdf)
    pages = range(doc.page_count) if args.page is None else [args.page - 1]
    if args.page is not None and not (0 <= args.page - 1 < doc.page_count):
        sys.exit(f"頁 {args.page} は無い (全 {doc.page_count} 頁)")

    if args.size:
        r = doc[0].rect
        print(f"用紙 {r.width:.2f} x {r.height:.2f} pt = {paper_name(r.width, r.height)}"
              f" / 全 {doc.page_count} 頁")
        sizes = {(round(doc[i].rect.width, 2), round(doc[i].rect.height, 2))
                 for i in range(doc.page_count)}
        if len(sizes) > 1:
            print(f"  ⚠️ 頁で用紙が違う: {sorted(sizes)}")

    if args.overhang:
        found = overhang(doc, args.block_row_min, args.loose_em)
        if args.page is not None:
            found.update({k: [i for i in found[k] if i[0] == args.page] for k in ("right", "left", "loose", "lone")})
        print_overhang(found)

    for i in pages:
        page = doc[i]
        head = f"--- p{i + 1} ---"
        rules = horizontal_rules(page, args.rule_min_width)
        if args.rules:
            print(head)
            print(f"  水平罫線 y: {rules}")
            if len(rules) > 1:
                hs = [round(b - a, 1) for a, b in zip(rules, rules[1:])]
                print(f"  行の高さ: {hs}")
        if args.edges:
            rects = [d["rect"] for d in page.get_drawings()]
            if rects:
                print(head if not args.rules else "")
                print(f"  描画の右端 {max(r.x1 for r in rects):.1f} / 下端 "
                      f"{max(r.y1 for r in rects):.1f} / 紙の下まで "
                      f"{page.rect.height - max(r.y1 for r in rects):.1f} pt")
        if args.labels:
            for name, c, mid, off in label_offsets(page, args.labels, rules):
                print(f"  {name}: 中心 {c} / 枠中心 {mid} / ずれ {off:+.1f} pt")
    return 0


def selftest() -> int:
    """合成 PDF を作って各測定を検算する (外部の組版系に依存しない)。"""
    fitz = _fitz()
    doc = fitz.open()
    page = doc.new_page(width=595.28, height=841.89)   # A4
    for y in (100.0, 200.0, 350.0):                     # 罫線 3 本 → 行 2 つ
        page.draw_line((40, y), (500, y), width=0.4)
    page.insert_text((60, 155), "L1")                   # 1 行目のほぼ中央
    tmp = fitz.open("pdf", doc.tobytes())
    p = tmp[0]
    ok = True

    name = paper_name(p.rect.width, p.rect.height)
    ok &= name == "A4"
    print(f"  用紙判定: {name} {'OK' if name == 'A4' else 'NG'}")

    rules = horizontal_rules(p, min_width=300)
    hit = len(rules) == 3
    ok &= hit
    print(f"  罫線 3 本: {rules} {'OK' if hit else 'NG'}")

    offs = label_offsets(p, "L1", rules)
    hit = len(offs) == 1 and abs(offs[0][3]) < 10
    ok &= hit
    print(f"  ラベルのずれ: {offs} {'OK' if hit else 'NG'}")

    # 図の軸を罫線と誤認しないこと (幅の閾値を上げると細い線は落ちる)
    hit = horizontal_rules(p, min_width=600) == []
    ok &= hit
    print(f"  幅の閾値で除外: {'OK' if hit else 'NG'}")

    ok &= selftest_overhang(fitz)

    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", nargs="?")
    ap.add_argument("--page", type=int, help="1 始まり。省略で全頁")
    ap.add_argument("--size", action="store_true", help="用紙サイズと A4/Letter 判定")
    ap.add_argument("--rules", action="store_true", help="水平罫線と行の高さ")
    ap.add_argument("--edges", action="store_true", help="描画の右端・下端と余白")
    ap.add_argument("--labels", metavar="REGEX", help="語の縦位置のずれ")
    ap.add_argument("--overhang", action="store_true",
                    help="本文の枠を越える行・開きすぎた行・番号だけの行の式番号 (log の無い PDF)")
    ap.add_argument("--block-row-min", type=float, default=0.6,
                    help="枠を取るのに使う行の長さの下限 (紙幅の倍数、 既定 0.6)")
    ap.add_argument("--loose-em", type=float, default=0.69, help="開きすぎと数える語間の中央値 (em、 既定 0.69)")
    ap.add_argument("--rule-min-width", type=float, default=380.0,
                    help="これより幅の広い水平線だけを罫線とみなす (既定 380 pt)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not args.pdf:
        ap.error("PDF を指定するか --selftest")
    if not any((args.size, args.rules, args.edges, args.labels, args.overhang)):
        args.size = args.rules = args.edges = True
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
