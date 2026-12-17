"""codex-thread-close.py の tell (頼んだ締めの終わりを、 頼んだ Codex の窓に知らせる) と、 名札の頭 8 字から窓を 1 つに決める判定の試験。 合成の記録だけで、 本物の窓にも送り先にも触らない。"""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_codex_close_settlement import DESK, G, NEXT, OLD, PARENT, address, assignment, claim

NS = G['cmd_tell'].__globals__
T0 = 1_900_000_000.0


class WindowOfLabel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        (Path(self.tmp.name) / 'proj').mkdir()
        self.ids = [OLD, NEXT]
        for p in (patch.dict(NS, {'all_ids': lambda: self.ids}), patch('socket.gethostname', return_value='fixture'),
                  patch.dict('os.environ', {'CLAUDE_PROJECTS_DIR': self.tmp.name})):
            p.start()
            self.addCleanup(p.stop)

    def claude_window(self, sid):
        (Path(self.tmp.name) / 'proj' / f'{sid}.jsonl').write_text('')

    def test_short_name_counts_only_when_it_is_one_window_of_this_machine(self):
        f = G['window_of_label']
        self.claude_window(DESK)
        self.assertEqual(f(DESK[:8] + ' (opus)', 'claude@fixture'), DESK)
        self.assertEqual(f(OLD, 'codex@elsewhere'), OLD, 'a full id needs no lookup')
        self.assertEqual(f(DESK[:8] + ' (opus)', 'claude@elsewhere'), '', 'another machine: unknown')
        self.assertEqual(f('99999999 (opus)', 'claude@fixture'), '', 'no such window')
        self.assertEqual(f(DESK[:8] + ' and ' + OLD[:8], 'claude@fixture'), '', 'two names')
        self.ids.append(DESK[:8] + '-9999-4222-8333-000000000009')
        self.assertEqual(f(DESK[:8] + ' (opus)', 'claude@fixture'), '', 'two windows share the 8 characters')

    def row(self, label, worker='role-other-work'):
        if G['board_reducer']() is None:
            self.skipTest('the board engine (ai-collaboration) is not next to this repo')
        case = [assignment('A', PARENT, worker, 0), claim('AC', 'A', worker, 1, label=label)]
        case[0]['summary'] = 'a note that names ' + OLD
        item = {'root': Path('/board'), 'dir': Path('/board/work/other'), 'events': case}
        with patch.dict(NS, {'local_board_deliveries': lambda *a: []}):
            return next(r for r in G['board_links'](OLD, [item], True)['requests'] if r['request'] == 'A')

    def test_a_case_that_only_names_the_thread_does_not_keep_it(self):
        self.claude_window(DESK)
        self.assertTrue(self.row(DESK[:8] + ' (opus)').get('mention_only'))
        self.assertFalse(self.row('99999999 (opus)').get('mention_only'), 'claimant unknown: kept')
        self.assertFalse(self.row(OLD[:8] + ' (sol)').get('mention_only'), 'the thread itself claims it: kept')


class Tell(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / 'ledger.jsonl'
        self.now, self.turns, self.archived, self.queued = T0 + 60, [], {}, 0
        self.result = {'closable': True, 'reasons': [], 'archived': False}
        self.send = Mock(return_value=(True, 'Queued message'))
        self.app = []
        launch = SimpleNamespace(codex_cli=lambda: '/x/codex', queue_message=self.send)
        for p in (patch.dict('os.environ', {'CODEX_THREAD_CLOSE_LOG': str(self.log)}),
                  patch.dict(NS, {'now_ts': lambda: self.now, 'read_thread': lambda t: {'turns': self.turns},
                                  'queued_count': lambda t: self.queued, 'evaluate': lambda *a: self.result,
                                  'app_wraps': lambda now: self.app, '_launch_module': lambda: launch,
                                  'state_rows': lambda ids=None, **k: [{'id': i, 'archived': self.archived.get(i, 0)} for i in ids or []]})):
            p.start()
            self.addCleanup(p.stop)

    def asked(self, by=PARENT, agent='codex', at=T0, **kw):
        with self.log.open('a') as f:
            f.write(json.dumps(dict({'event': 'wrap_asked', 'thread': OLD, 'title': '表の直し\n2 行目', 'asked_ts': at,
                                     'asked_by': {'agent': agent, 'id': by}}, **kw)) + '\n')

    def ended(self, status='completed'):
        self.turns = [{'startedAt': T0 + 5, 'completedAt': T0 + 50, 'status': status, 'items': []}]

    def tell(self, **kw):
        self.send.reset_mock()
        a = SimpleNamespace(**dict({'board_root': ['/board'], 'fallback': '', 'dry_run': False}, **kw))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(G['cmd_tell'](a), 0)
        self.printed = out.getvalue() + err.getvalue()
        return [c.args[1:] for c in self.send.call_args_list]

    def test_the_end_is_told_once_to_the_window_that_asked(self):
        self.asked()
        self.ended()
        got = self.tell()
        self.assertEqual([x[0] for x in got], [PARENT])
        self.assertIn('閉じてよい', got[0][1])
        self.assertIn(f'archive {OLD}', got[0][1])
        self.assertNotIn('2 行目', got[0][1], 'only the first line of the title')
        self.assertEqual(self.tell(), [], 'said once')
        self.asked(at=T0 + 100)
        self.turns[0].update(startedAt=T0 + 105)
        self.assertEqual(len(self.tell()), 1, 'a new request is told again')

    def test_reasons_to_keep_are_named(self):
        self.asked()
        self.ended()
        self.result = {'closable': False, 'reasons': ['commit が push されていない'], 'archived': False}
        self.assertIn('commit が push されていない', self.tell()[0][1])

    def test_the_clock_alone_is_waited_out(self):
        self.asked()
        self.ended()
        clock = {'closable': False, 'reasons': [G['CLOCK_REASON'] + ' (…)'], 'archived': False}
        self.result = clock
        self.assertEqual(self.tell(), [])
        self.result = dict(clock, closable=True, reasons=[])
        self.assertEqual(len(self.tell()), 1)

    def test_late_is_told_once_and_the_end_still_follows(self):
        self.asked()
        self.assertEqual(self.tell(), [], 'not started yet, inside the limit')
        self.now = T0 + G['TELL_LATE_S'] + 60
        self.assertIn('まだ始まっていません', self.tell()[0][1])
        self.assertEqual(self.tell(), [])
        self.ended()
        self.assertIn('終わりました', self.tell()[0][1])

    def test_an_interrupted_turn_with_a_waiting_message_is_named_as_such(self):
        self.asked()
        self.ended('interrupted')
        self.queued, self.now = 1, T0 + G['TELL_LATE_S'] + 60
        text = self.tell()[0][1]
        self.assertIn('途中で止まったまま', text)
        self.assertIn('1 件', text)

    def test_who_is_told(self):
        self.asked(agent='claude')
        self.ended()
        self.assertEqual(self.tell(), [], 'a Claude window has its own background watch')
        self.log.write_text('')
        self.asked()
        self.archived = {PARENT: 1}
        self.assertEqual(self.tell(), [])
        self.assertIn('知らせる相手が居ない', self.printed)
        self.assertEqual([x[0] for x in self.tell(fallback=NEXT)], [NEXT], 'the successor is told, not lost')

    def test_a_failed_send_and_a_dry_run_leave_no_record(self):
        self.asked()
        self.ended()
        self.assertEqual(self.tell(dry_run=True), [])
        self.assertIn('空回し', self.printed)
        self.send.return_value = (False, 'no daemon')
        self.assertEqual(len(self.tell()), 1)
        self.send.return_value = (True, 'Queued message')
        self.assertEqual(len(self.tell()), 1, 'tried again')

    def test_closed_thread_and_unreadable_thread(self):
        self.asked()
        self.ended()
        self.result = {'closable': False, 'reasons': [], 'archived': True}
        self.assertEqual(self.tell(), [], 'already closed: nothing to say')
        self.log.write_text('')
        self.asked()
        with patch.dict(NS, {'read_thread': Mock(side_effect=RuntimeError('x'))}):
            self.assertEqual(self.tell(), [])
        self.assertIn('次の回に読み直す', self.printed)

    def test_a_wrap_sent_with_the_apps_own_tool_is_told_too(self):
        self.app = [{'thread': OLD, 'title': 't', 'asked_ts': T0, 'asked_by': {'agent': 'codex', 'id': NEXT}}]
        self.ended()
        self.assertEqual([x[0] for x in self.tell()], [NEXT])
        self.assertEqual(self.tell(), [])

    def test_asking_window(self):
        f = G['asking_window']
        with patch.dict('os.environ', {'CODEX_THREAD_ID': OLD}, clear=True):
            self.assertEqual(f(), {'agent': 'codex', 'id': OLD})
        with patch.dict('os.environ', {'CLAUDE_CODE_SESSION_ID': 'c'}, clear=True):
            self.assertEqual(f(), {'agent': 'claude', 'id': 'c'})
        with patch.dict('os.environ', {'CLAUDE_CODE_SESSION_ID': 'c', 'CODEX_THREAD_ID': OLD}, clear=True):
            self.assertEqual(f(), {}, 'one started by the other: no single window')


if __name__ == '__main__':
    unittest.main()
