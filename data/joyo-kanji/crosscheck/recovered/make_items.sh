# 会話記録の Bash の command そのまま (実行 2026-11-29T00:05:49.960Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import fitz, json
doc=fitz.open('../dl-joyo/joyokanjihyo_20101130.pdf')
E=json.load(open('entries.json'))
charmap={}
for pi in range(10,161):
    for b in doc[pi].get_text('rawdict')['blocks']:
        for l in b.get('lines',[]):
            for s in l['spans']:
                if s['size']>15 and s['bbox'][0]<130:
                    for ch in s['chars']:
                        if ch['c'].strip() and ch['c'] not in '（）［］':
                            charmap.setdefault(pi+1,[]).append((ch['c'],ch['bbox'],s['bbox'][1]))
items=[]; problems=[]
for i,e in enumerate(E):
    line=[c for c in charmap[e['page']] if abs(c[2]-e['y0'])<4]
    line.sort(key=lambda c:c[1][0])
    if not line: problems.append((i,e['head'],e['page'],e['y0'])); continue
    items.append((i,'head',e['head'],e['page'],line[0][1]))
    others=line[1:]
    if e['head'] in ('餅','弁'):
        others+= sorted([c for c in charmap[e['page']] if c[1][0]>75 and 4<=c[2]-e['y0']<45], key=lambda c:c[2])
    exp=e['old']+e['allow']; got=[c[0] for c in others]
    if got!=exp: problems.append(('mismatch',e['head'],exp,got))
    for c in others: items.append((i,'var',c[0],e['page'],c[1]))
print('items',len(items),'problems',problems)
json.dump(items,open('items.json','w'),ensure_ascii=False)
EOF
