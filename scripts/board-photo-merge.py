#!/usr/bin/env python3
"""board-photo-merge.py — 板書を直した後に撮った寄りの写真から、 直した所だけを広い写真の同じ位置に重ねる。 --selftest 内蔵。

場面: 黒板全体を撮った後で式を直し、 直した所だけを寄りで撮り直した。 並べて置くと、 直す前の式が PDF に残る。
同じ板の同じ字が両方に写っているので、 位置と大きさは目で合わせず、 字の対応から射影変換で決まる
(注を空いた場所に置く・矢印で引く、 のように置き場所を人が選ぶ場合はこの道具でなく Keynote の経路 =
conventions/chalkboard-close-up-merge.md)。

  1. 字の特徴点の対応から、 寄り → 広い写真の射影変換を求める (合った点が少ない・残差が大きいなら止まる)
  2. 明るさと字のコントラストを、 変わっていない所で広い写真に合わせる
  3. 2 枚で字が違う所を探し、 そこだけを差し替える (境目はぼかす)。 --region で場所を指定してもよい
  4. 直す前と後を上下に並べた確認の画像を書く = 必ず開いて見る

使い方:
  board-photo-merge.py board.pdf --wide 5 --close 6 --out board-new.pdf   # 1 頁 1 写真の PDF。 寄りの頁は落ちる
  board-photo-merge.py wide.jpg close.jpg --out merged.jpg
  共通: [--region x0,y0,x1,y1 …] (広い写真の画素。 何個でも)  [--check <確認の画像>] (既定 = 出力の隣の *_check.jpg)
  board-photo-merge.py --selftest

- 元の file は書き換えない (--out が入力と同じなら止まる)。 置き換えるときは、 元の PDF を控えに移してから。
- PDF のほかの頁の写真は 1 byte も変えない (書いた後に確かめる)。
- 差し替えた場所を全部表示する。 直した所は、 直していない字のすぐ隣にあると見なす = 合った字から離れた差
  (黒板の縁・粉受け・黒板消し) は使わず、 場所だけを表示する。 それが直した所なら --region で渡す。
必要なもの: opencv-python (または -headless)・numpy、 PDF なら PyMuPDF。 OS: macOS / Linux / Windows。
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

try:
    import cv2
    import numpy as np
except ImportError as e:  # pragma: no cover
    if sys.argv[1:2] == ["--selftest"]:
        print(f"SKIP board-photo-merge selftest: {e} (pip install opencv-python-headless numpy)")
        sys.exit(0)
    print("board-photo-merge: opencv と numpy が要る = pip install opencv-python-headless numpy", file=sys.stderr)
    sys.exit(2)

MIN_INLIERS = 25
MAX_MEDIAN_PX = 3.0   # 幅 4032 px の写真での残差の上限 (幅に比例させる)


class MergeError(RuntimeError):
    pass


def unit(im) -> float:
    """画素の大きさの単位 (幅 4032 px のスマホの写真を 1 とする)。"""
    return im.shape[1] / 4032


def odd(x: float) -> int:
    return max(3, int(round(x)) | 1)


def background(im, k: float):
    """黒板の地の明るさ (字を消した低周波)。"""
    s = cv2.erode(cv2.GaussianBlur(im, (0, 0), max(0.8, 2 * k)), np.ones((odd(41 * k),) * 2))
    return cv2.GaussianBlur(s, (0, 0), 30 * k)


def align(wide, close):
    """寄り → 広い写真の射影変換と、 合った点 (広い写真の座標)、 残差の中央値。"""
    gray = lambda im: cv2.createCLAHE(3.0, (16, 16)).apply(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
    sift, s = cv2.SIFT_create(20000), 0.5  # 寄りは大きく写るので、 縮めて字の太さを近づける
    k1, d1 = sift.detectAndCompute(cv2.resize(gray(close), None, fx=s, fy=s, interpolation=cv2.INTER_AREA), None)
    k2, d2 = sift.detectAndCompute(gray(wide), None)
    if d1 is None or d2 is None or len(k1) < 8 or len(k2) < 8:
        raise MergeError("写真から特徴点が取れない")
    pairs = [p for p in cv2.BFMatcher().knnMatch(d1, d2, k=2) if len(p) == 2]
    good = [a for a, b in pairs if a.distance < 0.72 * b.distance]
    if len(good) < 8:
        raise MergeError(f"2 枚に同じ字が見つからない (対応 {len(good)} 点) = 別の板の写真ではないか")
    src = np.float32([k1[a.queryIdx].pt for a in good]) / s
    dst = np.float32([k2[a.trainIdx].pt for a in good])
    cv2.setRNGSeed(0)
    H, ok = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 3.0 * max(unit(wide), 0.5), maxIters=20000, confidence=0.9999)
    n = 0 if ok is None else int(ok.sum())
    if H is None or n < MIN_INLIERS:
        raise MergeError(f"位置が合わない (対応 {len(good)} 点のうち合ったのは {n} 点、 {MIN_INLIERS} 点は要る)")
    ok = ok.ravel().astype(bool)
    err = float(np.median(np.linalg.norm(cv2.perspectiveTransform(src[ok][None], H)[0] - dst[ok], axis=1)))
    if err > MAX_MEDIAN_PX * max(unit(wide), 0.5):
        raise MergeError(f"重なりの残差が大きい (中央値 {err:.1f} px) = 板が平らに写っていないか、 途中で板が動いた")
    return H, dst[ok], err


def warp(close, H, size):
    """寄りを広い写真の座標へ。 縮むので 2 倍で重ねてから面積平均で縮める (そのまま重ねると字の線が細る)。"""
    w, h = size
    big = cv2.warpPerspective(close, np.diag([2, 2, 1.0]) @ H, (2 * w, 2 * h), flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REPLICATE)  # 外を黒にすると、 端の地が字に見える
    cover = cv2.warpPerspective(np.full(close.shape[:2], 255, np.uint8), H, (w, h), flags=cv2.INTER_NEAREST)
    return cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA), cover


def match_tone(wide, warped, ref):
    """warped の地と字のコントラストを、 ref (変わっていない所の mask) で wide に合わせる。"""
    k = unit(wide)
    wf, cf = wide.astype(np.float32), warped.astype(np.float32)
    wb, cb = background(wf, k), background(cf, k)
    hw, hc = (wf - wb)[ref], (cf - cb)[ref]
    out = np.empty_like(wf)
    for c in range(3):
        gain = np.percentile(hw[:, c], 99) / max(np.percentile(hc[:, c], 99), 1e-3)
        out[..., c] = wb[..., c] + (cf - cb)[..., c] * gain + np.median(hw[:, c]) - gain * np.median(hc[:, c])
    return out


def chalk(im, k: float):
    """字の画素。"""
    f = im.astype(np.float32)
    return ((f - background(f, k)).max(2) > 45).astype(np.uint8)


def changed_regions(wide, patch, cover, pts):
    """字が違う所の箱 (x0, y0, x1, y1) と、 使わない箱 (合った点から離れた所) の 2 つの list。

    書き足した線が元の字に重なる所は差として出ない = 近い差は 1 つの箱にまとめ、 箱ごと差し替える
    (差の出た所だけを替えると、 1 本の線が途中で切れる)。
    """
    k = unit(wide)
    a, b = chalk(wide, k), chalk(np.clip(patch, 0, 255), k)
    grow = lambda m, r: cv2.dilate(m, np.ones((odd(r * k),) * 2, np.uint8))
    inside = cv2.erode(cover, np.ones((odd(31 * k),) * 2, np.uint8)) > 0
    diff = ((a & (1 - grow(b, 15))) | (b & (1 - grow(a, 15)))) * inside
    n, lab, stat, _ = cv2.connectedComponentsWithStats(grow(diff.astype(np.uint8), 45), connectivity=8)
    use, skip = [], []
    for i in range(1, n):
        x, y, w, h = (int(v) for v in stat[i][:4])
        if int((diff[y:y + h, x:x + w] * (lab[y:y + h, x:x + w] == i)).sum()) < 120 * k * k:
            continue
        near = np.hypot(*(np.maximum(np.maximum([x, y] - pts, pts - [x + w, y + h]), 0)).T).min()
        (use if near <= 120 * k else skip).append([x, y, x + w, y + h])
    apart = lambda p, q: (max(p[0], q[0]) - min(p[2], q[2]), max(p[1], q[1]) - min(p[3], q[3]))
    grew = True
    while grew:  # 続けて書いた字の先の方は合った字から遠い = 使う箱のすぐ隣なら、 それも使う
        grew = False
        for r in list(skip):
            if any(max(apart(r, q)) < 50 * k for q in use):
                skip.remove(r)
                use.append(r)
                grew = True
    merged = True
    while merged:
        merged = False
        for i in range(len(use)):
            for j in range(i + 1, len(use)):
                p, q = use[i], use[j]
                dx, dy = apart(p, q)
                if dx < 220 * k and dy < 110 * k:
                    use[i] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])]
                    del use[j]
                    merged = True
                    break
            if merged:
                break
    H, W = wide.shape[:2]
    m = int(25 * k)
    use = [(max(0, r[0] - m), max(0, r[1] - m), min(W, r[2] + m), min(H, r[3] + m)) for r in use]
    return use, [tuple(r) for r in skip]


def merge(wide, close, regions=None):
    """→ (重ねた画像, 報告の dict)。"""
    h, w = wide.shape[:2]
    k = unit(wide)
    H, pts, err = align(wide, close)
    warped, cover = warp(close, H, (w, h))
    ref = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(ref, cv2.convexHull(pts).astype(np.int32), 1)
    ref = (ref > 0) & (cover > 0)
    patch = match_tone(wide, warped, ref)
    skipped, auto = [], not regions
    if auto:
        regions, skipped = changed_regions(wide, patch, cover, pts)
        if not regions:
            raise MergeError("2 枚で字の違う所が見つからない (直した所が寄りに写っているか確かめる)" if not skipped else
                             "差はあるが、 どれも合った字から離れている (縁・粉受けの恐れ)。 直した所なら --region で渡す: "
                             + " ".join(",".join(map(str, r)) for r in skipped))
    mask = np.zeros((h, w), np.uint8)
    for x0, y0, x1, y1 in regions:
        mask[max(0, y0):y1, max(0, x0):x1] = 255
    if auto:
        mask[cover == 0] = 0
    elif (cover[mask > 0] == 0).any():
        raise MergeError("差し替える場所が寄りの写真からはみ出す (--region を狭める)")
    # 境目はぼかす。 写真の端にかかる所はぼかさない (直す前の字が端に残る)
    pad = odd(20 * k)
    big = cv2.copyMakeBorder(mask, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    a = cv2.GaussianBlur(cv2.erode(big, np.ones((odd(11 * k),) * 2)), (0, 0), 4 * k)[pad:-pad, pad:-pad]
    a = a.astype(np.float32)[..., None] / 255
    out = np.where(a > 0, np.clip(wide * (1 - a) + patch * a, 0, 255), wide).astype(np.uint8)
    return out, {"inliers": len(pts), "residual": err, "regions": regions, "skipped": skipped}


def check_image(before, after, regions):
    """直した所の前後を上下に並べた画像。"""
    h, w = before.shape[:2]
    m = int(180 * unit(before))
    x0 = max(0, min(r[0] for r in regions) - m)
    y0 = max(0, min(r[1] for r in regions) - m)
    x1 = min(w, max(r[2] for r in regions) + m)
    y1 = min(h, max(r[3] for r in regions) + m)
    bar = np.full((8, x1 - x0, 3), 255, np.uint8)
    return np.vstack([before[y0:y1, x0:x1], bar, after[y0:y1, x0:x1]])


def report(info) -> None:
    print(f"合った点 {info['inliers']}、 残差の中央値 {info['residual']:.2f} px")
    print("差し替えた所 (x0, y0, x1, y1):", *info["regions"])
    if info["skipped"]:
        print("差があるが使わなかった所 (合った字から離れている = 縁・粉受けの恐れ。 直した所なら --region):", *info["skipped"])


def decode(data: bytes):
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise MergeError("画像として読めない")
    return im


def encode(im, ext: str = ".jpg") -> bytes:
    opt = [cv2.IMWRITE_JPEG_QUALITY, 95] if ext.lower() in (".jpg", ".jpeg") else []
    return cv2.imencode(ext, im, opt)[1].tobytes()


def merge_pdf(src: Path, wide_no: int, close_no: int, out: Path, regions):
    try:
        import fitz
    except ImportError:
        raise MergeError("PDF には PyMuPDF が要る = pip install pymupdf")
    d = fitz.open(src)

    def photo(doc, i):
        ims = doc[i].get_images()
        if len(ims) != 1 or doc[i].rotation:
            raise MergeError(f"{i + 1} 頁目が 1 枚の写真でない (画像 {len(ims)} 枚、 回転 {doc[i].rotation})")
        return doc.extract_image(ims[0][0])["image"]

    n = len(d)
    if not (1 <= wide_no <= n and 1 <= close_no <= n) or wide_no == close_no:
        raise MergeError(f"頁の指定が 1..{n} の中の別々の頁でない")
    wi, ci = wide_no - 1, close_no - 1
    before = decode(photo(d, wi))
    after, info = merge(before, decode(photo(d, ci)), regions)
    rect = d[wi].rect
    page = d.new_page(pno=wi, width=rect.width, height=rect.height)  # wide は wi + 1 へずれる
    page.insert_image(page.rect, stream=encode(after))
    d.delete_pages(sorted({wi + 1, ci + 1 if ci > wi else ci}))
    d.save(out, garbage=4, deflate=True)
    a, b = fitz.open(src), fitz.open(out)
    new = wi - (1 if ci < wi else 0)
    kept = [i for i in range(n) if i not in (wi, ci)]
    if len(b) != n - 1 or [photo(a, i) for i in kept] != [photo(b, j) for j in range(n - 1) if j != new]:
        out.unlink()
        raise MergeError("ほかの頁の写真が元と一致しない (書いた file は消した)")
    print(f"{n} 頁 → {n - 1} 頁 (ほかの {len(kept)} 頁の写真は元のまま)")
    return before, after, info


def run(args) -> int:
    regions = [tuple(int(v) for v in r.split(",")) for r in args.region or []]
    if any(len(r) != 4 or r[0] >= r[2] or r[1] >= r[3] for r in regions):
        raise MergeError("--region は x0,y0,x1,y1 (x0 < x1、 y0 < y1)")
    src, out = Path(args.source).expanduser(), Path(args.out).expanduser()
    if out.resolve() in {Path(p).expanduser().resolve() for p in (args.source, args.close_photo) if p}:
        raise MergeError("--out が入力と同じ = 元の file は書き換えない")
    if src.suffix.lower() == ".pdf":
        if not (args.wide and args.close):
            raise MergeError("PDF には --wide と --close (頁の番号) が要る")
        before, after, info = merge_pdf(src, args.wide, args.close, out, regions)
    else:
        if not args.close_photo:
            raise MergeError("写真なら 広い写真 と 寄りの写真 の 2 つを渡す")
        before = decode(src.read_bytes())
        after, info = merge(before, decode(Path(args.close_photo).expanduser().read_bytes()), regions)
        out.write_bytes(encode(after, out.suffix or ".jpg"))
    report(info)
    chk = Path(args.check).expanduser() if args.check else out.with_name(out.stem + "_check.jpg")
    chk.write_bytes(encode(check_image(before, after, info["regions"])))
    print(f"書いた: {out}\n確認の画像 (上 = 直す前、 下 = 直した後。 開いて見る): {chk}")
    return 0


# ---- selftest (合成の黒板。 実在の板書は使わない) ----

def _board(lines, size=(2016, 1134), seed=1):
    rng = np.random.default_rng(seed)
    im = np.full((size[1], size[0], 3), 38, np.float32) + rng.normal(0, 2, (size[1], size[0], 1))
    im = np.clip(im, 0, 255).astype(np.uint8)
    for x, y, t in lines:
        cv2.putText(im, t, (x, y), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.6, (225, 228, 230), 3, cv2.LINE_AA)
    return cv2.GaussianBlur(im, (0, 0), 0.7)


def selftest() -> int:
    fails = []

    def check(cond, name):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    common = [(60, 200, "Abc = 12 + xyz"), (90, 420, "Q(k) = Rst 47"), (900, 180, "F(u) := (u + 3)! / 9"),
              (930, 330, "Gmn = Hpq - 58"), (950, 480, "Wab (c ; d) = 6"), (980, 800, "to be continued"),
              (940, 940, "Jkl + 27 = zyx"), (880, 640, "= 5"), (1000, 720, "Bt! 47 kd"), (1500, 650, "Ey 35 + w")]
    before, truth = _board(common + [(1000, 640, "(Mk - 2)!")]), _board(common + [(1000, 640, "(Mk - 2 + 5)!")])
    M = cv2.getPerspectiveTransform(np.float32([[820, 90], [1960, 60], [1990, 1010], [800, 990]]),
                                    np.float32([[0, 0], [2015, 0], [2015, 1133], [0, 1133]]))
    close = cv2.convertScaleAbs(cv2.warpPerspective(truth, M, (2016, 1134), flags=cv2.INTER_CUBIC), alpha=0.9, beta=30)
    out, info = merge(before, close)
    box = (slice(590, 670), slice(990, 1400))
    err = lambda a, b: float(np.abs(a.astype(int) - b.astype(int))[box].mean())
    check(err(out, truth) < 0.35 * err(before, truth), f"直した字が入る (差 {err(before, truth):.1f} → {err(out, truth):.1f})")
    x0, y0, x1, y1 = info["regions"][0]
    check(len(info["regions"]) == 1 and 900 < x0 < 1400 and 540 < y0 < 700, "直した所だけを 1 か所見つける")
    far = np.ones(before.shape[:2], bool)
    far[max(0, y0 - 12):y1 + 12, max(0, x0 - 12):x1 + 12] = False
    check(np.array_equal(out[far], before[far]), "差し替えた所の外は 1 画素も変わらない")
    out2, info2 = merge(before, close, [(985, 580, 1420, 680)])
    check(info2["regions"] == [(985, 580, 1420, 680)] and err(out2, truth) < 0.35 * err(before, truth), "--region で場所を指定できる")

    def stops(fn, word):
        try:
            fn()
        except MergeError as e:
            return word in str(e)
        return False

    other = _board([(100, 300, "Mno 83 vut"), (400, 700, "e e e 5 5")], seed=7)
    check(stops(lambda: merge(before, other), ""), "別の板の写真なら止まる")
    same = cv2.warpPerspective(before, M, (2016, 1134), flags=cv2.INTER_CUBIC)
    check(stops(lambda: merge(before, same), "見つからない"), "字の違いが無ければ止まる")
    lone = same.copy()
    cv2.line(lone, (1700, 60), (1990, 90), (240, 240, 240), 14)
    check(stops(lambda: merge(before, lone), "--region"), "合った字から離れた差だけなら、 場所を示して止まる")
    check(stops(lambda: merge(before, close, [(0, 0, 500, 500)]), "はみ出す"), "寄りに写っていない場所の指定は止まる")
    try:
        import fitz
    except ImportError:
        fitz = None
        print("SKIP PDF (PyMuPDF が無い)")
    if fitz:
        with tempfile.TemporaryDirectory() as t:
            for order, wide_no, close_no in (((truth, before, close, other), 2, 3), ((close, truth, before, other), 3, 1)):
                p, q = Path(t) / f"a{wide_no}.pdf", Path(t) / f"b{wide_no}.pdf"
                d = fitz.open()
                for im in order:
                    pg = d.new_page(width=2016, height=1134)
                    pg.insert_image(pg.rect, stream=encode(im))
                d.save(p)
                raw = p.read_bytes()
                rc = main([str(p), "--wide", str(wide_no), "--close", str(close_no), "--out", str(q)])
                b = fitz.open(q)
                got = decode(b.extract_image(b[1].get_images()[0][0])["image"])
                check(rc == 0 and len(b) == 3 and err(got, truth) < 0.35 * err(before, truth) and p.read_bytes() == raw,
                      f"PDF: 広い写真の頁だけが直り、 寄りの頁が落ち、 元の file は変わらない (広い {wide_no}・寄り {close_no})")
            check(main([str(p), "--wide", "3", "--close", "1", "--out", str(p)]) == 1, "入力への上書きは止まる")
    print("board-photo-merge selftest:", "ALL PASS" if not fails else f"FAIL {fails}")
    return 1 if fails else 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description="直した後の寄りの写真から、 直した所だけを広い板書の写真に重ねる")
    ap.add_argument("source", help="板書の PDF (1 頁 1 写真)、 または広い写真")
    ap.add_argument("close_photo", nargs="?", help="寄りの写真 (source が写真のとき)")
    ap.add_argument("--wide", type=int, help="PDF の中の広い写真の頁 (1 始まり)")
    ap.add_argument("--close", type=int, help="PDF の中の寄りの写真の頁 (1 始まり)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--region", action="append", help="差し替える場所 x0,y0,x1,y1 (広い写真の画素。 既定 = 自動で探す)")
    ap.add_argument("--check", help="確認の画像の path")
    try:
        return run(ap.parse_args(argv))
    except MergeError as e:
        print(f"board-photo-merge: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
