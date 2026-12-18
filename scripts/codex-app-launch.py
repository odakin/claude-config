#!/usr/bin/env python3
"""codex-app-launch.py — Codex の仕事を Codex アプリで進行が見え、 その窓から話しかけられる形で起こす (アプリを書き手にする)。

Why (実測): `codex exec` で起こした仕事は Codex アプリのどこにも出ない (状態 DB に source=exec で入り、 アプリの一覧は
対話の種類だけを出す)。 手元の共有 app-server daemon (`codex app-server daemon`、 unix socket の上の websocket で JSON-RPC)
に thread を作って turn を走らせ、 アプリに `codex://threads/<id>?hostId=local` を開かせると一覧には載るが、 走って
いる間アプリは「別のアプリで開いています」 と出して進行を出さず、 話しかけられない (書き手の lock が daemon にある。
アプリ 26.1002 では読み込みに失敗した thread は左の「最近の項目」 にも載らなかった)。 アプリが自分で共有 daemon に繋ぐ
経路 (環境変数 CODEX_APP_SERVER_USE_LOCAL_DAEMON=1) はアプリ本体にあるが、 アプリが常に設定の上書きを渡すので
この版では使われない (アプリ本体の code で確認)。
既定の形 (CLI 0.162 / アプリ 26.1002 で実測): (1) 使い捨ての app-server (`codex app-server`、 stdio の JSON 行) で
thread を作り (model・effort・cwd・sandbox・書き込み可 dir・承認を固定)、 名前を付け、 `thread/inject_items` で履歴に
起動の記録を 1 項目入れる (rollout file ができる。 model は呼ばない。 turn の無い thread は rollout が無くアプリで
開けなかった)。 process を閉じると誰も thread を持たない。 (2) 起動文を `codex queue` で予約する (誰も持たない
thread の予約は DB に残る)。 (3) アプリに開かせる → アプリが書き手として thread を開き、 予約を turn として走らせる
= 進行はアプリに出て、 その窓から話しかけられる。 固定した model・effort・書き込み可 dir・承認はアプリの turn でも
保たれた。 **network だけはアプリの既定 (~/.codex/config.toml、 既定 off) に戻る** = 掲示板の command は Codex の
許可規則で sandbox の外で走らせる (setup-codex-board-rule.py、 `--allow-board-engine`)。
**Codex の仕事はアプリで見える形で起こす** = 盲検の封じた sandbox も既定はアプリが書き手。 アプリに出ない形
(`--writer daemon`、 `--no-reveal`) は理由が要る (`--daemon-reason '<理由>'` か env CODEX_DAEMON_REASON、 無ければ起こさない)。
daemon は固定した network を保つ代わりに、 走っている間アプリで進行が見えない (進行 = TUI の `codex resume <id>`)。 daemon は
誰も見ていない idle の thread を turn の終わりから 40〜60 秒で手放す。

subcommand:
  start --cwd DIR --prompt-file FILE [--model M] [--effort E] [--sandbox MODE] [--approval POLICY] [--network]
        [--writable-root DIR]... [--name TITLE] [--host HOST] [--sealed] [--no-reveal] [--writer app|daemon]
        [--daemon-reason WHY] [--allow-board-engine BOARD_PY] [--app-project NAME] [--record FILE] [--json]
      既定 (--writer app) = 上の (1)〜(3)。 --writer daemon (理由つき) は daemon を確かめ、 無ければ
      `codex app-server daemon start`、 thread を作って最初の turn を始め、 アプリに開かせる。 --no-reveal も daemon が書き手。
      --host: この機械の名前と違えば何もせず止める (別の機械で起こす仕事を先に起こさない)。
      --sealed: 盲検の封じた sandbox 用。 書き手に依らず、 本番の前に保存しない thread (ephemeral) を同じ設定で作り、 応答の
        instructionSources (Codex が読む指示 file) に cwd の外の file があれば止める (global の ~/.codex/AGENTS.md
        だけは sandbox から切れない残余として通し、 申告する)。 検査ができないときは起こさない (入力欄に入れる経路へ落ちない)。
        アプリの turn の network はアプリの既定 (off) なので、 --network との組は止める = 文献は起動の前に sandbox に入れる。
        書き込み先は sandbox の中だけ: --writable-root と danger-full-access は止める。 workspace-write は既定で /tmp と
        $TMPDIR にも書ける (実測) ので、 /tmp と $TMPDIR を外し TMPDIR を <cwd>/scratch/tmp にする (reviewer の一時 file が
        回収に入る)。 これが効くのは daemon が書き手の turn だけ (実測: アプリの turn では /tmp と $TMPDIR に書け、 TMPDIR も
        元のまま = network と同じくアプリの既定に戻る)。 アプリの turn は sandbox の規則 4 (一時 file も scratch に) と、
        締めで worker の記録 (codex-wrap-inventory.py --section commands) を見ることで受ける = 起動の出力にそう出す。
      --allow-board-engine: 掲示板の worker 用。 その engine の worker の subcommand を sandbox の外で走らせる Codex の
        規則 (setup-codex-board-rule.py) がこの機械に無ければ入れる。
      --app-project: アプリのローカルプロジェクト NAME の下に並べる。 アプリは作業フォルダが登録フォルダと完全に同じ窓だけを
        その下に出すので、 窓は登録フォルダで起こし、 --cwd は「仕事をする dir」 として書ける場所にだけ入れる (登録フォルダ
        自体は読むだけ。 書ける場所 = --cwd と --writable-root。 lib/codex_placement.py)。 NAME の登録がこの機械に無い・
        2 つある・書ける場所が無いときは窓を作る前に止める (exit 7)。 作った窓の作業フォルダ・権限が頼んだ値と違えば起動文を
        送らない (exit 8、 窓の id は --record に残す)。 アプリが書き手のときだけ。 --sealed とは組まない (封じた sandbox は
        登録フォルダの外に置く)。
      --record: 掲示板の launch 記録 (json) に thread id・機械・時刻・書き手を書き足す。
      Codex の CLI が無い・app-server に繋がらなければ、 アプリの新規 thread の入力欄に起動文を入れて開く deep link
      (`codex://threads/new?path=…&prompt=…`、 本人が送信を押す) を出して exit 4。
  continue --thread ID --prompt-file FILE [--effort E] [--host HOST] [--no-reveal] [--writer app|daemon] [--daemon-reason WHY]
      既定 = 次の turn を予約してアプリに開かせる (アプリが走らせる)。 daemon で走らせるのは理由つきだけ。
      既存の thread に次の turn を送る (盲検の訂正版の 2 回目を同じ reviewer に返す = `codex exec resume` の代わり)。
      daemon で開いて turn を始める。 アプリが書き手として持っている thread は daemon が開けない = `codex queue` で
      予約し、 アプリが次の turn として拾う (実測)。
  rpc METHOD [PARAMS_JSON]
      daemon に JSON-RPC を 1 回送って結果を出す (起動がおかしいときに daemon の状態を読む。 例 = `rpc thread/loaded/list`
      = いま daemon が読み込んでいる thread。 実測 = 誰も見ていない idle の thread は turn の終わりから 40〜60 秒で外れ、
      `thread/unsubscribe` では外れなかった)。 型の一覧 = `codex app-server generate-json-schema --out <dir>`。
  check-self --model M [--effort E] [--folder-read-only]
      worker の 0 段目: 自分の thread ($CODEX_THREAD_ID) の model と effort を状態 DB で読む。 model は同じ系統で頼んだ版と
      同じか新しければ通す (新しい版なら ✅ に「頼まれた X より新しい Y」 の 1 行 = worker は掲示板の note に 1 回書いて続ける)。
      系統が違う (Astra と Sol の取り違え)・古い版・記録が読めない・effort が違う、 のときは exit 1。 M が系統の語だけ
      (`astra`) なら、 その系統のどの版でも通す。 版つきの id の形 (`gpt-<版>-<系統>`) でない model は完全一致だけ。
      判断 = 同じ系統の新しい版は止めずに使う (実測: 起動の後にアプリの既定が新しい版に上がり、 後の turn で完全一致の検査が止めた)。
      --folder-read-only (--app-project で起こした窓): いまの turn が窓の作業フォルダ自体に書けるなら exit 1 = 権限が付け
      直された (実測: 本人が入力欄から送った turn は承認の設定が変わった。 書ける場所は保たれた)。
  wrap-route {wrap,wrap-close} --family F --effort E [--after-turn ID [--queued]]
      実行中のターンと締めのモデルを照合し、開始・モデル付き引継ぎ・予約・保留の経路を JSON で返す。
  best-model --family F [--json]
      この機械の Codex の model の一覧 ($CODEX_HOME/models_cache.json、 アプリが更新する) で一覧に出るもの
      (visibility = list) から、 系統 F (`astra` / `sol` / …) の版が最大の id を出す (掲示板が系統の語の依頼を起こす時に引く)。
      一覧が読めない・その系統が無ければ「分からない」 と言って exit 1 (古い id を推測で返さない)。
  compose-link --cwd DIR --prompt-file FILE
      本人が押す形の deep link だけを出す (daemon を使わない)。
  --selftest

規約 = ai-collaboration board/CONTRACT.md#codex-worker-launch、 headless の codex exec を止める hook =
hooks/codex-headless-launch-check.sh。 状態 DB と socket の配置は未文書の手元の layout = 読めなければ「分からない」 を返す。
env: CODEX_CLI_PATH (CLI の path) / CODEX_HOME / CODEX_APP_LAUNCH_SOCKET (test: daemon の socket) /
     CODEX_APP_LAUNCH_HOSTNAME (test: この機械の名前) / CODEX_APP_LAUNCH_NO_OPEN=1 (test: アプリを開かない)。
"""
from __future__ import annotations

import base64
import datetime as _dt
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
try:
    import codex_threads as ct  # noqa: E402
except Exception:  # pragma: no cover - partial checkout
    ct = None
try:
    import codex_placement as cp  # noqa: E402
except Exception:  # pragma: no cover - partial checkout
    cp = None

CLIENT = {"name": "codex-app-launch", "title": "codex-app-launch", "version": "1"}
EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
RULE = "ai-collaboration/board/CONTRACT.md#codex-worker-launch"


# ---------------------------------------------------------------- websocket (stdlib, client side only)

class WS:
    """JSON-RPC over websocket on a unix socket (the daemon's control socket speaks HTTP upgrade + websocket frames)."""

    def __init__(self, path: str, timeout: float = 30.0, sock=None):
        self.s = sock or socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if sock is None:
            self.s.settimeout(timeout)
            self.s.connect(path)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            d = self.s.recv(4096)
            if not d:
                raise ConnectionError("daemon closed during the handshake")
            buf += d
        head, self.buf = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] + b" ":
            raise ConnectionError("no websocket upgrade: " + head.split(b"\r\n")[0].decode("utf-8", "replace"))
        self.n = 0
        self.notes: list[dict] = []

    def _take(self, n: int) -> bytes:
        while len(self.buf) < n:
            d = self.s.recv(65536)
            if not d:
                raise EOFError("daemon closed the connection")
            self.buf += d
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _frame(self, op: int, data: bytes) -> bytes:
        mask = os.urandom(4)
        n = len(data)
        hdr = bytes([0x80 | op])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        return hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))

    def send(self, obj: dict) -> None:
        self.s.sendall(self._frame(0x1, json.dumps(obj).encode()))

    def recv(self) -> dict:
        msg = b""
        while True:
            b0, b1 = self._take(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._take(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._take(8))[0]
            mask = self._take(4) if b1 & 0x80 else None
            data = self._take(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x9:
                self.s.sendall(self._frame(0xA, data))
                continue
            if op == 0x8:
                raise EOFError("daemon closed the connection")
            if op in (0xA,):
                continue
            msg += data
            if b0 & 0x80:
                return json.loads(msg)

    def call(self, method: str, params: dict, timeout: float = 60.0) -> dict:
        self.n += 1
        rid = self.n
        self.send({"id": rid, "method": method, "params": params})
        end = time.time() + timeout
        while time.time() < end:
            m = self.recv()
            if m.get("id") == rid and ("result" in m or "error" in m):
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message') or m['error']}")
                return m["result"]
            self.notes.append(m)
        raise TimeoutError(method)

    def close(self) -> None:
        try:
            self.s.close()
        except OSError:
            pass


class Stdio:
    """JSON-RPC with a one-shot `codex app-server` over stdio (one JSON object per line). Closing it ends the process,
    so nobody holds the threads it made (the app can then become their writer at once; the daemon keeps an idle thread
    for 40〜60 s)."""

    def __init__(self, cli: str, timeout: float = 60.0):
        self.p = subprocess.Popen([cli, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.timeout, self.n = timeout, 0
        self.lines: "list[str]" = []
        self.t = threading.Thread(target=self._pump, daemon=True)
        self.cv = threading.Condition()
        self.t.start()

    def _pump(self) -> None:
        for line in self.p.stdout:
            with self.cv:
                self.lines.append(line)
                self.cv.notify_all()
        with self.cv:
            self.lines.append("")
            self.cv.notify_all()

    def send(self, obj: dict) -> None:
        self.p.stdin.write(json.dumps(obj) + "\n")
        self.p.stdin.flush()

    def call(self, method: str, params: dict) -> dict:
        self.n += 1
        rid = self.n
        self.send({"id": rid, "method": method, "params": params})
        end = time.time() + self.timeout
        with self.cv:
            while True:
                while not self.lines:
                    if not self.cv.wait(timeout=max(0.0, end - time.time())):
                        raise TimeoutError(method)
                line = self.lines.pop(0)
                if line == "":
                    raise EOFError(f"app-server ended during {method}")
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("id") == rid and ("result" in m or "error" in m):
                    if "error" in m:
                        raise RuntimeError(f"{method}: {m['error'].get('message') or m['error']}")
                    return m["result"]

    def close(self) -> int:
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            return self.p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return self.p.wait()


def queue_message(cli: str, thread_id: str, text: str) -> tuple[bool, str]:
    """`codex queue`: the thread's writer takes it as its next turn; with no writer it waits until the thread is opened
    (measured: the app took it as a turn on opening the thread)."""
    try:
        p = subprocess.run([cli, "queue", "--thread", thread_id, "--message", text], capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL)
    except Exception as e:
        return False, str(e)
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode == 0 and "Queued message" in out, out.strip()[-400:]


def ensure_board_rule(engine: str) -> tuple[bool, str]:
    """Install the Codex rule that runs this board engine's worker subcommands outside the sandbox (an app-run thread
    has the app's sandbox, whose network is off by default), when it is missing: (current after the call, the line)."""
    tool = Path(os.environ.get("CODEX_APP_LAUNCH_BOARD_RULE_TOOL") or HERE / "setup-codex-board-rule.py")
    if not tool.is_file():
        return False, f"掲示板の許可規則の道具が無い: {tool}"
    p = subprocess.run([sys.executable, str(tool), "--install", "--engine", engine], capture_output=True, text=True,
                       timeout=60)
    return p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip()


# ---------------------------------------------------------------- machine, daemon, app

def this_host_names() -> set[str]:
    forced = os.environ.get("CODEX_APP_LAUNCH_HOSTNAME")
    names = {forced} if forced else set()
    if not forced:
        names.add(socket.gethostname())
        for args in (["scutil", "--get", "LocalHostName"], ["scutil", "--get", "ComputerName"], ["hostname", "-s"]):
            try:
                out = subprocess.run(args, capture_output=True, text=True, timeout=5).stdout.strip()
            except Exception:
                out = ""
            if out:
                names.add(out)
    return {norm_host(n) for n in names if n}


def short_host() -> str:
    """This machine's name as the board writes it (`hostname` up to the first dot)."""
    return os.environ.get("CODEX_APP_LAUNCH_HOSTNAME") or socket.gethostname().split(".")[0]


def norm_host(name: str) -> str:
    n = (name or "").strip().lower()
    for suffix in (".local", ".lan"):
        if n.endswith(suffix):
            n = n[: -len(suffix)]
    return n.split("@")[-1]


def host_mismatch(want: str | None) -> str | None:
    """None when this machine is the one named (or none was named), else the message to stop with."""
    if not want:
        return None
    here = this_host_names()
    if norm_host(want) in here:
        return None
    return (f"この仕事は {want} で起こす依頼 (この機械 = {', '.join(sorted(here))})。 ここでは起こさない: {want} の session が"
            " 掲示板の依頼を読んで起こす")


def codex_cli() -> str | None:
    if ct is not None:
        return ct.codex_binary()
    return os.environ.get("CODEX_CLI_PATH")


def daemon_socket(start: bool = True) -> str | None:
    """The shared daemon's control socket path (starts the daemon when asked and it is not running)."""
    forced = os.environ.get("CODEX_APP_LAUNCH_SOCKET")
    if forced:
        return forced
    cli = codex_cli()
    if not cli:
        return None
    if start:
        try:
            subprocess.run([cli, "app-server", "daemon", "start"], capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        except Exception:
            pass
    try:
        out = subprocess.run([cli, "app-server", "daemon", "version"], capture_output=True, text=True, timeout=30,
                             stdin=subprocess.DEVNULL).stdout
        info = json.loads(out.strip().splitlines()[-1])
    except Exception:
        return None
    path = info.get("socketPath")
    if info.get("status") != "running" or not path:
        return None
    return os.path.realpath(path)


def reveal_url(thread_id: str) -> str:
    return f"codex://threads/{thread_id}?hostId=local"


def compose_url(cwd: str, prompt: str) -> str:
    return "codex://threads/new?" + urllib.parse.urlencode({"path": cwd, "prompt": prompt}, quote_via=urllib.parse.quote)


def wake_url(thread_id: str) -> str:
    """The app's own link that makes it take a thread over and run what is queued in it, without showing the thread.
    Read from the app's code (26.1212), not documented: hand_to_app checks each time that it worked."""
    return f"codex://threads/wake/{thread_id}"


def open_in_app(url: str, quiet: bool = False) -> bool:
    if os.environ.get("CODEX_APP_LAUNCH_NO_OPEN") == "1" or sys.platform != "darwin":
        return False
    try:
        return subprocess.run(["open", *(["-g"] if quiet else []), url], capture_output=True, timeout=20).returncode == 0
    except Exception:
        return False


def app_running() -> bool:
    try:
        return bool(subprocess.run(["lsappinfo", "find", "bundleid=com.openai.codex"], capture_output=True, text=True,
                                   timeout=10).stdout.strip())
    except Exception:
        return False


WAKE_WAIT = 20.0   # seconds; the app took a window over within a few seconds (measured)


def hand_to_app(thread_id: str) -> str:
    """Make the app the writer of a thread whose next message is queued: "quiet" (it took the thread and its view stayed
    where it was), "opened" (the app was made to open the thread, which moves its view there) or "" (not handed over).
    Opening always moved the owner's view to the new window, also away from a window they were reading (measured), so the
    quiet link goes first; opening is left for an app that is not running, or that does not take the thread in time."""
    if ct is not None and app_running() and open_in_app(wake_url(thread_id), quiet=True):
        end = time.monotonic() + WAKE_WAIT
        while True:
            if thread_id in (ct.held_lock_ids() or ()):
                return "quiet"
            if time.monotonic() >= end:
                break
            time.sleep(0.5)
    return "opened" if open_in_app(reveal_url(thread_id)) else ""


HANDED = {"quiet": " (アプリに引き取らせた、 表示は動かしていない)", "opened": " (アプリに開かせた)", "": ""}


# ---------------------------------------------------------------- launch

def sealed_tmp(cwd: str) -> str:
    """The temporary directory of a sealed sandbox: inside it, so what the reviewer writes there is collected."""
    return os.path.join(cwd, "scratch", "tmp")


def thread_params(cwd: str, model: str | None, effort: str | None, sandbox: str, approval: str, network: bool,
                  ephemeral: bool = False, writable: list[str] | None = None, sealed: bool = False) -> dict:
    cfg: dict = {}
    if effort:
        cfg["model_reasoning_effort"] = effort
    sww: dict = {}
    if network and sandbox == "workspace-write":
        sww["network_access"] = True
    if writable and sandbox == "workspace-write":
        sww["writable_roots"] = [os.path.realpath(os.path.expanduser(w)) for w in writable]
    if sealed and sandbox == "workspace-write":
        # workspace-write also opens /tmp and $TMPDIR by default (measured): a sealed reviewer's temporary files would
        # land outside the sandbox and never be collected
        sww["exclude_slash_tmp"] = True
        sww["exclude_tmpdir_env_var"] = True
        cfg["shell_environment_policy"] = {"set": {"TMPDIR": sealed_tmp(cwd)}}
    if sww:
        cfg["sandbox_workspace_write"] = sww
    p = {"cwd": cwd, "sandbox": sandbox, "approvalPolicy": approval, "config": cfg or None}
    if model:
        p["model"] = model
    if ephemeral:
        p["ephemeral"] = True
    return p


def outside_sources(sources, cwd: str, home: str | None = None) -> tuple[list[str], list[str]]:
    """(instruction files outside cwd that a sealed launch refuses, residual global files it reports)."""
    home = home or os.path.expanduser("~")
    root = os.path.realpath(cwd)
    glob_agents = {os.path.realpath(os.path.join(os.environ.get("CODEX_HOME") or os.path.join(home, ".codex"), n))
                   for n in ("AGENTS.md", "AGENTS.override.md")}
    bad, residual = [], []
    for s in sources or []:
        p = os.path.realpath(str(s))
        if p == root or p.startswith(root + os.sep):
            continue
        (residual if p in glob_agents else bad).append(str(s))
    return bad, residual


def writer_of(a) -> str:
    """Who runs the thread: the app (default, sealed reviews too: progress visible in the app, which can be talked to
    there) or the daemon (only with a reason, see daemon_reason; --no-reveal never opens the app)."""
    w = getattr(a, "writer", None)
    if w:
        return w
    return "daemon" if a.no_reveal else "app"


def daemon_reason(a) -> str:
    """Why this thread runs where the app cannot show it: --daemon-reason or CODEX_DAEMON_REASON ('' = no reason)."""
    return (getattr(a, "daemon_reason", None) or os.environ.get("CODEX_DAEMON_REASON") or "").strip()


def compose_fallback(a, cwd: str, prompt: str, why: str) -> int:
    url = compose_url(cwd, prompt)
    print(f"⚠️ {why} = 自動では起こせない。 本人がアプリで送信を押す形にする:")
    print(f"  入力欄に起動文を入れて開く: open {json.dumps(url)}")
    print(f"  (起動文 = {a.prompt_file}。 model と effort はアプリの入力欄の下で {a.model or '既定'} / {a.effort or '既定'} を選ぶ)")
    if not a.no_reveal and open_in_app(url):
        print("  → アプリに開いた (送信はまだ)")
    return 4


def launch(a) -> int:
    stop = host_mismatch(a.host)
    if stop:
        print("⛔ " + stop, file=sys.stderr)
        return 3
    try:
        if getattr(a, "latest_family", None):
            a.model = chosen_model("latest", a.latest_family, a.effort)
        elif getattr(a, "exact_model", False):
            a.model = chosen_model("exact", a.model, a.effort)
    except ValueError as ex:
        print(f"⛔ {ex}", file=sys.stderr)
        return 3
    cwd = os.path.realpath(os.path.expanduser(a.cwd))
    if not os.path.isdir(cwd):
        print(f"⛔ cwd が無い: {cwd}", file=sys.stderr)
        return 2
    prompt = Path(a.prompt_file).read_text(encoding="utf-8")
    if a.sealed and (getattr(a, "writable_root", None) or a.sandbox == "danger-full-access"):
        print("⛔ 封じた sandbox は書き込み先を sandbox の中だけにする = --writable-root と danger-full-access は起こさない"
              " (sandbox の外に書いた file は回収に入らない)", file=sys.stderr)
        return 2
    if a.sealed and a.sandbox == "workspace-write":
        os.makedirs(sealed_tmp(cwd), exist_ok=True)
    writer, rule = writer_of(a), ""
    if getattr(a, "app_project", None):
        why = ("封じた sandbox は登録フォルダの外に置く" if a.sealed else "アプリが書き手の窓だけ" if writer != "app"
               else "lib/codex_placement.py が無い" if cp is None else "")
        if why:
            print(f"⛔ --app-project: {why} = 起こさない", file=sys.stderr)
            return 2
    if getattr(a, "allow_board_engine", None):
        ok, rule = ensure_board_rule(os.path.realpath(os.path.expanduser(a.allow_board_engine)))
        if not ok and writer == "app":
            # An app-run board worker without the rule cannot reach the board (the app's sandbox has no network).
            if not daemon_reason(a) or getattr(a, "app_project", None):
                print(f"⛔ 掲示板の許可規則が入らない ({rule}) = アプリの worker は掲示板に届かない。 規則を入れ直す"
                      " (setup-codex-board-rule.py) か、 アプリに出ない形でよい理由を --daemon-reason に書く", file=sys.stderr)
                return 2
            print(f"⚠️ 掲示板の許可規則が入っていない ({rule}) = daemon を書き手にする (理由: {daemon_reason(a)})", file=sys.stderr)
            writer = "daemon"
    if writer == "daemon" and not daemon_reason(a):
        print("⛔ アプリに出ない形 (書き手 = daemon) は理由が要る = 起こさない。 Codex の仕事はアプリで見える形で起こす"
              " (--writer と --no-reveal を外す)。 要るなら --daemon-reason '<理由>'", file=sys.stderr)
        return 2
    if writer == "app" and a.sealed and a.network:
        print("⛔ 封じた sandbox の --network はアプリの turn では効かない (network はアプリの既定に戻る) = 起こさない。"
              " 文献は起動の前に sandbox に入れて --network を外す。 web が要る判定なら --writer daemon --daemon-reason '<理由>'",
              file=sys.stderr)
        return 2
    if writer == "app":
        return launch_app(a, cwd, prompt, rule)
    return launch_daemon(a, cwd, prompt, rule)


def launch_app(a, cwd: str, prompt: str, rule: str) -> int:
    """(1) a one-shot stdio app-server makes, names and seeds the thread, (2) the prompt is queued, (3) the app opens it
    and runs the queued prompt as the thread's writer."""
    project, placement = getattr(a, "app_project", None), None

    def fall_back(why: str) -> int:
        if a.sealed or project:  # the compose link would start a thread nobody checked
            print(f"⛔ {'封じた sandbox の検査' if a.sealed else '表示先と権限の確認'}ができない ({why}) = 起こさない", file=sys.stderr)
            return 4
        return compose_fallback(a, cwd, prompt, why)

    cli = codex_cli()
    if not cli:
        return fall_back("Codex の CLI が見つからない")
    try:
        s = Stdio(cli)
    except OSError as e:
        return fall_back(f"app-server を起こせない ({e})")
    residual: list[str] = []
    try:
        s.call("initialize", dict({"clientInfo": CLIENT}, **({"capabilities": {"experimentalApi": True}} if project else {})))
        s.send({"method": "initialized"})
        if project:
            try:
                folder = cp.project_folder(all_projects(s), project, cwd)
                write = cp.write_folders(folder, cwd, a.writable_root)
            except ValueError as e:
                s.close()
                print(f"⛔ {e} = 窓を作らない", file=sys.stderr)
                return 7
            placement = {"project": project, "folder": folder, "work": cwd, "write": write}
            if a.record:
                # a retry after a lost answer must not make a second window: the board reads this mark (and the thread id
                # written below) before it launches the request again
                update_record(a, creating_at=_dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        if a.sealed:
            pre = s.call("thread/start", thread_params(cwd, a.model, a.effort, a.sandbox, a.approval, a.network, ephemeral=True,
                                                       writable=a.writable_root, sealed=a.sealed))
            bad, residual = outside_sources(pre.get("instructionSources"), cwd)
            if bad:
                print("⛔ 封じた sandbox の外の指示 file を Codex が読む = 起こさない (sandbox を祖先に AGENTS.md・CLAUDE.md の"
                      " 無い場所へ): " + ", ".join(bad), file=sys.stderr)
                s.close()
                return 5
        res = s.call("thread/start", cp.start_params(folder, write, a.model, a.effort, a.approval) if placement else
                     thread_params(cwd, a.model, a.effort, a.sandbox, a.approval, a.network,
                                   writable=a.writable_root, sealed=a.sealed))
        tid = res["thread"]["id"]
        if placement:
            if a.record:
                record_app_worker(a, tid, "app", res.get("model") or "?")
            wrong = cp.readback(res, folder, write)
            if wrong:
                s.close()
                print(f"⛔ 作った窓 {tid} が頼んだ値と違う ({' / '.join(wrong)}) = 起動文は送らない", file=sys.stderr)
                return 8
        if a.name:
            try:
                s.call("thread/name/set", {"threadId": tid, "name": a.name})
            except Exception as e:  # the title falls back to the first message
                print(f"  (名前を付けられなかった: {e})", file=sys.stderr)
        # A thread with no history has no rollout file, and the app cannot open it (measured): one model-visible
        # record, with no turn and no model call, writes it.
        s.call("thread/inject_items", {"threadId": tid, "items": [{"type": "message", "role": "developer", "content": [
            {"type": "input_text", "text": f"Launch record: codex-app-launch.py made this thread ({a.name or 'a Codex task'})"
                                           " for the Codex app to run. Its instructions arrive as the next user message."}]}]})
    except Exception as e:
        s.close()
        return fall_back(f"app-server で thread を作れない ({e})")
    s.close()
    got_model, got_effort = res.get("model") or "?", res.get("reasoningEffort") or "?"
    if governed_launch(a) and (got_model != a.model or got_effort != a.effort):
        print(f"⛔ 作成した窓 {tid} のモデル・effort が {a.model} / {a.effort} と一致しないため、起動文は送らない", file=sys.stderr)
        return 6
    if a.record and governed_launch(a):
        record_app_worker(a, tid, "app", got_model)
    queued, qout = queue_message(cli, tid, prompt)
    if not queued:
        print(f"⛔ thread {tid} は作ったが、 起動文を予約できない ({qout})。 アプリで開いて起動文を貼って送る:"
              f" open '{reveal_url(tid)}' (起動文 = {a.prompt_file})", file=sys.stderr)
        return 6
    revealed = hand_to_app(tid)
    sources = res.get("instructionSources") or []
    return report(a, tid, cwd, got_model, got_effort, sources, residual, revealed, "app", rule, placement)


def all_projects(s) -> list[dict]:
    """Every row of the app-server's `project/list` (it answers in pages)."""
    rows, cursor = [], None
    while True:
        page = s.call("project/list", {"limit": 100, **({"cursor": cursor} if cursor else {})})
        rows += page.get("data") or []
        cursor = page.get("nextCursor")
        if not cursor:
            return rows


def update_record(a, **fields):
    path = Path(a.record)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = {}
    record.update(fields)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as out:
        json.dump(record, out, ensure_ascii=False, indent=1)
        temp = Path(out.name)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def governed_launch(a):
    return getattr(a, "latest_family", None) or getattr(a, "exact_model", False)


def record_app_worker(a, tid, writer, model):
    path = Path(a.record)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = {}
    if governed_launch(a):
        record.setdefault("initial_model", record.get("model"))
        record["model"] = model
    update_record(a, **dict(record, codex_thread=tid, launched_host=short_host(), surface="codex-app", writer=writer,
                            launched_at=_dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))


def report(a, tid, cwd, got_model, got_effort, sources, residual, revealed, writer, rule, placement=None) -> int:
    cli = codex_cli() or "codex"
    out = {"thread_id": tid, "host": short_host(), "cwd": cwd, "writer": writer,
           "model": got_model, "effort": got_effort, "instruction_sources": sources, "residual_sources": residual,
           "revealed": bool(revealed), "view_moved": revealed is True or revealed == "opened", "launched_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if placement:
        out["cwd"], out["placement"] = placement["folder"], placement
    if rule:
        out["board_rule"] = rule
    if getattr(a, "sealed", False) and a.sandbox == "workspace-write":
        # measured: the daemon's turn keeps the /tmp and $TMPDIR exclusion and the TMPDIR override, the app's turn does not
        out["sealed_tmp"] = "excluded" if writer == "daemon" else "not-held-in-app-turn"
    if a.record and not governed_launch(a):
        record_app_worker(a, tid, writer, got_model)
    if a.json:
        print(json.dumps(out, ensure_ascii=False))
        return 0
    want = " / ".join(x for x in (a.model, a.effort) if x)
    mismatch = (a.model and got_model != a.model) or (a.effort and got_effort != a.effort)
    print(f"→ Codex の仕事を起こした: thread {tid} (model {got_model} / effort {got_effort}"
          + (f" ⚠️ 頼んだ値 {want} と違う" if mismatch else "") + f", cwd {out['cwd']}, 書き手 = {'アプリ' if writer == 'app' else 'daemon'})")
    if placement:
        print(f"  所属: 「{placement['project']}」 の中 (作業フォルダ = 登録フォルダ)。 仕事をする dir = {cwd}、"
              f" 書ける場所 = {', '.join(placement['write'])}")
    if writer == "app":
        print(f"  アプリ: {('引き取らせた (表示は動かしていない)' if revealed == 'quiet' else '開かせた') + ' = アプリが予約した起動文を走らせ、 進行が出る。 その窓から話しかけられる' if revealed else '開かせていない = 予約はアプリで開いたときに走る:'}"
              f" open '{reveal_url(tid)}'")
        print("  network はアプリの既定 (Codex の設定) = 掲示板の command は許可規則で sandbox の外で走る"
              + (f" ({rule})" if rule else ""))
        if out.get("sealed_tmp") == "not-held-in-app-turn":
            print("  ⚠️ 封じた sandbox: アプリの turn では /tmp と $TMPDIR の除外と TMPDIR の付け替えが効かない (実測、 daemon の"
                  " turn では効く) = reviewer の一時 file は sandbox の規則 4 で受け、 締めで worker の記録を見る"
                  f" (codex-wrap-inventory.py {tid} --section commands --max-chars 0)")
    else:
        print(f"  アプリ: {'左の「最近の項目」 に載せた (アプリに開かせた)' if revealed else '開かせていない = 本人が見るなら'}"
              f" open '{reveal_url(tid)}'")
        print("  走っている間はアプリに「別のアプリで開いています」 と出る (仕事は手元の共有 daemon が動かす)。 進行を見る ="
              f" {cli} resume {tid} (同じ daemon に繋ぐ TUI)。 終わって 40〜60 秒後にアプリで開けば続きを話せる")
    if ct is not None:
        print(f"  知らせる = {ct.queue_hint(tid, '<掲示板の thread id と書いた中身を 1 行>')}")
        if getattr(ct, "QUEUE_TURN_NOTE", ""):
            print(f"  ⚠️ {ct.QUEUE_TURN_NOTE}")
    print(f"  読んだ指示 file: {', '.join(sources) or '(なし)'}"
          + (f" (封じた sandbox の外の残余 = {', '.join(residual)}: spec と sandbox の AGENTS.md で受ける)" if residual else ""))
    return 1 if mismatch else 0


def launch_daemon(a, cwd: str, prompt: str, rule: str) -> int:
    sock = daemon_socket(start=True)
    if not sock:
        return compose_fallback(a, cwd, prompt, "共有の Codex daemon に繋がらない")
    w = WS(sock)
    try:
        w.call("initialize", {"clientInfo": CLIENT})
        w.send({"method": "initialized"})
        residual: list[str] = []
        if a.sealed:
            pre = w.call("thread/start", thread_params(cwd, a.model, a.effort, a.sandbox, a.approval, a.network, ephemeral=True,
                                                       writable=a.writable_root, sealed=a.sealed))
            bad, residual = outside_sources(pre.get("instructionSources"), cwd)
            if bad:
                print("⛔ 封じた sandbox の外の指示 file を Codex が読む = 起こさない (sandbox を祖先に AGENTS.md・CLAUDE.md の"
                      " 無い場所へ): " + ", ".join(bad), file=sys.stderr)
                return 5
        res = w.call("thread/start", thread_params(cwd, a.model, a.effort, a.sandbox, a.approval, a.network, writable=a.writable_root, sealed=a.sealed))
        tid = res["thread"]["id"]
        if governed_launch(a):
            if res.get("model") != a.model or res.get("reasoningEffort") != a.effort:
                print(f"⛔ 作成した窓 {tid} のモデル・effort が {a.model} / {a.effort} と一致しないため、起動文は送らない", file=sys.stderr)
                return 6
            if a.record:
                record_app_worker(a, tid, "daemon", a.model)
        if a.name:
            try:
                w.call("thread/name/set", {"threadId": tid, "name": a.name})
            except Exception as e:  # the title falls back to the first message
                print(f"  (名前を付けられなかった: {e})", file=sys.stderr)
        turn = {"threadId": tid, "input": [{"type": "text", "text": prompt}]}
        if a.effort:
            turn["effort"] = a.effort
        w.call("turn/start", turn)
        sources = res.get("instructionSources") or []
        got_model, got_effort = res.get("model") or "?", res.get("reasoningEffort") or "?"
    finally:
        w.close()
    revealed = False if a.no_reveal else open_in_app(reveal_url(tid))
    return report(a, tid, cwd, got_model, got_effort, sources, residual, revealed, "daemon", rule)


def continue_thread(a) -> int:
    """Send the next turn to an existing thread (the revised round of a sealed review goes to the same reviewer): by
    default it is queued and the app runs it, so the progress shows there. The shared daemon runs it only with a reason;
    the daemon refuses while another process (the app) holds the thread, and then the turn is queued too."""
    stop = host_mismatch(a.host)
    if stop:
        print("⛔ " + stop, file=sys.stderr)
        return 3
    tid = a.thread
    if ct is not None:
        tid = ct.resolve(a.thread) or a.thread
    try:
        check_board_resume(tid, getattr(a, "board_root", None), a.effort)
    except ValueError as ex:
        print(f"⛔ {ex}", file=sys.stderr)
        return 3
    prompt = Path(a.prompt_file).read_text(encoding="utf-8")
    if writer_of(a) == "app":
        cli = codex_cli()
        if not cli:
            print(f"⛔ Codex の CLI が見つからない。 アプリでその thread を開き、 起動文を貼って送る: open '{reveal_url(tid)}'"
                  f" (起動文 = {a.prompt_file})", file=sys.stderr)
            return 4
        queued, qout = queue_message(cli, tid, prompt)
        if not queued:
            print(f"⛔ 予約できない ({qout})", file=sys.stderr)
            return 5
        print(f"→ thread {tid} の次の turn を予約した (アプリが走らせる)" + HANDED[hand_to_app(tid)])
        return 0
    if not daemon_reason(a):
        print("⛔ アプリに出ない形 (書き手 = daemon) は理由が要る = 送らない。 要るなら --daemon-reason '<理由>'", file=sys.stderr)
        return 2
    sock = daemon_socket(start=True)
    if not sock:
        print("⛔ 共有の Codex daemon に繋がらない。 アプリでその thread を開き、 起動文を貼って送る: "
              f"open '{reveal_url(tid)}' (起動文 = {a.prompt_file})", file=sys.stderr)
        return 4
    w = WS(sock)
    try:
        w.call("initialize", {"clientInfo": CLIENT})
        w.send({"method": "initialized"})
        try:
            w.call("thread/resume", {"threadId": tid})
        except RuntimeError as e:
            cli = codex_cli()
            if "active writer" in str(e) and cli:
                # The app holds the thread (it runs app-launched workers): its next turn comes from the queue.
                queued, qout = queue_message(cli, tid, prompt)
                if queued:
                    print(f"→ thread {tid} はアプリが書き手 = 次の turn を予約した (アプリが今の turn の後に走らせる)"
                          + ("" if a.no_reveal else HANDED[hand_to_app(tid)]))
                    return 0
                print(f"⛔ 予約もできない ({qout})", file=sys.stderr)
            print(f"⛔ thread {tid[:8]} を daemon で開けない ({e})。 アプリで続けるか、 アプリで閉じてからやり直す",
                  file=sys.stderr)
            return 5
        turn = {"threadId": tid, "input": [{"type": "text", "text": prompt}]}
        if a.effort:
            turn["effort"] = a.effort
        w.call("turn/start", turn)
    finally:
        w.close()
    revealed = False if a.no_reveal else open_in_app(reveal_url(tid))
    print(f"→ thread {tid} に次の turn を送った{' (アプリに開かせた)' if revealed else ''}。 進行 = {codex_cli() or 'codex'} resume {tid}")
    return 0


def rpc(a) -> int:
    """One JSON-RPC call to the shared daemon, its result printed as JSON (read the daemon's state when a launch behaves
    unexpectedly: `rpc thread/loaded/list`, `rpc thread/list '{"limit": 5}'`, `rpc thread/read '{"threadId": "…"}'`)."""
    try:
        params = json.loads(a.params or "{}")
    except ValueError as e:
        print(f"⛔ params が JSON でない: {e}", file=sys.stderr)
        return 2
    sock = daemon_socket(start=False)
    if not sock:
        print("⛔ 共有の Codex daemon が動いていない (codex app-server daemon start で起こせる)", file=sys.stderr)
        return 4
    w = WS(sock)
    try:
        w.call("initialize", {"clientInfo": CLIENT})
        w.send({"method": "initialized"})
        try:
            res = w.call(a.method, params)
        except RuntimeError as e:
            print(f"⛔ {e}", file=sys.stderr)
            return 1
    finally:
        w.close()
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


MODEL_SLUG = re.compile(r"^gpt-(\d+(?:\.\d+)*)-([a-z]+)$")
FAMILY_WORD = re.compile(r"^[a-z]+$")


def model_family(slug: str):
    """'gpt-6.2-astra' → ('astra', (6, 2)); None for an id of another shape ('gpt-reserve', 'codex-auto-review')."""
    m = MODEL_SLUG.match((slug or "").strip().lower())
    return (m.group(2), tuple(int(x) for x in m.group(1).split("."))) if m else None


def models_cache_path() -> Path:
    return Path(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")) / "models_cache.json"


def model_entries(path=None, *, listed_only=True):
    p = Path(path) if path else models_cache_path()
    try:
        listing = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise ValueError(f"Codex の model の一覧 ({p}) が読めない ({type(ex).__name__})") from ex
    entries = listing.get("models") if isinstance(listing, dict) else None
    if not isinstance(entries, list):
        raise ValueError(f"Codex の model の一覧 ({p}) の形が不明")
    return {m["slug"]: m for m in entries if isinstance(m, dict) and isinstance(m.get("slug"), str)
            and (not listed_only or m.get("visibility") == "list")}


def check_model_effort(model, entries, effort):
    if model not in entries:
        raise ValueError(f"Codex の一覧で指定された版 {model} が見つからない")
    levels = entries[model].get("supported_reasoning_levels") or []
    if effort and not any(isinstance(level, dict) and level.get("effort") == effort for level in levels):
        raise ValueError(f"Codex の {model} は {effort} を選べると確認できない")


def best_model(family: str, path=None, *, effort=None) -> tuple[str, str]:
    """(id, '') = the listed model (visibility = list) of this family with the highest version in this machine's Codex
    model list; ('', why) when the list cannot be read or has no model of the family (no guess: an old id would start
    the worker one version behind, the stop this tool replaced)."""
    fam = (family or "").strip().lower()
    try:
        entries = model_entries(path)
        versions = [(parts[1], slug) for slug in entries if (parts := model_family(slug)) and parts[0] == fam]
        if not versions:
            raise ValueError(f"Codex の model の一覧に系統 {fam or '?'} の model が無い")
        best = max(versions)[1]
        check_model_effort(best, entries, effort)
    except ValueError as ex:
        return "", str(ex)
    return best, ""


def chosen_model(mode, selector, effort):
    if mode == "exact":
        check_model_effort(selector, model_entries(listed_only=False), effort)
        return selector
    target, why = best_model(selector, effort=effort)
    if why:
        raise ValueError(why)
    return target


def model_verdict(asked: str, got: str) -> tuple[bool, str]:
    """(ok, line) of a worker's step 0 on the model: the same family at the asked version or a newer one passes (a newer
    one with a line the worker posts once as a board note, and goes on); another family, an older version or an
    unreadable record stops. A bare family word ('astra') passes any version of it; an id of another shape only itself.
    Why (measured): a worker asked for an older version ran its later turns on a newer one after the app's default moved,
    and the exact-match check stopped it, while the newer version was the one to use."""
    a, g = (asked or "").strip().lower(), (got or "").strip().lower()
    if a and a == g:
        return True, ""
    fa, fg = model_family(a), model_family(g)
    if fa is None and FAMILY_WORD.match(a):
        if fg is not None and fg[0] == a:
            return True, ""
        return False, f"系統が違う (頼まれた系統 = {asked}、 動いている = {got})"
    if fa is None or fg is None:
        return False, f"model が違う (頼まれた = {asked}、 動いている = {got})"
    if fa[0] != fg[0]:
        return False, f"系統が違う (頼まれた = {asked}、 動いている = {got})"
    if fg[1] > fa[1]:
        return True, f"頼まれた {asked} より新しい {got} で動いている = 掲示板の note に 1 回書いて続ける"
    return False, f"頼まれた {asked} より古い {got} で動いている"


def board_worker_record(tid, root=None):
    """Find a model-governed app worker's exact local board binding."""
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", tid or ""):
        return None
    workspace = Path(os.environ.get("AGENT_BOARD_WORKSPACE") or HERE.parent.parent).expanduser()
    board = Path(root).expanduser() if root else workspace / "agent-board"
    config = board / "board.json"
    if not config.is_file() and root is None:
        return None
    try:
        cfg = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise ValueError("掲示板のモデル方針を読めない") from ex
    if not isinstance(cfg, dict) or cfg.get("codex_model_policy") is not True:
        return None
    if (board / ".local").is_dir():
        outbox = board / ".local" / "outbox"
    else:
        result = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=board,
                                capture_output=True, text=True, timeout=3, check=False)
        if result.returncode:
            raise ValueError("掲示板の起動記録の所在を確認できない")
        outbox = Path(result.stdout.strip()) / "board-outbox" / "root"
    matches = []
    for path in outbox.glob("*.launch.json"):
        try:
            data = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if tid not in data:
            continue
        try:
            record = json.loads(data)
        except ValueError as ex:
            raise ValueError("対象窓の起動記録を読めない") from ex
        if isinstance(record, dict) and record.get("codex_thread") == tid and record.get("surface") == "codex-app":
            matches.append(record)
    if len(matches) > 1:
        raise ValueError("この窓の起動記録が複数あるため照合できない")
    return matches[0] if matches else None


def worker_selection(record):
    policy = record.get("model_policy") or {}
    if not policy:
        request = record.get("request_id", "?")
        raise ValueError(f"旧依頼 {request} は系統と版指定元が未記録。掲示板の codex-reconcile で照合してから再開する")
    mode, target, effort = policy.get("mode"), policy.get("selector"), record.get("effort")
    families = {"chore": "sol", "physics": "astra"}
    family = families.get(policy.get("work"))
    if not effort or family is None or not isinstance(target, str) or not (
        (mode == "latest" and target == family) or (mode == "exact" and model_family(target))
    ):
        raise ValueError("この窓のモデル方針が不完全")
    return chosen_model(mode, target, effort), effort, mode == "exact"


def active_turn_record(tid):
    """The active turn's id and its whole `turn_context`, independently of the thread's mutable settings row."""
    home = models_cache_path().parent
    paths = list((home / "sessions").glob(f"*/*/*/rollout-*-{tid}.jsonl"))
    if len(paths) != 1:
        raise ValueError("この窓の実行中ターンの記録を一意に読めない")
    turn, context = None, None
    try:
        with paths[0].open(encoding="utf-8") as records:
            for line in records:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue  # a concurrently appended last line may still be incomplete
                if not isinstance(entry, dict):
                    continue
                payload = entry.get("payload") or {}
                if not isinstance(payload, dict):
                    continue
                kind = payload.get("type")
                event_turn = payload.get("turn_id")
                if entry.get("type") == "event_msg" and kind == "task_started":
                    turn, context = event_turn, None
                elif entry.get("type") == "event_msg" and kind in {"task_complete", "turn_aborted"} and event_turn == turn:
                    turn, context = None, None
                elif entry.get("type") == "turn_context" and turn and event_turn == turn:
                    context = payload
    except OSError as ex:
        raise ValueError("この窓の実行中ターンの記録を読めない") from ex
    return turn, context or {}


def active_turn_context(tid):
    turn, context = active_turn_record(tid)
    runtime = context.get("model"), context.get("effort") or context.get("reasoning_effort")
    if not all(runtime):
        raise ValueError("この窓の実行中ターンのモデル・effort を確認できない")
    return turn, *runtime


def active_worker_runtime(tid):
    return active_turn_context(tid)[1:]


def check_board_resume(tid, root=None, effort_override=None, active_model=None):
    record = board_worker_record(tid, root)
    if record is None:
        return
    wanted, effort, exact = worker_selection(record)
    rows = ct.thread_rows(ids=[tid]) if ct is not None else []
    if not rows:
        raise ValueError("対象窓のモデル・effort の記録を読めない")
    model, actual = rows[0].get("model"), rows[0].get("reasoning_effort")
    match = model == wanted if exact else model_verdict(wanted, model)[0]
    if not match or actual != effort or (effort_override and effort_override != effort) or (active_model is not None and active_model != model):
        raise ValueError(f"{wanted} / {effort} に切り替えてから再開する (現在 {model or '?'} / {actual or '?'})")


def queue_checked(a):
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", a.thread):
        print("⛔ 対象窓の完全な Codex thread id を指定する", file=sys.stderr)
        return 3
    try:
        check_board_resume(a.thread, a.board_root)
    except ValueError as ex:
        print(f"⛔ {ex}", file=sys.stderr)
        return 3
    cli = codex_cli()
    if not cli:
        print("⛔ Codex CLI が見つからない", file=sys.stderr)
        return 4
    ok, output = queue_message(cli, a.thread, a.message)
    if output:
        print(output, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 5


WRAP_ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def wrap_handoff_prompt(operation, origin, *, queued=False):
    delivery = "queued" if queued else "from"
    return f"/{operation}\nwrap-model-{delivery}: {origin}"


def is_wrap_handoff(text):
    return re.fullmatch(rf"/(?:wrap|wrap-close)\nwrap-model-(?:from|queued): {WRAP_ID}", text) is not None


def wrap_route(a):
    tid = os.environ.get("CODEX_THREAD_ID", "")
    try:
        if not re.fullmatch(WRAP_ID, tid):
            raise ValueError("このチャットの完全な ID を確認できない")
        if a.after_turn and not re.fullmatch(WRAP_ID, a.after_turn):
            raise ValueError("引継ぎ元ターンの ID が不正")
        if a.queued and not a.after_turn:
            raise ValueError("--queued には引継ぎ元ターンの ID が必要")
        target = chosen_model("latest", a.family, a.effort)
        turn, model, effort = active_turn_context(tid)
        if not re.fullmatch(WRAP_ID, turn):
            raise ValueError("実行中のターンの完全な ID を確認できない")
        result = {"threadId": tid, "turnId": turn, "model": model, "effort": effort,
                  "targetModel": target, "targetEffort": a.effort}
        if a.after_turn == turn:
            # A Desktop follow-up can steer the running turn after setting its successor's model.
            rows = ct.thread_rows(ids=[tid]) if ct is not None else []
            if a.queued or len(rows) != 1 or (rows[0].get("model"), rows[0].get("reasoning_effort")) != (target, a.effort):
                raise ValueError("同じターンに届き、次のターンへの予約条件を確認できない")
            result.update(action="queue", prompt=wrap_handoff_prompt(a.operation, turn, queued=True))
        elif (model, effort) == (target, a.effort):
            result.update(action="wrap")
        elif a.after_turn:
            raise ValueError(f"引継ぎ先は {model} / {effort} で実行中。指定した {target} / {a.effort} と異なる")
        else:
            result.update(action="send", arguments={
                "threadId": tid, "model": target, "thinking": a.effort,
                "prompt": wrap_handoff_prompt(a.operation, turn),
            })
    except (OSError, ValueError) as ex:
        print(f"締めを保留: {ex}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


def check_prompt():
    """Native UserPromptSubmit gate for board worker turns entered directly in the app."""
    event = json.load(sys.stdin)
    if event.get("hook_event_name") != "UserPromptSubmit":
        return 0
    # The wrap skill and the board's accepted-receipt check govern a standalone wrap command.
    prompt = event.get("prompt", "").strip()
    if prompt in {"/wrap", "/wrap-close", "仕上げ", "いつもの整備", "締めて閉じて"} or is_wrap_handoff(prompt):
        return 0
    try:
        check_board_resume(event.get("session_id"), active_model=event.get("model") or "?")
    except (ValueError, OSError, subprocess.TimeoutExpired) as ex:
        print(json.dumps({"decision": "block", "reason": str(ex)}, ensure_ascii=False))
    return 0


def check_self(a) -> int:
    tid = os.environ.get("CODEX_THREAD_ID", "")
    rows = ct.thread_rows(ids=[tid]) if (ct is not None and tid) else []
    if not rows:
        print(f"この thread ({tid[:8] or '?'}) の model を手元の記録で読めない (別の機械の thread か、 アプリの cloud 側の thread)。"
              " 依頼元に 1 行言って止まる")
        return 1
    model, effort = rows[0].get("model") or "?", rows[0].get("reasoning_effort") or "?"
    want, want_effort = a.model, a.effort
    exact = getattr(a, "exact_model", False)
    family = getattr(a, "latest_family", None)
    try:
        record = board_worker_record(tid, getattr(a, "board_root", None))
        if record is not None and (family or exact or (want == record.get("initial_model", record.get("model"))
                                                       and want_effort == record.get("effort"))):
            want, want_effort, exact = worker_selection(record)
            model, effort = active_worker_runtime(tid)
        elif family or exact:
            want = chosen_model("latest" if family else "exact", family or want, want_effort)
    except ValueError as ex:
        print(f"⛔ {ex}")
        return 1
    m_ok, line = (want == model, "") if exact else model_verdict(want, model)
    ok = m_ok and (not want_effort or effort == want_effort)
    print(f"{'✅' if ok else '⛔'} この thread の記録 = model {model} / effort {effort} (頼まれた値 = {want}"
          + (f" / {want_effort}" if want_effort else "") + ")")
    if line:
        if m_ok and not ok:   # a newer version alone goes on; here the effort stops it (the next line), so no "go on"
            line = line.split(" = ")[0]
        print(("  " if m_ok else "  ⛔ ") + line)
    if m_ok and want_effort and effort != want_effort:
        print(f"  ⛔ effort が違う (頼まれた = {want_effort}、 記録 = {effort})")
    if getattr(a, "folder_read_only", False):
        ok = check_folder_read_only(tid) and ok
    return 0 if ok else 1


def check_folder_read_only(tid) -> bool:
    """A window placed under an app project must not be able to write the project folder itself in the current turn."""
    try:
        if cp is None:
            raise LookupError("lib/codex_placement.py が無い")
        folder, write = cp.turn_writes(active_turn_record(tid)[1])
    except (ValueError, LookupError) as ex:
        print(f"  ⛔ この turn の書ける場所を確かめられない ({ex}) = 仕事を始めず、 依頼元に 1 行言って止まる")
        return False
    if cp.folder_writable(folder, write):
        print(f"  ⛔ この turn は作業フォルダ {folder} の全体に書ける = 権限が付け直された。 仕事を始めず、 依頼元に 1 行言って止まる")
        return False
    print(f"  作業フォルダ {folder} は読むだけ。 書ける場所 = {', '.join(write)}")
    return True


def best_model_cmd(a) -> int:
    model, why = best_model(a.family, effort=getattr(a, "effort", None))
    if a.json:
        print(json.dumps({"family": a.family, "model": model, "source": str(models_cache_path()),
                          **({"unknown": why} if why else {})}, ensure_ascii=False))
    elif model:
        print(model)
    if why:
        print(f"分からない: {why}", file=sys.stderr)
        return 1
    return 0


# ---------------------------------------------------------------- selftest

def _fake_daemon(path: str, log: list, sources: list[str]):
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(path)
    srv.listen(4)

    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(c,), daemon=True).start()

    def handle(c):
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += c.recv(4096)
        c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nupgrade: websocket\r\nconnection: Upgrade\r\n\r\n")
        rest = buf.split(b"\r\n\r\n", 1)[1]
        srvws = WS.__new__(WS)
        srvws.s, srvws.buf, srvws.n, srvws.notes = c, rest, 0, []
        while True:
            try:
                m = srvws.recv()
            except Exception:
                return
            log.append(m)
            if "id" not in m:
                continue
            p, meth = m.get("params") or {}, m.get("method")
            if meth == "thread/resume" and p.get("threadId") == "held-by-app":
                data = json.dumps({"id": m["id"], "error": {"code": -32600,
                                   "message": "thread held-by-app already has an active writer"}}).encode()
                c.sendall(bytes([0x81, 126]) + struct.pack(">H", len(data)) + data)
                continue
            if meth == "thread/start":
                tid = "eph" if p.get("ephemeral") else "01aaaaaa-0000-7000-8000-000000000001"
                r = {"thread": {"id": tid}, "model": p.get("model") or "m-default",
                     "reasoningEffort": (p.get("config") or {}).get("model_reasoning_effort"), "instructionSources": sources}
            else:
                r = {}
            data = json.dumps({"method": "note"}).encode()
            c.sendall(bytes([0x81, len(data)]) + data)  # an unmasked server notification before the answer
            data = json.dumps({"id": m["id"], "result": r}).encode()
            c.sendall(bytes([0x81, 126]) + struct.pack(">H", len(data)) + data)

    threading.Thread(target=serve, daemon=True).start()
    return srv


_FAKE_CLI = r'''
import json, os, sys
def w(o):
    with open(os.environ["CAL_FAKE_LOG"], "a") as f:
        f.write(json.dumps(o) + "\n")
if sys.argv[1:2] == ["queue"]:
    a = sys.argv[2:]
    t = a[a.index("--thread") + 1]
    w({"queue": t, "message": a[a.index("--message") + 1]})
    print("Queued message q-1 for thread " + t + ".")
    sys.exit(0)
if sys.argv[1:2] == ["app-server"]:
    for line in sys.stdin:
        m = json.loads(line)
        w(m)
        if "id" not in m:
            continue
        p = m.get("params") or {}
        r = {}
        if m["method"] == "thread/start":
            r = {"thread": {"id": "01cccccc-0000-7000-8000-000000000003"}, "model": p.get("model"),
                 "reasoningEffort": (p.get("config") or {}).get("model_reasoning_effort"),
                 "instructionSources": [x for x in [os.environ.get("CAL_FAKE_SOURCES")] if x]}
            if p.get("permissions"):
                roots = list(p["runtimeWorkspaceRoots"])
                if os.environ.get("CAL_FAKE_WIDE"):
                    roots.append(p["cwd"])
                r.update(cwd=p["cwd"], activePermissionProfile={"id": p["permissions"]}, sandbox={"writableRoots": roots})
        if m["method"] == "project/list":
            names = json.loads(os.environ.get("CAL_FAKE_PROJECTS") or "[]")
            at = int(p.get("cursor") or 0)   # one row per page
            r = {"data": [{"name": n, "roots": [{"path": f}]} for n, f in names[at:at + 1]],
                 "nextCursor": str(at + 1) if at + 1 < len(names) else None}
        print(json.dumps({"method": "note"}))
        print(json.dumps({"id": m["id"], "result": r}), flush=True)
    sys.exit(0)
sys.exit(2)
'''


def _selftest() -> int:
    # Test board policy against a disposable workspace even when the real owner board enables it.
    import unittest.mock
    with tempfile.TemporaryDirectory(prefix="codex-launch-workspace-") as workspace:
        with unittest.mock.patch.dict(os.environ, {"AGENT_BOARD_WORKSPACE": workspace}):
            return _selftest_launch()


def _selftest_launch() -> int:
    import argparse
    checks = []
    tmp = tempfile.mkdtemp(prefix="cal-")
    sockp = os.path.join(tmp, "d.sock")
    log: list = []
    sources = [os.path.expanduser("~/.codex/AGENTS.md")]
    srv = _fake_daemon(sockp, log, sources)
    os.environ.update(CODEX_APP_LAUNCH_SOCKET=sockp, CODEX_APP_LAUNCH_NO_OPEN="1", CODEX_APP_LAUNCH_HOSTNAME="Mac-mini")
    cwd = os.path.join(tmp, "work")
    os.mkdir(cwd)
    pf = os.path.join(tmp, "p.txt")
    Path(pf).write_text("You are the board worker for role `role-x-y`.", encoding="utf-8")
    rec = os.path.join(tmp, "r.launch.json")
    Path(rec).write_text('{"role": "role-x-y"}', encoding="utf-8")

    def args(**kw):
        d = dict(cwd=cwd, prompt_file=pf, model="gpt-x", effort="xhigh", sandbox="workspace-write", approval="never",
                 network=True, name="worker · gpt-x xhigh", host=None, sealed=False, no_reveal=False, record=None, json=True,
                 writable_root=["~/.cache/board-fixture"], writer="daemon", allow_board_engine=None, daemon_reason="selftest")
        if kw.get("sealed") and "writable_root" not in kw:   # a sealed launch writes only inside the sandbox
            d["writable_root"] = []
        d.update(kw)
        return argparse.Namespace(**d)

    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = launch(args(record=rec))
    out = json.loads(buf.getvalue().strip().splitlines()[-1])
    meths = [m.get("method") for m in log]
    checks.append(("start → initialize, thread/start, name, turn/start", rc == 0 and meths[:5] == [
        "initialize", "initialized", "thread/start", "thread/name/set", "turn/start"]))
    ts = next(m for m in log if m.get("method") == "thread/start")["params"]
    sww = ts["config"]["sandbox_workspace_write"]
    checks.append(("model・effort・network・書き込み先を thread/start に固定", ts.get("model") == "gpt-x"
                   and ts["config"]["model_reasoning_effort"] == "xhigh" and sww["network_access"] is True
                   and sww["writable_roots"] == [os.path.realpath(os.path.expanduser("~/.cache/board-fixture"))]))
    tu = next(m for m in log if m.get("method") == "turn/start")["params"]
    checks.append(("turn/start に起動文と effort", tu["effort"] == "xhigh" and "board worker" in tu["input"][0]["text"]))
    checks.append(("応答の model・effort を返す", out["model"] == "gpt-x" and out["effort"] == "xhigh" and out["thread_id"].startswith("01aaaaaa")))
    r = json.loads(Path(rec).read_text(encoding="utf-8"))
    checks.append(("launch 記録に thread と機械", r.get("codex_thread") == out["thread_id"] and r.get("launched_host") == "Mac-mini" and r.get("role") == "role-x-y"))
    with contextlib.redirect_stderr(io.StringIO()):
        checks.append(("別の機械の依頼は起こさない (exit 3)", launch(args(host="odakin-MacBook-M5")) == 3))
    checks.append(("同じ機械の名前 (大小・.local) は通す", host_mismatch("mac-mini.local") is None))
    log.clear()
    sources[:] = [os.path.expanduser("~/.codex/AGENTS.md"), os.path.join(tmp, "AGENTS.md")]
    with contextlib.redirect_stderr(io.StringIO()):
        rc = launch(args(sealed=True))
    checks.append(("封印: cwd の外の指示 file で止める (exit 5、 本番の thread を作らない)", rc == 5
                   and [m.get("params", {}).get("ephemeral") for m in log if m.get("method") == "thread/start"] == [True]))
    log.clear()
    sources[:] = [os.path.expanduser("~/.codex/AGENTS.md"), os.path.join(cwd, "AGENTS.md")]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = launch(args(sealed=True))
    out = json.loads(buf.getvalue().strip().splitlines()[-1])
    checks.append(("封印: cwd の中と global の AGENTS.md は通し、 global を残余として申告", rc == 0 and len(out["residual_sources"]) == 1))
    ts_s = [m for m in log if m.get("method") == "thread/start"][-1]["params"]
    sw_s, rcwd = ts_s["config"].get("sandbox_workspace_write") or {}, os.path.realpath(cwd)
    checks.append(("封印 (daemon): /tmp と $TMPDIR を外し、 TMPDIR を sandbox の scratch/tmp に (dir も作る)",
                   sw_s.get("exclude_slash_tmp") is True and sw_s.get("exclude_tmpdir_env_var") is True
                   and ts_s["config"]["shell_environment_policy"]["set"]["TMPDIR"] == sealed_tmp(rcwd)
                   and os.path.isdir(sealed_tmp(rcwd)) and out.get("sealed_tmp") == "excluded"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        r_w = launch(args(sealed=True, writable_root=["~/.cache/board-fixture"]))
        r_d = launch(args(sealed=True, sandbox="danger-full-access"))
    checks.append(("封印: --writable-root と danger-full-access は起こさない (exit 2)", r_w == 2 and r_d == 2))
    checks.append(("封印でない起動は /tmp を外さない", "exclude_slash_tmp" not in (thread_params(
        cwd, None, None, "workspace-write", "never", True).get("config") or {}).get("sandbox_workspace_write", {})))
    log.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        rc = continue_thread(argparse.Namespace(thread="01aaaaaa-0000-7000-8000-000000000001", prompt_file=pf, effort="high",
                                                host=None, no_reveal=True, writer="daemon", daemon_reason="selftest"))
    meths = [m.get("method") for m in log]
    checks.append(("continue → thread/resume の後に turn/start (同じ reviewer に次の turn)", rc == 0
                   and meths[:4] == ["initialize", "initialized", "thread/resume", "turn/start"]))
    log.clear()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = rpc(argparse.Namespace(method="thread/loaded/list", params='{"limit": 3}'))
    checks.append(("rpc → 1 回の呼び出しと結果の JSON", rc == 0 and [m.get("method") for m in log][2:3] == ["thread/loaded/list"]
                   and json.loads(buf.getvalue()) == {}))
    bad, res = outside_sources(["/a/AGENTS.md"], "/a/b", home="/h")
    checks.append(("outside_sources: 祖先の AGENTS.md は外", bad == ["/a/AGENTS.md"] and res == []))
    u = compose_url("/x y", "a&b=c\nd")
    checks.append(("compose_url: path と prompt を符号化", u.startswith("codex://threads/new?path=%2Fx%20y&prompt=a%26b%3Dc%0Ad")))
    checks.append(("reveal_url", reveal_url("t1") == "codex://threads/t1?hostId=local"))
    if ct is not None:
        g, kept, opened = globals(), (open_in_app, app_running, ct.held_lock_ids, WAKE_WAIT), []
        g["WAKE_WAIT"] = 0.0
        g["open_in_app"] = lambda url, quiet=False: not opened.append((url, quiet))
        for name, running, held, want, urls in (
                ("アプリが引き取れば、 開くリンクは呼ばない", True, {"t1"}, "quiet", [(wake_url("t1"), True)]),
                ("引き取られなければ、 今までどおり開く", True, {"t2"}, "opened", [(wake_url("t1"), True), (reveal_url("t1"), False)]),
                ("書き手が読めなければ、 今までどおり開く", True, None, "opened", [(wake_url("t1"), True), (reveal_url("t1"), False)]),
                ("アプリが動いていなければ、 今までどおり開く", False, {"t1"}, "opened", [(reveal_url("t1"), False)])):
            opened.clear()
            g["app_running"], ct.held_lock_ids = (lambda r=running: r), (lambda h=held: h)
            checks.append((name, hand_to_app("t1") == want and opened == urls))
        g["open_in_app"], g["app_running"], ct.held_lock_ids, g["WAKE_WAIT"] = kept
    # the app as the writer: a one-shot stdio app-server (a fake CLI here) makes, names and seeds the thread, and the
    # prompt goes through `codex queue`; the daemon is not used
    fake, flog, rec2 = os.path.join(tmp, "fake-codex"), os.path.join(tmp, "fake.jsonl"), os.path.join(tmp, "r2.launch.json")
    Path(fake).write_text(f"#!{sys.executable}\n" + _FAKE_CLI, encoding="utf-8")
    os.chmod(fake, 0o755)
    Path(rec2).write_text('{"role": "role-x-y"}', encoding="utf-8")
    os.environ.update(CODEX_CLI_PATH=fake, CAL_FAKE_LOG=flog)
    log.clear()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = launch(args(writer=None, record=rec2))
    out = json.loads(buf.getvalue().strip().splitlines()[-1])
    lines = [json.loads(x) for x in Path(flog).read_text(encoding="utf-8").splitlines()]
    meths = [m.get("method") for m in lines if "method" in m]
    checks.append(("app: 使い捨ての app-server で start・name・inject (turn は始めない、 daemon は使わない)", rc == 0
                   and meths == ["initialize", "initialized", "thread/start", "thread/name/set", "thread/inject_items"]
                   and not log))
    ts = next(m for m in lines if m.get("method") == "thread/start")["params"]
    checks.append(("app: model・effort・書き込み先を thread/start に固定", ts.get("model") == "gpt-x"
                   and ts["config"]["model_reasoning_effort"] == "xhigh"
                   and ts["config"]["sandbox_workspace_write"]["writable_roots"]))
    q = [m for m in lines if "queue" in m]
    checks.append(("app: 起動文を codex queue で予約", len(q) == 1 and q[0]["queue"].startswith("01cccccc")
                   and "board worker" in q[0]["message"]))
    checks.append(("app: 書き手 = app を返し、 launch 記録にも書く", out["writer"] == "app"
                   and json.loads(Path(rec2).read_text(encoding="utf-8")).get("writer") == "app"))
    checks.append(("書き手の既定: --no-reveal だけ daemon、 封印も app", writer_of(args(writer=None, sealed=True)) == "app"
                   and writer_of(args(writer=None, no_reveal=True)) == "daemon" and writer_of(args(writer=None)) == "app"))
    for nm, kw in (("--writer daemon", dict(writer="daemon")), ("--no-reveal", dict(writer=None, no_reveal=True))):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = launch(args(daemon_reason=None, **kw))
        checks.append((f"理由の無い {nm} は起こさない", rc == 2))
    log.clear()
    Path(flog).write_text("", encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        rc = launch(args(writer=None, sealed=True, network=False, daemon_reason=None))
    lines = [json.loads(x) for x in Path(flog).read_text(encoding="utf-8").splitlines()]
    starts = [m["params"] for m in lines if m.get("method") == "thread/start"]
    checks.append(("封印 + app: 本番の前に ephemeral の thread で指示 file を検査する", rc == 0 and len(starts) == 2
                   and starts[0].get("ephemeral") is True and not starts[1].get("ephemeral") and not log))
    o_s = json.loads(buf.getvalue().strip().splitlines()[-1])
    checks.append(("封印 + app: /tmp の除外がアプリの turn では効かないことを返す", o_s.get("sealed_tmp") == "not-held-in-app-turn"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = launch(args(writer=None, sealed=True, network=True, daemon_reason=None))
    checks.append(("封印 + app + --network は起こさない", rc == 2))
    os.environ["CAL_FAKE_SOURCES"] = "/tmp/outside/AGENTS.md"
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = launch(args(writer=None, sealed=True, network=False, daemon_reason=None))
    os.environ.pop("CAL_FAKE_SOURCES")
    checks.append(("封印 + app: sandbox の外の指示 file で止まる", rc == 5))
    # a window placed under an app project: it starts in the registered folder and writes only the work dir and named dirs
    top = os.path.dirname(os.path.realpath(cwd))
    rec3 = os.path.join(tmp, "r3.launch.json")

    def placed(projects, wide=False, **kw):
        Path(flog).write_text("", encoding="utf-8")
        Path(rec3).write_text('{"role": "role-x-y"}', encoding="utf-8")
        os.environ["CAL_FAKE_PROJECTS"] = json.dumps(projects)
        os.environ.pop("CAL_FAKE_WIDE", None)
        if wide:
            os.environ["CAL_FAKE_WIDE"] = "1"
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = launch(args(**dict(dict(writer=None, record=rec3, app_project="P", daemon_reason=None), **kw)))
        sent = [json.loads(x) for x in Path(flog).read_text(encoding="utf-8").splitlines()]
        return rc, o.getvalue(), e.getvalue(), sent, json.loads(Path(rec3).read_text(encoding="utf-8"))

    def made(sent):
        return [m["params"] for m in sent if m.get("method") == "thread/start"]

    rc, o, _, sent, kept = placed([["Q", tmp], ["P", top]])
    out, ts = json.loads(o.strip().splitlines()[-1]) if rc == 0 else {}, (made(sent) or [{}])[0]
    cache = os.path.realpath(os.path.expanduser("~/.cache/board-fixture"))
    checks.append(("所属: 窓は登録フォルダ、 書ける場所は --cwd と名指した dir だけ、 旧い sandbox の欄は渡さない", rc == 0
                   and ts.get("cwd") == top and ts.get("permissions") == ":workspace" and "sandbox" not in ts
                   and ts.get("runtimeWorkspaceRoots") == [os.path.realpath(cwd), cache]
                   and ts.get("config") == {"model_reasoning_effort": "xhigh"} and ts.get("approvalPolicy") == "never"))
    checks.append(("所属: 報告と記録に表示先・仕事をする dir・書ける場所", out.get("cwd") == top
                   and out.get("placement") == {"project": "P", "folder": top, "work": os.path.realpath(cwd),
                                            "write": [os.path.realpath(cwd), cache]}
                   and kept.get("codex_thread") == out.get("thread_id") and kept.get("creating_at") and kept["role"] == "role-x-y"))
    checks.append(("所属: 起動文は 1 回だけ予約する", len([m for m in sent if "queue" in m]) == 1))
    for nm, projects, kw, want in (
            ("登録が無い", [["Q", top]], {}, 7), ("同じ名前が 2 つ", [["P", top], ["P", tmp]], {}, 7),
            ("登録フォルダが無い", [["P", top + "/gone"]], {}, 7),
            ("書ける場所が無い", [["P", cwd]], dict(writable_root=[]), 7),
            ("封じた sandbox", [["P", top]], dict(sealed=True, network=False), 2),
            ("書き手が daemon", [["P", top]], dict(writer="daemon", daemon_reason="x"), 2)):
        rc, _, e, sent, kept = placed(projects, **kw)
        checks.append((f"所属: {nm}なら窓を作らない", rc == want and not made(sent) and not [m for m in sent if "queue" in m]
                       and "codex_thread" not in kept and "creating_at" not in kept and "⛔" in e))
    rc, _, e, sent, kept = placed([["P", top]], wide=True)
    checks.append(("所属: 作った窓が登録フォルダに書けるなら起動文を送らず、 窓の id を残す", rc == 8 and len(made(sent)) == 1
                   and not [m for m in sent if "queue" in m] and str(kept.get("codex_thread")).startswith("01cccccc")))
    tool0 = os.path.join(tmp, "rule-tool-0.py")
    Path(tool0).write_text("import sys\nsys.exit(1)\n", encoding="utf-8")
    os.environ["CODEX_APP_LAUNCH_BOARD_RULE_TOOL"] = tool0
    rc, _, _, sent, _ = placed([["P", top]], daemon_reason="x", allow_board_engine=os.path.join(tmp, "board.py"))
    checks.append(("所属: 掲示板の規則が入らなければ、 理由があっても daemon に替えない", rc == 2 and not made(sent)))
    os.environ.pop("CODEX_APP_LAUNCH_BOARD_RULE_TOOL")
    _cli_saved = os.environ["CODEX_CLI_PATH"]
    os.environ["CODEX_CLI_PATH"] = os.path.join(tmp, "none")
    _bundle, _path = ct.BUNDLE_PATHS if ct is not None else None, os.environ.get("PATH", "")
    if ct is not None:
        ct.BUNDLE_PATHS = ()
    os.environ["PATH"] = os.path.join(tmp, "none")   # a machine without any Codex CLI
    rc, o, e, sent, _ = placed([["P", top]])
    checks.append(("所属: CLI が無ければ入力欄の経路へ落ちず止まる", rc == 4 and not made(sent) and "⛔" in e and not o))
    os.environ["PATH"] = _path
    if ct is not None:
        ct.BUNDLE_PATHS = _bundle
    os.environ["CODEX_CLI_PATH"] = _cli_saved
    _record_saved = globals()["active_turn_record"]
    for nm, write, want in (("作業先だけ", [cwd], True), ("登録フォルダ全体", [cwd, top], False)):
        globals()["active_turn_record"] = lambda tid, w=write: ("t", {"cwd": top, "permission_profile": {"file_system": {"entries": [
            {"path": {"type": "path", "path": x}, "access": "write"} for x in w]}}})
        with contextlib.redirect_stdout(io.StringIO()):
            got = check_folder_read_only("t")
        checks.append((f"check-self --folder-read-only: {nm}に書ける turn → {'通す' if want else '止める'}", got is want))
    globals()["active_turn_record"] = lambda tid: ("t", {})
    with contextlib.redirect_stdout(io.StringIO()):
        checks.append(("check-self --folder-read-only: 権限の記録が読めなければ止める", check_folder_read_only("t") is False))
    globals()["active_turn_record"] = _record_saved
    _cli_saved = os.environ["CODEX_CLI_PATH"]
    os.environ["CODEX_CLI_PATH"] = os.path.join(tmp, "none")
    _bp = ct.BUNDLE_PATHS if ct is not None else None
    if ct is not None:
        ct.BUNDLE_PATHS = ()
    import shutil as _sh0
    if not _sh0.which("codex"):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = launch(args(writer=None, sealed=True, network=False, daemon_reason=None))
        checks.append(("封印 + app: CLI が無ければ入力欄の経路へ落ちず止まる", rc == 4))
    os.environ["CODEX_CLI_PATH"] = _cli_saved
    if ct is not None:
        ct.BUNDLE_PATHS = _bp
    # a board worker: the rule is installed first; without it the daemon runs the thread only with a reason
    tool = os.path.join(tmp, "rule-tool.py")
    Path(tool).write_text("import sys\nprint('rule probe')\nsys.exit(1)\n", encoding="utf-8")
    os.environ["CODEX_APP_LAUNCH_BOARD_RULE_TOOL"] = tool
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = launch(args(writer=None, daemon_reason=None, allow_board_engine=os.path.join(tmp, "board.py")))
    checks.append(("掲示板の規則が入らず理由も無ければ起こさない", rc == 2))
    for rc_tool, want_writer in ((0, "app"), (1, "daemon")):
        Path(tool).write_text(f"import sys\nprint('rule probe')\nsys.exit({rc_tool})\n", encoding="utf-8")
        os.environ["CODEX_APP_LAUNCH_BOARD_RULE_TOOL"] = tool
        log.clear()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = launch(args(writer=None, allow_board_engine=os.path.join(tmp, "board.py")))
        o = json.loads(buf.getvalue().strip().splitlines()[-1])
        checks.append((f"掲示板の規則が{'入った' if rc_tool == 0 else '入らない'} → 書き手 = {want_writer}",
                       rc == 0 and o["writer"] == want_writer and o.get("board_rule") == "rule probe"
                       and (bool(log) == (want_writer == "daemon"))))
    os.environ.pop("CODEX_APP_LAUNCH_BOARD_RULE_TOOL")
    Path(flog).write_text("", encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = continue_thread(argparse.Namespace(thread="held-by-app", prompt_file=pf, effort=None, host=None, no_reveal=True,
                                                writer=None, daemon_reason="selftest"))
    q = [json.loads(x) for x in Path(flog).read_text(encoding="utf-8").splitlines() if '"queue"' in x]
    checks.append(("continue: アプリが書き手の thread は daemon が断る → 予約に回す", rc == 0 and len(q) == 1
                   and q[0]["queue"] == "held-by-app"))
    Path(flog).write_text("", encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = continue_thread(argparse.Namespace(thread="plain", prompt_file=pf, effort=None, host=None, no_reveal=False,
                                                writer=None, daemon_reason=None))
    q = [json.loads(x) for x in Path(flog).read_text(encoding="utf-8").splitlines() if '"queue"' in x]
    checks.append(("continue の既定: 予約してアプリに走らせる", rc == 0 and len(q) == 1 and q[0]["queue"] == "plain"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = continue_thread(argparse.Namespace(thread="plain", prompt_file=pf, effort=None, host=None, no_reveal=True,
                                                writer=None, daemon_reason=None))
    checks.append(("continue: 理由の無い daemon は送らない", rc == 2))
    os.environ.pop("CAL_FAKE_LOG")
    os.environ.pop("CODEX_APP_LAUNCH_SOCKET")
    os.environ["CODEX_CLI_PATH"] = os.path.join(tmp, "none")
    if ct is not None:
        ct.BUNDLE_PATHS = ()
    import shutil as _sh
    if not _sh.which("codex"):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = launch(args(json=False))
        checks.append(("daemon 無し → 本人が押す deep link (exit 4)", rc == 4 and "codex://threads/new?" in buf.getvalue()))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = launch(args(json=False, writer="app"))
        checks.append(("CLI 無し (書き手 = app) → 本人が押す deep link (exit 4)", rc == 4 and "codex://threads/new?" in buf.getvalue()))
    # the model check of step 0 and the newest-of-a-family lookup (a newer version of the family goes on)
    checks.append(("model_verdict: 同じ版は通す", model_verdict("gpt-6.2-astra", "gpt-6.2-astra") == (True, "")))
    ok_n, ln_n = model_verdict("gpt-6-astra", "gpt-6.2-astra")
    checks.append(("model_verdict: 同じ系統の新しい版は通し、 note に書く 1 行を返す (今回の 6 → 6.2)",
                   ok_n and "より新しい gpt-6.2-astra" in ln_n and "note" in ln_n))
    checks.append(("model_verdict: 古い版・系統違い・形の違う id は止める",
                   not model_verdict("gpt-6.2-astra", "gpt-6.1-astra")[0] and not model_verdict("gpt-6.2-sol", "gpt-6.2-astra")[0]
                   and "系統が違う" in model_verdict("gpt-6.2-sol", "gpt-6.2-astra")[1]
                   and not model_verdict("gpt-6.2-astra", "gpt-reserve")[0] and not model_verdict("gpt-6.2-astra", "?")[0]))
    checks.append(("model_verdict: 系統の語は同じ系統のどの版も通し、 別の系統は止める",
                   model_verdict("astra", "gpt-6-astra")[0] and model_verdict("Astra", "gpt-6.2-astra")[0]
                   and not model_verdict("sol", "gpt-6.2-astra")[0]))
    checks.append(("model_verdict: 版の比べ方は数 (6.10 > 6.9、 6.1 > 6)", model_verdict("gpt-6.9-sol", "gpt-6.10-sol")[0]
                   and model_verdict("gpt-6-sol", "gpt-6.1-sol")[0] and not model_verdict("gpt-6.1-sol", "gpt-6-sol")[0]))
    mc = os.path.join(tmp, "models_cache.json")
    Path(mc).write_text(json.dumps({"models": [
        {"slug": "gpt-6.2-sol", "visibility": "list"}, {"slug": "gpt-6.2-astra", "visibility": "list"},
        {"slug": "gpt-6.3-astra", "visibility": "hide"}, {"slug": "gpt-6-astra", "visibility": "list"},
        {"slug": "gpt-6.1-sol", "visibility": "list"}, {"slug": "gpt-reserve", "visibility": "list"}]}), encoding="utf-8")
    checks.append(("best_model: 一覧に出る系統の最新 (hide は数えない)", best_model("astra", mc) == ("gpt-6.2-astra", "")
                   and best_model("SOL", mc) == ("gpt-6.2-sol", "")))
    checks.append(("best_model: 系統が無い・一覧が読めない = 分からない (推測しない)", best_model("luna", mc)[0] == ""
                   and "luna" in best_model("luna", mc)[1] and best_model("astra", os.path.join(tmp, "none.json"))[0] == ""))
    _home = os.environ.get("CODEX_HOME")
    os.environ["CODEX_HOME"] = tmp
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = main(["best-model", "--family", "astra"])
    checks.append(("best-model の CLI: 1 行の id と exit 0", rc == 0 and buf.getvalue().strip() == "gpt-6.2-astra"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = main(["best-model", "--family", "luna"])
    checks.append(("best-model の CLI: 分からなければ exit 1", rc == 1))
    if ct is not None:
        checks.extend(_selftest_worker_policy(Path(tmp)))
    if _home is None:
        os.environ.pop("CODEX_HOME")
    else:
        os.environ["CODEX_HOME"] = _home
    if ct is not None:
        _rows, _tid = ct.thread_rows, os.environ.get("CODEX_THREAD_ID")
        os.environ["CODEX_THREAD_ID"] = "t-self"
        for rec_m, rec_e, ask_m, ask_e, want_rc, want_txt in (
                ("gpt-6.2-astra", "xhigh", "gpt-6-astra", "xhigh", 0, "より新しい"),
                ("gpt-6.2-astra", "xhigh", "gpt-6.2-sol", "xhigh", 1, "系統が違う"),
                ("gpt-6-astra", "xhigh", "gpt-6.2-astra", "xhigh", 1, "より古い"),
                ("gpt-6.2-astra", "high", "gpt-6-astra", "xhigh", 1, "effort が違う")):
            ct.thread_rows = lambda ids=None, _m=rec_m, _e=rec_e: [{"model": _m, "reasoning_effort": _e}]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check_self(argparse.Namespace(model=ask_m, effort=ask_e))
            checks.append((f"check-self: 記録 {rec_m}/{rec_e}・頼み {ask_m}/{ask_e} → exit {want_rc}",
                           rc == want_rc and want_txt in buf.getvalue()
                           and (rc == 0 or "続ける" not in buf.getvalue())))   # a stop never says "go on"
        ct.thread_rows = _rows
        if _tid is None:
            os.environ.pop("CODEX_THREAD_ID")
        else:
            os.environ["CODEX_THREAD_ID"] = _tid
    srv.close()
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    return 0 if all(ok for _, ok in checks) else 1


def _selftest_worker_policy(tmp):
    import contextlib
    import io
    from unittest.mock import patch

    root = tmp / "policy" / "agent-board"
    outbox = root / ".local" / "outbox"
    outbox.mkdir(parents=True)
    (root / "board.json").write_text('{"codex_model_policy":true}', encoding="utf-8")
    models = [{"slug": model, "visibility": "list", "supported_reasoning_levels": [{"effort": effort}]}
              for model, effort in [("gpt-6-astra", "xhigh"), ("gpt-6.1-sol", "xhigh"), ("gpt-6.2-sol", "xhigh")]]
    (tmp / "models_cache.json").write_text(json.dumps({"models": models}), encoding="utf-8")
    tid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    launch_path = outbox / "fixture.launch.json"
    launch = {"request_id": "fixture", "codex_thread": tid, "surface": "codex-app", "effort": "xhigh", "model": "gpt-6-astra"}

    def blocked(actual, current_effort, prompt="Continue the work", hook_model=None):
        event = {"hook_event_name": "UserPromptSubmit", "session_id": tid, "model": hook_model or actual, "prompt": prompt}
        buf = io.StringIO()
        with patch.object(sys, "stdin", io.StringIO(json.dumps(event))), contextlib.redirect_stdout(buf), \
                patch.object(ct, "thread_rows", return_value=[{"model": actual, "reasoning_effort": current_effort}]):
            check_prompt()
        return bool(buf.getvalue() and json.loads(buf.getvalue())["decision"] == "block")

    with patch.dict(os.environ, {"AGENT_BOARD_WORKSPACE": str(root.parent), "CODEX_HOME": str(tmp)}):
        launch_path.write_text(json.dumps(launch), encoding="utf-8")
        legacy = blocked("gpt-6-astra", "xhigh")
        wrap = not blocked("gpt-6.2-sol", "xhigh", "/wrap")
        launch["model_policy"] = {"work": "chore", "mode": "latest", "selector": "sol"}
        launch_path.write_text(json.dumps(launch), encoding="utf-8")
        latest = (blocked("gpt-6-astra", "xhigh") and blocked("gpt-6.1-sol", "xhigh") and blocked("gpt-6.2-sol", "high")
                  and blocked("gpt-6.2-sol", "xhigh", hook_model="gpt-6-astra") and not blocked("gpt-6.2-sol", "xhigh"))
        launch["model_policy"] = {"work": "chore", "mode": "exact", "selector": "gpt-6.1-sol"}
        launch_path.write_text(json.dumps(launch), encoding="utf-8")
        pinned = blocked("gpt-6.2-sol", "xhigh") and not blocked("gpt-6.1-sol", "xhigh")
        rollout = tmp / "sessions" / "2026" / "11" / "28" / f"rollout-test-{tid}.jsonl"
        rollout.parent.mkdir(parents=True)
        events = [{"type": "event_msg", "payload": {"type": "task_started", "turn_id": "turn-1"}},
                  {"type": "turn_context", "payload": {"turn_id": "turn-1", "model": "gpt-6-astra", "effort": "xhigh"}},
                  {"type": "event_msg", "payload": {"type": "thread_settings_applied", "thread_settings": {"model": "gpt-6.2-sol"}}}]
        rollout.write_text("\n".join(map(json.dumps, events)) + "\n", encoding="utf-8")
        active = active_worker_runtime(tid) == ("gpt-6-astra", "xhigh")
        from argparse import Namespace
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        source_turn = "00000000-0000-4000-8000-000000000001"
        next_turn = "00000000-0000-4000-8000-000000000002"

        def route(turn, model, *, origin=None, queued=False, stored="gpt-6.2-sol"):
            args = Namespace(operation="wrap-close", family="sol", effort="xhigh",
                             after_turn=origin, queued=queued)
            with patch.dict(os.environ, {"CODEX_THREAD_ID": tid}), \
                 patch(__name__ + ".active_turn_context", return_value=(turn, model, "xhigh")), \
                 patch.object(ct, "thread_rows", return_value=[{"model": stored, "reasoning_effort": "xhigh"}]), \
                 redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()):
                return {"action": "hold"} if wrap_route(args) else json.loads(output.getvalue())

        send = route(source_turn, "gpt-6-astra")
        handoff = wrap_handoff_prompt("wrap-close", source_turn)
        correct_send = send.get("arguments") == {"threadId": tid, "model": "gpt-6.2-sol", "thinking": "xhigh", "prompt": handoff}
        ready = route(next_turn, "gpt-6.2-sol", origin=source_turn)["action"] == "wrap"
        steer = route(source_turn, "gpt-6-astra", origin=source_turn)
        stops = all(result["action"] == "hold" for result in (
            route(next_turn, "gpt-6-astra", origin=source_turn),
            route(source_turn, "gpt-6-astra", origin=source_turn, queued=True),
            route(source_turn, "gpt-6-astra", origin=source_turn, stored="gpt-6-astra")))
        prompt_scope = (is_wrap_handoff(handoff) and is_wrap_handoff(wrap_handoff_prompt("wrap", source_turn, queued=True))
                        and not is_wrap_handoff(handoff + "\nother work") and not is_wrap_handoff("/wrap\nwrap-model-from: unknown"))
    return [("wrap-route: preserve operation and resolve model, effort and thread", correct_send),
            ("wrap-route: verify the new turn before wrap", ready),
            ("wrap-route: distinguish same-turn steering and stop repeated or wrong-model handoffs",
             steer.get("action") == "queue" and steer.get("prompt") == wrap_handoff_prompt("wrap-close", source_turn, queued=True) and stops),
            ("wrap-route: only exact receipt syntax selects the wrap entry", prompt_scope),
            ("legacy worker: no prompt before reconciliation", legacy), ("standalone wrap retains its own gate", wrap),
            ("latest worker: separate family, version, effort and hook-model checks", latest),
            ("owner pin: preserve the exact version on resume", pinned),
            ("assignment turn uses actual context after mutable settings changed", active)]


def main(argv=None) -> int:
    import argparse
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["--selftest"]:
        return _selftest()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--cwd", required=True)
    s.add_argument("--prompt-file", required=True)
    s.add_argument("--model")
    policy = s.add_mutually_exclusive_group()
    policy.add_argument("--latest-family")
    policy.add_argument("--exact-model", action="store_true")
    s.add_argument("--effort", choices=EFFORTS)
    s.add_argument("--sandbox", default="workspace-write", choices=["read-only", "workspace-write", "danger-full-access"])
    s.add_argument("--approval", default="never", choices=["untrusted", "on-request", "never"])
    s.add_argument("--network", action="store_true", help="workspace-write の sandbox から network を開く (掲示板への投稿・文献を取る盲検など)")
    s.add_argument("--writable-root", action="append", default=[], help="cwd の外で書いてよい dir (繰り返し可。 掲示板の cache など)")
    s.add_argument("--name", help="アプリの一覧に出る題 (既定 = 起動文の先頭)")
    s.add_argument("--host", help="起こす機械の名前。 この機械でなければ止める")
    s.add_argument("--sealed", action="store_true", help="封じた sandbox: cwd の外の指示 file を読むなら起こさない")
    s.add_argument("--no-reveal", action="store_true", help="アプリに開かせない (一覧には載らない。 書き手 = daemon)")
    s.add_argument("--writer", choices=["app", "daemon"],
                   help="thread を走らせる側 (既定 = app。 --no-reveal なら daemon。 daemon は --daemon-reason が要る)")
    s.add_argument("--daemon-reason", help="アプリに出ない形で起こす理由 (env CODEX_DAEMON_REASON でも可)")
    s.add_argument("--allow-board-engine", help="掲示板の worker: この board.py の worker の subcommand を sandbox の外で"
                   "走らせる Codex の規則が無ければ入れる (setup-codex-board-rule.py)")
    s.add_argument("--app-project", metavar="NAME", help="アプリのローカルプロジェクト NAME の下に並べる: 窓は登録フォルダで"
                   "起こし、 書ける場所は --cwd と --writable-root だけにする")
    s.add_argument("--record", help="掲示板の launch 記録 (json) に thread id・機械・時刻・書き手を書き足す")
    s.add_argument("--json", action="store_true")
    n = sub.add_parser("continue")
    n.add_argument("--thread", required=True, help="thread id か一意な先頭")
    n.add_argument("--prompt-file", required=True)
    n.add_argument("--effort", choices=EFFORTS)
    n.add_argument("--host")
    n.add_argument("--no-reveal", action="store_true")
    n.add_argument("--writer", choices=["app", "daemon"], help="次の turn を走らせる側 (既定 = app = 予約)")
    n.add_argument("--daemon-reason", help="daemon で走らせる理由 (env CODEX_DAEMON_REASON でも可)")
    n.add_argument("--board-root")
    q = sub.add_parser("queue")
    q.add_argument("--thread", required=True)
    q.add_argument("--message", required=True)
    q.add_argument("--board-root", required=True)
    sub.add_parser("check-prompt")
    r = sub.add_parser("rpc")
    r.add_argument("method", help="app-server の method (例 thread/loaded/list)")
    r.add_argument("params", nargs="?", help="params の JSON (既定 {})")
    c = sub.add_parser("check-self")
    c.add_argument("--model", required=True)
    c.add_argument("--effort", choices=EFFORTS)
    c.add_argument("--board-root")
    c.add_argument("--folder-read-only", action="store_true",
                   help="--app-project で起こした窓: いまの turn が作業フォルダ自体に書けるなら止める")
    policy = c.add_mutually_exclusive_group()
    policy.add_argument("--latest-family")
    policy.add_argument("--exact-model", action="store_true")
    wr = sub.add_parser("wrap-route")
    wr.add_argument("operation", choices=("wrap", "wrap-close"))
    wr.add_argument("--family", required=True)
    wr.add_argument("--effort", choices=EFFORTS, required=True)
    wr.add_argument("--after-turn")
    wr.add_argument("--queued", action="store_true")
    bm = sub.add_parser("best-model")
    bm.add_argument("--family", required=True, help="系統の語 (astra / sol / …)")
    bm.add_argument("--json", action="store_true")
    bm.add_argument("--effort", choices=EFFORTS)
    k = sub.add_parser("compose-link")
    k.add_argument("--cwd", required=True)
    k.add_argument("--prompt-file", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "start":
        return launch(a)
    if a.cmd == "continue":
        return continue_thread(a)
    if a.cmd == "queue":
        return queue_checked(a)
    if a.cmd == "check-prompt":
        return check_prompt()
    if a.cmd == "rpc":
        return rpc(a)
    if a.cmd == "check-self":
        return check_self(a)
    if a.cmd == "wrap-route":
        return wrap_route(a)
    if a.cmd == "best-model":
        return best_model_cmd(a)
    print(compose_url(os.path.realpath(os.path.expanduser(a.cwd)), Path(a.prompt_file).read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
