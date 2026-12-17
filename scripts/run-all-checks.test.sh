#!/usr/bin/env bash
# run-all-checks.test.sh — run-all-checks.sh を CHECKS_SHARD で分けたとき、 検査が抜けも重なりもせず全部に割り当たることの検査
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

echo "run-all-checks.test: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
