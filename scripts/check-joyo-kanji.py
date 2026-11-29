#!/usr/bin/env python3
"""check-joyo-kanji.py — 日本語の原稿・教材 (tex・md・txt) から、 常用漢字表 (2010 年告示、 2,136 字) に無い漢字を「file:行: 字 (前後の文)」 で拾う。

使い方:
  python3 check-joyo-kanji.py <file>...            表外の字を出す (無ければ何も出さず exit 0)
  python3 check-joyo-kanji.py - < text.md          標準入力を読む
  --allow-variants        表の旧字体 (康熙字典体) と許容字体も表内として扱う (既定 = 表外として数える)
  --allow <字の列|file>   例外の字を足す (何度でも。 file なら中の漢字を全部。 # で始まる行は読まない)
  --strict-forms          情報機器の字体 (叱・填・剥・頬) も表外として数える (既定 = 表内の字と同じ字種として通す)
  --tex / --no-tex        TeX の comment (% から行末、 \\% は除く) を外すか。 既定 = 拡張子 .tex .sty .cls .ltx なら外す
  --summary               字ごとの出現回数を最後に並べる
  --table <tsv>           表の file (既定 = <repo>/data/joyo-kanji/joyo-kanji-2010.tsv)
  --selftest              表の数え方と検出の試験

数える字 = Unicode の漢字 (統合漢字と拡張 A〜、 互換漢字)。 々・〆・ヶ・〇 は漢字として数えない (記号・仮名の扱い)。
康熙部首・部首補助の符号 (U+2E80〜U+2FDF、 PDF から写した文で 用 が ⽤ になる類) は、 見た目が漢字でも別の符号なので
「部首の符号 (正しくは 用)」 として表外に出す。 異体字セレクタ (U+FE00〜、 U+E0100〜) は直前の字に付けて読み飛ばす。

字を開く (かなにする)・言い換える・ルビを振る・残すの判断は書き手がする。 この道具は拾うだけ。
表と出典 = data/joyo-kanji/README.md。 規約 = conventions/writing-discipline.md#joyo-kanji-check。
exit: 0 = 表外 0 / 1 = 表外あり / 2 = 引数・表の誤り
"""
from __future__ import annotations

import argparse
import csv
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

DEFAULT_TABLE = Path(__file__).resolve().parent.parent / 'data' / 'joyo-kanji' / 'joyo-kanji-2010.tsv'
TEX_SUFFIXES = {'.tex', '.sty', '.cls', '.ltx'}
CONTEXT = 8
# 表の「付」 (情報機器の字体の関係で、 通用字体と異なる字体を使っても差し支えない。 名指すのは 頬・剥 で、
# 填 は「など」 に入ると読んで加えた) と、 (付) 第 1 の 4 の 𠮟・叱
DEVICE_FORMS = {'叱': '𠮟', '填': '塡', '剥': '剝', '頬': '頰'}


def is_han(c: str) -> bool:
    cp = ord(c)
    return (0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF
            or 0x20000 <= cp <= 0x323AF)


def is_radical(c: str) -> bool:
    return 0x2E80 <= ord(c) <= 0x2FDF


def is_selector(c: str) -> bool:
    cp = ord(c)
    return 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF


def load_table(path: Path) -> list[dict]:
    with path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    for r in rows:
        r['traditional_list'] = [c for c in r['traditional'].split(';') if c]
        r['permitted_list'] = [c for c in r['permitted'].split(';') if c]
    return rows


def table_problems(rows: list[dict]) -> list[str]:
    errs = []
    if len(rows) != 2136:
        errs.append(f'{len(rows)} 行 (期待 2136)')
    kanji = [r['kanji'] for r in rows]
    if len(set(kanji)) != len(kanji):
        errs.append('字の重複: ' + ''.join(k for k, n in Counter(kanji).items() if n > 1))
    if [r['number'] for r in rows] != [str(i) for i in range(1, len(rows) + 1)]:
        errs.append('通し番号が 1 から抜けなく並んでいない')
    for r in rows:
        for c in [r['kanji'], *r['traditional_list'], *r['permitted_list']]:
            if len(c) != 1 or not is_han(c):
                errs.append(f'漢字でない値 {c!r} (番号 {r["number"]})')
        if not r['readings']:
            errs.append(f'音訓が空 (番号 {r["number"]})')
    return errs


def strip_tex_comment(line: str) -> str:
    i = 0
    while i < len(line):
        if line[i] == '\\':
            i += 2
            continue
        if line[i] == '%':
            return line[:i]
        i += 1
    return line


def build_allowed(rows: list[dict], allow_variants: bool, strict_forms: bool, extra: set[str]) -> set[str]:
    allowed = {r['kanji'] for r in rows}
    if allow_variants:
        for r in rows:
            allowed.update(r['traditional_list'])
            allowed.update(r['permitted_list'])
    if not strict_forms:
        allowed.update(k for k, v in DEVICE_FORMS.items() if v in allowed)
    return allowed | extra


def read_allow_arg(arg: str) -> set[str]:
    p = Path(arg)
    text = arg
    if p.is_file():
        text = '\n'.join(l for l in p.read_text(encoding='utf-8').splitlines() if not l.lstrip().startswith('#'))
    return {c for c in text if is_han(c)}


def scan_text(text: str, name: str, allowed: set[str], tex: bool) -> list[tuple[str, int, str, str, str]]:
    """(name, 行, 字, 前後の文, 注記) の list。"""
    found = []
    for lineno, line in enumerate(text.split('\n'), 1):
        body = strip_tex_comment(line) if tex else line
        for i, c in enumerate(body):
            note = ''
            if is_radical(c):
                note = f'部首の符号 (正しくは {unicodedata.normalize("NFKC", c)})'
            elif not is_han(c) or c in allowed:
                continue
            ctx = ''.join(ch for ch in body[max(0, i - CONTEXT):i + CONTEXT + 1] if not is_selector(ch)).strip()
            found.append((name, lineno, c, ctx, note))
    return found


def kind_of(c: str, rows_by_variant: dict[str, str]) -> str:
    if c in rows_by_variant:
        return rows_by_variant[c]
    if c in DEVICE_FORMS:
        return f'情報機器の字体 (表は {DEVICE_FORMS[c]})'
    return ''


def run(args: argparse.Namespace) -> int:
    try:
        rows = load_table(args.table)
    except OSError as e:
        print(f'check-joyo-kanji: 表を読めない: {e}', file=sys.stderr)
        return 2
    extra: set[str] = set()
    for a in args.allow or []:
        extra |= read_allow_arg(a)
    allowed = build_allowed(rows, args.allow_variants, args.strict_forms, extra)
    variants = {}
    for r in rows:
        for c in r['traditional_list']:
            variants.setdefault(c, f'{r["kanji"]} の旧字体')
        for c in r['permitted_list']:
            if c != r['kanji']:
                variants.setdefault(c, f'{r["kanji"]} の許容字体')
    found = []
    for name in args.files:
        if name == '-':
            text, tex = sys.stdin.read(), bool(args.tex)
        else:
            p = Path(name)
            try:
                text = p.read_text(encoding='utf-8')
            except (OSError, UnicodeDecodeError) as e:
                print(f'check-joyo-kanji: 読めない: {name}: {e}', file=sys.stderr)
                return 2
            tex = args.tex if args.tex is not None else p.suffix.lower() in TEX_SUFFIXES
        found += scan_text(text, name, allowed, tex)
    for name, lineno, c, ctx, note in found:
        extra_note = note or kind_of(c, variants)
        print(f'{name}:{lineno}: {c} ({ctx})' + (f' — {extra_note}' if extra_note else ''))
    if found:
        counts = Counter(c for _, _, c, _, _ in found)
        if args.summary:
            print('--- 字ごと: ' + ' '.join(f'{c}×{n}' for c, n in counts.most_common()))
        print(f'表外 {len(found)} 箇所 ({len(counts)} 字)', file=sys.stderr)
        return 1
    return 0


def selftest() -> int:
    rows = load_table(DEFAULT_TABLE)
    errs = table_problems(rows)
    assert not errs, errs
    assert sum(1 for r in rows if r['traditional_list']) == 362
    assert sum(len(r['traditional_list']) for r in rows) == 364
    assert sum(1 for r in rows if r['permitted_list']) == 5
    assert sum(len(r['readings'].split(';')) for r in rows) == 4388
    assert all(v in {r['kanji'] for r in rows} for v in DEVICE_FORMS.values())

    def scan(text, tex=False, variants=False, strict=False, extra=frozenset()):
        allowed = build_allowed(rows, variants, strict, set(extra))
        return [c for _, _, c, _, _ in scan_text(text, 't', allowed, tex)]

    # 作った例。 纏・嘘・揃 は表外、 亞 は 亜 の旧字体、 塚 (U+FA10) は 塚 の旧字体 (互換漢字)
    assert scan('資料を纏める') == ['纏']
    assert scan('常用の字だけで書いた文。々ヶ〆〇') == []
    assert scan('亞細亞') == ['亞', '亞']
    assert scan('亞細亞', variants=True) == []
    assert scan('塚') == ['塚'] and scan('塚', variants=True) == []
    assert scan('叱る・頬') == [] and scan('叱る・頬', strict=True) == ['叱', '頬']
    assert scan('纏と嘘', extra={'纏'}) == ['嘘']
    assert scan('公⽤文書') == ['⽤']          # 康熙部首の ⽤
    assert scan('葛\U000E0100飾') == []                # 異体字セレクタは読み飛ばす
    # TeX の comment: % から行末を外す。 \% は文字の %
    tex = '本文で揃える % 纏める\n50\\% を揃える\n'
    assert scan(tex, tex=True) == ['揃', '揃']
    assert scan(tex, tex=False) == ['揃', '纏', '揃']
    # file を通した end-to-end: 行番号と exit
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / 'a.tex'
        p.write_text('一行目\n嘘を書く % 纏\n', encoding='utf-8')
        allow_file = Path(d) / 'allow.txt'
        allow_file.write_text('# 例外\n嘘\n', encoding='utf-8')
        ns = argparse.Namespace(table=DEFAULT_TABLE, allow=None, allow_variants=False, strict_forms=False,
                                tex=None, summary=False, files=[str(p)])
        found = scan_text(p.read_text(encoding='utf-8'), str(p),
                          build_allowed(rows, False, False, set()), True)
        assert [(l, c) for _, l, c, _, _ in found] == [(2, '嘘')], found
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert run(ns) == 1
            ns.allow = [str(allow_file)]
            assert run(ns) == 0
    print('selftest ok: 表 2136 字・重複なし・通し番号・旧字体つき 362 字 (旧字体 364)・許容字体つき 5 字・音訓 4388 / '
          '表外の検出・旧字体と情報機器の字体の切り替え・例外・部首の符号・TeX の comment・行番号と exit')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('files', nargs='*')
    ap.add_argument('--table', type=Path, default=DEFAULT_TABLE)
    ap.add_argument('--allow', action='append')
    ap.add_argument('--allow-variants', action='store_true')
    ap.add_argument('--strict-forms', action='store_true')
    ap.add_argument('--tex', dest='tex', action='store_true', default=None)
    ap.add_argument('--no-tex', dest='tex', action='store_false')
    ap.add_argument('--summary', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.files:
        ap.print_usage(sys.stderr)
        return 2
    return run(args)


if __name__ == '__main__':
    sys.exit(main())
