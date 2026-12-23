#!/usr/bin/env python3
"""rebase-candidate.py — 全文の候補を、 動いた今の土台の版の上に作り直す (前の土台と前の候補の差の塊を、 今の土台の同じ文にちょうど 1 回ずつ当てる)。

なぜ:
  保護された file を「全文の候補 + SHA-256」 で出して本人の答えを待つ間に、 他の session の commit で土台の版が動くことがある
  (実測)。 動いた版に古い全文をそのまま当てると、 その間に入った他の変更を黙って消す
  (conventions/multi-session-coordination.md#parallel-full-text-candidates)。 手で塊を探して当て直すと、 当たる位置を
  取り違えても気づかない。 この道具は、 前の土台と前の候補を行で比べて変わった塊を出し、 塊の前の文 (消す・置き換える行) が
  今の土台にちょうど 1 回現れるときだけ当てる。 足すだけの塊は、 前の行を錨にする。 2 回以上現れる塊 (`}` や空行の後に足した塊
  など) は、 塊の前後の変えていない行を錨に 1 行ずつ足し、 ちょうど 1 回になる最小の広さで当てる (前だけ・後だけ・両方の
  3 通りを試し、 指す位置が食い違えば止まる)。 1 つでも当たらない・広げても 1 か所に決まらない塊があれば何も書かずに止まる
  (推測で位置を選ばない)。

使い方:
  rebase-candidate.py <前の土台> <前の候補> <今の土台> <書き出す候補>
  rebase-candidate.py --selftest
終了値: 0 = 書いた / 1 = 当たらない塊があり書かなかった / 2 = 引数の誤り。
限界: 塊の前の文が今の土台で直されていれば止まる (= その塊は人が見て作り直す)。 よくある 2 つの形と手当て (実測):
  (1) 前の土台が手元に無い (候補の全文と、 作った時の元の版から候補への差分だけを置いた) → 候補の写しに差分を逆に当てて
      前の土台を作る (`cp <候補> <写し> && patch -R <写し> < <差分>`)。 それをこの道具の 1 つめの引数に渡す
  (2) 長い 1 行 (段落を 1 行に書く文書) の末尾に句を足しただけの塊で、 その行の前半が今の土台で直されていた → 前の候補の行が
      前の土台の行で始まるなら、 足した句 (前の候補の行から頭の前の土台の行を除いた残り) を今の行の末尾に付け直す。
      今の行の末尾が前の土台の行の末尾と同じか (句を付ける位置が動いていないか) を先に見る
  当てた結果の意味は見ない = 作り直した候補は
  SHA-256 が変わるので、 本人の答えを SHA-256 に結ぶ運用では見せ直す
  (conventions/agent-rule-ownership.md#owner-answer-in-another-window の 4)。
"""
from __future__ import annotations

import difflib
import sys
import tempfile
from pathlib import Path


WIDEN_MAX = 60  # 錨に足す行の数の上限 (これだけ同じ並びが続く file は、 人が見る)


def find_all(text: str, s: str) -> list[int]:
    at, out = text.find(s), []
    while at != -1:
        out.append(at)
        at = text.find(s, at + 1)
    return out


def widen(out: str, old_s: str, new_s: str, before: list[str], after: list[str]) -> tuple[str | None, int]:
    """2 回以上当たる old_s を、 前後の行を足して 1 か所に決める = (当てた全文 か None, 足した行の数)。

    before / after = 塊の前後の、 変えていない行 (前は近い順でなく文書の順)。 前の塊はもう当ててあるので、 前後の行は
    前の塊・次の塊の手前まで。 位置は old_s の始まりで比べる。"""
    for k in range(1, WIDEN_MAX + 1):
        spots = set()
        for nb, na in ((k, 0), (0, k), (k, k)):
            if (nb and nb > len(before)) or (na and na > len(after)):
                continue
            pre, post = "".join(before[len(before) - nb:]) if nb else "", "".join(after[:na])
            hits = find_all(out, pre + old_s + post)
            if len(hits) == 1:
                spots.add(hits[0] + len(pre))
        if len(spots) > 1:
            return None, k
        if spots:
            at = spots.pop()
            return out[:at] + new_s + out[at + len(old_s):], k
        if k > len(before) and k > len(after):
            break
    return None, 0


def rebase(old_base: str, old_cand: str, new_base: str) -> tuple[str | None, list[str]]:
    """(作り直した候補, 塊ごとの報告)。 当たらない塊があれば (None, 報告)。"""
    a, b = old_base.splitlines(True), old_cand.splitlines(True)
    out, notes = new_base, []
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    for x, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "equal":
            continue
        same_before = a[ops[x - 1][1]:ops[x - 1][2]] if x and ops[x - 1][0] == "equal" else []
        same_after = a[ops[x + 1][1]:ops[x + 1][2]] if x + 1 < len(ops) and ops[x + 1][0] == "equal" else []
        old_s, new_s = "".join(a[i1:i2]), "".join(b[j1:j2])
        if not old_s:  # 足すだけの塊 = 前の行を錨にする (先頭に足す塊は次の行を錨にする)
            if i1 > 0:
                anchor = a[i1 - 1]
                old_s, new_s = anchor, anchor + new_s
                same_before = same_before[:-1]  # 錨にした行は塊の側に入った
            elif a:
                anchor = a[0]
                old_s, new_s = anchor, new_s + anchor
                same_after = same_after[1:]
            else:
                return None, ["前の土台が空 = 錨が無い"]
        n, wide = len(find_all(out, old_s)), ""
        if n > 1:
            wider, k = widen(out, old_s, new_s, same_before, same_after)
            if wider is None:
                return None, notes + [f"止めた: 前の土台の {i1 + 1} 行目からの塊 ({tag}) が今の土台に {n} 回現れ、 前後の行を足しても"
                                      + ("指す位置が食い違う" if k else "1 か所に決まらない")]
            out, wide = wider, f"、 {n} 回現れるので前後 {k} 行を足して 1 か所に決めた"
        elif n == 0:
            return None, notes + [f"止めた: 前の土台の {i1 + 1} 行目からの塊 ({tag}) が今の土台に 0 回現れる (1 回でない)"]
        else:
            out = out.replace(old_s, new_s)
        notes.append(f"当てた: 前の土台の {i1 + 1}〜{max(i1 + 1, i2)} 行目 ({tag}{wide})")
    return out, notes


def selftest() -> int:
    bad = 0

    def check(label: str, ok: bool) -> None:
        nonlocal bad
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label)

    base = "a\nb\nc\nd\ne\n"
    cand = "a\nB\nc\nd\nd2\ne\n"  # b を直し、 d の後に 1 行足した
    moved = "x\na\nb\nc\nd\ne\nz\n"  # 他の変更 = 先頭と末尾に 1 行ずつ
    out, _ = rebase(base, cand, moved)
    check("動いた土台に塊を当て、 他の変更 (先頭・末尾の行) を残す", out == "x\na\nB\nc\nd\nd2\ne\nz\n")
    out, notes = rebase(base, cand, "a\nb2\nc\nd\ne\n")
    check("塊の前の文が今の土台で直されていれば止まる (書かない)", out is None and "0 回" in notes[-1])
    out, notes = rebase(base, cand, "a\nb\nc\nb\nd\ne\n")
    check("2 回現れる塊は、 前後の行で 1 か所に決まれば当てる", out == "a\nB\nc\nb\nd\nd2\ne\n" and "2 回" in notes[0] and "1 行" in notes[0])
    out, notes = rebase(base, cand, "a\nb\nx\ny\nb\nc\nd\ne\n")
    check("前の行と後の行が別の場所を指せば止まる (書かない)", out is None and "食い違う" in notes[-1])
    out, notes = rebase(base, cand, base + base)
    check("前後の行を足しても 1 か所に決まらなければ止まる", out is None and "決まらない" in notes[-1])
    fn = "def f():\n    x\n\n\ndef g():\n    y\n\n\ndef h():\n    z\n"
    out, notes = rebase(fn, fn.replace("    y\n\n\n", "    y\n\n\ndef new():\n    w\n\n\n"), "# top\n" + fn + "\n\n# end\n")
    check("空行の後に足した塊を、 元の場所に当てる",
          out == "# top\n" + fn.replace("    y\n\n\n", "    y\n\n\ndef new():\n    w\n\n\n") + "\n\n# end\n")
    out, _ = rebase("a\nq\nm\nq\nz\n", "a\nQ1\nm\nQ2\nz\n", "0\na\nq\nm\nq\nz\n")
    check("同じ行を 2 か所で別々に直した候補を、 取り違えずに当てる", out == "0\na\nQ1\nm\nQ2\nz\n")
    out, _ = rebase(base, "top\n" + base, "x\n" + base)
    check("先頭に足す塊は次の行を錨にする", out == "x\ntop\na\nb\nc\nd\ne\n")
    out, _ = rebase(base, base, "q\n")
    check("差の無い候補は今の土台をそのまま返す", out == "q\n")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        for name, text in (("ob", base), ("oc", cand), ("nb", moved)):
            (p / name).write_text(text, encoding="utf-8")
        rc = main([str(p / "ob"), str(p / "oc"), str(p / "nb"), str(p / "out")])
        check("CLI: 書いて 0 で終わる", rc == 0 and (p / "out").read_text(encoding="utf-8") == "x\na\nB\nc\nd\nd2\ne\nz\n")
        (p / "nb").write_text("a\nb2\nc\nd\ne\n", encoding="utf-8")
        rc = main([str(p / "ob"), str(p / "oc"), str(p / "nb"), str(p / "out2")])
        check("CLI: 当たらなければ 1 で終わり、 書かない", rc == 1 and not (p / "out2").exists())
    print("selftest:", "ok" if not bad else f"{bad} FAIL")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if argv == ["--selftest"]:
        return selftest()
    if len(argv) != 4 or any(a.startswith("-") for a in argv):
        print(__doc__.split("\n\n")[0], file=sys.stderr)
        print("使い方: rebase-candidate.py <前の土台> <前の候補> <今の土台> <書き出す候補>", file=sys.stderr)
        return 2
    texts = [Path(x).read_text(encoding="utf-8") for x in argv[:3]]
    out, notes = rebase(*texts)
    for n in notes:
        print(n)
    if out is None:
        print("書かなかった (当たらない塊を人が見て作り直す)", file=sys.stderr)
        return 1
    Path(argv[3]).write_text(out, encoding="utf-8")
    print(f"書いた: {argv[3]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
