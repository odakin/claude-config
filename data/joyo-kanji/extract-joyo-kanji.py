#!/usr/bin/env python3
"""extract-joyo-kanji.py — 常用漢字表 (平成 22 年 内閣告示第 2 号) の PDF の本表から joyo-kanji-2010.tsv を作り直す。

使い方:
  python3 extract-joyo-kanji.py <joyokanjihyo_20101130.pdf> [--out joyo-kanji-2010.tsv]

PDF は落とした後に検査してから渡す (取得元・sha256・検査の記録 = 同じ dir の README.md)。
既定の出力先は同じ dir の joyo-kanji-2010.tsv。 書く前に、 数え方の検査 (2,136 字・重複なし・
すべて漢字・音訓の総数 4,388) を通らなければ書かずに止まる (exit 1)。

読み方 (多段の表を plain の get_text で読まない = 隣の欄の字を取り違える):
  - 本表 = PDF の 11〜161 頁。 頁の上の帯 (y < 60) は見出しの索引なので捨てる
  - 字の欄 = 18 pt の span で x0 < 130 (欄の罫は x ≈ 130)。 同じ行の span を 1 組にする
  - 音訓の欄 = 10.5 pt の span で 130 ≤ x0 < 200 (欄の罫は x ≈ 203)。 その上にある最後の字に付ける
    (頁の頭の音訓は前の頁の最後の字の続き)。 長い訓が例の欄まで続いて 1 つの span になったものは、
    最初の空白で切って前を音訓とする
  - 康熙部首の符号 (U+2E80〜U+2FDF、 文字の層の作り物) は同じ形の統合漢字に直す。
    互換漢字 (U+F900〜U+FAFF) は旧字体の欄の正しい値なので正規化しない (NFC でも統合漢字に潰れる)

文字の層だけでは決まらず、 画像で決めたもの (OVERRIDES と CONTINUATION の扱い):
  - 亀 の旧字体: 文字の層は「（）」 で中身が無い (字形に Unicode の対応が無い) = 画像で 龜 (U+9F9C)
  - 弁 の旧字体: 縦に長い括弧の中に 辨・瓣・辯 の 3 字 (括弧は図形で、 文字の層には括弧が無い)
  - 餅 の旧字体: 1 行目が「餅［餅］」、 2 行目が「（餠）」 (2 行目は左端に字が無い続きの行)
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

FIRST_PAGE, LAST_PAGE = 11, 161
HEAD_X_MAX = 130.0
READ_X_MAX = 200.0
TOP_Y = 60.0
EXPECTED_CHARS = 2136
EXPECTED_READINGS = 4388

# 文字の層に字が無く、 画像で決めた値 (字 → 旧字体の列)。 理由は docstring
OVERRIDES_TRADITIONAL = {'亀': ['龜']}


def fix_radicals(text: str) -> str:
    return ''.join(unicodedata.normalize('NFKC', c) if 0x2E80 <= ord(c) <= 0x2FDF else c for c in text)


def is_han(c: str) -> bool:
    cp = ord(c)
    return (0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF
            or 0x20000 <= cp <= 0x3FFFF)


def extract(pdf: Path) -> list[dict]:
    import fitz  # PyMuPDF

    doc = fitz.open(pdf)
    spans = []
    for pi in range(FIRST_PAGE - 1, LAST_PAGE):
        for block in doc[pi].get_text('dict')['blocks']:
            for line in block.get('lines', []):
                for s in line['spans']:
                    if not s['text'].strip() or s['bbox'][1] < TOP_Y:
                        continue
                    spans.append({'page': pi + 1, 'x0': s['bbox'][0], 'y0': s['bbox'][1],
                                  'size': s['size'], 'text': s['text']})
    spans.sort(key=lambda s: (s['page'], s['y0'], s['x0']))
    # 11 頁は表題と欄の見出しの行を持つ
    spans = [s for s in spans if not (s['page'] == FIRST_PAGE and s['y0'] < 152)]
    heads = [s for s in spans if s['size'] > 15 and s['x0'] < HEAD_X_MAX]
    reads = [s for s in spans if abs(s['size'] - 10.5) < 0.2 and HEAD_X_MAX <= s['x0'] < READ_X_MAX]

    groups: list[dict] = []
    for h in heads:
        if groups and groups[-1]['page'] == h['page'] and abs(groups[-1]['y0'] - h['y0']) < 4:
            groups[-1]['spans'].append(h)
        else:
            groups.append({'page': h['page'], 'y0': h['y0'], 'spans': [h]})

    entries: list[dict] = []
    for g in groups:
        g['spans'].sort(key=lambda s: s['x0'])
        text = fix_radicals(''.join(s['text'] for s in g['spans']))
        if g['spans'][0]['x0'] > 75:  # 左端に字の無い続きの行 (餅の 2 行目・弁の 2〜3 行目)
            entries[-1]['traditional'].extend(c for c in re.sub(r'[（）\s　]', '', text))
            continue
        body = text.strip()
        head, rest = body[0], body[1:]
        traditional = [c for m in re.finditer(r'（([^）]*)）', rest) for c in m.group(1) if not c.isspace()]
        permitted = [c for m in re.finditer(r'［([^］]*)］', rest) for c in m.group(1) if not c.isspace()]
        bare = re.sub(r'（[^）]*）|［[^］]*］|[\s　]', '', rest)
        traditional.extend(bare)  # 弁: 図形の括弧の中の字は括弧なしで並ぶ
        if head in OVERRIDES_TRADITIONAL:
            if traditional:
                raise SystemExit(f'override for {head} no longer needed: text layer has {traditional}')
            traditional = list(OVERRIDES_TRADITIONAL[head])
        entries.append({'kanji': head, 'traditional': traditional, 'permitted': permitted,
                        'readings': [], 'page': g['page'], 'y0': g['y0']})

    keys = [(e['page'], e['y0']) for e in entries]
    j = 0
    for r in reads:
        while j + 1 < len(keys) and keys[j + 1] <= (r['page'], r['y0'] + 2):
            j += 1
        if keys[j] > (r['page'], r['y0'] + 2):
            raise SystemExit(f'reading above the first headword: {r}')
        t = fix_radicals(r['text']).replace('　', ' ').split()
        entries[j]['readings'].append(t[0])
    return entries


def check(entries: list[dict]) -> list[str]:
    errs = []
    kanji = [e['kanji'] for e in entries]
    if len(kanji) != EXPECTED_CHARS:
        errs.append(f'{len(kanji)} 字 (期待 {EXPECTED_CHARS})')
    if len(set(kanji)) != len(kanji):
        errs.append('重複あり')
    for e in entries:
        for c in [e['kanji'], *e['traditional'], *e['permitted']]:
            if not is_han(c):
                errs.append(f'漢字でない字 {c!r} ({e["kanji"]})')
        if not e['readings']:
            errs.append(f'音訓なし {e["kanji"]}')
        for r in e['readings']:
            if not all(unicodedata.name(c, '').startswith(('HIRAGANA', 'KATAKANA')) or c == 'ー' for c in r):
                errs.append(f'仮名でない音訓 {r!r} ({e["kanji"]})')
    n = sum(len(e['readings']) for e in entries)
    if n != EXPECTED_READINGS:
        errs.append(f'音訓 {n} (期待 {EXPECTED_READINGS})')
    return errs


def write_tsv(entries: list[dict], out: Path) -> None:
    lines = ['number\tkanji\ttraditional\tpermitted\treadings']
    for i, e in enumerate(entries, 1):
        lines.append('\t'.join([str(i), e['kanji'], ';'.join(e['traditional']),
                                ';'.join(e['permitted']), ';'.join(e['readings'])]))
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('pdf', type=Path)
    ap.add_argument('--out', type=Path, default=Path(__file__).with_name('joyo-kanji-2010.tsv'))
    a = ap.parse_args()
    entries = extract(a.pdf)
    errs = check(entries)
    if errs:
        print('数え方の検査に通らない = 書かない:', *errs[:20], sep='\n  ', file=sys.stderr)
        return 1
    write_tsv(entries, a.out)
    trad = [c for e in entries for c in e['traditional']]
    print(f'{a.out}: {len(entries)} 字 / 旧字体つき {sum(1 for e in entries if e["traditional"])} 字 '
          f'(旧字体 {len(trad)} 字、 うち互換漢字 {sum(1 for c in trad if 0xF900 <= ord(c) <= 0xFAFF)}) / '
          f'許容字体つき {sum(1 for e in entries if e["permitted"])} 字 / '
          f'音訓 {sum(len(e["readings"]) for e in entries)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
