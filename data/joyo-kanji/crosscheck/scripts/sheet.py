#!/usr/bin/env python3
"""Contact sheet of glyphs no reader confirmed: PDF crop on the left, text-layer char drawn in a system font on the right."""
import io
import json

import fitz
from PIL import Image, ImageDraw, ImageFont

W = '/private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work'
look = json.load(open(f'{W}/look.json'))
doc = fitz.open(f'{W}/../dl-joyo/joyokanjihyo_20101130.pdf')
font = ImageFont.truetype('/System/Library/Fonts/ヒラギノ明朝 ProN.ttc', 64)
small = ImageFont.truetype('/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc', 18)
CELL_W, CELL_H, COLS = 260, 110, 6
for sheet in range(0, len(look), 36):
    chunk = look[sheet:sheet + 36]
    rows = (len(chunk) + COLS - 1) // COLS
    canvas = Image.new('L', (CELL_W * COLS, CELL_H * rows), 255)
    d = ImageDraw.Draw(canvas)
    for j, x in enumerate(chunk):
        r = fitz.Rect(x['bbox'])
        r = fitz.Rect(r.x0 - 1.5, r.y0 - 1.5, r.x1 + 1.5, r.y1 + 1.5)
        pix = doc[x['page'] - 1].get_pixmap(clip=r, dpi=220)
        im = Image.open(io.BytesIO(pix.tobytes('png'))).convert('L')
        cx, cy = (j % COLS) * CELL_W, (j // COLS) * CELL_H
        canvas.paste(im, (cx + 5, cy + 25))
        d.text((cx + 5, cy + 2), f"#{x['k']} {x['role']}", font=small, fill=0)
        d.text((cx + 120, cy + 25), x['text'], font=font, fill=0)
        d.rectangle([cx, cy, cx + CELL_W - 1, cy + CELL_H - 1], outline=180)
    canvas.save(f'{W}/look-{sheet // 36:02d}.png')
print('sheets', (len(look) + 35) // 36)
