"""Regression cases for a review handoff, worker reassignment and a delivered shared-file row."""
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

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


if __name__=='__main__':
    unittest.main()
