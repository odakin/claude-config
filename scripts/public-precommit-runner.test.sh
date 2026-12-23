#!/usr/bin/env bash
# public-precommit-runner.test.sh — self-tests for the file-body pre-commit gate
#
# 設計動機: 2026-06-29 arxiv-digest archive 8 file が public-precommit-runner.sh
#   Tier B の substring FP で commit block。 word-boundary 化 (ASCII -wF / 非
#   ASCII -F) の root 修復に伴い、 (a) 既存 真陽性が hit し続ける + (b) 短 ASCII
#   term の embed FP が PASS する + (c) 非 ASCII term の substring 検出が
#   維持される、 の 3 invariant を test fixture で固定。
#
# 設計: runner を fresh temp git repo + mock personal layer で起動、 staged
#   file が leak token を含むかで exit code を確認。 layer 1 (claude-config
#   public) に置くので mock literal は claude-config/scripts/commit-msg-leak-
#   guard-runner.test.sh と同じ命名規約 (= MOCK_SECRET_TERM_ALPHA / NXYZ /
#   モック秘語) を使い、 layer 3 実 sensitive-terms.txt を絶対 embed しない
#   (= 2026-05-26 self-leak RCA、 hook-authoring.md#shared-matcher-mock-pattern)。
#
# 実行: bash public-precommit-runner.test.sh
#       全 pass で exit 0、 fail があれば exit 1

set -uo pipefail

RUNNER="$(cd "$(dirname "$0")" && pwd)/public-precommit-runner.sh"  # 絶対化: test は mock repo へ cd するため相対 path は壊れる (2026-07-10 fix)
[ -x "$RUNNER" ] || { echo "ERROR: $RUNNER not executable"; exit 1; }

PASS=0
FAIL=0
FAILED_CASES=""
unset CLAUDE_CODE_SESSION_ID CLAUDE_CARRYOVER_TRANSCRIPT CLAUDE_CARRYOVER_GUARD

TMPDIR_TEST="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_TEST"' EXIT
# 止めた文字列の控え (leak-guard-consent.py note-block) を、 この機械の本物の置き場でなく一時 dir に書かせる
export LEAK_GUARD_STATE_DIR="$TMPDIR_TEST/consent-state"

# ====================================================================
# Mock personal layer setup
# ====================================================================
MOCK_LAYER="$TMPDIR_TEST/mock-personal-layer"
mkdir -p "$MOCK_LAYER"
touch "$MOCK_LAYER/.claude-personal-layer"
echo "# mock personal layer" > "$MOCK_LAYER/CLAUDE.md"

# repos.md (Tier B 軸とは無関係だが find_personal_layer 側で必要に応じ参照)
cat > "$MOCK_LAYER/repos.md" << 'REPOS_EOF'
| repo | desc | visibility |
|---|---|---|
| `mockpriv-foo/` | mock private repo | private |
| `odakin-prefs/` | allowlisted (例外 list) | private |
| `email-office/` | allowlisted (例外 list) | private |
| `health/` | allowlisted (例外 list) | private |
| `agent-board/` | allowlisted (例外 list) | private |
| `space-rock-diner/` | allowlisted (例外 list) | private |
| `article-audits/` | allowlisted (例外 list) | private |
REPOS_EOF
# ↑ 例外 list の名前も「非公開」として並べる。並べないと allowlist の test は
#   allowlist を外しても通ってしまう (= 2026-09-14 に実測、それまでの allowlist test は飾りだった)

# sensitive-terms.txt: ASCII (long + short) + 非 ASCII の三種
cat > "$MOCK_LAYER/sensitive-terms.txt" << 'TERMS_EOF'
MOCK_SECRET_TERM_ALPHA
NXYZ
モック秘語
TERMS_EOF

export CLAUDE_PERSONAL_LAYER="$MOCK_LAYER"

# ====================================================================
# Mock public repo (= .claude/public-repo.marker + staged file)
# ====================================================================
MOCK_REPO="$TMPDIR_TEST/mock-public-repo"
mkdir -p "$MOCK_REPO/.claude"
cat > "$MOCK_REPO/.claude/public-repo.marker" << 'MARKER_EOF'
# claude-public-repo-marker (mock)
MARKER_EOF

(
  cd "$MOCK_REPO"
  git init -q -b main
  git config user.email "noreply@github.com"
  git config user.name "test"
  echo "init" > .gitignore
  git add .gitignore .claude/public-repo.marker
  git commit -q -m "init"
) || { echo "ERROR: mock repo init failed"; exit 1; }

# ====================================================================
# Helpers
# ====================================================================
# expect_block <name> <file_content>: file を staged して runner が exit=1
expect_block() {
  local name="$1" content="$2"
  local fname stdout_out exit_code
  fname="testfile-$RANDOM.txt"
  printf '%s' "$content" > "$MOCK_REPO/$fname"
  (
    cd "$MOCK_REPO"
    git add "$fname" 2>/dev/null
    "$RUNNER" >/dev/null 2>&1
    echo "$?"
    git reset HEAD "$fname" >/dev/null 2>&1
    rm -f "$fname"
  ) > "$TMPDIR_TEST/_rc.txt"
  exit_code="$(cat "$TMPDIR_TEST/_rc.txt")"
  if [ "$exit_code" != "1" ]; then
    FAIL=$((FAIL+1))
    FAILED_CASES="${FAILED_CASES}  [exit!=1] $name (exit=$exit_code)\n"
    return
  fi
  PASS=$((PASS+1))
}

# expect_pass <name> <file_content>: file を staged して runner が exit=0
expect_pass() {
  local name="$1" content="$2"
  local fname exit_code
  fname="testfile-$RANDOM.txt"
  printf '%s' "$content" > "$MOCK_REPO/$fname"
  (
    cd "$MOCK_REPO"
    git add "$fname" 2>/dev/null
    "$RUNNER" >/dev/null 2>&1
    echo "$?"
    git reset HEAD "$fname" >/dev/null 2>&1
    rm -f "$fname"
  ) > "$TMPDIR_TEST/_rc.txt"
  exit_code="$(cat "$TMPDIR_TEST/_rc.txt")"
  if [ "$exit_code" != "0" ]; then
    FAIL=$((FAIL+1))
    FAILED_CASES="${FAILED_CASES}  [exit!=0] $name (exit=$exit_code)\n"
    return
  fi
  PASS=$((PASS+1))
}

# ====================================================================
# Tier B BLOCK cases (真陽性 = word-boundary 化後も検出)
# ====================================================================
expect_block "block-long-ascii-as-word" \
  "config: MOCK_SECRET_TERM_ALPHA = abc"

# ====================================================================
# Tier A: home 直下の絶対 path (macOS/Linux + Windows)
# 実測: Windows 形 (`C:\Users\<name>`) が抜けていて、 別マシンで書かれた
# build spec の中の username が public repo に残っていた
# ====================================================================
# ⚠️ fixture の path を literal で書かない (= この test file 自身が Tier A で落ちる、
# docs/convention-design-principles.md#detector-fires-on-its-own-signal)。 実行時に組み立てる
A_UNIX="$(printf '/%s/someone/proj' Users)"
A_WIN_BS="$(printf 'C:\\%s\\Someone\\proj' Users)"
A_WIN_SL="$(printf 'D:/%s/Someone/proj' Users)"
# retina asset の file 名は email ではない (実測: vendored な UI asset で大量に発火した)
expect_pass "pass-retina-asset-name" \
  "icon: TrackCurvesButtonDisabled@2x.png"
# ⚠️ fixture の address も literal で書かない (= この test file 自身が Tier A で落ちる)
REAL_MAIL="$(printf 'someone@%s.example.jp' somewhere)"
expect_block "block-real-email-still" "contact: $REAL_MAIL"

expect_block "block-abs-path-unix"              "p = '$A_UNIX'"
expect_block "block-abs-path-windows-backslash" "p = r'$A_WIN_BS'"
expect_block "block-abs-path-windows-slash"     "p = \"$A_WIN_SL\""
expect_pass "pass-users-without-drive" \
  "docs: see the Users section of the manual"

expect_block "block-short-ascii-as-word" \
  "ship NXYZ milestone"

expect_block "block-nonascii-substring" \
  "ここにモック秘語が含まれる"

expect_block "block-nonascii-embed-in-cjk" \
  "プレフィックスモック秘語サフィックス"

# ====================================================================
# Tier B PASS cases (FP class = word-boundary 化で suppress されるべき)
# ====================================================================
# 短 ASCII term の substring embed (= arxiv-digest FP class の構造的代表)
expect_pass "pass-short-ascii-embed-prefix" \
  "audit XNXYZ component"

expect_pass "pass-short-ascii-embed-suffix" \
  "audit NXYZX component"

expect_pass "pass-short-ascii-embed-both" \
  "audit XNXYZX component"

expect_pass "pass-short-ascii-embed-alnum" \
  "audit NXYZ123 component"

expect_pass "pass-short-ascii-embed-underscore" \
  "audit NXYZ_FOO component"

# 長 ASCII term の substring embed
expect_pass "pass-long-ascii-embed" \
  "var XMOCK_SECRET_TERM_ALPHAX = 1"

# clean (= leak なし)
expect_pass "pass-clean" \
  "just some normal text"

# Tier A email: RFC 2606 予約 doc 用 domain は allowlist (2026-08-28、 selftest
# fixture の alt@example.com が block された FP を契機に追加)
expect_pass "pass-email-example-domain" \
  "fixture user = alt@example.com / cli-base@example.org"

# 実 domain の email は引き続き block (= allowlist 拡張の regression 逆側)。
# ⚠️ literal を source に書くと本 repo の pre-commit scan 自身に block される
# (実測) ので shell 連結で組む (= shared-matcher-mock-pattern と同じ理屈)
expect_block "block-email-real-domain" \
  "contact someone@gm""ail.com for details"

# ssh remote の user 部 (git@<host>:owner/repo) は email でない = allowlist (2026-09-12、
# CI 検出器の selftest fixture の ssh URL が block された FP を契機に追加)。 literal は
# 旧 allowlist の runner に block されるので連結で組む
expect_pass "pass-ssh-remote-user" \
  "origin = git""@github.com:o/a.git / git""@gitlab.com:o/b.git / git""@bitbucket.org:o/c.git"

# 同じ git@ でも code host 以外の domain は block のまま (= allowlist 拡張の regression 逆側)
expect_block "block-git-at-other-domain" \
  "mail git""@gm""ail.com please"

# --------------------------------------------------------------------
# Tier C: file 本文の非例外 private repo 名 (2026-09-12 追加)
# 2026-09-12 まで repo 名を見るのは commit message 側だけで、 本文に書いた名前は
# 素通りしていた (実害あり = 公開 repo の SESSION.md へ push)。 mock repos.md の
# `mockpriv-foo` を使う (= 実 private repo 名を test file に literal で書かない、
# CLAUDE.md §Test file の private repo 名 literal 禁止)。
# --------------------------------------------------------------------
expect_block "block-tier-c-private-repo-name-in-body" \
  "2026-09-12 mockpriv-foo で踏んだ罠を層1 に上げた"

expect_block "block-tier-c-claude-path" \
  "cd ~/Claude/mockpriv-foo/ && make"

# word boundary: 名前の一部として現れるだけなら block しない (= FP 側の固定)
expect_pass "pass-tier-c-substring-not-word" \
  "mockpriv-foobar is a different token"

# 例外 list の repo 名は本文に書いてよい (= allowlist が body 側でも効く)
expect_pass "pass-tier-c-allowlisted-repo-name" \
  "詳細は odakin-prefs の該当 doc を参照 (email-office も同様)"

# 2026-09-12 追加の 2 名。health は普通の英単語としての出現が block されないこと、
# agent-board は layer-1 script の identity として書けることを固定する
# (= 追加理由は CLAUDE.md §例外 list の該当行。list を縮めたらここが落ちる)。
expect_pass "pass-tier-c-allowlist-health-as-english" \
  "run a health check on every repo and observe its health"
expect_pass "pass-tier-c-allowlist-agent-board" \
  "Discord to agent-board bridge engine"

# 2026-09-14 追加。企画リポと同名の公開 org / サイト URL を公開サイト側に書けることを固定する
expect_pass "pass-tier-c-allowlist-space-rock-diner" \
  "moved to https://space-rock-diner.pages.dev/ from space-rock-diner.github.io"

# 2026-09-15 追加。 公開 mirror (<源>-public) が自分の源の repo 名を書けることを固定する
expect_pass "pass-tier-c-allowlist-article-audits" \
  "Source of truth: ~/Claude/article-audits/ (private), this is its public mirror"

# --------------------------------------------------------------------
# 壊れた text の gate (2026-09-22 追加): 一括置換の old が空になって同じ行が全文字の間に入った形を止める。
# 述語と閾値の SoT = check-degenerate-text.py docstring。 ここは配線の固定 = 閾値超で止まる / 閾値未満は通る /
# escape hatch で通る (= 止めたのがこの gate だという証拠。 「止まった」 だけでは別の gate かもしれない)。
# --------------------------------------------------------------------
DGT_LINE="repeated content line for the degenerate text gate fixture 0123456789"
expect_block "block-degenerate-text-repeated-line" \
  "$(for _ in $(seq 1 250); do printf '%s\n' "$DGT_LINE"; done)"
expect_pass "pass-degenerate-text-under-threshold" \
  "$(for _ in $(seq 1 150); do printf '%s\n' "$DGT_LINE"; done)"
CLAUDE_DEGENERATE_TEXT_GUARD=0 expect_pass "pass-degenerate-text-escape-hatch-proves-which-gate" \
  "$(for _ in $(seq 1 250); do printf '%s\n' "$DGT_LINE"; done)"

# --------------------------------------------------------------------
# SESSION.md の形の gate (2026-09-28 追加): 日付を見出しにした節 (= 変更履歴の形) を SESSION.md に足す commit を止める。
# 述語と閾値の SoT = check-session-shape.py docstring。 ここは配線の固定 = 止まる / 案件の pointer 行は通る /
# escape hatch で通る (= 止めたのがこの gate だという証拠)。 file 名が SESSION.md のときだけ効くので専用 helper で stage する。
# --------------------------------------------------------------------
expect_named() { # <name> <expected exit> <file name> <content>
  local name="$1" want="$2" fname="$3" content="$4" exit_code
  printf '%s' "$content" > "$MOCK_REPO/$fname"
  (
    cd "$MOCK_REPO"
    git add "$fname" 2>/dev/null
    "$RUNNER" >/dev/null 2>&1
    echo "$?"
    git reset HEAD "$fname" >/dev/null 2>&1
    rm -f "$fname"
  ) > "$TMPDIR_TEST/_rc.txt"
  exit_code="$(cat "$TMPDIR_TEST/_rc.txt")"
  if [ "$exit_code" != "$want" ]; then
    FAIL=$((FAIL+1))
    FAILED_CASES="${FAILED_CASES}  [exit!=$want] $name (exit=$exit_code)\n"
    return
  fi
  PASS=$((PASS+1))
}
expect_named "block-session-shape-dated-heading" 1 "SESSION.md" \
  "$(printf '# SESSION\n\n## 2026-09-28 — what was done\n\n- done\n')"
expect_named "pass-session-shape-pointer-line" 0 "SESSION.md" \
  "$(printf '# SESSION\n\n- case A — next = X -> [design](DESIGN.md)\n')"
CLAUDE_SESSION_SHAPE_GUARD=0 expect_named "pass-session-shape-escape-hatch-proves-which-gate" 0 "SESSION.md" \
  "$(printf '# SESSION\n\n## 2026-09-28 — what was done\n')"

# --------------------------------------------------------------------
# 変数の直後の全角文字の gate (check-unbraced-multibyte-var.py): shell script に「$name + 読点」 を足す commit を止める。
# 述語の SoT = check-unbraced-multibyte-var.py docstring。 ここは配線の固定 = 止まる / ${name} + 読点 は通る /
# escape hatch で通る (= 止めたのがこの gate だという証拠)。 対象は shell script だけなので .sh の名前で stage する。
# fixture の全角文字は printf の 8 進で書く (この file 自体が gate に当たらないように)。
# --------------------------------------------------------------------
UMV_BAD="$(printf 'echo "$name\343\200\201"\n')"
UMV_OK="$(printf 'echo "${name}\343\200\201"\n')"
expect_named "block-unbraced-multibyte-var" 1 "run.sh" "$UMV_BAD"
expect_named "pass-unbraced-multibyte-var-braced" 0 "run.sh" "$UMV_OK"
CLAUDE_UNBRACED_MB_VAR_GUARD=0 expect_named "pass-unbraced-multibyte-var-escape-hatch-proves-which-gate" 0 "run.sh" "$UMV_BAD"

# --------------------------------------------------------------------
# pipefail の grep -q の gate (check-pipefail-grep-q.py): pipefail の shell script に「変数を printf で grep -q に流す」 行を
# 足す commit を止める。 述語の SoT = check-pipefail-grep-q.py docstring。 ここは配線の固定 = 止まる / here-string は通る /
# escape hatch で通る (= 止めたのがこの gate だという証拠)。 fixture は単一引用符の中に書く (この file 自体が gate に当たらないように)。
# --------------------------------------------------------------------
PGQ_BAD="$(printf '%s\n' '#!/usr/bin/env bash' 'set -o pipefail' 'printf "%s" "$x" | grep -q y')"
PGQ_OK="$(printf '%s\n' '#!/usr/bin/env bash' 'set -o pipefail' 'grep -q y <<< "$x"')"
expect_named "block-pipefail-grep-q" 1 "run.sh" "$PGQ_BAD"
expect_named "pass-pipefail-grep-q-here-string" 0 "run.sh" "$PGQ_OK"
CLAUDE_PIPEFAIL_GREP_Q_GUARD=0 expect_named "pass-pipefail-grep-q-escape-hatch-proves-which-gate" 0 "run.sh" "$PGQ_BAD"

# --------------------------------------------------------------------
# 時間切れの git の警告 (check-timed-git-kill.py): lock を取る git を時間切れつきの subprocess.run で呼ぶ Python を足すと、
# 警告の見出しを出して通る (exit 0 = 止めない)。 述語の SoT = check-timed-git-kill.py docstring。
# --------------------------------------------------------------------
TGK_PY="$(printf '%s\n' 'import subprocess' 'subprocess.run(["git", "merge", "--ff-only", "@{u}"], capture_output=True, timeout=10)')"
printf '%s' "$TGK_PY" > "$MOCK_REPO/tool.py"
tgk_rc="$(cd "$MOCK_REPO" && git add tool.py 2>/dev/null && "$RUNNER" >/dev/null 2>"$TMPDIR_TEST/_tgk.err"; echo "$?")"
(cd "$MOCK_REPO" && git reset HEAD tool.py >/dev/null 2>&1; rm -f tool.py)
if [ "$tgk_rc" = "0" ] && grep -q 'check-timed-git-kill: 警告' "$TMPDIR_TEST/_tgk.err"; then
  PASS=$((PASS+1))
else
  FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  warn-timed-git-kill (exit=$tgk_rc)\n"
fi

# --------------------------------------------------------------------
# 学生の識別子の gate (check-student-identifiers.py): この test だけの架空の一覧を env で渡し、 学生の姓を含む新しい path と、
# 氏名・学籍番号を足した行を止める / 識別子の無い file は通る / escape hatch で通る (= 止めたのがこの gate だという証拠)。
# 述語の SoT = check-student-identifiers.py docstring。 学籍番号の形の値は実行時に組み立てる (この file 自体が gate に当たらないように)。
# --------------------------------------------------------------------
SID_LIST="$TMPDIR_TEST/student-identity.json"
cat > "$SID_LIST" <<'SID_EOF'
{"schema": 1, "full_names_cjk": ["仮野 名子"], "full_names_latin": [["karino", "nako"]],
 "surnames_latin": ["karino"], "surnames_cjk": ["仮野"]}
SID_EOF
SID_PAT="$TMPDIR_TEST/pii-patterns.txt"
printf '%s\n' '(?i)(?<![0-9a-z])[a-z][0-9]{2}[a-z][0-9]{3,4}(?![0-9a-z])' > "$SID_PAT"
SID_ID="$(printf 'A%02dX%s' 12 3456)"
CLAUDE_STUDENT_IDENTITY="$SID_LIST" CLAUDE_PII_FILENAME_PATTERNS="$SID_PAT" \
  expect_named "block-student-surname-in-new-path" 1 "karino-renraku.txt" "x"
CLAUDE_STUDENT_IDENTITY="$SID_LIST" CLAUDE_PII_FILENAME_PATTERNS="$SID_PAT" \
  expect_named "block-student-name-and-id-in-added-line" 1 "notes.txt" "contact: Nako Karino ($SID_ID)"
CLAUDE_STUDENT_IDENTITY="$SID_LIST" CLAUDE_PII_FILENAME_PATTERNS="$SID_PAT" \
  expect_named "pass-no-student-identifier" 0 "renraku.txt" "contact: student A"
CLAUDE_STUDENT_ID_GUARD=0 CLAUDE_STUDENT_IDENTITY="$SID_LIST" CLAUDE_PII_FILENAME_PATTERNS="$SID_PAT" \
  expect_named "pass-student-id-escape-hatch-proves-which-gate" 0 "karino-renraku.txt" "contact: Nako Karino ($SID_ID)"

# 編集時の hook (hooks/public-leak-guard.sh) と本 runner は同じ email allowlist を持つ。
# 2026-09-12: runner だけ 2026-08-28 に例示 domain を足し、 hook は古いまま test fixture の
# Write ごとに確認 dialog を出していた → 片側だけの修正が再発しないよう一致を固定する。
GUARD="$(cd "$(dirname "$RUNNER")/.." && pwd)/hooks/public-leak-guard.sh"
allowlist_of() { grep -oE "grep -vE '\^\(noreply@anthropic[^']*'" "$1" | head -1; }
if [ -f "$GUARD" ] && [ -n "$(allowlist_of "$RUNNER")" ] \
   && [ "$(allowlist_of "$RUNNER")" = "$(allowlist_of "$GUARD")" ]; then
  PASS=$((PASS+1))
else
  FAIL=$((FAIL+1))
  FAILED_CASES="${FAILED_CASES}  - parity-email-allowlist: hook と runner の email allowlist が不一致\n"
fi
# hook 側の実挙動: 例示 domain の Write は確認なしで通る
if [ -f "$GUARD" ] && command -v jq >/dev/null 2>&1; then
  guard_out="$(jq -n --arg p "$MOCK_REPO/fixture.md" \
    '{tool_name:"Write",tool_input:{file_path:$p,content:"fixture user = someone@example.invalid"}}' \
    | bash "$GUARD" 2>/dev/null)"
  if [ -z "$guard_out" ]; then
    PASS=$((PASS+1))
  else
    FAIL=$((FAIL+1))
    FAILED_CASES="${FAILED_CASES}  - guard-email-example-domain: hook が例示 domain で確認を求めた\n"
  fi
fi

# markdown link guard (2026-09-13): a file moved one level down keeps `DOC.md` and must be
# stopped; the fixed link passes; an ignore-marked example passes; the escape env passes.
md_case() {   # md_case <name> <expect_rc> <content> [ENV=VAL]
  local name="$1" want="$2" content="$3" envkv="${4:-}" rc
  (
    cd "$MOCK_REPO"
    mkdir -p sub && printf 'target\n' > DOC.md && git add DOC.md >/dev/null 2>&1
    printf '%s\n' "$content" > sub/moved.md
    git add sub/moved.md >/dev/null 2>&1
    if [ -n "$envkv" ]; then env "$envkv" "$RUNNER" >/dev/null 2>&1; else "$RUNNER" >/dev/null 2>&1; fi
    echo "$?"
    git reset -q HEAD sub/moved.md DOC.md >/dev/null 2>&1
    rm -rf sub DOC.md
  ) > "$TMPDIR_TEST/_rc.txt"
  rc="$(cat "$TMPDIR_TEST/_rc.txt")"
  if [ "$rc" = "$want" ]; then PASS=$((PASS+1)); else
    FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$rc want=$want] $name\n"; fi
}
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/fix-md-links.py" ]; then
  md_case "block-md-link-depth-after-move" 1 "see [doc](DOC.md)"
  md_case "pass-md-link-fixed-depth" 0 "see [doc](../DOC.md)"
  md_case "pass-md-link-ignore-marked-example" 0 "chat-rooted [doc](DOC.md) <!-- md-links:ignore -->"
  md_case "pass-md-link-escape-env" 0 "see [doc](DOC.md)" "CLAUDE_MD_LINKS_GUARD=0"
fi

# Tier D (2026-09-13): verbatim text of an unpublished document. Synthetic manuscript in a mock private
# project; the mock personal layer declares it. A quoted sentence blocks; a paraphrase and the escape env pass.
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-unpublished-quote.py" ]; then
  MOCK_ROOT="$TMPDIR_TEST/mock-claude-root"
  mkdir -p "$MOCK_ROOT/mockpriv-paper"
  printf '%s\n' '\begin{document}' \
    'We argue that the brass lantern regulator keeps the silent symmetry intact at every order of the toy expansion.' \
    '\end{document}' > "$MOCK_ROOT/mockpriv-paper/draft.tex"
  printf 'discover: %s .tex\n' "$MOCK_ROOT" > "$MOCK_LAYER/unpublished-sources.txt"
  export XDG_CACHE_HOME="$TMPDIR_TEST/cache"
  expect_block "block-unpublished-quoted-span" 'Example: `the brass lantern regulator keeps the silent symmetry intact` in a rule.'
  expect_pass "pass-unpublished-paraphrase" 'Example: a regulator that preserves a hidden symmetry to all orders.'
  uqf="uq-escape-$RANDOM.txt"
  printf '%s' 'Example: `the brass lantern regulator keeps the silent symmetry intact`.' > "$MOCK_REPO/$uqf"
  uq_rc="$(cd "$MOCK_REPO" && git add "$uqf" && env CLAUDE_UNPUBLISHED_GUARD=0 "$RUNNER" >/dev/null 2>&1; echo $?)"
  (cd "$MOCK_REPO" && git reset -q HEAD "$uqf" >/dev/null 2>&1; rm -f "$uqf")
  if [ "$uq_rc" = "0" ]; then PASS=$((PASS+1)); else
    FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$uq_rc want=0] pass-unpublished-escape-env
"; fi
  rm -f "$MOCK_LAYER/unpublished-sources.txt"
  unset XDG_CACHE_HOME
fi

# Tier E (2026-09-14): activity facts. A literal from the mock layer's activity-fact-terms.txt blocks; an event word
# next to a date only warns while the layer keeps no acknowledged list, and blocks until the line is on it otherwise.
# Fixture strings are split so this file does not trip the engine's own inventory.
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-activity-facts.py" ]; then
  printf '%s\n' 'MOCKPROGRAM' > "$MOCK_LAYER/activity-fact-terms.txt"
  expect_block "block-activity-fact-term" 'Uses the MOCKPROGRAM form for the budget table.'
  expect_pass "pass-activity-fact-warn-only" "20""31-04-02 に ""応募"" の様式を直した"
  expect_pass "pass-activity-fact-procedure" '差し戻しは正常フローで、窓は何度でも開く'
  # the mock layer is not a git repo: its list counts as written
  af_line="20""31-04-02 に ""応募"" の様式を直した"
  echo "# acknowledged" > "$MOCK_LAYER/activity-facts-ack.txt"
  expect_block "block-activity-fact-not-acknowledged" "$af_line"
  expect_pass "pass-activity-fact-procedure-with-list" '差し戻しは正常フローで、窓は何度でも開く'
  CLAUDE_PUBLIC_GATE_REPORT_LEAK_PASS=1 expect_pass "pass-activity-fact-tree-scan" "$af_line"
  aff="activity-ack-$RANDOM.md"
  printf '%s\n' "$af_line" > "$MOCK_REPO/$aff"
  (cd "$MOCK_REPO" && python3 "$(dirname "$RUNNER")/check-activity-facts.py" --ack-line "$aff:1" --reason "made-up line" >/dev/null 2>&1)
  af_rc="$(cd "$MOCK_REPO" && git add "$aff" && "$RUNNER" >/dev/null 2>&1; echo $?)"
  (cd "$MOCK_REPO" && git reset -q HEAD "$aff" >/dev/null 2>&1; rm -f "$aff")
  if [ "$af_rc" = "0" ]; then PASS=$((PASS+1)); else
    FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$af_rc want=0] pass-activity-fact-acknowledged
"; fi
  rm -f "$MOCK_LAYER/activity-fact-terms.txt" "$MOCK_LAYER/activity-facts-ack.txt"
fi

# Foil anchors: a staged script whose line a *.mutants.json pair names must still hold that line exactly once; the commit
# that drops it is rejected, the escape env passes, and the same commit with the spec updated passes.
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-foil-teeth.py" ]; then
  mkdir -p "$MOCK_REPO/tools"
  printf 'x = 1\ny = 2\n' > "$MOCK_REPO/tools/foil.py"
  foil_spec() {
    printf '{"target": "foil.py", "run": "python3 {}", "mutants": [{"name": "m", "pairs": [["%s", "z"]], "expect_fail": ["a"]}]}\n' "$1" \
      > "$MOCK_REPO/tools/foil.mutants.json"
  }
  foil_spec 'x = 1'
  foil_rc() { (cd "$MOCK_REPO" && git add tools && env "$@" "$RUNNER" >/dev/null 2>&1; echo $?); }
  foil_expect() {
    if [ "$2" = "$3" ]; then PASS=$((PASS+1)); else
      FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$2 want=$3] $1
"; fi
  }
  foil_expect "pass-foil-anchor-once" "$(foil_rc A=1)" 0
  printf 'x = 3\ny = 2\n' > "$MOCK_REPO/tools/foil.py"
  foil_expect "block-foil-anchor-gone" "$(foil_rc A=1)" 1
  foil_expect "pass-foil-anchor-escape-env" "$(foil_rc CLAUDE_FOIL_ANCHORS_GUARD=0)" 0
  foil_spec 'x = 3'
  foil_expect "pass-foil-anchor-updated-with-spec" "$(foil_rc A=1)" 0
  (cd "$MOCK_REPO" && git reset -q HEAD tools >/dev/null 2>&1; rm -rf tools)
fi

# Invalid escapes in Python strings: a commit that adds one is rejected, the raw string passes
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-py-escapes.py" ]; then
  pe_rc() { (cd "$MOCK_REPO" && printf '%s\n' "$1" > esc.py && git add esc.py && env "$2" "$RUNNER" >/dev/null 2>&1; echo $?); }
  for pe_case in 'block-invalid-escape|x = "\d"|A=1|1' 'pass-raw-string|x = r"\d"|A=1|0' 'pass-invalid-escape-env|x = "\d"|CLAUDE_PY_ESCAPE_GUARD=0|0'; do
    IFS='|' read -r pe_name pe_src pe_env pe_want <<< "$pe_case"
    pe_got="$(pe_rc "$pe_src" "$pe_env")"
    if [ "$pe_got" = "$pe_want" ]; then PASS=$((PASS+1)); else
      FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$pe_got want=$pe_want] $pe_name
"; fi
  done
  (cd "$MOCK_REPO" && git reset -q HEAD esc.py >/dev/null 2>&1; rm -f esc.py)
fi

# Markdown anchors: a staged .md that names a section its landing file does not have is rejected
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-md-anchors.py" ]; then
  mda_rc() { (cd "$MOCK_REPO" && printf '%s\n' "$1" > anchors.md && git add anchors.md && env "$2" "$RUNNER" >/dev/null 2>&1; echo $?); }
  mda_expect() {
    if [ "$2" = "$3" ]; then PASS=$((PASS+1)); else
      FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$2 want=$3] $1
"; fi
  }
  mda_expect "block-md-anchor-missing" "$(mda_rc '## One
[x](#two)' A=1)" 1
  mda_expect "pass-md-anchor-missing-escape-env" "$(mda_rc '## One
[x](#two)' CLAUDE_MD_ANCHORS_GUARD=0)" 0
  mda_expect "pass-md-anchor-present" "$(mda_rc '## One
[x](#one)' A=1)" 0
  (cd "$MOCK_REPO" && git reset -q HEAD anchors.md >/dev/null 2>&1; rm -f anchors.md)
fi

# Tier F (2026-10-19): a value from the mock layer's value index (a plaintext fixture standing in for the encrypted
# file) blocks; the same digits inside a longer number pass; an index that is still encrypted only warns and passes.
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-value-index.py" ]; then
  mkdir -p "$MOCK_LAYER/private"
  printf '## <a id="leak-index"></a>index\n\n- digits: `090-0000-1234` (mock)\n' > "$MOCK_LAYER/private/v.md"
  printf 'private/v.md#leak-index\n' > "$MOCK_LAYER/value-index.txt"
  expect_block "block-value-index-digits" 'call 090 0000 1234 after the talk'
  expect_pass "pass-value-index-longer-number" 'id 1090000012345 is unrelated'
  printf '\0GITCRYPT\0x' > "$MOCK_LAYER/private/v.md"
  expect_pass "pass-value-index-locked" 'call 090 0000 1234 after the talk'
  rm -rf "$MOCK_LAYER/private" "$MOCK_LAYER/value-index.txt"
fi

# Tier G (2026-11-05): a pair of numbers that this session read from a private source (a synthetic transcript: a Bash
# tool output whose command names a path outside any public repo) blocks; numbers the agent wrote first pass; no
# transcript (a commit outside a Claude session) passes; the tree scan mode does not run it.
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-session-carryover.py" ]; then
  SC_TX="$TMPDIR_TEST/carryover.jsonl"
  python3 - "$SC_TX" "$TMPDIR_TEST" <<'PYEOF'
import json, sys
tx, d = sys.argv[1], sys.argv[2]
t = "2026-01-01T00:00:0{}Z"
recs = [
    {"type": "assistant", "timestamp": t.format(1), "cwd": d, "message": {"content": [
        {"type": "text", "text": "synthetic 6,789 / 4,321"},
        {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": "cat " + d + "/outside/notes.md"}}]}},
    {"type": "user", "timestamp": t.format(2), "cwd": d, "message": {"content": [
        {"type": "tool_result", "tool_use_id": "u1", "content": "fee 7,350 and 2,950 recorded"}]}},
]
with open(tx, "w") as f:
    for r in recs:
        f.write(json.dumps(r) + "\n")
PYEOF
  export CLAUDE_CARRYOVER_TRANSCRIPT="$SC_TX"
  expect_block "block-session-carryover-pair" 'EXAMPLE = "fee: 7,350 / 2,950"'
  expect_pass "pass-session-carryover-own-values" 'EXAMPLE = "fee: 6,789 / 4,321"'
  expect_pass "pass-session-carryover-single-number" 'EXAMPLE = "fee: 7,350 only"'
  CLAUDE_PUBLIC_GATE_REPORT_LEAK_PASS=1 expect_pass "pass-session-carryover-tree-scan" 'EXAMPLE = "fee: 7,350 / 2,950"'
  unset CLAUDE_CARRYOVER_TRANSCRIPT
  expect_pass "pass-session-carryover-no-transcript" 'EXAMPLE = "fee: 7,350 / 2,950"'
fi

# ====================================================================
# Tier B の許可複合語 (2026-09-15): `!複合語` 行は照合の前に本文から消す。 姓の 2 字 prefix が地名に
# 当たる誤検知を、 prefix を落とさずに消すため。 foil = 同じ行・別の行に姓だけの言及が残れば止まる
# ====================================================================
# expect_named <want rc> <case name> <file name> <content>
expect_named() {
  local want="$1" name="$2" fname="$3" content="$4" rc
  mkdir -p "$(dirname "$MOCK_REPO/$fname")"
  printf '%s' "$content" > "$MOCK_REPO/$fname"
  (
    cd "$MOCK_REPO"
    git add "$fname" 2>/dev/null
    "$RUNNER" >/dev/null 2>&1
    echo "$?"
    git reset HEAD "$fname" >/dev/null 2>&1
    rm -f "$fname"
  ) > "$TMPDIR_TEST/_rc.txt"
  rc="$(cat "$TMPDIR_TEST/_rc.txt")"
  if [ "$rc" = "$want" ]; then PASS=$((PASS+1)); else
    FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [exit=$rc want=$want] $name
"; fi
}
cp "$MOCK_LAYER/sensitive-terms.txt" "$TMPDIR_TEST/terms.bak"
printf '%s\n' '!モック秘語町' >> "$MOCK_LAYER/sensitive-terms.txt"
expect_named 0 "pass-allowed-compound" "map.txt" "[36.1, 139.2],  // モック秘語町西部"
expect_named 1 "block-compound-foil-bare-term-on-same-line" "map.txt" "モック秘語町 と モック秘語さん"
expect_named 1 "block-compound-foil-other-line" "map2.txt" "$(printf 'モック秘語町\nモック秘語さんへ')"
cp "$TMPDIR_TEST/terms.bak" "$MOCK_LAYER/sensitive-terms.txt"
expect_named 1 "block-compound-foil-without-allow-line" "map3.txt" "// モック秘語町西部"

# ====================================================================
# 公刊済みの著作の書誌 (2026-09-15): arXiv / DOI を持つ JSON record の authors・title・abstract と、
# 公開先 link だけの markdown 行は Tier A-C の対象外。 書き手の文 (reason) に同じ語を書けば止まる
# ====================================================================
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/lib/published_metadata.py" ]; then
  PM_URL="https://arxiv.org/abs/2609.00001"
  PM_OK="$(printf '{\n  "papers": [\n    {\n      "arxiv_id": "2609.00001",\n      "title": "A Study",\n      "authors": [\n        "MOCK_SECRET_TERM_ALPHA",\n        "Jane Roe"\n      ],\n      "url": "%s",\n      "reason": "nice"\n    }\n  ]\n}\n' "$PM_URL")"
  PM_BAD="$(printf '{\n  "papers": [\n    {\n      "arxiv_id": "2609.00001",\n      "title": "A Study",\n      "authors": [\n        "Jane Roe"\n      ],\n      "url": "%s",\n      "reason": "MOCK_SECRET_TERM_ALPHA is back"\n    }\n  ]\n}\n' "$PM_URL")"
  PM_NOID="$(printf '{\n  "papers": [\n    {\n      "title": "A Study",\n      "authors": [\n        "MOCK_SECRET_TERM_ALPHA"\n      ]\n    }\n  ]\n}\n')"
  expect_named 0 "pass-published-record-author" "archive/a.json" "$PM_OK"
  expect_named 1 "block-name-in-reason-of-published-record" "archive/b.json" "$PM_BAD"
  expect_named 1 "block-foil-record-without-published-id" "archive/c.json" "$PM_NOID"
  expect_named 0 "pass-md-published-link-only" "refs.md" "- [MOCK_SECRET_TERM_ALPHA theory]($PM_URL)"
  expect_named 1 "block-md-link-with-other-words" "refs2.md" "- see [MOCK_SECRET_TERM_ALPHA theory]($PM_URL) by NXYZ"
fi

# ====================================================================
# 大きな入力と段の順番 (2026-11-05): tree の棚卸し (scan-public-tree.sh) は tree 全体を追加行として runner に
# 渡す。 照合器が pipefail の下で `printf | grep -q` を使っていたので、 本文が pipe の容量を超えると
# grep -q の早い終了で printf が SIGPIPE になり、 一致が黙って消えた (実測 = 公開 repo の非公開 repo の
# path を「0」 と記録)。 漏洩以外の段が漏洩の段より前にあると、 それが止めた tree では漏洩の段に届かない。
# 正本 = conventions/shell-env.md#pipefail-grep-q-sigpipe
# ====================================================================
# expect_output_has <name> <file> <content> <needle>: staged して runner の出力に needle が出るか
expect_output_has() {
  local name="$1" fname="$2" content="$3" needle="$4" out
  mkdir -p "$MOCK_REPO/$(dirname "$fname")"
  printf '%s' "$content" > "$MOCK_REPO/$fname"
  out="$(
    cd "$MOCK_REPO"
    git add -f "$fname" 2>/dev/null
    CLAUDE_PUBLIC_GATE_REPORT_LEAK_PASS=1 "$RUNNER" 2>&1
    git reset HEAD "$fname" >/dev/null 2>&1
    rm -f "$fname"
  )"
  case "$out" in
    *"$needle"*) PASS=$((PASS+1)) ;;
    *) FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [no '$needle'] $name\n" ;;
  esac
}
BIG_FILLER="$(awk 'BEGIN { for (i = 1; i <= 4000; i++) printf "line %d: filler text for the large input case\n", i }')"
expect_output_has "tier-c-private-repo-name-before-large-body" "big.txt" \
  "see mockpriv-foo for this
$BIG_FILLER" "[tier-c]"
expect_output_has "tier-c-not-masked-by-session-shape" "SESSION.md" \
  "# SESSION
## 直近の変更 (2026-06-02)
mockpriv-foo の件
" "[tier-c]"
expect_output_has "leak-pass-line-when-asked" "clean.txt" "nothing to see here" "leak tiers passed"
# 判定に `printf '%s' "$x" | grep -q` を使わない (gate の 4 file に上の罠の形を残さない)。
# 1 行の形と、 printf の行末の `\` で次の行の `| grep -q` へ続ける形の両方を見る
PF_DIR="$(dirname "$RUNNER")"
PF_FORM="$(python3 - "$PF_DIR/public-precommit-runner.sh" "$PF_DIR/commit-msg-leak-guard-runner.sh" \
  "$PF_DIR/lib/commit-msg-leak-matcher.sh" "$PF_DIR/scan-public-tree.sh" <<'PY'
import re, sys
pat = re.compile(r"""printf\s+'%s'\s+"\$\{?\w+\}?"\s*(?:\\\n\s*)?\|\s*grep\s+-[A-Za-z]*q""")
for f in sys.argv[1:]:
    try:
        s = open(f, encoding="utf-8").read()
    except OSError:
        continue
    for m in pat.finditer(s):
        print(f"{f}:{s.count(chr(10), 0, m.start()) + 1}")
PY
)"
if [ -z "$PF_FORM" ]; then PASS=$((PASS+1)); else
  FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [printf|grep -q] gate files still use the SIGPIPE-prone form:\n$PF_FORM\n"; fi

# ====================================================================
# 棚卸しでは Tier A-C の当たりの後も D-G を回す (2026-11-09): A-C に受理済みの当たりがある repo を、 棚卸しが
# D-G を見ずに「受理済みのみの 0」 と記録していた。 印 (CLAUDE_PUBLIC_GATE_REPORT_LEAK_PASS=1) のある回だけ回し、
# commit は従来どおり A-C の報告だけで止める (foil)
# ====================================================================
if command -v python3 >/dev/null 2>&1 && [ -f "$(dirname "$RUNNER")/check-unpublished-quote.py" ]; then
  MOCK_ROOT2="$TMPDIR_TEST/mock-claude-root-2"
  mkdir -p "$MOCK_ROOT2/mockpriv-paper"
  printf '%s\n' '\begin{document}' \
    'We argue that the copper kettle estimator keeps the quiet invariance alive at every order of the toy series.' \
    '\end{document}' > "$MOCK_ROOT2/mockpriv-paper/draft.tex"
  printf 'discover: %s .tex\n' "$MOCK_ROOT2" > "$MOCK_LAYER/unpublished-sources.txt"
  export XDG_CACHE_HOME="$TMPDIR_TEST/cache2"
  BOTH="see mockpriv-foo for this
Example: \`the copper kettle estimator keeps the quiet invariance alive\` in a rule."
  expect_output_has "inventory-runs-tier-d-after-tier-c-hit" "both.txt" "$BOTH" "commit rejected by Tier D (unpublished-quote)"
  expect_output_has "inventory-still-reports-the-tier-c-hit" "both2.txt" "$BOTH" "[tier-c]"
  expect_output_has "inventory-pass-line-when-only-tier-c-hits" "only-c.txt" "see mockpriv-foo for this" \
    "tiers D-F passed after tier A-C hits"
  printf '%s' "$BOTH" > "$MOCK_REPO/commit-both.txt"
  commit_out="$(cd "$MOCK_REPO" && git add commit-both.txt && "$RUNNER" 2>&1; git reset -q HEAD commit-both.txt >/dev/null 2>&1)"
  rm -f "$MOCK_REPO/commit-both.txt"
  case "$commit_out" in
    *"[tier-c]"*) case "$commit_out" in
        *"unpublished-quote"*|*"tiers D-F passed"*) FAIL=$((FAIL+1))
          FAILED_CASES="${FAILED_CASES}  [commit ran D-G after a tier-c hit] commit-stops-at-tier-c-without-d-g\n" ;;
        *) PASS=$((PASS+1)) ;;
      esac ;;
    *) FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [no tier-c] commit-stops-at-tier-c-without-d-g\n" ;;
  esac
  rm -f "$MOCK_LAYER/unpublished-sources.txt"
  unset XDG_CACHE_HOME
fi

# ====================================================================
# 本人の承認 (leak-guard-consent.py): 止めた語と repo 名を控え、 承認した repo でだけ通す。 Tier A は承認で外さない
# (2026-11-18 実測 = 本人が載せると決めたリンクを止め、 案内は検査を全部外す方法だけだった)
# ====================================================================
export LEAK_GUARD_STATE_DIR="$TMPDIR_TEST/consent-state"
CONSENT_KEY="$(basename "$MOCK_REPO")"   # origin の無い repo の key = dir の名前
rm -f "$MOCK_LAYER/leak-guard-consents.jsonl"
expect_block "consent: no consent yet → block (term + repo name)" "モック秘語 の頁 mockpriv-foo"
STATE_FILE="$LEAK_GUARD_STATE_DIR/$CONSENT_KEY.json"
if [ -f "$STATE_FILE" ] && grep -q 'モック秘語' "$STATE_FILE" && grep -q 'mockpriv-foo' "$STATE_FILE"; then
  PASS=$((PASS+1))
else
  FAIL=$((FAIL+1)); FAILED_CASES="${FAILED_CASES}  [no block note] consent: block writes the stopped term and repo name\n"
fi
printf '%s\n' \
  "{\"repo\": \"$CONSENT_KEY\", \"tier\": \"terms\", \"string\": \"モック秘語\", \"quote\": \"載せる\"}" \
  "{\"repo\": \"$CONSENT_KEY\", \"tier\": \"repo-name\", \"string\": \"mockpriv-foo\", \"quote\": \"載せる\"}" \
  > "$MOCK_LAYER/leak-guard-consents.jsonl"
expect_pass  "consent: approved term + repo name in this repo → pass" "モック秘語 の頁 mockpriv-foo"
expect_block "consent: an unapproved term still blocks" "モック秘語 と MOCK_SECRET_TERM_ALPHA"
expect_block "consent: tier-a (email) is not waived by consent" "モック秘語 $REAL_MAIL"
printf '%s\n' \
  "{\"repo\": \"other/repo\", \"tier\": \"terms\", \"string\": \"モック秘語\", \"quote\": \"載せる\"}" \
  > "$MOCK_LAYER/leak-guard-consents.jsonl"
expect_block "consent: approval for another repo does not apply" "モック秘語 の頁"
rm -f "$MOCK_LAYER/leak-guard-consents.jsonl"
unset LEAK_GUARD_STATE_DIR

# ====================================================================
echo ""
echo "=== public-precommit-runner self-test ==="
echo "PASS: $PASS"
echo "FAIL: $FAIL"
if [ "$FAIL" -gt 0 ]; then
  echo ""
  echo "Failed cases:"
  printf "$FAILED_CASES"
  exit 1
fi
echo "OK"
exit 0
