#!/usr/bin/env python3
"""当てる前の候補を固定する (基点からの git の形の差分と、 file ごとの基点・候補の SHA-256 と mode の一覧) と、 その一覧を基点から組み直して照らす・作業木か ref と照らす。 --selftest 内蔵。

別の窓に検収させる候補・本人の承認を待つ候補は、 中身で名指す (multi-session-coordination.md#frozen-candidate)。
3 つの command:

    frozen-candidate.py make  --repo <clone> --base <commit> --tree <候補の木> --out <dir> --name <名> <file>...
        基点を `git archive` で一時 dir に出し、 <候補の木> の同じ path の file を写して `git diff` で差分を作る。
        <dir>/<名>.patch と <dir>/<名>-manifest.json (key = repo の dir 名) を書く。 新規の file は基点の SHA-256 が null。
        候補の木に、 基点と違うのに <file> に挙げていない file が在れば、 stderr に ⚠️ で並べる (止めない = 他の窓の変更・
        生成物のこともある)。 check は一覧に在る file だけを照らすので、 挙げ忘れは check では見つからない。
    frozen-candidate.py check --repo <clone> --manifest <file> [--key <repo 名>]
        基点を出し直して基点の SHA-256 を照らし、 差分を `git apply` で当てて、 各 file の候補の SHA-256 と mode、
        差分の SHA-256 を照らす。 一致で ALL MATCH・終了値 0、 食い違いは MISMATCH・終了値 1。
    frozen-candidate.py live  --repo <clone> --manifest <file> --which base|candidate [--rev <ref>] [--key <repo 名>]
        作業木 (既定) か <ref> (例 origin/main) の各 file を一覧の基点か候補と照らす = 当てる前に本番が基点のままか、
        当てて push した後の中身が候補どおりかを見る。 基点の側では新規の file が無いこと、 mode は候補の側だけ見る。

一覧の書式は file ごとの base_sha256 / candidate_sha256 / mode と、 repo ごとの base / patch / patch_sha256
(素の unified diff の差分も `git apply` で当たる = 新規の file の mode は差分からは決まらず、 当てた後の権限で読む)。
manifest の path は相対でも絶対に直してから差分を開く (差分は一時 dir の中から当てる)。
"""
import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path


def sha(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def mode(path):
    return '100755' if os.stat(path).st_mode & stat.S_IXUSR else '100644'


def extract(repo, rev, dest):
    archive = subprocess.run(['git', '-C', str(repo), 'archive', rev], check=True, capture_output=True).stdout
    subprocess.run(['tar', '-x', '-C', str(dest)], input=archive, check=True)


def _git_env():
    return dict(os.environ, GIT_AUTHOR_NAME='frozen-candidate', GIT_AUTHOR_EMAIL='frozen-candidate@example.invalid',
                GIT_COMMITTER_NAME='frozen-candidate', GIT_COMMITTER_EMAIL='frozen-candidate@example.invalid',
                GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')


def unlisted(work, tree, files):
    """候補の木で基点 (<work> に出した版) と違うのに、 一覧 <files> に無い path。 [(path, '変更' | '新規' | '削除')]。
    木が git の作業木なら ignore した file は数えず、 削除も見る。 基点の一部だけを置いた dir なら、 無い file は数えない。"""
    work, tree = Path(work), Path(tree)
    is_repo = (tree / '.git').exists()

    def under(root):
        paths = (q.relative_to(root) for q in root.rglob('*') if q.is_file())
        return {str(r) for r in paths if r.parts[0] != '.git'}
    if is_repo:
        raw = subprocess.run(['git', '-C', str(tree), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
                             check=True, capture_output=True).stdout
        names = {os.fsdecode(n) for n in raw.split(b'\0') if n}
    else:
        names = under(tree)
    listed = {os.path.normpath(f) for f in files}
    found = []
    for n in sorted(names - listed):
        if not (tree / n).is_file():
            continue
        if not (work / n).is_file():
            found.append((n, '新規'))
        elif sha(work / n) != sha(tree / n) or mode(work / n) != mode(tree / n):
            found.append((n, '変更'))
    if is_repo:
        found += [(n, '削除') for n in sorted(under(work) - listed) if not os.path.lexists(tree / n)]
    return found


def make(repo, base, tree, out, name, files, warn=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    entry = {'base': subprocess.run(['git', '-C', str(repo), 'rev-parse', base], check=True, capture_output=True,
                                    text=True).stdout.strip(), 'files': {}}
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / 'w'
        work.mkdir()
        extract(repo, entry['base'], work)
        env = _git_env()

        def g(*a):
            return subprocess.run(['git', '-C', str(work), *a], check=True, capture_output=True, env=env).stdout
        g('init', '-q')
        g('add', '-A')
        g('commit', '-qm', 'base')
        left = unlisted(work, tree, files)
        if left:
            print(f'⚠️ 候補の木に、 基点と違うのに一覧に無い file が {len(left)} 件 (自分の変更なら挙げ直す): '
                  + ', '.join(f'{n} ({k})' for n, k in left[:20]) + (' …' if len(left) > 20 else ''),
                  file=warn or sys.stderr)
        for f in files:
            before = sha(work / f)
            (work / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(tree) / f, work / f)
            entry['files'][f] = {'base_sha256': before, 'candidate_sha256': sha(work / f), 'mode': mode(work / f)}
        g('add', '-A')
        patch = g('diff', '--cached', '--binary', '--full-index')
    (out / f'{name}.patch').write_bytes(patch)
    entry['patch'] = f'{name}.patch'
    entry['patch_sha256'] = hashlib.sha256(patch).hexdigest()
    manifest = out / f'{name}-manifest.json'
    data = json.loads(manifest.read_text()) if manifest.exists() else {}
    data[Path(repo).resolve().name] = entry
    manifest.write_text(json.dumps(data, indent=2) + '\n')
    return entry


def _entry(repo, manifest, key):
    manifest = Path(manifest).resolve()
    return manifest, json.loads(manifest.read_text())[key or Path(repo).resolve().name]


def check(repo, manifest, key=None, out=sys.stdout):
    manifest, entry = _entry(repo, manifest, key)
    patch = manifest.parent / entry['patch']
    bad = []
    if hashlib.sha256(patch.read_bytes()).hexdigest() != entry['patch_sha256']:
        bad.append('patch sha256')
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        extract(repo, entry['base'], work)
        for f, want in entry['files'].items():
            if sha(work / f) != want['base_sha256']:
                bad.append(f'{f}: base sha256')
        applied = subprocess.run(['git', 'apply', '--whitespace=nowarn', str(patch)], cwd=work,
                                 capture_output=True, text=True)
        if applied.returncode:
            bad.append('patch does not apply: ' + applied.stderr.strip()[:200])
        else:
            for f, want in entry['files'].items():
                got = (sha(work / f), mode(work / f) if (work / f).is_file() else None)
                ok = got == (want['candidate_sha256'], want['mode'])
                bad += [] if ok else [f'{f}: candidate {got}']
                print(f"{'OK ' if ok else 'BAD'} {f} {(got[0] or 'absent')[:12]} {got[1] or '-'}", file=out)
    print('ALL MATCH' if not bad else 'MISMATCH: ' + '; '.join(bad), file=out)
    return 1 if bad else 0


def live(repo, manifest, which, rev=None, key=None, out=sys.stdout):
    _, entry = _entry(repo, manifest, key)
    bad = 0
    for f, want in entry['files'].items():
        if rev:
            blob = subprocess.run(['git', '-C', str(repo), 'cat-file', 'blob', f'{rev}:{f}'], capture_output=True)
            tree = subprocess.run(['git', '-C', str(repo), 'ls-tree', rev, '--', f], capture_output=True, text=True)
            cur = hashlib.sha256(blob.stdout).hexdigest() if blob.returncode == 0 else None
            got_mode = tree.stdout.split()[0] if cur and tree.stdout.split() else None
        else:
            p = Path(repo) / f
            cur = sha(p)
            got_mode = mode(p) if cur else None
        target = want['base_sha256'] if which == 'base' else want['candidate_sha256']
        ok = cur == target and (which == 'base' or got_mode == want['mode'])
        bad += not ok
        print(f"{'OK ' if ok else 'BAD'} {f} {(cur or 'absent')[:16]} {got_mode or '-'}", file=out)
    print('ALL MATCH' if not bad else f'{bad} MISMATCH', file=out)
    return 1 if bad else 0


def _selftest():
    import io
    results = []

    def expect(label, cond):
        results.append(cond)
        print(('PASS ' if cond else 'FAIL ') + label)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        repo, tree, out = td / 'repo', td / 'tree', td / 'out'
        env = _git_env()

        def g(*a):
            return subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, env=env, text=True).stdout
        repo.mkdir()
        g('init', '-q', '-b', 'main')
        (repo / 'a.txt').write_text('one\n')
        (repo / 'run.sh').write_text('echo hi\n')
        (repo / 'run.sh').chmod(0o755)
        g('add', '-A')
        g('commit', '-qm', 'base')
        base = g('rev-parse', 'HEAD').strip()
        shutil.copytree(repo, tree, ignore=shutil.ignore_patterns('.git'))
        (tree / 'a.txt').write_text('two\n')
        (tree / 'sub').mkdir()
        (tree / 'sub' / 'new.txt').write_text('new\n')
        err = io.StringIO()
        entry = make(repo, base, tree, out, 'c', ['a.txt', 'sub/new.txt', 'run.sh'], warn=err)
        expect('make: a full list says nothing', err.getvalue() == '')
        make(repo, base, tree, td / 'out2', 'c', ['run.sh'], warn=err)
        expect('make: a changed and a new file left off the list are named',
               'a.txt (変更)' in err.getvalue() and 'sub/new.txt (新規)' in err.getvalue())
        part = td / 'part'
        part.mkdir()
        (part / 'a.txt').write_text('two\n')
        expect('unlisted: files absent from a partial tree are not counted', unlisted(repo, part, ['a.txt']) == [])
        clone = td / 'clone'
        subprocess.run(['git', 'clone', '-q', str(repo), str(clone)], check=True, capture_output=True, env=env)
        (clone / '.git' / 'info' / 'exclude').write_text('*.log\n')
        (clone / 'x.log').write_text('ignored\n')
        (clone / 'run.sh').unlink()
        expect('unlisted: in a git tree a deleted file counts and an ignored one does not',
               unlisted(repo, clone, []) == [('run.sh', '削除')])
        expect('make: new file has no base hash', entry['files']['sub/new.txt']['base_sha256'] is None)
        expect('make: executable mode kept', entry['files']['run.sh']['mode'] == '100755')
        sink = io.StringIO()
        expect('check: rebuilt candidate matches', check(repo, out / 'c-manifest.json', out=sink) == 0)
        cwd = os.getcwd()
        try:   # a manifest named by a relative path still finds its patch
            os.chdir(out)
            expect('check: relative manifest path', check(repo, 'c-manifest.json', out=sink) == 0)
        finally:
            os.chdir(cwd)
        expect('live: working tree is still the base', live(repo, out / 'c-manifest.json', 'base', out=sink) == 0)
        expect('live: working tree is not yet the candidate',
               live(repo, out / 'c-manifest.json', 'candidate', out=sink) == 1)
        subprocess.run(['git', 'apply', str(out / 'c.patch')], cwd=repo, check=True)
        expect('live: applied working tree is the candidate',
               live(repo, out / 'c-manifest.json', 'candidate', out=sink) == 0)
        expect('live --rev: HEAD is still the base', live(repo, out / 'c-manifest.json', 'base', rev='HEAD', out=sink) == 0)
        g('add', '-A')
        g('commit', '-qm', 'apply')
        expect('live --rev: committed HEAD is the candidate',
               live(repo, out / 'c-manifest.json', 'candidate', rev='HEAD', out=sink) == 0)
        data = json.loads((out / 'c-manifest.json').read_text())
        data['repo']['files']['a.txt']['candidate_sha256'] = '0' * 64
        (out / 'bad-manifest.json').write_text(json.dumps(data))
        expect('check: a wrong candidate hash is a mismatch', check(repo, out / 'bad-manifest.json', out=sink) == 1)
        (out / 'c.patch').write_bytes((out / 'c.patch').read_bytes() + b'\n')
        expect('check: a changed patch is a mismatch', check(repo, out / 'c-manifest.json', out=sink) == 1)
    print('selftest: all passed' if all(results) else 'selftest: FAILED')
    return 0 if all(results) else 1


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ['--selftest']:
        return _selftest()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('make')
    m.add_argument('--repo', required=True)
    m.add_argument('--base', required=True)
    m.add_argument('--tree', required=True)
    m.add_argument('--out', required=True)
    m.add_argument('--name', required=True)
    m.add_argument('files', nargs='+')
    c = sub.add_parser('check')
    c.add_argument('--repo', required=True)
    c.add_argument('--manifest', required=True)
    c.add_argument('--key')
    v = sub.add_parser('live')
    v.add_argument('--repo', required=True)
    v.add_argument('--manifest', required=True)
    v.add_argument('--which', choices=('base', 'candidate'), required=True)
    v.add_argument('--rev')
    v.add_argument('--key')
    a = ap.parse_args(argv)
    if a.cmd == 'make':
        print(json.dumps(make(a.repo, a.base, a.tree, a.out, a.name, a.files), indent=1))
        return 0
    if a.cmd == 'check':
        return check(a.repo, a.manifest, a.key)
    return live(a.repo, a.manifest, a.which, a.rev, a.key)


if __name__ == '__main__':
    sys.exit(main())
