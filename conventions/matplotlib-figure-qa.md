<!-- doc-meta
when: matplotlib で図 (論文・研究費調書・発表スライド・様式) を生成する script を書く/直すとき + 物理の模型から図解 (バナー・表紙・スライドの飾り) を描くとき (#model-based-illustration-check) + 曲線上の点・基準線・必要量に注記と矢印を付けるとき (#annotation-colors-and-arrows) + 図の文字列の数式が `Unknown symbol` で落ちたとき (#mathtext-unsupported-commands) + スライド・文書に置く図の大きさと文字の pt を決めるとき・図の文字が頁で小さく見えるとき (#draw-at-placed-size) + matplotlib の絵を並べて短い動画 (紹介・タイトル映像、 音楽つき) を作るとき (#short-video-from-frames) + 日本語入り図のPDFで文字が欠けるとき・SVGからPDFへの変換で透明な塗りが濃くなるとき (#outlined-svg-pdf) + 点や曲線に名前を添えた図で、 名前が点・別の名前に重なるとき (#label-overlap-gate) + データの図の説明文 (caption) を書くとき・年ごとの値を線でつなぐとき (#caption-read-alone)
category: paper
summary: matplotlib 図の「全ラベル枠内」機械 gate (assert_texts_inside = render 済み extent を axes 枠と照合し 1 px 超過で図の生成自体を落とす)・既存図を置換するときの情報 inventory / snapshot / actual-render layering review・機構 fact・射程の限界・絵を ffmpeg に流して短い動画を作る経路 (#short-video-from-frames)
-->
# matplotlib 図の QA — ラベルはみ出しは目視でなく機械 gate で落とす

## <a id="label-gate-principle"></a>原則: 図 script は「全ラベル枠内」を assert で保証する

論文・研究費調書・発表スライドの matplotlib 図で「文字が枠からはみ出す」は、**目視レビューでは
構造的に取りこぼす**: 高 dpi PNG の縮小表示では数 px のはみ出しが見えず、1 箇所直すと別の
1 箇所がはみ出す whack-a-mole になる (実測: 人間 flag 3 連発まで気付けなかった)。

根治は**図 script 側に、render 済み extent を axes 枠と照合する機械 gate を組み込み、
1 px でも越えたら図の生成自体を assert で落とす**こと。導入した瞬間に gate が複数の実犯を
px 単位 (右 +13.5 / 右 +17.3 / 下 +3.5 / 下 +3.0) で特定し、1 往復で全滅した。

これは文書 layer の [`latex.md#pdf-line-collision-detection`](latex.md#pdf-line-collision-detection)
(= 生成 PDF の行 bbox 交差判定) と同じ哲学 — **「compile/render 成功 ≠ 視覚的成功」の沈黙故障を、
生成物の幾何を機械照合して build 時に顕在化させる**。図の中は本 doc、組版の行かぶりは latex.md 側。

## <a id="assert-texts-inside"></a>snippet: `assert_texts_inside`

```python
def assert_texts_inside(fig, *axes, tol=2.0):
    """全 ax.text が axes 枠内に収まることの機械 gate。

    目視レビューは縮小表示で数 px のはみ出しを見逃す。 label を足す・動かす
    たびにこの assert が render 済み extent で検査するので、 はみ出しはビルド時に落ちる。
    軸ラベル・title・legend は対象外 (ax.texts のみ = data 座標の text)。
    """
    fig.canvas.draw()
    bad = []
    for ax in axes:
        bb = ax.get_window_extent()
        for t in ax.texts:
            tb = matplotlib.text.Text.get_window_extent(t)      # 引き出し線を含めない文字だけの箱
            if not (tb.x0 >= bb.x0 - tol and tb.x1 <= bb.x1 + tol and
                    tb.y0 >= bb.y0 - tol and tb.y1 <= bb.y1 + tol):
                over = (round(bb.x0 - tb.x0, 1), round(tb.x1 - bb.x1, 1),
                        round(bb.y0 - tb.y0, 1), round(tb.y1 - bb.y1, 1))
                bad.append((t.get_text()[:18].replace("\n", "/"), "px over (L,R,B,T):", over))
    assert not bad, bad
```

呼び出しは `fig.savefig(...)` の**直前**に `assert_texts_inside(fig, ax)` (複数 axes 可)。

## <a id="label-gate-mechanics"></a>機構 fact (実測)

- **`fig.canvas.draw()` が必要** (Agg backend で OK)。extent は figure 座標 (px)。
- **対象は `ax.texts` のみ** = `ax.text()` / `ax.annotate()` の data 座標 text。
  xlabel / ylabel / title / legend / tick labels は構造的に枠外が正しいので対象外。
- assert の失敗 message に**ラベル先頭 18 字 + 4 辺の超過 px** を出すのが実用の肝
  (= どのラベルをどっちへ何 px 動かすかが 1 発で分かる。負値 = 枠内マージン)。
- `tol` は 2 px 程度 (anti-alias / rounding 吸収)。
- <a id="annotation-extent-includes-arrow"></a>**引き出し線つきの `ax.annotate(…, arrowprops=…)` は、 `t.get_window_extent()` が線の先までを含む大きな箱を返す**
  (matplotlib 3.11 で実測)。 文字だけの箱は `matplotlib.text.Text.get_window_extent(t)` で取る。 そのまま使うと、 重なっていない名前どうしを「重なる」 と数える。
- log 軸でも extent は px なのでそのまま効く。
- ⚠️ **`bbox_inches="tight"` は gate の代替にならない、むしろ発見を遅らせる**: はみ出した
  text を canvas 拡張で「保存」してしまうため、gate 無しだと PNG 上では「はみ出しても
  欠けずに見える」= レイアウト崩れに気付くのがさらに遅れる (これも gate が要る理由)。

## <a id="label-gate-scope-limits"></a>限界: gate の射程は axes 矩形のみ

- **射程 = axes の矩形枠との包含判定だけ**。「斜め線 (領域境界) の内側に収める」
  は射程外 → そこは文言短縮・配置で担保し、**目視 1 回で確認**する
  (導入当日にも「枠内だが領域外」の残余 1 件が実際に出た。gate を過信しない)。
- 図の外側 (caption との衝突・本文との行かぶり) は文書 layer の担当 =
  [`latex.md#pdf-line-collision-detection`](latex.md#pdf-line-collision-detection)。
- ラベル同士・ラベルと点の重なりも射程外 → 次の gate で見る。 legend と suptitle は、 その次の節の gate で見る。

## <a id="label-overlap-gate"></a>ラベル同士・ラベルと点の重なりの gate (点に名前を添えた図)

点の多い散布図や、 何本もの曲線に名前を添えた図では、 枠の中に収まっていても、 名前が別の点や別の名前を隠す (実測: 最初の配置で、 名前が点の列に重なっていた)。 枠の gate と同じ場所で落とせる。

```python
def assert_labels_clear(fig, ax, x, y):
    """ax の文字どうしが重ならず、 どの文字の下にもデータの点 (x, y) が無いこと。"""
    fig.canvas.draw()
    box = [(t.get_text(), matplotlib.text.Text.get_window_extent(t)) for t in ax.texts if t.get_text()]
    p = ax.transData.transform(np.c_[x, y])
    bad = [(a, b) for i, (a, A) in enumerate(box) for b, B in box[i + 1:] if A.overlaps(B)]
    bad += [(a, "点の上") for a, A in box
            if ((p[:, 0] > A.x0) & (p[:, 0] < A.x1) & (p[:, 1] > A.y0) & (p[:, 1] < A.y1)).any()]
    assert not bad, bad
```

- 軸の端に寄せて描いた点は、 描いた位置の座標 (端に寄せた後の値) を渡す。
- 線が文字の下を通るか、 引き出し線が別の名前を横切るかは見ない → 原寸の画像で 1 回見る。
- 足したら、 名前を 1 つ点の上にずらして、 落ちることを 1 回確かめる。

## <a id="legend-and-suptitle-gate"></a>凡例と上の題の gate (多パネル図)

`assert_texts_inside` は `ax.texts` しか見ないので、 凡例が曲線を覆う・上の題 (suptitle) がパネルの題に重なる、 は素通りする。
対数軸の曲線が隅まで埋まる多パネル図では、 単パネルの家の様式 (凡例を枠の中) が成り立たないことがある (実測: 3 枚組で、 どのパネルにも凡例の入る空きが無かった)。

- **凡例を枠の中に置くなら**: 各 `Line2D` の data 点を `ax.transData.transform` で画面座標にし、 凡例の `get_window_extent()` の箱の中に入る点が無いことを assert する
  (枠の外に切られた点 = 縦の範囲の外は除く。 太い線は点より太いので、 窮屈なら箱を少し広げて判定する)。
- **空きが無ければ図の凡例 (`fig.legend`) を図の下に出し**、 その箱が図の中に収まり、 どのパネルの `ax.get_tightbbox(renderer)` (枠・目盛の字・軸名・パネルの題を含む) とも交わらないことを assert する。 suptitle の箱 (`fig._suptitle.get_window_extent`) も同じ判定に入れる。
  凡例を外に出したことは、 家の様式から違えた点として script のコメントと報告に理由を書く。
- **`tight_layout` の機構 fact (matplotlib 3.9 で実測)**: `tight_layout` は suptitle の分の余白を自分で取る。 その上で `rect` の上端を 1 未満にすると余白が二重になり、 題とパネルの間が大きく空く。 凡例を下に出すときは `rect=(0, 下の余白, 1, 1)` から始め、 詰めたいときは上端を 1 より少し大きくして、 上の gate で重なりが無いことを確かめる。
- gate を足したら、 わざと重ねた配置 (凡例を上にずらす) で落ちることを 1 回確かめる。

## <a id="figure-replacement-information-audit"></a>既存図の置換は情報 inventory → 一旦 hoist → 明示的に prune

共同著者や過去の自分が作った図を描き直すとき、見た目の改善だけで置換すると、旧図が担っていた情報が黙って消える。着手前に旧図と caption から、少なくとも配置・座標と向き・時間窓・物体や検出器の範囲・重なりや因果関係・代表値と readout・記号対応・極限や適用条件を列挙する。新図の各項目に `preserved`、`translated`、`omitted by explicit author decision` のいずれかを付ける。判断不能を「不要」として落とさない。

最初の比較版では、移せる情報を一度すべて新図へ載せて欠落を可視化する。その後の簡略化は、重複・混雑・本文や caption への移管を一項目ずつ判断して行う。この「一旦 hoist」は最終図を情報過多にする指示ではなく、暗黙の削除を防ぐ review 順序である。採否の判断は project の DESIGN、現行 generator と出力は project の図 source、比較表は project の review note が所有する。

広い変更の直前には、generator、PDF/PNG、caption を日付と入力状態 ID を持つ snapshot に保存する。snapshot は復元用で、現行の表記・綴り・後続修正の正本にしない。どの file と figure environment だけを戻すかを書き、原稿全体を古い snapshot で上書きしない。一般の snapshot 命名は [`expensive-intermediate-artifacts.md#snapshot-artifact-naming`](expensive-intermediate-artifacts.md#snapshot-artifact-naming) に従う。

artist の source と z-order が正しく見えても、最終 render では線・塗り・arrowhead・label が同色や近い色で重なって消える。変更ごとに実際の PDF または原寸 PNG を確認し、次を別々に見る。

- arrow の shaft と head が背景・曲線・塗りの上で両方読めるか
- 軸線と通常の axis arrow、tick、平均や閾値の guide が同じ役割に見えるか
- label が指す対象と同色・同 z-order に埋もれていないか
- 片方の panel の意味を変えたとき、panel title、軸、caption の名詞も同時に変わったか
- caption に残した時間窓・正規化・parameter が、図で実際に計算したものと一致するか

自動 bbox gate は文字の枠外だけを検出し、同色重なりや semantic な欠落を検出しない。情報 inventory と actual-render review は `assert_texts_inside` の代替でなく補完である。

関連: スライド文脈の図生成 (日本語フォント・CJK PDF 罠・オリジナル模式図) は
[`beamer-slides.md#generate-figures-not-scavenge`](beamer-slides.md#generate-figures-not-scavenge)。

## <a id="read-back-published-figure"></a>図を pixel から数値に読み戻して本文と突き合わせる (2026-09-12)

図と本文の整合は目視では判定できない。**完成した図 (PDF / PNG) を数値に読み戻す**と、
「図の境界線が本文の式と同じ関係か」「図の点が本文の桁と合うか」が数値で言える。
道具 = [`scripts/read-plot-axes.py`](../scripts/read-plot-axes.py) (枠と目盛りを自動検出 → 軸較正 →
塗り潰し marker の重心 `--dots` / 網掛け帯の上下端 `--bands` / 境界線の傾き `--line` を data 座標で返す、
`--selftest` は foil つき)。vector 経路の姉妹 = `ai-collaboration/scripts/svg-contour-extract.py`
(published figure の path から輪郭を復元。元が SVG で輪郭そのものが要るならこちら)。

使いどころは 3 つとも「自分では気付けない」類:

1. **自分の図 vs 自分の本文** — 図の境界線が本文の定義式から導けるか。実測 (2026-09): 対数平面の
   境界線を読み戻すと `log x + log y = const` で、本文の閾値条件そのものだと確認できた。逆に
   ずれていれば、図の生成時の parameter が本文と違う (= 最も発見しにくい種類の不整合)。
2. **図の点 vs 本文の桁** — 図に打った代表点の座標を読み、本文が書いた桁と比べる。実測では
   本文の値と図の点が 10³ ずれていた (本文が上限を「≲」 で書いていたので誤りではないが、検算する
   読み手には矛盾に見える = [`kakenhi-proposal.md#mock-review-and-claims`](kakenhi-proposal.md#mock-review-and-claims)
   の「同一量の別表式は定義点で恒等式に繋ぐ」の検出器)。
3. **他人の図** — referee・審査委員として、本文の主張が図から読めるかを検算する。

⚠️ **読み取り精度の下限は 1 pixel 相当**。script は `1px=` として dex (log 軸) を印字するので、
**それより細かい桁を主張しない**。300 dpi で 3 桁分の対数軸なら 1 px ≈ 0.01 dex 程度、
図を小さく crop すると簡単に 0.1 dex まで粗くなる。

⚠️ **枠の内側に文字がある図では、文字が marker や帯と誤検出される**。対策は 2 つとも実測で決めた:
marker は**円形度** (面積 ÷ bbox の内接円の面積) と縦横比で落とす、帯は「枠高の 1% 未満の run を
捨てる」(固定 3 行では文字の行が偽の帯 2 本になった)。⚠️ 円形度を**素の充填率** (面積 ÷ bbox) で
測ってはいけない — 離散化のため**どんな円盤でも 0.66〜0.75 にしかならず** (πr²/(2r+1)² が π/4 に
下から漸近する)、0.75 を閾値にすると本物の marker が境界に乗る。π/4 で割って正規化すると
大きさに依らない量になり、円盤 0.84〜0.95 / 文字 0.76 以下と分離する。

⚠️ **検出数は下限として読む**。円形度で選ぶので、**矢印や線に接した marker は円形でなくなり落ちる** —
同じ図で 2 点取れた実装と 1 点落ちた実装があった。返ってきた数が図の見た目と合うかを必ず目で確認する。

⚠️ 境界線 fit は残差が大きいとき `trustworthy: false` を返す (判定 = 最大残差が軸幅の 5% 未満
**かつ** rms < 0.1 dex)。**この警告が出た fit の傾きは使わない** — 数値が返ってくること自体は
正しさの証拠ではない。実測 2 例: 凡例の箱を追った fit が slope −0.96 / rms 2.06 dex を返した
(真値 −1。上 30% を捨てると −1.0015 / rms 0.022)、別の図では文字と網掛けを拾って −0.83 を返した。

独立実装との突合が効く: 同じ図の網掛け帯の上下端を、独立に書いた 2 実装と手計算の 3 者で読み、
log₁₀ で小数 2 桁まで一致した (= 読み取り自体の検証になる)。図を読み戻す作業は**他の誰かが同じ図を
読んだ値と突き合わせられる**ので、重要な図では独立に 2 回読む。

## <a id="computed-annotation-labels"></a>図に印字する数値は計算した値から文字列を作り、 文字列ごと assert する

図の中に数値を書く (曲線上の点の値・基準の距離・凡例の parameter) とき、 文字列を手で打つと、 入力や式を変えたときに曲線だけが新しくなり、 横の数字は前の値のまま残る。
本文・caption の数値と図の数字の食い違いは、 目視でも上の読み戻しでも拾いにくい (読み戻しは曲線の位置を測るが、 横に書いた数字の正しさは測らない)。

- 文字列は計算した値から作る。 有効数字と単位を決める小さな format 関数を 1 つ持つ (指数表記なら `$4.6\times10^{-19}$`、 長さなら桁に合う単位を選んで `$0.46\,\mu\mathrm{m}$`)。
- その文字列を、 本文・caption に書く丸めた値と `assert` で照合する。 計算が変わると図を作る段で落ちる = 本文と caption を直す合図になる。 凡例の parameter (本文で丸めて書く幅やエネルギー) も、 入力から丸めた文字列が本文の書き方と同じかを照合する。
- 照合の相手の値は、 図の script が import する計算の側と、 既存の検算 script が assert している値に置く。 図の script に数値を二重に書かない。
- 実測: 手で打った注記を計算の値から作る形に替えたとき、 本文に書く丸め (2 桁) と図の文字列を同じ関数で揃えられ、 その照合を図の検査の一部にできた。

## <a id="model-based-illustration-check"></a>図解を物理モデルから描くときは、 模型の性質を数値で確かめてから出す

バナー・表紙・スライドの飾りのように「見た目のための図」 でも、 物理の模型から描くなら中身は正しくする (見る人は物理の人)。 見た目が良いまま模型が壊れている、 は普通に起きる:

- **何を模型にしたかを script の docstring に書く** (式・定数・出典の種類・合成であること)。 実データでないなら「合成」 と明記する
- **その模型が満たすはずの量を 1 つ以上、 数値で確かめて print する**: 厳密解との一致 (例: 2 次元イジング模型の自発磁化と Onsager の式)、 包絡線を越えないこと、 同じ時刻の点が乗るはずの曲線からのずれ、 既知の飛程・閾値との一致
- **よくある壊れ方 (実測)**:
  - 「等時間隔」 のつもりで各軌道を同じ個数に等分していた (軌道ごとに Δt が違う = ストロボ写真にならない)
  - 物質中の粒子のエネルギー損失を 1 桁取り違え、 飛跡の長さが非物理的になっていた (公式から長さを出す形に直した)
  - 対称性で等価な 2 状態のどちらに落ちるかが乱数で決まり、 意図した配色 (低温 = 寒色) と逆になった (対称操作で揃える)
- 描いた画像は必ず目で見る (配置・切れ・潰れ)。 数値の検査と目視は別の失敗を捕まえる

## <a id="multi-panel-correspondence"></a>多パネル図は色・題・線でパネルどうしの対応を見せる

同じ量を別の見せ方 (3D・上から見た図・断面) で並べる図では、 読者は「どのパネルとどのパネルが同じ条件か」「どの線がどの断面か」 を色と形で拾う。 対応が説明なしで読めないと、 caption を読んでも図が意味不明になる (実測: 1 枚の図を著者の指摘で下の順に直した)。

1. **同じ条件には図の全部の要素で同じ色を使う** — 3D の面、 上から見た図の colormap、 断面の曲線、 colorbar まで 1 色の系統で揃える。 主役の条件 (本文の主な regime) を落ち着いた基調色、 もう一方の条件を強調色にする。 colormap を条件ごとに分けたら colorbar を並べて目盛を 1 組にし、 caption に「色は条件、 濃さは値」 を 1 文で書く。 明るさの段階を揃えた colormap にすると、 同じ濃さが同じ値を表す。
2. **並ぶパネルの題は同じ型の句にする** — 片方が名詞句で片方が別の構文、 にしない。 条件の値は題の 2 行目に同じ形で書く。
3. **派生パネル (上から見た図・断面) の題に自分のパネル記号を入れない** — 「(c) top view of (a)」 でなく「top view of (a)」。 記号は派生元を指すときだけ使う。 記号は飛ばさず振り直す (a, b, e と飛ばさない)。
4. **引いた線は、 何の線かが caption か凡例で分かるものだけ残す** — 説明の無い補助線は消す。 範囲内でほぼ平らになって情報が見えない線を残すなら、 なぜそう見えるかを caption に言葉で書く。 主役の線 (光円錐のような基準) を実線、 従の線を破線にする。
5. **断面のパネルは、 上段の断面線と同じ色を断面の軸線に付ける** — どこを切ったかが説明なしで読める。
6. **比較のパネルは他のパネルと同じ尺度にする** — 他が linear なら linear。 尺度を変えて見えなくなった主張 (裾の値など) は caption から落とすか、 別の図で見せる。
7. **図の軸のためだけに補助記号を定義しない** — 軸は元の量の比で書く (定義した記号は読者の記憶を占める)。
8. **模式図の parameter は、 物理的な意味が無ければ切りの良い値にする** (√2 から来た 0.707 より 0.7)。

## <a id="curve-end-marks-and-band-ends"></a>曲線の端の印と、 2 本の曲線に挟まれた帯の端 (実測)

parameter を走査して描いた曲線と、 2 本の曲線に挟まれた帯 (上限と下限の間) で、 読者が「折れ線」「はみ出し」 と言った形。 どれも data でなく描き方の問題だった。

1. **斜めに来る曲線の端に向きのある印 (`"|"` や `"_"`) を打たない** — 線の端に縦の棒が付くと、 線がそこで折れたように見える。 端を示すなら文字 (値や名前) を脇に置くか、 向きの無い印 (小さい点) にする。 印を消す前に、 端の数点の data が単調かを数値で見て、 折れが data でないことを確かめる。
2. **帯の上限と下限は同じ parameter 範囲で走査する** — 片方だけ範囲を広く取ると、 帯の端から線がはみ出し、 読者は「帯はどう決めたのか」 と問う。 片方が端で発散して描けないなら、 両方をその手前で切り、 切った理由と値を caption に書く。
3. **帯の端は直線で結ばない** — 端の点どうしを直線で結ぶと、 塗りの端が斜めの折れ線になる。 端は「parameter を端の値に固定して、 上限から下限へ動かした軌跡」 で閉じる (= その帯の定義どおりの境界)。
4. **境界が parameter の対数で動くなら、 その側は log 等間隔で走査する** — 線形の刻みでは端の近くに点が足りず、 端が折れて見える。
5. **読者が「ここが折れて見える」 と言ったら、 直す前にその場所の pixel を切り出して拡大し、 どの描画要素がそう見せているかを見る** — 描き方の候補 (帯の端・印・刻み) は複数あり、 推測で 1 つ直すと別の要素が残る (実測: 帯の端を直して、 原因だった端の印を残した)。 `PIL` で `crop` → `resize` → 見る、 と、 端の数点の data を print する、 の 2 つで切り分けが済む。

## <a id="annotation-colors-and-arrows"></a>注記の色と矢印 — どの注記がどの点を指し、 どの矢印がどこから出るかを見せる

曲線の上の点 (端点・極大・観測の基準点) に注記を付け、 水平の基準線と「足りない量」 の矢印を足した 1 枚の図で、 通読で止められた形 (実測)。
図の数値が正しくても、 読者が「どの文字がどの点の話か」「この矢印はどこから出ているか」 を追えないと読めない。

1. **注記ごとに色を 1 つ割り当て、 点の印・文字・引き出し線を同じ色にする**。 別の注記は別の色にする。
   灰色と黒だけで済ませない: 注記を灰色で揃えると、 同じ灰色の基準線 (水平線とその label) と区別がつかない。
   色覚に配慮した Okabe–Ito の色 (`#0072B2` `#D55E00` `#009E73` `#CC79A7` など) から選び、 主役の曲線は黒のままにする。
2. **矢印は、 何を表すかに合わせて出どころを決める**。 曲線に沿った動き (時間発展・転がり) は、 曲線の上に矢尻を置く。
   曲線から離れた弦の矢印は、 どの点から出てどこへ向かうのかが読めない。 向きを示す矢尻は 1 つにする (並べても情報は増えない)。
3. **「足りない量」 は、 それが要る場所に縦の矢印で置き、 値を label に書く** (例: 基準線から極大までの差)。 2 点を斜めに結ぶ矢印にしない。
4. **同じ時点を指す 2 つの量の高さが違うなら、 違いを図と label の両方で見せる** — 曲線上の点 (その位置での量) と水平線 (全体の量) がずれていると、
   読者は「合っていない」 と止まる。 2 つを短い縦線で結び、 label に関係式 (どの寄与の分だけ違うか) を書く。
5. **読者が最初に聞く基準点を印す** (例: 観測が参照する点・規格化の点)。 図にその点が無いと、 本文の数値と図を結べない。
6. **色・矢印を変えたら原寸の PNG で見直す** ([#figure-replacement-information-audit](#figure-replacement-information-audit) の actual-render review)。
   文字が線に重なっていないか、 引き出し線が別の点を指して見えないかを見る。

## <a id="axis-range-and-series-labels"></a>縦軸の範囲と系列のラベル — 比べたい差と誤差棒が見える範囲に詰め、 ラベルは線の隣に

測定値を誤差棒つきで並べ、 まとめた値の帯や基準の線を重ねる図で、 見る人に止められた 2 つの形 (実測)。

1. **縦軸は、 比べたい差と誤差棒の長さが読める範囲に詰める** — 外れた点まで全部入る広い範囲にすると、 誤差棒が線の太さほどに縮み、
   帯の中心線や基準の線のほうが太く見えて、 比べたい差が読めない。 範囲の外に出た点は消さず、 軸の端に三角の印と個数を置き、
   値は図の下の注記に書く。 全点の散らばりも見せたいなら、 範囲を広げた版を別の図として並べる (1 枚で両方を兼ねない)。
2. **系列のラベルは引き出し線で遠くから指さない** — 右端に並べたラベルから線へ引き出し線 (矢印) を引くと、 線が交わってどのラベルがどの線かを追えない。
   ラベルを対応する線のすぐ上か下に、 線の上下の順のまま置き、 ラベルの頭に線と同じ色の短い線を添える (凡例を図の中に溶かす形)。
3. 範囲やラベルを変えたら原寸の PNG で見直す ([#annotation-colors-and-arrows](#annotation-colors-and-arrows) の 6 と同じ)。

## <a id="draw-at-placed-size"></a>スライド・文書に置く図は、 置く大きさ (インチ) で figure を作る

matplotlib の文字の大きさと線の太さは pt で決まる。 大きな figure で描いて小さく置くと、 置いた比の分だけ文字も線も縮む
(実測: 幅 6 インチで描いた図を頁の上で 3 インチに置き、 12pt の指定が頁で 6pt 前後になった。 組版の log にも overfull にも出ない)。

- **figure の大きさ = 頁の上で占める大きさ**: `plt.figure(figsize=(置く幅, 置く幅 × 縦横比))` で描き、 TeX 側は `\includegraphics{fig.pdf}` と大きさを付けずに置く (= 1:1)。 置く幅は、 その図を置く欄の幅 (列の幅・本文の幅) から先に決める
- **文字は本文より 1〜2pt 小さく**: 本文が 11pt なら図の文字は 9〜10pt。 図ごとに描く大きさが違っても、 頁の上の文字の大きさが揃う
- 実寸に直すと文字が相対的に大きくなるので、 ラベルの位置が重なる・枠からはみ出す = 直した後に [#assert-texts-inside](#assert-texts-inside) と原寸の画像で見直す
- 文字の無い飾り (表紙の絵・模様) を縮めて置くときは、 線の太さを置いた大きさで見て決める

## <a id="mathtext-unsupported-commands"></a>mathtext に無い LaTeX の命令

matplotlib の mathtext は LaTeX の部分集合で、 `\tfrac` のような命令を知らない。
図の文字列に書くと、 描画の時点 (`tight_layout()` / `savefig()`) で `ValueError` (`ParseFatalException: Unknown symbol: \tfrac`) で落ちる (実測)。
`\frac{3}{2}` か `3/2` に書き換える。 本文の TeX と同じ macro で図の文字を書きたいなら `rcParams["text.usetex"] = True` で TeX に描かせる (TeX の install が要る)。

## <a id="missing-glyph-fallback"></a>日本語の font に無い字 (上付きの + と − など) が豆腐になる

`UserWarning: Glyph 8314 (\N{SUPERSCRIPT PLUS SIGN}) missing from font(s) Hiragino Sans.` の類は警告だけで、 図は四角 (豆腐) のまま書き出される。
macOS のヒラギノ角ゴには、 上付きの ⁺ (U+207A) と ⁻ (U+207B) が無い。 ⁰・下付きの数字・± は出る (実測)。
`rcParams["font.family"] = ["Hiragino Sans", "DejaVu Sans"]` と並べると、 無い字だけ後ろの font で描かれる (matplotlib 3.6 以降、 PNG で実測)。 書き出しの警告を捨てずに読み、 描いた図を開いて見る。

<a id="hiragino-in-pdf"></a>**PDF に書き出す図には、 ヒラギノのような OS の日本語 font を並べない** (matplotlib 3.9 で実測):

- 既定の `pdf.fonttype` (3) では、 その font の字が 1 つ入るだけで `UnicodeEncodeError: 'ascii' codec can't encode characters` で書き出しが止まる。 図の字が英字だけでも、 日本語の font を先頭に並べていれば、 対数の軸の目盛 (10³ など) で止まる = 線形の軸で通った script が、 軸を対数にした時に落ちる。
- 42 にすると書き出しは通り、 文字の抽出も正しいのに、 描いた頁では日本語も目盛の数字も消える = 抽出で確かめず、 頁を画像にして見る。
- 英字だけの図は、 日本語の font を並べない。 日本語の要る図は、 原ノ味の OTF を `addfont()` で登録して既定の 3 のまま書き出す ([`latex.md#matplotlib-cjk-figure-embedding`](latex.md#matplotlib-cjk-figure-embedding))。

## <a id="short-video-from-frames"></a>matplotlib の絵を並べて短い動画 (数十秒の紹介・タイトル映像) を作る

- **経路**: figure を 1920×1080 (`figsize=(19.2, 10.8), dpi=100`) で 1 枚ずつ描き、 `fig.canvas.buffer_rgba()` の bytes を ffmpeg の標準入力 (`-f rawvideo -pix_fmt rgba -s 1920x1080 -r 30 -i -`) に流して、 `-c:v libx264 -pix_fmt yuv420p -movflags +faststart` で書く (`yuv420p` = 標準の player がそのまま開く)。 PNG を書かないので速い (実測: 30 秒 900 枚が数十秒〜1 分)。 matplotlib の animation の仕組みを経由せずに書ける
- **時刻 t から 1 枚を描く関数** `draw(ax, t)` にし、 場面は t の区間で分ける。 同じ関数で、 指定した時刻の静止画を書く口 (`stills 5 15 …`) を付け、 全体を書き出す前に配置を見る
- **締めのある仕事は粗い版を先に置く**: `<名前>.part.mp4` に書いて、 書き終えてから `os.replace` で本名にする = 置き場の file は常に再生できる。 直しは別名で書き、 長さを確かめてから置き換える
- **確かめ方**: `ffprobe -show_entries format=duration:stream=codec_type,nb_frames` で長さ・枚数・音の流れの有無。 `ffmpeg -ss <t> -i <file> -frames:v 1` で場面ごとに 1 枚を切り出し、 文字の切れと重なりを目で見る。 音は `-af volumedetect` の `max_volume` が 0 dB 未満
- **検証の記録を再実行で失わない**: 共通の [`inspect-video.py`](../scripts/inspect-video.py) は動画の SHA-256・規格・全編デコード・抽出静止画を実行ごとに別の空 directory へ保存する。目視した文言・配置の記録は同じ SHA-256 に結び付けて別 file に保つ。再生成の候補の検査も別 file に書き、納品版の検証記録と分ける。動画の hash が変わったときは、新しい動画の静止画を再確認する
- **Pillow の細い曲線は大きく描いて縮小する**: 低解像度で線を描いて拡大すると、曲線の階段状の端も拡大される (実測)。線を出力の縦横 2 倍で描き、線幅も 2 倍にして、`Image.Resampling.LANCZOS` で出力寸法へ縮小する。発光のぼかしは縮小した別 layer に掛けて合成すると、全画素の大きな blur を避けられる。文字は出力解像度の透明画像として cache し、背景と別に合成する
- **macOS の日本語 font 名の照合**: file 名の濁点が分解されている場合がある。表示名を比較するときは `unicodedata.normalize('NFC', path.name)` を使い、font を開くときは探索で得た実際の `path` を渡す
- **動き**:
  - 静かな文字の登場 = `x = clip((t - start) / duration, 0, 1)`、`p = 1 - (1-x)**4` を使い、位置を `y + distance*(1-p)`、透明度を `p` にする。登場後は位置を保って読める間を取り、最後の案内は動画の最終フレームでも読める状態に保つ。動く線と補足文が重なる場面は、補足文の明るさ・線の位置をその場面の静止画で調整する
  - 出てくる文字を弾ませる = 大きさに `1 - exp(-5x)·cos(9x)` (x = 出始めからの時間 ÷ 0.45 秒) を掛ける (行き過ぎて戻る)
  - 拍に合わせる = 拍 (120 BPM なら 0.5 秒) ごとに表示範囲を少し内側へ寄せて戻す (`z = 0.12·exp(-(t mod 0.5)/0.07)` を xlim・ylim に足し引き)。 文字は pt で決まるので大きさが変わらず、 図形だけが弾む
  - 動画投稿サイトの「テロップ」 風の字 = 太い字 (macOS ならヒラギノ角ゴシック W8・W9 の `.ttc` を `FontProperties(fname=…)` で直接渡せる) を白か原色で塗り、 `path_effects=[withStroke(linewidth=字の pt × 0.22, foreground=黒に近い色)]` で太く縁取る。 明るい地でも読める
- **画面の外から入る線 (光線・軌道) の端を画面の中で切らない**: 始点が画面の中にあると縦の切り口が見える (実測)。 始点を画面の外に置くか、 `LineCollection` で区間ごとに alpha を 0 から上げて淡く出す。 区間ごとの alpha で太い半透明の線を描くと、 丸い端 (`capstyle="round"`) が継ぎ目で重なって点々に見える = `capstyle="butt"` と `joinstyle="round"` にする (実測)
- **音楽はその場で合成すると権利の心配が無い**: キック = 周波数を 160 Hz から 50 Hz へ落とす正弦波、 クラップ = 雑音の短い減衰、 ハイハット = 雑音の差分、 ベース・和音の裏打ち・旋律。 合計を `tanh` で軽く丸め、 最後の 0.5 秒ほどで fade し、 最大を 0.85 程度に揃えて WAV に書く。 映像を書く同じ ffmpeg に 2 つ目の入力で渡し、 `-map 0:v -map 1:a -c:a aac -shortest`。 合成の音の罠 = [`podcast-audio-finishing.md#synth-bgm-sound-pitfalls`](podcast-audio-finishing.md#synth-bgm-sound-pitfalls)
- **スライドと同じ素材から紹介動画を作ると、 スライドの見た目 (地・色・字の階層) を動かしただけのものになりやすい**。 頼んだ人は動画にスライドと別の役 (楽しさ・勢い・音楽) を求めていることがある (実測)。 作り始める前に調子 (スライドに揃える / 別の楽しい調子) を 1 行で確かめるか、 締めが迫っていれば両方を出す

## <a id="caption-read-alone"></a>図の説明だけを読む人が誤る所は、 説明の中で断る

図と説明は本文から離れて読まれる。 本文や作業の記録に断りが在っても、 説明に無ければ、 読む人には無いのと同じ (実測: 記録の本文には断りが在り、 説明の案だけに無いのを、 検収で見つけられた)。
データの図の説明を書いたら、 次の 4 つを、 説明だけを読んで答えられるかで確かめる。

1. **印の無い点は、 何が無いのか** — 「決まりをみたした点は塗り、 みたさない点は白抜き」 と描くと、 白抜きは「その現象が無かった」 と読まれる。
   決まりが別の理由で印を落とした点 (数が足りない・精密さが足りないなど) が混じるなら、 その点を名指して「印が付かないだけで、 無かったという意味ではない」 と書く。
2. **差を誤差で割った図は、 割った誤差に何を入れたか** — 比べる相手 (後の値・基準の値) の誤差を入れたかを書き、 主な割合は、 入れた数と入れない数を両方書く。
   「正しければ 95%」 の線は相手の誤差が無いときの数なので、 片方だけだと、 名目との差の大きさを読み違える (実測: 元の表には両方の数が在ったのに、 図と説明は片方だけだった)。
3. **同じ名前の量が 2 つ以上あるとき、 どれか** — 別々の一覧から取った同じ量の点が並ぶと、 1 つの量の時間変化に見える。 出どころを書くか、 線でつながない理由を書く。
4. **年ごと・版ごとの値を線でつなぐ前に、 記録に無い年を数える** — 抜けた年をまたいで線を引くと「その間は変わらなかった」 と読まれ、 値がいちばん動いた時期が抜けていても図からは分からない (実測)。
   抜けの無い別の記録で描けるならそちらを使い、 使えなければ線を切って、 抜けた年を説明に書く。

## <a id="regenerated-figure-identity"></a>作り直した図が「変わらない」 ことを確かめる — sha256 と、 違ったときの比べ方

計算の側を直して図を作り直し、 「図は変わらない」 を完了条件にするとき。

- **sha256 で比べられる形にする**: `fig.savefig(path, metadata={"CreationDate": None})` = 作成日時を書かないので、 同じ値からは同じ bytes の PDF が出る。 直す前の code で 1 回作り直し、 commit 済みの file と sha256 が合うことを先に見る (合わなければ、 比べる前から作り直しが再現しない)。
- **正しくした計算でも sha256 は変わりうる**: PDF の backend は path の座標を pt の小数 6 桁に丸めて書く = 値の $10^{-15}$ 程度の変化でも、 丸めの境目にある 1 点の座標が 1 桁変わる (実測: 1 点が $2\times10^{-6}$ pt)。 そのとき生の bytes はほぼ全体が違って見える (中身の流れが Flate で圧縮され、 後ろの object の位置もずれるため) = `cmp` の件数は差の大きさを表さない。
- **違ったら中身で比べる**: `stream … endstream` を `zlib.decompress` で展開して並べ、 `diff` する (描画の命令と座標が行で出る)。 流れの外は、 流れを伏せて行ごとに突き合わせ、 差が流れの長さ (`/Length`) と目次の位置 (xref の各行・`startxref`) のずれだけかを数える。 PNG は画素ごとの差を数える (差のある画素の数と、 最大の段差)。
- **報告は差の中身で書く**: 「sha256 が変わった」 で止めず、 「座標 N 点、 最大 Δ pt / 画素 M 個、 最大 k 段」 と書く。 「sha256 不変」 が依頼の条件で、 より正しい計算がそれを破るなら、 両方の形と差を並べて依頼元に決めてもらう (どちらかを黙って選ばない)。


## <a id="outlined-svg-pdf"></a>日本語の文字をSVGでパスにしてPDFへ渡す — 透明な塗りも比べる

matplotlibからCJKフォントを直接PDFへ埋め込む経路で文字が欠ける場合は、文字を描く段階で
SVGのパスへ変え、そのSVGをPDFへ変換する方法がある。壊れたPDFを後からパス化する経路とは異なる。
直接埋め込みの既知の症状は [LaTeXの図取り込み](latex.md#matplotlib-cjk-figure-embedding) を参照する。

```python
import io
import fitz
import matplotlib

svg = io.BytesIO()
with matplotlib.rc_context({'svg.fonttype': 'path'}):
    fig.savefig(svg, format='svg', facecolor=background)
with fitz.open('svg', svg.getvalue()) as source:
    pdf_bytes = source.convert_to_pdf()
with fitz.open('pdf', pdf_bytes) as pdf:
    pdf.save(output_pdf)
```

- 元のfigureのPNGと、変換後PDFを画像化したものを並べ、CJK・数字・記号の字形と色を確認する。
  パス化すると文字検索・コピーのための文字層は失われる。文字層が必要な成果物は別の書体・埋め込み経路で検証する。
- SVGからPDFへの変換では、塗りの透明度が保持されず、淡い帯が元の色のまま濃く出ることがある (実測)。
  背景が単一色で、帯がほかの塗りと重ならない図なら、RGB各成分を
  `opaque = alpha * foreground + (1 - alpha) * background` で先に混ぜ、
  PNG・SVGの両方へ同じ不透明色を渡す。重なる図形や透明背景は、透明度を保持する経路で描画を比べる。
- 文字と色の片方だけの修正で検証を終えず、修正後の最終PDFを画像化してもう一度見る。
