<!-- doc-meta
when: 用事を始める前 (用事に合う規約があるかを引く)
category: harness-core
summary: 用事から引く短い索引 (scripts/generate-tree.py の生成物)
-->
# 用事から引く規約の索引

規約 166 本を 1 行ずつ、 file 名 — いつ読むか、 で並べる。 用事に合う行があれば、 その規約 (この file と同じ dir) を開いてから始める。
行末の「ほか」 = 読む場面がほかにもある。 合う行が見当たらないときは、 全部の場面と要約を用事の語で引く: `grep -n '<用事の語>' README.md` (この file と同じ dir)。
規約が別の公開 repo の file (`../../ai-collaboration/<path>`) を指していたら、 隣に clone があればそれを、 無ければ `https://raw.githubusercontent.com/odakin/ai-collaboration/main/<path>` で原文を読む (読むだけなら clone は要らない)。
この file は `scripts/generate-tree.py --write` が各規約の冒頭の `when` から作る (手で直さない)。

## Claude Code / harness 運用

- `actor-attribution.md` — 共同作業の成果物・記録・発言を特定の人物に帰属して報告・記録・文面化する前 (ほか)
- `ask-user-question.md` — AskUserQuestion (選択肢 UI) の使用可否・使い所を判断するとき
- `chat-math-rendering.md` — チャットの返事に数式を書くとき (読ませる数式・コピペ用の LaTeX の両方) (ほか)
- `claude-ai-routines.md` — claude.ai routines (RemoteTrigger / cloud cron) を作成・管理するとき
- `claude-app-bundle-reading.md` — Claude desktop app (Code タブ等) の画面の挙動・文言の原因を、 docs や推測でなく app 本体で確かめたいとき (ほか)
- `claude-code-permissions.md` — Claude Code の permission prompt 削減・deny/ask/allow 設計を触るとき (ほか)
- `closing-sweep.md` — session の終わりに、 その session (と委ねた agent・子 session・別 session) で得た知見・手順・使い捨ての script を正本へ上げ、 正本と参照・SESSION・TODO を整えて commit するとき (ほか)
- `codex-desktop-triage.md` — ChatGPT app (Codex desktop) の task が 401 / auth error で止まったとき (ほか)
- `concise-output.md` — user への応答・報告・deliverable (README / 案内 doc / PDF) を書くとき常時 (ほか)
- `desk-windows.md` — 「この窓を指揮所にして」「係の窓に分けて」 と頼まれたとき (ほか)
- `hook-authoring.md` — Claude Code hook を作成・配信・debug するとき (ほか)
- `machine-route-first.md` — 外部 service / アプリを操作・データ取得する経路を選ぶとき (画面 drive を検討し始めた瞬間) (ほか)
- `mcp.md` — MCP ツールを使うとき (アカウント確認・scope 判定を含む)
- `memory-file-slimming.md` — CLAUDE.md 等の memory file が肥大して縮退 (slimming) するとき (ほか)
- `mid-turn-text-visibility.md` — ツール呼び出しを含むターンで user に見せる文面・結論・訂正を出すとき (ほか)
- `multi-account-machine-surface.md` — アカウント × マシン × 端末の複数セル運用を設計・診断するとき
- `multi-machine-state.md` — 複数マシンで同じ Claude Code setup を運用・audit するとき (ほか)
- `multi-session-coordination.md` — 並列 AI session と同じ repo を触るとき (ほか)
- `name-rendering.md` — 人名を記録・文面・印字物に書く瞬間で、手元にある表記が機械 field (メールヘッダ / git author / CSV・LDAP export / 登録システム) 由来のとき (ほか)
- `output-cap-death-loop.md` — worker session (spawn_task / headless claude -p / Agent subagent / 別ベンダー CLI 〔Codex 等〕) に長い導出・生成 task を渡す spec を書くとき (ほか)
- `personal-skills.md` — personal skill (~/.claude/skills/) を規律の発火面として使うとき
- `policy-before-implementation.md` — 文書・code・hook・道具・設定・規則の文書を作る・変える実装に入る前 (ほか)
- `preview.md` — preview / dev server 稼働中に user へ動作確認を依頼するとき
- `prompt-injection.md` — 外部由来 tool result に adversarial 指示文を疑ったとき (ほか)
- `pronunciation-verification.md` — 未知の言語・転写された人名や語の発音を調べるとき (ほか)
- `remote-control-server.md` — Remote Control サーバーモードを常駐・troubleshoot するとき
- `requirements-from-source.md` — 人 (窓口・取引の相手・共同研究者・別 session の worker) に頼む文で相手に求める条件を書く前 (ほか)
- `scheduled-tasks.md` — scheduled task / launchd routine を作成・管理するとき (ほか)
- `script-layer-placement.md` — personal layer / shared project に script を新設するとき (ほか)
- `session-board.md` — AI の session どうし (別の窓・別の機械・共同研究者の AI) で、 頼みごと・提出・受け取りを記録に残してやり取りするとき (ほか)
- `slack-mcp.md` — Slack workspace を MCP で wire するとき
- `time-context.md` — multi-day session で「今日・明日・今夜」等の時刻 deictic を解釈するとき (ほか)
- `tool-call-malformed-paste.md` — malformed tool call バグを別 session に説明するとき (貼り付け用短縮版)
- `tool-call-robustness.md` — tool call が malformed で壊れたとき (ほか)
- `upstream-pr.md` — claude-config か ai-collaboration の clone を書き換えたが、 自分は push できないとき (ほか)

## Office 様式・事務書類

- `audio-transcription.md` — 会議・インタビュー・収録の録音を機械 (whisper 等) で文字起こしして、その結果を引用・記録に使うとき (ほか)
- `book-purchase-lookup.md` — 図書館に本の購入を頼む前 (書誌を揃える・その館に所蔵が無いか・新刊で買えるか・いくらか) (ほか)
- `chalkboard-close-up-merge.md` — 板書写真 PDF に close-up annotation を統合するとき (ほか)
- `chalkboard-photo-archive.md` — 授業の板書をスマホで撮った写真を、 授業ごとの PDF にまとめて置き場所に保管し受講者に見せる仕組みを作る・回すとき (ほか)
- `erad-submission.md` — e-Rad 経由で研究費 (JST・科研費・財団等) に応募するとき
- `exam-grading-return.md` — 紙で実施した小テスト・試験の解答用紙を写真から採点して返すとき (ほか)
- `form-case-pipeline.md` — 同じ様式 (申請書・請求書・届) を人や回ごとに何度も出す作業を仕組みにするとき (ほか)
- `hanko-digitization.md` — 押印 (ハンコ) のスマホ写真から書類合成用の透過 PNG (シャープな輪郭 + 自然なかすれ + 写真由来の色 + 複数バリアント) を作るとき (ほか)
- `indico-abstract-submission.md` — Indico (CERN 等) の会議に abstract 投稿・参加登録・支払いを進めるとき、会議の実績やアカウント重複を確認するとき (ほか)
- `jps-talk-submission.md` — 日本物理学会 (JPS) 年次大会の一般講演を申し込むとき (ほか)
- `media-transcription-ledger.md` — 定期的に届く画像 stream (板書写真・スキャン書類・写真メモ) を SoT 化する仕組みを設計するとき (ほか)
- `music-transcription.md` — 音楽の録音から五線譜・TAB・MusicXML・MIDIを作るとき、または機械採譜の音高・発音・拍節・運指を検証するとき
- `office-automation-principles.md` — 新しい様式・slug の無い罠に当たったとき (考え方の原則編)
- `office-automation.md` — 研究費/教務/学術様式の xlsx/docx を機械で fill するとき (罠の症例集)
- `office-files.md` — Office file (Excel/Word/PDF/PowerPoint) 仕事に入るとき最初に開く入口
- `personal-import-food.md` — 海外の食品を個人用に買って日本へ送ってもらう前 (届出・検疫・税がかかるか) (ほか)
- `photographed-document-transcription.md` — スキャナを通していない「撮っただけ」 の紙 (手書きの提出物・ノート・書類) を大量にモデルで読んで構造化するとき (ほか)
- `podcast-audio-finishing.md` — 収録を配信用の音声ファイルに仕上げるとき (ジングルを付ける・音量を揃える・書き出す) (ほか)
- `podcast-distribution.md` — ポッドキャストを RSS で各配信先 (Spotify / Apple Podcasts / Amazon Music / YouTube) に登録するとき (ほか)
- `scanned-book-survey.md` — 他人から共有された書籍スキャン PDF の束 (自炊 PDF・参考書の束) を、書誌・刷り色・関連箇所で棚卸しするとき (ほか)
- `tts-review.md` — 長文ドキュメント (提案書・原稿・メール draft 等) を音声読み上げで校正したいとき

## メール

- `email-surface-pattern.md` — 重要送信者・ML topic の見落とし防止 surface を設計するとき (ほか)
- `gmail-mcp-multiaccount.md` — 複数 Gmail アカウントを Claude Code の MCP として繋ぎたいとき (ほか)
- `gmail-sending.md` — Gmail でメールを送信する経路・MIME 実装を選ぶとき
- `japanese-email-honorifics.md` — 日本語メールで敬称 (様 / 皆様 / さん) を書くとき (ほか)
- `mail-thread-ledger.md` — mail を YAML の台帳に記録する道具を入れる・使うとき (ほか)
- `ml-forward-judgment.md` — ML forward された依頼メールを inbox 化するとき
- `research-email.md` — 研究メールのスレッド記録・分類・アウトリーチ、または学内事務への事実回答・規程照会を書くとき (ほか)

## 論文・発表・研究文書

- `beamer-slides.md` — Beamer/metropolis または編集可能な PPTX / Keynote で研究スライドを作る・直すとき (ほか)
- `edit-intent-record.md` — 決めた直しの一覧どおりに、 AI に原稿・ノートを書き直させる依頼を書くとき (どこをなぜ変えたかを後で追えるように) (ほか)
- `giving-talks.md` — 講演・セミナー・発表の準備をするとき (ほか)
- `kakenhi-proposal.md` — 科研費の研究計画調書 (基盤・挑戦的研究・若手等) を書く/直す/Web 入力するとき (ほか)
- `keynote-slide-structure.md` — Keynote のスライドを組む・直すとき、 白い台紙と図や囲みの四角と字を 1 つのグループにするとき (ほか)
- `latex.md` — LaTeX を含むリポで作業するとき (ほか)
- `manuscript-claim-ownership.md` — AI agent (Claude / Codex / 他 vendor / sub-agent / 無人 worker) が原稿 (.tex) の表題・概要・序論・結論・数式に触れる前 (ほか)
- `manuscript-value-triage.md` — 他人 (共同研究者・学生) の投稿前 draft や自分の原稿を「価値」 で読む時 (ほか)
- `matplotlib-3d-illustrations.md` — matplotlib の 3D (mplot3d) で半透明の模式イラスト (平面波・波束・濃度場などスライド/論文の概念図) を描くとき
- `matplotlib-figure-qa.md` — matplotlib で図 (論文・研究費調書・発表スライド・様式) を生成する script を書く/直すとき (ほか)
- `novelty-comparison.md` — 議論・研究ノート・原稿・返答書で「既知」「先行研究から導ける」「新しい」 と言う前 (ほか)
- `overleaf-integration.md` — Overleaf↔GitHub 連携 repo を設定・sync するとき
- `paper-audit.md` — 論文 merger 等の構造 issue を体系 audit するとき (ほか)
- `paper-submission.md` — 論文投稿ポータル (ScholarOne / Editorial Manager / arXiv) へ submit するとき (ほか)
- `peer-review-workflow.md` — referee・審査委員として他者の paper / 申請書を評価するとき
- `rebuttal-letter.md` — referee report への point-by-point 返信を書くとき (ほか)
- `tenki-submission.md` — 日本気象学会の機関誌「天気」への投稿を準備するとき
- `tikz-pgfplots.md` — TikZ / pgfplots を含む LaTeX project で図を作るとき
- `writing-discipline.md` — AI が文章を書く・直すとき常時 (論文・研究ノート・報告書・メール・README・chat・code の docstring と図のラベルまで) (ほか)

## macOS

- `claude-app-cwd-pin.md` — Claude.app の folder picker 起点固定 (launchd) を設定・解除するとき
- `clipboard-cleaner.md` — PDF コピー由来の段落内改行・RTF 書式をクリップボードで整形したいとき
- `launchd-cloudstorage-tcc.md` — launchd agent が ~/Library/CloudStorage/ 配下を読む script を書く前
- `macos-app-crash-triage.md` — macOS で「(アプリ) が予期しない理由で終了しました」 が出たとき (ほか)
- `macos-calendar-write.md` — macOS Calendar.app 上の iCloud (または CalDAV / local) 所有 calendar に AppleScript / osascript で event を書き込もうとする前 (ほか)
- `macos-claude-app-context-window.md` — Claude for Mac (desktop / Code タブ) の窓が 1M のはずなのに 40万付近で圧縮される・「コンテキスト」 の欄の上限が 40万と出るとき (ほか)
- `macos-claude-app-notifications.md` — Claude for Mac (desktop / Code タブ) の通知音が鳴らない・通知が来ないとき (ほか)
- `macos-claude-app-pty-leak.md` — macOS で forkpty: Device not configured が出たとき
- `macos-claude-app-thinking-display.md` — Claude for Mac (desktop / Code タブ) で思考 (thinking) の要約が画面に出ない・「考え中」 / 「思考」 の表示が見つからないとき (ほか)
- `macos-claude-code-tcc-recurring-prompt.md` — Claude Code の App Management TCC dialog が繰り返し出るとき (ほか)
- `macos-clickable-notifications.md` — script や定期ジョブから macOS 通知を出す前 (ほか)
- `macos-cpu-arch.md` — 新しい Mac を立ち上げるとき (ほか)
- `macos-exec-policy-kill.md` — script や git hook の実行が SIGKILL で止まるとき (exit 137 / "Killed: 9" / git の "hook ... died of signal 9"。 しばらく走ってから止まったならメモリ不足の jetsam を先に = #jetsam-not-exec-policy) (ほか)
- `macos-filevault.md` — FileVault を入れるか決めるとき (ほか)
- `macos-gui-app-automation.md` — macOS の GUI app (Office / Pages / Keynote / Preview 等) を osascript・AppleScript・JXA で駆動する script を書く・直すとき (ほか)
- `macos-hdmi-external-display.md` — macOS で HDMI / USB-C 経由の外部ディスプレイ・テレビ・プロジェクター・会場 AV 設備を接続したのに画面が出ないとき (ほか)
- `macos-ime-ascii-layout.md` — macOS で直接入力と IME のキー配列を分けたいとき (ほか)
- `macos-notification-db.md` — API を持たないアプリ (個人向けメッセンジャー・業務アプリ) で「届いたものを読む」 機械経路が要るとき (ほか)
- `macos-post-update-slowdown.md` — macOS update 直後に体感が重いとき (ほか)
- `macos-side-by-side-app-migration.md` — macOS で「新しいバージョンを使用」「旧版は削除できます」等が繰り返し出るとき (ほか)
- `macos-tahoe-wallpaper.md` — macOS Tahoe (26.x) で wallpaper 変更を script/CLI/API から自動化しようとする前 (ほか)
- `shell-env.md` — PATH 消失・shell 環境変数まわりを触るとき (ほか)

## 研究ドメイン

- `cold-eyes-isolation.md` — cold-eyes / 盲検 review を別 session に投げる前 (ほか)
- `collaborators.md` — 共同研究者 DB (collaborators.yaml) を作成・更新するとき
- `conference-candidate-search.md` — 「次はどの会議で話すか」 を決めるために候補を洗い出すとき (ほか)
- `delegated-work-packages.md` — 数か月の解析・調査を、 共同研究者・学生とその AI に実行してもらう形に分けて頼むとき (ほか)
- `dirac-conventions.md` — Dirac 行列・計量の規約を教科書 (Peskin–Schroeder / Srednicki / Weinberg) の間で読み替えるとき (ほか)
- `physics-notes.md` — 物理・数理ノートを書くとき (ほか)
- `physics-verification-cycle.md` — 論文・研究ノートの主張を機械検査で守る体制を組むとき (ほか)
- `scientific-computing.md` — 数値解析・科学計算 code を書くとき、閉形式の成立範囲や研究スクリプトの正本・索引を整えるとき (ほか)
- `value-defense.md` — AI か査読者に「既知」「当たり前」「意義が小さい」 と言われて、 仕事の題・序論・主張を変えようとする前 (ほか)
- `verification-cycle-ops.md` — 検証サイクルを session を越えて回し続ける仕組みを設計・運用・診断するとき
- `wolfram-scripting.md` — wolframscript を書く・debug するとき (ほか)

## Web・公開プラットフォーム

- `academic-program-verification.md` — 研究者向けの割引・無償プログラム (AI ベンダーの academic plan 等) に申請するとき (ほか)
- `android-chromium-remote-debug.md` — Android 実機の Brave/Chrome を remote debug (WiFi ADB + CDP) するとき
- `campussquare.md` — 大学の教務システム CampusSquare for WEB (シラバス・履修者名簿・成績登録) を読む・扱うとき (ほか)
- `consumer-review-posting.md` — 宿・店・サービスの口コミ (レビュー) を本人の代わりに起草して投稿先を選ぶとき (ほか)
- `flight-search.md` — 航空券の候補を調べて比べる表を作るとき (内蔵 Browser pane で比較サイト・航空会社サイトを読む) (ほか)
- `google-forms-automation.md` — Google Forms の自動化・prefill・回答提出を扱うとき (ほか)
- `google-url.md` — Google サービスの URL をチャットや文書に書くとき
- `inline-svg-illustration.md` — サイトのロゴ・アイコン・挿絵を SVG のコードで描くとき (ほか)
- `paste-destined-plain-text.md` — Claude が書いた文面 / コマンドを user が手で貼り付けて実行・投稿する workflow を設計・実行するとき (ほか)
- `prototype-feedback.md` — 外部からウェブアプリ・制作物・企画等の試用とコメントを頼まれ、スクリーンショット・QR・一時URLから実物を確認して返却文面を作るとき
- `researchmap.md` — researchmap (researchmap.jp、JST の研究者業績 DB) の閲覧・入力・自動化を扱うとき (業績調査シーズンの一括入力、論文・講演の登録代行、公開 API での確認)
- `static-site-form-backend.md` — 静的サイト (GitHub Pages 等) に投稿フォーム・お便り欄・問い合わせ欄を置くとき (ほか)
- `substack.md` — Substack 記事の入稿・notes/コメント回収をするとき (ほか)
- `ui-toggle-convention.md` — UI panel 内の toggle group を設計するとき
- `web-form-automation.md` — 過負荷・レガシー・validation の噛み合わない web サイトの入力フォームを browser automation (Chrome MCP 等) で代行するとき
- `web-map-projections.md` — d3-geo / Natural Earth で世界地図ビューア (図法切替・中央経線回転・国境・国名・拡大) を作る・直すとき
- `web-tools.md` — WebSearch / WebFetch / browser 自動化の信頼性を判断するとき (ほか)
- `webgl-f32-numerics.md` — WebGL / GLSL shader で物理量を f32 で計算するとき (ほか)
- `zenn.md` — Zenn.dev 記事を執筆・入稿するとき

## エンジニアリング一般

- `agent-rule-ownership.md` — agent が規則・禁止・必須手順を適用外と判断する前、規則や検査の配線・例外を変更する前、規則との衝突を理由に別経路を選ぶ前、本人の求めを断る前と作業を本人に戻す前
- `batch-text-edits.md` — 同一 file に 3 箇所以上の text 置換をまとめて当てるとき (ほか)
- `calendar-conflict-detection.md` — 予定の重なり (ダブルブッキング) を機械で先に警告する仕組みを作る・直すとき (ほか)
- `confidential-repo-boundary.md` — 機密を持つ repo と remote を持つ repo の境界を機械で守るとき — 暗号化を入れる前 (ほか)
- `data-pipeline-automation.md` — 下流自動化 (build / mirror / template render) を伴うデータ管理をするとき (ほか)
- `debugging-discipline.md` — bug fix を提案する前 (ほか)
- `discord-bot.md` — Discord Bot を運用・実装するとき (ほか)
- `downloaded-file-scan.md` — ネットから落とした file (browser で取得した PDF・zip・Office・script、 メールの添付、 curl / wget の取得物) を repo や作業 dir に取り込む前 (ほか)
- `dropbox-api-access.md` — Dropbox をプログラムから操作したいとき (共有リンク発行・metadata・upload) (ほか)
- `dropbox-placeholder-diagnosis.md` — Dropbox 配下の file が 0 byte に見えたとき (ほか)
- `dropbox-refs.md` — 共同 PDF を Dropbox に置いてリポから symlink 参照するとき (ほか)
- `expensive-intermediate-artifacts.md` — 5 分以上かかる生成物の出力先を決めるとき (ほか)
- `garoon.md` — Cybozu Garoon (サイボウズ Garoon) の掲示板・ファイル管理・ポータルを読む/探すとき (ほか)
- `github-security-automation.md` — repo の Dependabot/CodeQL/Semgrep baseline や Dependabot PR を扱うとき (ほか)
- `google-api-direct-access.md` — Google API を Python から直接叩く setup をするとき (ほか)
- `google-classroom-api.md` — Google Classroom をプログラムから操作するとき (クラスの作成・名簿からの招待・お知らせや課題の投稿・提出の読み取り) (ほか)
- `identity-in-config.md` — config file に ID/PII (Discord ID 等) を置く設計をするとき (ほか)
- `install-failures.md` — brew install を試行する前後 (ほか)
- `jma-obsdl-download.md` — 気象庁の過去観測データ (時別値・日別値等) をスクリプトで一括取得したいとき
- `leaked-password-triage.md` — 使っているサービスから会員情報の流出 (やその疑い) を知らされたとき (パスワードが含まれるか・自分の分が含まれるかが未確定でも) (ほか)
- `passkey-cross-device.md` — パスキーでしか入れないサービスに別の端末 (スマホ・別の PC) から入れないとき (ほか)
- `public-page-watch.md` — 「いつ変わるか分からないが、 変わったらすぐ動く」 公開ページの告知 (受付の再開・募集の開始・日程の変更・議事の結果) を待つとき (ほか)
- `python-env.md` — 計算・検算を Python で回す repo を新しい機械・clone・OS (macOS / Linux / WSL / Windows / CI / Docker) で始めるとき (ほか)
- `repo-history-growth.md` — build した PDF・図・様式の出力を commit しようとするとき (ほか)
- `secret-handoff.md` — secret を user から受け取る・別マシンへ運ぶとき (ほか)
- `semgrep-ci.md` — Semgrep を CI で運用する・finding を読む/消す・false positive を nosemgrep 注記するとき
- `sensitive-data-pass-through.md` — 受信した URL / file を別 recipient に forward する前
- `shared-repo.md` — 共同編集者がいるリポで作業するとき (ほか)
- `shell-multibyte-truncation.md` — shell で多バイト文字列を truncate・加工するとき (ほか)
- `windows-msys.md` — Windows (Git Bash / MSYS) 上で本リポの script・hook を動かす / 移植性のある shell・Python を書くとき
- `yaml-hazards.md` — YAML を読む・書く・新規 data file の形式 (yaml/toml/json) を選ぶ・yamllint を設定するとき
- `zoom-meetings.md` — Zoom のミーティングを script から作る・設定を読む経路を用意するとき (ほか)
