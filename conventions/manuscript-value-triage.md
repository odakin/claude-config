<!-- doc-meta
when: 他人 (共同研究者・学生) の投稿前 draft や自分の原稿を「価値」 で読む時 + 投稿先の重さ (letter / 通常論文) を選ぶ時 + 進捗報告の draft に返事を書く時 + 原稿の主張が先行研究に対して新しいかを文献で確かめる依頼を受けた時 (#prior-work-check)
category: paper
summary: 原稿の価値の読み = 「何が新しくて、 面白くて、 重要なのか」 の 3 問 (= Geroch の 3 message の読み手側)。 正しさの検査 (中心式の独立再導出) を先に済ませてから、 新しい (誰も書いていなかった 1 行を層ごとの判定の語で / 判定が「印刷されている」「先行研究だけから出る」 の主張の list / 副産物) ・面白い (読者が持ち帰る 1 つの絵、 読み手の再解釈は印つきで提案) ・重要 (誰の何が変わるか、 低/中/高、 媒体の重さ) を書く。 過小評価の検査 (妥当域の図が分野の標準配置を覆うか) と、 記録の帰属 (agent の読み ≠ owner の裁定、 裁定欄は空で置く) を含む。 paper-audit / peer-review-workflow / giving-talks の sibling
-->
# 原稿の価値の読み — 「何が新しくて、 面白くて、 重要なのか」 の 3 問

**読む時**: 共同研究者や学生の投稿前 draft を読んで返事を書く / 自分の原稿を投稿先の型に合わせて量る /
複数本の draft を並べて順番や媒体を決める。 **正しさの検査とは別軸**で、 正しさは
[paper-audit.md](paper-audit.md) (著者側の構造 audit)、 [peer-review-workflow.md](peer-review-workflow.md) (referee 側)、
[physics-verification-cycle.md](physics-verification-cycle.md) (主張の機械検査・敵役検証) が持つ。 本 doc は
**正しい原稿の価値をどう量り、 どう記録するか**だけを持つ。

## <a id="reader-side-of-geroch"></a>0. Geroch の 3 message の読み手側

[giving-talks.md §2](giving-talks.md#plan-three-or-four-messages) は著者側の道具 = 「読者に何を持ち帰らせたいか」 を
3 つの message に割る。 本 doc はその鏡像 = **読み手が実際に何を持ち帰ったか**を 3 問で書く。 著者が持ち帰らせたい
もの (abstract の文順 = 著者自身の重要度 ranking) と、 読み手が持ち帰ったものの**差が、 そのまま review の finding**になる
(著者が主結果と思っている点を読み手が拾わなければ提示の問題、 読み手が拾った点を著者が書いていなければ過小評価)。

## <a id="correctness-first"></a>1. 順序: 正しさを先に、 価値はその後

**新しい・面白い・重要の 3 問は正しさの検査の後に回す。** 理由は 2 つ:

1. 間違った式の価値を論じるのは無駄。
2. **中心式を自分で再導出すると、 何が本当に新しいかが見える**。 著者の「新規性」 の自己申告を読むだけでは、
   式の既知・未知と同定の既知・未知を分けられない。

再導出の射程は**構造だけ** (中心式・端点・極限・状態の対応・主要な比)。 数値の全項目照合は著者側の道具
(本文の数値を生データから再計算する script) の仕事で、 読み手が繰り返さない。 一致した項目は表にして残す
(どこまで確かめたかが後から分かる)。

## <a id="three-questions"></a>2. 3 問

### <a id="what-is-new"></a>2.1 新しい = 「誰も書いていなかった 1 行」 を書く

- **答えは判定の語で書く**: 先行研究との比べ方 (比べる文の固定・5 つの判定の語・反例探し・表) の正本 =
  [`novelty-comparison.md`](novelty-comparison.md)。 この問いには、 下の層ごとに判定の語を並べて答える。
  それを「新しい」 と呼ぶかの形容は、 読みを受け取る人が付ける
  ([`novelty-comparison.md#adjectives-belong-to-author`](novelty-comparison.md#adjectives-belong-to-author))。
- **層を分けて答える**: 式・状態そのもの (既知か) / **同定** (「分野の標準手順は、 より一般の族の特殊例」 と名指すこと) /
  計算 (具体の機構・配置ごとの値) / 地図 (どこで使えてどこで使えないか) / 副産物 (主結果と独立な小さい補題)。
  多くの原稿は「式は印刷されている。 同定と地図は印刷されておらず、 著者の入力が要る」 の形で、 層ごとの判定を 1 行で言えるのが答え。
- **判定が「印刷されている」「先行研究だけから出る」 の主張を list に書く** (文献と頁つき)。 著者が「端点の数学は古典的」 と
  自分で書いていれば、 自己申告の文ごとに表のどの行のどの判定に当たるかを書き、 合わない文を行と判定の語を添えて名指す。
- 副産物は別の行にして別 list に。 主結果と混ぜると主結果が薄まる。
- 網羅的な文献調査の代わりにはならない = 「文献に無い」 は書かず、 「著者の list と自分の知る範囲では」 と scope を書く。

#### <a id="prior-work-check"></a>文献で新規性を確かめる依頼を受けたとき

- <a id="prior-work-table"></a>**主張ごとの表で判定する**: 本文から主張を 1 つずつ数え、 [`novelty-comparison.md#table-template`](novelty-comparison.md#table-template) の表に書く。 判定は同 doc の 5 つの語 ([`#verdict-definitions`](novelty-comparison.md#verdict-definitions)) で書く = 文献が同じ文を言っていれば「印刷されている」、 極限や別の仮定の下の文を言っているなら何が違うかを書いて元の主張を別に判定し、 文献が言っていなければ導出の出どころと反例探しで残りの語を決め、 確かめられなければ「未判定」。 ほかの主張を前提にする主張は分けて書き、 別の原稿に任せた結果は数えない。 見た範囲は「全文を読んだ / 節だけ読んだ / 語で拾っただけ / 題だけ / 見ていない」 に分ける。 先行の図や数えを型ごとに並べる表には、 何と比べているかの欄も置く (ai-collaboration [`physics-verification-cycle.md#compared-with-column`](../../ai-collaboration/conventions/physics-verification-cycle.md#compared-with-column))。 引き方の正本 = [`web-tools.md#literature-search-apis`](web-tools.md#literature-search-apis) (書き始める前に読む。 検索の道具は既にある)。
- <a id="same-project-first"></a>**文献の前に、 同じ project の他の原稿を引く**: 主張の一部が姉妹原稿の補題や注意に既にあることがある。 依頼書が挙げた原稿だけを見ると、 調査も計算も同じものを作り直す (実測)。 主題の語と記号で全原稿を grep する。 計算の依頼を受けたときも、 導出の前に同じことをする。
- <a id="specialize-nearest-general-formula"></a>**「新しい考えが要る」 と書く前に、 最も近い先行の一般式に自分の特殊例を入れてみる**: 新しく見える恒等式が、 先行の一般式に対称性を 1 つ課すと出ることがある (実測)。 出るなら、 文字どおりの文が文献に無くても「新しい考えが要る」 に置かない。 導出の段ごとの出どころと反例探しで、 「先行研究だけから出る」 か「我々の入力を足せば出る」 かを決め ([`novelty-comparison.md#source-per-step`](novelty-comparison.md#source-per-step))、 課した条件が先行研究の仮定に含まれるのか、 こちらの対象の性質なのかを名指す。 導出の行数は判定に使わない。 先行の一般式が形式的な式なら、 特殊例を入れて出た式も形式的なままで、 中身の保証は別の入力に数える ([`#three-kinds-of-prior-content`](novelty-comparison.md#three-kinds-of-prior-content))。 印刷されていないのが同定か具体の計算かを書く。
- <a id="general-framework-and-concrete-construction"></a>**一般式・存在定理・具体的構成を別の比較対象にする**: 先行の一般式へ代入できるという判定は、その式の由来についての判定である。具体的構成の新規性への異議を述べるときは、同じ、または実質的に同じ構成の先行例を示し、仮定・存在条件・定義域・測定対象を対応させる。一般式の既知性から、具体的構成の既出や物理的価値の低さを推論しない。導出の長さと抽象度による評価を避け、その構成で何が計算・予測可能になったかを評価する。 階層を分けて比べる規則と判定の語 = [`novelty-comparison.md#compare-at-the-same-level`](novelty-comparison.md#compare-at-the-same-level)。 逆向きの検査 (具体的な構成を新しいと言う前に、 先行の一般式・構成に代入して、 得られる対象が、 先行研究が同じ詳しさで書き下した対象に等しくならないかを確かめる。 存在の証明と入力を残した一般式は比べる先に数えず、 一致しないことはどちらの向きの根拠にもしない) = [`#substitute-into-general-before-new`](novelty-comparison.md#substitute-into-general-before-new)。
- <a id="novelty-objection-verdict"></a>**新規性への異議そのものに結論を出す**: 指定文献に基づく異議を検査したら、当該文献が示す対象と原稿が新規とする対象を照合し、異議を支持するか撤回するかを明記する。具体的構成の既出を示す根拠が成立しなければ、その根拠による異議を撤回する。調査範囲の限界は別に記し、「初出未確認」という留保で異議の成否の判定を置き換えたり、著者へ文献全体の不存在証明を要求したりしない。 結論は、 表のどの欄 (頁・段の出どころ・反例) に拠るかを添えて、 判定の語で書く ([`novelty-comparison.md#verdict-definitions`](novelty-comparison.md#verdict-definitions))。
- <a id="general-form-via-citers"></a>**一般形の先行は語の検索で出ない**: 仮定 (規格化・対称性) で族全体を述べる論文は、 具体の模型の語を題にも要旨にも持たない。 最も近い先行の被引用の一覧を題で読み、 「一般の形を求めた」「分類した」 の論文は本文を開く (実測: 最も強い先行は語の検索で出ず、 被引用の一覧から出た)。 著者の手元の文献の folder の一覧も文献表と突き合わせる (実測: 関係の深い論文の写しが手元にあり、 文献表に無かった)。
- <a id="search-equivalent-forms"></a>**場の方程式で同値な形に書き直してから探す**: 具体の模型の結合は、 場の方程式を使うと文献で標準になっている別の形と同じ式になることがある (例: 優勢な物質の stress tensor の trace への結合は、 その背景では Einstein 方程式で曲率 R への非最小結合と同じ線形の式になる)。 同値な形で書かれた先行は、 具体の模型の語の検索にも、 最も近い先行の被引用の一覧にも出ない。 線形の式 (有効質量・モードの式) まで書き下して標準の形に写し、 その形の語で探す。 写せた段の判定は [`novelty-comparison.md#substitute-into-general-before-new`](novelty-comparison.md#substitute-into-general-before-new) で決める (実測: 最も近い先行の被引用だけを見て「誰も計算していない」 と書いた段が、 写すと一般形への代入で出るものだった)。
- <a id="assumption-cited-as-result"></a>**先行の仮定を結果として引いていないかを、 1 文ずつ原典の語で見る**: 「we may assume …」 の下の結論を無条件の結果として序論に書くと、 仮定を満たさない自分の結果と同じ原稿で食い違う (実測)。
- <a id="review-paraphrase-drops-condition"></a>**総説の 1 文が自分の結果と矛盾して見えたら、 同じ定理を引く別の文献で条件を確かめる**: 総説の要約は定理の条件を落としていることがある (実測: 等号の条件が要約から落ちていて、 原稿の族は条件の外だった)。 査読者が引きそうな文なので、 解決を note に残す。

### <a id="what-is-interesting"></a>2.2 面白い = 読者が物理として記憶に残す 1 つの絵

- **機構か絵を 1 文で**。 「〜という量が〜として振る舞う」 「〜が〜と同じ抑制の下にある」 の形。 slogan や punch line は
  答えにならない (Geroch: a punch line is not a message summary)。
- **読み手の再解釈は書いてよいが、 印を付ける**: 「読み手の読み (draft には明示されていない)」 と明記し、 **序論に足す
  1 文の提案**として出す。 著者の主張の変更ではない = 主張の所有は著者
  ([manuscript-claim-ownership.md](manuscript-claim-ownership.md))。 再解釈が正しければ論文が両聴衆に通りやすくなり、
  間違っていれば著者が捨てるだけで済む形に。
- 「面白い」 が見つからない原稿もある。 その時は「面白さは 2.1 の同定そのもの」 と書き、 無理に作らない。

### <a id="what-is-important"></a>2.3 重要 = 誰の何が変わるか

- **主語を community にして書く**: 「〜の予言式を使う人の値が、 〜の領域で O(1) 変わる。 符号は〜で決まる」。
  変わる対象・領域・大きさ・符号の 4 つが揃って初めて「重要」 の根拠になる。
- **低 / 中 / 高を正直に 1 語で**。 「慣行を正す仕事」 と「広い物理を動かす仕事」 は別の重さ。 その語から媒体の重さ
  (letter / 通常論文 / 短報) を導く — 逆 (望む媒体から重要度を逆算) はしない。 媒体の型ごとの物差しは
  [paper-audit.md #novelty-calibrated-to-venue](paper-audit.md#novelty-calibrated-to-venue)。
- **先行する査読・敵役検証と読みが分かれたら、 分かれたと記録する** (「referee X は letter 第一、 本 note は通常論文」)。
  上書きしない。 分岐は著者が決める材料。

## <a id="underselling-check"></a>3. 過小評価の検査 — 妥当域の図は分野の標準配置を覆うか

著者は自分が計算した配置で妥当域を描く。 **その分野で最も普通に使われる配置が図に入っているか**を 1 回問う。
入っていなければ、 著者の一般公式の特殊例として**自分で 1 つ数を出す** (桁で足りる。 式は原稿のものをそのまま使う)。
その数が図の見出しの結論を変えるなら、 「draft が自分の重要性を過小に書いている可能性」 として別節に出す。

- 前提のうち自分で確かめていないもの (引用先の論文が実際にどの配置・領域を扱っているか) は **「未確認」 と明記**して
  著者に返す。 確認込みで投げる。
- 逆 (過大評価) は 2.1 の自己申告照合と 2.3 の主語検査で拾う。

## <a id="record-and-attribution"></a>4. 記録の形と帰属

- **agent の読みは owner の裁定ではない**。 note の冒頭に「誰の読みか・どの版 (hash) を読んだか・裁定ではない」 を書き、
  末尾に**「owner の判断」 節を空で置く**。 判断が出たら verbatim で足す (要約しない、 発言の状態を記録時のまま =
  [actor-attribution.md #decision-state-at-record-time](actor-attribution.md#decision-state-at-record-time))。
- **home = 原稿が住む repo の `notes/<date>-<who>-review-<paper>/note.md`**。 pointer は (a) その repo の notes 索引
  (b) その repo の SESSION の現在地 1 行 (c) 著者側の agent が読む案件表があればそこに 1 行 (d) owner の個人層の routing。
  中身は home にだけ置き、 pointer は 1 行要約 + ⚠️ 1 点まで。
- **複数本の draft に共通する論点** (著者・謝辞・投稿順・AI 利用の開示・データ公開) は、 全本を読んでから**別 note に 1 回**。
  各本の note には「共通論点は別 note」 と書くだけ。
- <a id="order-to-author"></a>**読みから出た修正 (記号の衝突など) を著者に頼むときは、 著者側の入口に書く**: 著者の agent が最初に読む handoff file か案件表に、 本人の依頼の verbatim + 何をするか (前例があれば前例の実施記録) + 衝突の一覧の所在 (note の §) + 手順の正本 + 完了の合図 (note 末尾に ✅ + 依頼の block に済の印)。 依頼側は待ちの TODO を 1 つ (自己設定の期限は soft)。 依頼の文面は著者の draft を直接編集しない (著者が当てる)。
- note の骨格は本 doc の節順のまま (一行 / 再導出表 / 新 / 面白 / 重要 / 見てほしい点 / 過小評価 / 共通論点 / 判断)。
  順序を揃えると複数本を並べて読める。

## <a id="anti-patterns"></a>5. 反パターン (実測)

| ❌ | なぜ | ⭕ |
|---|---|---|
| 価値を正しさの前に語る | 間違った式の価値は無い。 再導出しないと「何が新しいか」 の層が分けられない | §1 の順序 |
| 著者の「新規性」 節をそのまま写す | 自己申告は過大にも過小にも倒れる | 層を分けて判定の語で書き、 判定が「印刷されている」「先行研究だけから出る」 の主張の list を併記 |
| 「面白い」 を slogan で書く | 読者が持ち帰るのは絵か機構で、 標語ではない | 「〜が〜として振る舞う」 の 1 文 |
| 重要度を望む媒体から逆算する | 媒体は重要度の帰結。 逆にすると査読で落ちる | 低/中/高 → 媒体 |
| 先行 referee の判定を上書きする | 分岐は著者の材料。 消すと判断の根拠が 1 つ減る | 「読みが分かれる」 と記録 |
| 再解釈を著者の主張として書く | 主張の所有は著者 | 印つきの「序論への 1 文の提案」 |
| 具体の結果ごと上層に上げる | 未公表の結果・第三者の draft の中身は公開層に置けない | 手順と 3 問だけを上げ、 中身は原稿の repo に |

## <a id="synthetic-example"></a>6. 合成例 (印つき、 実在の原稿ではない)

> ある分野で、 2 体系の観測量を「1 体の確率の積」 で予言する慣行がある。 draft は、 その積が「生成状態の 1 つの
> パラメータ p を 0 と置いた特殊例」 であると示し、 具体の生成機構ごとに p を計算して、 積公式が使える領域の図を描いた。

- **新しい** (判定の語で): 式 (p の族) = 印刷されている (隣の分野の文献)。 **同定** (慣行 = p=0) と機構別の p の値と
  地図 = 我々の入力を足せば出る (足すもの = 慣行の式と族の対応づけ、 機構ごとの計算)。 副産物 = 「1 体の
  周辺分布は p でなく別の量で決まる」 は別の行。 自己申告 (「端点は古典的」) は表の行と合う。
- **面白い**: p が最大の生成機構では、 2 体が「2 つの時刻の和を時間とする 1 つの振動体」 として振る舞う (読み手の
  再解釈: p は対称性で抑制される量と同じ抑制の下にある — 序論への 1 文の提案として)。
- **重要**: その慣行を使う community の予言が、 測れる領域でちょうど O(1) 変わる。 慣行を正す仕事 = **中**。
  letter より通常論文の重さ。
- **過小評価の検査**: 図は著者が計算した 1 機構だけ。 分野で最も普通の生成機構を著者の一般公式に入れると p は
  0 でなく、 見出しの「安全」 が「まさに要る」 に変わりうる → 未確認の前提 (引用先の配置) を明記して著者へ。

## <a id="section-necessity"></a>7. 節が要るかを読む — 残す・縮める・移す・削る

**読む時**: 原稿のある節が論文に要るかを考え直す依頼を受けた時。 順序は §1 と同じ = 節の中心の式を導き直してから、 価値と要否を読む。

1. <a id="section-carries-and-uses"></a>**節が運ぶものと、 外からの依存を一覧にする** — 節の段落ごとに言っていることを 1 行で書き、 次に節の外がそれを使う所を 1 行ずつ数える。
   数えるもの = 節の label を外で指す所 (`\ref` 系の grep)、 節の命題を言い直す文 (要旨・序論の結論・まとめ・他の節で比べる句)、 節の図、 節の式を定義する付録、 著者側の数値照合の script のうち節の数を見る行、 その節でだけ引く文献。
   節を外すと、 照合が落ち、 引用が宙に浮く。
2. **著者自身の順位に入っているかを見る** — 要旨の文の並び (§0) と序論の新規性の段落が、 その節の結果を数えているか。 どこにも数えられていない節は、 筋の間の寄り道の候補。
3. <a id="derive-downstream-from-earlier"></a>**後ろの節がその節を使わずに立つかを、 前の節の式から導いて確かめる** — 後ろの節がその節から借りる式や分け方が、 前の節の式の特殊例 (端を 1 つにする、 変数を複素に延ばす、 など) から出るなら、 その節への参照は付け替えで済む。
   導出は数値でも 1 回確かめる (実測)。
4. <a id="sibling-overlap-and-realization"></a>**姉妹原稿との重なりと、 中身が実現する場所を見る** — 同じ project の他の原稿 ([#same-project-first](#same-project-first)) と文単位で突き合わせる (一致率。 例えば `difflib.SequenceMatcher`)。
   2 本に同じ段落と式があるなら、 どちらか一方にだけ置く。
   原稿を 2 本に分けた後は、 節の中身を装置や模型で実現する部分が分けた側に移り、 元の原稿には枠だけが残っていることがある (実測) = 中身が実現される原稿に置く。
5. **経緯は判定の材料にだけ使う** — 書き直しの経緯は読者の関心ではない。 その節が何の代わりに残ったか、 どの裁定がその節を前提にしたかを知るために読む。
6. **案ごとに変わる場所を並べ、 推す案を 1 つにする** — 残す / 縮めて別の節に入れる / 付録へ / 削る / 姉妹原稿へ回す、 の各案で、 要旨・序論・まとめ・付録・図・数値照合・姉妹原稿の何が変わるかを表にする。
   削る・移す案には、 論文が使う中身 (定義・1 文・段落) を使う場所へ移す一覧と文案をつける。 移すときの手順 = [`paper-audit.md#relocation-rebinding-sweep`](paper-audit.md#relocation-rebinding-sweep)。
7. **owner に問うときは、 変わる文を並べる** — 節を外すと序論の結論やまとめの文が変わる (主張の変更 = owner の裁定の区画、 [`manuscript-claim-ownership.md`](manuscript-claim-ownership.md))。
   問いには、 変わる文ごとに今の文と案の文を並べる。 その節が残る前提で出た過去の裁定 (図の作り直し・姉妹原稿の書き方の指示など) は、 案の危うさとして名指す。

- 読んだ版 (commit) を note に書き、 締める前に、 引用した文が今の版にも在るかを確かめる。 並行の session が同じ原稿を直すと、 行番号がずれる (実測)。
- 一覧と照合に使った code は note の隣に置く ([`closing-sweep.md#evidence-scripts`](closing-sweep.md#evidence-scripts))。

## <a id="cross-references"></a>Cross-references

- 著者側の 3 message (鏡像): [giving-talks.md #plan-three-or-four-messages](giving-talks.md#plan-three-or-four-messages)、
  abstract への圧縮: [paper-audit.md #abstract-geroch-compression](paper-audit.md#abstract-geroch-compression)
- 先行研究との比べ方と判定の語 (印刷されている / 先行研究だけから出る / 我々の入力を足せば出る / 新しい考えが要る / 未判定):
  [novelty-comparison.md](novelty-comparison.md)
- 新規性の物差しは媒体の型で: [paper-audit.md #novelty-calibrated-to-venue](paper-audit.md#novelty-calibrated-to-venue)
- 題・副題の検査: [paper-audit.md #title-claim-check](paper-audit.md#title-claim-check)
- 正しさ側: [peer-review-workflow.md](peer-review-workflow.md) / [physics-verification-cycle.md](physics-verification-cycle.md)
- 自分の原稿や仕事の価値を AI に疑われたとき (誤りの指摘と分け、 主題を変える前に、 新しい窓の AI に価値を守らせてから著者が決める): [value-defense.md](value-defense.md)
- 主張の所有と裁定の記録: [manuscript-claim-ownership.md](manuscript-claim-ownership.md) /
  [actor-attribution.md](actor-attribution.md)
- 公開層に上げる境界 (具体の結果は上げない): [../CLAUDE.md #non-identifier-content-leak](../CLAUDE.md#non-identifier-content-leak)

## <a id="delegate-per-draft"></a>8. 複数本の draft は 1 本 1 delegate で並列に (prompt の骨格)

手元に戻す読みなので background delegate (Opus 級を使う = 仕事は構造の再導出 + 著者の数値照合 script の実行)。
1 本 1 agent を同時に起動し、 起票側は返りの要約でなく **note を全文読んでから**本人に出す (実測: 1 本 25–30 分)。

prompt の骨格 (番号どおりに):
1. 基準を読む (本 doc) 2. 見本の note を読む (形だけ真似る、 中身は写さない) 3. 対象の全文 + 版 (hash) 4. 文脈 (進捗報告の該当節・
説明書・先行する査読/敵役検証の note・作業記録。 別系統の SESSION は読まない) 5. 正しさを先に = 再導出する構造の主張を**名指しで
列挙** (4 点程度) + 著者の照合 script を回して PASS 数を記録 (venv を作らない、 重い走査を走らせない) 6. 3 問 7. 過小評価の検査
8. 記号の衝突 ([paper-audit.md#symbol-collision-sweep](paper-audit.md#symbol-collision-sweep)) 9. 共通論点は「別 note」 の 1 行
10. note の path・帰属 block・空の「判断」 節・数式は Unicode。
禁則: commit / draft の編集 / 外部連絡 / 「文献に無い」 の断定 / 無理に「面白い」 を作る。 返答は 400 字以内 (path・一行・不一致・
過小評価の結論・衝突の有無)。 起票側が pointer (索引・SESSION・著者側の案件表・個人層の routing) を通して commit する。
