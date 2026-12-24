<!-- doc-meta
when: cold-eyes / 盲検 review を別 session に投げる前 / referee 版の原稿を用意する時 / review 結果の独立性を判定する時 / 成果物の一部を見せない窓がある仕事で、 表や README を作る時
category: research-domain
summary: → **移設済 (2026-09-06)**: 正本は ai-collaboration/conventions/cold-eyes-isolation.md (汚染経路 7 口 / 封じた sandbox / spec に書いてよいこと / 審査文書の変種 / 受領後の汚染 grep)。 本 file は旧 anchor を保つ stub
-->
# cold-eyes-isolation.md — 移設済 stub (2026-09-06)

**正本 = [`ai-collaboration/conventions/cold-eyes-isolation.md`](../../ai-collaboration/conventions/cold-eyes-isolation.md)** (layer 1、 public、 GitHub `odakin/ai-collaboration`)。 検証サイクルの platform を `claude-config` (Claude Code の harness) から vendor 中立の箱に分離した (判断 = `ai-collaboration/DESIGN.md`)。 git 履歴は移設先に `format-patch` で持ち込み済 (本 file の履歴も残る)。

隣に ai-collaboration の clone が無ければ、 公開の原文を読む (読むだけなら clone は要らない。 頁 = <https://github.com/odakin/ai-collaboration/blob/main/conventions/cold-eyes-isolation.md>)。 長いので、 先に見出しを見て (`| grep -n '^## '`)、 要る節だけを読む (`| sed -n '<始め>,<終わり>p'`):

```bash
curl -fsSL https://raw.githubusercontent.com/odakin/ai-collaboration/main/conventions/cold-eyes-isolation.md
```

旧 anchor は下表で保つ (= 496 件の literal path と `#anchor` link を壊さない)。 新 doc の同名 anchor へ:

| 旧 anchor (この file) | 移設先 |
|---|---|
| <a id="contamination-channels"></a>`#contamination-channels` — 1. 汚染経路 — reviewer session に著者の結論が流れ込む 7 つの口 | [`cold-eyes-isolation.md#contamination-channels`](../../ai-collaboration/conventions/cold-eyes-isolation.md#contamination-channels) |
| <a id="sealed-sandbox"></a>`#sealed-sandbox` — 2. 封じた sandbox の recipe | [`cold-eyes-isolation.md#sealed-sandbox`](../../ai-collaboration/conventions/cold-eyes-isolation.md#sealed-sandbox) |
| <a id="spec-leakage"></a>`#spec-leakage` — 3. spec に書いてよいこと・書いてはいけないこと | [`cold-eyes-isolation.md#spec-leakage`](../../ai-collaboration/conventions/cold-eyes-isolation.md#spec-leakage) |
| <a id="post-check"></a>`#post-check` — 4. 受領後の汚染 check | [`cold-eyes-isolation.md#post-check`](../../ai-collaboration/conventions/cold-eyes-isolation.md#post-check) |
| <a id="external-paper-variant"></a>`#external-paper-variant` — 4.5 変種: 外部論文の検証読み (verify-to-learn) は sandbox でなく deny list  | [`cold-eyes-isolation.md#external-paper-variant`](../../ai-collaboration/conventions/cold-eyes-isolation.md#external-paper-variant) |
| <a id="staged-blind"></a>`#staged-blind` — 段数は「審査 process の段数」 に合わせる (移設後に新設 2026-09; 転送のみ) | [`cold-eyes-isolation.md#staged-blind`](../../ai-collaboration/conventions/cold-eyes-isolation.md#staged-blind) |
