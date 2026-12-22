#!/usr/bin/env python3
"""claude-app-render.py — Claude desktop app の返事・ファイル欄の部品そのものに markdown を描かせ、 どの式が組まれたか (KaTeX) と画面の文を取り出す

使い方 (手順と落とし穴 = conventions/claude-app-bundle-reading.md#render-with-app-components):
  claude-app-render.py 見本.md                         1 つの md を描かせ、 式ごとの結果と文を JSON で出す
  claude-app-render.py items.json --out out.json       [{"id": …, "text": …}, …] をまとめて描かせる (何百件でも)
  claude-app-render.py 見本.md --png 絵の頭             絵も撮る (絵の頭-chat.png / 絵の頭-panel.png)
  claude-app-render.py --truth hooks/chat-math-render-guard.truth.json
                                                       正解の表を今の版で描き直して照らす (食い違いがあれば終了値 1)
  claude-app-render.py --selftest                      アプリも browser も使わない部分の試験
  共通: --surface chat|panel|both (既定 both) / --app /Applications/Claude.app / --chrome <Chromium 系の実行 file>

出力の 1 件 = {"chat": {"math": [["M", 式の source], ["ERR", 文]], "text": 画面の文, "blocks": 段落などの要素の数}, "panel": {…}}。
  "M" = KaTeX が組んだ式 / "ERR" = KaTeX が式全体を諦めて元の文字列を出したもの。 知らない命令だけの式は "M" で、 命令の名が "text" に字で混ざる。
  "blocks" が 0 = 部品が例外で落ちて素の文字になった (試験の頁にはアカウントの情報が無い。 file の path や file への link を含む文で起きる)
  = 「描けなかった」 と数えず外す。 stderr に件数を出す。

しくみ: 画面の JS (claude-app-bundle.py が cache に展開したもの) を 127.0.0.1 だけで配り、 headless の Chromium の頁で部品を import して描く。
  外の名前は解決させない。 アプリと cache には書かない (一時 dir だけ)。 部品の chunk は、 名の頭 (CHUNKS) で引き、 部品の名 (NAMES) が無ければ
  「版で変わった」 と言って止まる = 名の引き直し方は上の規約。 名を確かめた版 = 19.9903.1 と 19.39161.7。
macOS で確かめた (他の OS は --app と --chrome を渡せば動く作りだが未確認)。
"""
from __future__ import annotations

import argparse
import functools
import glob
import html
import http.server
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
# 部品と、 部品が要る土台の chunk の名の頭 (後ろの hash は版ごとに変わる)
CHUNKS = {"frame": "vendor-frame", "all": "vendor-all-0", "query": "vendor-query", "chat": "c19e90103", "panel": "c3fde7009"}
# chunk の中の名: createElement / createRoot / QueryClientProvider / feature flag の Context / 返事の部品 / ファイル欄の部品
NAMES = {"h": "gl", "root": "yq", "qprovider": "Vi", "flags": "ws", "chat": "bY", "panel": "dD"}
CHROMES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "/Applications/Chromium.app/Contents/MacOS/Chromium",
           "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
           "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser")
BATCH, LANES = 160, 3

PAGE = r"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>t</title><style>
body{font:15px/1.6 -apple-system,"Hiragino Sans",sans-serif;background:#fff;color:#222;margin:16px;width:980px}
table{border-collapse:collapse} td,th{border:1px solid #bbb;padding:3px 8px}</style>@CSS@</head>
<body><div id="roots"></div><pre id="log" hidden></pre><script type="module">
const C=@CHUNKS@, N=@NAMES@, out={ex:[],res:{}}, q=new URLSearchParams(location.search), kinds=q.get('k').split(',');
window.addEventListener('error',e=>out.ex.push('ERR '+e.message));
window.addEventListener('unhandledrejection',e=>out.ex.push('REJ '+(e.reason&&e.reason.message||e.reason)));
try{
 const items=await (await fetch(q.get('f'))).json(), I=n=>import('./assets/v1/'+C[n]);
 const vf=await I('frame'), va=await I('all'), vq=await I('query'), part={};
 for(const k of kinds) part[k]=(await I(k))[N[k]];
 const QC=Object.values(vq).find(x=>typeof x==='function'&&x.prototype&&typeof x.prototype.getQueryCache==='function'&&typeof x.prototype.mount==='function');
 const Intl=Object.values(va).find(x=>x&&x.displayName==='IntlProvider'), flags=va[N.flags], h=vf[N.h], root=vf[N.root], QP=vq[N.qprovider];
 const miss=Object.entries({QC,Intl,flags:flags&&flags.Provider,h,root,QP,...part}).filter(([,v])=>!v).map(([k])=>k);
 if(miss.length) throw new Error('NAMES '+miss.join(' '));
 const gb={growthbook:{evalFeature:()=>({value:null,on:false,off:true,source:'unknownFeature'}),isOn:()=>false,subscribe:()=>()=>{},getAttributes:()=>({}),ready:true}};
 const client=new QC(), wrap=c=>h(Intl,{locale:'ja',defaultLocale:'en',messages:{},onError(){},children:h(QP,{client,children:h(flags.Provider,{value:gb,children:c})})});
 const R=document.getElementById('roots');
 for(const [i,it] of items.entries()) for(const k of kinds){
  const d=document.createElement('div'); d.id=k+i; R.append(d);
  root(d).render(wrap(k==='chat'?h(part.chat,{children:it.text,isStreaming:false,typography:'epitaxy'}):h(part.panel,{source:it.text,typography:'epitaxy'})));
 }
 let last=-1; for(let i=0;i<120;i++){await new Promise(r=>setTimeout(r,250)); const n=document.querySelectorAll('.katex').length; if(i>12&&n===last)break; last=n;}
 for(const [i,it] of items.entries()){ const o=out.res[it.id]={}; for(const k of kinds){ const d=document.getElementById(k+i);
  const math=[...d.querySelectorAll('span[role="math"], span.katex-error')].map(x=>x.classList.contains('katex-error')?['ERR',x.textContent]:['M',(x.querySelector('annotation')||{}).textContent||'']);
  const blocks=d.querySelectorAll('p,li,h1,h2,h3,h4,table,strong,code,pre').length, c=d.cloneNode(true); c.querySelectorAll('.katex-mathml').forEach(x=>x.remove());
  o[k]={math,text:c.textContent,blocks}; } }
}catch(e){out.ex.push('EXC '+(e.stack||e))}
if(q.get('shot')!=='1') document.getElementById('roots').remove();
document.getElementById('log').textContent=JSON.stringify(out); document.title='done';
</script></body></html>"""


class RenderError(Exception):
    pass


def find_chunks(v1: str) -> dict:
    """名の頭から chunk の file 名を 1 つずつ引く。 無い・2 つ以上なら止まる (推測で選ばない)。"""
    out = {}
    for key, head in CHUNKS.items():
        hits = sorted(os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(v1), head + "-*.js")))
        if len(hits) != 1:
            raise RenderError(f"chunk {head}-*.js が {len(hits)} 本 = 版で名が変わった (引き直し方 = conventions/claude-app-bundle-reading.md#render-with-app-components)")
        out[key] = hits[0]
    return out


def split_batches(items: list, size: int = BATCH) -> list:
    return [items[i:i + size] for i in range(0, len(items), size)]


def read_log(dom: str) -> dict:
    m = re.search(r'<pre id="log"[^>]*>(.*?)</pre>', dom, re.S)
    if not m or not m.group(1):
        raise RenderError("頁が結果を書く前に終わった: " + (dom[:200] or "(browser の出力が空)"))
    return json.loads(html.unescape(m.group(1)))


def load_items(path: str) -> list:
    text = open(path, encoding="utf-8").read()
    if path.endswith(".json"):
        items = [{"id": str(x["id"]), "text": x["text"]} for x in json.loads(text)]
        if len({x["id"] for x in items}) != len(items):
            raise RenderError("id が重なっている")
        return items
    return [{"id": os.path.basename(path), "text": text}]


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".json": "application/json"}

    def log_message(self, *a):
        pass


def render(items: list, kinds: list, app: str, chrome: str, png: str | None = None) -> dict:
    spec = importlib.util.spec_from_file_location("claude_app_bundle", os.path.join(HERE, "claude-app-bundle.py"))
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    assets = bundle.renderer_dirs(app)["assets"]
    chunks = find_chunks(os.path.join(assets, "v1"))
    css = "".join(f'<link rel="stylesheet" href="./assets/v1/{os.path.basename(p)}">'
                  for p in glob.glob(os.path.join(glob.escape(assets), "v1", "*.css")) if b".katex-html" in open(p, "rb").read()) if png else ""
    page = PAGE.replace("@CHUNKS@", json.dumps(chunks)).replace("@NAMES@", json.dumps(NAMES)).replace("@CSS@", css)
    parts, res, ex = split_batches(items), {}, []
    with tempfile.TemporaryDirectory(prefix="claude-app-render-") as tmp:
        os.symlink(assets, os.path.join(tmp, "assets"))
        with open(os.path.join(tmp, "page.html"), "w", encoding="utf-8") as f:
            f.write(page)
        for i, p in enumerate(parts):
            with open(os.path.join(tmp, f"b{i}.json"), "w", encoding="utf-8") as f:
                json.dump(p, f, ensure_ascii=False)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp))
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def go(i, extra, k=",".join(kinds)):
            return subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/profile{i % LANES}",
                                   "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--virtual-time-budget=60000", "--window-size=1040,1600",
                                   *extra, f"http://127.0.0.1:{srv.server_address[1]}/page.html?f=b{i}.json&k={k}&shot={int(bool(png))}"],
                                  capture_output=True, text=True, timeout=300)
        try:
            for lane in range(0, len(parts), LANES):  # 同じ profile を 2 つの browser が同時に使わないよう、 LANES 本ずつ
                with ThreadPoolExecutor(LANES) as pool:
                    for p in pool.map(lambda i: go(i, ["--dump-dom"]), range(lane, min(lane + LANES, len(parts)))):
                        o = read_log(p.stdout)
                        res.update(o["res"])
                        ex += o["ex"]
            for k in kinds if png else []:
                go(0, [f"--screenshot={os.path.abspath(png)}-{k}.png"], k)
        finally:
            srv.shutdown()
            srv.server_close()
    bad = [e for e in ex if e.startswith("EXC")]
    if bad or len(res) != len(items):
        why = bad[0] if bad else f"{len(items)} 件のうち {len(res)} 件しか返らない"
        hint = " = 部品の名が版で変わった (引き直し方 = conventions/claude-app-bundle-reading.md#render-with-app-components)" if "NAMES" in why else ""
        raise RenderError(why[:300] + hint)
    raw = sorted(i for i, o in res.items() if any(o[k]["blocks"] == 0 and o[k]["text"].strip() for k in kinds))
    print(f"描いた {len(res)} 件 / 部品が落ちて素の文字になった {len(raw)} 件 {' '.join(raw[:5])}".rstrip(), file=sys.stderr)
    return res


def formulas(case: str) -> int:
    """見本 1 行に書かれた式の数 (区切りの組。 backtick の中は数えない)。 少なくとも 1。"""
    s = re.sub(r"`[^`]*`", "", case)
    return max(1, len(re.findall(r"\$\$[^$]+\$\$|\$[^$\n]+\$|\\\((?:[^\\\n]|\\[^()\n])*\\\)", s)))


def compare_truth(table: dict, res: dict) -> list:
    """表の値 [ファイル欄, 返事] と、 今の版で描けたか (その行の式が全部組まれたか) を照らす。 食い違い = [(見本, 表, 今)]。"""
    head = formulas(table["head"].replace("\n", " "))
    out = []
    for i, (case, want) in enumerate(table["cases"].items()):
        now = [int(sum(m[0] == "M" for m in res[str(i)][k]["math"]) - head >= formulas(case)) for k in ("panel", "chat")]
        if now != list(want):
            out.append((case, list(want), now))
    return out


def selftest() -> int:
    bad = []

    def check(label, cond):
        print(("ok   " if cond else "FAIL ") + label)
        if not cond:
            bad.append(label)

    def raises(f):
        try:
            f()
        except RenderError:
            return True
        return False

    with tempfile.TemporaryDirectory() as d:
        for head in CHUNKS.values():
            open(os.path.join(d, head + "-AAA.js"), "w").close()
        check("chunk を名の頭で引く", find_chunks(d)["chat"] == "c19e90103-AAA.js")
        open(os.path.join(d, "c19e90103-BBB.js"), "w").close()
        check("同じ頭が 2 本なら選ばずに止まる", raises(lambda: find_chunks(d)))
        for p in glob.glob(os.path.join(d, "c19e90103-*.js")):
            os.remove(p)
        check("1 本も無ければ止まる", raises(lambda: find_chunks(d)))
        j = os.path.join(d, "x.json")
        with open(j, "w") as f:
            json.dump([{"id": 1, "text": "a"}, {"id": "1", "text": "b"}], f)
        check("id の重なりは止まる (結果が上書きされる)", raises(lambda: load_items(j)))
        m = os.path.join(d, "y.md")
        with open(m, "w") as f:
            f.write("$x$")
        check("md は 1 件", load_items(m) == [{"id": "y.md", "text": "$x$"}])
    check("束に分けても落とさない", [len(b) for b in split_batches(list(range(401)))] == [160, 160, 81])
    check("頁の結果を戻す", read_log('<pre id="log" hidden="">{"ex":[],"res":{"a":"&lt;b&gt;"}}</pre>')["res"]["a"] == "<b>")
    check("結果の無い頁は 0 件でなく失敗", raises(lambda: read_log('<pre id="log" hidden=""></pre>')) and raises(lambda: read_log("")))
    check("式の数: 区切りごと", formulas("id $a$、$b$ と \\(c\\) と $$d$$") == 4)
    check("式の数: backtick の中は数えない・最低 1", formulas("`$a$` $b$") == 1 and formulas("id 語") == 1)
    table = {"head": "$x$ \\(y^{2}\\)\n\n", "cases": {"id $a$ $b$": [1, 1], "id $c$": [1, 0]}}

    def cell(n):
        return {"math": [["M", ""]] * n, "text": "x", "blocks": 1}
    check("表と同じなら食い違い 0", compare_truth(table, {"0": {"panel": cell(4), "chat": cell(4)}, "1": {"panel": cell(3), "chat": cell(2)}}) == [])
    check("2 つのうち 1 つしか組まれない行は「描けた」 にしない",
          compare_truth(table, {"0": {"panel": cell(4), "chat": cell(3)}, "1": {"panel": cell(3), "chat": cell(2)}}) == [("id $a$ $b$", [1, 1], [1, 0])])
    print("selftest:", "FAIL " + str(len(bad)) if bad else "all passed")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input", nargs="?", help="md か、 [{id,text}] の json")
    ap.add_argument("--out", help="結果の JSON の書き先 (既定 = 標準出力)")
    ap.add_argument("--png", help="絵の path の頭 (入力が 1 束のとき)")
    ap.add_argument("--truth", help="正解の表の json を今の版で照らす")
    ap.add_argument("--surface", choices=("chat", "panel", "both"), default="both")
    ap.add_argument("--app", default="/Applications/Claude.app")
    ap.add_argument("--chrome", default=next((c for c in CHROMES if os.path.exists(c)), None))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not (a.input or a.truth):
        ap.error("md か json か --truth が要る")
    if not a.chrome:
        ap.error("Chromium 系の browser が見つからない (--chrome で渡す)")
    kinds = ["chat", "panel"] if a.surface == "both" or a.truth else [a.surface]
    try:
        if a.truth:
            table = json.load(open(a.truth, encoding="utf-8"))
            res = render([{"id": str(i), "text": table["head"] + c} for i, c in enumerate(table["cases"])], kinds, a.app, a.chrome)
            diff = compare_truth(table, res)
            print(f"表 {len(table['cases'])} 件 (作った版 {table.get('app', '?')}) / 食い違い {len(diff)} 件")
            for case, want, now in diff:
                print(f"  {case!r}  表 {want} → 今 {now}  ([ファイル欄, 返事])")
            return 1 if diff else 0
        items = load_items(a.input)
        if a.png and len(items) > BATCH:
            ap.error(f"--png は {BATCH} 件まで")
        res = render(items, kinds, a.app, a.chrome, a.png)
    except (RenderError, subprocess.TimeoutExpired) as e:
        print(f"claude-app-render: {str(e)[:600]}", file=sys.stderr)
        return 2
    text = json.dumps(res, ensure_ascii=False, indent=1)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
