#!/usr/bin/env python3
"""sealed_sandbox.py — ある dir が、 封じた作業場 (盲検の判定の窓の作業 dir) の中かを CLAUDE.md の 1 行目で見分ける共通の部品 (hook と道具の両方が使う。 shell の版 = 同じ dir の sealed-sandbox.sh)

印 = その dir か祖先の CLAUDE.md / AGENTS.md の 1 行目が「# Isolated … sandbox」 (ai-collaboration の
scripts/make-review-sandbox.py が create で書く。 script より前に手で作られた作業場の見出しの形も同じ)。

何のため: 判定の窓に、 本人の期限・メール・ほかの窓の一覧や、 語に反応する促しが流れ込むと盲検が汚れる。 一覧を出す
SessionStart・prompt・turn の終わりの hook は、 ここが真なら黙る。 道具の呼び出しの前に走る守り (送信の門・保護フォルダの門など)
には使わない = 封じた作業場でも守りは効く (conventions/hook-authoring.md#sealed-sandbox-quiet)。

hook からの使い方 (python): `import sealed_sandbox; if sealed_sandbox.quiet(): sys.exit(0)` (stdin を読む前)。 見る dir は session を始めた
フォルダ (CLAUDE_PROJECT_DIR)。 hook の作業 dir は使わない = 依頼した側の窓が作業場へ cd しただけで、 その窓の hook まで
黙ってしまう。 CLAUDE_PROJECT_DIR が無いときだけ、 渡された dir か今の dir を見る。

CLI: sealed_sandbox.py [DIR] (exit 0 = 中 / 1 = 外) / --selftest
"""
from __future__ import annotations

import os
import sys

NAMES = ("CLAUDE.md", "AGENTS.md")


def _headed(d: str) -> bool:
    for name in NAMES:
        try:
            with open(os.path.join(d, name), encoding="utf-8", errors="replace") as fh:
                first = fh.readline().strip()
        except OSError:
            continue
        if first.startswith("# Isolated ") and first.endswith("sandbox"):
            return True
    return False


def root_of(path) -> str | None:
    """The sealed sandbox that holds this path (the path itself or an ancestor), or None."""
    if not path:
        return None
    d = os.path.abspath(os.path.expanduser(str(path)))
    while True:
        if _headed(d):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def sealed(path) -> bool:
    return root_of(path) is not None


def session_sealed(cwd=None) -> bool:
    """Whether this session was started in a sealed sandbox (for a hook)."""
    return sealed(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd())


def quiet() -> bool:
    """For a hook that lists or nudges: True in a sealed sandbox, after draining the input the hook was given."""
    if not session_sealed():
        return False
    try:
        if not sys.stdin.isatty():
            sys.stdin.read()
    except Exception:
        pass
    return True


def _selftest() -> int:
    import subprocess
    import tempfile
    here = os.path.dirname(os.path.abspath(__file__))
    sh = os.path.join(here, "sealed-sandbox.sh")
    fails = 0

    def report(ok: bool, label: str, detail: str = "") -> None:
        nonlocal fails
        fails += not ok
        print(("ok: " if ok else "NG: ") + label + ("" if ok else f"  [{detail}]"))

    def shell(project: str, cwd: str | None = None):
        return subprocess.run(["bash", "-c", '. "$1"; sealed_sandbox_session', "_", sh], cwd=cwd,
                              env=dict(os.environ, CLAUDE_PROJECT_DIR=project), capture_output=True, text=True)

    with tempfile.TemporaryDirectory() as td:
        td = os.path.realpath(td)
        rows = [("made", "# Isolated review sandbox\n\nrules\n", "CLAUDE.md", True),
                ("byhand", "# Isolated referee sandbox\n", "AGENTS.md", True),
                ("space in name", "# Isolated review sandbox\n", "CLAUDE.md", True),
                ("crlf", "# Isolated review sandbox\r\n", "CLAUDE.md", True),
                ("no-newline", "# Isolated review sandbox", "CLAUDE.md", True),
                ("project", "# An ordinary project\n\n# Isolated review sandbox\n", "CLAUDE.md", False),
                ("bare", None, None, False)]
        for name, text, fn, want in rows:
            d = os.path.join(td, name)
            deep = os.path.join(d, "scratch", "deep")
            os.makedirs(deep)
            if text is not None:
                with open(os.path.join(d, fn), "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
            for where in (d, deep):
                r = shell(where)
                report(sealed(where) is want and (r.returncode == 0) is want and not r.stdout and not r.stderr,
                       f"{name}{' (below)' if where == deep else ''} → {'sealed' if want else 'not sealed'}, python = shell",
                       f"py={sealed(where)} sh={r.returncode} {r.stderr[:80]}")
        # the folder the session was started in decides, not the directory a hook happens to run in
        project, made = os.path.join(td, "project"), os.path.join(td, "made")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import sealed_sandbox as s; sys.exit(0 if s.session_sealed() else 1)"
        r2 = subprocess.run([sys.executable, "-c", code, here], env=dict(os.environ, CLAUDE_PROJECT_DIR=project), cwd=made)
        report(shell(project, made).returncode == 1 and r2.returncode == 1,
               "a requester's window whose shell stands in a sandbox is not a sealed session")
        env = dict(os.environ, CLAUDE_PROJECT_DIR=made)
        rs = [subprocess.run(c, input="x" * 200000, env=env, capture_output=True, text=True) for c in (
            ["bash", "-c", '. "$1"; sealed_sandbox_quiet', "_", sh],
            [sys.executable, "-c", code.replace("session_sealed", "quiet"), here])]
        report(all(r.returncode == 0 and not r.stdout for r in rs), "quiet() reads a long input to its end and says nothing",
               str([r.returncode for r in rs]))
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        r3 = subprocess.run(["bash", "-c", '. "$1"; sealed_sandbox_session', "_", sh], env=env, cwd=made)
        report(r3.returncode == 0, "without CLAUDE_PROJECT_DIR the current directory is read")
    print("ALL PASS" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--selftest"]:
        raise SystemExit(_selftest())
    raise SystemExit(0 if sealed(sys.argv[1] if len(sys.argv) > 1 else os.getcwd()) else 1)
