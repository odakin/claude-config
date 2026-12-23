#!/usr/bin/env bash
# sync-root-entry.sh — <base>/CLAUDE.md と <base>/AGENTS.md (個人層の無い人の入口) を、 手で直していない時だけ今の雛形に揃える
#
# usage: sync-root-entry.sh [--base DIR]
#   --base DIR   入口の在る dir (既定 = claude-config の親)
#
# なぜ要るか: 入口は setup.sh が雛形 (templates/root-*.default) を写した file なので、 雛形を直して push しても
#   `git pull` では変わらず、 setup.sh を回し直した人にだけ届いていた (実測: 規約の索引への案内を雛形に足しても、
#   既に setup を済ませた人の Claude には見えない)。
#
# 何をするか (file ごと):
#   - 中身が、 過去に配った雛形のどれかと同じ      → 今の雛形に差し替える (手で直していない = 失うものが無い)
#   - それ以外 (手で直した / 個人層への symlink)   → 触らない。 索引 (conventions/INDEX.md) を名指していなければ 1 回だけ知らせる
#   - 無い                                          → 何もしない (置くのは setup.sh の Step 5a)
#   「過去に配った版」 は claude-config の git の履歴から引く (一覧を別に持たない)。 履歴の無い clone では今の版とだけ比べる
#   = 判断できない file は「手で直した」 の側に倒れる。
#   知らせた印は clone の .git の中 (root-entry-notice.<file 名>) に置く。 消せばもう 1 度出る。
#
# 呼び元 = scripts/sync-hook-settings.sh (setup.sh・post-merge hook・個人層の session 開始の 3 経路がそれを呼ぶ)。
#   post-merge hook の本文に直接書かない: hook の本文は setup.sh を回し直した人にしか届かないが、 hook が呼ぶ script は pull で届く。
#
# 試験 = scripts/sync-root-entry.test.sh。 bash 3.2 compatible。 失敗しても exit 0 (pull を止めない)。
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="$(dirname "$ROOT")"
while [ $# -gt 0 ]; do
  case "$1" in
    --base) BASE="${2:?--base に dir が要る}"; shift 2 ;;
    -h|--help) sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "sync-root-entry: 知らない引数: $1" >&2; exit 2 ;;
  esac
done

# git hook の中から呼ばれると、 呼んだ repo の GIT_DIR などが環境に残っている
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX

INDEX="conventions/INDEX.md"

# その雛形の、 今までに配った全部の版の blob id (今の作業ツリーの版を含む)
shipped_ids() {
  git -C "$ROOT" hash-object -- "$1" 2>/dev/null
  git -C "$ROOT" log --full-history -m --format= --raw --no-abbrev -- "$1" 2>/dev/null | awk '{print $3; print $4}'
}

sync_one() {
  local name="$1" template="$2" dest="$BASE/$1" id mark tmp
  [ -f "$ROOT/$template" ] && [ -f "$dest" ] || return 0
  if [ ! -L "$dest" ]; then
    cmp -s "$dest" "$ROOT/$template" && return 0
    # --path = 雛形と同じ改行の変換を通す (Windows の autocrlf で写した file も同じ id になる)
    id="$(git -C "$ROOT" hash-object --path="$template" -- "$dest" 2>/dev/null)"
    if [ -n "$id" ] && shipped_ids "$template" | grep -qxF -- "$id"; then
      tmp="$dest.tmp.$$"
      if cp "$ROOT/$template" "$tmp" && mv -f "$tmp" "$dest"; then
        echo "Updated: $dest (手で直していないので、 新しい雛形に揃えた)"
      else
        rm -f "$tmp"
      fi
      return 0
    fi
  fi
  grep -qF "$INDEX" "$dest" 2>/dev/null && return 0
  mark="$(git -C "$ROOT" rev-parse --absolute-git-dir 2>/dev/null)/root-entry-notice.$name"
  [ -e "$mark" ] && return 0
  : 2>/dev/null > "$mark" || return 0
  echo "$dest は手で書いた file なので触っていない。 規約の索引への案内が無い = 用事に合う規約に Claude / Codex が行き当たらない。"
  echo "  足すとよい 1 行: 用事を始める前に $ROOT/$INDEX を末尾まで読み、 用事に合う行の規約を開いてから始める。 (この知らせは 1 回だけ)"
}

sync_one CLAUDE.md templates/root-CLAUDE.md.default
sync_one AGENTS.md templates/root-AGENTS.md.default
exit 0
