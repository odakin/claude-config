#!/usr/bin/env python3
"""pdf-shrink-images.py — PDF の大きな絵 (写真・背景) だけを JPEG に詰め直して軽くし、 文字と線はそのまま残す (メールに付けられる大きさにするとき。 全頁の文字の一致と絵の差を確かめてから書く)

なぜ: Keynote などが書き出す PDF は、 写真と背景を可逆圧縮のまま持つので、 数十頁で 20 MB 近くになり、 メールの上限
(encode 後 25 MB = 添付の file で約 18 MB) を越える。 大きい絵は数枚だけのことが多く、 そこだけ JPEG にすれば半分ほどになる。
印刷用の道具や Ghostscript で丸ごと作り直すと、 文字の層や図の線まで変わりうる。

使い方:
  pdf-shrink-images.py in.pdf --out out.pdf [--min-kb 500] [--quality 94] [--max-diff 40] [--dry-run]
  pdf-shrink-images.py --selftest
exit: 0 = 書いた (dry-run なら候補を出した) / 1 = 確かめに落ちた (書かない) / 2 = 引数・file の誤り

詰め直す絵 = PDF の中の大きさが --min-kb 以上で、 透け (SMask) の無い、 RGB に直せる絵。 透けのある絵と小さい絵・線画は触らない。
JPEG の方が大きくなる絵も触らない。
確かめ = 頁数・全頁の文字が同じ / 全頁を描いて、 画素の差の最大が --max-diff (0〜255) 以下。 越えたら書かずに exit 1。

勘所:
- 16 bit の背景 (滑らかな色の変わり目) は 8 bit の JPEG になる。 投影や画面では見分けにくいが、 原本は元の PDF を残す。
- 元の file は変えない (--out が元と同じなら止まる)。
- 書き出した後の大きさが上限に足りなければ、 --quality を下げる前に --min-kb を下げて、 詰める絵を増やす。
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import tempfile
from pathlib import Path

try:
    import fitz  # PyMuPDF
    from PIL import Image, ImageChops
except ImportError:  # pragma: no cover
    print("pdf-shrink-images: PyMuPDF (fitz) と Pillow が要る: pip install pymupdf pillow", file=sys.stderr)
    sys.exit(2)


def candidates(doc, min_bytes: int) -> list:
    """(xref, 頁, 今の大きさ) を大きい順に。 透けのある絵は入れない。"""
    seen = {}
    for pno in range(len(doc)):
        for im in doc[pno].get_images(full=True):
            xref, smask = im[0], im[1]
            if smask or xref in seen:
                continue
            size = len(doc.xref_stream_raw(xref) or b"")
            if size >= min_bytes:
                seen[xref] = (xref, pno, size)
    return sorted(seen.values(), key=lambda t: -t[2])


def to_jpeg(doc, xref: int, quality: int):
    pix = fitz.Pixmap(doc, xref)
    if pix.alpha or pix.colorspace is None:
        return None
    if pix.colorspace.n != 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, subsampling=0)
    return buf.getvalue()


def page_image(page, scale: float = 0.5):
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def faults(src: Path, new: Path, max_diff: int) -> list:
    out = []
    with fitz.open(src) as a, fitz.open(new) as b:
        if len(a) != len(b):
            return [f"頁数が違う: {len(a)} → {len(b)}"]
        for i in range(len(a)):
            if a[i].get_text() != b[i].get_text():
                out.append(f"{i + 1} 頁: 文字が違う")
            x, y = page_image(a[i]), page_image(b[i])
            if x.size != y.size:
                out.append(f"{i + 1} 頁: 頁の大きさが違う")
                continue
            worst = max(hi for _, hi in ImageChops.difference(x, y).getextrema())
            if worst > max_diff:
                out.append(f"{i + 1} 頁: 画素の差の最大 {worst} (許す値 {max_diff})")
    return out


def shrink(src: Path, out: Path, min_kb: int, quality: int, max_diff: int, dry: bool) -> int:
    doc = fitz.open(src)
    plan = candidates(doc, min_kb * 1024)
    if not plan:
        print(f"詰める絵が無い (透けの無い {min_kb} KB 以上の絵が 0 枚)")
        return 0 if dry else 1
    for xref, pno, size in plan:
        data = to_jpeg(doc, xref, quality)
        if data is None or len(data) >= size:
            print(f"  そのまま: {pno + 1} 頁の絵 (xref {xref}) {size // 1024} KB")
            continue
        print(f"  詰める:   {pno + 1} 頁の絵 (xref {xref}) {size // 1024} → {len(data) // 1024} KB")
        if not dry:
            doc[pno].replace_image(xref, stream=data)
    if dry:
        print("(試し: 書いていない)")
        return 0
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=str(out.parent))
    os.close(fd)
    try:
        doc.save(tmp, garbage=4, deflate=True)
        bad = faults(src, Path(tmp), max_diff)
        if bad:
            print("確かめに落ちた (書いていない):", file=sys.stderr)
            for line in bad[:10]:
                print("  " + line, file=sys.stderr)
            return 1
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print(f"書いた: {out}  {src.stat().st_size / 1e6:.1f} → {out.stat().st_size / 1e6:.1f} MB (全頁の文字が同じ、 画素の差は {max_diff} 以下)")
    return 0


def selftest() -> int:
    def sample(path: Path) -> None:
        # 滑らかな色の変わり目 + 文字 + 小さい絵 (合成)
        w, h = 900, 600
        big = Image.merge("RGB", [Image.linear_gradient("L").resize((w, h)), Image.radial_gradient("L").resize((w, h)),
                                  Image.effect_noise((w, h), 12)])
        small = Image.new("RGB", (40, 40), (200, 30, 30))
        doc = fitz.open()
        for k in range(2):
            page = doc.new_page(width=960, height=540)
            for img, rect in ((big, fitz.Rect(0, 0, 960, 540)), (small, fitz.Rect(20, 20, 60, 60))):
                buf = io.BytesIO()
                img.save(buf, "PNG")
                page.insert_image(rect, stream=buf.getvalue())
            page.insert_text((100, 300), f"sample page {k + 1}", fontsize=40)
        doc.save(path)

    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.pdf", Path(d) / "out.pdf"
        sample(src)
        before = src.read_bytes()
        ok = shrink(src, out, 100, 94, 40, False) == 0 and out.exists() and out.stat().st_size < src.stat().st_size
        same_src = src.read_bytes() == before
        strict = Path(d) / "strict.pdf"
        stops = shrink(src, strict, 100, 5, 0, False) == 1 and not strict.exists()  # 粗い圧縮 + 差を許さない = 書かない
        dry = Path(d) / "dry.pdf"
        tried = shrink(src, dry, 100, 94, 40, True) == 0 and not dry.exists()
        none = shrink(src, Path(d) / "none.pdf", 10 ** 6, 94, 40, False) == 1
    res = {"軽くなる": ok, "元を変えない": same_src, "差が大きければ書かない": stops, "試しは書かない": tried, "対象なしは exit 1": none}
    for name, val in res.items():
        print(("✅ " if val else "❌ ") + name)
    return 0 if all(res.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--min-kb", type=int, default=500)
    ap.add_argument("--quality", type=int, default=94)
    ap.add_argument("--max-diff", type=int, default=40)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.src or not (a.out or a.dry_run):
        ap.error("in.pdf と --out が要る (候補だけ見るなら --dry-run)")
    src = Path(a.src).expanduser()
    if not src.is_file():
        print(f"file が無い: {src}", file=sys.stderr)
        return 2
    out = Path(a.out).expanduser() if a.out else src.with_name("_dry.pdf")
    if out.resolve() == src.resolve():
        print("--out が元の file と同じ = 止めた (元は変えない)", file=sys.stderr)
        return 2
    return shrink(src, out, a.min_kb, a.quality, a.max_diff, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
