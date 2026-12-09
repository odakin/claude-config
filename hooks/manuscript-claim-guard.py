#!/usr/bin/env python3
"""manuscript-claim-guard.py — PreToolUse(Edit|Write|MultiEdit|Bash): 原稿の保護領域 (表題・概要・序論・結論・数式) と agent の権限規約を、著者の項目ごとの承認なしに書き換える編集・commit を deny (engine = scripts/manuscript-claim-guard.py、 正本 = conventions/manuscript-claim-ownership.md)

# agent-authority:file

薄い adapter: event を engine の `hook claude` にそのまま渡す。 述語・承認・限界は engine と正本 doc が持つ。
engine が見つからない・例外 = 検査不能として deny。 git 側の最後の砦は scripts/pre-commit-bib と
scripts/public-precommit-runner.sh から呼ぶ同じ engine。 engine の判定は自分の期限 (既定 20 秒、 部品 =
scripts/manuscript-claim-guard-deadline.py、 settings の timeout は 30 秒) で打ち切り、 書き込みの形の呼び出しは止める
(harness の timeout は打ち切った呼び出しを検査なしで通すため = conventions/hook-authoring.md#pretooluse-timeout-fail-open)。

`--canary [--caller NAME]` = このマシンの本番配線 (settings.json の entry + install 済み hook + git pre-commit の
呼び出し) が、 合成の原稿で「概要の 1 文の削除」 を deny し「冠詞だけの修正」 を通すかを 1 行 (ARMED / NOT ARMED)
で返し、 その判定と時刻と呼び元を machine-local の state (canary-liveness.json) に書く。 hook は fail-open
なので、 配線切れは canary でしか見えない。 呼び元 = 個人層の run-all-checks (`--caller run-all-checks`) と
下の `--liveness`。

`--stop` = Stop の面 (settings-entries.json で配線)。 engine の `stop claude` に event を渡す。 記録した承認を最後の返事に
書いていなければ 1 回差し戻す。 engine の不在・例外は通す (fail-open = 返事を終えられなくしない)。 その前に網: この turn で
harness が守りの検査を打ち切った呼び出し (自分の期限より先の打ち切り = 機械の sleep・起動の遅れ) のうち、 保護の差分が今も
残る file を 1 回だけ差し戻す (scripts/manuscript-claim-guard-deadline.py の net_stop)。

`--liveness [--max-age-hours H] [--silent-days D]` = SessionStart の面 (settings-entries.json で配線)。 state が
無い / H 時間 (既定 24) より古ければ canary を走らせ直し、 NOT ARMED と、 D 日 (既定 14) より長く報告の途絶えた
呼び元を 1 行ずつ出す。 健全なら沈黙、 exit は常に 0。 呼び元の script は canary の呼び出し行だけを
agent-authority の block で守る (= その file の他の行は普通に直せる)。 block の外側からの迂回 (手前の exit 0・
helper 関数の差し替え = canary が走らない / `|| true` = 失敗が消える) は止めずに、 ここで「報告が途絶えた」
「NOT ARMED」 として表に出す。 判断の記録と残る穴 = conventions/agent-rule-ownership.md#wiring-scope。
同じ面で、 permission mode が auto なのに承認 CLI (engine 2 本) を通す狭い allow rule が settings.json に無い機械には
🟡 1 行を出す (= auto mode の classifier が記録の command を止めうる。 宣言の届いていない Mac を session の開始で見せる。
見るのは ~/.claude/settings.json だけ = 宣言を当てる層の書き先。 conventions/tool-call-robustness.md#classifier-blocks-guard-approval-cli)。
同じ面で、 承認なしで入った規則の文書への変更のうち、 その場の返事で伝わっていないもの (engine の
`additive-log --surface`) を、 人のいる session の開始に割り当てて出す (その session の Stop が返事に書かせる。
人のいない session = CLAUDE_CODE_ENTRYPOINT が sdk-* には渡さない、 conventions/agent-rule-ownership.md#additive-and-free-zones)。
"""
from __future__ import annotations

import datetime
import io
import json
import os
import re
import runpy
import socket
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
ENGINE = os.path.normpath(os.path.join(HERE, "..", "scripts", "manuscript-claim-guard.py"))
if not os.path.isfile(ENGINE):
    ENGINE = os.path.expanduser("~/Claude/claude-config/scripts/manuscript-claim-guard.py")
HOOK_NAME = "manuscript-claim-guard.py"
# 自分の期限で判定を打ち切り止める側に倒す部品 (harness の timeout は打ち切った呼び出しを通す = hook-authoring.md#pretooluse-timeout-fail-open)
DEADLINE_LIB = os.path.normpath(os.path.join(os.path.dirname(ENGINE), "manuscript-claim-guard-deadline.py"))
STATE_FILE = "canary-liveness.json"
SESSION_CALLER = "session-start"


def load_deadline():
    """期限の部品。 読めなければ None (= 期限なしで今までどおり回す。 canary が NOT ARMED で知らせる)。"""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("manuscript_claim_guard_deadline", DEADLINE_LIB)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod if callable(getattr(mod, "run_guarded", None)) else None
    except Exception:
        return None


def state_path() -> str:
    base = os.environ.get("MANUSCRIPT_CLAIM_GUARD_STATE_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude", "state", "manuscript-claim-guard")
    return os.path.join(base, STATE_FILE)


def load_state() -> dict | None:
    try:
        with open(state_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def age_hours(stamp: object) -> float:
    """ISO 時刻からの経過 (時間)。 読めなければ無限大 (= 古い扱い)。"""
    try:
        when = datetime.datetime.fromisoformat(str(stamp))
    except (TypeError, ValueError):
        return float("inf")
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return (datetime.datetime.now(datetime.timezone.utc) - when).total_seconds() / 3600


def record(armed: bool, detail: str, caller: str | None) -> bool:
    """判定・時刻・呼び元を state に書く。 書けなければ False (呼び元は表示だけ続ける)。"""
    state = load_state() or {}
    callers = state.get("callers") if isinstance(state.get("callers"), dict) else {}
    if caller:
        callers[caller] = now_iso()
    state.update({"v": 1, "armed": bool(armed), "detail": detail, "at": now_iso(),
                  "host": socket.gethostname(), "callers": callers})
    path = state_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except OSError:
        return False
    return True


def probe() -> tuple[bool, str]:
    """本番配線を合成の原稿で確かめる。 (armed, 1 行の説明)。"""
    home = os.path.expanduser("~")
    settings = os.path.join(home, ".claude", "settings.json")
    try:
        with open(settings, encoding="utf-8") as fh:
            conf = json.load(fh)
    except (OSError, ValueError) as e:
        return False, f"settings.json が読めない: {e}"
    if conf.get("disableAllHooks") is True:
        return False, "settings.json に disableAllHooks: true"
    hook, wired = "", set()
    for ent in (conf.get("hooks") or {}).get("PreToolUse") or []:
        for h in ent.get("hooks") or []:
            c = h.get("command", "")
            if HOOK_NAME in c:
                hook = os.path.expanduser(c.split()[0].replace("~", home, 1))
                for t in ("Edit", "Write", "MultiEdit", "Bash"):
                    try:
                        if re.fullmatch(ent.get("matcher", ""), t):
                            wired.add(t)
                    except re.error:
                        pass
    missing = {"Edit", "Write", "MultiEdit", "Bash"} - wired
    if missing:
        return False, (f"settings.json の PreToolUse に {'/'.join(sorted(missing))} の entry が無い"
                       " → claude-config/scripts/sync-hook-settings.sh")
    if not (os.path.isfile(hook) and os.access(hook, os.X_OK)):
        return False, f"install 済み hook が無い / 実行不可: {hook}"
    precommit = os.path.join(os.path.dirname(ENGINE), "pre-commit-bib")
    try:
        git_wired = "manuscript-claim-guard.py" in open(precommit, encoding="utf-8").read()
    except OSError:
        git_wired = False
    if not git_wired:
        return False, "scripts/pre-commit-bib が engine を呼んでいない"
    if load_deadline() is None:
        return False, "期限の部品 (scripts/manuscript-claim-guard-deadline.py) が読めない = 時間切れで検査なしに通る"
    with tempfile.TemporaryDirectory() as td:
        repo = os.path.join(td, "paper")
        os.makedirs(os.path.join(repo, "src"))
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   MANUSCRIPT_CLAIM_GUARD_STATE_DIR=os.path.join(td, "state"))
        subprocess.run(["git", "init", "-q", repo], env=env, capture_output=True, check=False)
        tex = os.path.join(repo, "src", "main.tex")
        with open(tex, "w", encoding="utf-8") as fh:
            fh.write("\\title{Canary}\n\\begin{abstract}\nClaim one holds. Claim two holds.\n\\end{abstract}\n")

        def decide(old: str, new: str) -> bool:
            data = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "canary-0",
                               "cwd": repo, "tool_input": {"file_path": tex, "old_string": old, "new_string": new}})
            try:
                p = subprocess.run([hook], input=data, capture_output=True, text=True, timeout=30, env=env)
            except (OSError, subprocess.TimeoutExpired):
                return False
            return '"permissionDecision": "deny"' in p.stdout

        bad = []
        if not decide(" Claim two holds.", ""):
            bad.append("概要の 1 文の削除が deny されない")
        if decide("Claim one holds.", "The claim one holds."):
            bad.append("冠詞だけの修正が deny される")
    if bad:
        return False, " / ".join(bad)
    return True, ("settings の Edit/Write/MultiEdit/Bash + install 済み hook が合成原稿の概要の削除を deny し、"
                  " 冠詞の修正を通す。 git 側 = pre-commit-bib が engine を呼ぶ")


def canary(caller: str | None) -> int:
    armed, detail = probe()
    record(armed, detail, caller)
    print(("ARMED" if armed else "NOT ARMED") + f": manuscript-claim-guard ({detail})")
    return 0 if armed else 1


APPROVAL_CLI = ("agent-rule-guard.py", "manuscript-claim-guard.py")


def approval_route_gap() -> str | None:
    """auto mode で承認 CLI を通す狭い allow が無ければ 🟡 の 1 行、 それ以外 (読めない settings を含む) は None (fail-open)。"""
    try:
        with open(os.path.join(os.path.expanduser("~"), ".claude", "settings.json"), encoding="utf-8") as fh:
            conf = json.load(fh)
    except (OSError, ValueError):
        return None
    perm = conf.get("permissions") if isinstance(conf, dict) else None
    if not isinstance(perm, dict) or perm.get("defaultMode") != "auto":
        return None
    allow = [r for r in (perm.get("allow") or []) if isinstance(r, str)]
    # 狭い rule だけを数える (Bash(*) や interpreter だけの広い rule は auto mode で suspend される)
    missing = [cli for cli in APPROVAL_CLI
               if not any(r.startswith("Bash(python3 ") and cli in r for r in allow)]
    if not missing:
        return None
    return ("🟡 manuscript-claim-guard: permission mode が auto で、 承認 CLI (" + " / ".join(missing) + ") を通す allow rule が"
            " ~/.claude/settings.json に無い = classifier が記録の command を止めうる。 宣言 = 個人層の permission-rules.json"
            " (session 開始の auto-apply が当てる)、 正本 = conventions/tool-call-robustness.md#classifier-blocks-guard-approval-cli")


def liveness(max_age_hours: float, silent_days: float, session: str | None = None, source: str | None = None) -> int:
    state = load_state()
    if state is None or age_hours(state.get("at")) > max_age_hours:
        armed, detail = probe()
        record(armed, detail, SESSION_CALLER)
        state = load_state()
    lines = []
    if state is None:
        lines.append("🔴 manuscript-claim-guard: canary の記録が書けない (" + os.path.dirname(state_path()) + ")。"
                     " 配線の確認 = python3 ~/Claude/claude-config/hooks/manuscript-claim-guard.py --canary")
    else:
        if not state.get("armed"):
            lines.append(f"🔴 manuscript-claim-guard: NOT ARMED — {state.get('detail', '')} (確認 {str(state.get('at', ''))[:16]})。"
                         " 直す = claude-config/scripts/sync-hook-settings.sh、 正本 = conventions/manuscript-claim-ownership.md#adoption")
        callers = state.get("callers") if isinstance(state.get("callers"), dict) else {}
        for caller, stamp in sorted(callers.items()):
            if caller == SESSION_CALLER:
                continue
            days = age_hours(stamp) / 24
            if days > silent_days:
                shown = "不明" if days == float("inf") else f"{days:.0f} 日"
                lines.append(f"🟡 manuscript-claim-guard: {caller} からの canary の報告が {shown} 無い (最後 = {str(stamp)[:10]})。"
                             " その呼び出しが外れたか、 手前で止まっている (呼び元 script の agent-authority block の外側を見る:"
                             " conventions/agent-rule-ownership.md#wiring-scope)")
    gap = approval_route_gap()
    if gap:
        lines.append(gap)
    # 承認なしで入った規則の文書への追記 = 本人が後で読む面 (conventions/agent-rule-ownership.md#additive-and-free-zones)
    try:
        r = subprocess.run([sys.executable, ENGINE, "additive-log", "--surface"] + (["--session", session] if session else [])
                           + (["--source", source] if source else []),
                           capture_output=True, text=True,
                           timeout=10, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            raise OSError(r.returncode)
        lines.extend(x for x in r.stdout.splitlines() if x.strip())
    except (OSError, subprocess.SubprocessError):
        lines.append("🟡 manuscript-claim-guard: 承認なしで入った追記の記録を読めない。 確認 = python3 " + ENGINE + " additive-log")
    if lines:
        print("\n".join(lines))
    return 0


def main(argv: list[str]) -> int:
    if "--canary" in argv:
        caller = argv[argv.index("--caller") + 1] if "--caller" in argv and argv.index("--caller") + 1 < len(argv) else None
        return canary(caller)
    if "--post" in argv:
        # PostToolUse の面 = Bash の後の網 (engine の post): 名指しの無い書き方で守られた file に承認の無い変更ができたら
        # 差し戻す。 壊れていたら通す (fail-open = 作業を止めない。 turn の終わりの --stop が同じ網を回す)
        if not os.path.isfile(ENGINE):
            return 0
        sys.argv = [ENGINE, "post", "claude"]
        sys.dont_write_bytecode = True
        try:
            runpy.run_path(ENGINE, run_name="__main__")
        except (SystemExit, Exception):
            pass
        return 0
    if "--stop" in argv:
        if not os.path.isfile(ENGINE):
            return 0
        try:
            raw = sys.stdin.read()
        except (OSError, ValueError):
            raw = ""
        # 網: この turn で harness が守りの検査を打ち切った呼び出し (自分の期限より先の打ち切り = sleep・起動の遅れ) のうち、
        # 保護の差分が今も残るものを 1 回だけ差し戻す。 差し戻す回は engine の Stop の検査を次の Stop に回す (JSON は 1 つ)
        deadline = load_deadline()
        if deadline is not None:
            try:
                ev = json.loads(raw) if raw.strip() else {}
                blocked = deadline.net_stop(ev, ENGINE) if isinstance(ev, dict) else None
            except Exception:
                blocked = None
            if blocked:
                print(blocked)
                return 0
        sys.argv = [ENGINE, "stop", "claude"]
        sys.dont_write_bytecode = True
        sys.stdin = io.StringIO(raw)
        try:
            runpy.run_path(ENGINE, run_name="__main__")
        except (SystemExit, Exception):
            pass
        return 0
    if "--liveness" in argv:
        # SessionStart の入力 (JSON) を読み切る = 書き手が EPIPE になって stdout ごと落とされないため。 session id は
        # 追記の割り当てに使う (人のいない session には割り当てない)
        raw = ""
        try:
            if not sys.stdin.isatty():
                raw = sys.stdin.read()
        except (OSError, ValueError):
            pass
        try:
            ev = json.loads(raw) if raw.strip() else {}
        except ValueError:
            ev = {}
        if not isinstance(ev, dict):
            ev = {}
        sid = str(ev.get("session_id") or "")
        # startup / resume / clear / compact: 圧縮の開始は同じ session の続きなので、 他の session の追記を割り当てない
        source = str(ev.get("source") or "")
        if not re.fullmatch(r"[a-z]{1,16}", source):
            source = ""
        session = None
        if re.fullmatch(r"[A-Za-z0-9._-]{1,128}", sid) and not os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
            session = "claude:" + sid

        def num(flag: str, default: float) -> float:
            if flag in argv and argv.index(flag) + 1 < len(argv):
                try:
                    return float(argv[argv.index(flag) + 1])
                except ValueError:
                    return default
            return default
        return liveness(num("--max-age-hours", 24.0), num("--silent-days", 14.0), session, source or None)
    if not os.path.isfile(ENGINE):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "manuscript-claim-guard: inspection unavailable (missing engine); repair and retry."}}))
        return 0
    sys.argv = [ENGINE, "hook", "claude"]
    sys.dont_write_bytecode = True
    deadline = load_deadline()
    try:
        if deadline is None:
            runpy.run_path(ENGINE, run_name="__main__")
        else:
            try:
                raw = sys.stdin.read()
            except (OSError, ValueError):
                raw = ""
            deadline.run_guarded(lambda: runpy.run_path(ENGINE, run_name="__main__"), raw,
                                 guard="manuscript-claim-guard", vendor="claude")
    except (SystemExit, Exception) as exc:
        if not isinstance(exc, SystemExit) or exc.code not in (None, 0):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "manuscript-claim-guard: inspection unavailable (engine failure); repair and retry."}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
