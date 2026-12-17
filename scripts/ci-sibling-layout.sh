#!/usr/bin/env bash
# ci-sibling-layout.sh — 隣の repo を読む repo の CI の配置 (本体 + workflow が clone する隣の repo だけ + 空の HOME) を手元の一時 dir に作り、 その中で command を回す
#
# 自身の検査 = ci-sibling-layout.test.sh / 規約 = conventions/debugging-discipline.md#linux-only-environment-shapes
#
# 使い方:
#   ci-sibling-layout.sh --main DIR [--sibling DIR]... [--overlay PATH]... [--compare] [--path-prepend DIR]
#                        [--link NAME] [--setup 'CMD'] [--keep] -- CMD [ARG...]
#   例 (落ちた試験を CI の配置で再現し、 直した file だけを重ねて前後を比べる):
#     ci-sibling-layout.sh --main ~/Claude/app --sibling ~/Claude/lib --path-prepend /tmp/venv312/bin \
#       --overlay scripts/x.py --compare -- bash scripts/run-all-checks.sh
#
# 何をするか:
# - <一時 dir>/work/<repo 名> に、 --main と --sibling の HEAD を `git clone --shared` で並べ、 <一時 dir>/home/<NAME>
#   (既定 Claude) を work への link にする = `<repo>/../<隣>` と `$HOME/<NAME>/<隣>` の両方の読み方が通る。 clone なので
#   git-crypt の file は暗号文のまま、 並べなかった repo は無い = runner と同じ欠け方になる。
# - `env -i` で HOME・PATH (--path-prepend を先頭に)・TMPDIR・LANG=C.UTF-8・TZ=UTC・CI=true・GIT_CONFIG_NOSYSTEM=1 だけを渡し、
#   本体の root で CMD を回す。 --setup は CMD の前に同じ環境で 1 回回す (workflow の準備の段に当たるもの)。
# - --overlay = 本体の作業ツリーのその file だけを写しに重ねる (他の session の未 commit の変更を持ち込まない)。
# - --compare = 重ねる前の写しでも同じ CMD を回し、 両方の終了値を出す。 写しの置き場 (一時 dir) のせいで元から落ちる試験を、
#   自分の変更で落ちた試験と取り違えないため (実測: 重ねた後に落ちた 2 本が、 重ねる前の写しでも同じ数だけ落ちた)。
#
# ci-local-repro.sh との分担: あちらは 1 つの repo を commit ごと・userland ごとに回す。 こちらは隣の repo の有無で変わる試験を見る。
# 限界: OS は手元のまま (macOS なら BSD の道具)。 runner の浅い clone と違い履歴は全部在る。 実行中に元の repo で gc --prune しない。
# exit: CMD (重ねた後) の終了値 / 2 = 使い方・git の誤り。 bash 3.2 compatible。
set -u

usage() { sed -n '/^# 使い方:/,/^# 何をするか/p' "$0" | sed '$d; s/^# \{0,1\}//' >&2; exit 2; }
die() { echo "ci-sibling-layout: $*" >&2; exit 2; }

MAIN=""; LINK="Claude"; PRE=""; SETUP=""; KEEP=0; COMPARE=0; before=""
SIBS=(); OVER=(); NS=0; NO=0
while [ $# -gt 0 ]; do
  case "$1" in
    --main) [ $# -ge 2 ] || usage; MAIN="$2"; shift 2 ;;
    --sibling) [ $# -ge 2 ] || usage; SIBS[$NS]="$2"; NS=$((NS+1)); shift 2 ;;
    --overlay) [ $# -ge 2 ] || usage; OVER[$NO]="$2"; NO=$((NO+1)); shift 2 ;;
    --path-prepend) [ $# -ge 2 ] || usage; PRE="$2:"; shift 2 ;;
    --link) [ $# -ge 2 ] || usage; LINK="$2"; shift 2 ;;
    --setup) [ $# -ge 2 ] || usage; SETUP="$2"; shift 2 ;;
    --compare) COMPARE=1; shift ;;
    --keep) KEEP=1; shift ;;
    --) shift; break ;;
    *) usage ;;
  esac
done
{ [ -n "$MAIN" ] && [ $# -gt 0 ]; } || usage

T="$(mktemp -d "${TMPDIR:-/tmp}/ci-sibling-layout.XXXXXX")" || die "一時 dir を作れない"
T="$(cd "$T" && pwd -P)"
if [ "$KEEP" = 1 ]; then echo "写し = $T (--keep)" >&2; else trap 'rm -rf "$T"' EXIT; fi
mkdir -p "$T/work" "$T/home" "$T/tmp"
ln -s "$T/work" "$T/home/$LINK"

clone() {  # $1 = 元の repo → work/<名>。 手元の hook・template は持ち込まない
  local src
  src="$(cd "$1" 2>/dev/null && git rev-parse --show-toplevel 2>/dev/null)" || die "git の repo でない: $1"
  git -c core.hooksPath=/dev/null clone -q --shared --template= "$src" "$T/work/$(basename "$src")" \
    || die "clone に失敗: $src"
  echo "$src"
}
SRC="$(clone "$MAIN")" || exit 2
i=0; while [ "$i" -lt "$NS" ]; do clone "${SIBS[$i]}" >/dev/null || exit 2; i=$((i+1)); done
ROOT="$T/work/$(basename "$SRC")"

in_layout() {
  (cd "$ROOT" && env -i HOME="$T/home" PATH="${PRE}/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
    TMPDIR="$T/tmp" LANG=C.UTF-8 TZ=UTC CI=true USER="${USER:-ci}" GIT_CONFIG_NOSYSTEM=1 "$@")
}

if [ -n "$SETUP" ]; then in_layout bash -c "$SETUP" || die "--setup が失敗した"; fi
if [ "$COMPARE" = 1 ]; then in_layout "$@"; before=$?; fi
i=0
while [ "$i" -lt "$NO" ]; do
  f="${OVER[$i]}"; i=$((i+1))
  [ -f "$SRC/$f" ] || die "--overlay の file が本体に無い: $f"
  { mkdir -p "$ROOT/$(dirname "$f")" && cp -p "$SRC/$f" "$ROOT/$f"; } || die "重ねられない: $f"
done
in_layout "$@"; rc=$?
if [ "$COMPARE" = 1 ]; then echo "ci-sibling-layout: 重ねる前 rc=$before / 重ねた後 rc=$rc (重ねた file $NO 件)" >&2; fi
exit "$rc"
