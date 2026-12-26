<!-- doc-meta
when: 論文 merger 等の構造 issue を体系 audit するとき + 自分の 2 点関数・自己エネルギーを文献の結果と比べるとき (#offshell-2pt-literature-comparison) + 出版済みの論文の正誤表の本文を書く・縮めるとき (#erratum-text) + 高階微分の逆伝播関数でどちらの極が負ノルムかを言う前 (#negative-norm-pole-assignment) + 分布の形 (べき・折れ点・平ら・底) を主張する前と、 その適合度・較正を読むとき (#distribution-shape-claim) + 統計量で型 (外れ値・ばらつき・2 群) を分けると書く前・その較正を組むとき (#classifier-claim-calibration) + 合成の計算で「この仕組みでは観測のこの形は作れない」 と書く前 (#mechanism-exclusion-range) + 合成データに実データと同じ拾い方を当てるとき・2 本の合成の code を照らすとき (#synthetic-selection-unit / #fresh-noise-both-sides) + 区間の集まりと 1 つの区間の含んだ率を比べるとき (#equal-length-interval-comparison) + 決めた線で記録を数えて率を出すとき・小さい分母の率を 2 つ比べるとき (#blind-count-stages) + もう結果を知っている組を条件で絞り直して・2 つに分けて数える前 (#known-part-fixes-answer) + 測定や総説を読み込んだ表の入力が今も最新かを投稿の前に確かめるとき (#input-freshness-audit) + 表の入力を直した後に何が動くかを確かめるとき (#input-fix-propagation) + 共有の数値の道具 (積分・峰の判定) を直した後に印字の数が動かないかを確かめるとき (#shared-tool-fix-impact) + 測定の表で 1 測定を名指す・抜く案を書く前 (#named-measurement-needs-physics) + 積分路や規約で分けた項に物理の名前を付けたとき・分解の恒等式から測定の予言を立てるとき・近似と全体を比 (割合) で比べるとき (#decomposition-label-check) + 平面波で書いた関係 (ユニタリ性・光学定理) を外線が波束の振幅に使う式を確かめるとき (#plane-wave-relation-between-packets) + 外線が波束の振幅を、 時間積分に上下限を付けて出すとき (#finite-interval-wave-packet-amplitude) + 論文の図の曲線が caption の言う式で描かれているかを確かめるとき (#figure-curve-vs-equation) + 自分の数値解を論文の図 (raster の図も) と重ねて照らすとき (#raster-figure-overlay) + 「主要な効果は X」「和をとると消える」「原因は X」 と書く前 (#effect-statement-off-symmetry) + 他の論文の観測の上限・見込みを自分の量と並べるとき (#quoted-bound-definition) + 見積もりを別の前提に広げて「この数は変わらない」 と書く前 (#newly-binding-limit-after-assumption-change)
category: paper
summary: multi-paper merger 等の forward ref / 重複 subsection / structure issue を Phase1 機械検出 + Phase2 section-by-section AI 精読 + findings.yaml で体系 audit。 桁で離れた比・入れ替わる点・閾値の主張の検査 (#extreme-ratio-and-crossing) も持つ
-->
# Paper Audit (= forward references, duplicates, structure issues)

multi-paper merger (= P1+P2 統合等の「2 個 1 フランケンシュタイン」) や複雑な LaTeX paper で、 以下を体系的に audit + 修正:

- **forward references** — 定義前に登場する symbol / 用語 / 概念
- **subsection name / content duplicates** — merger artifact (= 同名 subsection、 word-for-word identical な散文 + 数式)
- **structural issues** — `\begin{comment}...\end{comment}` で disabled、 `\end{document}` 後の section、 section title vs label name 不一致 等

**Sibling docs** (= 本書は自分 paper の internal audit、 sibling は方向違いの workflow): referee report への返信 (= author response) = [`rebuttal-letter.md`](rebuttal-letter.md) / 自分が referee として外部 paper / 申請書を評価 = [`peer-review-workflow.md`](peer-review-workflow.md) / grant 申請書の submit = [`erad-submission.md`](erad-submission.md) / 論文の journal / arXiv 投稿ポータル経由の submit = [`paper-submission.md`](paper-submission.md)。

## <a id="three-phase-structure"></a>3 Phase 構造

「1 pass で paper 全体読み」 は cell 埋め (= 安価な操作で expensive な検証を bypass する trait) になりがちなので、 **機械的検出 + AI 精読** の 2 段に分ける。

### Phase 1: 機械的 inventory (script)

template script で以下を抽出:
- `\label{X}` ↔ `\eqref/\ref/\cref{X}` の順序 (= forward label ref)
- `\newcommand{\X}` ↔ `\X` 使用 (= macro forward)
- `\emph{X}` formal 導入 ↔ X 平文初出 (= concept forward)

実装例: `(該当 private paper repo の scripts/audit-forward-refs.py)` (= 二例目で `claude-config/scripts/` に generic 化予定、 現状 (該当 private paper repo) 専用)。

出力は候補リスト (= false positive 含む)。 AI 精読で確定 / 棄却。

### Phase 2: Section-by-section reader simulation

各 section を「初見 reader が Sec.1 から順に読む」 を simulate、 各文で「ここまでに未定義の symbol / 用語 / 概念」 を flag。 Phase 1 候補を AI 精読で確定 / 棄却 + 概念レベル forward を AI 精読で新規発見。 併せて **cite の束縛検査**: 各引用がその文の主張を実際に支持するか (帰属が怪しければ abstract を一次確認し、 abstract が扱った範囲を言わなければ本文の範囲の文 (「〜だけを考える」) まで読む — abstract は主題が合っていても、 本文が別の量しか計算していないことがある (実測)。 複数の文献を 1 つの動詞で束ねる文 (「A–C は X を計算した」) は 1 本ずつ当てる。 誤帰属 cite は隣の主張と束ね違えても文法的に読めてしまうため、 grep では出ない。 移設・書き換えを経た text は [`#relocation-rebinding-sweep`](#relocation-rebinding-sweep) class (f) と同じ検査)。

Pass 単位の分割 (= context window 内で扱える size + 中断耐性):
- Pass 1: 主要 section (= 機械的検出が集中する場所)
- Pass 2: 関連 appendix の subsection 順序
- Pass 3-N: 残り section / appendix
- Light review: forward ref ほぼゼロ予想の section

各 Pass = 複数 sub-step (= section を更に細かく分割)、 sub-step ごとに findings.yaml に追記 + commit (= 中断耐性 + trace 確保)。

### Phase 3: 統合 review + 修正フェーズ

全 Pass 完了後:
1. findings.yaml を統合 review (= 全 finding を 1 表で見渡す)
2. user 判断軸を提示 (= 重複処理方針 / structure 不整合 / readability minor の処理)
3. user 確定後、 全 finding status を `proposed → approved` / `rejected` に遷移
4. 修正実装 (= 各 step ごとに commit + compile 確認)
5. status を `approved → implemented`

## <a id="findings-yaml-schema"></a>Findings YAML database schema

`plans/<date>-findings.yaml` で構造化管理:

```yaml
schema_version: 1
last_updated: YYYY-MM-DD
total_findings: N

findings:
  - id: F1
    severity: critical | major | minor | stylistic
    category: duplication | forward_reference | naming | readability | other
    title: "1 行サマリー"
    locations:
      - section: "Sec.X.Y"
        label: "label_name"
        line_range: [start, end]
    overlap_lines: int | null
    description: |
      詳細説明
    options:
      - id: a | b | c
        label: "修正候補"
        impact: "影響範囲"
        recommended: bool
    related: [F2, F3]
    status: proposed | discussed | approved | implemented | rejected
    discovered_pass: [Pass1, Pass2-A]
    notes: |
      補足 + 実装結果 + commit hash
```

状態遷移: `proposed → discussed → approved → implemented` (もしくは `rejected`)。

YAML 採用理由:
- **検索 / filter / 集計可能** (= `yq '.findings[] | select(.severity == "critical")'`)
- **schema drift 防止** (= 同じ field を全 entry で持つ強制)
- **状態 update が field 書き換えで完結** (= markdown text の status 行を手動書き換えるより堅牢)
- **plan の slim 化** (= markdown text に詳細を埋め込むと plan が肥大化、 yaml に正本を集約)

## <a id="plan-vs-yaml-roles"></a>plan 文書と yaml の役割分担

- **plan (`<date>-<topic>.md`)**: 長期 roadmap、 process record (= 各 Pass の作業ログ)、 yaml への pointer + summary table
- **findings.yaml**: 個別 finding の正本 (= 詳細 + status)
- **TodoWrite (= Claude Code 組み込み)**: 当 session の short-term sub-step (= ephemeral、 session 内 trace)

plan + yaml + TodoWrite の 3 階層併用。 plan = ロードマップ、 yaml = state、 TodoWrite = active work。

## <a id="fix-phase-discipline"></a>修正フェーズの規律

- **数式の意味変更** は user 承認: overall 方針確定 (= 軸 N=A 等) で代用可能か個別承認かを判断。 数式 label 削除 + 同 content の別 label への ref 化 (= App C で identical な式が defined) なら overall 承認で OK
- **削除する label の use 確認** を必ず先に: 全 use 箇所を grep + redirect or 削除を確定 (= 削除後の compile で undefined refs ゼロ)
- **compile 確認** を各 step 完了時: `pdflatex + bibtex + pdflatex × 2`、 undefined refs ゼロを確認
- **1 step = 1 commit** で中断耐性 + revert 可能性確保
- **page 数の累積効果** を意識: text 行数削減 != page 数削減 (= LaTeX の line breaking で reflow、 累積効果は後段で reflect)
- <a id="fix-adds-new-claims"></a>**査読の指摘への直しで足した例・限定の文は新しい主張**: 指摘に答えるために足した具体例や「〜だけが決める」 型の言い直しは、 元の文より検査が薄いまま入る。 足した式・例は自分の script で再導出し、 直した版を同じ reviewer に返すときは「新しい式・例も再導出」 を課す (実測: 平均の訂正に添えた小さな例が全体の状態と部分系の状態を取り違え、 射程を絞る言い直しが別の過大を作った。 どちらも突合で出た。 突合の形 = ai-collaboration `conventions/cold-eyes-isolation.md#revised-target-second-round`)
- <a id="mark-unruled-batch-lines"></a>**著者が項目ごとに裁定していない一括の直し (共著者経由の口頭の許可で提案をまとめて当てた等) の後に監査するときは、 その commit で入った行に印を付けてから finding を書く**: 採否を著者に戻す行が一目で分かり、 保護領域 ([`manuscript-claim-ownership.md#rule`](manuscript-claim-ownership.md#rule)) の確認の範囲が決まる。 印は `git blame -M -s <rev> -- <file>` で、 その commit の hash を持つ行を拾う。 ⚠️ `-M` を付けないと、 後で図の位置を動かした commit がその辺りの行を持っていき、 一括の直しの行が印から落ちる (実測)
- <a id="read-previous-fix-round-first"></a>**次の読みでは、 前の査読の直しで入った文を先に読む**: 直しの文は元の文より検査が薄い ([#fix-adds-new-claims](#fix-adds-new-claims))。 実測では、 reviewer の提案した句を統合するときに足した 1 語で主語と目的語が逆になり、 数を直した後も別の文に古い数が残り、 足した処方の文が隣の節の処方と食い違った。 前の round の統合の commit の行を `git blame -M -s` で拾い ([#mark-unruled-batch-lines](#mark-unruled-batch-lines) と同じ手)、 それらの文を周りの文と突き合わせて先に読む。
- <a id="review-note-quotes-verbatim"></a>**提案 note・査読票が原稿の文を引くときは、 引用が逐語か・指した行に在るかを機械で確かめる**: 逐語でない引用 (落とした `~\cite`・`\emph`、 表の欄を「欄名: 値」 と書き直したもの) は、 読み手に存在しない文を探させる。 source を開いたまま書いた note でも出た (実測)。 道具 = [`scripts/check-note-quotes.py`](../scripts/check-note-quotes.py) (`--note NOTE.md --source <原稿> --only-lines '<項目の見出しの regex>'`、 `:NNN「…」` の行の照合も)。 道具が見るのは 「…」 と "…" だけで、 原稿の行を code block や表の欄に写して引く note はその外 = その形で引くなら、 各行・各欄が source にあるかを別に数え、 一致しない行が案だけであることを読んで確かめる (実測: 今の文を code block で引いた提案 note で、 道具は今の文を 1 行も照合しなかった)。

## <a id="compression-vs-self-containment"></a>paper 規模圧縮 vs self-containment review の trade-off

「multi-paper merger artifact」 を持つ paper では:
- **方針 A (parsimonious)**: 重複削除、 page 数圧縮、 ref で代替
- **方針 B (self-containment)**: appendix が「skippable な review」 として self-contained、 重複温存 (= appendix opening で "reader familiar... may skip this appendix" を明示)

どちらも valid、 paper の流儀 + referee 期待で **user 判断**。 critical 重複の規模が大きい (= 70+ 行) ほど方針 A の利得が大きい。

## <a id="multi-commit-discipline"></a>多 commit 連打規律

修正フェーズで 13 step を 1 commit にまとめるのではなく、 各 step (= finding 1 つ) で 1 commit。 利点:
- session 中断耐性 (= 各 step 完了状態で revert 可能)
- trace 確保 (= 各 commit message で「何を削除、 何を残した」 を明示)
- conflict 解消の単位が小さい

多 commit 連打時の 4 軸 sweep 規律と整合: 「多 commit 連打 = 1 つの作業で 2 つ以上 commit を打つと自覚した瞬間に『最後の commit 後に必ず横断 4 軸 sweep を 1 回回す』 を declare」 を、 paper audit の修正フェーズでも適用 (= 全 step 完了後の最終 sweep)。

## <a id="worked-example"></a>実例: (該当 private paper repo) (2026-05-19、 1 day で完了)

- 頁数が数頁減り、 findings は十数件 (大半を implemented、 1 件 rejected)
- Phase 1 script: `(該当 private paper repo の scripts/audit-forward-refs.py)`
- findings DB: `(該当 private paper repo の plans/<date>-findings.yaml)`
- plan: `(該当 private paper repo の plans/<date>-forward-ref-audit.md)`
- 詳細: `(該当 private paper repo の DESIGN.md)`

主要発見の型 (= critical):
- 本文の節 ↔ 付録の節で **subsection 全体が数十行 word-for-word 重複** (式・行列・変換則まで一致)
- 基本概念の定義の節どうしの重複 (self-containment 維持 vs parsimonious で user 判断)
- 本文の節と付録の冒頭で **散文が word-for-word identical**
- 本文の節と付録で **同名 subsection** + 内容の大幅重複
- 付録の 1 つが `\end{document}` 後にあって **disabled** (= paper PDF に含まれない、 文書記述と不一致)
- 付録の小節が `\begin{comment}` で **disabled** (= 査読対応の anchor として記録されていたのに paper PDF に含まれない)

「2 個 1 フランケンシュタイン」 の核心 = 片方の原稿の主要 content が付録に embedded、 もう片方と並走 → paper 全体で百数十行の重複。

## <a id="headline-claim-budget-check"></a>中心主張は「模型の形式に依らない収支」で検算する (2026-08)

**ルール:** paper の headline claim (= 「起きる / 起きない」 を言う主張: 場が障壁を越える、 転移が完了する、 増幅が効く 等) は、 **その paper 自身の formalism で出した数値とは独立に、 保存則・正定値性・単調性による 2〜3 行の検算**を通す。 formalism の数値と収支が食い違ったら、 **formalism 側に暗黙の初期条件・規格化が紛れている**と読む (= 逆ではない)。

**検算の型 (どれか 1 つで足りることが多い):**

- **収支**: 使えるエネルギー (資源) は初期条件で決まる量以下。 反応の生成物は親の分け前であって外部からの補給ではない。
- **正定値性**: 各項 ≥ 0 の和なら、 個々の項の上限が全体の上限になる。
- **単調性**: 膨張・散逸・減衰は資源を減らすだけ。
- **示量性 / 次元**: intensive なはずの量が体積や体系サイズに比例していたら数え過ぎ (= 位相空間の冪の取り違え等)。

**食い違った時の手順:** formalism 側の数値が成立する条件を**等式として書き出す** (= 「この係数がこの値になるのは初期条件が X の時」)。 その X を paper の他 section の設定と突き合わせると、 両立するか一目で決まる。 両立しないなら、 その節は「別の数値体系で書かれた計算」 であって、 誤りは式でなく**設定の継ぎ目**にある。

**近似の端点から出た閾値は、 厳密な解で解き直す:** ある段の終わりの量を近似式で見積もって別の量と比べ、 「パラメタが X を越えると起きる」 と閾値を出したら、 同じ比較を厳密な方程式で 1 回解く。 単調性が厳密に効く量は出発点の値を越えられないので、 近似の見積もりが単調性を破っているだけで、 閾値そのものが無いことがある (実測)。 数値の違いは定数倍でも、 閾値の有無という定性的な主張が変わる。

**なぜ規約にするか:** formalism 内部の検算 (= 式の再導出・数値の再現) をどれだけ厳密にやっても、 **前提が別世界なら全部通ってしまう**。 独立な収支は前提そのものを試す唯一の安価な手段で、 かつ referee 側は 2 行でやる。

**実例 (該当 private paper repo):** 再投稿の直前に、 式の再導出と図の再計算は完了していたが、 「起きる」 型の中心主張は収支で不成立と判明した。 使える資源が必要量に遠く届かず、 媒質は当の過程の生成物なので差を埋められない。 formalism の数値が主張を支えていたのは、 別の論文由来の規格化 (初期条件の置き方) が式の係数に埋まっていたためで、 その節と他の節の設定は両立していなかった。 過去の査読所見もこの継ぎ目を指していた (= 突かれる側から見れば既知の穴)。 → 主張を成立する範囲に絞る組み替えへ。

**符号も収支の対象 (2026-09-11 追補)**: 係数の**符号**が物理を運ぶとき (真空エネルギーの向き、 運動項・質量二乗の符号、 running の向き)、 それも formalism と独立な 2〜3 行で検算する — 振幅と有効作用の辞書を定義から導き直し、 教科書の絶対量 (1 loop 真空エネルギー、 真空偏極の遮蔽の向き) と比べる。 起源事例 (2026-09): 投稿前 gate の worker がこの anchor に従って辞書を白紙から導き、 1 つの項を教科書の 1 loop の絶対量と比べたことで、 多数の検査が全 PASS のまま見逃していた有効作用の全体符号の反転が見つかった → [#absolute-sign-external-anchor](#absolute-sign-external-anchor)。

## <a id="regime-premise-in-lab-quantities"></a>「現実の regime」 と呼ぶ前に、 不変な parameter を lab の観測量に直す — 確立した結果を覆す帰結は前提から疑う

**Pattern**: 模型の Lorentz 不変な parameter (幅・結合・スケールの比) を静止系の長さや Compton 波長と比べて「現実の系はこちらの regime」 と決め、 その regime の帰結を headline に置く。 不変な量が lab のどの量に当たるか (横か縦か、 静止系か lab か) は取り違えやすく、 取り違えたまま regime を名指すと、 帰結の全体が前提の 1 文に乗る。 前提の文は短く導出の途中に置かれるので、 式の再導出や数値の再現では試されない。

**Check** (「realistic」「for any physical」「現実の」 を regime に付ける前に 1 回):

1. 条件を lab の量 (局在の幅・エネルギー幅・時間幅) で書き直す。 不変量 1 つが lab の複数の量 (方向ごとの幅など) に対応するなら全部書く。
2. 条件が含意する lab の量を、 線源と検出の運動学 (生成過程が許すエネルギー幅、 測定の分解能) と突き合わせる。 含意されるエネルギー幅がエネルギー自体に届くなら、 その regime は「現実の」 ではなく特殊な準備である。
3. 物理量を固定した極限 (質量 → 0、 エネルギー → ∞) で条件がどう動くかを見る。 「質量が小さいから X」 と書く前に、 lab の量を固定したとき条件が質量に依るかを確かめる。
4. 数値は桁ごとに算術を書く (単位換算で二乗を取り忘れると桁が半分になる。 実測)。

**補足の検査** (盲検の導出で出た一般則。 実測):

- **長さごとに frame と方向を書く**。 動く波束の lab の長さは収縮した長さで、 静止系の長さは boost 因子倍。 lab の長さを静止系 (または横) の長さとして不変な幅に入れると boost 因子の 2 乗が落ち、 反対の漸近 regime に移る。 見分ける症状 = 含意される平均エネルギーが label のエネルギーと一致しない。
- **label と平均**。 共変な波束の族では、 label の運動量が平均の運動量に等しいのは片方の漸近 regime だけ。 label を「粒子のエネルギー」 として使う前に、 運動量空間の密度から平均と相対幅を計算する。 相対幅が 1 の程度なら「label = 物理的なエネルギー」 という模型化が既に破れている。
- **1 parameter には 1 観測量**。 静止系で等方な 1 parameter の族は、 縦と横の独立な data を同時には再現できない。 その parameter が再現すべき観測量 (距離をまたぐ干渉なら coherent なエネルギー幅) を先に決め、 族が外す方を明記する。 弱めて書かない。
- **線源の scale は 2 つある**。 頂点の局在 (運動量の不確定) と coherence 時間 (エネルギーの不確定) は、 放出する粒子が遅いとき何桁も違う。 coherence length の観測量が使うのは後者。 干渉 data から抜いた幅は生成と検出の合成 (2 乗和) で、 合成の下限はどちらか一方の下限ではない。
- **裾の重い profile は芯の半値幅と分位点も出す**。 rms は cutoff の scale で決まることがあり、 どの密度 (不変測度つきの場の絶対値 2 乗、 位置演算子の密度、 電荷密度) を使うかで parameter 的に大きく違う。 「波束の位置」 も、 絶対値 2 乗の最大・周辺分布の中央値・確率で重みづけた平均が別の場所 (波面、 そのはるか後ろ、 古典軌道) に来ることがある。 どれを指すかを書く。
- **不確定性原理の sanity check**。 引用したエネルギーでの換算波長より短い局在は、 そのエネルギーの状態ではない。 そういう入力は exotic な regime の証拠ではなく、 不整合な入力として扱う。
- <a id="apparatus-bounds-axis-convention-run"></a>**装置の量で模型の幅を上下から縛るときは、 軸・規約・運転を揃える**。 (a) 同じ軸の量で比べる。 横の幅を進行方向の運動量広がりで縛ると桁で弱くなる。 方向ごとの幅を 1 parameter で持つ族では、 いちばんきつい軸が効く。 横の 2 軸も光学系が違うので別々に計算し、 どちらの軸の値かと、 どの対称性の仮定でその軸が効くのかを文に書く。 (b) 幅の parameter と RMS の換算を式で書いてから比べる。 Gauss の $e^{-x^2/2\sigma}$ なら 1 軸の位置の分散は $\sigma/2$、 運動量の分散は $1/2\sigma$ で、 「$1/\sqrt\sigma$ が運動量幅」 と読むと $\sqrt2$ ずれる。 (c) 装置の値は、 主張が比べる data を取った運転のものを使う。 設計値と別の運転では光学系が違い、 bound が桁で動く (実測)。 bound は必要条件で幅の値を決めないので、 閾値と比べるときは bound の側で上界として言う。
- <a id="apparatus-value-two-routes"></a>**転記した装置の値は別の経路で照合する**。 同じ表の中で導ける量 (規格化エミッタンスと β 関数から衝突点のビームの大きさ) が表の値と合うかを確かめ、 bound を決める鍵の値は独立な 2〜3 経路 (装置のエミッタンスからの計算・実験論文の本文の値・実験の角度分解能の data) で突き合わせる。 1 桁に丸めた本文の値 (脚注の「約 0.3」 など) は、 独立な経路に数えない: ほかの経路の値を同じ桁に丸めてその値になるなら、 別の測定でなく丸めで、 範囲の端に置くと、 いちばん弱い bound も、 それに拠る「範囲をまたぐ」 の類の文も、 丸めから出る (実測)。 bound は、 丸めでない経路の値の範囲で書く。 スキャンの表の OCR の数字は画像で確かめてから写す ([`web-tools.md#large-scan-pdf-few-pages`](web-tools.md#large-scan-pdf-few-pages))。
- <a id="same-word-different-role"></a>**別の論文の「幅」「大きさ」 を自分の式の parameter に入れる前に、 その parameter が式の中でする役を 1 文で書く** — 同じ語でも、 状態の大きさ・装置の分解能・分布の広がりは別の量で、 数を入れれば式は通ってしまう。 役を書いてから、 引く値がその役の量かを原典の定義の文で見る。 値の計算と引用の頁だけを確かめた検収は、 この取り違えを通す (実測: 引いた値と算術は両方正しく、 値が別の役の量だった)。
- <a id="measured-spread-contains-resolution"></a>**測った分布の幅には、 装置の分解能が入っている** — 分布の幅から出した広がりは、 もとの広がりと分解能の 2 乗和で、 もとの広がりの上限として読む。 逆に、 分解能まで入れた量 (測った分布の裾・交点) を言うときは、 そのまま使える = 分解能を別に見積もって足すと二重に数える。 どの経路の値が分解能を含むか (装置の量からの計算は含まない、 分布の幅は含む) を、 範囲の両端に書き添える。

**Prior check**: 帰結が、 長く使われてきた近似や標準の公式を「現実の parameter で破綻する」 と言うなら、 それは発見か前提の誤りのどちらかで、 事前確率は後者に傾く。 headline に上げる前に、 帰結を支える前提の 1 文を独立に検算する (前提だけを渡す導出の盲検 = [`cold-eyes-isolation.md`](../../ai-collaboration/conventions/cold-eyes-isolation.md))。 前提の文の出所と著者の確認状況は [`actor-attribution.md#premise-provenance`](actor-attribution.md#premise-provenance) の手順で引く。

**有限の定数と冪の係数も収支の対象**: 「処方に依らない」「予言」「裸の項で動かせない」 と書く量が、 発散と同じ次数の有限の局所項か冪の発散の係数であるときは、 書く前に [`scientific-computing.md#symmetry-of-prescription-finite-part`](scientific-computing.md#symmetry-of-prescription-finite-part) の 3 つを通す (有限部での Ward 恒等式の検査、 対称性を保つ別の regulator での再計算、 既知の極限との照合)。 同じ類の処方どうしの検算の一致は根拠にしない (実測)。

**境界**: これは主張を立てる側の検査。 他の agent や査読から原稿の主張に不利な finding を受けたとき、 その finding が効く regime と原稿がそこに居るかを査定するのは受ける側の規則で、 入口は [`manuscript-claim-ownership.md`](manuscript-claim-ownership.md)。 両者は「確立した結果を覆す含意なら前提を先に疑う」 で同じ向きを向く。 隣接: [#headline-claim-budget-check](#headline-claim-budget-check) (中心主張を形式に依らない収支で検算) / [#threshold-is-not-regime-onset](#threshold-is-not-regime-onset) (閾値は反対 regime の始点ではない)。

## <a id="figure-irreproducible-taxonomy"></a>図が本文の式から再現できない時の 4 分類 (2026-08)

図を caption の定義どおりに再実装しても合わない時、 原因は 4 つに分かれる。 **どれかを決めないと処置 (式を直す / 図を差し替える / caption を直す / 設定を直す) が決まらない**ので、 「再現不能」 で止めない。

| 分類 | 徴候 | 処置 |
|---|---|---|
| **本文の式が誤り、 数値 code は正しい** | 図は物理的に筋が通る。 別の (正しい) 式を仮定すると再現できる | 本文の式を直す。 図は不変 |
| **数値 code が誤り (or 不明)** | どの式・どの規格化でも再現しない。 曲線の形が合わない | 再計算して差し替え。 code が手元に無ければ作者に問う |
| **caption / label が実態と不一致** | 曲線が caption のパラメータに依存すべきなのに依存していない (= 同じ曲線が 2 つの label で描かれている 等) | caption を実際の設定に直す |
| **図が別の数値体系で描かれている** | 単独では整合するが、 論文の他 section のパラメータでは同じ図が出ない | どちらの体系を採るか決める (= 著者判断、 波及が最大) |

判別の入口 = 図のベクトル path から曲線を復元して数値照合する ([`scientific-computing.md#figure-vector-extraction`](scientific-computing.md#figure-vector-extraction))。 **4 番目は「図の問題」 に見えて設定の問題**なので、 上の [`#headline-claim-budget-check`](#headline-claim-budget-check) に接続する。

## <a id="claim-strength-three-tests"></a>強い言明の 3 検査 (偽 / generic / tautology) (2026-08)

**ルール:** 「never / only / in practice / effectively」 級の強い副詞・限定を含む物理言明は、 書いた瞬間に 3 検査を通す。 どれか 1 つでも落ちたら、 不変量か対比で書き直す。

1. **偽でないか (= 厳密な読みで反例が無いか)**: 例: 減衰状態の erfc 型 crossover で「漸近形には実質到達しない」 — 遅い時刻では erfc → 2 で必ず漸近形に乗る (振幅が小さいだけ) → 偽。 全称・唯一の語 (every / only / any / never) の反例は、 外で作る前に同じ論文の中で探す = 後ろの節や付録の別の式、 条件を外した一般形、 図の軸の端 (実測: 反例は同じ論文の中で見つかることが多い)。
2. **generic でないか (= 当該 regime を他と区別するか)**: 例: 「漸近形が有効になる頃には振幅が指数的に抑制されている」 — 漸近形自体が減衰指数関数なら任意の不安定系で真 → 無内容。
3. **tautology でないか (= 構成上の定義から自動的に従っていないか)**: 例: 「閾値の前は仮想伝播のみが振幅を担う」 — 積分路が極を跨ぐ前に極の寄与が存在しないのは定義そのもの → 内容なし。 三角不等式や Cauchy–Schwarz だけから出る上界 (どんな 2 つの複素数でも成り立つ) を、 干渉などの項が小さい理由に書く型も同じ。 根拠にするのは、 その過程で計算した項の大きさと位相。

**通る形は不変量 + 対比**: 「漸近形が記述するのは振幅の $e^{-n^2/2}$ 以下の裾だけ ($n \ll 1$ では $O(1)$ から全履歴を記述する、 との対比)」 のように、 **regime 間で値が変わる量**で言う。 "in practice" が過重な仕事をしていたら書き直しの合図 (= 数学的読みで偽になる言明を副詞で救おうとしている)。

<a id="factor-bound-not-whole-bound"></a>**因子の上界は量全体の上界でない**: 有界な係数を 1 つ示しても、 残りの因子 (指数因子・位相・規格化) があれば、 比全体の有界性も単調性も言えない。 有界・単調・一定は別の主張。 結論に要る因子と固定した条件を全部書き、 条件を外す反例を 1 つ探す。

<a id="ingredient-needed-claim"></a>**「X を入れて初めてこの結論になる」 は、 入れ方の全部の組で計算してから書く**: 比べる量が 2 つあって補正 X がどちらにも掛かるなら、 両方に入れる・どちらにも入れない・片方にだけ入れる (2 通り) を並べる。 両方に入れた結果と片方にだけ入れた結果だけを比べると X が要るように見えるが、 どちらにも入れない計算が同じ結論を出すなら、 結論を変えていたのは X でなく不揃いな入れ方である (実測)。 X の役目は、 並べた結果の違いから書く (結論の向きか、 1 前後の因子か、 個々の量の値か)。

<a id="all-orders-scope"></a>**「どの次数でも」 は、 計算した次数と近似を並べてから書く**: 実際に計算した次数、 全次数の和に使った近似 (その近似が落とす図の種類)、 残りを支える仮定 (全体の振幅がなめらか、 など) の 3 つを並べる。 3 つ目が仮定なら、 主張は「その性質を持つ振幅なら」 の条件つきで、 導いた結果ではない。 近似の中での全次数を、 近似の名を落として書いた文は、 要旨・序論・結論で起きやすい (実測)。

**実例 (2026-08、 該当 private paper repo):** 同じ 1 文が 3 検査を 3 回連続で落ちて 3 回書き直された (「never … in practice」 型 = 偽 → 「only after …」 型 = generic → 「effectively only …」 型 = tautology)。 最終形は上の「裾」 と同じ型の言明。 3 回とも人間の共著者の指摘で発覚 = 書いた本人には毎回もっともらしく見えた (= 自己検査を機械的に回す理由)。

**追補 (2026-08-31): 誇示 (flourish) と strawman 参照も同じ検査に掛ける.** 「〜すら消せる / 任意に〜できる」 型の誇示は tautology 検査の頻出客 — 帳簿の付け替えが 1 点の値を任意化できるのは恒等式の自明な帰結で、 主張の強さを運ばない。 また**比較で主張を膨らませるときは、 比較相手が実際に使われている referent であること** — 誰も採らない参照 (非因果極限や、 目的に合わせて調整した定数など) との開きを headline 数字に混ぜると、 数字ごと strawman になる。 実例 (2026-08、 別 draft): 「定数をうまく選べば任意に選んだ 1 点で当該項を消せる」 型の誇示を、 1 点で消せることの意味を問う人間の共著者の指摘で撤去し、 実使用の参照間の開きだけを headline に残した。

**「X があるとこれが小さくなる」 の文**は、 X あり・なしで直接計算し、 X をもう 1 つのありうる形で入れても向きが逆にならないかを確かめる (実測)。

## <a id="statement-placement-check"></a>言明の配置検査 (その位置の読者の道具だけで読めるか) (2026-08)

**ルール:** 段落を置く / 残す前に 3 つ問う。

1. **記号・概念が導入済みか**: その言明が使う記号・概念は、 その時点までに定義されているか。 根拠が数十頁先の式への forward reference 頼みなら、 言明ごと後方の節へ移す。
2. **孤児文でないか**: 編集で親段落を削除した後に、 その予告・要約・脚注だけが残っていないか。 親の動機が消えたら子も消す (= 「一部だけ残す」 妥協は往々にして動機を失った孤児を作る)。
3. **前方 pointer は後方参照と重複していないか**: 後の節が既にこの節を back-reference しているなら、 前方 pointer は導線としても冗長。

**実例 (2026-08、 該当 private paper repo):** 序盤の節に置いた extreme-case 段落が、 未定義の記号・未導入の概念・遠く先の頁への forward ref の三重で破綻していた。 段落を後方の専門節に合流させ、 残した「予告 1 文」 も後日 検査 3 で削除 (後方の節が既に序盤を back-ref しており冗長)。

## <a id="stale-framing-sweep"></a>理解更新後の旧語彙 sweep (2026-08)

**ルール:** 物理理解が更新されたら (例: binary な「閾値の前後で不連続」 → graded な「crossover の中心と幅」)、 **旧 framing の語彙を原稿と派生文書 (abstract / Summary / cover note / スライド) から sweep** する。 旧語彙の典型 = 「原理的に分解不能」 「痕跡は観測に掛からない」 (= 実在するが隠れている、 の含み)。 語法の基準は**原稿内で既に最良の定式になっている箇所** (例: 「安定極限と区別不能」) に揃える — 新しい基準文を発明するより、 既にある正しい文に他を合わせる方が drift しない。

<a id="stale-endpoint-after-boundary-move"></a>**数値の端点も同じ sweep に入れる (実測):** 境界・閾値の値を更新すると、 旧値を端点や代表行に使っていた箇所が旧値のまま残る — 表の行、 図の帯と凡例、 caption と本文の最上級 (`the fastest` / `at the boundary`)、 概要の範囲 (`A to B`)。 語彙の grep では出ない (その数字は別の文脈では正しく使われている)。 表と図を作る script の scenario 一覧から 「その値を端点・代表に使っている所」 を引き、 新しい端点の行を計算して足す。 足したら、 概要に書いた範囲が丸めの内に収まるか、 「N% の外」 のような言い切りがまだ全行で成り立つかを数値で確かめる (端の行が動くと言い切りの方が偽になる)。

<a id="stale-count-after-list-change"></a>**列挙を予告する数の語も同じ sweep に入れる (実測):** 条件・場合・効果を 1 つ足す (消す・まとめる) と、 列挙を予告した文の数の語 (`under N conditions` / `the following three cases` / `in both limits`) が旧い数のまま残る。 予告の文は列挙の前にあるので、 項目を末尾に足した diff では文脈の行から外れる (実測: 予告の文は diff の hunk の見出しの行にだけ出ていて、 後の別の pass で見つかるまで残った)。 項目を足した・消した編集では、 列挙とその前の段落の数の語 (`two`〜`ten`・`both`・`either`・`each of the N`) を引いて、 今の項目の数と合わせる。 項目が `\item` でなく文の並びなら機械では数えられないので、 文を 1 つずつ数える。

**なぜ規約にするか:** 理解の更新は通常 1 箇所 (新しい節) に書き込まれ、 Summary・序論・脚注の旧記述は無傷で残る。 旧記述同士は互いに整合しているため節単位の読み直しでは見つからず、 旧語彙の grep + 新旧対比の観点でだけ引っかかる。

**実例 (2026-08、 該当 private paper repo):** 本文の新節は graded 語法で完成していたのに、 Summary は 2 つの時間スケールを混同した旧記述のまま生きており、 共著者向け note の bullet も旧言明を引用していた。 指摘 3 回で Summary・note・bullet を新語法に統一。

## <a id="relocation-rebinding-sweep"></a>文脈手術後の束縛再解決 sweep + 移設は verbatim-first (2026-08)

**問題の機構:** 論文散文の 1 文は、真理値の一部を文の外が解決する束縛に預けている — 指示語・代名詞の先行詞、方向語 (below / in the main text)、対語 (counterpart / former / latter)、接続詞・分詞の係り先、次数限定 (exact / to all orders)、引用の帰属。**文脈手術 (移設・圧縮・文分割/合成・fix の連鎖) は文面を変えずに解決環境を変えるため、束縛は silent に再解決され、文単位の review では見えない。** 数式の `\cref` は rigid (壊れれば ?? で loud) だが、散文束縛は壊れても文法的に読めてしまう。特に危険なのは「先頭次数では真」な圧縮 — 書き手の頭の検算は先頭次数しか sample しないため、exact 文脈に置かれた瞬間に偽になる主張がもっともらしく見える。

**ルール 1 (移設は verbatim-first):** appendix ↔ 本文の昇格/降格・節跨ぎの移動 (>1 段落) は、(a) verbatim 移動 → (b) 新文脈への適応編集、の 2 commit に分解する。移動しながらの再圧縮・言い換えを 1 commit に混ぜない。verbatim 移動なら束縛破れは不在か loud になり (例: "in the main text" が本文中に来れば自己言及で即座に異様)、(b) の diff は純粋な編集として新文脈で review できる。

**ルール 2 (手術 event → 同 turn で named-class sweep):** 文脈手術 (移設・>3 文の圧縮/展開・文分割/合成・同一段落への fix 3 連以上) を行った turn では、**指示を待たず** touched region に対して以下の checklist で sweep を宣言して回す。 (j) だけは手術でなくても、 段落に値・場合・例を 1 つ足した turn で当てる:

- (a) **指示語・代名詞**: 先行詞が同一文・直前文・明示 label のいずれかに在るか
- (b) **方向語・位置語**: below / above / in the main text / in this appendix が移動後も真か。 display の行位置 (`the second line of Eq. N`) は式の改行を変えただけで別の項を指すので、項の名前か順番に直す ([#referent-and-scope-pinning](#referent-and-scope-pinning))
- (c) **対語・関係語**: counterpart / former / latter / both / respectively の対が新文脈でも意図した対か (同一 object の別変数表示を「対」と呼んで二物を示唆していないか)
- (d) **文頭接続詞・分詞の糊**: Instead / However / since / -ing 分詞の係り先が真の論理関係か。**直前に文の分割・合成をした場合は必ず** (= 局所的に正しい fix 2 つの合成が係り先を孤児化する実例あり)
- (e) **exactness 動詞**: terminates / vanishes / is exact / to all orders / unique / collapses は全次数の主張 — 同文か直後に display (`\labelcref`) を持つか。無ければ display を新設するか主張を弱める (= prose は隠す、式と機械は暴く。display 化した主張は機械 audit の anchor にもなる)
- (f) **移動 text 内の cite**: 引用が新文脈でも同じ主張に束縛されているか
- (g) <a id="orphaned-definition-after-move"></a>**定義の孤児**: 移した block の中でだけ定義されていた記号・略記が、 残した側の式や文にまだ使われていないか。 付録の導出を補足へ移して結果だけ残すと起きやすい (実測: 残した display に「2 つの等しい形」 が並んでいて、 片方の形の変数の定義だけが導出と一緒に移り、 残した式に未定義の記号が残った。 ref は壊れないので build は通る)。 残す側の数式に出る記号を列挙し、 残す側の中に定義があるかを確かめる
- (g2) <a id="moved-number-source-in-deleted-text"></a>**消す側にだけ書いた値**: 段落を消して一部の文だけを別の節へ移すとき、 移す文の数 (範囲の端・比・有意度) が、 消す側にだけ書かれていた入力の値から来ていないか。 (g) の逆向きで、 移した文に残るのは数だけなので ref も記号も壊れず、 build も文の読みも通る。 移す文の数を出した計算の入力を列挙し、 移した先の節 (と前の節) に書いてあるかを確かめる。 無ければ、 その値も移すか、 移した先に書いてある入力だけで出した数に直す (後者は数が変わるので著者の裁定が要る) (実測: 移す文の範囲の下端が、 消す段落にだけ書かれた 2 つ目の入力値から来ていた。 移した先の入力だけなら範囲の片端の値 1 つになる)。 移した文の定冠詞つきの語が、 移した先の直前の文の一般の語に係り直す形は (a) で同じ turn に見る
- (h) <a id="sentence-table-neighbors"></a>**文の表を当てる pass の隣の文**: 決まった文に置き換える pass では、 式を変えない制約のもとで隣が壊れる。 display の直後の節を消すと、 display の末尾が comma なら次の文は小文字で続ける必要があり、 period の後に so that で始める文は文にならない (末尾の句読点が次の文の形を縛る)。 置き換える文が次の文の指示語 (That of … など) の先行詞を持っていることもある。 表を当てる前に、 前の display の句読点と次の文の指示語を見る (実測: 表どおりに当てると comma の後に大文字の文が続く所と、 先行詞の消える所が出た)。 表の行番号と記号は古くなるので、 文の中身で探し、 今の記号に読み替える。 句読点の食い違い (末尾が period なのに次が小文字の where・which、 末尾が comma なのに次が大文字の文、 句点の抜け) は [`../scripts/tex-display-punctuation.py`](../scripts/tex-display-punctuation.py) が列挙する (display を macro で書く原稿は `--display-macro al`)。 文を分ける pass でも、 終えた後に 1 回回す (実測: 盲検と AI の監査を通った原稿に、 period の後を小文字の where・which で続ける所が残っていた)。 display の中は式なので、 散文の側を直す
- (i) <a id="carry-provenance-comments"></a>**移す文の注**: 移す文に付いた `%` の注 (根拠の note・検算の script・裁定の記録・「こう書かない」 の注意を指す行) も、 文と一緒に移す。 節や付録を消す手術で文だけを残る側へ移すと、 注は消える節と一緒に消え、 移した文の根拠と書き方の制約を後から辿れなくなる (実測: 消す節の注にだけ、 移した 1 文の検算の script と言い方の注意が残っていた)。 移した先には、 どこから写した注かを 1 行添える。 消す範囲の `%` の行を数え、 写したか・要らないかを 1 本ずつ決める
- (j) <a id="addition-falsifies-back-reference"></a>**先行詞の側への加筆**: 後の文が前の段落の全体に述語を掛けている形 (「上の比較はどれも X を含まない」「these values are all …」「none of the cases above …」) は、 前の段落に別の種類の項 (X を含む値・別の条件の場合) を 1 つ足しただけで偽になる。 後の文は 1 字も変わらず文法的にも読めるので、 その文を見ない直しの diff には現れない。 **手術の規模に依らず、 加筆 1 回でもこの項を当てる** = 値・場合・例を足した turn で、 足した段落を後から指す文 (above・these・all・none・the comparisons・the cases) を探し、 その述語が足した項にも当たるかを確かめる。 当たらなければ、 指し先を名指しに直す (`Fig.~\ref`・`Eq.~\eqref`・節の番号) か、 述語を足した項を除く形に言い直す (実測: 査読の指摘で前の段落に別の種類の値を並べた直しのとき、 後の文の「上の比較は X を含まない」 はそのまま残り、 指し先は図の比較だけになった。 後の通読で「指し先が一読で分からない」 と指摘されるまで残った)

出力は「sweep した class と範囲 / NOT した範囲 / 確信境界」を明示し、「✓ pass」で終わらせない。

**なぜ規約にするか:** 手術後の再点検は書き手の delivery loop に何も返さない (文面は完成して見える) ため構造的に落ちる ([`convention-design-principles.md#motivated-substitution-trap`](../docs/convention-design-principles.md#motivated-substitution-trap) の verification family)。**実例 (2026-08、該当 private paper repo):** appendix→本文の大型昇格 + 1 文単位 rework の 1 日で本 class のエラーが複数 born (偽 counterpart 主張・先行詞なし指示語・方向語の残骸・偽の二物・接続詞の孤児化・偽因果分詞・根拠二役)。standing の数式 audit fleet の事前捕捉は 0。一方、人間の指示で回した directed sweep は 2 回とも実捕捉 = **欠けていたのは能力でなく自発 trigger**。うち最重の 1 件は物理的に偽の主張で、近似の最低次では区別されない 2 量の取り違えが「counterpart」圧縮で生まれ、(e) の display 化 → 実計算で露呈した。台帳の質は予防にならない (同日の commit message は原文/読みの問題/根拠を 1 件ずつ記録する品質だったが、全て修復時の記録で生成時には効かなかった) — 効くのは**書いた pass と別の pass** による列挙・照合であり、その最小形が本 sweep。

**隣接 anchor との分担:** [`#statement-placement-check`](#statement-placement-check) の孤児文検査と class (a) は部分重複する (あちらは配置時 trigger、こちらは手術時 trigger — どちらが先に発火しても同じ検査に落ちる)。強副詞 (never / only) は [`#claim-strength-three-tests`](#claim-strength-three-tests)、裸の exactness 動詞は本 anchor (e) が受け持つ。理解更新起因の旧語彙は [`#stale-framing-sweep`](#stale-framing-sweep)。

**機械化の境界と defer:** 真理判定は機械化不能 (LLM / 人間 verify)。候補列挙 (checklist 語彙を含む文の enumeration) は grep 可能だが helper script 化は defer — un-defer trigger: 規律のみで 1 手術 event を回して列挙漏れが出たら。verbatim 移動の**検算**は [`scripts/verify-verbatim-move.py`](../scripts/verify-verbatim-move.py) (2026-09-13): 消えた行がすべて移動先の追加行として現れるかを多重集合で数える。 同じ file の中の MOVE も数え、 `MOVE:` と名乗った commit の直後に `--rev HEAD~1..HEAD` で回す (書き換えが混ざっていれば、 その行を名指しして exit 1)。 文書をまたぐ移設 (付録を別論文や補足へ) では、 label の参照の切れと class (b) の入れ物の語を、 移す前に [`scripts/latex-split-deps.py`](../scripts/latex-split-deps.py) が列挙する (手順 = [`latex.md#companion-paper-split`](latex.md#companion-paper-split))。 ほかの class の列挙の defer は変わらない。 commit を止める常設の gate (宣言済み例外 list 方式) は引き続き defer — un-defer trigger: 規律下でも move+rewrite 複合 commit が再出現したら。standing の常駐散文検出器は作らない (柔軟束縛語は正当使用が圧倒的多数で、真理判定なしの常駐 flag は FP 洪水になる — 列挙は sweep 時 on-demand に限る)。

## <a id="referent-and-scope-pinning"></a>指示対象と射程を文面で固定する — 書き手には自明な係り先ほど読み手は取り違える (2026-09-13)

[`#relocation-rebinding-sweep`](#relocation-rebinding-sweep) は文脈手術で**束縛が壊れる**ときの sweep。こちらは**新しく書いた文**で、係り先・射程が最初から一意でない形。著者の通読 pass (1 日 40 pass) で「何を指してるか分からない」「曖昧」と止まった箇所の多くは、下の表の先頭 7 形のどれかだった (同日の裁定の残りは冗長・段落構成・呼称・脚注の位置などで、この節の対象外)。

| 形 | 実例 (2026-09-13) | 処方 |
|---|---|---|
| **指示語・対語の先行詞** | `the former`、`for either field`、`these combinations`、`each line`、`between the two schemes` | 名詞か式番号で言い直す (`Only $A_\mu$ enters …`、`the left-hand sides of Eqs. (N)–(N+3)`、`between minimal subtraction and a hard cutoff`)。対語は 2 項が同じ文に在っても、間に修飾が挟まれば崩れる |
| **前置の限定句が等位の後半まで掛かる** | `In scheme A the divergence appears as a pole …, and the coupling is fixed at the scale μ` (後半まで scheme A の話に読める) | 限定句を掛けたい文だけに置き、文を切る。後半は別の文で主語から始める |
| **射程語 (反対称化・trace・部分) の範囲** | `the totally antisymmetric part` (微分の添字まで反対称化するかで別の量になる)、`the trace` (どの 2 添字の縮約か) | 記号で書く: `$X_{[abc]}$`、`the trace $X^{a}{}_{ba}$`。語は定義の場で 1 回だけ |
| **display の行位置** | `the second line of Eq. (N)` (式の改行が変われば黙って別の項を指す) | 項の名前か項の順番で呼ぶ (`the two mass terms of Eq. (N)`)。 [`scripts/check-paper-prose.py`](../scripts/check-paper-prose.py) の P が `… line of` / `in the … line` を列挙する |
| **排他・必然の modal** | `must be generated by quantum effects`、`only through quantum effects` (「古典的に消去しても同じ項が出る」 という既知の反論を招く) | 論文が既に引いている線引きの語 (`of its own`、`at tree level`) を残して、事実を平叙で書く。排他を言う必要があるのは序論の定義の場だけ |
| **結論が依存する選択を落とす** | `here these coefficients are outputs of the one-loop computation` (別の結合の選び方なら自由パラメータ) | 同じ文に選択を付ける (`here, for the minimal choice, …`)。同じ主張の他の出現 (abstract・結語) を grep して射程を揃える。 ⚠️ **「X が与えられれば Y は決まる」 型の構造の主張には付けない**: 選択を逆にしても真なら (`within this basis, the input fixes the output with nothing left free` は、 input の係数が別の選び方で決まっても成り立つ)、 限定は係数の値を言う上流の文に置けば足りる。 判定 = 選択を逆にして文がまだ真か |
| **標準的な操作を必然と読ませる** | `Once the auxiliary field is eliminated by its equation of motion, …` (本稿の立場ではその場は運動項を持ち、 補助場でない) | 条件文にし (`In the standard treatment, where the field is auxiliary and eliminated, …`)、本稿の変数での対応物を言う |
| <a id="one-comparative-two-directions"></a>**1 つの比較語に、 向きの違う 2 量を掛ける** (後日の追加) | `A lies below B by Δ in x and by a factor f in y` (y は A の方が大きいのに、 `below` が y にも掛かって読める) | 量ごとに向きの語を置く (`below B by Δ in x and above it by a factor f in y`)。 圧縮した比較文は、 量を 1 つずつ表・図の数値と突き合わせて向きを確かめる。 主語も数字も合っているので、 書き手も読み手も前半の向きのまま後半を読み、 文単位の通読を何度重ねても残る (実測: 概要・序論・結語の同じ文に残っていた) |

**How to apply**: 書いた段落を、代名詞・`former/latter/either/both/the two`・前置の `In … ,`・`part/trace/sector`・`must/only/once`・比較語の後の `and by` (`below/above/larger/smaller … and by …`) の 6 語群で 1 回ずつ引き、各 hit の係り先を 1 語で言えるか確かめる。言えなければ上の処方。 `check-paper-prose.py` の P は位置語 (`above/below/former/latter/… line of`) だけを機械で列挙し、係り先の真偽は読む側の仕事。

**なぜ別節か**: relocation sweep は「前は正しかった束縛が壊れた」 を探すので、新文には発火しない。こちらは書いた瞬間から一意でない形で、書き手は自分の意図で補って読むため自分では気づかない (同日、 1 文を 3 回書き直してまだ「前置詞句が何に掛かっているか分かりにくい」 と戻った例がある)。

## <a id="quotation-provenance"></a>引用の出所を「生成」と「転記」で区別する (2026-08)

原稿の引用が **画像 (書影・スキャン・写真) からモデルが起こしたもの**なら、 それは転記ではなく
生成で、 語の置換・要約・**原文に存在しない引用の創作**・典拠の年の創作が申告なしに混じる。
主張の土台が引用や典拠の年である限り、 これは文体でなく**主張の検査**の対象。

- load-bearing に使う前に全引用を原本と 1 対 1 照合し、 照合済み / 未照合を表で残す
- 孫引き (= 一次資料を二次文献経由で引く) は本文側にも経路を書く。 後で原典に当たれないと
  分かったときに傷が浅い
- 手順・失敗の型・解像度規律・「原典を持つ人が直してきたら自分の生成物を先に疑う」 は
  [`photographed-document-transcription.md#quotation-extraction`](photographed-document-transcription.md#quotation-extraction) が正本

## <a id="assumption-dependent-claim-framing"></a>未証明の仮定に主張が依存する時の framing (3 層勾配 + 無仮定 floor + 不確実性→要求仕様) (2026-09)

paper の中心機構が「未証明の仮定」 (例: あるコヒーレンス・対称性・スケーリングが維持されること) に依存すると判明した時、 主張の書き方を修辞でなく構造で決める:

1. **主張を 3 層の強度勾配に分類する**: ① 無条件に守れる定量結果 (条件を明示して) / ② 仮定を明示した上での条件つき結果 (「we show X」 でなく 「X, provided that ⟨仮定⟩」 の様相) / ③ 仮定の成立条件そのものの画定を **結果として** 提示 (= 弱点の告白でなく「問題を初めて正しく定式化した」 という寄与)。 referee に発見させると致命傷になる緊張関係は、 ③ として自分の言葉で書けば domain of validity の宣言になる。
2. **無仮定 floor を先に確保する**: 仮定が倒れてもシナリオ / 模型が生き残る fallback (例: 劇的な機構が働かなくても素過程だけで最低限が成立する) が存在するなら、 それを条件つき主張より**前**に置く。 これで「仮定 1 枚に全体重」 の all-or-nothing 構造が「安全な床 + 上振れ」 に変わり、 仮定への攻撃が paper 全体に波及しなくなる。 floor の数値は仮定側とは独立に検算しておく。
3. **不確実性は防御にならない — 要求仕様に変換する**: 「見積もりには N 桁の不確実性があるからどちらもあり得る」 は paper の言葉にすると「機構は未定量化」 という自白。 正しい変換は「成立条件は ⟨定量条件⟩、 すなわち仮定は ⟨具体量⟩ を届けなければならない」 という**要求仕様**の陳述。 その際 knob の**非対称性**を必ず検査する: (a) 動かせる knob が係争中の仮定そのものなら、 それを回して gap を閉じるのは circular / (b) 敵対側のレート (仮定と独立に決まる量) は knob で動かない / (c) 時間発展で条件が改善・悪化する trend があれば両側 fair に書く。
4. **前身 paper から輸入した増幅率・レートは、 その前提を自分が撤回した瞬間に失効する**: 自分たちの先行論文の「機構 A で増幅された率」 を、 本 paper で機構 A を無効と示した後にそのまま引き継ぐと自家撞着。 裸の率から組み直す (= [#stale-framing-sweep](#stale-framing-sweep) の系譜間版)。
5. **絶対形の不在主張 (「X は起きない」) は定義争いを招く**: 定義に幅がある現象 (共鳴・相転移等) は 「機構として効かない (ineffective)」 + 冒頭で定義 + 適用条件、 の 3 点セットで書く (= [#claim-strength-three-tests](#claim-strength-three-tests) の変種)。

起源: ある private paper で、 中心機構が未証明の仮定に依存 + 素朴な桁見積もりで分が悪いと判明した際の再投稿 framing 決定。 3 層勾配 + 摂動 floor + 「⟨量⟩ ≳ ⟨閾値⟩」 型の要求仕様変換で、 過去の査読で反復された批判を条件の画定に転換した。

## <a id="moving-observational-baseline"></a>観測制約が動いている・係争中のときの baseline 規律 (2026-09)

観測の許容域 (例: CMB の n_s–r 面) が実験間で係争中 / 直近に更新された分野では、 「どの region を使ったか」 自体が結論を変える入力になる。 投稿前に:

1. **使っている許容域の鮮度を明示的に問う** — 原稿・先行自著から継いだ数値は数年前の legacy であることが多い。 「複数実装が一致」 しても全実装が同じ古い region を仮定していれば region 依存性は未検査 (= 実装独立性と入力独立性は別物)。
2. **複数 region で計算し、 region 非依存の不変量を抽出する** — 例: 「排除/許容」 は region で反転しても「緊張が制御パラメータの単調関数」 は全 region で成立する、 という形の主張に組み替えると、 観測論争の決着を待たずに書ける。
   ⚠️ 派生 trap: 「データが機構 A を機構 B より favor する」 は、 パラメータ空間の測度 (窓幅 = 事前体積、 Occam 因子) を実際に計算していない限り書けない — 両機構に許容点が残るなら頻度論的には無差別で、 referee に一撃で返される。 defensible な形 = 「観測は遅い機構を fine-tuned な corner に confine し、 速い機構は窓を reopen する」 という**彫刻の記述** + 未確立の機構には条件法 (would)。
3. **baseline の採用は物理でなく著者判断** — 採用理由 (先行自著との連続性・係争の両側の存在) を明文化し、 不利な region での帰結 (模型全体の緊張を含む) を**自分の言葉で先に書く**。 直近の観測更新は referee が最初に引く文献であり、 沈黙は一撃で見つかる。
4. **「係争中」 と書くなら中身と出典を 1 文で書く** (2026-09-02 追記) — 「still debated」 だけでは referee に「誰が何を」 と返される。 形 = 「その組合せは標準模型を仮定するが、 同じ測定は CMB と合わせると ⟨代替模型⟩ を ⟨Nσ⟩ で好む [測定 collaboration 自身の結果]」 + 「よって baseline はそれ抜き、 込みは completeness のために併記」 の 2 文。 user の問いは 4 段で進んだ (追加の data を入れるとどうなるか → 係争中なら許容 → 本文にそう書いてあるか → どう係争中かの中身が要る)。 沈黙 → 無根拠の一言 → 出典つき 1 文、 の 3 段を最初から最後の形で書く。

起源 (2026-09): ある private paper で、 独立に書いた複数の実装が全て数年前の baseline を継いでいたことが、 許容域の鮮度を問う user の一言で発覚。 直近の更新群 (逆向きに引く実験が併存) の複数 region で引き直した結果、 baseline での結論が region によって定性的に動いた — 不変量 (緊張の単調性) だけが全 region で生存した。

**追補 (2026-09、 動く基線の下での主張の型)**: ① baseline は 1 つに固定せず「現行の主 data set を主、 旧 data set を比較、 係争中の拡張 data set 込みは注記」 と列挙する ② 絶対文 (「dataset X は模型を Nσ で排除」) は中心値が 1σ 動けば死ぬ。 相対文 (「緊張は制御 parameter の単調関数」「2 つの history の差は $\Delta\chi^2$ でこの範囲」) と data 非依存の予言 (一方の観測量を固定したときの他方の差・比、 到達可能な下限) で書く ③ 現状の data との比較は付加情報として節末・abstract 末尾に置く。 起源事例 (2026-09、 private paper repo): 「Nσ 内に残るのは片側のシナリオのみ」 を joint 2D で検査したらその側も外だった → 主張の型ごと差し替え。

## <a id="input-freshness-audit"></a>投稿の前に、 表の入力の鮮度を行ごとに確かめる — 解析の日付は入力の締めではない

測定や総説を読み込んだ表 (比較の表・結合・診断の一覧) は、 解析を回した日が新しくても、 入力は総説の版や編集物の締めで止まっている (実測)。 上の節が基線の取り方を扱うのに対し、 ここは表の 1 行ずつの入力を点検する手順。

1. **締めを読む** — data file から、 どの総説のどの版か、 一番新しい入力はいつかを書き出す。 解析の日付や file の更新日で代えない
2. **3 か所を探す** — (a) 総説の新しい版で置き換えられた項 (同じ実験の更新) (b) 同じ観測計画の後継 (c) 新しい計画。 検索の語と見た範囲を行ごとに書く。 題名の検索で止めない ([`web-tools.md#literature-search-apis`](web-tools.md#literature-search-apis))
3. **足すのと置き換えるのを分ける** — 同じ実験の更新を足すと同じデータを 2 度数える。 手法の違う低精度の測定は足しても重みが無いので、 足さない理由を書く
4. **値の身分を分ける** — 総説が採った値 / 査読済みの論文 / 査読前 / 予備結果 / 同じデータの再解析。 行の判定は総説の値で出し、 残りは感度として並べる。 再解析は値より小さい誤差が効くことがあるので、 値だけ替えた場合も回す
5. **編集物の誤差を原論文の総誤差と照合する** — 較正の基準を固定した条件つきの誤差が、 編集物では総誤差のように載っていることがある (実測)。 重みは誤差の 2 乗で効くので、 1 点の読み違いが行の結論を決めることがある
6. **先に印字を再現する gate を通す** — 探索の script は canonical の入力を変えず、 同じ関数で印字の値を再現してから新しい値を足す。 許容は印字の桁に揃える (緩い gate は再現を示さない、 実測)。 総説の本文に書かれた数 (「この測定も足すと平均は X」 の類) が今の入力で再現しないときは、 総説の版の更新で置き換わる前の入力でも回す = 入力の置き換えの後も、 本文の文が前の版の数のまま残っていることがある (実測)。 実験間の相関を入れた結合の印字は、 相関を持たない手元の入力では再現できない = 入力の値を listing と照合するのを門にし、 手元の素の平均との差を数で書く (許容の幅で合わせない)。 <a id="maintained-compilation-gate"></a>Web で保守される集成 (測定の一覧の頁) から、 その集成を出した論文の統計を再現するときは、 論文の時期の版を Web アーカイブから取り、 今の版と行ごとに比べて、 値の訂正 (頭書きの訂正の記録と照らす) と、 論文が書いていない束ね方 (どの節を表の 1 行に束ねたか) を分ける (実測: 値の違いは 1 行の誤差の訂正だけで、 残りの不一致は束ね方の書かれていない行だった)。 印字の桁で出ない行は計算の前に理由と一緒に記録に書き、 門はその行を許容の幅で合わせずに差を数で出す (再現を示すのは印字の桁で出た行だけ)。 門の数と入力の点数は本番の入力を作る道具で数える = 下調べの code で数えると、 見出しの読み方の違いで点数がずれ、 その集まりを落とす理由を誤って書く (実測: 数字や引用符を含む見出しを節と読まない下調べの parser が、 その節の行を前の節に数えていた)。 総説の本文から手で写した値は、 写しの text の行番号を値に添え、 その行に印字の文字列があることを門で確かめる
7. **1 点ずつ動かす** — 全部を替えた結果だけでなく、 1 点ずつ替えた表を出す。 分布の形で型を分ける指標は 1 点で閾値を跨ぐので、 どの 1 点が判定を動かすかが分かる形にする
8. **判定は 3 段** — 変更なし / 数が少し動く / 読みが変わる。 編集物の行を日付つきの読みとして残すか作り直すかは著者の判断なので、 両方の場合に変わる箇所を出す
9. <a id="reanalysis-value-versions"></a>**査読前の論文から取った値は、 値の版 (vN と表の番号) まで記録し、 使う日に最新の版を引き直す** — 前の版の表の値を、 著者自身が後の版で改めていることがある (実測)。 同じデータの再解析が 2 本以上あるときは、 要旨だけで並べず、 互いを比べている節 (「ほかの測定との比較」) を読む = 片方がもう片方の値を再現し、 差の出どころ (入力の取り方・規約) を書いていることがある (実測: 要旨だけを読んだ記録が 2 つの値を対等に並べ、 一方の本文はもう一方の値の作り方を正していた)。 古い版の値で計算した表が残るなら、 改訂を注に書き、 その値に頼る行 (最小値・最大値の組) を名指す

## <a id="input-fix-propagation"></a>表の入力を直した後の波及 — 数の照合表が見ない所

上の節の点検で入力を 1 点でも直したら、 印字の数を照合表で合わせるだけでは足りない。 照合表は登録した数しか見ない (実測)。

1. **較正の元が入力の複写でないか** — 合成 ensemble の誤差の並び、 中心の固定値、 検査の基準値が入力から来ていれば、 較正の率は全部動く。 率を持ち越さず回し直す。 基準値の定数は定義の 1 か所に置くか、 test で入力と照合する
2. **数でない主張は別に引く** — 「どの閾値でも安定」「どの場合も N 以上」 のような文は、 数の照合が全部通っても偽になれる。 語で原稿を引いて 1 文ずつ計算し直す (実測: 安定の文が成り立たなくなり、 回帰 test の失敗で初めて分かった)
3. **感度の表は基準を替えたら作り直す** — 1 点替えの判定は基準の入力に依る。 前の基準の表を持ち越すと、 新しく判定を動かす点を見落とす (実測)
4. **感度の文は、 根拠にしてよい入力の集合の上で計算する** — 全部の組み合わせの最小値には、 本文の根拠にしないと決めた値が入っていることがある。 集合を決めてから最小値を出し、 どの入力の組かを行ごとに記録する (実測)
5. **判定が保たれても余裕を書く** — 分類の行が変わらなくても、 閾値からの距離は大きく減ることがある。 距離を記録し、 減ったら本文の読みに反映する
6. **注記の位置を見る** — 文字の位置を固定値で置いた図は、 点が動くと重なる。 作り直した図は画像で 1 回見る
7. **対照 (foil) も入力に依る** — 規約の違いを示す対照 ([#printed-number-registry](#printed-number-registry) の 4) は、 新しい入力で 2 つの規約が同じ印字に丸まり、 分けなくなることがある (実測: 非対称誤差の扱いの対照が、 入力を 1 点替えると印字と同じ値になった)。 入力を直したら対照を全部回し直し、 分けなくなった対照は理由を書いて外す。 直す前の入力そのものも対照にする = 古い入力では新しい印字が出ないことを、 動いた数ごとに示す (当て忘れと、 古い入力が混ざった計算を捕まえる)
8. <a id="shared-tool-fix-impact"></a>**直したのが入力でなく共有の数値の道具 (積分・峰の判定・格子) のときも、 登録表の全件で前後を比べる** — 道具の関数を、 元のものと直したものに差し替えた 2 つの process で登録表を全部評価し、 一致の印だけでなく再計算の値を全部並べる (値が動いた行と、 印字の桁で一致が変わった行を分けて書く)。 共有の関数は思わぬ数に効く (実測: 事後の平均と sd を出す積分の直しで、 その sd が決める自動の格子の範囲を通って BC の値も動いた)。 差し替えた関数の呼び出しごとに前後の値を記録すると、 どの入力で最も動いたかが分かる。 印字の桁で変わる数が出たら、 道具は直さずに報告する (原稿の数をどうするかは著者が決める)。 <a id="shared-tool-fix-all-callers"></a>登録表の外の呼び出しも比べる = 道具を呼ぶ全部の呼び出しの出力の全精度の写し (JSON) と、 数を印字する道具の標準出力を、 直す前と後で取って差を出す (登録表の数が 1 つも動かなくても、 登録表に無い呼び出しで値が動くことがある = 実測)。 動いた値が、 独立の方法 (許容を小さくした同じ積分・別の積分の仕方) と新しい値の一致で前の値の誤りと分かり、 どの記録にも印字の桁にも出ないなら、 直しを残し、 前の値・新しい値・独立の値と戻し方を記録に書いて報告する (実測)。 道具の誤りそのものの見分け方 = [`scientific-computing.md#quadrature-tolerance-units`](scientific-computing.md#quadrature-tolerance-units)・[`#adaptive-quad-marginal-noise`](scientific-computing.md#adaptive-quad-marginal-noise)。 <a id="return-value-readers-before-nan"></a>ある条件で数が定義されない (事後分布が正規化できないなど) ので数を出さないと決めたときも、 共有の道具の戻り値を nan に替える前に、 その戻り値を読む呼び手を探す (repo の全部の呼び出しと、 並列の session が計算の前に固定した決めごとの file)。 読む手がいれば、 戻り値の数は変えずに印 (定義されるか) を足し、 数を出さないのは表を印字する側で行う = 戻り値を nan にすると、 読む手の計算が黙って nan を運ぶか、 計算の前に固定した出し方が変わる (実測)。 前後の比べる道具も nan を変化として数える (nan はどの数とも比べて偽になり、 相対の差を取る比べ方では「変化なし」 に化ける = 実測)
9. <a id="row-selection-ripple"></a>**行を足す・外す・行の印を変えたら、 行を選ぶ規則を通した波及を見る** — 下流が量ごとに 1 行を選ぶ形 (「ある指標が最大の行、 同点なら先の行」 など) だと、 触った行だけでなく、 同じ量の別の行の扱いが変わる。 前からある行と同じ組・同じ値の行を足すと同点になり、 規則が足した行の方を選び、 その行が後の段の条件 (比べる相手の値がある、 など) をみたさなければ、 量ごと集計から落ちる。 足した行を「表には残すが集計から外す」 と決めても、 選ぶ段がその印を見なければ同じことが起きる (どちらも実測)。 行の扱いを決める前に、 前の入力と新しい入力で下流を回し、 量ごとに「選ばれた行」 と「集計に入ったか」 を並べて、 変わった量を 1 つずつ読む。 合計の件数だけを見ない = 増えた量と落ちた量が打ち消し合う (実測: 合計は増え、 落ちた量は量ごとの一覧を比べて初めて見えた)。 「この行は集計に入っている」 と書くときも、 行の状態の欄 (「使える」 の印) でなく、 選ばれた行の一覧を読む = 状態の欄は、 選ぶ前の母集団に在ることしか言わない (実測: 状態の欄だけを見て「入っている」 と書き、 選ばれていたのは同じ量の別の版の行だった)。 同じ組かの見分け方 = [`scientific-computing.md#same-measurement-set`](scientific-computing.md#same-measurement-set)

## <a id="named-measurement-needs-physics"></a>結合の中の 1 測定を名指す前に — 数だけで疑わない、 規則と公式の処置の食い違いは入力の締めから見る

測定の表を読むとき、 抜くと結論が閾値を跨ぐ 1 点を見つけると、 その点を「調べるべき」 と名指す案を出しやすい。 根拠は数だけで、 結果を見てから選んだ点なので、 主張としても選択としても弱い (実測)。

1. **抜く前に物理を言う** — その量の真値がいくつあるか、 「中心が 2 つ」 が物理として何を意味するか (新しい現象か、 片方の群に共通の系統誤差か)、 手法の群がどちら側に散っているかを先に書く。 不一致の軸が群の間でなく同じ群の中にあるなら、 その群を 1 つの陣営として数えた差は読みにならない
2. **結果を見てから選んだ 1 点を名指さない** — 全部を 1 つずつ抜いた幅で書く。 1 点を名指すのは、 再測定や原因の同定のような物理の根拠があるときだけ。 「抜くと差が小さくなる」 は測定を疑う根拠にならない
3. **規則と公式の処置が食い違って見えたら、 規則を直す前に入力の締めを見る** — 規則が単一の値を許さないのに公式が 1 値を出しているとき、 入力が公式より後の測定を落としていることがある。 先に [#input-freshness-audit](#input-freshness-audit) を回す (実測: 規則の問いに見えた議題が、 入力の見落としで解けた)
4. **解決の側も同じ検査に掛ける** — 新しい測定で差が閾値の下に入っても、 その 1 点を抜いた差を計算して書く。 全部残した集合の読みも並べる

## <a id="printed-number-provenance"></a>受け取った数と比較の語を本文に写す前に — 比較は発表の時点のもの、 丸めは元の値から 1 回

入力を足す・直す pass で、 下書きのノート・依頼書・原論文の文から印字の値や比較の語を受け取るときの 5 つの罠。 どれも、 受け取った文が読みやすい形をしているほど素通りする。

1. <a id="quoted-comparison-as-of-publication"></a>**引用した比較は発表の時点のもの** — 「他のどの測定より N 倍精密」「最も精密」 のような論文の文は、 その論文が出た時点の比較。 同じ表に後の測定を足すと成り立たないことがある (実測: 後から足した行との比は N 倍を下回った)。 本文に写す前に、 今の表の全行で計算し直す。 論文の主張を gate で照合するときは比べる相手を発表の前の行に絞り、 今の表の全行で言えることは別の文にする
2. <a id="round-once-from-raw"></a>**丸めは元の値から 1 回** — ノートや依頼書の 2 桁の値から 1 桁の印字を作らない。 x.x49 は x.x5 を経ると 1 つ上がる (実測)。 依頼書の「決めたこと」 の欄に書かれた印字の値も、 決定ではなく計算の写しなので、 本番の設定の元の値から出し直す。 食い違ったら元の値から丸めた数を印字し、 違えた理由を意図記録と提出に書く
3. <a id="quoted-bound-definition"></a>**引いた上限は、 それが縛る量の定義を照らしてから自分の量と並べる** — 観測の上限・将来の見込みの数は、 原典の量の定義のまま写りやすい (実測)。 並べる前に 5 つを原典で照らす: 場の規格化 (同じ作用の運動項を無次元の場で書くか正準な場で書くか)、 量の種類 (物質一般の結合か、 特定の天体の電荷か。 重力の定数の差の上限も、 二体の力学・背景の膨張・光の伝播で縛る有効な定数が違う = 結合への換算は対応する定数で。 結合関数の曲がりが大きいほど差が開く)、 統計の水準 (90 % の credible か 1σ の Fisher の見積もりか)、 値の役 (原典がその値を結論の範囲として論じるか、 計算を限った上限か、 例示か = その節の文で確かめ、 「原典が考えた値」 と一括りに書かない。 計算を限った上限の先を、 原典が外挿で論じていることがある = 実測。 振動する場では、 上限を包絡に当てるか瞬間の値に当てるかで「許される最大」 が変わる。 上限の時期に零点が来ると瞬間の値への上限は消える = どちらかを書く。 包絡の取り方 = [`scientific-computing.md#oscillation-amplitude-by-envelope`](scientific-computing.md#oscillation-amplitude-by-envelope))、 **上限が効く scale と時期** (平坦なスペクトルを仮定して出された上限は、 どの scale が上限を決めるかを言わずに傾いたスペクトルへ移さない。 ある scale の上の平均と、 データ解析の pivot の scale のスペクトルを組み合わせる上限は、 両方の scale が地平線を出る時刻を書く。 エネルギーの割合を有効な種の数へ換算する因子は、 そのエネルギーが揃う時期に依る = 傾いたスペクトルではどのモードが効くかを先に決めてから因子を選ぶ)。 換算は原典自身の辞書 (同じ理論の別の量との関係) で 1 行の検算にし、 自分の規格化に直した値を書く。 公刊の一般形の例: スカラー・テンソル理論の天体の電荷は、 運動項を (1/16πG)·2(∂φ)² にとる無次元の場と正準な場で √2 違う。 Brans–Dicke の ω の上限が縛るのは物質の結合 α₀ = (2ω+3)^{-1/2} で、 中性子星とブラックホールの双極子の放射が測る星の電荷は、 感度 s の分だけ小さい (1−2s)α₀。 弱い重力の閉じた形は、 この星の構造の因子 (1 より小さい) を取り落とす。 2 つの文献の別名の因子が同じ量 (値の仮定だけ違う) でありうる

4. <a id="two-labels-one-parameter"></a>**1 つの量に 2 つの札 (長さとエネルギー、 など) を付け、 どちらも丸めたら、 札は入れ替えられない** — その量の高い冪で効く数は、 札の丸めの差が冪の数だけ大きくなって、 印字の桁で食い違う (例: 0.3% の丸めは、 4 乗で効く量を 1.2% 動かす)。 表と caption には計算に使った札を 1 つだけ書き、 もう 1 つは「約」 を付ける。 換算定数の丸めでも同じことが起きる ([#checker-shares-the-constant](#checker-shares-the-constant))。 印字と合わない欄を誤りと呼ぶ前に、 (a) どの札なら印字が出るか (b) 札の最後の桁を 1 つ動かすと欄がどれだけ動くか、 を見る。 値が急に変わる所や位相で決まる欄は、 札の丸めだけで最後の桁が決まらない = 札の桁を増やすか、 行を別の所に取る
5. <a id="printed-number-own-sentence"></a>**数を印字した文は、 その文の規則と隣の数だけで成り立たせる** — (a) 上限の主張 (「X % 未満」) の隣に丸めた数を置くときは、 主張を保つ向きに丸めるか丸めない値を書き、 丸めた値で不等号を評価し直す (切り上げた値で計算すると主張を越える形は不可)。 (b) 「1 段あたり f 倍に育つ: A が B になる」 のように規則と数を並べる文で、 数が文の外の因子 (別の段の倍率など) を含むなら、 その因子を同じ文に書く。 どちらも、 文の中の規則だけで数を計算し直して照らす (実測: 数そのものは正しく、 文の規則だけでは再現できなかった)

## <a id="scope-vs-epistemic-state"></a>「この論文の計算」 と「著者の認識状態」 を混同しない (2026-09)

referee に「その量は決まらないのでは」 と突かれた時、 縮退させた文が **著者が実際に知っていること**まで否定してしまうことがある。 典型形:

> The present calculation neither computes nor fixes X.

`this paper の計算では` と読めば字義的に真でも、 X が別稿・手元で既に計算済みなら、 読者は「誰も決めていない量」 と受け取る。 companion paper に載る結果を、 本稿が先に否定してしまう。

**ルール**: 縮退させるのは **claim の射程** であって **認識状態** ではない。 書き分けは 3 通り:

| 状況 | 書き方 |
|---|---|
| 計算していない | 「本稿では扱わない」 (= scope の宣言) |
| 計算済み・別稿で提示 | 「値は Ref. [X] で報告する」 (= 存在と所在を述べ、 導出だけ譲る) |
| 計算済み・本稿に載せる | 数値を印字 (⚠️ 導出のない数値は別の指摘を招く。 [#claim-strength-three-tests](#claim-strength-three-tests)) |
| 計算済み・本稿には結果の文だけ | 「計算して確かめた」 とだけ書き、**節や式を典拠として引かない** (2026-09-13: 「§N の振幅で確認」 「reported in §N」 と書いたが、 §N に振幅も確認の過程も無く、 読者が探しても見つからない。 別の段落でその事実に触れる必要が無ければ、触れない) |

**なぜ**: 論文の主張は将来の自分の論文とも整合しなければならない。 本稿で「決まらない」 と書いた量を companion で「これが値です」 と出せば、 referee が両方読んだ時に矛盾になる。 縮退は安全側に見えて、 系譜全体では新しい負債を作る。

起源: 委譲先が referee の指摘に応えて脚注を「本稿では決めない」 へ縮退させたが、 その量は手元で第一原理導出 + 独立 cross-check 済みで companion の中身だった。 著者判断で「値は存在し、 次稿で報告する」 型に差し戻し。

## <a id="dissolve-by-definition"></a>「その量は scheme / 規約に依る」 には撤退でなく定義で答える (2026-09)

「X は scheme 依存だから予言にならない」 型の指摘は、 しばしば **X が何を指すか宣言していない**ことに由来する。 この時の選択肢は撤退 (主張を落とす) だけではない。

**ルール**: 指摘を受けたら、 まず **問題の量を一意に指す言い方が存在するか**を探す。 存在すれば、 その定義を本文に書くだけで曖昧さは消え、 caveat 節ごと不要になる。 存在しなければその時に撤退する。

- 良い定義は**物理的に指させる**もの (「form factor の零運動量値」「閾値以下の漸近形」「保存量の比」) で、 手続きの名前 (「MS-bar での値」) ではない — 手続き名は scheme 依存性をむしろ確認してしまう。
- 定義が効くのは、 その点で量が**解析的**な時 (例: 質量つきループの form factor は閾値 q² = −4m² に枝点を持つが原点では解析的 ∴ 零運動量値は一意)。 解析性が無い所を定義で押し切ろうとすると、 指摘は正当なので撤退が正解。
- 定義を書けば、 同じ指摘が再来した時の応答も固定される (= 撤回でなく定義の提示)。 その応答を decision ledger に書いておく。

**なぜ**: 撤退は安全だが、 論文から情報が消える。 定義は 1 句で済み、 主張は残り、 referee の懸念も閉じる。 曖昧さの指摘を「主張が弱すぎた」 でなく「名指しが足りなかった」 と読む余地を、 常に一度は検査する。

起源 (2026-09): 上と同じ arc。 「その分離は prescription 依存」 という正しい指摘に対し、 量を物理的に指させる定義で名指すことで caveat 節を削除できた。

## <a id="title-claim-check"></a>題・副題の 4 検査 (読者語彙 / 非自明 / caveat 生存 / 統計 register) (2026-09)

giving-talks の題の基準 (主題 / レベル / 引き / 既知語、 平叙断定か疑問文) を paper に当てるとき、 再構成後の題で特に踏む 4 つ:

1. **名詞句ごとに「読者は本文なしで parse できるか」** — 著者の造語・内部略号は落とす。 典型 = 演算子の尺度と無次元結合の混同 (尺度の意味で「⟨尺度名⟩ coupling」 と書いたが、 結合自体は無次元 → 「⟨無次元の parameter⟩ of order unity」)。
2. **副題は非自明な情報を運ぶときだけ付ける** — 読者が本文を読まなくても知っていること (分野の標準的な定性事実) は副題にしない。 副題候補ごとに「これは読者に自明か」 を問い、 自明なら削るか、 観測が要求する量に置換する。
3. **題の主張は paper 自身が列挙した caveat が倒れても生き残る形にする** — 機構が実際に働くことを断定する題 (「X が宇宙を reheat する」) は、 その regime の整合性が open なら書けない。 「観測は A と B を見分ける」 型は caveat の帰趨に依らず成立する (= [#assumption-dependent-claim-framing](#assumption-dependent-claim-framing) の題版)。
4. **2σ の主張を題・abstract で「requires」 にしない** — 忠実な形は「within two standard deviations the data leave only X」。 別 baseline で対抗シナリオが生きているなら「requires」 は偽 (= [#claim-strength-three-tests](#claim-strength-three-tests) の偽検査。 対抗シナリオが残っていないかを問う user の一言で発覚)。
5. **否定語で始まる複合名詞は hyphen で結ぶ** — 英語の「No X does Y」 は「Y する X は無い」 (全称否定)。 「X が無いこと」 を名詞化した「No-X」 を主語にするなら hyphen が意味を担う: 合成例 "No-collision term dominates the sum" と "No collision term dominates the sum" は逆の主張。 冠詞を落とした題ほど滑りやすい ("The no-X …" なら誤読しない)。 "Non-" / "Zero-" / "Null-" を頭に置く題も同じ検査。
6. **冠詞は題の形で決める** — 名詞句の題は頭の冠詞を落とす慣例 (「Decay rate in …」)、 副題が主語 + 動詞の文なら冠詞を残す (「The decay rate decides」。 落とすと見出し語になる。 複数形の一般名詞 「Black holes are stable」 だけは無冠詞で文になる)。 無冠詞にしたいなら文を名詞句に変える。

起源 (2026-09): 再構成中の private paper で題を何度も回して確定した session。 却下理由は上の 4 検査にそのまま対応した (無次元量に尺度の語 / 副題が自明 / 「requires」 は統計的な過大表現 / 機構の断定は整合性が未解決)。 確定形 = 「A vs B in ⟨model⟩: The ⟨observable⟩ can tell」 (疑問の形をした平叙断定、 "can tell" が現状の分離の強さに忠実)。 却下案は原稿 header に理由つきで温存する。

## <a id="characterization-vs-derivation"></a>「導出」 と「特徴づけ」 を混同しない + 表現 (座標) を定義や公理の位置に書かない (2026-09)

**症状 1 — 導出に見える特徴づけ**: 「自然な要請 Y を置くと理論 X しかありえない」 型の主張は、 Y の中に X の物差しが既に入っていることが多い (例: 「量子測定より識別性能の高い測定は無い」 という要請は trace 距離 = 量子の物差しを先に借りている)。 このとき言えているのは **X の身分証** (= X と同型でないものは Y を満たさない、 iff の特徴づけ) であって **X の導出** (= X を知らない前提から X が出る) ではない。 3 検査: (a) Y の文面に X 固有の量 (距離・norm・構造) が入っていないか / (b) Y を満たす X 以外の model が無いことは定理か、 それとも Y が X を言い換えただけか / (c) 「なぜ X か」 に答えているか、 「X は他と混ざらない」 に答えているか。 書き方は 「X の身分証」 と明示し、 「導出」 「当たり前の仮定から」 を使わない。 出典 = 一般確率論の量子論特徴づけ (状態識別の性能上限) を教科書序章に引く場面の 2026-09-06 検討 (owner「大したことは言えてない気がしてくる」 → 言えること = 非 X model は隠れられない / より弱い上限では足りない / 1 個の量で検証可)。

**症状 2 — 表現を定義に昇格させる**: ある対象の便利な座標 (Bloch 球、 密度行列の書き換え、 特定の基底) を 「状態の定義」 や 「公理」 の位置に書く。 層を分ける: ① 定義 (何を状態と呼ぶか、 例: 測定統計の同値類) / ② 観測事実 (その表現に何個の数が要るか) / ③ 公理 (許される値の集合の形、 確率の関数形) / ④ 道具 (絵、 座標、 記法)。 ④ を ① や ③ の位置に書かない。 ④ の寿命 (2 準位限定の球、 有限次元限定の行列) が別の記法の導入時期を決めるので、 「いつ ρ を出すか」 は好みでなく道具の射程から決まる。 owner 指摘 2026-09-06 「Bloch 球は単なる道具では」。 隣接 = [`#claim-strength-three-tests`](#claim-strength-three-tests) (強い言明の偽 / generic / tautology)、 [`#dissolve-by-definition`](#dissolve-by-definition)。

## <a id="uniqueness-claim-exhaustion"></a>「X だけが届く」 型の唯一性主張は列挙表 + 前提 + regime 整合で支える (2026-09)

題や abstract が「この機構 / channel だけが条件を満たす」 と言う瞬間、 それは定理でなく**列挙の主張**になる。 user の一言「本当に確実に確認されてるの？」 に答えられる形を先に用意する:

1. **前提を列挙する** (場の内容 / 背景場の値 / 線形化 / パラメータ範囲)。 「他に無い」 はこの前提の下でしか言えない。
2. **候補を全部表にする** — 各 channel に「条件に届くための要求値」 と「届かない理由」 を 1 行ずつ。 理由は数値 (要求値が模型の妥当領域の外) か構造 (保存流への微分結合は位相回転で消える / fermion は Pauli で指数成長しない / 重力は (m/M_P)² 抑制) のどちらかで書く。
3. **唯一の候補が要求される regime を、 模型の他の場所で整合させる** — 例: 結合 O(1) が必要と出たら、 その値が模型の別の時期・別 sector (有効結合の値等) をどう変えるかを検査。 未解決なら共著者への問いとして note + 原稿の著者注に残し、 題はその帰趨に依らない形 ([#title-claim-check](#title-claim-check) 3) に落とす。
4. **閾値の精度を書く** — 線形化で出た閾値には 2 次項 (例: 場の再定義で現れる項の変調) が O(1) で効くことがある。 「≳ O(1) の閾値」 は桁の主張であって小数 1 桁の主張ではない。

起源 (2026-09): 同 private paper。 候補 channel を走査して 1 つだけが条件に届くと結論した後、 user の確認質問で前提と弱点を列挙する監査 note を切り、 題を「機構が起きる」 型から「観測が 2 つの機構を見分ける」 型に降ろした。

## <a id="second-example-refine"></a>二例目が出たら refine

将来別 paper で同様の audit を実施したら、 script を `claude-config/scripts/` に generic 化、 本 convention を refine。 現状は 該当 private paper repo で完結。

## <a id="box-test-vs-joint-posterior"></a>「$n_s$ が ±2σ 内 ∧ $r$ < 上限」 型の 1D box test は joint 領域を過大評価する — 縁に居る模型は公開 chain で 2D 判定 (2026-09)

**Pattern**: 2 つの観測量への制約を「各 1D の ±2σ / 95% 上限を独立に満たす」 で判定すると、 模型が片方の上限の縁 (例: $r$ の 95% 上限付近) に居るとき許容域を過大評価する。 joint posterior の 95% 等高線は角で切れており、 1D box の角は 2D では外。 起源事例 (2026-09、 private paper repo): 1D box で開いていた parameter 窓の大半が joint 2D で閉じ、 それに依っていた中心主張が消えた。

**Fix**: (1) 公開 chain / 等高線点列 (観測論文の著者 repo に `contour_lines/` `chains/` があることが多い) で各模型点の信用水準 $C$ (= その点を通る HPD 等高線) を計算し、 軌跡上の最小値で判定する。 (2) **基線を混ぜない**: $n_s$ を dataset A (BAO 無し) から、 $r$ の上限を dataset B (BAO 込み chain 由来) から取ると、 存在しない組合せで判定している。 (3) tail の信用水準 (99.9x%) を 0.01% 刻みで引用しない — 65k sample の KDE は手法で 0.05–0.13% 動く。 2 自由度の $\Delta\chi^2$ か「$\gtrsim99.7\%$」 に丸める。 (4) 等高線への「距離」 は物理的に意味のある軸に沿って測る ([`scientific-computing.md#contour-distance-axis`](scientific-computing.md#contour-distance-axis))。 (5) 図から起こした等高線の精度は線幅 (~0.001) なので、 それ以下の「接触」 判定はしない。 (6) **引く中心値・上限の出典と data の組み合わせは、 その値を表・式・キャプションで出している頁で確かめ、 組み合わせの label もその頁の語で書く** — 拡張模型の論文は基本の模型の値を companion の論文から引くだけのことがあり、 abstract の上限 (その実験単独の likelihood) と図の組み合わせ (他の data を足したもの) の上限は別の数になる (実測: 同じ論文の 2 つの 95% 上限が別の組み合わせの値だった)。 (2) の「基線を混ぜない」 は、 この確かめの後でしか判定できない。 表の値は語の座標で行と列の見出しに結び ([`office-automation.md#pdf-table-layout-aware-reading`](office-automation.md#pdf-table-layout-aware-reading))、 照合の script には列や頁を入れ替えた foil を入れる。 図の軸の量は [`scientific-computing.md#figure-vector-extraction`](scientific-computing.md#figure-vector-extraction) の「軸の量は図の軸ラベルで読む」。

## <a id="threshold-is-not-regime-onset"></a>近似が破れる閾値は、 反対 regime の始点ではない (2026-09)

**Pattern**: 「パラメータ $X\gtrsim x_0$ で narrow-resonance の式が使えなくなる」 を「$X\gtrsim x_0$ で broad / tachyonic 共鳴が起きて速く終わる」 と読み替える。 前者は記述の限界、 後者は別の力学の主張で、 後者には独自の根拠 (成長が完了する条件、 膨張との競争) が要る。 起源事例 (2026-09、 private paper repo): 閾値の上を「瞬時に完了する」 と同一視して観測の結論の核にしていたが、 盲検査読 + 著者側の再計算で、 膨張による共鳴 parameter の減衰が速く、 線形成長では完了に桁で足りないと判明。 引用していた lattice 論文は別の regime の結果だった。

**Check**: 閾値の上について書く前に (a) その regime で「完了」 に必要な量 (占有数・エネルギー移送率) を書き下し、 (b) 膨張・振幅減衰・非線形の各競争相手と時間 scale を比べ、 (c) 引用先が同じ regime (同じ $q$、 同じ $H/m$) を扱っているか確認する。 閾値の上は「記述できる regime の終わり」 と書き、 到達不能な参照点 (瞬時値) は「模型外の参照」 と明記する。

**2026-09-08 追補 (同事例、 第 3 回盲検)**: 閾値が 2 つあると (「式が使えなくなる」 $x_0$ と「膨張が成長を止めなくなる」 $x_1\gg x_0$)、 本文が両方を「the threshold」 と呼び、 表は $x_0$ 未満の history だけを載せ、 abstract の分離幅は $x_0$ 未満だけから取られる、 という型になる。 $x_0<x<x_1$ の history は本文の定義では摂動的なのに表に無く、 載せると分離幅が縮む (同事例でも縮んだ)。 → **(d) 2 つの閾値に別の名前を付け、 その間の history を表・図に 1 行以上載せてから分離幅を書く**。 (e) 閾値の数値は「onset」 の定義 (振動開始を $\epsilon_V=1$ / $\epsilon_H=1$ / 最初の零点通過のどれで取るか) に有意に依存するので、 定義を書かずに 2 桁で書かない ([`scientific-computing.md#onset-is-eps-H-one`](scientific-computing.md#onset-is-eps-H-one))。

## <a id="extreme-ratio-and-crossing"></a>桁で離れた比と、 2 つの寄与が入れ替わる点を主張する前に — 古典の積・裾・除いた効果・妥当域の 4 つを当てる

**Pattern**: 「A は B より何桁も大きい」「この値を境に B が A を追い越す」 を結論に置くとき、 式も数も正しいまま、 主張の意味が別の所で決まっていることがある: 桁の大きさが古典の確率の積だけで出る、 追い越す点が仮定した分布の遠い裾にある、 その点では前提で除いた効果の方が大きい。 数値を再現する検査ではどれも見つからない。

**Check**:

1. <a id="classical-factors-of-a-ratio"></a>**比を古典の確率の積に割ってみる** — 「そもそも起きる確率」 × 「起きた結果が、 見ている窓に入る割合」 のように、 量子力学や新しい理論を使わない因子で書く。 桁が全部これで出るなら、 桁の大きさは新しい効果の証拠ではない。 残った因子 (位相・広がり・相関) が、 その論文の中身である。
2. <a id="crossing-in-the-tail"></a>**交点が分布の中心から幅の何倍の所にあるかを書く** — 何倍も外なら、 交点の位置は仮定した裾の形 (Gauss 型など) の性質で、 過程の性質ではない。 現実の分布がそこで切られていないか、 別の仕組みで埋められていないかを見る。
3. <a id="excluded-effect-at-the-quoted-point"></a>**前提で除いた相互作用・効果を、 引いた点そのもので見積もる** — 方法の都合で除いた効果は、 平均では小さくても、 閾値や交点の運動学では残した寄与より桁で大きいことがある。 大きければ、 その点は「模型の性質」 と書き、 除いた効果の大きさを同じ所に書く。
4. <a id="validity-at-every-plotted-value"></a>**近似の小さい量を、 使った値の全部で評価する** — 図の軸の両端・表の全部の行・引いた上下限・付録の表まで並べる。 図の軸や表の端は、 本文が自分で断った範囲の外へ出やすく、 そこで読んだ交点や下限が結論に使われる。 1 つの付録が課した条件が、 別の付録の式にも要らないかも見る。
5. <a id="standard-treatment-in-the-experiment"></a>**比べる相手の実験の論文で、 同じ効果の標準の扱いを先に引く** — 測定の端で「新しい」 と見える寄与は、 実験の側では受け入れの下限や、 データから決めた背景として、 装置の量で既に書かれていることがある。 同じ量なら、 理論の parameter でなく装置の量で書き直して比べる。
6. **状態 1 つの parameter を、 集団の観測量として読んでいないか** — [`scientific-computing.md#measurement-operation-in-the-claim`](scientific-computing.md#measurement-operation-in-the-claim)。

**境界**: 近似が使えなくなる値を反対の regime の始まりと読む型は [#threshold-is-not-regime-onset](#threshold-is-not-regime-onset)、 強い語そのものの検査は [#claim-strength-three-tests](#claim-strength-three-tests)、 装置の量で縛るときの軸と規約は [#apparatus-bounds-axis-convention-run](#apparatus-bounds-axis-convention-run)。

## <a id="decomposition-label-check"></a>分け方で定義した項に物理の名前を付けたら、 全域で中身と合うかを確かめる (2026-10)

**Pattern**: 1 つの量を、 積分路・切り方・規約で 2 項に分け、 項に物理の名前 (on-shell / off-shell、 共鳴 / 背景、 極の項 / 残り、 など) を付ける。 すると、 項が切り替わる値が「物理が始まる値」 に読まれ、 項ごとの 2 乗が別々の確率に読まれ、 ある領域で項の中身が文献の同じ語と別の物になっていることが見落とされる。 読者は名前で読むので、 ここで読み違いが起きる。 近似の破れの閾値は [#threshold-is-not-regime-onset](#threshold-is-not-regime-onset)、 こちらは分解の切り替え。

**Check**:

- (a) 切り替わりが分け方に依らないかを確かめる。 別の分け方で同じ値に切り替わらないなら、 その値は分け方の都合で、 開始の時刻や閾値の物理として書かない。 全体の量が滑らかかも見る。
- (b) パラメータの両極限で、 各項が何を含むかを文献の語で書く。 文献が反対の語で呼ぶものがその項に入る極限があれば、 本文で断る (実測)。
- (c) 項の 2 乗を確率と読む前に、 全体との差 (干渉) を積分で数える。 干渉が 2 乗の項より大きく符号が逆のことがあり、 符号はチャンネルで変わることがある (実測)。
- (d) 依存性がどの因子から来るかを恒等式で分ける。 新しい効果と書いた依存が、 既知の因子の言い換えのことがある (実測)。 その場合、 既知の物理との違いの根拠は依存性に置けない。
- (e) 式は観測量 (積分した率) まで持っていき、 既知の 2 つの極限と、 極限の順序で全体が変わらないことを確かめる。 分け方が順序に依るなら、 それも書く。
- (f) 分解の恒等式から測定の予言を立てる前に、 各項の期待値を取る状態が、 動かすパラメータに依らないかを確かめる。 条件づけ・規格化・選択の後の状態は装置のパラメータに依る。 恒等式が正しくても 2 つのパラメータ値の差で状態の項は消えず、 片方の項に見える振る舞いが和では打ち消し合って消えることがある (実測)。 入力の状態を固定して、 和そのものをパラメータの関数として計算してから書く。 入力の状態の種類で答えが変わるなら、 予言の文に種類を書く。 差で消す形を残すなら、 規格化の後の状態がそろう入力の条件と、 それに要る入力の精度を書く。
- (g) 近似と全体を比 (割合・条件つきの確率・2 つの率の比) で比べるとき、 共通の因子が比で消えると言う前に、 その因子が比の各項で同じ引数かを確かめる。 引数が項ごとに少しずれる (質量・幅・速度の違い) なら、 消えるのは因子そのものだけで、 対数微分 × ずれが残る。 比の量が差の 2 乗で小さい (遷移の割合など) と、 残った項で近似との相対の差が O(1) になりうる。 引数のずれを独立変数のずらしに書き直す恒等式があれば、 それで示す (パラメータの効果がずらしだけになる)。 確かめ方 = ずれを 0 にした foil (因子をそろえた式) が近似と厳密に一致し、 本当のずれでは外れることを数値で見る (実測)。

## <a id="abstract-geroch-compression"></a>Abstract = 文脈降下 + 3 message + 持ち帰る 1 文 (Geroch の introduction と conclusion の圧縮) (2026-09)

**Pattern**: 技術的言明を結果の順に並べた abstract (演算子の次元・coupling scale・信用水準の細かい百分率 …) は、 読者に文脈も持ち帰る 1 文も残さない。 abstract は論文の introduction (文脈降下 + 結論の先出し) と conclusion (束ねる 1 文) の圧縮版として組む ([`giving-talks.md`](giving-talks.md) の introduction 節と conclusion 節)。

**Form** (12 文前後): ① 文脈降下 2 文 (なぜこの量が観測に効くか → この模型ではそれが何で決まるか) ② 問い 1 文 ③ 3 message を各 1–2 文の非技術的な言い方で (道具立ての語は落とす、 恒等式は本文へ) ④ 持ち帰る 1 文 = **試験であって判決ではない** (「data は模型に X を求める」 は論文の価値を殺す。 「観測量 Y がこの模型の X を試験し、 次の測定が決着させる」) ⑤ 現状の data との比較は**付加情報として末尾** ⑥ 副産物は最後の 1 文。 **禁止**: 同格の挿入句 (「the only ⟨類⟩, a ⟨具体⟩, …」)、 絶対的な有意度 (「最新 data が Nσ で排除」 = 中心値が動けば死ぬ、 [#moving-observational-baseline](#moving-observational-baseline))、 細かい百分率 (99.7% → 3σ → 不要なら削除)、 自分の旧提案を受け身で書くこと (「proposed for this model」 → 「that we proposed earlier」)、 先行詞の無い複数形 (「the bounds will tighten」 → 「however the observational bounds tighten」)、 対象の長い言い換え (説明句で呼ぶより標準の名で呼ぶ)。

## <a id="sentence-length-audit"></a>文の長さの機械 sweep — 40 語超は分割候補 (2026-09)

**Pattern**: 1 文 1 行の source では、 tex の各行を文として語数を数えるだけで冗長の分布が出る。 40 語超の文はほぼ例外なく 2–3 主張を接続詞で繋いだもので、 分割しても情報は落ちない。 起源事例 (2026-09): 主張を運ぶ節 (abstract / intro / 結果節 / summary) の 40 語超 36 文を全て分割し (36 → 0、 30 語超 82 → 56)、 反復していた修飾句 (同じ限定を節内で 4 回) を各節 1 回に減らした。

**How**: `$…$` を 1 token に潰して語数を数える script ([`check-paper-prose.py`](../scripts/check-paper-prose.py) の L = 文単位、 脚注は本体と別に数える) を回し、 長い順に読む。 分割は主張の切れ目で切り、 接続詞 (so / and / while) を period に替える。 圧縮した文は読み直して、 落ちた load-bearing 語と**その節で裁定済みの主張の型** (相対 / 予言 / 試験) が残っているかを数える (同事例: 短縮の反復で絶対文に戻った)。

## <a id="advocate-pass-after-retraction"></a>撤回を採用したら advocate pass を 1 回回す — 誤り探しの査読の反復は最小の防御可能な主張に収束する (2026-09)

**Pattern**: 盲検・cold-eyes を「主張は証明されているか」 の向きで反復すると、 各 round は主張を削ることしかできない (退けた主張が実は正しいかは誰も問わない) ので、 生き残りは「最も守りやすい主張」 に収束する。 その過程で、 **計算で退けた regime と定義で退けた regime が同じ顔をする**。 起源事例 (2026-09、 private paper repo): ある regime を 2 round の盲検で「閾値の上は完了しない」 → 「模型外の参照」 と書き換え、 題の二分法だけが残った。 元の主張が消えてよいのかを問う著者の一言で段ごとに棚卸しすると、 定理と数値の段は耐え、 「その結合の範囲は模型外」 の 1 段だけが計算でなく判断だった。 著者側 anchor script の scan 範囲を 1 行伸ばすと、 その regime では成長が速やかに完了し、 引用していた先行研究の parameter とも整合した — regime は在ったのに定義で消していた。

**Check** (撤回を本文に入れる turn で): (a) 撤回が覆う parameter 領域と覆わない領域を書き分ける (「x まで完了しない」 は「x より上で完了しない」 を含意しない)。 (b) 覆わない領域を**同じ anchor script で**走査してから「模型外 / beyond scope / we do not follow」 と書く — 安価な scan があるのに scope 宣言で閉じるのは cell 埋め。 (c) 生き残った regime は消さずに置き、 その regime が模型の他の部分に課す条件 (値札) を数字で付ける ([#odd-coupling-sign-before-pricing](#odd-coupling-sign-before-pricing))。 (d) reviewer の finding 採用 = 前提検証 pass ([`physics-verification-cycle.md`](../../ai-collaboration/conventions/physics-verification-cycle.md#external-ai-referee-premise-verification)) の対として、 採用後に advocate pass「退けた主張はどこなら生きるか」 を**1 回だけ**、 数字で回す (advocate の反復は逆向きの ratchet)。

## <a id="nested-assumption-levels"></a>「A か B か」 の構成論争は入れ子にする — 一般 parametrization で走査し、 仮定を 1 つ足すごとに決まる関係と予言点を示す (2026-09)

**Pattern**: 模型の「構成」 に複数の読み (例: ある因子が変換から自動的に出るのか、 手で入れたのか) があり、 どちらを採るかで自由 parameter の数が変わるとき、 「A に決めろ」 と共著者に迫るか、 曖昧なまま独立 parameter として走査するかの二択になりがち。 前者は系譜 (前作の思想) とぶつかり、 後者は模型が持つ**予言点**を捨てる。 起源事例 (2026-09、 private paper repo): 系譜の前作が構成を決めていなかった (作ごとに A 寄り・B 寄りが割れていた) ため、 現行稿は「言葉は A、 表は B」 の混在で、 盲検が「どちらか書け」 と指摘した。

**Fix**: 入れ子で書く。 (1) **一般レベル** = 前作と同じ現象論 (parameter は独立、 表・図の走査はここ) → (2) **構成レベル** = 1 つの仮定 (例: ある因子は変換由来で、 手で入れた部分は無い) で 1 つの関係 (例: 2 つの結合の比が固定される) が決まる → (3) **最も制約された特別な場合** (例: 全結合が共通 = 元の理論の Lagrangian そのもの) で残りも決まり、 parameter が消えて**予言点**になる。 各段で「仮定 1 つにつき関係 1 つ」 を明示し、 予言点は表・図に 1 行 / 1 点として**主役**に置く。 前作の自由さを否定せず、 「この scenario ならここまで決まる」 と読める。 共著者への問いは「A に決めてよいか」 でなく「この入れ子でよいか」 になり、 軽くなる。

**Check**: (a) 各レベルの仮定と、 それが決める関係を 1 対 1 で書けるか (書けないなら段が混ざっている)。 (b) 一般レベルの「独立 parameter」 が暗に何を許しているかを 1 文で言う (例: 「元の potential が自前の依存を持つことを許す」 = 変換の因子自体は外せない)。 (c) 予言点の数値は同じ fixed-point 機械で出し、 表の他の行と同じ精度で置く。 (d) 参照行 (どの history も超えない極限値) は「上限」 と呼び、 未計算の regime の代表にしない ([#threshold-is-not-regime-onset](#threshold-is-not-regime-onset) (c))。 (e) 別機構 (例: 量子補正で同じ因子を生成する付録) が同じ関係に落ちる条件と落ちない条件を 1 文で添える。

## <a id="odd-coupling-sign-before-pricing"></a>regime に値札を付ける前に、 結合の符号に奇な量と偶な量を仕分ける (2026-09)

**Pattern**: regime を定める効果 (成長率 ∝ γ²) は結合の符号に偶、 その regime の値札 (別の時期の質量項 ∝ γ) は奇、 という組合せで、 片方の符号だけで値札を書くと、 反対符号では売りになるものを「代償」 と報告する。 起源事例 (2026-09、 同上): 強結合 regime の値札を「不安定化する質量項」 と書いたが、 質量項は γ に奇で、 負符号では同じ大きさの**正**質量 = 真空を安定化する標準機構そのものだった。 原稿は符号を固定していなかった。 さらに値札の 2 軸目 (高 scale での結合の符号) は外部入力の誤差内で決まらなかったので、 判決でなく依存関係として書く。

**Check**: (a) 各 parameter について、 主張のどれがその符号に偶でどれが奇かを列挙する。 (b) 符号が模型で固定されていなければ両枝を事実として書き、 符号の決定を模型の構成 (共著者・原典) に routing する。 (c) 外部入力 (top 質量・α_s・結合の running) に依存する verdict は「中心値では X、 誤差内で Y」 の形で書き、 中心値の verdict を事実にしない。 (d) anchor script は両符号を走らせる (偶なら一致が検算、 奇なら両枝の数字が本文に要る)。

**2026-09-08 訂正 (同事例)**: 上の仕分けは不完全だった。 奇な項を 1 つ (微分由来の質量項 ∝ γ) 見つけて反対符号を「安定化」 と報告したが、 小結合で「無視できる」 として落としていた別の質量項の conformal 因子 $e^{-\gamma\chi/M_\text{P}}$ も奇で、 regime の結合 × 場の excursion では指数が大きくなり verdict を反転させた (負符号は別の scale を持ち上げて除外された)。 → **(e) 仕分けは全項で行う。 小結合で落とした項は、 regime の結合 × 場の excursion の指数を入れ直してから落とす** (negligible × 大きな指数因子は negligible ではない。 dilaton 型結合では質量次元を持つ parameter は必ず走られる = 4 点結合を不変にする関係は質量項を不変にしない)。 原典の convention 確認 (共著者への問い) より、 自分の Lagrangian の全項を再評価する方が安価で決定的だった。 訂正は元の判断記録と本 anchor の双方に日付つきで置く ([`physics-verification-cycle.md`](../../ai-collaboration/conventions/physics-verification-cycle.md#external-ai-referee-premise-verification) item 7 の型)。

**(f) 結合の組を根号の下に置いた上限の式は、 絶対値か定義域を書く** = 文が扱う符号の結合で式を評価してみる。


## <a id="appendix-order-by-first-reference"></a>付録は本文での初参照順に並べる — 「展望は最後」 は本当に展望のときだけ (2026-09-08)

**Pattern**: 付録を足す・移す pass のたびに順序が場当たりになり、 本文で先に参照される付録が後ろに来る。 「outlook だから最後」 の例外を作ると、 その付録が実は方法の説明 (レビュー) だったとき例外の根拠が消える (2026-09-08 の研究 LaTeX project の付録 = 題は私が付けた "Outlook"、 中身は方法の段取りの説明)。

**Rule**: 序論の案内文を除いた本文での初参照位置で並べる。 除くのは案内文の段落だけで、 序論の他の段落 (例: 結果の要約が「derived in App. X」 と付録を指す) からの参照は数える (2026-09-11 の gate record は、 結果段落の先行参照を「規則は案内文を除く」 として除外し付録順を ○ にした = 誤適用)。 序論の結果段落まで案内扱いにするかは原稿ごとの著者判断で、 そうするなら判断を記録に残し、 検査の設定 (`--exclude-section`) に書く。 案内文も同順に書き直す。 機械 = [`check-paper-prose.py`](../scripts/check-paper-prose.py) (A1 = 初参照順と file 順の食い違い / A2 = 本文から参照されない付録 / A3 = 案内文の中の順、 除いた行は毎回印字)。 ⚠️ この検査が見るのは付録の最上位の節だけ = 1 つの付録に小節を並べる原稿では、 小節の順の null は証拠にならない (実測)。 小節の順は、 小節ごとの label の本文での初参照の行を出して比べる。 移動は verbatim の MOVE (label 不変で cref は追従)、 位置依存の語 (previous / next appendix、 above / below) を grep 0 にする。 例外は「本当に展望しか書いていない付録」 だけで、 題でなく中身を読んで判断する。

**Cost**: 共著者への連絡で付録の letter が変わる → [`research-email.md#appendix-letters-unstable`](research-email.md#appendix-letters-unstable)。 diff PDF には MOVE の artifact が出る → [`latex.md#latexdiff-move-artifacts`](latex.md#latexdiff-move-artifacts)。

## <a id="new-symbol-convention-consistency"></a>文献との対照のために導入する記号は、 まず本稿の規約で定義する — 文献の正規化は辞書 1 文で吸収する (2026-09-08)

**Pattern**: 付録で文献の量をその文献の規格化 (階乗因子なし) のまま導入し、 本稿の縮約規約 (階乗の重み付き) と衝突した。 「文献に合わせた、 意図的」 と答えたが、 同類 sweep の grep 出力にその規約の行が出ていたのを読み落としていた (著者訂正)。

**Rule**: 新記号を定義する前に、 本稿の同種の縮約・添字型・分数の書き方を grep して型を決める (ε の重み、 frame / spacetime 添字、 display の `\frac`)。 文献との換算は「文献の量 = 本稿の量 × 定数」 の辞書 1 文で書き、 結合定数は本稿の正規化で印字する (例: 文献の量 = 本稿の量 × 定数、 文献の結合の値 ↔ 本稿の結合の値)。 数値が変わるなら、 機械 anchor と living note に同じ turn で換算行を足す (CONVENTIONS「規約を変えたら同じ作業で」)。

**Check**: 定義 display の直後に、 本稿の既存の同型の式 (ε ε の縮約、 反対称化の重み) を 1 つ並べて読み、 重みが揃うか見る。 「文献がそう定義している」 は本稿内の不整合の言い訳にならない。

### <a id="notation-continuity-across-sections"></a>同じ対象・同じ種類の量の記法を、本文・付録・双子の論文で照合する

既存の量を使う付録を書くときは、定義・引数・係数・文章中の呼称を本文と突き合わせる。原稿が保持すると定めた粒子種などの添字を、「以下では省略する」という局所的な断りで落とさない。空間運動量と四元運動量、実際の物理量と補助量を区別する。式の短縮が必要なら、対象の識別を保ったまま不要な中間量や重複を減らす。双子・連作の論文がすでに同じ量に記号を持っていれば、新しい記号を作らずそれに合わせる。同じ種類の修飾 (条件付きの量・規格化した量など) を持つ量には、原稿のほかの同種の量と同じ印を付ける。

修正時は対象ごとの記法を列挙し、節の境界を越えて出現箇所を照合する。新ルールを追記するだけでなく、古い略記を許す規約・定義・コメントも検索する。履歴の記録と現在採用するノートを分け、旧記法を live note の参照経由で戻さない。純粋な散文修正の保持検査には [cross-reference checker](../scripts/check-latex-crossrefs.py) の baseline 機能を使えるが、記法自体を変更する場合は機械的なバイト一致を適用せず、変更範囲と式・ラベルの対応を個別に検証する。

### <a id="notation-rename-sweep"></a>記法を原稿全体で統一する pass の受け入れ検査 (2026-09-12)

一括改稿そのものの純粋性 (置換以外が紛れていないか) は機械で見る = [`ai-collaboration/scripts/check-rename-purity.py`](../../ai-collaboration/scripts/check-rename-purity.py) (逆写像して残差だけ読む、 規律 = [`physics-verification-cycle.md#inverse-map-purity`](../../ai-collaboration/conventions/physics-verification-cycle.md#inverse-map-purity))。 機械が通った後に人が読むのは次の点で、 1〜4 は「置換は正しいが原稿が読めない」 型、 5〜7 は置換の取りこぼしと範囲の型、 8 は pass が原稿の外の検査 (印字の数の照合) を落とす型:

1. **初出で scheme を定義したか** — 改稿は綴りを揃えるだけで、 **記法の意味を導入する文は増えない**。 新綴りの初出箇所で、 (a) 区切り記号の後ろが何を表すか、 (b) 区切りの無い素の形が何を意味するか、 (c) 複合添字の区切り (`,` 等) の意味、 の 3 つが読者に渡っているか見る。 実測では初出は 2 つの具体例を語で説明するだけで、 一般則は遠く後ろの付録にしか無かった。
2. **同じ対象の 2 綴りの関係を、 必要な位置で述べたか** — 全体を表す綴りと、 その一部 (特定の寄与) を表す下付きつきの綴りが併存するのは正しい。 述べるべきは**どこで一致するか**で、 その 1 文が最初に必要になる箇所より後ろにあると読者は橋を架けられない ([`#statement-placement-check`](#statement-placement-check) の記法版)。
3. <a id="delimiter-overloading"></a>**区切り記号が既存の用法と衝突していないか** — 新記法が縦棒・括弧・下付きを使うなら、 同じ display の中で**同じ字面が別の意味**で既に使われていないか読む (「～に関する変分」 の縦棒と「～の部分に制限」 の縦棒、 「～で評価」 の縦棒)。 改稿前は片方が下付き添字だったので衝突が無く、 **改稿によって初めて生まれる**。 大きさ (`\big|` と `|`) は区別の根拠にならない (読者は意味でなく寸法を読まされる)。
4. **改訂しなかった節にこそ旧綴り・別綴りが残る** — 「この節は既にその scheme を使っていた」 と判断して触らなかった節が、 実は自分の中で 2 通りの綴りを使っていることがある (実測: 引数つきの長い形と短い形、 全体を指す素の形と一部を指す形が同一節内で混在)。 改稿の対象外と宣言した節を、 改稿後に 1 度読む。 comment 行の旧綴りは `--forbid` で走査する (comment を後で復活させると表に出る)。 **綴りの棚卸しは機械で**: `check-rename-purity.py --after <file> --census '<記号族の regex>'` が、 一致した綴りごとに出現数・行範囲・**その綴りが現れる節**をまとめて出す (2 綴りが別々の節に住んでいれば一目で分かる。 diff は綺麗なままなので純粋性検査では出ない = この項が機械化できる唯一の形)。
5. <a id="single-letter-rename-completeness"></a>**1 文字の記号の改名は、 積の形を取りこぼす** — 1 文字の変数を語境界の正規表現 (前後が英字でない) で置き換えると、 空白を入れずに積を書いた形 (`2ut` = 2·u·t、 `e^{-2uy}`) の u は「後ろが英字」 なので置き換わらない。 逆写像の純粋性検査は「置き換えた所が純粋か」 を見るだけで、 置き換え損ねは見ない (実測: 置き換え損ねが残り、 次の作業で式を読んで見つかった)。 置き換えの後に、 数式の中で旧い文字が他の英字に接している所を列挙して 1 つずつ読む (`--census` に接した形の regex、 例 `(?<![A-Za-z\\])u(?=[A-Za-z])` を渡す)。 範囲の判定を正規表現の終端に頼らないことも合わせる ([`batch-text-edits.md#span-by-first-terminator`](batch-text-edits.md#span-by-first-terminator))。
6. <a id="single-letter-macro-pass"></a>**1 文字の記号を macro に替える pass (frame 添字を太字の macro に、 揺らぎに hat、 等) は、 候補を数式の文脈で全部並べて 1 つずつ判定する** — 一括の置換は必ず壊れる。 同じ字が添字以外の役を持つ: 時空の次元 (`d^d\ell`)、 冪 (`(\ell^2)^a`)、 場の種類のラベル (`J^{e\omega}`)、 係数や関数の名 (`c_R`、 `f_1`)、 trace 公式の一般のベクトル (`\mathrm{Tr}[\slashed a\,\slashed b]`)、 射影子の名、 アクセントの付いた記号 (`O(\hat e)`)。 実測: 前の一括の pass が次元と冪を添字と取り違えて太字にしていた / 機械の案が種類のラベルを拾った。 道具 = [`tex-letter-census.py`](../../ai-collaboration/scripts/tex-letter-census.py) (候補を添字の中と外に分けて全部並べ、 添字の中は macro に替える案を行ごとに出す。 案は判定ではないので全行を読む。 添字の外の候補 = 関数の引数・散文の `$b$`・`\epsilon[abcd]` の中は手で当てる)。 当てた後は純粋性 (`check-rename-purity.py`) と組版 (頁数・未定義の制御綴) を見る。
   - **括弧の無い添字は括弧で包む** (`x^a` → `x^{\ba}`): macro が `\textbf{…}` に展開されると `x^\ba` は壊れる。
   - **規則を字面で当てる前に、 揃える先の記法 (最新の論文など) でその対象が何と書かれているかを引く** — 「記号 X に hat を付ける」 を字面で当てると、 揃える先では別の対象に予約された記号ができる (実測: vierbein の揺らぎを h と書いていた note の h に hat を付けると、 揃える先では計量の揺らぎの記号になる。 vierbein の全体のほうに hat が付いていた note もあった)。 揃える先が決まっているなら、 規則の字面でなく揃える先の綴りに合わせる。
   - <a id="index-height-per-equation"></a>**添字の上下を揃える pass は式ごとに行い、 1 つの記号だけを上げ下げしない** — 揃える先の文書は、 同じ量の添字の上下を文脈で使い分けることがある (定義・変換則では全部下、 頂点関数との縮約では場が frame 上・時空下 など)。 記号ごとの一括置換は、 同じ式の他の脚 (右辺の変換の parameter・縮約の相手・微分した量の脚) と上下が食い違う式を作る (実測)。 当てる前に、 揃える先がその量を文脈ごとにどの上下で書いているかを全部引き、 変えた式ごとに自由添字が `=` の左右で揃い、 縮約が上下の組になっているかを読む。
   - <a id="decorate-after-definition"></a>**記号を飾る (hat・太字) 前に、 その記号・括弧が文書の中で何と定義されているかを確かめる** — 期待値の括弧 `\langle\cdots\rangle` に見えても、 中身が 1PI の 2 点関数 (2 次の有効作用の係数) なら、 揃える先の頂点関数の名で書く。 見た目どおりに飾ると別の量 (期待値なら伝播関数) を指す表記になる (実測)。 著者に問うときも定義を添える ([`concise-output.md#define-before-notation-ruling`](concise-output.md#define-before-notation-ruling))。
   - **純粋性の検査の使い分け**: 改名が単射 (旧い綴り 1 つ → 新しい綴り 1 つ) なら逆写像 (`check-rename-purity.py --map`)、 2 つの旧い綴りが 1 つになる改名は前向き (`--forward`、 行数が同じこと)。 記号を冪で書き直す改名 (`A := B^2` をやめて `B^2` と書く) も単射 = 逆写像の規則を冪ごとの literal にして大きい冪から並べ (`B^{10}`→`A^5` … `B^2`→`A`、 分数・根号の括弧の形が変わるならその形の規則を先に)、 新しい綴りが元から他の節にもあるなら規則に `scope` を付けて書き換えた行だけに当てる。 定義を消した行と語を足した行は残差に出る = 残差がそれだけで、 `--forbid` の旧い記号が 0 件なら純粋 (実測)。 記号を飾るだけの pass は PDF の文字も数で比べる ([`compare-tex-builds.py --chars`](../../ai-collaboration/scripts/compare-tex-builds.py))。
   - **他の文書から写した式 (引用・転記) の記法をどうするかを pass の前に決め、 全 note で同じにする** — note ごとに「原典のまま」 と「揃える先に合わせる」 が割れると、 同じ引用が note によって違う綴りになる (実測)。 決めた方針は記録に残す。
7. <a id="decision-covers-every-spelling"></a>**記法の決定は意味に掛かる = 古い記号の出現だけでなく、 同じ意味の別の書き方も並べてから範囲を決める** — 「この量は記号 A でなく B で書く」 という決定を「A を B に置き換える」 と字面で受けると、 同じ意味を別の macro (`\overline` に対する `\bar`、 `\f[*]` のような角括弧の引数で付ける上付き、 語で書いた所) で書いた箇所が範囲の外に残る (実測: 古い記号だけを対象にした依頼で、 別の macro で書いた箇所が範囲外として報告され、 検収で範囲を広げた)。 逆に古い記号は別の意味も持つ (overline は複素共役のほかに閉包・平均) ので、 意味で 1 つずつ分けて別の意味の出現は残す ([`#single-letter-macro-pass`](#single-letter-macro-pass) と同じ)。 置き換える前に 3 つを並べる: その意味の全部の書き方 / 既に新しい記号で書いた所 (引数つきの関数で星を引数の前に置くか後ろに置くかなど、 形をそれに揃える) / 新しい記号の既存の別の意味 (作用素の随伴の `^*` など = 同じ記号が 2 つの意味になる所と、 字形の近い記号 `\star` が同じ項に並ぶ所)。 置き換えた式は組版して 1 つずつ目で読む — 置換の pass は式の中身を読まないので、 読むと同じ式の添字の入れ替わりのような誤記が見つかる (実測)。
8. <a id="rename-sweep-printed-number-pins"></a>**原稿が印字する数を断片で pin しているなら、 その test を回す** — 表記の pass は数を変えずに断片の照合を落とす。 落ちた行の分け方と直し方 = [#notation-only-fragment-failures](#notation-only-fragment-failures)。

### <a id="one-name-per-object"></a>1 つの対象には 1 つの名 — 同格で並べた 2 名は「どちらが類か」 を決めない (2026-09-12)

**規則**: 同じ対象を節ごとに違う名で呼ばない。 総称と具体名の**両方**が要るときは、 初出で 1 度だけ関係を述べ、
以後は**片方だけ**を通し名にする。 通し名には、 その文脈で射程の広い方 (= 機構で決まる類の名) か機構語を選び、
固有名は初出の同定に使う。

**同格は関係を決めない**: `an X, the Y of Z` と並べると、 書き手は「X (類) の Z における実例が Y」 のつもりでも、
読み手は定冠詞の付いた Y を総称と読む。 **関係節で書く** = `an X, which in Z is the Y`。

**How to apply**: 対象ごとに「本稿での呼び名」 を 1 つ決めて grep で数える (節ごとに割れていないか)。
論文内に既にある呼び名を優先し、 新しい名を作らない ([`#notation-rename-sweep`](#notation-rename-sweep) の 2 番と同じ原理: 綴りを増やさない)。

**実例 (2026-09-12〜13)**: (a) 負ノルム mode の類の名と、 ある模型での具体名を、 初出で同格に並べていた (`an A ghost, the B ghost of theory C`)。 以後の節では 2 つの名を交互に使い、 著者は同格の向きを逆 (A が具体) に読んだ。
→ 関係節 (`which in theory C is the B ghost`) にし、 通し名は類の名に統一、 極を指す語は機構の語にそろえた。 文献の使用頻度も通し名の選択根拠になる。 件数は [`ai-collaboration/scripts/inspire-phrase-frequency.py`](../../ai-collaboration/scripts/inspire-phrase-frequency.py) で title と全文を横並びに出す (件数は「どれが標準の呼び名か」 の証拠で、 正しさの証拠ではない。 引くときは日付と field を添える)。
(b) 恒等式を群の略称だけで `G identity` と呼んだら、 群の恒等式とも読めた → `G WT identity` のように恒等式の種類を名前に入れる (略語は本文初出で定義)。 (c) 比較の段落だけ先行研究の別名で書き、 本文は本稿の語だった → 本稿の語に統一。 名前を付けた極を後の節で `an unphysical pole` と総称に戻していた → 付けた名前で呼ぶ。 語順は文献の定番に合わせる (定番かどうかは件数で確かめる)。

## <a id="comparison-before-derivation"></a>比較の要点を導出の入口に置く

二つの理論・方法の違いを示すときは、同じ階層の見出しで並列に分け、冒頭に何が変わり何が共通かを短い比較表や段落で示す。名前を見出しへ足すだけでは、物理や計算の相違は伝わらない。相違を読者に推測させず、結論を表す主語と述語を書く。

両者を比較する表とまとめは、一方の枝の冒頭に埋めず、共通の親節で最初の枝が始まる前に置く。各欄はその主張を実際に支える式へつなぎ、対応する式がない場合は既存の別の式を便宜的に貼らない。必要な帰結を導出するか、主張を支えられる範囲に直す。保存則や「全体」の意味を左右する仮定は、その枝を読む前に表の近くで明記する。和の範囲と電荷の区別は [観測量と保存則の検証](scientific-computing.md#observable-projectors-and-symmetry) を参照する。

比較条件と観測量を揃え、条件を変えた結果を理論の差と呼ばない。異なる観測量の結果を並べる必要があるときは、その違いを表の近くで明示する。冒頭の比較は後の式へ直接つなぎ、導出は入力・演算子・初期状態・出力の依存順に保つ。冒頭だけを読んで相違点と比較条件を言い直せるかを確認する。検証の原理は [演算子・状態の比較](scientific-computing.md#operator-time-state-order) を参照する。

## <a id="euclidean-check-in-lorentzian-paper"></a>Lorentzian の論文に Euclidean の cross-check を載せるときは、 signature の写像と全体符号の anchor を 1 文で書く (2026-09-08)

**Pattern**: 付録の検算を Euclidean で行うのは標準だが、 「その結果が本稿の Lorentzian の式と同じ符号規約か」 を言わないと referee は比べられない。 著者の問い「ユークリッドでやって大丈夫か」 がその 1 文の不在を突いた。

**Rule**: (a) mostly-plus なら Wick 回転 x⁰ = −ix⁴ は座標変換で、 parity-even なスカラー密度の**相対係数**は signature に依らない (parity-odd = ε 1 個は i を拾う。 ε を 2 つ含む縮約 = Hodge 双対どうし 〔例 = 3-form の双対ベクトルの 2 乗〕 は εε の符号の分だけ反転するので、 Euclidean で双対の形に書いた結果は計量だけの縮約の形に戻してから写し、 写した先の εε で双対に直す。 実測: 双対の形のまま写すと誘導項の符号が逆になる)。 ただし**作用密度の全体符号は反転する** (iS_M = −S_E、 すなわち Euclidean の作用密度 = −Lorentzian の Lagrangian 密度。 有効作用も同じ)。 よって「Euclidean の pole は Lorentzian の有効作用の −1 倍で、 比べるのは括弧 (相対係数) どうし」 と 1 文で書く。 mostly-minus なら更に g → −g の (−1)ⁿ 則 (n = 逆計量の縮約数) が項ごとに入る。 (b) 全体符号は、 Euclidean の結果と「同符号」 と確かめても anchor にならない (その比較自体が Wick の符号を渡る)。 本稿の signature の中で振幅 ↔ 有効作用の辞書を定義から置き (e^{iS}: amputated 1PI 図の和 = i × Γ⁽ⁿ⁾、 e^{−S}: = −Γ_E⁽ⁿ⁾)、 外部の絶対量に結ぶ → [#absolute-sign-external-anchor](#absolute-sign-external-anchor)。 (c) 同じ入力を δ と η で解いて係数を比べる script は**相対係数**の signature 非依存性の検査で、 同じ辞書を両 signature に使う限り全体符号については恒等式 (必ず一致する)。 辞書の符号は signature ごとに置き、 script には「Lorentzian の括弧 = −1 × Euclidean の括弧」 を assert させる。

**2026-09-11 訂正**: 本 anchor の初版 (2026-09-08) は (a) で「共通因子は測度だけ」、 (b) で「ある項が Euclidean 有効作用の対応項と、 本稿の規約から出る項で同符号に一致」、 (c) で「δ と η の両方で解いて Wick dictionary が恒等になることを実測」 としていた。 3 点とも Wick の全体符号を落としており、 起源事例の原稿は有効作用の全体符号が逆のまま「確認済み」 と記録された (3 日後、 別 session の投稿前 gate が [#headline-claim-budget-check](#headline-claim-budget-check) の検算で発見)。 初版の文言は git history にある。

**Wording**: 自動詞の "continues with one common sign" は慣用でない (数学の "f continues analytically to" は別物)。 他動詞受動 "is analytically continued to" か、 動詞を避けて「座標変換だから不変」 で言う。

## <a id="absolute-sign-external-anchor"></a>符号を持つ印字係数は外部の絶対量に「全体反転で落ちる」 機械検査で結ぶ — 整合性検査の全 PASS は全体符号について何も言わない (2026-09-11)

**Pattern**: loop で誘導される有効作用の係数を印字する paper で、 数十本の検査が全 PASS のまま**有効作用の全体符号が逆**だった (起源事例 2026-09)。 検査はどれも次のいずれかで、 全体反転 Γ → −Γ に不変だった: (i) Ward–Takahashi 型の恒等式 (Γ⁽¹⁾, Γ⁽²⁾ に同次線形 — 両方反転しても成立)、 (ii) 比・相対係数・spin-parity channel への分解、 (iii) 振幅 ↔ 有効作用の同じ辞書を両辺に使う照合・校正、 (iv) 別 frame (Euclidean) の絶対値との比較で、 frame 間の橋 (Wick の符号) を未検証のまま渡したもの、 (v) 振幅の印字を Feynman 則と照合する regression (振幅の符号は見るが、 振幅 ↔ 有効作用の辞書は見ない)。 誤った版と正しい版の原稿に既存の検査を全部当てると、 全部が二つの版で同じ結果だった。 原稿 file を実際に開くのは 1 本 (頂点の表示を parse する audit で、 辞書は読まない) だけで、 残りは印字を script 内へ転記した検査か note 側の計算だった (= 印字が変わっても結果が変わらない構造)。 見分けたのは後から足した外部 anchor (原稿を parse し、 1 つの項を教科書の 1 loop の絶対量と比べる audit) だけだった。

**Rule**:

1. **物理的な意味を持つ符号** (有効作用の全体符号、 真空エネルギー・運動項・質量二乗の符号、 running の向き) を印字したら、 **外部の絶対量に結ぶ機械検査を 1 本以上**置く。 外部の絶対量 = 教科書の値 (1 loop 真空エネルギー〔Coleman–Weinberg〕、 真空偏極の遮蔽の向き・β 関数の符号、 共形 anomaly の係数 〔文献の値と比べる前の signature と T^{μν} の定義の換算 = [`scientific-computing.md#literature-sign-map`](scientific-computing.md#literature-sign-map)〕) か、 正定値性・unitarity。 その検査は**全体反転で FAIL しなければならない** — 原稿の辞書と係数を一斉に反転した版、 または誤っていた過去版に当てて落ちることを PASS 条件に含める (global-flip foil)。
2. **整合性検査は数えない**: 恒等式・比・channel 分解・同一辞書の校正・別 frame の値との「同符号」 は、 何本積んでも全体符号の証拠にならない。 fleet を「ALL PASS」 と報告するときは、 fleet が不変な変換 (全体符号 / 全体規格化 / 因子 i / Levi-Civita の向き / ε の規約) を列挙し、 それぞれを破る anchor の有無を並べて書く (fleet invariance の申告)。
3. **振幅 ↔ 有効作用の辞書は定義から置く**: 他の文書・別 signature の計算・数値の一致から写さない。 e^{iS} では amputated 1PI 図の和 = i × Γ⁽ⁿ⁾、 e^{−S} では = −Γ_E⁽ⁿ⁾ で、 両者は Wick の符号だけ異なる。 数値の一致から辞書を「同定」 したら、 比べた二つが同じ signature かを必ず書く (起源事例では、 signature の違う 2 つの計算の比較で出た −1 が、 signature の注記なしに原稿の辞書になった)。
4. **gate の worker は project の規約文書を前提でなく検算対象として扱う**: 規約文書に書かれた符号の同定こそ、 定義から導き直す。 起源事例で誤りを見つけたのは、 規約文書より先に辞書を白紙で導いた pass だった。

**Check**: (a) 符号を持つ印字量を列挙し、 各々の外部 anchor と global-flip foil を表 (登録簿) にする。 (b) foil は**入力 (原稿) を反転して** end-to-end で当てる — parse した変数を script 内で反転する foil は parse の取り違えを見ない。 (c) 例外 (traceback) で落ちたのは歯ではない (assertion で落ちること)。 (d) 同型の不変量 = 全体規格化 (kernel-level と action-level の因子 2)、 因子 i、 Levi-Civita の向き、 D = 4 − ε と 4 − 2ε の違い。 比と恒等式に不変な量は全部同じ扱い (全体規格化でも同型の事故が起きうる。 決着は物理観測量の直接計算で付ける)。 機械 backstop = ai-collaboration の [`scripts/check-sign-anchors.py`](../../ai-collaboration/scripts/check-sign-anchors.py) (登録簿の coverage / `--run` = foil の歯を end-to-end で / `--fleet-scan` = fleet のどの検査が変換を見分けるか / `--readers` = どの検査が原稿 file をそもそも開くか / `--deferrals` = 下の carrier 無し「規約差」 の ratchet)。 (e) 「原稿を開く検査は何本か」 は実行時に数える (`--readers` = audit hook)。 source を file 名で grep すると docstring・コメントの言及まで拾って過大になる (起源事例では grep の数が実行時の十倍以上)。

## <a id="negative-norm-pole-assignment"></a>高階微分の逆伝播関数で「どちらの極が負ノルムか」 を言う前に — 留数を直接出し、 正ノルムの向きを外部の錨で決め、 極は繰り込まれた係数で探す

**Pattern** (実測): 2 階と 4 階の項を持つ逆伝播関数 $K(q^2)=aq^2+bq^4$ (Euclid、 宇宙項は除く) の零点を、 教科書の部分分数 $1/(q^4+M^2q^2)=M^{-2}\,[1/q^2-1/(q^2+M^2)]$ に当てて「重い極が負ノルム」 と読む。 この分解は $a,b>0$ を前提にしているので、 全体に負号のある逆伝播関数に当てると 2 つの極の役を取り違える。 零点の位置・係数の比・Ward 恒等式は全体の符号に不変なので、 取り違えはそれらの検査を通る。

**Rule**:

1. **留数を直接出す**: 零点 $q^2=0$ と $q^2=-a/b$ での $1/K$ の留数は $1/a$ と $-1/a$。 必ず逆符号で、 **どちらが負ノルムかは 2 階の係数 $a$ の符号だけで決まる** (重い極が時間的になるのは $ab>0$ のとき)。 形状因子が運動量に依るときは、 留数を微分 ($1/K'$) と零点のまわりの周回積分の 2 通りで出して照合し、 2 つの零点のあいだに他の零点が無いことを偏角の原理で確かめる。
2. **正ノルムの向きを外部の錨で決める** — 前提にした scenario の符号を「正しい符号」 と置かない: (i) Euclid で $\Gamma_E\supset\frac12\int\phi K\phi$、 重み $e^{-\Gamma_E}$ なら、 Källén–Lehmann の $\rho\ge0$ から留数 $1/K'>0$ が正ノルム (正準なスカラーの Wick 像 $K=q^2+M^2$ と、 Pais–Uhlenbeck の負ノルムの重い極 $K'<0$ で向きを確かめる)。 (ii) tree の作用の符号は絶対量に結ぶ (Einstein–Hilbert なら、 宇宙項つきの作用の S⁴ の saddle が de Sitter のエントロピー $A/4G>0$ を与える符号)。 2 次形式の辞書 (曲率の 2 次の項が逆伝播関数の各成分に与える係数) も、 球面で曲率の符号を確かめた同じ code で導き直す。 (iii) loop で誘起した係数なら、 loop の全体の符号も絶対量に結ぶ (例: Weyl² 項の log の係数は、 どの unitary な自由場でも $-(c/2)$ × log で、 $c>0$ は Weyl anomaly の係数 = $\langle TT\rangle$ の規格化)。 全体反転の foil で、 留数の主張と (iii) の両方が落ちることを確かめる ([#absolute-sign-external-anchor](#absolute-sign-external-anchor))。
3. **極は繰り込まれた係数で探す**: 2 階の係数を同じ loop の log の項だけから取る読み (冪の発散の列を落とした読み) は物理の読みではない — 落とすには冪の列をちょうど打ち消す必要があり、 残る係数の符号も物理の符号とは限らない。 伝播関数に入るのは繰り込まれた (観測される) 係数で、 極の有無・位置・ノルムはそれを入れて判定する。 log の係数そのもの (正則化に依らない) には意味があり、 意味がないのは log の係数だけで極を論じること。
4. **cutoff の外の零点で判定しない**: 繰り込まれた係数を入れて零点が cutoff より上に出たら、 その位置は regulator の profile に依る = その有効作用は極の有無を決めない、 と書く。 cutoff より下の零点が出る条件 (2 階の係数を裸の項でどこまで打ち消したら出るか) を数で示す。

## <a id="closed-form-transcription-carries-its-metric"></a>検証 script の閉形式を数値 notebook に写すときは、 符号を「その閉形式の計量」 ごと写す — 確率の cross 項は $A_0^*A_1$ であって $A_0A_1$ ではない

**Pattern** (実測、 2 件が同じ図で同居): (1) spinor 縮約の閉形式を mostly-minus で確立した検証 script が docstring に「原稿は mostly-plus なので −1 倍」 と書いていたのに、 数値 notebook にはその値が符号を落として写された。 縮約 $(\bar u_3\gamma^\mu u_1)(\bar u_4\gamma_\mu u_2)\to4P_1\cdot P_2$ は 4-vector の内積なので、 signature を変えると符号が反転する (spinor の位相規約には依らない)。 一次の振幅の全体符号が反転し、 零次 (散乱なし) 項との干渉が constructive ↔ destructive で入れ替わった。 大きさの検査 ($|A_1|^2$、 零次と一次の交点、 符号反転の位置) は全部 PASS のままなので、 fleet は何も言わない。 (2) 原稿が「零次の共役を掛ける」 と書きながら位相だけ落として分母の $(1+i\cdots)$ を共役し忘れ、 notebook が `A0 A1 + c.c.` をそのまま継承した。 $|A_0+A_1|^2$ の cross 項は $A_0^*A_1+{\rm c.c.}$ で、 二つは $A_0$ が位相を持つ帯 (波束の広がり因子 $\sim1$) でだけ違うため、 まさにその帯にある符号反転の位置と回数が変わっていた。

**Rule**:

1. 閉形式を別の文書・notebook に写すときは、 **その閉形式の計量・規約を値と一緒に運ぶ** (docstring の「原稿は −1 倍」 は写す側が当てる義務)。 写した先では、 符号を運ぶ量 (零次との相対符号 = 干渉の向き) に外部 anchor を 1 本置く: 一次項 $=iM$ なら $S=1+iT$ の規約で 斥力 ⇔ $M<0$ (同符号電荷の vector 交換の非相対論極限 $M=-(2m)^2\tilde V$)、 吸収 ⇔ 光学定理の $\mathrm{Im}\,M>0$ — [`#absolute-sign-external-anchor`](#absolute-sign-external-anchor) の一次振幅版。
2. cross 項は $|A_0+A_1|^2-|A_0|^2-|A_1|^2$ を**別経路で数値評価して恒等式で assert** する (共役の取り違えは大きさの検査では出ない)。 図に $|A_0+A_1|^2$ 自体を 1 本足せば、 cross 項の符号が目で見える (足したことで (2) が露見した)。
3. t-channel propagator の幅 $m^2\to m^2-im\Gamma$ が作る虚部は s-channel の吸収ではない: その符号は光学定理の制約の外にあり、 物理の吸収振幅と逆向きにもなる。 toy の幅由来の干渉の符号を物理の主張に使わない (使うなら振幅を物理の位相 〔$(\rho+i)\sigma_{\rm tot}$ 型〕 に置換する)。

## <a id="checker-reads-what-the-text-states"></a>数値照合の script が、 本文と同じ量を同じ場所で読んでいるかを確かめる — 一致していても基準量か読む場所が違うことがある

**Pattern** (実測): 本文の数値と照合 script の出力は一致していて、 照合は PASS していた。 しかし (1) 本文が「ある波長のまわりの ±X」 と書いた帯域を、 script は別の波長で換算していた (帯域を周波数で求めて波長に直す換算は λ² に比例する = 波長が 2 倍違えば値は 4 倍違う)。 (2) 本文の「零点が A から B へ変わる」 は、 補正で非対称になったスペクトルの片側だけを読んだ値で、 反対側では逆向きに動いていた。 どちらも、 本文の文から独立に計算した別の目が見つけた (照合の PASS は「script と本文が同じ数字を言う」 ことしか言わない)。

**Rule**:

1. 換算を含む数値 (周波数 ↔ 波長、 強度 ↔ 振幅の減衰率、 幅の定義) は、 照合 script の換算に使った基準量 (どの波長・どの規約) を本文の文の基準量と 1 対 1 で確かめる。 script の入力に本文の文と違う名前の量があれば、 それが食い違いの候補。
2. 非対称になりうる量 (補正を入れたスペクトル、 片側の零点、 符号の変わる点) は両側で読み、 本文の値がどちらの側かを文に書く。 片側の値だけを書くなら、 反対側の値を記録に残す。
3. 照合 script を書いた人と別の目 (盲検・別の vendor) に、 **本文の文から**照合させる。 同じ script の再実行は同じ読み違いを繰り返す ([`#closed-form-transcription-carries-its-metric`](#closed-form-transcription-carries-its-metric) と同じ形)。
4. <a id="checker-shares-the-approximation"></a>照合 script が、 原稿の数を出したのと同じ計算の出力 (同じ probe の json) を読んでいると、 その計算の近似や規約の誤りごと PASS する。 近似の式で出した数 (定常の率・断熱の近似・雑音の置き方) は、 別の方法 (時間発展の直接の積分・規約の定義からの導き) で 1 回出し直し、 近似が成り立つかを決める parameter を記録に書く。 実測: 短いパルスで散乱する光子の数を、 定常の散乱率を強度の包絡で積分して数えていた。 パルスの帯域が線幅と同じ程度だと、 直接の積分の値は定常の式の √π n e^{n²} erfc(n) 倍 (n = γ√σ、 γ = Γ/2 は励起の振幅の減衰率、 強度の包絡 ∝ e^{−t²/σ}。 n = 1 で 0.76、 n → ∞ で 1) で、 照合も定常の式の値を読んで通っていた。 同じ照合は、 単位効率のヘテロダインの雑音 (複素振幅の分散 1 光子 = 直交成分ごとに 1/2) を半分に置いた値も通していた。
5. <a id="same-name-different-normalization"></a>図の水準と、 表や本文の同じ名の数を突き合わせる。 規格化の点や和の取り方が違うと、 簡単な倍率だけずれ、 caption はそれを言わないことがある (実測)。 逆に、 別の 2 つの量が偶然同じ印字の値になることもある = 値の一致を裏づけに使う前に、 その札がどの量のものかを式で確かめる。
6. <a id="checker-shares-the-constant"></a>**図・表の script と照合の script が、 同じ丸めた定数を使っていると、 照合は通るのに印字の桁が違う** (実測)。 定数の丸めの差は、 高い冪で効く量では冪の数だけ大きくなり、 丸めの境をまたぐと印字の桁が変わる。 検収も同じ見落としをする: 著者側の出力に合うように、 検収がその定数に合わせて計算すると、 同じ値が出て「一致」 と書ける (実測)。
   - 照合と検収の定数は、 著者側の script から写さず、 出典の値から自分で取る。
   - 合わない欄が出たら、 著者側の定数に替えて合わせて終わりにせず、 2 つの定数での値を欄ごとに並べ、 印字の桁が変わる欄を食い違いとして記録する。
   - 定数を直すときは、 図・表・本文・照合を同じ変更で直し、 桁の変わる欄を全部挙げる。

## <a id="printed-number-registry"></a>原稿が印字する数は全数を登録して pin する — 原稿の断片・印字の桁・記録した食い違い・誤った規約の対照

**Pattern** (実測): 長い期間に results の file から写した原稿の数を、 入力から計算し直して印字の桁で照合すると、 個々の照合 ([#checker-reads-what-the-text-states](#checker-reads-what-the-text-states)) が通っていても、 次の 5 つの型の食い違いが出た。

1. **二重丸め** — 記録に 3 桁で残した値 (…5) を、 さらに 2 桁に丸めて印字した。 元の値 (…48) を 2 桁に丸めると 1 小さい。 不確かさの括弧の最後の桁でも同じ形が出た。
2. **合成の構成の parameter を、 データの統計量として印字した** — 較正のための合成の構成を「データに合わせる」 ときに中心を目分量で置き、 その構成の parameter がデータの値として表と本文に入った。 データから計算すると数値がずれ、 一緒に印字した検出率もその構成の値だった。
3. **定性の label に計算の記録が無い** — 結果の表の型の名 (「一様」「1 点が支配」 の類) に判定の基準と計算が無く、 計算し直すと逆の型だった。
4. **下限を切り捨てで書いた** — 下限として印字した数を丸めれば 1 つ上になる。 下限なら保守側だが、 登録で「下限」 と宣言しないと照合が落ちる。 文の直しで下限を言う語を外したら、 その数は同じ値の他の箇所の桁に丸め直し、 登録の型も丸めに戻す (切り捨ては語に守られていただけ = 語を外すと、 同じ条件の違う丸めに見える。 実測)。
5. **観測値での率を、 粗い格子の内挿で出していた** — 偽警報の率を、 観測した分散を挟む 2 つの格子点の内挿で書き、 帯の 2 つの端を別々の手法の値から取っていた。 観測値に合わせた ensemble で直接回すと、 印字の旗と同じ手法での率は内挿の帯の上の端より大きかった。

**Rule**:

1. 原稿が印字する数を 1 件ずつ登録表に書く: (a) その数を含む原稿の source の断片 (test は断片がまだあるかを確かめる = 原稿で数を書き換えると test が落ち、 登録の見直しを強制する) (b) 印字の文字列 (c) 入力からの再計算 (d) その数を既に pin している test の名 (e) 状態 = 一致 / 外部の引用 (追跡している text cache の印字で照合) / 食い違い。
2. 照合は印字の桁で行う: 小数 d 桁の印字 p は |x − p| ≤ ½·10⁻ᵈ。 範囲「a–b」 は再計算の最小と最大で。 「≈」 と下限は、 許容と型を登録に書く。 既存の pin が印字の桁より緩いなら、 その旨を表に残す。
3. 食い違いは「印字に一致しない」 と「記録した再計算値に一致する」 の両方で pin する。 test は通り続け、 原稿が直された時点で断片の照合が落ちるので、 状態を一致に戻す。 原稿は直さない (直すかは著者が決める = [`manuscript-claim-ownership.md`](manuscript-claim-ownership.md))。
4. 対照 (foil) を置く: 近い規約の誤り (自由度を N−1 にする・非対称誤差の反復で χ² を出す・look-elsewhere を外す・別の手法の posterior で読む・peak の閾値を変える・BIC を AIC にする) で印字が出ないこと。 再計算を印字の 1 単位ずらすと一致しないこと (許容が印字より緩くない)。 食い違いの出所が分かったら、 その誤った経路が印字を再現することを「出所の対照」 として pin する。
5. 仕組みが空でないことを mutation で示す: 印字を変えた登録・断片を変えた登録・入力の cache を隠した状態が、 それぞれ不一致・断片なし・理由を名指した skip になること。
6. 印字は full precision の値から丸める。 丸めた中間の値 (results の file の桁) から丸め直さない。
7. データに合わせた合成の構成は、 その parameter をデータから code で計算し、 一致を assert する。 構成の parameter をデータの統計量として印字しない。
8. 表の定性の label には判定の基準を書き、 計算を記録に残す ([`writing-discipline.md#no-unshown-verification-claim`](writing-discipline.md#no-unshown-verification-claim) の表の版)。 型を分ける label (外れ値・ばらつき・2 群の類) なら、 基準の較正のしかた = [#classifier-claim-calibration](#classifier-claim-calibration)。
9. 生成器を同じ seed で回し直して一致するのは再現性の検査で、 生成器の正しさの検証ではない (正しさは独立実装か spot-check の仕事)。
10. 2 つ目の project で同じことをするときに、 登録・照合・対照の engine を層1 の道具にする ([#second-example-refine](#second-example-refine))。
11. 観測値での率 (偽警報・検出率) は、 観測値に合わせた ensemble で直接回して出し、 印字の旗と同じ手法で読む。 粗い格子の内挿は、 格子点の二項誤差と曲線の曲がりで偏る。 図の帯をその直接の計算から引いたら、 その計算の点を図に描いて凡例で名指す (格子の曲線が帯の外を通ると、 帯の出所が図から読めない)。
12. 別の worker や前の pass が書いた案の文を原稿に当てるときも、 案の数を当てる前に登録して照合する。 案は検証前の主張で、 実測では案の範囲の端が切り捨てで、 丸めると 1 つ上だった。
13. <a id="fragment-check-all-entries"></a>断片の照合は登録の全件に当てる。 値の再計算を他の test に任せる行 (1 の (d)) も、 断片がまだあるかは登録表の test で確かめる (断片の照合は再計算が要らないので安い)。 test が自分で再計算する行だけに断片の照合を当てると、 他の行の断片は原稿の直しで古くなっても test は通り続け、 登録表を全件で回す実行だけが失敗する = その実行を回すまで誰も気づかない (実測)。
14. <a id="notation-only-fragment-failures"></a>原稿の表記を一括で直す pass (有意度の数と σ の間の空白、 不確かさの括弧を macro に、 量の添字、 自由度を算術つきに) は、 印字の数を変えずに断片の照合を一斉に落とす (実測: 落ちた行は全部、 数が同じで表記だけが変わっていた)。 落ちた行は 1 行ずつ分ける: (a) 古い断片と今の文から数字を全部抜き出して並べ、 印字として照合する数が今の文に残っているかを見る (b) 古い断片を消した commit と今の文を入れた commit を `git log -S'<断片>' -- <tex>` で引く (2 つが違えば、 間の版の文も読む) (c) 断片だけを今の文に替え、 再計算・対照・1 単位ずらしの検査がそのまま通るかを見る。 数が同じで (c) が通った行だけ断片を直し、 数が変わった・文が消えた行は直さずに著者に返す (原稿の印字と再計算のどちらが正しいかは照合の側で決めない)。 引用符の中の外部文献の語句も表記の pass に巻き込まれることがある = 数が同じなら断片は直し、 引用の表記は著者に知らせる。 予防 = 表記の pass の受け入れ検査で登録表の test を回し、 同じ pass で断片を直す ([#rename-sweep-printed-number-pins](#rename-sweep-printed-number-pins))。

## <a id="classifier-claim-calibration"></a>「この統計量で型を分ける」 と書く前に、 観測に合わせた合成で混同行列を測る — 感度だけでは label の当たる率は分からない

**Pattern** (実測): 統計量の「型ごとの典型の形」 (外れ値 1 つ・広いばらつき・2 群でそれぞれ形が違う) を理由に、 その統計量で型を分けられると本文に書いていた。 観測と同じ誤差の並びと同じ分散に合わせた合成で測ると、 その統計量の分布は型の間でほとんど重なっていた。 別の部品 (1 点を抜くと分散の警告が消えるか) は本物の外れ値には敏感だったが、 外れ値の無いばらつきでも同じ反応がよく出た = 感度だけを見て「外れ値を見つける」 と書くと、 型を混ぜたときの「外れ値」 の label の多くは本物でない。

**Rule**:

1. **規則と合成の作り方を、 対象の統計量を計算する前に commit で固定する** — 判定の段・閾値の決め方・合成の家系・読み方 (何倍で「示された」 と言うか) を note の節に書いて commit し、 対象の統計量はその後に計算する。 後で気づいたことは別の節 (事後の注) に足す。 締めで、 固定した節を見出しで切り出し、 固定した commit の同じ範囲と 1 字も違わないことを code で確かめる。
2. **型ごとに純粋な家系を作り、 分散の統計量は観測値に厳密に合わせる** — 家系を混ぜると真の型が決まらず、 混同行列が読めない。 誤差の並びは観測のまま、 χ² のような分散の統計量は replica ごとに観測値と等しくする (平均で合わせない)。 分散の大きさが家系で違うと、 型でなく分散の大きさで「分けた」 ように見える。 各家系の構造を 1 つの振幅に持たせると、 重みつき平均からの残差の 2 乗和は振幅の 2 次式になるので、 2 次方程式の正の根で合わせられる (雑音だけで目標を超えた replica だけを引き直す)。
3. **閾値を決める replica と率を測る replica は別の乱数列にする** — 同じ列だと、 閾値のゆらぎがその列に合わさって偽警報が少なく見える。 seed は (case・家系・用途・番号) から作り、 並列の worker の数で結果が変わらないことを test で確かめる。
4. **報告は混同行列と、 label のうち本物の割合の両方** — 真の家系ごとに各 label の率 (二項の標準誤差つき) を出し、 家系を等しく混ぜたときに各 label のうち本物がどれだけかも書く。 感度 (本物を拾う率) だけを書かない。 等しく混ぜる割合は仮定で、 現実の型の頻度ではないと添える。
5. **観測した 1 件は、 規則の label のほかに家系ごとの密度の比で読む** — 観測した統計量の点での家系の密度の比 (尤度比) を出す。 「示された」 と言う強さ (例: 3 倍以上) は 1 で前もって決める。 label だけでは、 観測が判定の境界のどれだけ内側にいるかが落ちる。
6. **構造が分かっている case を陽性対照にする** — 期待する型を計算の前に宣言して当てる。 label が期待と合っても、 密度の比が小さければ「分けられる」 根拠にはならない。
7. **本文の主張は測った率に合わせて絞る** — 分けられなかった型の組は「この統計量では分けず、 別の部品 (分布の形を見る層・前もって宣言した群の検定など) が分ける」 と書く。 絞るかは著者が決める ([`manuscript-claim-ownership.md`](manuscript-claim-ownership.md))。 絞ると、 その統計量を文献の道具と対比した文 (「より狭い問いを立てる」 の類) が成り立たなくなることがある = 一緒に読み直す。
8. <a id="control-fixed-factors"></a>**「検出には X が要る」「X が無いと検出力が 0」 と書く前に、 対照の設定が X のほかに何を 1 つの値に固定していたかを全部並べ、 1 つずつ動かす** — 合成の対照は、 X だけを替えたつもりで、 別の性質 (群の大きさの比・総数・ばらつきの形) も 1 つの値に固定している。 率が 0 でも、 X が無いためか、 固定した別の性質のためかは、 その対照からは分からない (実測: 同じ code・同じ種のまま、 固定していた別の性質だけを替えると、 X が無くても検出力が出た)。
   - 率を印字する図の説明文と本文に、 その率を出した設定の固定値を 1 句で書く。 書いていないと、 読む人も確かめる人も条件に気づけない。 相手の値からの差を誤差で割って数えた率では、 割る誤差に相手の誤差を入れたかも固定値に数える ([`matplotlib-figure-qa.md#caption-read-alone`](matplotlib-figure-qa.md#caption-read-alone))。
   - **確かめも同じ設定なら、 数の再現であって一般化の確かめではない** — 別の種での回し直しも、 雑音を入れない配置での確かめも、 固定値が元と同じなら同じ答えを出す (実測: 両方が通っていた)。 確かめを頼むときは、 固定値のうち少なくとも 1 つを替えた回しを完了条件に入れる。
   - **群を釣り合わせるときは、 本数でなく重み (1/σ²) の和を両側で印字する** — 決まった誤差の並びをくり返して並べ、 半分で割ると、 本数が同じでも重みの和は偏ることがある。 偏ったままの 0 に近い率を「釣り合わせても鳴らない」 と読み違える (実測)。
9. <a id="mechanism-exclusion-range"></a>**「この仕組みでは観測のこの形は作れない」 と書く前に、 仕組みの強さを弱い側から極限まで走らせる** — 合成で試した強さの範囲 (引用誤差が小さすぎる倍率・そのばらつきなど) で出なかったときに言えるのは、 「試した範囲では出なかった」 まで。 仕組みを 1 つ除く主張は、 残った候補を結論に押し上げるので、 範囲の狭さがそのまま誤った結論になる (実測: 倍率を小さい側でだけ振った合成で「作れない」 と書き、 範囲を広げると、 観測との差は標準誤差の数倍に縮み、 比べ方を替えると消えた)。
   - **極限が閉じた形で書けるなら、 合成の前に計算する** = 合成の範囲が足りているかがその値で分かる。 例: 残差の散らばりから誤差を拡大した重みつき平均は、 引用誤差がどの測定でも同じ倍率で小さすぎて、 その倍率が十分大きい極限で、 真の値からの外れ ÷ 拡大した誤差が自由度 N − 1 の t 分布に従う。 「± 2 倍の誤差」 が真の値を含む割合は、 N が小さいほど 95% から離れる。
   - 強さを決める性質が 2 つ以上あれば (倍率の大きさと、 倍率の測定ごとの違い)、 両方を動かす。
   - 観測との差は標準誤差の何倍かで書き、 比べ方の別の選択 (相手の誤差も入れて割るか) でも並べる。
   - <a id="one-matched-statistic"></a>**逆の「この仕組みで観測を作れる」 も、 合わせ込んだ統計量が合うことだけでは書かない** — 仕組みの強さを 1 つの率に合わせれば、 その率は合う。 合わせるのに使っていない統計量を 1 つ以上予言させて比べ、 誤差の並びと件数は実データのものを使う (実測: 合わせた率は合ったが、 合わせていない統計量の形は出ず、 主な仕組みの候補から外れた。 作り物の誤差の並びで「作れる」 と書いた文は、 実データの並びに替えると一部の組で届かなかった)。
   - <a id="one-sided-reach"></a>**「観測以上になる割合」 だけで、 仕組みを除いたり残したりしない** — 仕組みを強くすれば、 どの数もいつかは観測を越えるので、 この割合は、 走らせた範囲の上の端で決まる。 仕組みがいちばん効く組の数を隣に選び、 「そちらは観測以下のまま、 こちらが観測以上になる」 割合を並べる (実測: 片側だけの割合は、 範囲を広げると決めた線を越えたが、 組にした割合は、 同じ範囲で越えなかった)。
   - 全部の件に同じ強さでかける形と、 一部の件にだけ大きくかける形は、 別の範囲である。 片方だけを走らせたなら、 文にそう書く (実測: 一律の強さだけを走らせた答えを「この仕組みだけでは出ない」 と書くと、 一部だけが大きく外れる形まで退けたことになった)。
10. <a id="best-split-restates-dispersion"></a>**データから選んだ最良の分け方の有意度は、 全体の散らばりの言い直しに近い** — 値の順に並べて群の間の差が最大になる所で切ると、 山が 1 つの正規分布でも、 群の間の項が全体の平方和の約 2/π (64%) を持つ。 だから有意度は全体の χ² の平方根にほぼ比例して大きくなり、 「2 つに分ければ両側とも合う」 も、 散らばりが中くらいで測定が少なければ山が 1 つでもほとんどの場合に成り立つ (合成で実測)。 構造の証拠に使うなら、 有意度でなく比 (群の間の項 ÷ 全体) を、 同じ本数と誤差の並びで山が 1 つの合成から出した分布と比べる。
11. <a id="synthetic-selection-unit"></a>**合成に「実データと同じ拾い方」 を当てるときは、 拾う単位と代表の選び方を本番の code から写し、 合成の側で落としたものの中身を開いて読む** — 本番の「1 件」 が複数の系列 (同じ出典から出た別の量など) をまとめたもので、 時点ごとに代表を 1 つ選んでいるなら、 合成も全部の系列を引いて同じ規則で選ぶ。 自分で足した整合の検査 (単位がつながらない・値が離れすぎる) で落とすと、 まとめの片方と、 値が本当に大きく動いた系列が黙って消える (実測: 落とした件数は表に出していたが、 中身を開くまで単位の違いだと思っていた)。
   - **別の code との一致は、 読みの誤りを出さない** — 2 本目の code が同じ読みを写していれば、 数は全部一致する (実測: 上の誤りを含む版でも、 別の code・別の乱数との照合は通っていた)。 一致が示すのは「書いた読みのとおりに計算している」 まで。 読みのほうは、 代表と落としたものの一覧を本番の出力と突き合わせて見る。
   - 数える前に、 決めた文だけでは 1 通りに決まらない所を、 入力の形 (件数・重なり・時点の数) だけを見て洗い出し、 案をつけて決める人に渡す。 結果の数を見てから決めた読みは、 1 の「別の節」 に、 見た後と書いて足す。
   - <a id="selection-path"></a>**拾う経過も写す** — 本番が「測定が増えるたびに見て、 初めて線を超えた時点」 で拾うなら、 本数を固定して拾う合成で出した見込みや上限は使えない。 線を超えないまま長く残った系列は、 それ自体が選ばれた系列である (実測: 本数を固定した合成から「見込みは上限」 と書いて決めごとに入れ、 経過を入れた合成でその上限を超えた)。
   - <a id="post-selection-baseline"></a>**比べる基準も、 拾った後の値にする** — 食い違いの大きさで拾うと、 拾わないときの値から基準が動く。 拾わないときの値と比べると、 在る片寄りを「印が無い」 と読む (実測)。 動かない量もある: 誤差が独立な正規分布で正しければ、 重みつき平均は測定どうしの差と独立なので、 差だけで決まる拾い方の後でも、 平均が真の値から外れる割合は名目のまま。 裾の重い分布では動く。
   - <a id="selection-already-in-baseline"></a>**基準に入れた拾い方を、 残った差の理由にもう 1 度使わない** — 拾った後の見込みと実際がまだ違うとき、 「拾ったからだ」 は見込みの中で使い終えている。 拾わない見込み・拾った見込み・実際の 3 つを並べ、 拾い方の分 (1 つめと 2 つめの差) と、 説明の付いていない残り (2 つめと 3 つめの差) を分けて書く。 残りの理由が数えに無ければ「分からない」 と書く (実測: 拾っていない組と比べただけで「小さいのは拾ったから」 と書き、 検収で直った)。
   - <a id="random-regrouping-baseline"></a>**記録の中を群にまとめた数を、 まとめない数と比べるときは、 同じ大きさの群にでたらめに分けた数を隣に置く** — まとめると群の中の散らばりが平均で消えるので、 群に意味が無くても、 2 つの散らばりの比は記録ごとに 1 の上下に散る。 どの測定がどの群かの名が無くても、 群の大きさだけで作れる。
     - 判定の表の 0 の欄は、 拾い方から来ていないかを先に見る = 一方の数が線を超えた記録だけを集めた表では、 「もう一方だけが超える」 は初めから起きにくい (実測)。
     - 同じ測定を多く含む記録が 2 件以上在れば、 1 件ずつにした組み合わせを全部作り、 でたらめな群が実際以上になる割合を幅で書く。 幅の中でも端に近ければ、 「違いが在る」 とも「群は関係ない」 とも書かない (実測)。
12. <a id="fresh-noise-both-sides"></a>**2 本の合成の code を照らして差の偏りを疑ったら、 両側を新しい乱数で回し直す** — 保存した結果を参照にすると、 その乱数の揺れが、 比べるたびに同じ向きに入る。 m 個の「差 ÷ 標準誤差」 の平均は、 偏りが無ければ 0 のまわりに 1/√m の幅で散る。 そこから外れたら、 個数を増やして両側とも引き直し、 差を割合そのもの (ポイント) でも書く (実測: 数十個の平均で幅の約 3 倍に見えた差が、 両側を新しくして個数を増やすと幅の中に入った)。
13. <a id="null-verdict-power"></a>**「見えない」「独立の範囲」 という名を判定の段に付ける前に、 その効果が在る世界で、 その段に落ちる割合を測る** — 件数の少ない数えでは、 効く大きさの効果が在っても「見えない」 の段が過半になることがある (実測)。 効果の大きさを 2〜3 通り置き、 大きさごとに各段の出る割合を表にして、 判定の文の隣に「この大きさなら何割は見逃す」 と書く。 段の名が片方の読みに有利なら、 有利な側がそれを言う。
14. <a id="null-world-range"></a>**偶然に出る確率は、 帰無の世界が 1 つに決まらないなら幅で書く** — 帰無の側に未知の強さ (引用誤差がどれだけ小さすぎるか) があると、 確率は世界ごとに桁で変わる。
    - 別の統計量 (1 件ずつの外れの割合など) で外せない世界を全部並べ、 いちばん不利な世界の確率を落とさない。 外す線 (両側で何 %) は、 確率を見る前に決める。
    - 世界を混ぜた 1 つの確率を出すなら、 混ぜ方をいつ決めたかと、 混ぜる前の幅を添える (実測: 数を見た後に選んだ混ぜ方の確率だけを書こうとしていて、 いちばん不利な世界の値はそれより桁で大きかった)。
    - 並べる統計量の全部で、 同じ世界の一覧を使う (実測: 統計量ごとに違う一覧から幅を取った表が、 検収で見つかった)。
15. <a id="split-explanation-needs-count"></a>**分けて差が出た組に「〜を拾っている」 と性質の名を付ける前に、 その性質を組ごとに数える** — 2 つの分けが似た形になっても、 同じ理由とは限らない (実測: 2 つの分けに同じ性質の名を付けて書いたが、 数えると、 片方の分けではその性質に違いが無かった)。 札が何で分かれているかは、 札の名でなく、 札を付けた規則を読んで書く。
16. <a id="failure-list-picks-the-winner"></a>**模型を替えた効果を、 「前の模型が外した数のうち、 いくつ直ったか」 だけで書かない** — 外した数の一覧は前の模型で選んだものなので、 替えた模型が何も良くしていなくても、 一部は幅の中に戻る。 替えた模型が新しく外した数は、 その一覧に出ない (実測: 一覧の一部は直ったが、 同じ行の全部で数えると、 外した数は増えていた)。
    - 同じ行の全部で、 外した数を両方の模型について数え、 一覧に残った数と並べて書く。 どちらかの模型で合わせるのに使った数は、 両方の数えから外す。 行の集まりが重なるなら、 個数を確率に直さない。
    - 合わせた集まりと、 合わせていない集まりを分けて見る (実測: 替えた模型は、 合わせた集まりの予言を近くし、 別の集まりの予言を悪くした)。
    - 幅は、 作り直し 1 回ごとに全部の件を足した和から作る。 期待値の和だけを残すと、 実際が幅の外かどうかを後から言えない。 模型どうしは同じ乱数の種で作ると、 差が乱数の揺れに埋もれない (2 本の code を照らすときは逆 = [#fresh-noise-both-sides](#fresh-noise-both-sides))。

## <a id="equal-length-interval-comparison"></a>区間の集まりと 1 つの区間の「含んだ率」 は、 長さをそろえて比べる — 重なりのある区間は、 比を 1 回掛けただけではそろわない

**Pattern** (実測): 区間の集まりで答える推定と、 1 つの区間で答える推定のどちらが目標の値をよく含むかを、 含んだ数だけで比べると、 長い方が有利になる。 そこで各区間を (相手の長さ ÷ 自分の長さ) の比で縮めてそろえたつもりでいたが、 重なっていた区間が離れ、 合わせた範囲は相手より長いまま残った (伸ばす向きでは、 新しく重なって届かない)。

**Rule**:

1. そろえる前と、 両方の向き (相手をこちらの長さに / こちらを相手の長さに) を並べる。 片方の向きだけだと、 そろえ方の選びが結論に入る。
2. 長さは、 重なりを 1 回だけ数えた、 合わせた範囲の長さで測る。 足し算の長さは、 重なる区間で相手に余分な長さを与える。
3. 各区間を、 まん中を動かさずに同じ比で伸び縮みさせるなら、 **合わせた長さが相手と等しくなる比を解く**。 合わせた長さは比について切れ目なく増えるので、 二分法で必ず解ける。 そろえた後の長さ ÷ 相手の長さを印字して、 1 になっていることを見る。
4. 別の code での確かめは、 比を解かずにできる: 点 v に初めて届く比 q = min |v − 中心| ÷ 半幅 を出し、 その比での合わせた長さが相手の長さを越えていなければ、 v は含まれる。

## <a id="blind-count-stages"></a>決めた線で記録を数えて率を出す解析は、 段ごとに開けて段ごとに commit する — 分母の小さい率は、 正規近似の区間で比べない

**Pattern** (実測): 記録の一覧から条件に合うものを拾い、 率を出し、 前もって決めた線に当てる仕事は、 決めの文を先に固定しても 3 か所で「見る前に決めた」 が崩れる。 道具を試す間に本当の数が見える / 条件を通る件数が足りず、 決めた線では「決まらない」 としか言えない欄が出る / 数を見た後に足した分けが、 先に決めた欄と同じ顔で並ぶ。

**Rule**:

1. **道具は、 照らす相手の値をでたらめな数に置き換えて、 全部の表を出す段まで通す** — 分母・組・誤差は本物のまま、 結果を決める列だけを乱数にする。 欄の形・丸め・小さい分母に率を出さない決まりの誤りは、 これで本当の率を見ずに見つかる。 置き換えに関わらない本当の数 (件数など) が見えたら、 見えた物を並べて記録に申告する。
2. **件数だけを先に出す** — 率を出す前に、 条件を通る件数だけを出して commit する。 「決まらない」 に決まった欄がここで分かり、 もう 1 つ読む欄を、 率を見る前に名指せる。 名指した欄は、 主の欄と分けて書く。
3. **率は決めた順に 1 表ずつ出し、 1 表ずつ commit する** — 決めの文・道具・件数・各表・後から足した決めの時刻の並びを、 結果の file に 1 つの表で残す。 検収する人は、 その並びを commit の時刻と照らせる。
4. **数を見た後に足した分けには、 判定の線を当てない** — 節の分け方は [#classifier-claim-calibration](#classifier-claim-calibration) の 1。 分けを何通り試したかも書く (1 つの分けで偶然に 5% で出る差でも、 独立な 10 通りを試せば、 どれかに出る確率は 4 割)。
5. **2 本目の code が入力の読み手を共有していたら、 そう書く** — 全部の欄が一致しても、 読み違いは見えない (理由 = [#synthetic-selection-unit](#synthetic-selection-unit))。
6. <a id="small-denominator-rate-difference"></a>**2 つの率の差は、 片方の分母でも小さければ、 差 ± 1.96 × 標準誤差 で判定しない** — 率が 0 か 1 に近いと標準誤差が小さく出て、 本当は同じ率でも「差がある」 になる。 二項分布の全部の組を足した確率は、 分母 20 と 100 で、 率 5% なら 27%、 10% なら 13%。 それぞれの率の Wilson の区間から組む形 (Newcombe の方法) なら、 同じ 2 つで 4% 以下。 使う形は、 予定の分母でこの確率を計算してから、 率を見る前に決める。
7. <a id="sum-of-nominal-rates"></a>**件数ごとに名目の率が違う区間は、 含んだ数を、 1 件ずつの名目の率の和と比べる** — 順序統計量の区間は、 測定の本数で名目の率が飛び飛びに決まり、 「90% の区間」 と呼んでも 90% ちょうどにならない。 決まった 1 つの率と比べると、 本数の並びが片寄りに見える。 ずれの大きさは Σp(1 − p) の平方根で測る。 この基準は、 拾い方が測定どうしの散らばりに依らないときのもの = 散らばりの大きさで拾ったなら、 拾った後の基準を合成で出して並べる ([#post-selection-baseline](#post-selection-baseline))。
8. <a id="unknown-label-is-not-random"></a>**機械で付けた札の「分からない」 を、 無作為な残りとして読まない** — 札の付けられなさは欄の書き方 (名前が入るか種類が入るか) で決まり、 それに連れて中身の種類も分かれる (何で分かれたかの読み方 = [#split-explanation-needs-count](#split-explanation-needs-count))。 結果がその組に集まったら、 読む前に、 値を伏せて文献で札を付け直す (手順 = `ai-collaboration/conventions/cold-eyes-isolation.md#literature-labels`)。
9. <a id="exclude-from-tables-not-roster"></a>**「結果をもう見た記録」 を除く一覧は、 前の数えの主の組の名簿からでなく、 結果の欄を出した表の全部から作る** — 主の組に入らなかった記録も、 別の分け・参考の表・合計だけの行で結果が数えられている。 前の道具を回し直して、 結果の欄を計算した記録の番号を全部集め、 名簿との差を番号で出す。 合計にだけ入った記録も「見た」 に数える (実測: 名簿に無い記録が数件、 前の数えの別の表で数えられていた)。
10. <a id="line-changed-after-counts"></a>**件数が足りないと分かって、 結果を開く前に主の組か線を変えたときは、 元の線の答えを先に書き、 変えた線の答えと同じ表に並べる** — (a) 変えた文は、 結果を開く前に commit する。 (b) 変えた人がそのとき何を知っていたか (どの記録の名を見ていて、 そのうち結果の向きを前から知っているものがあるか) を、 答えの隣に書く。 件数だけを見て変えた線でも、 名を見れば向きの見当がつく記録がある。 (c) 元の組と、 足した分を、 分けた数で並べる = 片方だけで成り立っている答えかどうかが見える。 (d) 元の組の答え (値・その組の線・その線での読み) を断りに書くことも、 結果を開く前に決め、 道具に、 読みの文と同じ段で印字させる。 値だけを別の節の表に置くと、 提出の要約から落ち、 読みが替えに依ったことが、 開いた後の検収で初めて文になる (実測)。
11. <a id="count-unit-as-defined"></a>**「N 本以上」 の線で記録を分ける道具は、 決めの文が数えると言った物 (例 = 値と誤差のある測定) をそのまま条件にして数え、 表の行の数で代用しない** — 写した表の 1 節には、 誤差の無い値だけの行・上限だけの行・まとめの行も並ぶので、 行の数は決めの本数より多くなり、 線の近くの記録だけが黙って反対側の組に入る。 合計は変わらないので、 合計の照合では見えない。 同じ人が書いた道具は同じ代用を共有しやすく、 互いの照合も通る (実測: 2 本の道具がどちらも行の数で数えていて一致し、 検収が決めの文から数え直して初めて出た)。 照らし方 = 元の表から、 決めの文だけを見て別に書いた数え方で数え直し、 組の境目にある記録 (N 本のすぐ上とすぐ下) を番号で並べて、 節を開いて見る。
12. <a id="reference-error-makes-agreement"></a>**「集まりの記録が、 基準の値の同じ側にそろうか」 を数えるときは、 基準の側の誤りが作るそろい方を先に量る** — 基準は 1 つの値なので、 その誤りは集まりの全部の記録に同じ向きに効く。 基準の誤差が書かれたものより何倍か大きいだけで、 記録どうしに関係が無くても、 決めた線を越えうる。 (a) 結果を開く前に、 基準の誤差を 1 倍から 5 倍ほどまで動かした合成の世界で、 線が誤って立つ割合を出す。 (b) 見分ける条件を足す = 基準が特に精密な組と、 残りの組のそろい方を比べる。 基準の誤りなら精密でない組に偏り、 記録が共有するずれなら両方に出る。 (c) 「見えない」 と書くときは、 実際の件数・本数・出典の重なりのまま、 知りたい強さが在ったときに線が立たない割合を隣に書く。
13. <a id="one-draw-per-source"></a>**同じ出典が複数の集まりに出るなら、 確率の作り直しでは、 記録ごとでなく出典ごとに乱数を 1 つ引く** — 記録ごとに引くと、 独立な数が実際より多いことになり、 確率が小さく出すぎる。 出典の全部が重なる 2 つの集まり (ある量と、 その比など) は、 片方を外した数も並べる。 <a id="leave-source-group-out"></a>**両方を一緒に外した数も並べる** = 片方だけを外すと、 もう片方が同じ答えを支えるので、 1 件ずつ外す検査では崩れが見えない (実測: 1 件ずつ外しても答えはほぼ変わらず、 出典が全部同じ 2 件を一緒に外すと、 決めた線の内側に戻った)。 対を合わせて数える率では、 件数の多い集まりほど対の数が 2 乗で増えて効く = 外した組が出していた対の数も書く。
14. <a id="exclusion-makes-direction"></a>**組の作り方と除き方が、 結果の向きを作らないかを、 関係の無い世界で量る** — 「上限だけの記録は使わない」 は、 基準が 0 に近い集まりで残った記録を全部片側に寄せる。 「まとめに使われた記録だけで組を作る」 は、 合わない記録が先に外されているので、 独立な記録でもそろって見える。 除き方ごとに、 記録が独立な世界での見込みを出し、 0 でないものは除き方を替えるか、 見込みを引いて読む。
15. <a id="decision-line-assumptions"></a>**線のすぐ外で決まった答えは、 線を作った仮定を動かして引き直してから書く** — 見込みの幅から作った線は、 別の数から決めた値を 1 つに固定していることが多い。
    - その値の幅の両端で、 線も数も作り直す。 片方の端で「どちらの読みとも合う」 に変わるなら、 答えは「分けられない」 の側に置く (実測)。
    - 答えの隣に、 見込みからの離れ (標準偏差の何倍か) と、 線からの離れ (何件か) を書く。
    - <a id="reselect-frozen-value"></a>**模型の値を候補の中から選んで、 予言のために凍結するときも同じ** — 動かして確かめる仮定 (基準の誤差の倍率など) ごとに、 値の選びからやり直す。 選んだ値を固定したまま仮定だけを動かした表は、 その仮定では別の値が選ばれることを見せない (実測)。 替わるなら、 両方の置き方で予言を出し、 2 つの幅を合わせた範囲で読むと、 結果を開く前に書く。
    - <a id="core-right-mean-wide"></a>**「1 件ずつの誤差は芯では正しい」 から「平均の ±1σ は 68% 含む」 は出ない** — 裾の重い分布では、 裾の 1 件が平均を引くので、 平均の外れは芯でも広がる。 合成: 自由度 3 の Student 分布を、 外れの中央値が正しい正規分布と同じになる大きさにすると、 1 件ずつの ±1σ は 66% を含むが、 同じ誤差の 6 件の平均の ±1σ は 57%、 12 件では 55%。 68% を線に使う前に、 裾の重い版の見込みを隣に置く。
    - 線を決める段で、 本当がそれぞれの読みのときに片方だけに決まる割合を出し、 低ければ「分けられない」 が普通の答えだと先に書く ([#null-verdict-power](#null-verdict-power))。
16. <a id="fixed-text-commit-landed"></a>**決めの文の commit が入ったのを見てから、 照らす相手を開く** — commit は、 遠隔が先に進んでいる・hook が止める・別の session が index を持っている、 などで入らないことがある。 気づかずに読み始めると、 「先に固定した」 と言えなくなる (実測: 記録に「先に commit した」 と書いた後で、 入っていなかったと分かった)。 (a) `git log -1 --format='%h %cI' -- <決めの文の file>` が出す番号と時刻を見て、 push まで済ませてから開く。 commit と、 commit が入ったことを前提にする段 (本物を回す・読み始める) を、 同じ 1 行にも、 同じ応答に並べた呼び出しにも入れない。 並べた呼び出しは、 片方が hook や lock で止まっても、 もう片方が走る (実測: 道具の commit が止まり、 1 回だけの本番が先に走った。 [一般形](multi-session-coordination.md#report-after-result))。 (b) 入っていなかったと後で気づいたら、 文を変えずに commit し、 その間に開いたものを名指して記録に書く。 file に書いた時刻も添える。
17. <a id="sealed-file-search-leak"></a>**まだ見てはいけない file が同じ repo に在る間は、 別の用事の検索からも中身が漏れる** — file を開かなくても、 参照を探す検索や一括の表示は、 当たった行をそのまま印字する (実測: 自分の記録を指す所を探した検索に、 後で数える窓が見ないはずの下書きの行が出た)。
    - 閉じた path を検索の対象から外すか、 名前だけを出す形 (`grep -l`) で当たりを見てから、 閉じていない file だけを読む。
    - 見えたら、 出力に戻って、 見えた行が何の行かを確かめてから申告する (実測: 記憶で書いた申告が、 行の種類を取り違えていた)。 その窓に続けさせるかは、 頼んだ側が決める。
    - <a id="prediction-independence"></a>予想を書く前に読んだ資料に、 他の人の見込みが在ったら、 資料の名だけでなく、 どの見込みを見たかまで書く。 書かないと、 予想の当たりが独立な当たりに見える (実測)。
18. <a id="commit-output-unread"></a>**1 回だけ開く数えの出力は、 読む前に commit して push する** — 道具の印字は画面に流さず file に落とし、 終了値と file の在ることだけを見て commit し、 それから読む。 読んだ後の commit では、 直していないことも、 回し直していないことも示せない。 開いた時刻と commit の時刻を提出に書く (検収する人は、 その 2 つと、 後の版で変わっていないことを照らせる。 実測)。 固定した入力が変わっていれば止まる作りの道具なら、 止まった文をそのまま渡し、 自分で直して回し直さない。
    - <a id="open-once-tool"></a>道具の側の作り: (a) 本物の結果の代わりにでたらめな結果を入れて、 表の最後の行まで書く形を既定にし、 検収はその版で受ける。 本物を開くには、 許しの文をそのまま引数に渡させる。 (b) 開く前に、 道具が読む file の全部の sha256 を 1 つの一覧にして commit する。 一覧は手で書かず、 走らせて記録する (Python なら `sys.addaudithook` で `open` と `sqlite3.connect` の 2 つを拾う = SQLite の file は `open` に出ない)。 hook は、 解析の module を読み込む前に付ける = 読み込みの間に開かれた file は、 後から付けた hook には見えない (実測: 初めの一覧から、 先に読み込まれていた module が抜けていた)。 `.pyc` は元の `.py` に直して数える。
19. <a id="known-part-fixes-answer"></a>**数える組の結果の一部をもう知っているなら、 開く前に、 知っている分だけで答えがどこまで決まっているかを計算する** — 前に数えた組から条件で絞り直した組は、 新しい証拠に見えて、 答えがほぼ決まっていることがある (実測: 決めておいた読みの 1 つは、 どの記録が残っても出ようがなく、 別の 1 つは、 残す記録をでたらめに選んでもほぼ必ず出る形だった。 数えた窓も検収した窓も、 開いた後まで気づかなかった)。 前もって線を引くことも、 1 回だけ開くことも、 これを防がない。 もう見た記録を除いて数えられるなら、 それが先 ([#exclude-from-tables-not-roster](#exclude-from-tables-not-roster))。 この項は、 除くと足りなくなるとき・同じ組の絞り直しが問いそのもののときのもの。
    - (a) **届く範囲**: 残す件数を実際と同じにして、 知っている結果のどれを残しても統計量が取れる一番低い値と一番高い値を出し、 決めた読みごとに、 その読みになる値がこの範囲に在るかを見る。 (b) **出やすさ**: 残す記録をでたらめに選んで、 読みごとの出る割合を出す。 (c) 出ようのない読み・ほぼ必ず出る読みがあれば、 開く前に線か問いを替える。 替えないなら、 そう書いてから開く。
    - 「分ける力」 ([#null-verdict-power](#null-verdict-power)) を、 結果を何も知らない世界で出した数のまま、 答えの重さとして引かない。 知っていた分を条件に入れた割合を隣に書く。
    - 新しい情報は、 絞る前と後の**差**と、 絞りで外れた側に在ることが多い。 外れた組の値も同じ表に並べる = 残った組だけが初めから高かったのか、 どの組も同じなのかが見える。
    - <a id="split-with-known-total"></a>**組を 2 つに分けて割合を比べる数えも同じ** — 組全体の当たりの数を前に数えてあれば、 分けた 2 つの割合は、 片方が決まればもう片方も決まる。 分けた後の件数だけを先に出せば、 結果を見ずに、 届く範囲と読みごとの出やすさを計算できる。 「一方の方が高いが、 それでも目標には届かない」 のように条件が 2 つ要る読みは、 差が見えるほど開いた所では、 高い方がもう目標に届いていて、 出ようのないことがある (実測)。
    - <a id="close-without-opening"></a>**開く条件も、 分ける力の数で先に決める** — 「見つけたい大きさの分かれを、 この割合以上で見つけられること」 を、 力を計算する前に commit し、 満たすかは道具に判定させる。 満たさないときに書く文 (「この件数では数えられない」) も先に決めておき、 開かずに閉じる。 閉じた数えからは「効く」 も「効かない」 も言えない。 線のすぐ下で落ちても、 線も、 見つけたい大きさも動かさない。 開かなかった結果は、 記録が増えたときに使える。
20. <a id="null-forces-agreement"></a>**確率を作り直す単位を大きくしたら、 本物の効果でも線を越えられるかを、 開く前に確かめる** — 出典や装置ごとに乱数を 1 つ引く形 ([#one-draw-per-source](#one-draw-per-source)) は、 同じ単位に属する記録を、 関係の無い世界でも必ずそろえる。 1 つの単位が集まりの中身の多くを占めると、 そろい方を数える統計量は関係の無い世界でも高く出て、 本物のそろいと区別がつかない (実測: 効果の在る世界でも、 線を越える割合がほとんど上がらなかった)。
    - 決めの段で、 実際の単位の割り当てのまま、 効果の在る世界を 2〜3 通り作り、 線を越える割合を表にする。 上がらなければ、 その線は「分けられない」 しか出せない。
    - 統計量の値がもう分かっているときは、 帰無の分布だけで答えが決まる = 「開く」 段は残っていない。 帰無の分布を見た時点で答えを見たと申告し、 その後に単位や線を替えない。
    - 越えなかったことを「残らない」「消えた」 と書くときは、 この割合を同じ行に書く。
21. <a id="unit-join-by-name"></a>**記録を実験・装置・出典の単位にまとめる鍵に、 著者の姓だけを使わない** — 姓だけでつなぐと、 同じ姓の別の実験が 1 つになり、 逆に、 名の書き方が 2 通りある 1 つの実験が 2 つに割れる (実測: 両方が在り、 つなぎ直しで単位の数が変わった)。 共同研究の名の無い記録は、 ビーム・標的・反応・検出の方法・年で 1 組ずつ判断し、 つないだ組と切った組を理由つきで表にする。 答えは、 つないだ場合と切った場合の両方で出す。
22. <a id="lookup-prints-results"></a>**開く前に出典や単位を調べる検索は、 結果の欄を印字しない形で打つ** — 文献の名や装置を確かめるだけのつもりで表の行を丸ごと出すと、 値が並んで見え、 向きが分かる (実測)。 要る欄だけを名指して出す。 見えたら、 どの記録のどの値が見えたかを、 開く前に結果の file の頭に書く ([#sealed-file-search-leak](#sealed-file-search-leak))。
23. <a id="statistic-ceiling"></a>**境目を決める前に、 その統計量が取れるいちばん大きい値を記録ごとに出し、 条件ごとに何件が立つかを数える** — どちらも結果を見ずにできる。
    - 「1 件を外したときの動き」 を、 散らばりに合わせて広げた誤差で割ると、 飛び離れた 1 件が大きいほど割る数も大きくなり、 値は頭打ちになる。 上限が境目に届かない記録は、 どんなに食い違っていても「動かない」 に入る。 上限が書かれた誤差だけで決まる形なら、 その分けは、 食い違いの大きさより重みの偏りを見ている。 割る前の動きの分布も並べて、 頭打ちが効いているかを見る。
    - 条件を「または」 でつないだ判定は、 条件ごとに、 それだけで立つ件数を並べる。 片方だけで立つ件数が 0 に近ければ、 確かめは 2 つでなく 1 つ (実測)。
24. <a id="condition-passes-its-own-examples"></a>**前に書いた文 (「X になるのは A のときだけ」) を数で確かめる条件は、 その文が例に挙げた物に先に当ててから固定する** — 文の言葉を量れる形に直すと、 似た名の別の量に替わりやすい (実測: 文の例の 1 つは、 数える前から条件をみたさなかった。 文の量と条件の量が別の物だった)。
    - 例が条件をみたさなければ、 条件を直すか、 条件を「あの文の条件」 と呼ばずに式で呼ぶかを、 結果を開く前に決める。
    - 「X になる」 の側の定義が、 文を書いた時と数える時で同じかも、 例で見る (実測: 別の例は、 数えに使う定義では X にならなかった)。
    - 先に固定する読みの文には、 条件の式を書く。 「あの文の条件では説明できない」 と固定すると、 検収で「数えたのは別の条件」 と分かった後に、 引けない文が残る (実測)。
25. <a id="one-per-group-baseline"></a>**組ごとに 1 件を選び、 選んだ 1 件と残りの割合を比べるときは、 差の基準を 0 と決める前に、 でたらめに選んだときの差を出す** — 残りを組をまたいで 1 つにまとめると、 件数の多い組ほど重く効く。 割合が組の件数と一緒に動いていれば、 選び方に意味が無くても、 差は 0 にならない (合成: 3 件とも「はい」 の組が 10 個と、 12 件とも「いいえ」 の組が 10 個なら、 どの 1 件を選んでも、 選んだ側は 50%、 残りは 15%)。 このまとめ方で「差の幅が 0 をまたげば、 分けられないと書く」 と先に固定すると、 違いの有る無しを確かめない線ができる (実測: 数えた後に基準が 0 でないと分かり、 固定した読みの文のすぐ下に断りを足した)。
    - 基準は、 どれが選んだ 1 件かを伏せたまま出せる = 全部の件に結果の札を付けた段で、 組ごとに 1 件をでたらめに選び、 差の平均と幅を出す。 線は、 それを見てから固定する。
    - 組の中で差 (選んだ 1 件 − 同じ組の残りの割合) を取ってから平均する形なら、 でたらめに選んだときの見込みは 0 になる。 どちらの形を主にするかを、 開く前に決める。 まとめた差を主にしたなら、 組の中の差の平均と、 でたらめなときの差を、 読みの文の隣に置く。
    - 全部の件が同じ札の組では、 どれを選んでも差は出ない。 札の混ざる組の数を先に出し、 分母の隣に書く。 混ざる組が少なければ、 組の総数は比べの大きさを表さない。
26. <a id="same-data-twice"></a>**同じデータを 2 回数えていないかを、 「置き換えられた」 の決まり文句の検索だけで確かめない** — 編集物の注記の言い回しを先に並べた一覧は、 当たらなかった注記を見せないので、 抜けに気づけない (実測: 一覧に無い言い方が後から見つかり、 数える組が替わった)。
    - 注記は、 語で絞らずに全部を 1 度読んで一覧を作る。 新しい言い方が出たら、 足して全部を引き直す。
    - 相手を名指さない形を別に探す: まとめた値の行 (2 つの平均)、 全期間のデータでの解析、 実験の最後のまとめ、 集成のデータを使った解析。 組の中の同じ実験・同じ装置の対を全部並べ、 注記で決まらない対は、 後の論文の要旨を読む。
    - 注記は、 同じ出典の**別の項目**にだけ付いていることがある。 連鎖もある (甲は乙に置き換え、 乙は丙と同じ標本 = 甲と丙は同じデータ)。
    - 読みは 3 段にする: 外す (文が言い切っている) / 分からない (標本が大きくなっただけで、 含むと書いていない) / 別。 主の組は「外す」 だけを外し、 並べる組は「分からない」 も外して、 両方の数を出す。 どの段にするかの文は行を読む前に、 外す行の表は結果を見る前に commit する。
27. <a id="refit-after-set-change"></a>**数える組が替わったら、 その組に合わせた合成の世界と、 そこから出した割合・線・分ける力も作り直す** — 直した数の隣に、 前の組に合わせた割合を置くと、 釣り合わない 2 つが並ぶ。
    - 結果をもう開いた後なら、 作り直した線での読みは、 前の線での読みに替えず、 「線を作り直した後の読み」 として隣に置く。 語が違えば両方を書く。
    - 合成の世界を使わない数えも見る: 実際の値を線にした割合 (「関係の無い世界がこの値に届くのは X%」) は、 実際の値が替わるだけで動く。 前もって決めた「何% より小さければ、 こう書く」 の条件は、 替わった後の値で確かめ直す。
    - 前と後の割合を並べる表には、 組が替わった分と世界が替わった分が混ざる、 と書く。 分けて出せる所は、 前の世界のまま新しい組で回した数も並べる。
    - 門 = 何も外さない組で全部の道具を回し直し、 前の出力と 1 行ずつ照らす。 幅の端は、 足し算の丸めで 1 段動くことがあるので、 動いたマスを数えて並べる (黙って許さない)。
    - 直す所の一覧は、 割合を引いている頁を機械で拾って作り、 道具の出力に在る表の全部を、 引いている文と 1 つずつ照らす (実測: 初めの一覧は、 主の範囲の外の試しと、 別の頁の同じ文を落としていた)。

## <a id="flagged-formula-consumption"></a>付録に「この式は誤り」 の注記が残っているときは、 本文が消費しているかを機械で引き、 本文の数値の出所を辿る

**Pattern** (実測): 原稿の付録に、 以前の検算で付けた「この閉形式は近似の欠陥で誤り」 の注記が数件残っていた。 注記は「本文のある節がこの式を直接使う」「誤差は別の経路で計算するので影響しない」 と消費関係まで書いていたが、 原稿の再編 (分割・移設) の後では、 その節は式を使っておらず、 「影響しない理由」 に挙げた経路の式にも別の誤りの注記が付いていた。 本文の数値は実際には、 付録のどちらの式でもなく、 厳密な入力から別の検算 script が出していた。 一方で、 本文の著者判断待ちの注記 1 つが、 付録の誤った式から出る比を「本文に書ける一般の言明」 の候補に挙げていた (書けば誤りが本文に入る)。

**Rule**:

1. 注記が書く消費関係 (どの節が使う・何が影響しない) は、 書いた時点の原稿についての主張で、 再編で古くなる。 注記を信じず、 本文の全 `\ref` / `\eqref` の参照先と、 注記の付いた範囲の `\label` を機械で突き合わせる。 範囲は行番号でなく label で探し、 既知の参照 1 つを陽性対照にする。 式番号のほかに、 節の label への参照 (「出所 = 付録 X」) と、 本文の中の判断待ちの注記が誤った式の帰結を候補にしていないかを読む。
2. 本文が印字する数値ごとに、 どの script のどの入力から出たかを辿り、 誤った式を通っていないことを確かめる。 そのうえで独立な実装で数値を再現し、 誤った式を使った場合の値を foil として並べる (本文の値と食い違うことが出所の確認になる)。
3. 「誤り」 とされた式は、 数値の前に、 その形式が持つ厳密な一般の不等式と比べる (例: 推定の誤差の量が状態の標準偏差で上から抑えられる、 確率の総和が 1、 正定値性)。 不等式を破る式は parameter に依らず誤り。
4. 注記の「訂正形」 も検証前の主張として扱う。 「最低次で A に近づく」 とあれば、 どの小さな parameter がそれを支配するかを、 他を固定して 1 つずつ動かして確かめる (補正が注記の言う parameter でなく、 別の parameter の 1 次だった実測がある)。 厳密な恒等式が書けるなら、 近似の言明より先にそれを出す。
5. 全空間で定義した量が、 有限の窓・有限の切断では有限に見えても、 測度零の領域 (零運動量など) から対数で発散していることがある。 窓や切断を何桁か動かし、 予言した傾きと比べる。 注記の「厳密な値は有限」 は、 どの極限・どの部分空間についての言明かを書き分ける。

記録は注記ごとに「本文での消費 (0 件ならその旨) / 効く・効かない・既に直っている」 の表にし、 注記の文そのものの古い・不正確な箇所は、 原稿に当てる提案と分けて書く (原稿の式と主張は著者の裁定の後 = [`manuscript-claim-ownership.md`](manuscript-claim-ownership.md))。 浮動小数の比較点の選び方 = [`scientific-computing.md#reference-side-numerics`](scientific-computing.md#reference-side-numerics) の 9、 foil の識別力 = `ai-collaboration/conventions/physics-verification-cycle.md#foil-discrimination-measured`。

## <a id="struck-side-can-be-wrong"></a>共著者が「色の文字 + 抹消線 (strikethrough)」 で出した式の直しは、 消す方が誤りのこともある — 直す前と後の両方から下流の式を導き直して決める

**Pattern** (実測): 共著者が原稿の式を、 足す項を色で、 消す項を抹消線で示して直してきた。 抹消線で消そうとした項が実は必要で、 消す直しの方が誤りだった。 印の向き (色 = 新しい = 正しい) で読むと、 正しい元の形を誤りとして消す。

**Rule**:

1. 直しの採否を、 印の色・直しの量・共著者の確信の強さで決めない。 直す前の版と直した後の版の両方を定義として、 その式から導く先の式 (最後の結果まで) を導き直し、 下流の式が出る方を採る。 片方だけを導き直すと、 「直した後でも出る」 を確かめたつもりで、 元の形が正しい場合を見落とす。
2. 対照 (foil) として、 問題の項を外した形と符号を逆にした形の両方が下流の式を出さないことも確かめる (検算が何でも通す形になっていないことの確かめ)。
3. 長い鞍点の計算などを記号計算で導き直すときは、 外線の変数 (幅・中心・運動量など) を乱数の有理数に置き、 積分変数だけを記号に残すと、 多項式の恒等式として厳密に短時間で判定できる (全部を記号のまま簡約すると終わらないことがある = 実測)。 乱数の組を複数とる。
4. 直しを当てた版で、 色と抹消線の印を外した写しを作るときは [`latex.md#strip-author-colour-marks`](latex.md#strip-author-colour-marks) の確かめを回す。

## <a id="implementation-claim-reachable-states"></a>実装の振る舞いについての文は、 実装が届く状態の集合で確かめる — 状態の全範囲で探すと、 作れない状態が反例に出る

**Pattern** (実測): 本文の「実装では、 この限界に当たるのは境界のごく近くだけ」 を、 状態の parameter の全範囲で走査すると、 境界から離れたところでも当たる状態が見つかった。 その状態は、 実装の操作 (入力の強さの上限・入る時の初期状態・状態を置き換える操作) では作れなかった。 文は実装の届く範囲では正しく、 状態空間の全体では偽。 同じ原稿で、 同じ操作の語が本文の式と実装で違う量に掛かっていて (どの量の変化率を与えるかが違う)、 結論の符号と上界はどちらでも成り立ち、 数の対応だけがある因子だけ違っていた。

**Rule**:

1. 実装についての文を検算するときは、 先に状態の集合を書く: 入る時の初期状態、 操作が変えられる量とその速さの上限、 状態を置き換える操作。 その集合の上で探す。 全範囲で反例が出たら、 それが届く状態かを確かめてから finding にする (届かないなら finding でなく、 2 の書き方の提案)。
2. 文の正しさが届く範囲に依るなら、 依る量 (操作の上限) を文に書くか、 実装の中の話だと限る語を付ける。
3. 同じ語 (操作・加速の類) を本文の式と実装の両方に使うときは、 2 つが同じ模型かを確かめる。 違うなら、 結論 (符号・上界・極限) が両方で成り立つかを分けて検算し、 数の対応 (換算の因子) を記録に残す。 どちらを正とするかは著者の裁定で、 検算の側では決めない。

## <a id="convention-difference-closure"></a>「規約差」 は写像を書いて閉じる — 語で済ませた符号の食い違いは unverified として carrier に載せる (2026-09-11)

**Pattern**: 外部の値と符号が逆に出た食い違いを「Euclidean と Minkowski の規約差」 と書いて閉じる。 起源事例 (2026-09) では、 同じ Wick の符号が 3 か月で 3 回「規約」 として処理された。 ① 教科書に符号が載っている量を自前の計算機構で出して逆符号になり、 設計記録に「規約差、 絶対符号は規約の追跡が要る」 と書いて、 大きさの一致だけを採った。 ② signature の違う二つの独立計算の全体 −1 を、 signature に共通な別の由来の −1 と同定した。 裏付けに使った検査 (特定の成分だけを比べる) は添字の signature を消すが、 作用密度の全体符号 (Wick の −1) は添字に依らないので消さない — 残った −1 は Wick の符号だった。 同定の第一原理導出は「整合が閉じているので実害なし」 として残された。 ③ その −1 が signature の注記なしに原稿の辞書として印字され、 付録の検算と「同符号」 と確認された。 どの記録にも carrier (担当・期日・写像が書かれるまで落ち続ける検査) は無く、 「規約」 の語が open の食い違いを closed に見せた。 ① の時点で写像 (Euclidean の有効作用密度 = −Lorentzian の有効作用密度) を 1 行書いていれば、 ② の数値一致と合わせて正しい辞書がその場で決まっていた。

**Rule**:

1. 符号・規格化の食い違いを規約で説明するなら、 **写像を式で書いて計算で閉じる**: 両側の定義 (e^{iS} か e^{−S} か、 計量の signature、 曲率の符号、 場の規格化、 i の配置、 ε の規約) を並べ、 片側の値を写像で送って他方と一致することを計算で示す。 語 (「規約差」 「convention tracking」 「up to conventions」) だけで閉じない。
2. 写像を計算するまでは **unverified** ([`physics-verification-cycle.md#claim-states`](../../ai-collaboration/conventions/physics-verification-cycle.md#claim-states)) のまま **carrier** に載せる = 担当と期日のある TODO、 decision ledger の未決項目、 または写像が書かれるまで落ち続ける検査。 設計記録の散文に書いた open は carrier ではない。 同じ行に carrier を書く習慣 (例: `carrier: <ledger 項目 / TODO / audit 名>`) にすれば grep で機械検査できる。
3. **Wick 回転は二つの効果を持つ**: (a) 座標・添字の signature (mostly-plus なら座標変換で、 相対係数は不変)、 (b) 作用密度の全体符号 (iS_M = −S_E)。 (a) だけを消す検査 (空間成分に限る比較、 parity-even スカラーの不変性、 δ と η で同じ辞書を使う解き比べ) は (b) を見ない。
4. 「二つの計算が違ったらまず規約差を疑う」 は初手の仮説として正しいが、 仮説は写像の計算で閉じるまで仮説のまま。 数値が「全成分でクリーンに全体 −1」 で合うことは写像の証明ではない (fit であって導出ではない)。
5. <a id="offshell-2pt-literature-comparison"></a>**文献の 2 点関数・自己エネルギーと比べるときは、 場の変数・場の数え方・量の種類・極の単位を揃えてから比べる**: off-shell の 1PI 2 点関数は場の変数で変わる (1 次の書き換えで係数が、 非線形の部分で真空のエネルギーに比例する接触項が変わる)。 揃えるもの = (a) 場の変数 (計量の揺らぎ h = g − η / 密度つきの逆計量 √g g^{μν} / 対称な vierbein) と、 その間の 1 次の写像 (trace の部分と g = η + 2ŝ の 2 を含めて、 文献の定義式から自分で導いて数値で確かめる) (b) 内線の場の数え方 (2 成分と 4 成分の spinor で全体 2 倍) (c) 文献の量が自己エネルギー (伝播関数の補正 D T D の T) か 1PI の Γ⁽²⁾ か (Γ⁽²⁾ = −T) (d) 極の単位 (D = 4 − 2ε と D = 2ω なら 1/ε = 1/(2 − ω)、 D = 4 − ε なら 2 倍違う)。 比べる前に、 文献の式の転記を、 その文献自身が印字した恒等式 (Ward・trace) が次元を一般にして恒等的に成り立つかで確かめる。 比べ方は、 両側を同じ共変な密度 (例: C² の 2 次の部分) に射影して係数を出すと、 構造 (残差) と規格化 (係数) が分かれる。 foil は因子を 1 つずつ外す (写像の 2 を落とす・数え方を変える・form factor を 1 つ変える) (実測: この手順で、 変数と数え方の違う文献の結果と全体符号まで一致した)。 <a id="expand-printed-action"></a>文献が 2 点関数でなく有効作用 (発散の係数の一般式) だけを印字しているときは、 それを背景のまわりで 2 次まで開いて、 自分の図の**和** (接触の図 = かもめの図を含む) と、 一般の運動量で比べる。 2 点を 2 つのカレントの積 (泡の図だけ) と読むと別の量になる。 同じ作用から 1 点と、 別の場との混ざった 2 点も取って恒等式に入れ、 foil は接触の図・1 点・混ざった 2 点を 1 つずつ落として破れるのを見る。 foil は質量や真空のエネルギーが 0 でない点で回す = 0 の点では、 接触の図と 1 点を落としても恒等式が破れず、 foil が何も言わない (実測)。

**Check**: 設計記録・living note・原稿を「規約差 / convention tracking / up to … conventions / absolute sign / at the level of magnitude / not done here」 で grep し、 各 hit に写像の計算か carrier があるかを見る。 機械 = [`check-sign-anchors.py --deferrals`](../../ai-collaboration/scripts/check-sign-anchors.py) (carrier の無い新規 hit を finding にし、 既知の open は baseline に理由つきで載せて毎回表示する)。

## <a id="cross-check-appendix-shape"></a>cross-check 付録の形 — 教科書でなく論文の密度: 目的 → 規約 → 写像 → 入力 → 結果 → 表 → 射程 (2026-09-08)

**Pattern**: 検算の付録を書くと、 「一意な接続と関数があって」 型の前置き、 逐次代入の再掲 (「これを代入すると … で、 これは式 (N) の最初の数項」)、 結果に効かない量の注、 本文中の文献引用、 定義の教科書的説明が積もり、 散文が式の 2 倍になる (著者「死ぬほど冗長」、 645 → 387 語)。

**Shape**: (1) 目的と独立性 1 文 (何を再現するか、 何に依らないか) → (2) 規約 (signature、 符号 anchor) 2 文 → (3) 写像 (pole map) display 1 本 → (4) 入力 (係数の一般式) display 1 本、 短い一般式は inline → (5) sector ごとに「入力 → 係数の値」 display 1 本 → (6) 文献辞書 1 文 (換算定数のみ) → (7) 表 (項 / 係数 / 入力 / 文献) → (8) 「写像を通せば表の係数」 + 射程 1 文。 落とすもの = 逐次代入の再掲 (表が担う)、 本文中の文献引用 (表の列が担う)、 標準恒等式の陽な形 (名前だけ)、 結果に効かない規約 (γ₅ の定義など)。

**Symbol audit (同 pass)**: display に出る記号を列挙し、 各々に定義文があるか確認する。 「Laplace 型」 のような型の名前は定義の代わりにならない (著者「この記号が無定義では」)。 本稿の既存記号と衝突する文献記号は別字にするか肩付きで区別し、 その理由を ledger に残す。

**Display は 1 目的** (2026-09-09 追記): 定義 (記号・ノルム関係) と物理の恒等式を 1 つの display に並べない。 恒等式の display には恒等式と係数の値だけを置き、 定義は外に出す (記号を言葉で決めるなら本文の 1 文に、 定義の式なら恒等式と別の display に = [writing-discipline.md#definition-display](writing-discipline.md#definition-display)) (著者「これは定義がメインで残りは補足なの？」)。射程の but 書き (「matching の代替ではない」 等) が同段落や本文に既出なら付録で繰り返さない。裸の括弧参照「(Sec. X)」 は関係を動詞で言う (as shown in / as described in)。 記法をまたぐ候補列挙と参照先の保持検査には [bare-parenthetical-crossrefs](latex.md#bare-parenthetical-crossrefs) の手順を使う。 定義の display に、 定義した量そのものの符号・範囲を表す短い不等式 (合成例: $A := B^\dagger B \ge 0$) を続けるのは 1 目的に入る。 別の量との関係や係数の値を並べる恒等式は、 今までどおり分ける。

**Floor**: 定義・display・表・射程 1 文が残れば床。 そこから先は「何を読者に検算させないか」 の判断であって、 削減ではない。 家風の機械 backstop = [`scripts/check-display-math-style.py`](../scripts/check-display-math-style.py) (display 内の `\tfrac` と `\qquad` 並列)。

## <a id="composite-quantity-notation-migration"></a>合成量の記法を乗り換えたら前係数を自明極限で検算する — 「和」 系と「平均」 系の差は定数倍で潜る (2026-09-09)

**Pattern**: 2 つの幅・分散・重みから作る合成量には「和」 系と「平均」 系の 2 流儀がある (例: $\bar\sigma := (\sigma+\sigma')/2$ 〔平均〕 vs $\Sigma := \sigma+\sigma'$ 〔和〕、 $\tilde\sigma := [(\sigma^{-1}+\sigma'^{-1})/2]^{-1}$ 〔逆数の平均の逆数〕 vs $\sigma_\ast := (\sigma^{-1}+\sigma'^{-1})^{-1}$ 〔逆数の和の逆数〕)。 **記法を乗り換えるとき、 括弧の形だけ写して定義の差を吸収し忘れる**と、 前係数が定数倍ずれる。 指数部は合っているので読んでも気づかない。 起源事例 (2026-09): 先行の式の比 (平均系の幅どうし) を、 後の式が和系の幅どうしの比として同じ冪で写した。 平均系と和系は分子・分母で 2 倍ずつ違い、 **その 2 倍が同じ向きに効いて括弧の中で 4 倍**が落ちた。 誤りは既に印字された式に在り、 それを引いた式にも伝播していた。

**Check 1 (自明極限の 1 行検算 — これが決定打)**: 前係数は必ず「答えが自明になる配置」 を持つ。 規格化された状態の自己重なり = 1、 等幅、 同一点、 距離ゼロ、 $t=0$、 結合ゼロ。 **その 1 点を代入するだけで真偽が確定する** (起源事例では自己重なり = 1 のはずの配置で、 誤った係数は 1 から明らかに外れた値を返した)。 導出の再演より安く、 結論が二値。 前係数を書いた・写した・変えた **どの turn でも 1 行で回す**。

**Check 2 (正しい形は自然な不等式を満たすことが多い)**: 例: 2 つの幅の重なり係数は、 正しく書くと (幾何平均 / 算術平均) の冪になり、 相加相乗平均から $\le 1$、 等号は等幅のとき。 **合成量の比が既知の不等式・極限に載るか**を見ると、 定数倍のずれは形の不自然さとして表に出る (誤った形は等幅でも 1 にならない)。 載る形が見つかったら、 それを本文の言い方にも使う (「逆数の和系と和系の比」 より「幾何平均と算術平均の比」 の方が主張として明快だった)。

**Check 3 (同一文書内に正しい系統が同居しうる)**: 誤りが引用経由で入った場合、 **自分の文書の別の節には独立導出した正しい形が残っていることがある** (起源事例でも、 旧計算の節が正しい形を持っていた)。 記法の全出現を grep して並べ、 形が割れていないか見る。 「引用元がそう書いている」 は自分の文書内の不整合の言い訳にならない ([#new-symbol-convention-consistency](#new-symbol-convention-consistency) の姉妹)。

**Check 4 (引用の係数は写す前に導出する)**: 先行研究から係数を持ってくるときは、 **自分の規約で 1 回導出してから**写す。 起源事例では独立な 2 経路 (運動量空間と位置空間の積分) が一致し、 引用元との差が確定した。 導出コストは Gauss 積分 1 本で、 published error を継承するコストより遥かに安い。

<a id="relabel-quantity-substitute-definition"></a>**Check 5 (文の呼称だけを変えたときも同じ)**: 式も記号も変えず、 印字した数値が**どの量のもの**かを文で言い換えただけでも、 規格化はずれる。 慣習の前因子 (½ など) を含めて定義した parameter と、 演算子に直接掛かる係数は、 同じ変化に対して定数倍違う値を取る。 量の呼称を変えた turn では、 その数値を定義の式に代入し、 言い換えた後の量の値になっているかを 1 行で確かめる (実測)。 数値照合の script が言い換え前の量で PASS していても、 文の側は照合されていない ([#checker-reads-what-the-text-states](#checker-reads-what-the-text-states))。

**Downstream (誤りが published だったとき)**: 影響を「全体定数か、 力学変数 ($L$, $T$, 運動量移行) に依存するか」 で仕分ける。 全体定数なら物理的結論 (コヒーレンス長・位相・局在・保存則因子) は無傷なので erratum は規格化に限定できる。 ⚠️ ただし **abstract が「全体確率は X で決まる」 型の主張をしていればそこが直撃する**。 誤りの伝播先 (自分の他稿・引用した進行中原稿) を同じ turn で grep し、 carrier (TODO・erratum) に落とすまでを 1 単位にする。

**Downstream 2 (published の符号 1 つ、 縮約の途中で落ちる型)**: 盲検や読者の「符号が逆では」 は、 ① 規約に依らない別経路 (例: スピン和の重みを不変量で書き直す) と直接求積の両方で確かめ、 印字 / 訂正 / 直接の 3 列で数点並べる ② その記号が現れる式を source で全数列挙し、 形が変わる式と値だけ変わる式に分ける ③ erratum に書く式番号は preprint でなく誌面の PDF で照合する (版で番号がずれうる) ④ 訂正版が既知の極限を保つことを 1 行書く。 draft は carrier に紐づく file に置き、 共著者への連絡・投稿・preprint の差し替えを段取りとして列挙する (実測: ①〜④ で 1 session)。

<a id="erratum-vor-reading"></a>**③ の誌面の PDF の読み方**: (a) **誌面の PDF と校正刷りを取り違えない** — 校正刷りは 1 頁目の頭に「ARTICLE IN PRESS」 と雑誌の内部番号があり、 頁数も違う。 file 名や置き場所の名前 (「published」) で決めず、 1 頁目の頭と md5 で区別する (実測: 「published」 と名付けた file が校正刷りだった)。 別の出版社の校正刷りは、 頭に校正の指示の頁が付き、 巻と頁が 0000 のままのことがある (実測)。 正誤表のためでなくても、 「出版版で確認」 と書く前に同じ所を見る。 (b) **番号だけでなく中身も読む** — 誌面の本文は著者の最後の source でなく校正で直した形になっていることがあり、 組版で、 著者のどの版の source にも無い誤植が入ることもある (実測)。 見つけた誤植は、 同じ erratum に入れるかを著者に聞く。 (c) **番号は頁の画像で読む** — 式の右端の番号は PyMuPDF の words に出ないことがあるので、 頁を段ごとに画像にして読む (PyMuPDF の `page.get_pixmap(dpi=170, clip=<段の矩形>)`。 様式用の `scripts/pdf-review-render.py` は数字の形の語を塗るので、 式の画像には使わない)。 text 層に番号が単独の行で入っている PDF なら、 その並びを source の `.aux` と比べるのは安い照合だが、 display の最後の行と同じ行に入った番号を落とす (実測) = 画像を正にする。 (d) **記号の飾りが「落ちている」 と書く前に、 寄って描画を見る** — p̸ のような斜線つきの記号の斜線は、 glyph でなく描画の path として入っていることがある。 その場合 text 層には出ず、 200 dpi 程度の画像では見えないことがある (実測: 誌面で斜線が落ちていると見えたが、 1200 dpi で寄ると在った)。 その記号の矩形に重なる path を PyMuPDF の `page.get_drawings()` で確かめるか、 その記号だけを 1200 dpi で描いてから判断する。 (e) **掲載の後に arXiv の版だけで直した箇所は、 誌面に残っている** — 正誤表の範囲を決める前に、 誌面と最新の arXiv の版を照らし、 arXiv だけの訂正を正誤表の候補に入れる。 検証の台帳を arXiv の版で作ったときは特に要る = 台帳は arXiv の版の印字を成立と判定し、 誌面の古い形を見ていない (実測)。

<a id="erratum-line-vs-print"></a>**1 行の訂正 (A → B) を誌面と照らすとき**: (a) **text 層の記号の化けを戻してから探し・写す** — 出版社の PDF の text 層では、 数式の括弧・等号・加号・角括弧が別の文字で入っていることがある (例: 括弧が ð と Þ、 等号が ¼、 加号が þ = 実測)。 式番号や記号の並びを text 層で探すときは、 写像を戻してから探す。 印字の 1 行が text 層で 2 行以上に割れる (添字・分数の行) ので、 行は y の近い行をまとめて数え、 逐語は頁の画像と 1 行ずつ照らす。 (b) **A は誌面の印字を写す** — 検証の台帳や依頼の一覧が項目を具体の値 (次元を入れた数) や言い換えで書いていても、 誌面が記号の式で印字しているなら A は記号の式にする。 台帳の言い換えを A にすると、 読者はその文字列を誌面で見つけられない (実測)。 (c) **直す値を文字どおり使う別の式を、 同じ段落と節の誌面で読む** — 台帳の「下流で効く式」 の欄は、 その値を使う式の番号から埋めがちで、 同じ段落の次の文がその値を使い直す式 (番号の無い式) を落とす (実測)。 直す値の文字列を誌面の text 層で探し、 前後の文を読む。 (d) **因子のずれの直す側は、 記号の定義の式と、 同じ記号を使う他の式で決める** — 2 つの式が同じ記号で因子だけ食い違うとき、 その記号を定義した式と、 同じ記号を使う式を誌面ですべて引き、 他の式と合わない側を直す。 その記号に定義が無ければ (似た記号だけが定義されている)、 他の式が合う読みを書き、 記号の扱いを著者に返す (実測)。 検算は script にし、 直す前の因子にした foil が落ちることも確かめる。 (e) **論文の中の段落を数で指す参照 (「最後から 2 番目の段落」) は掲載版の段落で数え直す** — 後から段落を足すと、 数で指した参照が別の段落を指す (実測)。 (f) **誌面が 2 つ以上の記号を 1 つの述語でまとめた句の一方だけを直すときは、 A を句の切れ目ごと取る** — 「each of X, Y ∈ G」 の Y だけを直す行を「Y ∈ G → Y ∈ H」 と書くと、 文字列としての A は誌面に在るので照合は通るが、 字どおり当てた文は「each of X, Y ∈ H」 になり、 X まで H に入る読みが出る (実測)。 A を「X, Y ∈ G」 と句ごと取り、 B を「X ∈ G and Y ∈ H」 とする。 照合では A が誌面に在るかに加えて、 A を B に置き換えた文を誌面の句の中で読み、 同じ文の残りの主張 (句の後に続く述語) が置き換えた後も成り立つかを見る。

<a id="erratum-other-dimensions"></a>**一般の次元 d で書かれた式は、 d を変えて検算する**: 式が d を含むなら (Bessel 関数の次数 (d−1)/2、 (2π)^d、 角度の積分、 spinor の次元)、 d = 3 だけの検算では、 d に依る因子の誤りと d = 3 での偶然の一致を区別できない。 d = 1, 2 でも同じ検算を独立に組んで回す。 spinor は d ごとに Clifford 代数の表現を組み、 u = Cv^* の行列 C は γ 行列の積を探して決める (表現と規約で形が変わる = [`dirac-conventions.md#charge-conjugation`](dirac-conventions.md#charge-conjugation))。 d が偶数だと Bessel 関数の次数が半整数になって初等関数で書けるので、 閉形が有理式になり厳密に照合できる。 d = 3 に戻して、 元の検算と数値が全桁で一致することも確かめる (独立に組んだことの確かめ)。

<a id="erratum-full-ledger"></a>**review のたびに別の式で誤植が見つかる論文は、 表示式を全数の台帳にする**: 1 回の通読で直しても、 次の review で別の誤植が見つかる (実測)。 表示式を source から機械で列挙し (align の行ごとの番号、 `\nonumber` の行、 `.aux` の番号と照合)、 脚注の表示式も含めて 1 本ずつ verified / refuted / unverified と根拠 (script か導出) を付ける。 誤植が残りやすいのは、 括弧で並べて書いた別の形 (u の形と v の形・計量の違う付録の写し) と、 途中の行。 前者は等しくなる点 (同じ運動量・同じ点) の検算では見えないので、 一般の点で当てる。

<a id="erratum-downstream-sweep"></a>**Downstream 3 (他人の論文と、 同じ系統の論文)**: 誤りが published なら、 自分の稿の grep (上の Downstream) に加えて 3 つを確かめる。
(i) **引用している論文が誤った式を値として使っていないか** — INSPIRE で訂正する論文ごとに「この論文を引く論文」 を引いて和集合を取り、 訂正する論文どうしの相互引用と、 2 つ以上を引く本の重複を分けて数える (`ai-collaboration/scripts/inspire-bibliography.py citing <arXiv|recid>...`。 INSPIRE が保管する出版社の PDF の URL も出る)。 各本の PDF で引用の番号を全部拾い (範囲 [21–25] を展開、 `ai-collaboration/scripts/pdf-citation-contexts.py`)、 その周りで式を値として使っているかを読む。 INSPIRE に出ない手元の未発表の原稿は、 symlink を辿る grep (`command grep -R`) で引用の key を探す。 結果は「使っている式 / 影響の有無 / 根拠の頁」 の表にし、 読めなかった本は理由つきで未確認と書く (入手の経路 = [`web-tools.md#paper-pdf-routes`](web-tools.md#paper-pdf-routes))。
(ii) **同じ系統の他の論文に同じ形の誤りが独立に入っていないか** — 規格化の検査 (同じ状態の内積 = 1 など) を各論文の規約で当て、 検算の script には印字の形が別の値を出す foil を入れる ([`physics-verification-cycle.md#foil-negative-control`](../../ai-collaboration/conventions/physics-verification-cycle.md#foil-negative-control))。 古い論文の特別な場合 (パラメータが等しい場合など) の式は、 訂正後の式の同じ特別な場合と比べると、 訂正の独立な支えになる (Check 4 の姉妹)。 「その論文も同じ量を持っているはず」 は本文を読むまで仮説 (実測: 検査する量そのものが論文に無かった)。 他人の論文で誤りを見つけたら、 既定で非公開。
(iii) <a id="figure-curve-vs-equation"></a>**図の曲線が caption の言う式で描かれているか** — 式の係数が論文の間で直っても、 図は前の係数のまま描かれていることがある (実測)。 図が PDF の vector path なら目で読まずに数値で照らす: PyMuPDF の `page.get_drawings()` で図の矩形の中の path を取り、 縦横の 0 の線と目盛りの数字の glyph (塗りの path) の位置で軸を較正し、 曲線の Bézier を評価して極値の位置と高さ・零点・端の値を読む。 負の目盛りの数字は負号の glyph の分だけ中心がずれるので、 較正は正の側の目盛りで取る (実測: 両側で取ると縮尺が 1% ずれた)。 候補の模型は 3 つ以上並べる = 印字どおり・ありがちな取り違え (2 倍の係数)・同じ極値の位置を別の parameter で作る模型。 位置だけでは後の 2 つを区別できないので高さと端の値も照らし、 1 つだけが合うときだけ結論にする (合う模型が 0 か 2 以上なら「未判定」)。 path の点ごとに照らすときは、 縦の差でなく曲線からの距離 (pt) で測る = |ΔV|·s_V / √(1 + (V′ s_V / s_C)²) (s = 1 単位あたりの pt、 V′ は模型の傾き)。 縦の差だけだと、 枠の端へ落ちる急な枝で軸の較正の小さなずれが大きな差になり、 合っている模型まで落ちる (実測)。 合わない模型との距離も同じ物差しで出して、 判別できる幅があることを示す (対照)。 arXiv の source に図の PDF があれば、 目盛りの数字は text の語として読める = 負号も同じ語の箱に入るので、 語の箱の中心で較正すれば負の側の目盛りも使える。 raster の図も、 下の (iv) の読み方で数値で照らす。 色が重なる・にじむなどで画素から拾えない所だけ目で読み、 「目で読んだ」 と書く。
(iv) <a id="raster-figure-overlay"></a>**自分の数値解を論文の図と重ねて照らす (raster の図も)** — 頁を 6 倍程度で画像にし、 枠の線 (濃い画素が幅・高さの半分以上続く列と行) と、 枠から内側へ伸びる短い線 (目盛り) の画素の位置を拾って、 目盛りの数字と合わせて軸を較正する。 曲線は色で拾い、 各列で一番上の画素を取ると、 対数の図の |量| の上の包絡線になる (文字のラベルのある列は除く)。 比べる前に 3 つを図から決める: (1) 時間の原点 = 同じ図に描かれた背景の量 (エネルギー密度の曲線など) を重ねて合わせる (2) 初期値 = 曲線の出発点から読む。 本文の初期値の式と、 図を描いた値が違うことがある (実測) (3) 比べる相手 = 本文の丸めた数 (「of order 10^n」) でなく図そのもの (実測: 丸めた数と比べて食い違いと記録した照合が、 図とは合っていた)。 残る差は、 印字された parameter を最後の桁の幅で動かし、 その範囲に入るかで量る (指数的に効く parameter は 1% で 1 桁動くことがある)。 重ねた画像は原典の図を含む = 原典を置かない repo には置かず、 作り直す command と読んだ数値を記録に残す。

<a id="erratum-text"></a>**正誤表の本文の書き方**: 正誤表は短いほどよい。 読者は訂正を当てたいだけなので、 次の形にする (実測: 経緯や確かめた範囲を書いた初稿は、 著者の直しを重ねて下の形に縮んだ)。
- **最初の 1 文で結論への影響を言う** — 「下の訂正は論文の結論を変えない」 を冒頭に置くと、 全部の訂正にかかる。 特定の結果 (ある量が変わらない、 など) を理由に「だから結論は変わらない」 とつなぐと、 その結果だけが論文の結論のように読まれる。 値が変わる訂正があるなら「小さな変更」 のような評価は書かない。
- **訂正は「X should read Y」「should have a minus sign」「should be deleted」 の形だけで書く** — 「〜は誤っている (is in error)」 と宣言してから直し方を書かない。 正しい式と、 直した式から自明に出る帰結を挙げない (挙げていない式は正しいと読まれる。 帰結は読者が既刊から出せる)。 誤りが生じた経緯 (どの縮約で符号が落ちたか) は正誤表に書かず、 共著者への便に書く。
- **訂正の display に残す行は、 1 行ずつ検算と照らす** — 係数だけを直して残りの行を誌面から写すと、 写した行の誤り (同じ display の後の行の別の形) が訂正の中に残る。 独立の検算 (台帳・audit) がどの行を確かめたかと照らし、 確かめていない行は直すか display から外す (実測)。
- **主な誤りとその帰結 → それとは独立の誤り → typo の一覧、 の順** — 主な誤りの帰結 (直した量で成り立つ関係) は同じ段落に 1 文で置く。 独立の誤りは段落を分ければ足り、 「Independently of …」 の前置きは要らない。 帰結と独立の誤りを 1 つの一覧に混ぜると、 どれが主な誤りから来るのか読めない。
- **誤りと typo の線引き** — 結果・値・主張として誤った値が残るなら誤り。 途中の行・添字・二重に書いた因子のように、 結果は他の箇所で正しく書かれているなら typo。 線引きは著者が決める。 一覧の前置きも「直すべき」 の形 (should be corrected) にする (受け身の現在形 are corrected は、 正誤表がもう直したように読める)。 文脈で明らかな添字の取り違えを載せるかも著者に任せる。
- **同じ誤りを直す書き方が 2 通りあれば、 直す箇所が少ない方にする** — 1 か所の直しで済む書き方と、 何か所も並べて直す書き方の両方で書けるなら、 前の方にする (実測)。
- **読者がその場で直せて何も伝えないずれは、 正誤表に並べず新しい版でだけ直す案を出す** — 前後の式から読者がすぐ直せる typo まで並べると、 論文が誤りだらけに読まれ、 結論に効く直しが一覧に埋もれる (実測)。 載せるかは著者が決める (上の「誤りと typo の線引き」)。 載せた項目は [#erratum-self-contained](#erratum-self-contained) のとおり正誤表の中で完結させる。
- **同じ種類の typo は 1 項目にまとめる** — 和と演算子の添字の取り違えを 1 項目、 消す因子・余計な引数を 1 項目 (「… should be deleted; likewise …」)。 項目は「Eqs. (a) and (b), third line:」 のように式番号と行で始め、 2 つの式の行の構成が違うなら「Eq. (a), third and fourth lines, and Eq. (b)」 と書き分ける。 <a id="erratum-printed-lines"></a>**行は掲載版の印字の行で数える** — 雑誌の組版は複数行の式を折り返し直すので、 投稿した source の段 (align の行) と印字の行は合わない (source の 2 段目が印字の 3・4 行目になる)。 行の番号は掲載版の頁の画像で数え、 「括弧の行」 のように中身で一意に指せるなら番号を書かない (実測: source の段で数えた行の指定が、 掲載版では訂正の要らない行を指していた)。
- <a id="erratum-paragraph-refs"></a>**段落・文で範囲を指す訂正は、 掲載版の段落の切れ目と文の並びで確かめる** — 「節の最後の 2 段落の結びの文」「式 (n) とその前後の議論」 のように段落・文で範囲を指すと、 読者は掲載版の段落で数える。 表示式は見た目で段落を切るが、 source で表示式の後に空行が無ければ同じ段落の続きで、 掲載版でもその行は字下げされない。 機械で確かめるなら、 掲載版の各行の先頭の語の x 座標を段の左端と比べ (字下げ = 新しい段落)、 その組版が表示式の後の新しい段落も字下げすることを、 source で表示式・空行・本文の順に並ぶ箇所を掲載版で全部引いて確かめる (実測: 前の照合が「表示式の後の段落」 と書いた所は、 同じ段落の続きだった)。 訂正が議論の範囲を丸ごと外すときは、 掲載版の文を 1 文ずつ並べ、 訂正の語が明らかに届く文 (外す量を名指す・指す文) と、 届くか決まらない文 (範囲の頭の、 外す量を名指さない文) を分ける。 届くか決まらない文が直した式のもとで成り立たないなら、 範囲の書き方を著者に返す (実測)。
- <a id="erratum-factor-scope"></a>**「因子 F を消す」 は、 掲載版で F が何に掛かっているかを見てから書く** — F が括弧の外にあり、 括弧が消したい項のほかの項も含むと、 「X に掛かる F を消す」 は括弧ごと F を消す読みもできる (実測)。 1 通りに読めないなら、 直した display を書くか、 残す項を名指す。
- <a id="erratum-figure-range"></a>**直した値が図の描かれた範囲に入るかを見る** — 極値の位置・深さを直したら、 その図の軸の範囲と比べる (軸の範囲は掲載版の vector path の目盛りと曲線の端から読める = [#figure-curve-vs-equation](#figure-curve-vs-equation) の読み方)。 新しい値が枠の外なら、 「図は量的に変わる」 の 1 句では読者が新しい値を図から読めない (実測)。
- <a id="erratum-with-new-version"></a>**正誤表と一緒に新しい版 (arXiv の差し替え) の案を作る** — 公開版の source の写しに正誤表の項目を当てる**編集の一覧**を正本にする (編集ごとに、 当てる範囲と、 その範囲に古い文が何回あるかを書き、 回数が合わなければ止まる script)。 生成した `.tex` は commit しない (abstract を持つ `.tex` は原稿の guard が原稿として読む。 著者の原稿でなく案なので、 一覧と生成の手順だけを commit する = [`manuscript-claim-ownership.md`](manuscript-claim-ownership.md))。 案の照合は別の script で 2 つ: 正誤表の項目ごとに、 公開版に古い形があり案に無く新しい形があること / 公開版と案の差がすべて項目の範囲に入っていること。 その照合が、 わざと壊した案 (項目の外の 1 語・1 項目を戻す) で落ちることも確かめる。 差分 PDF の作り方 = [`latex.md#latexdiff-eqtree`](latex.md#latexdiff-eqtree)。 編集の一覧の書き方 = 組ごとに、 今の文 (公開版の source から機械で切り出した字どおりの範囲 = tab・空白も。 手で写すと空白で外れる) と案を、 note の `now ID` / `new ID` の印 (印の書き方 = [`../scripts/apply-text-pairs.py`](../scripts/apply-text-pairs.py) の冒頭の `--note`) の直後の fenced block に置く = 同じ道具の `<写し> --note <note>` が、 組ごとに今の文がちょうど 1 回あることを確かめてから当てる (1 回の `--note` は 1 file にしか当たらない = 2 つ目の file の組は別の note にするか `--ids` で選ぶ)。 上の照合の 2 つ目 (差が項目の範囲の中) は、 範囲の終わりの直後に行を足す組 (表示式の閉じ括弧の後に文を置く組) で、 diff が挿入を範囲の 1 行外に並べる = 元の行を持たない挿入は、 範囲の終わりの直後までを範囲と数える (実測)。 公開版の source が `.bbl` だけを持ち `.bib` が無いとき、 引用を 1 つ足すなら `\bibitem` を `.bbl` に手で入れる: 番号が初出の順の style なら、 tex の `\cite` の初出の順と `.bbl` の `\bibitem` の順が一致するのを先に確かめ、 足す引用より前に初出の最後の項目の後ろに置く (後ろの項目の番号がずれる数も案の記録に書く)。 当てた写しは別の dir で組み、 頁数・未定義の参照・error を案の記録に書く (足した文で頁が増えることがある)。 正誤表に入れない地の文の訂正を案にだけ当てるかは、 著者が項目ごとに決める (案は正誤表の項目だけから始める)。
- **新しい記号を持ち込まない** — 正しい右辺を書くのに論文に無い略記を作らず、 式を直接書く。 論文が一般の関数に同じ括弧の記法を使っているなら、 定義の文も要らない。
- <a id="erratum-self-contained"></a>**正誤表は正誤表の中で完結させる** — 短くするために、 typo を式番号だけ並べて「新しい版 (arXiv の差し替え) で直した」 と送る形にしない。 正誤表の読者は差し替えた版を開かない = どの式をどう直すかが正誤表に無ければ訂正にならない。 短くするのは書き方の側でする: 結論に関わる誤りだけを文で書き、 typo は 1 項目 1 行の「Eq. (n): A → B」「insert …」「delete …」 の形にする (実測: 番号だけの形は著者に戻され、 1 行ずつの形で全項目を載せて 1 頁に収まった)。 見出しの語は普通の typos にする。 組版は 1 段組にする (2 段組の reprint は長い式が段幅で折れて読みにくい)。
- <a id="erratum-affiliation"></a>**著者欄の所属は元の論文のとおりにし、 今の所属は脚注に** — APS の編集方針は「研究をした所の所属を書き、 そこで研究していない今の所属は著者欄の脚注に入れる」 形 (journals.aps.org/authors/editorial-policies の Author Affiliations)。 正誤表もこの規則に従う = 共著者にどちらにするかを聞く問いにしない。 今の所属を脚注に入れるなら revtex の `\altaffiliation[Present address: ]{…}`、 連絡先の email は届く今のものにする。 他の出版社は自社の方針を確かめる。
- **組版と渡し方** — revtex で 1 頁の正誤表を組むときの崩れ = [`latex.md#revtex-short-document`](latex.md#revtex-short-document)。 共著者にソースを渡すときは、 作業メモのコメント (著者の指示の引用・検算の記録) を外した写しにする = [`paper-submission.md#arxiv-package-tool`](paper-submission.md#arxiv-package-tool) の `arxiv-package.py build` がコメント除去と元の PDF との文字の一致の確かめを 1 回で行う (1 頁の正誤表でも通る、 実測)。

## <a id="figure-input-is-a-claim"></a>図に入れる量は本文が導いた量 — 「置き換えられるはず」 の外部値は新しい主張 (2026-09)

**Pattern**: 本文が模型 (特定の交換粒子・特定の結合) で導いた式を数値にする段で、 agent が「この block は一般の振幅に等しいから、 実測値 (現象論の parametrization) を入れた方が物理的」 と判断し、 図の入力だけを本文に無い量に差し替える。 図と caption はその外部値の語彙で書かれ、 本文のどの式もそれを導いていない。 著者から見れば「勝手に変えた量で、 今の計算に関係が無い」 = 図が論文を説明しなくなる。

**規則**:
1. 図・表の入力は、 本文の式に**その値を代入した**ものだけ。 本文が導いていない同定 (「この block は一般の振幅」) に基づく差し替えは、 式を 1 本足すのと同じ**新しい主張**で、 著者の項目ごとの裁定を経る (裁定は台帳に verbatim、 [manuscript-claim-ownership.md](manuscript-claim-ownership.md))。
2. 差し替えを提案するときは、 図を差し替える前に「本文の何行目がこの同定を導くか」 を示す。 導いていなければ図は本文の量で描き、 提案は別 note に置く。
3. caption は本文が計算した模型を名指す (交換粒子の質量・幅・結合)。 外部値の語彙で本文に無い物理を語らない。
4. 結合や parameter の**値**も同じ線: 本文が値を決めていないなら、 図に使った値は「仮置き」 か「著者が採った標準値 (出典つき)」 のどちらかを caption に明記し、 台帳にその裁定を残す。

**なぜ滑るか**: agent は「より正しい物理」 に寄せることを改善と感じるが、 論文の図の仕事は**論文が導いたことを見せる**ことで、 世界の真の値を見せることではない。 実測: 図の入力を外部値に替えた版は、 交点の位置も干渉の符号も本文の模型と違い、 著者の一言で全部差し戻しになった (差し戻しは台帳に 1 entry、 図・caption・検証 script を本文の量に戻す)。

関連: [#figures-bound-to-a-convention](#figures-bound-to-a-convention) (図は本文の source で描く)、 [#figure-irreproducible-taxonomy](#figure-irreproducible-taxonomy)。

## <a id="figures-bound-to-a-convention"></a>本文の規約に縛られる図は本文の source で描く — 外部画像は drift して誰も気づかない (2026-09)

**Pattern**: Feynman 図・運動量の流れ・添字の付き方・符号の向きは、本文のどこかの式が定義している。その図を外部 tool で作った画像 (PNG / PDF) として `\includegraphics` すると、**定義を直しても画像は直らない**。しかも caption は本文に合わせて更新されるので、**caption と画像が食い違ったまま何 pass も生き延びる**。機械 gate は掛からない (組版は通る、参照も解決する)。実際、盲検査読で初めて「図は運動量がある脚から入るが、 caption は別の脚」 が出た。

**Check**: 図が本文の規約に縛られているなら (= 図の中の記号・矢印が式の定義から決まるなら)、**その図は原稿の source で描く** (TikZ など)。同じ preamble の style を使えば、vertex rule の図と loop 図の線種・矢印が自動で揃う。画像のままにするのは、規約に縛られない図 (写真・数値プロット・外部から借りた図) だけ。

**食い違いを見つけたときに直すのは図であって caption ではない**: caption は本文の定義に縛られている側で、画像はその像。どちらが正かは「定義の式」 が決める。定義そのものが曖昧なら、そこを先に決める。

**対称性で答えが変わらない場合も直す**: 上の例では振幅が運動量の偶関数で、向きを逆に定義しても印字式は 1 文字も変わらなかった。それでも直すのは、**読者が図から規約を読み取るから**。「式が変わらない」 は「直さなくてよい」 ではない。

origin: 2026-09-12、長く改稿を重ねた原稿で、共著者が外部 tool で作った図 (PNG) の運動量の向きが付録の定義と逆だった。TikZ で描き直して解消。ついでに定義の等号 (振幅 = …) を図の中に置けるようになった (数式 display にはしない = 図は figure 環境 + caption のまま、という著者判断)。

## <a id="gate-spec-anchor-list"></a>投稿前 gate の spec に並べる anchor の最小 list (2026-09-11)

投稿前の readiness gate (別 session・別 vendor に渡す機械 gate + claim sweep) の spec は、 claim sweep の対象として少なくとも次の anchor を名指す (anchor 名は安定 — spec からそのまま引く):

- 主張の収支と強さ: [`headline-claim-budget-check`](#headline-claim-budget-check) (**係数の符号を含む**) / [`claim-strength-three-tests`](#claim-strength-three-tests) / [`uniqueness-claim-exhaustion`](#uniqueness-claim-exhaustion) / [`title-claim-check`](#title-claim-check)
- <a id="novelty-table-before-submission"></a>新規性: 主結果 1 つにつき 1 行以上の新規性の表 ([`novelty-comparison.md#table-template`](novelty-comparison.md#table-template)) が在り、 要旨・序論・結論が新しいと言う範囲が、 表の「我々の入力を足せば出る」 の足すものと「新しい考えが要る」 の行に収まっているか。 「未判定」 の行は、 済んでいないものを添えて著者に出す。 主結果ごとに、 「先行研究だけから出る」 を立証する側と「出ない」 を立証する側を別の AI に書かせて突き合わせる ([`novelty-comparison.md#adversarial-pair-before-submission`](novelty-comparison.md#adversarial-pair-before-submission))
- 符号と規約: [`absolute-sign-external-anchor`](#absolute-sign-external-anchor) / [`convention-difference-closure`](#convention-difference-closure) / [`euclidean-check-in-lorentzian-paper`](#euclidean-check-in-lorentzian-paper)
- 配置と語彙: [`statement-placement-check`](#statement-placement-check) / [`stale-framing-sweep`](#stale-framing-sweep) / [`abstract-geroch-compression`](#abstract-geroch-compression) / [`sentence-length-audit`](#sentence-length-audit) (機械 = [`check-paper-prose.py`](../scripts/check-paper-prose.py) の L・位置語 P・強い語 W) / 節の頭のイタリックの文 = [`writing-discipline.md#no-italic-section-lead`](writing-discipline.md#no-italic-section-lead) (機械 = 同 script の I1) / 略語の 2 条件 = [`latex.md#abbreviation-first-occurrence`](latex.md#abbreviation-first-occurrence) (機械 = `check-abbreviations.py`)
- 記号と付録: [`new-symbol-convention-consistency`](#new-symbol-convention-consistency) / [`notation-continuity-across-sections`](#notation-continuity-across-sections) / [`cross-check-appendix-shape`](#cross-check-appendix-shape) / [`appendix-order-by-first-reference`](#appendix-order-by-first-reference) (機械 = `check-paper-prose.py` の A1–A3) / [`flagged-formula-consumption`](#flagged-formula-consumption) (付録に誤りの注記が残る原稿)
- 文献同定: HEP 系の `refs.bib` は [`inspire-bib-audit.py`](../scripts/inspire-bib-audit.py) で title・著者・journal・volume・初頁・DOI・eprint を照合する。ローカルの説明的 texkey が INSPIRE の canonical texkey でなくても、arXiv ID、次に DOI へ fallback して SKIP と誤認しない。引用が本文の主張を実際に支えるかは別の原文確認であり、metadata PASS で代替しない。 bib でない業績リスト (応募書類・CV の論文欄、 docx や text) は [`check-doi-list.py`](../scripts/check-doi-list.py) で DOI ごとに Crossref の書誌を出し、 記載の行と DOI ごとに並べて読む (著者名の綴り・年・巻の違いを拾う。 突き合わせは人)。

符号を持つ印字量の登録簿がある repo では、 gate record に `check-sign-anchors.py --run --deferrals` の結果 (fleet を変えた後なら `--fleet-scan` の表も) を載せる。 gate の worker には「規約文書は検算対象」 ([#absolute-sign-external-anchor](#absolute-sign-external-anchor) の Rule 4) を spec で明示する。 起源 = 2026-09 の gate spec が `headline-claim-budget-check` を含み、 中心主張の検算を worker 自身にさせたことで全体符号の誤りが出た (= 偶然だった手順を標準にする)。

## <a id="final-pass-open-items"></a>最終 pass の未手当は 1 表に畳み、 著者が 1 件ずつ決める (2026-09-11)

投稿前の最終 pass では、 機械 gate の残り (readiness record の open items) と盲検 referee の findings (ledger の refuted / unverified を含む) を **1 つの表**に畳む。

- 列は 出典 / 場所 / 内容 / 見立て / 決定。 **AI の見立てと著者の決定を別の列に**置き、 見立てで決定を埋めない。
- 同じ問題を gate と referee が別の言葉で指摘していたら 1 行に畳み、 出典に両方を書く。 閉じたものは「済み」 節へ移し、 どの commit / 決定で閉じたかを書く。
- 著者は 1 件ずつ決める。 AI は表を出したら、 上から順に 1 件ずつ選択肢と見立てを示して聞く (勝手に決めない)。
- 途中で届いた別 worker の結果 (再発防止の実装・hoist など) も、 同じ表の行として足す。 受領側の汚染 grep の結果は「済み」 節に 1 行で残す。

## <a id="distribution-shape-claim"></a>分布形の主張 (べき乗則 / 折れ点 / カットオフ) は 3 点セットで支える (2026-09-12)

「この量はべき乗則に従う」「分布に折れ点がある」 型の主張は、 経験分布を 1 つのモデルで説明できたことでは支えられない。 **同じ枠組みで比べた対立モデル・偽陽性率の較正・適合度**の 3 点が揃って初めて査読で残る。

1. **対立モデルとの尤度比較** — 単一べき / 折れべき / べき × 指数カットオフ を最低限、 加えて**べきでない分布** (対数正規・Weibull・混合指数) を同じ標本・同じ台で最尤推定し、 情報量規準で比べる。 入れ子でない比較は Vuong 検定を併記する。 「べきの枠内での勝者」 だけを示すと、 分布形の主張ではなく model family の内部順位の主張になる
2. **偽陽性率と検出力の較正** — 対立モデル (= 折れの無い真値) から同じ n の標本を生成し、 「折れあり」 が選ばれる割合を数える。 論文で使う判定閾値は**この表から決める** (慣用の ΔBIC ≥ 6 / 10 を借りてこない)。 併せて真値ありの検出力も出す。 これが無いと「n が足りなくて決着しない」 と「構造が無い」 を区別できない
3. **適合度** — 勝者モデルの KS 距離をパラメトリック・ブートストラップの p 値で評価する。 全モデルが棄却される cell は「勝者」 を報告しない

⚠️ **CCDF (累積分布) を log-log 平面で最小二乗して情報量規準を回すのは、 証拠を 1〜2 桁過大に評価する** — CCDF の点は同じ標本を共有していて残差が独立でないため。 実測 1 例: 同じデータで RSS ベースでは「極めて有意」 だった ΔBIC が、 離散標本の直接尤度では決着しない大きさになった。 探索・可視化には CCDF 回帰でよいが、 **主張の根拠は生標本の尤度**に置き換える。

- 折れ点の探索は縮退に注意する。 候補点の左右それぞれに **標本数と「異なる値の数」 の両方**の下限を課さないと、 同値が縦積みになった端点で見かけの完全一致が起き、 病的な最良適合が出る (勾配が負になる等、 分布として不正な解が「勝つ」)
- <a id="fitted-breakpoint-location"></a>**当てはめで出た折れ点・切り替わりの位置を、 現象の持つ長さ・時刻と読む前に、 折れ点の無い分布の合成データに同じ式を当てる** — 折れの無い真値でも、 折れべきの当てはめは必ずどこかに折れ点を返す (実測)。 合成データでも実データと同じあたりに出るなら、 その位置は当てはめだけで作れる = 現象の長さとは書かない。 標本の大きさも何通りか変える: 小さい標本では位置が動き、 大きい標本では、 折れが無くても一定の所に落ち着く = 「標本を増やしても動かない」 は、 折れ点が在る証拠にならない (実測)。 上の 2 の較正は「折れが選ばれる割合」 を見るもので、 位置は見ていない。
- 有限窓 (月・年で切る) は長い側を系統的に落とす。 打ち切り尤度で扱うか、 窓をまたぐ全長で数えるかを決め、 他方を感度解析に回す
- <a id="truth-outside-candidate-set"></a>**較正の真値に、 並べた候補のどれでもない形も入れる** — 真値を候補の中だけから選んだ較正は、 候補どうしの取り違えしか数えない。 本当の形が候補に無いと、 いちばん近い候補が選ばれ、 標本を増やすほど大差で選ばれる = 判定の閾値を上げても防げない (閾値の問題でなく、 並べる式の問題)。 この真値は閾値の導出に入れず、 選ばれた割合を隣に並べて書く。 その形を候補に足したとき、 それが選ばれるかも同じ標本で見る (実測)。
- <a id="second-power-vs-exponential-tail"></a>**情報量規準で折れべきが選ばれても、 2 本目の区間がべきだと書く前に、 裾だけを一定の率 (指数) とべきで比べる** — 指数で落ちる裾は、 急な 2 本目のべきで真似られる (実測: 指数の裾を真にした合成データで、 折れべきが大差で選ばれた)。 2 本目の指数が大きいときと、 折れ点が標本の端に近いときは、 裾の下限を何通りか動かして 2 つの式を比べ、 終わる率 (そこまで続いたもののうち、 次の区間で終わる割合) を経過時間の区間ごとに数えた表を並べてから、 2 本目の形を書く。 逆向きも同じ = 裾の比べで一定の率が選ばれても、 「率は一定」 と書く前に、 区間ごとの率の比とその誤差を見る。
- <a id="fit-passes-after-dropping-data"></a>**データの一部 (短い側・長い側) を外したら適合度の検定が通ったとき、 通った理由を 3 つに分ける** — (1) 外す境目を何通りか動かす: どこで切っても通るなら、 外れは端の狭い所に集まっていて、 境目の値そのものに意味は無い。 (2) 全部の範囲のデータを、 外した後と同じ本数に間引いて当てる: それでも退けられるなら形が合うようになった、 退けられなくなるなら本数が減っただけで通りうる。 (3) 形を決めない曲線 (節をつないだもの) を真にした標本を、 その本数で作って当て、 式を退けられる割合 (検定の力) を測る: 弱ければ、 書けるのは「外れが見えない」 まで。 境目を結果を見た後に選んだなら、 そう書く (実測: 3 つを回すと、 組ごとに理由が違った)。
- <a id="flat-rising-statement"></a>**「平ら」「底がある」「上がる」「まっすぐな区間は無い」 は、 式を仮定しない傾き 1 つと、 標本のまとまり (年・回・人) を単位に引き直した幅で言う** — 見始める所を何通りか動かし、 窓の幅も動かす。 見始める所で判定が変わる主張は、 見始める所を文に入れる。 狭い窓では「無い」 と言えないことが多い。 図の印象から書いた文は、 組の一部でだけ成り立つことが多い (実測)。 「どの組でも」 と書く前に、 組ごとに幅を付け、 向きがそろう組の数と、 幅が「差なし」 を含まない組の数を分けて書く。 <a id="component-slope-is-not-total"></a>当てはめた式の母数 1 つの符号を、 量そのものの増減と読まない = 足し算の式の片方の項の傾きは、 全体の傾きではない。 同じ当てはめで全体の値を 2 点で出して比べる (実測)。
- <a id="bin-representative-point"></a>**区間ごとの率から両対数の局所の傾きを出すときは、 区間の両端を結んだ傾き ln(S(a)/S(b)) ÷ ln(b/a) で書く** (S(a) = 長さが a 以上の割合) — 率に掛ける「代表の長さ」 の選び方 (端・幾何平均・区間の最後の整数) で、 端の比が大きい短い側の値だけが大きく動き、 短い側が平らか下がるかの読みまで変わる。 2 つの図や記録を並べるなら、 同じ取り方か確かめる (実測)。 区間でまとめた点に式の線を重ねるときは、 線も同じ区間・同じ計算でまとめた値で描く = 1 刻みごとの値の線を重ねると、 値が速く変わる所に、 当てはまりと関係のないずれが見える。
- <a id="clock-binned-durations"></a>**一定の刻みの記録から数えた継続時間は、 いちばん短い刻みの本数が、 区切りだけで少なく出る** — 刻み 1 つと数えられるには、 刻みを丸ごと 1 つ含まなければならない。 確かめ方 = 細かい表だけから、 区切りの位置を一様に動かして粗い刻みの表を計算し、 粗い刻みで実際に数え直した表と比べる (合えば、 粗くした所の少なさは区切りだけで出る)。 元の刻みの所の外れは、 それより細かい記録が無い限り「区切りで説明できる大きさ」 まで言う。 「現象の性質ではない」 と書かない (実測)。

## <a id="derived-claim-vs-source-caveats"></a>自著から派生した文書 (申請書・講演・press) は、原論文の仮定節・脚注・future work を越えて強めない (2026-09-12)

論文が出た後、その結果は申請書・講演・解説・press release へ**言い換えられて**流れる。言い換えの過程で
主張は必ず強くなる (紙幅が減り、断定の方が読みやすいため)。ところが**原論文は公開されていて、読み手は
それを開ける** — つまり派生文書の過剰主張に対する**最強の反証者は自分の論文**になる。

**検査 (派生文書を書き終えた時点で 1 回)**: 派生文書が自著 [X] を根拠に主張している文を列挙し、[X] の
本文で対応箇所を開いて 3 つ照合する。

1. **仮定節** — [X] がその結果を出すために置いた仮定は、派生文書が語っている系で成り立つか。
   典型的な破れ方は「[X] は A ≃ B の領域で導いた式を、A ≪ B の系に適用して結論を書く」。
2. **脚注・注記** — [X] が「ただしこの場合は結論が変わりうる」と書いていないか。**脚注は査読で最も
   よく効いた留保が沈む場所**なので、本文の grep では出てこない。
3. **future work / 結語** — [X] が「今後の課題」としたものを、派生文書が「本研究で決着する」と書いて
   いないか。逆に [X] が「〜の妥当性を確立した」と結論したものを、派生文書が「〜の限界を確定する」と
   向きを裏返していないか (= 同じ結果の positive/negative の言い換えは、読み比べると温度差として出る)。

**実例の形 (2026-09、盲検模擬審査で観測)**: 派生文書が「自著 [X] の結果と先行研究の予言の食い違いを
決着させる」を中心に据えたが、[X] の**脚注**は、その結果が仮定 P の下のものであり、当の系では P が破れる
ので結論は必ずしも従わない、と留保し、結語も同じ系を「今後の課題」に送っていた。= **派生文書が主張した
「矛盾」は原論文の適用範囲外への外挿**で、専門が近い読み手が [X] を開けば 1 分で崩れる。**留保は脚注と
結語にあり、本文の grep では出てこない**のがこの型の要点。

**書き直しの型**: 「[X] は仮定 P の下で結果 R を得た。本研究が扱う系では P が破れる。P を外した解析を
行い、R がどう変わるかを決める」= **仮定を明示して差分を主張する形**にすると、原論文と整合したまま挑戦性
が立つ (しかも「自分の結果の適用限界を自分で把握している」という信号になる)。

- 隣接: [#scope-vs-epistemic-state](#scope-vs-epistemic-state) (論文の計算 vs 著者の認識状態) /
  [#assumption-dependent-claim-framing](#assumption-dependent-claim-framing) (未証明の仮定に依存する主張の
  3 層勾配) / [#claim-strength-three-tests](#claim-strength-three-tests)。
- 科研費調書での現れ方と、分野の「欠落」主張の姉妹規律 =
  [kakenhi-proposal.md#mock-review-and-claims](kakenhi-proposal.md#mock-review-and-claims) /
  [kakenhi-proposal.md#absence-claim-adjacent-field](kakenhi-proposal.md#absence-claim-adjacent-field)。

## <a id="newly-binding-limit-after-assumption-change"></a>前提を広げて「この数は変わらない」 と書く前に、 前の前提で効かなかった上限を数え直す

**Pattern**: 見積もりを別の前提に広げるとき (止まっていた量が動く・新しい項が入る・別の時期まで延ばす)、 「この最大値は変わらない、 上限 L と因子 F だけで決まるから」 と書きがち。 ところが前の前提で効かなかった上限は、 効かなかった理由が前の前提そのものにあることが多い。 量の時間変化や速度に比例する上限は、 量が止まっている前提では 0 で効かないが、 量が動く前提では最も強い上限になりうる。 「変わらない」 の理由に挙げた上限 L は前と同じでも、 結論は変わる。

**Check (「変わらない」「同じ」 と書く前に 1 回)**:
1. 前の前提で「効かない」 として落とした上限を列挙する。 特に、 前の前提で 0 か小さかった量 (時間変化・速度・勾配・新しい項の大きさ) に比例するもの。
2. 新しい前提で、 それぞれの大きさを 1 回計算し、 理由に挙げた上限と比べる (数値の code を残す)。
3. 「変わらない」 は、 理由に挙げた上限が新しい前提でも最も強いと確かめてから書く。 確かめていなければ「この上限だけでは変わらない」 と範囲を書くか、 数を出さない。
4. その段落を報告・検討の記録から起こしたなら、 段落の文ごとに、 元の記録の留保 (「別の上限が効く」「確かめていない」) と照らす ([#derived-claim-vs-source-caveats](#derived-claim-vs-source-caveats) と同じ形の、 自分の記録版)。

<a id="absence-argument-after-new-terms"></a>**「出ない」「起きない」 の理由も同じ** — 正値性・単調性・符号で「X は出ない」 と示した後に項を足したら、 足した項がその性質を持つかを、 結論を引く前に確かめる。 数値で X が出なかったことは、 理由が残っている証拠にならない。 確かめ方 = 理由が使う行列や関数を、 足した項だけで作り、 固有値や符号を見る。 性質が破れていたら、 「調べた範囲では出なかった」 と「理由が使えなくなった」 を分けて書き、 狭い範囲の外 (前は見る必要の無かった所) も数える (実測: 主に見ていた範囲には出なかったので「どの場合にも出ない」 と書き、 範囲の外を数えると、 前の理由が禁じていた形のすぐ近くの物が出た)。

実測: 見積もりの範囲を断る段落の案が「今の最大は変わらない」 と書き、 その案を起こした当の記録が、 同じ前提で時間変化の上限が効き最大が下がると書いていた。 独立の検算で、 その上限が結論を変えることを確かめた。

## <a id="bound-on-change-between-epochs"></a>2 つの時期の間の変化への上限を、 早い時期の値への上限に書き換えるとき — 落とした今の値と、 同じ模型のほかの上限を一緒に課す

**Pattern**: 文献の上限がある量の 2 つの時期の間の変化 (比・差) に掛かっているのに、 原稿がそれを早い時期の値だけへの上限に書き換える (今の値を 0 と置く)。 書き換えた式は、 今の値が早い時期の値より十分小さいときだけ成り立つ。 落とした項を残して計算し直すと、 範囲の端で上限の値が大きく動いて見えることがある。 ところがその計算は、 同じ模型の今の時期への別の上限 (局所の試験など) を課していないことが多く、 端で動いた値は今の上限で既に除かれている。 両方を一緒に課すと、 補正は小さい側に閉じる。 逆向きに、 原稿の式は今の値が動かない極限 (早い時期と今が同じ値) でも有限の上限を出し、 そこでは強すぎる側に外れる。

**Check (書き換えた上限を本文に使う前、 または書き換えへの指摘を受けたとき)**:
1. 上限の原典で、 何への上限か (比そのもの・差・早い時期の値) を式の定義で確かめる。 比への上限なら、 書き換えた式が落とした項を書き出す。
2. 落とした項を残した形で、 同じ模型のほかの上限 (特に今の時期の上限) を同時に課し、 補正の大きさを出す (数値の code を残す)。 2 つの上限が同じ量 (場の 2 乗など) に足し算で入るなら、 補正の上界は [1 + (今の上限 / 早い時期の上限)²]^{1/2} − 1 の形で閉じる (この形になるかは模型ごとに導く)。
3. 端で補正が大きく出たら、 その端が別の上限で除かれていないかを確かめてから、 本文の数を直すか決める。 直さないなら、 落とした項とその大きさを 1 文で書く。 端の数だけを補正後の値に書き換えると、 別の上限に反する値を印字する。
4. 原典が事前分布の取り方で 2 つの値を出しているとき (対数に平ら・線形に平ら) は、 本文の文が依る数の関数形 (平方根・対数) を見て、 他方の値でも文が成り立つかを 1 回確かめる。 「上限を替えても結果は N% しか変わらない」 型の文は、 定数と別の変数を同時に替える読み方で外れることがある = 文がどの数を名指しているかを確かめ、 名指しが曖昧なら名指す。
5. 原典の解析の範囲 (結合の事前分布の範囲など) の外で値を並べるなら、 外挿であることを書く。 原典が範囲の理由を書いていなくても同じ。

実測。 一般の型 = 上の [#newly-binding-limit-after-assumption-change](#newly-binding-limit-after-assumption-change) (前の前提で効かなかった上限が、 新しい前提で効く)。 こちらはその逆向きの形 (片方の上限だけで計算し直すと、 効いている別の上限を落とす)。

## <a id="largest-allowed-value"></a>「許される最大値」 の主張を確かめる 5 点

1. 表の点から取った最大は最大の下界。 上限が逆の向きに動く 2 つの上限の小さい方なら、 最大は交点にある = 表を埋めたのと同じ数値解で交点を解いてから「最大で」 と書く。
2. 上の包絡は、 並べた上限の一覧の完全さで決まる。 「許される最大」 と書く前に、 同じ時期の同じ量を縛る測定の種類を全部並べる (その量と天体ごとの因子の積を縛るものは、 主張が既に使っている同じ因子で入れる)。 [#newly-binding-limit-after-assumption-change](#newly-binding-limit-after-assumption-change) の一般形。
3. fit から取った上限は、 その fit の事前分布と信頼度を運ぶ。 原典に事前分布への依り方の節があり、 別の事前分布で違う数が出るなら、 その幅を主張の不確かさに入れる ([#quoted-bound-definition](#quoted-bound-definition) の統計の水準)。
4. 1 つの模型で出した上限を広い模型に当てるなら、 そう書く。 「強めるだけ」 はそれ自体に議論が要る主張。
5. 最大化の範囲 (各 parameter の符号と範囲、 対象の固定した性質) を 1 か所で書き、 表・caption・文のどこでも同じにする。

## <a id="novelty-calibrated-to-venue"></a>新規性は venue の型で測る — AI の評価は安全側に倒れる (2026-09-12)

読み手側から「何が新しくて、 面白くて、 重要なのか」 を量る 3 問 (正しさの検査の後、 低/中/高 → 媒体の重さ) = [manuscript-value-triage.md](manuscript-value-triage.md)。 この節の物差しは「この投稿先の型に対して足りるか」 を量る。 主張が先行研究に印刷されているか・先行研究から導けるかの判定は別の物差しで、 [novelty-comparison.md](novelty-comparison.md) (比べる文の固定・5 つの判定の語・反例探し・表) が持つ。

「新規性が足りるか」 の答えは投稿先の型 (原著論文 / 短報 / 資料・調査ノート / レター) で変わる。 **測る物差しを先に固定しないと、 評価は必ず辛い方に倒れる**。

- AI に新規性を評価させると、 明示しない限り**原著論文の物差し**を当てる傾向がある。 短報や資料区分に出す原稿がそれで「弱い」 と判定されても、 判定が変わったのは物差しであって原稿ではない
- 辛め評価は否定材料でなく**次段 (フルペーパー化) の課題リスト**として回収する。 同じ指摘が「今の投稿では範囲限定で守れる / 次の版では実装が要る」 の 2 つに仕分けられる
- 逆向きも同じくらい危ない。 短報で通った枠組みをそのまま国際誌に出すと、 **その分野の合格ラインの型** (統計手続きの正しさ / データの新規性 / 解釈の妥当性 / 先行研究への正対) で落ちる。 型は分野ごとに違うので、 対象誌の最近号を数本読んで言語化してから判断する
- **先行研究の網羅は物差しと一緒に変わる**。 国内誌の短報では触れなくてよかった系統 (同じ量を別手法で扱う海外の学派) が、 国際誌では最初の査読で聞かれる。 venue を上げる決定をした turn で、 文献調査をやり直す WP を立てる

## <a id="invariant-structure-before-asymmetry-claim"></a>「X だけが運動項を持つ / X は補助場」 と言う前に、 実際の背景まわりの 2 次形式を書く — 微分の所在は部分積分で動き、 閉じた形の特異点は展開の特異点ではない (2026-09-14)

第一次形式 (p q̇ − H 型: 1 階の混合項 + 代数項) では、 混合項の微分はどちらの場にも置ける。 「e には微分が無い」「ω が微分を持つ」 は
書き方であって主張ではない。 **不変なのは 2 次形式 (Hessian) の微分次数構造** — 対角に (∂X)² があるか、 非対角が 1 階の混合か、 代数項か。

- **どの場を先に消しても解集合と経路積分は同じ** (差は超局所な Jacobian、 dim reg では消える)。 違うのは中間の有効作用の**局所形**。
  対角ブロックが 0 の場は Lagrange 乗数で、 消すと δ 汎関数 (= 拘束) が出る。 これは特異ではない — 「無限に硬い運動項」 と同じもの。
- **閉じた形の消去が背景で発散しても、 同じ点のまわりの摂動展開は正則でありうる** (例: 1/Λ を含む純接続形式の作用は Λ → 0 で発散するが、
  平坦背景の 2 次形式は δ 汎関数として正則)。 「特異」 と言う前に、 その背景で 2 次形式を書いて確かめる。
- **手順 (主張を書く前に 1 回)**: ① 背景を固定 ② 2 次形式のブロックを微分次数つきで表にする ③ 部分積分で消える主張を落とす
  ④ 消去の順序を入れ替えて同じ自由度が出ることを 1 行で確認 ⑤ その上で「固有の運動項」「補助場」 の文を書く。
- **実例の型 (2026-09、 講演準備の問答)**: 4 往復かかった。 ①「e の微分が作用に無い」 (部分積分で崩れる) → ②「e を消すのは平坦背景で特異」
  (閉じた形の 1/Λ から。 実際は Lagrange 乗数) → ③ 不変な文「tree の 2 次形式に (∂e)² も (∂ω)² も無く、 あるのは 1 階の混合と代数項。
  どちらを消しても同じ自由度。 ループがその 2 次形式に固有の運動項を書き足す」。 最初に ③ の 2 次形式を書いていれば 1 往復。
- 隣接: [#headline-claim-budget-check](#headline-claim-budget-check) (中心主張を模型の形式に依らない収支で検算) /
  [#convention-difference-closure](#convention-difference-closure) (語で済ませた差を写像で閉じる)。

## <a id="symbol-collision-sweep"></a>記号の衝突の走査 — 同じ文字が 2 つの量 / 分野の標準記号との衝突 / 添字順の規約 (2026-09)

「別物には別の名前を」。 査読の巡は記号の**呼び名**を見るが**文字**の衝突はまず見ない (実測)。 投稿前に 1 回、 読み手側で走査する。

衝突の 3 型:
- **(i) 原稿の中**: 1 文字が 2 つの量 (Mandelstam の s と Bloch 成分の s / helicity 差の c と不等式の分母の c / witness の値 W と
  演算子 W / Pauli の σ と特異値の σ と断面積の σ と統計の σ)。 三つ組の文字が揃っていない (Bloch 成分を r, s, z と書く)。
- **(ii) 分野の標準との衝突**: 原稿が式を借りてくる分野の標準記号 (PDG の中性メソン混合は x = Δm/Γ、 y = ΔΓ/2Γ。 隣の分野の
  標準比 R_ll と小文字 r。 核子の A_ij と重陽子のテンソル解析能 A_ij)。 その分野の読者は自分の意味で読む。
- **(iii) 添字順・軸名の規約**: 節ごとに「前がビーム / 前が標的 / 前が qubit」 が違う、 軸名が (S, N, L) と (x, y, z) で辞書の
  1 文が無い。

手順: [`scripts/tex-rename-symbols.py scan`](../scripts/tex-rename-symbols.py) で standalone な 1 文字を列挙 → 各文字の意味を
数える → **借りている分野の標準に揃える**提案 (PDG の規約を第一に) → 提案する文字が原稿で未使用かを `grep` で確かめてから出す
(χ² の χ、 相対 CP 偶奇の η、 ξ_a の ξ、 レプトン方向の n̂ は使用済み、 のように) → 採否は著者。 改名の実施は
[latex.md#symbol-rename](latex.md#symbol-rename)。 読み手の note には「見てほしい点」 の 1 項として衝突の list を置く
([manuscript-value-triage.md](manuscript-value-triage.md))。

## <a id="induced-vs-bare-same-variables"></a>「ループが bare の係数 X を補正する」 と書く前に、 誘導項と bare 項を同じ変数に直す — 一階形式の項を二階形式の項と同一視できるのは接続を消した枝だけ (2026-09-29)

bare 作用が一階形式 (vierbein + 独立な接続) で、 誘導作用が二階形式 (metric の Levi-Civita 曲率 + contorsion) で書かれている時、 「誘導された R 項が bare の Planck 質量を補正する」 は**そのままでは 2 つの項を等置していない**。 bare の一階の項は (g, K) 変数に直すと R(g) と捩率² の固定した組合せの和で、 誘導された R(g) 項はその**前半だけ**を rescale する。 後半 (捩率²) は bare の係数のまま残る。 「補正する」 が文字どおり正しいのは K = 0 (接続 = Levi-Civita、 = tree で接続を消した枝) のときで、 原稿はたいてい序論でその同一視を明示し (「接続を消せば Einstein–Hilbert になる」)、 結果の節で暗黙に引き継ぐ。

**検査 (結果の節を書く時に 1 回)**: ① bare 項と誘導項を同じ変数 (metric + contorsion、 または vierbein + 接続) に直す ② 「補正される」 と言う係数がどの単項式の係数かを名指す (「R(g) の係数」 か 「一階の項全体の係数」 か) ③ 残る差 (捩率² の bare 係数と誘導係数のずれ) をどの帳簿に載せるか決め、 **同じ節の中で帳簿を混ぜない** (R 項は 「一階の項の係数が動いた」 と言い、 捩率² 項は 「一階の項の係数 (bare) の固定組合せ」 と言うのは混在)。 ④ 「invisible to the correlator we compute」 型の免責で覆えるかを確かめる: 捩率² は揺らぎの 2 次なので接続側の 2 点関数に tree で見える = 免責の外。

**なぜ**: 物理 (metric sector の Newton 定数が動く) は正しいのに、 どの係数が動いたかの文が変数の混在で曖昧になり、 「Planck 質量」 が R(g) の係数か一階の項の係数かで読者ごとに割れる。 定義で答える型 ([#dissolve-by-definition](#dissolve-by-definition)) の一例。

起源 (2026-09-29): 著者の問い 「この文は背景の接続 = Levi-Civita を暗黙に仮定していないか」 に対する読み。 背景そのものは explicit に torsion-free を選んでいて仮定漏れは無かったが、 「補正する」 の文だけが一階 = 二階の同一視に依っていた (実測)。 隣接: [#invariant-structure-before-asymmetry-claim](#invariant-structure-before-asymmetry-claim) (2 次形式を書いてから 「固有の運動項」 を言う) / [#headline-claim-budget-check](#headline-claim-budget-check)。

## <a id="novelty-from-variables-or-identities"></a>新規性の論拠に「変数の取り方」 と「恒等式が成り立つ」 を使わない — 既知の汎関数の変分は連鎖律で決まり、 不変な汎関数は恒等式を恒等的に満たす (2026-10)

**型 1 (変数)**: 変数 Y で書いた一ループの汎関数 Γ[Y] が既に知られていて、 こちらは別の変数 X での 2 点関数を計算した、 という設定で「相手の変数には X が無い」「相手は X を量子化しない、 こちらは量子化する」「X の一部の成分は相手の計算に現れない」 を新規性の論拠にする。
その一ループに X の内線が無ければ、 X を量子場と呼ぶかどうかは行列式を変えない。 こちらの量は Γ[Y(X)] の X についての 2 階変分で、 連鎖律 Γ_{,ij} = Y^A_{,i} Γ_{,AB} Y^B_{,j} + Γ_{,A} Y^A_{,ij} で決まる (第 2 項 = off-shell の接触項・tadpole)。
相手の変数に X の一部の成分が無くても、 その成分は Y(X) を通して入っている。 合成例: O(N) 模型の有効ポテンシャルが不変量 ρ = φ_aφ_a の関数 V(ρ) として知られていれば、 成分の 2 点関数は ∂²V/∂φ_a∂φ_b = 2δ_ab V'(ρ) + 4φ_aφ_b V''(ρ) で決まり、 ρ に現れない角度の方向 (Goldstone の方向) も第 1 項を通して入る。 読み手は、 既知の V(ρ) と連鎖律だけでこれを示せる (段の出どころが先行研究と教科書の事実だけ = [novelty-comparison.md](novelty-comparison.md#verdict-definitions) の判定では「先行研究だけから出る」 の側)。

**型 2 (恒等式)**: 「Ward–Takahashi 恒等式を確かめた」 を、 相手の有効作用の計算より量子的な中身がある証拠にする。
不変性から導いた WT 恒等式は、 係数が何であれ、 不変な汎関数の変分で恒等的に成り立つ (機械で示せる: 共変な汎関数の係数を乱数にしても、 その 2 点関数と混合 2 点関数で恒等式の残差は 0)。
確かめて分かるのは図の計算 (頂点・正則化・図どうしの相対規格化) の整合で、 汎関数に無い情報ではない。 恒等式を破るのは anomaly だけで、 その理論にその対称性の anomaly が無ければ、 恒等式が成り立つことは係数について何も言わない。
<a id="quadratic-form-off-stationary"></a>⚠️ 恒等式が成り立つことと、 2 次形式がそれだけで不変なことは別。 停留していない背景では、 恒等式は 2 点関数を 1 点関数 (背景の勾配) の項と結ぶので、 純粋な対称性の変形を 2 次形式に入れても勾配の項の分が残る (合成例: 上の V(ρ) を回転の向き δφ = Tφ で挟むと 2V'(ρ)|Tφ|² で、 0 になるのは V' = 0 の点だけ)。 2 次形式の 1 つの書き方を「不変な形」 と呼ぶ前に、 純粋な変形で評価して残りが 1 点関数の項と合うかを見る。

**検査 (新規性の文を書く前に 1 回)**:
1. こちらの量を、 既知の汎関数の変数の取り替えと変分で書けるか (その loop の内線にこちらの場があるか) を問う。 書けるなら、 新しいのは「その明示的な評価・整理・その模型での読み」 で、 「新しい一ループの情報」 ではない。
2. 新規性の文は事実だけで書く = こちらが計算した対象 (どの理論で・どの成分を・どの恒等式を確かめたか) と、 相手が計算したもの (本文で読んだ範囲)。 「別の対象」「相手に無い情報」 とは書かない。
3. 否定の文 (「その量は先行研究に無い」) は、 挙げた文献を 1 本ずつ本文で読んでから書く ([#three-phase-structure](#three-phase-structure) の cite の束縛検査)。 有料・電子版以前で読めないなら本人に取得を頼む。 裏の取れない文を弱めて済ませない (束ねた文献の 1 本が別の量だけを計算していると、 弱めた動詞のほうが誤りになる。 実測)。
4. <a id="open-question-read-footnotes"></a>引いた論文が「未解決」 と書いた問いを、 こちらが「解いた」「説明した」 と書く前に、 その論文の脚注と結びの段を読む。 原因の候補がそこに書いてあれば、 こちらの貢献は解決でなく、 その候補の確認と定量になる = 要旨・序論の動詞もそう書く (実測: 引用元の脚注が原因の候補を名指していたのに、 要旨が「残された未解決の因子」 と書き、 盲検の referee に新規性の書き過ぎとして指摘された)。

返答書での使い方 (聞かれていない関係を認めて弱めない・問われたら導出の節を指す) = [`rebuttal-letter.md#reconsideration-reply`](rebuttal-letter.md#reconsideration-reply)。 隣接: [#invariant-structure-before-asymmetry-claim](#invariant-structure-before-asymmetry-claim) / [#induced-vs-bare-same-variables](#induced-vs-bare-same-variables) / [#absolute-sign-external-anchor](#absolute-sign-external-anchor) (恒等式の全 PASS が見ないもの、 という同じ型)。

## <a id="post-formula-generalization-traps"></a>式の直後の散文が式より広く言う — 解説・教科書の文で盲検が繰り返し拾った 6 つの型 (2026-10)

式そのものは正しく、 その直後に書いた「だから〜」 の一文が式の成立範囲を超えている、 という finding が解説文の盲検で繰り返し出る (実測: 初回の盲検で複数件、 訂正版の突合では訂正で足した文からも同じ型が出た)。 式を検算しても文は検算されない。 型:

1. **条件つきの単調性**: 「係数を変えると縞は薄くなる」 型。 式が比 (分子 / 分母) なら、 分母の偏りで単調性が逆転する領域がある。 最大・最小の条件 (微分 = 0) を出してから、 単調になる変数の範囲を書く。
2. **「単峰」 で位相を縛ったつもり**: 波束・分布の重なりを「山が一つなら遅延に単調」 と書く型。 強度の形は位相の形を縛らない (周期的な位相変調で重なりが戻る)。 形と位相の両方を条件に書くか、 重なりそのものを変数にして言う。
3. **実効係数の帰属**: 損失を入力側にまとめた実効的な状態の係数 (「一個の成分 55\%」 型) を、 源の性能として書く型。 「測った結果を説明する状態」 と「源が出した状態」 を分け、 係数に何の損失が入っているかを 1 文添える。
4. **条件つき確率の和**: 部分集合ごとの確率 $(1\pm\cos\phi)/2$ を「足すと一定」 と書く型。 足すのは各集合の重みを掛けた同時確率で、 条件つき確率の単純和は 1 になる。 「結果ごとの状態を足すと元に戻る」 も同じく重みつき (混合) の等式。
5. **生の行列の等式と、 位相を取り直した後の同等性**: 「境界面の関係を当てると第 1 章の行列そのものになる」 型。 得られるのは出口の入れ替え (X·H) か出口の符号 (Z·H) で、 H そのものではない。 「番号を付け替えれば / 位相の基準を取り直せば同じ」 と操作を書く。
6. **演算子の作用と確率**: 「$E$ は $|n\rangle$ に $(1-\eta)^n$ を返す」 型。 固有ベクトル・固有値・Born 則の確率を分けて書く (「$|n\rangle$ は固有ベクトルで固有値が確率」)。

付随して出る帰属の型: 複数の方法を持つ論文の 1 つの図だけを引くときは、 その図の光源・装置を論文で確かめる (論文全体を単一の方法で要約しない) / 総説に載っていない後年の数値を総説に帰属させない / 装置の実装の数 (検出器が 2 個で区画が 8) を混同しない。 検査の手 = 式の直後の文ごとに「この文が真になる条件は式のどの変数の範囲か」 を 1 行で書き、 条件が書けない文は限定を足す。 盲検に出すときは、 新しく足した式・数値だけでなく**足した文**も再導出の対象に挙げる (訂正は新しい一般化を持ち込む = `ai-collaboration/conventions/cold-eyes-isolation.md#revised-target-second-round`)。

## <a id="effect-statement-off-symmetry"></a>「主要な効果は X」「和をとると消える」「原因は X」 と書く前に、 例で対称な値に置いた量を動かし、 和の段ごとに確かめる

**Pattern** (実測): 一般式は正しいのに、 効果についての一文が、 一般式でなく計算した例から書かれている。 例は見やすさのために、 量のいくつかを対称な値 (左右を等しくする・中心をそろえる・ずれを 0 にする) に置き、 その値でだけ消える項がある。 式の検算も数表の再現も同じ値を使うので、 この誤りを出さない。 式の成立範囲を超える散文の型は [#post-formula-generalization-traps](#post-formula-generalization-traps)、 こちらは例の置き方から来る型。

**Check** (効果を言う文ごとに):

1. **対称な値に置いた量を全部並べ、 1 つずつ一般の値に動かして一般式を評価する** — 「主要な効果は X」 と呼んだ項を、 消えていた項が越えるか、 全体の符号が変わるなら、 条件を文に入れるか言い直す。 どれだけずらすと変わるかを、 実際に起こるずれの大きさと並べる。
2. **「和をとると消える」 は、 和の段を分けて言う** — 1 つの終状態 / 一部の和 / 全部の和 の段ごとに値を出し、 どの段で消えるかを文に書く。 段が違えば、 何を測れば見えるかが変わる (全部の和で消える項が、 一部の和では残ることがある)。
3. **「この極限で消える」 も 1 と 2 に掛ける** — 対称な値のままの極限と、 一般の値での極限を別に取る。 何を固定した極限かの書き方 = [#regime-premise-in-lab-quantities](#regime-premise-in-lab-quantities) の 3。
4. **「原因は X」 と書く前に、 X を 0 にした極限で自分の一般式を評価する** — 効果が残れば、 X は原因でないか、 原因の一部でしかない。 消えたときは、 X と一緒に 0 になった量がほかに無いかを見る (合成の対照で同じことを確かめる形 = [#control-fixed-factors](#control-fixed-factors))。
5. **任意の振幅で成り立つ式を模型の振幅だけで評価したら、 測定値も入れて、 大きさと符号を並べる** — 式は一般でも、 書いた大きさと符号は模型のもの。 測定値の無い領域は、 無いと書く。
6. **丸めた入力から再現できない印字の値は、 その値を出す入力を逆に解いて、 丸めた入力と両方を書く** — 大きい位相の余弦が典型: 入力に比例する位相 φ は、 入力の相対の丸め ε で φε だけ動くので、 φε が 1 に近いと、 丸めた入力からは値も符号も決まらない。 逆に解いた入力が丸めの幅の中にあれば、 印字は誤りでなく桁の不足 = 入力の桁を増やす。 丸めた札が 2 つあるときの読み方 = [#two-labels-one-parameter](#two-labels-one-parameter)。

## <a id="coupling-order-counting"></a>「この結合は展開の n 次に入る」「全部入れて初めて見える」 と書く前に — 止める単位・交差・見る量・小さい組の 4 つを並べる

**Pattern** (実測): 展開の変数 (輪の数、 場の数の逆数、 重い目盛の逆数) で寄与の次数を数えた文が、 新しい結合 1 つだけの 2 乗で数えられている。 検算の表も同じ 2 乗だけを並べるので合い、 書いた側と照らした側が同じ数え方をして 1 回の照らしを通った。

**Check** (次数を言う文ごとに):

1. **次元つきの結合を、 何の単位で止めて極限を取るかを先に書く** — 極限と一緒に動く目盛の単位で止めるか、 動かない目盛の単位で止めるかで、 同じ結合の次数が変わる。 「結合は展開の変数に依らないとする」 の 1 文では決まらない。 極限の取り方の一般形 = [#regime-premise-in-lab-quantities](#regime-premise-in-lab-quantities) の 3。
2. **2 乗のほかに、 先頭の結合との交差を数える** — 交差の次数は、 先頭の 2 乗と新しい結合の 2 乗のちょうど中間に来るので、 2 乗より先に出る。 交差が 0 だと書くなら、 理由 (巻き・パリティ・保存する量子数) を隣に書く。
3. **どの量についての次数かを書く** — 対角でない欄に出る交差は、 固有値 (極の位置など) を 1 次では動かさず、 振幅には入る。 固有値だけを見た検査から「交差しない」 と書くと、 振幅については偽になる。
4. **「全部入れて初めて X になる」 は、 小さい組の行を見てから書く** — 「全部入れると X」 の 1 行が支えるのは十分の側だけ。 一覧の途中の行 (対称性を保つ組など) と、 先頭に少しずつ足した組を見て、 X になる最小の組を書く。

## <a id="conclusion-rule-against-own-cases"></a>結論の規則は、 本文の表の全部の行に当てて確かめる — 範囲が広がった規則は、 列挙でなく理由で書き直す

**Pattern**: 結論・処方の節が規則を一般形で書く (「どれかの検査が鳴ったら、 その値を出さない」)。 一方で本文は事例ごとに違う処置を書いている (ある型には「幅を広げて出す」、 別の型には「出さない」)。 設計の段階では「どれか」 が一部の検査 (構造を読む検査) を指していたのに、 結論を書くときに全部の検査へ広がった、 という形が多い。 書き手には規則と事例の両方が一貫して見えるので、 通読では素通りしやすい (実測: 規則を本文の表の行に 1 つずつ当てた時点で初めて、 規則と本文の処置の食い違いが分かった)。

**Check**:
1. 結論・処方・要約に書いた規則を 1 本ずつ取り出す (「〜なら〜しない」「〜のときだけ〜する」)。
2. 本文の表・事例の全部の行に規則を当て、 規則が出す処置と、 本文がその行に書いた処置を並べる。
3. 食い違う行があれば、 どちらを直すかを決める。 設計の記録と、 著者が承認済みの文 (概要など) の側に合わせるのが普通で、 結論の一般化のほうが後から広がったものであることが多い。

**Fix**: 範囲を、 規則が掛かる検査の名前の列挙で狭めない (「A か B が鳴ったら」)。 列挙は「なぜちょうどその検査なのか」 と突かれ、 答えるには結局理由が要る。 理由そのもの (その型でその処置が正しくなる訳) を規則の芯にし、 検査はその理由を読む道具として出す。 合成例: 「どれかの警報が鳴ったら運転を止める」 と書いた手順書の本文が、 ある警報には「速度を落とす」 と書いているなら、 規則を警報の名前で絞るより「速度で直る原因なら速度を落とし、 速度で直らない原因なら止める」 と理由で書く。 型ごとの処置が規則から導けるようになり、 新しい事例にも当てられる。 理由の形にしても、 道具の検出力の範囲 (見逃す率) は規則と同じ所に書く。

## <a id="registered-predictions-check"></a>「予言」 と呼ぶものを 1 件ずつ検査する — 既に成り立っている・外れようがない・探索であるものは予言と呼ばない

**Pattern**: 結論や展望の節が「N 件の予言」 を並べて反証可能性を示すが、 1 件ずつ見ると予言になっていない。 この種の節は反証可能性の防御として書かれるので、 referee は 1 件ずつ確かめる。 1 件でも崩れると、 論文の「登録した」「事前に宣言した」 という語全体の信用が落ちる。

**Check** (各項目に):
1. **登録の時点で結果が未知か** — 既に成り立っている条件 (「閾値の下にとどまる」 と書いた量が、 いまも閾値の下にある) には中身が無い。 計算済みの結果の再掲も予言ではない (同じ入力なら外れようがない)。
2. **外れる観測が書いてあるか** — 「どちらに解消しても追跡できる」 型は外れない。 外れる条件を 1 文で書けないなら、 予言でなく追跡の約束と呼ぶ。
3. **論文自身の主張が、 外れを外れと数えさせるか** — 対象の性質が時間とともに変わりうると論文が書いているなら、 将来の性質を当てる予言は、 外れても「新しい状態」 と言えてしまう。 その予言は道具の試験でなく、 物理 (あるいは対象の側) への賭けになる。
4. **探索と予言を分ける** — 「例が見つかるまで探し続ける」 は探索で、 予言ではない。 探索の結果を道具の価値の試金石と書くなら、 その基準が論文の今の役割の定義と合うかを確かめる (論文が自分の役割として捨てた基準を、 結論で戻さない)。
5. **他の入力と混ざるか** — 次の更新が複数の入力を同時に動かすなら、 「X が入ったら Y になる」 は、 X だけを足した計算の意味 (外れようがない) か、 更新全体についての賭けの意味かのどちらかになる。 どちらかを書く。
6. **予言の結果が、 論文の他の規則の下で何を意味するか** — 予言どおりになっても規則の結論が変わらない場合 (形の上の構造は消えても、 別の検査がまだ構造を示す、 など) は、 そのことを同じ所に書く。 書かないと「予言どおり = 問題が解消」 と読まれる。

**Fix**: 項目を呼び分ける (予言 / 追跡の約束 / 探索)。 「道具を危険にさらす」 のような強い言い方は、 本当に外れうる項目にだけ使う。 予言として残す項目には、 外れる観測を 1 文で書く。 登録の日付を外から確かめられるようにする仕組み (公開の repository と版の DOI) が裏づけるのは、 その日付より後の出来事についての宣言だけ。 内部の記録だけで日付を持つ基準を「事前に登録した」 と書かない。

## <a id="plane-wave-relation-between-packets"></a>平面波で書いた関係 (ユニタリ性・光学定理) を、 外線が波束の振幅に使う式は 4 段で確かめる

**Pattern** (実測): $\hat S=1+i\hat T$ と $\hat S^\dagger\hat S=1$ から出る関係 (2 次の吸収部 $-\tfrac12\hat T_1^2$、 前方の光学定理) を、 外線が波束 (規格化できる状態) の振幅に使う式は、 外線を波束にしても正しいかが問われる。 式全体を波束で計算し直す前に、 次の 4 段で、 どこまで正しいかと補正の大きさが出る。

**Check**:
1. **振幅が S 行列の要素か、 有限時間の発展演算子かを原稿から読む** — Dyson 級数の時間積分と頂点の時空積分に上下限があるか。 無ければ、 波束に付けた時刻 (準備・検出の時刻) は自由な状態の名札で、 演算子の恒等式 ($\hat T_1=\hat T_1^\dagger$、 $-i(\hat T_2-\hat T_2^\dagger)=\hat T_1^2$) は波束で挟んでそのまま成り立つ。 頂点 1 つの項が物理的な状態のあいだで消えるのも、 無限の時間積分が課すエネルギー保存による (有限時間なら消えず、 恒等式に項が加わる)。 名札の時刻を積分の上下限と読むと、 「衝突の時刻 = 準備の時刻」 の設定が衝突の半分を切る設定に見える = 散文で名札だと書く。
2. **平面波の量が、 どの関数のどの点の値として入るかを書く** — 4 元運動量を保存する演算子の、 波束のあいだの要素は「4 つの運動量の波動関数 × $\delta^4$ × 平面波の要素」 の積分 (厳密)。 演算子の積 (吸収部の $\hat T_1^2$) には完全系を挟む: 平面波でも、 位置と運動量で数え上げた波束 (幅と時刻の名札をどう選んでも) でも同じ (位置の和で時刻の位相が消えて運動量の窓が残り、 運動量の和で 1 になる)。 中間状態は散乱された状態 (前方から外れた方向) で、 その和は平面波の unitarity の和そのもの = 前方の近似は中間状態にかからない。 その次数で中間状態がどの粒子の組に限られるか (頂点 1 つの放出は殻の上で 0、 生成は上の次数から) も 1 段で書く。
3. **重みが共通かを見る** — 2 つの演算子の平面波の要素が、 運動量移行の関数 (1 次の振幅と 2 次の吸収部) の違いを除いて同じなら、 波束の要素は同じ重みでその関数を平均したもの。 2 つの比は関数の形だけで決まり、 重みの側の近似 (広がり、 分散の展開、 衝突の時刻で幅を止めること) は比では消える。
4. **補正を重みの moment で出す** — 関数を運動量移行 0 のまわりで展開し、 重みの 2 次の moment (Gauss の重みなら複素の幅の逆数) を掛ける。 関数ごとの傾きの違いが補正の係数になる。 「補正は (到達距離 / 幅)$^2$ の程度」 と次数だけを書いた主張は、 この段で係数まで出る。

**確かめ方**: (a) 2 の吸収部を、 中間の方向を球面全体で積分した平面波の値と、 小角の極限の閉じた形の両方で出して照合する (差は角度の 2 乗の程度) (b) 3 の重みを、 衝突の時刻で止めずに数値で積分した波束の要素と照合し、 パラメータを 2 倍・4 倍して差の冪を見る ([`scientific-computing.md#increment-ratio`](scientific-computing.md#increment-ratio)) (c) 衝突径数の表示の 2 次の項 ($-\chi^2/2$) は、 指数化を使わない小角の極限の $-\tfrac12\hat T_1^2$ そのもの = 2 次までの照合に eikonal の近似は入らない (全次数の和には入る)。

## <a id="finite-interval-wave-packet-amplitude"></a>外線が波束の振幅を、 時間積分に上下限を付けて出すとき — 上下限は衝突の時刻の成分ごとに効き、 どの次数にも同じ割合が掛かる

**Pattern** (実測): Dyson 級数の時間積分に上下限 $T_{\rm in},T_{\rm out}$ を付けた振幅 (境界を持つ S 行列) を外線が波束の過程で求めるとき、 衝突のうち区間に入った割合 $N$ を「位相がたまる割合」 と読んで時間発展を $e^{i\chi N}$ と書き、 2 次の項に $N^2$ を掛ける誤りが出た。 割合は衝突の時刻の振幅の分布から来るもので、 1 回の衝突の古典的な時間の形ではない。

**Check**:
1. **区間がどの変数に効くかを書く** — 交換粒子が空間的 (到達距離が有限) なら、 2 つの頂点は互いに到達距離の中にあり、 どちらも入射の波束が通り抜ける時刻 $s$ の近くにある。 区間は $s$ の分布 (入口と出口の波束の重なりから決まり、 衝突の時間の幅を持つ) に効く。 1 次の振幅は全時間の振幅 × (分布のうち区間に入った割合 + 交換が境界をまたぐ項) で、 後者は境界での分布の密度 ÷ 交換粒子のエネルギーの程度になり、 衝突が境界の近くにあるときだけ効く。
2. **高次は成分ごとに数える** — 縦の相対座標の成分 (衝突の時刻 $s$ の 1 つの値) は区間の中か外のどちらかにあり、 中にある成分は相互作用の時間 (到達距離 ÷ 速さ) のうちに位相を全部ためる。 よってどの次数にも同じ割合 $N$ が掛かり、 $N^k$ にはならない (境界をまたぐ補正は別に数える)。 $N^k$ になるのは、 相互作用の時間が衝突の時刻の幅より長く、 どの成分も同じ割合の位相をためるときだけで、 2 つの極限の間は滑らかにつながる (前の誤りは、 衝突の時刻の幅が相互作用の時間よりずっと長い過程に、 こちらの極限の式を当てはめた形)。 確かめ方 = 相互作用表示の時間発展が隠れた変数について対角になる模型 (形の崩れない波束 $H_0=vp$ と短距離のポテンシャル) を作り、 区間つきの時間順序積が成分ごとの $e^{i\chi_{\rm cut}}$ に厳密になること、 $k$ 次の因子が到達距離 → 0 で $N$ に近づくことを数値で見る。 相互作用の時間を衝突の時刻の幅の何倍かに振り、 $N$ と $N^k$ の 2 つの極限が両端に出ることも見る (実測: 振ると 2 つの極限が両端に出た)。
3. **終状態で足した確率の境界の項をユニタリ性で 2 つに分ける** — 区間つきの発展もユニタリだが、 頂点 1 つの項が物理的な状態のあいだで消えないので、 恒等式に境界での放出の確率が加わる (足した 1 次の cross 項は 0 でなくなる)。 同じ粒子の項 (裸の状態を用意して裸の状態に射影する分 = 1 粒子・境界 1 つあたり $1-Z$、 区間の位置に依らずある、 次元 4 の結合では紫外で発散し、 値は形状因子と境界の入れ方に依る) と、 違う粒子の項 (放出の干渉 = 完全系で足した 1 次の cross 項の負、 衝突が境界の近くにあるときだけ) に分ける。 前者は、 境界が衝突から衝突の時間と放出される雲の形成の長さより遠ければ、 どの振幅にも同じ因子で掛かり、 散乱しない振幅との比では消える。

**確かめ方**: 1 の割合と境界の項を、 時間の 2 重積分・閉じた形・交換の運動量の縦の成分を残した運動量表示の 3 通り以上で照合する。 1 の閉じた形は、 区間を扱う文献の窓関数 (誤差関数の差) と、 エネルギーの破れを交換粒子のエネルギーの 2 倍にした同じ窓関数の境界の部分の和に書けるので、 その文献の著者にはその語で返事を書ける ([`physics-notes.md#write-from-readers-source`](physics-notes.md#write-from-readers-source))。 3 の同じ粒子の項は、 裸の状態と連続状態の模型で、 放出の確率が区間の長さ ≫ 形成の時間で 2 (1 − Z) (境界 2 つ) に近づくことを見る。
