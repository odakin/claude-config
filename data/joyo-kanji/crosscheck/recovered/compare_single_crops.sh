# 会話記録の Bash の command そのまま (実行 2026-11-29T00:05:18.035Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import json, re, unicodedata
E=json.load(open('entries.json'))
O={}
for line in open('ocr.jsonl'):
    d=json.loads(line); i=int(d['file'].split('/')[-1][:4]); O[i]=d['lines']
def han(s): 
    return [c for c in s if (0x3400<=ord(c)<=0x9FFF or 0xF900<=ord(c)<=0xFAFF or ord(c)>=0x20000)]
agree_head=0; dis=[]; old_agree=0; old_dis=[]
for i,e in enumerate(E,1):
    lines=O.get(i,[])
    top=''.join(l[0] for l in lines if l)
    cands=[''.join(c) for l in lines for c in l]
    hs=han(top)
    exp=[e['head']]+e['old']+e['allow']
    if hs and hs[0]==e['head']: agree_head+=1
    else: dis.append((i,e['head'],''.join(e['old']),top, [l for l in lines]))
    if e['old']:
        if hs[1:1+len(e['old'])]==e['old']: old_agree+=1
        else: old_dis.append((i,e['head'],''.join(e['old']),top))
print('head agree',agree_head,'/',len(E),'disagree',len(dis))
print('old agree',old_agree,'disagree',len(old_dis))
json.dump({'head':dis,'old':old_dis},open('ocr_dis.json','w'),ensure_ascii=False)
for d in dis[:80]: print(d[:4])
EOF
