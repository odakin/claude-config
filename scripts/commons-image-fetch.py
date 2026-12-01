#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""commons-image-fetch.py — Wikimedia Commons の画像を、 ライセンス・作者・SHA-1 を確かめて取り、 来歴とクレジットの記録を書く。 --selftest 内蔵。

WHY THIS EXISTS
---------------
スライド・ポスター・記事に写真を入れるとき、 必要なのは画像だけでなく「誰の・どのライセンスの・どの原本か」 の記録
(各頁のクレジットと、 後から差し替え・照合できる来歴)。 Commons の MediaWiki API は 1 回の問い合わせで
ライセンス (`LicenseShortName`)・作者 (`Artist`)・出典 (`Credit`)・説明・原本の URL・SHA-1・寸法を返すので、
取得と記録を同じ道具で行えば、 頁のクレジットと記録が食い違わない。 その場で書いた code では、
原本の配信 (upload.wikimedia.org) が続けて数枚取ると HTTP 429 を返し、 途中で止まった (実測) =
待って取り直す処理と、 取った file の SHA-1 の照合を道具に入れる。

WHAT IT DOES
------------
- `search <語> [<語> …]`  語ごとに File 名前空間を検索し、 題・寸法・ライセンス・作者・出典・頁の URL を並べる
- `info "File:<名>" …`    題を名指して同じ項目を並べる (検索の結果から選んだ題の確かめ)
- `fetch --out DIR "File:<名>" …`
                         原本を DIR に取り、 Commons の記録の SHA-1 と照合し、 来歴を DIR/../photo-provenance.json
                         (`--provenance` で場所を変える) に書く。 DIR に同名の file があれば取り直さずに照合だけする
                         (= 前に取った原本の照合・来歴の書き直し)。 429 は 20・40・60・80 秒と待って取り直す。
                         待っても 429 が続いた file (と他の取得の失敗) は ❌ と出して次の file へ進み、 取れた分の来歴は
                         必ず書く (前は 1 件の失敗で落ち、 取れていた file の来歴も書かれなかった = 実測)。
                         `--fallback-thumb <幅>` を付けると、 原本が取れなかった file は Commons の縮小版 (その幅) を取り、
                         来歴に `source: thumbnail` と `thumb_url` を書く (縮小版の SHA-1 は Commons の記録と比べられない)
- `credits <provenance.json>`
                         来歴から、 頁に入れるクレジットの一覧 (Markdown、 1 枚 1 節) を標準出力に出す。
                         頁ごとの置き場所と加えた変更 (縮小・切り出し) は人が書き足す
- `--selftest`           網に出ずに、 HTML の除去・file 名の整え・来歴の 1 件の組み立て・クレジットの文を確かめる

使い方
------
  commons-image-fetch.py search "spiral galaxy" "radio telescope night"
  commons-image-fetch.py info "File:Example.jpg"
  commons-image-fetch.py fetch --out work/originals "File:Example.jpg" "File:Example2.jpg"
  commons-image-fetch.py credits work/photo-provenance.json > img/PHOTO-CREDITS.md

注意
----
- ライセンスと作者は Commons の記録の値 = 記録が誤っていることもある。 公開物に使う前に、 出典 (`credit` の URL) の頁で
  ライセンスを 1 回見る。 CC BY-SA は、 画面と配布物の両方に作者・ライセンス・加えた変更を出す。
- 原本は大きい (数 MB〜数十 MB)。 repo には縮小した版を置き、 原本は git の外に置くか、 来歴の URL と SHA-1 で取り直せる
  ことに頼る。
- 取った file は網からの file = 取り込む前に `downloaded-file-scan.py` で検査する。
- User-Agent は汎用の名にしている (個人の連絡先を入れない)。
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = "commons-image-fetch/1.0 (claude-config; python-urllib)"
ORIGINAL_HOST = "upload.wikimedia.org"


def strip_html(s: str | None, limit: int | None = None) -> str:
    """extmetadata の値 (HTML を含む) を 1 行の文に。"""
    s = re.sub(r"<[^>]+>", "", s or "")
    s = html.unescape(s).strip().replace("\n", " ")
    s = re.sub(r"\s+", " ", s)
    return s[:limit] if limit else s


def safe_name(url: str) -> str:
    """原本の URL の file 名を、 shell と各 OS で扱いやすい文字だけに。"""
    name = os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(url).path))
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def http_get(url: str, tries: int = 5, wait: float = 20.0) -> bytes:
    """429 (取り過ぎ) のときだけ待って取り直す。 他の失敗はそのまま投げる。"""
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == tries - 1:
                raise
            sec = wait * (attempt + 1)
            print("  429 (取り過ぎ) — %.0f 秒待って取り直す" % sec, file=sys.stderr)
            time.sleep(sec)
    raise RuntimeError("unreachable")


def api(params: dict) -> dict:
    return json.loads(http_get(API + "?" + urllib.parse.urlencode(params)))


def imageinfo_params(**extra) -> dict:
    p = {"action": "query", "format": "json", "prop": "imageinfo",
         "iiprop": "url|size|sha1|extmetadata"}
    p.update(extra)
    return p


def record_from_page(page: dict) -> dict:
    """API の 1 頁 (imageinfo つき) から来歴の項目を組む (取得の前の部分)。"""
    ii = (page.get("imageinfo") or [{}])[0]
    em = ii.get("extmetadata", {})

    def g(k, limit=None):
        return strip_html(em.get(k, {}).get("value", ""), limit)

    return {
        "title": page.get("title"),
        "page": ii.get("descriptionurl"),
        "original_url": ii.get("url"),
        "width": ii.get("width"),
        "height": ii.get("height"),
        "sha1_commons": ii.get("sha1"),
        "license": g("LicenseShortName"),
        "usage_terms": g("UsageTerms"),
        "artist": g("Artist"),
        "credit": g("Credit"),
        "description": g("ImageDescription", 900),
        "thumb_url": ii.get("thumburl"),
    }


def show(rec: dict) -> None:
    print("-", rec["title"])
    print("   size: %s x %s | license: %s" % (rec["width"], rec["height"], rec["license"]))
    print("   artist:", rec["artist"][:160])
    print("   credit:", rec["credit"][:160])
    print("   page:", rec["page"])


def cmd_search(words: list[str], limit: int) -> int:
    for q in words:
        print("=== " + q)
        d = api(imageinfo_params(generator="search", gsrnamespace=6, gsrsearch=q, gsrlimit=limit))
        pages = sorted(d.get("query", {}).get("pages", {}).values(), key=lambda x: x.get("index", 0))
        if not pages:
            print("   (当たりなし)")
        for p in pages:
            show(record_from_page(p))
    return 0


def cmd_info(titles: list[str]) -> int:
    d = api(imageinfo_params(titles="|".join(titles)))
    for p in d.get("query", {}).get("pages", {}).values():
        if "missing" in p:
            print("- %s: Commons に無い" % p.get("title"))
            continue
        show(record_from_page(p))
    return 0


def cmd_fetch(titles: list[str], out: str, provenance: str | None, fallback_thumb: int = 0) -> int:
    os.makedirs(out, exist_ok=True)
    extra = {"iiurlwidth": str(fallback_thumb)} if fallback_thumb else {}
    d = api(imageinfo_params(titles="|".join(titles), **extra))
    recs, bad = [], 0
    for p in d.get("query", {}).get("pages", {}).values():
        if "missing" in p:
            print("❌ %s: Commons に無い" % p.get("title"))
            bad += 1
            continue
        rec = record_from_page(p)
        url = rec["original_url"]
        if urllib.parse.urlparse(url).netloc != ORIGINAL_HOST:
            print("❌ %s: 原本の host が %s でない (%s)" % (rec["title"], ORIGINAL_HOST, url))
            bad += 1
            continue
        name = safe_name(url)
        path = os.path.join(out, name)
        thumb = rec.get("thumb_url") if fallback_thumb else None
        tname = thumb_name(thumb, fallback_thumb) if thumb else None
        tpath = os.path.join(out, tname) if tname else None
        source = "original"
        if os.path.exists(path):
            data = open(path, "rb").read()
            how = "手元の file を照合"
        elif tpath and os.path.exists(tpath):
            data, name, source, how = open(tpath, "rb").read(), tname, "thumbnail", "手元の縮小版"
        else:
            try:
                data = http_get(url)
                with open(path, "wb") as f:
                    f.write(data)
                how = "取得"
            except (urllib.error.URLError, OSError) as e:   # HTTPError (待っても続く 429 を含む) も入る
                if not thumb:
                    print("❌ %s: 原本を取れなかった (%s)%s" % (rec["title"], e,
                          "" if fallback_thumb else " — --fallback-thumb <幅> で縮小版を取れる"))
                    bad += 1
                    continue
                try:
                    data = http_get(thumb)
                except (urllib.error.URLError, OSError) as e2:
                    print("❌ %s: 原本も縮小版も取れなかった (%s / %s)" % (rec["title"], e, e2))
                    bad += 1
                    continue
                with open(tpath, "wb") as f:
                    f.write(data)
                name, source, how = tname, "thumbnail", "縮小版を取得 (原本は %s)" % e
        sha1 = hashlib.sha1(data).hexdigest()
        rec.update({"file": name, "bytes": len(data), "sha1": sha1, "source": source,
                    "sha1_matches_commons": (sha1 == rec["sha1_commons"]) if source == "original" else None,
                    "sha256": hashlib.sha256(data).hexdigest()})
        if source == "thumbnail":
            rec["thumb_width"] = fallback_thumb
            mark = "🟡 縮小版 (SHA-1 は比べられない)"
        else:
            mark = "✅" if rec["sha1_matches_commons"] else "❌ SHA-1 が Commons の記録と違う"
            if not rec["sha1_matches_commons"]:
                bad += 1
        print("%s %s (%s) | %d bytes | %sx%s | %s | %s" % (
            mark, rec["title"], how, len(data), rec["width"], rec["height"], rec["license"], rec["artist"][:80]))
        recs.append(rec)
    prov = provenance or os.path.join(os.path.dirname(os.path.abspath(out)), "photo-provenance.json")
    with open(prov, "w", encoding="utf-8") as f:
        json.dump(recs, f, ensure_ascii=False, indent=1)
    print("来歴: %s (%d 件)。 取り込む前に downloaded-file-scan.py で検査する" % (prov, len(recs)))
    return 1 if bad else 0


def thumb_name(thumb_url: str, width: int) -> str:
    """縮小版の file 名 = 原本の名の前に幅を付ける (同じ dir に原本と並んでも区別できる)。"""
    base = safe_name(thumb_url)
    return base if base.startswith("%dpx-" % width) else "%dpx-%s" % (width, base)


def credit_line(rec: dict) -> str:
    """頁に入れる短いクレジット (作者 + ライセンス)。 パブリックドメインはライセンスを添えない。"""
    lic = rec.get("license", "")
    if lic.lower().startswith("public domain"):
        return rec.get("artist", "")
    return "%s (%s)" % (rec.get("artist", ""), lic)


def credits_md(recs: list[dict]) -> str:
    out = ["# 画像の出所とクレジット", "",
           "Wikimedia Commons から原本を取得し、 Commons の記録の SHA-1 と一致することを確かめた。",
           "ライセンスと作者は Commons の記録 (extmetadata) の値。 頁ごとの置き場所と加えた変更は書き足す。", ""]
    for r in recs:
        out += ["## `%s`" % r.get("file", r.get("title")), "",
                "- Commons の題: %s" % r.get("title"),
                "- 頁: <%s>" % r.get("page"),
                "- 原本: <%s> (%s × %s px、 %s bytes)" % (r.get("original_url"), r.get("width"), r.get("height"), r.get("bytes")),
                "- 作者・クレジット: %s" % r.get("artist"),
                "- ライセンス: %s" % r.get("license"),
                "- 頁に入れる文: %s" % credit_line(r),
                ("- 取った file: Commons の縮小版 (幅 %s px) <%s> (原本は取れなかった) / SHA-256: `%s`" % (
                    r.get("thumb_width"), r.get("thumb_url"), r.get("sha256")) if r.get("source") == "thumbnail" else
                 "- 原本の SHA-1: `%s` (Commons の記録と%s) / SHA-256: `%s`" % (
                    r.get("sha1"), "一致" if r.get("sha1_matches_commons") else "不一致", r.get("sha256"))),
                "- 置き場所と加えた変更: (書き足す)",
                "- Commons の説明 (冒頭): %s" % (r.get("description") or "")[:300], ""]
    return "\n".join(out)


def cmd_credits(prov: str) -> int:
    recs = json.load(open(prov, encoding="utf-8"))
    sys.stdout.write(credits_md(recs) + "\n")
    return 0


def selftest() -> int:
    fails = []

    def check(name, got, want):
        if got != want:
            fails.append("%s: got %r want %r" % (name, got, want))

    check("strip_html", strip_html('<a href="x">NASA</a>, ESA &amp; CSA\n'), "NASA, ESA & CSA")
    check("strip_html limit", strip_html("abcdef", 3), "abc")
    check("safe_name", safe_name("https://upload.wikimedia.org/wikipedia/commons/b/bf/Webb%27s_First_Deep_Field.jpg"),
          "Webb_s_First_Deep_Field.jpg")
    check("safe_name paren", safe_name("https://upload.wikimedia.org/x/Cosmic_Microwave_Background_%28CMB%29.jpeg"),
          "Cosmic_Microwave_Background__CMB_.jpeg")
    page = {"title": "File:Example.jpg", "imageinfo": [{
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Example.jpg",
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Example.jpg",
        "width": 640, "height": 480, "sha1": "0" * 40,
        "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"},
                        "Artist": {"value": '<span class="x">Synthetic Author</span>'},
                        "Credit": {"value": "Own work"},
                        "ImageDescription": {"value": "<p>A synthetic test image.</p>"}}}]}
    rec = record_from_page(page)
    check("record license", rec["license"], "CC BY 4.0")
    check("record artist", rec["artist"], "Synthetic Author")
    check("record description", rec["description"], "A synthetic test image.")
    check("credit_line cc", credit_line(rec), "Synthetic Author (CC BY 4.0)")
    check("credit_line pd", credit_line({"artist": "NASA", "license": "Public domain"}), "NASA")
    md = credits_md([dict(rec, file="Example.jpg", bytes=10, sha1="0" * 40, sha1_matches_commons=True, sha256="1" * 64)])
    check("credits_md has license", "- ライセンス: CC BY 4.0" in md, True)
    check("credits_md match word", "Commons の記録と一致" in md, True)
    check("thumb_name", thumb_name("https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Example.jpg/2400px-Example.jpg", 2400),
          "2400px-Example.jpg")
    check("thumb_name prefix", thumb_name("https://upload.wikimedia.org/x/Example.jpg", 1200), "1200px-Example.jpg")
    md2 = credits_md([dict(rec, file="2400px-Example.jpg", bytes=10, sha1="2" * 40, sha1_matches_commons=None,
                           source="thumbnail", thumb_width=2400, thumb_url="https://upload.wikimedia.org/t.jpg",
                           sha256="3" * 64)])
    check("credits_md thumbnail", "Commons の縮小版 (幅 2400 px)" in md2 and "不一致" not in md2, True)
    # fetch without the network: the original answers 429 to the end, the thumbnail comes, the record is written
    import tempfile
    g = globals()
    real_api, real_get = g["api"], g["http_get"]
    thumb_page = {"query": {"pages": {"1": dict(page, imageinfo=[dict(
        page["imageinfo"][0], thumburl="https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Example.jpg/600px-Example.jpg")]),
        "2": {"title": "File:Gone.jpg", "imageinfo": [dict(page["imageinfo"][0],
              url="https://upload.wikimedia.org/wikipedia/commons/z/zz/Gone.jpg")]}}}}

    def fake_get(url, tries=5, wait=20.0):
        if "/thumb/" in url:
            return b"thumbnail-bytes"
        raise urllib.error.HTTPError(url, 429, "Too many requests", {}, None)
    try:
        g["api"], g["http_get"] = (lambda params: thumb_page), fake_get
        with tempfile.TemporaryDirectory() as td:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cmd_fetch(["File:Example.jpg", "File:Gone.jpg"], os.path.join(td, "o"), os.path.join(td, "p.json"), 600)
            recs = json.load(open(os.path.join(td, "p.json"), encoding="utf-8"))
            check("fallback: provenance written", [r["title"] for r in recs], ["File:Example.jpg"])
            check("fallback: source", recs[0].get("source"), "thumbnail")
            check("fallback: file", recs[0].get("file"), "600px-Example.jpg")
            check("fallback: failed file counted", rc, 1)
    finally:
        g["api"], g["http_get"] = real_api, real_get
    print("commons-image-fetch selftest:", "ALL PASS" if not fails else "FAIL")
    for f in fails:
        print("  " + f)
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Wikimedia Commons の画像をライセンス・作者・SHA-1 を確かめて取る")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("search")
    s.add_argument("words", nargs="+")
    s.add_argument("--limit", type=int, default=6)
    i = sub.add_parser("info")
    i.add_argument("titles", nargs="+")
    f = sub.add_parser("fetch")
    f.add_argument("--out", required=True)
    f.add_argument("--provenance")
    f.add_argument("--fallback-thumb", type=int, default=0, metavar="WIDTH",
                   help="原本が取れなかった file は Commons の縮小版 (この幅の px) を取る (0 = 取らない)")
    f.add_argument("titles", nargs="+")
    c = sub.add_parser("credits")
    c.add_argument("provenance")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.cmd == "search":
        return cmd_search(a.words, a.limit)
    if a.cmd == "info":
        return cmd_info(a.titles)
    if a.cmd == "fetch":
        return cmd_fetch(a.titles, a.out, a.provenance, a.fallback_thumb)
    if a.cmd == "credits":
        return cmd_credits(a.provenance)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
