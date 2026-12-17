#!/usr/bin/env python3
"""owner-words-in-record.py — ある session で本人が打った発言が、 記録の file に逐語で在るかを数え、 無い発言を出す (引き継ぎ・締めの一覧の漏れ探し)。

なぜ: 引き継ぎの「発言は全部記録にある」 を、 覚えている発言の何句かを記録で引いて確かめると、 思い出さなかった発言は引かれない
(実測: 覚えている句を引いて「無いのはこれだけ」 と書いた一覧に、 別の漏れがあった)。 会話記録の側から全部を取り出して引く。
使う場面 = 引き継ぎを受け取る側 (指揮所・検収係) の 1 行 (conventions/closing-sweep.md#dialogue-list-intake)。 渡す側の締めで、 候補ごとの処分の file と一緒に照らすのは
session-reply-knowledge-report.py --owner-verbatim --check。 逆の向き (記録に写した引用が原文どおりか) は check-attributed-quotes.py。

使い方:
  owner-words-in-record.py --session <id か id の頭 8 字> [--session …] --record <file> [--record <file> …]
                           [--since <UTC の時刻>] [--until <UTC の時刻>] [--quiet]
  owner-words-in-record.py --selftest
  発言の読み方 = scripts/lib/owner_turn.py (本人が打った文だけ。 別の session の message・hook の文・skill の本文は入らない)。
  `/` で始まる発言 (slash command) と、 文字の無い発言は数えない。
  空白・句読点・括弧の違いと、 全角と半角の違いは同じとみなす。 発言がそのまま無ければ、 文ごとに引く。
出力: 発言の数と、 そのまま在る / 文に分ければ全部在る / 無い文がある の数。 無い文は頭 60 字を出す (--quiet で出さない)。
  出るのは本人の発言そのもの = 記録に写すかは、 置き場 (共有か個人か) の規則で決める。 相槌・操作の頼みのように写さなくてよい発言もある。
終了値: 0 = 全部在る / 1 = 無い文がある / 2 = 使い方の誤り・会話記録が見つからない・数えた発言が 0 件 (= 確かめていない)。
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

PUNCT = re.compile(r"[\s、。,.．，・!?！？「」『』()（）\[\]［］\"'“”‘’`*]+")
MIN_CHARS = 4          # これより短い片 (「はい」 など) は、 文に分けたときに引かない


def norm(s: str) -> str:
    return PUNCT.sub("", unicodedata.normalize("NFKC", s)).lower()


def sentences(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[。\n?？!！]+", text) if len(norm(p)) >= MIN_CHARS]


def countable(text: str) -> bool:
    return bool(norm(text)) and not text.lstrip().startswith("/")


def compare(texts: list[str], record: str) -> dict:
    """本人の発言の列と記録の全文 → {"whole": 数, "split": 数, "missing": [(発言の番号, [無い文, …]), …]}"""
    rec, out = norm(record), {"whole": 0, "split": 0, "missing": []}
    for k, t in enumerate(texts):
        if norm(t) in rec:
            out["whole"] += 1
            continue
        gone = [s for s in sentences(t) if norm(s) not in rec]
        if sentences(t) and not gone:
            out["split"] += 1
        else:
            out["missing"].append((k, gone or [t.strip()]))
    return out


def selftest() -> int:
    record = "| 1 | 「表 12 の単位は秒で合う」 | 答え |\n本人: 「題を直して。 図は右へ。」 と、 「よさそう」"
    cases = [
        ("全角の数字と記号の違いは同じとみなす", ["表１２の単位は秒で合う？"], (1, 0, 0)),
        ("文に分ければ全部在る", ["図は右へ。\n題を直して"], (0, 1, 0)),
        ("無い発言を見つける", ["よさそう", "下の式の記号は何"], (1, 0, 1)),
        ("長い発言のうち 1 文だけが無い", ["題を直して。 脚注は消して"], (0, 0, 1)),
        ("空の記録では全部が無い", ["よさそう"], (0, 0, 1)),
    ]
    bad = 0
    for name, texts, want in cases:
        r = compare(texts, "" if name.startswith("空") else record)
        got = (r["whole"], r["split"], len(r["missing"]))
        ok = got == want
        bad += not ok
        print("OK" if ok else "NG", name, "" if ok else f"期待 {want} 実際 {got}")
    r = compare(["題を直して。 脚注は消して"], record)["missing"]
    ok = r == [(0, ["脚注は消して"])]
    bad += not ok
    print("OK" if ok else "NG", "無い文だけを返す", "" if ok else r)
    ok = not countable("/wrap") and not countable(" 。 ") and countable("はい")
    bad += not ok
    print("OK" if ok else "NG", "slash command と文字の無い発言は数えない")
    print("全部通った" if not bad else f"{bad} 件が落ちた")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", action="append", default=[])
    ap.add_argument("--record", action="append", default=[])
    ap.add_argument("--since", default="")
    ap.add_argument("--until", default="")
    ap.add_argument("--quiet", action="store_true", help="無い文を出さず、 数だけ")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.session or not a.record:
        ap.error("--session と --record が要る")
    import owner_turn as ot
    record = ""
    for f in a.record:
        p = Path(f).expanduser()
        if not p.is_file():
            print(f"記録の file が無い: {f}", file=sys.stderr)
            return 2
        record += p.read_text(encoding="utf-8", errors="replace") + "\n"
    total, rc = 0, 0
    for sid in a.session:
        path = ot.transcript_for(sid)
        if not path:
            print(f"会話記録が 1 つに決まらない: {sid}", file=sys.stderr)
            return 2
        es = [e for e in ot.owner_entries(path) if countable(e["text"])]
        es = [e for e in es if (not a.since or str(e["ts"]) >= a.since) and (not a.until or str(e["ts"]) < a.until)]
        r = compare([e["text"] for e in es], record)
        total += len(es)
        print(f"{sid[:8]}: 本人の発言 {len(es)} 件 = そのまま在る {r['whole']} / 文に分ければ全部在る {r['split']} / 無い文がある {len(r['missing'])}")
        for k, gone in r["missing"]:
            rc = 1
            if not a.quiet:
                print(f"  {str(es[k]['ts'])[:16]}  " + " ‖ ".join(s[:60] for s in gone[:3]) + (f" ほか {len(gone) - 3} 文" if len(gone) > 3 else ""))
    if not total:
        print("数えた発言が 0 件 = 確かめていない (id・期間を見直す)", file=sys.stderr)
        return 2
    return rc


if __name__ == "__main__":
    sys.exit(main())
