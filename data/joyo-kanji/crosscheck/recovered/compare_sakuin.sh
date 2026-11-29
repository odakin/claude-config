# 会話記録の Bash の command そのまま (実行 2026-11-29T00:14:00.047Z UTC)。 path は当時のもの = 回す前に読む。 (公開のため home の絶対 path を ~ に書き換えた = python の open に渡る所は expanduser が要る)
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import csv
rows=list(csv.DictReader(open('~/Claude/claude-config/data/joyo-kanji/joyo-kanji-2010.tsv',encoding='utf-8'),delimiter='\t'))
s=open('sakuin_kanji.txt',encoding='utf-8').read().strip()
print('sakuin len',len(s))
mine=''.join(r['kanji'] for r in rows)
diff=[(i+1,a,b) for i,(a,b) in enumerate(zip(mine,s)) if a!=b]
print('kanji diffs',diff)
# RLE of first readings
first=[r['readings'].split(';')[0] for r in rows]
rle=[]
for x in first:
    if rle and rle[-1][0]==x: rle[-1][1]+=1
    else: rle.append([x,1])
open('mine_first_rle.txt','w').write(','.join(f'{a}*{n}' for a,n in rle))
print(len(rle))
EOF
wc -c mine_first_rle.txt
