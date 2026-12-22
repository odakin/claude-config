// katex-known-commands.mjs — Claude の desktop アプリの KaTeX が知っている、 英字の命令の名を数え、 hook の持つ一覧と照らす
//
// 使い道: アプリの版が上がった後に、 hooks/chat-math-render-guard.py の KATEX_NAMES が合っているかを確かめる
//         (規則 = conventions/chat-math-rendering.md#katex-command-list)。 読むだけで、 アプリにも repo にも書かない。
// 準備 (macOS。 node が要る):
//   1. python3 scripts/claude-app-bundle.py grep 'Undefined control sequence' --where renderer
//      → 画面の JS を ~/Library/Caches/claude-app-bundle/ に展開し、 KaTeX の入った file の名を出す (19.39161.7 では cf1a02a1a-*.js)
//   2. node docs/examples/katex-known-commands.mjs <その file の path>                                       = 一覧を出す
//      node docs/examples/katex-known-commands.mjs <その file の path> hooks/chat-math-render-guard.py       = 照らす (食い違えば終了値 1)
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , chunk, guard] = process.argv;
if (!chunk || !fs.existsSync(chunk)) { console.error('usage: node katex-known-commands.mjs <KaTeX の chunk> [chat-math-render-guard.py]'); process.exit(2); }

// chunk と、 それが import する隣の file を一時 dir に写して読む (アプリの展開先に package.json を置かないため)
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'katex-known-'));
fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
const copy = f => {
  const to = path.join(tmp, path.basename(f));
  if (fs.existsSync(to)) return;
  const src = fs.readFileSync(f, 'utf8');
  fs.writeFileSync(to, src);
  for (const m of src.matchAll(/(?:from|import)\s*"\.\/([^"]+\.js)"/g)) copy(path.join(path.dirname(f), m[1]));
};
copy(chunk);
globalThis.document ??= { compatMode: 'CSS1Compat' };          // KaTeX は読み込みの時に文書の型だけを見る
const quiet = { log: console.log, warn: console.warn, error: console.error };
console.log = console.warn = console.error = () => {};         // \show などの出力を止める
let known;
try {
  const mod = await import(pathToFileURL(path.join(tmp, path.basename(chunk))).href);
  const katex = Object.values(mod).find(x => x && typeof x.renderToString === 'function');
  if (!katex) throw new Error('この chunk に KaTeX が無い');
  const undef = n => {                                         // 引数の数や場所の誤りは「知っている」 に入れる
    for (const t of [`\\${n}`, `\\${n}{x}`, `x\\${n} y`]) {
      try { katex.renderToString(t, { displayMode: true, throwOnError: true, strict: false }); return false; } catch (e) {
        if (!new RegExp(`Undefined control sequence: \\\\${n}(?![A-Za-z])`).test(e.message)) return false;
      }
    }
    return true;
  };
  const names = new Set([...fs.readFileSync(chunk, 'utf8').matchAll(/\\\\([A-Za-z]+)/g)].map(m => m[1]));
  known = [...names].filter(n => !undef(n)).sort();
} finally { Object.assign(console, quiet); fs.rmSync(tmp, { recursive: true, force: true }); }

if (!guard) { console.log(known.join('\n')); process.exit(0); }
const m = /KATEX_NAMES = frozenset\("""\n([\s\S]*?)\n"""\.split\(\)\)/.exec(fs.readFileSync(guard, 'utf8'));
if (!m) { console.error('KATEX_NAMES が見つからない: ' + guard); process.exit(2); }
const have = new Set(m[1].split(/\s+/)), app = new Set(known);
const lack = known.filter(n => !have.has(n)), extra = [...have].filter(n => !app.has(n));
console.log(`アプリ ${known.length} / hook ${have.size} / 足りない ${lack.length} ${lack.join(' ')} / 余る ${extra.length} ${extra.join(' ')}`);
process.exit(lack.length || extra.length ? 1 : 0);
