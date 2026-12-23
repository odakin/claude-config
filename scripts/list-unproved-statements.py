#!/usr/bin/env python3
"""list-unproved-statements.py — LaTeX の原稿の定理・命題・補題・系を 1 つずつ並べ、 後ろに証明らしい文が無いもの (主張だけの候補) に印を付ける (読むだけ)。

用途:
  - 「この原稿は X を証明した」 と書く・数える前。 主張の文と印字された証明は別のもので、 番号つきの命題が並んでいると、
    証明が無いことに気づかずに「証明済み」 に数える (実測: 命題が続けて並ぶ節で、 主張だけの命題をまとめて「証明した」 と
    数え、 検収で差し戻された)。
  - 付録や命題を別の原稿へ移すとき、 単位ごとの「証明が印字されているか」 の列の下書き (latex.md#companion-paper-split)。

判定 (候補を出すだけ。 印の付いた行も付かない行も、 本文を開いて決める):
  - 主張の環境 = \\newtheorem で宣言された環境 (別名を含む) のうち、 名が定義・仮定・注意・例・記法でないもの。
  - ✅ = 直後 (次の主張・見出しの前) に proof 環境か「Proof」「証明」 で始まる行がある。
  - 📄 = proof の印は無いが、 直後に地の文がまとまって在る (既定 200 字以上) = 地の文の証明かもしれない。 後ろの文の頭を出すので、 読んで決める
    (次の命題の準備の文が続いているだけのことがある = 実測。 📄 を証明の数に入れない)。
  - 📚 = 環境の題か本文に \\cite がある = 引用で済ませている候補。
  - ⚠️ = どれも無い = 主張だけの候補。 証明が主張の前や別の節に在ることもある = 「proof of Proposition N」 の類を label で引く
    (label を参照する proof が在れば ✅ にして、 その行を出す)。
  - 原稿の証明が、 主張だけの命題を \\ref で使っていれば「使っている所」 に並べる = そこから先も証明が閉じていない。

usage:
    python3 list-unproved-statements.py main.tex [--min-chars 200] [--all] [--json]
    python3 list-unproved-statements.py --selftest

既定では ⚠️ と 📄 の行を出し、 ほかは件数だけ。 --all で全部の行。 comment (% 以降・comment 環境・\\iffalse) と \\end{document} の後は読まない。
\\input / \\include の file も辿る。 exit は 0 (読む道具)、 file が無ければ 2。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

NOT_CLAIM = re.compile(r"defin|assum|remark|example|notation|convention|hypothes|axiom|problem|exercise|question|"
                       r"定義|仮定|注意|注$|例|記法|公理|問|課題", re.I)
# \newtheorem が .sty の中に在って読めないときのための、 よくある環境名 (見出し = 頭を大文字にした名)
BUILTIN = {name: name.capitalize() for name in ("theorem", "lemma", "proposition", "corollary")}
NEWTHEOREM = re.compile(r"\\newtheorem\*?\s*\{([^}]+)\}\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
SECTION = re.compile(r"\\(?:part|chapter|section|subsection|subsubsection|appendix|bibliography)\b")
PROOF_WORD = re.compile(r"^\s*(?:\\(?:noindent|emph|textit|textbf|paragraph|subparagraph)\s*\{?\s*)*(?:\{\\(?:bf|it)\s*)?"
                        r"(?:Proof\b|証明)", re.M)
PROOF_BEGIN = re.compile(r"\\begin\{proof\}(?:\[([^\]]*)\])?")
LABEL = re.compile(r"\\label\{([^}]+)\}")
REF = re.compile(r"\\(?:eq|c|C|auto|labelc)?ref\{([^}]+)\}")


def strip_comments(line: str) -> str:
    return re.sub(r"(?<!\\)%.*$", "", line)


def drop_block(line: str, skip: bool):
    """comment 環境と \\iffalse … \\fi の中を空にする (実測: comment 環境の中の古い補題を、 今の補題と二重に数えた)。"""
    if skip:
        m = re.search(r"\\end\{comment\}|\\fi\b", line)
        return (line[m.end():], False) if m else ("", True)
    m = re.search(r"\\begin\{comment\}|\\iffalse\b", line)
    return (line[:m.start()], True) if m else (line, False)


def load(path: Path, seen=None):
    """(file, 行番号, comment を落とした行) の並び。 \\input を辿る。"""
    seen = seen if seen is not None else set()
    rp = path.resolve()
    if rp in seen:
        return []
    seen.add(rp)
    out, skip = [], False
    for i, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
        line = strip_comments(raw)
        line, skip = drop_block(line, skip)
        m = re.search(r"\\(?:input|include)\{([^}]+)\}", line)
        if m:
            for cand in (path.parent / m.group(1), path.parent / (m.group(1) + ".tex")):
                if cand.is_file():
                    out += load(cand, seen)
                    break
        out.append((str(path), i, line))
        if "\\end{document}" in line:
            break
    return out


def analyse(lines, min_chars=200):
    text = "\n".join(l for _, _, l in lines)
    starts, pos = [], 0
    for _, _, l in lines:
        starts.append(pos)
        pos += len(l) + 1

    def where(p):
        lo, hi = 0, len(starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if starts[mid] <= p:
                lo = mid
            else:
                hi = mid - 1
        return lines[lo][0], lines[lo][1]

    envs = dict(BUILTIN)
    envs.update({a: b for a, b in NEWTHEOREM.findall(text)})
    claims = {e: n for e, n in envs.items() if not NOT_CLAIM.search(n) and not NOT_CLAIM.search(e)}
    begin = re.compile(r"\\begin\{(" + "|".join(re.escape(e) for e in envs) + r")\*?\}")
    items = []
    for m in begin.finditer(text):
        end = text.find("\\end{%s" % m.group(1), m.end())
        if end < 0:
            continue
        items.append((m.start(), text.find("}", end) + 1, m.group(1), text[m.end():end]))
    rows = []
    proofs = []
    for m in PROOF_BEGIN.finditer(text):
        e = text.find("\\end{proof}", m.end())
        proofs.append((m.start(), e if e > 0 else len(text), m.group(1) or ""))
    for k, (a, b, env, body) in enumerate(items):
        if env not in claims:
            continue
        stop = items[k + 1][0] if k + 1 < len(items) else len(text)
        sec = SECTION.search(text, b, stop)
        gap = text[b:sec.start() if sec else stop]
        labels = LABEL.findall(body)
        title = re.match(r"\s*\[([^\]]*(?:\[[^\]]*\][^\]]*)*)\]", body)
        prose = len(re.sub(r"\s+", " ", LABEL.sub("", gap)).strip())
        remote = [where(pa) for pa, pb, opt in proofs
                  if not (b <= pa < b + len(gap)) and set(REF.findall(opt)) & set(labels)]
        if PROOF_BEGIN.search(gap) or PROOF_WORD.search(gap) or remote:
            mark = "✅"
        elif "\\cite" in body:
            mark = "📚"
        elif prose >= min_chars:
            mark = "📄"
        else:
            mark = "⚠️"
        f, ln = where(a)
        rows.append({"mark": mark, "file": f, "line": ln, "kind": claims[env], "title": title.group(1) if title else "",
                     "labels": labels, "prose_after": prose, "proof_elsewhere": remote,
                     "span": (a, b), "head": re.sub(r"\s+", " ", LABEL.sub("", body)).strip()[:90],
                     "after": re.sub(r"\s+", " ", LABEL.sub("", gap)).strip()[:110]})
    for r in rows:
        r["used_at"] = []
        if r["mark"] == "⚠️" and r["labels"]:
            for m in REF.finditer(text):
                if set(m.group(1).split(",")) & set(r["labels"]) and not r["span"][0] <= m.start() < r["span"][1]:
                    r["used_at"].append(where(m.start())[1])
        r.pop("span")
    return rows


def report(rows, show_all):
    n = {k: sum(r["mark"] == k for r in rows) for k in ("✅", "📄", "📚", "⚠️")}
    print("主張 %d 件: ✅ 証明の印 %d / 📄 地の文が続く (読んで決める) %d / 📚 引用 %d / ⚠️ 主張だけの候補 %d"
          % (len(rows), n["✅"], n["📄"], n["📚"], n["⚠️"]))
    for r in rows:
        if show_all or r["mark"] in ("⚠️", "📄"):
            extra = "  使っている所 = 行 %s" % ", ".join(map(str, r["used_at"])) if r["used_at"] else ""
            print("%s %s:%d  %s%s  (後ろの地の文 %d 字)%s\n      %s" % (
                r["mark"], Path(r["file"]).name, r["line"], r["kind"], " [%s]" % r["title"] if r["title"] else "",
                r["prose_after"], extra, r["head"]))
            if r["mark"] == "📄":
                print("      後ろの文: " + r["after"])


def selftest() -> int:
    long = "We argue as follows. " * 15
    tex = r"""\newtheorem{thm}{Theorem}
\newtheorem{prop}[thm]{Proposition}
\newtheorem{dfn}[thm]{Definition}
\begin{document}
\begin{dfn} A thing. \end{dfn}
\begin{thm}\label{t:env} One. \end{thm}
\begin{proof} Done. \end{proof}
\begin{prop}\label{p:bare} Two. \end{prop}

\begin{prop}[Theorem 3 of~\cite{x}] Three. \end{prop}
\begin{prop}\label{p:prose} Four. \end{prop}
""" + long + r"""
By Proposition~\ref{p:bare} this holds.
\begin{prop}\label{p:far} Five. \end{prop}
% \begin{proof} commented out \end{proof}
\begin{comment}
\begin{prop} Obsolete. \end{prop}
\end{comment}
\section{Proofs}
\begin{proof}[Proof of Proposition~\ref{p:far}] Later. \end{proof}
\begin{thm} Six. \end{thm}
\noindent\textbf{Proof.} By hand.
\end{document}
\begin{thm} After the end. \end{thm}
"""
    with tempfile.TemporaryDirectory() as d:
        Path(d, "t.tex").write_text(tex, encoding="utf-8")
        lines = load(Path(d, "t.tex"))
    rows = analyse(lines)
    got = [r["mark"] for r in rows]
    want = ["✅", "⚠️", "📚", "📄", "✅", "✅"]
    ok = got == want
    bare = next(r for r in rows if "p:bare" in r["labels"])
    ok2 = len(bare["used_at"]) == 1
    # 対照 = 閾値を上げると地の文の証明も候補に落ちる (📄 が字数で決まっていることの確かめ)
    ok3 = [r["mark"] for r in analyse(lines, min_chars=5000)][3] == "⚠️"
    print("selftest:", "PASS" if ok and ok2 and ok3 else "FAIL %s %s %s %s" % (got, ok, ok2, ok3))
    return 0 if ok and ok2 and ok3 else 1


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("tex", nargs="?")
    ap.add_argument("--min-chars", type=int, default=200, help="地の文の証明とみなす、 後ろの字数の下限 (既定 200)")
    ap.add_argument("--all", action="store_true", help="全部の行を出す")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.tex or not Path(a.tex).is_file():
        print("file が無い: %s" % a.tex, file=sys.stderr)
        return 2
    rows = analyse(load(Path(a.tex)), a.min_chars)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        report(rows, a.all)
    return 0


if __name__ == "__main__":
    sys.exit(main())
