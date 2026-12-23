#!/usr/bin/env python3
"""generate-tree.py — CLAUDE.md 構造 tree (conventions/hooks/scripts) + CONVENTIONS.md 冒頭列挙 +
conventions/README.md (カテゴリ index) + conventions/INDEX.md (用事から引く短い索引) を単一 source から自動生成 (= 三重手動同期の design-out)。

源 (single source of truth):
  * conventions/*.md   … 各 file 冒頭の doc-meta HTML comment frontmatter:
                             <!-- doc-meta
                             when: <いつ読むか 1 行。 場面は ` + ` で足す。 conventions/INDEX.md に載るのは
                                    最初の場面だけ = 頼む人の用事の語で、 短く>
                             category: <harness-core|office|mail|paper|macos|research-domain|web|infra>
                             summary: <1 行説明 (長くて良い)>
                             -->
                         `X.ja.md` で `X.md` が実在するものは翻訳 variant (doc-meta 不要、親 entry に併記)。
                         README.md / INDEX.md (= 本 script の生成物) は対象外。
  * hooks/ scripts/ scripts/<subdir>/ … 各 file header の説明 1 行目
                         (.py = module docstring 1 行目 / .sh 等 = shebang 直後の最初の # comment /
                          .mjs .js 等 = shebang 直後の最初の // comment /
                          .html = 先頭 3 行内の <!-- --> comment。 いずれも先頭の "<basename> — " prefix は strip)。

生成先 (6 箇所、 いずれも marker で機械管理 — 手編集禁止):
  1. CLAUDE.md          … <!-- AUTO-TREE:<name> BEGIN --> 〜 <!-- AUTO-TREE:<name> END -->
                          (name = conventions / hooks / scripts、 構造 tree の code fence 内)。
                          ⚠️ 2026-09-01 auto-load 税 縮退: conventions 行の説明は when (= trigger、
                          summary の詳細 digest は conventions/README.md 側が持つ)、 hooks/scripts は
                          per-file 行を出さず件数 + README pointer のみ (全列挙は 4./5. へ移設)。
                          理由 = CLAUDE.md は毎 session + headless routine が払う税で、 routing に
                          効くのは trigger 列 (memory-file-slimming.md の生成側適用)。
  2. CONVENTIONS.md     … <!-- AUTO-ENUM BEGIN --> 〜 <!-- AUTO-ENUM END --> (冒頭の全列挙 blockquote)
  3. conventions/README.md … file 全体を生成 (カテゴリ別 index、 when + summary)
  3b. conventions/INDEX.md … file 全体を生成 (1 規約 1 行 = 名前 + when の最初の場面。 個人層の無い人の Claude / Codex が
                          用事から規約を引く入口なので、 Read 1 回で末尾まで入る大きさ 〔INDEX_MAX_BYTES〕 に保つ)
  4. hooks/README.md    … file 全体を生成 (hook 全列挙 + 説明 1 行目)
  5. scripts/README.md  … file 全体を生成 (script + subdir 〔lib / formcase〕 全列挙 + 説明 1 行目。
                          subdir の一覧 = SCRIPTS_SUBDIRS = CLAUDE.md の tree 行と共通の源)
     ⚠️ 列挙は **git 管理下の file** から作る — 新規 script を `git add` する前に --write すると
        その script だけ黙って落ち、 --check は「index に無い」 とだけ言う (2026-09-12 実測)。

新規 file を足すとき: conventions/*.md なら doc-meta を書く / scripts・hooks なら header 1 行目に説明を
書く → `git add` → `--write` で 6 箇所へ同時反映。 忘れても `--check` (CI = run-all-checks.sh /
pre-commit = .claude/pre-commit-extra.sh) が drift を検出する。
⚠️ 新規 file を追加する turn は、対象 file を明示的に stage してから --write / --check。
stage 前の成功は「新規 file を含めて同期済み」の証拠にならない。

--check は生成物の同期のほかに、 索引へ辿り着く道も見る (どれも exit 1):
  * conventions/INDEX.md が INDEX_MAX_BYTES を越えていないか / 1 行の場面が INDEX_LINE_MAX_CHARS を越えていないか
  * 入口の file (ENTRY_FILES) が conventions/INDEX.md を名指しているか
「正本が在る・参照が切れていない」 だけでは、 個人層を持たない人の入口から辿れるかは分からない
(docs/convention-design-principles.md#reachable-from-every-entry、 実際に辿り着くかの実測 = scripts/entry-reach-trial.py)。
隣に別の公開 repo ai-collaboration の clone があれば、 その規約のうち索引からの案内 (正本の公開 URL を書いた
conventions/*.md) が無いものを 1 行で出す (知らせるだけ = 別の repo の file で本 repo の commit を止めない)。

⚠️ 源は **git-tracked (cached/staged) file のみ** (git 不在時は disk fallback): untracked file
(= 並列 session の未 commit 作業・一時 file) を tree に載せると、 committed checkout で --check を
回す CI と結果が割れるため。 新 file が tree に出ないときはまず `git add`。 --write / --check は、 源の dir に
登録も ignore もされていない file があれば 1 行で出す (= git add を忘れた新しい file。 終了値は変えない)。

Usage:
  generate-tree.py --write      # 6 生成物を再生成 (in place)
  generate-tree.py --check      # 再生成せず比較、 drift・索引の大きさ・入口の行の欠けがあれば exit 1 (源の validation error は exit 2)
  generate-tree.py --check-staged   # pre-commit: これから入る commit の中身 (index) だけを写して同じ検査を回す。 この commit が
                                # 生成物をずらすなら exit 1 / HEAD から既にずれていた・ずれていない = 0 / 検査が走らなかった = 3。
                                # 作業ツリーを読まないので、 並列の窓の未 commit の file に左右されない (CI と同じ答えになる)。
                                # 逃げ道 = CLAUDE_GENERATED_DOCS_GUARD=0
  generate-tree.py --selftest   # hermetic fixture (tempdir) による回帰テスト

public-safe / stdlib only / macOS・Linux 両対応 (CI から呼ばれる)。
"""
import ast
import difflib
import json
import re
import sys
from pathlib import Path

CATEGORIES = [
    ("harness-core", "Claude Code / harness 運用"),
    ("office", "Office 様式・事務書類"),
    ("mail", "メール"),
    ("paper", "論文・発表・研究文書"),
    ("macos", "macOS"),
    ("research-domain", "研究ドメイン"),
    ("web", "Web・公開プラットフォーム"),
    ("infra", "エンジニアリング一般"),
]
VALID_CATS = {c for c, _ in CATEGORIES}

DOC_META_OPEN = "<!-- doc-meta"
SEP_RE = r"(?:—|–|--|-)"
ALIGN_CAP = 36  # tree 内の name 列揃え幅の上限 (これより長い name は 1 space 区切り)

# scripts/ の subdir = {dir 名: {title = README の節見出し, unit = CLAUDE.md の tree 行の単位語}}。
# **一覧はここ 1 つ** — 「並ぶことを許す (allow_dirs)」 と「実際に並べる」 を別々に持つと、 片方に
# だけ足したとき README に載らないまま inventory 検査だけが落ちる (2026-09-19 に formcase を
# allow_dirs にだけ足して発生、 21 file が未掲載)。 CLAUDE.md の tree 行も同じ dict から作るので、
# ここに 1 行足せば README の節と tree 行の両方に出る
# (conventions/convention-design-principles.md#detector-config-must-be-derived と同じ型)。
SCRIPTS_SUBDIRS = {
    "lib": {"title": "sourceable helper 群", "unit": "helper"},
    "formcase": {"unit": "module",
                 "title": "様式の案件 pipeline の engine "
                          "(入口 = formcase.py、 規約 = conventions/form-case-pipeline.md)"},
}

# conventions/INDEX.md の上限 (UTF-8 の byte)。 越えた分は後ろの規約から見えなくなる。 値の根拠 (実測) = この大きさいっぱいの
# 同じ形の file は Read でも Bash の cat でも 1 回で末尾まで入り、 33 KB の file は cat で途中から切られた (Read は入った)。
INDEX_MAX_BYTES = 28000
INDEX_LINE_MAX_CHARS = 160
# 規約を引く人が最初に読む file。 ここから索引を名指していないと、 規約が在っても行き当たらない。
ENTRY_FILES = (
    "CONVENTIONS.md",
    "templates/root-CLAUDE.md.default",
    "templates/root-AGENTS.md.default",
    "templates/personal-layer/CLAUDE.md.template",
    "codex/HOME-AGENTS.md",
    "codex/skills/claude-config-operations/SKILL.md",
)
GENERATED_CONVENTIONS = ("README.md", "INDEX.md")
# 層1 の規約の一部は別の公開 repo に在る。 索引に載るのは、 本 repo の conventions/ の案内の file (正本の公開 URL を書いたもの)
SIBLING_REPO = "ai-collaboration"
SIBLING_URL = f"https://github.com/odakin/{SIBLING_REPO}/blob/main/"
SIBLING_RAW = f"https://raw.githubusercontent.com/odakin/{SIBLING_REPO}/main/"


def _force_utf8_stdio():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


# ---------------------------------------------------------------- sources

def strip_name_prefix(desc: str, name: str) -> str:
    """'<basename> — <desc>' / '<stem> -- <desc>' 形式の先頭 prefix を strip。"""
    stem = name.rsplit(".", 1)[0]
    for cand in (name, stem):
        m = re.match(rf"^{re.escape(cand)}\s*{SEP_RE}\s*", desc)
        if m:
            return desc[m.end():]
    return desc


def parse_doc_meta(path: Path):
    """conventions/*.md 冒頭の doc-meta を dict で返す。 無ければ None。"""
    text = path.read_text(encoding="utf-8")
    if not text.startswith(DOC_META_OPEN):
        return None
    end = text.find("-->")
    if end < 0:
        return None
    meta = {}
    for line in text[len(DOC_META_OPEN):end].splitlines():
        m = re.match(r"^(when|category|summary):\s*(.+)$", line.strip())
        if m:
            meta[m.group(1)] = m.group(2).strip()
    return meta


def extract_header_desc(path: Path):
    """scripts/hooks file の説明 1 行目を返す (無ければ None)。"""
    name = path.name
    text = path.read_text(encoding="utf-8", errors="replace")
    if name.endswith(".py"):
        try:
            doc = ast.get_docstring(ast.parse(text))
        except SyntaxError:
            doc = None
        if doc:
            return strip_name_prefix(doc.splitlines()[0].strip(), name)
    if name.endswith(".html"):
        m = re.search(r"<!--\s*(.*?)\s*-->", "\n".join(text.splitlines()[:3]))
        return strip_name_prefix(m.group(1), name) if m else None
    if name.endswith(".json"):
        # JSON は comment を持てないので、 top-level の "_comment" の最初の文を説明にする
        # (例: hooks/settings-entries.json、 2026-09-12 追加)
        try:
            data = json.loads(text)
        except ValueError:
            return None
        comment = data.get("_comment") if isinstance(data, dict) else None
        if isinstance(comment, str) and comment.strip():
            first = re.split(r"(?<=。)", comment.strip(), maxsplit=1)[0].strip()
            return strip_name_prefix(first, name) or None
        return None
    if name.endswith((".tex", ".sty", ".cls")):
        # TeX は "% …" の注釈。 先頭の "% !TEX …" (TeXShop の engine の指定) は説明でないので飛ばす
        # (呼び出し側が file ごとに説明を渡す包みを書いていた、 実測)
        for line in text.splitlines():
            s = line.strip()
            if not s:
                continue
            if not s.startswith("%"):
                break
            body = s.lstrip("%").strip()
            if not body or body.startswith("!TEX"):
                continue
            return strip_name_prefix(body, name) or None
        return None
    for i, line in enumerate(text.splitlines()):
        if i == 0 and line.startswith("#!"):
            continue
        s = line.strip()
        if not s:
            continue
        if s.startswith("#") or s.startswith("//"):
            # .sh 等 = "# …" / .mjs .js 等 = "// …" (2026-08-29 追加)
            return strip_name_prefix(s.lstrip("#/").strip(), name) or None
        break
    return None


def is_variant(name: str, conv_dir: Path) -> bool:
    return name.endswith(".ja.md") and (conv_dir / (name[: -len(".ja.md")] + ".md")).exists()


def tracked_files(root: Path):
    """git-tracked (cached / staged) file の絶対 path set。 git 不在 / 非 repo なら None (= disk fallback)。

    源を tracked に限る理由: (1) CI は committed checkout で --check を回すため、 disk 上の
    untracked file (= 並列 session の未 commit 作業・一時 file) を tree に載せると commit と
    CI で結果が割れる (2) 新 file は `git add` した瞬間に源へ入る = commit 単位で自己整合。"""
    import subprocess
    try:
        out = subprocess.check_output(
            ["git", "-C", str(root), "ls-files", "-z"], stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return None
    return {(root / p).resolve() for p in out.decode("utf-8", "replace").split("\0") if p}


def unregistered_sources(root: Path) -> list:
    """源の dir (conventions / hooks / scripts) で git に登録されていない (ignore もされていない) file。
    git add の前に --write すると、 その file は生成物から黙って落ちる。"""
    import subprocess
    try:
        out = subprocess.check_output(
            ["git", "-C", str(root), "ls-files", "-z", "--others", "--exclude-standard", "--",
             "conventions", "hooks", "scripts"], stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return []
    rows = []
    for rel in out.decode("utf-8", "replace").split("\0"):
        name = rel.rsplit("/", 1)[-1]
        if not rel or name in GENERATED_CONVENTIONS or name.startswith(".") or name.endswith(".pyc") or "__pycache__" in rel:
            continue
        rows.append(rel)
    return sorted(rows)


def _listed(path: Path, tracked) -> bool:
    return path.exists() and (tracked is None or path.resolve() in tracked)


def collect_conventions(root: Path, errors: list, tracked=None):
    """[(name, meta_or_None_for_variant)] を親→variant 隣接の名前順で返す。"""
    conv = root / "conventions"
    entries = []
    for p in sorted(conv.glob("*.md")):
        if p.name in GENERATED_CONVENTIONS or not _listed(p, tracked):
            continue
        if is_variant(p.name, conv):
            entries.append((p.name, None))
            continue
        meta = parse_doc_meta(p)
        if meta is None:
            errors.append(f"conventions/{p.name}: doc-meta frontmatter が無い (file 冒頭に <!-- doc-meta … --> を書く)")
            continue
        for key in ("when", "category", "summary"):
            if not meta.get(key):
                errors.append(f"conventions/{p.name}: doc-meta に {key}: が無い")
        if meta.get("category") and meta["category"] not in VALID_CATS:
            errors.append(f"conventions/{p.name}: category '{meta['category']}' は不正 (有効: {sorted(VALID_CATS)})")
        entries.append((p.name, meta))
    # 並び: variant は親の直後 (素の sort だと 'x.ja.md' < 'x.md' で variant が先に来るため)
    def sort_key(e):
        name = e[0]
        if e[1] is None and name.endswith(".ja.md"):
            return (name[: -len(".ja.md")] + ".md", 1)
        return (name, 0)
    entries.sort(key=sort_key)
    return entries


def collect_dir_files(root: Path, rel: str, errors: list, allow_dirs=(), tracked=None):
    """hooks/ scripts/ 等の [(name, desc)] (名前順) + 未知 subdir の検出。

    tracked が与えられた (= git repo) 場合は tracked file のみを源にし、 subdir 検出も
    tracked path から行う (= untracked な一時 dir / 並列 session 作業で error にしない)。"""
    d = root / rel
    files = []
    seen_dirs = set()
    for p in sorted(d.iterdir()):
        if p.name.startswith(".") or p.name == "__pycache__" or p.name.endswith(".pyc"):
            continue
        if p.name == "README.md":
            continue  # 本 script の生成物 (hooks/README.md, scripts/README.md) は源にしない
        if p.is_dir():
            if tracked is None:
                seen_dirs.add(p.name)
            continue
        if not _listed(p, tracked):
            continue
        desc = extract_header_desc(p)
        if not desc:
            errors.append(f"{rel}/{p.name}: header に説明 1 行目が無い (docstring / # comment / <!-- --> を冒頭に書く)")
            desc = ""
        files.append((p.name, desc))
    if tracked is not None:
        prefix = (root / rel).resolve()
        for t in tracked:
            try:
                sub = t.relative_to(prefix)
            except ValueError:
                continue
            if len(sub.parts) > 1:
                seen_dirs.add(sub.parts[0])
    for name in sorted(seen_dirs):
        if name in ("__pycache__",) or name.startswith("."):
            continue
        if name not in allow_dirs:
            errors.append(f"{rel}/{name}/: 未知の subdirectory (generate-tree.py の allow_dirs へ追加要否を判断)")
    return files, sorted(n for n in seen_dirs if n in allow_dirs)


# ---------------------------------------------------------------- renderers

def _tree_lines(entries, child_prefix="│   ", last_closes=True):
    lines = []
    width = min(max((len(n) for n, _ in entries), default=0), ALIGN_CAP)
    for i, (name, desc) in enumerate(entries):
        branch = "└──" if (last_closes and i == len(entries) - 1) else "├──"
        pad = " " * max(width - len(name), 1)
        lines.append(f"{child_prefix}{branch} {name}{pad}# {desc}")
    return lines


def render_tree_conventions(entries):
    items = []
    for name, meta in entries:
        if meta is None:
            parent = name[: -len(".ja.md")] + ".md"
            items.append((name, f"{parent} の日本語版"))
        else:
            items.append((name, meta["when"]))
    lines = ["├── conventions/          # ドメイン固有規約 (各行の説明 = doc-meta の when 〔いつ読むか〕。 用事から引く短い索引 = conventions/INDEX.md、 詳細 summary + カテゴリ index = conventions/README.md)"]
    lines += _tree_lines(items)
    return lines


def render_tree_hooks(files):
    return [
        "├── hooks/                # Claude Code hooks "
        f"({len(files)} file。 setup.sh が ~/.claude/hooks/ に symlink。 "
        "全列挙 + 説明 = hooks/README.md 〔生成物〕、 説明の源 = 各 file header 1 行目)",
    ]


def render_tree_scripts(files, subdirs):
    """CLAUDE.md の scripts/ 行。 subdir は SCRIPTS_SUBDIRS 由来なので、 足せば README と同時にここにも出る。"""
    subs = "".join(f" + {name}/ {len(sub_files)} {SCRIPTS_SUBDIRS[name]['unit']}"
                   for name, _, sub_files in subdirs)
    return [
        "├── scripts/              # 運用 script 群 "
        f"({len(files)} file{subs}。 "
        "全列挙 + 説明 = scripts/README.md 〔生成物〕、 説明の源 = 各 file header 1 行目)",
    ]


def render_dir_readme(title: str, rel: str, files, note: str, subdirs=()):
    """hooks/README.md / scripts/README.md — dir 全列挙 + 説明の生成物。

    subdirs = [(dir 名, 節 title, [(file 名, 説明)])] — 直下の file の後に 1 節ずつ並べる。"""
    lines = [
        "<!-- AUTO-GENERATED by scripts/generate-tree.py — 手編集禁止。",
        f"     源 = {rel}/ 各 file header の説明 1 行目。",
        "     再生成: python3 scripts/generate-tree.py --write / 同期検査: --check -->",
        "",
        f"# {rel}/ — {title}",
        "",
        note,
        "",
    ]
    for name, desc in files:
        lines.append(f"- **[{name}]({name})** — {desc}")
    for sub, sub_title, sub_files in subdirs:
        lines += ["", f"## {sub}/ — {sub_title}", ""]
        for name, desc in sub_files:
            lines.append(f"- **[{sub}/{name}]({sub}/{name})** — {desc}")
    return "\n".join(lines).rstrip() + "\n"


def render_enum(entries):
    links = []
    i = 0
    while i < len(entries):
        name, meta = entries[i]
        if meta is None:
            i += 1  # 孤立 variant (親 link に併記済みのはずだが防御)
            continue
        link = f"[{name}](conventions/{name})"
        if i + 1 < len(entries) and entries[i + 1][1] is None:
            va = entries[i + 1][0]
            link += f" (+ [ja](conventions/{va}))"
            i += 1
        links.append(link)
        i += 1
    return (
        "> ドメイン固有規約は `conventions/` に分離 (**全列挙** = `conventions/*.md` の全 file・名前順、 "
        "用事から引く索引 = [conventions/INDEX.md](conventions/INDEX.md)、 "
        "カテゴリ別 index = [conventions/README.md](conventions/README.md)。 本列挙・CLAUDE.md 構造 tree・README は "
        "`scripts/generate-tree.py` が各 file 冒頭の doc-meta frontmatter から自動生成 — 新規 file は doc-meta を書いて "
        "`--write` を回せば全生成物へ同時反映、 drift は CI / pre-commit の `--check` が検出。 "
        "`.ja.md` 翻訳 variant は親 entry に併記): " + ", ".join(links)
    )


def render_readme(entries):
    by_cat = {c: [] for c in VALID_CATS}
    variants = {}
    for i, (name, meta) in enumerate(entries):
        if meta is None:
            parent = name[: -len(".ja.md")] + ".md"
            variants[parent] = name
        else:
            by_cat[meta["category"]].append((name, meta))
    n_docs = sum(len(v) for v in by_cat.values())
    lines = [
        "<!-- AUTO-GENERATED by scripts/generate-tree.py — 手編集禁止。",
        "     源 = 各 conventions/*.md 冒頭の doc-meta frontmatter (when / category / summary)。",
        "     再生成: python3 scripts/generate-tree.py --write / 同期検査: --check -->",
        "",
        "# conventions/ — カテゴリ別 index",
        "",
        f"layer 1 (public) のドメイン固有規約 {n_docs} file をカテゴリ別に列挙する。"
        "用事から引く短い索引は [INDEX.md](INDEX.md)、"
        "全 file の名前順 1 行列挙は [CONVENTIONS.md](../CONVENTIONS.md) 冒頭、"
        "リポ全体の構造 tree は [CLAUDE.md](../CLAUDE.md) を参照。",
        "",
    ]
    for cat, title in CATEGORIES:
        docs = by_cat[cat]
        if not docs:
            continue
        lines.append(f"## {title} (`{cat}`)")
        lines.append("")
        for name, meta in docs:
            head = f"- **[{name}]({name})** — {meta['when']}"
            if name in variants:
                head += f" (+ 日本語版: [{variants[name]}]({variants[name]}))"
            lines.append(head)
            lines.append(f"  - {meta['summary']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


_OPEN, _CLOSE = "(〔「『[（", ")〕」』]）"
_SCENE_END = re.compile(r"(?:とき|時|前|瞬間|常時)$")
_TAIL_PAREN = re.compile(r"\s*\([^()]*\)$")


def split_scenes(when: str) -> list:
    """when を「いつ読むか」 の場面ごとに分ける。 括弧の中では切らない。

    区切り = ` + ` と、 場面の終わりの語 (とき・前・瞬間 …) の直後の ` / `・`・`。 後ろの 2 つは場面の中の
    並べ書き (「外部 service / アプリを…」) にも使われるので、 手前が場面の終わりの形のときだけ区切りと読む。"""
    parts, cur, depth, i = [], "", 0, 0
    while i < len(when):
        ch = when[i]
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            depth = max(0, depth - 1)
        if depth == 0:
            step = 0
            if when.startswith(" + ", i):
                step = 3
            elif _SCENE_END.search(_TAIL_PAREN.sub("", cur).rstrip()):
                step = 3 if when.startswith(" / ", i) else 1 if ch == "・" else 0
            if step:
                parts.append(cur.strip())
                cur, i = "", i + step
                continue
        cur += ch
        i += 1
    parts.append(cur.strip())
    return [p for p in parts if p]


def index_scene(when: str):
    """(最初の場面, ほかの場面が在るか)。 末尾の括弧書きが言い換え (= …) や anchor (#…) だけなら落とす。"""
    scenes = split_scenes(when)
    return re.sub(r"\s*\((?:=|#)[^()]*\)$", "", scenes[0]), len(scenes) > 1


def render_index(entries):
    """conventions/INDEX.md — 用事から規約を引く短い索引 (1 規約 1 行)。"""
    docs = [(name, meta) for name, meta in entries if meta is not None]
    lines = [
        "<!-- doc-meta",
        "when: 用事を始める前 (用事に合う規約があるかを引く)",
        "category: harness-core",
        "summary: 用事から引く短い索引 (scripts/generate-tree.py の生成物)",
        "-->",
        "# 用事から引く規約の索引",
        "",
        f"規約 {len(docs)} 本を 1 行ずつ、 file 名 — いつ読むか、 で並べる。 用事に合う行があれば、 その規約 (この file と同じ dir) を開いてから始める。",
        "行末の「ほか」 = 読む場面がほかにもある。 合う行が見当たらないときは、 全部の場面と要約を用事の語で引く: "
        "`grep -n '<用事の語>' README.md` (この file と同じ dir)。",
        f"規約が別の公開 repo の file (`../../{SIBLING_REPO}/<path>`) を指していたら、 隣に clone があればそれを、 "
        f"無ければ `{SIBLING_RAW}<path>` で原文を読む (読むだけなら clone は要らない)。",
        "この file は `scripts/generate-tree.py --write` が各規約の冒頭の `when` から作る (手で直さない)。",
        "",
    ]
    for cat, title in CATEGORIES:
        rows = [(name, meta) for name, meta in docs if meta["category"] == cat]
        if not rows:
            continue
        lines += [f"## {title}", ""]
        for name, meta in rows:
            scene, more = index_scene(meta["when"])
            # 数は出さない: 場面を足すたびに索引の行が変わり、 並列の session の差分が増える
            lines.append(f"- `{name}` — {scene}" + (" (ほか)" if more else ""))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# 生成ブロックの中の link は案内と数えない (案内の文は手で書く行に要る)
_AUTO_BLOCK = re.compile(r"<!-- AUTO-ENUM BEGIN.*?<!-- AUTO-ENUM END", re.S)


def reach_problems(root: Path, entries, index_text: str) -> list:
    """索引が 1 回で読めて、 入口から名指されているか。 破れを 1 行ずつ返す。"""
    problems = []
    size = len(index_text.encode("utf-8"))
    if size > INDEX_MAX_BYTES:
        problems.append(f"conventions/INDEX.md: {size} byte > {INDEX_MAX_BYTES} byte = 1 回で末尾まで読めない "
                        "(各規約の doc-meta の when の最初の場面を短くする)")
    for name, meta in entries:
        if meta is not None and len(index_scene(meta["when"])[0]) > INDEX_LINE_MAX_CHARS:
            problems.append(f"conventions/{name}: when の最初の場面が {INDEX_LINE_MAX_CHARS} 字を越える "
                            "(索引に載るのは最初の場面だけ = 短く言い、 残りは ` + ` で後ろに分ける)")
    for rel in ENTRY_FILES:
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: 入口の file が無い (generate-tree.py の ENTRY_FILES)")
        elif "conventions/INDEX.md" not in _AUTO_BLOCK.sub("", path.read_text(encoding="utf-8")):
            problems.append(f"{rel}: 入口なのに conventions/INDEX.md を名指していない = ここから来た人は規約に行き当たらない")
    return problems


def unguided_sibling_docs(root: Path) -> list:
    """隣の ai-collaboration の規約のうち、 本 repo の索引からの案内が無いもの (隣に clone が無ければ空)。"""
    guides = "\n".join(p.read_text(encoding="utf-8") for p in (root / "conventions").glob("*.md"))
    return [p.name for p in sorted((root.parent / SIBLING_REPO / "conventions").glob("*.md"))
            if f"{SIBLING_URL}conventions/{p.name}" not in guides]


# ---------------------------------------------------------------- splicing

def splice(text: str, begin_tag: str, end_tag: str, new_body_lines, label: str, errors: list):
    """text 内の begin/end marker 行の間を new_body_lines に置換。 marker 不在は error。"""
    lines = text.splitlines()
    b = e = None
    for i, l in enumerate(lines):
        s = l.strip()
        if s.startswith("> "):  # blockquote 内 marker (CONVENTIONS.md の列挙は blockquote 中にある)
            s = s[2:]
        if s.startswith(begin_tag):
            b = i
        elif s.startswith(end_tag):
            e = i
            break
    if b is None or e is None or e <= b:
        errors.append(f"{label}: marker {begin_tag} … {end_tag} が見つからない")
        return text
    return "\n".join(lines[: b + 1] + list(new_body_lines) + lines[e:]) + ("\n" if text.endswith("\n") else "")


def build_outputs(root: Path):
    """({path: new_text}, validation errors, 索引へ辿り着く道の破れ) を返す。"""
    errors = []
    tracked = tracked_files(root)
    conv_entries = collect_conventions(root, errors, tracked=tracked)
    hooks, _ = collect_dir_files(root, "hooks", errors, tracked=tracked)
    scripts, sub_names = collect_dir_files(root, "scripts", errors,
                                           allow_dirs=tuple(SCRIPTS_SUBDIRS), tracked=tracked)
    subdirs = [(n, SCRIPTS_SUBDIRS[n]["title"], collect_dir_files(root, f"scripts/{n}", errors, tracked=tracked)[0])
               for n in sub_names]
    if errors:
        return {}, errors, []  # 源が不正なら render しない (不正 category 等で render が壊れるため)

    outputs = {}
    claude_md = root / "CLAUDE.md"
    text = claude_md.read_text(encoding="utf-8")
    text = splice(text, "<!-- AUTO-TREE:conventions BEGIN", "<!-- AUTO-TREE:conventions END",
                  render_tree_conventions(conv_entries), "CLAUDE.md", errors)
    text = splice(text, "<!-- AUTO-TREE:hooks BEGIN", "<!-- AUTO-TREE:hooks END",
                  render_tree_hooks(hooks), "CLAUDE.md", errors)
    text = splice(text, "<!-- AUTO-TREE:scripts BEGIN", "<!-- AUTO-TREE:scripts END",
                  render_tree_scripts(scripts, subdirs), "CLAUDE.md", errors)
    outputs[claude_md] = text

    conv_md = root / "CONVENTIONS.md"
    text = splice(conv_md.read_text(encoding="utf-8"), "<!-- AUTO-ENUM BEGIN", "<!-- AUTO-ENUM END",
                  [render_enum(conv_entries)], "CONVENTIONS.md", errors)
    outputs[conv_md] = text

    outputs[root / "conventions" / "README.md"] = render_readme(conv_entries)
    index_text = render_index(conv_entries)
    outputs[root / "conventions" / "INDEX.md"] = index_text
    outputs[root / "hooks" / "README.md"] = render_dir_readme(
        "Claude Code hooks", "hooks", hooks,
        "setup.sh が `~/.claude/hooks/` に symlink する hook 群 (`*.sh` / `*.py` のみ install 対象、 "
        "本 README は対象外)。 リポ全体の構造 tree = [CLAUDE.md](../CLAUDE.md)。")
    outputs[root / "scripts" / "README.md"] = render_dir_readme(
        "運用 script 群", "scripts", scripts,
        "リポ全体の構造 tree = [CLAUDE.md](../CLAUDE.md)。", subdirs=subdirs)
    return outputs, errors, reach_problems(root, conv_entries, index_text)


# ---------------------------------------------------------------- modes

def run(root: Path, check: bool) -> int:
    outputs, errors, unreachable = build_outputs(root)
    unregistered = unregistered_sources(root)
    if unregistered:
        print("⚠️ git に登録されていない file は生成物に入らない: " + ", ".join(unregistered)
              + " (新しい file なら git add してから --write)")
    unguided = unguided_sibling_docs(root)
    if unguided:
        print(f"⚠️ {SIBLING_REPO} の規約に、 索引からの案内が無い: " + ", ".join(unguided)
              + " (conventions/ に案内の file を足す。 形 = conventions/value-defense.md)")
    if errors:
        print("❌ generate-tree.py: 源の validation error:")
        for e in errors:
            print(f"   - {e}")
        return 2
    drift = 0
    for path, new_text in outputs.items():
        rel = path.relative_to(root)
        old_text = path.read_text(encoding="utf-8") if path.exists() else ""
        if old_text == new_text:
            print(f"✅ {rel}: in sync")
            continue
        if check:
            drift += 1
            print(f"❌ {rel}: OUT OF SYNC (→ python3 scripts/generate-tree.py --write。 新しい file は先に git add)")
            diff = list(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(),
                                             str(rel), str(rel) + " (generated)", lineterm="", n=0))
            for l in diff[2:12]:
                print(f"     {l[:160]}")
            if len(diff) > 12:
                print(f"     … (+{len(diff) - 12} lines)")
        else:
            # newline="\n" 必須: 既定 (newline=None) は "\n" を os.linesep へ変換するため、
            # Windows で --write すると生成 3 file が丸ごと CRLF 化して全行 diff になる
            # (= 実測 850 行の phantom diff)。 open() 経由なのは Path.write_text の
            # newline 引数が 3.10+ のため。
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(new_text)
            print(f"📝 {rel}: regenerated")
    for line in unreachable:
        print(f"❌ {line}")
    return 1 if (check and (drift or unreachable)) else 0


def _tree_problems(root: Path, tree: str, tmp: Path):
    """tree ("index" / "HEAD") の中身を tmp に写し、 ずれている生成物の名と源の誤りの set を返す。"""
    import os
    import subprocess
    tmp.mkdir()
    if tree == "index":
        subprocess.run(["git", "-C", str(root), "checkout-index", "-a", "-f", f"--prefix={tmp}{os.sep}"], check=True, capture_output=True)
    else:
        tar = subprocess.run(["git", "-C", str(root), "archive", "HEAD"], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=tar, check=True, capture_output=True)
    outputs, errors, unreachable = build_outputs(tmp)
    bad = {str(p.relative_to(tmp)) for p, new in outputs.items()
           if (p.read_text(encoding="utf-8") if p.exists() else "") != new}
    return bad | {f"源の誤り: {e}" for e in errors} | {f"入口: {u}" for u in unreachable}


def check_staged(root: Path) -> int:
    import os
    import tempfile
    if os.environ.get("CLAUDE_GENERATED_DOCS_GUARD") == "0":
        return 0
    try:
        with tempfile.TemporaryDirectory() as td:
            now = _tree_problems(root, "index", Path(td) / "index")
            new = sorted(now - _tree_problems(root, "HEAD", Path(td) / "head")) if now else []
    except Exception as e:  # noqa: BLE001  (検査の故障で commit を止めない)
        print(f"generate-tree.py: staged の検査が走らなかった ({type(e).__name__}: {e})", file=sys.stderr)
        return 3
    if not now:
        return 0
    if not new:
        print("⚠️ 生成物は HEAD から既にずれている (この commit のせいではない): " + ", ".join(sorted(now)))
        return 0
    print("❌ GENERATED-DOCS: この commit は、 生成した索引を源とずらす (push すると CI が赤くなる): " + ", ".join(new))
    print("   → python3 scripts/generate-tree.py --write (新しい file は先に git add) を打ち、 上の file を同じ commit に入れる")
    print("   作業ツリーでは合っているのに出るなら、 並列の窓が add だけした file が索引に混ざっている = その commit を待って打ち直す。"
          " 待てないときだけ CLAUDE_GENERATED_DOCS_GUARD=0")
    return 1


def selftest() -> int:
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="gentree-selftest-"))
    ok = True

    def check(cond, label):
        nonlocal ok
        print(("  ✅ " if cond else "  ❌ ") + label)
        ok = ok and cond

    try:
        (tmp / "conventions").mkdir()
        (tmp / "hooks").mkdir()
        (tmp / "scripts" / "lib").mkdir(parents=True)
        (tmp / "conventions" / "alpha.md").write_text(
            "<!-- doc-meta\nwhen: alpha を使うとき\ncategory: infra\nsummary: alpha の規約\n-->\n# alpha\n", encoding="utf-8")
        (tmp / "conventions" / "beta.md").write_text(
            "<!-- doc-meta\nwhen: beta を書くとき\ncategory: paper\nsummary: beta の規約 (詳しめの説明)\n-->\n# beta\n", encoding="utf-8")
        (tmp / "conventions" / "beta.ja.md").write_text("# beta 日本語版\n", encoding="utf-8")
        (tmp / "hooks" / "h.sh").write_text("#!/bin/bash\n# h.sh — hook のテスト説明\n", encoding="utf-8")
        (tmp / "scripts" / "s.py").write_text('#!/usr/bin/env python3\n"""s.py — script のテスト説明"""\n', encoding="utf-8")
        (tmp / "scripts" / "lib" / "l.sh").write_text("#!/bin/bash\n# lib helper 説明\n", encoding="utf-8")
        # SCRIPTS_SUBDIRS に在る subdir は lib/ 以外も自動で並ぶ (= 一覧を 2 つ持たない)
        (tmp / "scripts" / "formcase").mkdir()
        (tmp / "scripts" / "formcase" / "m.py").write_text(
            '#!/usr/bin/env python3\n"""m.py — package module の説明"""\n', encoding="utf-8")
        (tmp / "CLAUDE.md").write_text("\n".join([
            "# fixture", "```",
            "<!-- AUTO-TREE:conventions BEGIN -->", "<!-- AUTO-TREE:conventions END -->",
            "<!-- AUTO-TREE:hooks BEGIN -->", "<!-- AUTO-TREE:hooks END -->",
            "├── hammerspoon/   # manual block",
            "<!-- AUTO-TREE:scripts BEGIN -->", "<!-- AUTO-TREE:scripts END -->",
            "```", "",
        ]), encoding="utf-8")
        (tmp / "CONVENTIONS.md").write_text("\n".join([
            "# 規約", "用事の前に conventions/INDEX.md を引く", "<!-- AUTO-ENUM BEGIN -->", "<!-- AUTO-ENUM END -->", "本文", "",
        ]), encoding="utf-8")
        for rel in ENTRY_FILES[1:]:
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text("用事の前に <base>/claude-config/conventions/INDEX.md を引く\n", encoding="utf-8")

        # 0) 隣の repo の規約に案内が在るか (隣の clone は root の親の dir に在る)
        pair = tmp / "pair"
        for rel, body in (("cc/conventions/a.md", f"正本 = {SIBLING_URL}conventions/a.md"),
                          (f"{SIBLING_REPO}/conventions/a.md", "x"), (f"{SIBLING_REPO}/conventions/b.md", "x")):
            (pair / rel).parent.mkdir(parents=True, exist_ok=True)
            (pair / rel).write_text(body + "\n", encoding="utf-8")
        check(unguided_sibling_docs(pair / "cc") == ["b.md"], "隣の repo の規約のうち、 案内の無いものだけを出す")
        shutil.rmtree(pair / SIBLING_REPO)
        check(unguided_sibling_docs(pair / "cc") == [], "隣に clone が無ければ何も言わない")
        shutil.rmtree(pair)

        # 1) write → 内容検証
        rc = run(tmp, check=False)
        check(rc == 0, "write が exit 0")
        claude = (tmp / "CLAUDE.md").read_text(encoding="utf-8")
        check("alpha.md" in claude and "# alpha を使うとき" in claude, "tree に conventions when (trigger)")
        check("alpha の規約" not in claude, "tree に summary は出ない (auto-load 税 縮退)")
        check("beta.ja.md" in claude and "beta.md の日本語版" in claude, "tree に variant 行 (親の直後)")
        check(claude.index("beta.md ") < claude.index("beta.ja.md"), "variant が親の後")
        check("hook のテスト説明" not in claude and "1 file" in claude, "tree の hooks は件数 + pointer のみ")
        check("script のテスト説明" not in claude, "tree の scripts も per-file 行なし")
        check("lib/ 1 helper" in claude and "formcase/ 1 module" in claude,
              "tree の scripts 行が subdir を名指し (README と同じ SCRIPTS_SUBDIRS 由来)")
        check("hammerspoon/   # manual block" in claude, "手動 block は不変")
        hooks_readme = (tmp / "hooks" / "README.md").read_text(encoding="utf-8")
        check("AUTO-GENERATED" in hooks_readme and "hook のテスト説明" in hooks_readme, "hooks/README.md に hook desc")
        scripts_readme = (tmp / "scripts" / "README.md").read_text(encoding="utf-8")
        check("script のテスト説明" in scripts_readme and "lib helper 説明" in scripts_readme,
              "scripts/README.md に scripts + lib desc")
        check("package module の説明" in scripts_readme and "[formcase/m.py](formcase/m.py)" in scripts_readme,
              "scripts/README.md に lib/ 以外の subdir も並ぶ (SCRIPTS_SUBDIRS 1 本で決まる)")
        enum = (tmp / "CONVENTIONS.md").read_text(encoding="utf-8")
        check("[beta.md](conventions/beta.md) (+ [ja](conventions/beta.ja.md))" in enum, "enum の variant 併記")
        readme = (tmp / "conventions" / "README.md").read_text(encoding="utf-8")
        check("AUTO-GENERATED" in readme and "alpha を使うとき" in readme, "README に when")
        check("エンジニアリング一般" in readme and "論文・発表・研究文書" in readme, "README にカテゴリ見出し")

        # 1b) 索引: 1 規約 1 行、 最初の場面だけ、 翻訳 variant は載せない
        index = tmp / "conventions" / "INDEX.md"
        text = index.read_text(encoding="utf-8")
        check(re.findall(r"^- `([^`]+)`", text, re.M) == ["beta.md", "alpha.md"], "索引に全規約が 1 行ずつ (variant は無し)")
        check(split_scenes("remote (WiFi ADB + CDP) を使うとき + 直すとき") == ["remote (WiFi ADB + CDP) を使うとき", "直すとき"],
              "括弧の中の + では切らない")
        check(split_scenes("外部 service / アプリを操作するとき") == ["外部 service / アプリを操作するとき"],
              "場面の中の並べ書きの / では切らない")
        check(split_scenes("甲を組むとき / 乙を読むとき・丙の前") == ["甲を組むとき", "乙を読むとき", "丙の前"],
              "場面の終わりの直後の / と ・ では切る")
        check(index_scene("甲の前 (= 乙の瞬間) + 丙") == ("甲の前", True) and index_scene("甲 (乙) のとき (#x)") == ("甲 (乙) のとき", False),
              "言い換えと anchor の括弧だけを落とし、 ほかの場面が在るかを出す")

        # 1c) 索引へ辿り着く道の破れは --check が止める (壊す前は通ることも見る)
        check(run(tmp, check=True) == 0, "壊す前の --check は exit 0")
        index.write_text("\n".join(l for l in text.splitlines() if "alpha.md" not in l) + "\n", encoding="utf-8")
        check(run(tmp, check=True) == 1, "索引から 1 規約が漏れたら exit 1")
        run(tmp, check=False)
        for rel in ENTRY_FILES:
            keep = (tmp / rel).read_text(encoding="utf-8")
            (tmp / rel).write_text(keep.replace("conventions/INDEX.md を引く", "conventions/ を見る"), encoding="utf-8")
            check(run(tmp, check=True) == 1, f"入口 {rel} の行が欠けたら exit 1")
            (tmp / rel).write_text(keep, encoding="utf-8")
        alpha = tmp / "conventions" / "alpha.md"
        keep = alpha.read_text(encoding="utf-8")
        alpha.write_text(keep.replace("alpha を使うとき", "あ" * INDEX_LINE_MAX_CHARS + "のとき"), encoding="utf-8")
        run(tmp, check=False)
        check(run(tmp, check=True) == 1, "最初の場面が長すぎたら、 書き直した後でも exit 1")
        alpha.write_text(keep, encoding="utf-8")
        body = "<!-- doc-meta\nwhen: " + "い" * (INDEX_LINE_MAX_CHARS - 2) + "とき\ncategory: infra\nsummary: s\n-->\n"
        many = [tmp / "conventions" / f"many-{i:03d}.md" for i in range(INDEX_MAX_BYTES // INDEX_LINE_MAX_CHARS)]
        for path in many:
            path.write_text(body, encoding="utf-8")
        run(tmp, check=False)
        check(run(tmp, check=True) == 1, "索引が 1 回で読める大きさを越えたら、 書き直した後でも exit 1")
        for path in many:
            path.unlink()
        run(tmp, check=False)

        # 2) idempotent: 直後の check が clean
        check(run(tmp, check=True) == 0, "write 直後の --check が exit 0 (idempotent)")

        # 3) drift 検出
        claude = (tmp / "CLAUDE.md").read_text(encoding="utf-8")
        (tmp / "CLAUDE.md").write_text(claude.replace("# alpha を使うとき", "# 手で書き換えた"), encoding="utf-8")
        check(run(tmp, check=True) == 1, "手編集 drift を --check が exit 1")
        run(tmp, check=False)

        # 4) 新規 conventions file の doc-meta 欠落 → exit 2
        (tmp / "conventions" / "gamma.md").write_text("# gamma (frontmatter なし)\n", encoding="utf-8")
        check(run(tmp, check=True) == 2, "doc-meta 欠落を --check が exit 2")
        (tmp / "conventions" / "gamma.md").write_text(
            "<!-- doc-meta\nwhen: x\ncategory: 不正カテゴリ\nsummary: y\n-->\n# gamma\n", encoding="utf-8")
        check(run(tmp, check=True) == 2, "不正 category を --check が exit 2")
        (tmp / "conventions" / "gamma.md").unlink()

        # 5) 新規 script の header 説明欠落 → exit 2 / 追加 → drift 検出
        (tmp / "scripts" / "naked.sh").write_text("#!/bin/bash\necho hi\n", encoding="utf-8")
        check(run(tmp, check=True) == 2, "header 説明の無い script を --check が exit 2")
        (tmp / "scripts" / "naked.sh").write_text("#!/bin/bash\n# naked.sh — 新 script\necho hi\n", encoding="utf-8")
        check(run(tmp, check=True) == 1, "新 script 追加 (tree 未反映) を --check が exit 1")
        run(tmp, check=False)
        check(run(tmp, check=True) == 0, "--write 後は clean")

        # 5b) .mjs の // header 説明も抽出される (2026-08-29)
        (tmp / "scripts" / "m.mjs").write_text(
            "#!/usr/bin/env node\n// m.mjs — mjs header 説明\n", encoding="utf-8")
        check(run(tmp, check=True) == 1, ".mjs (// header) は説明欠落 exit 2 でなく drift exit 1")
        run(tmp, check=False)
        check(run(tmp, check=True) == 0, ".mjs 反映後は clean")
        check("mjs header 説明" in (tmp / "scripts" / "README.md").read_text(encoding="utf-8"),
              ".mjs の // 説明が scripts/README.md に載る")

        # 6) 未知 subdir → exit 2
        (tmp / "scripts" / "mystery").mkdir()
        check(run(tmp, check=True) == 2, "scripts/ 未知 subdir を --check が exit 2")
        (tmp / "scripts" / "mystery").rmdir()

        # 7) git repo では tracked file のみが源 (untracked = 並列 session 作業を拾わない)
        import subprocess
        git_ok = True
        try:
            env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                   "GIT_COMMITTER_EMAIL": "t@t", "HOME": str(tmp), "PATH": __import__("os").environ["PATH"]}
            for cmd in (["git", "init", "-q"], ["git", "add", "-A"],
                        ["git", "commit", "-qm", "fixture"]):
                subprocess.run(cmd, cwd=tmp, check=True, env=env, capture_output=True)
        except Exception:
            git_ok = False
        if git_ok:
            (tmp / "scripts" / "untracked.sh").write_text("#!/bin/bash\necho no header\n", encoding="utf-8")
            (tmp / "scripts" / "junk-dir").mkdir()
            check(run(tmp, check=True) == 0, "untracked file / dir は源に入らない (--check clean のまま)")
            check(unregistered_sources(tmp) == ["scripts/untracked.sh"],
                  "登録していない file を 1 行で出す (git add を忘れた新しい file)")
            subprocess.run(["git", "add", "scripts/untracked.sh"], cwd=tmp, check=True, env=env, capture_output=True)
            check(unregistered_sources(tmp) == [], "git add した後は出ない")
            check(run(tmp, check=True) == 2, "git add した瞬間に源へ入る (header 説明無し → exit 2)")

            # 8) --check-staged = これから入る中身 (index) だけを見る
            def git(*a):
                subprocess.run(["git", *a], cwd=tmp, check=True, env=env, capture_output=True)
            check(check_staged(tmp) == 1, "--check-staged: 説明の無い script を足す commit を exit 1")
            (tmp / "scripts" / "untracked.sh").write_text("#!/bin/bash\n# untracked.sh — 後から足した説明\necho x\n", encoding="utf-8")
            check(check_staged(tmp) == 1, "--check-staged: 作業ツリーだけ直しても、 stage していなければ exit 1")
            git("add", "scripts/untracked.sh")
            check(check_staged(tmp) == 1, "--check-staged: 索引を作り直していない commit を exit 1")
            run(tmp, check=False)
            check(check_staged(tmp) == 1, "--check-staged: 作り直した索引を stage し忘れても exit 1")
            git("commit", "-qm", "drift")
            (tmp / "CONVENTIONS.md").write_text((tmp / "CONVENTIONS.md").read_text(encoding="utf-8") + "\n余談\n", encoding="utf-8")
            git("add", "CONVENTIONS.md")
            check(check_staged(tmp) == 0, "--check-staged: HEAD から既にずれていれば、 後の commit は止めない")
            git("add", "-A")
            check(check_staged(tmp) == 0, "--check-staged: 作り直した索引を入れた commit は通る")
        else:
            print("  (skip: git が使えない環境のため tracked-source check を省略)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("selftest:", "ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    _force_utf8_stdio()
    args = sys.argv[1:]
    root = Path(__file__).resolve().parent.parent
    if args == ["--write"]:
        sys.exit(run(root, check=False))
    if args == ["--check"]:
        sys.exit(run(root, check=True))
    if args == ["--check-staged"]:
        sys.exit(check_staged(root))
    if args == ["--selftest"]:
        sys.exit(selftest())
    print(__doc__.split("Usage:")[1] if "Usage:" in (__doc__ or "") else "usage: --write | --check | --check-staged | --selftest")
    sys.exit(64)


if __name__ == "__main__":
    main()
