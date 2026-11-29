#!/usr/bin/env python3
"""Combine text layer vs Vision vs local LLM per glyph; list what a human must look at."""
import json
import unicodedata
from collections import Counter

W = '/private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work'
items = json.load(open(f'{W}/items.json'))
vision = {int(k): v for k, v in json.load(open(f'{W}/vision_rows.json'))['vision'].items()}
llm = {}
for line in open(f'{W}/llm_rows.jsonl'):
    d = json.loads(line)
    chars = d['chars']
    if not chars or len(chars) != d['n'] or any(len(c) != 1 for c in chars):
        for k in range(d['start'], d['start'] + d['n']):
            llm[k] = None
        continue
    for j, c in enumerate(chars):
        llm[d['start'] + j] = c


def eq(a, b):
    return a is not None and b is not None and (a == b or unicodedata.normalize('NFC', a) == unicodedata.normalize('NFC', b))


cat = Counter()
look = []
for k, (i, role, t, page, bb) in enumerate(items):
    v, l = vision.get(k), llm.get(k)
    ve, le = eq(t, v), eq(t, l)
    exact_v, exact_l = (v == t), (l == t)
    if ve and le:
        cat['both readers agree'] += 1
    elif ve or le:
        cat['one reader agrees'] += 1
        if not (v is None or l is None):
            cat['one agrees, other differs'] += 1
        else:
            cat['one agrees, other undetermined'] += 1
    else:
        cat['no reader agrees'] += 1
        look.append({'k': k, 'entry': i + 1, 'role': role, 'text': t, 'vision': v, 'llm': l, 'page': page,
                     'bbox': bb})
    if (ve and not exact_v) or (le and not exact_l):
        cat['agree only up to NFC (compat ideograph)'] += 1
print(dict(cat))
print('llm coverage', sum(1 for k in range(len(items)) if llm.get(k) is not None), 'of', len(items))
json.dump(look, open(f'{W}/look.json', 'w'), ensure_ascii=False)
for x in look:
    print(x['k'], x['entry'], x['role'], x['text'], 'V=', x['vision'], 'L=', x['llm'])
