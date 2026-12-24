#!/usr/bin/env python3
"""diff-form-pptx.py — 様式 pptx の記入を配布の様式と比べる（図形の消失・増加・移動 / 記入欄でない字の変化 / 表の見出しの変化 / 様式の例・ガイドの字の消し残し / 決まっていない印の残り、--selftest 内蔵、office-automation.md#diff-form-pptx-detection）

xlsx の diff-form-xlsx.py、 docx の diff-form-docx.py の PowerPoint 版。 pptx の様式は、 記入欄も見出しも同じ
テキストの図形なので、 記入の script が見出しの図形を上書きしても、 例の字を残しても、 file は正常に開ける。

使い方:
  diff-form-pptx.py <記入.pptx> <様式.pptx> [--fields NAME,NAME,…] [--may-vanish PREFIX,…]
                    [--may-move NAME,…] [--header-rows N | NAME=N,…] [--marks ★,〔 | --marks ''] [--ok-text 字句 …]
  diff-form-pptx.py --list <様式.pptx>          # 図形の名前・位置・字の一覧 (記入欄の名前を決めるとき)
  diff-form-pptx.py --selftest

--fields      記入してよい図形の名前。 渡すと、 それ以外の図形の字の変化が ❌ になる。 渡さなければ、 字の変わった図形を ⚠ で並べる
--may-vanish  消してよい図形の名前の頭 (使わない ✓ など)
--may-move    位置か大きさを変えてよい図形の名前 (長い題で欄を広げたときなど。 変えたことを承知で名指しする)
--header-rows 表の見出しの行数 (既定 1。 表ごとに違うなら NAME=N)
--marks       決まっていない所の印 (既定 ★ 〔 ＿＿)。 記入の字に残っていれば ❌。 下書きを見るときは --marks ''
--ok-text     様式の字のまま残してよい字句 (欄の中の項目名など)

❌ (終了値 1) = 図形が消えた・増えた・動いた / 記入欄でない字が変わった / 表の見出しが変わった / 様式の例・ガイドの行が記入欄に残った / 印が残った
⚠ (終了値 0) = --fields を渡さないときの、 字の変わった図形

見ないもの: 字のはみ出し・重なり・font (= PDF にして頁の画像を見る、 pptx-to-pdf.sh)、 グループの中の図形の位置 (字は見る)、 書いた中身の正しさ。
要るもの: python-pptx。
"""
import argparse
import io
import sys

EMU_PT = 12700


def walk(shapes, group=None):
    """(図形, その図形を含む一番外のグループの名前)"""
    for x in shapes:
        yield x, group
        if hasattr(x, "shapes"):
            yield from walk(x.shapes, group or x.name)


def rows_of(x):
    return [[c.text for c in r.cells] for r in x.table.rows] if getattr(x, "has_table", False) and x.has_table else None


def read(path):
    """[(スライド番号, 図形の名前, 同じ名前の何番目)] → {pos, text, rows}"""
    from pptx import Presentation
    out, seen = {}, {}
    for n, s in enumerate(Presentation(path).slides, 1):
        for x, group in walk(s.shapes):
            k = (n, x.name)
            seen[k] = seen.get(k, 0) + 1
            pos = None if group else tuple(round((v or 0) / EMU_PT) for v in (x.left, x.top, x.width, x.height))
            out[(n, x.name, seen[k])] = {"pos": pos, "group": group, "rows": rows_of(x),
                                         "text": x.text_frame.text if getattr(x, "has_text_frame", False) else ""}
    return out


def label(k):
    return f"{k[0]} 枚目 {k[1]}" + (f" ({k[2]} 個目)" if k[2] > 1 else "")


def lines(text):
    return [t.strip() for t in text.replace("\v", "\n").split("\n") if t.strip()]


def compare(filled, blank, fields=None, may_vanish=(), may_move=(), header_rows=1, marks=("★", "〔", "＿＿"), ok_text=()):
    hard, soft = [], []
    heads = header_rows if isinstance(header_rows, dict) else {}
    default_head = 1 if isinstance(header_rows, dict) else header_rows
    for k, a in blank.items():
        b = filled.get(k)
        if b is None:
            # グループごと消えたら、 グループの行だけを出す (中の図形は名前が別 = 消してよいかも外の名前で決まる)
            if a["group"] and not any(n == k[0] and name == a["group"] for n, name, _ in filled):
                continue
            if not any(k[1].startswith(p) for p in may_vanish):
                hard.append(f"図形が消えた: {label(k)}")
            continue
        if a["pos"] != b["pos"] and k[1] not in may_move:
            # 表の高さは行を足すと変わる = 左上と幅だけを見る
            if a["rows"] is None or not b["pos"] or a["pos"][:3] != b["pos"][:3]:
                hard.append(f"図形が動いた: {label(k)} {a['pos']} → {b['pos']}")
        old, new = a["text"], b["text"]
        if a["rows"] is not None and b["rows"] is not None:
            h = heads.get(k[1], default_head)
            if a["rows"][:h] != b["rows"][:h]:
                hard.append(f"表の見出しが変わった: {label(k)}")
            old, new = ("\n".join(c for r in v["rows"][h:] for c in r) for v in (a, b))
        if old != new:
            if fields is None:
                soft.append(f"字が変わった: {label(k)}")
            elif k[1] not in fields:
                hard.append(f"記入欄でない字が変わった: {label(k)}")
        if old != new or (fields is not None and k[1] in fields):
            now = set(lines(new))
            for t in lines(old):
                if len(t) >= 4 and t in now and t not in ok_text:
                    hard.append(f"様式の例・ガイドの字が残っている: {label(k)}「{t[:40]}」")
    hard += [f"図形が増えた: {label(k)}" for k in filled if k not in blank]
    for k, b in filled.items():
        body = b["text"] + "\n".join(c for r in (b["rows"] or []) for c in r)
        base = blank.get(k)
        was = "" if base is None else base["text"] + "\n".join(c for r in (base["rows"] or []) for c in r)
        for m in marks:
            if m and m in body and body != was:
                hard.append(f"決まっていない印「{m}」 が残っている: {label(k)}")
    return hard, soft


def selftest():
    from pptx import Presentation
    from pptx.util import Pt

    def make(edit=None, extra_row=False):
        p = Presentation()
        s = p.slides.add_slide(p.slide_layouts[6])
        for name, text, top in (("LABEL", "課題名", 10), ("F_TITLE", "（例）架空の課題", 40), ("F_BODY", "ここに目的を記入\n項目:", 80), ("CHK_1", "✓", 120)):
            b = s.shapes.add_textbox(Pt(10), Pt(top), Pt(200), Pt(20))
            b.name, b.text_frame.text = name, text
        g = s.shapes.add_group_shape()
        g.name = "CHK_G"
        g.shapes.add_textbox(Pt(300), Pt(10), Pt(9), Pt(9)).name = "Oval 1"
        t = s.shapes.add_table(3 if extra_row else 2, 2, Pt(10), Pt(160), Pt(200), Pt(40))
        t.name = "T_1"
        for i, v in enumerate(("種類", "名称")):
            t.table.cell(0, i).text = v
        t.table.cell(1, 0).text = "（例）データ"
        if edit:
            edit({x.name: x for x in s.shapes}, s)
        f = io.BytesIO()
        p.save(f)
        f.seek(0)
        return read(f)

    def good(x, s):
        x["F_TITLE"].text_frame.text = "本当の課題"
        x["F_BODY"].text_frame.text = "目的の文\n項目:"
        x["T_1"].table.cell(1, 0).text = "プログラム"

    def then(f):
        def g(x, s):
            good(x, s)
            f(x, s)
        return g

    F = {"F_TITLE", "F_BODY", "T_1"}
    kw = dict(fields=F, may_vanish=("CHK_",), ok_text=("項目:",))
    blank = make()
    cases = [
        ("正しい記入は通る", make(good), kw, None),
        ("表の行を足しても通る", make(good, extra_row=True), kw, None),
        ("使わない ✓ を消しても通る", make(then(lambda x, s: x["CHK_1"]._element.getparent().remove(x["CHK_1"]._element))), kw, None),
        ("使わない ✓ のグループを消しても通る", make(then(lambda x, s: x["CHK_G"]._element.getparent().remove(x["CHK_G"]._element))), kw, None),
        ("名指しした欄は動かしても通る", make(then(lambda x, s: setattr(x["F_BODY"], "left", Pt(50)))), dict(kw, may_move=("F_BODY",)), None),
        ("グループの消失", make(then(lambda x, s: x["CHK_G"]._element.getparent().remove(x["CHK_G"]._element))), dict(kw, may_vanish=()), "図形が消えた: 1 枚目 CHK_G"),
        ("見出しの上書き", make(then(lambda x, s: setattr(x["LABEL"].text_frame, "text", "違う字"))), kw, "記入欄でない字"),
        ("図形の消失", make(then(lambda x, s: x["LABEL"]._element.getparent().remove(x["LABEL"]._element))), kw, "図形が消えた"),
        ("図形の増加", make(then(lambda x, s: s.shapes.add_textbox(0, 0, Pt(9), Pt(9)))), kw, "図形が増えた"),
        ("図形の移動", make(then(lambda x, s: setattr(x["F_BODY"], "left", Pt(50)))), kw, "図形が動いた"),
        ("表の見出し", make(then(lambda x, s: setattr(x["T_1"].table.cell(0, 1), "text", "名前"))), kw, "表の見出し"),
        ("例の字の消し残し", make(then(lambda x, s: setattr(x["F_TITLE"].text_frame, "text", "（例）架空の課題"))), kw, "例・ガイド"),
        ("印の残り", make(then(lambda x, s: setattr(x["F_TITLE"].text_frame, "text", "合計〔　〕円"))), kw, "決まっていない印"),
    ]
    bad = 0
    for name, filled, k, want in cases:
        hard, _ = compare(filled, blank, **k)
        ok = (not hard) if want is None else any(want in h for h in hard)
        bad += not ok
        print(("✅" if ok else "❌"), name, "" if ok else hard)
    hard, soft = compare(make(good), blank, ok_text=("項目:",))
    ok = not hard and len(soft) == 3
    bad += not ok
    print(("✅" if ok else "❌"), "--fields なしでは変わった図形を並べるだけ", "" if ok else (hard, soft))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("filled", nargs="?")
    ap.add_argument("blank", nargs="?")
    ap.add_argument("--fields")
    ap.add_argument("--may-vanish", default="")
    ap.add_argument("--may-move", default="")
    ap.add_argument("--header-rows", default="1")
    ap.add_argument("--marks", default="★,〔,＿＿")
    ap.add_argument("--ok-text", nargs="*", default=[])
    ap.add_argument("--list", metavar="PPTX")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.list:
        for k, v in read(a.list).items():
            t = v["text"] or " | ".join(v["rows"][0] if v["rows"] else [])
            print(f"{label(k)}  {v['pos']}  {t[:60]!r}")
        return 0
    if not (a.filled and a.blank):
        ap.error("<記入.pptx> <様式.pptx> を渡す")
    split = lambda s: [x for x in s.split(",") if x]
    heads = {n: int(v) for n, v in (x.split("=") for x in split(a.header_rows))} if "=" in a.header_rows else int(a.header_rows)
    hard, soft = compare(read(a.filled), read(a.blank), set(split(a.fields)) if a.fields is not None else None,
                         split(a.may_vanish), split(a.may_move), heads, split(a.marks), a.ok_text)
    for x in hard:
        print("❌", x)
    for x in soft:
        print("⚠", x)
    print(f"❌ {len(hard)} 件 / ⚠ {len(soft)} 件" if hard or soft else "✅ 様式の図形・見出しは変わらず、 例の字も印も残っていない")
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
