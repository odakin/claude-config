#!/usr/bin/env python3
"""xlsx-zip-set-cells.py — xlsx / xlsm の値セルだけを (要れば字の大きさ・折り返し・checkbox の印も) zip 直編集で書き換える (Excel も openpyxl も使わない。 他の zip member は byte 同一、 VBA・drawings・form control は無傷。 office-automation.md#xlsx-cell-value-zip-surgery の実装)

なぜ: openpyxl の save は drawings / form control / 一部の書式を落とし (#openpyxl-destroys-drawings)、
Excel の AppleScript は遅いマシンで cold-start 90-120 秒・マクロ付き様式で crash する (#xlsm-macro-export-trap)。
値を入れるだけなら worksheet XML の <c> 要素を差し替えるのが一番壊れない。

使い方:
  xlsx-zip-set-cells.py BOOK --sheet NAME --set C12=文字列 [--set D12=#45672] (--out OUT | --in-place)
  xlsx-zip-set-cells.py BOOK --spec cells.json (--out OUT | --in-place)
      cells.json = {"sheet": "NAME", "cells": {"C12": "文字列", "D12": 45672, "E12": null},
                    "styles": {"C12": {"size": 10, "wrap": true}}, "checks": ["Check Box 9"]}
  見た目と箱 (書く cell と一緒に):  --font-size C12=10  --wrap C12  --check 'Check Box 9'
  xlsx-zip-set-cells.py --selftest

値の書き方 (--set):  文字列 → inline string (t="inlineStr"、 sharedStrings を触らない)
                     #<数> → 数値 <v> (日付書式済みの cell には date serial を入れる)
                     ##... → 先頭の # を 1 つ落とした文字列 / 空 (C12=) → 値を消す (style は残す)
挙動:
  - 既存 cell の s= (style) は保持、 t= は付け直す。 cell が無ければ同じ行に列順を保って挿入し、 style は
    同じ列の最寄りの行の cell から借りる。 行が無ければ行順を保って挿入。 <dimension> と行の spans を広げる
  - 数式 cell (<f>) は既定で拒否 (--allow-formula で上書き。 共有数式の親は常に拒否)。 数式を消したら
    calcChain.xml を外す (Excel が開くとき作り直す = 残すと stale で「修復」 になる)
  - 書いた後に読み戻して全 cell の値を照合 + 他 member の CRC 一致 + check-xlsx-integrity.py を回す。
    どれか落ちたら出力を消して exit 1
  - 既定は --out 必須 (上書きは --in-place を明示)。 git 管理下なら元に戻せるので --in-place でよい
  - --font-size / --wrap: その cell だけの書式を足す (元の書式を写し、 字の大きさか折り返しだけを変えた書式を styles.xml の
    末尾に足して指す = 同じ書式を使う他の cell は変わらない)。 値に改行を入れても、 折り返しの無い cell では 1 行に描かれる
  - --check: form control の checkbox を、 名前 (Excel の「名前ボックス」 に出る名) で印ありにする (ctrlProps の checked だけを変える)。
    紙では印が薄い = PDF にした後に check-form-static-text.py --mark-checked (office-automation.md#excel-form-control-render)
  - --recalc-on-load: 書いた cell を参照する数式の計算結果 (<v>) は Excel が再計算するまで古いまま = 送り先の
    Excel が開いたときに全数式を再計算させる印 (workbook.xml の <calcPr fullCalcOnLoad="1"/>) を付ける
    (calcPr が無ければ schema の順の位置に足す。 先方が保存すると Excel が外す。 #xlsx-zip-stale-formula-cache)
exit: 0 = 書いた / 1 = 検査落ち・拒否 / 2 = 引数・file の誤り
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from html import unescape
from pathlib import Path

HERE = Path(__file__).resolve().parent
INTEGRITY = HERE / "check-xlsx-integrity.py"
ROW_RE = re.compile(r"<row\b[^>]*?/>|<row\b[^>]*?>.*?</row>", re.S)
CELL_RE = re.compile(r"<c\b[^>]*?/>|<c\b[^>]*?>.*?</c>", re.S)
REF_RE = re.compile(r"^([A-Z]{1,3})([1-9][0-9]*)$")


class Refused(Exception):
    pass


def col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def col_letters(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _xml_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def sheet_part(z: zipfile.ZipFile, name: str):
    """sheet 名 → (worksheet part path, sheetId)。 workbook.xml と workbook.xml.rels から引く。"""
    wb = z.read("xl/workbook.xml").decode("utf-8")
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    names = []
    for m in re.finditer(r"<sheet\b[^>]*/?>", wb):
        tag = m.group(0)
        nm = unescape(re.search(r'\bname="([^"]*)"', tag).group(1))
        names.append(nm)
        if nm != name:
            continue
        rid = re.search(r'\br:id="([^"]+)"', tag) or re.search(r'\b\w+:id="([^"]+)"', tag)
        sid = re.search(r'\bsheetId="(\d+)"', tag).group(1)
        rel = re.search(r'<Relationship\b[^>]*\bId="%s"[^>]*/?>' % re.escape(rid.group(1)), rels).group(0)
        target = re.search(r'\bTarget="([^"]+)"', rel).group(1)
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target
        return os.path.normpath(path).replace(os.sep, "/"), sid
    raise SystemExit(f"xlsx-zip-set-cells: sheet「{name}」 が無い (在るのは {names})")


def _attr(tag, key):
    m = re.search(r'\b%s="([^"]*)"' % key, tag)
    return m.group(1) if m else None


def _new_cell(ref: str, style, value) -> str:
    s = f' s="{style}"' if style is not None else ""
    if value is None:
        return f'<c r="{ref}"{s}/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        v = str(int(value)) if float(value).is_integer() else repr(float(value))
        return f'<c r="{ref}"{s}><v>{v}</v></c>'
    text = str(value)
    sp = ' xml:space="preserve"' if text != text.strip() or "\n" in text else ""
    return f'<c r="{ref}"{s} t="inlineStr"><is><t{sp}>{_xml_text(text)}</t></is></c>'


def _style_from_column(sheet_xml: str, col: str, row: int):
    best = None
    for m in re.finditer(r'<c\b[^>]*\br="%s(\d+)"[^>]*>' % col, sheet_xml):
        st = _attr(m.group(0), "s")
        if st is None:
            continue
        d = abs(int(m.group(1)) - row)
        if best is None or d < best[0]:
            best = (d, st)
    return best[1] if best else None


def set_cell(xml: str, ref: str, value, allow_formula=False):
    """1 cell を差し替えた xml と、 消した数式があれば True を返す。"""
    col, row = REF_RE.match(ref).groups()
    row, ci = int(row), col_index(col)
    sd = re.search(r"<sheetData\s*/>|<sheetData>(.*?)</sheetData>", xml, re.S)
    if sd.group(0).endswith("/>"):
        xml = xml[:sd.start()] + "<sheetData></sheetData>" + xml[sd.end():]
        sd = re.search(r"<sheetData>(.*?)</sheetData>", xml, re.S)
    base = sd.start(1)
    body = sd.group(1)
    rows = [(int(_attr(m.group(0)[:m.group(0).index(">") + 1], "r")), m) for m in ROW_RE.finditer(body)]
    hit = [m for r, m in rows if r == row]
    style = _style_from_column(xml, col, row)
    if not hit:  # 行が無い → 行順に挿入
        after = [m for r, m in rows if r > row]
        pos = base + (after[0].start() if after else len(body))
        new_row = f'<row r="{row}">{_new_cell(ref, style, value)}</row>'
        return xml[:pos] + new_row + xml[pos:], False
    m = hit[0]
    rtext = m.group(0)
    open_end = rtext.index(">") + 1
    rowtag = rtext[:open_end]
    if rowtag.endswith("/>"):
        rowtag, inner, close = rowtag[:-2] + ">", "", "</row>"
    else:
        inner, close = rtext[open_end:-len("</row>")], "</row>"
    spans = _attr(rowtag, "spans")
    if spans and ":" in spans:
        a, b = (int(x) for x in spans.split(":"))
        if not a <= ci <= b:
            rowtag = rowtag.replace(f'spans="{spans}"', f'spans="{min(a, ci)}:{max(b, ci)}"')
    cells = list(CELL_RE.finditer(inner))
    dropped_formula = False
    for c in cells:
        ctag = c.group(0)
        if _attr(ctag[:ctag.index(">") + 1], "r") != ref:
            continue
        if "<f" in ctag:
            f = re.search(r"<f\b[^>]*>", ctag)
            if f and _attr(f.group(0), "ref") and _attr(f.group(0), "t") == "shared":
                raise Refused(f"{ref}: 共有数式の親 cell (上書きすると子の数式が壊れる)")
            if not allow_formula:
                raise Refused(f"{ref}: 数式 cell (上書きするなら --allow-formula)")
            dropped_formula = True
        st = _attr(ctag[:ctag.index(">") + 1], "s")
        inner = inner[:c.start()] + _new_cell(ref, st, value) + inner[c.end():]
        break
    else:  # cell が無い → 列順に挿入
        later = [c for c in cells if col_index(REF_RE.match(_attr(c.group(0), "r")).group(1)) > ci]
        pos = later[0].start() if later else len(inner)
        inner = inner[:pos] + _new_cell(ref, style, value) + inner[pos:]
    new_row = rowtag + inner + close
    s0 = base + m.start()
    return xml[:s0] + new_row + xml[base + m.end():], dropped_formula


def _widen_dimension(xml: str, refs) -> str:
    m = re.search(r'<dimension ref="([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?"\s*/>', xml)
    if not m:
        return xml
    c0, r0 = col_index(m.group(1)), int(m.group(2))
    c1, r1 = (col_index(m.group(3)), int(m.group(4))) if m.group(3) else (c0, r0)
    for ref in refs:
        c, r = REF_RE.match(ref).groups()
        c, r = col_index(c), int(r)
        c0, r0, c1, r1 = min(c0, c), min(r0, r), max(c1, c), max(r1, r)
    return xml[:m.start()] + f'<dimension ref="{col_letters(c0)}{r0}:{col_letters(c1)}{r1}"/>' + xml[m.end():]


def read_cell(xml: str, ref: str):
    for c in CELL_RE.finditer(xml):
        t = c.group(0)
        if _attr(t[:t.index(">") + 1], "r") != ref:
            continue
        if 't="inlineStr"' in t:
            return unescape("".join(re.findall(r"<t\b[^>]*>(.*?)</t>", t, re.S)))
        v = re.search(r"<v>(.*?)</v>", t)
        return float(v.group(1)) if v else None
    return None


def restyle(styles_xml: str, sheet_xml: str, styles: dict):
    """styles = {REF: {"size": 数, "wrap": bool}} を当てた (styles.xml, sheet xml)。 元の xf・font は残し、 変えた写しを末尾に足す。"""
    fonts = re.search(r"<fonts\b[^>]*>(.*?)</fonts>", styles_xml, re.S)
    xfs = re.search(r"<cellXfs\b[^>]*>(.*?)</cellXfs>", styles_xml, re.S)
    if not fonts or not xfs:
        raise Refused("styles.xml に fonts か cellXfs が無い")
    fl = re.findall(r"<font\b[^>]*/>|<font\b[^>]*>.*?</font>", fonts.group(1), re.S)
    xl = re.findall(r"<xf\b[^>]*/>|<xf\b[^>]*[^/]>.*?</xf>", xfs.group(1), re.S)
    made = {}
    for ref, want in styles.items():
        bad = set(want) - {"size", "wrap"}
        if bad:
            raise Refused(f"{ref}: styles に書けるのは size と wrap だけ ({sorted(bad)})")
        m = re.search(r'<c\b[^>]*\br="%s"[^>]*>' % ref, sheet_xml)
        if not m:
            raise Refused(f"{ref}: cell が無い (書式を変えるなら、 値も一緒に書く)")
        s = int(_attr(m.group(0), "s") or 0)
        key = (s, want.get("size"), bool(want.get("wrap")))
        if key not in made:
            xf = xl[s]
            if want.get("size") is not None:
                f = fl[int(_attr(xf, "fontId") or 0)]
                sz = '<sz val="%g"/>' % float(want["size"])
                if re.search(r"<sz\b[^>]*/>", f):
                    f = re.sub(r"<sz\b[^>]*/>", sz, f, count=1)
                else:
                    raise Refused(f"{ref}: 字の大きさの無い font (sz) = 変え方を決められない")
                fl.append(f)
                xf = re.sub(r'\bfontId="\d+"', f'fontId="{len(fl) - 1}"', xf, count=1)
                if _attr(xf, "applyFont") is None:
                    xf = re.sub(r"^<xf\b", '<xf applyFont="1"', xf, count=1)
            if want.get("wrap"):
                if "<alignment" in xf:
                    xf = re.sub(r'(<alignment\b[^>]*?) wrapText="[^"]*"', r"\1", xf, count=1)
                    xf = re.sub(r"<alignment\b", '<alignment wrapText="1"', xf, count=1)
                elif xf.endswith("/>"):
                    xf = xf[:-2] + '><alignment wrapText="1"/></xf>'
                else:
                    xf = re.sub(r"^(<xf\b[^>]*>)", r'\1<alignment wrapText="1"/>', xf, count=1)
                if _attr(xf[:xf.index(">") + 1], "applyAlignment") is None:
                    xf = re.sub(r"^<xf\b", '<xf applyAlignment="1"', xf, count=1)
            xl.append(xf)
            made[key] = len(xl) - 1
        tag = m.group(0)
        new = re.sub(r'\bs="\d+"', f's="{made[key]}"', tag, count=1) if _attr(tag, "s") is not None else tag.replace("<c ", f'<c s="{made[key]}" ', 1)
        sheet_xml = sheet_xml[:m.start()] + new + sheet_xml[m.end():]

    def put(src, m, items, name):
        head = re.sub(r'\bcount="\d+"', f'count="{len(items)}"', src[m.start():m.start(1)], count=1)
        return src[:m.start()] + head + "".join(items) + f"</{name}>" + src[m.end():]
    first, second = ((fonts, fl, "fonts"), (xfs, xl, "cellXfs"))   # 後ろから差し替える (位置がずれない)
    for m, items, name in sorted((first, second), key=lambda x: -x[0].start()):
        styles_xml = put(styles_xml, m, items, name)
    return styles_xml, sheet_xml


def tick_controls(sheet_xml: str, rels_xml: str, names, sheet_dir: str, read) -> dict:
    """checkbox の名前 → 印を入れた ctrlProp の {path: xml}。 read(path) = その member の文字列。"""
    have = {}
    for m in re.finditer(r"<control\b[^>]*>", sheet_xml):
        have[unescape(_attr(m.group(0), "name") or "")] = re.search(r'\br:id="([^"]+)"', m.group(0)).group(1)
    out = {}
    for nm in names:
        if nm not in have:
            raise Refused(f"checkbox「{nm}」 が無い (在るのは {sorted(have)})")
        rel = re.search(r'<Relationship\b[^>]*\bId="%s"[^>]*/?>' % re.escape(have[nm]), rels_xml).group(0)
        path = os.path.normpath(os.path.join(sheet_dir, _attr(rel, "Target"))).replace(os.sep, "/")
        x = out.get(path) or read(path)
        if 'objectType="CheckBox"' not in x:
            raise Refused(f"「{nm}」 は checkbox でない ({path})")
        out[path] = re.sub(r'\s+checked="[^"]*"', "", x, count=1).replace('objectType="CheckBox"', 'objectType="CheckBox" checked="Checked"', 1)
    return out


# CT_Workbook で calcPr より後に来る要素 (= 挿入位置はこのどれかの直前、 無ければ </workbook> の直前)
_AFTER_CALCPR = ("oleSize", "customWorkbookViews", "pivotCaches", "smartTagPr", "smartTagTypes",
                 "webPublishing", "fileRecoveryPr", "webPublishObjects", "extLst")


def recalc_on_load(wb_xml: str) -> str:
    """workbook.xml に「開いたら全数式を再計算」 の印 (<calcPr fullCalcOnLoad="1"/>) を付ける。
    書き換えた cell を参照する数式の <v> (計算結果の cache) は Excel が開いて再計算するまで古いまま残る
    (office-automation.md#xlsx-zip-stale-formula-cache)。 先方の Excel が保存するとこの印は外れる。"""
    if re.search(r"<\w+:workbook\b", wb_xml):
        raise Refused("workbook.xml の要素に接頭辞が付いている = calcPr の位置を決められない (--recalc-on-load を外す)")
    m = re.search(r"<calcPr\b[^>]*?/?>", wb_xml)
    if m:
        tag = m.group(0)
        if re.search(r'\bfullCalcOnLoad="(1|true)"', tag):
            return wb_xml
        tag2 = re.sub(r'\s+fullCalcOnLoad="[^"]*"', "", tag)
        tag2 = re.sub(r"(\s*/?>)$", r' fullCalcOnLoad="1"\1', tag2, count=1)
        return wb_xml[:m.start()] + tag2 + wb_xml[m.end():]
    m = re.search(r"<(?:%s)\b" % "|".join(_AFTER_CALCPR), wb_xml) or re.search(r"</workbook>", wb_xml)
    if not m:
        raise Refused("workbook.xml に </workbook> が無い")
    return wb_xml[:m.start()] + '<calcPr fullCalcOnLoad="1"/>' + wb_xml[m.start():]


def set_cells(book, sheet: str, cells: dict, out, allow_formula=False, integrity=True, recalc=False, styles=None, checks=None) -> list:
    book, out = str(book), str(out)
    with zipfile.ZipFile(book) as zin:
        part, _sid = sheet_part(zin, sheet)
        xml = zin.read(part).decode("utf-8")
        dropped = False
        for ref, val in cells.items():
            if not REF_RE.match(ref):
                raise SystemExit(f"xlsx-zip-set-cells: cell 参照が不正: {ref!r}")
            xml, d = set_cell(xml, ref, val, allow_formula)
            dropped |= d
        xml = _widen_dimension(xml, cells)
        drop = set()
        extra = {}
        if styles:
            st, xml = restyle(zin.read("xl/styles.xml").decode("utf-8"), xml, styles)
            extra["xl/styles.xml"] = st.encode("utf-8")
        if checks:
            rels_path = os.path.join(os.path.dirname(part), "_rels", os.path.basename(part) + ".rels").replace(os.sep, "/")
            ticked = tick_controls(xml, zin.read(rels_path).decode("utf-8") if rels_path in zin.namelist() else "", checks,
                                   os.path.dirname(part), lambda q: zin.read(q).decode("utf-8"))
            extra.update({q: x.encode("utf-8") for q, x in ticked.items()})
        if dropped and "xl/calcChain.xml" in zin.namelist():
            drop.add("xl/calcChain.xml")
            rels = zin.read("xl/_rels/workbook.xml.rels").decode("utf-8")
            extra["xl/_rels/workbook.xml.rels"] = re.sub(r"<Relationship\b[^>]*calcChain[^>]*/>", "", rels).encode("utf-8")
            ct = zin.read("[Content_Types].xml").decode("utf-8")
            extra["[Content_Types].xml"] = re.sub(r'<Override\b[^>]*PartName="/xl/calcChain.xml"[^>]*/>', "", ct).encode("utf-8")
        if recalc:
            wb_xml = zin.read("xl/workbook.xml").decode("utf-8")
            wb_new = recalc_on_load(wb_xml)
            if wb_new != wb_xml:
                extra["xl/workbook.xml"] = wb_new.encode("utf-8")
        fd, tmp = tempfile.mkstemp(suffix=Path(out).suffix, dir=str(Path(out).resolve().parent))
        os.close(fd)
        with zipfile.ZipFile(tmp, "w") as zout:
            for info in zin.infolist():
                if info.filename in drop:
                    continue
                if info.filename == part:
                    data = xml.encode("utf-8")
                else:
                    data = extra.get(info.filename, zin.read(info.filename))
                zout.writestr(info, data, compress_type=info.compress_type)
        # 検査: 値の読み戻し + 他 member の CRC 一致 + integrity gate
        problems = []
        with zipfile.ZipFile(tmp) as zchk:
            got = zchk.read(part).decode("utf-8")
            for ref, val in cells.items():
                want = None if val is None else (float(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else str(val))
                if read_cell(got, ref) != want:
                    problems.append(f"{ref}: 読み戻し {read_cell(got, ref)!r} ≠ {want!r}")
            if recalc and not re.search(r'<calcPr\b[^>]*\bfullCalcOnLoad="(1|true)"', zchk.read("xl/workbook.xml").decode("utf-8")):
                problems.append("xl/workbook.xml: fullCalcOnLoad の印が読み戻せない")
            before = {i.filename: i.CRC for i in zin.infolist() if i.filename not in drop | set(extra) | {part}}
            after = {i.filename: i.CRC for i in zchk.infolist()}
            for name, crc in before.items():
                if after.get(name) != crc:
                    problems.append(f"{name}: 触っていない member が変わった")
    if integrity and INTEGRITY.exists() and not problems:
        r = subprocess.run([sys.executable, str(INTEGRITY), tmp], capture_output=True, text=True)
        if r.returncode != 0:
            problems.append("check-xlsx-integrity: " + (r.stdout + r.stderr).strip()[-600:])
    if problems:
        os.remove(tmp)
        raise Refused("; ".join(problems))
    os.replace(tmp, out)
    notes = [f"{ref} = {val!r}" for ref, val in cells.items()]
    notes += [f"{ref}: 書式を足した {want}" for ref, want in (styles or {}).items()]
    notes += [f"checkbox「{nm}」 に印" for nm in (checks or [])]
    if drop:
        notes.append("数式を消したので calcChain.xml を外した (Excel が作り直す)")
    if recalc:
        notes.append("開いたら全数式を再計算する印 (calcPr fullCalcOnLoad=1) を付けた (先方の Excel が保存すると外れる)")
    return notes


def _parse_set(items):
    cells = {}
    for it in items:
        if "=" not in it:
            raise SystemExit(f"--set は REF=値: {it!r}")
        ref, val = it.split("=", 1)
        if val == "":
            cells[ref] = None
        elif val.startswith("##"):
            cells[ref] = val[1:]
        elif val.startswith("#"):
            cells[ref] = float(val[1:]) if "." in val else int(val[1:])
        else:
            cells[ref] = val
    return cells


def _selftest():
    import openpyxl
    d = tempfile.mkdtemp()
    src = os.path.join(d, "in.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表 & 一覧"
    ws["A1"] = "見出し"
    ws["C3"] = 45672
    ws["C3"].number_format = "0"
    ws["C4"] = 1
    ws["C4"].number_format = "0.00"
    ws["B5"] = "=1+1"
    ws["A7"] = "行7"
    ws["F7"] = "右"
    wb.save(src)
    out = os.path.join(d, "out.xlsx")
    n_ok = 0
    set_cells(src, "表 & 一覧", {"C3": "2025/01/15", "D7": "新", "A10": "新しい行", "E3": 12.5, "A1": " 前後に空白 "}, out)
    wb2 = openpyxl.load_workbook(out)
    ws2 = wb2["表 & 一覧"]
    assert ws2["C3"].value == "2025/01/15" and ws2["C3"].number_format == "0", (ws2["C3"].value, ws2["C3"].number_format)
    assert ws2["D7"].value == "新" and ws2["A10"].value == "新しい行" and ws2["E3"].value == 12.5
    assert ws2["A1"].value == " 前後に空白 " and ws2["F7"].value == "右" and ws2["A7"].value == "行7"
    n_ok += 1
    with zipfile.ZipFile(out) as z:
        x = z.read(sheet_part(z, "表 & 一覧")[0]).decode()
    row7 = re.search(r'<row r="7".*?</row>', x, re.S).group(0)
    assert row7.index('r="A7"') < row7.index('r="D7"') < row7.index('r="F7"'), row7  # 列順に挿入
    assert x.index('<row r="7"') < x.index('<row r="10"'), "行順に挿入"
    assert re.search(r'<dimension ref="A1:F10"/>', x), re.search(r"<dimension[^>]*>", x).group(0)
    n_ok += 1
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        part = sheet_part(a, "表 & 一覧")[0]
        for i in a.infolist():
            if i.filename != part:
                assert a.read(i.filename) == b.read(i.filename), i.filename  # 他 member は byte 同一
    n_ok += 1
    try:
        set_cells(src, "表 & 一覧", {"B5": "x"}, os.path.join(d, "f.xlsx"))
        raise AssertionError("数式 cell を黙って上書きした")
    except Refused:
        n_ok += 1
    set_cells(src, "表 & 一覧", {"B5": "x", "C4": None}, os.path.join(d, "f.xlsx"), allow_formula=True)
    ws3 = openpyxl.load_workbook(os.path.join(d, "f.xlsx"))["表 & 一覧"]
    assert ws3["B5"].value == "x" and ws3["C4"].value is None and ws3["C4"].number_format == "0.00"
    n_ok += 1
    assert _parse_set(["A1=#3", "A2=#2.5", "A3=##x", "A4=", "A5=文"]) == {"A1": 3, "A2": 2.5, "A3": "#x", "A4": None, "A5": "文"}
    n_ok += 1
    # --recalc-on-load: calcPr に印が無い book (openpyxl は印付きで書くので外して作る) と calcPr の無い book
    for label, mutate in (("calcPr に印なし", lambda w: re.sub(r'\s*fullCalcOnLoad="[^"]*"', "", w)),
                          ("calcPr なし", lambda w: re.sub(r"<calcPr\b[^>]*/>", "", w))):
        src2 = os.path.join(d, "nocalc.xlsx")
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(src2, "w") as b:
            for i in a.infolist():
                data = a.read(i.filename)
                if i.filename == "xl/workbook.xml":
                    data = mutate(data.decode("utf-8")).encode("utf-8")
                b.writestr(i, data, compress_type=i.compress_type)
        out2 = os.path.join(d, "recalc.xlsx")
        set_cells(src2, "表 & 一覧", {"D7": "新"}, out2, recalc=True)
        with zipfile.ZipFile(out2) as z:
            w = z.read("xl/workbook.xml").decode("utf-8")
        assert len(re.findall(r'<calcPr\b[^>]*fullCalcOnLoad="1"', w)) == 1, (label, w)
        assert w.index("<sheets") < w.index("<calcPr"), (label, "calcPr は sheets より後")
        assert openpyxl.load_workbook(out2)["表 & 一覧"]["D7"].value == "新"
        n_ok += 1
    w0 = "<workbook><sheets/><calcPr calcId=\"191029\"/><extLst/></workbook>"
    assert recalc_on_load(w0) == '<workbook><sheets/><calcPr calcId="191029" fullCalcOnLoad="1"/><extLst/></workbook>'
    assert recalc_on_load("<workbook><sheets/><extLst/></workbook>") == '<workbook><sheets/><calcPr fullCalcOnLoad="1"/><extLst/></workbook>'
    assert recalc_on_load(recalc_on_load(w0)) == recalc_on_load(w0)  # 2 回目は変えない
    n_ok += 1
    # 書式: 指した cell だけが変わり、 同じ書式の隣は変わらない / 書式の付いていない cell / 値に改行
    src3 = os.path.join(d, "style.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "S"
    for ref in ("A1", "B1"):
        ws[ref] = "x"
        ws[ref].font = openpyxl.styles.Font(name="Arial", size=16, bold=True)
        ws[ref].alignment = openpyxl.styles.Alignment(horizontal="center")
    ws["C1"] = "素"
    wb.save(src3)
    out3 = os.path.join(d, "style-out.xlsx")
    set_cells(src3, "S", {"A1": "1 行目\n2 行目", "C1": "y"}, out3, styles={"A1": {"size": 9.5, "wrap": True}, "C1": {"wrap": True}})
    ws4 = openpyxl.load_workbook(out3)["S"]
    assert (ws4["A1"].font.sz, ws4["A1"].font.b, ws4["A1"].font.name, ws4["A1"].alignment.wrap_text, ws4["A1"].alignment.horizontal) == (9.5, True, "Arial", True, "center")
    assert (ws4["B1"].font.sz, bool(ws4["B1"].alignment.wrap_text)) == (16, False) and ws4["C1"].alignment.wrap_text is True
    assert ws4["A1"].value == "1 行目\n2 行目"
    n_ok += 1
    try:
        set_cells(src3, "S", {"A1": "x"}, out3, styles={"A1": {"color": "red"}})
        raise AssertionError("書けない書式の名を黙って通した")
    except Refused:
        n_ok += 1
    # checkbox: 名前で引いた 1 つだけに印、 もう付いているものは重ねない、 無い名前は止まる
    sx = '<worksheet><control shapeId="1" r:id="rId4" name="Check Box 9"/><control shapeId="2" r:id="rId5" name="Check Box 10"/></worksheet>'
    rx = '<Relationships><Relationship Id="rId4" Type="t" Target="../ctrlProps/ctrlProp1.xml"/><Relationship Id="rId5" Type="t" Target="../ctrlProps/ctrlProp2.xml"/></Relationships>'
    box = {"xl/ctrlProps/ctrlProp1.xml": '<formControlPr objectType="CheckBox" lockText="1"/>',
           "xl/ctrlProps/ctrlProp2.xml": '<formControlPr objectType="CheckBox" checked="Checked" lockText="1"/>'}
    got = tick_controls(sx, rx, ["Check Box 9", "Check Box 10"], "xl/worksheets", box.__getitem__)
    assert {k: v.count('checked="Checked"') for k, v in got.items()} == {k: 1 for k in box}, got
    assert list(tick_controls(sx, rx, ["Check Box 9"], "xl/worksheets", box.__getitem__)) == ["xl/ctrlProps/ctrlProp1.xml"]
    try:
        tick_controls(sx, rx, ["Check Box 99"], "xl/worksheets", box.__getitem__)
        raise AssertionError("無い checkbox を黙って通した")
    except Refused:
        n_ok += 1
    print(f"xlsx-zip-set-cells selftest: {n_ok}/12 PASS")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("book", nargs="?")
    ap.add_argument("--sheet")
    ap.add_argument("--set", action="append", default=[], metavar="REF=値")
    ap.add_argument("--spec", help='JSON {"sheet": ..., "cells": {...}, "styles": {...}, "checks": [...]}')
    ap.add_argument("--font-size", action="append", default=[], metavar="REF=大きさ", help="その cell だけの字の大きさ (pt)")
    ap.add_argument("--wrap", action="append", default=[], metavar="REF", help="その cell だけ折り返す")
    ap.add_argument("--check", action="append", default=[], metavar="名前", help="form control の checkbox に印 (例 'Check Box 9')")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--out")
    g.add_argument("--in-place", action="store_true")
    ap.add_argument("--allow-formula", action="store_true")
    ap.add_argument("--recalc-on-load", action="store_true",
                    help="開いたら全数式を再計算する印 (workbook.xml の calcPr に fullCalcOnLoad=1) を付ける = 書いた cell を参照する数式の古い計算結果を送り先で残さない")
    ap.add_argument("--no-integrity", action="store_true", help="check-xlsx-integrity.py を回さない (selftest 等)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        _selftest()
        return 0
    if not a.book or not os.path.exists(a.book):
        ap.error("BOOK が無い")
    if not (a.out or a.in_place):
        ap.error("--out か --in-place を指定 (上書きは明示)")
    sheet, cells, styles, checks = a.sheet, _parse_set(a.set), {}, list(a.check)
    for it in a.font_size:
        ref, _, sz = it.partition("=")
        styles.setdefault(ref, {})["size"] = float(sz)
    for ref in a.wrap:
        styles.setdefault(ref, {})["wrap"] = True
    if a.spec:
        spec = json.load(open(a.spec, encoding="utf-8"))
        sheet = spec.get("sheet", sheet)
        cells.update(spec["cells"])
        for ref, want in spec.get("styles", {}).items():
            styles.setdefault(ref, {}).update(want)
        checks += spec.get("checks", [])
    if not sheet or not cells:
        ap.error("--sheet と書く cell (--set / --spec) が要る")
    try:
        notes = set_cells(a.book, sheet, cells, a.out or a.book, a.allow_formula, not a.no_integrity, a.recalc_on_load, styles, checks)
    except Refused as e:
        print(f"xlsx-zip-set-cells: ✗ {e}", file=sys.stderr)
        return 1
    for n in notes:
        print("  ✓", n)
    print(f"  → {a.out or a.book} (他 member は byte 同一、 integrity {'skip' if a.no_integrity else 'PASS'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
