#!/usr/bin/env bash
# run-all-checks.test.sh — run-all-checks.sh を CHECKS_SHARD で分けたとき、 検査が抜けも重なりもせず全部に割り当たることの検査。
# ほかに、 2 つ同時に始めても、 git の設定 file が空になる一瞬が無いことの検査
#
# CI は検査を何本かの job に分けて回す (.github/workflows/checks.yml)。 分け方が壊れると、 回らない検査があっても
# 各 job は緑になる。 ここでは検査を回さずに名前だけを並べる口 (CHECKS_LIST=1) で、 分けたものの和が全体と同じことと、
# 読めない CHECKS_SHARD が緑にならないことを見る。
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
RUNNER="$HERE/run-all-checks.sh"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0
ok() { PASS=$((PASS+1)); echo "  ok: $1"; }
ng() { FAIL=$((FAIL+1)); echo "  FAIL: $1"; }

# この test 自身も分けた job の中で回るので、 外の CHECKS_SHARD は毎回外すか上書きする
list() { env -u CHECKS_SHARD CHECKS_LIST=1 ${1:+CHECKS_SHARD="$1"} bash "$RUNNER" 2>"$TMP/err" > "$TMP/raw"; LIST_RC=$?; grep '^── ' "$TMP/raw"; }

list > "$TMP/all"; rc=$LIST_RC
n="$(wc -l < "$TMP/all" | tr -d ' ')"
if [ "$n" -gt 100 ] && [ "$rc" -eq 3 ]; then ok "名前だけを並べる口は全部の検査 ($n 件) を出し、 回していないので 3 で終わる"
else ng "名前だけを並べる口: $n 件 rc=$rc (100 件超・rc=3 のはず)"; fi

: > "$TMP/union"
for i in 0 1 2; do
    list "$i/3" > "$TMP/s$i"
    [ -s "$TMP/s$i" ] || ng "$i/3 の受け持ちが 0 件"
    cat "$TMP/s$i" >> "$TMP/union"
done
if diff <(sort "$TMP/all") <(sort "$TMP/union") > "$TMP/d"; then ok "3 つに分けた受け持ちの和は、 分けないときの全部と同じ (抜けも重なりも無い)"
else ng "分けた受け持ちの和が全体と違う:"; head -20 "$TMP/d"; fi

for bad in 3/3 1 a/3 1/0 /3 1/ -1/3; do
    list "$bad" > "$TMP/bad"
    if [ "$LIST_RC" -eq 2 ] && [ ! -s "$TMP/bad" ]; then ok "読めない CHECKS_SHARD=$bad は 2 で止まる"
    else ng "CHECKS_SHARD=$bad: rc=$LIST_RC (2 のはず)"; fi
done

# 既定の枝の設定 file は、 直に書き直さず入れ替える (直に書き直すと、 2 つ目が始まった一瞬、 1 つ目の試験が空の設定を読む)。
# 入れ替えたかは inode で見る = 直に書き直した file は inode が変わらない
mkdir "$TMP/t"; printf '[init]\n\tdefaultBranch = main\n' > "$TMP/global"
start() { env -u CHECKS_SHARD -u GIT_CONFIG_SYSTEM CHECKS_LIST=1 TMPDIR="$TMP/t" GIT_CONFIG_GLOBAL="$TMP/global" bash "$RUNNER" > /dev/null 2>&1; }
inode() { ls -i "$TMP/t/run-all-checks.$(id -u).gitconfig" 2>/dev/null | awk '{print $1}'; }
start; exec 3< "$TMP/t/run-all-checks.$(id -u).gitconfig"; one="$(inode)"; start; two="$(inode)"
if [ -n "$one" ] && [ -n "$two" ] && [ "$one" != "$two" ]; then ok "2 つ目は設定 file を入れ替える (直に書き直さない)"
else ng "2 つ目が設定 file を直に書き直した (inode $one → $two)"; fi
if grep -q 'defaultBranch = master' <&3 && grep -q 'defaultBranch = master' "$TMP/t/run-all-checks.$(id -u).gitconfig"; then ok "1 つ目が開いていた設定も、 入れ替えた後の設定も、 中身が在る"
else ng "設定 file の中身が無い"; fi
exec 3<&-
if [ "$(ls "$TMP/t" | wc -l | tr -d ' ')" = 1 ]; then ok "途中の名の file が残らない"; else ng "途中の名の file が残った: $(ls "$TMP/t")"; fi

echo "run-all-checks.test: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
