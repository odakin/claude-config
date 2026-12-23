#!/usr/bin/env python3
"""mail-to-pdf.py — 受信したメールの本文 (text か、 HTML だけのメールの HTML) を、 事務に出す添付書類の PDF にする (日本語可・秘密の値を伏せられる)。

用途: 「予約確認メール」「採択通知」「見積メール」 のように、 メールそのものが証拠書類になるとき。
メールの取得は本 script の外 (Gmail なら API で本文を text に落とす。 ヘッダ〔Date / From / To / Subject〕
を先頭に含めておくと、 出した先で出典が分かる)。

  python3 mail-to-pdf.py mail.txt -o quote.pdf --title "宿泊の見積 (旅行会社からのメール)" \\
      --redact 'PIN code: *\\S+' --redact '暗証番号 *[:：] *\\S+'
  python3 mail-to-pdf.py mail.html -o refund.pdf --header 'From: …' --header 'Date: …' --header 'Subject: …' \\
      --redact '(?<=暗証番号 )\\S+'          # 本文が HTML だけのメール (.html / .htm か --html)

処理:
  1. text を HTML に包む (<pre> = 改行と字下げをそのまま、 長い行は折り返す、 HTML は escape)。
  2. --redact の正規表現に当たった部分を ■ に置き換える (元の値は PDF の文字層にも残らない)。
     ⚠️ 伏せたい値の書式は送り手ごとに違う = 出力を読み戻して値が消えたかを確かめる (本 script は置換の件数を出す)。
     当たった部分は項目名ごと消える。 項目名を残すなら固定幅の後読み (例 '(?<=PIN code: )\\S+')。
  3. 同じ dir の html-print-pdf.py で A4 PDF にする (headless の Chromium 系ブラウザ、 日本語 font はブラウザ任せ)。
     html-print-pdf.py は刷る用の raster 版 (<out>-print.pdf) も作る。 メールで出すだけならそちらは要らない。

HTML の本文 (text/plain を持たないメール) のとき、 1 の代わりに:
  - 外から読むものを全部外す (画像・script・link・frame・CSS の url() と @import、 タグの属性は見た目のものだけ残す = リンクの
    URL に入った予約の鍵も落ちる)。 念のため、 外への読み込みを全部断る宣言 (Content-Security-Policy) を頭に置く = 開封の計測を
    走らせない。 外した画像の数を出す
  - --header の行を本文の上の区画に置く (HTML の本文には差出人・日時・件名が無い)
  - --redact は、 タグで割れた値 (「PIN: <b>1234</b>」) にも当たるよう、 見える文をつないで照らす

終了コード: html-print-pdf.py と同じ (0 = できた / 1 = page 数不一致 / 2 = 実行不能)。

  --selftest : 合成メール (日本語 + 伏せる値) で 1-2 を検査し、 ブラウザがあれば 3 も通す
"""
import argparse
import html
import html.parser
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "html-print-pdf.py"

CSS = (
    "body{margin:0;font-family:'Hiragino Kaku Gothic ProN','Hiragino Sans','Noto Sans CJK JP',sans-serif;}"
    "h1{font-size:11pt;margin:0 0 6pt 0;padding-bottom:4pt;border-bottom:1px solid #888;}"
    "pre{font-family:inherit;font-size:9.5pt;line-height:1.45;white-space:pre-wrap;word-break:break-all;margin:0;}"
)


def redact(text, patterns):
    """patterns に当たった部分を ■ に置き換える。 (置換後の text, 当たった件数) を返す。"""
    total = 0
    for pat in patterns:
        text, n = re.subn(pat, lambda m: "■" * max(4, min(len(m.group(0)), 12)), text)
        total += n
    return text, total


def build_html(text, title=None):
    head = f"<h1>{html.escape(title)}</h1>" if title else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head>"
            f"<body>{head}<pre>{html.escape(text)}</pre></body></html>")


KEEP_ATTRS = {"style", "class", "id", "align", "valign", "width", "height", "colspan", "rowspan", "bgcolor", "color", "border",
              "cellpadding", "cellspacing", "size", "face", "dir", "lang"}
DROP_TAGS = {"img", "link", "base", "meta", "source", "track", "input", "embed"}                          # no end tag
DROP_WHOLE = {"script", "iframe", "frame", "frameset", "object", "video", "audio", "picture", "svg", "noscript", "title", "form"}
VOID = {"br", "hr", "col", "wbr"}
CSS_LOAD = re.compile(r"@import[^;]*;?|url\s*\([^)]*\)?|expression\s*\([^)]*\)?", re.I)
CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"


class MailHTML(html.parser.HTMLParser):
    """An HTML mail as tokens: ("raw", markup) that loads nothing from outside, and ("text", visible text)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens, self.skip, self.style, self.images = [], [], False, 0

    def handle_starttag(self, tag, attrs):
        self.images += tag == "img"
        if self.skip or tag in DROP_TAGS or tag in ("html", "head", "body"):
            return
        if tag in DROP_WHOLE:
            if tag != "form":      # a form's own text stays, its fields and target do not
                self.skip.append(tag)
            return
        self.style = tag == "style"
        kept = "".join(f' {k}="{html.escape(CSS_LOAD.sub("", v or ""))}"' for k, v in attrs if k in KEEP_ATTRS)
        self.tokens.append(("raw", f"<{tag}{kept}>"))

    def handle_startendtag(self, tag, attrs):
        if tag not in DROP_WHOLE:
            self.handle_starttag(tag, attrs)
            self.style = False

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        self.style = False
        if tag not in DROP_TAGS and tag not in DROP_WHOLE and tag not in VOID and tag not in ("html", "head", "body"):
            self.tokens.append(("raw", f"</{tag}>"))

    def handle_data(self, data):
        if not self.skip:
            self.tokens.append(("raw", CSS_LOAD.sub("", data)) if self.style else ("text", data))


def redact_tokens(tokens, patterns):
    """redact() over the visible text joined across the tags; the marks go back into the pieces they came from."""
    joined = "".join(t for k, t in tokens if k == "text")
    gone, total = [False] * len(joined), 0
    for pat in patterns:
        for m in re.finditer(pat, joined):
            total += m.end() > m.start()
            for i in range(*m.span()):
                gone[i] = True
    out, at = [], 0
    for k, t in tokens:
        if k == "text":
            t, at = "".join("■" if gone[at + i] and not c.isspace() else c for i, c in enumerate(t)), at + len(t)
        out.append((k, t))
    return out, total


def build_from_html(source, title=None, headers=(), patterns=()):
    """(the page, how many values were masked, how many images were dropped) of an HTML mail."""
    p = MailHTML()
    p.feed(source)
    p.close()
    tokens, hits = redact_tokens(p.tokens, patterns)
    body = "".join(html.escape(t) if k == "text" else t for k, t in tokens)
    lines, more = redact("\n".join(headers), patterns)
    head = (f"<h1>{html.escape(title)}</h1>" if title else "") + (
        f"<pre style='border-bottom:1px solid #888;padding-bottom:6pt;margin-bottom:8pt'>{html.escape(lines)}</pre>" if lines else "")
    return (f"<!doctype html><html><head><meta charset='utf-8'>{CSP}<style>{CSS}</style></head>"
            f"<body>{head}{body}</body></html>"), hits + more, p.images


def run(src, out, title=None, patterns=(), expect_pages=None, headers=(), as_html=None):
    text = Path(src).read_text(encoding="utf-8", errors="replace")
    if as_html or (as_html is None and Path(src).suffix.lower() in (".html", ".htm")):
        page_html, hits, images = build_from_html(text, title, headers, patterns)
        print(f"HTML の本文: 外から読むものは外した (画像 {images})" + ("" if headers else "。 差出人・日時・件名は --header で足す"))
    else:
        text, hits = redact("\n".join([*headers, "", text]) if headers else text, patterns)
        page_html = build_html(text, title)
    if patterns:
        print(f"伏せた箇所: {hits} (パターン {len(patterns)} 個)。 0 なら書式が違う = 出力を読んで確かめる")
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "mail.html"
        page.write_text(page_html, encoding="utf-8")
        cmd = [sys.executable, str(ENGINE), str(page), "-o", str(out)]
        if expect_pages:
            cmd += ["--expect-pages", str(expect_pages)]
        return subprocess.run(cmd).returncode


def _engine_module():
    """同じ dir の html-print-pdf.py を module として読む (font の有無の判定を共有する。 file 名に - が在るので importlib で)。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("html_print_pdf", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def selftest():
    sample = ("Date: Thu, 1 Jan 2099 10:00:00 +0900\nFrom: 架空旅行社 <x@example.invalid>\n"
              "Subject: 見積\n\n1 泊 100 ドル、 PIN code: 123456\n暗証番号：654321\n<script>alert(1)</script>\n")
    ok = True
    red, n = redact(sample, [r"PIN code: *\S+", r"暗証番号 *[:：] *\S+"])
    checks = [
        ("伏せる値が 2 件当たる", n == 2),
        ("値そのものが残らない", "123456" not in red and "654321" not in red),
        ("日本語はそのまま", "架空旅行社" in red and "1 泊 100 ドル" in red),
        ("HTML は escape される", "<script>" not in build_html(red) and "&lt;script&gt;" in build_html(red)),
        ("題は h1 に入る", "<h1>題</h1>" in build_html(red, "題")),
    ]
    mail = ("<html><head><title>x</title><style>td{color:red;background:url(https://e.invalid/b.png)}</style>"
            "<link rel=stylesheet href='https://e.invalid/a.css'></head><body onload='x()'><img src='https://e.invalid/open?id=9'>"
            "<table><tr><td width=300 style='background:url(//e.invalid/c.png);padding:4px'>返金のお知らせ &amp; 予約 <b>暗証番号 </b><b>98</b>76</td></tr></table>"
            "<a href='https://e.invalid/r?pin=9876'>予約を見る</a><script>fetch('https://e.invalid')</script><iframe src='https://e.invalid'>枠</iframe>"
            "<img src='https://e.invalid/2'/><br/>以上</body></html>")
    page, n, images = build_from_html(mail, "題", ["From: 架空旅行社 <x@example.invalid>", "Subject: 返金"], [r"(?<=暗証番号 )\d+"])
    checks += [
        ("HTML: 外の address が 1 つも残らない", "//e.invalid" not in page and "onload" not in page and "fetch" not in page and images == 2),
        ("HTML: 外への読み込みを断る宣言が style より前に在る", 0 < page.find("Content-Security-Policy") < page.find("<style>")),
        ("HTML: タグで割れた値も伏せ、 項目名は残す", n == 1 and "98" not in page and "76" not in page and "暗証番号" in page and "■■" in page),
        ("HTML: 見える文と表の形は残る", all(x in page for x in ("返金のお知らせ &amp; 予約", "予約を見る", "以上", '<td width="300"', "padding:4px"))
         and "枠" not in page),
        ("HTML: 差出人と件名の区画が本文の上に在り、 escape される", 0 < page.find("From: 架空旅行社 &lt;x@example.invalid&gt;") < page.find("返金のお知らせ")),
    ]
    for name, good in checks:
        ok &= bool(good)
        print("PASS" if good else "FAIL", name)
    # ブラウザがあれば PDF まで (無ければ html-print-pdf.py の selftest と同じく skip を明示)
    try:
        import fitz  # noqa: F401
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "m.txt"; src.write_text(sample, encoding="utf-8")
            out = Path(d) / "m.pdf"
            rc = run(src, out, "題", [r"PIN code: *\S+", r"暗証番号 *[:：] *\S+"])
            if rc == 2 or not out.exists():
                print("SKIP PDF 化 (ブラウザが無い / 実行不能)")
            else:
                import fitz
                t = "".join(p.get_text() for p in fitz.open(out))
                good = "123456" not in t and "654321" not in t
                ok &= good
                print("PASS" if good else "FAIL", "PDF の文字層に伏せた値が無い")
                # 日本語 font の無い機械 (fontconfig に :lang=ja が無い) では Chromium が日本語を描かず文字層にも残さない =
                # 道具の壊れと区別できないので、 その項だけ理由つきで SKIP (伏せた値の検査は上で済)
                (Path(d) / "h.html").write_text(mail, encoding="utf-8")
                run(Path(d) / "h.html", Path(d) / "h.pdf", "題", [r"(?<=暗証番号 )\d+"], headers=["Subject: refund"])
                h = "".join(p.get_text() for p in fitz.open(Path(d) / "h.pdf"))
                good = "refund" in h and "98" not in h and not any(x.get("uri") for p in fitz.open(Path(d) / "h.pdf") for x in p.get_links())
                ok &= good
                print("PASS" if good else "FAIL", "HTML の本文の PDF: 見出しが在り、 伏せた値もリンクも無い")
                if _engine_module().japanese_font_available():
                    good = "架空旅行社" in t
                    ok &= good
                    print("PASS" if good else "FAIL", "PDF の文字層に日本語がある")
                else:
                    print("SKIP PDF の文字層の日本語 (日本語 font が無い環境 = fc-list :lang=ja が空)")
    except ImportError:
        print("SKIP PDF の読み戻し (PyMuPDF が無い)")
    print("selftest", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("text", nargs="?", help="メールの text (ヘッダ行を含めてよい) か、 HTML だけのメールの HTML")
    ap.add_argument("--html", action="store_true", default=None, help="中身を HTML として組む (.html / .htm なら要らない)")
    ap.add_argument("--header", action="append", default=[], metavar="'From: …'", help="本文の上に置く見出しの行 (複数可)")
    ap.add_argument("-o", "--out", help="出力 PDF (default: <text>.pdf)")
    ap.add_argument("--title", help="先頭に置く 1 行の題 (何の書類か)")
    ap.add_argument("--redact", action="append", default=[], metavar="正規表現",
                    help="伏せる部分の正規表現 (複数可)。 暗証番号・口座番号など")
    ap.add_argument("--expect-pages", type=int)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if not a.text:
        ap.error("メールの text file が要る")
    out = a.out or str(Path(a.text).with_suffix(".pdf"))
    sys.exit(run(a.text, out, a.title, a.redact, a.expect_pages, a.header, a.html))


if __name__ == "__main__":
    main()
