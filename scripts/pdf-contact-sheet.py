#!/usr/bin/env python3
"""pdf-contact-sheet.py — PDF の頁 (スライド・図・走査した頁) を縮小して 1 枚の一覧 PNG に並べ、 一覧の座標で元の頁を拡大する。 何本もの PDF の範囲を札つきで縦に並べる (--stack)。 --selftest 内蔵。

用途: スライドや図を組み直すたびに「全頁を一度に目で見る」 (beamer-slides.md §9 の視覚 QA ループ)。
1 頁ずつ画像にして開くと、 頁をまたぐ揃い (題の行数・余白・色の配分) と、 どの頁がはみ出したかが一度に見えない。
複数の PDF を渡すと順に並べる (図の PDF の束 = 1 file 1 頁 でもよい)。

- 透明な頁 (matplotlib の transparent=True の図) は --bg の色の上に置く。 暗い地の図は --bg '#121417' で見る
- 頁の縦横比は 1 つめの頁に揃えた枠に、 縦横比を保って収める
- 書き出すのは PyMuPDF だけ (PIL 不要): 1 枚の大きな頁に各頁を vector のまま置き、 最後に 1 回だけ画像にする

使い方:
  pdf-contact-sheet.py deck.pdf [--cols 3] [--width 1800] [--pages 1,3-5] [--bg '#FAFAF7'] [--labels] [--out sheet.png]
  pdf-contact-sheet.py figures/*.pdf --cols 4
  pdf-contact-sheet.py --selftest
  pdf-contact-sheet.py scan.pdf --pages 12-14 --trim --width 1950
  pdf-contact-sheet.py --stack 'ed1.pdf|75|0,0.1,0.5,0.4' --stack 'ed2.pdf|88|0,0.3,0.5,0.6' [--scale 2.5] --out compare.png
  pdf-contact-sheet.py scan.pdf --pages 12-14 --trim --width 1950 --zoom 660,300,980,420 [--zoom …] [--scale 4]
走査した頁 (文字の層が無い) の表を読むとき:
- --trim = 頁ごとに余白を切り、 残りを枠の幅に揃える (同じ幅でも字が大きく出る)。 端の小さい汚れは余白と見る。
- --zoom X0,Y0,X1,Y1 = 一覧の画像の上で測った px の範囲を、 元の頁から --scale 倍で描き直す (範囲の中心が入る枠の頁)。
  一覧を作ったときと同じ頁・--cols・--width・--trim を付けて打つ = 座標の換算を道具がする。
  一覧の幅は、 表示で縮小されない大きさにする (縮小された表示の上で測った座標は合わない)。
  書き先は、 --out (無ければ既定) の名に `_p<頁>_<範囲>` を足した file = 同じ --out で作った一覧の画像を上書きしない。
- --stack 'FILE|頁|X0,Y0,X1,Y1' (何度でも) = 何本もの PDF から範囲を 1 つずつ切り、 出どころの札 (file 名・頁・範囲) を付けて縦に並べる
  (同じ節の版ごとの違い・行の数を 1 枚で見る)。 範囲は頁の幅と高さを 1 とした割合。 倍率は --scale (72 dpi に対して、 --stack の既定 2.5)。
- 回転の印 (/Rotate) のある頁は --trim・--zoom では止める (座標の向きを確かめていない)。
--out の既定 = 一時 dir の `pdf-contact-sheet/<1 つめの名前>.png` (repo の中に画像を残さない = 中身の入った画像が commit に紛れない)。
--pages は 1 つの PDF を渡したときだけ効く。 OS: macOS / Linux / Windows (PyMuPDF だけ)。
"""
from __future__ import annotations

import argparse
import contextlib
import io
import math
import sys
import tempfile
from pathlib import Path

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    print("pdf-contact-sheet: PyMuPDF (fitz) が要る = pip install pymupdf", file=sys.stderr)
    sys.exit(2)


def parse_pages(spec: str | None, n: int) -> list[int]:
    """'1,3-5' → 0 始まりの頁番号の list。 None = 全頁。 範囲外は止める。"""
    if not spec:
        return list(range(n))
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            lo, hi = int(a), int(b)
        else:
            lo = hi = int(part)
        if lo < 1 or hi > n or lo > hi:
            raise ValueError(f"頁の指定 {part!r} が 1..{n} の外")
        out.extend(range(lo - 1, hi))
    return out


def hex_rgb(s: str) -> tuple[float, float, float]:
    s = s.lstrip("#")
    if len(s) != 6:
        raise ValueError(f"色は #RRGGBB で: {s!r}")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


def ink_box(page: "fitz.Page") -> "fitz.Rect":
    """余白を除いた範囲 (頁の座標)。 8 px 角のうち 1 割以上が濃い升だけを数え、 走査の端の点は無視する。 何も無ければ頁の全体。"""
    pix = page.get_pixmap(dpi=100, colorspace=fitz.csGRAY, alpha=False)
    w, h, st, b = pix.width, pix.height, pix.stride, 8
    data = pix.samples
    xs, ys = [], []
    for by in range(0, h - b + 1, b):
        rows = [data[(by + k) * st:(by + k) * st + w] for k in range(b)]
        if min(min(q) for q in rows) >= 150:
            continue
        for bx in range(0, w - b + 1, b):
            if sum(1 for q in rows for v in q[bx:bx + b] if v < 150) >= b * b // 10:
                xs.append(bx)
                ys.append(by)
    if not xs:
        return fitz.Rect(page.rect)
    k = 72 / 100
    box = fitz.Rect((min(xs) - b) * k, (min(ys) - b) * k, (max(xs) + 2 * b) * k, (max(ys) + 2 * b) * k)
    return (box + (page.rect.x0, page.rect.y0, page.rect.x0, page.rect.y0)) & page.rect


def layout(items: list[tuple[str, int]], cols: int, width: int, gap: int = 6, trim: bool = False,
           docs: dict | None = None) -> tuple[list[tuple["fitz.Rect", "fitz.Rect", "fitz.Rect"]], float]:
    """→ [(枠, 頁を置く範囲, 頁のうち置く部分)] と一覧の高さ。 1 pt = 1 px。"""
    docs = {} if docs is None else docs
    clips = []
    for path, pno in items:
        if path not in docs:
            docs[path] = fitz.open(path)
        page = docs[path][pno]
        if trim and page.rotation:
            raise ValueError(f"{path} の {pno + 1} 頁に回転の印がある = --trim・--zoom は使えない")
        clips.append(ink_box(page) if trim else fitz.Rect(page.rect))
    cols = max(1, min(cols, len(items)))
    cell_w = (width - (cols - 1) * gap) / cols
    cell_h = cell_w * (max(c.height / c.width for c in clips) if trim else clips[0].height / clips[0].width)
    out = []
    for k, c in enumerate(clips):
        x0, y0 = (k % cols) * (cell_w + gap), (k // cols) * (cell_h + gap)
        s = min(cell_w / c.width, cell_h / c.height)
        px = x0 + (cell_w - c.width * s) / 2
        py = y0 if trim else y0 + (cell_h - c.height * s) / 2
        out.append((fitz.Rect(x0, y0, x0 + cell_w, y0 + cell_h), fitz.Rect(px, py, px + c.width * s, py + c.height * s), c))
    rows = math.ceil(len(items) / cols)
    return out, rows * cell_h + (rows - 1) * gap


def build(items: list[tuple[str, int]], cols: int, width: int, bg: str, gap: int = 6,
          labels: bool = False, trim: bool = False) -> "fitz.Pixmap":
    """items = [(pdf の path, 0 始まりの頁)]。 → 一覧の Pixmap (1 pt = 1 px)。"""
    if not items:
        raise ValueError("並べる頁が無い")
    docs: dict[str, fitz.Document] = {}
    cells, height = layout(items, cols, width, gap, trim, docs)
    out = fitz.open()
    page = out.new_page(width=width, height=height)
    page.draw_rect(page.rect, color=None, fill=(0.63, 0.63, 0.63))
    fill = hex_rgb(bg)
    for k, ((path, pno), (cell, place, clip)) in enumerate(zip(items, cells)):
        page.draw_rect(cell, color=None, fill=fill)
        page.show_pdf_page(place, docs[path], pno, keep_proportion=True, clip=clip if trim else None)
        if labels:
            page.insert_text((cell.x0 + 4, cell.y0 + 12), f"{k + 1}", fontsize=10, color=(0.85, 0.1, 0.4))
    pix = page.get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False)
    for d in docs.values():
        d.close()
    return pix


def zoom(items: list[tuple[str, int]], cols: int, width: int, box: tuple[float, ...],
         scale: float = 4.0, gap: int = 6, trim: bool = False) -> tuple["fitz.Pixmap", str, int]:
    """一覧の上の px の範囲 box を元の頁から描き直す。 → (Pixmap, pdf の path, 1 始まりの頁)。"""
    docs: dict[str, fitz.Document] = {}
    cells, _ = layout(items, cols, width, gap, trim, docs)
    x0, y0, x1, y1 = box
    if x1 <= x0 or y1 <= y0:
        raise ValueError(f"--zoom の範囲が空: {box}")
    mid = fitz.Point((x0 + x1) / 2, (y0 + y1) / 2)
    for (path, pno), (cell, place, clip) in zip(items, cells):
        if mid in cell:
            page = docs[path][pno]
            if page.rotation:
                raise ValueError(f"{path} の {pno + 1} 頁に回転の印がある = --trim・--zoom は使えない")
            s = place.width / clip.width
            src = fitz.Rect(clip.x0 + (x0 - place.x0) / s, clip.y0 + (y0 - place.y0) / s,
                            clip.x0 + (x1 - place.x0) / s, clip.y0 + (y1 - place.y0) / s) & page.rect
            pix = page.get_pixmap(matrix=fitz.Matrix(s * scale, s * scale), clip=src, alpha=False)
            for d in docs.values():
                d.close()
            return pix, path, pno + 1
    raise ValueError(f"--zoom {box} の中心がどの頁の枠にも入らない")


def parse_region(spec: str) -> tuple[str, int, tuple[float, ...]]:
    """'FILE|頁|X0,Y0,X1,Y1' → (path, 0 始まりの頁, 割合の範囲)。"""
    parts = spec.rsplit("|", 2)
    if len(parts) != 3:
        raise ValueError(f"--stack は 'FILE|頁|X0,Y0,X1,Y1': {spec!r}")
    box = tuple(float(v) for v in parts[2].split(","))
    if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError(f"--stack の範囲は 0〜1 の割合で X0<X1、 Y0<Y1: {spec!r}")
    return parts[0], int(parts[1]) - 1, box


def stack(regions: list[tuple[str, int, tuple[float, ...]]], scale: float = 2.5, gap: int = 6) -> "fitz.Pixmap":
    """範囲を 1 つずつ切り、 札を上に付けて縦に並べた Pixmap。"""
    tiles = []
    for path, pno, (x0, y0, x1, y1) in regions:
        with fitz.open(path) as d:
            if not 0 <= pno < d.page_count:
                raise ValueError(f"{path} に {pno + 1} 頁は無い (1..{d.page_count})")
            r = d[pno].rect
            clip = fitz.Rect(r.x0 + x0 * r.width, r.y0 + y0 * r.height, r.x0 + x1 * r.width, r.y0 + y1 * r.height)
            pix = d[pno].get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, colorspace=fitz.csRGB, alpha=False)
        with fitz.open() as d:
            tag = d.new_page(width=max(pix.width, 200), height=16)
            tag.draw_rect(tag.rect, color=None, fill=(1, 0.95, 0.7))
            text = f"p{pno + 1}  {x0:g},{y0:g},{x1:g},{y1:g}  {Path(path).stem}"  # 長い名が切れても頁と範囲は残る順
            tag.insert_text((4, 12), text, fontsize=10, fontname="helv" if text.isascii() else "japan")
            tiles += [tag.get_pixmap(alpha=False), pix]
    out = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, max(t.width for t in tiles),
                                             sum(t.height for t in tiles) + gap * (len(regions) - 1)), False)
    out.clear_with(160)
    y = 0
    for k, t in enumerate(tiles):
        t.set_origin(0, y)
        out.copy(t, t.irect)
        y += t.height + (gap if k % 2 else 0)
    return out


def selftest() -> int:
    fails = []

    def check(cond, name):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src.pdf"
        d = fitz.open()
        colors = [(1, 0, 0), (0, 0.6, 0), (0, 0, 1)]
        for c in colors:
            p = d.new_page(width=160, height=90)  # 16:9
            p.draw_rect(p.rect, color=None, fill=c)
        d.save(src)
        d.close()
        tr = Path(td) / "transparent.pdf"
        d = fitz.open()
        p = d.new_page(width=160, height=90)
        p.draw_rect(fitz.Rect(70, 35, 90, 55), color=None, fill=(0, 0, 0))
        d.save(tr)
        d.close()

        pix = build([(str(src), i) for i in range(3)], cols=2, width=406, bg="#FFFFFF", gap=6)
        check(pix.width == 406, "幅は --width の px")
        check(pix.height == round(2 * (200 * 90 / 160) + 6), "高さ = 行の数 × 枠の高さ (1 つめの頁の縦横比) + 隙間")
        check(pix.pixel(100, 56)[:3] == (255, 0, 0), "1 頁目は左上の枠")
        check(pix.pixel(306, 56)[:3] == (0, 153, 0), "2 頁目は右上の枠")
        check(pix.pixel(100, 174)[:3] == (0, 0, 255), "3 頁目は 2 行目の左")
        check(pix.pixel(306, 174)[:3] == (160, 160, 160), "余った枠は隙間の灰色")

        pix2 = build([(str(tr), 0)], cols=3, width=320, bg="#121417")
        check(pix2.pixel(10, 10)[:3] == (18, 20, 23), "透明な頁は --bg の色の上に置く")
        check(pix2.pixel(160, 90)[:3] == (0, 0, 0), "透明な頁の中身は残る")

        check(parse_pages("1,3-4", 5) == [0, 2, 3], "頁の指定 1,3-4")
        try:
            parse_pages("6", 5)
            check(False, "範囲外の頁は止める")
        except ValueError:
            check(True, "範囲外の頁は止める")
        # 余白を切る・一覧の座標で拡大する: 印の位置が分かっている頁で、 座標が元の頁に戻るかを見る
        sc = Path(td) / "scan.pdf"
        d = fitz.open()
        for x in (100, 60):
            p = d.new_page(width=300, height=400)
            p.draw_rect(fitz.Rect(x, 120, x + 120, 320), color=None, fill=(0.5, 0.5, 0.5))
            p.draw_rect(fitz.Rect(x + 40, 200, x + 60, 220), color=None, fill=(1, 0, 0))
            p.draw_rect(fitz.Rect(2, 2, 3, 3), color=None, fill=(0, 0, 0))  # 端の汚れ
        d.save(sc)
        d.close()
        its = [(str(sc), 0), (str(sc), 1)]
        cells, _ = layout(its, 2, 806, trim=True)
        ok = all(abs(c.x0 - x) < 12 and abs(c.x1 - x - 120) < 12 and abs(c.y0 - 120) < 12
                 for (_, _, c), x in zip(cells, (100, 60)))
        check(ok, "--trim は余白と端の小さい汚れを切る")
        sheet = build(its, 2, 806, "#FFFFFF", trim=True)
        for k, x in enumerate((100, 60)):
            _, pl, c = cells[k]
            s = pl.width / c.width
            sx, sy = pl.x0 + (x + 50 - c.x0) * s, pl.y0 + (210 - c.y0) * s
            check(sheet.pixel(int(sx), int(sy))[:3] == (255, 0, 0), f"--trim の一覧の {k + 1} 枠目の印の位置")
            z, _, pno = zoom(its, 2, 806, (sx - 4 * s, sy - 4 * s, sx + 4 * s, sy + 4 * s), scale=3, trim=True)
            check(pno == k + 1 and all(z.pixel(a, b)[:3] == (255, 0, 0)
                                       for a in (1, z.width - 2) for b in (1, z.height - 2)),
                  f"--zoom は一覧の座標を {k + 1} 頁目の同じ場所に戻す")
            check(abs(z.width - 8 * s * 3) <= 2, f"--zoom の大きさ = 一覧の範囲 × --scale ({k + 1} 頁目)")
        sp = Path(td) / "sheet.png"
        base = [str(sc), "--cols", "2", "--width", "806", "--trim", "--out", str(sp)]
        with contextlib.redirect_stdout(io.StringIO()):
            rcs = [main(base)]
            before = sp.read_bytes()
            rcs.append(main(base + ["--zoom", "10,10,60,40"]))
        check(rcs == [0, 0] and sp.read_bytes() == before and (Path(td) / "sheet_p1_10_10_60_40.png").is_file(),
              "--zoom が 1 つでも、 同じ --out の一覧を上書きしない")
        z, _, pno = zoom(its, 2, 806, (410, 10, 420, 20), scale=2)
        check(pno == 2, "--trim なしでも枠から頁を決める")
        try:
            zoom(its, 2, 806, (900, 10, 950, 40))
            check(False, "枠の外の範囲は止める")
        except ValueError:
            check(True, "枠の外の範囲は止める")
        d = fitz.open(sc)
        d[0].set_rotation(90)
        rp = Path(td) / "rot.pdf"
        d.save(rp)
        d.close()
        try:
            layout([(str(rp), 0)], 1, 400, trim=True)
            check(False, "回転の印のある頁は止める")
        except ValueError:
            check(True, "回転の印のある頁は止める")
        # 範囲を縦に並べる: 色の分かっている頁から、 順・大きさ・割合の座標を見る
        st = stack([(str(src), 0, (0, 0, 0.5, 1)), (str(sc), 0, (0.45, 0.45, 0.55, 0.6))], scale=2, gap=6)
        check((st.width, st.height) == (200, 16 + 180 + 6 + 16 + 120), "--stack の幅は広い方、 高さは札 + 範囲 + 隙間の和")
        check(st.pixel(10, 100)[:3] == (255, 0, 0) and st.pixel(180, 100)[:3] == (160, 160, 160), "--stack の 1 つめは上、 右の余りは灰色")
        check(st.pixel(30, 218 + 60)[:3] == (255, 0, 0) and st.pixel(5, 218 + 20)[0] in (127, 128),
              "--stack の範囲は頁の幅と高さの割合")
        for name, bad in (("割合の外", f"{sc}|1|0,0,1.2,1"), ("向きが逆", f"{sc}|1|0.5,0,0.2,1"), ("区切りが足りない", f"{sc}|0,0,1,1"),
                          ("無い頁", f"{sc}|3|0,0,1,1"), ("0 頁", f"{sc}|0|0,0,1,1")):
            try:
                stack([parse_region(bad)])
                check(False, f"--stack の{name}は止める")
            except ValueError:
                check(True, f"--stack の{name}は止める")
        try:
            hex_rgb("#12345")
            check(False, "色の形が違えば止める")
        except ValueError:
            check(True, "色の形が違えば止める")
    print("pdf-contact-sheet selftest:", "ALL PASS" if not fails else f"FAIL {fails}")
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="PDF の頁を縮小して 1 枚の一覧 PNG に並べる")
    ap.add_argument("pdfs", nargs="*")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--width", type=int, default=1800, help="一覧の幅 (px)")
    ap.add_argument("--pages", help="1 つの PDF の頁 (例 1,3-5)")
    ap.add_argument("--bg", default="#FAFAF7", help="頁の地の色 (透明な頁がこの上に乗る)")
    ap.add_argument("--labels", action="store_true", help="枠の左上に通し番号を入れる")
    ap.add_argument("--trim", action="store_true", help="頁ごとに余白を切って枠の幅に揃える (走査した頁向け)")
    ap.add_argument("--zoom", action="append", metavar="X0,Y0,X1,Y1", help="一覧の上の px の範囲を元の頁から拡大して描く (何度でも)")
    ap.add_argument("--stack", action="append", metavar="FILE|PAGE|X0,Y0,X1,Y1", help="頁の割合の範囲を札つきで縦に並べる (何度でも)")
    ap.add_argument("--scale", type=float, help="--zoom の倍率 (一覧の px に対して、 既定 4) / --stack の倍率 (72 dpi に対して、 既定 2.5)")
    ap.add_argument("--out", help="PNG の path (既定 = 一時 dir の pdf-contact-sheet/<名前>.png)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.stack:
        if args.pdfs or args.zoom:
            ap.error("--stack は範囲ごとに FILE を書く (PDF の引数・--zoom と一緒に使わない)")
        regions = [parse_region(s) for s in args.stack]
        out = Path(args.out) if args.out else Path(tempfile.gettempdir()) / "pdf-contact-sheet" / (Path(regions[0][0]).stem + "_stack.png")
        out.parent.mkdir(parents=True, exist_ok=True)
        pix = stack(regions, scale=args.scale or 2.5)
        pix.save(str(out))
        print(f"{out}  ({len(regions)} 範囲、 {pix.width}x{pix.height})")
        return 0
    if not args.pdfs:
        ap.error("PDF を 1 つ以上")
    items: list[tuple[str, int]] = []
    for path in args.pdfs:
        with fitz.open(path) as d:
            n = d.page_count
        pages = parse_pages(args.pages, n) if (args.pages and len(args.pdfs) == 1) else list(range(n))
        items.extend((path, i) for i in pages)
    out = Path(args.out) if args.out else Path(tempfile.gettempdir()) / "pdf-contact-sheet" / (Path(args.pdfs[0]).stem + ".png")
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.zoom:
        for spec in args.zoom:
            box = tuple(float(v) for v in spec.split(","))
            if len(box) != 4:
                ap.error(f"--zoom は X0,Y0,X1,Y1: {spec!r}")
            pix, path, pno = zoom(items, args.cols, args.width, box, scale=args.scale or 4.0, trim=args.trim)
            f = out.with_name(f"{out.stem}_p{pno}_" + "_".join(str(int(v)) for v in box) + ".png")
            pix.save(str(f))
            print(f"{f}  ({Path(path).name} の {pno} 頁、 {pix.width}x{pix.height})")
        return 0
    build(items, args.cols, args.width, args.bg, labels=args.labels, trim=args.trim).save(str(out))
    print(f"{out}  ({len(items)} 頁)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
