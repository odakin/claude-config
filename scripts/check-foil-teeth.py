#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""selftest の foil に歯があるかを、 修正の一部だけを外した mutant で確かめる (mutant ごとに、 落ちるはずの check が FAIL し、 残るはずの check は PASS のまま = foil が互いに独立) — mutant は対象 script の隣の `<name>.mutants.json` に宣言する。--selftest 内蔵。

一般則 = [`physics-verification-cycle.md#foil-teeth-per-fix-part`](../../ai-collaboration/conventions/physics-verification-cycle.md#foil-teeth-per-fix-part)
(ai-collaboration)。 修正を外した版を scratch の `sed` で作って selftest を回した結果は、 次に回す人が再現できない
(= 同じ doc の `#scratch-foil-not-bundled`)。 本 script は mutant を spec として repo に置き、 run-all-checks から毎回回す。

使い方:

    python3 check-foil-teeth.py scripts/apply-text-pairs.mutants.json
    python3 check-foil-teeth.py --all scripts          # DIR 直下の *.mutants.json を全部
    python3 check-foil-teeth.py --anchors-only --all scripts   # 試験を回さず、 各 old が target に 1 回だけ在るかだけを見る (1 秒)
    python3 check-foil-teeth.py --staged               # 今の repo で staged の file を target に持つ spec (と staged の spec) だけを、
                                                       # staged の中身で同じく照らす。 無ければ何も出さない
    (実測: 関数を足した直しが既存の行を繰り返し、 old が 2 か所に当たって、 その script の歯の検査が丸ごと止まった。
     自己試験は通るので、 CI が赤くなるか、 CI に無い dir の spec ではだれも気づかない)
    python3 check-foil-teeth.py --selftest

spec (JSON):

    {"_comment": "説明の 1 文目 (generate-tree.py が scripts/README.md に使う)",
     "target": "apply-text-pairs.py",               # spec の dir からの相対 path
     "run": "python3 {} --selftest",                 # {} = 写しの target、 cwd = 写しの dir、 {spec_dir} = spec の在る元の dir
                                                     # (test が別の dir に在るとき: "env LIBDIR=. bash {spec_dir}/../hooks/x.test.sh")
     "fail_marker": "[FAIL] ", "pass_marker": "[PASS] ",   # 省略時はこの 2 つ (行頭一致)
     "mutants": [
       {"name": "修正の何を外したか",
        "pairs": [["old", "new"]],                   # 各 old は target に正確に 1 回
        "expect_fail": ["FAIL するはずの check の label の部分文字列"],
        "expect_pass": ["PASS のまま残るはずの check の label の部分文字列"],   # 省略可
        "only_on": ["Darwin"],                       # 省略可 = その OS (platform.system()) でしか回らない check を当てる mutant。
                                                     # 他の OS では pair の照合だけをして [SKIP] (test 自身がその OS で check を飛ばすとき)
        "requires": ["{spec_dir}/../../x/engine.py"]}]}  # 省略可 = この path が全部在るときだけ回る check を当てる mutant
                                                     # (test が隣の repo の engine を読む check など)。 無い場所 (= その repo だけを
                                                     # checkout する CI) では pair の照合だけをして [SKIP]。 {spec_dir} は run と同じ

unittest の試験に当てるとき: `"run": "python3 <試験の file> -v <Class>.<test>"`、 `"fail_marker": "FAIL: "`、
`"pass_marker": "test_"`。 `-v` が出す試験名の行は通っても落ちても出るので基準の PASS 行になり、 落ちた版は
`FAIL: <試験名>` の行を出す (実測)。 例外で落ちた版の行は `ERROR: <試験名>` で、 この印では FAIL と数えない
(行頭一致で読むため) = 外した結果が assertion で落ちる形に mutant を作る。 外した版で値が None になる所 (立たなかった
印・呼ばれなかった mock) を `assertIn` の相手や `mock.call_args` で読む試験も例外で ERROR になる = 試験の側で
`(値 or '')` に倒し、 mock は `call_args` を読む前に `assertTrue(m.called)` を置く (実測)。 試験の file は target と同じ dir に置く
(写しは target の親 dir だけ)。

shell の試験が結果の行を字下げして出すとき (`  ✅ A1 …` / `  ❌ A1 …` のように行の頭に空白を置く形): 印にも同じ字下げを入れる
(`"pass_marker": "  ✅ "`)。 行頭一致なので、 字下げの無い印では基準の PASS 行が 1 本も数えられず、 どの label も
「label not found among the unmutated PASS lines」 の [SPEC] になる (実測)。 target を差し替える口は試験の側に置く
(例 = wrapper が本体の path を env で受け、 `"run": "env <NAME>={} bash {spec_dir}/<試験>.test.sh"`)。

selftest が target の dir からの相対 path で隣の repo・上の dir を読むとき: 写しの dir からはその path が見えず、
その読みに頼る check が基準で落ちて `[BASE-RED]` になり、 どの mutant も測れなくなる (実測)。 読む先を env で
渡せる作りなら `"run": "env <変数>={spec_dir}/<元の場所からの相対 path> python3 {} --selftest"` で元の場所を渡す
(mutant ごとの `requires` は mutant を飛ばすだけで、 基準の check は救わない)。

selftest に当てる mutant が試験を例外で止めると、 その後ろの check の行が出ず、 expect_pass が当たらない
(= 独立を測れない)。 外した版で値が無くなる所 (立たなかった・空の結果) を試験が読んで先へ進むなら、 試験の側で
既定の値に倒して後ろの check まで回す (実測)。

検査 (外れたら exit 1、 spec の誤りは exit 2):

| 何を | なぜ |
|---|---|
| mutant なしの写しが exit 0 かつ FAIL 行 0 | 基準が赤いと、 mutant の FAIL は何の証拠にもならない |
| expect_fail / expect_pass の各語が基準の PASS 行に在る | label の書き損じで「期待が何にも当たらない」 まま通るのを止める (exit 2) |
| 各 pair の old が target に正確に 1 回 | 修正の行が書き換わって mutant が当たらなくなったのを、 歯の問題と取り違えない (exit 2) |
| mutant で expect_fail の各語を含む FAIL 行が在る | foil に歯がある |
| mutant で expect_pass の各語が PASS 行に在り、 FAIL 行に無い | その check が前の foil の失敗に引きずられて落ちていない (= 独立) |
| mutant で exit 0 かつ FAIL 行 0 は `[NO-TEETH]` | どの foil も見ていない修正部分が在る |
| 最後の行は `[RESULT]` = 全部 KILLED か、 外れた mutant の名前 | 外れた mutant の行が前にあり、 後ろの `[KILLED]` の行だけを末尾で読むと見落とす (実測)。 pipe で終了値も落としやすい |
| spec を 2 つ以上回したら、 終わりに外れた spec を `✗ <spec>: <理由の 1 行>` で並べる | `--all` で先の spec が止まり、 後の spec が全部通ると、 末尾は `[KILLED]` の行だけになる = 末尾を読む見張りが理由を出せず、 label の古い spec が 1 本も回らないまま残った (実測) |

`--anchors-only` / `--staged` が見るのは pair の old だけ = 試験の見出しを言い直して expect_fail / expect_pass の label が古くなった
spec は、 commit の門を通る。 見出しを変えた turn に、 その spec を 1 回回す (実測: 門だけを見て通ったと読み、 spec が丸ごと止まった)。

mutant は並べて回す (同時数 = env `FOIL_TEETH_JOBS`、 既定 = CPU の数と 4 の小さい方、 1 = 1 本ずつ)。 写しが mutant ごとに別なので
判定は並べても変わらず、 行は宣言の順に、 終わった所から出す (全部を待って出すと、 時間切れで切られた回に何も残らない = 実測)。 集計検査の時間の 4 割弱がこの直列の待ちだった (実測)。 機械に 1 つしか無い物 (固定の
port・固定の path) を使う試験に当てる spec を書くときは、 先に試験の側をその物から外す。

写しは target の親 dir を丸ごと一時 dir に置く (同じ dir の module を import する selftest のため。 `.git` などは除く)。
target は最初に実体の path に解決する。 repo root を前提にする selftest は写しの上では回らない
(同じ制約 = [`apply-text-pairs.py`](apply-text-pairs.py) の docstring)。
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULT_FAIL = "[FAIL] "
DEFAULT_PASS = "[PASS] "
TIMEOUT = 300


class SpecError(Exception):
    pass


def load_spec(path: Path) -> dict:
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SpecError(f"{path}: cannot read JSON ({e})")
    if not isinstance(spec, dict):
        raise SpecError(f"{path}: top level must be an object")
    for key in ("target", "run", "mutants"):
        if key not in spec:
            raise SpecError(f"{path}: missing key {key!r}")
    if not isinstance(spec["mutants"], list) or not spec["mutants"]:
        raise SpecError(f"{path}: mutants must be a non-empty list")
    for i, m in enumerate(spec["mutants"], 1):
        if not isinstance(m, dict) or not all(k in m for k in ("name", "pairs", "expect_fail")):
            raise SpecError(f"{path}: mutant {i} needs name / pairs / expect_fail")
        pairs = m["pairs"]
        if not isinstance(pairs, list) or not pairs or not all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(s, str) for s in p) for p in pairs):
            raise SpecError(f"{path}: mutant {m['name']!r}: pairs must be a non-empty list of [old, new]")
        for key in ("expect_fail", "expect_pass"):
            v = m.get(key, [])
            if not isinstance(v, list) or not all(isinstance(s, str) and s for s in v):
                raise SpecError(f"{path}: mutant {m['name']!r}: {key} must be a list of non-empty strings")
        if not m["expect_fail"]:
            raise SpecError(f"{path}: mutant {m['name']!r}: expect_fail is empty (name what the mutant must kill)")
        oo = m.get("only_on")
        if oo is not None and (not isinstance(oo, list) or not oo or not all(isinstance(s, str) and s for s in oo)):
            raise SpecError(f"{path}: mutant {m['name']!r}: only_on must be a non-empty list of OS names (platform.system())")
        rq = m.get("requires")
        if rq is not None and (not isinstance(rq, list) or not rq or not all(isinstance(s, str) and s for s in rq)):
            raise SpecError(f"{path}: mutant {m['name']!r}: requires must be a non-empty list of paths")
    return spec


def runs_here(m: dict, system: str | None = None) -> bool:
    """mutant の only_on にこの OS が入っているか (only_on が無ければ常に True)。"""
    oo = m.get("only_on")
    return oo is None or (system or platform.system()) in oo


def missing_requires(m: dict, spec_dir: Path) -> list[str]:
    """mutant の requires のうち、 ここに無い path ({spec_dir} を展開した形)。 requires が無ければ空。"""
    paths = [s.replace("{spec_dir}", str(spec_dir)) for s in m.get("requires") or []]
    return [p for p in paths if not os.path.exists(p)]


def stopped_by_error(rc: int, lines: list[str]) -> str | None:
    """run が Python の例外で止まったなら、 その最後の行 (例外の型と文)。 止まっていなければ None。
    落ちるはずの label が出ないとき、 原因が foil の歯ではなく selftest の途中の error だと分かるようにする。"""
    if rc == 0 or not any(ln.startswith("Traceback (most recent call last):") for ln in lines):
        return None
    tail = [ln for ln in lines if ln.strip()]
    return tail[-1].strip() if tail else "?"


def mutate(text: str, pairs: list, name: str) -> str:
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            raise SpecError(f"mutant {name!r}: old matches {n} times in the target (must be exactly 1): {old[:60]!r}")
        text = text.replace(old, new, 1)
    return text


def run_copy(target: Path, text: str, cmd: str, timeout: int, spec_dir: Path | None = None) -> tuple[int, list[str]]:
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / (target.parent.name or "root")
        shutil.copytree(target.parent, dst, symlinks=True,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules"))
        copy = dst / target.name
        copy.write_text(text, encoding="utf-8")
        # {spec_dir} = spec の在る元の dir (写しではない)。 test が target とは別の dir に在るときに指す
        argv = [a.replace("{spec_dir}", str(spec_dir or target.parent)).replace("{}", str(copy))
                for a in shlex.split(cmd)]
        try:
            r = subprocess.run(argv, cwd=dst, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 124, [f"(timeout after {timeout}s)"]
        return r.returncode, (r.stdout + r.stderr).splitlines()


def jobs(env: dict | None = None) -> int:
    """同時に回す mutant の数。 FOIL_TEETH_JOBS が 1 以上の整数ならその値、 それ以外は CPU の数と 4 の小さい方。"""
    v = (os.environ if env is None else env).get("FOIL_TEETH_JOBS", "")
    return int(v) if v.isdigit() and int(v) >= 1 else min(4, os.cpu_count() or 1)


def anchor_drift(spec: dict, text: str) -> list[str]:
    """pair の old が target に正確に 1 回でない mutant の 1 行ずつ (試験は回さない)。"""
    out = []
    for m in spec["mutants"]:
        try:
            mutate(text, m["pairs"], m["name"])
        except SpecError as e:
            out.append(str(e))
    return out


def check_anchors(spec_path: Path, out=print, read=None) -> int:
    """--anchors-only: 0 = 全部の old が 1 回だけ在る / 2 = ずれ・spec の誤り。 read(path) = 中身の読み方 (既定 = 作業ツリー)。"""
    read = read or (lambda p: Path(p).read_text(encoding="utf-8"))
    try:
        spec = load_spec(spec_path)
        target = Path(os.path.realpath(spec_path.parent / spec["target"]))
        drift = anchor_drift(spec, read(target))
    except (SpecError, OSError, ValueError) as e:
        drift = [str(e)]
    for d in drift:
        out(f"[ANCHOR] {spec_path.name}: {d}")
    return 2 if drift else 0


def staged_specs(cwd: str = ".") -> tuple[list[Path], object]:
    """(specs, read): cwd の repo で、 staged の file を target に持つ spec と staged の spec。 read は index の中身を読む
    (git-crypt などの filter は通した形)。 index に無い file は作業ツリーから読む。"""
    def git(*a):
        return subprocess.run(["git", "-C", root, "-c", "core.quotePath=false", *a], capture_output=True)
    root = cwd
    top = git("rev-parse", "--show-toplevel")
    if top.returncode:
        return [], None
    root = os.path.realpath(top.stdout.decode().strip())
    names = lambda *a: {n for n in git(a[0], "-z", *a[1:]).stdout.decode("utf-8", "replace").split("\0") if n}  # noqa: E731
    staged = names("diff", "--cached", "--name-only", "--diff-filter=ACMR")

    def read(path) -> str:
        rel = os.path.relpath(os.path.realpath(path), root)
        r = git("cat-file", "--filters", ":" + rel)
        return r.stdout.decode("utf-8") if r.returncode == 0 else Path(path).read_text(encoding="utf-8")
    specs = []
    for n in sorted(names("ls-files", "--", "*.mutants.json")) if staged else []:
        p = Path(root) / n
        try:
            target = os.path.relpath(os.path.realpath(p.parent / json.loads(read(p))["target"]), root)
        except (OSError, ValueError, KeyError, TypeError):
            target = ""
        if n in staged or target in staged:
            specs.append(p)
    return specs, read


def check_spec(spec_path: Path, timeout: int = TIMEOUT, out=print, system: str | None = None) -> int:
    try:
        spec = load_spec(spec_path)
        target = Path(os.path.realpath(spec_path.parent / spec["target"]))
        if not target.is_file():
            raise SpecError(f"{spec_path}: target not found: {target}")
        base_text = target.read_text(encoding="utf-8")
        # pair の照合は全 OS で。 当たらない pair は全 mutant 分を集めて 1 回で出す = 1 本目で止めると、 target の書き換えで
        # 複数の old が同時に外れたとき、 直しては回すを本数だけ繰り返す (実測)
        mutants, drift = [], []
        for m in spec["mutants"]:
            try:
                mutants.append((m, mutate(base_text, m["pairs"], m["name"])))
            except SpecError as e:
                drift.append(e)
        if drift:
            for e in drift:
                out(f"[SPEC] {e}")
            return 2
    except SpecError as e:
        out(f"[SPEC] {e}")
        return 2
    here = system or platform.system()
    spec_dir = Path(os.path.realpath(spec_path.parent))
    kept = []
    for m, t in mutants:
        if not runs_here(m, here):
            out(f"[SKIP] {m['name']}: only on {', '.join(m['only_on'])} (this machine: {here})")
        elif missing_requires(m, spec_dir):
            out(f"[SKIP] {m['name']}: needs {', '.join(missing_requires(m, spec_dir))} (not here)")
        else:
            kept.append((m, t))
    mutants = kept
    if not mutants:
        return 0
    fail_marker = spec.get("fail_marker", DEFAULT_FAIL)
    pass_marker = spec.get("pass_marker", DEFAULT_PASS)

    rc, lines = run_copy(target, base_text, spec["run"], timeout, spec_dir)
    base_fails = [ln for ln in lines if ln.startswith(fail_marker)]
    if rc != 0 or base_fails:
        out(f"[BASE-RED] {target.name}: the unmutated copy exits {rc} with {len(base_fails)} FAIL line(s)")
        for ln in (base_fails or lines[-5:])[:8]:
            out("    " + ln)
        return 1
    base_passes = [ln for ln in lines if ln.startswith(pass_marker)]
    unknown = sorted({s for m, _ in mutants for s in m["expect_fail"] + m.get("expect_pass", [])
                      if not any(s in ln for ln in base_passes)})
    if unknown:
        for s in unknown:
            out(f"[SPEC] {spec_path.name}: label not found among the unmutated PASS lines: {s!r}")
        return 2
    out(f"[BASE] {target.name}: exit 0, {len(base_passes)} PASS / 0 FAIL")

    with ThreadPoolExecutor(max_workers=min(jobs(), len(mutants))) as pool:   # map は結果を宣言の順に返す
        problems = _verdicts(mutants, pool.map(lambda mt: run_copy(target, mt[1], spec["run"], timeout, spec_dir), mutants),
                             fail_marker, pass_marker, out)
    # The verdict as the last line: a reader of the tail saw only [KILLED] lines while an earlier mutant was UNEXPECTED
    # (measured), and the exit code is easy to drop in a pipe.
    if problems:
        out(f"[RESULT] {target.name}: {len(problems)} of {len(mutants)} mutant(s) not as expected: {', '.join(problems)}")
    else:
        out(f"[RESULT] {target.name}: all {len(mutants)} mutant(s) killed")
    return 1 if problems else 0


def _verdicts(mutants: list, runs, fail_marker: str, pass_marker: str, out) -> list[str]:
    """mutant ごとの判定の行を、 結果が届くたびに宣言の順で出し、 外れた mutant の名前を返す (runs は遅延の iterator)。"""
    problems = []
    for (m, _), (rc, lines) in zip(mutants, runs):
        fails = [ln for ln in lines if ln.startswith(fail_marker)]
        passes = [ln for ln in lines if ln.startswith(pass_marker)]
        missing_fail = [s for s in m["expect_fail"] if not any(s in ln for ln in fails)]
        broken_pass = [s for s in m.get("expect_pass", [])
                       if not any(s in ln for ln in passes) or any(s in ln for ln in fails)]
        survived = rc == 0 and not fails
        if survived or missing_fail or broken_pass:
            problems.append(m["name"])
            out(f"[{'NO-TEETH' if survived else 'UNEXPECTED'}] {m['name']}")
            for s in missing_fail:
                out(f"    expected FAIL not seen: {s!r}")
            for s in broken_pass:
                out(f"    expected to stay PASS but did not (a foil depends on another, or the check was not reached): {s!r}")
            err = stopped_by_error(rc, lines) if (missing_fail or broken_pass) else None
            if err:
                out(f"    selftest が途中で error で止まった (最後の行 = {err})")
            for ln in fails[:8]:
                out("      " + ln)
        else:
            kept = len(m.get("expect_pass", []))
            out(f"[KILLED] {m['name']}: {len(fails)} FAIL line(s), all {len(m['expect_fail'])} expected"
                + (f", {kept} kept PASS" if kept else ""))
    return problems


def why_red(lines: list[str]) -> str:
    """外れた spec の理由の 1 行 = 最初の [SPEC] / [BASE-RED]、 無ければ最後の行 ([RESULT])。"""
    return next((ln for ln in lines if ln.startswith(("[SPEC]", "[BASE-RED]"))), lines[-1] if lines else "(出力なし)")


TOOL = '''import sys
from helper import LOW


def clamp(x):
    if x < LOW:
        return LOW
    return x


def selftest():
    ok = True

    def check(label, cond):
        nonlocal ok
        print(("[PASS] " if cond else "[FAIL] ") + label)
        ok = ok and cond

    check("negative input is clamped to the floor  [foil]", clamp(-3) == LOW)
    check("positive input passes through", clamp(5) == 5)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(selftest())
'''


def selftest() -> int:
    ok = True

    def expect(label, cond):
        nonlocal ok
        print(f"[{'PASS' if cond else 'FAIL'}] {label}")
        ok = ok and cond

    with tempfile.TemporaryDirectory() as td:
        pkg = Path(td) / "pkg"
        pkg.mkdir()
        (pkg / "tool.py").write_text(TOOL, encoding="utf-8")
        (pkg / "helper.py").write_text("LOW = 0\n", encoding="utf-8")
        kill = {"name": "floor removed", "pairs": [["    if x < LOW:\n        return LOW\n", ""]],
                "expect_fail": ["clamped to the floor"], "expect_pass": ["passes through"]}

        def spec_file(name, mutants, **extra):
            p = pkg / f"{name}.mutants.json"
            p.write_text(json.dumps(dict({"_comment": "fixture.", "target": "tool.py",
                                          "run": "python3 {}", "mutants": mutants}, **extra)), encoding="utf-8")
            return p

        log: list[str] = []
        rc = check_spec(spec_file("good", [kill]), out=log.append)
        expect("a mutant that removes the fix is killed, the sibling check stays PASS (and the copy can import a "
               "sibling module)", rc == 0 and any(ln.startswith("[KILLED]") for ln in log))

        log.clear()
        (pkg / "runner.sh").write_text('python3 "$1"\n', encoding="utf-8")
        rc = check_spec(spec_file("viaspecdir", [kill], run="sh {spec_dir}/runner.sh {}"), out=log.append)
        expect("{spec_dir} in run points at the spec's own directory (a test that lives outside the copy can be run)",
               rc == 0 and any(ln.startswith("[KILLED]") for ln in log))
        (pkg / "viaspecdir.mutants.json").unlink()

        log.clear()
        cosmetic = {"name": "comment only", "pairs": [["    return x\n", "    return x  # note\n"]],
                    "expect_fail": ["clamped to the floor"]}
        rc = check_spec(spec_file("cosmetic", [cosmetic]), out=log.append)
        expect("a mutant that no check notices is reported as NO-TEETH (exit 1)",
               rc == 1 and any(ln.startswith("[NO-TEETH]") for ln in log))
        log.clear()
        rc = check_spec(spec_file("mixed", [cosmetic, kill]), out=log.append)
        expect("the last line names the mutant that was not as expected, after later [KILLED] lines (exit 1)",
               rc == 1 and log[-1].startswith("[RESULT]") and "comment only" in log[-1] and "1 of 2" in log[-1])
        (pkg / "mixed.mutants.json").unlink()
        log.clear()
        rc = check_spec(spec_file("good", [kill]), out=log.append)
        expect("all killed → the last line says so (exit 0)", rc == 0 and log[-1] == "[RESULT] tool.py: all 1 mutant(s) killed")

        log.clear()
        # 先に宣言した方を遅くする (2 本目の印が出るまで待つ) = 直列なら 1 本目が時間切れの文で落ち、 並べて回せば通る
        flag = Path(td) / "second-ran"
        wait = ("import os, time\n_end = time.time() + 20\nwhile not os.path.exists(%r):\n    assert time.time() < _end, 'alone'\n"
                "    time.sleep(0.05)\n" % str(flag))
        head = "import sys\nfrom helper import LOW\n"
        slow = dict(kill, name="declared first, finishes last", pairs=kill["pairs"] + [[head, head + wait]])
        fast = dict(kill, name="declared second", pairs=kill["pairs"] + [[head, head + "open(%r, 'w').close()\n" % str(flag)]])
        saved = os.environ.get("FOIL_TEETH_JOBS")
        os.environ["FOIL_TEETH_JOBS"] = "2"
        try:
            rc = check_spec(spec_file("order", [slow, fast]), out=log.append)
        finally:
            os.environ.pop("FOIL_TEETH_JOBS")
            if saved is not None:
                os.environ["FOIL_TEETH_JOBS"] = saved
        killed = [ln for ln in log if ln.startswith("[KILLED]")]
        expect("mutants run side by side, and their lines stay in the declared order",
               rc == 0 and len(killed) == 2 and "declared first" in killed[0] and "declared second" in killed[1])
        (pkg / "order.mutants.json").unlink()
        expect("FOIL_TEETH_JOBS sets how many run at once; 0, text or nothing falls back to the default",
               jobs({"FOIL_TEETH_JOBS": "1"}) == 1 and jobs({"FOIL_TEETH_JOBS": "7"}) == 7
               and jobs({"FOIL_TEETH_JOBS": "0"}) == jobs({"FOIL_TEETH_JOBS": "x"}) == jobs({}) >= 1)

        log.clear()
        both = {"name": "returns garbage", "pairs": [["def clamp(x):\n", "def clamp(x):\n    return -1\n"]],
                "expect_fail": ["clamped to the floor"], "expect_pass": ["passes through"]}
        rc = check_spec(spec_file("both", [both]), out=log.append)
        expect("a check expected to stay PASS but failing is reported (the independence half; exit 1)",
               rc == 1 and any("expected to stay PASS" in ln for ln in log))

        log.clear()
        rc = check_spec(spec_file("absent", [dict(kill, pairs=[["no such line\n", ""]])]), out=log.append)
        expect("a pair that no longer matches the target is a spec error (exit 2), not a teeth verdict",
               rc == 2 and any("matches 0 times" in ln for ln in log))
        log.clear()
        drift2 = [dict(kill, name="first drift", pairs=[["no such line\n", ""]]), kill,
                  dict(kill, name="second drift", pairs=[["    return x\n", "    return x\n"], ["no other line\n", ""]])]
        rc = check_spec(spec_file("absent2", drift2), out=log.append)
        expect("every mutant whose pair no longer matches is listed in one run (not only the first), and nothing runs (exit 2)",
               rc == 2 and sum(ln.startswith("[SPEC]") for ln in log) == 2 and any("first drift" in ln for ln in log)
               and any("second drift" in ln for ln in log) and not any(ln.startswith("[BASE]") for ln in log))
        (pkg / "absent2.mutants.json").unlink()

        log.clear()
        rc = check_spec(spec_file("typo", [dict(kill, expect_fail=["clamped to teh floor"])]), out=log.append)
        expect("a label that matches no PASS line of the unmutated run is a spec error (exit 2)",
               rc == 2 and any("label not found" in ln for ln in log))

        log.clear()
        elsewhere = dict(kill, expect_fail=["only on another OS"], only_on=["NoSuchOS"])
        rc = check_spec(spec_file("onlyon", [kill, elsewhere]), out=log.append)
        expect("a mutant with only_on for another OS is [SKIP] here: its labels are not required, the rest still run",
               rc == 0 and any(ln.startswith("[SKIP]") for ln in log) and any(ln.startswith("[KILLED]") for ln in log))
        log.clear()
        rc = check_spec(spec_file("onlyon-drift", [dict(elsewhere, pairs=[["no such line\n", ""]])]), out=log.append)
        expect("a skipped mutant whose pair no longer matches is still a spec error (exit 2)",
               rc == 2 and any("matches 0 times" in ln for ln in log))
        log.clear()
        rc = check_spec(spec_file("onlyon-here", [dict(kill, only_on=["NoSuchOS"])]), out=log.append, system="NoSuchOS")
        expect("on the OS it names, an only_on mutant runs as usual",
               rc == 0 and any(ln.startswith("[KILLED]") for ln in log))

        log.clear()
        absent_engine = dict(kill, expect_fail=["only with the engine"], requires=["{spec_dir}/no-such-engine.py"])
        rc = check_spec(spec_file("requires", [kill, absent_engine]), out=log.append)
        expect("a mutant whose requires path is absent is [SKIP] here: its labels are not required, the rest still run",
               rc == 0 and any(ln.startswith("[SKIP]") and "no-such-engine.py" in ln for ln in log)
               and any(ln.startswith("[KILLED]") for ln in log))
        log.clear()
        rc = check_spec(spec_file("requires-drift", [dict(absent_engine, pairs=[["no such line\n", ""]])]),
                        out=log.append)
        expect("a mutant skipped for a missing path whose pair no longer matches is still a spec error (exit 2)",
               rc == 2 and any("matches 0 times" in ln for ln in log))
        log.clear()
        rc = check_spec(spec_file("requires-here", [dict(kill, requires=["{spec_dir}/helper.py"])]), out=log.append)
        expect("with every requires path present ({spec_dir} expanded), the mutant runs as usual",
               rc == 0 and any(ln.startswith("[KILLED]") for ln in log))
        for p in pkg.glob("requires*.mutants.json"):
            p.unlink()

        log.clear()
        boom = {"name": "raises", "pairs": [["def clamp(x):\n", "def clamp(x):\n    raise RuntimeError('boom')\n"]],
                "expect_fail": ["clamped to the floor"]}
        rc = check_spec(spec_file("boom", [boom]), out=log.append)
        expect("a mutant run that stops on a Python exception says so under [UNEXPECTED] (the verdict stays exit 1)",
               rc == 1 and any(ln.startswith("[UNEXPECTED]") for ln in log)
               and any("error で止まった" in ln and "RuntimeError: boom" in ln for ln in log))
        log.clear()
        rc = check_spec(spec_file("both-noerror", [both]), out=log.append)
        expect("foil: a mutant that fails without an exception gets no error note",
               rc == 1 and not any("error で止まった" in ln for ln in log))
        for p in pkg.glob("both-noerror.mutants.json"):
            p.unlink()
        (pkg / "boom.mutants.json").unlink()

        log.clear()
        (pkg / "helper.py").write_text("LOW = 10\n", encoding="utf-8")
        rc = check_spec(spec_file("red", [kill]), out=log.append)
        expect("a red baseline stops before any mutant runs (exit 1)",
               rc == 1 and any(ln.startswith("[BASE-RED]") for ln in log)
               and not any(ln.startswith("[KILLED]") for ln in log))
        (pkg / "helper.py").write_text("LOW = 0\n", encoding="utf-8")

        other = Path(td) / "elsewhere"
        other.mkdir()
        for p in pkg.glob("*.mutants.json"):
            if p.name != "good.mutants.json":
                p.unlink()
        me = os.path.abspath(__file__)
        r = subprocess.run([sys.executable, me, "--all", os.path.relpath(pkg, other)], cwd=other,
                           capture_output=True, text=True)
        expect("CLI --all with a DIR relative to another cwd finds the spec and exits 0",
               r.returncode == 0 and "[KILLED] floor removed" in r.stdout)
        spec_file("a-stale", [dict(kill, expect_fail=["clamped to teh floor"])])   # 名の順で good より先に回る
        r = subprocess.run([sys.executable, me, "--all", str(pkg)], capture_output=True, text=True)
        tail = r.stdout.splitlines()
        expect("--all: a spec that stops before a green one is named with its reason in the last line (exit 2)",
               r.returncode == 2 and tail[-1].startswith("✗ a-stale.mutants.json: [SPEC]") and "teh floor" in tail[-1]
               and any(ln.startswith("[KILLED]") for ln in tail))
        (pkg / "a-stale.mutants.json").unlink()
        gate, seen = Path(td) / "gate", []
        late = dict(kill, name="waits for the first line", pairs=kill["pairs"] + [[head, head + (
            "import os, time\n_end = time.time() + 20\nwhile not os.path.exists(%r):\n    assert time.time() < _end, 'no line'\n"
            "    time.sleep(0.05)\n" % str(gate))]])

        def note(ln):
            seen.append(ln)
            if ln.startswith("[KILLED]"):
                gate.touch()
        rc = check_spec(spec_file("stream", [kill, late]), out=note)
        expect("a mutant's line comes out while a later mutant is still running", rc == 0 and len(seen) == 4)
        (pkg / "stream.mutants.json").unlink()
        r = subprocess.run([sys.executable, me], capture_output=True, text=True)
        expect("CLI with no spec is an error", r.returncode != 0)
        # --anchors-only / --staged: the pair check alone
        repo = Path(td) / "anchors"
        repo.mkdir()
        g = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)  # noqa: E731
        g("init", "-q")
        (repo / "t.py").write_text("a = 1\nb = 2\n", encoding="utf-8")
        (repo / "other.py").write_text("c = 3\n", encoding="utf-8")
        (repo / "t.mutants.json").write_text(json.dumps({"target": "t.py", "run": "false", "mutants": [
            {"name": "m", "pairs": [["a = 1\n", "a = 0\n"]], "expect_fail": ["x"]}]}), encoding="utf-8")
        cli = lambda *a: subprocess.run([sys.executable, me, *a], capture_output=True, text=True, cwd=repo)  # noqa: E731
        r = cli("--anchors-only", "t.mutants.json")
        expect("--anchors-only: every old once → exit 0 without running the test", r.returncode == 0 and "ANCHOR" not in r.stdout)
        g("add", "-A")
        (repo / "t.py").write_text("a = 1\nb = 2\na = 1\n", encoding="utf-8")
        r = cli("--anchors-only", "t.mutants.json")
        expect("--anchors-only: an added line repeats an old → exit 2 with the count",
               r.returncode == 2 and "matches 2 times" in r.stdout)
        r = cli("--staged")
        expect("--staged reads the staged content, not the working tree", r.returncode == 0 and r.stdout == "")
        g("add", "t.py")
        r = cli("--staged")
        expect("--staged: the staged target repeats an old → exit 2", r.returncode == 2 and "matches 2 times" in r.stdout)
        g("-c", "user.name=x", "-c", "user.email=t@example.com", "commit", "-qm", "x", "--no-verify")
        (repo / "other.py").write_text("c = 4\n", encoding="utf-8")
        g("add", "other.py")
        r = cli("--staged")
        expect("--staged: a file no spec points at → silent", r.returncode == 0 and r.stdout == "")
    print("\nALL PASS" if ok else "\nFAILED")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("specs", nargs="*", type=Path)
    ap.add_argument("--all", metavar="DIR", type=Path, help="run every *.mutants.json directly under DIR")
    ap.add_argument("--timeout", type=int, default=TIMEOUT, help="seconds per run (default %(default)s)")
    ap.add_argument("--anchors-only", action="store_true", help="do not run anything: every pair's old must sit in the target once")
    ap.add_argument("--staged", action="store_true", help="--anchors-only for the specs the staged files of this repo touch")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # file や背景に流しても、 切られた所までの行が残る
    if a.selftest:
        return selftest()
    if a.staged:
        specs, read = staged_specs()
        return max([check_anchors(p, read=read) for p in specs], default=0)
    specs = list(a.specs)
    if a.all:
        found = sorted(a.all.glob("*.mutants.json"))
        if not found:
            print(f"no *.mutants.json directly under {a.all}")
        specs += found
    if not specs and not a.all:
        ap.error("give spec path(s) or --all DIR")
    worst = 0
    if a.anchors_only:
        worst = max([check_anchors(s) for s in specs], default=0)
        print(f"anchors: {len(specs)} spec(s), " + ("ずれあり" if worst else "全部 1 回だけ当たる"))
        return worst
    red = []
    for s in specs:
        print(f"== {s}")
        lines: list[str] = []

        def out(ln: str, seen=lines) -> None:
            seen.append(ln)
            print(ln)
        rc = check_spec(s, a.timeout, out=out)
        if rc:
            red.append(f"✗ {s.name}: {why_red(lines)}")
        worst = max(worst, rc)
    if len(specs) > 1:
        for ln in red:
            print(ln)
    return worst


if __name__ == "__main__":
    sys.exit(main())
