#!/usr/bin/env python3
"""grep-long-lines.py — 1 行が数千字の文書 (箇条 1 つ・表の 1 行に規則が全部入った規約など) から、 語の前後だけを「file:行:字の位置」 付きで出す。 同じ行の該当を全部出し、 読めなかった file と件数も言う (`grep … | cut -c1-N` は行の頭だけを残し、 後ろの該当を黙って落とす)。--selftest 内蔵

Why (実測): 規約の 1 行が 6 千字を超え、 探した語は 4 千字目より後ろに在った。 `grep <語> <file> | cut -c1-900` は
その行を「当たり」 として出すが、 見えるのは頭の 900 字 = 語の在る文は画面に出ない。 当たった行が見えるので、 読み手は
「その行は読んだ」 と思い、 要る文が在ることに気づかない。 `grep -o '.{0,N}語.{0,N}'` は、 macOS の grep では N が 255 までで、
locale の空の shell では字でなく byte で数える (conventions/shell-multibyte-truncation.md#wildcard-window-counts-bytes)。

Usage:
  grep-long-lines.py REGEX PATH [PATH ...] [--before N] [--after N] [-i] [--suffix .md,.py] [--max-per-line N]
      PATH = file か dir (dir は下位まで。 .git・node_modules・venv・__pycache__ は読まない。 --suffix は dir の中の file だけに効く)
      窓が重なる該当は 1 つにまとめ、 まとめた数を (×N) で書く
      --max-per-line N   1 行から出す窓の上限 (既定 0 = 全部)。 切ったら「この行にあと N」 と書く
  grep-long-lines.py --selftest
終了値: 0 = 該当あり / 1 = 該当なし (読んだ file の数を言う) / 2 = 引数の誤り・読めない path・file を 1 つも読めなかった
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "site-packages"}


def files_of(paths, suffixes):
    """(読む file, 無かった path)。 dir は下位まで、 名の順。"""
    out, missing = [], []
    for p in paths:
        if os.path.isfile(p):
            out.append(p)
        elif os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                out += [os.path.join(root, n) for n in sorted(names) if not suffixes or n.endswith(suffixes)]
        else:
            missing.append(p)
    return out, missing


def windows(line, pat, before, after):
    """1 行の該当を、 重なる窓をまとめて [(始め, 終わり, 件数, 最初の該当の位置)] で返す。 空の一致は数えない。"""
    out = []
    for m in pat.finditer(line):
        if m.start() == m.end():
            continue
        s, e = max(0, m.start() - before), min(len(line), m.end() + after)
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
            out[-1][2] += 1
        else:
            out.append([s, e, 1, m.start()])
    return out


def scan(files, pat, before, after, cap=0):
    """(出力の行, 該当の数, 読めた file の数, 読めなかった file)。"""
    lines, hits, read, bad = [], 0, 0, []
    for f in files:
        try:
            with open(f, "rb") as fh:
                data = fh.read()
        except OSError:
            bad.append(f)
            continue
        if b"\0" in data[:4096]:      # 画像・暗号化されたままの file は文書でない
            bad.append(f)
            continue
        read += 1
        for i, line in enumerate(data.decode("utf-8", "replace").split("\n"), 1):
            ws = windows(line, pat, before, after)
            hits += sum(w[2] for w in ws)
            shown = ws[:cap] if cap else ws
            for s, e, n, at in shown:
                text = ("…" if s else "") + line[s:e].strip() + ("…" if e < len(line) else "")
                lines.append(f"{f}:{i}:{at + 1}:{f' (×{n})' if n > 1 else ''} {text}")
            if len(shown) < len(ws):
                lines.append(f"{f}:{i}: この行にあと {sum(w[2] for w in ws[len(shown):])} 件 (--max-per-line)")
    return lines, hits, read, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("regex", nargs="?")
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--before", type=int, default=80)
    ap.add_argument("--after", type=int, default=160)
    ap.add_argument("-i", "--ignore-case", action="store_true")
    ap.add_argument("--suffix", default="", help="dir の中で読む file の終わりの字 (コンマ区切り、 例 .md,.py)")
    ap.add_argument("--max-per-line", type=int, default=0)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.regex or not a.paths:
        ap.error("REGEX と PATH が要る")
    try:
        pat = re.compile(a.regex, re.I if a.ignore_case else 0)
    except re.error as e:
        ap.error(f"正規表現を読めない: {e}")
    files, missing = files_of(a.paths, tuple(x for x in a.suffix.split(",") if x))
    lines, hits, read, bad = scan(files, pat, a.before, a.after, a.max_per_line)
    if lines:
        print("\n".join(lines))
    note = f"該当 {hits} 件 / 読んだ file {read}"
    if bad:
        note += f" / 読めなかった・文書でない file {len(bad)} (例 {bad[0]})"
    if missing:
        note += " / 無い path: " + ", ".join(missing)
    print(note, file=sys.stderr)
    if missing or not read:
        return 2
    return 0 if hits else 1


def selftest():
    results = []

    def check(name, ok):
        results.append(ok)
        print(("PASS " if ok else "FAIL ") + name)

    with tempfile.TemporaryDirectory() as d:
        long_line = "- 規則の頭。" + "あ" * 4500 + "盲点の文は後ろに在る。" + "い" * 1500 + "盲点の 2 つ目。"
        p = os.path.join(d, "rule.md")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("# 題\n" + long_line + "\n盲点 盲点\n")
        os.mkdir(os.path.join(d, ".git"))
        with open(os.path.join(d, ".git", "x.md"), "w", encoding="utf-8") as fh:
            fh.write("盲点\n")
        with open(os.path.join(d, "n.txt"), "w", encoding="utf-8") as fh:
            fh.write("盲点\n")
        with open(os.path.join(d, "b.bin"), "wb") as fh:
            fh.write(b"\0\1\2")
        pat = re.compile("盲点")
        out, hits, read, bad = scan([p], pat, 5, 12)
        check("行の 4,500 字目より後ろの該当も、 同じ行の 2 つ目も出る",
              sum(":2:" in x for x in out) == 2 and any("後ろに在る" in x for x in out) and any("2 つ目" in x for x in out))
        check("行の頭だけを残す切り方 (cut) では、 その文は残らない (foil)", "後ろに在る" not in long_line[:900])
        check("窓は字で数える (前 5 字・後ろ 12 字)", any(x.endswith("…あああああ盲点の文は後ろに在る。いいい…") for x in out))
        check("重なる窓は 1 つにまとめ、 件数を書く", any(":3:1: (×2) 盲点 盲点" in x for x in out) and hits == 4)
        cut, _h, _r, _b = scan([p], pat, 5, 12, cap=1)
        check("--max-per-line で切ったら、 残りの件数を言う", any("この行にあと 1 件" in x for x in cut))
        fs, missing = files_of([d, os.path.join(d, "none.md")], (".md",))
        check("dir は .git を読まず、 --suffix で絞り、 無い path を言う", [os.path.basename(f) for f in fs] == ["rule.md"] and len(missing) == 1)
        fs, _m = files_of([d], ())
        _o, _h, read, bad = scan(fs, pat, 5, 5)
        check("文書でない file は読まずに数える", read == 2 and [os.path.basename(b) for b in bad] == ["b.bin"])
        devnull = open(os.devnull, "w")
        saved = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = devnull
        try:
            codes = [main(["盲点", p]), main(["無い語", p]), main(["盲点", p, os.path.join(d, "none.md")]), main(["盲点", os.path.join(d, "b.bin")])]
        finally:
            sys.stdout, sys.stderr = saved
            devnull.close()
        check("終了値: 該当 0 / 該当なし 1 / 無い path 2 / 読める file なし 2", codes == [0, 1, 2, 2])
    print(f"selftest {'OK' if all(results) else 'FAILED'} ({sum(results)}/{len(results)})")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
