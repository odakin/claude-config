# 会話記録の Bash の command そのまま (実行 2026-11-29T00:04:12.960Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && swiftc -O ocr.swift -o ocr 2>&1 | tail -5 && mkdir -p crops && python3 - <<'EOF'
import fitz, json
doc=fitz.open('../dl-joyo/joyokanjihyo_20101130.pdf')
E=json.load(open('entries.json'))
for i,e in enumerate(E):
    p=doc[e['page']-1]
    y0=e['y0']
    h=26
    if e['head']=='弁': h=70
    if e['head']=='餅': h=48
    clip=fitz.Rect(56, y0-3, 129, y0+h)
    p.get_pixmap(clip=clip, dpi=300).save(f'crops/{i+1:04d}.png')
print('done')
EOF
ls crops | wc -l
