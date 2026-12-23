#!/usr/bin/env python3
"""detached_commit.py — 1 つの file の新しい中身を、 作業 tree・index・HEAD に触らずに upstream の先端の上に commit して push する部品
(無人の書き手が自分の状態の記録 〔fleet heartbeat・定期実行の heartbeat〕 を運ぶ用)。 --selftest 内蔵。

なぜ (実測): 状態の記録を作業 tree の index で commit・push していたため、 監視する対象と同じ壊れ方で記録の運び手も止まった。
落ちた git が残した `.git/index.lock` で commit が毎回失敗し (理由は捨てられていた)、 他の session の未 commit と手元の分岐で
載せ直しも止まり、 他の機械から見える最後の状態が数日止まった。 その間に同じ機械の別の repo の止まりも誰にも届かなかった。
手元に commit を作ってから push する形は、 push に競り負けると commit が手元に閉じる (= clone が upstream と分岐する) 形でもある。

形: upstream (`@{u}`) を fetch → 先端の木を一時の index (GIT_INDEX_FILE) に読み → 自分の 1 file の blob を差し替え → write-tree →
commit-tree (親 = upstream の先端) → `git push <remote> <commit>:refs/heads/<branch>`。 作業 tree・実 index・HEAD・手元の branch には
触らない = lock・他人の未 commit・手元の分岐に左右されず、 commit が手元に閉じることも無い。 push が競り負けたら取り直して作り直す
(既定 2 回まで)。 中身が upstream と同じなら commit しない。
- hook: commit-tree は hook を呼ばないので、 pre-commit と commit-msg を手で回す (gate を素通りしない)。 pre-commit に見せる index は
  「HEAD の木 + 自分の blob」 = hook の `git diff --cached` が自分の file だけになる (upstream の木で回すと、 手元が遅れている分の
  upstream の変更が全部 stage 済みに見える)。 この index は実 index の写しから作る (temp_index.py = 暗号化の repo で hook の git が
  全 file を読み直さない)。 push は pre-push (履歴の書き換えの guard など) を通る。
- git-crypt などの filter: blob は `hash-object --path` で作る (path の clean filter が掛かる)。 前の中身は `cat-file --filters` で読む。
- 作業 tree の file は書かない。 呼び手が作業 tree にも書くと、 未 commit の変更が upstream の同じ file と重なり、 その clone の最新化を
  止める (同期は重なる未 commit を持ち主の commit まで待つ)。 自分だけが書く file を前の版の呼び手が作業 tree に残していたら、
  `restore_own_file` で HEAD の版に戻せる (index.lock が在れば触らない)。

正本 = conventions/multi-session-coordination.md#detached-state-commit
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import temp_index   # 同じ dir (呼び手は lib/ を sys.path に足して本 module を import する)

PUSH_RETRIES = 2          # 競り負けた push を取り直して作り直す回数
FETCH_TIMEOUT = 60
PUSH_TIMEOUT = 90
HOOK_TIMEOUT = 300


def _load_stop_first():
    """git の止め方の部品 (claude-config の scripts/lib/stop_first.run = subprocess.run と同じ呼び方で、 時間切れは終了の合図
    SIGTERM が先 = 作業 tree・index を書いている途中で殺された git が index.lock を残さない)。 読めなければ subprocess.run。"""
    import os as os_
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_stop_first", os_.path.join(os_.path.dirname(os_.path.realpath(__file__)), "stop_first.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run
    except Exception:
        return subprocess.run


_run_stop_first = _load_stop_first()


def _run(repo, args, env=None, stdin: bytes | None = None, timeout=60, binary=False):
    try:
        p = _run_stop_first(["git", "-C", str(repo), *args], capture_output=True, input=stdin, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, b"" if binary else "", "timeout"
    except OSError as exc:
        return 127, b"" if binary else "", str(exc)
    out = p.stdout if binary else p.stdout.decode("utf-8", "replace")
    return p.returncode, out, p.stderr.decode("utf-8", "replace")


def reason_line(err: str) -> str:
    """git の出力から理由の 1 行。 `fatal:` / `error:` / `! [rejected]` の行を先に取る (index.lock の失敗は最後の行が
    「remove the file manually to continue.」 で、 最後の行だけ残すと理由が読めない = 実測)。 無ければ最後の行。"""
    lines = [ln.strip() for ln in (err or "").splitlines() if ln.strip()]
    pick = next((ln for ln in lines if ln.startswith(("fatal:", "error:", "! [rejected]", "! [remote rejected]"))), None)
    return (pick or (lines[-1] if lines else "no message"))[:200]


_last_line = reason_line


def upstream_of(repo) -> tuple[str, str, str] | None:
    """(upstream の ref 名 〔origin/main〕, remote 〔origin〕, remote の branch 〔main〕)。 HEAD が branch に無い・upstream が無い = None。"""
    rc, br, _ = _run(repo, ["symbolic-ref", "--short", "-q", "HEAD"])
    br = br.strip()
    if rc != 0 or not br:
        return None
    _, remote, _ = _run(repo, ["config", "--get", f"branch.{br}.remote"])
    _, merge, _ = _run(repo, ["config", "--get", f"branch.{br}.merge"])
    remote, merge = remote.strip(), merge.strip()
    if not remote or remote == "." or not merge.startswith("refs/heads/"):
        return None
    rc, up, _ = _run(repo, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"])
    if rc != 0 or not up.strip():
        return None
    return up.strip(), remote, merge[len("refs/heads/"):]


def read_upstream(repo, rel: str, ref: str | None = None) -> bytes | None:
    """ref (既定 = upstream) の rel を平文で。 無ければ None。 fetch はしない。"""
    if ref is None:
        u = upstream_of(repo)
        if not u:
            return None
        ref = u[0]
    rc, out, _ = _run(repo, ["cat-file", "--filters", f"{ref}:{rel}"], binary=True)
    return out if rc == 0 else None


def _hooks_dir(repo) -> Path | None:
    rc, top, _ = _run(repo, ["rev-parse", "--show-toplevel"])
    top = top.strip()
    _, hp, _ = _run(repo, ["config", "--get", "core.hooksPath"])
    hp = hp.strip()
    if hp:
        p = Path(os.path.expanduser(hp))
        return p if p.is_absolute() else Path(top) / p
    rc, gp, _ = _run(repo, ["rev-parse", "--path-format=absolute", "--git-path", "hooks"])
    return Path(gp.strip()) if rc == 0 and gp.strip() else None


def _run_hook(repo, name: str, args, env) -> tuple[bool, str]:
    hd = _hooks_dir(repo)
    if hd is None:
        return True, ""
    h = hd / name
    if not (h.is_file() and os.access(h, os.X_OK)):
        return True, ""
    _, top, _ = _run(repo, ["rev-parse", "--show-toplevel"])
    try:
        p = subprocess.run([str(h), *args], cwd=top.strip() or str(repo), env=env, capture_output=True,
                           timeout=HOOK_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, f"{name} hook timed out"
    except OSError as exc:
        return False, f"{name} hook failed to start: {exc}"
    if p.returncode != 0:
        return False, f"{name} hook refused: {_last_line(p.stderr.decode('utf-8', 'replace') + p.stdout.decode('utf-8', 'replace'))}"
    return True, ""


def commit_file(repo, rel: str, data: bytes, message: str, *, fetch: bool = True, retries: int = PUSH_RETRIES,
                run_hooks: bool = True) -> dict:
    """rel を data にした commit を upstream の先端の上に作って push する。 作業 tree・index・HEAD には触らない。
    戻り値 = {"ok", "state", "reason", "commit"}。 state = pushed (運んだ) / unchanged (upstream と同じ中身 = 何もしない) /
    no-upstream / fetch-failed / hook-refused / build-failed / push-failed / push-rejected (取り直しても競り負けた)。
    ok は pushed と unchanged の時だけ True。 例外は出さない。"""
    res = {"ok": False, "state": "", "reason": "", "commit": ""}
    try:
        u = upstream_of(repo)
        if not u:
            res.update(state="no-upstream", reason="HEAD is not on a branch with an upstream")
            return res
        up, remote, branch = u
        last_err = ""
        for _attempt in range(retries + 1):
            if fetch:
                rc, _, err = _run(repo, ["fetch", "-q", remote], timeout=FETCH_TIMEOUT)
                if rc != 0:
                    res.update(state="fetch-failed", reason=f"fetch {remote}: {_last_line(err)}")
                    return res
            rc, base, err = _run(repo, ["rev-parse", "--verify", "-q", up + "^{commit}"])
            base = base.strip()
            if rc != 0 or not base:
                res.update(state="build-failed", reason=f"cannot resolve {up}")
                return res
            if read_upstream(repo, rel, base) == data:
                res.update(ok=True, state="unchanged", reason=f"{rel} on {up} already has this content", commit=base)
                return res
            rc, ls, _ = _run(repo, ["ls-tree", base, "--", rel])
            mode = ls.split()[0] if rc == 0 and ls.strip() else "100644"
            rc, blob, err = _run(repo, ["hash-object", "-w", f"--path={rel}", "--stdin"], stdin=data)
            blob = blob.strip()
            if rc != 0 or not blob:
                res.update(state="build-failed", reason=f"hash-object: {_last_line(err)}")
                return res
            with tempfile.TemporaryDirectory(prefix="detached-commit-") as td:
                msgf = Path(td) / "COMMIT_MSG"
                msgf.write_text(message.rstrip("\n") + "\n", encoding="utf-8")
                if run_hooks:
                    hidx = Path(td) / "hook-index"
                    henv = dict(os.environ, GIT_INDEX_FILE=str(hidx))
                    rc_h, _, _ = _run(repo, ["rev-parse", "--verify", "-q", "HEAD^{tree}"])
                    steps = [["update-index", "--add", "--cacheinfo", f"{mode},{blob},{rel}"]]
                    if rc_h != 0:
                        steps.insert(0, ["read-tree", "--empty"])
                    elif not temp_index.seed(repo, hidx, "HEAD", lambda *a: _run(repo, a, env=henv)[0] == 0):
                        steps.insert(0, ["read-tree", "HEAD"])
                    for s in steps:
                        rc, _, err = _run(repo, s, env=henv)
                        if rc != 0:
                            res.update(state="build-failed", reason=f"{s[0]} (hook index): {_last_line(err)}")
                            return res
                    for name, args in (("pre-commit", []), ("commit-msg", [str(msgf)])):
                        ok, why = _run_hook(repo, name, args, henv)
                        if not ok:
                            res.update(state="hook-refused", reason=why)
                            return res
                env = dict(os.environ, GIT_INDEX_FILE=str(Path(td) / "index"))
                for s in (["read-tree", base], ["update-index", "--add", "--cacheinfo", f"{mode},{blob},{rel}"]):
                    rc, _, err = _run(repo, s, env=env)
                    if rc != 0:
                        res.update(state="build-failed", reason=f"{s[0]}: {_last_line(err)}")
                        return res
                rc, tree, err = _run(repo, ["write-tree"], env=env)
                if rc != 0 or not tree.strip():
                    res.update(state="build-failed", reason=f"write-tree: {_last_line(err)}")
                    return res
                rc, commit, err = _run(repo, ["commit-tree", tree.strip(), "-p", base, "-F", str(msgf)])
                commit = commit.strip()
                if rc != 0 or not commit:
                    res.update(state="build-failed", reason=f"commit-tree: {_last_line(err)}")
                    return res
            res["commit"] = commit
            rc, _, err = _run(repo, ["push", "-q", remote, f"{commit}:refs/heads/{branch}"], timeout=PUSH_TIMEOUT)
            if rc == 0:
                # push は remote-tracking ref も進める。 進まない設定の remote もあるので、 旧値つきで揃える (失敗は無視)
                _run(repo, ["update-ref", f"refs/remotes/{up}", commit, base])
                res.update(ok=True, state="pushed", reason=f"pushed {commit[:12]} onto {up}")
                return res
            last_err = _last_line(err)
            low = (err or "").lower()
            if not any(k in low for k in ("non-fast-forward", "fetch first", "rejected", "stale info")):
                res.update(state="push-failed", reason=f"push: {last_err}")
                return res
            if not fetch:
                break
        res.update(state="push-rejected", reason=f"push lost the race {retries + 1} times: {last_err}")
        return res
    except Exception as exc:   # 呼び手 (無人の job) を止めない
        res.update(state="build-failed", reason=f"{type(exc).__name__}: {str(exc)[:160]}")
        return res


def restore_own_file(repo, rel: str) -> str:
    """自分だけが書く file が作業 tree・index で HEAD と違っていたら、 HEAD の版に戻す (前の版の呼び手が作業 tree に書き、
    `git add` の後の commit が失敗して stage 済みのまま残した形も = 実測)。 index.lock が在る・HEAD に無い file (A) は触らない。
    呼び手だけが書く file にだけ使う (他人の stage を外さない)。 戻り値 = 何をしたかの短い文 ("" = 何もしない)。"""
    try:
        rc, gd, _ = _run(repo, ["rev-parse", "--path-format=absolute", "--git-dir"])
        if rc != 0 or (Path(gd.strip()) / "index.lock").exists():
            return ""
        rc, st, _ = _run(repo, ["status", "--porcelain", "--untracked-files=no", "--", rel])
        st = st.rstrip("\n")
        if rc != 0 or not st or st[:2] not in (" M", "M ", "MM"):
            return ""
        if st[0] == "M":
            rc, _, err = _run(repo, ["reset", "-q", "--", rel])
            if rc != 0:
                return f"restore of {rel} failed (unstage): {_last_line(err)}"
        rc, _, err = _run(repo, ["checkout", "-q", "--", rel])
        return f"restored {rel} to HEAD" if rc == 0 else f"restore of {rel} failed: {_last_line(err)}"
    except Exception:
        return ""


# ---------------- selftest ----------------

def selftest() -> int:
    import shutil

    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        print(("  PASS: " if cond else "  FAIL: ") + label)
        ok, fail = ok + bool(cond), fail + (not cond)

    td = Path(tempfile.mkdtemp(prefix="detached-commit-test-"))
    keys = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL", "HOME")
    saved = {k: os.environ.get(k) for k in keys}
    try:
        (td / "home").mkdir()
        os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
                          GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                          GIT_COMMITTER_EMAIL="t@example.invalid", HOME=str(td / "home"))

        def g(repo, *args):
            p = subprocess.run(["git", "-C", str(repo), "-c", "init.defaultBranch=main", *args], capture_output=True, text=True)
            if p.returncode != 0:
                raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
            return p.stdout.strip()

        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(td / "remote.git")], check=True)
        g(td, "clone", "-q", str(td / "remote.git"), "a")
        a = td / "a"
        (a / "status").mkdir()
        (a / "status" / "m.json").write_text('{"n": 0}\n')
        (a / "other.txt").write_text("x\n")
        g(a, "add", "-A")
        g(a, "commit", "-q", "-m", "init")
        g(a, "push", "-q", "origin", "HEAD:main")
        g(td, "clone", "-q", str(td / "remote.git"), "b")
        b = td / "b"

        def remote_blob(rel):
            return subprocess.run(["git", "--git-dir", str(td / "remote.git"), "show", f"main:{rel}"],
                                  capture_output=True, text=True).stdout

        # D1 揃っている clone: push され、 作業 tree・index・HEAD は変わらない
        head0, idx0 = g(a, "rev-parse", "HEAD"), (a / ".git" / "index").read_bytes()
        r = commit_file(a, "status/m.json", b'{"n": 1}\n', "beat 1")
        check(r["ok"] and r["state"] == "pushed" and remote_blob("status/m.json") == '{"n": 1}\n',
              f"D1 push された ({r['reason']})")
        check(g(a, "rev-parse", "HEAD") == head0 and (a / ".git" / "index").read_bytes() == idx0
              and (a / "status" / "m.json").read_text() == '{"n": 0}\n', "D1 作業 tree・index・HEAD は変わらない")

        # D2 同じ中身 = commit しない
        n0 = g(td / "remote.git", "rev-list", "--count", "main")
        r = commit_file(a, "status/m.json", b'{"n": 1}\n', "beat same")
        check(r["ok"] and r["state"] == "unchanged" and g(td / "remote.git", "rev-list", "--count", "main") == n0,
              "D2 upstream と同じ中身 = commit しない")

        # D3 index.lock が在る・他人の未 commit が在る・手元にだけ在る commit が在る clone でも運べる
        (a / ".git" / "index.lock").write_text("")
        (a / "other.txt").write_text("someone's wip\n")
        r = commit_file(a, "status/m.json", b'{"n": 2}\n', "beat 2")
        check(r["ok"] and remote_blob("status/m.json") == '{"n": 2}\n' and (a / ".git" / "index.lock").exists()
              and (a / "other.txt").read_text() == "someone's wip\n", f"D3 index.lock と他人の未 commit が在っても運べる ({r['reason']})")
        (a / ".git" / "index.lock").unlink()
        (a / "other.txt").write_text("x\n")
        (a / "local.txt").write_text("local\n")
        g(a, "add", "local.txt")
        g(a, "commit", "-q", "-m", "local only")
        r = commit_file(a, "status/m.json", b'{"n": 3}\n', "beat 3")
        check(r["ok"] and remote_blob("status/m.json") == '{"n": 3}\n' and remote_blob("local.txt") == "",
              "D3 手元にだけ在る commit は push しない (upstream の上に 1 file だけ)")

        # D4 競り負け: 別の clone が先に push しても、 取り直して作り直す
        g(b, "pull", "-q")
        (b / "other.txt").write_text("from b\n")
        g(b, "commit", "-q", "-am", "b change")

        orig_run = globals()["_run"]
        state = {"raced": False}

        def racing_run(repo, args, **kw):
            if args[:1] == ["push"] and not state["raced"]:
                state["raced"] = True
                g(b, "push", "-q", "origin", "HEAD:main")
            return orig_run(repo, args, **kw)

        globals()["_run"] = racing_run
        try:
            r = commit_file(a, "status/m.json", b'{"n": 4}\n', "beat 4")
        finally:
            globals()["_run"] = orig_run
        check(r["ok"] and remote_blob("status/m.json") == '{"n": 4}\n' and remote_blob("other.txt") == "from b\n",
              f"D4 競り負けても取り直して載せる、 相手の commit は残る ({r['reason']})")

        # D5 pre-commit hook が拒めば commit しない、 hook に見える stage は自分の file だけ
        hooks = a / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        (hooks / "pre-commit").write_text("#!/bin/sh\ngit diff --cached --name-only > \"$HOME/staged.txt\"\n"
                                          "grep -q REFUSE status/m.json 2>/dev/null && exit 1\n"
                                          "git show :status/m.json | grep -q REFUSE && { echo 'blocked' >&2; exit 1; }\nexit 0\n")
        os.chmod(hooks / "pre-commit", 0o755)
        r = commit_file(a, "status/m.json", b'{"n": "REFUSE"}\n', "beat refused")
        check(not r["ok"] and r["state"] == "hook-refused" and "blocked" in r["reason"]
              and remote_blob("status/m.json") == '{"n": 4}\n', f"D5 pre-commit が拒めば commit しない ({r['reason']})")
        r = commit_file(a, "status/m.json", b'{"n": 5}\n', "beat 5")
        staged = (td / "home" / "staged.txt").read_text().split()
        check(r["ok"] and staged == ["status/m.json"], f"D5 hook に見える stage は自分の file だけ (got {staged})")
        (hooks / "pre-commit").unlink()

        # D8 hook の git が、 触っていない file に filter を掛けない (hook に見せる index が file の大きさ・時刻の控えを持つ)
        log = td / "filter.log"
        g(a, "config", "filter.count.clean", f"echo %f >> '{log.as_posix()}'; cat")
        (a / ".git" / "info").mkdir(exist_ok=True)
        (a / ".git" / "info" / "attributes").write_text("*.enc filter=count\n")
        for n in ("o1.enc", "o2.enc"):
            (a / n).write_text(n + "\n")
            os.utime(a / n, (1_600_000_000, 1_600_000_000))   # 直後に作った file は、 控えが在っても中身を比べる
        g(a, "add", "o1.enc", "o2.enc")
        g(a, "commit", "-q", "-m", "enc")
        (hooks / "pre-commit").write_text("#!/bin/sh\ngit diff --quiet\n: > \"$HOME/hook-ran\"\n")
        os.chmod(hooks / "pre-commit", 0o755)
        log.write_text("")
        r = commit_file(a, "status/m.json", b'{"n": 7}\n', "beat 7")
        check(r["ok"] and (td / "home" / "hook-ran").exists() and log.read_text() == "",
              f"D8 hook の git が触っていない file に filter を掛けない (got {log.read_text().split()}, {r['reason']})")
        (hooks / "pre-commit").unlink()

        # D6 upstream の無い clone・fetch できない remote
        g(td, "init", "-q", "c")
        r = commit_file(td / "c", "x", b"y", "m")
        check(not r["ok"] and r["state"] == "no-upstream", "D6 upstream が無い = no-upstream")
        g(a, "remote", "set-url", "origin", str(td / "missing.git"))
        r = commit_file(a, "status/m.json", b'{"n": 6}\n', "beat 6")
        check(not r["ok"] and r["state"] == "fetch-failed", f"D6 fetch できない = fetch-failed ({r['reason'][:60]})")
        g(a, "remote", "set-url", "origin", str(td / "remote.git"))

        # D7 前の版の呼び手が作業 tree に残した自分の file を HEAD の版に戻す (index.lock が在れば触らない)
        (a / "status" / "m.json").write_text('{"n": "stale"}\n')
        (a / ".git" / "index.lock").write_text("")
        check(restore_own_file(a, "status/m.json") == "" and "stale" in (a / "status" / "m.json").read_text(),
              "D7 index.lock が在れば戻さない")
        (a / ".git" / "index.lock").unlink()
        out = restore_own_file(a, "status/m.json")
        check(out.startswith("restored") and (a / "status" / "m.json").read_text() == '{"n": 0}\n',
              f"D7 HEAD の版に戻す ({out})")
        (a / "status" / "m.json").write_text('{"n": "staged"}\n')
        g(a, "add", "status/m.json")
        (a / "other.txt").write_text("their staged change\n")
        g(a, "add", "other.txt")
        out = restore_own_file(a, "status/m.json")
        staged = subprocess.run(["git", "-C", str(a), "diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.split()
        check(out.startswith("restored") and (a / "status" / "m.json").read_text() == '{"n": 0}\n' and staged == ["other.txt"],
              f"D7 stage 済みで残った自分の file も戻し、 他人の stage は外さない ({out}, staged={staged})")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(td, ignore_errors=True)
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 0 if fail == 0 else 1


if __name__ == "__main__":  # --selftest
    import sys
    sys.exit(selftest() if "--selftest" in sys.argv[1:] else 2)
