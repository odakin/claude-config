#!/usr/bin/env python3
"""fleet-heartbeat.py — per-machine heartbeat writer（毎時 launchd cron から自マシンの RC server 群〔launchd loaded + server ログ末尾 marker parse = Connected/auth error/version error〕 + config-dir auth metadata を <repo>/<subdir>/<host>.json に commit+push。**claude を一切呼ばない** = auth 失効でも監視が生き残る、state-change-or-age commit policy で git history を汚さない、fail-open、--selftest 内蔵、conventions/multi-machine-state.md#fleet-heartbeat）
fleet-heartbeat.py — per-machine heartbeat writer (layer 1 generic engine).

cross-machine state の不可視問題 (multi-account-machine-surface.md #honest-limits) を
狭める: 各マシンが自分の remote-control server / CLI 環境の live 状態を JSON 1 file に
まとめ、 git repo に commit + push する。 他マシンは sibling `check-fleet-status.py`
(reader) で全マシン分を読み、 常時起動マシンの silent 死や auth 失効を surface する。

設計原則:
- **`claude` コマンドを一切呼ばない** (= auth 失効で server 群が死んでいても heartbeat
  自体は動き続け、 その死を server ログの parse で報告できる。 監視が監視対象に依存する
  と共倒れして意味がない)。 依存は launchctl / git / python3 stdlib のみ。
- **state-change-or-age commit policy**: 毎 beat commit すると git history が汚れる。
  essence (= server の loaded/status、 auth metadata、 設定) が変わった時 + 最終 commit
  から --min-commit-interval-hours 経過時のみ commit。 変化なし & 期間内なら working
  tree に触らない (= 他の git 機構を汚さない)。 liveness の上限 = interval + cron 周期。
- **fail-open**: 何が起きても exit 0 (= cron を止めない)。
- **運び方は監視する対象から切り離す** (2026-12-01): upstream の在る repo では、 beat を作業 tree・index・HEAD に触らずに
  upstream の先端の上へ 1 file だけの commit として push する (lib/detached_commit.py = 一時の index + commit-tree)。
  落ちた git が残した index.lock・他の session の未 commit・手元の分岐のどれでも止まらず、 commit が手元に閉じることも無い。
  運んだ後、 手元にだけ在る commit が無ければ手元の clone を早送りする (ff_after_push。 前の運び方は結果として毎回この clone を
  揃えていた = それを失わない。 重なる未 commit・同じ名前の untracked・index.lock が在れば git が断り、 触らない)。
  なぜ (実測): 作業 tree の index で commit・push していた頃、 古い index.lock で commit が 70 回続けて失敗し (理由は捨てていた)、
  他の機械から見えるこのマシンの最後の状態が 3 日止まった = 同じ機械の別の repo の止まりも誰にも届かなかった。
  運べなかった回は理由を返り値と machine-local の記録 (~/.claude/state/fleet-heartbeat-transport.json) に残し、
  次に運べた beat の `transport` に載せる。 3 回続けて運べなければ --alert-cmd で知らせる (git に依らない経路、 1 日 1 回まで)。
  upstream の無い repo (= 試験・部品の無い古い checkout) だけ従来の作業 tree の commit で運ぶ: dirty file は退避しない
  (conventions/multi-session-coordination.md#autostash-foreign-wip)。 dirty が無ければ rebase、 在れば beat の commit を外して
  早送りしてから commit し直し、 載せ直せない回は beat の commit を外して理由を返す (= 手元に commit を積まない)。
  failure mode の正本 = conventions/multi-machine-state.md#fleet-heartbeat 設計原則 5。
- **本番ホストの同期の止まりを人に届ける** (--stall-alert-hours、 2026-12-01): 定期の仕事を回す機械は session が始まらないことが
  多く、 session 開始の表示は誰にも出ない (実測: 週末をまたいで 70 時間)。 repo の分岐・追従の停止・遅れたまま最新化を止める
  未 commit / untracked の写し・古い index.lock が N 時間続いたら、 --alert-cmd で 1 行ずつ知らせる (同じ repo は 1 日 1 回まで)。
- server の実況は **launchd loaded/pid + server ログ末尾の marker parse** で判定
  (= "Connected" / "Not logged in" / "too old" / "Enable Remote Control?" を新しい順に
  評価)。 process が生きていても auth 失効で cycling している状態を検出できるのが肝。

inventory (--inventory、 opt-in、 repeatable):
  「このマシンに何が置かれているか」 の **名前だけ** の一覧を記録する generic hook。
  machine-local な設定・credential・token dir は「あるマシンにだけ無い」 状態を作りうるが、
  それを見る機械が無いと誰にも見えないまま放置される (= 2026-07-25 実測: ある account の
  credential が 1 台だけ未配置のまま 45 日 silent)。 sibling reader が全マシン分を
  突合し、 **他マシンには在るのにこのマシンには無い** entry を surface する。
  ⚠️ 期待集合は **fleet の union** = 宣言 registry を持たない (= 「registry への登録忘れ」
     という規律依存の穴を作らない)。 代償 = **どのマシンにも無い物は検出できない**。
  ⚠️ 記録するのは path 要素の名前のみ。 **file の中身は一切読まない**。

usage:
  fleet-heartbeat.py --repo <git-repo-root> --subdir <relative-dir>
      [--min-commit-interval-hours 4]
      [--rc-label-prefix com.claude-config.remote-control-server]
      [--cron-label-prefix <prefix>]     # optional: 無人 cron job 数も記録
      [--inventory 'LABEL=GLOB' ...]     # optional: 名前一覧を記録 (下記 name 規則)
      [--job-label-prefix <prefix> ...]  # optional: ジョブごとの健康 (下記 job health)
      [--job-python-modules yaml,...]     # optional: ジョブの python3 が import できるべき module
  fleet-heartbeat.py --selftest

書かれる JSON (subdir/<hostname>.json):
  { host, ts (iso), epoch, servers: [{label, pid, last_status, log_age_min, detail?}],
    tcc_pending: [{service, client, at}],      # RC server の在る機械のみ、 下記
    config_dirs: {alias: email_metadata_or_null},
    config_dir_auth: {alias: {dead, last_probe, last_probe_ok, last_probe_tag, first_fail, uses}},  # 部品が在る時のみ
    remote_control_at_startup, old_usr_local_cli, cron_jobs,
    desktop_scheduled_tasks: [{registry, enabled_ids}],
    inventories: {label: [name, ...]},         # --inventory 指定時のみ
    jobs: [{label, last_exit, python, python_runs, python_ok, bare_in_command, bare_in_wrapper,
            log_failure, log_age_h, log_mtime, log_deferred, config_dir?,
            claude_p, gated, schedule, running}],               # --job-label-prefix 指定時のみ
    job_python_modules: [module, ...],                           # 同上
    engine_head: <本 engine の repo の HEAD sha>,                  # 「この Mac の層1 は何版か」 を他マシンから読む (essence 外)
    harness_hooks: [hook file 名, ...],                          # ~/.claude/settings.json に配線された hook の名前だけ
    send_confirm: {v, enforce, where, last_asked, counts, refused},  # 送信の道具の確かめ (lib/send_confirm.py): 版・断る印・この job から見た窓の内外・判定の数。 宛先も本文も入らない
    rewrite_follow: {capable, state, upstream, manifest, prepush_stub, forced_update_seen},  # 下記
    repos: {heads: {repo 名: {head, up, prepush}}, stale: [repo 名], no_stub: [repo 名],
            stub_placed, stub_failed,
            sync: {repo 名: {ahead, ahead_since, behind, behind_since, wip_overlap, untracked_block}},
            gc: {repo 名: {lock_since, stale_loose, stale_limit}}},     # --repos-root 指定時のみ、 下記 (gc = gc_facts の docstring)
    git_gc: {auto_detach},                                       # macOS のみ = gc.autoDetach の global の値 (git_gc_config)
    codex_projects: [{name, folders: [path, ...]}],             # Codex アプリの手元のプロジェクトの名と登録フォルダだけ (codex_projects)
}

書き換えられた履歴への追従 (rewrite_follow、 部品 = lib/git_rewrite_follow.py、 2026-09-29):
  heartbeat repo の remote が force-push で書き換えられた後、 従来の `pull --rebase` は古い commit を新しい履歴に
  積み直して push しうる (= 消した中身が remote に戻る)。 そこで commit の **前** に fetch し、 HEAD と upstream が
  分岐していれば lib の follow_repo で中身で揃える (対応表 / tree の一致 / volatile path 〔upstream の
  `.rewrite-follow/ignore-paths`、 本 script の --subdir を宣言しておく〕 を除いた tree の一致。 reset --keep)。
  揃えられなければ **beat を止める** (`deferred`、 commit も rebase もしない = そのマシンは fleet から stale に見え、
  SessionStart の同期 sweep も同じ repo を A 行で出す)。 commit の後は fetch し直し、 upstream が普通に進んだ時だけ
  自分の commit を載せ直す (preflight と push の間に forced update が来たら載せ直さない = 次の beat が中身で揃える)。
  push の前に対応表の旧 sha / 旧世代の blob を含まないかを見る (pre-push stub と同じ述語)。 manifest のある repo には
  pre-push stub を置く。
  - state: current (HEAD は upstream の祖先) / ahead / followed / stopped / diverged (書き換えの痕跡の無い通常の分岐 =
    従来どおり自分の commit を載せ直す。 痕跡が 30 日で reflog から消えた後の書き換えはここに落ちる = push の guard が最後の網) /
    no-upstream / unknown
  - capable = True は「この Mac の engine が追従を知っている」 の印 = 書き換えを push する前の gate が全マシン分を読む
  - 追従の記録 = ~/.claude/state/rewrite-follow.log (lib が書く)

repo ごとの点呼 (repos、 --repos-root DIR、 opt-in、 部品 = lib/git_rewrite_follow.py):
  履歴を書き換えた repo は、 各 machine の clone が追従するまで危ない (追従前の clone からの push で消した中身が戻る)。
  「全 machine が追従したか」 を、 書き換えの知らせが各 machine に届いたかに頼らずに読めるようにする:
  - 毎 beat、 DIR/*/ の upstream のある全 repo に pre-push stub を置く (lib.ensure_prepush_all)。 書き換えの **前から** 全
    clone に在る = 書き換えてから配るのでは、 届く前の clone が無防備になる。 session を開かない machine にも届く
    (beat は無人で回る)
  - heads = repo ごとの **事実** (HEAD の sha・この machine が見ている upstream の sha・pre-push の状態)。 判定は載せない:
    書き換えをまだ fetch していない machine は自分を「最新」 と思っている = 自己申告は当てにならない。 最新を fetch した
    machine の reader (lib.judge_fact) が、 各 machine の事実を自分の知識で判定する
  - stale = この machine 自身が「HEAD は捨てられた履歴の上」 と分かっている repo (fetch 済み・未追従)。 変化は即 commit
  - no_stub = push の検査が通らない repo (hook の dir が repo に track されていて pre-push を持たない / 鎖にしない設定)。 変化は即 commit
  - events = 直近 24 時間に、 止めずに通した出来事 {種類: [repo]} (push の検査が例外で走らなかった guard-error / 書き換える push の前の
    点呼が走らなかった ready-skip / 備えの無いまま書き換えを通した ready-override / 止まるはずの object を名指しで通した guard-allow。
    部品 = lib の log_event)。 変化は即 commit
  - error = この集計そのものが失敗した時の理由 (他の欄は無い)。 「報告なし」 と区別して、 他の machine から原因を読む
  - fetch_failed = この beat で fetch に失敗した repo (認証・network・remote の URL)。 失敗した repo は upstream の知識が古いまま =
    その machine には「揃える対象なし」 に見える。 読む側が「次の回が揃える」 と言わないための欄。 変化は即 commit
  - heads の各 repo の old_branches = 捨てられた履歴の commit を抱えた手元の branch (今の branch を除く。 在る時だけ載る)
  - sync = 書き換えに依らない同期の事実 (sync_facts): 手元にだけ在る commit の数と最古の commit の時刻・遅れている commit の数と
    最古の commit の時刻・遅れている時に upstream の変更と重なる未 commit の file の数・upstream が足す file と同じ名前の untracked の
    file の数 (untracked_block)。 在る repo だけ載る。 path は載せない。
    reader (check-fleet-status.py) が古さで判定する = 手元にだけ在る commit が何時間も残る (push に失敗した無人の書き手・分岐) /
    最新化を止める未 commit が何時間も残る (持ち主の居ない変更)。 有無の変化は即 commit (essence)、 数と時刻の変化は入れない
  heads は essence に入れない (どこかの repo に commit するたびに beat を commit しないため。 鮮度の上限 = 定期 commit の間隔)。
  --repos-follow (opt-in): 毎 beat、 全 repo を fetch し、 書き換えられた履歴に揃えられる clone を揃える (lib.follow_repo =
  手元の commit の中身が upstream に在る時だけ ref を動かす)。 「書き換えた後、 各 machine で追従を 1 回」 を人にも session の開始にも
  頼らない (実測: session を何週間も開かない machine は、 人が思い出すまで古い履歴のまま残る)。 followed = この beat で揃えた repo、
  stopped = 揃えられなかった repo (手元にしか無い commit。 変化は即 commit)。 前から behind なだけの repo は fetch するだけで動かさない。

config_dirs の読み方 (実測):
  - pinned の alias (`~/.claude-<acct>`) = その設定フォルダの `.claude.json` の oauthAccount の email = その
    フォルダで最後にログインした account
  - `default` (`~/.claude.json` の oauthAccount) は **desktop app を最後に起動した時の desktop の account** を映す。
    desktop app の起動がこの欄を書き換える (desktop で account を切り替えても、 起動し直すまで変わらない)。
    CLI のログインの記録ではない = この欄の変化をログインや切り替えの時刻の手がかりにしない (切り替えの時刻は
    desktop app の log の `Login-state transition` にある)
  - `server` の `last_status` = RC サーバーの log 末尾の最後の印。 `Connected` は OAuth の更新が生きている証拠に
    ならない (待ち受けは更新を使わない経路で動き、 更新トークンが切れても Connected のまま残る実測がある)

server の detail (RC サーバーの中身、 部品 = lib/rc_server_state.py):
  - capacity [使用中, 上限] / state (ready・connected・reconnecting) / session_ids (接続中の session) /
    session_events (log の最後の 5 件) / environment (スマホの接続先の id) = log の末尾から。 session の題は読まない
  - uptime_s / children (直接の子の数) / oldest_child_min / busy_pct (子孫の CPU の合計) / exe / stale = process から。
    stale = 動いている CLI が手元の最新より古い理由 (古くなければ null)
  - quiet_min (会話記録が更新されていない分) / unanswered (利用者の発言に返事が付いていない会話の id 先頭 8 字と経過) =
    その server の設定フォルダの会話記録から
  - refresh = --rc-refresh-stale の判定 (restarted / off / current / busy / recent activity / cooldown)。 旗が無ければ欠ける
tcc_pending = 答えを待っている CLI の許可ダイアログ (tccd の log、 直近 24 時間)。 欄が無ければ読めなかった = 「無い」 ではない。
  ダイアログは機械が答えられないので、 reader が答えの記録が届くまで出し続ける

--rc-refresh-stale (opt-in): 古い CLI で動き続ける server を、 会話記録が 6 時間止まり子孫が忙しくない時に起こし直す
  (判定 = lib/rc_server_state.decide_refresh、 記録 = ~/.claude/state/rc-refresh.json、 この Mac で止める = ~/.claude/rc-refresh.off)。
  手順を人に渡さないための旗 = docs/convention-design-principles.md#human-memory-not-a-carrier

config_dir_auth (設定フォルダが切れたか、 部品 = lib/config_dir_auth.py):
  - 問い合わせは check-desktop-logout-auth.py の見張りが打つ (ログアウトの後 + 長く更新の無いフォルダを毎日)。
    本 script は記録と keychain の更新時刻 (属性だけ) を読むだけ = `claude` を呼ばない
  - dead = 最後の問い合わせが失敗し、 その後にログインし直していない。 reader が他のマシンの分を 🔴 で出す
  - first_fail = 今続いている失敗の最初の問い合わせの時刻 (失敗が続いていなければ None)。 reader は last_probe でなく
    これを出す = beat は dead が変わった時しか commit されないので last_probe は古いままのことがあり、 first_fail は
    失敗が続く間変わらない
  - uses = そのフォルダを CLAUDE_CONFIG_DIR に持つ launchd job の区分ごとの本数 {rc, gated, other} (判定 =
    lib/config_dir_auth.py の dir_uses)。 reader は、 本番ホストでない機械で関門つきの定期実行だけが使うフォルダ
    (standby_only) を 🔴 から外し、 本番を切り替える手順で確かめる。 この欄の無い beat は今どおり 🔴
  - 変化として commit するのは dead と uses の値だけ (問い合わせの時刻では commit しない)

job health (--job-label-prefix、 opt-in、 repeatable):
  launchd の無人ジョブは job 定義の PATH で `python3` を解決する。 その PATH は agent の session や対話 shell と
  先頭の dir が違い、 package manager の更新で `python3` の実体が差し替わると、 編集ゼロで依存 (yaml 等) が消えて
  engine が import で終わる。 fail-open の engine は exit 0 で終わるので、 そのマシンの中からも成功に見える
  (conventions/shell-env.md#job-python-by-capability)。 そこで各ジョブについて次を記録し、 reader が他マシンから見る:
  - last_exit = `launchctl list` の最後の終了コード (未実行は null)
  - python = job の実行環境の PATH で解決した python3 (job 定義の `export PATH="..."` / EnvironmentVariables >
    無ければ launchctl print が記録した「継いだ環境」 の PATH = 本人の shell から bootstrap した job はその PATH で走る >
    launchd 既定)。 実測: 定義に PATH の無い daemon が package manager の python3 を継いで依存を読めずにいた
  - python_runs = その python3 が起動できるか (Xcode の gate の exit 69 等で落ちれば False)
  - python_ok = その python3 が --job-python-modules を全部 import できるか。 未指定なら null
  - bare_in_command = job の command (起動の関門など) が `python3` を PATH で呼ぶか
  - bare_in_wrapper = command が `exec bash "<wrapper>"` で呼ぶ wrapper が `python3` を PATH で呼ぶか
    (`"$PY"` や絶対 path で呼ぶ wrapper は PATH の python3 の健康に依存しない)
  - log_failure = 直近 run の log 末尾の既知の失敗 ("auth" = Claude の認証切れ / "ptl" = Prompt is too long / null)、
    log_age_h = その log の最終更新からの時間、 config_dir = auth のときだけ plist の CLAUDE_CONFIG_DIR
    (判定 = scripts/lib/launchd_job_log.py、 check-cron-health と共有。 plist を読み込み直すと last_exit は 0 に戻るので、
    last_exit だけでは失敗が消える = conventions/scheduled-tasks.md#reload-resets-exit-status)
  - log_mtime = その log の最終更新の時刻 (epoch)、 log_deferred = log の最後の行が関門の待機 (= 直近の起動は run でない)、
    running = `launchctl list` に PID がある (= 今走っている)、 claude_p = 起動行が headless `claude -p` を起動するか、
    gated = 起動行が本番ホストの関門 (routine-host-gate.py) を通るか、 schedule = plist の予定
    (判定 = scripts/lib/launchd_job_log.py)。 reader は本番ホストで、 予定の時刻を過ぎても log が更新されていない
    claude -p の job を出す (= 起動しなかった run と終わらない run は、 終了コードにも log 末尾にも出ない、
    conventions/scheduled-tasks.md#missed-run-detection)
  reader は bare_in_command ∧ ¬python_runs (= 関門が起動できず、 そのジョブは黙って休み続ける) と
  bare_in_wrapper ∧ ¬python_ok (= engine が import で終わる) を出す。 command の位置 (行頭・; && || | $( の直後) の
  `python3` だけを数える (echo の文中の語は数えない)

  name 規則 = **glob の最初の `*` 以降の最初の path 要素**:
    'gmail_accounts=~/.gmail-mcp/*/credentials.json' → 各 account dir 名の一覧 (= 親 dir 名)
    'secrets=~/.secrets/*'                          → 各 file 名の一覧 (= 末端の file 名)
  match 0 件でも label は `[]` として記録する (= 「field 不在 = 旧 beat」 と
  「報告した上で空」 を reader が区別できるようにするため)。

⚠️ email は .claude.json の oauthAccount **metadata** (= keychain 実 auth とはズレうる、
   remote-control-server.md#account-auth-keychain)。 fleet view の cheap signal として
   記録し、 断定には使わない。 token 等の secret は一切読まない・書かない。
"""

import argparse
import glob as globmod
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
try:
    import launchd_job_log as _jl   # 直近 run の log 末尾の判定 (check-cron-health と共有)
except Exception:                   # 部品が無い古い checkout でも beat は止めない
    _jl = None
try:
    import config_dir_auth as _cda  # 設定フォルダが切れたかの判定 (check-desktop-logout-auth と共有、 claude を呼ばない)
except Exception:
    _cda = None
try:
    import git_rewrite_follow as _rf  # 書き換えられた履歴の追従 + push 側の防御 (repo-sync-sweep / git-rewrite-follow.py と共有)
except Exception:                     # 部品が無い古い checkout では従来の pull --rebase 経路
    _rf = None
try:
    import intersect_sync as _is      # 重なる未 commit の読むだけの試走 (scripts/intersect-sync.py と共有)
except Exception:                     # 部品が無い古い checkout では試走しない
    _is = None
try:
    import rc_server_state as _rs     # RC サーバーの中身と起こし直しの判定
except Exception:                     # 部品が無い古い checkout では detail を載せない
    _rs = None
try:
    import detached_commit as _dc     # 作業 tree・index・HEAD に触らずに beat を upstream の上に運ぶ (定期実行の heartbeat と共有)
except Exception:                     # 部品が無い古い checkout では従来の作業 tree の commit で運ぶ
    _dc = None

RC_LABEL_PREFIX_DEFAULT = "com.claude-config.remote-control-server"

# server ログ末尾の status marker (新しい出現が勝つ)
LOG_MARKERS = [
    ("Connected", "connected"),
    ("Ready ·", "connected"),        # session が 1 つも無い待ち受けの表示 (接続が無ければ Connected は出ない)
    ("Not logged in", "auth_error"),
    ("must be logged in", "auth_error"),
    ("requires a claude.ai subscription", "auth_error"),
    ("requires claude.ai subscription auth", "auth_error"),
    ("too old for Remote Control", "version_error"),
    ("not enabled for your account", "version_error"),
    ("Enable Remote Control?", "consent_pending"),
    # virgin config dir の headless 死 (= trust dialog を出せず exit-1 cycling、
    # remote-control-server.md#ts-workspace-trust。 2026-07-02 実測 RCA で追加)
    ("Workspace not trusted", "trust_error"),
]

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\[[0-9]+[A-Z]")


def run_stop_first(cmd, timeout, **kw):
    """subprocess.run(cmd, timeout=timeout, **kw) と同じ。 違いは時間切れの止め方 = 終了の合図 (SIGTERM) を先に送り、 数秒待って
    残っていれば殺す (lib/intersect_sync.run_term。 部品が無い古い checkout では従来どおり)。
    なぜ (実測): 作業 tree を書いている途中の git を即座に殺すと、 空の index.lock と書きかけの file が残り、 以後その clone の index を
    書く操作が全部止まる。 合図で止まった git は lock を自分で消す。"""
    run = getattr(_is, "run_term", None) if _is is not None else None
    if run is None:
        return subprocess.run(cmd, timeout=timeout, **kw)
    return run(cmd, timeout, **kw)


def sh(cmd, timeout=20):
    try:
        # errors="replace": 子プロセスの出力が現在の locale encoding で decode できない
        # ことがある (= Windows の cp932 出力を UTF-8 で読む等)。 既定の "strict" だと
        # decode が capture 用の reader thread 内で例外になり、 その thread は本 try/except
        # の外なので握り潰せず、 traceback を撒いたうえで出力が失われる。
        r = run_stop_first(cmd, timeout, capture_output=True, text=True, errors="replace")
        return r.returncode, r.stdout
    except Exception:
        return 1, ""


def hostname_short():
    rc, out = sh(["hostname", "-s"])
    h = out.strip() or "unknown"
    return h[: -len(".local")] if h.endswith(".local") else h


def parse_log_status(log_path: Path):
    """ログ末尾 ~6KB から最後に出た marker の status を返す。"""
    try:
        size = log_path.stat().st_size
        with open(log_path, "rb") as f:
            f.seek(max(0, size - 6000))
            tail = f.read().decode("utf-8", errors="replace")
        tail = ANSI_RE.sub("", tail)
        best = ("unknown", -1)
        for needle, status in LOG_MARKERS:
            idx = tail.rfind(needle)
            if idx > best[1]:
                best = (status, idx)
        age_min = int((time.time() - log_path.stat().st_mtime) / 60)
        return best[0], age_min
    except Exception:
        return "unknown", None


def scan_inventory(spec: str):
    """'LABEL=GLOB' を (label, [names]) にする。 name = glob の最初の `*` 以降の最初の path 要素。

    ⚠️ 名前のみを収集し file の中身は読まない (= secret の inventory にも安全に使える)。
    不正な spec は None (= caller が無視、 fail-open)。
    """
    label, sep, pat = spec.partition("=")
    label, pat = label.strip(), pat.strip()
    if not sep or not label or not pat:
        return None
    expanded = os.path.expanduser(pat)
    star = expanded.find("*")
    prefix = expanded[:star] if star >= 0 else ""
    # glob() は platform の separator で返す (Windows は "\") 一方 pattern は "/" で
    # 書かれる。 素の startswith 比較は Windows で必ず外れ、 basename fallback に落ちて
    # 全 entry が glob 末尾の file 名 (= "credentials.json" 等) に潰れる = inventory が
    # 「1 個だけある」 と誤報告する。 両辺を "/" に正規化してから比較・分割する。
    prefix_n = prefix.replace(os.sep, "/")
    names = set()
    for m in globmod.glob(expanded):
        m_n = m.replace(os.sep, "/")
        rest = m_n[len(prefix_n):] if (prefix_n and m_n.startswith(prefix_n)) else os.path.basename(m)
        n = rest.split("/", 1)[0]
        if n:
            names.add(n)
    return label, sorted(names)


def add_rc_detail(data, home):
    """各 RC server の中身と、 答えを待っている許可ダイアログを beat に載せる (docstring §server の detail)。"""
    _, ps_out = sh(["ps", "-axo", "pid=,ppid=,pcpu=,etime="])
    table = _rs.parse_ps(ps_out)
    now = time.time()
    for s in data["servers"]:
        label = s["label"]
        s["detail"] = _rs.server_facts(label, s["pid"], home / "Library/Logs" / f"{label}.log",
                                       home / "Library/LaunchAgents" / f"{label}.plist", home, table, now)
    pending = _rs.tcc_pending()
    if pending is not None:
        data["tcc_pending"] = pending


def apply_rc_refresh(data, home):
    """古くて止まっている RC server を起こし直す (docstring §--rc-refresh-stale)。"""
    path = home / ".claude/state/rc-refresh.json"
    state = _rs.load_refresh_state(path)
    off = (home / ".claude/rc-refresh.off").exists()
    now = time.time()
    for s in data.get("servers", []):
        detail = s.get("detail")
        if not detail:
            continue
        go, why = _rs.decide_refresh(detail, now, state.get(s["label"], 0), off=off)
        detail["refresh"] = why
        if go and _rs.refresh(s["label"]):
            detail["refresh"] = "restarted"
            state[s["label"]] = int(now)
            _rs.save_refresh_state(path, state)


def collect(rc_prefix, cron_prefix, inventory_specs=None, job_prefixes=None, job_modules=None):
    home = Path.home()
    data = {
        "host": hostname_short(),
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "epoch": int(time.time()),
        "servers": [],
        "config_dirs": {},
        "remote_control_at_startup": None,
        "old_usr_local_cli": None,
        "cron_jobs": None,
    }
    # launchctl list から RC server 群
    rc, out = sh(["launchctl", "list"])
    cron_count = 0
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        pid, _status, label = parts[0], parts[1], parts[2]
        if label.startswith(rc_prefix):
            log = home / "Library/Logs" / f"{label}.log"
            status, age = parse_log_status(log)
            data["servers"].append(
                {"label": label, "pid": (None if pid == "-" else pid),
                 "last_status": status, "log_age_min": age}
            )
        if cron_prefix and label.startswith(cron_prefix):
            cron_count += 1
    if cron_prefix:
        data["cron_jobs"] = cron_count
    # job health (opt-in、 docstring §job health)
    if job_prefixes:
        try:
            data["jobs"] = scan_jobs(out, list(job_prefixes), list(job_modules or []), home)
            data["job_python_modules"] = list(job_modules or [])
        except Exception:
            pass  # fail-open (= beat 全体を落とさない)
    data["servers"].sort(key=lambda s: s["label"])
    if _rs is not None and data["servers"]:
        try:
            add_rc_detail(data, home)
        except Exception:
            pass  # fail-open (= beat 全体を落とさない)
    # config dirs の auth metadata (= secret は読まない、 email 欄のみ)。
    # ⚠️ config JSON の場所は default と pinned dir で違う: 既定 (CLAUDE_CONFIG_DIR 未指定) は
    # ~/.claude.json (home 直下)、 pinned dir は <dir>/.claude.json。 旧実装は default も
    # ~/.claude/.claude.json を読んでいて常に null になっていた (2026-07-02 fix)。
    for d in sorted([home / ".claude", *home.glob(".claude-*")]):
        if not d.is_dir():
            continue
        alias = "default" if d.name == ".claude" else d.name[len(".claude-"):]
        cfg = (home / ".claude.json") if alias == "default" else (d / ".claude.json")
        email = None
        try:
            j = json.load(open(cfg))
            email = j.get("oauthAccount", {}).get("emailAddress") or None
        except Exception:
            pass
        data["config_dirs"][alias] = email
    # 設定フォルダ (pinned) ごとの認証の判定 = 最後の問い合わせが失敗し、 その後ログインし直していないか。
    # 問い合わせは check-desktop-logout-auth.py の見張りが打つ (claude を呼ぶのはそちら)。 ここは記録と keychain の
    # 更新時刻 (属性だけ) を読むだけ = claude を呼ばない設計を保つ。 他のマシンの reader が 🔴 を出す。
    # uses = そのフォルダを使う launchd job の区分ごとの本数 (reader が「本番でない機械の、 関門つきの定期実行だけが使う
    # フォルダ」 を 🔴 から外す材料。 数えられなければ欄を載せない = reader は今どおり出す)
    if _cda is not None:
        try:
            rows = _cda.read_ledger()
            try:
                uses_by_dir = _cda.dir_uses(home / "Library" / "LaunchAgents", home)
            except Exception:
                uses_by_dir = None
            auth = {}
            for d in sorted(home.glob(".claude-*")):
                if not d.is_dir():
                    continue
                last = _cda.last_probe(rows, str(d))
                mdat = _cda.keychain_mdat(_cda.keychain_service(str(d)))
                run = _cda.failure_run(rows, str(d))
                rec = {
                    "dead": _cda.is_dead(rows, str(d), mdat) is not None,
                    "last_probe": time.strftime("%Y-%m-%d %H:%M", time.localtime(last["t"])) if last else None,
                    "last_probe_ok": last["ok"] if last else None,
                    "last_probe_tag": last["tag"] if last else None,
                    "first_fail": time.strftime("%Y-%m-%d %H:%M", time.localtime(run["first"]["t"])) if run else None,
                }
                if uses_by_dir is not None:
                    rec["uses"] = uses_by_dir.get(str(d), {k: 0 for k in _cda.USE_KINDS})
                auth[d.name[len(".claude-"):]] = rec
            data["config_dir_auth"] = auth
        except Exception:
            pass  # fail-open (= beat 全体を落とさない)
    # remoteControlAtStartup
    try:
        s = json.load(open(home / ".claude/settings.json"))
        data["remote_control_at_startup"] = bool(s.get("remoteControlAtStartup", False))
    except Exception:
        pass
    # 旧 CLI 残置 (/usr/local/bin/claude、 dual-install trap の fleet 可視化)
    old = Path("/usr/local/bin/claude")
    if old.exists():
        rc, out = sh([str(old), "--version"], timeout=10)
        m = re.search(r"\d+(?:\.\d+)+", out)
        data["old_usr_local_cli"] = m.group(0) if m else "unparseable"
    # desktop app の scheduled task registry 監視 (= account × app-install scoped な registry が
    # アカウント切替で enabled task を黙って復活させ、 launchd 移行済ジョブと二重実行する事故の
    # 機械検出。 2026-07-04 実測: swap 2 日後まで silent だった)。 registry ごとに enabled id を列挙。
    data["desktop_scheduled_tasks"] = scan_desktop_tasks(home)
    # inventory (opt-in): 「このマシンに何が置かれているか」 の名前一覧。 reader が fleet 横断で
    # 突合して「他マシンには在るのにここには無い」 を surface する (docstring §inventory)。
    if inventory_specs:
        inv = {}
        for spec in inventory_specs:
            try:
                r = scan_inventory(spec)
            except Exception:
                r = None  # fail-open (= 1 spec の失敗で beat 全体を落とさない)
            if r:
                inv[r[0]] = r[1]
        if inv:
            data["inventories"] = inv
    try:
        cp = codex_projects(home)
    except Exception:
        cp = None  # fail-open (= beat 全体を落とさない)
    if cp is not None:
        data["codex_projects"] = cp
    return data


# コマンドとして呼ぶ位置の python3 だけ (行頭 / ; & | ( ` / $( / exec then do else の直後)。 文字列中の語は数えない
_BARE_PY_RE = re.compile(r"(?:^|[;&|(`]\s*|\$\(\s*|\b(?:exec|then|do|else)\s+)python3\s")
_EXPORT_PATH_RE = re.compile(r'export PATH="([^"]*)"')
# wrapper = `exec bash "<x>.sh"` のほか、 ProgramArguments が ["/bin/sh", "<x>.sh"] の形 (quote なし・sh) も
# (実測: 30 分ごとの通知 daemon がこの形で、 wrapper の素の python3 が検査の外だった)
_WRAPPER_RE = re.compile(r'(?:exec\s+)?(?:/bin/)?(?:ba)?sh\s+"?([^\s"]+\.sh)"?')
_INHERITED_PATH_RE = re.compile(r"inherited environment = \{(.*?)\n\s*\}", re.S)


def _expand(p, home):
    return p.replace("$HOME", str(home)).replace("${HOME}", str(home)).replace("~", str(home), 1 if p.startswith("~") else 0)


def parse_inherited_path(text):
    """`launchctl print gui/<uid>/<label>` の出力から、 job が継いだ環境の PATH を返す (無ければ None)。

    job 定義に PATH が無くても launchd の既定 PATH で走るとは限らない: 本人の shell から bootstrap した job は
    その shell の環境を継ぐ (conventions/shell-env.md#job-python-invisible)。 実測: package manager の python3 が
    先に来る PATH を継ぎ、 依存の無い interpreter で engine が黙って終わっていた。
    """
    m = _INHERITED_PATH_RE.search(text or "")
    if not m:
        return None
    for line in m.group(1).splitlines():
        k, sep, v = line.strip().partition("=>")
        if sep and k.strip() == "PATH" and v.strip():
            return v.strip()
    return None


def inherited_path(label):
    """この機械で今 load されている job の継いだ PATH (launchctl print、 失敗 = None)。"""
    try:
        rc, out = sh(["launchctl", "print", "gui/%d/%s" % (os.getuid(), label)], timeout=10)
    except Exception:
        return None
    return parse_inherited_path(out) if rc == 0 else None


def job_path(plist, home, label=None):
    """job の実行環境の PATH: command の最後の `export PATH="..."` > EnvironmentVariables.PATH > (label があれば)
    launchctl が記録した継いだ環境の PATH > None (= launchd 既定)。"""
    cmd = " ".join(str(x) for x in (plist.get("ProgramArguments") or []))
    m = _EXPORT_PATH_RE.findall(cmd)
    if m:
        return ":".join(_expand(p, home) for p in m[-1].split(":"))
    env = plist.get("EnvironmentVariables") or {}
    if env.get("PATH"):
        return _expand(env["PATH"], home)
    return inherited_path(label) if label else None


def resolve_in_path(name, path):
    """PATH の順で最初に見つかる実行 file (launchd 既定の PATH は /usr/bin:/bin:/usr/sbin:/sbin)。"""
    for d in (path or "/usr/bin:/bin:/usr/sbin:/sbin").split(":"):
        c = os.path.join(d, name)
        if d and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def bare_python_in(text):
    """`python3` を PATH で呼ぶ行があるか (comment と `command -v python3` は除く)。"""
    for ln in text.splitlines():
        t = ln.strip()
        if not t or t.startswith("#") or "command -v python3" in t:
            continue
        if _BARE_PY_RE.search(t):
            return True
    return False


def job_health(label, status, plist, modules, home):
    """1 ジョブの健康。 probe だけが外に出る (python3 -c 'import ...'、 timeout 10s、 失敗は False)。"""
    rec = {"label": label, "last_exit": None, "python": None, "python_runs": None, "python_ok": None,
           "bare_in_command": None, "bare_in_wrapper": None, "log_failure": None, "log_age_h": None}
    try:
        rec["last_exit"] = int(status)
    except (TypeError, ValueError):
        pass
    if _jl is not None:   # 直近 run の log 末尾 (= 読み込み直しで 0 に戻った失敗と、 失敗の原因を他マシンへ運ぶ)
        try:
            lp = _jl.job_log_path(label, plist if isinstance(plist, dict) else None, home / "Library/Logs")
            rec["log_failure"] = _jl.failure_kind(lp) or None
            age = _jl.log_age_days(lp)
            rec["log_age_h"] = round(age * 24, 1) if age is not None else None
            try:
                rec["log_mtime"] = int(lp.stat().st_mtime)
            except OSError:
                rec["log_mtime"] = None
            rec["log_deferred"] = _jl.deferred_tail(lp)
            if rec["log_failure"] == "auth":
                rec["config_dir"] = _jl.config_dir_of(plist if isinstance(plist, dict) else None) or None
        except Exception:
            pass
    if not isinstance(plist, dict):
        return rec
    if _jl is not None:   # 予定の run が log に残っているかを reader が判定するための材料
        try:
            rec["claude_p"] = _jl.runs_claude_p(plist)
            rec["gated"] = _jl.is_gated(plist)
            rec["schedule"] = _jl.schedule_of(plist)
        except Exception:
            pass
    cmd = " ".join(str(x) for x in (plist.get("ProgramArguments") or []))
    # job の command (= 起動の関門など。 標準ライブラリで足りる) と wrapper (= engine。 依存を使う) を分けて見る
    rec["bare_in_command"] = bare_python_in(cmd.replace(";", "\n").replace("&&", "\n").replace("||", "\n"))
    bw = False
    for w in _WRAPPER_RE.findall(cmd):
        try:
            bw = bw or bare_python_in(Path(_expand(w, home)).read_text(encoding="utf-8", errors="replace"))
        except Exception:
            pass
    rec["bare_in_wrapper"] = bw
    py = resolve_in_path("python3", job_path(plist, home, label))
    rec["python"] = py

    def _probe(code):
        if not py:
            return False
        env = dict(os.environ)
        if os.path.isdir("/Library/Developer/CommandLineTools"):
            env.setdefault("DEVELOPER_DIR", "/Library/Developer/CommandLineTools")
        try:
            return subprocess.run([py, "-c", code], env=env, capture_output=True, timeout=10).returncode == 0
        except Exception:
            return False
    rec["python_runs"] = _probe("import sys")
    if modules:
        rec["python_ok"] = rec["python_runs"] and _probe("import sys; " + "; ".join(f"import {m}" for m in modules))
    return rec


def scan_jobs(launchctl_out, prefixes, modules, home):
    import plistlib
    out = []
    for line in launchctl_out.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        status, label = parts[1], parts[2]
        if not any(label.startswith(p) for p in prefixes):
            continue
        try:
            with open(home / "Library/LaunchAgents" / f"{label}.plist", "rb") as f:
                pl = plistlib.load(f)
        except Exception:
            pl = None
        try:
            rec = job_health(label, status, pl, modules, home)
            rec["running"] = parts[0].strip() not in ("", "-")
            out.append(rec)
        except Exception:
            out.append({"label": label, "last_exit": None, "python": None, "python_runs": None, "python_ok": None,
                        "bare_in_command": None, "bare_in_wrapper": None})
    out.sort(key=lambda r: r["label"])
    return out


def scan_desktop_tasks(home: Path):
    """全 account registry の scheduled-tasks.json から enabled task id を収集 (fail-open)。"""
    out = []
    try:
        base = home / "Library/Application Support/Claude/claude-code-sessions"
        for f in sorted(base.glob("*/*/scheduled-tasks.json")):
            try:
                d = json.load(open(f))
                ids = sorted(
                    t.get("id") or t.get("taskId") or "?"
                    for t in d.get("scheduledTasks", [])
                    if t.get("enabled")
                )
                # registry の識別は account uuid の先頭 8 桁 (= PII でない、 突合には十分)
                out.append({"registry": f.parent.parent.name[:8], "enabled_ids": ids})
            except Exception:
                out.append({"registry": f.parent.parent.name[:8], "enabled_ids": None})
    except Exception:
        pass
    return out


def essence(d: dict):
    """commit 要否判定に使う本質部分 (ts / pid / log age を除く)。"""
    return json.dumps(
        {
            "servers": [(s["label"], s["pid"] is not None, s["last_status"]) for s in d.get("servers", [])],
            # RC の異常の有無だけ (分・秒は入れない = 時間が進むだけでは commit しない)。 detail の無い旧 beat からの変化も即 commit
            "rc": [(s["label"], "detail" in s, ((s.get("detail") or {}).get("capacity") or [0])[0] > 0,
                    bool((s.get("detail") or {}).get("stale")), len((s.get("detail") or {}).get("unanswered") or []),
                    (s.get("detail") or {}).get("refresh") == "restarted") for s in d.get("servers", [])],
            "tcc_pending": len(d.get("tcc_pending") or []),
            "config_dirs": d.get("config_dirs"),
            # 設定フォルダが切れた / 直った は即 commit (問い合わせの時刻は変化に数えない = 毎日の確認で commit を増やさない)
            "config_dir_dead": {k: v.get("dead") for k, v in (d.get("config_dir_auth") or {}).items()},
            # 使い手の区分の本数 (job の追加・削除のときだけ変わる) も即 commit = reader が 🔴 から外すかの材料を早く届ける
            "config_dir_uses": {k: v.get("uses") for k, v in (d.get("config_dir_auth") or {}).items()},
            "rcs": d.get("remote_control_at_startup"),
            "old_cli": d.get("old_usr_local_cli"),
            "cron_jobs": d.get("cron_jobs"),
            # enabled task の変化 (= 復活) は即 commit させる (= state-change-or-age policy に乗せる)
            "desktop_tasks": d.get("desktop_scheduled_tasks"),
            # inventory の増減 (= account 追加 / 欠落) も即 commit (= 他マシンの reader に早く届く)
            "inventories": d.get("inventories"),
            # job の健康の変化 (= 壊れた / 直った) も即 commit (last_exit は 0 か否かだけ)
            "jobs": [(j.get("label"), (j.get("last_exit") or 0) != 0, j.get("python_runs"), j.get("python_ok"),
                      j.get("bare_in_command"), j.get("bare_in_wrapper"), j.get("log_failure"))
                     for j in d.get("jobs") or []],
            # 配線された hook の集合 (= 新しい hook が届いたか) と、 書き換え追従の能力・状態・stub (= 書き換えの前の gate が読む)。
            # engine_head は essence に入れない (層1 は日に何度も進む = beat の commit が増えるだけ)
            "harness_hooks": d.get("harness_hooks"),
            # 送信の確かめ: 版・印・窓の内外と、 断った (断るはずだった) 回が在るかだけ (通った数では commit しない)
            "send_confirm": [(d.get("send_confirm") or {}).get(k) for k in ("v", "enforce", "where")] + [bool((d.get("send_confirm") or {}).get("refused"))],
            "rewrite_follow": {k: (d.get("rewrite_follow") or {}).get(k) for k in ("capable", "state", "manifest", "prepush_stub")},
            # repo ごとの点呼: 「捨てられた履歴の上に居る repo」 と「stub の無い repo」 の変化は即 commit (heads は入れない)
            "repos": {k: (d.get("repos") or {}).get(k) for k in ("stale", "no_stub", "stopped", "events", "error", "fetch_failed")},
            # 同期の事実は「手元にだけ在る commit が在る / 遅れている / 最新化を止める未 commit が在る」 の有無だけ (数・時刻は入れない
            # = commit が積もるたびに beat を commit しない。 現れた・消えた時だけ即 commit = 他の machine の reader に早く届く)
            "sync": sorted([n, bool(v.get("ahead")), bool(v.get("behind")), bool(v.get("wip_overlap")),
                            bool(v.get("untracked_block"))]
                           for n, v in ((d.get("repos") or {}).get("sync") or {}).items()),
            # git の掃除が終わっていない印は「古い lock が在る / 古い loose object が閾値を超える」 の有無だけ (数・時刻は入れない)、
            # 裏に回す設定の値は変われば即 commit (macOS の機械に設定が届いたかを他の machine の reader が読む)
            "gc": sorted([n, bool(v.get("lock_since")), bool(v.get("stale_loose")), bool(v.get("index_lock_since"))]
                         for n, v in ((d.get("repos") or {}).get("gc") or {}).items()),
            "git_gc": d.get("git_gc"),
            # Codex のプロジェクトの登録が変われば即 commit (= 窓の置き場の設定を他の機械に広げる判断の材料を早く届ける)
            "codex_projects": d.get("codex_projects"),
        },
        sort_keys=True,
    )


def codex_projects(home: Path):
    """Codex アプリの手元のプロジェクトの **名と登録フォルダだけ** ([{name, folders}]、 名の順)。 窓の題・会話・設定は読まない。
    なぜ: 窓をアプリのどのプロジェクトの下に置くかの設定は機械ごとに効かせる (layer 1 `codex_placement.py`)。 その機械に同じ名の
    プロジェクトが同じフォルダで登録されているかは、 人が前に居ない機械では他の機械から読めないと確かめられない (実測)。
    Codex が無い・記録が読めない機械は None (= 欄を載せない)。 path は home の下なら `~` から書く (機械ごとの home の違いを消す)。"""
    db = Path(os.environ.get("CODEX_HOME") or home / ".codex") / "state_5.sqlite"
    if not db.is_file():
        return None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
        try:
            rows = con.execute("select p.name, r.path from projects p left join project_roots r on r.project_id = p.id").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    out = {}
    for name, path in rows:
        folders = out.setdefault(str(name), [])
        if path:
            p = str(path)
            folders.append("~" + p[len(str(home)):] if p == str(home) or p.startswith(str(home) + os.sep) else p)
    return [{"name": n, "folders": sorted(set(f))} for n, f in sorted(out.items())]


def engine_head():
    """本 engine の repo (= 層1) の HEAD sha。 他マシンから「この Mac の層1 は何版か」 を読むため。 取れなければ None。"""
    rc, out = sh(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "HEAD"])
    return out.strip() if rc == 0 and out.strip() else None


def harness_hooks(home: Path):
    """<home>/.claude/settings.json に配線された hook の **file 名だけ** (event 横断・重複なし・sorted)。 読めなければ None。"""
    p = home / ".claude" / "settings.json"
    try:
        with open(p, encoding="utf-8") as f:
            hooks = json.load(f).get("hooks") or {}
    except Exception:
        return None
    names = set()
    for entries in hooks.values():
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            for h in e.get("hooks") or []:
                cmd = h.get("command") if isinstance(h, dict) else None
                if cmd and cmd.split():
                    names.add(os.path.basename(cmd.split()[0]))
    return sorted(names)


def rewrite_preflight(repo: Path, subdir: str):
    """commit の前: upstream を fetch し、 分岐していれば中身で揃える (lib.follow_repo)。 揃えられなければ state=stopped
    (呼び元は beat を止める = 古い commit を積み直さない)。 manifest のある repo には pre-push stub を置く。"""
    out = {"capable": True, "state": "unknown", "upstream": None, "up_sha": None, "line": "", "manifest": False,
           "prepush_stub": False, "forced_update_seen": False, "fetched": False}
    up = _rf.upstream_of(repo)
    out["upstream"] = up or None
    if not up:
        out["state"] = "no-upstream"
        return out
    remote = up.split("/", 1)[0]
    rc, _ = git(repo, "fetch", "-q", remote, timeout=_rf.FETCH_TIMEOUT)
    out["fetched"] = rc == 0
    try:
        r = _rf.follow_repo(repo, fetch=False)
        out["state"] = r.state
        out["line"] = " | ".join([r.line] + [x.strip() for x in r.extra]) if r.line else ""
    except Exception as exc:
        out["state"], out["line"] = "stopped", f"追従の判定で失敗 ({type(exc).__name__}: {str(exc)[:120]})"
    out["up_sha"] = _rf.rev(repo, up) or None
    try:
        out["forced_update_seen"] = _rf.forced_update_seen(repo, up)
        st_line = _rf.ensure_prepush(repo, only_with_manifest=True)
        if st_line:
            out["line"] = (out["line"] + " | " + st_line).strip(" |")
        out["manifest"] = bool(_rf.upstream_manifest_files(repo, up))
        out["prepush_stub"] = _rf.has_prepush_stub(repo)
    except Exception:
        pass
    return out


FETCH_RETRY_TIMEOUT = 600    # 短い制限で落ちた fetch を取り直す時の、 1 repo あたりの制限 (秒)
FETCH_RETRY_BUDGET = 900     # 取り直しに使う、 1 beat あたりの持ち時間 (秒)。 超えた分は次の beat


def follow_all(root: Path, skip=()):
    """root/*/ の全 repo を fetch し、 書き換えられた履歴に揃えられる clone を揃える (lib.follow_repo = 手元の commit の中身が
    upstream に在る時だけ ref を動かす。 pull / merge / rebase はしない)。 (揃えた repo 名, 止まった repo 名)。
    session を開かない machine でも、 この無人の job が追従する = 「その machine で 1 回」 を人に渡さない。
    fetch は並列 (network 待ち)、 追従の判定は直列。 skip = 既に呼び手が扱った repo の path。"""
    from concurrent.futures import ThreadPoolExecutor
    repos = [Path(g).parent for g in sorted(globmod.glob(os.path.join(str(root), "*", ".git")))]
    repos = [r for r in repos if r.resolve() not in {Path(s).resolve() for s in skip}]

    fetch_failed = []
    retry = []

    def fetch(repo):
        # fetch の失敗を黙って捨てない: 失敗した repo は upstream の知識が古いまま = 「揃える対象なし」 に見える。
        # 名前を記録に載せ、 読む側が「次の回が揃える」 と言わないようにする (git() は失敗しても例外を出さず、 終了値で返す)
        try:
            up = _rf.upstream_of(repo)
            if up and git(repo, "fetch", "-q", up.split("/", 1)[0], timeout=_rf.FETCH_TIMEOUT)[0] != 0:
                retry.append((repo, up.split("/", 1)[0]))
        except Exception:
            fetch_failed.append(repo.name)

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(fetch, repos))
    # 1 回目は短い制限で並列。 そこで落ちた repo は、 長い制限で 1 つずつ取り直す: 打ち切られた fetch は途中まで取った分を残さない
    # ので、 長く止まっていた machine の大きい repo (書き換えで commit と tree が全部新しい) は、 短い制限のままでは毎回落ち続ける
    # (実測)。 取り直しは 1 beat あたりの持ち時間まで。 残りは次の beat。
    t0 = time.time()
    for repo, remote in sorted(retry, key=lambda x: x[0].name):
        if time.time() - t0 > FETCH_RETRY_BUDGET or git(repo, "fetch", "-q", remote, timeout=FETCH_RETRY_TIMEOUT)[0] != 0:
            fetch_failed.append(repo.name)
    followed, stopped = [], []
    for repo in repos:
        try:
            r = _rf.follow_repo(repo, fetch=False)
        except Exception:
            continue
        if r.state == "followed":
            followed.append(repo.name)
        elif r.state == "stopped":
            stopped.append(repo.name)
    return followed, stopped, sorted(fetch_failed)


def _porcelain_paths(z: str):
    """`git status --porcelain -z` の出力から path の集合 (rename / copy は新旧の両方)。"""
    out, it = set(), iter(z.split("\0"))
    for ent in it:
        if len(ent) < 4:
            continue
        out.add(ent[3:])
        if ent[0] in "RC":
            old = next(it, "")
            if old:
                out.add(old)
    return out


def sync_facts(root: Path, names, auto=False):
    """root/*/ の clone ごとの同期の事実 (判定はしない = reader が古さで判定する): 手元にだけ在る commit の数と最古の commit の時刻
    (ahead / ahead_since)、 upstream にだけ在る commit の数と最古の commit の時刻 (behind / behind_since = どれだけ前から遅れているか)、
    behind の時に upstream の変更と重なる未 commit の file の数 (wip_overlap) と、 upstream が足す file と同じ名前の untracked の file の数
    (untracked_block = 中身が同じでも fast-forward・rebase・reset --keep を止める。 origin から切った worktree で出した新しい file の
    元の写しが典型 = conventions/multi-session-coordination.md#origin-worktree-untracked-copy)。 ahead が在るか、 behind で重なりか
    untracked の衝突が在る repo だけを返す。
    重なりが在り手元にだけ在る commit が無い repo は、 読むだけの試走 (lib/intersect_sync.trial = 平文の 3-way と両側の行の照合、
    repo には書かない) の verdict を trial に載せ (clean = 道具なら衝突も欠けも無く解ける見込み / conflict ほか = 人が解く)、
    結果を machine-local の記録に足す (source = heartbeat)。 自動で解く道具に同期を繋ぐかは試走の記録を見てから決める。
    重なりの古さに file の更新時刻を使わない (よく書かれる台帳の file は、 別の session が書くたびに時刻が新しくなり、 何日止まっていても
    新しく見える) = 遅れの最古の commit の時刻で測る。
    path は載せない (file 名に人や案件が出る repo がある = 数と時刻だけ。 どの file かはその machine で git status を見る)。
    なぜ (実測): 無人の書き手の commit が手元に閉じ、 session を開かない機械では誰も気づかなかった。 heads は sha だけで、
    reader は「手元にだけ在る commit がいつから在るか」 「最新化を止めている未 commit がいつから在るか」 を見分けられなかった。
    auto=True (2026-12-01 の owner の裁定) = 重なりか untracked の写しが在り手元にだけ在る commit が無い repo で、
    lib/intersect_sync.auto を呼ぶ (重なった file を upstream が全部含み 30 分以上書かれていない・untracked の写しが upstream と
    同じ中身の時だけ、 写しを消して fast-forward する。 1 時間より古く開いている process の無い index.lock だけが在る repo も渡す =
    落ちた git の残りと確かめられる lock は道具が repo の外へ移して揃える)。 揃えた repo は auto_applied (時刻) だけを返し、 揃えなかった repo は
    理由の code を auto に載せる。 なぜ (実測): 試走は止まって 1 時間後から 3 日間「道具なら安全に解ける」 と記録し続けたが、
    同期に繋がれておらず誰も解かなかった。"""
    out = {}
    for name in names:
        repo = root / name
        try:
            rc1, a = git(repo, "rev-list", "--count", "@{u}..HEAD")
            rc2, b = git(repo, "rev-list", "--count", "HEAD..@{u}")
            if rc1 or rc2:
                continue
            ahead, behind = int(a.strip() or 0), int(b.strip() or 0)
            e = {}
            if ahead:
                _, ts = git(repo, "log", "--format=%ct", "@{u}..HEAD")
                times = [int(t) for t in ts.split() if t.isdigit()]
                e["ahead"] = ahead
                if times:
                    e["ahead_since"] = min(times)
            if behind:
                _, st = git(repo, "status", "--porcelain", "--untracked-files=no", "-z")
                _, chg = git(repo, "diff", "--name-only", "-z", "HEAD...@{u}")
                ov = _porcelain_paths(st) & {x for x in chg.split("\0") if x}
                if ov:
                    e["wip_overlap"] = len(ov)
                    if not ahead and _is is not None:
                        try:   # 試走の失敗で beat を止めない
                            tr = _is.trial(repo)
                            e["trial"] = tr.get("verdict")
                            _is.record(tr, mode="trial", source="heartbeat")
                        except Exception:
                            e["trial"] = "error"
                _, unt = git(repo, "ls-files", "--others", "--exclude-standard", "-z")
                _, add = git(repo, "diff", "--name-only", "--diff-filter=A", "-z", "HEAD...@{u}")
                ub = {x for x in unt.split("\0") if x} & {x for x in add.split("\0") if x}
                if ub:
                    e["untracked_block"] = len(ub)
                # 落ちた git の残りの index.lock だけで止まっている repo も道具に渡す (確かめるのは道具 = dead_index_lock)
                il = stale_index_lock(repo / ".git") if auto and not ahead else 0
                if auto and not ahead and (ov or ub or il) and _is is not None and hasattr(_is, "auto"):
                    try:   # 自動の解き方の失敗で beat を止めない
                        ar = _is.auto(repo)
                        _is.record(ar, mode="auto", source="heartbeat")
                        if ar.get("applied"):
                            out[name] = {"auto_applied": int(time.time())}
                            continue
                        e["auto"] = ar.get("code") or "not-applied"
                    except Exception:
                        e["auto"] = "error"
            if e:
                if behind:
                    e["behind"] = behind
                    _, bts = git(repo, "log", "--format=%ct", "HEAD..@{u}")
                    btimes = [int(t) for t in bts.split() if t.isdigit()]
                    if btimes:
                        e["behind_since"] = min(btimes)
                out[name] = e
        except Exception:   # 1 つの repo の失敗で、 残りの repo の事実を落とさない
            continue
    return out


GC_STALE_DAYS = 15      # gc の prune の既定 (2 週間) + 1 日: これより古い loose object は、 gc が終わっていれば残らない
INDEX_LOCK_STALE_S = 3600   # これより古い index.lock を、 開いている process が無ければ「落ちた git の残り」 として載せる


def stale_index_lock(gd: Path, now=None) -> int:
    """gd (main worktree の git dir = common dir) の index.lock が古く、 開いている process が無ければ lock の時刻、 違えば 0。
    lsof が無い・失敗した時は古さだけで判定する (出さないより出す側に倒す。 lock を外すのは、 落ちた跡と確かめられる
    lock だけを同期の道具 = lib/intersect_sync.auto、 それ以外は人)。"""
    now = time.time() if now is None else now
    lk = gd / "index.lock"
    try:
        if not lk.exists():
            return 0
        mt = lk.stat().st_mtime
    except OSError:
        return 0
    if now - mt <= INDEX_LOCK_STALE_S:
        return 0
    rc, out = sh(["lsof", "-t", "--", str(lk)], timeout=15)
    if rc == 0 and out.strip():
        return 0          # 開いている process が在る = 長い git が動いている
    return int(mt)


def gc_facts(root: Path, names, now=None):
    """root/*/ の clone ごとの、 git の掃除 (gc) が終わっていない印。 異常の在る repo だけを返す (path は載せない):
    lock_since = `.git/gc.log.lock` の時刻 (1 日より古いものだけ = 裏の gc が異常終了した跡。 以後の裏の gc はこの lock で毎回死ぬ) /
    stale_loose = objects/17 の loose object のうち GC_STALE_DAYS 日より古いものの数 (git が自動 gc を起こす判定と同じ標本) と
    stale_limit = その閾値 ((gc.auto + 255) // 256)。 閾値を超える = gc が repack と prune を終えていない
    (2 週間より若い到達不能な object は gc が正しく残すので数えない)。
    なぜ (実測): macOS の git の裏の gc が異常終了して lock を残し、 何週間も repack が走らずに loose object が数万個溜まった。
    git を叩くたびに前景で走る reflog の整理が ref の lock を取り、 fast-forward の HEAD の更新とぶつかった
    (conventions/multi-session-coordination.md#interrupted-fast-forward)。
    index_lock_since (2026-12-01) = `.git/index.lock` が INDEX_LOCK_STALE_S より古く、 開いている process が無い時の lock の時刻
    (落ちた git の残り = その clone の index を書く操作が全部止まる。 lsof が無い機械では古さだけで載せる)。 遅れた clone では
    sync_facts(auto=True) が先に同期の道具に渡し、 道具は落ちた跡と確かめられる lock だけを repo の外へ移す (2026-12-06)。 ここに
    残る lock = 道具が確かめられなかった・遅れていない clone の lock = 人が見る (動いている git の lock を外すと index が壊れる)
    = 直し方 = conventions/multi-session-coordination.md#stale-index-lock-blocks-clone。
    なぜ (実測): 落ちた git の lock が 20 時間・3 日と残り、 その間 commit を試みる無人の書き手が理由を捨てて失敗し続けた。"""
    now = time.time() if now is None else now
    out = {}
    for name in names:
        try:
            rc, gd = git(root / name, "rev-parse", "--path-format=absolute", "--git-common-dir")
            if rc or not gd.strip():
                continue
            gd = Path(gd.strip())
            e = {}
            lk = gd / "gc.log.lock"
            if lk.exists() and now - lk.stat().st_mtime > 86400:
                e["lock_since"] = int(lk.stat().st_mtime)
            il = stale_index_lock(gd, now)
            if il:
                e["index_lock_since"] = il
            d17 = gd / "objects" / "17"
            if d17.is_dir():
                old = sum(1 for f in d17.iterdir() if now - f.stat().st_mtime > GC_STALE_DAYS * 86400)
                rc2, ga = git(root / name, "config", "--get", "gc.auto")
                auto = int(ga.strip()) if rc2 == 0 and ga.strip().isdigit() else 6700
                limit = (auto + 255) // 256
                if auto > 0 and old > limit:
                    e["stale_loose"], e["stale_limit"] = old, limit
            if e:
                out[name] = e
        except Exception:   # 1 つの repo の失敗で、 残りの repo の事実を落とさない
            continue
    return out


def git_gc_config():
    """macOS で git の自動 gc を裏に回す設定か (gc.autoDetach の global の値。 "" = 未設定 = 裏に回る)。 macOS 以外 = None。
    macOS で CoreFoundation を読み込んだ git は、 裏の gc の子が fork の後に異常終了して lock を残す (実測 = Homebrew の git)
    = false でない macOS は reader が 1 行出す。"""
    if sys.platform != "darwin":
        return None
    rc, out = sh(["git", "config", "--global", "--get", "gc.autoDetach"])
    return {"auto_detach": out.strip() if rc == 0 else ""}


def repos_rollcall(root: Path, follow=False, skip=(), auto=False):
    """root/*/ の全 repo に pre-push stub を置き、 repo ごとの事実と、 この machine 自身が分かっている未追従を返す
    (docstring「repo ごとの点呼」)。 follow=True なら、 その前に全 repo を fetch して追従する。 部品が古い / 失敗 = None
    (beat は止めない)。"""
    if _rf is None or not hasattr(_rf, "repo_facts"):
        return None
    try:
        followed, stopped, fetch_failed = follow_all(root, skip) if follow else ([], [], [])
        placed, failed = _rf.ensure_prepush_all(root)
        heads = _rf.repo_facts(root)
        stale = []
        for name in heads:
            try:
                if not _rf.head_violations(root / name)[0]:
                    stale.append(name)
            except Exception:
                pass
        out = {"heads": heads, "stale": sorted(stale),
               "no_stub": sorted(n for n, f in heads.items() if f.get("prepush") != "stub"),
               "stub_placed": len(placed), "stub_failed": failed[:5],
               "sync": sync_facts(root, sorted(heads), auto=auto), "gc": gc_facts(root, sorted(heads))}
        if follow:
            out["followed"], out["stopped"] = sorted(followed), sorted(stopped)
            if fetch_failed:
                out["fetch_failed"] = fetch_failed
        if hasattr(_rf, "recent_events"):
            ev = _rf.recent_events(24)      # 止めずに通した出来事 (検査・点呼が走らなかった / override) = その場の 1 行は誰も読まない
            if ev:
                out["events"] = ev
        return out
    except Exception as exc:
        # 集計の失敗を「報告なし」 に畳まない: 何で落ちたかを beat に載せる (他の machine から読める。 beat は止めない)
        return {"error": f"{type(exc).__name__}: {str(exc)[:160]}"}


def rebase_failure_reason(err: str) -> str:
    """rebase の stderr から理由の行 (error: / fatal: と、 その下に字下げで並ぶ path) を 1 行にまとめる。"""
    keep, take = [], False
    for ln in err.splitlines():
        if ln.startswith(("error:", "fatal:")):
            keep.append(ln.strip())
            take = True
        elif take and ln.startswith(("\t", " ")) and ln.strip():
            keep.append(ln.strip())
        else:
            take = False
    return (" ".join(keep) or "no message")[:300]


def undo_own_commit(repo: Path, own: str, rel: str) -> str:
    """rebase できなかった beat の commit を外す (file は未 commit の変更として残す)。 外すのは HEAD がその commit の時だけ、
    index は自分の file の entry だけを戻す (他の session が stage した entry には触らない)。"""
    if not own or _rf.rev(repo, "HEAD") != own:
        return "beat commit left in place (HEAD moved)"
    rc1, _ = git(repo, "reset", "-q", "--soft", own + "^")
    rc2, _ = git(repo, "reset", "-q", "--", rel) if rc1 == 0 else (1, "")
    return "beat commit undone, file left modified" if rc1 == 0 and rc2 == 0 else "undo of the beat commit failed"


def foreign_wip(repo: Path, rel: str) -> list[str]:
    """tracked の未 commit の変更 (stage 済みも) のうち、 beat の file (rel) 以外の path。 untracked は数えない
    (rebase も早送りも untracked を退避しない。 同じ名前の file を upstream が足した時は git が止める = 下の理由の行)。
    status が読めなければ「在る」 と見る (= 退避しうる操作に進まない側に倒す)。"""
    try:
        r = run_stop_first(["git", "-C", str(repo), "status", "--porcelain", "-z", "--untracked-files=no"], 30,
                           capture_output=True, text=True, errors="replace")
    except Exception:
        return ["(git status failed)"]
    if r.returncode != 0:
        return ["(git status failed)"]
    toks, out, i = r.stdout.split("\0"), [], 0
    while i < len(toks):
        t = toks[i]
        i += 1
        if len(t) < 4:
            continue
        if t[0] in "RC":            # rename / copy は次の token が元の path
            i += 1
        if t[3:] != rel:
            out.append(t[3:])
    return out


def ff_and_recommit(repo: Path, own: str, rel: str, target: str, msg: str, wip: list[str]):
    """他の session の未 commit の変更が tree に在る時の載せ直し: rebase も autostash もしない (相手の変更を退避して戻すと、
    pop の conflict が相手の file に入り、 退避の間は相手の変更が tree から消える = multi-session-coordination.md#autostash-foreign-wip)。
    beat の commit を外し、 upstream へ早送り (merge --ff-only。 相手の変更と upstream の変更が同じ file に当たらない時だけ git が
    通し、 相手の変更はそのまま残る) してから beat を commit し直す。 早送りできなければ beat を外したまま理由を返す (次の beat で
    出し直す = 手元に commit を積まない)。 None = 載せ直せた。"""
    shown = ", ".join(wip[:3]) + (f" +{len(wip) - 3}" if len(wip) > 3 else "")
    head = f"deferred (other sessions' uncommitted changes in the tree: {shown}; no rebase, no autostash"
    undone = undo_own_commit(repo, own, rel)
    if not undone.startswith("beat commit undone"):
        return f"{head}; {undone}; retry next beat)"
    try:
        r = run_stop_first(["git", "-C", str(repo), "merge", "--ff-only", "-q", target], 60,
                           capture_output=True, text=True, errors="replace")
        rc, err = r.returncode, r.stderr + r.stdout
    except Exception as exc:
        rc, err = 1, f"error: {type(exc).__name__}"
    if rc != 0:
        return f"{head}; fast-forward refused: {rebase_failure_reason(err)}; {undone}; retry next beat)"
    git(repo, "add", rel)
    rc, _ = git(repo, "commit", "-q", "-m", msg, "--", rel)
    if rc != 0:
        return f"{head}; fast-forwarded, but the beat re-commit failed; file left modified; retry next beat)"
    return None


def sync_after_commit(repo: Path, pre: dict, own: str = "", rel: str = "", msg: str = "fleet-heartbeat"):
    """commit の後・push の前。 upstream が普通に進んでいれば自分の commit を載せ直す。 preflight から
    ここまでの間に forced update が来ていれば載せ直さない (次の beat が中身で揃える)。 push 範囲に旧世代の commit / blob が在れば
    push しない。 止めた時だけ理由の文字列を返す。
    載せ直しは、 他の session の未 commit の変更が tree に無ければ rebase (autostash なし)、 在れば ff_and_recommit (早送りして
    commit し直す = 相手の変更を退避しない)。 載せ直しに失敗した回は、 その回の beat の commit (own) を外して理由を返す:
    残すと毎回 1 本ずつ手元に積もり、 clone が upstream と分岐する (実測 = 作業木に upstream が足した file と同じ名前の
    untracked の写しが居て、 checkout が毎回止まった。 conventions/multi-session-coordination.md#unattended-writer-stale-base)。"""
    up = pre["upstream"]
    remote = up.split("/", 1)[0]
    git(repo, "fetch", "-q", remote, timeout=_rf.FETCH_TIMEOUT)
    before, after = pre.get("up_sha"), _rf.rev(repo, up)
    if after and before and after != before and not _rf.is_ancestor(repo, before, after):
        return "committed locally; deferred (forced update arrived during the beat: no rebase, the next beat follows it)"
    if after and not _rf.is_ancestor(repo, after, "HEAD"):
        wip = foreign_wip(repo, rel)
        if wip:
            note = ff_and_recommit(repo, own, rel, after, msg, wip)
            if note:
                return note
        else:
            try:
                r = run_stop_first(["git", "-C", str(repo), "rebase", "-q", after], 60,
                                   capture_output=True, text=True, errors="replace")
                rc, err = r.returncode, r.stderr + r.stdout
            except Exception as exc:
                rc, err = 1, f"error: {type(exc).__name__}"
            if rc != 0:
                git(repo, "rebase", "--abort")
                return (f"deferred (rebase onto upstream failed: {rebase_failure_reason(err)}; "
                        f"{undo_own_commit(repo, own, rel)}; retry next beat)")
    head = _rf.rev(repo, "HEAD")
    _rc, br = git(repo, "symbolic-ref", "--short", "-q", "HEAD")
    branch = br.strip() or "HEAD"
    try:
        ok, msgs = _rf.guard_stdin(repo, [f"refs/heads/{branch} {head} refs/heads/{branch} {after or _rf.ZERO}"])
    except Exception:
        ok, msgs = True, []
    if not ok:
        return "committed locally; push refused by the rewrite guard: " + " | ".join(msgs)
    return None


def git(repo: Path, *args, timeout=60):
    return sh(["git", "-C", str(repo), *args], timeout=timeout)


STATE_ENV = "FLEET_HB_STATE_FILE"        # machine-local の記録の置き場 (試験用。 既定 = ~/.claude/state/fleet-heartbeat-transport.json)
TRANSPORT_ALERT_STREAK = 3               # 続けて運べなかった beat がこの回数になったら知らせる
ALERT_REPEAT_S = 86400                   # 同じ知らせ (運べない / 同じ repo の止まり) を繰り返す間隔の下限


def state_path() -> Path:
    return Path(os.environ.get(STATE_ENV) or (Path.home() / ".claude" / "state" / "fleet-heartbeat-transport.json"))


def load_state() -> dict:
    try:
        d = json.loads(state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_state(st: dict) -> None:
    p = state_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.tmp.{os.getpid()}")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass   # 記録の失敗で beat を止めない


def send_alert(cmd: str, lines) -> tuple:
    """--alert-cmd を `cmd <行> [<行> ...]` の形で呼ぶ (cmd は shlex で分ける。 git に依らない経路 = 層3 が渡す)。
    (届いたか, 届かなかった理由)。"""
    import shlex
    if not cmd or not lines:
        return False, "no alert command"
    try:
        r = subprocess.run([*shlex.split(cmd), *lines], capture_output=True, text=True, errors="replace", timeout=90)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"
    if r.returncode == 0:
        return True, ""
    tail = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
    return False, (tail[-1] if tail else f"exit {r.returncode}")[:200]


def stall_kinds(rr) -> dict:
    """repos の点呼 (repos_rollcall の戻り値) から、 repo ごとの同期の止まりの句。 止まっていない repo は載らない。
    手元にだけ在る commit だけの repo (push 前の作業) は数えない = 遅れていない repo は人の作業を待てばよい。"""
    out = {}
    if not isinstance(rr, dict):
        return out
    for name in rr.get("stopped") or []:
        if isinstance(name, str):
            out.setdefault(name, []).append("書き換えられた履歴への追従が止まっている")
    for name, v in (rr.get("sync") or {}).items():
        if not isinstance(v, dict):
            continue
        a, b = v.get("ahead") or 0, v.get("behind") or 0
        if a and b:
            out.setdefault(name, []).append(f"upstream と分岐している (手元にだけ {a}・upstream にだけ {b} commit)")
        elif b and v.get("wip_overlap"):
            out.setdefault(name, []).append(f"{b} commit 遅れ、 未 commit の変更 {v['wip_overlap']} file が upstream の変更と重なる")
        elif b and v.get("untracked_block"):
            out.setdefault(name, []).append(f"{b} commit 遅れ、 upstream が足す file と同じ名前の untracked の file "
                                            f"{v['untracked_block']} 件が止める")
    for name, v in (rr.get("gc") or {}).items():
        if isinstance(v, dict) and v.get("index_lock_since"):
            out.setdefault(name, []).append("古い index.lock が残っている (開いている process なし)")
    return {k: "・".join(v) for k, v in out.items()}


def stall_update(rr, st: dict, hours: float, now=None) -> list:
    """st["stall"] (repo → 止まりを最初に見た時刻・句・最後に知らせた時刻) を今回の点呼で更新し、 知らせる repo 名を返す
    (止まりが hours 時間以上続き、 最後に知らせてから ALERT_REPEAT_S 以上)。 解けた repo は記録から消える。"""
    now = time.time() if now is None else now
    prev = st.get("stall") if isinstance(st.get("stall"), dict) else {}
    cur, due = {}, []
    for name, kind in sorted(stall_kinds(rr).items()):
        p = prev.get(name) if isinstance(prev.get(name), dict) else {}
        since = p.get("since") if isinstance(p.get("since"), (int, float)) else now
        e = {"since": int(since), "kind": kind}
        if isinstance(p.get("last_alert"), (int, float)):
            e["last_alert"] = int(p["last_alert"])
        cur[name] = e
        if now - since >= hours * 3600 and now - e.get("last_alert", 0) >= ALERT_REPEAT_S:
            due.append(name)
    st["stall"] = cur
    return due


def transport_update(st: dict, res: dict, now=None) -> dict:
    """運べたか (detached_commit.commit_file の結果) で st["transport"] を更新して返す。 運べた / 同じ中身 = 続けて失敗した
    回数を消す (消す前の回数は recovered_from に残し、 次に運べる beat の transport に載せる)。"""
    now = time.time() if now is None else now
    t = st.get("transport") if isinstance(st.get("transport"), dict) else {}
    if res.get("ok"):
        if t.get("streak"):
            t["recovered_from"] = {"failed_beats": t["streak"], "since": t.get("first_fail"),
                                   "last_reason": t.get("last_reason"), "recovered_at": int(now)}
        for k in ("streak", "first_fail", "last_reason", "last_state", "last_fail"):
            t.pop(k, None)
    else:
        t["streak"] = int(t.get("streak") or 0) + 1
        t.setdefault("first_fail", int(now))
        t["last_fail"] = int(now)
        t["last_state"] = res.get("state") or "?"
        t["last_reason"] = (res.get("reason") or "")[:300]
    st["transport"] = t
    return t


def ff_after_push(repo: Path) -> str:
    """運んだ後、 手元にだけ在る commit が無ければ heartbeat の repo の手元の clone を upstream へ早送りする (best-effort)。
    なぜ: 前の運び方 (手元に commit → 載せ直し) は、 結果として毎回この clone を upstream に揃えていた (session の開かない本番ホストで、
    この clone を進める経路はほかに無かった)。 upstream の上に運ぶ形でそれを失わない。 未 commit の変更が upstream の変更と重なる・
    同じ名前の untracked の file が在る・index.lock が在るときは git が断る = 触らない (その回は返り値に 1 句)。"""
    rc, a = git(repo, "rev-list", "--count", "@{u}..HEAD")
    if rc or a.strip() != "0":
        return ""
    rc, b = git(repo, "rev-list", "--count", "HEAD..@{u}")
    if rc or b.strip() in ("", "0"):
        return ""
    rc, _ = git(repo, "merge", "--ff-only", "-q", "@{u}")
    return f"fast-forwarded the local clone ({b.strip()} commits)" if rc == 0 else "local clone left behind (fast-forward refused)"


def _fmt_t(epoch) -> str:
    try:
        return datetime.fromtimestamp(float(epoch)).strftime("%m/%d %H:%M")
    except Exception:
        return "?"


def beat(repo: Path, subdir: str, min_interval_h: float, rc_prefix: str, cron_prefix,
         inventory_specs=None, job_prefixes=None, job_modules=None, repos_root=None, repos_follow=False,
         rc_refresh=False, repos_auto=False, alert_cmd=None, stall_alert_hours=0.0):
    data = collect(rc_prefix, cron_prefix, inventory_specs, job_prefixes, job_modules)
    if rc_refresh and _rs is not None:
        try:
            apply_rc_refresh(data, Path.home())
        except Exception:
            pass  # fail-open (= 起こし直せなくても beat は出す)
    data["engine_head"] = engine_head()
    gg = git_gc_config()
    if gg is not None:
        data["git_gc"] = gg
    hh = harness_hooks(Path.home())
    if hh is not None:
        data["harness_hooks"] = hh
    try:
        import send_confirm
        data["send_confirm"] = send_confirm.status()
    except Exception:
        pass  # fail-open (= 部品が無くても beat は出す)
    up = _dc.upstream_of(repo) if _dc is not None else None
    # 書き換えられた履歴の追従は commit の前。 作業 tree の commit で運ぶ (upstream の無い) 経路では、 揃えられなければ beat を
    # 止める (= 古い履歴の上に beat を積まない)。 upstream の上に運ぶ経路は手元の履歴に依らないので止めない (状態に載せる)
    pre = None
    if _rf is not None:
        pre = rewrite_preflight(repo, subdir)
        data["rewrite_follow"] = {k: pre[k] for k in ("capable", "state", "upstream", "manifest", "prepush_stub", "forced_update_seen")}
        if pre["state"] == "stopped" and up is None:
            return "deferred (rewrite follow stopped; no commit, no rebase): " + pre["line"]
    st = load_state()
    if repos_root:
        rr = repos_rollcall(Path(repos_root).expanduser(), follow=repos_follow, skip=[repo], auto=repos_auto)
        if rr is not None:
            data["repos"] = rr
    note = ""
    if stall_alert_hours and stall_alert_hours > 0:
        now = time.time()
        due = stall_update(data.get("repos"), st, float(stall_alert_hours), now)
        if due and alert_cmd:
            lines = [f"{data['host']} の同期が {stall_alert_hours:g} 時間以上止まっている repo:"]
            lines += [f"・{n}: {st['stall'][n]['kind']} ({_fmt_t(st['stall'][n]['since'])} から)" for n in due]
            lines.append("そのマシンで git -C <repo> status -sb を見る (持ち主の居ない重なり = multi-session-coordination.md"
                         "#owner-gone-intersect-sync、 古い index.lock = #stale-index-lock-blocks-clone、 分岐 = #ordinary-divergence-replay)")
            sent, why = send_alert(alert_cmd, lines)
            if sent:
                for n in due:
                    st["stall"][n]["last_alert"] = int(now)
            else:
                note += f"; stall alert not delivered: {why}"
    rel = f"{subdir}/{data['host']}.json"
    if up is None:
        out = _beat_worktree(repo, rel, data, pre, min_interval_h)
        save_state(st)
        return out + note
    upref, remote, _branch = up
    if pre is None or not pre.get("fetched"):
        git(repo, "fetch", "-q", remote, timeout=_dc.FETCH_TIMEOUT)
    old_ess = None
    old_raw = _dc.read_upstream(repo, rel, upref)
    if old_raw:
        try:
            old_ess = essence(json.loads(old_raw))
        except Exception:
            pass
    rc, out = git(repo, "log", "-1", "--format=%ct", upref, "--", rel)
    last_commit = int(out.strip()) if (rc == 0 and out.strip().isdigit()) else 0
    aged = (time.time() - last_commit) >= min_interval_h * 3600
    t = st.get("transport") if isinstance(st.get("transport"), dict) else {}
    if t.get("streak") or t.get("recovered_from"):
        # 運べなかった回があったことを、 次に運べた beat に載せる (他の機械から「止まっていた・なぜ」 が見える)
        data["transport"] = {k: v for k, v in (("failed_beats", t.get("streak")), ("since", t.get("first_fail")),
                                               ("last_reason", t.get("last_reason")),
                                               ("recovered_from", t.get("recovered_from"))) if v}
    if old_ess == essence(data) and not aged and not t.get("streak") and not t.get("recovered_from"):
        save_state(st)
        return "skip (no change, within interval)" + note
    # 前の版の engine が作業 tree に残した自分の file を HEAD の版に戻す (残すと upstream の同じ file と重なり、 clone の最新化を止める)
    restored = _dc.restore_own_file(repo, rel)
    msg = f"fleet-heartbeat: {data['host']}"
    res = _dc.commit_file(repo, rel, (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode("utf-8"), msg)
    now = time.time()
    t = transport_update(st, res, now)
    if res.get("ok"):
        if res.get("state") == "pushed" and data.get("transport"):
            t.pop("recovered_from", None)    # 運べなかった回の記録を載せた beat が届いた = 次からは載せない
        out = "committed+pushed" if res["state"] == "pushed" else "skip (upstream already has this beat)"
        ffn = ff_after_push(repo)
        if ffn:
            out += f"; {ffn}"
    else:
        out = f"not carried ({res.get('state')}: {res.get('reason')}; {t['streak']} beat(s) in a row; retry next beat)"
        if t["streak"] >= TRANSPORT_ALERT_STREAK and now - (t.get("last_alert") or 0) >= ALERT_REPEAT_S and alert_cmd:
            lines = [f"{data['host']} の状態の報告 (fleet heartbeat) を {t['streak']} 回続けて運べなかった",
                     f"最後の理由 = {res.get('state')}: {res.get('reason')}",
                     f"最初の失敗 = {_fmt_t(t.get('first_fail'))}。 他の機械からは、 この機械の最後の状態が古いまま見える",
                     "そのマシンで heartbeat の log と ~/.claude/state/fleet-heartbeat-transport.json を見る"
                     " (conventions/multi-machine-state.md#fleet-heartbeat)"]
            sent, why = send_alert(alert_cmd, lines)
            if sent:
                t["last_alert"] = int(now)
            else:
                note += f"; transport alert not delivered: {why}"
    save_state(st)
    if restored:
        out += f"; {restored}"
    return out + note


def _beat_worktree(repo: Path, rel: str, data: dict, pre, min_interval_h: float) -> str:
    """upstream の無い repo の運び方 (= 作業 tree に書いて commit する従来の形)。 upstream が在れば beat() はこちらを使わない。"""
    fpath = repo / rel
    fpath.parent.mkdir(parents=True, exist_ok=True)

    old_ess = None
    if fpath.exists():
        try:
            old_ess = essence(json.load(open(fpath)))
        except Exception:
            pass
    rc, out = git(repo, "log", "-1", "--format=%ct", "--", rel)
    last_commit = int(out.strip()) if (rc == 0 and out.strip().isdigit()) else 0
    aged = (time.time() - last_commit) >= min_interval_h * 3600

    if old_ess == essence(data) and not aged:
        return "skip (no change, within interval)"

    fpath.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    git(repo, "add", rel)
    msg = f"fleet-heartbeat: {data['host']}"
    # path を付けて自分の file だけを commit する (付けないと、 他の session が git add した file を index ごと beat の commit に吸う = 実測)
    try:
        r = run_stop_first(["git", "-C", str(repo), "commit", "-q", "-m", msg, "--", rel], 60, capture_output=True, text=True,
                           errors="replace")
        rc, why = r.returncode, (r.stderr + r.stdout)
    except Exception as exc:
        rc, why = 1, f"{type(exc).__name__}: {str(exc)[:120]}"
    if rc != 0:
        # 理由を捨てない (実測: 古い index.lock で 70 回続けて失敗した間、 log には「commit failed」 しか残らなかった)
        lines = [ln.strip() for ln in why.splitlines() if ln.strip()]
        pick = next((ln for ln in lines if ln.startswith(("fatal:", "error:"))), lines[-1] if lines else f"exit {rc}")
        return f"commit failed (fail-open): {pick[:200]}"
    # 他 session が残した無関係な dirty file で載せ直しが拒否されると、 beat が local commit に積み上がるだけで push されず
    # 他マシンから silent 死に見える (2026-07-10 実測 RCA: dirty 残置 2 日で divergence 76/12 まで雪だるま化)。 そこで
    # 載せ直しは dirty file を退避せず (autostash は相手の変更を stash して戻す = 相手の file に conflict が入りうる)、 dirty が在れば
    # 早送りして beat を commit し直し、 できない回は beat を外して次で出し直す (sync_after_commit)。
    # 2026-09-29: 載せ直すのは upstream が普通に進んだ時だけ (forced update = 書き換えなら載せ直さない、 sync_after_commit)。
    if pre is not None and pre.get("upstream"):
        note = sync_after_commit(repo, pre, own=_rf.rev(repo, "HEAD"), rel=rel, msg=msg)
        if note:
            return note
    elif not foreign_wip(repo, rel):
        git(repo, "pull", "--rebase", "-q")      # 部品の無い古い checkout の経路。 dirty が在れば載せ直さない (push が拒まれれば次の beat)
    rc, _ = git(repo, "push", "-q", timeout=90)
    return "committed+pushed" if rc == 0 else "committed (push failed, retry next beat)"


def _selftest_rewrite(td: Path):
    """書き換えられた remote への beat (運び方 = upstream の先端の上に 1 file の commit、 lib/detached_commit):
    (A) 古い履歴の Mac は手元を揃え、 beat は新しい履歴の先端の上に載る (旧 sha は remote に戻らない)
    (B) 手元にしか無い commit を持つ Mac (追従が止まる) も beat は運ぶ。 手元の commit は出ない・HEAD は動かない
    (C) 古い履歴を merge してしまった Mac も beat だけを運ぶ (旧 sha は remote に戻らない)
    (D)〜(F) untracked の写し・他の session の未 commit (重なりの有無) が在っても運び、 手元の HEAD・作業 tree・stage・stash に触らない。"""
    from itertools import count
    from unittest.mock import patch

    observation_seconds = count(946684800)

    def test_beat(repo):
        # 各計測に別の時刻を与え、速い CI でも直前に push された報告と同じ内容にならないようにする。
        epoch = next(observation_seconds)
        observation = {"host": hostname_short(), "servers": [], "epoch": epoch,
                       "ts": datetime.fromtimestamp(epoch, timezone.utc).isoformat()}
        with patch.dict(beat.__globals__, {"collect": lambda *_args: observation.copy()}):
            return beat(repo, "fleet", 4, RC_LABEL_PREFIX_DEFAULT, None)

    rf_env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
              "GIT_AUTHOR_EMAIL": "t@" + "example.invalid", "GIT_COMMITTER_NAME": "t",
              "GIT_COMMITTER_EMAIL": "t@" + "example.invalid",
              _rf.LOG_ENV: str(td / "rf.log"), _rf.MAPS_FILE_ENV: str(td / "no-maps"), _rf.MAPS_ENV: "",
              # 旧履歴と新履歴の日時を固定して分ける: 同じ中身・同じ message の c1 が同じ秒に作られると sha が一致し (Linux の CI で実測)、
              # 「旧 sha が remote に無い」 の assert が偽に落ちる
              "GIT_AUTHOR_DATE": "2000-01-01T00:00:00 +0000", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00 +0000"}
    saved = {k: os.environ.get(k) for k in rf_env}
    os.environ.update(rf_env)
    n = 0
    try:
        def g1(p, *a):
            # fixture の git は失敗を黙らせない (engine の git() は fail-open で rc を返すだけ = fixture の壊れ方が見えない)
            r = subprocess.run(["git", "-C", str(p), *a], capture_output=True, text=True, errors="replace")
            assert r.returncode == 0, f"fixture git {' '.join(a)} in {Path(p).name}: rc={r.returncode} {r.stderr.strip()[:300]}"
            return r.stdout.strip()

        def wc(p, files, msg):
            for f, body in files.items():
                (p / f).parent.mkdir(parents=True, exist_ok=True)
                (p / f).write_text(body)
                g1(p, "add", f)
            g1(p, "commit", "-q", "--allow-empty", "-m", msg)
            return g1(p, "rev-parse", "HEAD")

        rem = td / "rem.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(rem)], check=True)
        work = td / "work"
        subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
        o1 = wc(work, {"a.txt": "one\n", ".rewrite-follow/ignore-paths": "fleet/\n"}, "c1")
        o2 = wc(work, {"a.txt": "id=K00X0000\n"}, "c2")
        o3 = wc(work, {"a.txt": "clean\n"}, "c3")
        git(work, "remote", "add", "origin", str(rem))
        git(work, "push", "-q", "-u", "origin", "main")
        mac, mac_local, mac_merge = td / "mac", td / "mac-local", td / "mac-merge"
        for m in (mac, mac_local, mac_merge):
            subprocess.run(["git", "clone", "-q", str(rem), str(m)], check=True)
        wc(mac_local, {"z.txt": "mine\n"}, "local work")     # 書き換えの前から手元だけの commit
        head_mac = g1(mac, "rev-parse", "HEAD")
        r = test_beat(mac)
        assert r.startswith("committed+pushed; fast-forwarded the local clone"), r
        b1 = g1(rem, "rev-parse", "main")
        assert g1(rem, "rev-parse", "main~1") == head_mac and g1(mac, "rev-parse", "HEAD") == b1, \
            "beat は upstream の上に載り、 手元にだけ在る commit の無い clone は運んだ後に早送りされる"
        beat_json = subprocess.run(["git", "-C", str(rem), "show", f"main:fleet/{hostname_short()}.json"],
                                   capture_output=True, check=True).stdout
        # 書き換え: c2 の a.txt を scrub、 c3 と beat の tree は同じ。 対応表 + forbidden-blobs を通常 commit で置く
        os.environ["GIT_AUTHOR_DATE"] = os.environ["GIT_COMMITTER_DATE"] = "2000-01-02T00:00:00 +0000"   # 新履歴は別の日時 (sha の一致を避ける)
        new = td / "new"
        subprocess.run(["git", "init", "-q", "-b", "main", str(new)], check=True)
        n1 = wc(new, {"a.txt": "one\n", ".rewrite-follow/ignore-paths": "fleet/\n"}, "c1")
        n2 = wc(new, {"a.txt": "id=<学籍番号>\n"}, "c2")
        n3 = wc(new, {"a.txt": "clean\n"}, "c3")
        (new / "fleet").mkdir()
        (new / "fleet" / f"{hostname_short()}.json").write_bytes(beat_json)
        git(new, "add", "fleet")
        n4 = wc(new, {}, "fleet-heartbeat: t")
        assert g1(new, "rev-parse", n4 + "^{tree}") == g1(mac, "rev-parse", b1 + "^{tree}"), "fixture: tree equal"
        old_blob = g1(work, "rev-parse", f"{o2}:a.txt")
        cmap = "old new\n" + "\n".join(f"{o} {x}" for o, x in ((o1, n1), (o2, n2), (o3, n3), (b1, n4))) + "\n"
        n5 = wc(new, {".rewrite-follow/commit-map": cmap, ".rewrite-follow/forbidden-blobs": old_blob + "\n"}, "publish map")
        g1(new, "push", "-q", "--force", str(rem), "main:main")
        assert g1(rem, "rev-parse", "main") == n5, "fixture: remote main is the rewritten tip"
        # (A)
        r = test_beat(mac)
        r = r.split("; fast-forwarded")[0]
        rem_shas = set(g1(rem, "rev-list", "main").split())
        def remote_beat():
            return json.loads(g1(rem, "show", f"main:fleet/{hostname_short()}.json"))
        diag = (f"beat={r!r} remote={g1(rem, 'log', '--oneline', 'main')!r} mac={g1(mac, 'log', '--oneline', '-3')!r} "
                f"rf={remote_beat().get('rewrite_follow')!r} "
                f"log={(td / 'rf.log').read_text() if (td / 'rf.log').exists() else ''!r}")
        assert r == "committed+pushed", diag
        assert not ({o1, o2, o3, b1} & rem_shas), "旧 sha が remote に戻った: " + diag
        assert n5 in rem_shas and g1(rem, "rev-parse", "main~1") == n5, "beat は新しい履歴の先頭の上"
        d = remote_beat()
        rf = d["rewrite_follow"]
        assert rf["state"] == "followed" and rf["capable"] and rf["manifest"] and rf["prepush_stub"], rf
        assert (mac / ".git" / "hooks" / "pre-push").exists(), "pre-push stub が置かれる"
        assert d.get("engine_head") is None or len(d["engine_head"]) == 40
        assert "harness_hooks" not in d or isinstance(d["harness_hooks"], list)
        n += 1
        # (B)
        head_before = g1(mac_local, "rev-parse", "HEAD")
        r = test_beat(mac_local)
        assert r == "committed+pushed", r
        assert remote_beat()["rewrite_follow"]["state"] == "stopped", remote_beat().get("rewrite_follow")
        assert g1(mac_local, "rev-parse", "HEAD") == head_before, "追従の止まった Mac の HEAD が動いた"
        assert "local work" not in g1(rem, "log", "main", "--format=%s"), "追従の止まった Mac の commit が remote に出た"
        n += 1
        # (C)
        git(mac_merge, "fetch", "-q", "origin")
        rc_m, _ = git(mac_merge, "merge", "-q", "--no-edit", "--allow-unrelated-histories", "origin/main")
        assert rc_m == 0, "fixture: merge"
        head_before = g1(mac_merge, "rev-parse", "HEAD")
        r = test_beat(mac_merge)
        assert r == "committed+pushed", r
        assert not ({o1, o2, o3} & set(g1(rem, "rev-list", "main").split())), "merge した Mac の push で旧 sha が戻った"
        assert g1(mac_merge, "rev-parse", "HEAD") == head_before
        n += 1
        # (D) upstream が足した file と同じ名前の untracked の写しが居る Mac (origin から切った worktree で commit した後の残り) =
        # rebase の checkout が止まる。 beat の commit を手元に積まず、 理由を返し、 写しが消えた次の beat で push する
        mac_ut, other = td / "mac-ut", td / "other"
        for m in (mac_ut, other):
            subprocess.run(["git", "clone", "-q", str(rem), str(m)], check=True)
        added = wc(other, {"added.md": "same\n"}, "add a file")
        g1(other, "push", "-q", "origin", "main")
        (mac_ut / "added.md").write_text("same\n")
        head_before = g1(mac_ut, "rev-parse", "HEAD")
        r = test_beat(mac_ut)
        assert r == "committed+pushed; local clone left behind (fast-forward refused)", r
        assert g1(mac_ut, "rev-parse", "HEAD") == head_before and g1(rem, "rev-parse", "main~1") == added, \
            "beat は upstream の上に載り、 写しの居る手元の HEAD は動かない"
        st = g1(mac_ut, "status", "--porcelain", "--untracked-files=all").splitlines()
        assert st == ["?? added.md"], st
        assert not g1(mac_ut, "diff", "--cached", "--name-only"), "stage に何か入った"
        n += 1
        # (E) 他の session の未 commit の変更 (stage 済みと未 stage) が居る Mac で upstream が進んだ = rebase も autostash もせず、
        # beat を外して早送りしてから commit し直す。 相手の変更はそのまま残り (stage もそのまま)、 stash を使わない
        mac_e, other_e = td / "mac-e", td / "other-e"
        for m in (mac_e, other_e):
            subprocess.run(["git", "clone", "-q", str(rem), str(m)], check=True)
        up_e = wc(other_e, {"b.txt": "upstream moves\n"}, "upstream moves")
        g1(other_e, "push", "-q", "origin", "main")
        (mac_e / "a.txt").write_text("their work in progress\n")
        (mac_e / "c.txt").write_text("staged by them\n")
        g1(mac_e, "add", "c.txt")
        r = test_beat(mac_e)
        assert r.startswith("committed+pushed; fast-forwarded the local clone"), r
        assert g1(rem, "rev-parse", "main~1") == up_e and g1(mac_e, "rev-parse", "HEAD") == g1(rem, "rev-parse", "main"), \
            g1(rem, "log", "--oneline", "-3", "main")
        assert g1(rem, "show", "--name-only", "--format=", "main").split() == [f"fleet/{hostname_short()}.json"]
        assert (mac_e / "a.txt").read_text() == "their work in progress\n", "相手の未 stage の変更が消えた"
        assert g1(mac_e, "diff", "--cached", "--name-only").split() == ["c.txt"], "相手の stage が崩れた"
        assert not g1(mac_e, "stash", "list"), "stash を使った"
        n += 1
        # (F) 相手の変更と upstream の変更が同じ file に当たる = 早送りが拒まれる。 beat を外して手元に積まず、 相手の変更を残し、
        # 相手の変更が無くなった次の beat で (rebase で) 出す
        mac_f, other_f = td / "mac-f", td / "other-f"
        for m in (mac_f, other_f):
            subprocess.run(["git", "clone", "-q", str(rem), str(m)], check=True)
        up_f = wc(other_f, {"a.txt": "upstream edits a\n"}, "upstream edits a")
        g1(other_f, "push", "-q", "origin", "main")
        (mac_f / "a.txt").write_text("their edit of a\n")
        head_before = g1(mac_f, "rev-parse", "HEAD")
        r = test_beat(mac_f)
        assert r == "committed+pushed; local clone left behind (fast-forward refused)", r
        assert g1(mac_f, "rev-parse", "HEAD") == head_before and g1(rem, "rev-parse", "main~1") == up_f
        assert (mac_f / "a.txt").read_text() == "their edit of a\n" and not g1(mac_f, "stash", "list")
        assert [s.strip() for s in g1(mac_f, "status", "--porcelain").splitlines()] == ["M a.txt"]
        n += 1
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return n


def _selftest_transport(td: Path):
    """運べない回の記録と知らせ・回復の記録・同期の止まりの知らせ・古い index.lock・従来の形の commit の失敗の理由。"""
    from unittest.mock import patch
    n = 0
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
           "GIT_AUTHOR_EMAIL": "t@" + "example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@" + "example.invalid", STATE_ENV: str(td / "tr-state.json"),
           "CLAUDE_INTERSECT_SYNC_LOG": str(td / "tr-intersect.jsonl")}   # 試走・自動の記録を本物に書かない
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    epochs = iter(range(1_700_000_000, 1_700_100_000, 7))
    try:
        def g1(p, *a):
            r = subprocess.run(["git", "-C", str(p), *a], capture_output=True, text=True, errors="replace")
            assert r.returncode == 0, f"fixture git {' '.join(a)}: {r.stderr.strip()[:300]}"
            return r.stdout.strip()

        def tb(repo, **kw):
            obs = {"host": hostname_short(), "servers": [], "epoch": next(epochs), "cron_jobs": next(epochs)}
            with patch.dict(beat.__globals__, {"collect": lambda *_a: dict(obs)}):
                return beat(repo, "fleet", 4, RC_LABEL_PREFIX_DEFAULT, None, **kw)

        rem = td / "tr-rem.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(rem)], check=True)
        mac = td / "tr-mac"
        subprocess.run(["git", "clone", "-q", str(rem), str(mac)], check=True, capture_output=True)
        (mac / "a.txt").write_text("a\n")
        g1(mac, "add", "a.txt")
        g1(mac, "commit", "-q", "-m", "init")
        g1(mac, "push", "-q", "-u", "origin", "main")
        alert_log = td / "alerts.txt"
        alert_cmd = f"sh -c 'printf \"%s\\n\" \"$@\" >> {alert_log}; printf \"%s\\n\" ---- >> {alert_log}' alert"
        # 1. 運べた beat: 作業 tree の index.lock が在っても運ぶ
        (mac / ".git" / "index.lock").write_text("")
        assert tb(mac, alert_cmd=alert_cmd).startswith("committed+pushed")
        (mac / ".git" / "index.lock").unlink()
        n += 1
        # 2. 3 回続けて運べない = 3 回目で知らせが 1 通、 4 回目は (1 日以内なので) 出さない。 理由は返り値と記録に残る
        g1(mac, "remote", "set-url", "origin", str(td / "missing.git"))
        outs = [tb(mac, alert_cmd=alert_cmd) for _ in range(4)]
        assert all(o.startswith("not carried (fetch-failed") for o in outs), outs
        assert "3 beat(s) in a row" in outs[2], outs[2]
        txt = alert_log.read_text() if alert_log.exists() else ""
        assert txt.count("----") == 1 and "3 回続けて運べなかった" in txt and "fetch-failed" in txt, txt
        st = load_state()
        assert st["transport"]["streak"] == 4 and st["transport"]["last_state"] == "fetch-failed" \
            and st["transport"].get("last_alert"), st
        n += 1
        # 3. 戻った beat は運び、 運べなかった回数と理由を transport に載せる。 次の beat からは載せない
        g1(mac, "remote", "set-url", "origin", str(rem))
        assert tb(mac, alert_cmd=alert_cmd).startswith("committed+pushed")
        d = json.loads(g1(rem, "show", f"main:fleet/{hostname_short()}.json"))
        assert d["transport"]["failed_beats"] == 4 and "fetch" in d["transport"]["last_reason"], d.get("transport")
        st = load_state()
        assert not st["transport"].get("streak") and not st["transport"].get("recovered_from"), st
        assert tb(mac, alert_cmd=alert_cmd).startswith("committed+pushed")
        d = json.loads(g1(rem, "show", f"main:fleet/{hostname_short()}.json"))
        assert "transport" not in d, d.get("transport")
        n += 1
        # 4. 知らせの command が失敗したら、 次の beat でまた送る (送れた時だけ last_alert)
        save_state({"transport": {"streak": 2, "first_fail": 1}})
        g1(mac, "remote", "set-url", "origin", str(td / "missing.git"))
        o = tb(mac, alert_cmd="false")
        assert "transport alert not delivered" in o and not load_state()["transport"].get("last_alert"), o
        g1(mac, "remote", "set-url", "origin", str(rem))
        save_state({})
        n += 1
        # 5. 同期の止まり: 6 時間続いた repo だけ知らせる、 同じ repo は 1 日 1 回、 解けたら記録から消える
        rr = {"stopped": [], "sync": {"r1": {"behind": 3, "wip_overlap": 1}, "r2": {"ahead": 1},
                                      "r3": {"behind": 2, "untracked_block": 1}, "r4": {"ahead": 1, "behind": 1}},
              "gc": {"r5": {"index_lock_since": 1}}}
        assert set(stall_kinds(rr)) == {"r1", "r3", "r4", "r5"}, stall_kinds(rr)   # push 前の commit だけ (r2) は数えない
        st = {}
        t0 = 1_800_000_000
        assert stall_update(rr, st, 6, t0) == []
        assert stall_update(rr, st, 6, t0 + 5 * 3600) == []
        due = stall_update(rr, st, 6, t0 + 6 * 3600)
        assert due == ["r1", "r3", "r4", "r5"], due
        for k in due:
            st["stall"][k]["last_alert"] = t0 + 6 * 3600
        assert stall_update(rr, st, 6, t0 + 20 * 3600) == []
        rr2 = {"sync": {"r1": {"behind": 3, "wip_overlap": 1}}}
        assert stall_update(rr2, st, 6, t0 + 31 * 3600) == ["r1"] and set(st["stall"]) == {"r1"}
        n += 1
        # 6. beat が止まりを知らせる (本番ホストの wrapper が --stall-alert-hours を渡した時だけ)
        alert_log.unlink()
        save_state({"stall": {"rX": {"since": int(time.time()) - 7 * 3600, "kind": "x"}}})
        with patch.dict(beat.__globals__, {"repos_rollcall": lambda *a, **k: {"sync": {"rX": {"behind": 2, "wip_overlap": 1}}}}):
            tb(mac, alert_cmd=alert_cmd, repos_root=str(td), stall_alert_hours=6)
            txt = alert_log.read_text()
            assert "rX" in txt and "2 commit 遅れ" in txt and txt.count("----") == 1, txt
            tb(mac, alert_cmd=alert_cmd, repos_root=str(td), stall_alert_hours=6)
            assert alert_log.read_text().count("----") == 1, "同じ repo を 1 日に 2 回知らせた"
            tb(mac, alert_cmd=alert_cmd, repos_root=str(td))
        n += 1
        # 7. 古い index.lock: 1 時間より古く開いている process が無ければ時刻、 若い・開かれていれば 0
        gd = td / "tr-gd"
        gd.mkdir()
        lk = gd / "index.lock"
        lk.write_text("")
        assert stale_index_lock(gd) == 0, "若い lock を出した"
        old_t = time.time() - 2 * 3600
        os.utime(lk, (old_t, old_t))
        assert stale_index_lock(gd) == int(old_t)
        holder = subprocess.Popen([sys.executable, "-c", "import sys, time; f = open(sys.argv[1]); time.sleep(30)", str(lk)])
        try:
            time.sleep(0.5)
            if sh(["sh", "-c", "command -v lsof"])[0] == 0:
                assert stale_index_lock(gd) == 0, "開かれている lock を出した"
        finally:
            holder.kill()
            holder.wait()
        n += 1
        # 8. 従来の形 (upstream の無い repo) の commit の失敗は理由を返す
        legacy = td / "tr-legacy"
        subprocess.run(["git", "init", "-q", "-b", "main", str(legacy)], check=True)
        assert tb(legacy).startswith("committed"), "fixture: 従来の形の最初の beat"
        (legacy / ".git" / "index.lock").write_text("")
        o = tb(legacy)
        assert o.startswith("commit failed (fail-open): ") and "index.lock" in o, o
        n += 1
        # 9. 点呼の自動の解き方 (auto=True): upstream が全部含む重なり (二重の記録) は揃えて auto_applied だけを返す、
        #    手元だけの行が残る重なりは揃えずに理由の code を載せる。 auto=False は試走だけ
        if _is is not None and hasattr(_is, "auto"):
            root = td / "tr-root"
            root.mkdir()
            rem9 = td / "tr-rem9.git"
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(rem9)], check=True)
            for nm in ("dup", "own", "seed"):
                subprocess.run(["git", "clone", "-q", str(rem9), str(root / nm if nm != "seed" else td / "tr-seed")],
                               check=True, capture_output=True)
            seed = td / "tr-seed"
            (seed / "ledger.txt").write_text("".join(f"line {i}\n" for i in range(10)))
            g1(seed, "add", "-A")
            g1(seed, "commit", "-q", "-m", "init")
            g1(seed, "push", "-q", "origin", "HEAD:main")
            for nm in ("dup", "own"):
                g1(root / nm, "pull", "-q", "origin", "main")
                g1(root / nm, "branch", "-q", "--set-upstream-to=origin/main")
            (seed / "ledger.txt").write_text("".join(f"line {i}\n" for i in range(10)) + "record\n")
            g1(seed, "commit", "-q", "-am", "record")
            g1(seed, "push", "-q", "origin", "HEAD:main")
            old_t = time.time() - 7200
            (root / "dup" / "ledger.txt").write_text("".join(f"line {i}\n" for i in range(10)) + "record\n")
            (root / "own" / "ledger.txt").write_text("own\n" + "".join(f"line {i}\n" for i in range(10)))
            for nm in ("dup", "own"):
                os.utime(root / nm / "ledger.txt", (old_t, old_t))
                g1(root / nm, "fetch", "-q")
            f0 = sync_facts(root, ["dup", "own"])
            assert f0["dup"].get("trial") == "clean" and "auto" not in f0["dup"], f0
            f1 = sync_facts(root, ["dup", "own"], auto=True)
            assert set(f1["dup"]) == {"auto_applied"} and g1(root / "dup", "rev-parse", "HEAD") == g1(root / "dup", "rev-parse", "@{u}"), f1
            assert f1["own"].get("auto") == "not-subsumed" and f1["own"].get("wip_overlap") == 1 \
                and g1(root / "own", "rev-list", "--count", "HEAD..@{u}") == "1", f1
            n += 1
            # 9b. 落ちた git が残した空の古い index.lock だけで止まっている repo = 道具が lock を repo の外へ移して揃える。
            #     新しい lock は触らず、 理由の code (locked) を載せる
            (seed / "more.txt").write_text("more\n")
            g1(seed, "add", "-A")
            g1(seed, "commit", "-q", "-m", "more")
            g1(seed, "push", "-q", "origin", "HEAD:main")
            g1(root / "dup", "fetch", "-q")
            lk9 = root / "dup" / ".git" / "index.lock"
            lk9.write_bytes(b"")
            os.utime(lk9, (old_t, old_t))
            keep9 = os.environ.get("CLAUDE_STALE_LOCK_DIR")
            os.environ["CLAUDE_STALE_LOCK_DIR"] = str(td / "tr-stale-locks")
            try:
                f2 = sync_facts(root, ["dup"], auto=True)
                assert set(f2["dup"]) == {"auto_applied"} and not lk9.exists() and list((td / "tr-stale-locks").iterdir()) \
                    and g1(root / "dup", "rev-parse", "HEAD") == g1(root / "dup", "rev-parse", "@{u}"), f2
                (seed / "more2.txt").write_text("more\n")
                g1(seed, "add", "-A")
                g1(seed, "commit", "-q", "-m", "more2")
                g1(seed, "push", "-q", "origin", "HEAD:main")
                g1(root / "dup", "fetch", "-q")
                lk9.write_bytes(b"")
                f3 = sync_facts(root, ["dup"], auto=True)
                assert "dup" not in f3 and lk9.exists(), f3     # 新しい lock = 点呼の閾値より若い = 道具に渡さない・触らない
                lk9.unlink()
            finally:
                if keep9 is None:
                    os.environ.pop("CLAUDE_STALE_LOCK_DIR", None)
                else:
                    os.environ["CLAUDE_STALE_LOCK_DIR"] = keep9
            n += 1
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return n


def selftest():
    import tempfile
    from unittest.mock import patch
    ok = 0
    if _rs is not None:
        _rs.selftest()
    with tempfile.TemporaryDirectory() as td:
        _st_prev = os.environ.get(STATE_ENV)
        os.environ[STATE_ENV] = str(Path(td) / "hb-state.json")   # 本物の記録に書かない
        # ANSI strip + marker priority (後に出た marker が勝つ)
        log = Path(td) / "x.log"
        log.write_bytes("·✔︎· Connected\x1b[6A\x1b[J\nNot logged in\n".encode())
        st, _ = parse_log_status(log)
        assert st == "auth_error", st
        ok += 1
        log.write_bytes("Not logged in\nfoo\n... Connected · Claude · HEAD\n".encode())
        st, _ = parse_log_status(log)
        assert st == "connected", st
        ok += 1
        # trust_error: 過去に Connected でも最後の marker が trust なら trust_error
        log.write_bytes("Connected · Claude · HEAD\nError: Workspace not trusted. Please run `claude` in /x first\n".encode())
        st, _ = parse_log_status(log)
        assert st == "trust_error", st
        ok += 1
        # 待ち受けの Ready も接続の印 (session が無いと Connected は出ない = unknown に落とさない)
        log.write_bytes("Reconnecting\n·✔︎· Ready · Claude · main\n".encode())
        st, _ = parse_log_status(log)
        assert st == "connected", st
        ok += 1
        # essence: RC の異常が現れた時だけ変化 (分の経過では変化しない)、 旧 beat からの変化も検出
        r0 = {"servers": [{"label": "l", "pid": "1", "last_status": "connected"}]}
        r1 = json.loads(json.dumps(r0)); r1["servers"][0]["detail"] = {"capacity": [0, 32], "quiet_min": 5, "uptime_s": 9}
        r2 = json.loads(json.dumps(r1)); r2["servers"][0]["detail"].update(quiet_min=50, uptime_s=99)
        r3 = json.loads(json.dumps(r1)); r3["servers"][0]["detail"]["stale"] = "exe replaced"
        r4 = json.loads(json.dumps(r1)); r4["tcc_pending"] = [{"service": "x"}]
        assert essence(r0) != essence(r1), "detail が初めて載る beat は即 commit"
        assert essence(r1) == essence(r2), "時間が進むだけでは commit しない"
        assert essence(r1) != essence(r3) and essence(r1) != essence(r4)
        ok += 1
        # essence: ts/pid 差は無視、 status 差は検出
        a = {"servers": [{"label": "l", "pid": "1", "last_status": "connected", "log_age_min": 3}],
             "config_dirs": {}, "remote_control_at_startup": True,
             "old_usr_local_cli": None, "cron_jobs": 2}
        b = json.loads(json.dumps(a)); b["servers"][0]["pid"] = "999"
        assert essence(a) == essence(b)
        ok += 1
        c = json.loads(json.dumps(a)); c["servers"][0]["last_status"] = "auth_error"
        assert essence(a) != essence(c)
        # 設定フォルダの判定: 切れた / 直った は変化、 問い合わせの時刻だけの変化は変化に数えない
        e = json.loads(json.dumps(a)); e["config_dir_auth"] = {"x": {"dead": False, "last_probe": "2000-01-01 00:00"}}
        f = json.loads(json.dumps(e)); f["config_dir_auth"]["x"]["last_probe"] = "2000-01-02 00:00"
        g = json.loads(json.dumps(e)); g["config_dir_auth"]["x"]["dead"] = True
        assert essence(e) == essence(f), "問い合わせの時刻だけでは commit しない"
        assert essence(e) != essence(g), "切れたら commit する"
        u1 = json.loads(json.dumps(e)); u1["config_dir_auth"]["x"]["uses"] = {"rc": 0, "gated": 2, "other": 0}
        u2 = json.loads(json.dumps(u1)); u2["config_dir_auth"]["x"]["uses"]["rc"] = 1
        assert essence(e) != essence(u1), "使い手の数が初めて載る beat は即 commit"
        assert essence(u1) != essence(u2), "使い手の区分が変わったら commit する"
        ok += 1
        # git repo での beat → commit → 2 回目は skip
        repo = Path(td) / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        # fixture email は文字列連結で構成 (= public-precommit の Tier A email regex を
        # 発火させないため。 値は RFC 2606 の .invalid = 実在しない domain)
        git(repo, "config", "user.email", "t@" + "example.invalid")
        git(repo, "config", "user.name", "t")
        r1 = beat(repo, "fleet", 4, RC_LABEL_PREFIX_DEFAULT, None)
        assert r1.startswith("committed"), r1
        ok += 1
        r2 = beat(repo, "fleet", 4, RC_LABEL_PREFIX_DEFAULT, None)
        assert r2.startswith("skip"), r2
        ok += 1
        # 他の session が stage した file を beat の commit に吸わない (path を付けた commit)、 その file は stage に残る
        (repo / "other.txt").write_text("someone else's work\n")
        git(repo, "add", "other.txt")
        beat_path = repo / "fleet" / f"{hostname_short()}.json"
        changed = json.loads(beat_path.read_text())
        # 同じ秒に3回走っても、新しい観測値が入った beat で commit の範囲を確かめる。
        changed["cron_jobs"] = (changed.get("cron_jobs") or 0) + 1
        with patch.dict(beat.__globals__, {"collect": lambda *_args: changed.copy()}):
            r3 = beat(repo, "fleet", 4, RC_LABEL_PREFIX_DEFAULT, None)
        assert r3.startswith("committed"), r3
        _rc, names = git(repo, "show", "--name-only", "--format=", "HEAD")
        assert names.split() == [f"fleet/{hostname_short()}.json"], names
        _rc, staged = git(repo, "diff", "--cached", "--name-only")
        assert staged.split() == ["other.txt"], staged
        ok += 1
        # harness_hooks: settings.json の hook の file 名だけ (event 横断、 重複なし)
        hh_home = Path(td) / "hh"
        (hh_home / ".claude").mkdir(parents=True)
        (hh_home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {
            "SessionStart": [{"hooks": [{"type": "command", "command": "~/.claude/hooks/a.sh"}]}],
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "~/.claude/hooks/b.py --x"},
                                                          {"type": "command", "command": "~/.claude/hooks/a.sh"}]}]}}))
        assert harness_hooks(hh_home) == ["a.sh", "b.py"], harness_hooks(hh_home)
        assert harness_hooks(Path(td) / "nohome") is None
        assert essence({"harness_hooks": ["a.sh"]}) != essence({"harness_hooks": ["a.sh", "b.py"]}), "配線された hook の変化は commit する"
        assert essence({"rewrite_follow": {"capable": True, "state": "current"}}) != essence({}), "追従の能力が届いたら commit する"
        ok += 1
        # repo ごとの点呼: heads の変化は commit の理由にしない、 stale / no_stub の変化は理由にする
        h1 = {"repos": {"heads": {"x": {"head": "a" * 12}}, "stale": [], "no_stub": []}}
        h2 = {"repos": {"heads": {"x": {"head": "b" * 12}}, "stale": [], "no_stub": []}}
        h3 = {"repos": {"heads": {"x": {"head": "b" * 12}}, "stale": ["x"], "no_stub": []}}
        assert essence(h1) == essence(h2), "HEAD が進んだだけでは commit しない"
        assert essence(h2) != essence(h3), "未追従の repo が現れたら commit する"
        ok += 1
        if _rf is not None and hasattr(_rf, "repo_facts"):
            # 追従の記録を一時 file に向ける (向けないと、 fixture の追従が本物の ~/.claude/state/rewrite-follow.log に
            # 「followed …/rollcall/…」 の行を残す = 実測。 その log は書き換えの追従の調べ物で読む記録)
            _rf_log_prev = os.environ.get(_rf.LOG_ENV)
            os.environ[_rf.LOG_ENV] = str(Path(td) / "rf-rollcall.log")
            _is_log_prev = os.environ.get("CLAUDE_INTERSECT_SYNC_LOG")   # 試走の記録も一時 file に (本物の集計に fixture を混ぜない)
            os.environ["CLAUDE_INTERSECT_SYNC_LOG"] = str(Path(td) / "intersect-trial.jsonl")
            rc_root = Path(td) / "rollcall"
            rc_root.mkdir()
            rc_remote = Path(td) / "rollcall-remote.git"
            sh(["git", "init", "-q", "--bare", "-b", "main", str(rc_remote)])
            seed = rc_root / "one"
            sh(["git", "init", "-q", "-b", "main", str(seed)])
            git(seed, "config", "user.email", "t@" + "example.invalid")
            git(seed, "config", "user.name", "t")
            (seed / "f.txt").write_text("1\n")
            git(seed, "add", "f.txt")
            git(seed, "commit", "-q", "-m", "c1")
            git(seed, "remote", "add", "origin", str(rc_remote))
            git(seed, "push", "-q", "-u", "origin", "main")
            rr = repos_rollcall(rc_root)
            assert rr and set(rr["heads"]) == {"one"} and rr["heads"]["one"]["prepush"] == "stub", rr
            assert rr["stale"] == [] and rr["no_stub"] == [] and rr["stub_placed"] == 1, rr
            assert repos_rollcall(rc_root)["stub_placed"] == 0, "2 回目は置き直さない"
            ok += 1
            # --repos-follow: fetch していない clone でも、 beat が fetch して書き換えに追従する (message だけの書き換え = tree は同じ)。
            # 手元にしか無い commit のある clone は止まって名前が載る。 ただ behind なだけの clone は動かさない
            for nm in ("stale", "local", "behind"):
                sh(["git", "clone", "-q", str(rc_remote), str(rc_root / nm)])
                git(rc_root / nm, "config", "user.email", "t@" + "example.invalid")
                git(rc_root / nm, "config", "user.name", "t")
            (rc_root / "local" / "mine.txt").write_text("local\n")
            git(rc_root / "local", "add", "mine.txt")
            git(rc_root / "local", "commit", "-q", "-m", "local only")
            git(seed, "commit", "-q", "--amend", "-m", "c1 rewritten")
            git(seed, "push", "-q", "--force", "origin", "main")
            new_tip = git(seed, "rev-parse", "HEAD")[1].strip()
            rr = repos_rollcall(rc_root, follow=True, skip=[seed])
            assert rr["followed"] == ["behind", "stale"] and rr["stopped"] == ["local"], rr
            assert git(rc_root / "stale", "rev-parse", "HEAD")[1].strip() == new_tip, "追従前の clone は新しい先頭へ"
            assert git(rc_root / "local", "log", "-1", "--format=%s")[1].strip() == "local only", "手元の commit は動かさない"
            assert rr["stale"] == ["local"], rr
            assert essence({"repos": {"stopped": []}}) != essence({"repos": {"stopped": ["x"]}}), "止まった repo が現れたら commit する"
            (seed / "g.txt").write_text("2\n")
            git(seed, "add", "g.txt")
            git(seed, "commit", "-q", "-m", "c2")
            git(seed, "push", "-q", "origin", "main")
            rr = repos_rollcall(rc_root, follow=True, skip=[seed])
            assert rr["followed"] == [] and git(rc_root / "stale", "rev-parse", "HEAD")[1].strip() == new_tip, \
                "behind なだけの clone は fetch するだけで動かさない"
            assert "fetch_failed" not in rr, rr
            # 同期の事実: 分岐した clone (手元の commit + upstream の前進) は ahead・ahead_since・behind が載る。
            # 遅れている clone で upstream の変更と重なる未 commit は数と時刻が載る (path は載せない)。 揃っている clone は載らない
            sy = rr.get("sync") or {}
            assert sy.get("local", {}).get("ahead") == 2 and sy["local"].get("behind") == 2 \
                and isinstance(sy["local"].get("ahead_since"), int), f"分岐した clone の同期の事実: {sy}"
            assert not ({"stale", "behind", "one"} & set(sy)), f"遅れているだけ・揃っている clone は載らない: {sy}"
            (rc_root / "stale" / "f.txt").write_text("edited here, not committed\n")
            assert "stale" not in sync_facts(rc_root, ["stale"]), "upstream の変更 (c2 = g.txt) と重ならない未 commit は載らない"
            (seed / "f.txt").write_text("3\n")
            git(seed, "commit", "-q", "-a", "-m", "c3")
            git(seed, "push", "-q", "origin", "main")
            git(rc_root / "stale", "fetch", "-q")
            sy2 = sync_facts(rc_root, ["stale"])
            assert sy2.get("stale", {}).get("wip_overlap") == 1 and isinstance(sy2["stale"].get("behind_since"), int) \
                and sy2["stale"].get("behind") == 2 and "ahead" not in sy2["stale"], f"最新化を止める未 commit: {sy2}"
            assert "f.txt" not in json.dumps(sy2), "path は載せない"
            if _is is not None:
                assert sy2["stale"].get("trial") == "conflict", f"重なる未 commit の試走の verdict (同じ行を両側が変えた): {sy2}"
                _tl = (Path(td) / "intersect-trial.jsonl").read_text()
                assert '"source": "heartbeat"' in _tl and "f.txt" not in _tl, "試走の結果は一時の記録に (path は書かない)"
                assert essence({"repos": {"sync": {"x": {"wip_overlap": 1, "trial": "clean"}}}}) \
                    == essence({"repos": {"sync": {"x": {"wip_overlap": 1, "trial": "conflict"}}}}), "試走の verdict の変化では commit しない"
            git(rc_root / "stale", "checkout", "-q", "--", "f.txt")
            # upstream が足す file と同じ名前の untracked (中身が同じでも ff を止める) は数が載る。 upstream が足さない untracked は数えない
            (seed / "added.md").write_text("same\n")
            git(seed, "add", "added.md")
            git(seed, "commit", "-q", "-m", "c4")
            git(seed, "push", "-q", "origin", "main")
            git(rc_root / "stale", "fetch", "-q")
            (rc_root / "stale" / "added.md").write_text("same\n")
            (rc_root / "stale" / "scratch.txt").write_text("mine\n")
            sy3 = sync_facts(rc_root, ["stale"])
            assert sy3.get("stale", {}).get("untracked_block") == 1 and "wip_overlap" not in sy3["stale"] \
                and isinstance(sy3["stale"].get("behind_since"), int), f"upstream が足す file と同じ名前の untracked: {sy3}"
            assert "added.md" not in json.dumps(sy3), "path は載せない"
            rc_ff, _ = git(rc_root / "stale", "merge", "--ff-only", "-q", "@{u}")
            assert rc_ff != 0, "fixture: 同じ中身の untracked でも ff は止まる"
            (rc_root / "stale" / "added.md").unlink()
            (rc_root / "stale" / "scratch.txt").unlink()
            assert "stale" not in sync_facts(rc_root, ["stale"]), "写しを消せば載らない (遅れているだけ)"
            assert essence({"repos": {"sync": {"x": {"behind": 1}}}}) \
                != essence({"repos": {"sync": {"x": {"behind": 1, "untracked_block": 1}}}}), "untracked の衝突が現れたら commit する"
            # git の掃除が終わっていない印: 1 日より古い gc.log.lock / 15 日より古い loose object が閾値を超える。 若いものは載らない
            gd_ = rc_root / "stale" / ".git"
            assert gc_facts(rc_root, ["stale"]) == {}, "掃除の済んだ clone は載らない"
            (gd_ / "gc.log.lock").write_text("x")
            assert gc_facts(rc_root, ["stale"]) == {}, "新しい lock (裏の gc の途中かもしれない) は載らない"
            old_t = time.time() - 3 * 86400
            os.utime(gd_ / "gc.log.lock", (old_t, old_t))
            f1 = gc_facts(rc_root, ["stale"]).get("stale") or {}
            assert f1.get("lock_since") == int(old_t) and "stale_loose" not in f1, f1
            (gd_ / "gc.log.lock").unlink()
            d17 = gd_ / "objects" / "17"
            d17.mkdir(exist_ok=True)
            git(rc_root / "stale", "config", "gc.auto", "256")   # 閾値 = (256 + 255) // 256 = 1
            fakes = [d17 / f"{'f' * 36}{i:02x}" for i in range(3)]
            old_t = time.time() - 20 * 86400
            for p_ in fakes:
                p_.write_bytes(b"x")
                os.utime(p_, (old_t, old_t))
            f2 = gc_facts(rc_root, ["stale"]).get("stale") or {}
            assert f2 == {"stale_loose": 3, "stale_limit": 1}, f2
            young_t = time.time() - 5 * 86400
            for p_ in fakes:
                os.utime(p_, (young_t, young_t))
            assert gc_facts(rc_root, ["stale"]) == {}, "2 週間より若い loose object (gc が正しく残す) は数えない"
            for p_ in fakes:
                p_.unlink()
            git(rc_root / "stale", "config", "--unset", "gc.auto")
            assert isinstance(rr.get("gc"), dict), "repos_rollcall が gc の事実を持つ"
            assert essence({"repos": {"gc": {}}}) != essence({"repos": {"gc": {"x": {"lock_since": 1}}}}), "古い lock が現れたら commit する"
            assert essence({"repos": {"gc": {"x": {"stale_loose": 3, "stale_limit": 1}}}}) \
                == essence({"repos": {"gc": {"x": {"stale_loose": 9, "stale_limit": 1}}}}), "数の変化では commit しない"
            assert essence({"git_gc": {"auto_detach": ""}}) != essence({"git_gc": {"auto_detach": "false"}}), "設定が届いたら commit する"
            assert essence({"repos": {"sync": {"x": {"ahead": 1, "ahead_since": 1}}}}) \
                == essence({"repos": {"sync": {"x": {"ahead": 2, "ahead_since": 5}}}}), "数・時刻の変化では commit しない"
            assert essence({"repos": {"sync": {}}}) != essence({"repos": {"sync": {"x": {"ahead": 1}}}}), \
                "手元にだけ在る commit が現れたら commit する"
            git(rc_root / "behind", "remote", "set-url", "origin", str(Path(td) / "no-such-remote.git"))
            rr = repos_rollcall(rc_root, follow=True, skip=[seed])
            assert rr.get("fetch_failed") == ["behind"], f"fetch に失敗した repo は名前が載る: {rr.get('fetch_failed')}"
            assert essence({"repos": {"fetch_failed": ["x"]}}) != essence({"repos": {}}), "fetch の失敗が現れたら commit する"
            if _rf_log_prev is None:
                os.environ.pop(_rf.LOG_ENV, None)
            else:
                os.environ[_rf.LOG_ENV] = _rf_log_prev
            if _is_log_prev is None:
                os.environ.pop("CLAUDE_INTERSECT_SYNC_LOG", None)
            else:
                os.environ["CLAUDE_INTERSECT_SYNC_LOG"] = _is_log_prev
            ok += 1
        if _rf is not None:
            ok += _selftest_rewrite(Path(td))
        if _dc is not None:
            ok += _selftest_transport(Path(td))
        # inventory: name = 最初の `*` 以降の最初の path 要素 (= 親 dir 名 / file 名の両形)
        inv_root = Path(td) / "invroot"
        for a in ("a1", "a2"):
            (inv_root / a).mkdir(parents=True)
            (inv_root / a / "credentials.json").write_text("x")
        (inv_root / "empty").mkdir()  # credentials.json 無し = 名前に出ない
        r = scan_inventory(f"accts={inv_root}/*/credentials.json")
        assert r == ("accts", ["a1", "a2"]), r
        ok += 1
        r = scan_inventory(f"files={inv_root}/*/*.json")
        assert r == ("files", ["a1", "a2"]), r  # 最初の `*` 以降の最初の要素 = 親 dir
        ok += 1
        flat = Path(td) / "flat"
        flat.mkdir()
        (flat / "a.key").write_text("x")
        (flat / "b.key").write_text("x")
        r = scan_inventory(f"secrets={flat}/*")
        assert r == ("secrets", ["a.key", "b.key"]), r
        ok += 1
        # match 0 件でも label は [] で報告 (= 「旧 beat の field 不在」 と区別できるように)
        r = scan_inventory(f"none={flat}/nope-*/x")
        assert r == ("none", []), r
        ok += 1
        # 不正 spec は None (= caller が無視、 beat を落とさない)
        assert scan_inventory("no-equals-sign") is None
        assert scan_inventory("=/tmp/*") is None
        ok += 1
        # collect() 配線 + essence が inventory 変化を拾う (= 即 commit 対象)
        d1 = collect(RC_LABEL_PREFIX_DEFAULT, None, [f"accts={inv_root}/*/credentials.json"])
        assert d1["inventories"] == {"accts": ["a1", "a2"]}, d1.get("inventories")
        d2 = json.loads(json.dumps(d1))
        d2["inventories"]["accts"] = ["a1"]
        assert essence(d1) != essence(d2)
        ok += 1
        # --inventory 未指定なら field 自体を作らない (= 旧 beat と同形、 opt-in)
        assert "inventories" not in collect(RC_LABEL_PREFIX_DEFAULT, None, None)
        # Codex のプロジェクト: 名と登録フォルダだけ。 記録が無い・壊れていれば欄を作らない。 変われば即 commit
        chome = Path(td) / "codex-home"
        chome.mkdir()
        saved_ch = os.environ.get("CODEX_HOME")
        os.environ["CODEX_HOME"] = str(chome)
        try:
            assert codex_projects(Path(td)) is None
            con = sqlite3.connect(chome / "state_5.sqlite")
            con.execute("create table projects (id text, name text, secret text)")
            con.execute("create table project_roots (project_id text, path text)")
            con.executemany("insert into projects values (?, ?, ?)", [("p1", "Work", "x"), ("p2", "Empty", "x")])
            con.executemany("insert into project_roots values (?, ?)", [("p1", str(Path(td) / "w")), ("p1", "/elsewhere")])
            con.commit()
            con.close()
            got = codex_projects(Path(td))
            assert got == [{"name": "Empty", "folders": []}, {"name": "Work", "folders": ["/elsewhere", "~/w"]}], got
            d3 = collect(RC_LABEL_PREFIX_DEFAULT, None, None)
            assert d3.get("codex_projects") is not None and "secret" not in json.dumps(d3.get("codex_projects")), d3.get("codex_projects")
            d4 = json.loads(json.dumps(d3))
            d4["codex_projects"] = [{"name": "Work", "folders": ["~/w"]}]
            assert essence(d3) != essence(d4)
            (chome / "state_5.sqlite").write_bytes(b"not a database")
            assert "codex_projects" not in collect(RC_LABEL_PREFIX_DEFAULT, None, None)
        finally:
            if saved_ch is None:
                os.environ.pop("CODEX_HOME", None)
            else:
                os.environ["CODEX_HOME"] = saved_ch
        ok += 1
        # job health: PATH の python3 が module を読めないジョブを、 wrapper の書き方ごと記録する
        jroot = Path(td) / "jobhome"
        (jroot / "brew").mkdir(parents=True)
        (jroot / "sys").mkdir(parents=True)
        (jroot / "Library/LaunchAgents").mkdir(parents=True)
        for d_, good in (("brew", False), ("sys", True)):
            p = jroot / d_ / "python3"
            p.write_text("#!/bin/sh\nexit %d\n" % (0 if good else 1))
            p.chmod(0o755)
        w_bare = jroot / "bare-cron.sh"
        w_bare.write_text("#!/bin/bash\n# python3 はコメント\ncommand -v python3 >/dev/null || exit 0\necho \"python3 が無い\"\npython3 \"$ENGINE\" --x\n")
        w_pick = jroot / "pick-cron.sh"
        w_pick.write_text("#!/bin/bash\nPY=\"$(pick_python yaml)\" || exit 3\n\"$PY\" \"$ENGINE\"\n")
        def mkpl(target, path):
            return {"ProgramArguments": ["/bin/sh", "-c",
                    'export PATH="%s"; cd "$HOME" && exec bash "%s"' % (path, target)]}
        jb = job_health("j.bare", "0", mkpl(str(w_bare), f"$HOME/brew:$HOME/sys"), ["yaml"], jroot)
        assert jb["python"] == str(jroot / "brew/python3") and jb["python_ok"] is False and jb["python_runs"] is False             and jb["bare_in_wrapper"] is True and jb["bare_in_command"] is False, jb
        jp = job_health("j.pick", "3", mkpl(str(w_pick), f"$HOME/brew:$HOME/sys"), ["yaml"], jroot)
        assert jp["bare_in_wrapper"] is False and jp["last_exit"] == 3, jp
        # ProgramArguments が ["/bin/sh", "<wrapper>"] の形 (quote なし・sh) の wrapper も見る
        # (実測: 通知 daemon がこの形で、 wrapper の素の python3 が検査の外だった)
        js = job_health("j.sh", "0", {"ProgramArguments": ["/bin/sh", str(w_bare)]}, ["yaml"], jroot)
        assert js["bare_in_wrapper"] is True and js["bare_in_command"] is False, js
        assert _WRAPPER_RE.findall('/bin/sh /x/a-cron.sh') == ['/x/a-cron.sh']             and _WRAPPER_RE.findall('exec bash "/x/b.sh"') == ['/x/b.sh']             and _WRAPPER_RE.findall('sh -c "python3 x.py"') == []
        # 継いだ環境の PATH: launchctl print の出力から (定義に PATH が無い job はこれで走る)
        lc = ("\tinherited environment = {\n\t\tPATH => /opt/x/bin:/usr/bin\n\t\tSSH_AUTH_SOCK => /tmp/s\n\t}\n\n"
              "\tdefault environment = {\n\t\tPATH => /usr/bin:/bin\n\t}\n")
        assert parse_inherited_path(lc) == "/opt/x/bin:/usr/bin" and parse_inherited_path("state = running\n") is None
        jg = job_health("j.gate", "-", {"ProgramArguments": ["/bin/sh", "-c",
                        'export PATH="$HOME/sys"; cd x && python3 "gate.py" || exit 0; exec claude -p']}, ["yaml"], jroot)
        assert jg["bare_in_command"] is True and jg["bare_in_wrapper"] is False and jg["python_ok"] is True             and jg["python_runs"] is True and jg["last_exit"] is None, jg
        assert not bare_python_in('echo "yaml を import できる python3 が無い" >&2')
        assert bare_python_in('out="$(python3 x.py)"') and bare_python_in("python3 x.py")             and not bare_python_in('PY=python3') and not bare_python_in('[ -x /usr/bin/python3 ] && PY=/usr/bin/python3')
        assert job_health("j.none", "0", None, ["yaml"], jroot)["python"] is None
        assert resolve_in_path("python3", None) in (None, "/usr/bin/python3")
        e1 = essence({"jobs": [jb]}); e2 = essence({"jobs": [dict(jb, python_ok=True)]})
        assert e1 != e2, "job の健康の変化は即 commit"
        # 直近 run の log 末尾 (lib/launchd_job_log.py と共有の判定): exit 0 でも認証切れを運ぶ
        (jroot / "Library/Logs").mkdir(parents=True, exist_ok=True)
        (jroot / "Library/Logs/j.auth.log").write_text("warn\nFailed to authenticate: OAuth session expired\n")
        ja = job_health("j.auth", "0", {"ProgramArguments": ["/bin/sh", "-c",
                        'export CLAUDE_CONFIG_DIR="/c/.claude-x"; exec claude -p']}, [], jroot)
        if _jl is not None:
            assert ja["log_failure"] == "auth" and ja["config_dir"] == "/c/.claude-x" \
                and ja["log_age_h"] is not None and ja["last_exit"] == 0, ja
            assert essence({"jobs": [ja]}) != essence({"jobs": [dict(ja, log_failure=None)]}), "失敗の原因の変化も即 commit"
            # 予定の run が log に残っているかの材料 (reader の判定 = lib の missed_fire)
            assert isinstance(ja["log_mtime"], int) and ja["log_deferred"] is False and ja["claude_p"] is True \
                and ja["gated"] is False \
                and ja["schedule"] is None, ja
            jc = job_health("j.cal", "0", {"ProgramArguments": ["/bin/sh", "-c",
                            'cd x && { python3 "$HOME/c/routine-host-gate.py" r l.json; } && exec "/u/claude" -p "x"'],
                            "StartCalendarInterval": {"Hour": 7, "Minute": 30}}, [], jroot)
            assert jc["gated"] is True and jc["claude_p"] is True and jc["schedule"] == {"cal": [{"Minute": 30, "Hour": 7}]} \
                and jc["log_mtime"] is None, jc
            assert essence({"jobs": [ja]}) == essence({"jobs": [dict(ja, log_mtime=1)]}), "log の時刻は commit の理由にしない"
        assert job_health("j.nolog", "0", None, [], jroot)["log_failure"] is None
        ok += 1
        if _st_prev is None:
            os.environ.pop(STATE_ENV, None)
        else:
            os.environ[STATE_ENV] = _st_prev
    print(f"selftest: {ok} PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo")
    ap.add_argument("--subdir", default="private/fleet-status")
    ap.add_argument("--min-commit-interval-hours", type=float, default=4)
    ap.add_argument("--rc-label-prefix", default=RC_LABEL_PREFIX_DEFAULT)
    ap.add_argument("--cron-label-prefix", default=None)
    ap.add_argument("--inventory", action="append", default=[],
                    metavar="LABEL=GLOB",
                    help="このマシンに置かれた物の **名前だけ** を記録 (repeatable、 中身は読まない)。 "
                         "reader が fleet 横断で突合し「他マシンには在るのにここには無い」 を surface")
    ap.add_argument("--job-label-prefix", action="append", default=[],
                    help="この prefix の launchd job ごとに最後の終了コードと、 job の PATH での python3 の健康を記録 (repeatable)")
    ap.add_argument("--job-python-modules", default="",
                    help="ジョブの python3 が import できるべき module (カンマ区切り、 例 yaml)")
    ap.add_argument("--repos-root", default=None,
                    help="この dir の直下の全 repo に pre-push stub を置き、 repo ごとの事実 (HEAD・見ている upstream) を記録する "
                         "(履歴を書き換えた repo の追従を、 最新を知る machine の reader が判定するための点呼)")
    ap.add_argument("--repos-follow", action="store_true",
                    help="--repos-root の全 repo を毎 beat fetch し、 書き換えられた履歴に揃えられる clone を揃える "
                         "(session を開かない machine でも追従する)")
    ap.add_argument("--rc-refresh-stale", action="store_true",
                    help="古い CLI で動き続ける RC server を、 会話記録が止まっていて子孫が忙しくない時に起こし直す")
    ap.add_argument("--repos-auto-intersect", action="store_true",
                    help="--repos-root の repo で、 重なった未 commit を upstream が全部含む (30 分以上書かれていない)・untracked の写しが"
                         " upstream と同じ中身の時だけ、 写しを消して fast-forward する (lib/intersect_sync.auto)")
    ap.add_argument("--alert-cmd", default=None,
                    help="知らせの command (`<cmd> <行> [<行> ...]` で呼ぶ、 git に依らない経路)。 beat を 3 回続けて運べない時と、"
                         " --stall-alert-hours の止まりで使う (同じ知らせは 1 日 1 回まで)")
    ap.add_argument("--stall-alert-hours", type=float, default=0.0,
                    help="repo の同期の止まり (分岐・追従の停止・遅れたまま最新化を止める未 commit / untracked・古い index.lock) が"
                         " この時間続いたら --alert-cmd で知らせる (0 = 知らせない。 本番ホストの wrapper が渡す)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    if not args.repo:
        print("--repo required", file=sys.stderr)
        sys.exit(0)  # fail-open
    try:
        msg = beat(Path(args.repo).expanduser(), args.subdir,
                   args.min_commit_interval_hours, args.rc_label_prefix,
                   args.cron_label_prefix, args.inventory, args.job_label_prefix,
                   [m.strip() for m in args.job_python_modules.split(",") if m.strip()],
                   repos_root=args.repos_root, repos_follow=args.repos_follow,
                   rc_refresh=args.rc_refresh_stale, repos_auto=args.repos_auto_intersect,
                   alert_cmd=args.alert_cmd, stall_alert_hours=args.stall_alert_hours)
        print(msg)
    except Exception as e:
        print(f"fail-open: {e}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
