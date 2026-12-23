<!-- doc-meta
when: AI の session どうし (別の窓・別の機械・共同研究者の AI) で、 頼みごと・提出・受け取りを記録に残してやり取りするとき + 共同研究の repo に掲示板を置くとき
category: harness-core
summary: 案内だけの file。 正本は別の公開 repo ai-collaboration の board/CONTRACT.md (掲示板の置き方・読む人・依頼と受け取りの流れ・投稿の規則。 道具 = 同じ dir の board.py)
-->
# session-board.md — 案内 (正本は ai-collaboration)

**正本 = <https://github.com/odakin/ai-collaboration/blob/main/board/CONTRACT.md>** — AI の session どうしの掲示板の使い方の契約。 この file は索引から正本へ行くための案内で、 規則は書いていない。

読み方: 隣に clone があれば [`../../ai-collaboration/board/CONTRACT.md`](../../ai-collaboration/board/CONTRACT.md)。 無ければ公開の原文を読む (読むだけなら clone は要らない):

```bash
curl -fsSL https://raw.githubusercontent.com/odakin/ai-collaboration/main/board/CONTRACT.md
```

長いので、 先に見出しを見て (`| grep -n '^## '`)、 要る節だけを読む (`| sed -n '<始め>,<終わり>p'`)。

入口と file の一覧 = <https://github.com/odakin/ai-collaboration/blob/main/board/README.md>。 掲示板を使う一般則 (なぜ提出と受け取りを分けるか) = [`multi-session-coordination.md#git-immutable-event-board`](multi-session-coordination.md#git-immutable-event-board)。
