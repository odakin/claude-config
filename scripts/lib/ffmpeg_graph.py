#!/usr/bin/env python3
"""ffmpeg_graph.py — 長い filter graph を file で ffmpeg に渡す引数を、 入っている ffmpeg の版に合わせて選ぶ (古い版 = -filter_complex_script、 無い版 = -/filter_complex)

なぜ file で渡すか: 切る所が何百もある録音では graph が command 行の長さの上限 (Windows 約 3 万字、 Linux の 1 引数 約 13 万字) を
越えるので、 -filter_complex に直に書けない。
なぜ選ぶか (Changelog と実測): file から読む書き方は版で違い、 どちらか一方では全部の版で動かない。
    -filter_complex_script <file>   古い版から在る。 9 では無くなり「Option not found」 で落ちる (実測 = 9.0.2)
    -/filter_complex <file>         7.0 で入った (任意の option の値を file から読む -/opt の形)。 6 までは無い
版の番号は読まない (開発版の番号は形が違う)。 `ffmpeg -h long` の一覧に古い名が在れば古い書き方、 無ければ新しい書き方。

使い方 (import):
    from ffmpeg_graph import graph_args
    with graph_args(graph) as ga:
        subprocess.run(["ffmpeg", "-nostdin", "-i", src, *ga, "-map", "[o]", out], check=True)
    # graph の一時 file は、 失敗しても with を抜けるときに消える
確かめ:  python3 scripts/lib/ffmpeg_graph.py --selftest
"""
from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterator

OLD, NEW = "-filter_complex_script", "-/filter_complex"


def option_from_help(help_text: str) -> str:
    """ffmpeg -h long の出力から、 graph を file で渡す option を選ぶ。"""
    names = {line.split()[0].split("[")[0] for line in help_text.splitlines() if line.startswith("-")}
    return OLD if OLD in names else NEW


def graph_option() -> str:
    """今の PATH の ffmpeg で使える option。 help が読めなければ新しい書き方 (合わなければ ffmpeg 自身が止まって言う)。"""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-h", "long"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return option_from_help(r.stdout)


@contextlib.contextmanager
def graph_args(graph: str) -> Iterator[list]:
    """graph を一時 file に書き、 ffmpeg に渡す引数 2 つを返す。"""
    fd, path = tempfile.mkstemp(suffix=".txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(graph)
        yield [graph_option(), path]
    finally:
        Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------- selftest

# 別の版の代わり: 本物の ffmpeg の手前に置き、 片方の書き方だけを受け付ける (graph の中身は -filter_complex で本物に渡す)
_FAKE = """#!/bin/sh
if [ "$3" = long ]; then
  echo "Advanced global options:"
  [ "{has}" = "{old}" ] && echo "{old} <filename>  read complex filtergraph description from a file"
  exit 0
fi
n=$#; i=0
while [ $i -lt $n ]; do
  a="$1"; shift; i=$((i + 1))
  case "$a" in
    "{has}") g="$(cat "$1")"; shift; i=$((i + 1)); set -- "$@" -filter_complex "$g" ;;
    "{old}"|"{new}") echo "Unrecognized option '$a'." >&2; exit 8 ;;
    *) set -- "$@" "$a" ;;
  esac
done
exec "{real}" "$@"
"""


def selftest() -> int:
    ok = True

    def check(cond, label):
        nonlocal ok
        print(("  ✅ " if cond else "  ❌ ") + label)
        ok = ok and bool(cond)

    check(option_from_help("Advanced global options:\n-filter_complex_script <filename>  read …\n") == OLD, "help に古い名が在る版")
    check(option_from_help("-filter_complex_script filename  read …\n") == OLD, "同じ (引数の書き方が違う版)")
    check(option_from_help("-filter_complex <graph>  create …\n-filter_complex_threads  number …\n") == NEW, "help に古い名が無い版")
    check(option_from_help("") == NEW, "help が読めない → 新しい書き方")
    real = shutil.which("ffmpeg")
    if not real or not shutil.which("ffprobe"):
        print("SKIP: ffmpeg・ffprobe が無いので、 本物で作る試験は飛ばした")
        print("selftest:", "ALL PASS" if ok else "FAIL")
        return 0 if ok else 1
    left = None
    with contextlib.suppress(RuntimeError):
        with graph_args("x") as ga:
            left = Path(ga[1])
            raise RuntimeError
    check(left is not None and not left.exists(), "途中で失敗しても一時 file が残らない")

    graph = "[0:a]atrim=0:1,asetpts=PTS-STARTPTS[a];[0:a]atrim=2:3,asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d=0.1[o]"
    path0 = os.environ["PATH"]
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "in.flac"
        subprocess.run([real, "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=4", str(src)], check=True)

        def make(label, option=None):
            out = Path(d) / f"{label}.flac"
            with graph_args(graph) as ga:
                r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(src),
                                    *([option, ga[1]] if option else ga), "-map", "[o]", str(out)], capture_output=True)
            if r.returncode:
                return None, ga[0]
            dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                 capture_output=True, text=True, check=True).stdout
            return float(dur), ga[0]

        dur, opt = make("real")
        check(dur is not None and abs(dur - 1.9) < 0.02, f"入っている ffmpeg で作れて、 長さが合う ({opt}、 {dur} 秒)")
        if os.name == "nt":
            print("SKIP: 別の版の代わり (sh の script) は Windows では試さない")
        else:
            try:
                for label, has, other in (("古い版", OLD, NEW), ("新しい版", NEW, OLD)):
                    fake = Path(d) / label
                    fake.mkdir()
                    (fake / "ffmpeg").write_text(_FAKE.format(has=has, old=OLD, new=NEW, real=real), encoding="utf-8")
                    (fake / "ffmpeg").chmod(0o755)
                    os.environ["PATH"] = f"{fake}{os.pathsep}{path0}"
                    dur, opt = make("fake-" + label)
                    check(opt == has and dur is not None and abs(dur - 1.9) < 0.02, f"{label}の代わり: {has} を選び、 長さが合う")
                    check(make("bad-" + label, other)[0] is None, f"{label}の代わり: 決め打ちの {other} では落ちる (対照)")
            finally:
                os.environ["PATH"] = path0
    print("selftest:", "ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv[1:]:
        sys.exit(selftest())
    print(__doc__)
