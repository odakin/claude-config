<!-- doc-meta
when: Claude for Mac (desktop / Code タブ) の窓が 1M のはずなのに 40万付近で圧縮される・「コンテキスト」 の欄の上限が 40万と出るとき + 欄で 1M にしたのに勝手に「自動 (40万)」 に戻るとき + model の選択肢に [1m] の行が無いのを見て「1M の版に変えられない」 と判断する前 + すべての窓・worker・subagent を 1M で動かす設定を組む前
category: macos
summary: Opus 5.5・Fable 5.2 などは id のままで 1M の model (engine の一覧の max_input_tokens = 1e6、 CLI の contextWindow = 1M) なので選択肢に [1m] の行は無い。 窓の「コンテキスト」 の上限 40万は model の上限でなく desktop の「自動」 の自動圧縮の窓。 欄の 1M は保存されず engine を起こし直すと戻る。 保存される口 = settings.json の modelSettings.<model>.autoCompactWindow (/autocompact が書く、 model ごと) と最上位の autoCompactWindow。 settings は機械ごとなので、 全 model を 1M に保つには session の開始で両方を宣言し直す
-->
# Claude for Mac の context の上限と自動圧縮の窓 — 「40万で圧縮される」 の正体

desktop の窓が 1M のはずなのに 40万付近で圧縮されるのは、 多くの場合 **model が 1M でないからではなく、 desktop の「自動」 の自動圧縮の窓** による。 読んだ版 = app 18.19841.1 / 埋込 engine 2.1.334 / 端末の CLI 2.1.312 (挙動は版で変わるので、 別の版では [`claude-app-bundle-reading.md`](claude-app-bundle-reading.md) の手順で読み直す)。

## <a id="model-is-1m"></a>model は id のままで 1M: 選択肢に `[1m]` の行が無いのはそのため

- Opus 5.5 (`claude-opus-5-5`)・Fable 5.2 (`claude-fable-5-2`)・Haiku 5.5 は、 素の id で 1M の context の model。 engine の内蔵の model の一覧で `runtime.max_input_tokens: 1e6`。
- 測り方 (端末の CLI、 1 回の安い呼び出し): `claude -p 'reply with ok' --model <id> --output-format json < /dev/null` の `modelUsage.<model>.contextWindow`。 `claude-opus-5-5` / `claude-opus-5-5[1m]` / `opus` / `opus[1m]` はどれも 1M だった (実測)。 subagent も同じ = main を別の model にして subagent を `model: opus` で 1 回呼ぶと、 `modelUsage` に subagent の model の行が別に出る。
- app の model の選択肢は、 一覧の行が `supports_1m_context` を持つか、 一覧が `<id>[1m]` を別の行として挙げたときだけ `[1m]` の行を作る (画面の bundle で確認)。 素の id が 1M の model には `[1m]` の行が無く、 `set_session_model` に `claude-opus-5-5[1m]` を渡すと選択肢の外として断られる (実測)。 **「`[1m]` の行が無い = 1M の版に変えられない」 と結論しない** — 素の id で既に 1M。
- 過去の版 (Opus 4.6〜4.8・Fable 5 など) は素の id と `[1m]` の id が別の行だった。 古い窓の記録に `[1m]` の付いた id が残っているのはそのため。

## <a id="auto-compact-window"></a>40万は自動圧縮の窓: desktop の「自動」 は 40万付近で圧縮する

- 窓の「コンテキスト」 の欄の「◯万 / 40万」 の分母と「自動圧縮のしきい値 = 自動 (40万)」 は、 model の上限でなく**自動圧縮の窓**。 desktop の窓は「自動」 のとき 40万付近で圧縮する (engine の知らせ「This session is on auto, which now autocompacts near 400k tokens instead of 1m to lower the cost of long sessions」 = 長い session の費用を下げるため)。 それより前の版の desktop は同じ model で約 96.7万で圧縮していた (実測)。
- この 40万は desktop の surface の値で、 端末の CLI と headless (`-p`) の `/context` は同じ model で「/ 1m」 を出す (実測) = **CLI の `/context` で 1m と出ても、 desktop の窓が 1M で圧縮するとは限らない**。
- 確かめ方: 会話記録 (`~/.claude/projects/<dir>/<session>.jsonl`) の `"subtype": "compact_boundary"` の行の `compactMetadata.preTokens` = 圧縮した時点の token 数。 36〜37万が並べば 40万の自動、 96万台なら 1M。

## <a id="card-not-persisted"></a>欄で 1M にしても保存されない: engine を起こし直すと戻る

- 「コンテキスト」 の欄の自動圧縮のしきい値で 1M を選ぶと、 その窓の engine には効くが **settings.json に書かれない**。 engine が起こし直されると (止まっていた窓の再開など) 「自動 (40万)」 に戻る (実測)。
- 保存される口は settings.json の 2 つ:
  - `modelSettings.<正規の model 名>.autoCompactWindow` (整数 ≥ 100000 か `"auto"`) — `/autocompact 1m` (または `/autocompact 1000000`) が書く所。 **model ごと** なので、 Opus の窓で打っても Fable の窓には効かない (実測: Opus の窓で打った後、 Fable の窓が 36.8万で圧縮した)。 key は正規名 (`claude-opus-5-5`) で、 日付つき・`[1m]` つきの書き方にも当たる。
  - 最上位の `autoCompactWindow` (整数 ≥ 100000)。 同じ settings file の中に model ごとの値があれば、 その model にはそちらが使われる。
- settings.json を書き換えると、 動いている窓の欄もそのまま 1M に変わった (実測、 窓の起こし直しは要らなかった)。 app の ⌘Q も要らない。

## <a id="keep-all-models-1m"></a>すべての窓・worker・subagent を 1M に保つ

1. model の id は変えない (素の id か系統の語 `opus` / `fable` で 1M)。 照合の道具が `[1m]` つきの id を期待していると、 app の記録 (素の id) と合わなくなる。
2. settings.json (`~/.claude/settings.json`、 `CLAUDE_CONFIG_DIR` を使うなら各 dir の real file) に、 最上位の `autoCompactWindow: 1000000` と、 使う model の正規名ごとの `modelSettings.<model>.autoCompactWindow: 1000000` を書く。 最上位の値だけで desktop の「自動」 の 40万が外れるかは確かめていない = model ごとも書く。
3. settings.json は機械ごとの file なので、 **session の開始の hook で毎回宣言し直す** (外れても次の session で戻る・別の機械にも揃う・新しい版の名も拾える)。 model の名は版を書かずに手元から拾う: settings の `model`、 `~/.claude.json` の `additionalModelOptionsCache` (app の選択肢の写し)、 desktop の環境の preset (`~/Library/Application Support/Claude/ccd-session-presets.json` の `settings.modelId`)、 最近動いた desktop の窓の記録 (`~/Library/Application Support/Claude/claude-code-sessions/*/*/local_*.json` の `model`)。 `[1m]` を外して正規名にし、 1M にしたい系統だけを残す。 書き方の一般則 = [`multi-machine-state.md#gate-rules-reassert-every-session`](multi-machine-state.md#gate-rules-reassert-every-session) と同じ「宣言は git に、 当てるのは毎 session」。
4. 代償: 40万の自動は長い session の費用を下げるためのもの。 1M にすると、 長い session の 1 turn ごとの読み込みが増える。
