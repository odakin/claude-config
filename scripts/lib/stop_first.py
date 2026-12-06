#!/usr/bin/env python3
"""stop_first.py — subprocess.run / check_output と同じ呼び方で、 時間切れの子を終了の合図 (SIGTERM) から止める部品。

違いは時間切れの止め方だけ: subprocess.run は時間切れの子を即座に殺す (SIGKILL)。 本 module は先に SIGTERM を送り、 GRACE_S 秒
待っても残っていれば殺す。 時間切れは subprocess.run と同じく subprocess.TimeoutExpired を上げる (呼び元の except はそのまま効く)。
check=True の失敗は CalledProcessError、 input・capture_output・text・encoding・errors・env・cwd ほかの引数は同じ意味。

なぜ (実測): 作業 tree か index を書いている途中の git を即座に殺すと、 空の .git/index.lock と書きかけの file が残り、 以後その
clone の index を書く操作 (fast-forward・commit・同期の道具) が全部止まった。 終了の合図で止まった git は lock を自分で消す。
`git status` と作業木との `git diff` も、 index を書き直すために lock を取る (optional lock) ので同じ。 読むだけの git (show・log・
ls-files・cat-file・rev-parse など) は lock を取らないので、 subprocess.run のままでよい。
規約 = conventions/multi-session-coordination.md#stale-index-lock-blocks-clone。

使い方: lib/ を sys.path に足している道具は `from stop_first import run`。 足していない道具・別の repo の道具は file から読む
(load_run(path) か、 importlib.util.spec_from_file_location で読み、 読めなければ subprocess.run に戻す)。
掲示板の engine (ai-collaboration/board/board_transport.py の run_stop_first) は共同研究者の機械で単体で動くので同じ中身を自分で持つ。

  stop_first.py --selftest
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time

GRACE_S = 5          # 終了の合図を送ってから殺すまで待つ秒数 (git は合図ですぐ止まる。 待つのは合図を無視する子だけ)


def run(*popenargs, input=None, capture_output=False, timeout=None, check=False, **kwargs):
    """subprocess.run と同じ。 時間切れのときだけ、 SIGTERM → GRACE_S 秒待つ → まだ居れば SIGKILL の順に止めてから
    TimeoutExpired を上げる。"""
    if input is not None:
        if kwargs.get("stdin") is not None:
            raise ValueError("stdin and input arguments may not both be used.")
        kwargs["stdin"] = subprocess.PIPE
    if capture_output:
        if kwargs.get("stdout") is not None or kwargs.get("stderr") is not None:
            raise ValueError("stdout and stderr arguments may not be used with capture_output.")
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    with subprocess.Popen(*popenargs, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=GRACE_S)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise
        except BaseException:
            process.kill()
            raise
        retcode = process.poll()
        if check and retcode:
            raise subprocess.CalledProcessError(retcode, process.args, output=stdout, stderr=stderr)
    return subprocess.CompletedProcess(process.args, retcode, stdout, stderr)


def check_output(*popenargs, timeout=None, **kwargs):
    """subprocess.check_output と同じ (止め方だけ run と同じく合図が先)。"""
    if "stdout" in kwargs:
        raise ValueError("stdout argument not allowed, it will be overridden.")
    return run(*popenargs, stdout=subprocess.PIPE, timeout=timeout, check=True, **kwargs).stdout


def load_run(path: str):
    """file の path から本 module を読み、 run を返す。 読めなければ subprocess.run (= 従来の止め方) を返す。"""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_stop_first", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run
    except Exception:
        return subprocess.run


# ---------------- selftest ----------------

def _selftest() -> int:
    global GRACE_S
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        print(("  PASS: " if cond else "  FAIL: ") + label)
        ok, fail = ok + bool(cond), fail + (not cond)

    py = sys.executable
    r = run([py, "-c", "import sys; print(sys.stdin.read().upper())"], input="abc", capture_output=True, text=True, timeout=10)
    check(r.returncode == 0 and r.stdout.strip() == "ABC", "S1 subprocess.run と同じ結果 (input・text・capture_output)")
    try:
        run([py, "-c", "import sys; sys.exit(3)"], check=True, timeout=10)
        raised = False
    except subprocess.CalledProcessError as exc:
        raised = exc.returncode == 3
    check(raised, "S2 check=True の失敗は CalledProcessError")
    check(check_output([py, "-c", "print('x')"], text=True, timeout=10).strip() == "x", "S3 check_output が stdout を返す")
    with tempfile.TemporaryDirectory(prefix="stop-first-") as td:
        marker = os.path.join(td, "term")
        t0 = time.time()
        try:
            run([py, "-c", "import pathlib, signal, sys, time\n"
                           "signal.signal(signal.SIGTERM, lambda *a: (pathlib.Path(sys.argv[1]).write_text('t'), sys.exit(0)))\n"
                           "print('up', flush=True); time.sleep(60)\n", marker], capture_output=True, timeout=1)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        check(timed_out and os.path.exists(marker) and time.time() - t0 < 10, "S4 時間切れ = SIGTERM が届き、 TimeoutExpired が上がる")
        saved = GRACE_S
        GRACE_S = 1
        t0 = time.time()
        try:
            run([py, "-c", "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)\n"], timeout=1)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            GRACE_S = saved
        check(timed_out and time.time() - t0 < 10, "S5 合図を無視する子は GRACE_S の後に殺す (残らない)")
        # S6 実物の形: 遅い復号の filter を持つ repo の fast-forward を時間切れにしても index.lock が残らない
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")

        def g(*a, cwd=td):
            subprocess.run(["git", *a], cwd=cwd, env=env, capture_output=True, check=True)

        g("init", "-q", "-b", "main", "seed")
        seed = os.path.join(td, "seed")
        with open(os.path.join(seed, ".gitattributes"), "w") as fh:
            fh.write("slow/** filter=slow\n")
        g("add", "-A", cwd=seed)
        g("commit", "-q", "-m", "init", cwd=seed)
        g("clone", "-q", seed, "a")
        a = os.path.join(td, "a")
        g("config", "filter.slow.smudge", 'sh -c "sleep 0.05; cat"', cwd=a)
        g("config", "filter.slow.clean", "cat", cwd=a)
        os.makedirs(os.path.join(seed, "slow"))
        for i in range(120):
            with open(os.path.join(seed, "slow", f"f{i:03d}"), "w") as fh:
                fh.write(f"{i}\n")
        g("add", "-A", cwd=seed)
        g("commit", "-q", "-m", "slow", cwd=seed)
        g("fetch", "-q", cwd=a)
        try:
            run(["git", "-C", a, "merge", "--ff-only", "-q", "origin/main"], env=env, capture_output=True, timeout=2)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        time.sleep(0.3)
        written = len(os.listdir(os.path.join(a, "slow"))) if os.path.isdir(os.path.join(a, "slow")) else 0
        check(timed_out and not os.path.exists(os.path.join(a, ".git", "index.lock")) and 0 < written < 120,
              f"S6 時間切れの fast-forward = index.lock が残らない (書きかけ {written}/120)")
    check(load_run(os.path.abspath(__file__)) is not subprocess.run and load_run("/nonexistent/stop_first.py") is subprocess.run,
          "S7 load_run = 読めれば本 module の run、 読めなければ subprocess.run")
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv[1:]:
        sys.exit(_selftest())
    print(__doc__)
