#!/usr/bin/env python3
"""repo_path_mentions.py — 外に出す文 (メール・チャット) の中の「repo の中の path」 を拾い、 送る前に 1 行ずつ知らせる。

なぜ: 共著者への便に「詳細は `review/….md` にあります」 と書くと、 repo を読めない相手には「詳細は書かれていない」 のと同じになる
  (実測: 2 回、 どちらも相手から詳細を求める返事が来て往復が増えた)。 相手が読めるかは repo ごとの権限の話で、 文字だけでは
  決められない = 止めずに知らせる。 規則 = conventions/research-email.md#no-unreadable-paths。

何を拾うか:
  - `<dir>/<name>.<拡張子>` の形 (拡張子 = 手元の作業 file のもの)、 `~/…` で始まる path、 workspace の下の絶対 path。
  - URL の中 (`https://…`) は拾わない。 引用の行 (`>` で始まる行) も拾わない = 相手が書いた文か、 前に送った文。
  - workspace の repo に実物が在れば、 その repo の名を添える (無い path も出す = 書き間違いか、 別の機械の file)。

使い方:
    from repo_path_mentions import note_lines
    for line in note_lines(body, workspace=Path.home() / "work"): print(line)     # 無ければ空の list
    python3 repo_path_mentions.py --text-file body.txt --workspace ~/work          # 手で見る
    python3 repo_path_mentions.py --selftest
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

EXTS = ("md", "tex", "py", "sh", "yaml", "yml", "json", "txt", "bib", "csv", "tsv", "ipynb", "nb", "wl", "pdf", "ipe", "mjs", "js")
_URL_RE = re.compile(r"[a-z][a-z0-9+.-]*://\S+", re.I)
# 前が path の途中・メールの address・語の途中なら拾わない。 後ろは拡張子で終わること (「a.md です」 「a.md、」 は拾う)
_PATH_RE = re.compile(r"(?<![\w/@.~-])((?:~/|/)?(?:[\w.+-]+/)+[\w.+-]+\.(?:" + "|".join(EXTS) + r"))(?![\w/])", re.I)
MAX_ROWS = 8


def find_paths(text: str) -> list[str]:
    """本文の中の path (出た順、 重なりなし)。 引用の行と URL の中は見ない。"""
    out: list[str] = []
    for line in (text or "").splitlines():
        if line.lstrip().startswith(">"):
            continue
        for m in _PATH_RE.finditer(_URL_RE.sub(" ", line)):
            if m.group(1) not in out:
                out.append(m.group(1))
    return out


def repos_with(path: str, workspace: Path | None) -> list[str]:
    """workspace の直下の repo のうち、 その path の実物が在るものの名。"""
    if workspace is None:
        return []
    ws = Path(workspace).expanduser()
    p = Path(path).expanduser()
    try:
        if p.is_absolute():
            rel = p.resolve().relative_to(ws.resolve())
            return [rel.parts[0]] if len(rel.parts) > 1 and p.exists() else []
        if (ws / p).exists():     # <repo>/<path> の形
            return [p.parts[0]]
        return sorted(d.name for d in ws.iterdir() if (d / ".git").exists() and (d / p).exists())
    except (OSError, ValueError):
        return []


def note_lines(text: str, workspace: Path | None = None) -> list[str]:
    paths = find_paths(text)
    if not paths:
        return []
    out = [f"📁 本文に repo か手元の file の path が {len(paths)} 個ある = 宛先が全員それを開けるかを確かめる"
           " (開けないなら、 path でなく中身を添付か本文で渡す):"]
    for p in paths[:MAX_ROWS]:
        repos = repos_with(p, workspace)
        where = f"手元の repo = {', '.join(repos[:3])}" if repos else "手元の repo に見つからない"
        out.append(f"   - {p}  ({where})")
    if len(paths) > MAX_ROWS:
        out.append(f"   … ほか {len(paths) - MAX_ROWS} 個")
    return out


def _selftest() -> int:
    import tempfile
    ok = ng = 0

    def check(cond, name):
        nonlocal ok, ng
        ok, ng = (ok + 1, ng) if cond else (ok, ng + 1)
        print(f"  {'PASS' if cond else 'FAIL'}: {name}")

    check(find_paths("詳細は review/epsilon-audit.md にあります。") == ["review/epsilon-audit.md"], "和文の中の相対 path")
    check(find_paths("See `notes/a.tex`, and (docs/sub/b.py).") == ["notes/a.tex", "docs/sub/b.py"], "英文・記号つき")
    check(find_paths("~/work/proj/x.yaml と /tmp/y.txt") == ["~/work/proj/x.yaml", "/tmp/y.txt"], "~ と絶対 path")
    check(find_paths("https://example.org/papers/a.pdf と arxiv.org の話、 a.md だけ") == [], "URL の中と、 dir の無い名は拾わない")
    check(find_paths("> 前の便の review/x.md\n本文") == [], "引用の行は拾わない")
    check(find_paths("and/or 1/2 km/h TCP/IP foo@example.org/x") == [], "斜線のある普通の語は拾わない")
    check(find_paths("review/x.md と review/x.md") == ["review/x.md"], "同じ path は 1 回")
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        for r in ("proj-a", "proj-b"):
            (ws / r / ".git").mkdir(parents=True)
        (ws / "proj-a" / "review").mkdir()
        (ws / "proj-a" / "review" / "x.md").write_text("", encoding="utf-8")
        got = note_lines("review/x.md と proj-a/review/x.md と review/none.md", ws)
        check(len(got) == 4 and "proj-a" in got[1] and "proj-a" in got[2] and "見つからない" in got[3], "在る repo の名を添え、 無いものも出す")
        check(repos_with(str(ws / "proj-a" / "review" / "x.md"), ws) == ["proj-a"], "絶対 path からも repo の名")
        check(note_lines("普通の本文です。", ws) == [], "path が無ければ何も出さない")
        check(note_lines(" ".join(f"d/f{i}.md" for i in range(12)), ws)[-1].strip().startswith("… ほか 4"), "多いときは件数にたたむ")
    print(f"\nselftest: {ok} pass / {ng} fail")
    return 1 if ng else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="外に出す文の中の repo の path を拾う (止めない)")
    ap.add_argument("--text-file")
    ap.add_argument("--workspace")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return _selftest()
    text = Path(a.text_file).read_text(encoding="utf-8") if a.text_file else sys.stdin.read()
    print("\n".join(note_lines(text, Path(a.workspace) if a.workspace else None)) or "path は無い")
    return 0


if __name__ == "__main__":
    sys.exit(main())
