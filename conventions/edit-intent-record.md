<!-- doc-meta
when: 決めた直しの一覧どおりに、 AI に原稿・ノートを書き直させる依頼を書くとき (どこをなぜ変えたかを後で追えるように) + 自分 (AI) がその書き直しを commit する前 + 書き直しの差分を著者が採るか決めるとき
category: paper
summary: 案内だけの file。 正本は別の公開 repo ai-collaboration の conventions/edit-intent-record.md (書き直し 1 回ごとに、 変更の塊 → 決定・種類 の対応表を残す。 決定に無い変更は裁量として分け、 削除は全文を添える。 検査の道具つき)
-->
# edit-intent-record.md — 案内 (正本は ai-collaboration)

**正本 = <https://github.com/odakin/ai-collaboration/blob/main/conventions/edit-intent-record.md>** — AI による原稿改稿の意図の記録と、 実装の作業規律。 この file は索引から正本へ行くための案内で、 規則は書いていない。

読み方: 隣に clone があれば [`../../ai-collaboration/conventions/edit-intent-record.md`](../../ai-collaboration/conventions/edit-intent-record.md)。 無ければ公開の原文を読む (読むだけなら clone は要らない):

```bash
curl -fsSL https://raw.githubusercontent.com/odakin/ai-collaboration/main/conventions/edit-intent-record.md
```

長いので、 先に見出しを見て (`| grep -n '^## '`)、 要る節だけを読む (`| sed -n '<始め>,<終わり>p'`)。
