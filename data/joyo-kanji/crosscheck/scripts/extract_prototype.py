#!/usr/bin/env python3
"""Extract the 本表 of the 2010 常用漢字表 PDF into rows (scratch prototype)."""
import json
import re
import sys
import unicodedata

import fitz

PDF = sys.argv[1]
OUT = sys.argv[2]

FIRST, LAST = 11, 161  # 1-based pages of the 本表
HEAD_X_MAX = 130.0     # headword column right edge (rules at 129.5 / 131.4)
READ_X_MAX = 200.0     # reading column right edge (rules at 202.6 / 204.5)
TOP_Y = 60.0           # running index header lives above this


def fix_radicals(t):
    """Map Kangxi / CJK radical code points (text-layer artefacts) to unified ideographs."""
    return ''.join(unicodedata.normalize('NFKC', c) if 0x2E80 <= ord(c) <= 0x2FDF else c for c in t)


def is_han(c):
    cp = ord(c)
    return (0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF
            or 0x20000 <= cp <= 0x3FFFF)


doc = fitz.open(PDF)
spans = []
for pi in range(FIRST - 1, LAST):
    for b in doc[pi].get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                text = ''.join(ch['c'] for ch in s['chars'])
                if not text.strip():
                    continue
                x0, y0, x1, y1 = s['bbox']
                if y0 < TOP_Y:
                    continue
                spans.append({'page': pi + 1, 'x0': x0, 'y0': y0, 'x1': x1, 'y1': y1,
                              'size': s['size'], 'text': text,
                              'chars': [(ch['c'], ch['bbox']) for ch in s['chars']]})

spans.sort(key=lambda s: (s['page'], s['y0'], s['x0']))
# page 11 has the title and the column header row
spans = [s for s in spans if not (s['page'] == 11 and s['y0'] < 152)]

heads = [s for s in spans if s['size'] > 15 and s['x0'] < HEAD_X_MAX]
reads = [s for s in spans if abs(s['size'] - 10.5) < 0.2 and HEAD_X_MAX <= s['x0'] < READ_X_MAX]

# group headword spans on the same line
groups = []
for h in heads:
    if groups and groups[-1]['page'] == h['page'] and abs(groups[-1]['y0'] - h['y0']) < 4:
        groups[-1]['spans'].append(h)
    else:
        groups.append({'page': h['page'], 'y0': h['y0'], 'spans': [h]})

entries = []
for g in groups:
    g['spans'].sort(key=lambda s: s['x0'])
    text = fix_radicals(''.join(s['text'] for s in g['spans']))
    first = g['spans'][0]
    # continuation line: no headword at the left edge (e.g. 餅's （餠）, 弁's 瓣 / 辯)
    if first['x0'] > 75:
        prev = entries[-1]
        for c in re.sub(r'[（）\s　]', '', text):
            prev['old'].append(c)
        prev['notes'].append(f'p{g["page"]} continuation line {text.strip()!r}')
        continue
    body = text.strip()
    head = body[0]
    rest = body[1:]
    old, allow = [], []
    for m in re.finditer(r'（([^）]*)）', rest):
        old.extend(c for c in m.group(1) if not c.isspace())
    for m in re.finditer(r'［([^］]*)］', rest):
        allow.extend(c for c in m.group(1) if not c.isspace())
    bare = re.sub(r'（[^）]*）|［[^］]*］|\s|　', '', rest)
    notes = []
    if bare:  # 弁: old forms inside a tall drawn parenthesis, no paren glyphs in text
        old.extend(bare)
        notes.append(f'bare kanji after head {bare!r} treated as old forms')
    if re.search(r'（\s*）', rest):
        notes.append('empty parenthesis in text layer')
    head_bbox = first['chars'][0][1] if first['chars'][0][0].strip() else first['chars'][1][1]
    entries.append({'head': head, 'old': old, 'allow': allow, 'readings': [],
                    'page': g['page'], 'y0': g['y0'], 'head_bbox': list(head_bbox),
                    'spans': [(s['x0'], s['text']) for s in g['spans']], 'notes': notes})

# assign readings to the last headword at or above them
ei = 0
order = [(e['page'], e['y0'], i) for i, e in enumerate(entries)]
for r in reads:
    key = (r['page'], r['y0'] + 2)
    cand = [i for (p, y, i) in order if (p, y) <= key]
    if not cand:
        raise SystemExit(f'reading before first headword: {r}')
    e = entries[cand[-1]]
    t = fix_radicals(r['text'])
    indented = r['x0'] > 140 or t.startswith('　')
    e['readings'].append({'r': t.strip().strip('　'), 'indent': indented, 'x0': r['x0'],
                          'page': r['page'], 'y0': r['y0']})

json.dump(entries, open(OUT, 'w'), ensure_ascii=False, indent=0)
print('entries', len(entries))
