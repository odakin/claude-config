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
    print("selftest:", "PASS" if not fails else f"{len(fails)} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    print(__doc__)
