#!/usr/bin/env python3
"""keynote-structure.py を試すための、 合成した図と文だけの Keynote の書類を作る (PowerPoint の file を組んで、 Keynote に裏で読み込ませて保存する)。

  python3 make-keynote-sample.py <作る書類.key>        # 要る物 = python-pptx, matplotlib, pandoc, Keynote (前面には出さない)

1 頁目 = 白い台紙・図・札がばらばら / 2 頁目 = 本文の空きの上に式の絵が浮いている。 式を入れる段落 (目印 QFORMULA) も用意してある / 3 頁目 = 読み込みで作ったグループと、 行内の数式 (手本)
/ 4 頁目 = 触らない頁"""
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Pt

APP = "com.apple.Keynote"
M, A14 = "http://schemas.openxmlformats.org/officeDocument/2006/math", "http://schemas.microsoft.com/office/drawing/2010/main"


def pictures(d):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f, a = plt.subplots(figsize=(6, 4), dpi=150); a.plot([0, 1, 2, 3], [0, 1, 4, 9], lw=4); a.set_title("synthetic curve"); f.savefig(d / "synthetic-curve.png", facecolor="white"); plt.close(f)
    f = plt.figure(figsize=(5, 1)); f.text(0.02, 0.35, r"$y = \frac{a x + b}{c}$", fontsize=40, math_fontfamily="cm"); f.savefig(d / "synthetic-formula.pdf", transparent=True); f.savefig(d / "synthetic-formula.png", dpi=200, transparent=True); plt.close(f)


def omml(d, tex):
    subprocess.run(["pandoc", "-f", "markdown", "-t", "docx", "-o", str(d / "m.docx")], input=f"$${tex}$$", text=True, check=True)
    return etree.fromstring(zipfile.ZipFile(d / "m.docx").read("word/document.xml")).find(f".//{{{M}}}oMath")


def deck(d):
    prs = Presentation(); prs.slide_width, prs.slide_height = Pt(1920), Pt(1080); lay = {l.name: l for l in prs.slide_layouts}

    def page(title, lines=None, box=(100, 260, 900, 700)):
        s = prs.slides.add_slide(lay["Title and Content" if lines else "Title Only"]); t = s.shapes.title; t.left, t.top, t.width, t.height = Pt(100), Pt(60), Pt(1700), Pt(120); t.text_frame.text = title
        if lines:
            b = s.placeholders[1]; b.left, b.top, b.width, b.height = (Pt(v) for v in box); tf = b.text_frame
            for k, (text, before) in enumerate(lines):
                p = tf.paragraphs[0] if k == 0 else tf.add_paragraph(); r = p.add_run(); r.text = text; r.font.size = Pt(40); p.space_before = Pt(before); p.line_spacing = Pt(48)
        return s

    def figure(s, x, y):
        m = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Pt(x), Pt(y), Pt(700), Pt(500)); m.fill.solid(); m.fill.fore_color.rgb = RGBColor(255, 255, 255); m.line.fill.background()
        c = s.shapes.add_picture(str(d / "synthetic-curve.png"), Pt(x + 35), Pt(y + 40), Pt(630)); t = s.shapes.add_textbox(Pt(x + 20), Pt(y + 510), Pt(400), Pt(40)); t.text_frame.word_wrap = False; t.text_frame.text = "caption of the curve"
        return [m, c, t]

    s = page("Plate and figure", [("First point", 0), ("Second point", 30)]); figure(s, 1100, 260)
    s = page("Formula between lines", [("The line before", 0), ("QFORMULA", 10), ("The line after", 30)]); marker(s, "QFORMULA"); s.shapes.add_picture(str(d / "synthetic-formula.png"), Pt(400), Pt(560), Pt(500))
    s = page("Made by import", [("The line before", 0), ("QMATH", 10), ("The line after", 30)]); p = marker(s, "QMATH")
    for r in p._p.findall(qn("a:r")): p._p.remove(r)
    etree.SubElement(p._p, f"{{{A14}}}m", nsmap={"a14": A14}).append(omml(d, r"y=\frac{ax+b}{c}")); s.shapes.add_group_shape(shapes=figure(s, 1100, 260))
    page("Page to leave alone", [("Nothing changes here", 0), ("Nor here", 30)])
    f = d / "keynote-sample-import.pptx"; prs.save(str(f)); return f


def marker(s, word):
    """式を入れる段落 = 印なし・行間は倍率 (行が式の高さに広がる)・字は小さく (下に余分な空きを作らない)"""
    p = next(p for p in s.placeholders[1].text_frame.paragraphs if p.text == word); pp = p._p.get_or_add_pPr()
    for c in pp.findall(qn("a:lnSpc")): pp.remove(c)
    ln = etree.Element(qn("a:lnSpc")); etree.SubElement(ln, qn("a:spcPct")).set("val", "100000"); pp.insert(0, ln); etree.SubElement(pp, qn("a:buNone")); p.runs[0].font.size = Pt(10); return p


def osa(s):
    r = subprocess.run(["osascript", "-e", f'tell application id "{APP}"\n{s}\nend tell'], capture_output=True, text=True)
    if r.returncode: sys.exit("止まる: " + r.stderr.strip()[-300:])
    return r.stdout.strip()


def main():
    out = Path(sys.argv[1]).expanduser().resolve(); assert not out.exists(), f"もうある: {out}"
    with tempfile.TemporaryDirectory(dir="/private/tmp") as t:
        d = Path(t); pictures(d); f = deck(d)
        if osa("return name of documents"): sys.exit("止まる: Keynote に開いている書類がある")
        subprocess.run(["open", "-g", "-b", APP, str(f)], check=True)
        for _ in range(60):
            if f.stem in osa("return name of documents"): break
            time.sleep(0.5)
        else: sys.exit("読み込めない")
        osa(f'set d to first document whose name starts with "{f.stem}"\nsave d in POSIX file "{d / "s.key"}"\nclose d saving no'); out.write_bytes((d / "s.key").read_bytes()); print("作った", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
