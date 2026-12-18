"""Regression cases for a review handoff, worker reassignment and a delivered shared-file row."""
import copy
from contextlib import redirect_stdout
import io
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

G = runpy.run_path(str(Path(__file__).with_name('codex-thread-close.py')))
C = G['close_settlement']
OLD, NEXT, DESK, PARENT = [f'0000000{i}-1111-4222-8333-00000000000{i}' for i in range(1, 5)]
ROLE = 'role-example-worker'


def address(sid):
    return {'agent': 'codex', 'session_id': sid}


def event(kind, eid, request, person, n, **fields):
    base = dict(schema_version=2, kind=kind, event_id=eid, request_id=request, thread_id=request,
                project={'key': 'work'}, source_policy='ordinary', created_at=f'2020-01-01T10:00:{n:02d}Z',
                actor=dict(address(person), task=fields.pop('task', person), instance='codex@fixture'),
                references=[], summary='')
    base.update(fields)
    return base


def assignment(eid, sender, to, n, refs=()):
    return event('request', eid, eid, sender, n, assignee=address(to), acceptance='measure', references=list(refs))


def handoff(eid, req, sender, target, role, n, refs=()):
    return event('handover', eid, req, sender, n, reply_to=req, target=address(target),
                 handover_role=role, references=list(refs))


def claim(eid, req, worker, n, label=None):
    return event('claim', eid, req, worker, n, task=label or worker, lease_until='2035-01-01T00:00:00Z')


def submitted(eid, req, worker, n, claim_id, files, refs=()):
    return event('submit', eid, req, worker, n, reply_to=claim_id, deliverables=files, references=list(refs))


class DispositionReadback(unittest.TestCase):
    def setUp(self):
        self.record = event('note','disposition','operations',PARENT,1)
        self.reply = event('note','delivered','operations',PARENT,2,reply_to='disposition',references=['delivery'])
        self.refs = [C.RETIREMENT_READBACK,OLD,'disposition']
        self.ack = event('note','readback','operations',PARENT,4,reply_to='delivered',
                         references=[*self.refs,'delivered'])

    def confirmed(self, *other):
        return C.disposition_still_confirmed([self.record,*other],self.record,OLD)

    def test_ordinary_delivery_confirmation_retains_existing_disposition(self):
        self.assertTrue(self.confirmed())
        self.assertFalse(self.confirmed(self.reply))
        correction=event('note','timestamp','operations',PARENT,3,reply_to='delivered')
        self.assertTrue(self.confirmed(self.reply,correction,self.ack))
        direct=dict(self.reply,references=self.refs)
        self.assertTrue(self.confirmed(direct))
        self.assertFalse(self.confirmed(direct,correction))

    def test_another_window_or_an_unverified_confirmation_cannot_restore_disposition(self):
        for key,value in [('actor',dict(self.ack['actor'], session_id=NEXT)),
                          ('actor',dict(self.ack['actor'],instance='codex@other')),
                          ('actor',dict(self.ack['actor'],agent='claude')),
                          ('actor',dict(self.ack['actor'],task=NEXT)),
                          ('project',{'key':'another'}),('request_id','another'),('thread_id','another'),
                          ('created_at',self.reply['created_at']),('touches',['changed']),
                          ('reply_to','another'),('references',[*self.refs,'another'])]:
            with self.subTest(field=key,value=value):
                self.assertFalse(self.confirmed(self.reply,dict(self.ack,**{key:value})))
        self.assertFalse(self.confirmed(dict(self.reply,actor=dict(self.reply['actor'],session_id=NEXT)),self.ack))
        self.assertFalse(self.confirmed(self.reply,self.ack,dict(self.ack,event_id='duplicate')))

    def test_withdrawal_new_information_and_a_disputed_readback_keep_window(self):
        for cited in ('disposition','delivered','readback'):
            explicit=event('note','withdrawal','operations',PARENT,5,supersedes=[cited])
            self.assertFalse(self.confirmed(self.reply,self.ack,explicit))
            tagged=event('note','withdrawal','operations',PARENT,5,
                         references=[C.ROLE_RETIREMENT+'/withdraw',OLD,cited])
            self.assertFalse(self.confirmed(self.reply,self.ack,tagged))
        for parent in ('disposition','delivered','readback'):
            with self.subTest(parent=parent):
                self.assertFalse(self.confirmed(self.reply,self.ack,event('note','new','operations',PARENT,5,reply_to=parent)))

    def test_board_wide_withdrawal_and_earlier_third_party_reply(self):
        local = [self.record,self.reply,self.ack]
        def check(extra):
            return C.disposition_still_confirmed(local,self.record,OLD,board_events=[*local,extra])
        for target in ('disposition','delivered','readback'):
            withdrawal=event('note','withdrawn','elsewhere',PARENT,3,
                             references=[C.ROLE_RETIREMENT+'/withdraw',OLD,target])
            self.assertFalse(check(withdrawal))
        foreign=event('note','objection','operations',DESK,3,reply_to='delivered')
        self.assertFalse(check(foreign))
        self.assertTrue(check(dict(foreign,reply_to='unrelated')))


class ParentReadbackWiring(unittest.TestCase):
    """The closing tool (the parent) hands the retirement readback every event of the one owner board that holds the
    retirement record, note-only topics included, and nothing from another board. Without this the readback checks
    withdrawals and objections against a narrower history, and no other test notices (independent review, 2026-12-02)."""

    def setUp(self):
        if G['board_reducer']() is None:
            self.skipTest('needs ai-collaboration board/board_workflow.py beside this checkout')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.boards = []
        for name in ('owner-board', 'other-board'):
            root = Path(tmp.name).resolve() / name
            root.mkdir()
            (root / 'board.json').write_text('{"audience":"owner"}')
            self.boards.append(root)

    def thread(self, root, name, events):
        return dict(root=root, dir=root / 'events/work' / name, events=events, complete=True)

    def test_whole_owner_board_reaches_the_readback(self):
        here, elsewhere = self.boards
        seat = [assignment('seat', PARENT, ROLE, 0), claim('seat-claim', 'seat', ROLE, 1, OLD),
                event('note', 'retired', 'seat', NEXT, 2, references=[C.ROLE_RETIREMENT, OLD, 'seat-claim'])]
        tracking = [assignment('track', PARENT, NEXT, 3), claim('track-claim', 'track', NEXT, 4)]
        loose = [dict(event('note', 'loose-withdrawal', 'loose', PARENT, 5,
                            references=[C.ROLE_RETIREMENT + '/withdraw', OLD, 'retired']), request_id=None)]
        other = [assignment('other', PARENT, DESK, 6),
                 event('note', 'other-retired', 'other', NEXT, 7, references=[C.ROLE_RETIREMENT, DESK, 'x'])]
        threads = [self.thread(here, 'seat', seat), self.thread(here, 'track', tracking),
                   self.thread(here, 'loose', loose), self.thread(elsewhere, 'other', other)]
        calls = []

        def spy(states, native, **options):
            calls.append((states, native, options))
            return {}
        with patch.object(C, 'retired_role_scopes', side_effect=spy), \
                patch('socket.gethostname', return_value='fixture'):
            G['board_links'](OLD, threads, True)
        self.assertEqual(len(calls), 1, 'one call, for the one board holding a retirement record of this window')
        states, native, options = calls[0]
        self.assertEqual(native, OLD)
        self.assertIn('board_events', options, 'the parent passes the board events to the readback')
        passed = sorted(e['event_id'] for e in options['board_events'])
        self.assertEqual(passed, sorted(e['event_id'] for e in seat + tracking + loose),
                         'every event of that owner board, the note-only topic included, and none from another board')
        self.assertEqual(sorted(key[2] for key in states), ['seat', 'track'])


class Closing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.board = self.root/'board'
        self.board.mkdir()
        (self.board/'board.json').write_text('{"audience":"owner"}')
        self.repo = self.root/'work'
        self.repo.mkdir()
        self.file = self.repo/'SESSION.md'
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
                        GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL='test@example.invalid',
                        GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL='test@example.invalid')
        self.git('init','-q','-b','main')
        self.git('init','-q','--bare',str(self.root/'remote.git'))
        self.git('remote','add','origin',str(self.root/'remote.git'))
        self.old = '- **Worker** — earlier'
        self.new = '- **Worker** — handed over'
        self.file.write_text(self.old+'\n\n- **Other** — base\n')
        self.git('add','SESSION.md'); self.git('commit','-qm','initial')
        self.file.write_text(self.file.read_text().replace(self.old,self.new))
        self.git('add','SESSION.md')
        self.git('commit','-qm','record item','-m','Agent-Session: codex:'+OLD)
        self.git('push','-qu','origin','main')
        self.ref = 'work@'+self.git('rev-parse','HEAD').strip()
        self.file.write_text(self.file.read_text().replace('Other** — base','Other** — pending'))
        self.probe = [assignment('R',OLD,ROLE,0), claim('C','R',ROLE,1,OLD),
                      submitted('S','R',ROLE,2,'C',['work/SESSION.md']),
                      handoff('H','R',OLD,NEXT,'reviewer',4,['T'])]
        self.transfer = [assignment('T',PARENT,NEXT,3,['R']), claim('TC','T',NEXT,4),
                         submitted('TS','T',NEXT,5,'TC',['evidence'],['H']),
                         event('accept','TA','T',PARENT,6,reply_to='TS',references=['H'])]
        self.residual = [assignment('F',PARENT,OLD,7,['H']),
                         handoff('FH','F',PARENT,NEXT,'reviewer',8), claim('FC','F',OLD,9),
                         submitted('FS','F',OLD,10,'FC',[self.ref]),
                         event('accept','FA','F',NEXT,11,reply_to='FS',references=[self.ref,'TA'])]
        self.turn = dict(status='completed', startedAt=100, completedAt=101, items=[
            dict(type='userMessage',content='Initial assignment mentioning a future /wrap'),
            dict(type='fileChange',changes=[dict(path=str(self.file),diff='@@\n-'+self.old+'\n+'+self.new)]),
            dict(type='agentMessage',text='Delivered.')])
        self.thread = dict(cwd=str(self.repo),turns=[self.turn])

        self.foreign = self.foreign_session_receipts()

    def foreign_session_receipts(self):
        # Another native worker preserves the entire proposed change to this file.
        # A separate job accepts that exact manifest for the outstanding SESSION work.
        base=self.git('rev-parse','HEAD').strip()
        digest=lambda value:hashlib.sha256(value).hexdigest()
        current=self.file.read_bytes()
        content={'work':{'head_at_candidate':base,'changes_against_worktree':{'SESSION.md':{
            'base_sha256':digest(self.git('show','HEAD:SESSION.md').encode()),
            'candidate_sha256':digest(current)}}}}
        folder=self.repo/'foreign-record'
        folder.mkdir(exist_ok=True)
        (folder/'manifest.json').write_text(json.dumps(content))
        self.git('add','foreign-record/manifest.json')
        self.git('commit','-qm','foreign snapshot','-m','Agent-Session: codex:'+NEXT)
        self.git('push','-q','origin','main')
        ref='work@'+self.git('rev-parse','HEAD').strip()
        old=[assignment('RF',PARENT,NEXT,15),claim('RFC','RF',NEXT,16),
             submitted('RFS','RF',NEXT,17,'RFC',[ref]),
             event('accept','RFA','RF',PARENT,18,reply_to='RFS',references=[ref])]
        audit=[assignment('AF',PARENT,DESK,19,['RF','RFA']),
               claim('AFC','AF',DESK,20),submitted('AFS','AF',DESK,21,'AFC',['report']),
               event('accept','AFA','AF',PARENT,22,reply_to='AFS',references=['RFA',ref+':foreign-record/manifest.json'])]
        audit[0]['summary']='引き継ぐ対象はSESSION.md。'
        return [old,audit]

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.repo),*args], env=self.env, text=True,
                                       stderr=subprocess.STDOUT)

    def entries(self,*groups):
        return [dict(root=self.board,dir=self.board/'events/work'/group[0]['event_id'],events=group)
                for group in groups]

    def check(self, *groups, include_foreign=True):
        items=self.entries(*groups, *(self.foreign if include_foreign else []))
        with patch.dict(G['evaluate'].__globals__, {
            'read_thread':lambda tid:self.thread, 'queued_count':lambda tid:0, 'ledger_records':lambda tid:[],
            'held_ids':lambda:set()}):
            return G['evaluate'](OLD,[self.board],row={'archived':False},threads_cache=items,ids_cache=[OLD,NEXT,DESK,PARENT])

    def test_receipt_releases_review_and_one_delivered_row(self):
        value=self.check(self.probe,self.transfer,self.residual)
        self.assertTrue(value['wrap_only'],value['reasons'])
        self.assertFalse(value['closable'])
        self.assertEqual(value['wrap'],'missing')
        self.assertTrue(any('FA' in s for s in value['notes']))
        self.assertEqual(next(r for r in value['board'] if r['request']=='R')['status'],'submitted')
        self.thread['turns'].append(dict(status='completed',startedAt=103,completedAt=104,
            items=[dict(type='userMessage',content='/wrap'),dict(type='agentMessage',text='Finished.')]))
        self.assertTrue(self.check(self.probe,self.transfer,self.residual)['closable'])

    def test_keep_worker_parent_and_owner_turns(self):
        active=assignment('A',PARENT,OLD,12)
        contact=assignment('B',PARENT,NEXT,12)
        contact['initial_reviewer']=address(OLD)
        for more in ([active],[contact,claim('BC','B',NEXT,13),submitted('BS','B',NEXT,14,'BC',['out'])]):
            result=self.check(self.probe,self.transfer,self.residual,more)
            self.assertFalse(result['wrap_only'],result)
        self.turn['items'][-1]['questions']=['choose']
        self.assertFalse(self.check(self.probe,self.transfer,self.residual)['wrap_only'])

    def test_missing_or_stale_handoff_proof_holds(self):
        for mutation in ('no transfer confirmation','wrong reference','new revision','legacy'):
            src,move,settle=copy.deepcopy((self.probe,self.transfer,self.residual))
            if mutation=='no transfer confirmation': move=move[:-1]
            if mutation=='wrong reference': settle[0]['references']=['other']
            if mutation=='new revision': src.append(event('revise','X','R',NEXT,15,reply_to='S'))
            if mutation=='legacy': src[0]['schema_version']=1
            result=self.check(src,move,settle)
            self.assertFalse(result['wrap_only'],mutation)
        with patch.dict(G['board_links'].__globals__,{'board_reducer':lambda:None}):
            self.assertFalse(self.check(self.probe,self.transfer,self.residual)['wrap_only'])

    def test_accepted_reports_preserve_the_open_case_and_other_duties(self):
        case = [assignment('resident', PARENT, DESK, 0), claim('resident-claim','resident',DESK,1)]
        task = [assignment('work-item', NEXT, OLD, 2), claim('work-claim','work-item',OLD,3)]
        before = event('note','before','resident',OLD,4,references=['work-item'])
        submitted_work = submitted('offered','work-item',OLD,6,'work-claim',['data'],['before'])
        after = event('note','after','resident',OLD,7,references=['work-item','offered'])
        reply = event('note','acknowledged','resident',DESK,8,reply_to='after')
        accepted = event('accept','receipt','work-item',NEXT,9,reply_to='offered',
                         references=['before','acknowledged'])
        source = case+[before,after,reply]
        history = task+[submitted_work,accepted]
        def row(local, other, *, damaged=False):
            items = self.entries(local,other)
            items[0]['complete'] = not damaged
            with patch('socket.gethostname',return_value='fixture'):
                rows = G['board_links'](OLD,items,True)['requests']
            return next(r for r in rows if r['request']=='resident')
        actual = row(source,history)
        self.assertEqual(actual['status'],'working')
        self.assertEqual([p['receipt'] for p in actual['note_handoffs']], ['receipt','receipt'])
        for local, other in ((source,history[:-1]),
                             (source,history[:-1]+[dict(accepted,references=['acknowledged'])]),
                             (source,history[:-1]+[dict(accepted,references=['before'])]),
                             (source[:-1]+[dict(reply,actor=dict(reply['actor'],session_id=NEXT))],history),
                             (source[:3]+[dict(after,references=['work-item']),reply],history),
                             (source+[event('note','still-open','resident',OLD,10)],history),
                             (source+[handoff('new-duty','resident',PARENT,OLD,'assignee',10)],history)):
            with self.subTest(local=local,other=other):
                self.assertNotIn('note_handoffs',row(local,other))
        self.assertNotIn('note_handoffs',row(source,history,damaged=True))
        unrelated = dict(event('note','other','resident',PARENT,10),request_id='other')
        self.assertIn('note_handoffs',row(source+[unrelated],history))
        self.assertNotIn('note_handoffs',row(source+[dict(unrelated,request_id='another-request')],history))
        foreign = copy.deepcopy(source)
        foreign[0]['assignee'] = {'agent':'claude', 'session_id':'role-foreign-desk'}
        for e,person in ((foreign[0],PARENT),(foreign[1],'role-foreign-desk'),(foreign[-1],PARENT)):
            e['actor'].update(agent='claude',session_id=person,task='workflow',instance='claude@fixture')
        self.assertIn('note_handoffs',row(foreign,history))
        foreign[-1]['actor']['instance']='claude@elsewhere'
        self.assertNotIn('note_handoffs',row(foreign,history))

    def test_note_custody_and_formal_obligations(self):
        case = [assignment('ops', PARENT, DESK, 10), claim('ops-claim', 'ops', DESK, 11),
                event('note', 'memo', 'ops', OLD, 12, references=['FA'], summary='Hand over the records'),
                event('note', 'mention', 'ops', DESK, 13, summary='Records from '+OLD)]
        delivery = [assignment('delivery', DESK, NEXT, 14, ['memo','FA']),
                    claim('delivery-claim', 'delivery', NEXT, 15)]
        def row(history=None, followers=None, *, incomplete=False, separate=False):
            histories = self.entries(case if history is None else history,
                                     *(followers if followers is not None else [delivery]))
            histories[-1]['complete'] = not incomplete
            if separate:
                histories[-1]['root'] = self.root/'other-board'
            with patch('socket.gethostname', return_value='fixture'):
                links = G['board_links'](OLD, histories, True)
            return next(r for r in links['requests'] if r['request']=='ops')
        self.assertEqual(row()['how'], ['actor','named'])
        self.assertEqual(row()['note_handoffs'], [dict(note='memo',request='delivery',claim='delivery-claim')])
        self.assertEqual(row()['status'], 'working')
        for history in (case+[event('note','pickup','ops',OLD,16,summary='引き受けた: review')],
                        case+[event('note','touch','ops',OLD,16,touches=['work/file'])],
                        case+[event('note','binding','ops',OLD,16,references=['standing-window-binding/v1/offer'])],
                        case+[event('note','approval','ops',OLD,16,details='edit-approval')],
                        case+[event('note','other-note','ops',OLD,16,summary='Second unacknowledged note')],
                        case+[event('submit','invalid','ops',OLD,16,reply_to='ops-claim')],
                        case+[handoff('review','ops',PARENT,OLD,'reviewer',16)],
                        case+[handoff('assign','ops',PARENT,OLD,'assignee',16)],
                        [dict(case[0],actor=dict(case[0]['actor'],session_id=OLD)),*case[1:]],
                        [case[0],dict(case[1],actor=dict(case[1]['actor'],session_id=OLD)),*case[2:]],
                        [*case[:2],dict(case[2],actor=dict(case[2]['actor'],instance='codex@elsewhere')),case[3]]):
            with self.subTest(history=history):
                self.assertNotIn('note_handoffs',row(history))
        for followers in ([delivery[:1]],
                          [[dict(delivery[0],references=['FA']),delivery[1]]],
                          [[dict(delivery[0],actor=dict(delivery[0]['actor'],session_id=PARENT)),delivery[1]]],
                          [[delivery[0],dict(delivery[1],actor=dict(delivery[1]['actor'],agent='other'))]],
                          [[delivery[0],dict(delivery[1],lease_until='2020-01-02T00:00:00Z')]],
                          [delivery+[event('release','rel','delivery',NEXT,16,reply_to='delivery-claim')]],
                          [delivery+[handoff('to-old','delivery',DESK,OLD,'reviewer',16)]],
                          [delivery, [assignment('duplicate',DESK,NEXT,14,['memo']),claim('c2','duplicate',NEXT,15)]]):
            with self.subTest(followers=followers):
                self.assertNotIn('note_handoffs',row(followers=followers))
        self.assertNotIn('note_handoffs',row(incomplete=True))
        self.assertNotIn('note_handoffs',row(separate=True))
        self.assertNotIn('note_handoffs',row([*case[:2],dict(case[2],source_policy='encrypted-metadata-only'),case[3]]))
        accepted = delivery+[submitted('artifacts','delivery',NEXT,16,'delivery-claim',['record']),
                             event('accept','receipt','delivery',DESK,17,reply_to='artifacts')]
        self.assertTrue(row(followers=[accepted])['note_handoffs'])
        with patch('socket.gethostname', return_value='fixture'):
            self.assertTrue(self.check(self.probe,self.transfer,self.residual,case,delivery)['wrap_only'])
            self.assertFalse(self.check(self.probe,self.transfer,self.residual,case,delivery)['closable'])
            self.thread['turns'].append(dict(status='completed',startedAt=103,completedAt=104,items=[
                dict(type='userMessage',content='/wrap'),dict(type='agentMessage',text='Finished.')]))
            self.assertTrue(self.check(self.probe,self.transfer,self.residual,case,delivery)['closable'])
            extra = [assignment('new-work', PARENT, OLD, 18)]
            self.assertFalse(self.check(self.probe,self.transfer,self.residual,case,delivery,extra)['closable'])
            extra = [assignment('new-review', OLD, NEXT, 18),claim('new-claim','new-review',NEXT,19),
                     submitted('new-submit','new-review',NEXT,20,'new-claim',['document'])]
            self.assertFalse(self.check(self.probe,self.transfer,self.residual,case,delivery,extra)['closable'])
            self.assertFalse(self.check(self.probe,self.transfer,self.residual,case,delivery[:1])['closable'])

    def test_other_case_mention_is_informational(self):
        other=[assignment('A',PARENT,DESK,0),claim('AC','A',DESK,1)]
        other[0]['summary']='historical note about '+OLD
        self.assertTrue(self.check(self.probe,self.transfer,self.residual,other)['wrap_only'])
        other[0]['assignee']=address(OLD);other.pop()
        self.assertFalse(self.check(self.probe,self.transfer,self.residual,other)['wrap_only'])

    def test_own_pending_row_unknown_edit_owner_or_missing_remote_holds(self):
        def ready(): return self.check(self.probe,self.transfer,self.residual)['wrap_only']
        self.assertTrue(ready())
        saved=self.file.read_text()
        self.file.write_text(saved.replace(self.new,self.new+' pending'))
        self.assertFalse(ready())
        self.file.write_text(saved); self.git('add','SESSION.md')
        self.file.write_text(saved.replace(self.new,self.new+' staged'))
        self.git('add','SESSION.md')
        self.file.write_text(saved)
        self.assertFalse(ready())
        self.git('reset','-q','HEAD','--','SESSION.md')
        self.assertTrue(ready())
        item=self.turn['items'][1]['changes'][0]
        item['diff']=''
        self.assertFalse(ready())
        item['diff']='@@\n-'+self.old+'\n+'+self.new
        self.git('remote','set-url','origin',str(self.root/'missing.git'))
        self.assertFalse(ready())

    def test_parent_does_not_start_wrap_or_archive_with_an_unsent_native_request(self):
        pending=assignment('20260101T100001Z-codex-abcdef',PARENT,OLD,1)
        folder=self.board/'.local/outbox'
        folder.mkdir(parents=True)
        receipt=folder/(pending['event_id']+'.json')
        groups=self.probe,self.transfer,self.residual
        args=SimpleNamespace(thread=OLD,board_root=[str(self.board)],evidence=None,
                             model='gpt-6.2-sol',effort='xhigh',writer='app')
        send=Mock(return_value=(True,'fixture'))
        def attempt(command):
            state=self.check(*groups)
            with patch.dict(G[command].__globals__,{
                    'resolve':lambda _:OLD,'evaluate':lambda *a:state,'send_wrap':send,
                    'wrap_model':lambda model:(model,None),'ledger_append':Mock(),
                    '_reader_cls':Mock(side_effect=AssertionError('must not archive'))}):
                return G[command](args)
        self.assertEqual(attempt('cmd_wrap'),0)
        send.reset_mock()
        receipt.write_text(json.dumps(pending))
        self.assertEqual(attempt('cmd_wrap'),1)
        send.assert_not_called()
        self.thread['turns'].append(dict(status='completed',startedAt=103,completedAt=104,
            items=[dict(type='userMessage',content='/wrap'),dict(type='agentMessage',text='Finished.')]))
        self.assertEqual(attempt('cmd_archive'),1)
        self.assertTrue(receipt.exists())
        self.assertIn(pending['event_id'],' '.join(self.check(*groups)['reasons']))
        receipt.unlink()
        self.assertTrue(self.check(*groups)['closable'])

    def test_delivered_row_does_not_discharge_unattributed_residual(self):
        groups = self.probe, self.transfer, self.residual
        value = self.check(*groups, include_foreign=False)
        self.assertFalse(value['wrap_only'])
        self.assertTrue(any('残差全体' in reason for reason in value['reasons']))
        self.assertTrue(any('一項目は配送済み' in note for note in value['notes']))
        self.thread['turns'].append(dict(status='completed',startedAt=103,completedAt=104,
            items=[dict(type='userMessage',content='/wrap'),dict(type='agentMessage',text='Finished.')]))
        self.assertFalse(self.check(*groups, include_foreign=False)['closable'])
        self.assertTrue(self.check(*groups)['closable'])  # all remaining bytes have an independent owner

    def test_pre_receipt_shell_activity_is_not_covered_by_one_row_receipt(self):
        groups = self.probe, self.transfer, self.residual
        # The recorded shell action belongs to the old worker before its row was accepted.
        self.turn['items'].insert(1,dict(type='commandExecution',command='edit second shared-file entry'))
        self.assertFalse(self.check(*groups, include_foreign=False)['wrap_only'])
        self.assertFalse(self.check(*groups)['wrap_only'])
        self.thread['turns'].append(dict(status='completed',startedAt=103,completedAt=104,
            items=[dict(type='userMessage',content='/wrap'),dict(type='agentMessage',text='Finished.')]))
        self.assertFalse(self.check(*groups)['closable'])
        self.file.write_text(self.file.read_text().replace('Other** — pending','Other** — old worker edited'))
        self.assertFalse(self.check(*groups)['closable'])

    def test_clean_git_readback_bounds_an_earlier_unknown_shell(self):
        groups = self.probe, self.transfer, self.residual
        self.turn['items'].append(dict(type='commandExecution',command='an earlier operation'))
        baseline = self.git('show', 'HEAD:SESSION.md').encode()
        residual = self.file.read_bytes()
        self.file.write_bytes(baseline)
        args = (['git','-C',str(self.repo),'rev-parse','--verify',':SESSION.md'],
                ['git','-C',str(self.repo),'hash-object','--no-filters','--','SESSION.md'])
        output = ''.join(subprocess.check_output(cmd, text=True) for cmd in args)
        observation = dict(type='commandExecution', command=' && '.join(map(shlex.join,args)),
                           status='completed', exitCode=0, aggregatedOutput=output)
        next_turn = dict(status='completed', startedAt=105, completedAt=106, items=[observation])
        self.thread['turns'].append(next_turn)
        self.file.write_bytes(residual)
        self.assertTrue(self.check(*groups)['wrap_only'])
        self.assertFalse(self.check(*groups,include_foreign=False)['wrap_only'])
        for field, value in (('truncated',True),('exitCode',1),('aggregatedOutput',''),
                             ('aggregatedOutput',output.replace(output[:40], '0'*40, 1))):
            with self.subTest(field=field), patch.dict(observation,{field:value}):
                self.assertFalse(self.check(*groups)['wrap_only'])
        with patch.dict(next_turn,{'startedAt':100}):  # the opaque shell turn had not finished
            self.assertFalse(self.check(*groups)['wrap_only'])
        self.thread['turns'].append(dict(status='completed', startedAt=106,completedAt=108,
            items=[dict(type='commandExecution',command='another unknown operation')]))
        self.assertFalse(self.check(*groups)['wrap_only'])

    def test_other_actor_claim_or_copy_alone_cannot_settle_shared_file(self):
        groups = self.probe, self.transfer, self.residual
        self.assertTrue(self.check(*groups)['wrap_only'])
        source, audit = self.foreign
        wrong = copy.deepcopy(self.foreign)
        wrong[0][0]['assignee']=address(DESK)
        wrong[0][1]['actor'].update(address(DESK))
        wrong[0][2]['actor'].update(address(DESK))
        with patch.object(self,'foreign',wrong):
            self.assertFalse(self.check(*groups)['wrap_only'])
        manifests=C.custody_manifests([(source[0],source[2],source[3]),(audit[0],audit[2],audit[3])],OLD)
        self.assertTrue(C.covered_time_hits(self.repo,['SESSION.md'],manifests,foreign_to=OLD))
        req,receipt,ref,path,source_worker=manifests[0]
        for name in (OLD, DESK):
            self.assertFalse(C.covered_time_hits(self.repo,['SESSION.md'],[(req,receipt,ref,path,name)],foreign_to=OLD))

    def test_shared_file_proof_expires_on_another_row_or_index_change(self):
        groups = self.probe, self.transfer, self.residual
        previous=self.file.read_bytes()
        self.file.write_bytes(previous+b'- **Third** - unknown author\\n')
        self.assertFalse(self.check(*groups)['wrap_only'])
        self.git('add','SESSION.md')
        self.file.write_bytes(previous)
        self.assertFalse(self.check(*groups)['wrap_only'])
        self.git('reset','-q','HEAD','--','SESSION.md')
        self.assertTrue(self.check(*groups)['wrap_only'])

    def test_unidentified_same_time_file_and_late_shell_remain_pending(self):
        extra=self.repo/'unknown'
        extra.write_text('unassigned');os.utime(extra,(100,100))
        self.assertFalse(self.check(self.probe,self.transfer,self.residual)['wrap_only'])
        extra.unlink()
        self.thread['turns'].append(dict(startedAt=1900000000,completedAt=1900000010,status='completed',
                    items=[dict(type='commandExecution',command='change a file')]))
        self.assertFalse(self.check(self.probe,self.transfer,self.residual)['wrap_only'])

    def test_claimed_transfer_before_first_submission(self):
        req = assignment('W', PARENT, OLD, 0)
        req['initial_reviewer'] = address(DESK)
        moved = handoff('WH', 'W', DESK, NEXT, 'assignee', 3)
        pickup = dict(claim('WC2', 'W', NEXT, 4), references=['WH'])
        history = [req, claim('WC1', 'W', OLD, 1), moved, pickup]

        def row(events, incomplete=False):
            group = self.entries(events)
            group[0]['complete'] = not incomplete
            return G['board_links'](OLD, group, True)['requests'][0]

        self.assertEqual(row(history)['settled_review']['receipt'], 'WC2')
        for events in (history[:-1], history[:-1]+[dict(pickup, references=[])],
                       history[:-1]+[dict(pickup, lease_until='2020-01-02T00:00:00Z')],
                       history[:-1]+[dict(pickup, actor=dict(pickup['actor'], instance='codex@other'))],
                       [dict(req, initial_reviewer=address(OLD)), *history[1:]],
                       [*history[:2], submitted('WS', 'W', OLD, 2, 'WC1', ['work/code.py']), *history[2:]],
                       history+[handoff('back', 'W', DESK, OLD, 'assignee', 7)]):
            with self.subTest(events=events):
                self.assertNotIn('settled_review', row(events))
        self.assertNotIn('settled_review', row(history, incomplete=True))
        # Git delivery is checked independently, and a successful transfer cannot synthesize a wrap.
        self.assertFalse(G['board_links'](OLD, self.entries(history), True)['delegated'])

    def test_unanswered_blocker_needs_explicit_successor_custody(self):
        req = assignment('W', PARENT, OLD, 0)
        req['initial_reviewer'] = address(DESK)
        question = event('blocker', 'Q', 'W', OLD, 2, reply_to='WC')
        history = [req, claim('WC', 'W', OLD, 1), question, handoff('WH', 'W', DESK, NEXT, 'assignee', 3)]
        refs = ['WH', 'WC', 'Q']
        audit = [assignment('A', NEXT, DESK, 5, ['W']), claim('AC', 'A', DESK, 6),
                 submitted('AS', 'A', DESK, 7, 'AC', ['record'], refs),
                 event('accept', 'AA', 'A', NEXT, 8, reply_to='AS', references=refs)]

        def current(groups):
            links = G['board_links'](OLD, self.entries(*groups), True)
            return next(row for row in links['requests'] if row['request'] == 'W')

        self.assertNotIn('settled_review', current([history]))
        row = current([history, audit])
        self.assertEqual(row['status'], 'blocked')
        self.assertEqual(row['settled_review']['receipt'], 'AA')
        for ref in refs:
            incomplete = copy.deepcopy(audit)
            incomplete[-1]['references'] = [item for item in refs if item != ref]
            self.assertNotIn('settled_review', current([history, incomplete]))

    def test_delegated_delivery_and_reassigned_worker(self):
        work=[assignment('W',DESK,ROLE,0),claim('WC','W',ROLE,1,OLD),
              submitted('WS','W',ROLE,2,'WC',['work/SESSION.md']),
              event('revise','WR','W',DESK,3,reply_to='WS'),
              handoff('WH','W',DESK,PARENT,'assignee',4)]
        audit=[assignment('A',PARENT,NEXT,6,['W']),claim('AC','A',NEXT,7),
               submitted('AS','A',NEXT,8,'AC',['report'],['WS','WH',self.ref]),
               event('accept','AA','A',PARENT,9,reply_to='AS',references=['WH',self.ref])]
        # A separate accepted job is completion evidence for the old worker's wrap.
        done=[assignment('D',DESK,OLD,1),claim('DC','D',OLD,2),
              submitted('DS','D',OLD,3,'DC',['done']),event('accept','DA','D',DESK,4,reply_to='DS')]
        # The legitimately advanced row in main stays compatible with its earlier delivery.
        self.file.write_text(self.file.read_text().replace(self.new,self.new+' advanced'))
        self.git('add','SESSION.md');self.git('commit','-qm','advance status')
        self.git('push','-q','origin','main')
        self.file.write_text(self.file.read_text().replace('Other** — pending','Other** — more'))
        self.assertFalse(self.check(work,audit,done)['wrap_only'])  # old complete-file evidence is stale
        self.foreign = self.foreign_session_receipts()
        actual=self.check(work,audit,done)
        self.assertTrue(actual['wrap_only'],actual['reasons'])
        work[-1]['created_at'] = '2020-01-01T10:00:06Z'
        work[-1:-1] = [submitted('WS2', 'W', ROLE, 4, 'WC', ['work/SESSION.md']),
                       event('revise', 'WR2', 'W', DESK, 5, reply_to='WS2')]
        self.assertFalse(self.check(work, audit, done)['wrap_only'])
        audit[-2]['references'].append('WS2')
        self.assertTrue(self.check(work, audit, done)['wrap_only'])
        work.append(claim('WC2', 'W', PARENT, 12))
        self.assertTrue(self.check(work, audit, done)['wrap_only'])
        audit[-1]['references']=[self.ref]
        self.assertFalse(self.check(work,audit,done)['wrap_only'])

    def test_time_only_path_requires_separate_review_and_exact_bytes(self):
        source = self.repo/'owned-by-another.py'
        source.write_text('before\\n')
        self.git('add',source.name); self.git('commit','-qm','base source')
        base = self.git('rev-parse','HEAD').strip()
        def sha(data): return hashlib.sha256(data.encode()).hexdigest()
        target = 'after\\n'
        record = {'work': {'head_at_candidate':base, 'changes_against_worktree': {
            source.name:{'base_sha256':sha('before\\n'),'candidate_sha256':sha(target)}}}}
        (self.repo/'manifest.json').write_text(json.dumps(record))
        self.git('add','manifest.json'); self.git('commit','-qm','preserve exact scope')
        deposit='work@'+self.git('rev-parse','HEAD').strip()
        self.git('push','-q','origin','main')
        source.write_text(target);os.utime(source,(100,100))
        original=copy.deepcopy(self.residual)
        original[-2]['deliverables'].append(deposit);original[-1]['references'].append(deposit)
        newer=[assignment('N',PARENT,DESK,12,['F','FA',deposit+':report.md']),
               claim('NC','N',DESK,13),submitted('NS','N',DESK,14,'NC',['report']),
               event('accept','NA','N',PARENT,15,reply_to='NS',references=['FA',deposit+':manifest.json'])]
        newer[0]['summary']='対象は'+source.name+'、次の担当が照合する。'
        def ready():return self.check(self.probe,self.transfer,original,newer)['wrap_only']
        # 別担当の保全の受領は中身の所在を言うだけ = 作業ツリーに残る現物の処置の記録も要る
        # (conventions/multi-session-coordination.md#apply-with-commit、 台帳 = stale-worktree-changes.py)
        ledger_dir = tempfile.TemporaryDirectory()
        self.addCleanup(ledger_dir.cleanup)
        env = patch.dict(os.environ, {'STALE_WORKTREE_LEDGER': str(Path(ledger_dir.name)/'ledger.json')})
        env.start(); self.addCleanup(env.stop)
        self.assertFalse(ready())
        sw = runpy.run_path(str(Path(__file__).with_name('stale-worktree-changes.py')))
        sw['record'](sw['load_config'](), 'revert-ok', str(self.repo), source.name, ref=deposit)
        self.assertTrue(ready())
        original_scope = newer[0]['summary']
        for collision in ('other/'+source.name, source.name+'.bak'):
            newer[0]['summary'] = '対象は'+collision+'、以上。'
            self.assertFalse(ready())
        newer[0]['summary'] = original_scope
        source.write_text('later\\n');os.utime(source,(100,100))
        self.assertFalse(ready())
        source.write_text(target);os.utime(source,(100,100));source.chmod(0o755)
        self.assertFalse(ready())
        source.chmod(0o644)
        self.git('add',source.name);self.assertFalse(ready())
        self.git('reset','-q','HEAD','--',source.name)
        newer[-1]['references']=['FA']
        self.assertFalse(ready())

    def test_unreadable_history_and_ambiguous_parent_do_not_release(self):
        items=self.entries(self.probe,self.transfer,self.residual)
        items[1]['complete']=False
        self.assertTrue(G['board_links'](OLD,items,True)['unreadable'])
        other=[assignment('later',PARENT,OLD,12)]
        self.assertFalse(self.check(self.probe,self.transfer,self.residual,other)['wrap_only'])


class WrapRetry(unittest.TestCase):
    first = "10000001-1111-4222-8333-000000000001"
    second = "10000002-1111-4222-8333-000000000002"
    third = "10000003-1111-4222-8333-000000000003"
    request = "20261201T010000Z-codex-abc123"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.board = self.root / "board"
        self.board.mkdir()
        self.repo = self.root / "work"
        self.repo.mkdir()
        self.gate = {"root": str(self.board), "role": ROLE, "request": self.request}
        self.event = {"project": "example", "thread": "work", "request": self.request,
                      "how": ["actor"], "status": "accepted"}
        self.globals = G["judge"].__globals__
        env = patch.dict(os.environ, {"CODEX_THREAD_CLOSE_NOW": "900.75", "CODEX_THREAD_CLOSE_LOG":
                                      str(self.root / "wrap.jsonl"), "GIT_ALLOW_PROTOCOL": "file"})
        env.start()
        self.addCleanup(env.stop)

    def gate_item(self, code, **flags):
        shell = {"--root": str(self.board), "--agent": "codex", "--session": ROLE,
                 "--request": self.request} | flags
        command = shlex.join(["python3", str(G["board_engine_path"]()), "show",
                              *(v for kv in shell.items() for v in kv), "--sync", "--wrap-ready"])
        return {"type": "commandExecution", "command": "/bin/zsh -lc " + shlex.quote(command),
                "status": "completed", "exitCode": code}

    def turn(self, turn_id, started, *items):
        return {"id": turn_id, "status": "completed", "startedAt": started, "completedAt": started + 1,
                "items": [{"type": "userMessage", "content": "/wrap"}, *items]}

    def check(self, turns, **kwargs):
        options = {"git": [], "records": G["ledger_records"](OLD)} | kwargs
        result = G["judge"](OLD, {"cwd": str(self.repo), "turns": turns}, None,
                            {"requests": [self.event], "next": []}, **options)
        return dict(result, held=False, archived=False)

    def args(self, **kwargs):
        return SimpleNamespace(**({"thread": OLD, "retry_held": self.first, "prepare_desktop": False,
                                   "board_root": [str(self.board)], "evidence": None, "writer": "daemon",
                                   "model": "gpt-6.2-sol", "effort": "xhigh"} | kwargs))

    def daemon(self, *, reply=None, resume_error=False):
        channel = MagicMock()

        def call(method, _):
            if method == "thread/resume" and resume_error:
                raise RuntimeError("thread/resume refused before turn/start")
            return reply if method == "turn/start" else {}

        channel.call.side_effect = call
        launch = SimpleNamespace(CLIENT={}, codex_cli=lambda: None, daemon_socket=lambda **_: "fixture",
                                 WS=lambda _: channel)
        return channel, {"_launch_module": lambda: launch, "wrap_skill_path": lambda _: None}

    def test_completed_turn_with_failed_native_gate_cannot_archive(self):
        turn = self.turn(self.first, 100, self.gate_item(1), {"type": "agentMessage", "text": "finished"})
        settled = self.check([turn])
        self.assertEqual("gate_failed", settled["wrap"])
        self.assertFalse(settled["closable"])
        self.assertFalse(settled["wrap_only"])
        self.assertTrue(settled["wrap_retry"])
        self.assertEqual(self.gate, settled["wrap_attempt"]["gate"])

    def completed_readback_fixture(self):
        (self.board/'board.json').write_text('{"audience":"owner"}')
        (self.repo/'result').write_text('record')
        env=dict(os.environ,GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',
                 GIT_AUTHOR_NAME='Fixture',GIT_AUTHOR_EMAIL='test@example.invalid',
                 GIT_COMMITTER_NAME='Fixture',GIT_COMMITTER_EMAIL='test@example.invalid')
        def git(*args):
            return subprocess.check_output(['git','-C',str(self.repo),*args],env=env,text=True,stderr=subprocess.STDOUT).strip()
        git('init','-q','-b','main');git('init','-q','--bare',str(self.root/'remote.git'))
        git('add','result')
        git('commit','-qm','wrapped','-m','Agent-Session: codex:'+OLD+'\nAgent-Model: gpt-6.2-sol\nAgent-Effort: xhigh')
        git('remote','add','origin',str(self.root/'remote.git'));git('push','-qu','origin','main')
        delivery='work@'+git('rev-parse','HEAD')
        req=assignment(self.request,PARENT,ROLE,0)
        gate=[req,claim('claim',self.request,ROLE,1,OLD),submitted('submit',self.request,ROLE,2,'claim',['artifact']),
              event('accept','accepted',self.request,PARENT,3,reply_to='submit')]
        ops='20261201T020000Z-codex-bbb123'
        report=event('note','20261201T030000Z-codex-ccc123',ops,OLD,4,references=['accepted',delivery])
        report['created_at']='1970-01-01T00:03:20Z'
        ack=event('note','confirmed',ops,PARENT,5,reply_to=report['event_id'],references=[
                  G['COMPLETION_READBACK'],OLD,self.request,self.first,self.second,report['event_id'],delivery])
        ack['created_at']='1970-01-01T00:05:00Z'
        operations=[assignment(ops,NEXT,PARENT,0),claim('c',ops,PARENT,1),submitted('s',ops,PARENT,2,'c',['file']),
                    event('accept','a',ops,NEXT,3,reply_to='s'),report,ack]
        entries=[dict(root=self.board,dir=self.board/'events/work'/rid,events=e)
                 for rid,e in ((self.request,gate),(ops,operations))]
        turns=[self.turn(self.first,100,self.gate_item(1)),self.turn(self.second,200,self.gate_item(0))]
        sends=[]
        for t,prompt in zip(turns,['$wrap first request','$wrap checked new request']):
            ms=t['startedAt']*1000
            t['items'][0]={'type':'functionCallOutput','namespace':'codex_app','name':'send_message_to_thread',
                'startedAtMs':ms,'output':f'<codex_delegation>\n  <source_thread_id>{PARENT}</source_thread_id>\n  <input>{prompt}</input>\n</codex_delegation>'}
            sends.append(dict(type='mcpToolCall',server='codex_app',tool='send_message_to_thread',status='completed',
                              startedAtMs=ms-500,completedAtMs=ms-100,result={'isError':False},
                              arguments=dict(threadId=OLD,prompt=prompt,model='gpt-6.2-sol',thinking='xhigh')))
        def command(*args,output=''):
            return dict(type='commandExecution',status='completed',exitCode=0,
                        command=shlex.join(['python3',*map(str,args)]),aggregatedOutput=output)
        turns[-1]['items'] += [command(G['HERE']/'codex-app-launch.py','check-self','--model','gpt-6.2-sol','--effort','xhigh'),
            command(G['board_engine_path'](),'note','--root',self.board,'--agent','codex','--session',OLD,
                    '--request',ops,'--policy','ordinary',output='posted '+report['event_id'])]
        return dict(cwd=str(self.repo),turns=turns),entries,sends

    def test_native_completion_readback_keeps_failed_history_and_other_holds(self):
        child,entries,sends=self.completed_readback_fixture()
        def check(c,e,s,records=()):
            reader=lambda _: dict(turns=[dict(items=s)])
            bound=G['verified_wrap_turns'](OLD,c,reader)
            with patch('socket.gethostname',return_value='fixture'):
                proof=G['verified_completed_wrap'](OLD,c,records,e,bound,reader)
            return proof,bound
        proof,bound=check(child,entries,sends)
        self.assertIsNotNone(proof)
        self.assertEqual([self.first],proof['failed_turns'])
        links=dict(requests=[self.event],next=[],completed_wrap_readback=proof)
        passed=G['judge'](OLD,child,None,links,app_wrap_turns=bound)
        self.assertEqual('turn 2',passed['wrap'])
        self.assertTrue(passed['closable'])
        self.assertFalse(G['judge'](OLD,child,None,links,app_wrap_turns=bound,git=['pending'])['closable'])
        self.assertFalse(G['judge'](OLD,child,None,links,app_wrap_turns=bound,queued=1)['closable'])
        ordinary=copy.deepcopy(entries)
        mark=ordinary[-1]['events'][-1]
        ordinary[-1]['events'].append(dict(mark,event_id='status',reply_to=mark['event_id'],
                                      references=[G['COMPLETION_READBACK']+'/status',OLD,mark['event_id']]))
        self.assertIsNotNone(check(child,ordinary,sends)[0])
        controls=('missing note','wrong signer','wrong gate','wrong failure','wrong child','wrong model','wrong receipt',
                  'overlapping sends','duplicate send','missing model check','unfinished','later turn','retracted','unpublished',
                  'hold','pending reservation','duplicate turn','different host','another user input',
                  'failed check in successful turn','other-topic withdrawal')
        for failure in controls:
            with self.subTest(failure=failure):
                c,e,s=copy.deepcopy((child,entries,sends)); records=[]
                a=e[-1]['events'][-1];t=c['turns'][-1]
                if failure=='missing note':e[-1]['events'].pop()
                elif failure=='wrong signer':a['actor']['session_id']=NEXT
                elif failure=='wrong gate':t['items'][1]=self.gate_item(0,**{'--session':NEXT})
                elif failure=='wrong failure':a['references'][3]=self.third
                elif failure=='wrong child':s[-1]['arguments']['threadId']=NEXT
                elif failure=='wrong model':s[-1]['arguments']['model']='gpt-6.2-astra'
                elif failure=='wrong receipt':t['items'][-1]['aggregatedOutput']='delivery=pending'
                elif failure=='overlapping sends':s[-1]['startedAtMs']=99000
                elif failure=='duplicate send':s.append(copy.deepcopy(s[-1]))
                elif failure=='missing model check':t['items'].pop(-2)
                elif failure=='unfinished':t['completedAt']=None
                elif failure=='later turn':c['turns'].append(self.turn(self.third,400))
                elif failure=='retracted':e[-1]['events'].append(dict(a,event_id='stop',references=[],reply_to=a['event_id']))
                elif failure=='unpublished':
                    a['references'][-1]='work@'+'0'*40
                    e[-1]['events'][-2]['references'][-1]=a['references'][-1]
                elif failure=='hold':records=[dict(event='wrap_hold',turn=self.first)]
                elif failure=='pending reservation':records=[dict(event='wrap_retry_reserved',turn=self.first)]
                elif failure=='duplicate turn':c['turns'].insert(0,copy.deepcopy(c['turns'][0]))
                elif failure=='another user input':t['items'].append(dict(type='userMessage',content='wait for my update'))
                elif failure=='failed check in successful turn':t['items'].insert(1,self.gate_item(1))
                elif failure=='other-topic withdrawal':
                    e[0]['events'].append(event('note','withdrawal',self.request,PARENT,5,
                         references=[G['COMPLETION_READBACK']+'/withdraw',OLD,a['event_id']]))
                else:a['actor']['instance']='codex@other'
                self.assertIsNone(check(c,e,s,records)[0])

    def test_completed_wrap_requires_a_current_child_gate_and_current_confirmation(self):
        child,entries,sends=self.completed_readback_fixture()
        source=lambda _:dict(turns=[dict(items=sends)])
        bound=G['verified_wrap_turns'](OLD,child,source)
        def inspect(recheck):
            with patch.dict(G['current_completed_wrap'].__globals__,{'recheck_child_gate':recheck}), \
                    patch('socket.gethostname',return_value='fixture'):
                return G['current_completed_wrap'](OLD,child,[],[self.board],bound,source)
        self.assertIsNotNone(inspect(lambda *a,on_current: on_current(entries)))
        for reason in ('new work assigned under the role','unpublished claim','unverified board'):
            self.assertIsNone(inspect(lambda *a,on_current: reason))
        # The cached local note cannot stand in for a missing or withdrawn note on the published branch.
        fresh=copy.deepcopy(entries)
        fresh[-1]['events'].pop()
        self.assertIsNone(inspect(lambda *a,on_current: on_current(fresh)))
        self.assertIsNone(inspect(lambda *a,on_current: None))

    def test_missing_receipt_or_gate_resolution_is_a_hold(self):
        incoming = {"type": "functionCallOutput", "namespace": "codex_app", "name": "send_message_to_thread",
                    "output": f"<codex_delegation>\n  <source_thread_id>{PARENT}</source_thread_id>\n"
                              "  <input>$wrap\nfinish</input>\n</codex_delegation>"}
        unknown = self.turn(self.first, 100)
        unknown["items"][0] = incoming
        truncated = dict(unknown, items=[dict(incoming, output={"truncated": True})])
        for turn in [unknown, truncated, self.turn(self.first, 100, self.gate_item(None)),
                     self.turn(self.first, 100, self.gate_item(0, **{"--session": NEXT}))]:
            with self.subTest(turn=turn):
                status = self.check([turn])
                self.assertEqual("unverified", status["wrap"])
                self.assertFalse(status["wrap_retry"])
                self.assertFalse(status["wrap_only"])

    def test_explicit_parent_hold_and_pending_git_remain_distinct(self):
        turn = self.turn(self.first, 100, self.gate_item(0))
        normal = self.check([turn])
        self.assertTrue(normal["closable"])
        with patch.dict(self.globals, {"evaluate": lambda *a: normal}):
            self.assertEqual(0, G["cmd_hold_wrap"](self.args(turn=self.first)))
        held = self.check([turn])
        self.assertEqual("held", held["wrap"])
        self.assertFalse(held["wrap_retry"])
        self.assertEqual("held", self.check([turn, self.turn(self.second, 200, self.gate_item(0))])["wrap"])
        no_send = Mock()
        with patch.dict(self.globals, {"evaluate": lambda *a: held, "send_wrap": no_send}):
            self.assertEqual(1, G["cmd_wrap"](self.args()))
            self.assertEqual(1, G["cmd_wrap"](self.args(retry_held=None)))
        no_send.assert_not_called()
        delivery = self.check([turn], records=[], git=["repo: tracked delivery has not landed"])
        self.assertEqual("turn 1", delivery["wrap"])
        self.assertTrue(delivery["git_pending"])
        self.assertFalse(delivery["closable"])

    def test_only_one_retry_after_fresh_board_check_and_delivery_before_archive(self):
        old = self.turn(self.first, 100, self.gate_item(1))
        status = self.check([old])
        channel, transport = self.daemon(reply={"turn": {"id": self.second, "status": "inProgress"}})
        recheck = Mock(side_effect=["still held", None])
        with patch.dict(self.globals, transport | {"evaluate": lambda *a: status, "recheck_child_gate": recheck}):
            self.assertEqual(1, G["cmd_wrap"](self.args(retry_held=None)))
            self.assertEqual(1, G["cmd_wrap"](self.args(thread=NEXT)))
            self.assertEqual(1, G["cmd_wrap"](self.args()))
            channel.call.assert_not_called()
            self.assertEqual(0, G["cmd_wrap"](self.args()))
            self.assertEqual(1, G["cmd_wrap"](self.args()))
            self.assertEqual(2, recheck.call_count)
        (start,) = [entry.args[1] for entry in channel.call.call_args_list if entry.args[0] == "turn/start"]
        self.assertEqual(OLD, start["threadId"])
        prepared, acknowledged = G["ledger_records"](OLD)
        self.assertEqual(self.second, acknowledged["received_turn"])
        self.assertEqual(prepared["nonce"], acknowledged["nonce"])
        self.assertEqual("retry_pending", self.check([old])["wrap"])
        self.assertEqual("retry_pending", self.check([old, self.turn(self.second, 901)])["wrap"])
        received = self.turn(self.second, 900, self.gate_item(0))
        received["items"][0]["content"] = start["input"]
        self.assertEqual("retry_pending", self.check([old, self.turn(self.second, 900, self.gate_item(0))])["wrap"])
        self.assertEqual("retry_pending", self.check([old, dict(received, id=self.third)])["wrap"])
        self.assertEqual("retry_pending", self.check([old, received], records=[acknowledged, prepared])["wrap"])
        turns = [old, received]
        dirty = self.check(turns, git=["repo: Git delivery pending"])
        with patch.dict(self.globals, {"evaluate": lambda *a: dirty, "_reader_cls": Mock(
                side_effect=AssertionError("a held archive must not start the writer"))}):
            self.assertEqual(1, G["cmd_archive"](self.args()))
        status = self.check(turns)
        self.assertTrue(status["closable"])
        self.assertEqual("turn 2", status["wrap"])
        writer = MagicMock()
        with patch.dict(self.globals, {"evaluate": lambda *a: status, "_reader_cls": lambda: (None, writer),
                                       "state_rows": lambda _: [{"id": NEXT, "archived": True}]}):
            self.assertEqual(2, G["cmd_archive"](self.args()))
        with patch.dict(self.globals, {"evaluate": lambda *a: status, "_reader_cls": lambda: (None, writer),
                                       "state_rows": lambda _: [{"id": OLD, "archived": True}]}):
            self.assertEqual(0, G["cmd_archive"](self.args()))

    def test_daemon_refusal_before_start_keeps_reservation_despite_copied_input(self):
        old = self.turn(self.first, 100, self.gate_item(1))
        status = self.check([old])
        channel, transport = self.daemon(resume_error=True)
        with patch.dict(self.globals, transport | {"evaluate": lambda *a: status, "recheck_child_gate": lambda *a: None}):
            self.assertEqual(2, G["cmd_wrap"](self.args()))
            self.assertEqual(1, G["cmd_wrap"](self.args()))
        self.assertEqual(["initialize", "thread/resume"], [call.args[0] for call in channel.call.call_args_list])
        (reserved,) = G["ledger_records"](OLD)
        self.assertEqual("wrap_retry_reserved", reserved["event"])
        copy = self.turn(self.second, 901, self.gate_item(0))
        copy["items"][0]["content"] = G["RETRY_PROMPT_PREFIX"] + reserved["nonce"]
        bare_send_claim = {"event": "wrap_asked", "thread": OLD, "writer": "daemon",
                           "retry_of": self.first, "nonce": reserved["nonce"]}
        for records in ([reserved], [reserved, bare_send_claim]):
            with self.subTest(records=records):
                pending = self.check([old, copy], records=records)
                self.assertEqual("retry_pending", pending["wrap"])
                self.assertFalse(pending["wrap_retry"])
                writer = MagicMock()
                with patch.dict(self.globals, {"evaluate": lambda *a: pending, "_reader_cls": lambda: (None, writer)}):
                    self.assertEqual(1, G["cmd_archive"](self.args()))
                writer.assert_not_called()

    def test_daemon_start_without_native_turn_id_is_unconfirmed(self):
        for response in ({}, {"id": self.second}, {"turn": {"id": self.second[:8]}}):
            with self.subTest(response=response):
                channel, transport = self.daemon(reply=response)
                receipt = Mock()
                with patch.dict(self.globals, transport):
                    ok, message = G["send_wrap"](OLD, str(self.repo), "daemon", on_started=receipt)
                self.assertFalse(ok)
                self.assertIn("turn/start", message)
                self.assertIn("turn/start", [call.args[0] for call in channel.call.call_args_list])
                receipt.assert_not_called()

    def test_failed_gate_survives_a_turn_that_never_completed(self):
        old = self.turn(self.first, 100, self.gate_item(1))
        next_wrap = self.turn(self.second, 901)
        for status, ended in (("interrupted", 101), ("interrupted", None), ("failed", 101)):
            with self.subTest(status=status, ended=ended):
                interrupted = dict(old, status=status, completedAt=ended)
                state = self.check([interrupted, next_wrap])
                self.assertEqual("gate_failed", state["wrap"])
                self.assertEqual(self.first, state["wrap_attempt"]["turn"])
                writer = MagicMock()
                with patch.dict(self.globals, {"evaluate": lambda *a: state, "_reader_cls": lambda: (None, writer)}):
                    self.assertEqual(1, G["cmd_archive"](self.args()))
                writer.assert_not_called()

    def test_later_wrap_cannot_erase_the_failed_request_without_a_bound_retry(self):
        rejected = self.turn(self.first, 100, self.gate_item(1))
        later = [
            self.turn(self.second, 901, {"type": "agentMessage", "text": "wrapped"}),
            self.turn(self.second, 901, self.gate_item(0, **{"--request": "20261201T010000Z-codex-001122"})),
            self.turn(self.second, 901, self.gate_item(0)),
        ]
        for candidate in later:
            with self.subTest(candidate=candidate):
                blocked = self.check([rejected, candidate])
                self.assertEqual("gate_failed", blocked["wrap"])
                self.assertEqual(self.first, blocked["wrap_attempt"]["turn"])
                self.assertFalse(blocked["wrap_only"])
                self.assertTrue(blocked["wrap_retry"])
                writer = MagicMock()
                with patch.dict(self.globals, {"evaluate": lambda *a: blocked, "_reader_cls": lambda: (None, writer)}):
                    self.assertEqual(1, G["cmd_archive"](self.args()))
                writer.assert_not_called()

        unknown = self.turn(self.second, 901)
        unknown["items"] = [{"type": "functionCallOutput", "namespace": "codex_app",
                             "name": "send_message_to_thread", "output": {"truncated": True}}]
        blocked = self.check([rejected, unknown])
        self.assertFalse(blocked["closable"])
        self.assertFalse(blocked["wrap_retry"])

    def test_desktop_retry_requires_exact_app_receipt_after_reservation_anchor(self):
        blocked = dict(self.turn(self.first, 100, self.gate_item(1)), status="interrupted", completedAt=None)
        existing = self.turn(self.second, 900, self.gate_item(0))
        status = dict(self.check([blocked, existing]), held=True)
        no_send = Mock()
        with patch.dict(self.globals, {"evaluate": lambda *a: status, "send_wrap": no_send,
                                       "recheck_child_gate": lambda *a: None}), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(0, G["cmd_wrap"](self.args(prepare_desktop=True)))
            prepared = json.loads(output.getvalue())
            self.assertEqual(OLD, prepared["threadId"])
            self.assertEqual(1, G["cmd_wrap"](self.args(prepare_desktop=True)))
        no_send.assert_not_called()
        (record,) = G["ledger_records"](OLD)
        self.assertEqual(self.second, record["after"])
        prompt = prepared["prompt"]
        sent = {"type": "mcpToolCall", "server": "codex_app", "tool": "send_message_to_thread", "status": "completed",
                "arguments": {"threadId": OLD, "prompt": prompt}, "result": {"content": []},
                "startedAtMs": 900800, "completedAtMs": 900900}
        incoming = {"type": "functionCallOutput", "namespace": "codex_app", "name": "send_message_to_thread",
                    "startedAtMs": 900950, "output": f"<codex_delegation>\n  <source_thread_id>{PARENT}</source_thread_id>\n"
                                                    f"  <input>{prompt}</input>\n</codex_delegation>"}
        received = self.turn(self.third, 900, self.gate_item(0))
        received["items"][0] = incoming

        def read(turns, outgoing):
            attested = G["verified_wrap_turns"](OLD, {"turns": turns}, lambda _: {"turns": [{"items": outgoing}]})
            return self.check(turns, app_wrap_turns=attested)

        earlier = dict(received, id=self.second)
        direct = dict(received, items=[{"type": "userMessage", "content": prompt}, self.gate_item(0)])
        other_prompt = G["WRAP_TEXT"]
        second_incoming = dict(incoming, output=incoming["output"].replace(prompt, other_prompt))
        another_verified = dict(received, items=[*received["items"], second_incoming])
        another_sent = dict(sent, arguments={"threadId": OLD, "prompt": other_prompt})
        different_gate = dict(received, items=[incoming, self.gate_item(0, **{"--request": "20261201T010000Z-codex-001122"})])
        alternatives = [
            ([blocked, existing], []),
            ([blocked, earlier], [sent]),
            ([blocked, received], [sent]),
            ([blocked, existing, received], []),
            ([blocked, existing, direct], [sent]),
            ([blocked, existing, another_verified], [another_sent]),
            ([blocked, existing, different_gate], [sent]),
        ]
        for turns, outgoing in alternatives:
            with self.subTest(turns=turns, outgoing=outgoing):
                pending = read(turns, outgoing)
                self.assertEqual("retry_pending", pending["wrap"])
                writer = MagicMock()
                with patch.dict(self.globals, {"evaluate": lambda *a: pending, "_reader_cls": lambda: (None, writer)}):
                    self.assertEqual(1, G["cmd_archive"](self.args()))
                writer.assert_not_called()
        matching = read([blocked, existing, received], [sent])
        self.assertTrue(matching["closable"])
        self.assertEqual("turn 3", matching["wrap"])

    def test_history_change_during_recheck_prevents_reservation_and_send(self):
        old = self.turn(self.first, 100, self.gate_item(1))
        later = self.turn(self.second, 901, self.gate_item(0))
        snapshots = Mock(side_effect=[self.check([old]), self.check([old, later])])
        send = Mock()
        with patch.dict(self.globals, {"evaluate": snapshots, "recheck_child_gate": lambda *a: None,
                                       "send_wrap": send}):
            self.assertEqual(1, G["cmd_wrap"](self.args()))
        send.assert_not_called()
        self.assertEqual([], G["ledger_records"](OLD))

    def test_fresh_board_check_requires_pushed_acceptance_for_exact_native_id(self):
        remote = self.root / "upstream.git"
        config = {"board_format": 1, "audience": "owner", "encryption": "none"}
        git_env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                       GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                       GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")

        def git(*args):
            subprocess.run(["git", *args], check=True, cwd=self.board, env=git_env, capture_output=True)

        def write(row, n):
            row.update(thread_id="wrap-retry-fixture", project={"key": "work", "repo": None},
                       summary=row["kind"], touches=[], promoted_to=[], supersedes=[],
                       created_at=f"2026-12-01T01:00:{n:02d}Z")
            stamp = f"20261201T0100{n:02d}Z"
            path = self.board / "events/work" / row["thread_id"] / f"{stamp}--{row['event_id']}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(row))

        r = self.request
        c, sub, accepted = (f"20261201T0100{n:02d}Z-codex-00000{n}" for n in range(1, 4))
        git("init", "-q", "-b", "main")
        git("init", "-q", "--bare", str(remote))
        git("remote", "add", "origin", str(remote))
        (self.board / "board.json").write_text(json.dumps(config))
        write(assignment(r, PARENT, ROLE, 0), 0)
        write(claim(c, r, ROLE, 1, OLD), 1)
        write(submitted(sub, r, ROLE, 2, c, ["evidence"]), 2)
        git("add", "board.json", "events")
        git("commit", "-qm", "Submitted")
        git("push", "-qu", "origin", "main")
        with patch.dict(os.environ, {"AGENT_BOARD_CACHE_DIR": str(self.root / "cache")}), patch.dict(
            self.globals, {"all_ids": lambda: [OLD, NEXT]}
        ):
            rejected = G["recheck_child_gate"](OLD, self.gate, [self.board])
            self.assertIn("正式受領", rejected)
            write(event("accept", accepted, r, PARENT, 3, reply_to=sub, references=["evidence"]), 3)
            git("add", "events")
            git("commit", "-qm", "Accepted")
            self.assertIn("正式受領", G["recheck_child_gate"](OLD, self.gate, [self.board]))
            git("push", "-q", "origin", "main")
            self.assertIsNone(G["recheck_child_gate"](OLD, self.gate, [self.board]))
            self.assertIsNotNone(G["recheck_child_gate"](NEXT, self.gate, [self.board]))

    def test_unknown_daemon_result_cannot_send_twice(self):
        status = self.check([self.turn(self.first, 100, self.gate_item(1))])
        send = Mock(return_value=(False, "no receipt"))
        with patch.dict(self.globals, {"evaluate": lambda *a: status, "send_wrap": send,
                                       "recheck_child_gate": lambda *a: None}):
            self.assertEqual(2, G["cmd_wrap"](self.args()))
            self.assertEqual(1, G["cmd_wrap"](self.args()))
        send.assert_called_once()

    def test_same_turn_gate_recovery_and_conflicting_scope(self):
        passed = self.turn(self.first, 100, self.gate_item(1), self.gate_item(0))
        self.assertTrue(self.check([passed])["closable"])
        other = self.gate_item(0, **{"--request": "20261201T010000Z-codex-001122"})
        # One of two requests failed: the turn failed (it does not pass on the other request's answer).
        self.assertEqual("gate_failed", self.check([self.turn(self.first, 100, self.gate_item(1), other)])["wrap"])
        elsewhere = self.gate_item(0, **{"--session": "role-other-worker"})
        self.assertEqual("unverified", self.check([self.turn(self.first, 100, self.gate_item(0), elsewhere)])["wrap"])


    def test_live_work_owner_wait_and_git_are_not_retryable(self):
        failed = self.turn(self.first, 100, self.gate_item(1))
        active = dict(failed, status="inProgress", completedAt=None)
        question = self.turn(self.first, 100, self.gate_item(1),
                             {"type": "agentMessage", "questions": [{"text": "Waiting for owner"}]})
        for turn, kwargs in [(active, {}), (question, {}), (failed, {"git": ["push pending"]}),
                             (failed, {"queued": None}), (failed, {"queued": 1})]:
            with self.subTest(turn=turn, kwargs=kwargs):
                self.assertFalse(self.check([turn], **kwargs)["wrap_retry"])


class PlainWrap(unittest.TestCase):
    """A wrap with open work, and the wraps that were not counted (CONTRACT.md#codex-worker-wrap-readiness).
    Runs without the board engine beside this checkout (CI), unlike some WrapRetry tests."""
    first, second, request = WrapRetry.first, WrapRetry.second, WrapRetry.request
    setUp, gate_item, turn, check = WrapRetry.setUp, WrapRetry.gate_item, WrapRetry.turn, WrapRetry.check

    WORK = {"type": "commandExecution", "command": "python3 /x/scripts/codex-wrap-inventory.py 10000001",
            "status": "completed", "exitCode": 0}

    def test_open_work_does_not_stop_a_wrap_that_did_wrap_work(self):
        wrapped = self.turn(self.first, 100, self.gate_item(3), self.WORK, {"type": "agentMessage", "text": "wrapped"})
        state = self.check([wrapped])
        self.assertTrue(state["closable"], state["reasons"])
        self.assertEqual("turn 1", state["wrap"])
        for work in ({"type": "fileChange"}, dict(self.WORK, command="git -C /x commit -qm wrap"),
                     dict(self.WORK, command="python3 board.py note --summary '締めの記録: moved'")):
            with self.subTest(work=work):
                self.assertTrue(self.check([self.turn(self.first, 100, self.gate_item(3), work)])["closable"])

    def test_a_turn_that_only_read_the_check_is_not_a_wrap(self):
        for extra in ((), ({"type": "commandExecution", "command": "sed -n 1,40p conventions/closing-sweep.md",
                            "status": "completed", "exitCode": 0},)):
            with self.subTest(extra=extra):
                stopped = self.turn(self.first, 100, self.gate_item(3), *extra)
                state = self.check([stopped])
                self.assertFalse(state["closable"])
                self.assertEqual("missing", state["wrap"])
                self.assertTrue(state["wrap_only"])       # the parent may ask for the wrap
                self.assertNotIn("gate_failed", state["wrap"])
        later = self.turn(self.second, 200, self.gate_item(0))
        self.assertTrue(self.check([self.turn(self.first, 100, self.gate_item(3)), later])["closable"])

    def test_a_persons_bare_wrap_stopped_by_an_older_check_leaves_no_failure(self):
        stopped = self.turn(self.first, 100, self.gate_item(1))
        stopped["items"][0] = {"type": "userMessage", "content": "wrap"}
        state = self.check([stopped, self.turn(self.second, 200, self.gate_item(0))])
        self.assertTrue(state["closable"], state["reasons"])
        slash = self.turn(self.first, 100, self.gate_item(1))     # the short /wrap keeps the retry rule
        self.assertEqual("gate_failed", self.check([slash, self.turn(self.second, 200, self.gate_item(0))])["wrap"])

    def test_an_open_wrap_cut_off_before_its_end_is_not_finished(self):
        cut = dict(self.turn(self.first, 100, self.gate_item(3), {"type": "fileChange"}), status="interrupted",
                   completedAt=None)
        state = self.check([cut])
        self.assertFalse(state["closable"])
        self.assertEqual("unfinished", state["wrap"])

    def test_a_window_holding_two_requests_passes_only_when_both_pass(self):
        other = {"--request": "20261201T010000Z-codex-001122"}
        both = self.turn(self.first, 100, self.gate_item(0), self.gate_item(0, **other))
        self.assertTrue(self.check([both])["closable"])
        for codes, wrap in (((0, 3), "turn 1"), ((3, 1), "gate_failed"), ((1, 0), "gate_failed")):
            with self.subTest(codes=codes):
                turn = self.turn(self.first, 100, self.gate_item(codes[0]), self.gate_item(codes[1], **other), self.WORK)
                self.assertEqual(wrap, self.check([turn])["wrap"])

    def test_wrap_after_board_work_is_stale_and_others_receipts_are_not_work(self):
        wrap = self.turn(self.first, 100, self.gate_item(3), self.WORK)
        for command, stale in (("python3 /x/board.py accept --request r", True), ("python3 /x/board.py submit --request r", True),
                               ("python3 /x/board.py claim --request r", True), ("python3 /x/board.py note --summary x", False),
                               ("python3 /x/board.py show --request r --sync", False)):
            with self.subTest(command=command):
                later = self.turn(self.second, 200, dict(self.WORK, command=command))
                later["items"][0] = {"type": "userMessage", "content": "続けて"}
                state = self.check([wrap, later])
                self.assertEqual(stale, state["wrap"] == "stale", state["reasons"])


class WrapInput(unittest.TestCase):
    def test_the_wrap_request_is_read_with_any_spacing_and_the_bare_word(self):
        is_wrap = G["is_wrap_input"]
        text = G["WRAP_TEXT"]
        squeezed = text.replace("SESSION を 整え", "SESSION を整え") if "SESSION を 整え" in text else text.replace(" ", "", 1)
        self.assertNotEqual(text, squeezed)
        for typed, expected in ((text, True), (squeezed, True), (text + "\n", True), ("wrap", True), ("Wrap", True),
                                ("/wrap", True), ("$wrap", True), (text.replace("wrap skill", "wrap-close skill"), False),
                                ("「wrap」 と書いて", False), ("wrapper", False), ("wrap-close", False)):
            with self.subTest(typed=typed[:30]):
                self.assertEqual(expected, is_wrap({"content": [{"type": "text", "text": typed}]}))


if __name__=='__main__':
    unittest.main()
