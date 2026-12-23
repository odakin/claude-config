#!/usr/bin/env python3
"""markdown の `#anchor` 付き link を PATH で解決し、着地先の file にその anchor が実在するかを検査する (repo 内の自己参照も対象、 basename 一致でなく path 解決なので同名 file が複数 repo にあっても取り違えない)。--selftest 内蔵。

[`check-inbound-refs.py`](check-inbound-refs.py) との分担:

- `check-inbound-refs.py` = 「**この repo を restructure したら下流が壊れるか**」。 target repo への
  参照を **basename** で索引し、 target の外にある source を走査する。 target repo の内部参照は
  「その repo の自分の問題」 として意図的に除外している。
- 本 script = 「**書いた link は、 その path が指す file でちゃんと解決するか**」。 全 file の全 link を
  path で解決するので、 **同じ file の中の自己参照**も、 **repo をまたぐ相対 path**も見る。

2026-09-06 の layer-1 分割 (5 doc が claude-config → ai-collaboration、 claude-config には転送 stub が
残る) 以降、 同じ basename が 2 repo に在る。 basename 索引はこれを取り違えるので、 path 解決の目が
別に要る (2026-09-12: 取り違えで 29 件の偽陽性、 同時に**既存の検査がどれも見ていなかった壊れた
自己参照**が 20 件以上見つかった)。

使い方:

    python3 check-md-anchors.py                     # ~/Claude 配下を全部
    python3 check-md-anchors.py --base ~/Claude --repo claude-config --repo ai-collaboration
    python3 check-md-anchors.py --list              # 壊れている参照元を全部出す
    python3 check-md-anchors.py --quiet             # 緑のときは何も言わない
    python3 check-md-anchors.py --suggest           # 壊れた anchor ごとに近い実在 anchor と、 その anchor を持つ別 file を出す
    cd <repo> && python3 check-md-anchors.py --staged   # pre-commit: この commit で新しく切れる `#anchor` だけを、 staged の中身で見る

`--staged` が見るもの = (1) staged の .md の link で、 着地先の file に anchor が無いもの (HEAD の版から既に切れていた link は
数えない) / (2) この commit が .md から消した anchor を、 同じ repo の別の .md が指しているもの。 staged の file の中身は index から、
ほかの file は作業ツリーから読む。 終了値 1 = 新しく切れた (止める) / 3 = 検査が走らなかった (止めない)。 逃げ道 =
CLAUDE_MD_ANCHORS_GUARD=0。 (実測: 記録の repo の CI の赤の大半が、 よその文書の節を同じ file の中の `#` で指した下書きの commit で、
書いた窓は気づかず、 後の窓の push が赤くなっていた)

走査する .md = roots の下の全部から、 自分の repo の git が ignore する file (追跡の外の候補の写し・作業の dir) を
除いたもの (`iter_markdown_sources`、 fix-md-links も同じ列挙を使う。 追跡されている file は ignore の規則に当たっても見る)。

anchor は 明示の `<a id="...">` / `id='...'` と、 見出しから作る GitHub 風 slug の和で判定する
(slug の計算は `check-inbound-refs.py` の `gh_slug` + `rendered_heading_text` を import して共有 = 2 実装にしない)。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from git_blob import read_blob  # noqa: E402  (index / HEAD の中身を、 git-crypt の path も平文で読む)
try:
    from importlib import import_module
    _cir = import_module("check-inbound-refs".replace("-", "_"))  # type: ignore
    gh_slug, rendered_heading_text = _cir.gh_slug, _cir.rendered_heading_text
except Exception:                                     # module name has dashes; load by path
    import importlib.util
    _p = Path(__file__).with_name("check-inbound-refs.py")
    _spec = importlib.util.spec_from_file_location("_cir", _p)
    _m = importlib.util.module_from_spec(_spec)        # type: ignore
    _spec.loader.exec_module(_m)                       # type: ignore
    gh_slug, rendered_heading_text = _m.gh_slug, _m.rendered_heading_text

SKIP_DIRS = {".git", "node_modules", "_site", "build", "dist", ".venv", "venv",
             ".next", "out", "__pycache__", ".cache", "worktrees", "PackageCache"}
LINK = re.compile(r"\[[^\]]*\]\((?!https?:|mailto:|#?$)([^)\s]+)\)")
EXPLICIT = re.compile(r"""id=["']([^"']+)["']""")
# A fence may be indented (inside a list item it usually is); GitHub still renders it as code.
# 2026-09-13: a column-0-only pattern read the example inside an indented fence as a live link.
FENCE = re.compile(r"^[ \t]*(```|~~~)[^\n]*\n.*?^[ \t]*\1[ \t]*$", re.M | re.S)
# A code span opens with a run of N backticks and closes at the next run of exactly N (CommonMark).
# The old single-backtick form read `` [`x`](/p) `` as an empty span + a span on the label, so the
# link around the label was taken as live (実測: a syntax example of a link with a code label).
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)")
# GitHub math: `$$...$$`, or `$x$` with no space just inside either dollar and no digit after the
# closing one (so prose like "$ROOT と $HOME" or "$5 and $10" is NOT masked as math).
MATH = re.compile(r"\$\$.*?\$\$|\$(?=\S)[^$\n]*?(?<=\S)\$(?!\d)", re.S)
LINE_SUFFIX = re.compile(r":\d+(?::\d+)?(?:-\d+)?$")   # editor-style `file.py:12` / `:12:3`
LINE_ANCHOR = re.compile(r"^L\d+(?:-L?\d+)?$")   # GitHub / editor line refs, not headings
# `[title](#local_<uuid>)` opens another session in the Claude desktop app; a saved chat or a record of
# one carries it. It has no path and names no place in the file. Only the exact form is excused: with a
# path in front, or with anything but a full uuid, it is an ordinary anchor and is checked.
APP_SESSION_LINK = re.compile(r"^local_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
_cache: dict[Path, set] = {}


def protected_mask(text: str) -> list[bool]:
    """True for every char inside a fence, an inline code span or math. Links whose `](` starts
    in a protected char are examples/formulas, not links. A mask (not deletion) keeps offsets,
    so a fixer can rewrite links in place without touching the protected regions."""
    mask = [False] * len(text)
    for rx in (FENCE, CODE_SPAN, MATH):
        for m in rx.finditer(text):
            if not mask[m.start()]:
                for i in range(m.start(), m.end()):
                    mask[i] = True
    return mask


def live_markdown(text: str) -> str:
    """Blank out fences, code spans and math with spaces (same length): a link shown AS SYNTAX
    (`[x](#slug)`) or a formula like `$[a,b](2)$` is not a link, while a real link whose label is
    code (`` [`name`](#a) ``) keeps its `](#a)` and is still checked."""
    mask = protected_mask(text)
    return "".join(" " if (mk and ch != "\n") else ch for ch, mk in zip(text, mask))


def split_target(target: str) -> tuple[str, str, str]:
    """`dir/x.md:12#frag` -> ('dir/x.md', ':12', 'frag'). Path part is still %XX-encoded."""
    path_part, _, frag = target.partition("#")
    m = LINE_SUFFIX.search(path_part)
    suffix = m.group(0) if m else ""
    return (path_part[: m.start()] if m else path_part), suffix, frag


def resolve(src: Path, path_part: str) -> Path:
    """Resolve a link path the way a renderer does: from the source's REAL directory (a
    symlinked copy does not move the base), with %XX decoded."""
    from urllib.parse import unquote
    return (src.resolve().parent / unquote(path_part)) if path_part else src.resolve()


# git env a commit in progress sets (index / dir of THAT repo); inherited, `git -C <other repo>` would
# read the committing repo's temporary index instead of the other repo's own
_GIT_REPO_ENV = ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_PREFIX", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")


def _git_top(d: Path, cache: dict) -> Path | None:
    """Nearest enclosing work tree (a dir holding `.git`, a dir or a worktree file), or None."""
    chain = []
    cur = d
    while True:
        if cur in cache:
            top = cache[cur]
            break
        chain.append(cur)
        if (cur / ".git").exists():
            top = cur
            break
        if cur.parent == cur:
            top = None
            break
        cur = cur.parent
    for c in chain:
        cache[c] = top
    return top


def git_ignored(paths: list[Path]) -> set[Path]:
    """The subset of `paths` that git ignores: untracked AND matched by an ignore rule of its own repo.
    A tracked file is never reported (git check-ignore's default), so a tracked copy stays checked even
    where a rule would match it. Paths outside any work tree, and any git failure, count as not ignored
    (= the scan stays as wide as before)."""
    import subprocess
    env = {k: v for k, v in os.environ.items() if k not in _GIT_REPO_ENV}
    tops: dict = {}
    by_top: dict[Path, list[Path]] = {}
    for p in paths:
        top = _git_top(p.parent, tops)
        if top is not None:
            by_top.setdefault(top, []).append(p)
    out: set[Path] = set()
    for top, ps in by_top.items():
        rels = {}
        for p in ps:
            try:
                rels[str(p.relative_to(top))] = p
            except ValueError:
                continue
        if not rels:
            continue
        try:
            r = subprocess.run(["git", "-C", str(top), "check-ignore", "-z", "--stdin"],
                               input="\0".join(rels) + "\0", capture_output=True, text=True,
                               env=env, timeout=60)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode not in (0, 1):
            continue
        out.update(rels[x] for x in r.stdout.split("\0") if x in rels)
    return out


def iter_markdown_sources(base: Path, repos: list[str], skip_git_ignored: bool = True):
    """Every .md under the roots, once per REAL file (a symlink to a file that is also reached
    through its own repo is skipped, so it is neither scanned twice nor resolved from the
    symlink's directory). Files git ignores in their own repo are skipped (2026-11-16): they are
    machine-local (candidate copies, scratch) = nothing a reader of the repo can follow, and a copy
    written to be applied elsewhere has links that only resolve at its destination (実測: every
    --strict failure of one run came from such untracked copies on one machine)."""
    seen: set[Path] = set()
    base_real = base.resolve()
    roots = [base / r for r in repos] if repos else [base]
    cands: list[Path] = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            cands += [Path(dirpath) / fn for fn in filenames if fn.endswith(".md")]
    ignored = git_ignored(cands) if skip_git_ignored else set()
    for p in cands:
        if p in ignored:
            continue
        try:
            real = p.resolve()
        except OSError:
            continue
        if real in seen or (p.is_symlink() and not real.exists()):
            continue
        # a symlink whose target lives OUTSIDE the base belongs to another repo: a repo-local
        # gate (`--base "$ROOT"`) must not fail for that repo's links
        if p.is_symlink() and base_real not in real.parents:
            continue
        seen.add(real)
        yield p


def is_checkable_fragment(frag: str, path_part: str = "") -> bool:
    if not path_part and APP_SESSION_LINK.match(frag):
        return False
    return not LINE_ANCHOR.match(frag) and "<" not in frag and ">" not in frag


def anchors_in_text(body: str) -> set:
    """Explicit ids plus GitHub heading slugs of a markdown text (a file on disk or a git blob)."""
    body = FENCE.sub("", body)        # a `# comment` inside a bash fence is not a heading
    ids = set(EXPLICIT.findall(body))
    for h in re.findall(r"^#{1,6}\s+(.*)$", body, re.M):
        ids.add(gh_slug(rendered_heading_text(h)))
    return ids


def anchors_of(p: Path) -> set:
    if p in _cache:
        return _cache[p]
    try:
        body = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        _cache[p] = set()
        return _cache[p]
    _cache[p] = anchors_in_text(body)
    return _cache[p]


def rel_to(base: Path, p: Path) -> str:
    try:
        return str(p.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(p.resolve())


# Links whose landing file is still git-crypt ciphertext (a machine without the key, e.g. a CI runner):
# the anchors cannot be read, so the link is neither "resolves" nor "broken". scan() counts them here
# (landing file -> refs) and main() declares them, instead of reporting every anchor in them as missing.
LOCKED_REFS: dict[str, int] = {}


def is_locked(p: Path) -> bool:
    try:
        with open(p, "rb") as fh:
            return fh.read(10).startswith(b"\x00GITCRYPT")
    except OSError:
        return False


def scan(base: Path, repos: list[str]) -> tuple[dict[str, list[str]], int]:
    broken: dict[str, list[str]] = {}
    checked = 0
    LOCKED_REFS.clear()
    for src in iter_markdown_sources(base, repos):
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for m in LINK.finditer(live_markdown(text)):
            path_part, _suffix, frag = split_target(m.group(1))
            if not frag or not is_checkable_fragment(frag, path_part):
                continue
            try:
                dest = resolve(src, path_part).resolve()
                ok = dest.exists()
            except OSError:
                continue
            checked += 1
            if not ok or dest.suffix != ".md":
                continue          # missing paths are fix-md-links.py's business
            if is_locked(dest):
                key = rel_to(base, dest)
                LOCKED_REFS[key] = LOCKED_REFS.get(key, 0) + 1
                continue
            if frag not in anchors_of(dest):
                broken.setdefault(f"{rel_to(base, dest)}#{frag}", []).append(rel_to(base, src))
    return broken, checked


def _blob(repo: Path, spec: str) -> str | None:
    rc, data = read_blob(spec, cwd=str(repo))
    return data.decode("utf-8", "replace") if rc == 0 else None


def _git_z(repo: Path, *args: str) -> list[str]:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if r.returncode not in (0, 1):      # git grep: 1 = no match
        raise RuntimeError(f"git {args[0]}: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return [n for n in r.stdout.decode("utf-8", "surrogateescape").split("\0") if n]


def broken_in(src: Path, text: str, anchors) -> dict[str, tuple[Path, str]]:
    """{link target as written: (landing file, fragment)} of the links of one file whose anchor is missing."""
    out = {}
    for m in LINK.finditer(live_markdown(text)):
        path_part, _suffix, frag = split_target(m.group(1))
        if not frag or not is_checkable_fragment(frag, path_part):
            continue
        try:
            dest = resolve(src, path_part).resolve()
            if dest.suffix != ".md" or not (dest == src.resolve() or dest.exists()) or is_locked(dest):
                continue
        except OSError:
            continue
        if frag not in anchors(dest):
            out[f"{path_part}#{frag}"] = (dest, frag)
    return out


def scan_staged(repo: Path) -> tuple[list, list]:
    """([(source, link, landing file)], [(source, link)]): links this commit writes broken, and links of other
    files to an anchor this commit removes. Both against the content about to be committed."""
    names = [n for n in _git_z(repo, "diff", "--cached", "-z", "--name-only", "--diff-filter=ACMR") if n.endswith(".md")]
    now, removed = {}, {}
    for n in names:
        text = _blob(repo, f":{n}")
        if text is not None and not text.startswith("\0GITCRYPT"):
            now[(repo / n).resolve()] = (n, text)

    def anchors(dest: Path) -> set:
        return anchors_in_text(now[dest][1]) if dest in now else anchors_of(dest)

    new = []
    for path, (n, text) in now.items():
        broken = broken_in(repo / n, text, anchors)
        old = _blob(repo, f"HEAD:{n}")
        if old is not None:
            gone = anchors_in_text(old) - anchors_in_text(text)
            if gone:
                removed[path] = gone
            if broken:      # a link that was broken before this commit is not this commit's
                was = broken_in(repo / n, old, lambda d: anchors_in_text(old) if d == path else anchors_of(d))
                broken = {k: v for k, v in broken.items() if k not in was}
        new += [(n, k, rel_to(repo, dest)) for k, (dest, _) in broken.items()]
    orphaned = []
    frags = sorted({f for g in removed.values() for f in g})
    for i in range(0, len(frags), 200):
        pats = [x for f in frags[i:i + 200] for x in ("-e", "#" + f)]
        for n in _git_z(repo, "grep", "-l", "-z", "-F", *pats, "--", "*.md"):
            src = repo / n
            if src.resolve() in now:
                continue        # its own links were judged above
            try:
                text = src.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for k, (dest, frag) in broken_in(src, text, anchors).items():
                if frag in removed.get(dest, ()):
                    orphaned.append((n, k))
    return new, sorted(set(orphaned))


def staged_main() -> int:
    """exit 1 = this commit breaks an anchor link; 3 = the check did not run (the hooks do not block on it)."""
    if os.environ.get("CLAUDE_MD_ANCHORS_GUARD") == "0":
        return 0
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
        new, orphaned = scan_staged(Path(top or ".").resolve())
    except Exception as e:                                   # noqa: BLE001
        print(f"[check-md-anchors] the staged check did not run, commit NOT blocked: {e!r}")
        return 3
    if not new and not orphaned:
        return 0
    if new:
        print(f"[check-md-anchors] {len(new)} link(s) in staged markdown name an anchor their landing file does not have:")
        for n, k, dest in new:
            where = "this file has no such anchor: name the file it is in, as path#anchor" if k.startswith("#") else dest
            print(f"  {n}  ::  {k}   ({where})")
    if orphaned:
        print(f"[check-md-anchors] this commit removes anchor(s) that {len(orphaned)} link(s) in other files still name:")
        for n, k in orphaned:
            print(f"  {n}  ::  {k}")
    print("fix the link (an example is not a link inside backticks or a code fence), or keep the old id with "
          "<a id=\"...\"></a>; closest anchors: check-md-anchors.py --base . --suggest. Bypass: CLAUDE_MD_ANCHORS_GUARD=0")
    return 1


def anchor_index(base: Path) -> dict[str, list[Path]]:
    """anchor -> every real .md file under base that defines it (for "the section lives elsewhere")."""
    idx: dict[str, list[Path]] = {}
    for src in iter_markdown_sources(base, []):
        real = src.resolve()
        for a in anchors_of(real):
            idx.setdefault(a, []).append(real)
    return idx


def suggest(base: Path, key: str, srcs: list[str], idx: dict[str, list[Path]]) -> list[str]:
    """Where a broken anchor probably meant to land: the closest real anchors in the landing file,
    and other files that define exactly that anchor (the usual shape after a split or when a plan
    points `#` at a section of another doc). Candidates only; a person picks."""
    import difflib
    destrel, _, frag = key.rpartition("#")
    dest = (base / destrel).resolve()
    out = []
    near = difflib.get_close_matches(frag, sorted(anchors_of(dest)), n=3, cutoff=0.5)
    if near:
        out.append("closest in that file: " + ", ".join(f"#{n}" for n in near))
    homes = [h for h in idx.get(frag, []) if h != dest]
    for h in homes[:3]:
        src = (base / srcs[0]).resolve()
        rel = os.path.relpath(h, src.parent).replace(" ", "%20")
        out.append(f"defined in {rel_to(base, h)} -> from {srcs[0]}: ({rel}#{frag})")
    if len(homes) > 3:
        out.append(f"... defined in {len(homes) - 3} more file(s)")
    if not out:
        out.append("no candidate: the section may be gone; read the landing file's git log")
    return out


def selftest_staged(check) -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td).resolve() / "r"
        other = Path(td).resolve() / "other"
        (repo / "sub").mkdir(parents=True)
        other.mkdir()

        def g(*a):
            subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t", "-c",
                            "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *a], check=True, capture_output=True)

        def put(rel, text, add=True):
            (repo / rel).write_text(text, encoding="utf-8")
            if add:
                g("add", rel)
            _cache.clear()

        g("init", "-q")
        (other / "o.md").write_text("## There\n", encoding="utf-8")
        put("a.md", "## Kept\n## Going away\n[old](#never-was)\n")
        put("sub/b.md", "[x](../a.md#going-away)\n[y](../a.md#kept)\n")
        g("commit", "-qm", "1")
        put("sub/c.md", "[self](#kept)\n[ok](../a.md#kept)\n[ok2](../../other/o.md#there)\n[bad](../../other/o.md#here)\n`[ex](#example)`\n")
        new, orphaned = scan_staged(repo)
        check("--staged: a new file's link to a section of another doc, written as #x, is caught; a real one is not",
              [(n, k) for n, k, _ in new] == [("sub/c.md", "#kept"), ("sub/c.md", "../../other/o.md#here")] and not orphaned)
        put("sub/c.md", "[ok](../a.md#kept)\n", add=False)
        check("--staged reads the index: a working-tree fix that is not staged still fails  [foil]", len(scan_staged(repo)[0]) == 2)
        g("add", "sub/c.md")
        check("--staged passes once the fix is staged", scan_staged(repo) == ([], []))
        put("a.md", "## Kept\nmore\n## Going away\n[old](#never-was)\n")
        check("--staged: a link that was already broken in HEAD is not this commit's", scan_staged(repo) == ([], []))
        put("a.md", "## Kept\n## Renamed\n[old](#never-was)\n[n](#renamed)\n")
        check("--staged: a removed heading that another file names is reported with that file",
              scan_staged(repo) == ([], [("sub/b.md", "../a.md#going-away")]))
        put("a.md", "## Kept\n<a id=\"going-away\"></a>\n## Renamed\n")
        check("--staged: keeping the old id passes", scan_staged(repo) == ([], []))
        me = str(Path(__file__).resolve())
        put("sub/c.md", "[self](#kept)\n")
        runs = [subprocess.run([sys.executable, me, "--staged"], cwd=repo, capture_output=True, text=True,
                               env={**os.environ, **e}) for e in ({}, {"CLAUDE_MD_ANCHORS_GUARD": "0"})]
        check("--staged exits 1 with the finding, 0 under the escape env",
              [r.returncode for r in runs] == [1, 0] and "do not have" not in runs[0].stdout
              and "sub/c.md  ::  #kept" in runs[0].stdout and runs[1].stdout == "")


def selftest() -> int:
    import tempfile
    ok = True

    def check(label: str, cond: bool) -> None:
        nonlocal ok
        print(f"[{'PASS' if cond else 'FAIL'}] {label}")
        ok = ok and cond

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "r1").mkdir()
        (base / "r2").mkdir()
        # r2/doc.md holds the real anchor; r1/doc.md is a stub WITHOUT it (the split shape)
        (base / "r2" / "doc.md").write_text(
            '<a id="real"></a>\n## Some Heading\n', encoding="utf-8")
        (base / "r1" / "doc.md").write_text("stub, no anchors\n", encoding="utf-8")
        (base / "r1" / "src.md").write_text(
            "ok cross-repo [x](../r2/doc.md#real)\n"
            "ok heading slug [y](../r2/doc.md#some-heading)\n"
            "broken [z](../r2/doc.md#missing)\n"
            "self ok [s](#here)\n<a id=\"here\"></a>\n"
            "self broken [t](#nowhere)\n"
            "no fragment [u](../r2/doc.md)\n"
            "external [v](https://example.com/a#b)\n", encoding="utf-8")
        broken, checked = scan(base, [])
        keys = set(broken)
        check("cross-repo link to the real anchor resolves (not matched against the stub)",
              not any("#real" in k for k in keys))
        check("heading slug resolves", not any("some-heading" in k for k in keys))
        check("broken cross-repo anchor is reported", any(k.endswith("doc.md#missing")
                                                          for k in keys))
        check("broken SAME-FILE anchor is reported  [check-inbound-refs does not look here]",
              any(k.endswith("src.md#nowhere") for k in keys))
        check("working same-file anchor is not reported", not any("#here" in k for k in keys))
        # 7 links in the fixture; the external one and the fragment-less one are not counted
        check("external and fragment-less links are ignored", checked == 5)
        check("exactly 2 broken", len(broken) == 2)
        idx = anchor_index(base)
        key_missing = next(k for k in keys if k.endswith("doc.md#missing"))
        check("--suggest with no candidate says so instead of guessing",
              any("no candidate" in s for s in suggest(base, key_missing, broken[key_missing], idx)))
        (base / "r1" / "src2.md").write_text("[w](doc.md#real)\n[h](../r2/doc.md#some-headng)\n", encoding="utf-8")
        broken2, _ = scan(base, ["r1"])
        k_stub = next(k for k in broken2 if k.endswith("r1/doc.md#real"))
        s_stub = suggest(base, k_stub, broken2[k_stub], idx)
        check("--suggest points a stub-landing link at the file that defines the anchor",
              any("(../r2/doc.md#real)" in s for s in s_stub))
        k_typo = next(k for k in broken2 if k.endswith("#some-headng"))
        check("--suggest offers the closest real anchor in the landing file",
              any("#some-heading" in s for s in suggest(base, k_typo, broken2[k_typo], idx)))

    # GitHub slugs, code spans, fences, line refs (2026-09-13 false-positive fixes)
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "d.md").write_text(
            "## foo.py — bar.yaml → baz\n"
            "```bash\n# not-a-heading\n```\n"
            "ok github double dash [a](#foopy--baryaml--baz)\n"
            "collapsed form is NOT github's [b](#foopy-baryaml-baz)\n"
            "syntax example `[x](#shown-as-code)` is not a link\n"
            "```md\n[y](#inside-fence)\n```\n"
            "line ref [c](#L53) and range [d](#L10-L20)\n"
            "placeholder [e](#<slug>)\n"
            "session link [s](#local_01234567-89ab-cdef-0123-456789abcdef)\n"
            "not a session link [s1](#local_notes), [s2](#local_01234567-89ab-cdef-0123)\n"
            "with a path [s3](d.md#local_01234567-89ab-cdef-0123-456789abcdee)\n"
            "backticked label is still a link [`name`](#really-missing)\n"
            "double-backtick example `` [`name`](#in-double-span) `` is not a link\n"
            "an unclosed `` run does not hide [g](#after-unclosed-run)\n"
            "fence heading must not count [f](#not-a-heading)\n", encoding="utf-8")
        broken, _ = scan(base, [])
        keys = {k.split("#", 1)[1] for k in broken}
        check("GitHub double-dash slug resolves (spaces are not collapsed)",
              "foopy--baryaml--baz" not in keys)
        check("the collapsed slug is reported  [foil for the old \\s+ collapse]",
              "foopy-baryaml-baz" in keys)
        check("link shown inside an inline code span is not checked", "shown-as-code" not in keys)
        check("link inside a fenced block is not checked", "inside-fence" not in keys)
        check("#L53 / #L10-L20 line refs are not checked", not ({"L53", "L10-L20"} & keys))
        check("<slug> placeholder is not checked", "<slug>" not in keys)
        check("a desktop-app session link (#local_<uuid>, no path) is not checked",
              "local_01234567-89ab-cdef-0123-456789abcdef" not in keys)
        check("other #local_... anchors, and the same form behind a path, are still checked  [foil]",
              {"local_notes", "local_01234567-89ab-cdef-0123", "local_01234567-89ab-cdef-0123-456789abcdee"} <= keys)
        check("a real link whose label is backticked is still checked  [foil for over-stripping]",
              "really-missing" in keys)
        check("a `# comment` inside a fence does not create an anchor",
              "not-a-heading" in keys)
        check("a link inside a double-backtick span (with a backticked label) is not checked",
              "in-double-span" not in keys)
        check("an unclosed backtick run masks nothing  [foil for over-masking]",
              "after-unclosed-run" in keys)
    # renderer-faithful resolution (2026-09-13): symlinks, %XX, math, prose with dollars
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "repo" / "docs").mkdir(parents=True)
        (base / "repo" / "docs" / "t a.md").write_text("## Real\n", encoding="utf-8")
        (base / "repo" / "docs" / "doc.md").write_text(
            "rel from real dir [a](t%20a.md#real)\n"
            "broken via encoded path [b](t%20a.md#nope)\n"
            "formula $[x](#in-math)$ is not a link\n"
            "- a list item with an indented fence:\n\n  ```\n  [y](#in-indented-fence)\n  ```\n"
            "prose $ROOT と $HOME [c](#prose-dollar-missing) is still checked\n", encoding="utf-8")
        os.symlink(base / "repo" / "docs" / "doc.md", base / "LINK.md")   # symlinked copy at top
        broken, _ = scan(base, [])
        keys = set(broken)
        check("%20 path resolves and its anchor is checked",
              not any(k.endswith("#real") for k in keys) and any(k.endswith("#nope") for k in keys))
        check("a symlinked copy resolves from the REAL directory (no false break from LINK.md)",
              not any("t%20a" in k or k.startswith("t a") for k in keys if "nope" not in k))
        check("the symlinked copy is not scanned twice", len(broken.get(
            next((k for k in keys if k.endswith("#nope")), ""), [])) == 1)
        check("a link inside $math$ is not checked", not any("in-math" in k for k in keys))
        check("a link inside an INDENTED fence (list item) is not checked  [foil: column-0 fences only]",
              not any("in-indented-fence" in k for k in keys))
        # repo-local run: a symlink inside repo/ that points OUTSIDE repo/ is another repo's file
        (base / "other").mkdir()
        (base / "other" / "foreign.md").write_text("[f](#foreign-missing)\n", encoding="utf-8")
        os.symlink(base / "other" / "foreign.md", base / "repo" / "FOREIGN.md")
        local, _ = scan(base / "repo", [])
        check("repo-local scan does not follow a symlink out of the repo  [foil]",
              not any("foreign-missing" in k for k in local))
        check("prose with two dollars does not hide a real link  [foil for over-masking]",
              any("prose-dollar-missing" in k for k in keys))
    # a landing file that is still git-crypt ciphertext (no key on this machine) is unverifiable, not broken
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "r").mkdir()
        (base / "r" / "secret.md").write_bytes(b"\x00GITCRYPT\x00" + bytes(range(256)))
        (base / "r" / "plain.md").write_text("## Real\n", encoding="utf-8")
        (base / "r" / "src.md").write_text(
            "[a](secret.md#any-anchor) [b](secret.md#other) [c](plain.md#gone)\n", encoding="utf-8")
        broken, _ = scan(base, [])
        check("anchors in a git-crypt-locked file are not reported as missing  [foil: ciphertext read as text]",
              not any("secret.md" in k for k in broken))
        check("... they are counted as unchecked instead", LOCKED_REFS == {"r/secret.md": 2})
        check("a plaintext file next to it is still checked", any(k.endswith("plain.md#gone") for k in broken))

    # files git ignores in their own repo are not scanned; a TRACKED file under an ignored pattern still is
    saved = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")   # no personal excludes file
    try:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            (repo / "plans" / "x" / "candidates").mkdir(parents=True)
            (base / "loose").mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / "plans" / "x" / ".gitignore").write_text("candidates/\n", encoding="utf-8")
            (repo / "plans" / "x" / "candidates" / "copy.md").write_text("[a](#ignored-copy-missing)\n", encoding="utf-8")
            (repo / "plans" / "x" / "candidates" / "kept.md").write_text("[b](#tracked-copy-missing)\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "-f", "plans/x/candidates/kept.md"], check=True)
            (repo / "live.md").write_text("[c](#live-missing)\n", encoding="utf-8")
            (base / "loose" / "n.md").write_text("[d](#outside-repo-missing)\n", encoding="utf-8")
            broken, _ = scan(base, [])
            keys = {k.split("#", 1)[1] for k in broken}
            check("an untracked file git ignores is not scanned", "ignored-copy-missing" not in keys)
            check("a TRACKED file under an ignored pattern is still scanned  [foil: hiding tracked copies]",
                  "tracked-copy-missing" in keys)
            check("an ordinary file of the repo and a file outside any repo are still scanned",
                  {"live-missing", "outside-repo-missing"} <= keys)
            every = [p.name for p in iter_markdown_sources(base, [], skip_git_ignored=False)]
            check("skip_git_ignored=False lists the ignored file too", "copy.md" in every)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    check("split_target keeps the editor line suffix apart",
          split_target("dir/x.md:12#frag") == ("dir/x.md", ":12", "frag"))

    check("a link inside a heading contributes only its label to the slug",
          gh_slug(rendered_heading_text("1.2 the artifact [anchor.py](scripts/anchor.py)"))
          == "12-the-artifact-anchorpy")
    check("an explicit <a id> tag contributes nothing to the heading slug",
          gh_slug(rendered_heading_text('<a id="x"></a>2.4 Errata marker')) == "24-errata-marker")
    check("gh_slug matches github-slugger on the em-dash case",
          gh_slug("sync-shared-style.py — shared-style-targets.yaml → paper-style-l2.md")
          == "sync-shared-stylepy--shared-style-targetsyaml--paper-style-l2md")

    selftest_staged(check)
    print("\nALL PASS" if ok else "\nFAILED")
    return 0 if ok else 1


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--base", type=Path, default=Path.home() / "Claude")
    p.add_argument("--repo", action="append", default=[])
    p.add_argument("--list", action="store_true", help="print every source of every break")
    p.add_argument("--suggest", action="store_true",
                   help="under each break, print the closest real anchors and files that define it")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--staged", action="store_true", help="pre-commit: only the #anchor links this commit breaks (exit 1)")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if a.staged:
        return staged_main()

    broken, checked = scan(a.base, a.repo)
    if LOCKED_REFS:       # declared even under --quiet: an unchecked link is not a green one
        print(f"[check-md-anchors] SKIP: {sum(LOCKED_REFS.values())} ref(s) land in "
              f"{len(LOCKED_REFS)} git-crypt-locked file(s) — anchors not checked "
              f"({', '.join(sorted(LOCKED_REFS))})")
    if not broken:
        if not a.quiet:
            print(f"[check-md-anchors] {checked} anchored link(s): all resolve")
        return 0
    total = sum(len(v) for v in broken.values())
    print(f"[check-md-anchors] {total} ref(s) to {len(broken)} anchor(s) that do not exist "
          f"in the file the path lands on (of {checked} checked)")
    idx = anchor_index(a.base) if a.suggest else {}
    for key, srcs in sorted(broken.items(), key=lambda kv: -len(kv[1])):
        print(f"  {key}   <- {len(srcs)} ref(s)")
        for s in (srcs if a.list else srcs[:2]):
            print(f"      {s}")
        if not a.list and len(srcs) > 2:
            print(f"      ... +{len(srcs) - 2} (--list for all)")
        if a.suggest:
            for line in suggest(a.base, key, srcs, idx):
                print(f"      ? {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
