#!/usr/bin/env python3
"""check-activity-facts.py — Keep the owner's non-public activity facts (what was applied for, when, how many, what the office said, which deadline passed) out of public repos: pre-commit / commit-msg check on added lines, --scan-tree inventory with an ack list, --ack-line to acknowledge one line, --replay calibration, --selftest.

Why (2026-09-14): public convention docs and script fixtures carried which grants the owner applied for,
when, how many, the program names, the office's corrections and the real staging file names — added a
line at a time over four months while hoisting procedure knowledge. None of it is an identifier or quoted
text, so the identifier gates and the verbatim gate never looked at it
(CLAUDE.md#owner-activity-facts).

Two kinds of finding:
  TERM   a literal from the personal layer's activity-fact-terms.txt (program names, area codes, file-name
         stems) on an added line or in the message -> BLOCK (exit 1). The literal is never printed.
  FACT   an event word (応募 / 差し戻し / 採択 / 評点 / 種目 / 推薦書 / 出張 / 謝金 / 受診 ...) on the same line
         as a date (YYYY-MM[-DD], YYYY 年[度], or a relative time such as 3 週後 / 翌月) or a count (N 種目 / 本 /
         件 / 回 / 箇所). General procedure text has neither, so the co-occurrence is the signal. On a staged
         added line -> BLOCK (exit 1) when the personal layer keeps an ack list (activity-facts-ack.txt) and the
         line is not on it: the inventory reads the same list, so a line that only warned at commit time turned
         the owner's CI red later, in a window that had not written it. The writer decides at the commit: general
         form, or --ack-line with a reason when the line is no fact (a rule's own creation date next to a review
         word also fires). The list counts as committed (HEAD), not as written: an acknowledgement that never
         reaches the CI does not pass. Still WARN (exit 0): without an ack list, in the commit message, on a path
         the inventory does not read (suffix, generated: declaration), in a merge commit (the other side's lines),
         and under scan-public-tree.sh (a whole tree, which --scan-public reads with the list).
         A provenance marker (origin: / 起源 / 実測 / 実例 / 初出 / measured / observed) directly followed by a
         date is a FACT even without an event word (2026-09-14: the house style put "when / which form / how
         many prints" right there), unless the date is the rule's own (追記 / 新設 / 版 next to it).
  CALIB  a count measured over the owner's conversation records (a calibration's population or hits:
         "N commands / N 件 / N session over the transcripts", "直近 N 週で N 回") -> BLOCK in the commit message,
         WARN on a staged added line. Those counts are the owner's activity; the public text carries only the
         shape (the false positives, the tool, the range read). Counts right after 誤検出 / false positives /
         selftest / test are not this kind, nor are 0 and 1, nor a count followed by PASS / FAIL. Not part of
         --scan-tree / --replay (the existing inventory stays as acked). Why: the same form kept reaching public
         commit messages after the rule was written in conventions/hook-authoring.md#new-hook-protected-bundle (2),
         and neither the FACT words nor the TERM list saw it.
  CALIB-WORD  in the commit message only: 校正 / 較正 and a count on one line that CALIB does not take (no scope
         word, another unit) -> WARN.
The inventory (--scan-tree) reports FACT lines that are not in the ack list (hash of path + normalized line)
and exits 1 if any are new, so an accepted line is decided once. The list is only consulted when you pass
--ack: without it every acknowledged line counts as new, so a hand-run total says nothing about what is
actually unreviewed (measured: a tree reporting 66 had 65 of them already on file). The wired callers
(run-all-checks, local-ci) pass it; pass it too whenever you act on the number.

Usage:
  check-activity-facts.py                         staged added lines of the repo in cwd (public repos only)
  check-activity-facts.py --message-file FILE     commit message
  check-activity-facts.py --scan-tree REPO [--ack FILE] [--write-ack]   inventory of tracked text files
  check-activity-facts.py --scan-public [ROOT] [--ack FILE]             the same for every public clone under ROOT
  check-activity-facts.py --ack-line PATH:LINE [PATH:LINE ...] --reason TEXT [--repo DIR] [--ack FILE]
                                                  acknowledge exactly these lines of the working tree (read them first)
  check-activity-facts.py --replay REPO [--max-commits N]              per-commit counts over history
  check-activity-facts.py --lines FILE            classify each line of FILE (calibration on removed lines)
  check-activity-facts.py --selftest
Bypass for one commit: CLAUDE_ACTIVITY_FACTS_GUARD=0. Exit 3 = internal error (the hooks do not block on it).
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
try:  # 公刊済みの書誌の行 / 棚卸しでの生成データ宣言 (lib/published_metadata.py, lib/public_tree_accept.py)。 無ければ外さない
    from published_metadata import metadata_line_numbers as _published_lines, applies_to as _published_applies
    from public_tree_accept import generated_files as _generated_files
except ImportError:  # pragma: no cover
    _published_lines = lambda path, text: set()  # noqa: E731
    _published_applies = lambda path: False  # noqa: E731
    _generated_files = lambda repo: (set(), [], [])  # noqa: E731
try:  # blob は worktree に出したときの中身で読む = git-crypt の暗号化 path も平文 (lib/git_blob.py)
    from git_blob import read_blob_text as _read_blob_text
except ImportError:  # pragma: no cover
    def _read_blob_text(spec, cwd=None):
        r = subprocess.run(["git", "show", spec], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else None

MARKER = Path(".claude") / "public-repo.marker"
TERMS_FILE = "activity-fact-terms.txt"
ACK_FILE = "activity-facts-ack.txt"
# Words that name a grant / review / nomination event. Generic procedure words (提出, 申請, 審査, 指摘, 締切, 超過)
# were measured too noisy on the public repos' history (rule creation dates, "user 指摘", "決定超過") and are left out.
ACTIVITY = ("応募", "再提出", "差し戻", "差戻", "採択", "不採択", "採否", "交付", "内定", "評点", "赤入れ", "種目",
            "調書", "査読依頼", "公募", "萌芽", "学術変革", "学変", "学振", "科研費", "基盤研究", "基盤(", "基盤B",
            "挑戦的研究", "推薦書", "学内〆",
            # 2026-09-14 second review: dated events outside grants are the same class (trips, honoraria,
            # review invitations, grading, medical visits, household ledgers). Generic procedure words
            # (様式 / 審査 / 査読 / 委員) stay out; the provenance-marker rule below covers their dated origins.
            "出張", "旅費", "謝金", "査読招待", "委嘱", "成績", "受診", "家計", "口座")
DATE_RE = re.compile(r"(?<![0-9])20[0-9]{2}(-[01][0-9](-[0-3][0-9])?|\s?年度?|(?=\s?(実測|実例)))")
# a relative time is a date too: "3 週後" / "11 日埋もれ" / "1.5 ヶ月超過" / 翌月 (2026-09-14). 前年 / 昨年 are left
# out: procedure text says 前年の… generically ("read last year's red ink") and they fired on rules, not events.
REL_TIME_RE = re.compile(r"(?<![0-9.])[0-9]+(\.[0-9]+)?\s?(日|週間?|か月|ヶ月|カ月)\s?(後|前|超過|遅れ|埋もれ|経過)|翌日|翌週|翌月")
# a provenance marker directly followed by a date, on a line that names an administrative / personal event
# (form, trip, honorarium, office remark, review request, grading, visit ...), is a fact whatever the narrow
# vocabulary above says: the house style wrote "origin: YYYY-MM-DD <which form / what the office said>"
# (2026-09-14; measured on the public docs: with the event filter 103 lines, 81 of them facts; without it
# ~280 technical provenance lines such as "実測 YYYY-MM-DD: the relay has no locking"). A rule's own date
# ("追記" / "新設" / "版" right after it) is not an event.
PROVENANCE_RE = re.compile(r"(origin|起源|実例|初出|実測)\s*[:：=]?\s*[(（]?\s*20[0-9]{2}|[(（]\s*20[0-9]{2}(-[0-9]{2}){0,2}\s*(実測|実例)")
# the same marker in English prose ("(measured YYYY-MM-DD on a travel form)"): the Japanese event words never occur
# there, so it has its own. "form" / "mail" / "print" alone are left out (code comments are full of them).
PROVENANCE_EN_RE = re.compile(
    r"(?<![A-Za-z])(origin|measured|observed)\s*[:=]?\s*\(?\s*20[0-9]{2}-[01][0-9]"
    r"|\(\s*20[0-9]{2}(-[0-9]{2}){1,2}\s*,?\s*(measured|observed)", re.I)
PROVENANCE_EN_EVENT_RE = re.compile(
    r"(?<![A-Za-z-])((travel|expense|application|office|claim|request|report)\s(forms?|templates?|sheets?)|trips?"
    r"|honorari(um|a)|invitations?|referee|grading|deadlines?|submissions?|students?|lecture[a-z]*|meetings?|visits?)"
    r"(?![A-Za-z])", re.I)
PROVENANCE_EVENT_RE = re.compile(r"様式|出張|旅費|謝金|招待|勧誘|依頼|成績|講義|受診|診断書|家計|口座|委員|会議|窓口|事務|申請|提出|印刷|刷り|〆|締切|審査|査読|推薦|応募|学生")
RULE_DATE_RE = re.compile(r"追記|新設|制定|版|hoist|昇格|移動|改訂|split|renumber")
COUNT_RE = re.compile(r"(?<![0-9.])[0-9]+\s?(種目|本|件|回|箇所|度)")
# CALIB (2026-10-28): a count measured over the owner's own conversation records. Japanese scope words need a
# Japanese unit; an English scope word (transcript / calibrat*) takes a bare integer followed by a word.
# "Bash" is case-sensitive so that "bash 3.2" (a version) is not a scope word.
CALIB_JP_SCOPE_RE = re.compile(
    r"会話記録|最終発話|過去の[^。、]{0,16}(command|コマンド|発言|発話|turn|session)"
    r"|Bash\s?(の\s?)?(command|コマンド)?\s?(約\s?)?[0-9][0-9,.]*\s?(万|千)?\s?件"
    r"|直近\s?[0-9]+\s?(日|週|か月|ヶ月)|[0-9]+\s?(日|週間?|か月|ヶ月)分の|手元の?\s?transcript")
CALIB_JP_COUNT_RE = re.compile(
    r"(?<![0-9.,])([0-9][0-9,]*(?:\.[0-9]+)?)\s?(万|千)?\s?(件|回|turns?|sessions?|出力|発火)(?![A-Za-z])")
CALIB_EN_SCOPE_RE = re.compile(r"(?<![A-Za-z_])(transcripts?|calibrat\w*)(?![A-Za-z_])", re.I)
CALIB_EN_COUNT_RE = re.compile(r"(?<![0-9.,§#/A-Za-z~-])([0-9]+(?:,[0-9]{3})*)\s([a-z]{2,})")
CALIB_EN_NOT_COUNT = re.compile(
    r"(days?|hours?|h|min|mins|minutes?|seconds?|secs?|years?|weeks?|months?|lines?|ms|bytes?|chars?|characters?"
    r"|kb|mb|gb|percent|times?|x|of|files?|commits?|repos?)$")
CALIB_EXEMPT_PREFIX_RE = re.compile(
    r"(誤検出|false[ -]positives?|selftests?|self-tests?|tests?|試験)\s*(は|=|:|：|が|に)?\s*(約\s?)?$", re.I)
CALIB_EXEMPT_SUFFIX_RE = re.compile(r"\s*(PASS|FAIL)", re.I)
# CALIB-WORD: the word alone, any counter. Warn only (the word also names a tool calibrated on made-up input).
CALIB_WORD_RE = re.compile(r"校正|較正")
CALIB_WORD_COUNT_RE = re.compile(
    r"(?<![0-9.,])([0-9][0-9,]*)\s?(万|千)?\s?(件|回|本|行|通|箇所|か所|窓|turns?|sessions?|出力|発火)(?![A-Za-z])")
TEXT_SUFFIXES = (".md", ".markdown", ".py", ".sh", ".txt", ".yaml", ".yml", ".json", ".toml", ".tex", ".html", ".js", ".ts")


def _git(args, cwd=None):
    # errors="replace": a staged binary (PDF, image) that git shows as text (no NUL in the first 8KB,
    # or decrypted by textconv) is not valid UTF-8; text=True raised UnicodeDecodeError, the runner
    # treats the crash as fail-open, and the whole commit went unchecked (same fix as check-confidential-leak.py)
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def personal_layer():
    env = os.environ.get("CLAUDE_PERSONAL_LAYER")
    if env and env != "none" and Path(env).is_dir():
        return Path(env)
    base = Path(os.environ.get("CLAUDE_BASE", Path.home() / "Claude"))
    if base.is_dir():
        for d in sorted(base.iterdir()):
            if (d / ".claude-personal-layer").is_file():
                return d
    return None


def load_terms(layer):
    if layer is None or not (layer / TERMS_FILE).is_file():
        return []
    out = []
    for line in (layer / TERMS_FILE).read_text(encoding="utf-8").splitlines():
        s = line.split("#", 1)[0].strip()
        if s:
            out.append(s)
    return out


def _term_hit(line, term):
    if term.isascii():
        return re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", line) is not None
    return term in line


def classify(line, terms):
    """Return a list of finding kinds for one line: 'TERM' and/or 'FACT:<activity word>+date|count'."""
    kinds = []
    if any(_term_hit(line, t) for t in terms):
        kinds.append("TERM")
    word = next((w for w in ACTIVITY if w in line), None)
    if word:
        marks = [m for m, rx in (("date", DATE_RE), ("count", COUNT_RE)) if rx.search(line)]
        if "date" not in marks and REL_TIME_RE.search(line):
            marks.insert(0, "date")
        if marks:
            kinds.append(f"FACT:{word}+{'+'.join(marks)}")
    if not any(k.startswith("FACT:") for k in kinds):
        prov = PROVENANCE_RE.search(line)
        if prov and PROVENANCE_EVENT_RE.search(line) and not RULE_DATE_RE.search(line[prov.end():prov.end() + 30]):
            kinds.append("FACT:来歴+date")
        elif PROVENANCE_EN_RE.search(line) and PROVENANCE_EN_EVENT_RE.search(line):
            kinds.append("FACT:来歴+date")
    return kinds


def calib_counts(line):
    """Counts on one line that read as measured over the owner's conversation records (CALIB). [] = none."""
    out = []
    if CALIB_JP_SCOPE_RE.search(line):
        for m in CALIB_JP_COUNT_RE.finditer(line):
            if CALIB_EXEMPT_PREFIX_RE.search(line[max(0, m.start() - 14):m.start()]):
                continue
            if CALIB_EXEMPT_SUFFIX_RE.match(line, m.end()):
                continue
            if "." in m.group(1) and not m.group(2):
                continue
            mult = 10000 if m.group(2) == "万" else 1000 if m.group(2) == "千" else 1
            if float(m.group(1).replace(",", "")) * mult <= 1:
                continue
            out.append(m.group(0).strip())
    if CALIB_EN_SCOPE_RE.search(line):
        for m in CALIB_EN_COUNT_RE.finditer(line):
            if CALIB_EN_NOT_COUNT.match(m.group(2)):
                continue
            if CALIB_EXEMPT_PREFIX_RE.search(line[max(0, m.start() - 16):m.start()]):
                continue
            if CALIB_EXEMPT_SUFFIX_RE.match(line, m.end()):
                continue
            if int(m.group(1).replace(",", "")) <= 1:
                continue
            out.append(m.group(0))
    return out


def calib_word_counts(line):
    """Counts next to 校正 / 較正 that CALIB does not take (commit message only, warn). [] = none."""
    if not CALIB_WORD_RE.search(line):
        return []
    out = []
    for m in CALIB_WORD_COUNT_RE.finditer(line):
        if CALIB_EXEMPT_PREFIX_RE.search(line[max(0, m.start() - 14):m.start()]) or CALIB_EXEMPT_SUFFIX_RE.match(line, m.end()):
            continue
        if not m.group(2) and int(m.group(1).replace(",", "")) <= 1:
            continue
        out.append(m.group(0).strip())
    return out


def added_lines(diff_text):
    path, lineno, out = None, 0, []
    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else None
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            lineno = int(m.group(1)) if m else 0
        elif path and raw.startswith("+") and not raw.startswith("+++"):
            out.append((path, lineno, raw[1:]))
            lineno += 1
        elif path and not raw.startswith("-"):
            lineno += 1
    return out


def is_public_repo(repo):
    return (Path(repo) / MARKER).is_file()


def line_key(path, text):
    return hashlib.sha256((path + "\0" + " ".join(text.split())).encode("utf-8")).hexdigest()[:20]


def repo_name(repo):
    """The clone's directory name, also from a linked worktree (its own directory has another name): the ack key is
    hashed over "<clone>/<path>"."""
    rc, out = _git(["rev-parse", "--git-common-dir"], cwd=repo)
    if rc == 0 and out.strip():
        common = (Path(repo) / out.strip()).resolve()
        if common.name == ".git":
            return common.parent.name
    return Path(repo).resolve().name


def report_unacked(unacked, where, out):
    """The FACT lines the committed ack list does not have: what to do with them, with the command to type."""
    # "the staged change contains a literal" is the phrase the pre-commit runner blocks on
    out(f"🚫 [activity-facts] {where} contains a literal activity line that is not on the acknowledged list "
        f"({len(unacked)} line(s): an activity word next to a date or a count). The periodic inventory reads the same "
        f"list and would turn the CI red later. Read each line:")
    out("  - it tells when / what / how many for the owner or a third party -> write it in general form "
        "(CLAUDE.md#owner-activity-facts)")
    new = [f"{p}:{n}" for p, n, written in unacked if not written]
    if new:
        out("  - it does not (a rule's own date, a counter of a tool) -> acknowledge exactly these lines, commit and "
            "push the list, then run the commit again:")
        out(f"      python3 {Path(__file__).resolve()} --ack-line {' '.join(shlex.quote(t) for t in new)} "
            f"--reason '<why it is not a fact>'")
    held = [f"{p}:{n}" for p, n, written in unacked if written]
    if held:
        out(f"  - already on the list, but the list is not committed ({', '.join(held)}): commit and push {ACK_FILE} "
            f"in the personal layer, then run the commit again")
    out("  Bypass only for a false match: CLAUDE_ACTIVITY_FACTS_GUARD=0")


def report(findings, where, out=print, block_calib=False, unacked=()):
    """findings = [(path, lineno, kinds)]; never prints the line text (it may hold the fact).
    unacked = [(path, lineno, written)]: FACT lines the personal layer's committed ack list does not have
    (written = the list has the line, but that version is not committed)."""
    blocked = any("TERM" in k for _, _, ks in findings for k in ks)
    calib = any(k == "CALIB" for _, _, ks in findings for k in ks)
    for path, lineno, kinds in findings:
        out(f"  {path}:{lineno}  {', '.join(kinds)}")
    if calib and block_calib:
        # "the commit message contains a literal" is the phrase the commit-msg runner blocks on
        out(f"🚫 [activity-facts] {where} contains a literal count measured over the owner's conversation records "
            f"(a calibration's population or hits = the owner's activity). Keep the counts in the private record and "
            f"write only the shape here: the false positives, the tool, the range read "
            f"(conventions/hook-authoring.md#new-hook-protected-bundle 2). Bypass only for a false match: "
            f"CLAUDE_ACTIVITY_FACTS_GUARD=0")
        if not blocked:
            return 1
    elif calib:
        out(f"⚠️ [activity-facts] {where}: a count measured over the owner's conversation records on an added line "
            f"(CALIB). If it is a calibration's population or hits, keep it in the private record and write the shape "
            f"(conventions/hook-authoring.md#new-hook-protected-bundle 2). Not blocked.")
    if blocked:
        out(f"🚫 [activity-facts] {where} contains a literal from {TERMS_FILE} (program name / code / file-name stem). "
            f"Rewrite it in general form. Bypass only for a false match: CLAUDE_ACTIVITY_FACTS_GUARD=0")
    if unacked:
        report_unacked(unacked, where, out)
    if blocked or unacked:
        return 1
    if any("CALIB-WORD" in ks for _, _, ks in findings):
        out(f"⚠️ [activity-facts] {where}: 校正 / 較正 next to a count (CALIB-WORD). If it was counted over the owner's "
            f"conversation records, keep the count in the private record and write the shape "
            f"(conventions/hook-authoring.md#new-hook-protected-bundle 2). Not blocked.")
    facts = sum(any(k.startswith("FACT") for k in ks) for _, _, ks in findings)
    if facts:
        out(f"⚠️ [activity-facts] {where}: an activity word next to a date or a count on {facts} line(s). "
            f"If the line tells when / what / how many for the owner, write it in general form "
            f"(CLAUDE.md#owner-activity-facts). Not blocked.")
    return 0


def parse_ack(text):
    return {l.split()[0] for l in text.splitlines() if l.strip() and not l.startswith("#")}


def load_ack(layer):
    """(committed, written) key sets of the personal layer's ack list; None = no list (then FACT only warns).
    Outside git, committed = written."""
    if layer is None or not (Path(layer) / ACK_FILE).is_file():
        return None
    written = read_ack(Path(layer) / ACK_FILE)
    # a hook runs with GIT_DIR / GIT_INDEX_FILE of the committing repo: they would answer for the wrong repo
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def layer_git(*args):
        return subprocess.run(["git", *args], cwd=layer, env=env, capture_output=True, encoding="utf-8", errors="replace")

    if layer_git("rev-parse", "--show-toplevel").returncode != 0:
        return written, written
    head = layer_git("cat-file", "--filters", f"HEAD:./{ACK_FILE}")
    return (parse_ack(head.stdout) if head.returncode == 0 else set()), written


def scan_staged(repo, terms, out=print, ack=None):
    """ack = load_ack()'s pair; None keeps FACT a warning."""
    if not is_public_repo(repo):
        return 0
    rc, diff = _git(["diff", "--cached", "--unified=0", "--no-color"], cwd=repo)
    if rc != 0:
        return 3
    findings, published, unacked = [], {}, []
    if ack is not None and _git(["rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=repo)[0] == 0:
        ack = None  # a merge stages the other side's lines too; the inventory still reads them
    name = generated = None
    for path, lineno, text in added_lines(diff):
        if _published_applies(path):
            if path not in published:
                published[path] = _published_lines(path, _read_blob_text(f":{path}", cwd=repo) or "")
            if lineno in published[path]:
                continue
        kinds = classify(text, terms) + (["CALIB"] if calib_counts(text) else [])
        if ack is not None and path.endswith(TEXT_SUFFIXES) and any(k.startswith("FACT") for k in kinds):
            if name is None:
                name, generated = repo_name(repo), _generated_files(repo)[0]
            if path not in generated:
                key = line_key(f"{name}/{path}", text)
                if key in ack[0]:
                    kinds = [k for k in kinds if not k.startswith("FACT")]
                elif "TERM" not in kinds:  # a TERM line blocks by itself and is never acknowledged
                    unacked.append((path, lineno, key in ack[1]))
        if kinds:
            findings.append((path, lineno, kinds))
    return report(findings, "the staged change", out, unacked=unacked)


def scan_message(path, terms, out=print):
    findings = []
    for i, text in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if text.startswith("#"):
            continue
        kinds = classify(text, terms) + (["CALIB"] if calib_counts(text)
                                         else ["CALIB-WORD"] if calib_word_counts(text) else [])
        if kinds:
            findings.append(("<message>", i, kinds))
    return report(findings, "the commit message", out, block_calib=True)


def read_ack(path):
    if path and Path(path).is_file():
        return parse_ack(Path(path).read_text(encoding="utf-8"))
    return set()


def ack_lines(targets, reason, ack_path, repo, terms, out=print):
    """Append exactly the named lines of the working tree to the ack list, with the reason. All or nothing."""
    if not targets or not (reason or "").strip() or reason.lstrip().startswith("<"):
        out("✗ [activity-facts] --ack-line needs PATH:LINE (from the repo root) and --reason 'why it is not a fact'")
        return 2
    if ack_path is None:
        out(f"✗ [activity-facts] the personal layer keeps no {ACK_FILE} (pass --ack FILE)")
        return 2
    rc, top = _git(["rev-parse", "--show-toplevel"], cwd=repo)
    if rc != 0:
        out(f"✗ [activity-facts] not a git repo: {repo}")
        return 3
    top, name = Path(top.strip()), repo_name(repo)
    entries, bad = {}, 0
    for target in targets:
        rel, _, num = target.rpartition(":")
        try:
            if int(num) < 1:
                raise IndexError
            line = (top / rel).read_text(encoding="utf-8").splitlines()[int(num) - 1]
        except (OSError, UnicodeDecodeError, ValueError, IndexError):
            out(f"  ✗ {target}: no such line in the working tree")
            bad += 1
            continue
        kinds = classify(line, terms)
        if "TERM" in kinds:
            out(f"  ✗ {target}: holds a literal from {TERMS_FILE}: never acknowledged, write it in general form")
            bad += 1
        elif not kinds:
            out(f"  ✗ {target}: nothing found on this line (did the line move? run the check again)")
            bad += 1
        else:
            entries[line_key(f"{name}/{rel}", line)] = f"{name}/{rel}:{num}"
    if bad:
        out(f"✗ [activity-facts] nothing written ({bad} of {len(targets)} refused)")
        return 1
    with open(ack_path, "a+", encoding="utf-8") as fh:  # parallel windows append to one list
        try:
            import fcntl   # not on Windows: one writer there, no lock
            fcntl.flock(fh, fcntl.LOCK_EX)
        except ImportError:
            pass
        fh.seek(0)
        text = fh.read()
        have = parse_ack(text)
        new = {k: loc for k, loc in entries.items() if k not in have}
        if new and text and not text.endswith("\n"):
            fh.write("\n")
        for key, loc in new.items():
            fh.write(f"{key}  {loc}  # {' '.join(reason.split())}\n")
    out(f"acknowledged {len(new)} line(s) into {ack_path} ({len(entries) - len(new)} already there). "
        f"Commit and push that file, then run the commit again.")
    return 0


def scan_tree(repo, terms, ack_path=None, write_ack=False, out=print):
    repo = Path(repo).resolve()
    rc, listing = _git(["ls-files", "-z"], cwd=repo)
    if rc != 0:
        out(f"✗ [activity-facts] not a git repo: {repo}")
        return 3
    ack, name = read_ack(ack_path), repo_name(repo)
    generated, gen_problems, gen_summary = _generated_files(repo)
    for prob in gen_problems:
        out(f"  ✗ {prob}")
    if gen_summary:
        out(f"  (generated: 宣言の {len(generated)} file を外した: {'; '.join(gen_summary)})")
    new, acked, terms_hit, keys = [], 0, 0, []
    for rel in listing.split("\0"):
        if not rel.endswith(TEXT_SUFFIXES) or rel in generated:
            continue
        try:
            text = (repo / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        skip = _published_lines(rel, text)
        for i, line in enumerate(text.splitlines(), 1):
            if i in skip:
                continue
            kinds = classify(line, terms)
            if not kinds:
                continue
            key = line_key(f"{name}/{rel}", line)
            if "TERM" in kinds:
                terms_hit += 1
                new.append((rel, i, kinds))
            elif key in ack:
                acked += 1
            else:
                new.append((rel, i, kinds))
                keys.append((key, f"{name}/{rel}:{i}"))
    for rel, i, kinds in new:
        out(f"  {rel}:{i}  {', '.join(kinds)}")
    if write_ack and ack_path:
        with open(ack_path, "a", encoding="utf-8") as fh:
            for key, loc in keys:
                fh.write(f"{key}  {loc}\n")
        out(f"acked {len(keys)} line(s) into {ack_path} (TERM findings are never acked)")
        new = [x for x in new if "TERM" in x[2]]
    out(f"scan-tree [activity-facts]: {repo.name}: {len(new)} unacked finding(s) ({terms_hit} TERM), {acked} acked")
    return 1 if (new or gen_problems) else 0


def scan_public(root, terms, ack_path=None, out=print):
    """--scan-tree over every clone under root that carries the public-repo marker; one summary line."""
    root = Path(root)
    repos = [d for d in sorted(root.iterdir()) if d.is_dir() and (d / MARKER).is_file() and (d / ".git").exists()]
    if not repos:
        out(f"scan-public [activity-facts]: no public clones under {root}")
        return 0
    worst, bad = 0, []
    for d in repos:
        lines = []
        rc = scan_tree(d, terms, ack_path, out=lines.append)
        if rc:
            bad.append(d.name)
            for l in lines:
                out(l)
        worst = max(worst, rc)
    out(f"scan-public [activity-facts]: {len(repos)} public clone(s), {len(bad)} with unacked findings"
        + (f" ({', '.join(bad)})" if bad else ""))
    return worst


def replay(repo, terms, max_commits=None, out=print):
    rc, revs = _git(["rev-list", "--no-merges", "HEAD"], cwd=repo)
    if rc != 0:
        return 3
    revs = revs.split()[: max_commits or None]
    commits_fact = commits_term = lines_fact = 0
    for rev in revs:
        _, diff = _git(["show", "--unified=0", "--no-color", "--format=", rev], cwd=repo)
        kinds = [classify(t, terms) for _, _, t in added_lines(diff)]
        f = sum(1 for k in kinds if any(x.startswith("FACT") for x in k))
        t = sum(1 for k in kinds if "TERM" in k)
        lines_fact += f
        commits_fact += f > 0
        commits_term += t > 0
    out(f"replay [activity-facts]: {Path(repo).name}: {len(revs)} commits; FACT warn in {commits_fact} "
        f"({lines_fact} lines), TERM block in {commits_term}")
    return 0


def selftest():
    failed = []

    def expect(name, cond):
        print(("  [PASS] " if cond else "  [FAIL] ") + name)
        if not cond:
            failed.append(name)

    terms = ["MOCKPROGRAM", "99Z999", "テスト制度"]
    # fixtures are assembled at run time so this file does not trip its own inventory
    ev, ev2 = "".join(["応", "募"]), "".join(["種", "目"])
    dated = "20" + "31-04-02 に 3 " + ev2 + "の" + ev + "を出した"
    expect("date + event word -> FACT", classify(dated, terms) == ["FACT:" + ev + "+date+count"])
    expect("count alone + event word -> FACT", classify("模擬の" + ev + " 2 件で観測", terms) == ["FACT:" + ev + "+count"])
    expect("procedure text without date or count -> nothing", classify("差し" + "戻しは正常フローで、窓は何度でも開く", terms) == [])
    expect("date without an event word -> nothing", classify("20" + "31-04-02 に script を分離した", terms) == [])
    expect("ASCII term needs word boundaries (underscore is a boundary)", classify("uses MOCKPROGRAM forms", terms) == ["TERM"]
           and classify("MOCKPROGRAMS", terms) == [] and classify("S-1_MOCKPROGRAM_x.pdf", terms) == ["TERM"])
    expect("non-ASCII term is a substring match", classify("テスト制度の様式", terms) == ["TERM"])
    expect("decimal is not a count", classify("閾値 0.5 本の線で" + ev, terms) == [])
    prov_mark = "ori" + "gin: "
    expect("provenance marker + date -> FACT without an event word",
           classify(prov_mark + "20" + "31-05-14 の会議で発覚", terms) == ["FACT:来歴+date"])
    expect("provenance marker + the rule's own date -> nothing", classify(prov_mark + "20" + "31-05-14 追記", terms) == [])
    expect("relative time + event word -> FACT", classify("3 週後に" + ev + " を出した", terms) == ["FACT:" + ev + "+date"])
    expect("dated event outside grants -> FACT", (classify("20" + "31-06 の出" + "張で謝" + "金を受けた", terms) or [""])[0].startswith("FACT:"))
    diff = "diff --git a/x.md b/x.md\n+++ b/x.md\n@@ -0,0 +1,2 @@\n+" + dated + "\n+一般の手順\n"
    expect("added_lines keeps path and line numbers", added_lines(diff) == [("x.md", 1, dated), ("x.md", 2, "一般の手順")])
    lines = []
    rc = report([("x.md", 1, ["FACT:" + ev + "+date"])], "the staged change", out=lines.append)
    expect("FACT only -> warn, exit 0, no line text printed", rc == 0 and dated not in "\n".join(lines))
    lines = []
    rc = report([("x.md", 1, ["TERM"])], "the staged change", out=lines.append)
    expect("TERM -> block, exit 1, the literal is not printed", rc == 1 and "MOCKPROGRAM" not in "\n".join(lines))
    # CALIB fixtures are assembled at run time (this file's own diff passes the staged check); the values are made up
    rec, cmd_en = "会" + "話記録", "trans" + "cripts"
    expect("CALIB: population and hits over the records", calib_counts(
        "校正 = 道具: 過去の Bash command 約 1.2 万" + "件で当たり 45 件、 読んで誤検出 6 件") == ["1.2 万件", "45 件"])
    expect("CALIB: records + count", calib_counts("較正 (実測) = " + rec + " 123 件で書き換え 100") == ["123 件"])
    expect("CALIB: recent weeks + sessions", calib_counts("較正 = 直近 3 週で 20 出力 / 10 session") == ["20 出力", "10 session"])
    expect("CALIB: English population and hits", calib_counts(
        "Bash commands of one machine's " + cmd_en + ": 500 mention it, 6 start it") == ["500 mention", "6 start"])
    expect("CALIB: false positives, selftest, 0 and 1 are the shape", calib_counts(
        "較正 = " + rec + " で誤検出 3 件、 selftest 24 件、 止める 0 件、 1 session 1 回") == [])
    expect("CALIB: a version or a duration is not a count",
           calib_counts("bash 3.2 の parser") == [] and calib_counts("~30 min of " + cmd_en[:-1] + " reading") == [])
    expect("CALIB: no scope word -> nothing", calib_counts("selftest に 12 本、 3 hook を直した") == [])
    expect("CALIB: a test result on the scope line is not a count",
           calib_counts("校正 = " + rec + "。 test を足し 41 件 PASS") == [])
    expect("CALIB: files and commits on a calibrate line are not counts",
           calib_counts("calibrate-x.py の結果で 6 file と 1,667 commit を確かめた") == [])
    expect("CALIB: before and after counts over the records", calib_counts(
        "校正 (同じ" + rec + "): 知らせ 15 → 14 件、 消えた 7 件は別の形") == ["14 件", "7 件"])
    lines = []
    rc = report([("<message>", 3, ["CALIB"])], "the commit message", out=lines.append, block_calib=True)
    expect("CALIB in the message -> block with the runner's phrase",
           rc == 1 and "the commit message contains a literal" in "\n".join(lines))
    lines = []
    rc = report([("x.md", 3, ["CALIB"])], "the staged change", out=lines.append)
    expect("CALIB on a staged line -> warn, exit 0", rc == 0 and "Not blocked" in "\n".join(lines))
    expect("provenance in English + a dated form -> FACT",
           classify("it damages two things (meas" + "ured 20" + "31-05-14 on a travel form)", terms) == ["FACT:来歴+date"])
    expect("provenance in English about a tool -> nothing",
           classify("the relay has no locking (meas" + "ured 20" + "31-05-14, two processes)", terms) == [])
    cal = "校" + "正"
    expect("CALIB-WORD: the word next to a count, without a scope word", calib_word_counts(cal + " = 返事の文で当たり 4 箇所") == ["4 箇所"])
    expect("CALIB-WORD: selftest counts, 0 and 1, and no word -> nothing",
           calib_word_counts(cal + " = selftest 24 件、 止める 0 件、 1 回") == [] and calib_word_counts("12 本を直した") == [])
    with tempfile.TemporaryDirectory() as td:
        msg = Path(td) / "msg"
        msg.write_text("hook を直す\n\n" + cal + " = 返事の文で当たり 4 箇所\n", encoding="utf-8")
        out = []
        expect("CALIB-WORD in the message -> warn, exit 0",
               scan_message(msg, terms, out=out.append) == 0 and "CALIB-WORD" in "\n".join(out))
        # the ack list decides at the commit: layer = a git repo, pub = the public repo
        layer, repo = Path(td) / "layer", Path(td) / "pub"
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        for d in (layer, repo / ".claude"):
            d.mkdir(parents=True)
        _git(["init", "-q"], cwd=layer)
        _git(["init", "-q"], cwd=repo)
        (repo / MARKER).write_text("")
        (repo / "doc.md").write_text("一般の手順\n")
        _git(["add", "."], cwd=repo)
        _git([*who, "commit", "-qm", "base"], cwd=repo)
        (repo / "doc.md").write_text("一般の手順\n" + dated + "\n")
        _git(["add", "."], cwd=repo)
        out = []
        expect("staged FACT without an ack list -> warn, exit 0",
               load_ack(layer) is None and scan_staged(repo, terms, out=out.append, ack=None) == 0)
        ack = layer / ACK_FILE
        ack.write_text("# list\n")
        _git(["add", "."], cwd=layer)
        _git([*who, "commit", "-qm", "list"], cwd=layer)
        out = []
        rc = scan_staged(repo, terms, out=out.append, ack=load_ack(layer))
        text = "\n".join(out)
        expect("staged FACT that is not on the list -> block, the runner's phrase, the command, no line text",
               rc == 1 and "[activity-facts] the staged change contains a literal" in text
               and "--ack-line doc.md:2 --reason" in text and dated not in text)
        out = []
        expect("--ack-line without a reason or with the placeholder -> refused",
               ack_lines(["doc.md:2"], None, ack, repo, terms, out=out.append) == 2
               and ack_lines(["doc.md:2"], "<why it is not a fact>", ack, repo, terms, out=out.append) == 2)
        expect("--ack-line on a line without a finding, or out of range -> refused, nothing written",
               ack_lines(["doc.md:1"], "r", ack, repo, terms, out=out.append) == 1
               and ack_lines(["doc.md:2", "doc.md:9"], "r", ack, repo, terms, out=out.append) == 1
               and ack.read_text() == "# list\n")
        expect("--ack-line writes the key, the place and the reason",
               ack_lines(["doc.md:2"], "合成の例", ack, repo, terms, out=out.append) == 0
               and ack.read_text().splitlines()[-1].endswith("  pub/doc.md:2  # 合成の例"))
        out = []
        rc = scan_staged(repo, terms, out=out.append, ack=load_ack(layer))
        expect("on the list, but the list is not committed -> still blocked, and says so",
               rc == 1 and "the list is not committed (doc.md:2)" in "\n".join(out) and "--ack-line" not in "\n".join(out))
        _git([*who, "commit", "-qam", "ack"], cwd=layer)
        out = []
        env_dir, os.environ["GIT_DIR"] = os.environ.get("GIT_DIR"), str(repo / ".git")
        try:  # as in a hook: the committing repo's GIT_DIR must not answer for the layer
            pair = load_ack(layer)
        finally:
            os.environ.pop("GIT_DIR") if env_dir is None else os.environ.__setitem__("GIT_DIR", env_dir)
        expect("on the committed list -> passes silently", scan_staged(repo, terms, out=out.append, ack=pair) == 0 and out == [])
        expect("the inventory agrees (same list, same key)", scan_tree(repo, terms, ack, out=out.append) == 0)
        wt = Path(td) / "elsewhere"
        _git(["worktree", "add", "-q", "--detach", str(wt)], cwd=repo)
        (wt / "doc.md").write_text("一般の手順\n" + dated + "\n")
        _git(["add", "."], cwd=wt)
        out = []
        expect("a linked worktree uses the clone's name -> passes on the same list",
               scan_staged(wt, terms, out=out.append, ack=pair) == 0 and out == [])
        (repo / "doc.md").write_text("一般の手順\n" + dated + "を直した\n")
        (repo / "fig.svg").write_text(dated + "\n")
        _git(["add", "."], cwd=repo)
        out = []
        rc = scan_staged(repo, terms, out=out.append, ack=pair)
        expect("rewording an acknowledged line -> blocked again; a suffix the inventory does not read only warns",
               rc == 1 and "(1 line(s):" in "\n".join(out))
        (repo / ".git" / "MERGE_HEAD").write_text(_git(["rev-parse", "HEAD"], cwd=repo)[1])
        out = []
        expect("a merge commit -> warn only", scan_staged(repo, terms, out=out.append, ack=pair) == 0 and "Not blocked" in "\n".join(out))
        (repo / ".git" / "MERGE_HEAD").unlink()
        (repo / "doc.md").write_text("MOCKPROGRAM " + dated + "\n")
        out = []
        expect("--ack-line never takes a TERM line", ack_lines(["doc.md:1"], "r", ack, repo, terms, out=out.append) == 1)
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "pub"
        (repo / ".claude").mkdir(parents=True)
        (repo / MARKER).write_text("")
        (repo / "doc.md").write_text("一般の手順\n" + dated + "\n")
        _git(["init", "-q"], cwd=repo)
        _git(["add", "."], cwd=repo)
        ack = Path(td) / "ack.txt"
        out = []
        expect("scan-tree: an unacked FACT line -> exit 1", scan_tree(repo, terms, ack, out=out.append) == 1)
        out = []
        scan_tree(repo, terms, ack, write_ack=True, out=out.append)
        out = []
        expect("scan-tree: after --write-ack the same line passes", scan_tree(repo, terms, ack, out=out.append) == 0)
        (repo / "doc.md").write_text("一般の手順\n" + dated + "\nMOCKPROGRAM の様式\n")
        out = []
        expect("scan-tree: a TERM line is never acked", scan_tree(repo, terms, ack, write_ack=True, out=out.append) == 1)
        _git(["add", "."], cwd=repo)
        out = []
        expect("scan-public: finds the marked clone and reports it (exit 1)",
               scan_public(Path(td), terms, ack, out=out.append) == 1 and "1 public clone(s), 1 with unacked" in out[-1])
        out = []
        expect("staged: public repo with a TERM line blocks", scan_staged(repo, terms, out=out.append) == 1)
        (repo / "scan.pdf").write_bytes(b"%PDF-1.4\n%\xc5\xd0\xe2\xe3\nstream \xff\xfe\n")
        _git(["add", "."], cwd=repo)
        out = []
        expect("staged: a non-UTF-8 binary in the same commit does not stop the TERM block",
               scan_staged(repo, terms, out=out.append) == 1)
        (repo / MARKER).unlink()
        out = []
        expect("staged: a repo without the marker is skipped", scan_staged(repo, terms, out=out.append) == 0)
    print("selftest:", "ALL PASS" if not failed else f"FAILED ({len(failed)})")
    return 0 if not failed else 1


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    if os.environ.get("CLAUDE_ACTIVITY_FACTS_GUARD") == "0":
        return 0
    terms = load_terms(personal_layer())

    def opt(name):
        return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None

    if "--ack-line" in args:
        targets = []
        for a in args[args.index("--ack-line") + 1:]:
            if a.startswith("--"):
                break
            targets.append(a)
        layer = personal_layer()
        listed = layer / ACK_FILE if layer and (layer / ACK_FILE).is_file() else None
        return ack_lines(targets, opt("--reason"), opt("--ack") or listed, opt("--repo") or os.getcwd(), terms)
    if "--message-file" in args:
        return scan_message(opt("--message-file"), terms)
    if "--scan-tree" in args:
        return scan_tree(opt("--scan-tree"), terms, opt("--ack"), "--write-ack" in args)
    if "--scan-public" in args:
        root = opt("--scan-public")
        return scan_public(root if root and not root.startswith("--") else Path.home() / "Claude", terms, opt("--ack"))
    if "--replay" in args:
        m = opt("--max-commits")
        return replay(opt("--replay"), terms, int(m) if m else None)
    if "--lines" in args:
        hits = 0
        lines = Path(opt("--lines")).read_text(encoding="utf-8").splitlines()
        for text in lines:
            hits += bool(classify(text, terms))
        print(f"lines [activity-facts]: {hits}/{len(lines)} line(s) classified")
        return 0
    # the tree inventory (scan-public-tree.sh) stages a whole tree in a temp repo of another name: the acknowledged
    # lines would all read as new there, and --scan-public already reads that tree with the list
    inventory = os.environ.get("CLAUDE_PUBLIC_GATE_REPORT_LEAK_PASS") == "1"
    return scan_staged(os.getcwd(), terms, ack=None if inventory else load_ack(personal_layer()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # the hooks treat 3 as "engine broken", not as a finding
        print(f"✗ [activity-facts] internal error: {exc.__class__.__name__}: {exc}", file=sys.stderr)
        sys.exit(3)
