// google-site-embeds.js — 公開された Google サイトの全ページをたどり、 埋め込まれた・リンクされた Drive の file / フォルダの id とフォームの URL を一覧にする (読むだけ。 browser の tab の中で走らせる)
//
// 用途: 組織の「様式集」「手引き」 の Google サイトの中身を、 画面で 1 つずつ落とさずに全部取るときの 1 段目。 サイトに並ぶ file の多くは
//       埋め込まれた Drive のフォルダ = ここで id を拾い、 file の名前・更新日・ハッシュと中身は Drive の API で読む (正本 = conventions/web-tools.md#google-site-embeds)。
// 使い方: そのサイトを読める account でログイン済みの browser で、 サイトのどれかのページを開き (組織の中だけのサイトは URL に ?authuser=<address> を付ける
//         = 付けないと、 ログイン済みでもアカウントを選ぶ画面に飛ぶことがある)、 この file の中身を拡張の javascript_tool か開発者ツールの console に渡す。
//         サイトの範囲と authuser は、 開いているページの URL から取る。
// 出力: 先頭 = ページの数、 以下 [ページ | 種類 | id か URL | 表示の名前] の行。 種類 = 埋め込み / リンク / フォーム。 長い文字列は途中で切られることがあるので、 配列のまま返す。
// ⚠️ 見つけるのは、 サイトの中のリンクで辿れるページだけ。 ページに直に貼られた (Drive の file でない) 物は出ない。 読めなかったページは「読めない」 の行になる。
const plain = p => decodeURIComponent(p.replace(/\/$/, '').replace(/^\/u\/\d+/, ''));
const parts = plain(location.pathname).split('/').filter(Boolean);
const base = '/' + parts.slice(0, parts[0] === 'a' ? 3 : 2).join('/');
const auth = new URLSearchParams(location.search).get('authuser');
const inside = u => { try { const x = new URL(u, location.origin), p = plain(x.pathname); return x.hostname === location.hostname && (p === base || p.startsWith(base + '/')) ? p : null; } catch (e) { return null; } };
const real = u => { try { const x = new URL(u, location.origin); return x.hostname.endsWith('google.com') && x.pathname === '/url' ? (x.searchParams.get('q') || u) : x.href; } catch (e) { return u; } };
const idOf = u => (String(u).match(/\/d\/(?!e\/)([\w-]{20,})/) || String(u).match(/[?&]id=([\w-]{20,})/) || String(u).match(/folders\/([\w-]{20,})/) || [])[1] || '';
const queue = [...new Set([base, plain(location.pathname)])], seen = new Set(queue), rows = [];
async function visit(p) {
  const at = p.slice(base.length) || '/';
  let t;
  try {
    const r = await fetch(p + (auth ? '?authuser=' + encodeURIComponent(auth) : ''), { credentials: 'include' });
    if (!r.ok) { rows.push([at, '読めない', String(r.status), '']); return; }
    t = await r.text();
  } catch (e) { rows.push([at, '読めない', String(e).slice(0, 60), '']); return; }
  const d = new DOMParser().parseFromString(t, 'text/html');
  for (const a of d.querySelectorAll('a[href]')) {
    const h = real(a.getAttribute('href')), n = inside(h), name = a.textContent.trim().slice(0, 60);
    if (n) { if (!seen.has(n)) { seen.add(n); queue.push(n); } continue; }
    if (/forms\.gle|docs\.google\.com\/forms/.test(h)) rows.push([at, 'フォーム', h.split('?')[0], name]);
    else if (idOf(h)) rows.push([at, 'リンク', idOf(h), name]);
  }
  for (const e of d.querySelectorAll('[data-embed-doc-id]')) rows.push([at, '埋め込み', e.getAttribute('data-embed-doc-id'), (e.getAttribute('aria-label') || '').slice(0, 60)]);
}
while (queue.length) await Promise.all(queue.splice(0, 6).map(visit));
[seen.size + ' ページ', ...new Set(rows.map(r => r.join(' | ')))]
