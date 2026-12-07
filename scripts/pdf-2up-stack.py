#!/usr/bin/env python3
"""pdf-2up-stack.py — 横長の頁 (スライド) を縦置きの紙 1 枚に上下 2 枚ずつ並べた印刷用 PDF を作る (2 in 1)。

なぜ在るか:
    16:9 のスライドの PDF (PowerPoint・Keynote・Beamer の書き出し) は A4 より幅が広いことがあり
    (例 = 960 × 540 pt = 33.9 × 19.1 cm)、 等倍で刷ると右が紙に乗らずに切れる。 「2 in 1・縦置き・上下に並べて・
    左右開き (両面の長辺とじ)」 で刷るには、 頁を縦の紙の半面 (A4 なら A5 横) の幅に縮めて上下に置いた PDF を作る。
    縦置きの紙にすれば両面は普通の長辺とじ (左とじ) で済み、 横置きの頁の両面が上とじに出る問題を避けられる
    (conventions/office-automation.md#duplex-bind-edge-landscape)。 driver の N-up に任せると、 並べ方 (左右か上下か)・
    余白・縮め方が queue ごとに違い、 刷る前に画像で確かめられない = 刷る file 自体を 2 in 1 にする。

使い方:
    python3 pdf-2up-stack.py <slides.pdf> --out-dir <dir> [--paper a4] [--margin-mm 10] [--printer <queue>]
    → <dir>/<名前>-2in1.pdf          vector の版 (画面で見る用)
      <dir>/<名前>-2in1-print.pdf    pdf-print-preflight.py の --rasterize が作る 600 dpi の版 (刷るのはこちら)
      <dir>/preview/<名前>-2in1-pNN.png と -p01-right-edge.png (全頁と、 1 枚目の右端の拡大 = 刷る前に目で見る)
    python3 pdf-2up-stack.py <slides.pdf> --out-dir <dir> --no-raster   # 組むだけ (preflight を回さない)
    python3 pdf-2up-stack.py --selftest

    縦長の頁があれば組まずに止まり、 頁の大きさと本文の範囲 (紙の幅に収まるか) を出す = 縦長の文書はそのまま刷る
    (--force で縦長の頁も同じ形に組む = 1 頁が小さくなる)。
    preflight の頁の役割の推定は、 見出しが「…について」 の頁などを説明書きと読んで止めることがある。 読むための資料なら
    --include-flagged '<理由>' を渡す (preflight にそのまま渡す、 理由は出力の宣言に残る)。

刷る (両面・長辺とじ。 option の名は queue ごとに違う = lpoptions -p <queue> -l で確かめる):
    lp -d <queue> -o PageSize=A4 -o sides=two-sided-long-edge <名前>-2in1-print.pdf

依存: PyMuPDF (fitz)。 同じ dir の pdf-print-preflight.py (--no-raster のときは要らない)。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import fitz  # PyMuPDF

MM = 72 / 25.4
PAPERS = {"a4": (595.28, 841.89), "a3": (841.89, 1190.55), "b5": (515.91, 728.50), "letter": (612.0, 792.0)}
FRAME_GRAY = 0.6          # 白地の頁の境目を見せる細い枠
FRAME_WIDTH = 0.5
PREFLIGHT = Path(__file__).resolve().parent / "pdf-print-preflight.py"


def content_box(page: fitz.Page) -> fitz.Rect:
    """文字と図形が占める範囲 (頁の座標)。 空なら空の Rect。"""
    box = fitz.Rect()
    for b in page.get_text("dict")["blocks"]:
        box |= fitz.Rect(b["bbox"])
    for d in page.get_drawings():
        box |= d["rect"]
    return box


def compose(src: fitz.Document, paper: tuple[float, float], margin: float, frame: bool) -> tuple[fitz.Document, list[fitz.Rect]]:
    """src の頁を 2 枚ずつ紙の上半分・下半分に、 縦横比を保って置く。 置いた枠の一覧も返す。"""
    pw, ph = paper
    half = ph / 2
    out = fitz.open()
    rects: list[fitz.Rect] = []
    for i in range(0, len(src), 2):
        page = out.new_page(width=pw, height=ph)
        for slot, j in enumerate((i, i + 1)):
            if j >= len(src):
                break
            r = src[j].rect
            w = pw - 2 * margin
            h = w * r.height / r.width
            if h > half - 2 * margin:            # 縦に近い頁は高さで決める
                h = half - 2 * margin
                w = h * r.width / r.height
            x0 = (pw - w) / 2
            y0 = slot * half + (half - h) / 2
            rect = fitz.Rect(x0, y0, x0 + w, y0 + h)
            page.show_pdf_page(rect, src, j)
            if frame:
                page.draw_rect(rect, color=(FRAME_GRAY,) * 3, width=FRAME_WIDTH)
            rects.append(rect)
    return out, rects


def portrait_report(src: fitz.Document, pages: list[int]) -> None:
    for n in pages[:5]:
        p = src[n - 1]
        c = content_box(p)
        fits = c.is_empty or (c.x0 >= 0 and c.x1 <= p.rect.width)
        print(f"  p.{n}: 頁 {p.rect.width:.0f} × {p.rect.height:.0f} pt、 本文の範囲 = 横 {c.x0:.1f}〜{c.x1:.1f} pt"
              f" ({'紙の幅に収まる' if fits else '紙の幅を越える'})")


def build(pdf: Path, out_dir: Path, paper: str, margin_mm: float, frame: bool, force: bool,
          raster: bool, dpi: int, printer: str, include_flagged: str) -> int:
    src = fitz.open(pdf)
    portrait = [i + 1 for i, p in enumerate(src) if p.rect.width <= p.rect.height]
    if portrait and not force:
        print(f"🛑 縦長の頁がある ({len(portrait)} 頁) = 等倍の紙に収まる形。 組まずにそのまま刷る (組むなら --force):")
        portrait_report(src, portrait)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = pdf.stem + "-2in1"
    vec = out_dir / f"{stem}.pdf"
    prt = out_dir / f"{stem}-print.pdf"
    doc, rects = compose(src, PAPERS[paper], margin_mm * MM, frame)
    doc.set_metadata({"title": f"{pdf.stem} (2 in 1)", "creator": "pdf-2up-stack.py"})
    doc.save(vec, garbage=3, deflate=True)
    r0 = rects[0]
    print(f"組んだ: {pdf.name} {len(src)} 頁 → {paper.upper()} 縦 {len(doc)} 頁 ({vec})")
    print(f"  1 枚の大きさ = {r0.width / MM:.1f} × {r0.height / MM:.1f} mm、 左右の余白 = {r0.x0 / MM:.1f} mm")
    if not raster:
        return 0
    cmd = [sys.executable, str(PREFLIGHT), str(vec), "--rasterize", str(prt), "--pages", "all",
           "--dpi", str(dpi), "--expect-pages", str(len(doc))]
    if include_flagged:
        cmd += ["--include-flagged", include_flagged]
    if printer:
        cmd += ["--printer", printer]
    print("preflight:", " ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode != 0 or not prt.exists():
        print(f"🛑 preflight が通らない (exit {r.returncode}) = 刷らない")
        return 1
    prev = out_dir / "preview"
    prev.mkdir(exist_ok=True)
    d = fitz.open(prt)
    for k, p in enumerate(d, 1):
        p.get_pixmap(dpi=110).save(prev / f"{stem}-p{k:02d}.png")
    pw = d[0].rect.width
    clip = fitz.Rect(r0.x1 - 40 * MM, max(0, r0.y0 - 8 * MM), pw, r0.y0 + 45 * MM)
    d[0].get_pixmap(dpi=300, clip=clip).save(prev / f"{stem}-p01-right-edge.png")
    print(f"確かめる画像: {prev}/{stem}-p01.png ほか {len(d)} 枚、 右端の拡大 = {stem}-p01-right-edge.png")
    return 0


def selftest() -> None:
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        src = fitz.open()
        for k in range(3):                       # 16:9 の頁 3 枚 = 2 枚目の紙は上だけ
            p = src.new_page(width=960, height=540)
            p.insert_text((40, 80), f"slide {k + 1}", fontsize=40)
        doc, rects = compose(src, PAPERS["a4"], 10 * MM, True)
        assert len(doc) == 2, len(doc)
        assert len(rects) == 3
        pw, ph = PAPERS["a4"]
        for r in rects:
            assert r.x0 >= 10 * MM - 0.01 and r.x1 <= pw - 10 * MM + 0.01, r
            assert abs(r.width / r.height - 960 / 540) < 1e-6, r
        assert rects[0].y1 <= ph / 2 <= rects[1].y0, (rects[0], rects[1])   # 上下に分かれる
        assert "slide 3" in doc[1].get_text()
        # 縦長の頁は組まずに止まる (exit 2)
        por = fitz.open()
        por.new_page(width=595.28, height=841.89).insert_text((72, 100), "portrait")
        por.save(t / "por.pdf")
        assert build(t / "por.pdf", t / "out", "a4", 10, True, False, False, 600, "", "") == 2
        src.save(t / "s.pdf")
        assert build(t / "s.pdf", t / "out", "a4", 10, True, False, False, 600, "", "") == 0
        assert (t / "out" / "s-2in1.pdf").exists()
    print("selftest: OK")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pdf", type=Path, nargs="?")
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--paper", choices=sorted(PAPERS), default="a4")
    ap.add_argument("--margin-mm", type=float, default=10.0, help="左右の余白 (既定 10 mm = 刷れない縁より広く)")
    ap.add_argument("--no-frame", action="store_true", help="頁の周りの細い枠を描かない")
    ap.add_argument("--force", action="store_true", help="縦長の頁も組む")
    ap.add_argument("--no-raster", action="store_true", help="preflight と raster を回さない")
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--printer", default="", help="preflight で本体の用紙を聞く queue")
    ap.add_argument("--include-flagged", default="", help="preflight が説明書きと推定した頁を残す理由")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return
    if not a.pdf or not a.out_dir:
        ap.error("PDF と --out-dir が要る")
    sys.exit(build(a.pdf, a.out_dir, a.paper, a.margin_mm, not a.no_frame, a.force,
                   not a.no_raster, a.dpi, a.printer, a.include_flagged))


if __name__ == "__main__":
    main()
