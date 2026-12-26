#!/usr/bin/env python3
"""md-page-count.py — 「N 頁まで」 と決めた md の文書を PDF に組んで、 頁数・頁ごとの埋まり方・紙からはみ出した行を測る。--selftest 内蔵。

なぜ: 「頁 1 枚」「2 頁まで」 の約束を字数や行数で見積もると、 code の区画と折り返しで外れる (実測: 1 行だけの折り返しが
数か所在ると 3 頁目に数行こぼれ、 直しては組む往復が続いた)。 組んで数え、 どの頁に何行分の余りが在るかを見て削る。

使い方:
  md-page-count.py <file.md> [--max 2] [--margin 18mm] [--fontsize 10pt] [--png <dir>] [--pdf <file>]
  md-page-count.py --selftest
出力: 頁数、 頁ごとの「本文の下端 / 版面の下端」 (100% = 一杯)、 紙の右端を越えた行の数 (= code の区画の長い行。 PDF では切れる)。
--png = 頁の画像を書く (目で見るため。 repo の外の dir を渡す)。 --pdf = 組んだ PDF を残す。
終了値: 0 = 収まった (--max 無しなら組めた) / 1 = --max を越えた / 2 = 使い方か組版の失敗・部品が無い。
⚠️ 頁数は余白・字の大きさ・組み方で変わる (実測: 題の組み方だけが違う 2 つの組版で、 同じ md が 2 頁と 3 頁に分かれた)
   = 約束の線ぎりぎりに詰めず、 相手に伝えるときは「この道具・A4・10pt・余白 18mm で 2 頁」 のように添える。
部品 = pandoc・lualatex (組み方は sync-built-pdfs.py の md の組版を呼ぶ) と PyMuPDF。 md は変えない。 OS: macOS / Linux。
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path


def typesetter():
    p = Path(__file__).resolve().parent / "sync-built-pdfs.py"
    spec = importlib.util.spec_from_file_location("sync_built_pdfs", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def lines_of(page):
    """(x1, y1, 字) を行ごとに。 頁番号 (下の余白に在る数字だけの行) は除く。"""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if not t or (t.isdigit() and ln["bbox"][1] > page.rect.height * 0.9):
                continue
            out.append((ln["bbox"][2], ln["bbox"][3], t))
    return out


def measure(doc, margin_pt):
    """頁ごとに {fill: 0〜1, over: 紙の右端を越えた行の数}。"""
    rows = []
    for page in doc:
        ls = lines_of(page)
        top, bottom = margin_pt, page.rect.height - margin_pt
        low = max((y for _, y, _ in ls), default=top)
        rows.append({"fill": max(0.0, min(1.0, (low - top) / (bottom - top))),
                     "over": sum(1 for x, _, _ in ls if x > page.rect.width)})
    return rows


def to_pt(s):
    s = s.strip()
    for unit, k in (("mm", 72 / 25.4), ("cm", 72 / 2.54), ("in", 72.0), ("pt", 1.0)):
        if s.endswith(unit):
            return float(s[:-len(unit)]) * k
    raise ValueError(f"長さの単位が分からない: {s} (mm・cm・in・pt)")


def report(rows, limit=None):
    out = [f"{len(rows)} 頁" + (f" (約束 {limit} 頁まで: {'収まっている' if len(rows) <= limit else '越えている'})" if limit else "")]
    for i, r in enumerate(rows, 1):
        out.append(f"  {i} 頁目: {r['fill'] * 100:.0f}% 埋まっている" + (f"、 紙の右端を越えた行 {r['over']}" if r["over"] else ""))
    return "\n".join(out)


def selftest():
    import fitz
    doc = fitz.open()
    for full in (True, False):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 790 if full else 200), "last line", fontsize=10)
        p.insert_text((295, 820), "1", fontsize=9)                       # a page number is not text
    doc[1].insert_text((560, 150), "a line of code that runs off the sheet", fontsize=10)
    r = measure(doc, 51)
    ok = [len(r) == 2, r[0]["fill"] > 0.95, 0.1 < r[1]["fill"] < 0.3, r[0]["over"] == 0, r[1]["over"] == 1,
          abs(to_pt("18mm") - 51.02) < 0.01, to_pt("1in") == 72.0,
          "越えている" in report(r, 1), "収まっている" in report(r, 2)]
    if all(ok) and shutil.which("pandoc") and shutil.which("lualatex", path=typesetter().tool_env()["PATH"]):
        with tempfile.TemporaryDirectory() as td:
            md = Path(td) / "a.md"
            md.write_text("# 題\n\n" + "本文の段落。\n\n" * 200, encoding="utf-8")
            n = len(run(md, "18mm", "10pt")[0])
            md.write_text("# 題\n\n本文の段落。\n", encoding="utf-8")
            ok += [n > 1, len(run(md, "18mm", "10pt")[0]) == 1]
    print("selftest:", "PASS" if all(ok) else f"FAIL {ok}", f"({len(ok)} 件)")
    return 0 if all(ok) else 1


def run(md, margin, fontsize, pdf=None, png=None):
    import fitz
    m = typesetter()
    env = m.tool_env()
    for tool in ("pandoc", "lualatex"):
        if not shutil.which(tool, path=env["PATH"]):
            raise RuntimeError(f"{tool} が無い")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "page.pdf"
        rule = {"toc": False, "pandoc_args": ["-V", "geometry:a4paper", "-V", f"geometry:margin={margin}", "-V", f"fontsize={fontsize}"]}
        r = m.md_typeset(Path(md).resolve(), out, m.md_header(env), rule, env, 0)
        if r["status"] != "ok":
            what = r.get("detail") or "字体に無い字 " + " ".join(f"{c} (U+{h})" for h, c in r.get("missing", []))
            raise RuntimeError("組めなかった: " + what)
        doc = fitz.open(out)
        rows = measure(doc, to_pt(margin))
        if png:
            Path(png).mkdir(parents=True, exist_ok=True)
            for i, p in enumerate(doc, 1):
                p.get_pixmap(dpi=70).save(str(Path(png) / f"{Path(md).stem}-p{i}.png"))
        doc.close()
        if pdf:
            shutil.copyfile(out, pdf)
    return rows, r.get("literal", [])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("md", nargs="?")
    ap.add_argument("--max", type=int)
    ap.add_argument("--margin", default="18mm")
    ap.add_argument("--fontsize", default="10pt")
    ap.add_argument("--png")
    ap.add_argument("--pdf")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.md or not Path(a.md).is_file():
        print("md の file を 1 つ渡す", file=sys.stderr)
        return 2
    try:
        rows, literal = run(a.md, a.margin, a.fontsize, a.pdf, a.png)
    except (RuntimeError, ValueError, ImportError) as e:
        print(e, file=sys.stderr)
        return 2
    print(report(rows, a.max) + f"\n  (A4・{a.fontsize}・余白 {a.margin})")
    if literal:
        print("  名前のまま出した命令:", " ".join(literal))
    return 1 if a.max and len(rows) > a.max else 0


if __name__ == "__main__":
    sys.exit(main())
