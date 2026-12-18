<!-- doc-meta
when: 人 (窓口・取引の相手・共同研究者・別 session の worker) に頼む文で相手に求める条件を書く前 + 様式の記入・署名・押印を人に頼む前 + 依頼書・掲示板の依頼の完了条件を書く前 + 自分の作業の確かめの項目を立てる前
category: harness-core
summary: 頼む・求める・確かめる条件を 1 つずつ、 出どころ (様式の指示・規程・頼んだ人の言葉・前に通った実例) があるかと、 それが無いと目的が果たせないかの 2 問で絞り、 出どころの無い条件を書かない。 様式の欄の名 (Manager・責任者など) を誰が書くかの指定と読まない。 迷ったら低い方で頼み、 足りなければ断られてから足す
-->
# 頼む条件は出どころの分だけにする (requirements from source)

<a id="rule"></a>**人に頼む条件・様式の記入の頼み・担当への受け入れの条件・自分の確かめを書くときは、 条件を 1 つずつ次の 2 問に通し、 出どころの無い条件は書かない。**

1. **出どころがあるか** — 様式の指示・規程・頼んだ人の言葉・前に同じ頼みが通った実例のどれかが、 その条件を求めているか。
2. **それが無いと目的が果たせないか** — その条件を外した頼みで、 頼む目的 (書類が受理される・成果が使える) が果たせなくなるか。

2 問目に「果たせる」 と答える条件も、 相手の手間を増やすだけなので頼みに足さない。 2 問は、 頼む文を書き終えてから、 その中の条件 (求める書類・記載事項・誰がするか・形式・期限・確かめの基準) を 1 つずつ数えて当てる。

**Why**: agent は、 様式の文言・念のための用心・一般の慣行から条件を足し、 相手の仕事を出どころの無い分だけ難しくしやすい (実測)。 足した条件は、 頼む側には丁寧な頼みに見え、 受ける側には越える理由の無い段になる。 相手が応じられなければ頼みそのものが止まり、 低い条件で頼み直す往復が増える。

## <a id="field-label-not-signer"></a>様式の欄の名は、 誰が書くかの指定と読まない

様式の欄の名 (Manager・責任者・代表者など) は欄の役を言うだけで、 その欄を誰が埋めるかは相手のふだんの運用が決める。 頼むときは記入と署名か印を頼み、 誰が署名するかを指定しない。 欄の名をそのまま条件にすると、 相手のふだんの運用で通る頼みが、 その役の人を探す頼みに変わる (実測)。

## <a id="ask-low-first"></a>迷ったら低い方で頼む

条件を付けるか迷ったら、 付けない方 (低い方) で頼む。 足りなければ、 断られてから足せば済む。 先に高い方で頼むと、 相手が応じられない条件で頼みが止まり、 頼み直しの往復が要る。

## <a id="where-it-applies"></a>当てる場面

- **人に頼む文** (窓口・取引の相手・共同研究者へのメール): 求める書類・記載事項・形式・期限。 送る前の点検の項目に入れておく (相手に頼む問いの縮め方 = [`research-email.md#shrink-the-ask`](research-email.md#shrink-the-ask))。
- **様式の記入・署名・押印の頼み**: 上の [欄の名の節](#field-label-not-signer)。
- **担当への依頼書の完了条件** (別 session の worker・共同研究者の AI): 完了条件の 1 項目ずつに、 頼んだ人の言葉・確認済みの方針・規程の出どころを持たせる。 出どころの無い項目は受け手の成果を落とす理由になり、 検収の往復を増やす ([`policy-before-implementation.md#acceptance-from-source`](policy-before-implementation.md#acceptance-from-source)。 値を書ける項目だけを並べる形 = [`multi-session-coordination.md#acceptance-items-with-values`](multi-session-coordination.md#acceptance-items-with-values))。
- **自分の確かめ** (検査の項目・照合の基準・見せる前の自分の点検): 出どころの無い基準で自分の成果を落とすと、 作業が長くなり、 頼まれていない直しが混ざる。

## <a id="recording-cases"></a>事例を公開の層に記すとき

この規則を当てた事例を公開の層に記すときは、 来歴を「実測」 とだけ書き、 用務・相手・書類の名を書かない ([`../CLAUDE.md#owner-activity-facts`](../CLAUDE.md#owner-activity-facts))。 個別の事例は非公開の記録に置く。

関連: [`policy-before-implementation.md#no-scope-beyond-owner-words`](policy-before-implementation.md#no-scope-beyond-owner-words) (本人の依頼の語を、 依頼書で別の作業に言い換えて足さない = 頼む作業の側の同じ線) / [`research-email.md#draft-against-known-constraints`](research-email.md#draft-against-known-constraints) (相手がもう言ったことと突き合わせてから下書きを見せる)。
