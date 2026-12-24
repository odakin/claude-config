#!/usr/bin/env python3
"""google-form-outline.py — 届いた Google フォームの全ページの設問・選択肢・分岐・中のリンクを、 答えを入れずに 1 回の GET で読む (標準ライブラリだけで動く)

用途: 「フォームに答えてください」「様式はフォームの中から落としてください」 という依頼を記録する turn で、 フォームの先まで見る。
画面では 1 ページずつしか出ず、 次のページは答えないと開かないが、 viewform の頁の HTML には全ページの設問が入っている
(FB_PUBLIC_LOAD_DATA_、 読み方の正本 = conventions/google-forms-automation.md)。 回答者を組織内に限ったフォームでも、
ログインなしの GET で読めるものがある = 「ログインの内側だから読めない」 と書く前に 1 回打つ (#read-before-saying-login)。

読むだけ: GET しか打たない。 回答も下書きも送らない。 開く先は forms.gle と docs.google.com/forms だけ。

使い方:
  google-form-outline.py URL [URL ...]      ページごとの設問・選択肢・分岐・リンク・画像の有無
  google-form-outline.py URL --links        中のリンクだけ (様式・別紙を探すとき。 1 行 1 本)
  google-form-outline.py --html FILE        ログイン済みの browser で保存した viewform の HTML を読む
  google-form-outline.py URL --json         機械用
  google-form-outline.py --selftest         合成データだけで検査する (network に出ない)

終了値 (URL が複数なら、 いちばん大きい値):
  0 読めた / 3 回答の受付が終わっている / 4 ログインが要る (browser で開いて --html で読む) / 5 フォームでない・読めない / 2 引数の誤り

⚠️ 画像の中の字は読めない = 「🖼 画像」 の印が出た設問は、 画面で見る (対象の事項の表が画像で貼ってあることがある)。
⚠️ リンクの先の file を取るのは別の道具 (取る前に持ち主と名前を見る、 取った後は downloaded-file-scan.py)。
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

OK, USAGE, CLOSED, LOGIN, UNREADABLE = 0, 2, 3, 4, 5
TIMEOUT = 20
KIND = {0: "短文", 1: "長文", 2: "1 つ選ぶ", 3: "一覧から選ぶ", 4: "いくつでも", 5: "目盛り", 6: "説明", 7: "表で選ぶ",
        8: "ページ", 9: "日付", 10: "時刻", 11: "画像", 12: "動画", 13: "file を出す"}
SECTION = 8
LINK = re.compile(r"https?://[^\s\"'<>\\）」』】]+")


class FormError(Exception):
    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def allowed(url: str) -> bool:
    """開いてよい先か。 https の forms.gle か docs.google.com/forms だけ (本文から拾った URL を渡す道具なので、 先を絞る)。"""
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and (u.netloc == "forms.gle" or (u.netloc == "docs.google.com" and u.path.startswith("/forms/")))


class _Guard(urllib.request.HTTPRedirectHandler):
    """転送の先も同じ範囲に絞る。 ログイン画面へ飛ばされたら、 開かずに LOGIN と言う。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).netloc == "accounts.google.com":
            raise FormError(LOGIN, "ログインが要る")
        if not allowed(newurl):
            raise FormError(UNREADABLE, "フォームの外へ転送された: " + newurl.split("?")[0][:100])
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str) -> tuple[str, str]:
    """(最後の URL, HTML)。 読めない理由は FormError の code に分ける。"""
    if not allowed(url):
        raise FormError(USAGE, "Google フォームの URL でない (forms.gle / docs.google.com/forms だけを開く)")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.build_opener(_Guard).open(req, timeout=TIMEOUT) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise FormError(LOGIN, f"ログインが要る (HTTP {e.code})") from e
        raise FormError(UNREADABLE, f"HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise FormError(UNREADABLE, f"取れない: {type(e).__name__}") from e


def load(page: str, url: str = "") -> list:
    """HTML から FB_PUBLIC_LOAD_DATA_ の配列を取る。"""
    if "/closedform" in url:
        raise FormError(CLOSED, "回答の受付が終わっている")
    m = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*", page)
    if not m:
        if "accounts.google.com" in page and "viewform" not in page:
            raise FormError(LOGIN, "ログインが要る")
        raise FormError(UNREADABLE, "設問のデータが頁に無い (フォームでない・回答済み・ログインの画面)")
    try:
        data, _ = json.JSONDecoder().raw_decode(page[m.end():])
    except ValueError as e:
        raise FormError(UNREADABLE, "設問のデータを読めない") from e
    if not (isinstance(data, list) and len(data) > 1 and isinstance(data[1], list)):
        raise FormError(UNREADABLE, "設問のデータの形が違う")
    return data


def at(x, *path):
    """入れ子の配列を安全に引く。 無ければ None。"""
    for i in path:
        if not isinstance(x, list) or i >= len(x):
            return None
        x = x[i]
    return x


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, list):
        for y in x:
            yield from strings(y)


def links_of(x) -> list[str]:
    """設問の中の全部のリンク。 google.com/url?q= の包みはほどく。 順を保って重複を除く。"""
    out = []
    for s in strings(x):
        for u in LINK.findall(html.unescape(s)):
            u = u.rstrip(".,;)。、")
            p = urllib.parse.urlsplit(u)
            if p.netloc.endswith("google.com") and p.path == "/url":
                q = urllib.parse.parse_qs(p.query)
                u = (q.get("q") or q.get("url") or [u])[0]
            if u not in out:
                out.append(u)
    return out


def text(s) -> str:
    return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""


def outline(data: list) -> dict:
    """{title, intro, links, pages: [{title, note, links, next, items: [{q, note, kind, required, options, links, image}]}]}"""
    form = data[1]
    items = at(form, 1) or []
    title = text(at(form, 8)) or text(at(data, 3))
    names = {q[0]: text(at(q, 1)) or "(題の無いページ)" for q in items if at(q, 3) == SECTION}
    fixed = {-1: "最初へ戻る", -2: "次のページへ", -3: "送信へ"}   # -2 は実測、 -1 と -3 は推定

    def goto(v):
        return fixed.get(v) or (f"「{names[v][:40]}」 へ" if v in names else "")

    pages = [{"title": "", "note": text(at(form, 0)), "links": links_of([at(form, 0), at(form, 24)]), "next": "", "items": []}]
    for q in items:
        kind = at(q, 3)
        note, links = text(at(q, 2)), links_of([at(q, 1), at(q, 2), at(q, 11), at(q, 12), at(q, 4)])
        image = bool(at(q, 9)) or kind == 11 or bool(at(q, 6)) and kind in (11, 12)
        if kind == SECTION:
            # 区切りの 5 番目 = 前のページを終えた後の行き先 (実測 = 既定では、 この区切り自身の id か -2 が入る)
            pages[-1]["next"] = "" if at(q, 5) in (None, q[0], -2) else goto(at(q, 5))
            pages.append({"title": names.get(q[0], ""), "note": note, "links": links, "next": "", "items": []})
            continue
        subs = at(q, 4) or []
        options = [{"label": text(at(o, 0)) or "(その他)", "next": goto(at(o, 2))} for o in (at(subs, 0, 1) or []) if isinstance(o, list)]
        pages[-1]["items"].append({"q": text(at(q, 1)) or "(題の無い項目)", "note": note, "kind": KIND.get(kind, f"種類 {kind}"),
                                   "required": any(bool(at(s, 2)) for s in subs), "options": options, "links": links, "image": image})
    every = []
    for p in pages:
        for u in p["links"] + [u for i in p["items"] for u in i["links"]]:
            if u not in every:
                every.append(u)
    return {"title": title, "links": every, "pages": pages}


def render(o: dict) -> str:
    out = [f"# {o['title'] or '(題の無いフォーム)'}", f"ページ {len(o['pages'])}・設問 {sum(len(p['items']) for p in o['pages'])}・中のリンク {len(o['links'])}"]
    for n, p in enumerate(o["pages"], 1):
        out.append(f"\n## {n} ページ目" + (f": {p['title']}" if p["title"] else ""))
        if p["note"]:
            out.append("  " + p["note"])
        out += [f"  🔗 {u}" for u in p["links"]]
        for i in p["items"]:
            out.append(f"- {i['q']}  [{i['kind']}{'・必須' if i['required'] else ''}]" + (" 🖼 画像 (中の字は読めない = 画面で見る)" if i["image"] else ""))
            if i["note"]:
                out.append("    " + i["note"])
            out += [f"    ・{x['label']}" + (f" → {x['next']}" if x["next"] else "") for x in i["options"]]
            out += [f"    🔗 {u}" for u in i["links"]]
        if p["next"]:
            out.append(f"  (このページの後 → {p['next']})")
    return "\n".join(out)


def selftest() -> int:
    n = [0, 0]

    def check(cond, name):
        n[0] += 1
        if not cond:
            n[1] += 1
            print("NG", name)

    sheet = "https://docs.google.com/spreadsheets/d/SYNTHETIC/edit?usp=sharing&amp;x=1"
    items = [
        [1, "所属", None, 3, [[11, [["A 学科", None, None, None, 0], ["B 学科", None, None, None, 0]], 1]], None, None, None, None, None, None, [None, "所属"]],
        [2, "当てはまる\nものがありますか", None, 2, [[12, [["有", None, -2, None, 0], ["無", None, 50, None, 0]], 1]], None, None, None, None, [["IMG", None, [10, 10, 0]]], None, None],
        [40, "様式", "別紙ダウンロード先", 8, None, 40, None, None, None, None, None, [None, "<b>様式</b>"],
         [None, f'<a href="{sheet}">別紙ダウンロード先</a> <a href="https://www.google.com/url?q=https://example.org/a.docx&amp;sa=D">例</a>']],
        [50, "確認", None, 8, None, -2],
        [3, "相違ありません", None, 4, [[13, [["はい", None, None, None, 0]], 0]]],
        [4, "自由に", None, 1, [[14, None, 0]]],
        [60, "使わないページ", None, 8, None, -3],
    ]
    data = [None, ["はじめに https://example.org/intro。", items, None, None, None, None, None, None, "合成のフォーム"], "/forms", "x"]
    page = "<script>var FB_PUBLIC_LOAD_DATA_ = " + json.dumps(data, ensure_ascii=False) + ";</script><p>viewform</p>"
    o = outline(load(page, "https://docs.google.com/forms/d/e/x/viewform"))
    check(o["title"] == "合成のフォーム" and len(o["pages"]) == 4, "題とページの数")
    p1, p2, p3, _ = o["pages"]
    check([i["q"] for i in p1["items"]] == ["所属", "当てはまる ものがありますか"] and p1["items"][0]["required"], "1 ページ目の設問・必須")
    check([x["next"] for x in p1["items"][1]["options"]] == ["次のページへ", "「確認」 へ"], "選択肢の分岐の行き先")
    check(p1["items"][1]["image"] and not p1["items"][0]["image"], "画像の印")
    check(p2["links"] == [html.unescape(sheet), "https://example.org/a.docx"], "答えないと開かないページのリンク (&amp; を戻す・google.com/url の包みをほどく)")
    check(o["links"][0] == "https://example.org/intro" and len(o["links"]) == 3, "説明文のリンク (句点を含めない)・全体の一覧")
    check((p1["next"], p2["next"], p3["next"]) == ("", "", "送信へ"), "ページの後の行き先 (既定の 2 つの形は出さない)")
    check([i["kind"] for i in p3["items"]] == ["いくつでも", "長文"], "最後のページ")
    r = render(o)
    check("🔗 " + html.unescape(sheet) in r and "・無 → 「確認」 へ" in r and "🖼" in r and "3 ページ目: 確認" in r, "表示")

    def code(f, *a):
        try:
            f(*a)
        except FormError as e:
            return e.code
        return OK

    check(code(load, page, "https://docs.google.com/forms/d/e/x/closedform") == CLOSED, "受付の終わったフォーム")
    check(code(load, "<html>ふつうの頁</html>", "https://docs.google.com/forms/d/e/x/viewform") == UNREADABLE, "設問の無い頁を「設問 0」 と読まない")
    check(code(load, '<a href="https://accounts.google.com/x">login</a>', "") == LOGIN, "ログインの頁")
    check(code(load, "FB_PUBLIC_LOAD_DATA_ = [1, ", "") == UNREADABLE, "途中で切れたデータ")
    check(code(load, "FB_PUBLIC_LOAD_DATA_ = [null, 3];", "") == UNREADABLE, "形の違うデータ")
    for u, want in (("https://forms.gle/abc", True), ("https://docs.google.com/forms/d/e/x/viewform", True), ("http://forms.gle/abc", False),
                    ("https://docs.google.com/spreadsheets/d/x", False), ("https://forms.gle.example.org/x", False), ("https://example.org/forms/", False)):
        check(allowed(u) is want, "開いてよい先: " + u)
    check(code(fetch, "https://example.org/x") == USAGE, "範囲の外は開かずに断る")
    g = _Guard()
    check(code(g.redirect_request, None, None, 302, "", {}, "https://accounts.google.com/ServiceLogin") == LOGIN, "転送: ログインの画面は開かない")
    check(code(g.redirect_request, None, None, 302, "", {}, "https://example.org/x?t=1") == UNREADABLE, "転送: 範囲の外は開かない")
    print(f"google-form-outline selftest: {n[0] - n[1]}/{n[0]} PASS")
    return 1 if n[1] else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*", metavar="URL")
    ap.add_argument("--html", metavar="FILE", help="保存した viewform の HTML を読む (network に出ない)")
    ap.add_argument("--links", action="store_true", help="中のリンクだけ")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if bool(a.urls) == bool(a.html):
        ap.error("URL か --html FILE のどちらかを渡す")
    worst, out = OK, []
    for src in a.urls or [a.html]:
        try:
            if a.html:
                with open(src, encoding="utf-8", errors="replace") as f:
                    o = outline(load(f.read()))
            else:
                last, page = fetch(src)
                o = outline(load(page, last))
        except (FormError, OSError) as e:
            code = getattr(e, "code", UNREADABLE)
            worst = max(worst, code)
            print(f"⚠️ {src}: {e}", file=sys.stderr)
            out.append({"source": src, "error": str(e), "code": code})
            continue
        out.append({"source": src, **o})
        if not a.json:
            print("\n".join(o["links"]) if a.links else render(o))
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    return worst


if __name__ == "__main__":
    sys.exit(main())
