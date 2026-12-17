#!/usr/bin/env python3
"""Keynote の書類 2 つ (.key) の、 全部の段落の文と字ごとの書式・発表者ノート・レイアウト・入れ子を、 頁ごとに比べる (頁を組み直した後に、 本人の直しが古い文に戻っていないかを見る)。

  keynote-compare.py compare <元.key> <後.key> [--items] [--keep <dir>]   # 違う所を頁ごとに出す。 違いがあれば exit 1
  keynote-compare.py dump    <書類.key> <控え.txt>                        # 1 つを控えに書き出す。 compare には、 .key の代わりに控えも渡せる
  keynote-compare.py --selftest                                          # Keynote を使わない試し

既定 = 段落ごと。 文がどの枠・グループにあるかは見ない = 枠を分けた・グループにした・式を行内に入れた頁でも、 文と字の書式だけを比べられる。
--items = 物ごと (位置・大きさ・文・書式・絵の file の名) も比べる。 組み方を変えていないはずのとき (テーマだけを替えたなど) に使う。
どちらの書類も写しを Keynote に裏で開かせて読み、 保存せずに閉じる (元の file は触らない)。 Keynote に書類が 1 つでも開いていれば、 始めずに止まる。 Keynote を前面に出さない。
頁の番号 = 一覧の番号 (飛ばす頁も数える)。 同じ番号どうしを比べる = 頁を足した・消したときは、 先に数の違いを知らせ、 その後ろの違いは当てにしない。

⚠️ 見ていないもの: 空白の字の書式 / グループの中の字の書式 (文は file から読んで比べる。 書式は Keynote の AppleScript が出さない) / 絵の中身 (式の絵も) / 段落の段・空き・行間 / 箇条書きの印の大きさ / 影。 ここは頁の絵で見る。
使う所 = conventions/keynote-slide-structure.md の #rebuild-from-current と #retheme。"""
import argparse
import collections
import difflib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BUNDLE = "com.apple.Keynote"
RS, US, OBJ = "\x1e", "\x1f", "￼"                                     # OBJ = 行内の物が文の中で占める 1 字
DUMP = r'''
on j(l)
	set AppleScript's text item delimiters to ","
	set r to l as text
	set AppleScript's text item delimiters to ""
	return r
end j
on cols(l)
	set o to {}
	repeat with c in l
		set end of o to my j(contents of c)
	end repeat
	set AppleScript's text item delimiters to ";"
	set r to o as text
	set AppleScript's text item delimiters to ""
	return r
end cols
on run argv
	set RS to character id 30
	set US to character id 31
	set out to ""
	tell application id "com.apple.Keynote"
		set d to first document whose name is (item 1 of argv)
		set k to 0
		repeat with s in slides of d
			set k to k + 1
			set out to out & "S" & US & k & US & (name of base layout of s) & US & (skipped of s) & US & (title showing of s) & US & (body showing of s) & US & (presenter notes of s as text) & RS
			repeat with i from 1 to count of iWork items of s
				set it0 to iWork item i of s
				set p to position of it0
				set c to class of it0 as text
				set rr to ""
				try
					set rr to (rotation of it0 as text) & "/" & (opacity of it0 as text)
				end try
				set tx to ""
				set ff to ""
				set zz to ""
				set cc to ""
				set fn to ""
				if c is "image" then
					try
						set fn to file name of it0
					end try
				else
					try
						set tx to object text of it0 as text
						if tx is not "" then
							set ff to my j(font of characters of object text of it0)
							set zz to my j(size of characters of object text of it0)
							set cc to my cols(color of characters of object text of it0)
						end if
					end try
				end if
				set out to out & "I" & US & k & US & i & US & c & US & (item 1 of p) & US & (item 2 of p) & US & (width of it0) & US & (height of it0) & US & rr & US & fn & US & tx & US & ff & US & zz & US & cc & RS
			end repeat
		end repeat
	end tell
	return out
end run
'''
BOX = ((4, "x"), (5, "y"), (6, "幅"), (7, "高さ"))
SLIDE = ((2, "レイアウト"), (3, "飛ばす"), (4, "題の表示"), (5, "本文の表示"), (6, "ノート"))


class Stop(Exception):
    """比べずに止まる"""


# ---- 読む -------------------------------------------------------------------------------------
def osa(*a, wait=600):
    r = subprocess.run(["osascript", *a], capture_output=True, text=True, timeout=wait)
    if r.returncode: raise Stop("Keynote が答えない: " + r.stderr.strip()[-300:])
    return r.stdout[:-1] if r.stdout.endswith("\n") else r.stdout


def tell(s): return osa("-e", f'tell application id "{BUNDLE}" to {s}')


def dump(key):
    """写しを裏で開かせて、 控えの文にする"""
    key = Path(key).expanduser().resolve()
    if not key.exists(): raise Stop(f"無い: {key}")
    was = osa("-e", f'application id "{BUNDLE}" is running') == "true"
    if was and tell("return name of documents"): raise Stop("Keynote に書類が開いている。 閉じてもらってから: " + tell("return name of documents"))
    app, front = (osa("-e", f"POSIX path of (path to {x})") for x in (f'application id "{BUNDLE}"', "frontmost application"))
    tmp = Path(tempfile.mkdtemp(prefix="keynote-compare-", dir="/private/tmp")); copy = tmp / f"{tmp.name}.key"; shutil.copy(key, copy)
    try:
        subprocess.run(["open", "-g", "-b", BUNDLE, str(copy)], check=True)
        for _ in range(120):
            if copy.name in tell("return name of documents"): break
            time.sleep(0.5)
        else: raise Stop(f"Keynote が開かない: {key.name}")
        text = osa("-e", DUMP, copy.name)
    finally:
        try:
            tell(f'if exists (first document whose name is "{copy.name}") then close (first document whose name is "{copy.name}") saving no')
            if not was: tell("if (count of documents) is 0 then quit")
            if osa("-e", "POSIX path of (path to frontmost application)") == app != front: subprocess.run(["open", "-a", front])
            shutil.rmtree(tmp)
        except Exception as x: print("片づけに失敗:", x, file=sys.stderr)
    return from_file(key) + text


def from_file(key):
    """AppleScript では読めないもの = 一覧の入れ子の段 (L) と、 グループの中も入れた全部の段落の文 (P)"""
    sp = importlib.util.spec_from_file_location("keynote_structure", Path(__file__).resolve().parent / "keynote-structure.py")
    m = importlib.util.module_from_spec(sp); sys.modules[sp.name] = m; sp.loader.exec_module(m); deck = m.Deck(key); o = []
    for q in deck.slides():
        o.append(f"L{US}{q['no']}{US}{q['level']}{RS}")
        for i in deck.items(q["id"]): o += [f"P{US}{q['no']}{US}{int(i['group'] is not None)}{US}{x}{RS}" for x, _ in i["paras"] if tidy(x)]
    return "".join(o)


def tidy(x): return x.replace(OBJ, "").strip()


def load(text):
    """控え → (頁, 頁ごとの物, 入れ子の段, 頁ごとの段落の文)"""
    rec = [r.split(US) for r in text.split(RS) if r.strip("\n")]; no = {r[1] for r in rec}
    return ({r[1]: r for r in rec if r[0] == "S"}, {k: [r for r in rec if r[0] == "I" and r[1] == k] for k in no}, {r[1]: r[2] for r in rec if r[0] == "L"}, {k: [tidy(r[3]) for r in rec if r[0] == "P" and r[1] == k] for k in no})


# ---- 比べる -----------------------------------------------------------------------------------
def colours(c): return [tuple(round(int(v) / 257) for v in x.split(",")) for x in c.split(";")] if c else []


def styles(d, text, u, v):
    """同じ文の字ごとの書式の違いを、 d に数える (空白は見ない。 色は 0〜255 で 2 までの差を同じと見る)"""
    for c, p, q in zip(text, u, v):
        if c.isspace(): continue
        for m, name in enumerate(("書体", "大きさ")):
            if p[m] != q[m]: d[f"{name} {p[m]}→{q[m]}"] += 1
        if max(abs(i - j) for i, j in zip(p[2], q[2])) > 2: d[f"色 {p[2]}→{q[2]}"] += 1


def chars(r):
    """物 1 つの [(字, (書体, 大きさ, 色))]。 字の数と書式の数が合わなければ空 (比べたことにしない)"""
    f = list(zip(r[11].split(","), r[12].split(","), colours(r[13]))); return list(zip(r[10], f)) if r[10] and len(f) == len(r[10]) else []


def styled(items):
    """段落の文 → 書式の並び (グループの外の物だけ)"""
    o = collections.defaultdict(list)
    for r in items:
        part = []
        for c, f in [*chars(r), ("\n", None)]:
            if c not in "\r\n": part.append((c, f)); continue
            k = [q for q in part if q[0] != OBJ]; part = []; x = "".join(q[0] for q in k); a = len(x) - len(x.lstrip()); x = x.strip()
            if x: o[x].append([q[1] for q in k[a:a + len(x)]])
    return o


def paragraphs(k, pa, pb, ia, ib):
    """頁 1 つの (違いの行, 比べた段落の数, 書式も比べた段落の数)"""
    a, b = collections.Counter(pa), collections.Counter(pb); gone, new = list((a - b).elements()), list((b - a).elements()); o = []; n = 0
    for x in gone:
        c = difflib.get_close_matches(x, new, 1, 0.5)
        if c: new.remove(c[0]); o.append(f"{k} 頁 文が違う: {x[:160]!r} → {c[0][:160]!r}")
        else: o.append(f"{k} 頁 文が無くなった: {x[:160]!r}")
    o += [f"{k} 頁 文が増えた: {x[:160]!r}" for x in new]; fa, fb = styled(ia), styled(ib)
    for x in fa:
        for u, v in zip(fa[x], fb.get(x, [])):
            n += 1; d = collections.Counter(); styles(d, x, u, v)
            if d: o.append(f"{k} 頁 書式が違う {x[:50]!r}: " + "、 ".join(f"{w} ({c} 字)" for w, c in d.most_common(4)))
    return o, sum(a.values()), n


def gap(a, b): return sum(abs(float(a[m]) - float(b[m])) for m, _ in BOX)


def things(k, a, rest):
    """頁 1 つの物ごとの (違いの行, 中身の違いの数, 位置の違いの数)。 同じ種類・文・file の物を先に組にする (並びの順が変わっても合う)"""
    pairs, left, o = [], [], []; n = moved = 0
    for first in (True, False):
        for x in (a if first else left):
            c = [y for y in rest if y[3] == x[3] and (not first or (y[10], y[9]) == (x[10], x[9]))]
            if c: y = min(c, key=lambda y: gap(x, y)); rest.remove(y); pairs.append((x, y))
            elif first: left.append(x)
            else: o.append(f"{k} 頁 物が無くなった: {x[3]} {(x[10] or x[9])[:60]!r}"); n += 1
    for y in rest: o.append(f"{k} 頁 物が増えた: {y[3]} {(y[10] or y[9])[:60]!r}"); n += 1
    for x, y in sorted(pairs, key=lambda p: int(p[0][2])):
        w = [f"{name} {x[m]!r}→{y[m]!r}" for m, name in ((8, "回転/濃さ"), (9, "file")) if x[m] != y[m]]; label = f"{k} 頁 {x[3]} {(x[10] or x[9])[:30]!r}"
        box = [f"{name} {float(x[m]):g}→{float(y[m]):g}" for m, name in BOX if abs(float(x[m]) - float(y[m])) > 1]
        if w: o.append(f"{label}: " + " ; ".join(w)); n += 1
        if box: o.append(f"{label}: 位置 " + " ".join(box)); moved += 1
    return o, n, moved


def compare(ta, tb, items=False):
    """(違いの行, 違いの数, 位置と大きさの違いの数, 比べた段落の数, そのうち書式も比べた数)"""
    (A, IA, LA, PA), (B, IB, LB, PB) = load(ta), load(tb); out = []; n = moved = paras = seen = 0
    if len(A) != len(B): out.append(f"⚠️ 頁の数が違う: {len(A)} → {len(B)} (足した・消した頁より後ろの違いは当てにしない)"); n += 1
    for k in sorted(set(A) & set(B), key=int):
        for m, name in SLIDE:
            if A[k][m] != B[k][m]: out.append(f"{k} 頁 {name}: {A[k][m][:60]!r}→{B[k][m][:60]!r}"); n += 1
        if LA.get(k) != LB.get(k): out.append(f"{k} 頁 入れ子の段: {LA.get(k)}→{LB.get(k)}"); n += 1
        o, c, f = paragraphs(k, PA[k], PB[k], IA[k], IB[k]); out += o; n += len(o); paras += c; seen += f
        if items: o, c, f = things(k, IA[k], list(IB[k])); out += o; n += c; moved += f
    return out, n, moved, paras, seen


def text_of(p):
    p = Path(p).expanduser()
    if p.suffix == ".key": return dump(p)
    if not p.exists(): raise Stop(f"無い: {p}")
    return p.read_bytes().decode()


def selftest():
    def s(k, note=""): return US.join(["S", str(k), "題と本文", "false", "true", "true", note]) + RS
    def p(k, text, g=0): return f"P{US}{k}{US}{g}{US}{text}{RS}"
    def i(k, no, kind, box, text="", fn="", fonts=None, col="0,0,0"):
        c = len(text); return US.join(["I", str(k), str(no), kind, *map(str, box), "0/100", fn, text, ",".join(fonts or ["F"] * c), ",".join(["40"] * c), ";".join([col] * c)]) + RS
    lv = lambda v: f"L{US}1{US}1{RS}L{US}2{US}{v}{RS}"; box = (0, 0, 9, 9); two = "No change\nsecond line"; pic = i(1, 2, "image", (5, 5, 9, 9), fn="p.png")
    text = p(1, "No change") + p(1, "second line") + p(2, "label", 1); body = i(1, 1, "shape", box, two); tail = s(2) + i(2, 1, "group", box); base = lv(2) + text + s(1, "n") + body + pic + tail
    split = lv(2) + p(1, "No change " + OBJ) + p(1, "second line") + p(2, "label", 1) + s(1, "n") + i(1, 1, "shape", box, "No change " + OBJ) + i(1, 2, "text item", box, "second line") + tail
    for name, other, want, full in (                                      # want = 既定の違いの数、 full = --items の (違い, 位置)
        ("同じ", base, 0, (0, 0)),
        ("枠を分けて、 式を行内に入れただけ", split, 0, (2, 0)),
        ("文が古い版に戻った", base.replace("No change", "No changes"), 1, None),
        ("グループの中の文", base.replace("label", "lebal"), 1, (1, 0)),
        ("1 語の太さ", base.replace(body, i(1, 1, "shape", box, two, fonts=["F"] * 3 + ["B"] * 6 + ["F"] * 12)), 1, (1, 0)),
        ("空白だけの太さ", base.replace(body, i(1, 1, "shape", box, two, fonts=["F"] * 2 + ["B"] + ["F"] * 18)), 0, (0, 0)),
        ("色", base.replace(body, i(1, 1, "shape", box, two, col="65535,0,0")), 2, (2, 0)),
        ("ノート", base.replace(f"{US}n{RS}", f"{US}m{RS}"), 1, (1, 0)),
        ("入れ子", base.replace(lv(2), lv(1)), 1, (1, 0)),
        ("並びの順だけ", base.replace(body + pic, pic + body), 0, (0, 0)),
        ("位置だけ", base.replace(f"image{US}5{US}5", f"image{US}25{US}5"), 0, (0, 1)),
        ("絵が消えた", base.replace(pic, ""), 0, (1, 0)),
        ("頁が減った", base.replace(tail, ""), 1, (1, 0)),
    ):
        r = compare(base, other); assert r[1:3] == (want, 0), (name, r); r = compare(base, other, True); assert full is None or r[1:3] == full, (name, r)
    assert compare(base, base)[3:] == (3, 2) and compare(base, split)[3:] == (3, 2)
    with tempfile.TemporaryDirectory() as d:                              # 控えの file を通す道
        x, y = Path(d) / "x.txt", Path(d) / "y.txt"; x.write_bytes(base.encode()); y.write_bytes(base.replace("No change", "No changes").encode())
        run = lambda *q: subprocess.run([sys.executable, __file__, "compare", *map(str, q)], capture_output=True, text=True)
        r = [run(x, x, "--keep", Path(d) / "k"), run(x, y), run(x, Path(d) / "none.txt")]; assert [q.returncode for q in r] == [0, 1, 2], [(q.returncode, q.stderr) for q in r]
        assert (Path(d) / "k/before.txt").read_bytes() == x.read_bytes()
    print("selftest ok")


def main():
    if sys.argv[1:] == ["--selftest"]: selftest(); return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("compare"); p.add_argument("before"); p.add_argument("after"); p.add_argument("--items", action="store_true", help="物ごと (位置・大きさ・絵) も比べる"); p.add_argument("--keep", help="読んだ控え 2 つを残す dir")
    p = sub.add_parser("dump"); p.add_argument("key"); p.add_argument("out"); a = ap.parse_args()
    try:
        if a.cmd == "dump":
            t = dump(a.key); Path(a.out).write_bytes(t.encode()); S, _, _, P = load(t); print(f"{len(S)} 頁・{sum(map(len, P.values()))} 段落を {a.out} に"); return 0
        ta, tb = text_of(a.before), text_of(a.after)
        if a.keep:
            d = Path(a.keep); d.mkdir(parents=True, exist_ok=True); (d / "before.txt").write_bytes(ta.encode()); (d / "after.txt").write_bytes(tb.encode())
        out, n, moved, paras, seen = compare(ta, tb, a.items)
        for x in out: print(x)
        print(f"元の段落 {paras} 個の文を比べた (字の書式も比べたのは {seen} 個。 残りはグループの中か、 文が違う)。 違い {n}" + (f" / 位置と大きさの違い {moved}" if a.items else ""))
        return 1 if n or moved else 0
    except Stop as e: print("止まる:", e, file=sys.stderr); return 2


if __name__ == "__main__":
    sys.exit(main())
