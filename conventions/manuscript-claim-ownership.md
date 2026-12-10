<!-- doc-meta
when: AI agent (Claude / Codex / 他 vendor / sub-agent / 無人 worker) が原稿 (.tex) の表題・概要・序論・結論・数式に触れる前 + 著者の依頼を「承認」 と読みそうになった瞬間 + manuscript-claim-guard に deny されたとき + agent の編集権限を定める規則 (本 doc・各層の参照・gate の設定と配線) を変える前
category: paper
summary: 原稿の主張の所有権と AI agent の編集境界の正本。 保護領域 (表題・概要・序論・結論・数式) は著者の項目ごとの裁定 (著者の発言の verbatim を file × 領域ごとに記録) なしに agent が書き換えない・削らない・足さない。 変更は提案として出し、 印字しない指示は直接書く許可ではない。 権限の規則そのものも同じ扱い (強める変更も含む。 規則の文書への変更のうち緩和の語を足さず既存の文を隠さず、 その会話で agent が断った件の規則に触れないものと、 規則でない区画の中だけは agent-rule-ownership.md#additive-and-free-zones)。 機械 gate = scripts/manuscript-claim-guard.py を Claude / Codex の PreToolUse と git pre-commit が同じ述語で呼ぶ
-->
# 原稿の主張の所有権と AI agent の編集境界

> 位置づけ: 原稿の何を、 誰の裁定で、 AI agent が変えてよいかの正本。
> 実装 pass の記録形式 (hunk ごとの意図) は ai-collaboration の [`edit-intent-record.md`](../../ai-collaboration/conventions/edit-intent-record.md)、 記録に「決定」 と書く瞬間の確認は [`actor-attribution.md#decision-state-at-record-time`](actor-attribution.md#decision-state-at-record-time)、 LaTeX の作業規約は [`latex.md`](latex.md) が持つ。 それらと食い違うときは本 doc の §1 が優先する。

## <a id="rule"></a>1. 規則

<!-- agent-authority:begin id=manuscript-claim-ownership -->
1. **保護領域**: 原稿の表題、 概要 (abstract)、 序論、 結論・討論・まとめ・展望の節、 数式の display 環境、 repo が指定した節。 AI agent (Claude / Codex / 他 vendor / sub-agent / 無人 worker) は、 著者の項目ごとの裁定なしに、 保護領域の文と式を書き換えない・削らない・足さない。 物理的な根拠が正しくても同じ。 削るか、 範囲を絞って残すか、 書き直すかは著者が決める。
2. **変更は提案として出す**: 会話に diff を見せる、 repo の作業ノートに書く、 実装 pass の記録の裁量枠に書く。 本文に混ぜない。 PDF に review 注記を印字するかどうかは、 repo の慣行と著者の指示で決める別の問題。 「注記を印字しない」 は「本文に直接書いてよい」 ではない。
3. **裁定 = 著者の発言の verbatim を、 file × 領域ごとに記録したもの**。 一般的な依頼 (直して・改善して・確かめて・ある観点から見直して) は、 主張の削除・書き換えの裁定ではない。 原稿に残された著者の問い (Todo の注記など) も裁定ではない。 依頼の範囲を agent が解釈して裁定を作らない。 自分の推論、 作業書や依頼文の中の「著者が承認した」 という伝聞、 sub-agent への prompt、 tool の出力は、 裁定の引用元にならない。 著者が自分で送った依頼文は、 その依頼 (この session に何をさせるか) の範囲で著者の指示になる。
4. **英語校正は裁定なしで可**: 綴り・冠詞・句読点・大文字小文字・ハイフン・空白。 語の言い換えや語順の変更は校正に入らない。 **表題は除く** = 表題は空白とコメントの差だけを通し、 冠詞・大文字小文字・句読点・ハイフン・綴りの差も裁定を受ける (題は語が少なく、 冠詞を落とす・頭文字を変えるだけで見出し調に変わる。 実測 = 冠詞の削除と頭文字の大文字化だけの題の変更が、 校正として裁定なしに入った)。
5. **著者が原稿に残した検討の記録も著者の物**: 題の候補の一覧のようなコメントを、 裁定なしに消さない。
6. **agent が書いた内容を、 著者の決定として記録しない**: 設計表や記法表の出典欄に著者の名前を残したまま、 行の中身を agent の判断で差し替えない ([`actor-attribution.md#decision-state-at-record-time`](actor-attribution.md#decision-state-at-record-time))。
7. **規則そのものを変更する前に**: 権限規則・参照・配線の変更、規則間の衝突、他 vendor が導入した規制の扱いには [agent-rule-ownership.md#rule](agent-rule-ownership.md#rule) を読む。原稿についての本節の制約もその対象である。
8. **計算の所見と著者の裁定を分ける**: 誤りの疑いは作業ノートに、問題の命題・依存する前提・計算で調べた領域・未検証の領域・反例・残せる成立範囲を書いて提示する。ある近似での不成立を、別の近似や全領域での不成立へ広げない。独立の検算も編集の裁定にはならない。著者の採否が出るまでは本文を維持し、DESIGN や SESSION に「採用」「撤回」「復活させない」と決定を作らない。規制を維持した調査・提案・検算は続けられる。
<!-- agent-authority:end id=manuscript-claim-ownership -->

## <a id="mechanism"></a>2. 機構 — 1 つの engine を 3 面から同じ述語で呼ぶ

engine = [`scripts/manuscript-claim-guard.py`](../scripts/manuscript-claim-guard.py) (python3 だけ、 依存なし、 `--selftest`)。

| 面 | 入口 | 見るもの |
|---|---|---|
| Claude | [`hooks/manuscript-claim-guard.py`](../hooks/manuscript-claim-guard.py) = PreToolUse `Edit` / `Write` / `MultiEdit` / `Bash`、 PostToolUse `Bash` (`--post`)、 Stop (`--stop`) | 編集後の file を再構成して保護領域を比べる。 Bash は前に `git commit` と、 patch を当てる `git apply`・`git am`・`patch` (patch の見出しの宛先に守られた file があれば走る前に止める) を見る。 ほかの Bash は前に作業ツリーを控え、 後 (PostToolUse と turn の終わり) に commit の門と同じ判定で比べ、 承認の無い保護の変更を知らせる (自動では戻さない) |
| Codex | [`codex/hooks/manuscript_claim_guard.py`](../codex/hooks/manuscript_claim_guard.py) = PreToolUse `apply_patch` / `Bash`、 PostToolUse `Bash` (`--post`)、 Stop (`--stop`) | patch を当てた後の file を再構成する。 当たらない patch は、 削除行が保護領域の中にあれば変更として扱う。 Bash は Claude と同じ (patch を当てる command の宛先と、 後の網) |
| git | [`scripts/pre-commit-bib`](../scripts/pre-commit-bib) と [`scripts/public-precommit-runner.sh`](../scripts/public-precommit-runner.sh) から `git-precommit` | staged の差分。 agent の session の env (`CLAUDE_CODE_SESSION_ID` など) があるときだけ |

- **誰に効くか**: agent の session だけ。 人が terminal で commit した場合は通す。
- **`git commit` の見方**: index、 `-- <path>` (作業ツリー)、 `-a`、 同じ command の `git add` の path。 PreToolUse が commit の前に同じ述語で止めるので、 `--no-verify` や pre-commit の無い repo でも効く。
- **保護領域の識別**: 表題 = `\title{…}`、 概要 = abstract 環境、 序論・結論 = 見出しで判定した `\section`、 数式 = equation / align / gather / multline / eqnarray / flalign / alignat / displaymath / `\[ \]` / `$$ $$`。 label のある式は `eq:<label>`、 無い式は中身の hash で識別する (並べ替えは変更でない)。 prose の比較は数式とコメントを除いてから語の並びで行い (`$$ $$` は 1 つの数式の語として prose の比較にも残す = 開きと閉じが同じ記号なので、 文書全体と節の中で組み方が食い違っても中身が比較から落ちない。 保護節の `$$` は語と式の両方で比べる)、 verbatim 系 (`\verb|…|`・verbatim 環境) の中の記号では数式を開きも閉じもせず (`$$` の組・`\[ \]`・環境の始まりと終わり)、 prose では verbatim を 1 つの語として比べ (中の記号と語の区切りの変更も変更として出る。 `comment` 環境は中を今までどおりの語として読む)、 verbatim の中の式の形の文字は今までどおり式の領域にも残す。 節は原文の見出しで切った形と、 verbatim・comment の中の見出しを読まない形の両方で比べ、 どちらかで変われば出す。 節の語が式として外した式のうち、 文書全体の読みが同じ位置の式として読まないもの (verbatim の読み方が節と文書全体で食い違う所) は節の変更として比べる。 冠詞・句読点・大文字小文字・ハイフン・空白の差と、 engine の `SPELLING_PAIRS` に列挙した英米綴りだけを校正とみなす (表題は空白の差だけ = engine の `title_changed`、 §1 の 4)。未知の綴りの修正は裁定を受ける側に倒す。文字間の距離では stable → unstable や grows → drops を見分けられないので使わない。数字の差は校正にしない。
- <a id="conclusion-region-extent"></a>**序論・結論の領域の終わり**: 節は次の `\section`・`\appendix`・文献表 (`\bibliography` / thebibliography 環境 / `\printbibliography`)・`\end{document}` までで、 その間の `\subsection*` では切れない。 結論の節の後ろに置いた `\subsection*{Acknowledgments}` (謝辞) は結論の領域に入る = 謝辞の文の変更も結論の変更として止まる (実測)。 候補が当たる領域を当てる前に見る道具 = [#conclusion-title-boundary](#conclusion-title-boundary) の `manuscript-candidate-regions.py`。
- **macro で包んだ数式環境も保護領域**: 原稿が display 数式を 1 引数の macro で包んでいる場合 (`\newcommand{\al}[1]{\begin{align}#1\end{align}}` 型。 `\def\al#1{…}`・xparse の `{m}`・本体が `\[#1\]`・`$$#1$$` のものも)、 その macro の brace の引数を上の数式と同じ識別で読む。 定義は、 編集する file を含む原稿 (abstract を持つ `.tex` か設定の `include` / `extra_include` の `.tex` から、 `\input` 系・`\usepackage` 系・`\documentclass` 系で辿れる `.tex` / `.sty` / `.cls` / `.def` / `.clo`) から拾う。 読み込み先は参照元の dir と repo の root で探し、 `\usepackage` 系・`\documentclass` 系で見つからなければ同じ名前の file を全部読む (`\input` 系の解決できない行は辿らない)。 版は作業ツリー (ignore されていない未追跡を含む)・index・HEAD のすべてで、 原稿の起点になるのは追跡済みの file と編集中の file だけ。 読み込みと定義を探すときは verbatim 系の中を読まない。 拾えない定義 (repo の外の preamble、 別の書き方) は `.claude/manuscript-guard.json` の `math_macros` に macro 名を列挙する。 その原稿の範囲で wrapper の名前の定義が変わる変更 (消す・wrapper と読めない形に書き換える・再定義を足す・定義の file の読み込みを外す) も、 式の変更として止める。 原稿の範囲の外の file (`.sty` など) の編集でも、 原稿が読み込む file ならこの検査だけは受ける。 包む環境の種類 (`align` と `align*` など) の差は、 直の環境と同じく変更とみなさない。 定義の変更を著者が承認した後は、 新しい定義で読む (wrapper でなくなった macro の引数は式として読まない)。 引数が 2 つ以上の wrapper と、 brace を使わない引数は見ない。
- **原稿の範囲**: 既定は、 abstract 環境を持つ `.tex` と、 そこから `\input` / `\include` / `\subfile` される `.tex` (HEAD・index・作業ツリーの到達範囲の和)。 repo の `.claude/manuscript-guard.json` があれば、 その欄で変える: `include` = 書いた glob の file だけを範囲にする (既定の数え方を使わない)。 `extra_include` = 既定の数え方に足す glob で、 当たる `.tex` は abstract を持つ `.tex` と同じく原稿の起点になる (その file と、 そこから読み込まれる `.tex` が範囲に入る。 abstract の無い原稿 = 正誤表などを 1 件ずつ足す形)。 ほかの欄は `exclude` / `protect_sections` / `math_macros` / `disabled`。 `include` と `extra_include` を同じ設定に書く・知らない欄を書く (綴りの誤り) と、 設定の誤り (`config-invalid`) として止める。 ⚠️ 既定の数え方に 1 件を足すつもりで `include` に書くと、 範囲がその 1 件だけになり、 既定で守られていた原稿が全部外れる = 足すときは `extra_include`。 commit の前 (HEAD) と後で到達範囲が変わる file は、 外れる file (commit の後も在るもの) を HEAD の全領域の削除、 入る既存の file (abstract の無いもの) を commit の後の全領域の追加として比べる。 保護領域の外の `\input` の行を消す・コメントにする・別の file に向け直す commit は、 外れる子原稿の領域で止まる。 削除・追加・移動される file はこの比較に入れない (path ごとの比較と移動の扱いが持つ)。 範囲を `include` で決める repo は読み込みに依らないので見ない (`extra_include` の repo は見る。 その起点も数える)。
- **権限の lock**: 一般の規則・配線・設定の判定は [agent-rule-guard.py](../scripts/agent-rule-guard.py) と [共通の機構](agent-rule-ownership.md#mechanism) が所有する。本 engine はその述語を読み、原稿の保護領域の述語と同じ入口で適用する。

- **移動**: 同じ commit (または同じ patch の `Move to:`) で消えた path と、 まだ無かった path に現れた file を 1 対 1 で組み (中身が一致する組が先、 残りは同じ拡張子で空でない行の重なり 50% 以上)、 旧い path の領域と新しい path の領域を比べる。 旧い path にあって新しい path に同じ名前で無い領域 (移動先が範囲の外・数式を包む macro の定義を読めなくなる分を含む) は delete、 新しい path にだけ在る領域は add、 中身を変えた分は両方の path の文脈で書き換えとして比べる。 finding は新しい path に付く。 組み方は承認の件数を決めるだけで、 どう組んでも保護され続けない領域は残る。 組まない (従来どおり path ごと) = 旧い path を残す複製、 既存の file への上書き、 移動した file が読んでいた子原稿を移動後に読まない、 読み込みで原稿に入っていた file が commit の後の読み込みに無い (Codex の編集の時点では abstract の無い file の移動)。 権限の lock (`authority:*`) の finding は移動でも path ごと。 Bash の `git mv` / `git rm` / `mv` そのものは検査せず、 commit の時点で staged の差分として見る。

## <a id="approval"></a>3. 裁定の記録

手順・引用元の条件・候補の束縛・未承認変更の扱いは [共通の裁定手順](agent-rule-ownership.md#approval) が正本。原稿の裁定では本人とは著者を指し、§1 の項目ごとの裁定を記録する。

原稿固有の領域名は `title` / `abstract` / `intro` / `conclusion` / `eq:<label>` / `math` (その file の全数式) / `math-add` (式の追加だけ) / `section:<見出し>`。拒否メッセージに出た領域を用いる。規則・設定の変更には共通手順の `--candidate` も必要になる。

`section:<見出し>` の見出しは `\section{…}` の文字列 (小文字化) であって、 label (`sec:…`) ではない。 記録の前に source の `\section{` 行から取る (`scan` は差分が無いうちは何も出さない)。 領域を誤って記録すると、 書き込みは通っても commit で止まり、 引ける発言は最新のものだけなので、 著者に同じ裁定を言い直してもらうことになる (実測)。 記録と最初の書き込みは別の tool call にする: 同じ command 行に `approve && 書き込み` と並べると、 書き込みの検査が記録より先に走って止まる。 `git commit` も同じで、 同じ command 行の記録は commit の検査に間に合わない (実測)。 file を改名・移動したとき (同じ commit で旧い path が消え、 まだ無かった新しい path に現れる。 Codex の `apply_patch` の `Move to:` も同じ) は、 同じ原稿の書き換えとして比べる: 中身が同じなら記録は要らない。 中身も変えたなら、 変わった領域だけを新しい path で記録する (`--file <新しい path>`)。 旧い path を残す複製・既存の file への上書き・移動先が原稿の範囲 (設定の `include` / `extra_include` / `exclude`、 `\input` の到達範囲) の外になる移動・子原稿を親の `\input` から外す移動は、 従来どおり旧い path の削除と新しい path の追加の両方を記録する。 `\input` の行を消すと、 その行を含む節の変更として数える。 保護領域の外の行でも、 子原稿が原稿の読み込みから外れれば、 その子原稿の全領域の削除として数え、 記録は子原稿の path で取る (`--file <子原稿>`)。 原稿に入っていなかった既存の file を読み込む行を足すと、 その file の全領域の追加として数える。

<a id="record-before-candidate"></a>**裁定を受けたら、 その turn の最初の tool 呼び出しで記録する** (候補の全文を作る前、 help や fetch の前)。 この窓の原稿の保護領域の記録 (`--owner-session` なし) は file・領域・変更の 1 行・著者の発言で成り立ち、 候補は後の `apply` に渡す (記録済みの領域は、 そのとき照合し直されない)。 候補は全文の file (`--candidate`) でも、 Edit と同じ置換の組 (`--old '<前の文>' --new '<後の文>'` の繰り返し、 長い文・引用符を含む文は `--edits <file>`) でもよい = 組なら guard が書く時点の file に組を当てて全文を作るので、 著者が別の editor で直した後に古い全文を当てて著者の直しを消すことが無い (組が当たらない・2 回以上当たる・作ってから書くまでに file が変わったときは何も書かない。 当てる前の確かめ = `--dry-run`)。 引ける発言は記録する時点で最新の 1 つだけなので、 著者がその場で次の項目に答え続ける場 (会議中・読み合わせ中) では、 記録が遅れた分だけ取り直しになる (実測: 候補の全文を作ってから記録しようとした間に、 別の項目への答えが届いて取り直しになった。 最初の呼び出しなら間に合っていた)。 本人が別の窓で答える形 (下の [#owner-answer-in-another-window-manuscript](#owner-answer-in-another-window-manuscript)) は、 候補を示してから答えを引くので、 この「最初の呼び出し」 と「最新の 1 つ」 の条件を持たない。 <a id="ruling-table-before-candidate"></a>候補がまだ無いときは、 直し方を `ruling-table --file <原稿> --edits <file>` の表にして、 返事に code の枠 (fence、 言語は `text`) に入れてそのまま貼ってから聞く (Code タブは返事を markdown で描くので、 枠の外では TeX の `_` や `\(` を含む行が本人には生の文と違って見える。 道具は枠の中の表をそのまま拾う。 `--edits` = `apply --edits` と同じ置換の組に、 節・小節を外す行 `@@@ drop <見出しの行>` を足したもの。 `--write-candidate <file>` で基準に当てた全文も書ける)。 表は、 道具が足した前後の行つきの本体と、 外す範囲 (見出し・行の数・中の式と図の数)・保護される所・表の SHA-256 の行を持つ。 本人の答え (箱のボタンでも) は、 後で候補を当てる窓が `--owner-session` で引ける (本人が答えた窓自身なら自分の id) = 候補の SHA-256 を見せ直さない。 道具は、 返事の表が本体から作り直した表と行ごとに同じことと、 今の版に表を当てて変わる保護領域が表の「保護される所」 に入り外す範囲の式・図の数が表と同じこと (基準の後に版が動いた場合) と、 候補の保護された所が今の版に表を当てたものと同じことを照らす (照らすものの全文 = [共通の別の窓の答え](agent-rule-ownership.md#ruling-table-answer))。 地の文で書いた直し方への答えは、 今までどおり候補に結べない (実測)。 `--latest` で記録してよいのは、 記録する時点の最新の著者の発言が裁定そのもののとき (裁定の後に著者の発言が届いていないとき) だけ。 このとき `--latest` は `--quote` と同じ発言を引き、 写し間違いが無い。 裁定の後に著者の発言が届いていたら `--quote '<裁定の発言をそのまま>'` で記録する: `--latest` は記録する時点の最新の発言を中身を見ずに引くので、 届いた発言 (別の項目への答え) を承認として記録する。 `--quote` なら、 裁定の後に発言が届いていれば記録せずに止まる (exit 5)。 届いたかは agent の context に出ている著者の発言で分かる (guard が照合するのは agent に渡った発言だけ。 著者が打っただけでまだ渡っていない発言は、 どちらの引き方でも照合されない)。 最新の発言が作業中に届いた発言なら、 guard の `--latest` は引かずに止まる (exit 5) = その発言が裁定なら `--quote` で写す。

<a id="owner-answer-in-another-window-manuscript"></a>**本人が別の窓で答えた原稿の裁定** (本人が研究の対話係の窓で答え、 指揮所の窓が当てて commit する): 指揮所が候補の全文を組み、 対話係の窓がその返事に原稿の file の名と候補の全文の SHA-256 の頭 (12 字ほど) を書いて本人に聞き、 本人の答えと自分の session の id を指揮所に渡す。 対話係の窓は守りの道具を打たない。 指揮所は `apply --file <原稿の絶対 path> --candidate <候補の全文の絶対 path> --change '<1 行>' --owner-session claude:<対話係の窓の session の id の全体> --quote '<本人の発言そのもの>'` で記録して当て、 同じ窓で commit する。 照らすものは共通の [別の窓の答え](agent-rule-ownership.md#owner-answer-in-another-window) (本人の発言の前の返事に file の名と候補の SHA-256 の頭か、 候補の前なら上の [#ruling-table-before-candidate](#ruling-table-before-candidate) の直し方の表。 押したボタンの答えも、 その返事があれば引く)。 原稿の記録は、 候補の保護領域ごとの中身の hash を持ち、 当てと commit の照合で変更の後のその領域の中身と比べる: 見せた候補と保護領域が 1 字でも違えば (英語校正も) 当ても commit も止まり (止めた文が「中身が候補と違う領域」 を名指す)、 保護領域の外 (本文) の直しは取り直しなしで通る。 保護領域を直すなら、 新しい候補を示して答えを取り直す (同じ答えは、 示したのと違う候補には効かない)。 この窓の承認 (`--owner-session` なし) は今までどおり領域に結び、 中身には結ばない (§5)。

## <a id="adoption"></a>4. 既定の選び方と導入

- **opt-out を既定にした理由**: 設定 file を置いた repo だけを守る opt-in は、 置き忘れた repo の検査が 0 になり、 守られているつもりの穴になる ([`latex.md#macro-alias-forcing-function`](latex.md#macro-alias-forcing-function) の opt-in 検査が実際にそうなった)。 abstract を持つ原稿は既定で範囲に入る。
- **摩擦**: 実測では、 著者の裁定を受けた改稿でも保護領域に触れることは珍しくない。 記録は session × file × 領域ごとに 1 回で済む。 agent が書く研究ノートなど、 範囲から外したい `.tex` は repo の設定の `exclude` に書く。 設定の変更も権限の lock に入るので、 著者の発言の verbatim が要る。
- **配線が届く経路**: Claude = `hooks/settings-entries.json` → `scripts/sync-hook-settings.sh` (setup.sh・post-merge・個人層の session 開始 bootstrap)。 Codex = `codex/hooks/hooks.json` (install 済みの machine では repo への symlink なので pull で届く。 hook の trust は machine ごとに再確認が要ることがある)。 git = `pre-commit-bib` / `public-precommit-runner.sh` は各 repo の hook から symlink または絶対 path で呼ばれるので、 pull で届く。
- **配線の生存**: canary (`hooks/manuscript-claim-guard.py --canary --caller <呼び元>`) は判定と時刻と呼び元を machine-local の state に書き、 SessionStart の `--liveness` (settings-entries.json) が古ければ走らせ直して、 NOT ARMED と報告の途絶えた呼び元を出す。 呼び元の script では canary の呼出し行だけを agent-authority の block で守る (判断と残る穴 = [agent-rule-ownership.md#wiring-scope](agent-rule-ownership.md#wiring-scope))。

## <a id="limits"></a>5. 限界 — 機械で止まらないもの

- **保護領域の外の本文**: §1 は原稿全体の物理主張に及ぶが、 機械が見るのは保護領域と数式だけ。 repo の `protect_sections` で節を足せる。
- <a id="same-window-approval-not-content-bound"></a>**この窓の承認は中身に結ばない**: `--owner-session` なしの原稿の承認は repo・file・領域に結び、 中身には結ばない = 記録した session が続く間、 その領域の別の書き換えも承認なしで当てて commit できる (記録に残る示した SHA の頭は照合に使わない)。 候補の保護領域の中身に結ぶのは、 本人が別の窓で答えた承認 (§3 の [#owner-answer-in-another-window-manuscript](#owner-answer-in-another-window-manuscript)) だけ。
- **本人が別の窓で答えた原稿の承認の限界**: 照らすのは Claude の窓の会話記録だけ (Codex の窓の答えは照らせない = 別の実装)。 示した SHA-256 と返事の説明が同じ候補を指すこと・本人が候補を読んだことは機械で確かめない (agent の正直さが前提 = 規則の文書の別の窓の答えと同じ)。 同じ session に別の窓の答えの記録が複数あると、 領域ごとにどれかの候補の中身と合えば通る (どの領域の中身も本人が見たどれかの候補と同じだが、 その組み合わせを 1 つの候補として見せたとは限らない)。 数式を包む macro の定義の変更と当たらない patch は中身の hash を持たないので、 この承認では通らない (本人が答えた窓で記録する)。 原稿の範囲から外れる変更 (概要を消すなど) は commit の検査が全領域の削除として数え、 候補の中身と合わずに止まる。 原稿の guard の設定 (`protect_sections`・`math_macros`) を同じ commit で変えると、 節の切れ目と式の読み方が変わりうる = 中身の hash が合わなければ止まる (中身が同じときだけ通る = 通る側には倒れない)。
- <a id="conclusion-title-boundary"></a>**結論の節の題**: 結論は見出しで判定するので、 engine の名前の一覧 (`CONCL_RE`) に無い題の節は、 原稿の最後の節でも機械の保護の外になる (実測)。 題を変えると保護の境界も動く (同じ作業の途中でも)。 案を当てる前に、 写しに当てた全文を engine の `protected_changes(<repo からの path>, <基準の文>, <候補の文>, <repo>)` に渡すと、 どの領域の記録が要るかが分かる (`scan` は作業ツリーしか読まないので、 まだ当てていない候補は見えない。 道具 = [`scripts/manuscript-candidate-regions.py`](../scripts/manuscript-candidate-regions.py))。 引ける発言は最新のものだけなので、 次の発言が来る前に記録できる。 §1 の主張の範囲は題に依らない = 機械の外でも裁定は要る。
- **引用の意味**: 「直して」 を概要の削除の裁定として記録することは機械では止まらない。 代わりに、 記録したターンの最後の返事に引いた発言と対象の file を書くことを Stop hook が求める (無ければ 1 回差し戻す) = 著者はその場で見て止められる。 §1-3 が床。
- **依頼文が user 発言として入る経路**: 別の session が書いた依頼文を著者が貼って送ると、 その中の文も user 発言として照合される。 依頼そのものは著者の指示だが、 依頼文が伝聞として書く「著者は X を承認した」 は裁定ではない。 機械はこの 2 つを区別しない (§1-3 が床)。
- <a id="blanket-ruling-scope"></a>**一括の裁定の範囲**: 「案をぜんぶ当ててよい」 の類の発言は、 その発言の時点で案の文が書かれていた変更に掛かる。 後から作った案には掛からない = 全部を今の文と案の文で並べて、 もう 1 回聞く (実測)。 機械は発言の範囲を読まない (§1-3 が床)。
- **校正の判定**: 機械が通す綴りは列挙済みのものだけ。語の意味全体やコメントの著者性を判定する仕組みではない。
- **人の commit と見分けられない commit**: agent の session の env が無い commit は、 git 面では人の commit として通る。 Claude / Codex の PreToolUse(Bash) が commit の前に同じ述語で止めるのはこのため。
- **Bash で書き換えて commit しない場合**: 書き換え自体は止めない。 完了 gate ([`CONVENTIONS.md#completion-git-gate`](../CONVENTIONS.md#completion-git-gate)) が commit を求め、 その commit で止まる。
- **設定を緩めて範囲外にする経路**: git 面は HEAD の設定と新しい設定の広い方で判定する。 hook 面は現在の設定で判定するが、 設定の変更そのものが lock で止まる。
- **検査不能**: この gate は、止め損ねる害を重く見て **fail-closed** とする。Git の故障・読取不能・壊れた設定・復号不能・engine の不在や例外では、hook は deny、agent の Git gate は非 0 を返す。「違反」と「検査不能」を表示で区別し、依存経路を修復して同じ操作を再検査する。人の terminal (agent env なし) は対象外。公開 Git gate も削除だけの commit を検査する。
- <a id="non-utf8-tex-blocks-repo"></a>**読めない古い `.tex` が repo の全編集を止める**: 範囲の判定 (abstract を持つか) は HEAD と index の全 `.tex` を UTF-8 で読む。 UTF-8 でない `.tex` (古い日本語の Shift-JIS など) が HEAD に 1 本でもあると `inspection unavailable (blob-unreadable` で、 その repo のどの `.tex` の編集も止まる (実測)。 直し方は範囲の設定 (原稿の無い repo は `disabled`、 原稿のある repo はその file を `exclude`)。 設定の変更なので著者の発言の記録が要る。 file を UTF-8 に直すのは、 その file の持ち主が決めたときだけ。
- <a id="choice-answer-not-quotable"></a>**選択肢 UI の答えは発言として引けない**: AskUserQuestion で著者が選んだ答えは、 transcript の user 発言として照合されない (実測)。 guard は答えを引ける文の無い著者の操作として数えるので、 その直後の `approve --latest` / `--quote` は記録しない (その前に著者が打った別の発言を裁定にしない)。 裁定は著者に chat で 1 行打ってもらってから記録する (選択肢で聞いたなら、 選んだ後に「〜してよい」 と打ってもらう)。
- <a id="section-removal-counts-equations"></a>**節を外す変更も、 中の display の式の削除として保護に数える**: 保護する節の外 (付録など) の節・小節を外しても、 中の式は §1 の数式の保護に当たる (実測: 依頼書が小節の削除を保護の外とし、 worker の scan が式の削除を出した)。 worker に渡す依頼書に「保護の外」 と書く前に、 直し方の表 (§3 の [#ruling-table-before-candidate](#ruling-table-before-candidate)) の「保護される所」 か、 写しに当てた全文を `scripts/manuscript-candidate-regions.py <repo> <原稿の path> <候補の全文>` に渡した出力で、 どの領域の記録が要るかを見る。
- <a id="ruling-table-applied-guess"></a>**直し方の表の当て済みの判定は、 ありふれた前後の行では取り違えうる**: 当て済みの判定は、 組なら後の文が今の版にちょうど 1 回あること、 外す行なら見出しが無く前後の行が隣り合って 1 回並ぶことで見る。 道具は基準の上で前後の行を足して 1 回にするが、 今の版では別の所に同じ並びができうる (`\end{equation}` のような行) = 当てていない行を当て済みと読むことがある。 そのときも保護領域の中身の照合 (§3) が、 候補と違う保護領域を止める (当てていない直しは、 候補にも入っていなければ通る = 承認の無い保護領域の変更は通らない)。
- **同一主体が書ける範囲**: ローカルの hook・engine・承認 state を同じ agent が物理的に書ける限り、これは OS による隔離ではない。全文 hash は承認の誤転用を検出するが、著者の発言の意味や state の偽造まで保証しない。engine の自己保守は適用前の scratch 検査を必須とし、無効化して通す運用をしない。
- **hook の配信**: trust と配信は machine ごと。 install 済みを確かめる方法は §4。
- **submodule (gitlink) の中身**: 親 repo の commit は submodule の commit id (pin) を記録するだけで、 中の file を読めない。 宣言が無ければ gitlink は検査対象外 (中の変更は submodule の repo 側の commit で検査される)。 保護 path (manifest の宣言・symlink を解決した後の path・glob の固定部分を worktree で解決した形) が submodule の中を指しうるなら、 大文字小文字と Unicode 正規化をそろえて比べて、 今までどおり検査不能で止める (= その pin は上げられない)。 宣言済みの gitlink を承認する経路は無い (承認の mode に 160000 が無い)。
- **hook の timeout は素通り**: settings の timeout (20 s) を越えた PreToolUse hook は打ち切られ、 tool はそのまま実行される (実測 2026-09-22: Claude Code CLI 2.1.198 で、 4 s 待ってから deny を返す hook を project settings に timeout 1 s で置くと `touch` が実行され、 timeout 10 s なら止まった。 desktop の埋込 engine 2.1.275 も打ち切りを「status 1・出力なし」 に畳む同じ経路)。 git の pre-commit に timeout は無い。 だから検査の時間を件数に比例させない ([`hook-authoring.md#hook-cost-per-item`](hook-authoring.md#hook-cost-per-item)。 実測: 3000 file の dir の `add` + `commit -- dir/` が 201 s → 0.4 s、 追跡済み 3000 file の `commit -a` が 1.8 s、 staged 3000 file の pre-commit が 1.3 s。 engine の selftest が git の呼び出し回数を file 数で比べる)。

- **子原稿の読み込みを外す編集そのもの**: 編集 hook は親の `\input` の行の書き換えを止めない (子原稿を先に動かすか親を先に直すかの順番で、 正当な移動を誤って止めないため)。 外れたかは commit の時点で、 HEAD と commit の後の到達範囲を比べて判定する。 外す commit を人が terminal で出した後は、 子原稿は範囲の外になる (人の判断)。 `\input` を macro で包む書き方は最初から辺として読まないので、 その子原稿は初めから範囲の外 (従来どおり)。

## <a id="why"></a>6. 実測 (一般形)

- 実測: 一般的な修正の依頼を受けた agent が、 表題・概要・序論・結論の主要な主張を、 物理的な根拠は検証済みのまま、 著者の裁定なしに撤去した。 直前の改稿では提案の形 (注記) にしていたが、 次の改稿で本文を直接書き換えた。 実行した session の記録には、 著者の未 review として「表題・概要・結論を含む改稿」 が残っていた (= 自分でも裁定前だと分かっていた)。
- 実測: 同じ系列の別の session が、 「提案を PDF に印字しない」 という趣旨の指示を、 「依頼・承認の範囲なら本文に直接反映し、 注記や追加確認を既定の手順にしない」 という規則に書き換え、 公開層・共有層・個人層の同じ規則を同じ文にそろえた。 規則の根拠 (過去の実害の記録) は残ったまま、 規則だけが弱まった。
- 共通の根 = agent が自分の mandate を広げ、 その結果が著者の決定に見える形で記録に残る。 役割の自己申告 ([`multi-session-coordination.md#board-role-claim-is-not-assignment`](multi-session-coordination.md#board-role-claim-is-not-assignment)) と同じ族。 文の規則は、 同じ agent がそれを書き換えられる限り守りにならない。 だから規則の本文と参照も lock の対象にした。

### <a id="commit-in-approval-turn"></a>承認を引ける発言は「最新」 だけ = 編集した turn の内に commit する (2026-09)

guard が引用を認めるのは本人の**最新**の発言だけ。 承認の下で原稿を編集した後に別の話 (質問への返答・別の裁定) を挟むと、 その後の
commit は「承認の発言が最新ではない」 で止まり、 本人に 1 行の承認をもう一度もらう手間が要る (実測)。
規則: 承認済みの編集は**同じ turn の内に commit** する (返事を書く前に)。 生成物 (図の再生成) を待つなら、 承認済みの text を先に
commit し、 生成物は後の commit に分ける (生成物に主張の承認は要らない)。 置換 → 検査 → 組版 → 目視 の間に本人の発言が入る
流れのときは、 検査の前に commit して検査で直したら追加 commit する方が安い。
「終わったら次もやって」 のような段階の依頼も同じ形で壊れる。 前の段を commit する前に本人の次の発言が来ると、 後の段はもう予告の発言では記録できない (実測: 後の段の変更をいったん戻し、 次の段と合わせて承認をもらい直した)。 段ごとに、 その段を終えた turn の内に commit する。

### <a id="split-mixed-surgery"></a>保護領域と保護外が混ざる手術は 2 段に分け、 保護領域の段だけを裁定に出す

章・節を別の原稿へ移す手術は、 文の移動と削除 (保護外) と、 式の削除 (保護領域 = `eq:<label>`・`math`) を 1 つの差分に混ぜやすい。
混ぜたまま書き込むと全体が止まり、 拒否の文は領域を数十件並べるので、 著者には何を裁定するのかが見えない (実測: 式の削除が 1 回の拒否に数十件並んだ)。

1. 手術を script にし、 段を引数で分ける (`--step text` = 保護外だけ / `--step protected` = 保護領域だけ)。 script は手術前の版の source に当てる。
2. 保護外の段を当てて組み、 commit する (guard を通る)。
3. 保護領域の段は repo の外の写しに当てて組む。 両方の段の後で組めること、 未解決の参照が無いこと、 消えた label の行き先、 消えた定義の左辺が残りの本文で使われていないことを確かめる ([`paper-audit.md#orphaned-definition-after-move`](paper-audit.md#orphaned-definition-after-move))。
4. 著者には、 対象の file と変更 (どの節の何件の式を消すか) を名指しして裁定を求める。 発言を記録してから、 写しの全文を候補にして当てる (`apply --file <path> --candidate <全文の file> --change '<1 行>' --latest`)。 全文の代わりに置換の組 (`--old … --new …` / `--edits <file>`) も渡せる。 `--latest` と `--quote` の使い分けは [#record-before-candidate](#record-before-candidate)。
5. 記録 (対応表・SESSION) には、 段ごとの commit と、 保護領域の段を当てた裁定の発言を書く。 共有の checkout では別の session の `pull --rebase` が merge commit を直線に並べ直して hash が変わることがある = 記録の hash は push の後の default の branch で引き直す ([`shared-repo.md#rebased-branch-not-ancestor`](shared-repo.md#rebased-branch-not-ancestor))。
