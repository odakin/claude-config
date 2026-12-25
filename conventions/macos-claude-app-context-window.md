<!-- doc-meta
when: Claude for Mac (desktop / Code タブ) の窓が 1M のはずなのに 40万付近で圧縮される・「コンテキスト」 の欄の上限が 40万と出るとき + 欄で 1M にしたのに勝手に「自動 (40万)」 に戻るとき + model の選択肢に [1m] の行が無いのを見て「1M の版に変えられない」 と判断する前 + すべての窓・worker・subagent を 1M で動かす設定を組む前 + 番が終わった時に、 窓に自分で圧縮させたいとき (#compact-from-a-mod)
category: macos
summary: Opus 5.5・Fable 5.2 などは id のままで 1M の model (engine の一覧の max_input_tokens = 1e6、 CLI の contextWindow = 1M) なので選択肢に [1m] の行は無い。 窓の「コンテキスト」 の上限 40万は model の上限でなく desktop の「自動」 の自動圧縮の窓。 欄の 1M は保存されず engine を起こし直すと戻る。 保存される口 = settings.json の modelSettings.<model>.autoCompactWindow (/autocompact が書く、 model ごと) と最上位の autoCompactWindow。 settings は機械ごとなので、 全 model を 1M に保つには session の開始で両方を宣言し直す
-->
# Claude for Mac の context の上限と自動圧縮の窓 — 「40万で圧縮される」 の正体

desktop の窓が 1M のはずなのに 40万付近で圧縮されるのは、 多くの場合 **model が 1M でないからではなく、 desktop の「自動」 の自動圧縮の窓** による。 読んだ版 = app 18.19841.1 / 埋込 engine 2.1.334 / 端末の CLI 2.1.312、 [#auto-window-announcement](#auto-window-announcement) から後の節は app 18.35363.2 / 埋込 engine 2.1.335 (挙動は版で変わるので、 別の版では [`claude-app-bundle-reading.md`](claude-app-bundle-reading.md) の手順で読み直す)。

## <a id="model-is-1m"></a>model は id のままで 1M: 選択肢に `[1m]` の行が無いのはそのため

- Opus 5.5 (`claude-opus-5-5`)・Fable 5.2 (`claude-fable-5-2`)・Haiku 5.5 は、 素の id で 1M の context の model。 engine の内蔵の model の一覧で `runtime.max_input_tokens: 1e6`。
- 測り方 (端末の CLI、 1 回の安い呼び出し): `claude -p 'reply with ok' --model <id> --output-format json < /dev/null` の `modelUsage.<model>.contextWindow`。 `claude-opus-5-5` / `claude-opus-5-5[1m]` / `opus` / `opus[1m]` はどれも 1M だった (実測)。 subagent も同じ = main を別の model にして subagent を `model: opus` で 1 回呼ぶと、 `modelUsage` に subagent の model の行が別に出る。
- app の model の選択肢は、 一覧の行が `supports_1m_context` を持つか、 一覧が `<id>[1m]` を別の行として挙げたときだけ `[1m]` の行を作る (画面の bundle で確認)。 素の id が 1M の model には `[1m]` の行が無く、 `set_session_model` に `claude-opus-5-5[1m]` を渡すと選択肢の外として断られる (実測)。 **「`[1m]` の行が無い = 1M の版に変えられない」 と結論しない** — 素の id で既に 1M。
- 過去の版 (Opus 4.6〜4.8・Fable 5 など) は素の id と `[1m]` の id が別の行だった。 古い窓の記録に `[1m]` の付いた id が残っているのはそのため。

## <a id="auto-compact-window"></a>40万は自動圧縮の窓: desktop の「自動」 は 40万付近で圧縮する

- 窓の「コンテキスト」 の欄の「◯万 / 40万」 の分母と「自動圧縮のしきい値 = 自動 (40万)」 は、 model の上限でなく**自動圧縮の窓**。 desktop の窓は「自動」 のとき 40万付近で圧縮する (engine の知らせ「This session is on auto, which now autocompacts near 400k tokens instead of 1m to lower the cost of long sessions」 = 長い session の費用を下げるため)。 それより前の版の desktop は同じ model で 1M 近くで圧縮していた (実測)。
- この 40万は desktop の surface の値で、 端末の CLI と headless (`-p`) の `/context` は同じ model で「/ 1m」 を出す (実測) = **CLI の `/context` で 1m と出ても、 desktop の窓が 1M で圧縮するとは限らない**。
- 確かめ方: 会話記録 (`~/.claude/projects/<dir>/<session>.jsonl`) の `"subtype": "compact_boundary"` の行の `compactMetadata.preTokens` = 圧縮した時点の token 数。 36〜37万が並べば 40万の自動、 96万台なら 1M。

## <a id="card-not-persisted"></a>欄で 1M にしても保存されない: engine を起こし直すと戻る

- 「コンテキスト」 の欄の自動圧縮のしきい値で 1M を選ぶと、 その窓の engine には効くが **settings.json に書かれない**。 engine が起こし直されると (止まっていた窓の再開など) 「自動 (40万)」 に戻る (実測)。
- 保存される口は settings.json の 2 つ:
  - `modelSettings.<正規の model 名>.autoCompactWindow` (整数 ≥ 100000 か `"auto"`) — `/autocompact 1m` (または `/autocompact 1000000`) が書く所。 **model ごと** なので、 Opus の窓で打っても Fable の窓には効かない (実測)。 key は正規名 (`claude-opus-5-5`) で、 日付つき・`[1m]` つきの書き方にも当たる。
  - 最上位の `autoCompactWindow` (整数 ≥ 100000)。 同じ settings file の中に model ごとの値があれば、 その model にはそちらが使われる。
- settings.json を書き換えると、 動いている窓の欄もそのまま 1M に変わった (実測、 窓の起こし直しは要らなかった)。 app の ⌘Q も要らない。

## <a id="keep-all-models-1m"></a>すべての窓・worker・subagent を 1M に保つ

1. model の id は変えない (素の id か系統の語 `opus` / `fable` で 1M)。 照合の道具が `[1m]` つきの id を期待していると、 app の記録 (素の id) と合わなくなる。
2. settings.json (`~/.claude/settings.json`、 `CLAUDE_CONFIG_DIR` を使うなら各 dir の real file) に、 最上位の `autoCompactWindow: 1000000` と、 使う model の正規名ごとの `modelSettings.<model>.autoCompactWindow: 1000000` を書く。 model ごとの値が無い model には最上位の値が効く (下の [#probe-window-per-model](#probe-window-per-model) で、 model ごとの値の無い model も「1m tokens (from settings)」 と出た = 実測)。 それでも model ごとにも書く = 同じ file の中では model ごとの値が最上位に勝ち、 下の [#auto-window-announcement](#auto-window-announcement) の「auto」 は model ごとに `"auto"` を書く。
3. settings.json は機械ごとの file なので、 **session の開始の hook で毎回宣言し直す** (外れても次の session で戻る・別の機械にも揃う・新しい版の名も拾える)。 model の名は版を書かずに手元から拾う: settings の `model`、 `~/.claude.json` の `additionalModelOptionsCache` (app の選択肢の写し)、 desktop の環境の preset (`~/Library/Application Support/Claude/ccd-session-presets.json` の `settings.modelId`)、 最近動いた desktop の窓の記録 (`~/Library/Application Support/Claude/claude-code-sessions/*/*/local_*.json` の `model`)。 `[1m]` を外して正規名にする。 加えて、 `modelSettings` に既にある名のうち `"auto"` か 1M 未満の値を持つものは、 系統を問わず 1M に戻す (案内の「auto」 は 1M の model 全部の名に書くので、 拾う系統を絞ると絞った外の名が 40万のまま残る)。 書き方の一般則 = [`multi-machine-state.md#gate-rules-reassert-every-session`](multi-machine-state.md#gate-rules-reassert-every-session) と同じ「宣言は git に、 当てるのは毎 session」。
4. 代償: 40万の自動は長い session の費用を下げるためのもの。 1M にすると、 長い session の 1 turn ごとの読み込みが増える。

## <a id="auto-window-announcement"></a>一度きりの案内「auto は 40万付近で圧縮する」 と 4 つの答え

- engine は account に 1 回、 「auto は 40万付近で圧縮する」 の案内を host (desktop の窓) に出させ、 答えを `/autocompact <答え>` として受ける (engine の code と schema の説明で確認)。 答えは 4 つ:
  - `auto all` = 1M の model 全部の `modelSettings.<model>.autoCompactWindow` を `"auto"` に書く (= 40万)。 保存していた値は engine の全体設定の `autoCompactWindowsBeforeAuto` に控える
  - `auto model` = 今の窓の model の名だけ `"auto"` にする
  - `keep all` = 「auto」 の model を 1M に書く。 全部が既に数で保存してあれば何も書かず、 返事は「Autocompact settings kept」
  - `not now` = 何も変えない
- 「auto」 を選ぶと、 その窓ではその場で効き (engine がその窓に掛かっていた窓の大きさの上書きを外す)、 ほかの動いている窓も settings.json の変更を読む (settings を書き換えたら動いている窓の欄が変わった = 実測)。 session の開始で宣言し直す段 (上の 3) が戻すまで、 その間の窓は 40万で圧縮する。
- 案内は model ごとに書くので、 宣言し直す段が拾う名を系統で絞っていると、 その外の名 (Sonnet・Haiku の版など) は戻らずに残る = 上の 3 のとおり、 既にある名の `"auto"` は系統を問わず戻す。

## <a id="probe-window-per-model"></a>model ごとの自動圧縮の窓を確かめる

1M と言えるのは、 model の窓 (A) と自動圧縮の窓 (B) が両方 1M のとき。 後から実際に 1M で圧縮したかは、 会話記録の `compact_boundary` の `preTokens` (上の [#auto-compact-window](#auto-compact-window)) で見る。

- A: 上の [#model-is-1m](#model-is-1m) の `modelUsage.<model>.contextWindow`、 または `/context` の分母。
- B: desktop の埋込 engine を headless で回し、 local command の `/autocompact` を model ごとに読む (model の応答は出ない):

  ```sh
  CLAUDE_CODE_ENTRYPOINT=claude-desktop CLAUDE_CONFIG_DIR=<設定フォルダ> "<engine>" -p '/autocompact' --model <model> --no-session-persistence --max-turns 1 < /dev/null
  ```

  `<engine>` = `~/Library/Application Support/Claude/claude-code/<版>/<hash>/claude.app/Contents/MacOS/claude` (版は [`claude-app-bundle-reading.md`](claude-app-bundle-reading.md) の道具の `version` で引く)。 settings に権限の rule の書き方の警告があると、 結果の前に警告が並ぶ = `grep -v 'Permission .* rule'` で除く。 1 model あたり数十秒。 読み方:
  - `Auto-compact window for <model>: 1m tokens (from settings)` = settings の値が効いて 1M
  - `· capped to 200k by model` = settings は 1M でも model の上限で止まる (下の [#models-capped-200k](#models-capped-200k))
  - `set to auto` = 「auto」 (desktop では 40万)
  - `but a higher-priority override is active (<N> tokens)` = settings より強い上書きがある (下の [#overrides-above-settings](#overrides-above-settings))
- headless の B には host (desktop の窓) が渡す上書きが載らない。 動いている窓そのものの値は、 その窓で `/autocompact` を打てば出る。

## <a id="models-capped-200k"></a>20 万が上限の model: model の切り替え先・退避先に置かない

- B で `capped to 200k by model`、 `/context` の分母が「/ 200k」 と出た model = Sonnet 4.6 (`claude-sonnet-4-6`) と Haiku 4.5 (`claude-haiku-4-5`) (実測)。 settings を 1M にしても 20 万で圧縮する。
- 同じ engine で 1M と出たもの (実測): Fable 5.2・Fable 5・Opus 5.5・Opus 5・Opus 4.8・Sonnet 5.5・Haiku 5.5。 系統の語の `sonnet` と `opusplan` (plan mode の外) は Sonnet 5.5 に解いて 1M。
- `claude-sonnet-4-6[1m]` は `/context` で「/ 1m」 を出す (local の表示)。 その account で 1M の版が使えるかは実際の呼び出しで決まる (engine には「1M context is not available for your account」 の文がある) = 使う前に A の 1 回の呼び出しで確かめる。
- tool call の不具合などで model を切り替える手順・worker の model の指定・定期実行の pin に、 20 万の model を素の id で書かない。 1M を保つ運用なら、 切り替え先の表の各段が 1M かを B で確かめて書く。

## <a id="compact-from-a-mod"></a>番が終わった時に、 窓に自分で圧縮させる: mod から `/compact` を実行する

「文脈が 9 割を越えて手が空いたら、 すぐ圧縮する」 は、 mod (hooks module を持つ plugin) で作れる。 読んだ版 = engine 2.1.355。

- **`$.session.compact()` は desktop では使えない** = 端末の無い session (desktop・SDK・`claude -p`) は「not available in a headless session yet」 と断る (実測)。 型の file の例はこの呼び方で書いてある。 **`$.command.run({ command: 'compact' })` なら通る** = 手で打った `/compact` と同じに走り、 PreCompact hook も走る (実測: 画面の無い会話でも desktop の窓でも縮み、 前の話を覚えていた)。 圧縮が済んだ後も、 SessionStart の hook が走り終わるまでは次の文に答えない = その hook が重いと、 縮んだ直後に待たされる。
- 起こす所 = `session.state` が `idle` になった時。 `turn.complete` の中では、 まだ番の途中。 待っている便があれば idle にならない = 便に全部答えてから始まる。 圧縮の間に来た便は、 終わった後に答える。
- **くり返しを防ぐ**: 圧縮は失敗しても断られても、 また idle を起こす。 「返事で終わった本線の番 1 つにつき 1 回だけ」 の印を持つ (`e.agentId` の在る番は子の agent、 `e.reason` が `answer` でない番は人が止めた番)。
- 割合は `$.session.usage()` の `context.percent`。 会話記録の側からは、 最後の応答の usage の合計 (入力 + cache の読み書き + 出力) で読める。
- 入れ方 = plugin の folder を `~/.claude/skills/<name>` に置くと、 起動のたびに自分で読まれる (link で置いても読まれる、 `claude plugin list` に `skills-dir` と出る)。 `claude plugin validate <folder>` と `claude plugin test <folder>` で、 窓に入れる前に確かめられる。
- 試し方 = 始まる割合だけを小さくした写しを、 試し用の窓 1 つに入れる (文脈をためずに、 始まるか・前の話が残るかを見られる)。 自動モードの検査が、 窓が自分の mod を入れる操作を断ることがある (実測) = 回り込まず、 本人に聞く。
- **ほかの口は使えない** (実測): 別の session からの message に `/compact` と書く = 包まれて届き、 コマンドにならない。 予約 (CronCreate) に `/compact` と書く = ただの文として読まれる。 `claude --resume <id> -p "/compact"` = 会話記録は縮むが、 開いている desktop の窓は、 process の中に持つ縮む前の会話のまま続く。 hook の返し方に、 圧縮を頼む欄は無い。
- 1 時間ほど止まった窓を縮めたいときは、 本体の機能がある = [`../docs/usage-tips.ja.md#idle-compaction`](../docs/usage-tips.ja.md#idle-compaction)。

## <a id="overrides-above-settings"></a>settings より強い上書き

- 環境変数: `CLAUDE_CODE_DISABLE_1M_CONTEXT` (1M を切る)、 `CLAUDE_CODE_AUTO_COMPACT_WINDOW`・`CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`・`CLAUDE_CODE_MAX_CONTEXT_TOKENS` (窓の大きさを上書きする)。 engine の本体に名がある (engine 2.1.335 を文字列で読んだ)。 settings の `env`・shell の rc・launchd の plist・cron の wrapper のどこかに入っていると、 settings を 1M にしても効かない。
- host の上書き: engine は host から `apply_flag_settings` (窓の大きさを含む) を受け、 settings より強い。 desktop の窓の「コンテキスト」 の欄で選んだ値はこの形で、 その engine の間だけ効く (上の [#card-not-persisted](#card-not-persisted))。 app の設定の型には `autoCompactWindow`・`contextWindowByModel` の欄もある (bundle で確認。 値の出どころは読んでいない)。
- 上書きは headless の B では見えない (環境変数は見える) = 実際の圧縮の `preTokens` で見る。
