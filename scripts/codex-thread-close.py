#!/usr/bin/env python3
"""codex-thread-close.py — 仕事を終えた Codex のチャット (thread) を、 wrap させてから archive する (指揮役が使う)。 判定 (list / check)・wrap の依頼・wrap の turn の待ち・archive・戻し (unarchive)。 --selftest。

Why: Claude の子 session は、 指揮役が「終えた」 と判定して wrap を頼み、 wrap の記録を確かめてから畳む
(conventions/multi-session-coordination.md#tidy-after-child-turn-ends、 照合 = child-wrap-check.py)。 Codex のチャットには
その道具が無く、 アプリの「最近の項目」 に済んだチャットが積もった (実測: 一覧に残っていたのは盲検の reviewer と試しの thread で、
起こした側はどれも受け取り済みだった)。 この道具は Claude 側の照合と同じ線を Codex の記録で引く。 規則の正本 =
conventions/multi-session-coordination.md#codex-thread-close。

照合 (thread ごと、 どれか 1 つでも当たれば残す = 理由を全部出す):
  - 動き: 最後の turn が進行中 (inProgress)・途中で止まった (interrupted / failed)、 または予約された message が残る
    (<CODEX_HOME>/queue_1.sqlite、 読めなければ「分からない」 として残す)。 書き手の lock (アプリが開いている) だけでは
    動いているとは数えない (アプリは開いた thread の lock を持ち続ける = 実測)。
  - 本人待ち: 最後の turn の最後の発言が問いの欄 (questions) を持つ・問いの形で終わる。 最初の依頼文の後に人の発言が
    ある thread (会話の窓) は、 最後の turn の終わりから GRACE 分 (既定 10、 env CODEX_THREAD_CLOSE_GRACE_MIN) 経つまで
    「本人と話している途中」 として残す (Claude 側の ANSWERED_GRACE_MIN と同じ値と同じ理由)。 別の窓が頼んだ締めの turn は
    本人の発言でないので飛ばし、 その前の turn の終わりから数える (短い `/wrap` は本人が打ったかもしれない = 飛ばさない)。
  - 掲示板: thread が自分で投稿した・claim した・宛先になった・本文で名指しされた依頼 (全 id か、 機械の中で一意な先頭 8 字)
    のうち、 受け取り (accept) も取り下げ (abandoned) もされていないもの。 今の担当が thread の claim に使った役 (role id)
    で、 閉じておらず誰も引き受けていない依頼 = 次の依頼 (残す)。 担当と状態は掲示板の reducer (ai-collaboration
    board/board_workflow.py、 隣に無ければ同じ遷移の写し) で読む = request の `assignee`、 assignee の handover で移り、
    release で引受待ちに戻る (reviewer の handover の `target` は担当でない)。 この thread が引き受けて手放した (release) 依頼は、
    開いた依頼にも次の依頼にも数えず注記に落とす = 手放しは畳むための引き継ぎで、 続きは別の窓が掲示板から取る (Claude の子の
    照合 child-wrap-check.py と同じ線)。 手放した後にこの thread がまた引き受けたか、 担当がこの thread の役に移されたら数える。
    自分が依頼元か検収役の依頼は、 手放しても数える。 本文に名が出ただけで、 担当・検収役・次に動く人の
    どれもこの thread でなく、 この thread が使った役でもない依頼は、 注記に落とす (まだ誰も引き受けていない依頼も。
    引き受けた窓を読めない依頼と、 掲示板が読めないときは残す)。 掲示板の root は --board-root か env CODEX_THREAD_CLOSE_BOARD_ROOTS
    (無ければ CHILD_WRAP_BOARD_ROOTS、 os.pathsep 区切り、 glob 可)。 層1 に既定は無い。
  - 作業 dir の種類:
      sealed = 封じた盲検の sandbox (cwd の AGENTS.md の頭が「# Isolated」)。 wrap は頼まない = sandbox の規則が返送の後に
        公開層へ触ることを禁じ、 知見の回収は起こした側の `make-review-sandbox.py collect` と締めの
        `codex-wrap-inventory.py` が持つ (ai-collaboration conventions/cold-eyes-isolation.md#collect-everything-written)。
        代わりに sandbox の台帳が「回収済みで回収の後に変わっていない」 か「閉じた」 ことを求める。
      gone = 作業 dir がもう無い (試しの thread を片づけた後など)。 wrap はできない (turn が走る場所が無い)。 掲示板の
        受け取り済みの依頼に結び付くか、 指揮役が --evidence で完了の根拠を渡すことを求める。
      work = それ以外。 wrap の記録 (wrap skill の型つきの入力か `$wrap` / 「wrap skill」 の依頼文で始まって終わった turn) を
        求め、 その turn の後にこの thread が file を変えた・commit / push した分は wrap されていないと数える。 掲示板の
        受け取り済みの依頼に結び付かない thread (本人が直に開いた窓など) は、 指揮役が --evidence で完了の根拠を渡す
        (題・idle・最後の一言だけでは完了と数えない)。
  - git: この thread が変えた file を含む repo と cwd の repo で、 thread の変えた file が commit されていない・upstream に
    push されていない commit がある。 共有の作業木では別の窓も同じ file を書くので、 今の差分の足した行・消した行に、
    この thread が書いた行が無く、 file がこの thread の turn の間に変わってもいなければ、 注記に落とす (行で読めない変更は残す)。
    この thread が書いたかもしれない shell の命令を 1 つでも走らせていれば (終了時の検査の reading_command で読むだけと
    言えない命令。 その判定が無ければ命令の全部)、 注記に落とす 2 つの形を使わない = shell で書いた行は記録に残らず、
    後に別の窓が同じ file を書くと時刻でも見えない。
    turn の間に変わった file も、 終了時の Git の検査 (codex/hooks/session_touch.py) がその後に「この thread の道具の時間に
    書かれていない」 と名を記録していれば、 注記に落とす。
見ないもの: 本人が別の機械で話している途中か (この機械の記録だけを読む)、 別の機械の Codex の thread。 依頼が受け取られた
  ことと仕事が本当に済んだことの差 (受け取りは依頼元の判断)。

subcommand:
  list [--board-root R]... [--all] [--json]   archive されていない対話の thread (アプリの一覧に出る種類) を 1 行ずつ判定
  parent PARENT [--board-root R]... [--json]   親が起票し受理された作業子を読み直す。通知・wrap・archive は行わない
  check THREAD [--board-root R]... [--evidence TEXT] [--json]   1 つを詳しく
  wrap THREAD [THREAD ...] [--board-root R]... [--evidence TEXT] [--writer daemon|app] [--model M] [--effort E]
      照合の残す理由が「wrap の記録が無い」 だけのときに wrap を頼む (窓をいくつでも。 残す窓があっても、 ほかの窓には頼む)。
      締めはこの 1 行で頼み、 依頼文を手で書かない (実測: 手で写した文が空白 1 つ違い、 済んだ締めが記録と読まれなかった)。 既定 = 共有の Codex daemon で wrap skill を型つきの
      入力で渡す turn を始める (アプリを前に出さない。 アプリがその thread を持っていれば `codex queue` で予約し、 アプリが
      次の turn として走らせる)。 --writer app = 予約してアプリに開かせる。 頼んだ時刻を台帳に書き、 待つ 1 行を出す。
      --model / --effort = wrap の turn の model・effort (turn/start が、 その turn から後を上書きする。 規則が wrap に別の
      model を決めていれば渡す = 物理の model で働いた thread も締めは安い model で)。 予約の経路は文しか渡せないので、
      指定があれば送らずに止める (アプリで閉じて daemon で頼み直すか、 アプリで model を選んで指定なしで予約する)。
      台帳に指定した値を残す (確かめた値ではない = 走った model は thread の記録で読む)。
      --retry-held TURN = 同じ窓の子側判定の拒否を新しく照合し、一度だけ再試行する。
      --prepare-desktop = 正式なモデル付き Desktop 送信を予約し、発信せず引数を出す。
  hold THREAD --turn TURN   明示保留を同じ窓の締めターンに結び付けて記録する。
  wait THREAD [--timeout SEC] [--board-root R]...   wrap の依頼の後の turn が終わるまで待ち (daemon が書き手なら手放すまで)、
      照合を出す。 Bash の run_in_background で出す (終わりが指揮役の turn を始める)。
  tell [--board-root R]... [--fallback THREAD] [--dry-run]   Codex の窓が頼んだ締め (この道具の wrap と、 アプリの道具で送った締めの
      依頼の両方) のうち、 turn が終わったものを、 頼んだ窓へ `codex queue` の 1 行で知らせる (照合の結果と次の 1 手つき)。 15 分たっても
      終わらない締めは、 遅れていると 1 回知らせる。 残す理由が「最後の応答から N 分」 の時計だけなら、 その時刻を過ぎてから知らせる。
      頼んだ窓の外から定期に回す = Codex の窓は、 自分の turn が終わった後は自分の背景の作業では起きない (実測: 待ちが時間切れになった
      後、 締めの済んだ窓が、 本人に言われるまで開いたままだった)。 頼んだ窓が閉じていれば --fallback の窓 (後を継いだ指揮役) へ。
      終わりを知らせて 1 時間たっても閉じていなければ、 もう 1 回だけ知らせる。
  wraps [--by THREAD] [--board-root R]... [--json]   頼んで、 まだ閉じていない締めの一覧 = 状態・担当 (頼んだ窓)・次の 1 手・期限。 閉じたのを
      読み戻すまで残る (頼んでから 3 日の分)。 この道具の文を手で `codex queue` に入れた締めも、 担当の分からない行として載る (予約は送り手を運ばない。
      知らせは --fallback の窓へ)。 この機械の記録だけを読む = 別の窓の見張り (tell を回すもの) が止まっていても、 頼んだ窓が自分の点呼で引ける。
  reassign THREAD [--to WINDOW] [--board-root R]...   一覧に残る締めの担当を、 別の窓 (完全な id、 Codex か Claude。 無ければ打った窓) に移す。
      締めを頼んだ窓を閉じる前に、 後を見る窓へ渡す口 = 移した後は一覧も tell もその窓を担当と読む。 台帳に 1 行足すだけで、 相手の窓には
      何も送らない (次の 1 手を出すので、 頼むなら message で伝える)。
  archive THREAD [--board-root R]... [--evidence TEXT]   照合が通ったときだけ使い捨ての app-server の thread/archive を呼び
      (model は呼ばない)、 状態 DB で archived を確かめ、 台帳に書いて戻す 1 行を出す。 通らなければ理由を出して止める (exit 1)。
      アプリか daemon がその thread を開いている (書き手の lock) ときも止める = 開いている書き手は古い rollout の場所を持った
      ままになる。 実測: archive は状態 DB の印と rollout の archived_sessions/ への移動で、 開いているアプリの「最近の項目」
      には、 アプリが一覧を引き直すまで残る (アプリの一覧は状態 DB から引く。 外の process の archive はアプリに知らせが行かない)。
      残って見える項目を開くと thread/resume が「archived なので先に unarchive」 と断る (中身は壊れない)。
  unarchive THREAD   thread/unarchive (戻す)。 Codex の CLI の `codex unarchive <id>` も同じく戻す。
台帳 = env CODEX_THREAD_CLOSE_LOG か ~/.claude/state/codex-thread-close.jsonl (wrap の依頼・archive・戻しの時刻と根拠)。
状態 DB・queue・lock の配置は Codex の未文書の手元の layout = 読めなければ「分からない」 として残す側に倒す。 状態 DB は
WAL の -wal/-shm が片づいた後 (書き手が全部閉じた時) は読み取り専用で開けない (実測、 アプリは動いたまま) = その時の
開き方 (作らない読み書きの接続 + query_only) は共通の reader (lib/codex_threads.py の _connect) が持ち、 ここはそれを呼ぶだけ。
"""
from __future__ import annotations

import argparse
import ast
import hashlib
from collections.abc import Callable
import datetime as _dt
from contextlib import contextmanager
import glob
import importlib.util
import json
import os
import re
import secrets
import shlex
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
try:
    import codex_threads as ct  # noqa: E402
except Exception:  # pragma: no cover - partial checkout
    ct = None

import close_settlement

RULE = "conventions/multi-session-coordination.md#codex-thread-close"
INTERACTIVE = {"vscode", "cli", "appServer"}
DEFAULT_GRACE_MIN = 10.0  # the same owner ruling as child-wrap-check.py DEFAULT_ANSWERED_GRACE_MIN (2026-11-04)
WRAP_TEXT = ("$wrap — wrap skill で仕上げてください (この thread で得た知見・手順・script を上の層の正本へ移し、 正本・参照・SESSION を"
             " 整え、 repo ごとに commit + push して、 移した先を報告)。 依頼元 = 指揮役 (codex-thread-close.py)。"
             " 起動時のモデル指定は依頼作業に適用します。このターンは締めの依頼です。"
             " 掲示板で引き受けた作業は受領と残る担当を照合してください。"
             " 締めに適用されるモデルと effort を、このターンの実行記録で確かめてから進めてください。")
RETRY_PROMPT_PREFIX = WRAP_TEXT + "\n締めの再試行照合ID "
RETRY_TOKEN = re.compile(r"[0-9a-f]{32}")
# A thread that archives itself at the end of its wrap-close turn never finishes that turn (the archive cuts it =
# measured: three windows archived themselves and each read "no wrap record"). Just before archiving it posts a board
# note headed this way on its request; that note is its wrap record (conventions/closing-sweep.md#wrap-close).
WRAP_NOTE_HEAD = "締めの記録:"
WRAP_RX = re.compile(r"[$/]?wrap(?:\s+(?:please|してください|お願いします)[。.!！]?)?", re.I)  # the whole message only
# Work only a wrap does: a turn whose board check reported open work (exit 3) counts as a wrap only with one of these.
WRAP_WORK_RX = re.compile(r"codex-wrap-inventory|session-scripts-report|session-reply-knowledge-report"
                          r"|\bgit\b[^\n|;&]*\b(?:commit|push)\b|締めの記録:")
# Board work after a wrap is work the wrap did not cover (reading the board and posting a note are not).
BOARD_WORK_RX = re.compile(r"\bboard\.py\s+(?:claim|submit|accept|revise|update|handover|pickup)\b")
GIT_WRITE_RX = re.compile(r"\bgit\b[^\n|;&]*\b(?:commit|push|merge|rebase|cherry-pick|reset|revert)\b")
QUESTION_TAIL = re.compile(r"[?？]\s*$|(?:ますか|でしょうか|ませんか|どうしますか|いかがですか|よいですか|いいですか)[。．]?\s*$"
                           r"|(?:ください|下さい|お願いします)[。．]?\s*$")
URL_OR_CODE = re.compile(r"`[^`]*`|https?://\S+|\[[^\]]*\]\([^)]*\)")
SEALED_HEAD = re.compile(r"^#\s*Isolated\b")
CLOSED_BOARD = {"accepted", "abandoned"}
ROLE_PREFIXES = ("role-", "resident-")  # the board's role ids (board_workflow.ROLE_PREFIXES)
NATIVE_ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
NATIVE_IN_LABEL = re.compile(rf"(?<![0-9a-z-])({NATIVE_ID})(?![0-9a-z-])")
SHORT_IN_LABEL = re.compile(r"(?<![0-9a-zA-Z-])([0-9a-f]{8})(?![0-9a-zA-Z-])")
REQUEST_ID = re.compile(r"\d{8}T\d{6}Z-[a-z0-9][a-z0-9-]{5,63}")
APP_DELEGATION = re.compile(
    rf"<codex_delegation>\n  <source_thread_id>({NATIVE_ID})</source_thread_id>\n"
    r"  <input>(.*?)</input>\n</codex_delegation>\s*\Z", re.S,
)


# ---------------------------------------------------------------- small helpers

def now_ts() -> float:
    return float(os.environ.get("CODEX_THREAD_CLOSE_NOW") or time.time())


def iso(ts) -> str:
    if not ts:
        return "?"
    return _dt.datetime.fromtimestamp(float(ts)).astimezone().strftime("%m-%d %H:%M")


TELL_DAYS = 3  # cmd_tell looks at wraps asked for in these days
TELL_LATE_S = 15 * 60  # a wrap not ended after this is reported once as late
TELL_AGAIN_S = 60 * 60  # a wrap whose end was reported and whose thread is still open after this is reported once more


def grace_min() -> float:
    try:
        return float(os.environ.get("CODEX_THREAD_CLOSE_GRACE_MIN", DEFAULT_GRACE_MIN))
    except ValueError:
        return DEFAULT_GRACE_MIN


def ledger_path() -> Path:
    return Path(os.environ.get("CODEX_THREAD_CLOSE_LOG") or Path.home() / ".claude/state/codex-thread-close.jsonl")


def ledger_append(rec: dict) -> None:
    p = ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {"at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"), **rec}
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if rec.get("event") in {"wrap_retry_reserved", "wrap_hold"} or rec.get("received_turn"):
            f.flush()
            os.fsync(f.fileno())


def ledger_records(tid: str) -> list[dict]:
    p = ledger_path()
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("thread") == tid:
                out.append(r)
    return out


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(x.get("text", "") for x in content if isinstance(x, dict) and isinstance(x.get("text"), str))


def retry_prompt_token(prompt: str) -> str | None:
    if prompt.startswith(RETRY_PROMPT_PREFIX):
        token = prompt[len(RETRY_PROMPT_PREFIX):]
        if RETRY_TOKEN.fullmatch(token):
            return token
    return None


def is_wrap_input(item: dict) -> bool:
    """A user message that asks for the wrap skill: the typed skill input, or the request text naming it."""
    content = item.get("content")
    if isinstance(content, list) and any(isinstance(x, dict) and x.get("type") == "skill" and x.get("name") == "wrap"
                                         for x in content):
        return True
    text = text_of(content).strip()
    # A conductor that types the wrap request by hand may space it differently (measured: one space less, and two
    # finished wraps were not counted); a different word is still not the request.
    return (re.sub(r"\s+", "", text) == re.sub(r"\s+", "", WRAP_TEXT) or bool(WRAP_RX.fullmatch(text))
            or retry_prompt_token(text) is not None)


def asked_by_parent(turn: dict, index: int, delegated) -> bool:
    """Whether another window's wrap request started this turn: an app delivery whose sender was verified, or this
    tool's own text as the turn's only message. A short `/wrap` may be the person's, so it is not one."""
    users = [it for it in turn.get("items") or [] if it.get("type") == "userMessage"]
    texts = ["".join(text_of(it.get("content")).split()) for it in users]
    return index in (delegated or {}) and not users or len(texts) == 1 and (
        texts[0] == "".join(WRAP_TEXT.split()) or retry_prompt_token(text_of(users[0].get("content")).strip()) is not None)


def wrap_delegation(item: dict) -> tuple[str, str] | None:
    """Extract only the app's delivery item, with a wrap request at the start of its input."""
    if (item.get("type"), item.get("namespace"), item.get("name")) != (
        "functionCallOutput", "codex_app", "send_message_to_thread"
    ):
        return None
    output = item.get("output")
    if isinstance(output, dict):
        if output.get("truncated"):
            return None
        output = output.get("text")
    match = APP_DELEGATION.fullmatch(output) if isinstance(output, str) else None
    if not match:
        return None
    source, prompt = match.groups()
    if not re.match(r"^\s*(?:[$/]wrap\b|wrap\s*skill\b|skill\s*=\s*wrap\b)", prompt, re.I):
        return None
    return source, prompt


def app_wrap_sent(sent: dict, tid: str, prompt: str, received_ms: float) -> bool:
    if (sent.get("type"), sent.get("server"), sent.get("tool"), sent.get("status")) != (
        "mcpToolCall", "codex_app", "send_message_to_thread", "completed"
    ):
        return False
    args = sent.get("arguments")
    result = sent.get("result")
    started, completed = sent.get("startedAtMs"), sent.get("completedAtMs")
    return (isinstance(args, dict) and args.get("threadId") == tid and args.get("prompt") == prompt
            and isinstance(result, dict) and not result.get("isError") and not sent.get("error")
            and isinstance(started, (int, float)) and isinstance(completed, (int, float))
            and started <= completed <= received_ms + 1000)


def verified_wrap_turns(tid: str, thread: dict, reader) -> dict[int, set[str]]:
    """Keep the exact inbound prompts attested by successful sends addressed to this thread."""
    verified = {}
    sources = {}
    for index, turn in enumerate(thread.get("turns") or []):
        started = turn.get("startedAt")
        if not isinstance(started, (int, float)):
            continue
        for item in turn.get("items") or []:
            delivery = wrap_delegation(item)
            if not delivery:
                continue
            source, prompt = delivery
            if source == tid:
                continue
            if source not in sources:
                try:
                    sources[source] = reader(source)
                except (OSError, RuntimeError, TimeoutError, ValueError):
                    sources[source] = {}
            received_ms = item.get("startedAtMs")
            if not isinstance(received_ms, (int, float)):
                received_ms = started * 1000
            if any(app_wrap_sent(sent, tid, prompt, received_ms)
                   for outgoing in sources[source].get("turns") or []
                   for sent in outgoing.get("items") or []):
                verified.setdefault(index, set()).add(prompt)
    return verified


def board_engine_path() -> Path:
    return Path(os.environ.get("AI_COLLABORATION_DIR") or HERE.parents[1] / "ai-collaboration") / "board/board.py"


def wrap_gate_command(item, tid):
    """Read exact board argv and the typed process result, independent of stdout and agent prose."""
    if item.get("type") != "commandExecution" or not isinstance(item.get("command"), str):
        return None
    try:
        words = shlex.split(item["command"])
        if (len(words) == 3 and Path(words[0]).name in {"zsh", "bash", "sh"}
                and words[1] in {"-c", "-lc"}):
            words = shlex.split(words[2])
    except ValueError:
        return None
    if not words or not re.fullmatch(r"python3(?:\.\d+)?", Path(words.pop(0)).name):
        return None
    if words[:1] == ["-B"]:
        words.pop(0)
    if (len(words) < 2 or Path(words[0]).expanduser().resolve() != board_engine_path().resolve()
            or words[1] != "show" or "--wrap-ready" not in words[2:]):
        return None

    options, flags = {}, set()
    args = iter(words[2:])
    for token in args:
        if token in {"--sync", "--wrap-ready"} and token not in flags:
            flags.add(token)
        elif token in {"--root", "--agent", "--session", "--request"} and token not in options:
            value = next(args, "")
            if not value or value.startswith("-"):
                return "unverified", None
            options[token] = value
        else:
            return "unverified", None
    root, role, request = (options.get(k, "") for k in ("--root", "--session", "--request"))
    if (flags != {"--sync", "--wrap-ready"} or options.get("--agent") != "codex"
            or not Path(root).expanduser().is_absolute() or not REQUEST_ID.fullmatch(request)
            or not (role == tid or re.fullmatch(r"(?:role|resident)-[a-z0-9][a-z0-9._-]*", role))):
        return "unverified", None
    gate = {"root": str(Path(root).expanduser().resolve()), "role": role, "request": request}
    code = item.get("exitCode")
    if type(code) is not int or item.get("status") not in {"completed", "failed"}:
        return "unverified", gate
    if code == 3:
        return "open", gate   # read, and work remains: the wrap goes on, the closing waits (CONTRACT.md#codex-worker-wrap-readiness)
    return ("passed" if code == 0 and item["status"] == "completed" else "failed"), gate


def wrap_gate(turn, tid):
    """The turn's board checks. A later check of the same request replaces an earlier one; checks of several requests
    (a window holding two) must all be on one board and role, and the turn passes only when every request passed,
    fails when one failed, and is open when one was open and none failed. The gate returned is the last one checked,
    with the other requests listed (measured: a window that checked both of its requests could never pass)."""
    results = [result for item in (turn.get("items") or []) if (result := wrap_gate_command(item, tid))]
    if not results:
        return "missing", None
    if any(gate is None for _, gate in results) or len({(g["root"], g["role"]) for _, g in results}) != 1:
        return "unverified", None
    latest = {}
    for status, gate in results:
        latest[gate["request"]] = status
    status = next(s for s in ("unverified", "failed", "open", "passed") if s in latest.values())
    gate = dict(results[-1][1])
    if len(latest) > 1:
        gate["requests"] = sorted(latest)
    return status, gate


def wrap_work_done(turn) -> bool:
    return any(item.get("type") == "fileChange"
               or (item.get("type") == "commandExecution" and WRAP_WORK_RX.search(item.get("command") or ""))
               for item in turn.get("items") or [])


def possible_app_wrap(item):
    if wrap_delegation(item):
        return True
    output = item.get("output")
    return ((item.get("type"), item.get("namespace"), item.get("name"))
            == ("functionCallOutput", "codex_app", "send_message_to_thread")
            and isinstance(output, dict) and output.get("truncated") is True)


def wrap_attempts(turns, tid, delegated, records):
    holds = {item.get("turn") for item in records if item.get("event") == "wrap_hold"}
    attempts = []
    for index, turn in enumerate(turns):
        items = turn.get("items") or []
        user = [it for it in items if it.get("type") == "userMessage"]
        trusted = index in delegated or any(is_wrap_input(it) for it in user)
        if not trusted and not any(possible_app_wrap(it) for it in items):
            continue
        gate_status, gate = wrap_gate(turn, tid) if trusted else ("unverified", None)
        if gate_status == "open" and not wrap_work_done(turn):
            continue   # the check answered and the turn stopped there: no wrap was done (an older launch text)
        if (gate_status == "failed" and not wrap_work_done(turn) and index not in delegated
                and [text_of(it.get("content")).strip().lower() for it in user] == ["wrap"]):
            continue   # the person's bare `wrap`, stopped by an older check before any wrap work: nothing to retry
        turn_id = turn.get("id")
        attempts.append({"index": index, "turn": turn_id, "trusted": trusted,
                         "gate_status": gate_status, "gate": gate, "held": turn_id in holds,
                         "completed": turn.get("status") == "completed" and not turn_running(turn)})
    return attempts


def newer_turns(turns, after):
    if not isinstance(after, str) or not re.fullmatch(NATIVE_ID, after):
        return []
    positions = [index for index, turn in enumerate(turns) if turn.get("id") == after]
    return turns[positions[0] + 1:] if len(positions) == 1 else []


def retry_receipts(turns, attempts, delegated, reservation, records):
    """The exact dispatched prompt and an unseen native turn establish receipt and order."""
    token = reservation.get("nonce")
    after = reservation.get("after")
    original = reservation.get("turn")
    if not isinstance(token, str) or not RETRY_TOKEN.fullmatch(token):
        return []
    writer = reservation.get("writer")
    confirmed = None
    if writer == "daemon":
        sends = [r for r in records
                 if r.get("event") == "wrap_asked" and r.get("writer") == "daemon"
                 and r.get("thread") == reservation.get("thread") and r.get("retry_of") == original
                 and r.get("nonce") == token]
        if len(sends) != 1:
            return []
        confirmed = sends[0].get("received_turn")
        if not isinstance(confirmed, str) or not re.fullmatch(NATIVE_ID, confirmed):
            return []
    elif writer != "desktop":
        return []
    prompt = RETRY_PROMPT_PREFIX + token
    later = newer_turns(turns, after)
    matching_ids = {turn.get("id") for turn in later}
    failed = [a for a in attempts if a["turn"] == original and a["gate_status"] == "failed"
              and a["gate"] == reservation.get("gate")]
    if len(failed) != 1 or original in matching_ids:
        return []
    receipts = []
    for attempt in attempts:
        turn_id = attempt["turn"]
        if (turn_id not in matching_ids or not isinstance(turn_id, str) or not re.fullmatch(NATIVE_ID, turn_id)
                or sum(turn.get("id") == turn_id for turn in turns) != 1):
            continue
        index = attempt["index"]
        if writer == "desktop":
            received = prompt in delegated.get(index, ())
        else:
            received = turn_id == confirmed and any(
                item.get("type") == "userMessage" and text_of(item.get("content")) == prompt
                for item in turns[index].get("items") or ())
        if received:
            receipts.append(attempt)
    return receipts


COMPLETION_READBACK = "native-wrap-completion/v1"


def successful_command(item, script):
    """Restrict native execution evidence to a single successful invocation of the installed script."""
    if (item.get('type') != 'commandExecution' or type(item.get('exitCode')) is not int
            or item['exitCode'] != 0 or item.get('status') != 'completed'):
        return []
    try:
        words = shlex.split(item.get('command') or '')
        if len(words) == 3 and Path(words[0]).name in ('bash','zsh','sh') and words[1] in ('-lc','-c'):
            words = shlex.split(words[2])
        if len(words) < 2 or not re.fullmatch(r'python3(?:\.\d+)?',Path(words[0]).name):
            return []
        words = words[1:]
        if words[:1] == ['-B']:
            words = words[1:]
        if not words or Path(words[0]).expanduser().resolve() != script.resolve():
            return []
        if any(w in (';', '&&', '||', '|', '&', '>', '>>', '<') for w in words):
            return []
        return words[1:]
    except (OSError, ValueError):
        return []


def verified_completed_wrap(tid, thread, records, entries, delegated, read_source):
    """Verify a new parent's readback of already-completed native work, without writing a retry reservation."""
    if any(r.get('event') in ('wrap_hold','wrap_retry_reserved') for r in records):
        return None
    turns = thread.get('turns') or []
    attempts = wrap_attempts(turns,tid,delegated,records)
    failed = [a for a in attempts if a['gate_status']=='failed']
    if not failed or attempts[-1]['index'] != len(turns)-1:
        return None
    success = attempts[-1]
    gate = success['gate']
    if (not gate or success['gate_status'] != 'passed' or not success['completed']
            or any(i.get('type')=='userMessage' for i in turns[-1].get('items',[]))
            or any(not a['trusted'] or not a['completed'] or a['held'] or a['gate'] != gate
                   for a in attempts if a['index'] >= failed[0]['index'])
            or any(a['gate_status'] != 'failed' for a in attempts[:-1] if a['index'] >= failed[0]['index'])):
        return None
    ids = [a['turn'] for a in failed] + [success['turn']]
    if any(not isinstance(k,str) or not re.fullmatch(NATIVE_ID,k)
           or sum(t.get('id')==k for t in turns)!=1 for k in ids):
        return None
    root = Path(gate['root'])
    scoped = [e for e in entries if Path(e['root']).resolve()==root]
    if not scoped or any(not e.get('complete',True) for e in scoped):
        return None
    tag = [COMPLETION_READBACK,tid,gate['request']]
    matches = [(entry,e) for entry in scoped for e in entry['events']
               if e.get('kind')=='note' and (e.get('references') or [])[:3]==tag]
    if len(matches)!=1:
        return None
    entry, ack = matches[0]
    refs = ack['references']
    if refs[:3+len(ids)] != [*tag,*ids] or len(refs)!=5+len(ids):
        return None
    report_id, delivery = refs[-2:]
    if not re.fullmatch(r'[A-Za-z0-9._-]+@[0-9a-f]{40}',delivery) or ack.get('reply_to')!=report_id:
        return None
    try:
        if json.loads((root/'board.json').read_text())['audience']!='owner':
            return None
        reducer=board_reducer()
        if not reducer:
            return None
        now = _dt.datetime.fromtimestamp(now_ts(),_dt.timezone.utc)
        operations=reducer(entry['events'],now)
        original=[(group,e) for group in scoped for e in group['events']
                  if e.get('kind')=='request' and e.get('event_id')==gate['request']]
        reports=[e for e in entry['events'] if e.get('event_id')==report_id]
        if len(original)!=1 or len(reports)!=1 or operations['errors'] or operations['status']!='accepted':
            return None
        group, req = original[0]
        state=reducer(group['events'],now)
        parent=req['actor']
        report=reports[0]
        host='codex@'+socket.gethostname().split('.')[0]
        def address(e, sid):
            a=e.get('actor') or {}
            return (a.get('agent'),a.get('instance'),a.get('session_id'))==('codex',host,sid)
        def readback_contested(e):
            if set(e.get('supersedes') or []).intersection((ack['event_id'],report_id)):
                return True
            citations=e.get('references') or []
            if citations[:2]==[COMPLETION_READBACK+'/withdraw',tid] and any(v in citations[2:] for v in (ack['event_id'],report_id)):
                return True
            if e.get('reply_to')!=ack['event_id']:
                return False
            return not (e.get('kind')=='note' and e.get('source_policy')=='ordinary' and address(e,parent['session_id'])
                        and e.get('request_id')==ack.get('request_id') and e.get('thread_id')==ack.get('thread_id')
                        and e.get('project')==ack.get('project') and not e.get('touches') and not e.get('details')
                        and citations==[COMPLETION_READBACK+'/status',tid,ack['event_id']])
        if (state['errors'] or state['status']!='accepted' or req.get('source_policy')!='ordinary'
                or state['assigned_to']!={'agent':'codex','session_id':gate['role']}
                or not state['claim'] or not address(state['claim'],gate['role'])
                or (state['claim']['actor'].get('task') or '').split()[:1]!=[tid]
                or not re.fullmatch(NATIVE_ID,parent.get('session_id') or '') or parent['session_id']==tid
                or not address(req,parent['session_id']) or not address(ack,parent['session_id'])
                or operations['request'].get('project')!=req.get('project') or operations['request'].get('source_policy')!='ordinary'
                or not address(operations['submission'] or {},parent['session_id'])
                or operations['review'].get('reply_to')!=operations['submission']['event_id']
                or report.get('kind')!='note' or not address(report,tid)
                or any(e.get('source_policy')!='ordinary' or e.get('request_id')!=operations['request']['event_id']
                       or e.get('thread_id')!=operations['request']['thread_id'] or e.get('project')!=operations['request']['project']
                       or e.get('touches') or e.get('details') or e.get('supersedes') for e in (report,ack))
                or delivery not in (report.get('references') or []) or state['review']['event_id'] not in (report.get('references') or [])
                or any(readback_contested(e) for b in scoped for e in b['events'])):
            return None
        turn=turns[-1]
        completed=turn['completedAt']
        start=turn['startedAt']
        if not start <= _dt.datetime.fromisoformat(report['created_at'].replace('Z','+00:00')).timestamp() <= completed:
            return None
        if _dt.datetime.fromisoformat(ack['created_at'].replace('Z','+00:00')).timestamp() <= completed:
            return None
        source=read_source(parent['session_id'])
        def send_for(a, after):
            t=turns[a['index']]
            received=[(i,wrap_delegation(i)) for i in t['items'] if wrap_delegation(i)]
            if len(received)!=1:return None
            item,(sender,prompt)=received[0]
            if sender!=parent['session_id'] or prompt not in delegated.get(a['index'],()):
                return None
            received_ms=item.get('startedAtMs') or t['startedAt']*1000
            calls=[i for t0 in source['turns'] for i in t0.get('items') or []
                   if i.get('type')=='mcpToolCall' and i.get('server')=='codex_app' and i.get('tool')=='send_message_to_thread'
                   and (i.get('arguments') or {}).get('threadId')==tid and (i.get('arguments') or {}).get('prompt')==prompt]
            if len(calls)!=1 or not app_wrap_sent(calls[0],tid,prompt,received_ms) or calls[0]['startedAtMs']<=after*1000:
                return None
            return calls[0]['arguments']
        previous=0
        for a in [*failed,success]:
            sent=send_for(a,previous)
            if not sent:return None
            previous=turns[a['index']]['completedAt']
        model=sent.get('model') or ''
        if not re.fullmatch(r'gpt-[0-9]+(?:\.[0-9]+)*-sol',model) or sent.get('thinking')!='xhigh':
            return None
        model_args=['check-self','--model',model,'--effort','xhigh']
        checked=[j for j,i in enumerate(turn['items'])
                 if successful_command(i,HERE/'codex-app-launch.py')==model_args]
        gates=[(j,value) for j,i in enumerate(turn['items']) if (value:=wrap_gate_command(i,tid))]
        if not gates or any(value!=('passed',gate) for _,value in gates):
            return None
        published=[]
        for j,i in enumerate(turn['items']):
            args=successful_command(i,board_engine_path())
            if (args[:1]!=['note'] or 'posted '+report_id not in (i.get('aggregatedOutput') or '').splitlines()):
                continue
            exact={'--root':str(root),'--agent':'codex','--session':tid,'--request':report['request_id'],'--policy':'ordinary'}
            if all(args.count(k)==1 and args[args.index(k)+1:args.index(k)+2]==[v] for k,v in exact.items()):
                published.append(j)
        if not checked or len(published)!=1 or not gates[0][0]<checked[0]<published[0]:
            return None
        repo_name, sha = delivery.split('@')
        cwd=Path(thread.get('cwd') or '')
        repo=Path(close_settlement.git(cwd,'rev-parse','--show-toplevel').strip())
        if repo.name!=repo_name:
            return None
        # A checked-out verification worktree may be detached. Verify the named delivery
        # in the live publication branch without claiming this checkout has an upstream.
        advertised=close_settlement.git(repo,'ls-remote','--exit-code','--refs','origin','refs/heads/main').strip().split('\t')
        if len(advertised)!=2 or not re.fullmatch(r'[0-9a-f]{40}',advertised[0]) or advertised[1]!='refs/heads/main':
            return None
        close_settlement.git(repo,'merge-base','--is-ancestor',sha,advertised[0])
        trailers=close_settlement.git(repo,'show','-s','--format=%B',sha).splitlines()
        if any(trailers.count(line)!=1 for line in ('Agent-Session: codex:'+tid,'Agent-Model: '+model,'Agent-Effort: xhigh')):
            return None
        return {'failed_turns':ids[:-1],'completed_turn':ids[-1],'gate':gate,'report':report_id,
                'parent_confirmation':ack['event_id'],'delivery':delivery}
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, TimeoutError, subprocess.SubprocessError):
        return None


def wrap_barrier(turns, attempts, delegated, records, completed_readback=None):
    holds = [record for record in records if record.get("event") == "wrap_hold"]
    if holds:
        return "held", next((attempt for attempt in attempts if attempt["held"]), None)
    recovered = []
    for index, reservation in enumerate(records):
        if reservation.get("event") != "wrap_retry_reserved":
            continue
        receipts = retry_receipts(turns, attempts, delegated, reservation, records[index + 1:])
        if len(receipts) != 1:
            return "retry_pending", None
        receipt = receipts[0]
        if (not receipt["trusted"] or not receipt["completed"] or receipt["held"]
                or receipt["gate_status"] not in ("passed", "open") or receipt["gate"] != reservation.get("gate")):
            return "retry_pending", receipt
        recovered.append(receipt)

    for attempt in attempts:
        if (completed_readback and attempt["turn"] in completed_readback["failed_turns"]
                and attempt["gate"] == completed_readback["gate"]):
            continue
        if (attempt["gate_status"] == "failed"
                and not any(later["index"] > attempt["index"] and later["gate"] == attempt["gate"]
                            for later in recovered)):
            return "gate_failed", attempt
    return None, None


def unwrapped_work(item) -> bool:
    """Work after a wrap that the wrap did not cover: a file change, a commit or push, or moving a request on the board
    (claiming, submitting, reviewing). Others' receipts are not this thread's work (no second wrap for them)."""
    command = item.get("command") or "" if item.get("type") == "commandExecution" else None
    return item.get("type") == "fileChange" or (command is not None and bool(GIT_WRITE_RX.search(command)
                                                                             or BOARD_WORK_RX.search(command)))


def turn_running(turn: dict) -> bool:
    """Whether a turn has not ended. Measured: read through another app-server, a turn still running shows
    status=interrupted with no completedAt (the rollout has no end event yet), and becomes completed with a completedAt
    once it ends. So the end is the completedAt, not the status word."""
    if not turn:
        return False
    return turn.get("status") == "inProgress" or not turn.get("completedAt")


def asks_owner(msg: dict | None) -> str | None:
    """Why the final agent message waits on the owner, or None."""
    if not msg:
        return None
    if msg.get("questions"):
        return "最後の発言が問いの欄 (questions) を持つ"
    text = URL_OR_CODE.sub("", msg.get("text") or "").strip()
    tail = [ln.strip() for ln in text.splitlines() if ln.strip()][-2:]
    for ln in tail:
        if QUESTION_TAIL.search(ln):
            return f"最後の発言が問い・頼みの形で終わる (「{ln[-60:]}」)"
    return None


# ---------------------------------------------------------------- Codex state (read-only)

def _state_connect():
    """(connection, columns) on Codex's state DB, or None. The shared opener (lib/codex_threads.py _connect) reads a
    closed WAL database too (read-only first, then read-write without create and query_only on); this tool waits
    longer on a busy database than the hooks do."""
    if ct is None:
        return None
    return ct._connect(None, timeout=2)


def state_rows(ids=None, unarchived_interactive=False) -> list[dict] | None:
    got = _state_connect()
    if got is None:
        return None
    con, cols = got
    try:
        sel = ", ".join(cols)
        if unarchived_interactive:
            rows = con.execute(f"SELECT {sel} FROM threads WHERE archived = 0 ORDER BY recency_at DESC").fetchall()
            rows = [dict(zip(cols, r)) for r in rows]
            return [r for r in rows if str(r.get("source")) in INTERACTIVE]
        ids = list(ids or [])
        if not ids:
            return []
        rows = con.execute(f"SELECT {sel} FROM threads WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
        return [dict(zip(cols, r)) for r in rows]
    except sqlite3.Error:
        return None
    finally:
        con.close()


def all_ids() -> list[str]:
    got = _state_connect()
    if got is None:
        return []
    con, _ = got
    try:
        return [r[0] for r in con.execute("SELECT id FROM threads")]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def queued_count(tid: str) -> int | None:
    if ct is None:
        return None
    db = ct.codex_home() / "queue_1.sqlite"
    if not db.exists():
        return 0
    try:
        con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)
        try:
            return int(con.execute("SELECT count(*) FROM queued_items WHERE thread_id = ?", (tid,)).fetchone()[0])
        finally:
            con.close()
    except (OSError, sqlite3.Error):
        return None


def held_ids() -> set[str] | None:
    return ct.held_lock_ids() if ct is not None else None


def _reader_cls():
    from codex_thread_reader import Reader  # noqa: E402

    class Writer(Reader):
        """thread/archive and thread/unarchive only, on a one-shot app-server (no model turn is started)."""

        def mutate(self, method, params):
            if method not in {"thread/archive", "thread/unarchive"}:
                raise ValueError("only archive / unarchive")
            return self._call(method, params)
    return Reader, Writer


_SHARED_READER = None  # list reads every thread through one app-server


def read_thread(tid: str) -> dict:
    fixture = os.environ.get("CODEX_THREAD_CLOSE_FIXTURE")
    if fixture:
        return json.loads(Path(fixture).read_text(encoding="utf-8"))["threads"][tid]
    if _SHARED_READER is not None:
        return _SHARED_READER.thread(tid)
    Reader, _ = _reader_cls()
    with Reader(timeout=90) as r:
        return r.thread(tid)


# ---------------------------------------------------------------- board

def board_roots(args_roots) -> list[Path]:
    raw = list(args_roots or [])
    if not raw:
        env = os.environ.get("CODEX_THREAD_CLOSE_BOARD_ROOTS") or os.environ.get("CHILD_WRAP_BOARD_ROOTS") or ""
        raw = [x for x in env.split(os.pathsep) if x]
    out = []
    for r in raw:
        for p in sorted(glob.glob(os.path.expanduser(r))) or [os.path.expanduser(r)]:
            if (Path(p) / "events").is_dir() or (Path(p) / PACKED).is_file():
                out.append(Path(p))
    return out


PACKED = ".pack"  # board_transport.PACK_FILE: a synchronized snapshot that holds no event files, only where to read them


def _packed_events(root: Path) -> list:
    """[(path below the board, event or None when unreadable)] of such a snapshot, through the board's own engine."""
    directory = str(board_engine_path().resolve().parent)
    sys.path.insert(0, directory)
    try:
        import board_transport
        return board_transport.events_at(root)
    finally:
        sys.path.remove(directory)


def _event_file(path: Path):
    try:
        event = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return event if isinstance(event, dict) else None


def _tracked_events(root: Path):
    """The same list, read once at the board's tracking ref through the board's own engine, and the files that are only in
    the checkout (an event that is saved but not pushed yet) added to it; None = read the files. For the callers inside a
    hook: opening every event file of a large board one by one took most of a Stop hook's time limit under load, and a
    hook that is cut off answers nothing (measured: 6 of 7 seconds for 24,000 files, 2 with the pack). The strict reading
    takes this way too: the Stop hook's roll call of a Claude parent's Codex children is strict, and with only the other
    callers changed the hook kept opening every file. No event is missed: the checkout is a part of what is read here."""
    if os.environ.get("CODEX_THREAD_CLOSE_WORKTREE") == "1" or not (root / "board.json").is_file():
        return None
    directory = str(board_engine_path().resolve().parent)
    sys.path.insert(0, directory)
    try:
        import board_transport
        tracked = board_transport.tracked(root)
        if tracked is None:
            return None
        tree = tracked.tree("events")
        if len(tree) < board_transport.PACK_FROM:   # a small board: the files are as quick, and need no pack
            return None
        read = dict(tracked.events("events"))
        rows = {path: read.get(path) for path in tree}
        for d, _, names in os.walk(root / "events"):
            rel = Path(d).relative_to(root).as_posix()
            for name in names:
                if name.endswith(".json") and f"{rel}/{name}" not in rows:
                    rows[f"{rel}/{name}"] = _event_file(Path(d) / name)
        return sorted(rows.items())
    except Exception:  # an absent or older engine, git failed: the files are still there
        return None
    finally:
        sys.path.remove(directory)


def _thread_events(root: Path, strict: bool):
    """(thread directory, [(file name, event or None when unreadable)]) of one board, by path. A board that cannot be read
    is an error, not a board without threads: no thread reads as "nothing is open", and a window with work left would close."""
    base = root / "events"
    rows = None if (root / PACKED).is_file() else _tracked_events(root)
    if (root / PACKED).is_file():
        try:
            rows = _packed_events(root)
        except Exception as e:  # whatever the engine meets (absent, older than the snapshot, no pack and no files)
            raise ValueError(f"cannot read board events at {root}: {type(e).__name__}: {e}") from e
    if rows is not None:
        threads: dict = {}
        for path, event in rows:
            parts = path.split("/")
            if len(parts) == 4:  # events/<project>/<thread>/<file>
                threads.setdefault(base / parts[1] / parts[2], []).append((parts[3], event))
        yield from sorted(threads.items())
        return
    if strict and not base.is_dir():
        # A board without an event has board.json and no events/; a snapshot (.base) then still lists its files (.order).
        if not (root / "board.json").is_file() or ((root / ".base").is_file() and not (root / ".order").is_file()):
            raise ValueError(f"no board events to read at {root}")
    for d in sorted(base.glob("*/*")):
        if not d.is_dir():
            continue
        found = []
        for f in sorted(d.glob("*.json")):
            found.append((f.name, _event_file(f)))
        yield d, found


def board_threads(roots, *, strict=False) -> list[dict]:
    """[{root, dir, events}] — each board thread's events in time order."""
    out = []
    for root in roots:
        for d, found in _thread_events(Path(root), strict):
            evs = [event for _, event in found if event is not None]
            complete = len(evs) == len(found)
            if strict and not complete:
                raise ValueError("cannot read board event: " + next(name for name, event in found if event is None))
            if evs or not complete:
                # a request before what was written in the same second (board_workflow.request_first; the fallback reads this)
                evs.sort(key=lambda e: (e.get("created_at") or "", e.get("kind") != "request", e.get("event_id") or ""))
                out.append({"root": root, "dir": d, "events": evs, "complete": complete})
    return out


_BOARD_REDUCER = []  # [function or None], loaded once


def board_reducer():
    """The board's own reducer (ai-collaboration board/board_workflow.reduce_workflow), or None when it is not beside
    this checkout. One reading of a request's state and current assignee = the board's, not a copy that drifts."""
    if not _BOARD_REDUCER:
        fn = None
        path = Path(os.environ.get("AI_COLLABORATION_DIR") or HERE.parents[1] / "ai-collaboration") / "board/board_workflow.py"
        if path.exists() and not os.environ.get("CODEX_THREAD_CLOSE_NO_BOARD_REDUCER"):
            try:
                spec = importlib.util.spec_from_file_location("codex_close_board_workflow", path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                fn = mod.reduce_workflow
            except Exception:  # an unreadable engine falls back to the local reading below
                fn = None
        _BOARD_REDUCER.append(fn)
    return _BOARD_REDUCER[0]


def local_board_deliveries(tid, roots, threads):
    """Use the writer's board-specific outbox, including pending requests with no published thread yet."""
    result = []
    companion = Path(os.environ.get("AI_COLLABORATION_DIR") or HERE.parents[1] / "ai-collaboration") / "board/board_local_outbox.py"
    for root in roots:
        try:
            if json.loads((Path(root) / "board.json").read_text())["audience"] != "owner":
                continue
            spec = importlib.util.spec_from_file_location("closing_board_outbox", companion)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            published = (e for entry in threads if entry["root"] == root for e in entry["events"])
            result.extend(module.pending_for_window(root, published, tid, board_reducer()))
        except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
            result.append("送信箱を照合できない")
    return result


def reduce_fallback(evs: list[dict], request_id: str) -> dict:
    """The same transitions as the board's reducer (board_workflow.apply) without its validation: the request names its
    worker in `assignee`; a handover with handover_role=assignee moves the work to its `target` (and drops the claim);
    a handover with handover_role=reviewer moves only the review; a release returns the request to requested with the
    same assignee; accept / abandoned close it."""
    s = {"status": "unknown", "assigned_to": None, "claim": None}
    for e in evs:
        if e.get("request_id") != request_id and e.get("event_id") != request_id:
            continue
        k = e.get("kind")
        if k == "request" and e.get("event_id") == request_id:
            s.update(status="requested", assigned_to=e.get("assignee"), claim=None)
        elif s["status"] in CLOSED_BOARD or k == "note":
            continue
        elif k == "handover" and e.get("handover_role") == "assignee":
            s.update(assigned_to=e.get("target"), claim=None, status="requested")
        elif k == "claim":
            s.update(claim=e, status="working")
        elif k == "release":
            s.update(claim=None, status="requested")
        elif k == "submit":
            s["status"] = "submitted"
        elif k == "revise":
            s["status"] = "revision"
        elif k == "blocker":
            s["status"] = "blocked"
        elif k in ("accept", "abandoned"):
            s["status"] = "accepted" if k == "accept" else "abandoned"
    lease = (s["claim"] or {}).get("lease_until")
    if s["status"] in ("working", "revision") and lease:
        try:
            if _dt.datetime.fromisoformat(lease.replace("Z", "+00:00")).timestamp() <= now_ts():
                s["status"] = "stale"  # the board's reducer: an expired claim on work in progress
        except ValueError:
            pass
    return s


def reduce_request(evs: list[dict], request_id: str) -> dict:
    """{status, assigned_to, claim} of one request: the board's reducer over that request's thread when it is beside this
    checkout, else reduce_fallback. A thread holds one v2 request; events of other requests are left out first."""
    fn = board_reducer()
    mine = [e for e in evs if e.get("request_id") == request_id or e.get("event_id") == request_id
            or (e.get("kind") == "note" and not e.get("request_id"))]
    if fn is not None:
        try:
            st = fn(mine, _dt.datetime.fromtimestamp(now_ts(), _dt.timezone.utc))
            if st.get("request") is not None:
                return {"status": st.get("status"), "assigned_to": st.get("assigned_to"), "claim": st.get("claim")}
        except Exception:
            pass
    return reduce_fallback(evs, request_id)


def request_status(evs: list[dict], request_id: str) -> str:
    return reduce_request(evs, request_id)["status"] or "unknown"


def ordinary_worker_note(event, tid, host):
    actor = event.get("actor") or {}
    refs = event.get("references")
    # Pickup and launch are operational notes; binding, edit approval and touch notes
    # can also have workflow effects. Only a plain note from this exact window qualifies.
    return (event.get("kind") == "note" and event.get("schema_version") == 2
            and event.get("source_policy") == "ordinary"
            and (actor.get("agent"), actor.get("session_id"), actor.get("instance")) == ("codex", tid, "codex@" + host)
            and not event.get("touches") and not event.get("details")
            and not (event.get("summary") or "").startswith(("引き受けた:", "起動した:"))
            and isinstance(refs, list)
            and all(isinstance(ref, str) and not ref.startswith("standing-window-binding/") for ref in refs))


def other_native_holders(state, tid):
    """A role label or expired claim is insufficient to discharge a window."""
    request, claim = state.get("request") or {}, state.get("claim") or {}
    assignee, claimant = state.get("assigned_to") or {}, claim.get("actor") or {}
    label = native_from_label(claimant.get("task") or "")
    participants = [request.get("actor"), assignee, claimant, state.get("reviewer")]
    if state.get("waiting_on"):
        participants.append(state["waiting_on"])
    return (not state.get("errors") and not state.get("claim_expired") and request.get("source_policy") == "ordinary"
            and state["status"] in {"working", "submitted", "revision", "blocked", "accepted"}
            and (not label or label == claimant.get("session_id"))
            and (claimant.get("instance") or "").startswith(str(claimant.get("agent")) + "@")
            and (assignee.get("agent"), assignee.get("session_id")) == (claimant.get("agent"), claimant.get("session_id"))
            and all(person and person.get("agent") and re.fullmatch(NATIVE_ID, person.get("session_id") or "")
                    and person["session_id"] != tid for person in participants))


def accepted_note_reports(item, receipts, tid, roles, host, reducer, now):
    """An independently accepted assignment can account for its worker's exact reports on a different open case."""
    notes = item['by_worker']
    if (not receipts or not notes or item['how'] - {'actor', 'named'}
            or not all(ordinary_worker_note(e, tid, host) for e in notes)):
        return None
    history = item['events']
    events = [e for e in history if e.get('request_id') == item['request']]
    if (not all(e.get('thread_id') == item['thread'] and (e.get('project') or {}).get('key') == item['project']
                and (e.get('request_id') == item['request'] or
                     (e['kind'] == 'note' and e.get('request_id') == e.get('event_id')
                      and (e.get('actor') or {}).get('session_id') != tid)) for e in history)
            or not all(any(e is n for e in events) for n in notes)):
        return None
    state = reducer(events, now)
    req, claim = state.get('request') or {}, state.get('claim') or {}
    owner, worker = req.get('actor') or {}, claim.get('actor') or {}
    participants = [owner, worker, state.get('assigned_to'), state.get('reviewer'), state.get('waiting_on')]
    if (state['errors'] or state['status'] not in {'working','revision','blocked','submitted'}
            or state['claim_expired'] or req.get('source_policy') != 'ordinary'
            or not all(a and a.get('session_id') and a['session_id'] not in {tid, *roles} for a in participants)):
        return None
    # A native holder, or a standing case entirely held by a different product with a live claim.
    # No authority or completion is inferred for the standing role itself.
    if not other_native_holders(state, tid) and not (
            owner.get('agent') and owner['agent'] != 'codex' and re.fullmatch(NATIVE_ID, owner['session_id'])
            and all(a.get('agent') == owner['agent'] for a in participants)
            and worker['session_id'] == state['assigned_to']['session_id']
            and worker.get('instance') == owner['agent']+'@'+host):
        return None
    contacts = {(a.get('agent'), a['session_id'], a.get('instance')) for a in (owner, worker)
                if re.fullmatch(NATIVE_ID, a['session_id']) and a.get('instance') == a.get('agent','')+'@'+host}
    by_id = {e['event_id']: e for e in notes}
    proofs = {key: [] for key in by_id}
    for assignment, offer, review in receipts:
        rid, sid = assignment['event_id'], offer['event_id']
        if rid == item['request'] or (offer.get('actor') or {}).get('instance') != 'codex@'+host:
            continue
        reviewed = set(review.get('references') or [])
        replies = {e['reply_to'] for e in events if e['kind'] == 'note' and e.get('reply_to') in by_id
                   and e['event_id'] in reviewed and e.get('source_policy') == 'ordinary'
                   and by_id[e['reply_to']]['created_at'] < e['created_at'] <= review['created_at']
                   and tuple((e.get('actor') or {}).get(k) for k in ('agent','session_id','instance')) in contacts}
        if not replies:
            continue
        for key, note in by_id.items():
            refs = note.get('references') or []
            if rid not in refs or not assignment['created_at'] <= note['created_at'] <= review['created_at']:
                continue
            in_submission = key in reviewed and key in (offer.get('references') or []) and note['created_at'] < offer['created_at']
            after_submission = key in replies and sid in refs and offer['created_at'] <= note['created_at']
            if in_submission or after_submission:
                proofs[key].append({'note':key, 'request':rid, 'claim':offer['reply_to'], 'receipt':review['event_id']})
    return [matches[0] for matches in proofs.values()] if all(len(matches)==1 for matches in proofs.values()) else None


def claimed_note_handoffs(threads, linked, tid, host, reducer, now, unreadable, owners):
    """Return the actual downstream claims for note-only participation, within one owner board/project."""
    if not reducer:
        return {}
    candidates = {}
    for item in linked.values():
        key = (item["root"], item["project"], item["request"])
        notes = item["by_worker"]
        if (not notes or item["how"] - {"actor", "named"} or item["root"] in unreadable
                or not owners.get(item["root"]) or not all(ordinary_worker_note(e, tid, host) for e in notes)):
            continue
        if (not all(e.get("request_id") == item["request"] and e.get("thread_id") == item["thread"]
                    and (e.get("project") or {}).get("key") == item["project"] for e in item["events"])
                or not all(any(e is note for e in item["events"]) for note in notes)):
            continue
        state = reducer(item["events"], now)
        if not other_native_holders(state, tid) or state["status"] == "accepted":
            continue
        holder = state["claim"]["actor"]
        for note in notes:
            candidates[item["root"], item["project"], note["event_id"]] = (key, holder, note)
    if not candidates:
        return {}
    proofs = {}
    for entry in threads:
        events = entry["events"]
        req = next((e for e in events if e.get("kind") == "request"), {})
        scope = (entry["root"], entry["dir"].parent.name)
        keys = [(*scope, ref) for ref in req.get("references", ()) if isinstance(ref, str) and (*scope, ref) in candidates]
        if not keys:
            continue
        valid_scope = all((e.get("project") or {}).get("key") == scope[1] and e.get("thread_id") == entry["dir"].name
                          and e.get("request_id") == req["event_id"] for e in events)
        state = reducer(events, now)
        for ref in keys:
            key, holder, note = candidates[ref]
            # A second purported destination, a release or a damaged history keeps custody uncertain.
            author = req.get("actor") or {}
            proof = None
            if (valid_scope and other_native_holders(state, tid) and req["event_id"] != note["request_id"]
                    and all(author.get(k) == holder.get(k) for k in ("agent", "session_id", "instance"))):
                times = [_dt.datetime.fromisoformat(e["created_at"].replace("Z", "+00:00")) for e in (note, req, state["claim"])]
                if times[0] <= times[1] <= times[2]:
                    proof = {"note": note["event_id"], "request": req["event_id"], "claim": state["claim"]["event_id"]}
            proofs[ref] = None if ref in proofs else proof
    result = {}
    for ref, (key, _, _) in candidates.items():
        result.setdefault(key, []).append(proofs.get(ref))
    return {key: items for key, items in result.items() if all(items)}


def board_links(tid: str, threads: list[dict], unique8: bool) -> dict:
    """Requests this thread posted, claimed, was addressed by or is named in; roles it claimed; requests waiting on them."""
    t8 = tid[:8]
    linked, roles = {}, set()
    # Only an id that a request event carries is a request. Measured: path-touch notes carry their own event id as
    # request_id with no request anywhere, and counting them read "unknown" = an open request that kept the thread.
    home = {e["event_id"]: bt for bt in threads for e in bt["events"] if e.get("kind") == "request" and e.get("event_id")}
    # A later, independently accepted residual submission can settle an old reference.
    # Keep proof within the same owner board and project; absence of proof preserves the original hold.
    receipts = {}
    owners = {}
    unreadable = {bt["root"] for bt in threads if not bt.get("complete", True)}
    now = _dt.datetime.fromtimestamp(now_ts(), _dt.timezone.utc)
    reducer = board_reducer()
    for bt in threads:
        events = bt["events"]
        root = bt["root"]
        if root not in owners:
            try:
                owners[root] = json.loads((Path(root) / "board.json").read_text())["audience"] == "owner"
            except (OSError, ValueError, KeyError, TypeError):
                owners[root] = False
        if not any(e.get("kind") == "request" and
                   e.get("assignee") == {"agent": "codex", "session_id": tid} for e in events):
            continue
        project = bt["dir"].parent.name
        if root not in unreadable and owners[root] and all((e.get("project") or {}).get("key") == project for e in events):
            closed = close_settlement.receipt_for_worker(events, tid, reducer, now)
            if closed:
                receipts.setdefault((root, project), []).append(closed)
    confirmations = {}
    wanted = {(scope, ref) for scope, group in receipts.items() for _, _, review in group
              for ref in review.get("references", [])}
    for bt in threads if wanted else ():
        scope = (bt["root"], bt["dir"].parent.name)
        events = bt["events"]
        matches = [e for e in events if (scope, e.get("event_id")) in wanted and e.get("kind") == "accept"]
        if len(matches) != 1 or not all((e.get("project") or {}).get("key") == scope[1] for e in events):
            continue
        req = next((e for e in events if e.get("kind") == "request"), {})
        recipient = (req.get("assignee") or {}).get("session_id") or ""
        confirmed = close_settlement.receipt_for_worker(events, recipient, reducer, now)
        if confirmed:
            confirmations.setdefault(scope, {})[matches[0]["event_id"]] = confirmed
    for bt in threads:
        for e in bt["events"]:
            a = e.get("actor") or {}
            rid = e.get("request_id") or (e.get("event_id") if e.get("kind") == "request" else None)
            if not rid or rid not in home:
                continue
            how = None
            task = str(a.get("task") or "")
            if a.get("session_id") == tid:
                how = "actor"
            elif a.get("agent") == "codex" and (
                native_from_label(task) == tid or (unique8 and not NATIVE_IN_LABEL.search(task)
                                                     and re.match(rf"{t8}(?![0-9a-z])", task))
            ):
                # the native id in the claim's name: the full id, or the board's 8-character form when it names one
                # thread on this machine (measured: a worker's claims carried the full id while 8 characters were shared)
                how = "actor"
                if str(a.get("session_id") or "").startswith(ROLE_PREFIXES):
                    roles.add(a["session_id"])
            elif any((e.get(field) or {}).get("session_id") == tid
                     for field in ("target", "assignee", "initial_reviewer")):
                how = "target"
            else:
                body = f"{e.get('summary') or ''}\n{e.get('details') or ''}"
                if tid in body or (unique8 and re.search(rf"(?<![0-9a-f]){t8}(?![0-9a-f])", body)):
                    how = "named"
            if how:
                hb = home[rid]  # the request's own thread holds its workflow events
                key = (str(hb["dir"]), rid)
                item = linked.setdefault(key, {"thread": hb["dir"].name, "project": hb["dir"].parent.name, "request": rid,
                                               "how": set(), "events": hb["events"], "root": hb["root"], "by_worker": []})
                item["how"].add(how)
                if how == "actor":
                    item["by_worker"].append(e)
    transfer_ids = {e["event_id"] for v in linked.values() for e in v["events"]
                    if e.get("kind") == "handover" and e.get("handover_role") == "assignee"}
    transfer_cases = {}
    delegated = []
    for bt in threads if transfer_ids else ():
        events = bt["events"]
        if not any(e.get("kind") == "accept" and transfer_ids.intersection(e.get("references") or []) for e in events):
            continue
        scope = (bt["root"], bt["dir"].parent.name)
        try:
            is_owner = json.loads((Path(bt["root"]) / "board.json").read_text()).get("audience") == "owner"
        except (ValueError, OSError, AttributeError):
            is_owner = False
        if scope[0] in unreadable or not is_owner or not all((e.get("project") or {}).get("key") == scope[1] for e in events):
            continue
        req = next((e for e in events if e.get("kind") == "request"), {})
        recipient = (req.get("assignee") or {}).get("session_id") or ""
        case = close_settlement.receipt_for_worker(events, recipient, reducer, now)
        if case:
            transfer_cases.setdefault(scope, []).append(case)
    custody = []
    eligible_scopes = set(receipts) | set(transfer_cases)
    for scope in eligible_scopes:
        candidates = []
        for bt in threads:
            if (bt["root"], bt["dir"].parent.name) != scope:
                continue
            events = bt["events"]
            if not any(e.get("kind") == "accept" and e.get("references") for e in events):
                continue
            req = next((e for e in events if e.get("kind") == "request"), {})
            recipient = (req.get("assignee") or {}).get("session_id") or ""
            verified = close_settlement.receipt_for_worker(events, recipient, reducer, now)
            if verified:
                candidates.append(verified)
        custody.extend(close_settlement.custody_manifests(candidates, tid))
    handoffs = claimed_note_handoffs(threads, linked, tid, socket.gethostname().split(".")[0], reducer, now, unreadable, owners)
    retirements = {}
    if reducer and hasattr(close_settlement,'retired_role_scopes'):
        for root in owners:
            if not owners[root] or root in unreadable:
                continue
            local = [bt for bt in threads if bt['root']==root]
            if not any((e.get('references') or [])[:2]==[close_settlement.ROLE_RETIREMENT,tid]
                       for bt in local for e in bt['events']):
                continue
            states = {}
            for bt in local:
                st = reducer(bt['events'],now)
                req = st.get('request') or {}
                if st['errors'] or req.get('source_policy')!='ordinary':
                    continue
                key = (bt['dir'].parent.name,bt['dir'].name,req['event_id'])
                if key[:2] != ((req.get('project') or {}).get('key'),req.get('thread_id')):
                    continue
                states[key] = bt['events'],st
            options = {}
            if getattr(close_settlement,'RETIREMENT_BOARD_READBACK',False):
                options['board_events'] = [e for entry in local for e in entry['events']]
            for key,proof in close_settlement.retired_role_scopes(states,tid,**options).items():
                retirements[(root,*key)]=proof
    out = []
    for (_, rid), v in linked.items():
        row = {"thread": v["thread"], "project": v["project"], "request": rid, "how": sorted(v["how"]),
               "status": request_status(v["events"], rid)}
        retirement=retirements.get((v['root'],v['project'],v['thread'],rid))
        if retirement:
            row['retired_standing_role']=retirement
        if (reducer and row['status']=='requested' and owners.get(v['root']) and v['root'] not in unreadable
                and hasattr(close_settlement, 'corrected_unclaimed_request')):
            def replacement(request_id):
                dest = home.get(request_id)
                if not dest or dest['root']!=v['root'] or dest['dir'].parent.name!=v['project']:
                    return None
                keys = [e.get('event_id') for b in threads if b['root']==v['root']
                        for e in b['events'] if e.get('kind')=='request' and e.get('event_id') in {rid,request_id}]
                if sorted(keys)==sorted([rid,request_id]):
                    return dest['events'], reducer(dest['events'], now)
                return None
            correction = close_settlement.corrected_unclaimed_request(
                v['events'], reducer(v['events'],now), tid, replacement)
            if correction:
                row['corrected_unclaimed'] = correction
        matching = receipts.get((v["root"], v["project"]), [])
        if matching and row["status"] == "submitted" and all(
                (e.get("project") or {}).get("key") == v["project"] for e in v["events"]):
            proof = close_settlement.historical_review(v["events"], tid, matching,
                                                       confirmations.get((v["root"], v["project"]), {}), reducer, now)
            if proof:
                row["settled_review"] = proof
        if reducer and owners.get(v["root"]) and v["root"] not in unreadable and any(
                e.get("kind") == "handover" and e.get("handover_role") == "assignee" for e in v["events"]):
            result = close_settlement.reassigned_work(v["events"], tid,
                transfer_cases.get((v["root"], v["project"]), []), reducer, now)
            if result:
                row["settled_review"], delivery = result
                if delivery:
                    delegated.append(delivery)
        if v["by_worker"] and v["root"] not in unreadable:
            row["let_go"] = let_go(v["events"], rid, v["by_worker"], {tid, *roles})
        if row["how"] == ["named"] and reducer and v["root"] not in unreadable:
            actual = reducer(v["events"], now)
            # Text mentioned in somebody else's case is informational. An unresolved role, a
            # current native assignment or a parent awaiting action still keeps the worker.
            current = [actual.get(k) or {} for k in ("waiting_on", "assigned_to", "reviewer")]
            active = actual.get("claim") or {}
            claimant = (active.get("actor") or {})
            native = window_of_label(claimant.get("task") or "", claimant.get("instance") or "")
            if (not actual["errors"] and actual.get("request") and current[0].get("session_id")
                    and not any(a.get("session_id") in {tid, *roles} for a in current)
                    # Nobody has taken it yet: its assignee, reviewer and next mover are all read above. On the board's
                    # whole history no request of this shape was later claimed by the thread it names (replayed).
                    and (not active and (actual.get("assigned_to") or {}).get("session_id")
                         or (native or re.fullmatch(NATIVE_ID, claimant.get("session_id") or ""))
                         and native != tid and claimant.get("session_id") != tid)):
                row["mention_only"] = True
        proof = handoffs.get((v["root"], v["project"], rid))
        if not proof and reducer and v['root'] not in unreadable and owners.get(v['root']):
            proof = accepted_note_reports(v, matching, tid, roles, socket.gethostname().split('.')[0], reducer, now)
        if proof:
            row["note_handoffs"] = proof
        out.append(row)
    # Next request = an open, unclaimed request whose current assignee is a role this thread claimed under. The assignee
    # is the request's `assignee` as moved by later handovers (handover_role=assignee); `target` on a request is not
    # the v2 schema, and a reviewer handover's target is not the worker (measured: reading the request's `target`
    # found no next request on the real board, so a thread with one waiting was judged closable).
    nxt, seen = [], set()
    for bt in threads:
        for e in bt["events"]:
            if e.get("kind") != "request" or e.get("event_id") in seen:
                continue
            seen.add(e.get("event_id"))
            st = reduce_request(bt["events"], e["event_id"])
            who = (st.get("assigned_to") or {}).get("session_id")
            if who in roles and st.get("claim") is None and st.get("status") not in CLOSED_BOARD:
                if (bt['root'],bt['dir'].parent.name,bt['dir'].name,e['event_id']) in retirements:
                    continue
                if any(r.get("let_go") and (r["request"], r["thread"], r["project"]) == (e["event_id"], bt["dir"].name, bt["dir"].parent.name)
                       for r in out):
                    continue
                nxt.append({"thread": bt["dir"].name, "project": bt["dir"].parent.name, "request": e["event_id"],
                            "role": who, "status": st.get("status")})
    wrap_notes = sorted(e["created_at"] for bt in threads for e in bt["events"]
                        if e.get("kind") == "note" and str(e.get("summary") or "").startswith(WRAP_NOTE_HEAD)
                        and isinstance(e.get("created_at"), str) and _names_thread(e.get("actor") or {}, tid))
    return {"requests": out, "roles": sorted(roles), "next": nxt, "unreadable": bool(unreadable), "custody": custody, "delegated": delegated, "settlements": [
        receipt for group in receipts.values() for receipt in group], "wrap_notes": wrap_notes}


def let_go(events: list[dict], request_id: str, mine: list[dict], ours: set[str]) -> str:
    """The event with which this thread gave the request back (its own claim released, by itself or by a proxy: a release
    is matched to the claim it answers, not to its poster), '' while it still owes something there: it claimed again, the
    assignee was moved to a role of this thread afterwards, or it is the request's requester or reviewer."""
    claims, held, gone = {e.get("event_id") for e in mine if e.get("kind") == "claim"}, "", ""
    for e in sorted((e for e in events if e.get("request_id") == request_id or e.get("event_id") == request_id),
                    key=lambda e: str(e.get("created_at") or "")):
        kind = e.get("kind")
        if kind == "request" and any(e is m for m in mine):
            return ""
        if kind == "claim" and e.get("event_id") in claims:
            held, gone = e["event_id"], ""
        elif kind == "release" and held and e.get("reply_to") == held:
            held, gone = "", str(e.get("event_id") or "")
        elif kind == "handover" and gone and (e.get("target") or {}).get("session_id") in ours:
            gone = ""
    return "" if gone and (reduce_request(events, request_id).get("reviewer") or {}).get("session_id") in ours else gone


def _names_thread(actor: dict, tid: str) -> bool:
    """A board actor that is this thread: its native address, or a role whose session name carries the full id."""
    return actor.get("session_id") == tid or tid in str(actor.get("task") or "").split()


def native_from_label(label: str) -> str:
    ids = set(NATIVE_IN_LABEL.findall(label))
    return next(iter(ids)) if len(ids) == 1 else ""


def window_of_label(label: str, instance: str) -> str:
    """The one window a claimant's session name stands for, for the mention rule only: the full id in it, or a leading
    8 characters that belong to exactly one window of this machine (Codex threads and Claude transcripts together).
    Measured: a Claude worker claims under a role with a name like `1a2b3c4d (opus)`, so its case, whose text named a
    finished thread once, kept that thread from closing. Two windows with the same 8 characters (threads started close
    together share them), a claim made on another machine, or no match = '' = the thread is kept as before."""
    full = native_from_label(label)
    if full:
        return full
    short = set(SHORT_IN_LABEL.findall(label))
    if len(short) != 1 or instance.rpartition("@")[2] != socket.gethostname().split(".")[0]:
        return ""
    s = short.pop()
    hits = {i for i in all_ids() if i.startswith(s)}
    roots = [x for x in (os.environ.get("CLAUDE_PROJECTS_DIR") or "").split(os.pathsep) if x] or \
        glob.glob(os.path.expanduser("~/.claude*/projects"))
    hits |= {Path(f).stem for r in roots for f in glob.glob(os.path.join(r, "*", s + "-*.jsonl"))}
    return hits.pop() if len(hits) == 1 else ""


def accepted_children(parent: str, threads: list[dict], host: str, *, parent_agent: str = "codex",
                      request_id: str = "") -> list[dict]:
    """Use only the parent's own requests and the current, same-host Codex claimant."""
    reduce = board_reducer()
    if reduce is None:
        raise ValueError("the board reducer is unavailable")
    now = _dt.datetime.fromtimestamp(now_ts(), _dt.timezone.utc)
    children = []
    for entry in threads:
        request = next((event for event in entry["events"] if event.get("kind") == "request"), {})
        actor = request.get("actor") or {}
        if (request.get("source_policy") != "ordinary"
                or (actor.get("agent"), actor.get("session_id")) != (parent_agent, parent)
                or (request_id and request.get("event_id") != request_id)):
            continue
        if parent_agent == "claude" and (actor.get("instance") != f"claude@{host}"
                or not re.fullmatch(NATIVE_ID, parent)
                or (request.get("assignee") or {}).get("agent") != "codex"):
            continue
        rid = request["event_id"]
        if parent_agent == "claude":
            launch = claude_child_launches(entry["events"], request, host)
            if not launch:
                continue
        state = reduce(entry["events"], now)
        if parent_agent == "claude" and state.get("status") == "abandoned" and not state["errors"]:
            continue
        if state["errors"]:
            children.append({"request": rid, "error": "invalid board history"})
            continue
        if state["status"] != "accepted" and parent_agent == "codex":
            continue
        claim_event = state.get("claim") or {}
        claim = claim_event.get("actor") or {}
        worker = claim.get("session_id") or ""
        if worker.startswith(ROLE_PREFIXES):
            worker = native_from_label(claim.get("task") or "")
        if parent_agent == "claude":
            row = {"request": rid}
            children.append(row)
            if len(launch) != 1:
                row["error"] = "同じ依頼に複数の Codex 起動記録がある"
                continue
            tid, started = next(iter(launch.items()))
            row["thread"] = tid
            if (worker != tid or claim.get("agent") != "codex" or claim.get("instance") != f"codex@{host}"
                    or claim_event["created_at"] < started):
                row["error"] = "起動した Codex 子と現在の実引受を照合できない"
                continue
            if state["status"] != "accepted":
                row["error"] = f"現在の提出・受領を待つ ({state['status']})"
                continue
            submission, review = state["submission"], state["review"]
            submitter = submission.get("actor") or {}
            submitted_as = set(NATIVE_IN_LABEL.findall(submitter.get("task") or ""))
            if (submission.get("reply_to") != claim_event["event_id"]
                    or review.get("reply_to") != submission["event_id"]
                    or submitter.get("agent") != "codex" or submitter.get("instance") != f"codex@{host}"
                    or (submitted_as and submitted_as != {tid})):
                row["error"] = "現在の引受・提出・受領の組を照合できない"
                continue
            row["acceptance"] = review["event_id"]
            continue
        receipt = state["review"]["event_id"]
        if (claim.get("agent") != "codex" or claim.get("instance") != f"codex@{host}"
                or worker == parent or not re.fullmatch(NATIVE_ID, worker)):
            children.append({"request": rid, "acceptance": receipt, "error": "unverified local Codex worker"})
            continue
        children.append({"request": rid, "acceptance": receipt, "thread": worker})
    return children


def claude_child_launches(notes: list[dict], request: dict, host: str) -> dict[str, str]:
    """The board launcher's note, posted on this request by its exact local Claude requester."""
    parent = request["actor"]
    launch = re.compile(rf"^起動した: Codex thread ({NATIVE_ID}) \({re.escape(host)}, ")
    children = {}
    for note in notes:
        actor = note.get("actor") or {}
        match = launch.match(note.get("summary") or "")
        if (note.get("kind") == "note" and match and note.get("request_id") == request["event_id"]
                and all(note.get(k) == request.get(k) for k in ("project", "thread_id", "source_policy"))
                and all(actor.get(k) == parent.get(k) for k in ("agent", "session_id", "instance"))
                and note["created_at"] >= request["created_at"]):
            tid = match[1]
            children[tid] = min(children.get(tid, note["created_at"]), note["created_at"])
    return children


# ---------------------------------------------------------------- work dir / sandbox / git

def dir_kind(cwd: str | None) -> str:
    if not cwd or not Path(cwd).is_dir():
        return "gone"
    agents = Path(cwd) / "AGENTS.md"
    try:
        head = agents.read_text(encoding="utf-8", errors="replace").lstrip().splitlines()[0] if agents.exists() else ""
    except (OSError, IndexError):
        head = ""
    return "sealed" if SEALED_HEAD.match(head) else "work"


_SANDBOX_STATUS: dict[str, list] = {}  # one status run per sandbox root


def sandbox_state(cwd: str) -> dict | None:
    """make-review-sandbox.py status for this sandbox (ai-collaboration, a sibling layer-1 repo); None when unavailable."""
    if os.environ.get("CODEX_THREAD_CLOSE_SANDBOX_FIXTURE"):
        return json.loads(os.environ["CODEX_THREAD_CLOSE_SANDBOX_FIXTURE"]).get(Path(cwd).name)
    tool = Path(os.environ.get("AI_COLLABORATION_DIR") or HERE.parents[1] / "ai-collaboration") / "scripts/make-review-sandbox.py"
    if not tool.exists():
        return None
    p = Path(cwd)
    root = str(p.parent)
    if root not in _SANDBOX_STATUS:
        try:
            proc = subprocess.run([sys.executable, str(tool), "status", "--root", root, "--json"],
                                  capture_output=True, text=True, timeout=180)
            rows = json.loads(proc.stdout or "[]")
        except (OSError, subprocess.SubprocessError, ValueError):
            return None
        _SANDBOX_STATUS[root] = rows if isinstance(rows, list) else []
    for r in _SANDBOX_STATUS[root]:
        if r.get("slug") == p.name:
            return r
    return None


def _load_stop_first():
    """git の止め方の部品 (claude-config の scripts/lib/stop_first.run = subprocess.run と同じ呼び方で、 時間切れは終了の合図
    SIGTERM が先 = 作業 tree・index を書いている途中で殺された git が index.lock を残さない)。 読めなければ subprocess.run。"""
    import os as os_
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_stop_first", os_.path.join(os_.path.dirname(os_.path.realpath(__file__)), "lib", "stop_first.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run
    except Exception:
        return subprocess.run


_run_stop_first = _load_stop_first()


def _git(d, *a):
    try:
        p = _run_stop_first(["git", "-C", str(d), *a], capture_output=True, text=True, timeout=30)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def active_windows(thread: dict) -> list[tuple[float, float]]:
    """(start, end + 60 s) of each turn that has ended — when this thread could have written files."""
    out = []
    for tu in thread.get("turns") or []:
        s, e = tu.get("startedAt"), tu.get("completedAt")
        if s and e:
            out.append((float(s) - 5, float(e) + 60))
    return out


DISPOSE_HINT = (" → 配る (commit)・戻す・処置を記録する (python3 ~/Claude/claude-config/scripts/stale-worktree-changes.py"
                " keep --until … --reason … / handoff --request … / revert-ok --preserved-in …、 path ごと)")


def worktree_dispositions(top: str, rels: list[str]) -> dict:
    """{path: 処置} = 層1 stale-worktree-changes.py の台帳で、 今の内容に結んだ処置 (keep・handoff・revert-ok、 無ければ None)。
    読めなければ {} (= どの path も処置なしと数える)。 なぜ (実測): 別担当の保全の受領は「中身が別の所にある」 としか言わず、
    その受領で閉じた窓の差分が作業ツリーに誰の手番にもならずに残った = 閉じるときに、 現物を配るか・戻すか・誰が
    いつまでに決めるかの記録を求める (規則 = conventions/multi-session-coordination.md#apply-with-commit)。"""
    try:
        spec = importlib.util.spec_from_file_location("stale_worktree_changes_for_close",
                                                      Path(__file__).with_name("stale-worktree-changes.py"))
        sw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sw)  # type: ignore[union-attr]
        return sw.dispositions(sw.load_config(), top, rels)
    except Exception:  # noqa: BLE001
        return {}


def own_writes(thread: dict) -> dict[str, dict]:
    """{path: {added, removed, sure}} = the lines this thread's own file changes put in and took out of each file.
    sure = False when one of them cannot be read line by line (no diff, a delete, a move, a record in another form)."""
    out: dict[str, dict] = {}
    for tu in thread.get("turns") or []:
        for it in tu.get("items") or []:
            if it.get("type") != "fileChange" or it.get("status") in ("failed", "declined"):
                continue
            ch = it.get("changes")
            if isinstance(ch, str):
                try:
                    ch = ast.literal_eval(ch)
                except (ValueError, SyntaxError, MemoryError, RecursionError):
                    for path in changed_paths({"turns": [{"items": [it]}]}):
                        out.setdefault(path, {"added": set(), "removed": set(), "sure": True})["sure"] = False
                    continue
            for c in ch if isinstance(ch, list) else []:
                if not isinstance(c, dict) or not c.get("path"):
                    continue
                w = out.setdefault(c["path"], {"added": set(), "removed": set(), "sure": True})
                kind, diff = c.get("kind") if isinstance(c.get("kind"), dict) else {}, c.get("diff")
                if not isinstance(diff, str) or kind.get("type") not in ("add", "update") or kind.get("move_path"):
                    w["sure"] = False
                    continue
                for ln in diff.splitlines():
                    if kind["type"] == "add":
                        w["added"].add(ln.rstrip())
                    elif ln[:1] == "+":
                        w["added"].add(ln[1:].rstrip())
                        w["removed"].discard(ln[1:].rstrip())
                    elif ln[:1] == "-":
                        w["removed"].add(ln[1:].rstrip())
                        w["added"].discard(ln[1:].rstrip())
    return out


def only_others_lines(top: str, path: str, own: dict | None) -> bool:
    """Whether what is uncommitted in this tracked file now holds no line this thread wrote or took out. Anything that
    cannot be read that way (a new, deleted or binary file, a change of mode, own["sure"] False) = False = it is kept."""
    if not own or not own["sure"]:
        return False
    try:
        return _only_others_lines(top, path, own)
    except ValueError:  # not text
        return False


def _only_others_lines(top: str, path: str, own: dict) -> bool:
    rc, raw = _git(top, "status", "--porcelain=v2", "--no-renames", "--", path)
    f = raw.split(" ", 8)
    if rc or "\n" in raw or len(f) != 9 or f[0] != "1" or set(f[1]) - {"M", "."} or len(set(f[3:6])) != 1:
        return False
    rc, diff = _git(top, "diff", "--unified=0", "--no-color", "--no-ext-diff", "HEAD", "--", path)
    if rc or "\n@@ " not in diff:
        return False
    body = [ln for ln in diff[diff.index("\n@@ ") + 1:].split("\n") if not ln.startswith(("@@ ", "\\ "))]
    now = {sign: {ln[1:].rstrip() for ln in body if ln[:1] == sign} - {""} for sign in "+-"}
    return not (now["+"] & own["added"] or now["-"] & own["removed"])


_READING: list = []


def reading_command():
    """The Codex end check's test that a shell command only reads (codex/hooks/session_touch.py reading_command), or
    None when that check has no such test: then every command counts as one that may have written."""
    if not _READING:
        fn = None
        try:
            spec = importlib.util.spec_from_file_location("codex_close_session_touch", HERE.parent / "codex/hooks/session_touch.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fn = getattr(mod, "reading_command", None)
        except Exception:
            fn = None
        _READING.append(fn)
    return _READING[0]


def shell_may_have_written(thread: dict, top: str) -> bool:
    """Whether a shell command of this thread may have changed a file under top. A shell write leaves no line in the
    record of changes, and a later write by another window moves the file's time past this thread's turns: then
    neither the lines nor the times show it (the desk's case). So the two ways below that set dirt aside as another
    window's are used only for a thread whose commands all only read."""
    reads = reading_command()
    for tu in (thread or {}).get("turns") or []:
        for it in tu.get("items") or []:
            if it.get("type") != "commandExecution":
                continue
            try:
                words = shlex.split(str(it.get("command") or ""))
            except ValueError:
                return True
            shell = len(words) == 3 and Path(words[0]).name in {"zsh", "bash", "sh"} and words[1] in {"-c", "-lc"}
            if reads is None or not shell or not reads(words[2], Path(top)):
                return True
    return False


def ended_foreign(tid: str) -> tuple[float, set[str]]:
    """(time, absolute paths) = the files the Codex end-of-turn Git check (codex/hooks/session_touch.py) last found
    uncommitted and not written during this thread's tool calls. (0, {}) when it left no names."""
    root = Path(os.environ.get("CODEX_SESSION_TOUCH_STATE_DIR") or Path.home() / ".codex/state/claude-config-session-touch")
    p = root / (hashlib.sha256(tid.encode("utf-8")).hexdigest() + ".foreign")
    try:
        row = json.loads(p.read_text(encoding="utf-8").split("\n")[1])
        return float(row["at"]), {str(Path(top) / rel) for top, rels in row["paths"].items() for rel in rels}
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return 0.0, set()


def git_findings(cwd: str | None, changed: list[str], windows=(), *, thread=None, tid="", receipts=(), delegated=(), custody=(), notes=None) -> list[str]:
    """Uncommitted files this thread changed and commits not pushed, in the repos it touched. A file made by a shell
    command is not in the record's file changes (measured), so a dirty path in those repos whose mtime falls inside one of
    the thread's turns also counts (another session writing in the same minutes keeps the thread too = the safe side)."""
    repos: dict[str, list[str]] = {}
    for path in [*(changed or []), *([cwd] if cwd else [])]:
        d = Path(path)
        d = d if d.is_dir() else d.parent
        if not d.is_dir():
            continue
        rc, top = _git(d, "rev-parse", "--show-toplevel")
        if rc == 0 and top:
            repos.setdefault(top, [])
            if path != cwd:
                repos[top].append(path)
    out = []
    own = own_writes(thread) if thread else {}
    judged, not_own = ended_foreign(tid) if tid else (0.0, set())
    for top, paths in sorted(repos.items()):
        shared = str(Path(top) / "SESSION.md")
        paths_to_check = paths
        if (receipts or delegated) and thread and shared in paths and _git(top, "status", "--porcelain", "--", shared)[1]:
            delivered = close_settlement.shared_row_delivered(Path(top), thread, tid, receipts, delegated)
            if delivered:
                if notes is not None:
                    notes.append(f"{shared}: 自窓の一項目は配送済み、受領 {delivered}")
                residual = close_settlement.foreign_session_residual(Path(top), thread, tid, custody)
                if residual:
                    if notes is not None:
                        notes.append(f"{shared}: 他の全差分の版・mode・担当を独立照合、受領 {residual}")
                else:
                    out.append(f"{shared}: 配送済みの一項目以外に未コミット差分がある。"
                               "受領前を含む自窓の書込み、または残差全体の別担当を確定できず保留")
                # Only the per-file status below is replaced. Both branches accounted for
                # the still-dirty file above; all other paths and the Git publication gate remain.
                paths_to_check = [path for path in paths if path != shared]
        wrote = shell_may_have_written(thread, top)
        others = [] if wrote else [path for path in paths_to_check if only_others_lines(top, path, own.get(path))]
        if others:
            paths_to_check = [path for path in paths_to_check if path not in others]
            if notes is not None:
                notes.extend(f"{path}: 未 commit の差分に、 この thread が書いた行は無い = 別の窓の変更" for path in others)
        if paths_to_check:
            rc, dirty = _git(top, "status", "--porcelain", "--", *paths_to_check)
            if rc:
                out.append(f"{top}: 作業したパスの Git 状態を読み取れない")
            elif dirty:
                out.append(f"{top}: この thread が変えた file に commit されていない変更がある ({len(dirty.splitlines())} 件)")
        if windows:
            try:
                raw = close_settlement.git(Path(top), "status", "--porcelain=v1", "-z", "--no-renames", "-uall")
                hits = []
                for record in raw.split("\0"):
                    if not record:
                        continue
                    rel = record[3:]
                    p = Path(top) / rel
                    if str(p) in paths and str(p) not in others:  # others = it may still have written there from a shell
                        continue
                    try:
                        mtime = p.lstat().st_mtime
                    except FileNotFoundError:
                        hits.append(rel)
                        continue
                    if any(start <= mtime <= end for start, end in windows):
                        if not wrote and str(p) in not_own and max(mtime, p.lstat().st_ctime) <= judged:
                            if notes is not None:
                                notes.append(f"{p}: 終了時の Git の検査が、 この thread の道具の時間に書かれていないと記録した")
                            continue
                        hits.append(rel)
                if hits and custody and (receipts or delegated):
                    cleared = close_settlement.covered_time_hits(Path(top), hits, custody)
                    if notes is not None:
                        for path, receipt_id in sorted(cleared.items()):
                            notes.append(f"{path}: 時刻だけの結び付き。基点・現物・modeが別担当の受領 {receipt_id} と一致")
                    hits = [path for path in hits if path not in cleared]
                    if cleared:  # 保全の受領は中身の所在を言うだけ = 作業ツリーの現物の処置は別に要る
                        cdisp = worktree_dispositions(top, sorted(cleared))
                        bare = [path for path in sorted(cleared) if not cdisp.get(path)]
                        if bare:
                            out.append(f"{top}: 保全の受領はあるが、 作業ツリーに残る現物の処置が記録されていない "
                                       f"({len(bare)} 件: " + ", ".join(bare[:5]) + ")" + DISPOSE_HINT)
                if hits:  # 持ち主と期日の記録 (keep・handoff) だけが外す。 「戻してよい」 は保全の照合 (上) と組んだときだけ
                    disp = worktree_dispositions(top, hits)
                    owned = {path: d for path, d in disp.items() if d and d.get("type") in ("keep", "handoff")}
                    if notes is not None:
                        for path, d in sorted(owned.items()):
                            notes.append(f"{path}: 作業ツリーの現物の処置の記録 = {d.get('type')}"
                                         + (f" (期日 {d['until']})" if d.get("until") else ""))
                    hits = [path for path in hits if path not in owned]
                if hits:
                    out.append(f"{top}: この thread の turn の間の変更を含む Git 差分の所有が未確定 "
                               f"({len(hits)} 件: " + ", ".join(hits[:5]) + ")" + DISPOSE_HINT)
            except (OSError, ValueError, subprocess.SubprocessError):
                out.append(f"{top}: 作業時間帯の Git 差分を照合できない")
        rc, ahead = _git(top, "rev-list", "--count", "@{u}..HEAD")
        if rc == 0 and ahead.isdigit() and int(ahead) > 0:
            out.append(f"{top}: upstream に push されていない commit が {ahead} 件ある")
        elif rc != 0 and _git(top, "remote")[1]:
            out.append(f"{top}: 今の branch に upstream が無い (push 先を確かめられない)")
    return out


# ---------------------------------------------------------------- the judgment

def judge(tid: str, thread: dict, row: dict | None, links: dict, evidence: str | None = None,
          queued: int | None = 0, sandbox: dict | None = None, git: list[str] | None = None,
          app_wrap_turns: dict[int, set[str]] | None = None, records=()) -> dict:
    """Facts and keep-reasons for one thread. closable = no reason; wrap_only = the only reason is the missing wrap."""
    turns = thread.get("turns") or []
    reasons, notes = [], []
    last = turns[-1] if turns else {}
    status = last.get("status")
    noted = None
    for stamp in links.get("wrap_notes") or ():
        try:
            noted = max(noted or 0.0, _dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
        except ValueError:
            continue
    cut_by_own_archive = (status == "interrupted" and noted is not None and bool((row or {}).get("archived"))
                          and float(last.get("startedAt") or 0) <= noted)
    if turn_running(last) and not cut_by_own_archive:
        reasons.append("動いている (最後の turn が終わっていない)")
    elif cut_by_own_archive:
        notes.append(f"最後の turn は締めの記録 ({iso(noted)}) の後の自分の archive で切れた")
    elif status in ("interrupted", "failed"):
        reasons.append(f"最後の turn が途中で止まった ({status}) = 中身を読んで判断する")
    if queued is None:
        reasons.append("予約された message の有無が読めない (queue の DB)")
    elif queued:
        reasons.append(f"予約された message が {queued} 件ある (次の turn がまだ)")
    agent_msgs = [it for it in last.get("items") or [] if it.get("type") == "agentMessage"]
    why = asks_owner(agent_msgs[-1] if agent_msgs else None)
    if why:
        reasons.append("本人待ち: " + why)
    users = [(n, it) for n, tu in enumerate(turns) for it in tu.get("items") or [] if it.get("type") == "userMessage"]
    conversational = len([u for u in users if not is_wrap_input(u[1])]) > 1
    ended = last.get("completedAt")
    # The grace runs from the last turn the person may have started, not from the wrap the parent asked for after it.
    talked = next((tu.get("completedAt") for n, tu in reversed(list(enumerate(turns)))
                   if not asked_by_parent(tu, n, app_wrap_turns)), None)
    if conversational and talked and (now_ts() - float(talked)) < grace_min() * 60:
        reasons.append(f"本人と話している途中かもしれない (会話の窓で、 親の締めの頼みでない最後の turn の終わり {iso(talked)} から {grace_min():g} 分たっていない)")
    # board
    accepted_link = False
    if links.get("unreadable"):
        reasons.append("掲示板の証拠の一部を読み取れない")
    for pending in links.get("local_deliveries", ()):
        reasons.append("掲示板の手元の配送を確認してください: " + pending)
    for r in links.get("requests", []):
        if r["status"] in CLOSED_BOARD:
            accepted_link = accepted_link or r["status"] == "accepted"
            continue
        if r.get("note_handoffs"):
            notes.extend(f"{r['request']}: 引継ぎの記録 {proof['note']} は依頼 {proof['request']} で正式引受 {proof['claim']}"
                         for proof in r["note_handoffs"])
            continue
        if r.get("let_go"):
            notes.append(f"{r['request']}: 引き受けを手放した ({r['let_go']}) = 続きは掲示板に残る")
            continue
        if r.get("mention_only"):
            notes.append(f"{r['request']}: 本文中の言及、正式な手番は他の窓")
            continue
        if r.get('corrected_unclaimed'):
            correction = r['corrected_unclaimed']
            notes.append(f"{r['request']}: 未着手の誤宛先、訂正版 {correction['replacement']} の受領 {correction['receipt']}")
            continue
        if r.get('retired_standing_role'):
            proof=r['retired_standing_role']
            if proof.get('disposition'):
                notes.append(f"{r['request']}: 旧窓に現在の手番がないことを、現担当の記録 {proof['witness']} と照合記録 {proof['handoff']} で確認")
            else:
                notes.append(f"{r['request']}: 退任した常駐役の追跡は {proof['tracker']} が {proof['handoff']} で引受")
            continue
        if r.get("settled_review"):
            proof = r["settled_review"]
            notes.append(f"{r['request']}: 担当は {proof['reviewer']} に移管済み、旧窓分の受領 {proof['receipt']}")
            continue
        reasons.append(f"掲示板の依頼が開いている: {r['project']}/{r['thread']} ({r['status']}、 結び付き = {'・'.join(r['how'])})")
    for r in links.get("next", []):
        reasons.append(f"次の依頼がある: {r['project']}/{r['thread']} (宛先 {r['role']}、 まだ誰も引き受けていない)")
    # work dir
    cwd = thread.get("cwd") or (row or {}).get("cwd")
    kind = dir_kind(cwd)
    wrap_state = "n/a"
    wrap_missing = False
    delegated = app_wrap_turns or {}
    attempts = wrap_attempts(turns, tid, delegated, records)
    barrier, original = wrap_barrier(turns, attempts, delegated, records, links.get('completed_wrap_readback'))
    attempt = attempts[-1] if attempts else None
    wrap_problem = None
    if barrier:
        if barrier == "gate_failed" and (not attempt["trusted"] or attempt["gate_status"] == "unverified"):
            reasons.append("元の子側判定は失敗し、後続ターンの受付または実行結果を確認できない")
        attempt = original
        wrap_state = barrier
        wrap_problem = {
            "retry_pending": "再試行の受付、既存ターンより後の記録、または同じ依頼の子側判定を確認できない",
            "held": "親の記録でこの締めターンは明示保留",
            "gate_failed": "同じ窓の子側の締め判定が失敗した記録がある",
        }[barrier]
    elif kind == "sealed":
        st = (sandbox or {}).get("state")
        if st == "collected" and not (sandbox or {}).get("changed"):
            notes.append(f"封じた sandbox = wrap は頼まない (回収済み {sandbox.get('collected_at', '?')[:16]}、 回収の後の変化なし)")
        elif st == "closed":
            notes.append("封じた sandbox = wrap は頼まない (台帳で閉じた)")
        elif sandbox is None:
            reasons.append("封じた sandbox の回収の台帳が読めない (make-review-sandbox.py status)")
        else:
            reasons.append(f"封じた sandbox が回収されていない・回収の後に変わった (台帳の状態 = {st}、 変化 {sandbox.get('changed')})")
        if not accepted_link and not evidence:
            notes.append("掲示板の受け取り済みの依頼に結び付かない (sandbox の回収を完了の根拠にする)")
    elif kind == "gone":
        notes.append(f"作業 dir が無い ({cwd}) = wrap はできない")
        if not accepted_link and not evidence:
            reasons.append("完了の根拠が機械に見えない (作業 dir が無く、 掲示板の受け取り済みの依頼にも結び付かない) = 指揮役が --evidence で渡す")
    else:
        if attempt is None and noted is not None:
            later = [it for tu in turns if float(tu.get("startedAt") or 0) > noted for it in tu.get("items") or []
                     if unwrapped_work(it)]
            if later:
                wrap_state, wrap_missing = "stale", True
                reasons.append(f"締めの記録の後にこの thread が file を変えた・commit した・依頼を動かした ({len(later)} 件)")
            else:
                wrap_state = f"締めの記録 {iso(noted)}"
        elif attempt is None:
            wrap_state, wrap_missing = "missing", True
            reasons.append("wrap の記録が無い (wrap skill を頼んで終わった turn が無い)")
        elif not attempt["trusted"] or attempt["gate_status"] == "unverified":
            wrap_state, wrap_problem = "unverified", "締めの受付または子側判定の実行結果を確認できない"
        elif not attempt["completed"]:
            wrap_turn = attempt["index"]
            wrap_state, wrap_missing = "unfinished", True
            reasons.append(f"wrap の turn が終わっていない ({turns[wrap_turn].get('status')})")
        else:
            wrap_turn = attempt["index"]
            later = [it for tu in turns[wrap_turn + 1:] for it in tu.get("items") or [] if unwrapped_work(it)]
            if later:
                wrap_state, wrap_missing = "stale", True
                reasons.append("wrap の後にこの thread が file を変えた・commit した・依頼を動かした ("
                               f"{len(later)} 件) = その分は wrap されていない")
            else:
                wrap_state = f"turn {wrap_turn + 1}"
        if not accepted_link and not evidence:
            reasons.append("完了の根拠が機械に見えない (掲示板の受け取り済みの依頼に結び付かない) = 指揮役が最後の報告を読み、 --evidence で渡す")
    for g in git or []:
        reasons.append("git: " + g)
    last_id = last.get("id")
    retryable = (kind == "work" and wrap_state == "gate_failed" and not reasons
                 and isinstance(attempt["turn"], str) and bool(re.fullmatch(NATIVE_ID, attempt["turn"]))
                 and sum(turn.get("id") == attempt["turn"] for turn in turns) == 1
                 and isinstance(last_id, str) and bool(re.fullmatch(NATIVE_ID, last_id))
                 and sum(turn.get("id") == last_id for turn in turns) == 1)
    if wrap_problem:
        reasons.append(wrap_problem)
    others = [r for r in reasons if not r.startswith(("wrap の記録が無い", "wrap の turn が終わっていない", "wrap の後に"))]
    return {"thread": tid, "title": (row or {}).get("name") or thread.get("name") or (row or {}).get("title") or "",
            "cwd": cwd, "kind": kind, "turns": len(turns), "last_status": status, "last_end": ended,
            "last_turn_id": last_id,
            "wrap": wrap_state, "wrap_attempt": attempt, "wrap_retry": retryable, "git_pending": bool(git),
            "board": links.get("requests", []), "next": links.get("next", []),
            "evidence": evidence, "reasons": reasons, "notes": notes,
            "closable": not reasons, "wrap_only": wrap_missing and not others}


def changed_paths(thread: dict) -> list[str]:
    out = []
    for tu in thread.get("turns") or []:
        for it in tu.get("items") or []:
            if it.get("type") != "fileChange":
                continue
            ch = it.get("changes")
            if isinstance(ch, str):
                out += re.findall(r"'path': '([^']+)'", ch)
            elif isinstance(ch, list):
                out += [c.get("path") for c in ch if isinstance(c, dict) and c.get("path")]
    return sorted(set(out))


def evaluate(tid: str, roots, evidence=None, row=None, threads_cache=None, ids_cache=None) -> dict:
    thread = read_thread(tid)
    if row is None:
        rows = state_rows([tid]) or []
        row = rows[0] if rows else None
    threads = threads_cache if threads_cache is not None else board_threads(roots)
    ids = ids_cache if ids_cache is not None else all_ids()
    unique8 = sum(1 for i in ids if i.startswith(tid[:8])) == 1 if ids else False
    links = board_links(tid, threads, unique8)
    links["local_deliveries"] = local_board_deliveries(tid, roots, threads)
    cwd = thread.get("cwd") or (row or {}).get("cwd")
    kind = dir_kind(cwd)
    sandbox = sandbox_state(cwd) if kind == "sealed" else None
    git_notes = []
    git = git_findings(cwd, changed_paths(thread), active_windows(thread), thread=thread, tid=tid,
                       receipts=links.get("settlements", []), delegated=links.get("delegated", []),
                       custody=links.get("custody", []), notes=git_notes) if kind == "work" else []
    records = ledger_records(tid)
    ev = evidence or next((r.get("evidence") for r in reversed(records) if r.get("evidence")), None)
    delegated = verified_wrap_turns(tid, thread, read_thread)
    if any((e.get('references') or [])[:2]==[COMPLETION_READBACK,tid] for b in threads for e in b['events']):
        links['completed_wrap_readback'] = current_completed_wrap(tid,thread,records,roots,delegated,read_thread)
    res = judge(tid, thread, row, links, ev, queued_count(tid), sandbox, git, delegated, records)
    if links.get('completed_wrap_readback'):
        res['completed_wrap_readback'] = links['completed_wrap_readback']
    res["notes"].extend(git_notes)
    held = held_ids()
    res["held"] = None if held is None else tid in held
    res["archived"] = bool((row or {}).get("archived"))
    if not roots:
        res["notes"].append("掲示板の root が渡されていない = 掲示板の照合をしていない (--board-root)")
    return res


def render(res: dict, verbose=True) -> str:
    if res.get("archived"):
        mark = "📦 archive 済み"
    elif res["closable"]:
        mark = "✅ 畳める"
    elif res.get("wrap_retry"):
        mark = "⏸ 子側の再照合待ち"
    elif res["wrap_only"]:
        mark = "🧹 wrap を頼む番"
    else:
        mark = "⏸ 残す"
    head = f"{mark} {res['thread'][:8]} 「{res['title'][:50]}」 [{res['kind']}] turn {res['turns']} 最後 {res['last_status']} {iso(res['last_end'])}"
    if res.get("held"):
        head += " (アプリか daemon が開いている)"
    lines = [head]
    if verbose or not res["closable"]:
        lines += ["   - " + r for r in res["reasons"]]
    if verbose:
        lines += ["   · " + n for n in res["notes"]]
        for b in res["board"]:
            lines.append(f"   · 掲示板 {b['project']}/{b['thread']} = {b['status']} ({'・'.join(b['how'])})")
        if res.get("evidence"):
            lines.append(f"   · 指揮役の根拠: {res['evidence'][:200]}")
    if res.get("wrap_retry") and not res.get("archived"):
        if res.get("held") is None:
            lines.append("   → 書き手の状態を確認してから元の判定を再照合する")
        else:
            desktop = " --prepare-desktop" if res["held"] else ""
            lines.append(f"   → 元の判定を再照合: python3 {__file__} wrap {res['thread']}"
                         f" --retry-held {res['wrap_attempt']['turn']} --model sol --effort xhigh{desktop}")
    elif res["wrap_only"]:
        lines.append(f"   → 次の一手 = python3 {__file__} wrap {res['thread']}" + (" --evidence '…'" if res.get("evidence") else ""))
    elif res["closable"] and not res.get("archived") and res.get("held"):
        lines.append("   → アプリか daemon が開いている = 外から archive しない (手放してから archive、 またはアプリの中で)")
    elif res["closable"] and not res.get("archived"):
        lines.append(f"   → 次の一手 = python3 {__file__} archive {res['thread']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- actions

def _launch_module():
    spec = importlib.util.spec_from_file_location("codex_app_launch", HERE / "codex-app-launch.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wrap_skill_path(cwd: str) -> str | None:
    Reader, _ = _reader_cls()
    try:
        with Reader(timeout=60) as r:
            got = r.call("skills/list", {"cwds": [cwd]})
    except Exception:
        return None
    for entry in (got or {}).get("data", []):
        for s in entry.get("skills", []):
            if s.get("name") == "wrap" and s.get("enabled", True) and s.get("path"):
                return s["path"]
    return None


QUEUE_NO_MODEL = ("予約 (`codex queue`) の経路は model・effort を渡せない = 送らない。 アプリで閉じてから daemon で頼み直すか、"
                  " アプリでその thread の model・effort を選んでから --model / --effort なしの --writer app で頼む")


def send_wrap(tid: str, cwd: str, writer: str, model: str = "", effort: str = "",
              *, prompt: str = WRAP_TEXT, on_started: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """Start the wrap turn. model / effort (the rule's wrap model, e.g. a cheaper one than the thread worked on) go into
    turn/start, which overrides them for this turn and the later ones (the thread is archived after the wrap). The queued
    path (`codex queue`) takes only the text, so with a model or effort asked it does not send.
    Retry callers receive the native turn ID only from a successful daemon turn/start response.
    """
    m = _launch_module()
    cli = m.codex_cli()
    if writer == "app":
        if model or effort or on_started is not None:
            return False, QUEUE_NO_MODEL
        if not cli:
            return False, "Codex の CLI が見つからない"
        ok, out = m.queue_message(cli, tid, prompt)
        return ok, "予約した" + m.HANDED[m.hand_to_app(tid)] if ok else out
    sock = m.daemon_socket(start=True)
    if not sock:
        return False, "共有の Codex daemon に繋がらない (--writer app で予約する)"
    skill = wrap_skill_path(cwd)
    w = m.WS(sock)
    try:
        w.call("initialize", {"clientInfo": m.CLIENT})
        w.send({"method": "initialized"})
        try:
            w.call("thread/resume", {"threadId": tid})
        except RuntimeError as e:
            if "active writer" in str(e) and (model or effort or on_started is not None):
                return False, "アプリが開いている = " + QUEUE_NO_MODEL
            if "active writer" in str(e) and cli:
                ok, out = m.queue_message(cli, tid, prompt)
                return ok, ("アプリが開いている = 予約した (アプリが次の turn として走らせる)" if ok else out)
            return False, f"daemon で開けない ({e})"
        inp = [{"type": "text", "text": prompt}]
        if skill:
            inp.append({"type": "skill", "name": "wrap", "path": skill})
        turn = {"threadId": tid, "input": inp}
        if model:
            turn["model"] = model
        if effort:
            turn["effort"] = effort
        response = w.call("turn/start", turn)
        if on_started is not None:
            accepted = response.get("turn") if isinstance(response, dict) else None
            received_turn = accepted.get("id") if isinstance(accepted, dict) else None
            if not isinstance(received_turn, str) or not re.fullmatch(NATIVE_ID, received_turn):
                return False, "daemon の turn/start 応答からターンの完全 ID を確認できない"
            on_started(received_turn)
    finally:
        w.close()
    return True, ("daemon で wrap の turn を始めた" + ("" if skill else " (wrap skill の path が引けず、 依頼文だけ)")
                  + (f" (指定 = model {model or '指定なし'}・effort {effort or '指定なし'})" if model or effort else ""))


FAMILY_WORD_RE = re.compile(r"^[a-z]+$")


def wrap_model(model: str) -> tuple[str, str]:
    """(id, '') for the wrap turn's model: a family word ('sol') = the newest listed version on this machine (the
    launcher's best-model), so the rule that names the wrap model names no version that goes stale; ('', why) when that
    is unknown (no guess). An id stays as it is."""
    m = (model or "").strip()
    if not m or not FAMILY_WORD_RE.match(m.lower()):
        return m, ""
    best, why = _launch_module().best_model(m.lower())
    return (best, "") if best else ("", why)


def recheck_child_gate(tid, gate, roots, *, on_current=None):
    """Run the existing board predicate from a fresh snapshot, without claiming the child's identity."""
    path = Path(gate["root"])
    if path not in {Path(root).resolve() for root in roots}:
        return "子側が照合した掲示板を完全に指定してください。"
    engine_path = board_engine_path().resolve()
    spec = importlib.util.spec_from_file_location("codex_close_board_engine", engine_path)
    if spec is None or spec.loader is None:
        raise ValueError("掲示板の正規エンジンを読み取れない")
    engine = importlib.util.module_from_spec(spec)
    directory = str(engine_path.parent)
    sys.path.insert(0, directory)
    try:
        spec.loader.exec_module(engine)
        from board_wrap_settlement import verified_handoffs

        with engine.snapshot(path, fresh=True) as checkout:
            events = engine.read(checkout)
            if any(issue.unscoped for issue in events.invalid):
                return "掲示板の依頼の範囲を確定できない。"
            now = engine.view.now_utc()
            threads = engine.view.derive(events, now)
            targets = [key for key, thread in threads.items()
                       if (thread.get("workflow") or {}).get("request_id") == gate["request"]]
            invalid = {key for issue in events.invalid for key in issue.keys}
            if len(targets) != 1 or targets[0] in invalid:
                return "子側が判定した同じ依頼を照合できない。"
            target = targets[0]
            state = engine.reduce_workflow(threads[target]["events"], now)
            others = (engine.reduce_workflow(thread["events"], now) for key, thread in threads.items()
                      if key != target and (thread.get("workflow") or {}).get("request"))
            released = verified_handoffs(threads, now, tid, audience=engine.bc.load(checkout)["audience"],
                                         damaged=False, invalid_keys=invalid)
            ids = all_ids()

            def resolve_prefix(prefix):
                matches = [known for known in ids or () if known.startswith(prefix)]
                return matches[0] if len(matches) == 1 else None

            why = engine.wrap_ready_error(state, others, {"agent": "codex", "session_id": gate["role"]},
                                          tid, resolve_prefix, released=released)
            if why or on_current is None:
                return why
            if engine.bc.load(checkout)['audience'] != 'owner':
                return "完了照合は所有者の掲示板で確認してください。"
            from board_local_outbox import pending_for_window
            if pending_for_window(path, events, tid, engine.reduce_workflow):
                return "この窓に未配送の掲示板投稿があります。"
            return on_current([{'root':path, 'events':entry['events'], 'complete':key not in invalid}
                               for key,entry in threads.items()])
    finally:
        sys.path.remove(directory)


def current_completed_wrap(tid, thread, records, roots, delegated, reader):
    """The old success and today's open work must agree in the same fresh board snapshot."""
    turns = thread.get('turns') or []
    if not turns or any(r.get('event') in ('wrap_hold','wrap_retry_reserved') for r in records):
        return None
    status, gate = wrap_gate(turns[-1],tid)
    if status != 'passed' or not gate:
        return None
    confirmation = []
    def inspect(entries):
        proof = verified_completed_wrap(tid,thread,records,entries,delegated,reader)
        if proof:
            confirmation.append(proof)
            return None
        return "完了した締めの送受信と成果報告を照合できません。"
    try:
        reason = recheck_child_gate(tid,gate,roots,on_current=inspect)
    except (ImportError, OSError, ValueError, RuntimeError, TypeError, KeyError, TimeoutError, subprocess.SubprocessError):
        return None
    return confirmation[0] if not reason and len(confirmation)==1 else None


@contextmanager
def wrap_retry_lock(tid):
    import fcntl
    ledger = ledger_path()
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.with_name(f"{ledger.name}.{tid}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def cmd_hold_wrap(a):
    if not re.fullmatch(NATIVE_ID, a.thread) or not re.fullmatch(NATIVE_ID, a.turn):
        print("⛔ 窓と締めターンの完全な ID が必要です。", file=sys.stderr)
        return 1
    try:
        with wrap_retry_lock(a.thread):
            result = evaluate(a.thread, board_roots(a.board_root))
            attempt = result.get("wrap_attempt") or {}
            if result.get("thread") != a.thread or attempt.get("turn") != a.turn or not attempt.get("trusted"):
                print("⛔ 同じ窓の締めターンを照合できない。", file=sys.stderr)
                return 1
            ledger_append({"event": "wrap_hold", "thread": a.thread, "turn": a.turn})
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        print(f"⛔ 明示保留を記録できない ({exc})", file=sys.stderr)
        return 1
    print(f"{a.thread} の締めターン {a.turn} の明示保留を記録しました。")
    return 0


def cmd_retry_wrap(a):
    tid, turn = a.thread, a.retry_held
    if not re.fullmatch(NATIVE_ID, tid) or not re.fullmatch(NATIVE_ID, turn):
        print("⛔ 再試行には窓と保留ターンの完全な ID が必要です。", file=sys.stderr)
        return 1
    roots = board_roots(a.board_root)

    def current():
        result = evaluate(tid, roots, a.evidence)
        attempt = result.get("wrap_attempt") or {}
        if (result.get("thread") != tid or result.get("archived") or not result.get("wrap_retry")
                or attempt.get("turn") != turn):
            raise ValueError("元の保留ターンまたは現在の準備と担当を確認できない")
        if a.prepare_desktop:
            if result.get("held") is not True or not a.model or not a.effort:
                raise ValueError("Desktop の書き手と指定するモデル・effort を確認してください")
        elif a.writer != "daemon" or result.get("held") is not False:
            raise ValueError("書き手の解放を待つか、正式な Desktop 経路を使ってください")
        return result, attempt["gate"]

    try:
        with wrap_retry_lock(tid):
            if any(r.get("event") == "wrap_retry_reserved" and r.get("turn") == turn for r in ledger_records(tid)):
                raise ValueError("同じ保留ターンの再試行は予約済み。受付を読み戻してください")
            before, gate = current()
            if why := recheck_child_gate(tid, gate, roots):
                raise ValueError(why)
            model, why = wrap_model(a.model or "sol")
            effort = a.effort or "xhigh"
            if why:
                raise ValueError(f"締めのモデルを確認できない ({why})")
            result, latest_gate = current()
            if latest_gate != gate or result["last_turn_id"] != before["last_turn_id"]:
                raise ValueError("照合中に窓の履歴が変わりました")
            asked = now_ts()
            nonce = secrets.token_hex(16)
            writer = "desktop" if a.prepare_desktop else "daemon"
            ledger_append({"event": "wrap_retry_reserved", "thread": tid, "turn": turn, "writer": writer,
                           "gate": gate, "asked_ts": asked, "nonce": nonce, "after": result["last_turn_id"]})
            prompt = RETRY_PROMPT_PREFIX + nonce
            if a.prepare_desktop:
                print(json.dumps({"threadId": tid, "prompt": prompt, "model": model, "thinking": effort},
                                 ensure_ascii=False))
                return 0
            confirmed = []
            ok, message = send_wrap(tid, result["cwd"], "daemon", model, effort, prompt=prompt,
                                    on_started=confirmed.append)
            if not ok or len(confirmed) != 1:
                print(f"⛔ 再試行の受付を確認できない ({message})。予約は保持してください。", file=sys.stderr)
                return 2
            ledger_append({"event": "wrap_asked", "thread": tid, "asked_ts": asked, "title": result["title"],
                           "writer": "daemon", "model_asked": model, "effort_asked": effort, "how": message,
                           "retry_of": turn, "nonce": nonce, "received_turn": confirmed[0]})
    except (OSError, EOFError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        print(f"⛔ 締めの再試行を保留 ({exc})", file=sys.stderr)
        return 1
    print(f"{tid} の保留ターン {turn} に対する再試行を送りました。同じ窓で wait と check を行ってください。")
    return 0


def cmd_wrap(a) -> int:
    more = list(getattr(a, "more", None) or [])
    if more and (getattr(a, "retry_held", None) or getattr(a, "prepare_desktop", False)):
        print("⛔ 再試行は窓を 1 つずつ。", file=sys.stderr)
        return 2
    if getattr(a, "retry_held", None):
        return cmd_retry_wrap(a)
    if getattr(a, "prepare_desktop", False):
        print("⛔ --prepare-desktop には --retry-held が必要です。", file=sys.stderr)
        return 2
    if more:  # each window by itself: one that is kept does not hold the others
        return max(cmd_wrap(argparse.Namespace(**{**vars(a), "thread": t, "more": []})) for t in [a.thread, *more])
    tid = resolve(a.thread)
    res = evaluate(tid, board_roots(a.board_root), a.evidence)
    if not res["wrap_only"]:
        print(render(res))
        print("⛔ wrap を頼むのは残す理由が「wrap の記録が無い」 だけのとき = 頼まない", file=sys.stderr)
        return 1
    model, why = wrap_model(a.model or "")
    if why:
        print(f"⛔ wrap の model {a.model} の最新の版が分からない ({why}) = 頼まない。 版つきの id を --model に渡す", file=sys.stderr)
        return 2
    ok, msg = send_wrap(tid, res["cwd"], a.writer, model, a.effort or "")
    if not ok:
        print(f"⛔ wrap を頼めない: {msg}", file=sys.stderr)
        return 2
    ledger_append({"event": "wrap_asked", "thread": tid, "title": res["title"], "writer": a.writer, "how": msg,
                   "model_asked": model, "effort_asked": a.effort or "",
                   "evidence": a.evidence, "asked_ts": now_ts(), "asked_by": asking_window()})
    if not (model or a.effort):
        print("  (model・effort の指定なし = thread の今の model で走る。 規則が wrap の model を決めていれば --model / --effort で渡す)")
    print(f"→ {tid[:8]} に wrap を頼んだ ({msg})")
    print(f"→ 同じ turn に Bash の run_in_background で: python3 {__file__} wait {tid}"
          + "".join(f" --board-root '{r}'" for r in (a.board_root or [])))
    return 0


def asking_window() -> dict:
    """The window that asks for the wrap = the one to be told when it ends. Both ids in the environment (one product
    started by the other) name no single window."""
    codex, claude = os.environ.get("CODEX_THREAD_ID") or "", os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if bool(codex) == bool(claude):
        return {}
    return {"agent": "codex", "id": codex} if codex else {"agent": "claude", "id": claude}


def app_wraps(now: float) -> list[dict]:
    """Wrap requests one Codex window sent to another with the app's own tool (they leave no ledger line): the latest
    verified one of each open thread. Read from the thread itself, the sender checked by verified_wrap_turns."""
    out = []
    for row in state_rows(unarchived_interactive=True) or []:
        tid = row["id"]
        stamp = row.get("recency_at") or row.get("updated_at") or 0
        if isinstance(stamp, (int, float)) and stamp and now - stamp > TELL_DAYS * 86400:
            continue
        try:
            thread = read_thread(tid)
            verified = verified_wrap_turns(tid, thread, read_thread)
        except Exception:
            continue  # unreadable now = read again in the next round
        turns = thread.get("turns") or []
        at = max((n for n, tu in enumerate(turns) if asked_by_parent(tu, n, verified)), default=None)
        if at is None or not isinstance(turns[at].get("startedAt"), (int, float)):
            continue
        # `codex queue` carries no sender: a wrap typed by hand that way is listed with its owner unknown ("")
        source = next((d[0] for d in map(wrap_delegation, turns[at].get("items") or []) if d), "") if at in verified else ""
        out.append({"thread": tid, "title": row.get("title") or "", "asked_ts": turns[at]["startedAt"],
                    "asked_by": {"agent": "codex", "id": source}})
    return out


def open_wraps(now: float) -> list[dict]:
    """The latest wrap request of each thread that is not settled: the ledger's (cmd_wrap) and the app tool's
    (app_wraps). It stays here after its end was reported, until the thread reads back as archived. `told` = the states
    already reported for that request, each with its time."""
    p, last, told, moved = ledger_path(), {}, {}, {}
    for line in p.read_text(encoding="utf-8").splitlines() if p.exists() else []:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t, ev = r.get("thread"), r.get("event")
        if ev == "wrap_asked":
            last[t] = r
        elif ev == "wrap_told":
            told.setdefault((t, int(float(r.get("asked_ts") or 0))), {})[r.get("state")] = float(r.get("told_ts") or 0)
        elif ev == "wrap_owner":
            moved[(t, int(float(r.get("asked_ts") or 0)))] = r.get("to") or {}
        elif ev in ("wrap_retry_reserved", "wrap_hold"):
            last.pop(t, None)  # the held-turn recovery has its own steps and its own watch
    for r in app_wraps(now):
        t, at, mine = r["thread"], float(r["asked_ts"]), last.get(r["thread"]) or {}
        if mine and not r["asked_by"]["id"]:
            # the turn of this tool's own queued request looks the same, and its ledger line knows who asked: only a turn
            # that began after that request's end was reported is another one
            if at <= (told.get((t, int(float(mine.get("asked_ts") or 0))), {}).get("ended") or float("inf")):
                continue
        if at > float(mine.get("asked_ts") or 0):
            last[t] = r
    out = []
    for t, r in last.items():
        at = float(r.get("asked_ts") or 0)
        if now - at < TELL_DAYS * 86400:
            out.append(dict(r, told=told.get((t, int(at)), {}), asked_by=moved.get((t, int(at))) or r.get("asked_by") or {}))
    return out


def wrap_row(r: dict, roots, now: float) -> dict | None:
    """One asked wrap as a line of the asking window's own list: what state it is in, who moves next, by when. None =
    the thread reads back as archived, which is the only end of the duty (a report of the end is not)."""
    tid, asked = r["thread"], float(r["asked_ts"])
    row = (state_rows([tid]) or [{}])[0]
    if row.get("archived"):
        return None
    title = (str(r.get("title") or "").strip().splitlines() or [""])[0][:40]
    out = {"view": "asked-wrap", "thread": tid, "title": title, "asked_at": iso(asked),
           "owner": (r.get("asked_by") or {}).get("id") or "unknown"}
    turns = [t for t in read_thread(tid).get("turns") or [] if (t.get("startedAt") or 0) >= asked - 5]
    if not turns or turn_running(turns[-1]) or queued_count(tid):
        due = asked + TELL_LATE_S
        state = "始まっていない" if not turns else "走っている" if turn_running(turns[-1]) else f"途中で止まった ({turns[-1].get('status')})"
        nxt = "終わるのを待つ" if now < due else "窓を開いて、 止まっている所を見る"
    else:
        due = max(float(turns[-1].get("completedAt") or asked), r["told"].get("ended") or 0) + TELL_AGAIN_S
        res = evaluate(tid, board_roots(roots))
        state = "終わった"
        if res["closable"] and res.get("held") is False:
            nxt = "archive して、 閉じたのを読み戻す"
        elif res["closable"]:
            nxt = "アプリがこの窓を開いている = アプリの中で archive するか、 放した後に archive して読み戻す"
        elif all(x.startswith(CLOCK_REASON) for x in res["reasons"]):
            nxt = "時計の待ちだけ = 過ぎたら archive"
        else:
            nxt = "残す理由をそれぞれの相手に渡す: " + " / ".join(res["reasons"])[:300]
    return dict(out, state=state, next=nxt, due=iso(due), overdue=now >= due)


def wrap_rows(roots, by: str = "", now: float | None = None) -> list[dict]:
    """The asking window's list of wraps it still owes a close, read from this machine's records alone: it needs no
    other window's watch, so the duty and its time survive when that watch is stopped (`by` = the asking window)."""
    now = now_ts() if now is None else now
    out = []
    for r in open_wraps(now):
        if by and (r.get("asked_by") or {}).get("id") not in (by, "", None):  # an unknown owner shows on every list
            continue
        try:
            row = wrap_row(r, roots, now)
        except Exception as e:  # unreadable now is not settled
            row = {"view": "asked-wrap", "thread": r["thread"], "title": str(r.get("title") or "")[:40],
                   "asked_at": iso(float(r["asked_ts"])), "owner": (r.get("asked_by") or {}).get("id") or "unknown",
                   "state": f"読めない ({type(e).__name__})", "next": "読み直す。 続くなら窓を開く", "due": iso(now), "overdue": True}
        if row:
            out.append(row)
    return out


def cmd_wraps(a) -> int:
    rows = wrap_rows(a.board_root or [], a.by)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    for r in [] if a.json else rows:
        print(f"{'⏰' if r['overdue'] else '⏳'} {r['thread'][:13]} 「{r['title']}」 | {r['state']} | 担当 {r['owner'][:13]} | 期限 {r['due']} | {r['next']}")
    if not rows and not a.json:
        print("(頼んで閉じていない締めなし)")
    return 1 if rows else 0


def cmd_reassign(a) -> int:
    """Move the duty of one asked wrap to another window (measured: the window that asked was closed while the app held the
    thread open, and the list kept a closed window as its owner). One ledger line; nothing is sent."""
    tid, now = resolve(a.thread), now_ts()
    r = next((r for r in open_wraps(now) if r["thread"] == tid), None)
    if r is None or (state_rows([tid]) or [{}])[0].get("archived"):
        print(f"⛔ {tid[:13]} は、 頼んで閉じていない締めの一覧に無い (`wraps` で見る) = 移すものが無い", file=sys.stderr)
        return 1
    to = asking_window()
    if a.to:
        if not re.fullmatch(NATIVE_ID, a.to.strip().lower()):
            print("⛔ --to は窓の完全な id で渡す", file=sys.stderr)
            return 2
        to = {"agent": "codex" if state_rows([a.to.strip().lower()]) else "claude", "id": a.to.strip().lower()}
    if not to:
        print("⛔ 打った窓の id が 1 つに決まらない = --to に担当の窓の完全な id を渡す", file=sys.stderr)
        return 2
    if to["id"] == tid or to["agent"] == "codex" and (state_rows([to["id"]]) or [{}])[0].get("archived"):
        print(f"⛔ {to['id'][:13]} は閉じた窓か、 閉じる窓そのもの = 担当にできない", file=sys.stderr)
        return 1
    old = (r.get("asked_by") or {}).get("id") or "unknown"
    ledger_append({"event": "wrap_owner", "thread": tid, "asked_ts": r["asked_ts"], "from": old, "to": to})
    print(f"→ {tid[:13]} の締めの担当を {old[:13]} から {to['id'][:13]} ({to['agent']}) に移した")
    return cmd_wraps(argparse.Namespace(by=to["id"], board_root=a.board_root, json=False)) and 0


CLOCK_REASON = "本人と話している途中かもしれない"  # the reason that only time removes (judge)


def tell_state(r: dict, roots, now: float) -> tuple[str, str]:
    """('ended' | 'late' | 'again' | '', the message) for one open wrap. '' = nothing to say yet."""
    tid, asked = r["thread"], float(r["asked_ts"])
    if (state_rows([tid]) or [{}])[0].get("archived"):
        return "", ""
    if "again" in r["told"] or ("ended" in r["told"] and now - r["told"]["ended"] < TELL_AGAIN_S):
        return "", ""
    title = (str(r.get("title") or "").strip().splitlines() or [""])[0][:40]
    name = f"「{title or tid[:8]}」 ({tid})"
    engine = "python3 " + str(Path(__file__).resolve())
    dirs = "".join(f" --board-root '{x}'" for x in roots)
    turns = [t for t in read_thread(tid).get("turns") or [] if (t.get("startedAt") or 0) >= asked - 5]
    if not turns or turn_running(turns[-1]) or queued_count(tid):
        if now - asked < TELL_LATE_S or "late" in r["told"]:
            return "", ""
        waiting = queued_count(tid) or 0
        what = ("まだ始まっていません" if not turns else "まだ終わっていません" if turn_running(turns[-1]) or
                turns[-1].get("status") == "completed" else f"途中で止まったままです ({turns[-1].get('status')})")
        return "late", (f"頼んだ締めが {int((now - asked) // 60)} 分たっても{what}: {name}。 "
                        + (f"走らずに残った予約の message が {waiting} 件あります。 " if waiting else "")
                        + "窓を開いて確かめてください。 終われば、 もう 1 度知らせます。")
    res = evaluate(tid, board_roots(roots))
    ended, head = ("again", "まだ閉じていません") if "ended" in r["told"] else ("ended", "頼んだ締めが終わりました")
    if not res["closable"] and [x for x in res["reasons"] if not x.startswith(CLOCK_REASON)] == []:
        return "", ""  # only the clock holds it: say it when it can be closed
    if res["closable"]:
        return ended, (f"{head}: {name}。 照合は「閉じてよい」 です。 次の 1 手 = "
                         f"`{engine} archive {tid}{dirs}` を打ち、 閉じたことを読み戻してください。")
    return ended, (f"{head}: {name}。 まだ残す理由 = " + " / ".join(res["reasons"])[:600]
                     + f"。 それぞれの相手に渡してから `{engine} check {tid}{dirs}` で読み直してください。")


def cmd_tell(a) -> int:
    """Tell each Codex window that asked for a wrap that the turn has ended (or is late), as its next turn. Run it from
    outside the asking window (measured: a Codex window is not woken by its own background command after its turn)."""
    now, sent = now_ts(), 0
    for r in open_wraps(now):
        if (r.get("asked_by") or {}).get("agent") != "codex":
            continue  # a Claude window has its own background watch
        try:
            state, text = tell_state(r, a.board_root or [], now)
        except Exception as e:  # one unreadable thread must not hide the others
            print(f"⚠️ {r['thread'][:8]}: 締めの状態を読めない ({type(e).__name__}) = 次の回に読み直す", file=sys.stderr)
            continue
        if not state:
            continue
        to = r["asked_by"].get("id") or ""
        row = (state_rows([to]) or [{}])[0] if to else {}
        if not row or row.get("archived"):
            to = a.fallback or ""
        if text and not to:
            print(f"⚠️ {r['thread'][:8]}: 締めを頼んだ窓が閉じていて、 知らせる相手が居ない: {text}")
            continue
        if text and a.dry_run:
            print(f"(空回し) {to[:8]} へ: {text}")
            continue
        if text:
            mod = _launch_module()
            cli = mod.codex_cli()
            ok, out = mod.queue_message(cli, to, text) if cli else (False, "codex の CLI が無い")
            if not ok:
                print(f"⚠️ {to[:8]} に知らせられない ({out[-160:]}) = 次の回にもう 1 度", file=sys.stderr)
                continue
            sent += 1
            print(f"📨 {to[:8]} に知らせた: {r['thread'][:8]} の締め = {dict(ended='終わった', late='遅れている', again='閉じるのがまだ')[state]}")
        if not a.dry_run:
            ledger_append({"event": "wrap_told", "thread": r["thread"], "asked_ts": r["asked_ts"], "state": state, "told_ts": now,
                           "to": to if text else ""})
    return 0


def cmd_wait(a) -> int:
    tid = resolve(a.thread)
    asked = [r for r in ledger_records(tid) if r.get("event") in {"wrap_asked", "wrap_retry_reserved"}]
    last = asked[-1] if asked else {}
    retry = last if last.get("event") == "wrap_retry_reserved" else None
    if last.get("retry_of"):
        retry = next((r for r in reversed(asked)
                      if r["event"] == "wrap_retry_reserved" and r.get("turn") == last["retry_of"]), None)
    since = float(last["asked_ts"]) - 5 if last else now_ts() - 5
    deadline = time.time() + a.timeout
    seen_turn = False
    while time.time() < deadline:
        th = read_thread(tid)
        turns = th.get("turns") or []
        newer = (newer_turns(turns, retry.get("after")) if retry else
                 [t for t in turns if (t.get("startedAt") or 0) >= since])
        if newer:
            seen_turn = True
            if not turn_running(newer[-1]) and not queued_count(tid):
                break
        time.sleep(a.interval)
    else:
        print(f"⏳ {a.timeout} 秒待ったが wrap の turn が{'終わらない' if seen_turn else '始まらない'} = 残す (アプリで開いて確かめる)")
        return 3
    # the daemon keeps an idle thread for 40-60 s after the turn; archive after it lets go
    for _ in range(12):
        held = held_ids()
        if not held or tid not in held:
            break
        time.sleep(10)
    res = evaluate(tid, board_roots(a.board_root))
    print(render(res))
    return 0 if res["closable"] else 1


def resolve(token: str) -> str:
    """A full thread id from a full id or a unique prefix (8+ characters), through the same opener as state_rows."""
    token = (token or "").strip().lower()
    tid = None
    if ct is not None and ct.THREAD_ID.fullmatch(token):
        tid = token
    elif ct is not None and ct.PREFIX.fullmatch(token):
        got = _state_connect()
        if got is not None:
            con, _ = got
            try:
                rows = con.execute("SELECT id FROM threads WHERE id LIKE ? LIMIT 3", (token + "%",)).fetchall()
            except sqlite3.Error:
                rows = []
            finally:
                con.close()
            tid = rows[0][0] if len(rows) == 1 else None
    if not tid:
        sys.exit(f"⛔ thread が一意に決まらない: {token}")
    return tid


def cmd_archive(a) -> int:
    tid = resolve(a.thread)
    res = evaluate(tid, board_roots(a.board_root), a.evidence)
    if res.get("archived"):
        print(f"📦 {tid[:8]} は archive 済み")
        return 0
    if not res["closable"]:
        print(render(res))
        print("⛔ 残す理由がある = archive しない", file=sys.stderr)
        return 1
    if res.get("held") is not False:
        print(render(res))
        print("⛔ アプリか daemon がこの thread を開いている (書き手の lock が握られている、 または lock が読めない) = 外から archive"
              " しない: 開いている書き手は古い rollout の場所を持ったままになる。 アプリが手放してから打ち直すか、 アプリの中で"
              " archive する (Codex のチャットの set_thread_archived / 一覧の右クリック)", file=sys.stderr)
        return 1
    _, Writer = _reader_cls()
    with Writer(timeout=60) as w:
        w.mutate("thread/archive", {"threadId": tid})
    row = (state_rows([tid]) or [{}])[0]
    if row.get("id") != tid or not row.get("archived"):
        print(f"⛔ thread/archive は返ったが同じ窓の archived を読み戻せない ({tid})", file=sys.stderr)
        return 2
    ledger_append({"event": "archived", "thread": tid, "title": res["title"], "kind": res["kind"], "cwd": res["cwd"],
                   "notes": res["notes"], "board": [f"{b['project']}/{b['thread']}={b['status']}" for b in res["board"]],
                   "evidence": res.get("evidence"), "held": res.get("held")})
    print(f"📦 {tid[:8]} 「{res['title'][:50]}」 を archive した。 戻す = python3 {__file__} unarchive {tid}")
    return 0


def cmd_unarchive(a) -> int:
    tid = resolve(a.thread)
    _, Writer = _reader_cls()
    with Writer(timeout=60) as w:
        w.mutate("thread/unarchive", {"threadId": tid})
    row = (state_rows([tid]) or [{}])[0]
    ok = row and not row.get("archived")
    if ok:
        ledger_append({"event": "unarchived", "thread": tid})
    print(("↩︎ 戻した: " if ok else "⛔ 戻らない: ") + tid)
    return 0 if ok else 2


def cmd_check(a) -> int:
    tid = resolve(a.thread)
    res = evaluate(tid, board_roots(a.board_root), a.evidence)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str) if a.json else render(res))
    return 0 if res["closable"] else 1


def cmd_list(a) -> int:
    rows = state_rows(unarchived_interactive=True)
    if rows is None:
        print("⛔ Codex の状態 DB が読めない", file=sys.stderr)
        return 2
    global _SHARED_READER
    roots = board_roots(a.board_root)
    threads, ids = board_threads(roots), all_ids()
    out = []
    Reader, _ = _reader_cls()
    with Reader(timeout=90) as reader:
        _SHARED_READER = reader
        try:
            for row in rows:
                try:
                    res = evaluate(row["id"], roots, row=row, threads_cache=threads, ids_cache=ids)
                except Exception as e:  # one unreadable thread does not hide the others
                    res = {"thread": row["id"], "title": row.get("name") or row.get("title") or "", "error": str(e)}
                out.append(res)
        finally:
            _SHARED_READER = None
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
        return 0
    for res in out:
        if "error" in res:
            print(f"❓ {res['thread'][:8]} 「{res['title'][:50]}」 読めない: {res['error']}")
        else:
            print(render(res, verbose=a.all))
    if not roots:
        print("· 掲示板の root が渡されていない = 掲示板の照合をしていない (--board-root)")
    return 0


def _may_have_asked_codex(parent: str, root: Path, since: float = 0) -> bool:
    """False = no thread of this board starts with a request from this Claude session to Codex, so there is nothing to roll
    call. Only each thread's files up to its first request are opened. accepted_children takes a thread by its first
    request. since (epoch, when the session began) = a thread directory that has not changed after it holds no event of the
    session and is not opened. The Stop hook asks this at the end of every turn of every window, and almost none of them asked Codex
    (measured under load: reading the whole board took 8 to 11 seconds of the hook's 15). Whatever cannot be told here
    (a packed board, an unreadable event, no tracking ref, a thread that has not reached the checkout) = True: the full
    reading answers."""
    base = root / "events"
    if (root / PACKED).is_file() or not base.is_dir():
        return True
    seen = set()
    for project in os.scandir(base):
        for thread in os.scandir(project.path) if project.is_dir() else ():
            if not thread.is_dir():
                continue
            seen.add(f"{project.name}/{thread.name}")
            if thread.stat().st_mtime < since:
                continue
            for name in sorted(n for n in os.listdir(thread.path) if n.endswith(".json")):
                event = _event_file(Path(thread.path) / name)
                if event is None:
                    return True
                if event.get("kind") == "request":
                    if ((event.get("actor") or {}).get("session_id") == parent
                            and (event.get("assignee") or {}).get("agent") == "codex"):
                        return True
                    break
    newer = subprocess.run(["git", "-C", str(root), "diff", "--relative", "--name-only", "HEAD", "@{u}", "--", "events"],
                           capture_output=True, text=True, errors="replace")
    return newer.returncode != 0 or any("/".join(p.split("/")[1:3]) not in seen for p in newer.stdout.splitlines())


def parent_checks(parent: str, roots, *, parent_agent: str = "codex", request_id: str = "", since: float = 0) -> list[dict]:
    if not re.fullmatch(NATIVE_ID, parent):
        raise ValueError(f"親の完全な {parent_agent} ID が必要")
    if not roots:
        raise ValueError("同期済み掲示板の root が必要")
    if parent_agent == "claude" and not any(_may_have_asked_codex(parent, Path(r), since) for r in roots):
        return []
    threads = board_threads(roots, strict=True)
    host = socket.gethostname()
    if parent_agent == "claude":
        host = host.split(".")[0]  # board instance names use the short hostname
    children = accepted_children(parent, threads, host, parent_agent=parent_agent, request_id=request_id)
    if parent_agent == "claude" and not children:
        return []
    rows = (state_rows({r["thread"] for r in children if r.get("thread")}) if parent_agent == "claude"
            else state_rows(unarchived_interactive=True))
    if rows is None:
        raise ValueError("Codex の状態 DB が読めない")
    ids = all_ids()
    by_id = {row["id"]: row for row in rows}
    results = {}
    for child in children:
        tid = child.get("thread")
        if tid is None:
            continue
        if tid not in by_id:
            child.setdefault("error", "not an open local interactive thread" if tid in ids else "thread unavailable")
            continue
        row = by_id[tid]
        if parent_agent == "claude" and str(row.get("source")) not in INTERACTIVE:
            child["error"] = "このホストで対話窓と照合できない"
            continue
        if child.get("error"):
            continue
        if tid not in results:
            try:
                results[tid] = evaluate(tid, roots, row=by_id[tid], threads_cache=threads, ids_cache=ids)
            except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
                results[tid] = {"error": str(exc)}
        child["check"] = results[tid]
        if parent_agent == "claude":
            check = results[tid]
            wrapped = (check.get("wrap") or "").startswith("turn ")
            if row.get("archived") and not check.get("error"):
                if not wrapped:
                    child["error"] = "archive 済みだが、完了した実 wrap を照合できない"
                elif not check["closable"]:
                    child["error"] = "archive 済みだが、個別照合に保留理由がある"
                else:
                    child["archived"] = True
            elif check.get("wrap") == "n/a":
                child["error"] = "この点呼では、作業窓の実 wrap を照合できる場合にだけ archive へ進む"
    return children


def parent_child_plan(child: dict, roots) -> list[str]:
    """Print one safe stage based on the same check used by the action commands."""
    tid = child.get("thread")
    check = child.get("check") or {}
    error = child.get("error") or check.get("error")
    lines = [f"Codex {tid or '子を特定できない'} — 元依頼 {child['request']}"]
    if child.get("archived"):
        return lines + ["  archive 済み"]
    if error:
        return lines + [f"  ⏸ {error}", *("  ⏸ " + reason for reason in check.get("reasons", []))]
    lines[0] += f"、受領 {child['acceptance']}"
    board_args = [arg for root in roots for arg in ("--board-root", str(root))]

    def command(action: str, *args: str) -> str:
        return shlex.join(["python3", str(HERE / "codex-thread-close.py"), action, tid, *board_args, *args])

    lines.append(f"  掲示板を同期し、個別に照合: `{command('check', '--json')}`")
    if check.get("wrap_retry"):
        args = ["--retry-held", check["wrap_attempt"]["turn"], "--model", "sol", "--effort", "xhigh"]
        if check.get("held") is False:
            lines.append(f"  元の子側判定を再照合して再試行するには `{command('wrap', *args)}`")
        elif check.get("held") is True:
            lines.append(f"  正式な Desktop 経路で同じ窓に送る場合は `{command('wrap', *args, '--prepare-desktop')}` で先に予約")
        lines += ["  ⏸ " + reason for reason in check["reasons"]]
    elif check["wrap_only"]:
        lines.append("  wrap_only=true の間に限り、" + f"`{command('wrap', '--writer', 'daemon', '--model', 'sol', '--effort', 'xhigh')}`")
        lines.append("  アプリが書き手でモデル・effortを渡せない場合は送信を保留。モデル指定付きで正式に送れる経路を使うか、書き手の解放を待つ。文字だけの予約では指定できない。")
        lines.append("  送信成功後に待機: " + f"`{command('wait')}` → 掲示板を再同期し、上の check を再実行")
    elif check["closable"] and check.get("held") is False:
        lines.append(f"  再照合で closable=true と書き手の解放を確認した場合のみ `{command('archive')}`")
        lines.append(f"  同じ窓の archived=true を読戻し: `{command('check', '--json')}`")
    elif check["closable"]:
        lines.append("  ⏸ 書き手の解放を確認できるまで外から archive しない")
    else:
        lines += ["  ⏸ " + reason for reason in check["reasons"]]
    return lines


def cmd_parent(a) -> int:
    roots = board_roots(a.board_root)
    try:
        children = parent_checks(a.thread, roots, parent_agent=a.parent_agent)
    except (OSError, ValueError) as exc:
        print(f"⛔ 掲示板の照合不能: {exc}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(children, ensure_ascii=False, indent=1, default=str))
    elif a.parent_agent == "claude":
        for child in children:
            print("\n".join(parent_child_plan(child, roots)))
    else:
        for child in children:
            check = child.get("check") or {}
            error = child.get("error") or check.get("error")
            print(f"{child['request']} {child.get('acceptance', '')}")
            print(f"  照合不能: {error}" if error else render(check))
    return 0


# ---------------------------------------------------------------- selftest

def _selftest() -> int:
    import tempfile
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("OK: " if cond else "FAIL: ") + name)
        ok = ok and bool(cond)

    T = "01a10000-0000-7000-8000-000000000001"  # synthetic
    os.environ["CODEX_THREAD_CLOSE_NOW"] = "1794300000"
    tmp = Path(tempfile.mkdtemp())
    sealed = tmp / "sb"
    sealed.mkdir()
    (sealed / "AGENTS.md").write_text("# Isolated review sandbox\n\nrules\n")
    work = tmp / "w"
    work.mkdir()

    def turn(user, agent, status="completed", end=1794200000, extra=()):
        items = [{"type": "userMessage", "content": user if isinstance(user, list) else [{"type": "text", "text": user}]}]
        items += list(extra)
        items.append({"type": "agentMessage", "text": agent, "questions": None})
        return {"status": status, "startedAt": end - 60, "completedAt": end if status != "inProgress" else None, "items": items}

    def th(cwd, *turns):
        return {"id": T, "cwd": str(cwd), "turns": list(turns)}

    done = {"requests": [{"project": "p", "thread": "t", "request": "r", "how": ["named"], "status": "accepted"}], "next": []}
    collected = {"state": "collected", "changed": 0, "collected_at": "2026-01-01T00:00"}
    r = judge(T, th(sealed, turn("Read REVIEW-SPEC.md", "Completed REVIEW-RESULTS.md and HANDOFF.md.")), None, done,
              sandbox=collected)
    check("封じた sandbox: 回収済み + 受け取り済み = 畳める (wrap は頼まない)", r["closable"] and r["kind"] == "sealed")
    r = judge(T, th(sealed, turn("spec", "done.")), None, done, sandbox={"state": "collected", "changed": 3})
    check("foil: 回収の後に変わった sandbox は残す", not r["closable"] and any("回収" in x for x in r["reasons"]))
    r = judge(T, th(sealed, turn("spec", "done.", status="inProgress")), None, done, sandbox=collected)
    check("foil: 最後の turn が進行中なら残す", not r["closable"] and any("終わっていない" in x for x in r["reasons"]))
    live = turn("spec", "working…", status="interrupted")
    live["completedAt"] = None  # measured: a running turn read through another app-server
    r = judge(T, th(sealed, live), None, done, sandbox=collected)
    check("foil: interrupted でも終了時刻が無ければ動いていると読む",
          not r["closable"] and any("終わっていない" in x for x in r["reasons"]))
    check("turn_running: 終了時刻のある interrupted は終わっている", not turn_running({"status": "interrupted", "completedAt": 5}))
    r = judge(T, th(sealed, turn("spec", "done.")), None, done, queued=2, sandbox=collected)
    check("foil: 予約された message があれば残す", not r["closable"])
    r = judge(T, th(sealed, turn("spec", "done.")), None, done, queued=None, sandbox=collected)
    check("foil: queue が読めなければ残す", not r["closable"])
    opn = {"requests": [{"project": "p", "thread": "t", "request": "r", "how": ["actor"], "status": "submitted"}], "next": []}
    r = judge(T, th(sealed, turn("spec", "done.")), None, opn, sandbox=collected)
    check("foil: 掲示板の依頼が開いていれば残す", not r["closable"] and any("開いている" in x for x in r["reasons"]))
    nxt = dict(done, next=[{"project": "p", "thread": "t2", "request": "r2", "role": "role-x"}])
    r = judge(T, th(sealed, turn("spec", "done.")), None, nxt, sandbox=collected)
    check("foil: 次の依頼があれば残す", not r["closable"] and any("次の依頼" in x for x in r["reasons"]))
    r = judge(T, th(sealed, turn("spec", "結果を書きました。 次はどうしますか？")), None, done, sandbox=collected)
    check("foil: 最後の発言が問いなら残す", not r["closable"] and any("本人待ち" in x for x in r["reasons"]))
    q = turn("spec", "done.")
    q["items"][-1]["questions"] = [{"q": "pick"}]
    r = judge(T, th(sealed, q), None, done, sandbox=collected)
    check("foil: 問いの欄があれば残す", not r["closable"])
    r = judge(T, th(sealed, turn("spec", "See [results](https://x.y/a?b) and `f?`.")), None, done, sandbox=collected)
    check("URL・code の中の ? は問いと数えない", r["closable"])
    gone = tmp / "nope"
    r = judge(T, th(gone, turn("probe", "Ran once.")), None, {"requests": [], "next": []})
    check("作業 dir が無く根拠も無ければ残す", not r["closable"] and r["kind"] == "gone")
    r = judge(T, th(gone, turn("probe", "Ran once.")), None, {"requests": [], "next": []}, evidence="plans/x.md §2.3")
    check("作業 dir が無くても指揮役の根拠があれば畳める", r["closable"])
    r = judge(T, th(work, turn("do x", "done.")), None, done)
    check("work: wrap の記録が無ければ wrap を頼む番", not r["closable"] and r["wrap_only"])
    # A thread that archived itself in its wrap-close turn: the board note just before the archive is its record.
    cut = turn("/wrap-close", "閉じる前に、リモートへの反映を確認します。", status="interrupted", end=1794200000)
    cut["completedAt"] = None
    noted = dict(done, wrap_notes=[_dt.datetime.fromtimestamp(1794199970, _dt.timezone.utc).isoformat().replace("+00:00", "Z")])
    r = judge(T, th(work, turn("do x", "done.", end=1794199000), cut), {"archived": 1}, noted)
    check("自分を archive した wrap-close: 締めの記録の note が wrap の記録になる", r["closable"] and r["wrap"].startswith("締めの記録"))
    r = judge(T, th(work, turn("do x", "done.", end=1794199000), cut), {"archived": 0}, noted)
    check("foil: archive されていなければ途中の turn は動いていると読む", not r["closable"])
    r = judge(T, th(work, turn("do x", "done.", end=1794199000), cut), {"archived": 1}, done)
    check("foil: 締めの記録の note が無ければ wrap の記録が無い", not r["closable"]
          and any(x.startswith("wrap の記録が無い") for x in r["reasons"]))
    after = turn("more", "edited", end=1794200500, extra=[{"type": "fileChange", "changes": [{"path": "/x/y"}]}])
    r = judge(T, th(work, turn("do x", "done.", end=1794199000), after), {"archived": 1}, noted)
    check("foil: 締めの記録の後の turn で file を変えたら残す", not r["closable"]
          and any("締めの記録の後" in x for x in r["reasons"]))
    check("_names_thread: native と、 完全な id を session 名に持つ役", _names_thread({"session_id": T}, T)
          and _names_thread({"session_id": "role-x", "task": T + " (gpt-6.2-sol)"}, T)
          and not _names_thread({"session_id": "role-x", "task": T[:8]}, T))
    wrap_typed = [{"type": "text", "text": "x"}, {"type": "skill", "name": "wrap", "path": "/s/wrap/SKILL.md"}]
    r = judge(T, th(work, turn("do x", "done."), turn(wrap_typed, "移した先: ...")), None, done)
    check("work: 型つきの wrap の turn の後は畳める", r["closable"] and r["wrap"] == "turn 2")
    parent = "01a10000-0000-7000-8000-000000000002"
    prompt = "$wrap\n仕上げてください。"
    incoming = {"type": "functionCallOutput", "namespace": "codex_app", "name": "send_message_to_thread",
                "output": f"<codex_delegation>\n  <source_thread_id>{parent}</source_thread_id>\n"
                          f"  <input>{prompt}</input>\n</codex_delegation>"}
    sent = {"type": "mcpToolCall", "server": "codex_app", "tool": "send_message_to_thread", "status": "completed",
            "arguments": {"threadId": T, "prompt": prompt}, "result": {"content": []},
            "startedAtMs": 1794199900000, "completedAtMs": 1794199939999}
    delegated = turn("ignored", "wrapped")
    delegated["items"][0] = incoming
    child = th(work, turn("do x", "done."), delegated)
    observed = verified_wrap_turns(T, child, lambda _: {"turns": [{"items": [sent]}]})
    r = judge(T, child, None, done, app_wrap_turns=observed)
    check("Desktop: 送信先・入力を照合した終了済み wrap を数える", observed == {1: {prompt}} and r["closable"])
    for mismatched in (dict(sent, status="failed"), dict(sent, arguments={"threadId": parent, "prompt": prompt}),
                       dict(sent, arguments={"threadId": T, "prompt": "別の依頼"}),
                       dict(sent, result={"isError": True}), dict(sent, completedAtMs=1794200000000)):
        observed = verified_wrap_turns(T, child, lambda _: {"turns": [{"items": [mismatched]}]})
        check("foil: 宛先・本文・結果・時刻の照合が外れた app 送信は数えない", not observed)
    check("foil: 他の道具の出力は app の依頼と数えない", not wrap_delegation(dict(incoming, namespace="other")))
    check("foil: app の依頼に wrap を引用しただけなら数えない",
          not wrap_delegation(dict(incoming, output=incoming["output"].replace(prompt, "先ほどの $wrap の記録"))))
    delegated["status"] = "inProgress"
    delegated["completedAt"] = None
    r = judge(T, child, None, done, app_wrap_turns={1: {WRAP_TEXT}})
    check("foil: app の wrap が実行中なら畳まない", not r["closable"] and r["wrap"] == "unfinished")
    r = judge(T, th(work, turn("do x", "done."), turn("$wrap please", "ok"),
                    turn("fix one more", "fixed", extra=[{"type": "fileChange", "changes": []}])), None, done)
    check("foil: wrap の後に file を変えたら wrap の番に戻る", not r["closable"] and r["wrap_only"])
    r = judge(T, th(work, turn("do x", "done."), turn("$wrap", "ok", status="interrupted")), None, done)
    check("foil: wrap の turn が止まったら畳まない", not r["closable"])
    r = judge(T, th(work, turn("do x", "done."), turn("$wrap", "ok")), None, {"requests": [], "next": []})
    check("foil: 掲示板に結び付かない work は根拠が要る", not r["closable"] and not r["wrap_only"])
    r = judge(T, th(work, turn("do x", "done."), turn("$wrap", "ok")), None, done, git=["repo: push されていない commit が 1 件"])
    check("foil: push されていない commit があれば残す", not r["closable"])
    os.environ["CODEX_THREAD_CLOSE_NOW"] = "1794200300"  # 5 min after the end
    r = judge(T, th(work, turn("do x", "done."), turn("one more thing", "ok"), turn("$wrap", "ok")), None, done)
    check("foil: 会話の窓は最後の turn の後 10 分は残す", not r["closable"] and any("話している途中" in x for x in r["reasons"]))
    r = judge(T, th(sealed, turn("spec", "done.")), None, done, sandbox=collected)
    check("依頼文 1 つの窓には待ちを掛けない", r["closable"])
    os.environ["CODEX_THREAD_CLOSE_NOW"] = "1794300000"
    # board: events in the board's v2 shape (the field set of real request / claim / submit / accept / handover / release
    # events: schema_version, project, actor{agent, task, instance, session_id}, source_policy, lease_until, request_id,
    # assignee on the request, reply_to, target + handover_role on a handover). Values are synthetic.
    REQ = "c1000000-0000-4000-8000-000000000001"  # the requesting Claude session (synthetic)

    def v2(kind, eid, rid, sid, at, agent="claude", task=None, **extra):
        e = {"schema_version": 2, "event_id": eid, "thread_id": "t-" + rid, "project": {"key": "proj", "repo": None},
             "actor": {"agent": agent, "task": task or f"{sid[:8]} ({agent})", "instance": f"{agent}@host", "session_id": sid},
             "kind": kind, "source_policy": "ordinary", "created_at": at, "lease_until": None, "summary": f"{kind} {rid}",
             "touches": [], "references": [], "promoted_to": [], "supersedes": [], "details": "", "request_id": rid}
        e.update(extra)
        return e

    def request(rid, assignee, at, summary=None):
        e = v2("request", rid, rid, REQ, at, assignee={"agent": "codex", "session_id": assignee}, acceptance="done",
               deliverables=["out.md"])
        if summary:
            e["summary"] = summary
        return e

    def claim(rid, role, at, task=f"{T[:8]} (Codex)"):
        return v2("claim", "C-" + rid, rid, role, at, agent="codex", task=task, lease_until="2026-11-09T23:00:00Z")

    def write_thread(root, name, evs):
        d = root / "events" / "proj" / name
        d.mkdir(parents=True)
        for e in evs:
            (d / f"{e['event_id']}.json").write_text(json.dumps(e, ensure_ascii=False))

    if board_reducer() is not None:
        parent_request = v2("request", "P", "P", parent, "2026-11-09T01:00:00Z", agent="codex",
                            assignee={"agent": "codex", "session_id": "role-worker"}, acceptance="done")
        parent_claim = claim("P", "role-worker", "2026-11-09T01:01:00Z", task=f"作業担当 ({T}; Codex)")
        submitted = v2("submit", "S-P", "P", "role-worker", "2026-11-09T01:02:00Z", agent="codex",
                       reply_to="C-P", deliverables=["out.md"])
        handover = v2("handover", "H-P", "P", parent, "2026-11-09T01:03:00Z", agent="codex", reply_to="P",
                      target={"agent": "codex", "session_id": "role-reviewer"}, handover_role="reviewer")
        receipt = v2("accept", "A-P", "P", "role-reviewer", "2026-11-09T01:04:00Z", agent="codex", reply_to="S-P")
        events = [parent_request, parent_claim, submitted, handover]
        check("parent: 正式受理より前は締め候補にしない", not accepted_children(parent, [{"events": events}], "host"))
        check("parent: 別の検収係の受理を起票した親に結ぶ",
              accepted_children(parent, [{"events": events + [receipt]}], "host")
              == [{"request": "P", "acceptance": "A-P", "thread": T}])
        check("foil: 他の親の受理を拾わない", not accepted_children(T, [{"events": events + [receipt]}], "host"))
        unknown = accepted_children(parent, [{"events": events + [receipt]}], "different-host")
        check("foil: 別の機械の子は照合不能", len(unknown) == 1 and "error" in unknown[0])
        events[1] = dict(parent_claim, actor=dict(parent_claim["actor"], task=f"{T} {parent}"))
        unknown = accepted_children(parent, [{"events": events + [receipt]}], "host")
        check("foil: claim 名に複数の完全 ID があれば照合不能", len(unknown) == 1 and "error" in unknown[0])
        events[1] = claim("P", "role-worker", "2026-11-09T01:01:00Z")
        unknown = accepted_children(parent, [{"events": events + [receipt]}], "host")
        check("foil: 先頭8字だけの claim から子を動かさない", len(unknown) == 1 and "error" in unknown[0])
    else:
        print("SKIP: parent の reducer 試験には隣の ai-collaboration が必要")

    root = tmp / "board"
    write_thread(root, "2026-11-09-x", [
        request("R0", "role-a", "2026-11-09T00:00:00Z", summary="盲検を起こす"),
        v2("note", "N0", "R0", "role-a", "2026-11-09T00:01:00Z", summary=f"Codex の thread {T[:8]} を起こした"),
        claim("R0", "role-a", "2026-11-09T00:02:00Z", task="22222222 (opus)"),
        v2("submit", "S-R0", "R0", "role-a", "2026-11-09T00:05:00Z", agent="codex", task="22222222 (opus)",
           reply_to="C-R0", deliverables=["out.md"]),
        v2("accept", "A-R0", "R0", REQ, "2026-11-09T00:09:00Z", reply_to="S-R0")])
    bt = board_threads([root])
    links = board_links(T, bt, unique8=True)
    check("本文の先頭 8 字で依頼に結び付き、 受け取り済みと読む",
          len(links["requests"]) == 1 and links["requests"][0]["status"] == "accepted")
    check("foil: 先頭 8 字が一意でなければ本文では結び付けない", not board_links(T, bt, unique8=False)["requests"])
    # the thread claimed R1 under role-w and it was accepted = normal completion
    write_thread(root, "2026-11-09-r1", [
        request("R1", "role-w", "2026-11-09T01:00:00Z"),
        claim("R1", "role-w", "2026-11-09T01:01:00Z"),
        v2("submit", "S-R1", "R1", "role-w", "2026-11-09T01:30:00Z", agent="codex", task=f"{T[:8]} (Codex)",
           reply_to="C-R1", deliverables=["out.md"]),
        v2("accept", "A-R1", "R1", REQ, "2026-11-09T02:00:00Z", reply_to="S-R1")])
    links = board_links(T, board_threads([root]), unique8=True)
    check("通常の完了: claim した役 role-w を引き、 次の依頼は無い", links["roles"] == ["role-w"] and links["next"] == [])
    r = judge(T, th(sealed, turn("spec", "done.")), None, links, sandbox=collected)
    check("通常の完了: 受け取り済みで次の依頼が無ければ畳める", r["closable"])
    # the counterexample: an unclaimed R2 whose assignee (the v2 field) is role-w
    write_thread(root, "2026-11-09-r2", [request("R2", "role-w", "2026-11-09T03:00:00Z")])
    links = board_links(T, board_threads([root]), unique8=True)
    check("反例: assignee が role-w の未着手の依頼を次の依頼と読む", [n["request"] for n in links["next"]] == ["R2"])
    r = judge(T, th(sealed, turn("spec", "done.")), None, links, sandbox=collected)
    check("反例: 次の依頼があれば残す (前の形は target を読んで畳める側に出した)",
          not r["closable"] and any("次の依頼" in x for x in r["reasons"]))
    # a large board is read once at its tracking ref; the answer is the files' own, and a board that cannot be read there falls back
    engine = Path(os.environ.get("AI_COLLABORATION_DIR") or HERE.parents[1] / "ai-collaboration") / "board/board_transport.py"
    if engine.is_file():
        gb, origin = tmp / "git-board", tmp / "git-board-origin.git"
        g = lambda *a: subprocess.run(["git", *a], check=True, capture_output=True)  # noqa: E731
        g("init", "-q", "--bare", "-b", "main", str(origin))
        g("init", "-q", "-b", "main", str(gb))
        (gb / "board.json").write_text(json.dumps({"board_format": 1, "audience": "owner", "encryption": "none"}))
        write_thread(gb, "2026-11-10-g1", [request("G1", "role-w", "2026-11-10T01:00:00Z"), request("G2", "role-x", "2026-11-10T02:00:00Z")])
        broken = gb / "events/p/2026-11-10-g2/x.json"
        broken.parent.mkdir(parents=True)
        broken.write_text("{ not json")
        for a in (("config", "user.name", "t"), ("config", "user.email", "t@example.invalid"), ("add", "-A"), ("commit", "-qm", "x"),
                  ("remote", "add", "origin", str(origin)), ("push", "-q", "-u", "origin", "main")):
            g("-C", str(gb), *a)
        saved_env = {k: os.environ.get(k) for k in ("AGENT_BOARD_CACHE_DIR", "CODEX_THREAD_CLOSE_WORKTREE")}
        os.environ["AGENT_BOARD_CACHE_DIR"] = str(tmp / "git-board-cache")
        sys.path.insert(0, str(engine.parent))
        import board_transport
        pack_from, board_transport.PACK_FROM = board_transport.PACK_FROM, 1
        shape = lambda rows: [(str(x["dir"]), [e["event_id"] for e in x["events"]], x["complete"]) for x in rows]  # noqa: E731
        try:
            at_ref = shape(board_threads([gb]))
            os.environ["CODEX_THREAD_CLOSE_WORKTREE"] = "1"
            at_files = shape(board_threads([gb]))
            os.environ.pop("CODEX_THREAD_CLOSE_WORKTREE")
            check("追跡 ref から読んでも、 file から読んだのと同じ (読めない event は不完全と数える)",
                  at_ref == at_files and len(at_ref) == 2 and [x[2] for x in at_ref] == [False, True])
            for f in (gb / "events/proj/2026-11-10-g1").glob("*"):   # a checkout that lags
                f.unlink()
            check("作業木が遅れていても、 追跡 ref の thread を読む", shape(board_threads([gb])) == at_ref)
            broken.unlink()
            write_thread(gb, "2026-11-10-g3", [request("G3", "role-y", "2026-11-10T03:00:00Z")])   # saved here, not pushed yet
            here = shape(board_threads([gb]))
            check("作業木だけに在る event (まだ押していない) も読む", len(here) == 3 and here[:2] == at_ref and here[2][1] == ["G3"])
            try:
                board_threads([gb], strict=True)
                refused = ""
            except ValueError as e:
                refused = str(e)
            check("厳しい読みは、 読めない event で止まる", "x.json" in refused)
            g("-C", str(gb), "rm", "-q", "--cached", "events/p/2026-11-10-g2/x.json")
            g("-C", str(gb), "commit", "-qm", "y")
            g("-C", str(gb), "push", "-q")
            strict = shape(board_threads([gb], strict=True))
            check("厳しい読みも、 追跡 ref と作業木の両方を読む", [x[1] for x in strict] == [["G1", "G2"], ["G3"]])
            asked, late = lambda sid, since=0: _may_have_asked_codex(sid, gb, since), gb / "events/proj/2026-11-10-g4"
            check("Codex に頼んでいない親は、 掲示板を全部は読まない", asked("P1") is False)
            write_thread(gb, late.name, [{"kind": "request", "event_id": "G4", "created_at": "2026-11-10T04:00:00Z",
                                          "actor": {"agent": "claude", "session_id": "P1"}, "assignee": {"agent": "codex"}}])
            for a in (("add", "-A"), ("commit", "-qm", "z"), ("push", "-q"), ("reset", "-q", "--hard", "HEAD~1")):
                g("-C", str(gb), *a)
            check("作業木に来ていない thread が在れば、 どの親でも全部を読む", not late.is_dir() and asked("P9") is True)
            g("-C", str(gb), "merge", "-q", "--ff-only", "origin/main")
            check("Codex に頼んだ親だけ、 全部を読む", asked("P1") is True and asked("P9") is False)
            check("親が始まる前から動いていない thread は開かない", asked("P1", time.time() + 60) is False)
            (late / "0.json").write_text("{ not json")
            check("読めない event が在れば、 全部を読む側に回す", asked("P9") is True)
            (late / "0.json").unlink()
            g("-C", str(gb), "update-ref", "-d", "refs/remotes/origin/main")
            check("追跡 ref が無ければ、 全部を読む側に回す", asked("P9") is True)
            check("追跡 ref が無ければ file を読む", [x[1] for x in shape(board_threads([gb]))] == [["G3"], ["G4"]])
        finally:
            board_transport.PACK_FROM = pack_from
            sys.path.remove(str(engine.parent))
            for k, v in saved_env.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    # handovers and a release move or keep the work
    write_thread(root, "2026-11-09-r3", [
        request("R3", "role-w", "2026-11-09T04:00:00Z"),
        v2("handover", "H-R3", "R3", REQ, "2026-11-09T04:01:00Z", reply_to="R3",
           target={"agent": "codex", "session_id": "role-x"}, handover_role="assignee")])
    write_thread(root, "2026-11-09-r4", [
        request("R4", "role-x", "2026-11-09T05:00:00Z"),
        v2("handover", "H-R4", "R4", REQ, "2026-11-09T05:01:00Z", reply_to="R4",
           target={"agent": "codex", "session_id": "role-w"}, handover_role="assignee")])
    write_thread(root, "2026-11-09-r5", [
        request("R5", "role-w", "2026-11-09T06:00:00Z"),
        claim("R5", "role-w", "2026-11-09T06:01:00Z", task="99999999 (Codex)"),
        v2("release", "L-R5", "R5", "role-w", "2026-11-09T06:30:00Z", agent="codex", task="99999999 (Codex)",
           reply_to="C-R5")])
    write_thread(root, "2026-11-09-r6", [
        request("R6", "role-y", "2026-11-09T07:00:00Z"),
        v2("handover", "H-R6", "R6", REQ, "2026-11-09T07:01:00Z", reply_to="R6",
           target={"agent": "codex", "session_id": "role-w"}, handover_role="reviewer")])
    write_thread(root, "2026-11-09-r7", [
        request("R7", "role-w", "2026-11-09T08:00:00Z"),
        claim("R7", "role-w", "2026-11-09T08:01:00Z", task="99999999 (Codex)")])
    write_thread(root, "2026-11-09-r9", [
        request("R9", "role-w", "2026-11-09T10:00:00Z"),
        claim("R9", "role-w", "2026-11-09T10:01:00Z"),
        v2("release", "L-R9", "R9", "role-w", "2026-11-09T10:30:00Z", agent="codex", task="workflow", reply_to="C-R9")])
    write_thread(root, "2026-11-09-touch", [  # a path-touch note: its own id as request_id, no request event
        v2("note", "TOUCH1", "TOUCH1", T, "2026-11-09T09:00:00Z", agent="codex", task="wrap")])
    write_thread(root, "2026-11-09-r8", [  # a claim named by the full thread id
        request("R8", "role-z", "2026-11-09T09:10:00Z"),
        claim("R8", "role-z", "2026-11-09T09:11:00Z", task=f"{T} (Codex)"),
        v2("submit", "S-R8", "R8", "role-z", "2026-11-09T09:20:00Z", agent="codex", task=f"{T} (Codex)",
           reply_to="C-R8", deliverables=["out.md"]),
        v2("accept", "A-R8", "R8", REQ, "2026-11-09T09:30:00Z", reply_to="S-R8")])
    bt = board_threads([root])
    lk = board_links(T, bt, unique8=False)
    check("foil: 依頼の event の無い request_id (宣言の note) は依頼に結び付けない",
          not any(r["request"] == "TOUCH1" for r in board_links(T, bt, unique8=True)["requests"]))
    check("claim の名が完全な thread id なら、 先頭 8 字が一意でなくても役を引く", "role-z" in lk["roles"])
    nxt = sorted(n["request"] for n in board_links(T, bt, unique8=True)["next"])
    check("担当の handover: role-w から外へ移した依頼は次の依頼でない", "R3" not in nxt)
    check("担当の handover: role-w へ移した依頼は次の依頼", "R4" in nxt)
    check("release: 引き受けた後に手放した role-w の依頼は次の依頼 (手放したのは別の窓)", "R5" in nxt)
    check("release: この窓が引き受けて手放した依頼は、 次の依頼にも開いた依頼にも数えない", "R9" not in nxt and
          [r["let_go"] for r in board_links(T, bt, unique8=True)["requests"] if r["request"] == "R9"] == ["L-R9"])
    r9 = next(t["events"] for t in bt if t["dir"].name.endswith("-r9"))
    mine9 = [e for e in r9 if e["kind"] in ("claim", "release")]
    again = dict(claim("R9", "role-w", "2026-11-09T11:00:00Z"), event_id="C2-R9")
    back = v2("handover", "H-R9", "R9", REQ, "2026-11-09T11:00:00Z", reply_to="R9",
              target={"agent": "codex", "session_id": "role-w"}, handover_role="assignee")
    check("release: 手放した後にまた引き受けたら数える", let_go(r9 + [again], "R9", mine9 + [again], {T, "role-w"}) == "")
    check("release: 手放した後に担当がこの窓の役に移されたら数える", let_go(r9 + [back], "R9", mine9, {T, "role-w"}) == "")
    check("release: 自分が出した依頼は、 引き受けを手放しても数える", let_go(r9, "R9", r9, {T, "role-w"}) == "")
    check("release: 別の引き受けへの手放しは、 この窓の手放しでない", let_go(r9, "R9", [again], {T, "role-w"}) == "")
    check("foil: reviewer の handover の target は担当でない", "R6" not in nxt)
    check("foil: 別の窓が role-w で引き受け中の依頼は次の依頼でない", "R7" not in nxt)
    check("次の依頼の全体 = R2・R4・R5", nxt == ["R2", "R4", "R5"])
    # the local reading and the board's reducer agree on every request here (when the engine is beside this checkout)
    if board_reducer() is not None:
        agree = True
        for t in bt:
            for e in t["events"]:
                if e["kind"] != "request":
                    continue
                a, b = reduce_request(t["events"], e["event_id"]), reduce_fallback(t["events"], e["event_id"])
                same = (a["status"] == b["status"] and (a["assigned_to"] or {}).get("session_id")
                        == (b["assigned_to"] or {}).get("session_id") and (a["claim"] is None) == (b["claim"] is None))
                agree = agree and same
        check("掲示板の reducer と手元の写しが全部の依頼で同じ状態・担当を出す", agree)
    else:  # e.g. CI, which checks out this repo alone: say so instead of dropping the check silently
        print("SKIP: 掲示板の reducer と手元の写しの突き合わせ (ai-collaboration の board/board_workflow.py が隣に無い)")
    os.environ["CODEX_THREAD_CLOSE_NO_BOARD_REDUCER"] = "1"
    _BOARD_REDUCER.clear()
    nxt_local = sorted(n["request"] for n in board_links(T, board_threads([root]), unique8=True)["next"])
    del os.environ["CODEX_THREAD_CLOSE_NO_BOARD_REDUCER"]
    _BOARD_REDUCER.clear()
    check("掲示板の reducer が無くても同じ次の依頼を出す", nxt_local == ["R2", "R4", "R5"])
    # reduce_fallback's own transitions, checked without the board's reducer (CI checks out this repo alone, so the
    # agreement check above is skipped there and cannot be the only foil of these lines)
    r6 = [request("R6", "role-y", "2026-11-09T07:00:00Z"),
          v2("handover", "H-R6", "R6", REQ, "2026-11-09T07:01:00Z", reply_to="R6",
             target={"agent": "codex", "session_id": "role-w"}, handover_role="reviewer")]
    check("reduce_fallback: reviewer の handover は担当を動かさない",
          (reduce_fallback(r6, "R6")["assigned_to"] or {}).get("session_id") == "role-y")
    check("reduce_fallback: lease の切れた引き受けは stale (掲示板の reducer と同じ読み)", reduce_fallback(
        [request("X", "role-w", "2026-11-09T00:00:00Z"), claim("X", "role-w", "2026-11-09T00:01:00Z")], "X")["status"]
          == "stale")
    check("foil: lease の切れていない引き受けは working のまま", reduce_fallback(
        [request("X", "role-w", "2026-11-09T00:00:00Z"),
         v2("claim", "C-X", "X", "role-w", "2026-11-09T00:01:00Z", agent="codex", lease_until="2026-11-11T00:00:00Z")],
        "X")["status"] == "working")
    check("reduce_fallback: release の後は引受待ちに戻り、 担当は残る", reduce_fallback(
        [request("X", "role-w", "2026-11-09T00:00:00Z"), claim("X", "role-w", "2026-11-09T00:01:00Z"),
         v2("release", "L-X", "X", "role-w", "2026-11-09T00:02:00Z", agent="codex", reply_to="C-X")], "X")
          == {"status": "requested", "assigned_to": {"agent": "codex", "session_id": "role-w"}, "claim": None})
    check("asks_owner: 頼みの形 (ください) は問いと数える", asks_owner({"text": "確認してください。"}) is not None)
    check("asks_owner: 完了の報告は問いでない", asks_owner({"text": "Completed both stages.\n[Review](R.md)"}) is None)
    check("is_wrap_input: `$wrap` と型つきの入力を読む", is_wrap_input({"content": [{"type": "text", "text": "$wrap"}]})
          and is_wrap_input({"content": wrap_typed}) and not is_wrap_input({"content": [{"type": "text", "text": "wrapper"}]}))
    check("dir_kind: AGENTS.md の頭で封じた sandbox を見分ける", dir_kind(str(sealed)) == "sealed" and dir_kind(str(work)) == "work"
          and dir_kind(str(gone)) == "gone")
    check("changed_paths: 文字列の changes からも path を拾う",
          changed_paths({"turns": [{"items": [{"type": "fileChange", "changes": "[{'path': '/a/b.md', 'kind': {}}]"}]}]}) == ["/a/b.md"])
    # git: a bare remote and a clone; a file made by a shell inside a turn's window counts, one outside it does not
    bare, clone = tmp / "remote.git", tmp / "clone"
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for cmd in (["git", "init", "-q", "--bare", str(bare)], ["git", "init", "-q", "-b", "main", str(clone)]):
        subprocess.run(cmd, check=True, env=env)
    (clone / "a.txt").write_text("a\n")
    for cmd in (["add", "a.txt"], ["commit", "-qm", "a"], ["remote", "add", "origin", str(bare)], ["push", "-q", "-u", "origin", "main"]):
        subprocess.run(["git", "-C", str(clone), *cmd], check=True, env=env)
    check("git: 何も無ければ空", git_findings(str(clone), [], [(1, 2)]) == [])
    (clone / "shell-made.txt").write_text("x\n")
    m = (clone / "shell-made.txt").stat().st_mtime
    check("git: turn の間に shell で作った未 commit の file を拾う", any("turn の間" in g for g in git_findings(str(clone), [], [(m - 10, m + 10)])))
    check("foil: turn の外の時刻の未 commit の file は拾わない", git_findings(str(clone), [], [(m - 100, m - 50)]) == [])
    # 作業ツリーの現物の処置 (層1 stale-worktree-changes.py の台帳): 保全の受領だけでは閉じない / 処置を記録すれば閉じる
    _saved_led = os.environ.get("STALE_WORKTREE_LEDGER")
    os.environ["STALE_WORKTREE_LEDGER"] = str(tmp / "stale-worktree-ledger.json")
    _orig_cov = close_settlement.covered_time_hits
    try:
        close_settlement.covered_time_hits = lambda _top, hs, _c: {h: "receipt-1" for h in hs}
        _w = [(m - 10, m + 10)]
        _g = git_findings(str(clone), [], _w, thread={}, tid="t", receipts=["r"], custody=["c"])
        check("git: 別担当の保全の受領だけでは閉じない (現物の処置の記録を求める)",
              any("保全の受領はあるが" in x and "shell-made.txt" in x for x in _g))
        _spec = importlib.util.spec_from_file_location("stale_worktree_for_selftest", Path(__file__).with_name("stale-worktree-changes.py"))
        _sw = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_sw)  # type: ignore[union-attr]
        _sw.record(_sw.load_config(), "revert-ok", str(clone), "shell-made.txt", ref="0123abcd")
        _g = git_findings(str(clone), [], _w, thread={}, tid="t", receipts=["r"], custody=["c"])
        check("git: 現物の処置 (戻してよい) を記録すれば保全の受領で閉じられる",
              not any("保全の受領はあるが" in x or "turn の間" in x for x in _g))
        close_settlement.covered_time_hits = _orig_cov
        _g = git_findings(str(clone), [], _w)
        check("foil: 保全の照合の無い時刻の差分は「戻してよい」 の記録だけでは外れない", any("turn の間" in x for x in _g))
        _sw.record(_sw.load_config(), "keep", str(clone), "shell-made.txt",
                   until=time.strftime("%Y-%m-%d"), reason="selftest")
        _n: list = []
        _g = git_findings(str(clone), [], _w, notes=_n)
        check("git: 持ち主と期日の記録 (keep) がある時刻の差分は所有の未確定に数えず、 note に出す",
              not any("turn の間" in x for x in _g) and any("処置の記録 = keep" in x for x in _n))
        (clone / "shell-made.txt").write_text("changed after the record\n")
        _g = git_findings(str(clone), [], [(m - 10, time.time() + 10)])
        check("git: 記録の後に内容が変われば処置は外れ、 また所有の未確定に数える", any("turn の間" in x for x in _g))
    finally:
        close_settlement.covered_time_hits = _orig_cov
        if _saved_led is None:
            os.environ.pop("STALE_WORKTREE_LEDGER", None)
        else:
            os.environ["STALE_WORKTREE_LEDGER"] = _saved_led
    (clone / "shell-made.txt").unlink()
    (clone / "b.txt").write_text("b\n")
    for cmd in (["add", "b.txt"], ["commit", "-qm", "b"]):
        subprocess.run(["git", "-C", str(clone), *cmd], check=True, env=env)
    check("git: push されていない commit を拾う", any("push されていない" in g for g in git_findings(str(clone), [], [])))

    # the wrap turn's model and effort (the rule's wrap model) go into turn/start; the queued path cannot carry them
    calls: list = []

    class FakeWS:
        def __init__(self, sock):
            pass

        def call(self, method, params):
            calls.append((method, params))
            if method == "thread/resume" and params.get("threadId") == "held":
                raise RuntimeError("thread has an active writer")
            return {}

        def send(self, msg):
            pass

        def close(self):
            pass

    class FakeLaunch:
        CLIENT = {"name": "t"}
        WS = FakeWS

        @staticmethod
        def codex_cli():
            return "/bin/codex"

        @staticmethod
        def daemon_socket(start=False):
            return "/tmp/s"

        @staticmethod
        def queue_message(cli, tid, text):
            calls.append(("queue", tid))
            return True, "Queued message"

        @staticmethod
        def open_in_app(url):
            return False

        @staticmethod
        def reveal_url(tid):
            return "codex://" + tid

    _home = os.environ.get("CODEX_HOME")
    with tempfile.TemporaryDirectory() as _ch:
        Path(_ch, "models_cache.json").write_text(json.dumps({"models": [
            {"slug": "gpt-6.1-sol", "visibility": "list"}, {"slug": "gpt-6.2-sol", "visibility": "list"}]}), encoding="utf-8")
        os.environ["CODEX_HOME"] = _ch
        check("wrap_model: 系統の語はこの機械の一覧の最新の版、 id はそのまま、 無い系統は分からない",
              wrap_model("sol") == ("gpt-6.2-sol", "") and wrap_model("gpt-6.1-sol") == ("gpt-6.1-sol", "")
              and wrap_model("") == ("", "") and wrap_model("luna")[0] == "" and wrap_model("luna")[1])
    if _home is None:
        os.environ.pop("CODEX_HOME", None)
    else:
        os.environ["CODEX_HOME"] = _home
    g = globals()
    saved_launch, saved_skill = g["_launch_module"], g["wrap_skill_path"]
    g["_launch_module"], g["wrap_skill_path"] = (lambda: FakeLaunch), (lambda cwd: "/s/wrap/SKILL.md")
    try:
        ok_, msg = send_wrap(T, str(work), "daemon", "gpt-6.1-sol", "xhigh")
        ts = [p for mth, p in calls if mth == "turn/start"]
        check("wrap: --model / --effort は turn/start に入る (skill の型つきの入力と一緒に)",
              ok_ and ts and ts[-1].get("model") == "gpt-6.1-sol" and ts[-1].get("effort") == "xhigh"
              and any(i.get("type") == "skill" for i in ts[-1]["input"]) and "gpt-6.1-sol" in msg)
        check("wrap: 既存の作業窓にも、締めのターンで照合する条件を渡す",
              ts and any("起動時のモデル指定は依頼作業に適用" in i.get("text", "")
                         and "このターンの実行記録" in i.get("text", "") for i in ts[-1]["input"]))
        calls.clear()
        send_wrap(T, str(work), "daemon")
        ts = [p for mth, p in calls if mth == "turn/start"]
        check("wrap: 指定が無ければ turn/start に model・effort を入れない (thread の今の model)",
              ts and "model" not in ts[-1] and "effort" not in ts[-1])
        calls.clear()
        ok_, msg = send_wrap(T, str(work), "app", "gpt-6.1-sol", "xhigh")
        check("wrap: --writer app に model の指定 = 予約は文しか渡せない = 送らない",
              not ok_ and msg == QUEUE_NO_MODEL and not any(mth == "queue" for mth, _ in calls))
        calls.clear()
        ok_, msg = send_wrap("held", str(work), "daemon", "gpt-6.1-sol", "xhigh")
        check("wrap: アプリが開いている thread に model の指定 = 予約に回さず止める",
              not ok_ and QUEUE_NO_MODEL in msg and not any(mth in ("queue", "turn/start") for mth, _ in calls))
        calls.clear()
        ok_, msg = send_wrap("held", str(work), "daemon")
        check("foil: 指定なしでアプリが開いている thread は従来どおり予約する", ok_ and any(mth == "queue" for mth, _ in calls))
    finally:
        g["_launch_module"], g["wrap_skill_path"] = saved_launch, saved_skill
    print("selftest: " + ("all passed" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    for name in ("list", "parent", "check", "wrap", "hold", "wait", "tell", "wraps", "reassign", "archive", "unarchive"):
        p = sub.add_parser(name)
        if name == "reassign":
            p.add_argument("--to", default="", help="新しい担当の窓の完全 ID (無し = 打った窓)")
        if name == "wraps":
            p.add_argument("--by", default="", help="締めを頼んだ窓の完全 ID (無し = 全部)")
            p.add_argument("--json", action="store_true")
        if name == "tell":
            p.add_argument("--dry-run", action="store_true", help="送らずに、 送る文を出す (記録もしない)")
            p.add_argument("--fallback", default="", help="締めを頼んだ窓が閉じていたら知らせる Codex の窓の完全 ID")
        if name not in ("list", "tell", "wraps"):
            p.add_argument("thread")
        if name == "wrap":
            p.add_argument("more", nargs="*", help="続けて頼む窓 (窓ごとに照らし、 残す窓があってもほかには頼む)")
        if name != "unarchive":
            p.add_argument("--board-root", action="append")
        if name in ("check", "wrap", "archive"):
            p.add_argument("--evidence", help="指揮役の完了の判定の根拠 (file の path と節、 掲示板の id、 最後の報告の要点)")
        if name in ("list", "parent", "check"):
            p.add_argument("--json", action="store_true")
        if name == "parent":
            p.add_argument("--parent-agent", choices=("codex", "claude"), default="codex")
        if name == "list":
            p.add_argument("--all", action="store_true", help="畳める thread の根拠も出す")
        if name == "wrap":
            p.add_argument("--writer", choices=("daemon", "app"), default="daemon")
            p.add_argument("--model", help="wrap の turn の model (turn/start の model。 規則が wrap の model を決めていれば渡す。"
                           " 系統の語 (sol) なら、 この機械の Codex の一覧の最新の版)")
            p.add_argument("--effort", help="wrap の turn の effort (turn/start の effort)")
            p.add_argument("--retry-held", metavar="TURN", help="同じ完全ID・拒否された締めターンで一度だけ再試行")
            p.add_argument("--prepare-desktop", action="store_true", help="正式Desktop送信を予約し引数だけ出す")
        if name == "hold":
            p.add_argument("--turn", required=True, help="明示保留する締めターンの完全ID")
        if name == "wait":
            p.add_argument("--timeout", type=int, default=2400)
            p.add_argument("--interval", type=int, default=15)
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    fn = {"list": cmd_list, "parent": cmd_parent, "check": cmd_check, "wrap": cmd_wrap, "hold": cmd_hold_wrap,
          "wait": cmd_wait, "tell": cmd_tell, "wraps": cmd_wraps, "reassign": cmd_reassign, "archive": cmd_archive,
          "unarchive": cmd_unarchive}.get(a.cmd)
    if not fn:
        ap.print_help()
        return 2
    return fn(a)


if __name__ == "__main__":
    sys.exit(main())
