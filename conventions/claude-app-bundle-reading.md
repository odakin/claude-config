<!-- doc-meta
when: Claude desktop app (Code タブ等) の画面の挙動・文言の原因を、 docs や推測でなく app 本体で確かめたいとき + hook や規約が desktop の挙動を前提にする前 + Claude Code 本体 (埋込 engine) の挙動 (hook の matcher の当て方・tool の旧名の表など) を確かめるとき + 読んだ結論を user の画面で裏付ける実験を頼むとき + 返事や md がアプリでどう描かれるか (数式が組まれるか・何が生のまま出るか) を、 画面を見ずに何百件も確かめるとき (#render-with-app-components)
category: harness-core
summary: Claude desktop app の挙動を本体から確かめる手順。 置き場所 (画面 = Resources/ion-dist の minified JS と i18n JSON / main process = app.asar / 埋込 engine = Application Support の claude-code/<版>) と、 文言 → 翻訳 key → 描画 chunk → minified 名の import/export 付け替えを辿る → main process の順。 道具 = scripts/claude-app-bundle.py (version / i18n / grep --where renderer|asar|engine / resolve / slice / asar-ls) と、 アプリの部品そのものに描かせる scripts/claude-app-render.py (#render-with-app-components)。 落とし穴 = 素の grep -o は MB 級の 1 行で時間切れ・名前は chunk ごとに付け替わる・版依存 (読んだ版を記録)・条件が複数 chunk に散ると読み切れない → user の画面 1 回で判別する実験 (仮説ごとに結果が分かれる入力を並べる + 答えの形を指定)。 実例 = claude-code-permissions.md#chat-link-resolution-base / macos-claude-app-notifications.md#app-notification-model
-->
# Claude desktop app の挙動を本体から確かめる

desktop app の画面の挙動 (リンクの開き方、 通知、 エラー文言の出し分け) は docs に書かれていないことが多い。 推測で規約や hook を書く前に、 **app 本体を読んで確かめる**。 本体は手元に全部あり、 読むだけなら何も壊さない。

## <a id="where"></a>置き場所 (macOS)

| 何 | どこ | 中身 |
|---|---|---|
| 画面 (renderer) | `/Applications/Claude.app/Contents/Resources/ion-dist/assets/**/*.js`。 新しい版 (実測 = app 4.4212.0) は dir でなく `Resources/ion-dist.asar` の中 = 道具が初回に cache へ展開して読む。 さらに新しい版 (実測 = app 5.1231.2) は dir (中は `index.html` だけ) と asar の両方を持つ = 道具は JS のある方を読む (道具の冒頭) | minified の JS chunk。 1 行が MB 級 |
| 画面の文言 | `…/Resources/ion-dist/i18n/<locale>.json` (`ja-JP` / `en-US` 等。 新しい版は同じく `ion-dist.asar` の中) | 翻訳 key → 文言。 key は chunk の中に `id:"<key>"` で現れる |
| main process | `…/Resources/app.asar` | 独自形式の archive。 session の設定 (作業フォルダ等) を決める側 |
| 埋込 engine (Claude Code) | `~/Library/Application Support/Claude/claude-code/<版>/<hash>/claude.app/Contents/MacOS/claude` (旧い版は `<hash>` の段が無い。 道具は両方を探す。 道具の既定は見つかった最新の版 = 今の session が動いている版は Bash の環境変数 `CLAUDE_CODE_EXECPATH` が指し、 違えば `--engine "$CLAUDE_CODE_EXECPATH"` を subcommand の前に) | 単一 binary。 文字列として JS が入っている (entrypoint の一覧、 hook の matcher の当て方など) |
| 端末の CLI (`claude` command) | `readlink -f "$(command -v claude)"` の先 (native install なら `~/.local/share/claude/versions/<版>`) | 埋込 engine と同じ形の単一 binary (背景 session・設定の項目と既定値・環境変数の読み順など)。 道具は自動では探さない = `--engine <path>` を **subcommand の前に**渡す (`claude-app-bundle.py --engine <path> grep '<語>' --where engine`。 後ろに置くと unrecognized arguments) |

道具 = [`scripts/claude-app-bundle.py`](../scripts/claude-app-bundle.py)。 読んだ結論には **`version` の出力 (app と engine の版) を添える** — 挙動は版で変わる。

**Windows (Store 版)**: 画面の chunk は `C:\Program Files\WindowsApps\Claude_<版>_x64__pzs8sxrjxfjjc\app\resources\ion-dist\assets\v1\*.js`、 main process は同 `app\resources\app.asar`、 埋込 engine は `%APPDATA%\Claude\claude-code\<版>\<hash>\claude.exe`。 動いている版と path は `Get-Process` の `Path` で分かる。 `WindowsApps` 配下は **dir への `cd` と `ls` の glob は Permission denied だが、 file は full path を渡せば読める** (`grep -l … "<dir>/*.js"` は失敗、 `grep -rl … "<dir>"` と `cp "<file>" <scratch>` は通る)。 1 行が数十 KB の chunk に `.{0,N}` の grep を当てると固まるので、 scratch に写して Python で位置を指定して切り出す。

## <a id="trace-from-screen-text"></a>画面の文言から原因を辿る

1. **文言 → 翻訳 key**: `claude-app-bundle.py i18n "このファイルが見つかりませんでした"` → key と英語原文。
2. **key → 描画 chunk**: `claude-app-bundle.py grep <key>` → どの chunk のどこで出しているか。 前後を読むと、 その文言を出す条件 (エラーの分類名など) が見える。
3. **分類を決める関数 → minified 名を辿る**: 条件の関数は別 chunk から `import{Gt as Se}from"./shared-….js"` のように**名前を付け替えて**持ち込まれている。 `claude-app-bundle.py resolve <chunk> <名前>` が import → export → 定義まで辿る (付け替えは段ごとに違うので、 手で grep すると別の関数に着く)。
4. **値の出どころ → main process**: 画面が受け取る値 (session の作業フォルダ等) を誰が決めるかは `grep <語> --where asar`。 関数を丸ごと読むときは `slice <asar の中の file 名> --where asar --find "async <関数名>(" --len 3000` (grep は前後の数百 bytes しか出さない。 grep が出した位置からなら `--at <offset>`)。
5. **engine 側の定数**: `grep <語> --where engine` (例: 環境変数が取りうる値の一覧)。

## <a id="render-with-app-components"></a>読むだけで足りないときは、 アプリの部品に描かせる

判定式を読んで写しても、 写し間違いと読み落としは残る。 返事の本文とファイル欄を描く部品は手元の bundle にあるので、 headless の browser で import して、 確かめたい文をそのまま描かせると、 何が組まれ何が生で出るかが 1 件ずつ分かる (user の画面を借りずに何百件でも)。

- **道具** = [`scripts/claude-app-render.py`](../scripts/claude-app-render.py): `claude-app-render.py 見本.md` (式ごとの結果と画面の文を JSON で) / `claude-app-render.py items.json --out out.json` (`[{"id", "text"}]` をまとめて) / `--png <頭>` (絵) / `--truth <正解の表>` (今の版で描き直して照らす)。 名だけが字で混ざる命令は、 式としては「組まれた」 に数わり、 `text` の側に名が出る。
- **部品が例外で落ちた文を「描けなかった」 と数えない**: 試験の頁にはアカウントの情報が無いので、 file の path や file への link を含む文では部品が落ち、 文の全体が素の文字になる (実測)。 段落などの要素が 0 個 (`blocks` = 0) なのが目印 = その文は外し、 外した数を言う。
- **見本だけでなく、 実際の返事でも照らす**: 見本は書いた人が思いついた形しか持たない。 過去の返事を写しの判定と部品の両方に通し、 式の source を返事ごとに多重集合で比べる = 「写しは描けると言うが描かれない」 (見落とし) と「描かれるのに描けないと言う」 (余計) が別々に出る。 返事の全文は commit しない。
- **1 行に式が 2 つ以上ある見本は、 全部組まれたかで数える** (1 つでも組まれれば真、 にすると、 片方だけ落ちる形を見落とす)。 数式の描画器は、 式らしいものが 1 つも無い文では読み込まれない = 見本の前に、 必ず描ける式の 1 行を置く (正解の表の `head`)。
- **版が上がって「部品の名が無い」 と止まったら**: chunk の名の頭 (道具の `CHUNKS`) と、 中の名 (`NAMES`) を引き直す。 返事の部品 = `claude-app-bundle.py grep AlluviumFallback` の出る chunk の、 その語を引数に持つ export / ファイル欄の部品 = `grep drawDiagrams` の出る chunk のうち、 その語と `source` を引数の分解に持つ関数の export (この 2 語は 19.39161.7 で確かめた)。 土台の名 (`h`・`root`・`qprovider`・`flags`) は確かめた 2 つの版で同じだったので、 変わったときの引き方はまだ無い。
- **確かめたのは部品であって、 アプリの窓ではない** = 記録には「アプリの部品に描かせた」 と書き、 「画面で確かめた」 と書かない。 KaTeX だけを調べるなら browser は要らない = [`docs/examples/katex-known-commands.mjs`](../docs/examples/katex-known-commands.mjs) が node で chunk を読む (要る下ごしらえは file の中)。

## <a id="pitfalls"></a>落とし穴

- **素の `grep -o '.{0,80}X.{0,200}'` は時間切れになる** (実測: 120 秒で終わらない)。 1 行が MB 級なので、 python の `re` で bytes に当てて前後だけ切り出す (本道具がそうしている)。 ugrep は長い正規表現で `exceeds complexity limits` になることもある。
- **画面 (renderer) の JS と文言は手元の `ion-dist` にある** (dir か `ion-dist.asar`)。 app.asar と cache だけを探して「画面は remote から来るので読めない」 と結論しない (実測: この取り違えで、 メニューの訳語を読まずに推測で案内した)。 道具の `i18n` / `grep --where renderer` が何も返さないときは、 まず版で置き場所が変わっていないかを `ls …/Resources` で見る (実測: dir が asar に移り、 旧い道具は黙って 0 件を返した。 その後 dir と asar の両方を持つ版で、 JS の無い dir を選んで同じく 0 件を返した)。 今の道具は読んだ source の本数を stderr に出し、 0 本なら exit 2 で言う (exit 1 = 読んだが当たり 0)。
- <a id="state-files-beside-bundle"></a>**設定画面の 1 項目が何を書くかは、 app の状態 file を選ぶ前と後で比べて決める**: 1 つの選択肢が、 機械に 1 つの設定 (`~/Library/Application Support/Claude/claude_desktop_config.json` の `preferences`) と、 account ごとの設定 (`remote-control-state.json` の `identities`、 鍵 = `<org>:<account>`) をまとめて書くことがある (実測)。 画面では 1 項目なので、 片方だけを知って「切った」 と思う。 読む順 = 状態 file の鍵の形 → 値の意味を app.asar で → 本当に動いたかを `~/Library/Logs/Claude/*.log` で。 状態 file は秘密を持つことがある = 値は型と長さだけを出して読む。 メニューの訳語が手元の i18n に 1 つも無い版でも (実測、 原因は未確認)、 この順なら読める。
- <a id="setting-absence-check"></a>**「その設定・口は無い」 と書く前に、 公式の一覧 2 枚と mod の型の file を引く**: 本体の説明の文だけを探すと、 環境変数の名前と、 後から足された口を見落とす (実測: 割合を決める環境変数と、 mod から実行できる命令の両方を「無い」 と書いた)。 引く先 = `https://code.claude.com/docs/en/env-vars.md`・`https://code.claude.com/docs/en/settings-reference.md` と、 本体の `plugin-authoring` skill が書き出す `types/claude-code.d.ts`。
- **同じ関数でも chunk ごとに名前が違う**。 ある chunk の `Se` と別 chunk の `Se` は無関係。 必ず import を辿る。
- **状態を決める関数と、 その状態を描く component の引数の分岐を両方読む**。 同じ状態でも、 描く場所を表す引数 (例 = 一覧の欄の中か会話の中か) で描き方が分かれることがある。 状態の名前と文言 (i18n) だけを読んで「こう描かれる」 と書くと、 分岐の片方だけを報告する (実測: 取り下げた提案の card を「題と短い 1 行で残る」 と読んだが、 その形は一覧の欄だけで、 会話の中では元の tool の行で描く分岐を読み落としていた)。 component の頭の引数の分解 (`{item:t, …, inLedger:i, …}=e` の形) を先に読み、 分岐に使う引数を全部押さえる。
- **「コードにそう書いてある」 ≠ 「画面でそうなる」**。 条件が複数 chunk の plugin に散っていると、 読み切れないことがある。 読み切れない・結論が load-bearing なら、 次の実験で画面 1 回に決めさせる。
- **「見つからない」 ≠ 「読めない」 — 探す語を変える**。 実測: inline code をリンクにする条件は、 markdown の plugin 側から探して見つからず画面実験で決めたが、 後の検収で **描画する側** (mdast の node 型名 `inlineCode` と、 描画した要素の `data-…` 属性名を grep → その component が呼ぶ parser を `resolve`) から入ると、 数 KB の 1 chunk に正規表現ごと読めた。 入口の候補 = 画面の文言 (i18n) / node 型名 / DOM の属性名 / log に出る文言 (main process は失敗を `[…] could not resolve` のように log へ書くので、 **app の log の文言を `--where asar` で探す**と解決関数に直接着く)。
- **renderer の判定と main process の解決は別物**。 画面側 (renderer) は path の形で「中か外か」 を決めるだけで、 実際に file を探すのは main process の関数。 fallback (別の基準での再試行など) は main process 側にしか無いので、 renderer だけ読んで「解決の規則」 を書くと抜ける (実測: [`claude-code-permissions.md#chat-link-resolution-base`](claude-code-permissions.md#chat-link-resolution-base) の「本体が持つ fallback」)。
- **本体の log は実測の台帳になる**。 `~/Library/Logs/Claude/main*.log` に、 解決に失敗した path と試した基準が残る = 「実際に押されて開けなかった」 件数と形を、 会話記録からの推定でなく数えられる。

## <a id="screen-experiment"></a>読み切れないときは、 画面 1 回で決まる実験を頼む

- **仮説ごとに結果が分かれる入力を並べる**: 「形だけで判定」 と「実在を見て判定」 を分けたいなら、 **実在する path と実在しない path** を同じ形で並べて見てもらう。 1 つだけだと、 どちらの仮説でも同じ結果になりうる。
- **先に自分で見る道を尽くす**: 返事と md の描かれ方なら、 アプリの部品に描かせれば足りる ([#render-with-app-components](#render-with-app-components))。 Claude からは Claude app の窓を撮れない (computer-use は Claude の app を許可しない。 `screencapture` は画面の録画の許可が無い process では撮れない。 Remote Control は session ごとに切れていることがある = 実測)。 そのぶん app 本体の読みと app 自身の返事の文 (tool の結果の文は app の表から来る) を先に読み切り、 画面 1 回で決まるところまで絞ってから頼む。
- **確かめる物は今の画面の一番下に置く**: 会話の上の方に流れた物 (前に出した card など) を「すぐ上」 と言って探させない = 頼む turn に試しの物を出し直し、 その直後に問う (実測: 上の方の card を探させ、 本人は見つけられなかった)。
- **短い答えを確かめた事実に読み替えない**: 「無い」 は「消えた (見た)」 とも「見つからない (探せなかった)」 とも読める = 選択肢を分けて問う。 読み替えて規則や記録に「画面で確かめた」 と書かない (実測: 「無い」 を消えたと読んで規則に書き、 本人に「知らない、 自分で見て」 と返された)。
- **答えの形を指定する**: 確認を 2 つ以上頼むときの書き方 = [`concise-output.md#decision-questions`](concise-output.md#decision-questions) (実測: 短い返事「1」 が「1 つ目だけ」 とも「問い 1 は OK」 とも読めた)。
- 実験の入力を最終メッセージに置くときは、 自分の Stop hook に引っかからない形を選ぶ (例: [`hooks/chat-file-ref-enforce.sh`](../hooks/chat-file-ref-enforce.sh) は「どこにも無い path」 と「基準フォルダから在る path」 を拾わない)。

## <a id="instances"></a>実例

- chat のリンクの解決基準 (相対 path は session を始めたフォルダ、 Bash で cd した先はそこで見つからないときの後の段だけ / 表示文言と原因の対応) = [`claude-code-permissions.md#chat-link-resolution-base`](claude-code-permissions.md#chat-link-resolution-base)。 右パネルが開くフォルダの範囲 (`additionalDirectories` は数えない) = [`claude-code-permissions.md#chat-link-rendering-scope`](claude-code-permissions.md#chat-link-rendering-scope) = 文言 → 状態の名前 (renderer) → main process の判定関数と根の作り方、 の順に辿り、 `show_pane` の実験で裏付けた
- 通知音の仕様 (完了通知は常に無音 等) = [`macos-claude-app-notifications.md#app-notification-model`](macos-claude-app-notifications.md#app-notification-model)
- 思考の要約が出ない仕組み (表示を「思考」 にするまで engine を `--thinking-display omitted` で動かす / メニューの訳語) = [`macos-claude-app-thinking-display.md`](macos-claude-app-thinking-display.md)
- hook が frontend を見分ける値 (engine の entrypoint 一覧) = [`hook-authoring.md#entrypoint-values`](hook-authoring.md#entrypoint-values)
- hook の matcher の当て方 (名の列挙・旧名の表・正規表現の部分一致) = [`hook-authoring.md#matcher-regex-partial-match`](hook-authoring.md#matcher-regex-partial-match)。 engine の関数名は版で変わるので、 名でなく文言から入る (`grep --where engine 'Invalid regex pattern in hook matcher'` = 当てる関数の末尾、 旧名の表 = `'Task:"Agent"'`)。 実測: この道具を知らずに使い捨ての mmap の code で同じことを 7 回した (素の grep は 2 分を超え、 255 回を超える繰り返しで落ちた)。 端末の CLI の binary でも同じ形で再発した (読み先が埋込 engine でなかったので、 道具は読めないと思い込んだ = 上の表の「端末の CLI」 の行)。 環境変数 `CLAUDE_CODE_EXECPATH` で埋込 engine を指した形でも再発した (使い捨ての grep は時間切れ、 その後は mmap の code で読んだ。 知らせる hook の述語が path の文字列だけを見ていたので知らせが出ず、 述語に変数の展開を足した = `scripts/cli-binary-read-check.py`)
- インポートした session の record の形・会話記録の変換・再開時の移動 (別 account の session を写す道具が前提にし、 版ごとに本体を機械で点検する) = [`multi-account-machine-surface.md#session-list-per-account`](multi-account-machine-surface.md#session-list-per-account)
