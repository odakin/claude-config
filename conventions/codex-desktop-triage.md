<!-- doc-meta
when: ChatGPT app (Codex desktop) の task が 401 / auth error で止まったとき + 「Incorrect API key provided: sk-svcacct…」 が出たとき + Codex の hook が走らない・監査が untrusted と言うとき + app の更新で Codex の binary の path が変わったとき + 承認 CLI が「本人の発言が無い」 と言うとき + task の結果の要約が見当たらず最後の message が完了 gate への返事のとき + ChatGPT desktop の不具合を公式フィードバックへ送るとき + script や別の session から起こした Codex の仕事がアプリの一覧に出ないとき (#thread-not-in-app) + sandbox の中の git が `.git` に書けないとき (#sandbox-git-dir-readonly) + 承認を出さない Codex の worker が作業場所の外の dir に書けずに止まったとき (#writable-root-relaunch) + Codex の worker の sandbox の中から別の Codex の thread (封じた判定役など) を起こせないとき (#launch-from-inside-sandbox) + 端末で `codex` が command not found のとき (#cli-on-path) + 承認を出さない thread で `git fetch` だけが SSH の接続で落ちるとき (#fetch-vs-ls-remote) + Codex のアプリの画面に何が出たか・出なかったかを確かめるとき (#check-on-screen)
category: harness-core
summary: Codex desktop の auth error は client の鍵でなく backend 側のことが多い (= 手元に sk-svcacct は無い、 status page を見る、 再ログインしない) / 切り分けの読み方 (auth.json の auth_mode、 logs_2.sqlite の feedback_tags、 rollout の task_complete) / hook の信頼は hooks.json の定義 hash に束縛され TUI の /hooks で付け直す (agent は書かない) / app 同梱 binary の path は更新で動く = process から探す / 承認の引用元は生成文を除く / 結果が見当たらないときは rollout で gate の差し戻しの直前を読む / 公式フィードバックは操作ツールの制約とアプリの機能を分け、本人への貼付本文・添付範囲・送信識別子を引き継ぐ
-->
# Codex desktop の切り分け (auth error / hook 信頼 / binary の path)

ChatGPT app に同梱された Codex (desktop) で起きる、 手元では直せないもの・手元でしか直せないものを見分ける。 いずれも**読取だけ**で切り分けられる (auth / trust / config を agent が書き換える手順は無い)。

## <a id="auth-401-backend"></a>401「Incorrect API key provided: sk-svcacct…」 は backend 側

症状 = task が `unexpected status 401 Unauthorized: Incorrect API key provided: sk-svcacct***…, url: https://chatgpt.com/backend-api/codex/responses` で止まる。 **その service account key は手元のどこにも無い** (実測: shell env / launchd env / rc file / `~/.codex/auth.json` / `config.toml` / app の process 環境 / Codex の log 本体のどこにも無く、 出てくるのは server の返答の中だけ)。 ChatGPT ログインの client は access token を送っており、 backend が内部で使う鍵の側が拒否している = **OpenAI 側の障害** (同時刻の status page に Codex の incident が出ていた、 実測)。

切り分け (読むだけ、 値は出さない):

```bash
# 1. ログインの種類 (chatgpt = 正常。 OPENAI_API_KEY の欄が null か)
python3 -c "import json,os;d=json.load(open(os.path.expanduser('~/.codex/auth.json')));print(d.get('auth_mode'),d.get('OPENAI_API_KEY') is None,d.get('last_refresh'))"
# 2. env に鍵が混ざっていないか (login shell と launchd の両方)
zsh -lic 'echo ${OPENAI_API_KEY:+set}'; launchctl getenv OPENAI_API_KEY
# 3. Codex 自身の log: その turn の auth_mode と、 refresh の成否
#    (~/.codex/logs_2.sqlite の logs.feedback_log_body、 auth_mode="Chatgpt" / auth_env_openai_api_key_present=false / "Refreshing token" / auth_recovery_outcome)
# 4. rollout の task_complete.error に同じ文があるか (session を特定するだけ、 本文は転記しない)
```

判定: `auth_mode=chatgpt` ∧ env に鍵なし ∧ log の `auth_env_openai_api_key_present=false` ∧ 同じ turn で token refresh が成功している (`auth.json` の `last_refresh` がその時刻) なら手元は正常。 **やらないこと** = 再ログイン・`auth.json` や `config.toml` の手直し (原因でないので別の問題を作る)。 やること = status page を見て待ち、 同じ thread で送り直す。 app を再起動しても信頼・ログインは失われない (どちらも file に永続化されている)。

## <a id="hook-trust"></a>hook の信頼は定義の hash に束縛され、 落ちても黙っている

- 保存場所 = `~/.codex/config.toml` の `[hooks.state."<hooks.json の path>:<event>:<group>:<idx>"] trusted_hash`。 **hooks.json の定義 (command 文字列) が変わると、 その entry の信頼は落ちる** = hook は走らない (PreToolUse の gate は効いていても Stop の報告が効かない、 という片落ちが起きる)。 script の中身が変わっても定義が同じなら信頼は残る (実測)。
- 読み方 = `scripts/audit-codex-hook-runtime.py --codex auto` (app-server の `hooks/list` を読み、 必要な面 = PreToolUse の Bash / apply_patch + Stop、 設定に PostToolUse の Bash の行 (`--post` = Bash の後の網) があればそれも、 が trusted か。 `not_armed` + `missing` / 検査不能 = exit 3)。 発火面への載せ方 (dashboard が監査して cache、 SessionStart は cache を読むだけ) は owner の層で配線する。
- 付け直しは本人の操作 = terminal で **app 同梱の binary** の TUI を起動 → 起動時の「Hooks can run outside the sandbox after you trust them」 の dialog か `/hooks` → trust all。 手順の正本 = [`codex/PARITY.md#restore-hook-trust`](../codex/PARITY.md#restore-hook-trust)。 **agent は信頼を書かない** (config の編集も trust の RPC も)。
- **次に hooks.json の定義を変えるときは、 時間の見直しも同じ 1 回に入れる** (定義を変えるたびに本人の信頼し直しが要るため)。 今ある候補 = Stop の 12 秒。 終了の門の照会はその内側の 9.5 秒で打ち切る ([`codex/PARITY.md`](../codex/PARITY.md) の Stop の節) ので、 それより遅い回線では正しく push した窓も止まる。
- ⚠️ 動いている task は信頼を読み直さないことがある = 付けた後は新しい task で確かめる。 実 Stop の発火は監査 (構成) と別の証拠。

## <a id="binary-path-moves"></a>app 同梱 binary の path は更新で動く

`/Applications/ChatGPT.app/Contents/Resources/codex` が、 同じ日の app 更新で `…/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex` に移った (実測)。 path を決め打ちした script は `FileNotFoundError` = 検査不能になる。 探す順 = ① 動いている process (`pgrep -f 'Contents/MacOS/codex'`) ② 既知の bundle path (新 → 旧) ③ PATH の `codex` (npm 版は別物で版が古いことがある = 出力に注記)。 TUI を起動するときも同じ binary を使う (PATH の codex で信頼を付けても、 hash の算法や hooks.json の解釈が版で違いうる)。 ⚠️ 動いている process は 1 つとは限らない (実測: app の同梱の版と、 app が `~/.codex/packages/app-server-daemon/releases/<版>/` に落とした別の版が同時に動いていた) = 信頼を付けた後は、 両方の binary を `--codex <path>` に渡して監査し、 どちらからも trusted に見えるか確かめる。

## <a id="cli-on-path"></a>端末で `codex` が command not found

ChatGPT app は CLI を app の中に同梱するだけで PATH に置かない (npm で別に入れていない機械では `codex` が無い、 実測)。 本人に `/hooks` などの CLI の操作を頼む前に [`scripts/install-codex-cli-shim.sh`](../scripts/install-codex-cli-shim.sh) で入口を置く: PATH に載っている `~/.local/bin` (無ければ `~/.npm-global/bin`・`~/bin`) に、 起動のたびに上の順 (動いている process → bundle → app が落とした版の新しいもの) で本体を探して `exec` する小さな script を置く。 冪等で、 本物の `codex` が PATH に在れば置かない (置いた入口は外す)。 owner の層の session 開始の自動適用から毎回呼べば、 app の更新や新しい機械にも届く。 止める = `~/.claude/codex-cli-shim.off`。

## <a id="approval-source"></a>承認の引用元に生成文が混ざる

Codex の rollout では、 Stop hook の差し戻し文 (`<hook_prompt …>`) や環境の注入 (`<environment_context>`、 `<turn_aborted>` ほか) が **user role の message として**入る。 本人の発言を読む側 (承認 CLI の `--latest` / `--quote`) は、 先頭が tag 形の message を生成文とみなして除き、 本人の形だけを通す (実装 = `scripts/manuscript-claim-guard.py` の `human_text_segments`、 集計 = `scripts/approval-source-census.py` = 本文を出さず先頭の tag 名だけ数える)。 「本人の発言が無い」 と言われたら、 診断行の tag 名を見る (本文は出ない)。 規則の正本 = [`agent-rule-ownership.md`](agent-rule-ownership.md) の引用元の定義。

<a id="turn-origin"></a>**発言の文が合っても、 その turn を誰が起こしたかは別に読む** — 検収で「本人の発言」 として引かれた文を rollout で確かめるときは、 文を探すだけでなく、 その turn の初めの `event_msg` (`type: task_started`) の `turn_attribution.turn_trigger` を見る。 `composer` = その thread の入力欄から打った turn、 `app_tool_send_message` = 別の thread・session が送った文で始まった turn (本人の発言に数えない)、 `queue` = `codex queue` で予約した文で始まった turn (本人の発言に数えない)。 ⚠️ **`turn_trigger` は turn を始めた入力だけを言う** — turn が走っている間に届いた queue の文・入力欄の文・Stop hook の差し戻しは、 その turn の中に続けて入る (実測) = 途中の入力の出どころは turn の起点では分からない。 入力ごとの来歴は user role の message の `internal_chat_message_metadata_passthrough.content_item_metadata[].provenance` にあるが、 入力欄の文も queue の文も `{"type": "user"}` で同じ (Stop hook の差し戻しは `{"type": "harness", "hook": true}`、 実測) = rollout の来歴だけでは本人の入力と他の session の知らせを分けられない。 入力ごとの `client_id` (`event_msg` の `item_completed` の `UserMessage`) は、 入力欄の文が UUIDv4、 queue の文が時刻順の UUIDv7 に分かれていた (実測。 文書に無い手元の形 = 裏付けにだけ使う)。 知らせと本人の入力を道具で分けたいときは、 送る側で送った文を記録しておき、 文の一致で照らす。 質問の画面への答えは、 user role の message の中の `<send_user_message_question_reply>` として入る (その turn の `turn_trigger` は `send_user_message_async_question` のことも、 前の turn の続きのこともある = 実測)。 archive した thread の rollout は `~/.codex/archived_sessions/` に移る = `~/.codex/sessions/` に無いことを「記録が無い」 と読まない。

<a id="window-origin"></a>**窓 (thread) をだれが開いたかは、 rollout の 1 行目 (`session_meta`) の `thread_source` で読む** (実測。 文書に無い手元の形)

- `user` = 利用者がアプリで開いた窓 (アプリは入力欄から作る thread にこの値を渡す)。 `agent_created_thread` = アプリの中の道具で agent が作った窓。 `guardian_review`・`subagent` = 自動の審査と内部の子
- **欄が無い窓は、 アプリの外のプログラムが app-server で作った窓**。 [`codex-app-launch.py`](../scripts/codex-app-launch.py) は この欄を渡さない (この道具の窓なら、 最初の turn の前に `Launch record: codex-app-launch.py made this thread` の developer の記録が残る)
- `source` (`vscode`) と `originator` (`Codex Desktop`) は、 利用者が開いた窓とプログラムが作った窓で同じになることがある = 見分けに使わない
- 欄が無いのを「新しい版で記録の形が変わった」 と読む前に、 1 通目の turn の `turn_trigger` を並べる (利用者の窓は `composer`、 プログラムの窓は `queue`)。 一覧は `~/.codex/state_5.sqlite` の `threads.thread_source` でも引ける (断りの読み方の一般則 = [`debugging-discipline.md#refusal-population-split`](debugging-discipline.md#refusal-population-split))
- 利用者の直接の入力だけを認める読取器 ([`../codex/PARITY.md`](../codex/PARITY.md#native-direct-input-evidence-for-downstream-authorization)) は、 欄の無い窓を、 後から利用者が入力欄に打った文があっても断る。 入力欄から始まった turn の途中に queue の文が入った窓も、 全体を読めないとする (実測) = 利用者の発言を根拠にする手続きがその窓で済むまで、 ほかの窓から知らせを送らない

## <a id="result-before-completion-gate"></a>結果の要約が見当たらず、 最後の message が完了 gate への返事

症状 = task は終わっているのに、 画面の最後の message が「push してから終える」 型の差し戻しへの返事 (push できない理由の説明) で、 結果の要約が見当たらない。 表示が「作業中」 のまま残ることもある (実測。 表示の残りの原因が gate かは未確認)。

- **読み方**: rollout (`~/.codex/sessions/<年>/<月>/<日>/rollout-…jsonl`) を末尾から読む。 `<hook_prompt …>` で始まる user message の直前の agent message が本当の結果 (時刻を `task_complete` と並べる)。 成果物は commit・file に残っているので、 画面が壊れて見えても作り直さない。
- **原因の一つ**: 完了 gate ([`codex/hooks/session_touch.py`](../codex/hooks/session_touch.py) の `nudge`) は、 remote を持つ repo で HEAD が remote の先頭と違うと終了を 1 回差し戻す (remote が 0 本なら黙る)。 push しない仕事では満たせないので、 worker は理由を述べてもう 1 turn 使って終わる。 その turn も利用枠を食う。 push 先が手元の作業ツリーの checkout 中の branch (git が push を拒む = 手元の repo から clone した写し) なら、 gate は head を比べない。
- **予防**: push しない仕事を渡す写しで remote が手元の作業ツリー以外 (GitHub など) を指すなら、 渡す前に remote を外す (手順 = ai-collaboration [`physics-verification-cycle.md#cross-vendor-repo-copy`](../../ai-collaboration/conventions/physics-verification-cycle.md#cross-vendor-repo-copy) の 1)。

## <a id="app-followup-visible-input"></a>アプリ経由の依頼が受信側の入力一覧に現れない

`send_message_to_thread` が対象 ID を返し、その対象が依頼への応答を終えていても、`read_thread` が返す当該 turn の `items` に `userMessage` が含まれない場合がある (実測)。送信側の tool の引数・返値と、受信側の turn の ID・終了時刻・可視応答は別々の証拠になる。`completed` は turn の終了を示すが、入力の内容や本人の承認を示すものではない。

この形では、`codex-thread-close.py` の `judge()` が `userMessage` 内の wrap 指示を探す箇所は「wrap の記録が無い」を返す。通常のユーザー入力や CLI の予約で残る記録と、アプリ内の tool からの依頼が同じ形で返るとは限らない。入力欄の欠落だけから、依頼の未送信や wrap の未実行まで断定することはできない。可視の発言を読む補助経路と未取得の扱いは [締めの Codex 段](closing-sweep.md#codex)、閉鎖条件は [窓を畳む手順](multi-session-coordination.md#codex-thread-close) が持つ。ここで示すのは reader の対応範囲で、閉鎖判定の条件は従来のまま。

同じ判定の Git 部分には、turn の時間帯に更新された未追跡 file を拾う補助がある。共有 checkout では別の worker の新規 file もその時間帯に入るため、時刻の一致は変更者の同定とは別である (実測)。差分・作成元・編集宣言の照合と既存の他担当差分の扱いは [完了 Git gate](../CONVENTIONS.md#completion-git-gate) に従う。

## <a id="thread-not-in-app"></a>script や別の session から起こした Codex の仕事がアプリの一覧に出ない

可視の子を頼まれたときの起動経路、停止の報告、表示位置の確認は[可視起動の規約](multi-session-coordination.md#worker-surface-visibility)を使う。

原因 (実測): `codex exec` の thread は状態の記録 (`~/.codex/state_5.sqlite` の `threads`) に `source = exec` で入り、 アプリの一覧は対話の種類だけを出す。
= 本人にアプリでの操作 (アーカイブ・開いて確かめる) を頼む前に、 その thread の `source` を読む (`sqlite3 -readonly ~/.codex/state_5.sqlite "select title, source, archived from threads where title like '%<題の語>%'"`)。 `exec` の thread はアプリの一覧で探しても見つからないので頼まない (実測)。
手元の共有 daemon (`codex app-server daemon`) が走らせる thread は、 アプリに開かせると一覧に載るが、 走っている間アプリは「別のアプリで開いています」 と出して進行を出さず、 話しかけられない (書き手の lock が daemon にある。 アプリの log = `thread/resume` が `already has an active writer`)。
アプリ 26.1002 では、 そうして読み込みに失敗した thread は左の「最近の項目」 にも載らず、 下のアプリを書き手にする形で起こした thread は載った (画面で確認)。
アプリで進行が見え、 話しかけられる起こし方 = **アプリを書き手にする**: 使い捨ての `codex app-server` で thread を作って履歴に起動の記録を 1 項目入れ (turn の無い thread は rollout が無くアプリで開けない)、 起動文を `codex queue` で予約し、 アプリに `codex://threads/wake/<id>` を背景で渡す = アプリが窓を引き取り、 予約を turn として走らせる。 表示は動かない (実測。 アプリのコードにある口で、 公式の説明は見つけていない。 `codex://threads/<id>?hostId=local` を開かせる前の形は、 起動のたびに本人の表示を新しい窓へ移した。 アプリが動いていない・数秒で引き取らないときは、 道具が前の形に戻す)
([`../scripts/codex-app-launch.py`](../scripts/codex-app-launch.py) = 振る舞いと限界の正本。 掲示板から起こす形 = ai-collaboration `board/CONTRACT.md#codex-worker-launch`)。
アプリの turn の network はこの機械の Codex の既定 (`~/.codex/config.toml`、 既定 off) に戻る。 Codex の `prefix_rule` の `allow` は、 値をそのまま書いた単独の command にだけ当たり、 当たると承認 `never` の turn でも sandbox の外で走る (`;` で繋いだ command と、 `${CODEX_THREAD_ID:0:8}` のような変数の展開を含む command は当たらず sandbox の中)。
<a id="window-outside-project"></a>**一覧には出るが、 決めたプロジェクトの下に並ばない**: アプリは窓の作業フォルダが登録フォルダと完全に同じときだけ下に並べる (子フォルダで起こした窓は外、 実測)。 起こす時に `--app-project <名前>` を付ける ([`../scripts/codex-app-launch.py`](../scripts/codex-app-launch.py)、 掲示板からは設定で自動 = ai-collaboration `board/CONTRACT.md#codex-app-project`)。 外に在る窓を名指す = [`../scripts/check-codex-window-placement.py`](../scripts/check-codex-window-placement.py)。 起きた後の窓は動かさない (書ける場所が登録フォルダ全体に広がる、 実測)。

<a id="window-widened-after-reopen"></a>**掲示板から起こした窓が、 後で登録フォルダ全体に書ける形に広がる**: 登録フォルダで起こした窓は、 その窓の repo などだけに書ける形 (組み込みの `:workspace` と窓ごとの書ける場所) で始まる。 アプリが窓を開き直すときに前に覚えた設定の名前 (`:workspace`) を送ると、 Codex がそれを窓の作業フォルダ = 登録フォルダごと書ける形に解き直し、 以後の turn と窓の保存値 (`state_5.sqlite` の `threads.sandbox_policy`) に残った (実測、 1 例。 初めての表示だけでは広がらなかった。 アプリが設定を覚える条件は確かめていない)。 名指す = 同じ見張り ([`../scripts/check-codex-window-placement.py`](../scripts/check-codex-window-placement.py) `--board`、 起動の控えに在り最初の turn が狭かった窓だけ)。 手で確かめる = アプリの記録 (`~/Library/Logs/com.openai.codex/<年>/<月>/<日>/*.log`) の `maybe_resume_success` の行の `requestPermissionProfile` (開き直しの要求に付けた設定の名前) と `hasLatestThreadSettings`、 窓の保存値 (`threads.sandbox_policy` の書ける場所) と rollout の最初の `turn_context`、 turn の要求の設定 (`~/.codex/logs_2.sqlite` の `op=TurnInput` の行の `requested_settings`)。 広がった窓は止めず、 仕事が終わっていれば締めて閉じ、 続きは掲示板から起こす。

<a id="sidebar-sections"></a>**左の一覧を区画 (アプリの「セクション」) に分ける**: 窓を区画に入れても、 変わるのは表示の場所だけで、 作業フォルダ・権限・親・所属は変わらない (実測)。 入れるのはアプリの中の窓が、 アプリの道具 (`create_sidebar_section`・`move_thread_to_sidebar_section`) で自分でする (アプリが承認を聞くのは、 窓へ送る・消す・速さを変える の 3 つ = アプリのコードの読み)。 次の 1 手は [`../scripts/codex-window-section.py`](../scripts/codex-window-section.py) が答える (掲示板から起こす窓には、 起動文が自動で言う = ai-collaboration `board/CONTRACT.md#codex-sections`)。 気をつける点 (どれも確かめた版はアプリ 26.1212):

- **区画の id は 2 種類ある**。 アプリの道具が受け取り・返す id は、 手元の状態の記録 (`state_5.sqlite` の `thread_sections`) の id と別物 (アプリのコードの読み)。 区画と中身は、 公式の一覧 (`list_threads` の `sections`) から読む。 アプリの外の端末から見るだけなら `codex-window-section.py show` (アプリの保存 `~/.codex/.codex-global-state.sqlite` を読む。 区画の id はアプリの道具の id と同じで、 畳みの状態はここにだけ在る = 実測)。
- **同じ名の区画を 2 つ作れる** (断られない、 実測)。 だれが作ったかは記録に残らない。 道具が作ったと言えるのは、「作る」 の成功の返事に在った id だけ = 名前や増えた数で推し量ると、 人が同じ名で作った区画を取り違える。
- **閉じた窓は画面の区画から消えるが、 公式の一覧の中身には、 その区画の中で何かが動くまで残る** (実測、 26.1215) = 区画が空かは、 この機械の窓の記録で閉じた窓を除いて見る。 戻すと同じ区画に戻る。 区画を消しても窓は残る (実測)。
- **位置を言わずに移した窓は区画の先頭に入り、 言えるのは「この窓の前に」 (`beforeThreadId`) だけ** (実測、 26.1215) = 末尾に入るには 2 手 (最後の窓の前に入り、 その窓をこの窓の前に戻す)。 2 手目は別の窓を動かす呼び出しなので、 「ほかの窓に触らない」 と言われた窓はそこで止まる (実測) = 道具の答えに、 なぜ別の窓を動かすのかを 1 行添える。
- **畳む操作をする道具は無い**。 人が見出しを押して畳み、 アプリが覚える。 畳んだ区画の中の窓を表示すると、 区画は開いたままになる (アプリのコードの読み)。 表示中でない窓が入っても畳みは開かず、 アプリを終了して開き直しても、 名前・畳み・中身・並びは残る。 畳んだ区画の中の窓が turn を終えると、 macOS の通知に出て、 見出しに印が付く (3 つとも実測、 26.1215 までの版)。
- **本物のアプリで試すときは、 試しの案件名だけを持つ設定で回す**: `codex_sections` と `case_names` に試しの名だけを書いた `board.options.json` の dir を `place --board` に渡し、 起こした窓の id を控えて最後に全部閉じる = 人の窓と本物の区画に触れずに、 並び・同時・消し方まで見られる (実測)。

daemon が読み込んでいる thread = `codex-app-launch.py rpc thread/loaded/list` (誰も見ていない idle の thread は turn の終わりから 40〜60 秒で外れる)。
アプリ本体には、 自分を共有 daemon に繋ぐ経路 (環境変数 `CODEX_APP_SERVER_USE_LOCAL_DAEMON=1`) もあるが、 local のアプリは自分の app-server に常に `-c` の項目を渡すので、 26.1002 と 26.1021 では使われない (アプリ本体の code で確認。 minify の関数名は版ごとに変わるので、 `app.asar` の `getConfigOverrides` の式から辿る)。

## <a id="sandbox-git-dir-readonly"></a>sandbox の中の git が `.git` に書けない (`FETCH_HEAD` など)

`workspace-write` の sandbox で、 書き込み可の dir (作業 dir・`writable_roots`) の中の repo なのに `git fetch` が `.git/FETCH_HEAD` で拒まれる。
原因 (実測): Codex の sandbox は書き込み可の dir の中の `.git` を読み取り専用にする。 git の dir そのもの (`git rev-parse --path-format=absolute --git-common-dir`) を書き込み可の dir に名指すと書けた
(`config.sandbox_workspace_write.writable_roots`、 起動の道具なら `--writable-root`)。 承認を出さない無人の thread (approval `never`) では、 起動の時点で名指す。

作業先が linked worktree なら、作業先で `git rev-parse --path-format=absolute --git-dir --git-common-dir` を回す。2つが異なる場合は両方を照合する。実行 turn で作業先の Git メタデータが read なら、`fetch` の `FETCH_HEAD` や `add` の `index.lock` で止まる。起動直後の設定と実行 turn の権限は、別々に確認する。

Git の通信とメタデータの書き込みは別々に検査する。たとえば `git ls-remote …` と `git -C <絶対パス> ls-remote …` は argv が異なる。読み取りの到達を確認できた場合も、実際に使う argv を有効な規則に対して `codex execpolicy check` で照合し、同じ実行経路の結果を見る。掲示板の `show --sync`・`claim` と、`retry`・`accept` も別の許可範囲を持つ。投稿は `posted` と同期後の状態で照合する。 [通常 Git の規則](../codex/PARITY.md#normal-git-push-rule)・[掲示板の起動契約](../../ai-collaboration/board/CONTRACT.md#codex-worker-launch)

複数のリポジトリを書く依頼では、起動時に宣言した作業先と、受け取り直した依頼で実際に書ける作業先を全件照合する。追加の作業木・Git ディレクトリ・通信に不足があれば、その対象を編集する前に依頼元が正規の配送を手配する。[対象ごとのGit配送の契約](../../ai-collaboration/board/CONTRACT.md#codex-git-delivery)

<a id="fetch-vs-ls-remote"></a>**承認を出さない thread では、 同じ remote への `git ls-remote` が通って `git fetch` が SSH の接続で落ちることがある** (実測)。 許可の規則 (`~/.codex/rules/`) に当たる command は sandbox の外で走り、 当たらない command は通信の無い sandbox の中で走るため。 remote の壊れや鍵の問題と読む前に、 2 つの argv を `codex execpolicy check --rules <規則の file> -- <command>` で照らす。 規則は機械ごとの file なので、 別の機械では `ls-remote` も落ちうる。 リモートの先端の照合は `git ls-remote` で足り、 取り込みが要る仕事は起動する側が先に最新にしてから渡す。

## <a id="managed-worktree-git-crypt"></a>管理 worktree の Git フィルタと片付け

管理 worktree で対象パスだけを指定した `git status` が通っても、`git add` が index の更新中に別の追跡ファイルを検査し、`git-crypt: Error: Unable to open key file` で止まることがある。git-dir と common git-dir を確かめ、既存の [git-crypt 対応の worktree 手順](multi-session-coordination.md#foreign-wip-scratch-worktree) に従って worktree の Git メタデータから既存フィルタの参照を確立する。対象パスと staged 差分を検査してから commit する。

archive 操作が `The task's primary checkout cannot be removed` を返したときは、その worktree はまだチャットの主作業先に付いている。配送済みのコミットとリモート側を照合し、残った worktree の所在を引き継ぐ。

## <a id="writable-root-relaunch"></a>承認を出さない worker が作業場所の外に書けずに止まった

承認を出さない thread (approval `never`) は、 走っている途中で書き込み可の dir を足せない (足してほしいと申し出る経路が無い)。 仕事が作業 dir の外 (盲検の sandbox・別の作業場所) に書く段に来ると、 そこで止まる (実測: 掲示板の worker が blocker を出して止まった)。
- **直し方 = 新しい thread で起こし直す**。 起動の道具の `start` に `--writable-root <dir>` を足す。 `continue` は sandbox の設定を変えられない (`--writable-root` を持たない) ので、 同じ thread では直らない。 起こし直しは依頼元か本人が決める (動いている worker を起こし直す前に本人に聞く運用なら、 それに従う)。
- **掲示板の worker なら、 新しい thread が前の担当を手放してから取り直す**: 役割 id は同じなので、 新しい thread の `release --reply-to <前の claim の id>` は通る。 その後に `claim` する (前の claim が生きている間は claim が断られる)。 起動文には、 前の thread の claim の id・前の thread は再開しないこと・前の thread が残した再開の地点を書く。 前の thread には `codex queue` で知らせない (起こすと 2 本目の書き手になる)。 起動の記録 (掲示板の `起動した: Codex thread …` の note) は依頼元が新しい thread の id で出す。
- **予防 = 最初の起動で、 作業 dir の外に書く dir を全部名指す**。 依頼の spec が sandbox などに書く段を持つなら、 掲示板の request に `--launch-writable-root <dir>` (繰り返し可) を付ける = request の details に 1 dir 1 行で載り、 別の機械の `launch --request` も同じ dir で起こす (ai-collaboration `board/CONTRACT.md#codex-worker-launch`)。 起こす機械に dir が無ければ request か launch が起こす前に止まるので、 先に作っておく。 掲示板を通さずに起動の道具を直に使うなら `start --writable-root <dir>`。 そこで commit もさせるなら、 その repo の git の dir も名指す (上の節。 掲示板は自分の checkout の git の dir だけを足す)。

## <a id="launch-from-inside-sandbox"></a>worker の sandbox の中から別の Codex の thread を起こせない

Codex の worker の turn から起動の道具 (`codex-app-launch.py start`、 `--sealed` を含む) を呼ぶと、 道具が使い捨てに起こす `codex app-server` が `app-server ended during initialize` で終わり、 thread はできない (実測)。 app-server が `CODEX_HOME` に状態を書けないため = 締めの inventory が sandbox の中で動かないのと同じ原因 ([`closing-sweep.md#codex`](closing-sweep.md#codex))。
- **起動は sandbox の外の依頼元に回す**: 判定役などを起こす段を持つ spec は、 worker に「起動文の file を sandbox の中に書き、 起こす前に記録するもの (盲検の対応表の hash など) を記録してから、 起動文の path を blocker で依頼元に渡す」 と書く。 worker に迂回 (別の起こし方・再試行) をさせない。
- **依頼元は起こす前に起動文と入力を読む** (盲検なら model 名・実験の目的の語が無いかを grep する)。 起こした thread の id を blocker への答えに書く。
- **終わったら worker に知らせる**: 起こした thread の turn の終わりは rollout (`~/.codex/sessions/<日付>/rollout-*-<thread id>.jsonl`) の `"type":"task_complete"` で分かる。 その印が出たら worker の thread に `codex queue` で続きを頼む (worker は判定役を見張れない)。

## <a id="check-on-screen"></a>Codex のアプリの画面に何が出たかを確かめる

- **記録に残らないものがある**: hook が返した `systemMessage` は画面に警告の箱で出るが、 rollout には残らない (実測。 箱の見え方 = [`hook-authoring.md#codex-system-message-warning-box`](hook-authoring.md#codex-system-message-warning-box))。 「出なかった」 ことは rollout の 0 件では言えない = 画面を見るか、 hook の側が残した記録で、 文を返さなかったことまでを言う。
- **見方**: user が使っている窓の表示を切り替えない。 アプリのメニュー「ファイル → 新しいウィンドウ」 で 2 枚目を開き、 その窓で会話を選び、 窓の id を指定して撮り、 その窓だけを閉じる (実測)。 2 枚目も user の画面に出る = 途中で閉じられたら開き直さず、 見ていないと書く。 user が打っている窓を撮り続けない。
- **開いた直後で判定しない**: 会話を開いた直後の数式は TeX のまま見え、 1〜2 秒後に組まれる (実測)。 間を置いて 2 回撮る。
- **確かめの順番待ちに worker を巻き込まない**: 画面を見るのが依頼元の仕事なら、 worker の分 (場面を作る・出力を返す) を先に受け取って放し、 画面は後で見る (実測: 見る機会を待って受け取りを遅らせ、 用の済んだ worker が止まったまま残った)。

## <a id="official-feedback-handoff"></a>アプリ内の公式フィードバックと本人操作への引き継ぎ

**ツールの操作制限とアプリの機能を分けて記録する。** computer-use が対象アプリの操作を安全制限で拒否しても、アプリにフィードバック機能が存在するかは別に確かめる。拒否された操作経路を別の操作技術で迂回せず、公式資料と本人の画面から最小手順を用意する。

- **窓口を確認する**: [公式の slash command 一覧](https://learn.chatgpt.com/docs/reference/slash-commands) は ChatGPT desktop の `/feedback` を記載している。候補の表示は環境と権限に依存するため、実画面の候補・メニューも確かめる。CLI の同名コマンドの記憶を desktop の根拠にしない。
- **本人が操作できるときは本文を渡す**: 作成欄で `/` → フィードバック → 「バグ」 → 貼付本文 → 添付範囲の点検 → 送信。本人が「コピペをくれ」と言った後は本人が操作を持ち、agent は追加送信や並行操作を止める。
- **添付の既定値を確認する**: フォームの「診断ログ」「すべてのブラウザータブとブラウザーログ」が選択済みで表示される場合がある (実測)。本文だけの報告範囲なら、双方のチェックを外す手順を本文と一緒に渡す。状態を読み戻していない送信では、実際の添付内容を断定しない。既存セッション共有の選択とログの選択も別々に確認する。
- **報告本文を絞る**: 事象、期待する動作、時刻とタイムゾーン、該当メッセージの ID、エラー文、アプリ・OS の版、再現の有無と未確認範囲を書く。本人の観察、通知や返り値、agent の直接観察を分け、食い違いの原因を推測で埋めない。版番号の確認は app bundle の Info.plist と `sw_vers` などの限定した metadata から行う。
- **ヘルプ窓口へ引き継ぐ**: [公式サポートへの連絡方法](https://help.openai.com/ja-jp/articles/6614161-how-can-i-contact-support) は [Help Center](https://help.openai.com/) 右下のチャット吹き出しを案内している。記事の評価・翻訳へのフィードバックは問い合わせ窓口と分ける。認証を本人が行った browser と agent が先に開いた browser は、ログイン状態と会話の連続性を個別に確かめる。
- **送信状態を分ける**: [公式の Feedback and logs](https://learn.chatgpt.com/docs/reference/troubleshooting#feedback-and-logs) は、送信後にチームへ共有できる session ID を案内している。本文の入力、送信後の表示、ID の共有、担当の受付、調査開始、修正を別の状態として記録する。session ID を受付番号や新規 issue の番号と言い換えず、サポートが参照可能と回答した状態を調査開始の確約に広げない。
- **公開先への変更を確かめる**: サポートが公開 GitHub issue を提案しても、非公開窓口への送信承認を公開への承認に読み替えない。掲載する本文と識別子、公開先の製品との適合を確かめ、公開範囲への本人の明示指示を得る。

フォームの保持や承認状態の不整合の報告と、ルール内容が安全要件を満たすかの審査は別の論点として記録する。許可可能との断定や安全要件の解除を、UI の不具合報告に混ぜない。
