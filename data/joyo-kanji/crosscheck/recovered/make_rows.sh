# 会話記録の Bash の command そのまま (実行 2026-11-29T00:05:59.157Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import fitz, json, io, os
from PIL import Image
doc=fitz.open('../dl-joyo/joyokanjihyo_20101130.pdf')
items=json.load(open('items.json'))
os.makedirs('rows',exist_ok=True)
N=10; meta=[]
imgs=[]
for k,(i,role,c,page,bb) in enumerate(items):
    r=fitz.Rect(bb); r=fitz.Rect(r.x0-1.5,r.y0-1.5,r.x1+1.5,r.y1+1.5)
    pix=doc[page-1].get_pixmap(clip=r,dpi=300)
    imgs.append(Image.open(io.BytesIO(pix.tobytes('png'))).convert('L'))
for start in range(0,len(items),N):
    chunk=imgs[start:start+N]
    h=max(im.height for im in chunk); gap=int(h*0.6)
    W=sum(im.width for im in chunk)+gap*(len(chunk)+1)
    canvas=Image.new('L',(W,h+2*gap),255)
    x=gap
    for im in chunk:
        canvas.paste(im,(x,gap)); x+=im.width+gap
    name=f'rows/{start//N:04d}.png'; canvas.save(name)
    meta.append((name,start,len(chunk)))
json.dump(meta,open('rows.json','w'))
print(len(meta))
EOF
ls rows | head -2
