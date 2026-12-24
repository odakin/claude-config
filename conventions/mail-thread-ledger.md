<!-- doc-meta
when: mail を YAML の台帳に記録する道具を入れる・使うとき + 既存の台帳に「読んだ位置」 の印を機械で足すとき + 未記録の返事を見張る検出器と記録の道具が同じ id を別々に読んでいると気づいたとき + 本文が「詳細は添付」 の便・添付つきの便を記録するとき、 暗号化 zip のパスワードが別便のとき (#attachment-substance) + 本文に回答フォームのリンクのある便を記録するとき (#forms-behind-link)
category: mail
summary: mail の記録は thread 1 つに entry 1 つ、 id は道具 (scripts/record-reply.py) だけが書き、 読んだ位置の印 recorded_upto と索引 messages[] で「どこまで記録したか」 を明示する。 台帳の形 (索引の名前は相手 = 自分発は宛先、 下書きは message でない)・手順 (dry-run → --apply、 --check、 --migrate は message として記録した id だけ、 --relabel で索引を今の規則に引き直す)・失敗の向き (再 parse で戻す / 引けない thread を未記録に倒さない / cache は移行専用)・添付の中身を記録に入れる規則 (記録の turn で開いて保存し当日の事実を要約へ、 --apply は保存先か保存しない理由を求める、 暗号化 zip はパスワードの便を見張る、 近い予定の前に保存していない添付を出す網)・本文のフォームを読むまで記録できない止め・shim の作り方。
-->
# mail の記録台帳 — thread 単位の entry と、 読んだ位置の印

原理は [`email-surface-pattern.md#single-writer-thread-cursor`](email-surface-pattern.md#single-writer-thread-cursor) (書き手を道具 1 つにする)。 本 doc はその道具の**台帳の形・手順・失敗の向き・導入**の正本。 実装 = [`scripts/record-reply.py`](../scripts/record-reply.py) (engine)、 kernel = [`scripts/lib/recorded_ids.py`](../scripts/lib/recorded_ids.py) (記録済み id の書式) / [`scripts/lib/todo_thread_links.py`](../scripts/lib/todo_thread_links.py) (項目 → thread の link) / [`scripts/lib/gmail_read.py`](../scripts/lib/gmail_read.py) (Gmail の読み)。 個人の台帳の場所・account・自分の address は下の層の shim が渡す (engine に個人の値は無い)。

## <a id="schema"></a>1. 台帳の形

台帳 = `<root>/<ledger>/inbox/<YYYY-MM>.yaml` (mail の entry の列) と `<root>/<ledger>/todo/<id>.yaml` (1 entry 1 file。 旧 `<root>/<ledger>/TODO.yaml` が残っていればそれも読む、 読み方 = `scripts/lib/todo_ledger.py`) (項目の列)。 複数の台帳を 1 つの道具が読む (= 「1 つの台帳だけ grep して未記録と誤る」 を design-out)。

entry (`record-reply.py --schema` が出す 1 例が正本。 既存の house style の**部分集合** = 既存の読み手が今のまま読める):

| field | 意味 | 誰が書くか |
|---|---|---|
| `id` | `<記録した最初の message の日付>-<相手 / 用件>-<received \| sent>` | 道具 (中央の語は `--slug`) |
| `subject` / `from` / `to` / `cc` / `account` / `received` or `sent` | 最初に記録した message の素性 | 道具 |
| `threadId` / `messageId` | thread と最初の message (互換のため残す) | 道具 |
| `recorded_upto` | `"messageId:<hex> (<YYYY-MM-DD HH:MM>)"` = **読んだ位置の印**。 索引の最新と一致 | 道具だけ |
| `messages` | 1 通 1 行 `"mid:<hex> <日時> ← <差出人>"` / `"mid:<hex> <日時> → <宛先>"` = **機械が書く索引**。 名前は常に**相手** (← 相手発 = 差出人 / → 自分発 = 宛先。 自分を除いた最初の宛先 + ` +N`、 To が自分だけなら Cc → Bcc)。 本文・snippet は書かない。 下書き (Gmail の DRAFT) は message ではない = 載せない | 道具だけ |
| `category` | message の素性 (received / sent)。 案件の状態は項目側 | 道具 (既存 entry は触らない) |
| `related_todo` | 結ぶ項目の id (裸) | 道具 (無ければ足す) |
| `attachments` | この記録で入った message の添付を保存したか (`保存済み: <名前> → <保存先>` / `保存しない (<理由>): <名前>` / 暗号化 zip を開いていなければ `(暗号化 zip・未展開 …)` が付く / 無人の書き手が開かずに記録したら `未保存 (<理由>): <名前>`)。 `<保存先>` は後で誰でも開ける path (repo からの path。 一時の worktree の dir を渡しても、 道具が本体の clone の同じ path に直して書く)。 書式と状態の読み方 = [`scripts/lib/attachment_record.py`](../scripts/lib/attachment_record.py)、 規則 = [#attachment-substance](#attachment-substance) | 道具 (`--attachments-saved` / `--attachments-skip` / `--attachments-pending` の結果。 人が書いた値の後ろに足す) |
| `forms` | この記録で入った、 相手の便の本文に在る Google フォームを読んだか (`読んだ: <URL> → <様式の在り処、 無ければ「様式は無い」>` / `読まない (<理由>): <URL>` / 無人の書き手が開かずに記録したら `未読 (<理由>): <URL>`)。 フォームが無ければ欄を書かない。 書式と状態の読み方 = [`scripts/lib/form_links.py`](../scripts/lib/form_links.py)、 規則 = [#forms-behind-link](#forms-behind-link) | 道具 (`--forms-read` / `--forms-skip` / `--forms-pending` の結果。 前の値の後ろに足す) |
| `summary` | 3 行まで。 事実の正本 (金額・日付・決定) は書かず pointer だけ。 新規 entry を `--summary` 無しで作ると印 `(summary not written)` が入る = 道具がそう知らせる。 印だけの要約は後から同じ道具の `--summary` で埋まる (中身のある要約は道具が変えない = 手で直す) | 人 / agent (道具に渡す) |

印と索引の値は harvester の契約の中の書式 (`messageId:` / `mid:` 接頭辞) で書く = 読み手を変えない。 道具の出力の形は harvester の fixture に載せて固定する。

<a id="non-mail-records"></a>mail でない message (チャットの記録など、 道具が引けない id) は `messages` / `recorded_upto` に書かない。 id を残すなら別の field 名 (例 `discord_messages`) に書く。 索引の形を手で真似て `messages` だけを書いた entry は、 `--check` が「片方だけ」 と出す (実測 = チャットの記録と、 道具の home entry とは別に手で索引を書いた mail の記録)。

項目側 (TODO): `status_context` = 現在地の 1 欄 (道具が `"<日付> <相手> の返事 (<件名>) → 次: <一手>"` の形で**上書き**、 template は shim が渡す。 template は記録した最新の message の向きと「返事か」 で 4 つから選ぶ = 相手発の返事 `--ctx-reply` / 相手発で返事でない `--ctx-new-in` / 自分発の返信 `--ctx-sent` / 自分発で返信でない `--ctx-new-out`。 「返事か」 = 件名の先頭が転送 (`Fwd:` / `Fw:` / `転送:`、 ML の `[tag]` の後も) でなく、 thread のそれより前に反対側の message が在るか。 新規の送信・追送・転送を「返信」 と書かない。 較正 = 台帳の全索引行を Gmail の header と突き合わせた実測で、 In-Reply-To は送信の道具が付けない / 道具に渡した直前の自分の mail を指すので使えず、 参加者 〔宛先が前に書いたか〕 は ML 宛ての返信を外す)、 `updated` = 今日、 `--status` があれば `status` (enum は shim が渡す)、 `email_ref` が無ければ `"threadId:<id>"` の 1 行。 notes には決定・事実・根拠だけを書き、 日付つきの進捗行を足さない (= 台帳が log になって肥大しない。 履歴は版管理)。

## <a id="procedure"></a>2. 手順

1. **dry-run** (既定): `record-reply.py <項目 id | threadId | messageId | entry id>` → thread の全 message を「この entry に在る / 他所で記録済み / 未記録」 に分けて出し、 未記録の本文 (引用行を除く) と書く予定の差分を見せる。 項目 → thread は 3 経路 (cross_ref の inbox 参照 / email_ref / related_todo の逆引き) を読み、 `--closed-status <閉じた status>` を渡せば 4 つめ = 引き継ぎ (その項目へ現在地で「続きは <id> へ」 と渡して閉じた項目の thread) も読む。 子の項目を文で閉じた後に同じ thread へ返事が来ると、 子に結ばれていた thread はどの開いた項目にも結ばれず、 親を target にしても辿れなかった (実測) = 見張り (未記録の返事の検出器) と同じ辺を記録の道具も辿る ([`../docs/convention-design-principles.md#prose-handover-is-not-an-edge`](../docs/convention-design-principles.md#prose-handover-is-not-an-edge))。
   - <a id="same-sender-unrecorded"></a>`--same-sender-days N` (shim が渡す) を渡すと、 dry-run と `--apply` の両方に、 記録する thread の相手 (相手発の From、 無ければ自分の送信の宛先) から届いて台帳に messageId の無い受信を、 同じ account の受信箱 N 日で「🔎 同じ差出人の未記録 M 通: 件名…」 と出す (知らせるだけ・書かない。 照合 = [`../scripts/lib/same_sender.py`](../scripts/lib/same_sender.py) = 組織は domain、 大学・公の機関・無料のメール・`--same-sender-own-domain` の所属は address だけ)。 相手を扱う turn は同じ相手の隣の便を読む最も安い機会 (実測: 相手の 1 通を記録して返事を送った turn に、 同じ差出人の未記録の一斉の依頼・催促が何通も残っていた = [`../docs/convention-design-principles.md#broadcast-obligation-blind-spot`](../docs/convention-design-principles.md#broadcast-obligation-blind-spot))
2. **--apply**: 台帳の月 file の home entry (結ぶ項目に link する最新の entry) に足す or 新規に作る (`--slug` か `--id`)、 結ぶ項目の現在地を `--next` で上書き。 書くのはこの 2 file だけ。 案件の正本・calendar・mail の label / 既読は書かない。
   - ⚠️ `--next` は現在地の欄を丸ごと置き換える = **台帳を pull した後の dry-run が出す「今の現在地」 を読んでから組む**。 pull の前に見た現在地から組むと、 並列の session がその間に足した手順を消す (実測)。 消したら、 その場で新旧を合わせた 1 欄に書き直す
   - <a id="context-replaces-key"></a>**読んだ印を機械で求める** (`--require-replaces on`、 shim が渡す): 現在地のある項目を書く `--apply` は、 dry-run が見せる「上書きの鍵 = `--replaces <8 桁>`」 を要る。 鍵が無い・読んだ後に現在地が変わった = 書かずに exit 1 で、 ✗ の 1 行に今の現在地を全文出す。 上の ⚠️ の文だけでは止まらなかった (実測 = 別件の返事を記録した session が、 以前の記憶から `--next` を書いて dry-run を飛ばし、 出力も ✓ / ✗ の行だけに絞った。 先に別の session が記録した「相手の問い = こちらの番」 が消え、 項目は「相手の返事待ち」 に見え続けた)。 自分が今立てた項目だけを書く無人の呼び手は、 自分の書いた現在地から鍵を作って渡す (一般形 = [`../docs/convention-design-principles.md#overwrite-needs-read-token`](../docs/convention-design-principles.md#overwrite-needs-read-token))。 **同じ欄を書く別の道具にも同じ印を入れる**: [`../scripts/yaml-set-top-keys.py`](../scripts/yaml-set-top-keys.py) は、 台帳の repo の `.gitattributes` に `todo/*.yaml yaml-set-guard=status_context` と宣言すると、 その欄を旧い値を含まない値で置き換える `--set` (と `--set-literal` / `--drop`) に `--replaces status_context=<8 桁>` を求める (鍵の式は本道具と同じ = どちらの dry-run の鍵も通る。 実測 = 本道具に印を入れた後、 同じ形の上書きが `yaml-set-top-keys.py --set` の経路で起きた)。 気づく面 = [`../scripts/todo-changed-since-touch.py`](../scripts/todo-changed-since-touch.py) (PreToolUse hook の engine): 項目に触る瞬間に、 その session が最後に触った後に入った別の書き手の commit と、 結ばれた thread に届いた相手の message を 1 回出す
3. **--check**: 全 entry の印と索引の整合 (印の id が索引にある / 印 = 索引の最新 / 日付順 / round-trip)。 `印 ≠ 最新` は loud に出る側の失敗 (silent な抑制ではない)。
4. **--migrate <ledger>** (既存分): 印と索引を**追記**する。 索引に書くのは entry が **message として**記録した id (top-level messageId ∪ 全 string の `messageId:` / `mid:`) と一致する message だけ。 threadId と同値の root message は載せない (threadId は thread の記録であって root を読んだ記録ではない。 載せると message 専用の読み手の集合が変わる = 実測)。 散文は 1 字も変えず、 threadId / related_todo も足さない。 `--remigrate` は印のある entry の規則に外れる root の行だけ外す。 移行の前後で読み手の出力が変わらないことを実データで確かめてから commit する。
5. **--relabel <ledger>** (索引の書き方を変えたとき): 既存の索引の向きと相手を今の規則で Gmail から引き直す。 id と日時は元の行のまま、 下書きを記録していた行は外して印が指していれば残る最新の行へ戻す。 Gmail に無い id の行・並列 session が書いた直後の行はそのまま。 索引と印以外の field は変えない (再 parse で検証)。 冪等、 cache を使わない (下書きが後で送られたことを隠すため)。 索引の名前は id から毎回引き直せる = 規則を変えたらもう一度流せばよい。

## <a id="failure-modes"></a>3. 失敗の向き

- **書いた後に再 parse して検証、 外れたら元の text に戻す** (entry 数 / 対象 entry の field / round-trip = 書いた id が harvester で拾われる)。 exit 3 = 検査不能・故障、 exit 1 = 違反 (enum 外・id 未定・項目が無い) と分ける ([`#failure-exit-equals-violation-exit`](../docs/convention-design-principles.md#failure-exit-equals-violation-exit))。
- **項目を手で作ってから記録するときは、 項目に `email_ref` を書かない** (道具が `"threadId:<id>"` で書く)。 記録済みの集計は台帳と項目の両方から ID を拾うので、 先に項目へ messageId を書くとその message は「他所で記録済み」 に入るが、 `--apply` では home entry の作成・更新と索引への反映の対象になる (実測)。
- **引けない thread は「未記録」 に倒さない** (auth / 404 / 一時失敗は「引けなかった」 と出す)。 項目の `email_ref` が返信の messageId だと threads.get は 404 になる = messages.get で本当の thread を引き直す。
- **ID の読み手は正規化済みの文字列を受け取る**。`email_ref` から thread と message の候補を読むときは [`recorded_ids.py`](../scripts/lib/recorded_ids.py) の `harvest_text`、thread だけなら `harvest_thread_ids` を使う。正規表現を直接 `findall()` した返り値を Gmail や逆引きの key に渡さない (一般則 = [`multipath-key-normalization`](data-pipeline-automation.md#multipath-key-normalization))。
- <a id="drafts-are-not-messages"></a>**下書きは message ではない**: threads.get は未送信の下書きも thread の message として返す。 除かないと、 記録の道具は下書きを「自分が送った」 と書き、 返事を見張る検出器は「最後は自分発 = 返事済み」 と読んで相手の未返信の mail を隠す (実測 = 下書きのまま止まった返信が記録済みになっていた)。 除くのは読む部品 1 か所 (`lib/gmail_read.normalize_messages`、 既定) = 同じ部品を使う検出器にも効く。 下書きかを見たい呼び手 (`--relabel`) だけ `include_drafts=True`。
- <a id="thread-field-only-ids"></a>**`threadId` 欄に文を書かない** — 読み手は欄の文字列から hex を全部拾うので、 「<id> とは別」 のような否定の文に書いた id も、 その thread の entry として結ばれる (実測: 別の案件の相手の問いが、 無関係な項目の「こちらの返事待ち」 に出続けた)。 注記は行末の YAML comment に書く (comment は読み手に届かない)。
- <a id="handover-pulls-long-thread"></a>**閉じた項目の現在地に別の項目の id を書くと、 渡し先と読まれて子の thread が全部そちらに付く** — 判定は文の語を見ないので、 別件・次の回・来年度の項目を参考に名指しただけの id でも渡る。 用件をまたいで使う長い thread が付くと、 その thread の最後の問いが渡し先の「こちらの返事待ち」 に、 別の用件の通知が渡し先の新着に出る (実測)。 **閉じた項目の現在地には続きの項目の id だけを書き、 関連は `cross_ref` に書く**。 渡ってしまった後で id を外すときは、 記録の道具がその引き継ぎを辿って thread の entry に書き足した結び (`related_todo`) も外す = 残すと逆引きで渡り続ける (実測)。 渡り先が本当の続きで、 問いに別の経路で答え済みなら、 渡し先の項目に `waiting_party: false` と理由を書く (新しい返事は未記録の見張りが別に拾う)。
- **cache は移行の一括読み専用**。 通常の記録は毎回 Gmail を引く (古い cache が並列 session の新着を隠す)。 移行でも entry が知っている id が cache の thread に無ければ引き直す。
- **並列 session と同じ file を触る**: 書く直前に file を読み直し、 commit は path 指定 (`git commit -- <path>`)。 ⚠️ 相手が path 指定で commit しても、 作業ツリーにあった自分の差分ごと入る ([`multi-session-coordination.md#staging-window-race`](multi-session-coordination.md#staging-window-race)) = 移行のような大きな差分は短い窓で書いて即 commit する。
- <a id="ledger-rebase-conflict"></a>**台帳の rebase 衝突は upstream 側を取って記録の道具を回し直す** — 暗号化した台帳は conflict marker が読めず、 手で混ぜられない。 `git checkout --ours <台帳>` (rebase の中の ours は upstream 側、 theirs が自分の commit) → 記録の道具を、 項目の現在地を二重に書かない形で回し直す → `git add` → `git rebase --continue`。 push の前に自分の commit の diff を読み、 自分の行だけかを確かめる。 道具が毎回 Gmail から引き直す作りなら、 回し直しで記録は失われない (実測)。
- **label を書く側の展開範囲は狭く保つ**: 記録済み id の読み手 (検出器) は全 string を読んでよいが、 mail に label を書く同期 script は id を持つ field だけを読む。 散文の引用まで thread 展開すると open 項目が引いた thread が全部「処理中」 になる (実測)。

## <a id="attachment-substance"></a>4. 添付の中身を記録に入れる

本文が「詳細は添付」「別紙のとおり」 の便は、 中身が添付にしか無い。 **記録する turn で添付を開いて保存し、 当日に要る事実を要約に書く** (持ち物・服装・集合の時刻と場所・自分の担当と終わる時刻・提出物と締切)。 「添付にある」「添付を参照」 と書いた要約は記録ではない: 後で事実を尋ねられたとき、 記録を探しても答えが出ず、 その場で添付を開くことになる (実測)。 予定に効く事実は、 同じ turn で予定の説明欄にも書く (書く項目は個人層の予定の規則が決める)。 <a id="missing-item-becomes-a-task"></a>**要ると分かった物が手元に無いときは、 記録や予定から消さず「手元に無い」 と書き、 手に入れる用事 (期限つき) に変える**: 無いと分かった物ほど、 当日までにすることが残っている (実測: 予定に書いた持ち物の行が、 物が無いと分かった後の説明欄の書き直しで消え、 探す用事も立たず、 当日に無いと気づいた。 予定を直す道具には説明欄を丸ごと置き換えるものがある = 直す前の行を残したかを見る)。

- **道具の止め**: `record-reply.py` の dry-run は、 この記録で入る message の添付を名前・大きさ・暗号化 zip か (zip を読むだけで保存しない) で一覧し、 保存の command (shim が `--attachment-save-hint` で渡す) を出す。 `--apply` は **`--attachments-saved <dir>`** (添付の名前が全部その dir に在ることを確かめる) か **`--attachments-skip '<理由>'`** が無いと止まる (添付を開かない決まりの無人の書き手の口は別 = [#unattended-pending](#unattended-pending))。 結果は entry の `attachments:` に書く (§1 の表)。 署名の画像のような本文に埋めた画像 (Content-ID を持ち inline の image) は添付に数えない (`lib/gmail_read.attachment_parts`)。 止めを道具に置くのは、 規則の文だけでは記録の turn に添付が目に入らないため (dry-run が添付を見せていなかった)。 **照らし方** = 道具はまず名前で照らし、 名前で見つからない添付は Gmail から読んだ中身の sha256 を保存先の直下の file と照らす (`lib/attachment_record.locate_in_dir`)。 名前を付け替えて保存した添付はこれで見つかり、 道具が `attachments:` に「`保存済み: <届いた名前> → <保存先> (<届いた名前> は <保存した名前> の名で)`」 と書く (実測: 付け替えた名前で保存した添付を名前だけの照合が「無い」 と断り、 記録の turn が `--attachments-skip` の理由に「保存済み」 と書いて通した = 欄の状態と文が食い違った)。 <a id="same-name-as-sent-file"></a>**名前で当たった file は中身を照らさない** = 返事の添付がこちらの送った file と同じ名前で (相手が記入して返した様式など)、 送った元の file が在る dir を `--attachments-saved` に渡すと、 返事の版を別の名前で同じ dir に置いていても、 道具は送った元の file を「保存済み」 と結ぶ (実測: 記入して返された様式のスキャンを送った様式の隣に置き、 dry-run の `attachments:` の行が送った様式を指した)。 返事の版は送った元の file の無い dir に置いて渡す (名前で当たらず、 中身で照らされる)。 `--apply` の前に、 dry-run の「保存済み: … → …」 の行が返事の版の file を指すかを読む。 **`--attachments-skip` の理由に「保存済み」 と書かない** (状態が「保存しない」 と読まれる)。 zip を展開して中身だけを置いたとき (zip そのものが保存先に無い) は中身でも照らせない = 同じ file かを確かめてから `attachments:` に手で同じ形で書く (実測: 既に保存してあった添付は、 改名か展開で全部が元の名前と違い、 名前の検索では 1 件も見つからなかった)。
- <a id="name-and-size-is-not-identity"></a>**手元の file を過去の便の添付として記録に結ぶとき、 名前と大きさの一致を「同じ中身」 と書かない** — 読む道具が出す「名前と KB」 を手元の file のバイト数 ÷ 1024 と比べれば、 候補は落とし直さずにほぼ絞れる (実測) が、 返信用の様式では、 届いた版と記入した版が同じ名前・同じ大きさで残ることがある (実測: 古い `.doc` で、 中身の違う 2 つのバイト数が同じだった)。 記録には「名前と大きさで照合」 と、 確かめた範囲を書く。 様式は、 届いた版か記入した版かを sha256 で決める (道具は名前で当たると中身を照らさない = [#same-name-as-sent-file](#same-name-as-sent-file)。 届いた版の sha256 の記録と比べるか、 名前の当たらない dir に置いて道具に照らさせる)。
- **暗号化 zip**: パスワードは別便で来る。 未着なら、 パスワードの便を見張る (結ぶ項目に見張りの query を立てる = 個人層の項目の書式) を同じ turn で立て、 届いた turn で開く。 保存先に zip の中身が無いと、 道具は `attachments:` に「未展開」 と書き、 下の網が出し続ける。 開いたら要約と `attachments:` を直す。
- <a id="unattended-pending"></a>**添付を開かない決まりの無人の書き手** (読んだ mail を記録する定期の当番など): `--attachments-pending '<理由>'` で記録する = `attachments:` に「`未保存 (<理由>): <名前>`」 と書き、 下の網が、 拾った人が開いて直すまで出し続ける。 無人の書き手に `--attachments-skip` を渡さない (「保存しない」 は決めた印 = 網から外れ、 誰も開かなかったことが見えなくなる)。 添付の有無は道具が見るので、 無人の書き手はこの口を毎回渡す (添付の無い便では何も書かれない)。 拾った人は添付を開いて保存し、 「未保存 …」 の部分を「保存済み: …」 か「保存しない (…): …」 に書き直す (記録済みの message は道具が数え直さない = 手で直す)。 **記録の道具に新しい止めや必須の引数を足す turn で、 無人の呼び手を探して一緒に直す** (実測: 添付の止めを足した後、 無人の当番は添付つきの便の記録に毎回失敗した。 呼び手の試験の組み方 = [`hook-authoring.md#stub-hides-contract-change`](hook-authoring.md#stub-hides-contract-change)、 落ちた理由の出し方 = [`scheduled-tasks.md#failure-reason-line`](scheduled-tasks.md#failure-reason-line)、 続けて落ちた便を一覧に出す = [`#per-item-failure-count`](scheduled-tasks.md#per-item-failure-count))。
- **取り込む前の検査**: 添付はネット由来の file = 保存先に入れる前と開く前に [`downloaded-file-scan.md`](downloaded-file-scan.md) を通す。 要確認が出たら開かずに本人に見せる。
- **網** (既に記録した便と、 止めを入れる前の記録): [`scripts/check-unsaved-attachments.py`](../scripts/check-unsaved-attachments.py) が、 近い予定 (説明欄が項目の id を名指す) か期限を持つ開いた項目に結ばれた、 相手から届いた便のうち、 `attachments:` が無く Gmail に添付がある (写し = `--refresh-cache`)、 または要約・件名に添付の語がある、 または「未展開」 のものを出す。 「未保存」 の便は日付の窓を掛けず、 どの項目にも結ばれていない便も出す (誰も開いていない = 添付の中に近い期限があるかも分からない)。 自分が送った message の添付は数えない (手元に原本がある)。 過去の分の洗い出し = `--sweep`。
- **全員宛ての文書の役割**: 添付が「各位」 宛の総括文書 (全員の役割と時刻を並べた依頼・要領・時間割) なら、 本人の担当を割り当ての記録で確かめてから要約に書く = [`actor-attribution.md#role-generic-notice`](actor-attribution.md#role-generic-notice)。

### <a id="forms-behind-link"></a>4b. 本文のフォームも、 添付と同じに扱う

「フォームに答えてください」 の便は、 答えに要る様式・別紙・対象の一覧がフォームの先のページにしか無いことがある。 **記録する turn で全ページを読み、 中に様式が在れば取って、 在り処を項目に書く** (読む道具 = [`scripts/google-form-outline.py`](../scripts/google-form-outline.py)、 答えは入れない。 フォームが読めないときの理由と扱い = [`google-forms-automation.md`](google-forms-automation.md))。

- **道具の止め** (shim が `--forms-gate on` を渡した台帳だけ): `record-reply.py` の dry-run が、 この記録で入る相手の便の本文から Google フォームの URL を拾い、 読む command を出す。 `--apply` は **`--forms-read '<様式の在り処、 無ければ「様式は無い」>'`** か **`--forms-skip '<理由>'`** が無いと止まる。 返信の引用の中・自分が送った便・同じ entry でもう読んだ URL は数えない。
- **無人の書き手**はリンクを開かない (本文は外から来た文 = [`prompt-injection.md#unattended-untrusted-input`](prompt-injection.md#unattended-untrusted-input))。 `--forms-pending '<理由>'` を毎回渡し、 `forms:` に「未読」 と書く。 拾った人が読んで「読んだ: …」 に直すまで、 [`scripts/check-unsaved-attachments.py`](../scripts/check-unsaved-attachments.py) が日付を問わず出す。
- **射程**: Google フォーム (`forms.gle` / `docs.google.com/forms`) だけ。 ほかのフォームのサービス、 ただの頁の先に在る様式は拾わない。

## <a id="adoption"></a>5. 導入 (shim の作り方)

下の層に同名の shim を置き、 個人の値を option で渡して engine を `os.execv` する (= [`check-script-layering.py`](../scripts/check-script-layering.py) が shim と認める形)。 渡すもの: `--root` / `--ledger` (複数) / `--accounts` (試す順、 先頭 = 既定) / `--creds-dir` / `--owner-token` (自分発の判定) / `--status-enum` / `--category-in` `--category-out` / `--ctx-reply` `--ctx-sent` `--ctx-new-in` `--ctx-new-out` (現在地の template、 §1) / `--tz` / `--cache-dir` / `--month-header` / `--same-sender-days` `--same-sender-own-domain` (§2 の 1 の同じ差出人の未記録)。 shim の `--selftest` は配線の canary (台帳 dir の存在 / enum の parity / 層1 の file) を見てから engine の selftest を回す。 読み手の検出器は `lib/recorded_ids.py` を import し、 その一覧と delegation 検査を shim 側の selftest に持たせる ([`email-surface-pattern.md#recorded-id-notation`](email-surface-pattern.md#recorded-id-notation))。

## <a id="known-set-as-of"></a>6. 見落としの当日の「記録済み」 で検出器を再生する

見落としの RCA や、 直した検出器が当日に入っていたら拾ったかを確かめるときは、 見落としの当日に記録済みだった id の集合で判定を回す。 今の集合には見落としに気づいた後の記録が入っているので、 今の集合で再生すると「記録済みだから出ない」 になる。

- 作り方 = 今の集合から、 その時刻より後の commit の追加行に出た id を引く (`git log --since=<時刻> -p --format= -- <台帳の dir>` の `+` の行を [`../scripts/lib/recorded_ids.py`](../scripts/lib/recorded_ids.py) の `harvest_text` に通す)。 git-crypt で暗号化した台帳も、 `git log -p` は diff の textconv で平文の行を出す (`git show <commit>:<path>` は暗号文のまま)。
- 引いた id の数と、 見落とした便がその集合で未記録になっていることを、 再生の出力の頭に出す (前提の確かめ)。 時刻の後に消した・移した記録の id は戻らない = 近似と書く。
