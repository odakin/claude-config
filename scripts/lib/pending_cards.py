"""pending_cards.py — この session が出した card (`start_session` の提案) を同じ依頼ごとに結び、 押されていないもの・返事の上に流れたもの (取り下げて締めの箱で聞く card)・取り下げて箱の答えを待っているものを、 会話記録と desktop app の記録から引く部品 (点呼の Stop hook と、 card を出した依頼を拾い直す見張りが、 同じ述語で読む)

なぜ (正本 = conventions/multi-session-coordination.md#pending-card-rollcall):
  自動の知らせや別の session の message で始まった turn では worker を直接起こせず、 card しか出せない。 card は
  出した時点の会話の中にだけ描かれ、 その後に返事が積もると最新の返事から上に流れて見えなくなる (実測)。 一番下に
  出し直しても、 その後の返事と追記でまた流れる。 画面の下に固定で出るのは締めの箱 (wrap_up) だけ。 だから、 流れた card は
  取り下げ、 締めの箱で「始めますか？」 と聞く。 取り下げてから聞くので、 押せる所はいつも 1 つ = 同じことを 2 か所で
  聞かない (2 か所で聞くと、 2 つめの答えはもう始まった窓への空振りになる = 実測)。
  出した直後 (まだ流れていない card) と、 押した直後・箱で「起こして」 と答えた直後には聞かない。

述語:
  - card = `start_session` (旧 `spawn_task`) の結果の `Proposed "<題>" (task_id: task_…)`。 題・時刻・元の入力・
    hand-off 文の掲示板の request id (`request \\`<id>\\``) を持つ。
  - 依頼の鎖 = 同じ request id の card (request id が無ければ同じ仕事の名前 = 題から model の系統と古い形の tag を外したもの)。
    出し直した card は前の card の続きとして数える (7 日の期限・「あとで」 は鎖の最初の card から数える)。
  - 押された = (1) app の記録で `spawnedFrom.taskId` がその id の session が在る (押した瞬間にできる、 実測)
    (2) 会話記録の「The user started your proposal task_…」 (起こした側の次の turn に遅れて届く、 実測)、 届く前は
    起こした側の app の記録に積まれた同じ文 (起きた session が消されると (1) が消える = こちらでしか分からない、 実測)
    (3) この session が `start_session` に `proposal_id` を渡して起こした (4) `dismiss_task` が押されていた・起動の途中・
    編集して押した返事を返した (返事の読み分け = 下の WITHDRAWN の上の注)。
  - 取り下げ = `dismiss_task` の結果の「Task task_… withdrawn」。 本人が閉じた・新しい card に押し出された・app に
    card が無い = 返事が「had already left the queue」 (旧い文「already dismissed」)「No pending task」 (出し直さず
    点呼にも載せない)。 本人が文を編集した = 返事が「Not withdrawn: … edited …」 (取り下げも出し直しもせず、 点呼に
    残して card の上で押すか閉じるよう頼む)。 期限切れ = 出してから 7 日 (app の期限)、 または返事が
    「already expired unstarted」。
  - 掲示板で引き受け済み = card の hand-off 文が名指す request に、 誰かの claim・submit・accept・abandoned・done が
    在る (最後が release なら戻る)。 掲示板は `<base>/*/events` と `<base>/*/board/events` (`<base>` = この repo の親)
    か env PENDING_CARDS_BOARD_ROOTS (`:` 区切り)。
  - 鎖の状態 = started (どれかの card が押された・同じ依頼を直接起こした・掲示板で引き受け済み) / waiting (流れたので
    取り下げ、 箱の答えを待っている) / withdrawn (わざと取り下げた) / expired (最初の card から 7 日) / later (最初の card の
    後に本人が断った・先送りした、 箱の問いの後の言葉を agent が読んで聞き直さなかった) / pending (それ以外 = 点呼に載せる)。
  - 流れた card (flow_reason) = 今の turn より前の turn に出した押されていない card のうち、 出してから FLOW_MIN_SECONDS を
    過ぎ、 (1) その後に本人が話した (2) その後の返事の字数が FLOW_CHARS 以上 (3) 出してから FLOW_SECONDS 以上、 のどれか。
    今の turn に出した card と、 出して間もない card は、 後ろにどれだけ積もっても流れたと数えない (出した直後の
    2 度聞きを避ける)。 今の turn = 最後の turn を始めた user の行から
    (tool_result を運ぶ行と Stop hook の差し戻しは turn を始めない)。
    線は、 押された card の記録を流して、 自分で押される card のほとんどが先に押し終わる所に引いた (実測) = 押そうとしている
    間に引っ込めない。 変えるなら同じ流し直しで決める。
  - waiting = 点呼の差し戻し (FLOW_HEAD の段) が名指した card を取り下げたか、 取り下げの reason に ASK_MARK を書いたもの。
    reason に SKIP_MARK (`[聞かない]`) が在れば withdrawn (別の窓に頼み直したなど、 わざと取り下げた)。
  - 本人の「起こして」 (said_start) = 今の turn の本人の発言が START_WORDS の形で、 その前の箱が別件を聞いていないか、 箱は
    別件でも、 直前の返事が「🃏 待っている仕事 …「起こして」 の一言で始まります」 と誘っていたもの (箱の問いも「始めますか」 の
    形なら、 箱への答え)。
  - 断り・先送り (「あとで」 と、 DECLINE_WORDS の形 = 「いらない」「今はいい」「見送り」「明日やる」 など) = 直前の箱が別件を
    聞いていたなら card への答えと数えない。 「あとで」 のほかの形は、 箱がその仕事を聞いた後だけ読む。
  - どちらの形でもない言葉 (loose_answer) = 箱がその仕事を聞いた後の、 ほかの全部。 agent に 1 度だけ読ませ、 その turn の
    うちに聞き直さなければ、 断りと数える。
  - 箱が card の件を聞いている (asks_about) = 今の turn の最後の `wrap_up` の ask が「始めますか・起こしますか・押しますか」 の
    形で、 「待っている仕事」 か card の語か、 鎖の仕事の名前を含む。
  - 2 人目になる card = 同じ鎖の card が押された後に出た、 まだ押されていない card (取り下げの結果を読む前に出し直し、
    取り下げが押されていた返事だった形)。 題か prompt に `[再起票]` があれば数えない (本人が 2 つ目を求めた)。
  - 本人の発言 = user の行のうち `origin.kind == "human"` (自動の知らせ = task-notification・別の session の message
    = peer・子の知らせ・Stop hook の差し戻しは本人の発言でない)。 origin を持たない古い記録では、 isMeta でなく
    自動の知らせの書き出しで始まらない行を本人の発言と見る。 turn の途中に打った発言 (queued_command) も読む。
Read-only、 例外を外に出さない (呼ぶ hook は fail-open)。 env CLAUDE_DESKTOP_SESSIONS_DIR で app の記録の dir を差し替える (試験)。
"""
from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import window_names  # noqa: E402  (the one reader of a window's name)

PROPOSED = re.compile(r'Proposed "(?P<title>.*?)" \(task_id: (?P<tid>task_[0-9a-zA-Z]+)\)')
STARTED = re.compile(r"The user started your proposal (task_[0-9a-zA-Z]+)")
# dismiss_task の返事 (app 本体の表 = main process の bundle の `{dismissed:…, already_started:…, …}[outcome]`、
# 探し方 = conventions/claude-app-bundle-reading.md)。 文と通りの数は app の版で変わる (旧い文も読む。 実測)。 読み分け:
#   取り下げた (dismissed)              「Task <id> withdrawn …」
#   押されていた (already_started)      「Task <id> is no longer pending …」 / 旧い文「Task <id> was already started …」
#   起動の途中 (spawn_in_flight)        「Task <id> is being started right now …」
#                                      / 旧い文 (starting)「The user has just clicked Start on task <id> …」
#   編集して押した (旧い edited_start)    「Not withdrawn: the user edited the message of <id> and has just clicked Start …」
#   本人が閉じた・新しい card に押し出された (already_dismissed)
#                                      「Task <id> had already left the queue …」 / 旧い文「Task <id> was already dismissed …」
#                                      → 出し直さず点呼にも載せない (app は 1 session の提案を 20 枚まで持ち、 超えると
#                                      古いものから押し出す = 本人が閉じていなくてもこの返事になる。 app 7.37095 の本体で確認)
#   card が無い (not_found)            「No pending task with id <id> … Do not re-flag it …」 → 同じ
#   app で期限が切れた (expired)         「Task <id> already expired unstarted …」 → 期限切れ (出し直さず点呼にも載せない)
#   本人が文を編集した (edited)          「Not withdrawn: the user edited the message of <id>, so it stays on its card …」
#                                      / 旧い文「…, so only its card starts it …」 (app 18.35363 で文が変わり、 値は関数の
#                                      呼び出しで組まれ、 構造化した値を持たない = 文で読む)
#                                      → 取り下げも出し直しもしない。 点呼に残し、 card の上で押すか閉じるよう頼む
#   session が無い (session_not_found)  「Session not found — cannot look up task <id>.」 → 何も変えない
WITHDRAWN = re.compile(r"Task (task_[0-9a-zA-Z]+) withdrawn")
ALREADY_STARTED = re.compile(
    r"Task (task_[0-9a-zA-Z]+) (?:was already started|is no longer pending|is being started right now)"
    r"|has just clicked Start on task (task_[0-9a-zA-Z]+)"
    r"|edited the message of (task_[0-9a-zA-Z]+) and has just clicked Start")
ALREADY_DISMISSED = re.compile(r"Task (task_[0-9a-zA-Z]+) (?:was already dismissed|had already left the queue)")
NOT_FOUND = re.compile(r"No pending task with id (task_[0-9a-zA-Z]+)")
APP_EXPIRED = re.compile(r"Task (task_[0-9a-zA-Z]+) already expired unstarted")
EDITED = re.compile(r"edited the message of (task_[0-9a-zA-Z]+), so ")   # 「and has just clicked Start」 は押した側


# 構造化した結果 (会話記録の行の `mcpMeta._meta.ccdToolStamp.outcome`、 app 本体の bundle の code と会話記録で確認): 文より
# 版の間で変わりにくい機械の値なので先に読む (文は app の版で変わり、 読み分けが黙って外れた = 実測)。
#   "did" = 取り下げた / "not_done" = 押されていた・起動の途中 / "no_change" = もう無い (閉じた・押し出された・期限切れ・
#   見つからない) / null = もう無い (残していた写しも取り下げた)。 編集された・session が無いは誤りの結果で outcome が無い
#   → 文で読む。 知らない値も文で読む (版の検査 = scripts/check-dismiss-replies.py が知らせる)
STAMP_KINDS = {"did": "withdrawn", "not_done": "started", "no_change": "gone", None: "gone"}
TASK_ID = re.compile(r"task_[0-9a-zA-Z]+")


def stamp_kind(entry: dict) -> str:
    """dismiss_task の結果の行 (tool_result を 1 つだけ持つ行) の構造化した結果 = withdrawn / started / gone、 無いか
    知らない値なら ""。"""
    meta = entry.get("mcpMeta")
    stamp = ((meta.get("_meta") or {}).get("ccdToolStamp") if isinstance(meta, dict) else None)
    if not isinstance(stamp, dict) or "outcome" not in stamp:
        return ""
    try:
        return STAMP_KINDS.get(stamp["outcome"], "")
    except TypeError:        # list・dict の値 (知らない形)
        return ""


def dismiss_kind(text: str) -> str:
    """dismiss_task の返事の文 1 つの読み分け = withdrawn / started / closed / expired / edited、 当たらなければ ""
    (session が無い など)。 cards() と版の検査 (scripts/check-dismiss-replies.py) が同じこの関数を読む。"""
    if _ids(ALREADY_STARTED, text):
        return "started"
    if _ids(APP_EXPIRED, text):
        return "expired"
    if _ids(ALREADY_DISMISSED, text) or _ids(NOT_FOUND, text):
        return "closed"
    if _ids(EDITED, text):
        return "edited"
    if WITHDRAWN.search(text):
        return "withdrawn"
    return ""


def _ids(rx: re.Pattern, text: str) -> list[str]:
    """正規表現のどれかの group に入った task id。"""
    return [g for m in rx.finditer(text) for g in m.groups() if g]
TASK_ID = re.compile(r"task_[0-9a-zA-Z]+")
REQUEST = re.compile(r"request `(\d{8}T\d{6}Z-[a-z]+-[0-9a-f]{6})`")
EXPIRE_SECONDS = 7 * 86400
ROLLCALL_MARK = "🃏 押されていない card"
WAITING_MARK = "🃏 待っている仕事"
FLOW_HEAD = "⬆️ 返事の上に流れた card を取り下げて、 締めの箱で聞く"
ASK_HEAD = "🗳 待っている仕事を、 締めの箱で聞く"
DOUBLE_HEAD = "🗳 締めの箱から、 card を起こすかの問いを外す"
START_HEAD = "▶️ 本人が「起こして」 と答えた仕事を起こす"
ANSWER_HEAD = "💬 箱の問いの後の本人の言葉を読んで、 待っている仕事をどうするか決める"
ASK_MARK = "[箱で聞く]"
SKIP_MARK = "[聞かない]"
FLOW_CHARS = 1500     # 冒頭の「流れた card」 の線 (押された card の記録から引いた)
FLOW_SECONDS = 600
FLOW_MIN_SECONDS = 180   # 出した直後 = この間は、 流れていても箱に回さない
# 箱の問いが「card を起こすか・押すか・待っている仕事を始めるか」 か。 「…を card にして起こしますか」 (やり方の問い) は card の
# 後の「に」 で外す。 過去の箱の問いを流して、 当たる形と当たらない形を確かめた。 card の語も仕事の名前も無い問い
# (「甲の worker を起こしますか」) は、 card を経ずに起こす問いと区別できないので見ない
ASK_VERB = re.compile(r"(?:始め|起こし|押し)(?:て|ます)")
ASK_GENERIC = re.compile(r"(?:card|カード)(?!に).*(?:始め|起こし|押し)(?:て|ます)|待っている仕事", re.I | re.S)
START_WORDS = re.compile(r"(?:(?:card|カード|仕事)を?)?(?:[\d一二三四五六七八九十]+(?:枚|件|つ)とも|全部|ぜんぶ|両方(?:とも)?)?を?"
                         r"(?:起こして|始めて|はじめて|起こす|始める)(?:ください|下さい|よ|ね)?", re.I)
# 承知の短い答え。 箱が「〜を始めますか？」 と聞いた後だけ「起こして」 と同じに読む
YES_WORDS = re.compile(r"(?:はい|うん|ええ|ok|おっけー|おけ|了解|いいよ|どうぞ|お願い|頼む|頼みます|よろしく|やって|進めて|始めていい|始めてよい)"
                       r"(?:です|よ|ね|します|ください|下さい|お願い|お願いします)*", re.I)
# 断り・先送りの短い答え (全体がこの形のときだけ)。 「いい」「いいよ」 は承知の意味になるので入れない。 この形に無い言い方は
# 語を足して追わず、 agent に 1 度だけ読ませる (loose_answer) = この形は、 よくある答えで 1 往復を省くためだけに在る
DECLINE_WORDS = re.compile(
    r"(?:それは|これは|その件は|いや|もう|今は|いまは|今日は|まだ|とりあえず)*"
    r"(?:(?:あとで|後で)(?:いい|良い|やる|する|押す|考える|見る|お願い|頼む)?|(?:いら|要ら)ない|不要|結構|けっこう"
    r"|(?<=もう)いい|(?<=今は)いい|(?<=いまは)いい|(?<=今日は)いい|(?<=まだ)いい|(?<=まだ)"
    r"|やめ(?:て|る|とく|ておく|ときます|ておきます|よう|た)|取りやめ|中止|キャンセル|なし(?:で|にして)?"
    r"|(?:し|やら|始め|はじめ|起こさ)(?:ない|なくて(?:いい|良い|よい|大丈夫)|ないで(?:いい)?)"
    r"|見送(?:り|る|って|ります|ろう)|保留(?:で|にして)?|(?:ちょっと)?待って"
    r"|(?:また)?(?:明日|あした|来週|今度|週末|別の日|あとで|後で)(?:に|で)?(?:やる|する|して|いい|お願い|回す)?)"
    r"(?:です|だ|よ|ね|な|わ|や|かな|から|ください|下さい|お願い|します)*")
OVERRIDE = "[再起票]"
LATER_WORDS = {"あとで", "あとで押す", "後で", "後で押す", "あとでおす"}
SESSION_TOOLS = ("start_session", "spawn_task")
DISMISS_TOOLS = ("dismiss_task",)
BOX_TOOLS = ("wrap_up",)
STARTED_REPLY = "Started session"   # card を経ずに直接起こした start_session の返事の書き出し


def _blocks(e: dict) -> list:
    c = (e.get("message") or {}).get("content")
    return c if isinstance(c, list) else []


def _text_of(e: dict) -> str:
    c = (e.get("message") or {}).get("content")
    if isinstance(c, str):
        return c
    out = []
    for b in c if isinstance(c, list) else []:
        if isinstance(b, dict) and b.get("type") == "text":
            out.append(b.get("text") or "")
    return "\n".join(out)


def _texts(e: dict) -> list[str]:
    """本人に見える返事の文 (塊ごと)。"""
    return [b.get("text") or "" for b in _blocks(e) if isinstance(b, dict) and b.get("type") == "text"]


def _result_text(b: dict) -> str:
    c = b.get("content")
    if isinstance(c, str):
        return c
    return "\n".join(x.get("text") or "" for x in c if isinstance(x, dict)) if isinstance(c, list) else ""


def _ts(e: dict) -> float:
    s = e.get("timestamp")
    if not isinstance(s, str):
        return 0.0
    try:
        return _dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _is_tool_result_row(e: dict) -> bool:
    return any(isinstance(b, dict) and b.get("type") == "tool_result" for b in _blocks(e))


def _is_stop_feedback(e: dict) -> bool:
    return bool(e.get("isMeta")) and _text_of(e).lstrip().startswith("Stop hook feedback")


def starter_rows(entries: list[dict]) -> list[int]:
    """turn を始めた user の行の添字 (tool_result を運ぶ行と Stop hook の差し戻しは除く)。"""
    out = []
    for i, e in enumerate(entries):
        if e.get("type") != "user" or _is_tool_result_row(e) or _is_stop_feedback(e):
            continue
        out.append(i)
    return out


def current_turn_start(entries: list[dict]) -> int:
    s = starter_rows(entries)
    return s[-1] if s else -1


REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
NOT_OWNER = ("<task-notification", "<cross-session-message", "Another Claude session sent a message", "Stop hook feedback",
             "Background (from the session", "This session is being continued", "[Request interrupted",
             "[Cross-session", "Base directory for this skill")


def _owner_words(e: dict) -> str:
    """本人の発言の本文 (system-reminder の塊を除く)。 turn の途中に打った発言 (queued_command の attachment) も読む。"""
    a = e.get("attachment")
    if isinstance(a, dict):
        p = a.get("prompt")
        if isinstance(p, list):
            p = " ".join(x.get("text", "") for x in p if isinstance(x, dict) and x.get("type") == "text")
        return REMINDER.sub("", str(p or "")).strip()
    return REMINDER.sub("", _text_of(e)).strip()


def owner_rows(entries: list[dict]) -> list[int]:
    """本人の発言の行の添字 (turn を始めた user の行と、 turn の途中に打った発言の attachment)。
    見分け方 = conventions/hook-authoring.md#transcript-human-vs-peer-message: origin.kind == "human" を持つ行。
    origin が human でも、 起動文 (「Background (from the session …」) と別 session の message の形の本文は外す。
    API の誤りの直後の「Try again」 (app の再試行) も外す。 origin をどの行も持たない古い記録では、 isMeta でなく
    自動の知らせの書き出しで始まらない user の行を本人の発言と見る。"""
    has_origin = any(isinstance(e.get("origin"), dict) or isinstance((e.get("attachment") or {}).get("origin"), dict)
                     for e in entries if e.get("type") in ("user", "attachment"))
    out = []
    prev_api_error = False
    for i, e in enumerate(entries):
        if e.get("type") == "assistant":
            prev_api_error = bool(e.get("isApiErrorMessage"))
            continue
        a = e.get("attachment")
        if isinstance(a, dict):
            if a.get("type") == "queued_command" and (a.get("origin") or {}).get("kind") == "human":
                t = _owner_words(e)
                if t and not any(t.startswith(x) or x in t[:200] for x in NOT_OWNER):
                    out.append(i)
            continue
        if e.get("type") != "user" or _is_tool_result_row(e) or e.get("isCompactSummary"):
            continue
        o = e.get("origin")
        if has_origin:
            if not (isinstance(o, dict) and o.get("kind") == "human"):
                continue
        elif e.get("isMeta"):
            continue
        t = _owner_words(e)
        if not t or any(t.startswith(x) or x in t[:200] for x in NOT_OWNER):
            continue
        if prev_api_error and t.startswith("Try again"):
            continue
        out.append(i)
    return out


def short_name(title: str) -> str:
    """The work a card's title names, without its model and the tags of the older form."""
    return window_names.work_of(title) or (title or "").strip()


def _key(prompt: str, title: str) -> str:
    """依頼の鎖の鍵 = hand-off 文の掲示板の request id、 無ければ仕事の名前。"""
    m = REQUEST.search(prompt or "")
    return ("request:" + m.group(1)) if m else ("name:" + short_name(title))


def _app_started_ids(task_ids: set[str], since: float, until: float | None = None) -> set[str]:
    """app の記録で、 card から起きた session (spawnedFrom.taskId) の task id。 until (epoch 秒) があれば、
    その時刻までにできた session だけ (過去の turn を流し直すときに、 その時点で押されていたかを見る)。"""
    if not task_ids:
        return set()
    base = os.environ.get("CLAUDE_DESKTOP_SESSIONS_DIR") or os.path.expanduser(
        "~/Library/Application Support/Claude/claude-code-sessions")
    found: set[str] = set()
    try:
        paths = glob.glob(os.path.join(base, "*", "*", "local_*.json"))
    except Exception:
        return found
    for p in paths:
        try:
            if os.path.getmtime(p) < since - 120:
                continue
            with open(p, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError:
            continue
        # 起こした側の記録に積まれた「The user started your proposal task_…」 (次の turn に届く前の知らせ)。 起きた
        # session を本人が消すと spawnedFrom の記録も消えるので、 こちらでしか押されたと分からない (実測)。 時刻を
        # 持たないので、 流し直し (until あり) では使わない
        if until is None and "started your proposal" in raw:
            found |= {m.group(1) for m in STARTED.finditer(raw) if m.group(1) in task_ids}
        if "taskId" not in raw:
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        sf = d.get("spawnedFrom") if isinstance(d, dict) else None
        tid = sf.get("taskId") if isinstance(sf, dict) else None
        if tid in task_ids:
            made = d.get("createdAt") if isinstance(d.get("createdAt"), (int, float)) else 0
            if until is None or (made and made / 1000.0 <= until):
                found.add(tid)
    return found


TAKEN_KINDS = {"claim", "submit", "accept", "abandoned", "done"}


def _board_roots() -> list[str]:
    env = os.environ.get("PENDING_CARDS_BOARD_ROOTS")
    if env is not None:
        return [r for r in env.split(":") if r]
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
    return glob.glob(os.path.join(base, "*")) + glob.glob(os.path.join(base, "*", "board"))


def _board_taken_ids(request_ids: set[str], until: float | None = None) -> set[str]:
    """掲示板で引き受け済みの request id (until があればその時刻までの event だけを見る)。"""
    taken: set[str] = set()
    for rid in request_ids:
        threads = set()
        for r in _board_roots():
            for f in glob.glob(os.path.join(r, "events", "*", "*", f"*--{rid}.json")):
                threads.add(os.path.dirname(f))
        last = None
        for t in threads:
            for f in glob.glob(os.path.join(t, "*.json")):
                try:
                    with open(f, encoding="utf-8") as fh:
                        d = json.load(fh)
                except (OSError, ValueError):
                    continue
                if not isinstance(d, dict) or d.get("request_id") != rid:
                    continue
                k = d.get("kind")
                if k not in TAKEN_KINDS and k != "release":
                    continue
                at = _ts({"timestamp": d.get("created_at")})
                if until is not None and at and at > until:
                    continue
                if last is None or at >= last[0]:
                    last = (at, k)
        if last and last[1] in TAKEN_KINDS:
            taken.add(rid)
    return taken


def cards(entries: list[dict], now: float | None = None, use_app_records: bool = True,
          app_until: float | None = None) -> list[dict]:
    """この session の card の一覧。 各要素 = {task_id, title, name, ts, row, request_id, input, key, status,
    pressed (本人が押した・起こした = 掲示板の引き受けは含まない), withdrawn_row}。
    status = pending / started / withdrawn / closed (本人が閉じた・app に card が無い) / edited (本人が文を編集した) /
    expired (started は掲示板の引き受けを含む)。"""
    now = time.time() if now is None else now
    uses: dict[str, tuple[str, dict]] = {}
    found: dict[str, dict] = {}
    started: set[str] = set()
    withdrawn: dict[str, int] = {}
    closed: set[str] = set()
    app_expired: set[str] = set()
    edited: set[str] = set()
    reasons: dict[str, str] = {}
    direct: list[tuple[int, str]] = []
    for i, e in enumerate(entries):
        if e.get("type") == "assistant":
            for b in _blocks(e):
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    name = str(b.get("name") or "")
                    uses[str(b.get("id"))] = (name, b.get("input") if isinstance(b.get("input"), dict) else {})
            continue
        if e.get("type") != "user":
            continue
        results = [b for b in _blocks(e) if isinstance(b, dict) and b.get("type") == "tool_result"]
        for b in results:
            name, inp = uses.get(str(b.get("tool_use_id")), ("", {}))
            text = _result_text(b)
            if name.endswith(SESSION_TOOLS):
                m = PROPOSED.search(text)
                if m and m.group("tid") not in found:
                    rq = REQUEST.search(str(inp.get("prompt") or ""))
                    title = m.group("title")
                    rid = rq.group(1) if rq else None
                    found[m.group("tid")] = {"task_id": m.group("tid"), "title": title, "name": short_name(title),
                                             "ts": _ts(e), "row": i, "request_id": rid, "input": dict(inp),
                                             "key": _key(str(inp.get("prompt") or ""), title)}
                pid = inp.get("proposal_id")
                if pid and not b.get("is_error") and "error" not in text[:200].lower():
                    started.add(str(pid))
                elif not pid and not b.get("is_error") and text.lstrip().startswith(STARTED_REPLY):
                    direct.append((i, _key(str(inp.get("prompt") or ""), str(inp.get("title") or ""))))
            elif name.endswith(DISMISS_TOOLS):
                tid = str(inp.get("task_id") or "")
                reasons[tid] = str(inp.get("reason") or "")
                kind = stamp_kind(e) if len(results) == 1 and TASK_ID.fullmatch(tid) else ""
                if kind:   # 構造化した結果を先に読み、 文はもう無い側の期限切れの区別にだけ使う
                    if kind == "withdrawn":
                        withdrawn.setdefault(tid, i)
                    elif kind == "started":
                        started.add(tid)
                    elif dismiss_kind(text) == "expired":
                        app_expired.add(tid)
                    else:
                        closed.add(tid)
                    continue
                for m in WITHDRAWN.finditer(text):
                    withdrawn.setdefault(m.group(1), i)
                started.update(_ids(ALREADY_STARTED, text))
                closed.update(_ids(ALREADY_DISMISSED, text) + _ids(NOT_FOUND, text))
                app_expired.update(_ids(APP_EXPIRED, text))
                edited.update(_ids(EDITED, text))
        for m in STARTED.finditer(_text_of(e)):
            started.add(m.group(1))
    if use_app_records:
        open_ids = {t for t in found
                    if t not in started and t not in withdrawn and t not in closed and t not in app_expired}
        if open_ids:
            since = min(found[t]["ts"] for t in open_ids) or 0.0
            started |= _app_started_ids(open_ids, since, app_until)
    board_done: set[str] = set()
    if use_app_records:
        rids = {c["request_id"] for t, c in found.items()
                if c["request_id"] and t not in started
                # 取り下げて箱の答えを待つ仕事も、 別の窓が引き受けたら聞かない (わざと取り下げたもの・7 日を過ぎたものは引かない)
                and not (t in withdrawn and (SKIP_MARK in reasons.get(t, "") or (c["ts"] and now - c["ts"] > EXPIRE_SECONDS)))}
        if rids:
            taken = _board_taken_ids(rids, app_until)
            board_done = {t for t, c in found.items() if c["request_id"] in taken}
    out = []
    for tid, c in found.items():
        c["pressed"] = tid in started
        c["withdrawn_row"] = withdrawn.get(tid)
        c["withdraw_reason"] = reasons.get(tid, "")
        c["direct_start"] = any(r > c["row"] and k == c["key"] for r, k in direct)
        if tid in started or tid in board_done or c["direct_start"]:
            c["status"] = "started"
        elif tid in withdrawn:
            c["status"] = "withdrawn"
        elif tid in closed:
            c["status"] = "closed"
        elif tid in app_expired or (c["ts"] and now - c["ts"] > EXPIRE_SECONDS):
            c["status"] = "expired"
        elif tid in edited:
            c["status"] = "edited"
        else:
            c["status"] = "pending"
        out.append(c)
    out.sort(key=lambda c: c["row"])
    return out


def _last_box(entries: list[dict], lo: int, hi: int) -> dict:
    """行 lo から hi の手前までで最後の締めの箱 (wrap_up) の入力 (無ければ {})。"""
    for i in range(hi - 1, max(lo, 0) - 1, -1):
        e = entries[i]
        if e.get("type") != "assistant":
            continue
        for b in reversed(_blocks(e)):
            if isinstance(b, dict) and b.get("type") == "tool_use" and str(b.get("name") or "").endswith(BOX_TOOLS):
                return b.get("input") if isinstance(b.get("input"), dict) else {}
    return {}


def _last_ask(entries: list[dict], row: int) -> str:
    """行 row の前の最後の箱の問い (箱が無い・問いが無いなら "")。"""
    return str(_last_box(entries, 0, row).get("ask") or "")


def asks_about(ask: str, names: list[str], every: bool = False) -> bool:
    """箱の問いが、 card の件 (「待っている仕事」・card の語・仕事の名前) を起こすかを聞いているか。 every = 名前で聞くなら
    全部の仕事の名前を含むこと。"""
    if not ask or not ASK_VERB.search(ask):
        return False
    if ASK_GENERIC.search(ask):
        return True
    hit = [n for n in names if n and n[:12] in ask]
    return bool(hit) and (len(hit) == len(names) or not every)


def _bare(text: str) -> str:
    return re.sub(r"[\s「」『』。、，,!！?？.…・〜~]", "", text)


def _words(e: dict) -> str:
    """本人の短い答えを、 空白と句読点を除いて。"""
    return _bare(_owner_words(e))


def _declined(entries: list[dict], row: int, group: list[dict], names: list[str]) -> bool:
    """本人の発言 (row) が、 この依頼への断り・先送りか。 点呼の行への答えは「あとで」 の形だけ (箱が聞いていないときの
    「いらない」 は、 返事の中の別の問いへの答えかもしれない)。 箱がこの仕事を聞いた後なら、 断りの形を全部読む。"""
    if _owner_words(entries[row]) in LATER_WORDS:
        return _answer_covers(entries, row, group, names)
    return bool(DECLINE_WORDS.fullmatch(_words(entries[row])) and _last_ask(entries, row)
                and _answer_covers(entries, row, group, names))


def _answer_covers(entries: list[dict], row: int, group: list[dict], names: list[str]) -> bool:
    """本人の短い答え (row = 「起こして」「あとで」) が、 この依頼の card に掛かるか。 直前の箱の問いで決める: 問いの無い箱 =
    点呼の行への答えなので全部 / 別件の問い = 掛からない / 仕事の名前を挙げた問い = その仕事だけ / 「待っている仕事」 = その時に
    取り下げてあった仕事だけ (そばに在る card には掛けない) / card の語の問い = 全部。"""
    ask = _last_ask(entries, row)
    if not ask or re.search("全部|ぜんぶ", _owner_words(entries[row])):
        return _box_was_ours(entries, row, names)
    if not asks_about(ask, names):
        return False
    if short_name(group[-1]["title"])[:12] in ask:
        return True
    if "待っている仕事" in ask:
        return any(c.get("withdrawn_row") is not None and c["withdrawn_row"] < row for c in group)
    return bool(ASK_GENERIC.search(ask))


def asks_same(ask: str, names: list[str]) -> bool:
    """箱の問いが、 これらの仕事そのもの (か「待っている仕事」・card) を起こすかを聞いているか。 名前の後ろに続きがある問い
    (「〈仕事の名前〉の実装を始めますか」 = 次の段の別の問い) は当てない = 外させる判定はこちらで読む。"""
    if not ask or not ASK_VERB.search(ask):
        return False
    return bool(ASK_GENERIC.search(ask)) or any(n and re.search(re.escape(n) + r"[」』)）]?\s*を\s*(?:始め|起こ|押)", ask) for n in names)


def _box_was_ours(entries: list[dict], row: int, names: list[str]) -> bool:
    """本人の発言 (row) の前の最後の箱が、 別件を聞いていなかったか (問いが無いか、 card の件を聞いていた)。"""
    ask = _last_ask(entries, row)
    return not ask or asks_about(ask, names)


def _line_before(entries: list[dict], row: int) -> str:
    """本人の発言 (row) の直前の返事が「🃏 待っている仕事 …「起こして」 の一言で始まります」 と誘っていれば、 その行 (無ければ "")。
    箱の問いも「始めますか・起こしますか」 の形か、 本人の言葉が箱のボタンの字なら、 箱への答えなので ""。"""
    box = _last_box(entries, 0, row)
    labels = [_bare(str(a.get("label") or "")) for a in box.get("actions") or [] if isinstance(a, dict)]
    if re.search(r"(?:始め|起こし)(?:て|ます)", str(box.get("ask") or "")) or _words(entries[row]) in labels:
        return ""
    seen = False
    for e in reversed(entries[:row]):
        if e.get("type") == "assistant":
            for t in _texts(e):
                seen = True
                for line in t.splitlines():
                    if WAITING_MARK in line:
                        return line
        elif seen and e.get("type") == "user" and not _is_tool_result_row(e) and not _is_stop_feedback(e):
            break      # 直前の返事の turn の始まり
    return ""


def start_covers(entries: list[dict], row: int, group: list[dict], names: list[str]) -> bool:
    """本人の「起こして」 (row) が、 この依頼に掛かるか = 直前の箱がこの仕事を聞いていたか、 箱は別件でも、 直前の返事の
    「待っている仕事」 の行がこの仕事を名指していた。"""
    if _answer_covers(entries, row, group, names):
        return True
    c = group[-1]
    return (c.get("withdrawn_row") is not None and c["withdrawn_row"] < row
            and short_name(c["title"])[:12] in _line_before(entries, row))


def _is_start(entries: list[dict], row: int, names: list[str]) -> bool:
    """本人の発言 (row) が、 card の件を「起こして」 という答えか。 承知の短い答えは、 箱が聞いた後だけ読む。"""
    words = _words(entries[row])
    if START_WORDS.fullmatch(words):
        return _box_was_ours(entries, row, names) or bool(_line_before(entries, row))
    return bool(YES_WORDS.fullmatch(words) and asks_about(_last_ask(entries, row), names))


def _asked_again(entries: list[dict], lo: int, hi: int, name: str) -> bool:
    """行 lo から hi の手前までに、 この仕事を箱で聞いたか、 「待っている仕事」 の行で名指したか。"""
    for e in entries[lo:hi]:
        if e.get("type") == "assistant" and any(
                WAITING_MARK in line and name[:12] in line for t in _texts(e) for line in t.splitlines()):
            return True
    return any(asks_about(str(_last_box(entries, i, i + 1).get("ask") or ""), [name]) for i in range(lo, hi))


def loose_answer(entries: list[dict], group: list[dict], names: list[str], spoken: list[int]) -> tuple[int, bool] | None:
    """箱がこの仕事を聞いた後の本人の言葉のうち、 起こす・断りのどちらの形でもなく、 その後に聞き直されてもいないもの。
    → (行, もう agent に読ませたか)。 無ければ None。
    言葉は断りのことも、 別の話・問い返しのこともあり、 機械では分けられない (過去の答えを当てて確かめた)。 だから
    ANSWER_HEAD の段で 1 度だけ agent に読ませ、 その turn のうちに聞き直さなければ、 断りと数える。 読ませる前に
    turn が途切れた (本人の中断など) ときは数えず、 次の turn の終わりに読ませる。 断りと数えた仕事は、 同じ依頼の
    card を出し直しても断られたまま (「あとで」 と同じ = 最初に取り下げた card の後の言葉から見る)。"""
    rows = [c["withdrawn_row"] for c in group if c.get("withdrawn_row") is not None]
    name = short_name(group[-1]["title"])
    for o in reversed(spoken):
        if not rows or o <= rows[0]:
            return None
        if not _last_ask(entries, o) or not _answer_covers(entries, o, group, names):
            continue        # 別件の問いへの答え
        if _is_start(entries, o, names):
            return None
        told = [r for r in feedback_rows(entries, ANSWER_HEAD, o) if any(c["task_id"] in _text_of(entries[r]) for c in group)]
        end = next((s for s in starter_rows(entries) if s > told[0]), len(entries)) if told else len(entries)
        return None if _asked_again(entries, o + 1, end, name) else (o, bool(told))
    return None


def _asked_withdrawal(entries: list[dict], c: dict, flow_rows: list[int]) -> bool:
    """箱で聞くために取り下げた card か (わざと取り下げたのでなく)。"""
    reason = c.get("withdraw_reason") or ""
    if SKIP_MARK in reason:
        return False
    if ASK_MARK in reason:
        return True
    row = c.get("withdrawn_row")
    return any(r < row and c["task_id"] in _text_of(entries[r]) for r in flow_rows)


def chains(entries: list[dict], now: float | None = None, use_app_records: bool = True,
           app_until: float | None = None, cs: list[dict] | None = None) -> list[dict]:
    """同じ依頼の card を 1 本に結んだ鎖の一覧。 各要素 = {key, name, request_id, cards (出した順), latest,
    origin_ts, status, answer}。 status = started / withdrawn / waiting / closed / expired / later / edited / pending。
    answer = waiting の仕事について、 agent がまだ読んでいない本人の言葉の行 (loose_answer、 無ければ None)。"""
    now = time.time() if now is None else now
    cs = cards(entries, now, use_app_records, app_until) if cs is None else cs
    by: dict[str, list[dict]] = {}
    for c in cs:
        by.setdefault(c["key"], []).append(c)
    names = [short_name(c["title"]) for c in cs]
    spoken = owner_rows(entries)
    flow_rows = feedback_rows(entries, FLOW_HEAD)
    out = []
    for key, group in by.items():
        group.sort(key=lambda c: c["row"])
        first, latest = group[0], group[-1]
        origin = first["ts"] or 0.0
        loose = loose_answer(entries, group, names, spoken)
        if any(c["status"] == "started" for c in group):
            st = "started"
        elif latest["status"] == "withdrawn" and not _asked_withdrawal(entries, latest, flow_rows):
            st = "withdrawn"
        elif latest["status"] == "closed":
            st = "closed"
        elif latest["status"] == "expired" or (origin and now - origin > EXPIRE_SECONDS):
            st = "expired"
        elif (loose and loose[1]) or any(o > first["row"] and _declined(entries, o, group, names) for o in spoken):
            st = "later"
        elif latest["status"] == "withdrawn":
            st = "waiting"
        elif latest["status"] == "edited":
            st = "edited"
        else:
            st = "pending"
        out.append({"key": key, "name": latest["name"], "request_id": latest["request_id"], "cards": group,
                    "latest": latest, "origin_ts": origin, "status": st,
                    "answer": loose[0] if loose and st == "waiting" else None})
    out.sort(key=lambda ch: ch["latest"]["row"])
    return out


def active_chains(chs: list[dict]) -> list[dict]:
    """点呼に載せる鎖 (押されていない・取り下げていない・本人が閉じていない・7 日の内・「あとで」 と言われていない。
    本人が文を編集した card も載せる = card の上で押してもらう)。"""
    return [ch for ch in chs if ch["status"] in ("pending", "edited")]


def edited_chains(chs: list[dict]) -> list[dict]:
    """本人が文を編集した card の鎖 (取り下げも出し直しもしない。 app の返事 = card の上で押すか閉じるよう頼む)。"""
    return [ch for ch in chs if ch["status"] == "edited"]


def flow_reason(entries: list[dict], ch: dict, now: float, owners: list[int]) -> str:
    """最後の card が返事の上に流れたなら、 その理由 ("" = まだ流れていない)。 今の turn に出した card は数えない。"""
    c = ch["latest"]
    if ch["status"] != "pending" or c["row"] >= current_turn_start(entries):
        return ""
    if c["ts"] and now - c["ts"] < FLOW_MIN_SECONDS:
        return ""
    if any(o > c["row"] for o in owners):
        return "card の後に本人が話した"
    n = chars_after(entries, c["row"])
    if n >= FLOW_CHARS:
        return f"card の後に返事が {n} 字積もった"
    if c["ts"] and now - c["ts"] >= FLOW_SECONDS:
        return f"出してから {int((now - c['ts']) // 60)} 分たった"
    return ""


def chars_after(entries: list[dict], row: int) -> int:
    """行 row より後の、 本人に見える返事の字数。"""
    return sum(len(t) for e in entries[row + 1:] if e.get("type") == "assistant" for t in _texts(e))


def waiting_chains(chs: list[dict]) -> list[dict]:
    """取り下げて箱の答えを待っている鎖。"""
    return [ch for ch in chs if ch["status"] == "waiting"]


def to_withdraw(ch: dict) -> list[dict]:
    """取り下げる card (その鎖の、 押されていない・取り下げていない・期限の内の card 全部)。"""
    return [c for c in ch["cards"] if c["status"] == "pending"]


def second_worker_cards(chs: list[dict], now: float | None = None) -> list[dict]:
    """押すと同じ依頼の 2 人目になる card = 同じ鎖の card が押された後に出た押されていない card と、 同じ依頼を直接起こした
    (proposal_id を渡さずに start_session した) 後も残っている card。"""
    now = time.time() if now is None else now
    out = []
    for ch in chs:
        pressed_rows = [c["row"] for c in ch["cards"] if c.get("pressed")]
        for c in ch["cards"]:
            if c.get("pressed") or c.get("withdrawn_row") is not None:
                continue
            if not c.get("direct_start") and (not pressed_rows or c["row"] < min(pressed_rows)):
                continue
            if c.get("status") in ("closed", "expired"):
                continue    # 本人が閉じた・app に無い・期限切れ = もう押せない (取り下げを求め続けない)
            inp = c.get("input") or {}
            if OVERRIDE in (c["title"] or "") or OVERRIDE in str(inp.get("prompt") or ""):
                continue
            if c["ts"] and now - c["ts"] > EXPIRE_SECONDS:
                continue
            out.append(c)
    return out


def feedback_rows(entries: list[dict], head: str, since: int = -1) -> list[int]:
    """この hook の差し戻しのうち、 head の段を持つ行。"""
    return [i for i, e in enumerate(entries) if i > since and _is_stop_feedback(e) and head in _text_of(e)]


def said_start(entries: list[dict], names: list[str], owners: list[int]) -> int | None:
    """今の turn に本人が「起こして」 と答えた行 (card の件への答えと読めるものだけ)。 無ければ None。"""
    start = current_turn_start(entries)
    return next((o for o in reversed(owners) if o >= start and _is_start(entries, o, names)), None)


def refused_tries(entries: list[dict], ch: dict, since: int) -> int:
    """行 since より後に、 この依頼を起こそう・card を出そうとして、 どちらも出なかった回数 (app か hook が断った)。"""
    ids = {c["task_id"] for c in ch["cards"]}
    tried: set[str] = set()
    n = 0
    for e in entries[since + 1:]:
        for b in _blocks(e):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and str(b.get("name") or "").endswith(SESSION_TOOLS):
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                if inp.get("proposal_id") in ids or (not inp.get("proposal_id") and ch["key"] == _key(
                        str(inp.get("prompt") or ""), str(inp.get("title") or ""))):
                    tried.add(str(b.get("id")))
            elif b.get("type") == "tool_result" and str(b.get("tool_use_id")) in tried:
                text = _result_text(b)
                if not PROPOSED.search(text) and not text.lstrip().startswith(STARTED_REPLY):
                    n += 1
    return n


def just_refused(entries: list[dict], ch: dict, now: float) -> bool:
    """「起こして」 と答えた仕事を起こそうとして断られてから、 FLOW_SECONDS たっていないか (直後に同じ問いを出さない)。"""
    row = ch["latest"].get("withdrawn_row")
    if row is None:
        return False
    late = [i for i, e in enumerate(entries) if i > row and _ts(e) and now - _ts(e) < FLOW_SECONDS]
    return bool(late) and refused_tries(entries, ch, late[0] - 1) > 0


def box_ask(entries: list[dict]) -> str:
    """今の turn の最後の締めの箱の問い (箱が無い・問いが無いなら "")。"""
    return str(_last_box(entries, current_turn_start(entries), len(entries)).get("ask") or "")


def pending_request_ids(entries: list[dict], now: float | None = None, use_app_records: bool = True) -> set[str]:
    """押されていない card と、 取り下げて箱の答えを待っている card の hand-off 文が名指す掲示板の request id (起こす手配は
    本人の答えを待っている = 見張りが拾い直さない依頼)。"""
    cs = cards(entries, now, use_app_records)
    ids = {c["request_id"] for c in cs if c["status"] in ("pending", "edited")}
    ids |= {ch["request_id"] for ch in waiting_chains(chains(entries, now, use_app_records, cs=cs))}
    return {r for r in ids if r}


def request_thread(rid: str) -> str | None:
    """掲示板の request id → その依頼の「project/thread」 (request の event の file の在り処から)。 無ければ None。"""
    for r in _board_roots():
        for f in glob.glob(os.path.join(r, "events", "*", "*", f"*--{rid}.json")):
            thread_dir = os.path.dirname(f)
            return os.path.basename(os.path.dirname(thread_dir)) + "/" + os.path.basename(thread_dir)
    return None


def pending_threads(entries: list[dict], now: float | None = None, use_app_records: bool = True) -> set[str]:
    """押されていない card の依頼の「project/thread」 (turn の終わりの検査が 📮 の行として問い直さない thread)。"""
    out = set()
    for rid in pending_request_ids(entries, now, use_app_records):
        t = request_thread(rid)
        if t:
            out.add(t)
    return out


def rollcall_line(near: list[dict]) -> str:
    """まだ流れていない card の点呼の 1 行 (起こす方法は「押す」 だけ)。"""
    tail = "押すと始まります" if len(near) == 1 else "押すか「全部起こして」 で始まります"
    return f"{ROLLCALL_MARK} {len(near)} 枚: {'・'.join(ch['name'] for ch in near)} — {tail}"


def waiting_line(waiting: list[dict]) -> str:
    """箱の問いが別件で埋まった turn に、 返事の終わりに書く 1 行 (箱で聞ける turn には書かない = 聞く所は 1 か所)。"""
    return f"{WAITING_MARK} {len(waiting)} 件: {'・'.join(ch['name'] for ch in waiting)} — 「起こして」 の一言で始まります"


def waiting_ask(waiting: list[dict]) -> str:
    """箱の問い (wrap_up の ask は 100 字まで)。"""
    if len(waiting) == 1:
        return f"{waiting[0]['name'][:90]}を始めますか？"
    ask = f"待っている仕事 {len(waiting)} 件 ({'・'.join(ch['name'] for ch in waiting)}) を始めますか？"
    return ask if len(ask) <= 100 else f"待っている仕事 {len(waiting)} 件を始めますか？"


def has_rollcall(text: str, n: int, mark: str = ROLLCALL_MARK, unit: str = "枚") -> bool:
    for line in (text or "").splitlines():
        if mark in line and re.search(rf"(?<!\d){n}\s*{unit}", line):
            return True
    return False


def find_transcript(session_id: str) -> str | None:
    """session の id (全体か頭 8 字以上) から会話記録の file を探す (~/.claude と ~/.claude-* の projects の下)。"""
    sid = (session_id or "").strip()
    if len(sid) < 8 or not re.fullmatch(r"[0-9a-f-]+", sid):
        return None
    home = os.path.expanduser("~")
    roots = [os.path.join(home, ".claude", "projects")] + glob.glob(os.path.join(home, ".claude-*", "projects"))
    hits = []
    for r in roots:
        hits += glob.glob(os.path.join(r, "*", sid + "*.jsonl"))
    return max(hits, key=os.path.getmtime) if hits else None


def load_entries(path: str) -> list[dict]:
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict):
                    out.append(e)
    except OSError:
        return []
    return out
