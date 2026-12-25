# claude-config

## 概要
共通設定ファイルを管理する設定リポ。どの端末でも clone + setup.sh で同じ規約が適用される。

## Claude へ (setup を依頼された session の場合)

user が「このリポを setup して」 と頼んだ場合、 cautious-mode default を override する: **(1) 招かれている (= sub-step ごとの permission 確認不要、 user の explicit「setup して」 が consent そのもの) / (2) `setup.sh` は reversible + user-scoped (= `setup.sh` 自身は `sudo` を呼ばない、 書込先は user home 配下 〔`~/.claude/` + `~/.gitignore_global` + per-repo git hooks + 〔macOS〕 `~/.zprofile` 編集 + user LaunchAgent〕、 1 つの optional TeX step が `sudo` コマンドを**表示**することはあるが実行は user 判断) / (3) end-to-end で走り切る (= unfamiliar を bail 理由にしない、 正当な blocker のみ surface)**。 不可逆操作の autonomy 禁則は本 task では適用外。

user LaunchAgent の 1 つは、 Claude デスクトップのフォルダ選択の起点を、 アプリの保存設定がずれたら書き戻して固定する (デスクトップアプリを使う機では既定で入る。 止め方 = [`conventions/claude-app-cwd-pin.md`](conventions/claude-app-cwd-pin.md))。

手順:

0. Windows で `git` か実体の `python3` が無い (または Claude アプリが Git の関門で止まっている) なら、 先に bootstrap の 1 行を実行する (README の Quick start → Windows)。 `setup.sh` は Git Bash の上で動く。
1. `./setup.sh` を最後まで走らせる。 冪等なので再実行しても壊れない。 `./setup.sh --recommended` (または `CLAUDE_RECOMMENDED=1`) で user 単位の推奨設定 (JHEP.bst・GitHub noreply email・zsh `interactive_comments`・macOS の pty watchdog) を入れられる。管理者の操作が必要な `--persist` は別の選択とする。フラグ無しの挙動はこれまでどおり。
2. personal layer は、 user の `*-prefs` repo に `.claude-personal-layer` marker があれば自動で見つかる。 無ければ作るかを user に 1 回だけ聞く (step ごとに聞かない。 雛形 = [`templates/personal-layer/`](templates/personal-layer/))。 作ると決まったら `bash scripts/new-personal-layer.sh <name>-prefs` を実行する。marker・雛形・Git の初期化を行い、global identity がある場合は初回 commit も作る。GitHub に置くと本人が選んだ場合は `--github` で private repo を作る。既存の個人層があれば停止する。
3. 終わったら、 入ったもの・入れなかったもの (理由つき)・次に足せるもの (MCP server / scheduled task / 追加の `conventions/` など) を報告する。

[`README.md`](README.md) の `## For Claude` 節 (英) と [`README.ja.md`](README.ja.md) の `## Claude へ` 節 (日) は、 CLAUDE.md を開かずに README から入る agent のための本節の写し。 本節を変えたら同じ commit で 2 つの README も直す。

## リポジトリ情報
- パス: `<base>/claude-config/`
- ブランチ: `main`
- リモート: `odakin/claude-config` (public, GitHub)

## 構造
```
claude-config/
├── AGENTS.md                # Codex が自動発見する薄い project 入口 → CLAUDE.md / SESSION.md
├── CLAUDE.md               # このファイル（リポ固有の指示書）
├── SESSION.md              # 直近の作業の索引 + Open items（目安 ~80 行、本文は SESSION-archive.md）
├── SESSION-archive.md      # SESSION.md から移した entry 本文（grep 専用、2026-09-11 まで）
├── DESIGN.md               # 設計判断とその理由（live な判断のみ、冒頭 TOC + slug anchor + DESIGN.index.yaml）
├── DESIGN-archive.md       # DESIGN.md から分離した完了・超越済みの dated entry（grep 専用、2026-07-10 分離）
├── CONVENTIONS.md          # 全リポ共通規約（正本）
├── README.md               # プロジェクト説明（English）
├── README.ja.md            # プロジェクト説明（日本語）
├── setup.sh                # セットアップスクリプト
├── JHEP.bst                # 物理論文用 BibTeX style (setup.sh が texmf-local に install)
<!-- agent-free:begin id=auto-tree-conventions -->
<!-- AUTO-TREE:conventions BEGIN (generate-tree.py --write が生成 — 手編集禁止、 同期検査 = --check、 源 = conventions/*.md 冒頭の doc-meta。 表示 = when 〔trigger〕 のみ、 詳細 summary は conventions/README.md 側 = 2026-09-01 auto-load 税 縮退) -->
├── conventions/          # ドメイン固有規約 (各行の説明 = doc-meta の when 〔いつ読むか〕。 用事から引く短い索引 = conventions/INDEX.md、 詳細 summary + カテゴリ index = conventions/README.md)
│   ├── academic-program-verification.md    # 研究者向けの割引・無償プログラム (AI ベンダーの academic plan 等) に申請するとき + 所属確認フォームの「研究室ページ」「機関メール」 欄を埋めるとき + 審査で即時不合格になったとき + 手動審査で不承認になり問い合わせるとき (#after-decline)
│   ├── actor-attribution.md                # 共同作業の成果物・記録・発言を特定の人物に帰属して報告・記録・文面化する前 (= commit author / 最終編集者 / メール送信者 / 議事メモの書き手 等の「運搬者」欄を見た瞬間) + 対外文書で第三者を名指しして誤り・訂正・批判・優先権を主張する文を書く瞬間 (= claim-target 軸) + 記録に「決定」「方針」「担当」 と書く瞬間 (= 決定の状態の軸、 #decision-state-at-record-time) + owner の名義で出す文面に予定・約束を書く瞬間 (#plan-not-owner-promise) + owner に出す問いの推す答えを書く前と、 外へ送る直前 (= 前の決定・額・約束を引いて並べる、 #prior-record-before-recommending) + 前の決定・規則に従う・前例どおりで閉じる瞬間と、 決定が文案・検査とぶつかった瞬間 (= その理由が今も成り立つか、 #premise-before-rank) + 「各位」 宛・ML 宛の総括文書 (依頼・要領・時間割) の役割と時刻を、 本人の段取りとして記録・予定・返事に書く前 (#role-generic-notice) + owner や協力者が口頭・chat で伝えた第三者の発言・可否・運用を、 記録や対外文書に使う瞬間 (= 出所の軸、 #relayed-third-party-statement)
│   ├── agent-rule-ownership.md             # agent が規則・禁止・必須手順を適用外と判断する前、規則や検査の配線・例外を変更する前、規則との衝突を理由に別経路を選ぶ前、本人の求めを断る前と作業を本人に戻す前 (#refusal-not-in-owner-rules / #check-the-rule-fits-before-refusing)
│   ├── android-chromium-remote-debug.md    # Android 実機の Brave/Chrome を remote debug (WiFi ADB + CDP) するとき
│   ├── ask-user-question.md                # AskUserQuestion (選択肢 UI) の使用可否・使い所を判断するとき
│   ├── audio-transcription.md              # 会議・インタビュー・収録の録音を機械 (whisper 等) で文字起こしして、その結果を引用・記録に使うとき + 転写した語が聞き取れない・機械が割れるとき + 長い録音を配信・共有用に分割するとき + 長い録音の転写で同じ 1 文が延々と続く区間が出たとき (#loop-runs-in-speech) + 会議ツールの文字起こしが化けた区間だけを起こし直すとき (#retranscribe-windows)
│   ├── batch-text-edits.md                 # 同一 file に 3 箇所以上の text 置換をまとめて当てるとき (= Edit tool を N 回叩く代わりに script で一括適用するとき) + 編集 tool で source に `\uXXXX` の escape を書くとき (#tool-arg-unicode-escape) + TeX の数式に macro を正規表現で一括挿入するとき (#regex-into-label-keys) + 新しい file を Write で作るとき (#write-overwrites-unread-file) + 役・用語の名を何本もの repo で一括で言い直すとき (#display-rename-keeps-match-keys)
│   ├── beamer-slides.md                    # Beamer/metropolis または編集可能な PPTX / Keynote で研究スライドを作る・直すとき + 既存デッキの「同じ感じ」を引き継ぐとき + 「最新のデザインでかっこよく」 と頼まれたとき (#design-from-principles) + 原則から組んだデッキの組版と言葉の罠 (#principled-deck-pitfalls) + 議論や講演で使っている最中のデッキを直して差し替えるとき (#replace-deck-in-use) + 本人が Keynote で直している既存の .key の何枚もの頁に同じ印を足すとき (#keynote-mark-existing-key)
│   ├── book-purchase-lookup.md             # 図書館に本の購入を頼む前 (書誌を揃える・その館に所蔵が無いか・新刊で買えるか・いくらか) + 共有された本のリストや著者の著作一覧から購入候補を作るとき + 「この著者の本を全部」「この分野の定番を全部」 と頼まれたとき + 申込メールを候補リストから起こすとき
│   ├── calendar-conflict-detection.md      # 予定の重なり (ダブルブッキング) を機械で先に警告する仕組みを作る・直すとき + カレンダーに入っていない予定 (授業の時間割・当番表・定例の枠表) を重なりの判定に入れるとき + 重なりの前日・数日前の通知の出し方を決めるとき + 重なりの誤検出が多いとき + 人に日程の候補を出す前に空きを見るとき (#proposing-candidate-dates) + 予定の題に人のための注記 (持ち物など) を書く運用を始めるとき (#annotated-titles)
│   ├── campussquare.md                     # 大学の教務システム CampusSquare for WEB (シラバス・履修者名簿・成績登録) を読む・扱うとき + 名簿 CSV を科目別に分けるとき + 成績を CSV で一括登録するとき + 内蔵 browser でログイン画面が出て「読めない」 と言いそうになったとき + 配られた授業計画表の xlsx で自分の登録 (開講期・曜時) を照合するとき (#plan-table-xlsx) + ダウンロードセンターの配布資料 (会議資料・手引き・様式) を一覧・取得・展開するとき (#download-center) + 掲示板 (お知らせ) を読むとき・案内された「お知らせ」 の資料が見つからないとき (#bulletin-board) + 自分の授業の実施教室・コマを確かめるとき (#teacher-schedule)
│   ├── chalkboard-close-up-merge.md        # 板書写真 PDF に close-up annotation を統合するとき + 板書を直した後に、 直した所だけを寄りで撮り直した写真があるとき (#corrected-close-up)
│   ├── chalkboard-photo-archive.md         # 授業の板書をスマホで撮った写真を、 授業ごとの PDF にまとめて置き場所に保管し受講者に見せる仕組みを作る・回すとき + 板書 PDF の「第何回」 がずれた・上書きしてしまったとき
│   ├── chat-math-rendering.md              # チャットの返事に数式を書くとき (読ませる数式・コピペ用の LaTeX の両方) + 人に見せる Markdown の file に数式を書くとき + 返事や file の数式が生の TeX のまま表示されたとき + 数式の書き方の規則を CLAUDE.md や template に置くとき
│   ├── claude-ai-routines.md               # claude.ai routines (RemoteTrigger / cloud cron) を作成・管理するとき
│   ├── claude-app-bundle-reading.md        # Claude desktop app (Code タブ等) の画面の挙動・文言の原因を、 docs や推測でなく app 本体で確かめたいとき + hook や規約が desktop の挙動を前提にする前 + Claude Code 本体 (埋込 engine) の挙動 (hook の matcher の当て方・tool の旧名の表など) を確かめるとき + 読んだ結論を user の画面で裏付ける実験を頼むとき + 返事や md がアプリでどう描かれるか (数式が組まれるか・何が生のまま出るか) を、 画面を見ずに何百件も確かめるとき (#render-with-app-components)
│   ├── claude-app-cwd-pin.md               # Claude.app の folder picker 起点固定 (launchd) を設定・解除するとき
│   ├── claude-code-permissions.md          # Claude Code の permission prompt 削減・deny/ask/allow 設計を触るとき + tool call が拒否されて原因 (rule / hook / classifier) を切り分けるとき (#hook-masks-deny) + classifier に止められた操作を user に chat で承認してもらうとき・承認したのにまた止まったとき (#chat-approval-reaches-classifier) + 本人の口座番号などを、 本人が印刷して出す様式に印字するとき (#own-numbers-in-local-forms) + git の commit / push を別の dir から打つとき・allow に入れたのに止められたとき (#cd-with-git-goes-to-classifier) + worktree に入った session で Bash の command が拒否されたとき (#worktree-session-refuses-complex-command) + 確認 (ask) を返す hook・rule を足す・直すとき・本人が「中身も分からず押すだけ」 と言ったとき (#ask-only-owner-judgeable) + MCP の tool を止める hook に、 Claude が承知して通す口を持たせるとき (#ack-outside-tool-input) + Bash の呼び出しが `denied by plugin cc-plugin-privacy` で止まったとき (#privacy-plugin-refusal)
│   ├── clipboard-cleaner.md                # PDF コピー由来の段落内改行・RTF 書式をクリップボードで整形したいとき
│   ├── closing-sweep.md                    # session の終わりに、 その session (と委ねた agent・子 session・別 session) で得た知見・手順・使い捨ての script を正本へ上げ、 正本と参照・SESSION・TODO を整えて commit するとき (= 締めの sweep・仕上げ) + 締めの sweep を個人層の skill や定型の指示にするとき
│   ├── codex-desktop-triage.md             # ChatGPT app (Codex desktop) の task が 401 / auth error で止まったとき + 「Incorrect API key provided: sk-svcacct…」 が出たとき + Codex の hook が走らない・監査が untrusted と言うとき + app の更新で Codex の binary の path が変わったとき + 承認 CLI が「本人の発言が無い」 と言うとき + task の結果の要約が見当たらず最後の message が完了 gate への返事のとき + ChatGPT desktop の不具合を公式フィードバックへ送るとき + script や別の session から起こした Codex の仕事がアプリの一覧に出ないとき (#thread-not-in-app) + sandbox の中の git が `.git` に書けないとき (#sandbox-git-dir-readonly) + 承認を出さない Codex の worker が作業場所の外の dir に書けずに止まったとき (#writable-root-relaunch) + Codex の worker の sandbox の中から別の Codex の thread (封じた判定役など) を起こせないとき (#launch-from-inside-sandbox) + 端末で `codex` が command not found のとき (#cli-on-path) + 承認を出さない thread で `git fetch` だけが SSH の接続で落ちるとき (#fetch-vs-ls-remote) + Codex のアプリの画面に何が出たか・出なかったかを確かめるとき (#check-on-screen)
│   ├── cold-eyes-isolation.md              # cold-eyes / 盲検 review を別 session に投げる前 / referee 版の原稿を用意する時 / review 結果の独立性を判定する時 / 成果物の一部を見せない窓がある仕事で、 表や README を作る時
│   ├── collaborators.md                    # 共同研究者 DB (collaborators.yaml) を作成・更新するとき
│   ├── concise-output.md                   # user への応答・報告・deliverable (README / 案内 doc / PDF) を書くとき常時 + **user 自身に操作してもらう手順を書くとき** (= #user-facing-steps) + **user に判断や確認を頼む質問を書くとき** (= #decision-questions) + **user の名で出す返信・返答書の起草を頼まれたとき** (= #policy-before-draft → policy-before-implementation.md)
│   ├── conference-candidate-search.md      # 「次はどの会議で話すか」 を決めるために候補を洗い出すとき + 旅費の補助・出張の承認の〆切が先に来ていて、 まだ日程の出ていない会議に出せるかを判断するとき + 候補を比べた結果を次の年のために残すとき
│   ├── confidential-repo-boundary.md       # 機密を持つ repo と remote を持つ repo の境界を機械で守るとき — 暗号化を入れる前 (#2) / file 名に識別子が出ていると気づいたとき (#1) / 人 (学生・応募者など) を指す path・台帳の id・commit message を付けるとき (#role-words-in-names) / 履歴から個人情報を消すとき (#history-scrub-identity-from-all-versions) / 別 process への通知に要約を書こうとしたとき (#3) / 流出検査を設計するとき (#4) / 暗号化した台帳の文や、 台帳から作った一覧の行を平文に写す commit を止める門を作る・較正するとき (#ledger-and-listing-copy-gate) / fail-open な gate を足したとき (#5) / 公開 repo に未公開文書の文が入らない gate を設計・調整するとき (#unpublished-text-public-gate) / 公開 repo の tree 棚卸しの finding を決着させるとき (#tree-finding-resolution) / 公開 repo の gate の検出語や判定を変えたとき (#gate-change-replays-unattended-writers) / 較正・再現で読んだ非公開の値を公開 repo の例・selftest に書くとき (#session-carryover-gate) / 触れない dir の中身を機械で処理する必要が出たとき (#work-on-a-copy-not-by-lowering-the-gate) / AI に値を見せずに名簿・成績などの実データを手元の script で集計する道具を書くとき (#counts-only-analysis)
│   ├── consumer-review-posting.md          # 宿・店・サービスの口コミ (レビュー) を本人の代わりに起草して投稿先を選ぶとき + 「予約サイトに書けない」 と分かった時 + 写真のキャプションや投稿後のアンケートを埋める時
│   ├── data-pipeline-automation.md         # 下流自動化 (build / mirror / template render) を伴うデータ管理をするとき + 別の道具が書く写し (cache) を読む見張りを作る・直すとき (#reader-path-vs-writer) + 止まっていた見張りが何を見逃したかを数えるとき (#count-what-broken-watch-missed)
│   ├── debugging-discipline.md             # bug fix を提案する前・audit verdict を出す前 (検証規律) + CI が red のとき (= red streak の起点と原因 commit を探す・手元で Linux CI を再現する、 §17。 赤が長く続いていて原因が 1 つと限らないとき = #red-hides-new-reds、 回が cancelled で終わる・job が時間の上限に近いとき = #job-time-limit) + 検査や試験を足して「CI はこれを回さない」 と判断する前 (= #ci-runs-it-check-the-entry) + 外部 GUI app / daemon / browser の復旧で start・open・restart・retry を提案または実行する前 (= #recovery-state-dispatch) + 直しの前後の CPU・速さを比べて効果を示すとき (= #side-by-side-before-after) + 「時間がかかりすぎた」 の原因を調べるとき (= #delay-rca-critical-path) + 他の app が開いている SQLite (WAL) を読む道具を書く・直すとき、 読み取り専用で `unable to open database file` が出たとき (= #reading-live-app-sqlite) + agent が古い・間違った手順で動いたので案内の文書を直すとき (= #fix-what-the-agent-read) + agent が禁じたことをする・頼んでいないことをする原因の文を突き止めるとき (= #which-injected-text)
│   ├── delegated-work-packages.md          # 数か月の解析・調査を、 共同研究者・学生とその AI に実行してもらう形に分けて頼むとき + 「やっておいて」 が「できました」 で返ってきて、 中身を検算できない状態を避けたいとき
│   ├── dirac-conventions.md                # Dirac 行列・計量の規約を教科書 (Peskin–Schroeder / Srednicki / Weinberg) の間で読み替えるとき + 規約の違う文献から式を写すとき + 自分の project が「どの教科書の行を使うか」 を repo の記号の規約に宣言するとき + 共同研究者と「我々の (−,+,+,+) は Srednicki か Weinberg か」 を確かめるとき
│   ├── discord-bot.md                      # Discord Bot を運用・実装するとき + 第三者の bot・連携 service が侵害されたと報じられ、 自分の server・bot への影響を確かめるとき (#third-party-bot-breach-triage) + bot が 403 Missing Access で channel に入れないとき・招待リンクで bot を入れようとしたとき (#missing-access-triage) + 外の新着を定期 job で channel に中継するとき (#channel-as-ledger) + 人が保つ出どころ (担当表・予定表・世話役のメール) から bot が定期の案内を出すとき (#scheduled-reminder-from-sources) + bot に人へ DM を送らせる前・bot の持ち主にもやりとりを見せたいとき (#owner-visible-bot-conversation) + Discord に投稿・送信する前 (= 送る全文を本人に見えた返事に出してから、 #send-text-shown-before-send)
│   ├── downloaded-file-scan.md             # ネットから落とした file (browser で取得した PDF・zip・Office・script、 メールの添付、 curl / wget の取得物) を repo や作業 dir に取り込む前・開く前 + 取り込んだ file の来歴に安全検査の 1 行を書くとき + 「ウイルスチェックして」 と頼まれたとき + 取り込みを止める hook (downloaded-file-import-guard) に止められたとき + ClamAV を入れるか決めるとき
│   ├── dropbox-api-access.md               # Dropbox をプログラムから操作したいとき (共有リンク発行・metadata・upload) + 共同編集者から「Dropbox の容量がいっぱい」 と言われ、 自分の共有フォルダが相手の容量をどれだけ使っているかを量るとき + 共有フォルダに大きいデータを足す前 (#shared-folder-quota) + 共有フォルダの重い中身を自分だけのフォルダへ移すとき・容量のいっぱいな相手から大きい file を受け取るとき (#split-shared-folder-keep-paths) + フォルダ・file に共有リンクが付いていないかを確かめるとき (#list-links-check)
│   ├── dropbox-placeholder-diagnosis.md    # Dropbox 配下の file が 0 byte に見えたとき + 読むのに時間がかかる・`ls -lO` に `dataless` と出るとき (#file-provider-dataless) + Dropbox の多数の file を script で読む前
│   ├── dropbox-refs.md                     # 共同 PDF を Dropbox に置いてリポから symlink 参照するとき + 論文が引く文献の写しの所在を repo に持たせるとき (#per-reference-copy-table) + 共有フォルダの写しが記録した sha256 と合わないとき (#annotated-copy-hash)
│   ├── edit-intent-record.md               # 決めた直しの一覧どおりに、 AI に原稿・ノートを書き直させる依頼を書くとき (どこをなぜ変えたかを後で追えるように) + 自分 (AI) がその書き直しを commit する前 + 書き直しの差分を著者が採るか決めるとき
│   ├── email-surface-pattern.md            # 重要送信者・ML topic の見落とし防止 surface を設計するとき + 結果・通知・返事を待つ項目を台帳に立てるとき + 送り手を丸ごと雑音にする前 + 決着済み案件に自動督促が来続けるとき + 会員サービスからの情報流出のお詫びが網から落ちたとき (#vendor-breach-notice-class) + 止まっている待ちの項目を棚卸しするとき (#waiting-item-answer-elsewhere) + 当番が年ごとに替わる会の案内 (出欠のフォーム) を最初の便で拾う網を作るとき (#recurring-event-invitation)
│   ├── erad-submission.md                  # e-Rad 経由で研究費 (JST・科研費・財団等) に応募するとき
│   ├── exam-grading-return.md              # 紙で実施した小テスト・試験の解答用紙を写真から採点して返すとき + 部分点の決まり (答えだけ・途中の誤り・誤りの引き継ぎ) を決める・直すとき + 解答用紙の写真に赤で点と直し方を書き込むとき + 一人ずつ点と添付が違う返却メールを送るとき + クラス全体に平均・中央値・標準偏差を知らせるとき + 返却の後に解説つきの解答を作って配るとき (#explained-solutions)
│   ├── expensive-intermediate-artifacts.md # 5 分以上かかる生成物の出力先を決めるとき + snapshot artifact を命名するとき
│   ├── flight-search.md                    # 航空券の候補を調べて比べる表を作るとき (内蔵 Browser pane で比較サイト・航空会社サイトを読む) + 出張の申請書に日付・経由地を書く前 + 旅費補助に予約確認を添える段取りを組むとき + 経由地・上空の危険を外務省・EASA・航空会社の運休で読むとき (#route-risk-official-sources) + 買った便の時刻を予定表・文面・申請書に写す前 (#schedule-change-after-booking) + 出張先の現地の実用情報 (入国・気候・電源・通貨・通信・治安・水と食べ物・海外旅行保険) を公的な出典で調べて 1 枚の表にするとき (#destination-practical-info) + 出発の当日に空港でやることを並べるとき (#airport-day-list)
│   ├── form-case-pipeline.md               # 同じ様式 (申請書・請求書・届) を人や回ごとに何度も出す作業を仕組みにするとき + 提出した書類を新しい書類の base にしてしまう / 提出済みの file を黙って上書きする事故を止めたいとき + 同じ規則が手順書・案件メモ・README に書き写されて食い違うのを止めたいとき + 様式の一部の頁だけを作り直したいとき + 配布元の様式 (雛形) が差し替わったとき (#template-revision-diff)
│   ├── garoon.md                           # Cybozu Garoon (サイボウズ Garoon) の掲示板・ファイル管理・ポータルを読む/探すとき + ワークフローを再利用・作成・申請するとき + 申請した後の承認・差し戻し・コメントを script で確かめるとき (#garoon-workflow-status-read) + login 切れで読めないとき / SSO 保護サイトの login 切れからの復帰を組むとき (#garoon-session-recovery)
│   ├── github-security-automation.md       # repo の Dependabot/CodeQL/Semgrep baseline や Dependabot PR を扱うとき + private repo の workflow が一斉に数秒で red になったとき / private に検査の workflow を置くとき (#private-actions-minutes) + Dependabot の PR と人の PR を毎日の定期の仕事で片づける仕組みを作る・直すとき (#daily-pr-routine)
│   ├── giving-talks.md                     # 講演・セミナー・発表の準備をするとき + 発表のデッキを仕上げる前 (= 終幕の直前に「まとめ」 の頁があるか、 #summary-slide)
│   ├── giving-talks.ja.md                  # giving-talks.md の日本語版
│   ├── gmail-mcp-multiaccount.md           # 複数 Gmail アカウントを Claude Code の MCP として繋ぎたいとき + N 個目のアカウントを追加するとき
│   ├── gmail-sending.md                    # Gmail でメールを送信する経路・MIME 実装を選ぶとき
│   ├── google-api-direct-access.md         # Google API を Python から直接叩く setup をするとき + ML (Google Groups) 宛に送る前に、 購読者一覧を読めない ML に入っていない人を見分けるとき (#group-membership-without-owner) + Calendar の予定を読んで日付・時刻を出す・日ごとに数える道具を書くとき (#calendar-read-timezone-and-span) + 消した Calendar の予定をゴミ箱から戻すとき (#calendar-restore-deleted-event) + Drive の file・folder の「リンクを知っている全員」 の共有を引っ込める・消えたかを確かめるとき (#drive-unshare)
│   ├── google-classroom-api.md             # Google Classroom をプログラムから操作するとき (クラスの作成・名簿からの招待・お知らせや課題の投稿・提出の読み取り) + 学期はじめにクラスを用意するとき + API で作った課題の設定が画面で変えられないと気づいたとき
│   ├── google-forms-automation.md          # Google Forms の自動化・prefill・回答提出を扱うとき + フォームに答える・フォームの中から様式を取る依頼が届いたとき、 「ログインの内側なので読めない」 と書く前 (#read-before-saying-login)
│   ├── google-url.md                       # Google サービスの URL をチャットや文書に書くとき
│   ├── hanko-digitization.md               # 押印 (ハンコ) のスマホ写真から書類合成用の透過 PNG (シャープな輪郭 + 自然なかすれ + 写真由来の色 + 複数バリアント) を作るとき + 印影・ロゴ等の小さいラスタ素材を高解像度化したいのに補間拡大がボケるとき
│   ├── hook-authoring.md                   # Claude Code hook を作成・配信・debug するとき + bash script / `.test.sh` を書くとき + app や tool の挙動を当てる hook を書くとき (#imitate-target-predicate) + 事後の block の手前に事前の知らせを置くとき (#counter-notice-at-injection) + hook を消す・event から外すとき (#additive-wiring-needs-retirement) + git commit が「hook ... died of signal 9」 で止まったとき (#killed-hook-stub) + 返事に書くべき行を Stop で確かめる hook を書くとき (#stop-hook-addendum-not-reemission) + 並列の session の hook が同じ state file を読み書きするとき (#shared-state-file-merge) + command の option を当てる hook を書くとき (#command-flag-normalization) + command が file を読むかを当てる hook を書くとき (#command-reads-file-tokenize) + SessionStart の一覧が大きくなったとき・予算と警報を置くとき (#digest-size-budget) + git の履歴の fixture を作る test を書くとき (#git-fixture-pinned-dates) + 並列の commit の race (HEAD が動く窓) を test で再現するとき (#git-race-fixture-via-hooks) + Stop hook が会話記録から「今の turn」 を探すとき (#transcript-user-message-shape) + 会話記録から本人の発言と別 session の message を見分けるとき (#transcript-human-vs-peer-message) + 層1 に新しい hook を足す・hook の説明の 1 行目を直す変更の承認を取るとき (#new-hook-protected-bundle) + hook の matcher を書く・直すとき・tool が改名されたとき (#matcher-regex-partial-match) + model が書いた script を起動の前に空回しする hook を書くとき (#dry-run-model-authored-script) + Stop hook の block を繰り返させない仕組みを書くとき・他の hook の差し戻しの後の返事を判定するとき (#stop-hook-active-other-hooks) + 人の発言から判定を外す条件を引く hook を書くとき (#exemption-not-inherited-by-event-turns) + Stop hook に「この turn は見ない」 を足すとき (#exempt-state-keeps-the-duty) + 会話記録から「済んだ」 を決める道具を書くとき (#decide-by-traces-not-words) + 会話記録の末尾だけを読む hook を書くとき (#tail-window-holds-what) + 会話記録の tool の出力で「した」 を判定する hook を書くとき・過去の turn を hook に再生して確かめるとき (#output-signal-suppressed) + hook・検査が動いている process を `ps` で数えるとき (#ps-process-anchor) + 「止めた後に本人が話せば通す」 関門を書くとき (#consent-before-first-stop) + hook の手前で python を起こすかを shell の照合で絞るとき (#prefilter-superset-of-predicate) + 操作を止める hook の文に解き方を書くとき (#unblock-message-from-tested-ways) + 会話記録から tool call・停止の理由を数える道具を書くとき (#transcript-assistant-rewrites) + 道具が別の道具を呼ぶ試験を書くとき・呼ばれる側に止めや必須の引数を足すとき (#stub-hides-contract-change) + 表示と記録の両方を持つ道具の失敗の終了値を決めるとき (#fail-open-surface-only) + 所見ありを終了値 1 で返す検査を別の道具から呼ぶとき (#findings-exit-collides-with-traceback) + 書いた直後に直す候補を見せる hook を書くとき・促しの hook が効くかを配線の前に試すとき (#post-write-nudge)
│   ├── identity-in-config.md               # config file に ID/PII (Discord ID 等) を置く設計をするとき + 人の業績一覧 (INSPIRE の著者ページ・検索) へリンクするとき・著者 ID で論文を機械で拾うとき (#split-and-polluted-author-records) + 人の業績一覧を ORCID の出力で受け取って書類に添えるとき (#orcid-export-polluted)
│   ├── indico-abstract-submission.md       # Indico (CERN 等) の会議に abstract 投稿・参加登録・支払いを進めるとき、会議の実績やアカウント重複を確認するとき + 自分の講演・座長の枠の日時を時間割で確かめるとき・運営から時間割の更新の便が来たとき (#timetable-json-export) + 講演の資料 (スライドの PDF) を Indico に載せるとき・login できずに載せられないとき (#upload-slides)
│   ├── inline-svg-illustration.md          # サイトのロゴ・アイコン・挿絵を SVG のコードで描くとき + 同じ SVG を 1 ページに何枚も埋め込むとき + 「それっぽく見えない」「美味しそうに見えない」と言われたとき
│   ├── install-failures.md                 # brew install を試行する前後 + source build 陥落時
│   ├── japanese-email-honorifics.md        # 日本語メールで敬称 (様 / 皆様 / さん) を書くとき + 相手の文面を引用・要約して「ご/お」付き名詞を自分の文に持ち込むとき
│   ├── jma-obsdl-download.md               # 気象庁の過去観測データ (時別値・日別値等) をスクリプトで一括取得したいとき
│   ├── jps-talk-submission.md              # 日本物理学会 (JPS) 年次大会の一般講演を申し込むとき + 参加票メールを受けた / 会期前に参加票・領収書を刷るとき + 参加費を所属機関で精算するとき (領収書の宛名)
│   ├── kakenhi-proposal.md                 # 科研費の研究計画調書 (基盤・挑戦的研究・若手等) を書く/直す/Web 入力するとき + 当年の様式 docx を入手した直後 (= 起草前に scripts/kakenhi-preflight.py で埋め込み指示を吸い出すとき) + 機関事務から差し戻しを受けたとき + 複数種目を同時期に出すとき
│   ├── keynote-slide-structure.md          # Keynote のスライドを組む・直すとき、 白い台紙と図や囲みの四角と字を 1 つのグループにするとき + 式の絵を本文の文と一緒に動く形 (行内) に入れるとき + 既にある .key の、 図や式がばらばらに浮いている頁を探して直すとき + PowerPoint の file から Keynote の頁を組んで本人の書類に入れるとき + .key の中身を書き換える道具 (keynote-structure.py) を使う・直す・Keynote の新しい版で試すとき (#tested-versions) + 直す前と後の書類で、 文と書式が変わっていないかを全部比べるとき (#rebuild-from-current) + 字の形と位置を変えずにテーマ (背景) だけを替えるとき (#retheme) + Keynote の AppleScript で何ができて何ができないかを知りたいとき (#applescript-limits)
│   ├── latex.md                            # LaTeX を含むリポで作業するとき + revtex で 1 頁の文書 (正誤表など) を組むとき (#revtex-short-document) + TeXShop がどの PDF を表示しているかを script や hook で見分けるとき (#texshop-shown-pdf-lsof) + 組んだ PDF で列挙や段落が何行に収まったかを確かめるとき (#rendered-line-count) + 図を足す・大きくした原稿を組んだ後に、 頁からはみ出す図が無いかを確かめるとき (#float-too-large) + 表の caption を表の上と下のどちらに置くか決めるとき (#table-caption-position) + 選んだ見出しの番号にだけ印 (飛ばしてよい節など) を付けるとき (#mark-after-heading-number) + 原稿の型 (class)・engine を替える、 cleveref を外すときに、 本文が変わっていないかを確かめるとき (#class-conversion-body-check) + 英文だけを直した候補 (今 → 案 の組を当てた写し) の PDF を確かめるとき (#prose-pass-pdf-word-diff) + TeXShop で保存した原稿の JIS の外の文字が `\UTF{…}` の形に書き換わったとき (#texshop-ptex-utf-output) + 数式の書体 (math alphabet) を替える候補を作って見せるとき (#typeface-candidate) + pdfLaTeX で組んでいた文書を LuaLaTeX に移すとき (#from-pdflatex) + 本文の幅に入らない式 (大きな行列) を横置きの頁にして送るとき・背の高い式の前の頁が白く残るとき (#landscape-display-page) + 書き下した式を TeX に写した後に照合するとき (#typeset-formula-readback) + 表の文や列を変えた原稿の差分 (latexdiff) を作るとき (#latexdiff-tables-side-by-side) + 刷って手で書き込む版の行間を広げるとき (#writein-double-spacing) + ルビ付きの長い語を区切りの所でだけ行で割り、 行の中では区切りの無いときと同じ見た目にしたいとき (#luatexja-ruby-breakable-unified) + ある repo の原稿とノート (md も) を同期フォルダで読めるようにするとき (#phone-sync-add-repo) + 原稿の付録や節を別の原稿へ移す前・移すかを決める材料の表を作るとき (#companion-paper-split) + TeX で書いたノートの、 GitHub で式まで読める md の写しを作るとき (#tex-source-md-copy)
│   ├── launchd-cloudstorage-tcc.md         # launchd agent が ~/Library/CloudStorage/ 配下を読む script を書く前
│   ├── leaked-password-triage.md           # 使っているサービスから会員情報の流出 (やその疑い) を知らされたとき (パスワードが含まれるか・自分の分が含まれるかが未確定でも) + 同じメールアドレスとパスワードの組を使い回した先を探すとき + パスワードを保存するアプリ (Apple の「パスワード」 など) で「漏洩の危険」 の勧告が大量に出たとき + user にサイトでのパスワード変更を順に頼むとき
│   ├── machine-route-first.md              # 外部 service / アプリを操作・データ取得する経路を選ぶとき (画面 drive を検討し始めた瞬間) + browser の cookie を再利用する script が login 切れで止まる・本人が毎回ログインに呼ばれるとき / ログインの切れを予告・監視しようとしたとき (#sso-session-recovery) + ログインの内側の配布物 (規則・通知・マニュアル) を読んで記録や文面に写すとき (#keep-fetched-originals) + 月送り・ページ送りが画面の widget だけの一覧を script で読むとき (#page-widget-walk) + 事務・委員会が色 (赤い欄 = 未提出 など) で状態を示す共有の表を自分の状態の正本として読むとき (#color-coded-shared-sheet)
│   ├── macos-app-crash-triage.md           # macOS で「(アプリ) が予期しない理由で終了しました」 が出たとき + 同じアプリが繰り返し落ちるとき + crash の原因を「ベンダーの不具合」「自動化のせい」 と言う前
│   ├── macos-calendar-write.md             # macOS Calendar.app 上の iCloud (または CalDAV / local) 所有 calendar に AppleScript / osascript で event を書き込もうとする前 + Google Calendar API から見て read-only (webcal 購読) な calendar に write する経路を探しているとき + API で Google Calendar に書いた予定が Mac の Calendar.app に出ない時 (#google-to-calendar-app-sync-check) + 予定にゲスト (参加者) を足す・繰り返し予定を消す時 (#eventkit-add-attendees / #applescript-recurring-delete) + Android (DAVx5) で作った予定が Mac で消えない・Mac にだけ出ない時 (#android-davx5-organizer-invitation) + 繰り返し予定の 1 回だけをずらす・飛ばす時 / 重なった繰り返しの写しを消す時 (#recurring-one-occurrence) + 予定表を横断して同じ予定 (二重) を探す・まとめる時、 予定がいつ予定表を移ったかを調べる時 (#cross-calendar-duplicate-sweep) + EventKit で通知を足す・直す時 (#eventkit-jxa-alarms)
│   ├── macos-claude-app-context-window.md  # Claude for Mac (desktop / Code タブ) の窓が 1M のはずなのに 40万付近で圧縮される・「コンテキスト」 の欄の上限が 40万と出るとき + 欄で 1M にしたのに勝手に「自動 (40万)」 に戻るとき + model の選択肢に [1m] の行が無いのを見て「1M の版に変えられない」 と判断する前 + すべての窓・worker・subagent を 1M で動かす設定を組む前
│   ├── macos-claude-app-notifications.md   # Claude for Mac (desktop / Code タブ) の通知音が鳴らない・通知が来ないとき + macOS の通知が全般に鳴らない原因を調べるとき + 集中モード (おやすみモード) の設定画面を user に案内する前
│   ├── macos-claude-app-pty-leak.md        # macOS で forkpty: Device not configured が出たとき
│   ├── macos-claude-app-thinking-display.md # Claude for Mac (desktop / Code タブ) で思考 (thinking) の要約が画面に出ない・「考え中」 / 「思考」 の表示が見つからないとき + 思考の表示を既定にしたいとき + settings.json の showThinkingSummaries が desktop で効くか判断する前
│   ├── macos-claude-code-tcc-recurring-prompt.md # Claude Code の App Management TCC dialog が繰り返し出るとき + 版番号 (2.1.NNN) だけのポップアップ・process 名を見たとき + CLI の版が上がるたびにデスクトップ・書類・ダウンロード・cloud storage の許可を聞き直される・無人の run が許可待ちで止まるとき (#stable-cli-path) + 自作 CLI の TCC 許可ダイアログが「許可」 を押しても出直すとき (#half-signed-universal-binary)
│   ├── macos-clickable-notifications.md    # script や定期ジョブから macOS 通知を出す前 + 出している通知をクリックしても何も起きない / 関係ないアプリが開くと気づいたとき + 通知を出すアプリを作り直す前 + 複数の source から集めた finding の 1 行を通知本文に選ぶとき + 通知を押したら頁は開くのに、その通知の中身が頁に無いとき / 通知を出す source を新しく足すとき (#click-target-contains-the-notification)
│   ├── macos-cpu-arch.md                   # 新しい Mac を立ち上げるとき + Intel Mac から Apple Silicon Mac へ移行アシスタントで移した直後 + dotfile・script・launchd plist に Homebrew の path や arch を書く前 + `Bad CPU type in executable` / `EBADARCH` / launchd の exit 126 を見たとき + 「どの機械で定期ジョブを回すか」 を arch で決めようとしたとき
│   ├── macos-exec-policy-kill.md           # script や git hook の実行が SIGKILL で止まるとき (exit 137 / "Killed: 9" / git の "hook ... died of signal 9"。 しばらく走ってから止まったならメモリ不足の jetsam を先に = #jetsam-not-exec-policy) + 同じ中身の script が場所によって kill されたりされなかったりするとき + syspolicyd が重い・メモリが膨らんでいるとき + 別のアプリの起動失敗が大量に続いた後に手元の script が動かなくなったとき + 時間の制限のある試験が、 作りたての偽の command でたまに落ちるとき (#first-run-scan)
│   ├── macos-filevault.md                  # FileVault を入れるか決めるとき + 有効か無効かを判断するとき + 復旧キーの置き場を決めるとき + 復旧キーを画面から書き取ったとき + 無人 routine を走らせる機を選ぶとき + 機密の入った Mac を人に渡す・処分する前 (#erase-before-handover)
│   ├── macos-gui-app-automation.md         # macOS の GUI app (Office / Pages / Keynote / Preview 等) を osascript・AppleScript・JXA で駆動する script を書く・直すとき + app を quit / kill / 再起動しようとした瞬間 + 自動化のたびに app が前面に出る・user の文書が閉じられたと言われたとき + 本人が使っている browser に script から tab を開かせる・閉じるとき (#chromium-tab-scripting) + 自動化が止まった原因が app の dialog かを script から確かめるとき (#dialog-presence-probe) + script で動かせない項目を本人に Finder で操作してもらうとき (#hand-off-selected-item) + この Mac で特定の app を自動で起動させない・起動の経路が無いことを確かめるとき (#autostart-route-inventory) + 書類をまたぐ命令 (Keynote の slide を別の書類へ duplicate など) を書く前・script の途中で使えた参照が -1728 を返したとき (#cross-document-command-crash) + `tell application` の中で変数に値を入れる行が「設定できません」 (-10003 / -10006) で止まったとき (#script-variable-names-vs-app-dictionary)
│   ├── macos-hdmi-external-display.md      # macOS で HDMI / USB-C 経由の外部ディスプレイ・テレビ・プロジェクター・会場 AV 設備を接続したのに画面が出ないとき + 投影側にミラーリング/拡張の選択を求める待機メッセージだけ出るとき + 「ディスプレイ」設定に中継機器名が見えるのに投影されないとき
│   ├── macos-ime-ascii-layout.md           # macOS で直接入力と IME のキー配列を分けたいとき + IME 自体 (Apple の日本語入力 ⇄ 第三者の IME) を CLI で切り替えるとき (#cli-input-source-switch) + 第三者の IME で Electron のアプリ (Claude アプリなど) だけ打鍵が重いとき (#electron-ime-lag-triage)
│   ├── macos-notification-db.md            # API を持たないアプリ (個人向けメッセンジャー・業務アプリ) で「届いたものを読む」 機械経路が要るとき + macOS の通知センター DB を script から読むとき + 読めずに Operation not permitted が出たとき
│   ├── macos-post-update-slowdown.md       # macOS update 直後に体感が重いとき + 定期メンテ棚卸し
│   ├── macos-side-by-side-app-migration.md # macOS で「新しいバージョンを使用」「旧版は削除できます」等が繰り返し出るとき + 同じアプリの旧新版が別 bundle で共存するとき + 旧版を退避して書類の既定アプリを新版へ切り替えるとき
│   ├── macos-tahoe-wallpaper.md            # macOS Tahoe (26.x) で wallpaper 変更を script/CLI/API から自動化しようとする前 + 起きてる wallpaper rotation が視覚的に効いてないと感じたとき + スクリーンセーバーを止める・始めるまでの時間を変える手順を人に案内する前 (#screensaver-start-setting)
│   ├── mail-thread-ledger.md               # mail を YAML の台帳に記録する道具を入れる・使うとき + 既存の台帳に「読んだ位置」 の印を機械で足すとき + 未記録の返事を見張る検出器と記録の道具が同じ id を別々に読んでいると気づいたとき + 本文が「詳細は添付」 の便・添付つきの便を記録するとき、 暗号化 zip のパスワードが別便のとき (#attachment-substance) + 本文に回答フォームのリンクのある便を記録するとき (#forms-behind-link)
│   ├── manuscript-claim-ownership.md       # AI agent (Claude / Codex / 他 vendor / sub-agent / 無人 worker) が原稿 (.tex) の表題・概要・序論・結論・数式に触れる前 + 著者の依頼を「承認」 と読みそうになった瞬間 + manuscript-claim-guard に deny されたとき + agent の編集権限を定める規則 (本 doc・各層の参照・gate の設定と配線) を変える前
│   ├── manuscript-value-triage.md          # 他人 (共同研究者・学生) の投稿前 draft や自分の原稿を「価値」 で読む時 + 投稿先の重さ (letter / 通常論文) を選ぶ時 + 進捗報告の draft に返事を書く時 + 原稿の主張が先行研究に対して新しいかを文献で確かめる依頼を受けた時 (#prior-work-check)
│   ├── matplotlib-3d-illustrations.md      # matplotlib の 3D (mplot3d) で半透明の模式イラスト (平面波・波束・濃度場などスライド/論文の概念図) を描くとき
│   ├── matplotlib-figure-qa.md             # matplotlib で図 (論文・研究費調書・発表スライド・様式) を生成する script を書く/直すとき + 物理の模型から図解 (バナー・表紙・スライドの飾り) を描くとき (#model-based-illustration-check) + 曲線上の点・基準線・必要量に注記と矢印を付けるとき (#annotation-colors-and-arrows) + 図の文字列の数式が `Unknown symbol` で落ちたとき (#mathtext-unsupported-commands) + スライド・文書に置く図の大きさと文字の pt を決めるとき・図の文字が頁で小さく見えるとき (#draw-at-placed-size) + matplotlib の絵を並べて短い動画 (紹介・タイトル映像、 音楽つき) を作るとき (#short-video-from-frames) + 日本語入り図のPDFで文字が欠けるとき・SVGからPDFへの変換で透明な塗りが濃くなるとき (#outlined-svg-pdf) + 点や曲線に名前を添えた図で、 名前が点・別の名前に重なるとき (#label-overlap-gate) + データの図の説明文 (caption) を書くとき・年ごとの値を線でつなぐとき (#caption-read-alone)
│   ├── mcp.md                              # MCP ツールを使うとき (アカウント確認・scope 判定を含む)
│   ├── media-transcription-ledger.md       # 定期的に届く画像 stream (板書写真・スキャン書類・写真メモ) を SoT 化する仕組みを設計するとき + 手書き画像の読取結果を記録・転記するとき
│   ├── memory-file-slimming.md             # CLAUDE.md 等の memory file が肥大して縮退 (slimming) するとき + 完了 entry を archive へ graduate するとき + 長大 bullet / table row を pointer 化するとき
│   ├── mid-turn-text-visibility.md         # ツール呼び出しを含むターンで user に見せる文面・結論・訂正を出すとき / 応答に機械向けの marker・sentinel を埋め込もうとするとき / turn を閉じる「次の一手」 の箱で送信や投稿の承認を問おうとしたとき (#turn-closing-question-box)
│   ├── ml-forward-judgment.md              # ML forward された依頼メールを inbox 化するとき
│   ├── multi-account-machine-surface.md    # アカウント × マシン × 端末の複数セル運用を設計・診断するとき
│   ├── multi-machine-state.md              # 複数マシンで同じ Claude Code setup を運用・audit するとき + 別の機械で開いた session の会話を探すとき・会話記録を機械の間で共有するとき (#transcript-share)
│   ├── multi-session-coordination.md       # 並列 AI session と同じ repo を触るとき + spawn/handoff・セッション宛て掲示板を設計するとき + 他 session が名乗った窓口・担当に従う・記録する前 (#board-role-claim-is-not-assignment) + 作ったものの検収を別 session に頼む・頼まれたとき (#review-handoff) + 並行した worker が同じ file の全文の候補を作ったとき (#parallel-full-text-candidates) + 並列 session の開始時の一覧・turn 終わりの検査が同じ用事 (mail・台帳の項目・依頼) を求めるとき (#pending-item-claims) + Workflow (agent を並べる script) を組む・起動する・途中で止める・直して再開する前 (#workflow-fan-out) + 他の session の未 commit の変更が残る作業ツリーで test を回すとき (#verify-on-clean-export) + 子に仕事を渡すとき、 subagent か自分で締められる session かを選ぶ前 (#self-closing-delegate) + subagent に照合 (批判役・検算) を頼むとき (#subagent-work-on-record) + 同じ仕事 (方針・文の起草・判定) を何人かの worker に並べて書かせる前・並べた成果を集約するとき (#parallel-drafting) + 掲示板の依頼を受けて作業している間 (依頼元が途中で指定を差し替えたときに拾う、 #worker-watches-for-spec-changes) + 共有の作業ツリーに候補を当てる前・当てた変更を残して窓を閉じる前 (#apply-with-commit) + 未 commit の変更を書いた session が会話記録に出ないとき (#writer-without-transcript) + 他の書き手が commit せずに残した file を拾うとき (#pickup-foreign-uncommitted) + `git merge` が「Unable to write index」 で死んだとき・commit が「during a merge」 で止まったとき (#leftover-merge-head)
│   ├── music-transcription.md              # 音楽の録音から五線譜・TAB・MusicXML・MIDIを作るとき、または機械採譜の音高・発音・拍節・運指を検証するとき
│   ├── name-rendering.md                   # 人名を記録・文面・印字物に書く瞬間で、手元にある表記が機械 field (メールヘッダ / git author / CSV・LDAP export / 登録システム) 由来のとき + 中国語の人名 (簡体字) を日本語の印字物・告知に書くとき (#cjk-names-in-japanese-print)
│   ├── novelty-comparison.md               # 議論・研究ノート・原稿・返答書で「既知」「先行研究から導ける」「新しい」 と言う前 + 原稿の主張を先行研究と比べる表を作る・直すとき + 序論に新規性の文を書く前 + 新規性の判定を含む提出を検収するとき (#review-side) + 投稿前に主結果ごとの新規性を確かめるとき (#adversarial-pair-before-submission) + 査読・審査で相手の新規性の主張を量るとき
│   ├── office-automation-principles.md     # 新しい様式・slug の無い罠に当たったとき (考え方の原則編)
│   ├── office-automation.md                # 研究費/教務/学術様式の xlsx/docx を機械で fill するとき (罠の症例集)
│   ├── office-files.md                     # Office file (Excel/Word/PDF/PowerPoint) 仕事に入るとき最初に開く入口
│   ├── output-cap-death-loop.md            # worker session (spawn_task / headless claude -p / Agent subagent / 別ベンダー CLI 〔Codex 等〕) に長い導出・生成 task を渡す spec を書くとき・spawn した worker が「isRunning なのに成果ゼロ」 のとき・受け手の context 窓が小さい (自動圧縮が早い) と分かっているとき
│   ├── overleaf-integration.md             # Overleaf↔GitHub 連携 repo を設定・sync するとき
│   ├── paper-audit.md                      # 論文 merger 等の構造 issue を体系 audit するとき + 自分の 2 点関数・自己エネルギーを文献の結果と比べるとき (#offshell-2pt-literature-comparison) + 出版済みの論文の正誤表の本文を書く・縮めるとき (#erratum-text) + 高階微分の逆伝播関数でどちらの極が負ノルムかを言う前 (#negative-norm-pole-assignment) + 統計量で型 (外れ値・ばらつき・2 群) を分けると書く前・その較正を組むとき (#classifier-claim-calibration) + 合成の計算で「この仕組みでは観測のこの形は作れない」 と書く前 (#mechanism-exclusion-range) + 合成データに実データと同じ拾い方を当てるとき・2 本の合成の code を照らすとき (#synthetic-selection-unit / #fresh-noise-both-sides) + 区間の集まりと 1 つの区間の含んだ率を比べるとき (#equal-length-interval-comparison) + 決めた線で記録を数えて率を出すとき・小さい分母の率を 2 つ比べるとき (#blind-count-stages) + もう結果を知っている組を条件で絞り直して・2 つに分けて数える前 (#known-part-fixes-answer) + 測定や総説を読み込んだ表の入力が今も最新かを投稿の前に確かめるとき (#input-freshness-audit) + 表の入力を直した後に何が動くかを確かめるとき (#input-fix-propagation) + 共有の数値の道具 (積分・峰の判定) を直した後に印字の数が動かないかを確かめるとき (#shared-tool-fix-impact) + 測定の表で 1 測定を名指す・抜く案を書く前 (#named-measurement-needs-physics) + 積分路や規約で分けた項に物理の名前を付けたとき・分解の恒等式から測定の予言を立てるとき・近似と全体を比 (割合) で比べるとき (#decomposition-label-check) + 平面波で書いた関係 (ユニタリ性・光学定理) を外線が波束の振幅に使う式を確かめるとき (#plane-wave-relation-between-packets) + 外線が波束の振幅を、 時間積分に上下限を付けて出すとき (#finite-interval-wave-packet-amplitude) + 論文の図の曲線が caption の言う式で描かれているかを確かめるとき (#figure-curve-vs-equation) + 自分の数値解を論文の図 (raster の図も) と重ねて照らすとき (#raster-figure-overlay) + 「主要な効果は X」「和をとると消える」「原因は X」 と書く前 (#effect-statement-off-symmetry) + 他の論文の観測の上限・見込みを自分の量と並べるとき (#quoted-bound-definition) + 見積もりを別の前提に広げて「この数は変わらない」 と書く前 (#newly-binding-limit-after-assumption-change)
│   ├── paper-submission.md                 # 論文投稿ポータル (ScholarOne / Editorial Manager / arXiv) へ submit するとき + 投稿した論文の判定・採択の通知を受け取ったとき (#share-decision-with-coauthors) + 論文が掲載された後に arXiv の journal-ref と ORCID へ反映するとき (#after-publication)
│   ├── passkey-cross-device.md             # パスキーでしか入れないサービスに別の端末 (スマホ・別の PC) から入れないとき + 「この QR コードをスキャン」 と出て止まったとき + パスキーを 2 台目の端末に足すとき + パスキーの保存先を選ぶ画面が出たとき
│   ├── paste-destined-plain-text.md        # Claude が書いた文面 / コマンドを user が手で貼り付けて実行・投稿する workflow を設計・実行するとき (= 貼り先が plain text 入力欄でも terminal でも) + 他人が自分の mail client から送る英文の draft を渡すとき (#non-ascii-via-other-client)
│   ├── peer-review-workflow.md             # referee・審査委員として他者の paper / 申請書を評価するとき
│   ├── personal-import-food.md             # 海外の食品を個人用に買って日本へ送ってもらう前 (届出・検疫・税がかかるか) + 包装の写真しかない海外の食品を探す・問い合わせるとき
│   ├── personal-skills.md                  # personal skill (~/.claude/skills/) を規律の発火面として使うとき
│   ├── photographed-document-transcription.md # スキャナを通していない「撮っただけ」 の紙 (手書きの提出物・ノート・書類) を大量にモデルで読んで構造化するとき + その読み取りを複数 session に分担するとき + 撮影した印刷資料から引用を起こして文章の根拠にするとき + 自分の文書に他人が手書きで朱を入れて返してきた PDF (差し戻し・添削・紙の査読票) を読むとき + 通知書・明細など数字の表を写真から転記するとき (#printed-totals-checksum) + 外に出せないデータの表の写真を、 AI に中身を渡さず macOS の Vision (手元の文字認識) で読んで別の表と照合する道具を作るとき (#local-vision-ocr) + 同じ写真を手元の画像の LLM (Ollama など) でも読んで、 2 つの読み手を突き合わせるとき (#local-vision-llm) + その道具を人 (同僚) に渡す写しを作るとき (#hand-over-copy) + PDF の文字の層・印刷の字の一覧を画像の読み手で照らすとき (#printed-glyph-readers) + 昔の印刷の数表のスキャン (文字の層の無い PDF・昔の OCR の層だけの PDF) を OCR で読むとき (#scanned-numeric-tables)
│   ├── physics-notes.md                    # 物理・数理ノートを書くとき + 共著者がその話題を特定の原論文・教科書で学んでいて、 ノートを「読めない」 と言われたとき (#write-from-readers-source) + 共同研究者の問いにノートで答えるとき (#answer-only-the-question) + 同じ境目で切り替わる 2 つの性質を「だから」 でつなぎそうになったとき (#same-threshold-not-equivalence) + 検算が通ったノートを提出する前 (#prose-not-covered-by-checks) + 伝播関数の極・零点を文に書くとき (#pole-not-propagator-zero) + 別の論文・別の系の Hamiltonian が「同じ形」 に見えて結果を移そうとしたとき (#same-form-different-mean-field) + 計算を重ねたノートの結論の節を組む・「長い」 と言われて縮めるとき (#result-note-structure) + 共著者のノートの上に計算を足す前 (#undecided-input-first) + 量の名前の由来 (「X と呼ぶのは…だから」) で量の性質を説明しそうになったとき・訳語を書くとき (#name-is-not-the-property) + 別のデータが縮退を破る理由を説明するとき (#degeneracy-breaking-on-the-line)
│   ├── physics-verification-cycle.md       # 論文・研究ノートの主張を機械検査で守る体制を組むとき / 外部論文を検証読みするとき / 検証系 AI workflow (verify-to-learn・adversarial pass・campaign) を設計するとき
│   ├── podcast-audio-finishing.md          # 収録を配信用の音声ファイルに仕上げるとき (ジングルを付ける・音量を揃える・書き出す) + 仕上げた回を聞いて「つなぎが雑音っぽい」「間が長い」と言われたとき + 音声の区間の長さや無音を数値で測るとき + 本編の下に敷く BGM を合成で作る・直すとき (「ビブラートがきつい」「和音がもっちゃり」「旋律が埋もれる」「この音が聞こえない」「濁る」「単調」「もっとアンビエントに」 と言われたとき = #synth-bgm-sound-pitfalls) + 録った曲を作り変えて BGM にする・丸ごと繰り返すループにするとき (「笙みたい」「何を言っているか分からない」「つなぎ目が不自然」 と言われたとき = #color-tone-clusters / #vocoder-intelligibility / #whole-song-loop) + macOS で 1 つのアプリ (ブラウザ等) の音だけを録って素材にするとき・仮想オーディオ・ドライバを入れようとしたとき・録った音に無音や次の曲が入ったとき (#app-audio-capture) + 「BGM がでかい」 と言われたとき・BGM の曲を替えて音量を決めるとき (#bgm-level-per-track) + 収録の中の長い間 (作業で黙った所) を縮めるとき (#shorten-long-gaps) + 話者の声の大きさが大きく違う録音を揃えるとき・「片方の声が大きすぎる」 と言われたとき (#balance-speakers) + 録った曲に色の音を足す・周ごとに処理を変えた長い BGM を作るとき (#color-tones-from-source / #per-cycle-treatments) + 人が聞いて決めた切る所の表から配信の版を作るとき・同じ録音から版を 2 つ作るとき (#apply-cut-list) + 切る候補を持ち主に聞いてもらうとき・「前後も聞かせて」「どう繋がるか」 と言われたとき (#listen-cut-in-context) + 店・会場で録った収録の間を縮めるとき (#noisy-venue-gaps)
│   ├── podcast-distribution.md             # ポッドキャストを RSS で各配信先 (Spotify / Apple Podcasts / Amazon Music / YouTube) に登録するとき + 番組の画像・説明文・各回の紹介文を配信先に載せるとき + 公開予約を API で入れる・配信を自動にするとき + LISTEN (listen.style) を API で操作するとき + 配信の判断 (題・切れ目・予約) を持ち主から任されたとき + 配信先ごとのフォロワー数を調べるとき (#follower-counts) + 番組の告知文をニュースレター・SNS の媒体ごとに書き分けるとき (#promo-per-platform) + リスナーのコメントを配信先から読む・チャットに中継するとき (#listener-comments) + 音声を差し替えた回の読み戻しで公開と手元の大きさが食い違うとき・別の機械で差し替えた回を上げ直すとき (#replaced-audio-across-machines)
│   ├── policy-before-implementation.md     # 文書・code・hook・道具・設定・規則の文書を作る・変える実装に入る前 + 本人の名で出す文 (返信・返答書) の起草を頼まれたとき + 下請け (別 session の worker・subagent) に実装や起草を渡す依頼書を書くとき + 確認済みの方針が引かれていない実装の依頼を受けたとき + 実装を終えて本人に見せる前
│   ├── preview.md                          # preview / dev server 稼働中に user へ動作確認を依頼するとき
│   ├── prompt-injection.md                 # 外部由来 tool result に adversarial 指示文を疑ったとき + 無人の仕事が他人の書いた text (PR・mail・issue) を model に読ませて判断させる仕組みを作るとき (#unattended-untrusted-input)
│   ├── pronunciation-verification.md       # 未知の言語・転写された人名や語の発音を調べるとき / user が「実際に音で聞きたい」と言ったとき
│   ├── prototype-feedback.md               # 外部からウェブアプリ・制作物・企画等の試用とコメントを頼まれ、スクリーンショット・QR・一時URLから実物を確認して返却文面を作るとき
│   ├── public-page-watch.md                # 「いつ変わるか分からないが、 変わったらすぐ動く」 公開ページの告知 (受付の再開・募集の開始・日程の変更・議事の結果) を待つとき + 待っている告知の正本を記録に書くとき + 無人の定期実行から人に知らせる経路 (OS 通知・ダイアログ・スマホ push) を組むとき + headless `claude -p` から通知を送ろうとしたとき (スマホには届かない、 #sealed-headless-push) + 見張っていたページが変わったが判断に要る中身がそこに無いとき (#watch-where-the-content-lands)
│   ├── python-env.md                       # 計算・検算を Python で回す repo を新しい機械・clone・OS (macOS / Linux / WSL / Windows / CI / Docker) で始めるとき + `pip install -r` が固定した依存で落ちたとき・venv が作れないとき + 検算の script に `.venv/bin/python` を書きかけたとき + repo の入口 `tools/py` の雛形を直す・配るとき + 機械に Python を入れる方法を選ぶとき + 外から落とした file を Python で読むとき・`python3 -I` を付けたら module が見つからなくなったとき (#isolated-mode-drops-user-site) + 自分の script を回したら `partially initialized module` で import が落ちたとき (#own-script-shadows-stdlib)
│   ├── rebuttal-letter.md                  # referee report への point-by-point 返信を書くとき + 不採択の直後に編集者へ第 2 referee を頼む返信を書くとき (#ask-editor-second-referee) + 編集者が再審を許したあと、 referee に転送される返答書と編集者だけへの文を書くとき (#reconsideration-reply) + preprint を読んだ人への返信で約束した本文の修正を、 改訂・投稿の前に原稿と照合するとき (#promised-edits-check) + 読み手が引いた式・文献の番号を版ごとに正確に出すとき (#exact-numbers-per-version) + 返答書の答えを中身を変えずに縮める・簡潔に書き直すとき (#condensing-a-reply) + 共著者が書いた返答書に修正案を出すとき・出した案を一部だけ取り下げるとき (#stepwise-edit-proposals) + 共著者・編集者・referee に、 直しの案か他人の文についての言明を含む文 (返答書のほかの便も) を送る前 (#pre-send-verification-sheet) + 共著者が自分で組み直す・書くと言った答えを、 こちらの案で作り直す前 (#coauthor-will-rebuild) + 返答書の所見 (判定の残る指摘・照合・共著者の指摘) を段をまたいで運ぶ台帳を置くとき (#reply-findings-ledger) + 判定の後に返答書の塊 (末尾の一覧など) を削るとき (#after-deletion-check) + 改訂で原稿を直す前と、 改訂・返答書で記号を書くとき (#revision-scope)
│   ├── remote-control-server.md            # Remote Control サーバーモードを常駐・troubleshoot するとき
│   ├── repo-history-growth.md              # build した PDF・図・様式の出力を commit しようとするとき + git-crypt で暗号化した file を頻繁に書き足す台帳にするとき + 自動生成の data を定期 job で commit するとき + repo (.git) が大きい・clone や fetch が重いと気づいたとき + repo は小さいのに fetch・push・ls-remote が毎回数秒かかるとき (#slow-round-trip) + git-crypt の repo を一時 clone して unlock する道具を書くとき + check-history-growth.py の 🟠 / commit 時の ⚠️ を見たとき
│   ├── requirements-from-source.md         # 人 (窓口・取引の相手・共同研究者・別 session の worker) に頼む文で相手に求める条件を書く前 + 様式の記入・署名・押印を人に頼む前 + 依頼書・掲示板の依頼の完了条件を書く前 + 自分の作業の確かめの項目を立てる前 + 様式の指示が短くて何を添えるか分からないとき (#older-version-notes) + 様式の値が推計で、 本人に確かめを頼むか迷ったとき (#asked-granularity)
│   ├── research-email.md                   # 研究メールのスレッド記録・分類・アウトリーチ、または学内事務への事実回答・規程照会を書くとき + 成人の学生について保護者から様子や期待を尋ねられ返信を書くとき (#guardian-inquiry) + 学内の運用ルールに止められた依頼を出し直すとき (#blocking-rule-origin) + 規則が曖昧なまま窓口に許可を問い合わせるかを決める前 (#ask-before-ambiguous-rule) + 先に短い返事 (了解・あとで返事します) を送ったスレッドに続きの返信を書くとき (#follow-up-after-quick-ack) + 事務から懇親会・夕食会などを出張の用務に入れた理由を聞かれたとき (#event-duty-justification) + 出張・購入の手引きや事務の回答を当てる前に、 その財源に掛かる規則かを確かめるとき (#rules-by-funding-source) + 1 つの出張に財源が複数あるとき・補助の上限を超えたとき・取消料を誰が持つか決めるとき (#split-by-expense-item) + 事務の上部機関への照会が事実と違う前提に立っていて、 こちらの立場を文書で送り直すとき (#correcting-office-premise) + 事務から理由つきで不可の回答が来て、 了承の返事を書く前 (#office-refusal-check-each-reason) + その回答を押し返す返信を書くとき (#pushback-reply-structure) + 押し返しの後に決める立場の人と会う前に想定問答を作るとき (#meeting-prep-qa) + 出張の宿泊を証明する書類を決めるとき・施設が指定様式や領収書を断ったとき (#lodging-proof-choice) + 自分の提案に反対・懸念が返ってきて返信を書くとき (#reply-to-objections) + ビザ申請などに使う招聘状 (招待状) を書くとき (#invitation-letter-to-invitee) + 事務が発注の前に見積書を添えて確認を求めてきたとき (#office-quote-confirmation) + 補助事業の期間の終わりに近い物品の購入の理由書を書くとき (#end-of-period-purchase)
│   ├── researchmap.md                      # researchmap (researchmap.jp、JST の研究者業績 DB) の閲覧・入力・自動化を扱うとき (業績調査シーズンの一括入力、論文・講演の登録代行、公開 API での確認)
│   ├── scanned-book-survey.md              # 他人から共有された書籍スキャン PDF の束 (自炊 PDF・参考書の束) を、書誌・刷り色・関連箇所で棚卸しするとき + スキャン PDF から刷り色・奥付・ページ番号を読み取るとき
│   ├── scheduled-tasks.md                  # scheduled task / launchd routine を作成・管理するとき + 定期 job が毎回読む script を直すとき (#live-script-replace) + 定期 job の間隔では間に合わない仕事を常駐の worker に任せるとき (#resident-worker-from-periodic-job) + 無人 run の log に本報告が残っていないとき・hook が無人の run かを知りたいとき (#headless-log-full-report / #routine-id-marker) + 定期 job の wrapper の終了値を決めるとき・手で確かめる入口を作るとき・手で回した結果が本番と食い違ったとき (#wrapper-exit-and-manual-check)
│   ├── scientific-computing.md             # 数値解析・科学計算 code を書くとき、閉形式の成立範囲や研究スクリプトの正本・索引を整えるとき + 格子で評価した曲線から可視度・コントラストを報告するとき・報告値と独立実装が食い違ったとき (#sampled-extremum-metrics) + 格子の上で峰の数を数えるとき (#plateau-peak-on-even-grid) + 格子で作った範囲に値が入るかを数えるとき (#range-on-few-grid-points) + 丸めた記録の値を次の計算に使う前 (#rounded-record-as-input) + 打ち切りを変えて数値の収束を確かめるとき・値が動かなくなったのを収束と書く前・打ち切りに依る量の極限からの補正を書く前 (#truncation-dependence) + 全体と内訳を別の経路で計算して表に並べるとき・有限差分で微分のノルムを取るとき (#table-parts-sum-check) + 格子で時間発展させた波束からモーメントを足すとき (#grid-evolution-moments) + 非摂動の計算と 1 次の式を結合を小さくして比べるとき (#coupling-to-zero-intercept) + 狭い分布に重みをかけた量を展開するとき (#narrow-reweighting-shift) + 出力の数を記録 (note) に写したとき・写した数を出力と突き合わせるとき (#note-numbers-against-outputs) + 関数を表で引く (逆引きも) とき・切る・入れ替わる成分のある関数を表にするとき (#table-corners-as-nodes) + (点の数) × (求積の点) の配列を作るとき・解析が数十秒走ってから 137 で止まったとき (#chunk-wide-broadcasts) + 適応積分の許容を決めるとき・積分の結果が入力の単位で変わるとき (#quadrature-tolerance-units) + 評価機関・総説の表を写して、 公表された平均・χ²・拡大係数を再現するとき (#reproduce-published-table-stats)
│   ├── script-layer-placement.md           # personal layer / shared project に script を新設するとき + 同じ役割の script が複数層にあると気づいたとき + generic engine と個別設定を分離するとき
│   ├── secret-handoff.md                   # secret を user から受け取る・別マシンへ運ぶとき + **token を rotate するとき** (= 分業と主体照合、 #rotation-labor-split) + **暗号化 backup を作る/パスフレーズを失ったとき** (#backup-round-trip / #passphrase-loss-is-recoverable)
│   ├── semgrep-ci.md                       # Semgrep を CI で運用する・finding を読む/消す・false positive を nosemgrep 注記するとき
│   ├── sensitive-data-pass-through.md      # 受信した URL / file を別 recipient に forward する前
│   ├── session-board.md                    # AI の session どうし (別の窓・別の機械・共同研究者の AI) で、 頼みごと・提出・受け取りを記録に残してやり取りするとき + 共同研究の repo に掲示板を置くとき
│   ├── shared-repo.md                      # 共同編集者がいるリポで作業するとき + 所有者だけの repo を共有リポに切り替えるとき (#convert-owner-repo-to-shared) + 招待した相手の手元の準備 (個人の token・道具・最初に読む節) を repo に点検させるとき (#collaborator-check) + 共有リポが別の repo (道具の engine など) を隣に clone してある前提で使うとき (#sibling-repo-auto-clone) + branch が default に入ったかを判定する・依頼書や記録に「未 merge」 と書く前 (#rebased-branch-not-ancestor) + 共有リポで計算・検算を Python で回すとき (版・venv・入口 tools/py の正本 = python-env.md、 本 file は招待した相手の手元の点検 #collaborator-check-python だけ) + 共著者が主筆の file の既存部分 (計算・文・記号) を直すとき (#primary-author-consent) + 利用者が user 単位でも入れている hook を共有リポの project の hook に写して配るとき (#project-copy-of-user-hook) + 共有リポの記録に本人の言葉を逐語で写すとき・成果物の file 名を付けるとき (#owner-quote-withheld-reason)
│   ├── shell-env.md                        # PATH 消失・shell 環境変数まわりを触るとき + **user に貼り付けて実行してもらうコマンドを chat に書く瞬間** + **Claude が Bash tool で複数の対象を loop で走査する 1-liner を書く瞬間** (= zsh は未 quote の変数を単語分割しない、 `#claude-issued-shell-commands`) + **Bash tool の `grep -r` で網羅を主張する瞬間** (= ugrep として `.gitignore` を読む、 `#bash-tool-grep-ignores-gitignore`) + **変数の直後に `:` を書く瞬間** (= `"$c:path"` は zsh の修飾子になる) + **macOS の unified log を `log show` で読む瞬間** (= zsh の組み込みに取られる、 `#zsh-log-builtin`) + **macOS の `sed` に語の境の `\b` を書く瞬間** (= 何も置き換えずに通る、 `#bsd-sed-no-word-boundary`) + **同じ message に Bash を並べる瞬間** (= `cd` が効かず別の場所で走る、 `#same-message-bash-cd-dropped`) + **本人に Claude の入力欄の `!` で打ってもらう 1 行を渡す瞬間** (= 端末では履歴展開で別の command が走る、 `#bang-line-not-for-terminal`) (= 行内 `#` / `~` の zsh 固有罠。 コマンドを 1 行でも提示するなら該当)
│   ├── shell-multibyte-truncation.md       # shell で多バイト文字列を truncate・加工するとき + **grep / sed の角括弧に非 ASCII を書くとき・`.{0,N}` で非 ASCII の語の間の距離を限るとき** + **git が出す file path (log --name-only / diff --name-only / ls-files / status) を script が文字列で判定するとき** (#git-quoted-paths) + **日本語の文の中の英字の語を Python の正規表現で探すとき** (#python-word-boundary-cjk) + **macOS の file 名を日本語の語で探して 0 件のとき** (#nfd-file-names) + **Python で file の行番号を出すとき** (#python-splitlines-line-numbers) + **PDF から起こした文字列をギリシャ文字で探すとき** (#pdf-text-micro-sign) + **git の語単位の差分で日本語を区切るとき** (#git-word-diff-regex-bytes) + **awk で行の字数を数えるとき**
│   ├── slack-mcp.md                        # Slack workspace を MCP で wire するとき
│   ├── static-site-form-backend.md         # 静的サイト (GitHub Pages 等) に投稿フォーム・お便り欄・問い合わせ欄を置くとき + Cloudflare Pages へ引っ越す / Pages Functions・D1・Turnstile を CLI で組むとき + GitHub Pages の旧 URL から新しい URL へ転送するとき + 届いたものを Discord のチャンネルに知らせるとき (#discord-webhook-notify) + 届いたものを CLI のログインの無い機械から読むとき (#read-from-any-machine) + 運用中の受け口の表に列を足すとき (#add-column-from-endpoint) + フォームがスマホ幅で枠からはみ出すとき (#turnstile-flexible-width)
│   ├── substack.md                         # Substack 記事の入稿・notes/コメント回収をするとき + 購読している publication の記事を一覧・本文・有料全文・購読メールから取り込むとき
│   ├── tenki-submission.md                 # 日本気象学会の機関誌「天気」への投稿を準備するとき
│   ├── tikz-pgfplots.md                    # TikZ / pgfplots を含む LaTeX project で図を作るとき
│   ├── time-context.md                     # multi-day session で「今日・明日・今夜」等の時刻 deictic を解釈するとき + 見せた下書きを日付が変わってから送るとき (#draft-relative-dates-at-send)
│   ├── tool-call-malformed-paste.md        # malformed tool call バグを別 session に説明するとき (貼り付け用短縮版)
│   ├── tool-call-robustness.md             # tool call が malformed で壊れたとき・permission classifier に session ごとブロックされたとき (= `denied by the Claude Code auto mode classifier` / `because of earlier conversation content`)・classifier が判定を返さないとき (= `gave no verdict (error)`、 #classifier-no-verdict)・その予防を設計するとき
│   ├── tts-review.md                       # 長文ドキュメント (提案書・原稿・メール draft 等) を音声読み上げで校正したいとき
│   ├── ui-toggle-convention.md             # UI panel 内の toggle group を設計するとき
│   ├── upstream-pr.md                      # claude-config か ai-collaboration の clone を書き換えたが、 自分は push できないとき + commit したのに push を断られたとき + 「層1 の repo に upstream へ入っていない変更がある」「最新にできなかった」 の知らせが出たとき + 層1 への改善案を PR で出す・出した PR の後を片付けるとき
│   ├── value-defense.md                    # AI か査読者に「既知」「当たり前」「意義が小さい」 と言われて、 仕事の題・序論・主張を変えようとする前 + 「弁護役を立てて」 と頼まれたとき + AI として仕事の価値に疑いを述べるとき + 「この仕事に価値はあるのか」 と迷っている人に答えるとき + 「似たものがもうある」 と言われて、 道具・授業・申請書などをやめるか迷っているとき
│   ├── verification-cycle-ops.md           # 検証サイクルを session を越えて回し続ける仕組みを設計・運用・診断するとき
│   ├── web-form-automation.md              # 過負荷・レガシー・validation の噛み合わない web サイトの入力フォームを browser automation (Chrome MCP 等) で代行するとき
│   ├── web-map-projections.md              # d3-geo / Natural Earth で世界地図ビューア (図法切替・中央経線回転・国境・国名・拡大) を作る・直すとき
│   ├── web-tools.md                        # WebSearch / WebFetch / browser 自動化の信頼性を判断するとき + 公式の頁・PDF の原文から事実値 (締切・金額・資格) を写すとき (#raw-page-text) + ある図書館が本を所蔵しているかを API で確かめるとき (#cinii-library-holdings) + ある人の著作・監修・絵の担当を国の書誌で一覧にするとき (#ndl-opensearch-creator) + 生成した HTML を内蔵 Browser pane で開いて tool で確かめるとき (#browser-pane-local-file-snapshot) + 内蔵 Browser pane でサイトにログインしているかを判定するとき (#login-state-check) + ログイン画面を見てサイトの公開範囲を言う前 (#login-page-not-access-restriction) + Google サイトの編集画面を pane で操作するとき (#google-sites-editor) + Google サイトに並ぶ様式・手引きの file を全部取るとき (#google-site-embeds) + 内蔵 Browser pane で page から localhost に送れない・ページの global が見えないとき (#browser-pane-localhost-blocked / #browser-pane-isolated-world) + 手元の preview を見られない相手にページを画像で見せるとき (#headless-page-screenshot) + 学会サイトの記事 PDF がリンク切れで入手の経路を探すとき (#dead-society-pdf) + 仕事で開いて読む文献が手元に無いとき・文献を「未確認」 と書く前・原典を読む仕事の依頼書を書くとき (#arxiv-source-fetch) + arXiv に無い有料誌の論文を、 所属機関の契約か公開の版で取るとき (#paywalled-article-route) + arXiv の版が出版版の一部 (序論) だけのとき (#arxiv-partial-version) + 公開の data file・注釈の古い版を Web アーカイブの写しから取るとき (#wayback-older-versions) + YouTube の音声を取得するとき・HTML しか渡っていないとき・yt-dlp が SABR / 403 で失敗するとき (#youtube-audio-extraction) + WebFetch が 403 を返したとき (#webfetch-403-not-site-block) + 企業サイトの製品の告知ページが WebFetch・curl で 403 を返すとき (#corporate-notice-403) + 先行研究を API で探す・「扱った研究は無い」 を範囲つきで書くとき (#literature-search-apis) + 論文に訂正が出たか・後続の研究があるかを確かめるとき (#correction-notice-check / #citing-list-cross-check) + 長い Wikipedia の記事 (時系列の記事など) の後ろの節を読むとき (#wikipedia-long-article-sections) + AI のモデルのどちらが上か・何が得意かを聞かれて答える前 (#model-benchmark-comparisons) + 内蔵 Browser pane で頁の文字が取れない・一覧が一部しか出ない・畳まれた答えや選択肢の行き先を読むとき・検索の欄の結果で「無い」 と言いそうになったとき・e-Gov の条文を読むとき (#pane-unreadable-pages)
│   ├── webgl-f32-numerics.md               # WebGL / GLSL shader で物理量を f32 で計算するとき + 事前計算 table (texture) の定義域の外まで写像を延ばすとき + shader の出力を f64 の参照実装と画素単位で照合するとき + 実時間 simulation の 1 frame の時間予算を決めるとき + table と metadata を静的 hosting で配るとき (#payload-cache-pairing) + 写真の背景を mip つきで引くとき (#derivatives-in-divergent-flow) + 2 つの lookup engine を切り替えるとき (#engine-handoff) + 操作 (推進のキーなど) を始めた瞬間に画面が跳ぶとき・跳ばないことを確かめるとき (#input-starts-from-shown-state) + 観測者を止めた状態 (一時停止) を作る・確かめるとき・動かし直すとき (#paused-state-one-event) + 観測者の計器に残り時間などの量を出すとき (#readout-observer-own) + 押したまま・離した後の操作を headless で確かめるとき (#held-input-checks) + 推力を camera の軸で与えるとき・減衰の無い推力に上限を置くとき (#thrust-in-pilot-frame) + 温度や比のような導いた量を texture に持って mip で引くとき (#mip-weighted-mean) + texture から引いた量に式を掛ける shader を f64 と照合するとき (#probe-sampler-inputs) + 新しい描き方を knob の後ろに入れて既定の絵が変わらないことを確かめるとき (#knob-default-identity) + knob の後ろの描き方を既定にして公開するとき (#knob-becomes-default) + 描き方の案を shader を変えずに絵で比べるとき (#repaint-from-probes) + 全天の正距円筒の画像の画素の値を光の量として読む・較正するとき (#equirect-pixel-solid-angle) + 量を対数の表で持つとき・その量に大きな倍率を掛けて表示の曲線に通すとき (#log-table-zero / #tone-curve-from-log)
│   ├── windows-msys.md                     # Windows (Git Bash / MSYS) 上で本リポの script・hook を動かす / 移植性のある shell・Python を書くとき
│   ├── wolfram-scripting.md                # wolframscript を書く・debug するとき + 対数プロット (LogPlot / LogLogPlot) の目盛・凡例を触るとき + Mathematica / wolframscript を Apple Silicon の Mac に入れ直すとき (#apple-silicon-install) + notebook (.nb) の入力セルを front end 無しで読む・評価するとき (#read-notebook-input-cells)
│   ├── writing-discipline.md               # AI が文章を書く・直すとき常時 (論文・研究ノート・報告書・メール・README・chat・code の docstring と図のラベルまで) + 「kernel」 と書きそうになった瞬間 + 文面を「柔らかく」 と頼まれたとき (#softening-without-self-description) + 初学者向けの入門 (教科書の最初の章・講義の初回・入門の解説) を書く・組み直すとき、 手本の本より分かりにくいと言われたとき (#novice-introduction-concrete-first) + 論文・研究ノートの本文を書く・組み直す・圧縮する・共著の原稿に注記を入れるとき (#paper-structure 〜 #japanese-academic-prose) + 日本語の下書きから英語の文を起こすとき (#ga-is-not-but) + 日本語の原稿・教材で常用漢字表に無い字を拾うとき (#joyo-kanji-check)
│   ├── yaml-hazards.md                     # YAML を読む・書く・新規 data file の形式 (yaml/toml/json) を選ぶ・yamllint を設定するとき
│   ├── zenn.md                             # Zenn.dev 記事を執筆・入稿するとき
│   └── zoom-meetings.md                    # Zoom のミーティングを script から作る・設定を読む経路を用意するとき + 定例用に「いつでも入れる常設の部屋」 を個人ミーティングルーム (PMI) と別に用意するとき + 作った部屋が待機室つきになった / 参加 URL が個人部屋のものになったとき + 会議の議事録は欲しいが録画は要らないとき + 終わった会議の AI 要約・文字起こしを取り出すとき・「無い」 と言う前 (#read-summary-and-transcript) + 相手と口頭で決めた段取りを探すとき (#summary-mail-holds-agreements) + 開催通知のメールから本人を会議に入れるとき (#join-from-notice) + 「今からの会議を開いて」 と頼まれ、 自分の部屋を開くとき (#join-own-room) + 会議・研修に出ていたかを機械で残すとき (#presence-from-process)
<!-- AUTO-TREE:conventions END -->
<!-- agent-free:end id=auto-tree-conventions -->
<!-- agent-free:begin id=auto-tree-hooks -->
<!-- AUTO-TREE:hooks BEGIN (generate-tree.py --write が生成 — 手編集禁止、 同期検査 = --check。 全列挙 + 説明は hooks/README.md 〔生成物〕 へ移設 = 2026-09-01) -->
├── hooks/                # Claude Code hooks (126 file。 setup.sh が ~/.claude/hooks/ に symlink。 全列挙 + 説明 = hooks/README.md 〔生成物〕、 説明の源 = 各 file header 1 行目)
<!-- AUTO-TREE:hooks END -->
<!-- agent-free:end id=auto-tree-hooks -->
├── hammerspoon/
│   └── init.lua                # Hammerspoon 設定（Claude の Cmd+Q 長押しで終了 = 誤終了防止〔挙動と罠の正本 = 同 file 冒頭〕 + ⌃⌥⌘V クリップボード整形+貼り付け hotkey〔conventions/clipboard-cleaner.md〕+ 末尾で ~/.hammerspoon/local.lua を読む個人層拡張 hook〔hooks の layer-3 chain と同じ発想、無ければ no-op〕）
├── skills/                      # 誰でも使う skill (Claude Code と Codex 共通。 例 = wrap/ = 締めの sweep の入口)。 配線 = scripts/install-shared-skills.sh (個人層・本人の同名の skill があればそちらが起動する、 正本 = conventions/closing-sweep.md#personal-skill)
├── codex/                       # Codex 専用の layer-1 instructions・skill・capability map（Claude 側は変更しない）
├── texshop/                     # TeXShop の engine (latexmk-lualatex / uplatex)。 原稿の `% !TEX TS-program = <名前>` で選ばれる。 入れ方 = scripts/install-texshop-engines.sh (setup.sh が呼ぶ)（正本 = conventions/latex.md#texshop-engines）
├── notify-app/                  # macOS 通知の投稿元 applet (= 通知の click に行き先を与える)。 install.sh が build + deploy、 click 先は --click-script で呼ぶ側の層が渡す（正本 = conventions/macos-clickable-notifications.md）
<!-- agent-free:begin id=auto-tree-scripts -->
<!-- AUTO-TREE:scripts BEGIN (generate-tree.py --write が生成 — 手編集禁止、 同期検査 = --check。 全列挙 + 説明は scripts/README.md 〔生成物〕 へ移設 = 2026-09-01) -->
├── scripts/              # 運用 script 群 (549 file + formcase/ 26 module + lib/ 110 helper。 全列挙 + 説明 = scripts/README.md 〔生成物〕、 説明の源 = 各 file header 1 行目)
<!-- AUTO-TREE:scripts END -->
<!-- agent-free:end id=auto-tree-scripts -->
├── templates/                          # 個人層 / 共有プロジェクトの bootstrap skeleton 一式
│   ├── root-CLAUDE.md.default          # 個人層なしのデフォルト ~/Claude/CLAUDE.md (setup.sh が配置)
│   ├── overleaf-sync.sh.template       # Overleaf 連携 repo 用 sync script template（PROJECT_ID hardcode = ID の SoT、 --status/--merge、 conventions/overleaf-integration.md#sync-script-contract）
│   ├── gmail-mcp/                      # 多アカウント Gmail MCP（runbook = conventions/gmail-mcp-multiaccount.md、実行エンジンは scripts/gmail-mcp-*.sh）
│   │   └── accounts.yaml.example       # alias → email 一覧の雛形（git-crypt で commit）
│   ├── personal-layer/                 # 個人層 (layer 3) bootstrap skeleton
│   │   ├── README.md
│   │   ├── CLAUDE.md.template
│   │   ├── AGENTS.md.template         # 個人層 root の Codex 入口 (setup.sh が無い時だけ置く)
│   │   ├── repos.md.template
│   │   ├── user-profile.md.template
│   │   ├── shared-project-keys.md.template
│   │   └── dropbox-collabs.yaml.template
│   └── shared-project/                 # 共有プロジェクト (layer 2) bootstrap skeleton
│       ├── pdf-publish/                # build した PDF を git に入れず、 各自の push で共有フォルダへ写す仕組み (配る = scripts/install-pdf-publish.py)
│       ├── collaborator-check/         # 各 clone の session 開始時に、 その人の手元に要る準備 (個人の token・道具・最初に読む節) を点検する project hook (配る = scripts/install-collaborator-check.py、 規約 = conventions/shared-repo.md#collaborator-check)
│       ├── python-env/                 # 計算を Python で回す repo の入口 tools/py の正本 (venv を作る・requirements に追従・宣言 .python-version の版が無ければ入れ方を言って止まる。 配る = scripts/install-collaborator-check.py の python 行、 規約 = conventions/python-env.md)
│       ├── README.md
│       ├── CLAUDE.md.template
│       ├── README.md.template
│       ├── SETUP.md.template           # 共同編集者 onboarding walkthrough
│       └── AUDIT.md.template
├── data/
│   └── joyo-kanji/                   # 常用漢字表 (2010 年告示) の本表 2,136 字の TSV + 出典・検査の README + 作り直しの script（照合の道具 = scripts/check-joyo-kanji.py、 規約 = conventions/writing-discipline.md#joyo-kanji-check）
├── docs/
│   ├── usage-tips.md                 # 運用Tips（English）
│   ├── usage-tips.ja.md              # 運用Tips（日本語）
│   ├── git-crypt-guide.md            # git-crypt 暗号化ガイド（English）
│   ├── git-crypt-guide.ja.md         # git-crypt 暗号化ガイド（日本語）
│   ├── sensitive-repo-patterns.md    # 機密情報を含むリポの設計パターン（English overview）
│   ├── sensitive-repo-patterns.ja.md # 機密情報を含むリポの設計パターン（日本語、本編）
│   ├── convention-design-principles.md # 規約設計の原則（メタレベル）
│   └── personal-layer.md             # 4 層モデルの正本 (audience size 順 numbering、 layer 1-4 の責務と依存規則)
├── gitignore_global        # グローバル gitignore（~/.gitignore_global に symlink）
├── gfm-rules.md            # GFM レンダリング落とし穴リファレンス（CJK bold × 全角句読点 / 裸 URL を `**…**` で囲むと autolink が壊れる 等）
├── LICENSE                  # MIT
└── .gitignore
```

## セットアップ（新しい端末で）
```bash
mkdir -p <base> && cd <base>
gh repo clone odakin/claude-config
cd claude-config && ./setup.sh
```

setup.sh が自動で行うこと:
1. `<base>/CONVENTIONS.md` → `claude-config/CONVENTIONS.md` の symlink（Windows は cp）
2. `~/.gitignore_global` → `claude-config/gitignore_global` の symlink + `git config --global core.excludesfile` 設定 + *(macOS のみ)* 未設定なら `git config --global gc.autoDetach false` (macOS で裏に回した自動 gc の子が fork の後に落ちて `.git/gc.log.lock` を残すことがある = `conventions/multi-session-coordination.md#interrupted-fast-forward`)
3. Claude Code hooks を `~/.claude/hooks/` に symlink + `settings.json` に設定マージ + 誰でも使う skill (`skills/`、 例 `/wrap`) を `~/.claude/skills/` に置く (Codex を使う機は `~/.codex/skills/` にも。 同名の個人層・本人の skill があれば触らない。 Windows は copy。 pull だけで新しい skill も届く = `scripts/install-shared-skills.sh`)
4. *(macOS のみ)* PATH 消失防止（`.zprofile` の重複 `brew shellenv` 修正 + スナップショット自動パッチ用 launchd エージェント）+ **Claude.app の新セッション folder picker を `<base>` に固定する launchd エージェント**（default-ON = **デスクトップアプリ使用時のみ** install〔CLI 専用 Mac は skip〕、 1 秒間隔だが drift 時のみ書込 = steady-state は read のみ、 opt-out 可 = `touch ~/.claude/pin-claude-cwd.off` or `CLAUDE_PIN_CWD=0`。 詳細・除去手順は `conventions/claude-app-cwd-pin.md`）
5. Claude Code パーミッション設定 — 安全なツール（Bash, Read, Edit, Write, Glob, Grep, WebFetch, WebSearch）を自動許可
6. git post-merge hook をインストール（`git pull` 後に hooks と CONVENTIONS.md を自動同期）
7. 認証ユーザーの全リポを `<base>/` 以下に clone（未取得のもののみ。対話実行では確認 prompt あり・既定 = No、 `--no-clone` で skip、非対話は従来どおり自動 clone）
   - *(条件付き)* 個人層 (`.claude-personal-layer` マーカーファイルを持つディレクトリ) を `<base>/` 直下から検出し、見つかれば `<base>/CLAUDE.md` をそのディレクトリの `CLAUDE.md` への symlink にする。`CLAUDE_PERSONAL_LAYER` 環境変数で明示指定可（`none` で無効化）。検出ロジックの詳細は `docs/personal-layer.md` 参照
   - *(条件付き)* 個人層の root に `AGENTS.md` が無ければ `templates/personal-layer/AGENTS.md.template` を置く (既存の file は上書きしない、 commit は本人)
   - *(条件付き)* 個人層が見つからない場合は `templates/root-CLAUDE.md.default` をデフォルトの `<base>/CLAUDE.md` として設置
   - *(条件付き)* 個人層に `dropbox-collabs.yaml` があれば `scripts/setup-dropbox-refs.sh` を呼んで `<base>/<repo>/dropbox-refs` symlink を生成 + 個人層 `.git/hooks/post-merge` に同スクリプトを install（次回 `git pull` で symlink 自動再生成）。詳細は `conventions/dropbox-refs.md` 参照
   - *(条件付き、macOS のみ)* 個人層に `scripts/setup-file-associations.sh` があれば実行（Launch Services のファイル拡張子別デフォルトアプリ設定）
8. 全リポに pre-commit hook をインストール（Unicode→LaTeX 自動修正 + **壊れた text の gate** 〔= 一括置換の old 空で 1 行が異常に繰り返された / HEAD 比で爆発的に増えた file を止める、 実装 SoT = `scripts/check-degenerate-text.py` docstring、 public stub 側も同 engine〕 + **変数の直後の全角文字の gate** 〔= shell script の足した行の `"$name、"` の形を止める = UTF-8 の locale の bash が全角の先頭 byte を変数名に取り込む、 実装 SoT = `scripts/check-unbraced-multibyte-var.py` docstring、 public stub 側も同 engine〕 + **pipefail の grep -q の gate** 〔= pipefail の shell script の足した行で、 変数・file を `grep -q` に pipe で流す形を止める (コマンドの出力を流す形は警告だけ) = 大きな入力で一致を黙って落とす、 実装 SoT = `scripts/check-pipefail-grep-q.py` docstring、 public stub 側も同 engine〕 + **時間切れの git の警告** 〔= Python の道具の足した行が、 lock を取る git を時間切れつきの `subprocess.run` で呼ぶ形を警告する (止めない) = 殺された git が `index.lock` を残す、 実装 SoT = `scripts/check-timed-git-kill.py` docstring、 public stub 側も同 engine〕 + **merge conflict-marker BLOCK gate** 〔= staged content に行頭 `<<<`×7 / `>>>`×7 が残った commit を reject、 実装 SoT = `scripts/lib/staged-conflict-markers.sh`、 public repo 側は public-precommit-runner が同 lib を source = 全 repo cover、 2026-07-10 実事故起点〕 + layer-3 chain hook）— hook 自体が staged file に `.tex/.bib/.bst/.cls/.sty` が無ければ **LaTeX fix 部分は no-op** なので、 LaTeX file 不在の repo にも install して問題ない。 ⚠️ 例外: `.claude/public-repo.marker` 持ちの public repo は本 step の対象外 (= 次項の public stub が pre-commit を管轄、 2026-07-10 に Step 6 側で明示 skip 化)。 stub は fix-bib を chain しないため public repo に LaTeX fix は効かない — 現状 marker 持ち public repo に `.tex/.bib` は 0 件で実害なしだが、 **LaTeX file を持つ public repo が現れたら stub 側での chain 追加を要再設計**。 ただし **末尾の layer-3 chain hook (= yaml/data gate) は LaTeX file 有無に関わらず常に実行する** (= LaTeX file 無しで early-exit すると chain した gate が silent dead になる、 2026-06-06 RCA は `conventions/hook-authoring.md#chain-hook-early-exit` 参照)。 旧方式 (LaTeX file 検出経由) は時点依存で、 setup.sh 実行後に `.tex` 追加された repo で hook 未 install のまま事故になっていた (2026-05-14 RCA は `DESIGN.md` 参照)。 ⚠️ 本体 = `scripts/install-precommit-bib.sh` = **repo が管理する pre-commit は置き換えない** (判断 = [`DESIGN.md#precommit-installer-respects-repo-hooks`](DESIGN.md#precommit-installer-respects-repo-hooks))
8b. 全リポに prepare-commit-msg hook をインストール（commit message に `Agent-Session: claude:<id>` + `Agent-Model:` + `Agent-Effort:` を足し、並列 session の commit と使用 model/effort を事後に区別する forensics。model は commit 時に同じ session の会話記録の最後の応答の model〔読めなければ SessionStart の runtime 値を写した machine-local cache。 desktop の窓の起動などでは SessionStart に model が無い = [`conventions/hook-authoring.md#sessionstart-model-by-launch-path`](conventions/hook-authoring.md#sessionstart-model-by-launch-path)〕、effort は commit 時の公式 Bash env `CLAUDE_EFFORT` から取り、取得不能なら捏造せず `unknown`。⚠️ Step 8 と違い `.claude/public-repo.marker` を要求しない = **全 repo 対象** — host/account は書かず public/private の分岐を消す。session env が無ければ no-op、message 内に既存 `Agent-Session:` または legacy `Claude-Session:` / `Codex-Session:` があれば追記しない〔= rebase 混入の回避、`--amend -m` 全置換は例外〕、fail-open。repo 単位の opt-out = `git config agent.sessionTrailer false`〔legacy key も尊重〕。Codex 側の配線は `scripts/setup-codex.sh --repo/--repo-root`。既存 stub が同じ runner を指していれば触らず、 git が track している stub は書き換えない〔Step 8 の 2 installer と共通 = [`conventions/hook-authoring.md#installer-tracked-stub`](conventions/hook-authoring.md#installer-tracked-stub)〕。設計判断 = [`DESIGN.md#session-provenance-trailer-design`](DESIGN.md#session-provenance-trailer-design) / 規約 = [`conventions/multi-session-coordination.md#session-provenance-trailer`](conventions/multi-session-coordination.md#session-provenance-trailer)）
8c. *(macOS のみ)* 全リポの git hook を exec で検査し、 macOS に kill される hook (commit が `died of signal 9` で止まる) を同じ中身の新しい file に作り直す（`scripts/heal-hook-stubs.sh`。 SessionStart から毎回呼べば commit が止まる前に直る。 規約 = [`conventions/hook-authoring.md#killed-hook-stub`](conventions/hook-authoring.md#killed-hook-stub)）
9a. *(macOS + TeXShop を 1 度起動した機)* TeXShop の engine (`texshop/*.engine`) を `~/Library/TeXShop/Engines/` に symlink（無ければ足すだけ、 本人の同名の file は触らない。 `scripts/install-texshop-engines.sh`、 正本 = [`conventions/latex.md#texshop-engines`](conventions/latex.md#texshop-engines)）
9. *(条件付き)* JHEP.bst を TEXMFHOME にインストール（owner または `--recommended`: 自動、その他: 案内のみ）
9b. *(条件付き)* commit author email の privacy（Step 6c）— `user.email` が実 email（`@users.noreply.github.com` 以外）なら、各ユーザーの GitHub noreply（`<id>+<login>@users.noreply.github.com`、`gh api user` から導出 = ハードコードしない）を提示。odakin: 自動設定（冪等）/ 他ユーザー: `--recommended` で適用、フラグ無しでは推奨コマンドを表示。public commit に実 email を焼き付けないため
9c. *(条件付き、shell が zsh のとき)* `~/.zshrc` に `setopt interactive_comments` を追記（Step 6d）— interactive zsh は同オプションが既定 OFF で、**貼り付けたコマンドの行内 `#` がコメントにならず argv に化けて壊れる**（bash は既定 ON = zsh 固有の非対称）。既に設定済なら no-op（冪等）。odakin: 自動追記 / 他ユーザー: `--recommended` で適用、フラグ無しでは推奨コマンドを表示。⚠️ これは**受け手側の保険**であって、コマンドを提示する側の authoring 規律の代替ではない（提示先の環境は選べない）— 正本 [`conventions/shell-env.md#no-inline-comments-in-pasted-commands`](conventions/shell-env.md#no-inline-comments-in-pasted-commands)
10. *(条件付き)* git-crypt 暗号化リポを自動 unlock。共有プロジェクト鍵 (`~/.secrets/<repo>.key`) があればそれを優先、なければ個人鍵 (`~/.secrets/git-crypt.key`) で fallback
11. *(opt-in)* Hammerspoon 設定をインストール（macOS + Hammerspoon インストール済みで、 `--hammerspoon` か `CLAUDE_HAMMERSPOON=1` を付けた時。 既に入れた機・個人層に `hammerspoon/local.lua` がある機・owner は付けなくても続く。 `CLAUDE_HAMMERSPOON=0` なら触らない。Claude の Cmd+Q 長押しで終了 (誤終了防止) + ⌃⌥⌘V クリップボード整形+貼り付け hotkey）

## How to Resume
1. SESSION.md を読む → 現在状態と残タスクを把握
2. 残タスクに従って作業継続
3. 変更後は commit + push（全リモートに）

## 安全規則（公開リポ）

**このリポは public** (= GitHub で誰でも閲覧可、 検索 index 対象)。 本節は **leak prevention 軸** の rule で、 [4 層 model の layer dependency 軸](docs/personal-layer.md#what-depend-means-structural-dependency-vs-mention) (= 「depend vs mention」) とは別 axis。 leak 軸では mention でも leak が完了するため、 「boundary 文を併記すれば OK」 という layer 軸の救済は **適用されない** (= public surface に名前が焼き付いた時点で覆らない)。

以下を絶対に **file 本文 / commit message / PR description / tag annotation / commit author email** のいずれにも書かない (= git history surface 全体が対象、 file 本文だけが対象ではない):
- 実名（GitHub ユーザー名 `odakin` は可）
- メールアドレス
- 非公開リポ名（→ 個人層の `repos.md` に記載）。 後述「§例外 list と criterion」 参照
- 金融データ・口座情報
- 所属機関名
- 他ユーザーのユーザー名
  - **例外 (2026-07-10、 user 承認)**: **公開 OSS repository の attribution** (= `<owner>/<repo>` 形式で実在の *public* repo を例・前例・依存として参照する場合) は owner handle を書いてよい。 その handle は当該 repo の公開 page で既に世界に可視であり、 mention は増分 leak を生まない (= 例外 criterion と同じ「public profile から得られる範囲を増やさない」 判定)。 ⚠️ 書く前に repo が実際に public であることを確認する (private repo の owner/名は従来通り禁止)。 適用例: `sogebu/LorentzArena` (= README 流儀・scientific-computing 等の実例参照)

⚠️ **`git -c user.name=… -c user.email=…` で author を明示指定しない** (2026-09-05 追加): author / committer は **global config に委ねる** — setup.sh Step 9b が noreply (`<id>+<login>@users.noreply.github.com`) を確立しており、 `-c` での明示指定は**その防御を silent に迂回する**。 「config が未設定かもしれない」 と先回りして値を埋めるのが典型 failure (= 実際には設定済みで、 推測した実 email が public history に焼き付く)。 config が本当に未設定なら**推測せず user に聞く**。 ⚠️ commit-msg-leak-guard は message body を見るので **author field は検出圏外** = この経路に機械 gate は無い。 実例 (= 新規 public repo の初回 commit で実 email を指定、 push 前に self-catch) は owner private layer の leak 記録にあり。 ⚠️ **API で commit する script (contents API の PUT / DELETE 等) も同じ** (2026-09-12 追加): author を渡すなら global の `user.email` が noreply のときだけその値を使い、 それ以外は author を渡さない (= 推測した値を焼かない)。 実装例 = [`scripts/dependabot-ecosystems.py`](scripts/dependabot-ecosystems.py) の `author_fields`。

変更前に「公開リポに載せて問題ないか」を必ず確認すること。

### 例外 list と criterion

以下の非公開リポ名は本リポでの mention OK (= leak しても business / research specifics が漏れない category-level / function-level の name):

| repo name | category / function | mention OK の理由 |
|---|---|---|
| `gmail-mcp-config` | Gmail MCP server 運用設定 | 機能カテゴリ名、 odakin が Gmail MCP を使うことは tool 利用の事実のみ leak |
| `research-collab` | 研究 collaboration 管理 (= mail thread / project index) | カテゴリ名、 odakin が共同研究者を持つことは public profile から既知 |
| `email-office` | 学内事務メール処理 | 機能カテゴリ名 |
| `odakin-prefs` | personal layer (= L3 個人層) | 規約上の position name、 personal-layer.md で公開構造として説明済 |
| `secrets-config` | 秘密情報の保管経路 | 機能カテゴリ名 |
| `physics-research` | 物理研究 career DB | category 名、 odakin が物理学者であることは INSPIRE 等から公知 |
| `conferences` | 研究会・workshop 参加 lifecycle ledger | 一般語、 研究者が学会に参加・発表することは public profile (= CV / talks list) から既知 |
| `推薦書` | 学生・共同研究者向け推薦書 (recommendation letter) ledger | 日本語の共通名詞「推薦書」 = generic category name、 大学教員が student / collaborator の推薦書を書くことは public profile (= 教員業務) から既知。 2026-06-28 追加 (= 既 layer 1 history に 9 mention 在 + commit-msg-leak-guard が BLOCK する body/commit-msg 挙動非対称を解消、 追加判断は user delegation 経由) |
| `health` | 本人の健康・医療記録 | 完全な一般語。 **live tree での出現は 1 件残らず普通の英単語** ("health check" / "observe its health" / "(finances, health, correspondence)") で repo 参照は 0 件 = 検出は 100% 誤検出、 かつ英語をやめる以外に一般化する対象が無い。 名前だけで中身は何も分からず、 粒度は既存の `secrets-config` / `推薦書` と同程度。 2026-09-12 追加 (user 判断、 実測 = 600 commit で 2 回発火・2 回とも英語) |
| `agent-board` | AI session 間の operational board | function-level 一般語。 **名前が layer 1 script の identity そのもの** (`discord-board-bridge.py` = 「Discord ⇄ agent-board bridge engine」) で、 消すと script の用途が読めなくなる。 multi-session coordination の仕組み自体は layer 1 で既に公開文書化済なので増分 leak 無し。 2026-09-12 追加 (user 判断、 実測 = 600 commit で 2 回発火・2 回とも repo 参照) |
| `space-rock-diner` | ポッドキャストの企画 (台本・収録素材の目録) | **名前が公開サイトの identity と同じ**: 番組の GitHub org 名で、公開サイトの URL (`space-rock-diner.github.io` / 引っ越し先 `space-rock-diner.pages.dev`) にも入る。公開サイト側の repo で URL を書くたびに発火するが、名前は既に公開済みなので増分 leak 無し (中身は非公開のまま)。 2026-09-14 追加 (user 判断、公開サイトの Cloudflare Pages 引っ越しで wrangler.toml / 転送ページに必要) |
| `article-audits` | 記事・論考の fact-check の作業場 (公開 mirror の源) | **名前が公開 mirror repo の名前そのもの** (`article-audits-public` = 源の名前 + `-public`)。 mirror の説明文は源を指さないと読めず、 mirror は源から同期される (= mirror 側だけ一般化しても次の同期で戻る)。 名前は mirror 名から既に分かるので増分 leak 無し (中身は非公開のまま)。 2026-09-15 追加 (user が判断を委任、 公開 repo の tree 棚卸しで検出) |

**criterion**: 名前が (1) category-level / function-level の一般語であり、 (2) 名前から推察される specifics が **既に public profile から得られる範囲を増やさない** なら例外 OK。 NG 例: `<institution-code>-<topic>` (= 所属 institution が public でも、 そこに紐付く具体 topic の組合せは更なる leak)、 `<project-codename-specific>` (= 個別 project codename)、 `<collaborator-name>-collab` (= 共著者名 leak)、 `<unpublished-result>-analysis` (= 未公開研究 leak)。

⚠️ **例外 list は最後の手段**: 名前の出現が test fixture / doc の例 / path 例のように**一般化できる**なら、list に足すのでなく**出現の側を一般化する** (= 名前が public に残らないので、 判断そのものが要らなくなる)。 list に足す価値があるのは (a) 普通の英単語と同綴りで検出が誤検出にしかならない (b) 名前が層1 の成果物の identity で消すと意味が壊れる、 のどちらか。 2026-09-12 に 4 名を検討し、 (a) で `health` / (b) で `agent-board` を追加、 残り 2 名は fixture 側を一般化して list に足さずに解決した。 名前が leak 防止機構そのものの隠し先になっている repo は**発火 0 でも足さない** (= 機械の網を外すだけで得るものが無い)。

新規リポを例外 list に追加する判断は user が行う (= Claude が独断で追加しない)。 また「既に commit history に名前が出てしまった repo」 を追跡的に追加するのも user 判断 (= 過去 leak の追認 vs 「list に入れず history 内残置は許容」 の判断は user の risk 評価による、 Claude は自動 list 化しない)。

**commit message 拡張の根拠 (2026-05-13)**: file 本文では意識的に抽象化 (例: 「upstream リポ」) しても commit message で同 session の private repo 名を直書きする事故が複数 commit にわたって発生 (incident 集計は owner の private layer の leak-incidents 記録にあり)。 commit message は `git log` で grep 可能な public surface なので file 本文と同じ規律を適用する。 当時の `public-precommit-runner.sh` は file 本文の Tier A 検出のみで commit-msg は対象外だったが、 2026-05-26 に `commit-msg-leak-guard-runner.sh` (BLOCK mode、 git native hook) で commit message scan を導入済 (= 設計詳細 [`DESIGN.md §2026-05-26`](DESIGN.md#commit-msg-leak-guard-option-b))。 現在の tier 構成 (本文 = A 構造 / B literal / C private repo 名 / D 未公開文書の逐語 + local-only 機密、 message = 同じ matcher + D) = runner の header と [`conventions/confidential-repo-boundary.md#unpublished-text-public-gate`](conventions/confidential-repo-boundary.md#unpublished-text-public-gate)。

### Test file の private repo 名 literal 禁止 (2026-05-26 追加)

layer 1 (= 本 repo) の **test file source code に実 private repo 名を literal で書かない**。 fixture / test case で「private repo 名を含む input」 を必要とする場合は **mock-personal-layer pattern** で代替する (= `CLAUDE_PERSONAL_LAYER` env var で temp dir 注入 + 偽 `repos.md` + mock literal で test、 詳細手順 [`conventions/hook-authoring.md#shared-matcher-mock-pattern`](conventions/hook-authoring.md#shared-matcher-mock-pattern))。

根拠 (= 2026-05-26 self-leak RCA): `commit-msg-leak-guard-runner.test.sh` 初版 (= commit `4f4e636`) で test case literal に実 private repo 名 4 種を embed していた self-leak event。 hook 自身は commit message scan のみで file body を scope 外として通過、 public commit に焼き付き → 4 軸 sweep 安全性軸で発覚 → `c7a9144` で mock pattern に refactor。 詳細経緯: [`DESIGN.md §2026-05-26`](DESIGN.md#commit-msg-leak-guard-option-b) 反省 section + [`hook-authoring.md#shared-matcher-mock-pattern`](conventions/hook-authoring.md#shared-matcher-mock-pattern) implementation pattern。

→ **implementer reflex**: layer 1 test file を書く瞬間に「この test data は public commit に焼き付く、 実 layer 3 data の literal が混入していないか?」 を問う。 過去事例の literal copy-paste は最も再演しやすい failure mode (= 「過去事例の reproduce」 が目的化される)。

⚠️ **2026-06-16 拡張 — test file に限らず「規約本文の例」 と「script の docstring / `--selftest` fixture」 も同じ**: layer 1 の convention 本文に書く**例**や script の selftest data も public surface。 trigger となった実 incident の **実人名・所属・固有値をそのまま例に使わず**、 架空データ (= 「甲野 太郎」 「架空大学」 等) に置換する。 2026-06-16 near-miss: office-automation の文字 clipping を整備中、 検出器 script の selftest と convention 本文の症状例へ **実セミナー講演者の氏名・所属 (= まさに結合セルで clip した当の値)** を literal で書き込み、 commit 直前の leak grep で検出して匿名化した。 = **incident を正確に記録しようとするほど実 PII を例に焼き込む引力が強い** (= 上記「過去事例の reproduce が目的化」 の PII 版)。 → commit 前に **変更 diff を実名 list で grep する** のを最終 gate にする (= 2026-06-16 はこれで救われた)。

⚠️ <a id="non-identifier-content-leak"></a>**2026-09-12 拡張 — 禁止対象は識別子だけではない。「まだ公開されていない文書の中身」 も同じ (他人の文書に限らず、 自著・共著の原稿も)**: 上の禁止 list は識別子 (実名・email・repo 名・所属) を並べているが、 **識別子を 1 つも含まない文章でも leak は成立する**。 審査・査読の途中にある文書、 未公開の原稿、 未実施の配布物などから **文言をほぼ verbatim で引く / 図から読んだ実測値を写す / その値を `--selftest` fixture や docstring の例に使う** のがその形。

- **同定可能性**: 当人が公開している別の文書と突き合わせれば文言から案件が特定でき、 しかも書かれる中身は**その文書の弱点**であることが多い (= 評価・査読の文脈で引くため)。 「公開してよい一般則」 と「公開してはいけない個別評価」 が同じ段落に同居する
- **識別子の gate は構造的に素通りする**: 識別子でないので commit-msg-leak-guard も pre-commit の regex も掛からない。 **逐語の写しは 2026-09-13 から公開 repo の pre-commit (Tier D = [`scripts/check-unpublished-quote.py`](scripts/check-unpublished-quote.py)) が止めるが、 言い換えは機械に頼れない** と認識する (較正と設計 = [`conventions/confidential-repo-boundary.md#unpublished-text-public-gate`](conventions/confidential-repo-boundary.md#unpublished-text-public-gate))
- **対策**: 実例は**一般形で書き、数値は伏せる** (「X の理論は A の枠組みで論じられてきたが B には届かなかった」 型)。 一般則の説得力は落ちない。 `--selftest` / docstring の例示値は**合成値**で書く (2026-06-16 拡張と同じ規律を、 PII でない content にも広げたもの)
- **hoist する turn の leak grep に「その案件に固有の term list」 を足す**: repo 名や実名の grep では掛からないので、 対象文書の固有の術語・数値・図の軸の値を list 化して追加 diff を走査する (候補出し = [`scripts/scan-private-vocabulary.py`](scripts/scan-private-vocabulary.py) `--scan <repo> --staged`、 [`#paraphrase-reading-list`](conventions/confidential-repo-boundary.md#paraphrase-reading-list))。 ⚠️ **term list は評価の文章を拾わない** (2026-09-14 の sweep で、 文書への評価 〔模擬審査の指摘など〕 が term list では 0 件、 「模擬審査 / 盲検 / 実測 / 評点」 の語から入ると見つかった)。 過程の語でも走査する。 fixture は**ラベルだけ架空にしても値が実物なら同定できる** (同 sweep で 1 件) = 値も合成する ([`docs/convention-design-principles.md#sweep-null-needs-per-form-control`](docs/convention-design-principles.md#sweep-null-needs-per-form-control))
- **なぜ引力が働くか**: 規約は実例があるほど良くなるので、 **正確に書こうとするほど本物を写す**。 2026-06-16 の PII 版と同じ引力の、 content 版
- **自著・共著の未公開原稿も同じ** (2026-09-13、 1 週間で 3 件目): 著者の裁定を決定台帳や非公開の文体規約に記録した turn で、 同じ素材から層1 の例示を書くと、 原稿の文がそのまま上がる (素材は原稿を逐語で引くのが正しい場所)。 層1 の文は一般形で書いてから素材と突き合わせ、 残った原稿の語・数値・結果を消す。 commit 前の漏洩検査を識別子の list だけで終えない

⚠️ <a id="owner-activity-facts"></a>**2026-09-14 拡張 — owner 自身の非公開の活動の事実も書かない**: 識別子でも未公開文書の文でもない 3 つめの class。 何に応募したか・いつ・何本か、 採否や交付、 事務の指摘や差し戻しの回数と中身、 期限を過ぎたこと、 誰を推薦したか、 審査や査読の依頼を受けたこと、 出張・健康・金銭の個別の出来事。 普通の語で書かれるので、 識別子の gate も逐語の gate も見ない

- **判定の問い**: 「この一文から、 owner がいつ・何を・何件・どうなったかが分かるか」。 分かるなら公開層に書かない。 **迷ったら書かない** (公開に残すかを user に聞くときも、 推奨の「消す」 を先に書く。 中立の質問にしない)
- **残してよいもの**: 手順の知識 (システムの挙動・様式の仕様・事務の指摘の類型)。 公的な DB に載る事実 (採択課題の一覧など) は公開情報だが、 応募・件数・事務とのやりとり・期限は載らない
- **来歴の書き方**: 公開層での観察の印は「実測」 だけにする。 日付・件数・対象・プログラム名は非公開の記録に置く ([`#measured-vs-inferred-provenance`](docs/convention-design-principles.md#measured-vs-inferred-provenance) 5)。 **名前だけを一般化して日付と経緯を残すと、 事実はそのまま残る** (過去の監査がこの形で直し損ねた)
- **機械**: 公開 repo の pre-commit と commit-msg の **Tier E** = [`scripts/check-activity-facts.py`](scripts/check-activity-facts.py) (個人層の固有語 = BLOCK / 会話記録から数えた件数 = commit message では BLOCK、 足した行では警告 / 出来事の語と日付・件数・相対時間が同じ行 = 警告のみ / 来歴 marker 〔`origin:` / 起源 / 実測 / 実例 / 初出〕 の直後の日付は語彙に依らず警告、 制定日 〔追記 / 新設 / 版〕 は除く 〔2026-09-14 追補〕 / `--scan-tree` = 承認済み一覧つきの棚卸し)。 日付も件数も無い言い換えは圏外なので、 hoist する turn で上の問いを自分で当てる。 承認済み一覧に足す行には理由を `#` の後に書く (= 承認が儀式にならないため)
- **自分の研究の未公表の結果も同じ** (定理・反例・構成・数値): owner が公開と判断するまで上げず、 方法だけを上げる
- **「日付」 には相対時間と期間も含む** (2026-09-14 追補): 「N 日後」「翌月」「N 週間埋もれた」「N ヶ月超過」 は日付と同じ。 判定の問いの第 2 形 = **「公開層の来歴を並べて owner の行動表 (いつ何をした) が組めるか」** — 1 文ずつは軽くても、 節ごとの `origin:` に日付が並ぶと表になる (実測: 応募以外の領域 〔出張・謝金・様式・査読の依頼・成績・受診〕 で同じ形が数十行残っていた)
- **感度の段は 2 つ**: (a) 日付・件数・対象・制度名を落とせば手順として残せるもの (様式・出張・講義・機械環境の出来事) / (b) 出来事そのものを書かないもの (審査の中身と評点、 診断、 未実施の試験、 金額と口座)。 (b) は日付を落としても残さない
- <a id="third-party-facts"></a>**第三者の非公開の事実は別の class** (2026-09-14 追補): 学生・共著者・講演者・事務職員について、 本人が公開していないこと (応募・成績・進路・評価・撤回・査読対応・発言の帰属)。 判定の問い = 「この一文から、 特定できる第三者について、 本人が公開していないことが分かるか」。 既定 = **本人の公開範囲を超えない** (owner が代わりに公開を判断しない)。 形 = 立場の語 (学生 / 共著者 / 講演者 / 事務) × 出来事語 × 日付・件数・評価語。 owner の class の問い (主語が owner) では素通りするので別に当てる
- <a id="unadministered-exam-vocabulary"></a>**未実施の試験の準備・運営に関する語は、 公開層では一般化して書く** (2026-09-19、 owner 指示): 事実を伏せるだけでなく**語そのもの**を置き換える (例: 「<業務名>」「委員会業務」「担当割当」「機密性の高い業務を扱う部署」)。 一般語なので識別子の gate にも逐語の gate にも掛からない = 機械は個人層の Tier E 語彙 (BLOCK) が持つ。 ⚠️ **その語を本 doc に例として書かない** — 書いた瞬間に自分の gate が自分の commit を止める ([`docs/convention-design-principles.md#detector-fires-on-its-own-signal`](docs/convention-design-principles.md#detector-fires-on-its-own-signal))。 ⚠️ 非公開層 (個人層・作業リポ) は対象外 = そちらは運用に要る語で書く


### Layer 軸 vs Leak 軸の関係 (= 混同しないための table)

| | layer dependency 軸 | leak prevention 軸 (本節) |
|---|---|---|
| 何を防ぐ | smaller-audience layer に依存 → collaborator 環境破綻 | public surface に private 情報の永久記録化 |
| 適用範囲 | 任意の L_n → L_m (m > n) reference | claude-config 自身 (= L1 public) の全 surface |
| mention の扱い | boundary 明示付きで許容 | 例外 list 内 name のみ許容 (= boundary 文では救済不可) |
| 正本 doc | [`docs/personal-layer.md` §「depend vs mention」](docs/personal-layer.md#what-depend-means-structural-dependency-vs-mention) | 本節 |

## 運用ルール
- CONVENTIONS.md の正本はこのリポ内のファイル
- `<base>/CONVENTIONS.md` は symlink（setup.sh が作成。Windows は cp + post-merge hook で自動同期）
- CONVENTIONS.md を変更したらこのリポで commit + push
- 他端末では `git pull` で同期

## 自動更新ルール（必須）
以下を人間に言われなくても自動で行う:
- CONVENTIONS.md を変更したら → このリポで commit + push
- CLAUDE.md のルールの詳細は `<base>/CONVENTIONS.md` 参照
