#!/usr/bin/env python3
r"""check-unpublished-quote.py — Stop verbatim text of unpublished documents (your private manuscripts, and third-party records you keep privately) from being committed to a public repo: matches quoted spans, long prose runs and Japanese character runs in the staged added lines or a commit message against hashed shingles of the declared sources; --selftest.

Why (2026-09-13): examples in public convention docs quoted unpublished manuscripts, three times in one week,
although a written rule forbade it (claude-config CLAUDE.md#non-identifier-content-leak). Every existing gate
looks for identifiers (names, e-mail, repo names, paths) or for Japanese text of local-only repos, so English
manuscript sentences passed all of them. This gate covers the verbatim part only: a paraphrase of an
unpublished result still passes, and the written rule still applies to it.

Three detectors, calibrated by replaying the public repos' history (--replay):
  quoted span  = text inside `backticks`, "double quotes", “curly quotes” or the Japanese brackets 「…」 / 『…』
                 (each pair of a nesting is its own span, so 「… 『inner』 …」 checks the inner quotation too)
                 with >= QUOTE_MIN_WORDS words and >= QUOTE_MIN_CONTENT content words, every QUOTE_K-word window
                 of which occurs in a source. The leaked examples were short quotations of this kind. Japanese
                 documents quote with the brackets; until 2026-10-19 an English sentence inside them passed.
  prose run    = PROSE_K consecutive content words (>= 3 letters, not a function word) that occur in a source,
                 outside fenced code blocks. Catches a copied sentence or paragraph without quote marks.
  japanese run = JA_K consecutive characters (whitespace removed, NFKC) holding >= JA_MIN kana/kanji that occur in
                 a source, over consecutive added lines: quoted or not, and inside fenced code blocks too (a record
                 pasted as an example in a ``` block is the leak this is for). A leading list / quote / comment
                 marker of each line is dropped before the lines are joined. The two word detectors never see
                 Japanese (it breaks their runs), so until 2026-11-09 a copied Japanese sentence of a third party
                 passed every gate of a public repo (measured). JA_K and JA_MIN are the values
                 check-confidential-leak.py calibrated for its Japanese fingerprints. Replaying the full history of
                 every public repo, a real copy was caught and the false positives were of two forms (measured):
                 the headings of an official form that a source also holds (settled with `public:` below) and one
                 sentence kept both in a public doc and in a private record (settled by keeping it in one place).
                 A fragment shorter than JA_K passes.
Text is normalised first: LaTeX comments, math, preamble, citation/label keys and control sequences are removed,
and so is code in a LaTeX source (\texttt / \lstinline / \mintinline, \verb, a brace group that holds \ttfamily, an
environment that starts with \ttfamily, verbatim / lstlisting / minted / alltt environments: a shell command quoted
in a manuscript matched the same command in a public CI file as a prose run, measured; and Lua: luacode / luacode*
environments, the argument of \directlua / \luadirect / \luaexec / \latelua). Only a file with \begin{document} loses
its preamble: a file read with \input from a preamble keeps its definitions indexed, because a preamble data file can
hold quoted third-party text in \newcommand bodies (measured). Shingles present in REPO_DF_MAX or more top-level dirs
are boilerplate and ignored (each detector separately).

Where it runs: public-precommit-runner.sh (staged) and commit-msg-leak-guard-runner.sh (message), and only in
repos with .claude/public-repo.marker. Private repos are never checked (they quote their own manuscripts).

Sources = a config file (the runners pass the personal layer's unpublished-sources.txt; or --config, or
$CLAUDE_UNPUBLISHED_SOURCES, or ~/.claude/unpublished-sources.txt). One directive per line, `#` = comment:
    discover: ~/Claude .tex      files with this suffix under the non-public top-level dirs of ~/Claude
    include: ~/Dropbox/drafts/**/*.tex    extra sources (glob, ** allowed)
    exclude: */published-articles/*       fnmatch on the absolute path (published or third-party text)
    public: ~/forms/kit/sample.tex sha256:<hex>   one source file whose text is known to be public (an official form
                                          or kit kept unchanged next to the owner's filled copy): its shingles are
                                          subtracted from the index while the file's SHA-256 is the declared one. Ignored
                                          unless it is one of the sources, and ignored inside a public repo (a live public
                                          file would hide its own future content). The real path is checked (a symlink
                                          does not get round either rule)
No config, or no readable source = not armed = exit 0 (fail-open). `--check-wiring` says which, via canaries. Run
without a config (by hand: the hooks pass one or do not call), it says on stderr that nothing was compared: a silent 0
read as "no match" (measured).
The index is cached per source file under ~/.cache/claude-unpublished-index (hashes only, never text). Every cache
file is written to a temp name and renamed into place and carries its payload's length + digest, so gates running at
the same time (parallel commits, the tree inventory, a check runner replaying several repos) never read a half-written
index as a shorter one; a torn or mismatched file is a cache miss, recomputed from the source (measured: a cold rebuild
of a few hundred sources takes seconds).

Exit: 0 = nothing matched or not armed / 1 = verbatim unpublished text in a public commit / 3 = internal error
(the runners do not block on 3). The matched text is never printed, only file, line, source and kind.
Bypass once: CLAUDE_UNPUBLISHED_GUARD=0 git commit ... (e.g. a quote of an already published version).

Usage:
  check-unpublished-quote.py [--config PATH]                   staged added lines of the current repo
  check-unpublished-quote.py --message-file PATH [--config PATH]
  check-unpublished-quote.py --check-wiring [--through-hooks] [--config PATH]
                                        armed? + canaries through the real index; --through-hooks also commits the
                                        canaries through the installed pre-commit and commit-msg hooks of a temp
                                        public repo (the hooks use the personal layer the runners resolve)
  check-unpublished-quote.py --scan-tree REPO [--config PATH]   audit every tracked text file of a repo as it is now
                                        (the gate itself only sees added lines; this is the inventory of older text)
  check-unpublished-quote.py --explain PATH:LINE [--config PATH]   print which words of that one line a source holds
  check-unpublished-quote.py --replay REPO [--max-commits N] [--prose-k K] [--quote-min N] [--config PATH]
  check-unpublished-quote.py --selftest
"""
from __future__ import annotations

import argparse
import array
import bisect
import bisect
import fnmatch
import glob
import hashlib
import heapq
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
try:  # 公刊済みの書誌の行は対象外 (lib/published_metadata.py)。 無ければ外さない = 鳴る側
    from published_metadata import metadata_line_numbers as _published_lines, applies_to as _published_applies
except ImportError:  # pragma: no cover
    _published_lines = lambda path, text: set()  # noqa: E731
    _published_applies = lambda path: False  # noqa: E731
try:  # blob は worktree に出したときの中身で読む = git-crypt の暗号化 path も平文 (lib/git_blob.py)
    from git_blob import read_blob_text as _read_blob_text
except ImportError:  # pragma: no cover
    def _read_blob_text(spec, cwd=None):
        r = subprocess.run(["git", "show", spec], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else None

PROSE_K = 6
QUOTE_K = 5
QUOTE_MIN_WORDS = 5
QUOTE_MIN_CONTENT = 3
REPO_DF_MAX = 3
JA_K = 24                    # characters per Japanese window (whitespace removed, NFKC); = check-confidential-leak.py
JA_MIN = 4                   # kana + kanji in a window, fewer = an ASCII window (the word detectors' business)
INDEX_VERSION = 7            # 5: cache files are atomic + self-describing (length + digest), see Index / 6: the ja family
                             #    and code removed from LaTeX sources / 7: Lua code (luacode, \directlua) removed too
UNION_MAGIC = b"UQIDX5\n"
MARKER = Path(".claude") / "public-repo.marker"
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "claude-unpublished-index"
POINTER = Path.home() / ".claude" / "unpublished-sources.txt"

STOP = frozenset("""
the and for with that this from are was were which its into than then have has had not but can may one two
all any each only also such both more most same other where when what who how why our their these those there
here will would should could been being over under between through per via upon about above below after before
while whose them they his her him she you your out off own very just even much many some well does did done
""".split())
CJK = "\u3000-\u303f\u3040-\u30ff\u4e00-\u9fff\uff00-\uffef"
TOKEN_RE = re.compile(rf"(?P<cjk>[{CJK}]{{2,}})|(?P<w>[A-Za-z]+)")
MATH_ENVS = "equation|align|gather|multline|eqnarray|displaymath|alignat|flalign|figure|table|tabular|thebibliography|tikzpicture"
MATH_BLOCK_RE = re.compile(rf"\\begin\{{({MATH_ENVS})\*?\}}.*?\\end\{{\1\*?\}}", re.S)
DISPLAY_RE = re.compile(r"\\\[.*?\\\]|\\\(.*?\\\)|\$\$.*?\$\$", re.S)
INLINE_MATH_RE = re.compile(r"(?<!\\)\$[^$\n]*(?<!\\)\$")
KEY_CMD_RE = re.compile(r"\\(?:cite[a-z]*|[cC]ref|labelcref|eqref|ref|autoref|pageref|label|input|include|"
                        r"includegraphics|url|href|bibliography|bibliographystyle|usepackage|documentclass)"
                        r"\*?(?:\[[^\]]*\])*\{[^}]*\}")
CS_RE = re.compile(r"\\[A-Za-z@]+\*?")
# code in a LaTeX source is not prose: a shell command quoted in a manuscript matched the same command in a public CI
# file (measured). Removed whole: \texttt{..} / \lstinline{..} (one argument), \mintinline{lang}{..} (two), \verb|..|,
# a brace group that holds \ttfamily ({\small\ttfamily ..}), an environment that starts with \ttfamily
# (\begin{quote}\small\ttfamily .. \end{quote}: the switch ends with its environment, the form of the measured false
# positive) and verbatim-like environments. A \ttfamily anywhere else is left as text = stays indexed.
# Lua is code too (2026-11-30): the luacode / luacode* environments and the argument of \directlua / \luadirect /
# \luaexec / \latelua (one level of inner braces, a Lua table; deeper nesting is left as text = stays indexed).
# Measured: a LuaTeX tool written in a private preamble and moved to a public package matched almost every line.
CODE_ENV_RE = re.compile(r"\\begin\{(verbatim|Verbatim|lstlisting|minted|alltt|luacode)\*?\}.*?\\end\{\1\*?\}", re.S)
CODE_CMD_RE = re.compile(r"\\verb\*?([^A-Za-z\s]).*?\1"
                         r"|\\(?:texttt|lstinline)\*?(?:\[[^\]]*\])?\{[^{}]*\}"
                         r"|\\mintinline\*?(?:\[[^\]]*\])?\{[^{}]*\}\{[^{}]*\}"
                         r"|\\(?:directlua|luadirect|luaexec|latelua)\s*\{(?:[^{}]|\{[^{}]*\})*\}"
                         r"|\{[^{}]*?\\ttfamily\b[^{}]*\}")
CODE_TT_ENV_RE = re.compile(r"\\begin\{([A-Za-z]+\*?)\}(?:\[[^\]]*\])?(?:\s*\\(?:tiny|scriptsize|footnotesize|small|"
                            r"normalsize|large|Large)\b)*\s*\\ttfamily\b.*?\\end\{\1\}", re.S)
# a leading list / quote / heading / comment marker of a target line (dropped before lines are joined for the ja family)
LEAD_MARK_RE = re.compile(r"^\s*(?:(?:[>#*+\-]+|\d+[.)]|//|%|;)\s*)+")
COMMENT_RE = re.compile(r"(?<!\\)%.*")
ACK_RE = re.compile(r"\\(?:(?:sub)*section\*?\{Acknowledge?ments?\}|begin\{acknowledge?ments?\}|acknowledge?ments?\b)"
                    r".*?(?=\\(?:sub)*section|\\appendix|\\bibliography|\\begin\{thebibliography\}|\\end\{document\}|$)", re.S | re.I)
QUOTE_RE = re.compile(r"`([^`\n]{8,400})`|\"([^\"\n]{8,400})\"|\u201c([^\u201d\n]{8,400})\u201d")
JP_QUOTE_CLOSE = {"\u300d": "\u300c", "\u300f": "\u300e"}   # \u300d closes \u300c / \u300f closes \u300e (nested pairs: bracket_spans)
QUOTE_SPAN_MIN, QUOTE_SPAN_MAX = 8, 400                        # the same span length as QUOTE_RE
BREAK = None
FAMILIES = ("prose", "quote", "ja")


# ----------------------------------------------------------------------------- text -> word stream
def normalize(text: str, latex: bool) -> str:
    if latex:
        m = re.search(r"\\begin\{document\}", text)
        if m:
            text = text[m.end():]
        text = COMMENT_RE.sub("", text)
        text = CODE_ENV_RE.sub(" ", text)
        text = CODE_TT_ENV_RE.sub(" ", text)
        text = CODE_CMD_RE.sub(" ", text)
        text = ACK_RE.sub(" ", text)
        text = MATH_BLOCK_RE.sub(" ", text)
    text = DISPLAY_RE.sub(" ", text)
    text = INLINE_MATH_RE.sub(" ", text)
    text = KEY_CMD_RE.sub(" ", text)
    return CS_RE.sub(" ", text)


def is_content(w: str) -> bool:
    return len(w) >= 3 and w not in STOP


def tokens(text: str, latex: bool = False, family: str = "prose") -> list:
    out = []
    for m in TOKEN_RE.finditer(normalize(text, latex)):
        if m.group("cjk"):
            if out and out[-1] is not BREAK:
                out.append(BREAK)
            continue
        w = m.group("w").lower()
        if family == "quote" or is_content(w):
            out.append(w)
    return out


def ja_text(text: str, latex: bool = False) -> str:
    """The text the ja family reads: the same normalisation as the word families, then NFKC, whitespace removed."""
    return "".join(unicodedata.normalize("NFKC", normalize(text, latex)).split())


def _is_ja(ch: str) -> bool:
    return "぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" or ch == "\u3005"   # 々


def ja_shingles(s: str):
    """Yield (start index, hash) for every JA_K-character window of s that holds >= JA_MIN kana/kanji."""
    if len(s) < JA_K:
        return
    c = [0]
    for ch in s:
        c.append(c[-1] + _is_ja(ch))
    for i in range(len(s) - JA_K + 1):
        if c[i + JA_K] - c[i] >= JA_MIN:
            yield i, shingle_hash([s[i:i + JA_K]], "ja")


def shingle_hash(words, family: str = "prose") -> int:
    return int.from_bytes(hashlib.blake2b((family + ":" + " ".join(words)).encode(), digest_size=8).digest(), "big")


def shingles(stream, k: int, family: str = "prose"):
    """Yield (start index, hash) for every k-window without a BREAK."""
    run = []
    for i, t in enumerate(stream):
        if t is BREAK:
            run = []
            continue
        run.append(i)
        if len(run) >= k:
            s = run[-k]
            yield s, shingle_hash(stream[s:i + 1], family)


# ----------------------------------------------------------------------------- config and sources
def read_config(path):
    if not path:
        return None
    p = Path(os.path.expanduser(str(path)))
    if not p.is_file():
        return None
    cfg = {"discover": [], "include": [], "exclude": [], "public": []}
    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = (x.strip() for x in line.split(":", 1))
        if key in cfg and val:
            cfg[key].append(val)
    return cfg


NOT_ARMED = ("⚠️ [unpublished-quote] no sources file: nothing was compared, this is not \"0 findings\". "
             "Pass --config <personal layer>/unpublished-sources.txt (or $CLAUDE_UNPUBLISHED_SOURCES)")


def resolve_config(arg=None, env=None):
    env = os.environ if env is None else env
    for cand in (arg, env.get("CLAUDE_UNPUBLISHED_SOURCES"), str(POINTER)):
        cfg = read_config(cand)
        if cfg is not None:
            return cfg, cand
    return None, None


def source_files(cfg) -> list:
    found = set()
    for d in cfg["discover"]:
        parts = d.split()
        root = Path(os.path.expanduser(parts[0]))
        suffixes = tuple(parts[1:]) or (".tex",)
        if not root.is_dir():
            continue
        for top in sorted(root.iterdir()):
            if not top.is_dir() or top.name.startswith(".") or (top / MARKER).exists():
                continue
            for dp, dns, fns in os.walk(top):
                dns[:] = [x for x in dns if x not in (".git", "node_modules", "__pycache__", ".venv", "worktrees")]
                for fn in fns:
                    if fn.endswith(suffixes):
                        found.add(str(Path(dp) / fn))
    for g in cfg["include"]:
        for f in glob.glob(os.path.expanduser(g), recursive=True):
            if os.path.isfile(f):
                found.add(os.path.abspath(f))
    excl = [os.path.expanduser(x) for x in cfg["exclude"]]
    return sorted(f for f in found if not any(fnmatch.fnmatch(f, x) for x in excl))


def public_files(cfg, sources=()):
    """Files declared with `public: <file> sha256:<hex>` = a source file whose text is known to be public (an official form
    or kit kept unchanged next to the owner's filled copy). Their shingles are subtracted from the index. One file per
    line, pinned to its content: a file that changed since it was declared is not subtracted (the owner may have written
    into it), a file that is not one of the sources is not subtracted (the line is for public text a source holds, not a
    way to take any text out of the index), and a file inside a public repo is ignored (a live public file would subtract
    its own future content, so a leak written into it would hide). The real path is checked, so a symlink does not get
    round these. All fail towards blocking. Returns (subtracted files, [(file, reason not subtracted)])."""
    real_sources = {os.path.realpath(s) for s in sources}
    ok, skipped = [], []
    for line in cfg.get("public", []):
        parts = line.split()
        if len(parts) != 2 or not parts[1].startswith("sha256:"):
            skipped.append((line, "not `<file> sha256:<hex>`"))
            continue
        f = os.path.realpath(os.path.expanduser(parts[0]))
        if not os.path.isfile(f):
            skipped.append((f, "missing"))
        elif any((p / MARKER).is_file() for p in Path(f).parents):
            skipped.append((f, "inside a public repo"))
        elif f not in real_sources:
            skipped.append((f, "not a source file"))
        elif hashlib.sha256(Path(f).read_bytes()).hexdigest() != parts[1][len("sha256:"):].lower():
            skipped.append((f, "changed since it was declared"))
        else:
            ok.append(f)
    return sorted(set(ok)), skipped


def repo_label(path: str, cfg) -> str:
    for d in cfg["discover"]:
        root = Path(os.path.expanduser(d.split()[0]))
        try:
            return str(Path(path).relative_to(root))
        except ValueError:
            pass
    return path.replace(str(Path.home()), "~", 1)


def top_dir(path: str, cfg) -> str:
    return repo_label(path, cfg).split(os.sep, 1)[0]


# ----------------------------------------------------------------------------- index (cached hashes)
class Index:
    def __init__(self, cfg, prose_k=PROSE_K, cache_dir=CACHE_DIR, df_max=REPO_DF_MAX):
        self.cfg, self.cache, self.df_max = cfg, Path(cache_dir), df_max
        self.k = {"prose": prose_k, "quote": QUOTE_K, "ja": JA_K}
        self.files = source_files(cfg)
        self.public, self.public_skipped = public_files(cfg, self.files)
        self.per_file = {f: {} for f in FAMILIES}
        self.union = {f: array.array("Q") for f in FAMILIES}

    # Cache files are shared by every gate on the machine: parallel commits, the public-tree inventory and a
    # check runner that replays several repos at once all read and write the same directory. Two rules keep a
    # reader from ever seeing a shorter index than the writer meant: (1) every file is written to a temp name in
    # the same directory and renamed into place (os.replace is atomic), so a path holds either the old or the new
    # content, never a prefix; (2) every file carries the length and digest of its payload (meta names the bin's,
    # the union file has a header), so a stale/mismatched pair or a file torn by anything else reads as a miss and
    # is recomputed. A torn index is dangerous precisely because it fails open: fewer shingles = fewer blocks.
    def _write_atomic(self, path: Path, data: bytes) -> None:
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass

    @staticmethod
    def _read_pair(meta_p: Path, bin_p: Path, stamp) -> "array.array | None":
        try:
            meta = json.loads(meta_p.read_bytes())
            raw = bin_p.read_bytes()
            if meta["stamp"] != stamp or meta["n"] != len(raw) or meta["sha1"] != hashlib.sha1(raw).hexdigest():
                return None
        except (ValueError, KeyError, TypeError, OSError):
            return None
        a = array.array("Q")
        a.frombytes(raw)
        return a

    def _file_hashes(self, path: str, family: str) -> array.array:
        st = os.stat(path)
        key = hashlib.sha1(f"{INDEX_VERSION}:{family}:{self.k[family]}:{path}".encode()).hexdigest()
        meta_p, bin_p = self.cache / f"{key}.json", self.cache / f"{key}.bin"
        stamp = [st.st_size, st.st_mtime_ns]
        a = self._read_pair(meta_p, bin_p, stamp)
        if a is not None:
            return a
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        if family == "ja":
            a = array.array("Q", sorted({h for _, h in ja_shingles(ja_text(text, latex=path.endswith(".tex")))}))
        else:
            stream = tokens(text, latex=path.endswith(".tex"), family=family)
            a = array.array("Q", sorted({h for _, h in shingles(stream, self.k[family], family)}))
        raw = a.tobytes()
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
        except OSError:
            return a
        self._write_atomic(bin_p, raw)   # bin first, then the meta that vouches for it
        self._write_atomic(meta_p, json.dumps({"stamp": stamp, "n": len(raw), "sha1": hashlib.sha1(raw).hexdigest()}).encode())
        return a

    @staticmethod
    def _pack_union(a: array.array) -> bytes:
        raw = a.tobytes()
        return UNION_MAGIC + len(raw).to_bytes(8, "big") + hashlib.sha1(raw).digest() + raw

    @staticmethod
    def _unpack_union(data: bytes) -> "array.array | None":
        n = len(UNION_MAGIC)
        if len(data) < n + 28 or data[:n] != UNION_MAGIC:
            return None
        size, digest, raw = int.from_bytes(data[n:n + 8], "big"), data[n + 8:n + 28], data[n + 28:]
        if size != len(raw) or hashlib.sha1(raw).digest() != digest:
            return None
        a = array.array("Q")
        a.frombytes(raw)
        return a

    def _manifest(self) -> str:
        stamps = []
        for kind, files in (("source", self.files), ("public", self.public)):
            for f in files:
                try:
                    st = os.stat(f)
                except OSError:
                    continue
                stamps.append([kind, f, st.st_size, st.st_mtime_ns])
        blob = json.dumps([INDEX_VERSION, self.k, self.df_max, stamps]).encode()
        return hashlib.sha1(blob).hexdigest()

    def build(self):
        manifest = self._manifest()
        cached = {fam: self.cache / f"union-{fam}-{manifest}.bin" for fam in FAMILIES}
        loaded = {}
        for fam, p in cached.items():
            try:
                a = self._unpack_union(p.read_bytes())
            except OSError:          # vanished between the stat and the read (another gate rebuilt): rebuild
                a = None
            if a is None:
                break
            loaded[fam] = a
        if len(loaded) == len(FAMILIES):
            self.union = loaded
            return self          # per-file arrays are loaded only when a hit needs its source (sources_of)
        for family in FAMILIES:
            by_top = {}
            for f in self.files:
                try:
                    a = self._file_hashes(f, family)
                except OSError:
                    continue
                self.per_file[family][f] = a
                by_top.setdefault(top_dir(f, self.cfg), set()).update(a)
            out, prev, count = array.array("Q"), None, 0
            for h in heapq.merge(*[sorted(s) for s in by_top.values()]):
                if h == prev:
                    count += 1
                    continue
                if prev is not None and count < self.df_max:
                    out.append(prev)
                prev, count = h, 1
            if prev is not None and count < self.df_max:
                out.append(prev)
            pub = set()
            for f in self.public:      # text declared public (an official form, a kit): not a leak where it recurs
                try:
                    pub.update(self._file_hashes(f, family))
                except OSError:
                    continue
            if pub:
                out = array.array("Q", (h for h in out if h not in pub))
            self.union[family] = out
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
        except OSError:
            return self
        keep = {p.name for p in cached.values()}
        for old in self.cache.glob("union-*.bin"):
            if old.name not in keep:     # only stale manifests: a parallel builder of the same manifest keeps its files
                try:
                    old.unlink()
                except OSError:
                    pass
        for fam, p in cached.items():
            self._write_atomic(p, self._pack_union(self.union[fam]))
        self._prune_per_file()
        return self

    def _prune_per_file(self, max_age_days: int = 30) -> None:
        """Drop per-file cache pairs of sources that are gone or re-keyed (older INDEX_VERSION, moved file) once
        they have not been touched for a month. Runs only after a union rebuild, so it costs nothing on a hit."""
        live = {hashlib.sha1(f"{INDEX_VERSION}:{fam}:{self.k[fam]}:{f}".encode()).hexdigest()
                for fam in FAMILIES for f in self.files + self.public}
        cutoff = time.time() - max_age_days * 86400
        try:
            entries = list(self.cache.iterdir())
        except OSError:
            return
        for p in entries:
            if p.suffix not in (".bin", ".json") or p.name.startswith("union-") or p.stem in live:
                continue
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
            except OSError:
                pass

    def armed(self) -> bool:
        return any(bool(self.union[f]) for f in FAMILIES)

    def contains(self, family: str, h: int) -> bool:
        u = self.union[family]
        i = bisect.bisect_left(u, h)
        return i < len(u) and u[i] == h

    def sources_of(self, family: str, h: int, limit=2) -> list:
        if not self.per_file[family]:
            for f in self.files:
                try:
                    self.per_file[family][f] = self._file_hashes(f, family)
                except OSError:
                    continue
        hits = []
        for f, a in self.per_file[family].items():
            i = bisect.bisect_left(a, h)
            if i < len(a) and a[i] == h:
                hits.append(repo_label(f, self.cfg))
                if len(hits) >= limit:
                    break
        return hits


# ----------------------------------------------------------------------------- targets
def _git(args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def added_lines_from_diff(diff: str) -> dict:
    """{path: [(new line number, text), ...]} from a unified diff with -U0."""
    out, path, ln = {}, None, 0
    for line in diff.split("\n"):
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
            continue
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            ln = int(m.group(1)) if m else 0
            continue
        if path and line.startswith("+"):
            out.setdefault(path, []).append((ln, line[1:]))
            ln += 1
    return out


def fenced_lines(full_text: str) -> set:
    """Line numbers (1-based) inside ``` / ~~~ fences, marker lines included."""
    inside, out = False, set()
    for i, line in enumerate(full_text.split("\n"), 1):
        if re.match(r"\s*(```|~~~)", line):
            out.add(i)
            inside = not inside
            continue
        if inside:
            out.add(i)
    return out


def prose_runs(lines, index: Index, skip=frozenset()):
    """lines = [(line number, text)]. Returns [(first line, last line, content words in a row, hash)]."""
    stream, where, prev_ln = [], [], None
    for ln, text in lines:
        if ln in skip:
            if stream and stream[-1] is not BREAK:
                stream.append(BREAK); where.append(ln)
            prev_ln = None
            continue
        if prev_ln is not None and ln != prev_ln + 1 and stream and stream[-1] is not BREAK:
            stream.append(BREAK); where.append(ln)
        for t in tokens(text, family="prose"):
            stream.append(t); where.append(ln)
        prev_ln = ln
    k = index.k["prose"]
    starts = [(s, h) for s, h in shingles(stream, k, "prose") if index.contains("prose", h)]
    runs, cur = [], None
    for s, h in starts:
        if cur and s <= cur[1] + 1:
            cur[1] = s
        else:
            if cur:
                runs.append(cur)
            cur = [s, s, h]
    if cur:
        runs.append(cur)
    return [(where[a], where[b + k - 1], b - a + k, h) for a, b, h in runs]


def ja_runs(lines, index: Index, skip=frozenset()):
    """lines = [(line number, text)]. Returns [(first line, last line, characters in the run, hash)]: the Japanese
    windows of a block of consecutive lines found in a source, overlapping windows merged into one run. A line in
    `skip` or a gap in the line numbers ends the block (a sentence wrapped over consecutive lines is one block). The
    leading marker of each line (`> `, `- `, `1. `, `# `, `// `) is dropped first, or a quoted or listed sentence
    wrapped into lines shorter than JA_K would never match (measured)."""
    out = []

    def block(chars: str, starts: list) -> None:
        offsets = [o for o, _ in starts]          # starts = [(offset of the line's first character, line number)]

        def line_at(i: int) -> int:
            return starts[bisect.bisect_right(offsets, i) - 1][1]

        cur = None
        for i, h in ja_shingles(chars):
            if not index.contains("ja", h):
                continue
            if cur and i < cur[1] + JA_K:
                cur[1] = i
            else:
                if cur:
                    out.append((line_at(cur[0]), line_at(cur[1] + JA_K - 1), cur[1] - cur[0] + JA_K, cur[2]))
                cur = [i, i, h]
        if cur:
            out.append((line_at(cur[0]), line_at(cur[1] + JA_K - 1), cur[1] - cur[0] + JA_K, cur[2]))

    chars, starts, n, prev = [], [], 0, None
    for ln, text in lines:
        if ln in skip or (prev is not None and ln != prev + 1):
            block("".join(chars), starts)
            chars, starts, n, prev = [], [], 0, None
            if ln in skip:
                continue
        piece = ja_text(LEAD_MARK_RE.sub("", text))
        if piece:
            starts.append((n, ln))
            chars.append(piece)
            n += len(piece)
        prev = ln
    block("".join(chars), starts)
    return out


def bracket_spans(text: str) -> list:
    """Contents of every 「…」 / 『…』 pair on a line, nested pairs included (outer and inner are separate spans).
    A closer pairs with the nearest open bracket of its own kind; openers left unclosed inside it are dropped."""
    out, stack = [], []
    for i, ch in enumerate(text):
        if ch in ("「", "『"):
            stack.append((ch, i))
        elif ch in JP_QUOTE_CLOSE:
            for j in range(len(stack) - 1, -1, -1):
                if stack[j][0] == JP_QUOTE_CLOSE[ch]:
                    span = text[stack[j][1] + 1:i]
                    del stack[j:]
                    if QUOTE_SPAN_MIN <= len(span) <= QUOTE_SPAN_MAX:
                        out.append(span)
                    break
    return out


def quoted_spans(text: str) -> list:
    """Every quoted span on one line: QUOTE_RE (backticks, ASCII and curly double quotes) + the Japanese brackets."""
    return [next(g for g in m.groups() if g is not None) for m in QUOTE_RE.finditer(text)] + bracket_spans(text)


def quoted_hits(lines, index: Index, skip=frozenset(), min_words=QUOTE_MIN_WORDS):
    """Returns [(line, words in the span, hash of its first window)] for quoted spans found verbatim in a source."""
    out, seen = [], set()
    for ln, text in lines:
        if ln in skip:
            continue
        for span in quoted_spans(text):
            if len(span.split()) < min_words:   # paths and identifiers (a/b-c.md) are one space-separated token
                continue
            words = tokens(span, family="quote")
            if BREAK in words or len(words) < min_words or sum(is_content(w) for w in words) < QUOTE_MIN_CONTENT:
                continue
            hs = [h for _, h in shingles(words, QUOTE_K, "quote")]
            if hs and all(index.contains("quote", h) for h in hs) and (ln, hs[0]) not in seen:
                seen.add((ln, hs[0]))   # 「"…"」 = the same words in two spans of one line: report once
                out.append((ln, len(words), hs[0]))
    return out


def scan_lines(path, lines, index, full_text=None, min_words=QUOTE_MIN_WORDS):
    skip = fenced_lines(full_text) if (full_text is not None and path.endswith((".md", ".markdown"))) else frozenset()
    published = frozenset()
    if full_text is not None:
        # 公刊済みの著作の書誌 (arXiv の要旨・題名、 公開先 link だけの行) は定義上公開済み
        published = frozenset(_published_lines(path, full_text))
        skip = set(skip) | published
    found = []
    for a, b, n, h in prose_runs(lines, index, skip):
        found.append((path, a, b, f"prose run of {n} content words", "prose", h))
    for ln, n, h in quoted_hits(lines, index, skip, min_words):
        found.append((path, ln, ln, f"quoted span of {n} words", "quote", h))
    # the ja family reads fenced blocks too: 24 characters of kana/kanji are not code, and a record pasted as an example
    # in a ``` block is the leak it is for (the word families skip fences for code false positives)
    for a, b, n, h in ja_runs(lines, index, published):
        found.append((path, a, b, f"japanese run of {n} characters", "ja", h))
    return found


def is_public_repo(cwd=None) -> bool:
    rc, top = _git(["rev-parse", "--show-toplevel"], cwd=cwd)
    return rc == 0 and (Path(top.strip()) / MARKER).is_file()


def report(findings, index: Index, what: str) -> None:
    print(f"🚫 [unpublished-quote] {what} contains verbatim text of an unpublished document", file=sys.stderr)
    for path, a, b, kind, family, h in findings:
        src = ", ".join(index.sources_of(family, h)) or "?"
        span = f"{a}" if a == b else f"{a}-{b}"
        print(f"  {path}:{span}  {kind}  <- {src}", file=sys.stderr)
    print("  The matched text is not printed (which words of a line: --explain PATH:LINE). Rewrite the example in\n"
          "  general form: keep the lesson, drop the instance (claude-config CLAUDE.md#non-identifier-content-leak). If the\n"
          "  source is already published, bypass this commit once with CLAUDE_UNPUBLISHED_GUARD=0, or exclude that source in the config.",
          file=sys.stderr)


def scan_staged(cfg, cwd=None, index=None) -> int:
    if not is_public_repo(cwd):
        return 0
    rc, diff = _git(["diff", "--cached", "--no-color", "-U0", "--no-ext-diff", "--diff-filter=AMR"], cwd=cwd)
    if rc != 0 or not diff.strip():
        return 0
    index = index or Index(cfg).build()
    if not index.armed():
        return 0
    findings = []
    for path, lines in added_lines_from_diff(diff).items():
        full = (_read_blob_text(f":{path}", cwd=cwd) or "") if (path.endswith((".md", ".markdown")) or _published_applies(path)) else None
        findings += scan_lines(path, lines, index, full)
    if findings:
        report(findings, index, "the staged change")
        return 1
    return 0


def scan_message(cfg, path, cwd=None, index=None) -> int:
    if not is_public_repo(cwd):
        return 0
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    body = [l for l in text.split("\n") if not l.startswith("#")]
    index = index or Index(cfg).build()
    if not index.armed():
        return 0
    findings = scan_lines("commit message", list(enumerate(body, 1)), index)
    if findings:
        report(findings, index, "the commit message")
        return 1
    return 0


# ----------------------------------------------------------------------------- wiring check with canaries
def _canaries(index: Index):
    prose = quote = ja = None
    for f in index.files:
        try:
            text = Path(f).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        latex = f.endswith(".tex")
        if ja is None and index.union["ja"]:
            s = ja_text(text, latex)
            ja = next((s[i:i + JA_K] for i, h in ja_shingles(s) if index.contains("ja", h)), None)
        if prose is None:
            st = tokens(text, latex, "prose")
            prose = next((" ".join(st[s:s + index.k["prose"]]) for s, h in shingles(st, index.k["prose"], "prose")
                          if index.contains("prose", h)), None)
        if quote is None:
            st = tokens(text, latex, "quote")
            for s, h in shingles(st, QUOTE_MIN_WORDS, "quote"):
                win = st[s:s + QUOTE_MIN_WORDS]
                if sum(is_content(w) for w in win) >= QUOTE_MIN_CONTENT and all(
                        index.contains("quote", x) for _, x in shingles(win, QUOTE_K, "quote")):
                    quote = " ".join(win)
                    break
        if prose and quote and (ja or not index.union["ja"]):
            break
    return prose, quote, ja


def check_wiring(cfg, cfg_path, through_hooks=False) -> int:
    if cfg is None:
        print("NOT ARMED [unpublished-quote]: no sources config (personal layer unpublished-sources.txt, --config, "
              "$CLAUDE_UNPUBLISHED_SOURCES or ~/.claude/unpublished-sources.txt)")
        return 1
    index = Index(cfg).build()
    if not index.files:
        print(f"NOT APPLICABLE [unpublished-quote]: config {cfg_path} finds no source file on this machine")
        return 0
    if not index.armed():
        print(f"NOT ARMED [unpublished-quote]: config {cfg_path} lists source files but they yield no text")
        return 1
    prose, quote, ja = _canaries(index)
    results = {}
    cases = [("prose", prose and f"An example: {prose}."), ("quote", quote and f"Example: `{quote}`.")]
    if index.union["ja"]:   # no Japanese source on this machine = the ja family is simply not armed (not a failure)
        cases.append(("ja", ja and f"例: {ja}。"))
    for name, text in cases:
        if not text:
            results[name] = False
            continue
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _git(["init", "-q"], cwd=repo)
            (repo / MARKER).parent.mkdir(parents=True)
            (repo / MARKER).write_text("")
            (repo / "doc.md").write_text(text + "\n")
            _git(["add", "."], cwd=repo)
            with open(os.devnull, "w") as devnull:
                old, sys.stderr = sys.stderr, devnull
                try:
                    results[name] = scan_staged(cfg, cwd=repo, index=index) == 1
                finally:
                    sys.stderr = old
    ok = all(results.values())
    print(f"{'ARMED' if ok else 'BROKEN'} [unpublished-quote]: {len(index.files)} source file(s), "
          f"{len(index.union['prose'])} prose + {len(index.union['quote'])} quote + {len(index.union['ja'])} ja "
          f"shingles" + (f" ({len(index.public)} public file(s) subtracted)" if index.public else "") + "; canaries: "
          + ", ".join(f"{k} {'blocked' if v else 'NOT blocked'}" for k, v in results.items())
          + "".join(f"\n  ⚠️ public: not subtracted ({why}): {repo_label(f, cfg)}" for f, why in index.public_skipped)
          + ("" if index.union["ja"] else " (ja: no Japanese source text, not armed)"))
    if ok and through_hooks:
        hooks = check_through_hooks(quote)
        hooks_ok = all(hooks.values())
        print(f"{'HOOKS OK' if hooks_ok else 'HOOKS BROKEN'} [unpublished-quote]: real commits in a temp public repo: "
              + ", ".join(f"{k} {'ok' if v else 'FAILED'}" for k, v in hooks.items()))
        ok = hooks_ok
    return 0 if ok else 1


def check_through_hooks(quote: str, env=None) -> dict:
    """Commit through the installed public hooks of a temp repo: a staged quote and a quoted message must be
    rejected by Tier D, a plain commit must pass. Catches a runner that is not wired or not resolving its config."""
    env = dict(os.environ if env is None else env)
    env.pop("CLAUDE_UNPUBLISHED_GUARD", None)
    scripts = Path(__file__).resolve().parent
    results = {}
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td)

        def git(*args):
            return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env)

        git("init", "-q")
        git("config", "user.name", "canary")
        git("config", "user.email", "canary@example.org")
        (repo / MARKER).parent.mkdir(parents=True)
        (repo / MARKER).write_text("# canary repo for check-unpublished-quote.py --through-hooks\n")
        for inst in ("install-public-precommit.sh", "install-public-commit-msg.sh"):
            subprocess.run(["bash", str(scripts / inst), str(repo)], capture_output=True, text=True, env=env)
        (repo / "doc.md").write_text(f"Example: `{quote}`.\n")
        git("add", "doc.md", str(MARKER))
        r = git("commit", "-q", "-m", "add a doc")
        results["staged quote rejected"] = r.returncode != 0 and "[unpublished-quote] the staged change contains" in r.stderr + r.stdout
        git("rm", "--cached", "-q", "doc.md")
        (repo / "note.txt").write_text("harmless\n")
        git("add", "note.txt", str(MARKER))
        r = git("commit", "-q", "-m", f"Explain: `{quote}`")
        results["quoted message rejected"] = r.returncode != 0 and "[unpublished-quote] the commit message contains" in r.stderr + r.stdout
        r = git("commit", "-q", "-m", "A plain message about a harmless note")
        results["plain commit passes"] = r.returncode == 0
    return results


TREE_SUFFIXES = (".md", ".markdown", ".py", ".sh", ".txt", ".yaml", ".yml", ".json", ".toml", ".tex", ".html", ".js", ".ts")


def scan_tree(cfg, repo, index=None, out=print) -> int:
    """Audit the current tracked text files of a repo (the inventory the go-forward gate cannot give)."""
    repo = Path(repo).resolve()
    rc, listing = _git(["ls-files", "-z"], cwd=repo)
    if rc != 0:
        out(f"✗ [unpublished-quote] not a git repo: {repo}")
        return 3
    index = index or Index(cfg).build()
    if not index.armed():
        out("NOT ARMED [unpublished-quote]: no source text")
        return 0
    findings, n = [], 0
    for rel in listing.split("\0"):
        if not rel.endswith(TREE_SUFFIXES):
            continue
        try:
            text = (repo / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        n += 1
        full = text if (rel.endswith((".md", ".markdown")) or _published_applies(rel)) else None
        findings += scan_lines(rel, list(enumerate(text.split("\n"), 1)), index, full)
    for path, a, b, kind, family, h in findings:
        span = f"{a}" if a == b else f"{a}-{b}"
        out(f"{path}:{span}  {kind}  <- {', '.join(index.sources_of(family, h)) or '?'}")
    note = "" if (repo / MARKER).is_file() else " (not marked public: its own sources may match)"
    out(f"scan-tree [unpublished-quote]: {n} text file(s) in {repo.name}{note}; {len(findings)} finding(s)")
    return 1 if findings else 0


def explain(cfg, target, index=None, out=print) -> int:
    """--explain PATH:LINE = the words of that line that a source holds (the reader's own text, not the source's). The gate
    and the inventory name the line only, and in a long table row nobody can tell which words to rewrite (measured)."""
    path, _, num = target.rpartition(":")
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace").split("\n")[int(num) - 1]
    except (OSError, ValueError, IndexError):
        out(f"✗ [unpublished-quote] --explain needs PATH:LINE of a readable file, got {target!r}")
        return 2
    index = index or Index(cfg).build()
    if not index.armed():
        out("NOT ARMED [unpublished-quote]: no source text")
        return 3
    hits = []
    ja = ja_text(LEAD_MARK_RE.sub("", text))
    words = tokens(text, family="prose")
    for family, units, k, found in (
            ("ja", ja, JA_K, [i for i, h in ja_shingles(ja) if index.contains("ja", h)]),
            ("prose", words, index.k["prose"], [s for s, h in shingles(words, index.k["prose"], "prose") if index.contains("prose", h)])):
        runs = []
        for i in found:
            if runs and i <= runs[-1][1]:
                runs[-1][1] = i + k
            else:
                runs.append([i, i + k])
        hits += [(family, "".join(units[a:b]) if family == "ja" else " ".join(units[a:b])) for a, b in runs]
    hits += [("quote", span) for span in quoted_spans(text) if quoted_hits([(1, f"`{span}`")], index)]
    for family, t in hits:
        out(f"{path}:{num}  {family}: {t}")
    out(f"explain [unpublished-quote]: {len(hits)} matched run(s) on this line alone (a run across lines shows only when one line holds it)")
    return 1 if hits else 0


# ----------------------------------------------------------------------------- calibration replay
def replay(cfg, repo, max_commits, prose_k, quote_min) -> int:
    index = Index(cfg, prose_k=prose_k).build()
    rc, revs = _git(["rev-list", f"--max-count={max_commits}", "HEAD"], cwd=repo)
    counts = {f: 0 for f in FAMILIES}
    for sha in revs.split():
        rc, diff = _git(["show", "--no-color", "-U0", "--format=", "--no-ext-diff", sha], cwd=repo)
        hits = []
        for path, lines in added_lines_from_diff(diff).items():
            full = _git(["show", f"{sha}:{path}"], cwd=repo)[1] if (path.endswith((".md", ".markdown")) or _published_applies(path)) else None
            hits += scan_lines(path, lines, index, full, quote_min)
        rc, msg = _git(["show", "-s", "--format=%B", sha], cwd=repo)   # the message, as commit-msg sees it
        hits += scan_lines("(commit message)", list(enumerate([l for l in msg.split("\n") if not l.startswith("#")], 1)),
                           index, None, quote_min)
        if hits:
            _, subj = _git(["log", "-1", "--format=%h %cs %s", sha], cwd=repo)
            print(subj.strip()[:100])
            for path, a, b, kind, family, h in hits:
                counts[family] += 1
                print(f"    {path}:{a}-{b} {kind} <- {', '.join(index.sources_of(family, h))}")
    print(f"prose_k={prose_k} quote_min={quote_min} ja_k={JA_K}: prose {counts['prose']}, quote {counts['quote']}, "
          f"ja {counts['ja']} in {len(revs.split())} commit(s); index {len(index.union['prose'])} + "
          f"{len(index.union['quote'])} + {len(index.union['ja'])} shingles from {len(index.files)} file(s)")
    return 0


# ----------------------------------------------------------------------------- selftest (synthetic text only)
def selftest() -> int:
    failed = []

    def expect(name, cond):
        print(("  [PASS] " if cond else "  [FAIL] ") + name)
        if not cond:
            failed.append(name)

    def quiet(fn, *a, **kw):
        with open(os.devnull, "w") as devnull:
            old, sys.stderr = sys.stderr, devnull
            try:
                return fn(*a, **kw)
            finally:
                sys.stderr = old

    manuscript = r"""\documentclass{article}
\newcommand{\qq}{q}
\begin{document}
% A comment that must not be indexed: purple elephants dancing quietly around marble fountains tonight.
We show that the lattice regulator preserves the hidden symmetry of the toy model at every order, \cite{Doe:2020ab}
and that the induced coupling $g_{\mu\nu}$ stays finite once the auxiliary field is integrated out.
\begin{equation} a = b \label{eq:toy} \end{equation}
Our second argument uses the spectral density of the heat operator on compact manifolds with boundary.
Then those numbers come from one careful toy run.
\end{document}
"""
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "privproj").mkdir()
        (base / "privproj" / "paper.tex").write_text(manuscript)
        (base / "privproj" / "notes.tex").write_text("Gardening tomatoes during humid summers in coastal villages.\n")
        # synthetic Japanese only: a third-party record (declared with include:) and a LaTeX source with a comment
        kansou = "紫色の象が大理石の噴水のまわりで静かに踊っていた夜のことを今もよく覚えています。"
        jcomment = "青い硝子の灯台が凍った海の上でゆっくりと回り続けていた冬の夜。"
        jack = "この研究は寛大な財団の助成によって支えられていることにここで深く感謝したい。"
        (base / "privproj" / "records.yaml").write_text(f"- comment: {kansou}\n")
        (base / "privproj" / "jmemo.tex").write_text(f"\\begin{{document}}\n% {jcomment}\n本文はこれだけ。\n\\end{{document}}\n")
        (base / "pubrepo" / ".claude").mkdir(parents=True)
        (base / "pubrepo" / MARKER).write_text("")
        (base / "pubrepo" / "copy.tex").write_text("We show that the lattice regulator preserves the hidden symmetry.\n")
        # an official kit (public text) that the owner filled in: the kit's sentence is in both files
        kit = "研究計画の最終年度の前の年度に応募する場合に書く事項をここに記入すること。"
        own = "私たちの新しい提案は灰色の雲の上に浮かぶ小さな庭園の観測から始まる。"
        (base / "privproj" / "filled.tex").write_text(f"\\begin{{document}}\n{kit}\n{own}\n\\end{{document}}\n")
        (base / "kitdir").mkdir()
        (base / "kitdir" / "sample.tex").write_text(f"\\begin{{document}}\n{kit}\n\\end{{document}}\n")
        (base / "pubrepo" / "kit-public.tex").write_text(f"\\begin{{document}}\n{own}\n\\end{{document}}\n")
        for n in ("b1", "b2", "b3"):
            (base / n).mkdir()
            (base / n / "ack.tex").write_text(f"This work was supported by the generous funding agency grant number.\n{jack}\n")
        # not sources: a file holding the record's sentence, and a symlink to a file inside the public repo
        (base / "outside").mkdir()
        (base / "outside" / "stray.tex").write_text(f"\\begin{{document}}\n{kansou}\n\\end{{document}}\n")
        (base / "outside" / "kit-link.tex").symlink_to(base / "pubrepo" / "kit-public.tex")
        conf = base / "sources.txt"
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
        conf.write_text(f"discover: {base} .tex\ninclude: {base}/privproj/*.yaml\nexclude: */notes.tex\n"
                        f"public: {base}/kitdir/sample.tex sha256:{sha(base / 'kitdir' / 'sample.tex')}\n"
                        f"public: {base}/pubrepo/kit-public.tex sha256:{sha(base / 'pubrepo' / 'kit-public.tex')}\n"
                        f"public: {base}/kitdir/*.tex\n"
                        f"exclude: */outside/*\n"
                        f"public: {base}/outside/stray.tex sha256:{sha(base / 'outside' / 'stray.tex')}\n"
                        f"public: {base}/outside/kit-link.tex sha256:{sha(base / 'outside' / 'kit-link.tex')}\n")
        cache = base / "cache"
        cfg = read_config(conf)

        t = tokens(r"Once $x$ is removed by its defining relation \cite{key-with-words}.")
        expect("prose tokens: math, cite keys, short and function words removed",
               t == ["once", "removed", "defining", "relation"])
        expect("quote tokens keep every word", tokens("Then those numbers come", family="quote") == ["then", "those", "numbers", "come"])
        expect("a Japanese run breaks the stream", tokens("alpha 日本語の文 beta") == ["alpha", BREAK, "beta"])
        files = source_files(cfg)
        expect("discover skips public repos and honours exclude",
               any(f.endswith("paper.tex") for f in files) and not any("pubrepo" in f or f.endswith("notes.tex") for f in files))
        idx = Index(cfg, cache_dir=cache).build()
        ack = tokens("This work was supported by the generous funding agency grant number")
        expect("boilerplate in 3 top-level dirs is dropped (repo DF filter)", not idx.contains("prose", shingle_hash(ack[:PROSE_K])))
        idx4 = Index(cfg, cache_dir=base / "cache4", df_max=4).build()
        expect("... foil: with the filter relaxed the same shingle is indexed", idx4.contains("prose", shingle_hash(ack[:PROSE_K])))
        purple = tokens("purple elephants dancing quietly around marble fountains tonight")
        expect("comments and the preamble are not indexed", not idx.contains("prose", shingle_hash(purple[:PROSE_K])))
        stamp = {f: os.stat(cache / (hashlib.sha1(f"{INDEX_VERSION}:prose:{PROSE_K}:{f}".encode()).hexdigest() + ".bin")).st_mtime_ns
                 for f in idx.files}
        idx2 = Index(cfg, cache_dir=cache).build()
        stamp2 = {f: os.stat(cache / (hashlib.sha1(f"{INDEX_VERSION}:prose:{PROSE_K}:{f}".encode()).hexdigest() + ".bin")).st_mtime_ns
                  for f in idx2.files}
        expect("unchanged sources are read from the cache", stamp == stamp2 and list(idx.union["prose"]) == list(idx2.union["prose"]))
        expect("... the merged index is reused and per-file data loads only for attribution",
               not idx2.per_file["prose"] and bool(idx2.sources_of("prose", idx2.union["prose"][0])))
        # torn or mismatched cache files must read as a miss, never as a shorter index (a shorter index fails open)
        paper = next(f for f in idx.files if f.endswith("paper.tex"))
        pkey = hashlib.sha1(f"{INDEX_VERSION}:prose:{PROSE_K}:{paper}".encode()).hexdigest()
        pbin, pmeta = cache / f"{pkey}.bin", cache / f"{pkey}.json"
        full = list(idx2._file_hashes(paper, "prose"))
        whole = pbin.read_bytes()
        pbin.write_bytes(whole[:(len(whole) // 16) * 8])            # a prefix that is still a valid array length
        torn = list(Index(cfg, cache_dir=cache)._file_hashes(paper, "prose"))
        expect("a torn per-file cache (valid array length, wrong digest) is recomputed and repaired, not trusted",
               len(full) > 2 and torn == full and pbin.read_bytes() == whole)
        pmeta.write_text(json.dumps({"stamp": json.loads(pmeta.read_text())["stamp"]}))   # a meta without length/digest
        expect("a meta that does not vouch for its bin is a miss",
               list(Index(cfg, cache_dir=cache)._file_hashes(paper, "prose")) == full and "sha1" in json.loads(pmeta.read_text()))
        up = next(cache.glob("union-prose-*.bin"))
        ubytes = up.read_bytes()
        up.write_bytes(ubytes[:-8])
        idx_t = Index(cfg, cache_dir=cache).build()
        expect("a torn union file is rebuilt (same shingles) and rewritten valid",
               list(idx_t.union["prose"]) == list(idx.union["prose"]) and up.read_bytes() == ubytes)
        expect("no temp file is left behind", not list(cache.glob("*.tmp")))
        # several gates building one cold cache at the same time (parallel commits, a parallel check runner)
        import shutil
        shutil.rmtree(cache)
        code = (f"import importlib.util; s = importlib.util.spec_from_file_location('m', {str(Path(__file__).resolve())!r}); "
                f"m = importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                f"i = m.Index(m.read_config({str(conf)!r}), cache_dir={str(cache)!r}).build(); "
                f"print(len(i.union['prose']), len(i.union['quote']))")
        procs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for _ in range(4)]
        outs = [p.communicate()[0].strip() for p in procs]
        again = Index(cfg, cache_dir=cache).build()
        want = f"{len(again.union['prose'])} {len(again.union['quote'])}"
        expect("4 builders racing on one cold cache all get the full index and leave only valid files",
               all(p.returncode == 0 for p in procs) and all(o == want for o in outs)
               and list(again.union["prose"]) == list(idx.union["prose"]) and not list(cache.glob("*.tmp")))
        (base / "privproj" / "extra.tex").write_text("Brand new sentences about crystalline violins humming beneath frozen lighthouses tonight.\n")
        idx3 = Index(cfg, cache_dir=cache).build()
        new = tokens("crystalline violins humming beneath frozen lighthouses tonight")
        expect("... and a new source file invalidates it", idx3.contains("prose", shingle_hash(new[:PROSE_K])))
        (base / "privproj" / "extra.tex").unlink()
        idx = Index(cfg, cache_dir=cache).build()

        pub = base / "pubrepo"
        _git(["init", "-q"], cwd=pub)
        doc = pub / "conventions.md"
        doc.write_text("# Rules\n\nExample: `then those numbers come from one careful toy run` (short quote).\n"
                       "A paraphrase: the coupling remains finite after removing the auxiliary field.\n"
                       "```\nthe induced coupling stays finite once the auxiliary field is integrated out\n```\n")
        _git(["add", "conventions.md"], cwd=pub)
        expect("a short verbatim quotation in a public repo blocks (exit 1)", quiet(scan_staged, cfg, cwd=pub, index=idx) == 1)
        (pub / "scan.pdf").write_bytes(b"%PDF-1.4\n%\xc5\xd0\xe2\xe3\nstream \xff\xfe\n")
        _git(["add", "scan.pdf"], cwd=pub)
        expect("... still blocks when a non-UTF-8 binary is staged in the same commit",
               quiet(scan_staged, cfg, cwd=pub, index=idx) == 1)
        _git(["rm", "-q", "--cached", "scan.pdf"], cwd=pub)
        (pub / "scan.pdf").unlink()
        lines = list(enumerate(doc.read_text().split("\n"), 1))
        found = scan_lines("conventions.md", lines, idx, doc.read_text())
        expect("... reported as a quoted span on line 3, and nothing else", [(f[1], f[4]) for f in found] == [(3, "quote")])
        expect("... foil: the same words without quote marks are too short for the prose detector",
               prose_runs([(3, "then those numbers come from one careful toy run")], idx) == [])
        expect("a paraphrase passes", scan_lines("x.md", [(4, lines[3][1])], idx) == [])
        expect("a copied sentence inside a fenced block is skipped in markdown", scan_lines("conventions.md", lines[4:7], idx, doc.read_text()) == [])
        expect("... foil: the same sentence outside a fence is a prose run",
               [f[4] for f in scan_lines("conventions.md", [(40, lines[5][1])], idx, "")] == ["prose"])
        split = [(10, "Our second argument uses the spectral"), (11, "density of the heat operator on compact manifolds")]
        expect("a sentence wrapped over consecutive added lines is caught", bool(prose_runs(split, idx)))
        expect("... but not across non-consecutive lines", prose_runs([(10, split[0][1]), (20, split[1][1])], idx) == [])
        expect("a quoted generic phrase with few content words passes", quoted_hits([(1, "`and that the of the`")], idx) == [])
        expect("a quoted path or identifier is not a sentence", quoted_hits([(1, "`outputs-of-a/single-toy-loop.md`")], idx) == [])
        expect("an English quotation inside 「」 blocks like the same words in backticks",
               [h[0] for h in quoted_hits([(7, "例: 「then those numbers come from one careful toy run」 と書く。")], idx)] == [7])
        expect("... and inside 『』 nested in a Japanese 「」 (the inner pair is its own span)",
               len(quoted_hits([(1, "「彼は 『then those numbers come from one careful toy run』 と書いた」")], idx)) == 1)
        expect("... foil: the same words without quote marks are too short for both detectors",
               scan_lines("x.md", [(1, "例: then those numbers come from one careful toy run と書く。")], idx, "") == [])
        expect("... foil: an unrelated English sentence inside 「」 passes",
               quoted_hits([(1, "「purple elephants dancing quietly around marble fountains」")], idx) == [])
        expect("「\"…\"」 (the same words in two spans of one line) is reported once",
               len(quoted_hits([(1, "「\"then those numbers come from one careful toy run\"」")], idx)) == 1)
        expect("bracket_spans: nested pairs of either kind and of the same kind are each a span",
               bracket_spans("「a 『inner text here』 b」 「x「y z w v u」」") ==
               ["inner text here", "a 『inner text here』 b", "y z w v u", "x「y z w v u」"])
        expect("bracket_spans: an opener left unclosed inside a pair is dropped, a stray closer is ignored",
               bracket_spans("」「abc 『def ghi jkl」") == ["abc 『def ghi jkl"])
        jl = lambda *ls: list(enumerate(ls, 1))  # noqa: E731
        expect("ja: a Japanese sentence of a declared record is a japanese run in a public file",
               [f[4] for f in scan_lines("x.md", jl(f"受講生の声: {kansou}"), idx, "")] == ["ja"])
        expect("ja: ... also inside 「」", [f[4] for f in scan_lines("x.md", jl(f"感想 「{kansou}」 より"), idx, "")] == ["ja"])
        half = len(kansou) // 2
        expect("ja: ... and wrapped over two consecutive lines (one run, lines 1-2)",
               half < JA_K and [(f[1], f[2]) for f in scan_lines("x.md", jl(kansou[:half], kansou[half:]), idx, "")] == [(1, 2)])
        expect("ja: ... but not across non-consecutive lines", ja_runs([(1, kansou[:half]), (5, kansou[half:])], idx) == [])
        expect("ja: a fragment one character shorter than JA_K passes", ja_runs([(1, kansou[:JA_K - 1])], idx) == [])
        expect("ja: ... foil: a fragment of exactly JA_K is caught", len(ja_runs([(1, kansou[:JA_K])], idx)) == 1)
        expect("ja: spaces inside the copy do not matter", bool(ja_runs([(1, " ".join(kansou))], idx)))
        expect("ja: a window with fewer than JA_MIN kana/kanji is not a Japanese window",
               list(ja_shingles("abcdefghijklmnopqrstu" + "日本語")) == [])
        expect("ja: ... foil: JA_MIN of them make one", len(list(ja_shingles("abcdefghijklmnopqrst" + "日本語の"))) == 1)
        expect("ja: a Japanese LaTeX comment of a source is not indexed", ja_runs([(1, jcomment)], idx) == [])
        expect("ja: Japanese boilerplate in 3 top-level dirs is dropped", ja_runs([(1, jack)], idx) == [])
        expect("ja: ... foil: with the filter relaxed it is indexed", bool(ja_runs([(1, jack)], idx4)))
        expect("public: the text of a declared public file (an official kit) is subtracted from the index",
               ja_runs([(1, kit)], idx) == [])
        expect("... foil: the owner's own sentence in the same filled form is still indexed", bool(ja_runs([(1, own)], idx)))
        expect("public: a declaration pointing into a public repo is ignored (the own sentence there stays indexed above)",
               any(f.endswith("sample.tex") for f in idx.public) and not any("pubrepo" in f for f in idx.public)
               and any("pubrepo" in f and "public repo" in why for f, why in idx.public_skipped))
        expect("public: a line without a pinned sha256 (a glob) subtracts nothing",
               any(why.startswith("not `") for _, why in idx.public_skipped) and len(idx.public) == 1)
        expect("public: a declared file that is not a source is ignored (the record's sentence stays indexed)",
               any(f.endswith("stray.tex") and why == "not a source file" for f, why in idx.public_skipped)
               and bool(ja_runs([(1, kansou)], idx)))
        expect("public: a symlink to a file inside a public repo is ignored (its real path is checked)",
               sum(f.endswith("kit-public.tex") and "public repo" in why for f, why in idx.public_skipped) == 2)
        kit_file = base / "kitdir" / "sample.tex"
        kit_text = kit_file.read_text()
        kit_file.write_text(kit_text.replace("\\end{document}", f"{own}\n\\end{{document}}"))
        idx_changed = Index(cfg, cache_dir=cache).build()      # the same cache: the union must be rebuilt
        expect("public: a declared file that changed since it was declared is not subtracted (the kit sentence is back)",
               not idx_changed.public and bool(ja_runs([(1, kit)], idx_changed))
               and any("changed" in why for _, why in idx_changed.public_skipped))
        kit_file.write_text(kit_text)
        fenced = f"```yaml\n- comment: {kansou}\n```"
        expect("ja: ... also inside a fenced block of a markdown file (the word families skip fences, this one does not)",
               [f[4] for f in scan_lines("x.md", jl(*fenced.split("\n")), idx, fenced)] == ["ja"])
        expect("ja: ... and wrapped into short quoted or listed lines (the leading markers are dropped)",
               [(f[1], f[2]) for f in scan_lines("x.md", jl("> " + kansou[:half], "> " + kansou[half:]), idx, "")] == [(1, 2)]
               and [(f[1], f[2]) for f in scan_lines("x.md", jl("- " + kansou[:half], "  " + kansou[half:]), idx, "")] == [(1, 2)])
        expect("ja: 々 counts as a kanji", _is_ja("々") and not _is_ja("、"))
        shown = []
        row = Path(td) / "row.md"
        row.write_text("| 前の列 | " + kansou + " | 後の列 |\n" + "雨の日の図書館の窓から見える時計塔。\n", encoding="utf-8")
        expect("--explain prints the matched words of the named line, and only them",
               explain(None, f"{row}:1", idx, shown.append) == 1 and kansou[:JA_K] in shown[0] and "前の列" not in shown[0])
        expect("... a line without a match = 0, a line out of range = 2",
               explain(None, f"{row}:2", idx, shown.append) == 0 and explain(None, f"{row}:9", idx, shown.append) == 2)
        expect("ja: an unrelated Japanese sentence passes", ja_runs([(1, "雨の日には図書館の窓から見える古い時計塔の針がいつも少しだけ遅れて見える。")], idx) == [])
        code_tex = (r"\begin{document}Setup: {\small\ttfamily toolctl mkenv .sandbox; .sandbox/run/fetch add --quiet frobnicate}"
                    r" \texttt{make check all targets quickly} \verb|run every single selftest now| finish."
                    r" \begin{quote}\small\ttfamily wobble --ledger grommets\end{quote} closing."
                    "\n\\begin{verbatim}\nsome literal block words here\n\\end{verbatim}\n\\end{document}")
        expect("code in a LaTeX source (a brace group with \\ttfamily, \\texttt, \\verb, verbatim) is not indexed",
               not {"frobnicate", "targets", "selftest", "literal", "grommets"} & set(tokens(code_tex, latex=True))
               and {"setup", "finish", "closing"} <= set(tokens(code_tex, latex=True)))
        expect("... foil: the same text read as a target (not LaTeX) keeps those words",
               {"frobnicate", "targets", "selftest", "literal", "grommets"} <= set(tokens(code_tex)))
        narrow_tex = (r"\begin{document}\begin{quote}A plain quotation \ttfamily velvet lanterns remain indexed\end{quote}"
                      r" \texttt{make}{trailing prose words} \mintinline{python}{import frobnicate}\end{document}")
        nt = set(tokens(narrow_tex, latex=True))
        expect("... but a \\ttfamily that neither opens an environment nor sits in a brace group, and a group after"
               " \\texttt's one argument, stay indexed",
               {"velvet", "lanterns", "trailing", "prose"} <= nt and "frobnicate" not in nt)
        lua_tex = ("\\begin{document}Opening words.\n\\begin{luacode*}\nlocal function walrus(head) -- polish every "
                   "copper kettle\n  return head\nend\n\\end{luacode*}\n\\begin{luacode}\nzeppelin = true\n\\end{luacode}\n"
                   "\\directlua{gizmo.register({kind = 'sprocket'})} Middle words. \\directlua{a={b={c={'quokka'}}}}"
                   " Closing words.\n\\end{document}")
        lt = set(tokens(lua_tex, latex=True))
        expect("Lua in a LaTeX source (luacode, luacode*, \\directlua with a table inside) is not indexed",
               not {"walrus", "kettle", "zeppelin", "gizmo", "sprocket"} & lt and {"opening", "middle", "closing"} <= lt)
        expect("... foil: \\directlua nested deeper than one inner level stays text (fails towards indexing)",
               "quokka" in lt)
        expect("... foil: the same text read as a target (not LaTeX) keeps those words",
               {"walrus", "kettle", "zeppelin", "gizmo", "sprocket"} <= set(tokens(lua_tex)))
        data_tex = "\\newcommand{\\quoteA}{Lavender tractors whisper sideways across midnight orchards}\n\\def\\quoteB{x}\n"
        expect("a file without \\begin{document} (a data file read from a preamble) keeps its \\newcommand bodies indexed",
               {"lavender", "tractors", "whisper", "orchards"} <= set(tokens(data_tex, latex=True)))
        ack_tex = "\\begin{document}Body text here.\n\\subsection*{Acknowledgement}We thank the generous funding agency.\n\\section{Next}Tail words.\n\\end{document}"
        expect("acknowledgments are not indexed, and indexing resumes at the next section",
               "funding" not in tokens(ack_tex, latex=True) and {"body", "tail"} <= set(tokens(ack_tex, latex=True)))
        _git(["reset", "-q"], cwd=pub)
        priv = base / "privproj"
        _git(["init", "-q"], cwd=priv)
        _git(["add", "paper.tex"], cwd=priv)
        expect("a private repo is never checked", scan_staged(cfg, cwd=priv, index=idx) == 0)
        msg = base / "MSG"
        msg.write_text("Explain: the lattice regulator preserves the hidden symmetry of the toy model at every order\n# comment\n")
        expect("a commit message with a verbatim sentence blocks", quiet(scan_message, cfg, msg, cwd=pub, index=idx) == 1)
        jmsg = base / "MSGJA"
        jmsg.write_text(f"感想を引く: {kansou}\n")
        expect("ja: a commit message with the Japanese sentence blocks", quiet(scan_message, cfg, jmsg, cwd=pub, index=idx) == 1)
        empty = Index({"discover": [], "include": [], "exclude": []}, cache_dir=base / "c0").build()
        expect("no source = not armed = exit 0", scan_staged(None, cwd=pub, index=empty) == 0)
        bare = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_UNPUBLISHED_SOURCES", "CLAUDE_UNPUBLISHED_GUARD")}
        r = subprocess.run([sys.executable, str(Path(__file__).resolve())], cwd=pub, env={**bare, "HOME": str(td)},
                           capture_output=True, encoding="utf-8")
        expect("by hand without a sources file: exit 0, and says that nothing was compared",
               r.returncode == 0 and "nothing was compared" in r.stderr and r.stdout == "")
        with open(os.devnull, "w") as devnull:
            old_out, sys.stdout = sys.stdout, devnull
            try:
                wrc = check_wiring(cfg, conf)
            finally:
                sys.stdout = old_out
        expect("--check-wiring arms and the canaries (prose, quote, ja) block through the real index", wrc == 0)

        tree = base / "treerepo"
        (tree / ".claude").mkdir(parents=True)
        (tree / MARKER).write_text("")
        (tree / "notes.md").write_text("Old rule text with `then those numbers come from one careful toy run` in it.\n"
                                       "A paraphrase about numbers from a careful run.\n")
        _git(["init", "-q"], cwd=tree)
        _git(["add", "."], cwd=tree)
        lines = []
        trc = scan_tree(cfg, tree, index=idx, out=lines.append)
        expect("--scan-tree finds the old quotation in a tracked file (exit 1), not the paraphrase",
               trc == 1 and any(l.startswith("notes.md:1 ") for l in lines) and not any(l.startswith("notes.md:2") for l in lines))

        layer = base / "mock-layer"
        layer.mkdir()
        (layer / ".claude-personal-layer").write_text("")
        (layer / "CLAUDE.md").write_text("# mock\n")
        (layer / "unpublished-sources.txt").write_text(f"discover: {base} .tex\nexclude: */notes.tex\n")
        hook_env = dict(os.environ, CLAUDE_PERSONAL_LAYER=str(layer), XDG_CACHE_HOME=str(base / "hook-cache"))
        got = check_through_hooks("then those numbers come from one careful toy run", env=hook_env)
        expect("--through-hooks: real hooks reject a staged quote and a quoted message, and pass a plain commit",
               all(got.values()) and len(got) == 3)
    print("selftest:", "ALL PASS" if not failed else f"FAILED ({len(failed)})")
    return 0 if not failed else 1


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config")
    ap.add_argument("--message-file")
    ap.add_argument("--check-wiring", action="store_true")
    ap.add_argument("--through-hooks", action="store_true")
    ap.add_argument("--scan-tree")
    ap.add_argument("--explain", metavar="PATH:LINE", help="print which words of this line a source holds")
    ap.add_argument("--replay")
    ap.add_argument("--max-commits", type=int, default=300)
    ap.add_argument("--prose-k", type=int, default=PROSE_K)
    ap.add_argument("--quote-min", type=int, default=QUOTE_MIN_WORDS)
    a = ap.parse_args()
    if os.environ.get("CLAUDE_UNPUBLISHED_GUARD") == "0" and not (a.check_wiring or a.replay):
        print("⚠️ [unpublished-quote] bypassed (CLAUDE_UNPUBLISHED_GUARD=0)", file=sys.stderr)
        return 0
    cfg, cfg_path = resolve_config(a.config)
    if a.check_wiring:
        return check_wiring(cfg, cfg_path, a.through_hooks)
    if cfg is None:
        print(NOT_ARMED, file=sys.stderr)
        return 0
    if a.scan_tree:
        return scan_tree(cfg, a.scan_tree)
    if a.explain:
        return explain(cfg, a.explain)
    if a.replay:
        return replay(cfg, a.replay, a.max_commits, a.prose_k, a.quote_min)
    if a.message_file:
        return scan_message(cfg, a.message_file)
    return scan_staged(cfg)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never let an engine bug stop every public commit
        print(f"⚠️ [unpublished-quote] internal error, not blocking: {exc!r}", file=sys.stderr)
        sys.exit(3)
