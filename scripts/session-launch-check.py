#!/usr/bin/env python3
"""session-launch-check.py — desktop の start_session で起こした session が、 頼んだ model と effort で起きたかを app の記録で確かめ、 違えば直し方を出し、 直るまで go の SendMessage を止める (hook の engine。 正本 = conventions/multi-session-coordination.md#desktop-start-model-cap)。

Why (実測): desktop app の `start_session` は `model` を呼び元と同じか安い family までしか受けず、 高い指定は黙って捨てる
(Opus の session から Fable を頼むと Opus で起きる)。 `effort` も同じく黙って呼び元のものになることがある。 返りの文は
「Started session」 だけで、 何で起きたかを言わない。 新しい session の最初の turn は起こしてから約 1 分後に始まる
(SessionStart の hook が終わってから = 実測で約 1 分)。 effort はその前に `set_session_effort` で記録が直れば、 最初の turn から
頼んだ値で API に送られた (実測、 会話記録の `api-request` の output_config.effort)。 最初の turn の後に直すと、
worker は step 0 で止まって go を待つ (実測)。 model は最初の turn の前に `set_session_model` が返っても、 最初の turn は
元の model で動いた (実測) = model は最初の turn の後に直す。 呼び元より高い effort への引き上げは app が本人に承認の
確認を出す (set_session_effort の説明。 返りは本人が押してから)。 起こした側が「起きた」 と言う前に、 app の記録
(scripts/lib/desktop_sessions.py) を読む。

mode (hook の入力の hook_event_name + tool_name で選ぶ = `auto`):
  PreToolUse(start_session)   掲示板の request を経ずに worker を起こす start_session を止める (opt-in = 下の BOARD_FIRST)。
                              prompt に掲示板の request id があり、 その request の起動の記録 (掲示板の outbox の
                              `<request id>.launch.json`、 board.py request --surface desktop が書く) があれば、 model・effort が
                              記録と違う start_session を止める (= 起こし方は掲示板の request が決める)。
                              起動の記録の依頼元が別の session で、 頼まれた model・effort がこの session と同じ、 かつ
                              この session の最初の本人の発言の turn なら、 1 回止めて「この窓で引き受けるか、 別の窓かを
                              本人に確かめる」 の 1 行を出す (引数が同じ start_session は 2 回目だけ通り、 3 回目はまた止まる。 本人の答えは見ない。
                              依頼元は完全な id で比べる。 切る = env SESSION_LAUNCH_SELF_FIT=0)。
  PostToolUse(start_session)  返りの `local_…` の app の記録を読み、 頼んだ model・effort (prompt の「This window must run on
                              <model> at <effort> effort」、 無ければ start_session の引数) と比べる。 違えば additionalContext で
                              直し方を出す: effort だけが違う = まず同じ turn に set_session_effort (最初の turn の前に記録が
                              直れば最初の turn から頼んだ値) → 下の見張り / model が違う = 下の見張りを Bash の
                              run_in_background で出して turn を終える → 見張りが出す 1 行どおり (記録が違う =
                              set_session_model / set_session_effort の後にもう一度見張る / 合う = go / claim した = go は無し)。
                              起こした session ごとの台帳 (~/.claude/state/session-launch/<session>.json) に残す。
                              見張りが要る理由 (実測): 起こした側のほかの子が動いていると、 app は子の turn の終わりで起こした側を
                              起こさない (worker が go 待ちで止まった知らせが本人の次の発言まで届かない)。 背景の Bash の終わりは
                              ほかの子が動いていても起こした側の新しい turn を始める (child-wrap-check.py `--wait` と同じ仕組み)。
  (start_session の後と go の SendMessage が通る時) 掲示板の launch 記録が detach を求めるとき (request の --detach) だけ、
                              detach_session を出すよう additionalContext で知らせる。 掲示板の既定は worker を依頼元の子のまま
                              置く (一覧で依頼元の下に並ぶ) ので、 記録に detach が無ければ何も言わない。
  PostToolUse(set_session_model / set_session_effort)  台帳の「頼んだ値」 を起こした側の最新の指定に揃える。 起こした時の記録が
                              頼んだ値と違った worker (= 最初の turn が切り替えより先なら go 待ちで止まる) で、 その見張りが
                              走っていなければ、 見張りの 1 行を出す。
  `--wait-first-turn <local_…> [--model M] [--effort E] [--since <epoch|ISO>] [--max-minutes N]` (見張り = 起こした側が
                              Bash の run_in_background で出す): 子の最初の turn が終わる (子の会話記録に --since 〔既定 = app の
                              記録の作成時刻〕 より後の応答があり = turn が始まり、 registry の status が busy・waiting でない) か、 子が掲示板の依頼を
                              claim する (go を待たずに仕事に入った) まで待ち、 app の記録の model・effort を頼んだ値 (--model /
                              --effort、 無ければ台帳) と比べて次の一手を 1 行で出して終わる: 合う = go を送る / 違う =
                              set_session_* の後にもう一度この見張り (turn が終わっていればすぐ返る) / claim 済み = go は要らない。
                              子の動きの読み方は child-wrap-check.py の locate / scan_child を使う (同じ道具の turn_done_after は
                              app の記録の lastTurnEdgeAt を turn の終わりに数えるが、 作ったばかりの session はその値を最初の prompt
                              より前に持つ = 始まる前に「終わった」 と読む、 実測)。 時間切れ = exit 3、 子が見つからない = exit 2。
  `--hook-stop [--stop-mode off|observe|block]` (Stop の hook 用、 既定 = env SESSION_LAUNCH_STOP か observe): 起こした時の
                              記録が違った worker に、 見張りも go も出さずに turn を終えるとき、 worker ごとに 1 回だけ記録する
                              (observe = <state>/stop-observe.jsonl) か止める (block)。
  PreToolUse(Agent / Task)    BOARD_FIRST の機械の desktop の session で、 掲示板の worker (prompt に role と request id) か
                              Fable の Agent tool の呼び出しを止める (subagent は一覧に出ない)。 `[subagent-ok: 理由]` で通す。
  PreToolUse(SendMessage)     宛先が台帳で未解決の session なら app の記録を読み直す。 合っていれば通し、 違えば止める。
                              本人がその model でよいと言ったなら message に `[model-ok]` を入れれば通る (= 本人が app で
                              model を変えた場合を止め続けない)。
  PreToolUse(set_session_model / set_session_effort)  まず TOUCH_GATE (下) を見る。 次に PREMIUM_GATE の機械で、 Fable
                              (上位 tier) か max への引き上げは、 起こした時の理由 (台帳) か本人の直近の名指しが無いと止める。
  (stop_session / archive_session の TOUCH_GATE は hooks/busy-worker-stop-check.sh の engine がこの file の touch_check を呼ぶ)
  `--workflow-gate` (hooks/workflow-launch-check.sh = PreToolUse の全 tool、 PREMIUM_GATE の機械):
    PreToolUse(Workflow)      Fable の session からの Workflow は、 script の agent() が全部 opts に model を書くまで止める
                              (書かない agent は親の model を継ぐ)。 本人の直近の発言が週の切替 (リセット) に触れていれば、
                              script に `[stop-at: <ISO 時刻>]` を求め、 その時刻を session ごとの記録
                              (<state>/<session>.stop-at.json) に残す。
    PreToolUse(ほかの全 tool)   記録した時刻を過ぎたら、 subagent (hook の入力に agent_id) の tool 呼び出しを止め (結果を返す
                              StructuredOutput と SubagentHandback は通す = 止めると手持ちの結果も親に届かない、 実測)、
                              本体には workflow を TaskStop で止めて本人に聞くよう 1 回だけ知らせる。
                              記録は時刻の 6 時間後に消える。 外す = `--clear-stop-at` (CLAUDE_CODE_SESSION_ID の session)。

BOARD_FIRST: `~/.claude/session-launch-board-first.on` が在るか env SESSION_LAUNCH_BOARD_FIRST=1 のとき、 initiation が
user_asked の start_session は prompt に掲示板の request id が無いと止める (title か prompt に `[no-board]` で通す)。
hand-off が掲示板の依頼を名指すのにこの機械に起動の記録が無い start_session (本人が押す card も) も止め、
`board.py launch --request <id>` で記録と引数を作らせる (相手側の AI が出した依頼・別の機械で出した依頼)。
worker でない session (掲示板の依頼を受けない指揮役など) の起動は、 利用者が `~/.claude/session-launch-not-worker.txt`
(env SESSION_LAUNCH_NOT_WORKER_FILE) に書いた署名 (1 行 1 つ、 `re:` = 正規表現、 ほかは literal、 `#` 行は飛ばす) を
hand-off が含めば、 request id の無い start_session として止めない (例 = 指揮役が最初の turn で自分を登録する 1 行)。
掲示板の依頼を名指す hand-off の照合 (記録の有無・model・effort) と PREMIUM_GATE は署名があっても今までどおり。
file が無い・読めない = 署名なし。
既定は off (層1 の利用者が掲示板を使うとは限らない)。 起動の記録は whole-repo の掲示板なら `<root>/.local/outbox`、
project の repo の中の掲示板なら `<git common dir>/board-outbox/<path>` (board.py の outbox_dir と同じ)。

PREMIUM_GATE: `~/.claude/session-launch-premium-gate.on` が在るか env SESSION_LAUNCH_PREMIUM_GATE=1 のとき、 上位 tier
(Fable) か effort max を頼む start_session (card も。 引数・hand-off の「must/should run on … at … effort」・title の
`[model: …]` のどれかで) と、 そこへ上げる set_session_model / set_session_effort を、 本人の直近 3 回の発言の名指し
(打ち消し・疑いの文は数えない) か理由 (`[model-reason: …]` / `[effort-reason: …]`、 掲示板の記録の reason、
`--note-reason`) が無いと止める。 仕事の性質を語で判定はしない (実測 = 人が選んだ model を依頼の語の規則で当てると、 どの規則も
外れた)。 既定は off。 規約 = conventions/multi-session-coordination.md#premium-launch-reason。

TOUCH_GATE (既定は on。 外す = `~/.claude/session-touch-gate.off` か env SESSION_TOUCH_GATE=0): この session が起こしていない
desktop の session の model・effort を変える (set_session_model / set_session_effort)、 止める (stop_session)、 畳む
(archive_session) 呼び出しを止める。 起こした = 相手が自分か、 この session の起こした控え (start_session の返りで書く
<state>/<session>.started.json、 card を id で起こした台帳の行も数える) に在るか、
app の記録の親の鎖 (desktop_sessions.lineage の parent。 detach_session で外した session も記録に spawnedFrom が残るので
それを読む = launched_by。 本人が作った fork は数えない) を辿って自分に着く (= 自分の子孫)。
通す = 本人がこの窓の直近 3 回の発言で、 その session の id (`local_…`・その 8 桁・会話記録の id の 8 桁)・一覧の名前・題を
出した (その文が打ち消し・苦情・本人が自分でした報告 = TOUCH_NEGATED なら数えない。 最後の発言が勝つ)。 理由の印で通す道は
作らない (本人の裁定)。 app も自分が起こしていない session への変更は本人に聞くが、 auto mode では本人に聞かずに決めることがある
(set_session_model の説明) = この hook がその線を保つ。 自分の記録・相手の記録が読めない = 通す (fail-open)。
規約 = conventions/multi-session-coordination.md#touch-only-own-sessions。

故障は通す (読めない入力・記録が見つからない・例外 = exit 0)。 止めるのは条件が成り立った時だけ。
env: SESSION_LAUNCH_CHECK_DISABLE=1 / SESSION_LAUNCH_STATE_DIR (test) / CLAUDE_DESKTOP_SESSIONS_DIR (test) /
     SESSION_LAUNCH_BOARD_FIRST_MARKER / SESSION_LAUNCH_PREMIUM_GATE_MARKER (test: the markers' paths) /
     SESSION_LAUNCH_WAIT (記録を待つ秒、 既定 3) / SESSION_LAUNCH_STOP (`--hook-stop` の mode) /
     SESSION_LAUNCH_PS_FILE (test: 見張りが走っているかを読む ps の出力の代わり) /
     SESSION_LAUNCH_WATCH_GRACE (test: 見張りが、 app の記録にも一覧にも無い子を起動の途中とみなす秒、 既定 90)。
self-test: python3 scripts/session-launch-check.py --selftest
理由を後から残す: python3 scripts/session-launch-check.py --note-reason <local_…> '<理由>'
切替時刻の止めを外す: python3 scripts/session-launch-check.py --clear-stop-at
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import desktop_sessions as ds  # noqa: E402
import owner_turn  # noqa: E402  (the one reader of the owner's typed prompts; the board gate reads the same)
import window_names  # noqa: E402  (the one reader of a window's name)

try:
    import session_model as sm  # noqa: E402
except Exception:  # pragma: no cover
    sm = None

RULE = "claude-config/conventions/multi-session-coordination.md#desktop-start-model-cap"
SELF_FIT_RULE = "claude-config/conventions/multi-session-coordination.md#relay-window-self-fit"
DETACH_RULE = "claude-config/conventions/multi-session-coordination.md#worker-surface-visibility"
OK_TOKEN = "[model-ok]"
NO_BOARD = "[no-board]"
WATCH_FLAG = "--wait-first-turn"
WATCH_MAX_MIN = 30.0     # a worker that stops for `go` ends its first turn within a minute or two (measured)
WATCH_INTERVAL = 10.0
WATCH_GRACE_S = 90.0     # a session just started may be in neither the app records nor the live registry yet
CLAIM_CALL = re.compile(r"board\.py['\"]?\s+claim\b")
STOP_STATES = ("mismatch", "pending")
STOP_RECENT_S = 6 * 3600
# a board hand-off names a tier word ("must run on opus at max effort") as often as a full model id
MUST_RUN = re.compile(r"must run on (claude-[a-z0-9.-]+?|fable|opus|sonnet|haiku|mythos)(?: at ([a-z]+) effort)?[.\s:*]", re.I)
REQUEST_ID = re.compile(r"request `?(\d{8}T\d{6}Z-[a-z]+-[0-9a-f]{6})`?")
BOARD_ROOT = re.compile(r"--root (\S+)")
TIER_WORDS = {"fable", "opus", "sonnet", "haiku", "mythos"}


def state_dir() -> str:
    return os.environ.get("SESSION_LAUNCH_STATE_DIR") or os.path.expanduser("~/.claude/state/session-launch")


def flatten(resp) -> str:
    if resp is None:
        return ""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, list):
        return " ".join(flatten(x) for x in resp)
    if isinstance(resp, dict):
        if isinstance(resp.get("text"), str):
            return resp["text"]
        return " ".join(flatten(v) for v in resp.values())
    return str(resp)


def tier(model: str) -> str:
    m = (model or "").lower()
    if m in TIER_WORDS:
        return "fable" if m == "mythos" else m
    if sm is not None:
        return sm.tier(m)
    for k in ("fable", "opus", "sonnet", "haiku"):
        if k in m:
            return k
    return ""


def requested(ti: dict) -> tuple[str, str]:
    """(model, effort) the launcher asked for: the hand-off line wins over the start_session arguments."""
    prompt = ti.get("prompt") or ""
    m = MUST_RUN.search(prompt + " ")
    model = (m.group(1) if m else "") or (ti.get("model") or "")
    effort = ((m.group(2) if m else "") or (ti.get("effort") or "")).lower()
    return model.strip(), effort.strip()


def model_matches(want: str, got: str) -> bool:
    if not want:
        return True
    if want.lower() in TIER_WORDS:
        return tier(want) == tier(got)
    return want.lower() == (got or "").lower()


def mismatch(want_model: str, want_effort: str, rec: dict) -> list[str]:
    out = []
    if want_model and not model_matches(want_model, rec.get("model", "")):
        out.append(f"model = {rec.get('model') or '?'} (頼んだのは {want_model})")
    if want_effort and want_effort != (rec.get("effort") or "").lower():
        out.append(f"effort = {rec.get('effort') or '?'} (頼んだのは {want_effort})")
    return out


# ---- ledger (per launching session) ----

def _ledger_path(sid: str) -> str:
    return os.path.join(state_dir(), re.sub(r"[^A-Za-z0-9_.-]", "_", sid or "unknown") + ".json")


def load(sid: str) -> list[dict]:
    try:
        with open(_ledger_path(sid), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save(sid: str, entries: list[dict]) -> None:
    os.makedirs(state_dir(), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=state_dir(), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(entries[-50:], fh, ensure_ascii=False, indent=1)
    os.replace(tmp, _ledger_path(sid))


def upsert(sid: str, local_id: str, **fields) -> dict:
    entries = load(sid)
    hit = next((e for e in entries if e.get("local_id") == local_id), None)
    if hit is None:
        hit = {"local_id": local_id}
        entries.append(hit)
    hit.update(fields)
    hit["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    save(sid, entries)
    return hit


# ---- modes ----

def board_named(prompt: str) -> tuple[str, str]:
    """(request id, board root) a hand-off names, or ('', '')."""
    rid, root = REQUEST_ID.search(prompt or ""), BOARD_ROOT.search(prompt or "")
    if not rid or not root:
        return "", ""
    return rid.group(1), os.path.expanduser(root.group(1).rstrip("`'\").,;:"))


def outbox_dirs(root: str) -> list[str]:
    """Where board.py keeps a board's outbox (board.py outbox_dir): `<root>/.local/outbox` for a whole-repo board, else
    `<git common dir>/board-outbox/<path of the board in its repo>`. Reading only the first missed every record of a
    board inside a project repo (measured: a co-author board's records were all under .git/board-outbox/)."""
    out = [os.path.join(root, ".local", "outbox")]
    try:
        import subprocess
        def git(*args: str) -> str:
            return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=5).stdout.strip()
        common, prefix = git("rev-parse", "--path-format=absolute", "--git-common-dir"), git("rev-parse", "--show-prefix")
        if common:
            out.append(os.path.join(common, "board-outbox", prefix.rstrip("/").replace("/", "_") or "root"))
    except Exception:
        pass
    return out


def board_launch_record(prompt: str) -> dict | None:
    rid, root = board_named(prompt)
    if not rid:
        return None
    for d in outbox_dirs(root):
        p = os.path.join(d, rid + ".launch.json")
        try:
            with open(p, encoding="utf-8") as fh:
                rec = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict):
            rec.setdefault("_path", p)
            rec.setdefault("_root", root)
            return rec
    return None


def board_names_only(rec: dict) -> bool:
    """The record's board starts the record's tier only on the owner's naming: its board.json sets launch_model_allow
    and does not list that tier (ai-collaboration board/CONTRACT.md#launch-model-allow). Such a board checks the
    owner's words itself and writes them as model_quote; a record of that tier without them was not written by that
    check (an older engine, a hand-written record)."""
    root = (rec or {}).get("_root") or ""
    for p in (os.path.join(root, "board.json"), os.path.join(root, "board", "board.json")):
        try:
            with open(p, encoding="utf-8") as fh:
                allow = (json.load(fh) or {}).get("launch_model_allow") or {}
        except (OSError, ValueError, AttributeError):
            continue
        tiers = [str(t).strip().lower() for t in (allow.get("tiers") or []) if str(t).strip()]
        return bool(tiers) and tier(rec.get("model") or "") not in tiers
    return False


def board_first_on() -> bool:
    marker = os.environ.get("SESSION_LAUNCH_BOARD_FIRST_MARKER") or os.path.expanduser("~/.claude/session-launch-board-first.on")
    return os.environ.get("SESSION_LAUNCH_BOARD_FIRST") == "1" or os.path.exists(marker)


# ---- premium gate (top tier / max effort need a stated reason) ----

PREMIUM_RULE = "claude-config/conventions/multi-session-coordination.md#premium-launch-reason"
NAME_RULE = "claude-config/conventions/multi-session-coordination.md#window-names"
MODEL_REASON = re.compile(r"\[model-reason:\s*([^\]]{12,})\]")
EFFORT_REASON = re.compile(r"\[effort-reason:\s*([^\]]{12,})\]")
RUN_LINE = re.compile(r"(?:must|should) run on (claude-[a-z0-9.-]+|fable|opus|sonnet|haiku|mythos)\b([^.\n]{0,40}?\bat ([a-z]+) effort)?", re.I)
TITLE_TAG = re.compile(r"\[model:\s*([^\]]+)\]", re.I)
NAMES_TOP = re.compile(r"fable|フェイブル|mythos", re.I)
NAMES_MAX = re.compile(r"(?<![a-z-])max(?![a-z-])|マックス", re.I)
# 名指しでなく打ち消し・疑い (「要らん」「じゃなくて大丈夫？」) を名指しと数えない = 迷えば理由を求める側に倒す
NEGATED = re.compile(r"要らん|要らな|いらん|いらな|不要|じゃなく|ではなく|でなく|やめ|使わな|もったいな|過剰")
GENERATED_PROMPT = owner_turn.GENERATED_PROMPT   # the filter lives in lib/owner_turn.py (one reader for every gate)
OWNER_WINDOW = 3


def premium_gate_on() -> bool:
    marker = os.environ.get("SESSION_LAUNCH_PREMIUM_GATE_MARKER") or os.path.expanduser("~/.claude/session-launch-premium-gate.on")
    return os.environ.get("SESSION_LAUNCH_PREMIUM_GATE") == "1" or os.path.exists(marker)


def premium_asked(ti: dict) -> tuple[bool, bool, list[str]]:
    """(top tier asked, max effort asked, where): the start_session arguments, the hand-off's run line ("must/should run
    on <model> at <effort> effort") and the card's title tag `[model: …]`. A card that named Fable max only in its title
    and its hand-off prose still started a Fable-max request (measured). The name's own form, `<work> [fable]`, is read too."""
    top, mx, where = False, False, []
    if tier(str(ti.get("model") or "")) == "fable":
        top = True; where.append(f"model 引数 {ti.get('model')}")
    if str(ti.get("effort") or "").lower() == "max":
        mx = True; where.append("effort 引数 max")
    for m in RUN_LINE.finditer(ti.get("prompt") or ""):
        if tier(m.group(1)) == "fable":
            top = True; where.append(f"prompt「run on {m.group(1)}」")
        if (m.group(3) or "").lower() == "max":
            mx = True; where.append("prompt「at max effort」")
    for m in TITLE_TAG.finditer(ti.get("title") or ""):
        words = re.split(r"[\s/]+", m.group(1).strip().lower())
        if any(tier(w) == "fable" for w in words):
            top = True; where.append(f"title [model: {m.group(1).strip()}]")
        if "max" in words:
            mx = True; where.append(f"title [model: {m.group(1).strip()}] の max")
    if window_names.family_in(ti.get("title") or "") == "fable" and not any(w.startswith("title") for w in where):
        top = True; where.append("title の [fable]")
    return top, mx, list(dict.fromkeys(where))


def owner_prompts(path: str, last: int = OWNER_WINDOW) -> list[str]:
    """The owner's own last `last` prompts in a Claude transcript (typed by the person: no tool results, meta lines,
    compact summaries, other sessions' messages, hook feedback or skill bodies; a prompt queued mid-turn counts).
    The filter is lib/owner_turn.py's, which the board's model gate also reads (one reader, so the two cannot drift)."""
    return [e["text"] for e in owner_turn.owner_entries(path)][-last:]


def _mentions(rx: re.Pattern, t: str) -> list[bool]:
    """One bool per mention of the word: False when its own sentence goes on to negate or doubt it (「Fable Max 要らんやろ」
    「Fable じゃなくて大丈夫？」). Only the span from the word to the end of its sentence or clause (。？！ or a colon, at most
    20 characters on) is read: a long request that names Fable Max and negates something else further on is a naming
    (measured)."""
    out = []
    for m in rx.finditer(t):
        stop = re.search(r"[。？?！!：:\n]", t[m.end():m.end() + 20])
        span = t[m.start():m.end() + (stop.start() if stop else 20)]
        out.append(not NEGATED.search(span))
    return out


def owner_named(path: str) -> tuple[bool, bool, str]:
    """(named the top tier, named max, the message) in the owner's last prompts; the owner's latest word on each wins,
    and a message whose mention is negated or doubted is not a naming."""
    top, mx, quote = False, False, ""
    for t in owner_prompts(path):   # oldest first
        for rx, which in ((NAMES_TOP, "top"), (NAMES_MAX, "max")):
            states = _mentions(rx, t)
            if not states:
                continue
            yes = all(states)
            if which == "top":
                top = yes
            else:
                mx = yes
            quote = t if yes else quote
    return top, mx, quote[:120]


def premium_missing(top: bool, mx: bool, text: str, transcript: str, rec_reason: str = "") -> list[str]:
    """What is missing for a top-tier / max launch: [] when the owner named it in their last prompts, or a reason token
    (or a reason the board's launch record carries) stands for it."""
    named_top, named_max, _ = owner_named(transcript)
    miss = []
    if top and not (named_top or MODEL_REASON.search(text) or rec_reason):
        miss.append("Fable")
    if mx and not (named_max or EFFORT_REASON.search(text) or rec_reason):
        miss.append("max")
    return miss


def premium_refusal(miss: list[str], where: list[str]) -> str:
    return ("🛑 session-launch-check: " + " と ".join(miss) + " を選ぶには理由が要る (この機械の設定 = 高い model と effort は理由つきで選ぶ)。"
            f" 頼んだ所 = {' / '.join(where) or '?'}。 本人の直近 {OWNER_WINDOW} 回の発言に名指しが無い。\n"
            "  先に問う: この仕事は、 worker 自身が物理の中身 (導出・式の展開・議論が正しいか・どう述べるか) を判断し、 生み出すか。"
            " 与えられた前後の文や明示の基準に照らして読む仕事 (英文の検品・記法の置換・規則や道具の直し・RCA) なら、"
            " 一段下の model と effort (例 = Opus xhigh) で起こす。\n"
            "  要るなら理由を書いて出し直す: Fable = [model-reason: worker が何を導出・判断するか]、 max = [effort-reason: なぜ xhigh で"
            " 届かないか] を title か prompt に (掲示板の request なら --reason)。 起こした後の set_session_model / set_session_effort で"
            " 上げる時も、 起こした時の理由か本人の名指しが要る (理由を後から残す = python3 ~/Claude/claude-config/scripts/"
            "session-launch-check.py --note-reason <local_…> '<理由>')。 本人に聞くなら 1 行で: 何を・どの model と effort で・なぜ。"
            f" 規約 = {PREMIUM_RULE}")


# ---- TOUCH_GATE: a session this session did not start ----
TOUCH_RULE = "claude-config/conventions/multi-session-coordination.md#touch-only-own-sessions"
TOUCH_VERB = {"__set_session_model": "model を変える", "__set_session_effort": "effort を変える",
              "__stop_session": "止める", "__archive_session": "畳む"}
# A sentence that names the session but negates, complains or reports the owner's own fix is not a request to touch it
# (measured: the owner's complaint named the session's id and said they had switched it back themselves).
TOUCH_NEGATED = re.compile(NEGATED.pattern + r"|勝手|触るな|触らな|いじるな|弄るな|違反|責任転嫁|変えるな|変えないで|止めるな"
                           r"|止めないで|畳むな|畳まないで|するな|戻した(?!い|ら)|直した(?!い|ら)")
TOUCH_SENTENCE = re.compile(r"[^。！!？?\n]+")
TOUCH_MAX_DEPTH = 12
TOUCH_MIN_NAME = 6   # a title or a list name shorter than this is too generic to count as naming the session


def touch_gate_on() -> bool:
    if os.environ.get("SESSION_TOUCH_GATE") == "0":
        return False
    marker = os.environ.get("SESSION_TOUCH_GATE_OFF_MARKER") or os.path.expanduser("~/.claude/session-touch-gate.off")
    return not os.path.exists(marker)


def _started_path(sid: str) -> str:
    return os.path.join(state_dir(), re.sub(r"[^A-Za-z0-9_.-]", "_", sid or "unknown") + ".started.json")


def note_started(sid: str, local_id: str) -> None:
    """Keep the `local_…` ids this session started (start_session's return), kept apart from the ledger."""
    try:
        with open(_started_path(sid), encoding="utf-8") as fh:
            ids = json.load(fh)
        ids = ids if isinstance(ids, list) else []
    except (OSError, ValueError):
        ids = []
    if local_id in ids:
        return
    try:
        os.makedirs(state_dir(), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=state_dir(), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump((ids + [local_id])[-200:], fh)
        os.replace(tmp, _started_path(sid))
    except OSError:
        pass


def started_here(sid: str, local_id: str) -> bool:
    """This session started the session (start_session's return, or a card of this session it started by its id)."""
    if not local_id:
        return False
    try:
        with open(_started_path(sid), encoding="utf-8") as fh:
            if local_id in (json.load(fh) or []):
                return True
    except (OSError, ValueError, TypeError):
        pass
    return any(e.get("local_id") == local_id or e.get("started") == local_id for e in load(sid))


def launched_by(rec: dict) -> str:
    """The `local_…` of the session that started `rec` ('' when none, or when it is the user's fork). A session moved to
    top level (`detach_session`) keeps its spawnedFrom in the record: its launcher still started it (measured on the
    record: lineageDetached true with spawnedFrom.sessionId kept), so a launcher that detached its chore conductor
    right after the start, or a card's session that detached itself, still counts as the launcher's own."""
    lin = rec.get("lineage")
    if lin:
        return "" if lin.get("kind") == "fork" else (lin.get("parent") or "")
    if not rec.get("detached") or not rec.get("parent"):
        return ""
    try:
        with open(rec.get("path") or "", encoding="utf-8") as fh:
            sf = (json.load(fh) or {}).get("spawnedFrom") or {}
    except (OSError, ValueError, AttributeError):
        return ""
    return "" if sf.get("userFork") else str(sf.get("sessionId") or "")


def descends_from(rec: dict, caller_local: str) -> bool:
    """The parent links of `rec` (launched_by) reach `caller_local` (its child, grandchild, …). A user's fork is not a
    launch."""
    cur, seen = rec, set()
    for _ in range(TOUCH_MAX_DEPTH):
        parent = launched_by(cur or {})
        if parent == caller_local:
            return True
        if not parent or parent in seen:
            return False
        seen.add(parent)
        cur = ds.find(parent)
    return False


def session_names(rec: dict) -> list[str]:
    """The words the owner may name the session by: its ids, its title (and the work in it, without the model), its list name."""
    lid, cli = rec.get("local_id") or "", rec.get("cli_id") or ""
    names = [lid, lid[6:14] if lid.startswith("local_") else "", cli[:8]]
    title = (rec.get("title") or "").strip()
    head = window_names.work_of(title)
    names += [t for t in (title, head) if len(t) >= TOUCH_MIN_NAME]
    try:
        names += [s["name"] for s in (sm.live_sessions() if sm else [])
                  if (s.get("host") == lid or (cli and s.get("sessionId") == cli)) and len(s.get("name") or "") >= TOUCH_MIN_NAME]
    except Exception:
        pass
    return list(dict.fromkeys(n for n in names if n))


def owner_named_session(path: str, names: list[str]) -> str:
    """The owner's sentence that names the session in their last prompts ('' when none, or when their latest sentence
    that names it negates, complains or reports their own fix)."""
    quote = ""
    low = [n.lower() for n in names]
    for t in owner_prompts(path):   # oldest first
        for sent in TOUCH_SENTENCE.findall(t):
            s = sent.lower()
            if any(n in s for n in low):
                quote = "" if TOUCH_NEGATED.search(sent) else sent.strip()
    return quote[:120]


def _label(rec: dict | None) -> str:
    if not rec:
        return "?"
    title = (rec.get("title") or "").strip()
    return (rec.get("cli_id") or rec.get("local_id") or "?")[:8] + (f"「{title[:40]}」" if title else "")


def touch_check(inp: dict) -> tuple[int, str]:
    """TOUCH_GATE (module docstring): (2, why) when this session would change the model or effort of, stop or archive a
    desktop session it did not start and the owner did not name; (0, '') otherwise (and whenever a record is unreadable)."""
    tool = inp.get("tool_name") or ""
    verb = next((v for k, v in TOUCH_VERB.items() if tool.endswith(k)), "")
    if not verb or not touch_gate_on():
        return 0, ""
    target = str((inp.get("tool_input") or {}).get("session_id") or "").strip()
    sid = inp.get("session_id") or ""
    if not target or target == "self" or not sid:
        return 0, ""
    me = ds.find(sid)
    rec = ds.find(target)
    if not me or not rec:
        return 0, ""
    if rec.get("local_id") == me.get("local_id") or started_here(sid, rec.get("local_id") or "") \
            or descends_from(rec, me.get("local_id") or ""):
        return 0, ""
    if owner_named_session(inp.get("transcript_path") or "", session_names(rec)):
        return 0, ""
    launcher = launched_by(rec)
    if launcher:
        parent = ds.find(launcher)
        who = (f"起こした窓 = {_label(parent)} (SendMessage の to = {launcher})。 その窓に、 何を・なぜを 1 行で伝え、"
               " 変えるかはその窓が決める (その窓が本人に聞く)")
    else:
        who = ("app の記録に起こした窓が無い = 本人が開いた窓。 本人に 1 行で伝える (何を・なぜ")
        who += ("。 本人は app の model の menu で変えられる。 session は自分の model・effort を変えられない = app が断る)"
                if "変える" in verb else ")")
    return 2, (f"🛑 session-launch-check: {_label(rec)} はこの session が起こした session でも、 その子孫でもない。"
               f" この session からは {verb}操作をしない。\n  {who}。\n"
               f"  本人がこの窓の直近 {OWNER_WINDOW} 回の発言でその session の id ({(rec.get('cli_id') or '')[:8] or rec.get('local_id')})"
               " か題を出して頼んだときだけ、 ここから通る (打ち消し・苦情・本人が自分で直した報告の文は数えない)。"
               f" 規約 = {TOUCH_RULE}")


def not_worker_signatures() -> list[tuple[str, str]]:
    """The user's signatures of a launch that starts a coordinator rather than a worker: [(kind, text)], kind "re" or
    "lit". One per line of ~/.claude/session-launch-not-worker.txt (env SESSION_LAUNCH_NOT_WORKER_FILE): `re:` = a
    regular expression, anything else = a literal; blank lines and `#` lines are skipped, a line that does not compile
    is skipped. No file / unreadable = no signatures (the board-first gate stays as it was)."""
    path = os.environ.get("SESSION_LAUNCH_NOT_WORKER_FILE") or os.path.expanduser("~/.claude/session-launch-not-worker.txt")
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    out = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("re:"):
            try:
                re.compile(s[3:])
            except re.error:
                continue
            out.append(("re", s[3:]))
        else:
            out.append(("lit", s))
    return out


def not_worker_launch(prompt: str) -> bool:
    """A hand-off that carries one of the user's not-worker signatures (e.g. the line a coordinator session runs first
    to register itself): such a session is not a board worker, so the gate that asks a worker for a board request does
    not ask it for one (measured: a rule that starts a coordinator session with start_session met this gate and was
    passed only by writing the bypass token)."""
    for kind, s in not_worker_signatures():
        if (kind == "lit" and s in (prompt or "")) or (kind == "re" and re.search(s, prompt or "")):
            return True
    return False


def _self_fit_call(tool_input) -> str:
    return hashlib.sha256(json.dumps(tool_input or {}, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _self_fit_path(sid: str, rid: str, call: str) -> str:
    """One record per stopped call: the name carries the call, so a repeat can only take the record of its own call."""
    key = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{sid or 'unknown'}.{rid}.{call[:20]}")
    return os.path.join(state_dir(), key + ".self-fit.json")


def _self_fit_consume(path: str) -> str:
    """Check for the record of a stop and take it, in one step. 'ok' = this call took it (the one pass). 'gone' = there
    is none (the call was never stopped, or another repeat took the pass first). 'failed' = it cannot be told whether
    it is there (the directory cannot be searched), or it is there and cannot be taken, so a single pass cannot be
    guaranteed; an unknown state is never read as 'gone'. The gate is a rename: of two repeats at the same time exactly one
    renames the record away (measured on macOS: two simultaneous unlink calls on one path can both report success; a
    rename, a hard link and an exclusive create let exactly one caller win). Nothing is read before the rename, so no
    other call's record can come in between the check and the take."""
    used = f"{path}.used.{os.getpid()}.{os.urandom(6).hex()}"
    try:
        os.rename(path, used)
    except FileNotFoundError:
        return "gone"
    except OSError:
        return "failed"   # the state cannot be told (e.g. the directory cannot be searched): not "gone"
    try:
        os.unlink(used)
    except OSError:
        pass
    return "ok"


def relay_self_fit(inp: dict, rid: str, rec: dict | None) -> str:
    """A fresh window told to start a worker that it could be itself: the board's launch record names another session
    as the requester, the model and effort it asks for are this session's own, and this is the session's first owner
    turn (so it holds no other role yet). Measured: a launch instruction pasted by hand into such a window started a
    second window on the same model and effort, and the work ran in the child while the pasted window idled. Stops the
    start once and prints the line to ask the owner; the identical start_session sent again passes, once: the pass is
    used up by taking the record away, so a third identical call is a new start and is stopped again. A start whose
    arguments changed is another call with its own record: it is stopped once as well, and its repeat takes only its
    own record. One record lets one repeat through: of two repeats at the same time, the one that takes it passes and
    the other is stopped as a new start; if the record cannot be taken, the repeat is stopped rather than let through
    twice. The stop does not check that the owner was asked or what the owner answered. A session that posted the
    request itself, or one past its first owner turn (a conductor starting workers), is never stopped here. The
    requester is compared by its full id; only a record that holds a short id (8 characters) is compared by that prefix."""
    if not rec or not rid or os.environ.get("SESSION_LAUNCH_SELF_FIT") == "0":
        return ""
    sid = inp.get("session_id") or ""
    requester = str(rec.get("requester") or "")
    if not sid or not requester or requester == sid or (len(requester) == 8 and sid.startswith(requester)):
        return ""
    own = ds.find(sid)
    want_m, want_e = (rec.get("model") or ""), (rec.get("effort") or "").lower()
    if not own or not want_m or not want_e:
        return ""
    if not model_matches(want_m, own.get("model") or "") or want_e != (own.get("effort") or "").lower():
        return ""
    try:
        turns = len(owner_turn.owner_entries(inp.get("transcript_path") or ""))
    except Exception:
        turns = 0
    if turns > 1:
        return ""
    call = _self_fit_call(inp.get("tool_input"))
    path = _self_fit_path(sid, rid, call)
    used = _self_fit_consume(path)
    if used == "ok":
        return ""   # the one pass of this call's record
    if used == "failed":
        return (f"🛑 session-launch-check: 止めた控え ({path}) が在るかを確かめられないか、 在るのに取れない (権限など)。"
                " 控え 1 つで通す起動を 1 件に限れないので通さない。 本人に伝え、 控えの置き場所を読み書きできる状態に直してから出し直す"
                f" (検査を切る = env SESSION_LAUNCH_SELF_FIT=0)。 規約 = {SELF_FIT_RULE}")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"request": rid, "call": call, "at": time.time()}, fh)
    except OSError:
        return ""   # the stop cannot be remembered = do not stop (a stop that repeats on every retry is worse)
    handoff = os.path.join(os.path.dirname(rec.get("_path") or ""), rid + ".handoff.txt")
    return (f"🛑 session-launch-check: この窓は依頼 {rid} の依頼元ではなく (依頼元 = {requester[:8]})、 起動先の条件"
            f" (model {want_m}・effort {want_e}) はこの窓と同じ。 開かれたばかりの窓に貼られた指示なら、 別の窓を起こさず、"
            f" この窓がそのまま worker として引き受けられる (hand-off 文 = {handoff})。\n"
            "  起こす前に本人に 1 行で確かめる: この窓で引き受けるか、 別の窓を起こすか。 別の窓でよければ、 引数を変えずに同じ"
            f" start_session をもう一度出す (同じ引数の 2 回目だけ通る。 3 回目は新しい起動としてまた止まる。"
            f" この検査は本人の答えを見ない)。 規約 = {SELF_FIT_RULE}")


def pre_start(inp: dict) -> tuple[int, str]:
    ti = inp.get("tool_input") or {}
    if ti.get("proposal_id") and not ti.get("prompt"):
        return 0, ""
    prompt, title = ti.get("prompt") or "", ti.get("title") or ""
    rid, root = board_named(prompt)
    rec = board_launch_record(prompt)
    if board_first_on() and NO_BOARD not in title + prompt:
        if ti.get("initiation") == "user_asked" and not REQUEST_ID.search(prompt) and not not_worker_launch(prompt):
            return 2, ("🛑 session-launch-check: worker は掲示板の request を経て起こす (この機械の設定 = 掲示板を経路の軸にする)。\n"
                       "  1. board.py request … --to claude --to-session role-<project>-<仕事> --surface desktop で依頼を出す\n"
                       "  2. 出力の start_session の引数 (model・effort・title・prompt) で起こす\n"
                       f"  掲示板を通さない理由があるなら title か prompt に {NO_BOARD} と理由を書いて出し直す。 規約 = {RULE}")
        if rid and rec is None:
            # A card or a start written by hand for a request someone else posted (a co-author's AI, another machine) has
            # no launch record here, so neither the model nor the effort was checked against anything (measured: a card
            # for a co-author's review request went out as Fable max by hand).
            return 2, (f"🛑 session-launch-check: この hand-off は掲示板の依頼 {rid} を名指すが、 この機械に起動の記録が無い"
                       " (相手側の AI や別の機械が出した依頼)。 手で書いた引数は model・effort を何とも照合しない。\n"
                       f"  python3 ~/Claude/ai-collaboration/board/board.py launch --root {root} --request {rid} --agent claude --session <自分の id>"
                       " [--expect-model … --effort … --reason '…'] で記録と start_session の引数を作り、 出た引数で起こす"
                       " (本人が押す card なら initiation だけ own_initiative に替える)。"
                       f" 掲示板を通さない理由があるなら {NO_BOARD} と理由。 規約 = {RULE}")
    if rec:
        want_m, want_e = (rec.get("model") or ""), (rec.get("effort") or "")
        got_m, got_e = (ti.get("model") or ""), (ti.get("effort") or "")
        diffs = []
        if want_m and got_m and not model_matches(want_m, got_m):
            diffs.append(f"model {got_m} (掲示板の request は {want_m})")
        if want_e and got_e and want_e != got_e:
            diffs.append(f"effort {got_e} (掲示板の request は {want_e})")
        if diffs:
            return 2, ("🛑 session-launch-check: 起こし方は掲示板の request が決める。 start_session の引数が request の記録と違う: "
                       + " / ".join(diffs) + "。\n  request の出力の start_session の引数で出し直す。 model を変えるなら request を出し直す"
                       f" (記録 = {rec.get('_path', 'outbox の launch.json')})。 規約 = {RULE}")
    stop = relay_self_fit(inp, rid, rec)
    if stop:
        return 2, stop
    if premium_gate_on():
        top, mx, where = premium_asked(ti)
        if rec and tier(rec.get("model") or "") == "fable":
            top = True; where.append(f"掲示板の記録 model {rec.get('model')}")
            if not (rec.get("model_quote") or "").strip() and board_names_only(rec):
                return 2, ("🛑 session-launch-check: 掲示板の記録は Fable の worker なのに、 本人の名指し (model_quote) が無い。"
                           " この掲示板は Opus 以外を本人の名指しでしか起こさないので、 記録の理由の文だけでは通さない"
                           f" (記録 = {rec.get('_path', 'outbox の launch.json')})。 本人がこの依頼で名指したなら掲示板の request を"
                           " --model-quote '<本人の発言そのまま>' で出し直す。 名指しが無いなら --expect-model opus で出し直すか、"
                           " 起こす前に本人に 1 行で聞く。 規約 = ai-collaboration/board/CONTRACT.md#launch-model-allow")
        if rec and (rec.get("effort") or "").lower() == "max":
            mx = True; where.append("掲示板の記録 effort max")
        if top or mx:
            miss = premium_missing(top, mx, title + " " + prompt, inp.get("transcript_path") or "", (rec or {}).get("reason") or "")
            if miss:
                return 2, premium_refusal(miss, where)
    return 0, ""


def pre_set(inp: dict) -> tuple[int, str]:
    """set_session_model to the top tier / set_session_effort to max: the reason the launch carried (the ledger), or the
    owner's naming in their last prompts. The app caps a start at the launcher's model, so the raise happens here
    (measured: the owner refused the raise of a card's worker to Fable here). TOUCH_GATE comes first."""
    rc, txt = touch_check(inp)
    if rc:
        return rc, txt
    if not premium_gate_on():
        return 0, ""
    ti = inp.get("tool_input") or {}
    local_id = ti.get("session_id") or ""
    top = bool(ti.get("model")) and tier(str(ti["model"])) == "fable"
    mx = str(ti.get("effort") or "").lower() == "max"
    if not (top or mx):
        return 0, ""
    entries = load(inp.get("session_id") or "")
    hit = next((e for e in entries if local_id and e.get("local_id") == local_id), None)
    if hit is None and local_id:
        rec = ds.find(local_id) or {}
        title = rec.get("title") or ""
        hit = next((e for e in reversed(entries) if title and e.get("title") == title and e.get("reason")), None)
    miss = premium_missing(top, mx, "", inp.get("transcript_path") or "", (hit or {}).get("reason") or "")
    if not miss:
        return 0, ""
    what = (f"model {ti.get('model')}" if top else "") + (" / " if top and mx else "") + ("effort max" if mx else "")
    return 2, premium_refusal(miss, [f"{local_id} を {what} に上げる"])


def launch_reason(ti: dict) -> str:
    """The reason a launch gave for the top tier or max (a token in title/prompt, or the board's launch record)."""
    text = (ti.get("title") or "") + " " + (ti.get("prompt") or "")
    m = MODEL_REASON.search(text) or EFFORT_REASON.search(text)
    return (m.group(1).strip() if m else "") or ((board_launch_record(ti.get("prompt") or "") or {}).get("reason") or "")


def post_start(inp: dict) -> str:
    text = flatten(inp.get("tool_response"))
    ti = inp.get("tool_input") or {}
    sid = inp.get("session_id") or ""
    task = re.search(r"task_id: (task_[0-9a-z]+)", text)
    if task and "Started session" not in text and ti.get("title"):
        # A card: no session until the owner clicks it, so the later raise (set_session_model) finds the card by title,
        # and a start by proposal_id (no prompt) finds the asked model and effort here.
        reason = launch_reason(ti)
        want_m, want_e = requested(ti)
        fields = {k: v for k, v in (("reason", reason), ("want_model", want_m), ("want_effort", want_e)) if v}
        if fields:
            upsert(sid, "proposal:" + task.group(1), title=ti["title"], state="proposal", **fields)
        return card_note(sid, ti["title"], want_m, want_e)
    m = ds.LOCAL_RE.search(text)
    if not m or "Started session" not in text:
        return ""
    local_id = m.group(0)
    # TOUCH_GATE: this session started it, whatever it asked for (a detached one stays this session's own launch). A
    # file of its own, so the model checks below (which read the ledger's entries) do not treat it as a worker to watch.
    note_started(sid, local_id)
    want_m, want_e = requested(ti)
    reason = launch_reason(ti)
    if ti.get("proposal_id") and not (want_m or want_e or reason):
        # the owner told the launcher to start a card: the call carries only its id, the card's entry carries the rest
        card = next((e for e in load(sid) if e.get("local_id") == "proposal:" + str(ti["proposal_id"])), {})
        want_m, want_e, reason = card.get("want_model", ""), card.get("want_effort", ""), card.get("reason", "")
        ti = {**ti, "title": ti.get("title") or card.get("title", "")}
        if card:
            upsert(sid, card["local_id"], state="started", started=local_id)
    if reason:
        upsert(sid, local_id, reason=reason, title=ti.get("title") or "")
    if not want_m and not want_e:
        return ""
    rec = ds.wait_for(local_id, float(os.environ.get("SESSION_LAUNCH_WAIT", "3")))
    if not rec:
        upsert(sid, local_id, want_model=want_m, want_effort=want_e, state="unknown", title=ti.get("title") or "")
        return (f"[session-launch-check] {local_id} の app の記録がまだ読めない = 何の model で起きたか確かめられていない。"
                f" 「起きた」 と言う前に python3 ~/Claude/claude-config/scripts/session-model.py {local_id} で読む。"
                f" 違っていれば worker は go 待ちで止まる = Bash の run_in_background で `{watch_cmd(local_id, want_m, want_e)}` を出す"
                " (worker の最初の turn の終わりでこの session を起こし、 次の一手を 1 行で出す)。")
    diffs = mismatch(want_m, want_e, rec)
    detach = bool((board_launch_record(ti.get("prompt") or "") or {}).get("detach"))
    upsert(sid, local_id, want_model=want_m, want_effort=want_e, state="mismatch" if diffs else "ok", detach=detach,
           got_model=rec.get("model", ""), got_effort=rec.get("effort", ""), title=ti.get("title") or rec.get("title", ""))
    if not diffs:
        return detach_note(local_id) if detach else ""
    head = ("⚠️ session-launch-check: start_session で起こした session は、 app の記録で "
            + " / ".join(diffs) + " で起きた。 start_session は呼び元より高い model と受けない effort を黙って捨てる (実測)。")
    if not (want_m and not model_matches(want_m, rec.get("model", ""))):
        # effort only: the record set before the worker's first turn starts (about a minute after the start) is what that
        # turn runs on (measured: raised right after the start, the first turn ran at the asked effort; raised after the
        # first turn, the worker stopped at step 0), so the setter comes first and the watch reads the outcome
        how = (f"  直し方: (1) この turn のうちに、 まず {fix_steps(local_id, want_m, want_e, rec)} を出す。 worker の最初の turn は"
               " 起こしてから約 1 分後に始まり、 その前に記録が直れば最初の turn から頼んだ値で動いて step 0 を通り、 claim する"
               " (実測: 起こした直後に上げると最初の turn から頼んだ値、 最初の turn の後に上げると step 0 で止まった)。"
               " 呼び元より高い effort は app が本人に承認の確認を出す = 返りは本人が押してから。\n"
               f"  (2) 返りの後、 同じ turn に Bash の run_in_background で `{watch_cmd(local_id, want_m, want_e)}` を出して turn を"
               " 終える。 見張りの 1 行どおり: worker が掲示板の依頼を claim した = go は要らない / 承認が最初の turn に間に合わず"
               " step 0 で止まった (記録は合う) = go を送る。 ほかの子が動いていると、 app は子の turn の終わりでこの session を"
               " 起こさない (実測) = 背景の見張りの終わりが起こす。\n")
    else:
        how = (" worker は hand-off 文の model の確かめで最初の turn を止め、 go を待つ。\n"
               f"  直し方: (1) この turn のうちに Bash の run_in_background で `{watch_cmd(local_id, want_m, want_e)}` を出して"
               " turn を終える。 ほかの子が動いていると、 app は子の turn の終わりでこの session を起こさない (実測) = 背景の見張りの"
               " 終わりが起こす。 model を直すのは worker の最初の turn が終わってから (最初の turn の前に返った model の切り替えが、"
               " 最初の turn に効かなかった = 実測)。\n"
               f"  (2) 見張りが終わったら出た 1 行どおり: 記録が違う = {fix_steps(local_id, want_m, want_e, rec)} を出し、 同じ見張りを"
               " もう一度 (turn が終わっていればすぐ返る) / 合う = go を送る / worker が掲示板の依頼を claim 済み = go は要らない。\n")
    return (head + how +
            f"  記録が合うまで、 この session への SendMessage はこの検査が止める (本人がこの model でよいと言ったなら message に"
            f" {OK_TOKEN})。 本人に「起きた」 と言うのは記録が合ってから。"
            + (" go の後に detach_session (掲示板の request の --detach)。" if detach else "") + f" 規約 = {RULE}")


TIER_RANK = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}


def card_note(sid: str, title: str, want_m: str, want_e: str) -> str:
    """A card asking for more than the launcher runs on: the click starts the worker on the launcher's model and
    effort (measured: a max card from an xhigh launcher started at xhigh), so the worker stops at its step 0. The click
    is no tool call of the launcher's, so no launch hook and no watch follow it, and with other children running the
    worker's turn end does not wake the launcher. What wakes it is the worker's own line at step 0 (a SendMessage)."""
    own = ds.find(sid) if sid else None
    if not own or not (want_m or want_e):
        return ""
    above = TIER_RANK.get(tier(want_m), 0) > TIER_RANK.get(tier(own.get("model", "")), 0) if want_m else False
    other_effort = bool(want_e and own.get("effort") and want_e != own["effort"].lower())
    if not (above or other_effort):
        return ""
    asked = " / ".join(x for x in (want_m, f"effort {want_e}" if want_e else "") if x)
    return (f"[session-launch-check] card「{title[:50]}」 は {asked} を頼み、 この session は {own.get('model') or '?'} / effort"
            f" {own.get('effort') or '?'}。 押されると子は頼んだ値でなくこの session の値で起き、 手順 0 で止まる見込み"
            " (effort は実測、 model は start_session と同じ扱いと見ている)。"
            " 押す操作はこの session の tool 呼び出しを経ないので、 起動の hook も見張りも出ない。 子は止まる前に「go 待ち」 の 1 行を"
            " この session へ SendMessage で送る (掲示板の hand-off の手順 0 と Stop の検査。 message はほかの子が動いていてもこの"
            " session を起こす = 実測)。 その 1 行が来たら set_session_model / set_session_effort → 記録を読んで go。"
            f" 規約 = {RULE}")


def versioned_model(want: str) -> str:
    """The id set_session_model takes: a tier word ("fable") as the newest version of that tier on this machine. The app
    refuses the bare word ("Unknown model") after its confirmation was already answered, so the owner was asked twice
    for one window (measured). A versioned id, or no list to read, stays as given."""
    if want.lower() not in TIER_WORDS:
        return want
    try:
        import model_versions
        return model_versions.best_model(want)[0] or want
    except Exception:
        return want


def fix_steps(local_id: str, want_m: str, want_e: str, rec: dict) -> str:
    """The setter calls that bring the app's record to the asked model and effort ('' when nothing differs)."""
    steps = []
    model_off = bool(want_m) and not model_matches(want_m, rec.get("model", ""))
    if model_off:
        steps.append(f"set_session_model(session_id={local_id}, model={versioned_model(want_m)})")
    if want_e and (model_off or want_e != (rec.get("effort") or "").lower()):
        # after a model switch the effort moved to another value (measured), so it is set again even when it matched
        steps.append(("その後に " if model_off else "") + f"set_session_effort(session_id={local_id}, effort={want_e})")
    return " と ".join(steps)


def watch_cmd(local_id: str, want_m: str = "", want_e: str = "") -> str:
    """The background watch on a worker's first turn, as the literal command for Bash run_in_background."""
    return (f"python3 ~/Claude/claude-config/scripts/session-launch-check.py {WATCH_FLAG} {local_id}"
            + (f" --model {want_m}" if want_m else "") + (f" --effort {want_e}" if want_e else ""))


def watch_running(local_id: str) -> bool:
    """A `--wait-first-turn` watch on this worker is running on this machine (ps; a test reads SESSION_LAUNCH_PS_FILE)."""
    try:
        f = os.environ.get("SESSION_LAUNCH_PS_FILE")
        if f:
            with open(f, encoding="utf-8") as fh:
                ps = fh.read()
        else:
            import subprocess
            ps = subprocess.run(["ps", "-ax", "-o", "command="], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return False
    return any("session-launch-check.py" in ln and WATCH_FLAG in ln and local_id in ln for ln in ps.splitlines())


def detach_note(local_id: str) -> str:
    return (f"[session-launch-check] {local_id} は頼んだ model・effort で動いている。 掲示板の request の指定 (--detach) どおり、 いま"
            f" detach_session(session_id={local_id}) を出す = 一覧の上の段に独立させ、 子の turn の終わりの知らせを依頼元に来させない"
            f" (判断の問いは子が掲示板の note か SendMessage で依頼元に出す。 提出と blocker は掲示板の watch で届く)。 規約 = {DETACH_RULE}")


def rename_note(local_id: str, model: str) -> str:
    """After a change of model: the name that shows the new family, as one call to make; '' when the name is right already."""
    rec = (ds.find(local_id) if local_id.startswith("local_") else None) or {}
    now = rec.get("title") or ""
    new = window_names.rename(now, model) if now and model else ""
    if not new or new == now:
        return ""
    return (f"[session-launch-check] 窓の名前の model も同じ時に直す = set_session_title(session_id={local_id}, title=\"{new}\")"
            f" (今の名前 =「{now}」)。 規約 = {NAME_RULE}")


def post_set(inp: dict) -> str:
    """What to do after set_session_model / set_session_effort: the watch on a worker's first turn, and the name."""
    ti = inp.get("tool_input") or {}
    return "\n".join(x for x in (post_set_watch(inp), rename_note(ti.get("session_id") or "", str(ti.get("model") or ""))) if x)


def post_set_watch(inp: dict) -> str:
    ti = inp.get("tool_input") or {}
    local_id = ti.get("session_id") or ""
    sid = inp.get("session_id") or ""
    if not local_id.startswith("local_"):
        return ""
    hit = next((e for e in load(sid) if e.get("local_id") == local_id), None)
    if hit is None:
        return ""
    was = hit.get("state")
    if ti.get("model"):
        hit = upsert(sid, local_id, want_model=ti["model"], state="pending")
    if ti.get("effort"):
        hit = upsert(sid, local_id, want_effort=str(ti["effort"]).lower(), state="pending")
    if was == "ok" or watch_running(local_id) or time.time() - float(hit.get("set_told") or 0) < 120:
        # a worker started as asked is already at work; a running watch reads the new record when it ends; the model
        # and the effort setters come in a row, so the line is said once for the pair
        return ""
    hit = upsert(sid, local_id, set_told=time.time())
    return (f"[session-launch-check] {local_id} は起こした時の記録が頼んだ値と違った。 worker の最初の turn がこの切り替えより"
            " 後に始まれば (起こしてから約 1 分。 effort の切り替えはそうなれば最初の turn に効いた = 実測)、 頼んだ値で動いて claim する。"
            " 先に始まっていれば step 0 で止まって go を待つ。"
            f" どちらかを見張りが読む = この turn のうちに Bash の run_in_background で `{watch_cmd(local_id, hit.get('want_model', ''), hit.get('want_effort', ''))}`"
            " を出す (worker が claim する・最初の turn が終わる = もう終わっていればすぐ、 この session を起こし、 記録を読み直して"
            f" 次の一手を 1 行で出す: claim した = go は要らない / 合う = go / 違う = 直してもう一度)。 go は見張りの 1 行の後に送る。 規約 = {RULE}")


# ---- the watch on a worker's first turn (`--wait-first-turn`) and the Stop check (`--hook-stop`) ----

def _child_wrap():
    """child-wrap-check.py as a module: its locate / scan_child read the child's movement (one implementation)."""
    import importlib.machinery
    import types
    path = os.path.join(HERE, "child-wrap-check.py")
    mod = types.ModuleType("child_wrap_check")
    mod.__file__ = path
    importlib.machinery.SourceFileLoader("child_wrap_check", path).exec_module(mod)
    return mod


def _transcript_entries(path: str):
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return
    with fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                yield e


def claimed_after(path: str, since: float) -> bool:
    """The worker ran the board's `claim` after `since` = it went to work without waiting for `go`."""
    for e in _transcript_entries(path):
        if e.get("type") != "assistant":
            continue
        ts = parse_when(str(e.get("timestamp") or "")) or 0
        if ts < since:
            continue
        for b in (e.get("message") or {}).get("content") or []:
            if (isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Bash"
                    and CLAIM_CALL.search(str((b.get("input") or {}).get("command") or ""))):
                return True
    return False


def last_reply(path: str, width: int = 200) -> str:
    """The worker's last reply text, on one line (for the launcher to see whether it waits for `go`)."""
    last = ""
    for e in _transcript_entries(path):
        if e.get("type") != "assistant":
            continue
        texts = [b.get("text", "") for b in (e.get("message") or {}).get("content") or []
                 if isinstance(b, dict) and b.get("type") == "text" and b.get("text", "").strip()]
        if texts:
            last = " ".join(" ".join(texts).split())
    return last[:width] + ("…" if len(last) > width else "")


def first_turn_ended(cw, c: dict, since: float) -> tuple[bool, str]:
    """The worker's first turn has ended: its transcript has a reply after the launch (the turn started) and the live
    registry does not show it busy or waiting. The app record's lastTurnEdgeAt is not read here: a session just
    created carries an edge later than its creation before its first prompt arrives (measured: the watch read
    'ended' 35 s before the worker's first prompt), which child-wrap-check's turn_done_after would count."""
    if c["status"] == "busy":
        return False, "動いている"
    if c["status"] == "waiting":
        return False, cw.WAITING_TEXT
    ev = cw.scan_child(c.get("path") or "")
    if not any(r and cw._epoch(r) > since for r in ev["replies"]):
        return False, "最初の turn がまだ始まっていない"
    return True, "終わった" if c["status"] != "(not live)" else "終わった (process は無い)"


def wait_first_turn(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="session-launch-check.py " + WATCH_FLAG)
    ap.add_argument("local_id")
    ap.add_argument("--model", default="")
    ap.add_argument("--effort", default="")
    ap.add_argument("--since", default="", help="epoch seconds or ISO time (default: the app record's creation time)")
    ap.add_argument("--max-minutes", type=float, default=WATCH_MAX_MIN)
    ap.add_argument("--interval", type=float, default=WATCH_INTERVAL)
    a = ap.parse_args(argv)
    local = a.local_id
    cw = _child_wrap()
    launcher = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    hit = next((e for e in load(launcher) if e.get("local_id") == local), {}) if launcher else {}
    want_m = a.model or hit.get("want_model", "")
    want_e = (a.effort or hit.get("want_effort", "")).lower()
    since = None
    if a.since:
        try:
            since = float(a.since)
        except ValueError:
            since = parse_when(a.since)
    if since is None:
        created = cw._raw_record(ds.find(local)).get("createdAt")
        since = created / 1000 - 1 if isinstance(created, (int, float)) else time.time() - 120
    grace = float(os.environ.get("SESSION_LAUNCH_WATCH_GRACE", WATCH_GRACE_S))
    start = time.time()
    deadline = start + a.max_minutes * 60
    claimed, why, c = False, "", None
    while True:
        c = cw.locate(local)
        if not c:
            if time.time() - start >= grace and not ds.find(local):
                break   # nowhere: reported below
            done, why = False, "app の一覧にまだ出ていない"
        elif c.get("path") and claimed_after(c["path"], since):
            claimed = True
            break
        else:
            done, why = first_turn_ended(cw, c, since)
        if done:
            break
        if time.time() > deadline:
            print(f"⌛ session-launch-check: {local} の最初の turn が {a.max_minutes:g} 分たっても終わらない ({why})。"
                  " worker の窓で許可・入力の確認が出ていないかを本人に見てもらうか、 同じ見張りをもう一度"
                  f" Bash の run_in_background で: {watch_cmd(local, want_m, want_e)}")
            return 3
        time.sleep(a.interval)
    rec = ds.find(local)
    if not rec and not c:
        print(f"⚠️ session-launch-check: {local} が app の記録にも生きている session の一覧にも無い = 起きていない。"
              " 本人に一覧を見てもらう (start_session の返りの id を確かめる)。")
        return 2
    rec = rec or {}
    title = rec.get("title") or (c or {}).get("title") or local
    asked = f" (頼んだのは {want_m or '指定なし'} / {want_e or '指定なし'})" if (want_m or want_e) else ""
    head = (f"🚦 session-launch-check: {title} ({local}) — "
            + ("掲示板の依頼を claim した = go を待たずに仕事に入った" if claimed else f"最初の turn が終わった ({why})")
            + f"。 app の記録 = model {rec.get('model') or '?'} / effort {rec.get('effort') or '?'}{asked}")
    lines = [head]
    reply = last_reply((c or {}).get("path") or "")
    if reply:
        lines.append(f"  worker の最後の 1 行: 「{reply}」")
    diffs = mismatch(want_m, want_e, rec) if rec else ["app の記録が読めない"]
    if (c or {}).get("status") == "(not live)" and not claimed:
        lines.append("  (worker の process がこの機械に無い = 窓が閉じられたか archive された。 go が届かなければ本人に一覧で開いてもらう)")
    if claimed:
        if launcher:
            upsert(launcher, local, state="ok", proceeded=True)
        lines.append("  次の一手: go は要らない (提出は掲示板の watch で届く)。"
                     + (f" ただし記録が頼んだ値と違う ({' / '.join(diffs)}) = 本人に 1 行で伝える。" if diffs else "")
                     + (f" 掲示板の request の指定 (--detach) どおり detach_session(session_id={local}) を出す。"
                        if hit.get("detach") and not diffs else ""))
    elif diffs and rec:
        lines.append(f"  次の一手: 記録が違う ({' / '.join(diffs)}) = {fix_steps(local, want_m, want_e, rec)} を出し、"
                     f" 同じ見張りをもう一度 Bash の run_in_background で: {watch_cmd(local, want_m, want_e)}"
                     " (turn が終わっていればすぐ返る)。 go はまだ送らない。")
    elif diffs:
        lines.append(f"  次の一手: app の記録が読めない = python3 ~/Claude/claude-config/scripts/session-model.py {local} で読む。")
    else:
        lines.append(f"  次の一手: 記録が頼んだ値と合う = いま SendMessage(to={local}) で go を送る"
                     " (worker の最後の 1 行が go 待ちでなく問いや報告なら、 go ではなくそれに答える)。")
    print("\n".join(lines))
    return 0


def hook_stop(inp: dict, mode: str) -> str:
    """Stop: a worker whose start record differed (it stops for `go`) and has neither a running watch nor a delivered
    `go` (the ledger is not ok) when the launcher ends its turn. Once per worker and asked values; observe = record."""
    if mode == "off":
        return ""
    sid = inp.get("session_id") or ""
    now = time.time()
    entries = [e for e in load(sid) if e.get("state") in STOP_STATES and str(e.get("local_id", "")).startswith("local_")]
    fresh = []
    for e in entries:
        try:
            age = now - calendar.timegm(time.strptime(str(e.get("updated") or ""), "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError:
            continue
        key = f"{e.get('want_model', '')}|{e.get('want_effort', '')}"
        if age < STOP_RECENT_S and e.get("stop_noted") != key and not watch_running(e["local_id"]):
            fresh.append((e, key))
    if not fresh:
        return ""
    for e, key in fresh:
        upsert(sid, e["local_id"], stop_noted=key)
    if mode == "observe":
        try:
            os.makedirs(state_dir(), exist_ok=True)
            with open(os.path.join(state_dir(), "stop-observe.jsonl"), "a", encoding="utf-8") as fh:
                for e, _ in fresh:
                    fh.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "launcher": sid,
                                         "worker": e["local_id"], "title": e.get("title", ""), "state": e.get("state"),
                                         "want": [e.get("want_model", ""), e.get("want_effort", "")],
                                         "got": [e.get("got_model", ""), e.get("got_effort", "")]}, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return ""
    lines = ["🚦 起こした worker が go 待ちで止まるのに、 見張りも go も出さずに turn を終えようとしている"
             " (ほかの子が動いていると、 worker が止まった知らせではこの session は起こされない):"]
    for e, _ in fresh:
        lines.append(f"- {e.get('title') or e['local_id']} ({e['local_id']}) → Bash の run_in_background で"
                     f" `{watch_cmd(e['local_id'], e.get('want_model', ''), e.get('want_effort', ''))}`")
    lines.append(f"この知らせは worker ごとに 1 回だけ。 規約 = {RULE}")
    return json.dumps({"decision": "block", "reason": "\n".join(lines)}, ensure_ascii=False)


HANDOFF_RUN = re.compile(r"must run on (claude-[a-z0-9.-]+|fable|opus|sonnet|haiku|mythos)\b(?:[^.\n]{0,40}?\bat ([a-z]+) effort)?", re.I)
HANDOFF_HEAD = 8   # the hand-off is the window's first prompt; only the first user entries are read for it


def handoff_asked(path: str) -> tuple[str, str]:
    """(model, effort) the hand-off line (`must run on <model> at <effort> effort`) in a window's first prompts asks for."""
    seen = 0
    for e in _transcript_entries(path):
        if e.get("type") != "user" or e.get("isMeta") or e.get("isCompactSummary"):
            continue
        c = (e.get("message") or {}).get("content")
        if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            continue
        text = c if isinstance(c, str) else " ".join(b.get("text", "") for b in (c or []) if isinstance(b, dict) and b.get("type") == "text")
        m = HANDOFF_RUN.search(text or "")
        if m:
            return m.group(1), (m.group(2) or "").lower()
        seen += 1
        if seen >= HANDOFF_HEAD:
            break
    return "", ""


def sent_to(path: str, target: str) -> bool:
    """The window called SendMessage to `target` (a `local_…`; a uds address or session id prefix resolves to it)."""
    for e in _transcript_entries(path):
        if e.get("type") != "assistant":
            continue
        for b in (e.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "SendMessage":
                to = str((b.get("input") or {}).get("to") or "").strip()
                if to and (to == target or target in to or resolve_to(to) == target):
                    return True
    return False


def _session_model_cli():
    """session-model.py as a module: its expect_report writes the worker's line to the starter (one implementation)."""
    import importlib.machinery
    import types
    path = os.path.join(HERE, "session-model.py")
    mod = types.ModuleType("session_model_cli")
    mod.__file__ = path
    importlib.machinery.SourceFileLoader("session_model_cli", path).exec_module(mod)
    return mod


def hook_stop_worker(inp: dict, mode: str) -> str:
    """Stop in a worker window: the hand-off asked for a model / effort the app's record does not hold (the worker
    stops at its step 0 for `go`), the app's record names the session that started it, and the window has neither
    claimed the request nor sent that session a message. The starter is not woken by this turn's end while its other
    children run (measured), and a click on a card is no tool call of the starter's, so no watch exists either; a
    SendMessage from the worker wakes it (measured). Once per window and asked values."""
    if mode == "off":
        return ""
    sid = inp.get("session_id") or ""
    rec = ds.find(sid) if sid else None
    if not rec or not rec.get("parent"):
        return ""
    path = inp.get("transcript_path") or ""
    want_m, want_e = handoff_asked(path)
    if not (want_m or want_e):
        return ""
    diffs = mismatch(want_m, want_e, rec)
    if not diffs:
        return ""
    key = f"{want_m}|{want_e}"
    me = next((e for e in load(sid) if e.get("local_id") == "worker-self"), {})
    if me.get("stop_noted") == key or claimed_after(path, 0) or sent_to(path, rec["parent"]):
        return ""
    upsert(sid, "worker-self", stop_noted=key)
    if mode == "observe":
        try:
            os.makedirs(state_dir(), exist_ok=True)
            with open(os.path.join(state_dir(), "stop-observe.jsonl"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "side": "worker",
                                     "worker": rec.get("local_id", ""), "starter": rec["parent"], "want": [want_m, want_e],
                                     "got": [rec.get("model", ""), rec.get("effort", "")]}, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return ""
    row = {"app_model": rec.get("model", ""), "app_effort": rec.get("effort", ""), "app_local": rec.get("local_id", ""),
           "app_parent": rec["parent"]}
    _, text = _session_model_cli().expect_report(row, want_m, want_e)
    return json.dumps({"decision": "block", "reason": "🚦 この窓は hand-off の手順 0 で go を待って止まるのに、 起こした session へ"
                       " まだ何も送っていない。\n" + text + f"\n送ったら、 止まると 1 行で言って turn を終える。 この知らせは 1 回だけ。 規約 = {RULE}"},
                      ensure_ascii=False)


def combine_stop(*outs: str) -> str:
    """One Stop answer from several checks: the block reasons joined, else nothing."""
    reasons = []
    for o in outs:
        try:
            d = json.loads(o) if o else {}
        except ValueError:
            continue
        if d.get("decision") == "block" and d.get("reason"):
            reasons.append(d["reason"])
    return json.dumps({"decision": "block", "reason": "\n\n".join(reasons)}, ensure_ascii=False) if reasons else ""


def resolve_to(to: str) -> str:
    """SendMessage `to` → the `local_…` id when it names a desktop session (local id, uds address, or registry)."""
    t = (to or "").strip()
    if t.startswith("local_"):
        return t
    if sm is None:
        return ""
    try:
        for s in sm.live_sessions():
            if t and (s.get("address") == t or s.get("sessionId", "").startswith(t)) and s.get("host", "").startswith("local_"):
                return s["host"]
    except Exception:
        return ""
    return ""


def pre_send(inp: dict) -> tuple[int, str]:
    ti = inp.get("tool_input") or {}
    sid = inp.get("session_id") or ""
    entries = load(sid)
    if not entries:
        return 0, ""
    local_id = resolve_to(ti.get("to") or "")
    hit = next((e for e in entries if e.get("local_id") == local_id), None) if local_id else None
    if not hit or hit.get("state") == "ok":
        return 0, ""
    msg = (ti.get("message") or "") + " " + (ti.get("summary") or "")
    after = detach_note(local_id) if hit.get("detach") else ""   # the go passes: the worker can leave the requester now
    if OK_TOKEN in msg:
        upsert(sid, local_id, state="ok", accepted=True)
        return 0, after
    rec = ds.find(local_id)
    if not rec:
        return 0, ""
    diffs = mismatch(hit.get("want_model", ""), hit.get("want_effort", ""), rec)
    if not diffs:
        upsert(sid, local_id, state="ok", got_model=rec.get("model", ""), got_effort=rec.get("effort", ""))
        return 0, after
    return 2, (f"🛑 session-launch-check: 宛先 {local_id} ({hit.get('title', '')[:40]}) は app の記録で " + " / ".join(diffs)
               + "。 まだ頼んだ model・effort になっていない。\n"
               f"  set_session_model / set_session_effort を出し (model は worker の turn が終わってから。 effort はいつでも = 次の turn から効く)、 python3 ~/Claude/claude-config/"
               f"scripts/session-model.py {local_id} で記録が合ったのを読んでから送る。 本人がこの model でよいと言った"
               f"なら message に {OK_TOKEN} を入れて送る。 規約 = {RULE}")


AGENT_OK = "[subagent-ok"


def pre_agent(inp: dict) -> tuple[int, str]:
    """BOARD_FIRST machines, desktop sessions: an Agent tool call that is a board worker (its prompt names a role and a
    request) or runs on the top tier (Fable = the owner's physics workers) is stopped once. A subagent is not listed in
    the app, so the owner cannot see or talk to it (measured twice: "throw it to an agent" became a subagent).
    `[subagent-ok: <reason>]` in the description or prompt passes work the owner does not watch."""
    if not board_first_on() or os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "claude-desktop":
        return 0, ""
    ti = inp.get("tool_input") or {}
    text = (ti.get("description") or "") + " " + (ti.get("prompt") or "")
    if AGENT_OK in text:
        return 0, ""
    why = []
    rec = board_launch_record(text)
    if (rec or {}).get("surface") == "agent":   # the request itself asked for a subagent (--surface agent)
        return 0, ""
    if REQUEST_ID.search(text) and "role-" in text:
        why.append("prompt が掲示板の request の worker (role と request id)")
    if tier(str(ti.get("model") or "")) == "fable":
        why.append(f"model = {ti.get('model')} (Fable の仕事 = 本人に見せる worker)")
    if not why:
        return 0, ""
    return 2, ("🛑 session-launch-check: Agent tool の subagent は app の一覧に出ない = 本人が見ることも話しかけることもできない。 "
               + " / ".join(why) + "。\n"
               "  本人に見せる worker は、 掲示板の request (desktop の session からは既定で desktop) → 出力の引数で start_session。"
               " 既に request を出したなら、 その出力の start_session の引数で起こす。\n"
               f"  結果をそのまま使う手元の小さな調べもの・照合・検算なら description か prompt に {AGENT_OK}: 理由] を書いて出し直す"
               " (方針・実装・RCA・規則の追記は subagent にせず一覧に出る worker = conventions/multi-session-coordination.md#self-closing-delegate)"
               " (掲示板で受けるなら request は --surface agent)。 規約 = " + RULE)


# ---- Workflow (hooks/workflow-launch-check.sh = every PreToolUse, `--workflow-gate`): the agents' model, and the stop
# time of a burst that spends the rest of a weekly limit before its reset ----

WORKFLOW_RULE = "claude-config/conventions/multi-session-coordination.md#workflow-agent-model"
AGENT_CALL = re.compile(r"(?<![\w$.])agent\s*\(")
MODEL_OPT = re.compile(r"\bmodel\s*:|[{,]\s*model\s*[,}]")
STOP_AT = re.compile(r"\[stop-at:\s*([^\]]+)\]")
NAMES_RESET = re.compile(r"リセット|\breset\b", re.I)
STOP_AT_GRACE = 6 * 3600         # the state is dropped this long after the stop time
STOP_AT_PASS = ("StructuredOutput", "SubagentHandback")   # a stopped agent still has to hand back its result
# (measured: with only StructuredOutput passed, a stopped plain Agent's SubagentHandback was refused 3 times and the
#  parent got "ended without delivering a report")


def workflow_source(ti: dict, cwd: str) -> str:
    """The script a Workflow call runs: inline `script`, the `scriptPath` file, or a saved workflow by `name`."""
    if isinstance(ti.get("script"), str) and ti["script"].strip():
        return ti["script"]
    paths = []
    if ti.get("scriptPath"):
        p = os.path.expanduser(str(ti["scriptPath"]))
        paths.append(p if os.path.isabs(p) else os.path.join(cwd or ".", p))
    elif ti.get("name"):
        for d in (os.path.join(cwd or ".", ".claude", "workflows"), os.path.expanduser("~/.claude/workflows")):
            paths += [os.path.join(d, str(ti["name"]) + ext) for ext in (".js", ".mjs")]
    for p in paths:
        try:
            with open(p, encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            continue
    return ""


def code_mask(src: str) -> str:
    """The script with comments and the text of string literals blanked (newlines kept), so that a parenthesis or the
    word `model:` inside an agent's prompt is not read as code. Template literals keep their `${…}` code."""
    out, n, i = list(src), len(src), 0
    stack: list[list] = []   # ["tpl"] inside a template literal's text, ["expr", depth] inside its ${…}

    def blank(a: int, b: int) -> None:
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = src[i]
        if stack and stack[-1][0] == "tpl":
            if c == "\\":
                blank(i, i + 2); i += 2; continue
            if c == "`":
                stack.pop(); i += 1; continue
            if src.startswith("${", i):
                stack.append(["expr", 0]); i += 2; continue
            blank(i, i + 1); i += 1; continue
        if src.startswith("//", i):
            j = src.find("\n", i); j = n if j < 0 else j
            blank(i, j); i = j; continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2); j = n if j < 0 else j + 2
            blank(i, j); i = j; continue
        if c in "'\"":
            j = i + 1
            while j < n and src[j] not in (c, "\n"):
                j += 2 if src[j] == "\\" else 1
            blank(i + 1, j); i = j + 1; continue
        if c == "`":
            stack.append(["tpl"])
        elif stack and c == "{":
            stack[-1][1] += 1
        elif stack and c == "}":
            if stack[-1][1] == 0:
                stack.pop()
            else:
                stack[-1][1] -= 1
        i += 1
    return "".join(out)


def agent_calls(src: str) -> list[str]:
    """The argument text of each agent(…) call (strings blanked). Helpers that wrap agent() are read where they call it."""
    m, calls = code_mask(src), []
    for hit in AGENT_CALL.finditer(m):
        depth, j = 0, hit.end() - 1
        while j < len(m):
            if m[j] == "(":
                depth += 1
            elif m[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        calls.append(m[hit.end():j])
    return calls


def parse_when(text: str) -> float | None:
    """Epoch seconds of an ISO-8601 time (`2026-01-02T18:00+09:00`, `…Z`); a time without an offset is local time."""
    from datetime import datetime
    t = text.strip().replace(" ", "T", 1)
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(t)
    except ValueError:
        return None
    return (dt if dt.tzinfo else dt.astimezone()).timestamp()


def _stop_at_path(sid: str) -> str:
    return os.path.join(state_dir(), re.sub(r"[^A-Za-z0-9_.-]", "_", sid or "unknown") + ".stop-at.json")


def load_stop_at(sid: str) -> dict | None:
    try:
        with open(_stop_at_path(sid), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) and isinstance(d.get("stop_at"), (int, float)) else None
    except (OSError, ValueError):
        return None


def save_stop_at(sid: str, d: dict) -> None:
    os.makedirs(state_dir(), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=state_dir(), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False)
    os.replace(tmp, _stop_at_path(sid))


def clear_stop_at(sid: str) -> bool:
    try:
        os.remove(_stop_at_path(sid))
        return True
    except OSError:
        return False


def pre_workflow(inp: dict) -> tuple[int, str]:
    """PREMIUM_GATE machines, main thread. (1) A Fable session's Workflow: every agent() names its model (an agent
    without one inherits the session's model; measured: a fan-out of checks a lower tier does ran wholly on the top
    tier). (2) The owner's last prompts name the reset: the script carries `[stop-at: <time>]`, recorded so that
    stop_at_check stops the agents at that time (measured: a burst meant to spend the rest of a weekly limit just
    before its reset kept running past it and spent most of its tokens from the next week's limit)."""
    if not premium_gate_on() or inp.get("agent_id"):
        return 0, ""
    ti = inp.get("tool_input") or {}
    src = workflow_source(ti, inp.get("cwd") or "")
    if not src:
        return 0, ""
    transcript = inp.get("transcript_path") or ""
    msgs = []
    session_model = ((sm.last_model(transcript) if sm is not None and transcript else None) or {}).get("model") or ""
    if tier(session_model) == "fable":
        calls = agent_calls(src)
        missing = sum(1 for a in calls if not MODEL_OPT.search(a))
        if missing:
            msgs.append(f"  - この session は {session_model}。 agent() {len(calls)} 件のうち {missing} 件が model を書いていない ="
                        " 親の model を継いで Fable で動く。 agent ごとに opts の model を書く (読む・照合する・検品する・直す agent は"
                        " claude-opus-5-5 など一段下、 Fable は agent 自身が導出し判断するものだけ)。 1 本の agent は 10 体未満"
                        " (越える形は起動の前に scripts/workflow-estimate.py で見積もって script に書く = #workflow-fan-out)。")
    stop = None
    if any(NAMES_RESET.search(t) for t in owner_prompts(transcript)):
        m = STOP_AT.search(src + " " + str(ti.get("description") or ""))
        stop = parse_when(m.group(1)) if m else None
        if stop is None:
            msgs.append("  - 本人の直近の発言が週の切替 (リセット) に触れている = 切替の前に残りを使い切る workflow なら、 切替時刻で止める。"
                        " script に `// [stop-at: 2026-01-02T18:00+09:00]` の形で切替時刻を書く (時刻は desktop なら get_usage の"
                        " resetsAt、 CLI なら /usage。 使い切りでないなら、 その workflow が終わってよい時刻)。 その時刻を過ぎると、"
                        " この session の agent の tool 呼び出しをこの検査が止める。")
        elif stop <= time.time():
            msgs.append(f"  - [stop-at: {m.group(1).strip()}] はもう過ぎている = 使い切りの時刻は終わった。 起こすなら本人に聞く。")
    if msgs:
        return 2, ("🛑 workflow-launch-check: この Workflow はまだ起こさない。\n" + "\n".join(msgs) + f"\n  規約 = {WORKFLOW_RULE}")
    if stop is not None:
        save_stop_at(inp.get("session_id") or "", {"stop_at": stop, "iso": m.group(1).strip(), "notified": False,
                                                   "set": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    return 0, ""


def stop_at_check(inp: dict) -> tuple[int, str]:
    """After a recorded stop time: a subagent's tool call is refused (it returns what it has); the main thread is told
    once to stop the workflows and ask the owner. The record is dropped STOP_AT_GRACE after the stop time."""
    sid = inp.get("session_id") or ""
    st = load_stop_at(sid)
    now = time.time()
    if not st or now < st["stop_at"]:
        return 0, ""
    if now > st["stop_at"] + STOP_AT_GRACE:
        clear_stop_at(sid)
        return 0, ""
    if inp.get("agent_id"):
        if (inp.get("tool_name") or "").startswith(STOP_AT_PASS):
            return 0, ""
        return 2, (f"🛑 workflow-launch-check: 週の切替時刻 {st.get('iso')} を過ぎた。 この workflow は切替の前に残りの枠を使い切るために"
                   " 起こされたので、 ここで止める。 これ以上 tool を呼ばず、 ここまでに分かったことだけを返して終える。")
    if st.get("notified"):
        return 0, ""
    st["notified"] = True
    save_stop_at(sid, st)
    return 0, (f"[workflow-launch-check] 週の切替時刻 {st.get('iso')} を過ぎた。 この session の agent の tool 呼び出しは止めている。"
               " 走っている workflow を TaskStop で止め、 済んだ結果を本人に報告し、 続けるかは本人に聞く (上限が解けた後に自動で届く"
               "「続けて」 は本人の指示ではない)。 止めを外す = python3 ~/Claude/claude-config/scripts/session-launch-check.py"
               f" --clear-stop-at。 規約 = {WORKFLOW_RULE}")


def run_workflow_gate(inp: dict) -> int:
    if inp.get("hook_event_name") != "PreToolUse":
        return 0
    rc, txt = pre_workflow(inp) if inp.get("tool_name") == "Workflow" else stop_at_check(inp)
    if rc == 2:
        sys.stderr.write(txt + "\n")
        return 2
    if txt:
        emit_context("PreToolUse", txt)
    return 0


def route(inp: dict) -> str:
    ev, tool = inp.get("hook_event_name") or "", inp.get("tool_name") or ""
    if tool.endswith("__start_session"):
        return "pre-start" if ev == "PreToolUse" else ("post-start" if ev == "PostToolUse" else "")
    if tool.endswith("__set_session_model") or tool.endswith("__set_session_effort"):
        return "post-set" if ev == "PostToolUse" else ("pre-set" if ev == "PreToolUse" else "")
    if ev == "PreToolUse" and tool == "SendMessage":
        return "pre-send"
    if ev == "PreToolUse" and tool in ("Agent", "Task"):
        return "pre-agent"
    return ""


def emit_context(ev: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": ev, "additionalContext": text}}, ensure_ascii=False))


def run(inp: dict) -> int:
    mode = route(inp)
    if mode == "pre-start":
        rc, txt = pre_start(inp)
    elif mode == "pre-send":
        rc, txt = pre_send(inp)
    elif mode == "pre-agent":
        rc, txt = pre_agent(inp)
    elif mode == "pre-set":
        rc, txt = pre_set(inp)
    elif mode == "post-start":
        rc, txt = 0, post_start(inp)
    elif mode == "post-set":
        rc, txt = 0, post_set(inp)
    else:
        return 0
    if rc == 2:
        sys.stderr.write(txt + "\n")
        return 2
    if txt:
        emit_context(inp.get("hook_event_name") or "PostToolUse", txt)
    return 0


def main(workflow_gate: bool = False) -> int:
    if os.environ.get("SESSION_LAUNCH_CHECK_DISABLE") == "1":
        return 0
    try:
        inp = json.loads(sys.stdin.read() or "{}")
    except (ValueError, OSError):
        return 0
    try:
        return run_workflow_gate(inp) if workflow_gate else run(inp)
    except Exception:
        return 0  # fail-open


def selftest() -> int:
    import io
    import contextlib

    fails = []

    def check(label: str, ok: bool) -> None:
        print(("ok: " if ok else "NG: ") + label)
        if not ok:
            fails.append(label)

    with tempfile.TemporaryDirectory() as td:
        os.environ.update(SESSION_LAUNCH_STATE_DIR=os.path.join(td, "state"), CLAUDE_DESKTOP_SESSIONS_DIR=os.path.join(td, "app"),
                          SESSION_LAUNCH_WAIT="0", SESSION_LAUNCH_BOARD_FIRST_MARKER=os.path.join(td, "no-marker"),
                          # the machine's own markers must not reach the cases (measured: with the premium-gate
                          # marker on the machine, a pre-start case that expects a pass was blocked)
                          SESSION_LAUNCH_PREMIUM_GATE_MARKER=os.path.join(td, "no-premium-marker"),
                          # and the machine's own not-worker signatures must not pass a case that expects a block
                          SESSION_LAUNCH_NOT_WORKER_FILE=os.path.join(td, "no-not-worker"),
                          # and the machine's own off marker of the touch gate must not pass a case that expects a block
                          SESSION_TOUCH_GATE_OFF_MARKER=os.path.join(td, "no-touch-off"))
        os.environ.pop("SESSION_LAUNCH_BOARD_FIRST", None)
        os.environ.pop("SESSION_TOUCH_GATE", None)
        os.environ.pop("SESSION_LAUNCH_PREMIUM_GATE", None)
        app = os.path.join(td, "app", "acct", "env")
        os.makedirs(app)
        lid = "local_aaaaaaaa-0000-4000-8000-000000000001"
        board = os.path.join(td, "board")
        os.makedirs(os.path.join(board, ".local", "outbox"))
        rid = "20260101T000000Z-claude-0000a1"

        def app_rec(model: str, effort: str) -> None:
            with open(os.path.join(app, lid + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"sessionId": lid, "cliSessionId": "bbbbbbbb-0000-4000-8000-000000000002", "model": model,
                           "effort": effort, "title": "worker A"}, fh)

        handoff = (f"You are the board worker for role `role-x-w`, request `{rid}`, spec `plans/s.md`; execute it yourself."
                   f" This window must run on claude-fable-5-1 at high effort.\n1. `python3 /e/board.py inbox --root {board}"
                   " --agent claude --session role-x-w --sync`")

        def call(ev: str, tool: str, ti: dict, resp=None, sid: str = "launcher-1") -> tuple[int, str, str]:
            inp = {"hook_event_name": ev, "tool_name": tool, "tool_input": ti, "session_id": sid}
            if resp is not None:
                inp["tool_response"] = resp
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = run(inp)
            return rc, out.getvalue(), err.getvalue()

        started = [{"type": "text", "text": f'Started session "worker A" (session_id: {lid}, name: worker-a). It runs on its own'}]
        st = {"initiation": "user_asked", "title": "worker A · Fable high", "prompt": handoff, "model": "claude-fable-5-1",
              "effort": "high"}

        models = os.path.join(td, "models.json")
        with open(models, "w", encoding="utf-8") as fh:
            json.dump({"additionalModelCostsCache": {"claude-fable-5-1": {}, "claude-fable-5-3": {}, "claude-opus-5-5": {}}}, fh)
        keep_list = os.environ.get("CLAUDE_MODEL_LIST_FILES")
        os.environ["CLAUDE_MODEL_LIST_FILES"] = models
        on_opus = {"model": "claude-opus-5-5", "effort": "xhigh"}
        check("fix: a tier word is given as the newest version (the app refuses the bare word)",
              "model=claude-fable-5-3)" in fix_steps(lid, "fable", "xhigh", on_opus))
        check("fix: a versioned id stays as asked", "model=claude-fable-5-1)" in fix_steps(lid, "claude-fable-5-1", "xhigh", on_opus))
        os.environ["CLAUDE_MODEL_LIST_FILES"] = ""
        check("fix: no list to read → the word as asked", "model=fable)" in fix_steps(lid, "fable", "xhigh", on_opus))
        os.environ.pop("CLAUDE_MODEL_LIST_FILES", None) if keep_list is None else os.environ.update(CLAUDE_MODEL_LIST_FILES=keep_list)

        check("requested() reads the hand-off line", requested(st) == ("claude-fable-5-1", "high"))
        check("requested() falls back to arguments", requested({"prompt": "x", "model": "claude-opus-5-5"}) == ("claude-opus-5-5", ""))

        app_rec("claude-opus-5-5", "xhigh")  # the measured cap: Opus caller, Fable asked
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", st, started)
        check("post-start: capped model and effort → advice with both setters",
              rc == 0 and "set_session_model" in out and "set_session_effort" in out and "claude-opus-5-5" in out)
        check("ledger records the mismatch", load("launcher-1")[0]["state"] == "mismatch")
        check("post-start: a model mismatch → the watch first, the model setter after the first turn",
              "model を直すのは worker の最初の turn が終わってから" in out and WATCH_FLAG in out and "set_session_model" in out
              and out.index(WATCH_FLAG) < out.index("set_session_model"))
        # effort only (an xhigh caller asking max = the measured case): the setter first, before the worker's first turn
        lid_e = "local_aaaaaaaa-0000-4000-8000-0000000000e1"
        with open(os.path.join(app, lid_e + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"sessionId": lid_e, "cliSessionId": "bbbbbbbb-0000-4000-8000-0000000000e2", "model": "claude-opus-5-5",
                       "effort": "xhigh", "title": "worker E"}, fh)
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session",
                          {"initiation": "user_asked", "title": "worker E · opus max", "model": "opus", "effort": "max",
                           "prompt": "This window must run on opus at max effort."},
                          [{"type": "text", "text": f'Started session "worker E" (session_id: {lid_e}, name: worker-e). It runs on its own'}],
                          sid="launcher-e")
        check("post-start: effort only → the effort setter first (no model setter), then the watch",
              rc == 0 and f"まず set_session_effort(session_id={lid_e}, effort=max)" in out and "set_session_model" not in out
              and WATCH_FLAG in out and out.index("set_session_effort") < out.index(WATCH_FLAG) and "go は要らない" in out)

        rc, _, err = call("PreToolUse", "SendMessage", {"to": lid, "message": "go — claim して進めて"})
        check("pre-send: go to a still-mismatched worker → blocked", rc == 2 and "model-ok" in err)

        rc, _, _ = call("PreToolUse", "SendMessage", {"to": "local_other", "message": "hi"})
        check("pre-send: an unrelated session → pass", rc == 0)

        rc, _, _ = call("PostToolUse", "mcp__ccd_session_mgmt__set_session_model", {"session_id": lid, "model": "claude-fable-5-1"}, "ok")
        app_rec("claude-fable-5-1", "high")
        rc, _, _ = call("PreToolUse", "SendMessage", {"to": lid, "message": "go"})
        check("pre-send: record now matches → pass and ledger ok", rc == 0 and load("launcher-1")[0]["state"] == "ok")

        app_rec("claude-opus-5-5", "xhigh")
        upsert("launcher-1", lid, state="mismatch")
        rc, _, _ = call("PreToolUse", "SendMessage", {"to": lid, "message": "proceed on opus [model-ok] (本人が Opus を選んだ)"})
        check("pre-send: [model-ok] lets the user's own choice through", rc == 0 and load("launcher-1")[0]["state"] == "ok")

        app_rec("claude-fable-5-1", "high")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", st, started, sid="launcher-2")
        check("post-start: started as asked → silent", rc == 0 and out == "" and load("launcher-2")[0]["state"] == "ok")

        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", {"initiation": "own_initiative", "title": "t", "prompt": "p"},
                          "Noted (position 1, task_id: task_000000aa).")
        check("post-start: a proposal card (no session yet) → silent", rc == 0 and out == "")

        rc, _, _ = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "t", "prompt": "do x"})
        check("pre-start: board-first off by default → pass", rc == 0)
        os.environ["SESSION_LAUNCH_BOARD_FIRST"] = "1"
        rc, _, err = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "t", "prompt": "do x"})
        check("pre-start: board-first on, no request id → blocked", rc == 2 and "掲示板" in err)
        rc, _, _ = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "t [no-board] 一回限り", "prompt": "do x"})
        check("pre-start: [no-board] → pass", rc == 0)
        rc, _, _ = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "own_initiative", "title": "t", "prompt": "do x"})
        check("pre-start: a proposal card is not a start → pass", rc == 0)
        # the user's not-worker signatures: a coordinator's hand-off (its first line registers it) is not a board worker
        nw = os.path.join(td, "not-worker.txt")
        with open(nw, "w", encoding="utf-8") as fh:
            fh.write("# coordinators\nre:coordinator\\.py['\"]?\\s+register\\b\nplain-coordinator-line\nre:([unclosed\n\n")
        os.environ["SESSION_LAUNCH_NOT_WORKER_FILE"] = nw
        coord = "You coordinate chores. First run `python3 ~/x/coordinator.py register` and follow its output."
        rc, _, _ = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "coordinator", "prompt": coord})
        check("pre-start: board-first on, a hand-off with a not-worker signature (re:) → pass", rc == 0)
        rc, _, _ = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "c", "prompt": "x plain-coordinator-line y"})
        check("pre-start: a literal not-worker signature → pass", rc == 0)
        rc, _, err = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "t", "prompt": "do x"})
        check("pre-start: signatures present, a hand-off without one → still blocked", rc == 2 and "掲示板" in err)
        rc, _, err = call("PreToolUse", "mcp__ccd_session__start_session",
                          {"initiation": "user_asked", "title": "t", "prompt": handoff.replace(rid, "20260101T000000Z-claude-0000b2") + "\n" + coord})
        check("pre-start: a signature does not pass a hand-off that names a board request with no launch record",
              rc == 2 and "起動の記録が無い" in err)
        os.environ["SESSION_LAUNCH_NOT_WORKER_FILE"] = os.path.join(td, "no-such-not-worker.txt")
        rc, _, err = call("PreToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "coordinator", "prompt": coord})
        check("pre-start: no signature file → a coordinator's hand-off is blocked as before", rc == 2 and "掲示板" in err)
        os.environ.pop("SESSION_LAUNCH_BOARD_FIRST")

        with open(os.path.join(board, ".local", "outbox", rid + ".launch.json"), "w", encoding="utf-8") as fh:
            json.dump({"model": "claude-fable-5-1", "effort": "high", "surface": "desktop"}, fh)
        rc, _, err = call("PreToolUse", "mcp__ccd_session__start_session", dict(st, model="claude-opus-5-5"))
        check("pre-start: arguments differ from the board's launch record → blocked", rc == 2 and "掲示板の request" in err)
        rc, _, _ = call("PreToolUse", "mcp__ccd_session__start_session", st)
        check("pre-start: arguments equal the record → pass", rc == 0)
        app_rec("claude-fable-5-1", "high")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", st, started, sid="launcher-2n")
        check("post-start: the record does not ask detach (the board's default) → no detach_session note",
              rc == 0 and "detach_session" not in out)

        with open(os.path.join(board, ".local", "outbox", rid + ".launch.json"), "w", encoding="utf-8") as fh:
            json.dump({"model": "claude-fable-5-1", "effort": "high", "surface": "desktop", "detach": True}, fh)
        app_rec("claude-fable-5-1", "high")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", st, started, sid="launcher-3")
        check("post-start: right model and the record asks detach → detach_session note", rc == 0 and "detach_session" in out)
        check("post-start: the detach note sends the child's questions of judgment to the requester, not to the person's window",
              "判断の問いは子が掲示板の note か SendMessage で依頼元に出す" in out and "worker の窓で答える" not in out)
        app_rec("claude-opus-5-5", "xhigh")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", st, started, sid="launcher-4")
        check("post-start: capped and detach → the fix ends with detach after go", "detach_session" in out and "set_session_model" in out)
        app_rec("claude-fable-5-1", "high")
        rc, out, _ = call("PreToolUse", "SendMessage", {"to": lid, "message": "go"}, sid="launcher-4")
        check("pre-send: go passes once fixed → detach_session note", rc == 0 and "detach_session" in out)

        # ---- the watch on a worker's first turn: a launcher whose other children run is not woken by the worker's
        # stop, so the start and the setters hand it a background watch (measured: the go waited for the owner)
        saved_sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
        psf = os.path.join(td, "ps.txt")
        open(psf, "w").close()
        os.environ["SESSION_LAUNCH_PS_FILE"] = psf
        app_rec("claude-opus-5-5", "xhigh")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", st, started, sid="launcher-w")
        check("post-start: capped → the background watch line comes first",
              rc == 0 and f"{WATCH_FLAG} {lid} --model claude-fable-5-1 --effort high" in out and "run_in_background" in out
              and "set_session_model" in out and out.index(WATCH_FLAG) < out.index("set_session_model"))
        rc, out, _ = call("PostToolUse", "mcp__ccd_session_mgmt__set_session_model", {"session_id": lid, "model": "claude-fable-5-1"},
                          "ok", sid="launcher-w")
        check("post-set: a worker that waits for go and no watch → the watch line", rc == 0 and WATCH_FLAG in out)
        rc, out, _ = call("PostToolUse", "mcp__ccd_session_mgmt__set_session_effort", {"session_id": lid, "effort": "high"},
                          "ok", sid="launcher-w")
        check("post-set: the effort setter right after the model setter → said once", rc == 0 and out == "")
        upsert("launcher-w", lid, set_told=0)
        with open(psf, "w", encoding="utf-8") as fh:
            fh.write(f"python3 /x/session-launch-check.py {WATCH_FLAG} {lid} --model claude-fable-5-1\n")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session_mgmt__set_session_effort", {"session_id": lid, "effort": "high"},
                          "ok", sid="launcher-w")
        check("post-set: the watch is already running → silent (it reads the new record when it ends)", rc == 0 and out == "")
        open(psf, "w").close()
        app_rec("claude-fable-5-1", "high")
        call("PostToolUse", "mcp__ccd_session__start_session", st, started, sid="launcher-ok")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session_mgmt__set_session_effort", {"session_id": lid, "effort": "high"},
                          "ok", sid="launcher-ok")
        check("post-set: a worker started as asked → silent", rc == 0 and out == "")

        sess, projects = os.path.join(td, "sessions"), os.path.join(td, "projects")
        os.makedirs(sess)
        os.makedirs(os.path.join(projects, "-w"))
        os.environ.update(CLAUDE_SESSIONS_DIR=sess, CLAUDE_PROJECTS_DIR=projects, SESSION_LAUNCH_WATCH_GRACE="0")
        cli = "bbbbbbbb-0000-4000-8000-000000000002"

        def registry(status: str) -> None:
            with open(os.path.join(sess, "1.json"), "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "sessionId": cli, "hostSessionId": lid, "cwd": "/w", "status": status}, fh)

        def transcript(*entries: dict) -> None:
            with open(os.path.join(projects, "-w", cli + ".jsonl"), "w", encoding="utf-8") as fh:
                for e in entries:
                    fh.write(json.dumps(e, ensure_ascii=False) + "\n")

        said = {"type": "assistant", "timestamp": "2026-01-02T00:00:50.123Z",
                "message": {"content": [{"type": "text", "text": "effort が頼んだ値と違うので止まります。 go を待ちます"}]}}
        turn_end = {"type": "system", "subtype": "stop_hook_summary", "timestamp": "2026-01-02T00:01:00Z"}
        claim = {"type": "assistant", "timestamp": "2026-01-02T00:00:40Z", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": f"python3 /e/board.py claim --root {board} --request {rid}"}}]}}

        def watch(*extra: str, sid: str = "launcher-w", since: str = "2026-01-02T00:00:00Z") -> tuple[int, str]:
            os.environ["CLAUDE_CODE_SESSION_ID"] = sid
            buf = io.StringIO()
            limit = [] if "--max-minutes" in extra else ["--max-minutes", "0.01"]  # a broken case ends, not hangs
            with contextlib.redirect_stdout(buf):
                rc = wait_first_turn([lid, "--since", since, "--interval", "0.01", *limit, *extra])
            return rc, buf.getvalue()

        registry("idle")
        transcript(said, turn_end)
        app_rec("claude-fable-5-1", "high")
        rc, out = watch("--model", "claude-fable-5-1", "--effort", "high")
        check("watch: the first turn ended and the record matches → send go (with the worker's last line)",
              rc == 0 and "go を送る" in out and "go を待ちます" in out)
        app_rec("claude-opus-5-5", "xhigh")
        rc, out = watch("--model", "claude-fable-5-1", "--effort", "high")
        check("watch: the record still differs → the setters, then the same watch again, no go yet",
              rc == 0 and "set_session_model" in out and WATCH_FLAG in out and "go はまだ送らない" in out)
        app_rec("claude-fable-5-1", "high")
        upsert("launcher-w", lid, want_model="claude-fable-5-1", want_effort="high")
        rc, out = watch()
        check("watch: the asked values come from the launcher's ledger when not given", rc == 0 and "go を送る" in out)
        registry("busy")
        transcript(claim)
        rc, out = watch()
        check("watch: the worker claimed (went to work without go) → no go needed, ledger ok, the record's detach asked",
              rc == 0 and "go は要らない" in out and load("launcher-w")[-1]["state"] == "ok" and "detach_session" in out)
        transcript(said)
        rc, out = watch("--max-minutes", "0.0005")
        check("watch: still busy → time-out (exit 3) with the same watch to run again", rc == 3 and WATCH_FLAG in out)
        registry("idle")
        transcript(said, turn_end)
        rc, out = watch("--max-minutes", "0.0005", since="2026-01-02T00:05:00Z")
        check("watch: a turn end before the launch does not count", rc == 3)
        # the measured start: the app record carries a turn edge later than its creation before the first prompt arrives,
        # and the worker has written nothing yet (the watch read 'ended' 35 s before the first prompt)
        with open(os.path.join(app, lid + ".json"), encoding="utf-8") as fh:
            recd = json.load(fh)
        recd.update(createdAt=parse_when("2026-01-02T00:05:00Z") * 1000, lastTurnEdgeAt=parse_when("2026-01-02T00:05:30Z") * 1000)
        with open(os.path.join(app, lid + ".json"), "w", encoding="utf-8") as fh:
            json.dump(recd, fh)
        registry("idle")
        transcript()
        rc, out = watch("--max-minutes", "0.0005", since="")
        check("watch: just created, idle in the live list, edge after creation, nothing written → not ended",
              rc == 3 and "まだ始まっていない" in out)
        os.remove(os.path.join(sess, "1.json"))
        rc, out = watch("--max-minutes", "0.0005", since="")
        check("watch: the same, not in the live list yet → not ended", rc == 3 and "まだ始まっていない" in out)
        os.environ["SESSION_LAUNCH_WATCH_GRACE"] = "60"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wait_first_turn(["local_eeeeeeee-0000-4000-8000-00000000000e", "--interval", "0.01", "--max-minutes", "0.0005"])
        check("watch: in neither the app records nor the live list, within the grace → keeps waiting",
              rc == 3 and "一覧にまだ出ていない" in buf.getvalue())
        os.environ["SESSION_LAUNCH_WATCH_GRACE"] = "0"
        os.environ["CLAUDE_CODE_SESSION_ID"] = "launcher-w"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wait_first_turn(["local_ffffffff-0000-4000-8000-00000000000f", "--interval", "0.01", "--max-minutes", "0.001"])
        check("watch: a session that is nowhere → exit 2", rc == 2 and "起きていない" in buf.getvalue())

        # ---- Stop: the launcher ends its turn with neither a watch nor a go for such a worker
        obs = os.path.join(td, "state", "stop-observe.jsonl")
        upsert("launcher-s", lid, state="mismatch", want_model="claude-fable-5-1", want_effort="high", title="worker A")
        check("hook-stop observe: records the worker, says nothing",
              hook_stop({"session_id": "launcher-s"}, "observe") == "" and os.path.exists(obs) and lid in open(obs, encoding="utf-8").read())
        upsert("launcher-s2", lid, state="pending", want_model="claude-opus-5-5", want_effort="max", title="worker B")
        out = hook_stop({"session_id": "launcher-s2"}, "block")
        check("hook-stop block: a decision with the watch line", '"decision": "block"' in out and WATCH_FLAG in out)
        check("hook-stop: the same worker and asked values → once", hook_stop({"session_id": "launcher-s2"}, "block") == "")
        upsert("launcher-s3", lid, state="mismatch", want_model="claude-fable-5-1", want_effort="high")
        with open(psf, "w", encoding="utf-8") as fh:
            fh.write(f"python3 /x/session-launch-check.py {WATCH_FLAG} {lid}\n")
        check("hook-stop: a watch is running → silent", hook_stop({"session_id": "launcher-s3"}, "block") == "")
        open(psf, "w").close()
        upsert("launcher-s4", lid, state="ok", want_model="claude-fable-5-1")
        check("hook-stop: the go went through (ledger ok) → silent / off → silent",
              hook_stop({"session_id": "launcher-s4"}, "block") == "" and hook_stop({"session_id": "launcher-s3"}, "off") == "")

        # ---- Stop in the worker window: stopped at step 0 without a line to the session that started it
        wcli, wlid, dad = "cccccccc-0000-4000-8000-000000000003", "local_cccccccc-0000-4000-8000-00000000000c", "local_dad"

        def wrec(effort: str, parent: str = dad) -> None:
            with open(os.path.join(app, wlid + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"sessionId": wlid, "cliSessionId": wcli, "model": "claude-opus-5-5", "effort": effort,
                           "title": "card worker", "spawnedFrom": {"sessionId": parent, "taskId": "task_000000cc"} if parent else None}, fh)

        wtr = os.path.join(td, "worker.jsonl")

        def wtrans(*tools: dict, hand: str = "This window must run on opus at max effort.") -> None:
            with open(wtr, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "user", "message": {"role": "user", "content": "You are the board worker. " + hand},
                                     "timestamp": "2026-01-01T00:00:00Z"}) + "\n")
                for t in tools:
                    fh.write(json.dumps({"type": "assistant", "timestamp": "2026-01-01T00:00:05Z",
                                         "message": {"role": "assistant", "content": [{"type": "tool_use", **t}]}}) + "\n")

        def wstop(mode: str = "block", sid_: str = wcli) -> str:
            return hook_stop_worker({"session_id": sid_, "transcript_path": wtr}, mode)

        wrec("xhigh")
        wtrans({"name": "Bash", "input": {"command": "python3 x/session-model.py self"}})
        out = wstop()
        check("worker stop: record differs, nothing sent to the starter → block with the SendMessage line to it",
              '"decision": "block"' in out and f"SendMessage(to={dad}" in out and "effort xhigh" in out)
        check("worker stop: once per window and asked values", wstop() == "")
        save(wcli, [])
        wtrans({"name": "SendMessage", "input": {"to": dad, "message": "go 待ち"}})
        check("worker stop: the line was sent to the starter → silent", wstop() == "")
        wtrans({"name": "Bash", "input": {"command": "python3 /e/board.py claim --root r --request x"}})
        check("worker stop: the worker claimed (went to work) → silent", wstop() == "")
        wtrans()
        wrec("max")
        check("worker stop: the record matches the hand-off → silent", wstop() == "")
        wrec("xhigh", parent="")
        check("worker stop: no starter on the app's record → silent", wstop() == "")
        wrec("xhigh")
        wtrans(hand="This window can run on anything.")
        check("worker stop: no hand-off line → silent", wstop() == "")
        wtrans()
        check("worker stop: off → silent", wstop("off") == "")
        check("worker stop: observe records, says nothing",
              wstop("observe") == "" and '"side": "worker"' in open(obs, encoding="utf-8").read())
        check("combine_stop: block reasons joined / nothing → nothing",
              combine_stop('{"decision": "block", "reason": "a"}', "", '{"decision": "block", "reason": "b"}').count("a\\n\\nb") == 1
              and combine_stop("", "") == "")

        # ---- a card: the asked values go to the ledger; a card above the launcher says what wakes it
        lcli = "dddddddd-0000-4000-8000-000000000004"
        with open(os.path.join(app, "local_dddddddd-0000-4000-8000-00000000000d.json"), "w", encoding="utf-8") as fh:
            json.dump({"sessionId": "local_dddddddd-0000-4000-8000-00000000000d", "cliSessionId": lcli,
                       "model": "claude-opus-5-5", "effort": "xhigh", "title": "launcher"}, fh)
        card = {"initiation": "own_initiative", "title": "[model: opus max] R", "prompt": "This window must run on opus at max effort."}
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", card,
                          'Proposed "[model: opus max] R" (task_id: task_000000cc).', sid=lcli)
        check("post-start card above the launcher: says the click is no tool call and the worker's line wakes it",
              rc == 0 and "card" in out and "SendMessage" in out and "max" in out)
        ent = next((e for e in load(lcli) if e.get("local_id") == "proposal:task_000000cc"), {})
        check("post-start card: the asked model and effort are in the ledger", ent.get("want_effort") == "max" and ent.get("want_model") == "opus")
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", {**card, "title": "[model: opus xhigh] S",
                          "prompt": "This window must run on opus at xhigh effort."}, 'Proposed "S" (task_id: task_000000dd).', sid=lcli)
        check("post-start card at the launcher's own values → silent", rc == 0 and out == "")
        with open(os.path.join(app, wlid + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"sessionId": wlid, "cliSessionId": wcli, "model": "claude-opus-5-5", "effort": "xhigh", "title": "R"}, fh)
        rc, out, _ = call("PostToolUse", "mcp__ccd_session__start_session", {"proposal_id": "task_000000cc"},
                          f'Started session "R" (session_id: {wlid}, name: r).', sid=lcli)
        check("post-start by proposal_id: the card's asked values are used → the mismatch and the watch line",
              rc == 0 and "effort = xhigh" in out and WATCH_FLAG in out)
        check("post-start by proposal_id: the card's entry is marked started",
              next((e for e in load(lcli) if e.get("local_id") == "proposal:task_000000cc"), {}).get("state") == "started")
        for k in ("SESSION_LAUNCH_PS_FILE", "CLAUDE_SESSIONS_DIR", "CLAUDE_PROJECTS_DIR", "SESSION_LAUNCH_WATCH_GRACE"):
            os.environ.pop(k, None)
        if saved_sid is None:
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        else:
            os.environ["CLAUDE_CODE_SESSION_ID"] = saved_sid

        os.environ["SESSION_LAUNCH_BOARD_FIRST"] = "1"
        saved_ep = os.environ.get("CLAUDE_CODE_ENTRYPOINT")
        os.environ["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
        rc, _, err = call("PreToolUse", "Agent", {"description": "design study", "model": "fable", "run_in_background": True,
                                                  "prompt": handoff})
        check("pre-agent: a Fable board worker as a subagent → blocked", rc == 2 and "start_session" in err)
        rc, _, _ = call("PreToolUse", "Agent", {"description": "env probe", "model": "haiku", "prompt": "print env names"})
        check("pre-agent: a small local probe → pass", rc == 0)
        rc, _, _ = call("PreToolUse", "Agent", {"description": "[subagent-ok: 手元の検算] check", "model": "fable", "prompt": "x"})
        check("pre-agent: [subagent-ok: …] → pass", rc == 0)
        os.environ["CLAUDE_CODE_ENTRYPOINT"] = "cli"
        rc, _, _ = call("PreToolUse", "Agent", {"description": "d", "model": "fable", "prompt": handoff})
        check("pre-agent: not a desktop session → pass", rc == 0)
        os.environ["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
        with open(os.path.join(board, ".local", "outbox", rid + ".launch.json"), "w", encoding="utf-8") as fh:
            json.dump({"model": "claude-opus-5-5", "surface": "agent"}, fh)
        rc, _, _ = call("PreToolUse", "Agent", {"description": "d", "model": "opus", "prompt": handoff})
        check("pre-agent: the request was posted with --surface agent → pass", rc == 0)
        if saved_ep is None:
            os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)
        else:
            os.environ["CLAUDE_CODE_ENTRYPOINT"] = saved_ep
        os.environ.pop("SESSION_LAUNCH_BOARD_FIRST", None)

        # ---- premium gate: the measured card (a co-author's prose review sent out as Fable max by hand)
        tr = os.path.join(td, "launcher.jsonl")

        def owner_said(*texts: str) -> None:
            rows = [{"type": "user", "message": {"role": "user", "content": "Stop hook feedback: Fable max"}, "isMeta": True},
                    {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "Fable"}]}}]
            rows += [{"type": "user", "message": {"role": "user", "content": t}} for t in texts]
            with open(tr, "w", encoding="utf-8") as fh:
                fh.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")

        card = {"initiation": "own_initiative", "title": "[local推奨] [model: fable max] 共著者の英文の直しの検品",
                "prompt": f"You are the board worker for role `role-p-r`, request `{rid}` on the p board (`--root {os.path.join(td, 'nob')}`);"
                          " execute it yourself. This window should run on Fable at max effort.\n0. …"}

        def start(ti: dict, sid: str = "launcher-5") -> tuple[int, str]:
            inp = {"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_session__start_session", "tool_input": ti,
                   "session_id": sid, "transcript_path": tr}
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = run(inp)
            return rc, err.getvalue()

        owner_said("続きをやって", "締めて")
        os.environ["SESSION_LAUNCH_PREMIUM_GATE_MARKER"] = os.path.join(td, "no-premium-marker")
        check("premium: gate off by default → the card passes", start(card)[0] == 0)
        os.environ["SESSION_LAUNCH_PREMIUM_GATE"] = "1"
        rc, err = start(card)
        check("premium: the measured card (title + prose say Fable max, owner never named it) → blocked on both",
              rc == 2 and "Fable と max" in err and "物理の中身" in err)
        check("premium_asked reads title tag and prose", premium_asked(card)[:2] == (True, True))
        owner_said("これは Fable Max の worker に投げて")
        check("premium: the owner named Fable Max in a recent prompt → pass", start(card)[0] == 0)
        owner_said("これは Fable Max の worker に投げて", "この仕事に Fable Max は要らない。")
        check("premium: the owner's latest word negates → blocked again", start(card)[0] == 2)
        owner_said("下書きは Fable じゃなくて大丈夫？")
        fable_only = dict(card, title="[local推奨] [model: fable xhigh] 付録の下書き", prompt=card["prompt"].replace("at max effort", "at xhigh effort"))
        check("premium: a doubt is not a naming → blocked", start(fable_only)[0] == 2)
        owner_said("次の仕事を Fable Max の worker に投げて：  段落は 1 つじゃなくて 2 つに。 5 点目は要らない。")
        check("premium: a naming whose request negates something else further on → pass", start(card)[0] == 0)
        owner_said("締めて")
        reasons = dict(card, prompt=card["prompt"] + " [model-reason: 新しい極限の式を worker が導出し直す] [effort-reason: 長い導出を 1 回の turn で通す]")
        check("premium: both reason tokens → pass", start(reasons)[0] == 0)
        half = dict(card, prompt=card["prompt"] + " [model-reason: 新しい極限の式を worker が導出し直す]")
        rc, err = start(half)
        check("premium: a model reason does not cover max → blocked on max only", rc == 2 and "max を選ぶ" in err and "Fable と" not in err)
        cheap = {"initiation": "own_initiative", "title": "[local推奨] [model: opus xhigh] 検品", "prompt": "This window should run on Opus at xhigh effort."}
        check("premium: Opus xhigh → pass", start(cheap)[0] == 0)

        # a board that starts other tiers only on the owner's naming (launch_model_allow): its record's reason alone does
        # not let a Fable start through (measured: a reason written in the question's own words passed a fixed-text edit)
        nb = os.path.join(td, "named-only")
        os.makedirs(os.path.join(nb, ".local", "outbox"), exist_ok=True)
        nrid = "20260101T000000Z-claude-0000a1"
        nst = {"initiation": "user_asked", "title": "文の直し · fable xhigh", "model": "claude-fable-5-1", "effort": "xhigh",
               "prompt": f"You are the board worker for role `role-p-n`, request `{nrid}` on the p board (`--root {nb}`);"
                         " execute it yourself. This window must run on fable at xhigh effort.\n0. …"}

        def named_board(allow, **rec) -> None:
            with open(os.path.join(nb, "board.json"), "w", encoding="utf-8") as fh:
                json.dump({"board_format": 1, **({"launch_model_allow": allow} if allow else {})}, fh)
            with open(os.path.join(nb, ".local", "outbox", nrid + ".launch.json"), "w", encoding="utf-8") as fh:
                json.dump({"model": "claude-fable-5-1", "effort": "xhigh", "surface": "desktop", **rec}, fh)

        owner_said("締めて")
        named_board({"tiers": ["opus"]}, reason="規則の文をどう言い直すかを worker が判断する")
        rc, err = start(nst)
        check("premium: a named-only board's Fable record with a reason and no owner naming → blocked",
              rc == 2 and "model_quote" in err and "launch-model-allow" in err)
        named_board({"tiers": ["opus"]}, reason="導出を worker が組む", model_quote="この導出は Fable でやって")
        check("premium: the same record carrying the owner's naming the board checked → pass", start(nst)[0] == 0)
        named_board({"tiers": ["opus", "fable"]}, reason="導出を worker が組む")
        check("premium: a board that lists Fable → the reason passes as before", start(nst)[0] == 0)
        named_board(None, reason="導出を worker が組む")
        check("premium: a board without launch_model_allow → the reason passes as before", start(nst)[0] == 0)
        for t in ("[Request interrupted by user for tool use]", "<command-name>/model</command-name> fable"):
            owner_said(t)
            if start(card)[0] != 2:
                check(f"premium: a generated user line is not a naming ({t[:20]})", False)

        def setter(tool: str, ti: dict, sid: str = "launcher-5") -> int:
            inp = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": ti, "session_id": sid, "transcript_path": tr}
            with contextlib.redirect_stderr(io.StringIO()):
                return run(inp)

        owner_said("締めて")
        lid2 = "local_aaaaaaaa-0000-4000-8000-000000000003"
        check("premium: raising a worker to Fable with no reason → blocked",
              setter("mcp__ccd_session_mgmt__set_session_model", {"session_id": lid2, "model": "claude-fable-5-1"}) == 2)
        check("premium: raising effort to max with no reason → blocked",
              setter("mcp__ccd_session_mgmt__set_session_effort", {"session_id": lid2, "effort": "max"}) == 2)
        check("premium: lowering is never stopped",
              setter("mcp__ccd_session_mgmt__set_session_model", {"session_id": lid2, "model": "claude-opus-5-5"}) == 0)
        upsert("launcher-5", lid2, reason="新しい極限の式を worker が導出し直す")
        check("premium: a noted reason lets the raise through",
              setter("mcp__ccd_session_mgmt__set_session_model", {"session_id": lid2, "model": "claude-fable-5-1"}) == 0)
        rc, _, _ = call("PostToolUse", "mcp__ccd_session__start_session", reasons,
                        'Proposed "[local推奨] [model: fable max] 共著者の英文の直しの検品" (task_id: task_000000bb).', sid="launcher-6")
        with open(os.path.join(app, lid + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"sessionId": lid, "model": "claude-opus-5-5", "effort": "xhigh", "title": reasons["title"]}, fh)
        check("premium: a clicked card's worker is found by its title and its card's reason",
              setter("mcp__ccd_session_mgmt__set_session_model", {"session_id": lid, "model": "claude-fable-5-1"}, sid="launcher-6") == 0)
        os.environ.pop("SESSION_LAUNCH_PREMIUM_GATE", None)

        # ---- TOUCH_GATE: a session this session did not start (the measured case: a chore conductor switched the
        # physics conductor's review desk, which the owner had named Fable in the physics window)
        def arec(n: str, cli: str, title: str = "", parent: str = "", **extra) -> str:
            local = f"local_{n * 8}-0000-4000-8000-0000000000{n * 2}"
            d = {"sessionId": local, "cliSessionId": cli, "model": "claude-opus-5-5", "effort": "xhigh", "title": title}
            if parent:
                d["spawnedFrom"] = {"sessionId": parent, "sideSession": True}
            d.update(extra)
            with open(os.path.join(app, local + ".json"), "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False)
            return local

        me_cli = "c0c0c0c0-0000-4000-8000-0000000000c1"
        me = arec("c", me_cli, "雑用の指揮役")
        kid = arec("d", "d1d1d1d1-0000-4000-8000-0000000000d1", "雑用の worker", parent=me)
        grandkid = arec("e", "e1e1e1e1-0000-4000-8000-0000000000e1", "孫の worker", parent=kid)
        phys = arec("f", "f1f1f1f1-0000-4000-8000-0000000000f1", "物理の指揮役の窓")
        desk = arec("9", "5a5a5a5a-0000-4000-8000-000000000009", "[local推奨] 物理の検収所 · fable xhigh", parent=phys)
        loose = arec("a", "a1a1a1a1-0000-4000-8000-0000000000a1", "切り離した worker", parent=me, lineageDetached=True)
        fork = arec("b", "b1b1b1b1-0000-4000-8000-0000000000b1", "本人の fork", forkedFromSessionId=me)

        def touch(tool: str, target: str, sid: str = me_cli, **ti) -> tuple[int, str]:
            inp = {"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_session_mgmt__" + tool,
                   "tool_input": {"session_id": target, **ti}, "session_id": sid, "transcript_path": tr}
            if tool.startswith("set_"):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    return run(inp), err.getvalue()
            return touch_check(inp)

        owner_said("締めて")
        check("touch: model of this session's own child → pass", touch("set_session_model", kid, model="claude-opus-5-5")[0] == 0)
        check("touch: effort of a grandchild → pass", touch("set_session_effort", grandkid, effort="xhigh")[0] == 0)
        rc, err = touch("set_session_model", desk, model="claude-opus-5-5")
        check("touch: the measured case (another conductor's review desk) → blocked, names the window that started it",
              rc == 2 and "5a5a5a5a" in err and "起こした窓 = f1f1f1f1" in err and phys in err and "model を変える" in err)
        rc, err = touch("stop_session", desk)
        check("touch: stopping it → blocked too", rc == 2 and "止める" in err)
        rc, err = touch("archive_session", phys)
        check("touch: archiving a window the owner opened → blocked, tells the owner", rc == 2 and "本人が開いた窓" in err and "畳む" in err)
        rc, err = touch("set_session_effort", phys, effort="xhigh")
        check("touch: the owner's window, effort → the owner can switch it in the menu", rc == 2 and "model の menu" in err)
        check("touch: archive self → pass", touch("archive_session", "self")[0] == 0)
        check("touch: its own record → pass", touch("archive_session", me)[0] == 0)
        check("touch: a fork the owner made of this session is not its launch → blocked", touch("set_session_model", fork, model="claude-opus-5-5")[0] == 2)
        check("touch: one this session started and then detached (the record keeps spawnedFrom) → pass",
              touch("set_session_effort", loose, effort="xhigh")[0] == 0)
        loose_other = arec("8", "81818181-0000-4000-8000-000000000081", "別の窓が切り離した窓", parent=phys, lineageDetached=True)
        rc, err = touch("set_session_effort", loose_other, effort="xhigh")
        check("touch: one another window started and detached → blocked, names that window from the record",
              rc == 2 and "起こした窓 = f1f1f1f1" in err and "本人が開いた窓" not in err)
        bare = arec("6", "61616161-0000-4000-8000-000000000061", "親の記録の無い窓")
        check("touch: a session with no launcher in its record and none in this session's launches → blocked",
              touch("set_session_effort", bare, effort="xhigh")[0] == 2)
        call("PostToolUse", "mcp__ccd_session__start_session", {"initiation": "user_asked", "title": "親の記録の無い窓", "prompt": "x"},
             [{"type": "text", "text": f'Started session "親の記録の無い窓" (session_id: {bare}, name: w). It runs'}], sid=me_cli)
        check("touch: ... once start_session's return noted it as this session's launch → pass", touch("set_session_effort", bare, effort="xhigh")[0] == 0)
        nag = call("PostToolUse", "mcp__ccd_session_mgmt__set_session_model", {"session_id": bare, "model": "claude-opus-5-5"}, "ok", sid=me_cli)[1]
        check("touch: the launch note does not make the model watch nag", WATCH_FLAG not in nag)
        # the name shows the model's family: a change of model hands over the one call that puts it right
        def named(local: str, model: str) -> str:
            return call("PostToolUse", "mcp__ccd_session_mgmt__set_session_model", {"session_id": local, "model": model}, "ok", sid=me_cli)[1]
        if window_names.part():
            wn = arec("7", "71717171-0000-4000-8000-000000000071", "例の案件の検収所 [opus]", parent=me)
            check("name: a change of model → the call with the new name", f'set_session_title(session_id={wn}, title=\\"例の案件の検収所 [fable]\\")'
                  in named(wn, "claude-fable-5-1"))
            check("name: the same family → nothing to say", named(wn, "claude-opus-5-5") == "")
            check("name: an old form is put in the new form at the same time", '物理の検収所 [opus]\\"' in named(desk, "claude-opus-5-5"))
            check("name: a change of effort alone → nothing", call("PostToolUse", "mcp__ccd_session_mgmt__set_session_effort",
                  {"session_id": wn, "effort": "max"}, "ok", sid=me_cli)[1] == "")
        check("premium: the family at the end of a card's name counts as asking for it",
              premium_asked({"title": "合成の見直し [fable]"})[0] and not premium_asked({"title": "fable の検証 [opus]"})[0])
        owner_said("5a5a5a5a を Opus にして")
        check("touch: the owner named the session's id in this window → pass", touch("set_session_model", desk, model="claude-opus-5-5")[0] == 0)
        owner_said("なんで勝手にその窓まで Opus にしたの？　5a5a5a5a は自分で戻した。")
        check("touch: the owner's complaint that names the id (the measured shape) → blocked", touch("set_session_model", desk, model="claude-opus-5-5")[0] == 2)
        owner_said("物理の検収所を Fable に戻して")
        check("touch: the owner named the title (without its tags) → pass", touch("set_session_model", desk, model="claude-fable-5-1")[0] == 0)
        owner_said("物理の検収所を Fable に戻して", "やっぱり物理の検収所は触らないで")
        check("touch: the owner's latest word on it negates → blocked", touch("stop_session", desk)[0] == 2)
        owner_said("雑用は Fable でなく Opus でいい。")
        check("touch: a word about another window does not name this one → blocked", touch("set_session_model", desk, model="claude-opus-5-5")[0] == 2)
        check("touch: a caller with no app record (not a desktop session) → pass (fail-open)",
              touch("set_session_model", desk, sid="0f0f0f0f-0000-4000-8000-000000000000", model="claude-opus-5-5")[0] == 0)
        check("touch: a target with no app record → pass (fail-open)",
              touch("stop_session", "local_77777777-0000-4000-8000-000000000077")[0] == 0)
        open(os.environ["SESSION_TOUCH_GATE_OFF_MARKER"], "w").close()
        check("touch: the off marker → pass", touch("set_session_model", desk, model="claude-opus-5-5")[0] == 0)
        os.remove(os.environ["SESSION_TOUCH_GATE_OFF_MARKER"])
        os.environ["SESSION_TOUCH_GATE"] = "0"
        check("touch: SESSION_TOUCH_GATE=0 → pass", touch("set_session_model", desk, model="claude-opus-5-5")[0] == 0)
        os.environ.pop("SESSION_TOUCH_GATE", None)
        check("touch: the gate is on by default", touch("set_session_model", desk, model="claude-opus-5-5")[0] == 2)
        os.environ["SESSION_LAUNCH_PREMIUM_GATE"] = "1"
        owner_said("締めて")
        rc, err = touch("set_session_model", kid, model="claude-fable-5-1")
        check("touch: own child passes TOUCH_GATE, then the premium gate still asks for a reason", rc == 2 and "理由が要る" in err)
        os.environ.pop("SESSION_LAUNCH_PREMIUM_GATE", None)

        # ---- a hand-off naming a request with no launch record here (BOARD_FIRST)
        os.environ["SESSION_LAUNCH_BOARD_FIRST"] = "1"
        rc, err = start(dict(card, title="共著者の英文の直しの検品"))
        check("board-first: a card for a request with no launch record here → blocked, board.py launch", rc == 2 and "board.py launch" in err)
        rc, _ = start(dict(card, title="検品 [no-board] 相手側の依頼を手で", prompt=card["prompt"]))
        check("board-first: [no-board] still passes", rc == 0)
        os.environ.pop("SESSION_LAUNCH_BOARD_FIRST", None)

        # ---- a board inside a project repo keeps its records under the git common dir
        import subprocess
        repo = os.path.join(td, "proj")
        os.makedirs(os.path.join(repo, "board"))
        subprocess.run(["git", "init", "-q", repo], check=True)
        common = os.path.join(repo, ".git", "board-outbox", "board")
        os.makedirs(common)
        with open(os.path.join(common, rid + ".launch.json"), "w", encoding="utf-8") as fh:
            json.dump({"model": "opus", "effort": "xhigh", "surface": "desktop"}, fh)
        got = board_launch_record(f"request `{rid}` (`--root {os.path.join(repo, 'board')}`)")
        check("outbox: a project board's record under .git/board-outbox is found (backticks stripped)",
              bool(got) and got.get("model") == "opus")
        # ---- Workflow: the agents' model in a Fable session, and the stop time of a burst before a reset
        wtr = os.path.join(td, "wf.jsonl")

        def wf_session(model: str, *texts: str) -> None:
            rows = [{"type": "user", "message": {"role": "user", "content": t}} for t in texts]
            rows.append({"type": "assistant", "message": {"role": "assistant", "model": model, "content": []}})
            with open(wtr, "w", encoding="utf-8") as fh:
                fh.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")

        def wf(ti: dict, tool: str = "Workflow", agent_id: str = "", sid: str = "wf-1") -> tuple[int, str, str]:
            inp = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": ti, "session_id": sid,
                   "transcript_path": wtr, "cwd": td}
            if agent_id:
                inp["agent_id"] = agent_id
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = run_workflow_gate(inp)
            return rc, out.getvalue(), err.getvalue()

        bare = ("export const meta = {name: 'x', description: 'check (all)'}\n"
                "const r = await parallel(FILES.map(f => () => agent(`Check ${f.name} (see model: notes)`, {label: f.name})))\n"
                "await agent('Summarize: model: none', {schema: S})\n")
        pinned = bare.replace("{label: f.name}", "{label: f.name, model: 'claude-opus-5-5'}").replace(
            "{schema: S}", "{schema: S, model: 'claude-opus-5-5', effort: 'low'}")
        check("agent_calls: two calls, prompt text and its parens blanked",
              len(agent_calls(bare)) == 2 and not any(MODEL_OPT.search(a) for a in agent_calls(bare)))
        check("agent_calls: a helper that wraps agent() is read at its call",
              [bool(MODEL_OPT.search(a)) for a in agent_calls("const ask = (p, o) => agent(p, {...o, model: M})\nask('x')")] == [True])
        wf_session("claude-fable-5-1", "Fable にふさわしい物理の仕事をやろう")
        check("workflow: gate off → a Fable session's bare script passes", wf({"script": bare})[0] == 0)
        os.environ["SESSION_LAUNCH_PREMIUM_GATE"] = "1"
        rc, _, err = wf({"script": bare})
        check("workflow: Fable session, agents without model → blocked (2 of 2)", rc == 2 and "2 件が model" in err)
        check("workflow: every agent names its model → pass", wf({"script": pinned})[0] == 0)
        sp = os.path.join(td, "wf.js")
        with open(sp, "w", encoding="utf-8") as fh:
            fh.write(bare)
        check("workflow: a scriptPath is read too", wf({"scriptPath": sp})[0] == 2)
        check("workflow: inside a subagent → not this check", wf({"script": bare}, agent_id="a1")[0] == 0)
        wf_session("claude-opus-5-5", "Fable にふさわしい物理の仕事をやろう")
        check("workflow: an Opus session's bare script → pass", wf({"script": bare})[0] == 0)
        wf_session("claude-opus-5-5", "適当に分業して！あと13分でリセット！！")
        rc, _, err = wf({"script": pinned})
        check("workflow: the owner names the reset, no stop-at → blocked", rc == 2 and "stop-at" in err)
        rc, _, err = wf({"script": "// [stop-at: 2001-01-01T09:00:00Z]\n" + pinned})
        check("workflow: a stop-at already past → blocked", rc == 2 and "過ぎている" in err)
        later = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 600))
        rc, _, _ = wf({"script": f"// [stop-at: {later}]\n" + pinned})
        check("workflow: a stop-at ahead → pass and recorded", rc == 0 and abs(load_stop_at("wf-1")["stop_at"] - time.time() - 600) < 5)
        check("stop-at: before the time a subagent's call passes", wf({"command": "ls"}, tool="Bash", agent_id="a1")[0] == 0)
        save_stop_at("wf-1", dict(load_stop_at("wf-1"), stop_at=time.time() - 60))
        rc, _, err = wf({"command": "ls"}, tool="Bash", agent_id="a1")
        check("stop-at: after the time a subagent's call → blocked", rc == 2 and "返して終える" in err)
        check("stop-at: the stopped agent can still hand back its result",
              wf({}, tool="StructuredOutput", agent_id="a1")[0] == 0)
        check("stop-at: ... also a plain Agent's report (SubagentHandback)",
              wf({"message": "x"}, tool="SubagentHandback", agent_id="a1")[0] == 0)
        rc, out, _ = wf({"command": "ls"}, tool="Bash")
        check("stop-at: the main thread is told once to stop the workflows", rc == 0 and "TaskStop" in out)
        check("stop-at: ... and only once", wf({"command": "ls"}, tool="Bash")[1] == "")
        check("stop-at: another session is not touched", wf({"command": "ls"}, tool="Bash", agent_id="a2", sid="wf-2")[0] == 0)
        save_stop_at("wf-1", dict(load_stop_at("wf-1"), stop_at=time.time() - STOP_AT_GRACE - 60))
        rc, _, _ = wf({"command": "ls"}, tool="Bash", agent_id="a1")
        check("stop-at: long after the time the record is dropped", rc == 0 and load_stop_at("wf-1") is None)
        check("parse_when: an offset and a local time", parse_when("2026-10-23T18:00+09:00") == parse_when("2026-10-23T09:00Z")
              and parse_when("2026-10-23 18:00") is not None and parse_when("tomorrow") is None)
        os.environ.pop("SESSION_LAUNCH_PREMIUM_GATE", None)

        # relay self-fit: a fresh window told to start a worker it could be itself is stopped once
        import threading
        own_sid = "bbbbbbbb-0000-4000-8000-000000000002"   # app_rec's cliSessionId = the launcher's own record
        sf_rid = "20260101T000000Z-claude-0000f1"
        sf_prompt = (f"You are the board worker for role `role-x-w`, request `{sf_rid}`, spec `plans/s.md`; execute it yourself."
                     f" This window must run on claude-opus-5-5 at xhigh effort.\n1. `python3 /e/board.py inbox --root {board}"
                     " --agent claude --session role-x-w --sync`")
        sf = {"initiation": "user_asked", "title": "t", "prompt": sf_prompt, "model": "claude-opus-5-5", "effort": "xhigh"}
        sf_b = dict(sf, title="t2")   # the same request with changed arguments = another call

        def sf_record(requester: str, effort: str = "xhigh") -> None:
            with open(os.path.join(board, ".local", "outbox", sf_rid + ".launch.json"), "w", encoding="utf-8") as fh:
                json.dump({"model": "claude-opus-5-5", "effort": effort, "surface": "desktop", "requester": requester}, fh)

        def sf_tok(ti: dict) -> str:
            return _self_fit_path(own_sid, sf_rid, _self_fit_call(ti))

        def sf_call(ti: dict) -> tuple[int, str]:
            rc, _, err = call("PreToolUse", "mcp__ccd_session__start_session", ti, sid=own_sid)
            return rc, err

        app_rec("claude-opus-5-5", "xhigh")
        sf_record(own_sid)
        check("pre-start self-fit: the session that posted the request starts its worker → pass", sf_call(sf)[0] == 0)
        sf_record("cccccccc-0000-4000-8000-000000000003")
        rc, err = sf_call(sf)
        check("pre-start self-fit: another session's request asking for this window's own model and effort → stopped once",
              rc == 2 and "この窓がそのまま worker" in err and sf_rid + ".handoff.txt" in err)
        check("pre-start self-fit: the same start sent again → pass", sf_call(sf)[0] == 0)
        rc, err = sf_call(sf)
        check("pre-start self-fit: the same start a third time is a new start → stopped again",
              rc == 2 and "この窓がそのまま worker" in err)
        check("pre-start self-fit: and its repeat passes once more, leaving no record",
              sf_call(sf)[0] == 0 and not os.path.exists(sf_tok(sf)))
        rc, err = sf_call(sf_b)
        check("pre-start self-fit: the same request id with changed arguments is another call → stopped once",
              rc == 2 and "この窓がそのまま worker" in err)
        check("pre-start self-fit: the changed call sent again unchanged → pass, and the pass leaves no record",
              sf_call(sf_b)[0] == 0 and not os.path.exists(sf_tok(sf_b)))
        # two repeats at the same time: exactly one takes the record
        sf_call(sf)   # stopped → a record
        gate = threading.Barrier(2)
        real_consume = _self_fit_consume

        def gated_consume(p: str) -> str:
            try:
                gate.wait(timeout=5)
            except threading.BrokenBarrierError:
                pass
            return real_consume(p)

        globals()["_self_fit_consume"] = gated_consume
        outs = []
        inp_r = {"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_session__start_session", "tool_input": sf,
                 "session_id": own_sid}
        racers = [threading.Thread(target=lambda: outs.append(relay_self_fit(dict(inp_r), sf_rid, board_launch_record(sf_prompt))))
                  for _ in range(2)]
        for th in racers:
            th.start()
        for th in racers:
            th.join()
        globals()["_self_fit_consume"] = real_consume
        check("pre-start self-fit: two repeats at the same time → exactly one passes",
              sorted(bool(o) for o in outs) == [False, True])
        real_consume(sf_tok(sf))
        # a late repeat cannot take the record another call wrote in between
        sf_call(sf)                       # A stopped → A's record
        first = sf_call(sf)[0]            # A's repeat passes (A's record taken)
        rc_b, _ = sf_call(sf_b)           # B stopped → B's record
        late = sf_call(sf)[0]             # a late repeat of A: A's record is gone
        b_kept = os.path.exists(sf_tok(sf_b))
        rc_b2, _ = sf_call(sf_b)          # B's repeat takes B's own record
        check("pre-start self-fit: after another call was stopped in between, a late repeat is stopped and that call's record stays",
              first == 0 and rc_b == 2 and late == 2 and b_kept)
        check("pre-start self-fit: and that other call's repeat passes on its own record", rc_b2 == 0)
        real_consume(sf_tok(sf))
        # the record cannot be taken → stopped, not let through twice
        sf_call(sf)   # stopped → a record
        real_rename = os.rename

        def deny_rename(p, *a, **k):
            if p == sf_tok(sf):
                raise PermissionError(13, "denied")
            return real_rename(p, *a, **k)

        os.rename = deny_rename
        rc1, err1 = sf_call(sf)
        rc2, err2 = sf_call(sf)
        os.rename = real_rename
        check("pre-start self-fit: the record cannot be taken → the repeat is stopped, and the next repeat too (no pass twice)",
              rc1 == 2 and rc2 == 2 and "取れない" in err1 and "取れない" in err2)
        check("pre-start self-fit: taking a record reports ok, then gone",
              real_consume(sf_tok(sf)) == "ok" and real_consume(sf_tok(sf)) == "gone")
        if os.geteuid() != 0:   # root searches any directory
            sf_call(sf)   # stopped → a record
            sdir = os.path.dirname(sf_tok(sf))
            os.chmod(sdir, 0o000)
            try:
                rc1, err1 = sf_call(sf)
                rc2, err2 = sf_call(sf)
            finally:
                os.chmod(sdir, 0o700)
            check("pre-start self-fit: the record's directory cannot be searched → both repeats are stopped, the record stays",
                  rc1 == 2 and rc2 == 2 and "取れない" in err1 and "取れない" in err2 and os.path.exists(sf_tok(sf)))
            real_consume(sf_tok(sf))
        os.environ["SESSION_LAUNCH_SELF_FIT"] = "0"
        check("pre-start self-fit: switched off by env → pass", sf_call(sf)[0] == 0 and not os.path.exists(sf_tok(sf)))
        os.environ.pop("SESSION_LAUNCH_SELF_FIT")
        app_rec("claude-opus-5-5", "high")
        check("pre-start self-fit: this window runs on another effort than the record asks → pass", sf_call(sf)[0] == 0)
        app_rec("claude-opus-5-5", "xhigh")
        sf_record(own_sid[:8] + "-ffff-4fff-8fff-ffffffffffff")
        rc, err = sf_call(sf)
        check("pre-start self-fit: another full id sharing this session's first 8 characters is another requester → stopped",
              rc == 2 and "この窓がそのまま worker" in err)
        real_consume(sf_tok(sf))
        sf_record(own_sid[:8])
        check("pre-start self-fit: a record that holds this session's short id is the requester itself → pass",
              sf_call(sf)[0] == 0 and not os.path.exists(sf_tok(sf)))
        sf_record("cccccccc-0000-4000-8000-000000000003")
        tp = os.path.join(td, "two-turns.jsonl")
        with open(tp, "w", encoding="utf-8") as fh:
            for i in (1, 2):
                fh.write(json.dumps({"type": "user", "uuid": f"u{i}", "timestamp": f"2026-01-01T00:00:0{i}Z",
                                     "message": {"role": "user", "content": f"owner prompt {i}"}}) + "\n")
        inp2 = {"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_session__start_session", "tool_input": sf,
                "session_id": own_sid, "transcript_path": tp}
        n_turns = len(owner_turn.owner_entries(tp))
        check("pre-start self-fit: past the first owner turn (a window that already has a role) → pass",
              n_turns == 2 and relay_self_fit(inp2, sf_rid, board_launch_record(sf_prompt)) == "")

        for k in ("SESSION_LAUNCH_PREMIUM_GATE_MARKER",):
            os.environ.pop(k, None)
        check("route ignores other tools", route({"hook_event_name": "PreToolUse", "tool_name": "Bash"}) == "")
        for k in ("SESSION_LAUNCH_STATE_DIR", "CLAUDE_DESKTOP_SESSIONS_DIR", "SESSION_LAUNCH_WAIT", "SESSION_LAUNCH_BOARD_FIRST_MARKER"):
            os.environ.pop(k, None)
    print("selftest:", "PASS" if not fails else f"{len(fails)} FAIL")
    return 1 if fails else 0


def note_reason(argv: list[str]) -> int:
    """`--note-reason <local_…> '<reason>'`: keep a reason for raising a session that was started without one (the
    launcher's session = CLAUDE_CODE_SESSION_ID). The reason is the launcher's own claim, visible in its transcript."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if len(argv) != 2 or not argv[0].startswith("local_") or len(argv[1].strip()) < 12 or not sid:
        print("usage: session-launch-check.py --note-reason <local_…> '<worker が何を導出・判断するか (12 字以上)>'"
              " (CLAUDE_CODE_SESSION_ID が要る)", file=sys.stderr)
        return 2
    upsert(sid, argv[0], reason=argv[1].strip())
    print(f"noted: {argv[0]} の理由 = {argv[1].strip()}")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if len(sys.argv) > 1 and sys.argv[1] == "--note-reason":
        sys.exit(note_reason(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--clear-stop-at":
        _sid = os.environ.get("CLAUDE_CODE_SESSION_ID") or (sys.argv[2] if len(sys.argv) > 2 else "")
        print("cleared" if _sid and clear_stop_at(_sid) else "no stop time recorded for this session")
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == WATCH_FLAG:
        sys.exit(wait_first_turn(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--hook-stop":
        if os.environ.get("SESSION_LAUNCH_CHECK_DISABLE") == "1":
            sys.exit(0)
        _mode = sys.argv[sys.argv.index("--stop-mode") + 1] if "--stop-mode" in sys.argv[:-1] else (
            os.environ.get("SESSION_LAUNCH_STOP") or "observe")
        try:
            _inp = json.loads(sys.stdin.read() or "{}")
        except (ValueError, OSError):
            sys.exit(0)  # fail-open
        _outs = []
        for _check, _m in ((hook_stop, _mode), (hook_stop_worker, os.environ.get("SESSION_LAUNCH_WORKER_STOP") or "block")):
            try:
                _outs.append(_check(_inp, _m))
            except Exception:
                _outs.append("")  # fail-open, each check on its own
        _out = combine_stop(*_outs)
        if _out:
            print(_out)
        sys.exit(0)
    sys.exit(main(workflow_gate="--workflow-gate" in sys.argv))
