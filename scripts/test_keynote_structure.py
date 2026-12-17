#!/usr/bin/env python3
"""keynote-structure.py を、 合成した小さな .key (zip + iwa) で試す。 Keynote は使わない。 通る例と、 止まる例の両方を見る。 使い方: python3 test_keynote_structure.py
Keynote に開かせる所まで試すときは、 make-keynote-sample.py で合成の書類を作って、 道具を --apply で回す。"""
import importlib.util
import plistlib
import struct
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ks", HERE / "keynote-structure.py")
ks = importlib.util.module_from_spec(spec); spec.loader.exec_module(ks)
OBJ = ks.OBJ


def msg(*fs):
    out = b""
    for f, v in fs: out += ks.pack([(f, 0, v) if isinstance(v, int) else (f, 5, struct.pack("<f", v)) if isinstance(v, float) else (f, 2, v)])
    return out


def iwa(objs):
    raw = b""
    for oid, ty, body in objs:
        refs = b"".join(ks.vi(r) for r in dict.fromkeys(ks.targets(body))); h = msg((1, oid), (2, msg((1, ty), (2, bytes([1, 0, 5])), (3, len(body)), *([(5, refs)] if refs else [])))); raw += ks.vi(len(h)) + h + body
    return ks.squeeze(raw)


ref = ks.ref
geo = lambda x, y, w, h: msg((1, msg((1, ks.xy(x, y)), (2, ks.xy(w, h)), (3, 3), (4, 0.0))))
draw = lambda parent, *g: geo(*g) + msg((2, ref(parent)), (3, msg((1, 4), (2, 2))), (5, 0))


class Raw(zipfile.ZipInfo):
    def _encodeFilenameFlags(self): return self.filename.encode("utf-8"), 0      # Keynote と同じく、 日本語の名を旗なしで書く


class Book:
    def __init__(self): self.n, self.slides = 100, []

    def new(self): self.n += 1; return self.n

    def slide(self, title, build, skip=False):
        o = []; s = self.new(); self.sid = s; t = self.text([(title, 0)], o); i = self.new(); o.append((i, ks.PLACEHOLDER, msg((1, msg((1, draw(s, 90, 80, 1700, 110)), (4, ref(t)))), (2, 2)))); kids = [i] + build(self, o)
        extra = [k for k in o if k[1] == -1]; o = [k for k in o if k[1] != -1]
        o.append((s, ks.SLIDE, msg(*[(7, ref(x)) for x in kids], *[(42, ref(x)) for x in kids]))); self.slides.append((s, o, skip)); assert not extra

    def text(self, paras, o, mark9=()):
        """[(文, 前の空き)] → 文の入れ物。 表は、 段落の書式 (5)・段落ごとの値 (6)・字の書式 (8)"""
        pos, five, six, full = 0, [], [], "\n".join(t for t, _ in paras)
        for t, b in paras:
            y = self.new(); o.append((y, 2022, msg((1, msg((2, b"p"))), (12, msg((21, float(b))))))); five.append((1, msg((1, pos), (2, ref(y))))); six.append((1, msg((1, pos), (2, 0), (3, 0)))); pos += ks.u16(t) + 1
        i = self.new(); o.append((i, ks.TEXT, msg((3, full.encode()), (5, msg(*five)), (6, msg(*six)), (8, msg((1, msg((1, 0))), (1, msg((1, ks.u16(full) - 1))))), (10, 1)))); return i

    def save(self, path, fmt=None):
        nodes, doc = [], []
        for s, _, skip in self.slides: i = self.new(); nodes.append(i); doc.append((i, ks.NODE, msg((2, ref(s)), (4, int(skip)), (21, 1))))
        doc.append((self.new(), 2, msg((3, msg(*[(2, ref(i)) for i in nodes]))))); pk = msg((1, self.n), *[(3, msg((1, s), (2, b"Slide"), (3, b"Slide-%d" % s))) for s, _, _ in self.slides], (4, msg((1, 9001), (3, "曲線.png".encode()))))
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Index/Document.iwa", iwa(doc)); z.writestr("Index/Metadata.iwa", iwa([(2, ks.PACKAGE, pk)])); z.writestr(Raw("Data/曲線-9001.png"), b"synthetic bytes")
            z.writestr("Metadata/Properties.plist", plistlib.dumps({"fileFormatVersion": fmt or sorted(ks.TESTED_FORMAT)[0]}))
            for s, o, _ in self.slides: z.writestr(f"Index/Slide-{s}.iwa", iwa(o))


def image(b, o, *g): i = b.new(); o.append((i, ks.IMAGE, msg((1, draw(b.sid, *g)), (11, ref(9001))))); return i
def plate(b, o, *g): i = b.new(); o.append((i, ks.SHAPE, msg((1, msg((1, draw(b.sid, *g))))))); return i
def frame(b, o, paras, *g): t = b.text(paras, o); i = b.new(); o.append((i, ks.PLACEHOLDER, msg((1, msg((1, draw(b.sid, *g)), (4, ref(t)))), (2, 3)))); return i
def group(b, o, x, y, w, h, kids): i = b.new(); o.append((i, ks.GROUP, msg((1, draw(b.sid, x, y, w, h)), *[(2, ref(k)) for k in kids]))); return i


TWO, BOX = [("first line", 47), ("second line", 47)], (90, 250, 900, 700)


def good(b, o):
    i = image(b, o, 0, 0, 400, 80); o.append((b.new(), ks.ATTACH, msg((1, ref(i)))))       # 行内の絵 (頁からは指さない)
    return [frame(b, o, [("first line", 47), (OBJ, 24), ("second line", 47)], *BOX), group(b, o, 1000, 300, 800, 600, [plate(b, o, 0, 0, 800, 600), image(b, o, 20, 20, 760, 560)])]


PAGES = [                                                                # (題, 頁, check の所見)
    ("good page", good, []),
    ("loose plate", lambda b, o: [plate(b, o, 1000, 300, 800, 600), image(b, o, 1020, 320, 760, 560)], ["A"]),
    ("floating formula", lambda b, o: [frame(b, o, TWO, *BOX), image(b, o, 200, 500, 400, 80)], ["B"]),
    ("gap as a spacer", lambda b, o: [frame(b, o, [("first line", 47), ("second line", 300)], *BOX)], ["C"]),
    ("gap on the first line only", lambda b, o: [frame(b, o, [("first line", 300), ("second line", 47)], *BOX)], []),
    ("blank lines as a spacer", lambda b, o: [frame(b, o, [("first line", 47), ("", 47), ("", 47), ("second line", 47)], *BOX)], ["C"]),
    ("blank lines before an inline object", lambda b, o: [frame(b, o, [("first line", 47), ("", 47), ("", 47), (OBJ, 47)], *BOX)], []),
    ("picture outside the frame", lambda b, o: [frame(b, o, TWO, *BOX), image(b, o, 1100, 300, 400, 80)], []),
    ("formula with a marker", lambda b, o: [frame(b, o, [("𝛾 and é first", 47), ("QFORMULA", 10), ("last line", 47)], *BOX), image(b, o, 300, 600, 400, 80)], ["B"]),
    ("animated plate", lambda b, o: animated(b, o), ["A"]),
    ("marker twice", lambda b, o: [frame(b, o, [("QFORMULA", 47), ("QFORMULA", 10)], *BOX), image(b, o, 1100, 300, 400, 80)], []),
]


def animated(b, o):
    p, i = plate(b, o, 1000, 300, 800, 600), image(b, o, 1020, 320, 760, 560); o.append((b.new(), 8, msg((1, ref(p)), (2, 1)))); return [p, i]


def edit(src, ops, dst): e = ks.Editor(src); p = e.plan(ops); ks.apply(e, p, dst, True)


def stops(why, fn):
    try: fn()
    except ks.Stop as x: assert why in str(x), (why, str(x)); print("OK 止まる:", str(x)[:80]); return
    raise AssertionError("止まらなかった: " + why)


if __name__ == "__main__":
    b = Book(); b.slide("skipped page", lambda b, o: [], skip=True)
    for t, f, _ in PAGES: b.slide(t, f)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d); src = d / "synthetic.key"; b.save(src); deck = ks.Deck(src); S = deck.slides(); no = {t: k + 2 for k, (t, _, _) in enumerate(PAGES)}
        assert [s["shown"] for s in S] == [None] + list(range(1, len(PAGES) + 1)), "飛ばす頁の番号"
        for s, (t, _, want) in zip(S[1:], PAGES):
            assert deck.title(s["id"]) == t; kinds = sorted({k for k, _ in ks.check(deck, s)}); print("OK" if kinds == want else "NG", t, kinds or "所見なし"); assert kinds == want, (t, kinds, want)

        import subprocess, sys
        run = lambda *a: subprocess.run([sys.executable, str(HERE / "keynote-structure.py"), "check", str(src), *a], capture_output=True, text=True)
        k = no["floating formula"]; r = [run("--page", str(k)), run("--page", "floating"), run("--page", "99"), run("--page", "no such title"), run("--page", str(no["good page"]))]
        assert [x.returncode for x in r] == [1, 1, 1, 1, 0] and all(f"B: {k}" in x.stdout and "1 頁を見た" in x.stdout for x in r[:2]) and all("当たる頁が無い" in x.stderr and "所見なし" not in x.stdout for x in r[2:4])
        print("OK check の --page は番号でも題でも指せて、 当たる頁が無ければ止まる")

        G, I = {"op": "group", "page": no["loose plate"], "items": [2, 3]}, {"op": "inline", "page": no["formula with a marker"], "image": "曲線.png", "marker": "QFORMULA"}; out = d / "out.key"
        before = src.read_bytes(); edit(src, [G, I], out); assert src.read_bytes() == before, "元の file が変わった"
        new = ks.Deck(out); N = new.slides(); g = [i for i in new.items(N[G["page"] - 1]["id"]) if i["type"] == ks.GROUP]; assert len(g) == 1 and [round(v) for v in g[0]["box"]] == [1000, 300, 800, 600]
        assert not ks.check(new, N[G["page"] - 1]) and not ks.check(new, N[I["page"] - 1]), "所見が残った"
        fr = next(i for i in new.items(N[I["page"] - 1]["id"]) if len(i["paras"]) == 3); assert [p for p, _ in fr["paras"]] == ["𝛾 and é first", OBJ, "last line"] and [round(s["前"]) for _, s in fr["paras"]] == [47, 10, 47], fr["paras"]
        a, c = zipfile.ZipFile(src), zipfile.ZipFile(out); touched = {f"Index/Slide-{S[x['page'] - 1]['id']}.iwa" for x in (G, I)} | {"Index/Metadata.iwa"}
        assert [(i.filename, i.flag_bits) for i in a.infolist()] == [(i.filename, i.flag_bits) for i in c.infolist()] and "曲線".encode() in out.read_bytes() and {n for n in a.namelist() if a.read(n) != c.read(n)} == touched
        print("OK グループと行内を書いて、 読み直して同じ。 触った部品 =", len(touched))

        e = ks.Editor(src); p = e.plan([G, I]); assert ks.compare(e.deck, new, p) == [] and ks.compare(e.deck, new, p[:1]) and ks.compare(e.deck, e.deck, p), "想定と違う構造を見つけられない"
        print("OK 想定と違う構造は、 比べで見つかる")
        stops("もうある file", lambda: edit(src, [G], out))
        stops("当たる物が 0 個", lambda: edit(src, [dict(I, image="none.png")], d / "x.key"))
        stops("1 つに決まらない", lambda: edit(src, [dict(I, marker="QNONE")], d / "x.key"))
        stops("1 つに決まらない", lambda: edit(src, [dict(I, page=no["marker twice"], image=3)], d / "x.key"))
        stops("アニメーション", lambda: edit(src, [dict(G, page=no["animated plate"])], d / "x.key"))
        stops("レイアウトの枠", lambda: edit(src, [dict(G, page=no["floating formula"])], d / "x.key"))
        stops("2 回使っている", lambda: edit(src, [G, G], d / "x.key"))
        b.save(d / "old.key", "1.0.0"); stops("試していない", lambda: edit(d / "old.key", [G], d / "x.key"))
        assert not (d / "x.key").exists(); print("全部の試しが通った")
