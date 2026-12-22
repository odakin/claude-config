#!/usr/bin/env python3
"""video-frame-sheet.py — 長い録画から等間隔 (または指定の時刻) のコマを切り出し、 時刻の札つきの一覧 PNG に並べる。 --selftest 内蔵。

場面: 講義・会議の録画を通しで見ずに、 どこで何が画面 (黒板・スライド) に出ていたかを見渡す。 等間隔の一覧で当たりを付け、
要る時刻だけを --at と --crop で大きく切り出して読む (黒板の字は、 そこまで拡大すれば読めることが多い)。

使い方:
  video-frame-sheet.py rec.mp4 --every 90 [--from 0:05:00 --to 1:20:00] [--cols 4] [--width 480]
  video-frame-sheet.py rec.mp4 --at 4:00,12:30,50:00 --crop 0,100,1280,400 --cols 1 --width 1920
  video-frame-sheet.py --selftest
時刻 = 秒か [h:]mm:ss。 --crop = x,y,幅,高さ (録画の画素)。 --per-sheet 枚ごとに 1 枚の一覧 (既定 20、 --cols 1 なら 3)。
--out <dir> (既定 = 一時 dir。 人や板書の写った画像が repo に紛れない)。 書いた一覧の path を 1 行ずつ出す。
札の時刻は録画の頭からの時刻。 時計の時刻が要るなら --clock 10:00:00 (録画を始めた時刻。 画面に焼き込まれた時計があれば、
1 コマ読んで決める) で、 札に時計の時刻も書く。
速さ: コマごとに頭出しするので録画の長さに依らない (90 分の録画の 60 コマで数秒)。 並べて走らせる ffmpeg は --jobs (既定 4)。
必要なもの: ffmpeg・ffprobe、 Pillow。 1 コマだけなら ffmpeg -ss <秒> -i <録画> -frames:v 1 out.png で足りる。
映像ファイルそのものの検査 (codec・長さ・壊れ) は inspect-video.py。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    print("video-frame-sheet: Pillow が要る = pip install pillow", file=sys.stderr)
    sys.exit(2)


def seconds(t: str) -> float:
    """'95' / '1:35' / '1:02:40' → 秒。"""
    p = t.strip().split(":")
    if not 1 <= len(p) <= 3 or (len(p) > 1 and any(float(v) >= 60 for v in p[1:])):
        raise ValueError(f"時刻は秒か [h:]mm:ss で: {t!r}")
    s = 0.0
    for v in p:
        s = s * 60 + float(v)
    return s


def hms(s: float) -> str:
    s = int(round(s))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def times(length: float, every: float | None, start: str | None, stop: str | None, at: str | None) -> list[float]:
    """切り出す時刻。 録画の外を指したら止める (ffmpeg は何も書かずに 0 で終わる)。"""
    if at:
        out = [seconds(t) for t in at.split(",") if t.strip()]
    else:
        a, z = seconds(start) if start else 0.0, min(seconds(stop) if stop else length, length)
        if not every or every <= 0:
            raise ValueError("--every (秒) か --at が要る")
        out = []
        while a < z - 0.05:
            out.append(a)
            a += every
    bad = [hms(t) for t in out if t < 0 or t >= length]
    if bad or not out:
        raise ValueError(f"録画の長さ {hms(length)} の外の時刻: {', '.join(bad) or '切り出す時刻が無い'}")
    return out


def duration(video: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def grab(video: Path, t: float, crop, width: int, dst: Path) -> Path:
    vf = (f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else "") + f"scale={width}:-2"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", vf, str(dst)],
                   check=True, stdin=subprocess.DEVNULL)
    if not dst.exists():
        raise ValueError(f"{hms(t)} のコマが取れない")
    return dst


def font(size: int):
    try:
        return ImageFont.load_default(size)
    except TypeError:  # 古い Pillow は大きさを選べない
        return ImageFont.load_default()


def sheet(frames: list[Path], labels: list[str], cols: int, dst: Path) -> Path:
    ims = [Image.open(f).convert("RGB") for f in frames]
    w, h = ims[0].size
    rows = -(-len(ims) // cols)
    out = Image.new("RGB", (cols * w, rows * h))
    f = font(max(14, w // 28))
    for i, (im, text) in enumerate(zip(ims, labels)):
        d = ImageDraw.Draw(im)
        box = d.textbbox((6, 4), text, font=f)
        d.rectangle([box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3], fill=(0, 0, 0))
        d.text((6, 4), text, fill=(255, 235, 60), font=f)
        out.paste(im, (i % cols * w, i // cols * h))
    out.save(dst)
    return dst


def build(args) -> list[Path]:
    video = Path(args.video).expanduser()
    ts = times(duration(video), args.every, args.start, args.stop, args.at)
    crop = [int(v) for v in args.crop.split(",")] if args.crop else None
    if crop and len(crop) != 4:
        raise ValueError("--crop は x,y,幅,高さ")
    clock = seconds(args.clock) if args.clock else None
    out = Path(args.out).expanduser() if args.out else Path(tempfile.mkdtemp(prefix="video-frame-sheet-"))
    out.mkdir(parents=True, exist_ok=True)
    per = args.per_sheet or (3 if args.cols == 1 else 20)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max(1, args.jobs)) as ex:
        fs = list(ex.map(lambda it: grab(video, it[1], crop, args.width, Path(tmp) / f"{it[0]:05d}.png"), enumerate(ts)))
        labels = [hms(t) + (f"  ({hms((clock + t) % 86400)})" if clock is not None else "") for t in ts]
        return [sheet(fs[i:i + per], labels[i:i + per], args.cols, out / f"{video.stem}_{n:02d}.png")
                for n, i in enumerate(range(0, len(fs), per), 1)]


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="録画のコマを時刻の札つきの一覧にする")
    ap.add_argument("video")
    ap.add_argument("--every", type=float, help="何秒おきに切り出すか")
    ap.add_argument("--from", dest="start")
    ap.add_argument("--to", dest="stop")
    ap.add_argument("--at", help="切り出す時刻をカンマ区切りで")
    ap.add_argument("--crop", help="x,y,幅,高さ (録画の画素)")
    ap.add_argument("--width", type=int, default=480, help="1 コマの幅 (既定 480)")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--per-sheet", type=int)
    ap.add_argument("--clock", help="録画を始めた時計の時刻 hh:mm:ss")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", help="書き出す dir (既定 = 一時 dir)")
    return ap


def selftest() -> int:
    fails = []

    def check(cond, name):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    def raises(fn):
        try:
            fn()
        except ValueError:
            return True
        return False

    check([seconds(t) for t in ("95", "1:35", "1:02:40")] == [95, 95, 3760] and raises(lambda: seconds("1:75")), "時刻を読む")
    check(times(10, 4, None, None, None) == [0, 4, 8] and times(100, 30, "0:20", "1:10", None) == [20, 50], "等間隔の時刻")
    check(raises(lambda: times(10, None, None, None, "3,12")) and raises(lambda: times(10, None, None, None, None)),
          "録画の外の時刻・間隔の無い指定は止まる")
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        print("SKIP 切り出し (ffmpeg が無い)")
    else:
        with tempfile.TemporaryDirectory() as t:  # 前半が赤・後半が青の 6 秒の映像
            v = Path(t) / "v.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x180:d=3", "-f", "lavfi", "-i",
                            "color=blue:s=320x180:d=3", "-filter_complex", "concat=n=2", "-pix_fmt", "yuv420p", str(v)], check=True)
            got = build(parser().parse_args([str(v), "--every", "2", "--cols", "3", "--width", "160", "--out", t + "/o", "--clock", "23:59:58"]))
            im = Image.open(got[0])
            px = [im.getpixel((i * 160 + 80, 70)) for i in range(3)]
            check(len(got) == 1 and im.size == (480, 90) and px[0][0] > 200 > 60 > px[0][2] and px[2][2] > 200 > 60 > px[2][0],
                  "指定の時刻のコマが、 順に並ぶ")
            got = build(parser().parse_args([str(v), "--at", "1,5", "--cols", "1", "--per-sheet", "1", "--crop", "0,0,160,90",
                                             "--width", "320", "--out", t + "/p"]))
            check([Image.open(g).size for g in got] == [(320, 180)] * 2, "切り抜いて拡大し、 枚数で一覧を分ける")
    print("video-frame-sheet selftest:", "ALL PASS" if not fails else f"FAIL {fails}")
    return 1 if fails else 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--selftest"]:
        return selftest()
    try:
        for p in build(parser().parse_args(argv)):
            print(p)
    except (ValueError, subprocess.CalledProcessError) as e:
        print(f"video-frame-sheet: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
