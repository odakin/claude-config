#!/usr/bin/env bash
# pipe-writer-race-check.sh — hook の試験が、 hook が stdin を読まずに抜ける経路で pipe の書き手 (printf / python など) の終了値を hook の判定と読んで時々落ちる形を探す (書き手を遅らせた写しと元を比べる sweep / 負荷の下で繰り返す repeat / 候補の一覧 list)
#
# 規約 = conventions/hook-authoring.md#hook-stdin-pipe-sigpipe (直し方 = 書き手を pipeline の外に出す)
#
# 使い方:
#   pipe-writer-race-check.sh list   [--repo <dir>]
#       hook に pipe で入力を渡し、 かつ終了値を読む試験 (*.test.sh) の候補を 1 行ずつ出す (grep の近似 = 次の sweep に渡す)
#   pipe-writer-race-check.sh sweep  [--repo <dir>] [--rev <commit>] [--with <path>]... [--timeout <秒>] <試験>...
#       repo の <commit> (既定 HEAD) を一時 dir に書き出し、 各試験を「元のまま」 と「pipe へ書く側を 0.3 秒遅らせた写し」 で回して、
#       遅らせた写しでだけ出た失敗の行を出す。 遅らせると落ちる試験 = この形 (exit 1)。
#       --rev を付けないときは、 作業 tree の試験 file (と --with の file) を写しに重ねる = 未 commit の直しも確かめられる。
#       作業 tree には何も書かない (写しは一時 dir、 終わると消す)。 遅らせる書き手 = printf / echo / python3 / head / cat の
#       うち、 stdout が pipe で stdin が pipe でないもの (書き手の側だけ)。 env 経由の python・外部 command の書き手は遅れない。
#   pipe-writer-race-check.sh repeat [--repo <dir>] [--rev <commit>] [--runs <N>] [--load <L>] <試験>
#       試験を N 回 (既定 50) 回し、 落ちた回の数と、 落ちた行ごとの回数を出す。 --load で CPU を埋める process を L 本並べる
#       (既定 0)。 --rev を付けるとその版を一時 dir に書き出して回す (直す前の版の落ち方を数える)。 落ちた回があれば exit 1。
#   pipe-writer-race-check.sh --selftest
#
# 試験の失敗の行 = ❌ / FAIL / NG / not ok を含む行 (この repo の試験の書き方)。 sweep の判定:
#   ⚠️ 遅らせると落ちる (exit 1) / ✅ 遅らせても同じ / ❓ 元の写しで落ちる・遅らせた写しが時間切れ (判定できない)。
# 時間切れ = --timeout 秒 (既定 300)。 timeout か gtimeout が無ければ打ち切らない。
# 終了値: 0 = 見つからない / 1 = 見つかった (sweep・repeat) / 2 = 使い方の誤り・repo が読めない。
set -uo pipefail

FAIL_RE='❌|FAIL|NG|not ok'
PWRC_DIRS=(); PWRC_PIDS=()   # 終わるときに消す一時 dir と止める負荷の process (関数の local は EXIT の時には無い。 各 command は自分の分だけに置き換える = `$(…)` の subshell が親の dir を消さない)
cleanup() { kill ${PWRC_PIDS[@]+"${PWRC_PIDS[@]}"} 2>/dev/null; rm -rf ${PWRC_DIRS[@]+"${PWRC_DIRS[@]}"}; return 0; }

usage() { sed -n '2,/^set -uo pipefail$/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }
die() { echo "pipe-writer-race-check: $*" >&2; exit 2; }

# 遅らせた写しの先頭に足す関数 (試験の shell の中で、 書き手の側だけを遅らせる)
prelude() {
  command cat <<'EOF'
__pwrc_delay() { if [ -p /dev/stdout ] && [ ! -p /dev/stdin ]; then sleep "${PWRC_DELAY:-0.3}"; fi; }
printf() { __pwrc_delay; builtin printf "$@"; }
echo() { __pwrc_delay; builtin echo "$@"; }
python3() { __pwrc_delay; command python3 "$@"; }
head() { __pwrc_delay; command head "$@"; }
cat() { __pwrc_delay; command cat "$@"; }
EOF
}

with_timeout() {  # <秒> <command>...
  local s="$1"; shift
  if command -v timeout >/dev/null 2>&1; then timeout "$s" "$@"
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$s" "$@"
  else "$@"; fi
}

repo_root() {  # <dir か空>
  local r
  r="$(git -C "${1:-.}" rev-parse --show-toplevel 2>/dev/null)" || die "git の repo が読めない: ${1:-.}"
  printf '%s\n' "$r"
}

rel_path() {  # <repo> <path> -> repo からの相対 path
  case "$2" in
    /*) printf '%s\n' "${2#"$1"/}" ;;
    *) printf '%s\n' "$2" ;;
  esac
}

export_tree() {  # <repo> <rev> <dir>
  git -C "$1" archive "$2" | tar -x -C "$3" || die "書き出せない: $1 @ $2"
}

cmd_list() {
  local repo="" f
  while [ $# -gt 0 ]; do
    case "$1" in
      --repo) repo="$2"; shift 2 ;;
      *) die "list: 知らない引数 $1" ;;
    esac
  done
  repo="$(repo_root "$repo")"
  git -C "$repo" ls-files -- '*.test.sh' | while IFS= read -r f; do
    if grep -qE 'rc=\$\?|PIPESTATUS|; echo \$\?' "$repo/$f" \
       && grep -qE '\|[[:space:]]*(env [^|]*)?(bash|python3|sh|node)[[:space:]]+"?\$' "$repo/$f"; then
      printf '%s\n' "$f"
    fi
  done
}

cmd_sweep() {
  local repo="" rev="" tmo=300 withs=() tests=() work rel d o1 o2 r1 r2 new rc=0 w
  while [ $# -gt 0 ]; do
    case "$1" in
      --repo) repo="$2"; shift 2 ;;
      --rev) rev="$2"; shift 2 ;;
      --with) withs+=("$2"); shift 2 ;;
      --timeout) tmo="$2"; shift 2 ;;
      -*) die "sweep: 知らない引数 $1" ;;
      *) tests+=("$1"); shift ;;
    esac
  done
  [ "${#tests[@]}" -gt 0 ] || die "sweep: 試験の file を 1 つ以上渡す"
  repo="$(repo_root "$repo")"
  work="$(mktemp -d)"
  PWRC_DIRS=("$work"); trap cleanup EXIT
  export_tree "$repo" "${rev:-HEAD}" "$work"
  if [ -z "$rev" ]; then
    for w in ${withs[@]+"${withs[@]}"} "${tests[@]}"; do
      w="$(rel_path "$repo" "$w")"
      [ -f "$repo/$w" ] || continue
      mkdir -p "$work/$(dirname "$w")"
      command cp -p "$repo/$w" "$work/$w"
    done
  fi
  for rel in "${tests[@]}"; do
    rel="$(rel_path "$repo" "$rel")"
    if [ ! -f "$work/$rel" ]; then
      echo "❓ ${rel}: 写しに無い"; rc=1; continue
    fi
    d="$work/${rel%.sh}.pwrc-delayed.sh"
    { sed -n 1p "$work/$rel"; prelude; sed -n '2,$p' "$work/$rel"; } > "$d"
    o1="$work/.pwrc-o1"; o2="$work/.pwrc-o2"
    (cd "$work" && with_timeout "$tmo" bash "$work/$rel" </dev/null >"$o1" 2>&1); r1=$?
    (cd "$work" && with_timeout "$tmo" bash "$d" </dev/null >"$o2" 2>&1); r2=$?
    new="$(grep -E "$FAIL_RE" "$o2" | grep -vxF -f <(grep -E "$FAIL_RE" "$o1" || true) || true)"
    if [ "$r1" -ne 0 ]; then
      echo "❓ ${rel}: 元の写しで落ちる (rc=${r1}) = 判定できない"
    elif [ "$r2" -eq 124 ]; then
      echo "❓ ${rel}: 遅らせた写しが ${tmo} 秒で時間切れ = 判定できない"
    elif [ -n "$new" ] || [ "$r2" -ne 0 ]; then
      echo "⚠️ ${rel}: 書き手を遅らせると落ちる (rc=${r2})"
      [ -n "$new" ] && printf '%s\n' "$new" | sed 's/^/    /'
      rc=1
    else
      echo "✅ ${rel}: 遅らせても同じ"
    fi
    rm -f "$d" "$o1" "$o2"
  done
  return "$rc"
}

cmd_repeat() {
  local repo="" rev="" runs=50 load=0 test="" root work="" ok=0 bad=0 out i lines=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --repo) repo="$2"; shift 2 ;;
      --rev) rev="$2"; shift 2 ;;
      --runs) runs="$2"; shift 2 ;;
      --load) load="$2"; shift 2 ;;
      -*) die "repeat: 知らない引数 $1" ;;
      *) [ -z "$test" ] || die "repeat: 試験は 1 つ"; test="$1"; shift ;;
    esac
  done
  [ -n "$test" ] || die "repeat: 試験の file を渡す"
  PWRC_DIRS=(); PWRC_PIDS=()
  if [ -n "$rev" ]; then
    repo="$(repo_root "$repo")"
    work="$(mktemp -d)"
    PWRC_DIRS=("$work"); trap cleanup EXIT
    export_tree "$repo" "$rev" "$work"
    root="$work"; test="$(rel_path "$repo" "$test")"
  else
    root="."
  fi
  [ -f "$root/$test" ] || die "repeat: 試験が無い: $test"
  trap cleanup EXIT
  for i in $(seq 1 "$load"); do yes >/dev/null & PWRC_PIDS+=($!); done
  for i in $(seq 1 "$runs"); do
    if out="$(cd "$root" && bash "$test" </dev/null 2>&1)"; then
      ok=$((ok + 1))
    else
      bad=$((bad + 1))
      lines="${lines}$(grep -E "$FAIL_RE" <<< "$out" || echo '(失敗の行なし)')
"
    fi
  done
  echo "runs=${runs} load=${load} 通った=${ok} 落ちた=${bad}"
  [ -n "$lines" ] && printf '%s' "$lines" | sort | uniq -c | sort -rn | sed 's/^/  /'
  [ "$bad" -eq 0 ]
}

cmd_selftest() {
  local t out rc fails=0
  t="$(mktemp -d)"
  PWRC_DIRS=("$t"); trap cleanup EXIT
  git -C "$t" init -q
  git -C "$t" config user.email t@example.invalid
  git -C "$t" config user.name t
  # stdin を読まずに抜ける hook。 0.1 秒待つ = 遅らせない書き手は必ず先に書き終え (selftest 自体が揺れない)、
  # 0.3 秒遅らせた書き手は必ず閉じた pipe に書く
  printf '#!/usr/bin/env bash\nsleep 0.1\nexit 0\n' > "$t/hook.sh"
  command cat > "$t/racy.test.sh" <<'EOF'
#!/usr/bin/env bash
set -uo pipefail
H="$(cd "$(dirname "$0")" && pwd)/hook.sh"
printf '%s' '{"x":1}' | bash "$H"; rc=$?
[ "$rc" = 0 ] && echo "✅ pass" || echo "❌ rc=$rc"
[ "$rc" = 0 ]
EOF
  command cat > "$t/fixed.test.sh" <<'EOF'
#!/usr/bin/env bash
set -uo pipefail
H="$(cd "$(dirname "$0")" && pwd)/hook.sh"
bash "$H" < <(printf '%s' '{"x":1}'); rc=$?
[ "$rc" = 0 ] && echo "✅ pass" || echo "❌ rc=$rc"
[ "$rc" = 0 ]
EOF
  git -C "$t" add -A && git -C "$t" commit -q -m init
  out="$(cmd_sweep --repo "$t" --timeout 60 racy.test.sh fixed.test.sh)"; rc=$?
  check() { if eval "$2"; then echo "ok: $1"; else echo "FAIL: $1"; fails=$((fails + 1)); fi; }
  check "sweep は pipe の書き手の試験を見つける" '[[ "$out" == *"⚠️ racy.test.sh"* ]]'
  check "sweep は process substitution の試験を見つけない" '[[ "$out" == *"✅ fixed.test.sh"* ]]'
  check "見つけたら exit 1" '[ "$rc" = 1 ]'
  out="$(cmd_list --repo "$t")"
  check "list は pipe で渡す試験を挙げる" '[[ "$out" == *racy.test.sh* ]]'
  out="$(cd "$t" && cmd_repeat --runs 3 fixed.test.sh)"; rc=$?
  check "repeat は通る試験で exit 0" '[ "$rc" = 0 ] && [[ "$out" == *"落ちた=0"* ]]'
  echo "selftest: $([ "$fails" = 0 ] && echo PASS || echo "${fails} FAIL")"
  [ "$fails" = 0 ]
}

case "${1:-}" in
  list) shift; cmd_list "$@" ;;
  sweep) shift; cmd_sweep "$@" ;;
  repeat) shift; cmd_repeat "$@" ;;
  --selftest) cmd_selftest ;;
  -h|--help|"") usage; [ -n "${1:-}" ] ;;
  *) die "知らない subcommand: $1 (--help)" ;;
esac
