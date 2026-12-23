<!-- doc-meta
when: claude-config か ai-collaboration の clone を書き換えたが、 自分は push できないとき + commit したのに push を断られたとき + 「層1 の repo に upstream へ入っていない変更がある」「最新にできなかった」 の知らせが出たとき + 層1 への改善案を PR で出す・出した PR の後を片付けるとき
category: harness-core
summary: 層1 の repo (claude-config・ai-collaboration) を push できない人の手元の変更を、 fork からの PR に運ぶ流れの正本。 気づく 3 つの入口 (turn の終わり・session の開始・共同研究者の点検)、 道具 scripts/upstream-pr.py の段の順、 出す PR を全部並べて 1 回だけ聞く確認、 公開の前の漏洩の検査と機械が見ない言い換え、 PR の中身の形、 手元の main の戻し方、 PR にしない変更の置き場、 Codex での違い
-->
# 層1 の手元の書き換えを PR に運ぶ

層1 の repo (claude-config・ai-collaboration) に push できるのは持ち主だけ。 ほかの人の手元で直した変更は、 fork からの PR でしか upstream に入らない。 出さずに置くと 2 つ困る: 直しが他の人に届かない、 その clone の最新化が止まり続ける。 だから **手元で書き換えたら PR にするのを既定にする**。

手順は道具 1 本 [`scripts/upstream-pr.py`](../scripts/upstream-pr.py) が持つ。 段・終了値・判定の細部の正本はその file の冒頭で、 ここは流れと決めごとだけを書く。 持ち主 (push できる人) の機械では道具が黙り、 これまでどおり直接 commit + push する。

## <a id="entries"></a>気づく 3 つの入口

どれも同じ道具を呼ぶ。 自分で確かめるときは `python3 scripts/upstream-pr.py status`。

| 入口 | いつ出るか | 役目 |
|---|---|---|
| turn の終わり (`hooks/session-commit-nudge.sh`) | その session が層1 の repo を書き換え、 その人が push できないとき。 「commit + push」 の代わりに PR の道を出す | 主な入口。 なぜ直したかを知っているのは書き換えた session だけ = PR の本文を書けるのはこの時点 |
| session の開始 (`hooks/session-start-upstream-pr.sh`) | 手元の変更・準備してまだ出していない PR・出した PR (閉じるまで) のどれかが在るとき | 人が手で直した分と、 前の session の残りを拾う。 merge された PR の手元の branch もここで片付ける |
| 共同研究者の点検 ([`shared-repo.md#sibling-repo-auto-clone`](shared-repo.md#sibling-repo-auto-clone) の repo 行) | 隣の clone を最新にできず、 手元の変更があるとき | `setup.sh` を回していない人に届く |

## <a id="flow"></a>流れ

1. **準備** — `prepare --repo <clone> --slug <短い名> --title <題>`。 変更を upstream の最新から切った branch に移し、 漏洩の検査を回し、 本文の雛形を作る。 まだ何も公開しない。 別々の改善が混ざっていれば `--paths` / `--commits` で分け、 **1 PR = 1 つの改善**にする。
2. **本文を書く** — 何が困ったか (一般形)・何を変えたか・どう確かめたか。 確かめ = 変更に当たる検査と `bash scripts/run-all-checks.sh`。 落ちた検査は、 自分の変更で落ちたのか main でも落ちるのかを書く。 OS の違いが関わる変更は確かめた OS を書く。
3. **言い換えの漏洩を読む** — [下の節](#leak-check) の問いを PR ごとに 1 回当てる。
4. **1 回だけ聞く** — [下の節](#ask-once)。
5. **出す** — 本人の OK の後に `send --yes`。 漏洩の検査がもう一度走り、 通ったときだけ fork に push して PR を作る。
6. **手元を戻す** — `restore`。 手元の main が upstream に揃い、 最新化がまた進む。 変更は PR の branch と backup の ref に残る。
7. **報告** — 出した PR の link と 1 行の要約を返事に書く。 閉じた PR の後片付け (`after`) は session の開始の hook が回す。

## <a id="ask-once"></a>確認は turn に 1 回、 出す PR を全部並べて

PR は公開の発信なので、 **本人の明示の OK の後に出す**。 手間は問いの数で減らす:

- 聞く前に `prepare` を全部の PR で済ませ、 その turn で出す PR を並べて **1 回だけ**聞く。 1 PR 1 行 = 題・変えた file・漏洩の検査と言い換えを読んだ結果。 答えは 1 語で足りる形にする。 PR ごとには聞かない。
- 締めの sweep の中でも同じ = 締めの最後の 1 問にまとめる ([`closing-sweep.md#upstream-pr`](closing-sweep.md#upstream-pr))。
- 選択肢は 3 つ: PR にする / 個人層に移す / 捨てる。 **「手元に置いたまま」 を選択肢に入れない** = 選ばれるとその clone の最新化が止まり続け、 同じ知らせが毎回出る。
- 答えが「個人層に移す」「捨てる」 なら、 準備した branch を `drop --repo <clone> --slug <名>` で捨ててから `restore` する。 `restore` だけでは準備済みの記録が残り、 session の開始の hook が同じ知らせを出し続ける (捨てた中身は backup の ref に残る)。
- 答えが無いまま session が終わるときは、 準備した branch を残して終える (次の session の開始の hook がまた出す)。 答えの無いことを OK と読まない。

## <a id="leak-check"></a>公開の前の漏洩の検査

**fork に push した時点で中身は公開されている** (公開 repo の fork は公開)。 upstream 側の review や CI は main を守るだけで、 PR の中身の公開は止めない = 検査は push の前に済ませる。

- 道具が PR に載る面の全部 (足した行・commit の message・新しい file の名前・branch 名・題と本文・author の email) を、 公開 repo の commit の検査と同じ engine に通す。 走れなければ出さない。
- <a id="neighbour-repos-as-source"></a>隣にある private な repo の文を、 逐語の検査の源に自動で足す。 個人層を持たない人でも、 共同研究の原稿や記録の文がそのまま PR に上がるのを止めるため。
- **言い換えは機械に掛からない**。 `prepare` の後に agent が「この PR から、 本人・第三者・未公開の原稿について何が分かるか」 を PR ごとに 1 回読み、 結果を確認の問いの行に書く (問いの正本 = [`../CLAUDE.md#non-identifier-content-leak`](../CLAUDE.md#non-identifier-content-leak) とその下の 2 項)。 直したきっかけの事例は、 PR でなく自分の個人層か作業 repo の記録に残す。
- 検査を手元の都合で外さない。 誤検出なら、 検査を直す PR を別に出す。

## <a id="not-a-pr"></a>PR にしない変更

- **その機械だけの調整** — 層1 の clone に置かず個人層に置く (個人層の hook の連鎖・手元の設定 file)。 移してから `restore`。
- **本人の流儀や個人の事実** — 個人層 ([`../docs/personal-layer.md`](../docs/personal-layer.md))。
- **保護された file (規則・検査・hook・設定) の変更** — PR にはできるが、 直す前に本人の裁定が要る線は手元の書き換えと同じ ([`agent-rule-ownership.md#additive-and-free-zones`](agent-rule-ownership.md#additive-and-free-zones))。 PR を出す OK は、 その裁定の代わりにならない。

## <a id="when-stuck"></a>止まったとき

- **`gh` が無い・login していない** — 道具が入れ方の 1 行を出す。 本人が 1 回 login すれば次から通る。 それまでは status が毎回出す = 覚えておくよう頼まない。
- **sandbox で `.git` に書けない・network が無い (Codex など)** — 道具が終了値 4 と、 承認の要る command の形を出す。 その 1 本を承認の要る command として出す (承認の画面に PR の題と file が出る)。 sandbox の側の見分け = [`codex-desktop-triage.md#sandbox-git-dir-readonly`](codex-desktop-triage.md#sandbox-git-dir-readonly)。
- **変更が upstream の最新とぶつかる** — `prepare` が止まる。 本人の作業ツリーは動いていない。 ぶつかった file を upstream の今の版で読み直し、 まだ要る変更だけを作り直す。
- **PR が merge されずに閉じた** — `after` が 1 回だけ伝える。 理由を PR で読み、 直して出し直すか、 個人層に移すか、 捨てるかを本人に聞く。

## <a id="codex"></a>Codex での違い

道具と流れは同じ。 turn の終わりと session の開始の自動の知らせは Claude Code の hook なので、 Codex では**層1 の repo を書き換えた turn の終わりに自分で `status` を打つ**。

## <a id="maintainer-side"></a>受け取る側 (持ち主)

merge の前に、 PR の各 commit の message と説明文を commit message の検査に通し、 author をそのまま渡す ([`confidential-repo-boundary.md#external-pr-squash-author`](confidential-repo-boundary.md#external-pr-squash-author))。 出す側の検査は個人層の一覧を読めない人の手元で走るので、 main の前の 2 段目として残す。
