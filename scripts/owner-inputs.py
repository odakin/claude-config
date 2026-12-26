#!/usr/bin/env python3
"""owner-inputs.py — この機械の全部の窓の会話記録から、 本人が打った文だけを語で引く (読むだけ)。

いつ使うか = 「本人の決め・約束・未決」 と書く前、 引き継ぎ書や依頼書の「しない・待つ・〜まで」 を初めの発言まで戻って照らすとき
(conventions/requirements-from-source.md#holds-need-source)。 写しでなく発言そのものに戻る手を 1 行にする。
会話記録を grep すると、 別の窓からの便・hook の差し戻し・依頼書の引用が本人の発言に混ざる。 本人の文の見分けは
scripts/lib/owner_turn.py (正本の読み手) に任せる = ここでは見分けない。

  owner-inputs.py '<正規表現>' --since 2026-12-18 [--until 2026-12-26] [--session <id の頭>] [--chars 400]
  owner-inputs.py --count --since 2026-12-18       数と範囲だけ
  owner-inputs.py --selftest

出力の終わりの 1 行 = 見た範囲 (窓の数・発言の数・期間)。 「無かった」 と書くときは、 この行と引いた語を一緒に書く。
見ていないもの = 別の機械の会話 (scripts/transcript-share.py)、 アプリの外で言われたこと、 --since より前に書き終わった記録。
終了コード = 当たりが在れば 0、 無ければ 1、 引数の誤りは 2。
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import owner_turn  # noqa: E402

ROOTS = ('~/.claude*/projects/*/*.jsonl',)


def day(text, end=False):
    """この機械の時刻の日付 (YYYY-MM-DD) か日時を、 記録の書き方 (UTC の ISO) に直す。 --until の日付はその日の終わりまで。"""
    d = dt.datetime.fromisoformat(text)
    if len(text) == 10 and end:
        d += dt.timedelta(days=1)
    return d.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')


def collect(patterns, since, until='', session=''):
    """[{ts, sid, text}] を時刻順に。 同じ発言が 2 つの記録に在るとき (会話の写し) は、 同じ窓の中の重なりだけを除く。"""
    start = dt.datetime.fromisoformat(since).replace(tzinfo=dt.timezone.utc).timestamp()
    seen, rows = set(), []
    for pattern in patterns:
        for path in sorted(glob.glob(os.path.expanduser(pattern))):
            sid = os.path.basename(path)[:8]
            if os.path.getmtime(path) < start or (session and not os.path.basename(path).startswith(session)):
                continue
            for e in owner_turn.owner_entries(path):
                key = (sid, e['ts'], e['text'][:80])
                if e['ts'] >= since and (not until or e['ts'] < until) and key not in seen:
                    seen.add(key)
                    rows.append({'ts': e['ts'], 'sid': sid, 'text': e['text']})
    return sorted(rows, key=lambda r: r['ts'])


def local(ts):
    return dt.datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone().strftime('%m/%d %H:%M')


def main(argv=None):
    ap = argparse.ArgumentParser(description='この機械の会話記録から、 本人が打った文だけを引く')
    ap.add_argument('pattern', nargs='?', help='正規表現 (大文字小文字を分けない)')
    ap.add_argument('--since', help='この日から (この機械の時刻、 YYYY-MM-DD か日時)。 必ず要る')
    ap.add_argument('--until', default='')
    ap.add_argument('--session', default='', help='窓の id の頭 (1 つの窓だけ)')
    ap.add_argument('--chars', type=int, default=400)
    ap.add_argument('--count', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.since or not (a.pattern or a.count):
        ap.error('引く語と --since が要る (数だけなら --count)')
    try:
        since, until = day(a.since), day(a.until, end=True) if a.until else ''
        rx = re.compile(a.pattern or '', re.I)
    except (ValueError, re.error) as exc:
        ap.error(str(exc))
    rows = collect(ROOTS, since, until, a.session)
    hits = [] if a.count else [r for r in rows if rx.search(r['text'])]
    for r in hits:
        print(local(r['ts']), r['sid'], ' '.join(r['text'].split())[:a.chars])
    span = f"{local(rows[0]['ts'])}〜{local(rows[-1]['ts'])}" if rows else 'なし'
    print(f"見た範囲 = この機械の {len({r['sid'] for r in rows})} 窓・本人の {len(rows)} 発言 ({span})" + ('' if a.count else f'、 当たり {len(hits)}'))
    return 0 if hits or a.count else 1


def selftest():
    fails = []

    def check(ok, msg):
        print(('PASS ' if ok else 'FAIL ') + msg)
        if not ok:
            fails.append(msg)
    with tempfile.TemporaryDirectory() as td:
        def say(ts, text, kind='human', role='user'):
            return {'type': role, 'timestamp': ts, 'uuid': ts + text[:4], 'origin': {'kind': kind}, 'message': {'role': role, 'content': text}}
        a, b = Path(td) / 'aaaaaaaa-1.jsonl', Path(td) / 'bbbbbbbb-2.jsonl'
        a.write_text('\n'.join(json.dumps(x, ensure_ascii=False) for x in (
            say('2026-03-01T01:00:00.000Z', '机は窓の側に置いて'),
            say('2026-03-02T01:00:00.000Z', '<cross-session-message from="uds:x">机の話は 本人「置かないで」 と引き継ぎ書に在ります</cross-session-message>', kind='peer'),
            say('2026-03-02T02:00:00.000Z', '机は置かない決まりです', role='assistant'),
            say('2026-03-03T01:00:00.000Z', '机を 2 つにして'))) + '\n', encoding='utf-8')
        b.write_text(json.dumps(say('2026-03-02T05:00:00.000Z', '椅子は後で'), ensure_ascii=False) + '\n', encoding='utf-8')
        pat = [str(Path(td) / '*.jsonl')]
        rows = collect(pat, '2026-02-01T00:00:00')
        check([r['text'] for r in rows] == ['机は窓の側に置いて', '椅子は後で', '机を 2 つにして'], f'本人の文だけを、 窓をまたいで時刻順に出す {rows}')
        check(all('引き継ぎ書' not in r['text'] and '決まり' not in r['text'] for r in rows), '別の窓の便と agent の文は、 本人の発言に数えない')
        check([r['text'] for r in collect(pat, '2026-03-02T00:00:00', '2026-03-03T00:00:00')] == ['椅子は後で'], '期間の外の発言は出さない')
        check({r['sid'] for r in collect(pat, '2026-02-01T00:00:00', session='bbbb')} == {'bbbbbbbb'}, '窓を 1 つに絞れる')
        os.utime(b, (0, 0))
        check(len(collect(pat, '2026-02-01T00:00:00')) == 2, '期間より前に書き終わった記録は開かない')
        d1, d2 = day('2026-03-02'), day('2026-03-02', end=True)
        check((dt.datetime.fromisoformat(d2) - dt.datetime.fromisoformat(d1)).total_seconds() == 86400, '--until の日付は、 その日の終わりまでを含む')
        global ROOTS
        keep, ROOTS = ROOTS, tuple(pat)
        try:
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(['棚', '--since', '2026-02-01'])
        finally:
            ROOTS = keep
        check(rc == 1 and '見た範囲' in buf.getvalue() and '当たり 0' in buf.getvalue(), f'当たりが無くても、 見た範囲を出して 1 で終わる {buf.getvalue()!r}')
    print('selftest:', 'OK' if not fails else f'{len(fails)} FAIL')
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
