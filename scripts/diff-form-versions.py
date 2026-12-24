#!/usr/bin/env python3
"""diff-form-versions.py — 配布の様式 (空の xlsx / xlsm) が差し替わったとき、 前の版と今の版の違い (値・動いた行・結合・寸法・印刷設定・入力規則・checkbox・マクロの文) を並べる

用途: 記入に使っている雛形を今の版へ入れ替える turn の最初の 1 本 (form-case-pipeline.md#template-revision-diff)。
記入済みの file を雛形と比べて「見出しの上書き」 を探すのは別の道具 (diff-form-xlsx.py)。

使い方:
  diff-form-versions.py 前の版.xlsx 今の版.xlsx
  diff-form-versions.py 前の版.xlsm 今の版.xlsm --mentioned-in SPEC.yaml
      SPEC (記入の番地を書いた file。 形は問わない) に出てくる番地のうち、 今の版で中身・結合・位置が変わったものに ★ を付け、
      最後にまとめて出す。 1 つでもあれば終了値 3 = 番地を直すまで雛形を入れ替えない。 注釈 (# の後ろ) の番地は数えない。
      番地だけでは sheet が分からない = どの sheet で当たっても出る。 関係のある sheet だけを見るなら --sheet 名 (何回でも)
  diff-form-versions.py --selftest

読み方:
  - 「行が動いた」 = 行の挿入・削除で番地がずれた区間。 ずれた先どうしを比べるので、 cell の一覧には本当に変わった所だけが出る。
    行番号だけが変わった数式は件数に畳む
  - マクロは文を取り出して比べるだけで、 動かさない (取り出しは olefile が要る。 無ければ「比べていない」 と出る)
  - 今の版に外部リンク・接続があれば ⚠️ (Excel が開くたびに確認の窓で止まる = office-automation.md#external-link-update-prompt)
⚠️ 見ていないもの = 罫線・色・書体・条件付き書式・図形の字の文面 (図形などは数だけ)。 紙の見た目は架空の記入で刷って見る。

終了値: 0 = 比べた (違いが在っても 0) / 2 = 読めない・引数の誤り / 3 = --mentioned-in の番地が変わっている
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import difflib
import io
import re
import struct
import sys
import warnings
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import office_census  # noqa: E402

DIGITS = re.compile(r"\d+")
A1 = re.compile(r"(?<![A-Za-z0-9_.])\$?([A-Z]{1,2})\$?([1-9]\d{0,3})(?![A-Za-z0-9_(])")


# ---------- マクロ (MS-OVBA 2.4.1 の圧縮をほどいて文だけを読む) ----------
def ovba_decompress(b: bytes) -> bytes:
    if not b or b[0] != 1:
        raise ValueError("圧縮の印 (0x01) で始まっていない")
    out, p = bytearray(), 1
    while p + 1 < len(b):
        head = struct.unpack_from("<H", b, p)[0]
        if (head >> 12) & 7 != 3:
            break                                   # chunk の印が無い = 圧縮した区間の後ろ
        end, packed, start = min(len(b), p + (head & 0xFFF) + 3), head >> 15, len(out)
        p += 2
        if not packed:
            out += b[p:p + 4096]
            p = end
            continue
        while p < end:
            flags = b[p]
            p += 1
            for i in range(8):
                if p >= end:
                    break
                if not flags >> i & 1:
                    out.append(b[p])
                    p += 1
                    continue
                token = struct.unpack_from("<H", b, p)[0]
                p += 2
                n = max(4, (len(out) - start - 1).bit_length())
                back = (token >> (16 - n)) + 1
                for _ in range((token & (0xFFFF >> n)) + 3):
                    out.append(out[-back])
    return bytes(out)


def macros(path) -> dict | None:
    """{module の名: 文の行の list}。 マクロが無ければ {}、 取り出せなければ None。"""
    with zipfile.ZipFile(path) as z:
        if "xl/vbaProject.bin" not in z.namelist():
            return {}
        raw = z.read("xl/vbaProject.bin")
    try:
        import olefile
    except ImportError:
        return None
    out = {}
    with olefile.OleFileIO(io.BytesIO(raw)) as ole:
        for entry in ole.listdir():
            if len(entry) < 2 or entry[-2] != "VBA" or entry[-1].lower() == "dir" or entry[-1].startswith("_"):
                continue
            s = ole.openstream(entry).read()
            for m in re.finditer(rb"\x01..\x00Attribut", s, re.S):
                try:
                    text = ovba_decompress(s[m.start():]).decode("cp932", "replace")
                except (ValueError, IndexError, struct.error):
                    continue
                out[entry[-1]] = [x for x in text.splitlines() if x.strip() and not x.startswith("Attribute ")]
                break
    return out


# ---------- sheet ----------
def text_of(v) -> str:
    """比べる形。 保存した app の違いだけで変わる書き方 (1.0 と 1、 日付と通し番号、 数式の中の 'sheet'! の引用符) は揃える"""
    from openpyxl.utils.datetime import to_excel

    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        v = to_excel(v)
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v)
    return re.sub(r"'([^'!]+)'!", r"\1!", s) if s.startswith("=") else s


def rows_of(ws) -> dict:
    out: dict = {}
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None:
                out.setdefault(c.row, {})[c.column_letter] = text_of(c.value)
    return out


def alike(p: dict, q: dict) -> float:
    """2 つの行の似かた (0〜1)。 番地でなく値で見る = 列が動いた見出しも同じ物と数える"""
    a, b = {v for v in p.values() if len(v) > 1}, {v for v in q.values() if len(v) > 1}
    return len(a & b) / len(a | b) if a | b else 0.0


def align(x: dict, y: dict, i1: int, i2: int, j1: int, j2: int) -> tuple:
    """そのままでは一致しない区間 (0 始まり) の行の対。 似た行どうしを順を崩さずに結び、 残りは前だけ・今だけ"""
    n, m = i2 - i1, j2 - j1
    if n == m and n < 3:                             # 短い書き換え = その場で比べる
        return [(i1 + k + 1, j1 + k + 1) for k in range(n)], [], []
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    like = [[alike(x.get(i1 + a + 1, {}), y.get(j1 + b + 1, {})) for b in range(m)] for a in range(n)]
    for a in range(n - 1, -1, -1):
        for b in range(m - 1, -1, -1):
            best[a][b] = max(best[a + 1][b], best[a][b + 1], best[a + 1][b + 1] + like[a][b] if like[a][b] >= 0.3 else 0.0)
    pairs, gone, new, a, b = [], [], [], 0, 0
    while a < n and b < m:
        if like[a][b] >= 0.3 and best[a][b] == best[a + 1][b + 1] + like[a][b]:
            pairs.append((i1 + a + 1, j1 + b + 1))
            a, b = a + 1, b + 1
        elif best[a][b] == best[a + 1][b]:
            gone.append(i1 + a + 1)
            a += 1
        else:
            new.append(j1 + b + 1)
            b += 1
    gone += range(i1 + a + 1, i2 + 1)
    new += range(j1 + b + 1, j2 + 1)
    same = [k for k in gone if k in new]             # 番号が同じで、 どの行にも似ていないもの = その場の書き換え
    return pairs + [(k, k) for k in same], [k for k in gone if k not in same], [k for k in new if k not in same]


def row_pairs(x: dict, y: dict) -> tuple:
    """(行の対 [(前, 今)], 動いた区間 [(前の頭, 前の末, 今の頭)], 前だけの行, 今だけの行)"""
    na, nb = max(x, default=0), max(y, default=0)
    sig = lambda d, r: tuple(sorted((k, DIGITS.sub("#", v) if v.startswith("=") else v) for k, v in d.get(r, {}).items()))
    a, b = [sig(x, r) for r in range(1, na + 1)], [sig(y, r) for r in range(1, nb + 1)]
    pairs, moved, gone, new = [], [], [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            pairs += [(i + 1, j1 + i - i1 + 1) for i in range(i1, i2)]
            if i1 != j1 and any(a[i1:i2]):
                moved.append((i1 + 1, i2, j1 + 1))
        else:
            more, only_a, only_b = align(x, y, i1, i2, j1, j2)
            pairs += more
            gone += [r for r in only_a if a[r - 1]]
            new += [r for r in only_b if b[r - 1]]
    joined = []
    for s, e, t in moved:                            # 同じずれが、 変わった行をはさんで続くなら 1 本にする
        if joined and joined[-1][2] - joined[-1][0] == t - s:
            joined[-1][1] = e
        else:
            joined.append([s, e, t])
    return pairs, [tuple(m) for m in joined], gone, new


def geometry(ws) -> dict:
    ps, fit = ws.page_setup, ws.sheet_properties.pageSetUpPr
    return {
        "結合": {str(m) for m in ws.merged_cells.ranges},
        "行の高さ": {f"{k}={v.height:.1f}" for k, v in ws.row_dimensions.items() if v.height},
        "列の幅": {f"{k}={v.width:.1f}" for k, v in ws.column_dimensions.items() if v.width and v.customWidth},
        "入力規則": {f"{v.sqref} {v.type} {v.formula1}" for v in ws.data_validations.dataValidation},
        "印刷": {f"範囲 {ws.print_area or 'なし'}", f"用紙 {ps.paperSize}", f"向き {ps.orientation}", f"倍率 {ps.scale}",
                f"頁に合わせる {bool(fit and fit.fitToPage)} {ps.fitToWidth}x{ps.fitToHeight}", f"表示 {ws.sheet_state}"},
    }


def short(items, n=8) -> str:
    items = sorted(items, key=lambda s: [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", s)])
    return "、 ".join(items[:n]) + (f" … ほか {len(items) - n}" if len(items) > n else "")


def show(v, n=90) -> str:
    return "(空)" if v is None else "「" + re.sub(r"\s*\n\s*", "⏎", v)[:n] + ("…" if len(v) > n else "") + "」"


def compare(old, new, mentioned=frozenset(), sheets=()) -> tuple:
    """(行の list, 変わった宣言の番地の list)"""
    import openpyxl

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        a, b = openpyxl.load_workbook(old), openpyxl.load_workbook(new)
    out, hit = [], []
    if a.sheetnames != b.sheetnames:
        gone, came = [n for n in a.sheetnames if n not in b.sheetnames], [n for n in b.sheetnames if n not in a.sheetnames]
        out.append(f"🟠 sheet: 無くなった {gone or 'なし'} / 増えた {came or 'なし'}" + ("" if gone or came else " (並びだけが違う)"))
    ctl = [{(c["sheet"], c["anchor"], c["name"], c["checked"]) for c in office_census.form_controls(p)} for p in (old, new)]
    for name in [n for n in b.sheetnames if n in a.sheetnames and (not sheets or n in sheets)]:
        x, y = rows_of(a[name]), rows_of(b[name])
        pairs, moved, gone, came = row_pairs(x, y)
        rows, only_numbers, touched = [], 0, set()
        for r, s in pairs:
            for col in sorted(set(x.get(r, {})) | set(y.get(s, {})), key=lambda c: (len(c), c)):
                p, q = x.get(r, {}).get(col), y.get(s, {}).get(col)
                if p == q:
                    continue
                if p and q and p.startswith("=") and q.startswith("=") and DIGITS.sub("#", p) == DIGITS.sub("#", q):
                    only_numbers += 1
                    continue
                at = f"{col}{r}" if r == s else f"{col}{r}→{col}{s}"
                touched.add(f"{col}{r}")
                rows.append(f"  {'★ ' if f'{col}{r}' in mentioned else ''}{at}: {show(p)} → {show(q)}")
        for s, e, t in moved:
            rows.insert(0, f"  行が動いた: {s}〜{e} 行目 → {t}〜{t + e - s} 行目")
            touched |= {m for m in mentioned if s <= int(re.sub(r"\D", "", m)) <= e}
        for label, rs, book in (("無くなった行", gone, x), ("増えた行", came, y)):
            rows += [f"  {label} {r}: " + " | ".join(f"{k}={show(v, 40)}" for k, v in sorted(book[r].items(), key=lambda t: (len(t[0]), t[0]))[:6]) for r in rs]
            if book is x:
                touched |= {m for m in mentioned if int(re.sub(r"\D", "", m)) in rs}
        if only_numbers:
            rows.append(f"  (数式の行番号だけが変わった cell {only_numbers})")
        ga, gb = geometry(a[name]), geometry(b[name])
        for k in ga:
            if ga[k] != gb[k]:
                rows.append(f"  {k}: 前だけ [{short(ga[k] - gb[k])}] / 今だけ [{short(gb[k] - ga[k])}]")
        for m in ga["結合"] ^ gb["結合"]:
            touched.add(m.split(":")[0])
        ca, cb = ({c[1:] for c in s if c[0] == name} for s in ctl)
        if ca != cb:
            box = lambda s: short({f"{at} {nm}{' ☑' if on else ''}" for at, nm, on in s})
            rows.append(f"  checkbox など: 前だけ [{box(ca - cb)}] / 今だけ [{box(cb - ca)}]")
        hit += [f"{name}!{m}" for m in sorted(touched & set(mentioned))]
        out += [f"## {name}: " + (f"違い {len(rows)} 行" if rows else "同じ"), *rows]
    na, nb = office_census.census(old)["counts"], office_census.census(new)["counts"]
    d = [f"{k} {na.get(k, 0)}→{nb.get(k, 0)}" for k in sorted(set(na) | set(nb)) if na.get(k, 0) != nb.get(k, 0)]
    out.append("## 数: " + ("、 ".join(d) if d else "図形・画像・条件付き書式などの数は同じ"))
    va, vb = macros(old), macros(new)
    if va is None or vb is None:
        out.append("⚪ マクロ: 比べていない (取り出しに olefile が要る = pip install olefile)")
    elif va or vb:
        for m in sorted(set(va) | set(vb)):
            if va.get(m) != vb.get(m):
                out.append(f"🟠 マクロ {m}:")
                out += ["  " + x[:150] for x in difflib.unified_diff(va.get(m, []), vb.get(m, []), "前", "今", lineterm="", n=1)]
        if va == vb:
            out.append(f"## マクロ: 部品 {len(va)} の文は同じ")
    with zipfile.ZipFile(new) as z:
        link = sorted({n.split("/")[1] for n in z.namelist() if n.startswith(("xl/externalLinks/", "xl/connections"))})
    if link:
        out.append(f"⚠️ 今の版に外部リンク・接続がある ({'、 '.join(link)}) = Excel が開くたびに確認の窓で止まる")
    return out, hit


def addresses(text: str) -> set:
    """file に出てくる番地 (A1 の形)。 範囲 A1:C3 は両端だけ。"""
    return {c + r for c, r in A1.findall(re.sub(r"(?m)(?:^|\s)#.*$", "", text))}


# ---------- selftest ----------
def selftest() -> int:
    import tempfile

    import openpyxl

    bad = 0

    def ok(cond, what):
        nonlocal bad
        bad += not cond
        print(("PASS " if cond else "FAIL ") + what)

    # 圧縮の見本 = MS-OVBA の仕様書の例 (3.2.1 と 3.2.2)
    ok(ovba_decompress(bytes.fromhex("0119B000 6162636465666768 00 696A6B6C6D6E6F70 00 7172737475762E"))
       == b"abcdefghijklmnopqrstuv.", "圧縮の無い見本")
    ok(ovba_decompress(bytes.fromhex(
        "012FB000 2361616162636465 82660070 616768696A01 3808616B6C0030 6D6E6F70 06710270 0410727374757610 7778797A003C"))
       == b"#aaabcdefaaaaghijaaaaaklaaamnopqaaaaaaaaaaaarstuvwxyzaaa", "繰り返しのある見本")
    with tempfile.TemporaryDirectory() as td:
        p, q = Path(td) / "a.xlsx", Path(td) / "b.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "願"
        for r, v in enumerate(["題", "氏名", "消える行", "用務", "目的地", "日程"], 1):
            ws.cell(r, 1, v)
        ws["B2"], ws["B6"], ws["C5"] = "□", "=B2", "宿泊"
        ws.merge_cells("A8:C8")
        wb.create_sheet("控え")["A1"] = "同じ"
        wb.save(p)
        ws.unmerge_cells("A8:C8")
        ws.delete_rows(3)
        ws["B2"] = "☑"
        ws.merge_cells("A8:D8")
        ws.print_area = "A1:D9"
        wb.create_sheet("新しい頁")
        wb.save(q)
        lines, hit = compare(p, q, {"B2", "C5", "A1"})
        text = "\n".join(lines)
        ok("増えた ['新しい頁']" in text, "増えた sheet")
        ok("行が動いた: 4〜6 行目 → 3〜5 行目" in text, "行の削除を、 動いた区間として言う")
        ok("★ B2: 「□」 → 「☑」" in text and "A4" not in text and "用務" not in text, "動いただけの行は cell の一覧に出ない")
        ok("無くなった行 3: A=「消える行」" in text, "無くなった行の中身")
        ok("A8:C8" in text and "A8:D8" in text and "範囲" in text, "結合と印刷範囲")
        ok("## 控え: 同じ" in text, "変わらない sheet")
        ok(hit == ["願!B2", "願!C5"], "宣言の番地 = 中身が変わった B2 と、 動いた C5 (A1 は同じ)")
        def run(*v):
            with contextlib.redirect_stdout(io.StringIO()):
                return main([str(x) for x in v])

        ok(run(p, q) == 0 and run(p, p, "--mentioned-in", __file__) == 0, "違いだけなら終了値 0")
        s = Path(td) / "spec.yaml"
        s.write_text("氏名: {cell: B2}   # 前の版は C5\n")
        ok(addresses(s.read_text()) == {"B2"} and run(p, q, "--mentioned-in", s) == 3, "番地が変われば終了値 3、 注釈の番地は数えない")
        ok(run(p, q, "--mentioned-in", s, "--sheet", "控え") == 0, "--sheet で絞る")
        with contextlib.redirect_stderr(io.StringIO()):
            ok(run(s, q) == 2, "読めない file は終了値 2")
        ok(macros(p) == {}, "マクロの無い file")
        ok(text_of(1.0) == "1" and text_of(dt.datetime(2025, 5, 8)) == "45785" and text_of("='願'!B2") == "=願!B2", "保存した app の違いは違いと数えない")
        a = {k: {"A": f"見出し{k}", "C": "共通の欄"} for k in range(1, 7)}
        b = {k + 1: dict(v, D="足した") for k, v in a.items()}
        ok(align(a, b, 0, 6, 0, 7) == ([(k, k + 1) for k in range(1, 7)], [], [1]), "中身も変わりながら 1 行ずれた区間を、 似た行で結ぶ")
    print("ALL PASS" if not bad else f"FAIL {bad}")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", nargs="?")
    ap.add_argument("new", nargs="?")
    ap.add_argument("--mentioned-in", metavar="FILE", help="記入の番地を書いた file (spec など)")
    ap.add_argument("--sheet", action="append", default=[], help="この名前の sheet だけを比べる")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not (a.old and a.new):
        ap.print_usage()
        return 2
    try:
        want = addresses(Path(a.mentioned_in).read_text(encoding="utf-8")) if a.mentioned_in else set()
        lines, hit = compare(a.old, a.new, want, a.sheet)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        print(f"読めない: {e!r}", file=sys.stderr)
        return 2
    except Exception as e:  # openpyxl の InvalidFileException など
        if type(e).__name__ != "InvalidFileException":
            raise
        print(f"読めない: {e}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    if a.mentioned_in:
        print(f"★ {a.mentioned_in} に出る番地のうち変わったもの: " + ("、 ".join(hit) if hit else "なし"))
    return 3 if hit else 0


if __name__ == "__main__":
    sys.exit(main())
