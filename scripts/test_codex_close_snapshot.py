"""A board snapshot that holds no event files (ai-collaboration board_transport.board_at) must read as the same threads as one
with the files, and a directory that cannot be read must not pass for a board without threads: the closing check would then
find no open request, and a window with work left would close."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
G = runpy.run_path(str(HERE / 'codex-thread-close.py'))
ENGINE = Path(os.environ.get('AI_COLLABORATION_DIR') or HERE.parents[1] / 'ai-collaboration') / 'board'


def event(n, thread, **fields):
    return dict(schema_version=1, kind='update', event_id=f'e{n}', thread_id=thread, project={'key': 'work'},
                created_at=f'2020-01-01T10:00:{n:02d}Z', **fields)


FILES = {'events/work/2020-01-01-one/20200101T100002Z--e2.json': json.dumps(event(2, '2020-01-01-one')),
         'events/work/2020-01-01-one/20200101T100001Z--e1.json': json.dumps(event(1, '2020-01-01-one')),
         'events/work/2020-01-01-two/20200101T100003Z--e3.json': json.dumps(event(3, '2020-01-01-two'))}


def plain(threads):
    return [(t['dir'].parent.name, t['dir'].name, t['events'], t['complete']) for t in threads]


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='close-snapshot-'); self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def write(self, root, files):
        for rel, text in files.items():
            p = root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
        return root

    def engine(self, body):
        """An engine directory whose board_transport is `body` (no ai-collaboration needed)."""
        d = self.write(self.base / 'engine', {'board/board.py': '', 'board/board_transport.py': body})
        env = patch.dict(os.environ, AI_COLLABORATION_DIR=str(d)); env.start(); self.addCleanup(env.stop)
        saved = sys.modules.pop('board_transport', None)

        def restore():
            sys.modules.pop('board_transport', None)
            if saved is not None: sys.modules['board_transport'] = saved
        self.addCleanup(restore)

    def test_a_snapshot_without_files_reads_as_the_same_threads(self):
        files = self.write(self.base / 'files', {**FILES, 'board.json': '{}'})
        packed = self.write(self.base / 'packed', {'board.json': '{}', '.base': 'x\n', '.pack': '{}'})
        rows = [(rel, json.loads(text)) for rel, text in sorted(FILES.items())] + [('events/nowhere.json', {})]
        self.engine(f'def events_at(root): return {rows!r}\n')
        want = plain(G['board_threads']([files], strict=True)); self.assertEqual([x[:2] for x in want], [('work', '2020-01-01-one'), ('work', '2020-01-01-two')])
        self.assertEqual(plain(G['board_threads']([packed], strict=True)), want)
        self.assertEqual(G['board_roots']([str(packed), str(files), str(self.base / 'none')]), [packed, files])

    def test_an_unreadable_event_is_marked_or_refused_in_both_forms(self):
        bad = 'events/work/2020-01-01-two/20200101T100004Z--e4.json'
        files = self.write(self.base / 'files', {**FILES, bad: '['}); packed = self.write(self.base / 'packed', {'.pack': '{}'})
        self.engine(f'def events_at(root): return {[(r, json.loads(t)) for r, t in sorted(FILES.items())] + [(bad, None)]!r}\n')
        self.assertEqual(plain(G['board_threads']([packed])), plain(G['board_threads']([files])))
        self.assertEqual([t['complete'] for t in G['board_threads']([packed])], [True, False])
        for root in (files, packed):
            with self.assertRaisesRegex(ValueError, 'e4.json'): G['board_threads']([root], strict=True)

    def test_a_board_that_cannot_be_read_is_an_error(self):
        absent, half = self.base / 'absent', self.write(self.base / 'half', {'board.json': '{}', '.base': 'x\n'})
        for root in (absent, half):
            with self.assertRaisesRegex(ValueError, 'no board events to read'): G['board_threads']([root], strict=True)
        packed = self.write(self.base / 'packed', {'board.json': '{}', '.pack': '{}'})
        self.engine('def events_at(root): raise OSError("no pack and no files")\n')
        for strict in (True, False):          # without strict too: this form is only ever a whole board
            with self.assertRaisesRegex(ValueError, 'cannot read board events'): G['board_threads']([packed], strict=strict)

    def test_an_engine_older_than_the_snapshot_is_an_error(self):
        packed = self.write(self.base / 'packed', {'.pack': '{}'}); self.engine('')
        with self.assertRaisesRegex(ValueError, 'cannot read board events'): G['board_threads']([packed])

    def test_a_board_without_an_event_has_no_threads(self):
        new = self.write(self.base / 'new', {'board.json': '{}'})
        read = self.write(self.base / 'read', {'board.json': '{}', '.base': 'x\n', '.order': ''})
        self.assertEqual(G['board_threads']([new, read], strict=True), [])

    @unittest.skipUnless((ENGINE / 'board_pack.py').is_file(), 'SKIP: needs the ai-collaboration engine beside this checkout')
    def test_both_forms_made_by_the_real_engine(self):
        root, remote = self.base / 'board', self.base / 'remote.git'

        def git(*args): subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True)
        subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(root)], check=True)
        self.write(root, {**FILES, 'board.json': json.dumps({'board_format': 1, 'audience': 'owner', 'encryption': 'none'})})
        git('config', 'user.name', 'Fixture'); git('config', 'user.email', 'fixture@example.invalid')
        git('add', '.'); git('commit', '-q', '-m', 'x'); git('remote', 'add', 'origin', str(remote)); git('push', '-q', '-u', 'origin', 'main')
        with patch.dict(os.environ, AGENT_BOARD_CACHE_DIR=str(self.base / 'cache'), AI_COLLABORATION_DIR=str(ENGINE.parent)):
            sys.path.insert(0, str(ENGINE)); self.addCleanup(sys.path.remove, str(ENGINE))
            import board_transport as bt
            repo = bt.Repo(root); sha = repo.remote_sha(); files, packed = repo.materialized(sha), repo.board_at(sha)
            if bt.fcntl: self.assertFalse((packed / 'events').exists())
            want = plain(G['board_threads']([files], strict=True)); self.assertEqual(len(want), 2)
            self.assertEqual(plain(G['board_threads']([packed], strict=True)), want)
            self.assertEqual(G['board_roots']([str(packed)]), [packed])


if __name__ == '__main__':
    unittest.main()
