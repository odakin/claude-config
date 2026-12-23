<!-- doc-meta
when: 下流自動化 (build / mirror / template render) を伴うデータ管理をするとき + 別の道具が書く写し (cache) を読む見張りを作る・直すとき (#reader-path-vs-writer) + 止まっていた見張りが何を見逃したかを数えるとき (#count-what-broken-watch-missed)
category: infra
summary: データ単一ソース化・#cross-ledger-join (= 金額の正本と「何の支払いか」 の正本を分け read-only join で突合、 判定は category でなく相手先 alias = 外部 service の自動分類誤りが浮く)・forward-only schema migration・judgment-required placeholder pattern・script input validation・自動化機構の validity 検証 (= reproduce by script)・#targeted-dirty-gate = 無人 engine の dirty gate は SoT source repo では read/write path に絞る (blanket は無関係 dirt で publish を silent block、 path 限定 commit + 多層 gate 整合とセット)・埋め込み import の fail-open guard は SystemExit も吸収 (= 子の import-時 sys.exit が except Exception を素通りして監視 script が silent 死する罠) を bundle
-->
# データ pipeline と半自動化の設計規律

下流自動化 (= build script / mirror script / template render) を伴うデータ管理で適用。 CLAUDE.md から参照: `~/Claude/claude-config/conventions/data-pipeline-automation.md`

ポスター・告知メール・web ミラー等を 1 source から自動生成する pipeline を構築するとき、 schema 不在期や judgment-required content の取り扱いで体系的な失敗が発生する。 本 convention はその回避規律を集約する。

---

## <a id="single-source-of-truth"></a>1. データの単一ソース化 (= soft duplication 回避)

### 規律

**同じ事実を複数の file に書かない。 1 つの正本 (source of truth) を決め、 他は正本から render / transfer で生成する。**

例: ポスターの題名・概要・写真は **`<DB>.yaml` の field を正本**にし、 ポスター固有 yaml には title / abstract / photo を書かない (= 二重管理になり、 片方更新時に drift)。

### Why

- 同じ情報が 2 箇所に書かれると、 片方を update し忘れて drift する (= 体系的バグ源)
- 修正対象が増えると review コストが上がる
- 「どちらが正しい?」 の判断責務が user/Claude に転嫁される

### How to apply

- pipeline 設計時、 「この情報の単一正本はどこか?」 を最初に決定 (= schema 化)
- 下流の render / transfer は正本から **読むだけ** (write back しない)
- field の欠落が発覚したら正本に追加、 下流の重複は削除

### Pattern: schema 不在は下流自動化開始時に発覚する

schema 不在は **正本としての必要性が発覚する瞬間** = 下流自動化を始めた時に最も顕在化する。 例: ポスター生成 script を書こうとして始めて「abstract の正本がない」 と気付く。 これは正常な発見プロセス。 自動化を後回しにすると schema 不在も先送りになる (= log のような自由テキストに埋もれて構造化されない)。

「自動化要件は schema を厳密化する圧力」 として歓迎すべきで、 既存 free-text 運用を維持して「自動化は手間だから後で」 と先送りすると、 結果的に整合性管理コストが累積する。

### Pattern: SoT invariant は生成経路でなく経路非依存 gate で enforce

SoT の不変条件 (= 重複なし / uniqueness / schema 準拠) を、 それを生成する正規経路 (= 専用 add コマンド / 生成 script) の中の guard だけで守ろうとすると、 **別経路 (= file の手動編集 / 別ツール) からの違反をすり抜ける**。 guard は「最も楽な正規経路」 に置きがちだが、 invariant の本当の境界は「SoT file が変わる瞬間 = commit」 にある。

- 例: reference DB の add コマンドに「重複追加を防ぐ」 check を入れても、 file を手で直接編集して重複行を加えると add の check は走らない (= check は add 経由のみ)。 同じ check を pre-commit hook に置けば、 編集経路に依らず commit 時に必ず走る。
- reflex: invariant を enforce する時「この gate は **全経路** を cover するか、 特定経路だけか?」 を問う。 add-path guard は UX 的補助 (= 早期 feedback)、 commit gate が真の防御線。 両方あると best (= 早期 + 確実)。
- 検出が破壊的修復を伴う場合 (= 重複 merge 等) は、 gate は **report mode (= block のみ)** を default にし、 修復は明示 flag (`--fix` 等) で人間が確認してから実行 (= 無人で SoT を改変しない)。

### Pattern: SoT の home が lifecycle で移動するなら resolver + consumer redirect

正本を 1 つに決める (§1) だけでなく、 **正本の home が lifecycle で移動する**設計 (= draft 期は file A が正本、 publish 後は file B が正本 = 「publish 境界で move」、 [personal-layer.md](../docs/personal-layer.md) §「Owner automation acting on a shared project」 の partition / promotion は MOVE) では、 move 設計時に **その field を読む全 consumer を grep で洗い出し**、 home-resolution を 1 箇所に閉じ込めた **共有 resolver** 経由に redirect する。

- **落とし穴**: 「この field を読むのは publish 経路だけ」 と暗黙仮定して move/prune すると、 **publish 後に走る別 consumer** (= poster 生成・告知メール・過去 archive 移行 等) が壊れる。 move/prune を設計した瞬間に「この field の consumer は他に無いか?」 を grep で verify (= CLAUDE.md inline §3 の「assertion 前に consumer/referent を verify」)。 consumer 列挙を省くと「web publish だけが consumer」 という誤前提のまま prune して下流を壊す (実例 2026-06-09: candidates の title/abstract を poster/告知/archive の 3 経路も読んでいた)。
- **resolver**: `resolve(item)` = item が `published:<key>` を持てば新 home から、 無ければ item 自身から title 等を返す (= 公開済→新 home / 未公開→旧 home、 どの瞬間も home は 1 箇所 = single-SoT 維持)。解決ロジックを各 consumer に複製しない (= 複製 = 複数 home の smell、 §1 の dedup 思想を「読み手側」 に適用)。
- **後から足す consumer も resolver を呼ぶ**: 洗い出しは move を設計した時だけでなく、 その field を読む code を新しく書く時にも要る。 1 件ごとの照合・検査の script (回ごとの dir に置く一度きりのもの) が旧 home を直に読むと、 move の後は空の値と比べて「不一致」 を出す (実測: 転記の照合 script が prune の後に題を空と比べた)。 move の前に書いた script も、 move した turn で consumer の grep に入れる。
- **field-scoped prune**: prune するのは新 home に移った field だけ。 移っていない field (= photo / 連絡先 / pipeline status 等) は旧 file に残し resolver も触らない。
- cross-repo read (= consumer が別 repo の新 home を読む) は層依存が合法な範囲で OK (= 依存先が同等以上に public な層、 owner script → 共有 repo 等)。

### <a id="new-state-value-allowlist-consumers"></a>Pattern: 状態の値を足したら、 許可の一覧で絞っている consumer を全部洗う

台帳の状態の field (`status` 等) に**新しい値を足す・遷移を変える**ときは、 その field を**許可の一覧** (`if status in (A, B)`) で絞っている consumer を grep で全部洗う。
一覧に無い新しい値は error にも警告にもならず、 その consumer の対象から**黙って外れる** (= 一覧で絞る側は、 知らない値を「扱わない」 と読むのが既定)。

- **症状の型** (実測): 開催後に「実施済」 のような終わりの状態へ移す運用を足したら、 開催後に届く添付を公開する処理が「確定」 の回だけを見ていて、 移した回の添付が公開されないまま気づかれなかった。 移す前に記録された回は古い状態のまま残っていたので、 既存の回では一度も壊れて見えなかった。
- **洗う範囲**: その field を読む全 script (検出器・自動公開・dashboard・selftest の fixture)。 field 名と既存の値の両方で grep する (`status` だけで探すと、 値を定数に括り出した `STATUS_CONFIRMED` 側を見落とす)。
- **直し方**: 足した値を受けるかを consumer ごとに決める (受ける・明示的に除く)。 黙って外れる形を残さない。 1 つの判定関数に寄せられるなら寄せる (状態の意味を 1 か所で持つ)。
- 兄弟 = 上の「SoT の home が lifecycle で移動するなら」 (home が動く時の consumer 洗い出し)。 こちらは home は動かず値が増える時。

### Pattern: 生成物に焼き込んだ marker は snapshot であって live state でない

生成時にファイル名・本文へ焼き込んだ状態 marker (= 「要押印」 「draft」 「提出用」 等) は **作った瞬間の snapshot** で、 その後の進行を反映しない。 これを live state と誤読すると **済んだものが未済として残り続ける** (= drift)。

- **症状の型**: ファイル名 `提出用_…_要押印.pdf` を「要押印か」 の判定に使うと、 押印・提出が済んでも marker は変わらず、 提出済みが「要押印」 として surface し続ける (= 2026-06 提出書類一覧で、 ファイル名 marker だけ見て提出済みを誤掲載 + 当日締切分を見落とした)。
- **規律**: 「今どうか」 の判定は **live SoT** (= task の status field 等、 人が更新する 1 箇所) を権威にし、 焼き込み marker は飾り扱い。 「持っていく書類はどれか」 等の一覧は **手書きリストを別途持たず、 live SoT (status/期限) と実ファイルを呼び出し時に join して導出する派生 view** にする (= §1 の単一ソース化 + lifecycle resolver と同思想。 一覧を別 file で持つと SoT 二重化して必ず drift)。
- **副次**: 「手で 1 個ずつ探して開く」 ような痛い機械的作業は、 痛みを感じた時点で **決定論 script 化** する (= 派生 view + `--open` 等)。 機械的・再現可能なのにモデルが毎回探索する形は malformed/低速にも弱い ([`tool-call-robustness.md`](tool-call-robustness.md))。

### <a id="rebuild-old-artifact-diff"></a>Pattern: 前に作った生成物を作り直すときは、 前の版との文字の差を取ってから出す

テンプレートの変更を前に作った生成物 (告知物・様式・図) にも当てようと作り直すと、 **その間のテンプレートの変更とデータの更新も全部入る**。
狙った 1 か所だけが変わる保証は無い (実測 = 表題の組み直しで、 別の時期に入った「職名を途中で折らない」 変更のせいで職名の欄が枠の外へはみ出し、 データの側の更新で所属の欄の文言も変わった)。

- **規律**: 作り直す前に前の版の出力を一時 dir に控え、 作り直した後に**抽出した文字の diff** を取る (PDF なら `fitz` の `get_text()` を行で比べる)。 差が狙った箇所だけかを確かめ、 それ以外の差は 1 つずつ直すか残すかを決める。 build の警告 (overflow 等) も、 前の build に無かったものは同じ扱い
- **テンプレートを丸ごと替える前の型の生成物は、 今の型で作り直さない**: 配色・版型の刷新の後の作り直しは、 狙った箇所以外の全部を変える。 焼き込み済みの出力 (生成された `.tex` 等) を直接直し、 入力の meta に「この回は直接直した・作り直すと今の型になる」 と書く
- **生成物の field を分けた・名前を変えたら、 生成物を読む検査を全部探す** (§1 の consumer redirect と同じ)。 実測 = 1 つの題を主題と副題の 2 つの macro に分けたら、 焼き込み済みの題を正本と照合する検査が主題だけを読み、 副題のある回を全部「正本と食い違う」 と出した

---

## <a id="forward-only-migration"></a>2. forward-only schema migration

### 規律

**既存データを backfill しない、 次に touch する機会に新 schema へ refactor する。**

schema を拡張する時 (= 例: 候補 DB の新規 field 追加)、 既存全エントリを一気に backfill すると:

- 古い情報が不完全に転記される (= 内容欠落・判定ミス)
- 巨大な diff になり review 不能
- backfill 中の判断ミスは静かに drift する

代わりに **forward-only**: 既存 entry は触らず、 次に該当 entry を edit する機会 (= status 遷移、 update、 重要 event) で新 schema に refactor。

### How to apply

- 新 schema を確立 + 1 件 (= 当面必要な entry) のみに適用
- CLAUDE.md / DESIGN.md に「forward-only migration」 と明記 (= 将来の touch 時規律)
- 旧 schema と新 schema が **混在期** であることを許容 (= yaml で人間/Claude 両方読める = clean migration よりも safe)
- 一括 backfill task は「将来 TODO」 として明示記録、 ただし優先度低 (= forward-only で漸進的に解消される)

---

## <a id="judgment-required-placeholder"></a>3. judgment-required content の placeholder pattern

### 規律

**AI が generate できない content (= judgment、 trust、 文体判断) は script 出力に placeholder marker を残し、 user が手で埋める。 完全自動化を無理に追求しない。**

例: 告知メールの「学生向け平易紹介」 段落は AI 初稿可能だが judgment required (= 文体 + 内容 reformulation + 親しみ度合い)。 script は `{{intro_paragraph}}` placeholder を残して draft 出力 → user が edit → 完成版を yaml field に保存 (= 次回 reproduce 可能)。

### How to apply

- script 出力に **placeholder marker** を残す (= 「`{{var: 説明}}` をここに」 形式で user に hint)
- placeholder が残っていれば script は **stderr で警告** (= 「<field> 未指定 → placeholder のまま出力」)
- 完成版を yaml field に保存 (= 次回再生成時に reproduce)

### Pattern: AI 初稿 → user edit → save back to source

完全手書き > 半自動 (= AI 初稿 + user edit) > 完全自動。 judgment required は半自動止まりで OK、 むしろ judgment を user に残す方が drift 防止に効く。

完成版を yaml field に **save back** すると、 次回類似 case で参照可能 + script で reproduce 検証可能 (下記 §5)。

### <a id="row-by-row-judgment-table"></a>Pattern: 機械の欄で決まらない仕分けは、 行ごとの判断の表を正本にして pipeline に読ませる

データの欄 (種類・分類の code) で選べない行を意味で仕分けるとき (欄が空の行、 欄の値が意味と合わない行)、 判断を script の中の条件や記録の文に散らさない (実測: 境目の決まりが短い間に何度も足され、 そのたびに数え直しが要った)。

- **表を正本にする**: 1 行 = 行の id・判断 (入れる / 外す)・理由・名前と所属 (見出し)。 規則の当てはめで表を作る script を表の隣に置き、 分類に当たらない行が出たら止まる作りにする (作った後に全行を読んで確かめる)
- **pipeline は表を読み、 表に無い行が来たら止まる**: データの新しい版で増えた行が、 黙って既定の側に入らない
- **記録に写す一覧は表から作り、 test で一致を見る**: 記録の一覧を手で直さない (表と記録が食い違わない)
- **決まりが変わったら、 分類の規則を直して表を作り直す**: 変わった行が表の diff と、 集計の「前の数 = 後の数 + 外した行の中の数」 の釣り合いで見える
- 機械の欄で決まる行 (欄の値の名の頭で選べる行など) は欄で決め、 欄で決めた中に意味の違う行が無いかは名前の一覧で 1 回読む

---

## <a id="script-input-validation"></a>4. script 入力の検証 (= input validation)

### 規律

**user input (= argparse 引数、 環境変数、 file path) は format を regex で validate、 不正値は explicit error で止める。 silent fallback しない。**

特に **filesystem path を構築する input** は path traversal を防ぐため strict validate。

```python
if not re.match(r"^\d{4}-\d{2}-\d{2}-[a-z][a-z-]*$", args.seminar_id):
    sys.exit(f"❌ seminar_id 不正: {args.seminar_id!r}")
```

### How to apply

- input 形式が固定 ID 系なら regex で validate
- pattern mismatch は `sys.exit` で early stop (= silent fallback で repo 外書き出しを防ぐ)
- error message に **期待 format と実際の値** を含める (= user が修正 hint を得る)

### Pattern: 必須 field 欠落も同様

データ正本に必須 field が欠落しているなら同じく explicit error:

```python
if not (candidate.get("title") or {}).get("ja"):
    sys.exit(f"❌ title.ja 不足、 candidates.yaml に転記が必要")
```

silent fallback (= `TBA` で render) は drift を隠す。 「データが揃ってないなら script は止まる」 が筋。

### <a id="flags-read-from-sys-argv"></a>Pattern: 引数を `"--check" in sys.argv` の形で見る道具は、 `--help` や打ち間違いで本番の出力を書き直す

flag を文字列の有無だけで見る script は、 知らない引数を受け取っても何も言わず、 既定の動作 (= 出力を書く) に進む。
使い方を見ようとした `--help` でも、 `--chek` のような打ち間違いでも、 表・図・記録が書き直される (実測)。

- 出力を書く道具は、 flag が 1 つでも argparse で読む (`--help` は使い方だけを出して終わり、 知らない引数は exit 2 で止まる)
- 直したら、 `--help`・在りもしない flag・`--check` の 3 つを回し、 `git status` で何も書かれていないことを見る

### Pattern: 出力の書き込みは「生成 → parse 検証 → write」 の順

edit script が SoT file (YAML / JSON / 構造化 md) を書き換えるとき、 **新しい内容を
memory 上で組み立てて parse 検証してから disk に書く**。 「write してから検証」 だと
検証が fail した時点で**壊れた状態が disk に残り**、 並行 session / pre-commit gate /
後続 script に波及する (実例 2026-07-29: flow-scalar の YAML field に block text を
差し込んで write → 検証 fail → 壊れた file が working tree に残置され、 gate が commit を
block して初めて発覚。 同 session 内で「validate-then-write」 に反転して再発ゼロ)。

```python
s2 = s.replace(old, new)
yaml.safe_load(s2)        # ← 書く前に検証
open(p, "w").write(s2)
```

### Pattern: build → publish の責務分離

local build (= PDF/.tex 生成) と external publish (= 別リポへ mirror、 PDF copy) は別 script に分ける。 publish script は build 済 artifact の存在を前提に動き、 不在なら explicit error。 1 script に統合すると失敗時の責務切り分けが難しくなる。

### <a id="publish-once-after-destination"></a>Pattern: 一度だけ写す資料は、 載せる先ができてから写す

資料を一度だけ写す方式 (publish-once = 公開の場所に在れば作り直しを反映しない) では、 載せる先 (頁・一覧の項目) がまだ無いうちに資料を写さない。
先に写すと、 頁から辿れない資料だけが公開の場所に残り、 その後に作り直した版は「もう在る」 と判定されて届かない = 古い版が固定される (実測: 載せる先の公開を見送った run が資料だけを写し、 後で組み直した版が届かない状態になっていた)。
写すかの判定と載せるかの判定を同じ条件 (載せる先が在る・同じ run で作る) にそろえ、 見送ったときは写しも見送る。 既に写してしまった資料は、 載せる先を作る turn で作り直した版に手で差し替える。

---

## <a id="automation-validity-check"></a>5. 自動化機構の validity 検証

### 規律

**自動化 script を作ったら、 過去の手書き出力 (= user 承認済) を script で reproduce して完全一致を確認する。 mismatch があれば script の bug or 手書き drift。**

### How to apply

- 過去 user 承認済の出力 (= 送信済メール / 過去ポスター 等) を 1 件選ぶ
- その出力の input 条件 (= yaml field、 投稿日 等) を script の input に与える
- 出力を diff、 0 件なら validity 確認 ✓
- 差分があれば:
  - script の output format / template の bug を修正
  - or 過去手書きが流儀から drift していた (= 流儀を明文化する契機)

### Why

自動化機構を作っただけでは「動く」 が「正しい」 とは限らない。 過去手書き出力との完全一致は最も強い validity 証明 (= 「人間の OK judgement を script が再現できる」 = trust の根拠)。

### <a id="reader-path-vs-writer"></a>Pattern: 別の道具が書く写しを読む見張りは、 読む場所を書き手の定義と突き合わせる

- 壊れ方 (実測): 出力を作業 dir 相対に書く道具を別の dir で 1 回走らせると、 残りの写しがもっともらしい場所にできる。 読み手がその場所を文字で持つと、 file は在り、 形も正しく、 その日のうちは新しいので、 作った日の試しは通る。 誰も書き直さないので、 次の日から古い中身を読み続ける。
- 書き方: 読み手の selftest で、 読む path が書き手の定数と同じかを確かめる (書き手を読み込めないときも落とす)。
- 試し方: 動いたことだけでなく、 **その入力からしか出ない finding を 1 つ出す** (使い捨ての写しに 1 件足して流す)。 入力が 2 つある見張り (予定と期限など) は、 片方が死んでも、 もう片方の finding が出続けるので動いて見える。
- 「写しが古い」「読めない」 の知らせは、 見つけた物の行と同じ段に混ぜず、 道具が動いていない段に出す ([`hook-authoring.md#tool-fault-rows`](hook-authoring.md#tool-fault-rows))。

### <a id="count-what-broken-watch-missed"></a>Pattern: 止まっていた見張りが何を見逃したかは、 止まっていた日々の台帳に正しい入力と壊れた入力を並べて流して数える

- 直した後の一覧が直す前と同じでも、 見逃しが無かったことにはならない (止まっていた間の項目は、 日が過ぎて今の一覧に出ない)。
- 台帳の git の履歴から日ごとの版を組み直し、 同じ述語を正しい入力と壊れた入力で回して差を取る。 暗号化した台帳のまとめ読みの罠 = [`hook-authoring.md#blob-read-git-crypt`](hook-authoring.md#blob-read-git-crypt)、 復号した写しは repo の外に置いて終わったら消す。
- 途中の数 (見た項目・結ばれた記録・当たった数・壊れた側でも出た数) を一緒に出す。 差が 0 や 1 桁のとき、 これが無いと数え方の空振りと区別できない。
- 見逃した 1 件ずつは、 記録の欄でなく実物の所在を引いてから報告する (欄が空なだけで、 実物は保存されていることがある、 実測)。 その日の版が残っていないので今の中身で代えた入力は、 見えない範囲として書く。

### Pattern: judgment-required content の save back と validity 検証は相補

§3 の「完成版を yaml field に save back」 と §5 の「過去手書き出力を script で reproduce」 は同じ運用の表裏。 完成 content を yaml に保存 → script で再生成 → 完全一致確認 → 「次回類似 case で script を信頼して使える」 と確証。

---

## <a id="reminder-over-side-effect"></a>6. 副作用つき自動 edit よりも reminder 出力

### 規律

**script が複数 file を update する責務を持つとき、 yaml への自動 edit (= round-trip 問題で comment / 整形が壊れる) よりも、 標準出力に reminder を print して手動更新を user に任せる方が clean。**

例: ミラー script が下流リポに file を生成・copy するのは OK、 上流 yaml への「mirrored_to」 field の自動追加は yaml round-trip で壊れる → 「下記 block を yaml に追記してください」 と stdout に print。

### Why

- yaml の round-trip は library 依存 (= ruamel.yaml 等)、 PyYAML だけだと comment が消える
- idempotency 維持が複雑化 (= 既存 field との merge、 ordering)
- user が確認できる surface に出す方が trust できる

### How to apply

- 副作用は「生成 / copy / delete」 等の coarse-grained action に限定
- fine-grained yaml field 編集は print reminder で user に任せる
- script 終了前に「変更されてない方の file」 と「user が手で update する内容」 を明示

---

## <a id="autonomous-execution-gate"></a>7. 無人実行 (autonomous / scheduled) の gate

### 規律

**pipeline を cron/launchd 等で無人実行し、 結果を不可逆/外部な行き先 (= 共有・公開 repo への commit+push、 送信、 publish) に自動反映するなら、 §3 の「user が手で埋める / review する」 という run-time の人間 in-loop が無い。 そこで自動反映してよいのは「出力が入力の純粋な関数 = 推測ゼロ」 の変換だけ。 導出不能な field は (a) 人間が SoT に事前入力する (= その入力が「その item を publish してよい」 という per-item 認可になる) か、 (b) surface して人手に委ねる、 または (c) LLM-in-loop が **grounded に**自動完成する (= 翻訳 / 出典つき retrieval、 下記 subsection)。 いずれにせよ placeholder や **推測 (guess)** を外部/公開 state に push しない (= grounded な自動完成は guess ではない)。**

run-time に人間が居る半自動 (§3) では placeholder を出力に残して後で埋めればよい。 無人実行ではその猶予が無く、 placeholder/推測がそのまま公開面に焼き付く。 だから「武装 (armed)」 ゲートを設ける: **導出不能 field が SoT に揃った item だけ自動 publish、 揃わない item は surface のみ。**

### Why

- 無人実行 = 出力を誰も run-time に見ない → 誤りが公開面に直行する
- 「推測で埋める」 は不確実性を隠す assertion (= 出力が「確定情報」 に見えてしまう)。 機械翻訳した固有名詞 (例: 所属の英語表記) は典型的に誤る (= 公式名 vs 直訳)
- 人間が「導出不能な 1 field」 を埋める行為を per-item authorization に転用すると、 judgment は人間に残しつつ機械的組立ては自動化できる (= §3 の半自動を無人文脈に持ち込む橋)

### How to apply

- field を「導出可能 (= SoT の純関数)」 と「導出不能 (= 判断/翻訳/外部知識が要る)」 に分類
- 導出可能 field だけで full に組み立てられ、 かつ導出不能 field が SoT に**明示済**の item を「armed」 と判定 → 自動 publish
- armed でない item は surface (= 「この 1 field を埋めれば次回自動 publish」 と hint)、 **絶対に推測で埋めない**
- 「全 item を強制 armed 化する kill switch を false に」 等の全面手動 fallback も用意 (= 異常時の退避)
- 自動 publish した内容は事後に必ず通知 / log / git log で可視化 (= 無人でも誤 publish に早く気付ける)

### Pattern: LLM-in-loop での SoT 自動完成 (= 境界は「機械 vs 人間」 ではなく「grounded vs guessed」)

「導出不能 field は人間が埋める」 (上記 (a)) は唯一の道ではない。 **LLM を run-time に噛ませれば、 一部の「導出不能」 field は人間なしで autonomously 完成できる — ただし完成が grounded である限り**。 境界は「機械が触るか」 ではなく「**根拠があるか (grounded) / 推測か (guessed)**」:

- **翻訳 (= 与えられた content の ja→en 等)**: faithful な翻訳は「事実の推測」 ではなく「与えられた content の変換」。 LLM が SoT に自動充填してよい (+ review marker)。
- **固有名詞 / 外部事実 (= 所属の公式英語名 等)**: 翻訳すると誤る (= 直訳 ≠ 公式名) が、 真の値は **retrievable** (= その機関の公式サイトを web-search)。 **出典つきの grounded retrieval は guess ではない** → LLM が web-search で実在値を取り SoT に充填 (+ 出典 URL + review marker)。
- **content も出典も無い純粋な事実** → やはり surface / 人手 (= blind-guess は禁止)。

つまり「推測で埋めない」 規律は守ったまま、 **grounded な自動完成 (翻訳 + retrieval) を LLM 層に足す**ことで人間 pre-fill すら不要にできる。 これで「全 item 自動 publish」 が成立する (= armed ゲートが「人間が 1 field 埋めた item」 から「LLM が grounded に埋めた item」 に広がる)。

適用上の規律:
- **run-time に LLM が要る** → 機構は LLM-in-loop な定期実行 (= [`scheduled-tasks.md` execution-locus-selection](scheduled-tasks.md#execution-locus-selection)「Claude judgment 要 → scheduled task」)。 純 deterministic 層 (= mirror) と LLM 層 (= 翻訳/retrieval で SoT 完成) を分離し、 LLM 層は SoT を埋めるだけ・公開生成は deterministic 層が行う (= テスト可能性 + 翻訳/retrieval を SoT に残してレビュー可能)
- **人間提供値を最優先**: 既に人間が入れた値 (= 非 TBA) は LLM で上書きしない
- **auto-completed には review marker を付け、 即ライブ + 早期レビュー** (= 公開を止めない代わりに、 通知 + drift 検出器で「自動生成・要目視」 を surface し人間が数日内に微修正)
- **retrieved fact には出典を残す** (= 後で検証可能、 grounded であることの証跡)
- それでも grounded に解決できない field は TBA で ja-first 公開 + flag (= block より degrade、 「不確実性を expose」 する側)

### Pattern: 高 stakes な無人 publish は pre-push の fresh-eyes adversarial 検証ゲートを足す

上の grounded 自動完成 + 決定的 mirror は「即 publish + review marker + 事後レビュー」 (= 公開を止めない) が default。 だが **build 通過は構造しか保証せず、 意味的誤りは素通し**する (= 翻訳の hallucination / 固有名詞の捏造 / 文字化け / 壊れた画像 — grounded retrieval でも外し得る)。 不可逆・公開・無人が重なる **stakes の高い外部チャネル** (= 公開サイト等) には、 push の手前に **AI 検証ゲート**を足すと defense-in-depth になる:

- 決定的生成 → build → **local commit (`--no-push`)** → **AI が生成物 (diff + 描画結果) を明示レビュー** → clean なら push、 疑わしい item は hold + surface (= clean だけ push、 1 件の疑義で全体を止めない =「極力自動化、 例外だけ人手」)。
- ⚠️ **fresh-eyes + adversarial 必須**: 同じ run が生成して同じ run がレビューすると自分の仕事を承認する rubber-stamp になる。 **別呼び出し** (= sub-agent / 別ターン cold 評価) で「**正しいか**でなく**間違いを探せ・疑わしきは hold**」 と framing (= deep-research / code-review の独立検証パスを自動化に持ち込む)。
- checklist 例: 翻訳が原文と意味整合 / 固有名詞が実在名で原文と一致 / 文字化け・壊れ無し / 日付・場所が正気 / 画像が空でない / placeholder 漏れ無し。
- これは「即 publish + 事後レビュー」 の上位互換でなく **stakes に応じた選択**: 低 stakes は事後レビュー (review marker + drift 検出器) で足り、 高 stakes は pre-push ゲートが見合う (= CLAUDE.md inline §4「外部発信は判断ゲート」 を無人自動化に拡張)。
- ⚠️ **ゲートは flow でなく primitive level で塞ぐ (= bypass 経路も閉じて完成)**: 検証ゲートが `--no-push`→review→`--finalize` の flow にしか無く、 同じ engine に**直接 push する別 mode** (= 例 `--apply` で即 commit+push) が併存すると、 その primitive を呼べばゲートを丸ごと素通りできる。 enforcement が「手順/SKILL が常に gated flow を選ぶ」 という運用前提に依存してしまい、 手動実行・将来の手順改変・別 scheduler で破れる。 §1 の「gate は全経路を cover するか」 と同じ原則で、 engine は**新規 AI 生成 content を含む直接 push を明示 override flag 無しで refuse** すべき (= deterministic only 〔推測ゼロの変換〕 の直接 push は従来許可)。 = AI ゲート版の「全経路 cover」。

### Pattern: 無人 commit も対話 session と同じ git 同期規律を mechanize する

無人 commit は「作業前に pull、 障害なら止める」 (= shared-repo / push-workflow の規律) を reflex でなく code で強制する。 公開 repo への非 fast-forward push / conflict / 壊れた build の流出を構造的に防ぐ:

1. `git fetch` → working tree が **clean ∧ fast-forward 可能**でなければ apply 中止 (= dirty/diverge は人手に surface、 無人で merge しない)
2. mutate (= 生成 / copy)
3. **build / validate** (= 生成物が壊れていないか。 失敗なら `git checkout` + `git clean` で全 revert + push 中止 → 壊れた state を push しない)
4. commit (= 識別 prefix 付き、 例 `[<job>]`、 後で git log で grep 可能に)
5. push → race で reject されたら fetch + ff-pull + retry 1 回、 それでも駄目なら local commit を残して surface

clean 前提を preflight で保証してから `git clean -fd <dirs>` する設計なら、 clean は「自分が今作った untracked だけ」 を消す (= 既存 untracked を巻き込まない) ことが保証される。

**Pitfall: 「clean」 判定 (`git status --porcelain`) は untracked file も拾う**。 つまり repo に**無関係な stray untracked file が 1 個でもあると preflight が dirty と判定して無人 job が静かに止まる** (= 別 session の中途 WIP、 migration 生成物、 手で置いた tmp file 等)。 これは安全側 (= 散らかった tree を触らない) だが、 停止の**原因が非自明** (= 「なぜ今日 publish されてない?」 が untracked file 由来と気付きにくい)。 対策: 無人 job には別途 **heartbeat / staleness 検出** (= N 時間 publish 無し or 実行痕跡無しを surface) を持たせ、 停止に気付ける状態にする (= preflight abort 自体は正しい、 検出層で可視化する)。

<a id="targeted-dirty-gate"></a>**refinement: SoT source repo の dirty gate は blanket でなく engine の read/write path に targeted する** (= 上の Pitfall の検出層に対する design-out 側。 2026-07 実例: 運用 repo が人間の作業で頻繁に dirty になる環境で、 blanket gate が無関係 file の dirt により publish を 10 日 silent block した):

1. **repo の役割で gate を分ける**: (i) **mutation target repo** (= engine が広く commit + build 検証する側) は従来どおり **repo 全体の clean を要求** — engine 自身の commit に混入する余地を残さない。 (ii) **SoT source repo** (= engine が読む + 特定 file だけ書く側) は、 dirty 判定を **engine が実際に読む/書く path prefix に絞る** — 無関係な運用 file (TODO / SESSION / ログ類) の dirt では publish を止めない。
2. **絞った gate とセットで commit を path 限定** (`git commit -m ... -- <その file>`): 別 session が staged したまま残した無関係 file を engine の commit に巻き込まない (= 絞り込みの安全前提)。
3. **無関係 dirt を素通りさせた事実は明示出力** (= 「無関係 dirt N 件は gate 対象外 (公開は実行)」) — gate の判断を silent にしない。
4. **gate 述語は純関数に抽出して selftest** (= prefix 判定・untracked の扱い・rename 行の扱いを fixture で固定。 untracked は dirty 扱いのまま = 保存直後の未 commit source は保守側で延期される)。
   - <a id="porcelain-line-parse"></a>⚠️ **`git status --porcelain` は行ごとに読み、 出力全体を `strip()` しない**: 行の頭の 2 字が状態で、 作業木だけの変更は「 M」 (先頭が空白)。 全体を strip してから各行を `l[3:]` で切ると、 1 行目の path の頭 1 字が欠けて prefix の判定をすり抜ける (実測)。 あわせて `git -c core.quotePath=false status --porcelain` で読む = 非 ASCII の path が引用符つきの 8 進になると prefix を外れる ([`shell-multibyte-truncation.md#git-quoted-paths`](shell-multibyte-truncation.md#git-quoted-paths))。 selftest は 1 行目が「 M」 の repo と非 ASCII の dir 名で回す。
   - <a id="gate-every-stage"></a>⚠️ **gate を engine の全段に当てる**: 同じ SoT を読む段が複数ある engine (本体の公開と、 付属物 〔資料の PDF・画像〕 の copy など) で、 gate を本体の段だけに当てると、 延期した run の中で付属物の段が編集途中の版を公開する (実測 = index に足しただけの PDF を公開 dir に写して commit した。 一度だけ写す付属物は、 後で正しい版ができても差し替わらない)。 段ごとに同じ述語を当て、 1 件ずつ絞れるなら、 その件の source の dir と、 件・公開の可否を決める台帳の file の dirt だけで止める (ほかの件の dirt では止めない)。
5. ⚠️ **多層 gate の整合**: engine の外側 (= 呼び出し手順 / SKILL / wrapper) に**粗い blanket 指示** (「dirty repo には publish しない」) が残っていると、 内側の精密 gate が dead code 化する。 判断は**最も精密な層 (= engine) に委譲**し、 外層は自分の mutation target の保護だけを言う。
6. 兄弟 pattern: gate で書けない時に **書き込みを退避 dir に defer して後で回収** (= writer 側が dirty tree を汚さない選択肢。 clean gate を「止める」 でなく「迂回する」 形)。
7. **出力の実体から保存先を決める**: 保存する生成物はsymlinkを解決した実体pathから所属repoを判定する。各実体の親directoryで `git rev-parse --show-toplevel` を照合し、そのrepoで当該runの変更pathだけをcommit・pushする。symlink越しに別repoへ書いた出力は、呼出元のrepoだけを保存すると残る（実測）。保存対象の各fileが所属repoの `git ls-files` に含まれ、push先にも保存されたことまで確かめる。

### 関連

- §3 (judgment-required placeholder) = run-time 人間あり版、 本 §7 = 無人版。 同じ「機械は推測しない」 思想の対話/無人の両極
- §5 (過去手書き出力を script で reproduce) は無人 publish 前の validity 確認に必須 (= 生成物が手書き正本と同形式かを事前検証してから arm)
- 実行 locus の選択 (= そもそも無人 job を launchd / cron / scheduled task / GitHub Actions のどれで回すか) は [`scheduled-tasks.md` execution-locus-selection](scheduled-tasks.md#execution-locus-selection)
- 無人 job を「どのマシンで」 走らせるかの判定 + install 未済の surface は [multi-machine-state.md](multi-machine-state.md)

---

## <a id="auto-edit-curated-file"></a>8. 無人で「人間が curate した file」 を auto-edit する

§6 は「yaml の fine-grained 自動 edit を避け print reminder にせよ」 と説く。 だが **無人実行 (§7)** では reminder を受け取る人間が run-time に居ない。 かつ対象が「人間も編集する curated file」 (= 過去エントリに手作業の清書・補足が入っている) なら、 file ごと regenerate すると人手 curation を破壊する。 この交差点での規律。

### Pattern: surgical text-edit + 再 parse integrity (library round-trip でなく)

load→dump round-trip (PyYAML 等) は comment / 整形 / key 順を破壊し、 既存全エントリを書き換えるので「人手 curation の温存」 と両立しない。 代わりに:

- **対象の block だけを text として挿入/置換**し、 他バイトは一切触らない (= 既存エントリは byte-identical、 diff 最小、 人手 curation 不変)。
- 書込み後に **load して integrity 検証**: 「意図した key (= 追加/更新した entry) 以外の既存エントリが一切変わっていない」 を機械的に確認。 surgery に bug があっても検証で fail-safe (= 書込みを revert して中止、 壊れた state を push しない)。

整形保持 library (ruamel.yaml 等) が無い環境でも、 text-surgery + integrity gate なら依存ゼロで安全に auto-edit できる。 新規 file 作成と既存 file 編集で revert 手段が違う点に注意 (= 新規 untracked は unlink、 既存 tracked は `git checkout`、 §7 の `git clean` 巻き込み回避と同じ理由)。

### Pattern: human/machine 共有 file の ownership marker

同じ file を「pipeline が auto 生成する行」 と「人間が手で enrich する行」 が共有するなら、 auto 生成行に **provenance marker** (例 `auto: true`) を付ける:

- pipeline は **marker 付き行だけ**を上流追従で update し、 marker 無し行 (= 人間所有) は絶対に触らない。
- 人間が auto 行を手直ししたくなったら **marker を消す** → 以後 pipeline はその行を人間所有として保護。
- これで「auto は上流に追従、 人手 enrich は不可侵」 が 1 file 内で両立する。 既存に大量の人手エントリがある file へ後から pipeline を足す時も、 既存は marker 無し = 全部「人間所有」 として凍結され、 新規 auto 行だけが marker 付きで machine 所有になる (= 安全な漸進導入)。

### Pattern: 決定的 mirror が curated downstream を「品質回帰」 させるなら gate する

§7 の armed-gate は「導出不能 field を推測で埋めない」。 だが **上流が下流より雑** (= typo / 1 cell に複数値を free-form で詰める / 表記揺れ) な場合、 純粋な決定的 mirror は **curated downstream の品質を回帰させる** (= 上流 typo を公開面に焼き直す、 複数値の分割を誤る)。 この時の gate:

- 上流各行を「決定的に安全に変換できる (= 単一値・正規 token・曖昧さなし)」 と「人手 judgment が要る (= 複数値分割・翻訳・表記正規化・typo 疑い)」 に分類。
- **安全な行だけ auto-publish、 残りは surface** して人手に渡す (= §7 の armed-gate を「推測回避」 から「品質回帰回避」 へ一般化、 §3 の placeholder と同思想で「機械は安全な subset だけ触る」)。
- arm する前に §5 の reproduce で「安全 subset の自動生成が過去の人手 curation を再現するか」 を検証 (= auto 出力 == 人手出力 を確認 → 回帰しない確証)。
- mirror と record を分離: 公開描画する SoT (= curated) と、 上流の付帯情報 (= 注記・出典等) を残す collaborator-readable な record file を別 file にすると、 公開データに内部注記が混ざらず record も全行を一様に持てる。 record が「上流の疎な free-form を mirror する」 だけなら、 その不完全性 (= 「空欄 = 事実なし、 ではない」) を file header に明記して over-claim を防ぐ。

### Pattern: ownership marker で重複が温存されるなら overlay (source + overrides → generated) へ

上の ownership marker は「auto 行は上流追従・人手行は不可侵」 を 1 file 内で両立するが、 **同じ事実が上流と下流の両方に在り続ける** (= marker 無し人手行は上流と照合されないので duplication-with-drift が温存される)。 特に **その下流 file を実質 pipeline / AI しか編集しない** 運用では「人手 vs machine 所有」 の区別が形骸化し、 marker は「決定的生成 vs 判断生成」 の label に過ぎなくなる。 重複自体が問題化したら、 ownership marker でなく **source + overlay → generated artifact** へ昇格する:

- **上流** = 生事実の単一 home (不変)。 **overrides file** = 上流から導出できない判断データ (= 翻訳・複数値の分割結果・表記補正・派生 mapping) の単一 home。 **下流** = 両者から pipeline が毎回生成する成果物 (= 手編集禁止、 ownership marker 不要 = 全行が生成物)。
- 純導出できる行は重複ゼロ (= 上流からの projection)。 判断が要る行だけが overrides に実体を持つ。
- ⚠️ 限界: 「上流の雑な入力 → 清書」 が非決定的変換なら、 その結果は overrides に保存するしかなく **重複は既約**。 overlay の達成は「重複を overrides 1 箇所に集約 + 下流を純生成物化」 であって「全行で重複ゼロ」 ではない (= 単一 field 補正の行も full record を持つなら既に正しい上流 field を重複する。 field 単位 patch で削れるが複雑度増)。
- 生成物は build 時でなく **pipeline (= 無人 commit) が生成して commit** する (= build-time fetch は外部依存で脆く、 §7 の fresh-eyes gate / controlled-publish を bypass する)。 上の gate 4 分類 (auto / review) はそのまま使え、 review 行は overrides に清書 entry が要る (無ければ生成 error で fail-safe)。
- 移行の安全網: overrides を現下流から逆算 (= 純導出で再現できない差分が override) → 再生成物の **build 出力が現状と一致** することを検証してから切替 (= 公開面 byte 不変の証明)。

### Pitfall: 同一 yaml を 2 parser が読むと YAML 1.1 boolean key で食い違う

同じ yaml を **build tool の js-yaml (YAML 1.2) と script の PyYAML (YAML 1.1)** が両方読む構成では、 unquoted な `no` / `yes` / `on` / `off` / `y` / `n` を **PyYAML は boolean (例 `no:` → `False` key)、 js-yaml 1.2 は string** として load する (= 食い違う)。

- 症状: PyYAML 側で `d.get("no")` が `None` を返す (= 実 key は `False`)。 build (js-yaml) は正常なので「script だけ」 が静かに誤読する。
- 対処: script 側で両対応 (`d.get("no", d.get(False))`)、 または yaml 側で当該 key/値を quote。
- reflex: 「この yaml は他 parser も読むか? key/値に `no/yes/on/off` 系の bare token はないか?」 を script を書く時に問う。

---

## <a id="embedded-import-systemexit"></a>9. 埋め込み import (= 他 CLI script の関数を importlib で借りる) の fail-open guard は SystemExit も吸収する

### 規律

CLI script A の loader / helper を script B が `importlib.util.spec_from_file_location` + `exec_module` で借りるとき、 B 側の fail-open guard は `except Exception` では**不十分** — `except (Exception, SystemExit)` と書く。 併せて A 側 (貸す側) の module-level dependency guard (`except ImportError: print(...); sys.exit(0)`) は **`__name__ == "__main__"` の時のみ exit し、 import された時は raise** の 2 分岐にする (= importlib 経由では `__name__` = spec 名 ≠ `"__main__"`)。

### Why

`sys.exit()` が送出する `SystemExit` は **`Exception` の subclass ではない** (BaseException 直下)。 A が module-level に「依存 lib 不在なら friendly message + sys.exit(0)」 の CLI 向け guard を持っていると、 B の `except Exception` を素通りして **B 本体ごと終了**する。 B が「該当なしなら沈黙」 型の surface / 監視 script の場合、 この死は**正常な沈黙と区別がつかない** — 「安全網が休止中」 を警告するはずの行ごと消える。 依存 lib が揃った author 環境では再現せず、 CI / fresh 環境で初めて露出する (2026-07-10 実測: 監視 script 群のうち**過去に同じ罠を踏んだ script だけ**が `except SystemExit` を個別に持つ非対称 drift として発見された — kernel を規約化せず instance 修理だけしていた形)。

### How to apply

- B 側 guard は `except (Exception, SystemExit)` — ただし fail-open が文書化された意図の import guard に限る (`except BaseException` で KeyboardInterrupt まで飲む形は使わない)
- A 側 dependency guard は `if __name__ == "__main__": exit / else: raise` の 2 分岐
- 検査: `grep -l exec_module scripts/*.py` の各 file を `grep -L "SystemExit"` に通して未対応 caller を列挙
- <a id="importlib-dataclass"></a>⚠️ **借りる側が `module_from_spec` → `exec_module` で読み、 `sys.modules` に登録しないと、 借りられる側の `@dataclass` が module の読み込みで落ちる** (Python 3.9 で `AttributeError: 'NoneType' object has no attribute '__dict__'`。 dataclass が型注釈を解くときに `sys.modules[cls.__module__]` を引く)。
  CLI として起動すると module は `__main__` なので通り、 importlib で借りたときだけ落ちる (実測)。 借りる側で `sys.modules[spec.name] = mod` を `exec_module` の前に入れるか、 借りられる側の class を素の class にする

---

## まとめ: 自動化 pipeline 設計の checklist

新規自動化 script を書く前に以下を確認:

- [ ] データの単一ソースを決めた? (= 二重管理回避)
- [ ] SoT の不変条件 (重複なし / uniqueness) は **経路非依存 gate (= commit hook 等)** で守った? (= 生成経路の guard だけでは手動編集をすり抜ける、 §1 Pattern)
- [ ] schema 拡張は forward-only? (= 一括 backfill 避ける)
- [ ] judgment-required content に placeholder pattern を用意した? (= AI 初稿 + user edit)
- [ ] user input は regex validate? path traversal mitigation?
- [ ] 必須 field 欠落は explicit error?
- [ ] 過去 user 承認済出力で reproduce 検証した? (= validity 確認)
- [ ] yaml の自動 edit を避けて print reminder にした?
- [ ] **SoT の home が lifecycle で移動するなら**: 全 consumer を grep で洗い出し共有 resolver 経由に redirect した? prune は新 home に移った field だけ (field-scoped)? (§1 Pattern)
- [ ] **状態の field に値を足す・遷移を変えるなら**: 許可の一覧 (`status in (…)`) で絞る consumer を field 名と定数名の両方で grep し、 新しい値を受けるか除くかを consumer ごとに決めた? ([#new-state-value-allowlist-consumers](#new-state-value-allowlist-consumers))
- [ ] **無人実行なら**: 自動 publish は推測ゼロの変換だけ? 導出不能 field は事前入力 (armed) or surface? (§7)
- [ ] **高 stakes な無人 publish なら**: push 手前に fresh-eyes adversarial な AI 検証ゲート (= 別呼び出しで「間違いを探せ」、 clean だけ push・疑義は hold+surface) を足した? (§7 Pattern)
- [ ] **無人 commit なら**: clean∧ff-only-or-abort → build 検証 → 失敗 revert → commit → push retry を mechanize した? SoT source repo の dirty gate は read/write path に targeted + commit は path 限定? (§7 #targeted-dirty-gate)
- [ ] **無人で curated file を auto-edit するなら**: surgical text-edit + 再 parse integrity (round-trip でなく)? human/machine 共有なら ownership marker で人手所有を保護? (§8)
- [ ] **上流が下流より雑なら**: 純 mirror が品質回帰しないか? 安全 subset だけ auto・残りは surface? (§8)
- [ ] **ownership marker で重複が温存され下流を実質 pipeline/AI しか編集しないなら**: overlay (source + overrides → generated artifact) へ昇格を検討? (= 純導出行は重複ゼロ、 判断データは overrides 1 home、 下流は手編集禁止の生成物。 §8)
- [ ] **同一 yaml を 2 parser (js-yaml + PyYAML) が読むなら**: YAML 1.1 の `no/yes/on/off` boolean key 食い違いを確認? (§8)
- [ ] **index / 逆引き table を作るなら**: 全 ingest 経路と読み手が**同じ正規化関数**を通っている? 実データの key 分布を数えた? 揺れた表記の selftest fixture を置いた? (§11 [#multipath-key-normalization](#multipath-key-normalization))

## <a id="date-driven-firing"></a>10. 期限つき機会 DB の発火設計 (= status でなく日付で発火 + anchor 切れ invariant)

### 規律 3 点

1. **人手更新される status field を発火条件にしない。** status は「人が最後にどう思ったか」
   の記録であって「今それが起きているか」 の事実ではない。 「公募が始まったら status を
   open にする」 型の運用は、 開始を知る者がいなければ誰も更新せず、 **entry が丸ごと
   surface から消える** (= 実例: 助成金 DB で status filter に阻まれた締切が、
   期限の直前まで一度も表示されなかった)。 発火は**日付だけ**で判定し、
   status の drift は同じ行の warning marker として可視化する (= 検出器を増やさない)。
2. **anchor 切れ invariant**: 監視対象の entry は常に「未来の発火日を 1 つ以上持つ」 か
   「明示 exempt (= rolling / concluded / 対象外 priority)」 のどちらかでなければならない —
   これを機械が見張る。 発火日の point-fix は**一度きりの掃除**にしかならない: 締切が
   過ぎるたびに同じ穴が再生する (= 次サイクルの日付を仕込み忘れた entry は黙って過ぎる)。
   invariant 化すると、 穴が再生した瞬間に surface される。
3. **機械が読む field に人間向けの日付注記を書かない。** 「発火は ignition 側 (4/15) が担う」
   のような注記を日付 parser が読む field に書くと、 **注記内の YYYY-MM-DD が締切として
   誤読される** (実例: 偽の締切が surface された)。 field 自身の comment に「この field に
   YYYY-MM-DD を書くと誤読される」 と焼き込み、 注記は日付 pattern を避けた表現にする。

### How to apply

- 発火 predicate は「eligible ∧ 未来の day-precision 日付あり」 のみ。 月精度 (`YYYY-MM`) は
  noise が多ければ発火に使わず、 「日精度に verify する運用」 を促す側に回す
- exempt は entry 側で宣言する (= `cadence: rolling` / `status: concluded` 等)。
  検出器側の除外 list に書くと entry と drift する
- 一括で anchor を仕込んだら、 「締切通過後の世界」 を日付固定 replay して
  invariant が穴の再生を実際に捕まえることを実証してから ship する

## <a id="multipath-key-normalization"></a>11. 複数の link 経路が同じ index を作るなら、key 正規化を単一関数に集約する

index / 逆引き table には **書き手 (= 値を harvest して key を作る側)** と **読み手 (= key で引く側)** がある。
書き手が 2 本以上の経路から値を受け取り、 **一部の経路だけを正規化**すると key 空間が静かに分岐する。
非正規化の経路で書かれた entry は、 読み手の key 形式と永久に一致せず、 **見つからない**。

**この失敗が危険なのは silent だから**: lookup は 0 件を返し、 それは「該当データが無い」 と
区別がつかない。 例外も warning も出ない。 index の上に立つ検出器は healthy と報告し続け、
その裏で対象の一部が恒久的に不可視になる。

### 兄弟の失敗モード (= 同じ family)

| 失敗 | 症状 |
|---|---|
| 経路 A を**読んでいない** | A 経由の link が最初から index に載らない |
| 経路 A を読むが**正規化していない** | 載るが読み手と key 形式が違い、引けない |
| 読み手の 1 つが**共有の正規化関数を使わず独自に読む** | 他の読み手が認識する表記 (短縮形等) を、 その読み手だけが未認識として出し続ける (実測、 [`email-surface-pattern.md#recorded-id-notation`](email-surface-pattern.md#recorded-id-notation)) |

前者を直した時に後者が残るのが典型 (= 「両方の経路を読む」 fix を入れても、
**経路ごとに値の表記が違えば効果は半分**)。 経路を 1 本足す・直す瞬間に必ず
「この経路の値は他経路と同じ形か」 を問う。

### How to apply

- **正規化関数を 1 つだけ定義**し、全 ingest 経路と読み手の両方をそれに通す。
  経路ごとに「こちらは bare id・あちらは prefixed」 と分岐させない
- **正規表現の捕捉群を共有 API の外へ漏らさない**。 Python の `findall()` は捕捉群が 1 個なら文字列、複数なら tuple を返す。表記を増やして捕捉群を足すだけで、直接 `findall()` を呼ぶ別の読み手の key 型が変わる。正規化関数は最終的な文字列 key を返し、正規表現を変えたら全消費者の selftest を回す。
- **実データの key 分布を数えてから判断する**。 「規約上こう書くはず」 は当てにならない —
  記録は人間や複数 session が書くので表記揺れは必ず混ざる (実測例: 「bare id で書く」
  と doc に明記された field に、 prefixed 形式が 107 entry 混在していた)
- **selftest に揺れた形式の fixture を置く** (= bare と prefixed の両方、 および
  両経路が同じ対象を別表記で指した時の dedupe)
- **index の外側に invariant 検査を持つ**。 「この集合の全要素は index から到達可能」 型の
  audit があると、 key 分岐は「到達不能」 として顕在化する。 index 自身の検出器は
  key が分岐しても沈黙するので、 **同じ index を使う検査では発見できない**

### 実例 (2026-07)

受信記録 entry → 課題台帳 entry の逆引き index で、 一方の field は正規表現で id を抽出し、
もう一方の field は文字列を verbatim に key にしていた。 後者に `<repo>/TODO:<id>` 形式が
混在していたため、 bare id で引く読み手から 107 entry 分の救援経路が失われていた。
発見は index を使う検出器ではなく、 **独立の到達可能性 audit** が「返信待ちの送信が
どの open 課題からも到達不能」 と報告したことによる。

---

---

### 関連 convention

- 既存 [convention-design-principles.md §2](../docs/convention-design-principles.md#no-duplicate-rules) 「ルールの重複を避ける」 は **規約** の単一ソース化、 本 convention §1 は **データ** の単一ソース化。 思想は同じ
- [scientific-computing.md](scientific-computing.md): 計算結果 artifact の保存規律 (= 似たテーマ、 個別 domain)

## <a id="silent-sentinel-serialization"></a>12. 「無い」 を表す値は、 経路のどこかで文字列に化けて invariant を素通りする

集計 pipeline で「未実施 / 該当なし」 を `null` (Python の `None`、 YAML の `null`) で
表すのは正しい。 危険なのは **その値が層をまたぐとき**で、 sentinel は静かに型を変える:

- `f"{k}: {v}"` に `None` を入れると **文字列 `"None"`** になる。 YAML で読み戻すと
  `null` ではなく 4 文字の文字列 ∴ `x is None` が false、 `--check` は「不一致」 を
  大量に出すが、 その不一致は**データの誤りでなく直列化の誤り**。
- 表示層で `f"{v:>6}"` に `None` を渡すと **TypeError で落ちる**。 落ちた場所が
  「集計 → 表示 → 書き込み」 の途中だと、 **書き込みに到達しないまま「実行した」 と
  読み違える** (= 標準出力に途中までの表が出ているので成功に見える)。

### 規律

1. **sentinel の直列化を明示する**。 `None` を文字列化する経路を作らない
   (= `"null" if v is None else v` を書き出し関数の 1 箇所に置く)。
2. **selftest に sentinel の往復を入れる**。 「書いて読み戻して `is None`」 まで見る。
   値の一致だけを見る test は文字列 `"None"` を通してしまう。
3. **表示は sentinel 安全に**。 集計層が `None` を返しうるなら、 表示側は必ず
   `"—"` 等へ落とす。 表示で落ちると**書き込み step に到達しない**。
4. **「検査が大量に落ちた」 ときはデータでなく経路を疑う**。 全件が同じ形で落ちるなら
   個々の値ではなく直列化/読み戻しが原因のことが多い。

初出: 成績集計の pipeline。 未受験者を `total: null` で表す設計は正しかったが、
書き出しで `"None"` に化けて `--check` が 42 件の偽の不一致を出し、 さらに表示側の
TypeError で `--write` が実行されていなかった (= 2 つが同時に起きて、 症状が
「書けているのに検査が落ちる」 に見えた)。

## <a id="derivation-covers-non-participants"></a>13. 導出は「対象になった集合」 でなく「対象になりうる集合」 を走査する

複数の入力を合算する導出 (= 成績・請求・在庫の集計) で、 **主たる入力に現れる ID
だけを回す**と、 副次入力にしか現れない対象が丸ごと落ちる。 落ちた対象は
「値 0」 として表示されるので、 **欠測と 0 が区別できない**まま下流に流れる。

- ✗ `for x in 主入力:` … 主入力に無い対象は存在しないことになる
- ✓ `for x in (主入力 ∪ 副入力1 ∪ 副入力2 ∪ 母集団):` … 母集団を持っているなら必ず含める

⚠️ **「主たる入力」 を無意識に母集団だと思い込む**のがこの失敗の本体。 主入力は
たいてい「参加した人」 であって「対象者」 ではない。

初出: 成績集計の pipeline。 手書きの提出物の転記に現れる学生だけを走査していたため、
**試験を欠席した学生が実際に取っていたレポート点・実験点が消えた** (= 合計 0 と
表示されるが、 実際には満点を取っている者が複数いた)。 母集団 (履修者名簿) を
走査集合に加えて解消。

## <a id="display-bound-field-purity"></a>14. 下流出力に直結する field に、 人間向けの注記を同居させない

DB / yaml の 1 field が **生成物にそのまま印字される** (= 掲示物・公開ページ・定型メール・様式) とき、
その field は「人間が読むメモ欄」 ではなく **出力そのもの**である。 ところが field は編集する人間から
見ると常にメモ欄に見えるので、 運用の都合 (= 期間・状態・確認事項) が自然に混入する:

- 所属を持つ人物 DB の `affiliation` に滞在期間の注記を書く → **掲示ポスターにその期間が印字される**
- 様式の label セルに説明文を書く → 印刷物に説明文が出る (= [`office-automation.md`](office-automation.md) の label 上書き系と同根)

**規律**:

1. **field の purity を宣言する**: 出力に流れる field は「対外表示可能な値のみ」 と comment で明示し、
   運用注記は `notes` 等の **出力に流れない field** に置く (= 分けるのが唯一の確実な防御。
   「短く書けば大丈夫」 は判断であって invariant ではない)。
2. **新しい consumer を足す瞬間に既存 field を疑う**: field は元々「人が読む台帳」 として始まり、
   後から生成物の入力に昇格することが多い。 **昇格の瞬間が混入の検査点** —
   既存全 record をその field について一度目視する (= 昇格前に書かれた注記は例外なく混入候補)。
3. **出力の目視で拾えたものは field 側で直す**: 生成物を見て気づいた不要語を生成物側で削ると、
   同じ field を読む他の consumer (= 別の mail template / 別の頁) では直らない。
   直すのは常に SoT field 側。

初出: 2026-09。 人物 DB の所属欄に書かれた滞在期間が、 そこから自動生成される掲示物に
そのまま印字されていた (= 対外に出す情報ではない)。 同じ field は告知メールの
「所属 + 役職」 組み立てにも使われており、 生成物側で消しても別経路に残る構造だった。

## <a id="external-ledger-snapshots"></a>外部の公式システムの値を時系列で追う — 読むたびの不変の記録 + 派生 DB

公式の残高・伝票が外部のシステム (機関の会計・予算管理の画面など) にしかなく、 手元では計画用の台帳を持っている形。 手元の台帳の「残高」 の文を読むたびに上書きすると、 時系列は git の履歴からしか追えず、 どの伝票がいつ現れ・いつ状況が変わったかが見えない (実測)。

- **読むたびに 1 file の記録を残し、 書き換えない** (JSON。 読んだ時刻・読んだ経路・合計・伝票ごとの行と中身)。 同じ時刻で中身の違う記録が来たら止める
- **検査を通った記録だけを置く**: 伝票の額の合計 = 画面の合計 (執行額) / 写しの hash の一致 ([`web-tools.md#js-result-to-file-hash`](web-tools.md#js-result-to-file-hash))。 合わなければ置かない
- **DB (SQLite) は記録から作る派生物にし、 git に入れない** — 暗号化した binary は差分が効かず、 作り直すたびに全体が履歴に積まれる ([`repo-history-growth.md`](repo-history-growth.md))。 記録 (text) から何度でも同じ DB が作れる形にし、 DB を直接書き換えない
- **手元の計画の台帳は、 公式の伝票番号で結ぶ** (台帳の各行に番号の欄)。 突き合わせの道具が「台帳に無い伝票」 (= 記録漏れ) と「伝票の無い予定」 (= まだ処理されていない) を出す。 予定の行は台帳が正本、 処理済みの額は記録が正本
- **前回の記録との差分を取り込むたびに出す** (新しい伝票・状況や額の変化・合計の増え方) = 読んだ人が台帳を直す入口になる
- 過去に手で写した値しか無い時点は、 その写しから戻した記録を最初の 1 件にする (「戻した」 印をつけ、 時刻が不明なら仮置きと書く)

## <a id="cross-ledger-join"></a>15. 金額の正本と「何の支払いか」 の正本を分け、 read-only の join で突合する

金額 (取引 ledger = 家計簿 / 銀行明細 / 会計 export) と、 その取引が**何であったか** (domain の fact ledger = 受診記録 / 出張記録 / 備品台帳) は SoT を別に持つ。 金額側を domain ledger に転記すると二重 SoT になり、 domain 側を金額 ledger の category 欄に押し込むと外部 service の自動分類 (= 誤る) に fact が従属する。

pattern:
- **金額の正本 = 取引 ledger、 結びつきの正本 = domain ledger** (domain 側は取引 row への参照 `cost_ref` と写し `cost_jpy` を持つ。 写しは突合で常に検算される値として持つ)
- **突合 tool は read-only** で 4 面を出す: (a) 突合済 (b) 金額側にあって domain 側に無い = intake 候補 (c) domain 側にあって金額側に無い = 現金払い or 未取込 (d) 年次合計 (税務等の下流入力)
- **判定は category に頼らず、 domain 側の相手先 alias (店名・機関名の別表記 = 半角カナ等) で照合する** — 外部 service の自動分類の誤りが (a) の warning としてそのまま浮く (実例: 病院支払いが「食費」 に分類されていたのを alias 一致で検出 → 元 service 側を修正)
- alias は domain ledger の相手先 entry に持たせ、 tool に hard-code しない (tool は平文で公開可、 PII は暗号化側)

実例: 受診 ledger ⇄ 家計簿 CSV の join tool を初回実行すると、 年次医療費が即出ると同時に、 自動分類の誤り・記録漏れの受診・未取込の明細が一度に見えた。 関連: [`#single-source-of-truth`](#single-source-of-truth) (soft duplication の一般則)、 [`machine-route-first.md #internal-endpoint-replay`](machine-route-first.md#internal-endpoint-replay) (検出した誤分類を元 service 側で直す経路)。
