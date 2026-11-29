# 会話記録の Bash の command そのまま (実行 2026-11-29T00:41:18.625Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import fitz, json, io
from PIL import Image, ImageDraw, ImageFont
items=json.load(open('items.json')); doc=fitz.open('../dl-joyo/joyokanjihyo_20101130.pdf')
font=ImageFont.truetype('/System/Library/Fonts/ヒラギノ明朝 ProN.ttc',200)
canvas=Image.new('L',(1400,300),255); d=ImageDraw.Draw(canvas); x=10
for k in (1102,962):
    i,role,c,page,bb=items[k]; r=fitz.Rect(bb); r=fitz.Rect(r.x0-1,r.y0-1,r.x1+1,r.y1+1)
    im=Image.open(io.BytesIO(doc[page-1].get_pixmap(clip=r,dpi=800).tobytes('png'))).convert('L')
    im=im.resize((240,int(240*im.height/im.width)))
    canvas.paste(im,(x,20)); x+=260
    for ch in (c, {'緖':'緒','𠮟':'叱'}[c]):
        d.text((x,20),ch,font=font,fill=0); x+=230
    x+=40
canvas.save('zoom2.png')
EOF
