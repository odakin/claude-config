#!/usr/bin/env python3
r"""Give the references of a latexdiff output that point at labels of the OLD version only the numbers they had there.

Why: when a figure, a table, an equation or a section is removed, the deleted text still says \ref{fig:x}, but
the label is gone from the diff (latexdiff-strip-dup-labels.py drops the labels of the deleted copy, and a
removed figure is commented out).  LaTeX then prints "??" in the struck-out text, and a reader of the diff
cannot tell which figure the old text meant.  The numbers are those of the old version, so they are read from
its .aux file, not guessed.

What it does: for every \ref, \eqref and \pageref whose label is not defined in DIFF.tex but is defined in the
.aux of the old version, the command is replaced by the old number ("(N)" for \eqref).  References that the diff
can resolve are not touched, also when the number has changed.  Labels known to neither version are listed and
left as they are.  \cref, \Cref and \autoref print a name together with the number; they are listed, not replaced.
Comments (latexdiff keeps deleted commands as "%DIFDELCMD < ...") neither define a label nor are edited.

The .aux: typeset the old version once (git archive REV | tar -x -C DIR, then latexmk there).  Files that the .aux
includes (\@input) are read as well.  A number may contain braces (appendix letters, \mathrm); it is copied.

Run it after latexdiff and its other fix-ups, before the diff is typeset (conventions/latex.md#latexdiff-old-refs).

Usage:
  python3 latexdiff-old-refs.py DIFF.tex OLD.aux              # in place; prints what was replaced
  python3 latexdiff-old-refs.py DIFF.tex OLD.aux --dry-run    # print only
  python3 latexdiff-old-refs.py --selftest
Exit status: 0 also when labels are left over (they are printed); 1 if a file cannot be read; 2 wrong arguments.
"""
import os
import re
import sys
import tempfile

_REF = re.compile(r'\\(ref|eqref|pageref)\s*\{([^{}]*)\}')
_NAMED = re.compile(r'\\(cref|Cref|autoref)\s*\{([^{}]*)\}')
_LABEL = re.compile(r'\\label\s*\{([^{}]*)\}')
_COMMENT = re.compile(r'(?<!\\)(?:\\\\)*%')


def split_comment(line):
    """(code, comment): the comment starts at the first % that is not escaped."""
    m = _COMMENT.search(line)
    if not m:
        return line, ''
    return line[:m.end() - 1], line[m.end() - 1:]


def _group(s, i):
    """The content of the brace group that starts at s[i], and the index after it."""
    if i >= len(s) or s[i] != '{':
        return None, i
    depth = 0
    for j in range(i, len(s)):
        if s[j] == '{':
            depth += 1
        elif s[j] == '}':
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    return None, i


def read_aux(path, seen=None):
    """{label: (number, page)} of an .aux file and of the files it includes."""
    seen = set() if seen is None else seen
    path = os.path.abspath(path)
    if path in seen:
        return {}
    seen.add(path)
    with open(path, encoding='utf-8', errors='replace') as f:
        s = f.read()
    out = {}
    for m in re.finditer(r'\\@input\s*\{([^{}]*)\}', s):
        sub = os.path.join(os.path.dirname(path), m.group(1))
        if os.path.exists(sub):
            out.update(read_aux(sub, seen))
    for m in re.finditer(r'\\newlabel(?=\{)', s):
        key, i = _group(s, m.end())
        body, _ = _group(s, i)
        if key is None or body is None or key.endswith('@cref'):
            continue
        number, j = _group(body, 0)
        page, _ = _group(body, j)
        if number is not None:
            out[key] = (number, page or '')
    return out


def convert(text, old):
    """(new text, {label: old number}, labels in neither version, named references left as they are)."""
    parts = [split_comment(line) for line in text.splitlines(keepends=True)]
    defined = {k for code, _ in parts for k in _LABEL.findall(code)}
    done, missing, named = {}, set(), set()

    def repl(m):
        cmd, key = m.group(1), m.group(2).strip()
        if key in defined:
            return m.group(0)
        if key not in old:
            missing.add(key)
            return m.group(0)
        number, page = old[key]
        done[key] = number
        if cmd == 'pageref':
            return page
        return '(' + number + ')' if cmd == 'eqref' else number

    out = []
    for code, comment in parts:
        for m in _NAMED.finditer(code):
            named.update(k.strip() for k in m.group(2).split(',') if k.strip() not in defined)
        out.append(_REF.sub(repl, code) + comment)
    return ''.join(out), done, missing, named


def selftest():
    aux = ('\\relax\n\\@input{sub.aux}\n'
           '\\newlabel{fig:gone}{{8}{31}{A caption with {braces}}{figure.caption.8}{}}\n'
           '\\newlabel{eq:gone}{{{\\bf A}.3}{12}{}{equation.A.3}{}}\n'
           '\\newlabel{fig:kept}{{2}{5}{}{figure.2}{}}\n'
           '\\newlabel{fig:gone@cref}{{[figure][8][]8}{[1][31][]31}}\n')
    sub = '\\newlabel{sec:sub}{{B}{40}{}{appendix.B}{}}\n'
    src = ('Fig.~\\DIFdel{\\ref{fig:gone} and Eq.~\\eqref{eq:gone}, page \\pageref{fig:gone}}.\n'
           'Fig.~\\ref{fig:kept} stays; App.~\\ref{sec:sub}; \\ref{fig:nowhere}; \\cref{fig:gone}.\n'
           '\\label{fig:kept} 5\\% of \\ref{fig:gone}\n'
           '%DIFDELCMD < \\label{fig:gone} \\ref{fig:gone}\n')
    ok = True
    with tempfile.TemporaryDirectory() as d:
        for name, s in (('old.aux', aux), ('sub.aux', sub)):
            with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
                f.write(s)
        old = read_aux(os.path.join(d, 'old.aux'))
    out, done, missing, named = convert(src, old)
    for name, cond in (
            ('number of a removed figure', 'Fig.~\\DIFdel{8 and' in out),
            ('eqref in parentheses, braces kept', 'Eq.~({\\bf A}.3)' in out),
            ('page of the old version', 'page 31}' in out),
            ('a label of the diff is not touched', 'Fig.~\\ref{fig:kept} stays' in out),
            ('label of an included aux', 'App.~B;' in out),
            ('unknown label is left and listed', '\\ref{fig:nowhere}' in out and missing == {'fig:nowhere'}),
            ('cref is left and listed', '\\cref{fig:gone}' in out and named == {'fig:gone'}),
            ('escaped percent is not a comment', '5\\% of 8' in out),
            ('a label in a comment does not count, and the comment is kept',
             out.endswith('%DIFDELCMD < \\label{fig:gone} \\ref{fig:gone}\n')),
            ('the list of replacements', done == {'fig:gone': '8', 'eq:gone': '{\\bf A}.3', 'sec:sub': 'B'})):
        if not cond:
            ok = False
            print('FAIL:', name)
    print('selftest', 'OK' if ok else 'FAIL')
    return 0 if ok else 1


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    dry = '--dry-run' in argv
    args = [a for a in argv if a != '--dry-run']
    if len(args) != 2 or any(a.startswith('-') for a in args):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with open(args[0], encoding='utf-8') as f:
            src = f.read()
        old = read_aux(args[1])
    except OSError as e:
        print(f'cannot read: {e}', file=sys.stderr)
        return 1
    out, done, missing, named = convert(src, old)
    if not dry:
        with open(args[0], 'w', encoding='utf-8') as f:
            f.write(out)
    print('references to labels of the old version only, replaced by the old numbers: '
          + (', '.join(f'{k} -> {v}' for k, v in sorted(done.items())) or 'none'))
    if missing:
        print('labels in neither version (left as they are): ' + ', '.join(sorted(missing)))
    if named:
        print('named references (cref, Cref, autoref) to labels that the diff does not define (left as they are): '
              + ', '.join(sorted(named)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
