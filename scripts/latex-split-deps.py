#!/usr/bin/env python3
"""latex-split-deps.py — 原稿の一部 (節・\\input の file) を別の文書へ移す前に、 移すと切れる参照・引用と、 移した文の中で旧い入れ物を指す語を列挙する (読むだけ)。

用途:
  - 付録や補足を別論文 (companion paper) へ移す、 あるいは Supplemental Material へ移す前の計画。
    移す範囲を決めた時点で、 次の 4 つを一度に出す:
      A. 残る側 → 移す側の label への参照 (移した後に引用か別の式へ付け替える必要がある箇所)
      B. 移す側 → 残る側の label への参照 (移した先で xr の接頭辞と「of Ref. [..]」 が要る箇所)
      C. 移す側だけが使う引用 key (文献が一緒に移る)
      D. 移す側の文で、 旧い入れ物を指す語 ("the main text" / "this appendix" / "Supplemental Material" ほか)
    B と D は移した後の付け替えの一覧、 A は残る側の付け替えの一覧になる (latex.md#companion-paper-split)。
  - 移す先が、 自分の preamble を持つ既にある原稿のとき (--into): 移す側が使う macro・環境を 2 つの preamble で比べる:
      E. 移す先の preamble に定義が無いもの (package が定義していることはある。 どこにも無ければ組版のエラーになる)
      F. 両方に定義が在って中身が違うもの (エラーは出ない。 別の記号や別の番号が黙って印字されうる = 1 つずつ読む)
      G. 移す側と移す先の両方に在る label
    macro の定義の中で使う macro も辿る (via = 移す側が直に使うのでなく、 この macro を通して使うもの)。
  - 移した後の検査は build の未定義参照と verify-verbatim-move.py が持つ。 この script は移す前の地図だけを出す。

usage:
    python3 latex-split-deps.py main.tex --move-section "Title of a section" [--move-section ...] [--move-file part.tex ...] [--into other/main.tex] [--json]
    python3 latex-split-deps.py --selftest

- main.tex から \\input / \\include を辿り、 見つかった file をすべて読む (見つからない input は警告して飛ばす)。
- --move-section は \\section{...} の見出しの文字列 (大文字小文字・前後の空白は無視) で、 その見出しから次の \\section・\\appendix・\\bibliography・\\end{document} の手前までを移す側とする。
- --move-file は file 全体を移す側とする (\\input で入る付録など)。
- 参照の命令 = \\ref \\eqref \\cref \\Cref \\autoref \\pageref \\labelcref と、 preamble で `\\newcommand{\\X}{\\eqref}` のように参照の命令の別名にした macro (自動で拾う。 拾えないものは --ref-macro X)。
- \\ref・\\eqref の引数は 1 つの label として読む (LaTeX は comma を区切りにしない = comma を含む label がある)。 comma で分けるのは \\cref の類だけ。
- 定義は \\newcommand の類 (その別名も)・\\def・\\let・\\DeclareMathOperator・\\NewDocumentCommand の類・\\newtheorem・\\newenvironment を、 preamble と、 preamble が \\input する file から読む (.sty の中は読まない)。
- comment (% 以降と comment 環境) は読まない。 exit は常に 0 (計画の道具)。 見出しが見つからなければ exit 2。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

REF_CMDS = ["ref", "eqref", "cref", "Cref", "autoref", "pageref", "labelcref"]
CONTAINER_WORDS = re.compile(
    r"\b(?:main text|this appendix|these appendices|the present appendix|supplemental material|this supplement)\b", re.I)


def strip_comments(text: str) -> str:
    """% 以降と comment 環境の中を消す (行数は変えない)。"""
    out, inside = [], False
    for line in text.split("\n"):
        if inside:
            inside = not re.match(r"\s*\\end\{comment\}", line)
            out.append("")
            continue
        m = re.search(r"(?<!\\)%", line)
        line = line[:m.start()] if m else line
        if re.match(r"\s*\\begin\{comment\}", line):
            inside, line = True, ""
        out.append(line)
    return "\n".join(out)


def _group(text: str, i: int) -> tuple[str, int] | None:
    """text[i] の { に対応する } までの中身と、 その次の位置。"""
    if i >= len(text) or text[i] != "{":
        return None
    depth, j = 0, i
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        j += 1
        if not depth:
            return text[i + 1:j - 1], j
    return None


def _squeeze(s: str) -> str:
    """比べるために空白を除く。 macro の名前を終わらせる空白 (\\mathbb C) は 1 つ残す。"""
    s = re.sub(r"(\\[A-Za-z@]+)\s+(?=[A-Za-z@])", "\\1\0", s)
    return re.sub(r"\s+", "", s).replace("\0", " ")


def definitions(text: str) -> dict[str, str]:
    """preamble の定義 {名前: 引数の形 + 中身 (空白を除く)}。 名前は \\ つきの macro か、 環境の名前。 後の定義が勝つ。"""
    text = strip_comments(text).split(r"\begin{document}")[0]
    kinds = {"newcommand": 1, "renewcommand": 1, "providecommand": 1, "DeclareMathOperator": 1, "DeclareRobustCommand": 1,
             "NewDocumentCommand": 2, "RenewDocumentCommand": 2, "ProvideDocumentCommand": 2, "DeclareDocumentCommand": 2,
             "newenvironment": 2, "renewenvironment": 2, "newtheorem": 1}
    for m in re.finditer(r"\\(?:newcommand\*?\s*\{?|def\s*|let\s*)\\([A-Za-z]+)\}?\s*=?\s*\{?"
                         r"\\(?:newcommand|renewcommand|providecommand)\b\}?", text):
        kinds[m.group(1)] = 1               # \newcommand の別名 (\nc など)
    head = re.compile(r"\\(%s)\*?\s*(?:\{\s*(\\?[A-Za-z@]+\*?)\s*\}|(\\[A-Za-z@]+))|\\(def|let)\s*(\\[A-Za-z@]+)"
                      % "|".join(sorted(kinds, key=len, reverse=True)))
    out: dict[str, str] = {}
    for m in head.finditer(text):
        kind, name, i = m.group(1) or m.group(4), m.group(2) or m.group(3) or m.group(5), m.end()
        if kind == "let":
            v = re.match(r"\s*=?\s*(\\[A-Za-z@]+|\S)", text[i:])
            out[name] = "let" + (v.group(1) if v else "")
            continue
        if kind == "def":
            j = text.find("{", i)
            g = _group(text, j) if j >= 0 else None
            if g:
                out[name] = _squeeze(text[i:j]) + "{" + _squeeze(g[0]) + "}"
            continue
        parts, need = [], kinds[kind]
        while True:
            while i < len(text) and text[i].isspace():
                i += 1
            if i < len(text) and text[i] == "[":
                j = text.find("]", i)
                if j < 0:
                    break
                parts.append(_squeeze(text[i:j + 1]))
                i = j + 1
                continue
            g = _group(text, i) if need else None
            if g is None:
                break
            parts.append("{" + _squeeze(g[0]) + "}")
            i, need = g[1], need - 1
        if need == 0 and not (kind.lower().startswith("provide") and name in out):
            out[name] = "".join(parts)
    return out


def preamble(tree: list[tuple[Path, str]]) -> str:
    """tree の頭の file の preamble と、 そこから \\input する file の本文。"""
    pre = strip_comments(tree[0][1]).split(r"\begin{document}")[0]
    names = {n.strip() for n in re.findall(r"\\(?:input|include)\{([^}]+)\}", pre)}
    return pre + "\n" + "\n".join(strip_comments(x) for p, x in tree[1:] if p.name in names or p.stem in names)


def compare_preambles(moved: str, src: dict[str, str], dst: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """moved が使う macro・環境 (と、 その定義の中で使う macro) について、 dst に無いものと、 中身の違うもの。"""
    count: dict[str, int] = {}
    for n in re.findall(r"\\[A-Za-z@]+", moved) + re.findall(r"\\begin\{([A-Za-z@]+\*?)\}", moved):
        count[n] = count.get(n, 0) + 1
    via, queue = {n: "" for n in count}, sorted(count)
    while queue:
        n = queue.pop(0)
        for inner in re.findall(r"\\[A-Za-z@]+", src.get(n, "")):
            if inner not in via:
                via[inner] = n
                queue.append(inner)
    missing, differ = [], []
    for n in sorted(via):
        row = dict(name=n, uses=count.get(n, 0), via=via[n], source=src.get(n, "(not in the source preamble)"))
        if n in src and n not in dst:
            missing.append(row)
        elif n in dst and dst[n] != src.get(n):
            differ.append({**row, "target": dst[n]})
    return missing, differ


def ref_aliases(text: str) -> list[str]:
    pat = r"\\(?:newcommand|renewcommand|providecommand)\*?\s*\{?\\([A-Za-z]+)\}?\s*\{\\(%s)\}" % "|".join(REF_CMDS)
    names = [m.group(1) for m in re.finditer(pat, text)]
    names += [m.group(1) for m in re.finditer(r"\\def\\([A-Za-z]+)\{\\(?:%s)\}" % "|".join(REF_CMDS), text)]
    return names


def load_tree(root: Path) -> list[tuple[Path, str]]:
    """root から \\input / \\include を辿った file の (path, 本文) の列。"""
    seen, order = set(), []

    def visit(p: Path):
        if p in seen:
            return
        seen.add(p)
        text = p.read_text(encoding="utf-8")
        order.append((p, text))
        for m in re.finditer(r"\\(?:input|include)\{([^}]+)\}", strip_comments(text)):
            name = m.group(1).strip()
            cand = [p.parent / name, p.parent / (name + ".tex")]
            hit = next((c for c in cand if c.is_file()), None)
            if hit is None:
                print(f"warning: input not found: {name} (from {p.name})", file=sys.stderr)
                continue
            visit(hit.resolve())

    visit(root.resolve())
    return order


def section_spans(text: str) -> list[tuple[str, int, int]]:
    """(見出し, 開始, 終了) の列。 終了 = 次の \\section・\\appendix・\\bibliography・\\end{document}。"""
    stops = [m.start() for m in re.finditer(r"\\section\*?\{|\\appendix\b|\\bibliography\{|\\end\{document\}", text)]
    spans = []
    for m in re.finditer(r"\\section\*?\{", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        title = re.sub(r"\s+", " ", text[m.end():i - 1]).strip()
        end = next((s for s in stops if s > m.start()), len(text))
        spans.append((title, m.start(), end))
    return spans


def analyse(root: Path, move_sections: list[str], move_files: list[str], extra_ref: list[str], into: Path | None = None) -> dict:
    files = load_tree(root)
    alltext = "\n".join(strip_comments(t) for _, t in files)
    cmds = REF_CMDS + ref_aliases(alltext) + extra_ref
    many = {"cref", "Cref", "labelcref"}
    many |= {n for n in ref_aliases(alltext) if re.search(r"\\%s\}?\s*\{\\(?:cref|Cref|labelcref)\}" % n, alltext)}
    ref_re = re.compile(r"\\(%s)\*?\{([^}]+)\}" % "|".join(sorted(set(cmds), key=len, reverse=True)))
    want = {s.strip().lower() for s in move_sections}
    mfiles = {(root.parent / f).resolve() for f in move_files} | {(root.parent / (f + ".tex")).resolve() for f in move_files}
    stripped = {p: strip_comments(raw) for p, raw in files}   # comment を消しても行数は変わらない
    moved, stay = [], []          # (path, offset, text) の断片。 offset は stripped の中の位置
    found = set()
    for p, _ in files:
        t = stripped[p]
        if p in mfiles:
            moved.append((p, 0, t))
            continue
        cuts = []
        for title, a, b in section_spans(t):
            if title.lower() in want:
                found.add(title.lower())
                cuts.append((a, b))
        pos = 0
        for a, b in cuts:
            stay.append((p, pos, t[pos:a])); moved.append((p, a, t[a:b])); pos = b
        stay.append((p, pos, t[pos:]))
    missing = sorted(want - found)
    if missing:
        return {"error": "section not found: " + "; ".join(missing)}

    def where(p: Path, base: int, frag: str, i: int) -> str:
        line = stripped[p][:base + i].count("\n") + 1
        return f"{p.name}:{line}"

    def labels(parts):
        return {m.group(1) for _, _, t in parts for m in re.finditer(r"\\label\{([^}]+)\}", t)}

    def refs(parts):
        for p, base, t in parts:
            for m in ref_re.finditer(t):
                for key in m.group(2).split(",") if m.group(1) in many else [m.group(2)]:
                    ctx = re.sub(r"\s+", " ", t[max(0, m.start() - 60):m.end() + 20])
                    yield key.strip(), where(p, base, t, m.start()), ctx

    def cites(parts):
        return {k.strip() for _, _, t in parts for m in re.finditer(r"\\cite[a-zA-Z]*\*?(?:\[[^]]*\])*\{([^}]+)\}", t) for k in m.group(1).split(",")}

    lm, ls = labels(moved), labels(stay)
    a = [dict(label=k, at=w, context=c) for k, w, c in refs(stay) if k in lm]
    b = [dict(label=k, at=w, context=c) for k, w, c in refs(moved) if k in ls]
    words = []
    for p, base, t in moved:
        for m in CONTAINER_WORDS.finditer(t):
            words.append(dict(word=m.group(0), at=where(p, base, t, m.start()),
                              context=re.sub(r"\s+", " ", t[max(0, m.start() - 50):m.end() + 30])))
    extra = {}
    if into is not None:
        target = load_tree(into)
        missing, differ = compare_preambles("\n".join(x for _, _, x in moved), definitions(preamble(files)), definitions(preamble(target)))
        extra = {"into": into.name, "E_missing_in_target": missing, "F_defined_differently": differ,
                 "G_labels_in_target": sorted(lm & labels([(p, 0, strip_comments(x)) for p, x in target]))}
    return {**extra, "files": [p.name for p, _ in files], "moved_labels": len(lm), "staying_labels": len(ls),
            "A_stay_to_moved": a, "B_moved_to_stay": b,
            "C_cites_only_moved": sorted(cites(moved) - cites(stay)),
            "D_container_words": words, "labels_in_both": sorted(lm & ls)}


def report(r: dict) -> str:
    out = [f"files read: {', '.join(r['files'])}", f"labels: moved {r['moved_labels']}, staying {r['staying_labels']}"]
    for key, head in [("A_stay_to_moved", "A. staying text -> moved labels (repoint in the source document)"),
                      ("B_moved_to_stay", "B. moved text -> staying labels (xr prefix + citation in the new document)")]:
        out.append(f"\n{head}: {len(r[key])}")
        out += [f"  {x['at']}  {x['label']}  | {x['context']}" for x in r[key]]
    out.append(f"\nC. citations used only in the moved part: {len(r['C_cites_only_moved'])}")
    out += ["  " + k for k in r["C_cites_only_moved"]]
    out.append(f"\nD. words naming the old container in the moved part: {len(r['D_container_words'])}")
    out += [f"  {x['at']}  \"{x['word']}\"  | {x['context']}" for x in r["D_container_words"]]
    if "into" in r:
        def how(x):
            return f"via {x['via']}" if x["via"] else f"{x['uses']} uses"
        out.append(f"\nE. used in the moved part, not defined in the preamble of {r['into']} (a package may define it): {len(r['E_missing_in_target'])}")
        out += [f"  {x['name']} ({how(x)})  source: {x['source'][:90]}" for x in r["E_missing_in_target"]]
        out.append(f"\nF. defined differently in {r['into']} (it compiles and may print something else; read each): {len(r['F_defined_differently'])}")
        out += [f"  {x['name']} ({how(x)})  source: {x['source'][:90]}  |  target: {x['target'][:90]}" for x in r["F_defined_differently"]]
        out.append(f"\nG. labels of the moved part that {r['into']} also defines: {len(r['G_labels_in_target'])}")
        out += ["  " + k for k in r["G_labels_in_target"]]
    if r["labels_in_both"]:
        out.append("\nlabels defined on both sides (fix before moving): " + ", ".join(r["labels_in_both"]))
    return "\n".join(out)


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "main.tex").write_text(
            "\\newcommand{\\er}{\\eqref}\n\\begin{document}\n"
            "\\section{Intro}\\label{sec:intro}\nSee Appendix~\\ref{app:x} and \\er{eq:x}. % \\ref{app:y}\n"
            "Also \\cite{common}.\n\\begin{equation}a\\label{eq:a}\\end{equation}\n"
            "\\appendix\n\\section{Extra part}\n\\label{app:x}\nThis appendix uses \\er{eq:a} of Sec.~\\ref{sec:intro} and \\cite{only,common}.\n"
            "\\begin{equation}b\\label{eq:x}\\end{equation}\n"
            "\\input{part}\n\\section{Kept}\\label{app:k}\nKept \\cref{eq:y,eq:a}.\n\\bibliography{refs}\n\\end{document}\n",
            encoding="utf-8")
        (d / "part.tex").write_text("\\section{Other}\\label{app:y}\nIn the main text \\ref{sec:intro}.\n"
                                    "\\begin{equation}c\\label{eq:y}\\end{equation}\n", encoding="utf-8")
        r = analyse(d / "main.tex", ["extra part"], ["part.tex"], [])
        ok = True

        def expect(cond, msg):
            nonlocal ok
            print(("PASS " if cond else "FAIL ") + msg)
            ok &= bool(cond)
        expect(sorted(x["label"] for x in r["A_stay_to_moved"]) == ["app:x", "eq:x", "eq:y"],
               "A lists staying refs into moved labels, through the \\er alias and a \\cref list, not the comment")
        expect(sorted(x["label"] for x in r["B_moved_to_stay"]) == ["eq:a", "sec:intro", "sec:intro"],
               "B lists moved refs into staying labels, from the section and the moved file")
        expect(r["C_cites_only_moved"] == ["only"], "C lists citations only in the moved part")
        expect(sorted(x["word"].lower() for x in r["D_container_words"]) == ["main text", "this appendix"], "D lists container words, case-insensitive")
        expect(all(x["at"].startswith(("main.tex:", "part.tex:")) for x in r["A_stay_to_moved"] + r["B_moved_to_stay"]), "locations carry file:line")
        expect(analyse(d / "main.tex", ["no such"], [], []).get("error", "").startswith("section not found"), "unknown section is an error")
        a_lines = {x["at"] for x in r["A_stay_to_moved"]}
        expect(a_lines == {"main.tex:4", "main.tex:14"}, "line numbers count from the file start")
        (d / "src.tex").write_text(r"""\newcommand{\nc}{\newcommand}
\nc{\C}{\mathscr{C}}
\nc{\inner}{x}
\nc{\outer}{\inner y}
\nc{\same}[1]{ {#1} }
\newtheorem{theorem}{Theorem}
\newtheorem{lemma}[theorem]{Lemma}
\newtheorem{fact}[theorem]{Fact}
\def\gone#1{g#1}
\begin{document}
\section{Body}
See \ref{prop: one, two}.
\begin{comment}
old \ref{prop: one, two} \label{dead}
\end{comment}
\section{Moved}\label{sec:m}
\begin{lemma}\label{prop: one, two}$\C\outer\same{a}\gone b$\end{lemma}
\begin{fact}f\end{fact}
\begin{comment}
\label{dead2} \unused
\end{comment}
\end{document}
""", encoding="utf-8")
        (d / "dst.tex").write_text(r"""\newcommand{\C}{\mathbb C}
\newcommand{\inner}{z}
\newcommand{\outer}{\inner y}
\newcommand{\same}[1]{{#1}}
\newtheorem{theorem}{Theorem}
\newtheorem{lemma}{Lemma}
\begin{document}\section{T}\label{sec:m}\end{document}
""", encoding="utf-8")
        q = analyse(d / "src.tex", ["moved"], [], [], d / "dst.tex")
        expect([x["at"] for x in q["A_stay_to_moved"]] == ["src.tex:12"] and q["moved_labels"] == 2,
               "a comma inside a \\ref label is part of the label, and comment environments are not read")
        expect([x["name"] for x in q["E_missing_in_target"]] == ["\\gone", "fact"],
               "E lists macros and environments that the target preamble lacks")
        expect([(x["name"], x["via"]) for x in q["F_defined_differently"]] == [("\\C", ""), ("\\inner", "\\outer"), ("lemma", "")],
               "F lists same-name definitions that differ, also through an outer macro, and ignores spacing")
        expect(q["G_labels_in_target"] == ["sec:m"], "G lists labels that both documents define")
        expect("into" not in analyse(d / "src.tex", ["moved"], [], []), "without --into only A-D are reported")
    print("ALL PASS" if ok else "SOME FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root", nargs="?")
    ap.add_argument("--move-section", action="append", default=[])
    ap.add_argument("--move-file", action="append", default=[])
    ap.add_argument("--ref-macro", action="append", default=[])
    ap.add_argument("--into", help="移す先の、 既にある原稿の main の .tex")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.root or not (a.move_section or a.move_file):
        ap.error("root .tex and at least one --move-section or --move-file are required")
    r = analyse(Path(a.root), a.move_section, a.move_file, a.ref_macro, Path(a.into) if a.into else None)
    if "error" in r:
        print(r["error"], file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else report(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
