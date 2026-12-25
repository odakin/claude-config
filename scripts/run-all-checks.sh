#!/usr/bin/env bash
# run-all-checks.sh — claude-config の全機械検査を 1 コマンドで回す (検査リストの SoT)
#
# 正本: <claude-config>/scripts/run-all-checks.sh
# 呼び元: (a) ローカル手動 / (b) .github/workflows/checks.yml (CI は本 script を呼ぶだけ —
#         検査リストをここに一元化し、 CI yml と local の drift を design-out する)
#
# 検査内容:
#   1. 自動生成 index の同期   (generate-doc-index.py --check-all)
#   1b. 生成 doc の同期        (generate-tree.py --check: CLAUDE.md tree / CONVENTIONS.md 列挙 / conventions/README.md)
#   2. 手動保守 index / script inventory / Codex integration contract の整合
#   3. python validator selftest 群 (--selftest を持つ全 script を自動発見) + 3a. scripts/lib/*.py の selftest
#   3c. scripts/lib/*.test.mjs (JavaScript の engine の hermetic test、 自動発見)
#   3b. foil の歯               (scripts/*.mutants.json を check-foil-teeth.py で = 修正の一部を外した mutant でも selftest)
#   4. bash test 群            (hooks/*.test.sh + scripts/**/*.test.sh)
#   5. bash 構文検査           (setup.sh + hooks/*.sh + scripts/*.sh の bash -n)
#   6. merge conflict marker 残置検査 (tracked file 全対象の git grep)
#
# 環境依存 test の扱い: 各 .test.sh / --selftest は自分の依存 (jq / macOS 固有 tool /
# owner transcript) が無い時に SKIP を出して exit 0 する責務を持つ (silent skip 禁止、
# skip 理由は test 自身が出力する)。 本 runner は集計のみ。
#
# 失敗の自己申告: set -e の test で bare `[ ... ]` / `grep -q` を assertion にするなら
# scripts/lib/test-err-trap.sh を source して、 落ちた行と command を stderr に出す
# (無言の exit 1 だと CI log には下の "✗ test: <name>" しか残らない)。 BSD/GNU 差は
# push 前に scripts/with-gnu-userland.sh で手元再現できる。
# 正本 = conventions/hook-authoring.md#set-e-test-failure-report
#
# 分けて回す: CHECKS_SHARD=<i>/<N> (i は 0 から) を渡すと、 宣言の順の番号を N で割った余りが i の検査だけを回す。
# 0/N から (N-1)/N までの全部で、 渡さないとき (= 全部を 1 回で回す) と同じ検査がちょうど 1 回ずつ回る。 CI は 1 つの
# job だと job の時間の上限に当たって打ち切られるので、 runner を分けて回す (割り当ては checks.yml の matrix が決める)。
# 読めない値は exit 2 で止まる (= 検査を 1 つも回さずに緑にしない)。 CHECKS_LIST=1 は検査を回さず名前だけを並べて
# exit 3 で終わる (分け方の抜け・重なりを確かめる run-all-checks.test.sh が使う。 回していないので 0 にしない)。
#
# bash 3.2 compatible。 exit 1 = いずれかの検査が fail / 2 = CHECKS_SHARD が読めない / 3 = 回していない (CHECKS_LIST)。
set -u
# git の既定の枝を CI (ubuntu = master) と同じにして回す: 枝の名を書かない `git init` の試験は、 手元の Mac (Apple の git = main) では
# 通り CI でだけ落ちる (実測 2 回)。 `-b <名>` と今ある repo は変わらない。 一番弱い system の層で渡す = 試験が自分の global で枝の名を
# 決めていれば、 そちらが勝つ (GIT_CONFIG_COUNT で渡すと試験の指定まで上書きし、 main で組んだ試験 2 本が落ちた = 実測)
if [ -z "${GIT_CONFIG_SYSTEM:-}" ] && [ "$(git config init.defaultBranch 2>/dev/null || echo master)" != master ]; then
    export GIT_CONFIG_SYSTEM="${TMPDIR:-/tmp}/run-all-checks.$(id -u).gitconfig"
    # 別の名に書いてから入れ替える (直に > で書くと、 2 つの窓が同時に始めたとき、 空になった一瞬をもう片方の試験が読む)
    printf '[init]\n\tdefaultBranch = master\n' > "$GIT_CONFIG_SYSTEM.$$" && mv -f "$GIT_CONFIG_SYSTEM.$$" "$GIT_CONFIG_SYSTEM"
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PASS=0; FAIL=0; FAILED_NAMES=""

SHARD_I=0; SHARD_N=1; SEQ=0; LISTED=0
if [ -n "${CHECKS_SHARD:-}" ]; then
    if [[ "$CHECKS_SHARD" =~ ^([0-9]{1,3})/([0-9]{1,3})$ ]]; then
        SHARD_I=$((10#${BASH_REMATCH[1]})); SHARD_N=$((10#${BASH_REMATCH[2]}))
    else
        SHARD_N=0
    fi
    if [ "$SHARD_I" -ge "$SHARD_N" ]; then
        echo "run-all-checks: CHECKS_SHARD=$CHECKS_SHARD が読めない (書き方 = <i>/<N>、 i は 0 から N-1)" >&2
        exit 2
    fi
fi

run() {
    # $1 = label, 残り = command。 CHECKS_SHARD の受け持ちでない検査は飛ばす (番号は飛ばしても進める)
    local label="$1" mine=$((SEQ % SHARD_N)); shift
    SEQ=$((SEQ+1))
    [ "$mine" -eq "$SHARD_I" ] || return 0
    if [ "${CHECKS_LIST:-}" = 1 ]; then
        echo "── $label"; LISTED=$((LISTED+1)); return 0
    fi
    echo ""
    echo "── $label"
    if "$@"; then
        PASS=$((PASS+1))
    else
        FAIL=$((FAIL+1)); FAILED_NAMES="$FAILED_NAMES
  ✗ $label"
    fi
}

# 1. 自動生成 index 同期
run "index sync (--check-all)" python3 scripts/generate-doc-index.py --check-all "$ROOT"

# 1b. 生成 doc の同期 (CLAUDE.md 構造 tree / CONVENTIONS.md 列挙 / conventions/README.md、
#     源 = conventions/*.md 冒頭 doc-meta + scripts/hooks の header 1 行目)
run "generated docs sync (generate-tree.py --check)" python3 scripts/generate-tree.py --check

# 2. 手動保守 index (office-automation ほか、 validator が対象を自分で解決)
run "office-automation index" python3 scripts/check-office-automation-index.py
run "scripts inventory" python3 scripts/check-script-index.py . --index scripts/README.md --scan scripts
run "hooks inventory" python3 scripts/check-script-index.py . --index hooks/README.md --scan hooks
run "Codex hook inventory" python3 scripts/check-script-index.py . --index codex/PARITY.md --scan codex/hooks
run "Codex integration contract" python3 scripts/check-codex-integration.py --check
# 2b. markdown の #anchor を PATH で解決して着地先に実在するか (本 repo 内の自己参照を含む)。
#     check-inbound-refs は設計上 target repo の内部 ref を見ないので、その穴を塞ぐ別の目。
#     --base . = 本 repo だけを走査 (CI に兄弟 repo が無くても、着地先の無い cross-repo link は skip)。
#     起源 = 2026-09-13、分割 6 日後に壊れた自己参照 21 件 (convention-design-principles #self-reference-is-nobodys-business)
run "markdown anchors resolve (check-md-anchors)" python3 scripts/check-md-anchors.py --base "$ROOT" --quiet
#     相対 link の着地先 file の実在。直せる型 (../ の段数ずれ・git が記録した改名) が 1 件でもあれば FAIL、
#     後継の無い削除や数式・散文の誤認は報告のみ。起源 = 2026-09-13 fleet で段数ずれ 91 + 改名 20 を修正
#     (convention-design-principles #link-target-rot)
run "markdown link targets exist (fix-md-links --strict)" python3 scripts/fix-md-links.py --base "$ROOT" --strict --quiet
# ↓ 中身の検査 (generate-tree / index / codex contract) は上と重複するが、 hook script 自体が
#   実行可能で exit 0 する smoke test として意図的に残す (重複削除で hook の壊れが盲点化する)
run "claude-config pre-commit extra" bash .claude/pre-commit-extra.sh

# 3. --selftest を持つ python script を自動発見して全実行
#    (発見条件 = scripts/ 直下 *.py で本文に --selftest を含む。 hardcode リストを持たない)
for py in scripts/*.py; do
    [ -f "$py" ] || continue
    if grep -q -- "--selftest" "$py"; then
        run "selftest: $(basename "$py")" python3 "$py" --selftest
    fi
done

# 3-sh. shell の --selftest (python の自動発見の外。 Linux の CI でも回る = 配線の script の OS 差をここで見る)
run "selftest: install-shared-skills.sh" bash scripts/install-shared-skills.sh --selftest

# 3a. scripts/lib/*.py の selftest (発見条件 = `if __name__ == "__main__"` の行か直後 2 行に selftest の語。
#     直接実行が selftest の module と、 --selftest を渡したときだけ selftest を回す module の両方があるので、
#     いつも --selftest を付けて呼ぶ (前者は引数を見ないので同じ結果、 後者は付けないと説明を出して 0 で終わる =
#     selftest を回さずに緑になる)。 web_driver.py のように直接実行が CLI の module は対象外)
for py in scripts/lib/*.py; do
    [ -f "$py" ] || continue
    if grep -A2 '__name__ == "__main__"' "$py" | grep -q selftest; then
        run "selftest: lib/$(basename "$py")" python3 "$py" --selftest
    fi
done

# 3c. scripts/lib/*.test.mjs (JavaScript の engine の hermetic test、 発見条件 = file 名。 node が無い環境は SKIP を宣言)
for mjs in scripts/lib/*.test.mjs; do
    [ -f "$mjs" ] || continue
    if command -v node >/dev/null 2>&1; then
        run "node test: lib/$(basename "$mjs")" node "$mjs"
    else
        echo "SKIP: lib/$(basename "$mjs") (node が無い)"
    fi
done

# 3b. foil の歯: *.mutants.json を持つ script は、 修正の一部を外した mutant でも selftest を回し、
#     落ちるはずの check が落ち、 残るはずの check が残ることを見る (発見条件 = scripts/ 直下の *.mutants.json)。
#     一般則 = ai-collaboration conventions/physics-verification-cycle.md#foil-teeth-per-fix-part
for spec in scripts/*.mutants.json; do
    [ -f "$spec" ] || continue
    run "foil teeth: $(basename "$spec")" python3 scripts/check-foil-teeth.py "$spec"
done

# 4. bash test 群
for t in hooks/*.test.sh scripts/*.test.sh scripts/lib/*.test.sh codex/hooks/*.test.sh; do
    [ -f "$t" ] || continue
    run "test: $(basename "$t")" bash "$t"
done

# 5. bash 構文検査 (実行はしない)
syntax_fail=0
for sh in setup.sh hooks/*.sh scripts/*.sh scripts/lib/*.sh .claude/pre-commit-extra.sh; do
    [ -f "$sh" ] || continue
    if ! bash -n "$sh" 2>/dev/null; then
        echo "  ✗ bash -n fail: $sh"
        syntax_fail=1
    fi
done
run "bash -n (all shell scripts)" test "$syntax_fail" -eq 0

# 6. merge conflict marker 残置 (tracked file 全対象。 実事故 2026-07-10 = conflict marker 入りの
#    conventions/*.md を commit+push、 検出器ゼロで同日 review まで気づかず。 pattern は {7} 表記 =
#    本 script 自身の自己 match 回避。 marker を例として引用したい doc は行頭を避ける / indent する)
check_conflict_markers() {
    local hits
    hits="$(git grep -n -E '^(<{7}|>{7}) ' 2>/dev/null || true)"
    if [ -n "$hits" ]; then
        echo "$hits"
        echo "  ✗ merge conflict marker が tracked file に残置"
        return 1
    fi
    return 0
}
run "conflict markers (git grep)" check_conflict_markers

# 6b. yaml.safe_load を直に呼ぶ code の再混入。 純 Python 版の読み込み器は C 版 (libyaml) の約 10 倍遅く、
#     SessionStart の hook が同時に台帳を読むと、 それが時間切れの主因になる (実測。 C 版で結果が同じことも実測)。
#     書くときは各 script の _yaml_safe_load (C 版、 無い環境では純 Python 版に戻る) を使う。 注釈の中は数えない。
check_fast_yaml() {
    local hits
    hits="$(git grep -n -E '(^|[^A-Za-z0-9_.])yaml\.safe_load(_all)?\(' -- 'scripts/*.py' 'hooks/*.py' 2>/dev/null \
        | grep -v -E '^[^:]+:[0-9]+:[^#]*#.*yaml\.safe_load' \
        | grep -v -E '`[^`]*yaml\.safe_load' || true)"
    if [ -n "$hits" ]; then
        echo "$hits"
        echo "  ✗ yaml.safe_load を直に呼んでいる (C 版の約 10 倍遅い) → その file の _yaml_safe_load を使う"
        return 1
    fi
    return 0
}
run "fast YAML loader (no bare yaml.safe_load)" check_fast_yaml

# 7. mktemp の template で X の後ろに拡張子 (BSD/macOS では X が置換されず固定名 → 2 回目から失敗。 Linux CI では再現しない)
run "mktemp template (X は末尾 = conventions/hook-authoring.md#mktemp-template-suffix)" \
    python3 scripts/check-mktemp-template.py .

if [ "${CHECKS_LIST:-}" = 1 ]; then
    echo " run-all-checks: $LISTED / $SEQ 件 (CHECKS_LIST=1 = 名前だけ、 検査は回していない)"
    exit 3
fi

echo ""
echo "════════════════════════════════════"
echo " run-all-checks: PASS=$PASS FAIL=$FAIL"
[ "$SHARD_N" -gt 1 ] && echo " (CHECKS_SHARD=$SHARD_I/$SHARD_N = 全 $SEQ 件のうち受け持ちの $((PASS+FAIL)) 件)"
[ -n "$FAILED_NAMES" ] && echo "$FAILED_NAMES"
echo "════════════════════════════════════"
exit $((FAIL > 0 ? 1 : 0))
