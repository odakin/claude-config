#!/usr/bin/env python3
"""TeX から組んだ PDF (原稿・ノート) と md のノートを組んだ PDF の最新版を、 同期フォルダ (Dropbox 等) の 1 か所へ写す — 携帯で常に読めるようにする。

何が写るか・repo を足す手順 (設定 1 項目)・正本と写しの関係・写らないものの正本 = conventions/latex.md#built-pdf-phone-sync
(この冒頭は道具の動きだけを書く)。

対象は自動で見つける (一覧を人が育てない): BASE 直下の各 git repo で、 追跡中または
未追跡 (ignore されていない) の PDF のうち、 同じ場所に同じ名前の .tex があるもの。
git-crypt で暗号化している PDF は写さない (復号した写しを repo の外に置かないため)。
置き場所の dir 名が保管庫を表すもの (archive / old / submissions など = SKIP_DIRS) も写さない。
recent_days を指定すると、 その日数の内に PDF か .tex が commit されたもの・作業中のもの
(未 commit の変更)・すでに写し先に在るものだけにする (携帯の一覧を今の仕事に絞る)。

repo の中に clone してある別の repo (親が ignore している Overleaf の clone 等、 3 階層まで) も見る。

写し先: DEST/<repo>/<名前>.pdf。 main.pdf のような一般的な名前は、 意味のある一番近い dir 名
(src / v3 のような dir は飛ばす。 無ければ repo 名) に付け替える。 同じ名前がぶつかったら path を `--` でつないだ名前にする。

写す条件: 写し先に無い、 または「中身が違う ∧ 元のほうが新しい (mtime)」。 後ろの条件は、
複数のマシンが同じ DEST に書くときに、 pull の遅れたマシンが古い PDF で上書きしないため。
消すことはしない (別のマシンにまだ無い PDF を消さないため)。 整理は `--prune-report` の一覧を見て人が決める。

使い方:
  sync-built-pdfs.py --config CONFIG.json   # {"base": "~/work", "dest": "~/Dropbox/...", "exclude": ["*/x/*"], "recent_days": 30}
  sync-built-pdfs.py --base DIR --dest DIR [--exclude GLOB ...] [--recent-days N] [--dry-run] [--quiet]
  sync-built-pdfs.py --config CONFIG.json --prune-report   # DEST に在るが元が見つからない PDF の一覧
  sync-built-pdfs.py --selftest
exclude の GLOB は `<repo>/<repo 内の path>` に対して当てる (fnmatch)。
止める: 環境変数 CLAUDE_PDF_SYNC=0。

組み直し (設定の "build"): build した PDF を git から外すと (conventions/repo-history-growth.md#generated-binaries)、
共同編集者が source だけ push したとき手元の PDF が古いまま / 無いままになる。 写す前に、 規則に従って
「repo が ignore と宣言している ∧ 同名の .tex より古い (か無い) ∧ .tex が recent_days の内に変わった」 PDF だけを組み直す。
  {"repo": "r", "dir": "report", "cmd": "./build.sh {stem}"}      # dir 直下の \\documentclass を持つ .tex ごとに 1 回
  {"repo": "r", "docs": ["a.tex", "b/main.tex"], "cmd": "..."}   # 複数の文書を 1 回のコマンドで組む
⚠️ ignore されていない PDF は組み直さない — 追跡中なら変更として、 未追跡のままなら `git add -A` で、 誰かの commit に
紛れ込み履歴を太らせる = repo が PDF を .gitignore に入れるまで、 その repo には何もしない。 失敗は source が変わるまで再試行しない。 記録 =
~/.claude/state/sync-built-pdfs-build.{json,log}。 組み直しだけ止める: CLAUDE_PDF_BUILD=0。

md のノート (設定の "md"、 repo ごとに 1 項目): repo の中の md を、 repo の外のキャッシュ (~/.claude/state/sync-built-pdfs-md/)
で pandoc → lualatex で PDF に組み、 上と同じ規則で写し、 写し先の repo の dir に目録 (既定 `目録.pdf`) を作る。
  {"repo": "r", "globs": ["notes/*.md", "drafts/*.md"], "kinds": [["main.pdf", "原稿"], ["notes/*", "ノート"]],
   "exclude": ["notes/x.md"], "catalog": "目録.pdf", "documentclass": "ltjsarticle", "pandoc_args": []}
  (repo 以外は省ける。 kinds は repo からの path に当てる glob と種類の名前の組で、 上から順に最初に合ったもの)
- 組まない: README / CLAUDE / AGENTS / SESSION / DESIGN など案内の file、 名前に spec を語として持つ依頼書
  (x-spec.md・CONVERSION-SPEC.md。 spectra のような語の一部は依頼書と見ない)、 保管庫の dir、
  git-crypt、 ignore された file、 TeX の写しがあるノート (同じ場所の <stem>.tex か、 <stem>/ の直下の入口の .tex)。
- 組み直すのは md の中身 (と組み方) が変わったものだけ。 失敗も同じ中身では試し直さない。 記録 =
  ~/.claude/state/sync-built-pdfs-md.{json,log}。 初回は数分かかるので別の lock (1 時間で古いとみなす) で 1 本だけ。
- 字体に無い字が 1 字でも残る・TeX が止まるノートは写さず、 記録と目録の「PDF にしていないノート」 に出す。
  式の中の未定義の命令は名前を字で出して組み直す (記録の「字で出した命令」)。
- キャッシュの PDF の時刻 = md を最後に直した時刻 (変更の無い追跡中の file は最後の commit) = pull の遅れたマシンが
  古い版で写しを上書きしない。 目録の時刻は組んだ時刻 (中身が変わったときだけ組む)。
- 写し先の `古い版/` (元の無い PDF を人が移す所) は --prune-report が見ない。
止める: md の段だけ CLAUDE_PDF_MD=0。 pandoc か lualatex が無いマシンでは md の段は何もしない。
"""
import argparse
import filecmp
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SKIP_DIRS = {"archive", "archives", "old", "attic", "backup", "backups", "submissions", "submitted", "vendor", "doc"}
GENERIC_DIRS = {"src", "tex", "latex", "manuscript", "paper", "draft", "text", "overleaf", "external"}
GENERIC = {"main", "paper", "draft", "manuscript", "note", "notes", "slides", "report", "ms"}


def git(repo: Path, *args: str, stdin: bytes = b"") -> bytes:
    r = subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True)
    return r.stdout if r.returncode == 0 else b""


def built_pdfs(repo: Path):
    """repo の中の「同名の .tex がある PDF」 で、 git-crypt でないもの (repo からの相対 path)。

    追跡中・未追跡に加えて **ignore されている PDF も見る** — build した PDF を git から外す
    (conventions/repo-history-growth.md#generated-binaries) と ignore 側に移るので、 見ないと写らなくなる。"""
    out = git(repo, "ls-files", "-z", "-co", "--exclude-standard", "--", "*.pdf")
    out += b"\0" + git(repo, "ls-files", "-z", "-oi", "--exclude-standard", "--", "*.pdf")
    paths = list(dict.fromkeys(p for p in out.decode("utf-8", "replace").split("\0") if p))
    paths = [p for p in paths if (repo / p).with_suffix(".tex").is_file() and (repo / p).stat().st_size > 0]
    paths = [p for p in paths if not any(d.lower() in SKIP_DIRS or d.lower().endswith(("_old", "-old", "revisions"))
                                         for d in Path(p).parts[:-1])]
    if not paths:
        return []
    attr = git(repo, "check-attr", "-z", "--stdin", "filter", stdin="\0".join(paths).encode() + b"\0")
    f = attr.decode("utf-8", "replace").split("\0")
    crypt = {f[i] for i in range(0, len(f) - 2, 3) if f[i + 2] == "git-crypt"}
    return [p for p in paths if p not in crypt]


def target_names(repo_name: str, paths):
    """repo 内の path → 写し先の file 名。 一般的な名前は dir 名に、 ぶつかったら path 全体に。"""
    def short(p: str) -> str:
        q = Path(p)
        if q.stem.lower() not in GENERIC:
            return q.name
        # 一般的な名前 (main.pdf 等) は、 意味のある一番近い dir 名に。 src / v3 のような dir は飛ばす
        for d in reversed(q.parts[:-1]):
            if d.lower() not in GENERIC_DIRS and not re.fullmatch(r"v\d+", d.lower()):
                return d + ".pdf"
        return repo_name + ".pdf"
    names = {p: short(p) for p in paths}
    seen = {}
    for p, n in names.items():
        seen.setdefault(n, []).append(p)
    for n, ps in seen.items():
        if len(ps) > 1:
            for p in ps:
                names[p] = "--".join(Path(p).with_suffix("").parts) + ".pdf"
    return names


def recently_touched(repo: Path, days: int):
    """days 日の内に commit された path と、 未 commit の変更がある path。"""
    log = git(repo, "log", f"--since={days} days ago", "--name-only", "--format=", "-z", "--", "*.pdf", "*.tex")
    st = git(repo, "status", "--porcelain", "-z", "--", "*.pdf", "*.tex")
    touched = {p for p in log.decode("utf-8", "replace").split("\0") if p}
    touched |= {e[3:] for e in st.decode("utf-8", "replace").split("\0") if len(e) > 3}
    return touched


def plan(base: Path, dest: Path, exclude, recent_days: int = 0, unfiltered=None):
    """写す job [(元, 写し先), ...]。 unfiltered に list を渡すと、 recent_days で絞る前の job もそこに足す
    (md の写し先の名前を、 最近かどうかで変わらない TeX の名前の集合とぶつからないように決めるため)。"""
    jobs = []
    # BASE 直下の repo に加えて、 その中に clone してある別の repo (親が ignore している Overleaf の clone 等) も見る
    repos = {p.parent for pat in ("*/.git", "*/*/.git", "*/*/*/.git") for p in base.glob(pat)}
    for repo in sorted(repos):
        top = repo.relative_to(base).parts[0]
        inner = "/".join(repo.relative_to(base).parts[1:])
        paths = [p for p in built_pdfs(repo)
                 if not any(fnmatch.fnmatch(f"{top}/{inner + '/' if inner else ''}{p}", g) for g in exclude)]
        touched = recently_touched(repo, recent_days) if recent_days and paths else None
        prefix = (inner.replace("/", "--") + "--") if inner else ""
        for p, n in target_names(top, paths).items():
            # 入れ子の repo の PDF は、 親の repo の PDF と名前がぶつかったら置き場所を前に付ける
            d = dest / top / n
            if inner and any(j[1] == d for j in jobs):
                d = dest / top / (prefix + n)
            if unfiltered is not None:
                unfiltered.append((repo / p, d))
            if touched is None or p in touched or str(Path(p).with_suffix(".tex")) in touched or d.exists():
                jobs.append((repo / p, d))
    return jobs


def needs_copy(src: Path, dst: Path) -> bool:
    if not dst.exists():
        return True
    if src.stat().st_mtime <= dst.stat().st_mtime + 1:
        return False
    return not filecmp.cmp(src, dst, shallow=False)


def copy_atomic(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name("." + dst.name + ".tmp")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def take_lock(lock: Path, stale: float = 300) -> bool:
    """同時に 1 本だけ走らせる。 取れなければ False (別の run の lock は消さない = 消すと 2 本が並走する)。"""
    try:
        if time.time() - lock.stat().st_mtime < stale:
            return False
        lock.unlink()  # stale 秒より古い = 落ちた run の残り
    except FileNotFoundError:
        pass
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False  # 同時に起動した別の run が先に取った
    with os.fdopen(fd, "w") as fh:
        fh.write(str(os.getpid()))
    return True


# ---------------------------------------------------------------- 組み直し (build)
# git から外した PDF は、 相手が source だけ push すると手元で古いままになる。 設定の build 規則に従って
# 「追跡されていない ∧ .tex より古い (か無い) ∧ .tex が最近変わった」 PDF だけを組み直してから写す。
# ⚠️ 追跡中の PDF は組み直さない = 組み直すと変更として誰かの commit に紛れ込み、 履歴を太らせる
# (= repo が PDF を git から外すまでは、 その repo に何もしない)。
BUILD_LOCK_STALE = 3600
# Homebrew の 2 つの prefix は、 この Mac の arch に合う側を先に (Intel から移行した Apple Silicon 機の
# /usr/local には Intel 版が残りうる = conventions/macos-cpu-arch.md#homebrew-prefix-by-arch)。
_ARM64 = subprocess.run(["sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True).stdout.strip() == "1" \
    if sys.platform == "darwin" else False
TEX_BINS = ("/Library/TeX/texbin",) + (("/opt/homebrew/bin", "/usr/local/bin") if _ARM64
                                       else ("/usr/local/bin", "/opt/homebrew/bin"))


def is_ignored(repo: Path, rel: str) -> bool:
    """repo の .gitignore 等が ignore と宣言している path か (追跡中の file は ignore と見なさない = git と同じ)。"""
    return subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", "--", rel], capture_output=True).returncode == 0


def is_root_doc(tex: Path) -> bool:
    try:
        with tex.open(encoding="utf-8", errors="replace") as fh:
            return any("\\documentclass" in line for _, line in zip(range(200), fh))
    except OSError:
        return False


def build_targets(base: Path, rules, recent_days: int):
    """build 規則 → [(実行 dir, command, [(tex, pdf), ...])]。 command 1 回で組む単位ごとにまとめる。"""
    out = []
    for r in rules:
        repo = base / r["repo"]
        if not (repo / ".git").exists():
            continue
        touched = recently_touched(repo, recent_days) if recent_days else None
        if "docs" in r:
            docs = [repo / d for d in r["docs"]]
            groups = [(repo, r["cmd"], docs)]
        else:
            d = repo / r.get("dir", "")
            docs = sorted(t for t in d.glob("*.tex") if is_root_doc(t))
            groups = [(d, r["cmd"].replace("{stem}", shlex.quote(t.stem)), [t]) for t in docs]
        for cwd, cmd, texs in groups:
            stale = []
            for tex in texs:
                pdf = tex.with_suffix(".pdf")
                rel_tex, rel_pdf = str(tex.relative_to(repo)), str(pdf.relative_to(repo))
                if not tex.is_file() or not is_ignored(repo, rel_pdf):
                    continue  # repo が ignore と宣言した PDF だけ (追跡中・未追跡のまま置かれた PDF は `git add -A` で commit に入る)
                if pdf.exists() and pdf.stat().st_mtime + 1 >= tex.stat().st_mtime:
                    continue
                if touched is not None and rel_tex not in touched:
                    continue  # 最近変わっていない文書は、 PDF が無くても一斉には組まない
                stale.append((tex, pdf))
            if stale:
                out.append((cwd, cmd, stale, int(r.get("timeout", 600))))
    return out


def run_builds(base: Path, rules, recent_days: int, state_dir: Path, dry: bool, quiet: bool) -> None:
    if not rules or os.environ.get("CLAUDE_PDF_BUILD") == "0":
        return
    lock = Path(tempfile.gettempdir()) / f"sync-built-pdfs-build-{os.getuid()}.lock"
    try:
        if time.time() - lock.stat().st_mtime > BUILD_LOCK_STALE:
            lock.unlink()
    except FileNotFoundError:
        pass
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return  # 別の run が組んでいる
    os.close(fd)
    memo_path = state_dir / "sync-built-pdfs-build.json"
    try:
        memo = json.loads(memo_path.read_text()) if memo_path.exists() else {}
    except (OSError, ValueError):
        memo = {}
    env = dict(os.environ, PATH=":".join([b for b in TEX_BINS if Path(b).is_dir()] + [os.environ.get("PATH", "")]))
    log = []
    try:
        for cwd, cmd, stale, timeout in build_targets(base, rules, recent_days):
            key = str(stale[0][0])
            fp = max(t.stat().st_mtime for t, _ in stale)
            if memo.get(key) == fp:
                continue  # 同じ source で前回失敗した = source が変わるまで試さない
            if dry:
                if not quiet:
                    print(f"would build ({cwd}): {cmd}")
                continue
            try:
                r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, timeout=timeout)
                ok = r.returncode == 0 and all(p.exists() and p.stat().st_mtime + 1 >= fp for _, p in stale)
            except subprocess.TimeoutExpired:
                ok = False
            if ok:
                memo.pop(key, None)
            else:
                memo[key] = fp
            log.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'ok ' if ok else 'NG '} {cwd}: {cmd}")
            if not quiet:
                print(log[-1])
    finally:
        lock.unlink(missing_ok=True)
        if not dry:
            try:
                state_dir.mkdir(parents=True, exist_ok=True)
                memo_path.write_text(json.dumps(memo, ensure_ascii=False, indent=1))
                if log:
                    with (state_dir / "sync-built-pdfs-build.log").open("a", encoding="utf-8") as fh:
                        fh.write("\n".join(log) + "\n")
            except OSError:
                pass


# ---------------------------------------------------------------- md のノートを組む (設定の "md") と目録
# md のノートは同期フォルダのアプリで式が読めない。 repo の外のキャッシュ (state_dir) で PDF に組み、 TeX の PDF と
# 同じ規則で写す。 組み直すのは md の中身が変わったものだけ (中身の hash)。 字体に無い字が 1 字でも残る・TeX が止まる
# ノートは写さず、 記録 (state_dir の json と log) と目録の「PDF にしていないノート」 に出す。 考え方と repo を足す手順の
# 正本 = conventions/latex.md#built-pdf-phone-sync (#md-note-pdf / #phone-sync-catalog / #phone-sync-add-repo)。
MD_RECIPE = "md-1"                       # 組み方 (字体・pandoc の拡張・前置き) を変えたら上げる = 全部を組み直す
MD_DEFAULT_GLOBS = ("notes/*.md", "drafts/*.md")
MD_SKIP_STEMS = {"readme", "claude", "agents", "session", "design", "changelog", "license"}
# 依頼書 = 名前に spec を「語として」 持つ md (x-spec.md・CONVERSION-SPEC.md)。 語の一部 (spectra・special) は依頼書でない
SPEC_WORD_RE = re.compile(r"(^|[-_.])spec($|[-_.])")
MD_DEFAULT_KINDS = [["drafts/*", "試稿"], ["notes/*", "ノート"], ["*", "原稿"]]
KEPT_DIR = "古い版"                       # 写し先の中の、 元の無い PDF を人が移す dir。 --prune-report が見ない
CATALOG_DEFAULT = "目録.pdf"
CATALOG_KEY = ":catalog"
CATALOG_RECIPE = "catalog-2"             # 目録の作り方を変えたら上げる = 目録だけ組み直す (ノートは組み直さない)
MD_LOCK_STALE = 3600
# md の画面 (GitHub・editor の preview) と同じ読み方: \( \) と \[ \] は式、 地の文に書いた生の TeX は字のまま
MD_FORMAT = "markdown+tex_math_single_backslash-raw_tex"
# 本文の字体 (Latin Modern) に無い字を探す順。 手元に無い字体は並べない (無い字体を名指すと組めない)
FALLBACK_FONTS = (
    ("kpse", "STIXTwoText-Regular.otf", "file:STIXTwoText-Regular.otf:mode=harf;"),
    ("kpse", "STIXTwoMath-Regular.otf", "file:STIXTwoMath-Regular.otf:mode=harf;"),
    ("kpse", "DejaVuSans.ttf", "file:DejaVuSans.ttf:mode=harf;"),
    ("kpse", "FreeSerif.otf", "file:FreeSerif.otf:mode=harf;"),
    ("kpse", "NotoEmoji-Regular.ttf", "file:NotoEmoji-Regular.ttf:mode=harf;"),
    ("path", "/System/Library/Fonts/Apple Color Emoji.ttc", "Apple Color Emoji:mode=harf;"),
)
# luatexja が和字として和文の字体 (源ノ明朝系) に回す範囲のうち、 和文の字体に無い記号が多い区画を欧文の側へ移す
# (下付き数字・ℋ・矢印・数学記号・⟨⟩・✅・ギリシャ拡張・絵文字)。 欧文の側は上の後ろ盾が引き受ける
JA_TO_LATIN_RANGES = ('"2070-"209F, "2100-"214F, "2190-"21FF, "2200-"22FF, "2300-"23FF, "2700-"27BF, '
                      '"27C0-"27FF, "2900-"2AFF, "1F00-"1FFF, "1D400-"1D7FF, "1F000-"1FAFF')
# md の画面 (KaTeX / MathJax) にはあって LaTeX に無い命令
KATEX_MACROS = (r"\providecommand{\ket}[1]{\left|#1\right\rangle}" "\n"
                r"\providecommand{\bra}[1]{\left\langle#1\right|}" "\n"
                r"\providecommand{\braket}[1]{\left\langle#1\right\rangle}" "\n"
                r"\providecommand{\R}{\ensuremath{\mathbb{R}}}\providecommand{\C}{\ensuremath{\mathbb{C}}}" "\n"
                r"\providecommand{\N}{\ensuremath{\mathbb{N}}}\providecommand{\Z}{\ensuremath{\mathbb{Z}}}" "\n")


def tool_env() -> dict:
    return dict(os.environ, PATH=":".join([b for b in TEX_BINS if Path(b).is_dir()] + [os.environ.get("PATH", "")]))


def md_header(env) -> str:
    """md を組む前置き: 字体の後ろ盾 + 和字の範囲の調整 + KaTeX にある命令。 手元にある字体だけを並べる。"""
    kpse = shutil.which("kpsewhich", path=env.get("PATH"))
    names = [p for kind, p, _ in FALLBACK_FONTS if kind == "kpse"]
    found = set()
    if kpse:
        r = subprocess.run([kpse, *names], capture_output=True, text=True, env=env)
        found = {Path(line).name for line in r.stdout.splitlines() if line.strip()}
    reqs = [req for kind, probe, req in FALLBACK_FONTS
            if (kind == "kpse" and probe in found) or (kind == "path" and Path(probe).exists())]
    out = []
    if reqs:
        out.append(r'\directlua{luaotfload.add_fallback("mdnotefb", {' + ", ".join(f'"{r}"' for r in reqs) + "})}")
        for cmd, fam in (("setmainfont", "Latin Modern Roman"), ("setsansfont", "Latin Modern Sans"),
                         ("setmonofont", "Latin Modern Mono")):
            out.append(rf"\{cmd}{{{fam}}}[RawFeature={{fallback=mdnotefb}}]")
    out.append(r"\ifdefined\ltjdefcharrange\ltjdefcharrange{100}{" + JA_TO_LATIN_RANGES
               + r"}\ltjsetparameter{jacharrange={-100}}\fi")
    return "\n".join(out) + "\n" + KATEX_MACROS


_MISSING_RE = re.compile(r"Missing character: There is no (.) \(U\+([0-9A-Fa-f]+)\)")


def log_missing(log: str):
    """TeX の log の「字体に無い字」 → [(コード, 字), ...] (重複なし)。"""
    return sorted({(m.group(2).upper(), m.group(1)) for m in _MISSING_RE.finditer(log)})


def log_undefined(log: str):
    """TeX の log の「未定義の命令」 の名前。 error の直後の文脈の 1 行目は、 止まった命令で終わる。"""
    lines, names = log.splitlines(), []
    for i, line in enumerate(lines):
        if line.startswith("! Undefined control sequence"):
            for nxt in lines[i + 1:i + 6]:
                m = re.search(r"\\([A-Za-z]+)\s*$", nxt)
                if m:
                    if m.group(1) not in names:
                        names.append(m.group(1))
                    break
    return names


def log_first_error(log: str) -> str:
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("! ") and "==> Fatal error" not in line:
            ctx = next((x.strip() for x in lines[i + 1:i + 6] if x.startswith("l.")), "")
            return (line[2:] + (" / " + ctx if ctx else ""))[:200]
    return "組めなかった (log に error の行が無い)"


def md_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        m = re.match(r"#\s+(.+?)\s*#*\s*$", line)
        if m:
            return m.group(1).strip()
    return fallback


def md_typeset(md: Path, out_pdf: Path, header: str, rule: dict, env: dict, sde: int, timeout: int = 300) -> dict:
    """md を repo の外の一時 dir で PDF に組む。 戻り値の status = ok / missing (字体に無い字) / error。
    未定義の命令 (本の macro を式に書いた所など) は、 名前をそのまま字で出す定義を足して組み直す
    (md の画面でも名前のまま出る。 何を足したかは literal に残す)。"""
    text = md.read_text(encoding="utf-8", errors="replace")
    headings = sum(1 for line in text.splitlines() if re.match(r"#{2,3}\s", line))
    pandoc = shutil.which("pandoc", path=env.get("PATH"))
    lualatex = shutil.which("lualatex", path=env.get("PATH"))
    run_env = dict(env, SOURCE_DATE_EPOCH=str(int(sde)), FORCE_SOURCE_DATE="1",
                   max_print_line="10000", error_line="254", half_error_line="238")
    trailer = hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]
    literal = []
    with tempfile.TemporaryDirectory(prefix="mdnote-") as td:
        td = Path(td)
        for _attempt in range(4):
            defs = "".join(rf"\providecommand{{\{n}}}{{\mbox{{\ttfamily\textbackslash {n}}}}}" "\n" for n in literal)
            (td / "header.tex").write_text(header + defs + r"\ifdefined\pdfvariable\pdfvariable trailerid {[<"
                                           + trailer + "><" + trailer + r">]}\fi" "\n", encoding="utf-8")
            cmd = [pandoc, "-f", MD_FORMAT, "-s", "-o", str(td / "note.tex"), "--resource-path", str(md.parent),
                   "-V", f"documentclass={rule.get('documentclass', 'ltjsarticle')}", "-V", "geometry:margin=20mm",
                   "--shift-heading-level-by=-1", "-H", str(td / "header.tex")]
            cmd += (["--toc"] if rule.get("toc", headings >= 4) else []) + list(rule.get("pandoc_args", [])) + [str(md)]
            try:
                r = subprocess.run(cmd, cwd=td, env=run_env, capture_output=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                return {"status": "error", "detail": "pandoc が時間切れ"}
            if r.returncode != 0:
                return {"status": "error", "detail": "pandoc: " + r.stderr.decode("utf-8", "replace").strip()[:200]}
            log, ok = "", False
            for _pass in range(3):
                try:
                    r = subprocess.run([lualatex, "-interaction=nonstopmode", "-halt-on-error", "note.tex"],
                                       cwd=td, env=run_env, capture_output=True, timeout=timeout)
                except subprocess.TimeoutExpired:
                    return {"status": "error", "detail": "lualatex が時間切れ"}
                log = (td / "note.log").read_text(encoding="utf-8", errors="replace") if (td / "note.log").exists() else ""
                ok = r.returncode == 0 and (td / "note.pdf").exists()
                if not ok or not ("Rerun to get" in log or "No file note.toc" in log):
                    break
            if not ok:
                new = [n for n in log_undefined(log) if n not in literal]
                if new:
                    literal += new
                    continue
                return {"status": "error", "detail": log_first_error(log), "literal": literal}
            missing = log_missing(log)
            if missing:
                return {"status": "missing", "missing": missing, "literal": literal}
            copy_atomic(td / "note.pdf", out_pdf)
            os.utime(out_pdf, (sde, sde))
            return {"status": "ok", "literal": literal}
    return {"status": "error", "detail": "未定義の命令を字で出す組み直しが 4 回で収まらない", "literal": literal}


_typeset = md_typeset   # selftest が差し替える (pandoc と TeX を呼ばずに段の動きを確かめる)


_GIT_STATE = {}   # repo → (追跡中の path, 変更のある path)。 1 回の走りの中で repo ごとに 1 回だけ読む


def source_time(repo: Path, rel: str) -> int:
    """file の「最後に直した時刻」: 変更の無い追跡中の file は最後の commit の時刻、 それ以外は mtime。
    (checkout した時刻にならない = 複数のマシンで同じ値になり、 pull の遅れたマシンの写しが新しく見えない)"""
    p = repo / rel
    if repo not in _GIT_STATE:
        tracked = set(git(repo, "ls-files", "-z").decode("utf-8", "replace").split("\0"))
        st = git(repo, "status", "--porcelain", "-z", "--untracked-files=no").decode("utf-8", "replace").split("\0")
        _GIT_STATE[repo] = (tracked, {e[3:] for e in st if len(e) > 3})
    tracked, dirty = _GIT_STATE[repo]
    if rel in tracked and rel not in dirty:
        ct = git(repo, "log", "-1", "--format=%ct", "--", rel).strip()
        if ct:
            return int(ct)
    return int(p.stat().st_mtime) if p.exists() else 0


def catalog_fingerprint(base: Path, dest: Path, rule: dict, tex_jobs, name_jobs, manifest) -> str:
    """目録の材料 (HEAD・設定・TeX の PDF と md の時刻と大きさ・組んだ記録) の指紋。 変わらなければ目録を組み立て直さない
    (毎 turn の終わりに走るので、 正本の時刻を git に聞く仕事を変わった回だけにする)。"""
    top = rule["repo"]
    repo = base / top
    parts = [git(repo, "rev-parse", "HEAD").decode().strip(), json.dumps(rule, sort_keys=True), MD_RECIPE, CATALOG_RECIPE]
    parts += sorted(d.name for _, d in name_jobs if d.parent == dest / top)
    files = [s for s, d in tex_jobs if d.parent == dest / top]
    files += sorted({p for g in rule.get("globs", MD_DEFAULT_GLOBS) for p in repo.glob(g) if p.is_file()})
    for f in files:
        try:
            st = f.stat()
            parts.append(f"{f}|{st.st_mtime_ns}|{st.st_size}")
        except OSError:
            parts.append(f"{f}|-")
    parts += [f"{k}|{v.get('hash')}|{v.get('status')}" for k, v in sorted(manifest.items())
              if k.startswith(top + "/") and k != f"{top}/{CATALOG_KEY}"]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def tex_copy_entry(repo: Path, rel_md: str):
    """md のノートに TeX の写しがあれば、 その入口の .tex (repo からの相対 path)。 写し = 同じ場所の <stem>.tex か、
    <stem>/ の直下の \\documentclass を持つ .tex (#md-tex-source-and-copy)。"""
    md = repo / rel_md
    same = md.with_suffix(".tex")
    if same.is_file():
        return str(same.relative_to(repo))
    d = md.with_suffix("")
    if d.is_dir():
        for t in sorted(d.glob("*.tex")):
            if is_root_doc(t):
                return str(t.relative_to(repo))
    return None


def md_sources(base: Path, rule: dict, exclude):
    """設定の 1 項目 → 組む md の repo からの相対 path。 README・CLAUDE など案内の file と、 名前に spec を語として持つ依頼書、
    保管庫の dir、 git-crypt の file、 ignore された file、 TeX の写しがあるノートは外す。"""
    repo = base / rule["repo"]
    if not (repo / ".git").exists():
        return []
    known = set(git(repo, "ls-files", "-z", "-co", "--exclude-standard", "--", "*.md").decode("utf-8", "replace").split("\0"))
    rels = sorted({str(p.relative_to(repo)) for g in rule.get("globs", MD_DEFAULT_GLOBS) for p in repo.glob(g) if p.is_file()})
    pats = list(exclude) + [f"{rule['repo']}/{g}" for g in rule.get("exclude", [])]
    out = []
    for rel in rels:
        stem = Path(rel).stem.lower()
        if rel not in known or stem in MD_SKIP_STEMS or SPEC_WORD_RE.search(stem):
            continue
        if any(d.lower() in SKIP_DIRS for d in Path(rel).parts[:-1]):
            continue
        if any(fnmatch.fnmatch(f"{rule['repo']}/{rel}", g) for g in pats) or tex_copy_entry(repo, rel):
            continue
        out.append(rel)
    if out:
        attr = git(repo, "check-attr", "-z", "--stdin", "filter", stdin="\0".join(out).encode() + b"\0")
        f = attr.decode("utf-8", "replace").split("\0")
        crypt = {f[i] for i in range(0, len(f) - 2, 3) if f[i + 2] == "git-crypt"}
        out = [r for r in out if r not in crypt]
    return out


def md_names(rels, taken):
    """md の写し先の file 名: <stem>.pdf。 TeX の PDF の名前か、 ほかの md とぶつかれば path を `--` でつなぐ。"""
    short = {r: Path(r).stem + ".pdf" for r in rels}
    count = {}
    for n in short.values():
        count[n] = count.get(n, 0) + 1
    return {r: (n if n not in taken and count[n] == 1 else "--".join(Path(r).with_suffix("").parts) + ".pdf")
            for r, n in short.items()}


def md_cache(state_dir: Path, top: str, rel: str) -> Path:
    return state_dir / "sync-built-pdfs-md" / top / ("--".join(Path(rel).with_suffix("").parts) + ".pdf")


def load_md_manifest(state_dir: Path) -> dict:
    try:
        return json.loads((state_dir / "sync-built-pdfs-md.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_md_manifest(state_dir: Path, manifest: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    p = state_dir / "sync-built-pdfs-md.json"
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def md_jobs(base: Path, dest: Path, rules, name_jobs, exclude, manifest, only_ok=True):
    """md の写しの job [(キャッシュの PDF, 写し先), ...]。 name_jobs = 名前がぶつからないように見る TeX の job (絞る前)。
    only_ok=False は --prune-report 用 (組めなかった分も元がある)。"""
    jobs = []
    for rule in rules:
        top = rule["repo"]
        rels = md_sources(base, rule, exclude)
        taken = {d.name for _, d in name_jobs if d.parent == dest / top}
        for rel, name in md_names(rels, taken).items():
            ent = manifest.get(f"{top}/{rel}", {})
            if not only_ok or (ent.get("status") == "ok" and Path(ent.get("pdf", "")).exists()):
                jobs.append((Path(ent.get("pdf", "")), dest / top / name))
        cat = manifest.get(f"{top}/{CATALOG_KEY}", {})
        if not only_ok or (cat.get("status") == "ok" and Path(cat.get("pdf", "")).exists()):
            jobs.append((Path(cat.get("pdf", "")), dest / top / rule.get("catalog", CATALOG_DEFAULT)))
    return jobs


def strip_tex(s: str) -> str:
    s = re.sub(r"%.*", "", s)
    s = re.sub(r"\\[A-Za-z@]+\*?(\[[^\]]*\])?", " ", s)
    s = s.replace("{", "").replace("}", "").replace("~", " ")
    return re.sub(r"\s+", " ", s).strip()


def tex_title(tex: Path, pdf: Path) -> str:
    """TeX の PDF の題: \\title (複数行・改行 \\\\ は「 — 」 で) → hyperref の pdftitle → PDF の 1 頁目の最初の行 → file 名。"""
    try:
        src = tex.read_text(encoding="utf-8", errors="replace")[:40000]
    except OSError:
        src = ""
    m = re.search(r"\\title\s*(\[[^\]]*\])?\s*\{", src)
    if m:
        i, depth = m.end(), 1
        while i < len(src) and depth:
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        parts = [strip_tex(p) for p in re.split(r"\\\\\*?(?:\[[^\]]*\])?", src[m.end():i - 1])]
        title = " — ".join(p for p in parts if p)
        if title:
            return title
    m = re.search(r"pdftitle\s*=\s*\{([^}]*)\}", src)
    if m and strip_tex(m.group(1)):
        return strip_tex(m.group(1))
    try:
        import fitz  # PyMuPDF (任意。 無ければ file 名)
        with fitz.open(pdf) as doc:
            meta = (doc.metadata or {}).get("title", "").strip()
            if meta:
                return meta
            first = next((x.strip() for x in doc[0].get_text().splitlines() if x.strip()), "")
            if first:
                return first
    except Exception:
        pass
    return pdf.stem


def md_escape(s: str) -> str:
    # [ ] と ( ) は逃がさない: `\[` `\(` は MD_FORMAT では式の始まりになる (実測 = 題の `[4pt]` が別行立ての式に化けた)
    return re.sub(r"([\\`*_<>#$|])", r"\\\1", s)


def catalog_text(base: Path, dest: Path, rule: dict, tex_jobs, name_jobs, exclude, manifest):
    """写し先の 1 repo の目録 (md)。 戻り値 = (本文, 載せた正本の最も新しい時刻)。"""
    top = rule["repo"]
    repo = base / top
    kinds = rule.get("kinds", MD_DEFAULT_KINDS)
    order = {label: i for i, (_, label) in enumerate(kinds)}

    def kind(rel):
        return next((label for g, label in kinds if fnmatch.fnmatch(rel, g)), "その他")

    rows, newest = [], 0
    for src, d in tex_jobs:
        if d.parent != dest / top:
            continue
        rel = str(src.relative_to(repo))
        tex = str(Path(rel).with_suffix(".tex"))
        t = source_time(repo, rel)
        canon, via = tex, ""
        d_ = Path(tex).parent
        md_of_copy = repo / (str(d_) + ".md")
        if d_.parts and md_of_copy.is_file() and tex_copy_entry(repo, str(d_) + ".md") == tex:
            canon, via = str(d_) + ".md", tex
            title = md_title(md_of_copy.read_text(encoding="utf-8", errors="replace"), d.stem)
            t = max(t, source_time(repo, canon))
        else:
            title = tex_title(repo / tex, src)
        rows.append((kind(rel), title, d.name, canon, via, t))
    rels = md_sources(base, rule, exclude)
    taken = {d.name for _, d in name_jobs if d.parent == dest / top}
    not_built = []
    for rel, name in md_names(rels, taken).items():
        ent = manifest.get(f"{top}/{rel}", {})
        t = source_time(repo, rel)
        if ent.get("status") == "ok":
            rows.append((kind(rel), ent.get("title") or Path(rel).stem, name, rel, "", t))
        elif ent:
            why = ("字体に無い字 " + " ".join(f"{c} (U+{u})" for u, c in ent.get("missing", []))
                   if ent.get("status") == "missing" else "TeX が止まった: " + ent.get("detail", ""))
            not_built.append((rel, why))
    newest = max([r[5] for r in rows] + [0])
    out = [f"# 目録 — {md_escape(top)}", "",
           "この folder の PDF は読むための版で、 正本は repo の中の file。 直すのは正本 (ここの PDF を直しても repo には戻らない)。"
           " 目録は道具が作る (" + md_escape("conventions/latex.md#built-pdf-phone-sync") + ")。", ""]
    for label in sorted({r[0] for r in rows}, key=lambda x: (order.get(x, len(order)), x)):
        out += [f"## {md_escape(label)}", ""]
        for _, title, name, canon, via, t in sorted((r for r in rows if r[0] == label), key=lambda r: (-r[5], r[2])):
            day = time.strftime("%Y-%m-%d", time.localtime(t)) if t else "?"
            extra = f" (PDF は TeX の写し `{via}` から)" if via else ""
            out += [f"- **{md_escape(title)}**\\", f"  `{name}` ・ 正本 `{canon}`{extra} ・ 更新 {day}", ""]
    if not_built:
        out += ["## PDF にしていないノート", ""]
        out += [f"- `{rel}` — {md_escape(why)}" for rel, why in not_built] + [""]
    return "\n".join(out), newest


def run_md(base: Path, dest: Path, exclude, rules, tex_jobs, name_jobs, state_dir: Path, dry: bool, quiet: bool) -> None:
    """設定の "md" の repo ごとに、 変わった md のノートと目録だけを組む (写すのは run の写す段)。"""
    if not rules or os.environ.get("CLAUDE_PDF_MD") == "0":
        return
    env = tool_env()
    if _typeset is md_typeset and not (shutil.which("pandoc", path=env["PATH"]) and shutil.which("lualatex", path=env["PATH"])):
        if not quiet:
            print("pandoc か lualatex が無い = md のノートは組まない", file=sys.stderr)
        return
    lock = Path(tempfile.gettempdir()) / f"sync-built-pdfs-md-{os.getuid()}.lock"
    if not dry and not take_lock(lock, MD_LOCK_STALE):
        return  # 別の run が組んでいる (初回は 20 本ほどで数分かかる)
    manifest = load_md_manifest(state_dir)
    log = []
    _GIT_STATE.clear()
    try:
        header = md_header(env) if _typeset is md_typeset else "selftest\n"
        recipe = MD_RECIPE + "\n" + header

        def build(key, md_path, out, rule, sde, title):
            """sde と title は組むときだけ呼ぶ (時刻を git に聞く仕事を、 組む回だけにする)。"""
            data = md_path.read_bytes()
            h = hashlib.sha256(data + recipe.encode() + json.dumps(rule, sort_keys=True).encode()).hexdigest()
            ent = manifest.get(key)
            if ent and ent.get("hash") == h and (ent.get("status") != "ok" or Path(ent.get("pdf", "")).exists()):
                return False  # 同じ中身で組んだ (失敗も同じ中身では試し直さない)
            if dry:
                if not quiet:
                    print(f"would typeset {key}")
                return False
            res = _typeset(md_path, out, header, rule, env, sde())
            res.update(hash=h, pdf=str(out), title=title(), built=time.strftime("%Y-%m-%d %H:%M:%S"))
            manifest[key] = res
            save_md_manifest(state_dir, manifest)
            word = {"ok": "ok ", "missing": "欠け", "error": "NG "}.get(res["status"], "NG ")
            detail = (" " + " ".join(f"U+{u}" for u, _ in res.get("missing", []))) if res.get("missing") else ""
            detail += (" " + res["detail"]) if res.get("detail") else ""
            detail += (" 字で出した命令: " + " ".join("\\" + n for n in res["literal"])) if res.get("literal") else ""
            log.append(f"{res['built']} {word} {key}{detail}")
            if not quiet:
                print(log[-1])
            lock.touch(exist_ok=True)
            return True

        for rule in rules:
            top = rule["repo"]
            repo = base / top
            for rel in md_sources(base, rule, exclude):
                md_path = repo / rel
                build(f"{top}/{rel}", md_path, md_cache(state_dir, top, rel), rule,
                      lambda r=rel: source_time(repo, r),
                      lambda m=md_path: md_title(m.read_text(encoding="utf-8", errors="replace"), m.stem))
            ckey = f"{top}/{CATALOG_KEY}"
            fp = catalog_fingerprint(base, dest, rule, tex_jobs, name_jobs, manifest)
            cat = manifest.get(ckey, {})
            if cat.get("fp") == fp and (cat.get("status") != "ok" or Path(cat.get("pdf", "")).exists()):
                continue  # 目録の材料が前の回と同じ
            text, newest = catalog_text(base, dest, rule, tex_jobs, name_jobs, exclude, manifest)
            with tempfile.TemporaryDirectory(prefix="mdcatalog-") as td:
                src = Path(td) / "catalog.md"
                src.write_text(text, encoding="utf-8")
                out = state_dir / "sync-built-pdfs-md" / top / "__catalog.pdf"
                crule = dict(rule, toc=False, recipe=CATALOG_RECIPE)   # 目録に目次は要らない (頁の頭が空く)
                if build(ckey, src, out, crule, lambda: newest or int(time.time()), lambda: "目録") and out.exists():
                    os.utime(out, None)  # 目録の時刻は組んだ時刻 (中身が変わったときだけ組む)
            if not dry and ckey in manifest:
                manifest[ckey]["fp"] = fp
                save_md_manifest(state_dir, manifest)
    finally:
        if not dry:
            lock.unlink(missing_ok=True)
            if log:
                try:
                    with (state_dir / "sync-built-pdfs-md.log").open("a", encoding="utf-8") as fh:
                        fh.write("\n".join(log) + "\n")
                except OSError:
                    pass


def run(base: Path, dest: Path, exclude, dry: bool, quiet: bool, recent_days: int = 0,
        build_rules=None, state_dir: Path = Path("~/.claude/state").expanduser(), md_rules=None) -> int:
    run_builds(base, build_rules or [], recent_days, state_dir, dry, quiet)
    if not dest.exists() and not dest.parent.is_dir():
        # 写し先の親 (= 同期フォルダの root、 例 ~/Dropbox) が無い = 同期クライアントが未接続・移設中。
        # ここで mkdir -p すると同期フォルダの位置にただの dir を作り、 後で置くはずの symlink や
        # クライアントの再リンクを塞ぐ (実測)。 写さずに退く。
        if not quiet:
            print(f"写し先の親 {dest.parent} が無い (同期フォルダが未接続) = 写さない", file=sys.stderr)
        return 0
    name_jobs = []
    tex_jobs = plan(base, dest, exclude, recent_days, name_jobs)
    run_md(base, dest, exclude, md_rules or [], tex_jobs, name_jobs, state_dir, dry, quiet)
    lock = Path(tempfile.gettempdir()) / f"sync-built-pdfs-{os.getuid()}.lock"
    if not take_lock(lock):
        # hook の回 (quiet) は黙って退く。 手で回した人には、 写していないことを言う (「0 件」 も出ないと写ったと読む、 実測)
        if not quiet:
            print("別の回が写している最中 = この回は写していない。 数秒おいてもう一度回し、 写しと元を cmp で比べる", file=sys.stderr)
        return 0
    try:
        jobs = tex_jobs + md_jobs(base, dest, md_rules or [], name_jobs, exclude, load_md_manifest(state_dir))
        copied = [(s, d) for s, d in jobs if needs_copy(s, d)]
        for s, d in copied:
            if not dry:
                copy_atomic(s, d)
            if not quiet:
                print(("would copy " if dry else "copied ") + f"{s} -> {d}")
        if not quiet:
            print(f"{len(copied)} 件" + (" (dry-run)" if dry else ""))
        return 0
    finally:
        lock.unlink(missing_ok=True)


def prune_report(base: Path, dest: Path, exclude, md_rules=(), state_dir: Path = Path("~/.claude/state").expanduser()) -> int:
    """写し先に在るが元が見つからない PDF。 人が移した `古い版/` の中は見ない (移した後も出続けないように)。"""
    tex_jobs = plan(base, dest, exclude)
    live = {d for _, d in tex_jobs}
    live |= {d for _, d in md_jobs(base, dest, md_rules, tex_jobs, exclude, load_md_manifest(state_dir), only_ok=False)}
    for p in sorted(dest.rglob("*.pdf")):
        if KEPT_DIR not in p.relative_to(dest).parts and p not in live:
            print(p)
    return 0


def selftest() -> int:
    saved = tempfile.tempdir
    try:
        with tempfile.TemporaryDirectory() as t:
            # lock を本番の run (Stop hook が毎 turn 裏で起動する) と共有しない = 並走で黙って写さない flake を避ける
            tempfile.tempdir = t
            _selftest(Path(t))
    finally:
        tempfile.tempdir = saved
    print("selftest OK")
    return 0


def _selftest(t: Path) -> None:
    base, dest = Path(t) / "base", Path(t) / "dest"
    repo = base / "r1"
    (repo / "notes" / "topic").mkdir(parents=True)
    (repo / "sec").mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for rel in ("main", "notes/topic/main", "talk", "sec/secret"):
        (repo / f"{rel}.tex").write_text("x")
        (repo / f"{rel}.pdf").write_bytes(b"%PDF " + rel.encode())
    (repo / "orphan.pdf").write_bytes(b"%PDF orphan")          # .tex が無い → 対象外
    (repo / ".gitattributes").write_text("sec/** filter=git-crypt diff=git-crypt\n")
    jobs = {str(d.relative_to(dest)) for _, d in plan(base, dest, [])}
    assert jobs == {"r1/r1.pdf", "r1/topic.pdf", "r1/talk.pdf"}, jobs
    # 写し先の親 (同期フォルダの root) が無いときは写さず、 その root を作らない
    unlinked = Path(t) / "no-sync-root" / "pdfs"
    run(base, unlinked, [], False, True)
    assert not unlinked.parent.exists(), "同期フォルダの root が無いのに作った"
    assert {str(d.relative_to(dest)) for _, d in plan(base, dest, ["r1/notes/*"])} == {"r1/r1.pdf", "r1/talk.pdf"}
    # 別の run が lock を持つ間は写さずに退き、 その lock を消さない (消すと次の起動と 2 本が並走する)
    lk = Path(tempfile.gettempdir()) / f"sync-built-pdfs-{os.getuid()}.lock"
    lk.write_text("99999")
    run(base, dest, [], False, True)
    assert not dest.exists() and lk.exists(), "lock を持つ別の run の最中に写した / その lock を消した"
    # 300 秒より古い lock は落ちた run の残り = 取り直して写す
    stale = time.time() - 600
    os.utime(lk, (stale, stale))
    run(base, dest, [], False, True)
    assert not lk.exists(), "終わった run が lock を残した"
    assert (dest / "r1/topic.pdf").read_bytes() == b"%PDF notes/topic/main"
    # 古いマシンの古い PDF は、 新しい写しを上書きしない
    (dest / "r1/talk.pdf").write_bytes(b"%PDF newer elsewhere")
    old = time.time() - 3600
    os.utime(repo / "talk.pdf", (old, old))
    run(base, dest, [], False, True)
    assert (dest / "r1/talk.pdf").read_bytes() == b"%PDF newer elsewhere"
    # 元が新しくなれば写す
    (repo / "talk.pdf").write_bytes(b"%PDF rebuilt")
    new = time.time() + 5
    os.utime(repo / "talk.pdf", (new, new))
    run(base, dest, [], False, True)
    assert (dest / "r1/talk.pdf").read_bytes() == b"%PDF rebuilt"
    # 同じ名前がぶつかったら path 全体の名前にする
    (repo / "a" / "x").mkdir(parents=True)
    (repo / "b" / "x").mkdir(parents=True)
    for rel in ("a/x/main", "b/x/main"):
        (repo / f"{rel}.tex").write_text("x")
        (repo / f"{rel}.pdf").write_bytes(b"%PDF")
    names = {str(d.relative_to(dest)) for _, d in plan(base, dest, [])}
    assert {"r1/a--x--main.pdf", "r1/b--x--main.pdf"} <= names, names
    # 一般的な名前 + 一般的な dir (src / v3) は repo 名に。 入れ子の repo (親が ignore) も見る
    assert target_names("r9", ["manuscript/v3/main.pdf"]) == {"manuscript/v3/main.pdf": "r9.pdf"}
    assert target_names("r9", ["paper-x/main.pdf"]) == {"paper-x/main.pdf": "paper-x.pdf"}
    inner = repo / "external" / "overleaf"
    inner.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(inner)], check=True)
    (inner / "paper.tex").write_text("x")
    (inner / "paper.pdf").write_bytes(b"%PDF inner")
    (repo / ".gitignore").write_text("external/\n")
    got = {str(d.relative_to(dest)) for s_, d in plan(base, dest, []) if "overleaf" in str(s_)}
    assert got == {"r1/external--overleaf--r1.pdf"}, got   # 親の main.pdf = r1.pdf とぶつかるので前置き
    shutil.rmtree(repo / "external")
    (repo / ".gitignore").unlink()
    # 保管庫の dir は写さない。 recent_days は、 commit も変更も無い古いものを外す
    (repo / "archive").mkdir()
    (repo / "archive" / "gone.tex").write_text("x")
    (repo / "archive" / "gone.pdf").write_bytes(b"%PDF")
    assert not any("gone" in str(d) for _, d in plan(base, dest, []))
    env = dict(os.environ, GIT_AUTHOR_DATE="2001-01-01T00:00:00", GIT_COMMITTER_DATE="2001-01-01T00:00:00")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-qm", "old", "--no-verify"], check=True, env=env)
    shutil.rmtree(dest)
    assert plan(base, dest, [], 30) == [], "古い commit だけなら recent_days で外れる"
    (repo / "talk.pdf").write_bytes(b"%PDF rebuilt again")
    assert [d.name for _, d in plan(base, dest, [], 30)] == ["talk.pdf"]
    _selftest_build(base, dest, Path(t) / "state")


def _selftest_build(base: Path, dest: Path, state: Path) -> None:
    """git から外した PDF の組み直し: 追跡していない PDF だけ・断片は組まない・失敗は source が変わるまで試さない。"""
    r2 = base / "r2"
    (r2 / "x").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(r2)], check=True)
    (r2 / ".gitignore").write_text("*.pdf\n")
    (r2 / "a.tex").write_text("\\documentclass{article}\n")
    (r2 / "frag.tex").write_text("\\section{only a fragment}\n")
    (r2 / "bad.tex").write_text("\\documentclass{article}\n")
    (r2 / "x" / "y.tex").write_text("\\documentclass{article}\n")
    (r2 / "tracked.tex").write_text("\\documentclass{article}\n")
    (r2 / "tracked.pdf").write_bytes(b"%PDF tracked")
    subprocess.run(["git", "-C", str(r2), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(r2), "add", "-f", "tracked.pdf"], check=True)
    subprocess.run(["git", "-C", str(r2), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-qm", "src"], check=True)
    later = time.time() + 5
    os.utime(r2 / "tracked.tex", (later, later))   # 追跡中の PDF より .tex が新しい
    rules = [{"repo": "r2", "dir": "", "cmd": "if [ {stem} = bad ]; then exit 1; fi; cp {stem}.tex {stem}.pdf"},
             {"repo": "r2", "docs": ["x/y.tex"], "cmd": "cp x/y.tex x/y.pdf"}]
    run(base, dest, [], False, True, 30, rules, state)
    assert (r2 / "a.pdf").exists(), "ignore した PDF を組み直していない"
    assert not (r2 / "frag.pdf").exists(), "\\documentclass の無い断片を組んだ"
    assert (r2 / "x" / "y.pdf").exists(), "docs の規則 (1 コマンドで組む) が走っていない"
    assert (r2 / "tracked.pdf").read_bytes() == b"%PDF tracked", "追跡中の PDF を組み直した (commit に紛れ込む)"
    assert (dest / "r2" / "a.pdf").exists(), "ignore した PDF が写し先に写っていない"
    memo = json.loads((state / "sync-built-pdfs-build.json").read_text())
    assert str(r2 / "bad.tex") in memo, "失敗を記録していない"
    log_n = len((state / "sync-built-pdfs-build.log").read_text().splitlines())
    run(base, dest, [], False, True, 30, rules, state)
    assert len((state / "sync-built-pdfs-build.log").read_text().splitlines()) == log_n, "同じ source で失敗を繰り返した"
    newer = time.time() + 20
    os.utime(r2 / "bad.tex", (newer, newer))
    run(base, dest, [], False, True, 30, rules, state)
    assert len((state / "sync-built-pdfs-build.log").read_text().splitlines()) == log_n + 1, "source が変わっても再試行しない"
    # ignore されていない (未追跡のまま置かれる) PDF は組まない = `git add -A` で commit に入るため
    r4 = base / "r4"
    r4.mkdir()
    subprocess.run(["git", "init", "-q", str(r4)], check=True)
    (r4 / "u.tex").write_text("\\documentclass{article}\n")
    subprocess.run(["git", "-C", str(r4), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(r4), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-qm", "src"], check=True)
    run(base, dest, [], False, True, 30, [{"repo": "r4", "dir": "", "cmd": "cp {stem}.tex {stem}.pdf"}], state)
    assert not (r4 / "u.pdf").exists(), "ignore されていない PDF を組んだ (未追跡のまま置くと commit に入る)"
    _selftest_md(base, dest, state)


def _selftest_md(base: Path, dest: Path, state: Path) -> None:
    """md のノート: 対象の選び方・名前・変わったものだけ組む・欠けは写さず目録に出す・時刻・目録・古い版。
    pandoc と TeX は呼ばない (組む関数を差し替える。 実物の組版は repo を足す手順の確かめで見る)。"""
    global _typeset
    import contextlib
    import io
    log = ("Missing character: There is no \u27e9 (U+27E9) in font [lmroman10-regular]:+tlig;!\n"
           "Missing character: There is no \u27e9 (U+27E9) in font [lmmono10-regular]:!\n"
           "! Undefined control sequence.\nl.12 the line \\(\\bra\\phi\\Pn\n                {c}\\)\n")
    assert log_missing(log) == [("27E9", "\u27e9")], log_missing(log)
    assert log_undefined(log) == ["Pn"], log_undefined(log)
    assert md_escape("a [4pt] *b*") == "a [4pt] \\*b\\*", "目録の題の [ を逃がした (\\[ は式の始まりになる)"
    r5 = base / "r5"
    for d in ("notes/copy", "drafts"):
        (r5 / d).mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(r5)], check=True)
    files = {"notes/a.md": "# 題 A\n\n本文\n", "notes/b.md": "# 題 B\n", "drafts/b.md": "# 試稿 B\n",
             "notes/README.md": "# 案内\n", "notes/x-spec.md": "# 依頼書\n", "notes/copy.md": "# 写しのあるノート\n",
             "notes/CONVERSION-SPEC.md": "# 依頼書\n", "notes/spectra-fit.md": "# 名前に spectra を含むノート\n",
             "notes/bad.md": "# 欠け\nMISSINGCHAR\n", "notes/secret.md": "# 秘\n", "notes/ign.md": "# 外\n",
             "notes/copy/main.tex": "\\documentclass{article}\n", "main.tex": "\\title{本の題\\\\[4pt]\n\\large 副題}\n",
             ".gitattributes": "notes/secret.md filter=git-crypt diff=git-crypt\n", ".gitignore": "notes/ign.md\n"}
    for rel, text in files.items():
        (r5 / rel).write_text(text, encoding="utf-8")
    (r5 / "notes/copy/main.pdf").write_bytes(b"%PDF copy")
    (r5 / "main.pdf").write_bytes(b"%PDF book")
    rule = {"repo": "r5", "kinds": [["main.pdf", "著者の原稿"], ["drafts/*", "試稿"], ["notes/*", "ノート"]]}
    calls = []

    def fake(md, out, header, rule_, env, sde, timeout=300):
        calls.append(md.name)
        text = md.read_text(encoding="utf-8")
        if "MISSINGCHAR" in text:
            return {"status": "missing", "missing": [("1F441", "\U0001f441")], "literal": []}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"%PDF " + text.encode("utf-8"))
        os.utime(out, (sde, sde))
        return {"status": "ok", "literal": []}

    _typeset = fake
    saved_md = os.environ.pop("CLAUDE_PDF_MD", None)   # md の段を止めている人の selftest でも段を試す
    try:
        srcs = md_sources(base, rule, [])
        assert "notes/spectra-fit.md" in srcs, "名前に spectra を含むノートを依頼書として外した (spec は語として見る)"
        assert srcs == ["drafts/b.md", "notes/a.md", "notes/b.md", "notes/bad.md", "notes/spectra-fit.md"], \
            f"README・依頼書・TeX の写しのあるノート・git-crypt・ignore した md を外していない: {srcs}"
        run(base, dest, [], False, True, 0, [], state, [rule])
        got = {p.name for p in (dest / "r5").glob("*.pdf")}
        assert got == {"a.pdf", "notes--b.pdf", "drafts--b.pdf", "copy.pdf", "r5.pdf", "spectra-fit.pdf",
                       CATALOG_DEFAULT}, got
        assert int((dest / "r5/a.pdf").stat().st_mtime) == source_time(r5, "notes/a.md"), "写しの時刻が md を直した時刻でない"
        text, _ = catalog_text(base, dest, rule, plan(base, dest, []), plan(base, dest, []), [], load_md_manifest(state))
        assert text.index("著者の原稿") < text.index("試稿") < text.index("## ノート"), "種類の順が設定どおりでない"
        assert "本の題 — 副題" in text and "題 A" in text, "題を拾っていない"
        assert "正本 `notes/copy.md` (PDF は TeX の写し `notes/copy/main.tex` から)" in text, "写しの PDF の正本が md でない"
        assert "PDF にしていないノート" in text and "`notes/bad.md`" in text and "U+1F441" in text, "欠けたノートを目録に出していない"
        n = len(calls)
        run(base, dest, [], False, True, 0, [], state, [rule])
        assert len(calls) == n, f"2 回目に組んだ: {calls[n:]}"
        (r5 / "notes/a.md").write_text("# 題 A\n\n直した本文\n", encoding="utf-8")
        later = time.time() + 30
        os.utime(r5 / "notes/a.md", (later, later))
        run(base, dest, [], False, True, 0, [], state, [rule])
        assert calls[n:n + 1] == ["a.md"] and set(calls[n:]) <= {"a.md", "catalog.md"}, f"直した 1 本だけを組んでいない: {calls[n:]}"
        assert (dest / "r5/a.pdf").read_bytes().endswith("直した本文\n".encode()), "組み直した版が写っていない"
        n = len(calls)
        (r5 / "notes/a.md").write_text("# 題 A を直した\n\n直した本文\n", encoding="utf-8")
        run(base, dest, [], False, True, 0, [], state, [rule])
        assert "catalog.md" in calls[n:], "題が変わったのに目録を組み直していない"
        kept = dest / "r5" / KEPT_DIR
        kept.mkdir()
        (kept / "gone.pdf").write_bytes(b"%PDF")
        (dest / "r5/orphan.pdf").write_bytes(b"%PDF")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            prune_report(base, dest, [], [rule], state)
        out = buf.getvalue()
        assert "orphan.pdf" in out and KEPT_DIR not in out, out
        assert CATALOG_DEFAULT not in out and "a.pdf" not in out.replace("orphan.pdf", ""), out
    finally:
        _typeset = md_typeset
        if saved_md is not None:
            os.environ["CLAUDE_PDF_MD"] = saved_md


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config")
    ap.add_argument("--base")
    ap.add_argument("--dest")
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--recent-days", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--prune-report", action="store_true")
    ap.add_argument("--state-dir", help="記録とキャッシュの置き場 (既定 ~/.claude/state。 試しの走りで本番の記録を汚さないため)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if os.environ.get("CLAUDE_PDF_SYNC") == "0":
        return 0
    cfg = json.loads(Path(a.config).expanduser().read_text(encoding="utf-8")) if a.config else {}
    base, dest = a.base or cfg.get("base"), a.dest or cfg.get("dest")
    if not base or not dest:
        ap.error("--base と --dest (または --config) が要る")
    base, dest = Path(base).expanduser(), Path(dest).expanduser()
    exclude = a.exclude + cfg.get("exclude", [])
    state = Path(a.state_dir).expanduser() if a.state_dir else Path("~/.claude/state").expanduser()
    if a.prune_report:
        return prune_report(base, dest, exclude, cfg.get("md", []), state)
    recent = a.recent_days if a.recent_days is not None else int(cfg.get("recent_days", 0))
    return run(base, dest, exclude, a.dry_run, a.quiet, recent, cfg.get("build", []), state, cfg.get("md", []))


if __name__ == "__main__":
    sys.exit(main())
