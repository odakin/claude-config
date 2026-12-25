#!/usr/bin/env python3
"""window_names.py — read a window's name with the one part that makes it (the board's `window_name.py`).

The rule = conventions/multi-session-coordination.md#window-names. The maker lives with the board, in a checkout of
ai-collaboration next to this repository (env `WINDOW_NAME_PART` = another path). Without it (a machine or a CI checkout
with this repository alone), the old forms are still read: the tags in front of a name and the model at the end, in its
bracketed form or the old tail ` · <model> <effort>`, are dropped, so two names of the same work compare equal as with the
part (measured: a CI checkout without the part read an old name with its tail and missed the owner naming that window).
`--selftest`.
"""
import importlib.util
import os
import re
import sys

_HERE = os.path.dirname(os.path.realpath(__file__))
_PART = os.path.join(_HERE, '..', '..', '..', 'ai-collaboration', 'board', 'window_name.py')
_FRONT = re.compile(r'^\s*(?:\[[^\]]*\]\s*)+')
_END = re.compile(r'\s*\[(fable|opus|sonnet|haiku|sol|astra)\]\s*$', re.I)
_OLD_TAIL = re.compile(r'\s*[·・]\s*(?:claude-[\w.-]+|gpt-[\w.-]+|(?:fable|opus|sonnet|haiku|sol|astra)(?:\s*\d+(?:\.\d+)*)?)'
                       r'(?:\s+(?:low|medium|high|xhigh|max))?\s*$', re.I)
_loaded = {}


def part(path=None):
    """The board's module, or None when this machine has no such file or it does not load."""
    path = path or os.environ.get('WINDOW_NAME_PART') or _PART
    if path not in _loaded:
        _loaded[path] = None
        try:
            spec = importlib.util.spec_from_file_location('window_name', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _loaded[path] = mod
        except Exception:  # an absent or broken part must not stop a hook
            pass
    return _loaded[path]


def work_of(name):
    """The name without its tags and its model = what two names of the same work share."""
    p = part()
    return p.work_of(name) if p else ' '.join(_OLD_TAIL.sub('', _END.sub('', _FRONT.sub('', name or ''))).split())


def family_in(name):
    """The model family shown at the end of the name, or ''."""
    p = part()
    if p:
        return p.family_in(name)
    m = _END.search(name or '')
    return m.group(1).lower() if m else ''


def case_and_desk(name, settings=None):
    """The case and the desk of a standing window's name, ('', '') for any other name and without the maker. `settings` = the
    board's (`case_names`, `case_joints`): a case joined without の is read only with them. A maker older than the second
    table takes the name alone."""
    p = part()
    if not p:
        return '', ''
    if (settings or {}).get('case_joints'):
        try:
            return p.case_and_desk(name, settings)
        except TypeError:
            pass
    return p.case_and_desk(name)


def rename(name, model):
    """The name after the window changed to `model`, or '' when nothing can be said (no maker, or no known family)."""
    p = part()
    return p.rename(name, model) if p and p.family(model) and p.work_of(name) else ''


def selftest():
    bad = []

    def check(got, want, what):
        if got != want:
            bad.append(f'{what}: {got!r}, wanted {want!r}')

    new, old = '合成の依頼 A [opus]', '[local推奨] [model: opus xhigh] 合成の依頼 A'
    keep = os.environ.get('WINDOW_NAME_PART')
    os.environ['WINDOW_NAME_PART'] = os.path.join(_HERE, 'no-such-part.py')
    try:
        check((work_of(new), work_of(old)), ('合成の依頼 A',) * 2, 'without the maker: both forms give the work')
        tails = ('合成の依頼 A · opus xhigh', '合成の依頼 A · Fable 5.1 max', '[model: opus xhigh] 合成の依頼 A · gpt-6.2-sol xhigh')
        check([work_of(t) for t in tails], ['合成の依頼 A'] * 3, 'without the maker: the old tail ` · <model> <effort>` is dropped')
        check(work_of('式と表の直し · 2 回目'), '式と表の直し · 2 回目', 'without the maker: a tail that names no model stays')
        check((family_in(new), family_in(old), rename(new, 'fable')), ('opus', '', ''), 'without the maker: family and rename')
    finally:
        os.environ.pop('WINDOW_NAME_PART')
        if keep is not None:
            os.environ['WINDOW_NAME_PART'] = keep
    if part():
        check((work_of(old), work_of('合成の依頼 A · opus xhigh')), ('合成の依頼 A',) * 2, 'with the maker: old forms')
        check(rename('例の案件の検収所 [opus]', 'claude-fable-5-2'), '例の案件の検収所 [fable]', 'with the maker: rename')
        check(rename('例', 'unknown-model'), '', 'with the maker: an unknown model gives no name')
        tables = {'case_names': {'proj-b': 'なんでも例'}, 'case_joints': {'proj-b': ''}}
        check((case_and_desk('例の案件の検収所 [opus]', tables), case_and_desk('なんでも例検収所 [opus]', tables), case_and_desk('なんでも例検収所 [opus]')),
              (('例の案件', '検収所'), ('なんでも例', '検収所'), ('', '')), "with the maker: the case and the desk by the board's settings")
        doc = os.path.join(_HERE, '..', '..', 'conventions', 'multi-session-coordination.md')
        with open(doc, encoding='utf-8') as f:
            check(part().check_examples(f.read()), [], "the rule's table and the maker agree")
    print('\n'.join('FAIL ' + b for b in bad) or f'window_names selftest: ok{"" if part() else " (the maker is not on this machine)"}')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(selftest() if sys.argv[1:] == ['--selftest'] else 2)
