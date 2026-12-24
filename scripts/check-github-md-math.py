#!/usr/bin/env python3
"""check-github-md-math.py — md の file の数式が、 GitHub の変換の後も式として全部残り、 中身が変わらないかを見る

usage:
  check-github-md-math.py FILE.md [FILE.md …]        手元の file を GitHub の変換 (gh api /markdown) に通す
  check-github-md-math.py --html RENDERED.html FILE.md   もう取ってある HTML と比べる (通信しない)
  check-github-md-math.py --repo OWNER/REPO --ref COMMIT --path PATH FILE.md
                                                      push した版を GitHub が描いた HTML と比べる
  check-github-md-math.py --selftest

出すもの: 式の数 (行の中 / 別の行)、 式にならなかった式と中身の変わった式 (行の番号と前後の字、 考えられる理由)、
次の字がくっついて存在しない名になった命令 (`\\lambda e` → `\\lambdae`。 判定は hooks/chat-math-render-guard.py の `glued_commands`)、
式の外に残った `$` の数、 図と表の数。 全部残って中身も同じなら終了コード 0、 1 つでも違えば 1、 使い方の誤り・通信の失敗は 2。

なぜ要るか: 手元の preview (pandoc + MathJax) とアプリのファイル欄では描けても、 GitHub だけで崩れる形がある =
  - 開きの `$` のすぐ前が日本語の字・全角の句読点・かぎ括弧 → 式にならず、 生の `$…$` が出る
  - 同じ段落に `*` が 2 つ (別々の式の中でも) → 強調の印に取られ、 間の式ごと崩れる
  - 式の中の「`\\` + 記号」 (`\\,` `\\{` `\\|` など) → `\\` が落ちる
  - 式の中の `<` `>` → 変換の後の HTML で 2 重に逃がされる (`&amp;gt;`)
書き方 = conventions/chat-math-rendering.md#math-in-md-files

見ないもの: くっついた形のほかの、 MathJax が知らない命令と、 式の意味 (記号の取り違え) = 描いた画面か PDF を目で見る。
code の区画 (``` と `…`) の中の `$` は数えない。
送る先: file の中身を GitHub の API に送る。 GitHub に置かない file には --html で使う。
"""
import argparse
import difflib
import html
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

RENDERED = re.compile(r"<math-renderer[^>]*>(.*?)</math-renderer>", re.S)
_spec = importlib.util.spec_from_file_location("chat_math_render_guard", Path(__file__).resolve().parent.parent / "hooks" / "chat-math-render-guard.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def strip_code(md):
    """code の区画と `…` を、 行の数と字の位置を変えずに空白で埋める。"""
    blank = lambda m: re.sub(r"[^\n]", " ", m.group())
    md = re.sub(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$", blank, md)
    md = re.sub(r"(?s)<!--.*?-->", blank, md)
    return re.sub(r"(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)", blank, md)


def source_formulas(md):
    """[(行, 別の行の式か, 中身, 開きの前の字)] を出てくる順に。"""
    s, out, i = strip_code(md), [], 0
    pat = re.compile(r"(?s)\$\$(.+?)\$\$|(?<![\\$])\$(?=[^\s$])([^$\n]*?[^\s$\\])\$(?!\d)")
    while True:
        m = pat.search(s, i)
        if not m:
            return out
        disp = m.group(1) is not None
        before = s[m.start() - 1] if m.start() and s[m.start() - 1] != "\n" else ""
        out.append((s.count("\n", 0, m.start()) + 1, disp, (m.group(1) if disp else m.group(2)).strip(), before))
        i = m.end()


def rendered_formulas(h):
    out = []
    for x in RENDERED.findall(h):
        x = html.unescape(x)
        disp = x.startswith("$$")
        out.append((disp, x.strip("$").strip()))
    return out


def reason(disp, body, before):
    why = []
    if not disp and before and not re.match(r"[\s(\[{*_~|\"'\-]", before):
        why.append(f"開きの $ のすぐ前が「{before}」 → 半角の空白を入れる")
    if "*" in body:
        why.append("同じ段落の * と組になって強調の印に取られる → {\\ast} と書く")
    if re.search(r"\\[,!;:{}|#%&_]", body):
        why.append("「\\ + 記号」 の \\ が落ちる → \\thinspace・\\negthinspace・\\lbrace・\\lVert と書く")
    if re.search(r"[<>]", body):
        why.append("< > が 2 重に逃がされる → \\lt・\\gt と書く")
    return " / ".join(why) or "この式だけからは分からない = 同じ段落の別の式の *・_ か、 対にならない $ を見る"


def compare(md, h):
    src, got = source_formulas(md), rendered_formulas(h)
    bad = []
    sm = difflib.SequenceMatcher(a=[(d, b) for _, d, b, _ in src], b=got, autojunk=False)
    for tag, i1, i2, _, _ in sm.get_opcodes():
        if tag in ("delete", "replace"):
            bad += [src[i] for i in range(i1, i2)]
    rest = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?s)<(pre|code)\b.*?</\1>", "", RENDERED.sub("", h))))
    return src, got, bad, rest.count("$"), len(re.findall(r"<img\b", h)), len(re.findall(r"<table\b", h))


def glued(md, path=None):
    """[(行, 名, 直した形)] = 次の字がくっついて存在しない名になった命令 (md と同じ repo に定義の在る名は除く)。"""
    hits = [(line, name, fix) for line, _, body, _ in source_formulas(md) for name, fix in guard.glued_commands(body)]
    macros = guard.known_macros(md, path) if hits else set()
    return [] if macros is None else [x for x in hits if x[1][1:] not in macros]


def gh(args, stdin=None):
    r = subprocess.run(["gh", "api", *args], input=stdin, capture_output=True, text=True)
    if r.returncode:
        print(f"check-github-md-math: gh api が失敗した: {r.stderr.strip()[:300]}", file=sys.stderr)
        raise SystemExit(2)
    return r.stdout


def report(name, md, h):
    src, got, bad, dollars, imgs, tables = compare(md, h)
    inline = sum(not d for _, d, _, _ in src)
    kept = not bad and len(src) == len(got) and not dollars
    names = glued(md, name)
    ok = kept and not names
    print(f"{'✓' if ok else '✗'} {name}: 式 {len(src)} (行の中 {inline}、 別の行 {len(src) - inline}) → GitHub {len(got)}"
          f" / 式の外に残った $ {dollars} / 図 {imgs} / 表 {tables}")
    for line, disp, body, before in bad:
        one = " ".join(body.split())
        print(f"  行 {line}: {before}{'$$' if disp else '$'}{one[:70]}{'…' if len(one) > 70 else ''}  — {reason(disp, body, before)}")
    for line, cmd, fix in names:
        print(f"  行 {line}: {cmd} → {fix}  — {guard.HINT['GLUED_CMD']}")
    if not bad and not kept:
        print("  手元の式は全部残ったが、 数か $ の残りが合わない = 式のつもりの無い $ (金額など) か、 この道具が数えない書き方")
    return ok


def selftest():
    r = lambda b, d=False: f'<math-renderer class="x">{"$$" if d else "$"}{html.escape(b)}{"$$" if d else "$"}</math-renderer>'
    cases = [
        ("全部残る", "値 $a_{1}$ と\n\n$$\nx\\\\\ny\n$$\n", f"<p>値 {r('a_{1}')} と</p>{r(chr(10) + 'x' + chr(92) * 2 + chr(10) + 'y' + chr(10), True)}", True, None),
        ("前が日本語", "値の$a_{1}$ です", "<p>値の$a_{1}$ です</p>", False, "すぐ前が「の」"),
        ("* が 2 つ", "値 $a^*b^*$ です", "<p>値 $a^<em>b^</em>$ です</p>", False, "\\ast"),
        ("\\, が落ちる", "値 $a\\,b$ です", f"<p>値 {r('a,b')} です</p>", False, "\\thinspace"),
        ("> が 2 重", "値 $a>b$ です", f"<p>値 {r('a&gt;b')} です</p>", False, "\\gt"),
        ("code の中は数えない", "`$x$` と\n\n```\n$y$\n```\n", "<p><code>$x$</code> と</p><pre>$y$</pre>", True, None),
        ("金額は式と読まない", "値段は $5 と $6 です", "<p>値段は $5 と $6 です</p>", False, None),
    ]
    fails = 0
    for name, md, h, want, word in cases:
        src, got, bad, dollars, _, _ = compare(md, h)
        ok = not bad and len(src) == len(got) and not dollars
        why = " ".join(reason(d, b, p) for _, d, b, p in bad)
        good = ok is want and (word is None or word in why)
        fails += not good
        print(f"{'✓' if good else '✗'} {name}" + ("" if good else f": ok={ok} src={src} got={got} bad={bad} {why}"))
    for name, md, want in [
        ("空白の抜けた命令", "値 $\\lambdae_{I}$ です", ["\\lambda e"]),
        ("60 文字を超える式の中も見る", "値 $" + "a_{1}+" * 12 + "\\nut_{w}$ です", ["\\nu t"]),
        ("独自の命令は出さない", "値 $\\bs{v}=0$ です", []),
        ("file に定義の在る名は出さない", "$$\n\\newcommand{\\lambdae}{x}\n$$\n\n値 $\\lambdae_{I}$ です", []),
    ]:
        got = [fix for _, _, fix in glued(md)]
        fails += got != want
        print(f"{'✓' if got == want else '✗'} {name}" + ("" if got == want else f": {got}"))
    print("selftest:", "PASS" if not fails else f"FAIL ({fails})")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", metavar="FILE.md")
    ap.add_argument("--html")
    ap.add_argument("--repo")
    ap.add_argument("--ref")
    ap.add_argument("--path")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.files or ((a.html or a.repo) and len(a.files) != 1) or (a.repo and not (a.ref and a.path)):
        ap.error("FILE.md が要る (--html と --repo は 1 つずつ。 --repo には --ref と --path も)")
    ok = True
    for f in a.files:
        md = Path(f).read_text(encoding="utf-8")
        if a.html:
            h = Path(a.html).read_text(encoding="utf-8")
        elif a.repo:
            h = gh(["-H", "Accept: application/vnd.github.html", f"repos/{a.repo}/contents/{a.path}?ref={a.ref}"])
        else:
            h = gh(["-X", "POST", "/markdown", "--input", "-"], json.dumps({"text": md, "mode": "gfm"}))
        ok &= report(f, md, h)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
