<!-- doc-meta
when: 数値解析・科学計算 code を書くとき、閉形式の成立範囲や研究スクリプトの正本・索引を整えるとき + 格子で評価した曲線から可視度・コントラストを報告するとき・報告値と独立実装が食い違ったとき (#sampled-extremum-metrics) + 格子の上で峰の数を数えるとき (#plateau-peak-on-even-grid) + 格子で作った範囲に値が入るかを数えるとき (#range-on-few-grid-points) + 丸めた記録の値を次の計算に使う前 (#rounded-record-as-input) + 打ち切りを変えて数値の収束を確かめるとき・値が動かなくなったのを収束と書く前・打ち切りに依る量の極限からの補正を書く前 (#truncation-dependence) + 全体と内訳を別の経路で計算して表に並べるとき・有限差分で微分のノルムを取るとき (#table-parts-sum-check) + 格子で時間発展させた波束からモーメントを足すとき (#grid-evolution-moments) + 非摂動の計算と 1 次の式を結合を小さくして比べるとき (#coupling-to-zero-intercept) + 狭い分布に重みをかけた量を展開するとき (#narrow-reweighting-shift) + 出力の数を記録 (note) に写したとき・写した数を出力と突き合わせるとき (#note-numbers-against-outputs) + 関数を表で引く (逆引きも) とき・切る・入れ替わる成分のある関数を表にするとき (#table-corners-as-nodes) + (点の数) × (求積の点) の配列を作るとき・解析が数十秒走ってから 137 で止まったとき (#chunk-wide-broadcasts) + 浮動小数の答えを分数に読むとき (#read-fractions-from-floats) + 行列式や逆伝播関数の零点 (極) を数える・項を足したときの動きをたどるとき (#zero-inventory-across-cut) + numpy の einsum が遅いとき (#broadcast-einsum-to-matmul) + 展開の係数を複素の円の上の値から取り出すとき (#circle-coefficient-radius) + 適応積分の許容を決めるとき・積分の結果が入力の単位で変わるとき (#quadrature-tolerance-units) + いくつもの式を最尤で当てて比べるとき・速い組み方に替えるとき (#max-likelihood-reached) + 評価機関・総説の表を写して、 公表された平均・χ²・拡大係数を再現するとき (#reproduce-published-table-stats)
category: research-domain
summary: 数値解析 gotchas (scale-dependent default、複素 null、固定変数、比較精度、基底不変検査の死角、閉形式の関数クラス、研究スクリプト索引等、科学計算リポ共通)
-->
# Scientific computing conventions

数値解析を伴うコードで silently 壊れる典型パターンと防止策を集約する。対象: 物理シミュレーション、 Bayesian fit pipeline、 場理論計算、 数値積分・ODE integrator など、 任意の科学計算系リポ (= public 例: [sogebu/LorentzArena](https://github.com/sogebu/LorentzArena))。

---

## <a id="scale-dependent-default"></a>1. Scale-dependent default は unit system 変更で silently 壊れる

### 問題

ある unit system (例: SI 秒、秒²) を想定して書かれた numerical integration / grid / bracket の default が、同じコードを別の unit system (例: GeV、GeV²) で使うと silently 壊れる。型エラーも数値エラーも出ず、grid が粗すぎ or 細かすぎて posterior / integral / fit が歪んだ値を返す。

**誤検出リスク**: 歪んだ返値が先行研究の値に**偶然**近いと、「よし一致した」と誤解釈する可能性がある。これが一番危険。

### 実例 (2026-04-20、 Hierarchical Bayes mean estimation pipeline)

ある Bayesian fit pipeline の `HierarchicalBayesMean` 関数で、 `TauSqMax` (= τ² の積分上端) の default が固定値 `1000` (= 中性子寿命系の s² 単位を想定)。同じコードを単位が桁で違う量 (GeV² 単位) の解析に port した際、 10 万倍オーバーで τ² grid 50 点がほぼ全域で integrand ≈ 0 になり、 HB(α=0) の値が既存の公式値と小数第 3 位まで「一致」したように見えた。実際の正しい値は誤差を超えてずれていた。 詳細 RCA は該当リポの `DESIGN.md` に記載。

### 実例 (2026-05-25、 同 pipeline で MuRange propagation case = sibling defect 約 5 週遅延発見)

同じ `HierarchicalBayesMean` 関数で **別の scale-blind default** `MuRange` (= μ 積分の bracket) の default が固定 `{Min[xs] - 10, Max[xs] + 10}` (= 中性子寿命系の s 単位、 spread ~5 を想定した margin 10)。 無次元の量 (data spread が 0.1 程度) に port した際、 margin 10 が data spread の **100 倍以上過大** → μ grid 400 点で posterior peak を 1-2 点しか拾えず Trapz discretization で HB SE が **数十 % inflated** + NIntegrate::precw 多発。 2026-04-20 の fix から 2026-05-25 の発見まで約 5 週 (35 日)、 この default は残ったままで、 その間に port した先で文書化された値は under-resolved な wrong value だった。

**根本因 (= 2026-04-20 fix の narrow scope)**: 2026-04-20 の §1 fix は flagged された `TauSqMax` のみ scale-adaptive 化したが、 同 file 同 function の **同形式 default (= `MuRange`)** を sweep しなかった。 同 trait family の sibling defect を残置 → 約 5 週後に別 unit system (= 無次元の量) で symptom 顕在化。

### 実例 (2026-06-01、 scale-adaptive default 自体が「非 robust 統計量 + outlier」で破綻 = 3 例目、 §1 framing を 2 方向に拡張)

2026-04-20 fix で `TauSqMax` (= τ² 積分上端) は **scale-adaptive 化されていた** (= `Max[(10·maxσ)², (5·data spread)²]`) のに、 ある heterogeneous dataset (= 同 unit 内、 数十点、 σ の range が 2 桁近く、 他より 1 桁以上大きい σ の outlier 1 点を含む) でまた silently 破綻。 `10·maxσ` から決まる `TauSqMax` が真の τ² integrand peak の **数万倍**に膨張、 各 μ 点の τ² 積分の peak-finder coarse grid (= **linear** 50 点) の spacing が真の peak 幅を大きく踏み越え、 quad が peak を盲目積分で取り逃して `res≈0 → density = -∞ → 0` に truncate → posterior の片側が完全欠落 (= 共著者が分布の片側の不自然な途切れに気付いて発見、 修正前は wrong な単峰として report されていた)。

この 3 例目は §1 の従来 framing (= 「unit system 変更で破綻」) を **2 方向に拡張**する:

1. **trigger は unit 変更ではなく単一 outlier**: 同一 unit system 内でも、 scale-adaptive default が `Max[]` / `Min[]` 系の **非 robust 統計量**を使っていると、 たった 1 点の outlier がそれを膨張させて破綻する。 **「scale-adaptive 化すれば安全」 (= 2026-04-20 防止策) は、 中身が非 robust 統計量だと不十分**。
2. **根治は default の robust 化ではなく downstream consumer の scale-free 化**: bound を robust 化 (= `Max` → median 等) しても `(5·data spread)²` 項が依然 peak の数千倍残り不十分。 真の根治は **bound を消費する側 (= 積分 peak-finder grid) を geometric (log) 間隔にする**こと — そうすれば bound が何桁であれ任意 scale の peak を解像でき、 bound の exact 値に依存しなくなる。 **consumer の scale-invariance が bound の fragility を無効化する** (= この grid-only fix は bound 非変更ゆえ既存の別 unit 検証値を byte-exact で保つ、 という追加利点もある)。 詳細 RCA は該当リポの `DESIGN.md`。

### 防止策

**code 側**:
- Numerical hyperparameter (integration upper bound, grid bracket, bin size, step size 等) の default を**定数で書かない**。`xs`, `sigmas`, data range から計算する scale-adaptive な式にする
- どうしても定数を置くなら、関数先頭で data scale を assert して範囲外なら fail loudly にする
- **sibling sweep at fix time** (= 2026-05-25 RCA 追加、 関連: [`debugging-discipline.md` sibling-audit-on-violation](debugging-discipline.md#sibling-audit-on-violation) の fix-time sibling sweep): scale-blind default を 1 件 fix する際、 **同 file / 同 function / 同 関数族**を grep で sweep して `Max[xs] - 10` 系 (= 中性子寿命用) や `1000` 系 (= s² 想定) の literal を全 enumerate、 同 fix を全 sibling に同時適用する。 「flagged された 1 件を fix」 で止めると残存 sibling が将来 silently symptom を出す (= 上 2026-05-25 case)
- **scale-adaptive default が非 robust 統計量を使うと outlier で破綻** (= 2026-06-01 RCA 追加): `Max[σ]` / `Min[]` ベースの adaptive 式は 1 点の outlier がそれを数桁膨張させて破綻しうる (= scale-adaptive 化は「定数を避ける」 の必要条件だが十分条件ではない)。 対処の優先順位: (1) **bound を消費する grid / integrator を scale-free にする** (= geometric/log 間隔、 適応分割) — bound の exact 値に依存しなくなり最も根治的 (+ bound 非変更ゆえ既存検証値を保てる)、 (2) それが無理なら bound 自体に robust 統計量 (median / percentile) を使う、 (3) どちらも無理なら data scale assert で fail loudly。 ただし robust 統計量だけでは `(5·data spread)²` のような second term が残ると不十分なことがある (= 上 2026-06-01 case) ので (1) を先に検討
- <a id="quadrature-tolerance-units"></a>**適応積分の絶対の許容も scale-blind default**: `scipy.integrate.quad` の `epsabs` (と Mathematica の `NIntegrate` の `AccuracyGoal`) は絶対の値で、 相対の許容と緩い方を満たすと止まる。 被積分関数をデータの単位の変数で積分すると、 値の桁が小さい量 (誤差が 1e-3 程度) では 2 次のモーメントそのものが 1e-10 程度になり、 `epsabs=1e-10` が値と同じ大きさになって積分が早く止まる。 型エラーも警告も出ず、 sd が相対 1e-3 程度ずれる (実測)。 単位が O(1) の量では起きないので、 その量の回帰の test は通り続ける。 直し方 = 積分の変数を無次元にする (データの誤差の尺度 s で t = u / s とし、 モーメントを s と s² で戻す)。 許容の数を厳しくするだけでも当座は合うが、 さらに小さい単位で同じことが起きる。 確かめ方 = (a) 入力を 1000 倍すると sd がちょうど 1000 倍になるか (単位に依らないことの test) (b) 範囲と刻みを変えた独立の格子と一致するか。 共有の関数を直す前に、 その関数を通る印字の数が印字の桁で動かないかを確かめる ([`paper-audit.md#shared-tool-fix-impact`](paper-audit.md#shared-tool-fix-impact))。 同じ形の許容を持つ他の積分 (同じ module の別の関数) も同じ直しが要るかを見る (上の sibling sweep)
- <a id="ode-atol-vs-solution-size"></a>**ODE も同じ**: 規格化の因子 (尺度因子など) をそのまま入れて解の大きさが何十桁も小さくなると、 既定の絶対許容で意味の無い値が出る (実測)。 初めの点で尺度を 1 に取り直し、 減る解は初めの振幅に対して許容を下げる (0 から始まる成分は別 = [#tolerance-on-zero-component](#tolerance-on-zero-component))。 表の 1 列だけが急に跳ねたら、 物理より先に許容を疑う
- <a id="adaptive-quad-marginal-noise"></a>**格子の点ごとに適応積分で周辺化した密度は、 崩れると滑らかでなくなる — 峰を数える道具が偽の峰を拾う**: 1 つの変数 (分散の parameter など) を、 別の変数の格子の点ごとに `quad` で積んで密度を作ると、 区間の上限が被積分関数の尺度より何桁も大きいときや許容の値が大きいとき、 一部の点の積分だけが外れて密度に細かい凸凹が出る。 平均と sd はほとんど動かないので気づかず、 峰の数 (両隣より大きい点) が凸凹を峰に数える (実測: 既定の許容のまま、 ある入力の組で偽の極大が多数出ていた。 許容を小さくした適応積分と下の格子の台形は一致した)。 確かめ方 = 同じ密度を、 0 を含む細かい対数の格子 (上限の 1e-12 倍から上限まで) の台形で作って点ごとに比べ、 上限を 100 倍にしたときと許容の値を大きくしたときの変化も見る。 直し方 = 周辺化をその固定の格子の台形に替える (尺度に依らず、 上限・許容・単位の選び方が効かなくなる。 被積分関数の 2 次の形を、 データの平均から測った変数の係数の和で持つと、 点ごとの費用は格子の点の数に比例するだけになる)。 替えた後は、 前の積分と全部の呼び手で比べる ([`paper-audit.md#shared-tool-fix-impact`](paper-audit.md#shared-tool-fix-impact))
- <a id="tail-cancellation-tight-tolerance"></a>**差し引きで有限になる積分を無限遠まで適応積分するとき、 許容の数が小さすぎると、 尾の丸めを積んで有限の偽の値を返す**: 大きい r で O(r) の項どうしが r⁻³ まで打ち消し合う被積分関数を、 r = t/(1−t) で t = 1 まで積むと、 尾の丸めが変換の 1/(1−t)² と体積の因子で膨らみ、 適応の分割が尾に集まる。 実測: 0 になるはずの量が、 許容 1e-12 では 1e-3 の桁の値になり、 1e-10 では 1e-11 だった。 偽の値は分割の上限を変えても 8 桁目まで動かず、 収束したように見えた。 見分け方 = `quad` が返す 2 つ目の数 (誤差の見積もり) と警告を必ず読む (実測では、 見積もりが値の 2 倍で、 丸めと発散の警告が出ていた。 `[0]` だけを取る書き方が見積もりを捨てていた)。 直し方 = 有限の半径 R・2R・4R で積み、 解析で分かっている尾の冪 (1/R² と 1/R⁴ など) を差し引いて外挿し、 R を替えて動かないのを見る。 被積分関数の打ち消し合いを手で先に済ませられるなら、 そうする

**discipline 側**:

新しい物理量 / 新しい unit system にコードを port するとき、**同じ量を 2 つ以上の独立経路で計算して値が一致することを verify する**。経路は例えば:

- `run_<quantity>_check.wl` (simple single eval at α=0)
- `run_<quantity>_alpha_scan.wl` の α=0 point

同じ data、同じ likelihood、同じ α=0 の周辺化なので μ/SE は一致すべき。不一致 = grid / range / default が data scale に合っていない。修正するまで downstream の解析 (density plot、ロバスト性比較等) を信じない。

**check.wl と alpha_scan.wl の MuRange convention** (= 2026-05-25 追加): 同 quantity の 2 script が **異なる integration grid** を使うと SE が drift する (= 上 MuRange propagation case)。 narrow posterior (= spread の小さい tight 分布) では integration grid resolution が Trapz error を dominate、 default muRange は不十分。 解決策: check.wl の HB call にも alpha_scan.wl と同じ explicit `MuRange` + `GridPoints` (= 600 以上) を pass する (= 2 script が同 grid で同 SE を produce する設計)。 「check は quick simple eval、 alpha_scan は accurate scan」 という責務分離は **数値 accuracy には適用できない** (= 同じ HB call は同じ value を返すべき)。

### Anti-pattern

- 「3 手法走らせたら答えが近かった、OK」→ 3 手法全部が同じ default を共有しているなら、同じバグを 3 回引き当てているだけ。独立経路にならない
- 「先行研究と一致したから合ってる」→ 偶然の一致を排除できない。**同じコード**の別経路で再現することが必要

---

## <a id="explicit-integrator-instability"></a>2. Explicit integrator は dτ 安定境界を超えると silently 発散、 implicit Euler / 解析解で根治

### 問題

**explicit** integrator は ODE の linearization 固有値で安定境界を持つ。 friction-like 項 `du/dτ = -k u` の explicit Euler は

```
u_new = u_old + (-k u_old) Δ = u_old (1 - k Δ)
```

の係数 `(1 - kΔ)` が `|· | < 1` のときのみ stable。 `Δ > 2/k` で sign flip + amplitude amplification、 1 step で `u_new = -O(kΔ) × u_old` の桁外れ値、 続く積分で全 state が runaway。 型エラー無し、 `NaN` 無し、 silently 数値発散して realistic な物理範囲を外れた値に飛ぶ。

caller 側で大 dτ が発生する経路は実環境で必ず存在する:
- ブラウザ tab の background suspend からの wake (= 数時間〜数日 dτ)
- main thread lag spike (= GC pause、 debugger break、 OS schedule pre-emption、 数秒 dτ)
- 物理 sim のテストで意図的に大 dτ を渡す (= 終状態だけ確認したい場合)

**重要**: 物理的には連続時間の friction `du/dτ = -ku` は **常に安定** (= 解 `u(τ) = u₀ exp(-kτ)` で 0 に指数減衰)、 発散は **explicit Euler という数値計算法の選択による artifact** であり friction という現象の性質ではない。 つまり 「dτ > 2/k で発散」 は 「explicit Euler の限界」 であり、 別の integrator (= implicit Euler / 解析解) を選べば任意 dτ で安定。

### 実例 (LorentzArena Bug 14、 2026-05-06)

スマホ Brave で 12.5h background suspend → wake 直後の gameLoop が `dτ = 45000 sec` 1 tick で fire。 friction `k = 0.5` で `1 - kΔ = -22499`、 friction terminal velocity `γ_max = 1.886` で bounded のはずの `pos.t` が 1 tick で **20.37M sec (= 235 日相当)** に runaway。 詳細: [LorentzArena Bug 14 plan](https://github.com/sogebu/LorentzArena/blob/main/2%2B1/plans/2026-05-06-bug14-global-active-time.md) §2.1。

### 防止策の階層 (= 上から順に preferred、 fundamental → workaround)

**(A) Implicit Euler** (= 推奨、 root level fix):

```typescript
// 連続時間 du/dτ = a - k × u を semi-implicit Euler で解く:
// newU = u + (a - k × newU) × Δ
// → newU (1 + kΔ) = u + a × Δ
// → newU = (u + a × Δ) / (1 + kΔ)
const newU = (u + a * dTau) / (1 + k * dTau);
```

- closed-form 1 step、 O(1) 計算
- **任意 dτ で unconditionally 安定** (= 分母 ≥ 1、 オーバーフロー無し)
- `Δ → ∞` で `newU → 0` (= friction 無し thrust の場合) または `newU → a/k` (= terminal balance、 物理正解と一致)
- 線形 ODE は通常 closed-form で解ける、 非線形でも Newton iteration で対応可

LorentzArena では `evolvePhaseSpace` の `frictionCoefficient` 引数経由で friction を semi-implicit に積分 (= [`physics/mechanics.ts`](https://github.com/sogebu/LorentzArena/blob/main/2%2B1/src/physics/mechanics.ts)、 thrust は explicit / friction だけ implicit、 Lorentz boost effect は γ で吸収)。

**(B) Analytic** (= 系が単純なら最高精度):

friction-only `du/dτ = -ku` の厳密解 `u(τ) = u₀ × exp(-kτ)`。 thrust が定数なら `u(τ) = u_inf + (u₀ - u_inf) × exp(-kτ)` (= `u_inf = a/k` terminal balance)。 任意 dτ で exact、 浮動小数点誤差のみ。

但し pos / x 等の積分が closed-form でない (= elliptic 等) 場合は 数値積分が必要、 そのとき implicit Euler の方が pragmatic に。

**(C) Substep with explicit Euler** (= workaround、 implicit / analytic が難しい場合の fallback):

```typescript
// Stable bound: |1 - kΔ| < 1 ⟺ Δ < 2/k. Use 20-40x safety factor.
const MAX_STABLE_SUB_DTAU = (2 / k) / 40;
const N = Math.max(1, Math.ceil(dTau / MAX_STABLE_SUB_DTAU));
const subDTau = dTau / N;
let state = initial;
for (let i = 0; i < N; i++) {
  const force = computeForce(state.u);  // u-dependent force per substep
  state = explicitIntegrator(state, force, subDTau);
}
```

- explicit Euler を温存して dτ を分割する **数値 workaround**
- per-substep で u-dependent な力を再計算 (= constant force のみなら 1-step で OK)
- 通常 dτ で N=1 (no overhead)、 異常 dτ で N=線形 (= 1h dτ で N=36000 ≈ 2ms、 24h で N=864000 ≈ 50ms)
- N に **cap を設けず素直に integrate** (= cap は scientific correctness を犠牲、 線形コストは安価)

**(C) を選ぶ trigger**: implicit Euler の数式 derivation が複雑 (= 強い非線形性 / 多自由度 coupling)、 または既存 integrator の signature 変更コストが高い。 (A) / (B) が closed-form で書ける線形系なら (C) は採らない。

**選択基準まとめ**:

| 系の性質 | 推奨 |
|---|---|
| 線形 ODE (= friction、 spring、 damped oscillator 等) | **(A) implicit Euler** (= closed-form solve、 unconditionally stable) |
| 厳密解が elementary functions で書ける | **(B) analytic** (= exact、 数値誤差 floating-point のみ) |
| 強い非線形 / 多自由度 coupling で implicit が intractable | **(C) substep + explicit** |

LorentzArena Bug 14 では当初 (C) substep を採用したが、 user 「原理的におかしくない?」 push back を契機に (A) implicit Euler に refactor (= friction が線形項なので closed-form solve 可能、 substep は workaround だった)。 詳細経緯: [LorentzArena 5/6 plan §6.5](https://github.com/sogebu/LorentzArena/blob/main/2%2B1/plans/2026-05-06-bug14-global-active-time.md) + [`debugging-discipline.md` fix-verification-3-axis](debugging-discipline.md#fix-verification-3-axis) V1/V3 reflection。

**discipline 側**: physics simulation で「caller がいつでも well-bounded な dτ を渡す」 と仮定しない。 lag spike / browser suspend / debugger break で dτ が秒〜時間オーダーになる経路は実環境で必ず発生する。 integrator は **caller-agnostic に任意 dτ で stable** であるべき、 そのための first-line tool は implicit Euler、 substep は fallback。

### Anti-pattern (= 絆創膏 path)

- **「dτ を caller 側で cap」**: 安定境界の上限 truncate は L2 timing 層の絆創膏。 cap を超えた経路で爆発、 cap 値の tuning が増える、 lag spike で legitimate な大 dτ を truncate して挙動が change する。 cap は「数値解析の正攻法」 ではなく「症状を覆い隠す」
- **「visibilitychange listener で reset」**: L3 architecture 層の絆創膏。 listener が漏れた経路 / fire しない browser で爆発、 listener が乱立して責務が分散
- **「`performance.now()` に切替で dτ 自体を小さくする」**: clock semantic の側面変更で逃げる。 browser-specific な suspend-freeze 挙動 (= mobile はする / desktop はしない) に依存、 spec 不保証、 別経路で爆発する
- **「explicit Euler を温存したまま substep で吸収」**: (C) は valid な fallback だが、 線形系では (A) implicit Euler の方が cleaner で `MAX_STABLE_SUB_DTAU` 等の safety margin constant が不要。 まず (A) を考える、 (C) は (A)/(B) が intractable な場合のみ。
- **「3 手法 (cap + listener + clock 切替) を全部やる、 defense-in-depth」**: 全部 L1-L3 の症状経路 patches、 真の安定性 (= integrator 自身が任意 dτ で正解を出す) は治っていない。 次の経路で再発する

### 関連

- LorentzArena Bug 14 完全治療 plan: [`plans/2026-05-06-bug14-global-active-time.md`](https://github.com/sogebu/LorentzArena/blob/main/2%2B1/plans/2026-05-06-bug14-global-active-time.md) §2.1 + §6.1-6.5 (= 却下した代替案 + implicit Euler refactor 経緯)
- 数値解析教科書: Numerical Recipes §16.6 「Stiff Sets and Multistep Methods」、 implicit method / BDF / step size adaptation 等の古典的扱い
- 関連メタ規律: [`debugging-discipline.md` fix-verification-3-axis](debugging-discipline.md#fix-verification-3-axis) (= V1 numeric trace で代替 algorithm を網羅したか check、 V3 algorithm enumeration の domain-specific 適用が本 §)

---

## <a id="nintegrate-workingprecision"></a>3. NIntegrate WorkingPrecision propagation: 入力配列の precision を inherit させないと `NIntegrate::precw` 大量発火

### 問題

Mathematica の `NIntegrate[expr, {v, breakpts}, WorkingPrecision -> wp]` は integrand `expr` の precision が `wp` 以上であることを期待する。 ところが integrand が依存する pre-NIntegrate 配列 (= integration grid を locate するための `vGrid`、 breakpoint list、 default 上端 `vMax` 等) が **MachinePrecision で計算されていた** 場合、 integrand 評価結果は wp に boost されず MachinePrecision (~16 digits) で返る → NIntegrate が

```
NIntegrate::precw: The precision of the argument function (E ...) is less than WorkingPrecision (80.).
```

を毎 mu grid 点で発火 (= 数百回)。 result 値は MachinePrecision 範囲では正しいが、 wp=80 の意図とは異なる。

### 典型 source (= literal float literal)

```mathematica
(* これらは MachinePrecision を返す *)
tauSqMax = N[Max[(10. Max[ss])^2, ...]]    (* 10. が MachinePrecision *)
vGrid = N[Subdivide[0., tauSqMax, 50]]     (* 0. が MachinePrecision *)
breakpts = N @ Select[{0, vPeak/10, ...}, 0 <= # <= tauSqMax &]  (* N が default で MachinePrecision *)
```

これらが NIntegrate の integrand 経由に渡ると、 上 warning が大量発生。

### 解決策: 全 pre-NIntegrate 配列を wp に SetPrecision

```mathematica
(* wp != MachinePrecision の場合のみ精度 boost *)
tauSqMax = Max[(10 Max[ss])^2, ...];   (* 10 = exact Integer、 ss が wp なら結果は wp *)
tauSqMax = If[wp === MachinePrecision, N[tauSqMax], SetPrecision[tauSqMax, wp]];
vGrid = Subdivide[0, tauSqMax, 50];     (* 0 = exact Integer *)
vGrid = If[wp === MachinePrecision, N[vGrid], SetPrecision[vGrid, wp]];
breakpts = Sort @ DeleteDuplicates @ Select[{...}, 0 <= # <= tauSqMax &];
breakpts = If[wp === MachinePrecision, N[breakpts], SetPrecision[breakpts, wp]];
```

literal は `10.` ではなく `10` (= exact Integer) を使い、 wp != MachinePrecision なら最後に `SetPrecision[..., wp]`。 これで integrand 全体が wp で評価され NIntegrate が文句を言わない。

### benign warning の限定 Quiet (= 残 precw への対処)

posterior peak から離れた extreme mu (= muGrid の端点) では、 integrand exponent が **huge negative** (例 -1500) になり offset subtraction (`integrand - offset` で `offset = max(integrand)`) で cancellation 起こる。 `Exp[-1500 + 1500 + ε]` の ε が MachinePrecision に落ちて NIntegrate::precw が依然発火する。 これは結果が ~Exp[-large] ≈ 0 で mu posterior への寄与が negligible のため **benign** — Quiet で限定 suppress 可:

```mathematica
res = Quiet[
  NIntegrate[..., WorkingPrecision -> wp, ...],
  {NIntegrate::precw}   (* この warning だけ suppress、 他 warning は通常通り出る *)
];
```

Quiet の第 2 引数で **特定の message symbol だけ** を suppress (= 全 warning を握り潰す `Quiet[expr]` は anti-pattern)。 source 直読で benign と確認した warning のみ Quiet 対象に。

### Anti-pattern

- **全 `Quiet[expr]`** (= 第 2 引数なし): 既知 benign 以外の warning も握り潰す。 silent な numerical error の見落としに直結
- **literal `10.` `5.` `0.` を pre-NIntegrate 配列に使う**: MachinePrecision 強制で wp=80 が無意味化、 warning 大量発火
- **`NIntegrate::precw` を「benign だから無視」 と source 確認なしで dismiss**: 真に benign か (= extreme point での cancellation) か実際は数値結果汚染 (= integrand 中の関数が wp 失う) かは source 直読が必要

### 実例 (2026-05-25、 Hierarchical Bayes mean estimation pipeline 拡張)

§1 と同 pipeline で、 `HierarchicalBayesMean` の `MuRange` scale-adaptive 化に伴い `tauSqMax` / `vGrid` / `breakpts` の precision を `wp` に inherit させる修正を実施。 同時に extreme mu (= muRange 端点) での残 precw を `Quiet[..., {NIntegrate::precw}]` で限定 suppress (= 結果が negligible な mu 点での benign cancellation を source 直読で確認後)。 詳細 RCA は該当リポの `DESIGN.md §10 LESSON propagation` 参照。

### 関連

- 上 §1 (= scale-blind default): 同 commit / 同 pipeline での 2 つの修正、 root cause family が「scale-adaptive default + precision propagation」 で対をなす
- [`wolfram-scripting.md`](wolfram-scripting.md): Mathematica の tool semantics gotcha 集 (= 本 § は数値 silent failure 側、 wolfram-scripting.md は tool semantics 側で scope 分離)

---

## <a id="porting-metric-divergence"></a>4. 言語移植 verification: 副次 metric vs main metric の divergence は edge-of-stability boundary として documented で済む

### 問題

同一アルゴリズムを言語 A → 言語 B に移植した時、 implementation の **数値結果** が両者で一致するか? の verification で、 **複数 metric** (= main result + 副次 metric) を取って初めて divergence の **意味** が判明する。

**典型 case** (= 適応 quadrature を含む Bayes posterior の言語間移植、 source / target ともに高水準数値ライブラリ):
- main metric = mu posterior (= per-μ 適応 quadrature + trapezoidal integral)
- 副次 metric = ハイパーパラメータ posterior moments (= analytic μ-marginalization → 1D quadrature)
- main metric が一部 parameter 領域 (= 極端な hyperparameter 値) で divergent (= 異 implementation 間で μ Δ が SE の数倍 order に達する)
- **同 parameter 領域で副次 metric は byte exact 一致** (= 同 grid + 同 formula + 同 trapezoidal、 implementations 間で formula identical)

→ divergence は **共通 formula** (= analytic μ-marginal) の implementation 差ではなく、 **adaptive quadrature 戦略差** (= subdivision 選択や局所最適到達点の差) 由来。 既知の edge-of-stability behavior と整合。

### 含意 (= 移植 verify の design pattern)

副次 metric を併せて取ると、 divergence の **localizability** が向上:
- 全 metric divergent → 形式 / algorithm の根本差 = bug 候補
- 副次 byte exact + main divergent → adaptive 戦略 / 局所最適 差 = boundary-of-stability documented 化で済む (= bug ではない、 implementation 戦略の選択)
- main exact + 副次 divergent → 副次 computation pipeline (= grid resolution / normalization) の差 = 別 issue

### 実例 narrative

該当リポの DESIGN.md (= 「α ≤ X で実用」 boundary 注記) で documented:
- ある dataset で Python (scipy.integrate.quad) ≡ Mathematica (NIntegrate) が高 hyperparameter 領域で main metric (μ/SE) 不一致
- ただし副次 metric (= analytic μ-marginal path) は byte exact
- → 「X 以下で実用」 boundary は **scale-dependent + implementation-dependent**、 該当領域の値を引用する場合は implementation 名 明記推奨

### How to apply

- 移植 verify で **2 つ以上の独立 metric** を取る (= 同 algorithm の異なる aspect を probe)
- main metric divergent でも副次 byte exact なら implementation 戦略差として documented で良し、 強制的に一致させる必要なし (= adaptive quad は inherent に不一致リスクあり)
- documented する際は「副次 metric は byte exact = 共通 formula identical」 を明記 (= reader が 「これは bug か?」 と疑う余地を消す)
- main divergent + 副次 divergent なら **bug 候補**、 source 直読 / regression test 追加で原因特定

### 関連

- DESIGN.md §10 LESSON (= scale-blind default、 本 file §1) の言語移植 verify domain への拡張
- 副次 metric を取らないと「両 implementations が正しい / どちらかが bug」 の判定不能、 sweep mode で「✓ pass」 と書く前に副次取得義務 (= `debugging-discipline.md` sibling sweep の言語移植 verify domain への応用)

---

## <a id="archive-cutover-precondition"></a>5. archive / cutover の precondition: smoke (= exit 0) ではなく sample assertion (= 1 件以上 byte exact verify)

### 問題

migration / refactor で 旧 implementation を archive / removal する **不可逆 cutover** を実行する前に「新 implementation がちゃんと動く」 と判定するゲートを通すが、 「ちゃんと動く」 の定義が **`exit 0` のみ** (= smoke) だと:
- script は走るが output が wrong number でも検出されない
- regression test が無い領域は完全 unknown
- 「全 script 走った ✓」 = cell 埋め assertion (= sweep の goal alignment 違反、 「安価な操作で expensive 操作を bypass」)

### honest precondition (= 3 layer の verify を pass してから cutover)

**Layer 1**: smoke (= 全 entry point が `exit 0`)
- 必要だが不十分、 false sense of done を生む

**Layer 2**: sample output assertion (= 各 entry point の output から **1 件以上** documented value と byte-or-percent exact verify)
- 「該当 documented value どれか 1 つを assert」 で良い、 全 documented value を assert するのは scope 巨大
- script-level regression test (= pytest 等) として fixed-time に embed すると future drift も catch

**Layer 3**: cross-implementation diff (= 旧 implementation も別途実行、 stdout / output file で 3-way diff)
- 「旧 vs 新 が独立に同 documented value を produce する」 verify
- 旧 implementation が依然動く環境 (= 旧 binary / 旧 language runtime) が必要

### 実例 narrative

ある言語移植プロジェクトの archive cutover (= 旧 source file を archive sub-dir に移動) の precondition として:
- Layer 1: N script × 主要 datasets 全 `exit 0` (= 数十回 invocation 確認)
- Layer 2: regression test 数十件 pass (= 全 dataset × method の documented numeric byte-or-percent exact)
- Layer 3: 旧 implementation を archive 後 path から再実行、 sample documented value が新 implementation と byte exact 再現
- 3 layer 全 pass を確認してから不可逆操作 (= git mv) 実行

### How to apply

- 不可逆 cutover (= file removal / archive move / branch deletion / data migration) の前に **3 layer の verify** を明示的に通す
- 「smoke のみ pass」 で cutover すると後で「あの数値 wrong だった」 が発覚した時 rollback コスト高 (= archive されたら 旧 implementation 探しに行く必要、 documented value drift の origin tracing 困難)
- 「ちゃんと動く」 をユーザーから言われた時 / 自分で判断する時、 「**3 layer どこまで pass か?**」 を chat 本文で明示 (= silent assumption 防止)
- regression test 体制が無い領域 (= 新規 migration の初期段階) では Layer 2 ↔ Layer 3 を組み合わせる (= 旧 implementation で sample run + 新 implementation で同 case run + diff、 = manual byte-or-percent exact verify)

### 関連

- `debugging-discipline.md` の sibling sweep + fix verification (= 同 trait の異 framing)
- sweep の goal alignment (= error 発見であって report 生産ではない) の cutover domain 応用

---

## <a id="sympy-verify-transcript"></a>6. Visual source (= 写真 / scan / PDF) からの数式 transcript の hallucination は sympy symbolic verify で expose する

### 問題

板書写真 / 手書きノート scan / PDF 図中の式 を LLM (= Claude / GPT) が visual reading で transcript し、 そのまま LaTeX / Markdown / notes に書き起こすと、 **小さな係数・記号・添字の hallucination が紛れ込む確率が高い**。 typical pattern:

- 「{x/σ + ∂_x} φ_0 = 0」 を「{x/σ + σ ∂_x} φ_0 = 0」 と σ を勝手に補う (= 「次元的に整合する係数を補完しよう」 という generative bias)
- 行列の (i,j) 成分を入れ替える
- 符号 (= +/-) を読み間違える、 dagger / bar / hat 記号を落とす
- 添字の上下を入れ替える (= covariant / contravariant 混在)
- 板書中の **斜め筆記** (= ²) や **薄い chalk** (= 上付き dot) を見落とす

これらは「visual reading の不確実性」 が origin で、 transcript 単独では検出不可能 (= source と transcript の比較しか方法がない)。 LLM 自身も「自信を持って書いた」 感覚で transcript するため、 self-review (= 同 LLM が読み直す) でも素通りする。

### 防止策: 数式 transcript の後、 必ず sympy / numpy / wolframscript で 1 path symbolic verify

transcript した式が「方程式」 / 「恒等式」 / 「expectation value」 等の **algebra で検証可能な claim** を含む場合、 commit 後 sweep の一環として sympy / numpy で symbolic verify を 1 path 試行する。 例:

```python
import sympy as sp
x, sigma, N = sp.symbols('x sigma N', positive=True, real=True)
phi0 = N * sp.exp(-x**2 / (2*sigma))
lhs = (x/sigma) * phi0 + sp.diff(phi0, x)  # ← transcript の eq の左辺
print(sp.simplify(lhs))  # 期待: 0
```

`sp.simplify` が 0 を返せば transcript が algebraic に整合、 0 でなければ hallucination 候補。 数 sec で expose できる。

numeric verify は補完手段 (= sympy が解けない場合):
```python
import math
sigma = 1.7  # arbitrary positive
N2 = 1 / math.sqrt(math.pi * sigma)
integral_xsq = (math.sqrt(math.pi) / 2) * sigma**1.5
expectation = N2 * integral_xsq
assert abs(expectation - sigma/2) < 1e-9, "MISMATCH"
```

### How to apply

1. 数式を含む transcript を commit したら、 sweep の中で「algebra で検証可能な claim」 を列挙
2. sympy 1-liner で symbolic verify、 0 / true / 期待値 一致 を expose
3. mismatch を発見したら **fixup commit** で source を読み直して訂正 (= 「源 transcript の re-read」 + 「sympy verify pass」 の組で確定)
4. 「fix できた」 を symbolic な 0 / true return で expose、 chat 上「✓ pass」 と書くだけで終わらせない (= [`debugging-discipline.md` fix-verification-3-axis](debugging-discipline.md#fix-verification-3-axis) と整合)

### 反例 (= verify が無効な場面)

- transcript が **数式でない pure prose** (= 物理的解釈・歴史的経緯・図解 caption): sympy verify NA、 source と 1 文ずつ照合する手作業 path に戻る
- transcript の式が **解析的に閉じない** (= 数値計算でしか比較できない場合): numeric verify で補完、 但し initial value 依存があれば全 case sweep 不可
- **新規 derivation の transcript** (= 「板書ではこう導出した」 を再現する場合): sympy で derivation step 全 chain を verify するのは scope 大、 代わりに「最終結果が source と一致するか」 のみ verify

### 関連事故

- **2026-05-26 ある講義運営 repo の QM §4**: 板書写真から transcript した「{x/σ + ∂_x} φ_0 = 0」 を「{x/σ + σ ∂_x} φ_0 = 0」 と σ を勝手に補って notes.md / SESSION.md に書き、 commit `1e7d097`。 直後の 4 軸 sweep (= 多 commit 連打圧力 sweep) で sympy で `sp.simplify({x/σ + σ ∂_x} φ_0)` を試行 → (x/σ - x) φ_0 ≠ 0 (σ=1 以外) と expose、 fixup commit `603366b` で訂正。 sympy verify 無しに「transcript した」 で確定していたら、 後の自分 / 学生に誤式を留学させる risk。

### 関連

- [`debugging-discipline.md` fix-verification-3-axis](debugging-discipline.md#fix-verification-3-axis) — 「conceptually clean」 主張の verify 義務 (= 同 trait の異 framing、 transcript domain への応用)
- sweep の goal alignment (= error 発見であって report 生産ではない) の数式 transcript domain 応用

---

## <a id="verify-independent-derivation"></a>7. 検証は source からの独立導出 — 一致合わせは検証でない; 公表式の係数も数値 verify

### 問題

disputed な量 (vertex 係数・規格化・符号) を「相手の結果に一致するよう自分の parameter を tune して『一致した』」 とするのは **検証ではない (= circular)**。 相手が正しいと仮定して fit しただけで、 どちらが正しいかを決めていない。 検証は **source (= 作用 / 定義 / 第一原理) からの独立導出** でのみ成立する。 さらに、 source とした **公表論文の式自体に係数 misprint** があり得る (= peer-reviewed / co-authored でも)。 literal-copy した式を信頼の base にすると誤りを継承する。

### 実例 (= 場の理論の vertex 係数が disputed なケース、 2026-06)

- ある vertex の係数が co-author 間で disputed。 初手で「相手の値に一致するよう自分の parameter を tune」 して相手の値を得た = **循環論法** (user 指摘で発覚)。
- 正しい検証 = 作用からの汎関数微分 (= finite-difference、 inverse は行列 inverse で厳密) で独立導出 → 自分の元の値が正しいと確定。 **4 経路独立確認** (手導出 / finite-diff / 記号 CAS / 先行文献の正しい恒等式) で cross-check。
- 相手の値の source = 公表論文 (peer-reviewed) の恒等式の **係数 misprint** (= 反対称化の階乗因子の欠落)。 同じ系列の先行論文には正しく載っていた → 公表式でも独立に数値 verify (= 恒等式に成分代入して LHS=RHS check) すべきだった (= peer-reviewed でも misprint はある)。 〔詳細 narrative は当該 private research project の RETRACTIONS.md に記録〕

### 防止策

1. **disputed な量は必ず source から独立導出**。 「相手の数値に合う parameter」 を探す行為が出たら fit であって検証でないと自覚 (= sweep の §「cell 埋めか error expose か」 の verification domain 版)。
2. **source の異なる複数経路で cross-check** (= 手導出 / 数値 / 記号 CAS / 別文献)。 1 経路一致は弱い。
3. **公表式・引用式の係数も数値 verify** (= 恒等式は成分代入、 closed form は sympy)。 「published だから正しい」 は不成立。 §6 (transcript hallucination) の sibling = source 自体の error。
4. literal-copy した式を「source of truth」 化しない。
5. <a id="residual-order-check"></a>**独立経路の数値が閉形式と小さくずれたら、 許容幅を広げずにずれの次数を測る** — 検算の側が落とした近似の径数 (例: 格子の刻み、 包絡の中で一定と見なした量の変化) だけを 10 分の 1 にし、 比べる量 (閉形式の引数) は固定して走らせ直す。 ずれが予想の次数どおり (1 次なら 10 分の 1) に減れば検算の側の近似の人工物で、 閉形式と数値は一致している。 減らなければ導出か実装の誤り。 2 回の結果と比を検算の出力に残す (次に読む人が許容幅の由来を辿れる)。 実測: 2 次元の力ずくの検算が閉形式と 10⁻³〜10⁻² でずれ、 許容幅を広げる代わりにこの確かめを入れて、 比 10.0 で人工物と分かった。
6. <a id="shared-reduction-blind-spot"></a>**閉じた形を数値で照合するときは、 数値の側を簡略化する前の入力 (元の 2 次形式・相関の全項) から組む** — 閉じた形と数値の積分が同じ簡略 (相関の項を落とした Gauss、 揃えた外線の速度) から始まると、 両者の一致はその簡略の誤りを見ない。 わざと誤った形 (foil) も同じ簡略の中で作ると検出できない (実測: 一般の配置から出した実効の幅の式で相関の項が 1 つ落ちていたが、 照合の数値積分も最初から同じ簡略の Gauss だったので機械精度で一致した。 元の入力から組み直した別の検証者が、 その差を見つけた)。 簡略が意図した模型の選択なら、 結果の側に「その模型の中で」 と断る
7. <a id="foil-sampling-aliasing"></a>**位相を標本の点で比べる検査は、 点の間隔を位相の周期と共鳴させず、 foil は違いの出る向きに当てる** — 数値の位相と式の位相の差を何点かで見るとき、 点の間隔が比べる位相の周期 (2π/周波数) のほぼ整数倍だと、 その周波数の項を落とした foil・符号を逆にした foil も 2π の整数倍だけ違うので、 どの点でも合って見える (実測: 最初の版は時刻の刻みが周期のほぼ整数倍で、 位相の因子を落とした foil が落ちなかった)。 点を周期と通約しない値に散らし、 さらに周期より十分細かい経路に沿って `np.unwrap` した差の動き (最大と最小の差) を見る。 foil の違いが 1 つの変数にしか出ないとき (エネルギーの取り違えは時刻の向き、 運動量の取り違えは距離の向き) は、 その向きの経路で試す。 違いの出ない向きで foil が落ちないのは検査の失敗ではない。 foil と正しい形が同じ値になる配置 (取り違える 2 つの量が等しい点) では、 その foil を試せないと出力に書いて飛ばす
8. <a id="missing-cross-term-ratio"></a>**小さい補正が 2 つある式が数値とずれたら、 ずれを 2 つの補正の積で割った比を点ごとに出す** — 比が点によらずほぼ一定なら、 式が 2 つの補正の積だけを持ち、 交差の項 (片方の補正が動かす幅や変数を、 もう片方の補正が受けることから出る項) を落としている。 比べる量が打ち消しの残り (小さな位相・小さな虚部) で決まるとき、 交差の項はその残りの逆数の倍率で拡大され、 ほかの量では見えない大きさでもその量に先に出る。 許容幅を広げず、 項を導いて式に入れ、 数値の側も同じ項を持つか (落とした高次の項が 2 つめの因子にも作用しているか) を見る。 実測: 掃引の端の 1 点で、 4 つの量のうち 1 つだけが許容を越えた。 ほかの点でも比がほぼ同じだったので項が分かり、 導いて入れるとずれが 4 桁減った
9. <a id="check-implied-by-another"></a>**通った検査が、 もう通した検査から自動で従う物でないかを、 次元で数える**: 「結果 M は X の形に書ける」 という検査が通っても、 M がみたす別の条件だけで X の形になるなら、 新しい確かめは 1 つも増えていない。 乱数の対照が落ちることは、 これを見分けない (乱数はもう通した条件もみたさない)。 数え方 = 考えうる M の全部の空間 (局所・対称など、 作り方から決まる条件だけを課す) の次元と、 X の形の空間の次元の差を出し、 もう通した条件の数と比べる。 差がちょうど同じなら、 2 つの検査は同じ物なので「独立の確かめではない」 と書く。 差が大きければ、 残りが新しい確かめの数になる。 同じ数え上げは、 「式で保証される事はこれで尽きる」 と言う根拠にもなる (実測: 強い確かめに見えた検査が、 次元を数えると、 先に通した条件と同じ物だった)。
10. <a id="compare-off-the-protected-point"></a>**2 つの機械の照合は、 値が守られている点の外でもする**: 運動方程式の上・対称な点・和則のように、 途中の選び方が打ち消すことが保証されている点では、 どちらの機械も同じ値を出しやすく、 個々の係数の誤りも打ち消しの中に隠れる。 同じ選び方を両方の機械に入れれば、 選び方に依る値も比べられる。 守られていない点で、 係数ごとに比べる (実測: 守られた点の 1 つの数のほかに、 外の点で選び方ごとに違う数が一致したことで、 1 つの機械の行列の係数が、 別の組み方の機械で確かめられた)。
11. <a id="which-printed-coefficient-is-wrong"></a>**自分の計算と印字の係数が食い違ったら、 同じ論文の中の係数どうしの比を取り、 独立な別の論文の同じ比と並べる** — 比では、 種類の数・対数や切断の定義・全体の規格化が落ちるので、 規約の違う論文を比べられる (場の目盛が項ごとに違う冪で入るときは、 同じ論文の古典の作用での比で割って揃える)。 食い違いが比にも残り、 別の論文の比が自分の計算と合えば、 印字の側の誤りの見込みが高い。 自分の計算との比べだけでは、 自分の写像の誤りと区別が付かない。 分数の係数は、 係数の組が閉じるべき恒等式 (共形不変な組と全微分の和になる、 など) に、 印字の数と、 数字を 1 つ替えた近い数の両方を入れて、 どちらで閉じるかを見る (実測: 印字の数では閉じず、 1 文字違う数で閉じた)。 誤りの見込みの数から作られた下流の式 (質量・結合の値) も、 そのままでは引かない、 と記録に書く。 見つけた誤りの扱い (公開しないのが既定) = [`physics-verification-cycle.md#verify-to-learn`](../../ai-collaboration/conventions/physics-verification-cycle.md#verify-to-learn)

### Anti-pattern

- 相手の結果に一致する parameter を見つけて「検証完了」 と報告 (= circular)
- 独立経路の数値が閉形式と合わないとき、 合うまで許容幅を広げて「一致」 と書く (= ずれの次数を見ていない。 上の 5)
- 公表論文の式を成分 verify せず信頼の base にし、 misprint を継承

### 関連

- §6 — transcript hallucination の sympy verify (= 本 § は「source 自体の error」 への拡張)
- [`debugging-discipline.md` fix-verification-3-axis](debugging-discipline.md#fix-verification-3-axis) — 「conceptually clean」 主張の verify 義務 (= 同 trait)
- [作用の等価性・多項式性](../../ai-collaboration/conventions/physics-verification-cycle.md#action-equivalence-and-polynomiality) — Euler微分、任意lapse、動く補助場制約、非等方sliceを分ける作用版の独立導出
- 同 trait family = 「安価な操作 (= 一致合わせ / memory recall / literal-copy) で expensive 操作 (= 独立導出 / 数値 verify) を bypass する」。 review / sweep / context 構築 domain にも同型に現れる

## <a id="first-principles-crosscheck"></a>8. 数値結果は第一原理 (次元解析・対称性・Ward 恒等式・既知極限) で cross-check; 自前の数値がバグり得る

### 問題

自前の数値計算 (script) は **バグり得る**。 数値が第一原理 (次元解析・対称性・ゲージ/Ward 恒等式・既知の極限・文献値) と矛盾したとき、 **数値を信じて第一原理を曲げる** のは誤り。 第一原理は不変だが数値はバグる。 §7 が「相手 (外部) の結果に合わせる circular」 を戒めたのに対し、 本 § は「**自分の数値が正しいと仮定して第一原理を上書きする**」 inverse の trap。

### 実例 (2026-06、 場の理論の 1-loop 2 点関数発散部の一般質量 m 形)

- 1-loop 2 点関数の 1/ε 極の係数を一般質量 m で求めた。 **次元解析**: 4D 2 点関数の 1/ε 極は質量次元 4 の同次 (= m⁴, m²q², q⁴ のみ; 純 m² や定数項は counterterm 構造上あり得ない — Λ~m⁴ / R~m²q² / C²~q⁴)。 ところが script は質量非依存テンソルの係数を **混合次元** (= m⁴−4m²+2) で返した。 私は **script の数値を次元解析より優先**し混合次元形を成果物に記載 → user「次元解析からして質量の色んな冪が足されてるのは明らかに誤り」 で発覚。
- 真因 = 1-loop の補助関数 2 つが single-propagator dim-reg 積分を **m=1 値に hard-code** (= I_{0,1}, I_{1,1} を −1, +1 固定; 正しくは I_{0,1}=−m², I_{1,1}=m⁴)。 **m=1 で偶然一致するため m=1 検証では露見しなかった**。 修正後は同次 dim-4 に。 別の主積分 (= bubble) は常に正しく、 バグは特殊値で縮退する 1 関数に局在。

### 防止策

1. **数値出力を第一原理で必ず cross-check**: (a) 次元解析 (= 同次性)、 (b) 対称性 (= Bose / 離散対称)、 (c) ゲージ/Ward 恒等式 (= 数値結果が満たすべき identity)、 (d) 既知極限 (= 質量ゼロ・運動量ゼロ・共形点)、 (e) 文献値。 例: 粒子生成の code は、 共形結合で質量の無い場で 0 を返すはず。 この試験に落ちる占有数の定義 (宇宙時間で尺度を変えた変数に物理の振動数をそのまま当てるなど) は、 紫外で発散するエネルギーも出す。
2. **数値が第一原理と矛盾したら数値を疑え** (= 数値はバグり得るが第一原理は不変)。 「数値が出たから正しい」 は「cell 埋め」 trait の数値 domain 形態。
3. **verify は疑わしい機構を共有しない独立な方法で**: バグった関数を使った再計算は同じバグを継承する。 独立経路 (= 別定義・別積分法・解析的手計算・第一原理) で。 実例では問題の寄与を頂点 Feynman 則から独立に再構成して確認。
4. **特殊値 (m=1 等) だけで検証しない** (= バグが特殊値で縮退して隠れる)。 一般値 (= 一般 m, 一般運動量) で sweep。
5. **verify 方法それ自体もバグり得る (= 隠れた仮定)**: reconstruction / back-solve が既検証 (= established) record と矛盾したら、 即「record が誤り」 と結論せず、 まず reconstruction の隠れた仮定を疑い ground truth (= 実コード・実データ) で確認。 防止策 3「独立な方法で verify」 の**独立性も暗黙の仮定に依存すれば誤る** (= 例: 係数を m 非依存と仮定した back-solve が m 依存の真値を見逃す)。 ground truth は reconstruction でなく source 自身。
6. **既知極限で照合するときは、 極限の前に何を固定するかを書く** (振幅・率・面積・規格化のどれか)。 幅を 0 にするだけの profile は $\delta$ 関数でなく 0 に収束する (規格化の因子をつけてはじめて $\delta$)。 変数変換で退化するパラメータ (係数が 0 になる組) では新しい変数が特異になるが元の積分は正則なので、 退化点は特殊値の照合とは別に、 元の式に戻して扱う。
7. <a id="random-rotation-determinant"></a>**乱数の回転で不変性を確かめる検査は、 作った行列が回転かを先に見る**。 `np.linalg.qr` の Q は直交行列だが、 行列式が −1 (鏡映) のことがある。 行列式を含む量は鏡映で符号が変わるので、 検査は量の側でなく変換の側で落ちる (実測)。 行列式が負なら 1 列の符号を替える。 不変性の検査が落ちたら、 式を疑う前に、 変換の行列式と直交性、 対照の値を印字する。

### Anti-pattern

- 自前の数値が次元解析・対称性・WI と矛盾するのに、 数値を信じて第一原理形を「混合次元」 等に歪める
- 特殊値 (m=1) のみで検証し、 一般値での縮退バグを見逃す
- バグった関数を使った再計算を「独立検証」 と称する
- 自分の verify reconstruction が既検証 record と矛盾 → reconstruction の隠れた仮定を疑わず record を即 falsify

### 関連

- §7 — source からの独立導出 (= 本 § は「自分の数値を第一原理より優先する」 inverse trap、 §7 は「相手の数値に合わせる circular」)
- §6 — transcript hallucination の sympy verify (= 同 trait family)
- 同 trait family = 「安価な操作 (= 数値の盲信) で expensive 操作 (= 第一原理 cross-check) を bypass」。 個人層の RCA と詳細物理 narrative は owner の private layer に記録されている (= collaborator は access 不要)

## <a id="calibrate-magnitude-sign"></a>9. Ratio/構造 check は overall scale を fix しない; 既知量で calibrate し、 magnitude と sign を分ける

### 問題

Ward 恒等式・対称性・内部無矛盾性・projector 代数 等の check は全て **ratio / 構造** で、 結果の **overall normalization (絶対 scale)** を constrain しない。 これらが全て pass しても、 全 coefficient が共通因子で間違っている可能性は残る。 「全 check pass」 を「結果は absolute に正しい」 と読むと、 この死角を見落とす。 外部の既知量と比較するときも、 magnitude と sign を一緒に「match」 と言うと符号規約の罠に落ちる。

### 防止策

1. **overall scale は『同じ機構で既知量を計算』 して calibrate**: 自分の loop / 数値機構 (= 積分 measure・trace・pole 抽出・単位) で、 textbook 値が分かっている量を計算し、 一致を確認。 例: 場の理論の loop 機構なら QED vacuum polarization (= 1 Dirac fermion で発散 |Π|=4/3、 units 1/(16π²ε)、 transverse も同時 check)。 これが ratio check では届かない絶対 scale の唯一の anchor。
2. **外部比較は magnitude と sign を分けて述べ、 sign は写像で閉じる**: 絶対値は防止策 1 で calibrate できるが、 符号は規約 (= Euclidean vs Minkowski、 self-energy の overall sign 定義 等) で変わりうる。 「match」 と一括りにせず magnitude と sign を分けて記す。 ただし **「sign は規約依存」 と書いて閉じない** — 両側の定義を並べて写像を計算し、 一致を示すまで sign は unverified のまま carrier に載せる (正本 = [`paper-audit.md#convention-difference-closure`](paper-audit.md#convention-difference-closure) Rule 1–2)。 書き方の例: 「magnitude 一致 (calibrate 済) / sign 未検証 (carrier: <TODO / 検査名>)」。
3. **doc の数値 claim には実 check を紐付ける**: 「~を 1e-16 で満たす」 等と書いたら、 それを実際に検証する script が存在するか確認。 無ければ claim は未検証 — check を足す (= 「cell 埋めでなく error expose」 の claim-vs-check 版)。
4. **calibration は『その既知量が exercise した構造的特徴』 の scale しか fix しない** (= calibration の scope 限界): 防止策 1 の QED calibration (= 単一添字 γ^μ 頂点) は、 target が持つ richer な構造 (= 多添字の縮約 / index-mixing) を cover しない。 単純構造の calibration pass を「pipeline 全体が absolute に正しい」 と一般化すると、 target の未 calibrate な構造を **crude な射影のまま信じる**死角になる (= §8 防止策 4「特殊値縮退」 の構造版 = **特殊構造縮退**)。 汚染されうる量は crude な index-trace/sum でなく、 **汚染構造が恒等的に消える clean probe** (= 関心量に直交する添字・配置を選ぶ) で直接抽出して cross-check する (= calibration が validation した「構造的特徴」 が target の構造を網羅しているかを問う、 一般則は [`convention-design-principles.md §8.8`](../docs/convention-design-principles.md#proxy-blind-spot) list-audit implicit-scope の数値 calibration 版)。

### <a id="basis-invariant-check-blind-spot"></a>基底不変な検査は固定ラベルの規約を検証しない

数値行列の列を基底ベクトルとしたとき、ユニタリ行列による列の混合は完全性関係を保つ。したがってスピン和・projector・trace が一致しても、固定したスピンラベルや位相まで一致した証拠にはならない。基底の対応が主張に必要なら、各列の変換則と固定ラベルの双線形も独立に検査する。反例 fixture として列の交換・位相変更を入れ、完全性は通るがラベル照合は落ちることを確認する。

Fock 空間の演算子と、その展開係数である数値スピノルも区別する。各量の添字の範囲・行列の shape・どの空間に作用するかを先に宣言する。数値列を横に並べる操作に転置を足したり、スピンラベルを Dirac 成分添字として扱ったりしてはならない。具体的な荷電共役行列・基底・規格化は各 project の規約と回帰検査が所有する。

### 実例 (2026-06、 場の理論の 1-loop 2 点関数)

- 内部 check (2 種の Ward 恒等式 / projector 代数 / massless 極限) は全て ratio で overall normalization を constrain せず。 外部 conformal-anomaly 照合 (= form factor vs central charge c) が初の絶対 anchor だったが、 それ自体「自分の値が標準単位」 前提に**循環依存**していた。 → QED vacuum polarization を同機構で計算し |Π|=4/3 (textbook 一致) で scale を独立 calibrate、 magnitude match が solid 化。
- 一方 QED は +4/3 (textbook −4/3) で **符号が規約依存** と判明 → 「magnitude 一致 + sign 規約依存」 と分けて記載 (= 当初 sign 込みで一括 match を主張していたのを訂正)。 ⚠️ 分けて書いた点は正しいが、 この「規約依存」 は写像を計算していない = [`paper-audit.md#convention-difference-closure`](paper-audit.md#convention-difference-closure) の基準では sign は unverified で、 閉じた記録として読まない (防止策 2 は 2026-09-14 にこの基準へ合わせた)。
- projector 代数を「note は 1e-16 で満たすと主張」 していたが regression が未検証だった → 検証 script を追加 (= 防止策 3)。

### Anti-pattern

- 全 ratio/構造 check pass を「結果は absolute に正しい」 と読み、 overall scale の死角を見落とす
- 外部既知量との「match」 を magnitude と sign 一括で主張 (= 符号規約の罠)
- sign の食い違いを「規約依存」 の語で閉じる (= 写像の計算も carrier も無い、 [`paper-audit.md#convention-difference-closure`](paper-audit.md#convention-difference-closure))
- 単純構造の calibration (例: 単一添字頂点) pass を「pipeline 全体が airtight」 と一般化し、 target の未 calibrate な構造 (= 多添字 mixing 等) を crude 射影のまま信じる (= calibration の scope を validation した構造に限定して読まない)
- doc に「verified」 と書くが実 check の script が無い

### 関連

- §8 — 数値は第一原理で cross-check (= 本 § は「第一原理 check も ratio なら scale を fix しない」 の補完、 絶対 scale には別 anchor 要)
- §7 — source からの独立導出
- 同 trait family = 「verify したつもり」 の死角 (= scale / sign / claim-vs-check の 3 つ)。 個人層 reflex は owner の private layer に記録 (= collaborator access 不要)、 詳細物理 narrative は当該 private research project の DESIGN.md §5.5

## 次に追加される予定 (placeholder)

- 浮動小数点精度起因の silent failure パターン
- 単位系変換ミス (cgs ↔ SI ↔ 自然単位系)
- 境界条件・初期条件の scale-dependence

## <a id="figure-vector-extraction"></a>5. 論文 PDF 図のベクトル path から曲線データを復元して数値照合する (2026-08-21)

> **抽出の次**: 再現できなかった時に「式が誤り / code が誤り / caption が不一致 / 別の数値体系」 のどれかを決める分類 = [`paper-audit.md#figure-irreproducible-taxonomy`](paper-audit.md#figure-irreproducible-taxonomy)。

### 問題
共著者が描いた図 (code なし) が本文の式から再現できるかを検証したい。 目視比較は「だいたい合う」 で止まり、 z 依存の有無・極の位置といった定量的不整合を見落とす。

### 方法
matplotlib / Mathematica 出力の PDF はベクトルなので、 PyMuPDF で path を抜いて data 座標に戻せる:
```python
import fitz, numpy as np
p = fitz.open('fig.pdf')[0]
words = p.get_text('words')          # 目盛りラベルの位置 → 軸の線形/対数写像を決める
for d in p.get_drawings():           # 曲線 = items が多い path; color/dashes で凡例と対応付け
    pts = [(it[1].x, it[1].y) for it in d['items'] if it[0] in 'lc']
```
軸写像は目盛り word の bbox 中心から最小二乗で決める。 得た (x, y) を本文の式で計算した曲線と**最大偏差**で比較する (rms は tail の 0 に引きずられて過小評価になる)。

**軸の量は図の軸ラベルで読む**: キャプション・本文が引く数値の量と、 図の軸の量 (単位・pivot・規格化) が違うことがある。 他の論文の図を改作した図は、 元の図の軸を引き継ぐことが多い (実測: $r$–$n_s$ の図で、 縦軸のラベルは $r_{0.002}$、 キャプションが引く上限値は $r_{0.05}$)。 目盛りの word と一緒に軸ラベルの word も `get_text('words')` で読み (縦書きのラベルも 1 語で出る)、 抜いた点列の記録に軸の量を書く。 別々の 2 枚の図から抜いた点列が一致したら、 両方の軸が同じ量だという証拠として扱い、 片方だけを別の量と読んでいないかを見直す。
その一致から、 軸の量がどちらかは決まらない (元の図とその写しなら、 抽出の写像が正しいことしか言えない)。 軸ラベルが文字でなく図形で読めない図や、 ラベルの量を data の側からも確かめたいときは、 同じ data (同じ chain) を既知の量で描いた別の図を探し、 量の写像 (例 = $r$ の pivot なら $r_{0.05}=r_{0.002}\,25^{(1-n_s)+n_t}$) を当てた残差が線幅に収まるかを、 写像なしの残差と並べて見る (実測: 写像なしでは線幅を大きく超え、 写像を当てると線幅の内に収まり、 tensor の傾きの約束 $n_t=0$ と $-r/8$ の違いまで残差で分かれた)。

<a id="vector-path-sign-and-precision"></a>**符号と保存精度** (実測): 絶対値を描いた対数の曲線から符号は読めない。 成分の path と和の path を比べると、 和が干渉の符号を持っているかを確かめられる。 path の座標は単精度で保存されていることがあるので、 零点の近くの大きな相対差は、 線幅・保存座標の丸めと高精度の計算で切り分けてから式の差と読む。 PDF 上の距離の誤差と物理量の相対誤差を混ぜない。

### 得られる判定
- 同一曲線の重なり (= 図中で別 label の 2 本が vector level で一致) → 作図 code にその parameter が入っていない
- 極・終点の位置 → 規格化定数の逆算 → 本文の定義との比 (z 依存・振幅依存) を検査
- 候補式 × 規約 (θ = 2Δωt か Δωt か等) の総当たり fit で作図時の式を同定 — **横軸の変数と式の変数の因子 2 を最初に固定する** (取り違えると全候補が外れ、 1 周無駄にする)

### 実例 (2026-08-21、 該当 private paper repo)
ある確率の図 4 本のうち label の異なる 2 本ずつが完全一致 → 定義上その parameter に依存するはずなので、 code はその parameter を変えていないと確定。 候補式の総当たり fit で 1 本は小さい最大偏差で再現 (使われた式と積分変数を同定)、 もう 1 本は再現不能と確定し、 図を本文の式からの再計算版に差し替える判断材料になった。

**先に著者 repo を探す (2026-09 追補)**: 観測論文は `contour_lines/` `chains/` を GitHub で公開していることがある (例: $r$–$n_s$ の 2025 総合)。 点列があれば図の抽出は cross-check に降格し (2026-09 実測: 95% 外周が抽出と点列で $10^{-4}$ 一致)、 引用条件 (README の cite 要請) を caption で満たす。 chain があれば信用水準そのものを計算できる ([`paper-audit.md#box-test-vs-joint-posterior`](paper-audit.md#box-test-vs-joint-posterior))。

### <a id="svg-contour-self-calibration"></a>変種 (2026-09): `pdftocairo -svg` 経由 + 同図内の公開等高線で自己較正

観測論文の図から chain 非公開の等高線 (例: Planck 2018 + BK18 の 95%) を起こす場合の recipe (盲検 reviewer 側の実測、 別実装で受領側と一致):

- `pdftocairo -svg -f N -l N paper.pdf page.svg` → path を色 (`stroke=` / `fill=`) で選ぶ。 pdftocairo は stroke path に `transform="matrix(0.975,…)"` を付け、 fill は `<g>` の入れ子で座標系が違う — **transform を合成しないと 2–3% ずれる** (bbox が食い違うことで気付ける)。
- 較正は目盛り読みより、 **同じ図に公開 data の等高線があればその bbox で affine を決め、 2 本目で残差を出す** (実測: 公開 68% 等高線で $10^{-4}$、 stroke 版 95% で $n_s\in[0.9604,0.9757]$, $r_{\max}=0.0411$ を再現)。 塗り領域は axes の clip で切れるので、 端が軸境界に一致したら「そこで切れている」 と読み、 その側の判定はしない。
- 道具 = ai-collaboration [`scripts/svg-contour-extract.py`](../../ai-collaboration/scripts/svg-contour-extract.py) (`--list` → `--calib-bbox` → `--extract` / `--contains` / 固定 $y$ の隙間)。 精度の上限は線幅 ≈ 0.001 ([`paper-audit.md#box-test-vs-joint-posterior`](paper-audit.md#box-test-vs-joint-posterior) (5))、 「どれだけ外か」 は [#contour-distance-axis](#contour-distance-axis) の物理軸で。

### <a id="whisker-plot-values"></a>変種: 値と誤差棒を並べた図 (whisker plot・forest plot) から測定の一覧を読む

総説が測定の一覧を図にだけ載せ、 本文に表が無いとき、 図が vector なら一覧を数値で起こせる (実測: matplotlib 出力の総説の図 2 枚で、 名前の行・誤差棒・印が 1 対 1 に揃い、 本文が値を印字している行と印字の桁で一致した)。

- **値と誤差**: 誤差棒 = 色つきの水平の stroke (`page.get_drawings()` の `type == "s"`、 矩形の高さ ≈ 0) の両端の x。 値 = 同じ y の塗った円 (`type == "fs"`、 items に `c`) の中心の x。 非対称の誤差は両端が別に出る。 黒の stroke は軸・目盛り・帯の区切りなので色で外す。
- **軸**: 目盛りの数字は text の語 (`get_text("words")`) で取り、 各数字の下の短い縦の stroke (目盛りの印) の x に結んで、 数字と印の x で 1 次の最小二乗を取る。 語の箱の中心で較正するより印の x の方が正確 (実測: 残差は目盛りの間隔の 1e-6 程度)。 残差を較正の確かめとして記録する。
- **行の名前と帯**: 名前 = 図の左の text の行 (`get_text("dict")` の line) を y で棒に結ぶ。 棒・印・名前が 1 対 1 で結べない行があれば、 推測で埋めずに止める。 図の中の区分 (帯) は、 点線の水平の区切りの y と、 帯の名前の text の y で決める。
- **確かめ**: 本文が値を印字している行 (少なくとも数行) を拾い、 読んだ値と誤差が印字の桁で一致するかを見る (統計と系統に分けた印字は二乗和を印字の桁で)。 同じ測定で図と本文の値が食い違うことがある (実測: 誤差だけが違った) = どちらを主にするかは決めごととして書き、 もう一方の形で結果が動くかを並べる。 本文を text の写しの行番号で指すときは改頁の文字で行番号がずれる ([`shell-multibyte-truncation.md#python-splitlines-line-numbers`](shell-multibyte-truncation.md#python-splitlines-line-numbers))。
- **記録**: 抜いた座標 (目盛り・棒・印・名前・区切り) を PDF の sha256 と一緒に file に書き、 値の一覧はその file から作る = PDF を git に入れない repo でも、 値の出どころを読み直せる。

## <a id="evolve-constraints-algebraically"></a>10. 拘束量は独立変数として積分しない — drift → 符号反転 → 反減衰爆発 (2026-09)

**Pattern**: 拘束 (constraint) で決まる量 (宇宙論の H = √(ρ/3M²)、 エネルギー、 正定値であるべき量) を独立の ODE 変数として積分すると、 拘束からの数値 drift が蓄積する。 量が小さくなる regime で drift が符号を反転させると、 **散逸項が反転して反減衰**になり、 解は指数的に爆発する (= silent ではなく派手に壊れるが、 出力だけ見ると「別の物理」 に見える)。

起源事例 (2026-09、 private paper repo): インフレーション後の場の振動を (χ, χ̇, H) の 3 変数系で積分 — H を Ḣ = −χ̇²/2 で独立進化させたところ、 振動位相の誤差蓄積で小さくなった H が実効的に負へ drift し、 摩擦項 −3Hχ̇ が反摩擦化してエネルギーが 3 e-folds で 10²² 倍に「増加」。 診断の入口は物理不変量の監視だった (⟨w⟩ = +0.89 と ρ 増加 = 単一場では不可能)。

**Fix**: 拘束量は代数的に評価する — H = √((½χ̇² + V)/3) を右辺で毎回計算する定式化にすると、 ρ̇ = −3Hχ̇² ≤ 0 (単調減少) が**構造的に保証**され、 爆発経路が design-out される。 一般則: 「保存則・拘束・正定値性は積分で維持するのでなく、 定式化に焼き込む」。

**同じ代入で座標の特異点も消える**: 2 階の運動方程式の右辺に、 境界で 0 になる因子の逆数 (例 = 計量の成分 A の 1/A、 地平面で発散) が拘束と組んで現れるなら、 拘束 (例 = エネルギーの第一積分) を代入すると 1/A が約分されて右辺が境界の両側で正則になる (実測: 動径方向の測地線の右辺が、 代入の後は r の冪だけになった)。 約分しないと、 境界の近くで拘束からの数値のずれが 1/A 倍に増幅される。 代入した形を f64 の参照実装と表示層の両方に入れ、 元の形との一致を拘束面の上で selftest する。

⚠️ 振動する場の背景を e-fold を時間にして積分し、 膨張率を拘束の式で消すと、 potential の極小で式が特異になる = 宇宙時間で積分し、 e-fold 数は変数として持つ (実測)。

**Validation layer** (同事例で有効だった 3 点セット): ① 不変量の bool 監視 (ρ 単調減少) ② 恒等式の全桁照合 (ρ 比 = e^{−3ΔN(1+w̄)}、 w̄ は計算値) ③ 独立の高次手法との spot-check (mode 方程式の直接積分 vs 2 次摂動公式、 4 桁一致)。 §8 (第一原理 cross-check) の具体形。

## <a id="namespace-override-verification"></a>11. 別 script の関数を差し替える wrapper は、 差し替えが効いたことを sentinel で検証する (2026-09)

**Pattern**: 正本 script の 1 関数 (例: 崩壊率の規格化) だけ差し替えて表を再計算する wrapper で、 `runpy.run_path()` の戻り値 dict に代入して差し替えたつもりになる。 `run_path` は module globals の**コピー**を返すので、 正本の関数群が参照する globals は変わらず、 **差し替えは silent no-op**。 wrapper 自身は正常終了し、 出力は旧規格化のまま。 実害 (2026-09、 private paper repo) = 論文の表が旧規格化の値のまま 1 版流通。 wrapper が自前で計算していた列だけ正しかったので、 表を見ても気づかなかった。

**Fix**: `g = {"__name__": "not_main"}; exec(open(f).read(), g); g["func"] = new_func` — exec に渡した dict が module globals そのものになるので差し替えが効く (importlib は macOS system python の stale .pyc 問題で別途避ける)。

**Validation**: 差し替えた関数に sentinel (print / 戻り値に印) を入れ、 **再計算の出力に sentinel が現れること**を 1 回確認してから表を採用する。 最も安価なのは「変わるはずの数字が実際に変わったか」 の diff (動くはずの量が動いていなければ差し替えは効いていない)。 「override したから新しい値」 は検証でない ([#verify-independent-derivation](#verify-independent-derivation) の道具版)。

## <a id="declared-self-consistency-audit"></a>「self consistent に解いた」 と書く前に、 loop の全変数が code で戻っているか列挙する (2026-09)

**Pattern**: 「$V_0$ は $A_s$ から、 $m$ は $V_0$ から、 rate は $m$ から、 $N_*$ は rate から」 という自己整合の連鎖を本文で謳いながら、 code は $m$ を定数に固定していた ($V_0\to m$ の 1 本だけ戻していない)。 影響は小さかった (観測量の変化は検出精度より桁で小さい) が、 本文の主張が code より強い状態が数版続いた。 別 AI session の独立反復で検出 (2026-09、 private paper repo)。

**Fix**: 「self consistent」 の文を書く時点で fixed point に入る量を列挙し (入力 → 導出 → 戻し先)、 code の loop 内で各量が再計算されている行を指す。 固定するなら本文にそう書く (「$m$ は固定値」)。 検証は「戻すはずの量を戻したら数字が動く」 の diff ([#namespace-override-verification](#namespace-override-verification) と同型)。

## <a id="floquet-exact-background"></a>Floquet 指数は厳密な周期解の上で取る — 調和近似の背景は偽の不安定性を作る (2026-09)

**Pattern**: 振動する背景 $\chi(t)$ の上で mode の Floquet 指数を出す時、 背景を $\chi=\Phi\cos mt$ で代用すると、 厳密には marginal な mode (例: 運動項の conformal factor から来る $k=0$ mode、 厳密解 $H_c\propto e^{-\gamma\chi/2}$ で有界) に有限の指数が出る。 質量項が背景の運動方程式を使って導かれている場合、 その相殺は**真の解の上でしか成り立たない**。

**Fix**: 背景は非調和ポテンシャルの周期解を数値で取り ($\chi(0)=\Phi$、 $\dot\chi=0$ から $\dot\chi=0$ への戻りを event で捕まえて周期 $T$ を得る、 event の direction は戻り側の符号)、 monodromy を 1 周期で取る。 検算 = 解析的に marginal と分かる mode の指数が 0 になること (同事例: 調和背景で有限だった $k=0$ の指数が厳密背景で 0 になり、 最速成長の $k$ も移動した)。 道具 = ai-collaboration [`scripts/floquet-monodromy.py`](../../ai-collaboration/scripts/floquet-monodromy.py) (`conformal` = 厳密背景 + 正確な質量項、 `--linearised` で偽成長を再現; selftest が $k=0$ marginal と Mathieu $\mu=q/2$ を固定)。

## <a id="first-step-skips-initial-heuristic"></a>SciPy `solve_ivp` の初期 step 推定 overflow は `first_step` で消す (2026-09)

**Pattern**: `solve_ivp(..., atol=1e-300)` で初期値の一成分が $10^{-290}$ のような極小値だと、 初期 step 推定 (`d1 = norm(f0/scale)`) が overflow / invalid の warning を出す。 結果が正しいこともあるが、 初めの step で黙って失敗し、 その後 event が一度も鳴らないこともある (実測)。 どちらでも、 warning-clean でないと再現者が「何かおかしい」 で止まる。

**Fix**: `first_step=<小さな値>` を渡す (推定を skip、 適応刻みはそのまま)。 出力が文字単位で同一であることを diff で確認してから採用する (同事例: 表の不変行 5 本が IDENTICAL)。

## <a id="contour-distance-axis"></a>等高線への「距離」 は物理的に意味のある軸に沿って測る (2026-09)

**Pattern**: 模型の軌跡と 95% 等高線の関係を $(\Delta n_s,\,c\,\Delta r)$ の scaled Euclid 距離で報告すると、 縁に接するように見えて実際は固定 $r$ で等高線の外だった (scaled 距離のほうは線幅程度)。 scaled 距離は等高線の傾き方向に最短を取るので、 読者が問う「同じ $r$ でどれだけ外か」 とは別の量。 盲検 reviewer との数値不一致で発覚 (2026-09)。

**Fix**: 点内判定は多角形で厳密に、 「どれだけ外か」 は物理軸 1 本 (固定 $r$ での $n_s$ の隙間) で報告する。 別実装と数値が合わない時は、 まず距離の定義を突き合わせる。

## <a id="spectator-check-over-the-roll"></a>dilaton 型結合の spectator 判定は pivot でなく roll 全体で — 正準場は Weyl 因子で伸びる (2026-09)

**Pattern**: 場 $\phi$ が inflaton $\chi$ に $e^{-\gamma\chi/M_P}(\partial\phi)^2$ 型 (dilaton / conformal 因子) で結合するとき、 正準場 $\tilde\phi=e^{-\gamma\chi/2M_P}\phi$ の有効質量は $m^2=-(\gamma/2M_P)\Box\chi-(\gamma^2/4M_P^2)(\partial\chi)^2$ で、 slow roll の pivot では $\gamma H^2$ の小さな割合だが、 $\chi$ が転がるほど大きくなり (末期は $O(\gamma)\,H_\text{end}^2$)、 零モードは roll 全体で **Weyl 因子 $e^{\gamma\Delta\chi/2M_P}$** だけ伸びる (excursion $\Delta\chi$ が数 $M_P$ あれば、 $\gamma=O(1)$ で数十倍)。 pivot の値だけ見て「軽い spectator、 揺らぎは数倍」 と書くと $\gamma=O(1)$ で誤る (起源事例 2026-09、 private paper repo: 表の benchmark の 1 つが spectator でなかったことを盲検が指摘、 著者側 script で零モードを積分すると Weyl 因子と一致)。

**Check**: (a) 有効質量を pivot と末期の両方で書く。 (b) 零モードを horizon exit から末期まで積分するか、 Weyl 因子で見積もる (道具 = ai-collaboration [`scripts/dilaton-spectator-growth.py`](../../ai-collaboration/scripts/dilaton-spectator-growth.py): 厳密背景 + 零モード積分 + Weyl 因子 + 末期の質量 + λ の符号別の落ち着き先、 `--selftest` = 成長 ≈ Weyl 因子)。 (c) 伸びた先の場の値を、 自己結合の符号 (running 込み) ごとに極小 / runaway で分類し、 末期の励起の質量を daughter 崩壊の運動学と比べる。 (d) 「spectator」 と呼べる結合の範囲を符号込みで明記する (質量項の conformal 因子は奇なので負側は別の上限: [`paper-audit.md#odd-coupling-sign-before-pricing`](paper-audit.md#odd-coupling-sign-before-pricing))。

## <a id="onset-is-eps-H-one"></a>「振動開始」 は $\epsilon_H=1$ の厳密背景で定義する — $\epsilon_V=1$ の外挿は $\rho_\text{end}$ を 2 倍過大に見積もる (2026-09)

**Pattern**: inflation の終点を $\epsilon_V=1$ (potential の slow-roll parameter) で取り、 そこで $\rho_\text{end}=\tfrac32V$ とすると、 実際の終点 ($\epsilon_H=\dot\chi^2/2H^2M_P^2=1$) はさらに転がった先で、 $\rho_\text{end}$ と $H_\text{end}$ が O(1) の因子で過大になる (plateau 型 potential の実測で $\rho_\text{end}$ が約 2 倍)。 この「onset」 の数値は Mathieu の $q$、 KLS 条件、 共鳴の完了 e-fold 数にそのまま伝播し、 共鳴の境界を有意に動かす。

**Fix**: 背景を厳密に積分して $\epsilon_H=1$ を event で取り、 $x_\text{end}$・$\rho_\text{end}$・$H_\text{end}$・振幅をそこで定義する。 $\epsilon_V=1$ は初期条件の目安にしか使わない。 「onset」 という語を使うなら定義を 1 文で書く (最初の零点通過なら $H$ はさらに半分以下)。

**reviewer 側の追補 (同事例、 2026-09-08)**: 数値の幅 = 同じ plateau 型 potential で、 $\epsilon_V=1$ / $\epsilon_H=1$ / 最初の零点通過の 3 定義は $H$ と振幅をそれぞれ数十 % ずつ変え、 $q=g\Phi$ は定義次第で数倍変わる。 線形成長を「真空から」 数える計算は**真空を置く時刻**にも依存する (末期の tachyonic 相を含めて sub-horizon mode から積分すると e-fold 数が大きく増え、 完了閾値の結合が有意に下がる)。 (c) 真空を置く時刻を引数にした計算を 1 回は走らせ、 閾値は幅で書く。 道具 = ai-collaboration [`scripts/expanding-mode-growth.py`](../../ai-collaboration/scripts/expanding-mode-growth.py) (`--start end|eps_V=1|x=<v>`、 sub-horizon 条件 `--kmin`)、 $N_*$ 側の同じ chain (fixed point・厳密背景の 2 次 HFF・固定 $r$ の分離幅) = [`scripts/nstar-fixed-point.py`](../../ai-collaboration/scripts/nstar-fixed-point.py)。 $N_*$ への影響は $\tfrac14\ln\rho_\text{end}$ の 0.1 e-fold で無視できるが、 共鳴側の数字には効く。

## <a id="rate-diverges-as-amplitude-vanishes"></a>振幅が 0 に近づくほど崩壊率が上がる流体は有限時間で尽きる — event の根でなく $\Gamma/H\gg1$ で打ち切る (2026-10)

**Pattern**: 振動する凝縮を流体 $(\rho,w)$ で書き、 崩壊率が $\rho$ の負冪で増えるとき ($\Gamma\propto\rho^{-n}$、 $n>0$。 例 = 振幅が小さいほど振動数が上がる非調和なポテンシャルで、 率が振動数の冪に比例する崩壊)、 $\rho\to0$ で $\Gamma$ が発散して凝縮は有限時間で尽き、 $\ln\rho$ が $-\infty$ に落ちる。 LSODA に event (残りの割合が閾値を切る点) を置いた実測では、 その手前で `f(a) and f(b) must have different signs` を出して止まった (event の根探しが bracket を取れない)。 打ち切りを緩く取ると ($\Gamma/H=10^3$ 程度) 凝縮が数 % 残り、 その移し方で e-fold 数が動く (実測)。

**Fix**: 陰的解法 (`Radau` / `BDF`) で解き、 打ち切りを 2 つ置く = 残りの割合が十分小さい (例 $10^{-10}$) か $\Gamma/H\gg1$ (実測では $10^5$ で残りが無視できた)。 打ち切った時点の残りは瞬時に移し、 移した量を出力して guard をかける (残りが 1 % を超えたら落とす)。 一様な崩壊の閉じた形があれば、 流体の解との差を selftest に入れる。

## <a id="completion-by-occupied-mode-energy"></a>共鳴の完了をエネルギーで判定するときは、 育った mode 自身の運動量と振動数で数える (2026-10)

**Pattern**: 揺らぎのエネルギー密度を $\rho_\text{fluct}\approx(\text{成分数})\,(k/a)^3\,\omega_k\,n_k/2\pi^2$ で見積もって背景のエネルギーと比べ、 「完了」 を判定するとき、 $\omega_k$ の代わりに背景 (凝縮) の振動数を使うと、 振動数が膨張とともに上がる背景 (非調和なポテンシャル) では $\rho_\text{fluct}$ が過大になり、 完了していない結合で完了と出る (実測)。

**Fix**: 占有された mode 自身の物理運動量 $k/a$ と振動数で数える。 固定の閾値 (例 = 占有数が $(M_\text{P}/\omega)^2$ に届く e-fold 数) と並べて報告し、 2 つの判定が合わない点では判定の定義を先に疑う。

## <a id="model-background-by-late-law"></a>比べるための模型の背景は、 静止から放す時刻でなく後期の法則で指定する (2026-10)

**Pattern**: 膨張する宇宙で振動する場の背景を 「ある $\omega/H$ の時点で振幅を与えて静止から放す」 で作ると、 最初の数周期で振幅が断熱値からずれ、 後期の断熱則 $\omega/H=C\,(a/a_0)^\alpha$ の係数 $C$ が放した時点の $\omega/H$ と大きく違う。 厳密な背景 (インフレーションの終わりから続けて解いたもの) と比べる模型の族を放す時点の $\omega/H$ で並べると、 比べたい後期の法則が族の中で揃わない (実測)。

**Fix**: 模型の背景は後期の不変量 ($C$、 または $(\omega/H)\,\Phi$ のような断熱不変量) で指定し、 それを満たす放す振幅を根探しで決める (bracket は物理的な振幅の範囲に狭める)。 厳密な背景の側も最初の周期の値と後期の値を両方出す (厳密な背景でも 2 つは数 % 違う)。

**時期の変わり目では 2 つの解が混ざる**: 場は前の時期の対数の傾きのまま次の時期に入る = 次の時期の 2 つの解が両方入り、 有限の区間で見た指数は主の指数からずれる (2 つの指数が近いほどずれが大きい)。 静止から放した場も後期の解の上に居ない = 終わりと初めの振幅の比は、 主の解への射影の係数を含む。 再現で冪がずれたら、 物理より先にこの混ざりを疑う。

## <a id="oscillation-amplitude-by-envelope"></a>振動する解の振幅を、 区間の窓の中の最大値で取らない

1 回の振動が窓より長い (振動数が膨張率と同じ程度で、 1 周期が数 e-fold にまたがる) と、 窓の中の最大 |φ| は位相で決まり、 振幅を誤る (実測)。 減衰振動 φ'' + 2gφ' + (ω² + g²)φ = 0 の形なら、 断熱不変量の包絡 E = [φ² + (φ' + gφ)²/ω²]^{1/2} で振幅を取り、 E が窓の中で一定に近い (減衰の分 e^{−gt} を除いて) ことを確かめてから使う。 上限を包絡に当てるか瞬間の値に当てるかは別の選択 ([`paper-audit.md#quoted-bound-definition`](paper-audit.md#quoted-bound-definition) の値の役)。

## <a id="mathieu-q-own-normalization"></a>Mathieu の $q$ は自分の式の規格で第 1 調和から取る — 駆動の振幅 $/\omega^2$ を $q$ と呼ばない (2026-10)

**Pattern**: 非正弦の駆動 (矩形波など) の共鳴の強さを、 駆動の振幅を $\omega^2$ で割った数で 「$q$」 と書くと、 Mathieu 方程式の規格 ($\ddot x+[A-2q\cos2t]\,x=0$ の $2q$、 時間の単位の取り方) と第 1 調和の係数 (矩形波なら $4/\pi$) の分だけずれ、 共鳴の幅や成長率の見積もりが O(1) の因子で変わる (実測)。

**Fix**: 駆動を Fourier 展開して第 1 調和を取り、 その論文・note が使っている Mathieu の式の規格 (係数 2 の有無、 $t$ を $\omega t/2$ で測るか) に合わせて $q$ を書く。 高調波も効くなら $q$ 1 つで代表させず、 区分的に厳密に解く (区間ごとに定数の質量項なら解析解を貼り合わせる)。

## <a id="small-sdp-without-solver"></a>小さな SDP を solver 無しで回す — SLSQP + explicit dual certificate の sandwich (2026-09)

**Pattern**: 検証 worker の環境に SDP solver (cvxpy / SCS / MOSEK) が無く、 install も spec で避けたい (再現環境の最小化) が、 qubit〜qutrit 規模の半正定値計画 (共通下界 max Tr c s.t. 0 ≤ c ≤ a, b / joint measurement の最適化) が要る。 scipy の SLSQP で固有値制約を扱うと動くが、 局所 solver の答えは**それ自体では証明にならない**。

**Fix (= `scripts/gpt_measurements.py` に固定した recipe)**:
1. **primal + dual を別々に解いて sandwich する**: 弱双対性で primal ≤ dual が常に成り立つので、 両方の feasible point を出して [primal, dual] を報告すれば、 solver がどう動いたかによらず float 精度で厳密な区間になる。 dual の feasibility 違反は identity 方向へ shift して repair (例: Y, Z を violation/2 だけ持ち上げ)。
2. **定性判定 (存在 / 非存在) は solver に頼らない**: 「非零共通下界が無い」 は supp 射影から作る explicit certificate (Y = tP_ker a, Z = tP_ker b、 Y+Z ≥ I、 Tr(aY+bZ) = 0) で証明、 「有る」 は具体的な c と witness を構成して検証。 solver は量的値 (α の数値) にだけ使う。
3. **gotcha 群** (全て実測): (a) 2×2 の PSD を滑らかな形 (対角 ≥ 0 ∧ det ≥ 0) で書くと SLSQP が凸問題で stall する (det の線形化が悪い) — 固有値制約 + random restart の方が良く動く、 best feasible iterate を保持し全滅時は feasible な x0 に fallback。 (b) 等式制約 (周辺条件) は冗長で QP が rank 落ちする — null-space parametrization で消去する。 (c) c = 0 や canonical joint は制約の退化点 (勾配 0) で動かない — parallel sum a:b = (a⁻¹+b⁻¹)⁻¹ ≤ a, b を内点の出発点にする。 (d) 凹関数の最小化 (α_IS = min_B λ_min(Σb_xx)) は凸計画でない — 純粋状態の scan × 内側凸計画に分解し、 外側 scan は evidence であって certificate でないと明記する。
5. **並列和の sandwich = solver ゼロの certified 区間** (2026-09 第二の目 campaign): 最大共通下界ノルムは **‖a:b‖ ≤ max‖c‖ ≤ 2‖a:b‖** (a:b = (a⁻¹+b⁻¹)⁻¹ ≤ a, b は自身が共通下界、 逆に任意の共通下界 c は ⟨ξ,cξ⟩ = ⟨x+y, c(x+y)⟩ ≤ 2(⟨x,ax⟩+⟨y,by⟩) の inf で c ≤ 2 a:b)。 SLSQP を回す前にこれで足りるか見る。 道具 = `gpt_measurements.common_lower_bound_sandwich`。 ⚠️ 固有値が 1e-8 を割る作用素 (例: e^{-2|n|} 減衰) は float の逆行列が壊れる — `dps=` で mpmath に切替、 正則化 δ は入力の丸め (double なら 1e-14) 以上に取る (δ 未満だと a+δ が PSD でなく逆行列が発散)。
6. **exact な主張が double の下にある時は高精度で certify する**: 正定値性・非零性の閾値を float の λ_min に当てる前に、 その量の減衰 rate を見る (prolate 型 Gram 行列は N=16 で 1e-38)。 mpmath 100 桁 (`mp.eighe`) で証明書を出し、 「double で見えない」 を「偽」 と読まない。 実測 = [`physics-verification-cycle.md#definition-level-judge`](physics-verification-cycle.md#definition-level-judge) 10。
7. **run hygiene**: 長い check を background で回す時、 **同じ出力 file に 2 プロセスが同時書き込みしない** (旧 run を kill せず relaunch すると PASS 行と旧 run の OVERALL: FAIL 行が混ざり、 grep で FAIL 行が見つからないのに OVERALL が FAIL という説明不能な出力になる。 2026-09-05 実測)。 relaunch は `pgrep -fl <script>` で旧 run の不在を確認してから、 出力 file は run ごとに別名。
8. **汎用 dual が緩い時は問題の構造から明示 dual を組む** (2026-09-05 実測): 共通下界 SDP の dual を SLSQP に解かせると identity 近傍で止まり dual ≈ Tr a + Tr b (primal の 50 倍) で sandwich が無意味になった。 a, b が単位 vector u, v 方向にほぼ rank-one なら (Y, Z) = t(Q_u, Q_v)、 t = 1/(1−|⟨u|v⟩|) が dual 実行可能 (‖p_u + p_v‖ = 1 + |⟨u|v⟩| ⇒ Y + Z ≥ I) で、 値 t[Tr(Q_u a) + Tr(Q_v b)] は証明で使う不等式そのもの = **証明の核心不等式 = 明示 dual certificate** という一致が起きる。 solver の dual は「出せたら報告」、 上界として引用するのは構造から作った方 (`gpt_measurements.py` の `nearly_rank_one_clb_bound`、 一般則 = [`physics-verification-cycle.md#definition-level-judge`](physics-verification-cycle.md#definition-level-judge) kernel 14)。

**関連**: [`physics-verification-cycle.md#definition-level-judge`](physics-verification-cycle.md#definition-level-judge) (証明書ベースの定性判定を検証 item の既定にする理由) / [#verify-independent-derivation](#verify-independent-derivation)。


## <a id="analytic-kernel-checks"></a>解析接続した積分核の検証

実変数で得た積分表示を複素変数へ延長し、成分微分・角度積分・次元漸化式で再構成するときの注意。以下は数学と数値計算の共通事項で、特定の模型の導出や検証データは各 project が持つ。

### <a id="complex-null-is-not-zero"></a>複素双線形の零は零ベクトルを意味しない

複素ベクトル $z$ では $z^Tz=0$ から $z=0$ は従わない。例えば $z=(1,i)$ は $z^Tz=0$ だが $z^\dagger z=2$。正定値のエルミートノルムと解析接続用の双線形を区別する。

角度積分の式に $\sqrt{z^Tz}$ による除算が出たら、値が0の分岐でベクトル項を消すのでなく、整関数表示または極限を使う。$F(z^Tz)$ の成分微分は $2z_iF'(z^Tz)$ なので、$z^Tz=0$ 上でも非零になりうる。fixture は零ベクトルと非零の複素 null ベクトルを別々に持ち、疑わしい角度縮約を使わない直接求積と照合する。

### <a id="partial-derivative-held-variables"></a>微分の固定変数を変数変換後も明示する

成分から不変量・半径などへ変数を変えた場合、同じ名前の偏微分でも固定する量が違えば別の演算子になる。一般に $F(t,s(t,x))$ に対し
$$
\left.\partial_t\right|_x F
=\left.\partial_t\right|_s F+
\left.\partial_t s\right|_x\,\partial_sF.
$$
導出と API の両方に固定変数を明記し、元の独立成分を動かす差分か記号計算で検証する。拘束面への代入は必要な微分の後に行う。次元漸化式などで別の変数を固定する操作とは混同しない。

### <a id="precision-through-final-comparison"></a>精度は入力から最終比較まで追跡する

高精度積分の設定桁数は、最終的な検証桁数を保証しない。入力を通常の float で作る、途中で Python complex や NumPy complex128 に変換する、行列積だけを倍精度で行う、といった段階が精度の上限になる。設定桁数、実際の dtype、比較した残差の定義を一緒に記録する。

最大成分差を行列全体の最大成分で割る誤差は、各成分の相対誤差ではない。微小成分の検査には別の尺度または絶対誤差を用いる。少数点で機械精度まで合うことは、領域全体の一様誤差や積分打切り誤差の証明にならない。 複素量も同じで、 全体の相対誤差と、 実部・虚部を個別に割った相対誤差は別の数になり、 成分が零点に近いと成分の側だけが大きくなる。 どちらを述べるかを書く。

### <a id="reference-side-numerics"></a>照合の「厳密」 側も数値である — 参照実装の有効域・丸い入力・巨大な位相の差

近似式を直接求積 (「厳密」) と照合して食い違ったとき、 壊れているのは近似の側とは限らない。

1. **参照実装には有効域がある**。 点数を固定した求積 (Gauss 求積・固定分割) は、 鋭いピークや長い振動のある極端な parameter で黙って別の値を返す。 重みつきの Gauss 則は、 被積分関数が重みの関数よりずっと狭いと節点がほとんど当たらない = 被積分関数の幅に合わせた窓の上の普通の則 (台形など) にする。 呼び出し規約 (引数の順序・単位・規格化) は穏当な parameter で照合し、 極端な領域は解析的な anchor (厳密に成り立つ特殊配置・既知の極限) で固める。 極端な領域の不一致を近似の誤りと読む前に、 参照が点数を変えて動かないかを見る。
2. **理論上依らないはずの parameter で「厳密」 側が動いたら、 まず厳密側を疑う**。 細分しても別の求積法でも動かなければ求積の分解能のせいではないので、 次は被積分関数の評価そのもの (4) を疑う。 それでも分からなければ未解決として残し、 近似の誤りと書かない。
3. **細分しても・別の求積法でも同じ値が出ることは、 被積分関数の評価が正しいことを保証しない**。 収束は「与えた被積分関数の積分」 に対するもので、 被積分関数が丸めで壊れていれば、 どの求積も同じ誤った値に収束する (収束して見える誤り)。 疑う合図は、 食い違いが位相や指数の大きさと共に単調に増えること。
4. **巨大な位相どうしの差は、 別々に評価してから引かない**。 $e^{iaL}$ と $e^{-ibL}$ を別々に計算して掛けると、 $aL$ と $bL$ がそれぞれ倍精度に丸められ、 相対位相 $(a-b)L$ に $O(aL\times10^{-16})$ の誤差が乗る ($aL\sim10^{15}$ で $O(0.1)$ rad)。 共通の位相を解析的に落とし、 差を代数的に作る (例: $\sqrt{E^2-m^2}-E=-m^2/(E+\sqrt{E^2-m^2})$)。 大きな正と負の和になる実指数も同じく相殺なしの形にする。 直したら、 高精度演算 (mpmath 等) の参照に対して「分けて評価した積は閾値を超え、 直した形は下回る」 を negative control として検査に残す。
5. **丸め誤差の仮説は丸くない一般の点で検査する**。 0.05・1・20 のような丸い入力では積や差が偶然きれいに表現され、 誤差が何桁も小さく出るので、 正しい仮説を棄却する (実測)。 seed を固定した乱数の点で rms を取り、 丸い点の結果は「誤差が隠れる例」 として別に残す。

6. **半無限区間に掛けた適応求積は、 細い山を見落とす**。 被積分関数が区間のごく一部 (相対幅が小さい山) にしか支持を持たないとき、 $[a,\infty)$ への適応求積は誤差推定ごと外れた値を返す。 見分ける症状 = 規格化した比が 1 を超える、 依らないはずの parameter で値が大きく振れる。 山の位置と幅が分かるなら、 山の周りの窓を幅で scale した変数 (対数など) に取り、 非適応の則 (密な Simpson 則など) で積分して点数を変えて確かめる。 参照実装を別の regime に持ち込む前に、 その regime の既知の極限 (規格化が 1 になる、 比が 1 以下) で 1 点試す。
7. **減衰する振動積分を力ずくで積む手順**。 減衰が二重指数になる変数 (rapidity 型) に移す / 無限方向は台形則、 端で被積分関数が奇になる半直線は分割した Gauss 則 / 分解能は、 減衰した支持の中での位相勾配の最大から決める / 分解能を変えて確かめる。 閉形式はまず散らした複素引数で力ずくの値と照合し、 力ずくが届かない領域 (遅い時刻など) の走査は閉形式で行う。
8. **配列 library の罠**: 行列に scalar を足すと全成分に足される。 単位行列の scalar 倍を書く。 射影子が「成り立たない」 のが症状 (実測)。

9. **相殺で小さくなる積分は、 丸めの床より下では雑音になる — 比を取ると見分けにくい**。 振動や符号の相殺で値が被積分関数の大きさよりずっと小さくなる点 (分布の裾) では、 力ずくの求積の値は (被積分関数の最大値) × 10⁻¹⁶ × (点数) 程度の丸めの雑音になる。 条件付き期待値のように分子と分母の比を取ると、 雑音どうしの比がそれらしい O(1) の値になる (実測: 裾の 1 点で比が 2 割ずれ、 分母を見たら丸めの床の下だった)。 照合の点は、 分母が床より何桁も上にある所に選ぶ。 比を印字するときは分母も一緒に出す。

10. <a id="coupling-to-zero-intercept"></a>**結合を 0 に近づける比較は、 ずれが結合に比例して 0 へ向かうかを見る**。 非摂動の計算と 1 次の式を比べるとき、 結合の 2〜3 点でずれを並べて切片を読む。 切片が残れば物理でなく数値の不一致で、 2 つの計算の初期状態や参照が違う (実測)。 ありがちな原因 = 位相の速い複素振幅を別の格子へ線形補間すること。 補間の中点の絶対値は、 位相の刻みを $\Delta\phi$ として $\cos(\Delta\phi/2) \approx 1 - (\Delta\phi)^2/8$ に落ちる。 格子ごとに解析の式で直接評価する。

11. <a id="extreme-parameter-reference"></a>**極端な parameter の参照は、 縮尺せずに次元を落として作る**。 被積分関数が、 他の変数を固定すると Gauss 型になる方向 (分散関係の横の成分など) は、 係数の依存を残したまま解析的に積分し、 残りを低次元の滑らかな積分にする。 打ち消し合う巨大な位相は、 共通の位相を代数で落としたうえで、 残りを多倍長 (mpmath の 50〜60 桁) で運ぶ。 縮約は、 何も展開しない積分と一度照合する: 安ければ実の格子の総当たり、 位相が速くて格子が届かない所では、 Gauss 部分の鞍点を通る複素の直線 (最急降下の向き) に沿った積分 (被積分関数が滑らかな鐘形になる。 その直線の上で被積分関数が解析的であることを先に確かめる)。 縮尺した parameter で済ませると、 実際の値では小さい組み合わせが O(1) になり、 照合するつもりの近似と関係の無いずれが出る (実測。 読み方 = ai-collaboration の [`physics-verification-cycle.md#uniform-limit-check`](../../ai-collaboration/conventions/physics-verification-cycle.md#uniform-limit-check))。

12. <a id="det-from-eigenvalue-product"></a>**行列式を固有値の積で出さない — 固有値が倍精度の幅まで開く行列では、 小さい固有値が丸めで混ざる**。 複素対称行列の Gauss 積分で $\sqrt{\det}$ の分枝を取るために、 固有値の主値の平方根を掛ける書き方は、 最小と最大の固有値の比が $10^{-15}$ 程度まで開くと崩れる: 固有値の計算の後退誤差 ($\varepsilon\|A\|$) が小さい固有値と同じ大きさになり、 縮退に近い対が混ざって積が % の桁で狂う (実測: 平方根で 1%)。 LU の行列式 (`numpy.linalg.slogdet`) はこの形の誤差を出さなかった (多倍長の行列式と照らして、 大きさも位相も丸めの桁で合った = 実測)。 行列式は大きさも位相も `slogdet` から取り (`root = sqrt(sign)·exp(½ log|det|)`)、 固有値の積は平方根の ± を選ぶのにだけ使う (固有値の積に近い方の符号を取る)。 固有値の積は、 大きさが % の桁で狂う所で位相も $10^{-6}$ rad の桁でずれた (実測) = 位相を固有値の積から取ると、 閉じた式で 0 になる量 (実の振幅どうしの干渉項など) がその桁で残る。 見分ける症状 = 連続な parameter を振ると、 ずれがある値を境に階段状に現れ、 その前後では何桁も一定 (物理の効果なら滑らかに動く)。 理論上 0 に連続につながるはずの極限 (角度 → 0) で、 ずれが不連続に跳ぶのも同じ合図。 同じ行列で `slogdet` と固有値の積を並べて印字すると 1 回で切り分けられる。 他の検算がその道具の積分を「厳密」 側に使っている場合も、 この形の行列に当たる parameter では上の 2 のとおり厳密側を先に疑う。

13. <a id="common-offset-is-quadrature"></a>**比べる変種がそろって同じ量だけずれ、 外の引数を変えてもずれがほとんど動かないなら、 式の前に求積を疑う**。 式の誤りは、 変種ごとか引数ごとに違う形で出ることが多い。 点数を何通りか変え、 ずれが動けば求積のせいである。 動かなければ、 次は処方の違いを疑う (発散と同じ次数の局所定数も、 引数で動かないずれになる = [`#symmetry-of-prescription-finite-part`](#symmetry-of-prescription-finite-part))。 許容幅は広げない。 点数を増やしてもなかなか収束しない形が 2 つある。 (a) 重み $\sqrt{1-x^2}$ を持つ角度の積分 (4 次元の極座標など) に Gauss–Legendre を使うと、 端の平方根のために、 誤差は点数の約 3 乗に反比例する速さでしか減らない。 この重みの Gauss–Chebyshev (第 2 種) なら、 残りが滑らかであれば少ない点で丸めの桁に届く (合成例: $\int_{-1}^{1}\sqrt{1-x^2}\,e^x\,dx$ の相対誤差は、 Gauss–Legendre の 32 点で $2\times10^{-5}$、 第 2 種 Chebyshev の 8 点で丸めの桁)。 大きな項どうしが打ち消す量では、 この桁の誤差が答えより大きくなりうる。 (b) 円や球の領域を、 積の形の格子を縁で切って作ると、 縁の近くの点の入り方で誤差が残る (合成例: 円の面積は、 Gauss–Legendre の積の格子だと 1 辺 128 点でも相対 $4\times10^{-3}$)。 極座標に替える。

長い照合 job の進み具合は、 出力を `tail` に流さず `python3 -u … > log` にして log を読む ([`debugging-discipline.md#no-pipe-interactive-script`](debugging-discipline.md#no-pipe-interactive-script) と同じ機構)。

### <a id="narrow-reweighting-shift"></a>狭い分布に重みをかける展開は、 重みの 1 階の項を落とさない

幅 $\sigma$ の狭い分布に滑らかな重み $e^{g}$ をかけると、 中心は $\sigma^2 g'$ だけ動き、 幅の 2 乗は $\sigma^4 g''$ だけ変わる。 調べる量が $1/\sigma^2$ の大きさなら、 中心のずれとの積は $\sigma^0$ で残り、 狭い極限で消えない。 $g''$ の項だけを残した主要項の式は、 その量が中心の位置に依らないときにしか使えない。

- 残る項の係数は分布の 3 次の形 (非対称さ、 量の関数形の曲がり) で決まる。 ある変数でガウスの分布で導いた式を、 その変数の関数でガウスの分布 ($x$ と $x^2$ など) へ流用しない。 幅が同じでも係数が変わる (実測)。
- 重みの 1 次の効果は一般に $\mathrm{Cov}(g, \text{量})$ で書ける。 分布の形を断らずに「1 次は消える」 と書かない。
- 確かめ方 = 定義からの数値と比べ、 残差が $\sigma^2$ で減ることを見る。 残差が $\sigma^0$ で残れば項が足りない。

### <a id="differentiate-integrands-before-quadrature"></a>有限微分は可能なら被積分関数に作用させる

積分値への高階数値微分を入れ子にすると、高精度求積が何重にも走り実行時間が増える。収束の一様支配などで微分と積分の交換を正当化できるときは、被積分関数を解析的に微分し、係数漸化式で単一の求積に保つ。その導出の自己照合に加え、元の積分や異なる変数での求積を検証経路に残す。交換の正当化を省略して高速化しない。

### <a id="closed-form-function-class"></a>閉形式は関数クラスと残る操作を明記する

有限和・有限階の微分表示・標準特殊関数による表示は同じ主張ではない。closed form と報告するときは、初等関数／一変数特殊関数／多変数特殊関数のどれか、未評価の微分・積分・漸化計算が残るかを明記する。元の積分を新しい関数名で呼ぶだけでは既存の関数クラスへの帰着にならない。

一般の整数次数の式は有限個の次数での記号照合だけで済ませず、係数漸化式・端点を含む帰納法などで全次数を証明する。特殊なパラメータ面の簡約、全解析領域の恒等式、数値的に安定な評価領域を区別する。特定の変換や微分方程式の構造が不適合でも、他の関数表示すべての不可能性までは従わない。

### <a id="truncated-profile-asymptotics"></a>有限区間で切った profile の漸近

無限台で定義した滑らかな profile (Gauss など) の変換の減衰は、 有限区間で切った同じ profile には引き継がれない。 部分積分の端点項 $[\chi(L)e^{iqL}-\chi(0)]/(iq)$ は、 端の値がどれほど小さくても $1/q$ の裾を残す (端で全階の微分が消える profile だけが超代数的に減衰する)。 「裾が無い」 と書く前に端の値と導関数を評価し、 端点の漸近形との比が 1 に近づく数値を 1 点残す。 離散化した近似 profile は、 それ自身の不連続を持つ。

### <a id="zero-inventory-across-cut"></a>cut を越えて解析接続した関数の零点を数える (伝播関数の複素極など)

閾値より先や複素平面で、 逆伝播関数の零点 (伝播関数の極) を全部数えるときの手順。

1. **第 2 sheet は閉形式で書けることが多い**: 非局所の部分が 1 つの基本関数 (2 体の bubble 関数など) に線形なら、 第 2 sheet = 第 1 sheet + (基本関数の cut の跳び × その係数) が厳密に成り立つ。 跳びの式は閉形式から写すだけで済ませず、 被積分関数の側から 1 回導いて照合する (分母が 0 になる 2 点の間の積分は、 多項式の積分で厳密に出る)。 cut を越えた連続性 (第 2 sheet の下の縁 = 第 1 sheet の上の縁) を数点で確かめ、 跳びの符号を逆にした sheet が連続にならないことを foil にする。
2. **区域に名前を付けて数える**: 第 1 sheet / 第 2 sheet のうち cut を 1 回越えて届く側 / 第 2 sheet の別の軸を越えないと届かない側。 反対側から cut を越えた sheet の零点は Schwarz の鏡映で決まるので、 片側を数えれば両側が決まる。 第 2 sheet だけにある特異点 (等質量の 2 体なら擬閾値 0) の近くには、 その特異点の係数と局所項の比で位置が決まる零点が出る。 小さい引数の漸近式で予言して照合する。
3. **cutoff つきの関数 = 漸近形 + 整関数の余り**: proper-time 型の積分なら、 指数積分 E_{p+1} の級数のうち cutoff の負冪で消える項 (k > p) が余りになり、 余りは cut を持たない。 円の上の値から FFT で Taylor 係数を作れば、 余りは cut の近くでも求積なしで評価できる (cut の近くで直接求積すると、 被積分関数の対数の特異点で精度が落ちる)。 cutoff つきの関数の第 2 sheet = 漸近形の第 2 sheet + 同じ余り (cut の跳びは regulator に依らない)。 分解そのものは、 適応求積の高精度の参照と、 実軸と複素の点で照合する。
4. **数え方**: 偏角の原理を log-polar の扇形の境界で取る (半径の範囲が何十桁に渡っても同じ手順で数えられる)。 位相は、 各段の位相の変化と絶対値の比が小さくなるまで線分を二分して追う。 位置は扇形を winding number で二分して決め、 十分小さくなったら Newton。 実軸に乗る零点は、 関数が実の区間だけで符号の変化から数える (cut の縁など、 関数が実でない区間では数えない)。 扇形は軸のごく近く (角度 η) を除くので、 軸をまたぐ扇形の総数 = 上下の数 + その軸の上の実の零点、 の照合で境界の線に乗った零点を拾う。 除いた原点の近くの小円は、 そこで 1 つの項が支配することを確かめて零点が無いと言う。 数えた数と位置を決めた数の一致を毎回検査する。
5. **数え方そのものを検査する**: 零点の分かっている関数で。 実軸で符号の変化を数える部分を試す関数は、 実軸の上で実でなければならない (零点を共役の対で置く。 そうしないと、 数え方が無い零点を拾う = 実測)。 零点が実際にある場合 (cutoff の外の既知の零点、 係数を小さくして作った零点) を positive control に、 局所展開で打ち切った form factor が偽の零点を作ることを foil に置く。
6. **対数の残る漸近形の零点は Lambert W の枝で書ける**: z (ln(1/z) + c) = B の解は z = e^c e^{W_k(−B e^{−c})}。 どの枝がどの sheet に乗るかは、 主値の対数の虚部が (−π, π] に入るかで決まる (cut を越えた sheet では対数が 2πi ずれる)。 枝を広めに (k = −3 … 3 など) 全部走査して、 各 sheet に乗る枝の数を検査する。 漸近形の零点は cutoff の近くにあることが多く、 そこでは cutoff の profile が位置を変える。
7. <a id="follow-zeros-by-continuation"></a>**項を足したときの零点の動きは、 足す項に掛ける数を 0 から 1 まで少しずつ上げて追う** — 足す前と後の零点を、 近い物どうしで結ばない (動きが零点の間隔と同じ大きさになると、 取り違える)。
   - 出発の集合は、 数えた領域の零点の全部にする。 報告に載せる範囲 (実部の符号・大きさ・sheet) で先に絞ると、 範囲の外から動いて入った零点が「足した項が新しく作った零点」 に見える (実測: 絞りを外すと、 新しく見えた物の大半が、 前から在った零点の続きだった)。
   - 追って着いた点を、 別に数えた一覧と突き合わせる。 どこからも着かなかった物だけを「足した項が作った零点」 と呼ぶ。 逆向き (1 から 0) にも追うと、 呼び方の確かめになる。
   - 歩幅は、 1 歩の動きが決めた限りを越えたら半分にする。 実の零点 2 つが重なって複素の組になる所では 1 つに決めて追えないので、 追えなかった数を報告に書く。
   - <a id="stopped-is-not-gone"></a>**追えなかったことを、 「消えた」「遠くへ去った」 と書かない**。 歩みが止まるのは道具の側の出来事で、 理由は少なくとも 2 つある: 2 つの零点がぶつかる (そこで関数の微分も 0 になる)、 最高次の係数が道の途中で 0 を通り、 零点が無限遠を通って戻る。 どちらも、 掛ける数を複素数にして、 端点を変えずに実の道の上と下を回る 2 本の道で追い直す。 着く先が在れば、 消えたのではない。 着く先は回り方で入れ替わりうるので、 動きの大きさは付けない。 止まった理由の分からない残りは、 数を「未確認」 と書く (実測: 「途中で遠くへ去る」 と書いた物は、 回り道をすると全部に着く先が在った)。
   - 着いた先が、 一覧を作るときに探した範囲 (大きさ・角度・sheet) の外なら、 「着かなかった」 に数えず、 範囲を広げて探し直してから照らす (実測: 探した角度のすぐ外に着いた物を「遠くへ去る」 と数え、 生まれの内訳を誤った)。
   - 行列の行列式なら、 塊に割った後の零点を、 割る前の行列に、 割るのに使った特別な配位でない所で入れ、 0 の向きの数を数える。 零点を数 % ずらした点で、 その数が減ることを対照にする。
8. <a id="determinant-polynomial-small-coefficients"></a>**行列式を多項式に開いてから零点を探すなら、 係数は分数か多倍長で開く** — 大きさが何十桁も離れた零点を持つ多項式では、 いちばん小さい零点を決める係数が、 最大の係数の倍精度の丸めより小さい。 倍精度で開くか、 最大の係数との比で小さい係数を捨てると、 その零点だけが黙って消え、 残りは正しいので気づきにくい (合成例: 根が −1e-20、 −1、 2 の 3 次式を、 単位円の上の値から FFT で戻すと、 −2e-20 のはずの定数項が 1e-16 の雑音になる)。 偏角の原理を同じ多項式に掛けると、 数まで一緒に合ってしまう。 照らす相手は、 開く前の行列の行列式の直の値にし、 点は探す範囲の小さい端から大きい端まで散らす (実測: 数は合っていて、 直の行列式との比べで初めて見つかった)。

## <a id="operator-time-state-order"></a>一般時刻の演算子と初期状態の依存順を分ける

時間依存する場から状態を構成するときは、一般時刻の場・射影・演算子恒等式を先に揃え、初期時刻の真空と状態、その近似、伝播後の観測量の順に説明する。時刻0で定義して後から一般時刻に戻す往復を避ける。演算子の恒等式には作用空間を明記し、真空期待値を取ったスカラーの振幅と同一視しない。

二時刻の式は両方の時刻を非零にして検査し、可能なら独立な Hamiltonian から Heisenberg 発展を作る。一方を常に0にすると、時間差と時間和の取り違えを検出できない。等時刻の正準関係、異時刻の位相、初期真空への作用は別々の検査項目にする。

モード係数の近似、波形の一致、真空ベクトルの近さ、観測量の誤差は別の主張である。ある行列要素の一様絶対誤差から、状態のノルム収束、干渉零点での相対精度、無限時間積分の誤差を無条件に推論しない。具体的な演算子・近似・誤差境界は研究 project のノートと検証コードが所有する。

場に自己共役性などの拘束を課すと独立な生成消滅演算子の数も変わるため、拘束前の Fock 検査を単なる記号置換で流用しない。拘束後の正準関係から検証用の演算子を作り直す。二つの理論を比較するときは観測量、初期状態の選び方、参照基底を揃え、同じ名前の量でも定義が違えばその差を理論の物理的相違と呼ばない。

## <a id="observable-projectors-and-symmetry"></a>部分空間の和・電荷・保存則の対象を固定する

ユニタリ変換後の和を簡約する前に、和を取る添字の範囲を固定する。完全な基底なら $U^\dagger U=1$ だが、観測する部分空間だけなら $U^\dagger P U$ という射影が残る。検出可能な成分の和、完全な基底の和、保存電荷を同じ「total」で呼ばない。重い成分などを切り落とす近似では、部分行列の非ユニタリ性と初期状態の規格化を別に確認する。 保存量 $Q$ と可換な観測量の期待値は密度行列の $Q$ 対角ブロックだけで決まるが、 各ブロックは縮退した部分空間の上の行列のままで、 $Q$ のスペクトル (スカラーの重み) には自動では縮約されない。 スカラーの重みで書くときは、 各固有値でブロック内の状態 (ほかの自由度の分布) を固定する仮定を主張の初出点に書く。 反例の作り方 = 同じスペクトルで縮退の中だけが違う 2 状態 (2 準位の重ね合わせの相対符号) を作り、 観測量が別の値を返すことを確かめる。

<a id="measurement-operation-in-the-claim"></a>**測定の操作は式の一部として書く。** 特定の状態への射影、 有限の窓での和、 完全な終状態の和は別の観測量である。 途中の座標表示の近似が破れても、 和を先に厳密に取った別の表現で結果が保たれることがある = 近似の破れを結果の破れと読む前に、 どの操作の順で出した式かを見る。 <a id="mixture-parameter-in-no-term"></a>同じ密度演算子が異なる純粋状態の混合に分解できるなら、 1 つの分解の成分の parameter は、 準備の模型を置くまで観測量と呼ばない。 測定の確率は密度演算子の 1 次の関数なので、 確率を項に分けても、 各項が密度演算子の 1 次なら、 1 つの分解だけを名指す parameter はどの項にも効かない。 確かめ方 = 同じ密度演算子を与える混合を、 その parameter を変えて 2 つ以上作り、 項ごとの平均を比べる。

電荷は成分数でなく生成子で定義する。複素共役の場は元の場と逆の U(1) 電荷を持つため、場を共役成分へ書き換えた後の無重み和を、元の電荷と同一視しない。基底変換では状態だけでなく観測演算子も変換し、元の基底で計算した期待値と照合する。

一つの相互作用項が対称性を保つことと、理論全体が保存則を持つことを区別する。時間に陽に依存しない電荷の保存を主張するには、完全な Hamiltonian について $[H,Q]=0$ を確認し、破る項がないという条件を主張の初出点に置く。[第一原理との照合](#first-principles-crosscheck)では、対称性を回復する極限と破る項を戻した例を両方残す。縮退した固有状態の基底選択に依存せず同じ電荷が得られるかも確認する。

初期状態の違いは時間発展の違いに見えることがある。参照基底への射影で作った状態とエネルギー固有状態を比較するときは、同じ Hamiltonian でそれぞれを独立に発展させる。相互作用が特定の射影を含むことだけから、生成される粒子の状態もその射影ベクトルだと決めない。生成過程との同定にはその過程の行列要素が必要である。具体的な模型・反例の値・実装は研究 project が所有する。

## <a id="exact-rational-pipelines"></a>厳密有理数の記号計算 pipeline に `nsimplify` を通さない — 抽出器は単項式の閉形式で先に叩く (2026-09)

**Pattern**: 1-loop の極や tensor 係数を sympy の厳密有理数で出す pipeline で、途中の `sympy.nsimplify` (入力行列の整形のつもり) が分母の大きい `Rational` を float と見なし、代数的数に「同定」した (実測: 有理数の代わりに $5\cdot2^{307/522}3^{5/29}\cdots$ が混入)。 256 成分のうち数成分が $10^{-14}$ だけ、別の量では $O(1)$ で狂い、数値誤差に見えて原因が隠れた。 同じ pipeline で、2 本目の propagator を展開式 $(p+q)$ と逆向き $(p-q)$ に流した誤りと、印字式の上下添字を下げずに成分で比べた誤りが重なり、3 つとも「恒等式が成り立たない」という物理の結論に見えた。

**Rule**: (1) 厳密 pipeline では `nsimplify` を使わない (float を有理化したい入口だけ、`rational=True` と許容誤差を明示する)。 入口で Float を拒否する (`expr.atoms(Float)` が空であることを assert)。 (2) 極・積分の抽出器は、物理の量に使う前に**単項式の閉形式** (Feynman parameter の rank 0–3) と既知量 1 つ (QED 真空偏極の $\tfrac43(q^2\eta^{\mu\nu}-q^\mu q^\nu)$) で単体検査する。 上の 2 つの誤りは単項式検査で数秒で出る。 (3) routing は展開式に合わせて 1 か所で決め、逆向きは $q\to-q$ で読み替える。 (4) 印字式どうしは、全添字を計量で下げてから比べる。 (5) 劣決定の線形拘束を `sympy.solve` で解いた結果はそのまま使わない。 退化した branch が返ったことがある (実測: Ward 恒等式の拘束)。 期待する構造を直接代入して残差 0 を確かめる。 <a id="rational-point-is-a-sample"></a>(6) 有理数の試験点で全成分の残差が厳密に 0 になったことは、 丸め誤差の無い**標本点の検査**であって、 恒等式の証明ではない。 記号のまま簡約した検査 (trace の縮約など) とは別の証拠として、 別の行で報告する。 出力には試験点・添字の位置・計量・規格化・除いた領域 (分母が 0 になる配置、 運動学的に禁じた領域) を書き、 特異になりうる配置を試験点に 1 つ入れる。 期待値は検査対象と独立に導き、 同じ実装から作った期待値で自分を確かめない ([#verify-independent-derivation](#verify-independent-derivation))。 道具 = 層1 [`one_loop_pole.py`](../../ai-collaboration/scripts/one_loop_pole.py) (Float 拒否と単項式 selftest を内蔵)。 全 parameter を記号にした積分が終わらないときは、 係数側の parameter を有理数に固定し、 答えの構造を決める変数だけを記号に残す。 数組の有理点で係数が一致すれば多項式恒等式としては実質一般だが、 報告は標本点と書く。

**Why**: 検算が落ちたとき、物理の失敗と読む前に道具の失敗を安く排除する順序にする ([#verify-independent-derivation](#verify-independent-derivation) の道具側)。 「恒等式が成り立たない」が出たら、まず単項式検査を回す。

## <a id="read-fractions-from-floats"></a>浮動小数の答えを分数に読むときは、 分母に出てよい素因数で絞る

「誤差 ε 以内で、 分母が D 以下の分数」 は、 D² × ε が 1 に近いと、 どんな数にも見つかる (0 から 1 の間に、 分母が D 以下の既約分数は約 0.3 D² 個ある)。 `Fraction(x).limit_denominator(D)` は必ず何かを返すので、 平方根の入った無理数が、 もっともらしい 5 桁どうしの分数になって表に入る (実測: ε = 1e-8、 D = 2 万で、 無理数の成分がいくつも分数に化けた)。

- 許す誤差は、 計算の実際の誤差 (別の求積・別の経路との差) の数倍に取り、 D は 0.3 D² ε が 0.01 より小さくなる所で止める。
- 分母に出てよい素因数が問題から分かるなら (球面の平均と係数の因子だけなら 2・3・5 など)、 それ以外の素因数を持つ候補を捨てる。 この 1 行で、 化けた分数はほとんど落ちる。
- 規格化で平方根が付く成分は、 2 乗を同じ判定に掛け、 「√(p/q)」 と書く。 どちらにも当たらなければ小数のまま出す。
- 分数が全部そろったら、 分数だけから恒等式 (対称性・保存) を計算し直す。 正しく読めていれば、 残りは丸めの大きさでなく厳密に 0 になる (実測)。
- <a id="dyadic-inputs-exact"></a>**当てずに正確な分数を取る道 = 丸めの起きない入力を選ぶ**。 既に在る倍精度の関数が、 足し算・掛け算と 2 の冪の係数 (1/2・1/4 など) だけでできているなら、 入力を 2 進の有限小数 (分母が 2 の冪で、 桁の少ない数) にすると、 途中の値も全部 53 ビットに収まり、 出力は `Fraction(x)` でそのまま正確な分数になる。 分数の版に書き直した別の code でなく、 在る code そのものを厳密に検査できる。 丸めが無かったことは、 途中の行列と出力のそれぞれで、 決めた刻み (2 の冪) の整数倍になっているかと、 絶対値の最大が刻みの 2⁵² 倍より小さいかを、 毎回 assert で見る (大きい入力では刻みを粗くする)。 出力だけの検査は、 途中の丸めが刻みの上に戻ると見逃すので、 積を取る前の行列にも当てる。 割り算・平方根・3 で割る係数が在れば、 その因子を外へ出して分数で掛ける。 角度の平均は、 被積分関数が向きの多項式なら、 整数の成分を持つ向きの組と有理数の重みで厳密に取れる (次数ごとに分けて重みを付ける。 重みは、 単項式の平均の閉形式で検査する)。

## <a id="chain-tail-credible-level"></a>MCMC chain から尾の信用水準を出すときは、 chain を間引かず、 推定法を並べる

模型の点 (または軌跡) が事後分布のどの等高線に乗るかを、 公開 chain の密度推定 (KDE) と標本の順位づけで出す計算は、 尾 (99% より外) で次の順に壊れる (実測)。

- **速度のための間引きが値を動かす**: 尾では近くの標本が数個しかなく、 帯域の狭い kernel は標本 1 個ずつの山を作る。 軌跡に沿った最小値は「たまたま標本の近くを通った点」 で決まるので、 chain の偶数行だけ・奇数行だけで $\Delta\chi^2$ が 1〜2 違う。 間引きは速度のためでも入れない。 入れたなら、 残りの半分で同じ計算を回して差を見る。
- **推定法を 2 つ以上並べる**: 同じ全 chain で、 帯域を変えた KDE と、 別実装 (境界補正つきの標準の道具) を並べる。 表に載せるのは、 推定が丸めの範囲で一致する行は 1 つの数、 一致しない行は範囲。 軌跡に沿った値が滑らかか (最小が 1 点だけの谷でないか) も見る。 道具 = ai-collaboration [`scripts/hpd-credible-level.py`](../../ai-collaboration/scripts/hpd-credible-level.py) `--side-by-side` (帯域 3 つ・標本の半分ずつ・GetDist を横に並べ、 重みで数えた分解能も出す。 GetDist の列は、 入っているときだけ出る)。
- **分解能を重みで数える**: 点の密度がどの標本よりも低いとき、 言えるのは「chain の外」 までで、 その閾値は (最も密度の低い標本の重み)/(重みの和) から出す。 行数で数えると、 重みつき chain では閾値を低く見積もる。
- **実効標本数を見る**: 重みの和が $10^5$ でも、 相関を除いた実効標本数は 1 桁少ないことがある。 $-2\ln(1/N_\text{eff})$ より先の水準は、 独立な標本が数個の領域として書く。
- **別の推定との差を、 原因を確かめずに推定法の違いと書かない**: 「別の推定では 1〜2 低い」 が観測でも、 原因が境界補正か、 帯域か、 間引きかは、 条件を 1 つずつ変えた列を並べるまで分からない。

## <a id="threshold-by-root-not-grid"></a>符号や大小が変わる点は、 格子の値から読まずに根で出す

走査の格子点で「ある点では正、 隣の点では負」 と分かったとき、 本文に書く境目を格子点のどちらか (「約 (下の格子点) より下で正」) にしない。 被積分関数や解を関数にして根を解き (`brentq` など)、 極値も同じ関数で出す。 格子は根を挟む区間を見つけるためだけに使う。 2 つの量の比が 1 になる点は、 比の対数を式で書いてから解く (比を計算してから対数を取ると、 括りの端で比が 0 に落ち、 log(0) の警告だけを残して根が出る = その根は別の評価で確かめる)。 根を出す行を根拠の script に入れ、 出力を保存する (格子の出力だけを残すと、 後から読んだ人が同じ読み違いをする)。 主値積分は、 対称に切り取る方法と QUADPACK の Cauchy 重みの 2 通りで出して一致を見る。 <a id="threshold-moves-with-truncation"></a>和や積分を打ち切って出す量の境目は、 根で出した後に打ち切り (和の端の項・積分の窓) を動かし、 境目が動くかを見てから書く。 動くなら打ち切りと一緒に書く (実測: 和の端を変えると境目が大きく動いた。 動き方の読み方 = 下の [#truncation-dependence](#truncation-dependence))。 不安定な長波長のモードの和は赤外の端が支配する = そこから出した閾値は、 和の赤外の端の性質。 赤外の端を走査し、 解析的な地平線の外の成長則と比べる。

<a id="threshold-check-tolerance"></a>境目を別の実装と照らすときは、 境目の座標の差でなく、 境目を決める量が線からどれだけ離れているかで許容を決める。 決める量の傾きが緩い所では、 正しい 2 つの実装でも座標は大きくずれる (実測: 座標の幅を一律に決めた照らしが、 傾きの緩い 1 点だけで「合わない」 と出た。 そこで決める量の差は 1 万分の 1 に満たなかった)。 その境目は、 座標の桁を減らして書く。

## <a id="root-next-to-domain-edge"></a>解の範囲の端のすぐ隣にある根は、 端を先に解き、 端での極限の値で挟む

根を探す関数 G(x) が、 範囲の一部でしか定義されないことがある (解の族が端 x_e まで在り、 端で 2 つの枝が 1 つに合わさって、 その先では解が無い)。 端の隣では 2 つの枝の G が G(x_e) ∓ c √(x_e − x) の形で端の値に近づくので、 G は端の手前で急に動く。 等間隔の格子で G の符号の変化を探すと、 端から格子の 1 目より近い根を取りこぼす: 範囲の中の最後の格子点の G は根の手前の符号のままで、 次の格子点は範囲の外 (値が無い) になる (実測: 独立に書いた実装が、 この形の根を取りこぼした)。

- **端を先に解く**: 解が在るかを決める関数 H(x) (端で 0、 範囲の中で正) を、 根を探す関数とは別に書く。 H は重い計算 (求積・積分) を含まないことが多いので、 両端に寄せた格子で符号を調べ、 `brentq` で端を詰める。 格子で拾い損ねるのは、 格子の間隔より近い H の零点の対だけになる
- **端での G を極限で出す**: 端では 2 つの枝が同じ解 (合わさった解) になるので、 その解で G(x_e) を計算する。 2 つの枝が端でつながった 1 本の系列で、 系列に沿って G が単調なら、 G(x_e) の符号が根の枝を決める (どちらの符号でも、 根は片方の枝にだけある)
- **端を括りの端にする**: 根のある枝の上で、 G の符号が G(x_e) と逆の点と x_e とで括り、 x_e では極限の値を使う。 端のすぐ手前で解法が丸めで「解なし」 を返す点は、 極限の解の値で続ける (括りの中に値の無い点を作らない)
- **2 つの枝を 1 つの変数で書く**: 端で ∞ になる parameter で枝を書くと、 端の隣で桁が落ちる。 その逆数に枝の符号を付けた変数 (端で 0、 2 つの枝で符号が違う) にすると、 2 つの枝が 1 つの滑らかな族になり、 端をまたいで同じ式で評価できる。 端の解からの不足 (最大値 − 値) は、 近い 2 つの値の引き算でなく、 差を被積分関数にした積分で書く
- **壊して確かめる**: 片方の枝だけを探す版で、 端の隣の根の試験が落ちることを見る (変異を入れた写しで selftest を回す)

## <a id="table-corners-as-nodes"></a>表で関数を引く (逆引きも) ときは、 折れ目を表の点にし、 確かめの掃引で折れ目を通る

`max(0, ·)` で切る成分や、 最大・最小の成分が入れ替わる式 (`(max + min)/2` など) を含む関数は、 切れる点・入れ替わる点で微分が跳ぶ (折れ目)。 等間隔の点の表を線形補間すると、 折れ目をまたぐ区間だけ誤差が (傾きの跳び) × (刻み) の桁になり、 滑らかな区間の (刻み)² の桁より何桁も大きい (実測: 滑らかな所で $10^{-8}$ の逆引きが折れ目で $6 \times 10^{-5}$)。

- **折れ目を点にする**: 切る前の式の符号が変わる区間を粗い格子で見つけ、 二分法で倍精度の最後の桁まで詰め、 表の点に足す (`np.unique(np.r_[grid, corners])`)。 折れ目が表の範囲の端を決めている (成分が全部切れて値が平らになる) なら、 端もその点になる。
- **確かめの掃引は折れ目を通る**: 等間隔の粗い掃引 (例 = 100 おき) は折れ目に当たらず、 誤差を見逃す (実測: 65 点の掃引が通り、 折れ目で基準の 50 倍ずれていた)。 掃引に、 折れ目の前後を細かく取った点を足す。
- **成分の 0 の近くの相対誤差**: 偏移や縮尺をした後に 0 を通る成分 (例 = 色の 1 成分) は、 その近くで値が小さく、 入力の誤差を成分自身に対する相対誤差として際限なく拡げる。 相対の基準は、 成分が一番大きな成分の一定割合 (例 = $10^{-4}$) 以上の所で成分自身に対して、 それより小さい所では一番大きな成分に対して測り、 全成分を自身に対して測った値も並べて出す (実測: 入力の $6 \times 10^{-9}$ の誤差が、 0 の近くの成分では成分自身の $8 \times 10^{-4}$ になった)。 基準を満たせないなら表を細かくする (線形補間の誤差は刻みの 2 乗で下がる)。

## <a id="chunk-wide-broadcasts"></a>(点の数) × (求積の点) の配列は、 点の側で分けて作る

スペクトルの和・求積を numpy の broadcast で書くと、 中間の配列は (評価する点の数) × (求積の点の数) になる。 点が画素 (数百万〜数千万) だと数 GB から数十 GB になり、 機械の swap を埋める。 macOS ではメモリの不足で jetsam が起き、 その process と一緒に常駐の process も kill される ([`macos-exec-policy-kill.md#jetsam-not-exec-policy`](macos-exec-policy-kill.md#jetsam-not-exec-policy))。 点の側を数千ずつに分けて回し (結果の配列だけを持つ)、 画像の縮小も帯ごとに行う (縮小の比が整数の比なら、 帯の境が箱の境に一致する)。 重い script は `/usr/bin/time -l` で最大の常駐の大きさを見てから大きい入力に回す (実測: 100 万点で数 GB を使っていた計算を 4096 点ずつにして 0.2 GB)。

## <a id="broadcast-einsum-to-matmul"></a>長さ 1 の軸を何本も持つ配列どうしの縮約は、 `np.einsum` の broadcast に任せず行列積に直す

`np.einsum('...ab,...bc->...ac', A, B)` は、 `...` の側に長さ 1 と N の軸が混ざると BLAS を使わず、 要素ごとの loop で回る。 A と B のどの軸も片方だけが 1 より長いなら、 その縮約は「A だけの軸 × B だけの軸」 の行列積 1 回と同じ: 縮める添字を最後 (A) と最初 (B) に寄せて `reshape` し、 `np.matmul` の後で軸を並べ直す。 両方で 1 より長い軸だけを batch に残す。 直した版は、 元の `einsum` と同じ入力で値を照らしてから入れ替える (実測: 14 桁同じで、 頂点の行列を作る計算が 2〜3 倍速くなった)。

- 多項式の係数で持っている行列 V(p) = Σ (単項式) × V_c との trace tr[X(p) V(p)] は、 点ごとに V(p) を作らず、 X と V_c を平らにした行列積 1 回で係数を全部出し、 最後に単項式を掛ける。
- 並列にする前に、 profile で一番重い段を見る。 仕事を求積の点で割ると、 どの process も同じ準備 (頂点の組み立て) を繰り返す。 準備の重い計算は、 問題の単位 (結合・外線の点) で割る (実測)。

## <a id="sampled-extremum-metrics"></a>格子で標本化した曲線の極値から作る量 (可視度・コントラスト・ピーク比) は格子に依る — 表に写す前に収束を確かめる

- **偏りの向きが決まっている**: 標本化は極大を下げ、 極小を上げる。 同じ極値の組なら、 局所可視度 (I_max − I_min)/(I_max + I_min) やコントラストは真の値**以下**にしか出ない。 縞の間隔が狭い条件ほど大きく下がるので、 条件どうしの比較 (どれが見やすいか) にも偏りが入る。 報告した値が独立実装の収束値より揃って下にあるのは、 標本化を疑う印になる。
- **離散的に跳ぶ**: 「隣り合う極大と両隣の極小の組」「中心に近い半数の中央値」 のように極値を数えて組む定義は、 格子の点数を 1 つ変えただけで値が大きく跳ぶ。 粗い格子では極値の標本化そのもので、 細かい格子 (1 縞に数十点) でも極大が 1 本少なく数えられる点数では、 中央値が別の縞の値に移る (実測)。 評価する範囲を変えても、 数える縞が変わって値が動く (範囲が裾の閾値より狭いと、 外側の縞が抜けて中心寄りの値が上に出る)。
- <a id="plateau-peak-on-even-grid"></a>**峰の数を「両隣より大きい点」 で数えると、 2 つの格子点のちょうど中間にある峰を落とす**: 等間隔の格子で、 峰が隣り合う 2 点のちょうど中間にあると、 2 点は同じ高さ (平ら) になり、 厳密な不等号の判定は峰を 0 と数える。 対称な配置 (同じ値の入力が 2 つある・範囲の中央に峰が来る) では、 格子の点数の偶奇だけで起きる (実測: 峰の数が 0 と出た)。 平らな点の並びを 1 つの峰と数えるか、 対称な範囲では点数を奇数にして中央に点を置く。 峰の数が 0 と出た行は、 計算の誤りとして止める (確率密度には少なくとも 1 つ峰がある)。 出力を既に表に写した道具を直すなら、 平らな並びを数える方を選ぶ: 隣り合う値が等しくない密度では厳密な判定と同じ結果になるので、 平らな頂の無い行は 1 字も動かない。 点数を奇数にすると、 偶数だった格子が全部 1 点変わり、 峰の位置・モーメントが刻みの分だけ動いて、 印字した峰の位置の桁が変わる (実測)。 平らな並びの峰の位置は並びの中央 (2 点なら中間) にする。 <a id="flat-valley-on-even-grid"></a>谷を「両隣より小さい点」 で探す関数も同じ形で落とす: 左右対称の二山で谷の底が 2 点に割れると谷が 0 になり、 谷の高さから作る量 (2 つめの山の余分な質量など) が、 はっきりした二山で 0 と出る (実測: 峰の側だけを直した道具で、 谷を探す別の関数に同じ判定が残っていた)。 峰の判定を直すときは、 谷を探す関数も grep して一緒に確かめる。 移植した判定 (他の言語の版と一致させている関数) を直すときは、 既定を厳密な判定のまま残し、 平らな並びを数える選択を足して、 直したい道具だけが使う = 他の呼び手の結果を動かさない。 後で既定を替えるなら、 全部の呼び手の出力が動かないのを前後の比べで確かめてから ([`paper-audit.md#shared-tool-fix-impact`](paper-audit.md#shared-tool-fix-impact)。 実測: 表の行・合成の較正の全部の本・数を印字する道具の出力のどれも動かず、 替えた)。 <a id="shoulder-without-dip-floor"></a>谷の深さに下限の無い判定 (両隣より大きいだけ) は、 谷のほとんど無い肩を、 谷の幅が格子の目より広いときだけ峰に数える = 格子を細かくすると峰が増えることがある (実測: 合成の組の 1 本で、 谷の深さが峰の高さの 1e-4 の肩)。 峰の数の定義を較正が固定しているなら定義は変えず、 この性質を記録する。
- <a id="grid-read-distribution-summaries"></a>**格子から読んだ分布の要約 (最頻値・中央値) は格子の目に量子化される**: 線形の格子の点で最頻値を取り、 累積が 0.5 を越えた区間の端で中央値を取ると、 どちらも格子の目の倍数になり、 内挿しない中央値は最大 1 目ずれる。 分布の尺度が格子の範囲の上限より何桁も小さいと、 要約は最初の数目に張り付いて意味を失う (実測: 最頻値がちょうど 1 目、 細かい格子との差が数十 %)。 尺度に依らない対数の格子 (0 を含む) で取り、 中央値は累積を内挿する。 他の言語の版と値を一致させている道具は、 新しい取り方を選択肢として足し、 旧と新の値の表を作ってから既定を替える。 既定を替えた後に旧の値を再現する試験 (旧の取り方を選択肢で呼んで旧の値を pin する) は、 旧と新の差より狭い許容で pin する = 旧の試験の許容 (格子の半目) のままでは新の値も通り、 旧の道を守る試験にならない (実測)。
- <a id="hpd-interval-count-margin"></a>**最高密度の範囲が何区間に分かれるかを数えるときは、 数の隣に、 判定の余裕を質量で出す**: 区間の数は、 範囲の水準 (68%・95%) が谷か峰の高さをまたぐと変わる。 余裕 = その高さより上にある質量と水準の差。 粗い求積では、 余裕の小さい行で質量が水準の反対側に落ち、 1 区間の範囲を 2 区間と数える (実測: 2 つの道具の区間の数が 1 行だけで食い違い、 峰・谷・入力の値を区切りに入れた適応積分で、 粗い側の誤りと分かった)。 余裕の小さい行はこの適応積分で決める。 数を文に書くときは、 水準を前後に少し動かして数え直した数も並べる (実測: 2% 動かすと数が少し動いた)。 範囲の端を格子の点で記録した表から「値が範囲に入るか」 を数え直すと、 端のすぐ外の値で、 密度と水準の高さを比べた判定と食い違う (実測) = 入るかの判定は、 値での密度と水準の比べで決めて記録に残す。
- <a id="range-on-few-grid-points"></a>**等間隔の格子の広さを、 一番大きい誤差や値の広がりから決めると、 精密な測定が混じる組で、 分布が格子の数点に収まる**: 最高密度の範囲が格子の点 1 つ (長さ 0) になり、 「入るか」 の判定が、 端の近くでない値でも変わる。 エラーは出ず、 平均はほぼ合うので気づかない (実測)。 検査 = (a) 全部の行で (範囲の長さ ÷ 格子の目) を出し、 長さ 0 の行と数点しか入らない行を数える (b) 格子を 10 倍にして全部の行で回し直し、 値の差だけでなく、 判定の変わる行を数える。 数行で試して「平均と標準偏差は変わらない」 と書くと外れる (実測: 全部の行で回すと、 判定の変わる行が在った)。 直し方 = 入るかは、 その値より密度の高い所の質量を水準と比べて決め、 点は測定ごとに誤差の尺度で置いて合わせる。
- **表に写す前に**: 格子を 2 倍にして値が動かないことを確かめ、 値の隣に格子 (範囲・点数) を書く。 値を出した script を commit してから写す。 探索の走査の script を捨てると、 後で独立実装と食い違ったときに原因が追えない (実測)。
- **報告値と独立実装が食い違い、 元の script が無いとき**の手順:
  1. 元のコードから模型そのものを回収し、 独立実装と機械精度で比べる (模型の違いかどうかを先に切る)。
  2. 残る数値の自由度 (格子・範囲・窓) は、 残っている図の枠と目盛り (画素から描画範囲が読める) と、 **目標以外の**報告値で決める。
  3. 予言の手順と判定の線を、 目標の値を計算する前に commit する ([`physics-verification-cycle.md#rubric-before-run`](../../ai-collaboration/conventions/physics-verification-cycle.md#rubric-before-run))。 目標に自由度を合わせると、 どの自由度の値でも合ってしまう (後付け適合)。
  4. 結果は予言の分布の中の位置 (下から何 %) と一緒に書く。 区間に入っても「元の格子が分かった」 とは書かない。

## <a id="truncation-dependence"></a>打ち切りへの依存を読む — 動かない値は収束とは限らない

区間・時間の窓・格子の周期・基底の大きさで打ち切って出した量は、 1 回の計算の値を見ただけでは信用しない。 値は他の量と同じ桁に収まって自然に見える (実測: 発散する量の値を表に入れかけた)。 次の 7 つを確かめる。

1. <a id="increment-ratio"></a>**打ち切りを 2 倍ずつ変えて増分の比を取る** — 比が 1 より十分小さければ収束、 2^α に近づくなら打ち切りの α 乗で発散する。 発散なら、 冪を解析の冪 (スペクトルの端の振る舞い、 裾の減衰) と比べて原因を確かめ、 値を表から外す。 非有界な演算子の 2 次モーメントは、 状態が定義域に入っていないとき、 打ち切りに依る有限の値としてこの形で現れる。 式が代数として閉じていても、 定義域は別に確かめる。
2. <a id="plateau-not-limit"></a>**値が動かなくなった先まで広げる** — 指数で小さい係数の裾を持つ量は、 極限が無くても、 裾が効き始める手前で値がほとんど動かない範囲 (高原) を作る。 「広げても変わらない」 は高原の中でも成り立つので、 収束の証拠にならない。 上の端が見えるまで広げ、 裾の冪を解析で出して、 そのモーメントの極限があるかを先に確かめる。 極限が無いなら 「極限からの補正」 は定義できない = 高原の値と、 その両端を報告する。 <a id="power-tail-posterior-summaries"></a>確率分布 (周辺化した事後分布など) の裾が冪 |x|^−k なら、 正規化は k > 1、 平均は k > 2、 分散は k > 3、 4 次の積率は k > 5 でだけ存在する = 冪を先に解析で出し、 存在しない積率 (sd と、 sd・尖度から作る量) は区間の打ち切りの量と読む。 中央値と中心の区間は正規化できれば打ち切りを広げると収まるので、 要約をそれに替え、 道具は積率の無い条件で警告する (実測: 測定の少ない組で、 sd は範囲を 2 倍するたびに増え続け、 68% の区間は収まった)。 裾の係数が解析で分かれば、 上の端は式で出る。 裾の重い分布では 「標準偏差の何倍」 の基準も正規分布の見積もりから大きく外れる (実測)。 基準は分布の式から出す。
3. <a id="sum-rounding-floor"></a>**冪を読む前に丸めの床を見積もる** — 打ち消し合う和の絶対誤差は、 刻みを細かくしても (機械精度) × (項の絶対値の和) より下がらない。 打ち消し合いで値がこの床に近づくと、 読んだ冪が曲がり、 打ち切りを広げても格子を細かくしても直らない (実測)。 局所の傾きが収束の向きと逆に動いたら床を疑い、 閉じた形か多倍長で評価する。 収束が遅いだけなら、 傾きは 1/T のように予言へ近づく向きに動くので見分けられる。
4. <a id="grid-evolution-moments"></a>**格子で時間発展させてモーメントを足すときは、 時間の窓の両側の壁を先に計算する** — 周期箱 (長さ L) の波束は T = L/v で元の位置に戻り、 その裾が窓に入ると T² の重みで分散が大きく狂う (実測) = 窓は ±L/(2v) の内側に取る。 一様な運動量の格子の上の和は、 エネルギーの刻み pΔp で決まる時間 2π/(pΔp) の近くで折り返すので、 窓を広げすぎても同じことが起きる。 打ち切りと折り返しは、 窓を変えたときの誤差の符号で見分ける (実測: 広げたら誤差の符号が反転した)。 状態の形も効く。 コンパクト台の状態の Fourier 変換の裾は指数より遅く、 T の高次モーメントが窓に敏感になるので、 検算の状態はガウスに広い台の bump を掛けた形にする。 位置の格子の和で窓関数を足すときは、 格子の間隔 Δx を窓の幅より細かくする (e^{−x²/σ} の台形則の相対誤差 ≈ 2e^{−π²σ/Δx²})。 全ての点で同じ相対ずれが出たら、 物理より先に数値の側を疑う (実測)。
5. <a id="lattice-spacing-first-order"></a>**連続の式と格子の計算を比べるときは、 格子が有限に残す長さが間隔の 1 次で値をずらすことを先に見積もる** — 連続の式が「長さ → 0」 の極限を取った後の式でも、 格子は境界の点と結合の点を同じ点に置けず、 半格子ぶんの間隔を残す (鏡のすぐ手前に置いた点の結合など)。 このずれは格子を細かくしても 1 次でしか減らず、 1 つの格子の値は予言と % の桁で食い違って、 式の誤りに見える (実測)。 2 つの格子間隔で走らせて 1 次で外挿した値を予言と比べ、 さらに極限を取る前の式を間隔の 1 次まで展開して、 有限の格子の値そのものも予言して照らす (実測: 境界のそばの振動子の慣性が「1 − 減衰率 × 間隔」 倍になる形が出て、 有限の格子の減衰率が相対 10⁻³ 未満で合った)。 外挿だけで合わせると、 残った食い違いが格子のせいか式のせいかを分けられない。
6. <a id="occupation-noise-floor"></a>**占有数のような量の数値の床は、 波数の高い冪と積分の許容に比例して増える** — 0 になるはずの場合 ([#first-principles-crosscheck](#first-principles-crosscheck) の 1 の (d)) で床を測り、 床が信号に届く所で格子の上の端を切る。
7. <a id="production-ended-by-comoving-energy"></a>**振動する背景は、 振動数までの物理の運動量で量子を作り続ける** — スペクトルは時間とともに大きい共動波数へ伸びる。 「生成が終わった」 は、 後の 2 時刻で共動のエネルギーが一定かを、 parameter の値ごとに確かめてから言う。

## <a id="circle-coefficient-radius"></a>展開の係数を複素の円の上の値から取り出すときは、 半径を点ごとの一番大きい目盛で決める

f(z) の z^n の係数を、 半径 r の円の上の N 点の平均 (1/N) Σ f(z_j) z_j^(−n) で出すと、 打ち切りの誤差は (r/R)^N の大きさになる (R = 原点から一番近い特異点までの距離)。 丸めの誤差は、 r を小さくすると r^(−n) で増える。

- **R を決めるのは、 式に入る全部の目盛**: 外線の運動量と質量だけでなく、 計算のために足した補助の長さ・質量 (正則化・ゲージ・内積の目盛) も特異点を作る。 1 つの r を全部の点に使うと、 補助の目盛を大きくした点だけが狂う (実測: その点だけ 1e-6 ずれ、 点ごとに r を縮めると 1e-12 になった)。 r は点ごとに (決まった割合) / (その点の一番大きい目盛) で決める。
- **角度の求積の次数は、 取り出す次数が 1 つ上がるごとに足りるかを見直す**: 多項式に正確な求積でも、 外線の展開の次数が上がると被積分関数の角度の次数も上がる。 点の段を 1 つ上げて値が動かないことを、 係数の次数ごとに確かめる (実測: 段が 1 つ足りないと 5e-4、 足りると 1e-9)。
- **残りの大きさが、 比べる相手を替えても同じなら、 共通の誤差を先に疑う**: 何通りかの条件の結果を 1 つの参照と比べて、 どの差も同じ大きさ・同じ形なら、 条件の違いではなく、 全部に共通の求積か参照の側の誤差である。 物理の食い違いとして読む前に、 点を増やす (実測)。

## <a id="table-parts-sum-check"></a>全体と内訳を別の経路で計算した表は、 内訳の和が全体に合うことを検査に入れる

全体を直接の積分で、 内訳を別の式で計算して 1 つの表に並べると、 片方の経路の数値誤差が表に黙って残る。 内訳の和と全体の差を script の検査に入れ、 差が許容を超えたら表を出さない (実測: 内訳の和が全体に足りず、 手で予想した値との差で気づいた)。

差の原因で多いのは有限差分である。 2 次の中心差分 (`np.gradient`) は波数 k の成分を k(1 − (kh)²/6) 倍するので、 微分の 2 乗ノルムは (h²/3)⟨k⁴⟩ だけ小さく出る。 ⟨k⁴⟩ は関数の 4 次のモーメントで、 位相の速い関数や幅の狭い関数では大きい。 見た目の滑らかさでは分からないので、 値を表に写す前にこの量を見積もる。 式が分かっている関数は解析的に微分し、 格子の上の関数は高次の stencil か FFT で微分する。

## <a id="symmetry-of-prescription-finite-part"></a>計算の処方が対称性を保つかは発散の係数では分からない — Ward 恒等式を極と有限部で別々に検査する

1 ループの発散する積分の処方 (正則化と、 tensor の縮約のやり方) を変えても、 log の係数と、 発散より高い次数の収束する係数は変わらない。 変わるのは、 発散と同じ次数の**有限の局所多項式**だけである。 だから発散部が文献と合うことは、 その処方が対称性を保つ証拠にならない。

- **検査**: Ward 恒等式 (gauge・微分同相) を、 極の係数と有限の定数とで別々に検査する。 対称性を保たない処方は前者を通り、 後者を局所多項式の分だけ破る。 残差を tensor の基底に分解し、 1 点関数の係数が掛かる構造と対称性の型が違えば (全対称と反対称など)、 その係数の定義を変えても吸収できない = 処方そのものが対称性を破っている。
- **典型**: tensor の縮約だけを 4 次元で行い、 残った scalar 積分だけを次元について延長する処方 (教科書の例 = QED の真空偏極が横波でなくなる)。 この処方の有限の局所項は運動量の取り回し (parameter 積分の shift の後で縮約するか、 外線運動量で展開してから縮約するか) でも変わる = 一意な処方ですらない。 第 2 の経路で同じ量を出して比べると露見する。
- **差の形は計算前に予言できる**: 縮約の因子 (1/d と 1/4 など) だけが違う 2 つの処方の差は、 (因子の差) × (極) = 表面的な発散次数の局所多項式。 何が違いうるか (局所定数) と違いえないか (log・非局所部分) を先に書いてから計算する。
- **次元正則化の δ は内部か外部かを分類してから縮約する**: 外場の添字は 4 次元、 loop 運動量の縮約は d 次元。 背景場の作用に全体の密度因子が掛かっていると、 0 次の運動項に掛かる δ は内部の縮約になる (4 と数えると、 Ward 恒等式が局所定数の分だけ破れる)。
- **「発散が無い構造の有限定数は処方に依らない」 は成り立たない**。 そう書く前に: (i) 上の検査、 (ii) 対称性を保つ別の regulator (共変な cutoff、 Pauli–Villars) で同じ量を計算、 (iii) 既知の極限 (重い場の decoupling、 質量零の anomaly) と照合。 処方に依らないのは、 同じ構造の 2 つの極限の差のような収束する量である。
- **独立な検算の条件**: 検査したい性質 (ここでは処方が対称性を保つか) が異なる経路どうしで比べる。 実装や積分の順序が別でも、 同じ類の処方どうしの一致は、 その性質については 1 本の検算でしかない ([`#first-principles-crosscheck`](#first-principles-crosscheck) の対称性の検査を、 有限部にも当てる)。
- **冪の発散を次元正則化の低い次元の極から読むとき** (2 次発散なら 2 次元の極) も同じ注意が要る: tensor の縮約を何次元で行うか、 余剰次元成分を入れるかで係数が変わる。 cutoff の結果と比べる前に、 どちらの流儀かを固定する。
- <a id="constant-term-expansion-variable"></a>**冪の項を持つ量の定数項は、 展開の変数を 1 つに決めてから読む**: 切断の 2 乗で展開した定数と、 切断の 2 乗に質量の 2 乗を足した変数で展開した定数は、 冪の項の係数 × 変数の差だけ違う (実測: 後者で展開した定数に、 前者の名を付けて出力していた)。 出力の名に展開の変数を書き、 照らす相手と同じ変数かを先に見る。 log の項だけの量では、 このずれは切断を大きくすると消える。
- <a id="defined-in-this-prescription-first"></a>**ある処方で複数の関係が「成り立つ」 と並べて書く前に、 関係ごとに、 その処方で量が定まるかを見る**: 計算で確かめた関係と同じ列に、 計算していない関係も「成り立つ」 と書くと、 その処方では定まらない種類の trace を含む量が混じることがある (実測: 締めの読み直しで外した)。 確かめた関係・確かめていない関係・その処方では定まらない関係を、 別の印で書く。
- **文献なしでできる規格化の検査を先に置く**: 背景場の 2 点関数の零運動量の値は 1 点関数 (真空エネルギー) で決まる、 のような恒等式で規格化と符号を固定してから、 文献と比べる。

## <a id="literature-sign-map"></a>文献の式との符号の対応は、 規約に依らない項で固定する

論文ごとに作用の全体符号 (Euclid / Lorentz、 有効作用の定義) と曲率の符号の規約が違い、 曲率 scalar の符号は本文から確実には読めないことが多い。

- 対応は、 規約に依らない項 (質量の冪だけの項、 正定値の 2 次形式) で全体符号を先に固定し、 それから他の項を比べる ([`#calibrate-magnitude-sign`](#calibrate-magnitude-sign) の文献版)。
- 1 つの項だけ符号が合わず、 ほかが厳密に合うとき: 自分の側を先に疑い、 その論文自身の入力 (前段の式・係数の表) と、 独立な別の文献の両方で確かめてから「印字の誤り」 と記録する。 記録には、 どの式とどの式が合わないかを書く。
- 閉形式や数表を写して使うときは、 展開の最初の数項と両端の極限を自分の計算と突き合わせてから使う (全域の一致は、 数点での高精度の数値比較で見る)。
- 有効作用の局所項と 2 点関数の form factor をつなぐ辞書 (曲率不変量の 2 次形式) は、 文献から写さずに導く: 1 座標だけに依る平面波の計量で曲率を厳密に記号計算し、 2 次の項を射影する。 辞書そのものの検査 = Gauss–Bonnet の組が 0 に射影される、 体積項が行列式の展開を再現する、 曲率の符号を球面で確かめる。
- trace anomaly のように T^μ{}_μ を比べる量は、 曲率の規約に加えて signature と T^{μν} の定義で全体符号が変わる: 同じ正のエネルギーの T^{μν} で T^μ{}_μ は mostly-minus と mostly-plus で逆符号、 Euclidean の T_E^{μν} = −(2/√g)δW_E/δg_{μν} は mostly-plus と同じ値 (mostly-plus の Wick 回転は座標変換)。 文献どうしで anomaly の係数の全体符号が逆に見えるのは、 多くがこの換算。 文献ごとに ⟨T^μ{}_μ⟩ を定義する式 (δΓ/δσ の符号) を探して読み、 無ければ作用の signature から決める。 換算そのものは、 質量のある古典 scalar の計量変分で T⁰⁰ > 0 と T^μ{}_μ を各規約で出して確かめられる (実測)。

## <a id="cas-library-traps"></a>記号計算・数値積分 library の罠と、 自作 engine の検算 (sympy / mpmath)

実測で踏んだもの。 どれも error を出さずに違う答えを返すか、 関係のない所で落ちる。

- ごく早い時期に地平線を出たモードのスペクトルは対数で評価する。 波数そのものが underflow する指数の範囲を知っておく。
- 記号に仮定 (`real=True`・`positive=True`) を付けて `sympy.solve` を呼ぶと、 仮定に合わない根は黙って捨てられ、 空の list が返る。 「実の解が無い」「その根は虚数」 を示したい検査では、 探している根そのものが消える。 返り値の型も入力によって list と dict に分かれる (添字で読むと `KeyError`)。 1 変数の線形なら係数から直接解き (`-f.subs(y, 0) / f.diff(y)`、 線形性は `f.diff(y, 2) == 0` で確かめる)、 根が実か虚かは解いた後に調べる (実測)。
- <a id="gaussian-rational-zero"></a>sympy の `QQ_I` (ガウスの有理数) の元は、 整数の 0 と `==` で比べると、 値が 0 でも False になる (sympy 1.14 で `QQ_I(0, 0) == 0` は False)。 「全部の成分が 0 か」 の判定が、 正しい式でも全部「違う」 と出る。 `not z` か `z == QQ_I(0)` で比べる。 判定の関数は、 本番の式に当てる前に、 0 と 0 でない値を 1 つずつ入れて、 True と False の両方を返すことを見る (実測)。
- `expr.coeff(x)` は、 展開していない式では因子の中に隠れた項を落とす → 先に `expand`。 `expr.coeff(x, 0)` は `log(x)` を含む項を落とす → log を別の記号に置き換えてから係数を取る。
- `x**2*log(x)` のように 0 で 0 に近づく項を含む式に `expr.subs(x, 0)` を当てると、 `0*log(0)` が `nan` になる。 `simplify(nan - 期待値) == 0` は False なので、 検査は「値が違う」 として落ち、 原因が代入の側だと読めない。 0 での値 (質量 0 の極限など) は `sp.limit(expr, x, 0)` で取る (実測)。
- `simplify` は、 真の恒等式でも 0 にしないことがある (指数関数の比、 多項式の平方根の比)。 検査が「違う」 で落ちたら、 式を疑う前に残った式を印字する。 比 − 1 の形なら `sp.expand_log(sp.log(比), force=True)` を `simplify` する。 それでも閉じなければ、 自由な記号に正の有理数を何組か入れて 50 桁で評価する。 数値の代入で通した検査は、 件数を出力に書いて、 記号で示した検査と分ける (実測)。
- 多変数の Gauss 積分を、 1 変数ずつ積分して毎回 `simplify` する形で回すと、 変数が増えた所で急に遅くなる (実測: 10 分で終わらない)。 指数の 2 次の係数の行列 A と 1 次の係数 b を `hessian` と `diff` で取り、 (2π)^{n/2} det(A)^{-1/2} exp(b·A⁻¹·b/2 + c) を `det` と `adjugate` で 1 回に作ると、 同じ積分が数秒で終わる (実測)。 2 次の係数に虚数が入るなら、 A の実部が正定値かと、 平方根の枝を先に確かめる。 遅い記号計算の原因は、 式の作り方を変えて測ってから書く (実測: 「平均を重ねたから遅い」 と読んだが、 積分の回し方だった)。
- 不完全 gamma 関数の非正整数次 (`uppergamma(-n, z)`) の `series` は、 偽の虚部 (branch の項) を返すことがある → 0 次の関数から漸化式で下ろすか、 明示の級数で。
- 極を掛ける展開は 1 次余分に取る。 打ち切った級数に多項式の前因子を掛けると、 打ち切り次数より上に偽の項が残る → 掛けた後で次数を切る。 打ち切った運動量展開で tensor の恒等式を比べるときは、 構造が運ぶ明示的な運動量の因子のぶん、 比べられる次数が下がる。
- 対称積分 (tensor の平均) の後で、 先に代入した内積の記号が作り直されることがある → 平均の後にもう一度代入する。
- regulator つきの parameter 積分が閉じた形 (Beta 関数など) になるなら、 先に厳密に積分してから展開する (級数の打ち切りが要らない)。
- `sympy.series` を成分ごとに回すと遅い。 展開 parameter の多項式演算で済むものはそうする。 多数の成分の多項式恒等式 (tensor の全成分で恒等式を検査する等) は、 式を「指数の tuple → 有理数」 の dict で持って自前の加算・乗算で回すと、 `expand` を重ねるより桁で速い (trace だけ記号計算で取り、 あとは dict)。 複素の有理係数を持つ多変数の展開も同じで、 分母に記号の入った級数を `expand` で切り詰めながら掛けると数分で終わらない。 展開 parameter と全部の変数を生成元にした `sympy.Poly(expr, *gens, domain="QQ_I")` で積を取り、 分母は別に持って最後に 1 回だけ割る (実測: 5 分で終わらなかった 2 次までの導出が 2 秒足らず)。
- macOS の Accelerate BLAS に繋いだ numpy (2.0 系で実測) は、 行列の積で `RuntimeWarning: divide by zero / overflow / invalid value encountered in matmul` を大量に出すことがある。 複素の行列どうしに限らず、 nan も 0 も無い実数の配列と vector の積 (画素ごとの方向の配列 `(H, W, 3) @ (3,)`) でも出る (実測)。 結果は正しかった (実測: 解析解のある小系の時間発展が 4 桁、 交換子の恒等式が 1e-14 で一致)。 警告を消す前に、 同じ code で答えの分かっている量を 1 つ再現して、 警告が偽であることを確かめる。 確かめた後は、 その積を `np.einsum` で書き直すのがよい: 警告は出ず、 値は同じ (実測: 実の行列と複素のスピノルの積、 1e-14 の照合で同じ値)。 行列どうしの積を実部と虚部に分けた実行列の積 4 本に書く形は、 BLAS を使えるので大きな行列でも速い。 警告は出なくなったことも (実測)、 連続の配列に直した実行列どうしの積でも同じ 3 種が出続けたことも (実測) あるので、 分ければ消えるとは決めず出力を見る。 `warnings.filterwarnings('ignore', category=RuntimeWarning)` や `np.seterr(all='ignore')` で消すと、 本物の overflow まで隠れる
- SciPy の `kv(nu, z)` は実の z が約 700 を超えると倍精度で 0 になり、 比 `kv(nu + 1, z) / kv(nu, z)` は警告 1 つで nan になる (nan との比較は False なので、 `assert abs(ratio - 1) < c / z` は値を見せずに落ちる)。 比と対数は指数で割った `kve` (= `exp(z) * kv`) で取る。 複素の `z` で `exp(-z y)` の実部と虚部を `quad` で積分するときは、 振動で丸めの限界が約 1e-11 に来るので、 許容誤差をそれより厳しくしない (警告が出ても値は合うが、 警告で本物の失敗を見落とす)。
- `mpmath.quad` は、 逐次近似が厳密に一致すると誤差推定の割り算で `ZeroDivisionError` を出す (被積分関数がその引数でほぼ 0、 または厳密に積分できる形)。 小さい引数は級数に、 大きい引数は閉形式に切り替える。 閉形式は級数と数点で突き合わせてから使う。 端での 0/0 の形 (例: u²/(e^{u²} − 1)) でも同じ誤りが出る = 節点が端に極めて近くまで寄り、 分母が丸めで 0 になる。 分母を `expm1` で書き、 端の値は極限を返す。
- `mpmath.quad` に、 端で 1/√x のように発散する被積分関数 (例: √x/(e^x − 1)) をそのまま渡すと、 既定の 15 桁で相対誤差が 1e-10 の程度に止まり、 返る誤差の推定はそれより数倍小さかった (実測)。 x = u² と置いて √ を消すと丸めまで合う。 閉形式との照合が 1e-10 で落ちたら、 式を疑う前に置き換えた形で積分し直す。
- 組み合わせの数の比の和 (部分に分けたときの分かれ方の割合など) を大きな N で厳密な整数のまま回さない (実測: N = 10⁵ で数分待っても終わらなかった)。 対数ガンマ (`math.lgamma`) で項ごとに比の対数を作って足し、 小さい N で厳密な有理数と照合する (実測: 全部で 1 秒未満)。
- 引数が大きい所での 1 − x 型の桁落ちは、 厳密な恒等式で書き換える (例: 比 (1 + a)/(1 − a) を、 1 − a² の厳密な式を使って (1 + a)²/(1 − a²) に)。
- <a id="turning-point-gap-from-radicand"></a>**転回点を端に持つ求積で、 出発点から端までの隔たり √(w_p − w_0) を根 w_p と出発点 w_0 の差から取らない** — 被積分関数が 1/√P(w) で、 P の単根 w_p が積分の端のとき、 P = (w_p − w) q(w) と因数分解し w = w_p − s² で正則にするのは定石だが、 出発点が根のすぐ隣だと w_p − w_0 が丸めの大きさになり、 その平方根の誤差がそのまま答えに出る (例: Schwarzschild の光線の掃引角で、 カメラ自身が近点にいる向きの隣の画素)。 出発点での P の値を物理の量から閉じた形で出し (光線なら P(w_0) は出発点での動径方向の成分の 2 乗で決まる)、 s_0 = √(P(w_0)/q(w_0)) とする。 根そのものも、 3 次式の三角関数の解を引き算の無い形 (sin の和) に書いてから出す。 確かめ方 = 根の両側に 1e-13 から 1e-6 だけずらした入力で、 同じ光線を ODE で追った値と比べる (実測: 差から取る実装はこの帯で数桁外れ、 恒等式から取る実装は丸めの大きさで合った)。
- <a id="singularity-just-outside-endpoint"></a>**平方根の特異点が積分の端のすぐ外にある被積分関数を、 置き換えなしの適応求積に渡さない** — 上の項の隣の形: 根 w_p が端ではなく、 端 w_e のすぐ外にある (P(w_e) は小さいが 0 ではない) とき、 1/√P を w のまま `scipy.integrate.quad` (QAGS) に渡すと、 警告を出さずに系統的にずれる。 ずれは隔たり √(w_p − w_e) に比例し (端に特異点がある積分として外挿し、 ∫ dw/√(w_p − w) の 2√(w_p − w_e) の項を取り落とした大きさ)、 隔たりが 0 に近づくとずれも 0 に近づく = 帯 (隔たりが区間の 1e-8 程度より小さい所) の外の点だけで照合すると見えない (実測: 光線の掃引角と遅延が、 観測者が自分の光線の近点のすぐ外にいる向きの帯で 1e-4〜1e-3 ずれ、 帯の外の受入値とは 1e-9 で合っていた。 光源が光線の近点のすぐ上にある通過でも同じ)。 直し方 = 転回点を持つ光線の脚は、 端が転回点かどうかに関わらず全部 w = w_p ∓ t² で積分し、 観測者の側の端の t は上の項の恒等式で出す。 見つけ方 = 根の両側に隔たりを 1e-10〜1e-2 で振った入力で、 置き換えの形と、 ODE で追った同じ光線と比べる。 ランダムな入力の照合で、 細かい格子が数える符号の変化の数が、 粗い走査で解いた根の数と食い違ったら、 偽の根を作る求積の誤差を疑う (どちらの根も ODE で追って確かめる)。
- <a id="event-double-crossing-one-step"></a>**`solve_ivp` の event は、 1 歩の中で 2 度またぐ閾値を見落とす** — event は歩の両端の符号の違いでしか発火しないので、 極値のすぐ手前の値 (光線の近点の 1e-8 上の半径など) を閾値にすると、 1 歩の中で + → − → + と変わって発火しない。 結果は「その半径に届かない」 と区別が付かない (実測: 近点のすぐ上を通る光線を作る照合で、 event の配列が空になって落ちた)。 直し方 = 極値 (dr/ds = 0) を別の event で拾い、 密出力 (`dense_output=True`) の上で、 極値の時刻を区切りに入れた標本の符号の変化から brentq で解く。
- <a id="carry-the-small-difference"></a>**ODE の状態の積や和が境界で決まった値に近づき、 欲しい量がその差からしか決まらないときは、 状態に値でなく差を持たせる** (例: Schwarzschild の特異点の近くの Kruskal 座標は U V → 1 で、 r は 1 − UV ≈ r²/2 からしか決まらない)。 値 U, V を f64 で持つと差の絶対誤差が 1e-16 に固定され、 差から出す量の相対誤差が 1e-16/r² に育つ。 逆関数の分岐点の近く (Lambert W の −1/e など) では出る値が雑音になり、 適応刻みの制御がその雑音を追って遅くなる。 許容誤差を厳しくしても直らず、 かえって終わらなくなる。 状態を (U − 1, V − 1) にし、 差を −(P + Q + PQ) で作り、 その逆は打ち消しの無い級数の Newton で解く。 差の成分の絶対許容誤差は、 その成分のその場の大きさに比例させる (固定の atol は小さい差を丸ごと消す)。 照合は ODE を使わない閉じた形 (保存量と 1 次元の求積) で行い、 失敗も nan も出さずに誤るので、 終わり方 (どの事象で止まったか) も数える (実測)。
- <a id="length-cap-scales-with-speed"></a>**積分の長さに上限を置き、 上限に届いた解を「決まらない」 として既定の分類 (捕獲・暗) に入れる枝は、 動きの遅い解を黙って誤分類する** — 光線をアフィン径数で追う tracer では、 光子の振動数を観測者の系で 1 に揃えると、 Killing エネルギー |E| の小さい光線は遠くまで行くのに 1/|E| の長さが要る。 上限は解の速さ (保存量) の逆数に比例させ、 打ち切りと分類を別の値で返す。 上限の手前で終わる解は、 上限を延ばしても刻みが変わらないので結果も変わらない (実測)。
- <a id="geometric-quad-breakpoints"></a>**何桁にもわたる区間 (0 から 10⁸ など) の適応求積を、 区切り点 1 つ (`scipy.integrate.quad` の `points`) で回さない** — 被積分関数が曲がる所が区間の端から何桁も離れていると、 警告だけ出して大きく外す (実測: 40 桁の mpmath と比べて 5 割以上)。 10 倍ごとの等比の区切り点と、 被積分関数の尺度が変わる点 (例: b²u³ = 1 の所) を区切りに入れ、 区間ごとに積分して足す。
- <a id="tolerance-on-zero-component"></a>**成分ごとの絶対許容誤差を初期値に比例させると、 初期値が 0 か丸め誤差程度の成分 (対称軸に沿った光線の角運動量など) で刻み幅の制御が止まる** (`Required step size is less than spacing between numbers`)。 その成分が取りうる最大の大きさに比べる (例: 角運動量の成分は 1/r、 運動量の成分はいくつかの大きい方)。 端の点 (χ = 0, π) を照合の標本に入れると見つかる (実測)。
- <a id="singular-stop-event-reachable"></a>**特異点の手前で止める event (半径などの閾値) は、 刻みが浮動小数の間隔に尽きるより手前に置く** — 解が有限の時間で特異点に届く ODE (r → 0 への落下など) では、 閾値を小さくしすぎると適応刻みが先に尽き (`Required step size is less than spacing between numbers`)、 event は発火しない。 動径の自由落下は r ∝ (τ_s − τ)^{2/3} なので、 r = 1e-10 に届くのは τ の浮動小数の間隔より特異点に近い所になり、 角運動量のある軌道ではそれより大きな半径で刻みが尽きた (実測)。 閾値は届く大きさにし、 加えて刻み切れの失敗 (`solve_ivp` の status −1) の最後の状態が特異点の近くなら「特異点に届いた」 と読み替えて、 ほかの失敗と分けて返す (同じ文の別の原因 = [#tolerance-on-zero-component](#tolerance-on-zero-component))。
- <a id="matched-subset-statistics"></a>**照合の誤差の統計を「分類 (運命・枝) の合った点だけ」 で数えると、 分類を外した点が統計から抜ける** — 外す点が増えるほど誤差の最大が小さく見える。 統計の隣に、 外した点の数と、 外した点がどの層 (境の近く・端) かを必ず出す。 一部の層の標本だけで測った一致を、 全体の一致として報告しない (実測: 本体の標本だけの比較を全体の一致と書き、 境の近くの層の標本は上限で打ち切られて比較から抜けていた)。
- 複素の対称行列 (Gauss 積分の、 実部が正の固有値を持つ広がりの行列など) の √det は、 固有値ごとの主値の √ の積で取る。 det の主値の √ は、 固有値の偏角の和が π を越えると符号が反転し、 照合した比の位相が π ずれる (実測)。
- 大きな因子と小さな因子の積 (`exp(x²) erfc(x)` など) を因子ごとに計算すると `inf × 0 = nan` になる。 `scipy.special.wofz`・`erfcx` で積のまま計算し、 引数の実部が負の側は `erfc(x) = 2 − erfc(−x)` で枝を分ける。 `np.where` は使わない枝も評価して警告を出すので、 `np.errstate` をその計算の範囲に絞る (全体の `np.seterr` は本物の overflow を隠す)。 nan の行は表の中で見落としやすいので、 出力を `nan` で grep する (実測)。
- 2 乗の移動平均の平方根 (`np.sqrt(uniform_filter1d(x ** 2, n))`) は、 0 が長く続く信号 (区間ごとに抜いた音など) では丸め誤差で移動平均が負になり、 nan になる。 `np.percentile`・`np.median` は nan が 1 つでも nan を返すので、 閾値に使うと配列全体が nan に広がる。 平方根の前に `np.maximum(…, 0)` で負を 0 にそろえる。 音を整数の PCM に書くと nan は黙って 0 (無音) になり、 `np.abs(x).max()` が nan で `peak > thr` は False になるので、 正規化も音割れの検査も素通りする (実測: 区間が丸ごと無音になり、 ほかの区間は頭打ちになった) = 書き出す前に `np.isfinite(x).all()` を確かめる。
- <a id="finite-before-reduction"></a>**残差を `max`・norm などで縮約する前に、 各残差配列の全要素を `np.isfinite(...).all()` で検査し、 非有限値を含む配列を失敗にする。** Python の組み込み `max` は NaN の位置や走査順によって有限値を返すことがあるため、 縮約後の値だけでは検査にならない。 NaN・+Inf・−Inf を配列に注入した負例を通し、 配置や順序を変えても失敗になることを確かめる。 警告を抑制して実行できたことを、 有限性や数値の正しさの検証にしない。
- 飛び (階段) のある被積分を一様な刻みの台形則で積分すると、 飛びの所に刻みの大きさの誤差が残り、 収束が 1 次に落ちる。 飛びの位置で刻みを分ける。 閉じた形と比べると見える (実測)。
- 有限の模型 (帯の幅・格子・打ち切り) と閉じた形の 3 桁目の差は、 原因を決める前にその量を 2 倍にして差の冪を見る (実測: 刻みのせいと決めて帯を狭めたら差が増え、 帯を広げると幅に反比例して消えた)。
- 別の module の mpmath の関数を参照として import すると、 その関数は import した側の精度 (`mp.mp.dps`、 既定 15 桁) で動く。 その module が自分の main で桁を上げていても、 import では走らない。 参照と照合する前に、 照合する側で桁を設定する (実測: 参照の側の丸めが偽の不一致を出した)。
- `mpmath.gegenbauer(n, a, x)` は値が厳密に 0 になる点 (奇数の n の x = 0) で `ValueError: hypsum() failed to converge` を出す。 超幾何の和で相対精度を取りに行くが、 0 には相対精度が無い。 `mpmath.quad` の節点がこの点を踏むと積分ごと落ちる。 次数が整数の多項式は三項漸化式で書く。 その 1 回を通すだけなら `zeroprec=200` を渡すと 0.0 が返る (実測)。
- 格子の走査の結果を真偽 1 つに畳まない。 順序や単調性の検査が False のときは、 破れた組と場所を出す (実測: 全体の False の中身は、 1 組の本物の破れと、 差が丸めの下に沈んだ偽の破れだった)。 差が指数的に小さい領域は桁を上げても沈むので、 比べる範囲を決めて出力に書く。
- **自作の添字・tensor engine** は、 手で出せる 1 伝播関数の積分で検算してから 2 伝播関数に使う (実測: 1 つの因子の中で自己縮約した δ が次元を返さない誤りが、 この検算で見つかった)。 抽象的な trace の engine は明示的な行列表現と突き合わせる。
- **校正を必須にする**: 同じ machinery で教科書の量 (既知の極の係数、 横波性、 既知の有限項) を 1 つ再現してから、 目的の量を読む。

## <a id="research-script-homes"></a>研究スクリプトと知見の配置・全数索引

模型固有の式・入力・閾値・検証器は同じ研究 project に置き、汎用の検証原理・模型に依存しない道具だけを共有層に置く。「上層化」はファイルを物理的に浅く移すことでも、未公開の研究内容を公開することでもない。導出と適用範囲は topic note、数値の入力と判定は code、実行結果は生成物、採用判断は DESIGN、再開時の現在地は SESSION が所有する。索引はそれらを結び、導出や数値表を複製しない。

研究 project の解析入口には現行検証・特殊条件のみ・旧近似・独立 review scratch・図生成を区別して載せる。scratch は証拠を保ったまま、採用した知見と再利用する検査を live note/code へ昇格する。旧 scratch を現行主張の正本として使わない。各コードの CLI・依存・作業 directory・生成先を辿れるようにする。

検算の出力の記録は `.txt` で置く。 LaTeX を組む repo の `.gitignore` は `*.out`・`*.log` を落とすので、 dir ごと `git add` しても記録だけが黙って入らず、 ノートからの link の検査は file が手元にあるので通る (実測)。 commit の前に `git check-ignore -v <path>` で確かめる。

<a id="freeze-sent-values"></a>値を直しても、 送付済みの文書の値は消さず、 別の一覧に凍結して selftest に残す。 検算 script の期待値を新しい値で上書きすると、 送った文書の数値を再現する手段が消える (実測)。 現行の値の一覧と送付済みの値の一覧を分けてどちらも selftest で回し、 要約の出力は現行の値を先に出す。 同じ量に近似と厳密の 2 つの関数があるときは、 要約が近似の側を出し続けていないかを見る。

<a id="keep-accepted-runs-reproducible"></a>**検収の済んだ出力を作った道具の読み方・計算を直すときは、 前の読み方を選択肢に残し、 直した回は新しい場所に書く。** 道具だけを直すと、 受け取られた表がその道具の `--check` で再現しなくなる。 形 (実測): (1) 前の読み方を選択肢で呼べるようにする。 (2) 既定は入力の版で決める = 検収の済んだ入力では前の読み方、 ほかの入力では直した読み方。 (3) 直した読み方で検収済みの場所に書く呼び出しは断る。 (4) どちらの読み方かを出力に書く。 直した側にだけ書き足すと、 前の出力は 1 字も変わらない。 (5) 検収済みの回を全部、 直した道具で作り直して一致を見る。 今の作業木の入力がその回より新しくて回せない回は、 その回の commit を取り出した木に直した script だけを置いて回し、 import した module の `__file__` がその木を指すことを確かめる ([`multi-session-coordination.md#verify-on-clean-export`](multi-session-coordination.md#verify-on-clean-export))。 (6) 前の回との差は、 見出しの数だけでなく出力の全部の数で並べ、 直す前に数えた見込みと照らす。 見込みを数えていなかった区分 (別の母集団など) の動きは、 どの行が動かしたかを名指しして書く。

<a id="table-script-hash-seed"></a>**表や記録を書く script は、 commit の前に `PYTHONHASHSEED` を変えて 2 回回し、 出力が同じかを見る。** 文字列の set・それを元にした順で同点の候補を選ぶ所があると、 process ごとに選ぶ相手が変わり、 commit した表が後の `--check` で合わなくなる。 続けて回して 1 度合っても、 同点の数が少なければ気づかない (実測: 節に番号を結ぶ所の同点が set の順で決まっていた)。 直し方 = 並べる鍵に、 値の丸めと番号を足して同点を無くす (道具側の一般形 = [`debugging-discipline.md#flaky-is-a-symptom`](debugging-discipline.md#flaky-is-a-symptom))。

<a id="recount-from-rounded-record"></a>**記録した数からの独立な数え直しは、 記録の丸めで決まらない行を別に数える。** 有効桁で丸めた記録 (json など) から「差 ÷ 誤差が境の内か」 を計算し直すと、 値の桁が誤差に比べて大きい量では、 丸めの幅だけで判定が変わる (実測)。 丸めの幅の中で判定が変わりうる行を「決まらない」 と別に数え、 道具が丸める前に計算して記録した比からの数え直しと並べる。 決まらない行を片方に入れると、 数え方の誤りでない食い違いが混じり、 本当の食い違いと分けられない。 <a id="rounded-record-as-input"></a>**丸めた記録の中心や群の平均を、 次の計算の入力にもしない。** 決まった桁数で丸めた記録では、 ほとんどの行で丸めが誤差よりずっと小さくても、 誤差が値の桁に比べて小さい 1 行で、 誤差の何倍にもなる (実測)。 使う前に、 (丸めの半目 ÷ その行の誤差) の一番大きい値を出す。 元の測定から作り直し、 丸めた記録は照合 (同じ桁に丸めて一致するか) だけに使う。 群の平均なら、 それをもう 1 度まとめた値が全体の平均に戻るかを全部の行で見ると、 壊れた行が出る (実測)。 記録に判定の欄が在れば、 端や中心から判定し直さず、 その欄を使う。

<a id="note-numbers-against-outputs"></a>記録の表の数を一時の script で数えていたものを、 置いておく script で数え直すときは、 まず前の版の出力 (`git show <commit>:<出力>`) を渡して、 前の版の記録の数がそのまま出ることを確かめてから新しい出力に使う (数え方の取り違えを、 新しい数を書く前に見つける)。 出力の数を記録 (note) に写したら、 記録の側から出力と突き合わせる: `python3 scripts/check-note-numbers.py <note.md> --outputs <出力の file か dir>` が、 記録の小数・百分率のうち出力のどこにも字のまま無いものを行ごとに並べる。 何本もの記録から数を集めた要約・結びの文書も、 同じ道具で元の記録と照らす。 元が md なら file で渡すか `--ext` に `.md` を足す = dir の中の md は既定では読まない (実測: dir で渡した照合で、 md の記録に在る数が「無い」 と並んだ。 今は読まなかった md の本数を出す)。 並んだ数は 3 種に分けて読む: 丸めて写した数 (丸め元が出力にあるか見る)、 本文に書いた定数、 出力の数から頭で計算した数 (比・差・範囲)。 最後の種は出力に無い数を記録に足している = 出力にある値のまま書くか、 計算を script に入れて出力に出す (実測: 出力の 2 つの値の比を範囲として書き、 この照合で出力に無いと分かった)。 丸めて写す数は、 出力に記録より 2 桁以上多く出させてから丸める = 出力が記録より 1 桁だけ多く、 最後の桁が 5 (1.2345) だと、 その出力自体が表示の桁で丸めた値なので、 元の値 (1.23448) がどちらに丸まるかは出力から決まらない (二重丸め。 実測: この形の出力から 1 つ上の桁に丸めて写した)。 道具はこの形の丸め元を持つ数に「二重丸めの恐れ」 の印を付ける = 出力の桁を増やして出し直してから写す ([`paper-audit.md#printed-number-registry`](paper-audit.md#printed-number-registry) の 1 は同じ誤りの印字の側)。 書き直すたびに回す。 向きは締めの道具の数値照合 ([`lib/output_numbers.py`](../scripts/lib/output_numbers.py) = 出力の数が記録にあるか) の逆で、 両方を回す。 字のままの一致しか見ないので、 同じ字の数が別の量にあっても一致になる = 並ばなかった数が正しい出どころから来た証拠にはならない。

「すべて掲載」を主張する前に、対象 directory と拡張子を宣言し、[check-script-index.py](../scripts/check-script-index.py) で Git 管理対象と非無視の新規ファイルを索引の直接リンクに突き合わせる。索引だけにある名前や、索引から辿れない新規スクリプトを検出できる。使い方・構文上の限界は script の `--help` が正本。網羅性の検査は、各記載の意味の正しさや研究結果の検証を代替しない。

同じ検査器の `--suffix .md` で科学ノートの索引も照合できる。実行ファイルとノートは scan 範囲・参照する索引・生成する検査記録を分け、履歴ノートを含めるかも明示する。一つの検証ファイルに複数の検査群がある場合は、topic note に関数名・生成 report の key・守る主張を対応させる。数値残差や閾値を索引へ複製しない。

## <a id="observable-state-generator-audit"></a>観測量・状態・生成子を別々に固定して検算する

模型どうしを比べる前に、準備した状態、測る演算子、時間発展の生成子、平均と極限を取る順序をそれぞれ書く。同じ語や同じ増大指数が現れても、この組が違えば比較する量を揃えてから解釈する。[演算子と状態の依存順](#operator-time-state-order) に加え、次を検査する。

- **平均と分布**: 平均値の一致を、各試行で同じ結果が出ることへ読み替えない。確率分布または分散を出し、決定的な個数と期待個数を区別する。複合系の一部だけを論じるなら、その部分の密度行列を部分トレースで作り、規格化・純度・観測量を確かめる。全体の純粋性や同じ対角確率から部分系の純粋性を推測しない。
- **平均と非線形操作の順序**: 個々の時系列の最大値を平均する計算と、平均した時系列の最大値を取る計算を区別する。ピーク位置が揺らぐなら、位置を揃える操作の有無も記す。有限次元切断の極限では、状態を固定して切断だけを広げる手順と、切断端とともに状態を動かす手順を分け、境界項を検査する。 点ごとの値の比 (端のピークが内部の何倍か) から、 積分した重みの支配を推論しない。 重み (測度)・支持の長さ・規格化を固定して積分で比べ、 支持を広げると結論が反転するかを 1 点試す (低く長い台地は高く狭いピークに勝ちうる)。
- **スペクトルと相互作用**: 固有値の間隔、遷移行列要素、環境を消去した後の有効生成子は独立に指定する。スペクトルだけから結合演算子の行列要素を決めない。環境の周波数分解や近似の変更で有効チャネルを分けたら、その生成子から観測量の時間微分を導き直す。符号の判定で演算子の重みを落とすときは、落としても同値となる条件を検査する。
- **条件付き状態と実際の時間発展**: 規格化した単一の操作で状態の形が保たれる性質を、連続時間の占有数やエネルギーが減らないという主張へ移さない。近似誤差を制御する量を、その近似に含めた相互作用の下で評価する。存続確率、粒子数、エネルギーの損失は別々の観測量として計算する。
- **干渉の判定**: 分離した 2 つの寄与が干渉するかは、 検出の効果演算子を通した交差項 (時間を積分する検出なら $\int u\,v^*\,dt$) で判定する。 検出器が時刻を区別しないことは、 2 つの寄与を同じモードへコヒーレントに射影することとは別で、 重ならない 2 つのパルスは時間を積分する検出でも干渉しない (可視度は重なり積分で決まる)。

これらは検算方法であり、特定の模型への適用判断はその研究 project の導出・入力・独立検査が持つ。文献の式と説明が食い違う場合は、[独立導出](#verify-independent-derivation) と[原典からの転記の検証](#sympy-verify-transcript)へ戻り、定義からの計算と原版の照合を別々に残す。

## <a id="max-likelihood-reached"></a>いくつもの式を最尤で当てて比べるときは、 最大に届いたかを別々の手で確かめる

届いていない当てはめは、 誤差も警告も出さずに、 その式を負けさせる。 尤度の最大は下からしか外れないので、 2 つの値が食い違ったら大きいほうを採る。

- <a id="coarse-screen-drops-optimum"></a>**粗い格子で上位 N 個に絞ってから最適化する組み方は、 最大を落とす** — 外側の離散の母数 (折れ点など) を粗い格子の値で並べた順位は、 最適化した後の順位と違う。 決め方 2 つ: 外側を決めれば内側の山が 1 つなら (指数型の族 = 内側の母数について対数尤度が凹)、 最初の当てはめは全部の候補で内側を最適化する。 絞るなら、 最良の候補が格子で何位にいるかを全部のデータで測ってから N を決める (実測: 「上位十数個」 では、 数十位にいた最良を落とした)。 引き直しや合成データの繰り返しに使う速い組み方も、 全探索と同じ値になることを全部のデータで見てから使う。
- <a id="nested-maximum-check"></a>**含む式の最大は、 含まれる式の最大より小さくならない** — 特別な場合の関係 (成分の数・母数を 0 や 1 に固定した形) を全部並べ、 全部のデータで検査に入れる。 破れたら、 含む側が届いていない。 成分を 1 つ増やした混合が、 増やす前と同じ値で止まるのが典型。
- **初期値は、 全部のデータで最大に着いた固定の組を code と仕様に書く** — 乱数だけの数組では、 成分の多い混合で、 データの一部だけ届かないままになる (実測)。 式ごとに「最大に着いた初期値の割合」 を出しておくと、 何組要るかが分かる。
- **折れ目 (max) のある式と、 答えが範囲の端に来る式は、 勾配の方法だけで終えない** — 勾配を使わない方法で仕上げる。 範囲の外を端の値と読み替える書き方 (負なら 0) は、 端の先が平らになって探索が動かなくなる = 離れた所からの初期値を 1 組足す (実測)。
- <a id="second-implementation-blind"></a>**2 つ目の実装は、 1 つ目の値と code を見ずに書き、 値を commit してから照らす** — 同じ速い組み方や同じ初期値を写すと、 同じ所で届かない (実測: 片方の値だけなら、 その不足は見えなかった)。
- **和で正規化する式は、 探す範囲の上限が和の配列の長さを決める** — 尾の長さの母数の上限を広く取ると、 乱数の初期値の 1 点で桁違いの配列を作り、 計算が止まって見える (実測)。 上限は、 答えが端に来ないことを見ながら絞る。

## <a id="alternative-method-option-test"></a>別の手法を選ぶ option は、 fallback と違う値を返すことまで test する

誤差の出し方・積分法・推定量を option で切り替える関数は、 選んだ手法が失敗したときに既定の手法へ戻る枝を持ちやすい。 その枝が黙って入ると、 option は一度も効かないまま既定と同じ値を返す。 旧実装の出力を参照値にして移植を確かめると、 移植の側が正しく、 旧実装の側がこの状態だったことがある (実測: 旧実装の option は精度の警告を失敗と取って毎回戻っていた = 機構は [`wolfram-scripting.md#check-catches-precision-warning`](wolfram-scripting.md#check-catches-precision-warning))。

1. **参照値はその手法の定義から取る** — 旧実装の option の出力をそのまま参照値にしない。 旧実装でも、 option の中の計算 (根・積分) を直接呼んで出す。 加えて、 test の中で別の経路 (密な格子の走査など、 本体と違う root finder) で同じ量を出して比べる。
2. **既定の手法と違う値を返すことを assert する** — 2 つの手法が目に見えて違うはずの data (歪んだ分布・外れ値のある組) を選び、 差がある幅より大きいことを確かめる。 これが無いと、 戻る枝に入っても他の test は全部通る。
3. **既知の極限で一致することも確かめる** — 2 つの手法が一致するはずの極限 (Gaussian の極限など) で、 差が予想どおりの次数で縮むか。 違う値を返す test と組で、 「別の値を返す」 と「正しい別の値を返す」 を分ける。
4. **壊れを入れて、 上の test が落ちることを確かめる** — 本体の root finder などを失敗させる変異 (pytest なら `-p` で読み込む小さな plugin で差し替える) で、 戻る枝を強制する。 落ちる test が 2 と 1 で、 落ちない test が既定の手法の test と 3 なら、 守りが効いている。 変異の file は test の隣に置き、 起動の 1 行を冒頭に書く。 照合を 1 本の `--selftest` に並べた script で変異を回すときは、 変異で Python が error を投げる (ODE が特異点に届くなど) と selftest が途中で止まり、 非 0 では終わるのに、 どの照合が落ちたかが記録に残らない (実測) = 照合ごとに error を捕まえて失敗と数え、 最後に「error を投げた照合が無い」 を 1 項目にする。
5. **既定は変えない** — この test は option の正しさを守るだけ。 既定の手法をどちらにするかは、 test を足した turn ではなく研究の記録の側で決める。

## <a id="reproduce-published-table-stats"></a>評価機関の表から公表の統計を再現する — 括弧の丸め・書かれた相関・本文の誤植

測定の一覧を写して、 その表が公表した数 (加重平均・誤差・χ²・Birge 比・拡大係数) を再現してから自分の計算に使う手順で、 次の形に当たる (実測)。 どれも、 門の幅を黙って広げる・合う読みだけを記録する、 で済ませない。

1. **値の括弧の誤差は丸めてあり、 相対の不確かさの列は丸める前の誤差から出ていることがある** — 値 `x(括弧)` と相対の不確かさ u_r を両方印字する表で、 括弧は 2 桁 (か 1 桁) に丸め、 u_r は丸める前の誤差で出す。 写しの照合を「δx/|x| を丸めて u_r と比べる」 にすると、 正しく写した行が食い違いに出る。 照らし方 = 括弧の数 ± 0.5 の区間を |x| で割った区間と、 u_r ± 最後の桁の半分の区間が重なるか。 公表の平均の誤差が最後の桁で 1 ずれるとき、 括弧の粗い 1 行を u_r の示す丸める前の誤差に置くと合うことがある。 一方で全部の行を u_r の側に置き換えると χ² が公表から離れることもある = 置き換えは門のずれを説明する読みとして 1 行ずつ明示し、 計算の入力は印字のままにする。
2. **表の注が相関を書いていても、 本文の統計は相関なしで出していることがある** — 相関を入れると χ² と中心が最後の桁を越えてずれ、 入れないと本文の数が全部最後の桁の 1 以内に出た。 片方を仮定して門を組まず、 両方の読みを出し、 合う読みと合わない読みの数を並べて記録する。
3. **本文の数の 1 つだけが 10 倍ずれたら、 その本文自身の数から出し直す** — 規格化残差の 1 つが自分の計算と桁で違うとき、 本文が印字した平均と値から同じ残差を出す。 本文自身の数から出した値の 10 倍が印字なら誤植と読み、 その読みを記録に書く (門から外すだけにしない)。
4. **手で写した表は、 値の文字列で写しの行を引き、 名前の欄がその行の近くにあることも機械で照らす** — 値と u_r だけの照合は、 正しい値を隣の行の名前に付けた写しを通す。 行の番号は写しの text cache で引いて入力に記録し、 名前 (識別) と項目の番号が値の行の前後数行にあるかを門に入れる (表の読み取りそのものは [`office-automation.md#pdf-table-layout-aware-reading`](office-automation.md#pdf-table-layout-aware-reading))。
5. **拡大係数の欄と平均の誤差は、 別の枝から印字されていることがある** — PDG と同じ手続き (全部の行の S が 1 以下なら誤差を広げない、 1 を超えれば 3√N δx の切りの後の S を掛ける) の表で、 欄には切りの後の S (1 より小さければ 1) を全部の行に印字し、 誤差は全部の行の S が 1 以下の行では広げていなかった (実測)。 欄の数と誤差を同じ S から出すと、 その行だけが門で外れる。 2 つを別の数として再現する。
6. **評価者が印字した χ²ν が、 同じ評価者の内部と外部の誤差と食い違うことがある** — 外部の誤差 ÷ 内部の誤差の 2 乗は χ²ν になる。 χ²ν だけが合わないときは、 写しを疑う前にこの 2 乗と計算の χ²ν を並べる (印字の χ²ν が桁ごとずれていた・別の組の値だった例がある、 実測)。 臨界の χ² と χ²ν の取り違えも同じ形で出る = 臨界の値は自由度だけで決まるので、 印字の値が自由度の臨界の値に一致するかも見る。 どちらも門は緩めず、 診断を表に並べる。
7. **評価者が平均の前に入力を変える手続きは、 書かれたとおりに試し、 合った扱いを記録する** — 1 つの精密な値の相対の重みを 50% に制限する (その誤差を上げる。 LWEIGHT の LRSW など)、 行の誤差を「何倍にした」「何 % にした」 と書く、 非対称の誤差の小さい方・大きい方を使う、 のような変更は、 本文にある分だけを試し、 どの扱いで印字の数が合ったかを入力の記録に書く。 自分の基準の式や組には、 測定が発表した (変える前の) 誤差を使う。 数の書き方 (英語の数詞の点数、 小数点のコンマ、 位取りの空白、 括弧の最後の桁の誤差と絶対値の誤差の混在) は、 行ごとに写した形のまま持ち、 読みを道具に寄せる。
8. **多数の表の写しを並べて作らせるときは、 門を写しの確かめにし、 門を通らない分だけを、 計算の値を渡さずに原文と欄ごとに照らし直させる** — 計算の値を渡すと、 照らし直す側が数に合わせて写しを曲げる。 照らし直した後も通らない量は、 「写しは原文どおりで、 原文の印字の数そのものが再現しない」 と「写しが合わない・使った行が原文から読めない」 に分けて記録する (前者は門を通らない印を付けて残す扱いが取れる。 後者は数を出さない)。 照らし直しで直る写しは一部で、 残りは原文の数の側の問題だった (実測)。
9. **評価者が本文に書いた平均の形は、 その形のまま門に入れる** — 非対称の誤差を重みには大きい側で入れる、 対称にして中心を差の半分ずらす、 総誤差の中の一部 (有限体積の誤差など) を数で与えて結果の間で相関させる (共分散をその部分から組む)、 平均の誤差に系統誤差を二乗和か線形で足す、 群ごとに平均してから群の間を平均する (途中の段の χ² を相関つきで数えていることがある = 途中の段の数も印字と照らす)。 1 つの形ごとに本文の文を根拠にして入れ、 文の場所を入力の記録に書く。 自分の基準の計算は印字の誤差のままにする (7 と同じ)。 本文が「統計誤差は相関」 と書くのに表が統計誤差を分けないときは、 総誤差で相関させる読みと相関させない読みの両方を出す (2 と同じ)。
10. **拡大係数 √(χ²/dof) として書かれた数が χ²/dof のことがある (逆もある)** — 計算の √(χ²/dof) と χ²/dof を両方、 本文の数と並べ、 印字の誤差がどちらを掛けて出るかで決める。 誤差がどちらで出るかと本文の数が合う側が食い違うなら、 本文の数の取り違えとして記録する (5 と同じく、 本文の数と誤差を別の数として再現する)。
11. **1 つの入力だけで門が外れたら、 前の版の表のその結果の値で計算し直す** — 後の版の表は改訂した値を印字していても、 平均は前の版の値で計算していた (実測)。 入力はその版の印字のまま持ち、 前の版の値で印字の平均が出ることを原因として記録に書く。
12. **平均が共通の系統誤差を入れた fit のとき、 表の値の素朴な平均は再現しない** — 表に fit の入力 (共通の系統誤差の成分と相関) が全部は載らないなら、 「fit の入力が表に無いので再現できない」 型として記録し、 門の幅を広げない。 表の値そのものが別の量の当てはめから計算した値なら、 再現の前に、 それが独立な測定の組に当たるかを問う。
13. **一覧の表の行が本文の点数より多いときは、 1 行ずつ抜いて本文の数を全部再現する行を探す** — 抜いた形の点数・平均・χ² (と、 本文が外れた行を表にしていればその行の並び) が全部合う行が 1 つだけなら、 作り手が使った組として読める。 合う行が無いか複数なら、 作り手の組は原文から読めない。 どちらでも値を見て行を選ばない = 合わせるために行を外して門を通さず、 抜いた行ごとの数といちばん近い形を診断として記録に並べ、 組をどう扱うか (8 の 2 つの形のどちらとして記録するか) は計画の決めごとの file に書く。 同じ一覧を後の論文が使い直して印字した数が、 ある 1 行を抜いた形とだけ合うことがある (実測) = それは後の論文が使った組の手がかりで、 元の論文の組の証拠にはしない (照らし先として並べる)。
14. **<a id="edition-dependent-procedure"></a>版を重ねる一覧は、 作り方を版ごとにその版の序で決め、 序が書かない細部は候補を並べて 1 つに決まるときだけ採る** — 同じ評価機関でも、 拡大係数を誤差に掛けるか、 拡大係数の χ² に入れる測定を切るか、 寿命のような量を逆数で平均するか、 上下で違う誤差を上下のまま使うか、 が版ごとに違う (実測)。 版ごとに序の該当の文を読んで作り方を分け、 文の場所を決めごとの file に写す。 序が手順の名前だけを書いて細部を書かない段 (逆数で平均したときの各測定の誤差の換算と平均の誤差の戻し方、 上下で違う誤差の入れ方) は、 候補の作り方を並べ、 1 つの作り方をその版の全部の量に同じように当てて、 印字を再現する量の数を候補ごとに比べる。 ほかの候補で再現する量を 1 つも落とさずに最も多くを再現する候補が 1 つに決まったときだけそれを採り、 試した候補と候補ごとの再現の数を記録する (採った作り方でも再現しない量は「再現しない」 で残す) = 量ごとに合う候補を選ばない (7 の「書かれたとおりに試す」 の、 書かれていない部分)。 上下で違う誤差は、 序に書いた入れ方のほかに、 1 つの誤差 (上下の平均) にして平均する形も候補に入れる (後の版の序が「この版から上下で違う誤差を上下の最終の誤差の計算に使う」 と変更として書いていた、 実測 = その前の版は別の入れ方だったと読める)。 印字の図が測定ごとの χ² (平均からの差の 2 乗 ÷ 誤差の 2 乗) を並べていれば、 上下で違う誤差の測定の 1 本について、 上の誤差・下の誤差・その平均のどれで割るとその数になるかを計算し、 候補を決める独立の根拠にする (実測: 平均で割ったときだけ印字の数になり、 再現の数で選んだ候補と一致した)。 <a id="cut-rows-marked-in-figure"></a>拡大係数の χ² から外れた測定も、 図から読める: 測定ごとの χ² の欄が空いている行か、 点の縦の印が線の片側だけの行である。 その行の名と、 図に印字された χ² の合計 (外した後の和) を、 切りの式で作り直したものと照らす (実測: 名も合計も一致した)。 切りを入れずに作り直すと、 正しく写した表が「合わない」 に出る = 平均は合い、 拡大した誤差だけが印字より小さい。 この形で外れたら、 写しを読み直す前に切りを入れて作り直す。 序が「処方は前の版を見よ」 とだけ書く版では、 名指された版の序までたどり、 式の在る頁を記録に書く。
15. **照らし先のデータベースが持つ過去の版の値と、 その版の刷りとの対応は、 量ごとに値で照らしてから札を付ける** — 評価機関のデータベースが「その版の値」 として持つ数が、 その版の平均の行でなく、 同じ版の fit の行・別の刷りの値・誤差に拡大係数を掛けた形・丸めた形のことがある (実測)。 門はその版の刷りの印字に当て、 データベースは 2 つめの照らし先にする。 同じ年に 2 つの刷りがある版で、 データベースの 2 つの行がどちらの刷りに当たるかを、 頁の頭書きの日付や出版の順で決めない = 頭書きの日付が一方の刷りなのに値はもう一方の刷りと同じ頁があり、 出版の順に当てた札が一部の量で入れ替わって見えた (実測)。 札を付けたなら、 値で照らしたかどうかを札の横に書く (OCR の文字で頭書きを読んだだけの札は、 照らしていない札)。
16. **<a id="multi-stage-combination-log"></a>結合の道具が段を重ねるとき、 記録の「最終」 の数は段ごとにある** — 1 段めの fit の後に、 中心値で系統誤差を置き直してもう 1 度 fit する道具では、 記録が段ごとに中心・誤差・相関・χ² を印字する。 再現する的 (表・論文) がどの段の数を引いたかを、 段ごとの数と照らしてから決める (実測: 入力の写しの説明が 2 段めの相関を「最終の答え」 と書き、 表と論文の χ² と相関は 1 段めの数だった)。 12 の「fit の入力が表に無い」 場合と違い、 部品ごとの入力と fit の記録が公開されていれば組み直せる。 そのときは、 記録が印字する入力 (値・統計誤差・系統誤差の成分と相関) と、 実験間の相関を当てた (組, 成分) の一覧を、 公開の入力と数で照らしてから組む (公開の file の名と label は記録の名と違うことがある = 名でなく数で照らす)。 門を通ったら、 実験間の相関を外す・係数の取り方を替えた共分散で門が外れることも見る (門の歯)。
17. **<a id="display-string-units"></a>データベースの表示用の文字列は、 値の欄と別の単位 (一覧の印字の単位 = 10 のべきを掛けた形) で書かれていることがある** — 値の欄 (データベースの単位) と表示の文字列 (例: 値 0.0123 の量の表示が「1.23 ± 0.05」) をそのまま桁で比べると、 値が変わっていない行が「改められた」 と出る (実測)。 表示の文字列で比べる前に、 その行の値 (か作り直しの平均) と表示の数の比が 10 のべきに丸まるかを確かめ、 そのべきで直してから印字の桁で比べる。 比が 10 のべきから離れる行は比べないと決め、 その数を記録に書く。 刷りの印字とデータベースの表示の両方で比べられる行は、 どちらで比べたかを行ごとに記録し、 2 つの比べ方で判定が変わる行の数を出す (門は刷りの印字 = 15 と同じ向き)。
18. **<a id="reproduce-recorded-averaging-order"></a>別の道具が記録した平均を作り直して照らすときは、 その道具の単位の順と反復の止め方まで合わせる** — 平均を反復で求める道具が、 止める判定を絶対の刻み (`|新 − 旧| ≤ 1e-13 × max(1, |新|)` の形) にしていると、 値が 1 より十分小さい量 (秒で書いた寿命など) では最初の 1 回で止まり、 一覧の印字の単位で平均してから 10 のべきを掛けた数と、 掛けてから平均した数が門の幅で食い違う (実測)。 作り直しの門は、 道具ごとに「掛けてから平均したか、 平均してから掛けたか」 を道具の code で確かめてから組む。 記録の数そのものが丸めてある (yaml の有効桁・json の丸め) ときは、 記録の桁で照らす。 止め方の一般形 = 上の [`#quadrature-tolerance-units`](#quadrature-tolerance-units) (絶対の許容は単位を見ない)。
19. **<a id="same-measurement-set"></a>2 つの版の表が同じ測定の組かは、 行の並び順と文献の鍵に依らずに、 値と誤差で比べる** — 版によって行の並びが逆になり、 文献の鍵の書き方も変わる (`69XX01` と `1969Xx01` の形)。 並び順か鍵まで揃えて比べると、 同じ組を別の組と数える (どちらも実測)。 比べるのは、 平均に使った行の (値, 誤差) を並べ替えた列と、 採用値。 重なりを除いた集合にすると、 値と誤差が同じ 2 つの測定が 1 つに潰れる。 小数点のコンマのような数の書き方は、 比べる前に揃える。 値と誤差が全部合って鍵だけが違う組は一覧にし、 鍵を年と著者に直して、 同じ文献かを人が読む。
    - <a id="gone-from-listing-check"></a>**1 本ずつ「今の一覧に在るか」 を引くときは、 「無い」 に入った測定を、 今の一覧の全部の行と総当たりで見直す** — 評価者は、 後の版で、 測定の誤差を広げ、 文献の札の年も付け替えることがある (実測) = 札でも (値, 誤差) でも当たらず、 平均に使われている測定を「消えた」 と数える。 同じ測定が、 同じ対象の別の番号 (求め方ごとに分けた節など) に移っていることもある (実測)。 値だけが同じ行と、 筆頭著者が同じで年の近い行の 2 通りで引き、 当たった行の注を読んで決める。 数えた後に見つけたときは、 先に固定した決めの数を残し、 同じ測定とみた数を隣に並べて、 読みが替わるかを書く。
20. **<a id="fields-the-gate-does-not-read"></a>平均を再現する門は、 平均の計算に入らない欄の読み違いを見ない** — 採用値の誤差や後の版の値の誤差のように、 下流の比べだけが使う欄は、 全部の行が門を通ったまま桁で間違っていることがある (実測: 誤差の表記の欄が測定の行には全部あり、 採用値の行の一部でだけ空だった。 空のときの読み方が値の中の「.」 だけを小数点と見ていたので、 小数点がコンマの採用値で、 括弧の誤差を末尾の桁でなくそのままの数と読んでいた)。 見つけ方 = 下流で使う誤差を、 同じ行の測定から作った平均の誤差との比で並べ、 10 倍を超えて離れる行と、 誤差が値の大きさに近い行を、 写しの印字に戻って読む。 誤差が本当に大きい行も並ぶので、 比で直さず印字で決める。 欄が空のときの読み方を持つ道具は、 空の行の数と、 その値の書き方 (小数点の記号) の種類を数えて出す。 直す前に、 当たる行の一覧と、 下流の数のどれが動くはずかを数えておき、 回し直した結果をその見込みと照らす ([`#keep-accepted-runs-reproducible`](#keep-accepted-runs-reproducible))。
21. **<a id="zero-match-empty-counterpart"></a>照らして数えた数が 0 の行は、 照らした相手の一覧が空でないかを先に見る** — 「前の版の測定のうち、 後の版の平均に今も使われている数」 のような欄は、 当たる行が無いときも、 相手の一覧が 1 行も無いときも 0 になる。 後の版がその量の平均を別の節の測定から集めている (一覧の「Includes data from the N datablocks that follow this one」) か、 平均を載せずに推定の値だけを載せていると、 その番号には使った印の測定が 1 本も無い (実測: 0 の行の一部がこの形で、 集め元の節と照らすと大半の測定が今も使われている量があった)。 相手の本数を隣の欄に持ち、 相手が 0 本の行は、 集め元の節と照らして数え直すか「記録なし」 と書く。 何人かで作った表をまとめるときは、 同じ名の欄の数え方が作り手ごとに違うことがある (平均に使った印だけ / 平均か fit に使った印) = 作り手の code で定義を確かめて表にし、 1 つの数え方で数え直した数と並べる。 同じ実験の後の発表に置き換わった測定は、 鍵が違うので「使われていない」 に入る = 数え方の注意に書く。
22. **<a id="combination-printed-numbers-cross-check"></a>結合の結果を印字する文書は、 印字どうしを 2 つの計算で照らしてから、 入力の表を写す** — (a) χ²・自由度・適合の確率の 3 つ: 印字の χ² の丸めの幅の両端で確率を出し、 印字の確率がその間に入るかを見る (実測: 隣の欄の χ² と自由度から出る幅の外の確率が印字されていた)。 (b) 印字の重みで入力の表の値を平均し、 印字の平均が出るかを見る。 出なければ、 同じ文書の図・本文が同じ測定に印字する値を 1 つずつ入れ替え、 出る組を探す (実測: 入力の表と図が同じ測定に別の値を印字していて、 重みで平均が出るのは図の値だけだった)。 出る組が 1 つなら、 計算し直すときの入力はその値にし、 そう選んだ理由を記録に書く。 2 つだけの結合の χ² と確率も、 どちらの値で計算されたかを分ける手がかりになる。 ずれの原因は文書からは分からない = 印字のずれとして記録し、 結果の値を引くときは印字の平均をそのまま引く。
23. **<a id="numeric-column-dropped-exponent"></a>データベースの数の欄から、 印字にある 10 のべきが落ちていることがある** — 印字が「(12 ± 3) E−5」 で、 数の欄が 12 と 3 の形。 一部の行だけに起き、 平均に使わない行にあると、 平均を再現する門は 1 つも鳴らない (実測。 門が見ない欄 = [`#fields-the-gate-does-not-read`](#fields-the-gate-does-not-read) と同じ理由)。 読み込んだ直後に、 平均に使わない行も含む全部の行で数の欄を印字と比べ、 比が印字のべきの分だけ離れる行を一覧にする。 値が 0 の行は誤差の比で見る。 表示の単位の違い ([`#display-string-units`](#display-string-units)) は同じ量の行が全部同じ比で離れるのに対し、 桁落ちはその行だけが離れる。 結果を見た後に見つけたら、 直す前と後の全部の欄を並べ、 同じデータベースを読んだ前の仕事の入力でも同じ形を探し、 効かなかったことも書く。

門を最初に回した後にこれらの読みを決めたなら、 計算の前に固定した決めごとの file に、 日付と、 どの数が合ってどの数が合わなかったかを書いてから進む。 読みの根拠に回した一回きりの計算は、 記録の隣に回せる script として置く ([`closing-sweep.md#evidence-scripts`](closing-sweep.md#evidence-scripts))。
