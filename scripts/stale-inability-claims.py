#!/usr/bin/env python3
"""stale-inability-claims.py — 経路の台帳に行ができた後も、 ほかの文書に残っている「できない・読めない・本人だけ」 の文を並べる (読むだけ・止めない)。

外部サービスの新しい経路を作った session は、 台帳とその作業の文書は直すが、 同じ対象を別の文脈で述べた文 (自動で読まれる
CLAUDE.md・別 repo の規約・開いている TODO・同じ file の別の節) を残しやすい。 残った文を読んだ次の agent は「できない」 を
信じて、 作業を本人に戻す (実測。 1 つの対象の古い文が 3〜6 か所に散っていた)。 規則 = conventions/machine-route-first.md#stale-inability-sweep。

使い方:
  stale-inability-claims.py --config <json> [--row '<対象の語>' …] [--changed [<rev>]] [--all-dates]
  stale-inability-claims.py --selftest

- --row    台帳の行の 1 列目 (か別名) にその語がある行だけ。 --changed は、 その rev (既定 HEAD) から変わった台帳の行だけ
  (commit した後に見るなら `--changed HEAD~1`)。 どちらも無ければ全部の行。
- 出すのは、 **対象の名・「できない」 の類の語・誰がを言う語 (Claude・agent・本人・user・機械 など) が同じ文に在り、 その行を最後に
  書いた日が、 台帳の行の日付より前**の文。 誰がの語を条件にしないと、 道具の仕様の文 (「この option では取れない」) が大半になる (実測)。
  台帳の行の日付 = 最後の列 (状態) の最初の日付、 無ければその行を最後に書いた日。 --all-dates は日付で絞らない。
  暗号化した file (git-crypt) の行は書いた日を引けない = 「日付なし」 として、 絞らずに出す。
- 出た文は候補で、 判定ではない: 今も正しい文 (送信は本人、 など) は承知済みの一覧に理由つきで足す。 語が別の対象を指すこともある。

config (json、 個人層に置く。 path は root から):
  root     repo の並ぶ dir (既定 = config の 2 つ上)
  ledger   台帳の md (表の 1 列目 = 対象の名)
  files    見る file の glob の list
  exclude  外す path の正規表現の list (過去の記録・archive・計画)
  skip_text 中身に当たれば file ごと見ない正規表現 (例 = 閉じた TODO の status の行)
  aliases  {"<1 列目に在る語>": ["別名", …]}
  generic  対象の名として使わない語の list (「検索」 など、 どこにでも在る語)
  actors   誰がの語に足す語の list (持ち主の呼び名など)
  ack      承知済みの一覧の file (1 行 = `<path の一部> :: <文の一部>  # 理由`)

終了値: 0 = 出し終えた (候補が在っても) / 2 = config か台帳を読めない。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CANNOT = re.compile(
    r"できない|出来ない|不可能|読めない|見えない|開けない|書けない|届かない|取れない|叩けない|使えない|経路(?:が|は)?\s*(?:無|な)[いし]"
    r"|専権|本人(?:だけ|のみ)|(?:user|ユーザー) (?:だけ|のみ|経由)|手動のみ|画面(?:で|から)しか|貼ってもらう|に貼る")
ACTORS = ["Claude", "agent", "user", "ユーザー", "本人", "機械", "自動", "専権", "経路"]
DATE = re.compile(r"20\d\d-\d\d-\d\d")
SPLIT = re.compile(r"[/／、・()（）〔〕「」=:：|,]| の |\s{2,}")


def clean(cell: str) -> str:
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    return re.sub(r"<a id=[^>]*></a>|[*`]|⚠️", "", cell).strip()


def names_of(cell: str, aliases: dict, generic) -> list[str]:
    """1 列目から、 文の中で探す名を作る (英字は 4 字以上、 和字は 3 字以上。 どこにでも在る語は外す)。"""
    text = clean(cell)
    out = []
    for w in SPLIT.split(text):
        w = w.strip()
        if w and w not in generic and len(w) >= (4 if w.isascii() else 3) and not w.isdigit():
            out.append(w)
    for k, more in (aliases or {}).items():
        if k.lower() in text.lower():
            out += more
    return sorted(set(out), key=len, reverse=True)


def rows_of(text: str) -> list[tuple[int, list[str]]]:
    """md の表の行 (行番号, 列の list)。 見出しと罫線の行は外す。"""
    out, lines = [], text.split("\n")
    for i, l in enumerate(lines):
        if not l.startswith("|") or re.match(r"^\|[\s:|-]+\|?$", l):
            continue
        if i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?$", lines[i + 1]):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))]
        if len(cells) >= 3:
            out.append((i + 1, cells))
    return out


def sentences(line: str) -> list[str]:
    return [x for x in re.split(r"(?<=。)", line) if x.strip()]


def find_claims(files: dict, names: list[str], actors=()) -> list[tuple[str, int, str]]:
    """{path: 中身} から、 名・「できない」 の類の語・誰がの語が同じ文に在る所を返す。"""
    if not names:
        return []
    who = re.compile("|".join(re.escape(x) for x in [*ACTORS, *actors]), re.I)
    rx = re.compile("|".join(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])" if n.isascii() else re.escape(n) for n in names), re.I)
    out = []
    for path, text in files.items():
        for i, line in enumerate(text.split("\n"), 1):
            if not CANNOT.search(line):     # 速い方の条件を先に
                continue
            for s in sentences(line):
                if CANNOT.search(s) and rx.search(s) and who.search(re.sub(r"[\w./-]+\.(?:md|py|sh|yaml|json)\S*", "", s)):
                    out.append((path, i, s.strip()))
    return out


def acked(path: str, sentence: str, acks: list[tuple[str, str]]) -> bool:
    return any(p in path and t in sentence for p, t in acks)


def read_acks(text: str) -> list[tuple[str, str]]:
    out = []
    for l in text.split("\n"):
        body = l.split("  #", 1)[0].strip()
        if body and not body.startswith("#") and " :: " in body:
            p, t = body.split(" :: ", 1)
            out.append((p.strip(), t.strip()))
    return out


# ------------------------------------------------------------------ git (読むだけ)
def git(cwd: Path, *a: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else ""


def line_date(root: Path, rel: str, line: int) -> str:
    """その行を最後に書いた日 (YYYY-MM-DD)。 未 commit・git の外なら空。"""
    f = root / rel
    out = git(f.parent, "blame", "-L", f"{line},{line}", "--porcelain", "--", f.name)
    m = re.search(r"^author-time (\d+)$", out, re.M)
    if not m or out.startswith("0000000"):
        return ""
    import datetime
    return datetime.datetime.fromtimestamp(int(m.group(1))).strftime("%Y-%m-%d")


def changed_lines(ledger: Path, rev: str) -> set[int]:
    out = git(ledger.parent, "diff", "-U0", rev, "--", ledger.name)
    got: set[int] = set()
    for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", out, re.M):
        a, n = int(m.group(1)), int(m.group(2) or 1)
        got.update(range(a, a + n))
    return got


def run(root: Path, cfg: dict, only: list[str], changed: str | None, all_dates: bool) -> list[str]:
    ledger = root / cfg["ledger"]
    rows = rows_of(ledger.read_text(encoding="utf-8"))
    if changed is not None:
        hit = changed_lines(ledger, changed)
        rows = [r for r in rows if r[0] in hit]
    skip = [re.compile(x) for x in cfg.get("exclude", [])]
    closed = re.compile(cfg["skip_text"], re.M) if cfg.get("skip_text") else None
    files = {}
    for g in cfg["files"]:
        for f in sorted(root.glob(g)):
            rel = f.relative_to(root).as_posix()
            if rel in files or f == ledger or not f.is_file() or any(x.search(rel) for x in skip):
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):      # 鍵の掛かった file・binary は見ない
                continue
            if CANNOT.search(text) and not (closed and closed.search(text)):
                files[rel] = text
    ack_file = root / cfg["ack"] if cfg.get("ack") else None
    acks = read_acks(ack_file.read_text(encoding="utf-8")) if ack_file and ack_file.exists() else []
    generic, dates, lines, total, known, looked = set(cfg.get("generic", [])), {}, [], 0, 0, 0
    done: set[tuple[str, int, str]] = set()
    for n, cells in rows:
        names = names_of(cells[0], cfg.get("aliases", {}), generic)
        if only and not any(o.lower() in x.lower() for o in only for x in [clean(cells[0]), *names]):
            continue
        looked += 1
        found = [c for c in find_claims(files, names, cfg.get("actors", [])) if c not in done]
        if not found:
            continue
        m = DATE.search(cells[-1])
        since = m.group(0) if m else line_date(root, cfg["ledger"], n)
        block = []
        for path, i, s in found:
            if acked(path, s, acks):
                known += 1
                continue
            if (path, i) not in dates:
                dates[(path, i)] = line_date(root, path, i)
            d = dates[(path, i)]
            if all_dates or not since or not d or d < since:
                done.add((path, i, s))
                block.append(f"  {path}:{i} ({d or '日付なし'}) {s[:220]}")
        if block:
            total += len(block)
            lines += [f"■ {clean(cells[0])[:60]} (台帳 {n} 行、 {since or '日付なし'} から)"] + block
    lines.append(f"-- 古いかもしれない文 {total} / 見た台帳の行 {looked} / 「できない」 の類の語のある file {len(files)} / 承知済み {known}")
    return lines


def selftest() -> int:
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
        print(("  PASS: " if cond else "  FAIL: ") + label)

    led = "| サイト | 用途 | 状態 |\n|---|---|---|\n| **架空ポータル** (Kakuu、 掲示) | 読む | 2030-05-01 実装、 2030-06-01 直し |\n| 検索 | x | y |\n"
    rows = rows_of(led)
    check([r[0] for r in rows] == [3, 4], "T1: 見出しと罫線を外して、 行番号つきで読む")
    names = names_of(rows[0][1][0], {"架空ポータル": ["規則の頁"]}, {"掲示"})
    check(set(names) == {"架空ポータル", "Kakuu", "規則の頁"}, "T2: 名は区切りで割り、 別名を足し、 どこにでも在る語を外す")
    check(names_of("検索", {}, {"検索"}) == [], "T3: 名が残らない行は何も探さない")
    files = {"a.md": "架空ポータルは Claude には読めない。 別の話。\n架空ポータルを読む。 Claude は別のものができない。\nkakuu は user 専権\n本人は Kakuuma ができない\nKakuu の option では色を取れない",
             "b.md": "規則の頁は開けないので、 本人に貼ってもらう。"}
    got = find_claims(files, names)
    check([(p, i) for p, i, _ in got] == [("a.md", 1), ("a.md", 3), ("b.md", 1)],
          "T4: 3 つが同じ文に在るときだけ (隣の文の「できない」・名を含む別の語・誰がの無い仕様の文は拾わない)")
    check(got[0][2] == "架空ポータルは Claude には読めない。", "T5: 出すのはその文だけ")
    acks = read_acks("# 説明\nb.md :: 規則の頁は開けない  # 今も本人\n")
    check(acked("x/b.md", got[2][2], acks) and not acked("a.md", got[0][2], acks), "T6: 承知済みは path と文の両方で当てる")

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
               "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}

        def g(*a, when="2030-01-01T00:00:00 +0000"):
            subprocess.run(["git", "-C", td, "-c", "init.defaultBranch=main", *a], check=True, capture_output=True,
                           env={**env, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
        g("init", "-q")
        (root / "old.md").write_text("架空ポータルは Claude には読めない。\n", encoding="utf-8")
        g("add", "-A"); g("commit", "-qm", "a", when="2030-04-01T00:00:00 +0000")
        (root / "new.md").write_text("架空ポータルの送信は本人だけ。\n", encoding="utf-8")
        (root / "led.md").write_text(led, encoding="utf-8")
        (root / "old-archive.md").write_text("架空ポータルは Claude には読めない。\n", encoding="utf-8")
        g("add", "-A"); g("commit", "-qm", "b", when="2030-06-02T00:00:00 +0000")
        cfg = {"ledger": "led.md", "files": ["*.md"], "exclude": ["archive"], "generic": ["掲示", "検索"], "ack": "ack.txt"}
        out = run(root, cfg, [], None, False)
        check(any("old.md:1 (2030-04-01)" in x for x in out) and not any("new.md" in x or "archive" in x for x in out),
              "T7: 台帳の行より前に書かれた文だけを出し、 外した path は見ない")
        check(any("new.md" in x for x in run(root, cfg, [], None, True)), "T8: --all-dates は日付で絞らない")
        check("文 0 " in run(root, cfg, ["別の名"], None, False)[-1], "T9: --row はその対象の行だけ")
        check("見た台帳の行 0 " in run(root, cfg, [], "HEAD", False)[-1], "T10: --changed は、 変わった台帳の行が無ければ何も見ない")
        (root / "led.md").write_text(led.replace("2030-06-01 直し", "2030-06-03 直し"), encoding="utf-8")
        out = run(root, cfg, [], "HEAD", False)
        check("見た台帳の行 1 " in out[-1] and any("old.md:1" in x for x in out), "T11: --changed は変わった行の対象だけを見る")
        check("文 0 " in run(root, {**cfg, "skip_text": "^架空ポータルは Claude"}, [], None, False)[-1], "T11b: skip_text に当たる file (閉じた TODO) は見ない")
        (root / "ack.txt").write_text("old.md :: 読めない  # 試し\n", encoding="utf-8")
        check("文 0 " in run(root, cfg, [], None, False)[-1] and "承知済み 1" in run(root, cfg, [], None, False)[-1], "T12: 承知済みの文は数だけ出す")
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 1 if fail else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config")
    p.add_argument("--row", action="append", default=[])
    p.add_argument("--changed", nargs="?", const="HEAD", metavar="REV")
    p.add_argument("--all-dates", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if not a.config:
        p.error("--config が要る")
    try:
        cp = Path(a.config).expanduser().resolve()
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        root = Path(cfg["root"]).expanduser() if cfg.get("root") else cp.parent.parent
        lines = run(root, cfg, a.row, a.changed, a.all_dates)
    except (OSError, ValueError, KeyError) as e:
        print(f"❌ config か台帳を読めない: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
