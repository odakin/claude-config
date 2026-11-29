# 会話記録の Bash の command そのまま (実行 2026-11-29T00:15:49.511Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import fitz, json
doc=fitz.open('../dl-joyo/joyokanjihyo_20101130.pdf')
E=json.load(open('entries.json'))
keys=[(e['page'],e['y0'],e['head']) for e in E]
hits=[]
for pi in range(10,161):
    for b in doc[pi].get_text('dict')['blocks']:
        for l in b.get('lines',[]):
            for s in l['spans']:
                if s['bbox'][0]>=355 and '許容字体' in s['text']:
                    k=(pi+1,s['bbox'][1]+2)
                    owner=[h for (p,y,h) in keys if (p,y)<=k][-1]
                    hits.append((owner,s['text'].strip()))
print(len(hits),hits)
EOF
