// 文化庁「常用漢字表の字体・字形に関する指針（報告）」の代表音訓索引から、 番号・字・代表音訓を集める (記録)。
// 回し方: 内蔵 browser で https://www.bunka.go.jp/seisaku/kokugo_nihongo/kokugo_shisaku/joyokanjihyo_sakuin/index.html を開き、
// 頁の文脈で (javascript_tool) 下の 3 段を順に回した。 段 2 の出力の字の列を ../outputs/sakuin_kanji.txt に写し、
// 段 3 は ../outputs/mine_first_rle.txt (TSV の最初の音訓の run-length 表、 ../recovered/compare_sakuin.sh が作る) を貼って回した。

// 段 1: 43 頁 (ア〜ワ) の表の行を集める。 列 = 番号 / 字の画像 (alt が字) / 代表音訓 / 配当学年 / 印刷文字の字形の例 …
const links = Array.from(document.querySelectorAll('a')).map(a => a.href)
  .filter(h => /joyokanjihyo_sakuin\/table_\d+_/.test(h));
const uniq = [...new Set(links)];
const out = [];
for (const u of uniq) {
  const t = await (await fetch(u)).text();
  const d = new DOMParser().parseFromString(t, 'text/html');
  for (const tr of d.querySelectorAll('tr')) {
    const c = tr.querySelectorAll('td');
    if (c.length < 4) continue;
    const num = c[0].textContent.trim();
    const img = c[1].querySelector('img');
    const alt = img ? img.alt.trim() : '';
    const rd = c[2].textContent.trim();
    const txt = c[4] ? c[4].textContent.trim() : '';
    out.push([num, alt, txt, rd, u.split('/').pop()].join('\t'));
  }
}
window.__sakuin = out;  // 結果: 2179 行 (頁ごとの見出しの行を含む) / 43 頁

// 段 2: 番号の行だけを取り、 1〜2136 が抜けも重なりも無いかを見て、 字を番号順に 1 本の列にする。
// 結果: rows 2136 / distinct 2136 / dup 0 / missing [] / max 2136 / multi [] (どの alt も 1 字)
{
  const rows = window.__sakuin.map(l => l.split('\t')).filter(r => /^\d+$/.test(r[0]));
  const byNum = {}; let dup = 0;
  for (const r of rows) { if (byNum[r[0]]) dup++; byNum[r[0]] = r; }
  const nums = Object.keys(byNum).map(Number).sort((a, b) => a - b);
  const missing = []; for (let i = 1; i <= 2136; i++) if (!byNum[i]) missing.push(i);
  const kanji = nums.map(n => byNum[n][1]).join('');
  const multi = nums.filter(n => [...byNum[n][1]].length !== 1).map(n => n + ':' + byNum[n][1]);
  JSON.stringify({ rows: rows.length, distinct: nums.length, dup, missing, max: nums[nums.length - 1], multi, kanji });
}

// 段 3: 代表音訓を、 TSV の最初の音訓 (run-length 表を展開) と番号ごとに比べる。 結果: {"mine":2136,"theirs":2136,"diffs":[]}
{
  const mine = '<../outputs/mine_first_rle.txt の中身>';
  const mineList = [];
  for (const p of mine.split(',')) { const [r, n] = p.split('*'); for (let i = 0; i < +n; i++) mineList.push(r); }
  const rows = window.__sakuin.map(l => l.split('\t')).filter(r => /^\d+$/.test(r[0])).sort((a, b) => a[0] - b[0]);
  const diffs = [];
  rows.forEach((r, i) => { const t = r[3].replace(/\s+/g, ''); if (t !== mineList[i]) diffs.push((i + 1) + ':' + r[1] + ':' + t + '≠' + mineList[i]); });
  JSON.stringify({ mine: mineList.length, theirs: rows.length, diffs });
}
