---
name: value-defense
description: 弁護役を立てる (仕事の価値を守る側を、 別の窓の AI に受け持たせる)。 user が「弁護役を立てて」「弁護して」 と言ったとき、 または自分の論文・申請書・道具・授業・記事について、 AI か人に「既知と言われた」「当たり前と言われた」「意義が小さいと言われた」「似たものがもうあると言われた」 と話して、 題・主張・続けるかどうかを変えようとしているときに、 見立てや直す案を答える前にまず起動する。 AI 自身が仕事の価値に疑いを述べて、 それが題や主張に及ぶときも起動する。 起動しない = 先入観のない査読・盲検・間違い探し、 式や数値の検算、 先行研究の調べもの、 文を短くする・要らない文を選ぶ、 査読への返答書き。 Start an advocate in a fresh session when an AI or a referee called the user's work already known, obvious or minor, before changing its title or claims.
---

# value-defense — 弁護役を立てる

**手順の正本 = 公開 repo ai-collaboration の `conventions/value-defense.md`、 弁護役への依頼文 = 同じ repo の `docs/value-defense-quickstart.md`。** 答える前に 2 つとも読んで、 そのとおりにする (ここには写していない)。

読み方: claude-config の隣に ai-collaboration の clone があれば (普通は `~/Claude/ai-collaboration/`)、 その 2 つの file。 無ければ公開の原文を読む (clone しない・頼まない):

```bash
curl -fsSL https://raw.githubusercontent.com/odakin/ai-collaboration/main/conventions/value-defense.md
curl -fsSL https://raw.githubusercontent.com/odakin/ai-collaboration/main/docs/value-defense-quickstart.md
```

- 読む順: 正本の 1 (誤りの指摘と、 価値への疑いを分ける) → 2 (弁護役の起こし方の順と、 渡すもの) → 6 (依頼文の使い方) → 3・4 (往復と、 決める人)。 論文でない仕事なら 7 も。
- この窓は起こす側で、 弁護役にはならない (理由と起こし方 = 正本の 2)。
- どちらも読めない環境では、 そう言って、 人が読む 1 頁 <https://github.com/odakin/ai-collaboration/blob/main/docs/value-defense-quickstart.md> の link を user に渡す。
