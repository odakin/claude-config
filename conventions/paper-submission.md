<!-- doc-meta
when: 論文投稿ポータル (ScholarOne / Editorial Manager / arXiv) へ submit するとき + 投稿した論文の判定・採択の通知を受け取ったとき (#share-decision-with-coauthors) + 論文が掲載された後に arXiv の journal-ref と ORCID へ反映するとき (#after-publication)
category: paper
summary: 論文投稿ポータル (ScholarOne / Editorial Manager / EJP / arXiv) 経由の submit の落とし穴 (= Chromium fork の広告 blocker で generic upload error → Safari 第一選択 / 非標準 TeX package 〔revtex4-2 / tikz-feynman〕 を source zip に同梱 / cover page metadata form は LaTeX source と独立管理 / Type1 font は soft 要求 / arXiv は最終 PDF 拒否 = source から自動ビルド 〔v1/v2 共通〕 + **arXiv は source を公開する** = コメント除去・`.bbl`+`.bib`+`.bst` 同梱・元原稿と PDF テキスト一致を gate にした package 〔`scripts/arxiv-package.py`〕、 投稿画面 v1.5 の各段で見るもの、 package 作成後に原稿が動く race、 締切・公開時刻、 primary category と SCOAP3、 **公開直後の引用依頼を journal 投稿の前に仕分ける** 〔個人名なしの宛名は名前検出に掛からない = arXiv 番号で検索〕)、 投稿 checklist + **投稿後の status 追跡** (= ポータルの role 略語 AE/EIC/ADM の役割分担・status 階梯の読み方・共著者も自分の account の Co-Authored 欄で閲覧可〔2026-08-21 訂正〕・**著者向け status API は無い** = 中間 status はメールされず Author Center のみ・decision はメール + 定期実読 backstop の 2 重・Claude 操作ブラウザに user が login すれば Claude が直接読める・催促の宛先) 込み、 paper-audit / rebuttal-letter / peer-review-workflow / erad-submission の 5 兄弟目 (投稿 side)
-->
# Paper Submission Workflow (= 投稿ポータル経由の落とし穴と定型対処)

論文投稿ポータル (Springer ScholarOne Manuscripts / Elsevier Editorial Manager / IOP EJP submission / arXiv 等) 経由で journal / preprint server に投稿する時の、 **ポータル固有の落とし穴 + 定型的な対処** の SoT。 Overleaf 連携経路は別 doc: [`overleaf-integration.md`](overleaf-integration.md)。

**Sibling docs** (= 論文 lifecycle を分担): 自分 paper の internal audit = [`paper-audit.md`](paper-audit.md) / 投稿後の referee report への返信 = [`rebuttal-letter.md`](rebuttal-letter.md) / 自分が referee として外部評価 = [`peer-review-workflow.md`](peer-review-workflow.md) / grant 申請 = [`erad-submission.md`](erad-submission.md)。 本書 (= paper submission) はこれら 4 の方向違いで、 完成した論文を journal / arXiv に **出す**側。

## <a id="tldr"></a>TL;DR — 詰まりやすい 7 点と第一選択の対処

| # | 症状 | 第一選択の対処 |
|---|---|---|
| 1 | 投稿ポータルで generic upload error (Editorial Manager 系) | **別ブラウザで retry** (§[browser-fallback](#browser-fallback))。 font/PDF/ファイル名の技術問題より先にブラウザを疑う |
| 1b | ブラウザを替えても generic upload error、 PDF 1 つでも落ちる (進捗に package の `.tex` の変換が出る) | **一覧の「Remove All Files」 で、 zip を展開して上げた残骸を全部消す** (一覧が「No files uploaded」 でも残っていることがある、 §[extracted-residue-blocks-uploads](#extracted-residue-blocks-uploads)) |
| 2 | "Missing resources referenced by the TeX document" (revtex4-2 / tikz-feynman 等が Missing 判定) | ローカル TeX 環境から `.cls`/`.sty`/`.rtx`/`.tex`/`.lua` を **source zip に同梱** (§[package-bundling](#package-bundling)) |
| 3 | Cover page の author affiliation が LaTeX 修正で追随しない | **Authors & Institutions form を別途更新** (§[form-vs-source-independence](#form-vs-source-independence)) |
| 4 | "PDF should embed only Type1 fonts" 警告 | figure PDF に TrueType Courier 混入 が典型。 soft 要求のため実運用では通ることが多い、 blocker になったら figure 再生成 (§[type1-fonts](#type1-fonts)) |
| 5 | arXiv upload で processing error | **PDF は source tarball に含めない** — arXiv は source から自動ビルド (v1 / replace-file 全 version 共通、§[arxiv-source-only](#arxiv-source-only)) |
| 6 | arXiv に上げた source が公開される (原稿のコメントに著者間の注記) | **`scripts/arxiv-package.py build`** でコメントを除き、 元原稿と PDF テキスト一致・bibtex で `.bbl` 再現を gate に package を作る (§[arxiv-package-tool](#arxiv-package-tool))。 各画面で見るもの = §[arxiv-submission-steps](#arxiv-submission-steps) |

投稿が通った後の「音沙汰が無い」 は §[post-submission-status](#post-submission-status) (= role 略語 AE/EIC/ADM と status 階梯、 著者向け API は無いので「decision メール + 定期 Author Center 実読」 の 2 重で追う)。

## <a id="browser-fallback"></a>1. Portal upload の generic error → 別ブラウザで retry

Editorial Manager 系ポータル (ScholarOne / Elsevier EM / EJP) のファイル upload が **generic "An error has occurred" で失敗した場合、 まず別ブラウザで retry**。 font / PDF format / ファイル名の技術問題を疑う前に、 まずブラウザを疑う。

### 症状のパターン

- エラーメッセージが具体的原因を示さない ("An error has occurred. Please try again. If the problem persists, please contact the Support Team")
- ファイルサイズはポータル上限に対して余裕あり
- 同じファイルが別ブラウザで一発通過する

### 原因 (経験則)

- **Chromium fork の広告 blocker / fingerprinting 対策が portal の XHR/multipart POST を interfere**。 Brave の Shields、 一部の Chrome 拡張、 privacy focused browser の tracker blocker 等が典型
- ScholarOne 側は多段の cookie / redirect / CSRF token を使うため、 aggressive shield と衝突しやすい
- Incognito でも同じ挙動なら Chromium fork 特有の互換性問題、 vanilla Chrome or Safari に切替

### 対処 (試行順、cheap → costly)

1. **Safari / vanilla Chrome で retry** — 最 cheap で確実
2. Brave 等の Shields を該当ドメイン (例: `mc.manuscriptcentral.com`) で off にして retry
3. Incognito でも同じなら別ブラウザに完全移行

### 用件別の default choice

- **論文投稿ポータルは「初期から Safari or vanilla Chrome で試す」を default** に (= 最初から Chromium fork の広告 blocker 系を回避)
- 個人環境で「Chromium fork = 自動化用 / Safari = 外部発信用」の役割分離を持っているなら、 投稿は Safari 側

### <a id="agent-guides-owner-browser-first"></a>本人に投稿の操作を案内するとき: ブラウザは最初の 1 行、 generic error の最初の問いもブラウザ

agent が本人 (人) にポータルの操作を案内するときは、 次の 2 つを守る。

1. **ブラウザの指定を案内の最初の行に、 単独の 1 行で書く** (「Safari で開いてください。 Brave だと upload が通らないことがあります」)。 ログインの URL の行に括弧で添えるだけでは読まれない
2. **generic error が出たら、 最初の返事は「どのブラウザで開いていますか」 にする**。 ブラウザを替えても同じなら、 次は下の [#extracted-residue-blocks-uploads](#extracted-residue-blocks-uploads) の残骸を疑う。 upload の進捗の表示に特定の file 名 (「Converting X.tex to PDF」 など) が出てから error になっても、 その file が今上げた file の中にあるかは分からない (残骸の file のことがある)

実測: 案内の中でブラウザの指定をログインの行に添えただけで、 本人は前に通らなかった Chromium 系のブラウザで upload を始めた。

### <a id="extracted-residue-blocks-uploads"></a>zip を展開して上げた残骸が一覧に残ると、 何を上げても generic error になる

ScholarOne の upload の画面で「Extract files on upload」 に印が付いたまま source の zip を上げると、 zip の中の file が 1 つずつ一覧に登録される (package の `.tex` が Main Document の扱いになることがある、 同じ名前の file が「Excluded: Already Exists」 で何十も重なる)。 ScholarOne は upload のたびに一覧の全部を proof に組み直すので、 その後は PDF 1 つを上げても、 残骸の `.tex` の変換で generic error になる。

- **画面の一覧が「No files uploaded」 と表示していても、 残骸があることがある** (実測: 残骸は、 別の file の upload が通った後の一覧で初めて見えた)
- 直し方 = 一覧の「Remove All Files」 で全部消し、 一覧が本当に空になったのを確かめてから上げ直す。 PDF と source の zip は別の回に分けて上げる (1 回の upload で 1 つが落ちると全部が上がらない)
- zip を選んだ後に出る「Extract files on upload」 の印は毎回外す (既定で付いていることがある)。 誌の指示が「Suppl File not for Review、 Extract は外す」 なら、 印が付いたままの zip は一覧を壊す
- サブフォルダ入りの zip かどうかは関係しなかった (実測: 平らにした zip・tar.gz・zip を zip で包んだ形でも、 残骸がある間は同じ error だった)

### 実例

- 2026-07 のある投稿 (ScholarOne Manuscripts の物理誌) の Step 2 File Upload = Brave で generic error 連発、 Safari で 同ファイル 一発通過。 files はそれぞれ約 1 MB (session 上限の 1% 未満)、 Type1 warning は blocker でなかった。

## <a id="package-bundling"></a>2. "Missing resources" → 非標準パッケージを zip に同梱

Editorial Manager 系ポータルの TeX 環境は **最小構成** で、 revtex4-2 / tikz-feynman 等の「業界標準だが core LaTeX ではない」 パッケージを **Missing 判定** する。 該当エラー例:

```
There are missing resources referenced by the TeX document, you must upload
all necessary resources for your TeX document before you may submit your
manuscript. File names are case sensitive.

revtex4-2 [Missing]
tikz-feynman [Missing]
```

### 対処: ローカル TeX 環境から必要ファイル一式を copy して source zip に同梱

```bash
# パッケージの実体所在を確認
kpsewhich revtex4-2.cls
# 補助ファイル (.sty / .rtx / .tex / .lua) の同ディレクトリを見る
ls "$(kpsewhich revtex4-2.cls | xargs dirname)"

# submission 用 dir に一式 copy (revtex4-2 例)
cp /usr/local/texlive/2025/texmf-dist/tex/latex/revtex/*.{cls,sty,rtx} <submission-dir>/
# tikz-feynman 例
cp /usr/local/texlive/2025/texmf-dist/tex/latex/tikz-feynman/*.{sty,tex,lua} <submission-dir>/

# sanity build (kpathsea は同ディレクトリを先に探す)
(cd <submission-dir> && latexmk -pdf <main>.tex)
```

### 同梱する典型ファイル

**revtex4-2 一式** (13 files):
- `revtex4-2.cls` (メインクラス)
- `revsymb4-2.sty`
- `ltxdocext.sty` `ltxfront.sty` `ltxgrid.sty` `ltxutil.sty`
- `aps4-2.rtx` `aps10pt4-2.rtx` `aps11pt4-2.rtx` `aps12pt4-2.rtx`
- `aapm4-2.rtx` `aip4-2.rtx` `apsrmp4-2.rtx` `sor4-2.rtx`

**tikz-feynman 一式** (5 files):
- `tikz-feynman.sty`
- `tikzfeynman.keys.code.tex`
- `tikzfeynman.patch.3.0.0.lua` `tikzfeynman.patch.3.0.1.lua`
- `tikzlibraryfeynman.code.tex`

### upload 分離 pattern (2 経路)

ポータルによっては source zip とは別に「LaTeX Supplemental File」として **パッケージ専用の追加 zip** を投げられる。 これによりメインの source zip を軽く保てる。 ScholarOne では File Designation = "LaTeX Supplemental File" or "Suppl File not for Review" で designation 可能。

### 追加 Missing が出た場合

同じ経路で `MnSymbol` / `braket` / `slashed` / `mathrsfs` 等を追加。 `kpsewhich <package>.sty` で場所を特定して copy。

### 実例

- 2026-07 の同じ投稿 = revtex4-2 と tikz-feynman が Missing 判定、 上記手順で追加 zip として upload、 Step 2 通過

## <a id="form-vs-source-independence"></a>3. Cover page metadata は LaTeX と独立

投稿ポータルの **Authors & Institutions form** (ScholarOne Step 3、 Editorial Manager の Author list 相当) は、 提出する LaTeX source の `\author{}` / `\affiliation{}` block と **独立に管理**される。 LaTeX source を修正しても cover page metadata は自動追随しない。

### 落とし穴

- LaTeX 側で affiliation を更新 → source zip 再 upload → proof PDF の paper title page は正しく反映
- しかし **proof PDF の cover page (ScholarOne 生成の manuscript header)** は初回登録時の form value のまま → LaTeX 修正が反映されず
- Editor / referee は cover page の author list を見るため、 form が古いままだと author metadata が矛盾

### 対処

**LaTeX 側で author info を修正した時は、 必ず Authors & Institutions form も同時に更新**。 修正対象:

- Author name (綴り、 middle name の有無、 diacritics)
- Institution (大学名)
- Department (学科名 — 特に大学の英文組織名変更後は要注意)
- Email address
- ORCID
- 責任著者フラグ

### 実例

- 2026-07 の同じ投稿 = 責任著者の `\affiliation{}` 内 department name を旧名から現行名に修正 + source zip 差し替え、 しかし ScholarOne cover page が旧 form 値のまま → Step 3 form で 別途更新 → proof 再生成 で cover page も正しい表記に。 form 修正時に一時的に語順ミス (単語順を反転してしまう typo) を経て 3 回目で確定 = form 修正時も丁寧に (LaTeX source の literal 値と form 入力の literal 値が **両方合致** して初めて proof も cover page も正しくなる)。

## <a id="type1-fonts"></a>4. PDF Type1 font 要求

EPJC (と他の一部 journal) は **"The PDF file should embed only Type1 fonts"** を推奨する。 実運用では TrueType 混入は **soft 要求** で受理されることが多いが、 flag される可能性はある。

### 混入源の典型

- **figure PDF に埋め込まれた TrueType Courier** (macOS で作られた figure は Courier を default fallback として TrueType 埋め込みしがち、 `MacRomanEncoding` が signature)
- `hyperref` の url/eprint monospace 描画で Courier がフォールバック
- <a id="lualatex-main-not-type1"></a>**LuaLaTeX で組んだ PDF** = 本文の font が Type 1C (CFF)・CID Type 0C・Type 3 になる (pdfLaTeX なら Type 1)。 Type 1 だけを求める誌の Main Document は、 source が pdfLaTeX でも組めるなら pdfLaTeX で組んで出す (LuaLaTeX 用の互換の行 〔`\ifdefined\pdfoutput\else\let\pdfoutput\outputmode\fi` など〕 は投稿用の写しでだけ外し、 原稿は変えない)。 上げる前に `pdffonts <pdf>` の type の列を数える。 ⚠️ この違いが upload の generic error の原因だったかは確かめられていない (実測: [#extracted-residue-blocks-uploads](#extracted-residue-blocks-uploads) の残骸がある状態で試した。 Main Document でない返答書の LuaLaTeX の PDF は通った)

### 診断

```python
import fitz  # PyMuPDF
doc = fitz.open("manuscript.pdf")
fonts = set()
for pno in range(len(doc)):
    for f in doc[pno].get_fonts(full=True):
        fonts.add((f[2], f[3]))
non_type1 = [(t, n) for (t, n) in fonts if t != "Type1"]
print(f"Non-Type1: {non_type1}")
```

### 対処 (優先度順)

1. **無視して投稿** — soft 要求のため、 実運用では通ることが多い。 arXiv v1 が同 font 構成で受理されているならまず問題なし
2. **`\urlstyle{rm}` を hyperref の後に追加** — hyperref 起因の Courier を除去 (⚠️ **`\usepackage{url}` を hyperref 直後に書く場合、 `\urlstyle{rm}` は `\usepackage{url}` の後に置かないと reset される**)
3. **figure PDF を再生成** — matplotlib / TikZ / Inkscape の設定で Type1 出力を強制、 macOS の Preview 経由の PDF export は避ける
4. **投稿後に blocker になったら editor に相談** — proof stage で fix する時間があることが多い

### 実例

- 2026-07 の同じ投稿 = figure PDF 全てに TrueType Courier が MacRomanEncoding で埋め込み、 hyperref の URL 経由 Courier も 1 個。 `\urlstyle{rm}` 追加は無関係 (原因は figure)。 arXiv v1 が同 font 構成で受理済のため投稿でも blocker にならなかった。

## <a id="arxiv-source-only"></a>5. arXiv は source から組版し、 その source をそのまま公開する (v1 / v2 共通)

arXiv は **source から自動ビルド** する processing model なので、 **v1 initial upload でも v2 以降の replace-file でも、 tarball / zip に PDF を含めると processing error になる**。 「v2 特有のルール」 ではなく arXiv 一般則。 そして **upload した source は誰でも download できる** — arXiv 自身の投稿前 checklist も「残したくないデータ (例: TeX のコメント) を upload に含めない」 と注意している。 共同編集の原稿のコメントには、 著者間の赤入れや内部メモが残っていることが多い。

### 常に source-only で、v1/v2 で構成を揃える

typical 構成 (pdflatex 論文):

```
paper.tex             # 本文 (コメント除去済み)
paper.bbl             # BibTeX の出力 (main の .tex と同じ名前)
refs.bib              # BibTeX ソース
utphysmod.bst         # non-standard BibTeX スタイル (arXiv 標準に無いので同梱)
Figures/
  <figure>.pdf        # 各図
```

### 含めるべきでないもの

- **最終 PDF** (arXiv が生成)
- `.aux` / `.log` / `.out` / `.blg` / `.fdb_latexmk` / `.fls` / `.toc` 等のビルド artifact
- macOS の `.DS_Store`
- `draft_ANotes.bib` 等の latexmk 副産物
- **コメント** (次節)

### <a id="arxiv-package-tool"></a>道具: `scripts/arxiv-package.py` (package の作成と検査を 1 本で)

```bash
python3 scripts/arxiv-package.py build <原稿 dir> --main paper --out arxiv/v1 --drop-graphicx-driver --expect-pages N --forbid '<著者注の目印>'
python3 scripts/arxiv-package.py metadata <原稿 dir> --main paper --compare-abstract <Preview 画面から写した abstract の file>
python3 scripts/arxiv-package.py compare-pdf <arXiv が組版した PDF> arxiv/v1/paper-arxiv-preview.pdf
```

`build` は下の gate が全部通ると `ALL PASS` (exit 0):

| gate | 防ぐもの |
|---|---|
| コメントだけの行が残っていない / `--forbid` の文字列が無い | 内部メモの公開 |
| package の file だけで組版して error 0・未定義参照 0・rerun 警告なし・頁数一致 | arXiv 側で組めない / file が足りない |
| package の PDF テキスト = 元原稿 (コメント付きのまま) の PDF テキスト | コメント除去や driver 除去が本文を変えた |
| package で bibtex を回すと、 同梱の `.bbl` を byte 一致で再現する | `.bib` と `.bbl` の食い違い (source を落とした人が組み直すと参考文献が変わる) |

- project 側には既定値 (原稿の path・著者注の目印) を持つ shim を置く。 目印は共同研究者の略号など project 固有の値なので層1 に書かない。
- 生成物は再生成できるので gitignore にし、 project の記録には「どの commit から作ったか」 だけを残す。

### <a id="arxiv-source-is-public"></a>コメントを消す規則

- **コメントだけの行は行ごと消す** (空行を残すと段落が切れる)。 **行末コメントは `%` を残す** (行末の空白を殺す働きがあり、 消すと語間に空白が入る)。
- `\%` はコメントでない。 `\url{..}` / `\href{..}` の URL、 `\verb`、 verbatim 系環境の中の `%` も触らない。
- `comment` 環境 (package `comment`) の中身も source には残るので消す。 **`\iffalse … \fi` は機械で消さず、 人が中を見る** (入れ子や意図した切り替えがありうるので、 script は行番号だけ報告する)。
- 消した結果の正しさは、 規則を網羅したかでなく **組んだ PDF のテキストが元と一致するか** で確かめる (catcode の変更など、 規則が想定しない書き方もこの比較で落ちる)。
- `.bib` の entry の外にある文字 (区切りのコメント行など) は bibtex が無視するので残してよいが、 公開されるので一度目を通す。

### <a id="arxiv-bibliography-files"></a>`.bbl` と `.bib` / `.bst` は両方入れる

- arXiv は **`.bbl` があればそれを使い**、 無ければ bibliography の使い方を見て bib compiler を選んで回す。 `.bbl` の名前は **main の `.tex` と同じ**でないと使われない (arXiv help: submit_tex)。
- 推奨 = **`.bbl` と `.bib` + 非標準 `.bst` を全部入れる**。 `.bbl` で arXiv の組版が手元と同じになり、 `.bib` + `.bst` で source を落とした人が参考文献を組み直せる (2026-09-14 著者判断「入れとかんと他の人が困る」)。 両者の食い違いは上の bibtex 再現 gate で止める。
- `.bbl` だけを上げると、 Review Files 画面の自動 scan が `\bibliographystyle{X}` を見て「X が missing」 と出す。 `.bbl` がある限り組版には効かない警告だが、 `.bst` を同梱すれば出ない。
- 既に `.bbl` 無しで受理された v1 の replace では、 v1 と構成を揃える方針 (上) を優先してよい。

### <a id="arxiv-graphicx-driver"></a>graphicx の driver option は外す

`\usepackage[dvipdfmx]{graphicx}` のように driver を明示した原稿は、 手元の pdflatex で通っていても外す。 arXiv の案内は「graphics / hyperref は driver を自動判定するので明示しない (衝突を避ける)」。 共有原稿を書き換えずに package 側だけで外してよい (`--drop-graphicx-driver`、 driver 以外の option は残す)。 外して PDF テキストが変わらないことは `build` の gate が見る。

### <a id="arxiv-submission-steps"></a>投稿画面の各段で見るもの (Submission v1.5)

| 段 | 見るもの |
|---|---|
| Start | 連絡先の確認 / Submission Agreement / 「author として投稿」 の 3 つの checkbox。 **License は後から変えられない** — シリーズの前作と揃えるなら、 前作の abs page に出ている license を見る。 primary category もここで選ぶ ([#arxiv-category-choice](#arxiv-category-choice)) |
| Add Files | tar.gz を 1 つ上げる。 作り直したら **Delete All してから** 上げ直す (古い file が残ると混ざる) |
| Review Files | 自動で選ばれた compiler / TeX Live の版 / top-level file、 各 file の「Used by」。 「missing」 の警告は中身を読む (`.bst` だけなら [#arxiv-bibliography-files](#arxiv-bibliography-files)) |
| Process | ログにエラーが無いか。 **組版された PDF を download し、 `compare-pdf` で手元の package の PDF と頁ごとに比べる**。 想定内の差は 1 頁目の日付 (arXiv の組版日 = UTC) と `arXiv:submit/NNNNNNN` の印字だけ |
| Metadata | Title / Authors / Abstract / Comments / cross-list。 Authors はコンマか「and」 で区切る (arXiv の例は `A, B and C` = and の前にコンマなし)。 Abstract は `metadata` が出す平文を貼る (語の間の `--` は `-`、 上限 1920 字、 `$` は MathJax で数式になる)。 Comments は頁数と図の数 |
| Preview | 著者が 1 人ずつ別の名前として並んだか (「and X」 が 1 人分になっていないか)、 category、 abstract (画面から写して `metadata --compare-abstract` で照合)。 PDF を一度開くまで Submit は出ない |
| Submit | login と Submit は投稿者本人。 公開前なら user page の Unsubmit で直せるが、 **公開は再投稿の時刻で決め直される** (締切前に再投稿すれば遅れない)。 公開前の修正では version 番号は増えない (arXiv help: submit) |

### <a id="arxiv-freeze-race"></a>package を作ってから Submit までに原稿が動く

共同編集の原稿は、 package を作った後にも共著者や並列 session が commit しうる。 **Add Files の直前と Submit の直前に** remote を fetch し、 package の元 commit と比べる。

- remote が進んでいたら package を作り直し、 **前の package と file ごとに byte で比べる**。 コメント行だけの commit なら package は変わらない (上げ直し不要)。 本文が変わっていたら上げ直す。
- 手元の editor の未保存・未 commit の編集も確かめる。 package は working tree から作るので、 commit 前の編集が入ると「どの版を出したか」 の記録と合わなくなる。

### <a id="arxiv-schedule"></a>締切と公開時刻

- 締切 = **米東部 14:00 (月〜金)**。 公開 (米東部 20:00) は受付の窓で決まる: 月 14:00〜火 14:00 → **火**、 火〜水 → **水**、 水〜木 → **木**、 **木 14:00〜金 14:00 → 日曜**、 **金 14:00〜月 14:00 → 月曜**。 米国の祝日は後ろにずれる (arXiv help: availability の表)。
- 日本では、 米国の夏時間中は締切が翌 03:00・公開が翌 09:00、 冬は 04:00・10:00。 中国はそれぞれ日本の 1 時間前。 換算は暗算でなく `zoneinfo` 等で。
- 共著者に知らせるときは米東部の時刻を写さず、 **読み手の現地時刻**で書く ([`research-email.md#times-in-recipient-zones`](research-email.md#times-in-recipient-zones))。
- `\date` を指定しない原稿は、 arXiv が組版した日 (UTC) の日付が印字される。

### <a id="arxiv-publication-surface-lag"></a>公開直後は各 surface が一時的に食い違いうる

arXiv の公開確認は 1 個の URL の成否で決めない。公開直後には、番号付き abs page と HTML は読めるが
PDF / source がまだ取れない、`/list/<category>/new` / `recent` にまだ出ない、RSS や export API が前日の
まま、という **surface 間の伝播差**が起こりうる。abs page の出現だけで「PDFまで公開済み」と言わず、
PDF の 404 だけで「投稿が止められた」とも言わない。

確認対象を分けて記録する: (1) 投稿者向け status / mail、(2) abs page と Subjects、(3) PDF、source、HTML、
(4) primary / cross-list の new・recent 一覧、(5) RSS / export API。各 surface の HTTP status・表示日・
観測時刻を残し、不一致なら「公開 surface の伝播途中、内部原因は未確定」と報告して時間を置いて再確認する。
RSS は web 一覧と更新時刻が違うため、古い RSS だけを遅延の証拠にしない。status page に障害表示が無い時も、
個別投稿の全 surface が同期済みだとは限らない。

### <a id="arxiv-category-choice"></a>primary category と cross-list

- **SCOAP3** (高エネルギー物理の論文のオープンアクセス費用を肩代わりする枠組み): JHEP / EPJC / PLB / NPB は全論文が対象で、 category を問わない。 PRD / PRL / PRC / PTEP / CPC / APPB / AHEP は、 **掲載前に arXiv に出し、 その primary が hep-ex / hep-lat / hep-ph / hep-th の論文**だけが対象 (cross-list に hep-* を足しても対象にならない)。 arXiv の moderator は分類を変えることがある。 出典 = SCOAP3 FAQ。 対象誌の最新は SCOAP3 の誌一覧で確かめる。
- シリーズの論文は前作と揃えるのが既定。 前作の abs page の Subjects 行を見る (arXiv の export API で一括に引ける)。
- cross-list は内容が本当に関係する分野だけにする (付けすぎは moderator に外されうる)。 決めるのは著者。

### <a id="arxiv-coauthor-notice"></a>投稿後: 共著者への連絡と記録

- 添付 = **arXiv が組版した PDF** (投稿した物そのもの) + **前回共著者に送った版からの latexdiff** (base の選び方 = [`research-email.md#diff-page-attachment`](research-email.md#diff-page-attachment))。 公開時刻は読み手の現地時刻で書く。 arXiv 番号だけの続報は既定で送らない (共著者は公開を arXiv で見られる。 通信を増やさない)。 共著者でない相手のうち、 **謝辞に名前を入れた人**と、 前作に意見や関心を寄せてくれた人には、 公開時に 1 通知らせる (論文の link + 謝辞に入れた旨 + 講演があれば日時・場所 = [`jps-talk-submission.md#talk-announcement-links`](jps-talk-submission.md#talk-announcement-links))。 既存のやりとりがあればその thread への返信にする (前の話題が上に残る)。
- 記録 = 投稿 ID・package の元 commit・category・license を project の記録に、 公開と番号の確認・続報を期限つき TODO に置く (人の記憶を carrier にしない)。
- 公開の確認 = 公開時刻の後に `https://arxiv.org/list/<primary>/new` を題名で探し、 abs page の Subjects 行で cross-list が残っているか (moderator が外すことがある) を見る。 export API の題名検索は公開当日に空の応答だった (実測、 原因は未切り分け) ので、 空を「未公開」 と読まない。 番号が出たら、 番号待ちで止めていた記録 (project の記録・TODO・講演の記録) を同じ turn でまとめて更新する。

### <a id="arxiv-replacement-listed-version"></a>差し替えを考える前に、 いま載っている版を API で読む

手元の「旧稿」 は、 arXiv に載っている版と同じとは限らない。 雑誌へ出し直すたびに題と主張を変えた原稿では、 最後に投稿した版が arXiv に出ていないことがある。 差し替えか別論文かを決める前、 comment 欄を書く前に、 `https://export.arxiv.org/api/query?id_list=<番号>` で掲載中の版番号・題・abstract・comment を読み、 それと新しい原稿を比べる。 題と結論が変わる差し替えは、 comment 欄に、 大幅に改訂したことと、 旧版のどの主張を取り下げたかを 1〜2 文で書く。

### <a id="arxiv-citation-requests"></a>公開直後の引用依頼を、 journal に出す前に仕分ける

- arXiv に載ると、 関連論文の著者から「この論文も引用を」 というメールが公開後の数日に来ることがある。 journal への投稿をその数日の後に置けば、 足すべき文献を referee が読む版に入れられる。
- **拾い方**: 宛名が "Dear authors" のように個人名を含まないメールは、 本文中の自分の名前で拾う検出器に掛からない。 **arXiv 番号と題の語で受信箱を毎日 1 回検索する**。 論文に email を印字した著者にだけ届く分があるので、 共著者の受信分と突き合わせる。
- **仕分け**: 本当に欠けている先行研究か、 関連の薄い宣伝かに分ける。 足すかどうかは著者が決める。 返信するなら「あなたの論文を引用した」 と告げる形 ("we cite your X") にせず、 相手の仕事の位置づけで書くか、 引用には触れない。
- **版のずれ**: 文献を足すと arXiv の版と journal に出す版が食い違う。 replace するか (journal 投稿と同時か、 accept 後にまとめてか) を仕分けと一緒に決める。
- **journal 投稿を共著者が担当するとき**: 受付と decision のメールは submitting author にしか届かない (§[post-submission-status](#post-submission-status))。 自分に通知が来ないことは未投稿の証拠にならない = 予定日の後に共著者から受付番号を受け取るまでを期限つき TODO に置く。

### <a id="after-publication"></a>掲載の後: arXiv の journal-ref と ORCID

- **journal-ref と DOI の入り方は 2 つ** — 出版社が arXiv に渡す自動の更新 ([bib_feed](https://info.arxiv.org/help/bib_feed.html)、 週か月に 1 回の取り込みで、 feed を持つ出版社の論文だけ) と、 論文の持ち主が user page から足す経路 ([jref](https://info.arxiv.org/help/jref.html)、 新しい版にならない。 既定の持ち主は投稿者 = abs page の Submission history の From)。 掲載の直後に共著者へ頼むかは、 自動の更新を待つかと一緒に著者が決める。
- **付けるのは掲載版と同じ文書の arXiv だけ** — 統合・分割で番号が分かれた相手の preprint でも、 掲載論文が別の文献として引いているなら付けない。 引いているかは `https://api.crossref.org/works/<DOI>` の `reference` で見られる (出版社が登録していれば)。
- **ORCID と researchmap** = [`researchmap.md#orcid-autofeed`](researchmap.md#orcid-autofeed)。 分野の DB に掲載情報が載っても、 ORCID に入ったとは限らない。

### 実例

- 2026-07 のある arXiv v2 replace = v1 と同構成 (本文 tex + ref.bib + 非標準 bst + 図、 PDF 非同梱) で共著者に配布
- 2026-09 のある物理論文の初回投稿 = 共同編集の原稿に、 著者間の注記のコメントが 200 行ほど残っていた → コメントを除き、 元原稿との PDF テキスト一致を gate にして package を作った。 upload の途中で並列 session が原稿に commit (コメント行だけ → package は byte 一致で上げ直し不要) → 直後に本文 1 文の修正が入り、 作り直して上げ直した。 `.bbl` だけの初版は Review Files で `.bst` が missing と出て、 著者判断で `.bib` と `.bst` も同梱した。 arXiv の組版 PDF は 1 頁目の日付と印字以外テキスト一致。 共著者への連絡の初稿は公開時刻を米東部で書き、 読み手の現地時刻に直した。 `scripts/arxiv-package.py` と本節の各 anchor はこの投稿から起こした。

## <a id="post-submission-status"></a>6. 投稿後の status 追跡 (= role 略語と status 階梯)

投稿完了後は **ポータルの Author Center (= 著者用 dashboard) が唯一の一次情報**。 受領確認メール以降、 decision が出るまで journal からメールは来ないので、 「音沙汰が無い」 は「何も起きていない」 を意味しない (= 内部では AE 割当 → referee 打診 → 査読が進んでいる)。 進捗を知りたければ **著者側から見に行く**。 自動化の可否は §[status-automation](#status-automation)。

### role 略語 (ScholarOne Manuscripts の表示)

投稿 record に併記される 3 つの担当者。 **誰に何を言うかが違う**:

| 略語 | 正式名 | 役割 | 著者から見た意味 |
|---|---|---|---|
| **AE** | Associate Editor | referee を選んで打診し、 report を読んで判断 (accept / revise / reject) を EIC に**推薦**する | **実質の運命を握る人**。 分野が論文と合っているかが査読の質を左右する。 cover letter の推薦エディタが通ったかはここで分かる |
| **EIC** | Editor-in-Chief | AE の推薦を受けて**最終決定**、 decision letter に署名 | 分野別に複数いることが多い。 実質は AE の推薦に乗ることが多い |
| **ADM** | Administrator | 編集事務局のスタッフ (書式チェック・著者との事務連絡) | **催促・技術的トラブルの窓口**。 科学的な中身の問い合わせ先ではない |

Editorial Manager 系は呼称が違う (Handling Editor / Editor / Journal Manager 等) が、 **「中身を裁く人 / 最終決定する人 / 事務」 の 3 分割は同型**。

### status 値の階梯

典型的な遷移 (= ポータル・journal で文字列は異なるが順序は同型)。 **どこで止まっているかで解釈と対処が変わる**:

| status | 意味 | 経過時間が長い時の解釈 |
|---|---|---|
| Awaiting AE Assignment | 担当エディタすら未割当 | 時計がまだ動き出していない。 数週間続くなら事務局に照会する根拠になる |
| Awaiting Reviewer Selection | AE が referee を探している | AE は着任済。 分野によっては時間がかかる |
| Awaiting Reviewer Invitation / Assignment | referee に打診中・受諾待ち | 断られて探し直しが起きている可能性 |
| **Under Review** | referee が読んでいる | **正常に進行中**。 ここから decision までが査読期間の本体 |
| Awaiting AE Recommendation | 査読終了、 AE が推薦を作成中 | decision が近い |
| Awaiting EIC Decision | EIC の最終判断待ち | decision 直前 |

### 実務上の含意

- **共著者も自分の account から閲覧できる** — ScholarOne の Author dashboard には「Manuscripts I Have Co-Authored」 欄があり、 投稿時に登録された共著者 (= 登録メールが一致する account) は submitting author でなくても status を見られる。 ⚠️ **errata (2026-08-21)**: 旧記載「Author Center は corresponding author のアカウントにしか出ない・共著者は見られない」 は誤り (= 実 dashboard で Co-Authored 欄を確認して訂正)。 ただし **decision メールは submitting author にしか届かない** ので、 decision の共有義務は残る
- **催促は事務局宛** (= ポータル上の "Contact Journal" リンク or 編集部メール)。 AE / EIC に直接督促しない
  - 事務局の返事が AE を Cc に入れて来たら、 次の問い合わせはその全員への返信にする (事務局が AE に見せると決めた thread)。 宛名と署名は事務局の担当者の署名に合わせる (ファーストネームで署名していれば、 こちらもファーストネーム)
  - <a id="post-report-inquiry"></a>**事務局が「査読報告を受け取った、 判定はできるだけ早く」 と返した後に 1〜2 週動きが無ければ、 同じ thread に判定の見込みを聞く短い問い合わせを出す** — 「催促は失礼」 を理由に先延ばしにしない。 謝罪や事情の推測は書かず、 返事へのお礼 + 判定の見込みを尋ねる 1 文にする
- <a id="coarse-author-status"></a>⚠️ **著者側の表示は誌によって粗い — 査読報告が届いても Under Review のまま動かないことがある** (実測: 事務局が報告の受領を伝えた後も、 判定まで表示は Under Review のままだった)。 下の表の Awaiting AE Recommendation 以降が著者に見えない誌では、 表示が動かないことは「報告がまだ」 の根拠にならない。 事務局の返事を一次情報にする
- **status を見るのは「音沙汰が無い」 と思った時** — 受領確認から数週間後に一度見るだけで、 「順調に査読中」 と「AE 未割当で止まっている」 を区別できる。 前者なら待つ、 後者なら照会する、 と対処が分かれる
- **status を見るにはログインが必要だが、 Claude が読めないわけではない** — Claude は認証情報を入力できない (= 規約上の禁則) が、 **user が Claude 操作ブラウザ (= browser MCP 経由で Claude が読めるブラウザ) で一度 login すれば、 以後 Claude が dashboard を直接読んで記録できる**。 ⚠️ 保存 password は**投稿に使ったブラウザ側**にある (= §[browser-fallback](#browser-fallback) で Safari 等に切り替えて投稿した場合、 Claude 操作ブラウザの autofill には出ない → user は手入力 or password manager 参照)。 ⚠️ 旧記載「Claude からは読めない・著者が画面を開いて内容を渡す経路になる」 は不正確 (2026-08-21 訂正、 user login 後の読取は Claude 側でできる)

### <a id="share-decision-with-coauthors"></a>判定は、 全文を共著者に渡すまでが受領

判定 (accept / revise / reject) のメールは誌によって届く相手が違う。 全著者に届く誌もあれば、 投稿した人と編集者にしか届かない誌もある。 後者では、 受けた人が渡さない限り共著者には知る手段が無い (実測)。 記録に書いただけでは渡したことにならない。

- **受けた turn で、 判定の全文と referee report と期限を共著者に渡す下書きを著者に見せる**。 外への発信なので著者の OK を待つ。 待つ間は TODO の問いの欄 (`ask` に当たるもの) に置く。 文の中の「次:」 は機械が問い直さない。
- **判定の到着で、 次の手の日付を消さない**。 改訂の期限で TODO の期限を上書きすると、 近い次の手が一覧から落ちる。 改訂は別の TODO に分け、 共有は近い日付のまま残す。 待ちの見出しも判定が来た形に言い直す。
- **共有リポの SESSION に書いても共著者に届いたことにならない**。 相手が読む経路 (メール・チャット) で渡す。
- **投稿中の TODO には、 原稿 ID で受信箱を見張る検索を結ぶ**。 判定は問い合わせのスレッドに続かず、 新しいスレッドで届く。 自動送信なのでメールの分類が「更新」 に入り、 人からのメールの網からも外れることがある。
- **問い合わせで共著者を Cc したら、 待っている人として記録する**。 共著者も結果を待っている案件になる。
- **逆向き**: 投稿した人が別の共著者なら、 判定が届いたら知らせてもらうよう頼み、 こちらから聞く日付を置く。

### <a id="status-automation"></a>自動追跡の可否 (= 著者向け API は無い)

「API で査読状況を自動取得できないか」 への答え:

- **著者向け API は存在しない**。 ScholarOne Manuscripts には REST の Web Services API と Notification Services (= status 変化の webhook) が**ある**が、 どちらも**出版社 / integrator 向け**で API key はジャーナル側に発行される。 Editorial Manager / Snapp 系も同様。 著者 account では呼べない
- **メールで来るもの / 来ないもの**: submit 受領と decision (accept / revise / reject) は submitting author にメールされる。 **中間 status (Under Review → Awaiting AE Recommendation → Awaiting EIC Decision) はメールされず、 Author Center にしか出ない**
- ⚠️ **decision メールすら「絶対」 ではない**: ScholarOne の login 画面自体に「pop-up をブロックすると peer-review 関連メールが送信されないことがある」 と警告がある = エディタ側ブラウザの pop-up 経由で送るため、 **status は decision 済なのにメールが飛ばない**失敗モードが実在する (= 頻度は低い。 実績例: 一著者の過去 4 投稿 〔2020-2025〕 では decision event 全件がメール着信)
- **推奨 pattern = 2 重化**: 主経路 = decision メールの捕捉 (= 受信側の surface 機構で拾う) + backstop = **Author Center の定期実読** (= 2 週おき程度の確認 TODO を deadline 付きで立て、 decision メール着信で close / 未着なら deadline を延ばす)。 実読は上記の「user login → Claude が読む」 経路で Claude 側が記録まで担う
- **headless poller (= Playwright 等 + 認証情報保存 + cron) は見送り推奨**: 毎回 login が要る (ScholarOne は remember-me 無し) = 認証情報を無人 script に持たせる必要 + 新デバイス検証 / bot 検知で壊れうる + status は数週間動かないので日次 polling の情報量が薄い。 「referee report が揃った瞬間を知りたい」 等の明確な需要が出てから再検討
- **account は 1 つに保つ**: 登録メールを変更しても account は同一 (= User ID と登録メールは別 field、 メール変更時に User ID が連動するかはポータル設定依存)。 login で弾かれたら **新旧両方のメールアドレスを User ID として試す** → Reset Password に現メールを入れて到達確認、 の順。 「2 つ作ったかも」 は account-created 通知メールを数えれば分かる (= 1 通なら 1 account)

## <a id="alt-text-not-printed"></a>7. 雑誌が求める図の alt text は source にだけ置き、 PDF に印字しない

雑誌によっては、 図ごとの alt text (図を見られない読者のための、 図に何が描いてあるかの文) を、 原稿の file の caption の直下に「Alt text:」 で始めて置くよう求め、 雑誌の組版では消す。 これを `\par\noindent Alt text: …` のような本文の段落で書くと、 投稿用の PDF にも arXiv の版にもそのまま印字される (実測)。

- 印字しない macro で包み、 字句は source にだけ残す。 規定の「Alt text:」 の字句は引数の中に残す:

  ```latex
  \newcommand{\alttext}[1]{}   % 雑誌の規定で source に置く。組版しない
  ...
  \caption{...}
  \alttext{Alt text: ...}
  ```

  中身を読み返したいときだけ、 定義を一時的に `\newcommand{\alttext}[1]{\par\noindent #1}` に替えて組む。
- 組んだ PDF の text に「Alt text」 が出ていないことを数えて確かめる (`python3 -c "import fitz,sys; print(sum(p.get_text().count('Alt text') for p in fitz.open(sys.argv[1])))" paper.pdf`)。
- arXiv は source をそのまま公開するので、 macro の引数の字句は公開される (コメントと違って `scripts/arxiv-package.py` も消さない)。 図の説明として公開してよい文にする。

## <a id="workflow-checklist"></a>投稿 workflow の定型 checklist

新しい journal に投稿する時、 以下を **submission 開始前** に整えると詰まりが減る:

1. **ブラウザ選択** = Safari / vanilla Chrome (§[browser-fallback](#browser-fallback))
2. **source zip 準備**
   - Main tex + bib + bst + figures (本文参照分のみ)
   - `.bbl` と `.bib` / `.bst` の方針 (新規 arXiv は全部入れる、 `.bbl` 無しで受理済みの v1 の replace は v1 と揃えてよい = §[arxiv-bibliography-files](#arxiv-bibliography-files))
   - **非標準パッケージを事前同梱** (revtex4-2, tikz-feynman 等、 §[package-bundling](#package-bundling))
   - **arXiv は `scripts/arxiv-package.py build`** で作る (コメント除去・`.bbl`+`.bib`+`.bst`・gate、 §[arxiv-package-tool](#arxiv-package-tool))。 Submit の直前に原稿の remote が動いていないか見る (§[arxiv-freeze-race](#arxiv-freeze-race))
   - aux ファイル削除
   - <a id="files-on-upload-machine"></a>**上げる file が、 本人が upload する機械に全部あるかを、 file ごとに確かめる**。 git に入れない file (重複を避けて ignore した source の zip など) は、 作った機械にしか無い。 束の README に作り直しの手順を書き、 別の機械で出す日は、 その機械で作り直してから中身だけで組めることを確かめる (実測: 作った機械と別の機械から出す日に、 zip だけが無かった)
3. **PDF 版**
   - journal 用は最終 PDF 同梱 (Main Document)、 arXiv 用は PDF 含めない (v1/v2 共通、§[arxiv-source-only](#arxiv-source-only))
   - Type1 font 状況を確認 (§[type1-fonts](#type1-fonts))
   - 雑誌が図の alt text を source に求めるなら、 印字しない macro で置き、 PDF に出ていないことを確かめる (§[alt-text-not-printed](#alt-text-not-printed))
4. **Authors & Institutions form**
   - LaTeX の `\author{}` と form 入力を **両方** update (§[form-vs-source-independence](#form-vs-source-independence))
   - 特に Department 名の変更 / diacritics / ORCID
4b. <a id="details-form-preselected"></a>**改訂の詳細の欄 (ScholarOne の Step 5 など) は、 既定で入っている選択を 1 つずつ読む** — データの有無の欄に、 事実と違う選択 (「data repository にある」) が最初から入っていた (実測)。 助成の番号は原稿の謝辞と照らす。 生成 AI の使用を本文に書くよう求める欄があれば、 本文に書いてあるかを著者に確かめる (書くかは著者が決める)
4c. <a id="proof-check"></a>**提出前の proof (Step 6 の PDF) を、 上げた PDF と頁ごとに照らす** — proof = 表紙 + 上げた PDF を順に繋いだもの。 頁ごとに `pdftotext` の単語の多重集合を比べると、 増えるのは透かし (「For Peer Review」 の分割された語)・行番号・頁の見出しだけで、 抜けは数式の記号の区切り方の差 (`να` が `ν` と `α`) だけになる。 図は proof と元の PDF の同じ頁を並べて画像で見る。 Response・Cover Letter の欄の file は proof に入らない (入っていないのは異常ではない)。 表紙の著者と所属は Step 4 の登録から作られる = 原稿の `\affiliation` と照らす (実測: 学科名の語順が逆の登録が表紙に出ていた)
5. **Cover letter draft**
   - Novelty 1 段落 + arXiv reference + 事前 feedback record + statement of not published elsewhere + 責任著者 sign-off
6. **Referee suggestion**
   - 事前 feedback をくれた人物は "preferred reviewer" に入れない (COI 回避)、 editor に入れる (editorial handling)
   - topic match を第一、 personal connection は editor 推薦での compensating factor
7. **投稿完了後**
   - Manuscript ID を案件の記録 (投稿の台帳 / 共同研究の thread 記録) に書き、 SESSION.md にはその記録への link と現在地 (投稿済・査読待ち) の 1 行
   - 受領確認メールを共著者に転送 (arXiv なら組版 PDF + 前回送った版からの latexdiff、 公開時刻は読み手の現地時刻で = §[arxiv-coauthor-notice](#arxiv-coauthor-notice))
   - arXiv v2 upload zip を投稿担当共著者に配布
   - **arXiv 公開から journal 投稿までの間に引用依頼を仕分ける** (arXiv 番号と題で毎日検索、 共著者の受信分と突き合わせ = §[arxiv-citation-requests](#arxiv-citation-requests))
   - **数週間後に Author Center で status を一度確認** し、 AE / EIC の顔ぶれと合わせて共著者に共有 (§[post-submission-status](#post-submission-status)。 共著者も Co-Authored 欄で見られるが decision メールは submitting author にしか来ない)
   - **定期実読の backstop TODO を立てる** (= 2 週おき、 decision メール着信で close。 §[status-automation](#status-automation))

## <a id="refine-history"></a>実例と refine 履歴 (= 新例が出たら本 convention を refine)

- **2026-07 のある投稿 (或る論文 repo、 ScholarOne 系の物理誌)** = ScholarOne Manuscripts、 Brave で Step 2 failed → Safari 通過 (§[browser-fallback](#browser-fallback))、 revtex4-2 と tikz-feynman が Missing → 追加 zip 同梱 (§[package-bundling](#package-bundling))、 affiliation 修正が LaTeX と form で 2 系統管理 (§[form-vs-source-independence](#form-vs-source-independence))、 figure PDF 由来の TrueType Courier は soft 要求で受理 (§[type1-fonts](#type1-fonts))、 arXiv v2 用 zip は PDF 非同梱で共著者配布 (§[arxiv-source-only](#arxiv-source-only))。
- **同 manuscript の status 確認 (投稿 + 20 日)** = 受領確認以降メールは一切来ていなかったが、 Author Center 上は既に **AE 割当済 + Under Review** (= referee が読んでいる) で正常進行だった。 **cover letter で推薦したエディタの 1 人がそのまま AE に割り当てられていた** = 推薦は実際に効く。 「メールが来ない ≠ 止まっている」 と、 status を見て初めて分かる情報 (AE の分野適合・推薦の通過) があることから §[post-submission-status](#post-submission-status) を追加。 (⚠️ 当時「共著者は Author Center を見られない」 と書いたが後日訂正、 下記)
- **同 manuscript の status 確認 (投稿 + 6 週)** = user 問い「API で査読状況を自動確認できないか」 を契機に §[status-automation](#status-automation) を追加。 調査結果 = 著者向け API 無し (ScholarOne Web Services は出版社向け) / 中間 status はメールされない / decision メールは過去の投稿で全件着信だが pop-up block による不送信モードが公式警告にある → 「decision メール + 2 週おき Author Center 実読 TODO」 の 2 重化を採用。 **実読は user が Claude 操作ブラウザで login → Claude が dashboard を読んで SESSION に記録** (= 「Claude からは読めない」 旧記載を訂正)。 dashboard に「Manuscripts I Have Co-Authored」 欄があり**共著者も閲覧可**と判明 (= 前回記載の訂正)。 副産物 = 「account を 2 つ作ったか?」 の疑問は account-created 通知 1 通 + e-mail address change 通知で「1 account・登録メール変更」 と決着、 保存 password が投稿時ブラウザ (Safari) 側にあって Claude 操作ブラウザ (Brave) の autofill に出なかったのが「出てこない」 の正体。
