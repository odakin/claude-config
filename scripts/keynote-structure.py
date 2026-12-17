#!/usr/bin/env python3
"""Keynote の書類 (.key) の「論理のまとまり」 を調べ、 台紙と図をグループにし、 式の絵を本文の行内に入れる (画面の操作なし)。

  keynote-structure.py check  <書類.key> [--page 3 か 題の一部] [--outline]                    # ずれている頁を番号つきで出す (読むだけ)。 --outline = 全頁の題を、 一覧の入れ子の段だけ下げて並べる
  keynote-structure.py list   <書類.key> --page 3                                              # 頁の物に番号を付けて並べる (読むだけ)
  keynote-structure.py group  <書類.key> --page 3 --items 3,4,5        [--out 新.key --apply]  # 物を 1 つのグループに
  keynote-structure.py inline <書類.key> --page 5 --image eq.pdf --marker QFORMULA [--out 新.key --apply]   # 絵を、 本文の目印の語の所へ
  keynote-structure.py edit   <書類.key> --plan plan.json              [--out 新.key --apply]  # まとめて (下の形)

plan.json = [{"op": "group", "page": 3, "items": [3, 4, 5]}, {"op": "inline", "page": 5, "image": "eq.pdf", "marker": "QFORMULA"}]
頁の番号 = 一覧の番号 (飛ばす頁も数える)。 物の番号 = list が出す番号。 絵は file の名でも指せる。 番号は、 どれも元の書類のもの (操作の途中でずれない)。
--apply が無ければ、 何を変えるかを出すだけ。 --apply は必ず新しい file (--out) に書く。 元の書類は変えない。

--apply がすること: 元の写しを Keynote に裏で開かせて全頁の絵を控える → 写しの中身を書き換える → 裏で開かせて別名で保存 → 全頁の絵と構造を元と比べる → 合っていれば --out に置く。
グループにしただけの頁と触らない頁は、 絵が 1 画素でも違えば失敗。 失敗したら --out は作らず、 途中の file の場所を出して exit 1。 Keynote を前面に出さない。
止まるとき (書かない) = 試した版でない / Keynote に書類が開いている / --out がもうある / 目印や絵が 1 つに決まらない / 物にアニメーションなど別の部品が付いている / 文に知らない形の表がある。

check が見るもの:
  A 一緒に動く物がグループでない   = 字の無い図形 (白い台紙・囲みの四角) の上に、 図か字が別の物として載っている
  B 本文の枠の上に物が浮いている   = 2 段落以上の枠の中に、 行内でない図・式・字が重なっている
  C 空けて場所を作っている         = 段落の前の空きが --gap (既定 100 pt) を超える (枠の最初の段落は除く) / 空の段落が --blank (既定 2) 個以上続き、 その次が行内の物でない
  限界: 位置の重なりで見る。 わざと重ねた飾りも出る。 枠の外に並べただけの物 (行の横の絵など) は出ない。 まとまりの分け方の良し悪しは見ない。

書かないもの: 段落の段・一覧の段・書式 (書いた書類を開いて Keynote が落ちたことがある)。 使い方の手順 = conventions/keynote-slide-structure.md。"""
import argparse
import importlib.util
import json
import os
import plistlib
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location("keynote_iwa_text", Path(__file__).resolve().parent / "keynote-iwa-text.py")
_kit = importlib.util.module_from_spec(_spec); sys.modules[_spec.name] = _kit; _spec.loader.exec_module(_kit)
plain = _kit.decompress_iwa

TESTED_APP = {"15.2.1"}            # この道具の書き換えを試して通った Keynote の版
TESTED_FORMAT = {"26.1.0"}         # 同じく、 書類の形の版 (Metadata/Properties.plist の fileFormatVersion)
BUNDLE = "com.apple.Keynote"
NODE, SLIDE, PLACEHOLDER, TEXT, ATTACH, SHAPE, IMAGE, GROUP, CAPTION, PACKAGE = 4, 5, 7, 2001, 2003, 2011, 3005, 3008, 3097, 11006
OBJ = "￼"                     # 文の中で、 行内の物が占める 1 字


class Stop(Exception):
    """書かずに止まる"""


# ---- protobuf と iwa --------------------------------------------------------------------------
def varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1; r |= (c & 127) << s; s += 7
        if c < 128: return r, i


def vi(n):
    out = bytearray()
    while True:
        out.append((n & 127) | (128 if n > 127 else 0)); n >>= 7
        if not n: return bytes(out)


def fields(b):
    """部品 → [(項の番号, 種類, 値), …]。 知らない番号もそのまま"""
    i, out = 0, []
    while i < len(b):
        t, i = varint(b, i); f, w = t >> 3, t & 7
        if w == 0: v, i = varint(b, i)
        elif w in (1, 2, 5):
            n = {1: 8, 5: 4}.get(w)
            if n is None: n, i = varint(b, i)
            v = b[i:i + n]; i += n
            if len(v) != n: raise ValueError("短い")
        else: raise ValueError("protobuf でない")
        out.append((f, w, v))
    return out


def pack(fs):
    return b"".join(vi(f << 3 | w) + (vi(v) if w == 0 else (vi(len(v)) + v if w == 2 else v)) for f, w, v in fs)


def get(b, f): return [v for a, _, v in fields(b) if a == f]
def number(v): return struct.unpack("<f", v)[0]
def xy(a, b): return pack([(1, 5, struct.pack("<f", a)), (2, 5, struct.pack("<f", b))])
def ref(i): return pack([(1, 0, i)])


def target(v):
    """別の部品への参照 → 番号 (参照でなければ None)"""
    try: return get(v, 1)[0] if isinstance(v, bytes) and v[:1] == b"\x08" and len(v) < 12 else None
    except (ValueError, IndexError): return None


def targets(b, depth=0):
    try: fs = fields(b)
    except (ValueError, IndexError): return []
    out = []
    for _, w, v in fs:
        if w == 2:
            r = target(v)
            if r is not None: out.append(r)
            elif depth < 3 and len(v) > 3: out += targets(v, depth + 1)
    return out


def numbers(b):
    i, o = 0, []
    while i < len(b): v, i = varint(b, i); o.append(v)
    return o


def squeeze(b):
    """iwa の枠 (64 KB ごと) に入れる。 snappy の、 圧縮しない字の列で書く"""
    out = b""
    for k in range(0, len(b), 65536):
        c = b[k:k + 65536]; n = len(c) - 1
        t = bytes([n << 2]) if n < 60 else bytes([60 << 2, n]) if n < 256 else bytes([61 << 2]) + n.to_bytes(2, "little"); s = vi(len(c)) + t + c
        out += b"\0" + len(s).to_bytes(3, "little") + s
    return out


class Part:
    """.iwa 1 つ = [番号, 頭 (項の列), [中身, …]] の列"""
    def __init__(self, raw):
        b, i, self.objs = plain(raw), 0, []
        while i < len(b):
            n, i = varint(b, i); h = b[i:i + n]; i += n; body = []
            for k in get(h, 2): z = (get(k, 3) or [0])[0]; body.append(b[i:i + z]); i += z
            self.objs.append([get(h, 1)[0], fields(h), body])
        if self.bytes() != b: raise Stop("読んで書き戻すと元と違う部品がある")

    def bytes(self):
        out = []
        for _, h, body in self.objs:
            k, fs = 0, []
            for a, w, v in h:
                if a == 2 and w == 2: v = pack([(p, q, len(body[k]) if p == 3 else r) for p, q, r in fields(v)]); k += 1      # 中身の長さ
                fs.append((a, w, v))
            e = pack(fs); out += [vi(len(e)), e, *body]
        return b"".join(out)

    def __getitem__(self, i): return next(o for o in self.objs if o[0] == i)
    def type(self, i): return kind(self[i][1])


def kind(head): return get(next(v for a, w, v in head if a == 2), 1)[0]


def box(b):
    """絵・図形・字の箱の [x, y, 幅, 高さ] (グループの中の物は、 グループの左上から)"""
    for _ in range(5):
        try: fs = fields(b)
        except (ValueError, IndexError): return None
        if [f for f, _, _ in fs][:2] == [1, 2] and isinstance(fs[0][2], bytes) and len(fs[0][2]) == 10 and len(fs[1][2]) == 10:
            return [number(x[2]) for x in fields(fs[0][2]) + fields(fs[1][2])]
        g = [v for a, w, v in fs if a == 1 and w == 2]
        if not g: return None
        b = g[0]
    return None


# ---- 読む ------------------------------------------------------------------------------------
class Deck:
    def __init__(self, path):
        self.path = Path(path); z = zipfile.ZipFile(path); self.obj, self.where, self.names = {}, {}, {}
        for n in z.namelist():
            if n.endswith(".iwa") and not n.startswith("Index/Tables"):
                for i, h, body in Part(z.read(n)).objs:
                    if body: self.obj[i] = (kind(h), body[0]); self.where[i] = n
        for t, b in self.obj.values():
            if t == PACKAGE:
                for v in get(b, 4):
                    nm = [x for x in get(v, 3) if x]; self.names[get(v, 1)[0]] = nm[0].decode() if nm else ""
        self._style = {}

    def slides(self):
        nodes = {i: b for i, (t, b) in self.obj.items() if t == NODE}; best = []

        def walk(b, d=0):
            nonlocal best
            try: fs = fields(b)
            except (ValueError, IndexError): return
            seq = [r for r in (target(v) for _, w, v in fs if w == 2) if r in nodes]
            if len(seq) > len(best): best = seq
            if d < 4:
                for _, w, v in fs:
                    if w == 2 and len(v) > 12: walk(v, d + 1)

        for t, b in self.obj.values():
            if t in (2, 3): walk(b)
        shown, out = 0, []
        for k, x in enumerate(best, 1):
            f = {a: v for a, w, v in fields(nodes[x]) if w == 0}; skip = f.get(4) == 1; shown += not skip
            sid = next((r for r in (target(v) for _, w, v in fields(nodes[x]) if w == 2) if self.obj.get(r, (0,))[0] == SLIDE), None)
            out.append({"no": k, "shown": None if skip else shown, "level": f.get(21, 1), "id": sid})
        return out

    def style(self, sid):
        """段落の書式 → {"前": 段落の前の空き, "行間": (種類, 値)} (親の書式から受け継ぐ)。 行間の種類 2 = 固定の値"""
        if sid in self._style: return self._style[sid]
        out, seen, cur = {}, set(), sid
        while cur in self.obj and cur not in seen:
            seen.add(cur); b = self.obj[cur][1]; sup = get(b, 1); pp = [v for v in get(b, 12) if isinstance(v, bytes)]
            for a, w, v in (fields(pp[0]) if pp and pp[0] else []):
                if a == 21 and w == 5: out.setdefault("前", number(v))
                if a == 13 and w == 2: out.setdefault("行間", ((get(v, 1) or [0])[0], number((get(v, 2) or [struct.pack("<f", 1)])[0])))
            par = get(sup[0], 3) if sup and isinstance(sup[0], bytes) else []; cur = target(par[0]) if par else None
        self._style[sid] = out; return out

    def paragraphs(self, b):
        """文の入れ物 → [(文, 段落の書式), …]"""
        t = b"".join(get(b, 3)).decode(); runs = []
        for v in get(b, 5):
            for e in get(v, 1): r, p = get(e, 2), get(e, 1); runs.append((p[0] if p else 0, target(r[0]) if r else None))
        pos, out = 0, []
        for line in t.split("\n"):
            s = [x for a, x in runs if a <= pos and x]; out.append((line.replace(" ", " "), self.style(s[-1]) if s else {})); pos += u16(line) + 1
        return out

    def inline(self): return {target(get(b, 1)[0]) for t, b in self.obj.values() if t == ATTACH and get(b, 1)}

    def items(self, sid):
        """頁の物 (グループの中も) = [{"id", "type", "box" (頁の左上から), "group", "paras", "title", "name", "no" (頁に直に載る物の番号)}]"""
        inl, out, done, top = self.inline(), [], set(), 0

        def add(i, dx, dy, group):
            nonlocal top
            if i in done or i in inl or i not in self.obj: return
            t, b = self.obj[i]; g = box(b)
            if g is None or t in (TEXT, SLIDE, NODE): return
            done.add(i); it = {"id": i, "type": t, "box": [g[0] + dx, g[1] + dy, g[2], g[3]], "group": group, "paras": [], "title": False, "name": "", "no": None}
            if group is None: top += 1; it["no"] = top
            if t == IMAGE: r = [target(v) for v in get(b, 11) if isinstance(v, bytes)]; it["name"] = self.names.get(r[0], "") if r else ""
            if t == GROUP:
                for v in get(b, 2):
                    if target(v) is not None: add(target(v), it["box"][0], it["box"][1], i)
            elif t in (PLACEHOLDER, SHAPE):
                st = [r for r in targets(b) if self.obj.get(r, (0,))[0] == TEXT]
                if st: it["paras"] = self.paragraphs(self.obj[st[0]][1])
                it["title"] = t == PLACEHOLDER and 2 in [v for a, w, v in fields(b) if a == 2 and w == 0]
            out.append(it)

        b = self.obj[sid][1]; order = [target(v) for v in get(b, 7) if isinstance(v, bytes)]
        for r in dict.fromkeys(order or targets(b)): add(r, 0, 0, None)
        return out

    def title(self, sid):
        its = self.items(sid); return next((text(i) for i in its if i["title"] and text(i)), "") or next((text(i) for i in its if text(i)), "(題なし)")


def u16(t): return len(t.encode("utf-16-le")) // 2
def text(it): return " / ".join(p.strip() for p, _ in it["paras"] if p.strip(OBJ + " "))
def inside(p, b): return b[0] <= p[0] <= b[0] + b[2] and b[1] <= p[1] <= b[1] + b[3]
def center(b): return (b[0] + b[2] / 2, b[1] + b[3] / 2) if b[2] and b[3] else (b[0] + 1, b[1] + 1)          # 大きさが入っていない字の箱は、 左上で見る


def name(it):
    s = text(it); return f"「{s[:36]}」" if s else {GROUP: "グループ", SHAPE: "図形"}.get(it["type"], "図") + (f" {it['name']}" if it["name"] else "")


def check(deck, slide, gap=100, blank=2):
    its = [i for i in deck.items(slide["id"]) if not i["title"]]; bad = []
    real = [i for i in its if i["type"] != GROUP and (text(i) or not i["paras"] or i["type"] == SHAPE)]
    bare = [i for i in real if i["type"] == SHAPE and not text(i) and i["box"][2] * i["box"][3] > 0]
    for s in bare:                                                                               # A
        on = [i for i in real if i is not s and i not in bare and inside(center(i["box"]), s["box"]) and i["box"][2] * i["box"][3] <= 1.2 * s["box"][2] * s["box"][3]]
        out = [i for i in on if s["group"] is None or i["group"] != s["group"]]
        if out: bad.append(("A", "グループでない: 台紙か囲みの四角と、 その上の " + "・".join(name(i) for i in out)))
    for f in [i for i in real if len([1 for p, _ in i["paras"] if p.strip()]) >= 2 and i["box"][2] * i["box"][3] > 0]:      # B
        over = [i for i in its if i is not f and i["group"] is None and i["id"] != f["group"] and (i["type"] == GROUP or i in real)
                and inside(center(i["box"]), f["box"]) and i["box"][2] * i["box"][3] < f["box"][2] * f["box"][3]]                # 枠より大きい物は背景とみなす
        if over: bad.append(("B", f"本文の枠 {name(f)} の上に浮いている: " + "・".join(name(i) for i in over)))
    for f in real:                                                                               # C
        n = 0
        for k, (p, st) in enumerate(f["paras"]):
            if k and st.get("前", 0) > gap and p.strip(): bad.append(("C", f"段落の前を {st['前']:.0f} pt 空けている: 「{p.strip()[:36]}」"))
            if not p.strip(): n += 1; continue
            if n >= blank and OBJ not in p: bad.append(("C", f"空の段落が {n} 個: 「{p.strip()[:36]}」 の前"))
            n = 0
    return bad


# ---- 書き換える ------------------------------------------------------------------------------
def edit(b, path, fn):
    """項の番号の道 path の、 はじめの項の中身に fn を当てる"""
    fs = fields(b)
    for k, (a, w, v) in enumerate(fs):
        if a == path[0]: fs[k] = (a, w, fn(v) if len(path) == 1 else edit(v, path[1:], fn)); return pack(fs)
    raise Stop(f"部品の形が見込みと違う (項 {path})")


def drawable(b):
    """絵・図形の中の、 位置と親の入った部品への道"""
    p = []
    while len(p) < 5:
        g = fields(b)[0]
        if g[0] != 1 or g[1] != 2: break
        q = fields(g[2])
        if [x[0] for x in q][:2] == [1, 2] and isinstance(q[0][2], bytes) and len(q[0][2]) == 10: return p
        p.append(1); b = g[2]
    raise Stop("物の位置の入れ方が見込みと違う")


def relist(h, drop, add):
    """頭にある「指している部品の番号」 の列から drop を除き、 add を足す"""
    out = []
    for a, w, v in h:
        if a == 2:
            fs = fields(v); k = next((i for i, x in enumerate(fs) if x[0] == 5 and x[1] == 2), None)
            L = [x for x in (numbers(fs[k][2]) if k is not None else []) if x not in drop] + add; row = (5, 2, b"".join(vi(x) for x in L))
            if k is None: fs.append(row)
            else: fs[k] = row
            v = pack(fs)
        out.append((a, w, v))
    return out


def head(i, ty, refs, paths=()):
    """新しい部品の頭。 2 = 部品を書いた版、 4 = 説明の枠 (12・13) の扱い。 どれも、 合成の書類で Keynote が書いた形"""
    fs = [(1, 0, ty), (2, 2, bytes([1, 0, 5])), (3, 0, 0)] + [(4, 2, pack([(1, 2, pack([(1, 2, bytes(p))])), (3, 0, 1)])) for p in paths]
    return [(1, 0, i), (2, 2, pack(fs + ([(5, 2, b"".join(vi(x) for x in refs))] if refs else [])))]


def is_table(v):
    """文の属性の表 = [{1: 文字の番号, …}, …] の形か"""
    try:
        fs = fields(v); return bool(fs) and all(a == 1 and w == 2 for a, w, _ in fs) and all(fields(e)[0][:2] == (1, 0) for _, _, e in fs)
    except (ValueError, IndexError): return False


class SameName(zipfile.ZipInfo):
    """zip の中の名を、 元のバイト列と旗のまま書く (Keynote は日本語の名を utf-8 の旗を立てずに書く。 Python に任せると名が変わり、 その絵が消える)"""
    def _encodeFilenameFlags(self): return self.rawname, self.rawflag


class Editor:
    def __init__(self, path):
        self.path, self.deck, self.parts = Path(path), Deck(path), {}; self.zip = zipfile.ZipFile(path); self.pages = {s["no"]: s for s in self.deck.slides()}
        fmt = plistlib.loads(self.zip.read("Metadata/Properties.plist")).get("fileFormatVersion")
        if fmt not in TESTED_FORMAT: raise Stop(f"書類の形の版 {fmt} は試していない (試した版 = {', '.join(sorted(TESTED_FORMAT))})")
        self.meta = self.part("Index/Metadata.iwa"); self.info = next(o for o in self.meta.objs if kind(o[1]) == PACKAGE); self.last = get(self.info[2][0], 1)[0]; self.new = {}

    def part(self, n):
        if n not in self.parts: self.parts[n] = Part(self.zip.read(n))
        return self.parts[n]

    def page(self, no):
        if no not in self.pages: raise Stop(f"{no} 頁は無い (全 {len(self.pages)} 頁)")
        return self.pages[no]

    def pick(self, no, want):
        """頁 no の、 番号か file の名で指した、 頁に直に載る物"""
        its = [i for i in self.deck.items(self.page(no)["id"]) if i["group"] is None]
        hit = [i for i in its if i["no"] == want] if isinstance(want, int) or str(want).isdigit() and (want := int(want)) else [i for i in its if i["name"] == want]
        if len(hit) != 1: raise Stop(f"{no} 頁で「{want}」 に当たる物が {len(hit)} 個 (list で番号を見る)")
        return hit[0]

    def plan(self, ops):
        """操作の相手を、 元の書類の番号で先に全部決める → [(操作, 頁, 物の列か (絵, 文の番号)), …]"""
        out, used = [], set()
        for o in ops:
            no = o["page"]
            if o["op"] == "group":
                its = [self.pick(no, w) for w in o["items"]]
                if len({i["id"] for i in its}) < 2: raise Stop(f"{no} 頁: グループにする物が 2 つ以上要る")
                if any(i["title"] or i["type"] == PLACEHOLDER for i in its): raise Stop(f"{no} 頁: 題と本文の枠 (レイアウトの枠) はグループに入れられない")
            elif o["op"] == "inline":
                im = self.pick(no, o["image"]); its = [im]
                if im["type"] != IMAGE: raise Stop(f"{no} 頁: {name(im)} は絵でない")
                o["text"] = self.marker(no, o["marker"])
            else: raise Stop(f"知らない操作: {o['op']}")
            self.alone(no, its)
            if used & {i["id"] for i in its}: raise Stop(f"{no} 頁: 同じ物を 2 回使っている")
            used |= {i["id"] for i in its}; out.append((o, self.page(no), its))
        return out

    def alone(self, no, its):
        """物を指している別の部品 (アニメーションなど) があれば止まる"""
        sid = self.page(no)["id"]; ids = {i["id"] for i in its}
        for o in self.part(self.deck.where[sid]).objs:
            if o[0] == sid or o[0] in ids or not o[2] or kind(o[1]) in (TEXT, CAPTION): continue
            par = box(o[2][0]) is not None                                # 絵の切り抜きの枠など、 物の中の部品 (親として指すだけ)
            if ids & set(targets(o[2][0])) and not par: raise Stop(f"{no} 頁: 物に別の部品 (種類 {kind(o[1])}、 アニメーションなど) が付いている。 Keynote で外してから")

    def marker(self, no, mark):
        sid = self.page(no)["id"]; part = self.part(self.deck.where[sid]); hit = [o for o in part.objs if kind(o[1]) == TEXT and mark in b"".join(get(o[2][0], 3)).decode()]
        if len(hit) != 1 or b"".join(get(hit[0][2][0], 3)).decode().count(mark) != 1: raise Stop(f"{no} 頁: 目印「{mark}」 が 1 つに決まらない")
        return hit[0][0]

    def fresh(self, sid, listed):
        self.last += 1
        if listed: self.new.setdefault(sid, []).append(self.last)
        return self.last

    def unlist(self, sl, ids, put=None):
        """頁の物の一覧 (7・42) から ids を外し、 put があれば、 いちばん上だった所に置く"""
        out = []
        for a, w, v in fields(sl[2][0]):
            if a in (7, 42) and w == 2 and target(v) in ids:
                if put and target(v) == ids[-1]: out.append((a, w, ref(put)))
            else: out.append((a, w, v))
        sl[2][0] = pack(out); sl[1] = relist(sl[1], ids, [put] if put else [])

    def group(self, slide, its, sizes):
        sid = slide["id"]; part = self.part(self.deck.where[sid]); b = {i["id"]: list(i["box"]) for i in its}
        for i in its:
            if not (b[i["id"]][2] and b[i["id"]][3]):
                if i["id"] not in sizes: raise Stop(f"{slide['no']} 頁: {name(i)} の大きさが file に無い (Keynote に聞く必要がある)")
                b[i["id"]][2:] = sizes[i["id"]]
        order = [target(v) for v in get(part[sid][2][0], 7)]; ids = sorted(b, key=order.index)                         # 重なりの順のまま
        x0, y0 = min(v[0] for v in b.values()), min(v[1] for v in b.values()); w, h = max(v[0] + v[2] for v in b.values()) - x0, max(v[1] + v[3] for v in b.values()) - y0
        g, c1, c2 = (self.fresh(sid, True) for _ in range(3))
        for i in ids:                                                    # 中の物: 位置はグループの左上から、 親はグループ
            o = part[i]; p = drawable(o[2][0]); o[2][0] = edit(edit(o[2][0], p + [1, 1], lambda v: xy(b[i][0] - x0, b[i][1] - y0)), p + [2], lambda v: ref(g))
        wrap = pack([(1, 0, 4), (2, 0, 2), (3, 0, 1), (4, 5, struct.pack("<f", 12)), (5, 5, struct.pack("<f", 0.5)), (6, 0, 0)])
        geo = pack([(1, 2, xy(x0, y0)), (2, 2, xy(w, h)), (3, 0, 3), (4, 5, struct.pack("<f", 0))])
        body = pack([(1, 2, pack([(1, 2, geo), (2, 2, ref(sid)), (3, 2, wrap), (5, 0, 0), (7, 0, 1), (10, 2, ref(c1)), (11, 2, ref(c2)), (12, 0, 0), (13, 0, 0)]))] + [(2, 2, ref(i)) for i in ids])
        part.objs += [[g, head(g, GROUP, [c2, c1] + ids, ([1, 12], [1, 13])), [body]], [c1, head(c1, CAPTION, []), [b""]], [c2, head(c2, CAPTION, []), [b""]]]
        self.unlist(part[sid], ids, g)

    def inline(self, slide, im, sid_text, mark):
        sid = slide["id"]; part = self.part(self.deck.where[sid]); st = part[sid_text]; fs = fields(st[2][0]); t = b"".join(v for a, w, v in fs if a == 3).decode()
        if sum(a == 3 for a, _, _ in fs) != 1 or t.count(mark) != 1: raise Stop("文の入れ物の形が見込みと違う")
        at, cut = u16(t[:t.index(mark)]), u16(mark) - 1; a0 = self.fresh(sid, False); row = (1, 2, pack([(1, 0, at), (2, 2, ref(a0))])); out, placed = [], False
        for a, w, v in fs:
            if a == 3: v = t.replace(mark, OBJ).encode()
            elif a > 3 and w == 2 and v:
                if not is_table(v): raise Stop(f"文に知らない形の表がある (項 {a})")
                rows = []
                for _, _, e in fields(v):                                # 目印より後ろの文字の番号を、 短くなった分だけ前へ
                    q = fields(e); p = q[0][2]
                    if at < p <= at + cut: raise Stop("目印の語の途中に書式の切れ目がある (語をひと続きの書式で打ち直す)")
                    rows.append((1, 2, pack([(1, 0, p - cut if p > at else p)] + q[1:])))
                if a == 9: rows = sorted(rows + [row], key=lambda r: get(r[2], 1)[0]); placed = True
                v = pack(rows)
            if a > 9 and not placed: out.append((9, 2, pack([row]))); placed = True
            out.append((a, w, v))
        if not placed: out.append((9, 2, pack([row])))
        st[2][0] = pack(out); st[1] = relist(st[1], [], [a0]); o = part[im["id"]]; p = drawable(o[2][0])
        o[2][0] = edit(edit(o[2][0], p + [2], lambda v: ref(sid_text)), p + [3], lambda v: pack([(1, 0, 0)] + [x for x in fields(v) if x[0] != 1]))      # 絵: 親を文に、 回り込みを行内に
        zero = struct.pack("<f", 0); part.objs.append([a0, head(a0, ATTACH, [im["id"]]), [pack([(1, 2, ref(im["id"])), (2, 0, 0), (3, 5, zero), (4, 0, 0), (5, 5, zero)])]]); self.unlist(part[sid], [im["id"]])

    def save(self, dst):
        """写しに、 変えた部品だけを書く。 ほかの file は 1 バイトも変わらない (書いた後に確かめる)"""
        rnd = random.SystemRandom(); fs = []
        for a, w, v in fields(self.info[2][0]):                          # 目録: 使った最後の番号と、 頁ごとの新しい部品
            if a == 1: v = self.last
            if a == 3 and w == 2:
                for i in self.new.get(get(v, 1)[0], []): v = pack(fields(v) + [(11, 2, pack([(1, 0, i), (2, 2, pack([(1, 0, rnd.getrandbits(64)), (2, 0, rnd.getrandbits(64))]))]))])
            fs.append((a, w, v))
        self.info[2][0] = pack(fs); changed = {}
        for n, p in self.parts.items():
            b = p.bytes()
            if b != plain(self.zip.read(n)): changed[n] = squeeze(b)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_STORED) as z:
            for i in self.zip.infolist():
                k = SameName(i.filename, i.date_time); k.rawflag, k.rawname = i.flag_bits, i.filename.encode("utf-8" if i.flag_bits & 0x800 else "cp437"); k.external_attr = i.external_attr; z.writestr(k, changed.get(i.filename) or self.zip.read(i.filename))
        with zipfile.ZipFile(dst) as z:
            if z.namelist() != self.zip.namelist() or any(z.read(n) != self.zip.read(n) for n in z.namelist() if n not in changed): raise Stop("触らないはずの中身が変わった")
        return sorted(changed)


# ---- 比べる ------------------------------------------------------------------------------------
def shape_of(deck, s):
    """頁の物の、 番号によらない姿 = [(種類, 位置, グループの中か, 段落の文), …]"""
    return sorted((i["type"], tuple(round(v) for v in i["box"][:2]), i["group"] is not None, tuple(p for p, _ in i["paras"])) for i in deck.items(s["id"]))


def compare(a, b, plan):
    """元の書類 a と新しい書類 b の構造を比べる → 想定と違う所の列"""
    bad, sa, sb = [], a.slides(), b.slides()
    if [(s["level"], s["shown"]) for s in sa] != [(s["level"], s["shown"]) for s in sb]: return ["頁数か、 入れ子か、 飛ばす設定が変わった"]
    for s, t in zip(sa, sb):
        ops = [(o, its) for o, p, its in plan if p["no"] == s["no"]]; x, y = shape_of(a, s), shape_of(b, t); ga, gb = [[i for i in d.items(p["id"]) if i["type"] == GROUP] for d, p in ((a, s), (b, t))]
        marks = [o["marker"] for o, _ in ops if o["op"] == "inline"]; moved = {i["id"] for o, its in ops for i in its}; pics = [its[0] for o, its in ops if o["op"] == "inline"]

        def swap(p):
            for k in marks: p = p.replace(k, OBJ)
            return p
        want = sorted((i["type"], tuple(round(v) for v in i["box"][:2]), i["group"] is not None or i["id"] in moved, tuple(swap(p) for p, _ in i["paras"])) for i in a.items(s["id"]) if i["id"] not in {p["id"] for p in pics})
        got = list(y)
        for o, its in ops:                                               # 新しいグループは、 中の物の左上にあるはず
            if o["op"] == "group": want.append((GROUP, (round(min(i["box"][0] for i in its)), round(min(i["box"][1] for i in its))), False, ()))
        near = lambda p, q: p[0] == q[0] and p[2:] == q[2:] and all(abs(u - v) <= 1 for u, v in zip(p[1], q[1]))
        for p in want:
            k = next((q for q in got if near(p, q)), None)
            if k is None: bad.append(f"{s['no']} 頁: 想定した物が無い: {p}")
            else: got.remove(k)
        bad += [f"{s['no']} 頁: 想定にない物: {q}" for q in got]
        if len(gb) - len(ga) != sum(o["op"] == "group" for o, _ in ops): bad.append(f"{s['no']} 頁: グループの数が想定と違う")
    return bad


# ---- Keynote (裏だけ) ---------------------------------------------------------------------------
def osa(s, tell=True, wait=180):
    r = subprocess.run(["osascript", "-e", f'tell application id "{BUNDLE}"\n{s}\nend tell' if tell else s], capture_output=True, text=True, timeout=wait)
    if r.returncode: raise Stop("Keynote が答えない: " + r.stderr.strip()[-300:])
    return r.stdout.rstrip("\n")


class Keynote:
    def __enter__(self):
        app = osa(f'POSIX path of (path to application id "{BUNDLE}")', False); ver = plistlib.loads((Path(app) / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
        if ver not in TESTED_APP: raise Stop(f"Keynote の版 {ver} は試していない (試した版 = {', '.join(sorted(TESTED_APP))})")
        self.was = osa(f'application id "{BUNDLE}" is running', False) == "true"; self.front = osa("POSIX path of (path to frontmost application)", False); self.app = app; self.mine = []
        if self.was and osa("return name of documents"): raise Stop("Keynote に書類が開いている。 閉じてもらってから: " + osa("return name of documents"))
        return self

    def open(self, p):
        self.mine.append(p.name); subprocess.run(["open", "-g", "-b", BUNDLE, str(p)], check=True)
        for _ in range(120):
            if p.name in osa("return name of documents"): return
            time.sleep(0.5)
        raise Stop(f"Keynote が開かない: {p.name}")

    def pictures(self, p, d):
        d.mkdir(); osa(f'export (first document whose name is "{p.name}") to POSIX file "{d}" as slide images with properties {{image format:PNG, skipped slides:true}}'); return sorted(d.glob("*.png"))

    def save_as(self, p, q): osa(f'save (first document whose name is "{p.name}") in POSIX file "{q}"')
    def close(self, p): osa(f'close (first document whose name is "{p.name}") saving no'); self.mine.remove(p.name)

    def sizes(self, p, no):
        """頁の物の [種類, 左上, 大きさ] (文に合わせて伸びる字の箱は、 大きさが file に無いので Keynote に聞く)"""
        r = osa(f'''set o to ""
repeat with t in iWork items of slide {no} of (first document whose name is "{p.name}")
set q to position of t
set o to o & (item 1 of q) & " " & (item 2 of q) & " " & (width of t) & " " & (height of t) & linefeed
end repeat
return o'''); return [[float(v) for v in l.split()] for l in r.splitlines() if l.strip()]

    def __exit__(self, *e):
        try:
            for n in list(self.mine): osa(f'if exists (first document whose name is "{n}") then close (first document whose name is "{n}") saving no')
            if not self.was: osa("if (count of documents) is 0 then quit")
            if osa("POSIX path of (path to frontmost application)", False) == self.app != self.front: subprocess.run(["open", "-a", self.front])
        except Exception as x: print("片づけに失敗:", x, file=sys.stderr)


def apply(ed, plan, out, offline):
    if out is None: raise Stop("--apply には --out (新しい file) が要る")
    out = Path(out).expanduser().resolve()
    if out.exists(): raise Stop(f"もうある file には書かない: {out}")
    if offline:                                                          # 試験用: Keynote に開かせない = 使う前に必ず Keynote に保存し直させる
        work(ed, plan, {}); n = ed.save(out); bad = compare(ed.deck, Deck(out), plan)
        if bad: raise Stop("書いた後の構造が想定と違う: " + " / ".join(bad[:5]))
        print("⚠️ --offline: Keynote で確かめていない file =", out, "変えた部品", n); return
    from PIL import Image, ImageChops
    tmp = Path(tempfile.mkdtemp(prefix="keynote-structure-", dir="/private/tmp")); a, b, c = (tmp / f"{tmp.name}-{k}.key" for k in ("before", "after", "saved")); shutil.copy(ed.path, a)
    with Keynote() as k:
        k.open(a); before = k.pictures(a, tmp / "before"); sizes = {}
        for o, p, its in plan:
            for i in (its if o["op"] == "group" else []):
                if i["box"][2] and i["box"][3]: continue
                hit = [q for q in k.sizes(a, p["no"]) if abs(q[0] - i["box"][0]) <= 1.5 and abs(q[1] - i["box"][1]) <= 1.5 and q[2] and q[3]]
                if len(hit) != 1: raise Stop(f"{p['no']} 頁: {name(i)} の大きさが決まらない")
                sizes[i["id"]] = hit[0][2:]
        k.close(a); work(ed, plan, sizes); ed.save(b); bad = compare(ed.deck, Deck(b), plan)
        if bad: raise Stop("書いた後の構造が想定と違う: " + " / ".join(bad[:5]))
        k.open(b); k.save_as(b, c); after = k.pictures(b, tmp / "after"); k.close(b)
    bad = compare(ed.deck, Deck(c), plan); free = {p["no"] for o, p, _ in plan if o["op"] == "inline"}; seen = [s for s in ed.deck.slides() if s["shown"]]; moved = []
    if not len(before) == len(after) == len(seen): bad.append(f"書き出した絵の数が違う: {len(before)} → {len(after)} (見える頁 {len(seen)})")
    for s, x, y in zip(seen, before, after):
        with Image.open(x) as p, Image.open(y) as q: d = ImageChops.difference(p.convert("RGB"), q.convert("RGB")).getbbox() if p.size == q.size else "大きさ"
        if d: (moved if s["no"] in free else bad).append(f"{s['no']} 頁の絵が違う {d}")
    if bad: raise Stop("確かめで外れた:\n  " + "\n  ".join(bad) + f"\n途中の file = {tmp}")
    shutil.copy(c, out); shutil.rmtree(tmp / "before"); [x.unlink() for x in (a, b, c)]; hidden = sorted({p["no"] for _, p, _ in plan if not p["shown"]})
    print(f"書いた: {out}\n見える {len(seen)} 頁の絵: 行内に入れた頁で変わったもの = {moved or 'なし'}、 ほかは全部同じ" + (f"\n⚠️ 飛ばす頁は絵で確かめていない: {hidden}" if hidden else "") + f"\n行内に入れた頁は絵を目で見る = {tmp / 'after'}")


def work(ed, plan, sizes):
    for o, p, its in plan:
        if o["op"] == "group": ed.group(p, its, sizes)
        else: ed.inline(p, its[0], o["text"], o["marker"])


def tell(ed, plan):
    for o, p, its in plan:
        t = ed.deck.title(p["id"])[:40]
        if o["op"] == "group": print(f"{p['no']} 頁 ({t}): 1 つのグループに = " + "・".join(f"{i['no']} {name(i)}" for i in its) + ("  (字の大きさは --apply のとき Keynote に聞く)" if any(not i["box"][3] for i in its) else ""))
        else:
            print(f"{p['no']} 頁 ({t}): {its[0]['no']} {name(its[0])} を、 目印「{o['marker']}」 の所へ行内に"); st = next((s for i in ed.deck.items(p["id"]) for q, s in i["paras"] if o["marker"] in q), {}); sp = st.get("行間", (0, 1))
            if sp[0] in (2, 3) and sp[1] < its[0]["box"][3]: print(f"  ⚠️ この段落の行間は固定の {sp[1]:.0f} pt で、 高さ {its[0]['box'][3]:.0f} pt の絵が上の行に重なる。 行間が倍率の段落に目印を置く")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("key"); p.add_argument("--page", help="一覧の番号か、 題の一部"); p.add_argument("--outline", action="store_true"); p.add_argument("--gap", type=float, default=100); p.add_argument("--blank", type=int, default=2)
    p = sub.add_parser("list"); p.add_argument("key"); p.add_argument("--page", type=int, required=True)
    for n in ("group", "inline", "edit"):
        p = sub.add_parser(n); p.add_argument("key"); p.add_argument("--out"); p.add_argument("--apply", action="store_true"); p.add_argument("--offline", action="store_true", help="試験用。 Keynote に開かせずに書くだけ")
        if n == "edit": p.add_argument("--plan", required=True); continue
        p.add_argument("--page", type=int, required=True)
        if n == "group": p.add_argument("--items", required=True, help="list の番号 (, 区切り)")
        else: p.add_argument("--image", required=True, help="list の番号か、 絵の file の名"); p.add_argument("--marker", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "check":
            deck = Deck(a.key); hit = {}; S = deck.slides(); n = 0
            for s in S:
                t = deck.title(s["id"])
                if a.page and (s["no"] != int(a.page) if a.page.isdigit() else a.page not in t): continue
                n += 1
                bad = check(deck, s, a.gap, a.blank)
                if bad or a.outline: print(f"{s['no']:3d}{'' if s['shown'] else ' (飛ばす)'} {'    ' * (s['level'] - 1) if a.outline else ''}{t[:60]}")
                for k, x in bad: print(f"      {k} {x}"); hit.setdefault(k, []).append(s["no"])
            if not n: raise Stop(f"「{a.page}」 に当たる頁が無い (全 {len(S)} 頁。 一覧の番号か、 題の一部で指す)")
            print(f"全 {len(S)} 頁のうち {n} 頁を見た。 " + (" / ".join(f"{k}: {', '.join(map(str, dict.fromkeys(v)))}" for k, v in sorted(hit.items())) or "所見なし")); return 1 if hit else 0
        if a.cmd == "list":
            deck = Deck(a.key); s = next((s for s in deck.slides() if s["no"] == a.page), None)
            if not s: raise Stop(f"{a.page} 頁は無い")
            print(f"{s['no']} 頁 {deck.title(s['id'])[:60]}"); its = deck.items(s["id"])
            for i in [i for i in its if i["group"] is None]:
                x, y, w, h = i["box"]; print(f"  {i['no']:2d} {'題' if i['title'] else '枠' if i['type'] == PLACEHOLDER else {SHAPE: '図形・字', IMAGE: '絵', GROUP: 'グループ'}.get(i['type'], i['type'])}  ({x:.0f}, {y:.0f})" + (f" {w:.0f}×{h:.0f}" if w and h else " 大きさは文しだい") + f"  {name(i)}" + (f"  中身 {sum(j['group'] == i['id'] for j in its)}" if i["type"] == GROUP else ""))
            return 0
        ed = Editor(a.key)
        ops = json.loads(Path(a.plan).read_text()) if a.cmd == "edit" else [{"op": "group", "page": a.page, "items": [int(x) for x in a.items.split(",")]}] if a.cmd == "group" else [{"op": "inline", "page": a.page, "image": a.image, "marker": a.marker}]
        plan = ed.plan(ops); tell(ed, plan)
        if a.apply: apply(ed, plan, a.out, a.offline)
        else: print("試し書き (何も書いていない)。 書くときは --out <新しい file> --apply")
        return 0
    except Stop as e: print("止まる:", e, file=sys.stderr); return 1


if __name__ == "__main__":
    sys.exit(main())
