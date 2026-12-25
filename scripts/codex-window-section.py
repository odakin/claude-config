#!/usr/bin/env python3
"""codex-window-section.py — どの Codex の窓をアプリの左の一覧のどの区画に置くかを、 公式の一覧の返事から答える (アプリは変えない)。

区画 = アプリのサイドバーの「セクション」。 窓を入れても変わるのは表示の場所だけで、 作業フォルダ・権限・所属は変わらない
(実測)。 変えるのはアプリの道具だけ (アプリの中の窓が呼ぶ) なので、 この道具は呼ぶ名前と引数を書いて返す。 窓は、
返った呼び出しを打ってもう一度聞く = 「よい」 が返れば終わり。 表示だけの話なので、 どの答えでも仕事は止めない。

使い方:
  codex-window-section.py place --board DIR [--project KEY] [--final] [--thread ID]
      掲示板の設定 (board.options.json の codex_sections と case_names) と窓の名前から、 行き先を決めて plan と同じ答えを返す:
      係の窓 (〈案件〉の指揮所・対話所・弁護役・書記所・検収所) = その案件の区画 (無ければ作る) / 畳む区画に割り当てた project の仕事の窓と、
      その案件の係 (指揮所は除く = 1 行だけ外に残す) = 畳む区画 / ほかの project の仕事の窓 = その案件の区画が在るときだけ。
  codex-window-section.py plan --section NAME [--desk 指揮所|対話所|弁護役|書記所|検収所] [--if-exists] [--folded [--final]] [--thread ID]
      NAME の区画に、 この窓 (既定 $CODEX_THREAD_ID) を入れるための次の 1 手。
      --if-exists  区画が在るときだけ入れる (無ければ作らずに「よい」)
      --folded     人が畳んでおく区画。 表示中の窓を入れるとアプリが畳みを開くので、 表示中か分からない間は「あとで」 と答える。
                   --final = 仕事の終わりの 1 回 (表示中と分かるときだけ見送る)
      exit 0 = よい / 3 = 呼び出しを 1 つ打ってもう一度 / 4 = あとで・見送る / 2 = 答えられない (仕事に進む)
  codex-window-section.py empty [--keep NAME]...
      道具が作った区画のうち、 中身の無いものを消す呼び出し。 --keep の名と、 人が畳んでおく区画の名 (place か plan --folded が
      この機械で読んだもの = 控えに残る) は出さない。 exit 0 = 無い / 3 = 在る
  codex-window-section.py show
      今の区画の名前・id・畳み・中の窓を、 並びの順に出す (見るだけ。 アプリの外の端末からも使える)。 exit 0 = 読めた / 2 = 読めない
  --selftest

何を読むか (規約 = conventions/codex-desktop-triage.md#sidebar-sections):
  - 区画と中身 = アプリの公式の一覧 (list_threads) の返事。 窓が呼び、 この道具は窓の会話の記録に残った返事を読む (窓に id を
    写させない)。 新しい返事が無ければ、 まず一覧を呼ばせる。 ⚠️ この機械の窓の記録 (state_5.sqlite) の区画の id は、 アプリの
    道具が使う id とは別物 (アプリのコードの読み) なので、 呼び出しには使わない。
  - 誰が作ったか = 「作る」 の成功の返事に在った id だけ。 失敗・返事が分からない・控えが読めないときは、 同じ名の区画が在っても
    手で作ったものと同じに扱う = 使うが、 中の順を変えず、 消さず、 寄せない。 その間に人が同じ名の区画を作っても取り違えない。
  - 同じ名の道具の区画が 2 つ在れば (同時に立つと起きる。 アプリは断らない = 実測)、 中身の多いほう、 同じなら先に作ったほうに寄せる。
  - アプリは、 閉じた窓を区画の中身に残し、 その区画の中で何かが動いたときに外す (実測)。 この機械の記録で閉じている窓は、 中身に数えず、
    「この窓の前に」 の相手にもしない。
  - 消してよいのは、 道具が作った・作って 10 分より経った (いま作った窓が入る前かもしれない)・公式の一覧で中身が空・この機械の記録でも
    同じ名の区画に開いた窓が無い、 が全部揃うときだけ。 人が畳んでおく区画は、 空でも消さない。 place は、 窓が正しい所に入った後に、
    前の組が残した空の区画が在れば、 それを消す呼び出しも返す。
  - 並び = 係の窓 (指揮所・対話所・弁護役・書記所・検収所 の順)、 その下に仕事の窓 (入った順)。 係は窓の名前で読む (lib/window_names.py)。
    アプリは、 位置を言わずに移した窓を区画の先頭に入れ、 「この窓の前に」 しか言えない (実測)。 したがって末尾に入るには 2 手 =
    最後の窓の前に入り、 その窓をこの窓の前に移す (2 手目は 1 手目の直後に、 一覧を挟まずに返す)。 手で作った区画でも同じ 2 手で、
    ほかの窓どうしの順は変わらない。 人が畳んでおく区画では入るだけにする (2 手目は、 表示中かもしれない別の窓を動かす)。
控え = ${AGENT_BOARD_CACHE_DIR:-~/.cache/agent-board}/codex-sections.json (この機械だけ。 消えても、 在る区画が手で作ったものと同じ扱いになるだけ)。
show が読むもの = アプリの保存 (~/.codex/.codex-global-state.sqlite の sidebar-custom-sections-v3)。 区画の id はアプリの道具の id と同じで、
畳みの状態はここにだけ在る (実測)。 公式の口ではないので、 窓を動かす判断 (place・plan・empty) には使わない。
表示中の窓 = アプリの記録 (~/Library/Logs/com.openai.codex) の最後の行。 公式の口ではないので、 読めなければ「分からない」。
"""
import argparse
import datetime as dt
import fcntl
import glob
import json
import os
import re
import socket
import sqlite3
import sys
import time
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), 'lib'))
import window_names  # noqa: E402

ORDER = ('指揮所', '対話所', '弁護役', '書記所', '検収所')
BUILT_IN = {'pinned', 'threads', 'chats', 'projects', 'agents', 'orbit'}
CHANGES = {'create_sidebar_section', 'delete_sidebar_section', 'move_thread_to_sidebar_section'}
TOOL = 'mcp__codex_app__'
LIST_TTL = 5 * 60   # seconds an answer of the app's list is used for
YOUNG = 10 * 60   # seconds in which an empty section may be waiting for the window that made it
THREAD = 'codex:thread:local:'
ROUTE = re.compile(rb'ownerRoutePath=(\S+) windowId=(\d+)')


def state_db():
    return os.path.join(os.environ.get('CODEX_HOME') or os.path.expanduser('~/.codex'), 'state_5.sqlite')


def ledger_path():
    return os.path.join(os.environ.get('AGENT_BOARD_CACHE_DIR') or os.path.expanduser('~/.cache/agent-board'), 'codex-sections.json')


def local(me, path=None):
    """(this window's record file, {thread id: name}, {names of the sections that hold an open window here}, {closed threads})."""
    db = sqlite3.connect(f'file:{path or state_db()}?mode=ro', uri=True, timeout=10)
    try:
        names = {i: n or '' for i, n in db.execute('select id, name from threads')}
        row = db.execute('select rollout_path from threads where id = ?', (me,)).fetchone()
        used = {n for n, in db.execute('select s.name from threads t join thread_sections s on s.id = t.thread_section_id where t.archived = 0')}
        closed = {i for i, in db.execute('select id from threads where archived != 0')}
        return row and row[0], names, used, closed
    finally:
        db.close()


def saved_sections(path):
    """[(section id, name, folded, [item key])] as the app saved them, in its order."""
    for mode in ('ro', 'rw'):   # a WAL database whose writer is gone does not open read-only: then read-write, writing refused
        db = None
        try:
            db = sqlite3.connect(f'file:{path}?mode={mode}', uri=True, timeout=10)
            db.execute('pragma query_only = on')
            rows = db.execute("select value from settings where key = 'sidebar-custom-sections-v3'").fetchall()
            break
        except sqlite3.Error:
            if mode == 'rw':
                raise
        finally:
            if db:
                db.close()
    return [(x['id'], x.get('name') or '', x['id'] in (st.get('collapsedSectionIds') or ()), list(x.get('itemKeys') or []))
            for v, in rows for st in json.loads(v).values() for x in st['sections']]


def show(path):
    try:
        found = saved_sections(os.path.join(os.path.dirname(path), '.codex-global-state.sqlite'))
        _, names, _, closed = local('', path)
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        print(f'アプリの保存が読めない ({err})')
        return 2
    for i, name, folded, keys in found:
        print(f"「{name}」 {i} {'畳み' if folded else '開き'} {len(keys)} 件")
        for k in keys:
            t = k[len(THREAD):] if k.startswith(THREAD) else ''
            print(f"    {t[:8]} {names.get(t, '')}{' (閉じた窓)' if t in closed else ''}" if t else f'    {k}')
    if not found:
        print('区画は無い')
    return 0


def app_calls(record):
    """This window's finished calls of the app's own tools, oldest first: [{tool, args, ok, answer, start, end}]."""
    out = []
    with open(record, encoding='utf-8', errors='replace') as f:
        for line in f:
            if '"McpToolCall"' not in line or '"codex_app"' not in line:
                continue
            try:
                d = json.loads(line)
                p, item = d['payload'], d['payload']['item']
                if p.get('type') != 'item_completed' or item.get('type') != 'McpToolCall' or item.get('server') != 'codex_app':
                    continue
                res = item.get('result') or {}
                text = next((c.get('text') for c in res.get('content') or [] if c.get('type') == 'text'), '')
                try:
                    answer = json.loads(text)
                except ValueError:
                    answer = None
                end = (p.get('completed_at_ms') or dt.datetime.fromisoformat(d['timestamp'].replace('Z', '+00:00')).timestamp() * 1000) / 1000
                out.append({'tool': item.get('tool'), 'args': item.get('arguments') or {}, 'answer': answer, 'end': end, 'start': (p.get('started_at_ms') or end * 1000) / 1000,
                            'ok': item.get('status') == 'completed' and res.get('isError') is False and isinstance(answer, dict)})
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
    return out


def sections_now(calls, now, asked=0):
    """[(section id, name, [item key])] from the newest list, or None when none is newer than this window's last change
    (`asked` = when it was last told to create one: that call may have worked though its answer never came)."""
    changed = max([asked] + [c['end'] for c in calls if c['tool'] in CHANGES])
    for c in reversed(calls):
        if c['tool'] == 'list_threads' and c['ok'] and isinstance(c['answer'].get('sections'), list):
            if c['start'] < changed or now - c['end'] > LIST_TTL:
                return None
            return [(s['sectionId'], s.get('name') or '', list(s.get('itemKeys') or [])) for s in c['answer']['sections'] if s.get('sectionId') not in BUILT_IN]
    return None


def shown_in_app(logs=None):
    """The last view each of the app's windows showed ({window number: thread id or page}), or None when it cannot be read."""
    base = logs or os.environ.get('CODEX_APP_LOGS') or os.path.expanduser('~/Library/Logs/com.openai.codex')
    files = sorted(glob.glob(os.path.join(base, '*', '*', '*', '*-t0-*.log')), key=os.path.getmtime)[-6:]
    views = {}
    for f in files:   # oldest first, so a later line replaces an earlier one
        try:
            with open(f, 'rb') as fh:
                fh.seek(max(0, os.path.getsize(f) - 16_000_000))
                for m in ROUTE.finditer(fh.read()):
                    views[m[2].decode()] = m[1].decode('utf-8', 'replace').split('?')[0].rsplit('/', 1)[-1]
        except OSError:
            continue
    return views or None


class Ledger:
    """Which sections this tool had made, kept beside the board's other local files; a broken or missing file knows none."""

    def __init__(self, path):
        self.path, self.data, self.usable = path, {'made': {}, 'asked': []}, True

    def __enter__(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.fh = open(self.path, 'a+', encoding='utf-8')
            fcntl.flock(self.fh, fcntl.LOCK_EX)
            self.fh.seek(0)
            text = self.fh.read()
            got = json.loads(text) if text.strip() else self.data
            if not (isinstance(got, dict) and isinstance(got.get('made'), dict) and isinstance(got.get('asked'), list)):
                raise ValueError('not a ledger')
            self.data = got
        except (OSError, ValueError):
            self.usable = False   # never overwritten: whoever broke it can still read it
        self.before = json.dumps(self.data, sort_keys=True)
        return self

    def __exit__(self, *_):
        if self.usable and json.dumps(self.data, sort_keys=True) != self.before:
            self.fh.seek(0)
            self.fh.truncate()
            json.dump(self.data, self.fh, ensure_ascii=False, indent=1)
        if getattr(self, 'fh', None):
            self.fh.close()

    def made(self):
        return self.data['made'] if self.usable else {}

    def folded(self, board=None, name=None):
        """The names of the sections the owner keeps folded, as last read from each board's settings; with `board`, first
        record its name (none = that board has no folded section now). `empty` keeps them without being told."""
        if board is not None:
            got = {k: v for k, v in (self.data.get('folded') or {}).items() if k != board}
            self.data['folded'] = {**got, **({board: name} if name else {})}
        return set((self.data.get('folded') or {}).values()) if self.usable else set()

    def settle(self, me, calls, now):
        """A section is ours only by the id in a successful answer to a "create" this tool asked this window for. The first
        such call after the question answers it, well or badly; a section of that name without that answer is nobody's we know."""
        left = []
        for a in self.data['asked']:
            c = next((c for c in calls if c['tool'] == 'create_sidebar_section' and c['args'].get('name') == a['name'] and c['start'] >= a['at']), None) if a['thread'] == me else None
            if c and c['ok'] and c['answer'].get('sectionId') and c['answer'].get('name') == a['name']:
                self.data['made'][c['answer']['sectionId']] = {'name': a['name'], 'thread': me, 'at': c['end']}
            elif not c and now - a['at'] < 86400:
                left.append(a)
        self.data['asked'] = left

    def open_question(self, me):
        return max((a['at'] for a in self.data['asked'] if a['thread'] == me), default=0)

    def give_up(self, me):
        """A newer list came and the "create" still has no answer: it never counts, whatever is called later."""
        self.data['asked'] = [a for a in self.data['asked'] if a['thread'] != me]

    def ask(self, name, me, now):
        self.data['asked'] = [a for a in self.data['asked'] if (a['thread'], a['name']) != (me, name)] + [{'name': name, 'thread': me, 'at': now}]


def rank(name, desk=''):
    """A desk's place in the section; every other window comes after the desks."""
    d = desk or window_names.case_and_desk(name, SHOWN)[1]
    return ORDER.index(d) if d in ORDER else len(ORDER)


def call(tool, **args):
    return {'tool': TOOL + tool, 'args': args}


SHOWN = {}   # the board's tables of how a case is shown (`case_names`, `case_joints`), as `settings` last read them


def settings(board):
    """The board's `codex_sections` that holds on this machine, and its `case_names` (ai-collaboration board_config.py)."""
    got = {}
    for f in ('board.json', 'board.options.json'):
        path = os.path.join(os.path.expanduser(board), f)
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                got.update(json.load(fh))
    SHOWN.clear()
    SHOWN.update({k: got[k] for k in ('case_names', 'case_joints') if isinstance(got.get(k), dict)})
    sec = got.get('codex_sections')
    here, hosts = short(os.environ.get('CODEX_PLACEMENT_HOST') or socket.gethostname()), (sec or {}).get('hosts')
    return None if hosts and here not in {short(h) for h in hosts} else sec, got.get('case_names') or {}


def short(host):
    return str(host).lower().split('.')[0].replace(' ', '-')


def destination(title, project, sec, cases):
    """(section, desk, only when it exists, the owner keeps it folded) for a window, or None = it stays where the app lists it."""
    fold = sec.get('folded') or {}
    case, desk = window_names.case_and_desk(title, SHOWN)
    if desk and case == fold.get('name'):
        return None if desk == ORDER[0] else (case, desk, False, True)   # the one line of that work that stays in sight
    if desk:
        return case, desk, False, False
    if project in fold.get('projects', ()):
        return fold['name'], '', False, True
    return (cases[project], '', True, False) if project in cases else None


def join(me, section, others, at=None):
    """The move that puts this window at `at` among the section's other items (None = anywhere: the app puts it at the top).
    The app only takes "before this window", so the end is first "before the last window" (second_move puts that one back)."""
    move = {'threadId': me, 'sectionId': section, 'hostId': 'local'}
    if at is not None:
        after, ahead = [k for k in others[at:] if k.startswith(THREAD)], [k for k in others[:at] if k.startswith(THREAD)]
        if after or ahead:
            move['beforeThreadId'] = (after[0] if after else ahead[-1])[len(THREAD):]
    return call('move_thread_to_sidebar_section', **move)


def second_move(calls, me, names, desk, made):
    """After this window went before the last window to reach the end, the move that puts that window back before it.
    It is returned right after the first one, without a list in between (the app answered where the first one put it)."""
    last = next((c for c in reversed(calls) if c['tool'] in CHANGES), None)
    a = (last or {}).get('args') or {}
    other = a.get('beforeThreadId')
    if not (last and last['ok'] and last['tool'] == 'move_thread_to_sidebar_section' and a.get('threadId') == me and other):
        return None
    if a.get('sectionId') in made and rank(names.get(other, '')) > rank(names.get(me, ''), desk):
        return None   # an ordinary move above a later desk or worker, not the first of two
    return call('move_thread_to_sidebar_section', threadId=other, sectionId=a['sectionId'], hostId='local', beforeThreadId=me)


def plan(sections, names, name, me, desk='', made=None, if_exists=False, used=(), order=True):
    """The one call this window makes next, or None when it is where it belongs (or has nowhere to go).
    order=False (a section the owner keeps folded): only join it."""
    made, mine_key = made or {}, THREAD + me
    items = {i: keys for i, _, keys in sections}
    same = [i for i, n, _ in sections if n == name]
    if not same:
        return None if if_exists else call('create_sidebar_section', name=name)
    ours = [i for i in same if i in made]
    keep = min(ours, key=lambda i: (-len([k for k in items[i] if k != mine_key]), made[i]['at'], i)) if ours else same[0]
    inside = next((i for i in items if mine_key in items[i]), None)
    others = [k for k in items[keep] if k != mine_key]
    if not ours:   # not known as ours: join it at the end, change nothing else
        return None if inside in same else join(me, keep, others, len(others) if order else None)
    if not order:
        if inside != keep:
            return join(me, keep, others)
    else:
        mine = rank(names.get(me, ''), desk)
        rest = [rank(names.get(k[len(THREAD):], '')) if k.startswith(THREAD) else len(ORDER) for k in others]
        at = items[keep].index(mine_key) if inside == keep else None
        above = max((j for j, r in enumerate(rest) if r < mine), default=-1)   # the last item that belongs above this window
        # in place = below that item, and no later desk or worker between it and this window (one left higher up is its own to move)
        if at is None or at <= above or any(r > mine and k.startswith(THREAD) for k, r in zip(others[above + 1:at], rest[above + 1:at])):
            low = max((j for j, r in enumerate(rest) if r <= mine), default=-1)
            to = next((j for j in range(low + 1, len(others)) if others[j].startswith(THREAD) and rest[j] > mine), len(others))
            return join(me, keep, others, to)
    spare = next((i for i in ours if i != keep and not items[i]), None)
    return call('delete_sidebar_section', sectionId=spare) if spare else None


def empties(sections, made, used, now, keep=()):
    return [(i, n) for i, n, keys in sections if i in made and now - made[i]['at'] > YOUNG and not keys and n not in used and n not in keep]


def say(c):
    return f'次の 1 つをそのまま呼び、 同じ command でもう一度聞く:\n{json.dumps(c, ensure_ascii=False)}'


LIST = call('list_threads', mode='recent', limit=50)


def wait_for_view(views, me, final):
    """True when a window bound for a folded section stays out for now: the app would unfold the section for it."""
    if views is None:
        return not final
    return me in views.values()


def selftest(verbose=False):
    """verbose = one [PASS] / [FAIL] line a check (what check-foil-teeth.py reads: codex-window-section.mutants.json)."""
    import contextlib
    import io
    import tempfile
    bad = []

    def check(got, want, what):
        if got != want:
            bad.append(f'{what}: {got!r}, wanted {want!r}')
        if verbose:
            print(('[PASS] ' if got == want else '[FAIL] ') + what, file=sys.__stdout__)

    names = {'a': '例の案件の検収所 [opus]', 'b': '例の案件の書記所 [opus]', 'c': '表の直し [sol]', 'd': '例の案件の対話所 [fable]', 'e': '例の案件の指揮所 [opus]',
             'f': '式の検算 [sol]'}

    def read(name):
        m = re.fullmatch('(.+)の(' + '|'.join(ORDER) + r')(?: \[\w+\])?', name)
        return m.groups() if m else ('', '')

    maker = window_names.part()
    if maker:
        check([read(n) for n in names.values()], [maker.case_and_desk(n) for n in names.values()], 'the stand-in reads these names as the maker does')
    else:   # a checkout of this repository alone (CI): the stand-in reads the names, so that every check still runs
        window_names.part = lambda path=None: types.SimpleNamespace(case_and_desk=read)

    class App:
        """The app's side, and the windows' own records of the calls they made. The ids of the app's tools and of this
        machine's record differ, as in the app."""
        def __init__(self):
            count[0] += 1
            self.dir = os.path.join(td, str(count[0]))
            os.makedirs(self.dir)
            self.db, self.led = os.path.join(self.dir, 'state_5.sqlite'), os.path.join(self.dir, 'codex-sections.json')
            self.sections, self.n, self.t = [], 0, time.time() - 3000
            db = sqlite3.connect(self.db)
            db.execute('create table thread_sections (id text primary key, name text not null)')
            db.execute('create table threads (id text, name text, rollout_path text, thread_section_id text, archived integer)')
            for i, n in names.items():
                open(os.path.join(self.dir, i + '.jsonl'), 'w').close()
                db.execute('insert into threads values (?, ?, ?, null, 0)', (i, n, os.path.join(self.dir, i + '.jsonl')))
            db.commit()
            db.close()

        def tick(self):
            self.t += 1
            return self.t

        def make(self, name):
            self.n += 1
            self.sections.append([f's{self.n}', name, []])
            return f's{self.n}'

        def sync(self):
            db = sqlite3.connect(self.db)
            db.execute('delete from thread_sections')
            db.execute('update threads set thread_section_id = null')
            for i, n, keys in self.sections:
                db.execute('insert into thread_sections values (?, ?)', ('host-' + i, n))
                for k in keys:
                    db.execute('update threads set thread_section_id = ? where id = ?', ('host-' + i, k[len(THREAD):]))
            db.commit()
            db.close()

        def do(self, me, c, lost=False, fails=False):
            a, t, answer = c['args'], c['tool'][len(TOOL):], {}
            if t == 'create_sidebar_section' and not fails:
                answer = {'sectionId': self.make(a['name']), 'name': a['name'], 'itemKeys': []}
            elif t == 'delete_sidebar_section':
                self.sections = [s for s in self.sections if s[0] != a['sectionId']]
                answer = {'sectionId': a['sectionId'], 'deleted': True}
            elif t == 'move_thread_to_sidebar_section':
                self.shut(a['threadId'])
                keys = next(s[2] for s in self.sections if s[0] == a['sectionId'])
                at = keys.index(THREAD + a['beforeThreadId']) if a.get('beforeThreadId') else 0   # no place named = the top (measured)
                keys.insert(at, THREAD + a['threadId'])
            elif t == 'list_threads':
                answer = {'sections': [{'sectionId': 'pinned', 'name': 'Pinned', 'itemKeys': []}] + [{'sectionId': i, 'name': n, 'itemKeys': list(k)} for i, n, k in self.sections]}
            self.sync()
            if not lost:
                at = self.tick() * 1000
                item = {'type': 'McpToolCall', 'server': 'codex_app', 'tool': t, 'arguments': a, 'status': 'failed' if fails else 'completed',
                        'result': {'content': [{'type': 'text', 'text': 'no' if fails else json.dumps(answer)}], 'isError': fails}}
                with open(os.path.join(self.dir, me + '.jsonl'), 'a') as f:
                    f.write(json.dumps({'type': 'event_msg', 'payload': {'type': 'item_completed', 'item': item, 'started_at_ms': at, 'completed_at_ms': at}}) + '\n')

        def shut(self, t):
            for s in self.sections:
                s[2][:] = [k for k in s[2] if k != THREAD + t]
            self.sync()

        def ask(self, me, *more, section='例の案件'):
            """The command as the window runs it; the list it asks for first is called here."""
            for _ in range(3):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = main(['plan', '--section', section, '--thread', me, *more], self.db, self.led, self.tick())
                c = json.loads(out.getvalue().strip().splitlines()[-1]) if rc == 3 else None
                if not c or not c['tool'].endswith('list_threads'):
                    return c if rc == 3 else rc
                self.do(me, c)
            return 'asks for the list again and again'

        def settle(self, order, *more):
            for me in order:
                for _ in range(6):
                    c = self.ask(me, *more)
                    if not isinstance(c, dict):
                        break
                    self.do(me, c)
                if c != 0:
                    bad.append(f'{me} ended at {c!r}')

        def made(self):
            return sorted(json.load(open(self.led))['made']) if os.path.exists(self.led) and os.path.getsize(self.led) else []

        def archive(self, *ids):
            """Closing windows: the app still lists them in their section until something in that section moves (measured)."""
            db = sqlite3.connect(self.db)
            db.executemany('update threads set archived = 1 where id = ?', [(i,) for i in ids])
            db.commit()
            db.close()

        def empties(self, me, *more, later=YOUNG):
            self.t += later
            self.do(me, LIST)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = main(['empty', '--thread', me, *more], self.db, self.led, self.tick())
            return [json.loads(x)['args']['sectionId'] for x in out.getvalue().splitlines() if x.startswith('{')] if rc == 3 else rc

        def shown(self, i=0):
            return ''.join(k.rsplit(':', 1)[-1] for k in self.sections[i][2])

    with tempfile.TemporaryDirectory() as td:
        count = [0]
        # the set and its workers
        app = App()
        app.settle('abcdef')
        check([n for _, n, _ in app.sections], ['例の案件'], 'the four desks and two workers share one section')
        check(app.shown(), 'edbacf', 'the desks in order, the workers after them in the order they came')
        check(app.made(), ['s1'], 'ours, by the id the app answered (not the id of this machine\'s record)')
        for t in 'abde':
            app.shut(t)
        check(app.empties('c'), 0, 'a worker that stays keeps the section')
        for t in 'cf':
            app.shut(t)
        young = App()
        young.settle('e')
        young.shut('e')
        check((young.empties('e', later=0), young.empties('e')), (0, ['s1']), 'a section made a moment ago may be waiting for its window')
        check(app.empties('c', '--keep', '例の案件'), 0, 'a kept name stays though empty')
        check(app.empties('c'), ['s1'], 'all closed: our section can go')
        db = sqlite3.connect(app.db)
        db.execute("update threads set thread_section_id = 'host-s1' where id = 'f'")
        db.commit()
        db.close()
        with contextlib.redirect_stdout(io.StringIO()):
            check(main(['empty', '--thread', 'c'], app.db, app.led, app.t), 0, 'a window in this machine\'s record keeps it')
        app.sections[0][2].append('codex:project:local-1')
        check(app.empties('c'), 0, 'a project the owner put in keeps it')
        # the owner makes one of the same name while our "create" fails, and while its answer is lost
        for how in ({'fails': True}, {'lost': True, 'fails': True}):
            app = App()
            app.do('e', app.ask('e'), **how)
            app.make('例の案件')
            app.settle('ea')
            check((len(app.sections), app.shown(), app.made()), (1, 'ea', []), f'made by the owner while ours {how}: used, not ours')
            for t in 'ea':
                app.shut(t)
            check(app.empties('e'), 0, f'made by the owner while ours {how}: never deleted')
        # our "create" worked but its answer is lost: not ours either (an empty heading may stay)
        app = App()
        app.do('e', app.ask('e'), lost=True)
        app.settle('e')
        check((len(app.sections), app.made()), (1, []), 'no answer, no claim')
        app.do('e', call('create_sidebar_section', name='例の案件'))
        app.ask('e')
        check(app.made(), [], 'an unanswered question is not answered by a later create')
        # ours worked, and the owner makes one of the same name at that moment
        app = App()
        c = app.ask('e')
        app.make('例の案件')
        app.do('e', c)
        app.settle('eb')
        check((app.made(), app.shown(0), app.shown(1)), (['s2'], '', 'eb'), 'both exist: the one the app answered with is ours and used')
        # a create this tool did not ask for
        app = App()
        app.do('e', call('create_sidebar_section', name='例の案件'))
        app.settle('e')
        check(app.made(), [], 'a section the owner had this window make is not ours')
        app.sections.clear()
        app.do('e', LIST)
        app.do('e', app.ask('e'), fails=True)
        app.ask('e')
        check(app.made(), [], 'nor is it the answer to a later question')
        # made by hand before
        app = App()
        app.make('例の案件')
        app.sections[0][2][:] = [THREAD + 'c', THREAD + 'a']
        app.sync()
        app.settle('ea')
        check((len(app.sections), app.shown(), app.made()), (1, 'cae', []), 'made by hand: joined at the end, order untouched')
        # the app puts a window it is not told where to put at the top (measured): the end takes two moves
        app = App()
        app.settle('edba')
        check((len(app.sections), app.shown()), (1, 'edba'), 'desks that come in their usual order')
        app = App()
        c1, c2 = app.ask('e'), app.ask('a')
        app.do('e', c1)
        app.do('a', c2)
        app.settle('eaea')
        check((len(app.sections), app.shown()), (1, 'ea'), 'two desks at once: one section, in order')
        app.sections[0][2].insert(0, THREAD + 'c')
        app.sync()
        app.settle('c')
        check(app.shown(), 'eac', 'a worker left at the top goes below the desks')
        app = App()
        app.settle('e')
        app.sections[0][2].insert(0, THREAD + 'c')
        app.sync()
        was = len(bad)
        app.settle('a')
        check((app.shown(), len(bad) - was), ('cea', 0), 'a desk does not chase a worker left above it (only that worker can move it)')
        app.settle('c')
        check(app.shown(), 'eac', 'that worker then goes below the desks')
        app = App()
        app.settle('ec')
        app.archive('e', 'c')
        check(app.empties('f'), ['s1'], 'closed windows the app still lists do not keep the section')
        c = app.ask('f')
        check((c['tool'][len(TOOL):], 'beforeThreadId' in c['args']), ('move_thread_to_sidebar_section', False), 'a window does not go before a closed one')
        # two windows create at the same moment
        app = App()
        c1, c2 = app.ask('a'), app.ask('b')
        app.do('a', c1)
        app.do('b', c2)
        app.settle('abab')
        check((len(app.sections), sorted(app.shown())), (1, ['a', 'b']), 'two of ours become one')
        # a ledger that cannot be read
        app = App()
        with open(app.led, 'w') as f:
            f.write('{broken')
        app.settle('ea')
        check((len(app.sections), open(app.led).read()), (1, '{broken'), 'a broken ledger: the windows still settle, the file is left')
        # a case without a section; a window without a name yet; a list that is too old
        app = App()
        check((app.ask('c', '--if-exists'), app.sections), (0, []), 'a worker of a case without a section stays out')
        app.settle('c')
        names_a = app.ask('a', '--desk', '指揮所')
        check(names_a['args'].get('beforeThreadId'), 'c', 'a desk goes above the workers')
        calls = app_calls(os.path.join(app.dir, 'c.jsonl'))
        check((sections_now(calls, app.t) is None, sections_now(calls, app.t + LIST_TTL + 9)), (False, None), 'an old list is asked for again')
        app.do('c', call('move_thread_to_sidebar_section', threadId='c', sectionId='s1', hostId='local'))
        check(sections_now(app_calls(os.path.join(app.dir, 'c.jsonl')), app.t), None, 'a list from before the last change is not used')
        # what the app saved, read from outside
        app = App()

        def view():
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = main(['show'], app.db)
            return rc, out.getvalue().splitlines()

        check(view()[0], 2, 'show: nothing saved by the app is not "no section"')
        db = sqlite3.connect(os.path.join(app.dir, '.codex-global-state.sqlite'))
        db.execute('create table settings (scope text, key text, value text)')
        db.execute("insert into settings values ('x', 'sidebar-custom-sections-v3', ?)", (json.dumps({'account': {
            'collapsedSectionIds': ['s2'], 'sections': [{'id': 's1', 'name': '例の案件', 'itemKeys': [THREAD + 'e', 'codex:project:local-1']},
                                                        {'id': 's2', 'name': '雑務', 'itemKeys': [THREAD + 'c']}]}}),))
        db.commit()
        db.close()
        app.archive('c')
        check(view(), (0, ['「例の案件」 s1 開き 2 件', '    e 例の案件の指揮所 [opus]', '    codex:project:local-1', '「雑務」 s2 畳み 1 件',
                           '    c 表の直し [sol] (閉じた窓)']), 'show: names, folds and contents as the app saved them')
        # where a window goes, from the board's settings
        board, sec = os.path.join(td, 'board'), {'hosts': ['Fixture-Mac'], 'folded': {'name': '雑務', 'projects': ['tools', 'office']}}
        os.makedirs(board)
        cases = {'paper': '例の案件'}
        where = [('例の案件の対話所 [fable]', 'paper'), ('表の直し [sol]', 'paper'), ('表の直し [sol]', 'tools'), ('雑務の検収所 [opus]', 'tools'),
                 ('雑務の指揮所 [opus]', 'tools'), ('表の直し [sol]', 'other'), ('', '')]
        check([destination(t, p, sec, cases) for t, p in where],
              [('例の案件', '対話所', False, False), ('例の案件', '', True, False), ('雑務', '', False, True), ('雑務', '検収所', False, True), None, None, None],
              'where each window goes')
        if maker:   # a case the board joins to its desks without の: by the same tables, in its section and in the desks' order
            put_in = {'case_names': {'any': 'なんでも例'}, 'case_joints': {'any': ''}}
            with open(os.path.join(board, 'board.json'), 'w', encoding='utf-8') as fh:
                json.dump({'codex_sections': sec, **put_in}, fh)
            _, shown = settings(board)
            check((destination('なんでも例書記所 [sol]', 'any', sec, shown), rank('なんでも例書記所 [sol]'), rank('例の案件の書記所 [sol]')),
                  (('なんでも例', '書記所', False, False), ORDER.index('書記所'), ORDER.index('書記所')), 'a case joined without の')
            os.remove(os.path.join(board, 'board.json'))
            settings(board)
            check(rank('なんでも例書記所 [sol]'), len(ORDER), 'without the table the same name is a work window')

        def place(app, me, project, *more):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = main(['place', '--board', board, '--project', project, '--thread', me, *more], app.db, app.led, app.tick())
            return rc, out.getvalue().strip().splitlines()[-1]

        def put(name, value):
            with open(os.path.join(board, name), 'w') as f:
                f.write(value if isinstance(value, str) else json.dumps(value))

        kept = {k: os.environ.get(k) for k in ('CODEX_PLACEMENT_HOST', 'CODEX_APP_LOGS')}
        os.environ.update(CODEX_PLACEMENT_HOST='fixture-mac.local', CODEX_APP_LOGS=os.path.join(td, 'no-logs'))
        try:
            app = App()
            put('board.json', {'audience': 'owner', 'case_names': cases})
            check(place(app, 'c', 'tools'), (0, 'よい = この機械では区画を使わない'), 'a board without the setting')
            put('board.options.json', {'codex_sections': sec})
            check(place(app, 'c', 'other'), (0, 'よい = この窓は区画に入れない'), 'a case without a name')
            app.do('c', LIST)
            rc, c = place(app, 'c', 'tools')
            check((rc, json.loads(c)), (3, call('create_sidebar_section', name='雑務')), 'the folded section is made when it is missing')
            app.do('c', json.loads(c))
            app.do('c', LIST)
            check((place(app, 'c', 'tools')[0], place(app, 'c', 'tools', '--final')[0]), (4, 3), 'what is shown is unknown: later, and at the end it goes in')
            check(place(app, 'c', 'paper')[0], 0, 'a worker of a case whose section is not there')
            app.do('c', json.loads(place(app, 'c', 'tools', '--final')[1]))
            app.do('e', app.ask('e'))
            app.ask('e')   # a case's section, made, known as ours, and left empty
            app.t += YOUNG
            app.do('c', LIST)
            rc, c = place(app, 'c', 'tools')
            check((rc, c[:1] and json.loads(c)), (3, call('delete_sidebar_section', sectionId=app.sections[1][0])), 'a window in its place clears a section a closed set left')
            app.do('c', json.loads(c))
            app.shut('c')
            app.settle('d')
            app.t += YOUNG
            app.do('d', LIST)
            check((place(app, 'd', 'paper')[0], [n for _, n, _ in app.sections]), (0, ['雑務', '例の案件']), 'the folded section stays though empty')
            for w in 'cf':
                app.do(w, LIST)
                rc, c = place(app, w, 'tools', '--final')
                check((rc, 'beforeThreadId' in json.loads(c)['args']), (3, False), f'{w}: a folded section is only joined')
                app.do(w, json.loads(c))
            app.do('c', LIST)
            check((place(app, 'c', 'tools', '--final')[0], app.shown(0)), (0, 'fc'), 'nothing moves another window in a folded section')
            # both sections empty, and no --keep: the folded one stays by its name in the settings this machine read
            for w in 'cdf':
                app.shut(w)
            check(app.empties('c'), [i for i, n, _ in app.sections if n == '例の案件'], 'empty without --keep: the folded section stays, a case\'s goes')
            with open(app.led, encoding='utf-8') as fh:
                check(list(json.load(fh)['folded'].values()), ['雑務'], 'the folded name is kept beside the sections this tool made')
            os.environ['CODEX_PLACEMENT_HOST'] = 'another'
            check(place(app, 'c', 'tools'), (0, 'よい = この機械では区画を使わない'), 'a machine the setting does not name')
            put('board.options.json', '{')
            check(place(app, 'c', 'tools')[0], 2, 'settings that cannot be read')
        finally:
            for k, v in kept.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        # what the app shows
        check([wait_for_view(v, 'a', f) for v, f in ((None, False), (None, True), ({'1': 'a'}, True), ({'1': 'b'}, False), ({'1': 'b', '3': 'a'}, False))],
              [True, False, True, False, True], 'a folded section: shown or unknown waits, at the end only shown waits')
        day = os.path.join(td, 'logs', '2026', '01', '02')
        os.makedirs(day)
        check(shown_in_app(os.path.join(td, 'logs')), None, 'no log: unknown')
        with open(os.path.join(day, 'codex-desktop-x-1-t0-i1-000000-0.log'), 'w') as f:
            f.write('2026-01-02T00:00:00.000Z info [h] ownerRoutePath=/local/T1?hostId=local windowId=1\n'
                    '2026-01-02T00:00:01.000Z info [h] ownerRoutePath=/local/T2?hostId=local windowId=1\n2026-01-02T00:00:02.000Z info [h] ownerRoutePath=/ windowId=3\n')
        check(shown_in_app(os.path.join(td, 'logs')), {'1': 'T2', '3': ''}, 'the last view of each window')
        with contextlib.redirect_stdout(io.StringIO()):
            check(main(['plan', '--section', 'x', '--thread', 'q'], os.path.join(td, 'none.sqlite'), app.led), 2, 'no record on this machine')
            check(main(['plan', '--section', 'x', '--thread', 'q'], app.db, app.led), 2, 'a window this machine does not know')
    print('\n'.join('FAIL ' + b for b in bad) or 'codex-window-section selftest: ok' + ('' if maker else ' (names read by a stand-in: their maker is not on this machine)'))
    return 1 if bad else 0


def main(argv=None, db=None, ledger=None, now=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--verbose', action='store_true', help='with --selftest: one line a check')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('plan')
    p.add_argument('--section', required=True)
    p.add_argument('--desk', default='', choices=('', *ORDER))
    p.add_argument('--if-exists', action='store_true')
    p.add_argument('--folded', action='store_true')
    p.add_argument('--final', action='store_true')
    q = sub.add_parser('place')
    q.add_argument('--board', required=True)
    q.add_argument('--project', default='')
    q.add_argument('--final', action='store_true')
    e = sub.add_parser('empty')
    e.add_argument('--keep', action='append', default=[])
    sub.add_parser('show')
    for x in (p, q, e):
        x.add_argument('--thread', default=os.environ.get('CODEX_THREAD_ID', ''))
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest(a.verbose)
    if not a.cmd:
        ap.error('say place, plan, empty or show')
    if a.cmd == 'show':
        return show(db or state_db())
    now = now or time.time()
    try:
        record, names, used, closed = local(a.thread, db)
        calls = app_calls(record) if record else None
    except (sqlite3.Error, OSError) as err:
        print(f'この機械の窓の記録が読めない ({err}) = 区画は変えずに仕事に進む')
        return 2
    if calls is None:
        print('この窓の id か記録が分からない ($CODEX_THREAD_ID) = 区画は変えずに仕事に進む')
        return 2
    if a.cmd == 'place':
        try:
            sec, cases = settings(a.board)
        except (OSError, ValueError) as err:
            print(f'掲示板の設定が読めない ({err}) = 区画は変えずに仕事に進む')
            return 2
        to = destination(names.get(a.thread, ''), a.project, sec, cases) if sec else None
        if not to:
            print('よい = この窓は区画に入れない' if sec else 'よい = この機械では区画を使わない')
            return 0
        a.section, a.desk, a.if_exists, a.folded = to
        kept = (os.path.realpath(os.path.expanduser(a.board)), (sec.get('folded') or {}).get('name'))
    else:
        kept = ('', a.section) if a.cmd == 'plan' and a.folded else None
    with Ledger(ledger or ledger_path()) as led:
        led.settle(a.thread, calls, now)
        if kept:
            led.folded(*kept)
        nxt = None if a.cmd == 'empty' else second_move(calls, a.thread, names, a.desk, led.made())
        if nxt:   # it moves another window: say why, so the window does not stop at it
            print('この窓を区画の末尾に置く 2 手目 = 直前の窓をこの窓の前に戻す (区画の中の表示の順だけが変わる)。 ' + say(nxt))
            return 3
        sections = sections_now(calls, now, led.open_question(a.thread))
        if sections is None:
            print(say(LIST))
            return 3
        # the app keeps a closed window in its section's list until something in that section moves (measured): not a content
        sections = [(i, n, [k for k in keys if not (k.startswith(THREAD) and k[len(THREAD):] in closed)]) for i, n, keys in sections]
        led.give_up(a.thread)
        if a.cmd == 'empty':
            rows = empties(sections, led.made(), used, now, {*a.keep, *led.folded()})
            print('\n'.join(f'「{n}」 は道具が作った空の区画。 ' + say(call('delete_sidebar_section', sectionId=i)) for i, n in rows) or '消せる空の区画は無い')
            return 3 if rows else 0
        nxt = plan(sections, names, a.section, a.thread, a.desk, led.made(), a.if_exists, order=not a.folded)
        spare = empties(sections, led.made(), used, now, [(sec.get('folded') or {}).get('name')]) if nxt is None and a.cmd == 'place' else ()
        if spare:
            print(f'この窓の場所は正しい。 ほかに、 道具が作った区画「{spare[0][1]}」 が空で残っている。 ' + say(call('delete_sidebar_section', sectionId=spare[0][0])))
            return 3
        if nxt is None:
            here = any(n == a.section and THREAD + a.thread in keys for _, n, keys in sections)
            print(f'よい = この窓は「{a.section}」 の区画に入っている' if here else f'よい = 「{a.section}」 の区画は無いので、 入れない')
            return 0
        if a.folded and nxt['tool'].endswith('move_thread_to_sidebar_section') and wait_for_view(shown_in_app(), a.thread, a.final):
            print('見送る = この窓は表示中 (入れると畳みが開く)' if a.final else
                  'あとで = この窓は表示中か、 表示中か分からない。 仕事に進み、 提出の前に同じ command に --final を付けてもう一度聞く')
            return 4
        if nxt['tool'].endswith('create_sidebar_section'):
            led.ask(a.section, a.thread, now)
        print(say(nxt))
        return 3


if __name__ == '__main__':
    sys.exit(main())
