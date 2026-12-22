#!/usr/bin/env python3
"""PDF の表の頁を、 語の座標から視覚の行に組み直して 1 行ずつ出す — 隣の行の値を取り違えずに表を写すため。--selftest 内蔵。

いつ使うか
----------
論文・報告書の表 (値・誤差・相関係数) を PDF から写す・照らすとき。 素の `page.get_text()` は格納順に
語を並べるだけなので、 行と列が混ざる (規約の正本 = conventions/office-automation.md#pdf-table-layout-aware-reading
の ladder の 1 段め。 この道具はその 1 段めを毎回手で書かないためのもの)。

使い方
------
  pdf-table-rows.py FILE.pdf 7                    7 頁の全部の行 (頁は 1 から)
  pdf-table-rows.py FILE.pdf 6,7,14 --tol 2.5     頁を並べる。 --tol = 同じ行とみなす縦のずれ (pt)
  pdf-table-rows.py FILE.pdf 7 --clip 0,470,600,760   頁の一部だけ (x0,y0,x1,y1、 回転を戻した後の pt)
  pdf-table-rows.py FILE.pdf 7 --gap 8            列の切れ目とみなす横の空き (pt)。 切れ目は空白 3 つで出す

出力の頭の数は行の中心の y。 頁の回転 (/Rotate) は戻してから行を作る。

⚠️ 読み方の罠:
- 指数・添字・分数は本文の行と y がずれ、 別の行に出る (「10」 と「−8」 が離れる)。 値の行だけを読み、
  指数は表の頭か隣の行で確かめる。 --tol を上げてまとめると、 今度は隣の行が混ざる。
- 同じ列の組が左右に並ぶ表は 1 行に 2 つの記録が出る = --clip で左右を分ける。
- 文字の層の無い頁 (スキャン) は 0 行 = 「表が無い」 ではない。 その旨を stderr に出し、 終了値 3 にする。
"""
from __future__ import annotations

import argparse
import sys


def rows_from_words(words, tol=2.5, gap=8.0, clip=None):
    """words = [(x0, y0, x1, y1, text), …] (回転を戻した後) を [(y, 'text   text'), …] にする。"""
    items = []
    for x0, y0, x1, y1, text in words:
        if clip and not (clip[0] <= x0 <= clip[2] and clip[1] <= y0 <= clip[3]):
            continue
        items.append(((y0 + y1) / 2, x0, x1, text))
    items.sort()
    rows = []
    for y, x0, x1, text in items:
        if rows and abs(rows[-1][0] - y) < tol:
            rows[-1][1].append((x0, x1, text))
        else:
            rows.append((y, [(x0, x1, text)]))
    out = []
    for y, cells in rows:
        cells.sort()
        line, last = "", None
        for x0, x1, text in cells:
            if last is not None:
                line += "   " if x0 - last > gap else " "
            line += text
            last = x1
        out.append((y, line))
    return out


def page_words(page):
    import fitz
    m = page.rotation_matrix
    out = []
    for x0, y0, x1, y1, text, *_ in page.get_text("words"):
        r = fitz.Rect(x0, y0, x1, y1) * m
        out.append((r.x0, r.y0, r.x1, r.y1, text))
    return out


def selftest():
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(("ok  " if cond else "NG  ") + name)

    # 格納順は列ごと (A 列を全部、 次に B 列) = 素の get_text が混ぜる形
    words = [(10, 100, 30, 110, "row1"), (10, 120, 30, 130, "row2"), (100, 101, 130, 111, "1.23(4)"),
             (100, 119.5, 130, 129.5, "5.67(8)"), (33, 100, 45, 110, "x")]
    got = [line for _, line in rows_from_words(words)]
    check("値が自分の行に付く", got == ["row1 x   1.23(4)", "row2   5.67(8)"])
    check("行の順は上から", [y for y, _ in rows_from_words(words)] == sorted(y for y, _ in rows_from_words(words)))
    check("--clip が範囲の外を落とす", [line for _, line in rows_from_words(words, clip=(0, 0, 60, 999))] == ["row1 x", "row2"])
    check("--tol を上げすぎると行が混ざる (歯)", len(rows_from_words(words, tol=30)) == 1)
    check("--gap が列の切れ目を決める", rows_from_words(words, gap=200)[0][1] == "row1 x 1.23(4)")
    check("語が無ければ 0 行", rows_from_words([]) == [])
    try:
        import fitz
    except ImportError:
        print("--  PyMuPDF が無いので、 PDF を通す検査は飛ばした")
    else:
        d = fitz.open()
        p = d.new_page(width=300, height=200)
        for x, y, t in ((20, 50, "alpha"), (20, 80, "beta"), (150, 50, "0.11"), (150, 80, "0.22")):
            p.insert_text((x, y), t)
        flat = [line for _, line in rows_from_words(page_words(p))]
        check("PDF を通して行になる", flat == ["alpha   0.11", "beta   0.22"])
        p.set_rotation(90)
        turned = [line for _, line in rows_from_words(page_words(p))]
        check("/Rotate の頁は、 画面に見える向きで行を作る", turned and turned != flat)
        check("文字の無い頁は 0 行", rows_from_words(page_words(d.new_page())) == [])
    print("selftest: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", nargs="?")
    ap.add_argument("pages", nargs="?", help="1 からの頁の番号 (コンマ区切り)")
    ap.add_argument("--tol", type=float, default=2.5)
    ap.add_argument("--gap", type=float, default=8.0)
    ap.add_argument("--clip", help="x0,y0,x1,y1")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.pdf or not a.pages:
        ap.error("PDF と頁の番号が要る (例: pdf-table-rows.py FILE.pdf 7)")
    try:
        import fitz
    except ImportError:
        print("PyMuPDF (fitz) が要る。 `python3 -I` で起こすと user site の fitz が見えない", file=sys.stderr)
        return 2
    clip = [float(v) for v in a.clip.split(",")] if a.clip else None
    if clip and len(clip) != 4:
        ap.error("--clip は x0,y0,x1,y1 の 4 つ")
    empty = []
    with fitz.open(a.pdf) as doc:
        for n in (int(v) for v in a.pages.split(",")):
            if not 1 <= n <= len(doc):
                ap.error(f"頁 {n} は無い (全 {len(doc)} 頁)")
            page = doc[n - 1]
            rows = rows_from_words(page_words(page), a.tol, a.gap, clip)
            print(f"--- p.{n} ({page.rect.width:.0f} x {page.rect.height:.0f} pt、 回転 {page.rotation})")
            for y, line in rows:
                print(f"{y:6.1f} {line}")
            if not rows:
                empty.append(n)
    if empty:
        print(f"⚠️ 語が 0 の頁: {empty} = 文字の層が無いか、 --clip の範囲が空。 「表が無い」 ではない", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
