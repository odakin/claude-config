"""codex-thread-close.py が、 終わった Codex の窓を 1 回の締めで閉じられるかの試験: 窓の残りでないもの (名が出ただけの依頼・別の窓の差分・親の締めの頼みの直後の時計) を残す理由に数えず、 本物の残りは今までどおり残す。 合成の記録と一時の git だけ。"""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import os
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_codex_close_settlement import DESK, G, NEXT, OLD, PARENT, assignment, claim, handoff

NS = G['board_links'].__globals__
T0 = 1_900_000_000.0
WRAP = G['WRAP_TEXT']


def turn(text=None, start=0.0, end=None, kind='userMessage', **kw):
    items = [] if text is None else [{'type': kind, 'content': [{'type': 'text', 'text': text}]}]
    return dict({'id': None, 'startedAt': T0 + start, 'completedAt': None if end is None else T0 + end,
                 'status': 'completed', 'items': items + [{'type': 'agentMessage', 'text': '終えた。'}]}, **kw)


class SameSecond(unittest.TestCase):
    def test_the_request_is_read_before_what_was_written_in_its_second(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / 'events/work/case'
            d.mkdir(parents=True)
            req, hand = assignment('20260101T000000Z-a-6', PARENT, 'role-w', 0), handoff('20260101T000000Z-a-0', '20260101T000000Z-a-6', PARENT, DESK, 'reviewer', 0)
            hand['created_at'] = req['created_at']
            for e in (hand, req):
                (d / (e['event_id'] + '.json')).write_text(json.dumps(e))
            got = G['board_threads']([Path(tmp)])[0]['events']
        self.assertEqual([e['kind'] for e in got], ['request', 'handover'])


def unclaimed_reading(events, now):
    """The board engine's reading of the fields board_links uses, for a request with no claim yet (the engine is not
    next to this repo in CI: without a reader these tests would skip, and their broken versions survive = measured)."""
    req = next((e for e in events if e.get('kind') == 'request'), None)
    claims = [e for e in events if e.get('kind') == 'claim']
    return {'errors': [], 'request': req, 'assigned_to': (req or {}).get('assignee'), 'reviewer': (req or {}).get('actor'),
            'waiting_on': None if claims else (req or {}).get('assignee'), 'claim': claims[-1] if claims else None,
            'status': 'working' if claims else 'requested'}


class NamedBeforeAnyoneTakesIt(unittest.TestCase):
    """A request nobody has claimed yet that only names the thread in its text. Read with the board engine when it is
    next to this repo, else with unclaimed_reading: the tests never skip."""

    def setUp(self):
        reader = G['board_reducer']() or unclaimed_reading
        p = patch.dict(NS, {'board_reducer': lambda: reader})
        p.start()
        self.addCleanup(p.stop)

    def row(self, worker, *more, complete=True):
        case = assignment('A', PARENT, worker, 5)
        case['summary'] = 'look at why ' + OLD + ' was not closed'
        here = [{'root': Path('/board'), 'dir': Path('/board/work/a'), 'events': [case], 'complete': complete},
                *({'root': Path('/board'), 'dir': Path(f'/board/work/m{n}'), 'events': ev} for n, ev in enumerate(more))]
        with patch.dict(NS, {'local_board_deliveries': lambda *a: []}):
            return next(r for r in G['board_links'](OLD, here, True)['requests'] if r['request'] == 'A')

    def test_it_does_not_keep_the_thread(self):
        self.assertTrue(self.row('role-other-work').get('mention_only'))

    def test_a_role_the_thread_has_worked_under_keeps_it(self):
        before = [assignment('B', PARENT, 'role-mine', 0), claim('BC', 'B', 'role-mine', 1, label=OLD)]
        self.assertFalse(self.row('role-mine', before).get('mention_only'), 'the next request to its own role')

    def test_an_unreadable_board_keeps_it(self):
        self.assertFalse(self.row('role-other-work', complete=False).get('mention_only'))


class Clock(unittest.TestCase):
    """Ten minutes after the person may have spoken; the wrap a parent asked for is not the person speaking."""

    def reasons(self, turns, delegated=None, now=0.0):
        with patch.dict(NS, {'now_ts': lambda: T0 + now, 'dir_kind': lambda c: 'work', 'grace_min': lambda: 10.0}):
            links = {'requests': [{'project': 'p', 'thread': 't', 'request': 'r', 'how': ['actor'], 'status': 'accepted'}], 'next': []}
            res = G['judge'](OLD, {'turns': turns, 'cwd': '/w'}, None, links, app_wrap_turns=delegated or {})
        return [r for r in res['reasons'] if r.startswith('本人と話している途中')]

    talk = staticmethod(lambda end: [turn('依頼', 0, 60), turn('続き', end - 60, end)])

    def test_a_wrap_the_parent_asked_for_does_not_restart_it(self):
        for text in (WRAP, WRAP.replace(' 整え', '整え'), WRAP + '\n締めの再試行照合ID ' + 'a' * 32):
            self.assertEqual(self.reasons([*self.talk(1000), turn(text, 3000, 3600)], now=3660), [], text[-20:])

    def test_the_persons_own_turn_still_does(self):
        self.assertTrue(self.reasons(self.talk(3600), now=3660))
        self.assertTrue(self.reasons([*self.talk(1000), turn('/wrap', 3000, 3600)], now=3660), 'a typed /wrap may be theirs')
        self.assertTrue(self.reasons([*self.talk(1000), turn('「' + WRAP + '」 とは', 3000, 3600)], now=3660), 'a quotation')

    def test_the_talk_before_the_wrap_is_still_waited_out(self):
        got = self.reasons([*self.talk(3000), turn(WRAP, 3100, 3500)], now=3540)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.reasons([*self.talk(3000), turn(WRAP, 3100, 3500)], now=3601), [])

    def test_an_app_delivery_counts_only_with_its_sender_verified(self):
        turns = [*self.talk(1000), turn(None, 3000, 3600)]
        self.assertEqual(self.reasons(turns, {2: {'$wrap'}}, now=3660), [])
        self.assertTrue(self.reasons(turns, {}, now=3660))


class OwnLines(unittest.TestCase):
    """A file the thread wrote is held for the lines the thread wrote, not for what others left in it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name).resolve()
        self.repo, self.touch = base / 'repo', base / 'touch'
        self.touch.mkdir()
        for p in (patch.dict('os.environ', {'CODEX_SESSION_TOUCH_STATE_DIR': str(self.touch), 'STALE_WORKTREE_LEDGER': str(base / 'led.json'),
                                            'GIT_CONFIG_GLOBAL': '/dev/null'}),):
            p.start()
            self.addCleanup(p.stop)
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(self.repo)], check=True)
        for k, v in (('user.name', 't'), ('user.email', 't@example.invalid')):
            self.git('config', k, v)
        self.f = self.repo / 'doc.md'
        self.f.write_text('first\nours, committed\nlast\n')
        self.git('add', '-A')
        self.git('commit', '-qm', 'x')

    def git(self, *a):
        subprocess.run(['git', '-C', str(self.repo), *a], check=True, capture_output=True)

    def found(self, diff='@@ -1,2 +1,3 @@\n first\n+ours, committed\n-old words\n', kind='update', windows=(), status='completed',
              commands=(), **change):
        c = dict({'path': str(self.f), 'kind': {'type': kind, 'move_path': None}, 'diff': diff}, **change)
        th = {'turns': [{'items': [{'type': 'fileChange', 'status': status, 'changes': str([c])},
                                   *({'type': 'commandExecution', 'command': x} for x in commands)]}]}
        self.notes = []
        return G['git_findings'](str(self.repo), [c['path']], windows, thread=th, tid=OLD, notes=self.notes)

    def test_only_another_windows_lines_are_a_note(self):
        self.f.write_text('first\nours, committed\nlast\nsomebody else\n')
        self.assertEqual(self.found(), [])
        self.assertTrue(any('別の窓の変更' in n for n in self.notes))

    def test_a_shell_may_have_written_there_during_its_turn(self):
        self.f.write_text('first\nours, committed\nlast\nwho wrote this?\n')
        now = time.time()
        during = [(now - 60, now + 60)]
        self.assertTrue(self.found(windows=during), 'the record of changes does not show what a shell wrote')
        self.foreign(time.time() + 1, names=('doc.md',))
        self.assertEqual(self.found(windows=during), [])
        self.assertEqual(self.found(windows=[(now - 600, now - 300)]), [], 'changed outside its turns')

    def test_a_shell_that_may_have_written_keeps_the_file(self):
        """The desk's case: the thread also changed the file from a shell (no line in the record), committed only the
        patch, and another window wrote the file after that (its time is the other window's)."""
        self.f.write_text('first\nours, committed\nlast\nfrom a shell, not committed\nsomebody else\n')
        reads = lambda command, root: command.startswith(('cat ', 'git status'))
        with patch.dict(NS, {'reading_command': lambda: reads}):
            self.assertTrue(self.found(commands=["/bin/zsh -lc 'python3 tool.py'"]))
            self.assertTrue(self.found(commands=['python3 tool.py']), 'a command not in the shell form')
            self.assertTrue(self.found(commands=["/bin/zsh -lc 'cat x"]), 'a command that cannot be read')
            self.assertEqual(self.found(commands=["/bin/zsh -lc 'cat doc.md'", "/bin/bash -c 'git status'"]), [])
        with patch.dict(NS, {'reading_command': lambda: None}):
            self.assertTrue(self.found(commands=["/bin/zsh -lc 'cat doc.md'"]), 'no test of reading: every command may write')
            self.assertEqual(self.found(), [], 'no command at all')

    def test_a_line_of_its_own_holds(self):
        self.f.write_text('first\nours, committed\nlast\nsomebody else\nours, not committed\n')
        self.assertTrue(self.found('@@ -1 +1,2 @@\n first\n+ours, not committed\n'))
        self.f.write_text('first\nlast\n')
        self.assertTrue(self.found('@@ -1,2 +1 @@\n first\n-ours, committed\n'), 'a line it took out')

    def test_a_line_it_wrote_and_then_took_back_is_not_its_own(self):
        self.f.write_text('first\nours, committed\nlast\ndraft\n')
        self.assertEqual(self.found('@@ -1 +1,2 @@\n first\n+draft\n@@ -1,2 +1 @@\n first\n-draft\n'), [])

    def test_what_cannot_be_read_line_by_line_holds(self):
        self.f.write_text('first\nours, committed\nlast\nsomebody else\n')
        for kw in ({'diff': None}, {'kind': 'delete'}, {'kind': {'type': 'update', 'move_path': '/x'}}):
            c = dict({'diff': '@@ -1 +1 @@\n+x\n', 'kind': 'update'}, **kw)
            if isinstance(c['kind'], dict):
                th = {'turns': [{'items': [{'type': 'fileChange', 'changes': [{'path': str(self.f), **c}]}]}]}
                got = G['git_findings'](str(self.repo), [str(self.f)], (), thread=th, tid=OLD, notes=[])
            else:
                got = self.found(**c)
            self.assertTrue(got, kw)
        self.f.chmod(0o755)
        self.assertTrue(self.found(), 'a change of mode')
        self.f.unlink()
        self.assertTrue(self.found(), 'deleted now')

    def test_a_new_or_binary_file_holds(self):
        self.f = self.repo / 'new.md'
        self.f.write_text('anything\n')
        self.assertTrue(self.found('anything\n', kind='add'))
        self.f = self.repo / 'b.bin'
        self.f.write_bytes(b'\0\1')
        self.git('add', 'b.bin')
        self.git('commit', '-qm', 'b')
        self.f.write_bytes(b'\0\2')
        self.assertTrue(self.found())

    def test_a_failed_change_wrote_nothing(self):
        self.f.write_text('first\nours, committed\nlast\nnever landed here\n')
        self.assertTrue(self.found('@@ -1 +1,2 @@\n+never landed here\n', status='completed'))
        th = {'turns': [{'items': [{'type': 'fileChange', 'status': 'failed', 'changes': [
            {'path': str(self.f), 'kind': {'type': 'update'}, 'diff': '@@ -1 +1 @@\n+x\n'}]}]}]}
        self.assertEqual(G['own_writes'](th), {})

    def foreign(self, at, names=('seen.md',)):
        p = self.touch / (hashlib.sha256(OLD.encode()).hexdigest() + '.foreign')
        p.write_text('2033-01-01 not counted: repo 1\n' + json.dumps({'at': at, 'paths': {str(self.repo): list(names)}}) + '\n')

    def timed(self):
        self.notes = []
        now = time.time()
        return G['git_findings'](str(self.repo), [], [(now - 60, now + 60)], thread={}, tid=OLD, notes=self.notes)

    def test_the_end_check_has_already_said_it_is_not_this_threads(self):
        (self.repo / 'seen.md').write_text('x\n')
        self.assertTrue(self.timed(), 'no record: kept')
        self.foreign(time.time() + 1)
        self.assertEqual(self.timed(), [])
        self.assertTrue(any('道具の時間に書かれていない' in n for n in self.notes))

    def test_the_record_does_not_cover_a_shell_that_may_have_written(self):
        (self.repo / 'seen.md').write_text('x\n')
        self.foreign(time.time() + 1)
        now = time.time()
        th = {'turns': [{'items': [{'type': 'commandExecution', 'command': "/bin/zsh -lc 'python3 tool.py'"}]}]}
        with patch.dict(NS, {'reading_command': lambda: (lambda c, r: False)}):
            self.assertTrue(G['git_findings'](str(self.repo), [], [(now - 60, now + 60)], thread=th, tid=OLD, notes=[]))

    def test_a_record_that_does_not_cover_the_file_holds(self):
        (self.repo / 'seen.md').write_text('x\n')
        self.foreign(time.time() - 30)
        self.assertTrue(self.timed(), 'written after the check')
        self.foreign(time.time() + 1, names=('other.md',))
        self.assertTrue(self.timed(), 'another file')
        (self.touch / (hashlib.sha256(OLD.encode()).hexdigest() + '.foreign')).write_text('2033-01-01 not counted: repo 1\n')
        self.assertTrue(self.timed(), 'the older form without names')


class Asking(unittest.TestCase):
    """One command for every finished window, and a request typed by hand still has a line in the list."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / 'ledger.jsonl'
        self.only = {OLD: True, NEXT: False, DESK: True}
        self.threads = {OLD: [turn('依頼', 0, 60), turn(WRAP, 100, 200)]}
        self.sent = []
        rows = lambda ids=None, **k: [{'id': i, 'archived': 0, 'title': i[:8]} for i in (ids or self.threads) if i]
        launch = SimpleNamespace(codex_cli=lambda: '/x', queue_message=lambda cli, to, text: (self.sent.append((to, text)) or True, ''))
        for p in (patch.dict('os.environ', {'CODEX_THREAD_CLOSE_LOG': str(self.log), 'CODEX_THREAD_ID': PARENT, 'CLAUDE_CODE_SESSION_ID': ''}),
                  patch.dict(NS, {'resolve': lambda t: t, 'evaluate': self.evaluate, 'render': lambda r, **k: r['thread'][:8],
                                  'send_wrap': lambda *a, **k: (True, 'queued'), 'wrap_model': lambda m: ('', ''), 'board_roots': lambda x: [],
                                  'state_rows': rows, 'read_thread': lambda t: {'turns': self.threads.get(t, [])}, 'queued_count': lambda t: 0,
                                  'now_ts': lambda: T0 + 900, '_launch_module': lambda: launch})):
            p.start()
            self.addCleanup(p.stop)

    def evaluate(self, tid, *a):
        return {'thread': tid, 'title': tid[:8], 'cwd': '/w', 'wrap_only': self.only.get(tid, False), 'closable': False, 'held': False,
                'reasons': ['wrap の記録が無い']}

    def run_(self, name, **kw):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = G[name](SimpleNamespace(**dict({'board_root': [], 'evidence': None, 'model': '', 'effort': '', 'writer': 'app'}, **kw)))
        return rc, out.getvalue() + err.getvalue()

    def ledger(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_one_window_that_stays_does_not_hold_the_others(self):
        rc, _ = self.run_('cmd_wrap', thread=OLD, more=[NEXT, DESK])
        self.assertEqual(rc, 1, 'the caller still hears that one was not asked')
        self.assertEqual([(r['thread'], r['asked_by']['id']) for r in self.ledger()], [(OLD, PARENT), (DESK, PARENT)])

    def test_a_retry_is_one_window(self):
        rc, _ = self.run_('cmd_wrap', thread=OLD, more=[NEXT], retry_held='t')
        self.assertEqual((rc, self.ledger()), (2, []))

    def test_a_wrap_queued_by_hand_is_listed_without_an_owner(self):
        rows = G['wrap_rows']([], by=PARENT)
        self.assertEqual([(r['thread'], r['owner']) for r in rows], [(OLD, 'unknown')])
        _, said = self.run_('cmd_tell', fallback=DESK, dry_run=False)
        self.assertEqual([to for to, _ in self.sent], [DESK], said)  # the window that takes ownerless ones

    def test_the_persons_own_wrap_is_nobodys_duty(self):
        self.threads = {OLD: [turn('依頼', 0, 60), turn('/wrap', 100, 200)]}
        self.assertEqual(G['wrap_rows']([]), [])

    def test_the_ledger_line_keeps_its_owner(self):
        line = {'event': 'wrap_asked', 'thread': OLD, 'title': 't', 'asked_ts': T0 + 90, 'asked_by': {'agent': 'codex', 'id': PARENT}}
        self.log.write_text(json.dumps(line) + '\n')
        self.assertEqual([r['asked_by']['id'] for r in G['open_wraps'](T0 + 900)], [PARENT])
        with self.log.open('a') as f:
            f.write(json.dumps({'event': 'wrap_told', 'thread': OLD, 'asked_ts': T0 + 90, 'state': 'ended', 'told_ts': T0 + 210}) + '\n')
        self.assertEqual([r['asked_by']['id'] for r in G['open_wraps'](T0 + 900)], [PARENT], 'the same turn, told')
        self.threads[OLD].append(turn(WRAP, 600, 700))
        self.assertEqual([r['asked_by']['id'] for r in G['open_wraps'](T0 + 900)], [''], 'another one typed after that')


if __name__ == '__main__':
    unittest.main()
