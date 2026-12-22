#!/usr/bin/env bash
# sealed-sandbox.sh — sourceable: この session が封じた作業場 (盲検の判定の窓) で始まったかを見分ける (説明と python の版 = 同じ dir の sealed_sandbox.py。 その --selftest が両方の答えを照らす)
#
# 使い方 (一覧や促しを出す SessionStart・prompt・turn の終わりの hook の頭、 stdin を読む前):
#   . "<claude-config>/scripts/lib/sealed-sandbox.sh" 2>/dev/null && sealed_sandbox_quiet && exit 0
# 封じていない session では外部の command を起こさない (毎回の hook に載るため)。 道具の呼び出しの前に走る守りには使わない。

# sealed_sandbox_of <dir> — dir か祖先の CLAUDE.md / AGENTS.md の 1 行目が「# Isolated … sandbox」 なら 0
sealed_sandbox_of() {
  local d="$1" n first
  case "$d" in /*) ;; *) return 1 ;; esac
  while :; do
    for n in CLAUDE.md AGENTS.md; do
      if [ -f "$d/$n" ] && [ -r "$d/$n" ]; then
        first=""
        IFS= read -r first < "$d/$n" || true
        first="${first%$'\r'}"
        case "$first" in "# Isolated "*sandbox) return 0 ;; esac
      fi
    done
    if [ -z "$d" ] || [ "$d" = "/" ]; then return 1; fi
    d="${d%/*}"
  done
}

# sealed_sandbox_session — session を始めたフォルダ (CLAUDE_PROJECT_DIR、 無ければ今の dir) で見る
sealed_sandbox_session() {
  sealed_sandbox_of "${CLAUDE_PROJECT_DIR:-$PWD}"
}

# sealed_sandbox_quiet — 封じた作業場なら、 渡された入力を読み切って 0 (読まずに抜けると書き手が SIGPIPE を受ける)
sealed_sandbox_quiet() {
  sealed_sandbox_session || return 1
  [ -t 0 ] || cat >/dev/null 2>&1 || true
  return 0
}
