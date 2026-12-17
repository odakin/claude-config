#!/usr/bin/env bash
# ci-sibling-layout.test.sh — ci-sibling-layout.sh が、 並べた repo だけが在る配置・空の HOME・重ねた file だけの差を作ることの検査 (合成の repo、 network なし)
set -uo pipefail
TOOL="$(cd "$(dirname "$0")" && pwd)/ci-sibling-layout.sh"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0
ok() { PASS=$((PASS+1)); echo "  ok: $1"; }
ng() { FAIL=$((FAIL+1)); echo "  FAIL: $1"; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.org GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.org
G=(git -c core.hooksPath=/dev/null)
commit_all() { "${G[@]}" -C "$1" add -A && "${G[@]}" -C "$1" commit -qm x; }

for r in app lib secret; do mkdir "$TMP/$r"; git init -q "$TMP/$r"; echo v > "$TMP/$r/v"; done
cat > "$TMP/app/check.sh" <<'S'
{ [ -f ../lib/v ] && [ -f "$HOME/Claude/lib/v" ]; } || { echo "no lib"; exit 4; }
[ -e ../secret ] && { echo "secret is here"; exit 5; }
[ -z "${LEAK:-}" ] || { echo "env leaked"; exit 6; }
[ "$(ls -A "$HOME")" = Claude ] || { echo "HOME is not empty"; exit 7; }
grep -q old want && exit 9
exit 0
S
echo old > "$TMP/app/want"
for r in app lib secret; do commit_all "$TMP/$r"; done
echo new > "$TMP/app/want"; echo "exit 8" > "$TMP/app/check.sh"   # 未 commit の変更 2 つ (重ねるのは want だけ)

run() { LEAK=1 bash "$TOOL" --main "$TMP/app" "$@" 2>"$TMP/err" >"$TMP/out"; }
want_rc() {  # $1 = 期待の終了値、 $2 = 名、 残り = 引数
  local w="$1" n="$2" rc; shift 2
  run "$@"; rc=$?
  if [ "$rc" = "$w" ]; then ok "$n"; else ng "$n: rc=$rc ($w のはず) $(cat "$TMP/out" "$TMP/err")"; fi
}

want_rc 9 "commit 済みの中身で回る (隣と空の HOME は在り、 環境変数と未 commit の変更は入らない)" --sibling "$TMP/lib" -- bash check.sh
want_rc 0 "重ねた file だけが替わる (ほかの未 commit の変更は入らない)" --sibling "$TMP/lib" --overlay want -- bash check.sh
want_rc 0 "--compare でも終了値は重ねた後のもの" --sibling "$TMP/lib" --overlay want --compare -- bash check.sh
if grep -q "重ねる前 rc=9 / 重ねた後 rc=0" "$TMP/err"; then ok "--compare は重ねる前と後の終了値を並べる"; else ng "--compare の行が無い: $(cat "$TMP/err")"; fi
want_rc 4 "並べなかった隣の repo は無い" -- bash check.sh
want_rc 0 "--setup は同じ配置で先に回る" --setup 'echo made > made.txt' -- test -f made.txt
want_rc 2 "無い repo は 2 で止まる" --sibling "$TMP/nowhere" -- true
want_rc 2 "重ねる file が無ければ 2 で止まる" --overlay no-such -- true
if [ "$(git -C "$TMP/app" status --porcelain | wc -l | tr -d ' ')" = 2 ]; then ok "元の作業ツリーに触らない"; else ng "元の作業ツリーが変わった"; fi

echo "ci-sibling-layout.test: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
