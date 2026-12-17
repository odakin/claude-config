# Codex app の数式表示を確かめる見本

規則と確認範囲の正本は [チャットの数式表示](../../conventions/chat-math-rendering.md#codex-app-katex)。以下を会話の返事として出し、読む画面で比較する。この Markdown ファイルのプレビューだけでは、会話本文の描画を確かめたことにならない。

文中: 条件 \(a>0\) のもとで、ガウス積分の値は \(\sqrt{\frac{\pi}{a}}\) です。波束の幅を \(\sigma_x\) とすると、不確定性関係は \(\sigma_x\sigma_p\geq\frac{\hbar}{2}\) と書けます。

A: 別行の角括弧区切りと `aligned`

\[
\begin{aligned}
I(a) &= \int_{-\infty}^{\infty} e^{-a x^2}\,dx \\
     &= \sqrt{\frac{\pi}{a}}
\end{aligned}
\]

B: 元テキストを一行にする

\[\begin{aligned} I(a) &= \int_{-\infty}^{\infty} e^{-a x^2}\,dx \\ &= \sqrt{\frac{\pi}{a}} \end{aligned}\]

C: 別行の二重ドル区切りと `aligned`

$$
\begin{aligned}
I(a) &= \int_{-\infty}^{\infty} e^{-a x^2}\,dx \\
     &= \sqrt{\frac{\pi}{a}}
\end{aligned}
$$

D: `math` 指定の fenced block

```math
\begin{aligned}
I(a) &= \int_{-\infty}^{\infty} e^{-a x^2}\,dx \\
     &= \sqrt{\frac{\pi}{a}}
\end{aligned}
```

## <a id="table-math-in-chat"></a>表の中の数式

次の二つの表と、その後の独立式を、Codex の通常の返事の本文に出す。表示が落ち着いたら、三列の位置、右端の「保持」、四つの式の記号、表外の式を照合する。

### 生の縦棒で列が崩れる例

| 項目 | 式 | 右端 |
|---|---|---|
| 閾値 | \(t\ge |x|\) | 保持 |

### 列を保つ書き方

| 項目 | 式 | 右端 |
|---|---|---|
| 普通の列 | 通常の文字 | 保持 |
| 縦棒のない式 | \(t\ge x\) | 保持 |
| 閾値 | \(t\ge\lvert x\rvert\) | 保持 |
| ノルム | \(\lVert v\rVert\) | 保持 |
| 条件付き確率 | \(P(A\mid B)\) | 保持 |
| ブラケット | \(\langle\psi\vert\phi\rangle\) | 保持 |
| 長い式 | 平方和の公式（表の直後） | 保持 |

平方和の公式は次のとおり。

\[
S_n = \sum_{k=1}^{n} k^2 = \frac{n(n+1)(2n+1)}{6}.
\]

### Markdown パーサーでの補助試験

リポジトリのルートで `python3 docs/examples/check-codex-table-math.py` を実行すると、[補助試験スクリプト](check-codex-table-math.py) が同じ見本を二つの Pandoc 入力形式で読み、列と数式の位置を照合する。

上の二つの表と表外の式を `pandoc -f markdown+tex_math_single_backslash -t html --mathjax` に渡す。GFM で試すときは、数式区切りだけをインラインの `$…$` と別行の `$$…$$` に替え、`pandoc -f gfm -t html --mathjax` に渡す。生成された HTML で、表の各行の三セルと右端の文字列、文中式と独立式の位置を比較できる。
