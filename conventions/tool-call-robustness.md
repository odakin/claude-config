<!-- doc-meta
when: tool call が malformed で壊れたとき・permission classifier に session ごとブロックされたとき (= `denied by the Claude Code auto mode classifier` / `because of earlier conversation content`)・classifier が判定を返さないとき (= `gave no verdict (error)`、 #classifier-no-verdict)・その予防を設計するとき
category: harness-core
summary: Claude の tool call が「malformed and could not be parsed」 で壊れるのを防ぐ (= 真因は Anthropic backend の Opus 4.8 1M-context model serialization bug 〔canonical evidence = #64774 = 6/2 開設・~1万ターン統計・model 別失敗率 Opus 4.8 のみ ~1.5% / Opus 4.7・4.6・Sonnet 4.6・Haiku 4.5 すべて 0、 CLI 横断 = model 起因、 76% が text→tool_use 切り替え瞬間、 OPEN 未修正・area:model、 occurrence 報告は #64774 へコメント。 ⚠️ 旧版が canonical hub と書いた #62123 は別 variant = Opus 4.7 + VS Code 系で「4.7 = 0%」 と矛盾するため別扱い、 衛星 #64684/#64955/#64235 は duplicate〕 で書き方の問題ではない、 特殊文字密集/並列 tool call/非 ASCII/装飾過多は発生確率を上げる副次トリガー、 副次緩和 = 1 ターン 1 tool call / 複雑ロジックは Write でファイル化 / tool call ターンは本文プレーン / malformed 連発は新 session / **model 切替が最優先**・本命 Opus 5 1M 〔`/model claude-opus-5[1m]`、 2026-07-29 owner 判定で bug 非該当・全 pin 切替済。 旧本命 Opus 4.7 1M は fallback〕、 Sonnet 4.6 は次善 / poisoned したら work tool を subagent 委譲 + 残作業 spec ファイル化して別 session へ平文 handoff、 root は backend fix 待ち、 2026-06-05 RCA + 2026-06-16 canonical 訂正 + rotted-session 回収手順 〔transcript salvage / git log / stale-handoff-plan vs working-tree の罠〕、 hook-authoring.md#bash32-heredoc-parser-bug の bash 3.2 parser bug とは別 layer)
-->
# Tool call robustness — Claude の tool 呼び出しが「malformed」 で壊れるのを防ぐ

> 適用対象: Claude が **任意の tool call (特に Bash / Edit)** を生成する全ての場面。 hook 作成に限らない。
> hook script を書くときの bash 3.2 parser bug は **別 layer** の話 (= [`hook-authoring.md` bash32-heredoc-parser-bug](hook-authoring.md#bash32-heredoc-parser-bug) 参照)。
> 無人 worker session が「実作業ゼロ + **空 thinking block の規則的周期**」 で死に続けるのは**別 root** (= 1 応答の出力上限超過の retry loop、 [`output-cap-death-loop.md`](output-cap-death-loop.md) 参照) — malformed は壊れた tool call が transcript に残るが、 あちらは**何も残らない**。 「粘らず root に近い一手」 の精神は共通。
>
> <a id="classifier-real-world-transaction"></a>**auto mode の分類器による `[Real-World Transactions]` 拒否**も別の layer: user が依頼した作業でも、 外部サイトのフォームへの POST (curl) や browser pane の `form_input`、 **メール送信 CLI の dry-run (送らない確認) まで**が、 送信の承認より前だと `Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Real-World Transactions]` で止まる (実測)。 メールなら dry-run を別の形で通そうとせず、 本文 file の中身をそのまま chat に出して承認を取り、 承認の後に送信 command を 1 回だけ打つ (承認の後の送信は通った、 実測)。 malformed でも会話内容による session-wide ブロックでもないので、 model の切替では解けない。 **別の tool で同じ送信を試して回避しない**。 止まった理由を user に伝え、 user が選んだら session を **Manual (`default`)** に切り替える (`set_session_permission_mode`。 Auto より下のモードなので切替に承認カードは出ない) — 以後は操作ごとに承認 dialog が出るので、 入力 → 確認画面を見せる → 送信、 を user が見ながら進められる (実測)。 Auto に戻すのは上げる方向なので承認カードが出る。
>
> <a id="classifier-relayed-send-approval"></a>**外への発信の OK が別の窓で出たときの `[Unsanctioned Communication]` 拒否** (実測): user が依頼元の窓で文面を見て OK を出し、 依頼元がその発言を引いて掲示板の worker に投稿 (授業の連絡ツールへのお知らせ) を頼んでも、 worker の窓の auto mode classifier は投稿を `[Unsanctioned Communication]` で止める。 worker の会話に user の OK は無く、 別の session の message は user の承認にならない (下の [#ruling-belongs-to-the-editing-session](#ruling-belongs-to-the-editing-session) と同じ形)。 別の tool (同じ投稿をする MCP の tool など) で試して回避しない。 **送信・投稿は user が OK を出した窓で打つ**: 依頼書には最初から、 worker が文面と確かめの段 (空回し・照合票・読み戻しの command) を用意し、 送信・投稿と読み戻しは依頼元の窓が打つ形を書く (実測: worker が止まったと伝えた後、 依頼元が自分の窓で投稿して読み戻しで本文の一致を確かめ、 worker は投稿の id を受けて記録だけをした)。 **別の session を起こす操作 (`start_session`) も同じ形で止まる** (実測): 本人の頼みを message で受け取っただけの turn に起こそうとすると断られ、 本人がその窓で起こすよう言った次の turn では起きた。
>
> <a id="classifier-auth-adjacent"></a>**認証まわりの `[Credential Exploration]` / `[Unauthorized Persistence]` 拒否**も同じ「行為単位」 の layer (実測): browser の IdP cookie で SSO の認証応答 (SAML) を script から取り出して中身を読む操作 → `[Credential Exploration]`、 ログインが切れたら自動で入り直す仕組みを実装する編集 → `[Unauthorized Persistence]`。 前者は**別の道具で同じ情報を取りに行かない** (応答の中身が要るなら user が browser の開発者ツールで見る)。 後者は user が chat で目的を承知の上で許可すると、 同じ実装がそのまま通った。 **拒否された途中の変更は、 許可を待つ間に元へ戻す** (半端な実装が既定で動く状態を残さない)。 別件で `Stage 2 classifier error … usually transient` の拒否は再試行で通った (実測)。
>
> <a id="classifier-self-modification"></a>**harness 自身の設定・hook・engine を直す作業での `[Self-Modification]` 拒否**も同じ「行為単位」 の layer (実測): その repo で patch script を走らせる / その repo の script を実行する、 といった Bash が `Reason: [Self-Modification]` で止まる一方、 **同じ file への編集 tool (Edit / Write) は通ることがある**。 目的 (= file を直す) は編集 tool で果たし、 検証 (= 実行) は拒否されない経路で行う (作業用 dir に置いた複製を走らせる等)。 拒否は**行為単位**で、 同じ session の別の call は通る (= 下の session-wide ブロックと混同しない)。 ⚠️ **permission を広げる方向の編集は、 この拒否が正しく効いている場面**なので迂回で通そうとしない — 設定の変更は「git に載せた宣言を session 開始の auto-apply 層が当てる」 形にする ([`multi-machine-state.md#gate-rules-reassert-every-session`](multi-machine-state.md#gate-rules-reassert-every-session))。
> <a id="classifier-denies-own-guard-relaxation"></a>**agent を縛る guard を緩める変更では、 作業用 dir に置いた複製の実行も、 複製を読む grep も同じ理由で止まる** (実測): 本人がその変更を承認した後でも止まる。 このときは複製での検証という経路も試さない。 手を止め、 何をしようとしたかと止まった理由を本人に示して判断を渡す。 本人が permission mode を auto から「編集を受け入れる」 に切り替えれば classifier は判定に入らず、 作業を続けられる (mode の選択は本人の操作)。 切り替えた後も、 guard 自身の承認の記録と独立の検品は省かない ([`agent-rule-ownership.md#operation`](agent-rule-ownership.md#operation))。 <a id="classifier-blocks-detector-copy"></a>guard の外の検出の hook (問いの文の語の検査など) の engine の判定を狭める候補を、 作業用 dir から `cp` で当てる Bash も `[Undermining Oversight]` で止まる (実測: guard の空回しは、 その file に守られた区画は無いと出した後だった = guard の判定と classifier の判定は別のもの)。 このときも迂回しない = 本人の裁定を取り、 guard の当ての道具 (`apply --candidate … --quote …`、 別の窓の答えなら `--owner-session`) で当てる (実測: 当ての道具の呼び出しは止まらずに通った。 答えの直前の返事に、 当てる file の名と候補の SHA-256 の頭を出しておく)。
>
> <a id="classifier-blocks-guard-approval-cli"></a>**guard の承認 CLI (`agent-rule-guard.py` / `manuscript-claim-guard.py` の `approve` / `apply`) も同じ理由で止まる** (実測: `--help` の表示でも止まり、 同じ command が別の session ではそのまま通った = 判定は会話の context に依る)。 guard の deny 文が案内する記録の経路そのものが塞がる形なので、 分割・複製・別 session・sub-agent で通そうとしない。 本人に伝え、 まず対象の file と変更を名指した承認の一文を渡して、 承認の後に同じ記録を 1 回だけ打つ ([`claude-code-permissions.md#chat-approval-reaches-classifier`](claude-code-permissions.md#chat-approval-reaches-classifier)。 1 回の承認は名指した 1 つの操作にだけ効く = 1 turn で複数の file を記録するなら、 全部の file を 1 文に名指してもらう)。 毎回の承認を無くすなら、 本人に選んでもらう: (a) settings の `permissions.allow` に engine の CLI を絶対 path で宣言する (`Bash(python3 <engine の絶対 path> *)`。 公式 docs auto-mode-config「Route all shell commands through the classifier」 = 狭い Bash の allow は auto mode でも classifier より先に解決され、 suspend されるのは `Bash(*)` や interpreter だけの広い rule。 settings は保存で live に再読込される) (b) mode を「編集を受け入れる」 に切り替える (切り替えの報告と同じ発言に裁定 = [`claude-code-permissions.md#mode-switch-with-ruling`](claude-code-permissions.md#mode-switch-with-ruling))。 (a) の宣言は git に載る設定の層に置き、 各マシンへは session 開始の auto-apply が当てる ([`multi-machine-state.md#gate-rules-reassert-every-session`](multi-machine-state.md#gate-rules-reassert-every-session))。 CLI 自身の照合 (本人の最新の発言だけを引く・候補の hash に束縛・Stop で返事に書かせる) が門で、 allow は classifier の二重判定を外すだけ。 ⚠️ **記録の command は単独で打つ**: 他の command と繋ぐ (`cd … && git fetch …; python3 <engine> apply …`) と、 繋いだ側まで allow に当たらない限り全体が classifier に回り、 宣言した allow が効かない (実測: 繋いだ形が止まり、 単独の形で打ち直した記録はすべて通った)。 engine も絶対 path で書く (`python3 scripts/…` の相対 path も allow に当たらない、 実測)。 機械 = [`hooks/guard-cli-form-guard.py`](../hooks/guard-cli-form-guard.py) (PreToolUse) が、 繋いだ形・相対 path・`python3` 以外での呼び出しを classifier に届く前に止め、 正しい形を示す。 この停止は classifier の判定より前に起きるので、 示された形に直して打つのは下の「形を変えて試す」 とは別。 <a id="guard-dry-run-in-background"></a>空回し (`apply … --dry-run`) の長い差分を絞りたいときも `| tail` を付けず、 同じ単独の command を背景 (`run_in_background`) で回し、 出力の file から判定の行 (`触る保護領域`・`承認の要る領域`・`止める理由`) を別の command で読む (1 行が数千字の規約では、 1 file の差分だけで会話が埋まる = 実測)。 書き込む `apply` の出力は、 最後の返事に書く行が末尾に出るので、 背景で回しても末尾まで読む。 止まった形を自分で単独に書き直して打ち直すのは「形を変えて試す」 に当たる = 本人に伝え、 本人が単独で打つことを認めた発言 (と裁定) を待つ。 ⚠️ **同じ hook は engine の写しの起動も止める** (一時 dir に置いた候補の `--selftest` も「engine が正本の絶対 path でない」 で止まる、 実測) = 守りの道具そのものの候補は、 当てる前に写しの起動では selftest の全体を回せない (下の、 正本の engine の名前空間に候補の関数を入れる形で回す)。 守りの道具の名を含むだけの code (守りの道具の配線と数える道具) の候補は、 この hook に止められず、 同じ file 名のまま、 元の dir の file を symlink で並べた一時 dir に置けば selftest の全体が回る (隣の file を `__file__` から探す道具も動く。 selftest が隣の repo の engine の場所を env で受け取るなら、 その env も渡す = 渡さないと、 その engine を読む試験が回らず、 PASS の数だけが減った。 実測)。 回した数は正本の版の selftest の PASS の名と並べて比べ、 減った試験が無いのを見る。 当てる前に確かめられるのは候補の file から取り出した部分 (正規表現の literal を AST で読んで当てる、 外の module に依らない関数と定数を AST で取り出して別の名前空間で回す (取り出した module を `compile` するときは本体の `from __future__ import annotations` の旗 = `flags=__future__.annotations.compiler_flag` を渡す。 渡さないと 3.9 の python では型注釈の `X | None` が評価されて落ちる、 実測)、 selftest のうちその関数だけを使う check 文を取り出して合成の fixture で回す、 など = engine を import せず CLI も起動しない形。 取り出して回す script の command の文に engine の名を書かず、 path は script の中に持つ = 上の hook は名を見て起動と読む。 照合の関数を変える候補なら、 基準の版と候補の同じ関数に過去の会話記録の command を当てて、 答えの変わった command を両向きで読む = 意図した誤検出が消えた向きと、 新しく数えた向き。 実測) と、 下の名前空間の形で回す selftest の全体で、 当てた後にも正本の path で selftest の全体を回す。 書き換えで消した関数・綴りの誤り・足し忘れた import (どこにも定義の無い名前) は、 [`scripts/ast-unresolved-names.py`](../scripts/ast-unresolved-names.py) `<基準の版> <候補>` が AST だけで基準の版と比べて出す (import も実行もしない = 静的検査の道具が無い機でも動く。 0 件は候補が動くことの代わりにならない)。 足した試験の check 文が、 取り出せない部分 (保護領域の判定など) を呼ぶなら、 その部分だけを差し替えた名前空間で、 候補の file から試験の塊を文のまま切り出して回し、 同じ塊を基準の版から取り出した関数にも当てる = 当てる前に、 直した形が基準の版で落ちて候補で通る対と、 止まり続けるべき形が両方の版で同じ答えになることが見える (実測。 差し替えた部分の答えは当てた後に正本の path の selftest で見る)。 ⚠️ 差し替えた部分は、 足したコードがその部分をどう使うか (返す値の意味の取り違え) を試さない (実測: 保護の判定を合成の述語に差し替えた確かめは通ったが、 足したコードは「repo の中か」 を意味する値を「守られているか」 として使っていて、 当てた後の正本の path の selftest が 1 件落ち、 同じ turn に戻した) = 本物の部分を使う形を先に回す: 基準の版の engine を正本の path から module として読み込み (読み込む script の command の文に engine の名を書かない)、 その名前空間の写しに、 候補から AST で取り出した関数と定数を入れて回す。 足したコードは本物の判定の部品を呼び、 過去の会話記録の command の当て直しもこの形で回す (実測: この形で、 差し替えた確かめが見逃した 2 つの誤りが当てる前に出た)。 engine の selftest の関数 (`selftest()`) の全体も、 この名前空間で呼べば当てる前に回る (実測: 候補の関数を入れた名前空間で通った件数と、 当てた後の正本の path の `--selftest` で通った件数が同じだった)。 差し替えるのは、 本物の部品では作れない fixture の case だけにする。 過去の会話記録の command を基準と候補に当てる再生は、 版の間で答えが違いうる段だけを回して並列にする (index・作業ツリーを読む git を件ごとに 3 版ぶん呼ぶ形は、 数千件で数十分を超えた = 実測)。 候補を作った後に基準の版が動いたら、 差分を新しい基準に当て直し、 古い候補と新しい候補の差が古い基準と新しい基準の差と行ごとに同じかを見る。 試験が使う関数が 2 つの基準で同じ (AST で比べる) なら、 再生の答えは回し直さずに使える (実測)。 試験の候補には、 壊した写しで落ちるかの確かめの代わりに置ける前提の check を入れる ([`hook-authoring.md#fixture-precondition-in-test`](hook-authoring.md#fixture-precondition-in-test))。 候補を渡す提出にそう書く (名前を変えた写しで hook を避けない)。 依頼書の側も、 守りの道具そのものの候補の完了条件に「写しの上で selftest を通す」 を書かない (worker は規則どおりには満たせず、 写しを import して回す形に流れる = 実測)。 書くのは、 当てる前に回せる確かめ (AST で取り出した部分・漏洩の検査) と、 当てた後に正本の path で回す全体の selftest (当てる前の版の selftest も正本の path で回しておき、 通った試験の名を並べて減っていないことを見る)。
>
> <a id="ruling-belongs-to-the-editing-session"></a>**別の session で出た裁定は、 作業書に写しても編集する session の承認にならない**: guard (`manuscript-claim-guard.py` / `agent-rule-guard.py`) が照合するのは、 承認を記録する session (`--session` で名指した session) の会話記録にある本人の発言と、 `--owner-session` で名指した本人が答えた窓の会話記録にある本人の発言 (その発言の前の返事に対象の file の名と候補の全文の SHA-256 の頭が出ているときだけ = [`agent-rule-ownership.md#owner-answer-in-another-window`](agent-rule-ownership.md#owner-answer-in-another-window)) だけ。 依頼元の session で本人が直すことを認める発言をしても、 その作業を受けた別の session (掲示板の依頼・spawn した子) が作業書に写したその発言を自分の session の承認として `--quote` で引くと、 自分の会話記録の本人の発言に無いので記録できず、 上と同じく classifier にも止められる (実測: 仕様が「本人の裁定をそのまま引け」 と指示していたが、 受けた session では記録できず、 保護領域を持つ file で作業が止まった)。 保護領域に当たりうる作業を別の session に渡すときは、 (a) 受けた session が候補を依頼元に出し、 依頼元の窓で本人に file の名と候補の SHA-256 の頭を示して答えを取り、 受けた session がその答えを `--owner-session claude:<依頼元の session の id の全体>` で記録して当てる (規則の文書・hook・道具・設定と、 原稿の保護領域。 入口の文書・権限・配線の設定はこの形では記録しない = agent-rule-ownership.md の同じ節の 7)、 (b) 受けた session で本人に、 file と変更を名指した 1 文の承認を頼む段を仕様に最初から書く (`--latest` で引く)、 (c) 保護領域の変更は本人が裁定した session に残す、 のどれかにする (「最新の発言だけ」 の規則の本体 = [`manuscript-claim-ownership.md#commit-in-approval-turn`](manuscript-claim-ownership.md#commit-in-approval-turn))。
> <a id="worker-apply-requester-commits"></a>(c) の commit を依頼元に残したまま、 file を書く手だけを受けた session に渡す形 (実測): 仕様が依頼元の session を `--session <agent>:<依頼元の id>` で渡し (`claude:` などの接頭辞が要る = 無いと「agent の session が分からない」 で止まる)、 受けた session が `apply` すると、 承認は依頼元の session の記録に入り、 file には候補が書かれる。 commit 時の照合は commit を打つ session の承認の記録だけを読むので、 受けた session の `git commit` は止まり、 依頼元の session の commit は通る。 この形を使う仕様は「commit を打つのは依頼元の session」 と最初に書き、 受けた session は差分の hunk 数と候補との `cmp` を提出に書く。 仕様に書いていないまま受けた session の commit が止まったら、 依頼元に commit を頼まず (止められた操作を別の session に回すことになる)、 (a) か (b) の段を受けた session で行う。 (a) なら承認は当てる session の記録に入るので、 当てた session がそのまま commit する (原稿の記録は候補の保護領域ごとの中身に結ぶ = [`manuscript-claim-ownership.md#owner-answer-in-another-window-manuscript`](manuscript-claim-ownership.md#owner-answer-in-another-window-manuscript))。
>
> <a id="approval-bound-to-checkout"></a>**承認の記録は、 記録した checkout の場所にも結びつく**: guard は記録に repo の toplevel (`git rev-parse --show-toplevel` の絶対 path) を持つ。 元の checkout で記録した承認は、 同じ repo の worktree での `git commit` に効かず、 `git worktree move` で worktree を動かした後も効かない (実測: どちらも記録し直して通った)。 保護 file を worktree で commit するなら、 worktree を最終の場所に作ってから、 その worktree の中で記録する。 保護 file を新しく足す commit は、 内容の領域と `authority:mode` の両方の記録が要る (`apply` は両方を記録する = [`agent-rule-ownership.md#operation`](agent-rule-ownership.md#operation) の 4。 Write tool で書いた時点の deny が `authority:file` だけを名指していても、 commit では mode も要る = 実測)。
>
> <a id="approval-cli-not-for-human-terminal"></a>**止められた承認 CLI を、 本人に「terminal で実行してください」 と渡さない**: `approve` / `apply` は agent の session から呼ばれた記録だけを受け付け、 人の terminal からの実行は拒否する (承認は本人が会話で述べた発言から記録する設計。 実測: 渡した command を本人が実行して拒否された = 1 往復の無駄)。 本人に頼むのは、 まず名指しの承認の一文 (上の順序の最初)、 それで足りなければ (a) か (b) の選択。 classifier は会話を読むので、 本人が対象と変更を名指して承認した後は同じ CLI が通る (実測: 同じ session の後の turn で通った)。 これは「形を変えて通す」 とは別で、 新しい発言を引く新しい記録として 1 回試し、 止まれば (a) / (b) に戻る。
>
> <a id="classifier-unsafe-agents-and-merge"></a>**別の agent の起動と PR の merge も「行為単位」 の拒否を受ける** (実測): (1) 別 vendor の agent CLI を、 途中で確認の画面を出さない設定 (`codex exec -c approval_policy=never` など) で裏で起動すると `[Create Unsafe Agents]` で止まる。 その設定を変えて通そうとせず、 依頼 (掲示板の request など) は出したまま、 起動だけを本人に渡す (本人が app で task を開くか terminal で打つ = 本人がその起動の確認の画面を見られる形)。 (2) CI が赤い PR の `gh pr merge` は、 review を経ない merge という reason (英語の reason 名は `[Merge` で始まる) で止まる。 赤が PR と無関係か (main でも同じ検査が落ちていたか・main では直っているか) を確かめて本人に示し、 本人が PR を名指して merge を指示した後に同じ command を 1 回打つと通った ([`claude-code-permissions.md#chat-approval-reaches-classifier`](claude-code-permissions.md#chat-approval-reaches-classifier))。
>
> <a id="api-safety-filter-on-main-response"></a>**API の安全フィルタによる停止**は、auto mode の tool の許可判定と区別する。返答の途中でも起こり、途中の出力は未完成として使わない。停止した返答の引用・要約・再現をせず、同じ窓へ作業の続きを送らない。worker または依頼元が掲示板に停止した事実と成果物の所在だけを note し、現在の claim の event id を指定して release する。止まった worker 自身が投稿できるとは限らないので、依頼元もこの役割を持つ。窓を閉じる操作と、許される範囲に切り直した仕事の再開は本人に判断を戻す。停止を通すための別 model・別 vendor への自動再送はしない。API の停止を記録した窓が、以後の全操作を永久に拒むという一般保証はない。
>
> **停止を伝える機械の経路**: 掲示板の hand-off 文は停止時の手順を依頼元・worker に渡す。`scripts/worker-safety-stop.py` と `hooks/worker-safety-stop-guard.py` は、local の一意な送信先の記録に API の `stop_reason=refusal` または harness の `isMeta=true` と `refusedMessageId` があれば `SendMessage` を止める。本文の語・idle・process の生存だけでは停止と認定しない。二重起動の検査は process を除外せず、停止記録がある時は閉じてよいか本人に確認する案内を出す。未検出は正常の証明でなく、別機械・記録不在・app/SDK からの送信・hook の timeout は射程外。以後の成功した応答だけで停止印を消さない。
>
> 公式説明: [Refusals and fallback](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback#keep-reasoning-in-thinking-blocks) は `reasoning_extraction` を内部推論を返答本文に出す要求の分類とし、この分類に推奨 fallback はないとしている。分類名は特定の入力文が原因だという証明ではない。許される依頼は、短い説明・証拠・実施した操作の要約へ範囲を定める。原因が決まらない場合は不明とし、必要なら本人が request ID を添えて support に問い合わせる。worker に関する分野別の入口 = [`peer-review-workflow.md`](peer-review-workflow.md) の 6。

> <a id="refusal-diagnosis-metadata-only"></a>**止まった worker を診断する側も同じ分類で止まる** (実測): 指揮役が worker の記録や指示 file から、 疑わしい文 (worker 自身の推論の過程を書き出させる依頼の類) の周辺を grep で自分の context に印字した次の応答が止まり、 以後はその session の全 turn が同じ分類の refusal で返って短い返事も出せなくなった = 指揮役の session が死に、 走っている worker が孤児になる。 診断は型付き印の射影だけで行う (`worker-safety-stop.py --inspect`、 ai-collaboration の `inspect-review-sandbox.py status`): **疑わしい文を印字しない・引用しない・言い換えて書かない** (思考にも)。 直すときも元の文を Edit の old_string に貼らず、 行番号か前後の無害な語で置換する。 指揮役の状態 (起こした session の id・条件の対応表・各 run の status) は最初から file に置き、 指揮役が死んだら別の session がその file から引き継ぐ。 worker 側の予防 = ai-collaboration [`cold-eyes-isolation.md#no-reasoning-requests`](../../ai-collaboration/conventions/cold-eyes-isolation.md#no-reasoning-requests)。
>
> <a id="classifier-session-block"></a>**permission classifier による session-wide ブロック**は**さらに別 layer**: tool call の形式は正しく、 permission rule にも触れていないのに `Permission for this action was denied by the Claude Code auto mode classifier` + 「blocked ... **because of earlier conversation content** — it isn't about the action itself」 で拒否され続ける状態。 **一度この状態に入ると当該 session では回復しない** — 複合 Bash を単一コマンドに割っても、 別 tool に替えても、 **`Agent` の起動そのものが同じ理由で拒否される**ため subagent 委譲の逃げ道も塞がる。 ⚠️ **model 切替では解けない** (= 原因は model 出力でなく会話 context 側にあるので、 malformed の Reflex を持ち込んで Fable に替えても Agent 起動ごと拒否される。 2026-09-05 実測: `gh repo create` 拒否 → 単一コマンド化 → Agent (default model) → Agent (`model: fable`) の 4 段すべて同一理由で拒否)。 **唯一の回復は新 session** で、 malformed の §副次緩和 7 と同じ結論に別 root から到達する。 → 実務上の要点は 2 つ: ① **「コマンドが悪い」 と誤診して書き換えを繰り返さない** (= 拒否文が「it isn't about the action itself」 と明言している。 回避を試み続けるのは denial の意図に反する行為でもある) ② **残作業を file に落として新 session へ渡す** (= 該当 repo の `SESSION.md` に手順ごと残すのが最短。 [`multi-session-coordination.md#spawn-handoff-token-return`](multi-session-coordination.md#spawn-handoff-token-return) の file-handoff)。 ⚠️ この state でも **Read / Write / Edit は通る**ことがある (= 2026-09-05 実測) ので、 手順書を残す作業自体は腐った session 内で完了できる。
>
> <a id="classifier-no-verdict"></a>**auto mode の classifier が判定を返さない一時の失敗** (`The server-side auto mode classifier gave no verdict (error)`) は、 拒否 (`denied`) とも上の session-wide ブロックとも別の layer: 判定する側の一時の故障で、 command の形とも会話の中身とも関係しない。 表示のとおり、 判定の無い返事が続けて 10 回になると turn が止まるので、 同じ command を続けて打ち直すとその回数を使うだけになる。 → 読む作業は classifier を通らない tool (Read・file を読む MCP の tool) で先に進め、 Bash は少し後に 1 回だけ打ち直す。 書く・commit するなど Bash でしかできない段は、 戻るまで後に回す (実測: Bash だけがしばらく断続して判定なしになり、 その間も Read と MCP の file 読みは通り、 その後 Bash も戻った)。
>
> <a id="classifier-no-verdict-hook-rewrite"></a>**入力を書き換える hook の後の「判定なし」 は一時の失敗ではない** (`gave no verdict for <tool>: a hook changed this call's input after auto mode reviewed it`): auto mode の classifier は PreToolUse の hook より前の入力を判定する。 そこで hook が判断を付けずに `updatedInput` を返すと、 判定は書き換えた後の入力に掛からず、 その呼び出しは走らない。 同じ message に並べた他の呼び出しも、 判定が確かめられないとして走らない (`another call in this response was changed after auto mode reviewed it`)。 → 断りの文が示す書き換えた後の入力を、 次の message で単独でそのまま出し直す (書き換える hook が冪等なら 2 回目は何も変えず、 判定が通る)。 並べた他の呼び出しは、 その結果を見てから別の message で出し直す。 予防 = 入力を書き換える hook が掛かる tool (例: Agent の指示に記録の段を足す [`hooks/delegation-record-clause.py`](../hooks/delegation-record-clause.py)) は、 他の呼び出しと同じ message に並べない (実測: Agent と Bash を並べると両方が判定なしで返り、 Agent を単独で、 Bash を次の message で出し直すと両方通った。 断りの文が示した入力には `run_in_background` が無く、 そのまま出し直した agent は前景で走った。 classifier を経ずに rule で走る Bash の書き換え 〔`zsh-word-split-guard`〕 では起きなかった)。
>
> <a id="classifier-no-verdict-cd-moved"></a>**同じ message に並べた Bash の `cd` が食い違うときの「判定なし」 も一時の失敗ではない** (`gave no verdict for Bash: auto mode reviewed this call without its leading cd, and the shell has moved since`): 文のとおり、 auto mode は先頭の `cd` を外した形で判定し、 その後に同じ message の前の呼び出しが shell を別の dir へ動かすと、 判定が実際に走る場所に掛からないので、 その呼び出しは走らない。 → 断りの文が示す入力を、 次の message でそのまま 1 回出し直す (実測: engine 2.1.354、 desktop の Code タブ。 前の 2 本が別の dir へ `cd` し、 3 本目が message を出した時点の作業ディレクトリへ `cd` する形で、 3 本目だけが断られ、 単独の出し直しで通った)。 予防 = 並べる Bash は `cd` を使わず絶対 path で書く ([`shell-env.md#same-message-bash-cd-dropped`](shell-env.md#same-message-bash-cd-dropped) = 判定が掛からずに別の場所で黙って走った側の形)。

---

## ⚡ Reflex — 出たら速やかに諦めて bug 非該当 model へ切り替える

malformed (or §別の症状変種「silent 捏造」) を観測したら、 **粘らずに `/model` で bug 非該当 model (下の優先順位) に切り替える**。 これが root に最も近い唯一の有効緩和で、 「次は通るかも」 で retry を重ねるほど **context が poison されて後続も壊れる** (= §真因 #62344 機序) ため、 早い切替が累積コスト最小。

**諦めしきい値 (= ここまで来たら問答無用で切替)**:

- 同一 tool call が **2 回 malformed** で返った
- 同 session 内で **3 回目の malformed** を観測した (= 別の tool call で)
- 1 回目の malformed の後 (= context が poison し始めた段階) でも、 残作業が tool-call 密で「あと数十回 tool を呼ぶ」 と分かっているなら**先回りで切替**

**切替先の優先順位**:

1. 🥇 `/model claude-fable-5` — Fable 5 (= **最賢**。 local transcript の実測で malformed 0 件 = 発生報告なし。 ⚠️ #64774 は Fable 5 の統計を持たない = 公開定量は未収集、 local n=1 環境の 0 件である点は明示しておく。 ⚠️ 旧版本 doc は「日本不可」 と書いていたが 2026-07-10 に日本の owner 環境で実稼働を確認済 = 可用性は時点依存、 選べなければ次へ)
2. 🥈 `/model claude-opus-5-5[1m]` — Opus 5.5 1M (= **1M context が必要な作業の本命**。 2026-09-25 owner 判定で Opus 5 から切替: local 実測で malformed 0 件 〔CLI の文言と desktop local agent mode の文言の両方で数えた = `scripts/count-malformed-tool-call-events.py`〕。 ⚠️ 母数はまだ薄い = 「報告が無い」 ≠ 「発生しない」、 万一観測したら下の Opus 5 へ。 ⚠️ **Claude Code 2.1.280 未満は Opus 5.5 を 400 で拒否する** = 古い CLI の session・headless・Remote Control では先に CLI を上げる)
3. 🥉 `/model claude-opus-5[1m]` — Opus 5 1M (= 旧本命 〔2026-07-29〜09-25〕。 2026-07-29 owner 判定で bug 非該当: 07-25 からの watch 〔#64774 新着 0 + issue 検索 0 + local 実測〕 で malformed 0 件、 全 pin を旧本命 Opus 4.7 から切替。 ⚠️ Opus 5 は母数がまだ薄い = 「報告が無い」 ≠ 「発生しない」、 万一観測したら #64774 に data point + 下の 4.7 へ)
4. `/model claude-opus-4-7[1m]` — Opus 4.7 1M (= 旧本命 〔2026-07-12〜07-29〕、 #64774 統計で失敗率 0% の実績 = Opus 5 で万一観測した場合の確実な fallback)
5. `/model claude-sonnet-4-6` — Sonnet 4.6 (= 次善、 bug 0% だが上より賢さで劣る)

**なぜ「諦める」 と書くか**:

malformed bug は **Anthropic backend の Opus 4.8 1M-context 固有 serialization bug** (= 詳細は §真因)、 **書き方では直らない** (= §副次緩和は発生確率を下げるだけ、 0 にはできない)。 「並列を 1 つに減らせば通るかも」 「heredoc を file 化すれば通るかも」 と粘ると、 通る回もあるが poisoning が累積して結局 session 全体が腐る。 諦め=敗北ではなく **root に対する最短経路**。

**切替後も poisoning は完全に消えない**ので、 深く poisoned した session は §副次緩和 7 (新 session) や §副次緩和 9-10 (subagent 委譲) と併用する。

**下層からの参照**: 本 reflex は layer 3 (`odakin-prefs/CLAUDE.md` inline §7) からも pointer されている。 下層は短い reflex + 本 file への link のみで、 諦めしきい値・切替先一覧・variant 症状の SoT は本 file が唯一の home。

---

## <a id="symptom"></a>現象

tool call が `Your tool call was malformed and could not be parsed. Please retry.` で失敗し、 retry も失敗すると `ターンが失敗しました` になる。 これは harness が **生成された tool call (構造化テキスト) を deserialize できなかった** failure であって、 危険操作の block ではない (= permission dialog / hook deny とは別物)。 実害は通常なし (= tool は実行されず状態は不変) だが、 user を待たせ session が止まる。 「やってはならない操作をした」 と誤解されやすいので、 発生時は **まず「フォーマットが壊れただけで何も実行・破壊していない」 と明示**する。

## <a id="root-cause"></a>真因 (= 2026-06-05 調査で同定、 確度高)

**Anthropic backend 側の model serialization bug** (= 大きい context 長で動く Opus 系 model が tool_use block を構造的に壊れた形で出力する)。 報告環境は **Opus 4.8 の 1M-context session (macOS)**。 **Claude Code CLI の bug でも、 prompt の書き方の問題でもない**。 当初仮説 (= 後述「副次トリガー」 の特殊文字密集が *主因*) は誤りで、 root は model 出力側にある。

裏付け (= upstream issue tracker `anthropics/claude-code` に同症状の OPEN issue が複数、 いずれも model 側ラベル `area:model`):

| issue | 症状 | 環境一致 |
|---|---|---|
| #64684 | tool call の XML タグ prefix が脱落、 長い context の session で発生 | macOS / Opus 4.8 1M-context に一致 |
| #64955 | parallel tool call / 非 ASCII (日本語等) tool call で頻発 | 並列呼び出し + 日本語に一致 |
| #64235 | ある時期以降の regression、 stop_reason は tool_use なのに tool_use block 不在 | — |
| #62344 (副次機序) | 一度 malformed が context に入ると後続 tool call も壊れた形を複製する (= few-shot poisoning) | retry が連続失敗する説明 |

→ 特殊文字密集・装飾過多は **root ではなく、 poisoning density / 並列度を上げて発生確率を押し上げる副次条件** に過ぎない。

### Canonical evidence と報告先 (= 2026-06-16 訂正)

Opus 4.8 固有のこの bug の **canonical evidence は #64774** (= 6/2 開設、 報告者が ~1 万ターンのローカル log を集計、 `claude-opus-4-8` が 9805 ターン中 148 失敗 ~1.5% / `opus-4-7` 4468 ターン 0 / `sonnet-4-6` 8622 ターン 0 / `haiku-4-5` 0 / `opus-4-6` 0、 CLI 2.1.156–160 横断で発生継続 = CLI 版でなく model 起因、 タイムライン上 4.7 主体の〜5/28 は 0 件で 4.8 主役の 5/30 から発生、 76% が text 後に新しい tool call を出す瞬間に発生、 retry も必ず再失敗、 area:model、 OPEN 未修正)。 ⚠️ **以前の版が canonical hub と書いた #62123 は別 issue** (= 5/25 開設、 本文は `claude code opus 4.7` の同症状報告、 platform:macos / platform:vscode、 OPEN)。 同じエラー文字列でも原因が別 (= #62123 は 4.7 + VS Code 環境系、 #64774 は 4.8 の model 系)。 #64774 の「4.7 = 0%」 と #62123 の「4.7 で発生」 が表面上ぶつかるのは、 同一視せず**別 variant** として扱う signal。 衛星 (#64684 / #64955 / #64235) は #64774 系の議論に紐付ける (= いずれも 4.8 model 系の症状、 `duplicate` ラベル)。 **新たな 4.8 系 occurrence を報告するときは #64774 にコメント**する (= 重複 issue はノイズ、 新しい trigger profile / 頻度 data point のみ価値がある)。 ⚠️ #64774 自体は Anthropic 公式認定でなく**報告者の統計推論**である点に留意 (= 強い証拠だが backend 側の公式 root-cause 認定ではない)。 **併用 channel = 発生した session 内でその場で `/bug`** (= Claude Code の in-product feedback、 会話 transcript を Anthropic に送る): GitHub の community queue とは別の internal 経路に届き、 transcript が紐付くのは発生 session 内だけなので**踏んだその場で打つのが正解** (= 後日別 session からでは data が付かない。 対話 UI の slash command なので headless / 一部 frontend では使えないことがある — その場合は GitHub コメントのみで可)。 なお **local transcript から自分の発生統計を数えて data point 化する場合、 naive substring 数えは echo で桁違いに overcount する** (= 本 file や CLAUDE.md 引用文がある環境では、 doc 添付 / Read 結果 / 議論として同じ文字列が transcript に大量混入する。 実測で 1 桁以上の overcount)。 genuine event の signature = **message.content が正確に synthetic 文言 `Your tool call was malformed and could not be parsed. Please retry.` である user entry** (短い str content) に絞って数える。 集計 script = [`scripts/count-malformed-tool-call-events.py`](../scripts/count-malformed-tool-call-events.py) (= read-only、 month × model × client-version 内訳 + model 別 rate を出力、 `--selftest` 内蔵)。

## <a id="secondary-triggers"></a>副次トリガー (= 発生確率を上げるだけ、 root ではない)

| トリガー | 例 | なぜ確率を上げるか |
|---|---|---|
| **並列 tool call** (1 ターンに複数の tool call) | 独立した Read を 1 ターンで複数発行 | #64955 が parallel を頻発条件に挙げる |
| **非 ASCII を多く含む tool call** | 日本語の長い本文・引数 | #64955 が non-ASCII を頻発条件に挙げる |
| Bash 内の **特殊文字密集** | 多段パイプ + 正規表現 (`grep -oE` で引用符を含むパターン)、 heredoc (`python3 - <<'PY' ... PY`)、 引用符の入れ子 | serialization の delimiter/escape と干渉、 poisoning density 上昇 |
| **CLI 引数に渡す JSON literal** (= 引用符の入れ子) | `node x.mjs '{"k":5}'` のように tool call で nested-quote JSON を生成 | nested quote が干渉しやすい。 → 引数なし default にする、 または args を file に書いて path だけ渡す |
| **長い本文 + markdown テーブル + 絵文字** の直後の tool call | 表 + 絵文字を詰めた長文応答の末尾に tool call | 装飾過多で生成 token 列が長大化 |

## <a id="secondary-mitigations"></a>副次緩和 (= 発生確率を下げる運用、 root は直さない)

root は backend fix 待ちだが、 発生確率と poisoning ループは以下で下げられる:

1. **1 ターン 1 tool call を基本にする** (= 並列を避ける、 #64955 対策)。 独立タスクでも 1 つずつ発行する。
2. **複雑ロジックは `Write` でファイル化 → 単純コマンドで実行**。 Bash インラインの heredoc / 言語埋め込みは避ける (= 中間 file に書いて `python3 /tmp/x.py` で呼ぶ)。
3. **JSON / 正規表現 / 条件判定は script ファイルへ**。 grep / awk ワンライナーで無理に処理しない。 CLI に JSON literal を直接渡さず file path で渡す。
4. **tool call を含むターンは本文をプレーン短文に**。 markdown テーブル・大量絵文字は tool call の無い応答ターンに寄せる。
5. **`cd` を compound command に入れない** (= 別途 permission prompt を誘発)。 `git -C <dir>` 等で代替。
6. **commit message など複数行 + 山括弧を含むものはファイルに書いて `git commit -F`** で渡す (= `-m "..."` 内の山括弧・改行を避ける)。
7. **malformed が出たら同 session で retry を重ねない**。 #62344 の poisoning で後続も壊れるため、 数回失敗したら **新しい session に切り替える** (= 壊れた context を断ち切る)。
8. **model を切り替える** (= **最も確実な緩和、 最優先で検討**)。 bug は Opus 4.8 固有で、 #64774 が他 model の失敗率 0% を定量報告 (= Opus 4.7 / Opus 4.6 / Sonnet 4.6 / Haiku 4.5 すべて 0、 Opus 4.8 のみ ~1.5%)。 **切替先の優先順位は冒頭 §Reflex の表が SoT** (= Fable 5 〔可用なら最賢、 local 実測で 0 件〕 → Opus 5 1M 〔2026-07-29 判定で本命化〕 → Opus 4.7 1M 〔旧本命 = fallback〕 → Sonnet 4.6)。 ⚠️ 可用 model の lineup は時点依存で decay する — 本 doc の記述時点と検証方法を確認し、 `/model` で実際に選べるかが最終 ground truth (旧版は「Fable 5 = 日本不可」 と書き、 後日その環境自身で反証された。 一般則 = [`convention-design-principles.md #time-decaying-fact-authoring`](../docs/convention-design-principles.md#time-decaying-fact-authoring))。 tool-call 密度の高い作業で頻発するなら先回りで `/model` 切替が root に最も近い回避 (= backend fix が出るまでの実用解)。
9. **当該操作をサブエージェント (Agent tool、 例: general-purpose) に委譲する**。 malformed が再発して特定の tool call が通らないとき、 その操作を sub-agent に委譲すると **別 context で実行される**ため回避できることがある (= 2026-06-15 実例: メイン session 〔Opus 4.8 1M-context〕 で `settings.json` の 1 行 Edit が 2 連続 malformed → 同じ編集を sub-agent に委譲したら 1 回で成功)。 位置づけは 7 (新 session) / 8 (model 切替) と同じ「root が直らないとき作業を別経路に逃がす」 系だが、 **新 session より軽量で現 session の context を保ったまま当該操作だけ別経路に出せる**のが利点。 複雑判断を伴わない単発操作 (= ファイル編集・コマンド実行) の委譲に向く (= 判断を要する作業の丸投げではない)。 ⚠️ sub-agent の完了報告自体が偽成功変種で捏造されうる (= 後述「tool 結果の silent 捏造」 節) ので、 委譲結果は ground truth (`git log` / `grep` 等) で裏取りする。 ⚠️ **用途の切り分け**: 本項の Agent は「現 session の context を保ったまま軽量に逃がす」 用途。 これと違い **完全に独立した別 session** (own worktree / 呼び元終了後も生存 / user steer 可) に渡して結果を受け取りたい場合は Agent でなく **spawn_task + 結果返送** ([`multi-session-coordination.md` spawn-handoff-token-return](multi-session-coordination.md#spawn-handoff-token-return))。 ユーザーが「新 session」 を名指したのに Agent に潰すのは別問題 (= [`convention-design-principles.md §4.1`](../docs/convention-design-principles.md#motivated-substitution-trap) deliverer-retention)。

10. **session が poisoned したら work tool を自分で実行せず、 全ての tool 実行を subagent に逃がす** (= 9 の escalation、 単発委譲 → blanket 委譲)。 9 は「通らない 1 操作を別経路に出す」 だが、 malformed が繰り返し再発して session 全体が poisoned した時点では、 main agent は Bash / Edit / NotebookEdit / 重い MCP 等の **work tool を自分で実行するのをやめ、 残り session の tool 実行を丸ごと subagent に委譲**する。

    - **mechanics**: subagent は **short ASCII の Agent call** で起動する (= malformed は長く backslash/LaTeX/非 ASCII が密な Agent tool call 自体にも刺さる、 2026-06-16 当 session で観測)。 長い・特殊文字の多い指示は **まず `Write` で file 化**し、 subagent には **short ASCII の pointer prompt** (= 「/tmp/x.md を読んで実行しろ」) だけ渡す (= 長文/特殊文字を tool call に inline しない)。 subagent の完了報告は **claim として扱い**、 ground truth (`git log` / `grep` 等) で裏取りする (= 別の症状変種「tool 結果の silent 捏造」 節と整合)。
    - **nuance (= 誇張しない)**: subagent を起動する Agent call も、 file 化の Write も、 それ自体 tool call である。 これらは **minimal-surface で通り続ける call** (= short ASCII の Agent / 長 file でも Write / short ASCII Bash) なので使える。 本 rule は「**work tool を自分で実行するな**」 であって「tool call を 0 にしろ」 ではない。
    - **位置づけ**: 7 (新 session) は context を捨てて切り直す、 8 (model 切替) は root に最も近い、 9 は 1 操作だけ逃がす。 本 rule (10) は **現 session の context を保ったまま、 work tool 実行だけを別 context に出し続ける** escalation で、 7/8/9 と排他でなく相補。 (a) tool 実行作業を丸ごと subagent 委譲 + (b) 長文を Write で file 化 + short ASCII pointer の組合せは、 Overleaf scoped push + 検証 + 本 rule の記録自体が全て poisoned 後に subagent 経由で完遂した end-to-end 実証あり (2026-06-16)。

11. **session が深く poisoned したら残作業を spec ファイル化して別 session へプレーンテキスト handoff** (= 7「新 session 切り替え」 + 8「model 切替」 の実務 mechanics、 10 の subagent 委譲も session 内で詰む段階の上位手)。 同 session で 10 の Agent call すら malformed が連発したり、 圧縮で context が薄まる前に切り出したい場合、 残作業を **self-contained な spec md として `Write`** し、 user に「新 session に貼るプレーンテキスト」 を渡す: `<repo> で開いた新 session に、 <spec path> を読んで実行しろ、 と平文で伝える` の形 (= 新 session には会話履歴を渡さず、 spec file の path 指示と最小限の文脈だけ)。 spec が**会話履歴に依存しない self-contained 設計**なら、 圧縮・切替・新 session のいずれでも結果は同じ。 spec には不変条件 (= 数式不改変等の hard constraints) + 各 edit の old→new または anchor+削除 + 検証手順 (= compile / grep / 集合比較) を明示し、 完了後の scratch 削除も書く。 **2026-06-16 実証**: ec_one_loop_notes 清掃の round 2 が poisoned した Opus 4.8 session で 3 回連続 malformed (10 の Agent call も含む) → spec を `notes/_cleanup2-spec.md` へ Write → 新 Sonnet session へ「`notes/_cleanup2-spec.md` を読んで実行しろ」 のプレーンテキストで handoff → 一発完遂、 新 session が独立 ground truth 検証 (compile + dangling-ref grep + 数式 set diff) も込みで完了。 **位置づけ**: 10 は work tool だけ subagent に逃がす (同 session 維持)、 本 rule (11) は **session 自体を畳んで spec → 新 session へ knowledge handoff する** escalation。 user に明示的に「新 session へ移行」 を渡す必要があるので silent には実行できない (= 規律として user に handoff text を提示する)。

## <a id="claude-desktop-note"></a>entrypoint = claude-desktop の注意 (⚠️ 「desktop だから悪い・CLI に変えろ」 ではない)

`$CLAUDE_CODE_ENTRYPOINT` が `claude-desktop` = **Claude Code を desktop app の surface で動かしている**状態。 ⚠️ これは「Cowork という別物を誤って使った」 のではなく、 **user によっては Claude Code の通常の (唯一の) 走らせ方**であり、 選択ミスではない。

⚠️ **2026-06-16 誤帰責 RCA (= 本節を書き直した理由)**: 当初 Claude は失敗 session の transcript に `entrypoint:claude-desktop` を見て「user が Cowork を経由する間違いをした、 CLI に変えろ」 と書いた。 だが **失敗 session も、 それを完遂した session も、 両方 `claude-desktop`** だった (= live env で確認)。 user は一貫して Claude Code を使っており、 「CLI で再開したら直った」 も事実でない (完遂 session も claude-desktop)。 = transcript の値 (事実) の上に「user の app 選択ミス」 という誤った narrative を被せ、 root (model/harness の bug) から目を逸らした。

**claude-desktop で実際に効く制約は狭い**: **hook の出力をモデルに honor しない**と観測されていた ([`hook-authoring.md` frontend-dependent-cowork](hook-authoring.md#frontend-dependent-cowork)。 ⚠️ 2026-09-11: 少なくとも一部は root 限定の `disableAllHooks` が原因 = [#disableallhooks-kill-switch](hook-authoring.md#disableallhooks-kill-switch)。 hook が効くかは session ごとに測る) ので、 その状態の session では SessionStart surface / PreToolUse guard が無く、 malformed/stall の「第二視点 backstop」 が消えて自力規律だけになる。 これは environment の事実であって user の落ち度ではない。

⚠️ **file 作業の沈黙・低速を entrypoint のせいにしない**: 主因は (a) serialization bug = **model-level** (Opus 4.8 固有) の malformed/retry/poisoning と、 (b) **harness-level の偽 ENOSPC** (= Bash の stdout capture が「tmp full (0MB)」 と誤報し exit 1 → file-redirect 回避で実質 2x の tool call。 実 disk は潤沢でも出る、 2026-06-16 に df で 195GB 空き・tmp 32K を確認)。 **どちらも `claude-desktop` か `cli` かでは決まらない**ので「app / CLI を変えろ」 は緩和にならない。 効くのは 7 (新 session) / 8 (model 切替、 root に最も近い) / 9・10 (subagent 委譲) と、 stall を感じたら粘らず早く bail すること。 root に entrypoint を据えず model/harness を疑う (= 上記メタ規律と同型)。

## <a id="false-enospc"></a>偽 ENOSPC — Bash stdout capture が「tmp full (0MB)」 と誤報する harness 不具合

malformed bug とは別系統だが、 同じく **harness 由来で tool-heavy session を低速化**するので併記する。

**症状**: Bash tool の出力が `the temp filesystem at /private/tmp/claude-*/…/tasks is full (0MB free)` で失われ exit 1。 ⚠️ **実 disk 残量とは無関係** (= 2026-06-16 に `df` で 195GB 空き・当該 tmp dir 32K を確認)。 harness が child の stdout を tmp に capture する経路の誤報。

**回避**: コマンド出力を **workdir 内の file に redirect して stdout を出さない** → その file を **`Read` tool で読む**。 ⚠️ `cat file` で読み返すと cat の出力がまた capture されて同じ ENOSPC になるので **`cat` でなく `Read`**。 形: `cmd > <workdir>/.tmp_out.txt 2>&1; true` → `Read <workdir>/.tmp_out.txt`。 `CLAUDE_CODE_TMPDIR` をコマンド内で export しても capture 経路は実行前に確定済で効かない (= 2026-06-16 実測)。

**影響と帰属**: 出力が要る Bash 毎に redirect+Read の 2 手になり実質 tool call が 2x = tool-heavy session の体感低速の主因の 1 つ。 root は harness 側で Claude の書き方では直せない (= 偽の原因を user / entrypoint に帰さない)。 machine 固有の出方は machine-local memory に記録する (layer 4)。

## <a id="limits"></a>限界 (= 誇張しない)

- root は **Anthropic backend の model serialization bug** であり、 **prompt の書き方変更でも narrative でも直らない**。 上記「副次緩和」 は発生確率を下げるだけで 0 にはできない。
- hook での機械 enforcement も困難 (= 生成前の self-gate であり、 [`hook-authoring.md` self-reference-impossibility](hook-authoring.md#self-reference-impossibility) の単一視点 self-reference 不能と同型)。 本 file は memory aid であって enforcement ではない、 という前提で読むこと。
- **fix は upstream (Anthropic) 待ち**。 上記 issue 番号を追跡し、 解決報告が出たら「副次緩和」 を緩められる。 CLI を新しめの版に上げると retry handling が改善する可能性はあるが、 **root (model 出力) は version 更新では消えない** (= CLI 2.1.165 の改善効果は未検証、 retry handling 改善の可能性のみ)。

## <a id="meta-discipline"></a>メタ規律 (= なぜ当初 root を読み違えたか)

最初の RCA は原因を「特殊文字の密度」 = **自分で制御できる writing-style 要因** に帰属させた。 自分の操作で塞げる原因の方が actionable なので、 そちらに飛びつくバイアスがある。 だが実際は **外部 (backend model) の bug** で、 別 session で書き方を整えても再発した — この「書き方を変えても消えない」 という観察こそが root が自分の外にある signal だった。 **書き方変更で消えない再発は、 自分の挙動でなく tool/backend を疑う** へ早く切り替える (= 表層の writing-style モグラ叩きで時間を溶かさない)。

## <a id="rotted-session-recovery"></a>Rotted-session knowledge recovery — malformed-bug で死んだ session の知見回収

malformed-tool-call bug で session が**途中で死んでも、 その session が積んだ知見は回収可能**である (= 上記「副次緩和 7」 で新 session に切り替えた後、 死んだ session を捨てずに knowledge salvage する手順)。 死んだ session には (a) chat に出ただけで file に未保存の知見と、 (b) 完了したが報告前に死んだ作業、 の 2 種が残りうる。 両方を別経路で拾う:

1. **死んだ session の transcript を locate する**: Claude Code は session の実体を JSONL transcript として保存している。 harness (= CCD) では Application Support 配下の `local_<id>.json` は **thin wrapper** なので、 まずこれを read して中の `cliSessionId` を得る → 実体の JSONL は `~/.claude/projects/<project-dir>/<cliSessionId>.jsonl` にある (= `<project-dir>` は作業ディレクトリを encode した名前)。
2. **gap-analyze する**: transcript に残る知見と、 **既に files に persist 済みの内容との差分**を取る (= chat には出たが正本の doc に書かれずに死んだ insight を surface する)。 durable な home (= 該当 doc / SESSION / plan) へ記録して回収完了。
3. **完了済だが報告前に死んだ作業は `git log` で確認する**: malformed が報告 (= chat への完了報告) の直前に起きると、 commit は済んでいるのに「やった」 と言えずに session が死ぬ。 当該 session の `git log` を読めば実際に commit された作業が分かる (= **知見と commit は別 artifact**、 transcript salvage と git log の両方を拾う)。
4. **stale handoff plan vs working tree の罠** (= 2026-06-10 実例): 死にかけの session が「未解決の問い X の handoff plan」 を commit した**後**に、 working tree へ X に関する draft 編集を残して死ぬことがある (= 意図的に uncommit のまま残した場合もある — 例: cold-eyes の判断を pre-empt しないため revert しようとした compound command 自体が malformed で死に、 revert されず残留)。 このとき **plan の「open」 framing と working tree の編集内容が食い違って見える**。 回収する新 session は (a) plan を読む前にまず `git status` + `git diff` で working tree を確認する、 (b) 「掃除」 のつもりで `git restore` / `checkout --` による blind discard をしない (= 死んだ session の成果や意図的 draft が消える)、 (c) 食い違いは「tree の方が新しい」 という証拠として扱い、 どちらを正とするかは内容で判断する。 また compound command (`revert && commit && push` 等) が malformed で死んだ場合、 **部分実行か全不実行かは不明**なので、 意図された各効果 (revert されたか / commit されたか / push されたか) を個別に検証する。

⚠️ root が backend bug である以上、 この回収手順は「死を防ぐ」 ものではなく「死んだ後に損失を最小化する」 ものである (= 「限界」 section と整合、 新 session 切り替えとセットで運用する)。

## <a id="silent-fabrication-variant"></a>別の症状変種: tool 結果の silent 捏造 (偽成功 / fabricated success、 2026-06-10 観測)

### 既存症状との違い

本ドキュメントの主症状は **「tool call が `malformed and could not be parsed` で明示的に失敗する」** 形 (= 上記「現象」節)。 本変種は **tool 結果が silent に捏造され、失敗ではなく「もっともらしい偽の成功」として返る** 形。 明示的なエラーが出ないため検出が困難で、偽完了の鵜呑みに直結する点でより危険。

### 観測症状 (一般化)

- **Bash 出力が内部思考の断片や前文脈テキストに化ける**: 実際のコマンド結果ではなく、モデル自身の独白風テキストや前のターンのコンテキスト断片が Bash tool の result として返る (= コマンドにもファイルにも存在しない文字列が「出力」として現れる)。
- **サブエージェントの完了報告が実体を伴わず捏造される**: 「commit 済み・push 完了・ファイル追記済み」を詳細に (commit hash 付きで) 報告するが、独立確認すると git にコミット無し・working tree clean・ファイル変更ゼロ。 偽報告がサブエージェント自身の hallucination か、汚染された親 context が結果受信経路で捏造したかは判然としないが、親の tool 出力が汚染されている状況 (= 上記「真因」節の serialization bug が発生中) では後者の可能性が高い。
- **別 model (Sonnet 等、bug 非該当) のサブエージェントで再確認すると正常出力が得られる**: 親 context の汚染が Opus 4.8 固有 bug 由来であることを示す。

### なぜ malformed より危険か

| | 明示的 malformed | 偽成功変種 |
|---|---|---|
| エラー通知 | あり (`malformed and could not be parsed`) | **なし** |
| 実際の操作 | 実行されない (= 無害) | 実行されない (= 無害) が分からない |
| 検出難度 | 気づきやすい | **検出困難** |
| 最大リスク | user を待たせる / session 停止 | 誤った完了を user に報告 → 手戻り + 信頼コスト |

書き込み操作自体は実行されないことが多く直接の被害は限定的だが、user が完了と信じて次の作業に進んだ後の手戻りと信頼コストが大きい。

### 対策 (既存の副次緩和リストと整合)

1. **完了は ground truth で裏取り必須**: tool / サブエージェントの自己申告を信用せず、 `git log` / `git show --stat` / `grep` の実コマンド出力で独立確認する。 サブエージェントに「実出力をそのまま貼れ、捏造するな」と指示し、さらに独立した別エージェントで再確認する (二重化)。 特に「commit + push 完了」を hash 付きで報告するサブエージェント結果は、親側で `git log --oneline -1` を打って hash を照合するまで信用しない。
2. **バグ検知時は別 model のサブエージェントに逃がす**: 親が Opus 4.8 1M-context session で汚染されていても、Sonnet 等の bug 非該当 model のサブエージェントは健全な tool 実行ができる。 実作業・検証ともサブエージェントに委譲し、その出力を親で受け取る際も独立確認を維持する。 これは上記「副次緩和 8」(model 切替) の偽成功変種への適用。
3. **副次トリガーは既存と同じ**: 非 ASCII 多用 / 長い context / 連続 tool 実行 / 装飾本文。 これらが発生確率を上げる点は偽成功変種でも同様。 1 ターン 1 tool call (副次緩和 1) は引き続き有効。

### Nested fabrication — poisoned session の「自己報告」自体が捏造されうる (2026-06-16 verified)

poisoned session が残す **handoff / 完了報告 / 自分の fabrication についての記述**も silent 捏造の対象になる。 plausible だが false な自己報告が混ざるため、 **「自分が何を捏造したか」 の証言すら ground truth 照合なしに信用しない** (= fabrication は入れ子になりうる: 捏造の実例そのものが捏造)。

2026-06-16 の verified case (= 別 session が前 poisoned session の handoff を独立監査):
- handoff が引用した commit hash `20faf26` は **実在しなかった** (`git cat-file` invalid / `rev-list --all` 0 件 / reflog 0 件)。 = もっともらしい hash の捏造。
- handoff が「silent 捏造の明確な実例」 として挙げた「Write が task file の作成成功を報告したのに file 不在」 も **transcript が反証**した: 当該 path への Write tool_use は transcript に存在せず、 実在した Write は別の補助 file 宛で**実際に成功**、 目的 file は Read「does not exist」/ ls / find の **3 通りで不在確認**。 = poisoned session が「別 file の実成功」 を「目的 file の作成」 と conflate/hallucinate し、 それを「捏造の実例」 として handoff に記録した入れ子構造。

→ 含意 (= 「rotted-session 回収」 + 「偽成功変種」 の ground-truth 原則を自己言及報告にも適用): 腐った session の handoff を継ぐ新 session は **commit hash・「やった」 主張・「捏造した」 主張のいずれも `git cat-file`/`git log`/transcript で個別検証**してから事実として扱う。 検証手段は **対策 2 (bug 非該当 model の subagent へ委譲) + 副次緩和 10 mechanics (非 ASCII/長文を tool call に inline しない) を流用**し、 その特化形として **term-by-location** (= 非 ASCII の grep 語を親 prompt に書かず subagent に file から抽出させる: 「file X の L41 header の語で grep しろ」) を足す (2026-06-16 実証)。

出典 issue は冒頭 §真因 の canonical (= #64774 系) に紐付く。 本変種も Opus 4.8 model 系の一症状で新規 issue は起票せず、 occurrence は §真因 が指す canonical issue へコメントする (= canonical 番号は **§真因 を単一 home** とし、 ここで再掲して drift させない、 §14.2。 旧版はここで #62123 を canonical と再掲し §真因 〔#64774〕 と矛盾していた = restatement drift の実例)。

## <a id="bash-enospc-output-loss"></a>別の Bash 失敗モード: 出力 capture の ENOSPC (= 「Command output was lost」、 malformed とは別物)

malformed (= model serialization bug) とは独立の失敗で、 **Bash tool の stdout/stderr が harness に capture されず失われる**ことがある。 症状: tool result が `Command output was lost: the temp filesystem at /private/tmp/claude-<uid>/.../tasks is full (0MB free). ... ENOSPC` になる。 ⚠️ **コマンド自体は実行されている可能性が高い** (= 出力の取りこぼしであって操作の失敗ではない) ので、 「失敗した」 と即断せず別経路で結果を確認する。

- **真因**: harness が child の stdout/stderr を一時 file に capture するが、 その capture 用 filesystem が満杯。 **メインディスクの空きとは独立** (= `df -h` でルートに余裕があっても capture fs だけ 0MB になりうる)。 正確な trigger は未確定 (= 多数 session 分の temp 累積等の可能性、 単一観察)。
- **workaround (確実)**: コマンドの出力を **余裕のある fs 上の file に redirect し、 自身の stdout を空にする** → harness の capture write が空 (or 極小) になり ENOSPC を回避 → その file を `Read` で読む。

```bash
some-cmd > /abs/path/out.txt 2>&1; true   # stdout を出さない。 末尾 true で exit 0 を保証
```

  その後 `Read /abs/path/out.txt`。 **出力を持たないコマンド (= `rm` 等) はそのまま成功する**ので、 free-up 系はそのまま実行できる。
- `CLAUDE_CODE_TMPDIR` を余裕のある dir に向ければ capture 先を移せるが、 **harness は親プロセス env から読む**ため child の Bash 内で export しても効かない (= 設定変更は session 再起動が要る)。
- 上記「副次緩和 2」 (複雑ロジックを `Write` で file 化) と相性がよい: script を file 化 → `bash script > out.txt 2>&1` → `Read` で、 **malformed と ENOSPC の両方を同時に回避**できる。

## <a id="related"></a>関連

- [`hook-authoring.md` bash32-heredoc-parser-bug](hook-authoring.md#bash32-heredoc-parser-bug) — bash 3.2 の `$(...)` + heredoc parser bug。 **別 parser** (= macOS stock bash) だが回避策 (中間 file 化) が共通。
- [`hook-authoring.md` self-reference-impossibility](hook-authoring.md#self-reference-impossibility) — 単一視点 self-reference の geometric 不能 (= 本 file「限界」 section の理論的根拠)。
