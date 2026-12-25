#!/usr/bin/env python3
"""photo-sheet.py — 何枚もの写真 (店の頁の screenshot など) から要る所を切り出し、 同じ大きさのマスに札つきで並べた 1 枚の画像を作る。 --selftest 内蔵。

場面: 見た目で選ぶ物の候補を人に見せる。 名前と説明の表では選べないので、 写真を同じ大きさに揃えて 1 枚に並べる
(規律 = conventions/concise-output.md#choices-by-look、 写真の集め方 = conventions/web-tools.md#product-photo-sheet)。

使い方:
  photo-sheet.py --out sheet.jpg [--cols 3] [--cell 420x480] [--fit cover|contain] '<画像>[@x0,y0,x1,y1]|<札>|<小さい字>' …
  photo-sheet.py --selftest
@x0,y0,x1,y1 = 元の画像の画素で切り出す範囲 (左上と右下。 省けば全体)。 札と小さい字は省ける。 file 名に | は使えない。
--fit cover (既定) = マスを埋めて、 はみ出す所を中央で切る / contain = 全体が入るように縮め、 余りは白。
札は候補ごとに違う字にする (前に見せた一覧と同じ番号・記号を使い回さない = concise-output.md#no-reused-numbers)。
札がマスの幅に入らないときは字を小さくし、 それでも入らない分は … で切る。 --out の拡張子で形式が決まる (.jpg は小さい、 .png は劣化なし)。
必要なもの: Pillow。 PDF の頁なら pdf-contact-sheet.py、 録画のコマなら video-frame-sheet.py。
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    print("photo-sheet: Pillow が要る = pip install pillow", file=sys.stderr)
    sys.exit(2)

FONTS = (
    "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/meiryob.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
)
GAP = 20
ITEM = re.compile(r"^(?P<path>.+?)(?:@(?P<box>\d+,\d+,\d+,\d+))?$")


def parse_item(s: str):
    """'a.jpg@0,0,10,20|札|小さい字' → (Path, box か None, 札, 小さい字)。"""
    parts = s.split("|")
    if len(parts) > 3:
        raise ValueError(f"| は 2 つまで: {s!r}")
    parts += [""] * (3 - len(parts))
    m = ITEM.match(parts[0])
    if not m:
        raise ValueError(f"画像の path が無い: {s!r}")
    box = tuple(int(v) for v in m["box"].split(",")) if m["box"] else None
    if box and not (box[0] < box[2] and box[1] < box[3]):
        raise ValueError(f"切り出す範囲は 左,上,右,下 の順で: {s!r}")
    return Path(m["path"]).expanduser(), box, parts[1].strip(), parts[2].strip()


def font(size: int):
    for p in FONTS:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def fit(im: Image.Image, w: int, h: int, mode: str) -> Image.Image:
    pick = max if mode == "cover" else min
    r = pick(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
    cell = Image.new("RGB", (w, h), "white")
    cell.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return cell


def draw_label(dr: ImageDraw.ImageDraw, x: int, y: int, text: str, size: int, width: int, color: str) -> None:
    f = font(size)
    while size > 9 and dr.textlength(text, font=f) > width:
        size -= 1
        f = font(size)
    if dr.textlength(text, font=f) > width:
        while text and dr.textlength(text + "…", font=f) > width:
            text = text[:-1]
        text += "…"
    dr.text((x, y), text, font=f, fill=color)


def build(items, cols: int, cell: tuple[int, int], mode: str) -> Image.Image:
    w, h = cell
    band = (38 if any(i[2] for i in items) else 0) + (30 if any(i[3] for i in items) else 0)
    cols = min(cols, len(items))
    rows = -(-len(items) // cols)
    sheet = Image.new("RGB", (cols * (w + GAP) + GAP, rows * (h + band + GAP) + GAP), "white")
    dr = ImageDraw.Draw(sheet)
    for n, (path, box, label, sub) in enumerate(items):
        with Image.open(path) as src:
            im = src.convert("RGB")
        if box:
            if box[2] > im.width or box[3] > im.height:
                raise ValueError(f"切り出す範囲が画像の外: {path.name} は {im.width}x{im.height}、 範囲 {box}")
            im = im.crop(box)
        x = GAP + (n % cols) * (w + GAP)
        y = GAP + (n // cols) * (h + band + GAP)
        sheet.paste(fit(im, w, h, mode), (x, y))
        if label:
            draw_label(dr, x, y + h + 6, label, 24, w, "black")
        if sub:
            draw_label(dr, x, y + h + 40, sub, 19, w, "#444444")
    return sheet


def selftest() -> int:
    bad = []

    def check(ok: bool, name: str) -> None:
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            bad.append(name)

    check(parse_item("a@1,2,3.jpg|札") == (Path("a@1,2,3.jpg"), None, "札", ""), "@ を含む file 名は範囲と読まない")
    check(parse_item("a.jpg@1,2,3,4|札|字") == (Path("a.jpg"), (1, 2, 3, 4), "札", "字"), "範囲・札・小さい字")
    for wrong in ("a.jpg@5,5,1,1", "a|b|c|d"):
        try:
            parse_item(wrong)
            check(False, f"断る: {wrong}")
        except ValueError:
            check(True, f"断る: {wrong}")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.png"
        im = Image.new("RGB", (200, 100), "red")
        im.paste("blue", (100, 0, 200, 100))
        im.save(p)
        s = build([parse_item(f"{p}@100,0,200,100|右"), parse_item(f"{p}|全体|" + "長い説明" * 20), parse_item(str(p))],
                  2, (80, 80), "contain")
        check(s.size == (2 * 100 + 20, 2 * (80 + 68 + 20) + 20), "3 枚を 2 列 = 2 段")
        check(s.getpixel((60, 60)) == (0, 0, 255), "切り出した右半分だけが入る")
        check(s.getpixel((160, 22)) == (255, 255, 255), "contain は余りが白")
        c = build([parse_item(str(p))], 3, (80, 80), "cover")
        check(c.size == (120, 120) and c.getpixel((22, 22)) == (255, 0, 0), "cover はマスを埋める・1 枚なら 1 列")
        right = s.crop((s.width - GAP + 1, 0, s.width, s.height))
        check(right.getextrema() == ((255, 255),) * 3, "長い字がマスの外へはみ出さない")
        try:
            build([parse_item(f"{p}@0,0,999,10")], 1, (80, 80), "cover")
            check(False, "画像の外の範囲を断る")
        except ValueError:
            check(True, "画像の外の範囲を断る")
    print("selftest: " + ("失敗 " + str(len(bad)) if bad else "すべて通った"))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("items", nargs="*", metavar="画像[@範囲]|札|小さい字")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--cell", default="420x480", metavar="幅x高さ")
    ap.add_argument("--fit", choices=("cover", "contain"), default="cover")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    m = re.fullmatch(r"(\d+)x(\d+)", a.cell)
    if not a.items or not a.out or a.cols < 1 or not m or not (int(m[1]) and int(m[2])):
        ap.error("画像を 1 つ以上と --out が要る (--cols は 1 以上、 --cell は 420x480 の形)")
    try:
        sheet = build([parse_item(s) for s in a.items], a.cols, (int(m[1]), int(m[2])), a.fit)
        sheet.save(a.out, **({"quality": 85, "optimize": True} if a.out.suffix.lower() in (".jpg", ".jpeg") else {}))
    except (OSError, ValueError) as e:
        print(f"photo-sheet: {e}", file=sys.stderr)
        return 1
    print(f"{a.out} ({sheet.width}x{sheet.height}、 {len(a.items)} 枚)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
