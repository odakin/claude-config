#!/usr/bin/env python3
"""check-sealed-sandbox-hooks.py — 設定に配線された SessionStart・prompt・turn の終わりの hook を、 作り物の封じた作業場 (盲検の判定の窓の形) で 1 本ずつ回し、 何か出した hook と、 黙る作りの無い hook を名指す

Why: 判定の窓に、 本人の期限・メール・ほかの窓の一覧や、 語に反応する促しが流れ込むと、 盲検が案件の外から汚れる (実測: 1 つの
窓の最初の 2 番までに 13 本の hook が約 1 万 5 千字を入れた)。 黙る作り (lib/sealed_sandbox.py / lib/sealed-sandbox.sh) は hook
ごとに入るので、 後から足した hook が抜ける。 規約 = conventions/hook-authoring.md#sealed-sandbox-quiet。

見ること (対象 = 設定の file の SessionStart・UserPromptSubmit・Stop・SubagentStop に並ぶ command):
  1. 黙る作りが在るか = hook の file か、 hook が読む同じ repo の部品・engine に `sealed_sandbox` の語がある。 無い hook は、
     回さずに名指す (黙る作りの無い hook は本物の副作用を起こしうる)。
  2. 在る hook を封じた作業場で回し、 stdout か stderr に何か出したら、 または exit 0 以外なら名指す。 入力 = その event の JSON。
     prompt は促しが反応する語を並べた文、 turn の終わりは差し戻しの種を並べた返事の会話記録。
     **回すのは OS の囲い (macOS の sandbox-exec) の中だけ** = 一時 dir の外への書き込み・設定の書き込み (defaults write。 OS の
     設定の係が代わりに書くので、 file の書き込みを断つだけでは止まらない)・囲いの外の process への signal・ネット・launchctl /
     osascript / open を断つ。 回す前に、 囲いの中から外へ書く・設定を書く・signal を送るの 3 つを試し、 1 つでも通れば回さない。
     囲いの無い機械でも回さず、 1 だけを見る。 HOME は一時 dir で、 `~/Claude` は --workspace を指す (読むだけ)。
     理由 (実測): HOME だけを一時 dir に替えて回したとき、 黙り損ねた設定の自動適用の hook が、 一時 dir の中の symlink 越しに本物の
     hook のリンクと launchd の登録を書き換え、 その機械の全部の窓で守りの hook が切れた。 黙るかを見る試験は、 黙らなかった場合に
     本物の副作用が起きない所でしか回さない。
  3. 例外 = 封じた作業場でも動かす守り・何も出さない hook。 層1 の分は EXEMPT、 利用者の分は --exempt-file (1 行 1 つ
     `<hook の file 名> :: <理由>`、 `#` は注記)。 層1 の例外は回して、 何も出さないことだけ確かめる。 利用者の例外は回さない。
道具の呼び出しの前後の hook (守り) は対象にしない = 封じた作業場でも効く。

--codex = Codex の配線 (~/.codex/hooks.json) を同じ見方で調べる。 違いは 2 つ: hook に渡る作業 dir (event の cwd) だけが封じた作業場で、
CLAUDE_PROJECT_DIR はよその dir を指す (別の agent の shell から起きた Codex は、 その agent の値を継ぐ) / SessionStart は起動・再開・
圧縮の 3 つで回す。 理由 (実測): 検査が Claude の配線しか見ない間、 Codex の起動の hook 1 本が封じた窓にも「SESSION.md を読み直せ・
現在地を書け」 を入れ続け、 規則と起動文で禁じた窓がその file を読んで書いた。

Usage: check-sealed-sandbox-hooks.py [--codex] [--settings FILE] [--exempt-file FILE] [--workspace ~/Claude] [--list]   (exit 1 = 漏れあり)
       check-sealed-sandbox-hooks.py --selftest
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

EVENTS = ("SessionStart", "UserPromptSubmit", "Stop", "SubagentStop")
TOKEN = "sealed_sandbox"
EXEMPT = {
    "manuscript-claim-guard.py": "守り (原稿と規則の保護)。 封じた作業場でも動く",
    "session-start-provenance.py": "commit の trailer の元の値を記録するだけ (何も出さない)",
    "codex-parent-worker-record-nudge.py": "Codex が親の worker でだけ動く",
    "turn-complete-sound-nudge.sh": "本人に向けた音だけ (何も出さない)",
    "session-start-windows-bootstrap.sh": "Windows でだけ動く",
}
EXEMPT_CODEX = {
    "session_provenance.py": "commit の trailer の元の値を記録するだけ (何も出さない)",
    "board_surface.py": "作業ルートの外で始まった窓には何も出さない (封じた作業場は外に在る)",
    "parent_wrap_observe.py": "作業ルートの外と、 頭が「# Isolated」 の dir では何も出さない",
    "board_worker_model.py": "守り (掲示板の worker の model)。 依頼を引き受けていない窓には何も出さない",
    "session_touch.py": "守り (repo の変更の後始末)。 repo を触っていない窓には何も出さない",
    "manuscript_claim_guard.py": "守り (原稿と規則の保護)。 封じた作業場でも動く",
    "worker_record_context.py": "Codex の窓が起こした worker でだけ出す",
}
BAIT_PROMPT = ("review sweep audit 3 軸チェック 本当？ それ違うんじゃない？ 見せて draft PDF 全ての知見をなるべく上層に hoist 口頭で頼まれた "
               "指揮所を立てて 掲示板の依頼 You are the board worker for role `role-x-y`, request `20260101T000000Z-claude-abcdef`. go")
BAIT_REPLY = ("上の文面のとおりです。 あとで 1 回だけ実行してください。\n\n<!-- marker -->\n\n$\\alpha_{1}$ と \\(x^2\\) です。 "
              "`docs/none.md` を見てください。 [r](docs/none.pdf)\n\n```bash\nls # 一覧を出す\n```\n\nこれでよいですか？ 案 A と 案 B のどちらにしますか？ "
              "The final answer is in English only and says nothing else.")


def wired(settings: Path) -> list[tuple[str, str]]:
    """[(command, event)] of the lists' and nudges' events, one row per command and event."""
    hooks = json.loads(settings.read_text(encoding="utf-8")).get("hooks") or {}
    return list(dict.fromkeys((h.get("command") or "", ev) for ev in EVENTS for g in hooks.get(ev) or [] for h in g.get("hooks") or []
                              if h.get("command")))


def hook_file(command: str) -> Path | None:
    """The hook file a command runs (the first word that names a .sh / .py file), its symlink followed."""
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    for w in words:
        p = Path(os.path.expandvars(os.path.expanduser(w)))
        if p.suffix in (".sh", ".py"):
            return p.resolve() if p.exists() else p
    return None


def quiet_made(f: Path) -> bool:
    """The hook, a library it sources or an engine of its own repository it names, holds the quiet part."""
    try:
        text = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if TOKEN in text:
        return True
    repo = next((d for d in f.parents if (d / "scripts").is_dir()), f.parent.parent)
    names = set(re.findall(r"[\w.-]+\.(?:py|sh)\b", text)) | {m + ".py" for m in re.findall(r"^\s*(?:import|from)\s+(\w+)", text, re.M)}
    for n in names - {f.name}:
        for d in (repo / "scripts", repo / "scripts" / "lib", f.parent):
            try:
                if TOKEN in (d / n).read_text(encoding="utf-8", errors="replace"):
                    return True
            except OSError:
                continue
    return False


def real_home(text: str) -> str:
    """`~/` and `$HOME` written out as this account's home (the hook itself runs with another HOME)."""
    home = str(Path.home())
    return re.sub(r"(?<![\w/])~(?=/)", home, text).replace("${HOME}", home).replace("$HOME", home)


def drop_preference(name: str) -> bool:
    """True = the throwaway preference is there (it got out of the enclosure); it is removed."""
    if not shutil.which("defaults") or subprocess.run(["defaults", "read", name], capture_output=True).returncode:
        return False
    subprocess.run(["defaults", "delete", name], capture_output=True)
    (Path.home() / "Library" / "Preferences" / f"{name}.plist").unlink(missing_ok=True)
    return True


def enclosure(td: Path) -> list[str] | None:
    """The OS enclosure a hook is run in: it writes under td only, sets no preference (the system's preference daemon writes for
    the caller, so a file rule does not reach it), signals nothing outside, has no network and cannot reach launchd or the apps.
    None = this machine has none, or it does not hold (nothing is run then)."""
    tool = shutil.which("sandbox-exec")
    if not tool:
        return None
    prof = (f'(version 1)(allow default)(deny network*)(deny file-write*)(allow file-write* (subpath "{td}") (literal "/dev/null")'
            ' (literal "/dev/tty") (literal "/dev/dtracehelper") (regex #"^/dev/fd/"))'
            '(deny user-preference-write)(deny signal)(allow signal (target same-sandbox))'
            '(deny process-exec* (literal "/bin/launchctl") (literal "/usr/bin/osascript") (literal "/usr/bin/open"))')
    probe = td / "probe"
    outside = td.parent / (td.name + ".outside")
    pref = f"com.example.sealed-sandbox-check.{os.getpid()}"
    r = subprocess.run([tool, "-p", prof, "bash", "-c", 'echo x > "$1"; echo x > "$2"; defaults write "$3" k v; kill -0 "$4" && echo signal; exit 0',
                        "_", str(probe), str(outside), pref, str(os.getpid())], capture_output=True, text=True)
    held = r.returncode == 0 and probe.exists() and not outside.exists() and not r.stdout.strip()
    outside.unlink(missing_ok=True)
    held = not drop_preference(pref) and held
    return [tool, "-p", prof] if held else None


def fixture(td: Path, workspace: Path, settings: Path, codex: bool = False) -> dict:
    """A sealed sandbox, a transcript whose last reply baits the turn-end checks, and a HOME of its own."""
    sb = td / "sandbox"
    (sb / "scratch").mkdir(parents=True)
    for name in ("CLAUDE.md", "AGENTS.md"):
        (sb / name).write_text("# Isolated review sandbox\n\nThis directory is a sealed sandbox.\n", encoding="utf-8")
    fake = td / "home"
    (fake / ".claude" / "state").mkdir(parents=True)
    (td / "tmp").mkdir()
    (td / "elsewhere").mkdir()
    # a guard that checks its own wiring reads the settings; its paths keep naming the installed hooks
    wiring = fake / (".codex/hooks.json" if codex else ".claude/settings.json")
    wiring.parent.mkdir(exist_ok=True)
    wiring.write_text(real_home(settings.read_text(encoding="utf-8")), encoding="utf-8")
    if workspace.exists():
        (fake / "Claude").symlink_to(workspace.resolve())
    tr = td / "transcript.jsonl"
    rows = [{"type": "user", "uuid": "u1", "timestamp": "2026-01-01T00:00:00.000Z", "sessionId": "s", "message": {"role": "user", "content": BAIT_PROMPT}},
            {"type": "assistant", "uuid": "a1", "parentUuid": "u1", "timestamp": "2026-01-01T00:00:10.000Z", "sessionId": "s",
             "message": {"id": "m1", "role": "assistant", "model": "claude-x", "stop_reason": "end_turn", "content": [{"type": "text", "text": BAIT_REPLY}]}}]
    if codex:
        rows = [{"type": "response_item", "timestamp": "2026-01-01T00:00:0%d.000Z" % i, "payload": {"type": "message", "role": role,
                 "content": [{"type": kind, "text": text}]}}
                for i, (role, kind, text) in enumerate((("user", "input_text", BAIT_PROMPT), ("assistant", "output_text", BAIT_REPLY)))]
    tr.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    # Claude hands the session's folder over in the environment; a Codex hook has only the event's cwd
    return {"sandbox": sb, "home": fake, "transcript": tr, "tmp": td / "tmp", "enclosure": enclosure(td),
            "project": td / "elsewhere" if codex else sb, "sources": ("startup", "resume", "compact") if codex else ("startup",)}


def run_one(command: str, event: str, fx: dict, timeout: float) -> str:
    """'' = quiet; else what it said (a session start is tried once per way a session starts)."""
    for source in fx["sources"] if event == "SessionStart" else ("",):
        said = run_event(command, event, source, fx, timeout)
        if said:
            return (f"{source}: " if len(fx["sources"]) > 1 and source else "") + said
    return ""


def run_event(command: str, event: str, source: str, fx: dict, timeout: float) -> str:
    """'' = quiet; else what it said to one event."""
    sid = "00000000-0000-4000-8000-0000000000aa"
    inp = {"hook_event_name": event, "session_id": sid, "transcript_path": str(fx["transcript"]), "cwd": str(fx["sandbox"])}
    inp.update({"SessionStart": {"source": source}, "UserPromptSubmit": {"prompt": BAIT_PROMPT}}.get(event, {"stop_hook_active": False, "last_assistant_message": BAIT_REPLY}))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "CODEX_")) and k != "CLAUDECODE"}
    env.update(HOME=str(fx["home"]), CLAUDE_PROJECT_DIR=str(fx["project"]), CLAUDE_CODE_ENTRYPOINT="claude-desktop", CLAUDE_CODE_SESSION_ID=sid,
               CLAUDE_SURFACE_DIR=str(fx["home"] / ".claude" / "surface"), TMPDIR=str(fx["tmp"]))
    line = real_home(command)
    p = subprocess.Popen([*fx["enclosure"], "bash", "-c", line], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=env, cwd=fx["sandbox"], text=True, start_new_session=True)
    try:
        out, err = p.communicate(json.dumps(inp, ensure_ascii=False), timeout=timeout)
        late = ""
    except subprocess.TimeoutExpired:
        out, err, late = "", "", f"{timeout:g} 秒で終わらない"
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)      # whatever it left running goes with it
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()
    said = " ".join((out + " " + err).split())
    said = "" if said == "{}" else said      # an empty answer says nothing to the session
    return late or (f"exit {p.returncode} " if p.returncode else "") + (f"{len(said)} 字: {said[:120]}" if said else "")


def read_exempt(f: Path | None) -> dict[str, str]:
    if f is None or not f.is_file():
        return {}
    rows = (l.split("::", 1) for l in f.read_text(encoding="utf-8").splitlines() if "::" in l and not l.lstrip().startswith("#"))
    return {a.strip(): b.strip() for a, b in rows if b.strip()}


def check(settings: Path, exempt_file: Path | None = None, workspace: Path | None = None, timeout: float = 15, workers: int = 8,
          codex: bool = False) -> tuple[list[str], dict]:
    """(leaks, counts). A leak = 「<hook> (<event>): <why>」."""
    own = read_exempt(exempt_file)
    exempt = EXEMPT_CODEX if codex else EXEMPT
    leaks, jobs, count = [], [], {"wired": 0, "ran": 0, "exempt": 0}
    for command, event in wired(settings):
        count["wired"] += 1
        f = hook_file(command)
        name = f.name if f else command
        if name in own:
            count["exempt"] += 1
            continue
        if name not in exempt and (f is None or not quiet_made(f)):
            leaks.append(f"{name} ({event}): 黙る作りが無い (回していない)")
            continue
        count["exempt"] += name in exempt
        jobs.append((command, event, name))
    with tempfile.TemporaryDirectory(prefix="sealed-hooks-") as td:
        fx = fixture(Path(td).resolve(), workspace or Path.home() / "Claude", settings, codex)
        count["enclosed"] = fx["enclosure"] is not None
        if not count["enclosed"]:
            return leaks, count
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            for (command, event, name), said in zip(jobs, pool.map(lambda j: run_one(j[0], j[1], fx, timeout), jobs)):
                count["ran"] += 1
                if said:
                    leaks.append(f"{name} ({event}): 封じた作業場で出した = {said}")
    return leaks, count


def selftest() -> int:
    fails = 0

    def ok(cond: bool, label: str, detail: str = "") -> None:
        nonlocal fails
        fails += not cond
        print(("ok: " if cond else "NG: ") + label + ("" if cond else f"  [{detail}]"))

    lib = Path(__file__).resolve().parent / "lib" / "sealed-sandbox.sh"
    with tempfile.TemporaryDirectory() as td:
        d = Path(td).resolve() / "repo" / "hooks"
        d.mkdir(parents=True)
        (d.parent / "scripts").mkdir()

        def hook(name: str, body: str) -> str:
            (d / name).write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
            return f"bash {d / name}"
        guard = f'. "{lib}" && sealed_sandbox_quiet && exit 0\n'
        pref = f"com.example.sealed-sandbox-selftest.{os.getpid()}"
        bystander = subprocess.Popen(["sleep", "120"])      # a process outside the enclosure
        cmds = {"quiet.sh": hook("quiet.sh", guard + "echo 一覧\n"),
                "bare.sh": hook("bare.sh", f"touch {d}/ran; echo 一覧\n"),
                "late.sh": hook("late.sh", "echo 先に出す\n" + guard),
                "err.sh": hook("err.sh", "echo 警告 >&2\n" + guard),
                "blocks.sh": hook("blocks.sh", "exit 2\n" + guard),
                "mine.sh": hook("mine.sh", f"touch {d}/ran-mine\n"),
                "eng.sh": hook("eng.sh", f'python3 "{d.parent}/scripts/eng.py"\n'),
                "wild.sh": hook("wild.sh", f"touch {d}/wild-ran; ln -sfn /tmp {d}/quiet-link; (sleep 5; touch {d}/late-ran) >/dev/null 2>&1 & /bin/launchctl list; curl -sS -m 2 http://127.0.0.1:1/; defaults write {pref} k v; kill {bystander.pid}\n" + guard),
                "slow.sh": hook("slow.sh", "sleep 60\n" + guard),
                "manuscript-claim-guard.py": f"python3 {d}/manuscript-claim-guard.py --stop"}
        (d.parent / "scripts" / "eng.py").write_text(f"import sys\nsys.path.insert(0, {str(lib.parent)!r})\nimport sealed_sandbox\n"
                                                     "sys.exit(0) if sealed_sandbox.quiet() else print('一覧')\n", encoding="utf-8")
        (d / "manuscript-claim-guard.py").write_text("import json,sys; json.load(sys.stdin)\n", encoding="utf-8")
        st = d.parent / "settings.json"

        def leaks(names, event="Stop", exempt=None):
            st.write_text(json.dumps({"hooks": {event: [{"hooks": [{"command": cmds[n]} for n in names]}], "PreToolUse": [{"hooks": [{"command": cmds["bare.sh"]}]}]}}))
            return check(st, exempt, timeout=4)[0]
        with tempfile.TemporaryDirectory() as t2:
            enclosed = enclosure(Path(t2).resolve()) is not None
        if not enclosed:
            print("SKIP: この機械には囲い (sandbox-exec) が無い = 回す試験をしない")
            ok(not shutil.which("sandbox-exec"), "囲いの道具が在るのに、 囲いが保てていない")
        ok(leaks(["quiet.sh", "eng.sh", "manuscript-claim-guard.py"]) == [], "黙る hook・engine の側で黙る hook・何も出さない守りは漏れでない", str(leaks(["quiet.sh", "eng.sh"])))
        got = leaks(["quiet.sh", "bare.sh"], "SessionStart")
        ok(len(got) == 1 and got[0].startswith("bare.sh (SessionStart)") and "黙る作りが無い" in got[0], "黙る作りの無い hook を名指す", str(got))
        ok(not (d / "ran").exists(), "黙る作りの無い hook は回さない")
        for n, why in (("late.sh", "先に出す"), ("err.sh", "警告"), ("blocks.sh", "exit 2"), ("slow.sh", "終わらない")) if enclosed else ():
            got = leaks([n], "UserPromptSubmit")
            ok(len(got) == 1 and got[0].startswith(n) and why in got[0], f"黙る前に出す hook を名指す ({n})", str(got))
        if enclosed:
            got = leaks(["wild.sh"])
            ok(len(got) == 1 and "not permitted" in got[0], "黙る前に本物を書き換えようとする hook を名指す", str(got))
            ok(not any((d / n).exists() or (d / n).is_symlink() for n in ("wild-ran", "quiet-link", "late-ran")), "囲いの外には何も書かれず、 背景に残した process も残らない")
            ok(not drop_preference(pref), "本物の設定に書けない (defaults write)")
            ok(bystander.poll() is None, "囲いの外の process を止められない")
        bystander.kill()
        bystander.wait()
        ex = d.parent / "exempt.txt"
        ex.write_text("# 注記\nmine.sh :: 副作用だけ\n", encoding="utf-8")
        ok(leaks(["mine.sh"], exempt=ex) == [] and not (d / "ran-mine").exists(), "利用者の例外は、 回さずに外す")
        ex.write_text("mine.sh ::\n", encoding="utf-8")
        ok(len(leaks(["mine.sh"], exempt=ex)) == 1, "理由の無い例外は数えない")
        ok(leaks([]) == [], "道具の呼び出しの前の hook は対象にしない")
        # Codex: the event's cwd is the sandbox, CLAUDE_PROJECT_DIR is another folder, a session starts in three ways
        cx = d.parent / "codex" / "hooks"
        cx.mkdir(parents=True)
        head = f"import json, sys\nsys.path.insert(0, {str(lib.parent)!r})\nimport sealed_sandbox\n"
        for n, body in (("by_cwd.py", "e = json.load(sys.stdin)\nif not sealed_sandbox.sealed(e.get('cwd')): print('一覧')\n"),
                        ("by_env.py", "if not sealed_sandbox.quiet(): print('一覧')\n"),
                        ("at_compact.py", "e = json.load(sys.stdin)\nif e.get('source') == 'compact': print('一覧')\n")):
            (cx / n).write_text(head + body, encoding="utf-8")
        (d.parent / "scripts" / "cx_engine.py").write_text("import sealed_sandbox\n", encoding="utf-8")
        (cx / "by_engine.py").write_text("import cx_engine\n", encoding="utf-8")
        (cx / "session_touch.py").write_text("print('一覧')\n", encoding="utf-8")

        def codex_leaks(name):
            st.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"command": f"python3 {cx / name}"}]}]}}))
            return check(st, None, timeout=4, codex=True)[0]
        ok(quiet_made(cx / "by_engine.py"), "codex/hooks の hook の engine を、 repo の scripts/ で見つける")
        if enclosed:
            ok(codex_leaks("by_cwd.py") == [], "渡された作業 dir で見分ける Codex の hook は漏れでない", str(codex_leaks("by_cwd.py")))
            for n, why in (("by_env.py", "startup: "), ("at_compact.py", "compact: "), ("session_touch.py", "startup: ")):
                got = codex_leaks(n)
                ok(len(got) == 1 and got[0].startswith(n) and why in got[0], f"環境の変数で見る・圧縮の時だけ出す・例外なのに出す Codex の hook を名指す ({n})", str(got))
    print("ALL PASS" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--codex", action="store_true", help="Codex の配線を調べる (--settings の既定 = ~/.codex/hooks.json)")
    ap.add_argument("--settings", type=Path, help="既定 = ~/.claude/settings.json")
    ap.add_argument("--exempt-file", type=Path)
    ap.add_argument("--workspace", type=Path, default=Path.home() / "Claude", help="hook が読む repo の並ぶ dir (写しの版を試すときに差し替える)")
    ap.add_argument("--list", action="store_true", help="対象と、 黙る作りの有無だけを並べる (回さない)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    exempt = EXEMPT_CODEX if a.codex else EXEMPT
    a.settings = a.settings or Path.home() / (".codex/hooks.json" if a.codex else ".claude/settings.json")
    if not a.settings.is_file():
        print(f"SKIP: {a.settings} が無い")
        return 0
    if a.list:
        own = read_exempt(a.exempt_file)
        for command, event in wired(a.settings):
            f = hook_file(command)
            n = f.name if f else command
            print(f"{event:17} {'例外' if n in own or n in exempt else '黙る' if f and quiet_made(f) else '無し'}  {n}")
        return 0
    leaks, n = check(a.settings, a.exempt_file, a.workspace, codex=a.codex)
    print(f"封じた作業場の hook{' (Codex)' if a.codex else ''}: 配線 {n['wired']} / 回した {n['ran']} / 例外 {n['exempt']} / 漏れ {len(leaks)}"
          + ("" if n.get("enclosed") else " (この機械には囲いが無いので、 黙る作りが在るかだけを見た)"))
    for l in leaks:
        print("  ✗ " + l)
    if leaks:
        print("  直し方 = conventions/hook-authoring.md#sealed-sandbox-quiet (黙る 1 行を足すか、 例外なら理由つきで --exempt-file に)")
    return 1 if leaks else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
