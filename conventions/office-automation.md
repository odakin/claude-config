<!-- doc-meta
when: 研究費/教務/学術様式の xlsx/docx を機械で fill するとき (罠の症例集)
category: office
summary: 研究費/教務/学術様式の Excel xlsx を openpyxl で fill + 生成物 PDF 化 の落とし穴集 (= form 構造 dump 必須・label vs input 改変防止・rich text underline・docx XML 宣言由来の Word 破損 §2-5b・**Word docx→PDF の stale in-memory cache + cold-start 失敗の対処 §2-4b**・**記入要領削除は構造保持+content-control も走査+双方向検証 §2-5c (青字ガイダンスは effective-color〔run→rStyle→pStyle の style 継承〕で strip + PDF span 色=非黒0 で検証)**・**Pages は横並び表を重ねて出す artifact = docx 不具合と誤認するな (Word render で確認・creator metadata で判別)**・PDF visual confirmation 義務・**画像読みすぎで image budget 枯渇時の text-first 検証 §6-5**・印影/署名の電子可否・多 sheet form sweep。 TTS 音声校正は tts-review.md へ切り出し済)
-->
# Office automation (macOS): xlsx form fill, PDF conversion

研究費応募書類 / 教務書類 / 学術様式の Excel xlsx を **openpyxl で fill する作業**、 および生成物の **PDF 化 / 印刷** に関する規約と落とし穴集 (音声読み上げ校正は [`tts-review.md`](tts-review.md) へ切り出し済)。

> 🧠 **考え方 (原則編) は [`office-automation-principles.md`](office-automation-principles.md)** — 様式 = 「見た目が契約」 / file = 地層 / 処理 = lossy 解釈器の連鎖、 という枠組みと、 道具選択の梯子・検証 3 層モデル・既知情報 prefill / print-last 等の人間系原則。 **新しい様式・新しい罠 (= 本 file に slug が無い状況) ではまず原則編を読む**。 本 file は個別 gotcha の正本。

origin: 官製様式の運用で得た知見 (= 様式 1 研究計画調書 xlsx の Python 自動 fill、 figure 埋め込み、 字数制限管理、 PDF snapshot 生成、 TTS 確認)。

> 🍳 **入口 — 多 sheet 様式 xlsx → 提出用 PDF を端から端まで** (= 構造把握 → fill → ページ分割 → 余白均等化 → 結合 → 検証) やる手順は [`multi-sheet-pdf-assembly`](#multi-sheet-pdf-assembly) の **RECIPE** に集約。 週次の様式 PDF 業務はまずそこを見る。

> 🧭 **構造メモ — 各 subsection は安定 slug-anchor で ident性を持つ** (= positional §-番号は廃止)。 cross-ref は `[`<slug>`](#<slug>)` で書く (= 挿入・移動・ファイル分割で壊れない、 機械検証可能)。 slug ↔ 旧 §-番号 ↔ title ↔ related の対応は併設 [`office-automation.index.yaml`](office-automation.index.yaml) が正本。 旧 §-番号は他 doc の dated 参照解決のため index の `legacy` に保存。 一般則は [`docs/convention-design-principles.md` §14](../docs/convention-design-principles.md#intrafile-slug-identity)。
>
> **新規 subsection を足すとき**: (1) kebab-case の slug を heading に `<a id="...">` で付与、 (2) index.yaml に entry 追加 (id / legacy は空可 / title / related)、 (3) `python3 scripts/check-office-automation-index.py` で dangling 0 / orphan 0 を確認。 既存と内容が重複しないか先に dedup 確認 (= 検証系の [`pdf-visual-confirm`](#pdf-visual-confirm) / [`image-budget-exhaustion`](#image-budget-exhaustion) / [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) は overlap しやすい — validator が keyword 重複を surface する)。 🔎 **dedup info の仕分け**: validator の dedup は **title token 共有の heuristic** なので、 出たら精査して **FP (= 親子 `##`⊃`###` / 別概念 / 既に pointer 済) と 真の内容重複 (= 要 SoT 統一) を分ける**。 FP は触らない (= info を 0 にするのを目的化しない、 keyword 共有は構造上残り続ける)。
>
> 📂 **作業ルート (cwd) 外の office file** (`~/Downloads` / `~/Desktop` 等) を弄ると Claude Code が permission 確認を連発する → [`claude-code-permissions.md`](claude-code-permissions.md) で `additionalDirectories` に登録すると解消 (どの folder を登録するかは各自の personal layer の設定)。

---

## <a id="symptom-index"></a>🔑 まず読め + 症状 → 対処 早見表 (= 何も知らない session の入口)

⚠️ **Excel / Word を触る前、 自前で osascript / openpyxl を書き始める前に、 まずここで「既出の罠か」 を引く。** この doc は macOS Office 自動化の罠をほぼ網羅しており、 **既存 script で解決できることを hand-roll すると数十ターン溶かす**。 手順:

1. 本 doc + [`office-automation-principles.md`](office-automation-principles.md) (= slug の無い新罠はまず原則編) を読む。 個人層に Office 用 router があるならそれを先に
2. **既存 script を使う (hand-roll しない)**:
   - **xlsx → PDF / 視覚確認**: [`scripts/xlsx-to-pdf.sh`](#xlsx-to-pdf-script) (LibreOffice → Excel osascript fallback、 reset + timeout + automation 許可案内 込み)。 ⚠️ 自前で `save workbook as … PDF` を書くと **-50**。 動く形は **sheet 単位** `save as <worksheet> … file format PDF file format` (= script が既に実装済)
   - **雛形 PDF へ直接印字 (単票・紙提出)**: [`scripts/pdf_form_fill.py`](#pdf-prefill-direct)
   - **docx → PDF**: [`scripts/docx-to-pdf.sh`](#docx-to-pdf-pages)
   - **pptx → PDF (スライド、 網掛け/pattern fill を潰さない)**: [`scripts/pptx-to-pdf.sh`](#pptx-to-pdf-powerpoint) (PowerPoint native export 優先 = 最高忠実度、 LibreOffice は潰すので fallback のみ)
   - **様式改変 / 破損の検出**: [`diff-form-xlsx.py`](#diff-form-xlsx-detection) / `check-xlsx-integrity.py` / `check-docx-integrity.py`
3. **自前の osascript を書くなら Office に触らせる file は staging copy だけ** — 本 doc のコード例の `/abs/path/…` は staged copy の placeholder として読む (実行は `scripts/office-stage-run.sh <file> -- osascript x.applescript {}` か helper。 in-place は hook が deny) → [`office-inplace-guard`](#office-inplace-guard)

> **RCA 2026-06-16 (= 本 section の存在理由)**: ある session が上を読まずに学術様式の Excel cell 記入を hand-roll した結果、 **既出の罠 (日付 serial 化 [`excel-write-string-autoconvert`](#excel-write-string-autoconvert) / consecutive-op freeze [`excel-osascript-cell-write`](#excel-osascript-cell-write) / PDF export の verb 誤り [`xlsx-to-pdf-script`](#xlsx-to-pdf-script)) を全て再発見し、 さらに Excel を 5 サイクル叩いてクラッシュさせた**。 = 「読めば 1 発、 読まねば数十ターン + クラッシュ」。 後続 session がこの轍を踏まないための入口がこの早見表。

### 症状 → 対処 早見表

| 症状 (観察できること) | 真因 | 対処 (→ slug) |
|---|---|---|
| 案件の driver を engine の helper 呼び出しに置き換えたが、 **出力が変わっていないと言い切れない** (頁数・文字列の照合は通る) | text だけの照合は置き場所のずれを見ない (数 pt のずれは紙でだけ目立つ) | 置き換える前と後を同じ機械で描いて画素で比べる = [`scripts/pdf-render-equal.py`](../scripts/pdf-render-equal.py) (違えば最初に違う頁と囲む矩形 〔pt〕 が出る。 既定 150 dpi、 低い dpi は丸めて「一致」 と出る) |
| xlsx / xlsm の値を数セル変えたいだけなのに、 Excel が遅い・落ちる / openpyxl で保存すると図形・ボタンが消える | 値の変更に workbook 全体を開いて保存し直している | worksheet XML の `<c>` だけ差し替える `scripts/xlsx-zip-set-cells.py` → [`xlsx-cell-value-zip-surgery`](#xlsx-cell-value-zip-surgery) |
| 印刷物を user に見せるたび別の欠陥が出て刷り直しが続く | 各修正後の検証が直前の症状にだけ狭まる + 「画面で見えた」 を印刷の保証にしている | `pdf-print-preflight.py` + crop 目視 + 全頁 PNG を user に → [`print-preflight`](#print-preflight) |
| 様式付属の**説明書き・記載例・マスタ・白紙の頁まで紙に出た** (頁数の検査は通っていた) | 生成の単位が様式の file 丸ごと + 頁数の一致は刷る頁の集合を問わない + 刷る段からどの頁を出すかが見えない | 頁の役割を記入 map に・刷る file は提出頁だけ (`pdf-print-preflight.py --pages`)・宣言を file に埋めて刷る直前の gate が読む → [`print-submission-pages-only`](#print-submission-pages-only) |
| `lp -o media=A4` で送ったのに**別サイズの紙 (B5 等) で出る** | 本体 (操作パネル) の用紙サイズ設定が job の指定より優先された | 刷る前に本体の用紙設定とトレイの紙を user に確認 → [`print-preflight`](#print-preflight) 5. |
| 何頁もある読む資料が**片面で出た** / `lp` の前の hook が**「2 頁以上の PDF を片面で刷ろうとしている」** で止めた | 前の印刷 (1 枚ものの様式) の片面の指定を写した | 刷る物で選び直す = 読む物は長辺綴じの両面、 片面が求められる物だけ理由を書いて片面 → [両面か片面か](#duplex-by-use) |
| `lp` の前の hook が**「本体の用紙が PDF と合わない」** で止めた | 本体が IPP で報告するトレイの用紙 (本体の設定) が PDF の寸法と違う | 本体の設定と紙を PDF に合わせてから刷り直す。 意図した縮小・拡大なら command の頭に `PRINT_PREFLIGHT_PRINTER=0` → [本体の用紙を IPP で聞く](#printer-media-ipp) |
| 頼まれて刷ったら**もう刷ってあった** (同じ紙が何枚も) | 依頼が記録を見ずに期限の知らせから書かれた / 本人の手の印刷が記録に無い / 記録を見たのに依頼の文どおりに刷った | 刷る前に点呼行と送った job を見て、 あれば依頼者に確かめる → [もう刷ってあるか](#print-already-done-check) |
| overlay した電話番号・メールが罫線に被る / 隣セルにはみ出す / 数字だけ浮いて見える | ラベル右端基準の配置、 CJK と数字の baseline 差 | 縦罫線 (`get_drawings`) を anchor、 数字は行中心 → [`pdf-overlay-anchoring`](#pdf-overlay-anchoring) |
| PyMuPDF で追記した日本語/数字が**画面では正常・印刷で文字化け / 位置ずれ** | `japan`/`helv` 組み込み font は glyph 非埋め込み = printer に代替 font が無い | 印刷用は 600dpi **RGB** raster 版を刷る (font 埋め込みでも同 printer で化けた) → [`pymupdf-builtin-font-print-mojibake`](#pymupdf-builtin-font-print-mojibake) |
| 値を入れた docx 様式の表で、 **長い本文の後半が画面にも PDF にも無い** (頁は増えない・見出しの検査は通る) | 行の高さが固定 (`hRule="exact"`) = 枠を超えた字は描かれない | Word の PDF の文字に書いた値が全部在るかで止める、 行の高さは変えず本文を詰める → [`docx-exact-row-height-clipping`](#docx-exact-row-height-clipping) |
| 値を入れた xlsx 様式の大きな記入枠で、 **長い文の終わりの段落が PDF に無い** (値は完全・様式の警告も出ない) | 枠の高さと書式が保護で固定 = 枠を越えた行は下から描かれない | 文を枠に入る長さに縮める。 渡す前に写しで照合 → [`fixed-height-protected-box`](#fixed-height-protected-box) |
| 値を入れた docx 様式が **1 頁→2 頁にはみ出す**、 折り返すのは触っていない行 | autofit 表は 1 セルの長い値で grid 列幅を組み替え、 別行のセルが狭まる (`tblLayout fixed` でも直らず) | 可変長値・○・認印は overlay、 溢れる 1 行だけ 9.5pt、 雛形 render と y 座標突合 → [`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow) |
| 日程表型の docx 様式 (見出しの行 + 書き込む 1 行) で、 **日ごとの行が列の間でずれる / 字の間が広がる / 欧文だけ別の font で出る** | 狭い列の行が Word で折れて行数が食い違う、 両端揃えの段落の中の改行で終わる行が広がる、 雛形の既定の欧文 font が紙に無い | 行を列の幅に切って揃え、 書く cell を左揃えに、 欧文を雛形の紙の font に → [`docx-one-cell-many-lines`](#docx-one-cell-many-lines) |
| 値を入れた docx 様式が **1 頁→2 頁にはみ出す**、 表は崩れず末尾の行 (「以上」・空の段落) が次頁へ | 本文の段落の値が長く、 下の段落が下余白を越えた (末尾の空の段落も 1 行取る) | 前の版の PDF と docx の下余白から余りの行数を測って詰める、 値が揃う前は案件の写しに仮の値で build → [`docx-body-line-budget`](#docx-body-line-budget) |
| Excel がクラッシュ /「作業内容を回復」 dialog | 同 session で osascript の open/save/close/quit を多数 cycle し既存 instance を酷使 | **補正を 1 pass に織り込む単発記入** + round が要る時だけ guard の reset (user の文書があれば quit しない) → [`excel-osascript-cell-write`](#excel-osascript-cell-write) / [`office-app-reset-guard`](#office-app-reset-guard) |
| osascript が `-1712` (AppleEvent timeout) | Excel が固まり / **background 実行で automation 許可 dialog を出せない** | `office-app-guard.sh state` → `clear` なら reset、 user の文書があれば user に終了を頼む (kill しない) / **初回は foreground で許可 dialog に応答** → [`office-app-reset-guard`](#office-app-reset-guard) / [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) |
| **`.xlsm` を渡した** Excel の PDF 書き出しが `-1712` で止まり、 打ち直すと `-1708` (open workbook を続けられない) | 開いた瞬間に Excel がマクロの扱いを聞く dialog を出して答えを待つ (背景で開くので見えない。 staging は sandbox の許可の dialog を消すが、 この dialog は消さない) | 書き出しにマクロは要らない = VBA を外した `.xlsx` の写し (`[Content_Types].xml` の main を `spreadsheetml.sheet.main+xml` に、 `vbaProject.bin` とその rel を外す) を渡す。 出てしまった dialog は、 開いているのが自分の写しだけなら、 マクロを使わずに開く側のボタンで閉じ、 写しは保存せずに閉じる (実測) → [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) |
| 値を入れた xlsx 様式の PDF で、 **値に刷り込みの「/」 などが重なる** / **札 (label) の字の右が切れる** | 区切りの字が cell の値でなく図形として置かれている (cell の値の検査には出ない) / 札の字は右の空いた cell に溢れて見えていただけで、 右の cell に値を入れると切れる | 区切りの間ごとに別の cell に入れる (日・月・年)、 札の右の cell を空けて 1 つ右から書く。 どちらも PDF に描いて目で見るまで分からない (実測) |
| 変換・記入のたびに **Excel / Word が前面に出る** / user が開いていた book が閉じられた・保存 dialog で止まった | 旧手順の `activate`・Finder `open`・毎回の `quit` / `killall` / `pkill` | 起動は `open -g`、 activate しない、 quit は開いている文書を聞いてから自分のものだけ → [`office-app-reset-guard`](#office-app-reset-guard) |
| Office 独自の**「ファイル アクセスを許可」 dialog が案件 dir ごとに出る** / PDF export の AppleScript が `-1712` で止まる (dialog が裏に出ている) | Word / Excel / PowerPoint は App Sandbox = **folder へ書く瞬間**に folder 単位の grant を要求 (open は通る、 save-as で出る) | 変換 script は **事前 grant 済み staging dir 経由が default** (= Office 自身の group container、 dialog ゼロ)。 手書き osascript・案件ごとの driver も staging 経由 (= `scripts/office-stage-run.sh` か helper)、 **in-place の open / save は PreToolUse hook が deny する** → [`office-pregranted-staging-dir`](#office-pregranted-staging-dir) |
| osascript が `-609`「接続が無効」 で全 cell が沈黙・未書込 | 同一 tell に `close saving yes`+`quit` を詰めた / app 未 ready | guard の reset ([`office-app-reset-guard`](#office-app-reset-guard)) + 4 勘所 → [`excel-osascript-cell-write`](#excel-osascript-cell-write) |
| `save` だけが `-50` で落ちる (値の書き込みは通る) / PDF 書き出しが**成功と返るのにファイルが無い** / Word・Excel 上部に「表示のみ … ライセンス認証」 の帯 | **Office のライセンスが未認証 (表示のみモード)** = 開けるが保存・書き出しができない。 新しい Mac への移行直後に起きやすいが、 使っている最中に外れることもある (実測: 直前の保存は通り、 次の書き出しで試用版の案内の画面が出て止まった = 同じ session の中でも前の成功は認証の保証にならない。 認証し直した直後の Excel は AppleScript に応えず 〔ブックの一覧が `missing value`、 書き出しが -1728〕、 Excel が一度終了した後の起動で通った = 実測、 因果は未確認) | 認証の有無 = `~/Library/Group Containers/UBF8T346G9.Office/Licenses/<版>/` が空か (認証すると file ができる)。 サインインは user 操作 (資格情報を agent が扱わない)。 待つ間は同じ folder に file ができるのを見張って続きへ進む (「済んだら教えて」 と頼まない)。 一度 Excel で保存・書き出しできる機械かを確かめる = staging の e2e 検査 ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir)) |
| osascript が `-50` パラメータエラー | **`save workbook as … PDF` (workbook 単位の verb)** / merged cell への number-format 設定 | PDF は **sheet 単位** `save as <sheet>` ([`xlsx-to-pdf.sh`](#xlsx-to-pdf-script)) / 書式強制は apostrophe (下行) |
| 日付が「46205」 等の serial 数字で印字される | Excel が和文日付文字列を date 値に auto-convert + cell 書式が General | **apostrophe prefix で text 強制** → [`excel-write-string-autoconvert`](#excel-write-string-autoconvert) |
| 申請日等が「火曜日, 6/月 16, 2026」 の冗長書式で表示 | `=TODAY()` 等 date 書式の cell を date 値で上書き → 冗長書式を継承 | apostrophe prefix の text で上書き → [`excel-write-string-autoconvert`](#excel-write-string-autoconvert) |
| **前回通った書類を copy したのに差し戻された** / 別の trip の値が紛れ込む | 前例ファイル base (= 受理は正しさの証拠にならない + 見えない残骸を運ぶ) | 配布雛形 base + 値は spec・体裁は temp の 3 分離 → [`template-base-not-precedent-base`](#template-base-not-precedent-base) |
| **提出用 PDF を再生成したら日付が変わった** / 報告書の日付が用務より前 | 様式の日付欄が `=TODAY()` のまま (= 生成日が入る) | fill 完了時に日付シリアルの固定値へ焼く → [`form-today-formula-freeze`](#form-today-formula-freeze) |
| **印影が印刷でグレーになる** / blackAndWhite off にしたら背景色が出た | 様式の `blackAndWhite=True` は背景色抑制に必要で、 workbook 内の画像は必ず白黒化される | 白黒 PDF を生成後に **overlay-seal-pdf.py** で印影を乗せる (text anchor 配置 + 赤 px assert) → [`seal-color-pdf-overlay`](#seal-color-pdf-overlay) |
| **印影を重ねた PDF をメール添付・共有で出しかけた** (「印影はもう入っている」 が送れる理由に見えた) | 紙専用という性質が file に書かれておらず、 送信の確認は同意だけで添付の中身を見ない | 作る時に紙専用の印 + 出口で添付の中身を見る gate (例外は代理印刷と、 運用側が有効にした白黒の写し) → [`seal-artifact-marker`](#seal-artifact-marker) |
| **印影・署名の画像を xlsx に置きたい** | openpyxl `add_image` は comments part を倍増させ Excel が破損警告 (+ formula cache も消える) | Excel osascript で `make new picture` (= anchor cell の left/top から points 指定) → [`xlsx-image-via-excel`](#xlsx-image-via-excel)、 script = `affix-image-xlsx.py` |
| 標題・縦書きラベル・textbox が消えた | openpyxl の save が drawing (shape) を破壊 | Excel osascript / fitz 直印字 / 別 file XML 移植 の 3 経路 → [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) |
| **刷った PDF から様式番号・区分の枠・㊞ の図形が消えた** (案件の xlsx には在る / 様式番号の末尾 1 字だけ欠ける) | PDF 用の temp を openpyxl で保存した (xlsx の走査に出ない) / 字幅ぎりぎりの枠の clip | 図形を移し直す or Excel で刷る。 検出 = `check-form-static-text.py` → [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) の末尾「PDF にするための temp でも同じ」 |
| 様式の**チェックボックスの箱が紙 / PDF から消える** (窓口から「どちらか判別できない」 と照会が来る) | openpyxl の save が form control (= `xl/ctrlProps/*` + VML Checkbox) を drop (標題 textbox と同経路・より無症状) | **Excel の経路で刷る** (箱が紙に戻る = 立体の箱は画像、 平らな箱は vector) + 選択は箱の値で表す → [`excel-form-control-render`](#excel-form-control-render)。 検出 = 雛形と ctrlProps 数の比較 + 素刷りとの画像の数 (`check-form-static-text.py --blank`。 平らな箱は画像の数に出ない = 箱の値の gate と印の数の照合が拾う)。 文字 ☑ を label に前置するのは箱を戻せない経路の fallback → [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) |
| checkbox の**箱の辺が欠けて刷られる** (右辺だけ無い箱がある、 素刷りでも同じ) | control の枠 (pt) が描く箱より小さい (Excel は control を枠の大きさの raster にする) | 刷る前に枠を 18pt へ**幅だけ**広げる (`formcase` の Excel 経路は自動) → [`excel-form-control-render`](#excel-form-control-render) |
| checkbox の**箱が隣の行の点線に跨った** / 枠を広げたら箱が下がった | 枠の高さを足した (Excel は箱を枠の中で縦に中央に描く) | 幅だけ広げる + 置き場から見た箱の offset を素刷りと比べる → [`excel-form-control-render`](#excel-form-control-render) |
| checkbox に ✓ を入れたのに**紙では灰色の点** (画面では見える) | control 自身の ✓ は raster の数 px (紙で約 1 mm) | 印の入った箱に太い ✓ を PDF の vector で重ねる (`check-form-static-text.py --mark-checked`) → [`excel-form-control-render`](#excel-form-control-render) |
| formula 編集後 PDF / xlsx で別 cell の値が空欄 / `None` 化 | openpyxl の save が周辺 cell の formula cache を消す (= AST は保持するが cached value を再計算せず drop) | sentinel guard で abort + Excel.app open+save で再計算復元 → [`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache) |
| 値は書けたが見た目を PDF で確認したい | — | [`xlsx-to-pdf.sh`](#xlsx-to-pdf-script) で render。 ⚠️ **Quick Look (`qlmanage`) は textbox/標題 を忠実に描かない** → drawing 健在は zip 内 drawing 数で、 体裁は xlsx-to-pdf.sh の PDF で |
| 承認欄/印影欄ボックスの**下罫線が出ない** (box が下に開く) | Excel→PDF が最下部の結合セル下罫線を落とす (罫線は xlsx に在るのに出力で消える) | **`close-pdf-form-boxes.py`** を pipeline 最後に挟む (= 開いた枠を全検出して閉じる、 print_area 拡張では直らない) → [`excel-pdf-bottom-border-drop`](#excel-pdf-bottom-border-drop) |
| 値検査は全部通るのに **PDF にすると見た目が崩れる** (点線が残る / 字が小さい / 行の下半分が空白 / 未使用欄に記号) | 崩れの原因が**セルの外側の属性** (border / 行高 / merge 単位) にあり値 dump では原理的に不可視 | レイアウト不変条件の gate を書いて**生成 driver の冒頭に配線** (FAIL なら成果物を作らない) → [`form-layout-invariant-gate`](#form-layout-invariant-gate) |
| 氏名/所属など**長い文字列が結合セルで両端切れ** | 固定 font でセル幅超過 + **shrink_to_fit は結合セルで無効** | **font size を下げる** (osascript は `font size of font object`) + `check-form-clipping.py` で機械検出 → [`merged-cell-text-clipping`](#merged-cell-text-clipping) |
| xlsx が openpyxl から save できない / lock `~$…` が残る | Excel が当該 file を開いている | 開いているのが自分の copy なら閉じる、 user が開いているなら閉じてもらう + lock 削除 → [`xlsx-locked-by-excel`](#xlsx-locked-by-excel) |
| Bash tool で `sleep` がブロックされ reset 待ちが打てない | harness が foreground の bare `sleep` を禁止 | bare sleep を打たず **`office-app-guard.sh reset`** (終了待ちを内包) か wrapper を呼ぶ / osascript 内 `delay` / 別 op は run_in_background |
| 事務からの zip を展開したらファイル名が文字化け (`+ˆé—l.xlsx` 等) | zip のファイル名が cp932 (Shift-JIS) で、 macOS unzip が cp437 と解釈 | python zipfile で cp437→cp932 re-decode 展開 → [`zip-cp932-filenames`](#zip-cp932-filenames) |
| 様式が「記入例」 入り sheet 1 枚だけ (空欄の記入 sheet が無い) | 記入例をそのまま実データに置換して提出する型の様式 | 記入例 rows を全 clear + 実データ、 ⚠️ pulldown 源泉 cell を消さない → [`example-sheet-to-real-data`](#example-sheet-to-real-data) |
| fill 済 xlsx を**納品する**が計・合計 cell が data_only / preview で空 | fresh 雛形の formula は元々 cache 無し + openpyxl save も cache を作らない | 納品前に Excel open+save で焼き込み → data_only で検算 assert → [`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache) |
| 何を / どこに書くか不明 | — | 着手前に [`form を dump`](#form-dump-first) (原則編が先) |
| 様式の label を誤って上書きしていないか | label vs input row の混同 | [`diff-form-xlsx.py`](#diff-form-xlsx-detection) で機械検出 |
| **docx 様式**でラベル欄に値を上書き / 欄を空欄のまま / labeled 列が空 / 見出し消失 | label vs input の混同・記入漏れ・視覚確認が「自分の記入箇所」 止まり | [`diff-form-docx.py`](#diff-form-docx-detection) で機械検出 (= 表紙/申請書 docx 様式、 xlsx 版の docx 対) |
| **docx 様式**を記入したら**頁からはみ出した** / 行が折れた / 足した欧文だけ別の (太く見える) font | 記入行 (自己終了の空段落 `<w:p .../>`) をその場の正規表現が見落とし、 段落を足した / 足した run に `w:rFonts` が無い | 段落は共有の部品で切る → [`docx-paragraph-split`](#docx-paragraph-split)。 検出 = [`diff-form-docx.py`](#diff-form-docx-detection) (段落の増加・足した欧文の font・Word で描いた頁数と様式の字のずれ) |
| docx の PDF 化が止まり、 「見た目は未確認」 と書いて先へ進みかけた | 変換を目視の唯一の経路にしていた | 確かめ方の順 (Word の画面・本人の書き出し) → [`docx-layout-unverified`](#docx-layout-unverified) |
| **PDF 様式**で署名・値が label 文字に重なる (= 「○○欄」 が書かれた cell に画像/値を overlay) | label cell vs data cell の判別失敗 (= label を data と早合点)、 真の data cell は隣接の text ゼロ cell | placement 前に隣接 cell も列挙して text ゼロ cell を data と特定 + assert で gate → [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation) |
| **scan PDF** (= vector 無し / AcroForm 無し / 背景が raster image) のマス目欄に文字を overlay したら**マスの外・下罫線にぶら下がる・ずれる**ずれが多ラウンド収束しない | `get_drawings()` 空で cell 罫線が取れず、 当て勘 baseline で配置している (= scan PDF は pixel 解析が唯一の経路) | 記入見本ページを rosetta stone に + 罫線/文字を**差分法で分離** + baseline 計算 (descender 注意) → [`scan-pdf-pixel-anchor-overlay`](#scan-pdf-pixel-anchor-overlay) (🔥 重要度最大) |
| fitz `insert_text((x, y), s, ...)` の y にマス中心を渡したら**文字がマス上半分にずれる** | `y` は **font baseline** であって visual top / center / bottom ではない (= 一番混同される PyMuPDF API contract) | 数字は descender 0 / 漢字は descender 0.12em で baseline = visual_center + (ascender - \|descender\|)×size/2、 test PDF で bbox 実測してから本番 → [`pymupdf-insert-text-baseline`](#pymupdf-insert-text-baseline) |
| 自筆署名 PNG overlay が薄く / 細く見える / 印刷で線が掠れる | antialias edge の灰色 RGB + 中間 alpha pixel が PDF render で淡く出る | PIL で alpha boost ×3.0 + RGB pure black 固定 → [`signature-image-overlay-density`](#signature-image-overlay-density) |
| PDF を mutate (image insert / 値 overlay) した後、 意図せず text 破壊 / 過去訂正の undo / image 重複が起きないか機械で点呼したい | 視覚確認だけでは「在って当然のものに目が行く」 = 「あるはずの無いもの」 を読み飛ばす | page 数 + text 不変 + must-present/absent + image stream delta の 5 項目 schema → [`pdf-mutation-verification-schema`](#pdf-mutation-verification-schema) |
| Word が「破損」 と言うが原因不明 | XML 宣言 single-quote / 空 `<w:tc>` 等 | [`check-docx-integrity.py`](#docx-checkbox-content-control) で決定論検出 |
| docx の font を下げても・行間を詰めても**ページ数が減らない** (日本語 Word) | section の `docGrid` (snap-to-grid) が行高を grid pitch に固定し font 縮小を無効化 | 本文段落の `snapToGrid` 無効化 / `linePitch` 縮小 → [`docx-pdf-page-compress`](#docx-pdf-page-compress) |
| フォント指定 (MSゴシック等) のある docx 様式を python-docx で fill して提出 → **「記載欄のフォントが指定と異なる」 差し戻し** | 新規 run に rFonts 無し → docDefaults theme (游明朝) に落ちる。 paragraph mark の rFonts は新規 run に**継承されない** + 空欄 cell は deepcopy 元 run が無い | fill 後に全 run + paragraph mark + header/footer へ rFonts enforce pass + PDF 埋め込みフォント allowlist assert → [`docx-new-run-rfonts-fallback`](#docx-new-run-rfonts-fallback) |
| 研究費様式の提出後に機関事務から**差戻し** (経費の費目分け / 機関コード / 「本人に下線」 等の書式指示欠落) | 費目区分・コード verify・format 指示は fill driver 設計時に発火しないと構造的に落ちる (転記は書式を運ばない) | 差戻し対応 checklist = [erad-submission.md#sashimodoshi-response](erad-submission.md#sashimodoshi-response)、 費目 = [#keihi-himoku-kubun](erad-submission.md#keihi-himoku-kubun)、 コード = [#kikan-code-verify](erad-submission.md#kikan-code-verify)、 下線 = [`xlsx-rich-text-underline`](#xlsx-rich-text-underline) fill-driver caveat |
| 計算式を持つ xlsx に**画像を挿入**したい (図の貼付欄等) / openpyxl `add_image` 後に cache が消える・Excel 再保存で画像が消える | openpyxl save は cache を落とし、 その復元の Excel open+save が openpyxl 由来 drawing を落とす (= 堂々巡り) | **Excel clipboard paste 一択** (`paste worksheet`、 サイズは PNG の DPI で制御) → [`xlsx-image-insert-excel-paste`](#xlsx-image-insert-excel-paste) |
| **表 PDF を読んだら**値が隣の行・列と混ざる / 「誰の行の値か」 を取り違える / 数値列が「読めない」 ように見える | plain `get_text()` は内部格納順の連結で視覚順を保証しない (= 崩れて見えないまま誤帰属) | **layout-aware 抽出 ladder** (words+bbox y-band → dict → find_tables → clip) を降りる、 「読めない」 結論は ladder 全段の後 → [`pdf-table-layout-aware-reading`](#pdf-table-layout-aware-reading) |
| PDF で届いた新しい版を手元の写しに一字一句当てると、 **元に無い空白** (和文と数字の間・段落の終わり) が大量に混ざる | PyMuPDF が字の見た目の隙間に空白を補う (Word の和欧間の自動の空きも隙間) | 字の差と空白の差を分けて比べ、 空白は PDF に実在する字だけで決める (`doc-text-diff.py`) → [`pdf-text-fake-spaces`](#pdf-text-fake-spaces) |

---

## <a id="form-dump-first"></a>開始前に form を **必ず dump する** (= 推測で書かない)

雛形 xlsx を受け取ったら、 fill コードを書く前に必ず構造を全部出力する。 form ごとに layout・merged 範囲・data validation・列幅・font が異なる。 推測で write 先 cell を決めると merged の途中・validation 不整合・列幅と合わない font size を踏む。

🚨 **openpyxl で書く前の絶対 preflight (= drawing 検出)**: 下記 `dump_form.py` は **冒頭で zipfile から drawing 数を表示** する。 出力に `🚨 DRAWINGS DETECTED:` が出たら openpyxl `wb.save()` は textbox / 縦書きラベル / autoshape を **破壊する**ので、 [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) の回避経路 (= `excel-osascript-cell-write` / fitz 直印字 / drawing XML migration の 3 択) を選んでから fill code を書き始めること。 dump 出力を見ずに openpyxl 編集に進んだ瞬間が **drawing 破壊の発火点** (= 2026-06 に複数回再演された)。 single-line 確認は `unzip -l form.xlsx | grep -iE 'drawing|media'` でも可、 dump_form.py の自動化はその chore を不要にする。

下記 `dump_form.py` を雛形毎に 1 回実行 → 出力を見て fill 対象 cell を確定する:

```python
#!/usr/bin/env python3
"""Inspect xlsx template structure: cells, merged, validation, column widths.

🚨 Drawing preflight is the FIRST inspection (= openpyxl destroys drawings on save,
   see openpyxl-destroys-drawings). Out put surfaces drawing count before sheet loop.
"""
import sys
import zipfile
from openpyxl import load_workbook

PATH = sys.argv[1] if len(sys.argv) > 1 else 'template.xlsx'

# 🚨 Drawing preflight (= openpyxl wb.save() destroys these — pick avoidance path FIRST)
with zipfile.ZipFile(PATH) as z:
    drawings = [n for n in z.namelist() if 'drawings/drawing' in n]
    media = [n for n in z.namelist() if 'xl/media/' in n]
    if drawings:
        print(f"🚨 DRAWINGS DETECTED: {drawings}")
        print("   ⚠️  openpyxl `wb.save()` will destroy these (textbox/shape/縦書きラベル等)。")
        print("   → 回避経路: excel-osascript-cell-write / fitz 直印字 / drawing XML migration")
    else:
        print("(drawings: none — openpyxl save 安全)")
    if media:
        print(f"(media: {len(media)} file(s))")

wb = load_workbook(PATH, data_only=False)

for sname in wb.sheetnames:
    ws = wb[sname]
    print(f"\n========== Sheet: {sname} [{ws.sheet_state}] ({ws.max_row}r × {ws.max_column}c) ==========")  # sheet_state で hidden/visible を起点で明示 (= 全シート把握原則)
    # Column widths
    print("\n-- Column widths --")
    for col_letter in 'ABCDEFGHIJKLMN':
        cd = ws.column_dimensions.get(col_letter)
        if cd and cd.width:
            print(f"  {col_letter}: {cd.width:.1f}")
    # Merged ranges
    if ws.merged_cells.ranges:
        print("\n-- Merged ranges --")
        for r in ws.merged_cells.ranges:
            print(f"  {r}")
    # Data validations (standard format; extension format is NOT readable by openpyxl)
    if ws.data_validations.dataValidation:
        print("\n-- Data validations --")
        for dv in ws.data_validations.dataValidation:
            print(f"  sqref={dv.sqref}, type={dv.type}, formula1={dv.formula1}, operator={dv.operator}")
    # All non-empty cells (label or value)
    print("\n-- Non-empty cells --")
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None:
                v = str(c.value).replace('\n', '⏎')[:80]
                print(f"  {c.coordinate} (font={c.font.size}pt {c.font.name or '?'}, wrap={c.alignment.wrap_text}): {v}")
```

実行: `python3 dump_form.py /path/to/様式1.xlsx | tee form-structure.txt`

出力を `form-structure.txt` に保存しておくと、 fill code 書きながら同時に参照できる + 後で再 fill する時 (= 雛形更新時) の diff も取れる。

> **注**: openpyxl は **extension 形式の data validation** (Excel 2007+ で追加された list dropdown 等) を読めない (= `UserWarning: Data Validation extension is not supported and will be removed` で警告 + skip)。 dropdown 選択肢を知るには 雛形 xlsx を Excel/Numbers で開いて目視するか、 「リスト」 タブ (= form 内部の選択肢シート) を openpyxl で別途読む。

## <a id="gov-form-input-cell-heuristics"></a>gov-form xlsx の入力セル特定 経験則 (= dump 後の読み方)

[`form-dump-first`](#form-dump-first) で全 dump した後、 **どのセルが入力か** を見分ける heuristic。 学振・JST・科研費・厚労省・財団等の gov-form xlsx に共通して観測される pattern (= 共通の文書様式パッケージ起源と推測)。

| heuristic | 内容 |
|---|---|
| **文字数カウント列の式** | `=LEN($Dn)` のような **文字カウント式が指す先が入力セル**。 例: E列に `=LEN(D列)` → 入力は **D列**、 N列に `=LEN(C列)` → 入力は **C列**。 ⚠️ 字数表示用の式は label でなく**入力セル位置の signal** として読む |
| **Y入力/チェックボックス** | ラベルセルと**入力セルは別**。 入力セルは `data_validations` の `list "Y"` で特定 (= 多くは**ラベルの 1 つ左の列**)。 ラベルセル自体に "Y" を書くと [`label-overwrite-bug`](#label-overwrite-bug) |
| **業績等の reps** | 「項目ごとに改行」 と書いてあっても **1 件 1 セル** が多い (= 公式 self-check が「N 項目記入済み」 で行数を数えるため)。 merged か個別かは dump で確認 |
| **必要性 / 長文記述** | ラベル行の **1 つ下の merged セル** が入力欄 (= ラベル行は header、 下に伸びる)。 ラベル行を上書きすると [`label-vs-input-antipattern`](#label-vs-input-antipattern) |
| **サマリ式 (経費等)** | 1 枚目のサマリは **他シートからの自動集計式** = 触らない。 明細を埋めると自動で集計される (= [`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache) で再計算保存も忘れずに) |

**driver reflex**:

1. dump 出力で `=LEN(` 式を全列で grep → 入力列 candidate を抽出
2. `data_validations` (extension format は openpyxl が読めないので [`form-dump-first`](#form-dump-first) の注を参照) を `list "Y"` で grep → checkbox 入力セル candidate を抽出
3. 各 candidate に書き込み → `data_only=True` で読み戻して expected 字数を assert (= 雛形 self-check が再計算するなら整合確認も同時に走る)
4. 並行して [`diff-form-xlsx.py`](../scripts/diff-form-xlsx.py) で label 改変を機械検証

⚠️ これは経験則: 全 gov-form が従うとは限らない。 個別 form ではまず dump して確認、 「LEN 式の先 = 入力」 が成立しない例 (= 別 sheet 集計 / 縦並び list / radio button) があれば dump の値で判断。 観測元: 複数の官製様式で安定。

## <a id="form-filename-convention"></a>ファイル命名規約 (form 別 registry)

行政・学術 form ごとに「ファイル名フォーマット」 が指定されている場合が多い。 fill 先のファイル名は **form 仕様通り** に作る (= submit 時の自動検証に必要)。 観測したパターン (placeholder のみ、 literal は private repo 側に置く):

| Form | 命名規則 |
|---|---|
| ある公募の様式1 | `様式1＿研究計画調書＿<機関コード半角数字>＿<姓ローマ字><名ローマ字>.xlsx` (区切りは **全角アンダースコア `＿`**、 「様式1」 の `1` は半角、 ローマ字氏名は姓名の順で連続書き) |
| 科研費 学振 DC1/DC2 | (個別の e-Rad 仕様、 form 毎に DC1.pdf / DC2.pdf 形式が指示される) |
| 学内・財団推薦書 (汎用) | `<書類種別>_<年度>_<対象者識別>_<目的>.<拡張子>` (区切りは form 仕様に従う、 半角_全角＿混在に注意) |

**最重要 gotcha — 区切り文字の半角/全角**: 公的様式の多くは雛形ファイル名で `＿` (全角アンダースコア、 U+FF3F) を使う。 user が補完入力する際に `_` (半角、 U+005F) で書くと spec 違反になる場合がある。 雛形ファイル名そのままを copy して提出側パーツだけ追記する方が安全。 「様式1」 の数字部分は 雛形によって半角/全角バラバラ (雛形 instruction では「様式１」 = 全角だが、 配布 file 名は「様式1」 = 半角、 など)。 **雛形 file 名を grep して、 文字種を厳密に確認する** のが第一歩。

新 form を扱う時は雛形の「記入にあたっての留意事項」 タブを最初に grep して、 ファイル名仕様を抽出する。 規則違反は submit 時に reject されることがあるため厳守。

---

## <a id="openpyxl-xlsx-fill"></a>openpyxl xlsx fill の落とし穴

### <a id="openpyxl-destroys-drawings"></a>⚠️ openpyxl の save は既存の textbox / shape (= 標題・縦書きラベル・図形) を破壊する

**症状**: 既存 xlsx (= 官製 / 事務様式テンプレ) を openpyxl で load → 値だけ書いて save すると、 **セルに乗っていない drawing オブジェクト (= 標題のテキストボックス・縦書きラベル・ロゴ図形・矢印) が消える**。 値は正しいのに「一番上の様式名が消えた」 等の事故になる (= 事務に「様式が改変されている」 と差し戻される。 label 上書き [`label-vs-input-antipattern`](#label-vs-input-antipattern) と並ぶ**様式改変の二大主因**)。

**原因**: openpyxl は drawing part (`xl/drawings/drawingN.xml`) を完全には round-trip できない。 load 時に解釈できない shape を保持せず、 save 時に drop する。 **`add_image` で入れた純画像は残るが、 textbox / autoshape / グループ化図形は失われる**。

**form control (checkbox / radio / dropdown) も同じ経路で全滅する**: `xl/ctrlProps/*` + vmlDrawing 内の `ObjectType="Checkbox"` + 対応 drawingML part がまとめて drop される (= 実測: checkbox 22 個の様式雛形を load→save 1 往復しただけで 0 個)。 標題消失より**無症状** — 値も体裁も一見正常なまま「該当に ☑」 欄の**箱そのものが紙から消え**、 窓口の「どちらにチェックか判別できない」 照会で初めて発覚する。 ⚠️ 一度消えると下記「事後の救済」 の Excel open+save re-emit は **form control には効かない** (= 喪失後に Excel 経由編集を重ねた file が 0 個のままだった観測)。 検出 = 雛形と成果物で `python3 -c "import zipfile;print(sum(1 for n in zipfile.ZipFile('f.xlsx').namelist() if 'ctrlProp' in n))"` を比較。 復旧 = 回避 1 (Excel fill) / 回避 2 (XML 移植) のほか、 **実務 fallback = 該当側 label セルに文字 ☑ を前置** (= cell 値なので xlsx でも PDF text 層でも機械 assert でき gate 化できる。 未チェック側の空箱は戻らないが、 窓口要求が「該当側の判別」 である限り足りる)。

**事前確認** (= 触る前に drawing の有無と種類を判定):
```bash
unzip -l form.xlsx | grep -iE 'drawing|media|ctrlProp'
#   xl/drawings/drawing1.xml          → twoCellAnchor/oneCellAnchor の textbox/shape (= openpyxl が壊す。要保護)
#   xl/drawings/commentsDrawingN.vml  → セルコメントの吹き出し (= 別物。標題ではない)
#   xl/ctrlProps/ctrlPropN.xml        → form control (checkbox 等。= openpyxl が全滅させる。要保護)
#   xl/media/imageN.png               → 埋め込み画像
```

**回避 (3 択 + 特殊 1)**: ⚠️ 2026-09-02 訂正 — 旧記述は「2 択」 だったが実際は 3 経路 (= 下の 1./0./2.) + zip 直編集の第 4 経路がある (= §入口の routing 行と一致させた)
1. **Excel osascript で値を直接書く** (= drawing を一切触らず cell value だけ変更、 最も確実)。 osascript の組み立ては [`excel-osascript-cell-write`](#excel-osascript-cell-write) の堅牢パターンに従う。
0. **(紙提出だけなら最速)** 雛形を Excel で PDF 化 → PDF に fitz で直接印字 ([`pdf-prefill-direct`](#pdf-prefill-direct))。 xlsx 成果物が要らない当日運用向け。
2. **drawing XML を migration** (= openpyxl save 後の xlsx に、 元 xlsx の `xl/drawings/` + 関連 `_rels` part を zip レベルでコピーし直す)。 値編集と drawing 保護を両立したいが Excel を起動できない (CI 等) とき。 ⚠️ **別 file (= 標題を持つ blank テンプレ) から注入して復元するときは注入前に 4 点を確認** (= いずれか欠くと標題ずれ / 破損): ① 両 file の **merged 範囲が一致** (= drawing の anchor cell がずれず標題が正位置に乗る保証)、 ② テンプレ側 drawing が **standalone** (= `xl/media` 画像を参照しない。 参照ありなら media と rels も連れて行かないと dangling rel になる。 連れて行く場合は `[Content_Types].xml` に拡張子 Default 〔例: emf〕 も追加)、 ③ 注入先に **drawing が皆無で `rId` が衝突しない** (= 既に drawing を持つ file に重ねると rId 重複で Excel が破損判定)、 ④ **`<drawing r:id="…"/>` を挿す worksheet root に `xmlns:r` が宣言されているか確認** (= 一部の生成 tool 産 xlsx は root が `xmlns` のみで **`xmlns:r` 無し** 〔その file の `<legacyDrawing>` が inline `xmlns:r` を持っているのが signal〕。 そのまま挿すと unbound prefix = invalid XML で Excel が「壊れている」 ダイアログを出す。 inline で `<drawing xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="…"/>` と書けば安全)。 **注入後の機械 gate**: `scripts/check-xlsx-integrity.py FILE.xlsx` (= `check-docx-integrity.py` の xlsx 版。 全 XML well-formedness 〔unbound prefix = ④〕 + rels 両方向参照整合 〔dangling Target / 未定義 rId = ③ の検出面 / rId 重複〕 + [Content_Types] coverage を Excel 不要・決定論で検出、 exit 1 で fail)。 **zip 直編集した xlsx は納品前に必ず通す** — ③④ は実害 2 件とも本 gate で捕捉できた class (= 規約 prose の注意書きだけでは 2 回とも素通りした、 2026-06-10 RCA)。 pass 後 [`pdf-visual-confirm`](#pdf-visual-confirm) で標題の有無・位置を目視。 最終 ground truth は実機 open (= docx の教訓と同じ、 validator は必要条件。 ⚠️ AppleScript `open` の戻り値 "opened" は修復ダイアログの有無を検出できない = open 成功を健全性の根拠にしない)。

   **再利用できる実装** = [`scripts/formcase/drawings.py`](../scripts/formcase/drawings.py) の `graft_drawings(src, dst, drop=None)` (同じ workbook を openpyxl で読んで save した file に、 ①〜④ を満たして同名 sheet の図形を移し直し、 本 gate まで通す。 form control は移さない。 formcase の build が temp の保存ごとに呼ぶ = [`form-case-pipeline.md#drawings-survive-temp`](form-case-pipeline.md#drawings-survive-temp))。

**再発しやすい経路 = 前例 fill script の流用** (2026-06-12 再発 RCA): 同種様式の過去 dir に openpyxl 製 fill script があると、 それを copy して書き始めるのが自然な動線になり、 **起点の drawing 確認を skip して同じ破壊を再演**する。 3 つの reflex で塞ぐ:
1. **前例 script を流用する瞬間こそ `unzip -l` 確認を発火**させる (= 「前例があるから安全」 は逆 — 前例 script が openpyxl 製なら前例 file 自身が既に標題を失っている可能性が高い)。
2. **openpyxl `load_workbook` 時の `UserWarning: DrawingML support is incomplete ... will be lost` は破壊予告**として扱う (= warning を見たら save する前に止まって経路を選び直す。 2>/dev/null で warning を捨てる習慣がこの signal を殺す)。
3. **過去の fill 済み file を base / 前例として再利用する前に drawing 数を確認** (= `python3 -c "import zipfile; print([n for n in zipfile.ZipFile('f.xlsx').namelist() if 'drawings/drawing' in n])"`)。 **喪失 file を base にすると喪失が連鎖**し、 「いつ消えたか」 の追跡も難しくなる。

**事後の横断 sweep**: この罠を一度踏んでいたと発覚したら、 **repo を跨いで、 同じ様式・同じ機構 (openpyxl の保存) の全経路**の過去の openpyxl 製 xlsx を drawing 数で、 その経路で刷った PDF を雛形との照合で走査する (= 下の [`#cross-repo-sweep`](#cross-repo-sweep)) (= 1 件見つかった時点で同経路の他 file も喪失している可能性が高い。 2026-06-12 の走査では 3 file 中 3 file が喪失済みだった)。

<a id="drawings-lost-in-temp-pdf"></a>**PDF にするための temp でも同じ・xlsx の走査では見えない** (2026-09-24 追記): 元の xlsx を触らず、 PDF にする使い捨ての temp だけを openpyxl で保存する経路でも、 その PDF から図形が消える。 xlsx の成果物が残らないので、 上の drawing 数の走査にも、 xlsx の書式の fingerprint にも出ない (= 痕跡は出力の PDF にしか無い)。 「元は触らない」 は元を守るだけで、 出力を守らない。 そういう code は load と save を warnings の filter で包んで警告を捨てがちで、 上の reflex 2 の予告も消える。 **検出は出力の PDF で行う** = [`scripts/check-form-static-text.py`](../scripts/check-form-static-text.py) (雛形の図形の字が出力 PDF の text 層に在るか。 様式番号の末尾 1 字が枠で切れたのも拾う、 字の無い図形 〔選択の丸・線〕 は射程外)。 ⚠️ **比べる基準を前の出力にしない**: 同じ経路で作った前の出力は同じ欠けを持つので、 「前の出力と語が同一」 の照合は欠けを正しいと認定する (実測: 経路の移行を旧 driver の出力との一致で確かめ、 見出しの欠けを引き継いだ)。 基準は雛形そのもの。

<a id="cross-repo-sweep"></a>**事後の横断 sweep は repo を跨いで、 同じ様式・同じ機構の全経路に掛ける** (2026-09-25 追記): 上の「過去の openpyxl 製 xlsx を走査」 を同じ repo の中だけで行うと、 同じ様式を別の repo の案件が同じ経路 (openpyxl の保存) で刷っていても届かない (実測: 1 つの repo で 4 件を確定した走査が、 隣の repo の同じ様式の案件に届かなかった)。 sweep の単位は「repo」 でなく「機構 × 様式」 = ① openpyxl で保存する script の一覧を repo を跨いで機械で出す ([`scripts/find-openpyxl-writers.py`](../scripts/find-openpyxl-writers.py)、 走査する repo は呼び元が渡す) ② xlsx の drawing 数だけでなく、 その経路で刷った PDF も雛形と照合する ([`scripts/check-form-static-text.py`](../scripts/check-form-static-text.py))。 RCA の型としての一般則 = [`debugging-discipline.md#same-mechanism-sweep`](debugging-discipline.md#same-mechanism-sweep)、 様式が何であっても成り立つ検査の形 = [`form-case-pipeline.md#fidelity`](form-case-pipeline.md#fidelity)。

**事後の救済 (= 既に喪失してしまった file の復元)**: Excel.app で xlsx を **open + save 1-pass** すると、 Excel が元 file に在った drawing 構造を知っているケース (= vmlDrawing 等の legacy drawing で base 雛形に痕跡が残っている場合) では drawing が **re-emit される**ことが観察されている (= `commentsDrawing1.vml` → `vmlDrawing1.vml` への戻りを観測した実例あり)。 ⚠️ **universal な復元保証ではない** (= sample size 限定、 base 雛形が drawing 情報を完全に失っているケースは復元しない)。 osascript snippet は [`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache) の修復経路を流用 (= 副次効果として formula cache も同時復元)。 = 喪失検出 → まず Excel.app open+save で復元を試す → drawing 数 (`unzip -l xxx.xlsx | grep -iE 'drawing'`) で復元成否を verify → 復元しなければ回避 2 (= drawing XML migration) で再構成。

origin: 連続発生した「様式の標題テキストボックスが openpyxl save で消える」 事故。 cell value の一致検証では検出できず、 [`pdf-visual-confirm`](#pdf-visual-confirm) の PDF 画像確認で初めて気づく。 2026-06-12 に前例 script 流用経路で再発 (= 上記 reflex の起源)。 2026-06-23 に Excel.app open+save 経由の drawing re-emit を観測 (= 上記「事後の救済」 の起源)。

### <a id="template-base-not-precedent-base"></a>🔥 様式の新規 fill は「配布雛形 base + 3 分離」 — 前回提出したファイルを copy しない

**症状**: 新しい申請 / 出張 / 届の書類を作るとき、 「前回窓口を通ったファイル」 を copy して日付と行き先だけ差し替える。 楽で、 一見安全に見える (= 通った実績があるから)。 実際には**同型の誤りを何度でも再生産する**。

**なぜ前例 copy が事故るのか** (2026-07-31 に 1 日で 3 連再発した実測):

1. **受理された ≠ 正しい** ([`convention-design-principles.md#acceptance-is-not-specification`](../docs/convention-design-principles.md#acceptance-is-not-specification))。 前回ファイルは「事務が見逃した誤り」 を含んだまま通っていることがある (= 実例: 事務記入欄への記入・記入要領の赤字残置を含んだまま受理)。 copy はその誤りごと運ぶ。
2. **見えない残骸を運ぶ**。 提出に使わないシート (報告書等) に前 trip の literal (別の出張の経路・日付) が残っていて、 次の phase で顔を出す。 雛形なら数式が正しいシートから自動転記する。
3. **体裁カスタムと値が混ざる**。 何が意図した記入で何が前 trip の遺物か、 diff の基準を失う。

**処方 = 3 分離** (それぞれ home を分け、 混ぜない):

| 何 | home | 備考 |
|---|---|---|
| **値** (埋める / 空にする / なぜ) | **機械照合可能な spec** (yaml 等) + 一次情報 (主催者 program・本人回答・財源記録) | 空欄は散文では守れない — 「事務の欄だから空」 と「まだ埋めていない」 は、 spec が `state: empty / owner: …` と宣言して初めて機械的に区別できる |
| **体裁** (印字 scale・白黒・行高・print_area) | **生成 driver の使い捨て temp** | 元 xlsx に適用しない。 ⚠️ 配布雛形は素のままだと印刷に耐えないことがある (scale 無指定 = 横溢れでページ倍増 / blackAndWhite 無指定 = 入力欄の背景色が紙に出る) — その補正も temp で |
| **雛形** | 配布物のまま不変 | 触らない。 手に入る最新版か確認してから使う |

**再構築の実務** (= 既存の前例 base ファイルを雛形 base に移行する): 現行ファイルと雛形の**全 cell diff を機械で取る** — 差分 = 「意図した記入」 の完全リストが自動で得られる。 それを雛形 copy へ転記する (実測: 記入 70+ cells の様式 2 件で移行 ~30 分)。 diff に「現=None / 雛形=値」 として現れるのが**消すべき placeholder** で、 転記時に空文字を書く。

origin: 前回受理ファイルを base にした結果、 事務記入欄への記入・赤字残置・決裁 routing 欄の欠落を同日中に何度も指摘され、 user 「なんでちゃんともとからあるテンプレを使わないの？」 で本 pattern に転換。 diff 転記による再構築で前 trip の残骸 (別出張の経路 literal) も同時に発見・解消した。

**既知の誤りを含む提出版の保存 folder には quarantine marker を置く** (2026-08-11 追記): 提出済み版は史実 record として書き換えずに保存する ([`#errata-on-preserved-records`](../docs/convention-design-principles.md#errata-on-preserved-records) family) が、 **無印のまま置くと将来の作業者 (人間・AI とも) が「通った実績のあるファイル」 として copy する** — 本 pattern の origin 事故がまさにそれで、 散文の errata 記録だけでは再発した。 folder 冒頭に ls で必ず目に入る marker file (例: `00-⚠️-DO-NOT-USE-AS-BASE.md`) を置き、 中身は「既知の誤り正本への pointer + 本 § への参照」 の最小警告に留める (= 誤り明細の payload は errata 正本側に一元化、 重複させない)。

### <a id="form-today-formula-freeze"></a>⚠️ 様式に埋まった `=TODAY()` は fill 完了時に**固定値へ焼く** (= 再生成のたびに日付が動く)

**症状**: 官製様式の日付欄が `=TODAY()` で作られていることがある (= 「作成日が自動で入る」 親切機能のつもり)。 これを放置したまま提出用 PDF を生成すると、 **生成し直すたびに日付が変わる**。 提出済みの紙が 7/24 付なのに、 差し戻し対応で PDF を作り直したら 7/27 付になる — **相手が受け取った書類と手元の再生成物が食い違う**。

**なぜ「後で生成し直せば正しい日付になる」 は誤りか**: 書類は用務のずっと前に作る。 `=TODAY()` が出せるのは常に「いま」 であって、 **書類の意味が要求する日付ではない**。 典型的に食い違う:

| 欄 | 意味が要求する日付 | `=TODAY()` が入れる日付 |
|---|---|---|
| 依頼書・承諾書 | 依頼した日 / 承諾を得た日 (= 相手と共有済みの固定日) | 最後に PDF 化した日 |
| 報告書 | **用務が終わった後**の日 (= 事前提出は書式上ありえない) | 書類を作った日 = 用務の前 |
| 請求書 | 請求日 | 同上 |

**対処**: fill が終わった時点で `=TODAY()` を**その欄の意味で決めた固定値**に置き換える (= Excel の日付シリアル値を書く)。 数式を残さない。

```python
from datetime import date
serial = (date(2026, 8, 13) - date(1899, 12, 30)).days   # 1900 date system
```
```applescript
-- wbk = open workbook が返した参照 (workbook 1 は user の book を指しうる、 #office-app-reset-guard)
set value of range "Y10" of worksheet "報告書" of wbk to 46247
```

- 書式 (`number_format`) は雛形のものが効くので、 **シリアル値を書くだけで表示は「2026年8月13日 木曜日」 のまま**。
- 書き込み経路は [`excel-osascript-cell-write`](#excel-osascript-cell-write) (= drawing / comment / formula cache を壊さない)。
- **提出パッケージに含まれないシート** (= 未使用の海外用・マスタ 等) の `TODAY()` は放置してよい。 焼くのは出力される欄だけ。
- ✅ **日付固定の配当 = 「先刷り・先押印・後提出」 pattern**: 提出タイミングが規制される書類 (= 報告書は用務後にしか出せない 等) でも、 **規制されているのは提出であって印刷・押印ではない**。 日付を「あるべき日」 (= 帰着日等) で固定してあれば、 紙は事前に刷って**関係者の押印を 1 回で全部集められる** (= 用務後に本人 〔学生・学外者〕 を捕まえる手間の設計排除)。 提出フェーズ別に PDF を分割出力しておくと「束のまま誤提出」 ([`shucchou-runbook` 型の 2 フェーズ表] 参照) も防げる。

**検出** (= fill 後の点呼に入れる):
```bash
python3 -c "import openpyxl,sys; wb=openpyxl.load_workbook(sys.argv[1]); \
print([(s,c.coordinate) for s in wb.sheetnames for r in wb[s].iter_rows() for c in r \
if isinstance(c.value,str) and 'TODAY' in c.value])" book.xlsx
```

⚠️ 同じ罠は `=NOW()` / `=YEAR(TODAY())` 等の派生にもある。 grep は `TODAY|NOW` で当てる。

### <a id="seal-color-pdf-overlay"></a>🔥 印影を**赤いまま**印刷するには xlsx に埋めず **PDF 化後に overlay** する (= blackAndWhite 様式の色 trap)

**症状**: 事務様式 xlsx に赤い印影 PNG を入れて印刷 / PDF 化すると**印影がグレーになる**。 原因は様式テンプレの **`page_setup.blackAndWhite = True`** (= ほぼ全シートに入っている) — このフラグは**入力欄の背景色 (記入ヒントの塗り) を印刷に出さない**ために存在するので、 単純に off にすると今度は**背景色が全部紙に出て様式の見た目が変わる** (= どちらに倒しても壊れる)。

**構造**: 「様式は白黒で刷りたい」 と 「印影は赤で刷りたい」 は **workbook の印刷設定 1 個では両立しない**。 分離するには印影を workbook の外に出す:

1. workbook は blackAndWhite **のまま** PDF 化 (= 背景色が出ない、 従来どおりの見た目)
2. できた PDF に印影を **overlay** (= PDF レイヤには page setup が及ばないので色が残る)

**実装 = [`scripts/overlay-seal-pdf.py`](../scripts/overlay-seal-pdf.py)**:

```bash
overlay-seal-pdf.py IN.pdf --out OUT.pdf \
  --place 'page=1,anchor=印,occurrence=2,size=22,dx=-17' --image seal1.png \
  --place 'page=3,anchor=<氏名>,size=26,dx=12'          --image seal2.png
```

- **配置は page 上の text anchor 基準** (`page.search_for`) — pixel 座標でなく「『印』 の 2 個目」 「氏名文字列の右」 で指すので、 再生成で layout が微動しても追従する。 押印欄に「印」 マークがある様式は **anchor=印 + 負 dx で字に重ねる** (= 実押印の見た目)、 マークが無い様式 (= 氏名下線のみ) は **anchor=氏名 + 正 dx で右に置く**。
- 🔥 **乗算合成が本物らしさの核心** (= 2026-07-27 持ち主の洞察「線を完全に消しちゃうと不自然になるんだ。 下の黒い線も透けて見えてるよね？ 正しいのだと」): **実物の朱肉は半透明**で、 黒い罫線・印字は印影の**下から透けて見える** (= 減法混色)。 PNG を不透明で貼ると下の線・文字を**消して**しまい、 それが印刷印影の最大の giveaway。 engine は PNG を直接貼らず、 **対象領域の下地 (罫線・文字込み) を高 DPI render → 印影と乗算 (`out = base × lerp(1, seal_rgb/255, α)`) → 合成画像を貼り戻す**。 黒×赤 ≈ 黒 (線が透ける)、 白×赤 = 赤。 合成は下地込みなので継ぎ目も原理上出ない。
- **配置**: 乗算合成後は**線またぎが自然に見える** (= 実物と同じ) ので、 罫線回避 `avoid=h` は不要になった (default `none`)。 使うのは「金額など読めなければならない内容を覆いそうな時」 だけ。 サイズ優先の原則は不変 = **実物と同じ径をどの書類でも使う** (小径に絞るのは「実物と違うサイズ」 という別の giveaway)。
- **サイズの決め方 = 層1 [`hanko-digitization.md#seal-size-determination`](hanko-digitization.md#seal-size-determination) が正本** (= 規格径 → 円ターゲット較正 → fill 補正 → 並置目視 の 4 段)。 🔥 特に **PNG の content fill 系統誤差** (= canvas 余白のせいで紙上の印影が指定 × fill にしか出ない、 実測 11% 過小で校正 loop が 5 周迷走) — engine が PNG の不透明 bbox から自動補正するので **指定 pt = 紙上インク径**。 採用値は**書類種ごとに SoT へ固定値として記録**。
- engine は overlay 後に**対象領域の赤 px を assert** (= グレー化・置き忘れを機械検出、 fail なら出力を消して exit 2)。
- `--place` と `--image` は順序で対に (= 押印ごとに別 variant を渡せる)。
- 副次利点: workbook が pristine のまま (= drawing part を足さないので [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) 系の hazard がゼロ)。

**使い分け** (vs [`xlsx-image-via-excel`](#xlsx-image-via-excel)): 画像が**白黒で構わない** (or blackAndWhite の無い workbook) なら xlsx 内挿入も可。 **色が意味を持つ画像 (= 印影) は常に本 overlay 経路**。 driver (= 様式ごとの gen-pdf script) に組み込んで「1 コマンドで印影つき提出 PDF」 にするのが運用形。

origin: 大学出張様式 — xlsx 内挿入 (Excel osascript 経由) で入れた印影が印刷でグレー化 → blackAndWhite off にしたら入力欄の背景色 (オレンジ/青) が紙に出た → 本 2 段構成で両立。

### <a id="xlsx-image-via-excel"></a>xlsx に画像 (印影・署名) を置くなら Excel osascript — openpyxl `add_image` は **comments を倍増**させ formula cache も消す

**症状**: 既存の事務様式 xlsx に認印 PNG を入れようとして openpyxl の `add_image` + `wb.save()` を使うと、 画像自体は入るが **cell comment の part が二重に生成され** (= `xl/comments*.xml` が倍増)、 Excel が「ファイルが破損しています」 と警告する。 同時に [`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache) も併発する。

⚠️ [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) には「`add_image` で入れた純画像は残る」 とあるが、 **それは「入れた画像が消えない」 という意味であって「他の part が無傷」 という意味ではない**。 comment を持つ様式では別経路で壊れる。

**実測** (= 大学の出張様式、 comment 入り):

| part | 元 | openpyxl `add_image` | **Excel osascript** |
|---|---|---|---|
| `xl/drawings/*.vml` | 6 | 6 | 6 |
| `xl/comments*.xml` | 6 | **12** 🔴 | 6 ✅ |
| `xl/media/*` | 0 | 1 | 1 |
| 数式 cache | 値あり | **全 `None`** 🔴 | 値あり ✅ |

**対処**: Excel に挿させる (= [`excel-osascript-cell-write`](#excel-osascript-cell-write) の画像版)。 anchor cell の左上を基準に points で置く:

```applescript
tell application "Microsoft Excel"      -- activate しない / workbook 1 でなく open の返す参照 (#office-app-reset-guard)
  set wbk to open workbook workbook file name (POSIX file "/abs/book.xlsx")
  delay 1
  tell worksheet "依頼書" of wbk
    set r to range "AH11"
    make new picture at it with properties {file name:(POSIX file "/abs/seal.png"), ¬
      left position:((left position of r) - 8), top:((top of r)), width:34, height:34}
  end tell
  save wbk
  close wbk saving no
end tell
```

- **`left position` / `top` は range から読める** ので、 セル座標さえ決めれば px 当て勘は要らない。 微調整は points の offset で。
- **script 化済み**: [`scripts/affix-image-xlsx.py`](../scripts/affix-image-xlsx.py) (= `--sheet/--cell/--image/--size/--dx/--dy`)。 実行前に「Excel が同じ book を開いていないか」 を確認し (= 未保存編集の破壊回避)、 実行後に **inventory 差分と formula cache を assert** して、 期待 (media +1 / vml・comments 不変 / cache 生存) を外れたら backup から自動復旧する。 `--dry-run` で位置だけ確認可。
- 位置の最終確認は PDF に render して目視 ([`pdf-visual-confirm`](#pdf-visual-confirm))。

⚠️ **印影など「色が意味を持つ」 画像はこの経路では駄目なことが多い** — 様式テンプレの `page_setup.blackAndWhite=True` が印刷/PDF 化で画像をグレー化する。 その場合は [`seal-color-pdf-overlay`](#seal-color-pdf-overlay) (= PDF 化後に overlay) が正。

⚠️ **画像印影を埋めてよいのは紙で提出する成果物だけ** (= 印刷を挟まずファイルのまま相手に渡ると、 画像を貼ったことが判別されうる)。 媒体で運用が分かれる点は各自の運用 SoT で規定すること。 機械で守る形 = [`seal-artifact-marker`](#seal-artifact-marker)。

### <a id="seal-artifact-marker"></a>🔥 印影入りの成果物は「作る時に紙専用の印」 + 「出口で中身を見る gate」 — 規則の文だけでは送られる

**症状**: 「画像印影は紙で出すものだけ」 という運用が文書にあるのに、 提出方法を相談された場面で、 印影を重ねた PDF をメール添付で出す案が出る (実測)。 しかも「印影はもう入っている」 が、 **メールで出せる理由**として挙がる = 禁止の条件そのものが、 押す手間が済んだ準備完了の印として読まれる。

**なぜ規則の文では止まらないか**:
- 規則は印影・媒体という**性質**で書かれるが、 手続きの手順メモは**案件** (制度名・窓口) の語で探される。 案件の語で探すと性質で書かれた規則に当たらない。
- 手順メモの「刷る」 に印刷品質の理由 (raster 化) しか書かれていないと、 「印刷は要るのか」 と問われた瞬間に、 紙で出す本当の理由ごと手順が削られる。
- 送信の確認 dialog は「送ってよいか」 を聞く**同意**の gate で、 添付の**中身**を見ない。 承認する人の注意は文面に向いている。

**機械の形** (実装 = [`scripts/lib/seal_artifact.py`](../scripts/lib/seal_artifact.py) + [`scripts/check-seal-attachments.py`](../scripts/check-seal-attachments.py)):
1. **作る側**: [`overlay-seal-pdf.py`](../scripts/overlay-seal-pdf.py) が出力の PDF Keywords に `paper-only:seal-image` を書き、 [`pdf-print-preflight.py`](../scripts/pdf-print-preflight.py) `--rasterize` が raster 版へ引き継ぐ (印影が画素に焼かれて見分けられなくなるため)。 engine を通さず画像を直接貼る driver は `seal_artifact.mark_doc(doc)` を保存前に呼ぶ。
2. **出口側**: 添付の信号を 3 つの強さで見る — `marker` / `seal-image` (PDF の SMask・Office file の media 画像・PNG 自体の alpha が印影画像と完全一致。 直接貼った出力に効く) / `name+ink` (file 名の token + 頁の印影色)。 file 名だけの一致は警告に留める (印影の無い「印刷用」 版で誤検出するため)。 赤い画素の量だけでは判定しない (ポスター・会議資料で大量に鳴った、 実測)。
3. **例外 1 = 代理印刷**: 受け取った人が印刷して紙で窓口に出す場合。 宛先に窓口が含まれない ∧ 本文に「印刷して紙で出してほしい」 の依頼がある時だけ通す (経由者に印刷を明示する運用規則を、 そのまま機械の条件にする)。 窓口の address は連絡先の台帳から**導出**し ([#detector-config-must-be-derived](../docs/convention-design-principles.md#detector-config-must-be-derived))、 台帳を読めない時は例外を使わない (= 全部止める側に倒す)。
3b. **例外 2 = 白黒の写し (運用側が有効にした時だけ、 `--allow-monochrome-copy`)**: 窓口が原本でなく**写し**を求める書類があるなら、 色のある画素が 1 つも無い PDF は紙の原本を複写機で写したものと同等に扱い、 宛先に依らず通す (判定 = `seal_artifact.is_monochrome_copy`)。 原本に使う色の印影は止まったまま、 白黒の写しと色の印影の混在も止める。 どの書類を写しで出すかは運用側の規則が決める (engine は色の有無だけを見る)。 写しの作り方 = [`overlay-seal-pdf.py`](../scripts/overlay-seal-pdf.py) で印影を重ねた PDF を [`pdf-grayscale-copy.py`](../scripts/pdf-grayscale-copy.py) に通す (出す頁だけ・300 dpi・圧縮・紙専用の印を引き継ぐ)。 raster を圧縮せずに埋めるとメールの上限を超える (実測 1 頁 35 MB = [`gmail-sending.md#oversize-silent-failure`](gmail-sending.md#oversize-silent-failure))。
4. **出口は全部**: メール送信 CLI・MCP の send と draft (下書きは人が送るので作る時に止めるしかない)・共有・upload。 1 本だけ塞ぐと残りの出口から出る。

**印影画像を 1 枚に固定しない** ([`hanko-digitization.md`](hanko-digitization.md) の variant をランダムに引く規則) も同じ形で守る: code file に個々の印影画像の file 名が literal で出る追加行を pre-commit で止める (固定した driver は複製されて次の案件に引き継がれる、 実測)。

### <a id="openpyxl-clears-formula-cache"></a>⚠️ openpyxl の save は周辺 cell の formula cache を消す

**症状**: 既存 xlsx の cell X を openpyxl で書いて save した後、 編集対象**でない**別 cell (= 別 sheet 参照 formula や同 sheet 内 cross-cell formula) の cached value が `None` 化する。 後段で xlsx を `data_only=True` で読む driver (= 生成 PDF script で formula 結果を取り出す類) は **値が空欄**として読み、 PDF に空欄印字 or sentinel guard で abort する。

**原因**: openpyxl は cell formula の **AST** は保持するが、 計算結果 (cached value) を **save 時に再計算せず捨てる** (= openpyxl の構造的制約、 Excel の formula engine を持たないので再計算できない)。 編集された cell の周辺に限らず、 file 全体の cached value が drop されうる。 Excel.app で xlsx を **open + save** すると Excel の formula engine が全 formula を再計算して cache を埋め直すので復元する。

**事前検出 (= driver 側 reflex)**: openpyxl 編集後の xlsx を `data_only=True` で読む driver が pipeline に居る場合、 **編集対象外の不変 cell を sentinel として cache 空判定**するロジックを driver の冒頭に組み込む。 **engine helper として `pdf_form_fill.assert_formula_cache_intact(path, [(sheet, cell), ...])` を使うのが推奨** (= sentinel 要件のチェックと修復 hint message を 1 呼び出しに、 各 driver で同じ inline 例を書き写さなくて良い):

```python
# gen-pdf driver の冒頭 (= openpyxl 編集後の xlsx を読み込む直後)
from pdf_form_fill import assert_formula_cache_intact
assert_formula_cache_intact(SRC, [("申請者情報", "A5")])  # 別 sheet 参照 formula で氏名等を引く cell (例)
```

helper が import できない context (= layer 1 engine への path が通っていない / 単発の調査 script 等) では下記 inline pattern と等価:

```python
# 等価 inline (= helper を使わない場合)
wb_cached = load_workbook(SRC, data_only=True)
sentinel = wb_cached["申請者情報"]["A5"]
if sentinel.value is None:
    sys.exit("⚠️ formula cache が空。 openpyxl save が cache を破壊した可能性。 "
             "Excel.app で xlsx を open+save 1-pass 走らせて再計算を強制してから再実行してください。")
```

⚠️ sentinel cell の要件: (a) **編集 script が触らない位置** (= 不変)、 (b) **別 sheet 参照 formula で cache 依存** (= cache が消えれば None になる)、 (c) **元 file で formula が valid に解決済** (= 非 None が期待値)。 driver が後で値を読む cell でも要件を満たせば sentinel になりうる (= 「driver の出力に使わない cell」 は要件でなく、 cache 依存性が本質)。

**修復経路 (= 既に cache が消えてしまった後)**: Excel.app で xlsx を **open + save 1-pass** する applescript で全 formula を再計算 + 保存する:

```applescript
-- shell 側で先に: bash …/scripts/lib/office-app-guard.sh reset excel  (user の文書があれば quit しない、 #office-app-reset-guard)
tell application "Microsoft Excel"      -- activate しない (背景のまま)
  set wbk to open workbook workbook file name (POSIX file "/abs/path/form.xlsx")
  delay 3
  save wbk                                 -- ★ open が返した参照 (= active workbook は -1728 / workbook 1 は user の book を指しうる)
  delay 2
  close wbk saving no
end tell
```

⚠️ **open が返した参照で save / close する** (= `active workbook` は app 起動直後で `-1728 active workbook を取り出すことはできません` で fail、 詳細 [`excel-osascript-cell-write`](#excel-osascript-cell-write) の `-1728 active workbook` anti-pattern。 `workbook 1` は起動中の Excel に user の book があるとそちらを指しうる = [`office-app-reset-guard`](#office-app-reset-guard))。

副次効果として **drawing 構造も同時に re-emit される**ことが観察されている (= [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) の事後救済と同じ経路、 sample size 限定の正直注記)。 つまり cache 破壊と drawing 破壊は **同じ Excel.app open+save 1-pass で両方救済**できるケースがある。

**納品 xlsx の cache 焼き込み (= deliverable baking、 事故対応でなく納品工程として)**: 雛形の計・合計・差引 cell が formula である様式を openpyxl で fill して**そのまま先方に納品する**場合も同じ機構が効く — fresh 雛形は cache を持たないことが多く openpyxl save も作らないので、 受領側の添付 preview や自分の `data_only` 検算で数値が見えない。 納品前工程: (1) 上記 applescript の open+save を納品 file 全部に回す (= 焼き込み)、 (2) 焼き込み後に `data_only=True` で計・合計・差引 cell を読み**手元の期待値と assert 照合** (= 様式に「申請額 − 月次計」 のような検算 cell があればそれが 0 かも verify)。 受領側が Excel で開けば再計算されるので焼き込み自体は「開かずに読む」 経路のためだが、 (2) の検算が本体の価値 — **数式の実結果を検証せずに納品しない**。 ⚠️ user が Excel で作業中でありうる環境では batch の reset を guard に任せる (= user の文書があれば quit しない、 自分の copy だけを参照で open/close する → [`office-app-reset-guard`](#office-app-reset-guard))。

**回避 A (= 値を書くだけなら)**: [`excel-osascript-cell-write`](#excel-osascript-cell-write) 経由で値を書けば cache も drawing も保護される (= Excel の formula engine が常時走っているので cache が消えない)。 openpyxl 経路は cache + drawing の構造的損失を 2 軸で抱える。

**回避 B (= 体裁は openpyxl でしか触れない場合: 使い捨て temp に当てて原本を触らない)**: **sheet 削除**のような体裁操作は openpyxl が要る (行高と `print_area` は osascript で当てられる = 下記 ⚠️ を先に見る)。 このとき原本を save すると回避 A が使えず cache 破壊が確定する。 → **原本は read-only のまま、 load したブックを temp path に save し、 temp だけを PDF 化する**:

```python
def build_tmp():
    wb = openpyxl.load_workbook(SRC)          # ★ SRC は最後まで書き換えない
    for n in REMOVE: wb.remove(wb[n])         # 提出しない sheet を落とす
    for r in range(70, 119): wb[SHEET].row_dimensions[r].height = 11
    wb[SHEET].print_area = "$A$1:$AH$118"
    wb.save(TMP)                              # ★ 壊れるのは捨てる temp だけ
```

原本の cache と drawing は無傷のまま残り、 体裁は generate のたびに driver が再現する (= 体裁が code 側に持たれるので、 原本を人が Excel で編集しても壊れない)。 ⚠️ 成立条件 = **残す sheet 内の数式が削除 sheet を参照していない** (= 参照していると `#REF!` 化する)。 temp 側の cache は Excel が PDF 出力時に再計算するので空欄にならない。

⚠️ **`print_area` は `page setup object` に当てる**: `set print area of worksheet … to "$A$1:$AH$118"` は `-10006` で失敗する (実測) が、 `set print area of page setup object of worksheet "<名>" of wbk to "$A$1:$AH$118"` は通る (実測 = その範囲だけが 1 枚の PDF に出た)。 行高 (`set row height of range "5:5" of …`) も osascript で当てられる。 ∴ 印刷範囲・行高・1 枚に収める設定だけなら回避 B に落ちず、 **保存しない写しに当てて PDF だけを取る** = 原本の cache も drawing も触らない。 道具 = [`scripts/formcase/excel.py`](../scripts/formcase/excel.py) の `export_pdfs([(xlsx, pdf, ops_lines(sheet, [("hide_sheet", "<他の sheet>"), ("print_area", "A54:N75"), ("one_page",)]))])` (写しと後始末まで持つ。 案件の仕組みを使わない様式でも、 この 1 呼び出しだけを借りられる)。

origin: 2026-06 連続発生した「openpyxl save 後に gen-pdf で空欄/`#REF!` が出る」 事故。 cell value 一致検証では検出できず、 sentinel guard pattern + PDF visual confirm で気づく。 [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) の sibling (= 両方 openpyxl save の構造的損失、 drawing は `xl/drawings/` part、 cache は cell の cached value)。

### <a id="xlsx-image-insert-excel-paste"></a>計算式を持つ xlsx への画像挿入は Excel 経由 (= openpyxl add_image は cache 復元と両立しない)

⚠️ **2026-09-02 訂正 — 旧題は「Excel clipboard paste **一択**」 だった**: 2026-07-02 時点では `make new picture` が -2710 で不成立と記録したが、 **2026-07-27 に `tell worksheet … set r to range "…" / make new picture at it with properties {file name: …}` の形で成立を実測**し [`affix-image-xlsx.py`](../scripts/affix-image-xlsx.py) として script 化した ([`xlsx-image-via-excel`](#xlsx-image-via-excel) が現行の正本)。 ∴ **経路は 2 つ** = ① `make new picture at it` (= 推奨、 script 済) ② clipboard paste (= ①が通らない環境の fallback)。 なお印影のように**色を保つ必要がある画像は xlsx でなく PDF 化後に overlay** する ([`seal-color-pdf-overlay`](#seal-color-pdf-overlay))。

様式の「図の貼付」 欄等に画像を入れる task。 **openpyxl `add_image` は使うな** — 板挟みが実測されている:

1. openpyxl `add_image` + save → 画像は入るが **formula cache が消える** ([`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache))
2. cache 復元のため Excel open+save → 今度は **openpyxl が挿入した画像が消える** (= Excel が open 時に openpyxl 由来 drawing part を silent drop して保存。 check-xlsx-integrity pass の file でも起きる)
3. 1 に戻る (= 堂々巡り)

**正解経路 = Excel 自身に貼らせる** (cache・rich text・既存 drawing すべて無傷):

```applescript
set the clipboard to (read (POSIX file "/abs/path/figure.png") as «class PNGf»)
tell application "Microsoft Excel"      -- app の activate はしない (#office-app-reset-guard)
  set wbk to open workbook workbook file name (POSIX file "/abs/path/form.xlsx")
  delay 3
  set ws to worksheet "対象シート名" of wbk
  activate object ws                     -- sheet の選択 (paste 先の指定に要る、 app は前面に出さない)
  paste worksheet ws destination range "B21" of ws   -- ★ TCC 権限不要の Excel ネイティブ paste
  delay 2
  save wbk
  delay 2
  close wbk saving no
end tell
```

⚠️ 上の `activate object ws` が app を前面に出すかは未実測 (= 経路 ① の [`affix-image-xlsx.py`](../scripts/affix-image-xlsx.py) は前面に出ないことを実測済なので、 そちらを先に使う)。

- **表示サイズは PNG の DPI metadata で制御**する: 貼り付け時のサイズ指定 API が無いので、 生成側 (matplotlib 等) で `dpi=200` 等を焼き込む → Excel が DPI を尊重して縮小表示 (例: 1342×840px @200dpi → 483×302pt ≈ 644×403px 表示)。 貼り付け先の空き寸法 (行高合計 × 列幅合計) を先に測ってから DPI を逆算する。
- 検証: `unzip -l form.xlsx | grep media` (画像存在) + anchor/サイズは `xl/drawings/drawing1.xml` の `<xdr:from>`/`ext cx cy` (EMU、 ÷9525=px) + cache sentinel + (rich text があれば) runs assert。
- ⚠️ **2026-07-02 に「不成立」 と記録した経路** (= 2026-09-02 訂正): `make new picture ... with properties {file name:...}` を worksheet 直下で叩くと **-2710** (class 作成不可) になったが、 **range を取ってから `make new picture at it …` とすると通る** (2026-07-27 実測、 [`xlsx-image-via-excel`](#xlsx-image-via-excel))。 ∴ 「AppleScript では画像を作れない」 ではなく **anchor の取り方の問題**だった / System Events `keystroke "v"` = **TCC 1002** (osascript にキー送信権限なし、 権限付与すれば通るが不要) / `save as ws file format PDF file format` = **-1712** AppleEvent timeout (PDF export も AppleScript 経由は不安定)。
- LibreOffice `soffice` 変換 PDF で図がページ分割されて見えても、 それは**変換器が印刷スケールを無視する現象** — xlsx 内の図は 1 枚。 実機確認は Excel で開く。

origin: 研究費様式の「図の貼付」 欄対応。 openpyxl↔Excel の堂々巡りを 1 往復実測した後、 clipboard paste 経路で画像・cache・下線 (rich text) 全部無傷を機械検証 17 項で確認。

### <a id="excel-osascript-cell-write"></a>Excel osascript で cell 値を書く堅牢パターン (= drawing 保護 + -609 回避)

[`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) の回避 1 (= drawing を壊さず値だけ変える) や、 fill 後の微修正を Excel 経由でやる時の osascript の組み立て方。 **起動・reset** は [`office-app-reset-guard`](#office-app-reset-guard) に従い (= 背景起動、 user の文書が無い時だけ quit、 kill しない)、 その上で **osascript 本体**を以下で組む (下の `/abs/path/form.xlsx` は staged copy の path = `on run argv` で受けて `office-stage-run.sh` で走らせる、 [`office-inplace-guard`](#office-inplace-guard)):

```applescript
-- shell 側で先に: G=…/scripts/lib/office-app-guard.sh; bash "$G" reset excel; bash "$G" launch excel  (= 背景起動 + 応答待ち)
set lf to (ASCII character 10)
tell application "Microsoft Excel"     -- activate しない (背景のまま)
  set wbk to open workbook workbook file name (POSIX file "/abs/path/form.xlsx")
  delay 3                              -- workbook open を待つ
  set value of range "S13" of worksheet 1 of wbk to "..."    -- ★ worksheet は index 指定
  set ws2 to worksheet 2 of wbk
  set value of range "I10" of ws2 to ("行1" & lf & "行2")     -- ★ 改行は (ASCII character 10)
  save wbk
  delay 2
  close wbk saving no                  -- ★ save 済なので saving no (二重保存しない)
end tell
```
```bash
# ★ quit は別 osascript に分離 (同一 tell 内の close saving yes + quit は -609 を誘発)。
#   直接 quit を撃たず guard で = 自分が起動し user の文書が無い時だけ quit (#office-app-reset-guard)
bash "$G" release excel 1     # 1 = 上の launch が launched=1 を返した時
```

**4 つの勘所** (= いずれも欠くと「接続が無効です **(-609)**」 で値が書かれず沈黙失敗する、 2026-06-05 RCA):
1. **worksheet は index** (`worksheet 1` / `worksheet 2`) で指定 — シート名に全角括弧・末尾スペースがあると名前解決が不安定 (= **openpyxl とは逆**: openpyxl は名前が安全で数値 index が罠 〔[`sheet-by-name-not-index`](#sheet-by-name-not-index)〕、 Excel osascript は名前が不安定なので index を使う)。 ⚠️ ただし index は順序依存なので、 **`worksheet N` が目的シートか dump (= [`form-dump-first`](#form-dump-first)、 sheet_state 付き) で確認してから**指定する (= 「index で参考シート混入」 罠は Excel osascript でも起きる)。
2. **起動待ちを厚く** — 起動は guard の `launch` (= 文書一覧に答えるまで待つ) + `open` 後 `delay 3` (cold start 直後は特に)。
3. **`close ... saving no`** — `save wbk` の後に `saving yes` を重ねない (二重保存)。
4. **`quit` は別 osascript** — 同一 `tell` ブロックに `close saving yes` + `quit` (+ `return`) を詰めると接続が落ちる。 quit 自体は guard 経由 ([`office-app-reset-guard`](#office-app-reset-guard))。

⚠️ delay/quit/cold-start の非同期対策は **AppleScript で Office app を automation する一般則** (= -609「接続無効」 は quit 後も AppleScript が reference を clear せず vanishing app にコマンドが届く / app 未 ready で起き、 **any app に共通**)。 Word docx→PDF も同根の gotcha ([`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の cold-start / quit)。

⚠️ **merged cell の値を消すときは `clear contents of range "H50:AD50"` (= merged 全域 + `of`)** — 単セル指定 `clear contents range "H50"` は **merged cell に対して silent no-op** (エラーも出ず値が残る)。 「消したつもり」 のまま PDF 生成まで通ってしまうので、 clear 後に **openpyxl readback で None を assert** するのが必須 gate (= 実発生: 差し戻し対応で消したはずの記載が readback 検証で発覚、 検証しなければ再提出書類に旧記載が残っていた)。 `set value of range … to ""` も同様に merged では全域指定が安全。

⚠️ **merged cell の font size を osascript で変える正しい構文** (= 長い氏名/所属が結合セルで両端切れた時の根本対処): `set font size of font object of range "G13" of ws to 9` (= **property 名は `font size`**)。 よくある誤り = `set size of font object of …` → **`-1728` (object not found)** で沈黙失敗する (= `size` という property は font object に無い)。 setup によっては `-10006` (errAEPrivilegeError) が返ることもあり、 その時は各操作を `try` で囲んで続行。 ⚠️ **font が効かない時の fallback を `shrink_to_fit=True` にしてはいけない** — **shrink_to_fit は結合セルでは no-op** (Excel 制約) で、 立てても何も縮まず「直したつもり」 で clip が残る (= 謝金様式の所属見切れ事故の温床)。 結合セルの文字溢れは **font size を下げる** のが唯一効く手。 詳細・検出・検証は [`merged-cell-text-clipping`](#merged-cell-text-clipping)。 origin: 謝金様式の fill 後微修正 + G13 所属見切れ RCA。

⚠️ **正しい AppleScript property 名が不明なときの特定法** (= 上記 `font size` を当てた手順): Excel の scripting 定義は `sdef "/Applications/Microsoft Excel.app"` で引けるが **Xcode が要る** (Command Line Tools のみだと `xcode-select: error … requires Xcode` で空振り)。 → 候補構文を **`try` ブロックで順に試し、 効いたものだけ flag を立てて最後に save する probe applescript** を 1 本書けば **1 起動で特定**できる (= 構文を当て推量で叩いて Excel を毎回 cold-start するより速い + [`excel-osascript-cell-write`](#excel-osascript-cell-write) の crash リスクも減る)。 2026-06-16 に `size of font object` (誤、 -1728) → `font size of font object` (正) を probe で 1 発特定。

⚠️ **cell 内の部分文字列だけ書式を変える (= rich text 部分下線を Excel osascript で)**: `characters a thru b of range "X" of ws` は **文字範囲 [a..b] ではなく VBA `Characters(Start, Length)` へのマッピングで、 実測挙動は (start=a, length≈max(a,b))** — 「12 thru 19」 で 12 文字目から **19 文字分**に書式が付く (2026-07-02 に 2 パターン実測)。 狙った範囲を直接指定するのは困難なので、 **引き算方式**が確実: ① cell 全体に `set underline of font object of range … to underline style single` → ② 前部 `characters 1 thru <n_before>` を `underline style none` (= start=1 なら length 指定が素直に効く) → ③ 後部 `characters <start_after> thru 300` を `none` (= 末尾超過は clamp される)。 検証は openpyxl `rich_text=True` readback で runs を assert ([`xlsx-rich-text-underline`](#xlsx-rich-text-underline))。 この経路が要るのは **図 (画像) が入った xlsx の cell 編集** — openpyxl save は既存画像を消すので ([`xlsx-image-insert-excel-paste`](#xlsx-image-insert-excel-paste))、 画像入り file の後編集はすべて Excel osascript 経由になる。

⚠️ **`-1728 active workbook を取り出すことはできません` anti-pattern (= workbook 参照の選び方)**: `tell application "Microsoft Excel" to set theBook to active workbook` は **app 起動直後 / open 完了前の context では `-1728` (object not found) で fail** する。 `active workbook` は app 内部で「ユーザー focus が当たった workbook」 の意味のため、 automation context (= バックグラウンドで起動 + open 直後 + ユーザー操作なし) では undefined になりうる。 `delay` で待っても解消しない。 → **代替 = `open workbook` が返す参照** (= 起動直後でも安定。 2026-09-15 訂正: 旧代替の `workbook 1` は、 起動中の Excel に user の book があるとそちらを指しうる = 保存・close が user の book に当たる、 [`office-app-reset-guard`](#office-app-reset-guard)):

```applescript
-- ❌ anti-pattern (= 起動直後の active workbook = -1728)
tell application "Microsoft Excel"
  open POSIX file "/abs/path/form.xlsx"
  set theBook to active workbook                  -- -1728 で fail
end tell

-- ❌ workbook 1 (= user の book が開いていればそちらを指しうる)

-- ✅ open workbook が返す参照 (= automation context で安定、 自分の book だけに当たる)
tell application "Microsoft Excel"                 -- activate しない
  set wbk to open workbook workbook file name (POSIX file "/abs/path/form.xlsx")
  delay 3
  save wbk
  close wbk saving no
end tell
```

⚠️ 名称が紛らわしいが本節既出の **`font size of font object` 関連の `-1728`** (= property 名 `size` 誤り → `font size`) とは **異なる発火経路** で、 同じ error code が両方で出る。 区別: (a) `font size of font object` 関連の操作中なら property 名問題、 (b) `workbook` / `active workbook` 関連なら本 anti-pattern。 origin: 2026-06-23 cell 編集 + cache 復元 1-pass applescript で `active workbook` 参照が起動直後 fail → `workbook 1` 書き換えで復旧。

⚠️ **`-1712` (AppleEvent timeout) は「Excel が固まっている」 signal**: 同一 session で Excel 操作 (= PDF export / cell write) を連続させると、 既存 instance が応答不能になり次の osascript が -1712 で落ちることがある。 復旧 = **`office-app-guard.sh state excel` → `clear` なら `reset` → 再実行 / user の文書があれば user に終了を頼む** (= -609 と同じ reset で直る。 2026-09-15 から killall はしない = [`office-app-reset-guard`](#office-app-reset-guard))。 origin: 2026-06-11 雛形 PDF 化を 1 日に複数回実行した session。

⚠️ **多 round は -1712 で済まず Excel 本体を CRASH させる → 「単発記入」 を第一原則に** (2026-06-16 RCA): 同 session で open/save/close/quit を **5 cycle 以上**重ねると Excel が落ちて「作業内容を回復します」 dialog が出る (= cell 記入 + 日付 serial 修正 + 書式修正 + PDF 書出 を別々に叩いた)。 → **補正を最初の 1 pass の applescript に織り込み、 修正の往復をゼロにする**: cell を書いてから「serial 化してた / 書式が冗長」 と気づいて再 open するのでなく、 **最初から** [`excel-write-string-autoconvert`](#excel-write-string-autoconvert) の apostrophe prefix / `number format "@"` を入れておく (= 1 回の `open → set 全部 → save → close` で完結)。 round が避けられない時だけ各 op 前に guard の reset ([`office-app-reset-guard`](#office-app-reset-guard))。 ⚠️ crash しても **save 済 ∧ commit 済の disk file は無傷** (= git が安全網)。 Excel の「ドキュメントの回復」 pane が出ても **回復版を保存せず破棄** (disk の検証済 file が正、 回復版で上書きさせない)。

⚠️ **harness の Bash tool は foreground の bare `sleep` を block する** (= 「`quit …; sleep 6`」 を Bash に直書きすると止まる)。 → reset の待ちは (a) **`office-app-guard.sh reset` / `xlsx-to-pdf.sh` 等 script の内部の待ちに任せて script ごと呼ぶ**、 (b) **applescript 内の `delay`** で待つ、 (c) 長い処理は `run_in_background` で逃がす、 のいずれか。 bare `sleep` 直打ちに依存した reset 手順は harness 上で機能しない。

⚠️ **遅いマシンでは cold-start の `open` だけで 90-120 秒を超える** (= thermal throttle 中の旧 Intel 機で実測): osascript client を短い timeout で回すと「ハング」 に見えるが、 実体はまだ launch 中。 対処 3 点: (a) **client 側 timeout は 300 秒以上**で呼ぶ、 (b) **client を kill しても Excel 側の open は止まらない** — Excel は後から open を完了して workbook を保持し続けるので、 リトライ前に `timeout 10 osascript -e 'tell application "Microsoft Excel" to get name of every workbook'` の **応答 probe** で状態を見る (= 応答すれば ready、 timeout すれば modal dialog か launch 中。 未起動の Excel を起こさない版 = `office-app-guard.sh state excel` が `unknown` か)、 (c) 既に開いた workbook への 2 度目の script は数秒で終わる (= 高くつくのは初回 open のみ)。 origin: マクロ入り様式 xlsm fill (90s timeout で kill → 実は launch 遅延、 再実行 1 発成功)。

**検証**: 書き込み後は openpyxl で読み直して値を assert する (= osascript は失敗しても exit 0 で沈黙しがち)。 ⚠️ ただし **merged cell の値は fitz / openpyxl の text 抽出では取れないことがある** (= 結合範囲の左上以外は空に見える / PDF の text 抽出も同様) → 抽出の空振りを「書けていない」 と即断せず、 [`pdf-visual-confirm`](#pdf-visual-confirm) の PDF **画像**で最終確認する。

origin: 学外者用様式 (= 複数シート + 数式参照 + textbox 標題) の cell 値修正。 killall 直後の 1 osascript (activate→open→set→save→close saving yes→quit) が -609 で全 cell 未書き込み → 上記 4 点で復旧。

### <a id="excel-merged-cell-write-anchor"></a>merged cell への AppleScript `set value` は非 anchor だと silent no-op — 書く前に merge 構造を読む

Excel AppleScript で `set value of range "AF13"` のように **merged range の非 anchor セル** (= 結合範囲の左上以外) を指定すると、 **エラーも出ず値も入らない** (VBA の「anchor に書かれる」 挙動とは違う)。 osascript は exit 0 で完走するので、 書けたつもりで進むと後段で「値が無い」 として発覚する。

- **書く前に merge 構造を dump する**: `openpyxl load_workbook(f)[sheet].merged_cells.ranges` を出力し、 **anchor (= 各 range の左上) に対してだけ** set value を発行する。
- 行政様式は**列ごとに merge 単位が違う**ことがある (= 実例: 日時列 = 3 行結合 × 12、 別の列 = 6 行結合 × 6、 さらに最初の block だけ 3+3 分割)。 「同じ行間隔で繰り返し」 と仮定して等差で書くと、 半分が silent no-op になる。
- 書き込み後の openpyxl 読み戻し assert ([`excel-osascript-cell-write`](#excel-osascript-cell-write) の検証項) はこの罠も一緒に catch する — 必ず回す。

origin: 出張日程表 (滞在日数列 = 6 行 merge) への日別値書き込みで、 3 行間隔で発行した set value の半分が silent 消失 → merge dump で構造判明 → anchor 行のみに再発行で解決。

### <a id="excel-merged-border-anchor-seed"></a>merged cell の罫線は anchor セルの style が「種」 — 物理セルだけ消しても Excel save で復活する

xlsx の罫線を機械で消す/変える時の 3 段の罠:

1. **AppleScript の border 書き込みは効かない辺がある** (実測: `set line style of (get border of range … which border edge bottom) to line style none` が silent no-op、 同じ構文で edge top は効いた)。 罫線操作は openpyxl の方が確実。
2. openpyxl で **表示上の境界セル** (= merge 範囲の最終行の bottom 等) の border を消しても、 **merge の anchor セルが同じ辺の style を保持していると、 次に Excel が open+save した時に anchor から再伝播して復活する**。 消す時は 「**物理境界セル + anchor セルの両方**」 を kill する。 どこに style が残っているかは推測せず、 **対象 style (例: `'hair'`) の全所在 map** (全行 × 全列 × 4 辺の走査) を出して潰す。
3. openpyxl で border を触ると formula cache が消える ([`openpyxl-clears-formula-cache`](#openpyxl-clears-formula-cache)) → **Excel open+save で cache 復元**が必要 → その save が (2) の再伝播を起こす、 という循環がある。 手順は 「openpyxl で種ごと全部消す → Excel open+save → **再度 style 走査で残存ゼロを assert** → PDF render を PNG 化して**目視**」。 1 周で確定せず、 走査 → 消去 → save → 再走査のループで収束させる。
   - ⚠️ 走査範囲は **print_area 全域** (= 途中の行で打ち切ると表の最終 block を見落とす。 実例: r45 で打ち切って r46-51 の 2 block の placeholder と罫線を見落とし、 PNG 目視で発覚)。

origin: 出張日程表の hair 点線仕切り除去。 AppleScript no-op → openpyxl 物理セルのみ → Excel save で復活 → anchor 種の発見 → 全所在 map + ループで収束、 の 4 段を実測。

### <a id="excel-write-string-autoconvert"></a>Excel 経由 write は文字列を auto-convert する (= 日付文字列が serial 数字で印字される)

**症状**: osascript で `set value of range "D12" ... to "2026年6月25日"` と**文字列**を書いたのに、 読み戻すと cell 値が date (= serial `46198`) になっている。 cell の表示形式が `General` のままだと **PDF / 印刷に「46198」 という生の serial 数字が印字**される (= 様式の作業日欄が数字の羅列になる事故)。 同様に `"1/2"` → 日付、 先頭 0 付き番号 → 数値、 等。

**原因**: Excel は UI 入力と同じ parser を `set value` にも適用する (= 文字列が日付・数値に見えれば**型ごと変換**)。 **openpyxl は literal 文字列をそのまま書くので、 この罠は Excel (osascript) 経由 write 固有** (= [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) 回避 1 を選んだ時に新たに踏む罠、 という関係)。

**対処**: 日付・数値に見える文字列は **apostrophe prefix** で書く (= Excel の text 強制入力と同じ): `set value of range "D12" of ws to "'2026年6月25日"`。 cell 値は apostrophe 抜きの text になる。

**検証**: 書き込み後 openpyxl で read-back し、 **値の型** (= str か datetime/число か) と `cell.number_format` を確認する。 `datetime` + `'General'` の組合せ = serial 印字事故の前兆。 auto-convert された日付が「たまたま日付書式で表示される」 場合もあるが、 様式の前例が文字列なら文字列で揃える (= 事務側の見た目互換)。

origin: 実測 (様式の fill)。 作業日 cell に書いた和文日付が serial 46198 (General) になり、 PDF 目視前の read-back 検証で捕捉 → apostrophe prefix で復旧。

⚠️ **追加 case 1 — `=TODAY()` 等 date 書式の cell を date 値で上書きすると「冗長書式」 を継承する** (2026-06-16): 申請日 cell が template で `=TODAY()` (date 書式付き) のとき、 そこに `"2026/6/16"` を書くと値が date になり、 cell の date 書式で「火曜日, 6/月 16, 2026」 のように冗長表示される (= General の serial 化とは別症状)。 → **apostrophe prefix の text** (`"'2026年6月16日"`) で上書きしてクリーンな固定文字列にする (= 申請日は提出時点の固定日なので `=TODAY()` の動的値より固定 text が正しい)。

⚠️ **追加 case 2 — `number format "@"` (text 書式化) は merged / 特定 cell で `-50` を返す** (2026-06-16): `set number format of range … to "@"` は普通 cell では効くが、 結合 cell 等では -50 (パラメータエラー) で失敗することがある。 → **apostrophe prefix が cell 種別に依らない universal な text 強制法** (= 書式変更を要さず値だけで text 化)。 `@` 書式に依存せず apostrophe を第一手にすると通る。 ⚠️ ただし「日付に見えない普通の文字列を text にしたい」 だけなら apostrophe 不要 (= auto-convert は日付・数値に見える文字列のみ)。

### <a id="excel-pdf-bottom-border-drop"></a>⚠️ Excel→PDF はフォーム最下部の結合セル下罫線を落とす (= 承認欄ボックス等が下に開く)

**症状**: Excel→PDF (印刷/書き出し) で、 フォーム**最下部にある結合セルの下罫線** (= 承認欄/印影欄ボックスの底辺の閉じ線) が描画されず、 ボックスが下に開いて見える。 罫線は xlsx に**定義済** (openpyxl の `cell.border.bottom.style` read-back で `'thin'` が返る) なのに、 出力 PDF だけで消える。 日本の行政・学術様式は全項目を枠で囲う文化なので、 承認欄が閉じていないと目立つ (= 2026-06-16 user 指摘「日本の糞エクセル文化ではすべてを枠で囲いがち」)。

**原因**: Excel は出力時にシート最下部の (特に結合セルの) 下罫線を落とす癖がある。 結合セル (例 `AC48:AG51` / `AH49:AJ51`) の bottom は最下行 (row 51) にあり、 その下が trailing empty row だと描画されない。 ⚠️ **`print_area` を下に伸ばしても直らない** (= 単純な「印刷境界での border drop」 ではない、 2026-06-16 に print_area row51→54 拡張で未改善を実証済)。

**検証の罠**: 「全幅の横罫線を pixel scan」 では **box 下罫線が部分幅 (承認欄の列幅のみ) なので検出できず**、 「下は白＝余白」 と誤判定する (= 2026-06-16 に実際にこれで user の正しい指摘を 1 度 dismiss した)。 → (a) PDF を**実画像で目視**、 or (b) `page.get_drawings()` で box 縦線群の bottom y に左右を繋ぐ水平線セグメントが在るか確認 (無ければ開いている)。

**原則 (= user 確立 2026-06-16「枠の下線が無くて開いている事は有り得ない」)**: 日本の行政・学術様式は全項目を枠で囲う文化なので、 **枠が「下罫線無しで開いている」 状態は設計上あり得ず、 必ず出力欠落**。 = 開いた枠を見つけたら「設計かも」 と迷わず**全て閉じる**。

**対処 (= システム、 確実)**: 一回限りの座標手描きでなく [`scripts/close-pdf-form-boxes.py`](../scripts/close-pdf-form-boxes.py) を **xlsx→PDF pipeline の最後に固定で挟む**:

```
xlsx → PDF (xlsx-to-pdf.sh) → fitz で p1 抽出 → close-pdf-form-boxes.py  ← この最後の 1 段で全枠を閉じる
```
PDF のベクター線だけで「**3 辺あって 1 辺欠けた矩形 (= 開いた枠)**」 を**全て**検出して欠けた辺を draw する (= xlsx 不要・engine 非依存、 **fill-in 下線〔縦線対を持たない単独の水平線〕 は枠でないので触れない = 設計を壊さない**、 冪等、 `--dry-run`/`--selftest` 内蔵)。 ⚠️ 検証は必ず **PDF→PNG 実画像で目視** (= 全幅 pixel scan は部分幅の box 罫線を拾えず「白=余白」 と誤判定する)。 内部実装の中核は下記 (= script の検出ロジック):

```python
import fitz
d=fitz.open(pdf); pg=d[0]; W,H=pg.rect.width,pg.rect.height
verts=[]
for dr in pg.get_drawings():
    for it in dr['items']:
        if it[0]=='l':
            x0,y0,x1,y1=it[1].x,it[1].y,it[2].x,it[2].y
            if abs(x0-x1)<1.5 and x0>0.6*W and max(y0,y1)>0.88*H: verts.append((x0,max(y0,y1)))
xs=[v[0] for v in verts]; ybot=max(v[1] for v in verts)
sh=pg.new_shape(); sh.draw_line(fitz.Point(min(xs),ybot), fitz.Point(max(xs),ybot))
sh.finish(color=(0,0,0), width=0.75); sh.commit(); d.save(pdf+'.t')  # → os.replace
```
Excel 側で結合セル border を再設定する手もあるが merged-cell border は描画が不安定なので、 出力 PDF への線描が確実。 ⚠️ ただし**生成物 PDF への後描画なので、 再生成したら再度引く必要**がある (= pipeline の最後に挟む)。

origin: 実測 — 様式の承認欄ボックス (`AC48:AG51`/`AH49:AJ51`) 下罫線が複数件とも未描画 → user 指摘 → 当初 1 箇所を座標手描きで閉じたが、 user「他も全部チェックする system を作れ」 で [`scripts/close-pdf-form-boxes.py`](../scripts/close-pdf-form-boxes.py) に格上げ (= 全枠を検査して閉じる、 selftest 付)。

### <a id="excel-form-control-render"></a>⚠️ Excel の form control (checkbox) は立体の箱なら枠の大きさの raster 画像、 平らな箱なら vector で刷られる — 辺の欠け・箱の縦ズレ・読めない ✓ の 3 つの罠

**前提**: 様式の checkbox が Excel の form control (VML + `xl/ctrlProps/*`) のとき、 Excel が PDF に描く箱は control の見た目で 2 通りある (実測):
- **立体の箱** (ctrlProp に `noThreeD` が無い = 既定): 箱を 1 個ずつ**画像** (PNG + SMask、 余白は透明) として描く = 素刷りと出力で画像の数を比べれば箱の消失が見える。 画像の大きさは control の**枠** (pt) で決まり、 箱の描画はその中で行われる。 下の罠 1・2 はこちらだけ。
- **平らな箱** (`noThreeD="1"`、 2026-09-28 実測): 画像を使わず **vector** で描く = 白の塗りの矩形 + 黒の細い枠 (0.68pt) の正方形 (8.2pt 角)、 control 自身の ✓ は箱の内側の短い線 2 本。 画像の数には現れない (= 画像の数の比較では箱の消失が見えない。 箱の検出器は細い枠の小さな正方形を別に拾う = [`scripts/check-form-static-text.py`](../scripts/check-form-static-text.py) `_vector_boxes`)。

どちらも xlsx の値・数式・cell の検査には出ず、 出力の PDF か紙でしか見えない:

1. **枠が箱より小さいと辺が切れる**: 枠の幅が 16pt 以下だと右辺が欠け、 17pt 以上で 4 辺が出る (実測。 雛形の control の枠は様式の作者が手で置くので箱ごとに差がある)。 素刷り (雛形を道具を通さず Excel で刷った PDF) にも同じ欠けが出れば雛形自身の欠陥。 直し = 刷る前に staged copy の枠を 18pt まで広げる (`formcase` の Excel 経路は `control_frame_min` op で自動)。
2. **枠の高さを足すと箱が下がる**: Excel は枠の中で箱を**縦に中央**に描くので、 高さを +4pt 足すと箱が +1.4pt 下がり、 隣の行の点線に跨った (実測)。 箱は左寄せなので**幅だけ**広げる (左端の移動 0.00pt)。 検出 = 画像の置き場だけでなく、 置き場から見た箱の上端・左端の offset を素刷りと比べる ([`scripts/check-form-static-text.py`](../scripts/check-form-static-text.py) `--blank` の `box_shifts`、 0.5pt 超で止める。 行が伸びて箱ごと下がるのは label の写像で正常と読む)。
3. **control 自身の ✓ は紙で読めない** (立体の箱も平らな箱も): 箱の値を on にしても、 立体の箱の ✓ は画像の中の数 px の灰色、 平らな箱の ✓ は箱の内側の短い細線 2 本 (約 2.8pt) = どちらも紙では約 1 mm の点で、 画面の確認では見えてしまう (実測)。 → 印の入った箱の外枠の内側を白で塗り、 太い黒の ✓ を PDF の **vector** で重ねる (`check-form-static-text.py --mark-checked`、 平らな箱にも同じ ✓)。 描き方の規則: ✓ は開いた折れ線 2 本 (PyMuPDF `Shape.finish` の既定 `closePath=True` で閉じると三角になる。 黒の面積比の検査は形を見ないので通る = 実測) / 画像の箱に重ねるのは辺が 3 本以上の画像だけ (印影のように辺が無く内側が濃い画像に描かない = 実測で印影の内側を白で塗った) / 「紙で読める印」 の物差し = 箱の内側を render した黒の面積比 ≥ 0.10 (印なし 0.00 / 立体の箱の control 自身の ✓ 0.01 / 平らな箱の control 自身の ✓ 0.07 / 重ねた ✓ 0.26〜0.44)。

**画像を読む側の 2 つの罠** (検出器を書くとき。 平らな箱は画像でないので、 検出器は画像と vector の両方を箱として数える = 片方だけだと平らな箱は「無い」 と読まれ、 印の数の照合がいつも 0 で通る): (a) `page.get_images()` は同じ bitmap を 1 つに畳む = 箱は同じ画像の複数配置なので**配置は `page.get_image_rects()` で数える**。 (b) 箱の画像は SMask で余白が透明 = alpha を落として読むと余白が黒に見え、 印の無い箱まで 4 辺つきの「箱」 に見える。 SMask を合成した pixmap で読み、 透明を紙 (白) として扱う (合成 fixture で透明を 0 で保存すると同じ罠を自分で作る)。 (c) **箱の raster の細かさは機械で違う**: 1 px/pt で描く Excel もあれば、 約 5.6 px/pt で描き、 見える範囲の端の 1 列に薄い灰色の縁 (anti-alias) を付ける Excel もある (実測)。 「見える範囲の端からすぐ濃い帯が始まる」 と決めて辺を探すと、 縁で上・下・左の辺を見失い、 外枠の線を箱の内側の印に数えて、 **空の箱まで全部「印あり」** になる (= 印の数の照合が「選んだ数より多い」 で止まる)。 帯の外に 1 px の縁を許して辺を探す (`check-form-static-text.py` `FRINGE_PX`)。 別の機で初めて様式を build するときは、 箱の行の数字だけでなく箱の crop を見る。

**検証の罠**: 重ねた印は数値の検査 (面積比・辺の数) が通っても**形**までは保証しない = 紙の大きさの render と高い倍率の crop で形を見る (実測: 3 倍・8 倍の crop を ☑ と読み違えた三角が、 別の目の検収で見つかった)。 selftest には PDF の path 命令の本数 (折れ線 2 本) を数える形で入れる。

origin: 様式の checkbox が Excel の form control で、 Excel の経路で箱が紙に戻った後に 3 つとも順に出た (実測)。 pipeline 側の宣言・fill・照合の段 = [`form-case-pipeline.md#fidelity`](form-case-pipeline.md#fidelity) §14.2「form control の箱」。

### <a id="numeric-string-becomes-number"></a>ID 的な数字列は書式を text に固定してから書く (= Excel が数値化して機械照合が落ちる)

**症状**: 課題番号・整理番号・学籍番号・電話番号のような **「数字だが数値ではない」 値**を Excel osascript で書き込むと、 Excel が**数値として解釈**してセルに入る。 見た目は同じでも、 後段で `openpyxl` が読むと `12345678`  (int) であって `'12345678'` (str) ではないため、 **spec の文字列比較 gate が FAIL する** (= 実測: 様式の課題番号で発生、 「'12345678' でなければならない (現在 12345678)」 という一見わけの分からない失敗表示になる)。

**対処**: **値を書く前に number format を `"@"` (= 文字列) に固定する**。

```applescript
set number format of range "V11" of ws to "@"
set value of range "V11" of ws to "12345678"
```

- 日付欄でも同じ対処が要る (= 素で書くと date serial `46198` が印字される。 幅不足で `###` になる系は [`datetime-cell-hash-overflow`](#datetime-cell-hash-overflow))。 ∴ **「数字に見えるが計算しない値」 は全部この扱い**。
- 先頭ゼロが落ちる系 (= `007` → `7`) も同じ根。
- ⚠️ apostrophe prefix (`'12345678`) でも文字列化できるが、 **書式固定の方が確実** (= apostrophe は Excel の版と入力経路で扱いが割れる)。

origin: 実測 (様式の課題番号欄)。 fill 自体は成功していたのに機械照合だけが落ち、 原因特定に 1 往復かかった。

### <a id="merged-cell-text-clipping"></a>⚠️ 結合セルの長文 clipping は shrink_to_fit が効かない → font size を下げる

**症状**: 氏名・所属など長い文字列を**結合セル** (例 `G13:M13`) に固定 font で書くと、 セル幅を超えた分が PDF 描画で **両端 clip** (center 配置なら左右、 left 配置なら右) される。 セル値そのものは完全なので値 diff (diff-form-xlsx) や read-back では出ず、 視覚確認も所属行を凝視しないと気づかない。 謝金様式で長い研究機関名 (= 16 字相当) が中央付近だけ表示され目視で発覚 (= 値は完全)。 短い所属 (= 11 字程度) は収まるので **長い値でだけ顕在化する silent failure**。

**原因 + 効かない対処**: ⚠️ **shrink_to_fit は結合セルでは no-op** (Excel 制約)。 `Alignment(..., shrink_to_fit=True)` を立てても結合セルでは何も縮まない。 font 設定が効かない時の fallback を shrink_to_fit にすると「直したつもり」 で clip が残る (= この罠で 1 度はまった)。

**対処 (= 結合セルで唯一効く = font size を下げる)**:
- osascript (= 標題 drawing を保護したい様式。 [`excel-osascript-cell-write`](#excel-osascript-cell-write) 経由): `set font size of font object of range "G13" of ws to 9` — property 名は **`font size`** (`size` だと `-1728` object-not-found で沈黙失敗)。
- openpyxl (= drawing 無しの form): `from copy import copy; f = copy(c.font); f.size = 9; c.font = f` を**結合範囲の左上 cell** ([`merged-cell-write-topleft`](#merged-cell-write-topleft)) に。 ⚠️ ただし openpyxl save は drawing を消す ([`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings)) ので標題付き様式では osascript 必須。
- <a id="date-format-hash-in-narrow-cell"></a>**日付の欄が `###` になる** (字の切れでなく書式の長さ): 雛形の日付の書式が長い (曜日・月名つきの system long date) と、 同じ書式の欄でも幅の狭い方では `###` になる。 別の欄の日付を引いて刷るなら、 `=TEXT(<元の欄>,"yyyy年m月d日")` の数式で短い形にする = 値の元は 1 か所のまま、 欄の書式に依らない (実測)。 font を下げるより先にこちらを考える。
- size の目安: 収まる近傍値から比例で当てる (例: 11 字 @14pt が収まるなら 16 字相当は 14×11/16 ≈ 9pt) → 検出器 + 視覚で詰める。

**検証 (= 機械 + 視覚、 両方)**: [`scripts/check-form-clipping.py`](../scripts/check-form-clipping.py) `<雛形.xlsx> <記入済.xlsx> <生成.pdf>` が、 雛形 diff で**記入セルだけ**に絞り、 各記入値が PDF 抽出テキストに完全な部分文字列として現れるか機械照合する (= 欠落 ≥3 字を clip 疑いとして flag、 `--selftest` 内蔵)。 同じ script が、 数式で複製された欄の 1 つだけの欠け (同じ値の欄の数 > PDF に完全に出た数)・字が罫線や他の字に掛かるはみ出し (折り返した行が欄の上下へ出ても text 層には全文残る)・`###`・`--min-scale` で page の縮み過ぎも見る。 刷らない sheet / 範囲の値は呼び元が雛形の値に戻して渡す (別 page に偶然出た部分一致の誤検出と、 欄の数え過ぎを防ぐ)。 ⚠️ レンダラによっては clip でも text 層に全文が残るので **[`pdf-visual-confirm`](#pdf-visual-confirm) の視覚確認も必ず併用** (= 検証 3 層は相互代替不可)。

⚠️ **formula fan-out cell の変種 (= 部分文字列の照合だけでは漏れる。 下の (a)(b) を塞ぐには、 記入済 workbook を Excel が保存した形 〔数式の計算済み値つき〕 で渡し、 同じ値の欄の数を数える = check-form-clipping の fan-out 検査)**: 様式は記入 cell を `=IF(請求書!G17="","",請求書!G17)` のような**数式で他 sheet に複製** (fan-out) することが多い。 この fan-out 先 merged cell が wrap 無しだと、 **参照元の文面を長くしたときだけ**そこで右端 truncate が発現する。 検証の穴が 2 重: (a) 数式 cell は雛形と同一なので**雛形 diff に出ない** = check-form-clipping の走査対象にならない、 (b) 記入値の全文は fan-out **元** (や wrap 済みの別 fan-out 先) のページの text 層で hit するので、 **PDF 全体からの部分文字列 search は truncate した 1 箇所を見逃す**。 さらに雛形が承認実績を持っていても、 それは**当時の短い文面で発現しなかった**だけ (= 承認済み template の流用は安全を保証しない)。 **対処**: 参照元の文面を差し替え/延長したら、 `=…!` の grep ([`cross-sheet-formula-chain`](#cross-sheet-formula-chain)) で fan-out 先を列挙 → 各先の wrap_text (+ [`wrap-text-needs-row-height`](#wrap-text-needs-row-height) の行高) を確認 → [`pdf-visual-confirm`](#pdf-visual-confirm) で**該当ページを個別に**目視。 embedded `\n` 入りの文面は wrap_text が立って初めて複数行 render される ([`explicit-newline-break`](#explicit-newline-break))。 origin: (承認済み雛形の流用で用務文面を延長 → 報告書 sheet の fan-out 先だけ truncate、 依頼書・承諾書側は wrap 済みで無事 = 全体 text search では検出不能だった)。

⚠️ <a id="fixed-height-protected-box"></a>**本文を書く大きな記入枠 (折り返しつきの結合セル) は、 縦に切れる**: 行の高さと書式が保護で固定された様式では、 枠を越えた行が下から黙って消える。 値は完全で、 様式の字数の表示も全文を数え、 警告の色も出ない (実測)。 font も行の高さも変えられないので、 直せるのは文の長さだけ = 手引きに「字数の制限は無い」 とあっても、 枠に入る行数が実際の上限になる。 本人が自分で貼る決まりの様式でも、 渡す文を先に様式の**写し**に入れて ([`xlsx-zip-set-cells.py`](../scripts/xlsx-zip-set-cells.py) の `--spec … --recalc-on-load`)、 PDF にし、 `check-form-clipping.py <様式> <写し> <PDF>` を通してから渡す (縦の切れも 1 つの clip として止まる = 切れる長さで止まり、 収まる長さで通るのを実測)。

**再生成 pipeline** (= この系の様式を直したら毎回この順):

```
font 修正 → xlsx-to-pdf.sh → fitz で p1 抽出 → close-pdf-form-boxes.py → check-form-clipping.py + 視覚確認
```

origin: 実測 — 様式の結合セル (G13) で所属が見切れた。 当時の規約が [`clear-yellow-fill-marks`](#clear-yellow-fill-marks) で shrink_to_fit=True を勧めていた (= 結合セルで無効) ため「規約どおりにやると直らない」 状態だった → font 縮小に訂正 + 機械検出器 (check-form-clipping.py) を新設し principles §2「機械層は clipping 捕捉不能」 を更新。

### <a id="xlimage-size-silent-fail"></a>`XLImage.width` / `.height` setter は silent fail する

**症状**: `openpyxl.drawing.image.Image` (= `XLImage`) のインスタンスに `img.width = 600` / `img.height = 400` を代入しても save 後の xlsx には反映されず、 元 PNG のオリジナル解像度がそのまま埋め込まれる。 Excel 側では rendered display で縮小されているように見えるので気づきにくい。

**原因**: `XLImage.width` / `.height` は内部の `PIL.Image` インスタンスの `width` / `height` プロパティを proxy しているが、 PIL 側は **read-only**。代入は silent に no-op になる。

**正しい解法**: PIL で実 resize して別ファイルに保存、 それを embed する。

```python
from PIL import Image as PILImage
from openpyxl.drawing.image import Image as XLImage

src = Path('research-flow.png')
resized = Path('research-flow-embed.png')
target_width_px = 640

pil = PILImage.open(src)
new_size = (target_width_px, int(target_width_px * pil.height / pil.width))
pil.resize(new_size, PILImage.LANCZOS).save(resized)

img = XLImage(str(resized))  # ← resized 版を embed
ws.add_image(img)
```

### <a id="sheet-by-name-not-index"></a>画像挿入は `wb[シート名]` で参照、 `wb.sheetnames[N]` の数値 index は罠

**症状**: 「5 枚目のシート」 という指示を `wb.sheetnames[4]` で取ると、 form template が先頭に参考シート (= 「はじめにご確認ください」 / 「府省共通経費取扱区分表」 等) を持っている場合、 実際は「研究計画調書\_3 枚目」 を指してしまう。 結果として SS が間違ったシートに貼られる。

**正しい解法**: シート名を**直接指定**する。

```python
wb = load_workbook(xlsx_path)
# Bad: ws = wb[wb.sheetnames[4]]   # 5 枚目目的だが index で取ると参考シートを跨ぐと壊れる
# Good:
ws = wb['研究計画調書_5枚目']        # form template の実際のシート名で参照
img = XLImage(ss_path)
img.anchor = 'A1'
ws.add_image(img)
```

事前に `print(wb.sheetnames)` で全シート名を dump して目的のシートを目視で特定する習慣を持つ (= [`dump-cell-structure-first`](#dump-cell-structure-first) 「最初に dump」 原則と同源)。

⚠️ **Excel osascript (AppleScript) は逆向き**: シート名に全角括弧・末尾スペースがあると名前解決が不安定なので `worksheet N` (index) で指定する ([`excel-osascript-cell-write`](#excel-osascript-cell-write))。 = **ツールで安全な指定法が逆** (openpyxl は名前 / Excel osascript は index) なので混同しない。 ただし osascript 側も index の順序依存罠 (= 上記の参考シート混入) は残るので、 dump で `worksheet N` が目的シートか確認する。

### <a id="image-anchor-onecellanchor"></a>画像 anchor は `OneCellAnchor` + `ext` で完全制御

**症状**: `img.anchor = 'A13'` (string) は openpyxl 内部で `OneCellAnchor` に変換されるが、 ext (= 表示サイズ) は画像 metadata に依存して不安定。 また cell の top-left ぴったりに anchor すると上の cell の罫線と接触して**罫線を切る**ように見える。

**正しい解法**:

```python
from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, AnchorMarker
from openpyxl.drawing.xdr import XDRPositiveSize2D

EMU_PER_PX = 9525  # 96 DPI で 1 px = 9525 EMU
OFFSET_PX = 10      # cell の top-left からのオフセット (= 罫線との空き)

img.anchor = OneCellAnchor(
    _from=AnchorMarker(
        col=0, row=12,            # 0-indexed: col 0 = A、row 12 = 1-indexed の 13 行目
        colOff=EMU_PER_PX * OFFSET_PX,
        rowOff=EMU_PER_PX * OFFSET_PX,
    ),
    ext=XDRPositiveSize2D(
        cx=EMU_PER_PX * resized_width_px,
        cy=EMU_PER_PX * resized_height_px,
    ),
)
ws.add_image(img)
```

- `_from.row` / `.col` は **0-indexed** (= openpyxl の cell address 1-indexed と混乱しがち)
- 罫線切り回避には `colOff` / `rowOff` で数 px 内側に配置
- 行高は画像の pt 換算 (`px × 72 / 96`) + offset + padding で確保

### <a id="column-width-units"></a>列幅の単位は Excel "0-glyph" units (= 不直感)

**問題**: `ws.column_dimensions['A'].width` の値 (例: 96.64) は px でも pt でもない。「default フォントで "0" 文字を何個並べられるか」 という独自単位。 Japanese 全角文字の幅推定には換算が必要。

**換算式**:

```python
# col_width = ws.column_dimensions['A'].width  # 例: 96.64
pixel_width = col_width * 7.0                  # Excel column width × 7 px ≈ 実 px 幅
char_px_japanese = font_size * 1.33            # 全角 char 幅 ≈ font_size pt × 1.33
chars_per_line = int(pixel_width / char_px_japanese * safety)  # safety=0.92~0.95
```

96.64 units、 10pt MS Pゴシック → 676 px ÷ 13.3 px/char × 0.92 ≈ **46 chars/line** (全角)。

### <a id="wrap-text-needs-row-height"></a>`wrap_text=True` だけでは Excel は行高 auto-fit しない

**症状**: cell に `Alignment(wrap_text=True)` を set + 長文書き込みしても、 openpyxl で save した xlsx を Excel で開くと行高が小さいまま (= text が切れて 1 行だけ表示)。

**原因**: Excel の auto-fit row height は user 操作 (ホーム → 書式 → 行の高さの自動調整) で発動する機能で、 ファイル open 時に自動実行されない (= openpyxl 経由の save は customHeight=True で固定扱い)。

**正しい解法**: 行高を openpyxl 側で **論理的に計算して explicit set** する。

```python
from openpyxl.styles import Alignment

def fit_cell(ws, addr, content, line_height_pt=12.5, pad_pt=4, safety=0.95):
    """wrap_text を有効化し、 column width から chars/line を auto 算出して行高を set。"""
    cell = ws[addr]
    cell.alignment = Alignment(wrap_text=True, vertical='top',
                                horizontal=cell.alignment.horizontal or 'left')
    if content is None:
        return
    col_letter = cell.column_letter
    col_width = ws.column_dimensions.get(col_letter)
    col_width = (col_width.width if col_width and col_width.width else None) \
        or ws.sheet_format.defaultColWidth or 8.43
    font_size = cell.font.size or 10
    chars_per_line = max(1, int(col_width * 7.0 / (font_size * 1.33) * safety))
    text_lines = str(content).split('\n')
    wrap_lines = sum(max(1, (len(line) + chars_per_line - 1) // chars_per_line)
                     for line in text_lines)
    height = max(20, wrap_lines * line_height_pt + pad_pt)
    ws.row_dimensions[cell.row].height = height
```

経験値:
- `line_height_pt = 12.5` (10 pt フォント × 1.25 line spacing 相当)
- `pad_pt = 4` (= 上下 margin 計 4 pt)
- `safety = 0.95` (= chars/line を保守的に縮めて wrap 安全)

これより generous (line_height=14、 pad=14) にすると cell 下に **余白が貯まる** (user 視覚で「スカスカ」 感)、 tight すぎる (line_height=11、 pad=0) と最終行が clip する。

### <a id="data-validation-not-enforced"></a>Excel data validation の auto-resize は外部信号で発動しない

`ws.data_validations.dataValidation` で読める validation rule (例: `type=whole, formula1=9999999`) は openpyxl で write しても Excel 側の dropdown / 入力制限が発動するかは Excel version 依存。 リスト dropdown (extension 形式) は openpyxl が読めず警告を出す。 **値の正当性は openpyxl 側で別途検証する**。

### <a id="external-link-update-prompt"></a>外部リンク入りの様式を開くと Excel が「リンクを更新しますか」 で止まる — `update links do not update links` で開く

**症状**: AppleScript で様式を開いた直後から、 `set display alerts to …` が `-10006`、 `name of every workbook` が `-1728` で失敗し続ける。 PDF 化も記入も全部止まる。 Excel の窓には「このブックには、安全ではない可能性のある外部ソースへのリンクが 1 つ以上含まれています」 (更新しない / 更新する) が出ている (実測、 配布元の file server 上の文書を OLE で指す表を持つ様式)。

**原因**: xlsx の中に `xl/externalLinks/` (別 file への数式リンク・OLE リンク) か `xl/connections.xml` (外部データの取り込み) がある。 開くたびに Excel が更新の可否を聞き、 この確認は `display alerts = false` では消えない。 出ている間は AppleEvent が通らない。

**解法**: 開く時に更新しないと指定する。 リンク先は手元に無い前提なので常に「しない」 (値は file に入っている最後の値のまま):

```applescript
set wbk to open workbook workbook file name (POSIX file xlsxPath) update links do not update links
```

層1 の formcase (`scripts/formcase/excel.py`)・`xlsx-to-pdf.sh`・`affix-image-xlsx.py` は全部この指定で開く。 新しい様式を取り込んだら、 開く前に `unzip -l <様式>.xlsx | grep -E 'externalLinks|connections'` で外部リンクの有無を見ておく。 止まってしまった時は、 開いているのが自分の作業用コピーだけかを確かめてから ([`office-app-reset-guard`](#office-app-reset-guard)) 確認窓で「更新しない」 を押し、 そのコピーを保存せずに閉じる。

### <a id="xlsx-locked-by-excel"></a>xlsx は Excel に open されている間は openpyxl から save できない

**症状**: `wb.save(path)` が `PermissionError: [Errno 13]` で fail する、 または silently 別 tempfile に書いて消える。

**原因**: Excel が xlsx を編集モードで lock している。

**正しい解法**: 再 fill する前に、 その file を Excel から外す。 **開いているのが誰かで手が変わる** (= user が開いて見ている book を quit で閉じると、 未保存の編集が保存 dialog で止まるか消える、 [`office-app-reset-guard`](#office-app-reset-guard)):

```bash
G=~/Claude/claude-config/scripts/lib/office-app-guard.sh
bash "$G" close-ours excel /path/to/output.xlsx   # 自分 (前回の work-loop) が開いた copy だけ閉じる
bash "$G" has-path excel /path/to/output.xlsx && echo "user が開いている → Excel で閉じてもらってから"
python3 fill_xlsx.py
```

`fill_xlsx.py` を反復実行する work-loop ではこの 3 行を冒頭に置く。 結果を user に見せる `open -a "Microsoft Excel" <file>` は前面に出てよい (= 見せるための操作) が、 次の周回の前に user に閉じてもらう。

### <a id="merged-cell-write-topleft"></a>Merged cells への write は top-left のみ有効

**症状**: 例えば `B7:I7` が merged なのに `ws['D7'] = 'value'` と書いても表示されない (= D7 は merged の途中で、 top-left は B7)。

**正しい解法**: dump で merged 範囲を確認、 必ず **左上 cell** に write:

```python
# B7:I7 merged → 必ず B7 (= top-left) に書く、 D7 や F7 ではない
ws['B7'] = 'my-input-value'
```

`ws.merged_cells.ranges` で全 merged 範囲を列挙できる (上記 [`form-dump-first`](#form-dump-first) `dump_form.py` 参照)。

⚠️ **同じ項目でも sheet ごとに座標が違う — 別 sheet の座標を流用しない**: 同じ様式集の複数 sheet (= 申請 sheet と報告 sheet 等) は同じ項目 (= 担当者欄等) を **別座標**に置くことが多い。 sheet A で確定した座標を sheet B にそのまま流用すると、 B では merged の **非 top-left** を指し、 openpyxl の `MergedCell` は read-only なので write が `AttributeError` か (各操作を try/except で被せていると) 黙って no-op になり、 **値が入らないまま PDF が出る** (= silent fail。 cell 値検証でも当該 cell が空に見えるだけで原因が分かりにくい)。 → 座標は使い回さず **sheet ごとに [`form-dump-first`](#form-dump-first) で merged 範囲を取り直し**、 その sheet 固有の top-left に write する。 全 sheet を漏れなく回す sweep は [`all-sheet-sweep`](#all-sheet-sweep)。

⚠️ **border も同じく anchor (左上) cell に set する** (= value だけでなく罫線も): 例えば `H91:S93` merged の **下罫線**を引くとき、 構成 cell (= `H93` 等、 merge の途中) に `cell.border = Border(bottom=...)` しても **save で消える / 元の罫線に戻る** (= 非 anchor cell への border 代入は openpyxl/Excel で安定しない)。 merged 範囲の外周罫線は必ず **anchor cell** に set する (= 上罫線も下罫線も左右罫線も anchor 1 つで merge 全体の外周に効く):

```python
# H91:S93 merged の「下」罫線 → 構成 cell H93 ではなく anchor H91 に set
from openpyxl.styles import Border, Side
from copy import copy
a = ws['H91']                         # anchor (= top-left)
b = a.border
a.border = Border(top=copy(b.top), left=copy(b.left), right=copy(b.right), bottom=Side(style='thin'))
```

検証は read-back では不十分 (= 非 anchor cell の border は読めても render に出ないことがある) → 必ず PDF **画像**で確認する ([`pdf-visual-confirm`](#pdf-visual-confirm))。 症状例: 表の最下行が merged のとき左端 column だけ下罫線が欠ける (= 構成 cell に set して消えた)。

### <a id="bool-cell-hash-overflow"></a>Boolean checkbox cell は narrow column で `###` 表示

**症状**: `ws['F20'] = True` と書いた cell が Excel で `###` と表示される。 値そのものは TRUE で正しい。

**原因**: Excel は bool を `TRUE` / `FALSE` の文字列幅で render する。 列幅が narrow (= 4 chars 程度未満) だと `###` overflow indicator になる。 多くの form template は label と組み合わせる narrow column 想定で bool を置くので、 `###` が正常表示。

**対処**:
- 機能上は問題なし (値は TRUE)、 表示だけ気にしない
- どうしても見えるようにしたいなら、 該当列を一時的に広げる: `ws.column_dimensions['F'].width = 6`
- ただし form 雛形の列幅変更は他の cell 表示を崩すリスクがあるため、 表示優先より値優先を取る

### <a id="datetime-cell-hash-overflow"></a>日付 (datetime) を narrow / merged cell に入れると「###」 表示

**症状**: `ws['B5'] = datetime(2026, 6, 1)` のように datetime 値を狭い列幅 / merged cell に書くと、 Excel で `###############` と表示される (= [`bool-cell-hash-overflow`](#bool-cell-hash-overflow) の bool `###` と同種の overflow indicator)。 cell 値そのものは正しい日付。

**原因**: Excel は datetime を `2026/6/1` 等の date 書式文字列の幅で render する。 列幅がその文字列より狭いと `###` overflow になる。 日付欄を narrow merged cell に置く form template で頻発。

**正しい解法**: 日付は datetime オブジェクトではなく **文字列** で write すると潰れにくい:

```python
ws['B5'] = "2026/6/1"               # str。 datetime より幅を取らず ### になりにくい
# ws['B5'] = datetime(2026, 6, 1)   # ← narrow cell で ### 化しやすい
```

⚠️ この潰れは cell 値検証 (= [`diff-form-xlsx-detection`](#diff-form-xlsx-detection) `diff-form-xlsx.py`) では catch **できない** (= 値は正しい)。 **PDF visual confirmation ([`pdf-visual-confirm`](#pdf-visual-confirm)) でのみ可視化される**。 ⚠️ **PDF の text 抽出 (`"###" in text`) で overflow を検出するのは信頼できない**: `###` は表示上の overflow indicator で、 PDF text 層の内容は **renderer 依存で不定** (= 元の値 / 文字コード差で化けた文字列 / 稀に `###` literal のいずれか)。 多くは grep が空振りして「直った」 と誤認する (= false negative)、 たまたま literal が載れば拾えるが当てにならない。 overflow は LAYOUT 問題なので **PNG 画像で目視**して確定する ([`image-budget-exhaustion`](#image-budget-exhaustion) の CONTENT/LAYOUT 検証切り分け)。 fill 後の PDF 確認 (= [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) `xlsx-to-pdf.sh`) を必須とする理由の一つ。

### <a id="int-vs-str-by-spec"></a>値の型 (`int` vs `str`) は form の仕様で決まる

**判定基準** (form の cell 仕様から):

1. **`=LEN(<cell>)` のような counter formula が当該 cell に紐付いている** → str で write (LEN は string 長を期待、 int 渡しても内部 stringify されるが想定外動作のリスク)
2. **`data validation type=whole` (= 整数要求) が当該 cell に付いている** → int で write (= 検証 pass)
3. **両方ある** → form 設計矛盾。 data validation 優先 (= int)、 counter は通らないが多くの form でエラー扱いされない
4. **どちらもない** → 数値は int、 文字列は str、 default 通り

`ws.data_validations.dataValidation` で type を、 隣接 cell の formula で counter を、 [`form-dump-first`](#form-dump-first) dump で同時に確認する。

```python
# 例: 研究者番号 cell が type=whole validation 付き、 counter なし → int
ws['B6'] = 12345678          # int で write

# 例: 課題名 cell が =LEN(B22) counter 付き → str (本来 string なので素直)
ws['B22'] = '研究課題名のテキスト'

# 例: 生年月日 cell が yyyymmdd 半角数字指定 + type=whole → int
ws['B10'] = 19990101          # int (= 8 桁 yyyymmdd)
```

### <a id="print-area-one-page"></a>Print area / page setup を設定して PDF を 1 ページ化

xlsx → PDF 変換 ([`xlsx-to-pdf-script`](#xlsx-to-pdf-script)) で 1 sheet が複数ページに分割される問題は、 form 雛形が print area を設定していないことが原因。 openpyxl で fit-to-width を強制:

```python
from openpyxl.worksheet.page import PrintOptions, PageMargins

ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 0  # = unlimited (縦は何ページでも可、 幅だけ 1 ページ)
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_margins = PageMargins(left=0.5, right=0.5, top=0.5, bottom=0.5)
ws.print_options.horizontalCentered = True
```

研究費 form の場合: 実提出は xlsx そのものなので print area 設定は省略可。 確認用 PDF を綺麗に出したい時のみ追加。

### <a id="row-height-409pt-limit"></a>Excel の行高さ上限は 409pt — これを超えると視覚的に「非表示」 化する

**症状**: 行高さに 591.5pt や 2754pt 等の極端な値が入った xlsx を Excel で開くと、 周囲の行が「非表示扱い」 のように見える (= 巨大行が画面を占有し、 viewport 内で他の行が visible にならない)。 reviewer (= 事務担当者) から「行 N-M が非表示になっている」 と指摘される。

**原因**: Excel の行高さ MAX = **409pt** (= ~545 px @ 96 dpi、 ~14 cm)。 openpyxl は値を strict 検証しないため 409pt を超えても save できるが、 Excel で開くと表示が異常になる。 ユーザー直接編集時の auto-resize (= 長文 + wrap_text=True で row 高さが自動拡大) で意図せず 409pt 超過に陥るケース多し。

**正しい解法**: row height は内容量から論理計算した値を **409pt 以内** に収める。 [`wrap-text-needs-row-height`](#wrap-text-needs-row-height) `fit_cell` 計算式を使えば自動的に reasonable な値になるが、 既に巨大値が入った xlsx を inherit する場合は再計算で明示 reset:

```python
# 既存の超過 row height を reset
for r in range(1, ws.max_row + 1):
    h = ws.row_dimensions[r].height
    if h and h > 409:
        ws.row_dimensions[r].height = min(409, _calc_height_for_cell(ws, r))
```

origin: ある公募の様式で 行の高さが極端に大きい状態が「行 20-22 が非表示」 として事務担当者から指摘 → 行の高さを reset して修復。

### <a id="topleftcell-scroll-persist"></a>sheetView.topLeftCell の scroll 位置 persistence

**症状**: 提出した xlsx を reviewer が開くと、 ファイルの先頭ではなく中間行 (= A17 等) から表示される。 reviewer が「先頭が表示されない、 内容が欠けている」 と誤解する。

**原因**: xlsx の sheet metadata に `<sheetView topLeftCell="A17">` が記録されている。 これは Excel/openpyxl で「最後にユーザーが scroll した位置」 を保存する仕様で、 file 保存時に巨大行 (= [`row-height-409pt-limit`](#row-height-409pt-limit)) が view を占めていたとき、 viewport 起点が下方に固定される。 template 配布者が「入力位置にスクロール済」 で配布する慣習もあるが、 reviewer 視点では先頭から見たい。

**正しい解法**: 提出前に topLeftCell を A1 に reset:

```python
for sname in wb.sheetnames:
    wb[sname].sheet_view.topLeftCell = "A1"
```

または最初の submission で行高 (= [`row-height-409pt-limit`](#row-height-409pt-limit)) を適切化していれば、 topLeftCell も自然に A1 のままになる (= scroll 履歴が template 配布時点のまま)。

origin: 上の「行が非表示」 指摘と同時に発覚。 topLeftCell="A17" のままだと先頭の研究者情報行 (= 行 6-15) が viewport 外で「行を欠落して提出された」 と誤読される risk。

### <a id="xlsx-rich-text-underline"></a>xlsx rich text formatting (= 部分 underline / bold / italic)

行政・学術 様式 で「**著者 (本人に下線)**」 「**重要部分は太字**」 等の要件がある場合、 セル内の特定文字列だけに format を適用する必要がある。 openpyxl では **`CellRichText` + `TextBlock` + `InlineFont`** で実装。

```python
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont

# Run-level font specs (= 同じ font name / size、 装飾だけ差し替え)
plain = InlineFont(rFont="ＭＳ Ｐゴシック", sz=10)
underlined = InlineFont(rFont="ＭＳ Ｐゴシック", sz=10, u="single")
bold = InlineFont(rFont="ＭＳ Ｐゴシック", sz=10, b=True)

# Build the rich text from alternating runs (= 業績欄の例、 本人氏名のみ下線)
# cell.value (= 例): "C1, C2 and SELF, \"Title A\", J1 ... \nC3, SELF and C4, \"Title B\", J2 ..."
TARGET = "<applicant-name>"  # = 提出者の姓 or イニシャル (form の表記に合わせる)
parts, remaining = [], cell.value
while True:
    idx = remaining.find(TARGET)
    if idx < 0:
        if remaining: parts.append(TextBlock(plain, remaining))
        break
    if idx > 0: parts.append(TextBlock(plain, remaining[:idx]))
    parts.append(TextBlock(underlined, TARGET))
    remaining = remaining[idx + len(TARGET):]
cell.value = CellRichText(parts)
```

🚨 **fill-driver caveat — plain text 転記は書式を運ばない (= 続けて同じ修正指示を受けた構造 trap)**: draft (md / plain text) から様式へ転記する fill driver は、 転記だけでは rich text 書式が乗らない。 様式 label に「本人に下線」 等の format 指示があるのに driver が `cell.value = text` で終わっていると、 **指示は構造的に落ちる** — 本 slug が既に存在し過去応募で適用実績があっても、 新 driver を書いた session がここに来なければ再演する (実例: 同一様式シリーズの前の回で本 slug を確立 → 次の回の新 driver が plain 転記のみ → 業績欄全件で下線欠落の修正指示)。 → **対策は driver 設計時に発火させる**: fill driver を書く前に `scan-form-instructions.py` で format 系指示を洗い ([`embedded-instruction-in-label`](#embedded-instruction-in-label))、 検出したら「転記 step の直後に rich text 適用 step」 を driver 仕様に含める (= e-Rad 系は [erad-submission.md 組み立て手順 step 0](erad-submission.md#assembly-order) が checklist 化済)。

**readback の 2 経路 (= 検証と再編集で使い分け)**:
- **`load_workbook(path, rich_text=True)`** (openpyxl >= 3.1): rich text cell が `CellRichText` として読め、 **runs を直接 assert できる** (= `[b.text for b in cell.value if hasattr(b,'font') and b.font and b.font.u]` で下線 run を列挙)。 下線適用後の機械検証はこれが最短。 ⚠️ **既に rich text を持つ xlsx を再編集するときも必ず `rich_text=True` で load** する — default load で save すると既存 rich text が flatten されて消える。
- **default load (`rich_text` なし)**: `cell.value` は `str` に flatten される (= run 構造が見えない)。 この経路しか使えない場合の verify は **xlsx の生 XML を unzip → `xl/worksheets/sheetN.xml` で `<u val="single"/>` 等を grep** する:

```python
import zipfile, re
with zipfile.ZipFile(xlsx_path) as z:
    xml = z.read("xl/worksheets/sheet4.xml").decode("utf-8")
underline_runs = re.findall(r'<u val="single"/>[^<]*</rPr><t[^>]*>([^<]+)</t>', xml)
print(f"Underlined runs: {underline_runs}")  # ['<applicant-initial>', '<applicant-initial>', ...]
```

xlsx XML の文字エンコード形式: ＭＳ Ｐゴシック等の全角文字は `&#65325;&#65331;` 等の numeric character reference にされる。 visual diff には decode しなければ読みにくい。

origin: ある公募の様式 1 の研究業績欄で提出者本人氏名 (= 業績欄の全行) に underline を rich text で適用。 readback は str だったが xlsx 内部 XML 上で `<u val="single"/>` × 5 個 確認で OK 検証。 同シリーズの次の回の修正対応で fill-driver caveat + `rich_text=True` readback 経路を追記 (= 新 driver が plain 転記のみで下線を落とし、 業績が 1 件 1 セルだったため cell ごとに本人名 1 run の下線を `rich_text=True` load → 適用 → runs assert で修復した)。

---

## <a id="pptx-fill"></a>pptx (PowerPoint) fill の落とし穴とテクニック

xlsx の label vs input と同型の罠が pptx にもある — 提出用のシート・ポスターを人手でなく機械 fill する場面で毎回落ちる箇所。 xlsx より shape tree が **group で階層化**、 **font 継承 と bullet 継承が別 chain** で走る点が特殊。 研究コミュニティの自己紹介シート・様式・ポスター等の template 塗りで共通。

### <a id="pptx-shape-tree-and-path"></a>Shape tree の再帰 walk + path-based addressing + EMU 座標

pptx の shape は slide 直下に並ぶだけでなく **`GroupShape` で任意深く入れ子**にできる。 template は section 単位で group 化されているのが普通 (例: 「01 自己紹介」 group の中に「番号バッジ / label / hint / content Rectangle」 4 shape 相当)。 fill 対象を addressing するには shape tree を再帰 walk して **path (= idx list) で指す**:

```python
from pptx.enum.shapes import MSO_SHAPE_TYPE

def walk_dump(shapes, path=""):
    for i, shape in enumerate(shapes):
        p = f"{path}[{i}]"
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            print(f"{p} GROUP name={shape.name!r}")
            walk_dump(shape.shapes, p+"/")
        elif shape.has_text_frame:
            txt = shape.text_frame.text[:60].replace("\n", " | ")
            print(f"{p} TEXT text={txt!r}")

def get_shape(shapes, path):
    """path = list of int; last idx = target, others = group descent."""
    node = shapes
    for i in path[:-1]:
        node = node[i].shapes
    return node[path[-1]]
```

path 例: `[21, 15, 3]` = slide 直下 [21] の Group 14 → その中の [15] の Group 20 → その中の [3] の Rectangle。

**shape.top / shape.height は group 越しでも絶対 EMU 座標**を返す (= 親 group の position は関与しない、 group は container として存在するだけで空間関係を強制しない)。 group 内 shape の位置を変えても group 自体は auto-resize しない (= 逆に自由度が高い)。

**EMU cheat sheet**: **914400 EMU = 1 inch**, **12700 EMU = 1 pt** (= 1/72 inch × 914400)、 **9525 EMU = 1 pixel@96dpi**。 slide 幅 default 12192000 EMU = 13.33 inch (16:9)、 4:3 slide は 9144000 EMU = 10 inch。

**Container capacity 概算 (CJK)**: 1 行に入る CJK char 数 ≈ `container_width_inches × 72 / font_pt` (= CJK 全角 char は font_pt 相当の pt 幅を占める近似)。 e.g. 3.6 inch × 72 / 10pt = 26 chars/line、 7.5 inch × 72 / 9.5pt = 57 chars/line。 実際は bullet indent (marL 228600 EMU 等) で使える幅が減るので保守的に見積もる。

origin: 2026-07-08 研究コミュニティの自己紹介シート session (= template の group 構造把握と path addressing で正確な fill を可能にした)。

### <a id="pptx-example-slide-as-palette"></a>Example slide は palette source (font family / color / size を採取)

多くの template は **「slide 1 = 空 template / slide 2 = 塗り例」** の 2-slide 構成で配布される (研究コミュニティの自己紹介シート・大学の様式など)。 fill 前に slide 2 (= 例) を recursion walk して **font family / color RGB / size** を section 別に採取すると palette が確定する:

```python
for para in shape.text_frame.paragraphs:
    for run in para.runs:
        color = None
        try:
            if run.font.color and run.font.color.type is not None:
                color = run.font.color.rgb
        except AttributeError:
            color = None  # scheme color、 次項参照
        print(f"size={run.font.size.pt if run.font.size else '-'} "
              f"name={run.font.name!r} color={color} text={run.text[:40]!r}")
```

抽出結果を fill script の palette 定数として焼き込む (= 「濃紺 = `RGBColor(0x1E, 0x2A, 0x38)`、 灰色 = `RGBColor(0x57, 0x57, 0x57)`」 等)。

⚠️ **slide 1 の空 placeholder (「X」 等) から font を継承すると多くの場合 font color が白 / 薄色**で fill 後に不可視になる (= placeholder は視認性を落として「消す」 設計、 2026-07-08 自己紹介シートで実発生、 初回 fill が「透明字で見えない」 で 1 round 無駄になった)。 palette は必ず **slide 2 の 実塗り済 shape から採取** すること。

origin: 2026-07-08 研究コミュニティの自己紹介シート session (= slide 1 placeholder の透明字継承で 1 round bury、 slide 2 から palette 採取に切替えて解決)。

### <a id="pptx-scheme-color-guard"></a>SchemeColor / ThemeColor の .rgb アクセスは AttributeError

`run.font.color.rgb` は **RGB color の時のみ動作**。 template の shape が **SchemeColor** (= theme accent1 等の abstraction) や ThemeColor を使っていると `.rgb` は例外 `no .rgb property on color type '_SchemeColor'` を投げる:

```python
try:
    if run.font.color and run.font.color.type is not None:
        rgb = run.font.color.rgb
    else:
        rgb = None
except AttributeError:
    rgb = None  # scheme/theme color — 継承をやめて explicit RGB 指定に切替
```

palette 採取 helper に必ず入れる。 引き継ぎ (fill) 側では **explicit RGB を指定するのが最も可搬** (= scheme color 継承は brand kit 依存で持ち運びに弱い)。

origin: 2026-07-08 自己紹介シート session の palette 採取中に発火 (= 04 セクションの Rectangle 12/13 が SchemeColor で AttributeError)。

### <a id="pptx-explicit-size-not-autofit"></a>auto_size (TEXT_TO_FIT_SHAPE) は viewer で shrink されない — 明示 size + word_wrap + 文字量予算

python-pptx の `text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` は XML には書き込まれるが、 **Keynote / PowerPoint は起動時に shrink を honor しない** (2026-07-09 実観測)。 内容がはみ出しても renderer 側で「勝手に小さくして収める」 挙動は起きず、 文字がそのまま container 下端を突き抜けて overflow する。

対策:
1. **font size を section 別に explicit 指定** (`run.font.size = Pt(9.5)` 等)。 目安 = section の container height / 予定行数 / 1.2 (line height 補正)
2. **`tf.word_wrap = True` 明示** — 横方向 overflow を container 幅で強制改行
3. **文字量予算** — [`pptx-shape-tree-and-path`](#pptx-shape-tree-and-path) の CJK char/line 概算で `text_length ≤ chars_per_line × available_lines` を守る。 予算超過が見えたら (a) 内容を切る (b) font size を下げる のいずれか (= 上方拡張は [`pptx-hint-fixed-position-trap`](#pptx-hint-fixed-position-trap) 参照、 大抵は逆効果)

origin: 2026-07-09 研究コミュニティの自己紹介シート session (= auto_size 設定したのに Keynote / PowerPoint 両方で shrink されず、 03 セクションが下方 overflow → 明示 font size に切替えて解決)。

### <a id="pptx-clear-and-ppr-propagation"></a>tf.clear() + add_paragraph() は pPr を継承しない → deepcopy で propagate

python-pptx の `text_frame.clear()` は **runs を全消し + `<a:p>` 要素 1 個を空で残す**。 残った 1 個の p の paragraph properties (`<a:pPr>` = bullet char / marL / indent / level / spacing) は template のまま。 だが **`tf.add_paragraph()` で追加する新 paragraph には pPr が全く付かない** (plain paragraph)。

結果: template が bullet list 用の shape でも、 1 行目だけ bullet + 2 行目以降 plain text という **半端な描画**になる。 fix:

```python
from copy import deepcopy
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

def set_bulleted_items(shape, items, *, color, font_pt, font_name):
    from pptx.util import Pt
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True

    # 1 行目の pPr を snapshot (bullet char / marL / indent 情報を保持)
    first_p = tf.paragraphs[0]._pPr
    bullet_pPr = deepcopy(first_p) if first_p is not None else None

    for i, item in enumerate(items):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        # 2 行目以降にも pPr を注入 (先頭に insert)
        if i > 0 and bullet_pPr is not None:
            existing = para._p.find(f"{{{A_NS}}}pPr")
            if existing is not None:
                para._p.remove(existing)
            para._p.insert(0, deepcopy(bullet_pPr))
        run = para.add_run()
        run.text = item
        run.font.name = font_name
        run.font.size = Pt(font_pt)
        run.font.color.rgb = color
```

⚠️ **`insert(0, ...)` = pPr は `<a:p>` 要素の最初の子でなければならない** (schema 要求)。 順序を間違えると PPT が「破損」 判定を出す risk (docx の [`docx-word-corruption-diagnosis`](#docx-word-corruption-diagnosis) と同 spectrum)。

origin: 2026-07-08 研究コミュニティの自己紹介シート session (= 04 得たい / 共有 で最初の 1 行だけ bullet 付、 2 行目以降が plain paragraph で描画されていた RCA)。

### <a id="pptx-cross-shape-ppr-borrow"></a>bullet template の無い shape に別 shape の pPr を借用

template によっては **section によって bullet-list template と prose template が混在**する。 fill 時に「本来 prose 用の shape (bullet 定義なしの pPr)」 に bullet 表示させたいとき、 別の shape (= 別 section の bulleted list template 等) から `_pPr` を取り出して注入する:

```python
# 04 の Rectangle 12 が bullet-list 用に定義されているなら、
# その pPr を取り出して 02 / 03 の Rectangle にも apply する。
bullet_template = get_shape(slide.shapes, [21, 15, 3])  # 04 得たい (bulleted)
bullet_pPr = deepcopy(bullet_template.text_frame.paragraphs[0]._pPr)

for target_path in [[21, 13, 2], [21, 14, 2]]:  # 02 / 03 (bullet 無し template)
    target = get_shape(slide.shapes, target_path)
    set_bulleted_items(target, items, color=color, font_pt=font_pt,
                       font_name=font_name, bullet_pPr=bullet_pPr)
```

= 「見た目の一貫性」 を fill 側で強制するテクニック。 template designer は section ごとに bullet の有無を判断しているが、 fill 内容の性質 (= 「並列項目の列挙」 vs 「散文」) と合わないことがあるため、 fill 側で pPr を統一する。

origin: 2026-07-08 自己紹介シート session (= 02 / 03 も 04 と同じ bullet 見栄えにしたい要件、 template 側は prose のみで無 bullet 設計だったので 04 から pPr borrow で解決)。

### <a id="pptx-double-bullet-trap"></a>「・」 手入力 + template bullet = 「• ・」 二重描画

fill する text の各行冒頭に **「・」 を手打ちで prepend しない**。 template shape の pPr が既に bullet char (`<a:buChar char="•"/>` 等) を描画するので、 手打ちが追加されて「• ・text」 と二重表示になる:

```python
# NG: 手打ち bullet を含む
items = ["・研究 repo を Claude で運用", "・セミナー運営を Claude で回す"]
# → 描画結果: "• ・研究 repo..." (二重)

# OK: template の bullet に任せる
items = ["研究 repo を Claude で運用", "セミナー運営を Claude で回す"]
# → 描画結果: "• 研究 repo..." (単重、意図通り)
```

判別: template shape が bullet を出しているかは `paragraphs[0]._pPr` の `a:buChar` / `a:buAutoNum` element 有無で確認。

origin: 2026-07-09 自己紹介シート session (= 私が「・」 を手入力 prepend、 user 指摘「bullet 重複してる」 で発覚)。

### <a id="pptx-hint-fixed-position-trap"></a>Template hint (薄字の注意書き) を消しても空白が固定位置に残る → 消さない選択が妥当

多くの template は section の label (「01 自己紹介」) と content Rectangle の間に **薄字 (通常灰色) で「〜を簡潔に。 AI で実現したいことを...」 等の記入 hint** を挟む。 fill 時に「見た目が汚いから消したい」 と `tf.clear()` で text を消しても **hint shape はそのまま (空の状態で) 固定位置に残る**。 content Rectangle は fixed top で下方に配置されているので、 hint 上の空白がそのまま padding として残り、 content の実描画エリアは変わらない。

「空白を回収」 しようと content Rectangle を上方拡張 (`shape.top ← hint.top`, `shape.height += hint_height`) すると **今度は下部余白が過剰**になる — hint の物理占有分に見合う内容が無いと後段が間延びして見える。

**pragmatic な結論** (2026-07-09 自己紹介シート実運用):

> hint は消さない。 template の意匠のまま残しておく方が縦方向のバランスがとれる。 hint は薄字なので目線に強く入らず、 fill 済 content と競合しない。

= 「template layout designer が hint の縦占有と content Rectangle の縦占有を セットで設計している」 事実を尊重する。 消す判断は特殊な pptx (= hint が主張しすぎる template) に限定する。

origin: 2026-07-09 自己紹介シート session (= 私が hint を消 + Rectangle 上方拡張、 user 判断「消す必要も無い気もするな (下が余る)」 で revert)。

### <a id="pptx-keynote-preferred-for-export"></a>Keynote AppleScript export ≫ PowerPoint AppleScript export (PDF / PNG 経路)

pptx → PDF / PNG の AppleScript 経路は **Keynote が圧倒的に堅牢**。 PowerPoint の AppleScript は script dictionary が古く、 `save in POSIX file "..." as save as PNG` を投げると **`パラメータのエラーです (-50)`** を返すことが多い (= 2026-07-08 実観測)。

```applescript
-- Keynote 経由 (堅牢)
tell application "Keynote"
    activate
    open POSIX file "/path/to/file.pptx"
    delay 2
    export document 1 to POSIX file "/path/to/out.pdf" as PDF
end tell
```

PowerPoint を使う必然性 (= fidelity 保持のため独自 pattern fill を再現したい 等) が無ければ **Keynote を第一選択**。 提出物 (Slack / Box / SNS) 用の PNG は Keynote → PDF → sips → PNG の 3 段 pipeline が最も再現性高い (次項)。

⚠️ **PowerPoint process 起動しているが window 0 個 = subscription / license 状態**: `pgrep "Microsoft PowerPoint"` はヒットするのに `osascript -e 'tell application "Microsoft PowerPoint" to get name of every window'` が空を返す状態は、 license 認証 dialog が別 space で待機していたり subscription 期限切れの UI 表示待ちだったりする。 このとき AppleScript の `open POSIX file` は silent fail。 Keynote で開き直すのが最短復帰。

origin: 2026-07-08 自己紹介シート session (= PowerPoint AppleScript が -50 error 連発、 Keynote 経路に切替えて全成功)。 xlsx の [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) が Excel を preferred にしているのと**逆の優先順位**なので混同注意。 sibling = [`pptx-to-pdf-powerpoint`](#pptx-to-pdf-powerpoint) は「fidelity-first で PowerPoint 経路」 を扱うが、 automation 経路の堅牢性は本節で扱う (= 2 節は「fidelity vs automation robustness」 の trade-off)。

### <a id="pptx-png-via-pdf-sips"></a>PNG は PDF → sips 経由 (2400px 長辺 で SNS 品質)

pptx のスライドを PNG 化する堅牢経路は Keynote export の PDF → sips (macOS 標準の画像変換 CLI) の 2 段:

```bash
# 1. Keynote 経由で PDF export (前項)
osascript -e 'tell application "Keynote" to export document 1 to POSIX file "/tmp/out.pdf" as PDF'

# 2. PDF 1 ページ目を PNG に (2400px 長辺 = SNS post 用に十分)
sips -s format png -Z 2400 /tmp/out.pdf --out /tmp/slide1.png
```

`sips -Z <px>` は long-edge を指定 px にリサイズ (= aspect 保持)。 2400px は Slack / X / 一般 web preview で綺麗に表示される目安 (16:9 slide なら 2400 × 1350)。 研究コミュニティ Slack の自己紹介 channel に image 添付する想定のサイズ感 (実測: 2400px で 900 KB PNG)。

**sips の落とし穴**:
- PDF 複数ページを一括変換すると 1 ページ目のみ処理 (= 意図通り)。 特定ページを指す場合は事前に PDF を単一ページに分割 (`pdftk` / `pdftoppm`)
- long-edge 指定なので短辺は暗黙に決まる。 正方形 crop したい場合は sips の後に別の crop step

origin: 2026-07-08 自己紹介シート session (= Slack `#02_自己紹介` に載せる image が要る、 Keynote AppleScript の PNG export が -2753 error、 sips 経路に切替えて成功)。

### <a id="pptx-reload-workflow"></a>fill → 目視 loop の reload 手順 (close all + reopen)

pptx を編集 → viewer で確認 → 修正 → 再確認 の iterative loop で、 viewer が **編集前の pptx を掴んだまま**になると変更が反映されない (= stale display)。 AppleScript で明示的に close all + reopen する:

```bash
osascript <<'EOF'
tell application "Microsoft PowerPoint"  # or "Keynote"
    try
        repeat with w in every window
            try
                close w saving no
            end try
        end repeat
    end try
end tell
delay 1
tell application "Microsoft PowerPoint"
    open POSIX file "/path/to/file.pptx"
end tell
EOF
```

= 「編集後 reload」 を 1 step 化。 `saving no` で未保存変更を破棄 (= 手動編集混入を意図的に廃棄、 fill script が唯一の SoT の前提)。

origin: 2026-07-08 自己紹介シート session (= 複数 round の fill → 確認 → 修正 loop で stale display 事故を反復、 close all + reopen で解消)。

---

## <a id="xlsx-md-to-pdf"></a>xlsx / md / pptx → PDF 変換 (macOS)

### <a id="xlsx-to-pdf-script"></a>xlsx → PDF: `xlsx-to-pdf.sh` (LibreOffice → Excel fallback)

🔑 Excel 経路は 2026-08-21 から **事前 grant 済み staging dir 経由が default** ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir) = Excel の「ファイル アクセスを許可」 dialog を案件 dir ごとに踏まない + export 時の再保存が原本に触らない)。 `--no-stage` で旧 in-place。

汎用スクリプト [`scripts/xlsx-to-pdf.sh`](../scripts/xlsx-to-pdf.sh) を使う。 openpyxl は cell 値の read/write のみで PDF を **render できない**ため、 実 render engine が要る。 スクリプトは利用可能な engine を自動選択する:

```bash
xlsx-to-pdf.sh <input.xlsx> [sheet] [output.pdf]
```

| 優先 | engine | platform | sheet 指定 | 採用条件 |
|---|---|---|---|---|
| 1 | LibreOffice (`soffice --headless --convert-to pdf`) | Linux / Windows / macOS | ✗ (workbook 全体) | `soffice` / `libreoffice` が PATH にある |
| 2 | Microsoft Excel (osascript) | macOS のみ | ✓ (1 sheet) | LibreOffice 不在時の fallback |

- `sheet` 省略時は active sheet (Excel) / workbook 全体 (LibreOffice)。 `sheet` 指定は **Excel engine 専用** — LibreOffice engine は warning を出して無視 (workbook 全体を出力)。 ⚠️ **但し Excel の単一 sheet 指定は version 依存で当てにならない** (= observed: `save as active/worksheet` でも workbook 全 visible sheet が出る)。 出力ページを確実に制御するには [`excel-pdf-whole-workbook-export`](#excel-pdf-whole-workbook-export) の「不要 sheet を temp で削除」 を使う。
- `output.pdf` 省略時は input と同じ場所・同名 `.pdf`。
- LibreOffice engine は isolated user profile (`-env:UserInstallation`) で起動するので、 LibreOffice GUI を開いたままでも変換できる。

🔑 **macOS + Excel engine は「オートメーション権限」が前提**:
- 初回実行時に macOS が「"osascript" が "Microsoft Excel" を制御することを求めています」ダイアログを出す → 「許可」。
- ⚠️ **background 実行 (`run_in_background` / nohup 等) はダイアログが見えず AppleEvent timeout (-1712) で失敗する**。 初回は必ず **foreground** で実行してダイアログに応答する。 一度許可すれば以後は無確認。 ⚠️ **長時間コマンド (= 「PDF 生成 + fitz 抽出 + git commit」 を 1 コマンドに詰める等) は harness が自動で background に回すことがある** (= `run_in_background` 未指定でも「Command running in background」 になる) → Excel GUI 操作が background 化されて同 timeout。 **Excel を呼ぶコマンドは単独・短命に保つ** (= PDF 生成だけ。 fitz 抽出 / git commit は別コマンドに分離)。
- ⚠️ **近年の macOS は許可 dialog を最前面に出さないことがある** (= 要求元が非最前面の `osascript` 〔CLI / Claude 経由〕だと通知が focus を奪わず他 window の背後に出る、 既に許可済なら dialog 自体が出ない)。 → 「foreground で実行すれば dialog が見える」 とは限らない。 automation が無反応 (-1712) なら **見えない dialog が応答待ち**を疑い、 下記 System Settings で**事前に**許可しておくのが確実 (2026-06-25 観察: PowerPoint の初回 automation が dialog を観察できぬまま成功 = pre-grant か silent grant)。
- 後から変更: システム設定 > プライバシーとセキュリティ > オートメーション。

🔑 **連続 Excel 操作の不安定化と reset (= 2026-06-05 RCA)**: 1 セッションで Excel を多数回 (= 10 回以上) 開閉すると、 前の実行の Excel が残って (quit は**非同期** = 返っても終了処理中) 次の `open` が AppleEvent 無応答 **(-1712)** / パラメータ拒否 **(-50)** / 接続無効 **(-609)** になる。
- **reset と復旧の手順は [`office-app-reset-guard`](#office-app-reset-guard) が正本** (2026-09-15 改訂: 旧「第 1 手 = 毎回 quit + sleep 3 / 第 2 手 = killall + sleep 4」 は user が開いている book を巻き込むので廃止。 今は開いている文書を聞き、 staged copy だけの時に quit して終了を待つ。 user の文書があれば reset を省き、 失敗が続くなら user に終了を頼む)。 `xlsx-to-pdf.sh` は Excel engine の起動直前にこの reset を組み込み済 (= 呼び出し側で忘れても毎回同じ判定)。
- **失敗の沈黙化を防ぐ**: 上記「単独・短命」 と合わせ、 Excel コマンド直後に**出力ファイルの存在を検査**して失敗を verbose に surface する (= background 化 + GUI 不調の二重で失敗が埋もれた 2026-06-05 RCA。 `[ -f out.pdf ] || echo FAILED` を後置)。

注意:
- 印刷範囲・ページレイアウトが未設定だと各 sheet が複数ページに分割される。 提案書用途では問題ないが、 1 ページに収めたい場合は事前に [`print-area-one-page`](#print-area-one-page) (`ws.page_setup.fitToWidth = 1` 等) を openpyxl で set。
- 提出本体は xlsx、 PDF は確認 / 添付用 snapshot ([`pdf-snapshot-xlsx-submission`](#pdf-snapshot-xlsx-submission))。 fill 後の見た目崩れ (= merged cell の値潰れ・列幅不足の `###`、 [`bool-cell-hash-overflow`](#bool-cell-hash-overflow) / [`datetime-cell-hash-overflow`](#datetime-cell-hash-overflow)) はこの PDF でのみ可視化される (= [`pdf-visual-confirm`](#pdf-visual-confirm) の PDF visual confirmation 義務)。

### <a id="pptx-to-pdf-powerpoint"></a>pptx → PDF: `pptx-to-pdf.sh` (PowerPoint native export = fidelity-first)

🔑 PowerPoint 経路は 2026-08-21 から **事前 grant 済み staging dir 経由が default** ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir)、 `--no-stage` で旧 in-place)。

スライド (pptx) を PDF 化するときは、 汎用スクリプト [`scripts/pptx-to-pdf.sh`](../scripts/pptx-to-pdf.sh) を使う。 ⚠️ **xlsx と engine 優先順位が逆**: pptx は **Microsoft PowerPoint の native export を最優先**し、 LibreOffice は fallback に回す。

```bash
pptx-to-pdf.sh <input.pptx> [output.pdf]
```

| 優先 | engine | platform | 採用条件 |
|---|---|---|---|
| 1 | **Microsoft PowerPoint (osascript)** | macOS のみ | PowerPoint.app がある (= **最高忠実度**、 表示と同じ renderer) |
| 2 | LibreOffice (`soffice --convert-to pdf`) | Linux / Windows / macOS | PowerPoint 不在時のみ。 ⚠️ pattern fill を潰す |

🔑 **なぜ native export を優先するか (= 忠実度)**: サードパーティ変換器 (LibreOffice/soffice) は PowerPoint の **pattern fill (= 網掛け / ハッチング / スクリーン / グラデーション)** を単色に**潰す**ことがあり、 低 DPI でラスタライズする。 PowerPoint 自身の export は**スライド表示と同じ renderer**を使うので、 vector shape と pattern fill がそのまま生き残る。 「図の網掛けが潰れないように」 が要件なら native export 一択。

🔑 **macOS PowerPoint の 2 つの罠** (script に組込み済):
- **(a) `save … in` は HFS path を要求**: PowerPoint の `save in` に **POSIX path 文字列** (`"/Users/…"`) を渡すと、 `/` を**ファイル名の文字**とみなす HFS path として解釈し、 default フォルダに junk 名のファイルを**黙って書いて成功を返す** — 目的地にファイルが**できない**。 → colon 区切りの HFS path を渡す: `(POSIX file p) as text`。 (Excel の `save as` は `filename (POSIX file p)` = file object を受けるので挙動が違う点に注意。)
- **(b) オートメーション権限**: 初回 foreground 実行で「"osascript" が "Microsoft PowerPoint" を制御することを求めています」 dialog → 許可。 background 実行は dialog を出せず -1743 / -1712 で失敗する (= [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) の Excel と同じ機構)。

🔒 **安全性 (= user の作業を壊さない・前面に出さない)**: script は **自分が開いた deck だけを path で特定して閉じる** (`close … saving no`、 `active presentation` は使わない)。 他の document には触らず、 PowerPoint を quit するのは**この実行が起動し、 最後に何も開いていない時だけ**。 規則と機構の正本 = [`office-app-reset-guard`](#office-app-reset-guard)。

⚠️ **EMF 図 + 忠実度の検証義務**: macOS では PowerPoint が export 時に **embedded EMF vector 図をラスタライズ**する (= 通常は十分な解像度)。 だが図が**細かいハッチング / pattern fill** (= 「潰れ」 リスクのある 網掛け) を持つ deck では、 export 結果を**必ず目視 verify** する — 該当ページを高 DPI で render して確認する ([`pdf-visual-confirm`](#pdf-visual-confirm) の PDF visual confirmation、 LAYOUT 検証は [`image-budget-exhaustion`](#image-budget-exhaustion) の切り分け):

```python
import fitz  # 該当ページ (0-indexed) を高 DPI PNG 化して網掛けの潰れを目視
fitz.open("out.pdf")[41].get_pixmap(dpi=200).save("p42.png")
```

📦 **大きな pptx の保管**: 講演 deck の pptx は数十〜100 MB+ になりがちで、 git に commit すると履歴を永久に肥大させる。 **成果物 PDF だけを版管理し、 編集可能な pptx 原本は repo 外** (= Dropbox / Drive 等の外部ストレージ) に置いて、 その所在を pointer として記録する (= 「派生物は版管理、 巨大原本は外部 + 参照」)。

### <a id="md-to-pdf-chrome"></a>md → PDF: Chrome headless + Python markdown

```python
import markdown, subprocess
from pathlib import Path

html_body = markdown.markdown(md_text, extensions=['tables', 'fenced_code', 'toc'])
html = f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<style>
@page {{ size: A4; margin: 18mm; }}
body {{ font-family: 'Hiragino Sans', 'Yu Gothic', sans-serif;
        line-height: 1.55; font-size: 10.5pt; }}
table {{ border-collapse: collapse; }}
th, td {{ border: 1px solid #888; padding: 4px 8px; }}
</style></head><body>{html_body}</body></html>"""

Path('/tmp/out.html').write_text(html, encoding='utf-8')
subprocess.run([
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
    '--print-to-pdf=/path/to/out.pdf',
    'file:///tmp/out.html',
], check=True)
```

注意:
- Chrome `--headless=new` を必ず使う (旧 `--headless` は 2024 以降 deprecated)
- `--no-pdf-header-footer` で URL / ページ番号の footer を抑制
- 日本語 font は `font-family: 'Hiragino Sans', 'Yu Gothic', sans-serif` で macOS native font を指定 (= TeX 経由より高速 + 字体が綺麗)
- pandoc は不要 (= 別途 install せずに済む)、 Python `markdown` ライブラリで HTML 生成 + Chrome で render

### <a id="evidence-bundle-pdf"></a>事務に出す証拠の綴り (メールの写し・届いた PDF・公開の頁) を 1 つの PDF にする

理由書などの添付に「書面・領収書・相手の案内・公式の頁」 をまとめて出すとき、 部品ごとに作って PyMuPDF で綴じる。 表紙の頁の範囲は、 部品を全部作って頁を数えてから表紙を作る (2 段)。
- **メールの写し** = 取ってきた本文を HTML の `<pre>` (`white-space: pre-wrap`) に入れて上の Chrome headless で印刷する。 右から左の文字 (アラビア語の件名など) と和文が混ざっても Chrome がそのまま組む (PyMuPDF の `insert_textbox` は空白でしか折らず、 字の向きも扱わない)。 本文は変えない。 外すのは署名より後の引用だけにし、 外した所にその旨の 1 行を残す
- **公開の頁の印刷** = 同じ Chrome に URL を渡す。 最初の印刷で書式の当たらない頁 (言語の一覧などの部品が並ぶ) が出ることがある = `--virtual-time-budget=20000 --run-all-compositor-stages-before-draw` を足し、 印刷した頁を画像で見る (実測)。 頁が自動取得を断るときに名乗りを偽らない = [`web-tools.md#webfetch-403-not-site-block`](web-tools.md#webfetch-403-not-site-block)
- **届いた PDF に「資料N」 の札を付ける** = 原本の頁の上端に札を重ねない (請求書の上の帯の文字に重なった = 実測)。 新しい A4 の頁の上に札の帯を空け、 原本の頁を `show_pdf_page(rect, src, pno, keep_proportion=True)` で縦横比を保って縮めて置く = 中身は描き変えない。 表紙に「縮めて載せた・札と頁番号はこちらで付けた」 と書く
- 札の和文は `insert_font(fontfile=…)` の実フォント (上の [#pdf-prefill-direct](#pdf-prefill-direct) と同じく `fontname="japan"` を使わない) で、 綴じた後に `subset_fonts()` (頁ごとに TTC を丸ごと埋めて 9 MB を越えた綴りが 4 MB になった = 実測)。 綴じた後に全頁を小さな画像の一覧にして、 頁の送り (最後の 1 行だけが次の頁に出る など) を見る

### <a id="pdf-snapshot-xlsx-submission"></a>PDF は確認 / 印刷 / 後参照用、 提出は xlsx 本体

研究費応募 (e-Rad) や事務書類提出時、 PDF は **reference snapshot** で、 実提出は xlsx (or docx) 本体。 PDF と xlsx が drift しないよう、 PDF は `fill_xlsx.py` 実行後に再生成する pipeline にする。

### <a id="pdf-prefill-direct"></a>雛形 PDF への直接印字 (= drawing 保護の回避経路 3、 紙提出専用)

成果物が**印刷した紙だけ**でよい (= xlsx 本体の提出が無い) とき、 [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) の回避経路 1 (osascript) / 2 (zip 注入) より速い第 3 の経路: **雛形 xlsx を Excel 経由で PDF 化 (= drawing は render されて画像同然になる) → その PDF に fitz で値を直接印字**する。 ⚠️ 印字する値に本人の口座番号などが入るときは、 `auto` mode では書き出しと確認が止まる = [`claude-code-permissions.md#own-numbers-in-local-forms`](claude-code-permissions.md#own-numbers-in-local-forms)。

```python
import fitz
from pdf_form_fill import pick_font   # = 雛形に合わせた font を返す (#pdf-prefill-font-match)
doc = fitz.open("template.pdf")   # Excel が吐いた雛形 PDF (標題 drawing は render 済)
p = doc[0]
p.insert_text((125, 165), "〇〇学科",   # font は雛形に合わせる (Arial Unicode は太く不揃い)
              fontname="JPF", fontfile=pick_font("template.pdf"), fontsize=9)
doc.subset_fonts()                # 必須: full embed だと 20MB 超 → subset で ~0.2MB
doc.save("filled.pdf", garbage=3, deflate=True)
```

- **座標の取り方**: `page.get_text("words")` で label 語の bbox を取り、 その右/下に置く。 `search_for()` は CJK 互換字形で空振りするので [`pdf-text-match-nfkc`](#pdf-text-match-nfkc) 必読
- ⚠️ **組み込み `fontname="japan"` を使わない**: text 層には入る (= 抽出検証は通る) のに **glyph が描画されない renderer がある** (= 数字と ASCII だけ見える紙ができる)。 必ず実フォント file を `fontfile=` で渡し、 `subset_fonts()` でサイズを潰す。 ⚠️ **どのフォントを渡すかは [`pdf-prefill-font-match`](#pdf-prefill-font-match) (= 雛形に揃える) を見る** — `Arial Unicode` ハードコードは雛形 (= 游ゴシック) と太さ・字形が不揃いになる
- 雛形 PDF 内の `=TODAY()` 起因の `###############` は `add_redact_annot` + `apply_redactions()` で除去。 ⚠️ redact 矩形は**隣接文字の bbox に被ると巻き添え削除**する — `search_for` の返す rect を数 pt 縮めて適用
- 検証 3 点 set: ① text 抽出 (NFKC) で全値 in ② **画像で目視** (= 配置ズレ・glyph 不描画は text 検証で見えない) ③ 印刷は [`print-raster-pdf`](#print-raster-pdf) 経由 (= subset font は printer で化けることがある)

origin: 実測 (= 標題 drawing 持ち雛形への prefill、 紙だけ必要な当日運用)。 openpyxl 派生の旧 file は標題消失で 1 枚無駄刷り → 本経路で 標題 + prefill 両立。

**汎用実装**: [`scripts/pdf_form_fill.py`](../scripts/pdf_form_fill.py) (= library。 anchor 印字 / NFKC 照合 / `#+` redact / font subset / 内蔵検証 / 600dpi ラスタ化 を `build_document()` 1 呼び出しに集約)。 様式ごとの driver はこれを import して item spec (anchor / dx / dy / align / text。 □ への ✓ は `type:"check"` = anchor の □ 内にベクター描画、 font の ✓ glyph 有無に非依存) だけ書く。 **適用境界**: 単票向け。 記入項目が多く**派生 sheet が数式導出される workbook** (= 依頼書・承諾書が sheet 1 から自動で埋まる類) は、 [`excel-osascript-cell-write`](#excel-osascript-cell-write) で雛形 copy に Excel 記入 → PDF → ページ抽出の方が速くて正しい (= 派生書類も自動で完成する。 旅費請求書一式で実証)。

### <a id="pdf-prefill-font-match"></a>overlay フォントは雛形の埋込フォントに合わせる (= 太さ・字形の不揃い防止)

**症状**: 雛形 PDF への直接印字で、 雛形 (= Excel 出力) の文字と後乗せした値とで **フォント / 太さが不揃い**になる (= 雛形は 游ゴシック Regular なのに後乗せが `Arial Unicode` で太く見える等)。 紙にすると「明らかに後から書き足した」 体裁になり様式の品位を損なう。 ⚠️ **text 抽出検証は通ってしまう** (= 字は合っている) ので、 [`pdf-visual-confirm`](#pdf-visual-confirm) でしか捕捉できない。

**規律**: overlay フォントは **雛形の埋込フォントに合わせる**。 雛形のフォントは `fitz.open(tpl)[pno].get_fonts(full=True)` で確認 (= 基底名、 例 `AAAAAC+YuGothic-Regular` → `YuGothic-Regular`)。 **macOS で Excel が吐く PDF の既定日本語フォントは 游ゴシック** (= Office 同梱 `/Applications/Microsoft Excel.app/Contents/Resources/DFonts/YuGothR.ttc`)。 値の本文は **Regular** に揃える (= 雛形の Bold 見出しに引きずられない)。

汎用エンジン [`pdf_form_fill.py`](../scripts/pdf_form_fill.py) は **`font=None` (既定) で雛形の埋込フォントに自動マッチ** (= `pick_font(template_pdf)` が `get_fonts` を読み `KNOWN_TEMPLATE_FONTS` から system font file を選ぶ)、 `FONT_CANDIDATES` 先頭も 游ゴシック。 雛形が游ゴシック以外なら `font=` で明示。 ⚠️ **既知 path は macOS** (= Office / macOS system フォント)。 **非 macOS では `pick_font` が `fc-match` (fontconfig) で `Noto Sans CJK` 等に解決**し、 それも無ければ `build_document(font=...)` で明示指定を要求する (= crash でなく actionable error)。 origin: 実測 — 後乗せが `Arial Unicode` で太く雛形の游ゴシックと不揃い → user 指摘で発覚。

### <a id="pdf-prefill-template-prefilled"></a>雛形に既に値がある欄を二重印字しない (= 申請者欄 prefill 済の様式)

**症状**: 様式の雛形 xlsx が **一部の欄を既に印字済** (= 例: 科研費の申請者ブロック〔所属・氏名・課題番号〕が雛形に prefill 済) なのに、 fill script がその欄も `insert_text` で書く → **同じ値が二重に重なって印字**される。 雛形を「ブランク版」 と思い込むと起きる。 画面で薄く重なると気付きにくく、 紙に出て / user 指摘で初めて分かる (= 実測: 送付済みの版から二重のまま流れていた)。

**規律**: fill 前に **雛形 PDF の text を dump して「その欄が既に埋まっていないか」 を確認**する (= [`form-dump-first`](#form-dump-first) の PDF prefill 版)。 既に値がある欄は item に入れない (= 雛形側が正、 後乗せしない)。 別財源で雛形を差し替える時は雛形側の申請者欄を直す。

汎用エンジン [`pdf_form_fill.py`](../scripts/pdf_form_fill.py) は `check_double_print=True` (既定) で **印字しようとする値が既に雛形 PDF に存在したら例外で止める** (= loud fail。 雛形が legitimately 同値を持つ item は `allow_preexisting:True` で opt-out)。 黙って二重刷りするより止める。 逆に **雛形 prefill 済で「在るべき値」 が消えていないか**の検証は `assert_present=[...]` (= 別財源で雛形を差し替えて申請者ブロックが欠落した時に loud fail。 check_double_print の対称: 一方は再印字を止め、 もう一方は欠落を止める)。

### <a id="pdf-cell-label-vs-data-disambiguation"></a>PDF 様式の label cell vs data cell の判別 (= 「右隣に書く欄」 罠)

**症状**: 雛形 PDF 内の cell に label 文字 (例: 「○○欄 / (自筆にて記載)」) が書かれていると、 「これが記入欄」 と reflex 判定して値・画像を overlay してしまう。 実際は label cell が**隣接する空欄 cell を指す説明文**であり、 正しい記入位置はその右・下・上の **text ゼロ cell** であることが多い (= 日本の行政・学術様式の標準 layout = label + data の 2 cell 構造)。 結果: 署名画像 / 値が label 文字の上に重なる → 様式改変扱いで差し戻し ([`label-overwrite-bug`](#label-overwrite-bug) の **PDF 版**)。

**原因**: probe で cell 構造を取った時、 label 文字の在る cell が target だと**早合点**する (= 「text in cell → input cell」 の誤等価)。 真の data cell は text ゼロで「中身が無い = 見落としやすい」。 「label = instruction in cell」 と「label = adjacent data cell へのポインタ」 の 2 択を判別しない reflex 失敗。

**判別手順** (= 値・画像 overlay 前の reflex):

⚡ **engine 化済 helper を使うのが既定路**: `pdf_form_fill.find_data_cell_for_label(page, label_text, direction=None, occurrence=0)` を呼ぶと、 下記 4 段の判別 logic (= containing cell 列挙 + 隣接 cell 探索 + text empty 確認 + assertion gate) + nested cell handling + filled-rect ∧ border-segment の 2-tier algorithm (= Excel-derived PDF で cell が opaque rect / 4 本の thin border line のどちらで描かれていても hit) が内蔵される。 失敗時 (= label 不在 / containing rect 無し / 隣接 empty 候補ゼロ) は `LookupError` を debug message 付きで raise。 helper を使う限り「label cell に overlay」 事故は構造的に起きない。 driver の実例は §pdf-prefill-direct の engine 統合 form。

以下は helper を**使えない context** (= 古い script / 異なる依存環境 / helper の外側で独自判別が要る) 用の equivalent fallback (= helper 内部の参考実装):

1. **probe 段階で隣接 cell も一緒に列挙**: label の bbox を取ったら、 その**右隣・下隣・上隣** (= 共有 border を持つ neighboring cell) の rect も全て列挙する。 fitz `page.get_drawings()` で cell border rect を全取得 → label cell に隣接する rect を探す。 ⚠️ **fitz.Rect の area は `r.width * r.height` で取る** (= `r.get_area()` method は無い)、 **containing cell は area 降順** (= 「outer block = 真の label cell unit」、 inner-tight cell は drawing 構造の artifact で偽 hit の origin) で sort して outer から探索する:
   ```python
   import fitz
   doc = fitz.open(tpl); p = doc[0]
   label_rect = p.search_for("○○欄")[0]   # label の text bbox
   # label cell の外枠 = label_rect を含む最大の filled-rect (= outer-first)
   cell_rects = [d["rect"] for d in p.get_drawings()
                 if d.get("rect") and d["rect"].contains(label_rect)]
   label_cell = max(cell_rects, key=lambda r: r.width * r.height)
   # 隣接 cell (= label_cell の右隣 = x0 が label_cell.x1 付近、 y range overlap)
   neighbors = [d["rect"] for d in p.get_drawings()
                if d.get("rect")
                and abs(d["rect"].x0 - label_cell.x1) < 2
                and d["rect"].y0 < label_cell.y1 and d["rect"].y1 > label_cell.y0
                and d["rect"].width * d["rect"].height > 50]
   ```
2. **各候補 cell の内部 text を確認**: `page.get_text(clip=rect)` で各 cell の内側 text を取る → **text を持つ cell = label** / **text ゼロ cell = data field**
3. **alternative interpretation を明示列挙してから選ぶ**: cell 配置を chat / log に書き出して「(a) label cell に直接記入 / (b) 隣接の text ゼロ cell に記入」 の 2 択を expose、 (b) を採用する根拠 (= text ゼロ ∧ label cell が「○○欄」 等の説明を含む) を明記してから placement。 inline §3「不確実性 expose」 reflex の PDF cell domain 適用
4. **mechanical guard**: data cell 候補の text が空 (= text ゼロ) であることを `assert` してから insert_image / insert_text する:
   ```python
   t = p.get_text(clip=data_cell).strip()
   assert not t, f"data cell とした rect が text を含む = label cell の可能性 (text={t!r})"
   ```

⚠️ **fallback の限界**: 上記 inline は cell が opaque な filled rect として描かれている前提の最小例。 雛形が **4 本の thin border line + transparent fill** で data cell を表現する流儀 (= 推薦書様式の実観測) では fallback 単独では空振りする (= 真の data rect が drawings rect として直接 enumerable でないため)。 その場合は helper の tier 2 (= border-segment 構築 = label cell の y range borrow + 最近接 vertical line までを span) を直接呼ぶか、 helper をそのまま使う。

**Why**: 様式 reviewer は「label が読める ∧ data が label の隣に綺麗に収まる」 を期待する。 label と重なった signature / 値は「様式改変」 と判定されて差し戻し対象 ([`label-overwrite-bug`](#label-overwrite-bug) と同根の認知盲点 = 「text が在る cell に書きに行く」 reflex)。 user 訂正待ち reactive (= 「そこは label cell、 data はその右」 と教わってから直す) でなく、 reflex に判別ロジックを織り込むのが正。

**xlsx 版との対応** (= [`label-vs-input-antipattern`](#label-vs-input-antipattern) との sibling 関係): xlsx 版は「**label 行 (label/value 縦並び) の label 行に値を書く** = 様式改変」、 本 PDF 版は「**label cell (label/data 横並び or 縦並び) の label cell に画像/値を overlay** = 様式改変」。 構造が縦か横かと、 介入手段 (cell value set vs PDF overlay) が違うだけで、 失敗 mode は同型。 両者とも [`form-dump-first`](#form-dump-first) (= 雛形構造を最初に全 dump する) で予防 + 機械検出器で backstop する系列。

origin: ある様式の自筆署名欄 overlay。 cell `Rect(316.1, 151.7, 392.6, 205.7)` に label 文字「○○欄/(自筆にて記載)」 が書かれていたので「これが署名欄」 と reflex 判定 → 署名画像を overlay (= label 文字に画像が重なる)。 user 訂正「そこは『○○欄はこの右側』 というラベル欄」 で発覚 → 隣接 cell `Rect(393.1, 151.7, 537.1, 205.7)` (= 内部 text ゼロ = 真の data cell) に再配置で正しく合成。 同 session に [`label-vs-input-antipattern`](#label-vs-input-antipattern) の構造を一度 trip した = 「reflex に判別ロジックを織り込めば catch できた」 例。

### <a id="pymupdf-insert-text-baseline"></a>PyMuPDF `insert_text` の y 座標は **font baseline** (= visual top/bottom と混同しない)

**症状**: fitz `page.insert_text((x, y), s, fontname=..., fontsize=size)` で「マスの真ん中に書く」 つもりで y にマス中心を渡したら、 **文字がマスの上半分にずれて配置**された。 修正に `y += size` 等を当て勘で試して何ラウンドも user 訂正が入り収束しない。 起源は **`y` の意味の誤認**: `insert_text` の `y` は **font baseline** であって、 visual top でも visual bottom でも文字 bbox 中心でもない。

**事実 (= PyMuPDF API contract)**:

```
                            ↑
            (visual top) ─┬─ baseline - ascender × size
                          │  ← 文字の上端 (例: 「あ」 の上端)
                          │
   baseline (= insert_text y) ─── ← API が受け取る y
                          │  ← 数字・ASCII の bottom はここ (= descender 0)
            (visual bot) ─┴─ baseline + |descender| × size
                          │  ← 漢字・かなの bottom はここ (= descender ≠ 0)
                            ↓
```

- ascender / descender は font ごとの em 単位の比率 (= 日本語フォント例: 游ゴシック Regular で ascender ≈ 0.88、 descender ≈ -0.12)。 `Page.get_fonts(full=True)` で font name を取れば、 fitz 内蔵 `fitz.Font(fontfile=...)` の `ascender` / `descender` で取得可能
- **数字・ASCII は descender 0** → visual bottom = baseline (= y そのもの)
- **漢字・かなは descender ≠ 0** → visual bottom = baseline + |descender| × size (= y より下にはみ出す)
- visual height = (ascender + |descender|) × size ≈ size × 1.0

**規律 (= 使う前に test PDF で実測)**: 値・画像 overlay の本番座標を計算する前に、 **必ず test PDF で bbox を実測して font の ascender / descender を確定**する (= API 仕様の memory に頼らない、 fontfile/subset の状態で値が動く)。 出る数字は使う font + size に固定なので 1 度だけで済む:

```python
import fitz
doc = fitz.open(); p = doc.new_page(width=200, height=100)
y_test = 50.0
p.insert_text((10, y_test), "あ漢2A", fontname="JPF", fontfile=FONT, fontsize=11)
# 描画後 span['bbox'] を取り、 ascender / descender を逆算
words = p.get_text("dict")["blocks"][0]["lines"][0]["spans"][0]
bbox = words["bbox"]   # (x0, top, x1, bottom)
ascender_em = (y_test - bbox[1]) / 11.0   # 例: 0.88
descender_em = (bbox[3] - y_test) / 11.0  # 例: 0.12 (漢字/かなを含む場合)
```

**マス内中央配置の baseline 計算** (= 数字・ASCII / 漢字・かな の場合分け):

```python
# 上罫線 y = y_top、 下罫線 y = y_bot (= 別途 pixel 解析で同定、 #scan-pdf-pixel-anchor-overlay)
# 文字の visual center をマス中心に揃えたい:
visual_center = (y_top + y_bot) / 2
# baseline = visual_center + (ascender - |descender|) × size / 2
# 数字・ASCII (descender=0):  baseline = visual_center + ascender × size / 2  (= マス中心より下)
# 漢字・かな:                  baseline = visual_center + (ascender - |descender|) × size / 2
```

⚠️ **mass-test PDF より「実紙の見本」 を優先**: scan PDF の場合、 既存印字 (= 見本ページ等) の visual bottom を pixel で測れば baseline 計算を逆算不要にできる (= 「あるべき baseline」 を実測値から取る、 #scan-pdf-pixel-anchor-overlay の step 5)。 test PDF からの em 比率は font + subset で変動するので、 **scan PDF への overlay では pixel 実測が常に優先**。

⚠️ **同一値の二重 overlay 防止**: baseline 概念を理解した上で値座標を確定したら、 二重印字防止は [`pdf-prefill-template-prefilled`](#pdf-prefill-template-prefilled) の `check_double_print` gate。

⚠️ **font の選定**: baseline 計算は font に固有 — overlay font は雛形に揃える ([`pdf-prefill-font-match`](#pdf-prefill-font-match))、 そうでない場合 ascender/descender の値が雛形と乖離して中央配置が狂う。

⚠️ **「使う前に test」 の reflex 不発を防ぐ**: 「`insert_text` の y は visual top」 等の memory が直感的に強いほど誤りやすい。 当 slug の `y = baseline` を「使う直前に当 doc で再確認 (= recall でなく re-read)」 する規律で踏み込む — recall-dependent reflex は [`convention-design-principles.md §8.12`](../docs/convention-design-principles.md#firing-surface-hierarchy) と同様、 最弱発火面ゆえ「直感を疑った時に当 slug を読み直す」 のが第一線。

origin: scan 様式 PDF への overlay session で、 baseline と visual bottom の混同に基づく座標補正が 3-4 ラウンド噛み合わず収束を遅らせた。 test PDF で bbox 実測 → ascender/descender 確定の 1 step を session 中盤で初めて回し以降は安定。 「使う前に test」 の reflex を slug に焼くことで「直感の memory」 を打ち消す形にした。

### <a id="scan-pdf-pixel-anchor-overlay"></a>🔥 scan PDF (vector 無し) への text/image overlay の位置決定 (= 既存印字を pixel anchor にして baseline を完全一致) — **重要度最大**

**症状**: 行政・銀行・証券 等の **scan PDF** (= AcroForm widget 不在 / vector 線情報無し / 背景が 1 枚の高解像度 raster image) のマス目欄に氏名・住所・口座番号を overlay する時、 既存 [`pdf-prefill-direct`](#pdf-prefill-direct) (= Excel-derived PDF で `page.get_drawings()` から cell 罫線が取れる前提) の経路が **`get_drawings()` 空 / `widgets()` 空**で空振りする。 当て勘で座標を決めると **マスの外・下罫線にぶら下がる・マス上半分にずれる・既存印字数字に重なる** などの ずれ が連発し、 user 訂正を多ラウンド浴びても収束しない (= 「上にズレすぎ」 → 補正 → 「下にズレすぎ」 → 補正 …)。

**前提認識**: scan PDF は **vector 情報がゼロ** で、 cell 構造を `page.get_drawings()` から直接取れない。 唯一の手掛かりは **raster image 上の pixel pattern** (= 罫線の黒 pixel 並び・既存印字文字の黒 pixel cluster)。 ∴ 「PDF 構造の dump」 でなく「**page を高 dpi で render → numpy で pixel 解析 → 既存印字を anchor として正解座標を逆算**」 が唯一の堅実経路。

**設計**: 「ベスト推測で書いて user に見せる → ずれを指摘される → 補正値を勘で当てる」 の反復は構造的に収束しない (= ずれの方向だけ分かって量が分からない、 「上だから下に動かす」 の幅が当て勘)。 代わりに、 ① **同 form の「記入見本」 ページ** (= form 設計者が user 向けに置いた dummy 値の付いた reference page、 行政・銀行・証券書類の多くで p4-p5 等に存在) を rosetta stone として使い、 見本値の pixel 位置を実測すれば **空ページの正解位置が逆算で確定**する。 ② 既存印字の visual bottom / top の **pixel 同定**で罫線と文字を **差分法で分離** (= 「死ぬほど重要」 step、 後述)。

#### 手順 (= scan PDF overlay の安定手続き 6 step)

**Step 1: vector / widget の有無を最初に確認** (= 経路分岐):

```python
import fitz
doc = fitz.open(template_pdf); page = doc[page_no]
widgets = list(page.widgets() or [])
drawings = page.get_drawings()
if widgets:
    # AcroForm 経路 → widget.update() で値を書く (本 slug の射程外)
    ...
elif drawings:
    # vector cell border あり → pdf-prefill-direct + find_data_cell_for_label 経路
    ...
else:
    # vector 完全不在 = scan PDF → 本 slug の pixel 解析経路へ
    ...
```

**Step 2: 「記入見本ページ」 を rosetta stone として探す**:

- 行政・銀行・証券書類の多くは **p4-p5 等に「記入見本」 ページ** (= 「山田太郎」 / 「XXXX」 等の dummy 値を埋めた reference) を含む
- 見本値の位置 (PDF x, y) は **実書き込み位置の正解** (= 設計者が「ここに書く」 を視覚的に示した anchor)
- 見本ページ自体も scan の場合は text extract で取れないので **pixel 解析で見本値を測る**
- ⚠️ 見本ページの存在を最初に user に確認するか、 全 page を render して目視サーチ (= 私の session 序盤では見本を活用せず多ラウンド試行錯誤、 user の「記入見本ちゃんとあるやん」 で初めて気付いた pitfall)

**Step 3: page を高 dpi で render して numpy で pixel 解析**:

```python
import fitz, numpy as np
page = doc[page_no_blank]      # 空白の入力ページ
pix = page.get_pixmap(dpi=300)  # 300 dpi: PDF y * 300/72 = pixel y (本 slug 全体で dpi の換算式を統一して保持)
arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
gray = arr[:, :, 0] if pix.n >= 1 else arr   # gray 化 (= scan は概ね無彩色)
# 横罫線: 行平均が暗い行
row_mean = gray.mean(axis=1)
horiz_row_px = np.where(row_mean < threshold)[0]    # threshold ≈ 220 (= 255-35 程度、 form ごと調整)
# 罫線 group 化: 連続 px range を 1 本の罫線として grouping
```

- `dpi=300` の換算: **pixel_y = PDF_y × 300 / 72** (= PDF 既定の 72 dpi 単位を 300 dpi raster に乗せた比率)。 dpi を変えるなら換算式を当 slug で必ず統一して使う (= mix すると最後の baseline 計算で ±数 pt 滑る)
- 縦罫線: 行帯 (= 罫線 group の上下端) 内で `band.mean(axis=0)` を取って x 方向に同様の cluster 化
- **見本値の数字 cluster の x 中心** = 「マス N の中心 PDF x」: 見本値「XXXX」 が記入されたマス列の各マスについて、 各マスの x 中心は cluster の中央 → cluster 間の間隔から **マス幅を逆算**できる (= 当て勘で「マス幅 N pt」 と仮定するより 確実)

**Step 4 (= 🔥 死ぬほど重要 / 引用部の核心): 罫線と文字を「差分法」 で分離**

scan PDF の最大の落とし穴は、 **既存印字文字の visual bottom と下罫線の pixel 位置が一致 (or 近接) する**ケース。 数字「7」 の cluster bottom を取ったつもりが、 実は cluster に下罫線の黒 pixel が混入していて、 「7 の bottom = 罫線位置」 と誤判定する。 baseline 計算でその y を使うと **新規 overlay 文字が下罫線にぶら下がる** (= 私の session で複数ラウンドこれで止まった)。

**判別の正しい方法 (= 差分法)**:

```
文字 col (= 既存印字の x 範囲)     隣接空マス col (= 文字を含まない x 範囲、 同 y 帯)
─────────────────────         ─────────────────────
 ↑ 上罫線 pixel (両 col 共通)          ↑ 上罫線 pixel (両 col 共通)
 ↑ 文字 pixel (このカラム独自)         ↑ 何も無い (= 白)
 ↑ 下罫線 pixel (両 col 共通)          ↑ 下罫線 pixel (両 col 共通)
─────────────────────         ─────────────────────

文字 col の黒 pixel 量 - 隣接空マス col の黒 pixel 量
    = 文字独自の黒 pixel 量 (= 罫線は両方に共通なので差分 0)
    → 差分 > threshold の y range = 「文字の真の visual top / bottom」
```

実装の例:

```python
# 既存印字 cluster の x 範囲 = [x_char_lo, x_char_hi] (= 文字が含まれる x 範囲)
# 隣接 空マス col の x 範囲 = [x_empty_lo, x_empty_hi] (= 文字を含まない同 mass 構造の x 範囲)
char_col   = gray[y_band_lo : y_band_hi, x_char_lo  : x_char_hi].mean(axis=1)
empty_col  = gray[y_band_lo : y_band_hi, x_empty_lo : x_empty_hi].mean(axis=1)
char_only  = (255 - char_col) - (255 - empty_col)   # 黒度量を 0-255 で正向きにして差を取る
# char_only > diff_threshold の y range = 文字独自の visual top / bottom
char_y_top_px  = y_band_lo + np.where(char_only > diff_threshold)[0][0]
char_y_bot_px  = y_band_lo + np.where(char_only > diff_threshold)[0][-1]
```

**反例 (= 差分法 skip の帰結)**: 文字 col 単独で「最下行が暗い = visual bottom」 と判定すると、 cluster bottom = 下罫線位置になり、 baseline を下罫線に合わせてしまう → 新規 overlay は下罫線にぶら下がる。 「文字と罫線は別」 を 1 step 余分に確認する作業をサボると 数ラウンド分の試行錯誤が発生する (= 私の session で 4 ラウンドかかった)。

**Step 5: 罫線位置 + 文字 visual bottom + descender → baseline を計算**:

[`pymupdf-insert-text-baseline`](#pymupdf-insert-text-baseline) の式に従う。 注意: scan で得るのは **pixel** だから、 fitz `insert_text` に渡すのは **PDF 単位 (= pt)** ゆえ最後に dpi 換算で戻す:

```
pixel_y → PDF_y = pixel_y × 72 / dpi
```

- 既存印字数字 (= descender 0 想定) の visual bottom px → PDF y_bottom = baseline (= そのまま baseline として使える)
- 既存印字が漢字・かな (= descender 有り) のとき、 既存印字の visual bottom px は baseline + |descender|×size の位置 → baseline = visual_bottom - |descender| × size (= step を 1 つ余分に挟む、 怠ると数 pt 下にズレる)
- **見本ページ用法**: 見本値が overlay する内容と同じ字種なら、 見本値の visual bottom px を**そのまま** PDF y に換算して baseline にできる (= 字種一致が前提、 数字欄なら数字見本、 氏名欄なら漢字見本)

**Step 6: マス数の推定は「cluster 数を numpy で数える」** (= visual 推定で当てずに):

- 「お客様コードのマス数は visual で 8 マス」 等の推定は誤りやすい (= 私の session で visual 推定 8 マスが実は 6 マスだった事故)
- 見本値の数字 cluster を numpy で count: x 軸方向に black pixel が連続して並ぶ「島」 を数えれば確定する
- マス**幅**は cluster 中心間隔 / マス**数**は cluster 数の純数値 (= 直接 cluster.count())、 visual 観察を介在させない

**page-local 座標の絶対規律 (= 教訓 E 統合)**: 同じ form 種でも別 page の cell 座標は別物 (= p2 と p3 の (乙) 氏名欄が別 x 等を観測)。 「同じ form だから同じ x」 という reflex を持ち込まず、 **各 page で独立に Step 1-6 を回す**。 [`form-dump-first`](#form-dump-first) の scan PDF 版 = 各 page を独立に pixel 解析。

**scan 上の固定値 vs マス目 prefix の判別 (= 教訓 G 統合)**: マス目の 1 マス目に既存印字 (例: 部店コード 4 マスの 1 マス目に「7」 prefix 固定) があった時、 (i) form 設計者の prefix 固定 / (ii) 見本ページの dummy 値の残骸 / (iii) 別意味 のどれかを user 確認で確定する (= 推測で「無視」 「削除」 「上書き」 を判断しない)。 [`pdf-prefill-template-prefilled`](#pdf-prefill-template-prefilled) の sibling = 推測二重印字防止と同じ class の問題。

**「印」 欄の扱い**: マス内に「印」 と書かれた円形 marker は **物理捺印 (= 印鑑) を押す欄**、 氏名印字 / 自筆署名と並存することがある。 慣行は [`signature-not-stamp`](#signature-not-stamp) + [`physical-seal-required`](#physical-seal-required) に従い、 印欄に氏名 overlay する判断は user 判断に従う (= 同 form 内に氏名欄が別にある場合は氏名は印字でも自筆署名でも書類により可、 「印」 は物理捺印必須)。

#### 検証 (= overlay 後の点呼)

- **印字後の PDF を 300 dpi 程度で render → 見本ページの同マス値と pixel 重ねて目視**: 「自分が書いた値の visual bottom」 と「見本値の visual bottom」 が pixel 単位で一致するなら、 baseline 完全一致が達成できている (= 紙に出した時の「設計通りの記入」 を pixel 視点で確認)
- 機械検証は [`pdf-mutation-verification-schema`](#pdf-mutation-verification-schema) (= text 不変 + must_present + image stream delta) を経由
- 視覚確認は [`pdf-visual-confirm`](#pdf-visual-confirm) の user 目視 (= image budget 配慮)
- 印刷経路は [`print-raster-pdf`](#print-raster-pdf) (= 600dpi ラスタ化、 ただし scan PDF の場合は背景が既に raster なので化け risk が低いが、 念のため通す)

#### 学び (= 起票 session の試行錯誤を 1 段抽象化)

- **「ベスト推測 → 見せる → 補正」 の反復は構造的に収束しない**: ずれの方向は分かるが量が分からない、 補正幅が当て勘で 4 回連続「上だから下」 で誤探索する。 → 「**最初に見本ページを measure する**」 を着手 step として固定するのが正
- **罫線と文字の pixel 一致は scan PDF の本質的罠**: scan は両者を黒 pixel として均一に拾うので、 差分法 (= 隣接空マス col との差) を skip すると baseline が罫線位置に固定される。 1 step の差分 計算で 4 ラウンドの user 訂正を skip できる
- **visual 推定でなく cluster 数で確定**: マス数も、 マス幅も、 cluster 中心も、 全て numpy で確定 (= 直接 count / direct measure)。 「マス N 個に見える」 「マス幅 14 pt くらい」 等の visual 推定は信頼できない
- **page-local の絶対視**: 同 form 種でも別 page の座標は別。 「同じ layout だから同じ x」 reflex は bug の根

origin: 行政・金融 scan 様式 PDF に氏名・住所・口座コード等を overlay した session で、 user 多ラウンド push (「ずれてる」 「線に重なってる」 「下にズレすぎ」 「マスの真ん中じゃない」) を浴びた後、 ようやく ① 見本ページ rosetta + ② 差分法による罫線/文字分離 + ③ cluster 数の numpy count + ④ baseline = visual_bottom - |descender|×size の 4 つの手順を組み合わせて収束。 各 step を 1 つでも skip すると数ラウンド相当の試行錯誤を費やす。 user 発言「死ぬほど重要なので念入りに SoT と参照」 で本 slug を念入りに layer 1 化 (= scan PDF への overlay は行政・金融・大学 様式の標準的事務作業で再発確率が高い、 そのときに「pixel 解析の手順を 0 から再構築」 する代わりに当 slug を読めば 1 ラウンドで収束する状態を保つ)。

### <a id="print-raster-pdf"></a>加工した PDF の印刷は 600dpi ラスタ化してから (= WYSIWYG 保証)

**症状**: fitz で text 印字 + `subset_fonts()` した PDF が、 **画面プレビュー (MuPDF/Preview 系) では完全に正常なのに、 印刷すると日本語が文字化け**する (= printer 側 RIP / CUPS filter の subset font 解釈問題)。 PDF file 自体は正しいので、 **どれだけ画面で検証しても捕捉できない経路**。

**規律**: プログラムで印字・加工した PDF を印刷する時は、 **600dpi でラスタ化した画像 PDF に変換してから刷る**。 フォント処理が紙への経路から消えるので「画面で見えた見た目がそのまま出る」 が構造的に保証される:

```python
import fitz
src = fitz.open("filled.pdf"); page = src[0]
page.get_pixmap(dpi=600).save("r.png")
out = fitz.open(); np = out.new_page(width=page.rect.width, height=page.rect.height)
np.insert_image(np.rect, filename="r.png"); out.save("print_raster.pdf", deflate=True)
```

Excel / Word が直接吐いた PDF は素のままで OK (= OS 標準フォントのみで化け実績なし)。 origin: 実測 (laser printer で化けた。 画面検証は通過していた)。

<a id="raster-scope-beyond-processed-pdf"></a>⚠️ **射程は「加工した PDF」 より広い (実測)**: 組版器 (LaTeX 等) が**直接**吐いた PDF — fitz を一度も通しておらず、 font は全て subset 埋め込み (CM Type1 CFF + 和文 CID)、 [`print-preflight`](#print-preflight) の font 検査も ✓ — が、 同じ laser queue で **記号だけを落とした** (slash と Greek 大文字。 和文・英数字・図は正常で、 画面 render も raster も正常 = **紙にだけ出ない**)。 ∴ raster の要否を「fitz で加工したか」 で決めない:

- **判定軸は 2 つ**: ① その queue で化けた実績があるか ② 記号・数式が多い文書か (= 数式フォントは本文フォントより glyph の当たりが薄い)。 どちらかが当たれば raster を既定に
- **font 検査の ✓ を印刷の安全宣言と読まない**: ✓ は「既知の壊れ方 (PyMuPDF 描画・非埋め込み) が無い」 だけ。 検査の述語は font の**出自**を見ており、 RIP が glyph を出すかは見ていない
- **化けは 1 部目の現物でしか分からない** → **部数のある刷りは 1 部出して見てから残りを出す** (= 全部数を一度に投げると、 化けたとき全部刷り直しになる。 [`print-preflight`](#print-preflight) の「1 枚ずつ」 が効く理由がこれ)
- 直し方は本節と同じ 600dpi raster (`pdf-print-preflight.py --rasterize <out> --pages all --dpi 600`)。 raster 後は font が 0 個になるので、 RIP に解釈させる余地が残らない
- **機械** (実測の 2 例目の後に追加): preflight は数式・記号の font (CM の SY/MI/EX、 AMS、 TX/PX、 OpenType math) を見つけると 🟠 を出し、 `--extract` の vector 版は exit 1 で lp の gate を通さない = 数式の多い文書は `--rasterize` が唯一の経路。 人の反射 (PASS を raster 不要と読むこと) に頼らない

⚠️ **追加観察 (実測、 同じ laser printer)**: `insert_font(fontfile=<OTF>)` で実 font を埋め込んでも**化けた** (= 「埋め込んだから安全」 も不成立)、 `get_pixmap(colorspace=csGRAY)` だと**認印の朱が黒**になる → **raster は RGB**。 機械 gate = [`scripts/pdf-print-preflight.py`](../scripts/pdf-print-preflight.py) (`--rasterize` で RGB 600dpi を生成)、 印刷前 4 点 gate = [`print-preflight`](#print-preflight)。 ⚠️ 本節が在っても、 印刷前に読まれず化けた紙を何度も刷った実測がある = 「まず [symptom-index](#symptom-index) を引く」 の実例 (機械の止め方 = [`print-preflight`](#print-preflight))。

### <a id="lp-page-ranges-distrust"></a>`lp -o page-ranges` を信用しない (= 印刷は単独ページ PDF を抽出してから)

**症状**: `lp -o page-ranges=1` を指定しても **queue/driver によっては無視されて全ページ出力**される (= xlsx 由来 PDF は隠れ「マスタ」 sheet の日付リスト等で 20-30 ページあることが多く、 ゴミ数十枚が出る実害)。

**規律**: 一部ページだけ刷りたい時は、 **fitz で必要ページだけの単独 PDF を作り → `page_count` を assert → その file を丸ごと印刷**:

```python
import fitz
d = fitz.open("src.pdf"); n = fitz.open()
n.insert_pdf(d, from_page=0, to_page=0); n.save("p1.pdf")
assert fitz.open("p1.pdf").page_count == 1
```

抽出方式は全環境で正しく、 page-ranges が効く環境でも害がない → 一律 default にする。 道具 = [`scripts/pdf-print-preflight.py`](../scripts/pdf-print-preflight.py) `--rasterize <刷る.pdf> --pages <頁>` (選んだ頁だけの file を作り、 提出頁と宣言する = [`print-submission-pages-only`](#print-submission-pages-only))。 加えて、 **視認で見つけた表示破綻 (= `###` / 文字切れ / 欄消失) は print-blocker** — 「その欄はどうせ後で手書きするから」 等の理由で**黙認して刷らない** (直すか user に確認。 黙認判断の一人歩きで破綻紙を刷った実害が origin)。 origin: Canon laser queue で page-ranges 無視 + 同日 `###` 黙認印刷。

### <a id="pdf-text-match-nfkc"></a>PDF text 照合は両辺 NFKC 正規化必須 (= CJK 互換字形の false negative)

**症状**: PDF の text 層が 「日」 を U+2F49 (康熙部首「⽇」)、 「谷」 を 「⾕」、 **「田」 を U+2F53 (「⽥」)** 等の**互換字形で返す**ことがあり (= フォントの cmap 由来)、 `"申請日" in text` / `page.search_for("<氏名>")` が**正常な文書に対して空振り**する。 「prefill が消えている」 「ラベルが消えた」 等の誤診断 → 不要な作り直しに直結する。 発生源は多様: **fitz native embed だけでなく、 python-docx で書いた「田」 を Word.app AppleScript で PDF 化した経路** でも 「田」 (U+7530) → 「⽥」 (U+2F53) 変換が発生する (= 推薦書の署名合成の verify で、 氏名の MUST_PRESENT が空振り、 視覚は正常だが raw `in` check 失敗)。 pipeline 全長で NFKC 前提を貫くこと。

**規律**: PDF text 抽出に対する文字列照合は、 **必ず `unicodedata.normalize("NFKC", text)` してから比較**する。 `search_for()` は内部照合を正規化できないので、 互換字形を含みうる語の bbox が要る時は `get_text("words")` を取って NFKC 照合で探す。 1 度の検証で 2 回連続 false negative を踏んだ実害 (= 実測: 「氏名欄・申請者欄が空」 と 2 度誤診断)。

**dash 拡張 (= 同根)**: 同じ機構で、 埋込フォント (= subset 後) が **ASCII ハイフン `-` (U+002D) を抽出時に U+2010 (‐) / U+2011 (‑) 等へ round-trip** することがある (= 游ゴシック等で実観測)。 郵便番号 `123-4567` / 電話番号 / 口座番号のハイフンが照合で空振りし「印字が消えた」 と誤診断する (= 数字部は一致するので原因が掴みにくい)。 照合は NFKC に加えて **各種ダッシュを ASCII `-` に畳んでから**比較する (= `pdf_form_fill.py` の `flat()` = `NFKC` + dash map `‐‑‒–—―−﹣－` → `-`)。 origin: 実測 — 住所の郵便番号・TEL が verify で空振り (= 游ゴシック化で発生)。

**行末で折れたハイフン付きの語 (= 同じ照合の別の空振り)**: `well-known` のような語が行末のハイフンで折れると、 抽出は `well-` と次の行の `known` を改行で分けて返す。 空白を 1 つに畳んで比べると `well- known` になり、 元の文と一致しない (= 字は全部あるのに「本文が違う」 と出る)。 照合では空白を畳んだ後に、 語の文字に挟まれた `- ` を `-` に戻してから比べる (Python = `re.sub(r'(?<=\w)- (?=\w)', '-', text)`)。 一致しないときは差分を語の単位で出して、 違いがこの形だけかを見る (`difflib.SequenceMatcher` で語の列を比べる)。 origin: 実測 — docx を Word で PDF にした英文の書類の照合で、 版を直して改行の位置が変わった回にだけ出た。

### <a id="pdf-table-layout-aware-reading"></a>表・多段組 PDF は素の `get_text()` で読まない (= layout-aware 抽出 ladder、 「読めない」 禁止)

**症状 (2 つ、 どちらも「それらしい出力」 が出るのが悪質)**:

1. **誤帰属**: `page.get_text()` (plain) は text block を **PDF 内部の格納順で連結するだけ**で、 表のセル・多段組の列を視覚順に並べる保証がない。 表 PDF (= 研究組織表 / 名簿 / 料金表 / 時間割) では**隣の行・列の値が連続して見える「読める風」 テキスト**が出るため、 行 A の値 (役割分担・金額・担当) を行 B の人物・項目に**誤帰属したまま信じて報告**する。 崩れて見えないので error signal がゼロ。
2. **偽・抽出不能**: 数値列・merged cell・右端の列が plain 出力で見当たらず「この PDF は layout 依存で数値が読めない」 と**早断**する。 実際は words 抽出で全部取れる (下記)。 さらに「真に空欄 (= 未記入欄)」 と「抽出できていない」 の区別も plain 出力では付かない。

**規律 (= 抽出 ladder、 「読めない」 と言う前に全段降りる)**:

1. **`page.get_text("words")` + bbox sort/cluster** (= 第一選択): `(x0, y0, x1, y1, text, …)` を y で row cluster → x で列判定して視覚 layout を復元。 表の行帰属は **同一 y-band に在ることを確認してから**主張する。 この段は手で書かずに [`scripts/pdf-table-rows.py`](../scripts/pdf-table-rows.py) `FILE.pdf <頁,頁>` を使う (回転した頁を戻す、 `--clip` で頁の一部、 `--gap` で列の切れ目。 指数・添字は別の行に出る = 読み方の罠は同 file の冒頭)
   - <a id="side-by-side-record-groups"></a>**同じ列の組が左右に並ぶ表** (「番号 | 氏名 | 所属」 の組が頁の左半分と右半分に 2 つ並ぶ名簿) は、 y の帯だけで行を作ると、 同じ高さの右の組の記録が左の組の行に混ざる (実測)。 帯の中を頁の幅の半分 (組の境目の x) で左右に分けてから行にする。 起こした行の数を、 番号の形の語の数と「語数 = 見出し + 列の数 × 行の数」 で照らす。 AI に見せない値を含む表は、 起こすのを手元の script にして件数だけを出す ([`confidential-repo-boundary.md#counts-only-analysis`](confidential-repo-boundary.md#counts-only-analysis))
2. **`page.get_text("dict")`**: block/line/span 構造 + font/size/color で見出しと値を判別 (= 青字ガイダンス検出等と同経路)
3. **`page.find_tables()`** (PyMuPDF 1.23+): 罫線ベースの表構造を直接抽出 (= vector 罫線がある表なら最短)
4. **`page.get_text(clip=rect)`**: 特定セル矩形に絞って読む (= [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation) の読み側適用)
5. それでも空 → **「空欄 (未記入)」 と「抽出不能」 を区別して報告** (= merged cell の非左上は空に見える罠も [`merged-cell-text-clipping`](#merged-cell-text-clipping) 注記済)。 scan PDF (text 層なし) なら raster 画像の目視 / pixel 解析 ([`scan-pdf-pixel-anchor-overlay`](#scan-pdf-pixel-anchor-overlay)) が最後の砦
   - <a id="scanned-volume-ocr"></a>**文字の層の無い頁が混じる走査の巻 (古い年刊の一覧・報告書) の表**: 層の有無は頁ごとに `get_text()` の字数で見て、 層のある頁は 1 段の words で、 無い頁だけを OCR にかける。 OCR の文字は値の節を探す下書きにだけ使い、 数は頁の画像の切り出し (200 dpi 以上) から写す (O と 0・S と 5・B と 8 の読み違いがあった、 実測)。 OCR の道具は字形ごとに 1 頁で比べて選ぶ = 行印字機の字の一覧では Vision が文字の列を落として tesseract が読み、 活字の 2 段組では tesseract が小数点と ± を落として Vision が保った (実測)。 ほかの session も OCR を回している機では tesseract の 1 頁が 1 分近くかかった = 1 頁 1 thread (`OMP_THREAD_LIMIT=1`) で並べて背景で回し、 頁ごとの出力が在れば飛ばす (途中から再開できる) 形にする

**帰属主張の前の必須 check**: 表 PDF から「誰の行にどの値があるか」 (= 担当・金額・数量の人物/項目への帰属) を報告する時、 plain `get_text()` の線形テキストからの推測を禁止 — ladder 1 の y-band 一致を確認してからにする。 照合には [`pdf-text-match-nfkc`](#pdf-text-match-nfkc) (NFKC + dash 畳み) を併用。

**Why (= fill 側と同格の工程として扱う)**: 書き側 (fill / 変換) は本 doc で厚く規律化されている一方、 読み側は「fitz で読めば OK」 と暗黙に信頼されがち。 だが plain `get_text()` は **lossy な解釈器** (= [`office-automation-principles.md`](office-automation-principles.md) の「処理 = lossy 解釈器の連鎖」 の読み方向) であり、 表 PDF では**沈黙して間違える**。 誤帰属した値が mail / 記録 / 判断に流れると訂正コストは抽出 1 回のコストの数十倍。

**origin**: ある申請書類の研究組織表。 plain `get_text()` 出力で隣接する分担者の役割分担 wording が行間に混ざり、 **別の分担者の担当テーマを本人の担当と誤帰属して報告** + 経費・エフォート数値列を「layout 依存で抽出できず」 と早断 → user 訂正 (「読めない、 とかありえんやろ」) → `get_text("words")` + y-sort で全行・全数値を回収 (= 経費値は取れ、 エフォート欄は**真に空欄** = 承諾操作時の本人入力待ち、 という「空欄 vs 抽出不能」 の区別も ladder で初めて確定)。

### <a id="pdf-text-fake-spaces"></a>PDF から抜いた字の空白は信用しない (= 新しい版が PDF で届いたときの verbatim 照合)

**症状**: 他人が書いた文書の新しい版が docx でなく PDF で届き、 手元の写しに一字一句当てようとして PDF の字を抜くと、 和文と半角数字の間 (「5 冊」「第2 版」 のような形) や句点の後に**元の文書に無い空白**が出る。 そのまま写すと空白の差が大量に混ざり、 本物の空白の変更と区別できない。

**原因**: PyMuPDF は既定で、 字と字の**見た目の隙間**に空白を補う。 Word が和欧間に入れる自動の空き (文字ではない) も隙間なので空白として出る。 段落の終わり・行の折り返しにも空白が付く (実測)。 逆に全角空白は PDF の字の並びからは確定できないことがある。

**規律**:
1. **字の差と空白の差を分けて比べる** — まず空白を全部除いて字の足し引きだけを出し、 それだけを写しに当てる。 空白は別に見る。 道具 = [`scripts/doc-text-diff.py`](../scripts/doc-text-diff.py) (docx / pdf / md / txt の任意の組、 既定 = 空白を除いた字の差、 `--whitespace` = 空白だけの差、 行の継ぎ目の差は既定で隠す)。
2. **PDF に実在する空白の字だけを拾う** — 新しく入った文の空白を決めるときは `TEXT_INHIBIT_SPACES` を付けて抜く (`doc-text-diff.py --pdf-real-spaces`、 PyMuPDF なら `get_text(..., flags=… | fitz.TEXT_INHIBIT_SPACES)`)。 これで補われた空白は消え、 文書が持っていた空白だけが残る。
3. **全角空白と行末の空白は PDF だけでは決まらない** — 決まらなかった箇所はそう記録に書く。 空白まで一致させる必要があるなら、 送り主に元の docx を頼む。
4. **色の印も PDF で読める** — Word のマーカーは PDF では塗りの矩形 (`page.get_drawings()` の `fill`)、 色の字は span の `color` に出る。 「マーカーを外した版か」 は矩形の数で確かめる (同じ道具が数える)。
5. **当てた後に写しと新しい版をもう一度照合する** — 残る差が、 写しの側だけの意図した置き換えだけであることを確かめ、 その command を記録に書く (照合の根拠を file に残す)。

### <a id="docx-to-pdf-pages"></a>docx → PDF: Pages.app AppleScript が macOS では最も robust

🔑 Word 経路 (= default) は 2026-08-21 から **事前 grant 済み staging dir 経由** ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir) = Word の「ファイル アクセスを許可」 dialog を案件 dir ごとに踏まない)。 `--no-stage` で旧 in-place。

⚡ **まず [`scripts/docx-to-pdf.sh`](../scripts/docx-to-pdf.sh) を使う** (= xlsx-to-pdf.sh の docx 版、 engine 自動選択)。 `docx-to-pdf.sh [--pages|--word] <in.docx> [out.pdf]` — **macOS 既定は Word 忠実版** (2026-06-23 反転、 旧 default = Pages)、 `--pages` で明示的に Pages、 `--word` は backward compat の no-op、 非 macOS は LibreOffice。 ⚠️ **`soffice` を直に叩かない** (= mac には未 install のことが多く「command not found」 で詰む。 2026-06-10 RCA: router を読まず soffice を試した参照漏れ)。 ⚠️ **新規 docx automation script を書く時の default engine 選択 reflex は [`office-automation-principles.md` tool-selection-ladder](office-automation-principles.md#tool-selection-ladder)** に集約 (= default Word + `/tmp` warn + cold-start 自動裏 fallback 禁止 + sibling 構造 mirror の 4 点)。 以下は engine 別の中身 (= スクリプトが内部で行うこと、 手組みが要るときの参照)。

**選択肢**:
1. **Pages.app** (macOS 標準、 install 済): automation としては一番安定。 ⭐ ただし出力 **layout は Word と一致しない** (= 組版し直し) → reviewer が体裁を見る正式書類では **[`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の fallback 階層**を参照 (= 最終忠実版は user の Word 書き出し)
2. **Microsoft Word** AppleScript: 動くが罠多し — 変数 scope 罠 (`set theDoc to open ...` の戻り値が「変数定義されていない」 エラー) に加え **stale in-memory cache / cold-start 失敗** (= 詳細と対処は [`docx-pdf-stale-cache`](#docx-pdf-stale-cache))
3. **LibreOffice** `soffice --convert-to pdf`: 別途 install 必要、 mac では推奨しない
4. **pandoc** + xelatex: フォント設定地獄

**Pages.app 解法**:

```bash
osascript << 'OSAEOF'
-- /path/to/form.docx は Pages の container 内の copy (~/Library/Containers/com.apple.iWork.Pages/Data/tmp/<unique>/)。
-- container の外の file を activate なしで開くと、 見えない許可 dialog で missing value / -1712 になる (実測)。
-- docx-to-pdf.sh --pages はこの copy・背景起動・自分が起動した Pages だけ quit を内蔵
tell application "Pages"
    set theDoc to open POSIX file "/path/to/form.docx"
    delay 2
    export theDoc to POSIX file "/path/to/form.pdf" as PDF
    close theDoc saving no
end tell
OSAEOF
```

- `delay 2` は docx の Pages 内 layout 完了待ち (= 表組みや長文の場合)
- `close ... saving no` で Pages に「変更を保存しますか?」 ダイアログを出させない
- 出力 PDF は Pages の組版で render される (= Word docx と layout は厳密一致しない、 form チェック☑等は正常表示される)
- ⚠️ **Pages の layout 差は「見出し/表の重なり」 として出る — docx の不具合と誤認するな**: Pages は横並びの表 (= form の値テーブルと選択肢凡例テーブルが並ぶ官製様式等) を**重ねて配置**することがある。 これは Pages の組版 artifact で **docx 側のデータは正しい**。 PDF で「見出しが重なってる/崩れてる」 を見ても **docx を直す前に (1) docx の table セル値が正しいか確認 + (2) Word で render し直す**。 Word が綺麗なら docx は正しく原因は Pages → **docx を触らない** (= renderer artifact を追って docx を壊すな。 2026-06 §研究分野の「見出し重なり」 を docx 不具合と誤認しかけた RCA、 Word render はクリーンだった)。
- **PDF の作成元を metadata で確認**: `fitz.open(pdf).metadata['creator']` が `'Pages'` なら Pages 組版 (= 体裁非忠実)、 Word 由来なら空 or Word 名。 体裁問題を見たとき「何が render したか」 + reviewer 提出版が Pages 由来でないかを、 この 1 行で判別する。

⚠️ **Pages を使う前に [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) 必読**: docx→PDF は Word automation でも可だが stale / cold-start で頻繁に詰まる + Pages は layout が変わる。 最終忠実版・automation 失敗時の fallback 階層・PDF テキストでの中身検証は [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) にまとめた。

### <a id="docx-pdf-stale-cache"></a>Word docx → PDF AppleScript の二大故障: stale in-memory cache + cold-start 失敗

[`docx-to-pdf-pages`](#docx-to-pdf-pages) で Word AppleScript を「動くが罠あり」 とした、 その罠の中身。 docx を反復編集しながら Word で PDF 書き出す work-loop で **2 つの故障が独立に** 起きる。 ⚠️ どちらも [`docx-checkbox-content-control`](#docx-checkbox-content-control) の「XML 宣言由来の破損」 とは別物 (= こちらは zip も XML も健全、 docx 本体は正しい)。 なお **非同期 open → delay/sleep + quit を慎重に** は AppleScript で Office app を automation する一般則で、 Excel cell 書き ([`excel-osascript-cell-write`](#excel-osascript-cell-write) の -609 回避) も同根。

#### 故障 1: stale in-memory cache (= PDF だけ古い、 docx は正しい)

**症状**: docx をディスク上で編集 → Word で PDF 書き出すと **編集前の古い内容の PDF が出る**。 docx 本体は正しい。 **「XML を grep したら該当文字列は消えているのに、 書き出した PDF にはまだ残っている」 が決定的サイン**。

**原因**: Word が**前回 open したドキュメントを in-memory に保持**し、 osascript の `active document` がそのメモリ上の旧版を export する (= ディスクの新版を読み直さない)。 quit が中途半端 (= window だけ閉じてプロセス生存) だと特に起きる。

**正しい解法 — 毎回ちがう path で fresh open → その文書を export → PDF テキストで検証** (2026-09-15 改訂: 旧手順の `pkill -x "Microsoft Word"` は user の未保存文書ごと消し、 `active document` は user の文書を指しうるので廃止 = [`office-app-reset-guard`](#office-app-reset-guard))。 [`docx-to-pdf.sh`](../scripts/docx-to-pdf.sh) がこの形を実装済 = まずそれを使う:

- **stale の防御 = path を毎回変える** — staging の unique subdir ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir)) に copy して開けば、 Word の in-memory 版が「同じ path」 として当たらない。 Word を kill しない。
- reset は guard (`office-app-guard.sh reset word` = user の文書が無い時だけ quit) → 背景起動 (`launch word`) → `open -g -a "Microsoft Word" <staged docx>` (= shell open は cold start に強い、 `-g` で前面に出さない) → 文書一覧に staged path が出るまで待つ (`has-path`)。
- export は **`full name` が staged path に一致する文書**に `save as document i file name "<out.pdf>" file format format PDF` → `close document i saving no` (save as の syntax は Word version 依存 = pdf-visual-confirm と同 caveat)。

🔑 **検証は必ず「生成済み PDF のテキスト」 で回す** (docx でなく):

```python
import fitz
txt = "".join(p.get_text() for p in fitz.open("/path/to/out.pdf"))
assert "削除したはずの文字列" not in txt   # ← stale なら PDF にまだ残っている
assert "追記したはずの文字列" in txt
```

docx を検証して「正しい」 と確認しても、 export が stale なら PDF は古いまま。 stale を検出できるのは **PDF テキスト照合だけ** (= 削除に使った判定で docx を見るのは循環検証、 [`manual-review-required`](#manual-review-required))。

#### 故障 2: cold-start で AppleScript が active document を掴めない

**症状** (= 実エラー文字列):
- `missing valueは“save as”メッセージを認識できません` (= active document が `missing value` = ドキュメント 0 個)
- `active documentは“save as”メッセージを認識できません` / `…は“close”メッセージを認識できません`
- Word が「名称未設定」 等の**空ドキュメントを複数開いた**状態になり、 実 docx が active にならない

**原因**: Word が cold (= 起動直後 / 直前に kill した) のまま osascript を撃つと `open` が非同期で間に合わず、 active document が無い／空。 `open -a "Microsoft Word" file` の戻り値を変数に取る方式も cold 時に変数未定義系で死ぬ (= [`docx-to-pdf-pages`](#docx-to-pdf-pages) の「変数 scope 罠」 の実体)。

**正しい解法**: osascript 内で `open` せず、 **shell の `open -g -a "Microsoft Word" <file>` + 文書一覧に出るまで待つ** で warm-up を保証してから export (= 故障 1 の前処理と同じ)。

⚠️ **どうしても osascript 内で open する場合** (= 複数ファイルを 1 つの `tell` で loop する等) は 2 点を守る: **(a) `POSIX file (...)` の coercion は `tell application "Microsoft Word"` ブロックの外で評価する** — tell の内側で書くと Word に誤ルートされ `…変数は定義されていません` で死ぬ (= 変数 scope 罠の別形態)。 **(b) `open` の戻り値を変数に取らず**、 `activate` → `delay 3` (warm-up) → `open f` → `delay 5` → `set d to active document` で掴む (= cold-start で open の戻り値 binding は不安定)。 ただし結局 shell `open` + 別 osascript の方が安定するので、 osascript-内 open は loop 等で已むを得ない時だけ。

#### automation が続けて失敗するときの fallback 階層 (= 最終 PDF を automation に賭けない)

⚡ **reflex — 同じ automation を何度も叩き直さない**: cold-start / stale が 2〜3 回続いたら、 同じ手順の微調整 retry をやめて即 fallback に降りる (= 「次こそ通るかも」 で何十回も Word を起動し直すのは時間の浪費、 [`image-budget-exhaustion`](#image-budget-exhaustion) の image reflex と同型)。 中身は PDF テキストで検証済みなら、 PDF 生成手段は下記のどれでもよい。

1. ⭐ **最終・忠実版は user に Word で書き出してもらう** (= File ＞ 名前を付けて保存 ＞ PDF)。 レイアウト忠実、 automation 不安定さゼロ。 reviewer が Word の体裁を見る正式書類 (= 官製様式・決裁書類) はこれが確実。
2. **Pages export ([`docx-to-pdf-pages`](#docx-to-pdf-pages)) を automation fallback に**。 動くが **layout が Word と一致しない** (= 組版し直し)。 ⚠️ よくある懸念「Pages はデータを壊す」 は **PDF 書き出し用途では誤解** — **内容は保持され、 崩れるのは体裁だけ** (= re-typeset、 文字落ちではない、 docx 本体は read-only)。 だが官製様式では体裁差が問題になるので最終版には使わない。 ⚠️ **ただし PDF 書き出し限定**: Pages で開いて **docx として保存し直すと** content control / field code / コメント等の Word 固有機能が失われうる (= [`docx-checkbox-content-control`](#docx-checkbox-content-control) の checkbox 等) → **docx round-trip には使わない**。
3. 中身の machine 検証 (= 上記 PDF テキスト照合) は automation の成否と独立 → automation が死んでも検証は止めない。

⚡ **context-first reflex — 用件が「官公署様式の visual confirm」 なら最初から Pages 不可** (= 上記 reflex の前段、 2026-06 RCA で補強): ⚠️ **2026-09-02 訂正**: 旧記述は「mac default は Pages なので無思考で叩くと文脈に反する」 だったが、 **default は 2026-06-23 に Word 忠実版へ反転済** (= §入口の `docx-to-pdf.sh` 行が正本、 `--word` は現在 no-op)。 ∴ 引数なしで叩けば正式書類向けの経路に乗る — それでも **Pages を明示 (`--pages`) しないこと**が官公署様式での要点で、 以下の理由は有効 — 官公署様式・決裁書類は体裁が契約 → Pages の re-typeset で「見出し/表の重なり」 artifact が出る可能性 + そもそも reviewer は Word 体裁を見るので Pages 出力は提出にも目視確認にも不向き。 ① script を打つ前に「これは正式書類か?」 を 1 秒問う ② 正式書類なら `--word` を最初から付ける or fallback 1 (user の Word 書き出し / Word.app 目視) に直行 ③ docx が PW 暗号化なら automation はそもそも PW 入力 prompt にハマる → fallback 1 一択 (= [`docx-password-roundtrip-edit`](#docx-password-roundtrip-edit) からの誘導)。 origin = 2026-06 PW 暗号化 docx の visual confirm 場面で、 中身は python-docx readback + [`check-docx-integrity.py`](#docx-checkbox-content-control) で完全検証済なのに「画面で見たい」 欲求で default Pages を叩き、 cold-start を 3 回連続踏んだ後やっと fallback 1 (= 平文抽出 preview docx を Word.app open) に降りた RCA。 reflex を再活性化させたのは **「画面で見たい = PDF 化必須」 の誤等式** で、 実は user 目視確認は **Word.app で docx を直接開く方が早い** (= PDF 中継不要)。

origin: ある官製様式の docx 修正。 docx を直しても PDF が古いまま (= stale) → quit 不十分が真因 → `pkill` + fresh open で解消。 さらに Word が cold-start で `missing value` / 空ドキュメント複数の状態に陥り automation 不能 → Pages で代替 → 最終は user の Word 書き出しに委ねた。

### <a id="docx-tmp-sandbox-deny"></a>Word が触る docx は `/tmp` 配下に置かない (= sandbox grant 不能、 project 配下で扱う)

Microsoft Word は **macOS sandbox app** (= App Sandbox + TeamIdentifier `UBF8T346G9`)。 sandbox 外フォルダの docx を open しようとすると Word が独自の「ファイル アクセスを許可」 ダイアログ (= `<folder> という名前のフォルダーへのアクセス許可を必要としています`) を出す。 通常パス (= `$HOME` 配下の project dir 等) では grant が **security-scoped bookmark で persist** するので最悪初回 1 回。 ところが `/tmp` (= `/private/tmp`) は **grant が permanent化されず、 ダイアログの「アクセス権を付与」 ボタン自体が disabled の場合がある** (= folder 単位で macOS が `/tmp` を sandbox grant の対象として拒否する pattern が観察される)。 → 一度ハマると **その docx を Word で開けず、 automation も手動も詰む**。

**規律**: Word.app で `open` / AppleScript 駆動する docx は **input・scratch・round-trip 中間物・preview 抽出・repair 用 copy も全部 `~/<repo>/...` 等の project 配下に置く**。 `/tmp/` を docx の作業場所にしない。 加えて `/tmp` は macOS の定期 purge 対象なので作業中 file 消失リスクもある (= [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の窓復元ループ 二次災害源)。

**機械化**: [`scripts/docx-to-pdf.sh`](../scripts/docx-to-pdf.sh) の Word 経路は 2026-08-21 から **事前 grant 済み staging dir 経由が default** ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir)) なので、 `/tmp` 配下の input も copy されて通る (= 本節の規律は「Word に直接触らせる in-place 経路」 にだけ効く)。 staging が無効 (`--no-stage` / 環境で不可) で input が `/tmp/` または `/private/tmp/` 配下なら `⚠️ docx-to-pdf: input is under /tmp ...` を stderr に出して project 配下移動を促す (= warn のみで block しない、 user 判断)。 docx を新規生成する script も同様の reflex (= 出力先を project 配下に決める) で書く。

**既に `/tmp` で Word が開いてしまった file の救出**: Word で「名前を付けて保存」 → project 配下 (= sandbox grant が永続する path) → 以後は無音。 開いている file を外から `mv` / `rm` しない (= Word の resume queue に死んだパスが残ると、 次の Word 起動で「文書を開くことができません。 アクセス権がありません。」 ダイアログが queue 数だけ連続して出る、 詳細は [`docx-pdf-stale-cache`](#docx-pdf-stale-cache))。

origin: 2026-06 PW 暗号化 docx を `/tmp/<work>/` に展開して round-trip 編集していた session で、 ファイル目視のため Word.app が open ダイアログを出した時に**「アクセス権を付与」 ボタンが disabled で押せない** 状態を観察。 file 自体は disk に存在し ls 等 ですべて読めるが Word の sandbox layer から先には通せない構図。 規律違反は当 session 自身、 機械化反映と layer 1 hoist でこの場で固定。

### <a id="office-pregranted-staging-dir"></a>Office の「ファイル アクセスを許可」 dialog を設計で消す: 事前 grant 済み staging dir (= Office 自身の group container) 経由で変換する

[`docx-tmp-sandbox-deny`](#docx-tmp-sandbox-deny) の「project 配下なら初回 1 回」 は、 **案件ごとに新しい dir を切る運用では「初回 1 回 × 案件数」 が積み上がる**。 しかも dialog は GUI にしか出ないので、 remote から Mac を操作している時は見えも押せもせず、 AppleScript 側には `-1712` (AppleEvent timeout) としてしか現れない。 本節はこれを規律でなく**機構**で消す。

**機構 (実測 = macOS 13.7 / Office 16.101 と macOS 26.5 / Office 16.112 の 2 構成で同挙動、 下の注意 1)**:

- Word / Excel / PowerPoint は全て App Sandbox (`com.apple.security.app-sandbox` + `files.user-selected.read-write` + `files.bookmarks.app-scope`)。 folder 単位の grant は security-scoped bookmark として各 app の container (`~/Library/Containers/com.microsoft.<App>/Data/Library/Preferences/com.microsoft.<App>.securebookmarks.plist`) に溜まる。
- **dialog が出るのは「folder へ書く」 瞬間** (= PDF export / save-as)。 `open <file>` (LaunchServices) で渡した docx を**読む**だけなら新規 dir でも出ない (= file 単位の sandbox extension が付くため)。 ∴ 「開けたのに export で止まる」 が典型 signature。
- 3 app は entitlement `com.apple.security.application-groups` で **App Group container `~/Library/Group Containers/UBF8T346G9.Office/` を共有**しており、 その内側は sandbox profile の内側 = **grant 不要**。 実測: 新規 dir の docx を Word で開き PDF save-as → dialog + `-1712` / 同じ docx を group container 配下に copy して同操作 → **0.7 s で成功・dialog ゼロ**。 Excel も同型 (新規 dir → dialog + `-1712` / group container → 2.4 s 成功)。

**実装 (layer 1)**: [`scripts/lib/office-staging.sh`](../scripts/lib/office-staging.sh) (bash、 sourceable) + 鏡像 [`scripts/lib/office_staging.py`](../scripts/lib/office_staging.py)。 root = `<group container>/claude-office-staging/`、 1 実行 = `mktemp -d` の unique subdir (`<timestamp>-<pid>-XXXXXX`) に **basename を保って copy** → Office に開かせる → 出力を呼び出し元へ copy back → 成功時のみ subdir 削除 (失敗時は残す + `.source` に元 path = 診断用 provenance)、 7 日超の残骸は次回実行時に prune。 **呼び出し側 API は不変** — [`docx-to-pdf.sh`](#docx-to-pdf-pages) (Word 経路) / [`xlsx-to-pdf.sh`](#xlsx-to-pdf-script) (Excel 経路) / [`pptx-to-pdf.sh`](#pptx-to-pdf-powerpoint) (PowerPoint 経路) / [`affix-image-xlsx.py`](#xlsx-image-via-excel) (workbook + 画像の両方を stage、 post-condition を staged copy で検査してから atomic に書き戻し) が内部で使う。 新しく Office を osascript で駆動する script を書くなら同 lib を source する。 制御: `--no-stage` / `CLAUDE_OFFICE_STAGING=0` で旧 in-place 挙動、 `CLAUDE_OFFICE_STAGING_DIR=<dir>` で root 差し替え。 hermetic test = `scripts/lib/office-staging.test.sh` (bash 版と python 版の root 解決一致も検査)。 **fallback は黙らない**: root が作れずに in-place へ落ちる時 (= 予期せぬ理由 `mkdir-failed` / `not-writable` / `no-office`) は lib が stderr に `⚠️ staging: UNAVAILABLE (<reason>: <root>)` を出し、 `${XDG_STATE_HOME:-~/.local/state}/claude-office-staging/fallback.log` (env `CLAUDE_OFFICE_STAGING_LOG`) に 1 行 append する (= 呼んだ session が即気づく + 後続 session の検出器が拾える。 意図的な `--no-stage` / `CLAUDE_OFFICE_STAGING=0` は沈黙)。 理由の 1 語 = `office_staging_fallback_reason` / `office_staging.fallback_reason()`。 **検出器** = [`scripts/check-office-staging.py`](../scripts/check-office-staging.py): (A) root が今作れないか (live probe) + (B) log の未 ack entry を出し、 該当 0 件は沈黙 (= SessionStart / dashboard から呼ぶ前提。 呼ぶ配線とマシン別の実測記録の所在 〔`--fleet-note`〕 は各個人層)、 受領は `--ack`。 **新しいマシン・OS / Office の更新の後は `check-office-staging.py --e2e`** (前面で実行) = `$HOME` 直下の新しい dir に 1 頁の docx / xlsx / pptx を作って 3 wrapper を順に叩き、 app ごとに「`staging:` 行・PDF・頁数・本文の marker」 を 1 行で出す (dialog が出れば wrapper は timeout / `-1712` で落ちるので、 成功 = dialog 無し。 staging が使えない状態では走らない。 失敗した app は stderr 全文を残した probe dir の `<app>-stderr.txt` に置く — **1 行の要約や末尾の数行で切ると、 osascript の error の行が落ちる** 〔wrapper は error を先に出し、 その後に直し方を続ける〕)。 **後始末も見る** (`after=`): wrapper の後に app が AppleEvent に答えない、 または自分の staged copy が開いたまま (= staging は掃除済みで、 次の起動で「開けない」 が出る元) なら、 export が成功していても失敗にする。 実測: 長く起動していた PowerPoint で export は成功したのに、 その後 AppleEvent に答えなくなり、 閉じたはずの copy の窓と「新機能」 の窓が残った (原因は未分離)。 その時は app の窓を人が見る (quit / kill しない = [`office-app-reset-guard`](#office-app-reset-guard))。

**規則と強制**: wrapper 以外の経路 (手書き osascript・案件ごとの driver) も含めて staging の内側でしか Office に開かせない・保存させない。 in-place は PreToolUse hook が deny する → [`office-inplace-guard`](#office-inplace-guard)

**候補の採否**: (a) 自前 container — **採用 (group container)**。 per-app container (`~/Library/Containers/com.microsoft.<App>/Data/`) でも当該 app には効くが、 3 app を 1 root で賄える group container の方が実装が単純。 (b) 固定 dir を一度だけ手動 grant — (a) が通ったので default にしないが、 `CLAUDE_OFFICE_STAGING_DIR` override として**経路は残す** (= 下の macOS 15+ 注意の逃げ道)。 `/tmp` / Dropbox / CloudStorage 配下は候補外 (= grant 不能 / TCC)。

**副次効果 (= 設計上の bonus)**:
- Excel の export 経路は **開いた workbook を再保存する**ことがある ([`xlsm-macro-export-trap`](#xlsm-macro-export-trap))。 staging では copy が書き換わるだけで **原本は byte 一致のまま** (= `git diff` が汚れない)。
- unique subdir ゆえ Word の **stale in-memory cache ([`docx-pdf-stale-cache`](#docx-pdf-stale-cache)) が「同じ path の再 open」 で再発しない** (= 2026-09-15 から、 これが唯一の防御。 旧 full kill は user の文書を巻き込むので廃止 = [`office-app-reset-guard`](#office-app-reset-guard))。
- `/tmp` 配下の input も copy されて通る (= [`docx-tmp-sandbox-deny`](#docx-tmp-sandbox-deny) の規律は in-place 経路限定に縮む)。

⚠️ **注意**:
- **macOS 15 (Sequoia) 以降**は他 app の `~/Library/Containers` / `~/Library/Group Containers` への Terminal からのアクセスに App Data 保護 (TCC) が掛かると報告されている。 **実測 (macOS 26.5 / Office 16.112、 Apple Silicon)**: Claude Code desktop 配下の zsh からは `mkdir` + copy + Word / Excel export がすべて dialog ゼロで通った (= この経路では TCC は発火せず、 override 不要。 ただし TCC.db は読めないので「既 grant」 と「対象外」 は未分離、 Terminal.app 直下の zsh は未測)。 もし掛かる環境なら shell から root を作れず lib は空を返して in-place に fall back する (= 旧挙動 = dialog 復活、 signature = stderr に `staging:` 行が出ない)。 対処 = 一度だけ TCC を許可するか、 `CLAUDE_OFFICE_STAGING_DIR=~/.office-staging` 等を設定して**その dir を 1 回だけ手動 grant** する (= 候補 (b))。
- **staging root 自体を消さない**・**Office が開いている最中に subdir を外から消さない** (= Word の resume queue に死んだ path が残り、 次回起動で「文書を開くことができません」 が連発する、 [`docx-tmp-sandbox-deny`](#docx-tmp-sandbox-deny) と同じ機構)。 lib は「close してから cleanup / 失敗時は残す」 の順序でこれを守る。
- Word / Excel の「最近使ったファイル」 に staging path が並ぶ (= 無害、 驚かないため記載)。
- 本節は **Office sandbox 側**の dialog。 Claude Code 側の「作業ディレクトリ外の file を読みますか」 prompt は別 layer = [`claude-code-permissions.md`](claude-code-permissions.md) の `additionalDirectories` で扱う。

**診断 (dialog の正体を確かめる)**: `codesign -d --entitlements :- "/Applications/Microsoft Word.app"` で `app-sandbox` と `application-groups` を見る / grant の蓄積は上の securebookmarks.plist (python の `plistlib` で読める、 key = file URL) / dialog が画面に出ているかを script から読む方法と罠は [`macos-gui-app-automation.md#dialog-presence-probe`](macos-gui-app-automation.md#dialog-presence-probe)。

origin: 実測 (案件ごとに dir を切る運用で、 remote 操作中に dialog が押せず止まった)。 検証の記録 (新規 dir と group container × Word / Excel の 4 象限 + wrapper e2e) は個人層に置く。

### <a id="office-inplace-guard"></a>規則: Office に開かせる・保存させるのは staging の内側だけ (in-place は PreToolUse hook が deny)

**Excel / Word / PowerPoint に file を開かせる・保存させるのは、 wrapper でも手書きの osascript でも案件ごとの driver でも staging root の内側だけ** (2026-09-15 に機械で強制)。 文章だけの規則では、 staging 導入 (2026-08-21) 以前に書かれた案件ごとの driver を写した session が in-place で開き直し、 dialog が繰り返し出た (実測) — prompt に書かなくても既定で正しくなるよう、 次で固定する:

- **やり方 (= 楽な方が正しい)**: PDF 化 / 画像貼付は wrapper (`xlsx-to-pdf.sh` / `docx-to-pdf.sh` / `pptx-to-pdf.sh` / `affix-image-xlsx.py`)。 手書きの osascript は [`scripts/office-stage-run.sh`](../scripts/office-stage-run.sh) `<file> -- osascript fill.applescript {}` (`{}` = staged copy、 成功時に書き戻し。 出力は `{dir}/out.pdf` に書かせて `--out out.pdf=<dest>`、 AppleScript 側は path を literal で書かず `on run argv` で受ける)。 **新しく書く案件ごとの driver は helper を使う** (python = `from office_staging import Stage`、 bash = `source …/scripts/lib/office-staging.sh` + `office_stage_file`)。 旧い driver を写すときも、 まず export / 記入の部分をこの形に直す。
- **強制**: PreToolUse(Bash) hook [`hooks/office-inplace-guard.py`](../hooks/office-inplace-guard.py) が、 (a) inline osascript (heredoc 含む) で開く・保存する path の literal が staging root の外、 (b) `osascript <file>.applescript|.scpt` で script 内の literal か argv の path が外、 (c) Office を osascript / appscript / JXA で open・save する python / shell script (直接実行・`-c`・heredoc 含む) が helper を import / source していない、 (d) wrapper の `--no-stage` や `CLAUDE_OFFICE_STAGING=0`、 (e) Office app を名指しで止める command (`killall` / `pkill` / `kill $(pgrep …)` / inline osascript の quit = [`office-app-reset-guard`](#office-app-reset-guard)) を **deny** して上の直し方を返す。 通すもの = wrapper / `office-stage-run.sh` 配下 / staging root (と `CLAUDE_OFFICE_STAGING_DIR`) の内側 / 判定できない入力 (未解決の変数・読めない file = fail-open)。 配線 = [`hooks/settings-entries.json`](../hooks/settings-entries.json) (= 各マシンの `sync-hook-settings.sh` が次の session 開始 / pull で入れる)、 実効性 = `office-inplace-guard.py --canary` (本番の settings と install 済み hook がカナリアを deny するか = `ARMED` / `NOT ARMED` / `対象外`)。
- **例外の書き方**: in-place が本当に要る時 (例 = 原本そのものを Excel で再保存して cache を戻す) だけ、 script file の中か command の末尾 comment に **`office-staging: exempt <理由>`** (理由が空なら無効)。 grant は folder ごとに 1 回で済むが、 remote 操作中は押せない点を理由と照らす。
- **射程外 (既知の穴)**: `open -a "Microsoft Excel" <file>` (= 人が見る用途と区別できない) / import した module の中の駆動 / Makefile や別 tool 経由 / AppleScript 内で文字列を連結した path。 hook は事故を減らす網であって、 規則の home は本節。

### <a id="office-app-reset-guard"></a>規則: Office app の quit・kill・前面化は「自分のものだけ」 (reset は開いている文書を聞いてから)

**automation は、 user が開いている app・文書に quit / close / save / kill / activate をしない** (2026-09-15)。 旧 reset (= Excel を呼ぶ前に毎回 `quit` + sleep、 失敗したら `killall`、 Word は毎回 `pkill`) は廃止した。 未保存の book があれば `quit` は保存 dialog で script を止め、 kill は作業ごと消す。 `activate` と Finder の `open` は毎回 app を前面に出して user の手を止める。 本節が **Office での規則と機構**の home で、 他節の reset・復旧手順はここを指す。 app を問わない一般則 (quit の前に文書を聞く / 背景起動 / 起動しない probe / 前面を返す / 文書を path で指す) の正本は [`macos-gui-app-automation.md`](macos-gui-app-automation.md)。

**機構** = [`scripts/lib/office-app-guard.sh`](../scripts/lib/office-app-guard.sh) (bash の 1 実装。 python は `office_staging.office_app()` から同じ CLI を呼ぶ)。 4 wrapper (`xlsx-to-pdf.sh` / `docx-to-pdf.sh` / `pptx-to-pdf.sh` / `affix-image-xlsx.py`) と、 手書きの osascript を走らせる [`office-stage-run.sh`](../scripts/office-stage-run.sh) (= 拡張子から app を決めて command の前後に挟む) と、 python driver の `with Stage(<xlsx|docx|pptx>)` (= 入る時に app が未起動なら、 出る時に staged copy を閉じて空なら quit + 前面を返す。 driver 側は何も書かなくてよい) が使う。 どれも `CLAUDE_OFFICE_APP_GUARD=0` で無効:

- **reset** (`office_app_reset`、 旧「第 1 手 quit + sleep」 の置き換え): app に開いている文書 (`full name` + `saved`) を聞く。 全部が staging root の中の copy (+ 保存済みの起動用 book) なら、 自分の copy を保存せず閉じ、 **同じ osascript の中で数え直して 0 の時だけ** plain `quit` を撃ち、 終了を待つ。 staging root の外の文書・未保存の新規文書が 1 つでもある / 応答しない / dialog が quit を取り消した (-128) → **何もせず続行** (自分の copy だけを開閉する)。 `quit saving no` は使わない (= 数え直しをすり抜けた user の文書も保存 dialog が守る)。
- **前面に出さない**: 起動は `open -g -b <bundle id>`、 AppleScript に `activate` を書かない、 Word は `open -g -a "Microsoft Word" <file>`。 それでも前面を奪っていたら、 始める前の前面 app に返す (`office_front_remember` / `office_front_restore`、 user が途中で別 app に移っていれば動かさない)。
- **対象文書は path で特定**: `active document` / `active presentation` / `workbook 1` は user の文書を指しうる → `open workbook` が返す参照か、 `full name` が staged path に一致する文書だけを save / close する。 同じ path (Excel は同名 = 2 つ開けない) の文書が既に開いていれば、 開かずに止まる (= 開いていた方を「自分の」 として閉じると未保存の編集が消える)。
- **後始末** (`office_app_release`): この実行が起動した app だけ、 自分の copy を閉じた後に reset と同じ条件で quit (= 起動前の状態に戻す)。 もとから起動していた app は起動したままにする。

**wrapper 以外 (手書き osascript・案件ごとの driver) で reset したい時**:

```bash
G=~/Claude/claude-config/scripts/lib/office-app-guard.sh
bash "$G" state excel     # not-running / clear / user-docs <n> / unknown
bash "$G" reset excel     # clear の時だけ quit。 それ以外は何もしない (stderr に理由)
bash "$G" launch excel    # 背景起動 (launched=1 なら後で: bash "$G" release excel 1)
```

python は `from office_staging import office_app` → `office_app("reset", "excel")` (使い方の例は `office_staging.py` の docstring)。

**-1712 / -609 / -50 が続く時** (旧「第 2 手 killall」 の置き換え): `state` を見る → `clear` なら `reset` して再実行 / `user-docs` / `unknown` なら **user に「作業を保存して自分で終了 (⌘Q) してから」 を頼む**。 Claude は app 名指定の `killall` / `pkill` / 強制終了をしない。 唯一の例外 = **その session が自分で起動したと起動時刻で確かめた process で、 文書一覧に 0 と答えたもの**を PID 指定で終わらせる時 (例: hidden の dialog で `quit` が取り消され続ける)。

**実測** (macOS 26.5 / Office 16.112): Excel / Word / PowerPoint の `full name` は POSIX path (古い版の HFS に備えて guard は変換してから比べる)。 Excel は `/private/tmp/x` を `/tmp/x` と答える (= guard は揃えてから比べる)。 起動中の Excel に `activate` なしで book を開いても、 冷えた Excel を `activate` なしの `tell` で起動しても、 `open -g -a` で Word に docx を開かせても、 前面は動かない (= 案件ごとの driver は `activate` を消すだけで背景になる)。 **`open -j` (hidden) で起動すると、 開く失敗の警告 dialog まで見えなくなり、 `quit` が -128 で取り消されたまま誰も気づかない** → `-j` は使わない。 4 wrapper と `office-stage-run.sh` を実機で通し (前面は一度も Office に移らず、 文書の無い app だけが最後に quit)、 別の文書を開いた Excel では reset を省いて PDF を作り、 その文書を開いたまま残すことを確認。

⚠️ **wrapper や driver の source を Bash の heredoc (python / sed) で書き換えると [`office-inplace-guard`](#office-inplace-guard) の hook に deny される** (= 書き換える文字列に Office を開く AppleScript が含まれ、 実行と区別できない)。 source の編集は Edit tool で行う。

**検査**: [`scripts/lib/office-app-guard.test.sh`](../scripts/lib/office-app-guard.test.sh) (osascript / open を stub に差し替え = Office 不要: 未起動 / staged copy だけ / user の文書あり 〔保存済・未保存・名前だけの新規〕 / 応答なし / 確認と quit の間に文書が開かれた / dialog で取り消し / has-path / 前面を返す条件 / python の橋 + **wrapper に quit・kill・activate・`active document`・`workbook 1` が戻っていないかの lint** + macOS では `xlsx-to-pdf.sh` を stub の上で通す)。 AppleScript 本体の挙動は stub では検査できない = 上の実測が根拠。

**射程外**: 背景で動かしても Office 自身の dialog (修復・マクロ警告・サインイン) は前面に出ることがある (= 前面は返すが dialog は消さない)。

**Pages 経路 (`docx-to-pdf.sh --pages`)**: Pages は Office の group container に入らないので、 container の外の docx を `activate` なしで開くと、 見えない許可 dialog で `missing value` (-1700) / -1712 になる (実測、 Pages 14.5)。 wrapper は docx を **Pages 自身の container** (`~/Library/Containers/com.apple.iWork.Pages/Data/tmp/<unique>/`) に copy して背景のまま開き、 そこで export した PDF を持ち帰る (実測: dialog なし・前面は動かず)。 自分が起動した Pages だけ、 文書が 0 件の時に quit する。 container が無い環境では旧経路 (in-place + `activate`、 前面に出る) に落ちて stderr に ⚠️ を出す。 一般則 = [`macos-gui-app-automation.md#background-launch`](macos-gui-app-automation.md#background-launch)。

**強制**: Bash の command で Office を名指しで止める形 (`killall` / `pkill` の引数に Microsoft Excel/Word/PowerPoint、 `kill $(pgrep …)`、 inline osascript の `tell application "Microsoft …" … quit`) は [`office-inplace-guard`](#office-inplace-guard) の hook が deny して guard の reset を案内する (例外 = 理由つき `# office-app: exempt <理由>`)。 script file の中の quit は見ない (= guard 自身が数え直してから撃つ quit を止めないため) ので、 wrapper と driver の回帰は `office-app-guard.test.sh` の lint が止める。

### <a id="word-applescript-password-open"></a>Word.app の AppleScript で PW 暗号化 docx を開く / select/find が動かない罠

PW 暗号化された docx を Word.app で開く時、 user に PW prompt を出させず AppleScript から渡せる。 visual confirm を user に頼む際の手間を 1 段減らす。

**正しい syntax** (= 2026-06 確認、 `password document` parameter):

```applescript
tell application "Microsoft Word"
    activate
    open file name "/abs/path/to/encrypted.docx" password document "<PW>"
end tell
```

- `open POSIX file "..." with password protect "..."` は **syntax error** (= Word AppleScript dictionary に無い)、 `open file name ... password document ...` が正解
- 戻り値は `document <basename>` (= success のサイン)
- 同 syntax で連続 open する場合は `activate` を 1 回でよい
- ⚠️ 当然だが PW literal を AppleScript source に書く時は **leak guard** が効く layer か確認 (= 本リポ等 public は不可、 個人層 / private repo の script や 1 回限りの shell heredoc に留める)

**select/find/特定ページへ jump は AppleScript で不安定**:

- `tell active document to select` → `active document は "select" メッセージを認識できません` (= -1708)
- `tell selection to find object` → `find object of selection は "clear formatting" メッセージを認識できません`
- Word.app の AppleScript dictionary は Find 系オブジェクトの coercion が脆く、 cold-start に弱い (= [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) と同根)
- → **「特定シートだけ見せる」 用途では Find/select に頼らず [`docx-section-extract-preview`](#docx-section-extract-preview) で別 docx に抜き出す方が確実**

origin: ある PW 暗号化 6 シート様式の visual confirm で、 物理シートだけ見せたい → AppleScript で `tell active document to select` / `tell selection to find object` を試行 → 全 syntax で error → 関心 table のみ deepcopy で別 docx に抽出する pattern に切替で解決。

### <a id="docx-section-extract-preview"></a>機密書類の「必要なところだけ見せる」: 関心 table のみ平文 preview docx を生成して Word.app open

機密 / PW 暗号化された大型 form (= 多科目 / 多シート構成) で、 user に「自分の担当ページだけ目視確認したい」 と言われた時の確実 pattern。 [`word-applescript-password-open`](#word-applescript-password-open) の find/select が動かない代替経路。

**設計**: 関心 table を python-docx で deepcopy → **新しい平文 docx** に挿入 → preview として Word.app で open (= PW 不要)。 元の **提出用 docx は別ファイル**として PW 維持で保存 (= [`docx-password-roundtrip-edit`](#docx-password-roundtrip-edit))。 二本立てで「visual confirm = 平文 preview」 + 「提出 = 暗号化 final」 を分離。

```python
from docx import Document
from copy import deepcopy

src = Document('filled_decrypted.docx')   # 復号 + 記入済の作業 copy
new = Document()                          # 平文 / 空白テンプレ
new.add_heading('用紙X (関心領域) — preview / 平文', level=1)
new.add_paragraph('科目: 物理')             # 元 docx の前後 paragraph で「どの table か」 を user に示す
tbl_xml = deepcopy(src.tables[5]._element)  # 関心 table を deepcopy
new.element.body.append(tbl_xml)
new.save('preview_butsuri.docx')
```

**注意**:
- **preview docx は提出に使わない** (= 機密性 / 体裁 / 完全性が落ちる)。 必ず `提出用` と `preview` を明確に別名 (例: `*_記入済.docx` vs `preview_*.docx`) で保存
- preview は **平文** なので、 leak risk のある場所 (= 共有 cloud / 公開リポ) に置かない。 一時 work dir で完結させる (⚠️ 2026-09-02 訂正: 旧記述は「`/tmp/` 配下 or 元の private repo 配下」 だったが、 **docx を Word.app に開かせる経路では `/tmp` を作業場所にしない** = [`docx-tmp-sandbox-deny`](#docx-tmp-sandbox-deny) が preview 抽出も名指しで禁じている。 project 配下 or 事前 grant 済み staging dir を使う)
- Word.app で open する時は `open <file>` (shell) で十分 (= AppleScript の cold-start trap を回避)
- 既存 cell の paragraph 構造を deepcopy で持っていくので、 fill した値 (= 改行・font・spacing) も忠実に再現される

### <a id="docx-fill-xml-edit"></a>docx fill: `python-docx` で XML 直編集 (= 共通パターン)

研究費応募・申請書類で頻出する 「☐ チェックリストと placeholder の docx を fill して PDF 化」 パターン。 `python-docx` ライブラリよりも、 zipfile + `word/document.xml` の直編集が **runtime 軽量で確実**。

**typical docx form** の構造:

- ☐ (= U+2610) と ☑ (= U+2611) はテキスト文字。 単純置換可
- placeholder `＿＿＿＿＿＿` (= 全角アンダースコア繰り返し) は単一 `<w:t>...</w:t>` run に入っていることが多い
- 識別フィールド (= 氏名・所属・部署・日付) は `<w:t>氏名：＿＿＿＿＿</w:t>` のようにラベル + placeholder が同じ run、 もしくは `<w:t>氏名</w:t>` + `<w:t>：＿＿＿＿＿</w:t>` の 2 run 分割

**実装スケルトン**:

```python
import zipfile

with zipfile.ZipFile(template_docx) as z:
    files = {n: z.read(n) for n in z.namelist()}
xml = files['word/document.xml'].decode('utf-8')

# ☐ → ☑ (= 全置換、 または位置で選択置換)
# ⚠️ この素朴な文字置換が安全なのは ☐ が「プレーンテキスト」 の時だけ。
#    コンテンツコントロール checkbox (<w:sdt><w14:checkbox>) は状態同期が要る (別の実在 inconsistency) → docx-checkbox-content-control。
#    ※Word「破損」の確定真因は別物 = python-docx の XML 宣言形式 (docx-checkbox-content-control banner)
# 例: 19 個の ☐ のうち、 ある領域 (= 学生用 2 個) は ☐ 保持
boundary_start = xml.find('学生が研究代表者として応募')
boundary_end = xml.find('提出形式の確認')
out = list(xml)
for i, c in enumerate(xml):
    if c == '☐' and not (boundary_start < i < boundary_end):
        out[i] = '☑'
xml = ''.join(out)

# Placeholder 置換 (= <w:t>...</w:t> 単位)
xml = xml.replace('<w:t>＿＿＿＿＿＿＿＿＿＿＿＿</w:t>',
                  f'<w:t>{identity["name"]}</w:t>', 1)
xml = xml.replace('<w:t>所属機関：＿＿＿＿＿＿＿＿</w:t>',
                  f'<w:t>所属機関：{identity["org"]}</w:t>', 1)
# 月日: <w:t>年＿＿月＿＿日</w:t> のような複合 run
xml = xml.replace('<w:t>年＿＿月＿＿日</w:t>',
                  f'<w:t>年{month}月{day}日</w:t>', 1)

files['word/document.xml'] = xml.encode('utf-8')
with zipfile.ZipFile(dest_docx, 'w', zipfile.ZIP_DEFLATED) as z:
    for name, data in files.items():
        z.writestr(name, data)
```

**事前 dump 必須**: docx の XML 構造を必ず最初に `unzip -p form.docx word/document.xml | python3 -c "..."` で grep して確認。 placeholder が `＿` 何文字か、 ラベルと placeholder が同じ run か分かれた run かを事前に把握。 段落の一覧は `python3 ~/Claude/claude-config/scripts/lib/docx_paragraphs.py dump form.docx` (番号・自己終了・paraId・字) で出す = 正規表現で段落を切らない ([`docx-paragraph-split`](#docx-paragraph-split))。

### <a id="docx-paragraph-split"></a>docx の段落は共有の部品で切る (= 自己終了の空段落 `<w:p .../>` が記入行)

**症状**: XML 直編集で記入した 1 頁の様式が 2 頁にはみ出す / 記入行に書いたつもりの値が新しい段落として足される / 雛形と段落の数を比べても差が出ない。

**機構**: 様式の空の記入行は、 run を持たない自己終了の段落 `<w:p w14:paraId="…"/>` で書かれていることが多い。 その場で書く正規表現 `<w:p[ >].*?</w:p>` や `<w:p(?:\s[^>]*)?>.*?</w:p>` は、 開きの tag の `[^>]*` が末尾の `/` まで食べるので、 自己終了の段落を開きの tag と読み、 次の段落の `</w:p>` までを 1 つに抱き込む。 script の段落の一覧から記入行が消え、 記入の値を新しい段落として足すことになる。 段落の数も 1 つ少なく数えるので、 同じ正規表現で雛形と比べても差が出ない。 行の送りが固定の様式 (`<w:docGrid w:type="lines"/>`) では、 段落 1 つ・折り返し 1 つが 1 行ぶん頁を押し、 余りの行の無い雛形は次の頁へはみ出す。 textbox (`w:txbxContent`) の中の段落は外の段落の途中で閉じるので、 素朴な正規表現は外の段落も途中で切る。

**やり方**: 段落は [`scripts/lib/docx_paragraphs.py`](../scripts/lib/docx_paragraphs.py) で切る。 `top_level(xml)` = 重ならない外側の段落、 `replace(xml, {i: 新しい段落})` = 他の byte を保ったまま差し替える、 `counts(xml)` = 入れ物 (本文 / 表の cell / textbox) ごとの数、 CLI の `dump` = 番号・自己終了・paraId・字の一覧 ([`form-dump-first`](#form-dump-first) の docx 版)。 記入行は、 自己終了の段落を同じ `w14:paraId` の段落に置き換えて埋める (段落を足さない)。 足す run の `<w:rPr>` は隣の様式の run から写す ([`docx-new-run-rfonts-fallback`](#docx-new-run-rfonts-fallback))。 記入の後は [`diff-form-docx.py`](#diff-form-docx-detection) が段落の増加 (`PARA_ADDED`) と、 Word で描いた紙の頁・行のずれを止める。

**既に在る同じ形を探す**: `command grep -rnE '<w:p\[ >\]|<w:p\(\?:' --include='*.py' <repo を並べる>`。 見つけた script は、 その script を直す turn で部品に移す。

origin: 実測 (1 頁の様式を XML 直編集で記入し、 記入行が見えずに段落を足して 2 頁にはみ出した。 同じ形の正規表現が別の script にも在った)。

### <a id="docx-example-textbox"></a>docx 様式の記入例の textbox は、 AlternateContent ごとに文字をつないで探して丸ごと消す

**症状**: 様式に「青字は記入例」 のような注意書きの textbox (図形) が浮いている。 その文字で探して消そうとしても、 1 つの `<w:t>` に一致せず、 紙に残る。

**原因**: textbox は `<mc:AlternateContent>` の中に、 新しい Word が描く `<mc:Choice>` (`wps:txbx`) と、 古い描き手のための `<mc:Fallback>` (VML) の 2 つで書かれ、 中の文字は書式や校正の印で何本もの run (`<w:t>`) に分かれている。 1 つの `<w:t>` との一致や文字列の置換では見つからない。 Choice だけを消すと Fallback が残り、 古い描き手でだけ出る。

**直し方**: `<mc:AlternateContent>` ごとに中の `<w:t>` を全部つないだ文字で判定し、 当たったら AlternateContent を丸ごと (Choice と Fallback を一緒に) 消す。 消した後に Word で描き、 textbox が紙から消えたことと、 周りの様式の字が動いていないことを見る (`diff-form-docx.py` の描画の検査 = [`docx-layout-unverified`](#docx-layout-unverified))。

```python
import re
def drop_example_textboxes(xml, marker):
    out, pos = [], 0
    for m in re.finditer(r"<mc:AlternateContent>.*?</mc:AlternateContent>", xml, re.S):
        text = "".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", m.group(0)))
        if marker in text:
            out.append(xml[pos:m.start()]); pos = m.end()
    out.append(xml[pos:])
    return "".join(out)
```

⚠️ AlternateContent が入れ子になった様式では、 この非貪欲の一致が内側の閉じで切れる = 消す前に、 当たった件数と、 消す区画に本文の段落 (`<w:p>` の記入欄) が入っていないかを見る。

origin: 実測 (様式の記入で、 記入例の注意書きの textbox が文字の一致で消えずに残った)。

### <a id="docx-password-roundtrip-edit"></a>PW 暗号化 docx を編集して PW 維持で返す: msoffcrypto + python-docx round-trip 5 step

行政・学術・社内 配布の form が **「Word ファイルのパスワードを解除せず、 元のメールに添付返信」** を要求する場合の確実 pattern。 提出物として **PW 暗号化を維持したまま中身を書き換える** ための 5 step。

**前提**: `msoffcrypto-tool` 5.4 以降は `encrypt` mode (`-e` flag) を持つ (= 旧版は decrypt only だった)。 `pip show msoffcrypto-tool` で 5.4+ を確認。 PW は配布元 mail / 別送 mail / 関連 doc から取得 (= 本リポ等 public surface に literal を書かない)。

**5 step**:

```bash
# 1. backup + decrypt
cp form_encrypted.docx form_orig.docx          # 元 file を保全 (常に手元 backup)
msoffcrypto-tool -p "$PW" form_encrypted.docx form_decrypted.docx

# 2. python-docx で fill (= 別 file に書き出し、 decrypted は触らない)
python3 fill.py form_decrypted.docx form_filled.docx

# 3. 再暗号化 (= 同 PW で encrypt)
msoffcrypto-tool -e -p "$PW" form_filled.docx form_final.docx

# 4. roundtrip verify (= 再 decrypt → readback で内容一致 + XML 健全性)
msoffcrypto-tool -p "$PW" form_final.docx form_rt.docx
python3 -c "from docx import Document; d=Document('form_rt.docx'); ... # cell readback"
python3 ~/Claude/claude-config/scripts/check-docx-integrity.py form_rt.docx

# 5. visual confirm = user の Word.app 目視 (= [`docx-pdf-stale-cache`] の reflex 通り)。
#    関心セクションだけ抜き出した平文 preview は [`docx-section-extract-preview`]、
#    PW 付き open は [`word-applescript-password-open`]。
```

**step 2 (python-docx fill) の cell 編集 gotcha**:

- **既存 cell の paragraph 構造を温存** する: cell.text への代入は 1 paragraph に collapse して既存 formatting / 改行を壊す。 cell が複数 paragraph (= 散文 + 空行 + 散文 等) なら paragraph index で書き分ける
- **空 paragraph に文字を入れる**: `p = cell.paragraphs[i]; for r in list(p.runs): r._element.getparent().remove(r._element); p.add_run(text)` (= 既存 run を全削除 → 新 run 追加で formatting を維持)
- **新規行追加**: `cell.add_paragraph('text')` (= 既存 paragraph の後に追加)
- **複数行 cell をリセット**: 既存 paragraph を全削除 (`for p in list(cell.paragraphs): p._element.getparent().remove(p._element)`) してから `add_paragraph` × N

```python
# 例: cell に氏名 3 名を改行区切りで入れる (= 既存 paragraph リセット → 3 個追加)
cell = doc.tables[5].cell(2, 2)
for p in list(cell.paragraphs):
    p._element.getparent().remove(p._element)
cell.add_paragraph('氏名 A')
cell.add_paragraph('氏名 B')
cell.add_paragraph('氏名 C')

# 例: 既存 paragraph (= 空行プレースホルダ) の特定 index 行に文言を流す
lines = ['散文 1 行目', '散文 2 行目', '散文 3 行目']
for idx, line in enumerate(lines):
    p = cell.paragraphs[2 + idx]  # 0 = ラベル "【点検方法】"、 1 = 空、 2-4 = 記入領域
    for r in list(p.runs):
        r._element.getparent().remove(r._element)
    p.add_run(line)
```

**step 4 (verify) は print-blocker**: roundtrip readback で「自分が書いた内容と一致」 を確認し、 加えて [`check-docx-integrity.py`](#docx-checkbox-content-control) を pass させる。 暗号化済 docx は zip 直 grep が効かないため、 verify は **必ず再 decrypt 経由**。 失敗時に step 1 の `form_orig.docx` から再開できる (= backup 規律)。

**visual confirm の注意 (= 上の §[`docx-pdf-stale-cache`] context-first reflex を遵守)**:
- PW 暗号化 docx を `docx-to-pdf.sh` の **Pages 経路 (`--pages`)** に投げると cold-start + PW prompt の両罠に当たる → 最初から不可 (⚠️ 2026-09-02 訂正: 旧記述は「mac default (= Pages)」 だったが default は 2026-06-23 に Word へ反転済)
- 平文 [`docx-section-extract-preview`](#docx-section-extract-preview) を生成して Word.app で open する fallback 1 が確実
- final (= encrypted) を user に手渡したい時は [`word-applescript-password-open`](#word-applescript-password-open) で PW 付き open

origin: ある官公署様式 (= 担当者表 + 体制表 の 2 docx、 配布元から PW 別送) の記入返送。 form 構造は 6 シート (= 多科目分の table)、 自分の担当 1 シートのみ記入。 step 4 (roundtrip readback) で「点検方法の散文行が空 paragraph に流し込まれていない」 (= 私の paragraph index 取り違え) を 1 度検出 → 修正。 step 5 (visual confirm) で Pages cold-start を 3 回踏んで時間を浪費 → [`docx-pdf-stale-cache`] reflex に降りて平文抽出 preview pattern を確立。

### <a id="docx-python-docx-surgical-edit"></a>確定済 docx の外科編集: python-docx で run / 段落を直接いじる

[`docx-fill-xml-edit`](#docx-fill-xml-edit) は **template を fill** する zipfile+XML 文字列置換。 別軸として、 **既に確定・提出・承認済の docx に小修正だけ当てる** (= 校正・誤記訂正・1 段落追加) には python-docx の段落 / run API が読みやすい。

**原則 — source 再生成でなく docx を外科編集**: 承認 / 提出済の文書を generator の source から作り直すと、 **source が drift していて承認版と別物が出る**ことがある (= 出力が静かに変わり承認済の内容を壊す)。 小修正は docx 本体を直接編集する。 着手前に「この docx がその PDF の正本か」 を確認する (= docx 全文と PDF 全文を whitespace strip して一致を見る。 body 全走査は [`docx-guidance-deletion`](#docx-guidance-deletion))。

**run 単位の置換**: `insert_paragraph_before(text)` / `add_paragraph(text)` で作った散文段落は **単一 run** なので `for r in p.runs: r.text = r.text.replace(old, new)` が安全。 ⚠️ **置換前に run 構造を確認** — target が単一 run に収まっているか (複数 run に分割されていると replace が空振りする)。

**1 段落だけ狙う** (= 同じ boilerplate が複数段落にある時): その段落固有の token を併せて match し兄弟段落を巻き込まない。

```python
for p in all_paras:                                  # all_paras = body 全走査 (docx-guidance-deletion)
    if title_token in p.text and "同著者" in p.text:    # 題目 token で 1 段落だけ特定
        for r in p.runs:
            r.text = r.text.replace("同著者", correct_authors, 1)
```

**書式を保って段落を挿入** (= 見出しの直後に本文を追加): 既存本文段落を deep-copy して書式を継承し `addnext` で順序挿入する。

```python
import copy
from docx.oxml.ns import qn
ref = next(p for p in doc.paragraphs if "既存本文の特徴語" in p.text)       # 書式の手本
hdr = next(p for p in doc.paragraphs if p.text.strip().startswith("10."))  # 挿入位置 (見出し)
prev = hdr._p
for line in new_lines:
    newp = copy.deepcopy(ref._p)
    wt = newp.findall(".//" + qn("w:t"))
    wt[0].text = line; wt[0].set(qn("xml:space"), "preserve")   # ← 先頭空白を保つ
    for extra in wt[1:]: extra.text = ""
    prev.addnext(newp); prev = newp                              # 見出しの直後に順に挿入
```

⚠️ **挿入の idempotency gate は「挿入文の unique な lead 句」 で**判定する。 ゆるい substring (= 文書の別所にも在る語) で「挿入済か」 を見ると、 既存本文に誤 match して挿入を skip する (= 実際に踏んだ事故)。

**保存後**: python-docx で save したら [`docx-checkbox-content-control`](#docx-checkbox-content-control) の XML 宣言正規化を通す (auto-patch 済なら自動)。 ⚠️ **段落 / セル内容を削除する編集は空セル (段落なし `<w:tc>`) を生みうる** → save 後に `check-docx-integrity.py` ([`docx-empty-cell`](#docx-empty-cell) クラス8) を必ず通す。 PDF 化は [`docx-pdf-stale-cache`](#docx-pdf-stale-cache)、 検証は docx でなく **PDF テキスト**で回す (= 削除マーカーの不在・追記の存在を grep + 色 histogram)。 ⚠️ content 保全 verifier (= テンプレ差分照合) は **意図的に消した文字列を「欠落」 と flag する** — 想定どおりで regression ではない ([`docx-guidance-deletion`](#docx-guidance-deletion) 方向 B と同型)。

### <a id="docx-tracked-changes-redline"></a>他人の docx を変更履歴つきで直して返す — 直せる所は変更履歴、 本人しか決められない所はコメント

相手が書いた文書の原案 (docx) を確かめて返すとき、 直す点を本文に並べるより、 **変更履歴つきで直した file を返す**ほうが相手は楽 = 1 つずつ承諾・却下でき、 手元で並行して直していても取り込める。
相手にしか決められない点 (相手だけが知る日付・事実、 どの項目を残すか) は**コメント**にして該当の箇所に付ける。 変更履歴とコメントの作成者名は送る人の名にし、 コメントの文面は送る前に送る人に見せる (送る人の名で出る)。

**作り方** (XML を直接直す。 python-docx は変更履歴を書けない):

1. 受け取った file は信用しないデータ = 空の新しい dir に展開し、 symlink を消す (`unzip -q in.docx -d unpacked && find unpacked -type l -delete`)
2. run を結合する — Word は見える 1 語を複数の run に割るので、 文字列が XML で連続しない。 Anthropic の docx skill の `merge_runs.py` が使える
3. 直す文字列ごとに、 それを含む run が文書中に **1 つだけ**あることを確かめてから (無い・2 つ以上なら止める)、 run を「前 / 削除 (`<w:del>` の中は `<w:delText>`) / 挿入 (`<w:ins>`) / 後」 に割る。 4 つとも元の `<w:rPr>` を写す。 `<w:t>` の前にある子 (`<w:lastRenderedPageBreak/>` など) は最初の片にだけ残す。 `w:id` は文書中の他の id と重ならない値にする。 文字列の置換で XML を書くので、 対象に `&` `<` `>` が無いことも確かめる
4. コメントは comments.xml と関連の部品 (rels・content types) を作り (docx skill の `comment.py`)、 範囲の印 `<w:commentRangeStart/>` `<w:commentRangeEnd/>` と参照の run を `<w:p>` の直下に置く (run の中に入れない)。 語に付けるなら run を割って範囲をその語だけにする。 **コメントの位置を先に置いてから変更履歴を入れる** (同じ run を両方で割るときに位置がずれない)
5. 展開した dir の中で `zip -Xr` し直す

**確かめる** (変わったのは直した所だけ、 を示す):

- 変更を**すべて却下した表示の text = 元の file の text** (`pandoc --track-changes=reject -t plain` を両方に当てて diff)
- **すべて承諾した表示と元の差 = 意図した直しだけ** (`pandoc --track-changes=accept -t html` から段落・セルごとの text を出し、 行で diff)。 ⚠️ 表のある docx の `pandoc -t plain` は格子の表を空白で埋めた長い text になり、 それを `difflib.SequenceMatcher(autojunk=False)` で字ごとに比べると 2 分以上返らない (実測) = 行で比べる
- docx skill の `validate.py out.docx --original in.docx --author '<作成者名>'` (変更履歴の外で変わった字が無いか) と [`check-docx-integrity.py`](../scripts/check-docx-integrity.py)
- Word で開いて PDF にし ([`docx-to-pdf.sh`](../scripts/docx-to-pdf.sh)、 macOS は Word を staging 経由で動かす)、 挿入・削除・コメントが表示されるのを目で見る

**環境の罠**: docx skill の script は Python 3.10 以上と `defusedxml`・`lxml` が要る。 macOS の Command Line Tools の python3 (3.9) では helper の import で `TypeError` で落ちる ([`python-env.md#new-syntax-on-old-python`](python-env.md#new-syntax-on-old-python)) → 新しい python で作業用の venv を作り、 2 つを入れる。 skill が描画の確かめに使う LibreOffice (`soffice`) は macOS に入っていないことが多い → 上の `docx-to-pdf.sh` で Word に描かせる。

### <a id="docx-new-run-rfonts-fallback"></a>python-docx で新規 run を作る時は rFonts を明示する (= docDefault テーマフォント落ち → 様式フォント指定違反)

官製様式 docx (= 記載欄フォントを「MSゴシック 10.5pt」 等と**明示指定**し「書式設定は絶対に変更しない」 と書くタイプ) を python-docx で fill して提出したら、 受付側の書式 audit で**「記載欄のフォントが指定と異なる」 差し戻し**を受ける事故。 実事故 (= 推薦の様式、 記入本文のほぼ全部が指定外フォントで提出され、 差し戻しを受けて再送)。

**機構 — 新規 run はテーマフォントに落ちる**:

- 新規 `<w:r>` に `w:rPr/w:rFonts` が無いと、 描画フォントは **docDefaults → theme (`minorEastAsia`)** に解決される。 日本語 template の theme minor font は通常**游明朝** — 様式指定が MSゴシックならその瞬間に違反。
- **paragraph mark (`w:pPr/w:rPr`) の rFonts は新規 run に継承されない**。 Word UI で空段落に打鍵すると mark 書式が新規テキストに効くが、 **XML を直接生成する経路ではこの継承は起きない** (= 非対称)。 「cell の段落 mark に正しいフォントが付いているから大丈夫」 は嘘。
- 「template run の rPr を deepcopy して継承」 する fill 実装でも、 **空欄 data cell の典型 = 第 1 段落に run が 1 つも無い** → deepcopy 元が無く rPr 無し run が生まれる。 = fill した記入欄 (推薦者欄・自由記述本文) だけが指定外フォントになり、 様式由来の label / pre-fill は正しいままなので**目視では気づきにくい** (明朝 vs ゴシックの本文差は流し読みで素通りする) が、 チェック側は確実に見る。

**対策 = fill 後の enforce pass** (idempotent に書き、 driver に恒久実装する):

```python
from docx.oxml.ns import qn
FONT = "ＭＳ ゴシック"   # 様式指定フォント

def ensure_fonts(host):                    # host = <w:r> または <w:pPr>
    rPr = host.find(qn("w:rPr"))
    if rPr is None:
        rPr = host.makeelement(qn("w:rPr"), {}); host.insert(0, rPr)
    if rPr.find(qn("w:rFonts")) is None:
        f = rPr.makeelement(qn("w:rFonts"), {})
        for a in ("w:ascii", "w:eastAsia", "w:hAnsi"): f.set(qn(a), FONT)
        f.set(qn("w:hint"), "eastAsia"); rPr.insert(0, f); return 1
    return 0

def walk(p):                               # 全 run + paragraph mark
    n = sum(ensure_fonts(r._element) for r in p.runs)
    pPr = p._element.find(qn("w:pPr"))
    if pPr is None:
        pPr = p._element.makeelement(qn("w:pPr"), {}); p._element.insert(0, pPr)
    return n + ensure_fonts(pPr)
# doc.paragraphs + 全 table cell paragraphs + sec.header/sec.footer の paragraphs を全部 walk する
```

- **size (`w:sz`) は注入しない** (= docDefault の指定 pt をそのまま使う)、 **bold / underline を mark から継承しない** (= 削除済み記載例・赤字注釈の残置書式が mark に残っていることがあり、 継承すると本文が下線だらけになる)。 rFonts だけを埋める。
- **header / footer + 空段落の mark まで対象にする**: Word の PDF 出力は**空段落 (footer 末尾等) にも mark フォントで空白 glyph を emit** する。 本文を全部直しても、 footer の空段落 1 個が rFonts 無しだと **PDF 埋め込みフォント一覧に異種フォントが 1 個残り** (中身は不可視の空白 1 文字)、 Acrobat のフォント一覧を見る audit に「まだ直っていない」 と映る。

**機械 gate — PDF 埋め込みフォントの allowlist assert** (= 「見た目 OK」 の null protection、 決定論・1 秒):

```python
import fitz
doc = fitz.open(pdf_path)
fonts = {f[3] for f in doc[0].get_fonts(full=True)}   # 例: {'AAAAAC+MS-Gothic', ...}
assert all("MS-Gothic" in f for f in fonts), f"指定外フォント混入: {fonts}"
```

fill driver の verify 段 ([`pdf-mutation-verification-schema`](#pdf-mutation-verification-schema) の隣) に足す。 フォント指定のある様式では **page 数・text 照合と同格の必須 assert** — 違反は render 上ほぼ不可視で、 これが唯一の検出面になる。

関連: 継承の解決順は [`docx-guidance-deletion`](#docx-guidance-deletion) 落とし穴 a (= 色の style 継承) と同型の「効いている値は直接値と限らない」 系。 fill の共通 pattern は [`docx-fill-xml-edit`](#docx-fill-xml-edit)、 page 数側の制約は [`docx-pdf-page-compress`](#docx-pdf-page-compress)。

### <a id="docx-checkbox-content-control"></a>☐ チェックは「ただの文字」か「コンテンツコントロール」かを見分ける

> ⚠️ **2026-06-05 RCA 確定 (3 度の誤診の末 ground-truth で決着)**: Word「破損/開いて修復」の**確定真因は XML 宣言の形式**だった。 python-docx (lxml) が再シリアライズした OOXML パーツの宣言は `<?xml version='1.0' ... ?>` (**single-quote + LF**) になるが、 厳格な macOS Word (実証: 16.108) はこれを「このファイルは破損しています」と判定し開くたびにダイアログを出す。 Word 正規形 `<?xml version="1.0" ... ?>` (**double-quote + CRLF**) に揃えると解消 (= 実機 open で確定・内容不変)。 **fix = [`scripts/normalize-docx-decl.py`](../scripts/normalize-docx-decl.py)` FILE.docx`** (宣言のみ書換・idempotent)。 **python-docx で docx を save したら必ず通す**。 `check-docx-integrity.py` もこの single-quote 宣言を検出するよう更新済。 ⚠️ この症状は普遍でない (python-docx は通常 Word で開ける) が厳格 Word 個体で再現。 **以下の checkbox 節は「直す価値のある別の実在 inconsistency だが Word 破損の真因ではなかった」** として読む (= 当初 checkbox を真因と誤診 → ground-truth で反証 → 宣言が真因と判明)。 教訓: **決定論 check ✅ ≠ Word 受理、 最終 ground truth は実機 open** (= validator は必要条件であって十分条件でない)。
>
> **🔧 自動予防システム (恒久・推奨)**: 個別ファイルを後追いで normalize すると取りこぼす (= 2026-06-05 に filled-official だけ直して提出名 copy を取り逃し再発)。 根治は **save 時 source で clean にする**: [`scripts/docx_decl_patch.py`](../scripts/docx_decl_patch.py) が python-docx の `Document.save()` を wrap し保存のたび宣言を Word 形式へ自動正規化 (lazy import hook・content 不変・idempotent)。 [`scripts/install-docx-decl-patch.sh`](../scripts/install-docx-decl-patch.sh) (= setup.sh Step 9) が user site-packages に `.pth`+module を置き **全 python3 起動で auto-load** → 以後どの script が吐く docx も source で Word-clean (= 覚える必要なし・race-free・取りこぼし不能)。 **3 段防御**: ① 自動 patch (save 時, 主) / ② [`normalize-docx-decl.py`](../scripts/normalize-docx-decl.py) (既存 docx の後追い修正 CLI) / ③ `check-docx-integrity.py` (single-quote 宣言の検出 gate)。 ⚠️ 覆えるのは `.pth` が効く python3 (= 既定の user-site 有効な python)。 venv/別 python は ②③ で補完。

`☐ → ☑` の置換は **2 種類の ☐** で扱いが違う。 取り違えると **zip も XML も well-formed なのに Word だけが「このファイルは破損しています。 開いて修復しますか?」 を開くたびに出す** (= ある官製様式の RCA)。

| ☐ の種類 | 構造 | グリフだけ置換して良いか |
|---|---|---|
| **プレーンテキスト** | `<w:t>☐ ○○する</w:t>` のように `<w:t>` 内の素の文字 | ✅ OK (= [`docx-fill-xml-edit`](#docx-fill-xml-edit) の `xml.replace('☐','☑')` でよい) |
| **コンテンツコントロール checkbox** | `<w:sdt><w:sdtPr>…<w14:checkbox><w14:checked w14:val="0"/>…</w14:checkbox></w:sdtPr><w:sdtContent><w:r><w:t>☐</w:t>…` | ❌ **NG** — グリフだけ ☑ にすると `<w14:checked val="0">`(未チェック状態) と表示(☑)が**不整合**になり Word が破損判定 |

**症状**: 行政・学術の正式様式 (= Word で作られたテンプレ) は checkbox を **コンテンツコントロール**で実装していることが多い。 `w:t` 内の ☐ を文字置換しただけだと、 zip 整合・全 XML well-formed・関係参照 OK で構造監査を全部通過するのに Word の修復ダイアログだけが出続ける (xmllint では検出不能なスキーマ/コンテンツモデル層)。

**正しい fill** = グリフと一緒に親 `<w:sdt>` の `<w14:checked>` 状態も同期する:

```python
# python-docx で element-level に置換する場合
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
def sync_sdt_checked(tnode, val="1"):           # tnode = 該当 <w:t> element
    sdt = tnode.getparent()
    while sdt is not None and not sdt.tag.endswith('}sdt'):
        sdt = sdt.getparent()
    if sdt is not None:
        for chk in sdt.iter(f'{{{W14}}}checked'):
            chk.set(f'{{{W14}}}val', val)        # ☑ なら "1"、☐ なら "0"
# tnode.text = tnode.text.replace("☐","☑"); sync_sdt_checked(tnode, "1")
```

**出荷前 gate**: `~/Claude/claude-config/scripts/check-docx-integrity.py FILE.docx …` で checkbox 状態↔グリフ不整合 + bookmark 不均衡 + table grid 不一致 + 空 run + dangling r:id 等を **Word 不要・決定論的**に検出 (終了コード 1 で fail)。 fill pipeline の末尾に組み込むと「Word で開いて初めて破損が判明」 を防げる。

**既存の破損ファイルの確実な復旧**: Word 自身に修復させるのが bullet-proof — 修復ダイアログで「はい(開いて修復)」 → 内容が復元されて開く → そのまま保存し直すと正規の OOXML に書き直されてダイアログが消える (= 自作 pipeline 産で内容健全なら修復はロスレス)。 ⚠️ Word の「破損」判定/修復を **AppleScript で自動化するのは不安定** (= alerts-off auto-repair は復元 doc が generic 名で元パスに紐付かず save 困難、 修復ダイアログ検出も session state でブレる)。 自動検証に頼らず上記 gate (決定論) + 実機 1 回 open で確認する。

### <a id="docx-word-corruption-diagnosis"></a>Word が「破損」と言うが決定論 check は通る時の真因特定 (= 修復版との diff)

[`docx-checkbox-content-control`](#docx-checkbox-content-control)(XML 宣言)や [`docx-empty-cell`](#docx-empty-cell)(空セル)のように、 **zip も XML も well-formed・`check-docx-integrity.py` の gate も通過するのに macOS Word だけが「破損 / 開いて修復」を出す**ことがある。 Word の破損ヒューリスティックは非公開なので、 決定論 gate は **必要条件であって十分条件でない** ([`manual-review-required`](#manual-review-required))。 未知の破損モードの真因はこう特定する:

**① 壊れた版を退避 → Word に「開いて修復」させ別名保存 → diff** (= gold standard)。 Word の repair は破損トリガーだけを除去するので **repaired と broken の diff = トリガー**。 Word は computer-use で開く (or user に「開いて修復 → 別名保存」 を頼む — 「開くだけ」 の確認は自分でスクショするより user に聞く方が速い)。 ⚠️ **repair 前に broken のコピーを必ず取る** (repair で上書きされうる)。

**② Word は repair 時に全体を再シリアライズする** → 生バイト diff はノイズだらけ。 **構造的カウントで絞る**: part list / `[Content_Types]` / `<w:sdt>`・`<w:drawing>` 数 / **空セル数** / rels の Target。 broken と repaired で食い違う 1 点がトリガー。

**③ 要素カウントの delta が signature**: repaired が **段落 +N** = 空セル (Word が `<w:p>` を N 個補填 → [`docx-empty-cell`](#docx-empty-cell))。 他の delta は他トリガーを指す。

⚠️ **false-positive の罠 (実際に踏んだ)**: `etree.tostring(部分要素)` は、 その要素が使う名前空間を **毎回 `xmlns:` 付きで出力**する (fragment を standalone で well-formed にするため)。 これを「stored の `document.xml` に局所再宣言がある」 と誤読するな (2026-06-06 に「namespace 汚染が原因」 と誤診して時間を浪費)。 **局所再宣言の有無は raw stored バイトで** `<w:p xmlns` を grep して確認する (tostring した文字列でなく)。

**④ 特定したら決定論側に畳み込む**: トリガーを `check-docx-integrity.py` の新クラス + generator の予防 step に追加し、 同モードを二度と実機 open まで持ち越さない (= [`docx-empty-cell`](#docx-empty-cell) のクラス8 検出 / `ensure_cell_paragraphs` 補填はこの手順で生まれた)。

### <a id="docx-empty-cell"></a>空セル `<w:tc>`(段落なし)は Word 破損判定源 — 各セルに `<w:p>` を補う

OOXML は **全ての表セル `<w:tc>` が最低 1 つの block 要素 (`<w:p>` か `<w:tbl>`) を含むことを必須**とする。 python-docx で段落を削除したり form を fill した結果、 **段落の無い空セル** (`<w:tc><w:tcPr>…</w:tcPr></w:tc>`) が残ると、 **zip も XML も well-formed・grid 整合・宣言 double-quote・[`docx-checkbox-content-control`](#docx-checkbox-content-control) の出荷前 gate を全部通過するのに、 macOS Word だけが「このファイルは破損しています」** を開くたびに出す。 Word の「開いて修復」は各空セルに `<w:p>` を補って直す (= **段落数が +N される**のが決定的サイン)。

⚠️ **決定論 check の盲点だった** (2026-06-06 RCA): 宣言・bookmark・grid・空 run・dangling r:id は検査していたが **空セルは未検出**。 well-formed parse も通るため、 **Word の「開いて修復」版との diff で初めて「Word が +N 段落を空セルに補った」** と判明した = 真因。 [`manual-review-required`](#manual-review-required) の「決定論 ✅ ≠ Word 受理、 最終 ground truth は実機 open」 の生きた実例 (= 決定論チェッカに新検査を足して塞いだ)。

**検出 (決定論)**: `check-docx-integrity.py` クラス 8 — `<w:tc>` 直後が (tcPr のみ挟んで) `</w:tc>` の空セルを flag。

**fix (補填)**: 各空セルに最小の `<w:p>` を append する。 generator は save 直前に必ず通す。

```python
from docx.oxml.ns import qn
def ensure_cell_paragraphs(doc):
    n = 0
    for tc in doc.element.body.iter(qn('w:tc')):
        if not tc.findall(qn('w:p')) and not tc.findall(qn('w:tbl')):
            tc.append(tc.makeelement(qn('w:p'), {})); n += 1   # tcPr の後ろに空段落を補う
    return n
```

既存の破損ファイルは Word の「開いて修復」→上書き保存でも直る ([`docx-checkbox-content-control`](#docx-checkbox-content-control) の「既存破損の確実な復旧」)。 ただし repair 版は Word が全体を再シリアライズするので、 **編集途中なら ↑ の補填で直す方が edit を保てる**。

### <a id="docx-guidance-deletion"></a>docx form から記入要領 / ガイダンスを削除する: 構造は残す + content-control を見逃さない + 双方向検証

官製様式の docx を提出前に「記入要領 (= 各欄の評価基準・※注記・記入例) を削除」 する作業の落とし穴。 **「削除しすぎ」 と「削除し漏れ」 を同時に踏みやすい**。

**(1) 何を消し何を残すか — 境界**:
- **削除する = ガイダンス**: 各項目の評価基準 (「以下の観点から評価」 「Evaluation will be based…」)、 ※注記 (字数・ページ上限・記入例・「青字は提出時に削除」)、 予算欄の ※説明文。
- **残す = 様式構造**: フォームの識別見出し (= 「○○専用様式」)、 各 § 見出し【…】、 表ラベル。
- ⚠️ よくある両側エラー: 上部の**様式見出しブロックごと消す** (= 削除しすぎ) / 見出しは残すが**※注記を残す** (= 削除し漏れ)。 「見出しは残し、 ※注記だけ消す」 が正解。

**(2) 削除対象を grep するとき content-control / table / textbox を見逃さない**:

python-docx の `doc.paragraphs` は **本文段落しか拾わず**、 **表セル・テキストボックス・content control (`<w:sdt>`) 内のテキストを取りこぼす**。 官製様式はガイダンスを content control や表セルに埋めることが多く、 「`doc.paragraphs` で grep して 0 件 → 消えた」 が嘘になる (= 別 variant が content control 内に残存)。 ⚠️ さらに **header / footer part は body 走査 (`doc.element.body.iter`) の外** — 赤字注釈 (= 「注）Ａ４縦用紙１枚にまとめること。」 型の 「赤字は削除」 対象、 典型 `w:color=FF0000`) が **footer に刷られている**様式があり、 body だけ消して「全消し」 と主張すると footer の赤字が提出版に残る (2026-07-17 実事故、 同一様式の先行提出では削除済 = 前例との非対称も検出 signal)。 `sec.header` / `sec.footer` (per section) も走査対象に含める。 body 全体の `<w:p>` を走査する:

```python
from docx.oxml.ns import qn
def all_paragraph_texts(doc):
    # body 全体を走査 = 表セル・textbox・content control 内の <w:p> も拾う
    return ["".join(t.text or "" for t in p.iter(qn('w:t')))
            for p in doc.element.body.iter(qn('w:p'))]
```

**(3) 双方向検証を template を oracle にして PDF テキストで回す** (= 「✓ 全消し」 を自分の削除判定で言わない):
- **方向 A (削除し漏れ 0)**: 空テンプレに在るガイダンス文字列が、 提出版の **PDF テキスト**に 1 件も残っていない。 ⚠️ 削除に使った predicate で検証すると、 predicate が取りこぼした variant (= 複数形・※無しの項目名ガイダンス等) は検証も取りこぼす (= 循環、 [`manual-review-required`](#manual-review-required))。 **テンプレ由来の精密な署名文字列**で照合する。
- **方向 B (削除しすぎ 0)**: 自分が記入した内容 (= 残すべき本文) が PDF テキストに全保全。 折返しに強いよう distinctive な chunk で照合。
- 照合先が **docx でなく PDF テキスト**なのは [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の stale を貫通するため。

**(4) ガイダンスが「色」 で区別される様式 (= 青字=提出時削除) は、 色そのものを ground truth にする**:

官製様式は記入要領を **青字 (典型 `0070C0`)** で刷り「青字は提出時に削除」 と指示することが多い。 この削除を色で機械化するとき 2 つの落とし穴があり、 **両方を踏むと strip も検証も pass するのに青字が残る** (= 2026-06 JST 系様式の §予算記入要領 10 段落残存 RCA、 user が rendered 色を目視して発覚)。

- <a id="template-leftover-tracked-changes"></a>**落とし穴 0 — 配布の docx に、 様式を作った人の変更履歴が残っていることがある** (実測。 `word/document.xml` の `w:ins` / `w:del` / `w:rPrChange` / `w:pPrChange` を数えれば分かる): そのまま書くと、 記入した字に変更の線と色が付いて出る。 記入の前に承諾したのと同じ形にする = `w:ins` は中身を親に戻し (`w:rPr` の中の `w:ins` は消すだけ)、 `*PrChange` は消す。 `w:del` があるときは、 消してよい字かを読んでから決める。
- **落とし穴 a — 色は run 直接色とは限らず段落/文字 style 継承で来る**: python-docx の `run.font.color.rgb` は **直接 run 色しか見ず style 継承色には `None` を返す**。 §予算記入要領などは段落 style (例 `a0`) が `0070C0` を定義し run に `w:color` が無い → run 色だけ見る strip / 検証は **その青字を丸ごと素通し**する。 effective color を **run 直接色 → `rStyle` → `pStyle` の style 色** の順で解決する:

```python
from docx.oxml.ns import qn
BLUE = '0070C0'
def style_color_map(doc):                  # styleId -> 直接定義色
    m = {}
    for st in doc.styles.element.iter(qn('w:style')):
        rpr = st.find(qn('w:rPr')); c = rpr.find(qn('w:color')) if rpr is not None else None
        m[st.get(qn('w:styleId'))] = c.get(qn('w:val')) if c is not None else None
    return m
def eff_color(r, pstyle, smap):            # r=<w:r>, pstyle=段落の pStyle val
    rpr = r.find(qn('w:rPr'))
    if rpr is not None:
        c = rpr.find(qn('w:color'))
        if c is not None and c.get(qn('w:val')) not in (None, 'auto'): return c.get(qn('w:val'))
        rs = rpr.find(qn('w:rStyle'))
        if rs is not None and smap.get(rs.get(qn('w:val'))) == BLUE: return BLUE
    return smap.get(pstyle)                 # ← style 継承色。 ここを見落とすと青字が残る
```
  strip 方針: 全 run が effective 青の段落は**段落ごと削除**、 混在段落は青 run を黒 (`w:color val="auto"`) に **recolor** (= 削除でなく recolor = 重複見出し等の layout 破壊を回避)。

- **落とし穴 b — phrase 照合 ((3) 方向 A) は list に無い文言を見逃す**: テンプレ署名文字列での照合は **list に登録していないガイダンスを素通し**する (= list-based audit の implicit-scope 盲点)。 「色」 という意味属性は **属性そのもの = rendered 色で検証**するのが漏れない。 提出版 PDF の非黒 text span を 0 件要求する:

```python
import fitz   # PDF render の span 色は style 継承も解決済 (= Word が描いた最終色) → 落とし穴 a・b を 1 check で塞ぐ
blue = [s['text'] for pg in fitz.open(pdf) for b in pg.get_text('dict')['blocks']
        for l in b.get('lines', []) for s in l.get('spans', []) if s['color'] not in (0, None) and s['text'].strip()]
assert not blue, f"色付きガイダンス残存: {blue[:3]}"
```
  **一般則**: 色・構造など「意味を持つ属性」 の検証は、 **その属性自体を ground truth にする** (= proxy の phrase list や docx run 属性で代用しない)。 proxy 検証は proxy の盲点 (= list 外 / style 継承) をそのまま検証の盲点にする。

origin: 官製様式 docx の記入要領削除。 (a) 上部様式見出しブロックを過剰削除 → 復元、 (b) ※注記を削除し漏れ、 (c) `doc.paragraphs` 走査で content control 内の variant を取りこぼし「全消し」 と誤宣言、 (d) 青字記入要領を **run 直接色だけ見て strip** → 段落 style 継承の青字 (`a0`) を素通し + phrase 検証も list 外で pass → user が rendered 色を目視して発覚、 を反復。 テンプレ基準 + PDF テキスト + **PDF span 色** の検証で決着。

### <a id="form-guidance-color-residue"></a>xlsx form の記入要領は **条件付き書式**で赤い — font 色検査は空振りする

[`docx-guidance-deletion`](#docx-guidance-deletion) の xlsx 版。 **同じ「色付き記入要領の削除漏れ」 だが、 色の出どころが違うので検出方法が変わる**。 docx の落とし穴 a が「run 直接色でなく style 継承」 だったのに対し、 xlsx は **条件付き書式 (conditional formatting)** で来る。

**機構 — 様式作成者は placeholder を条件付き書式で宣言している**:

```
sqref='M38:R40'  type=containsText  text='日付選択'  dxf.font.color=FF9C0006
```

`FF9C0006` は Excel 標準スタイル「悪い」 の font 色 (= `rgb(156,0,6)`)。 つまり様式作成者は **「この欄にこの文字列が残っている = 未記入」 を機械可読な形で宣言している**。 記入すると文字列が消えてルールが外れ、 黒に戻る。

- ⚠️ **`cell.font.color` を見る検査は 0 件を返して素通りする** — セル自身の font は黒 (`theme 1`) のまま。 「赤いのに font は黒」 が正常な状態。 ここで空振りすると「赤字は無い」 と誤結論する。
- ⚠️ **同じ発行元の様式でも有無が割れる**: 実測で、 同一機関の出張・招聘様式 7 種のうち **5 種は CF ルールを持ち 2 種は 0 件**だった (= 該当セル数も 5-23 とばらつく)。 さらに `page_setup.blackAndWhite` が `True` の様式は色が紙に出ない。 ∴ **「隣の様式では問題にならなかった」 は前例にならない** (= 様式ごとに CF 有無 × blackAndWhite 有無 で 4 通り)。

**検出 — 2 段で見る** (`scripts/verify-form-guidance.py` がこの 2 段の実装):

| 段 | 何を見るか | 性質 |
|---|---|---|
| xlsx | CF の `containsText` ルール (dxf font が赤系/青系) の trigger 文字列が、 その sqref 範囲のセルに**実在するか** | **厳密**。 様式自身の宣言なので原理的に偽陽性が無い。 生成前に落とせる |
| PDF | 描画後の非黒 text span | heuristic。 CF を持たない様式・直接 font 色・図形内文字も拾う。 継承解決済 ([`docx-guidance-deletion`](#docx-guidance-deletion) 落とし穴 b と同じ理屈) |

```python
rule.text                      # ← containsText の trigger 文字列 (openpyxl が直接くれる)
rule.dxf.font.color.rgb        # ← 'FF9C0006' 等。 赤系/青系なら記入要領の宣言
for cr in cf.sqref.ranges:     # sqref は複数レンジを持ちうる ∴ ws[str(sqref)] では読めない
    for row in ws[str(cr)]: ...
```

**gate の噛ませ方 — 生成前と生成後の 2 点**。 xlsx 段は Excel を起こす前に落とせるので安い。 PDF 段は生成後にしか走れないので、 **temp PDF を検査してから最終成果物 path に書く** (= FAIL 時にリポへ半端な成果物を残さない)。

⚠️ **検出器であって修正器にしない**。 [`docx-guidance-deletion`](#docx-guidance-deletion) (1) のとおり「様式構造の見出しは残す / 記入要領は消す」 の境界判断は機械にはできない。 さらに **消すのが正解とも限らない** — placeholder が「単位表記」 を兼ねている欄 (例: `時` `分` に number_format `0\:` が付いている = 数値を入れると `9:` と表示される設計) では、 正解は「消す」 ではなく「**入れる**」。 機械は「N 個ある / どのセルか / trigger は何か」 まで出して人間に渡す。

origin: 出張様式の休講欄 (`日付選択` / `時限`) と会期時間欄 (`時` / `分`) を赤字のまま印刷。 最初に試した `cell.font.color.rgb` 検査が空を返して素通りし、 人の目視が唯一の gate だった。 同型の残置は同じ様式の以前の提出物にも在り、 「前例では問題なかった」 という確認自体が別書類を見ていた。

### <a id="erad-forbidden-chars"></a>e-Rad の使用禁止文字 (= 入力フィールド charset 制限)

e-Rad の long-textarea フィールド (= 研究目的・研究概要・経費根拠・役割分担等) は厳格な charset を強制。 以下は **エラーで弾かれる**:

| 禁止文字 | 例 | 置換 |
|---|---|---|
| 上付き・下付き数字 | `H₀` (U+2080) | `H_0` (= ASCII underscore + 数字) |
| ギリシャ文字 | `σ` `α` `μ` `β` | カタカナ「シグマ」「アルファ」「ミュー」 |
| 数学記号 | `×` (multiplication U+00D7) | `と` or `に` |
| 不等号系 | `≦` `≧` `≠` `→` | カタカナや日本語 |
| セクション記号 | `§` (U+00A7) | `第〜節` or `〜節` |
| エム・ダッシュ | `—` (U+2014) | `、` or ASCII `-` |
| 丸付き数字 | `①②③` | `(1)(2)(3)` 半角括弧 |
| ローマ数字 | `Ⅰ Ⅱ Ⅲ` | `I II III` (= ASCII) |
| 機種依存文字 | `㈱ ㈲` | `(株) (有)` |

xlsx 内部 (= 審査員が読む書類) は制限なし (= ギリシャ文字 / 下付き OK)。 制限は **e-Rad の textarea 経由でのみ**。 応募書類の draft 段階で禁止文字を排除しておくと、 xlsx と e-Rad textarea で writing convention の二重 maintenance が不要。

> 本節は**様式 fill 視点の禁止文字リスト（正本）**。 e-Rad 提出フロー全体（応募情報ファイル添付・研究分野の二系統・予算の年度配分・相違点欄・機関承認フロー・英語課題名の半角 ASCII 化）は [erad-submission.md](erad-submission.md) を参照。

### <a id="signature-not-stamp"></a>「署名」 要求は手書き署名 or 電子署名、 認印画像では不可

行政・学術 様式 (= 助成金応募同意確認書、 推薦書、 法的同意書等) で「**署名 又は 電子署名**」 「**本人が署名**」 と明記された欄に、 認印 (= 朱印 PNG) を貼っても reject される。 「電子署名 (e-signature)」 が広義に「電子的に署名処理されたもの」 と解釈されるため認印画像で代替できそうに見えるが、 実務上 reviewer は **手書き署名 (= scan された自筆画像) または 電子署名 cert 付き PDF** を期待する。

**関連手順** (= 署名 PNG を実 form に貼る周辺):
- docx の氏名欄に挿入: 下の python-docx 例
- **PDF 様式に overlay**: [`pdf-prefill-direct`](#pdf-prefill-direct) で位置特定 → [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation) で label cell に重ねない → [`signature-image-overlay-density`](#signature-image-overlay-density) で濃度 boost → [`pdf-mutation-verification-schema`](#pdf-mutation-verification-schema) で機械検証 → [`pdf-visual-confirm`](#pdf-visual-confirm) で目視

**対処**: 自筆署名 (= 紙に署名 → scan or タブレット → 透過 PNG) を準備して docx 氏名欄に挿入:

```python
from docx.shared import Inches
for p in doc.paragraphs:
    if p.text.startswith('氏名') and ('<surname>' in p.text or '＿' in p.text):
        p.add_run('  ')  # spacer
        p.add_run().add_picture(str(SIGNATURE_PNG), width=Inches(1.8))
        break
```

幅 1.8 inch (= ~4.5 cm) が標準的な「署名らしい」 サイズ。 0.5 inch だと縮小されすぎて読めない。

⚠️ **薄く / 細く見える時**: source PNG の antialias edge + 中間 alpha が原因で全 renderer で淡く出る (= 経路非依存)。 [`signature-image-overlay-density`](#signature-image-overlay-density) の PIL boost (= alpha × N + RGB pure black 固定) を `add_picture` 前にかけた temp PNG を渡せば docx 経路でも濃く出せる。

**認印 (= 朱印) との使い分け**:
- 「印 / 印鑑 / 認印」 が要求 → hanko PNG (= 朱印) で可
- 「署名 / 電子署名 / 本人署名」 が要求 → **signature PNG (= 手書き) 必須**

個人 user は事前に両方準備しておく (= 個人層 layer に置く)。

origin: ある公募の様式の氏名欄、 当初 hanko を挿入 → 「電子署名必要」 と事務担当者から電話指摘 → signature PNG に差替えて再提出。

### <a id="physical-seal-required"></a>紙原本要求の窓口では貼付電子印影は印刷しても拒否される (= 実押印が確実)

[`signature-not-stamp`](#signature-not-stamp) の「認印要求 → hanko PNG で可」 は **電子提出 / 電子印影が許される窓口に限る**。 「紙原本に押印して提出」 を求める事務窓口では、 xlsx/docx に画像で貼った認印 (= 朱印 PNG) を PDF 化・印刷しても **「電子的に貼った印影」 と見破られて差し戻される** ことがある (= 印刷された朱色は網点・エッジが本物の朱肉押印と異なり、 印影を見慣れた窓口は判別する)。

- **正攻法 = 実押印**: 印影欄は**空のまま印刷** → 紙に**実物の印を朱肉 / シャチハタで押す** (= 物理押印)。 最も確実でルール準拠、 かつスキャン加工より速い。
- **NG = 偽装**: 貼付電子印影をスキャン画像等で「本物らしく」 見せる路線は、 見破られると「偽装」 と取られ事務との信頼を損なう → 避ける。 電子提出が許される窓口でのみ「本物の朱肉押印を高解像度スキャン」 が正当な代替。
- **生成時の reflex**: 様式を openpyxl 等で生成するとき、 押印欄に印影画像を埋め込まず**空で出力**し、 印刷後の物理押印を前提にする (= そういう窓口は [`pdf-snapshot-xlsx-submission`](#pdf-snapshot-xlsx-submission) の通り提出本体も紙原本を要求しがち)。
- <a id="seal-image-detected-despite-craft"></a>**画像の作り込みでは解決しない (実測)**: 実物の押印を撮った写真から作った印影・印刷の色の校正・押すたびに変える変奏のランダム選択まで揃えた画像でも、 紙の窓口は「印刷の形式」 と見分けた。 見分けられた書類は窓口へ出向いて隣に押し直すことになり、 画像で出した書類の数だけ手戻りが一度に来る。
- <a id="hearsay-acceptance-is-not-policy"></a>**「画像でも通る」 を運用の根拠にしない**: 同僚の経験談・一度通ったという観察・窓口が何も言わなかったことは、 窓口の方針ではない (黙認は後で覆る)。 画像を運用にするのは窓口自身が書面で明示した時だけ。 明示が無いまま画像で出すなら、 覆った時に押し直す書類の一覧を出せるようにしておく (提出の記録に「画像で押した」 を残す)。
- **機械で押さない側に倒す形**: 様式 pipeline は印影を重ねずに押す頁と欄を列挙する ([`form-case-pipeline.md#seal-mode`](form-case-pipeline.md#seal-mode) の `physical`)、 印影の画像を引く道具は既定で止める、 メール添付の gate は例外なしで止める ([`#seal-artifact-marker`](#seal-artifact-marker) の代理印刷の例外を設定で閉じる)。
- **受理実態は組織・書類種・時期で変わる (= layer 3 routing)**: 実押印要求が緩む / 画像印影を事実上受理する運用に変わる組織も実在する。 本 slug の一般推奨 (= 実押印が最も確実) は不変のまま、 **自組織の「どの窓口で何が通るか」 は組織固有の運用知識なので個人層 (layer 3) に記録し、 実務ではそちらを優先する** (= 受理実態が変わったら layer 3 側を更新する。 本 slug を組織個別の実態で書き換えない)。

origin: ある学内事務窓口で、 出張様式に貼り付けた電子印影を印刷提出 → 「印刷された印影は不可、 紙に実押印を」 と差戻し。 同窓口は謝金様式でも「ハンコ画像貼付は不可、 紙に朱肉 / シャチハタ捺印した原本を」 と一貫 (= 署名だけでなく **認印も電子貼付不可** の窓口が存在)。

### <a id="signature-photo-to-transparent-png"></a>署名: 手書き写真 → 透過 PNG (raw → transparent、 [`signature-image-overlay-density`](#signature-image-overlay-density) の上流)

**症状/use case**: 手書き署名を**スマホ等で撮影した raw JPG/PNG** (背景に紙の陰・影・指・縁の暗部を含む) を form に重ねたい。 [`signature-image-overlay-density`](#signature-image-overlay-density) は**既に透過 PNG が手元にある前提**で濃度を調整するが、 raw photo を持っていたらまずここで透過 PNG に変換する (= 不在だった上流 step)。 ⚠️ **押印 (ハンコ / 朱印) の photo はここでなく [`hanko-digitization.md`](hanko-digitization.md) のフル pipeline** (= ベクトル化で鮮鋭化 13 倍 + かすれ合成 + 写真色転写 + variant 量産。 本 slug は署名向けの簡易しきい値系統で、 小さく写った印影に使うとボケる)。

**入力の特徴**: 自然光・蛍光灯下のスマホ撮影は (a) 紙白が灰色 (背景 RGB 200-230)、 (b) 影・縁の暗部 (背景 < 100)、 (c) インクは黒寄り (lum < 100)。 **そのまま輝度しきい値だけで ink 抽出すると影や指が ink と判定される** → 帯切出し (= ROI 限定) を入れる。

**4 step**:

1. **帯切出し (= ROI 制限)**: 撮影時の紙の中央・上 1/3 等、 署名が写る region に crop。 例 `band = im.crop((W*.14, H*.17, W*.76, H*.42))` (= 中央 ~60% 横幅 × 上 1/4 縦幅)。 ⚠️ ROI は撮影に依存 → 1 度開いて目視で決める (= 規約値なし、 fit-the-photo)
2. **輝度しきい値で ink 抽出**: `lum = 0.299*R + 0.587*G + 0.114*B` (= ITU-R BT.601)、 `lum < 120` の pixel を ink 候補とする (= 紙白 ~200 と inked black ~50-100 の中間)
3. **ink bbox に再 crop**: ink pixel の bbox を取り margin 18 px ほど付けて再 crop (= 帯切出しで漏れた周辺ノイズを最終除去)
4. **輝度ベース alpha 生成**: `alpha = clip((threshold - lum)/range * 255 * boost, 0, 255)` で**暗いほど不透明**な PNG を出す。 例 `(145-lum)/95*255*1.9` → lum=50 で alpha~255、 lum=145 で alpha=0。 RGB は 0 固定 (= 純黒)。 ⚠️ helper `pdf_form_fill.boost_signature_alpha` は**既に透過 PNG がある場合の濃度 boost** であり、 raw photo → 透過 PNG はカバーしない (= 本 slug が upstream)

**最小スケルトン**:

```python
import numpy as np
from PIL import Image

im = Image.open("sig.jpg").convert("RGB")
W, H = im.size
band = im.crop((int(W*0.14), int(H*0.17), int(W*0.76), int(H*0.42)))   # ROI: 撮影依存
a = np.asarray(band).astype(np.int16)
lum = 0.299*a[:,:,0] + 0.587*a[:,:,1] + 0.114*a[:,:,2]
ys, xs = np.where(lum < 120)
m = 18
sig = band.crop((max(0,xs.min()-m), max(0,ys.min()-m),
                 min(band.size[0],xs.max()+m), min(band.size[1],ys.max()+m)))
l = 0.299*np.asarray(sig)[:,:,0] + 0.587*np.asarray(sig)[:,:,1] + 0.114*np.asarray(sig)[:,:,2]
alpha = np.clip((145-l)/95*255*1.9, 0, 255).astype("uint8")
rgba = np.zeros((*l.shape, 4), "uint8")
rgba[:,:,3] = alpha
Image.fromarray(rgba).save("sig.png")
```

**ROI 値の決め方** (= 規約値なし): (1) raw を Preview / Read tool で開き目視 → (2) 「署名が写る矩形」 を縦横の比率で決める → (3) `band = im.crop((W*l, H*t, W*r, H*b))` の数値だけ書き換えて 1 回試行 → (4) 出力 PNG を開き ink の抜けを確認 → 不足なら ROI を広げる。 自動 ROI 検出 (= edge detection で紙の枠を取って中身を取る) は紙の影で誤検出多発、 N=1 のときは手動が速い。

**下流**: 出した `sig.png` がまだ薄ければ [`signature-image-overlay-density`](#signature-image-overlay-density) で alpha boost → 配置は [`pdf-prefill-direct`](#pdf-prefill-direct) + [`pymupdf-insert-text-baseline`](#pymupdf-insert-text-baseline)。 PDF anchor (氏名: 等) が CJK 互換字形で空振りなら [`pdf-text-match-nfkc`](#pdf-text-match-nfkc)。

### <a id="signature-image-overlay-density"></a>署名 PNG 挿入時の濃度 boost (= 薄い signature を濃く読ませる、 経路非依存)

**症状**: 自筆署名を scan した透過 PNG ([`signature-not-stamp`](#signature-not-stamp) で要求される手書き署名画像) を form に挿入すると、 **画面 + 印刷で薄く / 細く見える**。 元 PNG は antialias edge に灰色 RGB を持ち、 中間 alpha の pixel が多いため、 どの renderer (= fitz / Word / Pages / LibreOffice) も元より淡く composite する。 「自筆らしい濃さ」 が出ず reviewer に「薄印で読みにくい」 と判定されたり、 印刷で線が掠れる。 **問題は PNG file 自身の性質**ゆえ経路非依存 (= 修正は source PNG の前処理で行う):

- **PDF overlay**: fitz `Page.insert_image(rect, filename, keep_proportion=True, overlay=True)` ([`pdf-prefill-direct`](#pdf-prefill-direct) の image 版)
- **docx 埋込**: python-docx `run.add_picture(filename, width=Inches(N))` ([`signature-not-stamp`](#signature-not-stamp) の docx 例)
- 両者とも source PNG が薄ければ render 後も薄い

**対処**: PIL で 2 段階前処理した temp PNG を fitz に渡す:

1. **alpha channel × N boost** (= 半透明 pixel を不透明寄りに): `alpha *= 3.0` 程度、 255 で clip
2. **RGB を pure black に固定** (= alpha > 0 pixel の RGB を `(0, 0, 0)` に置換): antialias の灰色 edge を真っ黒へ。 元 PNG が黒インクの signature であれば情報損失ゼロ (= 「線の形」 は alpha が保持、 「インクの色」 は元々黒の意図)

⚡ **engine 化済 helper を使うのが既定路**: `pdf_form_fill.boost_signature_alpha(src_png, alpha_boost=3.0, force_black=True)` を呼ぶと下記 2 段階前処理 + 引数 validation (= `alpha_boost<0` で `ValueError`) + PIL/numpy 不在時の明示的 `ImportError` 案内が内蔵される。 返り値は `Path` で、 caller が `.unlink(missing_ok=True)` で cleanup する契約:

```python
from pdf_form_fill import boost_signature_alpha

sig_boosted = boost_signature_alpha(SIG_PNG, alpha_boost=3.0, force_black=True)
page.insert_image(SIG_RECT, filename=str(sig_boosted), keep_proportion=True, overlay=True)
sig_boosted.unlink(missing_ok=True)
```

以下は helper を**使えない context** (= 非 pdf_form_fill な docx 経路の直接挿入、 helper の外側で独自前処理が要る等) 用の equivalent fallback (= helper 内部の参考実装):

```python
from PIL import Image
import numpy as np
import tempfile
from pathlib import Path

def boost_signature(src: Path, alpha_boost: float = 3.0, force_black: bool = True) -> Path:
    img = Image.open(src).convert("RGBA")
    r, g, b, a = img.split()
    a_arr = np.clip(np.array(a, dtype=np.float32) * alpha_boost, 0, 255).astype(np.uint8)
    a_new = Image.fromarray(a_arr)
    if force_black:
        zero = Image.new("L", img.size, 0)
        out = Image.merge("RGBA", (zero, zero, zero, a_new))
    else:
        out = Image.merge("RGBA", (r, g, b, a_new))
    tmp = Path(tempfile.mkstemp(suffix=".png", prefix="sig_")[1])
    out.save(tmp)
    return tmp

sig_boosted = boost_signature(SIG_PNG, alpha_boost=3.0, force_black=True)
# PDF 経路:
page.insert_image(SIG_RECT, filename=str(sig_boosted), keep_proportion=True, overlay=True)
# docx 経路 (= python-docx):
# run.add_picture(str(sig_boosted), width=Inches(1.8))
sig_boosted.unlink(missing_ok=True)   # cleanup
```

- `keep_proportion=True` (PDF) / `width=Inches(...)` (docx) で aspect 比保持: signature は aspect 3-4:1 が典型 (横長)、 cell 横幅 / 段落幅に fit させると縦が自動で決まる
- BOOST 値: 1.0 = 原寸、 1.8 = ~80% 濃く、 3.0 = ほぼ全 alpha を 255 化 (= 完全不透明)。 線形に効くので段階的に上げる
- **判断 sequence**: BOOST 無しで 1 回作成 → 視覚薄ければ ×1.8 → なお薄ければ ×3.0 + force_black (= user feedback loop で iteration、 単発で確信できる metric は無い)
- ⚠️ **force_black=True の trade-off**: 完全均一の黒に揃うので、 reviewer が線の濃淡を「scan 由来の自然な手書き」 の signal として見る窓口では「digital 加工 = 電子貼付」 と看破される余地がある (= [`physical-seal-required`](#physical-seal-required) の signature 版類推)。 標準の 推薦書 / 同意書 / 一般 様式は経験的に問題ないが、 警戒窓口や法的契約で線質を見る reviewer が想定される場合は `force_black=False` で alpha boost のみ適用 (= antialias edge を grey で残して手書き痕跡保持)

**配置先 cell の特定**: signature 欄の rect は [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation) で正しく特定してから渡す (= label cell に overlay すると label と signature が重なり「様式改変 + 濃度 boost で更に label が読めない」 の二重事故)。

**検証**: [`pdf-mutation-verification-schema`](#pdf-mutation-verification-schema) を通せば「PDF を mutate した結果が想定通り」 が確認できる (= image stream +1 / text 不変)。 ⚠️ 濃さそのものは pixel 階調 metric では決めにくいので、 [`pdf-visual-confirm`](#pdf-visual-confirm) (= Preview で目視) + user OK が最終 gate。

origin: ある様式の signature overlay。 元 PNG (1000×278 px、 antialias edge 多数) を素のまま insert_image → user 「もっと濃く」 → alpha ×1.8 → user 「更に濃く」 → ×3.0 + RGB pure black で確定。 印刷した紙でも自筆署名と同等の濃度で読める。

### <a id="placeholder-trailing-underscore"></a>docx template の placeholder 末尾装飾 underscore の cleanup

**症状**: docx form template の placeholder (= `氏名：＿＿＿＿＿＿＿＿＿＿＿＿＿`) を python-docx 経由で置換 (例: 12 個の `＿` を name に) しても、 **末尾に 1〜2 個の trailing underscore run** が残る。 結果: `氏名: <提出者氏名>＿` のように半端な `＿` が残って見栄え悪化。

**原因**: 雛形が「装飾用 placeholder = 12 個」 + 「trailing 装飾 = 別 run の 1〜2 個」 で構成されている。 単純な `xml.replace('<w:t>＿＿＿＿＿＿＿＿＿＿＿＿</w:t>', f'<w:t>{name}</w:t>')` では 12 個 run しか置換されず、 trailing run が残る。 XML 上では:

```xml
<w:r><w:t>氏名：</w:t></w:r>
<w:r><w:t>＿＿＿＿＿＿＿＿＿＿＿＿</w:t></w:r>   ← 置換対象 (12 個)
<w:r><w:t>＿</w:t></w:r>                            ← 残る (装飾 trailing、 1 個)
```

**対処**: placeholder 置換後、 trailing run を別途除去:

```python
xml = xml.replace('<w:t>＿</w:t>', '<w:t></w:t>', 1)        # trailing 全角 1 個 (= 氏名後)
xml = xml.replace('<w:t>__</w:t>', '<w:t></w:t>')           # trailing 半角 2 個 (= 所属/部署後、 計 2 箇所、 全削除)
```

各 form template ごとに trailing pattern が違うので、 dump で全 `<w:t>` を出力して目視確認後に置換 pattern を確定。

origin: ある公募の様式で発覚 (= 「氏名: <提出者氏名>＿」 という末尾装飾 _ が user 視覚に悪い印象を与えると指摘) → 上記 cleanup を fill_forms に追加。 様式 2 は trailing 装飾を持たない雛形だったため変更不要。

### <a id="docx-pdf-page-compress"></a>docx → PDF の page count 圧縮 (= 余白縮小 + 行間 + 末尾空段落削除)

事務指定で「1 ページ / 2 ページに収める」 が要件の docx (= チェックリスト・同意書) は、 default レイアウト (= margin 0.5 inch、 line_spacing 1.0、 末尾空段落多数) のままだと自動的に複数ページに割れる。

**python-docx で行う 3 段階圧縮**:

```python
from docx.shared import Inches, Pt

# 1. Margin 縮小
for sec in doc.sections:
    sec.top_margin = Inches(0.3)
    sec.bottom_margin = Inches(0.3)
    sec.left_margin = Inches(0.4)
    sec.right_margin = Inches(0.4)

# 2. Line spacing 0.9 + 空段落の上下 spacing 削除
for p in doc.paragraphs:
    pf = p.paragraph_format
    pf.line_spacing = 0.9
    if not p.text.strip():
        pf.space_after = Pt(0)
        pf.space_before = Pt(0)

# 3. 末尾の連続空段落を削除 (= page break trigger の主因)
while doc.paragraphs and not doc.paragraphs[-1].text.strip():
    p = doc.paragraphs[-1]
    p._element.getparent().remove(p._element)
```

経験値:
- margin 0.5 → 0.3 inch で ~22pt (= 0.3 inch = ~22pt) ずつ vertical space 増加 (= 上下計 ~44pt)
- line_spacing 1.0 → 0.9 で 30 行に対し ~30pt 短縮 (= 1pt × 10% × 30)
- 末尾空段落 3 個 削除で ~36pt 短縮 (= 12pt × 3)
- 計 ~110pt 圧縮 → 2 page → 1 page を実現可能

これでも収まらない場合は font_size を 10pt → 9.5pt に下げる (但し可読性低下)。 **⚠️ ただし日本語 Word では font を下げても効かないことがある (次項)。**

#### ⚠️ font を下げても・行間を詰めてもページが減らない = 日本語 Word の行グリッド (snap-to-grid)

`<w:sectPr>` に `<w:docGrid w:type="lines" w:linePitch="N"/>` があると、 各行は **linePitch (twips、 ÷20 = pt) の grid に snap** され、 font を grid pitch 以下に縮めても **行高が固定**される (= font 10.5→9pt にしても 1 行 18pt のまま vertical space が一切減らない)。 日本語の官公署・学術様式 docx は大半がこの grid を持つので、 上の「font を下げる」 が **単独では効かない**。 line_spacing 変更も grid 下では無効。

```python
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
g = doc.sections[0]._sectPr.find(qn('w:docGrid'))      # 診断
print(g.get(qn('w:linePitch')) if g is not None else 'no docGrid')   # 360 → 18pt/行

def no_grid(p):                                         # 解法A(推奨): 本文段落だけ grid 解除 → 行高が font 追従に
    pPr = p._p.get_or_add_pPr()
    if pPr.find(qn('w:snapToGrid')) is None:
        e = OxmlElement('w:snapToGrid'); e.set(qn('w:val'), '0'); pPr.append(e)
# 解法B: doc 全体の linePitch を下げる (grid 自体を詰める = 全段に効くが様式ヘッダの行間も変わる)
```

**解法 A を回答本文の段落だけに適用**すれば、 ヘッダの表組み様式 (grid 維持 = 見た目不変) を保ったまま本文だけ圧縮できる。 font だけ下げて「効かない」 とハマるのが日本語様式の定番。

#### 表組み様式 (= 推薦書・調査票・同意書) 固有の 3 圧縮源

上の 3 段階 (margin / line_spacing / 末尾空段落) は doc 直下の段落向け。 表組み様式ではさらに:

- **行の明示 min-height (`<w:trHeight>`) + 行分割禁止 flag (`<w:cantSplit>`) の 2 属性は必ず**セット**で除去**: 雛形が回答欄行に空行ぶんの大きな min-height (例 224pt = ~7.9cm) を焼いている + cantSplit で「行境界で page split 不可」 を宣言していることがある。 min-height だけ除去しても cantSplit が残ると「現 page に fit しなければ行全体が次 page 頭に強制移動」 の判定が働き、 内容を圧縮しても overflow が消えない (= 推薦書の A4 1 枚 fit で実測: page 1 残 ~6cm < 行 min-height 7.9cm ゆえ全内容が page 2 に移動、 min-height 除去だけでは cantSplit が同判定を維持したため両方除去でようやく fit)。 **書式属性の変更**ゆえ「書式変更禁止」 制約と競合するが、 「A4 1 枚以内」 が hard 制約なら後者を優先 (= レンダリング上のフォント・段落 spacing・文字数・余白は不変、 ページ分割属性のみの除去で制約 trade-off が localized)。
  ```python
  from docx.oxml.ns import qn
  for row in table.rows:
      trPr = row._tr.find(qn('w:trPr'))
      if trPr is None: continue
      for tag in ('w:trHeight', 'w:cantSplit'):
          for h in trPr.findall(qn(tag)):
              trPr.remove(h)
  ```
- **セル内の空白回答段落**: 雛形は回答欄セルに手書き用の空段落を多数持つ → 記入後はそれが page を割る。 セル内の trailing 空段落を除去 (doc 末尾空段落除去と同型だが table cell 内、 ⚠️ cell は最低 1 段落必要なので content 段落は残す)。 **より積極的な pattern**: 空段落 N 個 pre-alloc された「回答欄」 cell に少数段落しか入れないケースでは、 cell の全 paragraph を削除して必要数だけ再生成する (= template の rPr/pPr は先頭 paragraph から採取して deepcopy、 `w:t xml:space="preserve"` で書く)。 pre-alloc 空 paragraph が残ると空行を占有し vertical space を無駄に食う。

#### 「推測で font 変えて再ビルド」 を繰り返さず fitz で実測ループ

各 iteration の効果を数値で見て、 font か margin か trHeight かを選ぶ (= 推測再ビルドの溶解を防ぐ):

```python
import fitz
d = fitz.open(pdf); print('pages:', d.page_count)
if d.page_count == 1:
    p = d[0]; blocks = [b for b in p.get_text('blocks') if b[4].strip()]
    last_y = max(b[3] for b in blocks)
    print('p1 末尾 y=%.0f / 下端余白=%.0f' % (last_y, p.rect.height - bottom_margin_pt - last_y))
else:
    print('溢れ:', d[1].get_text()[:80])   # 残り 1 行なら font/trHeight、 1 ブロックなら本文圧縮
```

#### 様式を編集する時の不変条件 (= 「様式 = 見た目が契約」 の page-fit 適用)

pre-fill 済み項目・本文テキスト・様式の表構造は**触らず書式だけ**変える ([`office-automation-principles.md`](office-automation-principles.md))。 編集後は **本文の文字数が変わっていない** (`cell.text` の len 比較) + pre-fill 項目が全部残っている、 を機械検証してから PDF 化・[`pdf-visual-confirm`](#pdf-visual-confirm)。 ⚠️ [`check-docx-integrity.py`](#docx-checkbox-content-control) が `table#N row#M: 論理列数 X ≠ gridCol Y` を出しても、 **元雛形でも同じ警告が出るなら横 merge 様式由来の benign** (= 自分の編集が壊したのではない) — 必ず元雛形と比較してから判断する (= 横 merge した row の論理セル数が gridCol より少ないのは正常)。

origin: ある公募の様式 2 つをそれぞれ 1 page ずつ減らすのを上記 3 段階で達成。 推薦書様式 (A4 1 枚厳守の表組み docx) を 2→1 page = font 9pt + 行間圧縮が **docGrid linePitch=360 で全く効かず**、 本文段落の snapToGrid 無効化 + trHeight 除去 + セル内空段落除去で解決 (= docGrid 段・表組み 2 圧縮源の動機)。 **別の推薦書 (同系統様式)** で trHeight 除去だけでは overflow 消えず、 `w:cantSplit` (= 行分割禁止 flag) も並存していたのが根 → 両方除去で fit (= 3 圧縮源の 1 番目に cantSplit を追加。 min-height 単独 fix の見落としは trap になりやすい)。

---

## <a id="tts-review"></a>提案書を音声で確認 (macOS `say` で TTS)

**→ 本節は [`tts-review.md`](tts-review.md) へ MOVE (2026-07-10)** — 音声読み上げ校正は form fill と独立の topic (= 任意の長文に効く) のため単独 file に切り出した。 `say` の voice 選択 / WPM / 数式記号・英略語の読み替え前処理 / self-review の使い所は移動先が正本。

---

## <a id="common-discipline"></a>共通の規律

### <a id="dump-cell-structure-first"></a>xlsx 内部の cell 構造を **常に最初に dump** する

書き込む前に必ず構造 (= cell + alignment + merged + validation) を dump して把握する (= 推測で `B6` に書いたら実際は `B6:I6` merged で input は `B6` だけ、 等を防ぐ)。 **method・dump コードは [`form-dump-first`](#form-dump-first) が正本** (= 本 common-discipline はこの規律への index で、 ここでは再掲しない)。

### <a id="char-limit-formula-check"></a>字数制限は cell 末尾の formula で常時確認

form template が `=LEN(A3)` のような counter cell を持っていることが多い。 fill 後に該当 cell の値を読んで `0 < count <= limit` を assertion する pipeline にする。

### <a id="visual-check-by-user"></a>user 視覚確認は computer-use ではなく user に依頼

GUI 確認は MCP round-trip より user の直接視認が **常に速い**ので、 xlsx の render 視覚確認は computer-use で自動化せず user に依頼する (= Claude は xlsx の render を直接観察できない、 [`claude-cannot-observe-render`](#claude-cannot-observe-render))。

---

## <a id="label-vs-input-antipattern"></a>**label vs input row anti-pattern** (= 様式 改変 の主因)

行政・学術 様式 xlsx の頻発バグ。 **記入前に必ず読む**。 ⚠️ 様式改変の主因はもう 2 系統ある: (a) **openpyxl の save が既存 textbox/shape を破壊** ([`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings))、 (b) **PDF 様式で label cell に値・画像を overlay** ([`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation) = 本節の PDF 版、 同型の認知盲点で xlsx 行構造でなく PDF cell 構造に現れる)。 label 上書き (本節) と併せて様式改変の三大主因。

### <a id="label-input-structure"></a>構造

日本の公的 様式 xlsx は section ごとに以下の 2 行 pair で組まれる:

```
Row N:    "<セクション名>の必要性" / "<セクション名>の明細"   ← pre-printed LABEL
Row N+1:  (空白、 列方向に merged)                        ← 記入位置
```

例 (= ある公募の様式 1 研究計画調書):

| 行 | 内容 | role |
|---|---|---|
| 9  | "総計" | label |
| **10** | **"設備備品費、消耗品費の必要性"** | **label (pre-printed)** |
| 11 | (empty, A11:G11 merged) | **input — 記入はここ** |
| 18 | "謝金、旅費の必要性" | label |
| 19 | (empty) | input |
| 28 | "その他の必要性" | label |
| 29 | (empty) | input |

### <a id="label-overwrite-bug"></a>典型バグ (= 様式改変)

label cell に narrative を直接書き込んでしまう (= overwriting the pre-printed label)。

**原因 (= reflexive form-fill)**:
- label テキストが「section title なので、 ここに content を書け」 と読めてしまう
- 真の入力行 (N+1) は empty に見えて「未使用 cell」 と誤解する
- Excel は label vs input を視覚的に区別する style 付けをしない (= 同じ font、 同じ border)
- merged input cell が大きく開いていても「装飾の空き」 にしか見えない

**実害**:
- 提出後に審査機関 (= 大学事務等) から 「**①様式の改変**」 として差戻し
- ファイル単位の reject や再提出処理コスト
- ある公募で 提出者が同 pattern で複数箇所に発生、 所属機関の事務担当者から指摘で発覚。 提出者申告では prior form fill でも同 pattern を起こしていた (= 再発 pattern)

**PDF 版** (= 同型の認知盲点が PDF cell 構造で発火): PDF 雛形では label と data が「縦並び 2 行」 でなく「label cell + 隣接 data cell」 の**横並び 2 cell 構造**で組まれ、 label cell に書かれた「○○欄/(自筆にて記載)」 等の指示文を data field と reflex 判定して **画像/値を label cell に overlay** する事故が起きる。 真の data cell は隣接の text ゼロ cell。 判別手順 + assertion gate は [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation)。

### <a id="diff-form-xlsx-detection"></a>機械的検出: `diff-form-xlsx.py`

`claude-config/scripts/diff-form-xlsx.py` で雛形と提出版を全 cell diff し、 label 上書きを検出。

```bash
python3 ~/Claude/claude-config/scripts/diff-form-xlsx.py \
    /path/to/filled.xlsx \
    /path/to/template.xlsx
```

- **`LABEL_OVERWRITE`** (= critical): 雛形に「〜の必要性 / 〜の明細 / 〜について」 等の label-like text があり、 提出版がそれを別 text で上書き
- **`LABEL_DELETED`** (= critical): label が空になっている
- **`INPUT_FILLED`** (= info): 雛形 empty → 提出版 fill (= 正常)
- **`VALUE_CHANGED`** (= info): その他の変更 (= placeholder 置換等)

critical 検出時は exit code 1。 提出前 / commit 前に必ず実行する pipeline にする。

label 判定は heuristic で suffix 一致 (= `の必要性 / の明細 / について / の内容 / の確認 / の有無 / の状況`)。 新しい雛形で別 suffix が現れたら script の `LABEL_SUFFIXES` に追記する。

⚠️ **盲点: 比較基準のテンプレ自身が記入済みだと、 残骸が見えない**。 diff は「両 file で違う cell」 しか出さないので、 **テンプレに他人の記入値が残っている場合、 自分が触らなかった cell の残骸は filled 側にもそのまま在って diff に現れない** (= 他人の氏名・金額が新規書類に混入したまま全検証 pass する)。 → テンプレを使う前に [`template-provenance-check`](#template-provenance-check) で素性を確認するのが上流対策。

### <a id="diff-form-pptx-detection"></a>機械的検出: `diff-form-pptx.py` (= pptx 様式の記入ミス)

pptx の様式は、 見出しも記入欄も同じテキストの図形なので、 script が見出しを上書きしても例の字を残しても正常に開ける。 [`diff-form-pptx.py`](../scripts/diff-form-pptx.py) `<記入> <様式> --fields <記入欄の図形の名前,…>` が、 図形の消失・増加・移動、 記入欄でない字の変化、 表の見出しの変化、 様式の例・ガイドの字の消し残し、 決まっていない印 (★・〔 など) の残りで exit 1 になる。
図形の名前は `--list <様式>` で出す。 使わない ✓ を消すのは `--may-vanish <名前の頭>`、 長い題で欄を広げたときは `--may-move <名前>` で名指しする (名指ししない移動は止まる)。 字のはみ出し・重なりは見ない = PDF にして頁の画像を見る ([`pptx-to-pdf-powerpoint`](#pptx-to-pdf-powerpoint))。

### <a id="diff-form-docx-detection"></a>機械的検出: `diff-form-docx.py` (= docx 様式の記入ミス)

`diff-form-xlsx.py` の docx 版。 Word 様式 (表紙・申請書) には記入チェックの機械層が無く、 **人間が PDF を render して「見た」 のにミスが素通りする** (= 自分が記入した所だけ見て、 審査員視点の空欄・上書き・配置崩れを見ない)。 blank 様式と記入版を渡して検出する。

```bash
python3 ~/Claude/claude-config/scripts/diff-form-docx.py \
    /path/to/filled.docx /path/to/blank.docx [--strict]
python3 ~/Claude/claude-config/scripts/diff-form-docx.py --selftest
```

- **`LABEL_OVERWRITE`** (= HARD, exit 1): 表セルの blank ラベルが別 text に**置換** (= どちらも相手を含まない)。 = 表紙の**ラベル欄に値を書き込む**バグ (例: 生年月日を「年令」 ラベルセルに入力 → 縦潰れ)
- **`LABEL_DELETED`** (= HARD): blank ラベルセルが記入版で空
- **`HEADING_VANISHED`** (= HARD): 構造見出し (`（N）` / `N．`) が記入版から消失 (= off-by-one 記入等で見出しを clobber)
- **`BULLET_EMPTY`** (= surface): 箇条書きプレースホルダ「・」 が空のまま (= 「・・・」 のセクション丸ごと未記入)
- **`EMPTY_LABELED_COL`** (= surface): ヘッダ非空の列が全データセル空 (= 「年月」 等の labeled 列を空のまま)
- **`LABEL_PARTIAL`** (= info): filled が blank ラベルの部分集合 (= ラベルを行分割等で再構成、 意図的なら無視)
- **`INPUT_FILLED`** (= info): blank empty → fill (= 正常)
- **`PARA_ADDED`** (= HARD): 本文 (と textbox) の段落が雛形より多い。 自己終了の空段落を 1 段落として数える ([`docx-paragraph-split`](#docx-paragraph-split))。 伸びる前提の文書 (調書の本文など) は `--allow-added-paragraphs` を付けると `PARA_GREW` (surface) に回り、 描画の検査は続けて回る
- **`PARA_GREW`** (= surface): 表の cell の段落が雛形より多い (cell に複数行を書くのは記入の普通の形 = [`docx-password-roundtrip-edit`](#docx-password-roundtrip-edit) の `cell.add_paragraph`)。 行が伸びて頁を押せば描画の検査 (`PAGE_ADDED` / `LAYOUT_SHIFT`) が止める。 行の高さが固定の表では何も動かずに字が切れるので、 描いた紙で見る (その様式の道具が切れを検査するならそれも)
- `LABEL_OVERWRITE` は選択の印 (○ ■ ☑ …) を label の途中に入れた形 (「連絡　／　○面談」・□ → ■) を上書きと読まない
- **`FONT_MISMATCH`** (= HARD): 記入で足した・変えた run の英字・数字の実効の font (run → style → docDefaults → theme) が、 雛形のその段落 (英字の run が無ければ文書全体) の英字の font と違う = [`docx-new-run-rfonts-fallback`](#docx-new-run-rfonts-fallback) の機械検出
- **`PAGE_ADDED` / `LAYOUT_SHIFT` / `PDF_FONT_NEW`** (= HARD、 描画): Word で雛形と記入済みの両方を描き (`docx-to-pdf.sh`)、 頁が増えた / 両方に在る様式の字の行が下にずれた (= 記入が折り返した・行を足した) / 雛形の紙では英字・数字を描かない font が出た、 を止める。 本人が Word で書き出した PDF は `--filled-pdf` / `--blank-pdf` で渡す。 `--keep-pdf DIR` で描いた PDF を残す (描いた PDF の目視は続けて要る = 検査は既知の型しか見ない)
- **`PARA_REMOVED` / `LAYOUT_SHIFT_UP`** (= surface): 段落が減った / 様式の字が上にずれた (= 雛形の行を消した)

HARD 検出時は exit 1。 完成度 finding (surface) は `--strict` で exit 1 化。 記入版生成 pipeline の最後に必ず通す。 `--selftest` 内蔵。 **exit 3 = 描画ができなかった = 見た目 (頁数・行の折れ・紙の font) は未確認** で、 通過ではない (次の手 = [`docx-layout-unverified`](#docx-layout-unverified))。 検査のたびに file の sha256 と結果を記録し、 `--receipt-status <file>` が今の中身が描画つきで通ったか (と、 その path を検査したことがあるか) を答える。 `--no-render` で回したときは、 見せる・送る前に [`docx-layout-unverified`](#docx-layout-unverified) の経路で見た目を確かめる。 番号つきの行そのものが記入行の様式 (「３．…：　年　月　日」 の空白に書く) は、 番号で始まり様式の字を順に全部残す段落があれば `HEADING_VANISHED` にしない。

判定は**構造的** = 「箱・列・箇条書きが空」「ラベルが置換」 は機械で言えるが、 **「散文の中身が薄い / 箱が半分しか埋まってない」 は判定不可** = 審査員の目の最終 pass が残る ([`office-automation-principles.md` reviewer-eye-completion](office-automation-principles.md#reviewer-eye-completion) 「記入後は『審査員の目』 で閉じる」)。

⚠️ EMPTY_LABELED_COL は blank 様式の row 0 が**全セル非空 (= 真のヘッダ行)** の表だけに適用 (= 表紙の key-value 表 〔ラベル|値|ラベル〕 は row 0 に空セルがあるので除外、 略歴/予算表だけ対象) = 列ヘッダ型と key-value 型の誤判定回避。

origin: ある研究費 docx 申請様式で同一様式に 4 記入ミスを連続 (= 年令ラベル上書き / 「（１）」 箇条書き空欄 / 「年月」 列空 / 概要箱が半分・薄い) → そのつど申請者が発見・指摘。 視覚 render しても自分の記入箇所しか見ず素通りした = recall 依存の規律では止まらない実証 → 機械化。 段落の増加・欧文の font・描画の 3 検査は、 1 頁の様式が 2 頁にはみ出した・行が折れた・欧文だけ別の font、 のまま本人に見せた実測から足した ([`docx-paragraph-split`](#docx-paragraph-split) / [`docx-layout-unverified`](#docx-layout-unverified))。

### <a id="docx-layout-unverified"></a>「見た目は未確認」 は止まる理由であって、 先へ進む印ではない (= docx の描画が止まった時の確かめ方の順)

**症状**: Word の PDF 化 (`docx-to-pdf.sh`) が止まり、 台帳や TODO に「見た目は未確認」 と書いて次の作業へ進む。 後で本人が開くと、 頁のはみ出し・行の折れ・欧文だけ別の font が残っている。

**なぜ起きるか**: 変換が止まったのは確かめる経路が 1 つ落ちただけで、 確かめる義務は残っている。 「未確認」 と書く行為が義務を果たした形に見え、 他の経路を試さないまま見せる段に進む。 [`pdf-visual-confirm`](#pdf-visual-confirm) の目視は変換 1 回ごとの規則なので、 変換が止まると目視の機会ごと消える。

**規則**: 見た目 (頁数・行の折れ・紙の font) を確かめていない様式は、 本人に見せる・送る・窓口に出す段に進めない。 次の順に試す:

1. `diff-form-docx.py <記入済み> <雛形>` = Word で雛形と記入済みの両方を描き、 頁数・様式の字の位置・紙の font を照合する (描けなければ exit 3 = 未確認)。 Word が止まった理由は `docx-to-pdf.sh` の stderr の ❌ の行が言う。 直せるなら直してもう一度 (同じ手を 3 回は叩かない = [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の fallback 階層の reflex)。
2. Word の画面で見る: 写しを project 配下に置き、 `open -g -a "Microsoft Word" <写し>` → computer-use の `app_screenshot` (Word を前面に出さない) で状態バーの「1/N ページ」 と各頁を見る。 頁の数は縮小表示でも分かる。 閉じるのは自分が開いた写しだけ ([`office-app-reset-guard`](#office-app-reset-guard))。
3. 本人に Word で PDF に書き出してもらい、 `diff-form-docx.py <記入済み> <雛形> --filled-pdf <記入済み.pdf> --blank-pdf <雛形.pdf>` で照合する。

Pages・LibreOffice の PDF は組み直すので、 頁数と行の折れの判定に使わない ([`docx-to-pdf-pages`](#docx-to-pdf-pages))。 どの経路も通らないときは、 本人に見せる前に「見た目は確かめられていない」 と、 試した経路と止まった理由を 1 行で伝える (台帳に書いて先へ進む形にしない)。

**機械**: `docx-to-pdf.sh` は Word の経路が止まると上の順を stderr に出す。 `diff-form-docx.py` は検査のたびに file の sha256・path・結果 (通った / HARD / 描けなかった / 描画なし) を記録し (`${XDG_STATE_HOME:-~/.local/state}/claude-form-layout/receipts.tsv`)、 `--receipt-status <file>` が、 今の中身が描画つきで通ったかと、 その path を検査したことがあるかを答える (見せる・送る段の gate が読む口 = この検査を通した様式と、 一度も通していない文書を見分けられる。 機械が読む形 = `--json`)。 雛形の無い docx (様式でない文書) は `--not-a-form <file> --reason '<本人の言葉>'` で記録する (記録は今の中身の sha256 に結ぶ = 中身が変われば効かない)。 送る段の gate の置き方の例 = 送信の経路が共通に呼ぶ添付の検査に足し、 窓口宛ての docx と、 この検査を回したことのある path の docx について、 `--receipt-status` が 0 でなければ送らない (共同研究者への原稿のように、 窓口宛てでもなく検査もしていない docx は見ない)。 記録は機械ごとなので、 別の機械で検査した file は送る機械で回し直す。

origin: 実測 (変換が止まった時点で「未確認」 と台帳に書いて進み、 崩れたまま本人に見せた。 Word の画面で見る経路はその時も使えた)。

### <a id="template-provenance-check"></a>テンプレの素性確認 (= 「最新様式」 が誰かの記入済み修正版である罠)

**症状**: 「最新様式」 としてリポに保存された xlsx が、 実は**事務が個別案件への修正指示として返した記入済み file** (= 黄色 cell + コメント + 他人の氏名・日付・金額入り) で、 それを base に新規書類を作ると他人のデータ・修正指示 artifact が混入する。 **配る側が対象者ごとに氏名などを入れてから配った様式** (1 人 1 枚の記録用紙など) も同じ形 = 次の回にそれを雛形にすると前の人の値が残り、 しかもそれを diff の基準にすると残骸が見えない (下の盲点)。 逆 pattern も起きる: 「上書き済」 と doc に書かれたテンプレが**実際は旧版のまま** (= 新様式で追加された行が無い) で、 そこから作った書類が差戻し対象になる。

**Why 起きるか (= 考え方)**: 事務はブランクの新様式を配布するとは限らない — **様式更新が「個別案件の修正版」 という形でしか存在しない**ことがある (= 新構造を持つ唯一の file が誰かの記入済み)。 また「テンプレを最新版で上書きした」 という doc 記述は、 実 file の検証なしには信用できない (= doc と file の drift)。

**Reflex (= テンプレを base にする前の 3 確認)**:
1. **全 sheet を dump して個人データ走査** (= 氏名・日付・金額・所属らしき値が label 以外にあれば、 それは filled form でありブランクテンプレではない)。 対象 sheet を絞らない — 多 sheet 様式は別 sheet に残骸が居る。
2. **新様式で追加されたはずの行・欄が実在するか**を確認 (= 様式更新の announce に「追加した」 と書かれた欄を grep。 無ければテンプレが旧版)。
3. **黄色 fill / コメント / 修正指示 artifact** の残存走査 ([`clear-yellow-fill-marks`](#clear-yellow-fill-marks))。

**記入済み file からブランクテンプレを作る手順**: 個人データ cell を特定 (= dump で値 cell を列挙し、 label・記入例 placeholder 〔「〇〇大学」 等〕・全案件共通の定数 〔申請者・予算番号等〕 を除いた残り) → **Excel osascript で空文字に** (= 標題 drawing がある様式で openpyxl は不可 [`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings)) → 黄色 fill 解除 → 検証 (= 再 dump + drawing 数 + 黄色走査) → テンプレとして保存 + **素性 (= どの file からいつ作ったか) を doc に記録**。

**小さい様式 (1〜2 頁を回ごとに数枚) を機械で守る最小の形**: [`form-case-pipeline.md`](form-case-pipeline.md) を入れる規模でないときは、 上の手順で作った白紙の雛形の sha256 を記録を作る道具に固定し、 道具が雛形として受ける file を (a) 固定した雛形と (b) 白紙の検査 (識別子の形が無い・記入欄が空・前の回の出力の dir の外) に通った file だけにする。 道具の外で前の回の file を copy する経路を残さないために、 手順書の記入の段はその道具の 1 行にする。

origin: 実測。 「新版で上書き済」 と記述されたテンプレが実は旧版 (= 新設の交通費起点住所行なし) で、 そこから作った別件書類が旧様式製になった + 真の新様式は個別案件の記入済み修正版にしか存在しなかった (= 上記手順でブランク化して解決)。 diff-form-xlsx をその記入済み file 基準で回しても残骸は不可視だった (= 上記盲点の実例)。

### <a id="fill-prevention-workflow"></a>予防 workflow (= 規律)

1. **[`form-dump-first`](#form-dump-first) dump で template の構造を **必ず** 最初に把握** (= label 行 と input 行 を **目視で特定** 後に fill code 書く)
2. fill code 内で **label 行に対する write は禁止**。 input 行 (= N+1) にのみ write (= narrative を label に書かない)。 ⚠️ **例外**: 選択肢 label が並び input 行が無い form の選択マークは [`choice-label-marking`](#choice-label-marking) 参照 — label 文字を**破壊しなければ**○前置きで可 (= 禁止の本体は「label 文字の消失」 であって「label cell に一切触らない」 ではない)
3. **fill 後に `diff-form-xlsx.py` を実行** して mechanical 検証 (= 人間目視が missed cell を catch)
4. critical 検出時は、 label を template から restore + narrative を N+1 行に move

### <a id="embedded-instruction-in-label"></a>label 内 embedded instruction の見落とし防止

label cell には input cell に対する **embedded instruction** が書かれていることがある。 例 (= ある公募の様式 1 から):

- 「研究業績等\n※ ... **著者（本人に下線）**...」 → input cell で本人氏名を rich text underline 必須
- 「研究目的(日本語：**80 文字以上 400 文字以内**)」 → input cell で字数制限を守る
- 「e-Rad 研究者番号 (**8 桁の半角数字**)」 → input cell は半角数字 8 桁
- 「氏名 ※姓と名は **全角で 1 スペース空ける**」 → 全角空白挿入

これらは label 全文を読まないと拾えない (= 多くは ※ marker 以降の長い注記内)、 短い label 部分だけで input cell を fill すると見落とす。

**機械的検出**: `claude-config/scripts/scan-form-instructions.py <xlsx>` で xlsx 全 cell から instruction keyword を抽出し category 別 (= format / charset / limit / structure / attachment / auth / submit) に group 表示:

```bash
python3 ~/Claude/claude-config/scripts/scan-form-instructions.py /path/to/form.xlsx
```

検出 keyword 例:
- format: 「下線」 / 「本人に下線」 / 「太字」 / 「斜体」 → rich text 適用必要
- charset: 「半角数字」 / 「半角英数字」 / 「全角」 → 文字種チェック
- limit: 「字以内」 / 「字程度」 / 「最大」 → 字数 / 件数チェック
- structure: 「改行」 / 「箇条書き」 → 構造化
- attachment: 「別紙」 / 「別添」 → 別ファイル提出
- auth: 「署名」 / 「電子署名」 / 「印鑑」 / 「認印」 → 認証要素
- submit: 「片面」 / 「両面」 / 「原本」 / 「までに」 → 刷り方・出し方・時期

<a id="instruction-in-shapes"></a>⚠️ **注は図形 (テキストボックス) の中にもある**: 「作成上の注意」 (いつまでに・片面か両面か・原本か写しか・支払いの条件) を図形に書く様式では、 cell を読む道具 (openpyxl を含む) には 1 行も出ない (実測 = 注を読まずに、 様式が片面と書いている紙を両面で刷る段取りを組んだ)。 script は図形の中の文を先に全部並べるので、 **欄を割り当てる前に 1 回読む**。

**欄を割り当てる前に、 雛形をそのまま刷った紙 (素刷り) を 1 枚見る** (cell の番地だけでは分からないこと):
- 記入欄に見える表が、 **受け取る側が後で付ける確認欄**のことがある (書く必要の無い値を人に聞いてしまう)。 節の見出しと注で、 誰が書く欄かを決めてから値を集める
- **雛形自身の数式が壊れている**ことがある (別のシートを消した跡の `#REF!`)。 そのまま刷ると字が出る = その cell には値を直に書く
- 日付の欄が `=TODAY()` のことがある (開くたびに変わる) = 出す日を直に書く

**運用**: 提出前に scan を回し、 各 instruction が input cell に反映されているかを user/Claude が手動 verify。 keyword 検出は informational (= critical/non-critical 判定なし、 exit 0)。

origin: ある公募で「本人氏名に下線」 (= 様式 1 のラベル内) を見落として複数回再提出。 ラベル全文 (= 80 字 truncate せず) を読んでいれば検出できた典型例。

### <a id="cell-address-rule-rot"></a>🔥 記入指示をセル番地で書くと、 様式の組み替えを生き延びて**別の意味の行**に書く

**症状**: 手順 doc に「`T52` と `T64` を〈固定値〉で上書きする」 と書いた指示が、 その後の**表の組み替え** (= 1 行の意味を変える変更。 例: 「1 行 = 1 行程」 の表を「1 行 = 1 日」 に改めた) を生き延び、 番地が**別の意味の行**を指すようになった。 誰も嘘をついておらず、 指示どおりに書くと**中日の行に前の設計の値が残る**。 気づいたのは提出・送付の後 (実測)。

**なぜ番地は腐るのに気づかれないか**: 番地は「その様式のどの行か」 ではなく「格子のどこか」 しか意味しない。 表の行数・block の粒度・雛形の改版は格子を動かすが、 **散文の番地は動かない**。 しかも書いた値そのものは正しい (= 値検査・合計の検算・見た目の gate を素通りする。 [`label-overwrite-bug`](#label-overwrite-bug) は「別の cell に書いた」 が検出できる形、 本節は「正しい形式の値を正しくない行に書いた」)。

**規律**:

1. **規則は構造に相対で書く** — 「最初の使用 block」「最後の使用 block」「〈見出し〉の下の n 番目」「未使用 block すべて」。 番地を書くなら、 その番地を**機械照合される 1 か所** (記入 map / spec) にだけ置き、 手順 doc は規則 id で引く ([`convention-design-principles.md#rule-copy-lint-reach`](../docs/convention-design-principles.md#rule-copy-lint-reach))。
2. **番地の第二の写しを gate に持たない** — 検査 script が block の anchor を hard-code すると、 spec を直しても検査が旧番地で裁く (= 直した側が FAIL になる)。 anchor は spec から読む。
3. **layout の定数 (行高・印刷範囲・改ページ) は配布雛形から導出する** — 前に提出した file から写した定数は、 その案件の値の長さに合わせて人が動かした結果を含む ([`template-base-not-precedent-base`](#template-base-not-precedent-base) の layout 版)。 雛形 → 様式の spec の明示的な上書き (理由つき) → 記入値の長さ、 の 3 段だけを出どころにする。
4. **表の粒度を変えたら、 番地を書いた文を grep する** — 変更の commit に「番地 (`[A-Z]+[0-9]+`) を含む手順 doc の行の棚卸し」 を含める。 これは規律 1 が行き渡るまでの過渡の網。

### <a id="label-detection-at-dump"></a>dump 段階での label 識別

[`form-dump-first`](#form-dump-first) の `dump_form.py` 出力時、 各 cell が label か input かを mark するヘルパ:

```python
# dump_form.py の cell loop 内に追加
label_marker = " [LABEL?]" if isinstance(c.value, str) and any(
    c.value.strip().endswith(s) for s in ("の必要性", "の明細", "について", "の内容", "の確認")
) else ""
print(f"  {c.coordinate} (...): {v}{label_marker}")
```

dump 時点で label が浮き上がる → fill 対象から自動的に除外する判断が容易になる。

### <a id="choice-label-marking"></a>選択肢ラベルの選択マーク (= 専用 input cell がない選択)

[`label-input-structure`](#label-input-structure) の「label 行 + 空 input 行」 とは**別構造**として、 **複数の選択肢が pre-printed label として並び、 選択用の専用 cell が無い** form がある (= 例: 旅費様式の支給方法欄 `本学教員立替` / `出張者立替` が merged label cell のみで checkbox 列を持たない)。 この選択をどう mark するか:

- ⭕ **OK = ラベル文字を保持してマークを前置き**: `cell = "○" + 元ラベル` (例: `"○出張者立替"`)。 元の label text が substring として残るので「項目が消えた」 改変にならない。
- 🚫 **NG = ラベル文字を mark で置換 (= 破壊)**: `cell = "☑"` 単体で `"出張者立替"` を消す → 審査機関から「項目が消えた / 様式の改変」 で差戻し (= [`label-overwrite-bug`](#label-overwrite-bug) と同じ harm)。
- **境界線は「破壊か保持か」**。 「label cell に一切触るな」 ではない (= prohibition を過度一般化すると有効な選択マークまで禁じてしまう)。 harm の本体は **pre-printed text の消失**であって「cell に触ること」 ではない。
- **対比**: 専用の `☐` checkbox cell を持つ form (= 教育職員用様式等) は `☐ → ☑` の toggle で mark する (= input cell があるので [`label-input-structure`](#label-input-structure) 通り)。 ○前置きは checkbox cell が無い form 限定の手段。
- **機械検証の補助**: ○前置きなら filled value が template label を **substring として含む**。 含まない短い mark (= `☑` 単体) への置換は [`label-overwrite-detection-limit`](#label-overwrite-detection-limit) の検出漏れ pattern に該当 → `diff-form-xlsx.py` の `VALUE_CHANGED` を [`manual-review-required`](#manual-review-required) 通り逐一 expose し「label を mark で潰していないか」 を手 review。
- ⚠️ 審査機関が「印刷済み cell への文字追加」 自体を改変とみなす可能性は form/機関依存で未確定。 厳格なら fill 段階では label を素のまま残し、 **印刷後に手書き○囲み** (= デジタル無改変) に切替。

origin: 学外者旅費様式の支給方法選択。 前 session が `☑` で label を上書き → 審査機関差戻し → ○前置き (= label 保持) に修正。

### <a id="multi-sheet-formula-propagation"></a>multi-sheet form の数式伝播 + literal の帰属区別

出張者の属性 (所属 / 職名 / 氏名) を**主 sheet に書き、 従 sheet が `=主sheet!セル` の数式で参照**する form がある (= 学外者旅費様式の 依頼書 / 承諾書 / 報告書 が請求書 sheet を参照)。

- **fix は主 sheet の source cell のみ**で足りる (= 従 sheet は数式で自動伝播)。 各 sheet を個別に手入力すると二重管理 + 不整合の元。
- 同じ文字列が複数 sheet に literal で現れても **帰属が違うことがある** (= 出張者本人の所属 vs 依頼者/所属機関の名称)。 全件一括置換せず、 [`form-dump-first`](#form-dump-first) dump で「どの cell が誰の属性か」 を特定してから直す。
- free-text cell で審査機関が表記を**直接指定**してきたら、 form の `マスタ` / 記載例の略語より **審査機関の指定をそのまま使う** (= form 内蔵の例示語に寄せない)。

### <a id="clear-yellow-fill-marks"></a>事務が黄色マークした入力 cell は fill 後に「白に戻す」 (= 黄色残置 = 様式改変扱い)

事務 (= 学内の事務窓口) が修正版様式を返すとき、 **記入してほしい cell を黄色 fill でマーク + コメント**して送ることがある。 指示は典型的に「黄色セルに追記 → **セルを白に戻して** → 押印 → 提出」。 値を入れただけで黄色を残すと「標題等が黄色のまま = 様式の改変」 扱いになりうる (= [`label-overwrite-bug`](#label-overwrite-bug) の label overwrite とは別経路の 改変リスク)。

- **fill 後に該当 cell の fill をクリア**する: `cell.fill = PatternFill(fill_type=None)` (= openpyxl、 merged は top-left cell に set)。
- ⚠️ **file が標題 drawing を持つ場合は openpyxl 法は使えない** ([`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) = fill クリアのための save で標題が消える)。 **Excel osascript で解除**する:
  ```applescript
  repeat with addr in {"G13", "Q13", "D19"}
    set color index of (interior object of range (contents of addr) of ws) to color index none
  end repeat
  ```
  (= `contents of addr` が list 要素の dereference に必須。 起動・保存の枠組は [`excel-osascript-cell-write`](#excel-osascript-cell-write) の堅牢パターンに従う。 実測から確立)
- ⚠️ **`diff-form-xlsx.py` ([`diff-form-xlsx-detection`](#diff-form-xlsx-detection)) は cell 値の diff のみで fill 色を見ない** → 黄色残置を catch できない。 **[`pdf-visual-confirm`](#pdf-visual-confirm) PDF visual confirmation でのみ可視化**される。
- 黄色 cell の機械走査: `cell.fill.patternType == 'solid' and getattr(cell.fill.fgColor, 'rgb', None) == 'FFFFFF00'`。

同じ [`pdf-visual-confirm`](#pdf-visual-confirm) PDF visual で**同時に捕捉される他の落とし穴** (= いずれも cell 値検証では見えない。 実測: 1 回の様式 fill で 3 件同時発見):
- **文字 clipping**: center 配置の長い文字列 (= 例「東京大学大学院工学系研究科」) が cell 幅超過で**両端が clip** (= left 配置なら右のみ clip)。 **非結合セル**なら fix = `cell.alignment = Alignment(horizontal=a.horizontal, vertical=a.vertical, ..., shrink_to_fit=True)` (= 既存 alignment 属性を保持して shrink_to_fit だけ足す)。 ⚠️ **結合セル (例 G13:M13) では shrink_to_fit は no-op** = 効かない。 結合セルは **font size を下げる**のが唯一の手 ([`merged-cell-text-clipping`](#merged-cell-text-clipping))。
- **multi-sheet workbook → PDF 全ページ出力**: Excel の PDF 書き出しは sheet 名を指定しても **workbook 全 sheet を各ページ出力**する (= 例 様式 3 枚 + 領収書 + dropdown 用の 5 sheet → 5 ページ PDF、 [`excel-pdf-whole-workbook-export`](#excel-pdf-whole-workbook-export))。 `xlsx-to-pdf.sh` ([`xlsx-to-pdf-script`](#xlsx-to-pdf-script)) は 2026-11-02 の版から、 sheet 名を渡されると保存せずに閉じる写しの上でほかの worksheet を隠してから書き出す = 目的の sheet だけの PDF が出る。 それより前の版で作った PDF・手で書いた osascript の PDF は **PyMuPDF で目的ページを抽出**: `import fitz; src=fitz.open(big); out=fitz.open(); out.insert_pdf(src, from_page=0, to_page=0); out.save(submit)`。 [`multi-sheet-form`](#multi-sheet-form) の多 sheet 注意と併読。

---

## <a id="xlsx-visual-unobservable"></a>xlsx visual rendering の Claude 観察不可 と PDF 視認義務

openpyxl で xlsx を fill する Claude は **Excel UI でどう visual rendering されるかを直接観察できない構造的限界** がある。 `cell.value = '...'` や `cell.alignment = Alignment(wrap_text=True)` を設定して save しても、 Excel UI 側で「文字 clip」 「dropdown 不動作」 「row height 不足」 「page break wrong location」 等で user 期待と乖離する事故が多発する。

### <a id="claude-cannot-observe-render"></a>構造的限界

- openpyxl で setting 完了 = xlsx の xml 更新 = Excel が読み込んだ時の動作の **necessary condition**
- ただし **sufficient condition ではない**: Excel UI の render engine 側で別解釈・縮小・auto fit・font fallback 等が起きる
- 結果として「設定した = 動作した」 と等式化する trap に陥りやすい (= setting の完了 ≠ render の確認)。 → 次の [`pdf-visual-confirm`](#pdf-visual-confirm) で実 PDF を視認するまで「動作した」 と結論しない

### <a id="wrap-text-row-height-prereq"></a>wrap_text 依存の落とし穴 (= row height prerequisite)

`cell.alignment = Alignment(wrap_text=True)` 設定だけでは Excel UI で visual wrap が effective でない場合あり:

- **真因**: merged cell の row height が固定だと wrap で複数行になっても height 制約で clip = 1 行分しか visible
- **prerequisite**: `ws.row_dimensions[r].height = X` で row height 拡大が必須 (= openpyxl の `height` setter は内部で customHeight=True 自動設定)
- ⚠️ `customHeight=True` 直接 set は **AttributeError** (= read-only): height setter のみ使う

```python
# ❌ NG (= AttributeError)
ws.row_dimensions[21].customHeight = True

# ✅ OK (= height setter が内部で customHeight=True 設定)
ws.row_dimensions[21].height = 40
```

### <a id="explicit-newline-break"></a>explicit `\n` 改行 = wrap_text 依存しない確実方法

`wrap_text` 設定の Excel 側 effective を信用できない場合の **最確実 fallback**:

```python
ws['M21'] = '「課題名」\n本文 1 行目、\n本文 2 行目'
```

cell value 内に手動 `\n` (= line break character) を埋め込めば、 Excel は必ず改行 render する (= `wrap_text` 設定不要、 alignment ignored 関係なし)。 row height は依然 prerequisite なので併用する。

### <a id="pdf-visual-confirm"></a>PDF visual confirmation 義務

xlsx fill 完了直前に必ず **PDF preview 生成 + 視認**:

```bash
# AppleScript で Excel に PDF として保存命令 (= macOS、 Excel 起動必要)
# ⚠️ 2026-09-02 訂正: 下は **hand-roll の anti-pattern** — `save as active workbook … PDF` は -50、
#    `active workbook` の取り出しは -1728 になる (= 本 file 冒頭の symptom-index 参照)。
#    **`scripts/xlsx-to-pdf.sh` を使う** (= sheet 単位の書き出しは、 ほかの worksheet を隠してから `save as <worksheet>`)。
#    以下は「何が起きるか」 の説明用に残す歴史的 snippet であって recipe ではない。
osascript -e 'tell application "Microsoft Excel"
    open POSIX file "/path/to/form.xlsx"
    save as active workbook filename "/path/to/form.pdf" file format PDF file format
end tell'
```

⚠️ AppleScript の save as syntax は Excel for Mac の version で異なる + parameter error 出やすい。 fallback として **user に Excel で「ファイル → 印刷 → PDF として保存」 を依頼 + PDF を chat 添付してもらう**。

docx の変換が止まったときは、 目視をやめずに [`docx-layout-unverified`](#docx-layout-unverified) の順で別の経路から見る (変換が止まった ≠ 目視が済んだ)。

**運用 reflex**: 「私の setting した xlsx を 私の判断だけで完成宣言しない」 を 1 つの問い として保持。 PDF visual confirmation は form fill の **必須 prerequisite** で、 「user 指摘待ち」 reactive ではなく **proactive 早期催促** が筋。 user 指摘で初めて気付く pattern は連鎖失敗 (= 同 user に複数 turn の修復依頼) を必ず生む。

### <a id="form-layout-invariant-gate"></a>値が正しくても紙で崩れる — form には**レイアウト不変条件の gate** を作って生成 driver に配線する

**症状**: openpyxl の値 dump / 合計の検算 / formula cache の sentinel / drawing 数 — 機械検査を**全部通しているのに、 PDF にすると見た目がおかしい**。 そして誰も気づかず提出・送付まで行く (or 人間が毎回目視で拾う羽目になる)。

**なぜ値検査で見えないか**: 帳票の品質は「セルに何が入っているか」 だけでなく **セルの外側の属性** で決まる。 これらは値を 1 バイトも変えずに出力を壊す:

| 崩れの型 | 実体 | 値 dump での見え方 |
|---|---|---|
| 未使用欄の placeholder 残置 | 雛形が最初から `：` `～` を入れている | 「値がある」 = 正常に見える |
| 妙な点線の仕切り | `border.style == 'hair'` | 不可視 |
| 全体が縮小されて字が小さい | 行高の合計 > 印字可能高 → fitToHeight | 不可視 |
| 行の下半分が空白 | 使わなかった行の高さが雛形の初期値のまま | 不可視 |
| 1 行に複数レコードを詰めた | merge 単位の数え違い | 「値がある」 = 正常に見える |
| 明細に対応する集計欄の欠落 | merge anchor がずれて別セルに書いた | 個別には値があるので気づかない |

**規律**: 帳票ごとに **レイアウト不変条件を assert する検証 script** を書き、 **生成 driver の冒頭から呼んで FAIL なら成果物を作らずに中断**する (= `build-poster.py` → `verify-poster.py` と同じ「生成物の手前に gate」 パターン)。 検査の中身は帳票固有だが、 **型は上表がそのまま使える**。 script 側は `--selftest` に programmatic fixture を持ち、 各検査が実際に発火することを示す。

- **判定値の正本は規約 doc 側に置き、 script はその機械化と位置づける** (= 閾値を script に散らさない。 変更時は doc を先に直す)。
- **gate を通しても目視は省かない**: gate は**既知の失敗形しか見ない**。 未知の崩れは render → 画像確認でしか捕まらない ([`pdf-visual-confirm`](#pdf-visual-confirm))。 gate の価値は「既知の型が二度と人間の目に頼らなくなる」 ことにある。
  - 住所・口座・電話の欄を持つ様式を agent が画像で確かめるときは、 render を [`scripts/pdf-review-render.py`](../scripts/pdf-review-render.py) で行う (その欄の行を塗ってから書き出す。 先に `--audit` で塗りの外に残る数字・番地らしい語を形だけで見る)。 切り取りの位置を目分量で決めると、 隣の欄の値が画像と会話の記録に写る (実測。 境界の一般則 = [`confidential-repo-boundary.md#decrypted-echo`](confidential-repo-boundary.md#decrypted-echo))
- **retroactive fixture が効く**: 壊れていた版の実ファイルを取っておき、 gate がそれを FAIL にすることを確認する。 「今日の失敗を今日の gate が捕まえる」 が確認できて初めて配線完了。
- <a id="gate-owns-correctness-not-the-estimate"></a>🔥 **FAIL でも出せる生成器は、 検査を無視する習慣を教える**: gate を「回すが出力は作る」 (= 警告つき export / `--force` / skip flag) にすると、 FAIL は読まれない 1 行になり、 壊れた成果物が紙とメールに出ていく。 **書かない・理由を言う**を既定にする (= 出力 0 file。 「何も出ない」 は強い信号で、 かつ次の行動が一意に決まる)。
- <a id="retry-belongs-inside-the-tool"></a>🔥 **直せる FAIL の直し方は道具の内側に置く** — 「gate が落ちたら人が値を詰めて叩き直す」 にせず、 **落ちた欄を道具が自分で広げて作り直す loop** (例: 欄に収まらなかった値を折り返し → 行を伸ばして再描画、 上限回数つき) を build の中に持ち、 **上限まで直らなければ出力を書かずに止める**。 これが効く理由は 2 つ: ① 人の手を待つ間に「1 回くらい目で見て OK にする」 迂回路ができない ② **見積りの精度が load-bearing でなくなる** — 事前の見積り (字幅・行の送り・列幅の換算) は所詮近似で、 精度を上げても外れる日が来る。 見積りは**刷り直しの回数を減らすだけ**で、 紙の正しさは gate が持つ、 という分担にすると、 見積りの定数は「外れたら遅くなる」 だけの調整値に落ちる (= 壊れ方が silent でなくなる)。 ⚠️ **悪化する方向の FAIL は再試行しない** — 縮小で収めた結果「字が小さすぎる」 に落ちた類は、 広げ直すと元の FAIL に戻るので即止める (再試行の条件を「この直しでその FAIL が消える」 に限る)。

origin: 出張日程表。 5 種の欠陥 (= 日別記入漏れ / 集計値の旧ルール / placeholder 残置 / hair 点線 / 行高不揃いによる全体縮小とブロック内空白) が **全て値検査を素通りし、 提出者の目視だけが catch した**。 レイアウト不変条件 6 件を assert する gate を新設して生成 driver に配線し、 壊れていた版で retroactive に全件発火することを確認した。

### <a id="pdf-mutation-verification-schema"></a>PDF mutation 後の機械検証 schema (= text 不変 + keyword in/out + image stream delta)

**症状**: PDF を fitz で mutate (= 値 overlay / 署名画像 insert / redact 等) した後、 視覚確認だけで「正しく出来た」 と判断して送付・印刷すると、 **意図せず text を破壊した** / **過去の hallucination 修正が undo された** / **image が重複挿入された** / **配置位置を間違えた**等の事故が機械で捕捉できない。 視覚は人間の集中力依存で「label と data の取り違え [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation)」 等は読み飛ばす。

**規律**: PDF mutation script の末尾に **機械検証 schema** を内蔵し、 fail なら exit 1 で送付・印刷 step に進ませない。 5 項目:

1. **page 数不変** (= image insert / value overlay は page 数を変えない想定): `assert orig.page_count == out.page_count`
2. **text content 完全不変** (= image-only mutation なら text 1 byte も変わらない想定。 value overlay や redact なら expected diff を別途定義): `assert orig.get_text() == out.get_text()`
3. **MUST-PRESENT keywords が出力に在る** (= 重要な fact / 過去訂正の保持を確認): 雛形に元々在る pre-fill / label / 過去の hallucination 修正後の正しい値が全部残っているか
4. **MUST-ABSENT keywords が出力に無い** (= 過去の hallucination repair の preservation 確認): 削除済の誤値 / 訂正で消した実体名が再混入していないか — **訂正版 PDF を mutate するときに特に効く**
5. **image stream count の delta が想定通り** (= 1 枚 insert なら +1): `len(out[0].get_images(full=True)) - len(orig[0].get_images(full=True)) == EXPECTED_DELTA`

⚡ **engine 化済 helper を使うのが既定路**: `pdf_form_fill.verify_pdf_mutation(orig_path, out_path, *, must_present, must_absent, expected_image_delta, text_must_be_identical, page_count_must_match)` を呼ぶと上記 5 項目を一括検証し、 error list (= 空なら全 pass) を返す。 caller は `if errors: sys.exit(1)` で送付 step を gate する契約:

```python
from pdf_form_fill import verify_pdf_mutation

errors = verify_pdf_mutation(
    SRC, OUT,
    must_present=["<推薦者氏名>", "<論文 DOI>", "○○欄"],
    must_absent=["<過去 hallucination で削除済の実体名>"],
    expected_image_delta=1,    # signature 1 枚 insert
    text_must_be_identical=True,   # image-only mutation の最強 invariant
)
if errors:
    for e in errors: print(f"  ✗ {e}")
    sys.exit(1)
```

以下は helper を**使えない context** 用の equivalent fallback (= helper 内部の参考実装、 単票前提・全 page text join 拡張済):

```python
import fitz

def verify_pdf_mutation(orig_path, out_path, *,
                        must_present=(), must_absent=(),
                        expected_image_delta=0,
                        text_must_be_identical=True) -> list:
    orig = fitz.open(orig_path); out = fitz.open(out_path)
    errors = []
    if orig.page_count != out.page_count:
        errors.append(f"page 数差: orig={orig.page_count} out={out.page_count}")
    out_text = out[0].get_text()   # 単票前提
    if text_must_be_identical and orig[0].get_text() != out_text:
        errors.append("text content 差分検出 (image-only mutation の想定なら fail)")
    for kw in must_present:
        if kw not in out_text:
            errors.append(f"MUST-PRESENT 不在: {kw!r}")
    for kw in must_absent:
        if kw in out_text:
            errors.append(f"MUST-ABSENT 残存: {kw!r}")
    img_delta = len(out[0].get_images(full=True)) - len(orig[0].get_images(full=True))
    if img_delta != expected_image_delta:
        errors.append(f"image stream delta 想定外: got={img_delta} expected={expected_image_delta}")
    return errors

errors = verify_pdf_mutation(
    SRC, OUT,
    must_present=["<推薦者氏名>", "<論文 DOI>", "○○欄"],
    must_absent=["<過去 hallucination で削除済の実体名>"],
    expected_image_delta=1,   # signature 1 枚 insert
)
if errors:
    for e in errors: print(f"  ✗ {e}")
    sys.exit(1)
```

**規律の境界**: [`pdf-visual-confirm`](#pdf-visual-confirm) と相互代替不可 (= 機械は配置ズレ・glyph 不描画・濃淡を見ない、 視覚は keyword 残存・text 不変・image 数を見ない)。 両方を pipeline に組み込む。 user OK は最終 gate で、 機械 + 視覚の 2 段を通った上で human signoff を取る ([`office-automation-principles.md` の検証 3 層モデル](office-automation-principles.md) の機械層を本 schema が担う)。

**MUST-ABSENT の重要性** (= 訂正版 PDF の mutate で特に効く): 過去 session が hallucination で誤記した実体名 / 誤論文 / 誤所属を訂正済の PDF を更に mutate する場合、 「訂正が undo されていないか」 を machine で点呼するのが MUST-ABSENT。 視覚では「在って当然のものに目が行く」 ので「あるはずの無いもの」 は読み飛ばしやすい (= [`label-vs-input-antipattern`](#label-vs-input-antipattern) の認知盲点と同根)。 [`pdf-cell-label-vs-data-disambiguation`](#pdf-cell-label-vs-data-disambiguation) で配置先を間違えても、 過去訂正 keyword は残存し続けるので本 schema は label 誤判定を直接は catch しない (= 配置誤りは視覚の領分)。

**text-only mutation との関係**: value overlay (= [`pdf-prefill-direct`](#pdf-prefill-direct)) の場合は text が変わるので `text_must_be_identical=False` にし、 代わりに**期待 text の delta** を `must_present` で網羅する (= 新規 overlay 値が全部 in を確認)。 image-only mutation (= 署名・印影 insert) は `text_must_be_identical=True` で「触ってないはずの text が本当に不変」 を強い invariant として点呼できる (= 過去訂正の保護に最強)。

origin: ある様式の自筆署名 overlay 後の検証。 過去 session で本文の誤り (人名の取り違え) を訂正した PDF に対し signature overlay する際、 (1) text 不変 (= overlay が image-only である保証)、 (4) MUST-ABSENT に旧 hallucination 名を入れて「訂正が壊れていない」 を点呼、 (5) image stream +1 で「署名が確かに 1 枚だけ追加された」 を確認。 視覚は別途 [`pdf-visual-confirm`](#pdf-visual-confirm) で実施。

### <a id="statement-row-redaction"></a>利用明細の PDF から、 出す行だけを残して他の行を消す (経費の証憑)

**いつ**: カードの利用明細・口座の取引明細を、 経費の証憑として事務に出すとき (出す行は 1〜数行、 他の利用は見せない)。 明細のサイトに「行を非表示にして印刷」 の機能があればそれを先に使う (隠した行と合計を記号に置き換える公式の形)。 機能が無い画面 (確定前の速報の頁など、 実測) では、 全行のまま PDF に保存し、 残す行以外を文字ごと消す。

**作り方** (PyMuPDF の `add_redact_annot` + `apply_redactions` = 黒い箱の下の文字も文字層から消える。 図形を上に描くだけでは文字が残る):
1. 表の語を `page.get_text("words")` で取り、 左端の日付の列 (`YY/MM/DD` など) を行の目印にする。
2. **語を、 縦の中心がいちばん近い日付の行に割り当てる**。 行の境を隣の日付との中点に置く形は、 2 段の行 (返品・現地通貨額・換算日が下の段に出る行) の上下の段を隣の行の帯に入れ、 その帯の redaction が残す行の文字を消す (実測: 残した返金の行の現地通貨額と「返品」 の字が消えた)。
3. 消す帯 = 行ごとに、 その行の語の上下の範囲 ± 1.5pt × 表の幅。 帯が残す行の語の bbox にかからないことを assert する (`apply_redactions` は帯に少しでもかかる文字を消す = [`pdf-prefill-direct`](#pdf-prefill-direct) の redact 矩形の注意と同じ根)。
4. 合計額のように表の外で残すと他の利用を推せる値も、 `search_for` で消す。
5. 出す前に文字層で確かめる: 残す行の語 (店名・額・現地通貨額・換算日) が全部あり、 消した行の店名・額が 1 つも無いこと (上の [`pdf-mutation-verification-schema`](#pdf-mutation-verification-schema) の must-present / must-absent)。 画像でも 1 回見る。
6. 黒い帯だけの頁 (2 頁目以降) は出す PDF から落とす。 本文で「関係のない行は黒塗り」 と断る。

**同じ時に出すメールの証憑**: メールそのものを証憑にするとき、 本文が文字だけのメールは [`scripts/mail-to-pdf.py`](../scripts/mail-to-pdf.py) (`--redact` で予約の暗証番号などを伏せる)。 本文が HTML だけのメール (予約サイトの返金・取消のお知らせなど、 実測) は、 同じ道具に `.html` を渡す: 外の画像は読まない (開封の計測を走らせない)、 差出人・日時・件名は HTML の本文に無いので `--header` で区画に足す、 `--redact` はタグで割れた値にも当たる。 伏せた値が PDF の文字層に無いことを確かめる。

### <a id="image-budget-exhaustion"></a>画像レンダリング検証の "image budget" 枯渇 → text-first 原則

[`pdf-visual-confirm`](#pdf-visual-confirm) は「PDF を render して目視」 を義務化するが、 **画像を読みすぎると会話単位の hard limit に達し、 以後その会話では画像が一切読めなくなる**。

**症状**: 数十ページの PDF を PNG 化して目視する等で画像を大量に読むと、 ある時点から **すべての画像読み込みが恒久的に失敗**する:
- 内部エラー: `API Error: an image in the conversation could not be processed and was removed`
- user 側表示: 「画像を処理できませんでした」 「画像を読み込めませんでした」
- ⚠️ **同一会話内では回復しない** (= 新しい session を開くまで戻らない)。

<a id="old-images-dropped"></a>**会話は続くが、 前に読んだ画像だけが外れる形もある** (実測): 画像の枚数が増えると、 前に読んだ画像が `[media removed: request limit. …]` の 1 行に置き換わり、 新しい画像は読み続けられる。 エラーは出ない。 画像から読んだ数・本数・気づきは、 何枚かの束ごとに file (作業メモか表) に書き出してから次の束を読む = 画像を context に置いて後でまとめて写す形にしない。 見返すときは、 要る 1 枚だけを画像の file から読み直す (読み直した分だけ別の画像が外れる)。

**重要な切り分け**: この limit は **画像 content block だけ**に効く。 **テキストは依然読める**:
- PDF テキスト: `fitz` の `page.get_text()` (= render でなく抽出)
- docx 構造: python-docx / zipfile で `word/document.xml` を直読み
- 通常の Read (テキストファイル)

→ 検証を image でなく text に切り替えれば作業は続行できる (= 読んでいるのは「画像の推測」 でなく「docx/PDF の中身そのもの」 = 本物のデータ)。

**したがって [`pdf-visual-confirm`](#pdf-visual-confirm) を精緻化 (= 否定でなく検証目的の分離)**: 「何を確かめるか」 で道具を分ける。 ⚠️ **text-first は「視覚確認を省く」 ではない** — [`pdf-visual-confirm`](#pdf-visual-confirm) の視覚確認 mandate は LAYOUT について不変。

- **CONTENT 検証** (= 正しい文字列が在る / 無い) → **text-first**。 「PDF を render → 目視」 より「PDF テキスト抽出 → 期待文字列を assert」 が優れる (= image render は遅い + image budget を消費 + [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の stale を見逃す)。 text で十分なのはこの目的**だけ**。
- **LAYOUT 検証** (= 文字 clipping / `###` overflow / row height 不足 / page break / 体裁、 [`bool-cell-hash-overflow`](#bool-cell-hash-overflow) / [`datetime-cell-hash-overflow`](#datetime-cell-hash-overflow) / [`claude-cannot-observe-render`](#claude-cannot-observe-render)) → 多くは **text では捕捉できない**。 ⚠️ **例外 = 結合セルの記入値 clipping は [`check-form-clipping.py`](../scripts/check-form-clipping.py) で機械検出できる** (= LibreOffice/Excel は clip 時に text 層も truncate するので「記入値↔PDF 描画文字列」 照合で出る。 ただし clip-path で全文を残す renderer もあるので engine 依存 = 第一防衛線)。 `###` と、 行高不足で字が罫線・他の字に掛かるはみ出しも同じ script が拾う (字の box と罫線の矩形の位置)。 余白へのはみ出し・page break・罫線欠けは依然 text 不可。 いずれにせよ [`pdf-visual-confirm`](#pdf-visual-confirm) の視覚確認は **必須** (= 機械検出は視覚を置換しない、 [`merged-cell-text-clipping`](#merged-cell-text-clipping))。 image budget が枯渇しているときは Claude が render するのでなく **user に PDF を見てもらって relay** で行う (= mandate を満たす手段を user に移すだけ)。

**visual が要る具体例** (= 体裁・削除後の空き詰め・手書き赤入れ・上記 LAYOUT 問題) は **user に見てもらって relay** する (= [`visual-check-by-user`](#visual-check-by-user)「視覚確認は user に依頼」 を、 image limit が "速いから" でなく "そうするしかない" に格上げ)。 自分への「目視で確認」 は責任放棄 + 循環検証の温床 (= 削除に使った判定で見ると漏れが見えない、 [`manual-review-required`](#manual-review-required))。

⚡ **reflex — 1 回 fail を確認したら image 再試行を即やめる**: 画像が読めないと分かったら、 **同じ画像読み込みを何十回も retry しない**。 in-session では回復しないので retry は時間と budget の純粋な浪費 + user を待たせる。 1 回の明確な fail で確定とみなし、 即座に手段を切り替える: ① **text 抽出で代替して続行** (= 大半はこれで足りる、 §上記) → ② visual が必須なら **user に relay 依頼** → ③ それも無理なら **新しい session に移る** (= image budget は session 単位なのでリセットされる)。 「もう一度試せば読めるかも」 は false hope。 同型 reflex は automation 全般に適用 (= [`docx-pdf-stale-cache`](#docx-pdf-stale-cache) の Word automation ループも同じ「N 回で諦めて fallback」)。

origin: ある官製様式の修正で、 事務側の赤入れ PDF を全ページ画像化して赤字を追ううちに image limit に到達 → 以後 Claude は画像を一切読めず → docx 構造 + PDF テキスト基準の検証に切替 + 事務側の赤入れマークは user が page-by-page で relay して完遂 (= 読めない画像を何度も読み直そうとして時間を浪費したのが反省点)。

---

## <a id="multi-sheet-form"></a>多 sheet form の構造理解と sheet 全 sweep 義務

xlsx form template は通常 **複数 sheet 構造** で、 sheet 間 数式自動連動 + 横並び left/right page 分割 等の特殊構造が頻繁。 「sheet = 縦長 1 form」 reflex equate が複数の落とし穴を作る。

> 🔑 **全シート把握原則 (read は hidden を skip しない)**: dump / sweep / verify など **読み取り系は常に hidden を含む全シートを対象**にする。 `if sheet_state=='hidden': continue` で skip すると同型 cell・印欄・数式連動先を見落とす。 hidden cell は `[HIDDEN]` marker を併記して把握し、 「直すか / user 確認か」 はその上で判断する。 ⚠️ **hidden 化する (write) のは別問題**で user 明示時のみ ([`hidden-sheet-user-expectation`](#hidden-sheet-user-expectation))。 = read は全把握 / write は慎重、 の非対称。

### <a id="all-sheet-sweep"></a>sheet 全 sweep 必須 (= form fill 完了直前の checklist)

```python
wb = openpyxl.load_workbook(path, data_only=False)
for sn in wb.sheetnames:
    ws = wb[sn]
    print(f'[{sn}] state={ws.sheet_state} / max_row={ws.max_row} / max_col={ws.max_column}')
```

各 sheet (= hidden 含む全シート、 上記 全シート把握原則) を inspect + 「私が fill した sheet 以外で同型 narrative cell が残っていないか」 を grep (hidden cell は `[HIDDEN]` marker で把握)。 「form の中心 sheet (= row 1-50 part)」 だけを fill して「form 全体 fill 完了」 と reflex equate するな。

### <a id="cross-sheet-formula-chain"></a>数式自動連動 cell の chain effect

xlsx form 内に `=IF(他sheet!cellA="","",他sheet!cellA)` 等の **数式自動連動 cell** が頻繁。 master sheet の cell を fill すると別 sheet の参照 cell も自動 update = 同型 overflow が複数 sheet に伝播する:

- 例: 出張願 sheet M21 (= 用務) → 出張報告書 sheet M29 が `=IF(...,出張願!M21,...)` で連動 → M21 overflow が M29 でも同型に発生 + 出張報告書 sheet を inspect していないと user 指摘まで気付かない
- **対策**: form fill 後に sheet 間 `=` で始まる数式 cell を grep + 全参照先 sheet の同 cell visual も check

```python
for sn in wb.sheetnames:
    ws = wb[sn]
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith('=') and '!' in cell.value:
                print(f'[{sn}] {cell.coordinate}: {cell.value!r}')  # = 別 sheet 参照を grep
```

### <a id="side-by-side-page-split"></a>横並び left + right page 分割構造

1 sheet 内に「**左半分 (= col A-AI) + 右半分 (= col AP-BV) の横並び 2 page** 構造」 が存在する form あり (= 学術出張報告書、 海外帰国届、 等)。 sheet = 縦長 1 form と reflex equate すると wrong:

- print_area = `A1:BV100` + scale fit で 1 page 圧縮 → 文字 unreadable + clip
- user 「~~~ が無くなってる」 「~~~ がはみ出してる」 で初めて気付く typical pattern

**対策**: print_area を **multiple ranges** で設定 (= [`multiple-print-areas`](#multiple-print-areas) 参照)。 加えて column 範囲を dump 時に sheet 全 inspect (= col AP+ も visible にする) + form の visual layout を user PDF で確認。

### <a id="hidden-sheet-user-expectation"></a>hidden sheet 判断は user 期待に依存

「帰国後 fill 想定」 「印刷不要」 等の理由で `ws.sheet_state = 'hidden'` 設定する判断は **user 期待を misread する risk** あり (= 例: 出張報告書 sheet を「帰国後だから hidden」 と判断 → user 「出張報告書もいる」 で reject)。

- マニュアル / template の sheet 構成は通常「提出パッケージに含める全 sheet が visible」
- hidden 化 = user 明示指示があった時のみ実行
- 判断不明なら user 確認

### <a id="same-pattern-grep-sweep"></a>同型文字列 grep 全 cell sweep (= user 指摘 1 cell scope trap 防止)

user 指摘で 1 cell の修復を行う時、 **同型文字列 (= 同じ narrative pattern) を含む全 cell を grep で sweep** + 全部修復する:

```python
target_keywords = ['架空大学', '架空県', '架空キーワード']  # 例は架空 (実案件の固有値を書かない)
for sn in wb.sheetnames:               # hidden も含む全シート (= 全シート把握原則)
    ws = wb[sn]
    mark = ' [HIDDEN]' if ws.sheet_state == 'hidden' else ''   # skip せず marker 併記
    for row in ws.iter_rows():
        for cell in row:
            v = cell.value
            if isinstance(v, str) and any(k in v for k in target_keywords):
                print(f'[{sn}{mark}] {cell.coordinate} ({len(v)}文字): {v[:60]!r}')
```

「user 指摘 1 cell scope = 私の修復 scope」 reflex trap (= literal interpretation trap) は同型 cell を含む multi-sheet で連鎖失敗する。 → user が 1 cell を指摘しても、 その文字列を全 sheet grep して同型 cell を横断修正する (=「user 指摘文字列の grep 全 cell sweep」 を form fill domain で必須化)。

---

## <a id="print-area-pagebreak"></a>印刷範囲 / page break / scale の設定

xlsx 印刷 setup は openpyxl で `print_area` + `page_setup.scale` + `pageSetUpPr.fitToPage` + `row_breaks` / `col_breaks` の組合せで決まる。 各 attribute の interaction を理解する。

### <a id="print-area-tradeoff"></a>print_area の設定 trade-off

- `print_area = None` (= template 原状態): user が Excel UI で手動印刷範囲設定
- `print_area = "A1:AH100"` (= 任意設定): 私の判断が wrong だと user 期待と乖離 + page 数 wrong

**Best practice**: template に `print_area` 既設定があれば触らない (= origin keep)。 未設定なら user 期待 (= PDF or 口頭) を先に取ってから設定。 「任意設定 → user 指摘 → 修復」 連鎖を避ける。 ⚠️ ただし**体裁を能動的に直す**局面 (= 余白偏り・1 sheet を複数ページに) は例外で詰める → [`print-area-bbox-fit`](#print-area-bbox-fit) / [`one-sheet-multi-page-split`](#one-sheet-multi-page-split)。

### <a id="guide-and-form-on-one-sheet"></a>手引きと様式が 1 枚の sheet に同居し、 印刷範囲の無い雛形

表計算の web サービスから書き出された雛形で実測した形。 そのまま刷ると 3 か所で崩れる:

- **頁**: 上半分の記載の手引きが 1 枚目に入り、 様式が途中で 2 枚に割れる (印刷範囲が無く、 横だけを合わせる設定になっている)。 雛形に「ここから下を提出」 の印や行の番号が書いてあれば、 それを出どころにして範囲を決め、 刷る写しの側で当てる (上の [print_area の当て方](#openpyxl-clears-formula-cache))。 雛形の file には設定を書き足さない。
- **見出しの右の狭い cell**: 「所属：」 のような見出しのすぐ右が幅の狭い cell で、 記入用の下線はその次の cell に引いてあることがある。 すぐ右に書くと字が切れる = 書く先は、 見出しの右で下の罫線を持つ最初の cell。
- **折り返しの無い備考欄**: 隣の欄は折り返すのに、 末尾の備考欄だけ折り返しの設定が無く、 長い文が右で切れる。 その cell だけに折り返しと隣の欄と同じ字の大きさを足す ([`xlsx-zip-set-cells.py`](../scripts/xlsx-zip-set-cells.py) の `styles`)。

後の 2 つは、 値の検査では見えず [`check-form-clipping.py`](../scripts/check-form-clipping.py) が止める。

### <a id="fittopage-vs-scale"></a>fitToPage vs scale 明示

```python
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 1
```

→ Excel が「1 page に縮小 fit」 mode で全 content を 1 page に圧縮、 文字 clip 可能性。 通常 form では wrong (= row_breaks / col_breaks が ignored される可能性)。

⚠️ **`fitToPage=True` だけでは縦に効かない罠**: `fitToHeight=0` (= template 既定値 = 無制限) のままだと、 fitToPage を立てても**縦は fit せず scale 任せで縦溢れ**する (= 出張様式で全 sheet が `fitToPage=True ∧ fitToHeight=0 ∧ scale=75/36` で溢れていた実例)。 1 ページに収めるなら **`fitToWidth=1` と `fitToHeight=1` を両方明示**する (= 0 は「無制限」 で 1 は「1 ページ」、 別物)。

```python
ws.sheet_properties.pageSetUpPr.fitToPage = False
ws.page_setup.scale = 85  # = 85% 縮小
ws.page_setup.fitToWidth = 0
ws.page_setup.fitToHeight = 0
```

→ scale 明示で「横 page 内、 縦自然 break」 になる。 row_breaks / col_breaks で manual page break。

### <a id="multiple-print-areas"></a>multiple print_areas (= 横並び form 用)

```python
ws.print_area = 'A1:AI100,AP1:BV100'
```

カンマ区切りで multiple print areas、 left + right を別 page で印刷 (= [`side-by-side-page-split`](#side-by-side-page-split) の横並び form 用)。 sheet 内 1 件の print_area attribute に複数範囲を comma 区切りで列挙。

### <a id="row-col-breaks"></a>row_breaks / col_breaks (= manual page break)

```python
from openpyxl.worksheet.pagebreak import Break
ws.row_breaks = openpyxl.worksheet.pagebreak.RowBreak()
ws.row_breaks.append(Break(id=63, max=ws.max_column, min=0))
```

row 63 と 64 の間に horizontal break = page 1 (row 1-63) + page 2 (row 64+)。 横並びは `ws.col_breaks` で同型。

### <a id="print-setup-visual-confirm"></a>印刷 setup 変更後の PDF visual confirmation 義務

[`pdf-visual-confirm`](#pdf-visual-confirm) と同型: 印刷 setup 変更後は必ず PDF visual confirmation を user PDF or AppleScript で実行。 「私の setting だけで OK」 reflex stop しない。 印刷範囲設定 は visual rendering の中で最も「私の判断 vs user 期待」 乖離が起きやすい domain。

### <a id="print-dialog-whole-workbook"></a>user 印刷時の dialog 「ブック全体」 vs 「アクティブシート」

Excel UI の印刷 dialog で **default 「アクティブシート」** の場合あり (= 当面 visible な sheet 1 つのみ印刷)。 multi-sheet form の印刷時 user に「**ブック全体**」 選択を **明示 案内**:

- 「印刷 dialog で『ブック全体』 を選択してください (= 全 sheet 印刷)」 を必ず案内
- 「ブック全体」 を選ばないと hidden 化していない sheet が含まれない → user 「~~~ がない」 連鎖の trigger

---

## <a id="multi-sheet-pdf-assembly"></a>多 sheet xlsx → 提出用 PDF: ページ分割・余白・体裁の作り込み

複数 sheet の様式 xlsx を「**提出用 PDF** (= 各 sheet が 1 ページ、 体裁が整った成果物)」 に変換する end-to-end の作り込み。 単純な [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) 一発では「不要 sheet が混ざる / 1 sheet を 2 ページに割れない / 表が縮小して余白が偏る / 表末尾に点線が浮く」 が起きる。 これらを潰す slug 群 + それを順に適用する RECIPE。

> 🍳 **RECIPE (= 端から端まで、 週次の様式 PDF 業務はこの順で)**:
> 1. **構造把握**: [`form-dump-first`](#form-dump-first) で全 sheet を dump → 提出に含める sheet / 1 sheet を 2 ページに割る sheet を決める ([`multi-sheet-form`](#multi-sheet-form))
> 2. **fill**: [`openpyxl-xlsx-fill`](#openpyxl-xlsx-fill) 各則で記入 → [`all-sheet-sweep`](#all-sheet-sweep) + [`same-pattern-grep-sweep`](#same-pattern-grep-sweep) で全 sheet sweep + 同型文字列の横断修正 + [`label-vs-input-antipattern`](#label-vs-input-antipattern) を踏まない
> 3. **ページ体裁**: [`print-area-bbox-fit`](#print-area-bbox-fit) で印刷範囲を実内容に詰める + [`even-margins-centering`](#even-margins-centering) で余白均等化 + [`trailing-print-artifact`](#trailing-print-artifact) の点線を除去
> 4. **出力**: [`excel-pdf-whole-workbook-export`](#excel-pdf-whole-workbook-export) (= 不要 sheet を temp で削除) + 必要なら [`one-sheet-multi-page-split`](#one-sheet-multi-page-split) → [`fitz-pdf-toolkit`](#fitz-pdf-toolkit) で結合 (⚠️ 結合 index は hardcode したまま構成変更すると黙ってずれる → [`fitz-insert-pdf-index-clamp`](#fitz-insert-pdf-index-clamp) の page-count assert を焼き込む)
> 5. **検証**: [`pdf-visual-confirm`](#pdf-visual-confirm) (= 全ページ目視、 LAYOUT) + [`pdf-margin-pixel-measure`](#pdf-margin-pixel-measure) (= 余白を px 実測) + [`image-budget-exhaustion`](#image-budget-exhaustion) (= 画像は 1 枚ずつ・fail したら即 text 切替、 budget 節約)
> 6. **永続化**: 生成手順が複雑・反復するなら [`expensive-intermediate-artifacts.md`](expensive-intermediate-artifacts.md) 準拠で生成 script をリポに置く (= 毎回手で組み直さない)

### <a id="excel-pdf-whole-workbook-export"></a>Excel の PDF 書き出しは workbook 全体を出す (= sheet 選択は効かない) → ほかの sheet を隠してから出す

**症状**: macOS の Excel osascript で `save as active sheet of wbk ... file format PDF` (や `save as worksheet "名" of wbk ...`) を撃つと、 active sheet だけでなく **workbook 内の全 visible sheet が各 print_area で連続ページ出力**される (= observed: Excel for Mac。 2 sheet の book の 2 枚目を指定して 2 ページ出た実測あり)。 書き出されるのは **visible な sheet だけ** = 隠した sheet は出ない (実測)。 [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) の表の Excel engine の「✓ 1 sheet」 は、 script がこの性質を使って成り立たせている: sheet 名を渡されると、 保存せずに閉じる写しの上でほかの worksheet を `set visible of (worksheet i of wbk) to false` で隠してから書き出す (`repeat with ws in worksheets` に `sheet hidden` を当てる形は -50 で落ちた)。 手で osascript を書くときも同じく隠す。

⚠️ <a id="locked-structure-no-hide"></a>**ブックの構造が保護された様式** (`xl/workbook.xml` の `<workbookProtection … lockStructure="1"/>`) では、 写しの上でも他の sheet を隠せず、 sheet 名を渡した書き出しは `-10006` で止まる (実測)。 保護は外さない = sheet を空で渡してブックごと PDF にし、 要る頁を選ぶ。 `xlsx-to-pdf.sh` は sheet 名を渡されたとき、 Excel を起こす前にこの保護を見て止まり、 この形を案内する。

**複数 sheet を選んで出す解法 (= 出力ページを制御する)**: Excel の写しの上で出したくない sheet を隠して書き出すのが第一 (隠すだけなので、 残す sheet の数式の参照は壊れない)。 openpyxl で組むなら temp copy を作り、 **出したくない sheet を `wb.remove()` してから**出力する。 出力 PDF のページ順 = temp に残した visible sheet の順。

```python
import openpyxl
wb = openpyxl.load_workbook("form.xlsx")
for name in ["不要シートA", "不要シートB", "マスタ"]:   # 提出に含めない sheet
    wb.remove(wb[name])
wb.save("/tmp/temp.xlsx")          # これを xlsx-to-pdf.sh / osascript で PDF 化 → 残した sheet 順のページ
```

⚠️ **数式参照の罠**: 削除する sheet を **残す sheet が数式参照していると、 Excel は open 時に再計算して #REF** になる (= 例: 報告書 sheet が `=日程表!C10` を持つのに 日程表 sheet を消す)。 削除前に [`cross-sheet-formula-chain`](#cross-sheet-formula-chain) の grep (`=...!`) で参照関係を確認し、 **参照先 sheet は消さず残す** (印刷したくないだけなら下記 [`one-sheet-multi-page-split`](#one-sheet-multi-page-split) の「全 sheet 出力して fitz で必要ページだけ抜く」 でも可)。

### <a id="one-sheet-multi-page-split"></a>1 sheet を複数ページに分割する (= print_area 切替 → 個別出力 → 結合)

**症状**: 1 つの sheet に 2 ページ分の内容がある (= 上半分が本体、 下半分が別表)。 これを 2 ページの PDF にしたい。 `fitToHeight=1` だと 1 ページに潰れ、 `row_breaks` で割っても **soffice も Excel も manual break を無視しがち** ([`soffice-excel-fidelity`](#soffice-excel-fidelity)) で安定しない。

**確実な解法**: **print_area を切替えて 2 回出力 → fitz で結合**。 同じ workbook を temp_A (= 上半分の print_area) と temp_B (= 下半分の print_area) の 2 つ作り、 それぞれ PDF 出力 → 必要ページを抜いて結合する。 数式参照先 sheet は両 temp に残すので #REF にならない。

```python
def build(out, report_pa):
    wb = openpyxl.load_workbook("form.xlsx")
    for n in REMOVE: wb.remove(wb[n])         # 不要 sheet 削除 (参照先は残す)
    wb["報告書"].print_area = report_pa        # 同 sheet で print_area だけ変える
    wb.save(out)
build("/tmp/A.xlsx", "A1:AJ45")    # 上半分 (= 本体。 余白を詰めるなら実内容 bbox に → print-area-bbox-fit)
build("/tmp/B.xlsx", "A46:AJ93")   # 下半分 (= 別表)
# → A.xlsx / B.xlsx を各 PDF 化 (excel-pdf-whole-workbook-export) → fitz で
#   A[本体ページ] + B[別表ページ] + A[残りページ] の順に結合 (fitz-pdf-toolkit)
```

### <a id="print-area-bbox-fit"></a>print_area は実内容の bounding box に詰める (= 広いと fitToHeight で縮小+余白偏り)

**症状**: 表が小さく、 右 (や上下) の余白が過大。 **原因 = print_area が実内容より広い** (= 空列・空行を含む)。 `fitToWidth=1 ∧ fitToHeight=1` は「縦横**両方**に収まる scale (= min を取る)」 なので、 縦長 sheet で print_area に空行が多いと**縦が binding** になり全体が縮小 → その分 横に余白が出る。 [`print-area-tradeoff`](#print-area-tradeoff) (= 触らない原則) の例外で、 体裁を能動的に直す局面。

**解法**: print_area を **実内容の bounding box** に詰める。 bbox は「**値 OR 罫線がある cell**」 を scan して求める (= 値だけだと罫線枠を取りこぼす)。

```python
minc=maxc=minr=maxr=None
for r in range(1, 200):
    for c in range(1, 60):
        cell = ws.cell(row=r, column=c); b = cell.border
        has = cell.value not in (None,"") or any(s and s.style for s in (b.top,b.bottom,b.left,b.right))
        if has:
            minr = r if minr is None else min(minr,r); maxr = r if maxr is None else max(maxr,r)
            minc = c if minc is None else min(minc,c); maxc = c if maxc is None else max(maxc,c)
# → ws.print_area = f"{get_column_letter(minc)}{minr}:{get_column_letter(maxc)}{maxr}"
```

### <a id="even-margins-centering"></a>余白を均等にする (= page_margins 統一 + 水平/垂直 中央寄せ)

**症状**: 内容が左 (や上) に寄り、 余白が偏る。 様式 template は **L/R と T/B の page_margins が非対称** (= 実例: T/B 0.748" vs L/R 0.236") なことが多く、 中央寄せも未設定。

**解法**: (1) `page_margins` を均等値に。 (2) `print_options.horizontalCentered` + `verticalCentered` を True に。

```python
ws.page_margins.left = ws.page_margins.right = ws.page_margins.top = ws.page_margins.bottom = 0.4
ws.print_options.horizontalCentered = True
ws.print_options.verticalCentered   = True
```

⚠️ **Excel は両 centered を尊重するが soffice は verticalCentered を無視** ([`soffice-excel-fidelity`](#soffice-excel-fidelity))。 注: 内容の縦横比が page と違うと、 binding でない側の余白は (歪ませず拡大した結果) **残る** — それを中央寄せで左右・上下に**均等配分**するのが目標 (= 余白ゼロではなく「偏りゼロ」)。 確認は [`pdf-margin-pixel-measure`](#pdf-margin-pixel-measure) で px 実測。

### <a id="fitz-pdf-toolkit"></a>PyMuPDF (fitz) で PDF を render / crop / 結合 / ページ数確認

xlsx→PDF の検証・加工の万能道具。 soffice / pdftoppm 不在でも動く (= 当 setup の標準)。

```python
import fitz
from PIL import Image
doc = fitz.open("out.pdf"); print(doc.page_count)
# 1. render to PNG (倍率は Matrix。 大きすぎると Read 不可 → image-budget-exhaustion)
pix = doc[4].get_pixmap(matrix=fitz.Matrix(1.7, 1.7))
img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
img.thumbnail((850, 1180)); img.save("/tmp/p5.png")          # Read で目視
crop = img.crop((x0, y0, x1, y1)); crop.save("/tmp/c.png")   # 問題箇所を拡大
# 2. PDF 結合 (= one-sheet-multi-page-split の仕上げ)
A, B = fitz.open("A.pdf"), fitz.open("B.pdf"); out = fitz.open()
out.insert_pdf(A, from_page=0, to_page=4)   # A の 0-4 ページ
out.insert_pdf(B, from_page=4, to_page=4)   # B の 5 ページ目を挿入
out.insert_pdf(A, from_page=5, to_page=5)
out.save("提出用.pdf")
# 3. 全ページを 1 枚に tile (= contact sheet。 N ページを 1 Read で一望 → image budget 節約)
import math
ts = []
for p in doc:
    px = p.get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
    ts.append(Image.frombytes("RGB", [px.width, px.height], px.samples))
cols = 4; rows = math.ceil(len(ts) / cols)
w = max(t.width for t in ts); h = max(t.height for t in ts)
sheet = Image.new("RGB", (w * cols, h * rows), "white")
for i, t in enumerate(ts): sheet.paste(t, ((i % cols) * w, (i // cols) * h))
sheet.thumbnail((1400, 1400)); sheet.save("/tmp/contact.png")   # 1 枚で全ページ点検
```

⚠️ contact sheet は **全体把握用** (= ページ抜け・空白ページ・大崩れ・ページ数違いを 1 Read で検出、 [`image-budget-exhaustion`](#image-budget-exhaustion) を温存)。 細部 (= 罫線欠け・文字 clip・誤字) は解像度が足りないので**個別ページ render で確認**する (= 役割分担: contact sheet で当たりを付け → 怪しいページだけ拡大)。

### <a id="fitz-insert-pdf-index-clamp"></a>⚠️ `insert_pdf` の from_page/to_page は範囲外 index を silent clamp する → 構成変更で結合がずれても黙って通る + page-count assert を焼き込む

**症状**: 上の結合 pattern (= `insert_pdf(A, from_page=…, to_page=…)` を hardcode した生成 script) を流用しつつ**パッケージ構成を変えた** (= 提出 sheet を 1 枚減らした/増やした) とき、 出力 PDF のページが**黙って重複・欠落**する。 実例: 7 ページ構成の script から 1 sheet を REMOVE して 6 ページ構成にしたのに `insert_pdf(A, from_page=5, to_page=5)` (= 旧構成の最終ページ) を残したら、 5 ページしかない A に対して **fitz が範囲を clamp して最終ページをもう一度挿入** = 同一ページが 2 回入った 7p の PDF が **エラーなしで**生成された。

**原因**: PyMuPDF の `insert_pdf` は from_page/to_page が範囲外でも **raise せず有効範囲に丸める** (= 仕様)。 結合 index の hardcode は「元 PDF のページ数」 という暗黙の前提を持ち、 sheet の追加/削除 (= [`excel-pdf-whole-workbook-export`](#excel-pdf-whole-workbook-export) の REMOVE list 変更) がその前提を黙って壊す。

**対処 (= 3 層、 上から必須)**:
1. **出力ページ数の assert を script に焼き込む** (= 最安の網。 構成変更で index がずれた瞬間に fail する):
   ```python
   out.insert_pdf(A, from_page=0, to_page=4); out.insert_pdf(B, from_page=4, to_page=4)
   assert out.page_count == 6, f"expected 6 pages, got {out.page_count}"
   ```
   ⚠️ ただし assert が catch するのは「合計数が変わる」 ずれのみ (= 重複 1 + 欠落 1 が同時に起きると数は合う) — 必ず 2 と併用。
2. **結合後に各ページを text で同定** ([`fitz-pdf-toolkit`](#fitz-pdf-toolkit) の `get_text` で先頭 80 字 → ページ見出しが期待順か確認)。 重複挿入は「同一 text のページが 2 枚」 で一目で分かる。
3. **REMOVE list / パッケージ構成を変えたら concat の index 定数を必ず点呼** (= 流用時 checklist。 index は「変更した sheet 数」 だけでなく元 PDF のページ順にも依存するので、 迷ったら 2 の text 同定で決める)。

origin: 2026-07 (7p→6p 構成変更で旧 index が最終ページを重複挿入、 page-count assert 追加で構造的に再発防止)。

### <a id="pdf-annotation-markup-read"></a>共同編集者の「青字 / 赤字」 マークアップは text 色でなく注釈 (ink / Stamp) のことがある

PDF を受け取って「青字 = ここを直して / 赤字 = ここが誤り」 と指示されたとき、 その色は **PDF の text レイヤの色とは限らない** — スマホ等で描いた **手書き注釈 (ink / Stamp annotation)** であることが多い。 この場合 `page.get_text("dict")` の span 色は **全部黒** (`#000000`) に見え、 色で拾おうとすると 0 件で空振りする。

**診断 (text 色か注釈 ink か)**:

```python
import fitz
doc = fitz.open("marked.pdf")
for pno, page in enumerate(doc):
    # (a) text レイヤに色があるか: span color の集合 (黒 = 0)
    cols = {s["color"] for b in page.get_text("dict")["blocks"]
            for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()}
    # (b) 注釈があるか: annots() — 手書き系は Stamp(13) / Ink(15) 等 (a.type で実型確認)
    for a in (page.annots() or []):
        print(pno + 1, a.type, a.rect)      # a.rect = マークの位置 (= crop に使う)
```

全 span が `0` (黒) なのに `annots()` に Stamp がある → **色は注釈 ink 側**。

**読み取り (= Claude が ink を直接読む)**: 注釈を **含めて** render し、 注釈の `rect` 周辺に高 DPI で crop して手書きを読む。

```python
page = doc[pno]
pix = page.get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), annots=True,  # annots は既定 True (明示は意図表示)
                      clip=fitz.Rect(28, 420, 567, 500))                     # a.rect 周辺を拡大
pix.save("/tmp/markup.png")    # Read で手書きの訂正テキストを読む
```

⚠️ **肝は「ink は text でなく注釈なので `get_text` では拾えず、 render (画像化) してはじめて見える」** こと (`get_pixmap` の `annots` は **既定 True** なので render すれば注釈は出る — 明示 `annots=True` は意図を示すだけで必須ではない)。 [`fitz-pdf-toolkit`](#fitz-pdf-toolkit) の render に、 診断 (`annots()` で位置を特定) と注釈 rect への高 DPI crop を足したのが本節。 これは [`visual-check-by-user`](#visual-check-by-user) の「手書き赤入れは user に見てもらって relay」 を、 **image budget があるとき Claude が直接 ink を読む**経路で補完する (= budget 枯渇時は従来どおり user relay、 [`image-budget-exhaustion`](#image-budget-exhaustion))。

**補完ケース (= 色が text レイヤにある場合)**: 上は ink 注釈で「色で拾う → 0 件」 の側だが、 逆に **マークアップの色が text レイヤ (= 着色した `<w:t>` span)** にあるなら、 span 色を直接読んで triage bucket に振り分けられる (= render 不要、 決定論)。 span を走査して `span["color"]` (RGB int) を分類する:

```python
import fitz
doc = fitz.open("marked.pdf")
for page in doc:
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                c = s["color"]; r = (c >> 16) & 0xFF; g = (c >> 8) & 0xFF; bl = c & 0xFF
                if r > 120 and g < 100 and bl < 100:      bucket = "red=直す"        # fix this
                elif bl > 120 and r < 100 and g < 120:    bucket = "blue=コメント削除"  # delete guidance/comment
                else:                                     continue                  # 黒 = 本文
                # bucket ごとに s["text"] を集める
```

⚠️ どちらの経路かは [`pdf-annotation-markup-read`](#pdf-annotation-markup-read) 冒頭の診断 (span 色の集合が全黒か / `annots()` に Stamp があるか) で先に確定させる。

### <a id="pdf-margin-pixel-measure"></a>余白を px で客観測定する (= render → 非白 bbox)

「余白が均等か」 のような体裁判断を**目視に頼らず数値で**詰める。 render image を grayscale 化 → 非白 pixel の bbox → 上下左右の余白 px を出す。 [`even-margins-centering`](#even-margins-centering) の前後で測れば改善を定量化できる。

```python
import numpy as np
g = np.asarray(img.convert("L")); m = g < 250          # 非白 = 内容
ys = np.where(m.any(axis=1))[0]; xs = np.where(m.any(axis=0))[0]; H, W = g.shape
print(f"margins px: L={xs.min()} R={W-1-xs.max()} T={ys.min()} B={H-1-ys.max()}")
# L≈R かつ T≈B なら偏りなし。 片側だけ突出していれば print-area / centering を調整
```

⚠️ これは **LAYOUT (体裁) の客観化**であって [`pdf-visual-confirm`](#pdf-visual-confirm) の全ページ目視を**置き換えない** (= 文字 clip・罫線欠け・誤字は bbox では出ない)。 目視 + px 実測の併用。

### <a id="soffice-excel-fidelity"></a>soffice と Excel の体裁差 (= verticalCentered / page break の扱い)

同じ xlsx でも render engine で結果が変わる。 体裁に効く差:

| 設定 | soffice (LibreOffice) | Excel (osascript) |
|---|---|---|
| `print_area` / `fitToWidth` / `fitToHeight` | 尊重 | 尊重 |
| `horizontalCentered` | 尊重 | 尊重 |
| `verticalCentered` | **無視** | 尊重 |
| `row_breaks` / `col_breaks` (manual break) | **無視しがち** | 概ね尊重 (但し fitToPage と競合時は break 無効、 [`fittopage-vs-scale`](#fittopage-vs-scale)) |

→ 中央寄せ・manual break に依存する体裁は **Excel engine で出す**。 soffice 不在マシン (= 当 setup) では [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) が自動的に Excel engine に fall back する。

### <a id="trailing-print-artifact"></a>表末尾の「浮いた点線」 = 印刷範囲に余分な末尾行/半スロットが入っている

**症状**: 表の下に、 表本体から離れて「**浮いた横点線**」 が 1 本出る。 user に「これ何?」 と聞かれる典型。

**原因**: print_area に **template の最後の余分な行 (= 空スロット / 半スロット)** が入っており、 その行が**側罫線を失って下罫線 (hairline) だけ残る**と、 表から切り離された点線に見える。

**解法**: print_area を **最後の「実線区切り (= 罫線が全幅に通った完全な行)」 まで**に詰める ([`print-area-bbox-fit`](#print-area-bbox-fit) の特殊形)。 逆に表の最下行で**左端だけ下罫線が欠ける**症状は merged cell の anchor 罫線漏れ ([`merged-cell-write-topleft`](#merged-cell-write-topleft) の罫線版)。

---

## <a id="label-overwrite-detection-limit"></a>label overwrite 機械検証 limit + 手 review 必須

`diff-form-xlsx.py` の `LABEL_OVERWRITE` 検出は完全でない:

- **検出範囲**: template cell value が「label-like suffix」 (= 「の必要性」 「の明細」 等、 [`diff-form-xlsx-detection`](#diff-form-xlsx-detection) 参照) で終わり、 fill 後に value が input narrative に置き換えられた場合
- **検出漏れ pattern**: template cell value が「月日」 「交通費経路」 「研究種別選択」 等の **短い header label** で、 fill 後に value が input data に置き換えられた場合 → script は **VALUE_CHANGED** 扱いで pass (= LABEL_OVERWRITE 検出せず)

### <a id="detection-miss-example"></a>典型検出漏れ事例

```
3_ 旅費請求書 row 27 = header row (= label):
  B27 = '月日' / F27 = '交通費経路' / W27 = '運賃' / AC27 = 'その他'
3_ 旅費請求書 row 28+ = actual input row

→ 私が B27 / F27 を input で fill = label overwrite (= 様式 label 上書き禁止 violation)
→ diff-form-xlsx.py は「VALUE_CHANGED: B27 月日 -> 2026-06-12」 と表示するだけで LABEL_OVERWRITE 検出せず
→ 「✓ No label overwrites detected」 で pass → 手 review なしで stop → user 指摘で発覚
```

### <a id="manual-review-required"></a>手 review 義務

機械検証 pass = OK reflex で「✓ pass」 stop しない:

- VALUE_CHANGED 出力を **逐一 chat に expose** + template value を確認 (= 「月日」 「交通費経路」 等の **header label を input で上書きしていないか?**)
- 「VALUE_CHANGED is harmless」 reflex を疑う (= 大半は dropdown / chk box の placeholder 置換で valid だが、 header label 上書きが混入する pattern あり)
- row 27 が header / row 28+ が input、 等の form 構造を **dump で確認**してから fill 開始

### <a id="header-row-detection-helper"></a>dump 時の header row 識別 helper

```python
# dump 時に「同 row の複数 cell に短い label-like value が並んでいる」 = header row 候補
for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=ws.max_row), 1):
    text_cells = [c for c in row if isinstance(c.value, str) and 1 <= len(c.value) <= 10]
    if len(text_cells) >= 3:
        print(f'  row {row_idx} candidate header: {[(c.coordinate, c.value) for c in text_cells]}')
```

短い text cell が同 row に 3 件以上 = header row 候補 → fill 対象から除外。

---

## <a id="business-trip-proof-forward"></a>学外団体主催出張の用務証明書類 forward flow

公的研究費 (= 科研費等) 規程で **学外団体主催出張 = 用務証明書類添付必須** (= 国内旅費規程典型 第 5 条 3 「学外団体主催の会合に出張する場合は、 このことを証明し得る書類の写しを日程表に代えて出張届に添付しなければならない」)。 紙の印刷物添付以外に、 **公式 announcement mail を事務窓口 ML 宛 forward** が代替 method。

### <a id="forward-mail-template"></a>forward mail 構造 (= template)

```
{事務窓口} 御中

{出張概要 1 文} の出張にあたり、 用務証明書類として公式案内のメールを
転送いたします。

科研費は {grant 課題名 + 課題番号} から支出予定です。

{(optional) 同研究会には {同行者 list} も参加します。}

よろしくお願いいたします。

{送信者名}

---------- Forwarded message ----------
From: {original sender}
Date: {original date}
Subject: {original subject}
To: {original to}

{original body — full retain、 truncate しない}
```

### <a id="forward-mail-components"></a>構成要素

- **宛名**: 事務窓口 ML (= 個人姓不明) なら「**御中**」、 個人なら「**姓 + 様**」 (= 一般 email 慣行)
- **用務概要 1 文**: 「{日付} {event 名} ({場所}) の出張」 で identifying info を contain
- **grant source note**: 「{grant 課題名}」 + 「課題番号 {番号}」 を明示 (= 出張支出 source の事務 verification 用)
- **同行者 list (= optional)**: 同 organization から複数名参加なら 1 行 list、 事務窓口で bulk 処理しやすくなる
- **Subject**: `Fwd: {original subject} — 出張用務証明書類` 等で **目的明示** (= 単純 `Fwd:` だけだと用途不明)

### <a id="forward-record-sync"></a>内部 record の同 turn 同期

forward mail send 後、 同 turn で:
1. `inbox/{月}.yaml` に entry (= category=送信済、 messageId、 cross_ref で全関連 entry 双方向接続)
2. `<project-thread-repo>/threads/<project>.yaml` に同型 thread entry
3. 関連 grant / event repo の cross_ref も update
4. 全 repo commit + push (= cross-repo drift 圧力 4「同 session 完結」 規律)

「mail send + yaml 記録 → 完了」 ではなく「mail send + yaml 記録 + commit + push → 完了」 を 1 unit として扱う (= 別 session の救済に依存しない)。

---

## <a id="external-vs-internal-form"></a>学外者 form vs 学内者 form の構造差認識

機関ごとに「**学内者 (= 教育職員) 用**」 と「**学外者 (= 大学院生 / 共同研究者) 用**」 で別 form template あり。 **印鑑構造 / 承認 chain が根本的に異なる**:

### <a id="external-internal-structure-diff"></a>典型的 構造差 (= 機関別 form 設計の一般 pattern)

| | 学内者 (= 教育職員) 用 | 学外者 (= 大学院生 / 共同研究者) 用 |
|---|---|---|
| 申請者 | 教員本人 | 出張依頼者 (= 研究代表者・分担者) |
| 承認 chain | 学長宛 + 学科主任 + 部局長 + 経理 / 人事 / 学務課 | 出張依頼者印 + 出張者印 のみで完結 |
| 提出物 | 出張願 + 日程表 + 旅費請求書 + 出張報告書 | 依頼書 + 承諾書 + 旅費請求書 + 日程表 |
| 出張先機関の印 | **不要** (= 機関ごとに異なる運用、 source 機関側完結が一般) | 同左 (= form 設計上 source 機関側で完結) |

### <a id="seal-field-verify-method"></a>user 質問への verify method (= 印欄存在問合せ reflex)

印欄の有無・位置・承認 chain は form (学外 / 学内 / 機関) で異なるので、 user 「{役職} 印欄ない?」 「{機関名} の承認印は?」 等の質問は推測で答えず必ず grep verify する。 **method の正本は [`seal-approval-sweep`](#seal-approval-sweep) 体系**: keyword set = [`seal-keyword-set`](#seal-keyword-set)、 template との grep+diff = [`seal-diff-with-template`](#seal-diff-with-template) (=「消えた」 TPL のみ存在 /「元から無い」 TPL+EDIT 両方 0 hit /「追加した」 EDIT のみ存在 を判別)、 質問への即答 + sweep range/keyword/confidence 明示 = [`seal-question-reflex`](#seal-question-reflex)。 ⚠️ grep は hidden sheet も scan (= skip すると false positive、 [`tpl-only-false-positive`](#tpl-only-false-positive))。

### <a id="tpl-only-false-positive"></a>「TPL のみ存在」 = false positive trap (= hidden sheet 関連)

私 (Claude) が hidden 化した sheet は「TPL では visible で grep hit」 「EDIT では hidden で grep skip」 で false positive 「私が消した」 風に見える。 grep 時に `ws.sheet_state == 'hidden'` continue を入れない (= 全 sheet scan)、 もしくは hidden marker を出力に併記して user judgment に渡す。

---

## <a id="seal-approval-sweep"></a>印鑑欄 / 承認 chain の機械的 sweep

[`seal-field-verify-method`](#seal-field-verify-method) の reflex を一般化: form 提出前に **全 sheet で印鑑欄 + 承認 chain の機械 sweep** を 1 回回す。

### <a id="seal-keyword-set"></a>sweep keyword set (= 漏れなし list)

```python
INKAN_KEYWORDS = [
    '印', '殿',                           # 基本
    '承認', '検印', '押印', '署名', '判',  # 認証 action
    '主任', '専攻長', '部局長', '科長',     # 内部承認 chain
    '研究科長', '学長', '機関の長',        # 上位承認
    '部長', '課長',                       # 部署長
]
```

### <a id="seal-diff-with-template"></a>diff with template (= 提出前 verify)

```python
# template と編集後 file の印鑑欄を grep + diff
tpl_inkan = grep_inkan(template_path)
edit_inkan = grep_inkan(edited_path)
print('TPL のみ (= 消えた candidate):', tpl_inkan - edit_inkan)
print('EDIT のみ (= 追加):', edit_inkan - tpl_inkan)
print('value 変更:', [k for k in tpl_inkan & edit_inkan if values[k]['TPL'] != values[k]['EDIT']])
```

### <a id="seal-question-reflex"></a>user 質問への reflex 統合

「~~~ 印欄ない?」 「~~~ 承認印は?」 等の form 構造に関する質問は **即 [`seal-diff-with-template`](#seal-diff-with-template) sweep 実行 + 結果 expose**。 推測 / memory base で「無いと思います」 と回答しない (= 「不確実性を expose」 reflex の form structure domain 適用)。

加えて、 「無い」 と確認できた場合も **sweep range + keyword + confidence** を明示 (= 「全 sheet (visible + hidden) で keyword N 種類 grep、 0 hit、 confidence high」 等)。

### <a id="seal-image-generation-embed"></a>認印画像の生成 + xlsx 埋め込み (= 印影が必要な認印レベル様式)

押印済み原本を電子提出する運用で、 **物理 朱肉でなく認印画像を印影として埋める**ことがある (= 認印が許される内部様式向け。 実印・登録印には使わない、 leak 時 偽造リスクあり。 本人/委任の認可下で運用)。

- **認印 PNG 生成** (= PIL): 朱色 `(202,48,38)` 等の outer ring (= `ImageDraw.ellipse(outline=red, width=24)`) + 縦書き氏名 (= 2 char なら上 char を `y≒0.30*S`、 下 char を `0.70*S` に centering) を CJK font で描画。 macOS の CJK font path: `/System/Library/Fonts/Hiragino Sans GB.ttc` / `PingFang.ttc` (= 篆書はないので Gothic で代替)。 透過 RGBA、 500×500 程度。
- **xlsx 埋め込み** (= openpyxl): `from openpyxl.drawing.image import Image as XLImage; xi=XLImage(png); xi.width=46; xi.height=46; xi.anchor='AH10'; ws.add_image(xi)` (= 46px ≒ 1.2cm、 anchor は氏名 cell の右端)。
- ⚠️ **openpyxl は reload で `img.width/height` を読むと PNG ネイティブ size (= 500) を返す**ので表示 size の verify には使えない (= 誤判定 trap)。 **実表示 size は drawing XML の `<ext cx cy>` (= EMU 単位、 9525 EMU = 1px)** で確認: `zipfile` で `xl/drawings/drawing1.xml` を読み `cx/9525` px 換算。 最終 verify は [`pdf-visual-confirm`](#pdf-visual-confirm) PDF visual で印影の位置・はみ出しを目視 (= 認印が氏名に重なる / 右余白からはみ出していないか)。

---

## <a id="xlsx-cell-value-zip-surgery"></a>値 cell だけの zip 直編集 (= Excel も openpyxl も使わない第 3 経路)

[`openpyxl-destroys-drawings`](#openpyxl-destroys-drawings) 回避のもう 1 つの経路: **worksheet XML の `<c>` 要素だけを regex で書き換え、 他の zip member を byte 同一で書き戻す**。 Excel automation が使えない/不安定な環境 (= CI・throttled マシン・[`excel-osascript-cell-write`](#excel-osascript-cell-write) が flaky な時) で、 drawings / VBA (`vbaProject.bin`) / form control を一切触らずに値だけ直せる。

⚡ **まず [`scripts/xlsx-zip-set-cells.py`](../scripts/xlsx-zip-set-cells.py) を使う (hand-roll しない)**: `xlsx-zip-set-cells.py BOOK --sheet <sheet 名> --set C12=文字列 --set D12=#45672 --out OUT` (上書きは `--in-place` を明示、 `--spec cells.json` で一括)。 下の勘所 1-6 (件数照合 / `s=` 保持と `t=` 付け直し / inlineStr / cell・行の欠落は列順・行順に挿入して style を同じ列から借りる / 数式 cell は既定で拒否・消したら calcChain を外す / 書いた後の読み戻し + 他 member の CRC 一致 + `check-xlsx-integrity.py`) を全部内蔵。 マクロ入り様式 (xlsm) の実物で「変わる member は worksheet 1 つだけ・VBA 保持・integrity PASS」 を確認済み。 書く cell だけの字の大きさ・折り返しと、 form control の checkbox の印も同じ 1 回で足せる (`--font-size C12=10` / `--wrap C12` / `--check 'Check Box 9'`、 spec では `styles` と `checks`。 同じ書式を使う他の cell は変わらない)。 下の code は script が中でやっていることの説明。

```python
import zipfile, re, shutil
shutil.copy2(src, src + '.bak')
zin = zipfile.ZipFile(src + '.bak')
data = zin.read('xl/worksheets/sheet1.xml').decode('utf-8')
# 数値 cell <c r="C12" s="12"><v>45672</v></c> → 表示文字列 (inlineStr) へ
pat = re.compile(r'<c r="C12"((?:(?!/?>)[^>])*)>(?:<v>45672(?:\.0)?</v>)</c>')
m = pat.search(data); attrs = re.sub(r'\s*t="[^"]*"', '', m.group(1))
data = data[:m.start()] + f'<c r="C12"{attrs} t="inlineStr"><is><t>2025/01/15</t></is></c>' + data[m.end():]
with zipfile.ZipFile(src, 'w', zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        raw = zin.read(item.filename)
        if item.filename == 'xl/worksheets/sheet1.xml': raw = data.encode('utf-8')
        zout.writestr(item, raw)
```

勘所:

1. **置換は「見つからなければ fail」 で数える** (= replaced N/N を assert、 [`batch-text-edits`](batch-text-edits.md) と同じ契約)。 `s=` (style) 属性は保持、 既存 `t=` 属性は落としてから `t="inlineStr"` を付ける。
2. **日付 serial の表示事故が典型の使い所**: General 書式の cell に日付 serial を書くと**印字が生の serial 値 (45672) になる**。 Excel で number format を当て直すより、 **表示文字列を inlineStr で焼く**方が確実 (= 印字目的の様式では日付が text でも実害なし)。 逆に雛形側が日付書式済みの cell (= 記入例 face に datetime が入っている列) は serial のままで正しく表示される — **書式の有無は openpyxl の `cell.number_format` で先に確認**。
3. shared strings を触らない (= `t="inlineStr"` は `sharedStrings.xml` の count 更新が不要で、 追記型より安全)。
4. **検証 3 点 set**: openpyxl readback で値 assert + `scripts/check-xlsx-integrity.py` (= zip 直編集の納品前 gate) + [`diff-form-xlsx.py`](#diff-form-xlsx-detection) で label 上書きゼロ確認。
5. **cell 要素が無い (= 空セルは XML に存在しないことがある) / self-closing `<c r="X" s="n"/>` のとき**: 同じ `<row r="N">` 内に**列順を保って挿入**する (style `s=` は同列の近傍 cell から流用)。 regex は `<c r="REF"(attrs)(/>|>…</c>)` の両形を受ける。 実測: 表の最終行は `<row>` だけ在って値を入れる `<c>` が 1 つも無かった → 挿入で対応。
6. **date 書式済みの cell は serial を書く** (例: 日付 cell = `45658` → 2025-01-01)。 serial ↔ date の換算は openpyxl readback で確認 (`datetime` が返れば書式が生きている)。
7. <a id="xlsx-zip-stale-formula-cache"></a>**書き換えた cell を参照する数式の計算結果は古いまま残る** (= `<v>` の cache は Excel が開いて再計算するまで更新されない)。 送り先の Excel が開いたときに必ず再計算させるなら、 `xl/workbook.xml` の `<calcPr>` に `fullCalcOnLoad="1"` を足す (先方が保存すると Excel が外す)。 道具では `xlsx-zip-set-cells.py … --recalc-on-load` (calcPr が無ければ schema の順の位置に足し、 読み戻しで印を照合する。 workbook.xml の差はこの属性 1 つだけ)。 実測: 入力欄を VLOOKUP で拾う事務作業用の sheet が、 値を入れた後も 0 のまま見えた (当時は道具の option が無く、 その場で足した)
8. Excel automation との**hybrid が実戦形**: 値の大半は Excel osascript で書き、 **書式起因の後修正だけ本手術**で当てる (= Excel 再起動 round を 1 つ消す。 [`excel-osascript-cell-write`](#excel-osascript-cell-write) の「多 round crash」 回避にも効く)。

origin: マクロ入り様式 xlsm (= VBA + drawings 持ち) の日付 cell。 Excel scripting が -1728/-1708 で不安定な throttled マシン上で、 値は AppleScript・書式は本手術の hybrid で完了。

## <a id="xlsm-macro-export-trap"></a>xlsm (マクロ付き様式) の Excel export は「マクロ実行不可 → 印刷範囲未適用 → 全面 dump → crash」 に落ちる

**症状** (実測、 「印刷範囲指定」 マクロ入りの様式 xlsm): [`xlsx-to-pdf-script`](#xlsx-to-pdf-script) の Excel 経路で export すると、 (1) 「マクロを実行できません」 dialog (= 自動化 context のマクロセキュリティで Workbook_Open / 印刷範囲マクロが走れない)、 (2) 印刷範囲が設定されないまま export されて **sheet 全面 + 記入例 face + 他 sheet が 1 ページに縮小 / 計 13 ページ** の役に立たない PDF、 (3) その後 Excel が crash、 (4) **export 過程で workbook が再保存され file が変わる** (git diff が出る = `git checkout -- <file>` で HEAD に戻す。 export は読むだけ、 という前提を置かない。 ⚠️ 2026-08-21 以降の [`xlsx-to-pdf.sh`](#xlsx-to-pdf-script) は staging 経由 = 再保存は copy に当たり**原本は不変**、 in-place `--no-stage` の時だけ本項が効く)。

**対処の階梯** (= Excel を増やさない方向に倒す):
1. **値の変更は [`xlsx-cell-value-zip-surgery`](#xlsx-cell-value-zip-surgery) = `scripts/xlsx-zip-set-cells.py`** (Excel 起動ゼロ、 VBA / drawings / form control 無傷、 `check-xlsx-integrity.py` の gate を内蔵)。
2. **PDF が要るなら、 壊れた export からでも vector を救える** — [`vector-pdf-page-rescue`](#vector-pdf-page-rescue)。 再 export のために Excel を起こし直さない (= [`excel-osascript-cell-write`](#excel-osascript-cell-write) の「多 round crash」 と同根)。
3. どうしても Excel で export するなら、 マクロが要らない場合は **xlsm → xlsx に落とした複製**を export 用に作る (= VBA を捨てた copy、 SoT の xlsm は触らない)。 ただし印刷範囲がマクロ依存の様式ではこれでも全面 dump になる。

**判定 reflex**: 拡張子 `.xlsm` を見た瞬間に「Excel automation は 1 回も叩かない」 を default にする。 実測では **cold-start 90-120 秒 + マクロ dialog + crash** の三重苦で、 同じ成果は zip 手術 + PDF 手術の方が速く確実だった。 origin: (= マクロ入り様式、 throttled Intel iMac)。

## <a id="vector-pdf-page-rescue"></a>壊れた Excel export から様式ページを vector のまま救出する (= clip + show_pdf_page)

Excel export が全面 dump (= 1 ページに sheet 全体が縮小) でも、 **中身は vector** なので必要領域だけ切り出して A4 に再スケールすれば印刷品質の様式ページになる:

⚡ **helper = [`scripts/pdf_form_fill.py`](../scripts/pdf_form_fill.py) `rescue_page_region(src, pno, clip)`** (= 下の show_pdf_page を A4・余白 40pt・縦横比保持で行い Document を返す)。 案件側が決めるのは clip だけ:

```python
import fitz
from pdf_form_fill import rescue_page_region
src = fitz.open('export.pdf'); p = src[0]
title = sorted(p.search_for('日程表'), key=lambda r: r.x0)[0]        # 左 face の見出し (右 face = 記入例)
right_edge = sorted(p.search_for('備考'), key=lambda r: r.x0)[0].x1 + 6   # 表の右端列 header
words = [w for w in p.get_text('words') if w[1] > title.y0 - 5 and w[2] < right_edge + 2]
clip = fitz.Rect(min(w[0] for w in words) - 4, title.y0 - 6, right_edge, max(w[3] for w in words) + 3)
rescue_page_region(src, 0, clip).save('page_A4.pdf')
```

勘所:
1. **clip は text anchor から導く** (見出し + 表の端の header)。 drawings の bbox で広げると隣 face の注意書き box を巻き込む (実測: 記入例 face の赤枠が混入)。
2. **列境界は「表の高さを貫く縦線」 だけを使う** — `get_drawings()` で `width < 2 and height > (表高の大半)` の rect を選ぶ。 短い縦線片 (height 50-100) を境界と誤認すると、 15pt 幅の偽「列」 に合わせて塗り潰し・書込みして既存文字を削る (実測 1 回、 やり直し)。
3. 切り出し後の文字修正は [`pdf-cell-text-patch`](#pdf-cell-text-patch)。
4. **セル幅に入らない値は export 時点で clip されている** (例: 日付 `2025/01/15` 10 文字が 8 文字幅のセルで末尾欠け) — 救出後に patch するか、 元の xlsm 側を短い表示 (`01/15` 等) に直してから export。

origin: 実測 (マクロ入り様式の日程表ページ)。

## <a id="pdf-cell-text-patch"></a>vector PDF の表セル文字を差し替える (= 塗り色 sampling + 罫線保護 + CJK/Latin 分割描画)

Excel / Word を起こさずに様式 PDF のセル値だけ直す手順 (= 日付欠け・行追加・文言差替)。 ⚡ **helper = [`scripts/pdf_form_fill.py`](../scripts/pdf_form_fill.py) `patch_cell_text(page, cell_rect, text, align=, maxsize=)`** (= 下の 1 と 4 を 1 呼び出しで: セル自身の塗り色で隠す → 幅に合わせて縮める → CJK/Latin を run ごとに描く。 部品 = `cell_fill_color` / `split_cjk_latin` / `mixed_text_length`)。 案件側が決めるのは列の x と行の y (下の 2・3)。

1. **塗り潰し色はその場で sample**: `page.get_drawings()` のうち `fill` を持ち当該点を含む rect の色を使う (白で塗ると着色セルで目立つ)。
2. **罫線を踏まない**: 塗り rect は罫線から ≥1pt 内側。 旧文字が罫線を越えて overflow していた場合は罫線ごと塗って **`draw_line` で罫線を引き直す** (幅・色は元 drawing から取る)。
3. **行の y は既存データ行の pitch から外挿** (dashed 罫線は小片の集合で拾いにくい)、 列の x は貫通縦線から (上記 rescue 節 2)。
4. **CJK と Latin は別フォントで分割描画**: PyMuPDF 内蔵 `fontname="japan"` (Droid Sans Fallback) は **Latin が字間の開いた等幅風**になる (`ABC-2026` / `13:00` のような英数字が間延び)。 `re.finditer(r'[\x00-\x7f]+|[^\x00-\x7f]+')` で run を分け、 ASCII は `helv`、 CJK は `japan` で順に `insert_text`、 幅合計で fontsize を fit。
5. **検証は render 画像を見る** (clip 付き `get_pixmap(dpi=120-130)`)。 text 抽出では塗り潰しの取りこぼし・残滓は見えない。

origin: 実測 (日程表の複数行を書き直し、 Excel crash の後 Excel を再起動せずに完了)。

## <a id="pymupdf-builtin-font-print-mojibake"></a>PyMuPDF で描いた文字 (組み込み `japan` / `helv`、 OTF 埋め込みも) は**プリンタで文字化け**しうる — 印刷用は raster 化

> **SoT は [`print-raster-pdf`](#print-raster-pdf) (2026-06-11 起源、 subset font 化け → 600dpi raster)。** 本節はその追加観察 (組み込み font / OTF 埋め込み / gray raster) の記録で、 規律は同じ「印刷用は raster」。

**症状**: `page.insert_text(..., fontname="japan")` で追記した日本語が **画面 (Preview / fitz raster) では正常**なのに、 `lp` で印刷すると □ や別文字に化ける。 Latin の `helv` (Helvetica) も環境によっては位置ずれ・代替 font になる。

**原因**: PyMuPDF の base-14 / CJK 組み込み font (`helv` `tiro` `japan` `china-s` 等) は **PDF に glyph を埋め込まない** (= `get_fonts()` の "embedded" 表示に惑わされない — 実体は viewer の代替 font 依存)。 MuPDF 系 viewer は自前の font を持つので画面では出るが、 プリンタの PDF 解釈系 (CUPS → Canon UFR 等) は CJK 代替 font を持たない → 化ける。 **「画面で見えた」 は印刷の検証にならない**。

**対処 = 印刷用は raster 化 (= 唯一 printer 非依存で通った経路)**:
- `pix = page.get_pixmap(dpi=600, colorspace=fitz.csRGB)` → 新 PDF に `insert_image(page.rect, pixmap=pix)`。 font 問題が原理的に消える (紙提出の様式なら品質十分、 A4 RGB 600dpi で ~1.5 MB)。 ⚠️ **`csGRAY` にすると認印の朱色が黒になる** — 印影入りは必ず RGB。 vector 版は repo に残し (画面用)、 印刷物は `*_print_raster.pdf` から出す。
- ❌ **実 font file の埋め込みでは直らなかった**: `page.insert_font(fontname="hag", fontfile="<HaranoAjiGothic-Regular.otf>")` で OTF (CFF) を埋め込んでも、 Word 由来の TrueType 部分は正常・**PyMuPDF 追記部だけ同じ printer で化けた** (実測、 laser printer + CUPS)。 PyMuPDF の Type0/CFF subset を解釈できない driver がある = 「埋め込んだから安全」 も成立しない。 画面確認 (fitz raster / Preview) はこの差を**検出できない**。
- `get_fonts()` に `helv`/`japan` や PyMuPDF 埋め込み font が載っている PDF を**そのまま `lp` に投げない**。 印刷前 gate = 「PyMuPDF で文字を描いた PDF か?」 → yes なら raster 版を刷る。 機械 gate = [`scripts/pdf-print-preflight.py`](../scripts/pdf-print-preflight.py) (`--rasterize` で RGB raster も生成)、 手順全体 = [`print-preflight`](#print-preflight)。

origin: 実測 (様式 + 付属表の overlay 文字が紙で化け → OTF 埋め込みで再印刷 → **また化け** → raster で解決)。

## <a id="docx-autofit-grid-overflow"></a>docx 様式の autofit 表は「1 セルの長い値」 で**別の行**が折り返し、 1 頁様式が 2 頁にはみ出す

**症状**: 雛形 docx は Word で 1 頁なのに、 値を埋めた docx を PDF 化すると末尾ブロック (許可欄・承認欄) だけが 2 頁目に落ちる。 しかも折り返しているのは**自分が値を入れた行ではない**行 (= 例: メールアドレスを入れた行は無事で、 遠く離れた「( ) 学科・専攻における研究費」 の末尾 1 字や 緊急連絡先 の**ラベル**が折り返す)。

**原因**: Word の表は既定 autofit。 grid 列幅は表全体の内容から再計算されるので、 あるセルに長い英数字 (`<長いメールアドレス>`、 `Conference Venue (Long Name)`) を入れると**その列が広がり、 同じ grid 列を共有する他の行のセルが狭まる**。 加えて **全角 ○ を「（　）」 の全角スペースに置換する**と、 font 混在 (Century / MS 明朝) で glyph 幅が変わり 1 行が溢れる。 `w:tblLayout type="fixed"` にしても直らない (= 固定幅は `gridCol` 値で決まり、 それは autofit の描画結果と別物 → 別の行が折り返す)。

**対処 (効いた順)**:
1. **可変長の値は docx に入れず PDF overlay で載せる** (= メールアドレス・電話・○印・認印は [`pdf-prefill-direct`](#pdf-prefill-direct) 流儀で雛形 render 後に描く、 ○ は `rawdict` の glyph bbox で「（」 と「）」 の隙間中心に `draw_oval`)。 docx には表の列幅に影響しない短い値だけ入れる。
2. それでも溢れる 1 行は **その段落だけ 9.5pt** (10.5pt 既定から 1pt 落とす = 視認差なし、 ~10% 幅節約)。
3. **検証 = 雛形 docx を同じ経路で PDF 化して page 数と主要ラベルの y 座標を突合** (= `get_text("blocks")` で「承認日」「許可します」 等の y が雛形と同じか)。 page 数一致だけでは行内折り返し (= 見た目の崩れ) を見逃す。
4. ⚠️ 変換結果が変わらない時は Word の stale in-memory cache ([`docx-pdf-stale-cache`](#docx-pdf-stale-cache)) を疑い、 staging 経由 (= 毎回ちがう path) で再変換する (`docx-to-pdf.sh` の既定。 Word は kill しない = [`office-app-reset-guard`](#office-app-reset-guard))。

origin: 実測 (autofit 表の docx 様式) — 変換を繰り返して (1)+(2) に収束、 雛形と y 座標一致を確認してから印刷。

- **狭い列の短い値でも同じことが起きる**: 全角 5 字ほどの狭い列 (国名・都市名) に 7 字の片仮名の国名を入れると、 その cell の中で 2 行に折れて行が伸び、 1 頁の様式が 2 頁になった (実測)。 描いた PDF でどの cell が折れたかを見て、 その値を短い正式の表記 (漢字の略称など) にする。 頁数の検査は「はみ出した」 しか言わないので、 原因の cell は描いた紙の目視で探す。

## <a id="docx-one-cell-many-lines"></a>docx 様式の「見出しの行 + 書き込む 1 行」 の表 (日程表型) — 列ごとの行数を揃え、 左揃えにする。 旧形式 (.doc) は Word で docx に保存してから書く

日程表・予定表のように、 表が「見出しの行」 と「全体を書き込む大きな 1 行」 だけでできていて、 各 cell の中に日ごとの行を並べて書く様式がある。 日ごとの行は cell をまたいで横に揃って見えないと読めない。

**壊れ方 (どれも実測)**:
1. **Word が折り返した行で、 列の間の行の対応がずれる**: 狭い列 (年月日の列など) の 1 行が Word で 2 行に折れると、 その列だけ行が 1 つ増え、 以降の日の行が他の列と食い違っていく。 → 各行を列の幅に収まる長さに先に切り (例: 「2027年」「2月20日」「（土）」 を 3 行に)、 日ごとの塊の行数を全列で揃え (足りない列は空の行で埋める)、 塊の間に空の行を 1 つ置く。 列の幅の目安 (10.5pt の全角で何字か) を記入の script の冒頭に書く。
2. **両端揃え (`jc both`) の段落で、 段落の中の改行 (`w:br`) で終わる行の字の間が広がる** (「シ ド ニ ー 着」 のようになる): Word は段落の最後の行だけを両端揃えから外し、 段落の中の改行で終わる行は両端に引き伸ばす。 → 書き込む行の cell の段落を左揃えにする (雛形の見出しの行は触らない)。 行を別の段落にする手もあるが、 雛形の段落を足すことになる ([`docx-paragraph-split`](#docx-paragraph-split))。
3. **欧文・数字だけが雛形の紙に無い font で出る**: 雛形の文書の既定の欧文の font (`styles.xml` の `docDefaults` の `w:ascii` / `w:hAnsi`。 Century のことが多い) は、 雛形の紙に欧文が 1 字も無いと紙に現れない。 記入で足した数字・英字はその既定の font で描かれ、 `diff-form-docx.py` は `PDF_FONT_NEW` (雛形の紙に無い font) で止める。 足した run の `w:rFonts` は雛形の隣の run と同じ (東アジアの指定だけ) なので、 [`docx-new-run-rfonts-fallback`](#docx-new-run-rfonts-fallback) の theme の font 落ちとは別物。 → 雛形の紙と書体を揃えるなら、 書いた run の `w:ascii` / `w:hAnsi` を雛形の紙の font (明朝など) にする。 既定の欧文の font のまま残すと決めたなら、 その理由 (docDefaults が明示の値で theme ではない) を記入の script に書く。
4. **旧形式の雛形 (.doc) は python-docx も Word の段落書きの道具も読めない** → Word に開かせて docx で保存してから書く。 AppleScript の罠: 文書を変数で指して `save as d file name … file format format document` と書くと -1728 (オブジェクトが無い) で落ちた。 文書は `documents` の index で指し (`save as document idx file name "<POSIX path>" file format format document default`)、 開くのは staging の写し ([`office-pregranted-staging-dir`](#office-pregranted-staging-dir))。 保存した docx は雛形として案件に置き、 元の .doc も並べて残す。

**確かめ方**: `diff-form-docx.py <記入済み> <雛形の docx> --keep-pdf <dir>` が exit 0 になり、 描いた PDF の画像で各日の行が列をまたいで揃っているかを目で見る (行の揃いは検査が見ない)。

origin: 実測 (日程表型の 1 頁の様式) — 1 回目は年月日の列の折れで行がずれ、 両端揃えで字が広がり、 欧文が別の font で出た。 行を切って揃え、 左揃えにし、 欧文を雛形の紙の font にして 1 頁・検査通過。

## <a id="docx-body-line-budget"></a>docx 様式の本文の段落に長い値を入れると、 末尾の行 (「以上」・空の段落) が 2 頁目に落ちる — 余りの行数を先に測る

**症状**: 1 頁の Word 様式で、 表の外の本文の段落 (支出の内容・使途・理由のような「見出し：値」 の段落) に長い値を入れると、 Word の PDF が 2 頁になる。 表の列幅は動いていない ([`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow) と別の原因)。

**原因**: 本文の段落は値の長さだけ行が増え、 その下の段落 (添付書類の行・「以上」・雛形の末尾の空の段落) が下余白を越えて次の頁に送られる。 末尾の空の段落も 1 行を取るので、 見た目の余白より 1 行早く溢れる。

**対処**:
1. **余りの行数を先に測る** — 前に同じ様式で出した版 (または今の版) の PDF で、 最後の字の下端の y を `get_text("blocks")` から、 本文の下限を docx の `sections[0].page_height − bottom_margin` から取り、 行送り (下半分の行の上端の差の最頻値) で割る。 その数から末尾の空の段落の 1 行を引いた分が、 値を延ばせる行数。 1 行の字数 (全角換算、 英数字は半分ほど) で割れば、 削る字数が決まる。
2. **値が揃う前に長さだけ確かめる** — 金額・日付が届く前でも、 案件 dir を一時 dir に写し、 写しの記入 script にだけ仮の値 (実物に近い長さ) を入れて build する。 頁数の検査 ([`form-case-pipeline.md`](form-case-pipeline.md) の build) がそのまま効き、 本物の案件には仮の値が残らない。 写しの build が様式の照合の記録に行を足すことがある (一時の印つき) = 記録を読むときに見分ける。
3. 削るときは、 同じ段落の中の重複 (支出の欄で言った語を使途の欄で繰り返す、 年の再掲) から削る。 字を小さくする ([`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow) の 2) より先に。

origin: 実測 (1 頁の Word 様式の使途の欄) — 最初の案が 2 頁、 余りを測って 4 行に詰めて 1 頁。

## <a id="docx-exact-row-height-clipping"></a>docx 様式の表で行の高さが固定 (`hRule="exact"`) だと、 枠を超えた本文は頁も増えずに黙って消える

**症状**: 記入欄の大きい様式 (記録用紙・報告の欄) に長い本文を入れると、 後半が画面にも PDF にも出ない。 頁数は変わらず、 見出しの上書きの検査 ([`diff-form-docx-detection`](#diff-form-docx-detection)) も通る。 python-docx で読み直すと本文は全部在る = 書いた側の dump では見えない。

**原因**: 行に `<w:trHeight w:hRule="exact" w:val="…"/>` が付いている = 行の高さが固定。 Word は枠を超えた字を描かない (autofit の表が頁を増やす [`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow) と逆の壊れ方)。 切れた字は Word の PDF の文字からも消える。 行の規則は `unzip -p x.docx word/document.xml | grep -o '<w:trHeight[^>]*>'` で見える。

**検出**: Word で PDF にして ([`docx-to-pdf.sh`](#docx-to-pdf-pages))、 書いた値 (空白を除いた形) が PDF の文字に全部在るかを見る。 末尾の十数字が無ければ切れている。 ⚠️ 表の PDF の文字は並びが崩れうる = 全文が見つからず末尾だけ在るなら並びの問題で、 画像で確かめる。 頁数と見出しの検査だけでは捕まらない。

**対処**: 行の高さは様式のまま (窓口が見る形) にして本文を詰める。 目安 = 1 行の字数 × 収まる行数 (欄に刷ってある見出しの行を引く)。 同じ様式を回ごとに作る道具には上の検出を入れ、 切れたら出力を残さない (終了値は違反と「検査が走っていない」 〔Word が無い〕 を分ける)。

origin: 実測。

## <a id="docx-form-repeat-pipeline"></a>docx 様式を毎回作り直す pipeline の 4 点 — 雛形から作る・値の置き場を分ける・凍結は値と書式の digest・印は語の位置から

同じ docx 様式を案件ごとに繰り返し作るとき、 手作業の builder を複製していくと次の 4 つが崩れる (実測)。 型として固定する:

1. **毎回、 雛形から作り直す**。 記入済みの docx に書き足すと、 段落を足す欄 (雛形の注記を残して下に値を書く欄) が二重になる。
   fill は冪等 = 「雛形 + 値 → docx」 にして、 前回の出力を入力にしない。
2. **値の置き場を 2 つに分け、 両方を記録する**。 表の列幅に影響しない値は docx に、 可変長の短い値と ○ は PDF に重ねる
   ([#docx-autofit-grid-overflow](#docx-autofit-grid-overflow))。 重ねる側の値は docx と対の sidecar (例: `<stem>.overlay.yaml`) に書き、
   build はそれを読む = 「何を ○ で囲んだか」 が PDF の中にしか無い状態を作らない。 値に依らない雛形の直し (1 字溢れる行の字の大きさ) は
   様式の spec に理由つきで置き、 fill が毎回当てる。
3. **提出物の凍結・差分は docx の bytes でなく、 値と書式の digest で比べる**。 値 = 本文と表の cell の文字、
   書式 = 紙の見た目を変える属性 (段落の揃え・style・字の大きさ・太字・表の列幅・用紙と余白)。 Word や python-docx の保存で変わる属性
   (rsid 等) は入れない。 bytes で比べると、 内容が同じ作り直しを「変更」 と誤認し、 凍結が壊れているのか判定できない。 sidecar は bytes の digest でよい。
4. **押印の位置は定数でなく、 Word が出した PDF の語の位置から出す** (例: 一番右の「印」 の字、 ある見出しより上の候補だけ、 中心からの横のずれ)。
   雛形の改版や値の長さで行が動いても追従する。 押印するのは印刷提出用だけで、 確認用 (押印なし) を対で出す
   ([#seal-artifact-marker](#seal-artifact-marker))。

検証 = 手作業で作った既存の出力と同じ値で作り直し、 頁ごとの語・線の数・○ の数・印影の中心を突き合わせる (位置は 1 pt 未満の差まで一致させた、 実測)。

## <a id="print-preflight"></a>印刷直前の preflight (= 「画面で見えた」 を印刷の保証にしない)

<a id="print-preflight-fidelity"></a>(2026-09-25 追記) preflight は **雛形との照合**も回す: 様式の生成道具 (formcase) が出力 PDF の宣言 (`PrintPages`) に雛形の path・対象・刷らない図形・素刷りを載せ、 `lp` の hook がそれを読んで [`check-form-static-text.py`](../scripts/check-form-static-text.py) を回す。 雛形の図形の字 (区分の枠・様式番号・㊞) が無ければ刷らせない (build と同じ判定)、 見出し・画像の減少は情報、 雛形がその機械に無ければ ⚪ (照合できない、 と言って通す = 別の機械で刷るとき)。 宣言の無い PDF は `--template-xlsx 雛形.xlsx --target 'sheet!A1:AH60'` で手で指定できる。 不変条件と層の全体 = [`form-case-pipeline.md#fidelity`](form-case-pipeline.md#fidelity)。

<a id="print-preflight-admission"></a>preflight は、 PDF が**様式の案件の出力**なら、 その案件の道具に「今の関門で通るか」 を聞く (受け入れ)。 上の雛形との照合は「出力が自分で持つ宣言」 から引くので、 照合が入る前に作られた出力は宣言を持たず、 **検査を受けずに PASS になる** (実測: 欠けの分かっている世代の様式が、 修正の後に刷る段で通った)。 受け入れは file から案件の manifest を辿り、 前の版 (作り直しで置き換え済み)・今の関門に落ちる出力・元が作り直された派生物を止める。 派生物 (`--rasterize` / `--extract`) には元の file の path と sha256 (`origin`) が付き、 刷る版を作る段でも元が落ちるなら書かない。 formcase の出力だと宣言が言うのに照合の宣言も案件への道も無い PDF は止める。 案件の道具の所在 = 環境変数 `FORMCASE_CLI` (個人層の hook が渡す)、 無ければ PDF の上の dir の manifest の頭の案内行。 規約 = [`form-case-pipeline.md#regate`](form-case-pipeline.md#regate)。 頁が見つからない対象 (raster) を照合済みと言わないことも同じ変更で直した。

**起源 (実測、 同じ 1 枚の様式の刷り直しが続いた)**: ① docx 様式が 2 頁にはみ出し (= [`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow)) → ② 直したら PyMuPDF 追記文字が紙で文字化け (= [`pymupdf-builtin-font-print-mojibake`](#pymupdf-builtin-font-print-mojibake)) → ③ raster を gray で作って認印が黒 → ④ 電話番号が罫線に被る (= [`pdf-overlay-anchoring`](#pdf-overlay-anchoring))。 **どれも個別には既知の罠**で、 欠けていたのは「lp に渡す前に機械と目で確認する段」。 user が remote で紙を見られないと、 1 回の失敗 = 1 往復 + 紙 1 枚。

**印刷前 gate (全部通してから `lp`)**:

0. **刷る頁**: 刷る file は**窓口に出す頁だけ**か — 様式付属の説明書き・記載例・マスタ・控え・白紙を入れない ([`print-submission-pages-only`](#print-submission-pages-only))。 頁数が期待どおりでも、 それは「はみ出していない」 しか言わない。
   - <a id="print-already-done-check"></a>**もう刷ってあるか**: 刷る前に、 同じ対象の印刷の記録 ([`printed-artifact-staleness`](#printed-artifact-staleness) の点呼行) と、 その queue が最近その file を送っていないか (`lpstat -W completed -o <queue>` の時刻、 本体の Get-Jobs = [本体の用紙を IPP で聞く](#printer-media-ipp)) を見る。 記録があれば、 依頼の文が「刷って」 でも刷らずに依頼者に確かめる = 依頼は期限の知らせから記録を見ずに書かれることがあり、 記録を見つけたのに依頼の文どおりに刷ると二重になる (実測)。 記録があったら、 その記録の版を今の元と照らす = 記録の印刷日より後に元の file を直していれば (元の最後の commit の日付が印刷日より後、 記録に sha256 があれば今の元の sha256 と違う)、 その紙は旧版で、 依頼は二重の印刷でなく刷り直しに当たる (旧版の紙の扱い = 下の [`printed-artifact-staleness`](#printed-artifact-staleness)。 実測: 日付を直した掲示物に、 直す前の版の印刷の記録が残っていた)。 本人が手で刷って記録に残していないこともある (実測) ∴ 記録が無いことも刷っていない証明にならない = 1 回刷れば済む紙 (掲示物・配布の原稿) は、 依頼する側が本人に「もう刷ってあるか」 を 1 行確かめてから頼む。 期限の知らせが「刷る」 と「貼る・配る」 を 1 つの項目にしていると、 刷った後も「刷る」 が残って見え、 刷り直しの依頼を呼ぶ
1. **機械**: [`scripts/pdf-print-preflight.py`](../scripts/pdf-print-preflight.py) `<print.pdf> --template <雛形.pdf>` (or `--expect-pages N`) が PASS (= page 数一致 + PyMuPDF 描画 / 非埋め込み font ゼロ + 頁の役割 = 全頁が提出頁の宣言つき、 または宣言の無い 1 頁で出さない頁に見えない)。 FAIL なら `--rasterize <out.pdf>` で **RGB 600dpi raster** を作り、 そちらを刷る (認印の朱色は RGB でしか残らない)。 頁を選ぶ時は `--pages <頁>` を足す (選んだ頁だけの file を作り、 提出頁と宣言する)。 ⚠️ `--template` は雛形の全頁数と比べるので、 提出頁だけを刷る file には `--expect-pages <提出頁の数>` を使う。 ⚠️⚠️ **PASS を「raster 化は不要」 と読まない** — font 検査は font の出自しか見ておらず、 RIP が glyph を出すかは見ていない。 記号・数式の多い文書と、 その queue で化けた実績のある文書は PASS でも `--rasterize` を既定にし、 **部数のある刷りは 1 部出して現物を見てから残りを出す** ([`print-raster-pdf`](#print-raster-pdf) の「射程は『加工した PDF』 より広い」)。
2. **位置**: overlay した値 (電話・メール・氏名・○・認印) の周辺を **150-220 dpi の crop 画像で目視** — 罫線に被っていないか、 セルの中か、 行の縦中心か。 機械 gate では検出できない。
3. **全体**: 80 dpi の全頁 render を 1 度見る (= 2 頁目の存在・空白・ブロックの落ちを拾う)。 **user が remote なら、 この全頁 PNG を chat に送ってから刷る** (= 紙を見られない人に代わって画面で承認してもらう)。
4. **1 枚だけ刷って止まる**: 複数 doc を同時投入しない。 1 枚目の結果 (user 報告) を待ってから次。
5. **用紙**: `lp -o media=A4` (や PageSize) は**本体の用紙設定を上書きする保証にならない** — 本体 (操作パネル) の用紙サイズが別サイズのままだと、 A4 指定の job がその紙に刷られた (実測)。 刷る前に「本体の用紙サイズ設定」 と「トレイの紙」 の両方を user に確かめてもらう。 ⚠️ 違うサイズで出たと言われたら、 原因を推測で説明しない (= 「プリンタは紙を見ない」 等の未検証の断定をしない)。 本体の設定を見てもらうのが先。
   - <a id="printer-media-ipp-step"></a>**先に機械で本体に聞く** (追加の段): `pdf-print-preflight.py <print.pdf> --printer <queue>` が本体のトレイの用紙を IPP で読み、 PDF の寸法と合わなければ 🔴 (lp に掛かる hook も同じ問い合わせをして止める)。 ⚠️ 一致しても上の user への確認は省かない — 本体の報告は設定であって紙の実測ではなく、 設定を変えたときに報告が追従するかも未検証 ([本体の用紙を IPP で聞く](#printer-media-ipp))。
   - <a id="envelope-label-on-a4"></a>**封筒の宛名は A4 に刷って切り貼りする**: job で media を指定しても本体の用紙設定の紙で刷る機種では、 封筒に直接刷るには本体の用紙サイズの設定も封筒に替える必要があり、 封筒の向き・差し込み方も機種ごとに違う (本体が封筒を扱えると広告していても同じ)。 宛名・差出人・航空便の印 (`AIR MAIL`) を A4 の 1 頁に並べて刷り、 切って貼る方が 1 回で済む (実測)。 本体の設定を替えて封筒に刷ったなら、 刷った後に A4 へ戻す (戻し忘れると次の A4 の job が封筒の設定で出る = 上の 5.)。
6. <a id="duplex-by-use"></a>**両面か片面か**: **刷る物で選ぶ。 前の印刷の `lp` の引数を写さない** (実測: 窓口に出す 1 枚ものに使った片面の指定を、 何頁もある読む資料にもそのまま使い、 全部片面で出た)。
   - **2 頁以上の読む物 = 長辺綴じの両面** (自分用の資料・講義のノート・原稿・配る資料)。 横置きの頁は綴じる辺が変わる ([綴じ位置](#duplex-bind-edge-landscape))。
   - **片面が求められる物だけ片面**: 窓口に出す様式・コピー機に掛ける原稿・貼り出す物・1 頁ずつ分けて使う物。 1 頁の物はどちらでも同じ。
   - **2 頁以上なら、 `lp` に両面か片面かを毎回書く** = queue の既定は機械ごとに違う。 option の名と値は `lpoptions -p <queue> -l` で読む (driver 独自の名前のことがある。 標準の名前は `sides=two-sided-long-edge` / `sides=one-sided`)。
   - **機械**: `lp` に掛かる hook (`pdf-print-preflight.py --hook`) が、 2 頁以上の PDF が片面で出る `lp` (`-o` の片面の指定、 または片面が既定の queue) を止め、 両面にする指定を返す。 片面が求められる物なら command の頭に `PRINT_PREFLIGHT_ONE_SIDED='<片面にする理由>'` を付けて打ち直す (`lp` 1 回ごとに書く、 1 字の値は理由と読まない)。 両面・1 頁・`number-up` で 1 面に収まる物・両面の値を持たない queue は止めない。 ⚠️ 逆向き (片面で出すべき様式を両面で刷る) は止めない = 様式は上の規則で片面を書く。 script が中で呼ぶ `lp` と、 画面から刷る経路も見ない。

**Web ページを PDF 化したものも gate の対象**: headless browser の print-to-PDF (Chromium 系の `--print-to-pdf` 等) は文字を **Type3 font** で書くことがあり、 1. の font 検査で FAIL する (実測)。 PyMuPDF で描いた PDF でなくても、 FAIL なら同じく raster 版を刷る。 印刷用 HTML ページ (`window.print()` 前提) を保存 HTML から PDF + raster 版にする道具 = [`scripts/html-print-pdf.py`](../scripts/html-print-pdf.py) (`<base href>` と `@page{size:A4}` の差し込み込み)。 `pdf-print-preflight.py` は頁の寸法と用紙名 (A4 / B5 等) も表示するので、 5. の照合に使う。 **メールの本文 (text) を添付書類の PDF にする**のは [`scripts/mail-to-pdf.py`](../scripts/mail-to-pdf.py) (同じ engine を通る、 `--redact` で暗証番号等を伏せる)。 ⚠️ PyMuPDF の組み込み font (`cour` / `helv` 等) で text を描く使い捨て script は ASCII 以外を描けない = 日本語や記号の混じるメールで字が落ちる。

<a id="headless-print-to-pdf-no-exit"></a>⚠️ **headless の print-to-PDF は、 PDF を書き終えた後も browser の process が終わらないことがある** (実測: macOS の Chrome 系で、 数秒で PDF を書いたまま居座り、 `subprocess.run(timeout=...)` が毎回 timeout で落ちた)。 終了を待たず、 **「N bytes written to file」 の出力か、 PDF の size が数秒変わらないこと** を見て process group ごと止める。 test は「PDF と marker を書いてから sleep し続ける偽の browser」 で、 render が timeout より十分早く返ることを確かめる。 実装 = [`scripts/html-print-pdf.py`](../scripts/html-print-pdf.py) `render_pdf`。

<a id="headless-orphan-blocks-gui-launch"></a>⚠️ **残った headless の browser は、 本人がその browser を開けなくする** (macOS、 実測): headless の process もその app として LaunchServices に登録される (`lsappinfo find bundleid=<id>` で見える、 type = BackgroundOnly)。 残っていると、 本人が Dock やアプリ一覧から開いても macOS は「もう起動している」 として窓の無い headless を前に出すだけで、 何も起きない (crash のダイアログも出ない)。 残る経路は「止める処理を呼び元が持っている」 設計そのもの = 呼び元が SIGKILL (呼び元の timeout・中断) で消えると `finally` は走らず、 `start_new_session` で別 group にした browser だけが残る。 **止める役を呼び元と別の process に持たせる** (呼び元の pid を見張り、 消えたら browser の group を止める) + **起動前に前回の残り (親が消えた自分の印の headless) を止める**。 test は「呼び元を SIGKILL しても偽の browser が数秒で消える」 と、 見張りを外した実装でその test が落ちること。 実装 = 同 script の `start_watchdog` / `sweep_stale_renders`。 症状から入った場合の切り分け = [`macos-app-crash-triage.md#launch-does-nothing`](macos-app-crash-triage.md#launch-does-nothing)。

**なぜ規律でなく gate か**: 今回の 4 失敗は全て「前の修正で安心して次の罠を踏む」 連鎖 (= 修正ごとに検証 scope が前の症状だけに狭まる)。 gate を固定 list にしておけば、 毎回同じ点を通る。 `lp` を含む Bash に掛ける PreToolUse hook の判定は本 script の `--hook` (入力 JSON を stdin から読み、 `lp`/`lpr` に渡す PDF を検査) が持つ = hook 側は配線の名前と安い前段の filter (lp と .pdf を含まない command では python を起こさない) だけにする。 ⚠️ FAIL は**確認 (ask) でなく block (exit 2 + stderr)** で返す — 確認の dialog に理由が出ない build がある ([`hook-authoring.md#build-dependent-docs-drift`](hook-authoring.md#build-dependent-docs-drift)) ので、 ask だと user は理由を見ずに承認し、 model も直し方を知らないまま刷る。 block なら理由 (頁の一覧・直し方) が model に届き、 model が刷る file を作り直す。

<a id="print-hook-lp-args-only"></a>**hook が見るのは `lp` / `lpr` の引数の PDF だけ**: command 中の全 .pdf を見ていた頃は、 同じ command で元の PDF から刷る file を作ってから `lp` すると、 作る元の (頁の宣言が無い) PDF で止まった (実測)。 同じ command の変数の代入と `cd` は順に追う。 追えない引数 (`$f`・command 置換) や、 `lp` が段の先頭に無い形があれば、 取りこぼさないよう command 中の全 .pdf を見る。 PDF が通ったら [本体の用紙を IPP で聞く](#printer-media-ipp) の問い合わせをする。

<a id="printer-media-ipp"></a>**本体の用紙を IPP で聞く (5. の追加の段)**: 道具 = [`scripts/lib/printer_media.py`](../scripts/lib/printer_media.py) (`pdf-print-preflight.py --printer` と `--hook` が使う)。

- **聞くもの**: IPP の Get-Printer-Attributes の `media-col-ready` (トレイごとの寸法とトレイ名) / `media-ready` (PWG の用紙名) / `printer-state`。 手で聞くなら `ipptool -T 4 -tv ipp://<host>/ipp/print <test file>` (test file の中身 = 上の file の `REQUEST`)。
- **URI**: queue の `device-uri` は `lpoptions -p <queue>` で読む (`lpstat -v` と違い locale に依らない)。 機種独自の backend (scheme が `ipp` / `ipps` でない) の queue でも、 本体は素の `ipp://<host>/ipp/print` に答えた (実測)。 `dnssd://` (Bonjour の名前で引く queue) は、 道具が URI の広告名を decode して `ippfind -T 3 _ipp._tcp.local. -N "<広告名>" --print` で本体の URI を引き、 それに聞く (`_ipps` の queue は `_ipps._tcp.local.`。 見つかれば rc 0 で `ipp://<host>.local:631/ipp/print`、 見つからなければ rc 1 で空 = 実測)。 見つからないときは ⚪ (未確認) に「広告名が見つからない = queue の名前が古い恐れ」 を足す ([名前で引く queue](#dnssd-queue-stale-name))。 手で聞くなら同じ `ippfind`、 または `dns-sd -L "<広告名>" _ipp._tcp local.` で host (`<名前>.local.:631`) を引き (この command は返ってこない = 数秒で止める)、 素の `ipp://<host>:631/ipp/print` に `ipptool -tv … get-printer-attributes.test` を投げて `media-ready` / `printer-make-and-model` / `marker-levels` を grep で絞って読む (実測、 出力の media の一覧は長い)。
- **読み方**: 報告値は本体の**設定**であって、 紙を測った値でないことがある (サイズ検知の無いトレイは設定をそのまま返す)。 実測は「報告と出た紙が一致した」 だけで、 本体の設定を変えたときに報告が追従するかは未検証。 ∴ 合わなければ止める根拠にはなるが、 一致を 5. の user への確認の代わりにしない。 追従を実測したら、 確認を「トレイの紙」 だけに絞れるかを判断する。
- <a id="printer-paper-out"></a>**紙が入っているかは `printer-state-reasons` で読む**: `media-ready` は紙が無くても用紙の設定 (A4 等) を返す。 紙切れは `media-empty` / `media-needed` で出る (`-report` の段でも実際に止まった = 実測)。 その状態で送った job は本体で止まり、 紙を入れた時に出る (`--printer` はこの時 ⚠️ を出す)。 ⚠️ **送った後に出たかを CUPS の `lpstat` で判断しない** — 本体で止まった job も「プリント中」 と出続ける。 本体の job は IPP の Get-Jobs (`which-jobs not-completed`) の `job-state` (`processing-stopped`) と `job-impressions-completed` (0) で見る (実測)。 本人がその場に居なければ、 止まっていることと紙を入れれば出ることを伝える
- <a id="printer-job-history-limits"></a>**刷り終えた後に「紙が出たか」 は本体からは確かめきれない**: Get-Jobs (`which-jobs completed`、 `requested-attributes` に `job-name,job-state,job-state-reasons,job-media-sheets-completed`) で本体の完了 job を読めるが、 (1) 本体が持つ履歴は直近の数件だけで、 数日前の job はもう載っていないことがある (2) `job-state-reasons = job-completed-successfully` でも `job-media-sheets-completed` / `job-impressions-completed` が 0 のことがある (実測、 同じ本体で枚数が入る job と 0 の job が並んだ)。 CUPS の `lpstat -W completed` の完了時刻は本体に渡し終えた時刻で、 紙切れの後なら紙を入れた頃の時刻になる。 ∴ 出たかは紙の現物で確かめる (本人に聞く)。 前に送った job の「完了」 を、 刷り直さない理由にも刷り直す理由にもしない = [もう刷ってあるか](#print-already-done-check) で依頼者に確かめる。 刷る file を作る窓と `lp` を打つ窓が別のときは、 どの file を刷ったかの記録を、 `lp` を打った側の報告と、 その側の CUPS の完了の記録 (`lpstat -W completed -o <queue>` の job の名前と時刻) から書く。 作った側が伝えた推めや見込みから書かない (実測: 作った側が「刷るまでもない」 と見込んだ file も刷られていて、 記録の直しが要った)。 <a id="print-log-is-not-paper"></a>**本人に「刷ってある」「出すだけ」 と伝える文も同じ**: 印刷の記録と job の完了が言うのは「送った」 までで、 紙が今どこにあるかは言わない。 提出を頼む文には、 いつ・どのプリンタに送った記録かを書き、 「紙は手元にありますか」 と先に聞く。 刷った窓は、 刷ったその turn に、 どのプリンタの受け皿に何枚あるかを本人に伝える (実測: 別の窓が共用のプリンタに刷った紙を、 記録だけを見て「刷ってあります」 と本人に書いた。 本人は刷ったことを知らず、 受け皿に紙は無く、 刷り直しになった)
- <a id="printer-toner-levels"></a>**トナーの残りは `marker-names` / `marker-levels` で読める** (`printer-state-reasons` の `toner-low-warning` は低いことしか言わない)。 黒地の多い掲示物を刷る前に、 残りが少なければ本人に伝える
- <a id="printer-unreachable"></a>**問い合わせが timeout したら、 本体に届いていないことを先に疑う**: `--printer` の行が「ipptool が失敗 (TimeoutExpired)」 なら、 用紙が分からないだけでなく、 この機械が本体の網にいないことがある (実測: 持ち運ぶ機械が別の網に移っていて、 IPP も port 631 も応答せず、 本体の網につなぎ直すと通った)。 確かめ方 = `nc -z -G 5 <host> 631` (Linux の nc は `-w 5`)。 届かないなら `lp` に渡さない — CUPS の `ipp://` の queue は job を持ったまま再試行し、 網が戻ったときに遅れて刷る (名前で引く queue の [遅れて刷られる二重](#dnssd-queue-stale-name) と同じ仕組み)。 本人に本体の網へつないでもらってから、 問い合わせを打ち直して刷る。 機械の網 = `pdf-print-preflight.py` の lp の前の検査 (`--hook`) が、 問い合わせの失敗 ∧ port にも届かないときに lp を止める (`lib/printer_media.py` の 🔴 本体に届いていない。 port に届くなら今までどおり ⚪ 未確認で通す)。 遅れて刷られるのを承知で queue に積むときだけ、 command の頭に `PRINT_PREFLIGHT_QUEUE_REASON='<理由>'` を付ける (実測: 同じ形が 2 回目で、 1 回目の後に足した文では止まらなかった)。
- **両面は別に見る**: 本体の `sides-default` が片面でも、 CUPS の queue の既定 (driver 独自の option) が両面のことがある (実測)。 紙に効くのは queue の側 = `lpoptions -p <queue> -l` の `*` の付いた値を見て、 両面か片面かを `lp -o <その option>=<値>` で明示する (どちらにするかは刷る物で選ぶ = 上の [両面か片面か](#duplex-by-use))。 `--printer` はこの既定も出す。
- <a id="duplex-bind-edge-landscape"></a>**両面の綴じ位置は紙の辺で読まれる = 横置きの頁に「左綴じ」 を頼むと上綴じで出ることがある** (実測)。 driver 独自の綴じ位置の option (`BindEdge` など) も、 CUPS の `sides=two-sided-long-edge` / `-short-edge` も、 紙を縦に置いたときの辺を指す。 横置きの頁は紙の上で 90° 回るので、 紙の長辺 (縦置きの左) は頁の上になる。 横置きの頁を左で綴じたいなら短辺側の指定が要る (どの値が効くかは機種ごとに 1 部出して確かめる)。 横長の資料 (スライド等) を左綴じの両面で配るなら、 **2 in 1 で A4 縦置きに上下 2 枚を並べた PDF** にすれば普通の縦置きの左綴じで済み、 この問題を避けられる。 作り方 = [`scripts/pdf-2up-stack.py`](../scripts/pdf-2up-stack.py) `<slides.pdf> --out-dir <dir> [--printer <queue>]` (PyMuPDF の `show_pdf_page` で縦の紙の 1 頁に 2 枚を上下に置き、 白地の頁には細い枠、 `pdf-print-preflight.py --rasterize` に通して全頁と右端の拡大の画像を出す)。 等倍で刷ると右が切れる横長の PDF (16:9 のスライドは A4 より幅が広いことがある) も同じ道具で直る。 縦長の頁の PDF には組まずに止まり、 本文の範囲が紙の幅に収まるかを出す = 縦長の文書はそのまま刷る。 preflight の頁の役割の推定が、 読むための資料の見出し (「…について」 など) を説明書きと読んで止めたら `--include-flagged '<理由>'` (実測)。
- <a id="dnssd-queue-stale-name"></a>**名前で引く queue (`dnssd://…`) は、 本体の広告名が変わると「プリンタを検索しています」 のまま止まる** (実測: 別の Mac から移行した queue で、 広告名の重複回避の番号が付け直されていた)。 同じ本体を IP で指す queue (`ipp://<host>/ipp/print`) が同じ Mac にあればそちらで刷る。 止まった job は **先に `cancel` してから**別の queue に出す (放っておくと、 名前が解けた時に遅れて刷られて二重になる)。 queue の追加・削除はシステムの設定なので user に頼む。 見分け方 = `lpstat -p <queue>` の 2 行目、 `dns-sd -B _ipps._tcp local.` の広告名と `lpoptions -p <queue>` の `device-uri` の名前の突き合わせ。
- **意図して別の紙に刷る** (縮小・拡大。 本体が PDF の用紙を扱えないとき = 例: A3 の掲示物を A4 機で刷る) ときは、 刷る file 自体をその紙にする = `pdf-print-preflight.py <元.pdf> --rasterize <刷る.pdf> --fit-paper <用紙>` (縦横比を保って縮め、 中央に置く raster 版)。 `lp -o fit-to-page` に縮小を任せると、 PDF と本体の用紙が食い違ったまま送ることになり hook が止める。 A3 が要るならその 1 枚をコピー機で拡大する (実測)。 `PRINT_PREFLIGHT_PRINTER=0` を付けるのは、 本体の報告が誤っていると現物で確かめたときだけ。

<a id="print-intermediate-files"></a>**刷るために作った file は元の文書の完全な写し**: raster 版や頁を選んだ版を、 元の file の隣・repo の中・同期される folder に作ると、 機密の文書が同期や commit で別の場所に複製される。 session の作業用の temp dir に作り、 機密の文書なら刷り終えたら消す (作り直しは数秒 = 残す理由が無い)。

<a id="raster-not-for-electronic-submission"></a>**刷る用の raster は紙のためだけの版 = 電子で出す書類には受け取った元の file を付ける** (実測): 電子で受け取った領収書・請求書 (PDF) を経費の system に登録してもらう経路 (事務へのメールの添付・upload) では、 受け取った file をそのまま出す。 日本の電子帳簿保存法の下では電子で受け取った取引の data は電子のまま保存され、 事務の手引きが「加工せず、 そのまま」 と求めることがある = A4 に縮めた raster や、 印・書き込みを足した版は加工した写しになる。 同じ件で紙と電子の経路が並ぶ (様式の原本は窓口、 領収書はメール) ときは、 どの経路にどの file を出すかを案件の記録に書き、 刷る用の file は名前で分ける (例 `<元の名>_A4_raster.pdf` = 刷る用、 メールに付けない)。 元の file を案件の記録から指しておく = 刷る用しか手元に無いと、 それを添付に使う。 説明のために札を付けて 1 つの PDF に綴じた添付資料も、 説明の資料にはなっても証憑としては加工した写しに数えられ、 元のメールの転送と元の file を別に求められることがある (実測) = 証憑として出すメールは受け取った受信箱から届いたまま転送し、 file は届いた・落とした原物を付ける。 綴じた PDF は説明の資料として添える。

## <a id="print-submission-pages-only"></a>刷るのは窓口に出す頁だけ — 頁の役割を記入 map に書き、 刷る file に埋め込み、 刷る直前に読む

**構造**: 配布される様式の file は、 窓口に出す頁と出さない頁の束であることが多い — 様式に付いてくる説明書き・注意事項・募集の案内、 記載例・見本、 選択肢やマスタの一覧 (spreadsheet の別 sheet)、 本人の控え、 白紙の頁。 生成の単位を「様式の file」 にすると、 出さない頁が黙って紙に流れる。 しかもどの段も全頁を刷る前提を疑わない: 生成は file を丸ごと PDF にし、 記録は出力を丸ごと記録し、 手順書は「刷るのは N 頁」 と写し、 **頁数の検査は N 頁であることを期待どおりと通し** (頁数の一致は「はみ出していない」 しか言わない = 刷る頁の集合を問わない)、 `lp` は file を丸ごと刷る (実測)。 どの頁を出すかは file の外 (記入 map) で決まるので、 刷る段からは見えない。

**規律 (3 段)**:

1. **頁の役割を記入 map (様式ごとの spec) に持つ**: 頁ごとに役割を書く = `submit` (窓口に出す。 受付印を押して返される控えを含む) / `keep` (手元の控え = PDF が控えなので刷らない) / `instructions` (説明書き・注意事項・要領) / `example` (記載例・見本) / `master` (マスタ・選択肢の一覧) / `blank`。 出力の頁集合は `submit` だけにし、 `submit` の頁には**その頁に必ずある字** (anchor) を持たせて生成のたびに照合する (様式が改訂されて頁の中身がずれたら生成が止まる)。 様式の file を丸ごと 1 本の PDF にする経路 (Word の文書等) は**全頁の役割を必須**にする。 sheet と印刷範囲を選んで組む経路 (spreadsheet) は、 刷る sheet を **whitelist** で持てば足りる (blacklist だと、 様式に足された説明の sheet が刷られる)。
2. **刷る file は提出頁だけで作り、 その宣言を file に書き込む**: 頁は file で選ぶ (`lp -o page-ranges` は無視される queue がある = [`lp-page-ranges-distrust`](#lp-page-ranges-distrust))。 印刷用の raster 版は字を持たず、 刷る段で中身を読めない → 作る道具が「全頁 = 提出頁」 の宣言を PDF に書き込み (Info 辞書。 raster 化・頁の抜き出しで引き継ぐ)、 刷る段がそれを読む。 実装 = [`scripts/lib/print_pages.py`](../scripts/lib/print_pages.py) (宣言・推定・判定。 記入 map を持つ生成道具には `role_map_problems` = 役割の宣言の矛盾 / `anchor_misses` = 頁の目印の照合 / `declare_submit` = 出力への宣言、 宣言の無い頁に strong の推定が当たれば書かずに止める理由を返す) + [`scripts/pdf-print-preflight.py`](../scripts/pdf-print-preflight.py) `--pages <頁>` (その頁だけの raster / vector を作って宣言する)。
3. **刷る直前の gate は頁の一覧を出し、 宣言の無い複数頁と、 出さない頁に見える頁を止める**: 宣言の無い file は見出しから推定する — strong = 記入例・記載例・見本・表示例 / 控 / 注意事項・留意事項・要領・手引・記入方法 / 白紙 (1 頁でも止める)、 weak = 見出しが「…について」 / 罫線も画像も無い短い行の一覧 (一覧に ⚠️ で出すだけ)。 **宣言の無い 2 頁以上は推定に関わらず止める** (= どの頁を出すかを決めてから刷る。 raster は中身を読めない)。 推定で疑わしい頁を残すなら理由を宣言に残す (`--include-flagged '<理由>'`、 読むために刷る資料など)。

<a id="all-pages-are-deliverable"></a>**全頁とも出す物のときも宣言は要る** (= 様式でない配布物): 束のすべてが渡す物 (配布資料・手引き・読むために刷る資料) でも、 gate は「宣言の無い 2 頁以上」 で止まる。 これは誤検出ではなく、 **頁の一覧を 1 度見て「全部出す」 と決める**ことが gate の目的だから (出さない頁が 1 頁も無い、 を確かめた記録が宣言)。 決めたら `--pages all` で宣言する。 頁を選ぶだけなら `--extract` (= vector のまま。 字が残り file も軽い)。 ⚠️ **ただし font の検査の ✓ を「raster 化は不要」 の判定に使わない** — ✓ は「[`print-raster-pdf`](#print-raster-pdf) の既知の壊れ方 (PyMuPDF 描画・非埋め込み) が無い」 だけで、 **RIP が全 glyph を出す保証ではない**: 正しく subset 埋め込みされた CM Type1 CFF + 和文 CID の束が font ✓ のまま laser queue で記号 (slash・Greek 大文字) を落とした実測がある。 ∴ **記号・数式の多い文書と、 その queue で化けた実績のある文書は `--rasterize` を既定**にし、 `--extract` で出すのは刷った現物を見て確かめられるときに限る。 gate の対処文も同じ向きに揃えてある (以前は `--rasterize` しか案内しておらず、 font ✓ の束まで raster 化に誘導していた → 頁の選び方と raster の要否を別の軸として書き分けた)。

**誤判定の向き**: 止めすぎ = 宣言を 1 回足す手間 / 見逃し = 紙の無駄 (gate の無い状態と同じ)。 ∴ 止めるのは strong の語と宣言の無い複数頁に限り、 weak は一覧に出す。 実測 (提出した様式・案内・要領・スライド・論文の束で試した): strong の語が当たったのは記入例・要領・手引・注意事項・白紙だけで、 提出した様式の頁には当たらなかった。 weak の「…について」 は案内文書・スライド・同意書の題にも当たり、 罫線なしの一覧は論文の目次や短い書状にも当たる (= だから weak)。 白紙の判定は「36 dpi で暗い画素が 2 個以下」 = 白紙の scan は 0、 短い 1 語だけの頁でも 10 を超える (実測) ので、 字の少ない頁を白紙と誤らない。 **推定の語を足す・外す前は同じ束で数え直す** = `python3 scripts/lib/print_pages.py --scan <PDF か dir ...> [--strong-only]` (疑わしい頁を 1 行ずつと集計を出す。 一般則 = [`convention-design-principles.md#green-check-endorses-unasked-premise`](../docs/convention-design-principles.md#green-check-endorses-unasked-premise))。

**刷り直しも頁で**: 刷った後に直したら、 前に刷った版と頁ごとに比べて**変わった頁だけ**を刷り直す (`--changed-from <前の版> --pages changed`)。 同じ中身の描画は画素まで一致するので、 変わった頁は機械で決まる。 数式で連動する別頁の変化もこれで拾える ([`printed-artifact-staleness`](#printed-artifact-staleness) 規律 2)。

**控え**: 手元の控えは PDF が控え。 刷るのは窓口が控えに受付印を押して返す運用の時だけ (その時は `submit`)。

<a id="one-form-per-person-file"></a>**1 人 1 枚の様式を何人分か作るときは、 人ごとに別の file にする**: 何人分かを 1 つの PDF に並べると、 印刷機の既定が両面のとき 2 人目の様式が 1 人目の裏に刷られる (= 別人の書類が 1 枚の表裏になり、 別々に署名・提出できない)。 刷る人に片面指定を頼るのでなく、 file を分けて **1 file = 1 人の頁だけ**にしておけば、 既定が両面でも崩れない。 `--rasterize <人ごとの.pdf> --pages <その人の頁>` を人数分回す (実測)。

## <a id="single-gray-level"></a>グレーは 1 段階に固定する — 薄さは色でなく線幅で出す (2026-09-12)

印刷所・印刷機は**複数のグレー濃度を描き分けてくれるとは限らない**。下地 (罫線・補助線・参考要素) を本文から沈めたいとき、濃度を 2 段階 3 段階と刻むと、刷り上がりで潰れて区別が消える。∴ **濃度は文書全体で 1 段階**に決め、強弱は**線幅**で出す。

- **色と太さをマクロ 2 つに集約**しておく (= 試し刷りの後に触る場所が 2 行で済む)。文中に濃度をリテラルで散らすと、1 段階に揃っているかを目で確かめられなくなる
- **細線 × 淡色は掛け算で消える**: 0.3 pt 級の細い線を 30% 未満まで薄くすると、トナー・用紙・機械によって飛ぶ。薄くしたいときは **まず線幅、次に濃度**の順に動かし、最後は実物で確認する ([#print-preflight](#print-preflight))
- 画面で見えた薄さは印刷の薄さではない。薄さの判断は試し刷りまで確定させない

## <a id="printed-artifact-staleness"></a>印刷した紙は digital SoT の fork — 印刷後の修正は「物理伝播 event」

**構造**: 様式 xlsx/PDF を印刷した瞬間、 紙は digital file から**分岐した第二の実体**になる。 以後 digital 側をどれだけ直しても紙は勝手に直らないが、 version 管理・検証 script・diff gate は全部 digital しか見ないため、 **「直したから OK」 と「直した版が紙で提出される」 の間に誰も見ていない隙間**ができる。 典型の壊れ方: 印刷 → 差し戻し等で xlsx を修正 + PDF 再生成 (digital は完治) → 提出日に**手元の旧い紙**をそのまま提出 → 窓口から再差し戻し。 修正から提出まで日が空くほど、 また「印刷・押印は先に一括 / 提出は後」 型の運用ほど起きやすい。

**規律 3 点**:

1. **印刷は記録する event**: 刷った turn で、 当該 task の記録 (TODO notes 等) に**日付つきの点呼行**を残す (書式は運用側で固定、 例: `印刷版: YYYY-MM-DD (対象 = ...)` / `印刷版: なし(メール提出)` / `印刷版: 不明(要確認)`)。 日付が無い「印刷済」 の散文は staleness 判定に使えない。
2. **印刷後の digital 修正 = 物理伝播点呼**: 印刷済みの様式の xlsx/PDF を修正したら、 その修正で無効になる**印刷済みの紙を列挙**して各々「刷り直す / 廃棄 / 訂正印」 を決める。 ⚠️ **数式参照で連動する別ページも点呼対象** — 1 sheet の修正が複数の印刷済みページ (予定表と報告表 等) を同時に無効化するのに、 目前の提出に近い 1 枚だけ刷り直して残りを取りこぼす partial re-print が実事例。
3. **提出直前に版を照合**: 紙を窓口に出す直前、 点呼行の印刷日 vs 当該 file の最終修正 (git log / mtime) を突き合わせ、 修正が後なら刷り直してから出す。

**機械 backstop**: 点呼行 + git log があれば「印刷日以降に source が変わった open task」 は機械検出できる (dashboard 統合の検出器を推奨)。 ただし検出器は点呼行に依存する = 規律 1 と機械は相補 (点呼行 pattern の一般則 = [`convention-design-principles.md §19 (= #rollcall-line-marker)`](../docs/convention-design-principles.md#rollcall-line-marker))。 印刷 preflight (= [`print-preflight`](#print-preflight)) が「刷る紙の品質」 gate なのに対し、 本節は「刷った紙の鮮度」 gate — 直交する別の関門。

**検出器設計の実測知見 (= 偽陽性 2 class、 2026-08 live 検証)**: ① **同日 print↔fix は判定不能** — 「夕方に xlsx を再構築 → 直後に最終版を刷って提出」 が実運用の常態で、 commit 日 granularity の inclusive 比較は偽陽性の洪水になる → **strictly-after (翌日以降の修正のみ) に倒し、 同日の伝播は規律 2 (修正 turn の点呼) を床にする**。 ② **新規ファイル追加は印刷済みの紙を無効化しない** — 案件 dir には後から別書類の PDF が増える (宿泊証明書の事前印字等) → `git log --diff-filter=M` で**修正のみ**を見る (= source xlsx は常に in-place 修正されるので取りこぼさない)。

<a id="printed-artifact-gate-staleness"></a>**鮮度の第 2 の軸 = 関門・規則の側が変わる**: 上の 3 点は「印刷後に digital の中身が変わった」 を見る。 もう 1 つ、 **中身は変わらないのに、 それを合格させた検査や規則が変わる**場合がある (生成道具の欠陥が見つかって直った / 記入の規則が変わった / 押印の運用が変わった)。 このとき刷った紙・送った PDF・手元の出力 file は 1 byte も変わらないので、 修正日と印刷日の比較には何も出ない。 見るのは「今の検査に通るか」 で、 生成道具が出力を今の関門に通し直す入口を持つこと ([`form-case-pipeline.md#regate`](form-case-pipeline.md#regate)) と、 刷る直前の受け入れ ([`#print-preflight-admission`](#print-preflight-admission)) がその軸を持つ。 検査や規則を直した turn に決めることは 2 つある: 既に窓口に出た分を出し直すか (人が決める) と、 手元・輸送中の同じ世代をもう使わせないこと (機械が止める)。 後者は前者の判断と独立に行う。

## <a id="unsealed-page-mail-submission"></a>押印の無いページは紙にしなくてよい — 提出・差し替えの経路は「押印の有無」 で分岐

紙提出が慣習の窓口 (事務・経理) でも、 **物理押印を持たないページ (日程表・依頼書・請求書の押印欄なし版 等) は PDF メール添付での提出・差し替えを受けることが多い** — 押印だけが「紙でなければ運べない」 要素で、 それ以外のページを紙にするのは慣習であって要件ではない。 特に**差し戻し対応の差し替え 1 枚**はメール経路が最短 (= 印刷・出校・窓口往復が全部消える)。

- **確定のさせ方**: 窓口が受けるかは 1 回試せば分かる — 初回は差し替え等の低 stakes な 1 枚で送り、 受理されたらその窓口の default 経路として記録する (以後は迷わない)。 窓口から「紙で」 と指定が来たら従う (= default であって指定を override しない)。
- 🚫 **メール提出の本文に「紙が必要な場合は印刷して持参します」 型の fallback 文言を足さない** — メールで完結する提出にこの一文は冗長で、 相手に重い経路 (紙) を選ばせる誘い水になる。 紙が要るなら相手から言ってくる。 draft 完成時に「印刷して」「持参」「紙で」 を grep して検出。
- ⚠️ **押印済みページを画像印影でデジタル送付するのとは別問題** — 印影を持つ書類の媒体判断 (紙で渡るか file で渡るか) は各運用の印影ルールが正本 ([`physical-seal-required`](#physical-seal-required) 参照)。 本節は「押印がそもそも無いページ」 の経路の話。
- 印刷する場合の直交 gate: 品質 = [`print-preflight`](#print-preflight) / 鮮度 = [`printed-artifact-staleness`](#printed-artifact-staleness)。 そもそも紙にしなければ両 gate とも消える — **「刷らない」 が最強の staleness 対策**。

## <a id="pdf-overlay-anchoring"></a>PDF overlay の値配置は「ラベルの右端」 でなく「セルの罫線」 に anchor する

雛形 PDF にラベルが描かれている様式へ値を `insert_text` で載せるとき:

- ❌ `x = label.x1 + 12`: ラベルと値の間に**セル境界の縦罫線**がある様式 (= 「携帯電話 | 値」) では、 値が罫線に被る or 隣のセルにはみ出す。 画面では「ほぼ合っている」 ように見えて紙で目立つ。
- ✅ **罫線を検出して anchor**: `page.get_drawings()` から `rect.width < 2 and rect.height > 6` の縦線を集め、 ラベル行の y 範囲にかかり `x0 > label.x1` の最も近い線を「値セルの左辺」 とし、 `x = border.x1 + 6` から描く。 罫線が無ければ (同セル内) ラベル右端基準に fallback。 ⚡ **helper = [`scripts/pdf_form_fill.py`](../scripts/pdf_form_fill.py) `put_value_right_of_label(page, label, text, fontname=, size=, cjk=)`** (= この bullet と次の「数字の縦位置」 を 1 呼び出しで。 罫線だけ欲しいなら `border_right_of(page, label_rect)`)。
- ✅ **数字の縦位置**: CJK ラベルは em box が baseline 下に沈むので、 数字を同じ baseline に置くと「浮いて」 見える。 `baseline = label_center_y + 0.36 * fontsize` で数字の cap-height 中心をラベルの縦中心に合わせる。 CJK の値はラベルと同じ baseline (`label.y1 - 1.8`) でよい。
- ✅ **○ 印**: `page.get_text("rawdict")` で「（」 と「）」 の glyph bbox を取り、 その隙間の中心に `draw_oval` (半径 ≤ 行高/2 − 0.6、 上限 4.3pt)。 半角 `( )` は隙間が 2-3pt しか無いので円が括弧に被るが、 読みとしては「○」 で通る。 **docx 側に全角 ○ を打ち込まない** (= 幅が変わり折り返す、 [`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow))。
- ✅ **認印**: 「印」 ラベルの中心に 30pt 角の PNG を `insert_image(overlay=True)`。 gray raster にすると朱が消える。
- ✅ **○ の helper**: 語を囲む = [`scripts/pdf_form_fill.py`](../scripts/pdf_form_fill.py) `circle_word(page, key, near=見出しrect, x_min=, x_max=, pick="unique")`、 空の括弧の中 = `circle_paren_gap(page, key)`。 同じ語が別の欄にも居る (「無」 が注記に、 1 文字の「C」 が略語に) ので、 見出しの行と x 範囲で絞り、 一意でなければ例外にする。 PyMuPDF の `search_for` は ASCII の大文字小文字を区別しない (= 「C」 は語中の c にも当たる)。
- ✅ **認印の前に氏名**: 認印を overlay する turn で、 氏名欄そのものが空のまま残りやすい (実測 = 「印」 の位置だけを見て氏名を入れ忘れた)。 「印」 は氏名欄の右端に居ることが多いので、 印の中心を少し左に寄せないと右罫線に掛かる。
- ✅ **docx に段落を足して値を書くとき**: 見出し・注記の段落を `deepcopy` して足すと、 **その段落の太字・字の大きさを引き継ぐ** (実測 = 研究計画の本文が全部太字になった)。 足した run の `bold=False` と size を明示する。 行の高さが固定でない表では、 本文が 1 行増えるだけで 1 頁目の末尾の行が次の頁に押し出される ([`docx-autofit-grid-overflow`](#docx-autofit-grid-overflow)) = 生成したら頁数と各頁の先頭行を確かめる。

## <a id="zip-cp932-filenames"></a>日本語ファイル名 zip の展開 (= cp932 文字化け)

事務・官公庁からの添付 zip は**ファイル名が cp932 (Shift-JIS) エンコード**のことが多く、 macOS の `unzip` は cp437 と解釈して文字化けする (macOS 版 unzip には `-O cp932` オプションが**無い**)。 python の zipfile で cp437 → cp932 に re-decode して展開する:

```python
import zipfile
with zipfile.ZipFile('書類.zip') as z:
    for name in z.namelist():
        try:
            decoded = name.encode('cp437').decode('cp932')
        except (UnicodeDecodeError, UnicodeEncodeError):
            try:
                decoded = name.encode('cp437').decode('utf-8')
            except Exception:
                decoded = name
        with z.open(name) as src, open(decoded, 'wb') as dst:
            dst.write(src.read())
```

UTF-8 フラグ付き zip (最近の Windows / macOS 生成) は decode が例外になるので fallback で素通しする。 dir 構造を含む zip は `decoded` の親 dir を `os.makedirs(..., exist_ok=True)` してから書く。

## <a id="example-sheet-to-real-data"></a>「記入例」 シートの実データ化 (= 記入例置換型の様式)

様式によっては**空欄の記入 sheet が無く、 記入例入りの sheet 1 枚だけ**が配られ、 記入例を実データに置き換えて提出する型がある (sheet 名に「記入例」 が残っていてもそのまま提出する)。 この型の罠:

1. **記入例の残骸**: 例示の人物・データ行 (○○○○ / ◇◇大学 等) を**全 cell クリアしてから**実データを書く。 実データ行数 < 例示行数 なら余った例示行も全列クリア (= 例示のまま提出しない)。 行 delete は merged 範囲 / validation 範囲がずれるので不可、 値クリアで対応。 [`diff-form-xlsx.py`](#diff-form-xlsx-detection) の出力で「例示が消えた (VALUE_CHANGED → empty)」 と「実データが入った (INPUT_FILLED)」 を分けて検収できる。
2. ⚠️ **pulldown 源泉 cell を消さない**: この型の様式は list validation の**選択肢そのものを同 sheet の helper cell** (= 表の右外の列等、 `formula1=$N$34:$N$37` のような cell 参照) に生値で置いていることがある。 記入例クリアの範囲に helper cell を含めると **validation の選択肢が壊れる**。 [`form-dump-first`](#form-dump-first) の data_validations 出力で `formula1` が cell 参照のものを特定し、 クリア範囲から除外する。
3. 条件付きチェック項目 (= 「上記②〜⑤が確認できない場合…」 型) は**前提が満たされていれば空欄が正**のことがある (= 案内 PDF の補足事項に「チェックは必須ではありません」 と明記される型)。 全項目を ○ で埋める reflex を出さず、 各項目の条件文を読んでから埋める。

## <a id="printed-page-number"></a>人に頁を示すときは冊子の頁番号で — PDF の何枚目かとは違う

規程・マニュアルの PDF は表紙や目次に頁番号が無く、 **本文の頁番号 (footer の数字) と PDF の何枚目か がずれる** (実測: 1 ずれ)。 tool の抽出は PDF の枚数で数えるので、 そのまま「p17」 と書くと相手の冊子では別の頁になる。

- 頁を引く前に、 その頁の footer の数字を確かめる: `page.get_text("words")` のうち y が頁の下端 1 割に入る語 (= 頁番号)。 冊子の番号で書き、 記録には「冊子 pN (= PDF の M 枚目)」 と両方残す
- 相手 (事務) が頁を引いてきたら、 それは冊子の番号として読む

## <a id="pdf-preview-font-compatibility"></a>PDFの日本語だけがプレビューで消えるとき

同じPDFがローカルの描画画像では読めるのに、別のビューアでは日本語だけ消えることがある。まず問題の表示面・同じページ・同じファイルかを照合し、組版の問題とフォント描画の互換性を切り分ける。題目や本文の言い換え、文字サイズの変更で対処しない。

1. 元PDFを画像に描画して日本語の字形を目視し、問題のビューアの表示と比べる。
2. `pdffonts source.pdf` で埋め込み・種類・encoding・ToUnicodeの有無を読む。埋め込み済みだけで全ビューアの描画成功と判定しない。ToUnicodeの有無だけで欠落の原因も断定しない。
3. 元PDFの描画が正常なら、文字を図形へ変換した別のプレビュー用PDFを作って比較する。

```sh
gs -q -sDEVICE=pdfwrite -dNoOutputFonts -dBATCH -dNOPAUSE \
  -sOutputFile=preview-outlined.pdf source.pdf
pdffonts preview-outlined.pdf
```

派生物はページ数・用紙寸法・フォント資源が0件であることを照合し、元PDFと同じ条件で描画して全体と文字の寄りを目視する。図形化した文字は検索・コピーの文字情報を失うため、文字を保持する元PDFを原本として保管する。最後は問題のビューアでも表示を確認する。別の描画エンジンの正常画像だけを、そのビューアで直った根拠にしない。

この方法は正常な字形を図形へ変換する。元PDFの描画自体が化けていれば、その誤った字形も図形化される。[matplotlibのCJK図をTeXへ取り込んだ後に字形が壊れる事例](latex.md#matplotlib-cjk-figure-embedding)と区別し、生成元から直す。

## <a id="related-repos"></a>関連リポ

- 実例: ある grant 申請 repo の specific 助成事業 dir 内の `fill_xlsx.py` (= 様式 1 xlsx 自動 fill)
- docx 自動 fill 実例: 同 dir の `fill_forms.py` (= 様式 0 + 様式 2 docx fill、 [`docx-fill-xml-edit`](#docx-fill-xml-edit) のリファレンス実装)
- ヘルパ抽出元: 同上 `fit_cell` 関数 (内部、 上記 [`wrap-text-needs-row-height`](#wrap-text-needs-row-height) のリファレンス実装)
- 業績選定の連携先: ある物理研究 repo の `papers/grant_pubs.py` (INSPIRE 連携)
