#!/usr/bin/env python3
"""pdf-render-equal.py — 2 つの PDF が同じに描けるかを画素で比べる (driver を helper 呼び出しに置き換えた・生成器を作り直したとき、 出力が変わっていないことの根拠にする。 違えば最初に違う頁と、 違う画素の数・囲む矩形 〔PDF pt〕 を出す)

なぜ: 様式の driver や図の生成器を直すと、 text だけの照合 (頁数・文字列・image の数) は通るのに **置き場所が数 pt ずれる**
ことがある。 紙に出ると目立つが、 file の比較でも text の比較でも出ない。 描いて画素で比べると、 ずれたかどうかと
「どこが」 が同時に出る。 逆に、 画素が全部同じなら「出力は変わっていない」 を根拠つきで言える。

使い方:
  pdf-render-equal.py A.pdf B.pdf [--dpi 150] [--pages 1,3-4] [--max-pages-reported 5] [--json]
  pdf-render-equal.py A.pdf B.pdf --align          頁を足した・外した版どうし (デッキの差し替えなど) を、 頁を対応させて比べる
  pdf-render-equal.py --selftest
exit: 0 = 全頁一致 / 1 = 違いあり・頁数が違う / 2 = 引数・file の誤り

勘所:
- **dpi は低くしない** (既定 150)。 低いと 1 pt 未満のずれが同じ画素に丸められて「一致」 と出る。 位置の検査なら 150 以上。
- **font を埋め込んだ PDF 同士でも、 描く側 (PyMuPDF の版・OS の font) が違えば画素は変わりうる** = 同じ機械・同じ版で、
  直す前と直した後を続けて描いて比べる (別の機械で描いた古い出力と比べない)。
- <a id="align"></a>**--align** = 頁の文字の似かたで旧と新の頁を順を保って対応させ、 足した頁・外した頁・変わった頁 (変わった語つき) を
  1 頁ずつ出す。 頁を 1 枚足すと後ろの頁は印字の番号だけが動くので、 「番号だけ」 と分けて数える。 条件は 2 つ = 変わった語が全部、
  頁の対応と合う番号 (旧 14 頁が新 15 頁になった版の「14」→「15」。 合わない数字の直しは「変わった頁」 に出る) / その語の場所を
  除いた画素が同じ (桁が変わって後ろの語まで動いた頁は「変わった頁」 に出る)。 頁の印字の番号のほかに動いた番号 (「page 17」 →
  「page 18」 など) は、 番号だけの頁でも語を出す = 式の中の数字がたまたま頁の対応と合う直しもここに見える。
  題も中身も大きく書き直した頁は対応が付かず「外した + 足した」 と出る。
- 「画素が同じ」 は**見た目が同じ**を意味するだけで、 中身 (text 層・font の埋め込み・頁の役割の宣言) が同じとは言わない =
  紙に出す前の検査 (頁の役割・font) は別に回す。
- 比較の前に、 両方の PDF を**同じ道具で作る** (片方だけ raster 化しない)。 raster 版と vector 版は必ず違う。
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import tempfile
from pathlib import Path

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    print("pdf-render-equal: PyMuPDF (fitz) が要る: pip install pymupdf", file=sys.stderr)
    sys.exit(2)


NUMBER = re.compile(r"[(\[]?\d+(?:/\d+)?[)\].,;:]?")                    # 印字の番号と「page 9,」 の 9,


def parse_pages(spec: str, n: int) -> list:
    """'1,3-4' → [0,2,3] (1 起点で受けて 0 起点で返す)。 spec が空なら全頁。"""
    if not spec:
        return list(range(n))
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a) - 1, int(b)))
        else:
            out.append(int(part) - 1)
    bad = [p + 1 for p in out if p < 0 or p >= n]
    if bad:
        raise SystemExit(f"pdf-render-equal: 頁 {bad} は 1..{n} の外")
    return sorted(set(out))


def _diff_box(pix_a, pix_b):
    """違う画素の数と、 それを囲む矩形を画像の px で返す ((count, x0, y0, x1, y1))。 同じなら (0, None…)。"""
    sa, sb = pix_a.samples, pix_b.samples
    w, h, n = pix_a.width, pix_a.height, pix_a.n
    count = 0
    x0 = y0 = None
    x1 = y1 = -1
    row = w * n
    for y in range(h):
        ra, rb = sa[y * row:(y + 1) * row], sb[y * row:(y + 1) * row]
        if ra == rb:
            continue
        for x in range(w):
            if ra[x * n:(x + 1) * n] != rb[x * n:(x + 1) * n]:
                count += 1
                x0 = x if x0 is None else min(x0, x)
                x1 = max(x1, x)
                y0 = y if y0 is None else min(y0, y)
                y1 = max(y1, y)
    return count, x0, y0, x1, y1


def compare(path_a, path_b, dpi: int = 150, pages: str = "") -> dict:
    """{equal, pages: [{page, equal, diff_pixels, box_pt, total_pixels}], note} を返す。"""
    da, db = fitz.open(str(path_a)), fitz.open(str(path_b))
    res = {"a": str(path_a), "b": str(path_b), "dpi": dpi, "equal": True, "pages": [], "note": ""}
    if da.page_count != db.page_count:
        res["equal"] = False
        res["note"] = f"頁数が違う: {da.page_count} ≠ {db.page_count}"
        return res
    scale = dpi / 72.0
    for p in parse_pages(pages, da.page_count):
        pa, pb = da[p], db[p]
        if (round(pa.rect.width, 2), round(pa.rect.height, 2)) != (round(pb.rect.width, 2), round(pb.rect.height, 2)):
            res["equal"] = False
            res["pages"].append({"page": p + 1, "equal": False, "diff_pixels": None,
                                 "box_pt": None, "note": f"頁の大きさが違う: {pa.rect} ≠ {pb.rect}"})
            continue
        ia, ib = pa.get_pixmap(dpi=dpi), pb.get_pixmap(dpi=dpi)
        if ia.samples == ib.samples:
            res["pages"].append({"page": p + 1, "equal": True, "diff_pixels": 0, "box_pt": None,
                                 "total_pixels": ia.width * ia.height})
            continue
        res["equal"] = False
        count, x0, y0, x1, y1 = _diff_box(ia, ib)
        box_pt = None if x0 is None else [round(x0 / scale, 1), round(y0 / scale, 1),
                                          round((x1 + 1) / scale, 1), round((y1 + 1) / scale, 1)]
        res["pages"].append({"page": p + 1, "equal": False, "diff_pixels": count, "box_pt": box_pt,
                             "total_pixels": ia.width * ia.height})
    return res


def _words(page) -> list:
    """[(語, (x0, y0, x1, y1))] を読む順で返す。"""
    return [(w[4], w[:4]) for w in page.get_text("words")]


def _pair_pages(ta: list, tb: list, floor: float = 0.5) -> list:
    """頁の語の列 (数字を除く) の似かたの和が最大になる、 順を保つ対応。 [(i, j) | (i, None) | (None, j)] を新の順で返す。"""
    n, m = len(ta), len(tb)
    sim = [[1.0 if ta[i] == tb[j] else difflib.SequenceMatcher(None, ta[i], tb[j], autojunk=False).ratio()
            for j in range(m)] for i in range(n)]
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1],
                             best[i + 1][j + 1] + sim[i][j] if sim[i][j] >= floor else 0.0)
    out, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and sim[i][j] >= floor and best[i][j] == best[i + 1][j + 1] + sim[i][j]:
            out.append((i, j)); i += 1; j += 1
        elif i < n and (j == m or best[i][j] == best[i + 1][j]):
            out.append((i, None)); i += 1
        else:
            out.append((None, j)); j += 1
    return out


def compare_aligned(path_a, path_b, dpi: int = 150) -> dict:
    """頁を対応させて比べる。 {equal, same, number_only: [...], changed: [...], added: [...], removed: [...]}。"""
    da, db = fitz.open(str(path_a)), fitz.open(str(path_b))
    wa, wb = [_words(p) for p in da], [_words(p) for p in db]
    strip = lambda ws: [w for w, _ in ws if not NUMBER.fullmatch(w)]
    res = {"a": str(path_a), "b": str(path_b), "dpi": dpi, "same": 0,
           "number_only": [], "changed": [], "added": [], "removed": []}
    head = lambda ws: " ".join(w for w, _ in ws[:8])
    num = lambda w: int(re.sub(r"\D", "", w.split("/")[0]))
    pairs = _pair_pages([strip(w) for w in wa], [strip(w) for w in wb])
    moved = {(i + 1, j + 1) for i, j in pairs if i is not None and j is not None}
    for i, j in pairs:
        if j is None:
            res["removed"].append({"old_page": i + 1, "head": head(wa[i])}); continue
        if i is None:
            res["added"].append({"page": j + 1, "head": head(wb[j])}); continue
        ia, ib = da[i].get_pixmap(dpi=dpi), db[j].get_pixmap(dpi=dpi)
        if (ia.width, ia.height) == (ib.width, ib.height) and ia.samples == ib.samples:
            res["same"] += 1; continue
        x, y = wa[i], wb[j]
        ops = [o for o in difflib.SequenceMatcher(None, [w for w, _ in x], [w for w, _ in y],
                                                  autojunk=False).get_opcodes() if o[0] != "equal"]
        words = [[" ".join(w for w, _ in x[o[1]:o[2]]), " ".join(w for w, _ in y[o[3]:o[4]])] for o in ops]
        swaps = [c for o in ops for c in zip(x[o[1]:o[2]], y[o[3]:o[4]])]
        if swaps and all(o[2] - o[1] == o[4] - o[3] for o in ops) and all(
                NUMBER.fullmatch(v[0]) and NUMBER.fullmatch(w[0]) and (num(v[0]), num(w[0])) in moved
                for v, w in swaps) and (ia.width, ia.height) == (ib.width, ib.height):
            for _, box in (e for c in swaps for e in c):             # 番号の語の場所を両方で白く塗ってから比べる
                q = 0.6 * (box[3] - box[1])                          # 字形は font の箱の上下にはみ出すことがある (実測)
                rect = (fitz.Rect(box) + (-1, -q, 1, q)) * (dpi / 72.0)
                for pix in (ia, ib):
                    pix.set_rect(rect.irect & pix.irect, (255,) * pix.n)
            if ia.samples == ib.samples:
                refs = [[v[0], w[0]] for v, w in swaps]
                if [str(i + 1), str(j + 1)] in refs:
                    refs.remove([str(i + 1), str(j + 1)])            # 頁の印字の番号 1 つ
                res["number_only"].append({"page": j + 1, "old_page": i + 1, "other_numbers": refs}); continue
        res["changed"].append({"page": j + 1, "old_page": i + 1, "words": words,
                               "lowest_pt": round(max((b[3] for _, b in y), default=0.0), 1)})
    res["equal"] = not (res["number_only"] or res["changed"] or res["added"] or res["removed"])
    return res


def _print_aligned(res: dict) -> None:
    for e in res["removed"]:
        print(f"  - 外した 旧 p.{e['old_page']}: {e['head']}")
    for e in res["added"]:
        print(f"  + 足した p.{e['page']}: {e['head']}")
    for e in res["changed"]:
        w = "、 ".join(f"「{a}」→「{b}」" for a, b in e["words"]) or "語は同じ (位置か図が違う)"
        print(f"  ✗ p.{e['page']} (旧 p.{e['old_page']}): {w}  〔一番下の語 = {e['lowest_pt']} pt〕")
    if res["number_only"]:
        print(f"  # 番号だけが違う {len(res['number_only'])} 頁: {', '.join(str(e['page']) for e in res['number_only'])}")
        for e in res["number_only"]:
            if e["other_numbers"]:
                print(f"      p.{e['page']}: 頁の番号のほかに " + "、 ".join(f"「{a}」→「{b}」" for a, b in e["other_numbers"]))
    print(f"  {'✓' if res['equal'] else '='} 画素まで同じ {res['same']} 頁 ({res['dpi']} dpi)")


def _selftest():
    d = Path(tempfile.mkdtemp())
    def make(path, text, x=72.0):
        doc = fitz.open(); page = doc.new_page(width=300, height=200)
        page.insert_text((x, 100), text, fontname="helv", fontsize=14); doc.save(str(path))
    a, b, c, two = d / "a.pdf", d / "b.pdf", d / "c.pdf", d / "two.pdf"
    make(a, "same"); make(b, "same"); make(c, "same", x=74.0)       # c = 2 pt ずらしただけ
    doc = fitz.open(); doc.new_page(width=300, height=200); doc.new_page(width=300, height=200); doc.save(str(two))
    ok = 0
    r = compare(a, b); assert r["equal"] and r["pages"][0]["diff_pixels"] == 0, r; ok += 1
    r = compare(a, c); assert not r["equal"] and r["pages"][0]["diff_pixels"] > 0, r
    box = r["pages"][0]["box_pt"]; assert box and 60 <= box[0] <= 120 and 80 <= box[1] <= 110, box; ok += 1
    r = compare(a, two); assert not r["equal"] and "頁数" in r["note"], r; ok += 1
    r = compare(a, c, dpi=4)                                        # 粗く描くと 2 pt のずれが消えうる
    assert r["pages"][0]["diff_pixels"] <= compare(a, c, dpi=150)["pages"][0]["diff_pixels"], "dpi を上げるほど見える"
    ok += 1
    r = compare(two, two, pages="2"); assert r["equal"] and [p["page"] for p in r["pages"]] == [2], r; ok += 1
    assert parse_pages("1,3-4", 5) == [0, 2, 3]; ok += 1

    def deck(path, pages):                                          # 頁 = (本文の行, 印字の番号の x)
        doc = fitz.open()
        for k, (lines, nx) in enumerate(pages, 1):
            page = doc.new_page(width=300, height=200)
            for q, line in enumerate(lines):
                page.insert_text((30, 40 + 20 * q), line, fontname="helv", fontsize=11)
            page.insert_text((nx, 190), str(k), fontname="helv", fontsize=8)
        doc.save(str(path))
    P = [(["alpha beta gamma", "first body text here"], 280), (["delta epsilon zeta", "second body has words"], 280),
         (["eta theta iota", "third body speaks too"], 280)]
    new = (["kappa lambda mu", "an inserted page of its own"], 280)
    da, dins, dchg, dnum = d / "da.pdf", d / "dins.pdf", d / "dchg.pdf", d / "dnum.pdf"
    deck(da, P); deck(dins, [P[0], new, P[1], P[2]])
    r = compare_aligned(da, da); assert r["equal"] and r["same"] == 3, r; ok += 1
    r = compare_aligned(da, dins)                                   # 足した 1 頁 + 後ろは番号だけ
    assert [e["page"] for e in r["added"]] == [2] and [e["page"] for e in r["number_only"]] == [3, 4] and r["same"] == 1, r
    assert all(e["other_numbers"] == [] for e in r["number_only"]), r
    assert not r["changed"] and not r["removed"] and not r["equal"], r; ok += 1
    r = compare_aligned(dins, da); assert [e["old_page"] for e in r["removed"]] == [2] and not r["changed"], r; ok += 1
    deck(dchg, [P[0], new, (["delta epsilon zeta", "second body has letters"], 280), P[2]])
    r = compare_aligned(da, dchg)                                   # 番号が動いた頁の、 本文の直しを番号だけに入れない
    assert [(e["page"], e["old_page"]) for e in r["changed"]] == [(3, 2)] and "letters" in r["changed"][0]["words"][0][1], r
    assert [e["page"] for e in r["number_only"]] == [4], r; ok += 1
    deck(dnum, [P[0], new, (P[1][0], 270), P[2]])                   # 番号の場所が動いた: 白く塗る場所は両方なので番号だけ
    r = compare_aligned(da, dnum); assert [e["page"] for e in r["number_only"]] == [3, 4], r; ok += 1
    m = lambda t: (P[1][0] + [t], 280)
    deck(d / "m0.pdf", [P[0], m("see 3 mass 2"), P[2]]); deck(d / "m1.pdf", [P[0], new, m("see 4 mass 2"), P[2]])
    deck(d / "m2.pdf", [P[0], new, m("see 4 mass 7"), P[2]])
    r = compare_aligned(d / "m0.pdf", d / "m1.pdf")                 # 別の頁を指す番号も頁と一緒に動いた = 番号だけ + 語を出す
    assert [(e["page"], e["other_numbers"]) for e in r["number_only"]] == [(3, [["3", "4"]]), (4, [])], r; ok += 1
    r = compare_aligned(d / "m0.pdf", d / "m2.pdf")                 # 頁の対応と合わない数字の直しは「変わった頁」
    assert [e["page"] for e in r["changed"]] == [3], r; ok += 1
    doc = fitz.open(str(dins)); doc[2].draw_rect(fitz.Rect(150, 120, 170, 140), fill=(0, 0, 0)); doc.save(str(d / "fig.pdf"))
    r = compare_aligned(da, d / "fig.pdf")                          # 語は番号だけが違い、 図が足された頁は「変わった頁」
    assert [e["page"] for e in r["changed"]] == [3] and [e["page"] for e in r["number_only"]] == [4], r; ok += 1
    print(f"pdf-render-equal selftest: {ok}/14 PASS")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("a", nargs="?"); ap.add_argument("b", nargs="?")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--pages", default="", help="1 起点、 '1,3-4'。 既定 = 全頁")
    ap.add_argument("--max-pages-reported", type=int, default=5)
    ap.add_argument("--align", action="store_true", help="頁を足した・外した版どうしを、 頁を対応させて比べる")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        _selftest(); return 0
    if not a.a or not a.b:
        ap.error("PDF を 2 つ (or --selftest)")
    for p in (a.a, a.b):
        if not Path(p).is_file():
            print(f"pdf-render-equal: 無い file: {p}", file=sys.stderr); return 2
    if a.align:
        if a.pages:
            ap.error("--align は全頁を対応させる (--pages と一緒に使わない)")
        res = compare_aligned(a.a, a.b, a.dpi)
        if a.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            _print_aligned(res)
        return 0 if res["equal"] else 1
    res = compare(a.a, a.b, a.dpi, a.pages)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2)); return 0 if res["equal"] else 1
    if res["note"]:
        print(f"  ✗ {res['note']}")
    diff = [p for p in res["pages"] if not p["equal"]]
    for p in diff[:a.max_pages_reported]:
        if p.get("note"):
            print(f"  ✗ p.{p['page']}: {p['note']}")
        else:
            pct = 100.0 * p["diff_pixels"] / p["total_pixels"]
            print(f"  ✗ p.{p['page']}: 違う画素 {p['diff_pixels']} ({pct:.3f}%)、 囲む矩形 (pt) = {p['box_pt']}")
    if len(diff) > a.max_pages_reported:
        print(f"  … ほか {len(diff) - a.max_pages_reported} 頁")
    if res["equal"]:
        print(f"  ✓ 全 {len(res['pages'])} 頁が画素まで一致 ({a.dpi} dpi) — 出力は変わっていない")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
