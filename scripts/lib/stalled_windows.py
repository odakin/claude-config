#!/usr/bin/env python3
"""stalled_windows.py — 通信が切れて turn が終わったままの窓 (自分の子と自分) を、 回線が戻った後に見つける (child-wrap-check.py の --stalled / --wait-stalled の本体。 読むだけ)。

Why (実測): API に届かずに turn が切れた窓は、 回線が戻っても自分では動き出さない。 だれかが 1 行送るまで止まっている。
  窓の外で動いている背景の Bash は回線が切れても生き続け、 その終わりは窓の新しい turn を始める = 親がこの見張りを
  背景で回しておけば、 子の窓も、 親の窓自身も、 回線が戻った後に動き出す。

止まりの種類は文言でなく記録の構造で分ける (会話記録の `isApiErrorMessage` の行):
  - 通信の切れ (起こす) = error が server_error、 状態番号が無い、 stop_reason が refusal でない、 文が接続の誤りの形 (NET_TEXT)
  - 利用の上限 (rate_limit)・安全の断り (refusal / invalid_request)・ログイン切れ (authentication_failed) = 起こさない。
    人が決める。 続きを送ると、 断られた中身をもう 1 度流す・別の窓の枠を使う形になる
  - サーバ側の誤り (5xx・529) = 起こさない (待てば戻る形だが、 混んでいる時に全部の窓を一度に起こさない)
  - 知らない形 = 起こさない

起こすのは、 窓の最後の会話の行がその誤りで、 turn の途中でなく (registry の status)、 止まって GRACE_S 秒たち、 回線の照会が
続けて 2 回通ったときだけ。 同じ窓の同じ止まりは 2 回まで (2 回目は AGAIN_S 秒の後 = 送っても動かなかった)。
照会 = API の host への TCP の接続だけ (中身は送らない)。
同じ 1 本の見張りに、 呼ぶ側が別の知らせ (頼んだ締めの終わり など) を足せる (wait の also。 回線の照会を待たずに起こし、 1 回だけ言う)。
1 つの窓の見張りは 1 本 = 動いている見張りの pid を記録の隣に置き、 2 本目は始めない (running)。

だれの番か (move_of、 起こさない参考の行): 掲示板の依頼を持ったまま止まった窓に、 何を待っていて・だれが・どの 1 手で動くかを
  上から先に当たった 1 つだけ付ける。 待つのが正しいもの (本人の答え待ち・検収中・自分の試験が背景で動いている・先の依頼が
  まだ済んでいない) には行を出さない。 掲示板の状態から読めない待ちは、 担当が依頼の thread に書く 1 行から読む:
    待ち: 依頼 <request id> — 来たら <次にすること>     (先の依頼が受け取られるか取り下げられたら行が出る)
    work-moved-to: <request id>                          (この依頼の仕事を移した印。 何段でもたどり、 最後の段が受け取られたら行が出る)
  文の読み取りが入るので外れることがある = 窓を起こす側には使わず、 当たりを数えてから決める (observe)。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

NET_TEXT = re.compile(r"ENOTFOUND|ECONN(?:RESET|REFUSED|ABORTED)|ETIMEDOUT|EHOSTUNREACH|ENETUNREACH|ENETDOWN|EAI_AGAIN|EPIPE"
                      r"|mid-(?:response|stream)|response stopped arriving|computer was asleep|went to sleep|Request timed out"
                      r"|Connection (?:dropped|lost|closed|refused)|Unable to connect")
TAIL = 512 * 1024  # bytes read from the end first (one transcript can exceed 100 MB); doubled until a conversation row is found
TAIL_MAX = 32 * 1024 * 1024
GRACE_S = 90  # the app may retry by itself right after the error
AGAIN_S = 600
MAX_TELLS = 2
PROBE = ("api.anthropic.com", 443)
STATE_DIR = "~/.claude/state/stalled-windows"
RESUME_TEXT = "通信で切れました。 今の状態を読み直して、 続きから進めてください。"


def epoch(ts: str) -> float:
    try:
        return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def kind_of(entry: dict) -> str:
    """'' = not an API error row; else net / limit / refusal / auth / server / other."""
    if not entry.get("isApiErrorMessage"):
        return ""
    msg = entry.get("message") if isinstance(entry.get("message"), dict) else {}
    err, stop = str(entry.get("error") or ""), str(msg.get("stop_reason") or "")
    body = msg.get("content")
    text = body if isinstance(body, str) else " ".join(
        str(b.get("text") or "") for b in body or [] if isinstance(b, dict))
    if stop == "refusal" or err == "invalid_request":
        return "refusal"
    if err == "rate_limit":
        return "limit"
    if err == "authentication_failed":
        return "auth"
    if err == "server_error":
        if entry.get("apiErrorStatus"):
            return "server"
        return "net" if NET_TEXT.search(text) else "other"
    return "other"


def last_row(path: str) -> dict | None:
    """The last conversation row (user / assistant, main thread) of a transcript, read from its end."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    span = TAIL
    while True:
        start = max(0, size - span)
        try:
            with open(path, "rb") as fh:
                fh.seek(start)
                lines = fh.read(size - start).split(b"\n")
        except OSError:
            return None
        if start:
            lines = lines[1:]  # cut in the middle
        for raw in reversed(lines):
            if b'"user"' not in raw and b'"assistant"' not in raw:
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("type") in ("user", "assistant") and not e.get("isSidechain"):
                return e
        if not start or span >= TAIL_MAX:
            return None
        span *= 2


def stop_of(path: str) -> dict | None:
    """{kind, at} when the window's last conversation row is an API error; else None."""
    e = last_row(path) if path else None
    k = kind_of(e) if e else ""
    return {"kind": k, "at": epoch(e.get("timestamp") or "")} if k else None


REQ_ID = r"\d{8}T\d{6}Z-[a-z]+-[0-9a-f]{6}"
MOVED = re.compile(r"work-moved-to:\s*(" + REQ_ID + ")")
WAITS = re.compile(r"^\s*待ち:[^\n]*?(" + REQ_ID + ")", re.M)
IDLE_S = 600    # a window is asked about after this many seconds without a turn
ASK_IDLE_S = 300  # ... and after this many when its reply waits for the person (the question may not be out yet)
PICKUP_S = 600  # a submission nobody has marked as picked up after this
CLOSED_KINDS = ("accept", "abandoned")


def last_say(path: str) -> tuple[str, float]:
    """(the last reply's text, the time of the last conversation row) of a transcript, read from its end."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 4 * TAIL))
            lines = fh.read().split(b"\n")
    except OSError:
        return "", 0.0
    at = 0.0
    for raw in reversed(lines):
        if b'"user"' not in raw and b'"assistant"' not in raw:
            continue
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") not in ("user", "assistant") or e.get("isSidechain"):
            continue
        at = at or epoch(e.get("timestamp") or "")
        body = (e.get("message") or {}).get("content") if e["type"] == "assistant" else None
        text = " ".join(str(b.get("text") or "") for b in body or [] if isinstance(b, dict) and b.get("type") == "text")
        if text.strip():
            return text, at
    return "", at


def request_state(events: list[dict]) -> dict:
    """One request's events in order → {st: 未引受 / 作業 / 提出 / 相談 / 手放し / 閉, at, picked (the reviewer's pickup mark),
    accepted, waits (the request named by the last 待ち: line of this state), moved}."""
    out = {"st": "未引受", "at": 0.0, "picked": False, "accepted": False, "waits": "", "moved": ""}
    for e in sorted(events, key=lambda x: str(x.get("created_at") or "")):
        k, at, text = e.get("kind"), epoch(e.get("created_at") or ""), str(e.get("summary") or "")
        if k in ("claim", "revise") or (k == "update" and out["st"] == "相談"):
            out.update(st="作業", at=at, picked=False, waits="", accepted=False)
        elif k == "submit":
            out.update(st="提出", at=at, picked=False, waits="")
        elif k == "blocker":
            out.update(st="相談", at=at)
        elif k == "release":
            out.update(st="手放し", at=at)
        elif k in CLOSED_KINDS:
            out.update(st="閉", at=at, accepted=k == "accept")
        elif k == "note":
            if "引き受けた" in text[:12]:
                out["picked"] = True
            for rx, key in ((WAITS, "waits"), (MOVED, "moved")):
                m = rx.search(text)
                if m:
                    out[key] = m.group(1)
    return out


def final_of(rid: str, states: dict[str, dict]) -> str:
    """The request the work of `rid` ended up in, following work-moved-to over every step ('' = not moved)."""
    seen, cur = {rid}, rid
    while states.get(cur, {}).get("moved") and states[cur]["moved"] not in seen:
        cur = states[cur]["moved"]
        seen.add(cur)
    return cur if cur != rid else ""


def moved_move(rid: str, st: str, end: str) -> tuple[str, str]:
    """(who, the move) to settle a request whose work was accepted under another one, in the order the board needs."""
    if st == "相談":
        return "検収役", f"相談に「{end} で済んだ」 と update で答え、 その後に依頼元が取り下げる (依頼 {rid})"
    if st == "提出":
        return "検収係", f"提出を正式に受け取るか差し戻す (依頼 {rid})"
    if st == "作業":
        return "依頼元", f"残りが無いのを確かめ、 担当に手放してもらって取り下げる (依頼 {rid})"
    return "依頼元", f"残りが無いのを確かめて取り下げる (依頼 {rid})"


def move_of(held: list[str], states: dict[str, dict], asks: dict[str, dict], say: str, stopped: float, now: float,
            busy_tasks: bool, owner_words: list[str]) -> tuple[str, str, str] | None:
    """(what it waits for, who can release it, the one move) for an idle window that holds board requests; None = waiting is
    right, or nothing to say. `asks` = per request {open, answered_at, sent} of the questions put to the person."""
    if now - stopped < ASK_IDLE_S or busy_tasks:
        return None
    live = [(r, states[r]) for r in held if states.get(r, {}).get("st") in ("作業", "提出", "相談")]
    wants_person = bool(owner_words) and bool(re.search(
        "(?:" + "|".join(map(re.escape, owner_words)) + ")(?:さん)?[がのに][^。\n]{0,24}(?:答え|返事|承認|判断|見せ|聞)", say[-900:]))
    if now - stopped < IDLE_S and not wants_person:
        return None
    for rid, s in live:
        end = final_of(rid, states)
        if end and states.get(end, {}).get("accepted"):
            return (f"仕事は {end} に移って受け取り済み", *moved_move(rid, s["st"], end))
    for rid, s in live:
        if s["st"] == "相談":
            return "相談に答えが無い", "検収役", f"update で答える (依頼 {rid})"
    for rid, s in live:
        q = asks.get(rid) or {}
        if q.get("open"):
            return None  # the person's turn: the question is out
        if q.get("answered_at") and not q.get("sent"):
            return "答えが出たのに届いていない", "指揮役", f"答えをそのまま note と SendMessage で送る (依頼 {rid})"
    for rid, s in live:
        # an answer from before the last reply settled an earlier question, not the one this reply waits for (measured)
        if wants_person and epoch((asks.get(rid) or {}).get("answered_at") or "") <= stopped:
            return "本人の答えが要るのに、 問いが台帳に無い", "指揮役", f"問いを出す (依頼 {rid})"
        if s["st"] == "提出":
            if not s["picked"] and now - s["at"] >= PICKUP_S:
                return "提出に引き受けの印が無い", "検収係", f"検収所へ 1 行 (依頼 {rid})"
            return None
    for rid, s in live:
        if s["waits"]:
            first = states.get(s["waits"])
            if first and first["st"] == "閉":
                return f"待っていた依頼 {s['waits']} は済んだ", "指揮役", f"続きを頼む 1 行 (依頼 {rid})"
            return None
        return ("引き受けたまま、 提出も問いも背景の作業も無い", "指揮役",
                f"「待つ相手を 1 行、 無ければ提出か手放し」 と送る (依頼 {rid})")
    return None


def network_up(target: tuple[str, int] | None = None, timeout: float = 3.0) -> bool:
    spec = os.environ.get("STALLED_WINDOWS_PROBE") or ""
    if target is None and ":" in spec:
        host, _, port = spec.rpartition(":")
        target = (host, int(port))
    try:
        with socket.create_connection(target or PROBE, timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def stalled(windows: list[dict], now: float | None = None) -> list[dict]:
    """The windows stopped by a lost connection: windows = [{local, cli, title, path, status, me}]."""
    now = time.time() if now is None else now
    out = []
    for w in windows:
        if w.get("status") in ("busy", "waiting"):
            continue  # mid-turn
        s = stop_of(w.get("path") or "")
        if s and s["kind"] == "net" and s["at"] and now - s["at"] >= GRACE_S:
            out.append(dict(w, at=s["at"], minutes=int((now - s["at"]) // 60)))
    return out


class Told:
    """What this watcher already said: one window's one stop is raised at most MAX_TELLS times, AGAIN_S apart."""

    def __init__(self, owner: str, root: str | None = None):
        base = os.path.expanduser(root or os.environ.get("STALLED_WINDOWS_STATE_DIR") or STATE_DIR)
        self.path = os.path.join(base, re.sub(r"[^\w-]", "", owner) + ".json")
        try:
            with open(self.path, encoding="utf-8") as fh:
                d = json.load(fh)
            self.said = {str(k): [float(x) for x in v] for k, v in d.items()} if isinstance(d, dict) else {}
        except (OSError, ValueError, TypeError, AttributeError):
            self.said = {}

    @staticmethod
    def key(row: dict) -> str:
        return (row["what"] + ":" if row.get("what") else "") + f"{row['cli']}@{int(row['at'])}"

    def due(self, row: dict, now: float) -> bool:
        said = self.said.get(self.key(row), [])
        return not said or (not row.get("what") and len(said) < MAX_TELLS and now - said[-1] >= AGAIN_S)

    def mark(self, rows: list[dict], now: float) -> None:
        for r in rows:
            self.said.setdefault(self.key(r), []).append(now)
        keep = {k: v for k, v in self.said.items() if v and now - v[-1] < 14 * 86400}
        self.said = keep
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path))
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(keep, fh)
            os.replace(tmp, self.path)
        except OSError:
            pass  # at worst the same line comes once more


def _pid_file(owner: str) -> str:
    return Told(owner).path[:-len(".json")] + ".pid"


def running(owner: str) -> int:
    """The pid of the window's own watch when one is alive, else 0."""
    try:
        with open(_pid_file(owner), encoding="utf-8") as fh:
            pid = int(fh.read().strip() or 0)
        if pid <= 0 or pid == os.getpid():
            return 0
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=5).stdout
        return pid if "--wait-stalled" in cmd else 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def claim(owner: str) -> None:
    """Record this process as the window's watch."""
    try:
        os.makedirs(os.path.dirname(_pid_file(owner)), exist_ok=True)
        with open(_pid_file(owner), "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    except OSError:
        pass


def line(row: dict) -> str:
    name = "この窓" if row.get("me") else (row.get("title") or row["cli"][:8])
    move = ("この turn で続きから" if row.get("me")
            else f"SendMessage (to = `{row.get('local') or row['cli']}`)「{RESUME_TEXT}」")
    return f"⏸ {name} {row['minutes']} 分 | 通信で turn が切れた (回線は戻っている) | 外せる人 = この窓 | {move}"


def wait(list_windows, owner: str, max_minutes: float, interval: float = 30.0, probe=network_up,
         clock=time.time, sleep=time.sleep, also=None) -> tuple[int, list[dict]]:
    """Block until a window stopped by a lost connection can be resumed, or `also(windows)` gives a row of its own kind
    ({what, cli, at, …}, said once, no network check); (0, rows) or (3, []) on time-out."""
    told, deadline, up = Told(owner), clock() + max_minutes * 60, 0
    while True:
        now = clock()
        windows = list_windows()
        more = [r for r in (also(windows) if also else []) if told.due(r, now)]
        if more:
            told.mark(more, now)
            return 0, more
        rows = [r for r in stalled(windows, now) if told.due(r, now)]
        up = up + 1 if rows and probe() else 0
        if rows and up >= 2:
            told.mark(rows, now)
            return 0, rows
        if now > deadline:
            return 3, []
        sleep(interval)


def selftest() -> int:
    fails: list[str] = []

    def ok(label: str, cond: bool) -> None:
        print(("ok: " if cond else "NG: ") + label)
        if not cond:
            fails.append(label)

    def err(text: str, error: str = "server_error", stop: str = "stop_sequence", at: str = "2030-01-01T00:00:00.000Z", **kw) -> dict:
        return dict({"type": "assistant", "timestamp": at, "isApiErrorMessage": True, "error": error, "isSidechain": False,
                     "message": {"role": "assistant", "stop_reason": stop, "content": [{"type": "text", "text": text}]}}, **kw)

    net = [err("API Error: Can't reach the API server — check your internet or DNS (ENOTFOUND)"),
           err("API Error: Connection dropped (ECONNRESET). A VPN, firewall, or security software can cause this."),
           err("API Error: Connection refused — a firewall or proxy may be blocking it (ECONNREFUSED)"),
           err("API Error: Connection lost mid-response. The response above may be incomplete."),
           err("API Error: Your computer went to sleep mid-response.", stop="tool_use"),
           err("Request timed out")]
    ok("接続の誤り 6 形は通信の切れ", all(kind_of(e) == "net" for e in net))
    ok("foil: 利用の上限は起こさない", kind_of(err("You've hit your weekly limit", "rate_limit", apiErrorStatus=429)) == "limit")
    ok("foil: 安全の断りは起こさない (接続の語が混ざっていても)",
       kind_of(err("API Error: safeguards flagged this message (ECONNRESET)", "invalid_request", "refusal")) == "refusal")
    ok("foil: 断りの stop_reason だけでも断り", kind_of(err("API Error: ECONNRESET", stop="refusal")) == "refusal")
    ok("foil: ログイン切れは起こさない", kind_of(err("Not logged in", "authentication_failed")) == "auth")
    ok("foil: サーバ側の誤りは起こさない", kind_of(err("API Error: 529 Overloaded. mid-response", apiErrorStatus=529)) == "server")
    ok("foil: 知らない形は起こさない", kind_of(err("API Error: something new")) == "other")
    ok("foil: ふつうの返事に誤りの語が在っても数えない",
       kind_of({"type": "assistant", "message": {"content": [{"type": "text", "text": "ECONNRESET を調べた"}]}}) == "")

    with tempfile.TemporaryDirectory() as td:
        def put(name: str, rows: list[dict], pad: int = 0) -> str:
            p = os.path.join(td, name)
            with open(p, "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                for _ in range(pad):
                    fh.write(json.dumps({"type": "queue-operation", "x": "y" * 1000}) + "\n")
            return p

        t0 = epoch("2030-01-01T00:00:00.000Z")
        talk = {"type": "user", "timestamp": "2030-01-01T00:05:00.000Z", "message": {"content": "続けて"}}
        w = {"local": "local_a", "cli": "aaaaaaaa-1", "title": "窓 A", "status": "idle", "path": put("a", [net[0]])}
        ok("最後の行が通信の切れなら止まっている", [r["minutes"] for r in stalled([w], t0 + 600)] == [10])
        ok("foil: 止まってすぐは数えない (app が自分でやり直す間)", stalled([w], t0 + 30) == [])
        ok("foil: turn の途中は数えない", stalled([dict(w, status="busy")], t0 + 600) == [])
        ok("foil: 誤りの後に発言が来ていれば数えない", stalled([dict(w, path=put("b", [net[0], talk]))], t0 + 600) == [])
        ok("誤りの後の会話でない行 (窓の状態の記録) は飛ばす",
           len(stalled([dict(w, path=put("c", [net[0]], pad=900))], t0 + 600)) == 1)
        ok("foil: 子の agent の誤りは窓の止まりでない",
           stalled([dict(w, path=put("d", [talk, dict(net[0], isSidechain=True)]))], t0 + 600) == [])
        ok("foil: 会話記録が無くても落ちない", stalled([dict(w, path=os.path.join(td, "none"))], t0 + 600) == [])

        saved = os.environ.get("STALLED_WINDOWS_STATE_DIR")
        os.environ["STALLED_WINDOWS_STATE_DIR"] = os.path.join(td, "state")
        try:
            clk = [t0 + 600]

            def run(probes: list[bool], minutes: float = 5) -> tuple[int, int]:
                it, seen = iter(probes), [0]

                def probe() -> bool:
                    seen[0] += 1
                    return next(it, probes[-1])
                rc, _ = wait(lambda: [w], "me", minutes, 30, probe, lambda: clk[0], lambda s: clk.__setitem__(0, clk[0] + s))
                return rc, seen[0]
            ok("回線の照会が続けて 2 回通るまで起こさない", run([False, True, False, True, True]) == (0, 5))
            ok("foil: 同じ止まりは、 すぐには 2 度言わない", run([True], 5)[0] == 3)
            clk[0] += AGAIN_S
            ok("10 分たっても動かなければ、 もう 1 回だけ言う", run([True])[0] == 0)
            clk[0] += AGAIN_S * 3
            ok("foil: 3 回目は言わない", run([True], 5)[0] == 3)
            w2 = dict(w, path=put("a", [dict(net[0], timestamp="2030-01-02T00:00:00.000Z")]))
            clk[0] = epoch("2030-01-02T00:10:00.000Z")
            ok("新しい止まりは、 また言う",
               wait(lambda: [w2], "me", 5, 30, lambda: True, lambda: clk[0], lambda s: clk.__setitem__(0, clk[0] + s))[0] == 0)
            ok("foil: 回線が戻らなければ起こさずに終わる", run([False], 5)[0] == 3)
            wrap = {"what": "wrap", "cli": "bbbbbbbb-1", "at": t0}

            def also_run() -> tuple[int, list[dict]]:
                return wait(lambda: [], "me", 1, 30, lambda: False, lambda: clk[0],
                            lambda s: clk.__setitem__(0, clk[0] + s), also=lambda ws: [wrap])
            ok("足した知らせは、 回線の照会を待たずに起こす", also_run() == (0, [wrap]))
            clk[0] += AGAIN_S * 3
            ok("foil: 足した知らせは 1 回だけ", also_run()[0] == 3)
            ok("foil: 見張りの記録が無ければ、 回っていない", running("me") == 0)
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "--wait-stalled"])
            try:
                with open(_pid_file("me"), "w", encoding="utf-8") as fh:
                    fh.write(str(p.pid))
                ok("見張りの process が生きていれば、 回っている", running("me") == p.pid)
            finally:
                p.kill()
                p.wait()
            ok("foil: 終わった見張りの記録は、 回っていない", running("me") == 0)
            with open(_pid_file("me"), "w", encoding="utf-8") as fh:
                fh.write(str(os.getppid()))
            ok("foil: 同じ pid の別の process は見張りでない", running("me") == 0)
        finally:
            if saved is None:
                os.environ.pop("STALLED_WINDOWS_STATE_DIR", None)
            else:
                os.environ["STALLED_WINDOWS_STATE_DIR"] = saved
        ok("行に、 待っているもの・外せる人・送る文が在る",
           all(x in line(dict(w, minutes=3)) for x in ("窓 A 3 分", "外せる人", "local_a", RESUME_TEXT)))
        ok("自分の窓の行は、 送る相手でなく続きを言う", "SendMessage" not in line(dict(w, minutes=3, me=True)))

        # だれの番か: 掲示板の状態ごとの 1 手
        A, B, C = ("20300101T000001Z-claude-aaaaaa", "20300101T000002Z-claude-bbbbbb", "20300101T000003Z-claude-cccccc")

        def ev(kind: str, minute: int, text: str = "") -> dict:
            return {"kind": kind, "created_at": f"2030-01-01T00:{minute:02d}:00Z", "summary": text}

        def move(evs: dict[str, list[dict]], asks: dict | None = None, say: str = "", minute: int = 30, tasks: bool = False,
                 held: list[str] | None = None):
            st = {k: request_state(v) for k, v in evs.items()}
            return move_of(held or [A], st, asks or {}, say, t0, t0 + minute * 60, tasks, ["持ち主"])

        base = [ev("request", 0), ev("claim", 1)]
        ok("引き受けたまま何も無い → 指揮役の番", move({A: base})[1] == "指揮役" and A in move({A: base})[2])
        ok("foil: 10 分たっていなければ出さない", move({A: base}, minute=9) is None)
        ok("foil: 自分の試験が背景で動いていれば出さない", move({A: base}, tasks=True) is None)
        ok("foil: 手放した・受け取られた依頼では出さない",
           move({A: base + [ev("release", 2)]}) is None and move({A: base + [ev("submit", 2), ev("accept", 3)]}) is None)
        sub = base + [ev("submit", 5)]
        ok("提出に引き受けの印が無い → 検収係の番", move({A: sub})[1] == "検収係")
        ok("foil: 検収中の印があれば出さない", move({A: sub + [ev("note", 6, "引き受けた: 検収係が受け持つ")]}) is None)
        ok("相談に答えが無い → 検収役の番、 答えの後は担当に戻る",
           move({A: base + [ev("blocker", 3)]})[1] == "検収役"
           and move({A: base + [ev("blocker", 3), ev("update", 4)]})[1] == "指揮役")
        ask_say = "残りは持ち主さんの答えを待つ 1 件です。"
        picked = sub + [ev("note", 6, "引き受けた: 検収係が受け持つ")]
        ok("本人の答えが要るのに問いが無い → 指揮役が問いを出す", "問いを出す" in move({A: picked}, say=ask_say)[2])
        ok("問いを出す番だけは 5 分から出す", move({A: picked}, say=ask_say, minute=6) is not None and move({A: picked}, say=ask_say, minute=4) is None)
        ok("foil: 問いが出ていれば、 本人を待つだけ = 出さない", move({A: picked}, {A: {"open": True}}, ask_say) is None)
        late, early = "2030-01-01T00:20:00Z", "2029-12-31T23:00:00Z"
        ok("答えが出たのに送っていない → 指揮役の番",
           "届いていない" in move({A: picked}, {A: {"answered_at": late, "sent": False}}, ask_say)[0])
        ok("foil: 答えを送った後は、 問いの行を出さない", move({A: picked}, {A: {"answered_at": late, "sent": True}}, ask_say) is None)
        ok("前の問いの答えは、 その後の返事が待つ問いの答えでない → 問いを出す番",
           "問いを出す" in move({A: picked}, {A: {"answered_at": early, "sent": True}}, ask_say)[2])
        waits = base + [ev("note", 3, f"待ち: 依頼 {B} の候補が当たること — 来たら載せ直す")]
        ok("foil: 先の依頼がまだなら出さない", move({A: waits, B: base}) is None)
        ok("先の依頼が済んだ → 指揮役が続きを頼む", "済んだ" in move({A: waits, B: sub + [ev("accept", 9)]})[0])
        ok("待ちの行は、 次の差し戻しで消える", "何も" in "何も" and move({A: waits + [ev("submit", 4), ev("revise", 5)], B: base})[1] == "指揮役")
        moved = base + [ev("blocker", 2), ev("note", 3, f"work-moved-to: {B}")]
        hop = base + [ev("note", 3, f"work-moved-to: {C}")]
        done = sub + [ev("accept", 9)]
        ok("移した先 (2 段) が受け取られた → 先に相談に答える",
           move({A: moved, B: hop, C: done})[1] == "検収役" and C in move({A: moved, B: hop, C: done})[0])
        ok("相談に答えた後は、 依頼元が取り下げる", move({A: moved + [ev("update", 11)], B: hop, C: done})[1] == "依頼元")
        ok("移した後に提出が残っていれば、 取り下げで代えない", moved_move(A, "提出", C)[0] == "検収係")
        ok("foil: 最後の段がまだなら、 閉じろと言わない", C not in str(move({A: moved, B: hop, C: sub})))
        ok("foil: 受け取りの後に差し戻された先は、 済んだと数えない", "受け取り済み" not in str(move({A: moved, B: done + [ev("revise", 10)]})))
        ok("foil: 印が輪になっていても止まらない", final_of(A, {A: {"moved": B}, B: {"moved": A}}) == B)
        p = put("say", [{"type": "assistant", "timestamp": "2030-01-01T00:01:00Z", "message": {"content": [{"type": "text", "text": "済んだ"}]}},
                        dict(talk, timestamp="2030-01-01T00:02:00Z")])
        ok("最後の返事の文と、 最後の行の時刻を読む", last_say(p) == ("済んだ", epoch("2030-01-01T00:02:00Z")))
    print("selftest:", "PASS" if not fails else f"{len(fails)} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    print(__doc__)
