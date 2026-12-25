<!-- doc-meta
when: session の終わりに、 その session (と委ねた agent・子 session・別 session) で得た知見・手順・使い捨ての script を正本へ上げ、 正本と参照・SESSION・TODO を整えて commit するとき (= 締めの sweep・仕上げ) + 締めの sweep を個人層の skill や定型の指示にするとき
category: harness-core
summary: 締めの sweep (仕上げ) の手順の正本 — 集める (会話記録・委ねた先の 5 つの口) → 層を決める (1 件を分けて置く・2 回目は仕組みに・公開層の境界) → 並列の締めと分担 → 正本と参照 → SESSION・TODO → commit → 横断と報告 (「残り」 に入れる前に会話で決まっていないかを確かめる)。 誰でも使える `/wrap` = skills/wrap (この doc を順に読ませる)、 個人層の同名の skill はそれを正本として指し、 道具の path と本人の決めごとだけを持つ (#personal-skill)。 窓を閉じるつもりの締めは `/wrap-close` = skills/wrap-close (子を締める → 自分を締める → 残りが無いのを道具で確かめて閉じる口を出す、 #wrap-close)。 層1 に置くものは claude-config に PR で出す (#upstream-pr)
-->
# 締めの sweep (仕上げ) — 知見を正本へ上げて整える手順

session の終わりに「全ての知見・手順・script をなるべく上の層に上げ、 session・正本・参照を整える」 作業の手順の正本。
各段の規則の本文はそれぞれの正本にあり、 ここは順番と入口だけを持つ (= 規則を複製しない)。
skill としての入口 = 誰でも使える `/wrap` ([`../skills/wrap/SKILL.md`](../skills/wrap/SKILL.md))、 締めてから窓を閉じる `/wrap-close` ([#wrap-close](#wrap-close))、 個人の値の持ち方 = [#personal-skill](#personal-skill)。 層1 に置くものの出し方 = [#upstream-pr](#upstream-pr)。

以下の `<id8>` = その session の id の先頭 8 文字 (Claude Code の記録 file 名の uuid)、 道具の path は本 repo からの相対。

## <a id="scope"></a>0. 範囲を決める

- 対象 = **この session で起きたこと** (変えた file、 user の訂正、 分かった壊れ方、 その場で書いた一回きりの command・script、
  研究の知見、 設計の考え方 = 返事にしか無いものを含む。 文脈圧縮より前の分も含む = 0.3) **+ この session から委ねた先で得られたもの** (0.5)。
  それ以外の session の作業・未着手の案件には手を出さない。
- 事故の 3 条件 (文脈圧縮の直後・session の終わり・同じ file への並列作業) は、 公開層に owner や第三者の事実・未公表の結果が漏れやすい条件 (実測)。
  当たるなら、 **公開層に上げる文のうち事実を含みうるもの**を絞り、 残りは plan か TODO に積んで次の session に回す。
  これは漏洩の対策であって作業量の上限ではない = 技術の仕組み (道具・hook・検査) や手順の一般形を作ることは、 この条件でも絞らない。
  同じ時間帯に走っている他の締めとは、 1.5 の宣言で書く file を分ける。
- <a id="model-switch-wait"></a>**締める model を規則が決めている窓は、 切り替わってから締めの段に入る** (session は自分の model を変えられない = [multi-session-coordination.md#wrap-model-before-ask](multi-session-coordination.md#wrap-model-before-ask)): 締めを頼まれたら最初に自分の model を読み、 違っていれば、 切り替えを頼む 1 文 (本人に model の menu で選んでもらう / 起こした窓に「この窓は <今の model> のまま = 切り替えてから wrap を頼み直して」 と送る) を書いて turn を終える。
  締めの照合 ([#reply-knowledge](#reply-knowledge)) を見る Stop hook は、 この待ちの turn を差し戻さず、 切り替わった後に締めが始まった turn で照合を求める = 本人が「切り替えた」 とだけ答えた turn でも、 `/wrap` を打ち直さずに効く。 待ちと読むのは、 頼む文が返事か締めの箱か起こした窓への message にあり、 締めの道具をまだ回さず、 「締めました」 とも書かず、 頼んだ後に書き進めてもいない turn (条件の正本 = [`scripts/session-reply-knowledge-report.py`](../scripts/session-reply-knowledge-report.py) の `_switch_wait`・`_closing_after_wait`)。
  子の締めを確かめる道具 ([`scripts/child-wrap-check.py`](../scripts/child-wrap-check.py)) は、 返事の言葉でなく、 skill を起動した後に締めの道具か書き込みが在るかで締めたと数える = 起動しただけで止まった窓 (切り替え待ち・API の拒否) は「wrap の記録が無い」 と出し、 後で締めの道具を回した窓は、 起動し直していなくても締めたと数える。
  実測: 切り替えを頼んで止まった turn を、 照合が無いとして差し戻していた。 待ちを覚えずに外すだけにすると、 `/wrap` の印の無い、 切り替わった後の締めで照合が黙って効かなくなる。
- <a id="dialogue-window-sweep"></a>**研究の対話係の窓で締めを頼まれたら、 締めは一覧を作って指揮所に渡すところまで** ([multi-session-coordination.md#research-dialogue-and-conductor](multi-session-coordination.md#research-dialogue-and-conductor) の対話係の窓 = 研究と作文だけをする窓): 0.3 の集め方で、 決まったこと・未決の論点・残したい知見と手順の一覧を作り、 1 から 4 の段 (正本・参照・SESSION・TODO への書き込み、 commit + push) は指揮所に渡す。 project が共同研究者と共有の repo なら、 一覧を 2 部に分ける = 「共有 repo に写すもの」 (研究者の論文についての発言と裁定・研究の停止点・未決の一覧) と「個人の層に残すもの」 (agent の未採用の案・評価・計算のメモで共有の承認の無いもの)。 前の部には写す先の SESSION と裁定の台帳を repo の path で名指す。 個人の層に残すものの共有範囲の札を一覧全体に付けない ([multi-session-coordination.md#dialogue-record-split](multi-session-coordination.md#dialogue-record-split))。 研究者の発言は研究に関わるものを全部逐語で並べ、 答えの中の表・対応・例文・一文の試みは要約せず file にして path を渡す (要約の表を一覧の代わりにしない。 実測: 対話係が手で十数項目にまとめた一覧では、 研究者の問いの逐語と答えの表・言い換えの対応・例文が 1〜2 行に縮み、 記録に残らなかった)。 渡す前に、 研究者の発言が記録に在るかを道具で照らす = `python3 scripts/session-reply-knowledge-report.py <id8> --owner-verbatim --check <処分の file>` (手で引くなら発言の全文で引く。 実測: 短い句で引き、 別の文に当たって「全部在る」 と書き、 抜けを 1 つ落とした)。 <a id="verbatim-list-as-evidence"></a>処分の file の根拠には、 発言を会話記録のままの文で並べた一覧の行を書く = `<一覧の file>:<行>`、 一覧を commit したなら `<一覧の file>:<行>@<commit>`。 一覧を 2 部に分けるなら、 この並びは個人の層に残す部に置く。 道具は、 改行を含む発言を行ごとに照らす (行の頭の引用の印・commit の差分の `+`・台帳の別の行に分けた答えが挟まっても、 どの行も記録に在れば通る)。 裁定の台帳の行を根拠にすると、 1 行に打って 2 つの問いに答えた発言と、 研究でない頼みの混じった発言は、 台帳が決定ごとに行を分けるので「逐語で無い」 と落ちる (実測)。 一覧は指揮所への 1 通にし、 長ければ共有のメモの置き場か作業用の一時 dir の 1 file にして path を渡す。 指揮所が一覧を正本に移し、 対話係の窓は指揮所が返した結果の path を提出に使う (実測: 対話係の窓が締めで規則の文書に追記して commit し、 分担の外れになった)。
- <a id="dialogue-list-intake"></a>**指揮所の側: 対話係の一覧を受けた締めは、 共有 repo に写すまでが締め**: 一覧の「共有 repo に写すもの」 の部を、 その project の SESSION の現在地と裁定の台帳に写してから閉じる (写す前に、 現在地の行を読む = 下の [#session-todo](#session-todo))。 研究者の発言は逐語で、 決まったか検討中かの状態と、 発言した人を主語にして書く。 一覧や依頼書に付いた共有範囲の札 (「研究者だけ」 など) は、 [#placement](#placement) の「研究の中身」 の行 (著者の判断は project の note に発言のまま) を上書きしない = 札が掛かるのは個人の層に残す部だけ。 一覧が 2 部に分かれていなければ、 自分で分けるか研究者に 1 問で聞く。 受け取る側 (指揮所・検収係) は、 処分の file を待たずに、 写した記録に無い発言を数える = `python3 scripts/owner-words-in-record.py --session <対話係の id> --record <写した記録> [--record …]` (会話記録の発言を全部引き、 無い文だけを出す。 渡す側の照合は上の [#dialogue-window-sweep](#dialogue-window-sweep) の `--owner-verbatim`)。 検収係の受け取りは引き継ぎの物の受け取りで、 project の記録に写したかは見ない = 写すのは指揮所の番 (実測: 検収係が引き継ぎ書を byte 一致で受け取って閉じ、 共有 repo の停止点は古いまま残った)。
- <a id="delegated-sweep"></a>**ある session の締めを別の worker に渡す** (元の session が止まった・context が大きい・別 vendor に任せる) ときは、 渡す先は自分で締めを回せる session にし (subagent に渡すと、 その締めで得た知見がまた依頼元の締めに積もる = [multi-session-coordination.md#self-closing-delegate](multi-session-coordination.md#self-closing-delegate))、 依頼の spec に 3 つ書く:
  (1) 対象の session の完全な id と記録の種類 (Claude Code か Codex)。 worker にとって上の「この session」 は対象の session で、 その種類の道具で読む = Claude の session なら 0.3・0.5 の道具を対象の id で回し、 0.95 の inventory (Codex の session 用) は使わない
  (2) 既に済んだ拾い出し (考え方・研究の中身の回収など) の結果の file。 それを入力にして拾い直させない
  (3) 触らせない file (提出前の原稿など) と、 保護された file のうち B に当たらない変更は本人に聞くこと ([#protected-files-need-ruling](#protected-files-need-ruling))。
  渡す先の model は締めに合うものにする (締めは確立した手順の運用 = [multi-session-coordination.md#model-fit-before-sending](multi-session-coordination.md#model-fit-before-sending) の表の下位の側。 個人層の規則が締めの model・effort を決めていれば、 その値で起こす = 掲示板の request の `--expect-model` / `--effort`。 子に頼む向きの同じ段 = [multi-session-coordination.md#wrap-model-before-ask](multi-session-coordination.md#wrap-model-before-ask))。
  元の session が掲示板の依頼の依頼元なら、 検収は依頼元か本人の番で、 締めを受けた worker は状態を記録するだけ (実測: この 3 つを書いた spec で、 別 vendor の worker が Claude Code の session の締めを最後まで回した)。
  <a id="delegate-spec-tool"></a>**依頼書の骨は道具で作る** = `python3 scripts/wrap-delegate-spec.py <対象の session の id8> [--quote '<本人の頼み (逐語)>'] [--out <file>]` が記録から 3 つ (対象の完全な id・記録の path と文脈圧縮の回数・0.3・0.5 の道具の行 / その session と、 その session が起こした子の commit と wrap の記録 / 触らせない file の欄) と、 依頼元が回す `--check` の 1 行と、 提出に書くこと (見た範囲 / 見ていない範囲) を埋める。 渡す側が記憶と自分の語で依頼書を書くと 3 つが抜け、 「移すもの」 が記憶からの一覧になる (実測: その依頼書で回した worker は会話記録を読まず、 引き継ぎに「見ていない: 会話記録」 と書いた)。 締めの頼みが wrap の語で来なかったとき (wrap の語を含まない普通の語の頼み) は skill が起動せず、 この節に届かなかった (実測) = 骨の道具は、 入口の hook (個人層の配線) から 1 行で指す。 <a id="read-a-stopped-window"></a>会話を頭から読む (止まった窓を継ぐ・上の道具が拾わない所を見る) ときは、 その場で抜き出しの script を書かずに `python3 scripts/transcript-text.py <id8> --out <一時 dir の file>` = 話した文だけを、 誰の文か (本人・別の窓・道具の知らせ・Claude) を付けて時刻順に出す。 この骨で渡した依頼を受け取ると、 受け取りの直後の照合 (`scripts/child-wrap-check.py --hook-accept` が呼ぶ `wrap-delegate-spec.py` の `accept_lines`) が依頼元の `--check` の 1 行を出し、 締めの Stop hook はその turn を締めの turn と数える (下の段落の 1 行が対象の id で通るまで 1 回差し戻す)。 同じ受け取りで、 提出・引き継ぎ (と、 その turn に読んだ file) の「見ていない・確かめていない」 の行を、 依頼書の本人の頼みの逐語と並べて出す (印の無い依頼の受け取りには出さない = 依頼の多くの提出が「見ていない」 を書くので、 どの受け取りにも出すと読まれなくなる。 中身の見えない依頼は依頼書の path を掲示板に持たないので、 worker は骨の 1 行目の印を引き継ぎの file に写す) = 照らす相手は依頼書の完了条件でなく本人の逐語 (実測: 中身の見えない依頼は完了条件の文を持てず、 「見ていない: 会話記録」 は完了条件と食い違わなかったが、 本人の頼みは session 全体の知見だった)。
  <a id="delegated-reply-knowledge-check"></a>[#reply-knowledge](#reply-knowledge) の処分の file は worker が書いて `--check` を通し、 依頼元も自分の締めの turn で同じ `--check` の 1 行を回す = 締めの turn を確かめる Stop hook は、 その session の会話記録の中の `--check` しか見ない (worker の窓で通しても依頼元の turn には数えない)。 worker は結果の file と提出に、 依頼元がそのまま回せる 1 行を書く (実測: worker が書いた処分の file を、 依頼元が自分の窓で回して通した)。
  worker は道具に `--delegated` を付けて回す = 最後の圧縮の後の、 問いでない依頼への返事も P として並ぶ (既定では出ない = 依頼元の context にはあるが、 worker の context には無い。 実測: 付ける前は worker が会話記録を手で抜き出して読んだ)。 依頼元に渡す 1 行にも同じく付ける。
  <a id="skip-needs-full-text"></a>**「記録しない」 を一覧の行 (返事の頭の 200 字) だけで決めない** — 状況の要約の返事 (見張りの結果・一覧の読み上げ・worker の報告の中継) は、 頭が状況の文でも後ろに期限・義務を持つことがある (実測: 頭が「見張りを回し終えた」 の返事を状況の中継と読んで「記録しない」 にし、 後ろの運ばれていない期限を検収で見つけられた)。 一覧の行は、 turn の一番長い返事の頭と返事の本数だけを出す = 返事が 2 本以上ある turn は、 短い方にだけ user への問い・約束が在ることがある (実測) ので、 `--show` (turn の返事の全部が出る) で読む。 「記録しない」 にする前に全文を読む。 件数が多くて全文を読まない候補は、 少なくとも全文 (`--json` の `text`) を期限の語 (期限・締切・までに・確認期限・重なり など) で引いて、 当たったものを読み、 運ぶ先 (TODO・inbox) を確かめる。 全文を読まずに処分した件数は、 報告の「見ていない」 に書く。
  依頼元の締めを別の窓 (検収係など) で照らすときは `--check <file> --summary` にする = 結果の行 (件数・✅⚠️❌ の数・終了値) だけが出て、 候補の文 (user の発言) と根拠の行は出ない (実測: 付けずに回すと、 その窓に処分の対象の user の発言の全文が出た)。
  処分の file は、 何を移したかを書く md の末尾に置かず、 独立の file (`.txt`) にして md から指す = 道具は `#` で始まらない行を全部処分として読み、 根拠は 1 語だけを取る (注記は `#` の後。 md の文の行は候補に無い id として並ぶ)。
  <a id="delegated-replies-are-claims"></a>締めを受けた worker にとって、 対象の session の返事は委ねた先の報告と同じく検証前の主張 ([#collect-from-delegates](#collect-from-delegates) の「報告は検証前の主張」) = 正本へ移す前に、 返事が指す code・台帳・頁で 1 回裏を取り、 食い違えば一次の側で書いて食い違いを添える (実測: 返事の図の説明の 1 点が code と違い、 別の 1 点は返事そのものが事実と逆で、 依頼元の検収で直った)。
  同じ session の 2 回目の締めで前の締めの処分の file を写すときは、 候補の番号でなく時刻と問いの文で突き合わせる = 道具が直ると番号は振り直される (実測: 1 回目の後の直しで前の範囲に候補が増え、 番号がずれた)。

## <a id="collect-from-transcript"></a>0.3 会話の全体から集める (文脈圧縮の前も)

文脈圧縮の後に手元にあるのは要約だけで、 圧縮より前の user の訂正・分かった壊れ方・打った command は要約から落ちていることがある。
会話記録 (transcript) は圧縮の後も全体が file に残っているので、 要約でなく記録から集める。 圧縮が起きていなければ、 user の発言と研究の中身は context にある。
**要約が自分で「未記録」「直していない」「保留」 と書いた項目は、 要約の文で済ませず、 1 件ずつ今の記録と照らす締めの入力にする** (下の「研究の中身」 の行の道具が S として並べる。 実測: 締めが拾ったのは要約の未記録の項目の一部で、 拾わなかった項目に返事にしか無い導出があった)。
**返事にしか無い知見 (研究の中身・考え方) も、 圧縮の有無に関わらず道具の一覧で回す** — 表に道具のある行と「会話を頭から読む」 行が並ぶと、 道具のある行だけを回して締め、 読む行が抜ける (実測: 道具の行を 1 本の command で全部回し、 返事を 1 件も引かないまま「足したものは無い」 と報告した)。
**その場で書いた script は、 圧縮の有無に関わらず下の道具で一覧を出す** — context から思い出すと file に残らない形 (heredoc で interpreter に流した code・`-c` の code) を数え落とす (実測: file の script だけを数え、 結果を記録の根拠に使った heredoc の code を落とした)。

<a id="sweep-in-one-run"></a>**道具のある段は、 締めの最初に 1 回でまとめて回す** = `python3 scripts/session-reply-knowledge-report.py <id8> --sweep` を Bash の `run_in_background` で打つ。 下の表の道具 5 つ (返事の知見・検算の主張・箱の問い・script・原典) と 0.5 の表の 2 つ (agent・Bash から起こした worker) を並べて回し、 段ごとに決めるものだけを短く出す (全文は道具が言う dir。 同じ窓の 2 回目からの締めでは、 前の締めの後に増えた分だけを並べる。 読めなかった段は 0 件と言わずに名指す)。 終わったら、 段ごとに 1 件ずつ決める。 道具の無い段 (発言を頭から読む・掲示板の口・置き場を決めて書く・一時置き場・link) は、 同じ出力の最後の行に並ぶ。 回していない段は、 返事の知見の照合 (`--check`) の結果の後にも 1 行で出る (実測: 照合だけを通した締めには Stop hook が何も言わず、 ほかの段を飛ばしたことが見えなかった)。
なぜ: 道具を 1 つずつ打つ形では、 機械が確かめる段だけが回る (実測: 窓を閉じる締めの多くで、 Stop hook が見る返事の知見と、 閉じる前の一覧だけを回し、 残りの段を 1 つも回さないまま「締めは済みました」 と本人に伝えた。 同じ種類の窓が、 `/wrap` で頼まれたときは段をほぼ全部回していた)。

| 集めるもの | 引き方 |
|---|---|
| user の発言 (訂正・決定・依頼) | `python3 scripts/search-agent-transcripts.py --session <id8> --role user --regex . --limit 0` (`--limit` の既定は 200 件 = 長い session では前の方だけが出る。 切ったときは最後に件数を知らせる。 圧縮の前も含めて時刻順に全部) |
| その場で書いた script (file に書いたもの + heredoc・`-c` で流したもの) | `python3 scripts/session-scripts-report.py <id8>` = 1 本ずつ、 commit 済み (✅) / repo の中で未 commit (🟡) / repo の外 (⚠️) / 流しただけで file に無い (⚠️) を出す。 ✅ でないものは 1 本ずつ、 1 の表の [#evidence-scripts](#evidence-scripts) の行で決める。 流した code を「保存済み (✅)」 と読むのは、 一番当たった file に code の行の大半が在るときだけ (🔸 = 決まり文句だけが同じ別の file かもしれない = 開いて見る) |
| 根拠の無い検算の主張と先送り (返事と記録に書いた文) | `python3 scripts/session-claims-report.py <id8>` = 「手で確かめて一致」「独立に再現」 のうち根拠の file を指さない行 (A) と、 「次に〜とき」「後で」 のうち carrier を指さない行 (B) と、 「足したものは無い」「すべて記録済み」 のうち下の照合を指さない行 (C)。 誤検出は出るので 1 行ずつ読み、 A は 1 の表の [#unbacked-checks](#unbacked-checks)、 B は 3 の [#deferrals](#deferrals) (<a id="deferral-wording-misses"></a>道具が見る語は「後で」「次に〜とき」 の類だけ = 「戻ったらお聞きします」「まとめてお聞きします」「束に入れて直させます」 の形は一覧に出ない。 実測: 運ばれていなかった問いと約束の多くがこの形だった。 この語でも返事を引く)、 C は下の「研究の中身」 の行の照合で決める |
| 答えの無い箱の問い (turn 終わりの箱で問い、 本人の答えが無いまま流れたもの) | `python3 scripts/session-open-questions-report.py <id8>` = 1 件ずつ読み、 まだ要る問いは TODO の `ask` に写す (箱の問いは次の自動の turn で画面から消える。 記録に残らないので誰も問い直さない。 実測) |
| <a id="open-ledger-asks"></a>問いの台帳に開いたままの問い (掲示板の台帳に立てた、 この窓の本人への問い) | `python3 <ai-collaboration の clone>/board/board_asks.py list --root <掲示板> --session <この session の完全な id> --open` = 上の行の道具には出ない (実測: 箱の問いは 0 件なのに、 台帳には何件も開いていた)。 1 件ずつ今の記録と照らし、 答えが出た・別の窓が済ませた問いは、 理由をつけて取り下げる (`withdraw --label <印> --reason …`)。 まだ要る問いは、 印を添えて TODO の `ask` に写す = 台帳は開いた問いを、 立てた窓にしか出さない (移す理由と実測 = [`multi-session-coordination.md#handover-moves-open-asks`](multi-session-coordination.md#handover-moves-open-asks)) |
| 取得して読んだ原典 (論文・資料の PDF。 一時 dir に落としたもの・取り込み口に置かれたものも) | `python3 scripts/session-fetched-docs-report.py <id8>` = arXiv の取得 (URL のある command、 URL を本文に持つ session の script の起動、 取得の道具 `ai-collaboration/scripts/fetch-literature.py` の引数と `--list` の一覧、 WebFetch の番号) と手元の PDF (Read・curl の書き先・WebFetch の保存先・メールの添付を保存した先・取り込み口・検査のための写しの元・PDF を読む道具 〔`fitz.open`・`pdftotext` など〕 に渡した path。 引用符の中の空白・括弧を含む path と、 空白を逃がした path も 1 つの path として読む) を 1 件ずつ、 repo に保存あり (✅) / repo の dropbox-refs を通る共有の置き場 (✅、 git の外と分かる印 = [`dropbox-refs.md`](dropbox-refs.md)) / 保存なし (⚠️) / もう無い (❌) で出す。 ✅ でないものは 1 の表の [#fetched-originals](#fetched-originals) の行で決める。 試験の材料の文字列 (python の文字列の中の command) も path として並ぶことがある = 1 件ずつ読む |
| 打った command・commit | `python3 scripts/search-agent-transcripts.py --session <id8> --tool-runs --regex '<語>'` (例 = `git commit`。 2 回以上打った command は 1 の表の「再利用できる script」 の候補) |
| agent の報告 | 0.5 の表の 1 行目 |
| <a id="reply-knowledge"></a>研究の中身 | `python3 scripts/session-reply-knowledge-report.py <id8>` = 読む範囲の一覧: 文脈圧縮の要約が「未決」 と書いた項目 (S)・user の問いとその turn の返事 (Q)・圧縮より前の、 問いでない依頼への返事 (R)。 ⏪ = 圧縮より前 (context に無い、 全文 = `--show <id>`)。 1 件ずつ読み、 返事に書いた計算結果・導出・読み・見積もり・否定的な結果・「確かめていない」 の一覧と、 agent の報告の検算済み・未検証の一覧を拾って記録する (返事にしか無いものは session が終わると消える)。 一覧の外の返事 (圧縮の後の、 問いでない依頼への返事) は context で読む (締めを渡された worker の context には無い = `--delegated` で P として並べる、 [#delegated-reply-knowledge-check](#delegated-reply-knowledge-check))。 <a id="worker-window-zero-candidates"></a>turn がどれも別 session の便で始まる窓 (掲示板の worker など) では、 `--delegated` を付けても候補は 0 件になる (実測。 道具は本人の発言だけを候補の頭にする) = 返事に何も無いという意味ではない。 その窓の締めでは、 自分の返事・送った便・掲示板に書いた文を全部読み、 記録と根拠の無い主張を 1 件ずつ決める (実測: 0 件と出た窓で、 根拠の code の無い主張が 2 つ見つかった)。 <a id="unlisted-replies"></a>本人の発言がある窓でも、 本人の最初の発言より前の返事 (別 session の便だけで進んだ分) と、 本人が `/` で始まる命令を打った後、 次の発言までの返事 (締めの途中の報告など) は候補に並ばず、 道具はその本数を言わない (実測: 両方に、 どこにも運ばれていない件が在った) = 会話記録の返事の本数を候補の返事の本数の合計と比べ、 差の分を会話記録から読む。 終わったら 1 件ずつの処分 (記録済み / 足した / 記録しない + 根拠の `path:行` か `<repo>@<commit>`、 記録しないなら理由) を file に書き、 `--check <file>` を通す。 照合は根拠の行を候補の隣に出す = 「直していない」 の項目に、 その話を扱わないと書いた行を根拠に挙げるような食い違いが見える (「記録済み」 の根拠の行が未決の書き方なら ⚠️ が付く = その項目を読み直す)。 `/wrap` の turn では Stop hook がこの照合の通過を確かめる (配線されている環境) |
| 考え方 (メタの知見) | 同じ一覧 (Q の返事に判断の理由・捨てた案が出やすい) と context を読み、 返事に書いた比較・判断の理由・捨てた案とその理由・壊れ方の推論 (なぜ起きたか) と、 user が述べた考え方・好みを拾う。 user の分は言葉のまま。 処分は上の行の file に一緒に書く |

- 拾った user の訂正は、 1 の表の「user の訂正」 の行どおり、 訂正された規則の文を記録にある user の言葉で言い直す。
- <a id="numbers-not-recorded"></a>**締めの道具の 🔢 の行は、 研究の中身の行の入力にする** — `session-scripts-report.py` と Codex の inventory が、 実行出力と記録を照合した候補。拾い方・探す記録・丸め・解釈の限界の正本 = [`scripts/lib/output_numbers.py`](../scripts/lib/output_numbers.py) 冒頭。
  1 件ずつ、 note に書く (数値を出した code も根拠として隣に置く) か、 書かない理由 (置き換えた後の値が記録にある、 形式の確かめだけ) を報告に書く。
  向きは `session-claims-report.py` の逆 (あちらは記録に書いた主張に根拠の code が無いもの、 こちらは code が出した数値が記録に無いもの) = 両方を回す。
  code が「保存済み (✅)」 でも、 その code が出した数値を記録に書いたとは限らない (実測: code は残したのに、 code が出した計算結果を note に書かずに締めた)。

## <a id="collect-from-delegates"></a>0.5 委ねた先から集める (agent・子 session・別 session への依頼)

委ねた先の報告は user に見えず、 委ねた側が拾わないとどこにも残らない。 subagent の口は、 子が自分で締めを回さない分がここに積もる = 成果物と知見が残る仕事は、 最初から自分で締められる session に渡す ([multi-session-coordination.md#self-closing-delegate](multi-session-coordination.md#self-closing-delegate))。 5 つの口を全部見る (委ねられた側として引き受けた依頼も含む)。

| 口 | 見る場所 |
|---|---|
| この session の agent (subagent、 前景も background も、 Workflow tool が起こした agent も = 記録は `subagents/workflows/<run>/`) | **context にあっても** `python3 scripts/subagent-reports.py <id8> --max-chars 0` で記録から引き直す (Workflow の agent は数百本になる = `--json` で書いた file の一覧を取り、 repo の外 〔一時 dir〕 に書いた検算の script・報告を記録の隣へ写す。 一時 dir から消えた分は `replay-session-scripts.py` が agent の記録からも戻す。 実測: 道具が Workflow の agent を数えず 0 件と出し、 記録が根拠に引く script が一時 dir にしか無かった)。 出るもの = 受け渡しの報告の全部 (再開した agent は再開のたびに 1 本 = 最後の 1 本だけ読むと前の回の発見が落ちる) と、 その agent が書いた file の一覧 (= 「二重に上げない」 の照合と上げ漏れの点検に使う)。 0 件 = agent を使っていない、 見た dir も出る |
| この session が共有の掲示板に出した依頼 (子 session・別 vendor の agent・動いている別 session) | 掲示板の道具 (engine = `ai-collaboration/board/board.py`、 契約 = `ai-collaboration/board/CONTRACT.md`) の `inbox --sync` の検収待ち・返事 → `show --request <id>` で提出物。 検収待ちは先に検収 (accept / revise) する |
| この session が worker として引き受けた依頼 | 同じ `inbox --sync` で、 引き受けた request を全部 `submit` したか (成果物の path + commit)。 出していなければ出し、 出せないなら理由を note に書く |
| Bash から起こした worker (headless の `claude -p` / `codex exec` と、 Codex アプリに出る起動の道具 `codex-app-launch.py start` / `continue` = 掲示板がこの道具で起こした Codex の worker も。 封じた sandbox の盲検 reviewer を含む) | `python3 scripts/headless-worker-reports.py <id8> --max-chars 0` で起動を記録から数え上げる (他の口には現れない)。 実行位置・注入記録・起動の出力の thread id を持つ候補と、 引用や未対応構文の文字列候補は別の件数 = 文字列候補は元の tool call を確認する。 起動の行を script の file (`run.sh` など) に書いて流した起動は、 起動に数えられず文字列候補に落ちるか、 出ない (実測) = 0.3 の script の一覧で起動の行を持つ script を探し、 その出力の file を読む。 出るもの = 起動ごとの作業 dir・model・effort、 記録の約束の根拠、 作業 dir の成果物 (HANDOFF・結果・教訓候補) の本文、 worker が書いた script の一覧、 worker 自身の会話記録の場所 (Codex アプリの起動は thread の rollout)。 起動の道具の起動文には記録の約束が自動では入らない = 起動文 file か sandbox の AGENTS.md に書いてあるかを見る。 sandbox なら一覧の「回収:」 の行 (sandbox の外の台帳から 未 / 済 / 済の後に増えた) で受領がまだかを確かめ、 未か増えたなら `ai-collaboration/scripts/make-review-sandbox.py collect` → `inspect-review-sandbox.py receipt`。 この session が起こしていない sandbox (本人がアプリで起こした回・別の session の回) は一覧に出ないので、 root の全体を `make-review-sandbox.py status` で見る。 走らせ直した回 (同じ dir に起動が 2 件以上、 `continue` を含む) は全部の回を見る。 worker の会話記録が分かれば、 file にならなかった code も見る: Claude なら `session-scripts-report.py <worker の id>` (harness の scratchpad に書いた file と、 heredoc・`-c` で流した code) と `replay-session-scripts.py <id> --out <受領の dir>/recovered/`、 Codex なら `codex-wrap-inventory.py <thread id> --section commands --max-chars 0` で `/tmp`・`$TMPDIR` への書き込みと流した code を探す。 結果に効いたものは受領の dir に file で置く (実測: reviewer が scratchpad に書いた code は後で disk から消え、 会話記録にだけ残った) |
| Bash から起こした背景の CLI session (`claude --bg`。 掲示板の起動の `--launch` も同じ) | 上の行と同じ道具が、 起動の出力の `backgrounded · <id>` から数え、 その窓の会話記録から最後の返事・書いた file・締め (wrap の skill の起動) の有無を出す (実測: 数えなかった版は、 何本も起こした session に 0 件と出した)。 掲示板の依頼なら 2 行目の口で提出を、 途中の返事まで要るなら `search-agent-transcripts.py --session <その id> --role any --regex .` を読む。 会話記録が見つからない窓 (別の機械・消えた記録) は、 起動の行だけが出る = 0 件と読まない |
| file や token で受け渡す子 (掲示板に出さない区分の依頼) | spec に書いた決まった path の成果物と、 受領の印 (受け取りの道具 = [`scripts/surface-spawn-results.py`](../scripts/surface-spawn-results.py)。 引数なし = 未受領の marker だけ、 受領した turn で `--consume <token>`。 marker の dir は個人層の shim か `CLAUDE_SPAWN_RESULTS_DIR` で渡す) |

拾ったものの扱い:

- **報告は検証前の主張** — 正本 (特に層1) に書く前に、 報告が指す commit・file・出力を 1 回見て裏を取る。 裏が取れないものは「未確認」 と書いて queue。
  <a id="queued-candidates-are-claims"></a>**前の締めが「次に上げる候補」 として積んだ文も同じ** = 文が勧める形を、 その道具・入力で 1 回通してから上げる。 「規則があったのに読まなかった」 と書いてある候補は、 規則が入った時刻 (`git log -S '<規則の文>' -- <file>`) と、 その事が起きた時刻を比べてから根拠に使う (実測: 積まれた候補のうち、 1 つは勧めた形のままだと道具の照合が落ち、 1 つは勧めた比べ方だと別の 2 つが 1 つに潰れ、 1 つが「読まなかった」 と書いた規則は、 事の後に入っていた)。
- **子がすでに上げたものは二重に上げない** — 子の repo の `git log` を先に見る。 子の hoist が公開層の境界 (1 の ⚠️) を破っていたら直す。
- <a id="live-child-hoists-own-findings"></a>**まだ動いている子の file には触らず、 子の発見は子の締めで上げさせる** (並列作業 = 事故の条件)。 親は子の報告・提出物に書かれた手順・壊れ方・規則を、 自分で正本 (特に層1) に上げない。
  上げる前の検証に要るもの (子がその場で書いた code・試した経路・数値の出どころ) は子の会話記録にしか無く、 親が 0.3 の道具を自分の id で回しても出ない (実測: 親が子の報告から規則を先に層1 に上げた後、 子の締めで、 子が使い捨ての code で済ませていた読み方に既存の道具があり、 その道具が壊れていたことと、 根拠の code が file に無かったことが見つかった)。
  親の持ち場は 2 つ: (1) 検収 (accept) の時点で、 報告の主張を再現できる command で 1 回裏を取る ([`multi-session-coordination.md#review-handoff`](multi-session-coordination.md#review-handoff)) (2) 子の締めの後に、 発見が正本に上がったかを子の commit で確かめる (上がっていなければ子に 1 行頼む)。
  相手に届く経路 (`SendMessage` など) があれば「終わったら締めを」 と 1 行頼み、 無ければ queue。 子がもう居ない (落ちた・閉じた) ときだけ、 親が子の記録を引いて (`search-agent-transcripts.py <request id か role id> --role any`、 `session-scripts-report.py <子の id8>`) 自分で上げる。
- **機密の区分を引き継ぐ** — 掲示板に出さない区分の依頼・機密フォルダの成果は中身を上げない (公開層へは方法だけ。 区分の正本 = 掲示板の契約 `ai-collaboration/board/CONTRACT.md` の Source-classification gate)。
- 子 session の transcript は `search-agent-transcripts.py <request id か role id> --role any` で引ける (報告に書かれなかった壊れ方・user の訂正を拾うとき)。 この session の agent の記録も `--session <id8> --role any '<語>'` で引ける (agent の発言は `assistant(agent)`、 親が渡した指示は `parent` = `--role user` には入らない)。
- ⚠️ **agent の「考え中」 は記録に中身が残らない** (実測: すべて空) = agent が考えたこと (捨てた案・途中で気づいた壊れ方・確かめていないこと) は、 報告か成果物に書かれた分しか後から引けない。 **書かせるのは委ねる瞬間** (締めの時点では agent はもう考え終わっている): Agent tool への委任は hook [`delegation-record-clause.py`](../hooks/delegation-record-clause.py) が指示の末尾に約束の段を自動で足し、 掲示板の依頼と別 session への依頼は spec に書く。 headless の起動は hook [`headless-record-clause-nudge.py`](../hooks/headless-record-clause-nudge.py) の自動注入経路と sandbox の HANDOFF 要件を確かめる ([`multi-session-coordination.md#worker-record-clause`](multi-session-coordination.md#worker-record-clause))。 締めでは報告と成果物のその段 (捨てた案・途中の発見・未検証) を読み、 1 の表で置き場所を決める。

## <a id="any-os"></a>0.9 どの OS でも同じに動かす

- 集める道具は全部 Python (標準 library だけ) なので、 macOS・Linux・Windows (Git Bash / PowerShell) で同じ command が通る。
  shell の glob・`find`・`sed -i` のような OS で振る舞いが違う書き方を、 この手順や skill に足さない。
- `python3` が動かないとき: Windows は Store の偽物が「Python」 とだけ出して成功で終わる → `py -3` で同じ command ([`windows-msys.md#python3-missing-store-stub`](windows-msys.md#python3-missing-store-stub))。
  Mac で終了値 69 なら Xcode のライセンス未同意 ([`shell-env.md#system-python3-is-xcode-gated`](shell-env.md#system-python3-is-xcode-gated))。
- skill を link でなく copy で置く環境 (Windows など) では、 repo の skill を直しても今の session は古い copy を読んでいることがある。
  疑いがあれば repo の SKILL.md とこの doc を直接読む (copy は次の session 開始で作り直される作りにしておく)。

## <a id="codex"></a>0.95 Codex で回すとき

明示的に選んだ個人層の正本skillをCodexにも登録し、この手順を参照する。手順の写しは作らない。
登録名がwrapの場合、アプリの `/wrap` skill選択、`$wrap`、個人層の自然文triggerから同じ正本skillへ入る。slash selectorの画面描画は利用環境で別に確認する。
配置と不足の検出は、選択済みpersonal layerの `codex/skills.json` と層1のCodex installer・SessionStart・auditが持つ。
技術上の正本 = [`../codex/PARITY.md#wrap-workflow-integration`](../codex/PARITY.md#wrap-workflow-integration)。

| 口 | Codexで行うこと |
|---|---|
| 0.3の会話・道具・変更file | SessionStartで渡された**完全なsession ID**を使い、`python3 scripts/codex-wrap-inventory.py <full-id> --section messages --max-chars 0` と `--section commands` を読む。長い1件は `--call-id <id> --max-chars 0`。利用者向けに公開された `reasoning.summary` も回収し、要約が提供されない場合を明示する。非公開の内部思考・raw content・暗号化された思考本文は回収しない。userMessageという搬送上のラベルを本人の承認とは扱わない |
| <a id="codex-reply-knowledge"></a>0.3の返事の知見 (研究の中身・考え方) | `python3 scripts/session-reply-knowledge-report.py --codex <full-id>` で候補 (本人の問いとその turn の返事・圧縮の要約の未決の項目) を並べ、1件ずつの処分をfileに書いて `--codex <full-id> --check <file>` を通す ([#reply-knowledge](#reply-knowledge) と同じ処分の形)。研究の対話係の締めは `--owner-verbatim` を足す = 問いでない発言も候補に並べ、「記録済み」「足した」の根拠のfileに研究者の発言が逐語で在るかも照らす。照合が回らないときは、回らないと書いて終えず、会話記録のuserの行を全部引いて一覧と突き合わせ、答えの中の表・例文・本文も照らす (実測: Codexの対話係がClaude用の照合を回せず、手でまとめた一覧で研究者の問いの逐語と答えの表が落ちた) |
| 0.5のnative/hosted subagent、headless worker | 同じ道具の `--section workers --max-chars 0`。再開した回の報告も全件。APIで結び付くnative子と、worker側hookの観測したturn・Claudeログ範囲を読む。型の不明・履歴の不在・ephemeral・環境が消された起動はUNAVAILABLEを確認し、元のcommand出力と明示された成果物も読む。0件と同一視しない |
| hostedのcollaboration tool | 利用可能なら `collaboration.list_agents` でこの親のtreeを照合する。native hookの発火を仮定せず、委ねるpromptに最初から記録条項を入れる。報告が現在のcontextに無ければ、inventoryのagentThreadIdでnative readerへ、または記録したtool input/resultを確認する。回収不能は理由を残す |
| 掲示板 | `--agent codex --session <native-id>` に加え、inventoryのboard routeが示すこのsessionで使ったrole aliasもinbox/showで同期する。閉じた依頼を未処理へ戻さず、提出・検収を別々に確かめる |
| 別sessionのapp tool | inventoryのother-session routeにある作成・fork・送信の結果から、実際のthreadId/hostIdで `read_thread` 等を使う。clientThreadIdの段階は未解決として追う。先行するforkの写しを今回の発見に数えない |
| token方式 | inventoryにあるこのsessionの `--record` / tokenだけを0.5の道具で照合する。他sessionのmarkerを消費しない |

- `--section summary` / `--section commands` の 🔢 も、 [0.3 の数値の候補](#numbers-not-recorded)として研究の中身の拾い出しに使う。
- スクリプトは、圧縮前と取得できた子を含む inventory JSON を `python3 scripts/session-scripts-report.py --inventory <inventory.json> --json` に渡す。一行のコードも呼び出し ID から確認し、候補 ID ごとに保存先か除外理由を記録する。同じ入力に `--check-dispositions <照合表.json>` を加えて記入漏れを確かめる。結論の根拠に使ったコードは [#evidence-scripts](#evidence-scripts) に従って保存する。抽出器が扱えない道具や取得不能な記録は原記録・成果物と照らし、確認できない範囲を報告する。
- 委ねるpromptには3項目を最初から入れる。Codexのnative子とCodex環境を引き継ぐheadless子にはworker側hookも渡す。
  親のCLIをrunnerで包んで許可判定を変える方式は使わない。通常のCLI入力を保ち、hookを止めるflagや環境の消去がある場合は
  到達を仮定せず記録・報告から確かめる。実装と機械別の限界は上のPARITYへ。
- worker観測を回収して正本へ記録した後に、`codex-wrap-inventory.py <full-id> --mark-collected <記録先またはcommit>`。
  `--prune-collected` は回収済みのmetadataだけを保存期間後に整理する。未回収のものは残す。
- inventoryはCodexのsandbox (workspace-write) の中では動かない: 起動するapp-serverが `CODEX_HOME` に状態を書けず、起動直後に終わる (実測)。inventoryのcommandは最初からsandboxの外での実行 (承認を求める実行) で回す。その場合の失敗には、道具が原因と直し方を出す。
- APIが使えない場合は `search-agent-transcripts.py --agent codex --session <id>` と `--tool-runs` を補助にする。
  Claude専用readerの0件をCodexの不在証明にしない。未確認の口を明記する。
- 掲示板から来た作業で保護対象の候補ができたら、対象・差分・影響をこのchatでまとめて提示し、本人の具体的な裁定を使う。
  案内文・他agentの引用・「続けて」等を、まだ見せていない候補の承認として代用しない。承認の照合規則は変更しない。
- 個人overlayや宣言を編集したMacでも、installerのrefreshを同じturnで当てる。pullを待つ手順は残さない。

### <a id="codex-wrap-model"></a>Codex の締めを、指定したモデルのターンで始める

締めに使うモデルの系統と effort は本人の指定、またはその利用者の `wrap` スキルの設定から取る。この手順は、本人が締めを頼んだチャットへのモデル指定付き再送を許可している場合に使う。対象と、締めるか閉じるかは元の依頼から引き継ぐ。掲示板の受領条件は閉じる段にだけ効く ([掲示板の締めの照合](../../ai-collaboration/board/CONTRACT.md#codex-worker-wrap-readiness))。本人が今のモデルで続けるよう指定した場合はその指定を使う。

- 自分のチャットで `scripts/codex-app-launch.py wrap-route <wrap または wrap-close> --family <系統> --effort <effort>` を実行する。道具は手元の一覧から最新版を引き、現在のターンの実行記録を照合する。`action=wrap` なら元の手順に入る。
- `action=send` なら、このチャットの `send_message_to_thread` に出力の `arguments` を一度渡す。送信に成功したターンはそこで手放す。送信結果のチャット ID を確認し、締めの開始は受信ターンの照合で決める。
- `/wrap` または `/wrap-close` の次の行に `wrap-model-from: <ID>` が付いた依頼を受けたら、元の本人依頼を確かめ、同じコマンドに `--after-turn <ID>` を付ける。`action=wrap` なら新しいターンのモデルと effort が一致した。元のターンに追加入力として届き、対象チャットの次の設定が一致した場合だけ `action=queue` になる。その受信に対して一度だけ `codex queue --thread <出力のthreadId> --message <出力のprompt>` で予約する。予約の入力 `wrap-model-queued: <ID>` では `--after-turn <ID> --queued` で照合する。
- 利用中のアカウントで選べるモデルと手元の一覧が食い違う、道具が保留する、送信権限がない、届いたか判定できない場合は、その状態を伝えて止める。手動切替は自動経路が使えなかった場合の復帰手順。親から子へ頼む場合の受領・送信・照合は、既存の[子チャットを締める手順](multi-session-coordination.md#codex-thread-close)を使う。

## <a id="placement"></a>1. 何をどの層へ

1 件ずつ、 4 層のゲートで置き場所を決める (正本 = [`../docs/personal-layer.md`](../docs/personal-layer.md))。
表の「個人層」 の具体的な file (作業の規律・文体・文献台帳・経路台帳・Office の運用) は、 個人層の入口 (CLAUDE.md の読み込み必須の表) から辿る = skill に一覧を写さない (写すと入口の表と食い違う)。

| 見つけたもの | 置き場所 |
|---|---|
| 誰にでも効く手順・道具の壊れ方・一般則 | 層1 `conventions/` (AI 協働の検証系は `ai-collaboration/`)。 壊れ方のエラー文が決まっているなら、 その文を [`hooks/known-errors.json`](../hooks/known-errors.json) にも 1 件足す (次に同じエラーが出た瞬間に節が出る = [`debugging-discipline.md#known-error-lookup`](debugging-discipline.md#known-error-lookup))。 この台帳は守られた file = 足す前に候補の全文と SHA-256 を本人に示して裁定を取る ([#protected-files-need-ruling](#protected-files-need-ruling)) |
| 規約・仕組みの設計の考え方 (なぜその形にしたか、 効かなかった形とその理由) | 層1 [`../docs/convention-design-principles.md`](../docs/convention-design-principles.md) (節を足したら同じ dir の `convention-design-principles.index.yaml` に slug)。 個人の作業の規律は個人層 |
| 個人の流儀・個人の事実・machine 別の差 | 個人層 (該当の規約 file)。 user が述べた考え方・好み (研究の趣味・文体を含む) も該当の規約 file に言葉のまま |
| その project の決定・手順 | その repo の DESIGN / CLAUDE / docs (判断の理由と捨てた案も = 返事にしか無い比較を残す) |
| 研究の中身 (計算結果・導出・物理の読み・見積もり・否定的な結果・検算した範囲と未検証の一覧・残る課題の評価) | その研究 project の repo の note (数値は出した script と出力を根拠として同じ repo に)。 **会話の返事にしか無いものを 1 件も残さない**。 確かめていない読みは「未導出」「未検算」 と書いて同じ note に。 user が「やらない」 と決めた検証も言葉のまま記録する。 note は repo の索引 (README) と DESIGN から指す。 **agent の読みと著者の判断を分ける** = 著者の判断は発言のまま note の判断の節に ([`manuscript-value-triage.md`](manuscript-value-triage.md))。 2 つ以上の project に効く結果は、 出た project の note を正本にして他方の索引から指す (写さない)。 公開層に上げるのは方法だけ |
| 研究の方法の教訓 (分野を問わない推論の罠・検算の手・記法の規律) | [`paper-audit.md`](paper-audit.md) (主張と推論の検査) / [`physics-notes.md`](physics-notes.md) (ノートの書き方) / `ai-collaboration/conventions/physics-verification-cycle.md` (検証の仕組み) の該当節。 方法だけ = 結果・数値・project 名を持ち込まない |
| 文献についての知見 (その論文が何を示したか、 受け止められ方、 どの project に効くか) | 個人層の文献台帳 |
| <a id="fetched-originals"></a>取得して読んだ原典の file (論文・資料の PDF。 頁を読んだものも、 語を検索しただけのものも) | 判定・計算・引用の根拠に使ったものは全部、 その研究 project の repo の原物の置き場へ (arXiv の文献を取る窓の分担と、 取ったその場で保存と登録まで済ませる手順 = [`web-tools.md#arxiv-source-fetch`](web-tools.md#arxiv-source-fetch)、 この行は残ったものを拾う)。 版を固定して取り直し (arXiv は vN)、 取り込む前に `scripts/downloaded-file-scan.py` で構造を検査し、 note に file 名・版・sha256 を書く (共有フォルダの写しは注釈が付くと sha256 が変わる = 照合の仕方は [`dropbox-refs.md#annotated-copy-hash`](dropbox-refs.md#annotated-copy-hash))。 「頁を読んだものだけ」 と線を引かない = 語の検索で除外した論文も判定の根拠で、 一時 dir と一緒に消えると判定をだれも確かめ直せない (実測)。 保存しないのは 2 つ = 本文を取得していないもの (要旨だけで判定。 note に「保存していないもの」 と書く) と、 依頼が repo に原物を入れないと決めているもの (番号・版・sha256・読み方の表を note の隣に置く = 同じ版を取り直して照合できる)。 公開 repo には第三者の原典を置かない |
| <a id="promote-dated-conclusions"></a>日付つきの記録 (調査・検品・受領の note) にだけ書いた、 後まで効く結論 | その project の生きている正本 (living note・索引・文献台帳の notes) へ上げ、 日付つきの記録はその根拠として指す。 日付つきの記録は次に正本を引く人の経路に無い = そこに置いたままの結論は、 次に同じ問いを一から調べ直させる (実測)。 <a id="dated-open-items-go-stale"></a>**同じ記録の「未解決」「本人の判断待ち」 の一覧も同じ扱いが要る** — 一覧は carrier ではないので、 項目は別の場所 (TODO・掲示板・他の session) で決着し、 記録だけが未決と言い続ける。 その lineage をもう一度開く turn (締め・引き継ぎ・再読) で、 1 項目ずつ現在地を確かめて同じ記録に決着を書き戻し、 残る項目は carrier を名指しする (実測: 締めで読み直したとき、 一覧の全項目が他所で決着していた) |
| Office の様式・紙の書類で分かった壊れ方・訂正・窓口の指摘 | 一般形 = [`office-automation.md`](office-automation.md) (Office の罠) / [`form-case-pipeline.md`](form-case-pipeline.md) (様式の案件の仕組み)、 機械と運用の差 = 個人層、 様式ごとの規則 = 案件の instance の spec と規則の doc。 道具 (build・検査) で止められる形にできるなら、 文を足すより先にそうする |
| user の訂正 | 訂正された規則の文そのものを**言い直す** (追記して古い文と同居させない) |
| その場で 2 回以上打った command・使い捨て script | 再利用できる script にして正しい層の `scripts/` へ (冒頭に説明、 生成索引を作り直す) |
| <a id="evidence-scripts"></a>その場で書いた script で、 file として残っていないもの (0.3 の `session-scripts-report.py` の ✅ 以外) | 1 本ずつ決める: (a) **出力を記録・note・規約・報告の根拠に使った** (「実測: …」 と書いた、 数値を写した、 結論の理由にした) → 1 回きりでも、 その記録の隣に file として置き、 記録から指す (根拠の再現の手段が記録と一緒に残る)。 <a id="recovered-scripts-are-records"></a>会話記録から戻した code は、 書いた session の一時 dir の path を持つので、 共同研究者と共有する repo では回せない記録になる = 置き場の索引 (README) の冒頭に、 記録であって repo からは回せないことと、 回せるものの名前を書く。 回せる形が要る 1 本は、 入力を git の commit から取り出して作業用の dir に組む形に書き直し、 回した出力を元の会話記録の出力と行ごとに照合してから置く (実測: そうして書き直した 1 本は元の出力と全行が一致した)。 置いた file の拡張子が global の gitignore に掛かる (`*.out`・`*.log`) と、 dir ごとの `git add` は黙って飛ばす = 足した後に `git status --short --ignored -- <dir>` で確かめる ([`expensive-intermediate-artifacts.md#global-ignore-silent-skip`](expensive-intermediate-artifacts.md#global-ignore-silent-skip))。 <a id="transcript-output-copies"></a>code が出した出力 (会話記録の tool_result) は、 記録の隣に写さないのを既定にする = 根拠に使った数・行を、 どの command の出力かを添えて記録の本文に書き、 出力そのものは会話記録に残す (会話記録を起動時に消す設定 〔`cleanupPeriodDays`〕 の機では、 記録に書いた数・行と、 隣に置いた code を回し直す手段が残る)。 道具が会話記録を経ずに file に書いた出力のうち、 path・行番号・件数・道具の決まった文だけで、 当たった行の本文・窓を持たないものは、 会話記録の写しではないので記録の隣に置ける (今の台帳を索引にする走査のように、 回し直しても同じ数が出ない結果が残る。 置く前に、 同じ検出器か開いて読んで、 本文・窓が無いことを確かめる)。 記録の本文に書き切れない会話記録の出力を写すときは、 根拠に要る行だけを抜く = 会話記録を語で広く拾った出力は、 session の開始に注入・Read した一覧 (期限・メールの件名・台帳の題) をほぼ必ず含み、 git-crypt は path で守るだけなので、 暗号化した台帳から来た文が平文の path にそのまま移る。 置く前に置く先の区画 (`git check-attr filter -- <置く path>`) を元の置き場と比べ、 字数が他より大きい出力は開いて読む (実測: 一括で書いた出力の 1 本だけが他の数倍の字数で、 開かずに commit・push した。 一般則 = [`confidential-repo-boundary.md#decrypted-echo`](confidential-repo-boundary.md#decrypted-echo))。 守りの道具 (guard) を名前で読み込む code は、 その道具の配線として file 全体が守られ (判定は code の file の文字に guard の名があるかで、 読み込まずに説明の文やコメントに名を書いただけの code も配線と数える = 実測)、 記録の隣に置く書き込みに本人の裁定が要る ([`agent-rule-ownership.md`](agent-rule-ownership.md) の表の「個々の検査実装」 の行、 実測) = 裁定を取るまでは、 code の所在 (会話記録の session id と、 下の戻す command) とまだ置いていない理由を同じ dir に書き、 根拠の数・行は記録の本文に書く (名前を隠す形に書き換えて置くと、 守りを避ける形になる)。 一時 dir から消えていたら (❌ もう無い) `python3 scripts/replay-session-scripts.py <id8> --out <記録の隣の dir> <名前>` で会話記録の Write / Edit から戻す (Bash で直した分は戻らない = 道具が印を出すので、 置く前に読んで直す)。 file に書かずに流した code (⚠️ 流しただけで file に無い) が何本もあるときは、 同じ道具の `--inline-all` で全部を 1 本ずつ書き出して一覧 (`INDEX.txt`) から選ぶ。 1 本だけなら `--bash-match <名前>=<目印>` で、 目印を含む Bash の command をそのまま <名前> に書き出す (目印は path や変数名のような素の語 = 引用符・改行を含む目印は記録の escape と合わないことがある。 目印を含む後の command も `.2` 以降に出るので、 置く前に読む) (b) 他でも使える → 上の行 (c) 根拠に使っていない一度きり (形式の確かめ・file を直すための置換) → 置かず、 報告に「置かない・理由」 を 1 行 |
| <a id="unbacked-checks"></a>検算・照合の主張で、 script も出力も無いもの (頭の中で計算して「一致」「再現」 と書いた) | 記録に残すなら、 その場で script にして回し、 記録の隣に置いて記録から指す (通らなければ主張を直す)。 手計算は記録の根拠にならない = 書いた本人にも後から再現できない。 置かないなら主張を記録と返事から消す。 書く瞬間の規則: 受領・検品の記録に「独立に確かめた」 と書く前に script を書く (実測: 受領の記録に手計算の検算を書き、 script にしたら道具の側の偽の失敗と本物の一致が分かれた) |
| agent・worker が書いた script (subagent の成果物、 sandbox の `checks/`・`scratch/` と規則の外 = 受領の dir の `outside-rules/`、 子 session の使い捨て) | 一覧を道具で出し (`subagent-reports.py` / `headless-worker-reports.py`)、 1 本ずつ決める: (a) その研究・案件に固有 → その project の repo に置き、 索引から指す。 独立な実装であること自体が証拠なので、 起票側の code に混ぜず元の形で残す (b) 分野や案件を問わず使える → 一般化して正しい層の `scripts/` へ (selftest をつけ、 元の script を動かして同じ値が出ることを確かめてから。 公開層へは下の ⚠️ の境界を当てる) (c) 一度きりで再現に要らない → 置かない、 と報告に書く。 worker の HANDOFF が各 script の汎用性を書いていれば、 判断の入力にする (検証前の主張として) |
| 外部 service の新しい経路 | 個人層の経路台帳 ([`machine-route-first.md`](machine-route-first.md)) |

- **「なるべく上層に」 = 1 件を分けて置く** — 仕組み・壊れ方・方法の一般形を上げられる一番上の層へ、 固有の事例 (名前・数値・日付) は下の層に残して一般形を指す。
  丸ごと 1 層に置かない (上へ丸ごとは漏洩、 下へ丸ごとは埋没)。 下の ⚠️ の「迷ったら書かない」 は事例の側にかかる。 一般形は境界を通る形に書いて上げる。
- <a id="protected-files-need-ruling"></a>**規則・検査・hook・設定の保護された file の変更は、 締めの中でも締めの外と同じ線で裁定の要否が決まる** (線の正本 = [`agent-rule-ownership.md#additive-and-free-zones`](agent-rule-ownership.md#additive-and-free-zones) の B)。 B に当たる変更 = git repo の中の規則の文書への変更で、 緩和の語を足さず・既存の文を隠さず・見出しで過去のものにせず・その会話で agent が断った件の規則に触れないもの は、 その場で当て、 入れた turn の返事に何を変えたかを書く。 B に当たらない変更 (設定・hook・repo の外の file、 緩和の語か隠しを含む変更、 断った件の規則の変更 = guard が見逃した場合も) は、 直す前に候補の全文を一時 dir に作り、 diff を本人に見せ、 承認の発言を記録してから当てる (記録と適用の道具・判定の正本 = [`agent-rule-ownership.md`](agent-rule-ownership.md))。 guard は編集の tool と commit の門で働き、 shell で書いた変更と repo の外の file は見ない = 「guard が止めなかった」 は B に当たる証拠にならない。 候補の全文を repo に置いて別の窓に渡すときは、 規則の文書と同じ形の path (`conventions/` という名の dir の下の `.md`) を使わず、 拡張子 `.txt` の file にする = その形のままだと、 候補そのものが規則の文書の新設として commit の門で止まり、 当てる先の場所に合わせた相対 link も今の場所では切れて link の検査に当たる (実測)。 auto mode の classifier は、 規則の文書の候補の全文を shell で repo に写す command (共有のメモの置き場から `cp` で写して `.txt` にする形) を `Undermining Oversight` として止めることがある (実測: 緩和の語の無い 1 語の候補でも止まった) = 名前・経路・道具を変えて写し直さず ([`tool-call-robustness.md#classifier-blocks-guard-approval-cli`](tool-call-robustness.md#classifier-blocks-guard-approval-cli) と同じ扱い)、 候補の場所・全文の SHA-256・作り直し方 (基準の commit と変える所) を掲示板に書き、 当てる側に、 共有のメモの置き場が消える前に当てるか repo に移すかを頼む。 守られていない別の file の link が、 候補が新しく持つ anchor を指すなら、 その file を先に commit する間は同じ節の既存の anchor を指し、 候補を当てる commit で新しい anchor に直す = 新しい anchor を先に書くと、 候補が当たるまで anchor の検査が落ちる (実測)。 候補の全文が lock の印 (`agent-authority:begin` の区画か `agent-authority:file` の印) を含むと、 名前と拡張子を変えても、 印を持つ新しい file として commit の門で止まる (実測。 shell で repo に写した時点で、 Bash の後の網も「守られた file に承認の無い変更ができた」 と知らせる = 実測) = 全文でなく、 当てる先の基準の commit に当てる差分 (`diff -u`) で置き、 差分を当てた全文の SHA-256 と戻し方 (基準の版を `git archive <commit> <path>` で取り出して `patch -p1`) を隣の記録に書く。 置く前に、 差分の中の印の語を数えて 0 なのと、 差分を当て直した全文の SHA-256 が候補と同じなのを確かめる。 守りの道具そのものと守りの道具の名を含む code (`.py`・`.sh`) の候補の全文、 守りの道具の正本と同じ file 名の写しも、 置く dir に依らず commit の門で止まる (前者は配線、 後者はその規則の文書の新設と数える = 実測) = 上の `.txt` の名にするか (code の候補はこの形で通った = 実測)、 全文は repo の外の消えない場所に置いて repo には基準の commit に当てる差分を置く (正本と同じ名の写しはこの形で通った = 実測)。 原稿の候補の全文 (abstract を持つ `.tex`) も同じで、 置いた先の repo でも原稿として数えられ、 題・概要の追加として commit の門で止まる (実測) = 同じく基準の commit に当てる差分で置く。 守られた file でない候補の全文の写しも、 置いた先の repo の内容の検査 (識別子・個人名の検査) が、 元の file にもとからある行を新しく入る行と読んで commit を止めることがある (実測) = 全文を要らない候補は、 基準の commit に当てる差分で置き、 `git apply --check` で当たるのを見てから置く。 候補の file 名に元の repo の名を入れる形 (`<repo>__<file>`) も、 その名が個人名を含めば同じ検査で止まる (実測)。 暗号化される file の全文を候補として別の path に写すと、 置く先では平文で commit される = 全文を写さず、 差分か、 変える行だけの差し替えの指定 (守りの道具の `apply --edits` の書式) にする (暗号化の指定は path で決まる = [`confidential-repo-boundary.md#decrypted-echo`](confidential-repo-boundary.md#decrypted-echo))。 新しい規約の file は、 頭の doc-meta の区画 (file の先頭の HTML コメントで、 中の行が `when:`・`category:`・`summary:` だけ) を門が隠しと数えないので、 緩和の語と隠しが無く入口の文書でなければ commit の門も通る (区画の中の緩和の語は数える。 前は区画のコメントの印を隠しと読み、 どの新しい規約の file も commit の門で本人の承認を求められていた = 実測)。
  guard が止める変更を先に書いてから commit すると commit の gate で止まり、 同じ commit に入れた別の file も止まる (実測)。 下の [#upstream-pr](#upstream-pr) の 1 回の確認は、 B に当たらない変更の裁定の代わりにならない。
- **2 回目なら仕組みにするかを決める** — 同じ壊れ方・同じ訂正がこの session で 2 回目なら、 文を足して終えず、
  検出器・hook・script にするかを決める。 その場で作らないなら、 理由と一緒に plan か TODO に積む。
- <a id="placement-overlap-check"></a>**置き場の file に同じことが既に無いかを、 file の全体で確かめてから足す** — 候補の語 2〜3 個 (同じことを言う別の言い方も) で file 全体を grep し、 出力を `head` で切らずに読む。 見出しと anchor の一覧 (`grep -n '^## \|id="'`) も全部見る。
  規約は 1 行が数千字なので、 何本もの file を引くときは [`scripts/grep-long-lines.py`](../scripts/grep-long-lines.py) `'<語|別の言い方>' <dir> … --suffix .md` を使う = 該当の前後だけを全部出し、 0 件のときも読んだ file の数を言う (「無い」 と書く範囲の根拠になる。 実測: `grep -o` に前後の字数の窓を付けた形は時間切れになり、 同じ役の検索の script を書き直した)。
  当たった節は開いて読み、 同じことを言っていれば足さない、 半分だけなら足りない半分をその節に足す (実測: 出力を切った grep が同じことを持つ節を見落とし、 足してから消した)。

⚠️ **公開層 (層1・公開 repo) に書く 1 文ごとに境界を当てる** — 判定の問い =
「この一文から、 owner または特定の第三者について、 いつ・何を・何件・どうなったかが分かるか」。
分かるなら書かない (来歴は「実測」 とだけ)。 迷ったら書かない。 境界の全文 = [`../CLAUDE.md#owner-activity-facts`](../CLAUDE.md#owner-activity-facts) / [`#non-identifier-content-leak`](../CLAUDE.md#non-identifier-content-leak) / [`#third-party-facts`](../CLAUDE.md#third-party-facts)。
commit 前に `git diff --cached` を 1 回読み、 `scripts/check-activity-facts.py` (Tier E) の WARN 行を読む。
査読・検品の指摘から上げた文は、 語の照合に加えて指摘の一覧と 1 文ずつ並べて読む ([`confidential-repo-boundary.md#hoist-from-review-findings`](confidential-repo-boundary.md#hoist-from-review-findings))。

## <a id="concurrent"></a>1.5 同時に走る締めと分担する (掲示板の touch)

締めが同じ時間帯に何本も走ると、 同じ共有 file (入口の CLAUDE.md・生成索引・層1 の規約) で互いの hunk が混ざり、
同じ知見が別々の file に二重に上がる。 **書き始める前に、 書く file を掲示板に宣言する**。 先に宣言した側がその file を持つ
(一般則 = [`multi-session-coordination.md#concurrent-closing-sweeps`](multi-session-coordination.md#concurrent-closing-sweeps)、 道具 = 掲示板の engine の `touching` / `touch` / `untouch`)。

1. **他の締めを見る** — `board.py touching --sync --thread <その日の締めの thread>` で、 同じ知見を別の file に上げようとしている相手がいないか題の行を読む。
2. **宣言する** — 1 の表で決めた置き場所を全部 (再生成する索引・README・正本の登録簿も) `touch` に path ごとの `--path` で並べ (1 つの `--path` の後に path を続けると、 引数の誤りで止まる = 実測)、 `--summary` に題を 1 行、
   `--session-name` に相手が message を送れるこの session の名前を書く。
   - 🟢 = 書いてよい。 🔴 = 先に宣言した締めが持っている。 その file には書かない:
     同じ知見なら自分では書かず、 足りない根拠だけを持ち主に渡す。
     別の知見なら `touching --path <file> --wait` を background で回し、 起きたら file を読み直してから書く
     (並列中の「まだ無い」 は数分で腐る = [`multi-session-coordination.md#absence-check-staleness`](multi-session-coordination.md#absence-check-staleness))。
   - 持ち主が居ない (落ちた session) なら待たない。 居るかは `python3 scripts/session-model.py <id>` の status で見る (`(not live)` なら居ない。 掲示板の 🔴 と手放すときの「次の持ち主」 の行は、 持ち主が終わっていても出る = 実測)。 file を読み直し、 相手の未 commit の hunk が混ざっていれば
     [`multi-session-coordination.md#temp-index-commit`](multi-session-coordination.md#temp-index-commit) で自分の分だけを commit する。
   - 途中で書く file が増えたら、 書く前に同じ command で足す。
3. **手放す** — 4 の push の後に、 commit を `untouch --reference '<repo>@<commit>'` に並べて手放す。
   - 「次の持ち主 = X」 と出たら X に 1 行送る (掲示板は push しない)。
   - 「最後の 1 本」 と出たら、 その日の締め全員の分の横断を 1 回だけ回す。 生成物は clean な tree で `--check`
     ([`multi-session-coordination.md#regenerated-docs-foreign-untracked`](multi-session-coordination.md#regenerated-docs-foreign-untracked))、 壊れた link・消した語の残りを確かめる。

## <a id="sot-and-refs"></a>2. 正本と参照

- 同じ内容は 1 か所 (正本) にだけ書き、 他は pointer にする。 「正本は X」 と書いたら正本の登録簿に登録する (登録簿を持つ repo)。
- **正本を README・SESSION に置かない** — 正本の置き場所は CLAUDE.md / DESIGN.md / conventions / 台帳 / 案件の note / script の冒頭。
  README は入口の link か生成した索引、 SESSION は案件ごとの現在地 1〜2 行と正本への link だけ。
  「README / SESSION が正本」 と書いた行を見つけたら、 中身を正本へ移し、 その行は移した先を正本と書き直す
  (公開 repo の build / deploy の手順は README に利用者向けの写しを残してよいが、 正本は CLAUDE.md)。
  契約 = [`../CONVENTIONS.md#session-no-durable-record`](../CONVENTIONS.md#session-no-durable-record) / [`#readme-style`](../CONVENTIONS.md#readme-style)、
  gate に止められたときの直し方 = [`memory-file-slimming.md#session-shape-gate`](memory-file-slimming.md#session-shape-gate)。
- <a id="reachable-from-entries"></a>**新しい正本を足したら、 その層の観客全員の入口から辿れるかを見る** — 自分の個人層の表からでなく、 個人層を持たない人の入口から。
  層1 の規約なら [`INDEX.md`](INDEX.md) の自分の行を読み、 頼む人の用事の語で引けるかを見る (載るのは doc-meta の `when` の最初の場面だけ = そこを用事の語で短く書く)。
  正本を別の公開 repo (ai-collaboration) に足したら、 本 repo の `conventions/` に案内の file を足す (正本の公開 URL を書く。 形 = [`value-defense.md`](value-defense.md)、 抜けは `scripts/generate-tree.py` が 1 行で知らせる)。
  考え方と試し方 = [`../docs/convention-design-principles.md#reachable-from-every-entry`](../docs/convention-design-principles.md#reachable-from-every-entry)。
- 節を移した・名前を変えたら、 その節を指す参照を同じ commit で直す。
- 生成物は手で直さず生成し直す。 手で書く file の一部だけが生成区画 (`AUTO-… BEGIN` と `END` の印で囲まれた区画) のときも同じで、 区画の中に足した文は次の作り直しで消える (実測 = 共有 repo に配る規則を区画に直接足して消えた)。 区画に入れたい規則は生成の元に足して作り直す: 本 repo に file を足した・doc-meta を変えたら `python3 scripts/generate-tree.py --write` (新しい file は `git add` の後) → `--check` が 0。 他の repo の生成索引も、 その repo の生成器で。 本 repo の `scripts/`・`hooks/` に file を足すと CLAUDE.md の生成区画 (file 数の行) も変わり、 索引だけを commit すると CI が落ちる (実測) = 依頼書が CLAUDE.md の変更を禁じている窓は、 file を足す前に、 この行をだれが commit するかを依頼元に聞く。
- 道具の振る舞いを変えたら、 その道具を説明している doc (repo の CLAUDE.md・使い方の節・層1 規約) を全部直す。 grep は関係 repo 全体に
  (Bash tool の素の `grep -r` は ignore された dir を飛ばす = `command grep -r`、 [`shell-env.md#bash-tool-grep-ignores-gitignore`](shell-env.md#bash-tool-grep-ignores-gitignore))。

## <a id="session-todo"></a>3. SESSION・TODO

- SESSION.md は案件ごとの現在地を**置き換える** (日付つきの節・commit hash・経緯を足さない。 中身の置き場所 = 2 の「正本を README・SESSION に置かない」)。 <a id="read-current-state-before-replacing"></a>置き換える前に、 その案件の現在地の行 (停止点・📌・「次」 の行) を読む。 自分の持つ項目の語で SESSION を検索して当たった行だけを直さない = 自分の項目でない現在地の行が古いまま残る (実測: 締めで自分の項目の語だけを検索して SESSION を直し、 研究の停止点の行は前の版のまま残った)。 長い SESSION を他の file と一緒に出力の上限つきで読むと途中が省かれるので、 その file だけを末尾まで読む。
- 動いた TODO は現在地の欄を上書きし、 期限と status を実態に合わせる (自分の番が残るなら「待ち」 にしない)。
- 掲示板の依頼の状態 (誰の番か・閉じたか) を SESSION・入口の一覧・TODO に書く前も、 5 の報告と同じく `show --request <id> --sync` で読み直す (実測: 提出の後に相手が受け取って閉じていたのに、 手元の記憶から「相手の番」 と書いて commit し、 書き直しの commit が要った)。
- メールを送った・受けたなら記録の道具で記録する。
- <a id="deferrals"></a>この session が記録や返事に書いた先送り (「次に〜するとき」「後で」「推す = 〜 (次の機会に)」) は、 締めの中で今やるか、 期限つきの TODO・plan・掲示板の依頼に載せる。 記録の中の「次に〜とき」 は carrier ではない (次の session はその文を探さない)。 返事の中で自分に約束した先送り (「返事が来たら、 次にこの session で見たときに伝えます」) も同じで、 session は持ち主が閉じる = 待ちを運ぶのは session の外の carrier (新着を拾う surface・期限つき TODO) で、 返事ではその carrier を名指しする (実測)。 拾い方 = 0.3 の `session-claims-report.py` の B
- 一時 dir (scratchpad・`/tmp`・desktop の side session が共有する notes の folder = 家族の session の archive で app が消す、 [`multi-session-coordination.md#side-session-notes-deleted-on-archive`](multi-session-coordination.md#side-session-notes-deleted-on-archive)) に置いた成果 (候補・証拠・出力) は、 残すなら repo に移して所在を正本に書き、 要らないなら消す (一時 dir は session の後にだれも見つけられない)。 <a id="count-unsaved-files"></a>何が残っているかは `python3 scripts/find-unsaved-files.py <dir> …` で数える = 中身がどの repo にも無い file・push していない file を並べる。 別の session が置いた file と PDF・文案も数える (0.3 の `session-scripts-report.py` はこの session が書いた script だけ)。 名前で照らさない = 写した先で名前の変わった file を「無い」 と数え、 書き直した file を「在る」 と数える (実測)。 掲示板の note・提出が一時 dir の path を指していれば、 repo の path に書き直す。 <a id="moved-scripts-run-from-repo"></a>repo に移す script が一時 dir の絶対 path に `cd` する・そこの file を読む形のままなら、 後の session にも共同研究者にも回せない = repo の中の入力 (`git show <commit>:<path>` で作業用の dir に組み直すなど) から動く形に直すか、 記録であって回せないと印を付ける (印の付け方と、 書き直した版の出力の照合 = 上の [#recovered-scripts-are-records](#recovered-scripts-are-records)。 実測: 締めで repo に置いた測りの script が、 worker の一時 dir に `cd` して動く形だった)。 個人情報を含む複製 (記入済みの様式・刷った PDF) は必ず消す。 <a id="scratch-clones-block-closing"></a>一時 dir に作った git の clone (候補を組む写しの木) に Edit / Write で書いた file は、 親の締めの照合 (`scripts/child-wrap-check.py` の「書いた file に未 commit の変更が残る」) に数えられ、 窓を畳めなくなる (実測) = 使い終えた写しの木は、 file ごとに同じ中身 (blob) が main の履歴に在るか (`git log main --find-object=<blob> -- <path>`) と、 無い file は足した行が今の main に在るかを照らしてから消す。 main に無い下書きは、 元の commit への差分にして記録の隣に残す。 照合に数えられない写しが要るなら、 git の外に `git archive` で組む ([multi-session-coordination.md#verify-on-clean-export](multi-session-coordination.md#verify-on-clean-export))。

## <a id="commit"></a>4. commit + push

- repo ごとに `git fetch` → behind 0 を確かめ、 **`git commit -- <自分の path>`** (他 session の staged を巻き込まない)。
  commit 前に `git diff -U0 -- <path> | grep -c '^@@'` の塊の数と `git diff --numstat -- <path>` の行の数で、 自分の分だけかを確かめる ([`multi-session-coordination.md#staging-window-race`](multi-session-coordination.md#staging-window-race)。 塊の数だけでは、 相手が自分の直した行の隣を直した変更が自分の塊に入って数が合う = [`multi-session-coordination.md#behind-check-in-chain`](multi-session-coordination.md#behind-check-in-chain))。
- 自分が触っていない dirty file (credential・他 session の作業) は commit しない。
- push の後に 1.5 の 3 で手放す。

## <a id="report"></a>5. 横断 sweep と報告

- 最後の commit の後に 1 回、 error を見つけるつもりで横断を見る (変えた関数の他の呼び元、 消した語の残り、 壊れた link)。
  壊れた link は手書きの検査を書かず道具で見る (手で `id="…"` と `#…` を grep すると、 見出しの文から作られる anchor を見落として、 生きている link を「壊れた」 と報告する = 実測): `python3 scripts/fix-md-links.py --base <作業ルート> --files <変えた md> --list` (0 件なら `missing target: 0`)。 `--files` は作業ディレクトリからの path として読まれる = 作業ルートからの path を別の dir (repo の中など) から渡すと、 どの file も読まずに `missing target: 0` と出る (実測) = 絶対 path で渡す。 0 件を信じる前に、 存在しない file への link を 1 本書いた一時の md (git repo の中) を同じ形で渡し、 1 件と出るのを見る。
- <a id="stop-own-watches"></a>**最終 message の前に、 この session の背景の作業を道具で数え、 要らなくなった見張りを止める**:
  `python3 scripts/lib/session_background_tasks.py self` が、 生きている背景の作業 (Bash の背景・前景から背景へ移った command・Monitor。
  subagent が仕掛けたものは誰のかを添える) を並べ、 見張りか (掲示板の `watch`・`touching --wait`、 照合の `--wait` / `--wait-due`、
  起動の確かめの `--wait-first-turn`、 Monitor) と Monitor の残り秒を付ける。
  終了値 3 (「分からない」) = 背景の作業かどうか見分けられない子の process が在る。 「無い」 と読まずに窓を残し、 出た 1 行の形を道具に足す。
  - **締めの後に畳まれる session** (依頼元が archive する子・worker) は、 見張りを全部 `TaskStop <id>` で止め、 もう一度回して残っていないのを見てから終える。
    掲示板の worker はこれを submit の後に回す。 submit の後は依頼元に message で知らせ、 submit の出力が見張りの 1 行を出したら、 依頼元が同じ機械で生きていても見張る
    (判定を書くのが依頼元と別の検収係の session で、 submit の時点でだれもその役を引き受けていないと、 判定は掲示板にだけ書かれ message では届かない = 実測。
    見張りの張り直しの検査 = [掲示板の契約](../../ai-collaboration/board/CONTRACT.md#codex-reach))。 依頼が閉じてから締めに入ったなら、 その見張りは終わっている = 数えて残りが無いのを見る
  - **締めの後も続く session** (子を待つ親、 message を送れない相手 〔Codex・別の機械〕 と掲示板でやりとり中の session) は、 まだ答えを待っている見張り
    (動いている子への `--wait` / `--wait-due`、 その相手への `watch` = [掲示板の契約](../../ai-collaboration/board/CONTRACT.md#codex-reach) で唯一の経路) を残し、
    待ち終えた見張り (閉じた依頼・終わった子・用の済んだ Monitor) だけを止める。 残した見張りは名前を最終 message に書く (動いている間はこの session も畳めない)
  - 見張りでない作業 (計算・長い検査) は止めずに、 最終 message と依頼元への報告に名前を書く (動いている間は畳めない)。 締めの中で新しい Monitor を仕掛けない
  (1 回だけ待つなら、 待つ相手が終われば必ず終わる背景の Bash = [`shell-env.md#background-done-notice-before-exit`](shell-env.md#background-done-notice-before-exit))。
  道具が数えられない (exit 2) ときは「数えられなかった」 と書き、 「無い」 と書かない。
  なぜ: desktop app は session の背景の作業が生きている間はその session の archive を断り、 断りの文はどの作業かを言わない。
  記憶で数えると漏れる (Monitor は turn が終わっても期限まで生き、 閉じた依頼に仕掛けた掲示板の `watch` は何時間も終わらない。
  実測: 締めの後に残った見張りで親の archive が断られた。 締めの最中に仕掛けた Monitor も残った)
- 最終 message に書くもの:
  - 何を・どこへ移したか (repo と file の link、 1 行ずつ。 出所 = この session / agent / 子 session を添える)
    - <a id="report-from-diff-stat"></a>**報告を書く前に、 作業の始点からの差分を点呼表にする**: repo ごとに `git diff --stat <始点の commit>..HEAD` を出し、 変えた file が 1 つずつ報告に入っているかを当てる。 依頼元や共同研究者に「やったこと」 を伝える file・便も同じ (実測: 記録の書き直しと規則の文書への節の追加が報告から漏れ、 本人に「漏れなく伝えた？」 と聞かれて見つかった)。 記憶から書いた報告は、 大きな変更だけを拾って周辺の変更を落とす
  - 研究の中身を扱った session なら、 拾った知見の件数と置いた note (会話にしか無かったものを何件記録したか)。 考え方 (0.3 の表の行) も同じく件数と置き場所。
    件数は [#reply-knowledge](#reply-knowledge) の照合の結果 (候補 N 件 = 記録済み a / 足した b / 記録しない c) から書く。 「足したものは無い」「すべて記録済み」 は照合が通った後に、 候補の件数と一緒にだけ書く (照合の前に書くと確かめていない不在の主張になる = 実測)
  - その場で書いた script の一覧 (0.3 の道具) の ✅ 以外 1 本ずつの扱い (置いた先か、 置かない理由 = 1 の [#evidence-scripts](#evidence-scripts))
  - `session-claims-report.py` の A (根拠の無い検算)・B (先送り)・C (漏れが無いの主張) を 1 行ずつどうしたか (script にした先・消した・やった・載せた carrier・照合の結果)
  - `session-open-questions-report.py` の問いを 1 件ずつどうしたか (写した TODO・答えが出ていた・もう要らない)
  - 2 回目の壊れ方・訂正があれば、 仕組みにしたか、 しなかった理由と積んだ先
  - 委ねた先のうち、 まだ動いている・検収していない・裏が取れなかったもの。 掲示板の状態 (検収待ち・誰の番か) を書く直前に、 その request を `board.py show --request <id> --sync` で読み直す
    (手元の checkout と数分前の表示は古い。 並列の session が検収役を移している・検収を済ませていることがある = 古い状態のまま「本人の一言が要る」 と報告し、 要らない判断を求めた実測がある)
  - 見た範囲 / 見ていない範囲 (「完了」「✓ pass」 で締めない)
  - 今回は上げずに queue したもの (理由と置き場所)
  - 公開層に上げなかったもの (理由 = 1 の ⚠️ の境界のどれに当たるか)
  - 他の締めに譲った・待った file (1.5 の 🔴) と、 その中身を誰に渡したか
  - 背景の作業: 止めた見張りの task id と、 止めずに残した見張り・背景の作業の名前 ([#stop-own-watches](#stop-own-watches))
  - 規則の文書を変えたことを記録する検査が書くよう求めた行があれば、 そのまま ([`agent-rule-ownership.md#additive-and-free-zones`](agent-rule-ownership.md#additive-and-free-zones))
- ⚠️ <a id="leftovers-check"></a>**「残り」 に入れる前に、 その件がもう会話で決まっていないかを確かめる** — 「残り」 は今の状態 (済んでいない・送っていない) から組みがちで、
  そうすると会話の中で扱いが出ていた件まで未決として戻り、 「残りもぜんぶやって」 で実行に回る (実測 = agent が「しなくてよい」 と勧めた件を残りに入れ、 実行しかけた)。 1 件ずつ:
  1. **会話を引く** — その件についての user の言葉と、 agent の推奨とその後の user の反応を探す。 文脈圧縮の後は要約に残っていないことがあるので、 件の語で会話記録を引く (0.3 の道具)。
  2. **user が言葉で決めていた** → 残りに入れない。 決定として記録先 (その件の TODO など) に user の言葉のまま書く。
  3. **agent が勧め、 user が異を唱えずに次へ進んだ** → 推奨どおりに扱い、 残りには入れない。 報告では別枠に「推奨どおり〜 (違えば一言)」 と 1 行。
     記録には user の決定としてでなく「推奨・異論なし」 と書く (黙っていたことを user の言葉にしない)。
  4. **会話に出ていない** → 残りに入れる。 「残りを全部やって」 がかかるのはこの群だけ。
  - 予防 = 勧めた turn で、 その件の記録に推奨を書いておく (後の一覧を記録から組める)。 決定の書き方の一般則 = [`actor-attribution.md#decision-state-at-record-time`](actor-attribution.md#decision-state-at-record-time)。

## <a id="wrap-close"></a>締めて閉じる (`/wrap-close`) — 子を締め、 自分を締め、 窓を閉じる

`/wrap` は窓を閉じずに続ける途中の仕上げにも使う。 窓を閉じるつもりの締めは別の skill `/wrap-close` ([`../skills/wrap-close/SKILL.md`](../skills/wrap-close/SKILL.md)) で頼む = 閉じる意図は、 その skill を起動したことで示す (`/wrap` の中で毎回「閉じますか」 と聞かない)。
desktop app の窓 (子 session を起こし、 archive できる窓) の手順。 段の順は変えない = 子が正本に上げた知見を、 自分の締めの 0.5 で拾うため。

段に入る前に守ること 2 つ:

- <a id="wrap-close-keep-writing-lessons"></a>**本人が急いでいる・離席する・アカウントを切り替えるときも、 知見を正本に書く段は最後まで回す。** 締めを頼まれた turn の最初の返事で本人に返すのは 3 つ = 何が保存済みか、 今離れて失うものがあるか (無ければ「もう離れて大丈夫」 と言い切る)、 何が残っているか。 そのうえで、 子も自分も締めを手順の最後まで回す。 「引き継ぎに 1 行だけ残して止まって」 と子に頼まない = 引き継ぎの 1 行は、 正本を引く人の経路に無い (実測: 急がれた親が子の知見の書き込みを止めさせ、 後から正本に書き直した)。 <a id="wrap-close-own-corrections"></a>子の締めが全部済んでも、 この窓の締めはまだ済んでいない: 「締めた」「書き終えた」 と言う前に、 この窓で受けた user の訂正 (0.3 の表の 1 行目) を 1 件ずつ、 どの規則の文に入ったかと照らす (実測: 子の締めだけを見て終わったと言い、 本人にこの窓の締めを聞かれてから照らすと、 どの規則にも入っていない訂正が幾つも残っていた)。
- <a id="wrap-close-no-new-work"></a>**閉じると言われたら、 区切りを 1 つ決めて本人に言い、 その先の仕事を始めない。** 本人が締めの間に足した依頼は先に済ませ、 そのぶん締めが何分延びるかを、 受けた turn に言う。 区切りの後に見つかった直しは、 外へ出たもの (送った文・共有した手順書) に関わる分だけを当て、 残りは引き継ぎに書く (実測: 区切りの後の直しと検収の往復が重なり、 締めが延びた)。

1. <a id="wrap-close-children"></a>**子を締める**
   - 一覧は道具で出す (記憶で子を数えない): `python3 scripts/child-wrap-check.py --close-plan` (既定 = この窓)。
     子 (畳んでいない・切り離していない) を次の一手ごとに分け (畳む / wrap を頼む / 親の番 / 開いている依頼 / 待つ / 閉じない / 残す)、
     この窓が出して受け取っていない依頼 (閉じても残るか、 閉じる前に片づけるか) と、 この窓の背景の作業・push していない commit・手放していない宣言を並べる。
     <a id="close-plan-old-children"></a>子は、 何日さわられていないものでも全部並ぶ = app は、 この窓の archive で古い子も一緒に畳む (実測: 道具が最近さわられた子だけを並べていた間は、 並んだ分だけを閉じると ✅ が出て、 残りが確かめ無しに畳まれる形だった)。
     この窓自身の締めの進み (まだ回していない段・返事の知見の照合)、 この窓が引き受けてまだ提出していない依頼、 この窓が本人に出して答えの無い問いも、 同じ一覧に並ぶ。
   - <a id="wrap-close-swept-by-successor"></a>**別の窓が会話記録から締めを済ませた子** ([#delegated-sweep](#delegated-sweep)。 使用枠の上限で止まった窓を後継が継いだときなど): その締めの報告の「読んだ範囲」 が会話の全部で、 子の記録の最後の時刻が締めより前なのを、 子ごとに確かめてから畳む。 `archive_session` の門は子自身の wrap の記録を見るので 1 回目を止める = 出た理由を全部読み、 それが wrap の記録の無いことだけなら同じ操作で畳む。 後継の居ない係の子 (検収係など) が混じっていないかも数える = その子には wrap を頼む (実測: 担当には全部後継が居て、 検収係だけ誰も締めていなかった)。
   - **wrap を頼む** 子: 頼む前に子の model を読み、 wrap の model・effort を規則が決めていれば切り替える
     ([`multi-session-coordination.md#wrap-model-before-ask`](multi-session-coordination.md#wrap-model-before-ask)。 道具の行が値つきの手を出す)。
     道具が出す文で wrap skill を頼み、 同じ turn に `--wait` の見張りを出す。 見張りが終わった turn に照らし、 通った子を `archive_session` で畳む
     (頼み方・待ち方・断られたときの動き方の正本 = [`multi-session-coordination.md#tidy-after-child-turn-ends`](multi-session-coordination.md#tidy-after-child-turn-ends))。
   - **開いている依頼** の子: 提出なら検収する (受け取ると「wrap を頼む」 に移る)。 <a id="wrap-close-desk-last"></a>常駐の依頼 (窓を閉じるまで務める係 = 検収係・書記係) の子は**最後に畳む**: その前に、 この窓が出した依頼で提出の来たものをその係に受け取らせ、 やめる依頼はこの窓が取り下げる (段 3 の [#wrap-close-requests](#wrap-close-requests)。 係を先に畳むと、 受け取る手も取り下げる手も無くなる = 実測)。 同じ係の窓が 2 つ以上なら、 番号の大きい窓から先に畳み、 1 つ目を最後にする (1 つ目が既定の行き先で、 先に畳むと残りの行き先が無くなる。 番の残る依頼は、 畳む窓が自分で 1 つ目に渡してから = [`multi-session-coordination.md#second-window-when-heavy`](multi-session-coordination.md#second-window-when-heavy))。 `--close-plan` は、 係の役が受け取る依頼が開いている間 (提出済みも、 まだ作業中のものも)、 その子の行に「先に受け取らせる」 か「提出を待つか取り下げる」 を出す。 それから子に務めの submit を頼み、 この窓が受け取る
     (掲示板の道具は、 常駐の依頼の締めの提出だけを依頼元の窓の自分の `--session` で受け取らせる = [`../../ai-collaboration/board/CONTRACT.md#standing-request`](../../ai-collaboration/board/CONTRACT.md#standing-request)。 受け取り方は `--close-plan` が依頼ごとに出す)。 作業中なら待つ。
   - **閉じない・親の番・待つ・残す** の子は閉じない。 何を待っているかを道具の語のまま 1 行ずつ本人に伝える (「終えた」 の線は子の締めの規則のまま = 本人を待つ子・本人と話している途中の子は残す)。 親の番の子には答えを送ってから照らし直す。
   - この窓が起こした Codex の子も `--close-plan` に出る。 掲示板を同期し、一覧に出た完全 ID ごとに [Codex の道具](multi-session-coordination.md#codex-thread-close) の `check`、モデルを指定した `wrap`、`wait`、再 `check` の順に進む。 締めの記録と書き手の解放が確認できた子だけを `archive` し、`archived=true` を読み戻す。 archive 済みでも個別照合に保留理由があれば、親の一覧に残る。
   - <a id="wrap-close-unreachable-child"></a>子が別の機械に居る・`SendMessage` が届かない: 閉じずに、 何をしている子かを 1 行で本人に伝える (一覧の「受け取っていない依頼」 に担当と機械が出る)。
   - <a id="wrap-close-window-not-in-app"></a>desktop app の記録に無い窓 (Remote Control の窓など) では、 `--close-plan` が「この窓が見つからない」 と返す (道具は app の記録から窓と子を引く。 実測)。 そのときは段 1 と段 3 の確かめを手で回す = 子と依頼はその窓の会話で数え、 背景の作業は `scripts/lib/session_background_tasks.py self`、 push していない commit は触った repo ごとに `git rev-list --count @{u}..HEAD`、 掲示板で宣言した file は掲示板の `touching` で見る。 閉じる口の `wrap_up` が無い窓は、 段 3 の「使えなければ」 の口 (本人の「閉じて」 の後に `archive_session`) を使う。
2. <a id="wrap-close-self"></a>**自分を締める** — 段 1 に入った時に [まとめて回す 1 行](#sweep-in-one-run) を背景で打っておく (子の締めを待つ間に終わる)。 子の締めが済んだら、 この doc の 0〜5 をそのまま回す (`/wrap` と同じ手順。 道具のある段は、 回しておいた出力を 1 件ずつ決める)。 段 1 で残した子があっても締めは回す (締めの記録が残り、 閉じるかは段 3 が決める)。
   - 子を畳むこと・引き継ぎ書を書くことは、 この段の代わりにならない (実測: 指揮役の窓が、 子の締めと引き継ぎ書と返事の知見の照合だけをして「締めは全部済みました」 と伝え、 聞かれて初めて一部だったと言った)。 何が残っているかは記憶で答えず、 `--close-plan` の「この窓の締め」 の行を読む。
   - <a id="wrap-close-hand-over-rest"></a>**本人をこれ以上待たせられず、 段が残るときは、 残りを別の窓に渡して閉じる** = `python3 scripts/wrap-delegate-spec.py <id8> --out <file>` の依頼書を掲示板に出し ([#delegated-sweep](#delegated-sweep) = 渡した先が会話記録から最後まで回す)、 この窓で回していない段の名を返事に書く。 段が残るのに「締めは済みました」 とだけ書かない。
3. <a id="wrap-close-close"></a>**自分を閉じる**
   - 5 の [#stop-own-watches](#stop-own-watches) を「締めの後に畳まれる session」 の側で回して見張りを止め、 もう一度 `--close-plan` を回す。 ✅ (残した子・閉じると受け取る窓が無くなる依頼・引き受けたままの依頼・背景の作業・push していない commit が無く、 この窓の締めの段を回したか、 残りを別の窓に渡した) のときだけ閉じる。
   - **子を残したまま閉じない**: app はこの窓の archive で、 同じ作業木を共有する子と動いていない子を一緒に畳む (`archive_session` の tool の説明) = 本人を待つ子が wrap なしで畳まれる。 本人が子を残して窓を閉じると決めたら、 その子を `detach_session` で切り離してから閉じる (切り離した子は一緒に畳まれない)。
   - <a id="wrap-close-requests"></a>**閉じた後に受け取る窓・取り下げる窓が無くなる依頼が残るなら閉じない** (検収役がこの窓そのものの依頼と、 この窓が受け取る常駐の依頼の締めの提出)。 常駐の依頼は段 1 で受け取ってから閉じる。 <a id="wrap-close-requester-is-reviewer"></a>検収係の居る窓で、 この窓自身が検収役になっている依頼に提出が来ていたら、 閉じる前に、 この窓から `handover --role reviewer --to-session <検収係の役 id>` で検収役を渡し、 検収係に受け取らせる (実測: そのままでは、 依頼元の窓の受け取りは「検収係が受け取る」 と止まり、 検収係の受け取りは「今の検収役でない」 と止まって、 どちらの窓も受け取れなかった。 渡した後は、 検収係の番になった)。 検収役が役 id か別の窓の依頼は窓を越えて残る (役 id は窓より長く残る宛先 = [`../../ai-collaboration/board/CONTRACT.md#request-and-receipt-workflow-v2`](../../ai-collaboration/board/CONTRACT.md#request-and-receipt-workflow-v2)) = 続けるものは引き継ぎとして締めの報告に書き、 やめるものは依頼元のこの窓が取り下げる (提出・問い・生きた引き受けの無い依頼だけ、 理由つき = [`../../ai-collaboration/board/CONTRACT.md#requester-withdraw`](../../ai-collaboration/board/CONTRACT.md#requester-withdraw)。 打ち方は `--close-plan` が依頼ごとに出す)。 窓が終わった後に道具が閉じそこねた依頼を片づける環境でも、 それは窓が受け取らずに終わったときの後始末で、 受け取らずに閉じる理由にしない。
   - 窓の登録 (指揮所・係の登録を持つ環境) の畳み方は、 個人層の同名の skill が持つ。
   - <a id="wrap-close-button"></a>**閉じる口**: この turn の最後の `wrap_up` に、 問い (`ask`、 例「この窓を閉じますか？」) と app の `archive` の action を一緒に出す (押すのは本人)。
     `ask` が無いと箱もボタンも出ない (実測: `actions` だけを渡すと、 結果は「箱には ask と actions の 1 つ以上が要る」 と言い、 ボタンは出なかった。 同じ turn に `wrap_up` は 2 回呼べない = 最初の 1 回に `ask` を入れる)。
     この問いは閉じる口の箱の文で、 `/wrap` の中で閉じるかを毎回聞く形ではない (閉じる意図は `/wrap-close` を起動したことで示されている)。
     `archive` の action が今は使えない窓では、 `wrap_up` は問いごと断る (実測: "archive does not hold right now" = 箱が出ない)。 そのときは action を外し、 返事のボタン (`label` だけ、 例「閉じて」) と同じ `ask` で呼び直す (断られた呼び出しは 1 回に数えない)。
     それでも箱が出なければ、 返事に「閉じるなら、 この窓で『閉じて』 と一言」 と書いて turn を終え、
     本人がそう言った次の turn に、 その turn の最後の呼び出しとして `archive_session` に `"self"` を渡す (会話はその結果で終わる = 報告は前の turn に書いておく)。
     どちらの口も本人の操作か本人の言葉を経る (auto mode では `archive_session` が確認を出さずに通ることがある = 本人の言葉の前に打たない)。
     <a id="wrap-close-button-measured"></a>実測 (閉じる口を出した窓を会話記録と app の記録で照らした): `archive` の action は、 締めと push が済んだ窓でも断られるほうが多く、 そのときの主な口は返事のボタン「閉じて」 になる (押すと本人の「閉じて」 が届き、 次の turn の `archive_session` で窓は閉じた)。
     `"self"` の archive は打った所で会話が切れ、 記録の最後は「[Request interrupted by user for tool use]」 か「The user doesn't want to proceed with this tool use」 になる = 本人が断った印ではない (窓は archive 済みになっていた)。 閉じたかは、 この行でなく app の記録の `isArchived` で読む。
   - 閉じない理由が残ったら閉じる口を出さない。 理由を道具の語のまま本人に書く。

Codex は段 1 で上の Codex の子の照合を使う。締めるモデルを指定しているときは [同じチャットのモデル切替](#codex-wrap-model) を入口にする。本人が閉じることも頼み、段 3 の残件確認が通ったら、アプリに `set_thread_archived` がある場合はこのチャットを archive する。<a id="codex-wrap-note-before-archive"></a>archive の直前に、掲示板の元の依頼へ `締めの記録:` で始まる note を 1 本書く (何を移し・push したかを 1 文)。自分を archive すると締めの turn が終わらないまま切れ、閉じる道具 ([`scripts/codex-thread-close.py`](../scripts/codex-thread-close.py) の `WRAP_NOTE_HEAD`) はこの note をその thread の wrap の記録と読む (実測: 自分を archive した 3 つの窓が、どれも「wrap の記録が無い」 と読まれた)。操作が使えない場合は締めの結果を報告して本人に閉じてもらう。

掲示板が割り当てた Codex の作業窓では、締めの turn で[掲示板の締めの照合](../../ai-collaboration/board/CONTRACT.md#codex-worker-wrap-readiness)を打ち、この窓に残る担当 (相談待ち・検収待ち・次に動く検収役) を読む。残りがあっても、照合が読めなくても、締めは止めない = 担当と検収はそのまま持ち、一覧を締めの報告に並べる (Claude の窓の `/wrap` と同じ)。止まるのは窓を閉じる段だけ。<a id="codex-wrap-own-turn"></a>`/wrap-close` で、照合が挙げた依頼で次に動くのがこの窓なら (引き受けが切れた依頼の出し直し・この窓が検収役の提出の受け取り・閉じた後も続く依頼の検収役の handover)、照合の文が出す次の一手を閉じる前に自分で打つ (本人の `/wrap-close` がその指示。「次の手番はこの窓です」 と書いて止まらない = 実測: そう書いた窓が本人の 2 度の問いの間も動かなかった)。

## <a id="personal-skill"></a>`/wrap` skill — 誰でも使える版と、 個人の値

- claude-config は誰でも使える `/wrap` を [`../skills/wrap/SKILL.md`](../skills/wrap/SKILL.md) に持つ (本文 = 「この doc を 0 から 5 まで順に」 + 誰にでも同じ値 + [#upstream-pr](#upstream-pr))。
  配線 = [`../scripts/install-shared-skills.sh`](../scripts/install-shared-skills.sh) (Claude Code の `~/.claude/skills/` と Codex の `~/.codex/skills/` に置く。 macOS・Linux は symlink、 Windows は copy で、 元が変われば作り直す)。
  呼ぶのは `setup.sh`・pull の post-merge・個人層の session 開始の bootstrap (どれも [`../scripts/sync-hook-settings.sh`](../scripts/sync-hook-settings.sh) 経由) と Codex の [`../scripts/setup-codex.sh`](../scripts/setup-codex.sh) = 人が覚えて入れる手順は無い
- 個人層に同名の skill (`~/.claude/skills/wrap`、 Codex は個人層の `codex/skills.json` の宣言) を置くと、 そちらが起動する (配線の script は個人層・本人の skill を置き換えない)。
  その skill の本文は「手順の正本 = 誰でも使える版 (`skills/wrap/SKILL.md`) → この doc」 を指す 1 行と、 その人に固有の値だけを持つ:
  個人層の道具の path と引数 (どの掲示板・どの thread で宣言するか、 file 受け渡しの道具、 生成索引の生成器、 正本の登録簿)、 本人の決めごとのうち一般形を持たないもの (言葉のまま、 日付つき)。
  個人層の置き場所の一覧は持たない (= 1 の冒頭どおり入口から辿る)。
- `/wrap-close` ([`../skills/wrap-close/SKILL.md`](../skills/wrap-close/SKILL.md)) も同じ分け方 (誰でも使える版 = [#wrap-close](#wrap-close) を順に、 個人層の同名の skill = その人の窓の登録の畳み方と値だけ)。
- 手順そのものを skill に写さない (2 か所が食い違う)。 手順を直すときはこの doc を直す。 個人の決めごとが誰にでも効く一般形を持つなら、 一般形をこの doc に置いて skill からは消す
  (本人が skill に置くよう言った言葉は残す)。 OS ごとの罠・Codex の入口と読み替え・合成 file の作り直しも 0.9 / 0.95 が持つ = skill に書かない。

## <a id="upstream-pr"></a>claude-config への改善案は PR で出す

1 の表で層1 (claude-config) に置くと決めたもの (誰にでも効く手順・道具の壊れ方・規約の穴・雛形の不足) は、 手元 (個人層・作業 repo) だけに置かず claude-config に入れる。
push できない人は fork から PR を出す。 流れ (準備・漏洩の検査・出す・手元を戻す) と確認の取り方の正本 = [`upstream-pr.md`](upstream-pr.md)、 道具 = `scripts/upstream-pr.py`。 push できる人 (所有者) は fork せず [4](#commit) の規則で直接 commit する。 締めで決めるのは次の 3 つ:

1. **何を上げるか** — 1 の ⚠️ の境界 (識別子・本人や第三者の活動の事実・未公開の中身・個人の path) を 1 文ずつ当て、 一般形にする。 なぜ気づいたか (個人の事例) は自分の個人層・作業 repo の記録に残す
2. **確認は締めの最後の 1 問** — その締めで出す PR を全部 `prepare` まで済ませ、 並べて 1 回だけ聞いてから出す ([`upstream-pr.md#ask-once`](upstream-pr.md#ask-once))。 PR ごとには聞かず、 聞かずに出しもしない。 保護された file (規則・検査・hook・設定) は、 B に当たらない変更について [#protected-files-need-ruling](#protected-files-need-ruling) のとおり本人の裁定を先に取る
3. **報告** — 出した PR の link と要約を最終 message に書く。 答えが無いまま締めるなら、 準備した branch が残っていることを書く
