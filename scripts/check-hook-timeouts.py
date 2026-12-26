#!/usr/bin/env python3
"""check-hook-timeouts.py — 毎回時間切れになっている hook (= 何も見ずに通している検査) を、 会話の記録から見つける。

なぜ: hook は settings の timeout を越えると harness に打ち切られ、 その呼び出しは検査なしで進む
(conventions/hook-authoring.md#pretooluse-timeout-fail-open)。 1 回の時間切れは混んだ機械でも起きるが、 毎回なら検査は死んでいる。
死んだ検査は何も言わないので、 気づく口が無い (実測: 書き込みを見る検査が、 控えの作り直しを上限の秒で切られ続け、 28 日のあいだ
1 度も答えなかった。 見つけたのは、 画面の「hook が時間内に答えなかった」 を見た本人)。

数え方: 会話の記録の attachment `hook_cancelled` (timedOut) を、 hook と、 その hook が掛かった口 (hookName = `PreToolUse:Write` など)
ごとに数える。 分母 = 同じ窓の同じ時間の、 その口の呼び出しの数 (道具の口 = その道具の呼び出し、 Stop = turn の終わり、
UserPromptSubmit = 届いた文)。 hook が答えた回は記録に残らないことが多いので、 答えた回は数えない。
知らせる線 = 直近の時間に MIN 回以上あり、 分母の RATE 以上が時間切れ。 混んだ時だけの時間切れは割合が低いので出ない
(実測 = 6 時間ごとに見ていちばん高くて 2 割弱)。 10 割に近い線にしない = 一部の入力ではすぐ答える hook は、 残りの入力で毎回死んでいても
割合が 6 割ほどに止まる (実測 = 文の file だけで重い検査を使う hook)。

  check-hook-timeouts.py [--hours 6] [--all]     線を越えたもの (--all = 時間切れの在った hook の全部)
  check-hook-timeouts.py --surface               前に数えた結果をすぐ出す (session の開始の一覧用)。 REFRESH_MIN 分より古ければ、
                                                 出した後に背景で数え直す = 開始を待たせず、 自分が時間切れにならない
  check-hook-timeouts.py --selftest
終了コード = 線を越えたものが在れば 1。 無ければ何も出さず 0。 読むのは記録の終わりの TAIL_MB だけ (混んだ機械で重くしない)。
直し方の向き = 上限を延ばさず、 何を読んで遅いかを測る。 期限の中で終わらない仕事は、 途中までを残して次が続きから進む形にするか、 hook の外で作る。
"""
import argparse
import collections
import glob
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOTS = '~/.claude*/projects/*/*.jsonl'
TAIL_MB = 24
MIN, RATE = 5, 0.5
STATE = '~/.claude/state/hook-timeouts.json'   # env CHECK_HOOK_TIMEOUTS_STATE
REFRESH_MIN, STALE_H = 60, 24                 # これより古い結果は出さない (直した後まで鳴らし続けない)


def _tail(path, nbytes):
    with open(path, 'rb') as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - nbytes))
        lines = f.read().split(b'\n')
    return lines[1:] if size > nbytes else lines


def _hook(a):
    cmd = str(a.get('command') or '?').split()
    name = os.path.basename(cmd[0]) if cmd else '?'
    return name if '.' in name else ' '.join(cmd[:3])   # `command hook 46` のように名の無い形はそのまま


def scan(paths, since):
    """{(hook, 口): {'late': 数, 'calls': 数, 'limit': ミリ秒, 'windows': {窓: 時間切れの数}}}"""
    out = {}
    for path in paths:
        calls, late, limit = collections.Counter(), collections.Counter(), {}
        for raw in _tail(path, TAIL_MB << 20):
            if not (b'hook_cancelled' in raw or b'"tool_use"' in raw or b'stop_hook_summary' in raw or b'"type":"user"' in raw
                    or b'"type": "user"' in raw):
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(e, dict) or str(e.get('timestamp') or '') < since or e.get('isSidechain'):
                continue
            a = e.get('attachment') if isinstance(e.get('attachment'), dict) else {}
            if a.get('type') == 'hook_cancelled' and a.get('timedOut'):
                k = (_hook(a), str(a.get('hookName') or a.get('hookEvent') or '?'))
                late[k] += 1
                limit[k] = a.get('timeoutMs')
            elif e.get('subtype') == 'stop_hook_summary':
                calls['Stop'] += 1
            elif e.get('type') in ('assistant', 'user'):
                content = (e.get('message') or {}).get('content')
                blocks = content if isinstance(content, list) else []
                for b in blocks:
                    if isinstance(b, dict) and b.get('type') == 'tool_use':
                        calls['PreToolUse:' + str(b.get('name'))] += 1
                        calls['PostToolUse:' + str(b.get('name'))] += 1
                if e.get('type') == 'user' and not any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in blocks):
                    calls['UserPromptSubmit'] += 1
        for k, n in late.items():
            r = out.setdefault(k, {'late': 0, 'calls': 0, 'limit': limit.get(k), 'windows': {}})
            r['late'] += n
            r['calls'] += max(n, calls[k[1]])
            r['windows'][os.path.basename(path)[:8]] = n
    return out


def dead(rows):
    return {k: r for k, r in rows.items() if r['late'] >= MIN and r['late'] >= RATE * r['calls']}


def line(k, r, hours):
    wins = '・'.join(f'{w} {n} 回' for w, n in sorted(r['windows'].items(), key=lambda x: -x[1])[:4])
    lim = f"上限 {r['limit'] / 1000:g} 秒" if r.get('limit') else '上限は不明'
    return f"{k[0]} ({k[1]}、 {lim}): 直近 {hours:g} 時間で {r['calls']} 回のうち {r['late']} 回が時間切れ (窓 {wins})"


def report(hours, everything=False):
    now = time.time()
    paths = [p for p in glob.glob(os.path.expanduser(ROOTS)) if os.path.getmtime(p) >= now - hours * 3600]
    rows = scan(paths, datetime.fromtimestamp(now - hours * 3600, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S'))
    bad, out = dead(rows), []
    if bad:
        out.append('⏱ 毎回時間切れの hook = 何も見ずに通している検査 (上限を延ばさず、 何を読んで遅いかを測る):')
        out += ['  - ' + line(k, r, hours) for k, r in sorted(bad.items(), key=lambda x: -x[1]['late'])]
    if everything:
        out.append('時間切れの在った hook の全部:')
        out += ['  - ' + line(k, r, hours) for k, r in sorted(rows.items(), key=lambda x: -x[1]['late'])]
    return '\n'.join(out), bool(bad)


def state_path():
    return Path(os.path.expanduser(os.environ.get('CHECK_HOOK_TIMEOUTS_STATE') or STATE))


def refresh(hours):
    """数えて state に書く。 並んで起きた 2 本目は、 1 本目が 10 分以内に始めていれば何もしない。"""
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    mark = p.with_suffix('.running')
    try:
        if time.time() - mark.stat().st_mtime < 600:
            return
    except OSError:
        pass
    mark.write_text(str(os.getpid()))
    try:
        os.nice(10)
        text, bad = report(hours)
        tmp = p.with_suffix(f'.{os.getpid()}.tmp')
        tmp.write_text(json.dumps({'at': time.time(), 'bad': bad, 'text': text}, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, p)
    finally:
        mark.unlink(missing_ok=True)


def surface(hours, start=None):
    """(出す文, 終了コード)。 start = 背景の数え直しの起こし方 (試験で差し替える)。"""
    try:
        d = json.loads(state_path().read_text(encoding='utf-8'))
        age = time.time() - float(d['at'])
    except (OSError, ValueError, KeyError, TypeError):
        d, age = {}, float('inf')
    if age > REFRESH_MIN * 60:
        (start or (lambda: subprocess.Popen([sys.executable, os.path.abspath(__file__), '--refresh', '--hours', str(hours)],
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            start_new_session=True)))()
    if not d.get('bad') or age > STALE_H * 3600:
        return '', 0
    return f"{d['text']}\n  (数えた時刻 = {time.strftime('%m/%d %H:%M', time.localtime(d['at']))})", 1


def main(argv=None):
    ap = argparse.ArgumentParser(description='毎回時間切れの hook を見つける')
    ap.add_argument('--hours', type=float, default=6)
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--surface', action='store_true')
    ap.add_argument('--refresh', action='store_true', help='数えて state に書くだけ (--surface が背景で起こす)')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.refresh:
        refresh(a.hours)
        return 0
    text, bad = surface(a.hours) if a.surface else report(a.hours, a.all)
    if text:
        print(text)
    return 1 if bad else 0


def selftest():
    fails = []

    def check(ok, msg):
        print(('PASS ' if ok else 'FAIL ') + msg)
        if not ok:
            fails.append(msg)
    t = '2026-03-02T01:00:00.000Z'

    def use(name):
        return {'type': 'assistant', 'timestamp': t, 'message': {'content': [{'type': 'tool_use', 'name': name, 'id': 'x'}]}}

    def cut(cmd, name, at=t, timed=True):
        return {'type': 'attachment', 'timestamp': at, 'attachment': {'type': 'hook_cancelled', 'hookName': name, 'command': cmd,
                                                                      'timedOut': timed, 'timeoutMs': 5000}}
    with tempfile.TemporaryDirectory() as td:
        def put(name, rows):
            p = Path(td) / f'{name}.jsonl'
            p.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
            return str(p)
        since = '2026-03-02T00:00:00'
        g, s = '~/.claude/hooks/look-guard.sh', '~/.claude/hooks/end-check.sh'
        a = put('aaaaaaaa', [x for _ in range(6) for x in (use('Write'), cut(g, 'PreToolUse:Write'))] + [use('Bash')] * 40)
        rows = scan([a], since)
        r = rows[('look-guard.sh', 'PreToolUse:Write')]
        check((r['late'], r['calls']) == (6, 6) and dead(rows), f'同じ道具の呼び出しだけを分母にして、 毎回の時間切れを挙げる {r}')
        check('6 回のうち 6 回' in line(('look-guard.sh', 'PreToolUse:Write'), r, 6) and '上限 5 秒' in line(('h', 'e'), r, 6), '行に、 分母・時間切れの数・上限が出る')
        b = put('bbbbbbbb', [use('Write')] * 40 + [cut(g, 'PreToolUse:Write')] * 6)
        check(not dead(scan([b], since)), '混んだ時だけの時間切れ (40 回のうち 6 回) は挙げない')
        c = put('cccccccc', [x for _ in range(5) for x in ({'type': 'system', 'subtype': 'stop_hook_summary', 'timestamp': t}, cut(s, 'Stop'))])
        check(('end-check.sh', 'Stop') in dead(scan([c], since)), 'turn の終わりの hook は、 turn の数を分母にする')
        d = put('dddddddd', [x for _ in range(6) for x in (use('Write'), cut(g, 'PreToolUse:Write', at='2026-03-01T00:00:00.000Z'))])
        check(not scan([d], since), '時間の窓の外の時間切れは数えない')
        e = put('eeeeeeee', [x for _ in range(6) for x in (use('Write'), cut(g, 'PreToolUse:Write', timed=False))])
        check(not scan([e], since), '時間切れでない取り消し (本人が止めた turn) は数えない')
        f = put('ffffffff', [x for _ in range(4) for x in (use('Write'), cut(g, 'PreToolUse:Write'))])
        check(not dead(scan([f], since)), f'{MIN} 回に届かなければ挙げない')
        check(scan([a, f], since)[('look-guard.sh', 'PreToolUse:Write')]['late'] == 10, '窓をまたいで足す')
        saved = os.environ.get('CHECK_HOOK_TIMEOUTS_STATE')
        os.environ['CHECK_HOOK_TIMEOUTS_STATE'] = str(Path(td) / 'state.json')
        started = []
        go = lambda: started.append(1)   # noqa: E731
        try:
            check(surface(6, go) == ('', 0) and len(started) == 1, '結果がまだ無ければ、 何も出さずに背景で数え始める')
            state_path().write_text(json.dumps({'at': time.time() - 60, 'bad': True, 'text': 'x'}))
            text, rc = surface(6, go)
            check(rc == 1 and text.startswith('x') and '数えた時刻' in text and len(started) == 1, '新しい結果は、 数え直さずに時刻つきで出す')
            state_path().write_text(json.dumps({'at': time.time() - 7200, 'bad': True, 'text': 'x'}))
            check(surface(6, go)[1] == 1 and len(started) == 2, '古くなった結果は、 出した後に数え直す')
            state_path().write_text(json.dumps({'at': time.time() - 90000, 'bad': True, 'text': 'x'}))
            check(surface(6, go) == ('', 0) and len(started) == 3, f'{STALE_H} 時間より古い結果は出さない')
        finally:
            os.environ.pop('CHECK_HOOK_TIMEOUTS_STATE', None) if saved is None else os.environ.__setitem__('CHECK_HOOK_TIMEOUTS_STATE', saved)
    print('selftest:', 'OK' if not fails else f'{len(fails)} FAIL')
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
