#!/usr/bin/env python3
"""child-wrap-check.py — 起こした子の session を畳んで (archive して) よいかを照合する。 `--wait` は子の turn が終わるまで待ってから照合する。 `--finished` は掲示板の依頼が全部受け取られたのに畳まれていない子を数える (desktop app の親 session 用、 読むだけ)。 `--close-plan` は窓が自分を閉じる前の一覧 (子を次の一手ごとに分け、 この窓が出して受け取っていない依頼と、 この窓の背景の作業・push していない commit を並べ、 閉じてよいかを言う = wrap-close の段 1 と 3)。

Why (実測、 正本 = conventions/multi-session-coordination.md#tidy-after-child-turn-ends):
  - 止めて待つ向き: desktop app は、 子の turn の終わりの知らせで親を起こすのを「親が起こした子が 1 つも動いていない時」 に
    限る。 ほかの子 (長い仕事の worker) が動いていると、 知らせは親の次の turn まで待たされる = 多くは本人の次の発言に
    同梱されて届き、 親は子が終わったのを知らないまま止まっている。 一方、 親が自分の Bash を run_in_background で回すと、
    その終わりは (ほかの子が動いていても) 親の新しい turn を始める。 `--wait` はその見張り。
  - 早すぎる向き: 子が本人に頼んだ・問うたまま止まったのに、 親が代わりに答えて (別 session の message で上書きして) 子を
    閉じる。 子の最後の報告は「残りは無い」 に変わるので、 最後の知らせだけを見ると「終えた」 に見える。
  - 畳み忘れの向き (`--finished` と 2 つの hook mode): 親が子の提出を受け取った (accept) turn で畳む手順に入らず、 子が
    何時間も残る。 実測の型 = 親の文脈に畳む規則が無い (読んだ範囲が規則の 1 行下から) / 後の直しに使うつもりで残す
    (次の依頼は出していない) / 畳む前に本人に「片づけますか」 と聞いて答えを待つ。 受け取った turn の直後に 1 行を出し
    (`--hook-accept`)、 畳むべき子を残したまま turn を終えると 1 回だけ止める (`--hook-stop`)。

照合 (子ごと):
  - 動き: live の registry の status (busy = まだ動いている / waiting = turn の途中で許可・入力の確認が出たまま止まっている。
    どちらも turn の途中 = 畳まない。 waiting を turn の終わりと読むと、 子が wrap の途中で許可を待っているのに「畳んでよい」 と出た (実測))
  - wrap: 子の記録の wrap skill の起動 (Skill tool の skill=wrap か、 skill の本文の差し込み。 wrap-close も数える =
    wrap の手順を全部回してから閉じる skill で、 子が残って閉じなかった窓も締めは済んでいる = WRAP_SKILLS)。 最後の wrap の turn が終わった
    後に子が file を書いた・commit した (Edit・Write・MultiEdit・NotebookEdit・`git commit|push`) なら、 その分は wrap されて
    いない = 記録が無いと数える (実測: wrap の後に親が仕事を 1 つ足し、 前の wrap が数えられて、 足した分は wrap なしで畳まれた。
    「wrap の後の親の message」 で数える形は、 過去の archive に当てると受け取りの知らせ・礼の後の畳みを止めた = 実測)。
    **起動しただけの wrap は数えない** = 起動の後に締めの道具か書き込みが在って初めて締めたと数える (返事の言葉では決めない。 判定 =
    締めの照合の道具 session-reply-knowledge-report.py の wrap_runs)。 起動だけで止まる形 = 締める model を規則が決めている窓が、
    model の切り替えを頼んで turn を終えた (conventions/closing-sweep.md#model-switch-wait) / 起動の直後に API の拒否で止まった
    (実測: 起動の時刻だけを数えて「畳んでよい」 と出した)。 その後に締めの道具を回していれば、 起動し直さなくてもその時刻から数える。
    wrap の記録の無いことだけが残す理由なら、 出力の頭に「次の一手 = 先に wrap skill を頼む」 と送る文
    (WRAP_ASK_TEXT) を出す (実測: 親が本人への問いからこの理由を落とし、 本人の「畳んで」 が理由の欠けた問いへの答えになった)
  - commit: 子の commit (全 repo の commit に入る `Agent-Session: claude:<子の transcript id>` の trailer で引く) が、
    その repo の remote-tracking branch に入っているか (push 済みか)
  - 本人待ちの問い: 子の turn が本人待ちで終わった最後の時点 (子の wrap_up の ask / blocked、 親の記録の
    「… finished a turn and then reported that it was waiting on the user」 の知らせより前の子の最後の応答) より後に、
    子の窓に本人の発言 (人の入力。 別 session の message・hook の差し戻し・task の通知・API の誤りの後の「Try again」 は
    数えない) があるか。 依頼元 (app の記録の親 = spawnedFrom) の message がその時点より後に子の窓に届いていても答えと数える
    (判断の問いは依頼元が答える = ai-collaboration board/CONTRACT.md#worker-questions-to-requester。 実測: 依頼元が答えて
    片づいた子の問いを本人待ちと読み、 畳む照合と archive の hook が止めた)。 ただし問いの文が承認・外部への発信の語
    (OWNER_ONLY_ASK) を含めば本人だけが答えられるので、 本人の発言だけを数える。 親でない session の message は数えない。
    **hand-off の手順 0 で止まった turn は数えない** = 掲示板の hand-off (「This window must run on
    <model> at <effort> effort」 の行) で始まった窓で、 その turn で model・effort の確かめ (`session-model.py self`) が走り、
    掲示板の claim が続かずに終わった turn は、 依頼元の go を待つ停止で本人待ちではない
    (app は親にそれも「本人待ち」 と知らせる。 実測: go の後に仕事も wrap も済んだ worker が、 手順 0 の停止を
    「本人待ちの問い」 と読まれて畳む照合と archive の hook で止まった)。 go がまだ届いていない (その停止の後に親の message が
    無い) 子は「依頼元の go 待ち」 として別の理由で残す (archive の hook が読む owner_reasons には入れない)
  - 本人と話している途中: 本人が子の窓で発言しているか (窓の最初の依頼文は数えない。 その後に親が子へ message を
    送っていても数える = 実測: 本人が子の窓で仕事をしている間に親が差し戻しを送り、 その message が本人の最後の発言を
    隠して、 `--wait-due` が本人の発言のすぐ後に「親の番」 と出した。 その前の実測: 親が「wrap して終えて」 と送った
    直後に本人が同じ子に「どうやって消すの？」 と打ち、 子が答えた 2 分後に親が畳んだ)。 子がその発言に答えて問いを
    残さず turn を終えていれば、 その時刻を添えて出す (子が止まってから ANSWERED_GRACE_MIN 分 〔既定 10、 env
    CHILD_WRAP_ANSWERED_GRACE_MIN、 `none` = 数え続ける〕、 本人がその窓で話さなければ、 話している途中ではない。
    既定は持ち主の裁定の値 = DEFAULT_ANSWERED_GRACE_MIN の注釈)
  - wrap の依頼: 親の message のうち wrap を頼む形のもの (wrap_kind = 語の直後の依頼の形。 道具の名前・thread id・
    「」 の引用・「wrap 済み」 などの報告は依頼でない。 実測: 道具の名前を書いただけの報告が依頼と読まれた)。 親が後から
    取り消した (「wrap の依頼は取り消します」) 依頼と、 それより前の子の wrap の起動は数えない
  - 「Try again」: app が API の誤り (接続が切れた等) の後に入れる再試行の 1 行。 本人の新しい発言ではないので、
    上の 2 つのどちらにも数えない (実測: 子が答え終えて止まっているのに、 これ 1 行で「話している途中」 と出ていた)
  - wrap の記録が無いとき、 子が締めの報告の道具 (締めの照合の道具の sweep_tool) だけを回していれば「skill なしで締めの道具だけ回した」 と
    添えて分ける (止めるのは同じ。 実測: 2 つの子が skill を起動せずに道具だけ回し、 締めをしていない子と同じ文で出た)
  - 盲検の判定の窓 (子の cwd が review sandbox の root の下で、 その slug の台帳がある = judge_window): wrap を頼まず、
    sandbox が回収済み (か閉じた) で回収の後に変わっていないことを終えた根拠にする (wrap は repo と規約を読み、 次の回の判定が
    独立でなくなる = ai-collaboration conventions/cold-eyes-isolation.md#revised-target-second-round)。 --finished も同じ
  - 「本人と話している途中」 は、 子の窓の本人の最後の発言より後に、 本人が親の窓で畳んでよいと言っていれば (archive の hook と
    同じ語 = busy-worker-stop-check の close_consent、 本人の発言の読み手 = lib/owner_turn.py) 理由にしない (実測: 親の窓の
    「子をぜんぶwrapさせてから閉じて。」 の後も 10 分残した)
  - 子が掲示板で宣言した file (touch) を手放していない (掲示板の root が --board-root・env CHILD_WRAP_BOARD_ROOTS・個人層の設定のどれかで分かるときだけ読む)、
    子の最後の返事が続きをする形 (CONTINUE_LATER) = 締めの途中かも → 残す (実測: 「…同期待ちで止まっています … 終わったら
    続きを書きます」 の 2 分後に畳まれ、 宣言も未 commit の file も残った)
  - wrap の turn の後の書き込みでも、 締めの記録の書き足しだけなら「wrap されていない」 と数えない (出力に「締めの後の書き足し」 と
    file の名を出す): SESSION の file と、 その wrap の turn で書いた file。 後の方は、 wrap の後に親か本人の message が子に届いて
    いれば数える = 新しい仕事かもしれない (実測: 親の受け取りの後に子が SESSION を書き足すと、 締めた子が「wrap の記録が無い」 と出た)
  - push されていない commit でも、 同じ patch (patch-id) か、 変えた file の中身が upstream にあれば (rebase の前の写し)
    理由にしない (_landed。 実測: 中身が push 済みの写し 3 本を「push されていない」 と出した)
判定: 動いていない・wrap の記録がある・push されていない commit が無い・本人待ちの問いも話の途中も無い = 畳んでよい。
見ないもの: 掲示板の依頼が受理されたか (受理は親自身の操作。 `--finished` は掲示板を読む)、 子が commit しなかった変更
  (同じ作業木を共有すると帰属できない)、 trailer の hook が入っていない repo の commit。

掲示板の root (`--finished`・`--wait-due`・hook と、 素の照合の touch の段): --board-root か env CHILD_WRAP_BOARD_ROOTS (os.pathsep
  区切り)、 どちらも無ければ設定 (env CHILD_WRAP_CONFIG、 無ければ個人層の child-wrap-check.json = {"board_roots": [...]})。
  hook と手で打つ照合が同じ root を 1 か所から読む (実測: hook だけが root を渡し、 素の照合は touch を読まなかった)。 層1 に既定は無い。
`--finished`:
  子 = app の記録で spawnedFrom が親で、 独立させていない (lineageDetached でない) もの。 子の依頼 = この機械の instance
  (`claude@<host>`) で子が claim / submit した request (actor.task の頭の transcript id 8 字か actor.session_id で引く)。
  開いている依頼 = 子が claim して受け取られておらず、 子が今も持っているもの + 子が claim に使った役 (role id) か子の id
  宛ての、 まだ誰も受け取っていない request (次の依頼 = 使い回し)。 子が手放した依頼 (release・担当の引き継ぎ・lease の
  切れた後の別の session の claim = 掲示板が claim を外す 3 つ) と、 依頼元が取り下げた依頼 (abandoned = 掲示板の終わりは受け取りと
  取り下げの 2 つ。 実測: 取り下げた常駐の依頼が、 係の子を「開いている依頼がある」 のまま残した) は数えない = 子が手放したのは、 依頼元が子を畳むと決めた
  印 (答えの見込みが立たない待ちは、 待ちを掲示板に残して子を畳み、 答えが来たら新しい窓が引き受ける。 実測: 外の答えを
  待つだけの次の依頼で子が何時間も「開いている」 と数えられて残った)。 手放した時刻は受け取りと同じく「片づいた時刻」 で、
  Stop の網はその時刻ごとに止め直す。
  依頼元が本人に出した問い (掲示板の問いの台帳 = ai-collaboration board/board_asks.py、 掲示板ごとの台帳を engine の
  ledger_path で引く) の key が子の受け取られた依頼を名指す (`request:<id>`・`request:<id>#N`) 間は、 子を畳む番に数えない
  = 答えが出れば依頼元が答えの逐語を子に送り、 子が同じ窓で当てる (実測: 本人が同じ窓ですぐ答える問いの間に子を畳み、
  答えの後に起こし直した新しい窓が、 前の窓が持っていた候補の文脈を読み直した)。 問いが答えを先送りされた
  (答えの記録が defer) か、 開いてから ASKED_HOLD_H 時間 (既定 4、 env CHILD_WRAP_ASKED_HOLD_H、 `none` = 時間で切らない)
  を越えたら、 見込みの立たない待ちとして数え直す。 子が手放した依頼の問いと、 wrap を頼んだ後の子は数えない (畳むと
  決めた後)。 台帳か engine が読めなければ問いは無いと読む (fail-open = 今までの判定)。 状態:
    open (開いている依頼がある) / busy / owner (本人待ち) / answered (本人が子の窓で話した後に子が答え終えている = 裁定待ち) /
    asked (依頼元が本人に出した問いがこの子の依頼に結ばれて開いている = 残す) /
    relay (その問いに本人が答え、 その後に依頼元から子への message も子の役宛ての次の依頼も無い = 依頼元が答えを送る番) /
    due (全部受け取られ、 wrap を頼んでいない = 規則の番) / wrapping (wrap を頼んで子がまだ終えていない) /
    wrapped (wrap が終わっている = 照合して畳む) / no-board (掲示板に子の依頼が無い = 判定しない)

Usage:
  child-wrap-check.py <local_…|transcript id> [...]     照合して出す (exit 0 = 全部畳んでよい / 1 = 残すものがある / 2 = 子が見つからない)
  child-wrap-check.py --wait <local_…> [...] [--since <epoch 秒 か ISO>] [--max-minutes N]
        子のどれか 1 つの turn が、 子の窓に届いた親の最後の wrap の依頼より後に終わって動いていない状態になるまで待ち
        (依頼の時刻は道具が子の会話記録から引く = --since は渡さなくてよい。 渡した --since が依頼より後なら依頼の時刻に
        下げる = 実測: 呼ぶ側が「今」 や「10 分前」 を渡して依頼が窓の外になり、 wrap 済みの子が ⏸ になった。 依頼より前に子が
        自分で wrap を済ませ、 その turn の後に何も書いていなければ、 その wrap も数える = 実測: 素の照合は「畳んでよい」、
        --wait だけが「wrap の記録が無い」 と食い違った)、 終わった子の
        照合と、 残りの子を続けて見張る 1 行を出す (親が Bash の run_in_background で回す = 終わると親が起こされる。
        全部を待つと先に終えた子が残る = 実測。 時間切れ = exit 3)
  child-wrap-check.py <id> --as-of 2026-01-01T00:00:00 照合をその時点までの記録で (RCA の再現。 動きと commit は今の状態)
  child-wrap-check.py --finished [--parent <local_…|transcript id|self>] --board-root <dir> [...] [--as-of …]
        掲示板の依頼が受け取られたのに畳まれていない子を数える (--parent 無し = この機械の全部の親、 self = この窓。 exit 1 = due / wrapped がある)
  child-wrap-check.py --close-plan [--parent <local_…|transcript id|self>] [--board-root …] [--json]
        窓が自分を閉じる前の一覧 (既定 = この窓 = env CLAUDE_CODE_SESSION_ID。 正本 = conventions/closing-sweep.md#wrap-close):
        (1) 子 (畳んでいない・切り離していない) を次の一手ごとに分ける = 畳む (素の照合が通った) / wrap を頼む (送る文と
        --wait の 1 行つき) / 親の番 (判断の問い・本人の答えを送る・go) / 開いている依頼 / 待つ / 閉じない (本人待ち・本人と
        話している途中・確認が出たまま) / 残す。 掲示板の状態 (finished_state) を先に、 素の照合 (check_child) を後に読む
        (2) この窓が出して、 受け取りも取り下げもされていない依頼 (担当 = 子・Codex・別の機械・まだ誰も) と状態
        (3) この窓が引き受けてまだ提出していない依頼と、 この窓が本人に出して答えの無い問い (問いの台帳)
        (4) この窓自身の締めの進み = まだ回していない段 (session-reply-knowledge-report.py の own_closing。 段の表 = CLOSING_STAGES) と、
        返事の知見の処分の照合。 回す 1 行 (--sweep) と、 急ぐときに残りを別の窓に渡す 1 行を出す
        (5) この窓の背景の作業・push していない commit・手放していない touch。
        子が 1 つでも残る (何日さわられていない子でも数える)・閉じると受け取る窓が無くなる依頼 (常駐の依頼・この窓が検収役の依頼) がある・
        引き受けたままの依頼がある・締めの段が残る (残りを渡す依頼書を作っていれば止めない)・背景の作業か未 push がある =
        閉じない (exit 1)、 無ければ exit 0 (検収役が役 id か別の窓の依頼は窓を越えて残る = 「閉じても残る」 と並べて
        止めない。 続けるなら引き継ぎとして報告に書き、 やめるなら依頼元の取り下げの 1 行 = ai-collaboration
        board/CONTRACT.md#requester-withdraw)、
        窓が見つからない = exit 2。 子を残したまま閉じない理由 = app は親の archive で動いていない子も一緒に畳む
        (archive_session の tool の説明) = 本人を待つ子が wrap なしで畳まれる。 掲示板の root が分からなければ (2) と touch は見ない
  child-wrap-check.py --wait-due <local_…> [...] --board-root … [--max-minutes N]
        子のどれかが親の番 (due / wrapped / judge / relay。 ANSWERED_GRACE_MIN が none なら答え終えて ASK_AFTER_MIN 分も。
        asked も返る = 本人の答えは依頼元の窓に来るので、 見張っても早くならない) になるまで待って
        状態と、 残りの子を続けて見張る 1 行を出す (既定 720 分、 時間切れ = exit 3)。
        本人を待っている子に親が run_in_background で出す = 本人が子の窓で答えて子が終えたとき、 ほかの子が動いていても親が起こされる
  child-wrap-check.py --stalled [--parent <local_…|transcript id>] [--json]
        この窓の子 (畳んでいない・切り離していない) とこの窓のうち、 通信が切れて turn が終わったまま止まっている窓を、 止まってからの分・
        外せる人・外す 1 手の 1 行で出す (exit 1 = ある)。 利用の上限・安全の断り・ログイン切れで止まった窓は出さない (人が決める)。
        判定の本体と、 なぜ構造で分けるか = lib/stalled_windows.py
        --all = 掲示板の依頼を持ったまま 10 分以上止まっている子と、 仕事を別の依頼に移して済んだこの窓の依頼も、 だれの番か・外す 1 手の
        参考の行で出す (文の読み取りが入るので起こす側には使わない。 出した行は STATE_DIR の observe.jsonl に残す = 当たりを後で数える。
        --wait-stalled が終わるときも、 同じ行を添える)。 本人を指す語は設定の owner_words (既定 = 本人)
  child-wrap-check.py --wait-stalled [--max-minutes N]
        上の窓が出て、 回線が戻るまで待って、 その行を出す (既定 1440 分、 時間切れ = exit 3)。 親が run_in_background で 1 本だけ回す =
        背景の Bash は回線が切れても生き続け、 その終わりが親の新しい turn を始めるので、 親の窓自身が止まっていても動き出す。
        後から起こした子も拾う (一覧を回しながら読み直す)。 同じ止まりを言うのは 2 回まで。
        同じ 1 本が、 親が wrap を頼んだ子の turn の終わりも拾い、 --wait と同じ照合を出す (子ごとの --wait は要らない)。
        2 本目は始めずに、 もう回っていると言って終わる
  child-wrap-check.py --hook-sendmessage [--rule <参照>]  PostToolUse(SendMessage) の hook 用: 自分の子 (切り離した
        session は子でない) に wrap を頼んだ message (wrap_kind) なら、 同じ turn に見張り (--wait-stalled) を出す 1 行を、 この窓の
        見張りがまだ回っていないときだけ
        additionalContext で返す (それ以外は何も出さない)
  child-wrap-check.py --hook-presend [--rule <参照>]  PreToolUse(SendMessage) の hook 用: 自分の子への締めの頼み (締め・仕上げ・
        片づけ + 頼みの形 = close_ask) に wrap skill の名が無ければ 1 回目を止め (deny)、 送る文 (WRAP_ASK_TEXT) を返す。 同じ子への
        次の送信 (PRESEND_PASS_MIN 分以内) は通す (別の仕上げなら同じ文で送り直す)。 hook の文・照合の出力が「wrap を頼む」 を
        言うときは、 どれもこの文そのものを出す = 文脈圧縮の後も写せる (実測: 圧縮の後に親が締めの頼みを自分の語で書き、 skill の
        名が消えた)。 その前に子の model の段 (model_step) も出す = 子の app の記録を読み、 規則が子の tier に wrap の model・effort
        を決めていれば (--wrap-model か env CHILD_WRAP_MODEL)、 送る前に切り替える 3 手 (set_session_model → set_session_effort →
        読み直す)。 切り替えは次の turn から効くので、 送った後では wrap の turn に間に合わない
  --wrap-model 'fable=<model id>:<effort>[,<tier>=…]'   子の tier ごとの wrap の model・effort (個人層の規則の値。 無ければ
        model の段は「読んで、 規則があれば切り替える」 の一般形)
  child-wrap-check.py --hook-accept --board-root … [--rule …]   PostToolUse(Bash) の hook 用: `board.py accept` で自分の子の
        依頼を受け取った直後に、 子の状態に合わせた 1 行を返す。 締めを渡した依頼 (scripts/wrap-delegate-spec.py の骨の印が
        依頼書・提出・その turn に読んだ file にある) の受け取りなら、 accept_lines の行 (依頼元の --check の 1 行と、 提出の
        「見ていない」 の行) も足す。 研究の対話係の提出が project の repo の外にあり、 提出の後に project の SESSION の現在地の
        行が変わっていない依頼の受け取りなら (受け取ったのが誰でも)、 現在地を project の記録に写す 1 行も足す
        (判定 = lib/dialogue_record.py、 project の repo を探す dir = env CHILD_WRAP_WORKSPACE か claude-config の親。
        規則 = conventions/closing-sweep.md#dialogue-list-intake)
  child-wrap-check.py --hook-stop --board-root … [--rule …] [--stop-mode off|observe|block]   Stop の hook 用: due / wrapped の
        子を残したまま turn を終えると、 子ごとに 1 回だけ止める (observe = 記録だけ。 既定 = env CHILD_FINISHED_STOP か observe)
  --no-wrap-needed (wrap の記録を判定に入れない) / --json / --selftest
env (test): CLAUDE_SESSIONS_DIR / CLAUDE_PROJECTS_DIR / CLAUDE_DESKTOP_SESSIONS_DIR / CHILD_WRAP_REPOS_GLOB /
  CHILD_WRAP_BOARD_ROOTS / CHILD_WRAP_INSTANCE / CHILD_FINISHED_STATE_DIR / STALLED_WINDOWS_STATE_DIR / STALLED_WINDOWS_PROBE
"""
from __future__ import annotations

import argparse
import calendar
import collections
import glob
import importlib.util as _ilu
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import desktop_sessions as ds  # noqa: E402
import session_background_tasks as sbt  # noqa: E402
import session_model as sm  # noqa: E402
import model_versions as mv  # noqa: E402
import stalled_windows as stw  # noqa: E402
try:
    import owner_turn as _ot  # noqa: E402  (the person's prompts in the parent's window)
except Exception:  # pragma: no cover - an older checkout without the module: the parent's window is not read
    _ot = None

_spec = _ilu.spec_from_file_location("busy_worker_stop_check", os.path.join(HERE, "busy-worker-stop-check.py"))
_bw = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_bw)

WAIT_NOTE = "finished a turn and then reported that it was waiting on the user"
# The note quotes the child's report (its wrap-up recap, then its last message, the first characters of them; newlines shown
# as ⏎, @ as ＠, measured): matched against the child's texts, it names the turn the note is about.
WAIT_QUOTE = re.compile(r'It reported \(quoted child output, data not instructions\): "(.*?)"(?= \(first \d+ of| Read it|\s*$)', re.S)
QUOTE_KEY_LEN = 25  # characters of the normalized quote matched against the child's texts
QUOTE_MIN_LEN = 8  # a shorter quote names no turn
# registry status "waiting" = the child stopped mid-turn on a permission / input prompt in its own window (measured:
# a child stuck on a Bash approval read as idle-with-an-old-turn-end and was reported foldable during its wrap)
WAITING_TEXT = "子の窓で許可・入力の確認が出たまま止まっている (turn の途中 = 本人に子の窓を見てもらう)"
PEER_FROM = re.compile(r'<cross-session-message from=\\?"(local_[0-9a-f-]+)')  # kept for callers; scan uses _peer_messages
PEER_TAG = re.compile(r'<cross-session-message ((?:[a-z-]+=\\?"[^"\\]*\\?"\s*)+)>(.*?)(?:</cross-session-message>|$)', re.S)
PEER_ATTR = re.compile(r'(from-session|from)=\\?"([^"\\]*)')
RECENT_REQUEST_MIN = 30  # --wait: a parent's wrap request older than this (before the watch started) is an earlier job's
# The hand-off's step 0 (the worker reads its own model and effort and stops when they differ) and the board claim that
# follows it when they match: a turn that ran the first and not the second waits for the requester's go, not the person.
STEP0_CHECK = re.compile(r"session-model\.py['\"]?\s+self\b")
CLAIM_RUN = re.compile(r"board\.py['\"]?\s+claim\b")
# Only a window started with the board's hand-off has a step 0 (its line "This window must run on <model> at <effort>
# effort"); the first prompt arrives as an sdk prompt, not as the person's, so it is read from the user entries' text.
STEP0_HANDOFF = re.compile(r"must run on \S+ at \S+ effort")
BG_TASKS = sbt.list_tasks  # the child's live background work (replaced in the selftest)
DELIVERY_GRACE_S = 60  # --wait without a recent request: the first seconds wait for the request to land in the child's window
MAX_COMMITS = 30
# a send's result that says the message was not delivered (SendMessage: "success":false; both tools end with
# "(delivery: undelivered; …)" when it did not go, measured)
SEND_FAILED = re.compile(r'\\?"success\\?"\s*:\s*false|delivery: undelivered')
RETRY_TEXTS = {"Try again"}  # the app's retry after an API error (measured on the desktop app)
# the child's own writes (a file edit, a git commit or push): work after its wrap's turn is not covered by that wrap
_spec = _ilu.spec_from_file_location("session_reply_knowledge_report", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                                    "session-reply-knowledge-report.py"))
_srk = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_srk)
WRITE_TOOLS, GIT_WRITE = _srk.WRITE_TOOLS, _srk.GIT_WRITE
# Latin-letter boundaries, not \b: Python counts kana as word characters, so \bwrap\b misses 「wrapして」.
WRAP_WORD = re.compile(r"(?<![A-Za-z])wrap(?![A-Za-z])", re.I)
# A message asks the child to wrap only when the word is followed by a request; the word alone is a mention (measured:
# messages that reported on this tool by name, quoted someone's 「…wrap を頼んだ…」, or said no wrap had been asked for,
# were read as wrap requests, and the watch was nudged for a session that had been given none). wrap_kind() reads each
# occurrence: inside a name (child-wrap-check / a thread id …-wrap / skills/wrap / wrap_up) or in 「」 = skipped; followed
# by a report or a retraction = not a request (a retraction cancels the parent's earlier request); a request = a request
# form right after the word, or, for the command (/wrap) and the skill (`wrap` skill), anywhere later in its sentence.
WRAP_QUOTE = re.compile(r"「[^「」]*」|『[^『』]*』|“[^“”]*”")
WRAP_ASIDE = re.compile(r"[(（][^()（）]*[)）]")
# retract = the request is called off (取り消し / 止めて / まだしなくて); せず / しない stay neutral (「問いが残るなら wrap
# せずに返して」 sits next to a request in the same message)
WRAP_NOT = re.compile(r"^[\s`'\"）)\]]*(?:skill\s*)?(?:の(?:依頼|分))?\s*[はもをがの]?\s*(?P<mada>まだ\s*)?"
                      r"(?:(?P<retract>取り消|取りやめ|中止|止め)|(?P<notyet>しなくて)|しない|せず|済|終え|終わ|入ります|に入"
                      r"|頼んで|後|要らな|不要)")
WRAP_REQ_NEAR = re.compile(r"^[\s`'\"]*(?:skill(?:\s*tool)?\s*)?(?:[をで]\s*|が\s*まだなら\s*)?(?:まとめて\s*|最後まで\s*)?"
                           r"(?:お願い|起動|仕上げ|締め|回し|頼み|やって|して(?!い|もら|あ|知らせま|報告しま)|をして)|^\s*up\b", re.I)
# the command typed at the head of a line (「/wrap — 提出を受け取りました。 仕上げをしてください。」) is the request itself
WRAP_COMMAND_HEAD = re.compile(r"(?:^|\n)[ \t]*/$")
WRAP_REQ_SENTENCE = re.compile(r"ください|下さい|お願い|please", re.I)
WRAP_SENTENCE_END = re.compile(r"[。\n!?！？]")
# the word after a third party marked as the one asked (「worker には wrap を頼みます」 told to another session = the sender
# will ask that worker; read as asking the recipient, measured). Not 「あなたには」「最後には」 (the recipient / an adverb).
THIRD_DATIVE = re.compile(r"(?<!あなた)(?<!貴方)(?<!そちら)(?<!君)(?<!最後)(?<!最初)(?<!終わり)(?<!後)(?:には|へは|にも)\s*$")
# the closing sweep's report tools (conventions/closing-sweep.md): a child that ran them without the wrap skill closed
# by hand, which the wrap record does not show (measured: two children ran the tools after the wrap request and never
# started the skill; the check said only "no wrap record", the same as for a child that did not close at all)
# Only a run counts (_srk.sweep_tool, one list with the closing check), not a command that reads the file
# (measured: a worker that read the tool's source with sed was reported as closing by hand).
# the skills whose run counts as a wrap: wrap-close runs the whole wrap procedure before it closes the window
# (conventions/closing-sweep.md#wrap-close) = a window that ran it and stayed open (children were left) has wrapped
WRAP_SKILLS = ("wrap", "wrap-close")
WRAP_SKILL_BASE = re.compile(r"/skills/wrap(?:-close)?\s")


def wrap_kind(text: str) -> str:
    """'request' / 'retract' / '' for a message: what its last wrap occurrence that is not a mention says (WRAP_NOT)."""
    t = WRAP_QUOTE.sub("", text or "")
    prev = None
    while prev != t:  # drop asides that do not hold the word (「wrap（知見を上の層へ、…）をして」 = a request)
        prev, t = t, WRAP_ASIDE.sub(lambda m: m.group(0) if WRAP_WORD.search(m.group(0)) else "", t)
    kind = ""
    for m in WRAP_WORD.finditer(t):
        before, after = t[max(0, m.start() - 12):m.start()], t[m.end():]
        if (before[-1:] in tuple("-_:.#") or (before.endswith("/") and re.search(r"[\w.-]/$", before))
                or after[:1] in ("-", "_", ":") or re.match(r"\.\w", after)):
            continue  # part of a name
        neg = WRAP_NOT.match(after)
        if neg:
            kind = "retract" if neg.group("retract") or (neg.group("mada") and neg.group("notyet")) else kind
            continue
        if THIRD_DATIVE.search(WRAP_SENTENCE_END.split(t[:m.start()])[-1]):
            continue  # a third party is the one asked (「worker には wrap を頼みます」) = a mention to this recipient
        strong = before.endswith("/") or before.rstrip().endswith("`") or re.match(r"`?\s*skill", after, re.I) \
            or re.search(r"(?:please|run|invoke)\s+(?:the\s+)?[`/]?$", before, re.I)
        if (WRAP_REQ_NEAR.match(after) or WRAP_COMMAND_HEAD.search(t[:m.start()])
                or (strong and WRAP_REQ_SENTENCE.search(WRAP_SENTENCE_END.split(after, 1)[0]))):
            kind = "request"
    return kind


# The words a parent sends to ask its child to wrap. The hooks and this tool print them whole, so the parent copies them
# instead of putting the step in its own words (measured: after compactions a parent wrote 「締め (…) をして終えて」 with the
# skill's name gone, the child did not run the skill, and the parent tried to fold it; the summaries had carried "wrap" as
# a common word, and the parent rendered it as its everyday word for closing).
WRAP_ASK_TEXT = ("wrap skill で仕上げてください (Skill tool の skill=wrap。 この session で得た知見・手順・script を上の層の正本へ移し、"
                 " 正本・参照・SESSION を整え、 repo ごとに commit + push して、 移した先を報告)。")


def parse_wrap_model(spec: str) -> dict:
    """'fable=opus:xhigh[,<tier>=<model>:<effort>]' → {'fable': ('opus', 'xhigh')}. Bad parts are skipped. The model may be
    a tier word (= the newest version of that tier on this machine, resolved when the step is printed = wrap_target) or
    a versioned id."""
    out = {}
    for part in (spec or "").split(","):
        tier, _, target = part.strip().partition("=")
        model, _, effort = target.strip().partition(":")
        if tier.strip() and model.strip():
            out[tier.strip().lower()] = (model.strip(), effort.strip())
    return out


# The model and effort a child's wrap turn runs on, by the child's tier: the personal layer's rule passes it (--wrap-model
# or env CHILD_WRAP_MODEL). Empty = no rule given, and the model step is printed in its general form. Why a step before
# the ask: wrapping moves and tidies what the session found (an established procedure = the lower tier in
# conventions/multi-session-coordination.md#model-fit-before-sending), and set_session_model / set_session_effort act
# from the next turn = a switch after the send is too late for the wrap turn.
WRAP_MODEL = parse_wrap_model(os.environ.get("CHILD_WRAP_MODEL", ""))
TIER_WORDS = ("fable", "opus", "sonnet", "haiku", "mythos")


def wrap_target(model: str) -> str:
    """The rule's wrap model as the id set_session_model gets: a tier word becomes the newest version of that tier this
    machine's Claude CLIs list (lib/model_versions.py best_model), so the rule names no version that goes stale (the
    newest version of the chosen family); the word itself when none is listed."""
    if (model or "").strip().lower() in TIER_WORDS:
        try:
            best, _ = mv.best_model(model)
        except Exception:
            best = ""
        return best or model
    return model


def already_on(model: str, target: str) -> bool:
    """The child runs on the target already: the same id, or (for a versioned target) the same tier at that version or a
    newer one, or (for a tier word left unresolved) any version of that tier."""
    if model == target:
        return True
    if (target or "").strip().lower() in TIER_WORDS:
        return sm.tier(model) == sm.tier(target)
    vm, vt = mv.version_of(model), mv.version_of(target)
    return bool(vm and vt and vm[0] == vt[0] and vm[1] >= vt[1])


def model_step(local: str) -> str:
    """The step before asking a child to wrap: read its model (the app's record = what the next turn runs on) and, when
    the rule names a wrap model for its tier, switch while the child is stopped. '' = the rule is given and the child's
    model needs no switch (its tier is not in the rule, or it already runs on the rule's model and effort)."""
    try:
        rec = ds.find(local) if local else None
    except Exception:
        rec = None
    model, effort = str((rec or {}).get("model") or ""), str((rec or {}).get("effort") or "")
    look = f"`python3 ~/Claude/claude-config/scripts/session-model.py {local or '<子の local_…>'}`"
    if WRAP_MODEL and model:
        want = WRAP_MODEL.get(sm.tier(model))
        if not want:
            return ""
        m, e = wrap_target(want[0]), want[1]
        if already_on(model, m) and e in ("", effort):
            return ""
        return (f"先に子の model を切り替える (子の app の記録 = {model}・{effort or '?'}): `set_session_model` ({m})"
                + (f" → `set_session_effort` ({e})" if e else "")
                + f" → {look} で app の記録が {m}{'・' + e if e else ''} になったのを見てから送る"
                " (子が止まっている間に出す = 次の turn から効く。 送った後では wrap の turn に間に合わない)")
    if WRAP_MODEL:
        return (f"先に子の model を読む ({look}。 app の記録が読めなかった)。 規則が wrap の model を決めた tier"
                f" ({'・'.join(f'{t} → {m}' + ('・' + e if e else '') for t, (m, e) in WRAP_MODEL.items())}) なら、"
                " 子が止まっている間に `set_session_model` → `set_session_effort` で切り替え、 読み直してから送る")
    return (f"先に子の model を読む ({look}" + (f"、 app の記録 = {model}・{effort or '?'}" if model else "")
            + ")。 wrap の model・effort を決めた規則があれば、 子が止まっている間に `set_session_model` → `set_session_effort`"
            " で切り替え、 読み直してから送る (次の turn から効く = 送った後では wrap の turn に間に合わない)")


def _then(step: str) -> str:
    """'<step> → ' or '' (the model step before the send, when there is one)."""
    return f"{step} → " if step else ""
# A closing request without the skill's name (「締め (…) をして終えて」「仕上げてください」「片づけて終えて」): the closing word
# followed in its sentence by a request form. wrap_kind() decides whether the skill is named; a message that names it passes.
CLOSE_WORD = re.compile(r"締め(?!切)|〆(?!切)|仕上げ|片[づ付]け")  # not 締め切り・〆切 (a deadline)
# not a request to close: about the word or a step around it (締めの前に / 締めが上げたもの / 締めは後で), negated, done
# or a noun / a place made from the word (「締めの監督」「締めの記録」「締めで見つけた」 = measured: a message about the
# supervision of closings was stopped twice as a closing request)
# (measured: 「締めない」 told to a child, with a request to record something in the same sentence, was stopped as a request)
CLOSE_NOT = re.compile(r"^[\s)）」』]*(?:の(?!\s*(?:作業|仕事|追記|続き|分))|で(?!す)|が"
                       r"|は\s*(?:後|あと|まだ|不要|要らな|いらな|し(?:な|ませ)|せず|頼(?:ま|みませ)|やら(?:な|ず)|始め(?:な|ず|ませ))"
                       r"|ない|ません|ず|る\s*(?:な|の\s*は|前|とき|時|側)|た(?!い)|中(?!に)|に(?:入(?!って\s*(?:ください|下さい|よ|い))|戻)|済|終え|終わ)")
# a job on another object finished and handed in (「文書を仕上げて submit」「続きを仕上げて」): the object marker in front, or a
# submit / commit right after. Measured: of the messages read as closing requests over weeks, about a third were of these forms
CLOSE_JOB = re.compile(r"^(?:て|ること|りの)?[\s、]*(?:て\s*)?(?:submit|commit|push|提出|出し)", re.I)
CLOSE_REQ = re.compile(r"ください|下さい|お願い|終えて|おえて|進めて|やって|して(?:終|おわ|から|ね|$|。)|しといて|て終")
CLOSE_TOPIC = re.compile(r"^[\s)）」』]*は")
# the sentence puts the closing off (「仕上げ (wrap) も、 区切りが付いてからで構いません」 = measured, not a request now)
CLOSE_LATER = re.compile(r"構いません|かまいません|後で|あとで|からで(?:いい|よい|結構)|待って|待機|しなくて|不要")
# the skill named in any form (「wrap skill」「wrap の skill」「skill=wrap」「/wrap」「`wrap`」): such a request is not stopped
# even when wrap_kind() does not read it as one (measured: 「wrap の skill で締め直し」 was not a wrap_kind request)
SKILL_NAMED = re.compile(r"(?<![A-Za-z])wrap(?![A-Za-z])\s*(?:の\s*)?skill|skill\s*=\s*wrap(?![A-Za-z])|(?<![\w/])/wrap(?![\w-])|`wrap`", re.I)


def close_ask(text: str) -> bool:
    """A closing request (CLOSE_WORD + a request form in its sentence, not negated, put off or about the word) that does
    not name the wrap skill (SKILL_NAMED, or wrap_kind 'request'). Quotes 「」 are dropped first."""
    if wrap_kind(text) == "request" or SKILL_NAMED.search(text or ""):
        return False
    t = WRAP_QUOTE.sub("", text or "")
    for m in CLOSE_WORD.finditer(t):
        after = t[m.end():]
        if CLOSE_NOT.match(after):
            continue
        if m.group(0)[0] in "片仕" and (t[:m.start()].rstrip().endswith("を") or CLOSE_JOB.match(after)):
            continue  # 「TODO を片付けて」「続きを仕上げて submit」 = a job on an object, not the child's closing
        sentence = WRAP_SENTENCE_END.split(after, 1)[0]
        req = CLOSE_REQ.search(sentence)
        if req and CLOSE_TOPIC.match(sentence) and "を" in sentence[:req.start()]:
            continue  # 「Codex の締めは、 … 流れを基準にそろえてください」 = the request has another object
        if req and not CLOSE_LATER.search(sentence):
            return True
    return False
# An ask only the person can answer: an approval that counts only in the window it is given in (a protected file's change,
# an operation the permission check holds) or a send to the outside. The parent's message does not answer it. A question of
# judgment that uses these words also stays the person's (keeping a child costs less than folding it past the person).
# 当てますか・当ててよいか = 規則の文書・道具の当ての承認 (承認と当ては worker の窓で本人から取る。 親の message は答えにならない)
OWNER_ONLY_ASK = re.compile(r"承認|裁定|許可|同意|送信|送って|送る|投稿|公開|返信|approv|permission|consent|publish"
                            r"|(?<!割り)(?<!割)当て(?:ますか|てよい|て良い|てもよい|てもいい|ていい|る)"  # 割り当てる = not an approval
                            r"|(?<![A-Za-z])(?:send|post)(?![A-Za-z])", re.I)
ID8 = re.compile(r"^([0-9a-f]{8})\b")
# Minutes after the child answered the person's last prompt in its window (and left no question) from which that prompt
# no longer counts as "talking" = the child is the parent's to fold. The default is the owner's ruling: 30 where this was
# built, then 10 (the owner: a reply is read and the next prompt typed well within 10 minutes; 30 kept a finished child
# open long after the person had moved on, measured). env CHILD_WRAP_ANSWERED_GRACE_MIN=<minutes> overrides it, `none`
# keeps counting it (then an answered child is raised as "ask the person").
DEFAULT_ANSWERED_GRACE_MIN = 10.0


def _grace_from_env() -> float | None:
    v = (os.environ.get("CHILD_WRAP_ANSWERED_GRACE_MIN") or "").strip().lower()
    if v in ("none", "off"):
        return None
    try:
        return float(v) if v else DEFAULT_ANSWERED_GRACE_MIN
    except ValueError:
        return DEFAULT_ANSWERED_GRACE_MIN


ANSWERED_GRACE_MIN: float | None = _grace_from_env()
ASK_AFTER_MIN = 10  # an "answered" child idle this long is raised once as "ask the person whether to fold" (--hook-stop / --wait-due)


def _hold_from_env() -> float | None:
    v = (os.environ.get("CHILD_WRAP_ASKED_HOLD_H") or "").strip().lower()
    if v in ("none", "off"):
        return None
    try:
        return float(v) if v else DEFAULT_ASKED_HOLD_H
    except ValueError:
        return DEFAULT_ASKED_HOLD_H


# Hours an open question the requester put to the person (tied to the child's request in the board's question ledger)
# keeps the child out of the fold: past this, the wait no longer counts as one the person is about to answer, and the
# child is the parent's to fold (an answer that comes later goes to a new window). `none` = no time limit.
DEFAULT_ASKED_HOLD_H = 4.0
ASKED_HOLD_H: float | None = _hold_from_env()
# The question ledger's engine (ai-collaboration board/board_asks.py, a sibling checkout of this repo). env
# CHILD_WRAP_ASKS_ENGINE names another file; a missing or failing engine = no questions known (the earlier judgment).
ASKS_ENGINE_DEFAULT = os.path.join(HERE, "..", "..", "ai-collaboration", "board", "board_asks.py")
REQUEST_KEY = re.compile(r"^request:(\d{8}T\d{6}Z-[a-z]+-[0-9a-f]+)(?:#\d+)?$")
RAW_ROOTS: list[str] = []  # the --board-root values as given (patterns), repeated in the commands the hooks suggest
ROOTS_FROM_CONFIG: list[str] = []  # RAW_ROOTS when they came from the config (then the suggested commands need none)
CHILD_DAYS = 14  # children are looked for among app records touched this recently
STATE_DIR_DEFAULT = os.path.expanduser("~/.claude/state/child-finished-stop")


def _peer_messages(blob: str) -> list[tuple[str, str]]:
    """(sender's local_… id, text) of each cross-session message in a JSON-dumped transcript entry. The sender is `from` when
    it is a local_… id, else `from-session` (measured: a message sent to a `uds:/…sock` address arrives with
    from="uds:…" and from-session="local_…" = only `from` missed the parent's messages sent that way)."""
    out = []
    for attrs, text in PEER_TAG.findall(blob or ""):
        a = dict(PEER_ATTR.findall(attrs))
        frm = a.get("from", "") if a.get("from", "").startswith("local_") else a.get("from-session", "")
        if frm.startswith("local_"):
            out.append((frm, text))
    return out


def _ts(e: dict) -> str:
    return str(e.get("timestamp") or "")


def _epoch(ts: str) -> float:
    return calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))


def _iso(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(epoch))


def _local_hm(ts: str) -> str:
    """'2026-10-28T09:26:52.608Z' → '10/28 18:26' in local time ('?' when unparsable)."""
    try:
        return time.strftime("%m/%d %H:%M", time.localtime(_epoch(ts)))
    except (ValueError, OverflowError):
        return "?"


def _raw_record(rec: dict | None) -> dict:
    try:
        with open(rec["path"], encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def locate(target: str) -> dict | None:
    """The child: local id, transcript id and path, title, live status, parent's transcript path, last turn edge (epoch s)."""
    t = (target or "").strip()
    if not t:
        return None
    rec = ds.find(t)
    cli = rec["cli_id"] if rec else ""
    local = rec["local_id"] if rec else (t if t.startswith("local_") else "")
    status = "(not live)"
    for s in sm.live_sessions():
        if (cli and s["sessionId"] == cli) or (local and s["host"] == local) or (not cli and not local and s["sessionId"].startswith(t)):
            status, cli, local = s["status"] or "?", s["sessionId"], local or s["host"]
            break
    if not cli and not t.startswith("local_"):
        rows = sm.resolve(t)
        cli = rows[0]["sessionId"] if rows else ""
    if not cli:
        return None
    parent_path = ""
    if rec and rec.get("parent"):
        prec = ds.find(rec["parent"])
        if prec and prec.get("cli_id"):
            parent_path = sm.transcript_path(prec["cli_id"]) or ""
    edge = _raw_record(rec).get("lastTurnEdgeAt")
    return {"local": local, "cli": cli, "title": (rec or {}).get("title", ""), "status": status,
            "archived": bool((rec or {}).get("archived")), "path": sm.transcript_path(cli) or "",
            "parent": (rec or {}).get("parent", ""), "parent_path": parent_path,
            "edge": edge / 1000 if isinstance(edge, (int, float)) else None}


def _norm_quote(text: str) -> str:
    """The form both the note's quote and the child's texts are compared in: no whitespace, no ⏎, ＠ as @."""
    return re.sub(r"\s+|⏎", "", (text or "").replace("＠", "@"))


def _turn_start(e: dict) -> bool:
    """A user entry that starts a turn: any one but a tool result, the skill body, an image and an interruption (which ends
    one) = the person's prompt, a peer message, a task notification, a Stop hook's feedback, a side-sessions event, a
    compaction summary."""
    c = (e.get("message") or {}).get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return False
        t = " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    else:
        t = c if isinstance(c, str) else ""
    t = t.lstrip()
    return bool(t) and not t.startswith(("Base directory for this skill:", "[Image: source", "[Request interrupted"))


class _Note(str):
    """A note's landing time (str, compared as a timestamp) with the child's text it quotes (`quote`, normalized, or '')."""
    quote = ""


UNCOMMITTED_WRITES = "書いた file に未 commit の変更が残る"
LANDED_LINE_MIN = 8  # a written line shorter than this (「}」「fi」 or blank) says nothing about whether it was committed


def _worktree_owned(top: str, rels: list[str]) -> set[str]:
    """Paths whose current content has an owner-and-date record (keep / handoff) in the stale-worktree ledger
    (stale-worktree-changes.py). Unreadable = none."""
    try:
        spec = _ilu.spec_from_file_location("stale_worktree_changes_for_wrap", Path(__file__).with_name("stale-worktree-changes.py"))
        sw = _ilu.module_from_spec(spec)
        spec.loader.exec_module(sw)  # type: ignore[union-attr]
        disp = sw.dispositions(sw.load_config(), top, rels)
    except Exception:  # noqa: BLE001
        return set()
    return {r for r, d in disp.items() if d and d.get("type") in ("keep", "handoff")}


def uncommitted_writes(ev: dict) -> list[str]:
    """Files the window wrote with Edit / Write / MultiEdit (scan_child's `written`) that still carry its change
    uncommitted: an untracked file it created, or a tracked file whose HEAD lacks a written line (LANDED_LINE_MIN chars
    or more). A file whose written lines are all in HEAD is skipped = the dirt left is another window's. A path with a
    keep / handoff record in the stale-worktree ledger is skipped (an owner and a date are named). Why (measured): a
    window closed with its applied candidate left in a shared worktree, every later window called the dirt someone
    else's, and nothing listed it (rule = conventions/multi-session-coordination.md#apply-with-commit)."""
    by_repo: dict[str, list[str]] = {}
    for fp, frags in sorted((ev.get("written") or {}).items()):
        d = os.path.dirname(fp)
        if not os.path.isdir(d):
            continue
        rc, top = _git(d, "rev-parse", "--show-toplevel")
        top = top.strip()
        if rc or not top:
            continue
        rel = os.path.relpath(os.path.realpath(fp), os.path.realpath(top))
        rc, st = _git(top, "--no-optional-locks", "status", "--porcelain=v1", "--untracked-files=normal", "--", rel)
        if rc or not st.strip():
            continue
        if not st.startswith("??"):
            lines = [x.strip() for f in frags for x in f.splitlines() if len(x.strip()) >= LANDED_LINE_MIN]
            if not lines:
                continue  # deletions only: nothing to match (the Stop nudge covers the turn)
            rc, head = _git(top, "show", f"HEAD:{rel}")
            if rc == 0 and all(x in head for x in lines):
                continue
        by_repo.setdefault(top, []).append(rel)
    out = []
    for top, rels in sorted(by_repo.items()):
        owned = _worktree_owned(top, rels)
        out += [f"{os.path.basename(top)}/{r}" for r in rels if r not in owned]
    return out


def scan_child(path: str, as_of: str = "") -> dict:
    """Events from the child's transcript (timestamps): first entry, replies, turn ends, prompts of the person, asks, wrap runs.
    The app's retry line after an API error ("Try again") goes to `retries`, not to the person's prompts."""
    out = {"first": "", "replies": [], "stops": [], "human": [], "said": [], "peers": [], "asks": [], "wraps": [],
           "retries": [], "peer_wraps": [], "peer_unwraps": [], "model_checks": [], "claims": [], "step0_handoff": False,
           "starts": [], "texts": [], "writes": [], "write_files": [], "close_runs": [], "cwd": "", "written": {}, "switch_wait": "",
           "bare_start": ""}
    closing = []  # the entries from the first wrap mark on, for _srk.wrap_runs (a wrap that only waits for a model switch)
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return out
    api_error = False
    with fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            ts = _ts(e)
            if as_of and ts and ts[:19] > as_of[:19]:
                continue
            kind = e.get("type")
            if kind in ("user", "assistant", "attachment") and (closing or ("wrap" in line and _srk._wrap_marks([e]))):
                closing.append(e)
            if ts and not out["first"]:
                out["first"] = ts
            if not out["cwd"] and isinstance(e.get("cwd"), str):
                out["cwd"] = e["cwd"]  # where the window runs (a sealed review sandbox = a blind judge window)
            if kind == "user" and ts and _turn_start(e):
                out["starts"].append(ts)
            if kind == "assistant" and ts:
                out["replies"].append(ts)
                api_error = bool(e.get("isApiErrorMessage"))
                for b in (e.get("message") or {}).get("content") or []:
                    if not isinstance(b, dict):
                        continue
                    t = b.get("text") if b.get("type") == "text" else (
                        (b.get("input") or {}).get("recap") if b.get("type") == "tool_use"
                        and str(b.get("name") or "").endswith("wrap_up") else None)
                    if isinstance(t, str) and t.strip():
                        out["texts"].append((ts, _norm_quote(t)))
            if kind == "system" and e.get("subtype") == "stop_hook_summary":
                out["stops"].append(ts)
                continue
            if kind == "user" and not out["step0_handoff"]:
                c0 = (e.get("message") or {}).get("content")
                t0 = c0 if isinstance(c0, str) else " ".join(b.get("text", "") for b in (c0 or []) if isinstance(b, dict))
                out["step0_handoff"] = bool(STEP0_HANDOFF.search(t0))
            said = _bw._human_text(e)
            if said:
                if api_error and said.strip() in RETRY_TEXTS:
                    out["retries"].append(ts)
                    continue
                out["human"].append(ts)
                out["said"].append((ts, said))
            elif kind in ("user", "attachment"):
                for frm, text in _peer_messages(json.dumps((e.get("message") or {}).get("content") or e.get("attachment") or "",
                                                           ensure_ascii=False)):
                    out["peers"].append((ts, frm))
                    kind = wrap_kind(text)
                    if kind:  # a request, or a retraction that calls the earlier ones off
                        out["peer_wraps" if kind == "request" else "peer_unwraps"].append((ts, frm))
            content = (e.get("message") or {}).get("content")
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if kind == "assistant" and b.get("type") == "tool_use":
                    name, inp = str(b.get("name") or ""), b.get("input") or {}
                    if name.endswith("wrap_up") and (inp.get("ask") or inp.get("blocked") is True):
                        out["asks"].append((ts, str(inp.get("ask") or "(blocked)")))
                    elif name == "Skill" and str(inp.get("skill") or "").split(":")[-1] in WRAP_SKILLS:
                        out["wraps"].append(ts)
                    elif name in WRITE_TOOLS:
                        out["writes"].append(ts)
                        fp = str(inp.get("file_path") or inp.get("notebook_path") or "")
                        out["write_files"].append((ts, [fp] if fp else None))
                        if fp:
                            frags = out["written"].setdefault(fp, [])
                            if name == "Edit":
                                frags.append(str(inp.get("new_string") or ""))
                            elif name == "MultiEdit":
                                frags += [str(x.get("new_string") or "") for x in inp.get("edits") or [] if isinstance(x, dict)]
                            elif name == "Write":
                                frags.append(str(inp.get("content") or ""))
                    elif name == "Bash":
                        cmd = str(inp.get("command") or "")
                        if GIT_WRITE.search(cmd):
                            out["writes"].append(ts)
                            out["write_files"].append((ts, git_write_files(cmd)))
                        if STEP0_CHECK.search(cmd):
                            out["model_checks"].append(ts)
                        if CLAIM_RUN.search(cmd):
                            out["claims"].append(ts)
                        run = _srk.sweep_tool(cmd)
                        if run:
                            out["close_runs"].append((ts, run))
                elif kind == "user" and e.get("isMeta") and b.get("type") == "text":
                    t = b.get("text", "")
                    if t.startswith("Base directory for this skill:") and WRAP_SKILL_BASE.search(t[:300]):
                        out["wraps"].append(ts)
    for run in _srk.wrap_runs(closing):
        out["switch_wait"] = out["bare_start"] = ""
        if run["start"] == run["marks"][0]:
            continue
        # the skill was started and nothing of the closing followed in that turn (the window stopped to have its model
        # switched, or the API refused): not a wrap by itself. The closing tools run later = the wrap, from there (unless
        # the parent called the wrap off in between)
        stopped = _ts(closing[run["wait"] if run["wait"] is not None else run["marks"][-1]])
        began = _ts(closing[run["start"]]) if run["start"] is not None else ""
        if began and any(stopped < t <= began for t, _frm in out["peer_unwraps"]):
            began = ""
        gone = {_ts(closing[i]) for i in run["marks"]}
        out["wraps"] = [w for w in out["wraps"] if w not in gone] + ([began] if began else [])
        if not began:
            out["switch_wait" if run["wait"] is not None else "bare_start"] = stopped
    return out


def parent_wait_notes(parent_path: str, local: str, as_of: str = "") -> list[str]:
    """Times the parent was told the child ended a turn waiting on the person (each a _Note with the text it quotes)."""
    if not parent_path or not local:
        return []
    needle, out = f"({local}) {WAIT_NOTE}", []
    try:
        with open(parent_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if needle not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("type") == "user" and _ts(e) and not (as_of and _ts(e)[:19] > as_of[:19]):
                    note = _Note(_ts(e))
                    c = (e.get("message") or {}).get("content")
                    t = c if isinstance(c, str) else " ".join(b.get("text", "") for b in (c or []) if isinstance(b, dict))
                    i = t.find(needle)
                    m = WAIT_QUOTE.search(t, i) if i >= 0 else None
                    note.quote = _norm_quote(m.group(1)) if m else ""
                    out.append(note)
    except OSError:
        pass
    return out


def _quoted_turn_end(ev: dict, n: str, starts: list[str]) -> str:
    """When the note `n` quotes a text of the child's (QUOTE_KEY_LEN characters found in a text it wrote before the note),
    the end of the turn that wrote it: its turn-end record, else its last reply (none of them past a new turn's start)."""
    quote, t0 = getattr(n, "quote", ""), ""
    for k in (3 * QUOTE_KEY_LEN, QUOTE_KEY_LEN):  # the longer key first (a stamp line opens many texts the same way)
        q = quote[:k]
        if len(q) < QUOTE_MIN_LEN:
            return ""
        t0 = max((t for t, txt in ev.get("texts", []) if t <= n and q in txt), default="")
        if t0:
            break
    if not t0:
        return ""
    nxt = min((p for p in starts if p > t0), default="")
    end = min((s for s in ev["stops"] if s >= t0), default="")
    if end and end <= n and (not nxt or end <= nxt):
        return end
    return max((r for r in ev["replies"] if t0 <= r <= n and (not nxt or r < nxt)), default=t0)


def _wait_points(ev: dict, notes: list[str]) -> list[tuple[str, str, str]]:
    """[(when the child stopped waiting on the person, the ask text or '', when the note about it landed or '')].
    A note lands after the child's turn end, but the app may hold it until the person's next prompt in the parent's window;
    meanwhile the person may have answered in the child's window and the child gone on. The text the note quotes names the
    turn: found in the child's texts, the note is dated at that turn's end (_quoted_turn_end). Otherwise, when the child's
    turn was still running at the note (it replied after the note and before its next turn end), the note reports the turn
    that ended before the running one started = date it there; a turn starts with any user entry but a tool result (the
    person's prompt, a peer message, a task notification, a Stop hook's feedback = measured: counting only the person's and
    the peers' prompts dated a note before the person's answer and folded a child that waited on the person). Otherwise at
    the child's last reply before the note (measured: dated at the landing, an ask the person had already answered looked
    open and kept a finished child)."""
    points = [(t, a, "") for t, a in ev["asks"]]
    stops = sorted(ev["stops"])
    prompts = sorted(ev["starts"] if "starts" in ev else list(ev["human"]) + [t for t, _ in ev["peers"]])
    for n in notes:
        at = _quoted_turn_end(ev, n, prompts)
        if at:
            points.append((at, "", n))
            continue
        # running = the child's first reply after the note comes before its next turn end and before any new prompt
        # (a reply after a new prompt belongs to a turn that started after the note)
        nxt = min((s for s in stops if s > n), default="")
        r1 = min((r for r in ev["replies"] if r > n), default="")
        p1 = min((t for t in prompts if t > n), default="")
        if r1 and (not nxt or r1 <= nxt) and (not p1 or r1 < p1):
            s0 = max((t for t in prompts if t <= n), default="")  # the prompt that started the running turn
            if s0:  # the turn that ended before it (its turn-end record, else its last reply)
                at = max((s for s in stops if s <= s0), default="") or max((r for r in ev["replies"] if r < s0), default="")
        points.append((at or max((r for r in ev["replies"] if r <= n), default=n), "", n))
    return points


def step0_turn(ev: dict, at: str) -> bool:
    """The turn that ended waiting at `at` is the hand-off's step 0: it ran the model check and no board claim after it
    (a worker whose model and effort match claims in the same turn), in a window the board's hand-off started (only it
    has a step 0). Such a stop waits for the requester's go."""
    if not ev.get("step0_handoff"):
        return False
    starts = [t for t in ev["human"] if t < at] + [t for t, _ in ev["peers"] if t < at] + ([ev["first"]] if ev["first"] else [])
    start = max((t for t in starts if t <= at), default="")
    checks = [m for m in ev["model_checks"] if start <= m <= at]
    return bool(checks) and not any(min(checks) < c <= at for c in ev["claims"])


def go_wait(ev: dict, notes: list[str], parent: str = "") -> dict | None:
    """The child's latest wait is a step-0 stop and no message of the parent (any peer when the parent is unknown) has
    come in its window since = it still waits for the requester's go."""
    points = _wait_points(ev, notes)
    if not points:
        return None
    at = max(p[0] for p in points)
    if not step0_turn(ev, at) or any(h > at for h in ev["human"]):
        return None
    if any(ts > at for ts, frm in ev["peers"] if not parent or frm == parent):
        return None
    return {"at": at}


def open_ask(ev: dict, notes: list[str], parent: str = "") -> dict | None:
    """The child's last turn that ended waiting on the person, if no prompt of the person came in the child's window after it
    and, unless the ask is one only the person can answer (OWNER_ONLY_ASK), no message of the parent either (the requester
    answers questions of judgment = ai-collaboration board/CONTRACT.md#worker-questions-to-requester). A step-0 stop
    (step0_turn) is the requester's go to wait for, not the person's: it is not a wait point here."""
    points = [p for p in _wait_points(ev, notes) if not step0_turn(ev, p[0])]
    if not points:
        return None
    at, text, noted = max(points, key=lambda p: p[0])
    if any(h > at for h in ev["human"]):
        return None
    if not text:
        text = next((a for t, a in sorted(ev["asks"], reverse=True) if t <= at), "")
    owner_only = bool(OWNER_ONLY_ASK.search(text))
    if parent and not owner_only and any(ts > at for ts, frm in ev["peers"] if frm == parent):
        return None
    return {"at": at, "ask": text, "owner_only": owner_only, "noted": noted}


def owner_after_parent(ev: dict, parent: str, now: float | None = None) -> dict | None:
    """The person's latest prompt in the child's window (not the window's opening brief = its first entry), as long as it counts as the person working with the child: until the child has answered it and
    ANSWERED_GRACE_MIN minutes have passed. The parent's messages after the prompt do not end it (measured: the person
    was still working in the child's window, the parent's later messages to the child hid the person's last word there,
    and --wait-due called the child the parent's to fold right after it).
    `answered_at` = the child's first turn end after that prompt (after its later questions, when the parent answered
    them) with no question left open (None otherwise). `parent_at` = the parent's latest message to the child ('')."""
    said = [p for p in ev["said"] if p[0] != ev["first"]]
    if not parent or not said:
        return None
    at, said = max(said, key=lambda p: p[0])
    sent = [ts for ts, frm in ev["peers"] if frm == parent]
    ends = sorted(s for s in ev["stops"] if s > at)
    later = [t for t, _ in ev["asks"] if t > at]
    if later and not open_ask(ev, [], parent):  # the child asked more and the parent answered = answered after that
        ends = [s for s in ends if s > max(later)]
        later = []
    answered = ends[0] if ends and not later else None
    if answered and ANSWERED_GRACE_MIN is not None:
        ref = now if now is not None else time.time()
        if ref - _epoch(answered) >= ANSWERED_GRACE_MIN * 60:
            return None
    return {"at": at, "said": said, "parent_at": max(sent, default=""), "answered_at": answered}


def _talking_text(talking: dict) -> str:
    pa, at = talking.get("parent_at") or "", talking["at"]
    if pa and pa < at:
        head = f"親の最後の指示 {_local_hm(pa)} の後、 {_local_hm(at)} に本人がこの子の窓で発言"
    else:
        head = (f"{_local_hm(at)} に本人がこの子の窓で発言"
                + (f"。 その後の親の message ({_local_hm(pa)} まで) では本人の話は終わらない" if pa else ""))
    s = f"本人がこの子と話している途中 ({head}): {talking['said'][:120]}"
    if talking.get("answered_at"):
        s += f" (子は {_local_hm(talking['answered_at'])} に答えて turn を終え、 問いを残していない)"
    return s


def _git(repo: str, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, errors="replace", timeout=20)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _upstream_ref(repo: str) -> str:
    """The repo's upstream branch (the current branch's @{u}, else origin/HEAD), '' when none."""
    for args in (("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"), ("rev-parse", "--abbrev-ref", "origin/HEAD")):
        rc, out = _git(repo, *args)
        if rc == 0 and out.strip() and out.strip() != "origin/HEAD":
            return out.strip()
    return ""


LANDED_MIN_LINE = 4  # an added line shorter than this (「}」「fi」 or blank) says nothing about where the change went


def _landed(repo: str, sha: str) -> str:
    """How an unpushed commit's change is upstream anyway ('' = it is not): 'patch-id' = an equivalent patch is on the
    upstream branch (git cherry), 'content' = every file it changed is upstream as the commit left it, or holds the
    commit's added lines (upstream edited it further). Measured: copies of pushed commits made before a rebase were
    reported as unpushed (two with the same patch-id as the upstream commit, one whose file upstream had one line more)."""
    up = _upstream_ref(repo)
    if not up:
        return ""
    rc, out = _git(repo, "cherry", up, sha, sha + "^")
    if rc == 0 and out.strip().startswith("-"):
        return "patch-id"
    rc, names = _git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", sha)
    files = [n for n in names.splitlines() if n]
    if rc != 0 or not files:
        return ""
    for f in files:
        rc1, mine = _git(repo, "show", f"{sha}:{f}")
        rc2, theirs = _git(repo, "show", f"{up}:{f}")
        if rc1 != 0:  # the commit deleted the file: landed when upstream has no such file either
            if rc2 == 0:
                return ""
            continue
        if rc2 != 0:
            return ""
        if mine == theirs:
            continue
        _rc, diff = _git(repo, "show", "--format=", "-U0", sha, "--", f)
        added = [x[1:] for x in diff.splitlines() if x.startswith("+") and not x.startswith("+++")
                 and len(x[1:].strip()) >= LANDED_MIN_LINE]
        if not added or not set(added) <= set(theirs.splitlines()):
            return ""
    return "content"


def child_commits(cli: str, since: str) -> list[dict]:
    """The child's commits in every repo (by the Agent-Session trailer), newest first, with whether each is pushed and,
    for an unpushed one, whether its change is upstream anyway (`landed`, see _landed)."""
    pattern = os.environ.get("CHILD_WRAP_REPOS_GLOB") or os.path.expanduser("~/Claude/*/.git")
    out = []
    for g in sorted(glob.glob(pattern)):
        repo = os.path.dirname(g)
        args = ["log", "--all", "-F", f"--grep=Agent-Session: claude:{cli}", "--format=%h %cI"] + ([f"--since={since}"] if since else [])
        for line in _git(repo, *args)[1].splitlines():
            sha, _, at = line.partition(" ")
            if sha:
                pushed = bool(_git(repo, "branch", "-r", "--contains", sha)[1].strip())
                out.append({"at": at, "sha": sha, "repo": repo, "pushed": pushed, "landed": "" if pushed else _landed(repo, sha)})
    out.sort(key=lambda x: x["at"], reverse=True)
    return out[:MAX_COMMITS]


def parent_sends(parent_path: str, child: dict, as_of: str = "") -> list[str]:
    """Timestamps of the parent's sends to this child (SendMessage to its local id or the uds address of its live
    process, and the app's older send_message to its session id) that were not refused (SEND_FAILED)."""
    if not parent_path or not child.get("local"):
        return []
    to = {child["local"]}
    try:
        to |= {s_["address"] for s_ in sm.live_sessions() if s_.get("sessionId") == child.get("cli") and s_.get("address")}
    except Exception:
        pass
    sent, failed = {}, set()
    try:
        fh = open(parent_path, encoding="utf-8", errors="replace")
    except OSError:
        return []
    with fh:
        for line in fh:
            if "SendMessage" not in line and "send_message" not in line and "success" not in line and "delivery" not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            ts = _ts(e) if isinstance(e, dict) else ""
            # the transcript may repeat a call in a row without a time (a saved request body): it is the same call, and
            # taking its empty time hid every send of the parent (measured)
            if not ts or not isinstance(e, dict) or (as_of and ts[:19] > as_of[:19]):
                continue
            for b in (e.get("message") or {}).get("content") or []:
                if not isinstance(b, dict):
                    continue
                name, inp = str(b.get("name") or ""), b.get("input") or {}
                if b.get("type") == "tool_use" and ((name == "SendMessage" and str(inp.get("to") or "") in to)
                                                    or (name.endswith("__send_message") and str(inp.get("session_id") or "") in to)):
                    sent[str(b.get("id") or "")] = ts
                elif b.get("type") == "tool_result" and str(b.get("tool_use_id") or "") in sent:
                    c = b.get("content")
                    text = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
                    if SEND_FAILED.search(text):
                        failed.add(str(b.get("tool_use_id")))
    return sorted(ts for i, ts in sent.items() if i not in failed and ts)


def unanswered_send(c: dict, ev: dict, as_of: str = "") -> str:
    """The time of the parent's latest message to the child sent after the child's last turn end ('' when none) = the
    message waits for delivery, or landed and the child's turn has not started yet. The app counts both as live work
    and refuses the archive (measured: the parent's own 'stop the background work' message put the child mid-turn as
    the archive arrived)."""
    ends = [_epoch(s) for s in ev["stops"] if s] + ([c["edge"]] if c.get("edge") else [])
    last_end = max(ends, default=0.0)
    late = [ts for ts in parent_sends(c.get("parent_path", ""), c, as_of) if _epoch(ts) > last_end + 1]
    return max(late, default="")


def _stopped_at(ask: dict) -> str:
    """「HH:MM に本人待ちで止まり」 (知らせが遅れて着いたなら着いた時刻も = 読む側が着いた時刻を子の turn と取り違えない)。"""
    at, noted = _local_hm(ask["at"]), _local_hm(ask.get("noted") or "")
    return f"{at} に本人待ちで止まり" + (f" (その知らせが親の窓に着いたのは {noted})" if ask.get("noted") and noted != at else "")


def _ask_text(ask: dict) -> str:
    if ask.get("owner_only"):
        head = (f"本人だけが答えられる問いが残っている ({_stopped_at(ask)}、 その後この子の窓に本人の発言が無い。"
                " 承認・外部への発信の問いは親の message では答えにならない)")
    else:
        head = (f"本人待ちの問いが残っている ({_stopped_at(ask)}、 その後この子の窓に本人の発言も親の message も"
                " 無い。 判断の問いなら親が子に答えを送ればよい)")
    return head + (f": {ask['ask'][:160]}" if ask["ask"] else "")


def _called_off(ev: dict, parent: str, sent: list[str] | None = None) -> str:
    """When the parent last called a wrap off (its retraction as it landed in the child's window, or as sent = `sent`):
    its earlier requests and the child's wrap runs before it do not count ('' when never). Measured: the parent asked a
    child to wrap, called it off soon after (the person was still working there), and the stop of the cancelled run
    read as 'wrap は終わっている'."""
    return max([ts for ts, frm in ev["peer_unwraps"] if frm == parent] + list(sent or []), default="")


def owner_hold(target: str, as_of: str = "") -> dict:
    """Only the person-side reasons to keep a child (an ask left open / the person talking with it): the cheap part
    of check_child, for the archive guard (scripts/busy-worker-stop-check.py). {"reasons": [...], "since": the latest
    time a reason starts from (the open ask, the person's last prompt in the child's window), '' with no reason}: the
    guard lets the archive through when the person said in the parent's window, after `since`, that the child may be
    folded. `as_of` = read the records up to then (replaying a past scene). No reasons when the child is not found."""
    c = locate(target)
    if not c:
        return {"reasons": [], "since": ""}
    ev = scan_child(c["path"], as_of)
    reasons, since = [], []
    ask = open_ask(ev, parent_wait_notes(c["parent_path"], c["local"], as_of), c["parent"])
    if ask:
        reasons.append(_ask_text(ask))
        since.append(ask["at"])
    talking = owner_after_parent(ev, c["parent"], _epoch(as_of) if as_of else None)
    if talking:
        reasons.append(_talking_text(talking))
        since.append(talking["at"])
    return {"reasons": reasons, "since": max(since, key=lambda t: t[:19]) if since else ""}


def owner_reasons(target: str) -> list[str]:
    """The reasons of owner_hold (callers that do not need the time)."""
    return owner_hold(target)["reasons"]


def _drop_called_off(ev: dict, off: str) -> None:
    """Keep only what came after the parent's last retraction (`off`): the wrap runs, and a start that led to no closing."""
    ev["wraps"] = [w for w in ev["wraps"] if w > off]
    for k in ("switch_wait", "bare_start"):
        if ev.get(k) and ev[k] <= off:
            ev[k] = ""
    ev["close_runs"] = [r for r in ev.get("close_runs", []) if r[0] > off]  # tools run for a wrap that was called off


SESSION_FILE = re.compile(r"(?:^|/)SESSION(?:-archive)?(?:\.md$|/)")


COMMIT_MESSAGE = re.compile(r"""(?<=\s)(?:-m|--message)(?:=|\s*)(?:"(?:\\.|[^"\\])*"|'[^']*')""", re.S)
GIT_ADD = re.compile(r"\bgit(?:\s+-[Cc]\s+\S+)*\s+add\s+(?:--\s+)?(?=[^-\s])")


def git_write_files(cmd: str) -> list[str] | None:
    """The files a command's git commits name after `--`, or that the `git add` before them named ([] = it only pushes);
    None = a commit whose files cannot be told."""
    out, added = [], []
    names = lambda t: [w.strip("\"'") for w in re.split(r"\s(?:\d?>|<|\|)", " " + t)[0].split()]  # noqa: E731
    # the message is dropped first: its lines and its `--` are not the command's
    for seg in re.split(r"&&|\|\||;|\n", COMMIT_MESSAGE.sub("-m X", re.sub(r"\\\n", " ", cmd))):
        a, m = GIT_ADD.search(seg), GIT_WRITE.search(seg)
        if a:
            added += names(seg[a.end():])
        if not m or m.group(0).endswith("push"):
            continue
        _head, sep, rest = seg[m.end():].partition(" -- ")
        files = names(rest) if sep else added
        if not files or any("$" in f or f in (".", "..") or "*" in f for f in files):
            return None
        out, added = out + files, []
    return out


def closing_additions(ev: dict, times: list[str]) -> dict[str, list[str]]:
    """Which of these writes only add to the closing's own record (time → files): a SESSION file, or a file that the last
    wrap's turn itself wrote, while no message of the parent or the person reached the child in between (after one, the
    same file may carry a new piece of work). A push alone carries nothing new. A write whose files are unknown is not one."""
    if not times or not ev["wraps"]:
        return {}
    last, files = max(ev["wraps"]), ev.get("write_files", [])
    first = min(times)
    own = {f for ts, fs in files if last[:19] <= ts[:19] < first[:19] for f in fs or []}
    asked = min((t for t in [*(ts for ts, _f in ev["peers"]), *ev["human"]] if t and t[:19] > last[:19]), default="")
    same = lambda f, g: f == g or f.endswith("/" + g) or g.endswith("/" + f)  # noqa: E731  (a commit names it from its repo)
    out = {}
    for t in times:
        here = [fs for ts, fs in files if ts == t]
        if here and all(fs is not None and all(SESSION_FILE.search(f) or (not (asked and asked[:19] < t[:19]) and any(same(f, g) for g in own))
                                               for f in fs) for fs in here):
            out[t] = sorted({f for fs in here for f in fs})
    return out


def late_writes(ev: dict) -> list[str]:
    """Times the child wrote (a file edit or a git commit / push) after the turn of its last wrap ended ([] when it has
    no wrap, or the wrap's turn has not ended), without the additions to the closing's own record (closing_additions)."""
    if not ev["wraps"]:
        return []
    last = max(ev["wraps"])
    end = min((s for s in ev["stops"] if s and s[:19] >= last[:19]), default="")
    late = [w for w in ev.get("writes", []) if end and w[:19] > end[:19]]
    ev["added"] = closing_additions(ev, late)
    return [w for w in late if w not in ev["added"]]


def _wrap_reason(ev: dict, parent: str, earlier_wraps: list[str] | tuple = ()) -> str:
    """'' when the child ran the wrap skill and wrote nothing after that wrap's turn ended (ev["wraps"] already filtered);
    else the reason, starting with WRAP_MISSING. Work after the wrap's turn (asked for by a later message of the parent)
    is not covered by that wrap (measured: after the parent asked for one more piece of work, the earlier wrap was
    counted and the child was folded with that piece unwrapped). A later message that led to no write (an accept
    notice, a thank-you) does not count: replayed on past archives, reading "a message after the wrap" as
    unwrapped work stopped folds after such notices (measured)."""
    if ev.get("switch_wait"):
        return (f"{WRAP_MISSING} ({_local_hm(ev['switch_wait'])} に model の切り替えを頼んで止まったまま = 締めはまだ始まっていない。"
                " 子の model を切り替えてから wrap を頼み直す)")
    if ev.get("bare_start"):
        return (f"{WRAP_MISSING} ({_local_hm(ev['bare_start'])} に wrap skill を起動したが、 締めの道具も書き込みも無いまま止まっている"
                " = 締めはまだ。 子の最後の返事を読み、 wrap を頼み直す)")
    if not ev["wraps"]:
        # the closing tools run without the skill = closed by hand, told apart from no closing at all (the plain reason).
        # Both still keep the child (the wrap record is what the archive needs); only the words differ.
        req = max((ts for ts, frm in ev["peer_wraps"] if frm == parent), default="") if parent else ""
        runs = [(t, n) for t, n in ev.get("close_runs", []) if t > req]
        by_hand = (f" (skill なしで締めの道具だけ回した = {_local_hm(runs[-1][0])} に "
                   f"{'・'.join(dict.fromkeys(n for _t, n in runs))}。 wrap skill の起動 〔Skill tool の skill=wrap〕 は無い)"
                   if runs else "")
        # measured: a parent passed --since 10 minutes after its wrap request, and the wrap run fell outside the window
        return WRAP_MISSING + by_hand + (f" (--since より前の {_local_hm(max(earlier_wraps))} に wrap の記録がある = --since が"
                                         " wrap の依頼より後になっている。 --since を渡さなければ、 道具が子の窓に届いた依頼の時刻から数える)"
                                         if earlier_wraps else "")
    late = late_writes(ev)
    if late:
        return (f"{WRAP_MISSING} (最後の wrap {_local_hm(max(ev['wraps']))} の後の作業が wrap されていない = その turn が終わった後に、"
                f" 子が {_local_hm(min(late))} から file を書いた・commit した)")
    return ""


def _owner_close_after(parent_path: str, since: str, as_of: str = "") -> str:
    """The time of the person's prompt in the parent's window, after `since`, that says the child may be folded ('' when
    none): the person's prompts read with lib/owner_turn.py, the words with the archive guard's close_consent (the check
    and the guard read the same words). Measured: the person's 「子をぜんぶwrapさせてから閉じて。」 in the parent's window
    did not end "talking with the child" (a talk in the child's window days before), and the check held the fold 10 minutes."""
    if not parent_path or not since or _ot is None:
        return ""
    try:
        hits = [e["ts"] for e in _ot.owner_entries(parent_path)
                if e.get("ts") and e["ts"][:19] > since[:19] and (not as_of or e["ts"][:19] <= as_of[:19])
                and _bw.close_consent(e.get("text") or "")]
    except Exception:
        return ""
    return max(hits, default="")


CHECK_ROOTS: list[str] = []  # board roots for the plain check (--board-root / env CHILD_WRAP_BOARD_ROOTS / the config); none = not read
TOUCH_HOURS = 12  # a touch declaration older than this holds nothing (the board's own default = a session that died)
NONE_TOUCH = "(none)"  # the board's touch set of a session that holds nothing any more


def child_touches(cli: str, events: list[dict], instance: str, as_of: str = "") -> list[str]:
    """Paths the child still declares on the board: its latest touch note per thread (not `(none)`, not older than
    TOUCH_HOURS). A child folded while it holds one stopped mid-write (measured: a worker declared its files, replied
    that it was waiting for the declaration to sync, and was archived as done with the files uncommitted)."""
    per: dict = {}
    for e in sorted((e for e in events if e.get("kind") == "note" and e.get("touches") and _by_child(e, cli, instance)),
                    key=lambda e: str(e.get("created_at") or "")):
        at = str(e.get("created_at") or "")
        if as_of and at[:19] > as_of[:19]:
            continue
        per[((e.get("project") or {}).get("key"), e.get("thread_id"))] = (at, [p for p in e["touches"] if p != NONE_TOUCH])
    ref = _epoch(as_of) if as_of else time.time()
    return sorted({p for at, ps in per.values() if ref - _epoch(at) < TOUCH_HOURS * 3600 for p in ps})


# the child's last reply says it goes on (「…同期待ちで止まっています … 終わったら続きを書きます」): folding it is early
# (measured, the same scene). Not 「検収を待っています」 (a finished worker waiting for review is foldable).
CONTINUE_LATER = re.compile(r"続き(?:を|は)?(?:書き|進め|やり|再開し)ます|終わったら(?:続き|再開|書き)"
                            r"|(?:同期|宣言|許可|反映|返事|応答)の?待ちで止まって")


def _continue_later(ev: dict, parent: str) -> str:
    """The reason when the child's last text says it goes on and neither the parent nor the person wrote after it, else ''."""
    at, text = max(ev.get("texts") or [], default=("", ""))
    m = CONTINUE_LATER.search(text or "")
    if not m or any(ts > at for ts, frm in ev["peers"] if frm == parent) or any(h > at for h in ev["human"]):
        return ""
    return (f"子の最後の返事 ({_local_hm(at)}) が続きをする形 (「…{text[max(0, m.start() - 20):m.end() + 10]}…」) ="
            " 締めの途中で止まっているかも → 子に続けさせるか、 終えたかを聞いてから畳む")


JUDGE_DONE = ("collected", "closed")  # the sandbox states that end a blind judge window (collected or closed, unchanged since)
_SANDBOX_TOOL: list = []


def _sandbox_tool():
    """The review sandbox tool (ai-collaboration scripts/make-review-sandbox.py beside this repo, or env
    CHILD_WRAP_SANDBOX_TOOL), loaded once; None when absent (then no child reads as a judge window = fail-open)."""
    if not _SANDBOX_TOOL:
        path = os.environ.get("CHILD_WRAP_SANDBOX_TOOL") or os.path.join(
            HERE, os.pardir, os.pardir, "ai-collaboration", "scripts", "make-review-sandbox.py")
        mod = None
        try:
            spec = _ilu.spec_from_file_location("make_review_sandbox", path)
            mod = _ilu.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception:
            mod = None
        _SANDBOX_TOOL.append(mod)
    return _SANDBOX_TOOL[0]


def judge_window(ev: dict) -> dict | None:
    """{'slug', 'state', 'changed'} when the child is a sealed blind judge window = its cwd is under the review sandbox
    root (env CHILD_WRAP_SANDBOX_ROOT, else the tool's DEFAULT_ROOT) and that slug has a ledger; None otherwise. Such a
    window is folded without a wrap (the wrap reads the repo and the rules = the next round would not be independent;
    ai-collaboration conventions/cold-eyes-isolation.md#revised-target-second-round): what ends it is the sandbox
    collected (or closed) and unchanged since."""
    cwd = ev.get("cwd") or ""
    mod = _sandbox_tool() if cwd else None
    if mod is None:
        return None
    try:
        root = os.path.realpath(os.path.expanduser(os.environ.get("CHILD_WRAP_SANDBOX_ROOT") or str(mod.DEFAULT_ROOT)))
        rel = os.path.relpath(os.path.realpath(cwd), root)
        if rel == "." or rel.startswith(os.pardir):
            return None
        slug = rel.split(os.sep)[0]
        st = mod.sandbox_state(mod.Path(root), slug)
    except Exception:
        return None
    if not st.get("ledger"):
        return None
    return {"slug": slug, "state": str(st.get("state") or ""), "changed": len(st.get("changed") or [])}


def _judge_text(jd: dict) -> str:
    """'' when the judge window's sandbox is collected (or closed) and unchanged; else the reason to keep it for now."""
    if jd["state"] in JUDGE_DONE:
        return ""
    what = {"uncollected": "回収されていない", "empty": "まだ何も書いていない (判定の途中か)",
            "changed_after_collect": f"回収の後に変わった ({jd['changed']} file)",
            "changed_after_close": f"閉じた後に変わった ({jd['changed']} file)"}.get(jd["state"], jd["state"])
    return (f"盲検の判定の窓 (sandbox {jd['slug']}) = wrap は頼まない。 sandbox が{what} → `make-review-sandbox.py collect"
            f" {jd['slug']} --into <回収先>` で回収してから畳む (回収済みで回収の後に変わっていなければ畳んでよい)")


def wrap_hold(target: str) -> dict:
    """The cheap wrap part of check_child, for the archive guard (scripts/busy-worker-stop-check.py): {"found", "child":
    the app record's parent and detached flag, "reason": '' or the WRAP_MISSING reason (for a blind judge window, '' when
    its sandbox is collected and unchanged, else the collection's reason), "last_msg": the parent's last message as it landed}."""
    c = locate(target)
    if not c:
        return {"found": False, "reason": "", "parent": "", "last_msg": ""}
    ev = scan_child(c["path"])
    _drop_called_off(ev, _called_off(ev, c["parent"]))
    last_msg = max((ts for ts, frm in ev["peers"] if frm == c["parent"] and ts), default="") if c["parent"] else ""
    late = late_writes(ev)
    jd = judge_window(ev)
    return {"found": True, "reason": _judge_text(jd) if jd else _wrap_reason(ev, c["parent"]), "parent": c["parent"],
            "last_msg": last_msg, "local": c["local"], "first": ev["first"], "judge": jd,
            "key": max(late) if late else (max(ev["wraps"], default="") or ev["first"])}


def check_child(target: str, as_of: str = "", need_wrap: bool = True, wrap_since: str = "") -> dict:
    c = locate(target)
    if not c:
        return {"target": target, "found": False, "ok": False, "reasons": ["子が見つからない (app の記録にも live の registry にも無い)"]}
    ev = scan_child(c["path"], as_of)
    off = _called_off(ev, c["parent"])
    _drop_called_off(ev, off)
    earlier_wraps = []
    if wrap_since:  # after --wait: only a wrap run for this request counts, not one from an earlier request
        req = max((ts for ts, frm in ev["peer_wraps"] if frm == c["parent"] and ts > off), default="")
        earlier_wraps = [w for w in ev["wraps"] if w[:19] < wrap_since[:19] and req and w >= req]
        before = [w for w in ev["wraps"] if w[:19] < wrap_since[:19]]
        ev["wraps"] = [w for w in ev["wraps"] if w[:19] >= wrap_since[:19]]
        if not ev["wraps"] and before and not late_writes(dict(ev, wraps=[max(before)])):
            # a wrap the child ran before this request reached it still covers the request when the child wrote nothing
            # after that wrap's turn (measured: a child that wrapped on its own a turn before the parent asked was "no wrap"
            # under --wait and "fold" under the plain check). A write after it (a later job) keeps it uncounted, as before.
            ev["wraps"] = [max(before)]
    notes = parent_wait_notes(c["parent_path"], c["local"], as_of)
    ask = open_ask(ev, notes, c["parent"])
    gw = go_wait(ev, notes, c["parent"])
    commits = child_commits(c["cli"], ev["first"][:19])
    reasons = []
    if not as_of and c["status"] == "busy":
        reasons.append("まだ動いている (turn の途中)")
    if not as_of and c["status"] == "waiting":
        reasons.append(WAITING_TEXT)
    pend = unanswered_send(c, ev) if not as_of and c["status"] not in ("busy", "waiting") else ""
    if pend:
        reasons.append(f"親が {_local_hm(pend)} に子へ送った message が、 子の最後の turn の終わりより後 = 配達待ちか、 届いて子の"
                       " turn が始まる前 (app は archive を断る) → `--wait` で子がそれに答えて turn を終えるのを待ってから照合し直す"
                       " (wrap を頼んだ後は、 子の turn が終わるまで子に message を送らない)")
    try:
        bg = BG_TASKS(c["cli"]) if not as_of else None
    except Exception:
        bg = None  # cannot count = no reason (the app's refusal is the backstop)
    if bg:
        reasons.append("子の" + sbt.headline(bg) + ": " + " / ".join(sbt.describe(t) for t in bg)
                       + " → " + sbt.child_next_step(bg))
    if ask:
        reasons.append(_ask_text(ask))
    if gw:
        reasons.append(f"依頼元の go を待って止まっている ({_local_hm(gw['at'])} に hand-off の手順 0 = model・effort が頼んだ値と違う"
                       " で止まり、 その後に親の message が無い。 本人待ちではない)")
    talking = owner_after_parent(ev, c["parent"], _epoch(as_of) if as_of else None)
    # the person said in the parent's window, after the last word in the child's window, that the child may be folded
    consent = _owner_close_after(c["parent_path"], talking["at"], as_of) if talking else ""
    if talking and not consent:
        reasons.append(_talking_text(talking))
    jd = judge_window(ev)
    wr = (_judge_text(jd) if jd else _wrap_reason(ev, c["parent"], earlier_wraps)) if need_wrap else ""
    if wr:
        reasons.append(wr)
    held = child_touches(c["cli"], load_board(CHECK_ROOTS, ev["first"][:19]), instance_name(), as_of) if CHECK_ROOTS else []
    if held:
        reasons.append(f"子が掲示板で宣言した file (touch) を手放していない: {', '.join(held[:4])}{' ほか' if len(held) > 4 else ''}"
                       " (書く途中で止まったかも = 子の最後の返事を読み、 終えたなら子に手放させてから畳む)")
    cont = _continue_later(ev, c["parent"])
    if cont:
        reasons.append(cont)
    bad = [x for x in commits if not x["pushed"] and not x.get("landed")]
    if bad:
        reasons.append("push されていない commit: " + ", ".join(f"{os.path.basename(x['repo'])} {x['sha']}" for x in bad))
    left = uncommitted_writes(ev) if not as_of else []  # the worktree now: a replay of a past scene cannot read it
    if left:
        reasons.append(f"子が{UNCOMMITTED_WRITES}: {', '.join(left[:4])}{' ほか' if len(left) > 4 else ''}"
                       " (子に commit させるか戻させる。 他の窓に渡すなら持ち主と期日を記録 ="
                       " stale-worktree-changes.py keep / handoff、 中身が別の所にあるだけでは渡したことにならない)")
    return {"target": target, "found": True, "ok": not reasons, "reasons": reasons, "local": c["local"], "title": c["title"],
            "status": c["status"], "archived": c["archived"], "last_wrap": max(ev["wraps"], default=""),
            "last_turn_end": max(ev["stops"], default=""), "commits": commits, "open_ask": ask, "go_wait": gw,
            "background": bg, "unanswered_send": pend, "as_of": as_of, "judge": jd, "close_consent": consent,
            "talking": bool(talking and not consent), "added": sorted({f for fs in (ev.get("added") or {}).values() for f in fs})}


WRAP_MISSING = "wrap の記録が無い"


def wrap_first(r: dict) -> bool:
    """The only thing keeping the child is its missing wrap (and commits the wrap will push): the next step is to ask for
    the wrap, not to ask the person whether to fold (measured: a parent dropped this reason from its question to the
    person, and the person's 「畳んで」 answered a question that hid it)."""
    rs = r.get("reasons") or []
    return any(x.startswith(WRAP_MISSING) for x in rs) and all(
        x.startswith((WRAP_MISSING, "push されていない commit", "子が" + UNCOMMITTED_WRITES)) for x in rs)


def render(rows: list[dict]) -> str:
    lines = []
    for r in rows:
        lines.append(f"{'✅ 畳んでよい' if r['ok'] else '⏸ 残す'}  {r.get('title') or r['target']} ({r.get('local') or r['target']})")
        if not r["found"]:
            lines.append("    " + r["reasons"][0])
            continue
        if wrap_first(r):
            lines.append(f"    → 次の一手 = 先に wrap skill を頼む (本人に畳むかを聞く前に): {_then(model_step(r.get('local') or ''))}"
                         f"子へ SendMessage で「{WRAP_ASK_TEXT}」"
                         f" と送り、 同じ turn に Bash の run_in_background で `python3 ~/Claude/claude-config/scripts/child-wrap-check.py"
                         f" --wait {r['local']}` を出す")
        elif any(x.startswith(WRAP_MISSING) for x in r.get("reasons") or []):
            # measured: with another reason beside it (the person talking with the child), the parent dropped this one from
            # its question to the person
            lines.append("    → 次の一手 = 下の理由が片づいてから、 畳む前に wrap skill を頼む (" + _then(model_step(r.get("local") or ""))
                         + "送る文 = 「" + WRAP_ASK_TEXT + "」)。"
                         " 本人に畳むかを聞くなら、 「wrap の記録が無い」 も並べて、 理由を全部書く")
        if r.get("added"):
            lines.append("    · 締めの後の書き足し (締めに入ると数えた): " + ", ".join(os.path.basename(f.rstrip("/")) for f in r["added"][:6]))
        lines.append(f"    動き={r['status']}  最後の turn の終わり={_local_hm(r['last_turn_end']) if r['last_turn_end'] else 'なし'}"
                     f"  wrap={_local_hm(r['last_wrap']) if r['last_wrap'] else 'なし'}"
                     + ("  (archive 済み)" if r["archived"] else ""))
        if r.get("judge"):
            lines.append(f"    盲検の判定の窓 (sandbox {r['judge']['slug']}、 {r['judge']['state']}) = wrap は頼まない"
                         " (回収済みで回収の後に変わっていないことを終えた根拠にする)")
        if r.get("close_consent"):
            lines.append(f"    本人が親の窓で {_local_hm(r['close_consent'])} に畳んでよいと言った = 子の窓の本人の発言は理由にしない")
        if r["commits"]:
            mark = lambda x: ("" if x["pushed"] else  # noqa: E731
                              f" (未 push だが中身は upstream にある = {'patch-id が同じ' if x.get('landed') == 'patch-id' else 'file の中身'})"
                              if x.get("landed") else " (未 push)")
            lines.append("    commit: " + ", ".join(f"{os.path.basename(x['repo'])} {x['sha']}{mark(x)}"
                                                 for x in r["commits"][:8]) + (" ほか" if len(r["commits"]) > 8 else ""))
        if r.get("background") is None and not r.get("as_of"):
            lines.append("    (子の背景の作業は数えられなかった = ✅ でも app が断ることがある。 断られたら子に自分の背景の作業を並べてもらう)")
        for why in r["reasons"]:
            lines.append("    → " + why)
    return "\n".join(lines)


def turn_done_after(target: str, since: float) -> tuple[bool, str]:
    c = locate(target)
    if not c:
        return True, "見つからない"
    if c["status"] == "busy":
        return False, "動いている"
    if c["status"] == "waiting":
        return False, WAITING_TEXT
    ev = scan_child(c["path"])
    ends = [_epoch(s) for s in ev["stops"][-3:] if s]
    if (c["edge"] and c["edge"] > since) or any(e > since for e in ends):
        pend = unanswered_send(c, ev)
        if pend and c["status"] != "(not live)":  # the parent wrote again after that turn end: the child still has to answer it
            return False, f"親の {_local_hm(pend)} の message にまだ答えていない"
        if pend:  # no process to answer it: waiting would only run into the time-out; the check names the message
            return True, f"終わった (process が無い = 親の {_local_hm(pend)} の message は届いていない)"
        return True, "終わった"
    if c["status"] == "(not live)":
        return True, "process が無い (turn は始まっていない)"
    return False, "まだ始まっていない"


def last_parent_wrap(target: str) -> str:
    """The latest wrap request from the child's parent as it landed in the child's window ('' when none)."""
    c = locate(target)
    if not c or not c["parent"]:
        return ""
    ev = scan_child(c["path"])
    off = _called_off(ev, c["parent"])
    return max((ts for ts, frm in ev["peer_wraps"] if frm == c["parent"] and ts > off), default="")


def since_for(target: str, given: float | None, start: float, told: set | None = None) -> float | None:
    """The time the watch counts from for one child: the parent's last wrap request (a recent one = after the watch
    started minus RECENT_REQUEST_MIN). A given --since later than that request is lowered to it (said once). Without a
    given --since and without a recent request, None for the first DELIVERY_GRACE_S seconds (the request may not have
    landed yet = do not count the child's previous turn end), then the old default (start - 60 s)."""
    req = last_parent_wrap(target)
    req_e = _epoch(req) if req else None
    if req_e is not None and req_e < start - RECENT_REQUEST_MIN * 60:
        req_e = None  # an earlier job's request
    if given is not None:
        if req_e is not None and given > req_e:
            if told is not None and target not in told:
                told.add(target)
                print(f"↩︎ {target}: --since ({_local_hm(_iso(given))}) は親の最後の wrap の依頼 ({_local_hm(req)}) より後 = 依頼の時刻から数える")
            return req_e
        return given
    if req_e is not None:
        return req_e
    return None if time.time() - start < DELIVERY_GRACE_S else start - 60


def wait(targets: list[str], given: float | None, max_minutes: float, interval: float = 20.0,
         start: float | None = None) -> tuple[int, dict[str, float]]:
    """Wait until at least one child's turn has ended after its own start (since_for); (0, {child done: its start}) or
    (3, {}) on time-out. Measured: waiting for all of them left the child that finished first idle until the person noticed."""
    start = time.time() if start is None else start
    deadline = time.time() + max_minutes * 60
    told: set = set()
    while True:
        states, starts = {}, {}
        for t in targets:
            s0 = since_for(t, given, start, told)
            starts[t] = s0
            states[t] = (False, "依頼が子の窓に届くのを待っている") if s0 is None else turn_done_after(t, s0)
        done = {t: starts[t] for t, (d, _) in states.items() if d}
        if done:
            return 0, done
        if time.time() > deadline:
            print("⌛ 待ち切れなかった: " + ", ".join(f"{t} ({why})" for t, (d, why) in states.items() if not d))
            return 3, {}
        time.sleep(interval)


def _watch_running(local: str) -> bool:
    """A `--wait` / `--wait-due` watch on this child is running (on this machine)."""
    try:
        ps = subprocess.run(["ps", "-ax", "-o", "command="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        ps = ""
    return any("child-wrap-check.py" in ln and "--wait" in ln and local in ln for ln in ps.splitlines())


def _roots_args() -> str:
    if ROOTS_FROM_CONFIG and ROOTS_FROM_CONFIG == RAW_ROOTS:
        return ""  # the suggested command reads the same config (no copy of the roots in it)
    return " ".join("--board-root '" + r.replace(os.path.expanduser("~"), "~", 1) + "'" for r in RAW_ROOTS)


def _wait_due_cmd(locals_: list[str]) -> str:
    return (f"python3 ~/Claude/claude-config/scripts/child-wrap-check.py --wait-due {' '.join(locals_)} {_roots_args()}"
            .strip())


def _local_of(to: str) -> str:
    """A SendMessage `to` as the session's local_… id: as is, or a live session's `uds:` address looked up ('' otherwise)."""
    if to.startswith("local_"):
        return to
    if to.startswith("uds:"):
        for s_ in sm.live_sessions():
            if s_.get("address") == to and str(s_.get("host") or "").startswith("local_"):
                return s_["host"]
    return ""


def hook_sendmessage(inp: dict, rule: str) -> str:
    """additionalContext for a SendMessage that asks one's own child to wrap; '' otherwise."""
    if inp.get("tool_name") != "SendMessage":
        return ""
    ti = inp.get("tool_input") or {}
    to, msg = str(ti.get("to") or ""), str(ti.get("message") or "")
    if wrap_kind(msg) != "request":
        return ""
    to = _local_of(to)
    if not to:
        return ""
    me, child = ds.find(str(inp.get("session_id") or "")), ds.find(to)
    if not me or not child or child.get("parent") != me.get("local_id") or child.get("detached"):
        return ""  # a detached session (the chore conductor) is no longer the parent's child (measured: nudged for it)
    if _watch_running(to) or stw.running(str(me.get("cli_id") or "")):
        return ""
    return ("🧺 child-wrap-check: 子 (" + (child.get("title") or to) + ") に wrap を頼んだ。 ほかの子が動いている間は、 子の turn の終わりで"
            " app はこの session を起こさない (知らせは本人の次の発言まで待たされる、 実測)。 この turn のうちに Bash を"
            " run_in_background で `python3 ~/Claude/claude-config/scripts/child-wrap-check.py --wait-stalled`"
            " を出す (この窓に 1 本で足りる = 締めを頼んだ子の全部と、 通信が切れて止まった窓を見る。 id は要らない)。 子の turn が終わるとこの session が起こされ、 畳んでよいかの照合が出る。"
            + (f" 規則 = {rule}" if rule else ""))


# ---------------------------------------------------------------- board side (--finished / --hook-accept / --hook-stop)

def instance_name() -> str:
    """The board's instance for this machine (board.py writes agent@<short hostname>)."""
    return os.environ.get("CHILD_WRAP_INSTANCE") or "claude@" + socket.gethostname().split(".")[0]


CONFIG_NAME = "child-wrap-check.json"  # in the personal layer: {"board_roots": ["<board dir or glob>", ...]}


def _personal_layer() -> str:
    """The personal layer (lib/find-personal-layer.sh's rule: env CLAUDE_PERSONAL_LAYER, `none` = none, else the one dir
    beside this repo with a .claude-personal-layer marker), '' when none or more than one."""
    env = os.environ.get("CLAUDE_PERSONAL_LAYER", "")
    if env == "none":
        return ""
    if env:
        p = os.path.expanduser(env)
        return p if os.path.isfile(os.path.join(p, ".claude-personal-layer")) else ""
    hits = glob.glob(os.path.join(HERE, os.pardir, os.pardir, "*", ".claude-personal-layer"))
    return os.path.dirname(os.path.realpath(hits[0])) if len(hits) == 1 else ""


def config_roots() -> list[str]:
    """The board roots from the config (env CHILD_WRAP_CONFIG, else <personal layer>/child-wrap-check.json), [] when none:
    the one place the hooks and a hand-typed check read them from (measured: the hooks passed the roots and a plain
    `child-wrap-check.py <child>` passed none, so the same child read differently by hand and from the hook)."""
    path = os.environ.get("CHILD_WRAP_CONFIG")
    if path is None:
        pl = _personal_layer()
        path = os.path.join(pl, CONFIG_NAME) if pl else ""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as fh:
            roots = (json.load(fh) or {}).get("board_roots") or []
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    return [str(r) for r in roots if isinstance(r, str) and r.strip()]


def board_roots(extra: list[str] | None = None) -> list[str]:
    raw = list(extra or []) + [x for x in (os.environ.get("CHILD_WRAP_BOARD_ROOTS") or "").split(os.pathsep) if x]
    out = []
    for r in raw:
        for p in sorted(glob.glob(os.path.expanduser(r))) or [os.path.expanduser(r)]:
            if os.path.isdir(os.path.join(p, "events")) and p not in out:
                out.append(p)
    return out


def _compact(iso: str) -> str:
    """'2026-01-02T03:04:05' → '20260102T030405Z' (the board's event file names start with this)."""
    s = re.sub(r"[^0-9T]", "", iso[:19])
    return s + "Z" if len(s) == 15 else ""


def load_board(roots: list[str], since: str = "") -> list[dict]:
    """The boards' events, with since only those written after it. A thread directory that has not changed since then holds
    none of them and is not listed: this runs in a Stop hook, and listing every file of a large board took a second there."""
    prefix, out = _compact(since) if since else "", []
    floor = calendar.timegm(time.strptime(since[:19], "%Y-%m-%dT%H:%M:%S")) if prefix else 0
    for root in roots:
        files = [os.path.join(d, n) for d in glob.glob(os.path.join(root, "events", "*", "*", ""))
                 if os.path.getmtime(d) >= floor for n in os.listdir(d) if n.endswith(".json") and n[:16] >= prefix]
        for p in files:
            try:
                with open(p, encoding="utf-8") as fh:
                    d = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(d, dict):
                out.append(d)
    return out


def _actor(e: dict) -> dict:
    a = e.get("actor")
    return a if isinstance(a, dict) else {}


def _by_child(e: dict, cli: str, instance: str) -> bool:
    """The event was posted by the child on this machine (actor.task starts with its transcript id, or the child posted
    under its own id)."""
    a = _actor(e)
    sid, m = str(a.get("session_id") or ""), ID8.match(str(a.get("task") or ""))
    return a.get("instance") == instance and ((m and m.group(1) == cli[:8]) or bool(cli and sid == cli))


def _let_go_at(es: list[dict], cli: str, instance: str) -> str:
    """When the child stopped holding this request: it released its claim, the request was handed over to another
    assignee, or another session claimed it after the child's lease ran out (the board clears the claim on all three).
    '' while the child holds it. A release is matched to the claim it releases, not to its poster (measured: the child's
    release carried the task "workflow", and a requester's proxy release its own id).
    A claim posted under the role id without a window's name (no transcript id in actor.task), on this machine, under a
    role the child had claimed this request with, is the child taking its claim up again (measured twice: a resident desk
    took its claim up after a night, the board recorded the task "workflow", and its requester was told to fold it). A
    later window that takes the role over carries its own id there (the hand-off text gives it --session-name)."""
    held, at, roles = False, "", set()
    for e in sorted(es, key=lambda x: str(x.get("created_at") or "")):
        k, t = e.get("kind"), str(e.get("created_at") or "")
        if k == "claim":
            a = _actor(e)
            own = _by_child(e, cli, instance) or (a.get("instance") == instance and not ID8.match(str(a.get("task") or ""))
                                                  and str(a.get("session_id") or "") in roles)
            if own:
                roles.add(str(a.get("session_id") or ""))
            at = "" if own else (t if held else at)
            held = own
        elif held and (k == "release" or (k == "handover" and e.get("handover_role") == "assignee")):
            held, at = False, t
    return at


ENDED = ("accept", "abandoned")  # the board's two ends of a request (ai-collaboration board/board_workflow.py)


def board_state(cli: str, events: list[dict], instance: str, as_of: str = "") -> dict:
    """The child's requests on the board: claimed (this machine), open ones, the ones it let go of, and when the last of
    them was settled (accepted, withdrawn by its requester, or let go of by the child). A withdrawn request is over like an
    accepted one, but is no receipt (accepted_at does not move). A request the child let go of is not the child's open work:
    letting go is the requester's decision to fold the child, the wait lives on the board, and a new window takes the
    request up (measured: the requester's next request to the child's role, waiting on an answer from outside the child's
    window, kept the child for hours as "open"). A wait the requester keeps the child for (its question to the person,
    tied to the child's request in the question ledger) is read in finished_state, not here."""
    evs = [e for e in events if not (as_of and str(e.get("created_at") or "")[:19] > as_of[:19])]
    by_req: dict[str, list[dict]] = collections.defaultdict(list)
    for e in evs:
        if e.get("request_id"):
            by_req[e["request_id"]].append(e)
    mine, roles = set(), set()
    for e in evs:
        if e.get("kind") not in ("claim", "submit") or not e.get("request_id") or not _by_child(e, cli, instance):
            continue
        sid = str(_actor(e).get("session_id") or "")
        mine.add(e["request_id"])
        if sid and sid != cli:
            roles.add(sid)
    accepted = {rid: max(str(e.get("created_at") or "") for e in es if e.get("kind") == "accept")
                for rid, es in by_req.items() if any(e.get("kind") == "accept" for e in es)}
    withdrawn = {rid: max(str(e.get("created_at") or "") for e in es if e.get("kind") == "abandoned")
                 for rid, es in by_req.items() if rid not in accepted and any(e.get("kind") == "abandoned" for e in es)}
    released = {}
    for rid in mine:
        if rid not in accepted and rid not in withdrawn:
            at = _let_go_at(by_req.get(rid, []), cli, instance)
            if at:
                released[rid] = at
    open_ = sorted(r for r in mine if r not in accepted and r not in withdrawn and r not in released)
    for rid, es in by_req.items():
        if rid in mine or rid in accepted or rid in withdrawn:
            continue
        req = next((e for e in es if e.get("kind") == "request"), None)
        tgt = str(((req or {}).get("assignee") or {}).get("session_id") or "")
        if tgt and (tgt in roles or tgt == cli):
            open_.append(rid)
    threads = {rid: str(by_req[rid][0].get("thread_id") or rid) for rid in set(mine) | set(open_) if by_req.get(rid)}
    done = bool(mine) and not open_
    acc, gone = [accepted[r] for r in mine if r in accepted], [withdrawn[r] for r in mine if r in withdrawn]
    return {"claimed": sorted(mine), "open": open_, "threads": threads, "released": sorted(released),
            "withdrawn": sorted(r for r in mine if r in withdrawn),
            "accepted_at": max(acc, default="") if done else "",
            # the Stop net stops once per (child, settled_at, state): letting go later is a new settle (measured: the
            # net stopped once at the accept, and stayed silent after the next request was let go of)
            "settled_at": max(acc + gone + list(released.values()), default="") if done else "",
            "settled_how": "" if not done else max([(t, "受け取り") for t in acc] + [(t, "取り下げ") for t in gone]
                                                   + [(t, "手放し") for t in released.values()], default=("", ""))[1]}


def children_of(parent_local: str, days: float | None = CHILD_DAYS) -> list[dict]:
    """App records whose spawnedFrom is the parent, touched in the last `days` days (None = of any age: the close plan,
    since the app folds a window's old children with it too. Measured: a window stopped for weeks showed only some of its
    open children, and the plan said it may be closed once those were folded)."""
    out, cutoff = [], 0 if days is None else time.time() - days * 86400
    for p in glob.glob(os.path.join(ds.root(), "*", "*", "local_*.json")):
        try:
            if os.path.getmtime(p) < cutoff:
                continue
            with open(p, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError:
            continue
        if parent_local not in raw:
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        sf = d.get("spawnedFrom") if isinstance(d.get("spawnedFrom"), dict) else {}
        if sf.get("sessionId") != parent_local:
            continue
        out.append({"local": str(d.get("sessionId") or ""), "cli": str(d.get("cliSessionId") or ""),
                    "title": str(d.get("title") or ""), "archived": bool(d.get("isArchived")),
                    "detached": bool(d.get("lineageDetached")), "created_ms": d.get("createdAt") or 0})
    return out


def parent_actions(parent_path: str, child_local: str, as_of: str = "") -> dict:
    """The parent's wrap requests and retractions (SendMessage, wrap_kind) and archive calls for this child (timestamps)."""
    out = {"wraps": [], "unwraps": [], "archives": []}
    if not parent_path or not child_local:
        return out
    try:
        fh = open(parent_path, encoding="utf-8", errors="replace")
    except OSError:
        return out
    with fh:
        for line in fh:
            if child_local not in line or '"assistant"' not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            ts = _ts(e)
            if not isinstance(e, dict) or e.get("type") != "assistant" or (as_of and ts[:19] > as_of[:19]):
                continue
            for b in (e.get("message") or {}).get("content") or []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                    continue
                name, inp = str(b.get("name") or ""), b.get("input") or {}
                to_child = name == "SendMessage" and str(inp.get("to") or "") == child_local
                kind = wrap_kind(str(inp.get("message") or "")) if to_child else ""
                if kind:
                    out["wraps" if kind == "request" else "unwraps"].append(ts)
                elif name.endswith("archive_session") and str(inp.get("session_id") or "") == child_local:
                    out["archives"].append(ts)
    return out


_ASKS_ENGINE: list = []  # [module or None], loaded once


def _asks_engine():
    if not _ASKS_ENGINE:
        m = None
        try:
            spec = _ilu.spec_from_file_location("board_asks_for_child_wrap",
                                                os.environ.get("CHILD_WRAP_ASKS_ENGINE") or ASKS_ENGINE_DEFAULT)
            m = _ilu.module_from_spec(spec)
            spec.loader.exec_module(m)
        except Exception:
            m = None
        _ASKS_ENGINE.append(m)
    return _ASKS_ENGINE[0]


def asks_ledgers(roots: list[str]) -> list[list[dict]]:
    """The records of each board's question ledger (the engine's ledger_path per board root; one ledger is read once).
    [] when the engine is missing or no ledger can be read."""
    eng = _asks_engine()
    out, seen = [], set()
    if not eng:
        return out
    for root in roots:
        try:
            p = str(eng.ledger_path(root))
        except Exception:
            continue
        if p in seen:
            continue
        seen.add(p)
        try:
            recs = eng.load(p)
        except Exception:
            continue
        if recs:
            out.append(recs)
    return out


def lazy_asks(roots: list[str]):
    """A callable that reads the ledgers on its first call (most Stops never reach a child whose requests are all closed)."""
    box: list = []

    def get() -> list[list[dict]]:
        if not box:
            box.append(asks_ledgers(roots))
        return box[0]
    return get


def tied_asks(ledgers: list[list[dict]], rids: list[str], as_of: str = "") -> list[dict]:
    """The questions put to the person whose key names one of these requests (request:<id>, request:<id>#N), with their
    state at as_of: label, status (open / answered / withdrawn), text, the request, `at` (asked or last reworded),
    `deferred` (an answer that only put it off), `answered_at` and `quote` (the last settled answer)."""
    eng = _asks_engine()
    want, out = set(rids), []
    if not eng or not want:
        return out
    settled_kinds = tuple(getattr(eng, "SETTLED", ("label", "order", "content", "confirmed")))
    for recs in ledgers:
        rs = [r for r in recs if not (as_of and str(r.get("created_at") or "")[:19] > as_of[:19])]
        try:
            st = eng.state(rs)
        except Exception:
            continue
        for a in st.values():
            hit = sorted({m.group(1) for k in (a.get("keys") or []) for m in [REQUEST_KEY.match(str(k))] if m} & want)
            if not hit:
                continue
            answers = a.get("answers") or []
            done = [x for x in answers if x.get("binding") in settled_kinds and not x.get("defer")
                    and a.get("label") in (x.get("labels") or [])]
            out.append({"label": str(a.get("label") or ""), "status": str(a.get("status") or ""), "request": hit[0],
                        "text": str(a.get("text") or ""),
                        "at": max([str(a.get("created_at") or "")] + [str(w.get("created_at") or "") for w in a.get("rewords") or []]),
                        "deferred": any(x.get("defer") for x in answers),
                        "answered_at": str(done[-1].get("created_at") or "") if done else "",
                        "quote": str(done[-1].get("quote") or "") if done else ""})
    return out


def _asked_text(t: dict) -> str:
    return (f"依頼元が本人に出した問い {t['label']} がこの子の依頼 {t['request']} に結ばれて開いている"
            f" ({_local_hm(t['at'])} から): {t['text'][:100]}")


def _relay_text(t: dict) -> str:
    return (f"本人が {_local_hm(t['answered_at'])} に問い {t['label']} (依頼 {t['request']}) に答えた:"
            f" 「{t['quote'][:100]}」。 その後に依頼元からこの子への message も、 この子の役宛ての次の依頼も無い")


def waiting_work(cli: str, as_of: str = "") -> list[dict]:
    """The child's live background work that keeps it from the fold (rule 10): computing, or a watch on something
    outside the board (the owner's action in an app, a file to appear) = any task but this layer's coordination watches
    (session_background_tasks.COORDINATION_FORMS: the board's watch, this tool's --wait, the launch check). Live = the
    task lister; with as_of = the transcript's record of that moment (a replay). [] when it cannot be counted (the close
    check and the app's refusal stay the backstop). Measured: a worker's watch waiting for the owner to fold
    a section in an app was live, this judgment read the worker as idle and due, the requester had the watch stopped and
    folded the worker, and nothing noticed the owner's fold after that."""
    try:
        tasks = sbt.tasks_at(sm.transcript_path(cli) or "", as_of) if as_of else BG_TASKS(cli)
    except Exception:
        return []
    return [t for t in (tasks or []) if not t.get("coordination")]


def _bg_text(tasks: list[dict]) -> str:
    if all(t["kind"] == "unknown" for t in tasks):
        return "子の" + sbt.headline(tasks) + " (畳む番でない): " + " / ".join(sbt.describe(t) for t in tasks[:3])
    return ("子の背景の作業が生きている = 外の待ちの見張りか計算の途中 (畳む番でない): "
            + " / ".join(sbt.describe(t) for t in tasks[:3]) + (" ほか" if len(tasks) > 3 else ""))


def finished_state(child: dict, parent_local: str, parent_path: str, events: list[dict], instance: str,
                   as_of: str = "", asks=None) -> dict:
    """asks = the question ledgers (list, or a callable returning it = lazy_asks); None = no questions known."""
    row = dict(child, parent=parent_local, state="", accepted_at="", settled_at="", reasons=[], hours=None, threads={})
    b = board_state(child["cli"], events, instance, as_of)
    row["threads"], row["accepted_at"], row["settled_at"] = b["threads"], b["accepted_at"], b["settled_at"]
    row["released"] = [b["threads"].get(r, r) for r in b["released"]]
    row["settled_how"] = b["settled_how"]
    if not b["claimed"]:
        row["state"] = "no-board"
        return row
    if b["open"]:
        row["state"] = "open"
        row["open"] = [b["threads"].get(r, r) for r in b["open"]]
        return row
    acts = parent_actions(parent_path, child["local"], as_of)
    if as_of and any(t[:19] <= as_of[:19] for t in acts["archives"]):
        row["state"] = "archived"
        return row
    ev = scan_child(sm.transcript_path(child["cli"]) or "", as_of)
    now = _epoch(as_of) if as_of else time.time()
    row["hours"] = round((now - _epoch(b["settled_at"])) / 3600, 1)
    if as_of:
        busy = bool(ev["replies"]) and max(ev["replies"]) > max(ev["stops"], default="")
    else:
        busy = any((s["sessionId"] == child["cli"] or s["host"] == child["local"]) and s["status"] in ("busy", "waiting")
                   for s in sm.live_sessions())
    if busy:
        row["state"] = "busy"
        return row
    ask = open_ask(ev, parent_wait_notes(parent_path, child["local"], as_of), parent_local)
    talking = owner_after_parent(ev, parent_local, now)
    if ask:
        row["reasons"].append(_ask_text(ask))
    if talking:
        row["reasons"].append(_talking_text(talking))
    landed = [ts for ts, frm in ev["peer_wraps"] if frm == parent_local]  # sent to the child's uds address too
    off = _called_off(ev, parent_local, acts["unwraps"])
    # wrap requests count from the last accept, not from a later let-go (settled_at): the parent asks for the wrap before
    # the child releases its last request (measured shape: the wrap request a minute or two before the release)
    wraps = sorted(t for t in acts["wraps"] + ev["wraps"] + landed if t[:19] >= b["accepted_at"][:19] and t > off)
    # The requester's question to the person, tied to a request of the child that the child still holds (accepted, not
    # let go of), keeps the child before any wrap is asked: the answer comes to the requester's window and goes on to the
    # child, who applies in the same window (measured: folding the child between a question and its answer a minute
    # later, then raising a new window that read the earlier window's context again). A let-go request or a wrap
    # request = the requester decided to fold, and the question does not keep the child.
    held = [r for r in b["claimed"] if r not in b["released"] and r not in b["withdrawn"]]
    tied = tied_asks((asks() if callable(asks) else asks) or [], held, as_of) if held and not wraps else []
    waiting = [t for t in tied if t["status"] == "open" and not t["deferred"] and t["at"]
               and (ASKED_HOLD_H is None or now - _epoch(t["at"]) < ASKED_HOLD_H * 3600)]

    def sent_after(at: str) -> bool:
        return (any(ts[:19] > at[:19] for ts, frm in ev["peers"] if frm == parent_local)
                or any(ts[:19] > at[:19] for ts in parent_sends(parent_path, child, as_of)))
    relay = [t for t in tied if t["status"] == "answered" and t["answered_at"]
             and t["answered_at"][:19] > (b["settled_at"] or "")[:19] and not sent_after(t["answered_at"])]
    if row["reasons"]:
        if talking and talking.get("answered_at") and not ask:
            row["state"], row["answered_at"] = "answered", talking["answered_at"]
            row["answered_min"] = round((now - _epoch(talking["answered_at"])) / 60)
        elif ask and not ask["owner_only"] and not talking and waiting:
            # the child's question of judgment went on to the person (the requester asked it in its own window)
            row["state"], row["wait_since"] = "asked", waiting[-1]["at"]
            row["reasons"].append(_asked_text(waiting[-1]))
        elif ask and not ask["owner_only"] and not talking:
            # 判断の問いだけが残る = 規則 9 で親が答える番 (見張りに回すと、 見張りはその問いが消えるのを待ち、 親は見張りが
            # 起きるのを待つ = 互いの待ち、 実測)。 本人だけの問い・本人が子と話している途中は従来どおり残して見張る
            row["state"], row["wait_since"] = "judge", ask["at"]
        else:
            row["state"] = "owner"
            row["wait_since"] = (ask or talking or {}).get("at", "")
        return row
    if waiting:
        row["state"], row["wait_since"] = "asked", waiting[-1]["at"]
        row["reasons"].append(_asked_text(waiting[-1]))
        return row
    if relay:
        row["state"], row["wait_since"] = "relay", relay[-1]["answered_at"]
        row["reasons"].append(_relay_text(relay[-1]))
        return row
    # a blind judge window is folded without a wrap: collected and unchanged = wrapped (check and archive), else due with
    # the collection as its step (no wrap request = the next round stays independent)
    jd = judge_window(ev)
    if jd:
        row["judge_sandbox"] = jd["slug"]
        row["state"] = "wrapped" if jd["state"] in JUDGE_DONE else "due"
        if row["state"] == "due":
            row["reasons"].append(_judge_text(jd))
        return row
    # a turn end counts only when the child started replying after the request (measured: the child's previous turn
    # ended 3 s after the parent's SendMessage, before the message was delivered)
    last = wraps[-1] if wraps else ""
    if last in ev["wraps"]:
        started = last
    else:  # from the delivery of the parent's message in the child's window
        got = min((ts for ts, frm in ev["peers"] if frm == parent_local and last and ts >= last), default=last)
        started = min((r for r in ev["replies"] if got and r > got), default="")
    if not wraps:
        bg = waiting_work(child["cli"], as_of)
        if bg:
            # the child still waits on something outside the board, or computes: not the fold yet. A wrap the parent
            # already asked for is not held here (the close check makes the child stop its watches before the archive)
            row["state"], row["background"] = "bg", bg
            row["reasons"].append(_bg_text(bg))
            return row
        row["state"] = "due"
    elif started and any(s > started for s in ev["stops"]):
        # the same rule as check_child / the archive guard: work written after the wrap's turn is not wrapped (measured:
        # the Stop net said "wrapped = check and archive" while the check said the later work was unwrapped)
        ev_w = dict(ev)
        _drop_called_off(ev_w, off)
        if late_writes(ev_w) or ev_w["switch_wait"] or ev_w["bare_start"]:
            row["state"] = "due"
            row["reasons"].append(_wrap_reason(ev_w, parent_local))
        else:
            row["state"] = "wrapped"
    else:
        row["state"] = "wrapping"
    return row


def finished(parent: str, roots: list[str], as_of: str = "", instance: str | None = None) -> list[dict]:
    """--finished for one parent (local_… or transcript id)."""
    prec = ds.find(parent)
    if not prec:
        return []
    kids = [c for c in children_of(prec["local_id"]) if not c["detached"] and (as_of or not c["archived"]) and c["cli"]]
    if as_of:
        kids = [c for c in kids if c["created_ms"] and _iso(c["created_ms"] / 1000) <= as_of[:19]]
    if not kids:
        return []
    since = _iso(min(c["created_ms"] for c in kids) / 1000 - 86400) if all(c["created_ms"] for c in kids) else ""
    events = load_board(roots, since)
    ppath = sm.transcript_path(prec["cli_id"]) or ""
    asks = lazy_asks(roots)
    return [finished_state(c, prec["local_id"], ppath, events, instance or instance_name(), as_of, asks) for c in kids]


def _codex_close():
    spec = _ilu.spec_from_file_location("codex_thread_close", os.path.join(HERE, "codex-thread-close.py"))
    close = _ilu.module_from_spec(spec)
    spec.loader.exec_module(close)
    return close


def _began(cli: str) -> float:
    """When the session's transcript begins (epoch), 0 = unknown. Not the app record's time: a record can be newer than
    the conversation it shows."""
    path = sm.transcript_path(cli)
    try:
        with open(path or "", encoding="utf-8", errors="replace") as fh:
            m = re.search(r'"timestamp"\s*:\s*"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)', fh.read(1 << 18))
    except OSError:
        return 0
    return float(calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))) if m else 0


def codex_children(parent: dict, roots: list[str], request_id: str = "") -> list[dict]:
    """Join the existing Codex check to the Claude parent's roll call, without taking action."""
    if not roots or not parent.get("cli_id"):
        return []
    try:
        close = _codex_close()
        children = close.parent_checks(parent["cli_id"], [Path(r) for r in roots],
                                       parent_agent="claude", request_id=request_id,
                                       since=max(0, _began(parent["cli_id"]) - 86400))
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        return [{"product": "codex", "state": "unverified", "steps": [f"Codex 子の照合不能: {exc}"]}]
    rows = []
    for child in children:
        if child.get("archived"):
            continue
        check = child.get("check") or {}
        state = "held"
        if not child.get("error") and check.get("wrap_only"):
            state = "due"
        elif not child.get("error") and check.get("closable") and check.get("held") is False:
            state = "wrapped"
        rows.append(dict(child, product="codex", state=state, steps=close.parent_child_plan(child, roots)))
    return rows


DONE_STATES = ("due", "wrapped", "archived", "no-board", "judge", "relay", "asked")
# judge / relay = 親が子に答えを送る番 (--wait-due はすぐ返す)。 asked = 本人の答えは親の窓に来る = 見張っても早くならない


def _settled(r: dict) -> bool:
    """--wait-due ends here: the child is the parent's turn again (or gone)."""
    return r["state"] in DONE_STATES or (r["state"] == "answered" and ANSWERED_GRACE_MIN is None
                                         and r.get("answered_min", 0) >= ASK_AFTER_MIN)


def child_row(local: str) -> tuple[dict | None, dict | None]:
    """(child dict as children_of gives, parent's app record) for one child id."""
    rec = ds.find(local)
    if not rec or not rec.get("parent"):
        return None, None
    raw = _raw_record(rec)
    child = {"local": rec["local_id"], "cli": rec["cli_id"], "title": rec["title"], "archived": rec["archived"],
             "detached": bool(raw.get("lineageDetached")), "created_ms": rec.get("created_ms") or 0}
    return child, ds.find(rec["parent"])


def wait_due(targets: list[str], roots: list[str], max_minutes: float, interval: float = 60.0) -> int:
    """Wait until every child is settled (the parent's turn: fold it, or ask the person), then print the states.
    For a child that waits on the person: the person may answer in the child's window hours later, while another child
    of the parent is running, so the app's own turn-end note would not wake the parent (see the docstring)."""
    deadline = time.time() + max_minutes * 60
    while True:
        rows, asks = [], lazy_asks(roots)
        for t in targets:
            child, prec = child_row(t)
            if not child or not prec:
                rows.append({"local": t, "title": "", "parent": "", "state": "archived", "reasons": [], "hours": None,
                             "accepted_at": ""})
                continue
            if child["archived"]:
                rows.append(dict(child, parent=prec["local_id"], state="archived", reasons=[], hours=None, accepted_at=""))
                continue
            events = load_board(roots, _iso(child["created_ms"] / 1000 - 86400) if child["created_ms"] else "")
            rows.append(finished_state(child, prec["local_id"], sm.transcript_path(prec["cli_id"]) or "", events, instance_name(),
                                       asks=asks))
        settled = [r for r in rows if _settled(r)]
        if settled:  # the first child that is the parent's turn ends the watch (the rest are re-watched)
            print(f"🧺 子 {len(settled)} 件が親の番になった ({time.strftime('%H:%M')}):")
            print(render_finished(settled))
            rest = [r["local"] for r in rows if not _settled(r)]
            if rest:
                print(f"⏳ まだ親の番でない子 {len(rest)} 件 → 畳み終えたら、 続けて見張る (run_in_background): `{_wait_due_cmd(rest)}`")
            return 0
        if time.time() > deadline:
            print("⌛ 待ち切れなかった:\n" + render_finished([r for r in rows if not _settled(r)]))
            return 3
        time.sleep(interval)


STALL_LIST_S = 300  # --wait-stalled re-reads the list of children this often (a child started later joins the watch)


def stall_windows(parent: str) -> list[dict]:
    """The parent's window and its children (not archived, not detached) as stalled_windows reads them. `parent` = a local_… or
    transcript id; a window the app has no record of (a terminal session) is listed alone."""
    rec = ds.find(parent)
    cli, local = (rec["cli_id"], rec["local_id"]) if rec else ("" if parent.startswith("local_") else parent, "")
    rows = [{"local": local, "cli": cli, "title": (rec or {}).get("title", ""), "me": bool(cli) and cli == self_id()}] if cli else []
    rows += [{"local": c["local"], "cli": c["cli"], "title": c["title"], "me": False}
             for c in (children_of(local) if local else []) if c["cli"] and not c["archived"] and not c["detached"]]
    return [dict(r, path=sm.transcript_path(r["cli"]) or "") for r in rows]


def with_status(rows: list[dict]) -> list[dict]:
    live = {x["sessionId"]: x["status"] for x in sm.live_sessions()}
    return [dict(r, status=live.get(r["cli"], "")) for r in rows]


def owner_words() -> list[str]:
    """The words the windows use for the person (the personal layer's config, `owner_words`), besides 本人."""
    try:
        with open(os.environ.get("CHILD_WRAP_CONFIG") or os.path.join(_personal_layer(), CONFIG_NAME), encoding="utf-8") as fh:
            got = json.load(fh).get("owner_words")
    except (OSError, ValueError, AttributeError, TypeError):
        got = None
    return ["本人"] + [str(x) for x in got or []]


def waiting_rows(parent: str, roots: list[str], now: float | None = None) -> list[dict]:
    """The lines that only inform: an idle child that still holds a board request (who can move it, by what), and this
    window's own requests whose work was moved to another request that has been accepted."""
    now = time.time() if now is None else now
    windows = [w for w in with_status(stall_windows(parent)) if w.get("status") not in ("busy", "waiting")]
    if not roots or not windows:
        return []
    events, inst = load_board(roots, _iso(now - CHILD_DAYS * 86400)), instance_name()
    by: dict[str, list[dict]] = collections.defaultdict(list)
    for e in events:
        if e.get("request_id"):
            by[e["request_id"]].append(e)
    states = {r: stw.request_state(es) for r, es in by.items()}
    ledgers, words, out = asks_ledgers(roots), owner_words(), []
    prec = ds.find(parent)
    parent_path = sm.transcript_path(prec["cli_id"]) if prec else ""
    net = {r["cli"] for r in stw.stalled(windows, now)}
    for w in windows:
        if w["me"] or w["cli"] in net or (prec and w["cli"] == prec["cli_id"]):
            continue
        held = [r for r in board_state(w["cli"], events, inst)["open"] if r in states]
        say, stopped = stw.last_say(w["path"])
        if not held or not stopped:
            continue
        asks = {}
        for a in tied_asks(ledgers, held):
            q = asks.setdefault(a["request"], {"open": False, "answered_at": "", "sent": False})
            q["open"] = q["open"] or a["status"] == "open"
            q["answered_at"] = max(q["answered_at"], a["answered_at"])
        for q in asks.values():
            q["sent"] = bool(q["answered_at"]) and parent_path and any(
                _epoch(t) > _epoch(q["answered_at"]) for t in parent_sends(parent_path, w))
        tasks = [t for t in (BG_TASKS(w["cli"]) or []) if not t.get("watch")]
        mv = stw.move_of(held, states, asks, say, stopped, now, bool(tasks), words)
        if mv:
            out.append({"cli": w["cli"], "local": w["local"], "title": w["title"], "minutes": int((now - stopped) // 60),
                        "what": mv[0], "who": mv[1], "move": mv[2]})
    for rid, s in states.items() if prec else []:
        req = next((e for e in by[rid] if e.get("kind") == "request"), None)
        end = stw.final_of(rid, states) if s["st"] != "閉" else ""
        if req and end and states.get(end, {}).get("accepted") and _by_child(req, prec["cli_id"], inst) \
                and not any(rid in r["move"] for r in out):
            out.append({"cli": "", "local": "", "title": "依頼 " + rid, "minutes": int((now - states[end]["at"]) // 60),
                        "what": f"仕事は {end} に移って受け取り済み",
                        **dict(zip(("who", "move"), stw.moved_move(rid, s["st"], end)))})
    return out


def show_waiting(parent: str, roots: list[str]) -> str:
    """The waiting rows as text, each kept in observe.jsonl so that hits can be counted later. '' = looked, none."""
    if not roots:
        return "(掲示板の場所が分からない = だれの番かは見ていない。 --board-root か個人層の child-wrap-check.json)"
    try:
        rows = waiting_rows(parent, roots)
    except Exception as e:  # must not hide the main answer, and must not read as "none" either
        return f"⚠️ だれの番かの照合が落ちた ({type(e).__name__}: {str(e)[:120]}) = 見ていない"
    if not rows:
        return ""
    try:
        path = os.path.join(os.path.dirname(stw.Told("x").path), "observe.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(dict(r, at=_iso(time.time()), parent=parent), ensure_ascii=False) + "\n")
    except OSError:
        pass
    return "ほかに止まっている所 (参考。 読んで、 違えば何もしない):\n" + "\n".join(
        f"⏸ {r['title'] or r['cli'][:8]} {r['minutes']} 分 | {r['what']} | 外せる人 = {r['who']} | {r['move']}" for r in rows)


def wrap_ended(windows: list[dict], cache: dict) -> list[dict]:
    """The children whose turn ended after the parent's last wrap request: [{what, cli, local, title, at}]. `cache` keeps the
    answer per child until its transcript or its status changes (a transcript can exceed 100 MB)."""
    out = []
    for w in windows:
        if w["me"] or not w["path"] or w.get("status") in ("busy", "waiting"):
            continue
        try:
            st = os.stat(w["path"])
        except OSError:
            continue
        sig = (st.st_size, st.st_mtime, w.get("status"))
        if cache.get(w["cli"], (None, None))[0] != sig:
            req = last_parent_wrap(w["local"])
            done = bool(req) and turn_done_after(w["local"], _epoch(req))[0]
            cache[w["cli"]] = (sig, _epoch(req) if done else None)
        at = cache[w["cli"]][1]
        if at:
            out.append({"what": "wrap", "cli": w["cli"], "local": w["local"], "title": w["title"], "at": at})
    return out


def wait_stalled(parent: str, max_minutes: float, interval: float = 30.0, **kw) -> int:
    """Run in the parent's background, one per window: ends when a window of `stall_windows` can be resumed after a lost
    connection, or when a child's turn ended after the parent asked it to wrap."""
    rec = ds.find(parent)
    owner = rec["cli_id"] if rec else parent
    pid = stw.running(owner)
    if pid:
        print(f"👀 この窓の見張りはもう回っている (pid {pid}) = 2 本目は要らない")
        return 0
    stw.claim(owner)
    seen: dict = {"at": 0.0, "rows": []}
    cache: dict = {}

    def listing() -> list[dict]:
        if time.time() - seen["at"] >= STALL_LIST_S:
            seen.update(at=time.time(), rows=stall_windows(parent))
        return with_status(seen["rows"])
    rc, rows = stw.wait(listing, owner, max_minutes, interval, also=lambda ws: wrap_ended(ws, cache), **kw)
    again = "`python3 ~/Claude/claude-config/scripts/child-wrap-check.py --wait-stalled`"
    if rc:
        print(f"⌛ 通信で止まった窓も、 締めの終わった子も出なかった ({max_minutes:.0f} 分)。 続けて見張る (run_in_background): {again}")
        return rc
    also = show_waiting(owner, CHECK_ROOTS)
    if also:
        print(also)
    if rows[0].get("what") == "wrap":
        print(f"🧺 頼んだ締めの turn が終わった子 {len(rows)} 件 ({time.strftime('%H:%M')})。 照合:")
        print(render([check_child(r["local"], "", True, _iso(r["at"])) for r in rows]))
        print(f"→ 畳み終えたら、 続けて見張る (run_in_background): {again}")
        return 0
    print(f"📶 通信が切れて止まった窓 {len(rows)} つ ({time.strftime('%H:%M')}):")
    print("\n".join(stw.line(r) for r in rows))
    print(f"→ 1 行ずつ送ったら、 続けて見張る (run_in_background): {again}")
    return 0


def all_parents() -> list[str]:
    out, cutoff = set(), time.time() - CHILD_DAYS * 86400
    for p in glob.glob(os.path.join(ds.root(), "*", "*", "local_*.json")):
        try:
            if os.path.getmtime(p) < cutoff:
                continue
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        sf = d.get("spawnedFrom") if isinstance(d, dict) and isinstance(d.get("spawnedFrom"), dict) else {}
        if sf.get("sessionId") and not d.get("lineageDetached") and not d.get("isArchived"):
            out.add(sf["sessionId"])
    return sorted(out)


STATE_WORDS = {"due": "規則 10 の番 (wrap を頼んでいない)", "wrapped": "wrap は終わっている = 照合して畳む",
               "wrapping": "wrap の途中", "owner": "本人待ち = 残す", "judge": "判断の問いが残っている = 親が答える番 (規則 9)", "answered": "本人の発言に子が答え終えている (裁定待ち = 今は残す)",
               "open": "開いている依頼がある", "busy": "動いている", "no-board": "掲示板に依頼が無い", "archived": "archive 済み",
               "asked": "依頼元が本人に出した問いがこの子の依頼に結ばれて開いている = 残す (答えが出たらこの子に送って同じ窓で当てさせる)",
               "relay": "本人が問いに答えた = 答えの逐語と依頼元の session の id をこの子に送って同じ窓で当てさせる",
               "bg": "背景の作業が生きている (外の待ちの見張りか計算) = 畳む番でない (終われば畳む番)"}


def _settled_words(r: dict) -> str:
    """'受け取り HH:MM', '取り下げ HH:MM' or '手放し HH:MM' = how the last of the child's requests was settled."""
    return (r.get("settled_how") or "受け取り") + " " + _local_hm(r.get("settled_at") or r.get("accepted_at") or "")


def render_finished(rows: list[dict]) -> str:
    lines = []
    for r in rows:
        if r.get("product") == "codex":
            lines.extend(r["steps"])
            continue
        mark = "🧺" if r["state"] in ("due", "wrapped", "relay") else "  "
        h = f"  {_settled_words(r)} から {r['hours']} 時間" if r.get("hours") is not None else ""
        lines.append(f"{mark} [{r['state']}] {r['title'] or r['local']} ({r['local']})  親={r['parent']}{h}  — {STATE_WORDS.get(r['state'], '')}")
        for why in r["reasons"]:
            lines.append("      → " + why)
        if r.get("open"):
            lines.append("      → 開いている依頼: " + ", ".join(r["open"]))
        if r.get("released"):
            lines.append("      → 子が手放した依頼 (開いている依頼に数えない): " + ", ".join(r["released"]))
    return "\n".join(lines)


# --close-plan: what a window has to settle before it closes itself (the wrap-close command, conventions/closing-sweep.md
# #wrap-close). The app archives a parent's idle side sessions with it (the archive_session tool's description) = a child
# kept for the person would be folded without its wrap; the requests this window posted and nobody accepted would lose
# their reviewer. So the plan lists every child sorted by its next step, the requests, and this window's own leftovers.
CLOSE_BUCKETS = (
    ("fold", "🧺 畳む = 照合が通った (archive_session で畳む)"),
    ("ask", "📨 wrap を頼む = 仕事は終えた (頼んで --wait で待ち、 照合が通ったら畳む)"),
    ("parent", "↩ 親の番 = 子の判断の問いに答える・本人の答えを子に送る・go を出す (片づいたら照らし直す)"),
    ("open", "📋 開いている依頼がある = 提出なら検収し、 常駐の依頼なら子に submit を頼んでこの窓が受け取り、 作業中なら待つ"),
    ("wait", "⏳ 待つ = 動いている・wrap の途中・送った message が届く前 (終わるのを見張る)"),
    ("owner", "🙋 閉じない = 本人を待っている・本人がその窓で話している・確認が出たまま (何を待っているかを本人に 1 行)"),
    ("keep", "⏸ 残す = 下の理由が片づくまで"),
)


def self_id(target: str = "") -> str:
    """'' / 'self' = the session running this command (Claude Code puts its transcript id in the Bash env)."""
    t = (target or "").strip()
    return (os.environ.get("CLAUDE_CODE_SESSION_ID") or "") if t in ("", "self") else t


def close_bucket(board: dict | None, chk: dict) -> str:
    """One child's next step for the close plan: the board's state (board = the finished_state row, None without a board
    root) first, then the plain check (the same reasons the archive guard reads)."""
    st = (board or {}).get("state", "")
    if st in ("owner", "answered", "asked"):
        return "owner"
    if st in ("judge", "relay"):
        return "parent"
    if st == "open":
        return "open"
    if st in ("busy", "wrapping", "bg"):
        return "wait"
    if chk.get("status") == "waiting":
        return "owner"
    ask = chk.get("open_ask") or {}
    if chk.get("talking") or ask.get("owner_only"):
        return "owner"
    if ask or chk.get("go_wait"):
        return "parent"  # a question of judgment (rule: the requester answers) / the hand-off's step 0 waiting for go
    if chk.get("ok"):
        return "fold"
    if chk.get("status") == "busy" or chk.get("unanswered_send"):
        return "wait"
    if wrap_first(chk):
        return "ask"
    return "keep"


def own_open_requests(cli: str, events: list[dict], instance: str, kid_clis: set[str] | None = None) -> list[dict]:
    """The requests this window posted (on this machine) that nobody accepted or withdrew: who holds each now (a child of
    this window, a Codex thread, a session on another machine, nobody) and whether it waits for this window's review."""
    by_req: dict[str, list[dict]] = collections.defaultdict(list)
    for e in events:
        if e.get("request_id"):
            by_req[e["request_id"]].append(e)
    out, kid8 = [], {k[:8] for k in (kid_clis or set()) if k}
    for rid, es in by_req.items():
        req = next((e for e in es if e.get("kind") == "request"), None)
        if not req:
            continue
        a = _actor(req)
        m = ID8.match(str(a.get("task") or ""))
        if a.get("instance") != instance or not (str(a.get("session_id") or "") == cli or (m and m.group(1) == cli[:8])):
            continue
        if any(e.get("kind") in ENDED for e in es):
            continue
        holder, state, sub, lease = "", "requested", "", ""
        reviewer = str((req.get("initial_reviewer") or {}).get("session_id") or a.get("session_id") or "")
        for e in sorted(es, key=lambda x: str(x.get("created_at") or "")):
            k, ea = e.get("kind"), _actor(e)
            if k == "handover" and e.get("handover_role") == "reviewer":
                reviewer = str((e.get("target") or {}).get("session_id") or reviewer)
            if k == "claim":
                hm = ID8.match(str(ea.get("task") or ""))
                who = hm.group(1) if hm else str(ea.get("task") or ea.get("session_id") or "?")
                where = ("" if ea.get("instance") == instance else f" @ {ea.get('instance') or '別の機械'}")
                holder = ("子 " if hm and hm.group(1) in kid8 and not where else "") + f"{ea.get('agent') or '?'} {who}{where}"
                state, lease = "working", str(e.get("lease_until") or "")
            elif k == "release" or (k == "handover" and e.get("handover_role") == "assignee"):
                holder, state, lease = "", "requested", ""
            elif k == "submit":
                state, sub = "submitted", str(e.get("event_id") or "")
            elif k == "revise":
                state = "working"
            elif k == "blocker":
                state = "blocked"
            elif k == "update" and state == "blocked" and e.get("reply_to"):
                state = "working"
        if state == "working" and lease and _epoch(lease) <= time.time():
            state = "expired"   # the claim ran out: nothing waits on the reviewer (CONTRACT.md#requester-withdraw)
        marks = str(req.get("details") or "").splitlines()
        out.append({"request": rid, "submission": sub, "reviewer": reviewer,
                    "standing": STANDING_MARK in marks, "separate": SEPARATE_MARK in marks, "thread": str(req.get("thread_id") or ""), "project": str(((req.get("project") or {})
                    .get("key")) or ""), "summary": str(req.get("summary") or "")[:80], "holder": holder, "state": state,
                    "lease": lease, "to": str((req.get("assignee") or {}).get("session_id") or "")})
    return sorted(out, key=lambda r: r["request"])


CLOSE_REQ_WORDS = {"requested": "まだ誰も引き受けていない", "working": "作業中", "submitted": "提出済み = 検収待ち",
                   "blocked": "担当の問いが検収役に届いている", "expired": "担当の引き受けの期限切れ"}
# The board engine's marks in a request's details (ai-collaboration board/CONTRACT.md#standing-request, #separate-reviewer).
STANDING_MARK = "standing-request: yes"
SEPARATE_MARK = "review-separate: yes"


def receipt_hand(q: dict, cli: str) -> str:
    """How a submission waiting on a request this window posted is received, '' when nothing waits: a standing request's
    closing submission = this window's own --session (the engine posts it under the reviewer's role id with a mark); a
    request marked for a separate reviewer = the reviewer's window; a role-id reviewer = that id with this window's native
    in --session-name; this window as the reviewer = its own --session. Measured: a window that posted its own standing
    request's receipt under its own id was refused, and nothing it read said which --session to use."""
    if q.get("state") != "submitted":
        return ""
    ids = f"--request {q['request']} --reply-to {q.get('submission') or '<提出の id>'}"
    rv = q.get("reviewer") or ""
    if q.get("standing"):
        return (f"常駐の依頼の締めの提出 = この窓が自分の --session {cli} で accept する ({ids}。 道具が検収役の id に移して"
                " 印を残す = ai-collaboration board/CONTRACT.md#standing-request)")
    if q.get("separate"):
        return f"検収係 {rv} の窓が受け取る (この窓は受け取らない = ai-collaboration board/CONTRACT.md#separate-reviewer)"
    if rv.startswith("role-"):
        return f"この窓が受け取るなら検収役の id で: --session {rv} --session-name '{cli[:8]} (<model>)' {ids}"
    if rv == cli:
        return f"この窓が自分の --session {cli} で accept する ({ids})"
    return f"検収役 {rv} の窓が受け取る" if rv else ""


def request_outlives(q: dict, cli: str) -> bool:
    """Whether a request this window posted outlives the window: its reviewer is a role id or another window, so a window
    opened later receives or withdraws it (a role id is the address for work that must outlive a session = ai-collaboration
    board/CONTRACT.md#request-and-receipt-workflow-v2). Not so for a standing request (this window receives its closing
    submission, CONTRACT.md#standing-request) or a request whose reviewer is this window itself. Measured: the plan counted
    every open request as losing its reviewer, the requests could not be withdrawn from the requesting window, and a window
    whose requests a role id would receive could not close."""
    rv = str(q.get("reviewer") or "")
    if q.get("standing") or not rv or not cli:
        return False
    return rv != cli and rv[:8] != cli[:8]


def withdraw_hand(q: dict, cli: str) -> str:
    """The line by which this window withdraws its own request, '' when it cannot: a submission awaits receipt, a question
    awaits the reviewer, a claim is live, the reviewer is another window's own id, or this window is the reviewer (then
    the ordinary withdrawal under its own --session). ai-collaboration board/CONTRACT.md#requester-withdraw."""
    rv = str(q.get("reviewer") or "")
    if q.get("state") not in ("requested", "expired") or q.get("standing") or not cli:
        return ""
    if rv and not rv.startswith("role-") and rv != cli:
        return f"取り下げは検収役 {rv} の窓"
    return (f"やめるなら依頼元が取り下げる: board.py abandoned --root <掲示板> --agent claude --session {cli}"
            f" --session-name '{cli[:8]} (<model>)' --policy ordinary --request {q['request']}"
            " --summary '<仕事をどこへ引き継いだか・なぜやめるか>' (ai-collaboration board/CONTRACT.md#requester-withdraw)")


def request_blockers(reqs: list[dict], cli: str) -> list[str]:
    """The close plan's blocker for the requests this window posted: only those no window could receive or withdraw once
    this window is closed (request_outlives is False)."""
    stay = [q for q in reqs if not request_outlives(q, cli)]
    if not stay:
        return []
    return [f"閉じると受け取る窓が無くなる依頼 {len(stay)} 件 (常駐の依頼の締めの提出・この窓が検収役の依頼 ="
            " 先に受け取るか取り下げる): " + ", ".join(q["request"] for q in stay)]


def desk_first(rows: list[dict], reqs: list[dict]) -> None:
    """A resident desk child (its standing request open) is folded last: while another request of this window that the
    desk's role receives is open (a submission waiting for it, or work that will still be submitted), the child's row says
    to settle it first and does not offer the standing submit (conventions/closing-sweep.md#wrap-close). Measured: the desk
    was folded before the window's own requests were settled, and nobody was left who could receive or withdraw them; and a
    request still being worked on was not named."""
    for q in reqs:
        if not q.get("standing"):
            continue
        mine = [x for x in reqs if not x.get("standing") and x.get("reviewer") and x.get("reviewer") == q.get("to")]
        pending = [x["request"] for x in mine if x.get("state") == "submitted"]
        ahead = [x["request"] for x in mine if x.get("state") != "submitted"]
        if not mine:
            continue
        for r in rows:
            if q["request"] in (r.get("open") or []):
                r["desk_first"] = pending + ahead
                r["reasons"] = ([f"この係の役が受け取る提出が残っている ({', '.join(pending)}) = 先に受け取らせ、"
                                 " 常駐の務めの submit と畳むのはその後"] if pending else []) + (
                    [f"この係の役が受け取る依頼がまだ提出の前 ({', '.join(ahead)}) = 提出を待って受け取らせるか、 この窓が取り下げてから"]
                    if ahead else []) + list(r.get("reasons") or [])


def own_claims(cli: str, events: list[dict], instance: str) -> list[dict]:
    """The requests this window took up and has not submitted (a claim or a revise is their last step): closing the window
    drops them without a word (measured: the plan listed the requests the window had posted, not the ones it held)."""
    st, out = board_state(cli, events, instance), []
    for rid in st["open"]:
        if rid not in st["claimed"]:
            continue
        es = sorted((e for e in events if e.get("request_id") == rid), key=lambda e: str(e.get("created_at") or ""))
        steps = [e.get("kind") for e in es if e.get("kind") in ("claim", "revise", "submit")]
        if steps and steps[-1] != "submit":
            req = next((e for e in es if e.get("kind") == "request"), {})
            out.append({"request": rid, "thread": st["threads"].get(rid, rid), "summary": str(req.get("summary") or "")[:80]})
    return out


def own_asks(cli: str, roots: list[str]) -> list[dict]:
    """The questions this window put to the person that stand open in the boards' question ledgers (label, text): the
    ledger shows an open question only to the window that asked it, so a closed window's question is asked by nobody."""
    eng, out = _asks_engine(), []
    for recs in asks_ledgers(roots) if eng else []:
        try:
            st = eng.state(recs)
        except Exception:
            continue
        out += [{"label": str(a.get("label") or ""), "text": str(a.get("text") or "")[:80]} for a in st.values()
                if a.get("status") == "open" and str(a.get("session") or "")[:8] == cli[:8]]
    return out


SWEEP_CMD = "python3 ~/Claude/claude-config/scripts/session-reply-knowledge-report.py {id8} --sweep"
HAND_CMD = "python3 ~/Claude/claude-config/scripts/wrap-delegate-spec.py {id8} --out <依頼書の file>"


def own_closing_lines(own: dict, id8: str) -> tuple[list[str], str]:
    """(the lines of the window's own closing, the blocker or ''). own = session-reply-knowledge-report.py own_closing.
    Measured: the plan did not look at the window's own closing, so a window that had run two of the seven stages read
    "may be closed" and told the person that the closing was all done."""
    names = "・".join(w for _t, w in own["left"])
    lines, why = [], ""
    if not own["begun"]:
        lines.append("まだ始めていない (wrap か wrap-close の skill の起動が無い) = closing-sweep.md の 0〜5 を回す")
        why = "この窓の締めを始めていない"
    elif own["left"]:
        lines.append(f"まだ回していない段 {len(own['left'])}: {names}")
        why = f"この窓の締めで回していない段が残る: {names}"
    if own["left"]:
        lines.append(f"  → 全部を 1 回で並べて回す = Bash の run_in_background で `{SWEEP_CMD.format(id8=id8)}`"
                     " (子を締めている間に回しておく。 前の締めの後に増えた分だけが出る)")
    if own["unchecked"]:
        lines.append(f"返事の知見の処分の照合が通っていない (候補 {own['unchecked']} 件) → 処分を file に書き、 同じ道具の --check を通す")
        why = why or "返事の知見の処分の照合が通っていない"
    if not lines:
        lines.append("道具のある段は全部回し、 返事の知見の照合も通った")
    if why and own["handed"]:
        lines.append("残りは別の窓に渡した (wrap-delegate-spec.py の依頼書) = この窓で回していない段の名を、 返事に書いて閉じる")
        return lines, ""
    if why:
        lines.append(f"  急ぐなら: 残りを別の窓に渡す = `{HAND_CMD.format(id8=id8)}` で依頼書を作って掲示板に出し、"
                     " 回していない段の名を返事に書く")
    return lines, why


def close_plan(target: str = "", roots: list[str] | None = None) -> dict:
    """--close-plan: the children sorted by their next step, the open requests this window posted, this window's own
    closing (which stages it has not run), its own leftovers (requests it holds, live background work, commits not
    pushed, files it declared on the board and did not let go of), and whether the window may be closed now (no child
    left unarchived, no open request, no leftover, its own closing run or handed over)."""
    roots = roots if roots is not None else CHECK_ROOTS
    sid = self_id(target)
    prec = ds.find(sid) if sid else None
    if not prec:
        return {"found": False, "target": sid}
    kids = [c for c in children_of(prec["local_id"], None) if not c["detached"] and not c["archived"] and c["cli"]]
    since = _iso(min(c["created_ms"] for c in kids) / 1000 - 86400) if kids and all(c["created_ms"] for c in kids) else ""
    events = load_board(roots, since) if roots else []
    ppath = sm.transcript_path(prec["cli_id"]) or ""
    try:
        own = _srk.own_closing(ppath) if ppath else None
    except Exception:
        own = None  # said below as "could not be read", never as done
    asks = lazy_asks(roots) if roots else None
    instance = instance_name()
    codex = codex_children(prec, roots)
    rows = []
    for c in kids:
        b = finished_state(c, prec["local_id"], ppath, events, instance, "", asks) if roots else None
        chk = check_child(c["local"])
        rows.append({"local": c["local"], "title": c["title"], "bucket": close_bucket(b, chk),
                     "board": (b or {}).get("state", ""), "reasons": list(chk.get("reasons") or [])
                     + [x for x in ((b or {}).get("reasons") or []) if x not in (chk.get("reasons") or [])],
                     "open": (b or {}).get("open") or [], "model_step": model_step(c["local"]) if not chk.get("ok") else ""})
    first = scan_child(ppath)["first"][:19] if ppath else ""
    # the window's own requests and touches: from a day before its first entry (the board's file names start with the time)
    own_ev = load_board(roots, _iso(_epoch(first) - 86400) if first else "") if roots else []
    reqs = own_open_requests(prec["cli_id"], own_ev, instance, {c["cli"] for c in kids})
    desk_first(rows, reqs)
    try:
        bg = [t for t in BG_TASKS(prec["cli_id"])]
    except Exception:
        bg = None
    commits = [x for x in child_commits(prec["cli_id"], first) if not x["pushed"] and not x.get("landed")]
    held = child_touches(prec["cli_id"], own_ev, instance) if roots else []
    left = uncommitted_writes(scan_child(ppath)) if ppath else []
    claims = own_claims(prec["cli_id"], own_ev, instance) if roots else []
    open_asks = own_asks(prec["cli_id"], roots) if roots else []
    if own is None:
        own_lines, own_why = ["会話記録を読めず、 この窓の締めの進みが分からない"], "この窓の締めの進みを読めなかった"
    else:
        own_lines, own_why = own_closing_lines(own, prec["cli_id"][:8])
    blockers = []
    if rows:
        blockers.append(f"畳んでいない子 {len(rows)} 件 (この窓の archive は動いていない子も一緒に畳む = 先に wrap と照合を済ませる)")
    if codex:
        blockers.append("Codex 子の締め・archive の読戻し、または子の照合が残っている")
    blockers.extend(request_blockers(reqs, prec["cli_id"]))
    if claims:
        blockers.append(f"この窓が引き受けて、 まだ提出していない依頼 {len(claims)} 件 (提出するか、 手放す = board.py release): "
                        + ", ".join(c["request"] for c in claims))
    if own_why:
        blockers.append(own_why)
    if bg is None:
        blockers.append(f"背景の作業を数えられなかった: {sbt.why_uncountable(prec['cli_id'])}"
                        " (`python3 ~/Claude/claude-config/scripts/lib/session_background_tasks.py self` で数え直す)")
    elif bg:
        blockers.append(sbt.headline(bg) + ": " + " / ".join(sbt.describe(t) for t in bg))
    if commits:
        blockers.append("push されていない commit: " + ", ".join(f"{os.path.basename(x['repo'])} {x['sha']}" for x in commits))
    if held:
        blockers.append(f"掲示板で宣言した file (touch) を手放していない: {', '.join(held[:4])}{' ほか' if len(held) > 4 else ''}")
    if left:
        blockers.append(f"この窓が{UNCOMMITTED_WRITES}: {', '.join(left[:4])}{' ほか' if len(left) > 4 else ''}"
                        " (commit するか戻す。 他の窓に渡すなら stale-worktree-changes.py keep / handoff で持ち主と期日を記録)")
    return {"found": True, "local": prec["local_id"], "cli": prec["cli_id"], "title": prec.get("title") or "",
            "children": rows, "codex_children": codex, "requests": reqs, "claims": claims, "own_asks": open_asks,
            "own_closing": own, "own_lines": own_lines, "background": bg, "unpushed": commits, "touches": held, "uncommitted": left,
            "blockers": blockers, "closable": not blockers, "board_read": bool(roots)}


def render_close_plan(p: dict) -> str:
    if not p.get("found"):
        return f"この窓が見つからない ({p.get('target') or 'CLAUDE_CODE_SESSION_ID が無い'}) = --parent <local_…|transcript id> を渡す"
    lines = [f"🪟 閉じる前の一覧: {p['title'] or p['local']} ({p['local']})"]
    if not p["board_read"]:
        lines.append("  (掲示板の root が分からない = 掲示板の依頼と宣言は見ていない。 --board-root か個人層の child-wrap-check.json)")
    lines.append(f"■ 子 (畳んでいない・切り離していない) {len(p['children'])} 件")
    for key, words in CLOSE_BUCKETS:
        group = [r for r in p["children"] if r["bucket"] == key]
        if not group:
            continue
        lines.append(f"  {words}")
        for r in group:
            lines.append(f"    - {r['title'] or r['local']} ({r['local']})" + (f"  掲示板={r['board']}" if r["board"] else ""))
            if key == "ask":
                lines.append(f"      → {_then(r['model_step'])}子へ SendMessage で「{WRAP_ASK_TEXT}」 と送り、 同じ turn に Bash の"
                             f" run_in_background で `python3 ~/Claude/claude-config/scripts/child-wrap-check.py --wait {r['local']}`")
            elif key == "fold":
                lines.append(f"      → archive_session で畳む (session_id = {r['local']})")
            for why in r["reasons"]:
                lines.append("      → " + why)
            if r["open"]:
                lines.append("      → 開いている依頼: " + ", ".join(r["open"]))
    if p["codex_children"]:
        lines.append("■ 同じ親が起こした Codex 子")
        lines.extend("    " + step for child in p["codex_children"] for step in child["steps"])
    cli = p.get("cli") or ""
    carried = [q for q in p["requests"] if request_outlives(q, cli)]
    lines.append(f"■ この窓が出して、 受け取っていない依頼 {len(p['requests'])} 件"
                 + (f" (うち閉じても残る {len(carried)} 件 = 検収役が役 id か別の窓)" if carried else ""))
    for q in p["requests"]:
        lines.append(f"    - [{CLOSE_REQ_WORDS.get(q['state'], q['state'])}]"
                     + (" [閉じても残る]" if request_outlives(q, cli) else " [閉じる前に片づける]")
                     + f" {q['project']}/{q['thread']} ({q['request']})"
                     f" → {q['to']}" + (f"  担当 = {q['holder']}" if q["holder"] else "") + f"  {q['summary']}")
        for hand in (receipt_hand(q, cli), withdraw_hand(q, cli)):
            if hand:
                lines.append("      → " + hand)
    if p["claims"]:
        lines.append(f"■ この窓が引き受けて、 まだ提出していない依頼 {len(p['claims'])} 件")
        lines.extend(f"    - {c['thread']} ({c['request']})  {c['summary']}" for c in p["claims"])
    if p["own_asks"]:
        lines.append(f"■ この窓が本人に出して、 答えの無い問い {len(p['own_asks'])} 件 (閉じた窓の問いは誰も聞き直さない = まだ要るものは"
                     " 印を添えて TODO の ask に写し、 要らないものは理由をつけて取り下げる。 closing-sweep.md#open-ledger-asks)")
        lines.extend(f"    - {q['label']}: {q['text']}" for q in p["own_asks"])
    lines.append("■ この窓の締め (closing-sweep.md の 0〜5)")
    lines.extend("    " + x for x in p["own_lines"])
    lines.append("■ この窓")
    lines.append("    背景の作業: " + ("数えられなかった" if p["background"] is None else
                                     (" / ".join(sbt.describe(t) for t in p["background"]) if p["background"] else "無い")))
    lines.append("    push されていない commit: " + (", ".join(f"{os.path.basename(x['repo'])} {x['sha']}" for x in p["unpushed"])
                                                    if p["unpushed"] else "無い"))
    if p["board_read"]:
        lines.append("    手放していない宣言 (touch): " + (", ".join(p["touches"]) if p["touches"] else "無い"))
    lines.append("    書いた file の未 commit: " + (", ".join(p.get("uncommitted") or []) or "無い"))
    if p["closable"]:
        lines.append("✅ この窓を閉じてよい (残した子・閉じると受け取る窓が無くなる依頼・引き受けたままの依頼・背景の作業・push していない"
                     " commit が無く、 この窓の締めは" + ("残りを別の窓に渡した" if (p["own_closing"] or {}).get("handed") else "段を回した") + ")")
        if carried:
            lines.append(f"    閉じても残る依頼 {len(carried)} 件 = 締めの報告に引き継ぎとして書く (続けるもの) か、 依頼元が取り下げる (やめるもの)")
    else:
        lines.append("⏸ まだ閉じない:")
        lines.extend("    → " + b for b in p["blockers"])
    return "\n".join(lines)


def _hold_words() -> str:
    return f"{ASKED_HOLD_H:g} 時間" if ASKED_HOLD_H is not None else "数時間"


def keep_for_answer_text() -> str:
    """The sentence the accept line and the Stop net say about a wait for an answer outside the child's window."""
    return (" 本人に問いを出していて、 答えが出ればこの子が当てを続けられるなら、 畳まずに残す = その問いを問いの台帳に"
            " `--key request:<この子の依頼の id>` で立てる (道具はその問いが開いている間この子を畳む番に数えない)。"
            " 答えが出たら、 答えの逐語と自分の session の id を依頼に note で書き、 この子に SendMessage で送って同じ窓で当てさせる。"
            " 答えの見込みが立たない待ち (共同研究者・外部の返事・本人がその件を後回しにした・"
            f"{_hold_words()}を越える) と、 子の context が大きい・壊れたときだけ、 子に候補の在りか・SHA-256・当てる直前の照らし方・"
            "当て方を掲示板の note に残させ、 claim を手放させて畳む (道具は手放した依頼を開いている依頼と数えない。"
            " 答えが来たら依頼元がその役の新しい窓を起こして当てさせる)。")


def _accept_line(r: dict, rule: str, extra: str = "") -> str:
    who = f"子 {r['title'] or r['local']} ({r['local']})"
    tail = f" 規則 = {rule}" if rule else ""
    if r["state"] == "due" and r.get("judge_sandbox"):
        return (f"🧺 規則 10 の番: {who} の依頼を受け取った (accept)。 この子は盲検の判定の窓 (sandbox {r['judge_sandbox']}) ="
                " wrap は頼まない (model も切り替えない)。 この turn のうちに sandbox を回収し (`make-review-sandbox.py collect"
                f" {r['judge_sandbox']} --into <回収先>`)、 戻すのに要るもの (session id・slug・model と effort・機械) を依頼の thread に"
                " note で書いてから、 照合して archive する。" + (f" {extra}" if extra else "") + tail)
    if r["state"] == "due":
        step = model_step(r.get("local") or "")
        return (f"🧺 規則 10 の番: {who} の依頼を受け取った (accept)。 この子に開いている依頼は無く、 本人も待っていない。"
                " この turn のうちに規則 10 の順で畳む = "
                + (_then(step) if step else "子の model は読んだ (wrap の規則の model のまま = 切り替え不要) → ")
                + "子へ SendMessage で"
                f"「{WRAP_ASK_TEXT}」 と送る (言い換えない = skill の名が無いと子は skill を起動しない) → 同じ turn に見張り"
                f" (`python3 ~/Claude/claude-config/scripts/child-wrap-check.py --wait {r['local']}`) → 起こされたら照合して archive。"
                + keep_for_answer_text()
                + " 次の仕事に使うなら、 今すぐ始められる次の依頼だけをこの turn に掲示板に出す (宛先 = その子の役。 道具は開いている依頼と数える)。"
                + (f" {extra}" if extra else "") + tail)
    if r["state"] == "bg":
        return (f"🧺 {who} の依頼を受け取った。 {'; '.join(r['reasons'])[:300]} = 規則 10 では畳む番でない。"
                " 本人の操作や外の印を待つ見張りなら、 子を畳む前に見張りを依頼元へ移す = 同じ command を自分の背景で起こし直して"
                " 動いたのを読んでから子に止めさせ、 後の仕事を子の役宛ての次の依頼にして、 その依頼に待ちの 1 行"
                " (待ち: 相手 / 印 / 来たら / 問い直す日) を書く (規則 10 の #outside-action-wait)。 計算なら終わるのを待つ。"
                f" 終われば畳む番になる = 起こされるよう Bash の run_in_background で `{_wait_due_cmd([r['local']])}` を出す。" + tail)
    if r["state"] == "asked":
        return (f"🧺 {who} の依頼を受け取った。 {'; '.join(r['reasons'])[:300]} = 畳まずに残す (wrap を頼まない・claim を手放させない)。"
                " 本人が答えたら、 答えの逐語と自分の session の id を依頼に note で書き、 この子に SendMessage で送って同じ窓で当てさせる"
                " (受け取った依頼の後の当ては、 この子の役宛ての次の依頼にする = 受け取った依頼には submit できない)。"
                f" 本人がその件を後回しにしたか、 問いが {_hold_words()} 答えられなければ、 見込みの立たない待ちとして規則の順で畳む。" + tail)
    if r["state"] == "relay":
        return (f"🧺 {who} の依頼を受け取った。 {'; '.join(r['reasons'])[:300]} = 依頼元が答えを送る番: 答えの逐語と自分の session の id を"
                " 依頼に note で書き、 この子に SendMessage で送って同じ窓で当てさせる (当ての記録が要るなら、 この子の役宛ての次の依頼に)。"
                " 答えの後の仕事を別の窓に回すなら、 この子は規則の順で畳む。" + tail)
    if r["state"] == "owner":
        return (f"🧺 {who} の依頼を受け取った。 子は本人を待っている ({'; '.join(r['reasons'])[:300]})"
                " = 規則 10 では残し、 本人に 1 行で伝える。 本人が子の窓で答えて子が終えたときに起こされるよう、 同じ turn に"
                f" Bash の run_in_background で `{_wait_due_cmd([r['local']])}` を出す (ほかの子が動いていると、 app は子の"
                " turn の終わりでこの session を起こさない)。" + tail)
    if r["state"] == "judge":
        return (f"🧺 {who} の依頼を受け取った。 子は判断の問いを残している ({'; '.join(r['reasons'])[:300]})"
                " = 規則 9 で親が答える番: 子に答えを SendMessage で送る (本人の判断が要るなら本人に 1 行で聞く)。"
                " 見張りでは待たない (答えを送れば子が続け、 終えたら照合し直す)。" + tail)
    if r["state"] == "answered" and ANSWERED_GRACE_MIN is not None:
        return (f"🧺 {who} の依頼を受け取った。 本人がこの子の窓で話した後、 子は答え終えて問いを残していない"
                f" ({'; '.join(r['reasons'])[:300]})。 本人がその窓で {ANSWERED_GRACE_MIN:g} 分話さなければ畳む番になる ="
                f" 起こされるよう Bash の run_in_background で `{_wait_due_cmd([r['local']])}` を出す。" + tail)
    if r["state"] == "answered":
        return (f"🧺 {who} の依頼を受け取った。 本人がこの子の窓で話した後、 子は答え終えて問いを残していない"
                f" ({'; '.join(r['reasons'])[:300]})。 道具は残す側 = 畳むかを本人に 1 行で聞く。" + tail)
    return ""


def hook_accept(inp: dict, roots: list[str], rule: str, extra: str = "") -> str:
    """additionalContext after `board.py accept` of a request one's own child worked on; '' otherwise."""
    if inp.get("tool_name") != "Bash":
        return ""
    cmd = str((inp.get("tool_input") or {}).get("command") or "")
    if not re.search(r"board\.py['\"]?\s+accept\b", cmd):
        return ""
    m = re.search(r"--request[= ]+['\"]?(\d{8}T\d{6}Z-[a-z]+-[0-9a-f]+)", cmd)
    me = ds.find(str(inp.get("session_id") or ""))
    if not m or not roots:
        return ""
    rid, instance = m.group(1), instance_name()
    events = load_board(roots)
    workers = set()
    for e in events:
        a = _actor(e)
        if e.get("request_id") == rid and e.get("kind") in ("claim", "submit") and a.get("instance") == instance:
            mm = ID8.match(str(a.get("task") or ""))
            workers.add(mm.group(1) if mm else str(a.get("session_id") or "")[:8])
    lines = []
    if workers and me:
        ppath, asks = sm.transcript_path(me["cli_id"]) or "", lazy_asks(roots)
        for c in children_of(me["local_id"]):
            if c["cli"][:8] in workers and not c["detached"] and not c["archived"]:
                line = _accept_line(finished_state(c, me["local_id"], ppath, events, instance, asks=asks), rule, extra)
                if line:
                    lines.append(line)
    if me:
        lines.extend(step for child in codex_children(me, roots, rid) if child.get("acceptance")
                     for step in child["steps"])
    # A delegated closing (the spec, the submission or a file read this turn carries wrap-delegate-spec.py's mark) = the
    # requester runs its own --check this turn, and sees the submission's "not seen" lines next to the person's words
    try:
        wd = _wrap_delegate()
        lines += wd.accept_lines(rid, events, wd.read_paths_since(str(inp.get("transcript_path") or ""), wd.submit_time(rid, events)))
    except Exception:
        pass
    # A research-dialogue submission whose list sits outside the project repo = the conductor's turn to copy the research's
    # current state (the person's words, the stopping point) into the project's SESSION and ruling ledger
    # (conventions/closing-sweep.md#dialogue-list-intake; predicate = lib/dialogue_record.py). Who accepts does not matter:
    # a reviewer's accept is a receipt of the object, not of the record.
    try:
        dr = _dialogue_record()
        lines += [dr.gap_line(g) for g in dr.gaps(events, dialogue_workspace(roots), request_ids={rid})]
    except Exception:
        pass
    return "\n".join(lines)


def _dialogue_record():
    spec = _ilu.spec_from_file_location("dialogue_record", os.path.join(HERE, "lib", "dialogue_record.py"))
    m = _ilu.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def dialogue_workspace(roots: list[str]) -> str:
    """The dir that holds the project repos: env CHILD_WRAP_WORKSPACE, else the parent of claude-config."""
    return os.environ.get("CHILD_WRAP_WORKSPACE") or os.path.dirname(os.path.dirname(HERE))


def _wrap_delegate():
    spec = _ilu.spec_from_file_location("wrap_delegate_spec", os.path.join(HERE, "wrap-delegate-spec.py"))
    m = _ilu.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


PRESEND_PASS_MIN = 60  # after a stopped closing request, the next send to the same child within this many minutes passes


def hook_presend(inp: dict, rule: str) -> str:
    """PreToolUse(SendMessage): a closing request to one's own child that does not name the wrap skill (close_ask) is
    denied once, with the words to send (WRAP_ASK_TEXT); the next send to the same child within PRESEND_PASS_MIN minutes
    passes (a different finishing job, e.g. a manuscript, is resent as is). '' = let it through."""
    if inp.get("tool_name") != "SendMessage":
        return ""
    ti = inp.get("tool_input") or {}
    to, msg = str(ti.get("to") or ""), str(ti.get("message") or "")
    if not close_ask(msg):
        return ""
    local = _local_of(to)
    me = ds.find(str(inp.get("session_id") or ""))
    child = ds.find(local) if local else None
    if not me or not child or child.get("parent") != me.get("local_id") or child.get("detached"):
        return ""
    d = os.environ.get("CHILD_CLOSE_ASK_STATE_DIR") or os.path.expanduser("~/.claude/state/child-close-ask")
    path = os.path.join(d, re.sub(r"[^A-Za-z0-9_.-]", "_", me["local_id"]) + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            seen = json.load(fh)
    except (OSError, ValueError):
        seen = {}
    now = time.time()
    if now - float(seen.get(local) or 0) < PRESEND_PASS_MIN * 60:
        seen.pop(local, None)
        decision = ""
    else:
        seen[local] = now
        step = model_step(local)
        decision = ("🧺 child-wrap-check: 子 (" + (child.get("title") or local) + ") への締めの頼みに wrap skill の名が無い = 子は"
                    " skill を起動せず、 wrap の記録が残らない (実測: 文脈圧縮の後に締めの頼みを自分の語で書き、 skill の名が消えた)。"
                    f" 送る文 = 「{WRAP_ASK_TEXT}」 (締めの中身を足すなら、 この文の後に書く)。 skill の名を入れて送り直す。"
                    + (f" wrap を頼むなら、 送り直す前に: {step}。" if step else "")
                    + " wrap でない別の仕上げ (原稿の仕上げなど) なら、 同じ文のまま送り直せば通る (止めるのは子ごとに 1 回)。"
                    + (f" 規則 = {rule}" if rule else ""))
    try:
        os.makedirs(d, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(seen, fh)
        os.replace(path + ".tmp", path)
    except OSError:
        return ""  # cannot remember the first stop = do not stop (the resend would be stopped again)
    if not decision:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": decision}}, ensure_ascii=False)


def _state_file(parent_local: str) -> str:
    d = os.environ.get("CHILD_FINISHED_STATE_DIR") or STATE_DIR_DEFAULT
    return os.path.join(d, re.sub(r"[^A-Za-z0-9_.-]", "_", parent_local) + ".json")


def hook_stop(inp: dict, roots: list[str], rule: str, mode: str, extra: str = "") -> str:
    """A Stop decision (JSON) when the session ends a turn leaving a child due to be wrapped/archived; '' otherwise.
    Once per child and accept time: the second Stop for the same child is silent."""
    if mode == "off" or not roots:
        return ""
    me = ds.find(str(inp.get("session_id") or ""))
    if not me:
        return ""
    rows = finished(me["local_id"], roots)
    codex = [r for r in codex_children(me, roots) if r["state"] in ("due", "wrapped")]
    # asked = the requester's open question to the person keeps the child (silent here); relay = the person answered it
    due = [r for r in rows if r["state"] in ("due", "wrapped", "answered", "owner", "judge", "relay") and not _watch_running(r["local"])]
    if not (due or codex):
        return ""
    path = _state_file(me["local_id"])
    try:
        with open(path, encoding="utf-8") as fh:
            seen = json.load(fh)
    except (OSError, ValueError):
        seen = {}
    def key(r: dict) -> str:
        late = (r["state"] == "answered" and ANSWERED_GRACE_MIN is None
                and r.get("answered_min", 0) >= ASK_AFTER_MIN)  # recent → watch, later → ask
        return (f"{r.get('settled_at') or r['accepted_at']}|{r['state']}{'+' if late else ''}"
                f"|{r.get('answered_at') or r.get('wait_since') or ''}")

    new = [r for r in due if seen.get(r["local"]) != key(r)]
    codex_new = []
    for child in codex:
        child_key = f"codex:{child['thread']}:{child['request']}"
        version = f"{child['acceptance']}|{child['state']}"
        if seen.get(child_key) != version:
            codex_new.append(child)
            seen[child_key] = version
    if not (new or codex_new):
        return ""
    for r in new:
        seen[r["local"]] = key(r)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(seen, fh, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except OSError:
        pass
    if mode == "observe":
        try:
            with open(os.path.join(os.path.dirname(path), "observe.jsonl"), "a", encoding="utf-8") as fh:
                for r in new:
                    fh.write(json.dumps({"at": _iso(time.time()), "parent": me["local_id"], "child": r["local"],
                                         "state": r["state"], "accepted_at": r["accepted_at"]}, ensure_ascii=False) + "\n")
                for child in codex_new:
                    fh.write(json.dumps({"at": _iso(time.time()), "parent": me["local_id"], "child": child["thread"],
                                         "state": child["state"], "acceptance": child["acceptance"]}, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return ""
    fold = [r for r in new if r["state"] in ("due", "wrapped")]
    ask = [r for r in new if r["state"] == "answered" and ANSWERED_GRACE_MIN is None
           and r.get("answered_min", 0) >= ASK_AFTER_MIN]
    judge = [r for r in new if r["state"] == "judge"]
    relay = [r for r in new if r["state"] == "relay"]
    watch = [r for r in new if r not in fold and r not in ask and r not in judge and r not in relay]
    lines = []
    if fold:
        lines.append(f"🧺 規則 10 の番の子が {len(fold)} つ、 畳まれないまま残っている (掲示板の依頼は全部受け取り済みか子が手放し、 子は動いておらず本人も待っていない):")
        for r in fold:
            jsb = r.get("judge_sandbox")
            step = model_step(r["local"]) if r["state"] == "due" and not jsb else ""
            lines.append(f"- {r['title'] or r['local']} ({r['local']}) — {_settled_words(r)} から {r['hours']} 時間"
                         + ("、 wrap は終わっている = 照合して archive" if r["state"] == "wrapped" and not jsb else "")
                         + (f"、 盲検の判定の窓 (sandbox {jsb}) = wrap は頼まない。 "
                            + ("回収済みで回収の後に変わっていない = 照合して archive" if r["state"] == "wrapped"
                               else f"`make-review-sandbox.py collect {jsb} --into <回収先>` で回収してから照合して archive")
                            if jsb else "")
                         + (f"\n  {step}" if step else ""))
        lines.append("この turn のうちに規則 10 の順で畳む (子の model を読み、 上に切り替えの段が出た子は先に切り替える →"
                     f" 子へ SendMessage で「{WRAP_ASK_TEXT}」 と送る → 同じ turn に見張り"
                     " → 照合 → archive。 送る文は言い換えない)。 本人がこの子について別の指示を"
                     "しているなら (例 = 使用量の上限が戻るまで待つ)、 それを本人に 1 行で書いて turn を終える。"
                     + keep_for_answer_text() + (f" {extra}" if extra else ""))
    if ask:
        lines.append(f"🧺 依頼は全部受け取り済みで、 本人がその窓で話した後に子が答え終え、 {ASK_AFTER_MIN} 分以上止まっている子が {len(ask)} つ"
                     " (規則 10 の「話している間」 に入るかは本人の裁定待ち = 道具は残す側):")
        for r in ask:
            lines.append(f"- {r['title'] or r['local']} ({r['local']}) — 子は {_local_hm(r['answered_at'])} に答え終えた")
        lines.append("畳んでよいかを本人に 1 行で聞く (子の窓で続けるなら残す)。")
    if watch:
        lines.append(f"🧺 依頼は全部受け取り済みで、 本人を待っている子"
                     + (f" か本人の発言に答え終えて {ANSWERED_GRACE_MIN:g} 分たたない子" if ANSWERED_GRACE_MIN is not None else "")
                     + f"が {len(watch)} つ (残す): "
                     + "、 ".join(f"{r['title'] or r['local']} ({r['local']})" for r in watch))
        lines.append("本人に 1 行で伝え (まだなら)、 本人が子の窓で答えて子が終えたときに起こされるよう、 Bash の run_in_background で"
                     f" `{_wait_due_cmd([r['local'] for r in watch])}` を出す (ほかの子が動いていると、 app は子の turn の終わりで"
                     " この session を起こさない)。")
    if judge:
        lines.append(f"🧺 依頼は全部受け取り済みで、 判断の問いを残している子が {len(judge)} つ (規則 9 = 親が答える番、 見張りでは待たない):")
        for r in judge:
            lines.append(f"- {r['title'] or r['local']} ({r['local']}) — " + "; ".join(r["reasons"])[:200])
        lines.append("子に答えを SendMessage で送る (本人の判断が要るなら本人に 1 行で聞く)。")
    if relay:
        lines.append(f"🧺 依頼元が本人に出した問いに本人が答えたのに、 答えをまだ送っていない子が {len(relay)} つ (畳まない):")
        for r in relay:
            lines.append(f"- {r['title'] or r['local']} ({r['local']}) — " + "; ".join(r["reasons"])[:240])
        lines.append("答えの逐語と自分の session の id を依頼に note で書き、 子に SendMessage で送って同じ窓で当てさせる"
                     " (受け取った依頼の後の当ては、 子の役宛ての次の依頼にする = 受け取った依頼には submit できない)。"
                     " 答えの後の仕事を別の窓に回すなら、 その子は規則の順で畳む (wrap を頼めばこの知らせは出ない)。")
    if codex_new:
        lines.append("🧺 親が起こした Codex 子の次の段を個別に照合する。")
        lines.extend(step for child in codex_new for step in child["steps"])
    lines.append("この知らせは子ごとに 1 回だけ。")
    if rule:
        lines.append(f"規則 = {rule}")
    return json.dumps({"decision": "block", "reason": "\n".join(lines)}, ensure_ascii=False)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="起こした子の session を畳んでよいかを照合する")
    ap.add_argument("targets", nargs="*")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--wait-due", action="store_true")
    ap.add_argument("--stalled", action="store_true")
    ap.add_argument("--all", action="store_true", help="--stalled に、 だれの番かの参考の行も足す")
    ap.add_argument("--wait-stalled", action="store_true")
    # epoch seconds or ISO time (measured: a parent passed `date -u +%Y-%m-%dT%H:%M:%SZ` and the watch failed to start)
    ap.add_argument("--since", type=lambda s: float(s) if re.fullmatch(r"\d+(\.\d+)?", s) else float(_epoch(s.rstrip("Z"))))
    ap.add_argument("--max-minutes", type=float, default=180)
    ap.add_argument("--as-of", default="")
    ap.add_argument("--no-wrap-needed", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--hook-sendmessage", action="store_true")
    ap.add_argument("--hook-accept", action="store_true")
    ap.add_argument("--hook-stop", action="store_true")
    ap.add_argument("--hook-presend", action="store_true")
    ap.add_argument("--stop-mode", choices=("off", "observe", "block"))
    ap.add_argument("--finished", action="store_true")
    ap.add_argument("--close-plan", action="store_true")
    ap.add_argument("--parent", default="")
    ap.add_argument("--board-root", action="append", default=[])
    ap.add_argument("--rule", default="")
    ap.add_argument("--extra", default="", help="hook の文に足す 1 文 (個人層の規則の要点)")
    ap.add_argument("--wrap-model", default=None,
                    help="子の tier ごとの wrap の model・effort = 'fable=<model id>:<effort>[,…]' (個人層の規則の値。 既定 = env CHILD_WRAP_MODEL)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.wrap_model is not None:
        WRAP_MODEL.clear()
        WRAP_MODEL.update(parse_wrap_model(a.wrap_model))
    given = list(a.board_root) + [x for x in (os.environ.get("CHILD_WRAP_BOARD_ROOTS") or "").split(os.pathsep) if x]
    # --board-root / env first; else the config (the hooks and a check typed by hand read the same roots, one place)
    RAW_ROOTS[:] = given or config_roots()
    ROOTS_FROM_CONFIG[:] = [] if given else list(RAW_ROOTS)
    roots_all = board_roots(RAW_ROOTS) if RAW_ROOTS else []
    CHECK_ROOTS[:] = roots_all  # the plain check reads the child's touches there
    if a.stalled or a.wait_stalled:
        parent = self_id(a.parent)
        if not parent:
            ap.error("--stalled / --wait-stalled は、 窓の中で打つか --parent を渡す")
        if a.wait_stalled:
            return wait_stalled(parent, a.max_minutes if a.max_minutes != 180 else 1440)
        rows = stw.stalled(with_status(stall_windows(parent)))
        print(json.dumps(rows, ensure_ascii=False, indent=1) if a.json
              else "\n".join(stw.line(r) for r in rows) or "(通信で止まったままの窓なし)")
        if a.all and not a.json:
            print(show_waiting(parent, roots_all) or "(ほかに、 だれかの 1 手で動く窓なし)")
        return 1 if rows else 0
    if a.wait_due:
        roots = roots_all
        if not a.targets or not roots:
            ap.error("--wait-due には子の local_… と --board-root (か env CHILD_WRAP_BOARD_ROOTS か個人層の child-wrap-check.json) が要る")
        return wait_due(a.targets, roots, a.max_minutes if a.max_minutes != 180 else 720)
    if a.hook_presend:
        try:
            out = hook_presend(json.loads(sys.stdin.read() or "{}"), a.rule)
        except Exception:
            return 0  # fail-open
        if out:
            print(out)
        return 0
    if a.hook_sendmessage or a.hook_accept or a.hook_stop:
        try:
            inp = json.loads(sys.stdin.read() or "{}")
            if a.hook_stop:
                out = hook_stop(inp, roots_all, a.rule,
                                a.stop_mode or os.environ.get("CHILD_FINISHED_STOP") or "observe", a.extra)
                if out:
                    print(out)
                return 0
            ctx = (hook_accept(inp, roots_all, a.rule, a.extra) if a.hook_accept
                   else hook_sendmessage(inp, a.rule))
        except Exception:
            return 0  # fail-open
        if ctx:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": ctx}}, ensure_ascii=False))
        return 0
    if a.close_plan:
        p = close_plan(a.parent, roots_all)
        print(json.dumps(p, ensure_ascii=False, indent=1, default=str) if a.json else render_close_plan(p))
        return 2 if not p.get("found") else (0 if p["closable"] else 1)
    if a.finished:
        roots = roots_all
        if not roots:
            ap.error("--finished には --board-root (か env CHILD_WRAP_BOARD_ROOTS か個人層の child-wrap-check.json) が要る")
        if a.parent:
            parents = [self_id(a.parent)]
        else:
            current = ds.find(self_id()) if self_id() and not a.as_of else None
            parents = sorted(set(all_parents()) | ({current["local_id"]} if current else set()))
        rows = [r for p in parents for r in finished(p, roots, a.as_of)]
        if not a.as_of:
            for p in parents:
                parent = ds.find(p) if p else None
                if parent:
                    rows.extend(codex_children(parent, roots))
        print(json.dumps(rows, ensure_ascii=False, indent=1) if a.json else (render_finished(rows) or "(該当する子なし)"))
        return 1 if any(r["state"] in ("due", "wrapped", "relay") for r in rows) else 0
    if not a.targets:
        ap.error("子の local_… か transcript id を 1 つ以上")
    wrap_since, targets, rest = "", a.targets, []
    starts: dict[str, float] = {}
    if a.wait:
        rc, starts = wait(a.targets, a.since, a.max_minutes)
        if rc:
            return rc
        targets, rest = list(starts), [t for t in a.targets if t not in starts]
        print(f"🧺 子 {len(targets)} 件の turn が終わった ({time.strftime('%H:%M')})。 照合:")
    rows = [check_child(t, a.as_of, not a.no_wrap_needed, _iso(starts[t]) if t in starts else wrap_since) for t in targets]
    print(json.dumps(rows, ensure_ascii=False, indent=1) if a.json else render(rows))
    if rest:
        print(f"⏳ まだ終わっていない子 {len(rest)} 件 → 畳み終えたら、 続けて見張る (run_in_background):"
              f" `python3 ~/Claude/claude-config/scripts/child-wrap-check.py --wait {' '.join(rest)}`")
    if any(not r["found"] for r in rows):
        return 2
    return 0 if all(r["ok"] for r in rows) else 1


# The selftest's stand-in for the question ledger's engine (CI checks this repo out alone): the same names and the same
# reading of asks, settled answers (not defer), and withdraws as ai-collaboration board/board_asks.py.
STUB_ASKS_ENGINE = '''import json
from pathlib import Path
SETTLED = ('label', 'order', 'content', 'confirmed')


def ledger_path(root):
    return Path(root) / '.local' / 'asks.jsonl'


def load(path):
    out = []
    try:
        for line in open(path, encoding='utf-8'):
            r = json.loads(line)
            if isinstance(r, dict) and r.get('type'):
                out.append(r)
    except FileNotFoundError:
        pass
    return out


def state(recs):
    asks = {}
    for r in recs:
        t = r.get('type')
        if t == 'ask':
            asks[r['label']] = dict(r, status='open', answers=[])
        elif t == 'answer':
            for lb in r.get('labels') or []:
                a = asks.get(lb)
                if a is None:
                    continue
                a['answers'].append(r)
                if r.get('binding') in SETTLED and not r.get('defer') and a['status'] == 'open':
                    a['status'] = 'answered'
        elif t == 'withdraw':
            a = asks.get(r.get('label'))
            if a is not None and a['status'] == 'open':
                a['status'] = 'withdrawn'
    return asks
'''


def selftest() -> int:
    import tempfile

    global ANSWERED_GRACE_MIN, BG_TASKS, ASKED_HOLD_H
    saved_grace, ANSWERED_GRACE_MIN = ANSWERED_GRACE_MIN, None  # the cases below were written for "keep counting"
    saved_hold = ASKED_HOLD_H
    saved_bg, BG_TASKS = BG_TASKS, (lambda cli: [])  # no live background work unless a case says so
    fails: list[str] = []

    def ok(label: str, cond: bool) -> None:
        print(("ok: " if cond else "NG: ") + label)
        if not cond:
            fails.append(label)

    def u(ts: str, text: str, **kw) -> dict:
        return {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [{"type": "text", "text": text}]}, **kw}

    def peer(ts: str, text: str, frm: str = "local_55555555-0000-4000-8000-000000000000") -> dict:
        # a peer session's message as the desktop app writes it: a long reminder first
        return {"type": "user", "timestamp": ts, "message": {"role": "user", "content":
                "<system-reminder>\n" + "Linked sessions now ... " * 20 + f"\n</system-reminder>\n<cross-session-message from=\"{frm}\">"
                + text + "</cross-session-message>"}}

    def peer_uds(ts: str, text: str, frm: str) -> dict:
        # a message sent to the child's uds address: from="uds:…" and from-session="local_…" (measured shape)
        return {"type": "user", "timestamp": ts, "message": {"role": "user", "content":
                "<system-reminder>\nLinked sessions now ...\n</system-reminder>\nAnother Claude session sent a message:\n"
                f"<cross-session-message from=\"uds:/tmp/cc-socks/77.sock\" from-session=\"{frm}\" from-name=\"p\" "
                f"from-mode=\"prompting\">{text}</cross-session-message>"}}

    # a wrap that ran = the skill and one of its tools (the start alone is not a wrap)
    swept = {"type": "tool_use", "id": "s2", "name": "Bash", "input": {"command": "python3 ~/w/scripts/session-scripts-report.py 0"}}

    def skill_wrap(ts: str) -> dict:
        return {"type": "assistant", "timestamp": ts, "message": {"content": [
            {"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}, swept]}}

    def reply(ts: str, ask: str | None = None) -> dict:
        inp = {"recap": "r"} | ({"ask": ask} if ask else {})
        return {"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "tool_use", "id": "w", "name": "mcp__ccd_turn__wrap_up", "input": inp}]}}

    def api_err(ts: str) -> dict:
        return {"type": "assistant", "timestamp": ts, "isApiErrorMessage": True,
                "message": {"content": [{"type": "text", "text": "API Error: Can't reach the API server"}]}}

    def stop(ts: str) -> dict:
        return {"type": "system", "subtype": "stop_hook_summary", "timestamp": ts}

    with tempfile.TemporaryDirectory() as td:
        sdir, pdir, ddir = (os.path.join(td, x) for x in ("sessions", "projects", "desktop"))
        for d in (sdir, os.path.join(pdir, "-w"), os.path.join(ddir, "acct", "env")):
            os.makedirs(d)
        os.environ.update(CLAUDE_SESSIONS_DIR=sdir, CLAUDE_PROJECTS_DIR=pdir, CLAUDE_DESKTOP_SESSIONS_DIR=ddir,
                          CHILD_WRAP_REPOS_GLOB=os.path.join(td, "none", "*", ".git"))
        # the question ledger is read state too: every case reads the stub engine's ledger in the temp board, never a real
        # one (conventions/hook-authoring.md#sibling-engine-stub-in-selftest); the real engine is tried once near the end
        stub = os.path.join(td, "stub_asks.py")
        with open(stub, "w", encoding="utf-8") as fh:
            fh.write(STUB_ASKS_ENGINE)
        saved_engine, saved_ledger_env = os.environ.get("CHILD_WRAP_ASKS_ENGINE"), os.environ.pop("BOARD_ASKS_LEDGER", None)
        os.environ["CHILD_WRAP_ASKS_ENGINE"] = stub
        _ASKS_ENGINE.clear()
        parent_l, parent_c = "local_00000000-0000-4000-8000-000000000000", "00000000-aaaa-4000-8000-000000000000"
        kids = {"answered": "11111111", "overridden": "22222222", "busy": "33333333", "nowrap": "44444444"}

        def ids(k: str) -> tuple[str, str]:
            n = kids[k]
            return f"local_{n}-0000-4000-8000-000000000000", f"{n}-cccc-4000-8000-000000000000"

        def record(local: str, cli: str, parent: str = "", **extra) -> None:
            with open(os.path.join(ddir, "acct", "env", local + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"sessionId": local, "cliSessionId": cli, "title": local[:14], "isArchived": False,
                           "spawnedFrom": {"sessionId": parent} if parent else {}, "lastTurnEdgeAt": 1000,
                           "createdAt": 1767225600000} | extra, fh)  # createdAt = 2026-01-01T00:00:00Z

        def transcript(cli: str, rows: list[dict]) -> None:
            with open(os.path.join(pdir, "-w", cli + ".jsonl"), "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        def live(n: int, cli: str, local: str, status: str) -> None:
            with open(os.path.join(sdir, f"{n}.json"), "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "sessionId": cli, "hostSessionId": local, "cwd": "/w", "status": status}, fh)

        record(parent_l, parent_c)
        notes = []
        for n, k in enumerate(kids):
            local, cli = ids(k)
            record(local, cli, parent_l)
            live(n, cli, local, "busy" if k == "busy" else "idle")
            wrap = [{"type": "assistant", "timestamp": "2026-01-01T01:05:00Z",
                     "message": {"content": [{"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}, swept]}}]
            rows = [u("2026-01-01T00:00:00Z", "依頼", origin={"kind": "human"}), reply("2026-01-01T00:10:00Z"),
                    stop("2026-01-01T00:10:01Z")]
            if k in ("answered", "overridden"):
                rows += [u("2026-01-01T00:20:00Z", "要らんもの消して", origin={"kind": "human"}), reply("2026-01-01T00:29:00Z")]
                notes.append(u("2026-01-01T00:30:05Z", f"<system-reminder>\nThe session \"x\" you started ({local}) {WAIT_NOTE}. It reported\n</system-reminder>"))
                if k == "answered":
                    rows.append(u("2026-01-01T00:40:00Z", "はい、消した", origin={"kind": "human"}))
                else:
                    rows.append(peer("2026-01-01T00:40:00Z", "消さなくてよい"))
            if k != "nowrap":
                rows += wrap
            rows.append(stop("2026-01-01T01:10:00Z"))
            transcript(cli, rows)
        transcript(parent_c, notes)

        r = check_child(ids("answered")[0])
        ok("waited on the person, the person answered in the child's window → no open ask", not r["open_ask"])
        ok("... with no grace (keep counting) the person's answer is the person working there → kept as talking",
           any("話している途中" in x for x in r["reasons"]))
        ANSWERED_GRACE_MIN = DEFAULT_ANSWERED_GRACE_MIN
        ok("... answered long ago (the default grace), wrapped → ok", check_child(ids("answered")[0])["ok"])
        ok("... and the archive guard has no reason to keep it (owner_hold: no reasons, no time)",
           owner_hold(ids("answered")[0]) == {"reasons": [], "since": ""})
        ANSWERED_GRACE_MIN = None
        hold = owner_hold(ids("answered")[0])
        ok("owner_hold with no grace: the reason starts from the person's prompt in the child's window",
           hold["reasons"] and hold["since"] == max(p[0] for p in scan_child(locate(ids("answered")[0])["path"])["said"]))
        r = check_child(ids("overridden")[0])
        ok("waited on the person, only another session answered (reminder first) → kept with the ask", (not r["ok"])
           and r["open_ask"] and any("本人待ち" in x for x in r["reasons"]))
        ok("the ask is dated at the child's last reply before the note", r["open_ask"]["at"] == "2026-01-01T00:29:00Z")
        r = check_child(ids("busy")[0])
        ok("busy child → kept", (not r["ok"]) and any("動いている" in x for x in r["reasons"]))
        live(list(kids).index("busy"), ids("busy")[1], ids("busy")[0], "waiting")
        r = check_child(ids("busy")[0])
        ok("child stopped on a prompt mid-turn (waiting) → kept", (not r["ok"]) and WAITING_TEXT in r["reasons"])
        done, why = turn_done_after(ids("busy")[0], since=0)
        ok("--wait: waiting on a prompt → not done", not done and why == WAITING_TEXT)
        live(list(kids).index("busy"), ids("busy")[1], ids("busy")[0], "busy")
        r = check_child(ids("nowrap")[0])
        ok("no wrap run → kept", (not r["ok"]) and r["reasons"] == ["wrap の記録が無い"])
        ok("--no-wrap-needed drops that reason", check_child(ids("nowrap")[0], need_wrap=False)["ok"])
        # --close-plan (the wrap-close command): every child sorted by its next step, and the window is not closable
        # while any child is left unarchived (the app folds idle side sessions with their parent = without their wrap)
        cp = close_plan(parent_c, [])
        buckets = {r["local"]: r["bucket"] for r in cp["children"]}
        ok("--close-plan: the person talking in the child's window → owner (not closed)", buckets.get(ids("answered")[0]) == "owner")
        ok("--close-plan: a child that only another session answered → kept for its question (owner / parent's turn)",
           buckets.get(ids("overridden")[0]) in ("owner", "parent"))
        ok("--close-plan: a busy child → wait", buckets.get(ids("busy")[0]) == "wait")
        ok("--close-plan: a stopped child with no wrap → ask (with the wrap text and the --wait line)",
           buckets.get(ids("nowrap")[0]) == "ask" and WRAP_ASK_TEXT in render_close_plan(cp)
           and f"--wait {ids('nowrap')[0]}" in render_close_plan(cp))
        ok("--close-plan: children left → not closable, the blocker names them", (not cp["closable"])
           and any("畳んでいない子 4 件" in b for b in cp["blockers"]))
        ok("--close-plan: 'self' reads the window from CLAUDE_CODE_SESSION_ID", self_id("self") == (os.environ.get(
            "CLAUDE_CODE_SESSION_ID") or "") and self_id("x") == "x")
        lone_l, lone_c = "local_5e5e5e5e-0000-4000-8000-000000000000", "5e5e5e5e-aaaa-4000-8000-000000000000"
        record(lone_l, lone_c)
        first = [u("2026-01-01T00:00:00Z", "依頼", origin={"kind": "human"})]

        def closing(cmd: str, ts: str = "2026-01-01T00:01:00Z") -> list[dict]:
            return [{"type": "assistant", "timestamp": ts, "message": {"content": [
                {"type": "tool_use", "id": "c" + ts[14:19], "name": "Skill", "input": {"skill": "wrap-close"}},
                {"type": "tool_use", "id": "d" + ts[14:19], "name": "Bash", "input": {"command": cmd}}]}}]
        sweep_all = f"python3 ~/w/scripts/session-reply-knowledge-report.py {lone_c[:8]} --sweep"
        # the window's own closing (measured: the plan said "may be closed" to windows that had run two of the stages)
        transcript(lone_c, first + [reply("2026-01-01T00:01:00Z")])
        cp = close_plan(lone_l, [])
        ok("--close-plan: the window's own closing not started → not closable, with the one command that runs the stages",
           not cp["closable"] and any("締めを始めていない" in b for b in cp["blockers"])
           and f"session-reply-knowledge-report.py {lone_c[:8]} --sweep" in render_close_plan(cp))
        transcript(lone_c, first + closing("python3 ~/w/scripts/session-claims-report.py 0"))
        cp = close_plan(lone_l, [])
        ok("--close-plan: one stage run → not closable, the blocker names the others and not that one", not cp["closable"]
           and any("その場で書いた script" in b and "根拠の無い検算の主張" not in b for b in cp["blockers"]))
        transcript(lone_c, first + closing(f"python3 ~/w/scripts/wrap-delegate-spec.py {lone_c[:8]} --out s.md"))
        cp = close_plan(lone_l, [])
        ok("--close-plan: the rest handed to another window → closable, and the reply names the stages not run", cp["closable"]
           and "残りは別の窓に渡した" in render_close_plan(cp) and "その場で書いた script" in render_close_plan(cp))
        why = [u("2026-01-01T00:00:00Z", "なぜ止まるの？", origin={"kind": "human"}),
               {"type": "assistant", "timestamp": "2026-01-01T00:00:30Z", "message": {"content": [{"type": "text", "text": "理由は 2 つ"}]}}]
        transcript(lone_c, why + closing(sweep_all))
        cp = close_plan(lone_l, [])
        ok("--close-plan: every stage run but the reply candidates not settled → not closable", not cp["closable"]
           and any("処分の照合が通っていない" in b for b in cp["blockers"]))
        transcript(lone_c, first + closing(sweep_all) + [reply("2026-01-01T00:02:00Z")])
        cp = close_plan(lone_l, [])
        ok("--close-plan: no child, no request, no background work, no commit, its own closing run → closable", cp["found"]
           and cp["closable"] and "この窓を閉じてよい" in render_close_plan(cp))
        # a child the app has not touched for weeks is folded with this window too: listed, not dropped without a word
        record("local_7d7d7d7d-0000-4000-8000-000000000000", "7d7d7d7d-aaaa-4000-8000-000000000000", lone_l)
        old_rec = os.path.join(ddir, "acct", "env", "local_7d7d7d7d-0000-4000-8000-000000000000.json")
        long_ago = time.time() - 60 * 86400
        os.utime(old_rec, (long_ago, long_ago))
        cp = close_plan(lone_l, [])
        ok("--close-plan: a child not touched for weeks is listed (the other lists still look at the recent ones only)",
           [r["local"][:14] for r in cp["children"]] == ["local_7d7d7d7d"] and not cp["closable"] and children_of(lone_l) == [])
        os.remove(old_rec)
        ok("--close-plan: an unknown window → not found (exit 2)", not close_plan("nobody-0000", [])["found"])
        BG_TASKS = (lambda cli: [{"id": "b1", "kind": "bash", "what": "watch", "watch": True, "persistent": True, "expires_in": None}] if cli == lone_c else [])
        try:
            cp = close_plan(lone_l, [])
            ok("--close-plan: the window's own live background work → not closable", not cp["closable"]
               and any("背景の作業が生きている" in b for b in cp["blockers"]))
        except Exception as exc:  # sbt.describe may want more fields: the blocker must still be there
            ok(f"--close-plan: the window's own live background work → not closable ({exc})", False)
        BG_TASKS = (lambda cli: [{"id": "pid 9", "kind": "unknown", "what": "x", "watch": False, "coordination": False,
                                  "persistent": False, "expires_in": None, "note": "見分けられない子"}] if cli == lone_c else [])
        cp = close_plan(lone_l, [])
        ok("--close-plan: a process that cannot be told apart → not closable", not cp["closable"]
           and any("無いとは言えない" in b and "pid 9" in b for b in cp["blockers"]))
        BG_TASKS = (lambda cli: [])
        # the requests this window posted: open ones are listed with their holder and state; accepted / withdrawn /
        # another machine's / another window's are not
        inst = "claude@cp-host"

        def bev(kind: str, rid: str, at: str, **kw) -> dict:
            return {"kind": kind, "request_id": rid, "created_at": at, "thread_id": "t-" + rid,
                    "project": {"key": "p"}, **kw}
        me_a = {"agent": "claude", "task": "workflow", "instance": inst, "session_id": lone_c}
        kid_a = {"agent": "claude", "task": "abcdef12 (opus)", "instance": inst, "session_id": "role-p-x"}
        evs = [bev("request", "r1", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-x"}),
               bev("claim", "r1", "2026-01-01T00:01:00Z", actor=kid_a),
               bev("submit", "r1", "2026-01-01T00:02:00Z", actor=kid_a),
               bev("request", "r2", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-y"}),
               bev("claim", "r2", "2026-01-01T00:01:00Z", actor=dict(kid_a, agent="codex", instance="codex@other")),
               bev("request", "r3", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-z"}),
               bev("accept", "r3", "2026-01-01T00:03:00Z", actor=me_a),
               bev("request", "r4", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-w"}),
               bev("abandoned", "r4", "2026-01-01T00:03:00Z", actor=me_a),
               bev("request", "r5", "2026-01-01T00:00:00Z", actor=dict(me_a, instance="claude@elsewhere"),
                   assignee={"session_id": "role-p-v"}),
               bev("request", "r6", "2026-01-01T00:00:00Z", actor=dict(me_a, session_id="ffffffff-other"),
                   assignee={"session_id": "role-p-u"}),
               bev("request", "r7", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-t"})]
        reqs = {q["request"]: q for q in own_open_requests(lone_c, evs, inst, {"abcdef12-0000"})}
        ok("own requests: accepted / withdrawn / another machine's / another window's are not listed",
           set(reqs) == {"r1", "r2", "r7"})
        ok("own requests: a child's submit → submitted (this window's review), held by the child",
           reqs["r1"]["state"] == "submitted" and reqs["r1"]["holder"].startswith("子 claude abcdef12"))
        ok("own requests: a Codex thread on another machine holds it → named with its instance",
           reqs["r2"]["state"] == "working" and "codex" in reqs["r2"]["holder"] and "codex@other" in reqs["r2"]["holder"])
        ok("own requests: nobody claimed it → requested", reqs["r7"]["state"] == "requested" and not reqs["r7"]["holder"])
        # the requests this window took up: held without a submission → listed; submitted / accepted / let go of → not
        mine_a = {"agent": "claude", "task": lone_c[:8] + " (opus)", "instance": inst, "session_id": "role-p-m"}
        evs_c = [e for rid, kinds in (("m1", ("claim",)), ("m2", ("claim", "submit")), ("m3", ("claim", "submit", "revise")),
                                      ("m4", ("claim", "release")), ("m5", ("claim", "submit", "accept")))
                 for e in [bev("request", rid, "2026-01-01T00:00:00Z", actor=kid_a, assignee={"session_id": "role-p-m"}, summary="仕事")]
                 + [bev(k, rid, f"2026-01-01T00:0{n + 1}:00Z", actor=mine_a) for n, k in enumerate(kinds)]]
        ok("own claims: taken up and not submitted (or sent back) are listed; submitted, let go of and accepted are not",
           [c["request"] for c in own_claims(lone_c, evs_c, inst)] == ["m1", "m3"])
        # a claim taken up again under the role id alone (task "workflow") is the child's; a named later window's is not
        desk = {"agent": "claude", "instance": inst, "session_id": "role-p-desk"}
        first_claim = bev("claim", "d1", "2026-01-01T00:01:00Z", actor=dict(desk, task=lone_c[:8] + " (opus)"))
        for label, actor2, want in (("the role id alone, same machine → still held", dict(desk, task="workflow"), ""),
                                    ("a later window that names itself → let go", dict(desk, task="abcdef12 (opus)"), "2026-01-01T09:00:00Z"),
                                    ("the role id alone on another machine → let go", dict(desk, task="workflow", instance="claude@else"),
                                     "2026-01-01T09:00:00Z"),
                                    ("another role without a name → let go", dict(desk, task="workflow", session_id="role-p-other"),
                                     "2026-01-01T09:00:00Z")):
            ok("let go: a second claim by " + label,
               _let_go_at([first_claim, bev("claim", "d1", "2026-01-01T09:00:00Z", actor=actor2)], lone_c, inst) == want)
        # the questions this window put to the person and nobody answered (the stub ledger)
        with open(os.path.join(td, "asks-own.jsonl"), "w", encoding="utf-8") as fh:
            for r in ({"type": "ask", "label": "W1", "text": "写しを消してよいですか", "session": lone_c},
                      {"type": "ask", "label": "W2", "text": "別の窓の問い", "session": "ffffffff-0"},
                      {"type": "ask", "label": "W3", "text": "取り下げた問い", "session": lone_c}, {"type": "withdraw", "label": "W3"}):
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        saved_ledgers = globals()["asks_ledgers"]
        globals()["asks_ledgers"] = lambda roots: [_asks_engine().load(os.path.join(td, "asks-own.jsonl"))]
        try:
            ok("own asks: the open question of this window only", [q["label"] for q in own_asks(lone_c, ["x"])] == ["W1"])
        finally:
            globals()["asks_ledgers"] = saved_ledgers
        # how each submission is received: this window as the reviewer, a standing request (its own --session), a
        # role-id reviewer (that id with this window's native), a request marked for a separate reviewer (not here)
        def hand_for(rid: str, details: str = "", handover: str = "") -> str:
            evs2 = [bev("request", rid, "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-x"}, details=details)]
            if handover:
                evs2.append(bev("handover", rid, "2026-01-01T00:00:01Z", actor=me_a, handover_role="reviewer",
                                target={"agent": "claude", "session_id": handover}))
            evs2 += [bev("claim", rid, "2026-01-01T00:01:00Z", actor=kid_a),
                     bev("submit", rid, "2026-01-01T00:02:00Z", actor=kid_a, event_id="s-" + rid)]
            q = own_open_requests(lone_c, evs2, inst, {"abcdef12-0000"})[0]
            return receipt_hand(q, lone_c)
        h_self, h_std = hand_for("ra"), hand_for("rb", "policy-stage: exempt\n" + STANDING_MARK, "role-p-owner-review")
        h_role, h_sep = hand_for("rc", "", "role-p-owner-review"), hand_for("rd", SEPARATE_MARK, "role-p-reviewer")
        ok("receipt hand: this window as the reviewer → its own --session, with the submission",
           f"自分の --session {lone_c}" in h_self and "--reply-to s-ra" in h_self)
        ok("receipt hand: a standing request → this window's own --session (the engine moves it to the role id)",
           f"自分の --session {lone_c}" in h_std and "#standing-request" in h_std and "--reply-to s-rb" in h_std)
        ok("receipt hand: a role-id reviewer → that id with this window's native in --session-name",
           "--session role-p-owner-review" in h_role and f"'{lone_c[:8]} (<model>)'" in h_role and "#standing-request" not in h_role)
        ok("receipt hand: a request for a separate reviewer → that window, not this one",
           "role-p-reviewer" in h_sep and "受け取らない" in h_sep and "--session" not in h_sep)
        ok("receipt hand: nothing submitted → no hand", receipt_hand(reqs["r7"], lone_c) == "")
        # which requests outlive the window, the withdrawal line, the blocker and the desk folded last
        # (ai-collaboration board/CONTRACT.md#requester-withdraw, conventions/closing-sweep.md#wrap-close)
        def q_(rid: str, **kw) -> dict:
            return dict({"request": rid, "state": "requested", "reviewer": "role-p-chore-reviewer", "standing": False,
                         "to": "role-p-x"}, **kw)
        q_role, q_self, q_std, q_win = q_("w1"), q_("w2", reviewer=lone_c), q_("w3", standing=True, to="role-p-desk"), \
            q_("w4", reviewer="ffffffff-0000-4000-8000-000000000009")
        ok("outlives: a role-id reviewer or another window → outlives; a standing request or this window as reviewer → not",
           request_outlives(q_role, lone_c) and request_outlives(q_win, lone_c)
           and not request_outlives(q_self, lone_c) and not request_outlives(q_std, lone_c))
        ok("blockers: only the requests that do not outlive the window", request_blockers([q_role, q_win], lone_c) == []
           and "w2" in request_blockers([q_role, q_self], lone_c)[0] and "w1" not in request_blockers([q_role, q_self], lone_c)[0])
        wd = withdraw_hand(q_role, lone_c)
        ok("withdraw hand: an unclaimed request with a role-id reviewer → the requester's own --session and the contract",
           "abandoned" in wd and f"--session {lone_c}" in wd and "#requester-withdraw" in wd and "--request w1" in wd)
        ok("withdraw hand: an expired claim → withdrawable; submitted / blocked / working / standing → no line",
           "abandoned" in withdraw_hand(q_("w5", state="expired"), lone_c)
           and all(withdraw_hand(q_("w6", state=s), lone_c) == "" for s in ("submitted", "blocked", "working"))
           and withdraw_hand(q_std, lone_c) == "")
        ok("withdraw hand: another window's own id as reviewer → that window withdraws",
           "ffffffff" in withdraw_hand(q_win, lone_c) and "abandoned" not in withdraw_hand(q_win, lone_c))
        evs3 = [bev("request", "x1", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-x"}),
                bev("claim", "x1", "2026-01-01T00:01:00Z", actor=kid_a, lease_until="2026-01-01T01:00:00Z"),
                bev("request", "x2", "2026-01-01T00:00:00Z", actor=me_a, assignee={"session_id": "role-p-x"}),
                bev("claim", "x2", "2026-01-01T00:01:00Z", actor=kid_a, lease_until="2999-01-01T00:00:00Z"),
                bev("blocker", "x2", "2026-01-01T00:02:00Z", actor=kid_a)]
        r3 = {q["request"]: q for q in own_open_requests(lone_c, evs3, inst, {"abcdef12-0000"})}
        ok("own requests: a claim past its lease → expired; a question to the reviewer → blocked",
           r3["x1"]["state"] == "expired" and r3["x2"]["state"] == "blocked")
        rows_d = [{"local": "local_desk", "open": ["w3"], "reasons": []}, {"local": "local_other", "open": [], "reasons": []}]
        desk_first(rows_d, [q_std, q_("w7", state="submitted", reviewer="role-p-desk"), q_("w8", state="submitted")])
        ok("desk first: the desk child whose role receives a pending submission says so first; other rows untouched",
           rows_d[0].get("desk_first") == ["w7"] and "先に受け取らせ" in rows_d[0]["reasons"][0]
           and not rows_d[1].get("desk_first"))
        rows_d = [{"local": "local_desk", "open": ["w3"], "reasons": []}]
        desk_first(rows_d, [q_std, q_("w9", state="working", reviewer="role-p-desk"), q_("w10", state="working", reviewer="role-other")])
        ok("desk first: a request the desk's role receives that is still being worked on is named too, another desk's is not",
           rows_d[0].get("desk_first") == ["w9"] and "まだ提出の前 (w9)" in rows_d[0]["reasons"][0])
        # the wrap-close skill counts as a wrap run (it runs the whole wrap procedure before closing the window)
        wc_c = "6c6c6c6c-aaaa-4000-8000-000000000000"
        transcript(wc_c, [{"type": "assistant", "timestamp": "2026-01-01T01:05:00Z", "message": {"content": [
            {"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap-close"}}]}},
            {"type": "user", "isMeta": True, "timestamp": "2026-01-01T01:05:01Z", "message": {"content": [
                {"type": "text", "text": "Base directory for this skill: /h/.claude/skills/wrap-close\n\n# wrap-close"}]}},
            {"type": "assistant", "timestamp": "2026-01-01T01:06:00Z", "message": {"content": [
                {"type": "tool_use", "id": "t", "name": "Skill", "input": {"skill": "wrapup-notes"}},
                {"type": "tool_use", "id": "t2", "name": "Edit", "input": {"file_path": "/x"}}]}}])
        wc = scan_child(os.path.join(pdir, "-w", wc_c + ".jsonl"))["wraps"]
        ok("the wrap-close skill (tool call and skill body) counts as a wrap run; wrapup-notes does not",
           wc == ["2026-01-01T01:05:00Z", "2026-01-01T01:05:01Z"])
        # the child's live background work, and the parent's message after the child's last turn end: the app refuses
        # the archive on both while this check said "fold" (measured)
        ANSWERED_GRACE_MIN = DEFAULT_ANSWERED_GRACE_MIN
        watch = {"id": "bwatch01", "kind": "bash", "pid": 9, "what": "Watch the board request", "watch": True,
                 "persistent": False, "expires_in": None, "note": ""}
        BG_TASKS = lambda cli: [watch] if cli == ids("answered")[1] else []
        r = check_child(ids("answered")[0])
        ok("a live background watch keeps a wrapped child and names the task to stop",
           (not r["ok"]) and any("bwatch01" in x and "TaskStop" in x for x in r["reasons"]))
        odd = {"id": "pid 9", "kind": "unknown", "pid": 9, "by": "", "what": "/bin/zsh --new-form", "watch": False, "coordination": False,
               "persistent": False, "expires_in": None, "note": "見分けられない子"}
        BG_TASKS = lambda cli: [odd] if cli == ids("answered")[1] else []
        r = check_child(ids("answered")[0])
        ok("a child process that cannot be told apart keeps a wrapped child, without calling it live work",
           (not r["ok"]) and any("pid 9" in x and "無いとは言えない" in x and "生きている" not in x and "TaskStop" not in x for x in r["reasons"]))
        BG_TASKS = lambda cli: []
        ok("... without it the same child is ok", check_child(ids("answered")[0])["ok"])

        def send(ts: str, to: str, failed: bool = False) -> list[dict]:
            i = "sm" + ts[11:19].replace(":", "")
            return [{"type": "assistant", "timestamp": ts, "message": {"content": [
                        {"type": "tool_use", "id": i, "name": "SendMessage", "input": {"to": to, "message": "ありがとう"}}]}},
                    {"type": "user", "timestamp": ts, "message": {"content": [
                        {"type": "tool_result", "tool_use_id": i,
                         "content": json.dumps({"success": not failed, "message": "queued" if not failed else "not found"})}]}}]
        transcript(parent_c, notes + send("2026-01-01T01:20:00Z", ids("answered")[0]))
        r = check_child(ids("answered")[0])
        ok("the parent's message after the child's last turn end keeps it (delivery or the next turn pending)",
           (not r["ok"]) and r["unanswered_send"] == "2026-01-01T01:20:00Z")
        done, why = turn_done_after(ids("answered")[0], since=0)
        ok("--wait: a turn end before the parent's last message is not done", not done and "まだ答えていない" in why)
        os.remove(os.path.join(sdir, f"{list(kids).index('answered')}.json"))  # the child's process is gone
        done, why = turn_done_after(ids("answered")[0], since=0)
        ok("--wait: with no process to answer the parent's message, the wait ends (the check names the message)",
           done and "届いていない" in why)
        live(list(kids).index("answered"), ids("answered")[1], ids("answered")[0], "idle")
        transcript(parent_c, notes + send("2026-01-01T01:20:00Z", ids("answered")[0], failed=True))
        ok("a message that was not delivered (success false) does not count", check_child(ids("answered")[0])["ok"])
        transcript(parent_c, notes + send("2026-01-01T01:00:00Z", ids("answered")[0]))
        ok("the parent's message before the child's last turn end does not count", check_child(ids("answered")[0])["ok"])
        legacy = [{"type": "assistant", "timestamp": "2026-01-01T01:20:00Z", "message": {"content": [
                      {"type": "tool_use", "id": "lg", "name": "mcp__ccd_session_mgmt__send_message",
                       "input": {"session_id": ids("answered")[0], "message": "ありがとう"}}]}},
                  {"type": "user", "timestamp": "2026-01-01T01:20:01Z", "message": {"content": [
                      {"type": "tool_result", "tool_use_id": "lg", "content": "queued (delivery: queued; message_id: x)"}]}}]
        transcript(parent_c, notes + legacy)
        ok("the app's older send_message to the child counts too", check_child(ids("answered")[0])["unanswered_send"] != "")
        legacy[1]["message"]["content"][0]["content"] = "not found (delivery: undelivered; message_id: x)"
        transcript(parent_c, notes + legacy)
        ok("... unless it says it was not delivered", check_child(ids("answered")[0])["ok"])
        BG_TASKS = lambda cli: None
        ok("background work that could not be counted is said, without keeping the child",
           check_child(ids("answered")[0])["ok"] and "数えられなかった" in render([check_child(ids("answered")[0])]))
        BG_TASKS = lambda cli: []
        transcript(parent_c, notes)
        ANSWERED_GRACE_MIN = None
        # hand-off step 0: the worker's first turn stops because its model/effort differ and waits for the requester's go;
        # the app tells the parent it waits on the person, and the go is a peer message, not the person's prompt
        gw_l, gw_c = "local_77777777-0000-4000-8000-000000000000", "77777777-cccc-4000-8000-000000000000"
        record(gw_l, gw_c, parent_l)
        live(91, gw_c, gw_l, "idle")

        def bash(ts: str, cmd: str) -> dict:
            return {"type": "assistant", "timestamp": ts, "message": {"content": [
                {"type": "tool_use", "id": "b", "name": "Bash", "input": {"command": cmd}}]}}

        step0 = [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "promptSource": "sdk", "message": {"role": "user", "content":
                  "board の worker として。 This window must run on opus at max effort. 0. session-model.py self を読み、 違えば止まる"}},
                 bash("2026-01-01T00:00:05Z", "python3 /x/session-model.py self; echo ---"),
                 reply("2026-01-01T00:00:10Z", ask="effort を直してから go を"), stop("2026-01-01T00:00:12Z")]
        gw_note = u("2026-01-01T00:00:20Z", f"<system-reminder>\nThe session \"g\" you started ({gw_l}) {WAIT_NOTE}. It reported\n</system-reminder>")
        after_go = [peer("2026-01-01T00:05:00Z", "go", parent_l), bash("2026-01-01T00:05:05Z", "python3 /x/session-model.py self"),
                    bash("2026-01-01T00:05:10Z", "python3 /x/board.py claim --root /b --request r"), reply("2026-01-01T00:40:00Z"),
                    skill_wrap("2026-01-01T00:50:00Z"), stop("2026-01-01T00:55:00Z")]
        transcript(gw_c, step0 + after_go)
        transcript(parent_c, notes + [gw_note])
        r = check_child(gw_l)
        ok("step 0: the go came from the parent, the work and the wrap are done → ok (not the person's ask)",
           r["ok"] and not r["open_ask"] and not r["go_wait"])
        ok("step 0: the archive guard's owner reasons are empty", owner_reasons(gw_l) == [])
        transcript(gw_c, step0)
        r = check_child(gw_l, need_wrap=False)
        ok("step 0, no go yet → kept as waiting for the requester's go, not as the person's ask",
           (not r["ok"]) and not r["open_ask"] and r["go_wait"] and any("go を待って" in x for x in r["reasons"])
           and not any("本人待ちの問い" in x for x in r["reasons"]))
        ok("step 0, no go yet: the archive guard does not read it as the person's ask", owner_reasons(gw_l) == [])
        claim_first = bash("2026-01-01T00:00:07Z", "python3 /x/board.py claim --root /b --request r")
        transcript(gw_c, step0[:2] + [claim_first] + step0[2:] + [peer("2026-01-01T00:05:00Z", "go")]
                   + [reply("2026-01-01T00:40:00Z"), stop("2026-01-01T00:41:00Z")])
        r = check_child(gw_l, need_wrap=False)
        ok("control: the model check, a claim and an ask in one turn → the person's ask stays (only another session answered)",
           (not r["ok"]) and r["open_ask"] and r["open_ask"]["at"] == "2026-01-01T00:00:10Z")
        later_ask = [reply("2026-01-01T00:15:00Z"), stop("2026-01-01T00:15:05Z"), peer("2026-01-01T00:20:00Z", "これも見て", parent_l),
                     reply("2026-01-01T00:30:00Z", ask="どちらにしますか"), stop("2026-01-01T00:30:05Z"), peer("2026-01-01T00:35:00Z", "B で")]
        transcript(gw_c, step0 + after_go[:3] + later_ask)
        r = check_child(gw_l, need_wrap=False)
        ok("control: a later turn (no model check in it) asks the person, only another session answered → the ask stays",
           (not r["ok"]) and r["open_ask"] and r["open_ask"]["at"] == "2026-01-01T00:30:00Z" and not r["go_wait"])
        transcript(gw_c, step0 + after_go[:3] + later_ask[:5] + [u("2026-01-01T00:35:00Z", "B で", origin={"kind": "human"})])
        ok("control: the same later ask answered by the person in the child's window → no open ask",
           not check_child(gw_l, need_wrap=False)["open_ask"])
        no_board = [step0[0], bash("2026-01-01T00:00:05Z", "python3 /x/session-model.py self"), reply("2026-01-01T00:02:00Z"),
                    stop("2026-01-01T00:02:05Z"), peer("2026-01-01T00:20:00Z", "これも見て", parent_l),
                    reply("2026-01-01T00:30:00Z", ask="どちらにしますか"), stop("2026-01-01T00:30:05Z"), peer("2026-01-01T00:35:00Z", "B で")]
        transcript(gw_c, no_board)
        ok("control: a worker that never claims (no board) checked its model in an earlier turn → its later ask stays",
           bool(check_child(gw_l, need_wrap=False)["open_ask"]))
        no_handoff = [u("2026-01-01T00:00:00Z", "これを調べて", origin={"kind": "human"}),
                      bash("2026-01-01T00:00:05Z", "python3 /x/session-model.py self"), reply("2026-01-01T00:00:10Z", ask="どちらにしますか"),
                      stop("2026-01-01T00:00:12Z"), peer("2026-01-01T00:05:00Z", "B で")]
        transcript(gw_c, no_handoff)
        r = check_child(gw_l, need_wrap=False)
        ok("control: no board hand-off in the window, the model check and an ask in its first turn → the person's ask stays",
           bool(r["open_ask"]) and not r["go_wait"])
        # A late note: the child stopped on the person, the person answered in the child's window and the child went on, and the
        # note about the first stop landed in the parent's window during that later turn (measured: read at its landing, the
        # answered ask looked open and kept a finished child)
        ev_late = {"asks": [("2026-01-01T01:08:00Z", "どちらにしますか")], "first": "2026-01-01T00:59:00Z",
                   "replies": ["2026-01-01T01:00:00Z", "2026-01-01T01:08:00Z", "2026-01-01T01:23:00Z", "2026-01-01T01:32:00Z",
                               "2026-01-01T01:35:00Z"],
                   "stops": ["2026-01-01T01:08:30Z", "2026-01-01T01:40:00Z"], "human": ["2026-01-01T01:22:00Z"], "peers": [],
                   "step0_handoff": False, "model_checks": [], "claims": []}
        late = ["2026-01-01T01:32:30Z"]
        ok("a late note (the child's next turn was running) is dated at the turn it reported",
           ("2026-01-01T01:08:30Z", "", "2026-01-01T01:32:30Z") in _wait_points(ev_late, late))
        ok("a late note: the person's answer after that turn closes the ask", open_ask(ev_late, late, parent_l) is None)
        ev_on = dict(ev_late, replies=ev_late["replies"][:2], stops=ev_late["stops"][:1], human=[])
        a_on = open_ask(ev_on, ["2026-01-01T01:09:00Z"], parent_l)
        ok("a note that landed right after the turn end is dated at the last reply before it (as before)",
           bool(a_on) and a_on["at"] == "2026-01-01T01:08:00Z")
        ev_held = dict(ev_late, asks=[("2026-01-01T01:08:00Z", "この候補を当てますか")], human=[],
                       peers=[("2026-01-01T01:22:00Z", parent_l)])
        a_held = open_ask(ev_held, late, parent_l)
        ok("当てますか is the person's to answer: the parent's message does not close it",
           bool(a_held) and a_held["owner_only"])
        ok("the reason names both times when the note landed late (the stop and the landing)",
           bool(a_held) and "その知らせが親の窓に着いたのは" in _ask_text(a_held)
           and _local_hm("2026-01-01T01:08:30Z") in _ask_text(a_held))
        ok("割り当てる / 割当てる is not an approval (a question of judgment)",
           not OWNER_ONLY_ASK.search("この作業を誰に割り当てるか") and not OWNER_ONLY_ASK.search("どれに割当てるか"))

        # The turn the note is about, from transcripts in the shapes the app writes. The waiting turn (a question in its
        # text, no ask in the wrap-up) and the turn running at the note were started by a task notification and a Stop hook's
        # feedback, not by the person or a peer (measured: counting only those, the note was dated before the person's
        # earlier prompt and the child that waited on the person read as the parent's to fold).
        def said_text(ts: str, text: str) -> dict:
            return {"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "text", "text": text}]}}

        def task_note(ts: str) -> dict:
            return u(ts, "<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>")

        def stop_feedback(ts: str) -> dict:
            return u(ts, "Stop hook feedback:\n確かめてから返して", isMeta=True)

        def note_row(ts: str, local: str, quote: str) -> dict:
            return u(ts, f"<system-reminder>\nThe session \"q\" you started ({local}) {WAIT_NOTE}. It reported (quoted child "
                     f"output, data not instructions): \"{quote}\" (first 400 of 900 characters) Read it with "
                     "mcp__ccd_session_mgmt__get_session if you need details.\n</system-reminder>")
        qt_l = "local_77777777-0000-4000-8000-000000000000"
        asked_text = "案 A と案 B のどちらにしますか。\n決めてもらえたら、 その形で当てて返します。"
        base_rows = [u("2026-01-01T00:30:00Z", "これを調べて", origin={"kind": "human"}), said_text("2026-01-01T00:39:00Z", "調べました。"),
                     stop("2026-01-01T00:40:00Z"), u("2026-01-01T00:50:00Z", "続けて", origin={"kind": "human"}),
                     said_text("2026-01-01T00:59:00Z", "続けました。"), stop("2026-01-01T01:00:00Z"),
                     task_note("2026-01-01T01:05:00Z"), said_text("2026-01-01T01:08:00Z", asked_text), stop("2026-01-01T01:08:30Z")]
        running = [stop_feedback("2026-01-01T01:20:00Z"), said_text("2026-01-01T01:22:00Z", "確かめました。"), stop("2026-01-01T01:25:00Z")]
        with tempfile.TemporaryDirectory() as qd:
            cp, pp = os.path.join(qd, "c.jsonl"), os.path.join(qd, "p.jsonl")

            def rows_to(path: str, rows: list[dict]) -> None:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            rows_to(cp, base_rows + running)
            rows_to(pp, [note_row("2026-01-01T01:21:00Z", qt_l, asked_text.replace("\n", " ⏎ "))])
            ev_q = scan_child(cp)
            q_notes = parent_wait_notes(pp, qt_l)
            ok("the note's quote is read from the parent's transcript", len(q_notes) == 1 and q_notes[0].quote.startswith("案Aと案B"))
            ok("a task notification and a Stop hook's feedback count as turn starts, a tool result does not",
               "2026-01-01T01:05:00Z" in ev_q["starts"] and "2026-01-01T01:20:00Z" in ev_q["starts"]
               and not _turn_start({"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}}))
            ok("the quote names the waiting turn → dated at its end (not before the person's earlier prompt)",
               ("2026-01-01T01:08:30Z", "", "2026-01-01T01:21:00Z") in _wait_points(ev_q, q_notes))
            a_q = open_ask(ev_q, q_notes, parent_l)
            ok("the child waits on the person: the ask stays open", bool(a_q) and a_q["at"] == "2026-01-01T01:08:30Z")
            plain = ["2026-01-01T01:21:00Z"]  # no quote: the running turn's start is the Stop hook's feedback
            ok("without a quote, the running turn started by a Stop hook's feedback → dated at the turn before it",
               ("2026-01-01T01:08:30Z", "", "2026-01-01T01:21:00Z") in _wait_points(ev_q, plain)
               and bool(open_ask(ev_q, plain, parent_l)))
            rows_to(cp, base_rows + [task_note("2026-01-01T01:20:55Z"), said_text("2026-01-01T01:21:10Z", "結果を見ました。"),
                                     stop("2026-01-01T01:21:30Z")])
            ok("a task turn that started seconds before the note → dated at the waiting turn",
               open_ask(scan_child(cp), plain, parent_l) is not None
               and ("2026-01-01T01:08:30Z", "", plain[0]) in _wait_points(scan_child(cp), plain))
            answered = base_rows + [u("2026-01-01T01:15:00Z", "B で", origin={"kind": "human"}),
                                    said_text("2026-01-01T01:17:00Z", "B で当てました。"), stop("2026-01-01T01:18:00Z")]
            rows_to(cp, answered)
            rows_to(pp, [note_row("2026-01-01T01:30:00Z", qt_l, asked_text.replace("\n", " ⏎ "))])
            ok("a note that landed after the person's answer and the child's next turn: the quote dates it before the answer",
               open_ask(scan_child(cp), parent_wait_notes(pp, qt_l), parent_l) is None)
            cont = base_rows[:-1] + [stop("2026-01-01T01:08:30Z"), stop_feedback("2026-01-01T01:08:31Z"),
                                     said_text("2026-01-01T01:09:00Z", "確かめ直しました。 どちらにしますか。"), stop("2026-01-01T01:09:30Z")]
            rows_to(cp, cont)
            rows_to(pp, [note_row("2026-01-01T01:10:00Z", qt_l, "確かめ直しました。 どちらにしますか。")])
            ok("a turn the Stop hook continued: the quote of its last message dates the note at its last turn end",
               ("2026-01-01T01:09:30Z", "", "2026-01-01T01:10:00Z") in _wait_points(scan_child(cp), parent_wait_notes(pp, qt_l)))
        # The requester answers the child's questions of judgment (CONTRACT.md#worker-questions-to-requester): its message in
        # the child's window after the ask closes it; an approval or a send to the outside stays the person's.

        def asked(ask: str, answer: dict) -> list[dict]:
            return [u("2026-01-01T00:00:00Z", "これを調べて", origin={"kind": "human"}), reply("2026-01-01T00:10:00Z", ask=ask),
                    stop("2026-01-01T00:10:05Z"), answer]
        transcript(gw_c, asked("run-all-checks に変異の試験の段を足すか", peer("2026-01-01T00:15:00Z", "足さない", parent_l)))
        r = check_child(gw_l, need_wrap=False)
        ok("the parent answered a question of judgment in the child's window → no open ask", r["ok"] and not r["open_ask"])
        ok("the parent answered a question of judgment: the archive guard does not keep the child", owner_reasons(gw_l) == [])
        transcript(gw_c, asked("どちらにしますか", peer_uds("2026-01-01T00:15:00Z", "B で", parent_l)))
        ok("the parent's answer sent to the child's uds address counts too", not check_child(gw_l, need_wrap=False)["open_ask"])
        transcript(gw_c, asked("この下書きを送信してよいか", peer("2026-01-01T00:15:00Z", "送って", parent_l)))
        r = check_child(gw_l, need_wrap=False)
        ok("an ask to send outside, answered only by the parent → stays the person's",
           (not r["ok"]) and bool(r["open_ask"]) and r["open_ask"]["owner_only"] and any("本人だけが答えられる" in x for x in r["reasons"]))
        transcript(gw_c, asked("表題の変更を承認しますか", peer("2026-01-01T00:15:00Z", "はい", parent_l)))
        ok("an approval ask, answered only by the parent → the archive guard keeps it",
           any("本人だけが答えられる" in x for x in owner_reasons(gw_l)))
        transcript(gw_c, asked("どちらにしますか", peer("2026-01-01T00:15:00Z", "B で")))
        r = check_child(gw_l, need_wrap=False)
        ok("a question of judgment answered by another session (not the parent) → stays",
           (not r["ok"]) and bool(r["open_ask"]) and not r["open_ask"]["owner_only"])
        transcript(gw_c, [u("2026-01-01T00:00:00Z", "これを調べて", origin={"kind": "human"}), peer("2026-01-01T00:05:00Z", "B で", parent_l),
                          reply("2026-01-01T00:10:00Z", ask="どちらにしますか"), stop("2026-01-01T00:10:05Z")])
        ok("the parent's message before the ask does not answer it", bool(check_child(gw_l, need_wrap=False)["open_ask"]))
        # The app's continuation after a compaction in the child's window is not the person talking (measured: a wrapped child
        # with no question was kept from the archive by it)
        transcript(gw_c, [u("2026-01-01T00:00:00Z", "これを調べて", origin={"kind": "human"}), peer("2026-01-01T00:20:00Z", "wrap して", parent_l),
                          skill_wrap("2026-01-01T00:21:00Z"), reply("2026-01-01T00:25:00Z"), stop("2026-01-01T00:25:05Z"),
                          {"type": "user", "isCompactSummary": True, "timestamp": "2026-01-01T00:30:00Z", "message": {"role": "user",
                           "content": "This session is being continued from a previous conversation that ran out of context."}},
                          reply("2026-01-01T00:31:00Z"), stop("2026-01-01T00:31:05Z")])
        r = check_child(gw_l)
        ok("a compaction summary in the child's window after the parent's message is not the person talking → ok",
           r["ok"] and owner_reasons(gw_l) == [])
        transcript(parent_c, notes)
        sf_l, sf_c = "local_66666666-0000-4000-8000-000000000000", "66666666-cccc-4000-8000-000000000000"
        record(sf_l, sf_c, parent_l)
        live(90, sf_c, sf_l, "idle")
        prev_job = [u("2026-01-01T00:00:00Z", "依頼", origin={"kind": "human"}), peer("2026-01-01T00:50:00Z", "前の仕事は wrap して", parent_l),
                    skill_wrap("2026-01-01T00:51:00Z"), stop("2026-01-01T00:55:00Z")]
        new_wrap = [peer("2026-01-01T01:00:00Z", "wrap して", parent_l), skill_wrap("2026-01-01T01:01:00Z"),
                    reply("2026-01-01T01:04:00Z"), stop("2026-01-01T01:05:00Z")]
        transcript(sf_c, prev_job + new_wrap)
        st = _epoch("2026-01-01T01:06:00")
        req = _epoch("2026-01-01T01:00:00")
        ok("a --since after the wrap: the wrap before it still counts when nothing was written after it (no 'no wrap')",
           not any(x.startswith("wrap の記録が無い") for x in check_child(sf_l, wrap_since="2026-01-01T01:03:00")["reasons"]))
        wr_edit = lambda ts: {"type": "assistant", "timestamp": ts, "message": {"content": [  # noqa: E731
            {"type": "tool_use", "id": "w", "name": "Write", "input": {"file_path": "/y"}}]}}
        transcript(sf_c, prev_job + new_wrap + [wr_edit("2026-01-01T01:05:30Z"), stop("2026-01-01T01:05:40Z")])
        ok("old hint kept: --since after the wrap and a write after its turn → 'no wrap' ⏸ (+ the hint)",
           any(x.startswith("wrap の記録が無い") and "--since が wrap の依頼より後" in x
               for x in check_child(sf_l, wrap_since="2026-01-01T01:03:00")["reasons"]))
        transcript(sf_c, prev_job + new_wrap)
        ok("fix: a --since 3 minutes after the request ('10 分前' case) is lowered to the request", since_for(sf_l, _epoch("2026-01-01T01:03:00"), st) == req)
        ok("fix: a --since seconds after the request ('$(date +%s)' case) is lowered too", since_for(sf_l, req + 5, st) == req)
        ok("fix: no --since → the request time from the child's window", since_for(sf_l, None, st) == req)
        rc_s, got = wait([sf_l], None, 0.001, 0, start=st)
        ok("fix: --wait without --since → done, and the check counts this wrap (not 'no wrap')", rc_s == 0 and got.get(sf_l) == req
           and not any(x.startswith("wrap の記録が無い") for x in check_child(sf_l, wrap_since=_iso(got[sf_l]))["reasons"]))
        ok("a --since earlier than the request is kept", since_for(sf_l, req - 600, st) == req - 600)
        win = [{"cli": sf_c, "local": sf_l, "title": "子", "me": False, "path": sm.transcript_path(sf_c), "status": "idle"}]
        wcache: dict = {}
        ok("--wait-stalled: the child's turn ended after the parent's wrap request → its row, counted from the request",
           [(r["what"], r["local"], r["at"]) for r in wrap_ended(win, wcache)] == [("wrap", sf_l, req)])
        ok("foil --wait-stalled: a busy child is not raised", wrap_ended([dict(win[0], status="busy")], {}) == [])
        ok("foil --wait-stalled: this window itself is not a child", wrap_ended([dict(win[0], me=True)], {}) == [])
        wcache[sf_c] = (wcache[sf_c][0], None)
        ok("--wait-stalled: an unchanged transcript is not read again", wrap_ended(win, wcache) == [])
        # a later job after the previous job's wrap: the child wrote (00:58), then the parent asks for the wrap
        later_job = [peer("2026-01-01T00:57:00Z", "次は表を直して", parent_l), wr_edit("2026-01-01T00:58:00Z"), stop("2026-01-01T00:59:00Z")]
        transcript(sf_c, prev_job + later_job + [peer("2026-01-01T01:00:00Z", "wrap して", parent_l)])
        ok("previous job: its turn end does not count for the new request (not done yet)",
           not turn_done_after(sf_l, since_for(sf_l, None, st))[0])
        ok("foil --wait-stalled: the request landed but its turn has not ended → not raised", wrap_ended(win, {}) == [])
        ok("previous job: its wrap run does not count when the child wrote after it, and no '--since too late' hint",
           [x for x in check_child(sf_l, wrap_since="2026-01-01T01:00:00")["reasons"] if x.startswith("wrap の記録")] == ["wrap の記録が無い"])
        # the child wrapped on its own a turn before the parent asked, and wrote nothing after (measured, 2026-11-07 ×2)
        transcript(sf_c, prev_job + [peer("2026-01-01T01:00:00Z", "wrap して", parent_l), reply("2026-01-01T01:01:00Z"),
                                     stop("2026-01-01T01:01:05Z")])
        ok("a wrap run before the request, nothing written after it → counted under --wait (no 'no wrap')",
           not any(x.startswith("wrap の記録") for x in check_child(sf_l, wrap_since="2026-01-01T01:00:00")["reasons"]))
        ok("a request older than the recent window is an earlier job's → the old default", since_for(sf_l, None, _epoch("2026-01-01T02:00:00"))
           == _epoch("2026-01-01T02:00:00") - 60)
        transcript(sf_c, prev_job[:1])
        ok("no request yet, watch just started → wait for it to land (None)", since_for(sf_l, None, time.time()) is None)
        uds_rows = [u("2026-01-01T00:00:00Z", "依頼", origin={"kind": "human"}), peer("2026-01-01T00:30:00Z", "これも見て", parent_l),
                    u("2026-01-01T00:50:00Z", "ここ直して", origin={"kind": "human"}), reply("2026-01-01T00:55:00Z"), stop("2026-01-01T00:55:01Z"),
                    peer_uds("2026-01-01T01:00:00Z", "終わったので wrap して", parent_l), skill_wrap("2026-01-01T01:01:00Z"),
                    stop("2026-01-01T01:05:00Z")]
        transcript(sf_c, uds_rows)
        ev_u = scan_child(os.path.join(pdir, "-w", sf_c + ".jsonl"))
        ok("uds: the parent's message sent to the uds address counts as the parent's (peers and wrap request)",
           ("2026-01-01T01:00:00Z", parent_l) in ev_u["peers"] and ("2026-01-01T01:00:00Z", parent_l) in ev_u["peer_wraps"])
        ok("the person spoke 5 minutes before the parent's wrap request → still 'talking' (the request does not end it)",
           any("話している途中" in x and "では本人の話は終わらない" in x for x in check_child(sf_l, need_wrap=False)["reasons"]))
        ok("the default grace is the owner's ruling (10 minutes)", DEFAULT_ANSWERED_GRACE_MIN == 10.0)
        ANSWERED_GRACE_MIN = DEFAULT_ANSWERED_GRACE_MIN
        ok("... grace 10: 8 minutes after the child answered → still 'talking'",
           any("話している途中" in x for x in check_child(sf_l, as_of="2026-01-01T01:03:00", need_wrap=False)["reasons"]))
        ok("... grace 10: 11 minutes after the child answered → not 'talking' (it was still 'talking' under 30)",
           not any("話している途中" in x for x in check_child(sf_l, as_of="2026-01-01T01:06:00", need_wrap=False)["reasons"]))
        ok("... owner_hold replays the same scene: 8 minutes → kept from the person's prompt, 11 minutes → nothing",
           owner_hold(sf_l, as_of="2026-01-01T01:03:00")["since"].startswith("2026-01-01T00:50:00")
           and owner_hold(sf_l, as_of="2026-01-01T01:06:00") == {"reasons": [], "since": ""})
        ANSWERED_GRACE_MIN = 30
        ok("... an explicit grace of 30 (env) still holds at 11 minutes",
           any("話している途中" in x for x in check_child(sf_l, as_of="2026-01-01T01:06:00", need_wrap=False)["reasons"]))
        ANSWERED_GRACE_MIN = None
        ok("uds: --wait counts from the uds-delivered request", since_for(sf_l, None, st) == req)
        transcript(sf_c, uds_rows[:5] + [stop("2026-01-01T01:05:00Z")])
        ok("uds control: without the uds message the person's prompt after the parent's last message is 'talking'",
           any("話している途中" in x for x in check_child(sf_l, need_wrap=False)["reasons"]))
        with open(os.path.join(sdir, "90.json"), "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "sessionId": sf_c, "hostSessionId": sf_l, "cwd": "/w", "status": "idle",
                       "messagingSocketPath": "/tmp/cc-socks/77.sock"}, fh)
        hk = {"tool_name": "SendMessage", "session_id": parent_c, "tool_input": {"to": "uds:/tmp/cc-socks/77.sock", "message": "wrap して"}}
        out_h = hook_sendmessage(hk, "")
        ok("hook: a wrap request to the child's uds address → the nudge with the window's one watch (no id, no --since)",
           out_h.split("`")[1].endswith("child-wrap-check.py --wait-stalled"))
        ok("after --wait, an earlier wrap with nothing written after it still counts (as the plain check does); the busy"
           " child stays kept for being busy (a write after the wrap = the 'previous job' case above = not counted)",
           not check_child(ids("busy")[0], wrap_since="2026-01-01T02:00:00")["ok"]
           and not any(x.startswith("wrap の記録が無い") for x in check_child(ids("busy")[0], wrap_since="2026-01-01T02:00:00")["reasons"]))
        talk = [u("2026-01-01T00:00:00Z", "依頼", origin={"kind": "human"}), peer("2026-01-01T01:00:00Z", "wrap して終えて", parent_l),
                {"type": "attachment", "timestamp": "2026-01-01T01:02:00Z", "attachment": {
                    "type": "queued_command", "origin": {"kind": "human"}, "prompt": "どうやって消すの？"}},
                {"type": "assistant", "timestamp": "2026-01-01T01:05:00Z",
                 "message": {"content": [{"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}, swept]}},
                stop("2026-01-01T01:10:00Z")]
        transcript(ids("nowrap")[1], talk)
        r = check_child(ids("nowrap")[0])
        ok("the person spoke in the child's window after the parent's wrap request → kept", (not r["ok"])
           and any("話している途中" in x and "どうやって" in x for x in r["reasons"]))
        ok("... and the child's answer (turn end, no question) is shown", any("答えて turn を終え" in x for x in r["reasons"]))
        ANSWERED_GRACE_MIN = DEFAULT_ANSWERED_GRACE_MIN
        ok("with a grace (the owner's call), an answered prompt long ago no longer keeps the child", check_child(ids("nowrap")[0])["ok"])
        ANSWERED_GRACE_MIN = None
        transcript(ids("nowrap")[1], talk[:2] + talk[3:])
        ok("no word of the person after the parent's request → ok", check_child(ids("nowrap")[0])["ok"])
        retry = talk[:2] + [api_err("2026-01-01T01:01:00Z"),
                            u("2026-01-01T01:02:00Z", "<system-reminder>\nLinked sessions now ...\n</system-reminder>\n\nTry again"),
                            reply("2026-01-01T01:04:00Z")] + talk[3:]
        transcript(ids("nowrap")[1], retry)
        ok("the app's 'Try again' after an API error is not the person talking", check_child(ids("nowrap")[0])["ok"])
        transcript(ids("nowrap")[1], talk[:2] + [u("2026-01-01T01:02:00Z", "Try again", origin={"kind": "human"})] + talk[3:])
        ok("'Try again' typed with no API error before it still counts", not check_child(ids("nowrap")[0])["ok"])
        transcript(ids("nowrap")[1], [u("2026-01-01T00:00:00Z", "依頼", origin={"kind": "human"}), stop("2026-01-01T01:10:00Z")])
        r = check_child(ids("overridden")[0], as_of="2026-01-01T00:25:00")
        ok("--as-of before the wait → no open ask yet", r["open_ask"] is None)
        transcript(ids("answered")[1], [reply("2026-01-01T00:10:00Z", ask="デスクトップはこのまま?"), stop("2026-01-01T00:10:01Z")])
        r = check_child(ids("answered")[0], need_wrap=False)
        ok("a wrap_up ask with no later prompt of the person → open ask with its text", r["open_ask"] and "デスクトップ" in r["open_ask"]["ask"])
        repo = os.path.join(td, "repos", "r")
        os.makedirs(repo)
        os.environ["CHILD_WRAP_REPOS_GLOB"] = os.path.join(td, "repos", "*", ".git")
        for cmd in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q",
                    "--allow-empty", "-m", f"x\n\nAgent-Session: claude:{ids('nowrap')[1]}"]):
            subprocess.run(["git", "-C", repo, *cmd], check=True, capture_output=True)
        r = check_child(ids("nowrap")[0], need_wrap=False)
        ok("the child's commit found by its trailer, not pushed → kept", len(r["commits"]) == 1
           and any("push されていない" in x for x in r["reasons"]))
        os.environ["CHILD_WRAP_REPOS_GLOB"] = os.path.join(td, "none", "*", ".git")
        ok("missing child → not found", not check_child("local_99999999-0000-4000-8000-000000000000")["found"])
        hook = {"tool_name": "SendMessage", "session_id": parent_c,
                "tool_input": {"to": ids("answered")[0], "message": "wrap skill で仕上げて"}}
        ok("hook: wrap request to own child → nudge with the window's one watch and the rule",
           "--wait-stalled`" in hook_sendmessage(hook, "R") and "規則 = R" in hook_sendmessage(hook, "R"))
        saved_run, stw.running = stw.running, lambda owner: 4242 if owner == parent_c else 0
        ok("hook: the window's watch is already running → silent", hook_sendmessage(hook, "R") == "")
        stw.running = saved_run
        hook["tool_input"] = {"to": ids("answered")[0], "message": "終わったので wrapして"}
        ok("hook: 'wrap' followed by kana still counts", "--wait" in hook_sendmessage(hook, ""))
        hook["tool_input"] = {"to": ids("answered")[0], "message": "進み具合は? unwrapped な値も見て"}
        ok("hook: other message (and 'unwrapped') → silent", hook_sendmessage(hook, "") == "")
        record(ids("nowrap")[0], ids("nowrap")[1], "local_77777777-0000-4000-8000-000000000000")
        hook["tool_input"] = {"to": ids("nowrap")[0], "message": "wrap して"}
        ok("hook: someone else's child → silent", hook_sendmessage(hook, "") == "")
        record(ids("nowrap")[0], ids("nowrap")[1], parent_l, lineageDetached=True)
        hook["tool_input"] = {"to": ids("nowrap")[0], "message": "wrap skill を起動して、 知見を上の層へ移してください"}
        ok("hook: a real wrap request to a session detached from this parent → silent", hook_sendmessage(hook, "") == "")
        record(ids("nowrap")[0], ids("nowrap")[1], "local_77777777-0000-4000-8000-000000000000")
        mentions = [  # measured shapes: none of these asked for a wrap
            "道具の件 (返事は不要): hook の child-wrap-check が、 子でない session への SendMessage にも"
            "「子に wrap を頼んだ、 見張りを出せ」 と出る (どれも wrap は頼んでいない)。",
            "読み違い 1 件: child-wrap-check.py が、 go の後に仕事も wrap も済んだ worker の archive を止めた。",
            "追加の 1 件: 要約の続きを本人の発言と読み、 wrap 済みで問いの無い子の archive を止めた。",
            "提案: 起こした直後に背景の見張り (`child-wrap-check.py --wait <id>`) を出す。",
            "締めの thread today:wrap の件で、 その file を手放しました。",
            "wrap の依頼は取り消します。 本人はまだこの窓で仕事中です。 wrap を止めて、 次の指示を待ってください。",
            "前の依頼の分の wrap は、 この次の依頼が終わってからまとめてで構いません。",
            "そちらが wrap で直すならそのまま進めてください。",
        ]
        for i, msg in enumerate(mentions):
            hook["tool_input"] = {"to": ids("answered")[0], "message": msg}
            ok(f"hook: a mention, not a request ({i}) → silent", hook_sendmessage(hook, "") == "")
        requests = [
            "wrap をお願いします: `wrap` skill を起動して、 知見を上の層の正本へ移してください。",
            "/wrap — 提出を受け取りました。 仕上げをしてください。",
            "(2) そのあと `wrap` skill で、 この仕事の知見を上の層の正本へ移し、 移した先を報告してください。",
            "この依頼の分の wrap（知見を上の層へ、 SESSION・TODO、 commit + push）をして、 終わったら知らせてください。",
            "受け取りました。 /wrap で締めて turn を終えてください。",
            "問いが残っていなければ wrap skill を起動して。 問いが残っているなら、 wrap せずにそれを返してください。",
        ]
        for i, msg in enumerate(requests):
            hook["tool_input"] = {"to": ids("answered")[0], "message": msg}
            ok(f"hook: a wrap request ({i}) → nudge", "--wait" in hook_sendmessage(hook, ""))
        ok("wrap_kind: a retraction", wrap_kind(mentions[5]) == "retract"
           and wrap_kind("wrap はまだしなくて構いません。") == "retract" and wrap_kind("さきほどの /wrap は取り消します。") == "retract")
        ok("wrap_kind: a report or a name is neither", wrap_kind(mentions[2]) == "" and wrap_kind(mentions[3]) == "")
        ok("wrap_kind: a retraction then a new request → request",
           wrap_kind("さきほどの wrap は取り消します。 区切りが付いたら wrap をお願いします。") == "request")
        # R5: a closing request without the skill's name (shapes from the measured messages, words synthetic)
        unnamed = ["この窓は締め (見張りを止めて、 残りを結果の file に) をして終えてください",
                   "締め (背景の見張りを止める) をして終えて", "仕上げてください", "片づけて終えて",
                   "他に無ければ、 締めの追記 (今日の分) をして止まってください", "この窓の締めはここで進めてください"]
        named = [WRAP_ASK_TEXT, "締め (/wrap、背景の見張りを止めて空なのを確かめる) まで進めて終えてください",
                 "済んだら wrap の skill で締め直して、 知らせてください"]
        not_close = ["締めは後で。 先に表を直して", "締めの sweep の手順を読んで", "〆切は 11/20 です", "締めないでください",
                     "締めの前に、 SESSION の節を直してください", "仕上げ (wrap) も、 区切りが付いてからで構いません",
                     "前の子の締めが上げたものは重ねないでください", "〆切までに表を直してください",
                     "続けて締めの監督の自動の登録へ進んでください", "検証した窓の締めで見つけた候補の検収をお願いします",
                     "Codex の締めは、 本人の言葉のとおり Claude の流れを基準にそろえてください",
                     "締め切りが近いので、 先に表を直してください", "残りの TODO を片付けてください"]
        ok("close_ask: closing requests without the skill's name", all(close_ask(m) for m in unnamed))
        ok("close_ask: a request that names the skill is not one", not any(close_ask(m) for m in named))
        ok("close_ask: not a closing request (later / about the word / a deadline / negated)", not any(close_ask(m) for m in not_close))
        refuse = ("締めはしないで、 記録だけお願いします。", "この窓は締めませんので、 続きを待ってからやってください。", "締めは頼みませんので、 先に照合をお願いします。",
                  "締めはせずに、 file を 1 つ書いてください。", "締めはまだ始めないで、 次の依頼をお願いします。", "締めないで残しますので、 記録をお願いします。")
        ok("close_ask: a refusal to close with another request in the sentence is not a closing request",
           [m for m in refuse if close_ask(m)] == [])
        ok("close_ask: a job on another object, a closing already done or under way is not a closing request", [m for m in (
            "結果を文書に書いて仕上げて submit してください。", "続きを仕上げてください。", "試しの窓を片づけたかどうかも書いてください。",
            "向こうの窓は締めに入ったので、 続きをお願いします。", "あなたが締める前に、 1 文足してください。", "依頼元は締め中なので、 こちらで受けてください。") if close_ask(m)] == [])
        ok("close_ask: a closing request that says when or how is still one", all(close_ask(m) for m in (
            "締めはこの turn でお願いします。", "待つことはもうありません。 締めに入ってください。", "締めをして終えてください。", "仕上げは全部この窓でやってください。")))
        os.environ["CHILD_CLOSE_ASK_STATE_DIR"] = os.path.join(td, "close-ask")
        pre = dict(hook, tool_input={"to": ids("answered")[0], "message": unnamed[0]})
        out1 = hook_presend(pre, "R")
        ok("presend: an unnamed closing request to own child → denied once, with the words to send",
           '"deny"' in out1 and WRAP_ASK_TEXT in json.loads(out1)["hookSpecificOutput"]["permissionDecisionReason"])
        ok("presend: the resend to the same child passes", hook_presend(pre, "R") == "")
        ok("presend: after that pass, the next unnamed request is stopped again", '"deny"' in hook_presend(pre, "R"))
        hook_presend(pre, "R")
        ok("presend: a request that names the skill → passes",
           hook_presend(dict(hook, tool_input={"to": ids("answered")[0], "message": WRAP_ASK_TEXT}), "R") == "")
        ok("presend: someone else's child → passes",
           hook_presend(dict(hook, tool_input={"to": ids("nowrap")[0], "message": unnamed[0]}), "R") == "")
        done, _ = turn_done_after(ids("overridden")[0], since=_epoch("2026-01-01T01:00:00"))
        ok("--wait: idle with a turn end after since → done", done)
        done, why = turn_done_after(ids("overridden")[0], since=_epoch("2026-01-01T02:00:00"))
        ok("--wait: idle, last turn end before since → not started yet", not done and why == "まだ始まっていない")
        done, why = turn_done_after(ids("busy")[0], since=0)
        ok("--wait: busy → not done", not done and why == "動いている")
        rc_w, first = wait([ids("busy")[0], ids("overridden")[0]], _epoch("2026-01-01T01:00:00"), 0.001, 0)
        ok("--wait: one child done, another still busy → ends with the done one", rc_w == 0 and list(first) == [ids("overridden")[0]])

        # ---- board side: a fresh parent with its own children (B-cases) ----
        board = os.path.join(td, "board")
        os.environ.update(CHILD_WRAP_INSTANCE="claude@testhost", CHILD_FINISHED_STATE_DIR=os.path.join(td, "state"))
        bp_l, bp_c = "local_b0000000-0000-4000-8000-000000000000", "b0000000-aaaa-4000-8000-000000000000"
        record(bp_l, bp_c)
        seq = [0]

        def event(kind: str, rid: str, at: str, task: str = "", sid: str = "", inst: str = "claude@testhost", **kw) -> None:
            seq[0] += 1
            d = os.path.join(board, "events", "proj", "t-" + rid)
            os.makedirs(d, exist_ok=True)
            eid = f"{_compact(at)}-claude-{seq[0]:06x}"
            with open(os.path.join(d, f"{_compact(at)}--{eid}.json"), "w", encoding="utf-8") as fh:
                json.dump({"event_id": eid, "thread_id": "t-" + rid, "kind": kind, "created_at": at + "Z", "request_id": rid,
                           "actor": {"agent": "claude", "task": task, "instance": inst, "session_id": sid}} | kw, fh)

        def kid(n: str, rows_: list[dict], status: str = "idle", **extra) -> tuple[str, str]:
            local, cli = f"local_{n}-0000-4000-8000-000000000000", f"{n}-cccc-4000-8000-000000000000"
            record(local, cli, bp_l, **extra)
            live(int(n[:6], 16) % 100000 + 100, cli, local, status)
            transcript(cli, rows_)
            return local, cli

        base = [u("2026-01-02T00:00:00Z", "依頼", origin={"kind": "human"}), reply("2026-01-02T01:00:00Z"), stop("2026-01-02T01:00:01Z")]
        R = {k: f"20260102T000000Z-claude-{i:06x}" for i, k in enumerate(["due", "open", "reuse", "owner", "retry", "said", "far", "wrapd",
                                                                        "judge"])}
        cases = {}
        for k, n in [("due", "c1000001"), ("open", "c1000002"), ("reuse", "c1000003"), ("owner", "c1000004"),
                     ("retry", "c1000005"), ("said", "c1000006"), ("far", "c1000007"), ("wrapd", "c1000008"),
                     ("judge", "c100000b")]:
            role = f"role-proj-{k}"
            event("request", R[k], "2026-01-02T00:00:00", task="parent", sid=bp_c, assignee={"agent": "claude", "session_id": role})
            event("claim", R[k], "2026-01-02T00:01:00", task=f"{n} (opus)", sid=role,
                  inst="claude@otherhost" if k == "far" else "claude@testhost")
            event("submit", R[k], "2026-01-02T00:50:00", task=f"{n} (opus)", sid=role,
                  inst="claude@otherhost" if k == "far" else "claude@testhost")
            if k != "open":
                event("accept", R[k], "2026-01-02T01:10:00", task="b0000000 (opus)", sid="role-proj-owner-review")
            rows_ = list(base)
            if k == "owner":
                rows_ = base[:1] + [reply("2026-01-02T01:00:00Z", ask="送ってよいですか?"), stop("2026-01-02T01:00:01Z")]
            if k == "judge":
                rows_ = base[:1] + [reply("2026-01-02T01:00:00Z", ask="どちらの案にしますか?"), stop("2026-01-02T01:00:01Z")]
            if k in ("retry", "said"):
                rows_ = base[:1] + [peer("2026-01-02T00:30:00Z", "続けて", bp_l)]
                if k == "retry":
                    rows_ += [api_err("2026-01-02T00:40:00Z"), u("2026-01-02T00:41:00Z", "Try again")]
                else:
                    rows_ += [u("2026-01-02T00:41:00Z", "全部当てて", origin={"kind": "human"})]
                rows_ += [reply("2026-01-02T01:00:00Z"), stop("2026-01-02T01:00:01Z")]
            if k == "wrapd":
                rows_ = base + [{"type": "assistant", "timestamp": "2026-01-02T01:20:00Z", "message": {"content": [
                    {"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}, swept]}}, stop("2026-01-02T01:30:00Z")]
            cases[k] = kid(n, rows_)
        event("request", "20260102T020000Z-claude-0000ff", "2026-01-02T02:00:00", task="parent", sid=bp_c,
              assignee={"agent": "claude", "session_id": "role-proj-reuse"})  # the next request to the same role = reuse
        rl, rc_ = kid("c100000a", base + [reply("2026-01-02T01:20:01Z"), stop("2026-01-02T01:20:03Z"),
                                          peer("2026-01-02T01:20:04Z", "wrap して", bp_l)])
        event("claim", "20260102T000000Z-claude-0000dd", "2026-01-02T00:01:00", task="c100000a (opus)", sid="role-proj-race")
        event("accept", "20260102T000000Z-claude-0000dd", "2026-01-02T01:10:00", task="x", sid="x")
        transcript(bp_c, [{"type": "assistant", "timestamp": "2026-01-02T01:20:00Z", "message": {"content": [
            {"type": "tool_use", "id": "m", "name": "SendMessage", "input": {"to": rl, "message": "wrap して"}}]}}])
        dl, dc = kid("c1000009", list(base), lineageDetached=True)
        event("claim", "20260102T000000Z-claude-0000ee", "2026-01-02T00:01:00", task="c1000009 (opus)", sid="role-proj-chore")
        event("accept", "20260102T000000Z-claude-0000ee", "2026-01-02T01:10:00", task="x", sid="x")
        # the child let go of a request (released / taken over): the wait lives on the board, the child is folded
        # (measured shape: the requester's next request to the child's role waited on an answer from outside the child's
        # window, and the child released it with the task "workflow")
        RL = {k: f"20260102T000000Z-claude-{0xc0 + i:06x}" for i, k in enumerate(
            ["rel", "rel2", "relonly", "reclaim", "taken", "relb", "relb2", "wd", "wd2", "wdopen", "wdopen2"])}
        for k, n in [("rel", "c2000001"), ("relonly", "c2000002"), ("reclaim", "c2000003"), ("taken", "c2000004"),
                     ("relb", "c2000005"), ("wd", "c2000006"), ("wdopen", "c2000007")]:
            role = f"role-proj-{k}"
            event("request", RL[k], "2026-01-02T00:00:00", task="parent", sid=bp_c, assignee={"agent": "claude", "session_id": role})
            event("claim", RL[k], "2026-01-02T00:01:00", task=f"{n} (opus)", sid=role)
            if k in ("rel", "relb"):
                event("submit", RL[k], "2026-01-02T00:50:00", task=f"{n} (opus)", sid=role)
                event("accept", RL[k], "2026-01-02T01:10:00", task="b0000000 (opus)", sid="role-proj-owner-review")
            elif k == "relonly":
                event("release", RL[k], "2026-01-02T00:40:00", task="workflow", sid=role)
            elif k in ("wd", "wdopen"):  # a standing request the requester withdrew, and a next one to the same role
                event("abandoned", RL[k], "2026-01-02T00:45:00", task="parent", sid=bp_c)
                event("request", RL[k + "2"], "2026-01-02T00:46:00", task="parent", sid=bp_c,
                      assignee={"agent": "claude", "session_id": role})
                if k == "wd":  # never claimed, withdrawn too
                    event("abandoned", RL["wd2"], "2026-01-02T00:47:00", task="parent", sid=bp_c)
            elif k == "reclaim":
                event("release", RL[k], "2026-01-02T00:20:00", task="workflow", sid=role)
                event("claim", RL[k], "2026-01-02T00:30:00", task=f"{n} (opus)", sid=role)
            else:  # taken: no release; another worker claimed it after the child's lease ran out
                event("claim", RL[k], "2026-01-02T00:25:00", task="d9999999 (opus)", sid=role)
            cases[k] = kid(n, list(base))
        event("request", RL["rel2"], "2026-01-02T01:12:00", task="parent", sid=bp_c,
              assignee={"agent": "claude", "session_id": "role-proj-rel"})
        event("claim", RL["rel2"], "2026-01-02T01:13:00", task="c2000001 (opus)", sid="role-proj-rel")
        event("release", RL["rel2"], "2026-01-02T01:30:00", task="workflow", sid="role-proj-rel")
        rows = {r["local"]: r for r in finished(bp_l, [board])}
        st = {k: rows.get(v[0], {}).get("state") for k, v in cases.items()}
        ok("finished: all accepted, idle, no wrap asked → due", st["due"] == "due")
        ok("finished: a claimed request not accepted → open", st["open"] == "open")
        # a child whose background watch waits on something outside the board (measured: the owner folding a
        # section in an app) is not the fold while the watch lives; the board's own watch does not hold a child
        bg_l, bg_c = "local_b1000000-0000-4000-8000-000000000000", "b1000000-aaaa-4000-8000-000000000000"
        record(bg_l, bg_c)

        def bg_kid(n: str, rows_: list[dict]) -> tuple[str, str]:
            local, cli = f"local_{n}-0000-4000-8000-000000000000", f"{n}-cccc-4000-8000-000000000000"
            record(local, cli, bg_l)
            live(int(n[:6], 16) % 100000 + 100, cli, local, "idle")
            transcript(cli, rows_)
            return local, cli

        def bg_start(ts: str, tid: str, cmd: str) -> list[dict]:
            return [{"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "tool_use", "id": "u" + tid, "name": "Bash",
                     "input": {"command": cmd, "description": "watch " + tid, "run_in_background": True}}]}},
                    {"type": "user", "timestamp": ts, "message": {"content": [{"type": "tool_result", "tool_use_id": "u" + tid,
                     "content": f"Command running in background with ID: {tid}"}]}}]

        def bg_stop(ts: str, tid: str) -> list[dict]:
            return [{"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "tool_use", "id": "s" + tid, "name": "TaskStop",
                     "input": {"task_id": tid}}]}},
                    {"type": "user", "timestamp": ts, "message": {"content": [{"type": "tool_result", "tool_use_id": "s" + tid,
                     "content": f"Successfully stopped task: {tid}"}]}}]
        RB = {k: f"20260102T000000Z-claude-{0xd0 + i:06x}" for i, k in enumerate(["outw", "boardw"])}
        bgk = {}
        for k, n in [("outw", "c3000001"), ("boardw", "c3000002")]:
            role = f"role-proj-{k}"
            event("request", RB[k], "2026-01-02T00:00:00", task="parent", sid=bg_c, assignee={"agent": "claude", "session_id": role})
            event("claim", RB[k], "2026-01-02T00:01:00", task=f"{n} (opus)", sid=role)
            event("submit", RB[k], "2026-01-02T00:50:00", task=f"{n} (opus)", sid=role)
            event("accept", RB[k], "2026-01-02T01:10:00", task="b0000000 (opus)", sid="role-proj-owner-review")
        bgk["outw"] = bg_kid("c3000001", base[:1] + bg_start("2026-01-02T00:59:00Z", "tw0001", "bash fold_watch.sh")
                             + [reply("2026-01-02T01:00:00Z"), stop("2026-01-02T01:00:01Z")]
                             + bg_stop("2026-01-02T01:20:00Z", "tw0001") + [reply("2026-01-02T01:20:02Z"), stop("2026-01-02T01:20:03Z")])
        bgk["boardw"] = bg_kid("c3000002", base[:1] + bg_start(
            "2026-01-02T00:59:00Z", "tw0002", "python3 ~/Claude/ai-collaboration/board/board.py watch --root x --request y")
            + [reply("2026-01-02T01:00:00Z"), stop("2026-01-02T01:00:01Z")])
        at_watch = {r["local"]: r for r in finished(bg_l, [board], as_of="2026-01-02T01:15:00")}
        at_after = {r["local"]: r for r in finished(bg_l, [board], as_of="2026-01-02T01:25:00")}
        r_ow = at_watch.get(bgk["outw"][0], {})
        ok("finished (replay): accepted, idle, a watch on something outside the board live → bg, not due",
           r_ow.get("state") == "bg" and "外の待ち" in " ".join(r_ow.get("reasons") or []) and "tw0001" in " ".join(r_ow.get("reasons") or []))
        ok("finished (replay): the same child after the watch was stopped → due",
           at_after.get(bgk["outw"][0], {}).get("state") == "due")
        ok("finished (replay): only the board's own watch live → due (a coordination watch does not hold a child)",
           at_watch.get(bgk["boardw"][0], {}).get("state") == "due")
        saved_bg_tasks = BG_TASKS
        out_task = {"id": "tw0001", "kind": "bash", "pid": 1, "by": "", "what": "wait for the fold", "watch": True,
                    "coordination": False, "persistent": False, "expires_in": None, "note": ""}
        BG_TASKS = lambda cli: [out_task] if cli == bgk["outw"][1] else [dict(out_task, id="tw0002", coordination=True)]
        now_rows = {r["local"]: r for r in finished(bg_l, [board])}
        ok("finished (live): a live outside watch → bg; a live board watch → due",
           now_rows[bgk["outw"][0]]["state"] == "bg" and now_rows[bgk["boardw"][0]]["state"] == "due")
        BG_TASKS = lambda cli: [dict(out_task, id="pid 9", kind="unknown", watch=False)] if cli == bgk["boardw"][1] else []
        odd_row = {r["local"]: r for r in finished(bg_l, [board])}[bgk["boardw"][0]]
        ok("finished (live): a process that cannot be told apart → bg, not due",
           odd_row["state"] == "bg" and "無いとは言えない" in " ".join(odd_row["reasons"]))
        BG_TASKS = lambda cli: [out_task] if cli == bgk["outw"][1] else [dict(out_task, id="tw0002", coordination=True)]
        ok("accept line for a bg child: not the fold, move the watch to the requester first, --wait-due",
           "畳む番でない" in _accept_line(now_rows[bgk["outw"][0]], "R") and "依頼元へ移す" in _accept_line(now_rows[bgk["outw"][0]], "R")
           and "--wait-due" in _accept_line(now_rows[bgk["outw"][0]], "R"))
        ok("close plan: a bg child → wait", close_bucket(now_rows[bgk["outw"][0]], {"ok": True}) == "wait")
        ok("--wait-due does not settle on a bg child", not _settled(now_rows[bgk["outw"][0]]))
        BG_TASKS = saved_bg_tasks
        ok("finished: a new request posted to the child's role (reuse) → open", st["reuse"] == "open")
        ok("finished: the child asked the person and no answer → owner", st["owner"] == "owner")
        ok("finished: only a question of judgment left → judge (the parent's turn, rule 9)", st["judge"] == "judge")
        ok("finished: only the app's 'Try again' after the parent's message → due", st["retry"] == "due")
        ok("finished: the person spoke and the child answered → answered (kept, owner's call)", st["said"] == "answered")
        ok("finished: claimed on another machine → no-board", st["far"] == "no-board")
        ok("finished: wrap ran after the accept and the child stopped → wrapped", st["wrapd"] == "wrapped")
        ok("finished: a detached child (chore conductor) is not counted", dl not in rows)
        ok("finished: the child's previous turn ended just after the parent's wrap request → wrapping, not wrapped",
           rows.get(rl, {}).get("state") == "wrapping")
        ok("finished --as-of before the accept → open", {r["local"]: r["state"] for r in finished(
            bp_l, [board], as_of="2026-01-02T01:05:00")}.get(cases["due"][0]) == "open")
        r_rel = rows.get(cases["rel"][0], {})
        ok("finished: the child let go of its next request (released under the task 'workflow') → due, not open",
           st["rel"] == "due" and r_rel.get("released") and "手放し" in render_finished([r_rel])
           and r_rel.get("settled_at", "").startswith("2026-01-02T01:30") and r_rel.get("accepted_at", "").startswith("2026-01-02T01:10"))
        ok("finished --as-of before the child let go → open", {r["local"]: r["state"] for r in finished(
            bp_l, [board], as_of="2026-01-02T01:20:00")}.get(cases["rel"][0]) == "open")
        r_ro = rows.get(cases["relonly"][0], {})
        ok("finished: released without any accept → due, timed from the release",
           st["relonly"] == "due" and r_ro.get("settled_at", "").startswith("2026-01-02T00:40") and r_ro.get("hours") is not None)
        ok("finished: released, then claimed again by the child → open", st["reclaim"] == "open")
        r_wd = rows.get(cases["wd"][0], {})
        ok("finished: every request withdrawn by the requester → due, timed from the withdrawal, not a receipt",
           st["wd"] == "due" and r_wd.get("settled_at", "").startswith("2026-01-02T00:45") and r_wd.get("accepted_at") == ""
           and "取り下げ " in render_finished([r_wd]) and "受け取り " not in render_finished([r_wd]).split("—")[0])
        ok("finished: one request withdrawn, the next one to the child's role still open → open, only the open one named",
           st["wdopen"] == "open" and len(rows[cases["wdopen"][0]]["open"]) == 1)
        ok("finished: another worker claimed it after the child's lease ran out → due (the child let go)",
           st["taken"] == "due" and rows.get(cases["taken"][0], {}).get("settled_at", "").startswith("2026-01-02T00:25"))
        line_due = _accept_line(rows[cases["due"][0]], "")
        ok("accept line: a wait outside the child's window → note, release and fold; only work that can start now keeps it",
           "手放させて畳む" in line_due and "今すぐ始められる次の依頼だけ" in line_due
           and line_due.index("手放させて畳む") < line_due.index("今すぐ始められる次の依頼だけ"))
        stop_in = {"hook_event_name": "Stop", "session_id": bp_c}
        out = hook_stop(stop_in, [board], "R", "block")
        d = json.loads(out) if out else {}
        why = d.get("reason", "")
        fold_part = why.split("話している間")[0]
        ok("hook-stop: due + wrapped children → block naming them in the 'fold' part, not the owner-waiting one",
           d.get("decision") == "block" and cases["due"][0] in fold_part and cases["wrapd"][0] in fold_part
           and cases["retry"][0] in fold_part and cases["owner"][0] not in fold_part)
        ok("hook-stop: the owner-waiting child → 'keep, tell the person, start --wait-due'",
           why.index(cases["owner"][0]) > why.index("本人を待っている子") and "--wait-due " + cases["owner"][0] in why)
        ok("hook-stop: open / other-machine children are not named",
           all(cases[k][0] not in why for k in ("open", "reuse", "far")))
        ok("hook-stop: the answered child (idle > 30 min) is raised as 'ask the person', not as 'fold'",
           cases["said"][0] in d.get("reason", "") and "本人に 1 行で聞く" in d.get("reason", "")
           and d["reason"].index(cases["said"][0]) > d["reason"].index("話している間"))
        ok("hook-stop: a child still wrapping is not named", rl not in d.get("reason", ""))
        ok("hook-stop: the judge child → 'answer it (rule 9)', not the --wait-due watch",
           cases["judge"][0] in why and why.index(cases["judge"][0]) > why.index("判断の問いを残している子")
           and "--wait-due " + cases["judge"][0] not in why)
        ok("hook-stop: the second Stop for the same children → silent", hook_stop(stop_in, [board], "R", "block") == "")
        # the measured order: the net stops at the accept, the requester posts the next request to the child's role and
        # the child claims it (open = silent), then the child lets it go → the net stops again for the same accept
        event("request", RL["relb2"], "2026-01-02T01:40:00", task="parent", sid=bp_c,
              assignee={"agent": "claude", "session_id": "role-proj-relb"})
        event("claim", RL["relb2"], "2026-01-02T01:41:00", task="c2000005 (opus)", sid="role-proj-relb")
        ok("hook-stop: the next request to the child's role, claimed by it → open, the Stop stays silent",
           hook_stop(stop_in, [board], "R", "block") == "")
        event("release", RL["relb2"], "2026-01-02T01:50:00", task="workflow", sid="role-proj-relb")
        out_r = hook_stop(stop_in, [board], "R", "block")
        why_r = json.loads(out_r).get("reason", "") if out_r else ""
        ok("hook-stop: after the child let go of that request → stops again (the same accept), naming only that child",
           cases["relb"][0] in why_r and "手放し" in why_r and all(cases[k][0] not in why_r for k in ("due", "wrapd", "rel")))
        os.remove(_state_file(bp_l))
        ok("hook-stop: observe mode → silent (and logged)", hook_stop(stop_in, [board], "R", "observe") == ""
           and os.path.exists(os.path.join(td, "state", "observe.jsonl")))
        ok("hook-stop: off → silent", hook_stop(stop_in, [board], "R", "off") == "")
        acc = {"tool_name": "Bash", "session_id": bp_c, "tool_input": {"command":
               f"python3 ~/Claude/ai-collaboration/board/board.py accept --root /x --request {R['due']} --reply-to y"}}
        ok("hook-accept: accepting own child's request → the rule-10 line with --wait", "--wait " + cases["due"][0] in hook_accept(acc, [board], "R"))
        acc["tool_input"]["command"] = f"python3 board.py accept --request {R['owner']}"
        RAW_ROOTS[:] = [board]
        line = hook_accept(acc, [board], "")
        ok("hook-accept: the child waits on the person → 'keep, tell the person' + the --wait-due watch with the board root",
           "残し" in line and "--wait-due " + cases["owner"][0] in line and f"--board-root '{board}'" in line)
        ok("wait-due: a child due now → returns at once", wait_due([cases["due"][0]], [board], 0.001, 0) == 0)
        ok("wait-due: a child left with only a question of judgment → returns at once (the parent's turn)",
           wait_due([cases["judge"][0]], [board], 0.001, 0) == 0)
        ok("wait-due: a child still waiting on the person → times out", wait_due([cases["owner"][0]], [board], 0.0001, 0) == 3)
        ok("wait-due: one child due, one waiting → ends at once (the rest re-watched)",
           wait_due([cases["owner"][0], cases["due"][0]], [board], 0.0001, 0) == 0)
        acc["tool_input"]["command"] = f"python3 board.py accept --request {R['open']}"
        ok("hook-accept: a request still open (accept failed) → silent", hook_accept(acc, [board], "") == "")
        acc["tool_input"]["command"] = f"python3 board.py note --request {R['due']}"
        ok("hook-accept: not an accept → silent", hook_accept(acc, [board], "") == "")
        acc["session_id"] = parent_c
        acc["tool_input"]["command"] = f"python3 board.py accept --request {R['due']}"
        ok("hook-accept: someone else's child → silent", hook_accept(acc, [board], "") == "")
        acc["session_id"] = bp_c
        ok("hook-accept: --extra text rides on the 'fold' line", "聞かない" in hook_accept(acc, [board], "", "畳む前に聞かない"))
        # a research-dialogue submission kept outside the project repo → the 'copy into the project's record' line
        ws = os.path.join(td, "ws")
        os.makedirs(os.path.join(ws, "proj"))
        subprocess.run(["git", "init", "-q", os.path.join(ws, "proj")], capture_output=True)
        with open(os.path.join(ws, "proj", "SESSION.md"), "w", encoding="utf-8") as fh:
            fh.write("- 📌 停止点: 2 節\n")
        genv = dict(os.environ, GIT_AUTHOR_DATE="2026-01-01T00:00:00Z", GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
        subprocess.run(["git", "-C", os.path.join(ws, "proj"), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "add", "SESSION.md"], capture_output=True, env=genv)
        subprocess.run(["git", "-C", os.path.join(ws, "proj"), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "commit", "-q", "-m", "s"], capture_output=True, env=genv)
        rd = "20260102T020000Z-claude-d1a10"
        event("request", rd, "2026-01-02T02:00:00", task="parent", sid=bp_c, project={"key": "proj"},
              assignee={"agent": "codex", "session_id": "role-proj-dialogue"})
        event("submit", rd, "2026-01-02T03:00:00", sid="role-proj-dialogue", deliverables=["prefs/plans/x-dialogue.md"])
        event("accept", rd, "2026-01-02T03:10:00", sid="role-proj-reviewer")
        os.environ["CHILD_WRAP_WORKSPACE"] = ws
        acc["tool_input"]["command"] = f"python3 board.py accept --request {rd}"
        dl = hook_accept(acc, [board], "")
        ok("hook-accept: a dialogue submission outside the project → the 'copy into proj/SESSION.md' line",
           "研究の対話係の提出" in dl and "proj/SESSION.md" in dl and "dialogue-record: skip" in dl)
        event("note", rd, "2026-01-02T03:20:00", sid=bp_c, summary="dialogue-record: skip 停止点は前のまま正しい")
        ok("hook-accept: a 'dialogue-record: skip <reason>' note → silent", "研究の対話係の提出" not in hook_accept(acc, [board], ""))
        del os.environ["CHILD_WRAP_WORKSPACE"]
        ANSWERED_GRACE_MIN = DEFAULT_ANSWERED_GRACE_MIN
        ok("grace 10 (the default): answered 10.5 minutes ago → due",
           {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T01:10:30")}[cases["said"][0]]["state"] == "due")
        # the cases below test the 'answered' state itself, so they keep a grace longer than the accept's distance
        ANSWERED_GRACE_MIN = 30
        st30 = {r["local"]: r for r in finished(bp_l, [board])}
        ok("grace 30: the person spoke, the child answered long ago → due", st30[cases["said"][0]]["state"] == "due")
        early = {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T01:10:30")}[cases["said"][0]]
        ok("grace 30: answered 10 minutes ago → still answered", early["state"] == "answered")
        ok("grace 30: the accept line for a recent answer → --wait-due, not 'ask'",
           "--wait-due" in _accept_line(early, "") and "本人に 1 行で聞く" not in _accept_line(early, ""))
        ok("grace 30: wait-due does not settle on a recent answer", not _settled(early))
        # the person worked in the child's window; the parent then sent more instructions and accepted (measured shape)
        Rw = "20260102T000000Z-claude-0000a1"
        wl, wc = kid("c100000b", [u("2026-01-02T00:00:00Z", "依頼", origin={"kind": "human"}), reply("2026-01-02T00:20:00Z"),
                                  stop("2026-01-02T00:20:01Z"), u("2026-01-02T00:55:00Z", "ここも同じ形に直して", origin={"kind": "human"}),
                                  reply("2026-01-02T00:57:00Z"), stop("2026-01-02T00:57:01Z"),
                                  peer_uds("2026-01-02T00:58:00Z", "差し戻し: 1 文足して再提出を", bp_l), reply("2026-01-02T01:05:00Z"),
                                  stop("2026-01-02T01:05:01Z")])
        event("claim", Rw, "2026-01-02T00:01:00", task="c100000b (opus)", sid="role-proj-work")
        event("accept", Rw, "2026-01-02T01:10:00", task="x", sid="x")
        w_at = {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T01:12:00")}[wl]
        ok("grace 30: the person spoke in the child's window, the parent's later messages do not end it → answered, not due",
           w_at["state"] == "answered" and not _settled(w_at))
        ok("grace 30: an hour after the child answered → due",
           {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T02:00:00")}[wl]["state"] == "due")
        ANSWERED_GRACE_MIN = DEFAULT_ANSWERED_GRACE_MIN
        ok("grace 10 (the default): the same child 15 minutes after it answered → due",
           {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T01:12:00")}[wl]["state"] == "due")
        ANSWERED_GRACE_MIN = 30
        # the parent asked the child to wrap and called it off soon after; the child stopped the run
        Rc = "20260102T000000Z-claude-0000a2"
        cl, cc = kid("c100000c", base + [peer("2026-01-02T01:20:05Z", "wrap skill を起動してください", bp_l),
                                         skill_wrap("2026-01-02T01:20:30Z"),
                                         peer("2026-01-02T01:21:30Z", "wrap の依頼は取り消します。 wrap を止めてください", bp_l),
                                         reply("2026-01-02T01:22:00Z"), stop("2026-01-02T01:22:05Z")])
        event("claim", Rc, "2026-01-02T00:01:00", task="c100000c (opus)", sid="role-proj-calledoff")
        event("accept", Rc, "2026-01-02T01:10:00", task="x", sid="x")
        transcript(bp_c, [{"type": "assistant", "timestamp": "2026-01-02T01:20:00Z", "message": {"content": [
            {"type": "tool_use", "id": "m", "name": "SendMessage", "input": {"to": cl, "message": "wrap skill を起動してください"}}]}},
            {"type": "assistant", "timestamp": "2026-01-02T01:21:00Z", "message": {"content": [
                {"type": "tool_use", "id": "m2", "name": "SendMessage",
                 "input": {"to": cl, "message": "wrap の依頼は取り消します。 wrap を止めてください"}}]}}])
        c_st = {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T01:30:00")}[cl]["state"]
        ok("a wrap the parent called off: its run and its stop do not count → due again, not wrapped", c_st == "due")
        ok("a wrap the parent called off: check_child does not count the run", any(
            x == WRAP_MISSING for x in check_child(cl, as_of="2026-01-02T01:30:00")["reasons"]))
        ok("a wrap the parent called off: --wait has no request to count from", last_parent_wrap(cl) == "")
        # the parent asked for one more piece of work after the child's wrap: that wrap does not cover it (R6)
        edit = lambda ts: {"type": "assistant", "timestamp": ts, "message": {"content": [  # noqa: E731
            {"type": "tool_use", "id": "e", "name": "Edit", "input": {"file_path": "/x"}}]}}
        ml, mc = kid("c100000d", base + [peer("2026-01-02T01:20:05Z", WRAP_ASK_TEXT, bp_l), skill_wrap("2026-01-02T01:20:30Z"),
                                         edit("2026-01-02T01:20:50Z"), reply("2026-01-02T01:21:00Z"), stop("2026-01-02T01:21:05Z"),
                                         peer("2026-01-02T01:25:00Z", "もう 1 件: 表の見出しも直して", bp_l),
                                         edit("2026-01-02T01:25:30Z"), reply("2026-01-02T01:26:00Z"), stop("2026-01-02T01:26:05Z")])
        r_more = check_child(ml, as_of="2026-01-02T01:30:00")
        ok("a write after the wrap's turn ended → wrap missing (the later work is not wrapped)", any(
            x.startswith(WRAP_MISSING) and "turn が終わった後" in x for x in r_more["reasons"]))
        ok("writes inside the wrap's own turn → no wrap reason", not any(
            x.startswith(WRAP_MISSING) for x in check_child(ml, as_of="2026-01-02T01:22:00")["reasons"]))
        ok("git_write_files: named after --, a push alone, not named", (
            git_write_files("cd /r && git add a.md && git commit -q -F - -- a.md SESSION.md <<'E'"), git_write_files("git push -q 2>&1 | tail -1"),
            git_write_files("git commit -am x"), git_write_files("git commit -m 'y\n\nz -- not a file' -- b.py && git push"),
            git_write_files("git add d/c.txt && git commit -q -F /tmp/m; git push"), git_write_files("git commit -m y -- $F"))
           == (["a.md", "SESSION.md"], [], None, ["b.py"], ["d/c.txt"], None))
        put = lambda ts, *f: {"type": "assistant", "timestamp": ts, "message": {"content": [  # noqa: E731
            {"type": "tool_use", "id": "p" + x, "name": "Edit", "input": {"file_path": x}} for x in f] + [
            {"type": "tool_use", "id": "g" + ts, "name": "Bash", "input": {
                "command": "cd /r && git commit -m x -- " + " ".join(os.path.basename(x) for x in f) + " && git push"}}]}}
        done = base + [peer("2026-01-02T01:20:05Z", WRAP_ASK_TEXT, bp_l), skill_wrap("2026-01-02T01:20:30Z"),
                       put("2026-01-02T01:20:50Z", "/r/report.md"), reply("2026-01-02T01:21:00Z"), stop("2026-01-02T01:21:05Z")]
        tail = [reply("2026-01-02T01:26:00Z"), stop("2026-01-02T01:26:05Z")]
        thanks = [peer("2026-01-02T01:25:00Z", "提出を受け取りました", bp_l)]
        for n, (label, more, missing) in enumerate((
                ("SESSION alone, after the parent's notice", thanks + [put("2026-01-02T01:25:30Z", "/r/SESSION.md")], False),
                ("the report the wrap's turn wrote, with nothing asked in between", [put("2026-01-02T01:25:30Z", "/r/report.md")], False),
                ("the same report after a message of the parent", thanks + [put("2026-01-02T01:25:30Z", "/r/report.md")], True),
                ("SESSION and another file", [put("2026-01-02T01:25:30Z", "/r/SESSION.md", "/r/new.py")], True))):
            xl, _x = kid(f"c10000a{n}", done + more + tail)
            got = check_child(xl, as_of="2026-01-02T01:40:00")
            ok(f"writes after the wrap: {label} → {'wrap missing' if missing else 'part of the closing, and named'}",
               any(x.startswith(WRAP_MISSING) for x in got["reasons"]) == missing and bool(got["added"]) == (not missing))
        al, ac = kid("c100000e", base + [peer("2026-01-02T01:20:05Z", WRAP_ASK_TEXT, bp_l), skill_wrap("2026-01-02T01:20:30Z"),
                                         edit("2026-01-02T01:20:50Z"), reply("2026-01-02T01:21:00Z"), stop("2026-01-02T01:21:05Z"),
                                         peer("2026-01-02T01:25:00Z", "提出を受け取りました。 ありがとうございました", bp_l),
                                         reply("2026-01-02T01:26:00Z"), stop("2026-01-02T01:26:05Z")])
        ok("the parent's notice after the wrap, the child wrote nothing after → no wrap reason (not a request)", not any(
            x.startswith(WRAP_MISSING) for x in check_child(al, as_of="2026-01-02T01:30:00")["reasons"]))
        Rl = "20260102T000000Z-claude-0000a3"
        event("claim", Rl, "2026-01-02T00:01:00", task="c100000d (opus)", sid="role-proj-latework")
        event("accept", Rl, "2026-01-02T01:10:00", task="x", sid="x")
        Ra = "20260102T000000Z-claude-0000a4"
        event("claim", Ra, "2026-01-02T00:01:00", task="c100000e (opus)", sid="role-proj-notice")
        event("accept", Ra, "2026-01-02T01:10:00", task="x", sid="x")
        st_late = {r["local"]: r for r in finished(bp_l, [board], as_of="2026-01-02T01:30:00")}
        ok("finished: wrap ran after the accept, then the child wrote after the wrap's turn → due (not wrapped), with the reason",
           st_late[ml]["state"] == "due" and any(x.startswith(WRAP_MISSING) for x in st_late[ml]["reasons"]))
        ok("finished: wrap ran, only the parent's notice after it → wrapped", st_late[al]["state"] == "wrapped")
        ok("wrap_hold (the archive guard's part) reads the same reason", wrap_hold(ml)["reason"].startswith(WRAP_MISSING)
           and wrap_hold(ml)["parent"] == bp_l)
        ok("render: only the missing wrap keeps the child → the next step (ask for the wrap) comes first, with the words",
           render([r_more]).splitlines()[1].strip().startswith("→ 次の一手 = 先に wrap skill を頼む") and WRAP_ASK_TEXT in render([r_more]))
        r_two = render([dict(r_more, reasons=r_more["reasons"] + ["本人がこの子の窓で話している途中"])])
        ok("render: another reason beside the missing wrap → the step says to ask for the wrap after it, and to list every reason"
           " when asking the person", r_two.splitlines()[1].strip().startswith("→ 次の一手 = 下の理由が片づいてから")
           and "理由を全部書く" in r_two and "先に wrap skill を頼む (本人に" not in r_two)
        os.remove(_state_file(bp_l))
        why30 = json.loads(hook_stop(stop_in, [board], "R", "block") or "{}").get("reason", "")
        ok("grace 30: the long-answered child is in the 'fold' part, no 'ask' part",
           cases["said"][0] in why30.split("本人を待っている子")[0] and "本人に 1 行で聞く" not in why30)
        # the model step before the wrap ask (a switch acts from the next turn = it has to come before the send)
        ok("parse_wrap_model: tier=model:effort, bad parts skipped",
           parse_wrap_model(" fable=claude-opus-5-5:xhigh, x, =y, sonnet=m ") == {"fable": ("claude-opus-5-5", "xhigh"), "sonnet": ("m", "")})
        fl, fc = "local_f1f1f1f1-0000-4000-8000-000000000000", "f1f1f1f1-cccc-4000-8000-000000000000"
        record(fl, fc, parent_l, model="claude-fable-5-2", effort="max")
        ol, oc = "local_f2f2f2f2-0000-4000-8000-000000000000", "f2f2f2f2-cccc-4000-8000-000000000000"
        record(ol, oc, parent_l, model="claude-opus-5-5", effort="xhigh")
        saved_wm = dict(WRAP_MODEL)
        WRAP_MODEL.clear()
        gen = model_step(fl)
        ok("model step, no rule: read the model (with the app's record) and switch if a rule names one",
           "session-model.py " + fl in gen and "claude-fable-5-2・max" in gen and "set_session_model" in gen)
        WRAP_MODEL.update(parse_wrap_model("fable=claude-opus-5-5:xhigh"))
        sw = model_step(fl)
        ok("model step, rule given, Fable child → the three moves with the rule's values, before the send",
           "set_session_model` (claude-opus-5-5)" in sw and "set_session_effort` (xhigh)" in sw
           and "session-model.py " + fl in sw and "送った後では" in sw)
        ok("model step, rule given, the child already on the rule's model and effort → nothing", model_step(ol) == "")
        record(ol, oc, parent_l, model="claude-opus-5-5", effort="max")
        ok("model step, rule given, an Opus child (its tier not in the rule) → nothing", model_step(ol) == "")
        ok("model step, rule given, the record unreadable → read it, with the rule's tiers named",
           "読めなかった" in model_step("local_99999999-0000-4000-8000-000000000000") and "fable → claude-opus-5-5・xhigh"
           in model_step("local_99999999-0000-4000-8000-000000000000"))
        acc = _accept_line({"state": "due", "local": fl, "title": "f"}, "R")
        ok("accept line (due): the switch comes before the SendMessage of the wrap words",
           "set_session_model" in acc and acc.index("set_session_model") < acc.index(WRAP_ASK_TEXT))
        acc_o = _accept_line({"state": "due", "local": ol, "title": "o"}, "R")
        ok("accept line (due), no switch needed → says so, then the SendMessage", "切り替え不要" in acc_o and "set_session_model" not in acc_o)
        rf = render([dict(r_more, local=fl)])
        ok("render: the missing wrap first → the switch before the SendMessage",
           rf.splitlines()[1].strip().startswith("→ 次の一手 = 先に wrap skill を頼む")
           and rf.index("set_session_model") < rf.index(WRAP_ASK_TEXT))
        # a tier word in the rule = the newest version of that tier on this machine (no version in the rule goes stale)
        _best = mv.best_model
        mv.best_model = lambda fam, files=None: ("claude-opus-6", "") if sm.tier(fam) == "opus" else ("", "none")
        WRAP_MODEL.clear()
        WRAP_MODEL.update(parse_wrap_model("fable=opus:xhigh"))
        sw6 = model_step(fl)
        ok("model step, tier word in the rule → set_session_model gets the newest listed id of that tier",
           "set_session_model` (claude-opus-6)" in sw6 and "set_session_effort` (xhigh)" in sw6)
        ok("wrap_target: a tier word with nothing listed stays the word; an id stays itself",
           wrap_target("fable") == "fable" and wrap_target("claude-opus-5-5") == "claude-opus-5-5")
        ok("already_on: the same tier at the target version or newer; not older, not another tier",
           already_on("claude-opus-6", "claude-opus-5-5") and already_on("claude-opus-5-5[1m]", "claude-opus-5-5")
           and not already_on("claude-opus-5", "claude-opus-5-5") and not already_on("claude-fable-5-2", "claude-opus-5-5")
           and already_on("claude-opus-5", "opus"))
        mv.best_model = _best
        WRAP_MODEL.clear()
        WRAP_MODEL.update(saved_wm)
        # ---- the requester's question to the person, tied to the child's request in the board's question ledger ----
        # (measured: the child was folded between a question and its answer a minute later, and a new window raised after
        # the answer read the earlier window's context again). The stub engine has the ledger engine's shape (ledger_path,
        # load, state, SETTLED, set from the start of the cases); the real one runs below when the sibling checkout is there.
        os.makedirs(os.path.join(board, ".local"), exist_ok=True)
        ledger = os.path.join(board, ".local", "asks.jsonl")
        qp_l, qp_c = "local_d0000000-0000-4000-8000-000000000000", "d0000000-aaaa-4000-8000-000000000000"
        record(qp_l, qp_c)
        transcript(qp_c, [])
        QR = {k: f"20260103T000000Z-claude-{0xd0 + i:06x}" for i, k in enumerate(
            ["asked", "defer", "relgo", "wrapq", "relay", "sent", "other", "hash", "wd"])}
        qk, qrecs = {}, []
        q_base = [u("2026-01-03T00:00:00Z", "依頼", origin={"kind": "human"}), reply("2026-01-03T01:00:00Z"),
                  stop("2026-01-03T01:00:01Z")]
        for i, k in enumerate(QR):
            n = f"d30000{i + 1:02x}"
            local, cli = f"local_{n}-0000-4000-8000-000000000000", f"{n}-cccc-4000-8000-000000000000"
            record(local, cli, qp_l)
            live(5000 + i, cli, local, "idle")
            rows_q = list(q_base)
            if k == "wrapq":  # the requester chose to fold after all: the wrap request and the child's wrap
                rows_q += [peer("2026-01-03T01:20:00Z", WRAP_ASK_TEXT, qp_l), skill_wrap("2026-01-03T01:20:30Z"),
                           reply("2026-01-03T01:21:00Z"), stop("2026-01-03T01:21:05Z")]
            if k == "sent":  # the requester sent the person's answer, the child applied and stopped
                rows_q += [peer("2026-01-03T01:22:00Z", "本人の答え「この候補で直す」、 依頼元の session = …", qp_l),
                           reply("2026-01-03T01:23:00Z"), stop("2026-01-03T01:23:05Z")]
            transcript(cli, rows_q)
            qk[k] = (local, cli)
            role = f"role-q-{k}"
            event("request", QR[k], "2026-01-03T00:00:00", task="parent", sid=qp_c, assignee={"agent": "claude", "session_id": role})
            event("claim", QR[k], "2026-01-03T00:01:00", task=f"{n} (opus)", sid=role)
            if k == "relgo":  # the child let go of it (the requester decided to fold)
                event("release", QR[k], "2026-01-03T01:12:00", task="workflow", sid=role)
            else:
                event("submit", QR[k], "2026-01-03T00:50:00", task=f"{n} (opus)", sid=role)
                event("accept", QR[k], "2026-01-03T01:10:00", task="d0000000 (opus)", sid="role-q-review")
            key = ("request:20260103T000000Z-claude-0000ff" if k == "other"
                   else f"request:{QR[k]}#2" if k == "hash" else f"request:{QR[k]}")
            qrecs.append({"type": "ask", "label": f"Q{i + 1}", "text": f"候補を当てますか ({k})", "keys": [key],
                          "created_at": "2026-01-03T01:15:00Z", "session": qp_c})
            if k == "defer":
                qrecs.append({"type": "answer", "labels": [f"Q{i + 1}"], "binding": "label", "defer": True,
                              "quote": "それは後で", "created_at": "2026-01-03T01:18:00Z", "session": qp_c})
            if k in ("relay", "sent"):
                qrecs.append({"type": "answer", "labels": [f"Q{i + 1}"], "binding": "confirmed", "quote": "この候補で直す",
                              "created_at": "2026-01-03T01:20:00Z", "session": qp_c})
            if k == "wd":
                qrecs.append({"type": "withdraw", "label": f"Q{i + 1}", "reason": "別の所で決まった",
                              "created_at": "2026-01-03T01:18:00Z", "session": qp_c})
        with open(ledger, "w", encoding="utf-8") as fh:
            for r in qrecs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        qs = {r["local"]: r for r in finished(qp_l, [board], as_of="2026-01-03T01:30:00")}
        qst = {k: qs.get(v[0], {}).get("state") for k, v in qk.items()}
        ok("asked: an open question to the person names the child's accepted request → asked (kept), with the question",
           qst["asked"] == "asked" and any("Q1" in x for x in qs[qk["asked"][0]]["reasons"]))
        ok("asked: the key's #2 form names the same request → asked", qst["hash"] == "asked")
        ok("asked control: a question on another request → due (the finished child is still the parent's to fold)",
           qst["other"] == "due")
        ok("asked control: the person put the question off (defer) → due", qst["defer"] == "due")
        ok("asked control: the question was withdrawn → due", qst["wd"] == "due")
        ok("asked control: the child let go of the request (the requester decided to fold) → due", qst["relgo"] == "due")
        ok("asked control: the wrap was asked and ran after the accept → wrapped, not asked", qst["wrapq"] == "wrapped")
        ok("relay: the person answered and nothing went to the child since → relay, with the person's words",
           qst["relay"] == "relay" and any("この候補で直す" in x for x in qs[qk["relay"][0]]["reasons"]))
        ok("relay control: the requester sent the answer, the child applied and stopped → due", qst["sent"] == "due")
        ok("asked control: before the question was asked → due",
           {r["local"]: r["state"] for r in finished(qp_l, [board], as_of="2026-01-03T01:14:00")}[qk["asked"][0]] == "due")
        late = {r["local"]: r["state"] for r in finished(qp_l, [board], as_of="2026-01-03T05:16:00")}
        ok("asked: past the hold (4 hours from the question) → due (an answer with no prospect)",
           ASKED_HOLD_H == DEFAULT_ASKED_HOLD_H and late[qk["asked"][0]] == "due")
        ok("asked: within the hold → still asked",
           {r["local"]: r["state"] for r in finished(qp_l, [board], as_of="2026-01-03T05:14:00")}[qk["asked"][0]] == "asked")
        a_line = _accept_line(qs[qk["asked"][0]], "R")
        ok("accept line (asked): keep it, send the person's words and own session id to it, no wrap",
           "畳まずに残す" in a_line and "SendMessage" in a_line and WRAP_ASK_TEXT not in a_line)
        r_line = _accept_line(qs[qk["relay"][0]], "R")
        ok("accept line (relay): send the answer now", "答えを送る番" in r_line and "この候補で直す" in r_line)
        d_line = _accept_line(qs[qk["other"][0]], "R")
        ok("accept line (due): a question the person will answer keeps the child (ledger key); fold only a wait with no"
           " prospect, after note and release",
           "畳まずに残す" in d_line and "--key request:" in d_line and "手放させて畳む" in d_line
           and d_line.index("畳まずに残す") < d_line.index("手放させて畳む") < d_line.index("今すぐ始められる次の依頼だけ"))
        ASKED_HOLD_H = None  # the Stop and --wait-due read the ledger as of now (the cases are dated 2026-01-03)
        q_in = {"hook_event_name": "Stop", "session_id": qp_c}
        qd = json.loads(hook_stop(q_in, [board], "R", "block") or "{}")
        qwhy = qd.get("reason", "")
        q_fold = qwhy.split("答えをまだ送っていない子")[0]
        ok("hook-stop: the asked children are not named (the question keeps them)",
           qd.get("decision") == "block" and qk["asked"][0] not in qwhy and qk["hash"][0] not in qwhy)
        ok("hook-stop: the finished children are still named in the fold part (control)",
           all(qk[k][0] in q_fold for k in ("other", "defer", "wd", "relgo", "sent", "wrapq")))
        ok("hook-stop: the relay child → 'send the answer', not the fold part",
           qk["relay"][0] in qwhy and qk["relay"][0] not in q_fold
           and "同じ窓で当てさせる" in qwhy.split("答えをまだ送っていない子")[-1])
        ok("hook-stop: the fold part says how a question to the person keeps a child", "--key request:" in q_fold)
        ok("wait-due: an asked child → returns at once (the answer comes to the parent's window)",
           wait_due([qk["asked"][0]], [board], 0.001, 0) == 0)
        os.environ["CHILD_WRAP_ASKS_ENGINE"] = os.path.join(td, "no-such-engine.py")
        _ASKS_ENGINE.clear()
        ok("fail-open: no ledger engine → the asked child reads as before (due)",
           {r["local"]: r["state"] for r in finished(qp_l, [board], as_of="2026-01-03T01:30:00")}[qk["asked"][0]] == "due")
        real = os.path.abspath(ASKS_ENGINE_DEFAULT)
        ASKED_HOLD_H = DEFAULT_ASKED_HOLD_H
        if os.path.isfile(real):
            os.environ["CHILD_WRAP_ASKS_ENGINE"] = real
            _ASKS_ENGINE.clear()
            rs = {r["local"]: r["state"] for r in finished(qp_l, [board], as_of="2026-01-03T01:30:00")}
            ok("real ledger engine: asked / deferred / relay / withdrawn read the same as the stub",
               rs[qk["asked"][0]] == "asked" and rs[qk["defer"][0]] == "due" and rs[qk["relay"][0]] == "relay"
               and rs[qk["wd"][0]] == "due")
        else:
            print("SKIP: the real ledger engine (sibling ai-collaboration checkout) is absent; the stub cases cover the predicate")
        if saved_engine is None:
            os.environ.pop("CHILD_WRAP_ASKS_ENGINE", None)
        else:
            os.environ["CHILD_WRAP_ASKS_ENGINE"] = saved_engine
        if saved_ledger_env is not None:
            os.environ["BOARD_ASKS_LEDGER"] = saved_ledger_env
        _ASKS_ENGINE.clear()
        for v, want in (("none", None), ("", 4.0), ("2", 2.0), ("x", 4.0)):
            os.environ["CHILD_WRAP_ASKED_HOLD_H"] = v
            ok(f"env hold {v!r} → {want}", _hold_from_env() == want)
        os.environ.pop("CHILD_WRAP_ASKED_HOLD_H", None)
        ANSWERED_GRACE_MIN = None
        for v, want in (("none", None), ("", 10.0), ("30", 30.0), ("45", 45.0), ("x", 10.0)):
            os.environ["CHILD_WRAP_ANSWERED_GRACE_MIN"] = v
            ok(f"env grace {v!r} → {want}", _grace_from_env() == want)
        os.environ.pop("CHILD_WRAP_ANSWERED_GRACE_MIN", None)
        # --- the tool fixes of 2026-11 (each with the real form that must still keep the child) ---
        ANSWERED_GRACE_MIN = None
        ok("wrap_kind: 「worker には wrap を頼みます」 told to another session is not a request to the recipient",
           wrap_kind("worker には wrap を頼みます。") != "request" and wrap_kind("検収係の窓にも wrap を頼みます") != "request")
        ok("wrap_kind: 「あなたには」「最後には」 + wrap, and the ask text, are still requests",
           wrap_kind("あなたには wrap をお願いします") == "request" and wrap_kind("最後には wrap をお願いします") == "request"
           and wrap_kind(WRAP_ASK_TEXT) == "request")
        fx_p_l, fx_p_c = "local_9a000000-0000-4000-8000-000000000000", "9a000000-aaaa-4000-8000-000000000000"
        record(fx_p_l, fx_p_c)
        transcript(fx_p_c, [])

        def fx_kid(n8: str, rows: list[dict], num: int, parent_local: str = fx_p_l) -> str:
            local, cli = f"local_{n8}-0000-4000-8000-000000000000", f"{n8}-cccc-4000-8000-000000000000"
            record(local, cli, parent_local)
            live(num, cli, local, "idle")
            transcript(cli, rows)
            return local

        def bash(ts: str, cmd: str) -> dict:
            return {"type": "assistant", "timestamp": ts, "message": {"content": [
                {"type": "tool_use", "id": "b" + ts[-6:-1], "name": "Bash", "input": {"command": cmd}}]}}

        def said(ts: str, text: str) -> dict:
            return {"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "text", "text": text}]}}

        brief = [u("2026-01-05T00:00:00Z", "依頼", origin={"kind": "human"}), reply("2026-01-05T00:05:00Z"),
                 stop("2026-01-05T00:05:01Z")]
        # closing by hand: the report tools ran after the wrap request, the skill did not
        hand = fx_kid("9a000068", brief + [peer("2026-01-05T00:10:00Z", WRAP_ASK_TEXT, fx_p_l),
                                           bash("2026-01-05T00:11:00Z", "python3 ~/Claude/claude-config/scripts/session-reply-knowledge-report.py --check x"),
                                           reply("2026-01-05T00:12:00Z"), stop("2026-01-05T00:12:01Z")], 901)
        hr = check_child(hand)["reasons"]
        ok("no wrap skill but the closing tools ran → told apart (skill なしで締めの道具だけ), still kept",
           any(x.startswith(WRAP_MISSING) and "skill なしで締めの道具だけ回した" in x for x in hr))
        ok("no wrap and no closing tools → the plain reason (control)",
           WRAP_MISSING in check_child(ids("nowrap")[0])["reasons"])
        # reading the tool's source is not running it (measured: sed on the file was reported as closing by hand)
        read_only = fx_kid("9a00006a", brief + [peer("2026-01-05T00:10:00Z", WRAP_ASK_TEXT, fx_p_l),
                                                bash("2026-01-05T00:11:00Z", "sed -n 390,412p claude-config/scripts/session-reply-knowledge-report.py"),
                                                reply("2026-01-05T00:12:00Z"), stop("2026-01-05T00:12:01Z")], 977)
        rr = check_child(read_only)["reasons"]
        ok("reading a closing tool's source (sed) is not a run → the plain reason, not 'closing tools only'",
           WRAP_MISSING in rr and not any("締めの道具だけ回した" in x for x in rr))
        # a window whose rule names the closing model starts the wrap skill, asks to have its model switched and stops: that
        # start is not a wrap (measured: such windows read as 「畳んでよい」). After the switch the closing counts as before
        sw_p, sw_pc = "local_9b000000-0000-4000-8000-000000000000", "9b000000-aaaa-4000-8000-000000000000"
        record(sw_p, sw_pc)
        transcript(sw_pc, [])

        def by(ts: str, model: str, text: str, *tools) -> dict:
            return {"type": "assistant", "timestamp": ts, "message": {"model": f"claude-{model}-0", "content": [
                {"type": "tool_use", "id": f"t{ts[-6:-1]}{n}", "name": name, "input": inp} for n, (name, inp) in enumerate(tools)]
                + ([{"type": "text", "text": text}] if text else [])}}

        def told(ts: str, text: str) -> dict:
            return dict(peer(ts, text, sw_p), isMeta=True, origin={"kind": "peer", "body": text})

        def body(ts: str) -> dict:
            return {"type": "user", "isMeta": True, "timestamp": ts, "message": {"content": [
                {"type": "text", "text": "Base directory for this skill: /h/.claude/skills/wrap\n\n# wrap"}]}}
        sweep = ("Bash", {"command": "python3 ~/w/scripts/session-scripts-report.py 9b00"})
        put = ("Edit", {"file_path": "/x"})
        waited = brief + [told("2026-01-05T00:20:00Z", WRAP_ASK_TEXT), by("2026-01-05T00:20:10Z", "fable", "", ("Skill", {"skill": "wrap"})),
                          body("2026-01-05T00:20:11Z"),
                          by("2026-01-05T00:20:30Z", "fable", "", ("SendMessage", {
                              "to": sw_p, "message": "この窓は Fable のまま = Opus に切り替えてから wrap を頼み直してください"})),
                          by("2026-01-05T00:20:40Z", "fable", "締めはまだ始めていません。"), stop("2026-01-05T00:20:41Z")]
        go = [told("2026-01-05T00:25:00Z", "Opus に切り替えました。 wrap を続けてください")]
        by_tools = [by("2026-01-05T00:25:10Z", "opus", "", sweep), by("2026-01-05T00:25:20Z", "opus", "", put),
                    by("2026-01-05T00:25:30Z", "opus", "締めました。"), stop("2026-01-05T00:25:31Z")]
        again = [by("2026-01-05T00:25:10Z", "opus", "", ("Skill", {"skill": "wrap"})), body("2026-01-05T00:25:11Z"),
                 by("2026-01-05T00:25:20Z", "opus", "", put), by("2026-01-05T00:25:30Z", "opus", "締めました。"), stop("2026-01-05T00:25:31Z")]
        late = [told("2026-01-05T00:30:00Z", "もう 1 件: 見出しも直して"), by("2026-01-05T00:30:10Z", "opus", "", put),
                by("2026-01-05T00:30:20Z", "opus", "直しました。"), stop("2026-01-05T00:30:21Z")]
        off_ = [told("2026-01-05T00:22:00Z", "wrap の依頼は取り消します。 このまま使います"), by("2026-01-05T00:22:10Z", "fable", "了解"),
                stop("2026-01-05T00:22:11Z")]
        plain = brief + [told("2026-01-05T00:20:00Z", WRAP_ASK_TEXT), by("2026-01-05T00:20:10Z", "opus", "", ("Skill", {"skill": "wrap"})),
                         body("2026-01-05T00:20:11Z"), by("2026-01-05T00:20:20Z", "opus", "", put),
                         by("2026-01-05T00:20:30Z", "opus", "締めました。"), stop("2026-01-05T00:20:31Z")]
        bare = brief + [told("2026-01-05T00:20:00Z", WRAP_ASK_TEXT), by("2026-01-05T00:20:10Z", "opus", "", ("Skill", {"skill": "wrap"})),
                        body("2026-01-05T00:20:11Z"), by("2026-01-05T00:20:12Z", "opus", "締めました。"), stop("2026-01-05T00:20:13Z")]
        shapes = {"bare": bare, "waits": waited, "tools": waited + go + by_tools, "skill": waited + go + again, "late": waited + go + by_tools + late,
                  "off": waited + off_, "plain": plain}
        sw_l = {}
        for n, (name, rows) in enumerate(shapes.items()):
            sw_l[name] = fx_kid(f"9b0000{n + 1:02d}", rows, 951 + n, sw_p)
            rid = f"20260105T000000Z-claude-0009b{n}"
            event("claim", rid, "2026-01-05T00:01:00", task=f"9b0000{n + 1:02d} (opus)", sid=f"role-proj-switch{n}")
            event("accept", rid, "2026-01-05T00:15:00", task="x", sid="x")
        at = "2026-01-05T00:40:00"
        why = {k: [x for x in check_child(v, as_of=at)["reasons"] if x.startswith(WRAP_MISSING)] for k, v in sw_l.items()}
        ok("stopped to have the model switched → the wrap is missing, and the reason says the closing has not begun",
           len(why["waits"]) == 1 and "切り替えを頼んで止まったまま" in why["waits"][0] and not check_child(sw_l["waits"], as_of=at)["ok"])
        ok("closed after the switch, by the closing tools or by starting the skill again → no wrap reason", (why["tools"], why["skill"]) == ([], []))
        ok("closed on the right model from the start → no wrap reason, as before", why["plain"] == [])
        ok("the skill was started and nothing followed (an API refusal, or a reply that only says it closed) → missing, with its own reason",
           len(why["bare"]) == 1 and "締めの道具も書き込みも無いまま" in why["bare"][0] and "切り替え" not in why["bare"][0]
           and "締めの道具も書き込みも無いまま" in wrap_hold(sw_l["bare"])["reason"])
        ok("closed after the switch, then wrote again → missing for the later work", len(why["late"]) == 1 and "turn が終わった後" in why["late"][0])
        ok("the parent called the wrap off while the child waited → the plain reason, not the wait", why["off"] == [WRAP_MISSING])
        ok("the same children right after the wait → each is missing its wrap", all(
            any("切り替えを頼んで止まったまま" in x for x in check_child(sw_l[k], as_of="2026-01-05T00:21:00")["reasons"]) for k in ("waits", "tools", "skill")))
        ok("wrap_hold (the archive guard's part): the waiting child is held, the closed one is not",
           "切り替えを頼んで止まったまま" in wrap_hold(sw_l["waits"])["reason"] and wrap_hold(sw_l["tools"])["reason"] == "")
        st_sw = {r["local"]: r for r in finished(sw_p, [board], as_of=at)}
        ok("finished: the waiting child is due with the reason (not wrapped); the closed ones are wrapped",
           [st_sw[sw_l[k]]["state"] for k in ("waits", "bare", "tools", "skill", "plain")] == ["due", "due", "wrapped", "wrapped", "wrapped"]
           and any("切り替えを頼んで止まったまま" in x for x in st_sw[sw_l["waits"]]["reasons"]))
        ok("render: the waiting child's next step is to ask for the wrap",
           "先に wrap skill を頼む" in render([check_child(sw_l["waits"], as_of=at)]))
        runs = [_srk.sweep_tool(c) for c in (
            "cd /w && python3 scripts/session-scripts-report.py 1234abcd", "./scripts/session-claims-report.py 1234abcd",
            "timeout 60 python3 -I ~/x/subagent-reports.py 1 --max-chars 0", "grep -n x scripts/session-claims-report.py",
            "python3 - <<'EOF'\nprint('session-claims-report.py')\nEOF")]
        ok("sweep_tool: python / head-of-command runs count, reading and a heredoc that names the file do not",
           [bool(m) for m in runs] == [True, True, True, False, False] and runs[0] == "session-scripts-report.py")
        # the person's 「閉じて」 in the parent's window after the talk in the child's window
        p69_l, p69_c = "local_9a690000-0000-4000-8000-000000000000", "9a690000-aaaa-4000-8000-000000000000"
        record(p69_l, p69_c)
        talk = fx_kid("9a000069", brief + [u("2026-01-05T00:20:00Z", "これ直して", origin={"kind": "human"}),
                                           reply("2026-01-05T00:25:00Z"), stop("2026-01-05T00:25:01Z"),
                                           peer("2026-01-05T00:40:00Z", WRAP_ASK_TEXT, p69_l), skill_wrap("2026-01-05T00:41:00Z"),
                                           reply("2026-01-05T00:42:00Z"), stop("2026-01-05T00:42:01Z")], 902, p69_l)
        transcript(p69_c, [u("2026-01-05T00:30:00Z", "まだ閉じないで", origin={"kind": "human"})])
        ok("the person talked in the child's window, no fold word after it in the parent's → kept as talking (control)",
           any("話している途中" in x for x in check_child(talk)["reasons"]))
        transcript(p69_c, [u("2026-01-05T00:30:00Z", "子をぜんぶwrapさせてから閉じて。", origin={"kind": "human"})])
        r69 = check_child(talk)
        ok("the person said 「…閉じて。」 in the parent's window after it → not talking, foldable",
           not any("話している途中" in x for x in r69["reasons"]) and r69["ok"] and r69["close_consent"])
        transcript(p69_c, [u("2026-01-05T00:15:00Z", "子をぜんぶwrapさせてから閉じて。", origin={"kind": "human"})])
        ok("a fold word before the person's last word in the child's window does not count",
           any("話している途中" in x for x in check_child(talk)["reasons"]))
        # the child's last reply says it goes on
        goes = fx_kid("9a0000c6", brief + [peer("2026-01-05T00:10:00Z", WRAP_ASK_TEXT, fx_p_l), skill_wrap("2026-01-05T00:11:00Z"),
                                           said("2026-01-05T00:12:00Z", "掲示板への宣言が同期待ちで止まっています。 終わったら続きを書きます。"),
                                           stop("2026-01-05T00:12:01Z")], 903)
        ok("the child's last reply goes on (「…終わったら続きを書きます」) → kept",
           any("続きをする形" in x for x in check_child(goes)["reasons"]))
        done = fx_kid("9a0000c7", brief + [peer("2026-01-05T00:10:00Z", WRAP_ASK_TEXT, fx_p_l), skill_wrap("2026-01-05T00:11:00Z"),
                                           said("2026-01-05T00:12:00Z", "提出しました。 依頼元の検収を待っています。"),
                                           stop("2026-01-05T00:12:01Z")], 904)
        ok("a finished child's 「検収を待っています」 is not the going-on form → foldable", check_child(done)["ok"])
        # the child still declares a path on the board
        tb = os.path.join(td, "touch-board")
        os.makedirs(os.path.join(tb, "events", "proj", "th"))
        saved_inst = os.environ.get("CHILD_WRAP_INSTANCE")
        os.environ["CHILD_WRAP_INSTANCE"] = "claude@fixture"
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())

        def touch_note(name: str, touches: list[str], at: str) -> None:
            with open(os.path.join(tb, "events", "proj", "th", f"{stamp}-{name}.json"), "w", encoding="utf-8") as fh:
                json.dump({"kind": "note", "created_at": at, "touches": touches, "project": {"key": "proj"}, "thread_id": "th",
                           "actor": {"agent": "claude", "instance": "claude@fixture", "task": "9a0000c7 (opus)",
                                     "session_id": "role-proj-x"}}, fh)
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        touch_note("a", ["proj-repo/notes.md"], now_iso)
        CHECK_ROOTS[:] = [tb]
        ok("the child still declares a file on the board (touch) → kept",
           any("touch" in x and "proj-repo/notes.md" in x for x in check_child(done)["reasons"]))
        touch_note("b", [NONE_TOUCH], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 1)))
        ok("... after a (none) touch note the child holds nothing → foldable", check_child(done)["ok"])
        # the plain check by hand and the hooks read the same roots from one place (the config)
        import contextlib
        import io
        touch_note("c", ["proj-repo/notes.md"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 2)))
        cfg = os.path.join(td, CONFIG_NAME)
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump({"board_roots": [tb]}, fh)
        saved_cfg = {k: os.environ.pop(k, None) for k in ("CHILD_WRAP_CONFIG", "CHILD_WRAP_BOARD_ROOTS")}

        def run_main(args: list[str]) -> tuple[list[dict], str]:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main(args)
            return json.loads(buf.getvalue()), _roots_args()

        os.environ["CHILD_WRAP_CONFIG"] = cfg
        ok("config_roots reads board_roots from the config", config_roots() == [tb])
        by_hand, hand_args = run_main([done, "--json"])
        by_hook, hook_args = run_main([done, "--board-root", tb, "--json"])
        ok("by hand (no --board-root) and as the hook (--board-root) the same child gets the same reasons, touch included",
           by_hand[0]["reasons"] == by_hook[0]["reasons"] and by_hand[0]["ok"] == by_hook[0]["ok"]
           and any("touch" in x and "proj-repo/notes.md" in x for x in by_hand[0]["reasons"]))
        ok("the suggested commands carry no copy of the roots when they came from the config, and the given ones otherwise",
           hand_args == "" and tb.replace(os.path.expanduser("~"), "~", 1) in hook_args)
        os.environ["CHILD_WRAP_CONFIG"] = os.path.join(td, "no-such-config.json")
        none_cfg, _ = run_main([done, "--json"])
        ok("without the config the plain check does not read touches (the miss the config closes)",
           not any("touch" in x for x in none_cfg[0]["reasons"]) and config_roots() == [])
        os.environ.pop("CHILD_WRAP_CONFIG", None)
        for k, v in saved_cfg.items():
            if v is not None:
                os.environ[k] = v
        RAW_ROOTS[:], ROOTS_FROM_CONFIG[:] = [], []
        CHECK_ROOTS[:] = []
        if saved_inst is None:
            os.environ.pop("CHILD_WRAP_INSTANCE", None)
        else:
            os.environ["CHILD_WRAP_INSTANCE"] = saved_inst
        # unpushed commits whose change is upstream anyway (patch-id / file content)
        g = os.path.join(td, "g")
        os.makedirs(g)
        genv = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@" + "example.invalid", "GIT_COMMITTER_EMAIL": "t@" + "example.invalid"}
        saved_genv = {k: os.environ.get(k) for k in genv}
        os.environ.update(genv)
        try:
            def gx(repo: str, *a: str) -> str:
                r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True)
                assert r.returncode == 0, (a, r.stderr)
                return r.stdout.strip()
            rem = os.path.join(td, "rem.git")
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", rem], check=True)
            ra, rb = os.path.join(g, "a"), os.path.join(td, "b")
            for p in (ra, rb):
                subprocess.run(["git", "clone", "-q", rem, p], check=True, capture_output=True)
            for f, body in (("x.txt", "one\n"), ("y.txt", "base\n"), ("z.txt", "base\n")):
                with open(os.path.join(rb, f), "w") as fh:
                    fh.write(body)
            gx(rb, "add", "-A")
            gx(rb, "commit", "-q", "-m", "base")
            gx(rb, "push", "-q", "origin", "main")
            gx(ra, "pull", "-q", "origin", "main")
            kc = "9a0000ab-cccc-4000-8000-000000000000"
            trailer = f"\n\nAgent-Session: claude:{kc}"

            def change(repo: str, f: str, body: str, msg: str) -> str:
                with open(os.path.join(repo, f), "w") as fh:
                    fh.write(body)
                gx(repo, "commit", "-q", "-am", msg)
                return gx(repo, "rev-parse", "--short", "HEAD")
            same = change(ra, "x.txt", "one\ntwo shared line\n", "x" + trailer)
            own = change(ra, "y.txt", "base\nonly here line\n", "y" + trailer)
            cont = change(ra, "z.txt", "base\ncontent line moved\n", "z" + trailer)
            change(rb, "x.txt", "one\ntwo shared line\n", "x upstream")
            change(rb, "z.txt", "base\ncontent line moved\none more upstream line\n", "z upstream")
            gx(rb, "push", "-q", "origin", "main")
            gx(ra, "fetch", "-q", "origin")
            os.environ["CHILD_WRAP_REPOS_GLOB"] = os.path.join(g, "*", ".git")
            cm = {x["sha"]: x for x in child_commits(kc, "2026-01-01T00:00:00")}
            ok("an unpushed copy with the same patch upstream → landed by patch-id",
               not cm[same]["pushed"] and cm[same]["landed"] == "patch-id")
            ok("an unpushed commit whose file upstream holds its added lines (and one more) → landed by content",
               cm[cont]["landed"] == "content")
            ok("a commit whose change is nowhere upstream → not landed (still 'push されていない')",
               not cm[own]["pushed"] and cm[own]["landed"] == "")
            fx_kid("9a0000ab", brief, 905)
            rr = check_child("local_9a0000ab-0000-4000-8000-000000000000")["reasons"]
            ok("the check names only the commit whose change is not upstream",
               any(x.startswith("push されていない commit") and own in x and same not in x and cont not in x for x in rr))
        finally:
            os.environ["CHILD_WRAP_REPOS_GLOB"] = os.path.join(td, "none", "*", ".git")
            for k, v in saved_genv.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        # a sealed blind judge window: folded without a wrap once its sandbox is collected and unchanged
        sbt_mod = _sandbox_tool()
        if sbt_mod is None:
            print("SKIP: the review sandbox tool (sibling ai-collaboration checkout) is absent; the judge window cases need it")
        else:
            import contextlib
            import io
            sroot = os.path.join(td, "sbx")
            os.environ["CHILD_WRAP_SANDBOX_ROOT"] = sroot
            spec_f = os.path.join(td, "judge-spec.md")
            with open(spec_f, "w", encoding="utf-8") as fh:
                fh.write("# spec\n")
            with contextlib.redirect_stdout(io.StringIO()):
                sbx = str(sbt_mod.create(sbt_mod.Path(sroot), "j1", sbt_mod.Path(spec_f), []))
            jrows = [dict(r, cwd=sbx) for r in brief + [reply("2026-01-05T00:30:00Z"), stop("2026-01-05T00:30:01Z")]]
            judge = fx_kid("9a0000d1", jrows, 906)
            with open(os.path.join(sbx, "results.md"), "w", encoding="utf-8") as fh:
                fh.write("# results\n")
            rj = check_child(judge)
            ok("a judge window not collected yet → kept for the collection, no wrap asked",
               any("盲検の判定の窓" in x and "回収されていない" in x for x in rj["reasons"])
               and not any(x.startswith(WRAP_MISSING) for x in rj["reasons"]) and not wrap_first(rj))
            with contextlib.redirect_stdout(io.StringIO()):
                sbt_mod.collect(sbt_mod.Path(sroot), "j1", sbt_mod.Path(os.path.join(td, "judge-dest")))
            rj = check_child(judge)
            ok("collected and unchanged → foldable without a wrap", rj["ok"] and rj["judge"]["state"] == "collected")
            ok("the archive guard's part says the same (no reason)", wrap_hold(judge)["reason"] == "")
            with open(os.path.join(sbx, "results.md"), "a", encoding="utf-8") as fh:
                fh.write("one more line\n")
            ok("written to after the collection → kept again",
               any("回収の後に変わった" in x for x in check_child(judge)["reasons"]))
            ok("an ordinary child (cwd outside the sandbox root) is not a judge window",
               judge_window({"cwd": td}) is None and check_child(hand)["judge"] is None)
            jline = _accept_line({"state": "due", "judge_sandbox": "j1", "title": "t", "local": judge}, "R")
            ok("the accept line for a judge window: collect and archive, no wrap request",
               "wrap は頼まない" in jline and WRAP_ASK_TEXT not in jline and "collect j1" in jline)
            os.environ.pop("CHILD_WRAP_SANDBOX_ROOT", None)
        # 書いた file の未 commit (uncommitted_writes): 書いた行が HEAD に無い・作った file が未追跡 = 残す。
        # 書いた行が全部 HEAD に在る (残りは別の窓の差分) = 数えない。 持ち主と期日の記録 (keep) = 数えない
        wrepo = os.path.join(td, "wrepo")
        os.makedirs(wrepo)
        genv = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        for args in (["init", "-q"],):
            subprocess.run(["git", "-C", wrepo, *args], check=True, env=genv)
        for name in ("tool.py", "shared.md"):
            with open(os.path.join(wrepo, name), "w", encoding="utf-8") as fh:
                fh.write("base line of the file\n")
        subprocess.run(["git", "-C", wrepo, "add", "-A"], check=True, env=genv)
        subprocess.run(["git", "-C", wrepo, "commit", "-qm", "base"], check=True, env=genv)
        with open(os.path.join(wrepo, "tool.py"), "a", encoding="utf-8") as fh:
            fh.write("candidate line written by the window\n")
        with open(os.path.join(wrepo, "new_note.md"), "w", encoding="utf-8") as fh:
            fh.write("a new file the window created\n")
        with open(os.path.join(wrepo, "shared.md"), "a", encoding="utf-8") as fh:
            fh.write("the window's own committed line\n")
        subprocess.run(["git", "-C", wrepo, "commit", "-qm", "own line", "--", "shared.md"], check=True, env=genv)
        with open(os.path.join(wrepo, "shared.md"), "a", encoding="utf-8") as fh:
            fh.write("another window's uncommitted line\n")
        wev = {"written": {os.path.join(wrepo, "tool.py"): ["candidate line written by the window"],
                           os.path.join(wrepo, "new_note.md"): ["a new file the window created"],
                           os.path.join(wrepo, "shared.md"): ["the window's own committed line"]}}
        saved_led = os.environ.get("STALE_WORKTREE_LEDGER")
        os.environ["STALE_WORKTREE_LEDGER"] = os.path.join(td, "stale-ledger.json")
        try:
            left = uncommitted_writes(wev)
            ok("書いた行が HEAD に無い file と、 作った未追跡の file を数える",
               sorted(left) == ["wrepo/new_note.md", "wrepo/tool.py"])
            ok("foil: 書いた行が全部 HEAD に在る file は、 別の窓の差分が残っていても数えない", "wrepo/shared.md" not in left)
            sw_spec = _ilu.spec_from_file_location("stale_worktree_for_wrap_selftest", Path(__file__).with_name("stale-worktree-changes.py"))
            sw = _ilu.module_from_spec(sw_spec)
            sw_spec.loader.exec_module(sw)  # type: ignore[union-attr]
            sw.record(sw.load_config(), "keep", wrepo, "tool.py", until=time.strftime("%Y-%m-%d"), reason="selftest")
            ok("持ち主と期日の記録 (keep) がある file は数えない", uncommitted_writes(wev) == ["wrepo/new_note.md"])
            sw.record(sw.load_config(), "revert-ok", wrepo, "new_note.md", ref="0123abcd")
            ok("foil: 「戻してよい」 の記録だけでは数え続ける", uncommitted_writes(wev) == ["wrepo/new_note.md"])
            ok("この理由だけなら wrap を頼む側 (wrap_first) に入る",
               wrap_first({"reasons": [WRAP_MISSING + " x", f"子が{UNCOMMITTED_WRITES}: wrepo/new_note.md"]}))
        finally:
            if saved_led is None:
                os.environ.pop("STALE_WORKTREE_LEDGER", None)
            else:
                os.environ["STALE_WORKTREE_LEDGER"] = saved_led
        for k in ("CLAUDE_SESSIONS_DIR", "CLAUDE_PROJECTS_DIR", "CLAUDE_DESKTOP_SESSIONS_DIR", "CHILD_WRAP_REPOS_GLOB",
                  "CHILD_WRAP_INSTANCE", "CHILD_FINISHED_STATE_DIR"):
            os.environ.pop(k, None)
    # --stalled / --wait-stalled: which windows are watched (the detector itself = lib/stalled_windows.py --selftest)
    me, kid, new = "aaaaaaaa-0000", "bbbbbbbb-0000", "cccccccc-0000"
    kids = [{"local": "local_kid", "cli": kid, "title": "子", "archived": False, "detached": False},
            {"local": "local_old", "cli": "old", "title": "畳んだ子", "archived": True, "detached": False},
            {"local": "local_free", "cli": "free", "title": "独立した子", "archived": False, "detached": True}]
    g, saved_env = globals(), {k: os.environ.get(k) for k in ("CLAUDE_CODE_SESSION_ID", "STALLED_WINDOWS_STATE_DIR")}
    saved_fn = (ds.find, sm.transcript_path, sm.live_sessions, g["children_of"], g["STALL_LIST_S"])
    with tempfile.TemporaryDirectory() as td:
        def dead(cli: str, age: float) -> None:
            with open(os.path.join(td, cli + ".jsonl"), "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "assistant", "timestamp": _iso(time.time() - age) + "Z", "isApiErrorMessage": True,
                                     "error": "server_error", "message": {"content": [{"type": "text", "text": "API Error: (ENOTFOUND)"}]}}))
        os.environ.update(CLAUDE_CODE_SESSION_ID=me, STALLED_WINDOWS_STATE_DIR=os.path.join(td, "state"))
        ds.find = lambda t: {"local_id": "local_me", "cli_id": me, "title": "親"} if t in (me, "local_me") else None
        sm.transcript_path = lambda cli, cwd=None: os.path.join(td, cli + ".jsonl")
        sm.live_sessions = lambda: [{"sessionId": kid, "status": "idle", "host": "local_kid", "name": "", "address": ""}]
        g["children_of"] = lambda local: list(kids)
        try:
            for cli in (me, kid, "old", "free"):
                dead(cli, 600)
            got = stw.stalled(with_status(stall_windows(me)))
            ok("--stalled: 自分の窓と、 畳んでも切り離してもいない子だけを見る", [r["cli"] for r in got] == [me, kid])
            ok("--stalled: 自分の窓の行に印が付く", [r["me"] for r in got] == [True, False])
            ok("--stalled: app の記録の無い窓 (terminal) は、 自分だけを見る", [r["cli"] for r in stall_windows("terminal-1")] == ["terminal-1"])
            sm.live_sessions = lambda: [{"sessionId": kid, "status": "busy", "host": "local_kid", "name": "", "address": ""}]
            ok("foil --stalled: 子が turn の途中なら数えない", [r["cli"] for r in stw.stalled(with_status(stall_windows(me)))] == [me])
            for cli in (me, kid):
                os.remove(os.path.join(td, cli + ".jsonl"))
            # --all: the child holds a board request and says nothing (a real board folder, the real readers)
            sm.live_sessions = lambda: [{"sessionId": kid, "status": "idle", "host": "local_kid", "name": "", "address": ""}]
            with open(os.path.join(td, kid + ".jsonl"), "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "assistant", "timestamp": _iso(time.time() - 1800) + "Z",
                                     "message": {"content": [{"type": "text", "text": "待ちます"}]}}))
            broot, host, t_req = os.path.join(td, "board"), instance_name(), time.time() - 7200
            rq, rq2 = (time.strftime(f"%Y%m%dT%H%M0{n}Z-claude-", time.gmtime(t_req)) + x * 6 for n, x in ((1, "a"), (2, "b")))

            def post(kind: str, rid: str, who: str, n: int, text: str = "") -> None:
                d = os.path.join(broot, "events", "p", "t")
                os.makedirs(d, exist_ok=True)
                eid = rid if kind == "request" else rid[:-6] + f"{n:06x}"
                with open(os.path.join(d, eid + ".json"), "w", encoding="utf-8") as fh:
                    json.dump({"schema_version": 2, "kind": kind, "event_id": eid, "request_id": rid, "summary": text,
                               "created_at": _iso(t_req + n) + "Z", "thread_id": "t", "assignee": {"session_id": "role-x"},
                               "actor": {"agent": "claude", "session_id": "role-x" if who == kid else who,
                                         "task": who[:8] + " (opus)", "instance": host}}, fh)
            post("request", rq, me, 1)
            post("claim", rq, kid, 2)
            saved_g = {k: g[k] for k in ("tied_asks", "parent_sends", "BG_TASKS")}
            g["BG_TASKS"] = lambda cli: []
            try:
                txt = show_waiting(me, [broot])
                ok("--all: 依頼を持ったまま止まった子に、 だれの番かと 1 手を付ける", "子 30 分" in txt and "指揮役" in txt and rq in txt)
                with open(os.path.join(td, "state", "observe.jsonl"), encoding="utf-8") as fh:
                    ok("--all: 出した行を、 後で当たりを数える記録に残す", rq in fh.read())
                ask = {"request": rq, "status": "answered", "answered_at": _iso(time.time() - 600) + "Z"}
                g["tied_asks"], g["parent_sends"] = lambda ledgers, rids, as_of="": [ask], lambda path, child, as_of="": []
                ok("--all: 本人が答えたのに送っていない → 送る番", "届いていない" in show_waiting(me, [broot]))
                g["parent_sends"] = lambda path, child, as_of="": [_iso(time.time() - 60) + "Z"]
                ok("foil --all: 送った後は、 送れと言わない", "届いていない" not in show_waiting(me, [broot]))
                g["tied_asks"] = saved_g["tied_asks"]
                post("note", rq, me, 3, "work-moved-to: " + rq2)
                post("request", rq2, me, 4)
                post("accept", rq2, me, 5)
                txt = show_waiting(me, [broot])
                ok("--all: 仕事を移した先が受け取られた → 依頼元の番", "依頼元" in txt and rq2 in txt)
                g["BG_TASKS"] = lambda cli: 1 / 0
                ok("--all: 照合が落ちたら、 「なし」 でなく落ちたと言う", "落ちた" in show_waiting(me, [broot]))
                ok("--all: 掲示板の場所が無ければ、 見ていないと言う", "見ていない" in show_waiting(me, []))
            finally:
                g.update(saved_g)
            os.remove(os.path.join(td, kid + ".jsonl"))
            g["STALL_LIST_S"], waits = 0, []

            def later(_s: float) -> None:  # a child started after the watch began loses its connection
                waits.append(1)
                if len(waits) == 1:
                    kids.append({"local": "local_new", "cli": new, "title": "後の子", "archived": False, "detached": False})
                    dead(new, 600)
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = wait_stalled(me, 5, probe=lambda: True, sleep=later)
            ok("--wait-stalled: 見張りの後に起こした子も拾い、 送る相手と続ける 1 行を出す",
               rc == 0 and "local_new" in buf.getvalue() and "--wait-stalled" in buf.getvalue())
            buf, saved_run, stw.running = io.StringIO(), stw.running, lambda owner: 4242 if owner == me else 0
            with contextlib.redirect_stdout(buf):
                rc = wait_stalled("local_me", 5, probe=lambda: True, sleep=later)
            stw.running = saved_run
            call = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "SendMessage", "input": {"to": "local_kid"}}]}}
            with open(os.path.join(td, "sends.jsonl"), "w", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(call, timestamp="2030-01-01T00:00:00Z")) + "\n" + json.dumps(dict(call, type="api-request")) + "\n")
            ok("parent_sends: 同じ呼び出しが時刻の無い行でもう 1 度書かれていても、 送った時刻を失わない",
               parent_sends(os.path.join(td, "sends.jsonl"), {"local": "local_kid", "cli": kid}) == ["2030-01-01T00:00:00Z"])
            ok("--wait-stalled: 1 つの窓に 2 本目は始めない", rc == 0 and "4242" in buf.getvalue() and "📶" not in buf.getvalue())
        finally:
            ds.find, sm.transcript_path, sm.live_sessions, g["children_of"], g["STALL_LIST_S"] = saved_fn
            for k, v in saved_env.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    ok("--wait-stalled は背景の見張りと数える (閉じる前に止めてよい)",
       sbt.is_watch("bash", "python3 ~/x/child-wrap-check.py --wait-stalled"))
    ANSWERED_GRACE_MIN, BG_TASKS, ASKED_HOLD_H = saved_grace, saved_bg, saved_hold
    print("selftest:", "PASS" if not fails else f"{len(fails)} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
