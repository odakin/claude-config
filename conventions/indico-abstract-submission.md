<!-- doc-meta
when: Indico (CERN 等) の会議に abstract 投稿・参加登録・支払いを進めるとき、会議の実績やアカウント重複を確認するとき + 自分の講演・座長の枠の日時を時間割で確かめるとき・運営から時間割の更新の便が来たとき (#timetable-json-export) + 講演の資料 (スライドの PDF) を Indico に載せるとき・login できずに載せられないとき (#upload-slides)
category: office
summary: Indico (indico.cern.ch 系) の abstract 投稿で実際に踏んだ機構と落とし穴 (= CERN SSO の login 経路選択 〔guest 登録の確認 mail が来ない / 外部 ID = Google 等で入り既存 profile に紐付ける〕 / 所属は SSO 同期を切らないと編集不可 / 別 mail で profile が二重化したら merge 依頼 / abstract form の Authors 〔= 発表者を含む著者〕 と順序は手動並べ替え 〔alphabetical は自分で〕 / 受理通知 mail に abstract ID / reminder 分単位 〔1 週間 = 10080〕 / 本文は plain text 寄り / 参加費を主催側の販売サイトで払う場合の区分既定値・手数料・決済代行だけの checkout・請求通貨で払う・未払い注文の取消 = #external-checkout / 研究費精算の費目・宛名つき領収書・購入日 TTM 換算 〔scripts/fx-ttm-jpy.py〕 = #fee-reimbursement / 発表の証明に Contribution の公開ページ・推測 URL は別 event を返す = #presentation-proof)。 jps-talk-submission.md / paper-submission.md の sibling (会議 abstract 側)
-->
# indico-abstract-submission.md — Indico 会議 abstract 投稿の機構と落とし穴

**Load this when**: Indico (CERN が運営する indico.cern.ch、 または各機関の self-hosted Indico) の会議に abstract / talk を申し込むとき、 あるいは login・所属・重複アカウントで詰まったとき。

会議ごとの値 (締切・track 名・字数上限・採否通知時期) は当該 event page が正本。 本 file は **Indico という platform で毎回同じように効く機構と落とし穴**だけを持つ (= [jps-talk-submission.md](jps-talk-submission.md) / [paper-submission.md](paper-submission.md) と同じ思想)。 個人の ID・どの外部 ID で入ったかは個人層に置く。

## 1. login 経路 (indico.cern.ch = CERN SSO)

- login ボタンは CERN SSO に飛ぶ。 選択肢は概ね (a) CERN account / (b) **guest (external) account を新規作成** / (c) **外部 ID provider (Google 等) でサインイン**。
- (b) は **確認 mail が届かない・遅れることがある** (実測: 待っても来ない)。 先に (c) を試す。 Google で入ると、 **同じ mail address の既存 Indico profile があればそこに紐付く** (= 過去に登録した profile がそのまま使える)。
- <a id="sso-password-field-is-staff"></a>**SSO 画面の最初の Username / Password の欄は CERN account 用** (email は受け付けない)。 外部 ID で作った profile に CERN の password は無いので、 "Forgot Password?" を回しても直らない。 **"Sign in with a social account" の段の Google** を押す = 窓が広ければ右の列、 狭ければ下へ送った先に出る (= 「Google で入る経路が無い」 と見えるとき)。 "Email - Guest Access" は別の profile になりうるので選ばない。
- 一度外部 ID で入れたら、 以後もその ID で入る (= 別の mail で guest を作ると profile が二重化する)。

## 2. profile と所属

- profile の **affiliation は SSO から同期**されている場合、 編集欄が disabled。 profile 設定の **「同期 (sync) を OFF」** にしてから書き換える。
- 別 mail address で profile ができてしまった (= 職場 mail と個人 mail の 2 つ) ときは **Indico サポート (event の contact ではなく indico 運営) に merge 依頼** mail を送る。 返事は数日〜。 abstract は先に出してよい (= merge は後追いで効く)。

## 3. abstract form

- **Authors と Co-authors は別欄**: Indico の "Authors" = primary authors (= 発表者を含む、 採録に載る著者)、 "Co-authors" = 副次。 **通常の共著論文の著者は全員 Authors に入れ、 自分に speaker flag** を立てる。 Co-authors 欄は空でよい。
- **並び順は手動** (= 追加順のまま)。 alphabetical にしたいなら自分で並べ替える (drag / 上下)。 後から気付くと編集で直せるが、 提出前に 1 度見る。
- 著者 entry は Indico の user DB 検索で追加できるが、 **所属が古い** ことがある (= 本人 profile 未更新)。 表示名・所属を form 上で上書きして揃える。
- 本文は plain text 中心 (= markdown は効かない、 LaTeX は event 設定次第)。 字数 / 単語数上限は event 設定、 超過は submit 時に弾かれる。
- **タイトルの大文字**: 投稿 form は何も強制しない。 分野の慣習 (素粒子は sentence case が普通) に合わせる。 副題の区切りは「:」 + 次語を大文字 (架空の例: "Wave packets do not spread uniformly: A closer look")。
- 受理通知 mail (subject に "abstract" + event 名) に **abstract ID と URL** が入る — 記録はその mail の messageId と ID を残す (= 後の採否通知・修正依頼は ID で来る)。
- "Submit" 後も締切まで編集可 (= event 設定次第)。 編集したら再度 confirmation が来ることがある。

## 4. reminder / calendar

- event timetable の reminder 設定は **分単位**の数値入力 (1 週間前 = 10080、 1 日前 = 1440)。
- 採否通知は event page の "Call for Abstracts" に書かれた日付を calendar / TODO に入れる (= Indico から自動では来ない)。
- <a id="timetable-json-export"></a>**自分の講演・座長の枠の日時は、 時間割の JSON export で読む**: `https://<host>/export/timetable/<event id>.json` (公開の会議ならログインせずに取れる)。 道具 = [`../scripts/indico-timetable.py`](../scripts/indico-timetable.py) (`--match` = 題・発表者・session 名の正規表現、 `--tz` = 手元の時刻の tz、 `--save` = 根拠として JSON を残して sha256 を出す、 `--sessions` = 講演でなく session の枠 〔枠の始まりと終わり・講演の数・最後の講演の終わり〕)。
  - 時間割の画面がボット確認の頁で止まった回でも、 この JSON は User-Agent を付けた素の GET で取れた (実測) = 「Indico が読めない」 で予定表への登録を止めない。
  - 時刻は会議の tz (`Europe/Geneva` など) で出る。 手元の時刻へは tz の表で変換する (夏時間の有無を固定の時差で手で足さない)。
  - **時間割は会期の前にも動く** (講演の追加で session が延びる・講演の長さが変わる)。 運営から「時間割を更新した」 の便が来たら、 自分の講演の枠だけでなく、 座長など自分が持つ session の終わりの時刻も読み直し、 予定表の予定と照らす (実測: 講演の枠の追加で、 座長を務める session が予定表の終わりの時刻より延びていた)。 session の枠の終わり (Session の `endDate`) と最後の講演の終わりは違うことがある = 予定表には枠の終わりを入れる (講演の行には出ない = `--sessions` で読む)。
  - <a id="day-of-check"></a>**会期中の当日・翌日の予定は、 時間割の JSON だけで確かめない**: 遠出・集合・懇親の時刻と場所は JSON に正しく載っていないことがある (実測: 遠出は JSON では出発の時刻と合わない仮の枠で、 正しい出発の時刻と集合の場所は、 前の晩の主催のメールの本文と、 そこに付いた画像の行程表にだけあった。 部屋の名の欄も空だった)。 見る口は 3 つ = ① 主催・旅行会社のメール (画像の添付も開く) ② 時間割の JSON ③ 会議のトップの頁に付いたプログラムの PDF (JSON より古いことがある = 講演の数や終わりの時刻が食い違ったら JSON を採る)。 どこにも無い集合の場所は「書面に無い」 と伝え、 推測で埋めない。

## 5. 記録の最小セット (個人層 / 案件 repo 側)

- login に使った外部 ID・profile URL・merge 依頼の有無 (= 次回また詰まらないため)
- abstract ID・提出版本文・著者順・confirmation mail の messageId
- 採否通知の期日 (TODO)

## <a id="registration-payment-separation"></a>6. 採択・参加登録・決済・猶予は別の状態

- Abstract の提出・採択は参加登録を兼ねるとは限らない。参加登録番号と採択番号を
  別々に記録し、登録完了画面と通知を確認する。登録完了は支払い完了ではない。
- 登録時には実際のフォームの必須項目と文字数上限を読む。登録フォームの `Abstract`
  欄は、別途採択された概要の投稿欄と容量が違う場合がある。既に採択済みなら、欄の
  用途と許容内容を確認して既存ID/URLへの参照を使い、科学概要を勝手に改作しない。
- 送信後に入力画面へ戻っても再送を連打しない。赤枠・文字数制限・エラー表示と
  サーバー側の登録状態を調べる。AXで値やエラーが省略されている場合は、スクリーン
  ショットまたは画面に対応するDOM属性で補う。[フォームの送信確認](web-form-automation.md#submit-truth-is-server-state)
- 重複プロフィールの統合依頼は独立案件。依頼済みを統合済みとせず、実際のprimary
  メール・ログイン先・採択済み投稿との関連を確認する。既存主アカウントで登録可能か
  と、統合が完了したかを混同しない。新しいアカウントを追加して重複を増やさない。
- 参加費の区分・通貨・宿泊等の包含範囲・手数料は支払画面で確認する。日付や国籍・
  学生区分の既定値をそのまま使わない。決済と対外連絡は、それぞれの明示承認に従う。
- 猶予の依頼・運営の承認・支払実行・受領確認を別々に追う。早割期限、通常登録期限、
  支払受領期限、個別の発表取消期限も別。一般期限の前の催促は、すぐ期限切れという
  意味でも、その日まで枠が保証されるという意味でもない。

## <a id="presentation-proof"></a>6b. 発表することを証明する書類 (学内の出張・助成の添付)

- **Contribution List の個別ページ** (`/event/<id>/contributions/<contribution id>/`) は login 不要で公開され、 題目・種別 (Talk 等)・発表者と所属・著者が載る
  = 「招待講演・論文発表を明示する書類」 に使える。 **abstract ページ** (`/abstracts/<id>/`) は login を要求するので、 そのままは使えない (実測)。
  PDF 化 = 保存した HTML を [`scripts/html-print-pdf.py`](../scripts/html-print-pdf.py) `--base-href https://<indico host>/` (アイコン用の font は四角に化けるが文字は残る)。
- 採択の通知メールも PDF にして一緒に出すと、 まだ timetable が公開されていない時期でも発表が確定していることを示せる。
- ⚠️ **URL の数字は event 内の連番ではなく site 全体の通し番号** (ページ `/page/<id>-<slug>`、 contribution など)。 推測で組んだ URL は **別の event のページ**を返すことがあるので、
  取得したら `<title>` の event 名を確かめる。 リンクは event の Overview から辿る (実測)。

## <a id="upload-slides"></a>6c. 講演の資料 (スライドの PDF) を載せる

- 載せる所 = 自分の講演の個別ページ (`/event/<id>/contributions/<contribution id>/`) の資料の欄。 **speaker の profile で login してから**でないと、 足す口が出ない。 contribution id は時間割の JSON ([#timetable-json-export](#timetable-json-export)) の `contributionId` で引く。
- login できない・急ぐときは、 運営に PDF をメールで渡して載せてもらえるかを案内の便で確かめる (「送れば代わりに載せる」 と書く会議がある)。 送る相手は会議の運営で、 Indico の運営 (2 の merge 依頼の宛先) ではない。 メールで渡すときは、 大きすぎる PDF を先に軽くする = [`scripts/pdf-shrink-images.py`](../scripts/pdf-shrink-images.py) ([`gmail-sending.md#oversize-silent-failure`](gmail-sending.md#oversize-silent-failure))。
- **載ったかは login なしで確かめられる**: 時間割の JSON の、 その講演の `material` の `files` / `folders` (載る前は空)。 運営に頼んだときは、 日を決めて 1 回見る。
- 載せると誰でも読める。 載せる前に、 話していない頁 (バックアップ・外した頁)・未公表の図・発表者ノートが PDF に入っていないかを全頁で見る。

## <a id="conference-evidence"></a>7. 会議の実体と参加価値を分けて評価する

Indicoへの掲載や著名な諮問委員名だけを保証として扱わない。過去の登壇者・実験
グループ自身の活動記録など、運営サイト外の一次資料で参加実績を裏取りする。
実開催の裏付け、今年の登壇者、研究テーマとの適合、運営・返金条件、会議録投稿の
義務や追加費用は別の論点。実体のある会議でも、今年の交流価値まで確定はしない。

## <a id="itinerary-quote-comparison"></a>8. 渡航費は同じ旅程条件で比較する

出発日だけでなく、現地到着日・現地を出る日・日本帰着日を固定して比較する。
水曜現地発でも日本着が木曜になる旅程を、水曜帰国便と同列にしない。安価でも
長時間乗継や別の必要宿泊が増えるなら、その条件を金額の横に示す。
検索例の日付を実際の訪問可能日と混同せず、曜日変更は招待者との調整事項として残す。
総額・通貨・税/燃油・手荷物・変更/取消条件・取得時点・販売元を確認し、広告の最安値や
片道区間額を、選択した往復便の確定総額として報告しない。費用の安さと研究費への
支出適格性も別であり、予算枠をそのまま未拘束残額と扱わない。

## <a id="external-checkout"></a>9. 参加費を Indico の外 (主催側のサイト) で払うとき

Indico の登録と参加費の決済が別のサイトに分かれている会議がある (Fees ページのリンク先が
主催団体・出版社の販売サイト)。 [§6](#registration-payment-separation) の「登録完了 ≠ 支払い完了」 に加えて:

- **アカウントが別**: 販売サイトは Indico とは別のアカウントで、 cart を見るだけでも login を
  要求することがある。 アカウント作成は本人の操作。 どのメールで作ったかを記録に残す。
- **区分の既定値**: 商品カードの select (国内 / 国外・学生・対面 / オンライン) の既定値は
  主催国の区分のことがある。 **選んだ後のボタンや cart の金額**で区分を確かめる。 cart に
  同じ商品が 2 つ入っていないかも見る。
- **手数料の加算**: checkout で送金手数料等が % で足されることがある。 合計は cart と決済画面の
  両方で確認し、 報告には内訳 (参加費 + 手数料) で書く。
- **決済手段が決済代行だけのことがある**: 決済ボタンが決済代行 (PayPal 等) だけで、 アカウント
  不要のカード払いボタンは販売者の設定しだいで出ない。 本人が代行を使いたくない場合は、
  (a) 代行のアカウントを作ってカードで払う (b) 公式ページに載っている銀行振込 (c) 運営に別の手段を
  問い合わせる、 を並べて本人に選んでもらう。 カード番号の入力とアカウント作成は本人。
- **休眠アカウント**: 決済代行は長く使っていないアカウントを解約することがある。 「持っているはず」
  で案内せず、 代行からの過去の通知メール (解約予告・解約完了) で状態を確かめる。
- **通貨の選択**: 決済画面で円換算を選ぶと、 代行の換算手数料込みのレートになる (数 % 上乗せ)。
  **請求通貨のまま払う**とカード会社の換算になり、 日本発行のカードでは一般に海外事務手数料
  (1.6〜2.2% 程度) で済む。 画面に出る換算レートを実勢レートと比べてから選ぶ。
- **読み仮名欄**: 代行の口座開設フォームは読み仮名欄の字種を厳しく見る ([`web-form-automation.md#kana-reading-field`](web-form-automation.md#kana-reading-field))。
- **未払いの注文が残る**: 決済画面を途中で離れると、 販売サイトに未払い (PENDING) の注文が残る。
  注文一覧に取消ボタンが無くても、 決済代行画面の「キャンセルして戻る」 の戻り URL
  (販売サイトの checkout/cancel) を login した状態で開くと取り消せることがある。 未払いなので
  放置しても請求は来ないが、 運営への報告には**支払い済みの注文番号**を明記する。
- **支払後の報告**: 注文番号・金額の内訳・決済の取引 ID・Indico の登録番号を 1 通にまとめ、
  運営からの質問 (講演区分等) への回答も同じ便に載せる。 研究費で精算しうるなら、 領収書の宛名を
  所属機関の規程に合わせて同じ便で依頼する。 支払いの記録は決済代行の領収メールを正とする。
- **取引 ID は 2 つある**: 販売サイトの自動領収メールに載る決済代行の取引 ID (売り手側) と、 決済代行が買い手に送る領収書の取引 ID は**別番号** (実測)。
  報告や精算に書くときは、 どちらの書類の番号かを添える。 販売サイトの自動領収は宛名が名前だけで所属が入らないことが多い (= 機関宛の領収書にはならない)。
- <a id="fee-reimbursement"></a>**研究費で精算するとき** (機関の規程が優先。 以下はよくある形):
  - **費目**: 参加費を旅費に含めず、 会費等の別費目で立替精算する機関がある。 出張手続き (出張届・旅費) とは別の伝票になる。
  - **領収書**: 宛名を「機関名 + 氏名」 に求められることが多い。 **カード明細は領収書の代わりにならない**ことが多いので、
    運営に宛名つきの receipt を依頼する (決済代行の自動の領収メールは宛名が個人名だけ)。 カードは本人名義・1 回払いが条件のことがある。
  - **円換算**: 「購入日の TTM」 で換算させる規程が多い。 カード明細の円額やカード会社のレートとは一致しない。
    公表相場から計算する = [`scripts/fx-ttm-jpy.py`](../scripts/fx-ttm-jpy.py) (`<日付> <通貨> <外貨額>`、 休日と 100 通貨単位の通貨を扱い、 丸めは 3 通り並べる)。
    購入日は決済した現地日付でなく、 **精算する機関の所在地の日付**で数える (時差で日付がずれる)。
  - **手数料**: 販売サイトが足した手数料を参加費と一緒に立替額に入れてよいかは、 事務に確かめる。
  - **財源の期間**: 期間の決まった研究費 (単年度・半年の補助金) では、 支払日と会期がどちらも期間内か、 精算の締めがいつかを先に確かめる。
  - **国の競争的研究費での区分**: 府省共通経費取扱区分表では、 学会参加費は「その他（諸経費）」 (不可分なランチ・バンケット代を含む。
    参加のための交通費・宿泊費は「旅費」)。 発表の参加費・発表登録費は「研究計画の遂行に必要で、 事業期間内の発表なら対象になり得る」、
    入会金・年会費は同じ扱いにならない、 と FAQ で示す事業がある。 この区分は機関の立替伝票の費目名 (例: 会費) とは別の軸なので、 両方を書き分ける。
