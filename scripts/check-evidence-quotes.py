#!/usr/bin/env python3
"""check-evidence-quotes.py — 判定や調べものの記録 (JSON) に並ぶ「URL + 引いた語句」 の組について、 頁が開くかと、 語句が頁の原文に在るかを数え、 開かない URL と原文に無い語句を行で出す (HTML も PDF も、 取得と text 化 = page-text.py)。

なぜ存在するか: 文献を読んで判定する仕事 (別の窓や agent に頼む判定、 出典つきの表) の結果は、 根拠の URL と短い引用を
何十も持つ。 目で確かめると、 開かない URL と、 記憶から書いた「引用」 が残る。 手元の原文と照らす道具
(check-note-quotes.py・check-attributed-quotes.py) は、 原文が URL にある記録には使えない。

入力: JSON。 どの深さでもよい。 url の欄を持つ dict を全部拾い、 同じ dict の quote の欄 (文字列か、 その list) を照らす
      (欄の名は --url-key / --quote-key で替えられる)。 quote が無いか空の組は、 頁が開くかだけを見る。
照らし方: 語句も頁も、 英数字とかな漢字だけを残し、 小文字にし、 合字をほどいて比べる (空白・改行・引用符・ハイフンの違いは数えない)。
      語句の中の「…」 と「...」 は切れ目として、 断片ごとに照らす。
      ⚠️ タグは「< の直後が英字か /、 長さ 80 字まで」 だけを落とす。 `<[^>]+>` で落とすと、 PDF や OCR の text にある裸の
      不等号から次の > までの長い範囲が消えて、 在る語句が「見つからない」 になる (実測)。
範囲: 語句が頁に在ることしか言わない。 その語句が判定を支えるか、 文脈から切り離していないかは、 人か別の判定が読む。
      要旨の頁だけを引いた語句は、 本文の URL では見つからないことがある (その逆も)。

  python3 check-evidence-quotes.py result.json
  python3 check-evidence-quotes.py result.json --only arxiv.org --url-key link --quote-key phrase
  python3 check-evidence-quotes.py --selftest     # network なし

exit: 0 = 全部の頁が開き、 語句が全部在る / 1 = 開かない URL か、 原文に無い語句が在る / 2 = 入力の誤り
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAG = re.compile(r"</?[a-zA-Z][^<>]{0,80}>")


def page_text():
    spec = importlib.util.spec_from_file_location("page_text_shared", HERE / "page-text.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def squeeze(text: str) -> str:
    t = unicodedata.normalize("NFKC", TAG.sub("", text))            # NFKC = 合字と全角をほどく
    return "".join(c for c in t.lower() if c.isalnum())


def pairs(node, url_key: str, quote_key: str, where: str = "") -> list[tuple[str, str, list[str]]]:
    """[(場所, URL, [語句])]"""
    out = []
    if isinstance(node, dict):
        if isinstance(node.get(url_key), str) and node[url_key]:
            q = node.get(quote_key) or []
            out.append((where or "$", node[url_key], [x for x in ([q] if isinstance(q, str) else q) if x]))
        for k, v in node.items():
            out += pairs(v, url_key, quote_key, f"{where}.{k}" if where else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out += pairs(v, url_key, quote_key, f"{where}[{i}]")
    return out


def missing(quote: str, page: str) -> list[str]:
    """頁に無い断片"""
    return [f for f in re.split(r"…|\.\.\.", quote) if squeeze(f) and squeeze(f) not in page]


def check(items, read, workers: int = 6, tries: int = 2) -> tuple[list[str], int, int]:
    """(問題の行, 開いた URL の数, 照らした語句の数)。 read(url) -> 頁の text (例外 = 開かない)"""
    def one(u):
        err = ""
        for _ in range(tries):
            try:
                return squeeze(read(u)), ""
            except Exception as e:  # noqa: BLE001 (開かない頁 1 つで全体を止めない)
                err = str(e) or type(e).__name__
        return None, err

    urls = list(dict.fromkeys(u for _, u, _ in items))
    with ThreadPoolExecutor(workers) as ex:
        got = dict(zip(urls, ex.map(one, urls)))
    bad = [f"開かない: {u} ({got[u][1]})" for u in urls if got[u][0] is None]
    n = 0
    for where, u, quotes in items:
        if got[u][0] is None:
            continue
        for q in quotes:
            n += 1
            bad += [f"原文に無い: {where} | {u} | {f.strip()}" for f in missing(q, got[u][0])]
    return bad, sum(t is not None for t, _ in got.values()), n


def selftest() -> int:
    pages = {"https://example.test/a": "The ﬁrst result holds for n < 5 and the spec-\ntrometer was rebuilt; later x > 3 follows.",
             "https://example.test/b": "<p>An <b>upper</b> limit</p> 測定は 二回"}

    def read(u):
        return pages[u]

    data = [{"id": 1, "evidence": [{"url": "https://example.test/a", "quote": "first result … spectrometer was rebuilt"}, {"url": "https://example.test/b", "quote": "an upper limit"}]},
            {"id": 2, "evidence": [{"url": "https://example.test/a", "quote": "the spectrometer was new"}, {"url": "https://example.test/c", "quote": "x"}, {"url": "https://example.test/b"}]},
            {"id": 3, "evidence": {"url": "https://example.test/b", "quote": ["測定は二回", "三回"]}}]
    items = pairs(data, "url", "quote")
    assert len(items) == 6 and items[0][0] == "[0].evidence[0]", items
    bad, opened, n = check(items, read)
    assert opened == 2 and n == 5, (opened, n)
    assert len(bad) == 3 and bad[0].startswith("開かない: https://example.test/c") and "the spectrometer was new" in bad[1] and bad[2].endswith("三回"), bad
    # 裸の不等号の間が消えないこと。 対照 = 素朴なタグ落としでは同じ語句が消える
    assert missing("rebuilt; later", squeeze(pages["https://example.test/a"])) == []
    assert "rebuilt" not in re.sub(r"<[^>]+>", "", pages["https://example.test/a"]), "対照が対照になっていない"
    assert pairs([{"link": "u", "phrase": "p"}], "link", "phrase") == [("[0]", "u", ["p"])]
    print("selftest: ok")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", type=Path)
    ap.add_argument("--url-key", default="url")
    ap.add_argument("--quote-key", default="quote")
    ap.add_argument("--only", action="append", default=[], help="URL にこの文字列を含む組だけ (何回でも)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.file:
        ap.error("JSON の file が要る")
    try:
        data = json.loads(a.file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"読めない: {e}", file=sys.stderr)
        return 2
    items = [x for x in pairs(data, a.url_key, a.quote_key) if not a.only or any(o in x[1] for o in a.only)]
    if not items:
        print(f"{a.url_key} の欄を持つ組が 1 つも無い", file=sys.stderr)
        return 2
    pt = page_text()

    def read(u):
        r = pt.read_one(u, follow_frames=True)
        return "\n".join(r["lines"] + [x for f in r["frames"] for x in f["lines"]])

    bad, opened, n = check(items, read)
    print("\n".join(bad + [f"URL {len({u for _, u, _ in items})} (開いた {opened})、 語句 {n}、 問題 {len(bad)}"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
