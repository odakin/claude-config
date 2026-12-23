#!/usr/bin/env python3
"""codex-start-text-notice.py — 前の版の起動文で始まった Codex の窓に、 置き換わった文を起動文と同じ経路で知らせ、 窓が自分で確かめる口を渡す (scan / notice / check)。 --selftest。

Why: 掲示板の Codex の worker は、 掲示板の起動側が `codex queue` で thread に入れた起動文 (hand-off の文) から始まる。
その文は thread の最初の利用者の発言として残る (記録の provenance = user、 turn の起こり = queue)。 後で掲示板の道具が
起動文の 1 文を変えても、 もう開いている窓の起動文は前のまま。 窓は道具の出力を利用者の指示より下に置くので、
道具の答えが「その文は変わった」 と言っても前の文に従う。 それが正しい振る舞いで、 道具の出力で指示を覆せてはいけない。
実測: 前の起動文 (残りがあれば締めずに止まれ) を持つ窓で本人が単独の wrap を頼み、 照合の道具が「締めは始めてよい」 と
答えた (終了値 3) のに、 窓は起動文を引いて締めに入らなかった。 その窓は wrap の手順書も読まずに止まった (起動文が
「締めの前に照合を打ち、 残りがあれば止まれ」 と順を決めていた) ので、 手順書を直しても届かなかった。
起動文と同じ経路 (`codex queue`、 同じ provenance) なら、 置き換えを起動文と同じ重さで届けられる。 ただし本人の発言を
装わない: 知らせは掲示板の起動側からと名乗り、 置き換わった文・新しい文・置き換えた commit・承認の記録を名指し、 窓が
この機械で自分で確かめる command (`check`) を添え、 仕事も締めも頼まない。

置き換えの台帳 = REPLACED (掲示板の道具の公開の履歴の事実だけ = 前の文・新しい文・commit・契約の節)。 だれが承認したかの
記録は台帳に書かず、 呼び手が `--record-board` / `--record-event` で渡す (個人の掲示板の event)。

  scan [--json]                       この機械の開いた (archive されていない・sub-agent でない) Codex の thread のうち、
                                      起動文に置き換わった文が残るもの。 知らせ済みかも出す (知らせの印 = MARK)
  notice (--thread <id> | --all) [--record-board R --record-event E] [--send] [--again]
                                      知らせの文と送る command を出す (既定 = 送らない)。 --send で `codex queue` に入れる。
                                      この機械の掲示板の道具が新しい文を書き前の文を書かない・commit が今の版に入っている、
                                      と確かめられなければ送らない (道具がしないことを窓に伝えない)
  check [--thread <id>] [--record-board R --record-event E]
                                      受け手の窓が打つ (--thread を省くと $CODEX_THREAD_ID)。 自分の起動文の置き換わった文ごとに、
                                      この機械の道具が今書く文・commit・承認の記録を照らす。 0 = 確かめた (か置き換わった文が無い)、
                                      1 = 確かめられない

置き換わった文が残る窓の数は機械ごとに違う (もう 1 台は、 その機械で scan を打つ)。 起動文の 1 文を変える commit を
入れたら、 REPLACED に 1 行足し、 各機械で scan → notice --send を回すまでが 1 単位。 足し忘れは自己試験が落として
知らせる: 起動文の指紋 (CURRENT_TEXT) が、 隣の掲示板の道具が今書く文と違えば落ちる (実測: 足す決まりは契約の 1 文に
しか無く、 起動文を変えた窓がそれを読まなければ、 古い起動文の窓に知らせが届かないままだった)。 落ちたら、 開いた窓が従う文を
置き換えたのかを見て、 置き換えたなら REPLACED に足し、 どちらでも `fingerprint` の値で CURRENT_TEXT を書き直す。

  fingerprint                         隣の掲示板の道具が今書く起動文の指紋と、 記録の指紋 (CURRENT_TEXT) を出す。 違えば 1

正本 = ai-collaboration board/CONTRACT.md#codex-worker-wrap-readiness (起動文の締めの段)。 Codex の窓の記録の読み方 =
lib/codex_threads.py (queue の経路と lock の読み方)。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import codex_threads as ct  # noqa: E402

START_HEAD = "You are the board worker"
MARK = "[起動文の知らせ {id}]"
ENGINE_DEFAULT = Path(__file__).resolve().parent.parent.parent / "ai-collaboration"

# 掲示板の道具 (ai-collaboration board/board.py の codex_handoff_text) が起動文から外した文と、 代わりに書く文。
# old / new は起動文に出る形のまま (道具の source では f-string で分かれている)。
REPLACED = (
    {"id": "wrap-open-work",
     "file": "board/board.py",
     "commit": "2ce3776",
     "contract": "board/CONTRACT.md#codex-worker-wrap-readiness",
     "old": ("The check reads only readiness for this thread on this board.",
             "If readiness cannot be verified or other work is still open, say what is pending and stop."),
     "new": ("it lists what this thread still holds on this board.",
             "Open work, or a board that cannot be read, does not stop the wrap: carry it through, keep every open"
             " assignment and review as it is, and list them in the wrap report.",
             "Only closing this thread (the last step of `wrap-close`, an archive) waits for them."),
     "after": ("次に本人が締め (wrap) を頼んだら、 今の文のとおり締めを最後まで回し、 残る担当と検収はそのまま持って"
               "報告に並べる。 窓を閉じる段 (wrap-close の終わり・archive) は今までどおり残りで止まる。")},
)

# 台帳を最後に見直したときの起動文の指紋 (generator_fingerprint の値)。 起動文を変えた commit の後に書き直す。
CURRENT_TEXT = "dcd01499594975d0"


# ---------------------------------------------------------------- the thread's own record

def rollout_path(thread: str, env: dict | None = None) -> tuple[Path | None, bool]:
    """(この thread の rollout file, archive の dir に在るか)。 無ければ (None, False)。"""
    home = ct.codex_home(env)
    for sub, archived in (("sessions", False), ("archived_sessions", True)):
        try:
            hits = sorted((home / sub).glob(f"**/*{thread}.jsonl"))
        except OSError:
            hits = []
        if hits:
            return hits[-1], archived
    return None, False


def user_texts(path: Path):
    """rollout の利用者の発言 (provenance = user の text) を順に (時刻, 文, turn の起こり)。 読めない行は飛ばす。"""
    trigger = None
    try:
        handle = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return
    with handle:
        for line in handle:
            if '"task_started"' in line:
                try:
                    pl = json.loads(line).get("payload", {})
                    trigger = (pl.get("turn_attribution") or {}).get("turn_trigger")
                except ValueError:
                    pass
                continue
            if '"role":"user"' not in line.replace(" ", ""):
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            pl = e.get("payload", {})
            if e.get("type") != "response_item" or pl.get("type") != "message" or pl.get("role") != "user":
                continue
            meta = pl.get("internal_chat_message_metadata_passthrough") or {}
            provs = [((m or {}).get("provenance") or {}).get("type") for m in meta.get("content_item_metadata") or []]
            if provs and "user" not in provs:
                continue  # hook の文・環境の文 (harness) は利用者の発言でない
            text = "".join(c.get("text", "") for c in pl.get("content") or [] if isinstance(c, dict))
            yield e.get("timestamp", ""), text, trigger


def start_text(path: Path) -> str | None:
    """thread の最初の利用者の発言が掲示板の起動文なら、 その文。 違えば None (手で始めた会話の窓・副窓)。"""
    for _ts, text, _trigger in user_texts(path):
        return text if text.lstrip().startswith(START_HEAD) else None
    return None


def replaced_in(text: str | None, entries=REPLACED) -> list[dict]:
    """起動文に前の文が 1 つでも残る置き換え。"""
    if not text:
        return []
    flat = " ".join(text.split())
    return [e for e in entries if any(" ".join(s.split()) in flat for s in e["old"])]


def noticed(path: Path, entry: dict) -> bool:
    mark = MARK.format(id=entry["id"])
    return any(mark in text for _ts, text, _t in user_texts(path))


# ---------------------------------------------------------------- this machine's engine

def generator_text(engine: Path) -> str | None:
    """この機械の掲示板の道具が今書く Codex の起動文 (仮の値で作る)。 読み込めなければ None。"""
    board = engine / "board" / "board.py"
    if not board.is_file():
        return None
    sys.path.insert(0, str(board.parent))
    try:
        spec = importlib.util.spec_from_file_location("start_text_engine", board)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.codex_handoff_text("/BOARD", "role-x", "REQUEST", None, {"model": "MODEL", "effort": "xhigh"})
    except Exception:
        return None
    finally:
        try:
            sys.path.remove(str(board.parent))
        except ValueError:
            pass


def generator_fingerprint(engine: Path) -> str | None:
    """その道具が今書く起動文の指紋 (空白と、 道具の置き場の違いを除いた SHA-256 の頭 16 字)。 読み込めなければ None。"""
    text = generator_text(engine)
    if text is None:
        return None
    for base, name in ((engine, "ENGINE"), (engine.resolve(), "ENGINE"), (engine.resolve().parent, "WORKSPACE")):
        text = text.replace(str(base), name)
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:16]


def fingerprint_lines(engine: Path, recorded: str = CURRENT_TEXT) -> tuple[int, list[str]]:
    now = generator_fingerprint(engine)
    if now is None:
        return 2, [f"起動文を読めない ({engine})"]
    if now == recorded:
        return 0, [f"今の起動文 {now} = 記録と同じ"]
    return 1, [f"今の起動文 {now} が、 台帳を見直したときの記録 {recorded} と違う = 起動文が変わった。",
               "開いた窓が従う文を置き換えたなら REPLACED に 1 行足して各機械で scan → notice --send、"
               f" どちらでも CURRENT_TEXT を {now} に書き直す (冒頭の説明)"]


def _git(engine: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(engine), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None


def engine_facts(entry: dict, engine: Path) -> dict:
    """この機械で確かめた事実: 道具が新しい文を書くか・前の文を書かないか・commit が今の版に入っているか・commit の題。"""
    out = {"engine": str(engine), "writes_new": None, "writes_old": None, "commit_in_head": None, "subject": None}
    text = generator_text(engine)
    if text is not None:
        flat = " ".join(text.split())
        out["writes_new"] = all(" ".join(s.split()) in flat for s in entry["new"])
        out["writes_old"] = any(" ".join(s.split()) in flat for s in entry["old"])
    anc = _git(engine, "merge-base", "--is-ancestor", entry["commit"], "HEAD")
    if anc is not None and anc.returncode in (0, 1):
        out["commit_in_head"] = anc.returncode == 0
    subj = _git(engine, "log", "-1", "--format=%s", entry["commit"])
    if subj is not None and subj.returncode == 0:
        out["subject"] = subj.stdout.strip()
    return out


def engine_ok(facts: dict) -> bool:
    return facts["writes_new"] is True and facts["writes_old"] is False and facts["commit_in_head"] is True


def record_event(board_root: str | None, event_id: str | None) -> dict | None:
    """承認の記録 (掲示板の event) を読む。 渡されなければ None、 見つからなければ {"missing": True}。"""
    if not board_root or not event_id:
        return None
    try:
        hits = sorted(Path(board_root).glob(f"events/**/*{event_id}.json"))
    except OSError:
        hits = []
    for hit in hits:
        try:
            e = json.loads(hit.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if e.get("event_id") == event_id:
            return {"event_id": event_id, "kind": e.get("kind"), "by": (e.get("actor") or {}).get("session_id"),
                    "summary": " ".join(str(e.get("summary") or "").split())[:300]}
    return {"event_id": event_id, "missing": True}


# ---------------------------------------------------------------- the three commands

def scan(env: dict | None = None, entries=REPLACED) -> list[dict]:
    home = ct.codex_home(env)
    found = []
    try:
        files = sorted((home / "sessions").glob("**/*.jsonl"))
    except OSError:
        files = []
    for path in files:
        m = ct.THREAD_ID.search(path.name)
        if not m:
            continue
        hits = replaced_in(start_text(path), entries)
        if hits:
            found.append({"id": m.group(0), "path": str(path), "entries": hits})
    rows = {r.get("id"): r for r in ct.thread_rows([f["id"] for f in found], env=env)}
    held = ct.held_lock_ids(env) or set()
    out = []
    for f in found:
        row = rows.get(f["id"], {})
        if row.get("archived") or ct.is_subagent(row):
            continue
        for entry in f["entries"]:
            out.append({"thread": f["id"], "entry": entry["id"], "noticed": noticed(Path(f["path"]), entry),
                        "live": f["id"] in held, "title": " ".join(str(row.get("title") or "").split())[:60]})
    return out


def check_command(record_board: str | None, record_event_id: str | None) -> str:
    cmd = f"python3 {shlex.quote(str(Path(__file__).resolve()))} check"
    if record_board and record_event_id:
        cmd += f" --record-board {shlex.quote(record_board)} --record-event {shlex.quote(record_event_id)}"
    return cmd


def notice_text(entry: dict, facts: dict, record_board: str | None = None, record_event_id: str | None = None) -> str:
    rec = (f" 変更の承認の記録 = 掲示板 {record_board} の event {record_event_id}。" if record_board and record_event_id else "")
    return (f"{MARK.format(id=entry['id'])} 掲示板の起動側からの知らせです (本人の発言ではありません。 この thread の"
            f"起動文を届けたのと同じ codex queue の経路です)。 この thread の起動文の次の文は、 掲示板の道具の変更"
            f" (ai-collaboration {entry['commit']}「{facts.get('subject') or '?'}」、 契約 = {entry['contract']}) で置き換わりました。"
            f" 前: \"{' '.join(entry['old'])}\" 今: \"{' '.join(entry['new'])}\"{rec}"
            f" 確かめ方 = `{check_command(record_board, record_event_id)}` (この thread の起動文と、 この機械の掲示板の道具が"
            f"今書く文と、 commit を照らします。 変更そのものは `git -C {shlex.quote(facts['engine'])} show {entry['commit']}"
            f" -- {entry['file']}`)。 これは締めの依頼ではなく、 仕事も頼みません。 確かめたら受け取ったと 1 行で書き、"
            f" この turn を終えてください。 {entry['after']}")


def check(thread: str, engine: Path, env: dict | None = None, record_board=None, record_event_id=None,
          entries=REPLACED) -> tuple[int, list[str]]:
    path, _archived = rollout_path(thread, env)
    if path is None:
        return 1, [f"⚠️ この thread ({thread[:8]}) の記録が見つからない = 確かめられない"]
    text = start_text(path)
    if text is None:
        return 0, [f"この thread ({thread[:8]}) は掲示板の起動文で始まっていない = 置き換わった起動文の文は無い"]
    hits = replaced_in(text, entries)
    if not hits:
        return 0, [f"この thread ({thread[:8]}) の起動文に置き換わった文は無い = 起動文のとおりに進める"]
    code, lines = 0, []
    rec = record_event(record_board, record_event_id)
    for entry in hits:
        facts = engine_facts(entry, engine)
        ok = engine_ok(facts)
        rec_ok = rec is None or not rec.get("missing")
        code = code if ok and rec_ok else 1
        lines.append(("✅" if ok and rec_ok else "⚠️") + f" 置き換え {entry['id']} (thread {thread[:8]}):")
        lines.append(f"  前: \"{' '.join(entry['old'])}\"")
        lines.append(f"  今: \"{' '.join(entry['new'])}\"")
        lines.append(f"  - この機械の掲示板の道具 ({facts['engine']}/{entry['file']}) が今書く起動文: 新しい文 = "
                     f"{_yn(facts['writes_new'])}、 前の文 = {_yn(facts['writes_old'])}")
        lines.append(f"  - 置き換えた commit {entry['commit']}「{facts['subject'] or '?'}」 がこの機械の今の版に入っている = "
                     f"{_yn(facts['commit_in_head'])} (変更そのもの = git -C {shlex.quote(facts['engine'])} show {entry['commit']} -- {entry['file']})")
        if rec is not None:
            lines.append(f"  - 承認の記録 {rec['event_id']} = " + ("見つからない" if rec.get("missing") else
                         f"{rec['kind']} by {rec['by']}「{rec['summary']}」"))
        lines.append("  → " + (entry["after"] if ok and rec_ok else
                               "確かめられない = 知らせのとおりに進めず、 起動文のとおりにして、 確かめられなかったことを本人に 1 行で伝える"))
    return code, lines


def _yn(v) -> str:
    return "読めない" if v is None else ("在る" if v else "無い")


def send_notice(thread: str, text: str, run=subprocess.run, env: dict | None = None, which=None) -> tuple[bool, str]:
    cmd = ct.queue_command(thread, text, env, which)
    if cmd is None:
        return False, "codex CLI がこの機械に見つからない"
    try:
        proc = run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as ex:
        return False, str(ex)
    return proc.returncode == 0, (proc.stdout or proc.stderr or "").strip()[:300]


# ---------------------------------------------------------------- selftest

def _selftest() -> int:
    import sqlite3
    results = []

    def ok(label, cond):
        results.append(cond)
        print(("ok: " if cond else "NG: ") + label)

    entry = {"id": "t-entry", "file": "board/board.py", "commit": "HEAD", "contract": "board/CONTRACT.md#x",
             "old": ("Old one sentence.", "If open, stop."), "new": ("new first.", "Open work goes on."),
             "after": "AFTER-LINE"}
    entries = (entry,)

    def rollout(path: Path, first: str, more=()):
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps({"type": "event_msg", "payload": {"type": "task_started", "turn_attribution": {"turn_trigger": "queue"}}})]
        for i, (text, prov) in enumerate([(first, "user")] + list(more)):
            lines.append(json.dumps({"timestamp": f"2026-01-01T00:00:0{i}Z", "type": "response_item", "payload": {
                "type": "message", "role": "user", "content": [{"type": "input_text", "text": text}],
                "internal_chat_message_metadata_passthrough": {"content_item_metadata": [{"provenance": {"type": prov}}]}}}))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    old_start = f"{START_HEAD} for role `r`. Then run `x`. Old one sentence.  If open,\n stop. Rest."
    new_start = f"{START_HEAD} for role `r`. Then run `x`: new first. Open work goes on."
    with tempfile.TemporaryDirectory() as td:
        home = Path(td) / "codex"
        ids = {k: f"01a00000-0000-7000-8000-00000000000{k}" for k in "abcdef"}
        rollout(home / "sessions/2026/01/01" / f"rollout-x-{ids['a']}.jsonl", old_start)
        rollout(home / "sessions/2026/01/01" / f"rollout-x-{ids['b']}.jsonl", new_start)
        rollout(home / "sessions/2026/01/01" / f"rollout-x-{ids['c']}.jsonl", old_start)            # archived row
        rollout(home / "sessions/2026/01/01" / f"rollout-x-{ids['d']}.jsonl", old_start)            # sub-agent
        rollout(home / "sessions/2026/01/01" / f"rollout-x-{ids['e']}.jsonl", old_start,
                [(MARK.format(id="t-entry") + " notice", "user")])                                     # noticed
        rollout(home / "sessions/2026/01/01" / f"rollout-x-{ids['f']}.jsonl", "a plain conversation",
                [(old_start, "user")])                                                                 # not a start text
        gid = "01a00000-0000-7000-8000-000000000009"                                                 # harness text first
        g_path = home / "sessions/2026/01/01" / f"rollout-x-{gid}.jsonl"
        rollout(g_path, "<environment_context>harness</environment_context>", [(old_start, "user")])
        g_lines = g_path.read_text(encoding="utf-8").splitlines()
        g_lines[1] = g_lines[1].replace('"provenance": {"type": "user"}', '"provenance": {"type": "harness"}')
        g_path.write_text("\n".join(g_lines) + "\n", encoding="utf-8")
        db = sqlite3.connect(home / "state_5.sqlite")
        db.execute("CREATE TABLE threads (id TEXT, cwd TEXT, title TEXT, model TEXT, reasoning_effort TEXT, source TEXT,"
                   " updated_at INTEGER, archived INTEGER)")
        db.executemany("INSERT INTO threads VALUES (?,?,?,?,?,?,?,?)", [
            (ids["a"], "/w", "worker a", "m", "xhigh", "vscode", 1, 0),
            (ids["b"], "/w", "worker b", "m", "xhigh", "vscode", 1, 0),
            (ids["c"], "/w", "worker c", "m", "xhigh", "vscode", 1, 1),
            (ids["d"], "/w", "Guardian review", "m", None, '{"subagent":{"other":"guardian"}}', 1, 0),
            (ids["e"], "/w", "worker e", "m", "xhigh", "vscode", 1, 0),
            (ids["f"], "/w", "talk f", "m", "xhigh", "vscode", 1, 0)])
        db.commit(); db.close()
        env = {"HOME": td, "CODEX_HOME": str(home)}

        rows = scan(env, entries)
        got = {(r["thread"], r["noticed"]) for r in rows}
        ok("scan: an open thread whose start text keeps an old sentence (line breaks and double spaces read as one)",
           (ids["a"], False) in got)
        ok("scan: a thread started from the new text is left out", all(r["thread"] != ids["b"] for r in rows))
        ok("scan: an archived thread and a sub-agent (guardian) thread are left out",
           all(r["thread"] not in (ids["c"], ids["d"]) for r in rows))
        ok("scan: a thread already noticed is listed as noticed", (ids["e"], True) in got)
        ok("scan: an old sentence quoted later in a plain conversation is not a start text",
           all(r["thread"] != ids["f"] for r in rows))
        ok("harness text (hook / environment) before the start text is not read as the person's words",
           start_text(g_path) == old_start and list(user_texts(g_path))[0][2] == "queue")

        # a fake engine: a git repo whose board/board.py writes the given start text
        def engine(text_of_generator: str) -> Path:
            eng = Path(tempfile.mkdtemp(dir=td))
            (eng / "board").mkdir()
            (eng / "board" / "board.py").write_text(
                "def codex_handoff_text(root, role, rid, spec, f, **k):\n    return " + repr(text_of_generator) + "\n",
                encoding="utf-8")
            for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                                       "commit", "-qm", "engine: the start text changed"]):
                subprocess.run(["git", "-C", str(eng), *c], check=True, capture_output=True)
            return eng

        good = engine(new_start)
        still_old = engine(old_start + " new first. Open work goes on.")
        board = Path(td) / "board"
        (board / "events" / "p" / "t").mkdir(parents=True)
        (board / "events" / "p" / "t" / "20260101T000000Z--20260101T000000Z-claude-abc123.json").write_text(json.dumps(
            {"event_id": "20260101T000000Z-claude-abc123", "kind": "note", "actor": {"session_id": "s-1"},
             "summary": "the owner said: apply"}), encoding="utf-8")

        code, lines = check(ids["a"], good, env, str(board), "20260101T000000Z-claude-abc123", entries)
        ok("check: the engine here writes the new sentences, not the old, the commit is in HEAD → 0 with the after line",
           code == 0 and any("AFTER-LINE" in l for l in lines) and lines[0].startswith("✅"))
        ok("check: the approval record is read from the board and shown", any("the owner said: apply" in l for l in lines))
        code, lines = check(ids["a"], still_old, env, entries=entries)
        ok("check (foil): an engine that still writes an old sentence → 1, and the thread keeps its start text",
           code == 1 and any("起動文のとおり" in l for l in lines))
        bad_commit = dict(entry, commit="0000000000000000000000000000000000000000")
        code, _ = check(ids["a"], good, env, entries=(bad_commit,))
        ok("check (foil): a commit this machine does not have → 1", code == 1)
        code, lines = check(ids["a"], good, env, str(board), "20260101T000000Z-claude-ffffff", entries)
        ok("check (foil): an approval record that is not on the board → 1", code == 1 and any("見つからない" in l for l in lines))
        code, lines = check(ids["b"], good, env, entries=entries)
        ok("check: a thread with the new start text has nothing replaced → 0", code == 0 and "置き換わった文は無い" in lines[0])
        code, _ = check("01a00000-0000-7000-8000-0000000000ff", good, env, entries=entries)
        ok("check: a thread with no record → 1 (cannot check)", code == 1)

        facts = engine_facts(entry, good)
        text = notice_text(entry, facts, str(board), "20260101T000000Z-claude-abc123")
        ok("notice: carries the mark, both sentences verbatim, the commit subject and the check command",
           MARK.format(id="t-entry") in text and "Old one sentence. If open, stop." in text
           and "new first. Open work goes on." in text and "engine: the start text changed" in text and " check --record-board " in text)
        ok("notice: says it is not the person's words, asks for no wrap and no work, and to end the turn",
           "本人の発言ではありません" in text and "締めの依頼ではなく" in text and "この turn を終えて" in text)
        ok("notice: engine_ok is false for an engine that still writes the old sentence",
           engine_ok(facts) and not engine_ok(engine_facts(entry, still_old)))
        seen = []
        cli = Path(td) / "codex-fake"
        cli.write_text("#!/bin/sh\nexit 0\n"); cli.chmod(0o755)
        fake = {"env": {"CODEX_CLI_PATH": str(cli)}, "which": lambda _n: None}
        sent, _msg = send_notice(ids["a"], text, lambda cmd, **k: seen.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""), **fake)
        ok("send: one `codex queue --thread <id> --message <text>` with the text as one argument (no shell)",
           sent and seen == [[str(cli), "queue", "--thread", ids["a"], "--message", text]])
        refused, _msg = send_notice(ids["a"], text, lambda cmd, **k: subprocess.CompletedProcess(cmd, 2, "", "no thread"), **fake)
        ok("send (foil): a queue that exits non-zero reads as not sent", not refused)
        same, other = engine("a start text"), engine("a start text, changed")
        fp = generator_fingerprint(same) or "none"
        ok("fingerprint: one start text has one fingerprint wherever the engine is, a changed one has another",
           fp == generator_fingerprint(engine("a  start\ntext")) and fp != generator_fingerprint(other))
        ok("fingerprint (foil): a start text that changed after the ledger was last read is reported",
           fingerprint_lines(same, fp)[0] == 0 and fingerprint_lines(other, fp)[0] == 1)
    if (ENGINE_DEFAULT / "board" / "board.py").is_file():   # この repo だけの checkout (CI) は掲示板の道具を隣に持たない
        code, lines = fingerprint_lines(ENGINE_DEFAULT)
        ok("fingerprint: the board's start text is the one this ledger was last read against (" + " ".join(lines) + ")", code == 0)
    bad = [r for r in results if not r]
    print(f"{len(results) - len(bad)}/{len(results)} ok")
    return 1 if bad else 0


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("scan"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("fingerprint")
    p.add_argument("--engine", default=str(ENGINE_DEFAULT))
    for name in ("notice", "check"):
        p = sub.add_parser(name)
        p.add_argument("--thread", default="")
        p.add_argument("--record-board", default=None)
        p.add_argument("--record-event", default=None)
        p.add_argument("--engine", default=str(ENGINE_DEFAULT))
        if name == "notice":
            p.add_argument("--all", action="store_true")
            p.add_argument("--send", action="store_true")
            p.add_argument("--again", action="store_true", help="知らせ済みの thread にももう 1 度送る")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if a.cmd == "fingerprint":
        code, lines = fingerprint_lines(Path(a.engine))
        print("\n".join(lines))
        return code
    if a.cmd == "scan":
        rows = scan()
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
        else:
            for r in rows:
                print(f"{r['thread'][:8]} {'生きている' if r['live'] else '開いていない'} {r['entry']}"
                      f" {'知らせ済み' if r['noticed'] else '未通知'} 「{r['title']}」")
            print(f"{len(rows)} 件 (この機械だけ。 もう 1 台はその機械で scan)")
        return 0
    if a.cmd == "check":
        thread = ct.resolve(a.thread or os.environ.get("CODEX_THREAD_ID", "")) or (a.thread or os.environ.get("CODEX_THREAD_ID", ""))
        if not thread:
            print("⚠️ thread の id が無い (--thread か $CODEX_THREAD_ID)"); return 1
        code, lines = check(thread, Path(a.engine), None, a.record_board, a.record_event)
        print("\n".join(lines)); return code
    if a.cmd == "notice":
        targets = ([r["thread"] for r in scan() if a.again or not r["noticed"]] if a.all
                   else [ct.resolve(a.thread) or a.thread] if a.thread else [])
        if not targets:
            print("知らせる thread が無い (--thread <id> か --all)"); return 0 if a.all else 1
        rc = 0
        for thread in dict.fromkeys(targets):
            path, archived = rollout_path(thread)
            hits = replaced_in(start_text(path), REPLACED) if path else []
            if not hits or archived:
                print(f"⏭ {thread[:8]}: " + ("archive 済み" if archived else "起動文に置き換わった文が無い") + " = 送らない"); continue
            for entry in hits:
                if path and noticed(path, entry) and not a.again:
                    print(f"⏭ {thread[:8]} {entry['id']}: 知らせ済み (--again で送り直す)"); continue
                facts = engine_facts(entry, Path(a.engine))
                if not engine_ok(facts):
                    print(f"⛔ {thread[:8]} {entry['id']}: この機械の掲示板の道具が新しい文を書くと確かめられない = 送らない {facts}")
                    rc = 1; continue
                rec = record_event(a.record_board, a.record_event)
                if rec is not None and rec.get("missing"):
                    print(f"⛔ 承認の記録 {a.record_event} が {a.record_board} に無い = 送らない"); return 1
                text = notice_text(entry, facts, a.record_board, a.record_event)
                if not a.send:
                    print(f"(送らない) {thread[:8]} {entry['id']}:\n{ct.queue_hint(thread, text)}\n"); continue
                sent, msg = send_notice(thread, text)
                print(("✅ 送った" if sent else "⚠️ 送れなかった") + f" {thread[:8]} {entry['id']}: {msg}")
                rc = rc if sent else 1
        return rc
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
