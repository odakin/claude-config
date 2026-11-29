# 会話記録の Bash の command そのまま (実行 2026-11-29T00:17:14.019Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import json, unicodedata
items=json.load(open('items.json')); meta=json.load(open('rows.json'))
vision={int(k):v for k,v in json.load(open('vision_rows.json'))['vision'].items()}
def eq(a,b): return a is not None and b is not None and (a==b or unicodedata.normalize('NFC',a)==unicodedata.normalize('NFC',b))
need=[]
for ri,(name,s,n) in enumerate(meta):
    ks=range(s,s+n)
    if any(items[k][1]=='var' for k in ks) or any(not eq(items[k][2],vision.get(k)) for k in ks):
        need.append(ri)
print('rows needing LLM',len(need),'of',len(meta))
json.dump(need,open('need_rows.json','w'))
EOF
