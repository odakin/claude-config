#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""session-reply-knowledge-report.py — 締めで「返事にしか無い知見」 を拾うための一覧を会話記録から作り、 1 件ずつの処分を照合する。--selftest 内蔵。

用途: 締めの sweep (conventions/closing-sweep.md#collect-from-transcript) の「研究の中身」「考え方」 の行。
  この 2 行は「会話を頭から読む」 だけで道具が無く、 締めが道具のある行だけを回して、 返事にしか無い導出を記録しないまま
  「足したものは無い」 と報告した (実測)。 文脈圧縮の後は圧縮より前の返事が手元に無く、 要約で代わりにすると、 要約が
  自分で「未記録」 と書いた項目まで落ちる (同じ実測で、 締めは要約の未記録の項目の一部だけを拾った)。
  この道具は読む範囲を、 次の 3 種の候補に絞って並べる。 返事の中身が記録済みかは機械には決められない = 1 件ずつ読んで処分を書き、
  --check で処分の根拠 (file の行・commit) が実在するかを照合する。

並べるもの (session 本体の記録から、 時刻順):
  S  文脈圧縮の要約が「未決」 と書いた項目 — 見出しが 未記録 / 残る / 保留 / Pending などの下の項目と、
     行そのものが「直していない」「未確認」「not yet」 などを含む項目 (本人の発言の一覧の節は見ない)
  Q  本人の問い (？ / なぜ / って何 / だっけ / why など) と、 その turn の返事 — 説明・導出・判断の理由は問いへの答えに出やすい
  R  圧縮より前の turn の返事のうち、 問いでない依頼 (「進めて」 など) への返事 — 圧縮の後は手元に無い
  P  (--delegated のときだけ) 最後の圧縮の後の、 問いでない依頼への返事 — 締めを別の worker に渡したとき
     (closing-sweep.md#delegated-sweep)。 依頼元はこの返事を context に持つが、 worker は持たない = 既定では出さない。
     この返事を worker が並べられず、 会話記録を手で抜き出して読んだ (実測)
  Q・R・P の本文 (--show・--json の text) = その turn の返事の全部を時刻順につないだもの。 一覧の 1 行は、 一番長い返事の頭と、 返事の本数。
     実測: 一番長い 1 本だけを出していた間は、 短い返事にだけあった問い・期限・約束が一覧にも --show にも出ず、 締めの照合が通ったまま落ちた
  ⏪ = 圧縮より前 (今の context に無い。 全文 = --show <id>)
  本人の発言 = type=user の行と、 turn の途中に打った発言 (type=attachment の queued_command、 origin=human)。 途中の発言の後の
  返事はその発言の候補に入る。 起動文・別 session の message・app の知らせ・API の誤りの後の再試行は数えない。 読み方の正本 =
  lib/owner_turn.py (conventions/hook-authoring.md#owner-turn-reader。 実測: 途中に打った問いを読まず Q が 0 件と出た)

処分の file (--check FILE) — 1 行 1 候補、 空白区切り、 # から行末は注記:
  <id> 記録済み|recorded <根拠>      既に記録にある。 根拠 = path:行 / path:行@commit (行を commit に固定 = 後で同じ file を
                                    別の worker が書いても行がずれない) / path#anchor / <git repo の dir>@<commit>。 素の path:行 は、
                                    処分の file を commit した後にその行が変わると ⚠️ (実測: 根拠の行がずれて無関係な文を指したまま通った)。
                                    暗号化などの filter のある file (git-crypt) は git blame が暗号文の行を数えるので、 処分の file の
                                    commit の時の版を復号して同じ行の文を今と比べる。 その版を読めなければ「動いたか分からない」 の ⚠️
  <id> 足した|added <根拠>          この締めで記録した。 根拠は同じ形
  <id> 記録しない|不要|skip <理由>   記録しない (知見を含まない・教科書の内容・本人が記録しないと決めた など)
  path は --base (既定 = 今の dir。 今の dir が git の repo の中で、 path の頭の dir がそこに無ければ、 repo の隣から) から。 照合の出力は根拠の行 (commit なら題) を候補の文の隣に出す = 「直していない」 の項目に
  「その話は扱わない」 と書いた行を根拠に挙げたような食い違いが目に見える。 「記録済み」 の根拠の行そのものが未決の書き方
  (扱わない・未検算・保留 など) なら ⚠️ を付ける (読み直す印。 exit は変えない)。 候補が 1 件でも処分を欠く・根拠が実在しないと exit 1。

使い方:
  session-reply-knowledge-report.py <session id か先頭の数文字>     # 既定は環境変数 CLAUDE_CODE_SESSION_ID
  session-reply-knowledge-report.py abcd1234 --show Q3                # その候補の返事 (要約の項目) の全文
  session-reply-knowledge-report.py abcd1234 --check dispositions.txt [--base ~/work]
  session-reply-knowledge-report.py abcd1234 --check dispositions.txt --summary   # 結果の行だけ (別の窓 = 検収係で照らすとき、 本人の発言を出さない)
  session-reply-knowledge-report.py abcd1234 --delegated [--check …]  # 締めを渡された worker が回す (P も並べる・照合する)
  session-reply-knowledge-report.py abcd1234 --json
  session-reply-knowledge-report.py --codex <Codex の session の id か rollout の path> [--check …]   # Codex の会話記録を読む
        (response_item の user / assistant の message と compacted の要約。 app が user 役で差し込む文 〔AGENTS.md の指示・
        環境の文脈・開いた頁・hook の prompt〕 は turn にしない。 探す dir = $CODEX_HOME か ~/.codex の sessions と
        archived_sessions、 --codex-dir で替える。 圧縮した .jsonl.zst は lib/compressed_jsonl.py で展開する。
        実測: Codex の締めでこの道具が回らず、 手でまとめた一覧で本人の問いの逐語と答えの表が落ちた = closing-sweep.md#codex-reply-knowledge)
  session-reply-knowledge-report.py <id> --owner-verbatim --check FILE   # 研究の対話係の締め: 問いでない発言も候補に並べ
        (--delegated と同じ)、 本人の発言の候補の「記録済み」「足した」 は根拠の file (commit なら差分) に発言が逐語で在ることも
        求める (空白は無視、 長い発言は頭の 300 字。 closing-sweep.md#dialogue-window-sweep)
  session-reply-knowledge-report.py --hook-stop < <Stop hook の JSON>   # 締め (/wrap) の turn で照合が通っていなければ 1 回差し戻す
  session-reply-knowledge-report.py <id> --sweep [--from-start] [--out DIR] [--jobs N] [--limit N]   # 締めの段の道具 7 つを並べて回す
        (Bash の run_in_background で 1 回)。 段ごとに、 前の締めの後に増えた分だけを短く並べ、 全文は --out の dir に置く。 読めなかった段は
        「0 件」 と言わず ⚠️ で出す (終了値 1)。 なぜ (実測) = Stop hook が見る段だけが回り、 1 つずつ打つ段は /wrap-close の締めの
        半分以上で落ちた (conventions/closing-sweep.md#sweep-in-one-run)
  session-reply-knowledge-report.py --selftest
一覧の 1 行は 200 字以内 (cut で切って読んでも id と問いが残る)。
--hook-stop は記録の末尾 4 MB (API 送信の写しの行を除いて数える = tail_lines) を読み、 締めの印 (/wrap・wrap の skill・締めを渡した依頼の受け取りの印) が無ければすぐ戻る
(Stop のたびに呼ばれるため)。 締めを渡した依頼 (scripts/wrap-delegate-spec.py の骨で渡したもの) を受け取った turn では、
受け取りの直後の hook が出す印 (`wrap-delegate: target=<id8>`) が名指す session の id の --check が通るまで 1 回差し戻す
(依頼元が自分の窓で回す 1 行 = closing-sweep.md#delegated-reply-knowledge-check)。
差し戻しは 1 turn に 1 回 (自分の差し戻しが同じ turn にあれば見ない。 他の hook の差し戻しの後は判定する =
conventions/hook-authoring.md#stop-hook-active-other-hooks)。 hooks/ の入口の file は保護された file で、 置くには本人の裁定が要る。
締めに入る前に model の切り替えを頼んで止まった turn (待ち) は差し戻さない。 照合は、 切り替わった後に締めが始まった turn で求める =
その turn に /wrap の印が無くても、 待ちを覚えていて見る (条件 = _switch_wait / _closing_after_wait、 規則 =
conventions/closing-sweep.md#model-switch-wait。 実測: 切り替えを頼む返事で終えた turn を差し戻した。 待ちを外すだけだと、 本人が
「切り替えた」 と答えた締めの turn には印が無く、 照合が黙って効かなくなる)。

OS: macOS / Linux / Windows (Git Bash・PowerShell) で同じに動く (標準 library、 Python 3.8+、 出力は UTF-8)。
"""
import argparse
import calendar
import concurrent.futures
import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("ssr", HERE / "session-scripts-report.py")
ssr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ssr)
sys.path.insert(0, str(HERE / "lib"))
from git_blob import read_blob  # noqa: E402  (版を作業 tree の形で読む共通の道具 = conventions/hook-authoring.md#blob-read-git-crypt)
# 本人の発言の読み手の正本 (turn の途中に打った発言 = queued_command の attachment、 起動文・別 session の message・app の知らせ・
# API の誤りの後の再試行を外す) = conventions/hook-authoring.md#owner-turn-reader。 同じ repo の lib/ から読む (#owner-turn-lookup)
import owner_turn  # noqa: E402

QUESTION = re.compile(r"[？?]|なぜ|なんで|何で|どうして|って(何|なに|なん)|だっけ|とは\s*$|\bwhy\b|\bwhat\b|\bhow come\b", re.I)
OPEN_HEAD = re.compile(r"未記録|未決|未解決|未確認|未検証|未検算|未導出|残る|残り|やり残し|保留|pending|remaining|open (items|questions)|\btodo\b", re.I)
OPEN_LINE = re.compile(r"直していない|していない|書いていない|入れていない|未記録|未決|未解決|未確認|未検証|未検算|未導出|保留|が要る|要確認|"
                       r"not yet|unresolved|pending|still needs|left to do", re.I)
NONE_LINE = re.compile(r"(は|も)(無い|ない|なし|ありません)[。.]?\s*$|^(none|no (new|explicit|pending)\b)", re.I)
SKIP_SECTION = re.compile(r"user messages|本人の発言", re.I)
SECTION = re.compile(r"^(\d+\.\s+|#+\s+)\**(.+?)\**\s*:?\s*$")
BULLET = re.compile(r"^(\s*)(?:[-*•]|\d+\.)\s+(.*)$")
LABEL_ONLY = re.compile(r"^\*\*(.+?)\*\*\s*[:：]?\s*$")
NOT_TURN_HEADS = ("Base directory for this skill", "This session is being continued", "<system-reminder>", "<task-notification>",
                  "<local-command", "Another Claude session", "Stop hook feedback", "[Request interrupted")
LEADING_REMINDERS = re.compile(r"^(?:\s*<system-reminder>.*?</system-reminder>)+\s*", re.S)
PENDING_EVIDENCE = re.compile(r"対象外|扱わない|触れない|未検算|未導出|未検証|未記録|未確認|今後|保留|out of scope|not covered|\bTODO\b", re.I)
BLOCK_MARK = "返事にしか無い知見の照合が通っていません"
WRAP_MARK = re.compile(rb"<command-name>/wrap</command-name>|skills[/\\]+wrap\b|\"skill\": ?\"(?:[\w-]+:)?wrap\"|wrap-delegate: target=")
# 締めを渡した依頼を受け取った印 (scripts/wrap-delegate-spec.py の ACCEPT_MARK の ASCII の部分。 変えるときは両方)
DELEGATE_MARK = re.compile(r"wrap-delegate: target=([0-9a-f]{8})")
STATUS = {"記録済み": "recorded", "recorded": "recorded", "足した": "added", "added": "added",
          "記録しない": "skip", "不要": "skip", "skip": "skip"}


def _text(entry):
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _one_line(s, n):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def _turn_head(entry):
    """本人が始めた turn の入口なら、 その発言 (slash command は名前) を返す。 そうでなければ None。"""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary"):
        return None
    text = _text(entry).strip()
    if not text:
        return None
    m = re.search(r"<command-name>([^<]+)</command-name>", text)
    if m:
        return m.group(1).strip()
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return None
    if isinstance(origin, dict) and origin.get("kind") == "human":
        # app が本人の発言の頭に差し込む通知の段 (Linked sessions now など) を外す。 外さないと本人の問いが
        # 「<system-reminder> で始まる = 本人の turn でない」 に落ちる (実測)。 origin の無い発言 (別 session の依頼など) は従来どおり
        text = LEADING_REMINDERS.sub("", text).strip()
        if not text:
            return None
    if text.startswith(NOT_TURN_HEADS):
        return None
    return text


def _owner_head(entry, after_api_error=False):
    """候補の頭になる本人の発言 (slash command は名前) か None。 _turn_head (turn の入口) に、 turn の途中に打った発言
    (`queued_command` の attachment) を足し、 本人の発言かの判定を lib/owner_turn.py の owner_text に揃える = 起動文
    (「Background (from the session that started this one)」)・`<cross-session-message` で始まる行・app の知らせ・API の誤りの
    直後の「Try again」 を外す (conventions/hook-authoring.md#transcript-human-vs-peer-message)。
    実測: 途中に打った本人の問い 2 つが type=user の行でなく attachment の行で入り、 Q が 0 件と出て締めの照合から落ちた。"""
    if entry.get("type") == "attachment":
        return owner_turn.owner_text(entry, after_api_error=after_api_error) or None
    head = _turn_head(entry)
    if head is None or head.startswith("/"):
        return head   # slash command の turn は候補にしないが、 前の turn の返事の区切りにはする
    return owner_turn.owner_text(entry, after_api_error=after_api_error) or None


def _owner_heads(entries):
    """[(行の位置, 本人の発言)] (時刻順でなく file の順 = 途中に打った発言は、 agent に渡った位置に並ぶ)。"""
    out, api_error = [], False
    for i, e in enumerate(entries):
        if e.get("type") == "assistant":
            api_error = bool(e.get("isApiErrorMessage"))
            continue
        head = _owner_head(e, after_api_error=api_error)
        if head is not None:
            out.append((i, head))
    return out


def summary_items(text):
    """要約の文から「未決」 の項目を [(見出し, 項目の文)] で返す。"""
    items, section_open, skip, label_stack = [], False, False, []
    for raw in text.splitlines():
        if not raw.strip() or raw.startswith(("If you need specific details", "Continue the conversation", "The messages after this summary")):
            continue
        sec = SECTION.match(raw)
        if sec and not raw.startswith(" "):
            name = sec.group(2)
            skip = bool(SKIP_SECTION.search(name))
            section_open = bool(OPEN_HEAD.search(name))
            label_stack = [(-1, name, section_open)]
            continue
        if skip:
            continue
        b = BULLET.match(raw)
        if not b:
            continue
        indent, body = len(b.group(1)), b.group(2).strip()
        while label_stack and label_stack[-1][0] >= indent:
            label_stack.pop()
        under_open = any(o for _i, _n, o in label_stack)
        label = LABEL_ONLY.match(body)
        if label:
            label_stack.append((indent, label.group(1), bool(OPEN_HEAD.search(label.group(1)))))
            continue
        parent = label_stack[-1][1] if label_stack else ""
        if NONE_LINE.search(body.replace("**", "")):
            continue
        if under_open or OPEN_LINE.search(body):
            items.append((parent, body.replace("**", "")))
    return items


def scan(entries, delegated=False):
    """候補を時刻順の dict の list で返す (id, kind, ts, pre, head, text)。
    delegated = 最後の圧縮の後の、 問いでない依頼への返事も P として並べる (締めを渡された worker の context には無い)。"""
    bounds = [i for i, e in enumerate(entries) if e.get("type") == "system" and e.get("subtype") == "compact_boundary"]
    last_bound = bounds[-1] if bounds else -1
    cands, s_n, num = [], 0, {"Q": 0, "R": 0, "P": 0}
    for n, b in enumerate(bounds):
        ts = entries[b].get("timestamp", "")
        summ = next((e for e in entries[b + 1:b + 8] if e.get("isCompactSummary")), None)
        for parent, body in summary_items(_text(summ) if summ else ""):
            s_n += 1
            cands.append({"id": "S%d" % s_n, "kind": "S", "ts": ts, "pre": False,
                          "head": "圧縮 %d の要約" % (n + 1), "text": (parent + " › " if parent else "") + body})
    heads = _owner_heads(entries)   # turn の途中に打った発言も頭 = その後の返事がその発言への答え
    carried = ""  # 返事の前に続けて打った本人の発言は、 次の発言と 1 つの問いにまとめる
    for k, (i, head) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(entries)
        texts = [_text(e).strip() for e in entries[i + 1:end] if e.get("type") == "assistant"]
        texts = [t for t in texts if t]
        if not texts and not head.startswith("/"):
            carried += head + " / "
            continue
        head, carried = carried + head, ""
        if not texts or head.startswith("/"):
            continue
        pre = i < last_bound
        is_q = bool(QUESTION.search(head))
        if not is_q and not pre and not delegated:
            continue
        kind = "Q" if is_q else ("R" if pre else "P")
        num[kind] += 1
        # 本文 = turn の返事の全部。 1 本だけ選ぶと、 残りの返事の問い・期限・約束が読む側に出ない。 lead = 一覧の 1 行 (一番長い返事の頭)
        cands.append({"id": kind + str(num[kind]), "kind": kind, "ts": entries[i].get("timestamp", ""), "pre": pre, "head": head,
                      "replies": len(texts), "lead": _one_line(max(texts, key=len), 150), "text": "\n\n".join(texts)})
    return cands, len(bounds)


# API 送信の写しの行 (前の発言と道具の呼び出しを送信の形で繰り返す)。 会話の行ではないので読まない
API_COPY = '"api-request-blob"'


def load(path):
    out = []
    for line in open(path, encoding="utf-8", errors="replace"):
        if API_COPY in line[:300]:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict):
            out.append(o)
    return out


# ---- Codex の会話記録 (rollout) の読み口 (closing-sweep.md#codex-reply-knowledge)
# app が本人の発言の前後に user 役で差し込む文 (本人の発言ではない = turn の頭にしない。 実測の rollout の頭の形)
CODEX_NOT_HEADS = ("# AGENTS.md instructions", "<environment_context", "<external_codex_apps_open_page", "<hook_prompt",
                   "<user_instructions", "<skill", "<turn_aborted", "<subagent_notification", "<INSTRUCTIONS>")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def codex_entries(lines):
    """Codex の rollout の行を、 scan() が読む Claude の記録の形に写す (本人の発言・返事の文・圧縮の印だけ)。
    response_item の message (role = user / assistant) と compacted (圧縮の要約) を読み、 道具の呼び出し・思考・developer 役は読まない。"""
    out = []
    for line in lines:
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        ts, p = o.get("timestamp", ""), o.get("payload") if isinstance(o.get("payload"), dict) else {}
        if o.get("type") == "compacted":
            out.append({"type": "system", "subtype": "compact_boundary", "timestamp": ts})
            out.append({"type": "user", "isCompactSummary": True, "timestamp": ts,
                        "message": {"content": str(p.get("message") or "")}})
            continue
        if o.get("type") != "response_item" or p.get("type") != "message":
            continue
        text = "\n".join(x["text"] for x in p.get("content") or []
                         if isinstance(x, dict) and isinstance(x.get("text"), str)).strip()
        if not text:
            continue
        if p.get("role") == "user":
            human = not text.startswith(CODEX_NOT_HEADS)
            out.append({"type": "user", "timestamp": ts, "message": {"content": text},
                        "origin": {"kind": "human" if human else "harness"}})
        elif p.get("role") == "assistant":
            out.append({"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "text", "text": text}]}})
    return out


def codex_dirs():
    home = Path(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"))
    return [home / "sessions", home / "archived_sessions"]


def codex_paths(ident, dirs=None):
    """記録の file (path を渡せばそれ) か、 session の id (完全か先頭の数文字) に当たる rollout の file。
    同じ session の平文 (.jsonl) と圧縮 (.jsonl.zst) は両方返す (読むときに同じ行を 1 回にする)。"""
    p = Path(ident).expanduser()
    if p.is_file():
        return [p]
    found = []
    for d in dirs or codex_dirs():
        d = Path(d)
        if not d.is_dir():
            continue
        for f in sorted(d.rglob("*.jsonl*")):
            m = UUID.search(f.name)
            if (f.name.endswith(".jsonl") or f.name.endswith(".jsonl.zst")) and m and m.group(0).startswith(ident.lower()):
                found.append(f)
    ids = {UUID.search(f.name).group(0) for f in found}
    if len(ids) > 1:
        raise ValueError("id の頭 %s に当たる Codex の session が %d 個ある (完全な id を渡す): %s" % (ident, len(ids), ", ".join(sorted(ids))))
    return found


def codex_load(paths):
    """rollout の file 群を読む (圧縮 → 平文の順、 両方にある同じ行は 1 回だけ)。 圧縮を読めない機械では ValueError。
    返すのは行でなく codex_entries の形 (本人の発言・返事の文・圧縮の印の dict の list = 道具の呼び出しの行は落ちる)。
    生の行 (send_message_to_thread などの道具の呼び出しも) が要るなら lib/compressed_jsonl.py の open_lines で読む (実測)。"""
    import compressed_jsonl as cj  # lib/ (sys.path に入れてある)
    lines, seen = [], set()
    tally = __import__("collections").Counter()
    for f in sorted(paths, key=lambda q: not q.name.endswith(".zst")):
        with cj.open_lines(f, errors="replace", tally=tally) as fh:
            for line in fh:
                key = line.rstrip("\r\n")
                if len(paths) > 1:
                    if key in seen:
                        continue
                    seen.add(key)
                lines.append(key)
    msg = cj.report(tally)
    if msg:
        raise ValueError(msg)
    return codex_entries(lines)


# ---- 研究者の発言が根拠の file に逐語で在るか (--owner-verbatim。 研究の対話係の締め = closing-sweep.md#dialogue-window-sweep)
OWNER_WORDS_MAX = 300  # 長い発言は頭のこの字数 (空白を除いて) を照らす


def _squash(s):
    return re.sub(r"\s+", "", s or "")


def evidence_text(ev, base):
    """根拠 (path:行 / path:行@commit / path#anchor / <repo の dir>@<commit>) が指す file の全文 (commit なら差分) か ''。"""
    base = Path(base)
    m = re.match(r"^(.+?)@([0-9a-f]{7,40})$", ev)
    if m and (base / m.group(1)).is_dir():
        return _git_out(["show", "--format=%B", m.group(2)], base / m.group(1)) or ""
    m2 = re.match(r"^(.+?):\d+(?:-\d+)?@([0-9a-f]{7,40})$", ev)
    if m2:
        return version_text(base / m2.group(1), m2.group(2))[1] or ""
    f = base / re.split(r"#|:(?=\d)", ev, maxsplit=1)[0]
    try:
        return f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _in_record(words, text):
    """発言が記録 (空白を除いた text) に在るか。 続けて在るか、 改行を含む発言なら行ごとに在る (記録が行の頭に引用の印を足した形・
    commit の差分が行ごとに + を挟んだ形・1 回に打った 2 つの答えを台帳の別の行に分けた形。 実測: 3 行に分けて在る発言を「逐語で無い」 と出した)。"""
    want = _squash(words)[:OWNER_WORDS_MAX]
    if want in text:
        return True
    lines, n = [], 0
    for ln in map(_squash, words.splitlines()):
        if ln and n < OWNER_WORDS_MAX:
            lines.append(ln[:OWNER_WORDS_MAX - n])
            n += len(ln)
    return len(lines) > 1 and all(ln in text for ln in lines)


def owner_words_missing(head, ev, base):
    """head (本人の発言。 続けて打った発言は ' / ' でつないである) のうち、 根拠の file に逐語で無いものの list。"""
    text = _squash(evidence_text(ev, base))
    return [part for part in head.split(" / ") if _squash(part) and not _in_record(part, text)]


def tail_lines(path, max_bytes=4_000_000, most=64_000_000):
    """記録の末尾の行。 API 送信の写しを除いて max_bytes になるまで遡る (読むのは most まで)。
    実測: 写しの行が末尾の 4 MB を埋め、 締めの印か本人の発言が窓の外に出て、 照合を求めるはずの締めで hook が黙った。"""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size, want = f.tell(), max_bytes
        while True:
            f.seek(max(0, size - want))
            lines = f.read(min(size, want)).split(b"\n")
            if size > want:
                lines = lines[1:]  # 途中から読んだ最初の行は切れている
            lines = [ln for ln in lines if API_COPY.encode() not in ln[:300]]
            if want >= min(size, most) or sum(map(len, lines)) >= max_bytes:
                return lines
            want *= 2


def tail_entries(path, max_bytes=4_000_000):
    """記録の末尾 (tail_lines) を読む (Stop のたびに全体を読まない)。 締めの印が無ければ [] を返す。 印は在るのに本人の発言が
    1 つも無ければ、 発言が窓の外に出ているので記録の頭から読む。"""
    lines = tail_lines(path, max_bytes)
    if not any(WRAP_MARK.search(ln) for ln in lines):  # 「wrap」 だけでは絞れない (desktop は毎 turn wrap_up を呼ぶ)
        return []
    out = _parsed(lines)
    if _wrap_marks(out) and not any(_turn_head(e) is not None for e in out):
        return load(path)
    return out


def _parsed(lines):
    out = []
    for line in lines:
        try:
            o = json.loads(line.decode("utf-8", errors="replace"))
        except ValueError:
            continue
        if isinstance(o, dict):
            out.append(o)
    return out


# the skills whose turn is a closing turn: wrap-close runs the whole wrap procedure before it closes the window
# (conventions/closing-sweep.md#wrap-close) = the same check is due in its turn
WRAP_SKILLS = ("wrap", "wrap-close")


def _tool_uses(entry):
    """assistant の行の tool_use の block (無ければ [])。"""
    content = (entry.get("message") or {}).get("content") if entry.get("type") == "assistant" else None
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"] if isinstance(content, list) else []


def _wrap_marks(entries):
    """締めの印 (/wrap・/wrap-close の発言、 その skill の本文、 Skill tool の起動) のある行の位置。"""
    out = []
    for i, e in enumerate(entries):
        t = _text(e) if e.get("type") == "user" else ""
        if _turn_head(e) in tuple("/" + n for n in WRAP_SKILLS):
            out.append(i)
        elif t.startswith("Base directory for this skill:") and t.splitlines()[0].rstrip("/ ").endswith(
                tuple(sep + "skills" + sep + n for n in WRAP_SKILLS for sep in ("/", "\\"))):
            out.append(i)
        elif any(b.get("name") == "Skill" and str((b.get("input") or {}).get("skill", "")).split(":")[-1] in WRAP_SKILLS
                 for b in _tool_uses(e)):
            out.append(i)
    return out


def _delegated_targets(span):
    """turn の中で、 締めを渡した依頼を受け取った印 (受け取りの直後の hook が出す、 DELEGATE_MARK) が名指す session の id8。"""
    out = []
    for e in span:
        if e.get("type") == "attachment":
            for m in DELEGATE_MARK.finditer(json.dumps(e.get("attachment") or {}, ensure_ascii=False)):
                if m.group(1) not in out:
                    out.append(m.group(1))
    return out


# 締めに入る前に model の切り替えを頼んで止まった turn (待ち) の読み方。 規則 = conventions/closing-sweep.md#model-switch-wait。
# 待ちの文 = 1 つの文の中に、 model の語 + 切り替えの語 + 頼みかこれからの形。 済んだ形 (「切り替えてから締めました」) は数えない。
# re.A = 英字の語の境を日本語の隣でも効かせる (conventions/shell-multibyte-truncation.md#python-word-boundary-cjk)
SWITCH_MODEL = re.compile(r"モデル|メニュー|\bmodel\b|\bmenu\b|opus|sonnet|haiku|fable|\bsol\b|astra", re.I | re.A)
SWITCH_VERB = re.compile(r"切り?替[えわ]|切替|選[んび]|\bswitch(?:ing)?\b|\bchange\b|\bpick\b|\bselect\b", re.I | re.A)
SWITCH_ASK = re.compile(r"ください|下さい|もらえ|いただけ|頂け|ほしい|欲しい|お願い|要り|必要|[ただ]ら|[てで]から|まで|次第|待ち|待[っつ]|"
                        r"後[にの、]|\bplease\b|\bonce\b|\bafter\b|\bthen\b|\bwait", re.I | re.A)
# 切り替えが要らないと書いた文 (「切り替えは要りません」)。 ほかの物が不要と書いただけの文は、 頼みのまま
SWITCH_NOT = re.compile(r"切り?替え?[^。、\n]{0,8}?(?:要りません|要らない|不要|必要(?:は|も)?(?:ありません|ない)|なくて|ません)|\bno need to switch\b", re.I | re.A)
SWITCH_DONE = re.compile(r"(?:ました|した|済み(?:です)?|済)[\s*)）」]*$")
THIS_WINDOW = re.compile(r"この窓|この session|頼み直|\bthis (?:window|session)\b", re.I | re.A)
# 締めが始まった印 = この session を読む締めの道具を python で走らせた (名を grep・sed しただけ・--selftest は数えない)
SWEEP_RUN = re.compile(r"(?:(?:^|[;&|\n])\s*|(?<![\w-])(?:python[0-9.]*|py)(?:\s+-\S+)*\s+)[\"']?(?:[^\s;&|]*/)?"
                       r"(?P<tool>(?:session-(?:reply-knowledge|scripts|claims|open-questions|fetched-docs)-report|subagent-reports|"
                       r"headless-worker-reports)\.py)(?![^\n;&|]*--(?:selftest|help))")
# 道具の名を loop か関数に並べて回す形 (`for t in session-scripts-report …; do python3 $t.py`) = 名が command のどこかに在り、 python に
# 渡す script の名そのものが変数 (`$S/foo.py` のような置き場所だけの変数は数えない)
SWEEP_NAME = re.compile(r"(?:session-(?:reply-knowledge|scripts|claims|open-questions|fetched-docs)-report|subagent-reports|headless-worker-reports)")
SCRIPT_IN_VAR = re.compile(r"(?<![\w-])python[0-9.]*(?:\s+-\S+)*\s+[\"']?(?:[^\s;&|]*/)?[^\s;&|/]*\$(?:\{?=?\w+\}?|[@*])[^\s/;&|]*(?=[\s;&|]|$)"
                           r"(?![^\n;&|]*--(?:selftest|help))")
# 締めの段の道具 (手順 = conventions/closing-sweep.md の 0.3 と 0.5 の表)。 まとめて回す口 (--sweep)・Stop の差し戻しの文・閉じる前の一覧
# (child-wrap-check.py --close-plan) が、 この 1 つの表で「まだ回していない段」 を数える
CLOSING_STAGES = (
    ("session-reply-knowledge-report", "返事にしか無い知見"),
    ("session-claims-report", "根拠の無い検算の主張と先送り"),
    ("session-open-questions-report", "答えの無い箱の問い"),
    ("session-scripts-report", "その場で書いた script"),
    ("session-fetched-docs-report", "読んだ原典"),
    ("subagent-reports", "agent の報告"),
    ("headless-worker-reports", "Bash から起こした worker"),
)
SWEEP_ALL = re.compile(r"\s--sweep(?![\w-])")
HAND_OVER = re.compile(r"(?<![\w-])wrap-delegate-spec\.py[\"']?\s+[\"']?([0-9a-f]{8})")
CLOSING_GAP_H = 3  # 前の締めの起動からこの時間の内の起動は、 同じ締めの続き (/wrap-close の途中で wrap の skill を起動する形)
# file を書いた・commit した印 (git は subcommand の位置だけ = 「git log --grep=push」「git config push.default」 は数えない)。 child-wrap-check.py も使う
WRITE_TOOLS = frozenset(("Edit", "Write", "MultiEdit", "NotebookEdit"))
GIT_WRITE = re.compile(r"\bgit(?:\s+-[Cc]\s+\S+|\s+--[\w-]+(?:=\S+)?)*\s+(?:commit|push)\b")
# この窓の締めを終えたと書いた文 (「締めました」 の後に「次は model を切り替えて」 と書いた返事を、 待ちと読まない)。 子・書記係・別の窓の
# 締めの話は数えない (それを締めてから自分の切り替えを頼む形がある = closing-sweep.md#wrap-close) = 文の頭か「この窓」 に続くときだけ
CLOSED_SAID = re.compile(r"(?:^[\s\-*>#・]*|、\s*|(?:この窓|この session|ここ|こちら|これ|以上)[のはもで]*\s*)(?:これで|すべて|全部|ぜんぶ)?\s*"
                         r"(?:締め|仕上げ|(?<!/)\bwrap)\s*(?:[をはがも]\s*(?:これで|すべて|全部|ぜんぶ)?\s*)?"
                         r"(?:ました|終え(?:た|ました)|終わ(?:った|り)|済ませ(?:た|ました)|済み|済んだ|完了|終了)|"
                         r"\b(?:closing|wrap(?:ped)?(?: up)?) (?:is )?(?:done|complete|finished)\b", re.I | re.A)
# 待ちの後の「締めてよい」 の一言。 切り替わっていれば短い合図でも読み、 切り替わっていなければ「この model のまま締めて」 だけを読む
GO_SWITCHED = re.compile(r"切り?替|切替|[替変]えた|選んだ|このまま|opus|sonnet|haiku|fable|締め(?:て|よう|る)|仕上げ(?:て|よう)|\bwrap|"
                         r"\bswitch|^\s*(?:go\b|ok\b|はい|うん|よし|どうぞ|お願い|よろしく|続けて|進めて|やって|始めて)", re.I | re.A)
GO_SAME = re.compile(r"このまま(?!待)|締め(?:て|よう)|仕上げて|\bwrap\s*(?:して|しよう)", re.I | re.A)


def _asks_switch(text):
    return any(SWITCH_MODEL.search(s) and SWITCH_VERB.search(s) and SWITCH_ASK.search(s) and not SWITCH_DONE.search(s)
               and not SWITCH_NOT.search(s)
               for s in re.split(r"[。\n！!？?]", text))


def sweep_tool(cmd):
    """command が走らせた締めの道具の file 名 (走らせていなければ "")。"""
    m = SWEEP_RUN.search(cmd)
    if m:
        return m.group("tool")
    m = SWEEP_NAME.search(cmd) if SCRIPT_IN_VAR.search(cmd) else None
    return m.group(0) + ".py" if m else ""


def sweep_tools(cmd):
    """command が走らせた締めの道具の名 (.py なし) の set。 --sweep は全部の段を回す口。"""
    out = set()
    for m in SWEEP_RUN.finditer(cmd):
        name = m.group("tool")[:-3]
        out.add(name)
        if name == CLOSING_STAGES[0][0] and SWEEP_ALL.search(re.split(r"[\n;&|]", cmd[m.end():], maxsplit=1)[0]):
            return {t for t, _w in CLOSING_STAGES}
    if SCRIPT_IN_VAR.search(cmd):
        out |= set(SWEEP_NAME.findall(cmd))
    return out


def _bash(entry):
    return [str((b.get("input") or {}).get("command", "")) for b in _tool_uses(entry) if b.get("name") == "Bash"]


def stages_left(entries):
    """entries の中でまだ回していない締めの段 [(道具, 段の名)]。"""
    ran = set().union(*[sweep_tools(c) for e in entries for c in _bash(e)])
    return [(t, w) for t, w in CLOSING_STAGES if t not in ran]


def _wrote(entry):
    return any(b.get("name") in WRITE_TOOLS or (b.get("name") == "Bash" and GIT_WRITE.search(str((b.get("input") or {}).get("command", ""))))
               for b in _tool_uses(entry))


def _says_closed(text):
    return any(CLOSED_SAID.search(s) for s in re.split(r"[。\n！!？?]", text))


def _entry_model(entry):
    m = str((entry.get("message") or {}).get("model") or "") if entry.get("type") == "assistant" else ""
    return "" if m.startswith("<") else m   # <synthetic> = API の誤りの行


def _switch_asks(entries):
    """[(行の位置, その行の model)] = model の切り替えを頼む文を書いた行。 読むのは返事・締めの箱 (wrap_up の問いと要約)・
    起こした窓に送った message (この窓の話のときだけ = 子の窓の切り替えの話を数えない)。"""
    out = []
    for i, e in enumerate(entries):
        model = _entry_model(e)
        if not model:
            continue
        texts = [_text(e)]
        for b in _tool_uses(e):
            inp, name = b.get("input") or {}, str(b.get("name") or "")
            if name.endswith("wrap_up"):
                texts.append("%s\n%s" % (inp.get("ask") or "", inp.get("recap") or ""))
            elif name.endswith(("SendMessage", "send_message")) and THIS_WINDOW.search(str(inp.get("message") or "")):
                texts.append(str(inp.get("message")))
        if any(_asks_switch(t) for t in texts):
            out.append((i, model))
    return out


def _ran_sweep(entries):
    return any(b.get("name") == "Bash" and sweep_tool(str((b.get("input") or {}).get("command", "")))
               for e in entries for b in _tool_uses(e))


def _blocked(entries):
    return any(e.get("type") == "user" and BLOCK_MARK in _text(e) for e in entries)


def _passed_checks(entries):
    """通った照合 (--check で欠け 0 件) の command の list。"""
    runs, passed = {}, []
    for e in entries:
        content = (e.get("message") or {}).get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and b.get("name") == "Bash":
                cmd = str((b.get("input") or {}).get("command", ""))
                if "session-reply-knowledge-report" in cmd and "--check" in cmd:
                    runs[b.get("id")] = cmd
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in runs:
                c = b.get("content")
                out = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                if "欠け・根拠の無いもの 0 件" in out:
                    passed.append(runs[b.get("tool_use_id")])
    return passed


def _switch_wait(entries, marks):
    """最後の締めの印の後が、 model の切り替えを待って止まった形なら (最後に頼んだ行の位置, 頼んだ model)、 でなければ None。
    頼む前に締めの道具を回していれば締めは始まっている = 待ちでない。 「締めました」 と書いた後に頼む文も待ちでない (次の仕事の話)。 前の締めの印の後にも頼んでいて model がもう替わっているなら、
    替わった先の model がもう一度頼んでも待ちにしない (切り替えの済んだ窓が、 頼む文を書くだけで照合を外せないように)。"""
    asks = [a for a in _switch_asks(entries) if a[0] > marks[0]] if marks else []
    mine = [a for a in asks if a[0] > marks[-1]] if marks else []
    if not mine:
        return None
    model = mine[0][1]
    ask_at = [i for i, m in mine if m == model][-1]
    # 頼む文の後、 同じ turn で同じ model が書き進めていれば、 止まっていない (途中の文に切り替えの語があるだけ)
    if any(_entry_model(e) == model and _wrote(e) for e in itertools.takewhile(lambda e: not _is_prompt(e), entries[ask_at + 1:])):
        return None
    before = entries[marks[-1] + 1:ask_at + 1]
    if _ran_sweep(before) or any(_says_closed(_text(e)) for e in before if e.get("type") == "assistant"):
        return None
    if any(i < marks[-1] and m != model and not _passed_checks(entries[i:]) for i, m in asks):
        return None
    return ask_at, model


def wrap_runs(entries):
    """締めの回ごとの {"marks": [印の行の位置], "wait": 切り替えを頼んだ行の位置か None, "start": 締めが始まった行の位置か None} (古い順)。
    始まったと読むのは、 したことだけで決める (返事の言葉では決めない = 言い回しの読み違いが「締めた」 の側に倒れない):
      起動と同じ turn に締めの道具か書き込み・commit が在る → 印の行から
      起動の turn に無く、 後の turn で締めの道具を回した → その行から (後の turn の書き込みだけでは決めない = 別の仕事かもしれない)
      model の切り替えを頼んで止まった回 (wait) → 頼んだ後に締めの道具を回した行から (頼む前の書き込みは締めでない)
      どれも無い → None = 締めていない (切り替え待ちのまま・起動の直後に API の拒否で止まった など)
    1 つの起動が残す 2 つの印 (Skill tool の起動か /wrap の発言と、 差し込まれる skill の本文) は 1 回にまとめる。
    子の締めを確かめる道具 (child-wrap-check.py) がこの関数で「wrap の記録」 を数える。"""
    runs = []
    for i in _wrap_marks(entries):
        body = _text(entries[i]).startswith("Base directory for this skill:")
        if body and runs and not any(_is_prompt(e) for e in entries[runs[-1]["marks"][-1] + 1:i]):
            runs[-1]["marks"].append(i)
        else:
            runs.append({"marks": [i], "wait": None, "start": None})
    marks = []
    for k, run in enumerate(runs):
        marks += run["marks"]
        end = runs[k + 1]["marks"][0] if k + 1 < len(runs) else len(entries)
        wait, first = _switch_wait(entries[:end], marks), run["marks"][0]
        turn = [entries[first]] + list(itertools.takewhile(lambda e: not _is_prompt(e), entries[first + 1:end]))
        if wait:
            run["wait"], first = wait[0], wait[0] + 1
        elif _ran_sweep(turn) or any(_wrote(e) for e in turn):
            run["start"] = first
            continue
        run["start"] = next((j for j in range(first, end) if _ran_sweep(entries[j:j + 1])), None)
    return runs


def _seconds(ts):
    try:
        return calendar.timegm(time.strptime(str(ts)[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0


def current_closing(entries):
    """いまの締めが始まった行の位置 (締めの起動が無ければ None)。 続けて起動した回 (CLOSING_GAP_H 時間の内) は 1 つの締めと数える。"""
    at = [r["marks"][0] for r in wrap_runs(entries)]
    if not at:
        return None
    first = at[-1]
    for i in reversed(at[:-1]):
        if _seconds(entries[first].get("timestamp")) - _seconds(entries[i].get("timestamp")) > CLOSING_GAP_H * 3600:
            break
        first = i
    return first


def own_closing(path):
    """窓自身の締めの進み = {"begun": いまの締めの起動の時刻か "", "left": まだ回していない段 [(道具, 段の名)],
    "unchecked": 処分の照合が通っていない候補の数, "handed": 残りを別の窓に渡す依頼書を作ったか}。
    実測: 閉じる前の一覧がこれを見ずに「閉じてよい」 と出し、 回していない段を本人に言わないまま閉じる口を出した。"""
    entries = load(path)
    at = current_closing(entries)
    if at is None:
        return {"begun": "", "left": list(CLOSING_STAGES), "unchecked": 0, "handed": False}
    span, me = entries[at:], Path(path).name[:8]
    return {"begun": str(entries[at].get("timestamp") or ""), "left": stages_left(span),
            "unchecked": 0 if _passed_checks(span) else len(scan(entries)[0]),
            "handed": any(m.group(1) == me for e in span for c in _bash(e) for m in HAND_OVER.finditer(c))}


def left_line(session, paths, owner_verbatim=False):
    """照合 (--check) の結果の後に足す 1 行 = この締めでまだ回していない段。 打った窓が自分の締めを照らすときだけ (渡された締めと、
    段を指揮所に渡す対話係 〔--owner-verbatim〕 の照合では出さない)。 実測: 照合が通った締めには Stop hook が何も言わないので、
    閉じる前の一覧を通らない `/wrap` では、 ほかの段を飛ばしたことがどこにも出なかった。 差し戻しではない = 同じ turn の中で見える。"""
    me = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if owner_verbatim or not me or not session or not me.startswith(session[:36]):
        return ""
    own = next((p for p in paths if Path(p).stem == me), None)
    if own is None:
        return ""
    st = own_closing(own)
    left = [w for t, w in st["left"] if t != CLOSING_STAGES[0][0]]
    if not st["begun"] or st["handed"] or not left:
        return ""
    return ("この締めでまだ回していない段: " + "・".join(left) + "。 `python3 %s %s --sweep` が 1 回で並べて回す"
            " (回さない段が残るなら、 その段の名を返事に書く)" % (HERE / "session-reply-knowledge-report.py", me[:8]))


def _is_prompt(entry):
    """turn を始める行 (本人の発言・別 session の message・app の知らせ)。 hook の差し戻しと tool の結果は数えない。"""
    origin = entry.get("origin")
    return entry.get("type") == "user" and (_turn_head(entry) is not None or (
        isinstance(origin, dict) and origin.get("kind") not in (None, "human")))


def _closing_after_wait(entries, ask_at, wait_model):
    """待ちの後に締めが始まっていて、 照合が通っていなければ True。 始まった印 = 締めの道具を回した turn か、 「締めてよい」 の一言
    (model が替わっていれば本人・別 session の短い合図、 替わっていなければ本人の「このまま締めて」 だけ)。 どちらも無い turn
    (待ちの間の別の話) は見ない = 待ちは残り、 締めが始まった turn で求める。 差し戻しは turn に一度だけ、 一言だけを印にした差し戻しは待ちに一度だけ。"""
    after = entries[ask_at + 1:]
    if _passed_checks(after):
        return False
    prompts = [i for i, e in enumerate(after) if _is_prompt(e)]
    turn = after[prompts[-1]:] if prompts else after
    if _blocked(turn):
        return False
    if _ran_sweep(turn):
        return True
    if prompts and _blocked(after[prompts[0]:]):   # 待ちと同じ turn の中の差し戻しは、 締めの差し戻しに数えない
        return False
    for n, i in enumerate(prompts):
        models = [m for m in map(_entry_model, after[i:prompts[n + 1] if n + 1 < len(prompts) else None]) if m]
        if not models:
            continue
        switched, head, origin = models[-1] != wait_model, _turn_head(after[i]), after[i].get("origin") or {}
        if head is None and switched and origin.get("kind") == "peer":   # 起こした窓が切り替えて「wrap を続けて」 と送った形
            head = str(origin.get("body") or re.sub(r"<[^>]*>", " ", _text(after[i])))
        if head and (GO_SWITCHED if switched else GO_SAME).search(head):
            return True
    return False


def stop_check(entries):
    """締めの turn で処分の照合が通っていなければ、 差し戻しの理由を返す (それ以外は None)。 締めを worker に渡した依頼を
    受け取った turn (scripts/wrap-delegate-spec.py の骨で渡した依頼) も締めの turn = 対象の session の id の --check が要る。
    締めの前に model の切り替えを頼んで止まった turn は差し戻さず、 切り替わった後に締めが始まった turn で求める (_switch_wait)。"""
    heads = [i for i, e in enumerate(entries) if _turn_head(e) is not None]
    if not heads:
        return None
    span = entries[heads[-1]:]
    targets = _delegated_targets(span)
    marks = _wrap_marks(entries)
    wait = _switch_wait(entries, marks)
    wrap_turn = bool(marks) and marks[-1] >= heads[-1] and not wait
    closing = bool(wait) and _closing_after_wait(entries, *wait)
    if not (wrap_turn or closing or targets):
        return None
    blocked = _blocked(span)  # 自分の差し戻しは同じ turn に一度だけ (stop_hook_active だけでは見ない = 他の hook の差し戻しの後も判定する)
    passed = _passed_checks(span)
    missing = [t for t in targets if not any(t in c for c in passed)]
    if missing and not blocked:
        return ("締めを渡した依頼 (対象 = session " + "・".join(missing) + ") を受け取った turn で、 " + BLOCK_MARK + "。 "
                "依頼元も自分の窓で `python3 %s %s --delegated --check <worker の処分の file>` を通す (Stop hook はこの session の"
                " 会話記録の中の --check しか見ない = worker の窓で通しても数えない)。 処分の file の path は worker の提出にある。\n"
                "正本 = claude-config/conventions/closing-sweep.md#delegated-reply-knowledge-check"
                % (HERE / "session-reply-knowledge-report.py", missing[0]))
    if not closing and (blocked or passed or not wrap_turn):
        return None
    at = current_closing(entries)
    left = [w for t, w in stages_left(entries[at:] if at is not None else span) if t != CLOSING_STAGES[0][0]]
    me = next((str(e["sessionId"])[:8] for e in reversed(entries) if e.get("sessionId")), "<session id の先頭 8 字>")
    tool = HERE / "session-reply-knowledge-report.py"
    more = ("この締めでまだ回していない段も在る = " + "・".join(left) + "。 `python3 %s %s --sweep` が全部を 1 回で並べて回す"
            " (Bash の run_in_background で。 前の締めの後に増えた分だけを並べる)。 出たものを 1 件ずつ決め、 回さない段が残るなら、"
            " その段の名を返事に書く。\n" % (tool, me)) if left else ""
    return (("model の切り替えを待っていた締めが始まった turn で、 " if closing else "締め (/wrap) の turn で、 ") + BLOCK_MARK + "。 "
            "`python3 %s %s` で候補 (文脈圧縮の要約が「未決」 と書いた項目・本人の問いとその返事・"
            "圧縮より前の返事) を出し、 1 件ずつ読んで記録し、 処分 (記録済み / 足した / 不要) を file に書いて `--check <file>` を通す。\n"
            "%s"
            "報告に「足したものは無い」「すべて記録済み」 と書いていたら、 照合の後の件数で言い直す (全文は出し直さず、 書き足す)。\n"
            "%s\n"
            "正本 = claude-config/conventions/closing-sweep.md#reply-knowledge" % (
                tool, me, more,
                "この turn が締めより先に頼まれた別の仕事なら、 照合は締めるときに回す (このまま turn を終えてよい)。" if closing else
                "締めに入る前に model の切り替えを頼んで止まる turn なら、 照合は切り替わった後の締めで回す "
                "(このまま turn を終えてよい = 同 doc #model-switch-wait)。"))


def _with_last_message(entries, text):
    """Stop の入力の最後の返事が会話記録にまだ書かれていなければ足す (待ちの文は最後の返事に出る)。"""
    if not isinstance(text, str) or not text.strip() or any(
            text.strip() in _text(e) for e in entries[-40:] if e.get("type") == "assistant"):
        return entries
    model = next((m for m in map(_entry_model, reversed(entries)) if m), "")
    return entries + [{"type": "assistant", "message": {"model": model, "content": [{"type": "text", "text": text}]}}]


def hook_stop_main():
    """Stop hook の入口 (hooks/ の薄い file から呼ぶ)。 1 turn に 1 回だけ差し戻す。 fail-open。"""
    try:   # 封じた作業場 (盲検の判定の窓) では黙る = conventions/hook-authoring.md#sealed-sandbox-quiet
        import sealed_sandbox
        if sealed_sandbox.quiet():
            return 0
    except ImportError:
        pass
    try:
        data = json.load(sys.stdin)
        path = data.get("transcript_path") or ""
        if not path or not os.path.isfile(path):
            return 0
        entries = tail_entries(path)
        reason = stop_check(_with_last_message(entries, data.get("last_assistant_message"))) if entries else None
    except Exception:
        return 0
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


def read_dispositions(path):
    disp = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = re.split(r"(?:^|\s)#", line, maxsplit=1)[0].strip()  # 語の頭の # だけが注記 (path#anchor の # は根拠の一部)
        if not line:
            continue
        parts = line.split(None, 2)
        disp[parts[0]] = (STATUS.get(parts[1]) if len(parts) > 1 else None, parts[2].strip() if len(parts) > 2 else "")
    return disp


def _git_bytes(args, cwd):
    try:
        r = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def _git_out(args, cwd):
    """git の出力の文字列。 UTF-8 でない byte は置き換える = 落ちない (実測: 暗号化された file の git blame の行が暗号文の
    byte のまま出て、 text=True の strict な解読で --check ごと落ちた)。"""
    out = _git_bytes(args, cwd)
    return None if out is None else out.decode("utf-8", errors="replace")


def _strict_utf8(data):
    """UTF-8 として読めれば文字列、 読めなければ None (暗号化が解けていない版・UTF-8 でない file)。"""
    try:
        return None if data is None else data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def has_filter(f):
    """f に clean / smudge の filter (git-crypt の暗号化など) が掛かるか。 掛かると git blame は repo の中の形 (暗号文) の
    行を数える = 行の番号も時刻も作業 tree の行と合わない (実測: 平文と暗号文で行の数が違った)。"""
    out = _git_out(["check-attr", "filter", "--", f.name], f.parent)
    value = out.strip().rsplit(": ", 1)[-1] if out else ""
    return value not in ("", "unspecified", "unset")


def _repo_rel(f):
    """(repo の top, top からの path を / で区切ったもの)。 git の外 = (None, None)。"""
    top = _git_out(["rev-parse", "--show-toplevel"], f.parent)
    if not top:
        return None, None
    top = top.strip()
    return top, Path(os.path.relpath(str(f), top)).as_posix()


def version_text(f, rev):
    """rev の時点の f を作業 tree と同じ形 (filter を通した形 = 暗号化なら復号した形) で読む = lib/git_blob.py の read_blob。
    (その版に f があるか, 文字列)。 文字列 = UTF-8 で読めなければ None (暗号化が解けていない版)。 git の外 = (False, None)。"""
    top, rel = _repo_rel(f)
    if not top:
        return False, None
    try:
        rc, data = read_blob("%s:%s" % (rev, rel), cwd=top, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False, None
    return (True, _strict_utf8(data)) if rc == 0 else (False, None)


def last_commit_time(path):
    """path を最後に変えた commit の時刻 (epoch)。 git の外・未 commit = None。"""
    p = Path(path).resolve()
    out = _git_out(["log", "-1", "--format=%ct", "--", p.name], p.parent)
    return int(out.strip()) if out and out.strip().isdigit() else None


def line_changed_time(f, n):
    """f の n 行目を最後に変えた時刻 (epoch)。 未 commit の変更 = 今。 git の外 = None。 filter の掛かった file には使わない
    (git blame が暗号文の行を数える = moved_since が filtered_line_moved に分ける)。"""
    f = Path(f).resolve()
    out = _git_out(["blame", "-L", "%d,%d" % (n, n), "--porcelain", "--", f.name], f.parent)
    if not out:
        return None
    if re.match(r"^0{40}\b", out):
        return int(time.time())
    m = re.search(r"^committer-time (\d+)$", out, re.M)
    return int(m.group(1)) if m else None


def resolve_evidence(ev, base):
    """根拠を確かめて (ok, 見せる文) を返す。 形 = path:行 / path:行@commit (行を commit に固定 = 後の書き換えでずれない) /
    path#anchor (`id="anchor"` のある行) / <git repo の dir>@<commit>。"""
    m = re.match(r"^(.+):(\d+)@([0-9a-fA-F]{7,40})$", ev)
    if m:
        f = (base / os.path.expanduser(m.group(1))).resolve()
        if not f.is_file():
            return False, "file が無い: %s" % m.group(1)
        top, rel = _repo_rel(f)
        if not top:
            return False, "git の repo の外の file には commit を固定できない: %s" % m.group(1)
        found, text = version_text(f, m.group(3))
        if not found:
            return False, "その commit にその file が無い: %s" % ev
        if text is None:
            return False, "その commit の版を読めない (暗号化が解けていないなど): %s" % ev
        lines = text.splitlines()
        n = int(m.group(2))
        if not 1 <= n <= len(lines):
            return False, "行が範囲外: %s (%d 行)" % (ev, len(lines))
        return True, "行: " + _one_line(lines[n - 1], 150)
    m = re.match(r"^(.+)#([A-Za-z0-9_.:-]+)$", ev)
    if m:
        f = (base / os.path.expanduser(m.group(1))).resolve()
        if not f.is_file():
            return False, "file が無い: %s" % m.group(1)
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if re.search(r"""\bid=["']%s["']""" % re.escape(m.group(2)), line):
                return True, "行: " + _one_line(line, 150)
        return False, "anchor が無い: %s" % ev
    m = re.match(r"^(.+)@([0-9a-fA-F]{7,40})$", ev)
    if m:
        repo = (base / os.path.expanduser(m.group(1))).resolve()
        if not repo.is_dir():   # 相対の repo 名は --base (既定 = 今の dir) から探す = 別の dir から回すと全部ここに落ちる (実測)
            return False, "repo の dir が無い: %s (%s から探した。 作業ルートから回すか --base を渡す)" % (ev, base.resolve())
        subject = _git_out(["log", "-1", "--format=%s", m.group(2)], repo)
        if subject is None:
            return False, "commit が無い: %s" % ev
        return True, "commit: " + _one_line(subject, 150)
    m = re.match(r"^(.+):(\d+)$", ev)
    if m:
        f = (base / os.path.expanduser(m.group(1))).resolve()
        if not f.is_file():
            return False, "file が無い: %s" % m.group(1)
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        n = int(m.group(2))
        if not 1 <= n <= len(lines):
            return False, "行が範囲外: %s (%d 行)" % (ev, len(lines))
        return True, "行: " + _one_line(lines[n - 1], 150)
    return False, "根拠の形が違う (path:行 か <repo>@<commit>): %s" % ev


def moved_since(ev, base, since):
    """素の path:行 の根拠の行が、 処分の file の最後の commit (since) より後に変わったか → 知らせの文 ('' = 変わっていない・
    判定できない)。 実測: 後から別の worker が同じ file を書いて行がずれ、 根拠が無関係な文を指したまま照合が通った。"""
    m = re.match(r"^(.+):(\d+)$", ev or "")
    if not m or since is None:
        return ""
    f, n = (base / os.path.expanduser(m.group(1))).resolve(), int(m.group(2))
    if f.is_file() and has_filter(f):
        return filtered_line_moved(f, n, since)
    when = line_changed_time(f, n)
    if when is None or when <= since:
        return ""
    return MOVED % time.strftime("%m-%d %H:%M", time.localtime(when))


MOVED = "根拠の行が処分の file の commit より後に変わった (%s) = 同じ話を指しているか読み直す。 固定するなら path:行@commit"


def filtered_line_moved(f, n, since):
    """filter (暗号化など) の掛かった file の n 行目が since の後に変わったか → 知らせの文 ('' = 変わっていない)。 git blame は
    暗号文の行を数えるので使わず、 since の時点の版を filter を通して読み (git cat-file --filters = 暗号化なら復号)、
    同じ行の文を今の file と比べる。 その版を読めない (暗号化が解けていない) なら「動いたか分からない」。"""
    top, rel = _repo_rel(f)
    if not top:
        return ""
    rev = (_git_out(["rev-list", "-1", "--until=%d" % since, "HEAD", "--", rel], top) or "").strip()
    found, then = version_text(f, rev) if rev else (False, None)
    if not found:
        return MOVED % "処分の file の commit の時に根拠の file が無かった"
    now = _strict_utf8(f.read_bytes())
    if then is None or now is None:
        return ("根拠の行が処分の後に動いたか分からない (暗号化などの filter のある file の、 処分の時の版か今の file を読めない) "
                "= 同じ話を指しているか読み直す")
    then, now = then.splitlines(), now.splitlines()
    if n <= len(then) and n <= len(now) and then[n - 1] == now[n - 1]:
        return ""
    return MOVED % "暗号化などの filter のある file = 処分の時の版の同じ行と文が違う"


def evidence_base(ev, base):
    """根拠 1 つを探す dir。 `<repo>/<file>`・`<repo>@<commit>` の頭の dir が今の dir に無く、 今の dir が git の repo の中で、 その
    repo の隣に在れば、 repo の親の dir。 頭の dir が今の dir に在る・dir を持たない名 (`CLAUDE.md`)・絶対 path は、 今の dir のまま
    = 同じ名の別の file を根拠と読まない。 実測: 作業ルートからの path で書いた処分を repo の中から照らし、 全部「file が無い」 に落ちた。"""
    m = re.match(r"([^/~@#:\s][^/@#:\s]*)(?=[/@])", ev or "")
    if not m or m.group(1) in (".", "..") or (base / m.group(1)).exists():
        return base
    top = (_git_out(["rev-parse", "--show-toplevel"], base) or "").strip()
    return Path(top).parent if top and (Path(top).parent / m.group(1)).is_dir() else base


def check(cands, disp, base, since=None, owner_verbatim=False, beside=False):
    """rows = [(候補, 処分, 通ったか, 見せる文, 読み直す印)]。 印 = True (「記録済み」 の根拠の行そのものが未決の書き方) か、
    根拠の行が後で変わった知らせの文 (since = 処分の file の最後の commit の時刻。 None = 見ない)。
    owner_verbatim = 本人の発言の候補 (Q・R・P) の「記録済み」「足した」 は、 根拠の file (commit なら差分) に発言が逐語で
    在ることも求める (空白は無視。 研究の対話係の締め = 発言を要約で残さない)。
    beside = 根拠ごとに evidence_base で探す dir を決める (--base を渡さなかったとき)。"""
    rows, bad, start = [], 0, base
    for c in cands:
        status, ev = disp.get(c["id"], (None, ""))
        base = evidence_base(ev, start) if beside and status in ("recorded", "added") else start
        if status is None:
            ok, shown = False, "処分が無い"
        elif status == "skip":
            ok, shown = len(ev) >= 4, ("理由: " + ev) if len(ev) >= 4 else "記録しない理由が無い"
        else:
            ok, shown = resolve_evidence(ev, base) if ev else (False, "根拠が無い")
            if ok and owner_verbatim and c["kind"] != "S":
                missing = owner_words_missing(c["head"], ev, base)
                if missing:
                    ok, shown = False, "研究者の発言が根拠に逐語で無い: 「%s」 (根拠 = %s)" % (_one_line(missing[0], 60), ev)
        warn = bool(ok and status == "recorded" and shown.startswith("行: ") and PENDING_EVIDENCE.search(shown))
        if ok and not warn and status in ("recorded", "added"):
            warn = moved_since(ev, base, since) or False
        bad += not ok
        rows.append((c, status, ok, shown, warn))
    unknown = sorted(set(disp) - {c["id"] for c in cands})
    return rows, bad, unknown


def report(session, pdirs, args):
    owner_verbatim = getattr(args, "owner_verbatim", False)
    delegated = args.delegated or owner_verbatim  # 対話係の締め = 問いでない発言も候補に並べる
    paths, cands, n_comp = [], [], 0
    if getattr(args, "codex", None):
        try:
            paths = codex_paths(args.codex, [Path(d) for d in args.codex_dir] if args.codex_dir else None)
            if not paths:
                print("Codex の記録が見つからない: %s (見た dir: %s)" % (args.codex, ", ".join(map(str, args.codex_dir or codex_dirs()))))
                return 2
            cands, n_comp = scan(codex_load(paths), delegated=delegated)
        except ValueError as e:
            print("Codex の記録を読めない: %s" % e)
            return 2
    else:
        for p in ssr.find_main_transcripts(pdirs, session):
            if os.path.realpath(p) not in [os.path.realpath(x) for x in paths]:
                paths.append(p)
        if not paths:
            print("記録が見つからない: session=%s (見た dir: %s)" % (session, ", ".join(map(str, pdirs))))
            return 2
        for p in paths:
            c, n = scan(load(p), delegated=delegated)
            cands += c
            n_comp += n
    if args.show:
        hit = [c for c in cands if c["id"] == args.show]
        if not hit:
            print("候補が無い: %s" % args.show)
            return 2
        c = hit[0]
        print("%s %s %s\n問い・見出し: %s\n\n%s" % (c["id"], "⏪" if c["pre"] else "", c["ts"][:19], c["head"], c["text"]))
        return 0
    if args.json:
        print(json.dumps({"compactions": n_comp, "candidates": cands}, ensure_ascii=False, indent=1))
        return 0
    if args.check and getattr(args, "summary", False):
        # the result lines only: run in another window (a reviewer's), the full listing put the person's words there (measured)
        rows, bad, unknown = check(cands, read_dispositions(args.check), Path(args.base or ".").expanduser(),
                                   since=last_commit_time(args.check), owner_verbatim=owner_verbatim, beside=not args.base)
        marks = ["❌" if not ok else ("⚠️" if warn else "✅") for _c, _s, ok, _sh, warn in rows]
        print("処分の照合: 候補 %d 件、 欠け・根拠の無いもの %d 件、 根拠の行が未決の書き方か後で変わった %d 件 (⚠️ = 読み直す)"
              % (len(cands), bad, marks.count("⚠️")))
        print("✅ %d / ⚠️ %d / ❌ %d、 処分の file にあって候補に無い id %d 件" % (marks.count("✅"), marks.count("⚠️"),
                                                                     marks.count("❌"), len(unknown)))
        rc = 1 if bad else 0
        more = left_line(session, paths, owner_verbatim)
        if more:
            print(more)
        print("終了値 = %d (--summary = 候補の文と根拠の行は出さない。 中身は --summary を外して読む)" % rc)
        return rc
    print("記録: " + ", ".join(map(str, paths)))
    print("文脈圧縮: %d 回。 ⏪ = 圧縮より前 (今の context に無い、 全文 = --show <id>)" % n_comp)
    if args.check:
        rows, bad, unknown = check(cands, read_dispositions(args.check), Path(args.base or ".").expanduser(),
                                   since=last_commit_time(args.check), owner_verbatim=owner_verbatim, beside=not args.base)
        n_warn = sum(1 for r in rows if r[4])
        print("処分の照合: 候補 %d 件、 欠け・根拠の無いもの %d 件、 根拠の行が未決の書き方か後で変わった %d 件 (⚠️ = 読み直す)"
              % (len(cands), bad, n_warn))
        for c, status, ok, shown, warn in rows:
            mark = "❌" if not ok else ("⚠️" if warn else "✅")
            note = (" ← " + warn) if isinstance(warn, str) else (" ← 根拠の行も未決の書き方 = 記録したことになるか読み直す" if warn else "")
            print("%s %-4s %s %s\n      %s" % (mark, c["id"], status or "-", _one_line(c["text"] if c["kind"] == "S" else c["head"], 90),
                                         _one_line(shown, 180) + note))
        for u in unknown:
            print("⚠️ 処分の file にある id が候補に無い: %s" % u)
        more = left_line(session, paths, owner_verbatim)
        if more:
            print(more)
        return 1 if bad else 0
    kinds = [("S", "圧縮の要約が「未決」 と書いた項目 (締めの入力。 要約の文で済ませず、 1 件ずつ今の記録と照らす)"),
             ("Q", "本人の問いと、 その turn の返事"),
             ("R", "圧縮より前の、 問いでない依頼への返事")]
    if delegated:
        kinds.append(("P", "最後の圧縮の後の、 問いでない依頼への返事 (--delegated = 締めを渡された worker の context に無い)"))
    for kind, title in kinds:
        cs = [c for c in cands if c["kind"] == kind]
        print("%s. %s: %d 件" % (kind, title, len(cs)))
        for c in cs:
            if kind == "S":
                print("  %-4s %s  %s" % (c["id"], c["ts"][:16], _one_line(c["text"], 170)))
            else:
                print("  %-4s %s %s  %s\n        返事%s: %s" % (c["id"], "⏪" if c["pre"] else "  ", c["ts"][:16], _one_line(c["head"], 120),
                                                            " (%d 本、 一番長いもの)" % c["replies"] if c["replies"] > 1 else "", c["lead"]))
    print("→ 1 件ずつ処分を file に書き (記録済み / 足した / 記録しない)、 --check <file> で照合する。 「足したものは無い」 と報告するのは照合が通った後")
    return 1 if (args.strict and cands) else 0


# ---- 締めの段をまとめて回す口 (--sweep)。 なぜ = conventions/closing-sweep.md#sweep-in-one-run
SWEEP_ARGS = {"session-reply-knowledge-report": ["--json"], "session-claims-report": ["--json"], "session-open-questions-report": ["--json"],
              "session-scripts-report": ["--json"], "session-fetched-docs-report": ["--json"], "subagent-reports": ["--json"],
              "headless-worker-reports": ["--max-chars", "0"]}
SWEEP_REST = ("この口が回さない段 = 本人の発言を頭から読む・掲示板の口と問いの台帳・置き場を決めて書く・一時置き場 (find-unsaved-files.py)・"
              "壊れた link (fix-md-links.py)・背景の作業の数え (lib/session_background_tasks.py self)")


def sweep_items(tool, out):
    """1 つの段の道具の出力から、 決めるものだけを [(時刻, 1 行)] で返す。 読めない出力は ValueError。"""
    if tool == "headless-worker-reports":   # JSON を持たない = 件数の行と起動の見出しだけ
        m = re.search(r"起動候補: (\d+) 件", out)
        if not m:
            raise ValueError("件数の行が無い")
        return [(n.group(1), ln.strip("= ")) for ln in out.splitlines() for n in [re.match(r"== 起動 \d+: (\S*)", ln)] if n]
    d = json.loads(out)
    if tool == "session-reply-knowledge-report":
        return [(c["ts"], "%s%s %s" % (c["id"], " ⏪" if c["pre"] else "", c["text"] if c["kind"] == "S" else c["head"])) for c in d["candidates"]]
    if tool == "session-claims-report":
        return [(r["ts"], "%s [%s] %s" % (r["kind"], os.path.basename(r["where"]) or r["where"], r["line"])) for r in d]
    if tool == "session-open-questions-report":
        return [(r["ts"], "%s: %s" % (r["why"], r["ask"])) for r in d]
    if tool == "subagent-reports":
        return [(r.get("timestamp") or "", "%s %s (報告 %d 本、 書いた file %d)" % (r.get("agentType") or "agent", r.get("description") or "",
                                                                      len(r.get("reports") or []), len(r.get("files_written") or []))) for r in d]
    out = [(r["time"], "%s %s — %s" % (r["mark"], r["what"], r["note"])) for r in d["rows"] if r["mark"] not in ("✅", "·")]
    for r in d["rows"]:   # 数値を出したのに、 その数値がどの記録にも無い run
        lost = [n for n in r.get("numbers") or [] if n not in (r.get("recorded") or [])]
        if lost:
            out.append((r["time"], "🔢 %s → 記録に無い数: %s" % (r["what"], ", ".join(lost[:5]))))
    return sorted(out, key=lambda x: x[0])


def last_runs(entries):
    """いまの締めより前に、 段の道具を最後に回した時刻 {道具: 時刻}。 前の締めで見た分を頭から外すため。"""
    at = current_closing(entries)
    out = {}
    for e in entries[:at] if at is not None else []:
        for t in set().union(*[sweep_tools(c) for c in _bash(e)], set()):
            out[t] = str(e.get("timestamp") or "")
    return out


def sweep(session, pdirs, args):
    """締めの段の道具を全部、 並べて回し、 段ごとに決めるものを短く並べる (全文は --out の dir)。"""
    paths = ssr.find_main_transcripts(pdirs, session)
    if not paths:
        print("記録が見つからない: session=%s (見た dir: %s)" % (session, ", ".join(map(str, pdirs))))
        return 2
    path = max(paths, key=lambda p: os.path.getmtime(p))
    me = path.name[:8]
    before = {} if args.from_start else last_runs(load(path))
    out_dir = Path(args.out or os.path.join(tempfile.gettempdir(), "closing-sweep-" + me)).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    def run(tool):
        t0 = time.time()
        cmd = [sys.executable, str(HERE / (tool + ".py")), path.stem] + SWEEP_ARGS[tool]
        if args.projects_dir:
            cmd += ["--projects-dir", args.projects_dir]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=args.stage_minutes * 60)
            rc, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            rc, out, err = 124, "", "%g 分で切った" % args.stage_minutes
        (out_dir / (tool + ".txt")).write_text(out + ("\n[stderr]\n" + err if err.strip() else ""), encoding="utf-8")
        try:
            items, why = sweep_items(tool, out), ""
        except (ValueError, KeyError, TypeError) as e:
            items, why = None, (err.strip().splitlines() or [str(e)])[-1]
        return tool, rc, items, why, time.time() - t0

    t0, bad = time.time(), 0
    with concurrent.futures.ThreadPoolExecutor(max(1, args.jobs)) as ex:
        rows = list(ex.map(run, [t for t, _w in CLOSING_STAGES]))
    print("🧹 締めの段をまとめて回した: session %s、 %.0f 秒。 全文 = %s/<道具の名>.txt" % (me, time.time() - t0, out_dir))
    for (tool, rc, items, why, sec), (_t, words) in zip(rows, CLOSING_STAGES):
        if items is None:
            bad += 1
            print("\n⚠️ %s: 読めなかった (終了値 %s、 %s) = 0 件ではない。 %s.py を手で回す" % (words, rc, _one_line(why, 120), tool))
            continue
        since = before.get(tool, "")
        new = [x for x in items if not since or not x[0] or x[0][:19] > since[:19]]
        print("\n■ %s: %d 件%s (%.0f 秒)" % (words, len(new), "、 ほかに前の締めで出ていた %d 件" % (len(items) - len(new))
                                          if len(items) > len(new) else "", sec))
        for ts, text in new[:args.limit]:
            print("  %s %s" % (ts[5:16], _one_line(text, 170)))
        if len(new) > args.limit:
            print("  … ほか %d 件 (全文の file)" % (len(new) - args.limit))
    print("\n→ 1 件ずつ決める (closing-sweep.md の 0.3 と 1 の表)。 返事にしか無い知見は処分を file に書いて --check を通す。\n" + SWEEP_REST)
    return 1 if bad else 0


def selftest():
    ok = True

    def expect(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print("FAIL", name, got, want)
        else:
            print("ok", name)

    summ = "\n".join([
        "Summary:", "1. **Primary Request and Intent**", "   - 決定は本人の指示で保留。",
        "5. **Problem Solving**", "   - 例の図は直した。", "   - **残る未記録**",
        "     - 出所は未確認で、 TODO に書いてある。", "     - ノート §4 の補題は直していない。", "     - 結びの文は直した。",
        "6. **All user messages**", "   - まだ直していないの？",
        "7. **Pending Tasks**", "   - 新しい明示の依頼は無い。", "   - 本人に出所を確かめる。",
        "If you need specific details from before compaction, read the transcript."])
    got = [b for _p, b in summary_items(summ)]
    expect("要約: 保留の行", "決定は本人の指示で保留。" in got, True)
    expect("要約: 見出しの下は全部", [g for g in got if g.startswith(("出所", "ノート", "結び"))],
           ["出所は未確認で、 TODO に書いてある。", "ノート §4 の補題は直していない。", "結びの文は直した。"])
    expect("要約: 本人の発言の節は見ない", any("まだ直していないの" in g for g in got), False)
    expect("要約: 「無い」 の行は外す", any("依頼は無い" in g for g in got), False)
    expect("要約: Pending の下", "本人に出所を確かめる。" in got, True)
    expect("要約: 済んだ行は拾わない", "例の図は直した。" in got, False)
    expect("英語の要約", [b for _p, b in summary_items("7. Pending Tasks:\n   - Verify the sign.\n8. Current Work:\n   - Done the plot.")],
           ["Verify the sign."])

    def human(text, ts="t"):
        return {"type": "user", "origin": {"kind": "human"}, "timestamp": ts, "message": {"content": text}}

    def said(text):
        return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}

    tool = {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}}
    peer = {"type": "user", "isMeta": True, "message": {"content": "Another Claude session sent a message:"}}
    boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": "b"}
    summary = {"type": "user", "isCompactSummary": True, "message": {"content": summ}}
    entries = [human("進めて", "1"), said("計算した。 符号は正。"),
               human("もっと簡潔にできぬか？", "1b"), human("簡潔、平明に", "1c"), said("削った"),
               human("その符号は自明では？", "2"), said("短い"), tool, said("自明な理由: 両辺が同じ対称性の下で同じように変わる。"),
               boundary, summary,
               human("<command-message>wrap</command-message>\n<command-name>/wrap</command-name>", "3"), said("締めた"),
               human("次も進めて", "4"), said("進めた"),
               peer, said("受け取った"),
               human("これなんで but なの？", "5"), said("逆接でないから。")]
    cands, n = scan(entries)
    expect("圧縮の回数", n, 1)
    expect("候補の種類", [(c["id"][0], c["pre"]) for c in cands if c["kind"] != "S"], [("R", True), ("Q", True), ("Q", True), ("Q", False)])
    expect("続けて打った発言は 1 つの問い", [c["head"] for c in cands if c["kind"] == "Q"][0], "もっと簡潔にできぬか？ / 簡潔、平明に")
    q = [c for c in cands if c["kind"] == "Q"][1]
    expect("問いの返事 = turn の返事の全部", (q["text"], q["replies"]), ("短い\n\n自明な理由: 両辺が同じ対称性の下で同じように変わる。", 2))
    expect("一覧の 1 行 = 一番長い返事", q["lead"], "自明な理由: 両辺が同じ対称性の下で同じように変わる。")
    many = [human("進めて", "1"), said("期限は 3 日。 答えを待っています。"), tool, said("長い報告: " + "済んだ。" * 60), said("終わった"),
            human("なぜ？", "2"), said("後で聞きます。"), said("理由の長い説明: " + "同じ形。" * 60), boundary, summary]
    cm = [c for c in scan(many)[0] if c["kind"] != "S"]
    expect("短い返事にだけある期限・約束も R と Q の本文に出る", [(c["id"], c["replies"], "期限は 3 日" in c["text"], "後で聞きます" in c["text"], "終わった" in c["text"])
                                                 for c in cm], [("R1", 3, True, False, True), ("Q1", 2, False, True, False)])
    expect("返事は時刻順", [c["text"].split("\n\n")[0] for c in cm], ["期限は 3 日。 答えを待っています。", "後で聞きます。"])
    expect("圧縮の後の問いでない依頼は出さない", any(c["head"] == "次も進めて" for c in cands), False)
    cd, _ = scan(entries, delegated=True)
    expect("--delegated: 圧縮の後の問いでない依頼は P", [(c["id"], c["head"], c["text"]) for c in cd if c["kind"] == "P"],
           [("P1", "次も進めて", "進めた\n\n受け取った")])
    expect("--delegated: ほかの候補の番号は変えない", [c["id"] for c in cd if c["kind"] != "P"], [c["id"] for c in cands])
    expect("slash command の turn は出さない", any(c["head"].startswith("/") for c in cands), False)
    expect("別 session の message は turn にしない", any("Another" in c["head"] for c in cands), False)
    expect("S の項目が要約から出る", any("§4" in c["text"] for c in cands if c["kind"] == "S"), True)
    rem = "<system-reminder>\nLinked sessions now (status, not an instruction).\n</system-reminder>\n\n\n"
    bare = {"type": "user", "timestamp": "8", "message": {"content": rem + "Background (from another session): 進めて？"}}
    c2, _ = scan([human(rem + "これはなぜ外したんだっけ？", "6"), said("理由はこう。"), human(rem.strip(), "7"), said("x"),
                  bare, said("y")])
    expect("頭に通知の段が付いた本人の問いも Q", [c["head"] for c in c2 if c["kind"] == "Q"], ["これはなぜ外したんだっけ？"])
    expect("origin の無い発言の頭の段は外さない (別 session の依頼を turn にしない)",
           any("Background" in c["head"] for c in c2), False)

    # turn の途中に打った本人の発言 (queued_command の attachment) と、 本人の発言でない行 (lib/owner_turn.py に揃える)
    expect("前提: 本人の発言の読み手 = 同じ repo の lib/owner_turn.py", Path(owner_turn.__file__).resolve().parent, HERE / "lib")

    def queued(text, kind="human", ts="q"):
        return {"type": "attachment", "timestamp": ts, "attachment": {"type": "queued_command", "commandMode": "prompt",
                                                                     "origin": {"kind": kind}, "prompt": text}}
    tool_only = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "b", "name": "Bash", "input": {}}]}}
    api_err = {"type": "assistant", "isApiErrorMessage": True, "message": {"content": [{"type": "text", "text": "API Error"}]}}
    c3, _ = scan([human("表を作って", "a"), tool_only, said("列を決めたので書きます。"),
                  queued([{"type": "text", "text": rem + "この列の符号はなぜ正？"}], ts="b"), tool_only,
                  queued("係数 2 は何から来るの？", ts="c"), tool_only,
                  said("符号は両辺の対称性から正、 係数 2 は往復の 2 本の経路から来る。"), said("作った。"),
                  queued("別の窓の報告: 何か要る？", kind="peer", ts="d"), said("受け取った"),
                  queued("<task-notification>done</task-notification>", ts="e"), said("見た")])
    expect("途中に打った問い (list の形・頭の通知の段・文字列の形) は Q、 返事の前に続けて打った 2 つは 1 つの問い",
           [(c["id"], c["head"], c["ts"]) for c in c3],
           [("Q1", "この列の符号はなぜ正？ / 係数 2 は何から来るの？", "c")])
    expect("途中の問いの返事 = その発言の後の返事の全部 (前の発言への返事は入れない)", c3[0]["text"].split("\n\n"),
           ["符号は両辺の対称性から正、 係数 2 は往復の 2 本の経路から来る。", "作った。", "受け取った", "見た"])
    cd3, _ = scan([human("進めて", "a"), said("進めた"), queued("ついでに表も直して", ts="b"), said("表も直した")], delegated=True)
    expect("--delegated: 途中に打った問いでない依頼は P (前の turn の返事と分ける)",
           [(c["id"], c["head"], c["text"]) for c in cd3], [("P1", "進めて", "進めた"), ("P2", "ついでに表も直して", "表も直した")])
    not_owner = [human("<cross-session-message from=\"local_x\">これは何？</cross-session-message>", "f"),
                 {"type": "user", "timestamp": "g", "turnOrigin": "peer", "message": {"content": "別の窓: 何か要る？"}},
                 {"type": "user", "timestamp": "h", "turnOrigin": "host_synthetic", "promptSource": "sdk",
                  "message": {"content": "Background (from the session that started this one): what is done?"}},
                 queued("別の窓: 何か要る？", kind="peer", ts="i")]
    rows_n = [human("始めて", "0"), said("始めた")] + sum(([e, said("返した")] for e in not_owner), [])
    rows_n += [api_err, {"type": "user", "timestamp": "j", "message": {"content": "Try again"}}, said("再試行した")]
    got = scan(rows_n, delegated=True)[0]
    expect("別 session の message (本文の印・turnOrigin・queued)・起動文・API の誤りの後の再試行は本人の発言にしない (--delegated でも)",
           [c["head"] for c in got], ["始めて"])
    expect("API の誤りが無ければ「Try again」 は本人の発言", [c["head"] for c in scan([human("Try again?"), said("x")])[0]], ["Try again?"])

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "note.md").write_text("一行目\n- 補題の一般化は扱わない。\n", encoding="utf-8")
        sids = [c["id"] for c in cands if c["kind"] == "S"]
        lines = ["%s 不要 本人の決めごとで記録済みの扱い" % s for s in sids]
        rid = [c["id"] for c in cands if c["kind"] == "R"][0]
        qfirst, qmid, qlast = [c["id"] for c in cands if c["kind"] == "Q"]
        lines += ["%s 記録済み note.md:2" % rid, "%s 足した note.md:9  # 範囲外" % qfirst, "%s skip 書き方の相談で知見を含まない" % qmid]
        (base / "d.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        rows, bad, unknown = check(cands, read_dispositions(base / "d.txt"), base)
        by = {c["id"]: (ok, shown) for c, _s, ok, shown, _w in rows}
        expect("根拠の行を見せる", by[rid], (True, "行: - 補題の一般化は扱わない。"))
        expect("根拠の行が未決の書き方なら印", [w for c, _s, _o, _sh, w in rows if c["id"] == rid], [True])
        expect("理由つきの記録しないには印を付けない", any(w for c, s, _o, _sh, w in rows if s == "skip"), False)
        expect("範囲外の行は通らない", by[qfirst][0], False)
        expect("処分の無い候補は通らない", by[qlast], (False, "処分が無い"))
        expect("欠けの数", bad, 2)
        expect("候補に無い id", unknown, [])
        r = subprocess.run(["git", "init", "-q", str(base / "repo")], capture_output=True)
        if r.returncode == 0:
            subprocess.run(["git", "-C", str(base / "repo"), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "commit", "-q", "--allow-empty", "-m", "記録した"], capture_output=True)
            sha = subprocess.run(["git", "-C", str(base / "repo"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            expect("commit の根拠", resolve_evidence("repo@" + sha[:10], base), (True, "commit: 記録した"))
            expect("無い commit", resolve_evidence("repo@deadbeef", base)[0], False)
            # repo の中から照らす: 作業ルートからの path (<repo>/<file>) は repo の隣から、 ほかは今の dir のまま
            (base / "repo" / "sub").mkdir()
            (base / "other").mkdir()
            (base / "other" / "o.md").write_text("隣の repo の行\n", encoding="utf-8")
            (base / "top.md").write_text("作業ルートの行\n", encoding="utf-8")
            (base / "repo" / "sub" / "o.md").write_text("今の dir の行\n", encoding="utf-8")
            inside = base / "repo" / "sub"
            one = [{"id": "Q1", "kind": "Q", "head": "x", "text": "x"}]
            got = lambda ev, beside=True: check(one, {"Q1": ("recorded", ev)}, inside, beside=beside)[0][0][2:4]  # noqa: E731
            expect("repo の中から: 作業ルートからの path と commit を repo の隣から読む", (got("other/o.md:1"), got("repo@" + sha[:10])[0]),
                   ((True, "行: 隣の repo の行"), True))
            expect("repo の中から: 今の dir に在る path はそのまま読む", got("o.md:1"), (True, "行: 今の dir の行"))
            expect("repo の中から: dir を持たない名は、 隣の同じ名の file を根拠にしない", got("top.md:1")[0], False)
            expect("repo の中から: 頭の dir が今の dir に在れば、 file が無くても隣へは行かない", (
                (inside / "other").mkdir(), got("other/o.md:1")[0], (inside / "other").rmdir())[1], False)
            expect("--base を渡したときは、 その dir だけを見る", got("other/o.md:1", False)[0], False)
            # 根拠の行のずれ (2026-11-09): 処分の file の commit の後に根拠の行が書き換わる。 日付は固定 (並べる順を時計に頼らない)
            rp = base / "repo"

            def commit_at(msg, when, *paths):
                env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
                subprocess.run(["git", "-C", str(rp), "add", *paths], capture_output=True)
                subprocess.run(["git", "-C", str(rp), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                "commit", "-q", "-m", msg], capture_output=True, env=env)
            (rp / "notes.md").write_text("見出し\n<a id=\"sym-rule\"></a>対称性の理由を書いた行\n三行目\n", encoding="utf-8")
            # 暗号化された file の代わり: repo の中の形を byte ごとに反転する filter (UTF-8 でない byte・改行も消えて行の数が違う)
            flip = base / "flip.py"
            flip.write_text("import sys\nsys.stdout.buffer.write(bytes(b ^ 0x80 for b in sys.stdin.buffer.read()))\n", encoding="utf-8")
            for k in ("clean", "smudge"):
                subprocess.run(["git", "-C", str(rp), "config", "filter.flip." + k,
                                '"%s" "%s"' % (Path(sys.executable).as_posix(), flip.as_posix())], capture_output=True)
            (rp / ".gitattributes").write_text("secret.md filter=flip\n", encoding="utf-8")
            (rp / "secret.md").write_text("見出し\n暗号化された file の根拠の行\n三行目\n", encoding="utf-8")
            commit_at("notes", "2026-01-01T00:00:00+00:00", "notes.md", ".gitattributes", "secret.md")
            sha1 = subprocess.run(["git", "-C", str(rp), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            (rp / "d.txt").write_text("x\n", encoding="utf-8")
            commit_at("disp", "2026-01-02T00:00:00+00:00", "d.txt")
            since = last_commit_time(rp / "d.txt")
            expect("書き換わる前は知らせない", moved_since("repo/notes.md:2", base, since), "")
            expect("git の出力が UTF-8 でない byte (filter のある file の blame) でも落ちない",
                   isinstance(line_changed_time(rp / "secret.md", 1), int), True)
            expect("filter のある file は書き換わる前は知らせない", moved_since("repo/secret.md:1", base, since), "")
            (rp / "notes.md").write_text("見出し\n別の worker が足した無関係な行\n<a id=\"sym-rule\"></a>対称性の理由を書いた行\n三行目\n",
                                         encoding="utf-8")
            (rp / "secret.md").write_text("見出し\n別の worker が足した行\n暗号化された file の根拠の行\n三行目\n", encoding="utf-8")
            commit_at("other worker", "2026-01-03T00:00:00+00:00", "notes.md", "secret.md")
            expect("filter のある file: 処分の後にずれた行は知らせる", "後に変わった" in moved_since("repo/secret.md:2", base, since), True)
            expect("filter のある file: 同じ file の変わっていない行は知らせない", moved_since("repo/secret.md:1", base, since), "")
            expect("filter のある file: commit に固定した行は復号した文", resolve_evidence("repo/secret.md:2@" + sha1[:10], base),
                   (True, "行: 暗号化された file の根拠の行"))
            expect("処分の後に行が変わった素の path:行 は知らせる", "後に変わった" in moved_since("repo/notes.md:2", base, since), True)
            expect("変わっていない行は知らせない", moved_since("repo/notes.md:4", base, since), "")
            expect("commit に固定した行は後の書き換えでずれない", resolve_evidence("repo/notes.md:2@" + sha1[:10], base),
                   (True, "行: <a id=\"sym-rule\"></a>対称性の理由を書いた行"))
            expect("固定した commit に無い行は通らない", resolve_evidence("repo/notes.md:9@" + sha1[:10], base)[0], False)
            expect("anchor の根拠は行が動いても同じ行", resolve_evidence("repo/notes.md#sym-rule", base)[1],
                   "行: <a id=\"sym-rule\"></a>対称性の理由を書いた行")
            expect("無い anchor は通らない", resolve_evidence("repo/notes.md#no-such", base)[0], False)
            expect("固定の形は commit の根拠と取り違えない", resolve_evidence("repo/notes.md:2@" + sha1[:10], base)[1].startswith("行: "), True)
            # 暗号化が解けていない状態の代わり: smudge を外すと、 前の版は repo の中の形 (UTF-8 でない byte) のまま出る
            subprocess.run(["git", "-C", str(rp), "config", "--unset", "filter.flip.smudge"], capture_output=True)
            expect("filter のある file: 前の版を読めなければ「動いたか分からない」", "分からない" in moved_since("repo/secret.md:1", base, since), True)
            expect("filter のある file: 読めない版に固定した根拠は通らない", resolve_evidence("repo/secret.md:2@" + sha1[:10], base)[0], False)

    def bash(cmd, tid):
        return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]}}

    def result(tid, text):
        return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}

    wrap = human("<command-message>wrap</command-message>\n<command-name>/wrap</command-name>")
    skill = {"type": "user", "isMeta": True, "message": {"content": "Base directory for this skill: /h/.claude/skills/wrap\n\n# wrap"}}
    stop_fb = {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback: 書き足す"}}
    cmd = "python3 scripts/session-reply-knowledge-report.py abcd1234 --check d.txt"
    expect("締めでない turn は見ない", stop_check([human("進めて"), said("進めた")]), None)
    expect("照合の無い締めは差し戻す", stop_check([human("前"), said("x"), wrap, skill, said("締めた")]) is not None, True)
    expect("照合が通った締めは通す", stop_check([wrap, skill, bash(cmd, "t1"), result("t1", "処分の照合: 候補 3 件、 欠け・根拠の無いもの 0 件"),
                                         said("締めた")]), None)
    expect("照合が落ちたままは差し戻す", stop_check([wrap, bash(cmd, "t1"), result("t1", "欠け・根拠の無いもの 2 件"), said("締めた")]) is not None, True)
    expect("一覧だけで --check が無い", stop_check([wrap, bash(cmd.replace(" --check d.txt", ""), "t1"),
                                             result("t1", "欠け・根拠の無いもの 0 件"), said("締めた")]) is not None, True)
    expect("他の hook の差し戻しの後も判定する", stop_check([wrap, said("締めた"), stop_fb, said("書き足した")]) is not None, True)
    own_fb = {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback: 締め (/wrap) の turn で、 " + BLOCK_MARK}}
    expect("自分の差し戻しは 1 回だけ", stop_check([wrap, said("締めた"), own_fb, said("書き足した")]), None)
    expect("Skill tool で起こした締め", stop_check([human("仕上げて"), {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}]}}, said("締めた")]) is not None, True)
    # wrap-close (締めてから窓を閉じる) の turn も締めの turn = 同じ照合を求める。 別の名の skill (wrapup-notes) は締めでない
    wrap_close = human("<command-message>wrap-close</command-message>\n<command-name>/wrap-close</command-name>")
    expect("/wrap-close の照合の無い締めは差し戻す", stop_check([wrap_close, said("締めた")]) is not None, True)
    expect("wrap-close の skill の本文の締めも差し戻す", stop_check([human("wrap して閉じて"), {"type": "user", "isMeta": True,
        "message": {"content": "Base directory for this skill: /h/.claude/skills/wrap-close\n\n# wrap-close"}}, said("締めた")])
           is not None, True)
    expect("別の名の skill (wrapup-notes) は締めでない", stop_check([human("メモして"), {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrapup-notes"}}]}}, said("書いた")]), None)
    # 締めの turn の途中に本人が打った発言は turn の入口にしない (入口を動かすと /wrap の印と照合の run が span の外に出る)
    mid = queued("ついでに表も見て？")
    expect("締めの途中に打った発言の後も締めの turn として差し戻す", stop_check([wrap, skill, mid, said("締めた")]) is not None, True)
    expect("締めの途中に打った発言の前に照合が通っていれば通す",
           stop_check([wrap, skill, bash(cmd, "t1"), result("t1", "欠け・根拠の無いもの 0 件"), mid, said("締めた")]), None)
    # 締めに入る前に model の切り替えを頼んで止まった turn (待ち) は差し戻さず、 切り替わった後に締めが始まった turn で求める
    # (conventions/closing-sweep.md#model-switch-wait)。 model の名は合成
    def by(model, text, *tools):
        return {"type": "assistant", "message": {"model": "claude-%s-0" % model, "content": [
            {"type": "tool_use", "id": "x%d" % n, "name": name, "input": inp} for n, (name, inp) in enumerate(tools)]
            + ([{"type": "text", "text": text}] if text else [])}}

    def peer(body):
        return {"type": "user", "isMeta": True, "origin": {"kind": "peer", "body": body, "name": "親の窓 [opus]"},
                "message": {"content": "Another Claude session sent a message:\n<cross-session-message from-name=\"親の窓 [opus]\">\n%s\n"
                                       "</cross-session-message>" % body}}
    ask = "この窓は Fable です。 締めに入る前に、 model のメニューで Opus の最新を選んでから、 下のボタンで知らせてください。"
    wait = [wrap, skill, by("fable", ask)]
    listing = by("opus", "", ("Bash", {"command": "cd /w && python3 scripts/session-scripts-report.py abcd1234"}))
    ok_run = [bash(cmd, "t9"), result("t9", "欠け・根拠の無いもの 0 件")]
    expect("待ち: 切り替えを頼んで止まった turn は差し戻さない", stop_check(wait), None)
    for t in ("model の menu で Opus に切り替えてから「切り替えた」 と送ってもらえれば、 締めを始めます。",
              "Opus に切り替わったら締めます。", "この窓は Fable なので、 締めの前に Opus への切り替えが必要です。",
              "切り替え待ちです (model = Fable → Opus)。", "Please switch this window to Opus from the model menu, then say go."):
        expect("待ちの文: " + t, stop_check([wrap, skill, by("fable", t)]), None)
    for t in ("締めました。", "Opus に切り替えてから締めました。", "model を Opus に切り替えていただいたので、 締めました。",
              "この窓は Fable です。 知見を正本に移して commit しました。", "model を Opus に切り替えてから、 知見を commit しました。",
              "決まりでは、 Fable の窓は Opus に切り替えます。"):
        expect("待ちの文でない (差し戻す): " + t, stop_check([wrap, skill, by("fable", t)]) is not None, True)
    expect("待ち: 締めの箱 (wrap_up) の問いだけに書いた形", stop_check([wrap, skill, by("fable", "この窓は Fable です。", (
        "mcp__x__wrap_up", {"ask": "model を Opus に切り替えてもらえますか？", "recap": "締めはまだ始めていない。"}))]), None)
    expect("待ち: 起こした窓に頼み直しを送った形", stop_check([human("Skill で"), skill, by("fable", "", (
        "SendMessage", {"to": "p", "message": "この窓は Fable のまま = Opus に切り替えてから wrap を頼み直してください"})),
        by("fable", "親の窓に送りました。")]), None)
    expect("子の窓の切り替えを送っただけの締めは待ちでない", stop_check([wrap, skill, by("opus", "", (
        "SendMessage", {"to": "c", "message": "model を Opus に切り替えてから始めてください"})), by("opus", "締めた")]) is not None, True)
    expect("model の読めない行の頼む文は待ちにしない", stop_check([wrap, skill, said(ask)]) is not None, True)
    expect("締めの道具を回した後に頼む文を書いても待ちにしない",
           stop_check([wrap, skill, listing, by("opus", "次の窓は model を Fable に切り替えてください。")]) is not None, True)
    expect("道具の名を grep しただけなら待ちのまま", stop_check([wrap, skill, by("fable", "", (
        "Bash", {"command": "grep -n x scripts/session-reply-knowledge-report.py; python3 scripts/session-reply-knowledge-report.py --selftest"})),
        by("fable", ask)]), None)
    expect("待ちの間の別 session の知らせに答えた turn は差し戻さない", stop_check(wait + [peer("受け取りました"), by("fable", "了解")]), None)
    expect("待ちの間の別の問いに答えた turn は差し戻さない", stop_check(wait + [human("次の会議はいつ？"), by("fable", "木曜です")]), None)
    expect("切り替えに失敗した一言にもう一度頼んだ turn は差し戻さない",
           stop_check(wait + [human("切り替えた"), by("fable", "まだ Fable です。 model のメニューで Opus を選んでください。")]), None)
    after = wait + [human("切り替えた")]
    w_block = stop_check(after + [by("opus", "締めた")])
    expect("切り替わった後の締め (/wrap の印なし) は差し戻す", bool(w_block) and BLOCK_MARK in w_block and "待っていた" in w_block, True)
    expect("切り替わった後の締めで照合が通れば通す", stop_check(after + ok_run + [by("opus", "締めた")]), None)
    expect("切り替わった後の締めで照合が落ちたままは差し戻す", stop_check(after + [
        bash(cmd, "t9"), result("t9", "欠け・根拠の無いもの 1 件"), by("opus", "締めた")]) is not None, True)
    expect("切り替わった後の締めの差し戻しも turn に一度だけ", stop_check(after + [by("opus", "締めた"), own_fb, by("opus", "書き足した")]), None)
    expect("切り替わった後に /wrap を打ち直した締めも差し戻す", stop_check(wait + [wrap, skill, by("opus", "締めた")]) is not None, True)
    expect("切り替わった後の model がもう一度頼む文を書いても待ちにしない",
           stop_check(wait + [wrap, skill, by("opus", "締めた。 " + ask)]) is not None, True)
    expect("前の締めが照合を通っていれば、 次の締めの待ちは待ち",
           stop_check(wait + [human("切り替えた")] + ok_run + [by("opus", "締めた"), wrap, skill, by("opus", ask.replace("Opus", "Sonnet"))]), None)
    other = wait + [human("先に表を直して"), by("opus", "直した")]
    expect("切り替わった後でも、 先に頼まれた別の仕事の turn は差し戻さない", stop_check(other), None)
    expect("その後に締めの道具を回した turn は差し戻す", stop_check(other + [human("では"), listing, by("opus", "締めた")]) is not None, True)
    expect("差し戻しを使った後でも、 後の turn で締めの道具を回せば差し戻す", stop_check(
        after + [by("opus", "先に表を直した"), own_fb, by("opus", "済"), human("では"), listing, by("opus", "締めた")]) is not None, True)
    expect("替えずに「このまま締めて」 と言われた締めは差し戻す", stop_check(wait + [human("このまま締めて"), by("fable", "締めた")]) is not None, True)
    expect("起こした窓が切り替えて続けさせた締めは差し戻す", stop_check(wait + [peer("切り替えました。 wrap を続けて"), by("opus", "締めた")])
           is not None, True)
    expect("切り替わる前に差し戻された待ち (前の版の hook) の後の締めも差し戻す",
           stop_check([wrap, skill, by("fable", ask), own_fb, by("fable", ask), human("切り替えた"), by("opus", "締めた")]) is not None, True)
    expect("待ちの文が記録に未着なら Stop の入力の返事で読む",
           stop_check(_with_last_message([wrap, skill, by("fable", "", ("Read", {}))], ask)), None)
    expect("記録に在る返事は足さない", len(_with_last_message(wait, ask)), len(wait))
    nxt = "物理の続きをするなら、 model のメニューで Fable に切り替えてください。"
    for t in ("締めました。 " + nxt, "締めを終えました。 " + nxt, "仕上げは完了です。 " + nxt, "この窓の締めは終わりです。\n" + nxt):
        expect("「締めました」 と書いた返事は待ちと数えない (差し戻す): " + t[:12], stop_check([wrap, skill, by("opus", t)]) is not None, True)
    expect("途中の文で締めたと書き、 最後の返事で次の切り替えを頼んだ形も差し戻す",
           stop_check([wrap, skill, by("opus", "締めました。", ("Bash", {"command": "git status"})), by("opus", nxt)]) is not None, True)
    for t in ("新しい作業は不要なので、 Opus に切り替えてから締めを頼み直してください。", "書記係の締めは終わりました。 この窓は Opus に切り替えてください。",
              "子の締めは済みました。 " + ask, "照合は要らないので、 model を Opus に切り替えてください。"):
        expect("ほかの物が不要・ほかの窓の締めが済んだと書いた頼みも待ち: " + t[:16], stop_check([wrap, skill, by("fable", t)]), None)
    for t in ("子 2 つは締めて畳みました。 " + ask, "この窓の締めはまだ始めていません。 " + ask, "前の窓は締めました。 " + ask, "この窓の締めを頼まれましたが、 まず切り替えます。 " + ask,
              "「仕上げて」 と締めの依頼を受け取りました。 " + ask):
        expect("子・別の窓の締めと、 まだの話は待ちのまま: " + t[:14], stop_check([wrap, skill, by("fable", t)]), None)
    expect("切り替えは要らないと書いた締めは待ちでない (差し戻す)", stop_check([wrap, skill, by("opus", "model の切り替えは要りません。")]) is not None, True)
    edit = ("Edit", {"file_path": "/x"})
    expect("途中の文で切り替えに触れ、 そのまま書き進めた締めは待ちでない (差し戻す)", stop_check(
        [wrap, skill, by("opus", "Opus に切り替えてからの決まりです。"), by("opus", "", edit), by("opus", "commit しました")]) is not None, True)
    expect("頼んだ後に親の窓が替えて、 同じ turn を別の model が続けた形は待ちのまま", stop_check(
        [wrap, skill, by("fable", ask), by("opus", "", edit), by("opus", "切り替えて頼み直すよう送りました")]), None)
    expect("書いてから頼んで止まった turn は待ち", stop_check([wrap, skill, by("fable", "", edit), by("fable", ask)]), None)
    # 締めの回の数え上げ (wrap_runs): 待ちで止まったままの回は締めていない
    def runs_of(entries):
        return [(r["marks"], r["wait"], r["start"]) for r in wrap_runs(entries)]
    expect("wrap_runs: 待ちのない締め = 印の行から (2 つの印は 1 回)", runs_of([wrap, skill, by("opus", "", edit), by("opus", "締めた")]), [([0, 1], None, 0)])
    expect("wrap_runs: 起動の turn で締めの道具を回した = 印の行から", runs_of([wrap, skill, listing, by("opus", "締めた")]), [([0, 1], None, 0)])
    expect("wrap_runs: 起動しただけで止まった (API の拒否など) = 締めていない", runs_of([wrap, skill, by("opus", "API Error: refused")]), [([0, 1], None, None)])
    expect("wrap_runs: 締めたと書いただけで何もしていない = 締めていない", runs_of([wrap, skill, by("opus", "締めました。")]), [([0, 1], None, None)])
    expect("wrap_runs: 起動の turn に何も無く、 後の turn で締めの道具を回した = その行から",
           runs_of([wrap, skill, by("opus", "待ちます"), peer("続けて"), listing, by("opus", "締めた")]), [([0, 1], None, 4)])
    expect("wrap_runs: 後の turn の書き込みだけでは決めない (別の仕事)",
           runs_of([wrap, skill, by("opus", "待ちます"), human("表を直して"), by("opus", "", edit)]), [([0, 1], None, None)])
    expect("wrap_runs: 切り替えを頼む前の書き込みは締めでない", runs_of([wrap, skill, by("fable", "", edit), by("fable", ask)]), [([0, 1], 3, None)])
    expect("wrap_runs: 待ちで止まったまま = 始まっていない", runs_of(wait + [peer("受け取りました"), by("fable", "了解")]), [([0, 1], 2, None)])
    expect("wrap_runs: 待ちの後に締めの道具を回した = その行から", runs_of(after + [listing, by("opus", "締めた")]), [([0, 1], 2, 4)])
    expect("wrap_runs: 待ちの後に skill を起動し直した = 2 回目を数える",
           runs_of(wait + [peer("切り替えました。 wrap skill を"), skill, by("opus", "", edit)]), [([0, 1], 2, None), ([4], None, 4)])
    expect("SWEEP_RUN: python・頭の command の起動だけ (読むだけ・--selftest・heredoc の中の名は数えない)", [bool(SWEEP_RUN.search(c)) for c in (
        "cd /w && python3 scripts/session-scripts-report.py 1234abcd", "./scripts/session-claims-report.py 1234abcd",
        "timeout 60 python3 -I ~/x/subagent-reports.py 1", 'S=/w; python3 "$S"/session-claims-report.py 1', "grep -n x scripts/session-claims-report.py",
        "python3 - <<'EOF'\nprint('session-claims-report.py')\nEOF", "python3 scripts/subagent-reports.py --selftest")],
        [True, True, True, True, False, False, False])
    expect("sweep_tool: 名を loop・関数に並べて回す形も起動 (置き場所だけの変数・--selftest の loop は数えない)", [bool(sweep_tool(c)) for c in (
        'for t in session-scripts-report session-claims-report; do python3 $t.py 1234abcd > $P/$t.txt; done',
        'for t in "session-scripts-report.py 1234abcd" "subagent-reports.py 1234abcd"; do python3 scripts/${=t}; done',
        'r() { n="$1"; shift; python3 "scripts/$n.py" "$@"; }; r session-claims-report 1234abcd',
        'r() { n=$1; shift; python3 "$@" > $n.txt; }; r claims scripts/session-claims-report.py 1234abcd',
        "grep -n x scripts/session-claims-report.py; python3 $S/other.py", "for t in session-scripts-report; do python3 $t.py --selftest; done",
        "for t in foo bar; do python3 $t.py; done")], [True, True, True, True, False, False, False])
    expect("決まりを述べただけで頼んでいない返事は待ちでない (差し戻す)", stop_check([wrap, skill, by(
        "opus", "決まりでは Fable の窓は Opus に切り替えます。 この窓は Opus なので、 締めは終わりです。")]) is not None, True)
    expect("道具を回した締めの差し戻しも turn に一度だけ", stop_check(after + [listing, by("opus", "締めた"), own_fb, by("opus", "書き足した")]), None)
    expect("替わっていない窓の短い返事 (はい・お願い) は締めの合図にしない",
           stop_check(wait + [human("お願い、 会議の時刻も教えて"), by("fable", "木曜の 10 時です")]), None)
    expect("待ちの turn の中で差し戻されて、 頼む文を書き直さずに止まった窓の後の締めも差し戻す",
           stop_check(wait + [own_fb, by("fable", "照合は後で回します"), human("切り替えた"), by("opus", "締めた")]) is not None, True)
    model_cmd = human("<command-name>/model</command-name>\n<command-message>model</command-message>")
    expect("待ちの後に app が書く /model の行を挟んでも読む", [stop_check(wait + [model_cmd, peer(b), by("opus", "x")]) is not None for b in (
        "wrap skill で仕上げてください", "結果の file を push しました")], [True, False])
    # 締めを渡した依頼を受け取った turn (受け取りの直後の hook が印を出す = wrap-delegate-spec.py の accept_lines)
    acc = bash("python3 board.py accept --request 20260101T000000Z-claude-000001", "a1")
    mark = {"type": "attachment", "attachment": {"type": "hook_additional_context",
                                                 "content": ["🧾 wrap-delegate: target=0123abcd — 締めを渡した依頼を受け取った"]}}
    dcmd = "python3 scripts/session-reply-knowledge-report.py 0123abcd --delegated --check /x/d.txt"
    d_block = stop_check([human("受け取って"), acc, result("a1", "accepted"), mark, said("受け取った")])
    expect("締めを渡した依頼の受け取り + 照合なし = 差し戻す (対象の id を名指す)", bool(d_block) and "0123abcd" in d_block, True)
    expect("対象の id の --check が通れば通す", stop_check([human("受け取って"), acc, result("a1", "accepted"), mark,
                                                    bash(dcmd, "c1"), result("c1", "欠け・根拠の無いもの 0 件"), said("済")]), None)
    expect("別の session の --check では通さない", stop_check([human("受け取って"), acc, result("a1", "accepted"), mark,
                                                    bash(dcmd.replace("0123abcd", "99999999"), "c1"),
                                                    result("c1", "欠け・根拠の無いもの 0 件"), said("済")]) is not None, True)
    expect("印の無い受け取りは見ない", stop_check([human("受け取って"), acc, result("a1", "accepted"), said("受け取った")]), None)
    # 締めの段 (CLOSING_STAGES): 回した段の数え・まとめて回す口・差し戻しの文・窓自身の締めの進み
    reply = "python3 a/session-reply-knowledge-report.py 0123abcd"
    expect("段: 1 本の command の中の道具を全部数える", sorted(sweep_tools("python3 a/session-claims-report.py x; python3 a/subagent-reports.py x")),
           ["session-claims-report", "subagent-reports"])
    expect("段: --sweep は全部の段を回したと数える", len(sweep_tools(reply + " --sweep --limit 5")), len(CLOSING_STAGES))
    expect("段: 後ろの別の command の --sweep・名を grep しただけは数えない",
           [len(sweep_tools(c)) for c in (reply + " && echo --sweep", reply + " --sweeper", "grep -n session-claims-report.py a.md")], [1, 1, 0])
    said_block = stop_check([wrap, bash("python3 a/session-claims-report.py 0123abcd", "k1"), said("締めた")])
    expect("差し戻しの文: 回していない段を名指し、 まとめて回す 1 行を出す",
           ["その場で書いた script" in said_block, "根拠の無い検算の主張" in said_block, "--sweep" in said_block], [True, False, True])
    expect("差し戻しの文: 全部の段を回した締めには、 段の行を足さない",
           "まだ回していない段" in stop_check([wrap, bash(reply + " --sweep", "k1"), said("締めた")]), False)
    expect("段が残っていても、 照合が通った締めは差し戻さない (差し戻しの数を増やさない)",
           stop_check([wrap, bash(reply + " --check d.txt", "k2"), result("k2", "欠け・根拠の無いもの 0 件"), said("締めた")]), None)

    def at(e, ts):
        return dict(e, timestamp=ts)
    two = [at(human("仕事"), "2026-01-01T00:00:00Z"), at(wrap, "2026-01-01T08:00:00Z"), at(bash(reply + " --sweep", "k3"), "2026-01-01T08:01:00Z"),
           at(wrap, "2026-01-01T09:00:00Z"), at(bash("git commit -m x", "k4"), "2026-01-01T09:01:00Z")]
    expect("いまの締め: 3 時間の内に続けて起動した締めは 1 つ", current_closing(two), 1)
    expect("いまの締め: 前の日の締めは数えない", current_closing([at(wrap, "2025-12-31T00:00:00Z"), at(bash("git push", "k5"), "2025-12-31T00:01:00Z")] + two), 3)
    expect("前の締めで回した時刻: いまの締めの中の回は数えない", (last_runs(two), last_runs(two + [
        at(wrap, "2026-01-02T00:00:00Z"), at(bash("git push", "k6"), "2026-01-02T00:01:00Z")]).get("subagent-reports")), ({}, "2026-01-01T08:01:00Z"))
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "0123abcd-0000-0000-0000-000000000000.jsonl"

        def put(*rows):
            p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
            return own_closing(p)
        got = put(at(human("なぜ？"), "2026-01-01T00:00:00Z"), at(said("理由は 3 つ"), "2026-01-01T00:00:01Z"))
        expect("窓自身の締め: 起動が無ければ、 全部の段が残っている", (got["begun"], len(got["left"])), ("", len(CLOSING_STAGES)))
        got = put(*[at(human("なぜ？"), "2026-01-01T00:00:00Z"), at(said("理由は 3 つ"), "2026-01-01T00:00:01Z")] + two[1:3])
        expect("窓自身の締め: 段は全部回したが、 照合が通っていない候補が 1 件", (got["left"], got["unchecked"], got["handed"]), ([], 1, False))
        got = put(*two[:2] + [at(bash("python3 a/wrap-delegate-spec.py 0123abcd --out s.md", "k7"), "2026-01-01T08:02:00Z")])
        expect("窓自身の締め: 残りを別の窓に渡した", (len(got["left"]) > 0, got["handed"]), (True, True))
        got = put(*two[:2] + [at(bash("python3 a/wrap-delegate-spec.py 99999999", "k7"), "2026-01-01T08:02:00Z")])
        expect("窓自身の締め: ほかの窓の依頼書は、 この窓の残りを渡したことにならない", got["handed"], False)
        was = os.environ.get("CLAUDE_CODE_SESSION_ID")
        try:
            os.environ["CLAUDE_CODE_SESSION_ID"] = p.stem
            line = left_line("0123abcd", [p])
            expect("照合の後の 1 行: 自分の締めで飛ばした段を名指し、 今回した照合の段は並べない",
                   ("その場で書いた script" in line, "返事にしか無い知見" in line, "0123abcd --sweep" in line), (True, False, True))
            expect("照合の後の 1 行: 対話係の照合では出さない", left_line("0123abcd", [p], True), "")
            put(*two[1:3])
            expect("照合の後の 1 行: 段を全部回した締めでは出さない", left_line("0123abcd", [p]), "")
            put(*two[:2] + [at(bash("python3 a/wrap-delegate-spec.py 0123abcd --out s.md", "k7"), "2026-01-01T08:02:00Z")])
            expect("照合の後の 1 行: 残りを別の窓に渡した締めでは出さない", left_line("0123abcd", [p]), "")
            put(*two[:2])
            os.environ["CLAUDE_CODE_SESSION_ID"] = "99999999-0000-0000-0000-000000000000"
            expect("照合の後の 1 行: 別の窓の締めを照らすとき (渡された締め・検収) は出さない", left_line("0123abcd", [p]), "")
        finally:
            if was is None:
                os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            else:
                os.environ["CLAUDE_CODE_SESSION_ID"] = was
    # まとめて回す口: 道具の代わりに決まった出力を返す
    with tempfile.TemporaryDirectory() as td:
        import contextlib as _ctx
        import io as _io
        proj = Path(td) / "proj"
        proj.mkdir()
        (proj / "0123abcd-0000-0000-0000-000000000000.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in two + [
            at(wrap, "2026-01-02T00:00:00Z"), at(bash("git push", "k6"), "2026-01-02T00:01:00Z")]) + "\n", encoding="utf-8")
        canned = {"session-reply-knowledge-report": '{"candidates": []}', "session-open-questions-report": "[]", "subagent-reports": "[]",
                  "session-claims-report": json.dumps([{"kind": "B 先送り", "ts": t, "where": "返事", "line": ln} for t, ln in (
                      ("2026-01-01T07:00:00Z", "前の締めで見た行"), ("2026-01-01T12:00:00Z", "後で増えた行"))], ensure_ascii=False),
                  "session-scripts-report": json.dumps({"rows": [
                      {"time": "2026-01-01T12:00:00", "what": "/tmp/a.py", "mark": "⚠️", "note": "repo の外"},
                      {"time": "2026-01-01T12:00:01", "what": "/x/b.py", "mark": "✅", "note": "commit 済み"},
                      {"time": "2026-01-01T12:00:02", "what": "実行: b.py", "mark": "·", "note": "", "numbers": ["0.123"], "recorded": []}]}),
                  "session-fetched-docs-report": "Traceback: 読めない", "headless-worker-reports":
                  "headless・Codex アプリの起動候補: 1 件 (…)\n== 起動 1: 2026-01-01T12:00:00Z  claude\n   作業 dir: /x"}
        real = subprocess.run
        subprocess.run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, canned[Path(cmd[1]).stem], "")
        buf = _io.StringIO()
        ns = argparse.Namespace(from_start=False, out=os.path.join(td, "out"), projects_dir="", stage_minutes=1, jobs=2, limit=5)
        try:
            with _ctx.redirect_stdout(buf):
                rc = sweep("0123abcd", [Path(td)], ns)
        finally:
            subprocess.run = real
        text = buf.getvalue()
        expect("まとめて回す口: 前の締めで見た行は件数だけ、 後で増えた行を並べる",
               ("前の締めで見た行" in text, "後で増えた行" in text, "ほかに前の締めで出ていた 1 件" in text), (False, True, True))
        expect("まとめて回す口: 保存済みの script は並べず、 記録に無い数は並べる", ("/x/b.py" in text, "/tmp/a.py" in text, "記録に無い数: 0.123" in text),
               (False, True, True))
        expect("まとめて回す口: 読めなかった段は 0 件と言わず、 終了値 1", ("読んだ原典: 読めなかった" in text, "読んだ原典: 0 件" in text, rc), (True, False, 1))
        expect("まとめて回す口: 起動の数", "Bash から起こした worker: 1 件" in text, True)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "t.jsonl"
        p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [human("x" * 300), said("y")] * 20 + [wrap, said("締めた")]) + "\n",
                     encoding="utf-8")
        tail = tail_entries(p, max_bytes=2000)
        expect("末尾だけ読む", 0 < len(tail) < 42, True)
        expect("末尾から締めを判定", stop_check(tail) is not None, True)
        p.write_text(json.dumps(human("進めて")) + "\n", encoding="utf-8")
        expect("締めの印が無ければ読まない", tail_entries(p), [])
        copy = {"type": "api-request-blob", "message": {"role": "user", "content": [{"type": "text", "text": "z" * 900}]}}
        p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [human("仕上げて"), wrap, said("締めた")] + [copy] * 20) + "\n",
                     encoding="utf-8")
        expect("API 送信の写しの行が末尾を埋めても、 締めの印と本人の発言を読む", stop_check(tail_entries(p, max_bytes=2000)) is not None, True)
        skill_mark = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}]}}
        p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [human("仕上げて"), said("y" * 3000), said("w" * 900), skill_mark, said("締めた")]) + "\n",
                     encoding="utf-8")
        expect("印は窓の中、 本人の発言は窓の外なら、 記録の頭から読む", stop_check(tail_entries(p, max_bytes=1000)) is not None, True)
        (Path(td) / "d.txt").write_text("Q1 記録済み note.md#sym-rule  # 注記\n# 行の全部が注記\nQ2 足した note.md:3 # 注記\n", encoding="utf-8")
        expect("処分の file: path#anchor の # は注記にしない", read_dispositions(Path(td) / "d.txt"),
               {"Q1": ("recorded", "note.md#sym-rule"), "Q2": ("added", "note.md:3")})
        box = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "w", "name": "mcp__ccd_turn__wrap_up", "input": {}}]}}
        p.write_text(json.dumps(human("進めて")) + "\n" + json.dumps(box) + "\n", encoding="utf-8")
        expect("turn 終わりの箱 (wrap_up) は締めの印にしない", tail_entries(p), [])
        sk = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "s", "name": "Skill", "input": {"skill": "wrap"}}]}}
        p.write_text(json.dumps(human("仕上げて")) + "\n" + json.dumps(sk) + "\n", encoding="utf-8")
        expect("Skill の起動は締めの印", len(tail_entries(p)), 2)
    # --check --summary: the result lines only (the person's words and the basis lines are not printed)
    import contextlib
    import io
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "proj"
        proj.mkdir()
        (proj / "abcd1234-0000.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in entries) + "\n",
                                                  encoding="utf-8")
        disp = Path(td) / "d.txt"
        disp.write_text("Q1 記録済み no-such.md:1\n", encoding="utf-8")
        ns = argparse.Namespace(show=None, json=False, check=str(disp), base=td, delegated=False, strict=False, summary=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = report("abcd1234", [Path(td)], ns)
        out = buf.getvalue()
        expect("--summary: 件数の行・印の数・終了値の 3 行だけ", (len(out.strip().splitlines()), rc, "処分の照合:" in out,
                                                     "終了値 = 1" in out), (3, 1, True, True))
        expect("--summary: 本人の発言と返事の文を出さない", any(w in out for w in ("簡潔", "符号", "no-such.md")), False)
        expect("--summary: Stop hook が読む件数の形は同じ", "欠け・根拠の無いもの" in out, True)

    # Codex の rollout の読み口 (--codex) と研究者の発言の逐語の照合 (--owner-verbatim)。 中身は合成
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        sid = "0000aaaa-1111-7222-8333-444455556666"
        day = base / "sessions" / "2099" / "01" / "02"
        day.mkdir(parents=True)

        def rec(t, role=None, text="", kind="message"):
            if t == "compacted":
                return {"timestamp": "2099-01-02T00:05:00Z", "type": "compacted", "payload": {"message": text}}
            return {"timestamp": "2099-01-02T00:01:00Z", "type": "response_item",
                    "payload": {"type": kind, "role": role, "content": [{"type": "input_text" if role == "user" else "output_text",
                                                                          "text": text}]}}
        rows = [rec("r", "user", "# AGENTS.md instructions for /x\n<INSTRUCTIONS>…"),
                rec("r", "user", "<external_codex_apps_open_page>{\"page_id\":null}</external_codex_apps_open_page>"),
                rec("r", "user", "この表の列は、 それぞれ何を表すの？"),
                rec("r", "assistant", "1 列目は手順 A の出力、 2 列目は手順 B の出力です。"),
                rec("r", "developer", "<permissions instructions>"),
                rec("r", "user", "そもそも記号 Y は分かりにくい気がする。"),
                rec("r", "assistant", "では Y を、 意味の分かる名前に置き換えます。"),
                rec("compacted", text="## 未決\n- 節 C の結びは決まっていない。"),
                rec("r", "user", "自明な気もする"),
                rec("r", "assistant", "理屈の部分はその通りです。")]
        rollout = day / ("rollout-2099-01-02T00-00-00-%s.jsonl" % sid)
        rollout.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        expect("codex: id の頭で rollout を引く", codex_paths("0000aaaa", [base / "sessions"]), [rollout])
        ents = codex_entries(rollout.read_text(encoding="utf-8").splitlines())
        cands, n = scan(ents, delegated=True)
        expect("codex: app が差し込んだ user 役の文と developer 役は turn にしない、 圧縮の要約の未決は S",
               ([c["kind"] for c in cands], n), (["S", "Q", "R", "P"], 1))
        expect("codex: 問いでない発言は既定 (delegated でない) では圧縮の後の分を並べない",
               [c["kind"] for c in scan(ents)[0]], ["S", "Q", "R"])
        note = base / "note.md"
        note.write_text("## 著者の判断\n- 研究者「そもそも記号 Y は分かりにくい気がする。」\n- 表の列の問いに答えた (要約)。\n", encoding="utf-8")
        disp = {"S1": ("skip", "次の版で決める (台帳に未決として在る)"), "Q1": ("recorded", "note.md:3"),
                "R1": ("recorded", "note.md:2"), "P1": ("skip", "相づち = 研究の判断を含まない")}
        rows_v, bad_v, _u = check(cands, disp, base, owner_verbatim=True)
        expect("owner-verbatim: 発言が逐語で在る根拠は通り、 要約だけの根拠は ❌",
               [(r[0]["id"], r[2]) for r in rows_v], [("S1", True), ("Q1", False), ("R1", True), ("P1", True)])
        expect("owner-verbatim: ❌ の文は発言の頭を見せる", "表の列は" in rows_v[1][3], True)
        note.write_text("> 図は左から読む。\n> 記号 Y は残す。\n\n別の行: 表は消す\n", encoding="utf-8")
        expect("owner-verbatim: 行の頭に引用の印のある記録と、 別の行に分けた記録は通り、 1 行でも無ければ ❌",
               [owner_words_missing(w, "note.md:1", base) for w in ("図は左から読む。\n記号 Y は残す。", "記号 Y は残す。\n表は消す", "図は左から読む。\n色は青")],
               [[], [], ["図は左から読む。\n色は青"]])
        rows_n, bad_n, _u = check(cands, disp, base)
        expect("owner-verbatim なし: 根拠が実在すれば通る (従来どおり)", bad_n, 0)
        ns = argparse.Namespace(show=None, json=False, check=None, base=td, delegated=False, strict=False, summary=False,
                                codex=sid, codex_dir=[str(base / "sessions")], owner_verbatim=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = report("", [], ns)
        expect("codex: report が rollout を読み P まで並べる", (rc, "P1" in buf.getvalue(), "記録: " in buf.getvalue()), (0, True, True))
        ns.codex = "ffffffff"
        with contextlib.redirect_stdout(io.StringIO()):
            expect("codex: 見つからなければ終了値 2", report("", [], ns), 2)

    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None):
    ssr._utf8_stdout()
    ap = argparse.ArgumentParser(description="締めで返事にしか無い知見を拾う一覧 (圧縮の要約の未決の項目・本人の問いへの答え・圧縮前の返事) と処分の照合")
    ap.add_argument("session", nargs="?", default=os.environ.get("CLAUDE_CODE_SESSION_ID", ""))
    ap.add_argument("--projects-dir")
    ap.add_argument("--show", metavar="ID", help="その候補の全文")
    ap.add_argument("--check", metavar="FILE", help="処分の file を照合する")
    ap.add_argument("--summary", action="store_true",
                    help="--check と使う: 結果の行 (件数・✅⚠️❌ の数・終了値) だけを出し、 候補の文 (本人の発言) と根拠の行は出さない"
                         " (依頼元の締めを別の窓 = 検収係で照らすとき)")
    ap.add_argument("--base", help="処分の根拠の path の基準 (既定 = 今の dir。 git の repo の中なら、 頭の dir がそこに無い path は repo の隣から)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--delegated", action="store_true",
                    help="最後の圧縮の後の、 問いでない依頼への返事も P として並べる (締めを渡された worker が回す)")
    ap.add_argument("--codex", metavar="ID|PATH",
                    help="Codex の会話記録 (rollout) を読む: session の id (完全か先頭の数文字) か記録の file の path (session の位置引数は使わない)")
    ap.add_argument("--codex-dir", action="append", help="rollout を探す dir (既定 = $CODEX_HOME か ~/.codex の sessions と archived_sessions。 繰り返し可)")
    ap.add_argument("--owner-verbatim", action="store_true",
                    help="研究の対話係の締め: 問いでない発言も候補に並べ (--delegated と同じ)、 --check で「記録済み」「足した」 の根拠の file に"
                         " 研究者の発言が逐語で在るかも照らす")
    ap.add_argument("--strict", action="store_true", help="候補が 1 件でもあれば exit 1")
    ap.add_argument("--sweep", action="store_true",
                    help="締めの段の道具 (返事の知見・検算の主張・箱の問い・script・原典・agent・背景の worker) を全部、 並べて回し、 決めるものだけを並べる")
    ap.add_argument("--from-start", action="store_true", help="--sweep: 前の締めで出ていた分も並べる")
    ap.add_argument("--out", help="--sweep: 全文を置く dir (既定 = 一時 dir の closing-sweep-<id8>)")
    ap.add_argument("--jobs", type=int, default=4, help="--sweep: 同時に回す道具の数")
    ap.add_argument("--limit", type=int, default=12, help="--sweep: 段ごとに並べる件数")
    ap.add_argument("--stage-minutes", type=float, default=20, help="--sweep: 1 つの道具を待つ分")
    ap.add_argument("--hook-stop", action="store_true", help="Stop hook として stdin の JSON を読む (締めの turn で照合が通っていなければ 1 回差し戻す)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.hook_stop:
        return hook_stop_main()
    if not a.session and not a.codex:
        ap.error("session id を渡す (または CLAUDE_CODE_SESSION_ID / Codex なら --codex <id>)")
    if a.sweep:
        return sweep(a.session, ssr.projects_dirs(a.projects_dir), a)
    if a.summary and not a.check:
        ap.error("--summary は --check と使う")
    return report(a.session, ssr.projects_dirs(a.projects_dir), a)


if __name__ == "__main__":
    sys.exit(main())
