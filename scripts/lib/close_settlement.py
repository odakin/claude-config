"""Evidence for releasing one finished responsibility of a Codex worker.

The caller supplies the current board reducer. Without a validated receipt the
existing closing checks continue to hold the worker.
"""
import ast
import hashlib
import json
from datetime import datetime
from pathlib import Path
import re
import shlex
import subprocess

NATIVE = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
OID = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
ENTRY = re.compile(r'^- \*\*([^*\r\n]+)\*\*(?:\s|$)')
HANDOFF_RECEIPT_VERSION = 2

ROLE_RETIREMENT = 'standing-role-retirement/v1'
RETIREMENT_READBACK = ROLE_RETIREMENT + '/readback'
RETIREMENT_BOARD_READBACK = True


def disposition_still_confirmed(events, record, native, *, board_events=None):
    """A disposition signer's explicit readback carries no change of responsibility.

    In an earlier unlabelled reply, only the same native signer can attest what their
    own status report meant. Preserve both original records and all ordinary holds.
    """
    record_id = record['event_id']
    signer = record['actor']
    marker = [RETIREMENT_READBACK, native, record_id]
    observed = events if board_events is None else board_events

    def same_author_note(e):
        author = e.get('actor') or {}
        names = set(NATIVE.findall(str(author.get('task') or '')))
        return (e.get('kind') == 'note' and e.get('schema_version') == 2
                and e.get('source_policy') == 'ordinary' and NATIVE.fullmatch(signer['session_id'])
                and (not names or names == {signer['session_id']})
                and all(author.get(k) == signer.get(k) for k in ('agent','session_id','instance'))
                and all(e.get(k) == record.get(k) for k in ('project','thread_id','request_id'))
                and not any(e.get(k) for k in ('details','touches','supersedes','deliverables','target')))

    def challenged(event_id):
        return any(event_id in (e.get('supersedes') or [])
                   or ((e.get('references') or [])[:2] == [ROLE_RETIREMENT + '/withdraw', native]
                       and event_id in e['references'][2:]) for e in observed)

    if challenged(record_id):
        return False
    for reply in observed:
        if reply.get('reply_to') != record_id:
            continue
        if not same_author_note(reply) or reply['created_at'] <= record['created_at'] or challenged(reply['event_id']):
            return False
        refs = reply.get('references') or []
        if refs == marker:
            if any(e.get('reply_to') == reply['event_id'] for e in observed):
                return False
            continue
        if any(isinstance(ref, str) and ref.startswith(ROLE_RETIREMENT) for ref in refs):
            return False
        attestations = [e for e in events if e.get('reply_to') == reply['event_id']
                        and e.get('references') == [*marker, reply['event_id']]]
        if len(attestations) != 1:
            return False
        attestation = attestations[0]
        if (not same_author_note(attestation) or attestation['created_at'] <= reply['created_at']
                or challenged(attestation['event_id'])
                or any(e.get('reply_to') == attestation['event_id']
                       or (e is not attestation and e.get('reply_to') == reply['event_id']
                           and (not same_author_note(e) or e['created_at'] >= attestation['created_at']))
                       for e in observed)):
            return False
    return True


def retired_role_scopes(states, native, *, board_events=None):
    """Return individually acknowledged role-only obligations of a finished standing worker.

    states contains the current, valid workflows of one complete owner board. The original
    assignments, reviewers and state stay untouched; this is evidence for one native window.
    """
    if not NATIVE.fullmatch(native or ''):
        return {}
    def signer(e):
        a = (e or {}).get('actor') or {}
        return a.get('agent'),a.get('session_id'),a.get('instance')
    def agrees(e, sid):
        label = str(((e or {}).get('actor') or {}).get('task') or '')
        names = set(NATIVE.findall(label))
        prefix = re.match(r'^([0-9a-f]{8})(?![0-9a-z-])',label)
        return (not names or names == {sid}) and (not prefix or sid.startswith(prefix[1]))
    def stamp(e):
        return datetime.fromisoformat(e['created_at'].replace('Z','+00:00'))
    def old_window(e):
        a = signer(e)
        label = str(((e or {}).get('actor') or {}).get('task') or '')
        return a[0]=='codex' and (a[1]==native or native in NATIVE.findall(label)
                                  or re.match(re.escape(native[:8])+r'(?![0-9a-z-])',label))
    def in_scope(event, key):
        return (event.get('schema_version')==2 and event.get('source_policy')=='ordinary'
                and (event.get('project') or {}).get('key')==key[0] and event.get('thread_id')==key[1]
                and event.get('request_id')==key[2])
    def outstanding_old_action(history, old):
        offer = reserved = None
        for e in history:
            kind = e['kind']
            if (e.get('target') or {}).get('session_id') == native:
                return True
            if kind == 'note':
                pickup = (e.get('summary') or '').startswith('引き受けた:')
                if reserved and pickup:
                    return True
                if old_window(e):
                    if e.get('touches') or e.get('details') or (e.get('summary') or '').startswith('起動した:'):
                        return True
                    if pickup:
                        if not offer:
                            return True
                        reserved = offer
                continue
            if reserved:
                if (kind not in {'accept','revise'} or e.get('reply_to')!=reserved
                        or signer(e)!=old or not agrees(e,native)):
                    return True
                reserved = None
            if kind in {'claim','submit','blocker'} and old_window(e):
                return True
            offer = e['event_id'] if kind=='submit' else None
        return reserved is not None

    def confirmed_disposition(mode, item, witness, states, role):
        """Identify the current duty from formal state plus a corroborating source record."""
        key, state, request = item
        witness_key, witness_state, note = witness
        if note['kind'] != 'note' or not in_scope(note, witness_key) or key[0] != witness_key[0]:
            return False
        witness_history = states[witness_key][0]
        if any(e is not note and e['kind'] == 'note' and stamp(e) >= stamp(note)
               and (e.get('reply_to') == note['event_id'] or note['event_id'] in (e.get('supersedes') or []))
               for e in witness_history):
            return False
        assignee, reviewer = (state.get(k) or {} for k in ('assigned_to', 'reviewer'))
        claimant = state.get('claim') or {}
        author = signer(note)
        if author[0] == role['agent'] or author[0] not in ('claude', 'codex'):
            return False

        def active_desk(seat_key, seat):
            req = seat.get('request') or {}
            assigned = seat.get('assigned_to') or {}
            claimed = seat.get('claim') or {}
            return ('-standing-' in seat_key[1] and seat['status'] == 'working' and not seat.get('claim_expired')
                    and assigned == req.get('assignee') and assigned == seat.get('waiting_on')
                    and assigned == {'agent': author[0], 'session_id': role['session_id']}
                    and signer(claimed) == (author[0], role['session_id'], author[2])
                    and signer(req)[0] == author[0] and NATIVE.fullmatch(signer(req)[1] or '')
                    and signer(req)[2] == author[2] and (author[2] or '').startswith(author[0] + '@')
                    and (seat.get('reviewer') or {}).get('session_id') not in (native, role['session_id']))

        if mode == 'tracked-question':
            # The actual future reviewer stays on the ticket. An original-host conductor tracks its open question.
            origin_product, _, origin = signer(request)
            host = (author[2] or '').partition('@')[2]
            if (witness_key != key or state['status'] != 'requested' or claimant or state.get('submission')
                    or reviewer != role or state.get('waiting_on') != assignee
                    or not NATIVE.fullmatch(assignee.get('session_id') or '')
                    or not NATIVE.fullmatch(author[1] or '') or not agrees(note, author[1])
                    or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]*', host)
                    or origin not in (origin_product + '@' + host, host + '/' + origin_product.capitalize() + ' desktop')):
                return False
            if not any(k[0] == key[0] and active_desk(k, st) and signer(st['request']) == author
                       for k, (_, st) in states.items()):
                return False
            return any(e['kind'] == 'note' and e.get('request_id') == key[2] and signer(e) == author
                       and (e.get('summary') or '').startswith('引き受けた:') and stamp(e) < stamp(note)
                       for e in witness_history)

        if not active_desk(witness_key, witness_state):
            return False
        seat_claim = witness_state['claim']
        seat_request = witness_state['request']
        if stamp(note) <= stamp(seat_claim) or author not in (signer(seat_claim), signer(seat_request)):
            return False
        # A note can refer back to the claim in its references or by answering a question on that claim.
        if seat_claim['event_id'] not in (note.get('references') or []) and note.get('reply_to') != seat_claim['event_id']:
            questions = [e for e in witness_history if e.get('event_id') == note.get('reply_to')]
            if (len(questions) != 1 or questions[0]['kind'] != 'note'
                    or questions[0].get('reply_to') != seat_claim['event_id']
                    or not in_scope(questions[0], witness_key)
                    or not stamp(seat_claim) <= stamp(questions[0]) < stamp(note)):
                return False
        if mode == 'other-standing-claim':
            return witness_key == key
        if (mode != 'other-review-desk' or witness_key == key or author != signer(seat_claim)
                or state['status'] != 'working' or state.get('claim_expired') or not claimant
                or state.get('waiting_on') != assignee or reviewer != witness_state['assigned_to']
                or not NATIVE.fullmatch(assignee.get('session_id') or '')
                or signer(claimant)[:2] != (assignee.get('agent'), assignee['session_id'])
                or signer(request)[2] != str(signer(request)[0]) + '@' + author[2].partition('@')[2]
                or not agrees(claimant, assignee['session_id'])):
            return False
        moves = [e for e in states[key][0] if e.get('request_id') == key[2] and e['kind'] == 'handover'
                 and e.get('handover_role') == 'reviewer']
        return (bool(moves) and moves[-1].get('target') == reviewer
                and moves[-1]['event_id'] in (note.get('references') or [])
                and stamp(moves[-1]) < stamp(note))

    notes = [(key,events,state,e) for key,(events,state) in states.items() for e in events
             if e.get('kind') == 'note' and (e.get('references') or [])[:2] == [ROLE_RETIREMENT,native]]
    if not notes:
        return {}
    by_id = {}
    for key,(events,state) in states.items():
        for e in events:
            eid = e.get('event_id')
            if eid in by_id:
                return {}
            by_id[eid] = (key,state,e)
    result = {}
    for key,events,state,transfer in notes:
        refs = transfer['references']
        if (len(refs) < 8 or state['status']!='accepted' or '-standing-' not in key[1]
                or transfer.get('schema_version')!=2 or transfer.get('source_policy')!='ordinary'
                or transfer.get('thread_id')!=key[1] or (transfer.get('project') or {}).get('key')!=key[0]):
            continue
        req,claim,sub,acc = (state.get(k) or {} for k in ('request','claim','submission','review'))
        role = req.get('assignee') or {}
        old = signer(claim)
        reviewer = signer(acc)
        if (old[:2] != (role.get('agent'),role.get('session_id')) or old[0]!='codex'
                or not str(old[1]).startswith(('role-','resident-')) or not (old[2] or '').startswith('codex@')
                or str(claim.get('actor',{}).get('task','')).split()[:1] != [native] or not agrees(claim,native)
                or state.get('assigned_to') != role or not all(in_scope(e,key) for e in (req,claim,sub,acc))
                or reviewer[2] != str(reviewer[0])+'@'+old[2].partition('@')[2]
                or signer(sub) != old or not agrees(sub,native)
                or sub.get('reply_to') != claim.get('event_id') or acc.get('reply_to') != sub.get('event_id')
                or reviewer[:2] == old[:2] or (reviewer[0]=='codex'
                    and (not NATIVE.fullmatch(reviewer[1] or '') or reviewer[1]==native))
                or refs[2:5] != [claim.get('event_id'),sub.get('event_id'),acc.get('event_id')]
                or transfer.get('reply_to') != acc.get('event_id') or transfer.get('request_id') != key[2]
                or not stamp(acc) < stamp(transfer)):
            continue
        takeover = by_id.get(refs[5])
        confirmation = by_id.get(refs[6])
        if not takeover or not confirmation or takeover[0]!=confirmation[0]:
            continue
        tracking_key, tracking, pickup = takeover
        _, _, confirmed = confirmation
        successor = signer(transfer)
        if (tracking['status']!='accepted' or pickup['kind']!='note'
                or pickup.get('request_id')!=tracking['request']['event_id'] or not NATIVE.fullmatch(successor[1] or '')
                or not all(in_scope(e,tracking_key) for e in (pickup,tracking['request'],tracking['submission'],confirmed))
                or transfer.get('touches') or transfer.get('details') or not agrees(pickup,successor[1])
                or successor[1]==native or signer(pickup)!=successor or not agrees(transfer,successor[1])
                or successor[2] != str(successor[0])+'@'+old[2].partition('@')[2]
                or (tracking.get('review') or {}).get('event_id')!=confirmed['event_id']
                or confirmed.get('reply_to')!=(tracking.get('submission') or {}).get('event_id')
                or any(refs[5] not in (e.get('references') or []) for e in
                       (tracking['submission'],confirmed,sub,acc))
                or refs[6] not in (sub.get('references') or [])
                or not stamp(confirmed) <= stamp(sub) <= stamp(acc)):
            continue
        if any(e.get('kind')=='note' and e is not transfer and stamp(e)>=stamp(transfer)
               and (e.get('reply_to') in (acc['event_id'],transfer['event_id']) or ROLE_RETIREMENT in (e.get('references') or []))
               for e in events):
            continue
        # Rejoining a role is a new duty; include a role the old window may have reclaimed under a legacy short label.
        if any(st.get('claim') and st['status'] not in {'accepted','abandoned'} and
               signer(st['claim'])[:2]==old[:2] and agrees(st['claim'],native) and stamp(st['claim'])>=stamp(transfer)
               for _,st in states.values()):
            continue
        proof={'retired_native':native,'retired_role':role,'tracker':successor[1],'handoff':transfer['event_id']}
        entries = [(ref, proof, transfer) for ref in refs[7:]]
        # A distinct, independently corroborated disposition is not an expansion of the successor's custody.
        dispositions = [e for e in states[tracking_key][0] if e['kind'] == 'note'
                        and (e.get('references') or [])[:3] == [ROLE_RETIREMENT + '/dispositions', native, transfer['event_id']]
                        and e.get('reply_to') == confirmed['event_id']]
        if (len(dispositions) == 1 and NATIVE.fullmatch(signer(req)[1] or '')
                and signer(dispositions[0]) == signer(req) == signer(tracking['submission'])
                and signer(req)[1] not in (native, successor[1])):
            record = dispositions[0]
            if (in_scope(record, tracking_key) and agrees(record, signer(req)[1])
                    and not any(record.get(k) for k in ('touches','details','supersedes'))
                    and stamp(record) > stamp(transfer)
                    and board_events is not None
                    and disposition_still_confirmed(states[tracking_key][0], record, native, board_events=board_events)):
                for ref in record['references'][3:]:
                    fields = ref.split('/')
                    if len(fields) != 5:
                        continue
                    project, rid, generation, mode, evidence_id = fields
                    subject, witness = by_id.get(rid), by_id.get(evidence_id)
                    if (not subject or not witness or subject[0][0] != project or subject[0][2] != rid
                            or subject[2]['kind'] != 'request' or not stamp(witness[2]) < stamp(record)
                            or not confirmed_disposition(mode, subject, witness, states, role)):
                        continue
                    verified = dict(retired_native=native, retired_role=role, disposition=mode,
                                    witness=evidence_id, handoff=record['event_id'])
                    entries.append(('/'.join(fields[:3]), verified, record))
        for ref, scope_proof, attestation in entries:
            parts = ref.split('/')
            if len(parts)!=3:
                continue
            project, request_id, transition = parts
            item = by_id.get(request_id)
            if not item or item[0][0]!=project or item[0][2]!=request_id:
                continue
            k,st,request = item
            if request['kind']!='request' or st['status'] in {'accepted','abandoned'}:
                continue
            history=[e for e in states[k][0] if e.get('request_id')==request_id]
            chain=[e for e in history if e['kind']!='note']
            if (not chain or not all(in_scope(e,k) for e in chain) or chain[-1]['event_id']!=transition
                    or stamp(chain[-1])>=stamp(attestation)):
                continue
            current=[st.get(n) or {} for n in ('assigned_to','reviewer','waiting_on')]
            if not any(a.get('session_id')==role['session_id'] for a in current):
                continue
            if (signer(request)[1] in {native,role['session_id']} or any(a.get('session_id')==native for a in current)
                    or old_window(request) or (request.get('assignee') or {}).get('session_id')==native):
                continue
            if outstanding_old_action(history, old):
                continue
            claimant=st.get('claim') or {}
            a=signer(claimant)
            label=str((claimant.get('actor') or {}).get('task') or '')
            if a[0]=='codex' and (a[1]==native or native in label or re.match(re.escape(native[:8])+r'(?:-|\b)',label)
                                   or (a[1]==role['session_id'] and agrees(claimant,native))):
                continue
            result[k]=scope_proof
    return result


def corrected_unclaimed_request(events, state, native, lookup, product_of_reader='codex'):
    """Release only a reporting obligation. Neither ticket's recorded workflow or permissions change."""
    changes = [e for e in events if e['kind']!='note']
    if (state['errors'] or state['status'] != 'requested' or not NATIVE.fullmatch(native or '')
            or [e['kind'] for e in changes] != ['request', 'handover'] or events[-1]['kind'] != 'note'):
        return None
    original, handover = changes
    note = events[-1]
    def signer(event):
        person = event.get('actor') or {}
        return person.get('agent'), person.get('session_id'), person.get('instance')
    sender = signer(original)
    bad = state['reviewer']
    product, sep, real = (bad.get('session_id') or '').partition(':')
    assigned = original['assignee']
    owners = {(assigned['agent'],assigned['session_id']), sender[:2], (product,real)}
    if (not sep or product != bad.get('agent') or not NATIVE.fullmatch(real)
            or not NATIVE.fullmatch(sender[1] or '') or not NATIVE.fullmatch(assigned.get('session_id') or '')
            or (product_of_reader,native) not in owners or len(owners) != 3
            or not (sender[2] or '').startswith(str(sender[0])+'@') or not sender[2].partition('@')[2]
            or any(signer(e) != sender for e in events)
            or handover.get('handover_role') != 'reviewer' or handover.get('target') != bad
            or handover.get('reply_to') != original['event_id'] or note.get('reply_to') != original['event_id']
            or note.get('touches') or note.get('details') or len(note.get('references') or []) != 3
            or note['references'][0] != 'review-address-correction/v1'):
        return None
    other = lookup(note['references'][1])
    if not other:
        return None
    history, accepted = other
    new = accepted['request']
    envelope = {'event_id','request_id','thread_id','created_at','references'}
    def body(request):
        return {k:v for k,v in request.items() if k not in envelope and not k.startswith('_')}
    if (accepted['errors'] or accepted['status'] != 'accepted' or signer(new) != sender
            or not handover['created_at'] < new['created_at'] <= note['created_at']
            or new['event_id'] != note['references'][1] or new['thread_id'] == original['thread_id']
            or body(new) != body(original)
            or set(new.get('references') or []) != set(original.get('references') or []) | {original['event_id']}):
        return None
    who = {'agent':product, 'session_id':real}
    claim, offer, receipt = (accepted.get(k) or {} for k in ('claim','submission','review'))
    transfers = [e for e in history if e['kind']=='handover']
    if (len(transfers) != 1 or transfers[0].get('handover_role')!='reviewer'
            or transfers[0].get('target') != who or signer(transfers[0]) != sender
            or accepted['reviewer'] != who or accepted['assigned_to'] != assigned
            or signer(claim)[:2] != (assigned['agent'],assigned['session_id'])
            or signer(offer) != signer(claim) or offer.get('reply_to') != claim.get('event_id')
            or receipt.get('kind') != 'accept' or signer(receipt)[:2] != (product,real)
            or any(signer(e)[2] != str(signer(e)[0])+'@'+sender[2].partition('@')[2] for e in (claim,offer,receipt))
            or receipt.get('reply_to') != offer.get('event_id')
            or note['references'][2] != receipt.get('event_id')
            or not (receipt['created_at'] < note['created_at'] and transfers[0]['created_at'] <= claim['created_at'])):
        return None
    if not all(e.get('schema_version') == 2 and e.get('request_id') == req['event_id']
               and e.get('thread_id') == req['thread_id'] and e.get('project') == req.get('project')
               and e.get('source_policy') == 'ordinary' for group,req in ((events,original),(history,new)) for e in group):
        return None
    for e in (original,handover,note,new,transfers[0],claim,offer,receipt):
        label = str(e['actor'].get('task') or '')
        native_ids = set(NATIVE.findall(label))
        short = re.match(r'^([0-9a-f]{8})(?![0-9a-z-])',label)
        if (native_ids and native_ids != {signer(e)[1]}) or (short and not signer(e)[1].startswith(short[1])):
            return None
    return {'replacement':new['event_id'],'receipt':receipt['event_id'],'reviewer':real}


def actor(event):
    who = (event or {}).get('actor') or {}
    return who.get('session_id') if who.get('agent') == 'codex' else None


def receipt_for_worker(events, tid, reduce, now):
    """An independent receipt for a submission formally assigned and claimed by this native worker."""
    if not reduce or not NATIVE.fullmatch(tid):
        return None
    state = reduce(events, now)
    req, claim, sub, review = (state.get(k) or {} for k in ('request', 'claim', 'submission', 'review'))
    if (state['errors'] or state['status'] != 'accepted' or req.get('source_policy') != 'ordinary'
            or req.get('assignee') != {'agent': 'codex', 'session_id': tid}
            or actor(claim) != tid or actor(sub) != tid or actor(review) in (None, tid)
            or not NATIVE.fullmatch(actor(review)) or actor(req) == tid
            or review.get('reply_to') != sub.get('event_id') or sub.get('reply_to') != claim.get('event_id')):
        return None
    return req, sub, review


def historical_review(events, tid, receipts, handover_records, reduce, now):
    """A submitted item with a later reviewer handoff individually acknowledged by the new reviewer."""
    if not receipts or not reduce:
        return None
    state = reduce(events, now)
    req = state.get('request') or {}
    submission = state.get('submission') or {}
    reviewer = state.get('reviewer') or {}
    owner = reviewer.get('session_id') or ''
    if (state['errors'] or state['status'] != 'submitted' or state['waiting_on'] != reviewer
            or req.get('source_policy') != 'ordinary' or reviewer.get('agent') != 'codex'
            or not NATIVE.fullmatch(owner) or owner == tid):
        return None
    moves = [e for e in events if e.get('kind') == 'handover' and e.get('handover_role') == 'reviewer'
             and e.get('reply_to') == req.get('event_id')]
    if not moves:
        return None
    handoff = moves[-1]
    if handoff['target'] != reviewer or events.index(handoff) < events.index(submission):
        return None
    for settlement, _, receipt in receipts:
        if (handoff['event_id'] in settlement.get('references', []) and actor(receipt) == owner
                and handoff['created_at'] < settlement['created_at'] <= receipt['created_at']):
            for confirmation in receipt.get('references', []):
                triplet = handover_records.get(confirmation)
                if not triplet:
                    continue
                assignment, submitted, accepted = triplet
                if (actor(submitted) == owner and req['event_id'] in assignment.get('references', [])
                        and assignment['event_id'] in handoff.get('references', [])
                        and handoff['event_id'] in submitted.get('references', [])
                        and handoff['event_id'] in accepted.get('references', [])
                        and handoff['created_at'] <= submitted['created_at'] <= accepted['created_at']
                        and accepted['created_at'] <= receipt['created_at']):
                    return {'handover': handoff['event_id'], 'receipt': receipt['event_id'],
                            'confirmed': confirmation, 'reviewer': owner}
    return None


def reassigned_work(events, tid, cases, reduce, now):
    """An actual assignee handoff, individually acknowledged by the receiving native coordinator."""
    if not reduce:
        return None
    state = reduce(events, now)
    req = state.get('request') or {}
    target = state.get('assigned_to') or {}
    new = target.get('session_id') or ''
    if (state['errors'] or state['status'] not in {'requested', 'working', 'stale', 'submitted', 'revision', 'blocked',
                                                   'accepted', 'abandoned'}
            or req.get('source_policy') != 'ordinary' or target.get('agent') != 'codex'
            or not NATIVE.fullmatch(new) or new == tid or (state.get('reviewer') or {}).get('session_id') == tid):
        return None
    # A successor starting or finishing its own turn must not recreate the former claimant's duty.
    # Keep an unknown current claimant, or a formal turn newly addressed to the old native, pending.
    if (state.get('claim') and actor(state['claim']) != new) or (state.get('waiting_on') or {}).get('session_id') == tid:
        return None
    handoffs = [e for e in events if e.get('kind') == 'handover' and e.get('handover_role') == 'assignee']
    if not handoffs or handoffs[-1].get('target') != target:
        return None
    handoff = handoffs[-1]
    previous = reduce(events[:events.index(handoff)], now)
    claim = previous.get('claim') or {}
    offer = previous.get('submission') or {}
    if previous['errors'] or not claim:
        return None
    if not offer:
        return pre_submission_transfer(events, tid, state, previous, handoff, cases)
    if offer.get('reply_to') != claim['event_id'] or actor(offer) != actor(claim):
        return None
    native = re.findall(NATIVE.pattern, (claim.get('actor') or {}).get('task') or '')
    if actor(claim) != tid and not (actor(claim) and native == [tid]):
        return None
    for assignment, sub, accepted in cases:
        if (actor(accepted) != new or req['event_id'] not in assignment.get('references', [])
                or offer['event_id'] not in sub.get('references', [])
                or handoff['event_id'] not in sub.get('references', [])
                or handoff['event_id'] not in accepted.get('references', [])
                or not handoff['created_at'] < accepted['created_at']):
            continue
        proof = {'handover': handoff['event_id'], 'reviewer': new, 'receipt': accepted['event_id']}
        paths = offer.get('deliverables') or []
        project = (req.get('project') or {}).get('key')
        delivered = any(x == f'{project}/SESSION.md' for x in paths)
        return proof, ((assignment, sub, accepted) if delivered else None)
    return None


def pre_submission_transfer(events, tid, state, previous, handoff, cases):
    """Discharge an earlier assignment only. The successor still owns the open work and its Git delivery."""
    req, old = state['request'], previous['claim']
    new = state['assigned_to']['session_id']
    reviewer = state.get('reviewer') or {}
    if (not NATIVE.fullmatch(tid) or actor(old) != tid
            or previous.get('assigned_to') != {'agent': 'codex', 'session_id': tid}
            or not NATIVE.fullmatch(actor(req) or '') or actor(req) == tid
            or reviewer.get('agent') != 'codex' or not NATIVE.fullmatch(reviewer.get('session_id') or '')
            or state.get('waiting_on') not in (state['assigned_to'], reviewer)
            or actor(handoff) not in {actor(req), reviewer['session_id']}
            or handoff.get('reply_to') != req['event_id']):
        return None
    if any(e.get('schema_version') != 2 or e.get('source_policy') != 'ordinary'
           or e.get('request_id') != req['event_id'] or e.get('thread_id') != req['thread_id']
           or e.get('project') != req.get('project') or e['kind'] == 'submit' for e in events):
        return None
    host = old['actor'].get('instance') or ''
    if not host.startswith('codex@') or not host[6:] or not old['created_at'] < handoff['created_at']:
        return None
    references = {handoff['event_id']}
    if previous.get('blocker'):
        references.add(previous['blocker']['event_id'])
    pickup = state.get('claim') or {}
    if (actor(pickup) == new and not state.get('claim_expired') and state['status'] in {'working', 'blocked'}
            and pickup['actor'].get('instance') == host and handoff['created_at'] < pickup['created_at']
            and references.issubset(pickup.get('references') or [])):
        return {'handover': handoff['event_id'], 'reviewer': new, 'receipt': pickup['event_id']}, None
    # An open question can prevent a new claim. The successor may explicitly accept custody
    # in a separately reviewed ordinary request, retaining the old claim and open question by ID.
    references.add(old['event_id'])
    for audit, sub, accepted in cases:
        if (actor(accepted) == new and accepted['actor'].get('instance') == host
                and audit.get('project') == req.get('project') and req['event_id'] in audit.get('references', [])
                and handoff['created_at'] < audit['created_at'] and references.issubset(sub.get('references', []))
                and references.issubset(accepted.get('references', []))):
            return {'handover': handoff['event_id'], 'reviewer': new, 'receipt': accepted['event_id']}, None
    return None


def git(repo, *args):
    p = subprocess.run(['git', '--no-optional-locks', '-C', str(repo), *args],
                       capture_output=True, timeout=12, check=True)
    return p.stdout.decode('utf-8')


def one_key(diff, allow_entry_separator=False):
    """Return the key when every changed line belongs to the same uniquely named SESSION bullet."""
    keys = set()
    lines = diff.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(('+++ ', '--- ')):
            continue
        if line.startswith(('+', '-')):
            if allow_entry_separator and line == '+' and any(
                    other.startswith('+- **') for other in lines[max(0, i-1):i] + lines[i+1:i+2]):
                continue
            match = ENTRY.match(line[1:])
            if not match:
                return None
            keys.add(match[1])
    return keys.pop() if len(keys) == 1 else None


def proven_read_only(item):
    # Only literal operations whose effect is known are sufficient here. Do not infer
    # absence of a write from the lack of a filename in arbitrary shell code.
    return (item.get('command') or '').strip() in ('pwd', 'hostname', 'git status', 'git rev-parse HEAD')


def foreign_session_residual(repo, thread, tid, custody):
    """Account for the complete remaining bytes and any opaque shell activity by the old worker."""
    receipt = covered_time_hits(repo, ['SESSION.md'], custody, foreign_to=tid).get('SESSION.md')
    if not receipt:
        return None
    # A successful, native readback can retire uncertainty from earlier completed turns:
    # the index and the entire working file both held the published baseline at that point.
    # Compare complete tool output; a human note or the absence of a fileChange is not that observation.
    check = shlex.join(['git', '-C', str(repo), 'rev-parse', '--verify', ':SESSION.md']) + ' && ' + shlex.join(
        ['git', '-C', str(repo), 'hash-object', '--no-filters', '--', 'SESSION.md'])
    try:
        blob = git(repo, 'rev-parse', '--verify', 'HEAD:SESSION.md').strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None
    if not OID.fullmatch(blob):
        return None
    unknown = None
    clean = None
    for turn in thread.get('turns', ()):
        for item in turn.get('items', ()):
            if item.get('type') != 'commandExecution' or proven_read_only(item):
                continue
            start, end = turn.get('startedAt'), turn.get('completedAt')
            if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or not 0 < start <= end:
                return None
            if (item.get('command') == check and item.get('status') == 'completed'
                    and type(item.get('exitCode')) is int and item['exitCode'] == 0
                    and not item.get('truncated') and item.get('aggregatedOutput') == blob + '\n' + blob + '\n'):
                clean = start if clean is None else max(clean, start)
            else:
                unknown = end if unknown is None else max(unknown, end)
    return receipt if unknown is None or (clean is not None and clean > unknown) else None


def own_rows(thread, path, end):
    """Every observed file edit must have scoped hunks; older path-only events cannot release the file."""
    latest = {}
    for turn in thread.get('turns', []):
        for item in turn.get('items', []):
            kind = item.get('type')
            if kind != 'fileChange':
                continue
            changes = item.get('changes')
            if isinstance(changes, str):
                try:
                    changes = ast.literal_eval(changes)
                except (SyntaxError, ValueError, RecursionError):
                    return {}
            if not isinstance(changes, list):
                return {}
            for change in changes:
                if not isinstance(change, dict) or not change.get('path'):
                    return {}
                target = Path(change['path'])
                if not target.is_absolute():
                    target = Path(thread.get('cwd') or '.') / target
                if target.resolve() != path:
                    continue
                key = one_key(change.get('diff') or '', allow_entry_separator=True)
                if not key or not turn.get('completedAt') or float(turn['completedAt']) > end:
                    return {}
                added = [line[1:] for line in (change.get('diff') or '').splitlines()
                         if line.startswith('+- **') and (m := ENTRY.match(line[1:])) and m[1] == key]
                if len(added) != 1:
                    return {}
                latest[key] = added[0]
    return latest


def shared_row_delivered(repo, thread, tid, receipts, delegated=()):
    """Return the receipt only for a delivered row with the same bytes in HEAD, index and worktree."""
    path = repo / 'SESSION.md'
    if path.is_symlink() or not path.is_file() or not thread.get('cwd'):
        return None
    for item in [*receipts, *delegated]:
        _, sub, review = item
        if (sub.get('project') or {}).get('key') != repo.name:
            continue
        fields = sub.get('references' if item in delegated else 'deliverables') or []
        refs = set(fields) & set(review.get('references') or [])
        for ref in refs:
            name, _, commit = ref.partition('@')
            if name != repo.name or not OID.fullmatch(commit):
                continue
            try:
                if len(git(repo, 'rev-list', '--parents', '-1', commit).split()) != 2:
                    continue
                if git(repo, 'diff-tree', '--no-commit-id', '--name-only', '-r', commit).splitlines() != ['SESSION.md']:
                    continue
                trailers = git(repo, 'show', '-s', '--format=%(trailers:key=Agent-Session,valueonly)', commit)
                authors = trailers.strip().splitlines()
                if item in delegated:
                    if len(authors) != 1 or not re.fullmatch('codex:' + NATIVE.pattern, authors[0]):
                        continue
                elif authors != ['codex:' + tid]:
                    continue
                git(repo, 'merge-base', '--is-ancestor', commit, 'HEAD')
                git(repo, 'merge-base', '--is-ancestor', commit, '@{u}')
                delta = git(repo, 'diff', '--no-ext-diff', '--unified=0', commit+'^', commit, '--', 'SESSION.md')
                key = one_key(delta)
                end = datetime.fromisoformat(review['created_at'].replace('Z', '+00:00')).timestamp()
                owned = own_rows(thread, path.resolve(), end)
                if not key or set(owned) != {key}:
                    continue
                # Unmerged stages, mode transitions and a degraded/unreadable index retain the block.
                if git(repo, 'diff', '--summary', 'HEAD', '--', 'SESSION.md').strip() or git(
                        repo, 'diff', '--cached', '--summary', 'HEAD', '--', 'SESSION.md').strip():
                    continue
                versions = [git(repo, 'show', spec + ':SESSION.md') for spec in (commit, 'HEAD', '')]
                versions.append(path.read_bytes().decode('utf-8'))
                rows = [[line for line in text.splitlines(keepends=True)
                         if (m := ENTRY.match(line)) and m[1] == key] for text in versions]
                if (any(len(row) != 1 for row in rows) or rows[0][0].rstrip('\r\n') != owned[key]
                        or any(row != rows[1] for row in rows[2:])):
                    continue
                # A later committed change by another worker may legitimately advance the row.
                # Its current HEAD must itself be published, with matching index and working row.
                git(repo, 'merge-base', '--is-ancestor', 'HEAD', '@{u}')
                def surrounding(text, row):
                    lines = text.splitlines()
                    idx = lines.index(row.rstrip('\r\n'))
                    return (idx > 0 and lines[idx-1] == '', idx+1 < len(lines) and lines[idx+1] == '')
                if any(surrounding(text, row[0]) != surrounding(versions[1], rows[1][0])
                       for text, row in zip(versions[2:], rows[2:])):
                    continue
                if live_upstream(repo):
                    return review['event_id']
            except (OSError, UnicodeError, ValueError, subprocess.SubprocessError):
                continue
    return None

def live_upstream(repo):
    branch = git(repo, 'symbolic-ref', 'HEAD').strip()
    upstream = git(repo, 'for-each-ref', '--format=%(upstream:remotename)%09%(upstream:remoteref)', branch)
    remote, ref = upstream.strip().split('\t')
    if not ref.startswith('refs/heads/'):
        return False
    advertised = git(repo, 'ls-remote', '--exit-code', '--refs', remote, ref).strip().split('\t')
    return advertised == [git(repo, 'rev-parse', '@{u}').strip(), ref]


def custody_manifests(cases, tid):
    """An independently accepted custody audit names both the prior receipt and its committed manifest."""
    accepted = {receipt['event_id']: (req, sub, receipt) for req, sub, receipt in cases}
    result = []
    for req, sub, receipt in cases:
        refs = set(req.get('references', [])) & set(receipt.get('references', []))
        for earlier_id in refs & accepted.keys():
            prior, offered, recorded = accepted[earlier_id]
            if (actor(req) != actor(prior) or actor(req) == tid or actor(sub) in (tid, actor(offered))
                    or prior['event_id'] not in req.get('references', [])
                    or not recorded['created_at'] < req['created_at']):
                continue
            commits = set(offered.get('deliverables') or []) & set(recorded.get('references') or [])
            for link in receipt.get('references') or []:
                prefix, sep, path = link.partition(':')
                if sep and prefix in commits and Path(path).name == 'manifest.json':
                    result.append((req, receipt, prefix, path, actor(offered)))
    return result


def covered_time_hits(repo, paths, audits, *, foreign_to=None):
    """Resolve time-only suspicions with the exact base, index, bytes and mode already in another custody case."""
    others = {}
    for req, receipt, prefix, manifest_path, source_worker in audits:
        if foreign_to is not None and (
                not source_worker or foreign_to in (source_worker, actor(req), actor(receipt))):
            continue
        name, _, commit = prefix.partition('@')
        if name != repo.name or not OID.fullmatch(commit) or (req.get('project') or {}).get('key') != name:
            continue
        try:
            git(repo, 'merge-base', '--is-ancestor', commit, 'HEAD')
            if foreign_to is not None:
                # A matching file deposited by the worker under examination is not independent
                # authorship evidence for an outstanding edit to this shared file.
                author = git(repo, 'show', '-s', '--format=%(trailers:key=Agent-Session,valueonly)', commit)
                if author.strip().splitlines() != ['codex:' + source_worker]:
                    continue
            changed = git(repo, 'diff-tree', '--no-commit-id', '--name-only', '-r', commit).splitlines()
            if manifest_path not in changed:
                continue
            data = json.loads(git(repo, 'show', commit+':'+manifest_path))[name]
            base = data['head_at_candidate']
            if not OID.fullmatch(base):
                continue
            matches = []
            for rel in paths:
                target = repo / rel
                spec = data['changes_against_worktree'].get(rel)
                path_pattern = r'(?<![A-Za-z0-9_./-])' + re.escape(rel) + r'(?![A-Za-z0-9_./-])'
                if (not spec or not re.search(path_pattern, req.get('summary', ''))
                        or target.resolve() != target or not target.is_file()):
                    continue
                # A reviewed source snapshot cannot settle an unmerged index or a mode-only change.
                index = git(repo, 'ls-files', '--stage', '--', rel).splitlines()
                tree = git(repo, 'ls-tree', 'HEAD', '--', rel).splitlines()
                baseline = git(repo, 'ls-tree', base, '--', rel).splitlines()
                if len(index) != 1 or len(tree) != 1 or len(baseline) != 1:
                    continue
                mode, _, blob = tree[0].split('\t')[0].split()
                if (mode not in ('100644', '100755') or index[0].split('\t')[0].split() != [mode, blob, '0']
                        or baseline[0].split()[0] != mode or ('100755' if target.stat().st_mode & 0o111 else '100644') != mode):
                    continue
                head = git(repo, 'show', 'HEAD:'+rel).encode('utf-8')
                if (hashlib.sha256(head).hexdigest() == spec['base_sha256']
                        and hashlib.sha256(target.read_bytes()).hexdigest() == spec['candidate_sha256']):
                    matches.append(rel)
            if matches and live_upstream(repo):
                others.update(dict.fromkeys(matches, receipt['event_id']))
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            continue
    return others
