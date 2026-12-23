#!/usr/bin/env bash
# repo-sync-sweep.sh — <root>/*/ の git repo を並列 fetch し behind-only は自動で最新化する engine (tracked-dirty は upstream と同じ file が無ければ stash せずに ff、 ff が断ったときだけ stash→ff-merge→pop、 並列起動は repo 単位の lock で排他、 手当ての要る repo は 1 行ずつ返す)
#
# 呼び出し側 = SessionStart hook (個人層) / 手動の一括 pull。 整形と surface は呼び出し側が持つ
# (本 engine は tab 区切りの行を返すだけ)。 test = scripts/repo-sync-sweep.test.sh
#
# 使い方:
#   repo-sync-sweep.sh [--root DIR] [--all]
#
# 出力 (stdout、 1 行 = "<種別><TAB><本文>"、 該当が無ければ何も出さない):
#   P  自動で最新化した
#   A  手当てが要る (diverged / ff 失敗 / fetch 未完了 / pop conflict / stash の空振り 等)
#   U  未 push の local commit (behind==0 ∧ ahead>0。 push はしない)
#   L  並列の sweep と重なった (lock 中で skip した / 古い lock を除去した)
#   --all の時だけ: S = 最新で何もしていない / N = upstream 未設定
# exit は常に 0 (= fail-open。 呼び出し側は A 行の有無で判断する)。
#
# 射程 = <root>/*/.git の 1 階層 (既定 root = $CLAUDE_SYNC_SWEEP_ROOT か ~/Claude)。
# upstream の無い repo は触らない。
#
# 状態ごとの処理:
#   behind>0 ∧ ahead==0 ∧ tracked-clean  → merge --ff-only @{u}
#   behind>0 ∧ ahead==0 ∧ tracked-dirty  → stash → merge --ff-only → pop。 merge 失敗なら pop して戻す /
#                                           pop conflict は自動解決せず所在と手順を出す / merge・rebase
#                                           進行中は触らない / CLAUDE_SYNC_AUTOSTASH=0 で A 行のみに戻す /
#                                           未 commit の変更と upstream の変更が同じ file に当たるなら
#                                           stash せず、 まず道具 (intersect-sync.py --auto) で解く = 重なった file を
#                                           upstream が全部含み・30 分以上書かれていない時だけ → P 行。 解けなければ
#                                           A 行 (= 持ち主の commit 待ち、 試走の結果と道具が解かなかった理由を添える)
#   ff が upstream と同じ名前の untracked の写しで止まる → 写しが upstream と同じ中身・30 分以上書かれていない時だけ
#                                           道具が消して ff → P 行 (中身が違えば A 行)。 止める = CLAUDE_SYNC_SWEEP_AUTO_INTERSECT=0
#   ff が index.lock で止まる             → 同じ道具に渡す。 落ちた git の残りと確かめられる lock (空・1 時間より古い・開いている
#                                           process なし・その repo で git が動いていない) だけを repo の外へ移して ff → P 行。
#                                           確かめられない lock は A 行 (理由を添える)。 判定は道具の側 (lib/intersect_sync.dead_index_lock)
#   behind>0 ∧ ahead>0 (diverged)       → 履歴が書き換えられた (force-push) repo なら層1 lib/git_rewrite_follow.py で
#                                           中身で揃える (対応表 / tree の一致だけで判定、 reset --keep = 未 commit は保つ、
#                                           pull / merge / rebase はしない) → P 行。 揃えられない (手元にしか無い中身) なら
#                                           A 行のみ (勝手な merge commit は作らない)。 lock の内側で行う。 書き換えの痕跡の
#                                           無い通常の分岐は、 手元にだけ在る commit の数・最古の古さと解き方の節
#                                           (conventions/multi-session-coordination.md#ordinary-divergence-replay) を A 行で出す
#   behind==0 ∧ ahead>0                  → U 行のみ
#   behind>0 で、 upstream の暗号化 file を手元の git-crypt の鍵で復号できない → A 行のみ (鍵が付け替えられた。 ff すると
#                                           復号に失敗し、 作業 tree の file が消えたまま止まる = 動かす前に試しに復号する)
#   fetch が終わらなかった repo         → A 行 (behind 判定が古い ref 由来で当てにならない)
#
# 並列に起動されたときの安全 (規約の正本 = conventions/hook-authoring.md#cross-session-hook-concurrency、
# conventions/multi-session-coordination.md#stash-push-noop / #concurrent-fetch-ref-lock / #pull-fetch-head-race /
# #autostash-foreign-wip):
#   - HEAD / tree を書き換える区間だけを repo 単位の mkdir lock (<git common dir>/claude-sync-sweep.lock)
#     の内側で行い、 取った後に状態を読み直す。 lock 中の repo は待たずに skip して L 行
#   - 古い lock (holder の pid 死亡 / 取得から LOCK_STALE 秒超) は rename で除去して取り直し、 L 行
#   - stash は message の固有 tag で自分のものか確かめ、 sha から引いた ref で pop する。
#     「stash に残っている」 は stash list で確かめてから言う
#   - 同時 fetch の ref lock 衝突 (timeout 以外の失敗) は 1 秒おいて 1 回再試行
#   - fetch の成功を marker に残して不在で検出 (= 打ち切りを「同期済み」 に化けさせない)
#   - GIT_TERMINAL_PROMPT=0 + ssh BatchMode + fetch 8 秒 + 全体 25 秒の watchdog で hang しない
#   - 8 秒で timeout した repo は detach した fetch を裏で投げて完走させる (= 次 session で
#     解消。 打ち切りのままだと delta が育って二度と追いつけない ratchet になる。 _bg_fetch)
#
# env:
#   CLAUDE_SYNC_SWEEP_ROOT         --root の既定
#   CLAUDE_SYNC_AUTOSTASH=0        tracked-dirty を stash しない (A 行のみ)
#   CLAUDE_SYNC_SWEEP_LOCK_STALE   lock を古いとみなす秒数 (既定 300)
#   CLAUDE_SYNC_SWEEP_FRESH_MIN    この分のうちに別の sweep が fetch し終えた repo は、 fetch し直さない (既定 0 = いつも fetch。
#                                  分類と最新化は毎回する)。 session の開始のたびに回す呼び出し側が渡す = 窓がいくつも続けて始まると、
#                                  全 repo の fetch が窓の数だけ重なり、 1 本を使い回す SSH の接続の上限に当たって、 ほかの git まで遅く
#                                  なった (実測: ほとんどが、 直近の 10 分に取り終えた repo の取り直しだった)
#   CLAUDE_SYNC_SWEEP_BG=0         timeout した repo の裏 fetch を投げない (kill switch)
#   CLAUDE_SYNC_SWEEP_FOLLOWER     diverged を中身で揃える engine の path (既定 = 同じ dir の git-rewrite-follow.py、
#                                  無ければ <root>/claude-config/scripts/ の同名。 存在しない path を渡すと従来の A 行だけ)
#   CLAUDE_SYNC_SWEEP_FOLLOW_MAPS  追従の対応表 (old new) の glob を空白区切りで (層3 が書き換えの記録の dir を渡す用)
#   CLAUDE_SYNC_SWEEP_INTERSECT    「未 commit の変更が upstream と同じ file に当たる」 repo で読むだけの試走をする engine の path
#                                  (既定 = 同じ dir の intersect-sync.py、 無ければ <root>/claude-config/scripts/ の同名。 存在しない
#                                  path を渡すと試走しない)。 結果は A 行の末尾に 1 句と machine-local の記録だけ = repo には書かない
#                                  (2026-12-01 から同じ engine の --auto も呼ぶ = 安全と分かる形だけ解く。 下の
#                                  CLAUDE_SYNC_SWEEP_AUTO_INTERSECT)
#   CLAUDE_SYNC_SWEEP_AUTO_INTERSECT=0  自動の解き方 (intersect-sync.py --auto) を呼ばない = 試走の 1 句と A 行だけに戻す
#   CLAUDE_SYNC_SWEEP_TEST=1 の時だけ効く (test で並走の窓を決定的に開ける):
#     CLAUDE_SYNC_SWEEP_TEST_HOLD_PRE / _POST  stash push の直前 / 直後に lock を持ったまま止まる秒数
#     CLAUDE_SYNC_SWEEP_TEST_HOLD_MARK          止まり始めた時に作る file (test はこれを待つ = stash の有無や秒数で待つと、 本体が
#                                               自分の stash を読む前に割り込む回がある)
#     CLAUDE_SYNC_SWEEP_TEST_SKIP_OVERLAP=1     同じ file に当たる検査を外す (pop conflict の経路を test するため)

# fail-open 最優先のため set -e は使わない (= 途中の error で呼び出し側を止めない)。

ROOT="${CLAUDE_SYNC_SWEEP_ROOT:-$HOME/Claude}"
_ALL=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --root)
      if [ "$#" -lt 2 ]; then printf 'A\trepo-sync-sweep: --root に値が無い\n'; exit 0; fi
      ROOT="$2"; shift 2 ;;
    --root=*) ROOT="${1#--root=}"; shift ;;
    --all) _ALL=1; shift ;;
    -h|--help) sed -n '2,/^$/{s/^# \{0,1\}//;p;}' "$0"; exit 0 ;;
    *) printf 'A\trepo-sync-sweep: 不明な引数 %s (--help)\n' "$1"; exit 0 ;;
  esac
done

[ -d "$ROOT" ] || exit 0
command -v git >/dev/null 2>&1 || exit 0

# diverged を中身で揃える engine (層1 lib/git_rewrite_follow.py の CLI)。 本 script が remote-tracking ref から一時 file で
# 実行されている時 (呼び元の hook がそうする) は同じ dir に無いので、 root の下の本 repo の checkout を見る
_FOLLOWER="${CLAUDE_SYNC_SWEEP_FOLLOWER:-}"
if [ -z "$_FOLLOWER" ]; then
  _FOLLOWER="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)/git-rewrite-follow.py"
  [ -f "$_FOLLOWER" ] || _FOLLOWER="$ROOT/claude-config/scripts/git-rewrite-follow.py"
fi
[ -f "$_FOLLOWER" ] || _FOLLOWER=""
_INTERSECT="${CLAUDE_SYNC_SWEEP_INTERSECT:-}"
if [ -z "$_INTERSECT" ]; then
  _INTERSECT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)/intersect-sync.py"
  [ -f "$_INTERSECT" ] || _INTERSECT="$ROOT/claude-config/scripts/intersect-sync.py"
fi
[ -f "$_INTERSECT" ] || _INTERSECT=""

# 手順の表示用 (= $HOME 配下なら ~ で書く)
_DISP="$ROOT"
case "$ROOT" in "$HOME"/*) _DISP="~${ROOT#"$HOME"}" ;; esac

export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes -o ConnectTimeout=5}"

# timeout binary 解決 (= macOS は GNU timeout 不在のことがある、 coreutils の gtimeout を
# fallback、 どちらも無ければ素通し実行)
_TIMEOUT_BIN=""
if command -v timeout >/dev/null 2>&1; then _TIMEOUT_BIN="timeout"
elif command -v gtimeout >/dev/null 2>&1; then _TIMEOUT_BIN="gtimeout"; fi
_t() {  # _t <seconds> <cmd...>
  local d="$1"; shift
  if [ -n "$_TIMEOUT_BIN" ]; then "$_TIMEOUT_BIN" "$d" "$@"; else "$@"; fi
}

# ---------- timeout した repo を裏で完走させる (= ratchet 断ち) ----------
# 8s で kill された fetch は部分 pack を残さない (= 進捗ゼロ)。 delta が 8s 分を超えた
# repo は次 session も同じだけ失敗し、 待つ間に delta が育つので **二度と追いつけない**
# (= 人が手で fetch するまで解けない ratchet)。 2026-09-12 に実測: 論文 PDF を commit
# している或る共同研究 repo で 4 日分 137 commits / PDF 234 MB が溜まり、 毎 session の
# sweep が進捗 0 のまま、 手動 fetch に 32 秒かかる状態になっていた。
# そこで **timeout したときだけ** detach した fetch を投げる。 session は待たない
# (= 開始レイテンシは不変)、 裏で完走するので次の session は差分ゼロで終わる。
#   - lock dir で二重起動を防ぐ (= session ごとに積み上がらない)
#   - 30 分以上古い lock は stale (kill / panic の置き去り) とみなして奪う
#   - macOS に setsid は無いので nohup + & で detach。 暴走しないよう自身も 900s で bound
_bg_fetch() {
  [ "${CLAUDE_SYNC_SWEEP_BG:-1}" = "1" ] || return 0
  _bgrepo="$1"
  _bglock="$_bgrepo/.git/claude-bg-fetch.lock"
  if ! mkdir "$_bglock" 2>/dev/null; then
    [ -n "$(find "$_bglock" -maxdepth 0 -mmin +30 2>/dev/null)" ] || return 0
    rm -rf "$_bglock" 2>/dev/null
    mkdir "$_bglock" 2>/dev/null || return 0
  fi
  [ -n "$_FETCHOK" ] && : > "$_FETCHOK/.bg-$(basename "$_bgrepo")" 2>/dev/null
  nohup sh -c '
    cd "$1" 2>/dev/null || { rmdir "$2" 2>/dev/null; exit 0; }
    if [ -n "$3" ]; then "$3" 900 git fetch -q 2>/dev/null; else git fetch -q 2>/dev/null; fi && : > .git/claude-sync-sweep.fetched
    rmdir "$2" 2>/dev/null
  ' _ "$_bgrepo" "$_bglock" "$_TIMEOUT_BIN" >/dev/null 2>&1 &
  return 0
}

# ---------- 1. 並列 fetch (= 全体 watchdog で hang を防ぐ) ----------
# fetch の成功だけを marker file に残す。 per-fetch timeout と全体 watchdog の kill を黙って
# 潰すと、 fetch が終わらなかった repo は remote ref が古いまま分類に渡り behind=0 = 「同期済み」
# に見える (= pull されず報告もされない)。 kill された子は自分で marker を書けないので、
# 「失敗を記録」 でなく「成功を記録 → 不在で検出」 の向きにする。
_FETCHOK="$(mktemp -d 2>/dev/null)" || _FETCHOK=""
# 終了時の後始末 = 一時 dir + この process が取った repo lock の解放。 lock は classify の
# subshell が取るが subshell には EXIT trap が継がれないので、 取った path を $_FETCHOK/.locks に
# 書いておき、 ここで owner の pid が自分のものだけ消す (SIGKILL だけは残るので stale 判定で拾う)。
_cleanup() {
  if [ -n "$_FETCHOK" ] && [ -f "$_FETCHOK/.locks" ]; then
    while IFS= read -r _lk; do
      case "$(cat "$_lk/owner" 2>/dev/null)" in "$$ "*) rm -rf "$_lk" 2>/dev/null ;; esac
    done < "$_FETCHOK/.locks"
  fi
  [ -n "$_FETCHOK" ] && rm -rf "$_FETCHOK" 2>/dev/null
  return 0
}
trap _cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
# 全 repo の fetch を上限なしで並列に起動する (実測: 平常の負荷では上限なしが最速で、 並列数を絞るほど遅い)。
# 重い機械の session 開始で fetch がほぼ全部打ち切られるのは、 並列の fetch 同士でなく session 開始の hook 群・
# 並走 session を含む機械全体の負荷による (同じ機械で負荷が引いた後は同じ repo 群が数秒で全部終わる) =
# 並列数に上限を付けても直らず、 平常時を遅くするだけ。 取り残しは fetch 未完了として出る → 手で pull-all。
_FRESH_MIN="${CLAUDE_SYNC_SWEEP_FRESH_MIN:-0}"
case "$_FRESH_MIN" in ''|*[!0-9]*) _FRESH_MIN=0 ;; esac
for gd in "$ROOT"/*/.git; do
  [ -e "$gd" ] || continue
  repo="${gd%/.git}"
  (
    cd "$repo" 2>/dev/null || exit 0
    git rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1 || exit 0
    # 同じ repo を 2 process が同時に fetch すると remote-tracking ref の更新 lock が衝突して
    # 片方が即失敗する (multi-session-coordination.md#concurrent-fetch-ref-lock)。 timeout 以外の
    # 失敗は 1 秒おいて 1 回だけ取り直す (= 相手の fetch はその間に終わっている)。
    _ok=0
    # 取り終えた時だけ付ける印 (FETCH_HEAD は失敗した fetch でも新しくなるので使えない)
    _stamp="$(git rev-parse --git-common-dir 2>/dev/null)/claude-sync-sweep.fetched"
    if [ "$_FRESH_MIN" -gt 0 ] && [ -n "$(find "$_stamp" -maxdepth 0 -mmin "-$_FRESH_MIN" 2>/dev/null)" ]; then
      [ -n "$_FETCHOK" ] && : > "$_FETCHOK/$(basename "$repo")" 2>/dev/null
      exit 0
    fi
    if _t 8 git fetch -q 2>/dev/null; then _ok=1
    else
      case "$?" in
        124|137|143) _bg_fetch "$repo" ;;
        *) sleep 1
           if _t 8 git fetch -q 2>/dev/null; then _ok=1
           else case "$?" in 124|137|143) _bg_fetch "$repo" ;; esac
           fi ;;
      esac
    fi
    [ "$_ok" = 1 ] && : > "$_stamp" 2>/dev/null
    [ "$_ok" = 1 ] && [ -n "$_FETCHOK" ] && : > "$_FETCHOK/$(basename "$repo")" 2>/dev/null
  ) &
done

# 全 fetch を待つが、 timeout 不在環境でも total を bound する watchdog 付き
_deadline=$(( $(date +%s) + 25 ))
while :; do
  _running="$(jobs -rp 2>/dev/null | wc -l | tr -d ' ')"
  [ "${_running:-0}" -eq 0 ] && break
  if [ "$(date +%s)" -ge "$_deadline" ]; then
    # straggler を kill して先へ (= その repo は marker 不在で「fetch 未完了」 と報告される)
    kill $(jobs -rp 2>/dev/null) 2>/dev/null || true
    break
  fi
  sleep 0.3
done

# ---------- 2. 分類 + 安全な自動最新化 ----------
# 並走ロック: lock = <git common dir>/claude-sync-sweep.lock (= stash は worktree 間で共有なので
# common dir)。 中身 owner = "<pid> <epoch> <乱数>"。 持ち主の pid が死んでいるか、 取得から
# $_LOCK_STALE 秒を超えたら古い lock とみなして除去し取り直す (除去した事実も L 行で出す)。
_LOCK_STALE="${CLAUDE_SYNC_SWEEP_LOCK_STALE:-300}"
_LOCK_MINE=""; _LOCK_HOLDER=""; _LOCK_BROKE=""

_lock_take() {  # mkdir に成功した直後に呼ぶ: owner を書き、 §1 の後始末 list に載せる
  _LOCK_MINE="$$ $(date +%s) $RANDOM"
  printf '%s\n' "$_LOCK_MINE" > "$1/owner" 2>/dev/null
  [ -n "$_FETCHOK" ] && printf '%s\n' "$1" >> "$_FETCHOK/.locks" 2>/dev/null
  return 0
}
_lock_acquire() {  # _lock_acquire <lockdir>: 0 = 取得 / 1 = 生きた holder が居る ($_LOCK_HOLDER)
  local lk="$1" owner opid otime now stale=0 tmp
  _LOCK_MINE=""; _LOCK_HOLDER=""; _LOCK_BROKE=""
  if mkdir "$lk" 2>/dev/null; then _lock_take "$lk"; return 0; fi
  owner="$(cat "$lk/owner" 2>/dev/null)"
  if [ -n "$owner" ]; then
    opid="$(printf '%s\n' "$owner" | awk '{print $1}')"
    otime="$(printf '%s\n' "$owner" | awk '{print $2}')"
    now="$(date +%s)"
    if ! kill -0 "$opid" 2>/dev/null; then
      stale=1
    else
      case "$otime" in
        ''|*[!0-9]*) stale=1 ;;
        *) [ "$(( now - otime ))" -gt "$_LOCK_STALE" ] 2>/dev/null && stale=1 ;;
      esac
    fi
  else
    # owner 未記入 = mkdir 直後 (= 生きている) か書く前に落ちた残骸。 5 分より古い時だけ残骸扱い
    [ -n "$(find "$lk" -maxdepth 0 -mmin +5 2>/dev/null)" ] && stale=1
  fi
  if [ "$stale" -eq 1 ]; then
    # 除去は rename で原子的に行い、 動かした中身が「古いと判定した owner」 と一致した時だけ消す
    # (= 判定から除去までの間に別 process が取り直した新しい lock を消さない。 不一致なら戻して譲る)
    tmp="$lk.stale.$$.$RANDOM"
    if mv "$lk" "$tmp" 2>/dev/null; then
      if [ "$(cat "$tmp/owner" 2>/dev/null)" = "$owner" ]; then
        rm -rf "$tmp" 2>/dev/null
        if mkdir "$lk" 2>/dev/null; then
          _lock_take "$lk"; _LOCK_BROKE="${owner:-owner 未記入}"; return 0
        fi
      else
        mv "$tmp" "$lk" 2>/dev/null
      fi
    fi
    owner="$(cat "$lk/owner" 2>/dev/null)"
  fi
  _LOCK_HOLDER="${owner:-owner 未記入}"
  return 1
}
_lock_release() {  # 自分の owner のままの時だけ消す (= 除去されて別 process が取り直した lock は消さない)
  [ -n "$_LOCK_MINE" ] && [ "$(cat "$1/owner" 2>/dev/null)" = "$_LOCK_MINE" ] && rm -rf "$1" 2>/dev/null
  _LOCK_MINE=""
  return 0
}
_lock_desc() {  # owner 文字列 → "pid N、 M 秒前に取得"
  local p t
  p="$(printf '%s\n' "$1" | awk '{print $1}')"; t="$(printf '%s\n' "$1" | awk '{print $2}')"
  case "$t" in
    ''|*[!0-9]*) printf '%s' "$1" ;;
    *) printf 'pid %s、 %s 秒前に取得' "$p" "$(( $(date +%s) - t ))" ;;
  esac
}
_stash_ref_of() {  # stash の sha → stash@{N} (stash list に無ければ空)
  git stash list --format='%gd %H' 2>/dev/null | awk -v s="$1" '$2==s{print $1; exit}'
}
_stash_whereabouts() {  # $1 = repo 名, $2 = stash の sha → stash list で確かめた所在と次の手順 (1 行)
  local r s7 sf
  r="$(_stash_ref_of "$2")"; s7="$(git rev-parse --short "$2" 2>/dev/null)"
  # ⚠️ 案内する command に short sha を埋めない: `git stash show|apply <N>` は数字だけの引数を
  #    stash@{N} と解釈するので、 short sha がたまたま全桁数字だと (7 桁なら約 3.7%) 案内どおり
  #    打った user が "refs/stash@{...} is not a valid reference" で詰まる。 stash list に在る間は
  #    stash@{N} を、 無ければ full sha を渡す (40 桁が全桁数字になる確率は無視できる)。
  #    一般則 = conventions/shell-env.md#ambiguous-identifier-in-issued-commands
  sf="$(git rev-parse "$2" 2>/dev/null)"; [ -n "$sf" ] || sf="$2"
  if [ -n "$r" ]; then
    printf '**未 commit の変更は stash に残っている (確認済: %s = %s)** → cd %s/%s && git status  (解消したら git stash drop %s。 unmerged path があると git checkout -- . は効かない — 作業前に戻すなら git reset --hard、 変更の中身は git stash show -p %s)' \
      "$r" "$s7" "$_DISP" "$1" "$r" "$r"
  else
    printf 'stash した変更 (%s) は **stash list に無い = stash には残っていない** (別 process が pop / drop した可能性) → 中身 = git -C %s/%s stash show -p %s / worktree に在るか = cd %s/%s && git diff %s -- $(git stash show --name-only %s)  (空なら同じ変更が在る。 upstream も同じ file を変えていれば差分が出る) / 戻すなら git stash apply %s / sha を見失ったら git fsck --unreachable --no-reflogs の commit を git log -1 --format=%%s で見て "sync-sweep auto" を探す' \
      "$sf" "$_DISP" "$1" "$sf" "$_DISP" "$1" "$sf" "$sf" "$sf"
  fi
}
_test_hold() {  # test 専用: 並走の窓を決定的に開ける (CLAUDE_SYNC_SWEEP_TEST=1 の時だけ効く)
  [ "${CLAUDE_SYNC_SWEEP_TEST:-0}" = "1" ] && [ -n "${1:-}" ] || return 0
  [ -n "${CLAUDE_SYNC_SWEEP_TEST_HOLD_MARK:-}" ] && : > "$CLAUDE_SYNC_SWEEP_TEST_HOLD_MARK"
  sleep "$1"
  return 0
}

_crypt_key_bad() {  # stdout = upstream の暗号化 file のうち、 手元の鍵で復号できないもの 1 つ (無い・調べられない時は空)
  [ -n "$_FOLLOWER" ] && [ -f "$(git rev-parse --git-path git-crypt/keys/default 2>/dev/null)" ] || return 0
  command -v python3 >/dev/null 2>&1 || return 0
  local bad rc=0
  bad="$(_t 15 python3 "$_FOLLOWER" crypt-check --repo "$PWD" 2>/dev/null)" || rc=$?
  [ "$rc" -eq 1 ] && printf '%s' "$bad"
  return 0
}

classify() {
  cd "$1" 2>/dev/null || return 0
  local name up behind ahead dirty gcd lk
  name="$(basename "$1")"
  up="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)" || up=""
  if [ -z "$up" ]; then
    [ "$_ALL" = 1 ] && printf 'N\t%s: upstream 未設定 (触らない)\n' "$name"
    return 0
  fi
  # fetch が完了しなかった repo は behind 判定そのものが古い ref 由来で当てにならない。
  # 「同期済み」 と誤読させないため専用行で報告する (= §1 の marker の消費側)。
  if [ -n "$_FETCHOK" ] && [ ! -e "$_FETCHOK/$name" ]; then
    if [ -e "$_FETCHOK/.bg-$name" ]; then
      printf 'A\t%s: fetch が 8s で終わらなかった (= delta が大きい) — 裏で fetch を継続中、 次 session で解消する見込み。 behind 判定は当てにならない。 今すぐ要るなら cd %s/%s && git fetch && git merge --ff-only @{u}\n' \
        "$name" "$_DISP" "$name"
    else
      printf 'A\t%s: fetch 未完了 (全体 watchdog で打ち切り、 または再試行しても失敗) — behind 判定は当てにならない → cd %s/%s && git fetch && git merge --ff-only @{u}\n' \
        "$name" "$_DISP" "$name"
    fi
    return 0
  fi
  behind="$(git rev-list --count HEAD..@{u} 2>/dev/null)"; behind="${behind:-0}"
  ahead="$(git rev-list --count @{u}..HEAD 2>/dev/null)"; ahead="${ahead:-0}"
  dirty="$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"; dirty="${dirty:-0}"
  if ! [ "$behind" -gt 0 ] 2>/dev/null; then
    # behind==0: ahead-only (= 未 push の local commit) だけ報告、 それ以外は沈黙 (--all なら S 行)
    if [ "$ahead" -gt 0 ] 2>/dev/null; then
      printf 'U\t%s: ahead=%s dirty=%s → cd %s/%s && git log --oneline @{u}..  (diff を読む → leak grep → git push)\n' \
        "$name" "$ahead" "$dirty" "$_DISP" "$name"
    elif [ "$_ALL" = 1 ]; then
      printf 'S\t%s (%s)\n' "$name" "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
    fi
    return 0
  fi
  # ---- ここから HEAD / tree を書き換える = 並走ロックの内側でだけ行う (diverged の追従も同じ) ----
  gcd="$(git rev-parse --git-common-dir 2>/dev/null)" || gcd=""
  gcd="$( [ -n "$gcd" ] && cd "$gcd" 2>/dev/null && pwd)" || gcd=""
  if [ -z "$gcd" ]; then
    printf 'A\t%s: behind=%s だが git dir を解決できず lock を取れない (= 触らない、 手動 pull)\n' "$name" "$behind"
    return 0
  fi
  lk="$gcd/claude-sync-sweep.lock"
  if ! _lock_acquire "$lk"; then
    printf 'L\t%s: 別の sync-sweep (%s) がこの repo を処理中 → skip (結果はそちらに出る。 確認 = git -C %s/%s status -sb)\n' \
      "$name" "$(_lock_desc "$_LOCK_HOLDER")" "$_DISP" "$name"
    return 0
  fi
  if [ -n "$_LOCK_BROKE" ]; then
    printf 'L\t%s: 前回の sync-sweep が残した古い lock (%s) を除去して処理した\n' \
      "$name" "$(_lock_desc "$_LOCK_BROKE")"
  fi
  if [ "$ahead" -gt 0 ]; then
    _follow_locked "$name"
  else
    _pull_locked "$name"
  fi
  _lock_release "$lk"
  return 0
}

# upstream が足す file と同じ名前の untracked の file を A 行に添える 1 句 (無ければ何も出さない)。 中身が同じでも
# fast-forward・rebase・reset --keep を止めるのに、 dirty の数にしか現れず、 止めている理由が見えなかった (実測 = origin から
# 切った worktree で出した新しい file の元の写しが残り、 無人の書き手の rebase が止まり続けた)。 path は手元の表示なので名指す
# (fleet heartbeat は数だけ)。 規約 = multi-session-coordination.md#origin-worktree-untracked-copy
_untracked_collide() {
  local hit n
  hit="$(comm -12 <(git -c core.quotepath=off diff --name-only --diff-filter=A HEAD...@{u} 2>/dev/null | sort -u) \
                  <(git -c core.quotepath=off ls-files --others --exclude-standard 2>/dev/null | sort -u))"
  [ -n "$hit" ] || return 0
  n="$(printf '%s\n' "$hit" | wc -l | tr -d ' ')"
  printf '。 upstream が足す file と同じ名前の untracked %s 件 (%s%s) が最新化を止める = upstream の版と cmp で同じと確かめて消してから揃える (conventions/multi-session-coordination.md#origin-worktree-untracked-copy)' \
    "$n" "$(printf '%s\n' "$hit" | head -3 | tr '\n' ' ' | sed 's/ $//')" "$([ "$n" -gt 3 ] && printf ' 他 %s 件' "$((n - 3))")"
}

# index.lock が在るか。 落ちた git の残りかどうかは道具 (intersect-sync.py --auto) が確かめる = ここでは在るかだけを見る
_has_index_lock() {
  local gd
  gd="$(git rev-parse --git-dir 2>/dev/null)" || return 1
  [ -n "$gd" ] && [ -e "$gd/index.lock" ]
}

# lock の内側。 重なった未 commit / upstream と同じ中身の untracked の写しを道具で解く (2026-12-01 の owner の裁定 =
# 試走は止まって 1 時間後から 3 日間「upstream が全部含む = 安全に解ける」 と記録し続けたが、 誰も解かなかった)。
# 0 = 揃えた。 道具の 1 行 (理由) を _AUTO_WHY に置く。 lock は自分が持っている = owner の文字列を渡して取り直させない
_auto_intersect() {
  _AUTO_WHY=""
  [ -n "$_INTERSECT" ] && [ "${CLAUDE_SYNC_SWEEP_AUTO_INTERSECT:-1}" != "0" ] && [ -n "$_LOCK_MINE" ] || return 1
  command -v python3 >/dev/null 2>&1 || return 1
  local out rc
  out="$(_t 30 python3 "$_INTERSECT" --auto "$PWD" --held-lock-owner "$_LOCK_MINE" --source sweep 2>/dev/null)"; rc=$?
  out="${out%%$'\n'*}"
  _AUTO_WHY="${out#* }"; _AUTO_WHY="${_AUTO_WHY#*: }"
  [ "$rc" -eq 0 ]
}

# lock の内側 (diverged): 履歴が書き換えられた repo なら層1 lib で中身で揃える (P 行)、 揃えられなければ A 行。
# 判定は fetch 済みの remote-tracking ref だけを読む (--no-fetch = §1 の fetch を使う)。 merge / rebase はしない。
_follow_locked() {
  local name="$1" behind ahead dirty out g
  behind="$(git rev-list --count HEAD..@{u} 2>/dev/null)"; behind="${behind:-0}"
  ahead="$(git rev-list --count @{u}..HEAD 2>/dev/null)"; ahead="${ahead:-0}"
  dirty="$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"; dirty="${dirty:-0}"
  { [ "$behind" -gt 0 ] && [ "$ahead" -gt 0 ]; } 2>/dev/null || return 0   # lock を取るまでに状態が変わった = 次の sweep で
  if [ -n "$_FOLLOWER" ] && command -v python3 >/dev/null 2>&1; then
    local -a fargs
    fargs=()
    for g in ${CLAUDE_SYNC_SWEEP_FOLLOW_MAPS:-}; do fargs+=(--map "$g"); done
    out="$(_t 60 python3 "$_FOLLOWER" follow --repo "$PWD" --no-fetch --tsv ${fargs[@]+"${fargs[@]}"} 2>/dev/null)"
    case "$out" in
      F*) printf '%s\n' "$out" | awk -F'\t' '$1=="F"{print "P\t"$2}'; return 0 ;;
      S*) printf '%s\n' "$out" | awk -F'\t' '$1=="S"{print "A\t"$2}'; return 0 ;;
      # 書き換えの痕跡の無い通常の分岐 = 揃えない。 手元にだけ在る commit の数・古さと解き方の節を A 行で渡す
      D*) printf '%s%s\n' "$(printf '%s\n' "$out" | awk -F'\t' -v d="$dirty" '$1=="D"{print "A\t"$2" (dirty="d")"; exit}')" \
            "$(_untracked_collide)"; return 0 ;;
    esac
  fi
  printf 'A\t%s: behind=%s ahead=%s dirty=%s (= diverged、 作業前に手動解決。 remote の履歴が書き換えられたなら pull / merge / rebase をせず中身で揃える = python3 %s follow --repo %s/%s)%s\n' \
    "$name" "$behind" "$ahead" "$dirty" "${_FOLLOWER:-claude-config/scripts/git-rewrite-follow.py}" "$_DISP" "$name" "$(_untracked_collide)"
  return 0
}

# lock の内側。 取るまでの間に別 sweep / 別 process が状態を変えているかもしれないので読み直す。
_pull_locked() {
  local name="$1" behind ahead dirty tracked_dirty=0 had_staged=0 tag stash ref
  behind="$(git rev-list --count HEAD..@{u} 2>/dev/null)"; behind="${behind:-0}"
  ahead="$(git rev-list --count @{u}..HEAD 2>/dev/null)"; ahead="${ahead:-0}"
  dirty="$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"; dirty="${dirty:-0}"
  [ "$behind" -gt 0 ] 2>/dev/null || return 0     # lock を取るまでに誰かが最新化済 = 沈黙
  if [ "$ahead" -gt 0 ]; then
    printf 'A\t%s: behind=%s ahead=%s dirty=%s (= diverged、 作業前に手動解決)%s\n' \
      "$name" "$behind" "$ahead" "$dirty" "$(_untracked_collide)"
    return 0
  fi

  # tracked dirty (= stash が要る変更) と untracked のみ (= ff に影響しない) を区別する。
  # `git status --porcelain` の行数は untracked も数えるので判定には使わない (= untracked のみを
  # 「stash 要」 と誤判定すると pop が空振りする)。
  # 判定は `git status` (= stash と同じ見方) で行い、 `git diff --quiet` は使わない: git diff はサイズ 0 の file に
  # clean filter を通さず空のまま比べるので、 git-crypt で暗号化した空の file (commit された blob = 暗号化の 22 バイト、
  # 作業ツリー = 0 バイト) を「変更あり」 と答え続ける。 stash は clean を通して「変更なし」 と見るので、 退避しようとして
  # 何も作らず、 下の「stash push が何も作らなかった」 で毎回中止していた (実測)。 行頭の X 欄 = index 側の変更。
  _st="$(git status --porcelain --untracked-files=no 2>/dev/null)"
  if [ -n "$_st" ]; then tracked_dirty=1; fi
  if printf '%s\n' "$_st" | grep -q '^[^ ?]'; then had_staged=1; fi

  local keybad; keybad="$(_crypt_key_bad)"
  if [ -n "$keybad" ]; then
    printf 'A\t%s: behind=%s だが、 新しい暗号化 file (%s) を手元の git-crypt の鍵で復号できない (鍵が付け替えられた) → 触らない (最新化すると作業 tree の file が消えたまま止まる)。 新しい鍵を置いてから: git-crypt lock → git merge --ff-only @{u} → git-crypt unlock <新しい鍵> (docs/git-crypt-guide.ja.md#rotate-key)\n' \
      "$name" "$behind" "$keybad"
    return 0
  fi

  if [ "$tracked_dirty" -eq 0 ]; then
    # behind-only & tracked-clean = fast-forward 保証 (incoming commit が untracked と同名 file を
    # 足す時だけ失敗する → A 行)。 `git pull` でなく `merge --ff-only @{u}`: pull は fetch 結果を
    # .git/FETCH_HEAD 経由で読み、 並列の fetch と重なると書き換えられうる (#pull-fetch-head-race)。
    if _t 20 git merge --ff-only -q '@{u}' >/dev/null 2>&1; then
      printf 'P\t%s (was behind %s)\n' "$name" "$behind"
    elif { [ -n "$(_untracked_collide)" ] || _has_index_lock; } && _auto_intersect; then
      printf 'P\t%s (was behind %s、 %s = 道具で揃えた)\n' "$name" "$behind" "$_AUTO_WHY"
    else
      printf 'A\t%s: behind=%s、 ff-merge 失敗 (= 作業前に手動 pull)%s%s\n' "$name" "$behind" "$(_untracked_collide)" \
        "${_AUTO_WHY:+ [道具が解かなかった理由: $_AUTO_WHY]}"
    fi
    return 0
  fi

  # ---- behind-only ∧ tracked-dirty: stash → ff-merge → pop ----
  # 別 session の未 commit 作業に触れるので: merge 失敗時は必ず pop して元に戻す / pop conflict は
  # 自動解決せず所在と手順を出す / kill switch = CLAUDE_SYNC_AUTOSTASH=0
  if [ "${CLAUDE_SYNC_AUTOSTASH:-1}" = "0" ]; then
    printf 'A\t%s: behind=%s dirty=%s (= auto-stash 無効化中、 手動解決)\n' "$name" "$behind" "$dirty"
    return 0
  fi
  # merge / rebase 進行中の repo は触らない (= 中断状態を壊さない)
  if [ -e "$(git rev-parse --git-dir 2>/dev/null)/MERGE_HEAD" ] \
     || [ -d "$(git rev-parse --git-dir 2>/dev/null)/rebase-merge" ] \
     || [ -d "$(git rev-parse --git-dir 2>/dev/null)/rebase-apply" ]; then
    printf 'A\t%s: behind=%s だが merge/rebase 進行中 (= 触らない、 手動解決)\n' "$name" "$behind"
    return 0
  fi
  # 未 commit の変更と upstream の変更が同じ file に当たるなら stash しない
  # (multi-session-coordination.md#autostash-foreign-wip): pop の conflict は変更の持ち主 (別 session
  # のことが多い) が作業中の file の中で起き、 index も unmerged になる。 持ち主の commit を待つ。
  if [ "${CLAUDE_SYNC_SWEEP_TEST:-0}" != "1" ] || [ "${CLAUDE_SYNC_SWEEP_TEST_SKIP_OVERLAP:-0}" != "1" ]; then
    local overlap ov3 ovn tnote=""
    overlap="$(comm -12 <(git diff --name-only HEAD..@{u} 2>/dev/null | sort -u) \
                        <({ git diff --name-only; git diff --cached --name-only; } 2>/dev/null | sort -u))"
    if [ -n "$overlap" ]; then
      if _auto_intersect; then
        printf 'P\t%s (was behind %s、 %s = 道具で揃えた)\n' "$name" "$behind" "$_AUTO_WHY"
        return 0
      fi
      ov3="$(printf '%s\n' "$overlap" | head -3 | tr '\n' ' ')"
      ovn="$(printf '%s\n' "$overlap" | wc -l | tr -d ' ')"
      [ "$ovn" -gt 3 ] && ov3="${ov3}他 $((ovn - 3)) 件 "
      # 読むだけの試走 (平文の 3-way + 両側の行の照合。 repo には書かない、 結果は machine-local の記録と下の 1 句だけ)
      if [ -n "$_INTERSECT" ] && command -v python3 >/dev/null 2>&1; then
        tnote="$(_t 10 python3 "$_INTERSECT" --trial "$PWD" --log --line --source sweep 2>/dev/null | head -1)"
      fi
      printf 'A\t%s: behind=%s だが未 commit の変更が upstream の変更と同じ file に当たる (%s) → stash しない (pop の conflict が作業中の file に入る)。 変更の持ち主が commit してから最新化する (確認 = git -C %s/%s status -sb。 持ち主が居ないなら conventions/multi-session-coordination.md#owner-gone-intersect-sync)%s%s\n' \
        "$name" "$behind" "${ov3% }" "$_DISP" "$name" "${tnote:+ [$tnote]}" "${_AUTO_WHY:+ [道具が解かなかった理由: $_AUTO_WHY]}"
      return 0
    fi
    # 交差が空 = upstream の変更は未 commit の file に触れない = stash せずに ff する (同じ規約の節の「空なら
    # merge --ff-only は相手の変更に触れずに通る」)。 stash→ff→pop だと、 退避の間に変更の持ち主 (別 session) が
    # 同じ file を書くと pop が衝突し、 持ち主の作業が stash に残ったまま、 持ち主には何も届かない (実測)。
    # ff が断ったときだけ下の stash の経路に落とす (従来の挙動)。
    if _t 20 git merge --ff-only -q '@{u}' >/dev/null 2>&1; then
      printf 'P\t%s (was behind %s、 未 commit の変更には触れずに ff = upstream と同じ file なし)\n' "$name" "$behind"
      return 0
    fi
    # ff を止めているのが upstream と同じ中身の untracked の写しなら、 道具が消して揃える (stash の経路に落とさない)
    if { [ -n "$(_untracked_collide)" ] || _has_index_lock; } && _auto_intersect; then
      printf 'P\t%s (was behind %s、 %s = 道具で揃えた。 未 commit の変更には触れていない)\n' "$name" "$behind" "$_AUTO_WHY"
      return 0
    fi
  fi
  tag="sync-sweep auto $(date +%Y-%m-%dT%H:%M:%S) pid=$$ r=$RANDOM"
  _test_hold "${CLAUDE_SYNC_SWEEP_TEST_HOLD_PRE:-}"
  if ! _t 20 git stash push -q -m "$tag" >/dev/null 2>&1; then
    printf 'A\t%s: behind=%s dirty=%s、 stash 失敗 (= 手動解決)\n' "$name" "$behind" "$dirty"
    return 0
  fi
  # stash push は stash するものが無くても rc=0 で何も作らない。 refs/stash の先頭が自分の tag で
  # なければ自分の stash は無い = この先で pop すると他人の stash を pop する (#stash-push-noop)。
  stash="$(git rev-parse -q --verify refs/stash 2>/dev/null)" || stash=""
  case "$(git log -1 --format=%s "$stash" 2>/dev/null)" in
    *"$tag") : ;;
    *)
      printf 'A\t%s: behind=%s だが stash push が何も作らなかった (= 直前に別 process が変更を動かした可能性) → 触らずに中止 (確認 = git -C %s/%s status -sb; git -C %s/%s stash list)\n' \
        "$name" "$behind" "$_DISP" "$name" "$_DISP" "$name"
      return 0 ;;
  esac
  _test_hold "${CLAUDE_SYNC_SWEEP_TEST_HOLD_POST:-}"
  if ! _t 20 git merge --ff-only -q '@{u}' >/dev/null 2>&1; then
    # 元に戻す (= 触る前の状態が既定)。 pop は自分の stash を sha で特定して行う
    ref="$(_stash_ref_of "$stash")"
    if [ -n "$ref" ] && { { [ "$had_staged" -eq 1 ] && _t 20 git stash pop --index -q "$ref" >/dev/null 2>&1; } \
                          || _t 20 git stash pop -q "$ref" >/dev/null 2>&1; }; then
      printf 'A\t%s: behind=%s、 ff-merge 失敗のため stash を戻した (= 手動解決)%s\n' "$name" "$behind" "$(_untracked_collide)"
    else
      printf 'A\t%s: behind=%s、 ff-merge 失敗、 stash も戻せなかった。 %s\n' \
        "$name" "$behind" "$(_stash_whereabouts "$name" "$stash")"
    fi
    return 0
  fi
  # 自分の stash が merge の間に stash list から消えた (= 別 process が pop / drop した)。 ここで
  # 素の `git stash pop` をすると他人の stash を pop するので、 pop せずに所在を報告する。
  ref="$(_stash_ref_of "$stash")"
  if [ -z "$ref" ]; then
    printf 'A\t%s: pull は成功したが、 %s\n' "$name" "$(_stash_whereabouts "$name" "$stash")"
    return 0
  fi
  # staged だった変更は `git stash pop` 単独だと unstaged に落ちる (= 並列 session の staging window
  # を黙って崩す)。 まず --index で index ごと戻し、 失敗したら平の pop に落としてその旨を書く。
  if [ "$had_staged" -eq 1 ] && _t 20 git stash pop --index -q "$ref" >/dev/null 2>&1; then
    printf 'P\t%s (was behind %s、 未 commit の変更を stash→pop で保全 [staged も index ごと復元])\n' "$name" "$behind"
  elif _t 20 git stash pop -q "$ref" >/dev/null 2>&1; then
    if [ "$had_staged" -eq 1 ]; then
      printf 'P\t%s (was behind %s、 変更は保全されたが **staged だった分は unstaged に落ちた** = 必要なら git add し直す)\n' "$name" "$behind"
    else
      printf 'P\t%s (was behind %s、 未 commit の変更を stash→pop で保全)\n' "$name" "$behind"
    fi
  else
    # pop 失敗: conflict なら git は stash entry を残すが、 「残っている」 と言う前に stash list で
    # 確かめる (= 空振りの pop を conflict と読み、 無い stash を「残っている」 と誤報した実例がある)。
    if [ -n "$(_stash_ref_of "$stash")" ]; then
      printf 'A\t%s: pull は成功したが stash pop が conflict。 %s\n' "$name" "$(_stash_whereabouts "$name" "$stash")"
    else
      printf 'A\t%s: pull は成功したが stash pop が失敗。 %s\n' "$name" "$(_stash_whereabouts "$name" "$stash")"
    fi
  fi
}

for gd in "$ROOT"/*/.git; do
  [ -e "$gd" ] || continue
  ( classify "${gd%/.git}" )
done
exit 0
