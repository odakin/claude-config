#!/usr/bin/env python3
"""install-collaborator-check.py — 共有リポに「各 clone の session 開始時に、 その人の手元に要る設定 (個人の token・道具) と初回に読む節を確かめて出し、 隣に要る repo は自動で clone・更新する」 仕組みを配る。

## なぜ

共有リポに人を招待すると、 相手の手元でしか済ませられない手順が残る (自分の token を発行して置く・道具を入れる・
隣に要る repo を clone する・最初に読む節)。 招待の連絡に書いて伝えると、 相手が読み落とすか忘れた時点で止まり、 しかも誰も気付かない
(人の記憶は carrier でない = docs/convention-design-principles.md#human-memory-not-a-carrier)。 そこで
repo 自身に project の SessionStart hook を持たせ、 **相手が repo で session を開いた瞬間に、 欠けている物だけ**を
直し方つきで agent に渡す。 揃えば黙る。 規約 = conventions/shared-repo.md#collaborator-check

## 何を置くか (repo の中に。 共同編集者は claude-config を持たないので repo 単体で動く写しを置く)

- `tools/collaborator-check/collaborator-check.sh` = 正本 templates/shared-project/collaborator-check/ の写し
- `.collaborator-check.conf` = この repo が要る物 (書式 = collaborator-check.sh の冒頭)
- `.claude/settings.json` = SessionStart hook の 1 entry (既存の設定は残して足す)
- `.gitignore` = `!.claude/settings.json` (global の ignore が `.claude/*` を落としていても追跡されるように)

## 使い方

    install-collaborator-check.py install <repo> [--item '<conf の 1 行>' ...] [--dry-run]
    install-collaborator-check.py check <repo>      # 写しが正本と同じか・hook と conf があるか・settings.json が追跡できるか
    install-collaborator-check.py --selftest        # 合成の repo で、 欠けた物だけ出る・初回だけ読む節が出る・冪等 まで確かめる

`--item` の例: `--item 'file ~/.secrets/svc-token SVC_TOKEN_FILE -- 自分の token を発行して置く'`
(その service を使わない人は SVC_TOKEN_FILE=none で黙らせられる = 満たせない ❌ を毎回出し続けない)
`--item 'repo tool-repo https://github.com/<owner>/tool-repo TOOL_REPO_DIR -- 道具'` = この repo の隣に無ければ
session 開始時に clone し、 あれば 20 時間に 1 回 fast-forward で最新にする (人に clone を頼まない。 URL は https:// か file://)
(既に同じ行が conf にあれば足さない)。 commit と push はしない。 CLAUDE.md に足す文面は最後に出す (保護 file なので書かない)。
`--item 'python tools/py -- 計算と検算'` = この repo の Python の入口 (正本 templates/shared-project/python-env/py) を
`tools/py` に写し、 session 開始時にその `--venv-check` を聞く (宣言の版の Python がこの機械に無い時だけ ❌)。 宣言の
`.python-version` が無ければ `--python-version 3.13` で書く (無いままなら言う)。 `.venv/` を ignore に足す。 既に別の
`tools/py` があれば置き換えず差分の扱いを言う (中身を見て置き換えるなら `--replace-python-wrapper`)。
規約 = conventions/python-env.md
`--item 'board board AI_COLLABORATION_DIR -- 掲示板の対応待ち'` = この repo の中の掲示板 (`board/`) で要注意の thread
(引受待ち・検収待ち・質問) を、 相手の session の冒頭に出す (engine = 隣の ai-collaboration、 手元の写しを読む。
実測: 共同研究者側の session は engine を持つだけで掲示板を見ず、 依頼が止まったままだった)。
`--item 'once <印の名前> -- <伝える文>'` = その文を人ごとに 1 回だけ出す (もう使っている人にも届く)。 係の窓の案内
(`DESKS_LINE`) は、 conf を新しく作るときに初めから入る (要らなければ `--no-desks-line`)。 既にある conf には足さない = 入れるなら
`--item "$(python3 scripts/install-collaborator-check.py desks-line)"`。

## 限界

- 走るのは hook を読む agent (Claude Code の project 設定) だけ。 hook を持たない agent (Codex ほか) のために、
  repo の CLAUDE.md に「session 開始時に 1 回 `bash tools/collaborator-check/collaborator-check.sh`」 を書く (出す文面に含めてある)
- Claude Code は repo の project 設定の hook を、 その repo を信頼した後に走らせる (初回の確認は相手の画面に出る)
- 確かめるのは「file がある (空でない)」 「command がある」 まで。 token が有効かは見ない (各 service の検査に任せる)
- repo の clone と更新は network が無いと失敗する (❌ / ⚠️ で直し方を出す)。 Codex の sandbox のように network の無い
  agent では、 user の terminal で 1 回 `bash tools/collaborator-check/collaborator-check.sh` を打つ
"""
from __future__ import annotations

import argparse
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "shared-project" / "collaborator-check"
SCRIPT = "collaborator-check.sh"
TOOLS = Path("tools") / "collaborator-check"
CONF = ".collaborator-check.conf"
HOOK_CMD = 'bash "$CLAUDE_PROJECT_DIR/tools/collaborator-check/collaborator-check.sh"'
GITIGNORE_LINE = "!.claude/settings.json"
KINDS = ("file", "command", "read", "once", "repo", "board", "python")
PY_TEMPLATE = TEMPLATE.parent / "python-env" / "py"

CONF_HEADER = """# .collaborator-check.conf — この共有リポを各自の手元で使うのに要るもの
# 書式と挙動の正本 = tools/collaborator-check/collaborator-check.sh の冒頭
# (仕組みの正本 = claude-config の conventions/shared-repo.md#collaborator-check)
"""

CLAUDE_MD_TEXT = """- **手元の準備は session 開始時に自動で点検される** = `tools/collaborator-check/collaborator-check.sh`
  (Claude Code の project hook = `.claude/settings.json`。 要る物の一覧 = `.collaborator-check.conf`)。
  欠けた物があれば直し方つきで出るので、 agent はそれを user に伝える。 隣に要る repo (conf の `repo` 行) は
  無ければその場で clone され、 あれば最新に保たれる。 hook を持たない agent (Codex ほか) は
  session 開始時に 1 回 `bash tools/collaborator-check/collaborator-check.sh` を実行する。
  仕組みの正本 = [claude-config/conventions/shared-repo.md#collaborator-check](https://github.com/<owner>/claude-config/blob/main/conventions/shared-repo.md#collaborator-check)"""


# 人が読む入口 (README) に足す 1 行。 CLAUDE.md には入れない = AI が毎回読む面に、 人が 1 度知れば足りる案内を置かない
README_TEXT = """AI との仕事は、相談・書き込み・確かめを別々の窓に分けて進められます（使うかは自由です）。使い方の 1 枚: https://github.com/<owner>/ai-collaboration/blob/main/docs/desks-quickstart.md"""


# 新しい共有リポの conf に初めから入れる行 = もう使っている人の session にも、 人ごとに 1 回だけ頁のことを伝える
DESKS_LINE = ("once desks-quickstart -- この repo では、AI との仕事を係の窓に分けて進める形が使えます。使うかは自由です。"
              "使い方の 1 枚 = https://github.com/odakin/ai-collaboration/blob/main/docs/desks-quickstart.md")


CLAUDE_MD_PY_TEXT = """- **Python は `tools/py` から起動する** (`tools/py script.py`)。 版の宣言 = `.python-version`、 依存 = `requirements.txt`。
  venv は初回の実行で自動で作られ、 requirements が変われば追従する。 宣言の版の Python がこの機械に無ければ
  `tools/py` が入れ方を言って止まる (版を外した venv を手で作らない)。 検算の script は `.venv/bin/python` を直書きせず
  `tools/py` を通し、 一括で回すときは先頭で `tools/py --venv-ensure` を 1 回。
  仕組みと環境ごとの挙動の正本 = [claude-config/conventions/python-env.md](https://github.com/<owner>/claude-config/blob/main/conventions/python-env.md)"""


def _validate_item(item: str) -> str:
    item = item.strip()
    kind = item.split(None, 1)[0] if item else ""
    if kind not in KINDS:
        sys.exit(f"--item の種類が不明: {item!r} (使えるのは {', '.join(KINDS)})")
    if kind in ("file", "command") and " -- " not in item:
        sys.exit(f"--item に直し方 ( -- の後) が無い: {item!r}")
    if kind == "once":
        parts = item.split(" -- ", 1)[0].split()
        if " -- " not in item or len(parts) != 2 or not re.fullmatch(r"[A-Za-z0-9_-]+", parts[1]):
            sys.exit(f"--item once は 'once <印の名前 (英数字と - _)> -- <伝える文>': {item!r}")
    if kind == "python":
        parts = item.split(" -- ", 1)[0].split()
        if " -- " not in item or len(parts) > 2:
            sys.exit(f"--item python は 'python [<入口の path>] -- <何に使うか>': {item!r}")
        if len(parts) == 2 and (parts[1].startswith("/") or ".." in parts[1]):
            sys.exit(f"--item python の入口は repo の中の相対 path だけ: {item!r}")
    if kind == "repo":
        parts = item.split(" -- ", 1)[0].split()
        if len(parts) < 3 or "/" in parts[1] or parts[1] in (".", "..") or parts[1].startswith("-"):
            sys.exit(f"--item repo は 'repo <dir 名> <clone URL> [<環境変数>] -- <何に使うか>': {item!r}")
        if not parts[2].startswith(("https://", "file://")):
            sys.exit(f"--item repo の URL は https:// か file:// だけ: {item!r}")
    return item


def _load_settings(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        sys.exit(f"{path} が JSON として読めない ({e})。 手で直してから再実行")


def _has_hook(settings: dict) -> bool:
    for group in settings.get("hooks", {}).get("SessionStart", []) or []:
        for h in group.get("hooks", []) or []:
            if h.get("command") == HOOK_CMD:
                return True
    return False


def _python_wrappers(lines: list[str]) -> list[str]:
    """conf の python 行 (と --item) から入口の相対 path を出す (既定 tools/py)。"""
    out = []
    for line in lines:
        head = line.split(" -- ", 1)[0].split()
        if head and head[0] == "python":
            out.append(head[1] if len(head) > 1 else "tools/py")
    return out


def _install_python(repo: Path, wrappers: list[str], pyver: str | None, replace: bool, dry: bool,
                    actions: list[str]) -> None:
    for w in wrappers:
        dst = repo / w
        if not dst.exists():
            actions.append(f"写す: {w} (Python の入口)")
            if not dry:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(PY_TEMPLATE, dst)
                dst.chmod(0o755)
        elif not filecmp.cmp(PY_TEMPLATE, dst, shallow=False):
            if replace:
                actions.append(f"置き換える: {w} (正本と違っていた。 --replace-python-wrapper)")
                if not dry:
                    shutil.copyfile(PY_TEMPLATE, dst)
                    dst.chmod(0o755)
            else:
                actions.append(f"⚠️ {w} が既にあり正本と違う → 置き換えていない。 中身を見て (repo 独自の処理が無いか) "
                               f"置き換えるなら --replace-python-wrapper")
    pv = repo / ".python-version"
    if not pv.exists():
        if pyver:
            actions.append(f"作る: .python-version ({pyver})")
            if not dry:
                pv.write_text(pyver.strip() + "\n")
        else:
            actions.append("⚠️ .python-version が無い → 作者が検算を通した Python の版を 1 行で書く (--python-version 3.13 で書ける)。 "
                           "固定した依存が要る下限 = scripts/python-pin-floor.py requirements.txt")
    elif pyver and pv.read_text().split()[:1] != [pyver.strip()]:
        actions.append(f"⚠️ .python-version は既に {pv.read_text().strip()!r} → 書き換えていない (変えるなら手で)")
    r = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".venv/"], capture_output=True)
    if r.returncode != 0:
        actions.append("足す: .gitignore に .venv/")
        if not dry:
            gi = repo / ".gitignore"
            t = gi.read_text() if gi.exists() else ""
            if t and not t.endswith("\n"):
                t += "\n"
            gi.write_text(t + "\n# repo の Python の venv (tools/py が作る)\n.venv/\n")


def install(repo: Path, items: list[str], dry: bool, pyver: str | None = None, replace_py: bool = False,
            desks: bool = True) -> int:
    repo = repo.resolve()
    if not (repo / ".git").exists():
        sys.exit(f"git repo ではない: {repo}")
    items = [_validate_item(i) for i in items]
    actions: list[str] = []

    # 1. 写し
    dst = repo / TOOLS / SCRIPT
    src = TEMPLATE / SCRIPT
    if not dst.exists() or not filecmp.cmp(src, dst, shallow=False):
        actions.append(f"写す: {TOOLS / SCRIPT}")
        if not dry:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            dst.chmod(0o755)

    # 2. conf
    conf = repo / CONF
    existing = conf.read_text().splitlines() if conf.exists() else []
    if desks and not conf.exists() and DESKS_LINE not in items:
        items = items + [DESKS_LINE]
    new_lines = [i for i in items if i not in [l.strip() for l in existing]]
    if not conf.exists():
        actions.append(f"作る: {CONF} (項目 {len(new_lines)})")
        if not dry:
            conf.write_text(CONF_HEADER + "".join(l + "\n" for l in new_lines))
    elif new_lines:
        actions.append(f"足す: {CONF} に {len(new_lines)} 行")
        if not dry:
            text = conf.read_text()
            if text and not text.endswith("\n"):
                text += "\n"
            conf.write_text(text + "".join(l + "\n" for l in new_lines))

    # 3. settings.json の hook
    sp = repo / ".claude" / "settings.json"
    settings = _load_settings(sp)
    if not _has_hook(settings):
        actions.append("足す: .claude/settings.json の SessionStart hook")
        if not dry:
            settings.setdefault("hooks", {}).setdefault("SessionStart", []).append(
                {"hooks": [{"type": "command", "command": HOOK_CMD}]})
            sp.parent.mkdir(parents=True, exist_ok=True)
            sp.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n")

    # 4. .gitignore
    gi = repo / ".gitignore"
    gi_text = gi.read_text() if gi.exists() else ""
    if GITIGNORE_LINE not in gi_text.splitlines():
        actions.append(f"足す: .gitignore に {GITIGNORE_LINE}")
        if not dry:
            if gi_text and not gi_text.endswith("\n"):
                gi_text += "\n"
            gi.write_text(gi_text + "\n# collaborator-check の project hook は共有する (global の .claude/* ignore を打ち消す)\n"
                          + GITIGNORE_LINE + "\n")

    # 5. Python の入口 (python 行があるとき)
    conf_lines = [l.strip() for l in conf.read_text().splitlines()] if conf.exists() else []
    wrappers = sorted(set(_python_wrappers(conf_lines + items)))
    if wrappers:
        _install_python(repo, wrappers, pyver, replace_py, dry, actions)

    head = "[dry-run] " if dry else ""
    if actions:
        for a in actions:
            print(f"{head}{a}")
    else:
        print("変更なし (既に入っている)")
    print("\nrepo の CLAUDE.md (共同編集者向けの節) に足す文面 (<owner> を埋める):\n" + CLAUDE_MD_TEXT)
    if wrappers:
        print(CLAUDE_MD_PY_TEXT.replace("tools/py", wrappers[0]))
    print("\nrepo の README (人が読む入口) に足す 1 行 (<owner> を埋める):\n" + README_TEXT)
    return 0


def check(repo: Path) -> int:
    repo = repo.resolve()
    probs: list[str] = []
    dst = repo / TOOLS / SCRIPT
    if not dst.exists():
        probs.append(f"{TOOLS / SCRIPT} が無い")
    elif not filecmp.cmp(TEMPLATE / SCRIPT, dst, shallow=False):
        probs.append(f"{TOOLS / SCRIPT} が正本と違う (= install で配り直す)")
    if not (repo / CONF).exists():
        probs.append(f"{CONF} が無い")
    sp = repo / ".claude" / "settings.json"
    if not _has_hook(_load_settings(sp)):
        probs.append(".claude/settings.json に SessionStart hook が無い")
    r = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".claude/settings.json"])
    if r.returncode == 0:
        probs.append(".claude/settings.json が ignore されている (= 共同編集者に届かない)")
    conf_lines = [l.strip() for l in (repo / CONF).read_text().splitlines()] if (repo / CONF).exists() else []
    for w in sorted(set(_python_wrappers(conf_lines))):
        dst = repo / w
        if not dst.exists():
            probs.append(f"{w} (Python の入口) が無い")
        elif not filecmp.cmp(PY_TEMPLATE, dst, shallow=False):
            probs.append(f"{w} が正本 (templates/shared-project/python-env/py) と違う (= install --replace-python-wrapper で配り直す)")
        if not (repo / ".python-version").exists():
            probs.append(".python-version (Python の版の宣言) が無い")
        if subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".venv/"], capture_output=True).returncode != 0:
            probs.append(".venv/ が ignore されていない")
    for p in probs:
        print(f"❌ {p}")
    if not probs:
        print("✅ collaborator-check は入っていて正本と同じ")
    return 1 if probs else 0


def selftest() -> int:
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        repo = td / "repo"
        repo.mkdir()
        env = dict(os.environ, HOME=str(td / "home"), GIT_CONFIG_GLOBAL="/dev/null")
        (td / "home").mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env)
        # global の ignore を模す
        (repo / ".git" / "info" / "exclude").write_text(".claude/*\n")
        items = ["read README.md §はじめに -- 最初に読む",
                 "file ~/.secrets/selftest-token SELFTEST_TOKEN_FILE -- token を置く",
                 "command definitely-not-a-command-xyz -- 入れる"]
        argv = [sys.executable, __file__, "install", str(repo), "--no-desks-line"]
        for i in items:
            argv += ["--item", i]
        subprocess.run(argv, check=True, env=env, capture_output=True)
        subprocess.run(argv, check=True, env=env, capture_output=True)  # 冪等
        settings = json.loads((repo / ".claude" / "settings.json").read_text())
        n = sum(1 for g in settings["hooks"]["SessionStart"] for h in g["hooks"] if h["command"] == HOOK_CMD)
        if n != 1:
            fails.append(f"hook entry が {n} 個 (1 個のはず)")
        conf_lines = [l for l in (repo / CONF).read_text().splitlines() if l and not l.startswith("#")]
        if conf_lines != items:
            fails.append(f"conf の項目が違う: {conf_lines}")
        if subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".claude/settings.json"], env=env).returncode == 0:
            fails.append("settings.json が ignore されたまま")

        sh = repo / TOOLS / SCRIPT

        def run(*a, extra=None):
            e = dict(env, **(extra or {}))
            return subprocess.run(["bash", str(sh), *a], capture_output=True, text=True, env=e).stdout

        out1 = run()
        if "📖 README.md §はじめに" not in out1 or "❌ ~/.secrets/selftest-token" not in out1 \
                or "❌ definitely-not-a-command-xyz" not in out1:
            fails.append(f"初回の出力が違う:\n{out1}")
        out2 = run()
        if "📖" in out2 or "❌ definitely-not-a-command-xyz" not in out2:
            fails.append(f"2 回目は読む節が消え、 欠けた物は残るはず:\n{out2}")
        tok = td / "tok"
        tok.write_text("x")
        out3 = run(extra={"SELFTEST_TOKEN_FILE": str(tok)})
        if "selftest-token" in out3 or "SELFTEST_TOKEN_FILE" in out3:
            fails.append(f"環境変数で置いた token が見えていない:\n{out3}")
        out3b = run(extra={"SELFTEST_TOKEN_FILE": "none"})
        if "selftest-token" in out3b:
            fails.append(f"環境変数 = none なのに token の ❌ が出た:\n{out3b}")
        (td / "home" / ".secrets").mkdir()
        (td / "home" / ".secrets" / "selftest-token").write_text("x")
        out4 = run(extra={"PATH": f"{td}:{env['PATH']}"})
        fake = td / "definitely-not-a-command-xyz"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        out5 = run(extra={"PATH": f"{td}:{env['PATH']}"})
        if out5.strip():
            fails.append(f"全部揃ったら黙るはず:\n{out5}")
        out6 = run("--all", extra={"PATH": f"{td}:{env['PATH']}"})
        if "✅" not in out6 or "📖" not in out6:
            fails.append(f"--all は ✅ と読む節を出すはず:\n{out6}")
        if "❌ ~/.secrets/selftest-token" in out4:
            fails.append(f"~ の展開が効いていない:\n{out4}")
        # repo: 隣に無ければ clone、 あれば 20 時間に 1 回 fast-forward (重ならない作業中の変更は残して進める)、
        # 進められず手元の変更があれば PR の道 (層1 の道具が言うときだけ)
        pathenv = {"PATH": f"{td}:{env['PATH']}"}
        remote, seed = td / "remote.git", td / "seed"
        genv = dict(env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                    GIT_AUTHOR_DATE="2026-01-01T00:00:00", GIT_COMMITTER_DATE="2026-01-01T00:00:00")
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, env=env)
        subprocess.run(["git", "--git-dir", str(remote), "symbolic-ref", "HEAD", "refs/heads/main"], check=True, env=env)
        subprocess.run(["git", "init", "-q", str(seed)], check=True, env=env)

        def publish(text: str) -> None:
            (seed / "f.txt").write_text(text)
            subprocess.run(["git", "-C", str(seed), "add", "f.txt"], check=True, env=genv)
            subprocess.run(["git", "-C", str(seed), "commit", "-q", "-m", text], check=True, env=genv)
            subprocess.run(["git", "-C", str(seed), "push", "-q", str(remote), "HEAD:refs/heads/main"],
                           check=True, env=genv, capture_output=True)

        publish("v1")
        subprocess.run([sys.executable, __file__, "install", str(repo), "--item",
                        f"repo toolrepo file://{remote} TOOLREPO_DIR -- 道具"], check=True, env=env, capture_output=True)
        sib = td / "toolrepo"
        out7 = run(extra=pathenv)
        if "📥 toolrepo" not in out7 or not (sib / "f.txt").exists():
            fails.append(f"隣に無い repo を clone して 📥 を出すはず:\n{out7}")
        if run(extra=pathenv).strip():
            fails.append("clone の直後の session は黙るはず")
        publish("v2")
        run(extra=pathenv)
        if (sib / "f.txt").read_text() != "v1":
            fails.append("20 時間以内なのに pull した")
        stamp = sib / ".git" / "collaborator-check.pulled"
        os.utime(stamp, (0, 0))
        out8 = run(extra=pathenv)
        if (sib / "f.txt").read_text() != "v2" or out8.strip():
            fails.append(f"20 時間を過ぎたら黙って fast-forward するはず:\n{out8}")
        publish("v3")
        os.utime(stamp, (0, 0))
        (sib / "wip.txt").write_text("作業中")
        out9 = run(extra=pathenv)
        if (sib / "f.txt").read_text() != "v3" or (sib / "wip.txt").read_text() != "作業中" or out9.strip():
            fails.append(f"重ならない作業中の変更は残したまま黙って fast-forward するはず:\n{out9}")
        (sib / "wip.txt").unlink()
        publish("v4")
        os.utime(stamp, (0, 0))
        (sib / "f.txt").write_text("手元の書き換え")
        out10 = run(extra=pathenv)
        if (sib / "f.txt").read_text() != "手元の書き換え" or out10.strip():
            fails.append(f"重なる作業中の変更は触らず、 PR の道具が無ければ黙るはず:\n{out10}")
        tooldir = sib / "scripts"  # 層1 の PR の道具の stub (= その clone に upstream へ入っていない変更があると言う)
        tooldir.mkdir()
        (tooldir / "upstream-pr.py").write_text("print('toolrepo: upstream に入っていない手元の変更')\n")
        os.utime(stamp, (0, 0))
        out11 = run(extra=pathenv)
        if "PR にするか片付ける" not in out11 or "upstream-pr.py" not in out11 or (sib / "f.txt").read_text() != "手元の書き換え":
            fails.append(f"最新にできず手元の変更があれば、 触らずに PR の道を出すはず:\n{out11}")
        shutil.rmtree(tooldir)
        subprocess.run(["git", "-C", str(sib), "checkout", "-q", "--", "f.txt"], check=True, env=env)
        if run(extra=dict(pathenv, TOOLREPO_DIR="none")).strip():
            fails.append("環境変数 = none なのに repo の行を出した")
        bad = subprocess.run([sys.executable, __file__, "install", str(repo), "--item",
                              "repo x http://example.invalid/x -- y"], env=env, capture_output=True)
        if bad.returncode == 0:
            fails.append("http:// の repo を受け付けた")
        # python: 入口を写す・宣言が無ければ言う・.venv/ を ignore・session 開始で --venv-check を聞く
        pyitem = ["--item", "python tools/py -- 計算と検算"]
        r = subprocess.run([sys.executable, __file__, "install", str(repo), *pyitem], env=env, capture_output=True, text=True)
        if not (repo / "tools" / "py").exists() or ".python-version が無い" not in r.stdout:
            fails.append(f"python 行で入口を写し、 宣言が無いことを言うはず:\n{r.stdout}{r.stderr}")
        if subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".venv/"], env=env).returncode != 0:
            fails.append(".venv/ が ignore に入っていない")
        r = subprocess.run([sys.executable, __file__, "check", str(repo)], capture_output=True, text=True, env=env)
        if r.returncode == 0 or ".python-version" not in r.stdout:
            fails.append(f"宣言が無いのに check が通った:\n{r.stdout}")
        realv = "%d.%d" % sys.version_info[:2]
        subprocess.run([sys.executable, __file__, "install", str(repo), *pyitem, "--python-version", realv],
                       env=env, capture_output=True, check=True)
        if (repo / ".python-version").read_text().strip() != realv:
            fails.append("--python-version で宣言が書かれていない")
        pyenv_ok = dict(pathenv, REPO_PY_SEARCH=sys.executable, REPO_PY_UV="none", REPO_PY_NATIVE_ARCH="any")
        if "Python" in run(extra=pyenv_ok):
            fails.append(f"作れる Python があるのに Python の行が出た:\n{run(extra=pyenv_ok)}")
        out_py = run(extra=dict(pathenv, REPO_PY_SEARCH=str(td / "no-python"), REPO_PY_UV="none"))
        if "❌ Python:" not in out_py:
            fails.append(f"宣言の版の Python が無いのに ❌ が出ない:\n{out_py}")
        (repo / "tools" / "py").write_text((repo / "tools" / "py").read_text() + "\n# repo 独自\n")
        r = subprocess.run([sys.executable, __file__, "install", str(repo), *pyitem], env=env, capture_output=True, text=True)
        if "既にあり正本と違う" not in r.stdout or "# repo 独自" not in (repo / "tools" / "py").read_text():
            fails.append(f"既にある別の入口を黙って置き換えた / 言わなかった:\n{r.stdout}")
        r = subprocess.run([sys.executable, __file__, "check", str(repo)], capture_output=True, text=True, env=env)
        if r.returncode == 0:
            fails.append("入口が正本と違うのに check が通った")
        subprocess.run([sys.executable, __file__, "install", str(repo), *pyitem, "--replace-python-wrapper"],
                       env=env, capture_output=True, check=True)
        r = subprocess.run([sys.executable, __file__, "check", str(repo)], capture_output=True, text=True, env=env)
        if r.returncode != 0:
            fails.append(f"check が通らない:\n{r.stdout}")
        sh.write_text(sh.read_text() + "\n# drift\n")
        r = subprocess.run([sys.executable, __file__, "check", str(repo)], capture_output=True, text=True, env=env)
        if r.returncode == 0:
            fails.append("写しを変えたのに check が通った")
        # 上書きの変数に Claude Code・SDK 自身の変数を使った行は読まずに ⚠️ を出す
        # (値の入った CLAUDE_CONFIG_DIR を repo の置き場と取り違えて、 そこへ clone しない)
        ccdir = td / "cc-config-dir"
        (repo / CONF).write_text(
            CONF_HEADER
            + "repo claude-config https://github.com/odakin/claude-config CLAUDE_CONFIG_DIR -- 規約\n"
            + "file ~/.secrets/selftest-token CLAUDE_CODE_TOKEN_FILE -- token を置く\n"
            + "board board ANTHROPIC_BOARD_DIR -- 掲示板の対応待ち\n"
            + f"repo toolrepo file://{remote} CLAUDE_PROJECT_DIR -- 道具\n"
            + "file ~/.secrets/selftest-token CLAUDE_AGENT_SDK_TOKEN_FILE -- token を置く\n")
        out_r = run(extra=dict(pathenv, CLAUDE_CONFIG_DIR=str(ccdir), CLAUDE_CODE_TOKEN_FILE=str(tok),
                               CLAUDE_PROJECT_DIR=str(repo), CLAUDE_AGENT_SDK_TOKEN_FILE=str(tok)))
        for var, sug in (("CLAUDE_CONFIG_DIR", "CLAUDE_CONFIG_REPO_DIR"),
                         ("CLAUDE_CODE_TOKEN_FILE", "SELFTEST_TOKEN_FILE"),
                         ("ANTHROPIC_BOARD_DIR", "AI_COLLABORATION_DIR"),
                         ("CLAUDE_PROJECT_DIR", "TOOLREPO_REPO_DIR"),
                         ("CLAUDE_AGENT_SDK_TOKEN_FILE", "SELFTEST_TOKEN_FILE")):
            if not any(l.lstrip().startswith("⚠️") and f"変数 {var} は" in l and f"例 {sug}" in l
                       for l in out_r.splitlines()):
                fails.append(f"{var} の行で ⚠️ と代わりの名前 {sug} が出ない:\n{out_r}")
        if ccdir.exists() or (td / "claude-config").exists():
            fails.append("Claude Code の変数を使った repo 行を読んで clone した")
        # 同じ行で名前を変えれば止めない (接頭の境目 = CLAUDE_CODEX_ は CLAUDE_CODE_ に当たらない。
        # 名前は完全一致 = CLAUDE_PID_FILE は CLAUDE_PID に当たらない)
        (repo / CONF).write_text(
            CONF_HEADER
            + "repo claude-config https://github.com/odakin/claude-config CLAUDE_CONFIG_REPO_DIR -- 規約\n"
            + "file ~/.secrets/selftest-token CLAUDE_CODEX_TOKEN_FILE -- token を置く\n"
            + "file ~/.secrets/selftest-token CLAUDE_PID_FILE -- pid を置く\n"
            + "board board AI_COLLABORATION_DIR -- 掲示板の対応待ち\n")
        ok_env = dict(pathenv, CLAUDE_CONFIG_DIR=str(ccdir), CLAUDE_CONFIG_REPO_DIR="none")
        out_n = run("--all", extra=ok_env)
        if "⚠️" in out_n or "⏭ claude-config は使わない" not in out_n \
                or "✅ ~/.secrets/selftest-token がある" not in out_n:
            fails.append(f"Claude Code の変数でない名前の行を止めた / 読まなかった:\n{out_n}")
        if run(extra=ok_env).strip():
            fails.append(f"揃っているのに出力した:\n{run(extra=ok_env)}")
        # board: 読めなかったら黙らず ⚠️ (engine が無い / python 3 が無い / 表示の script が落ちた)、 古い engine は今までの形で読む
        (repo / "board").mkdir(exist_ok=True)
        (repo / "board" / "board.json").write_text('{"board_format": 1}\n')
        eng = td / "stub-engine"
        (eng / "board").mkdir(parents=True)
        (eng / "board" / "board-session-start.py").write_text(
            "import os, sys\n"
            "mode = os.environ.get('STUB_MODE', 'ok')\n"
            "if mode == 'old' and '--sync-fallback' in sys.argv: sys.stderr.write('unrecognized arguments\\n'); sys.exit(2)\n"
            "if mode == 'fail': sys.stderr.write('UnicodeEncodeError: cp932\\n'); sys.exit(1)\n"
            "print('掲示板: 要注意 1 thread — 記録:')\n"
            "print('📨 role-p-x 対応待ち [引受待ち] p/t-board — ' + ' '.join(a for a in sys.argv[1:] if a.startswith('--')))\n")
        (repo / CONF).write_text(CONF_HEADER + "board board STUB_ENGINE_DIR -- 掲示板の対応待ち\n")
        benv = dict(pathenv, STUB_ENGINE_DIR=str(eng), COLLAB_CHECK_PYTHONS=sys.executable)
        out_b = run(extra=benv)
        if "p/t-board" not in out_b or "--sync-fallback" not in out_b or "claim か note を 1 行" not in out_b:
            fails.append(f"掲示板の要注意を --sync-fallback で読んで出すはず:\n{out_b}")
        out_b = run(extra=dict(benv, STUB_MODE="old"))
        if "p/t-board" not in out_b or "--no-sync" not in out_b or "⚠️" in out_b:
            fails.append(f"古い engine (exit 2) は --no-sync で読み直すはず:\n{out_b}")
        out_b = run(extra=dict(benv, STUB_MODE="fail"))
        if "⚠️ 掲示板を読めなかった" not in out_b or "exit 1" not in out_b or "cp932" not in out_b:
            fails.append(f"表示の script が落ちたら黙らず理由つきの ⚠️ を出すはず:\n{out_b}")
        out_b = run(extra=dict(benv, STUB_ENGINE_DIR=str(td / "no-engine")))
        if "⚠️ 掲示板の道具が無い" not in out_b:
            fails.append(f"engine が無ければ黙らず ⚠️ を出すはず:\n{out_b}")
        store = td / "store-alias"
        store.mkdir()
        (store / "python3").write_text("#!/bin/sh\necho Python\n")   # Windows の Store の alias の真似 = 何もせず成功
        (store / "python3").chmod(0o755)
        out_b = run(extra=dict(benv, COLLAB_CHECK_PYTHONS=str(store / "python3")))
        if "⚠️ 掲示板を読む python 3 が見つからない" not in out_b or "p/t-board" in out_b:
            fails.append(f"Store の alias しか無ければ使わず ⚠️ を出すはず:\n{out_b}")
        (repo / "board" / "board.json").unlink()
        if run(extra=dict(benv, STUB_MODE="fail")).strip():
            fails.append("掲示板の無い clone で board 行が何か出した")
        # once: 人ごとに 1 回だけ (別の clone・別の共有リポでも出し直さない)、 人のいない実行では出さず印も付けない、
        # 印を置けなければ黙る、 印は repo に入らない
        (repo / CONF).write_text(CONF_HEADER + DESKS_LINE + "\n")
        state = td / "home" / ".local" / "state" / "collaborator-check"
        oenv = {"CLAUDE_CODE_ENTRYPOINT": "cli", "XDG_STATE_HOME": ""}
        text = DESKS_LINE.split(" -- ", 1)[1]
        if run(extra=dict(oenv, CLAUDE_CODE_ENTRYPOINT="sdk-cli")).strip() or state.exists():
            fails.append("人のいない実行で once を出したか、 印を付けた")
        if run(extra=dict(oenv, CLAUDE_CODE_REMOTE="true")).strip() or state.exists():
            fails.append("印の残らない cloud の session で once を出したか、 印を付けた")
        if text not in run("--all", extra=oenv) or state.exists():
            fails.append("--all は once の文を出し、 印は付けないはず")
        out_o = run(extra=oenv)
        if out_o.count(text) != 1 or "二度と言わない" not in out_o or "🧩" in out_o:
            fails.append(f"once の 1 回目に文が 1 つだけ出るはず:\n{out_o}")
        if run(extra=oenv).strip():
            fails.append("once が 2 回目にも出た")
        st = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "-uall"], capture_output=True, text=True, env=env)
        if "once" in st.stdout:
            fails.append(f"once の印が repo の file として見える:\n{st.stdout}")
        repo2 = td / "repo2"
        subprocess.run(["git", "init", "-q", str(repo2)], check=True, env=env)
        subprocess.run([sys.executable, __file__, "install", str(repo2)], check=True, env=env, capture_output=True)
        if DESKS_LINE not in (repo2 / CONF).read_text().splitlines():
            fails.append("新しく作る conf に係の窓の案内の行が入っていない")

        def run2(**extra):
            return subprocess.run(["bash", str(repo2 / TOOLS / SCRIPT)], capture_output=True, text=True,
                                  env=dict(env, **dict(oenv, **extra)))

        if run2().stdout.strip():
            fails.append("別の共有リポで同じ once を出し直した")
        noent = td / "not-a-dir"
        noent.write_text("")   # HOME の下に印を置けない機械 = .git の中の印で 1 回だけ
        first, second = run2(HOME=str(noent)), run2(HOME=str(noent))
        if text not in first.stdout or second.stdout.strip() or first.returncode or second.returncode:
            fails.append(f"HOME に書けないとき .git の印で 1 回だけのはず:\n{first.stdout}\n--\n{second.stdout}")
        (state / "once-desks-quickstart").unlink(missing_ok=True)
        if run2().stdout.strip():
            fails.append(".git の印だけが在るのに、 HOME に書けるようになったら出し直した")
        (repo2 / ".git" / "collaborator-check.once-desks-quickstart").unlink(missing_ok=True)
        (repo2 / ".git").chmod(0o555)
        try:
            silent = run2(HOME=str(noent))
        finally:
            (repo2 / ".git").chmod(0o755)
        if os.geteuid() != 0 and (silent.stdout.strip() or silent.returncode):
            fails.append(f"印をどこにも置けないなら、 出さずに終了値 0 のはず:\n{silent.stdout}")
        (repo2 / CONF).write_text(CONF_HEADER + "once ../x -- y\n")
        if "once の印の名前" not in run2().stdout:
            fails.append("使えない印の名前の once 行を黙って読んだ")
        bad = subprocess.run([sys.executable, __file__, "install", str(repo2), "--item", "once a/b -- y"],
                             env=env, capture_output=True)
        if bad.returncode == 0:
            fails.append("使えない印の名前の once を受け付けた")
        # conf が無い repo では何も出さない
        (repo / CONF).unlink()
        if run().strip():
            fails.append("conf が無いのに出力した")
    for f in fails:
        print(f"FAIL: {f}")
    print("selftest:", "OK" if not fails else f"{len(fails)} 件失敗")
    return 1 if fails else 0


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("install")
    pi.add_argument("repo", type=Path)
    pi.add_argument("--item", action="append", default=[])
    pi.add_argument("--dry-run", action="store_true")
    pi.add_argument("--python-version", help="python 行があるとき、 .python-version が無ければこの版で作る (例 3.13)")
    pi.add_argument("--replace-python-wrapper", action="store_true",
                    help="既にある入口 (tools/py) が正本と違っても置き換える (中身を見てから)")
    pi.add_argument("--no-desks-line", action="store_true", help="新しく作る conf に、 係の窓の案内の行 (人ごとに 1 回) を入れない")
    sub.add_parser("desks-line", help="係の窓の案内の行を出す (既にある conf に --item で足すとき)")
    pc = sub.add_parser("check")
    pc.add_argument("repo", type=Path)
    a = ap.parse_args()
    if a.cmd == "install":
        return install(a.repo, a.item, a.dry_run, a.python_version, a.replace_python_wrapper, not a.no_desks_line)
    if a.cmd == "desks-line":
        print(DESKS_LINE)
        return 0
    return check(a.repo)


if __name__ == "__main__":
    sys.exit(main())
