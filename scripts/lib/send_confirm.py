#!/usr/bin/env python3
"""send_confirm.py — 送信の道具 (メール・チャット) が、 人の確認を通った起動だけを送るための部品。

なぜ: 送る前に人に聞く hook は command の文を読んで決めるので、 読めない書き方 (別の file・Makefile・npm run・python の中からの起動) が残る。
送る直前に道具が自分で確かめれば、 書き方に依らない。 一般則 = conventions/gmail-sending.md#hook-keeps-ask-on-expansion。

形:
  1. hook が人に聞くとき、 `write_record` で記録を 1 つ書く (窓の id・command の id・道具・引数・引数が指す file の指紋)。
     引数は salt を足した sha256 だけを残す (宛先・本文の字を file に残さない)。
  2. 道具は、 送ると決まった所で `gate(<道具の名>)` を 1 回呼ぶ。 エージェントの窓の中で起動されたときだけ、 記録と照らす:
       同じ窓の記録がある / その command の結果がまだ会話記録に無い (= 断られていない・終わっていない) / 道具と引数が同じ /
       引数が指す file の中身が、 聞いたときと同じ / その組をまだ使っていない
     全部そろえば使用済みにして通す。 1 つでも違えば断る (exit 16)。
  3. 窓の外 (定期の仕事・人が端末で打つ) なら、 何も照らさずに通す。

断るかどうか = 下の ENFORCE。 False の間は断らず、 「断るはずだった」 を log に書くだけ。
確認なしで送ってよい宛先 (自分だけの知らせの channel など) = 個人層の send-confirm.json の `open_keys` (id) か `open_keys_from` (id の在る file)。 道具が `gate(..., open_key=<宛先>)` で渡す。
時間だけでは切らない (画面が出てから人が押すまで何時間もかかることがある)。 上限は MAX_AGE_H。

置き場 = ~/.claude/state/send-confirm/ (試験は SEND_CONFIRM_STATE で替える)。 file は本人だけが読める (0600)。
検査 = `python3 send_confirm.py --selftest` + 壊した版 = scripts/send_confirm.mutants.json。
"""
import glob as _glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

ENFORCE = False                                      # True にすると断る。 入れる前に、 全部の機械の log で定期の仕事の「断るはずだった」 が 0 を見る
VERSION = 1
MAX_AGE_H = 24
REFUSED = 16                                         # 断ったときの終了値
FILE_OPTS = {"--body-file", "--content-file", "--draft-file", "--batch", "--attach"}       # 値が file の option (聞くときに無ければ、 中身を見せていない)
LOOSE_OPTS = {"--ack-related", "--ack-newer"}        # 値を取り、 送る中身と宛先を変えない option = 記録からも照合からも外す
NESTED = (".json", ".yaml", ".yml")                  # 中に書いた path の file も指紋に入れる種類 (続けて送る一覧・送る中身の指定)
MAX_NESTED, MAX_LIST = 400, 2_000_000


# -- 置き場と log --------------------------------------------------------------------------------
def state_dir():
    return os.environ.get("SEND_CONFIRM_STATE") or os.path.expanduser("~/.claude/state/send-confirm")


def _write(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def note(**row):
    """log に 1 行足す (宛先・本文は書かない)。 書けなくても送信は止めない"""
    try:
        p = os.path.join(state_dir(), "log.jsonl")
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        if os.path.exists(p) and os.path.getsize(p) > 1_000_000:
            os.replace(p, p + ".1")
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": int(time.time()), **row}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _sweep(root, days=7):
    """古い記録と使用済みの印を消す"""
    old = time.time() - days * 86400
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            try:
                if not f.startswith("log.jsonl") and os.path.getmtime(p) < old:
                    os.remove(p)
            except OSError:
                pass


# -- 窓の中か外か --------------------------------------------------------------------------------
def processes():
    """pid → (親の pid, 始まった時刻, program)。 読めなければ空"""
    try:
        out = subprocess.run(["ps", "-axo", "pid=,ppid=,lstart=,comm="], capture_output=True, text=True, timeout=10,
                             env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    got = {}
    for ln in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\w+\s+\w+\s+\d+\s+[\d:]+\s+\d+)\s+(.*)$", ln)
        if m:
            got[int(m.group(1))] = (int(m.group(2)), m.group(3), m.group(4).strip())
    return got


def ancestors(table, pid=None):
    """自分から親へ順に [(pid, 始まった時刻, program)]"""
    out, pid = [], os.getpid() if pid is None else pid
    while pid in table and len(out) < 60 and pid not in [x[0] for x in out]:
        out.append((pid,) + table[pid][1:])
        pid = table[pid][0]
    return out


def is_agent(program):
    return os.path.basename(program) == "claude" or "/claude/versions/" in program


def where(environ, chain):
    """エージェントの窓の中で起動されたか。 印 = 環境変数か、 親をたどって在る claude の process (大文字の Claude = アプリそのものは数えない)"""
    if environ.get("CLAUDECODE") or environ.get("CLAUDE_CODE_SESSION_ID"):
        return "inside"
    return "inside" if any(is_agent(c[2]) for c in chain) else "outside"


# -- 指紋 ----------------------------------------------------------------------------------------
def nfc(text):
    """濁点を分けて持つ字を合わせる (macOS の zsh は、 * で当てた file 名を合わせた字で渡す)"""
    return unicodedata.normalize("NFC", text)


def digest(salt, text):
    return hashlib.sha256(f"{salt}\0{nfc(text)}".encode("utf-8", "surrogateescape")).hexdigest()[:32]


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def _named(path):
    """一覧の file の中に書いてある、 path でありうる字 (yaml は字面で拾う = 読む側の python に yaml が在るかに依らない)"""
    if not path.lower().endswith(NESTED) or os.path.getsize(path) > MAX_LIST:
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    try:
        return list(_strings(json.loads(text)))
    except ValueError:
        got = [a or b for a, b in re.findall(r"\"([^\"\n]+)\"|'([^'\n]+)'", text)]
        got += [x.split(": ", 1)[-1].strip() for x in re.split(r"[\[\]{},\n]", text)]      # 1 行に並べた形 [a.pdf, b.pdf]・{to: a, body_file: b.txt}
        for ln in text.splitlines():
            v = re.sub(r"^(?:[\w.\-]+\s*:\s+)", "", re.sub(r"^\s*(?:-\s+)*", "", ln))
            got.append(re.split(r"\s+#", v)[0].strip())
        return [x for x in got if x]


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def forms(text):
    """path でありうる字: そのまま / 名=path (--opt=path も) / 名:path (本文に埋める画像など)"""
    return [text] + [text.split(c, 1)[1] for c in "=:" if c in text]


def fingerprint(path, cwd):
    """file の中身の指紋。 一覧の file なら、 中に名のある file の中身も入れる (一覧はそのままで、 指す先の本文だけを替える形を見分ける)。
    相対の名は、 今の dir と一覧の dir の両方で読む (どちらから読むかは道具ごとに違う)"""
    h = [_sha(path)]
    seen = set()
    for s in [t for x in _named(path)[:4000] for t in forms(x)]:
        if not s or len(s) > 1000 or "\0" in s:
            continue
        for base in (cwd or "/", os.path.dirname(path)):
            p = os.path.normpath(os.path.join(base, os.path.expanduser(s)))
            if p != path and p not in seen and len(seen) < MAX_NESTED and os.path.isfile(p):
                seen.add(p)
                h.append(_sha(p))
    return hashlib.sha256("\n".join(h).encode()).hexdigest()[:32]


def as_file(arg, cwd):
    """引数が指す、 在る file の path (--opt=path・名=path の形も)。 無ければ None"""
    for t in forms(arg):
        if t and len(t) < 1000 and "\0" not in t and "\n" not in t:
            p = os.path.normpath(os.path.join(cwd or "/", os.path.expanduser(t)))
            if os.path.isfile(p):
                return p
    return None


def strip_loose(argv):
    """送る中身を変えない option と、 その値を除く"""
    out, skip = [], False
    for a in argv:
        if skip:
            skip = False
        elif a in LOOSE_OPTS:
            skip = True
        elif a.split("=", 1)[0] not in LOOSE_OPTS:
            out.append(a)
    return out


# -- 記録を書く (hook の側) ------------------------------------------------------------------------
def describe(send, salt, background=False):
    """1 つの起動 = {tool, args: [語ごとに、 取りうる値の一覧 / None (読めない) / {"spread": [分かる中身]} (配列など、 0 個以上の引数になる語)], cwds, written: 同じ command の中で書く file の path の集合,
    back: 後ろに & が付く, veiled: 起動の文そのものが別の file に在る} を、 記録の形に直す。
    unread = 人に見せた画面と、 送る中身が同じだと言えない理由"""
    args, files, unread = [], {}, []
    cwds = [c for c in send.get("cwds") or [] if c] or [None]
    prev = ""
    written = {nfc(p) for p in send.get("written") or ()}
    for vals in send["args"]:
        if prev in LOOSE_OPTS:                       # 送る中身を変えない option の値
            prev = ""
            continue
        if isinstance(vals, dict):                   # 中身を変えない option だけの配列なら、 そのまま通す (ほかの物が届けば、 照らすときに数が合わない)
            if any(strip_loose(v.split()) for v in vals["spread"] or ["?"]):
                unread.append("配列や $@ で渡す引数の中身が、 打つまで分からない")
            prev = ""
            continue
        if vals and all(v.split("=", 1)[0] in LOOSE_OPTS for v in vals):
            prev = vals[0] if "=" not in vals[0] else ""
            continue
        if vals is None:
            args.append(None)
            unread.append(f"{prev or '引数'} の中身が、 打つまで分からない")
            prev = ""
            continue
        args.append([digest(salt, v) for v in vals])
        for v in vals:
            opt, _, val = v.partition("=") if re.match(r"--[\w-]+=", v) else (prev, "", v)
            for c in cwds:
                p = os.path.normpath(os.path.join(c or "/", os.path.expanduser(val)))
                f = as_file(v, c)
                if nfc(p) in written:
                    unread.append(f"{opt or '引数'} の file を、 同じ command の中で書いている")
                elif f:
                    files.setdefault(digest(salt, v), []).append(fingerprint(f, c))
                elif opt in FILE_OPTS:
                    unread.append(f"{opt} の file がまだ無い")
        prev = vals[0] if len(vals) == 1 and vals[0].startswith("--") and "=" not in vals[0] else ""
    if send.get("veiled"):
        unread.append("送信の文そのものが、 画面に出ない file の中に在る")
    if background or send.get("back"):
        unread.append("背景で走らせる形 (送る前に command が終わったことになる)")
    return {"tool": key(send["tool"]), "args": args, "files": files, "unread": sorted(set(unread))}


def write_record(session, call, transcript, sends, background=False, kind=""):
    """人に聞く直前に hook が呼ぶ。 kind = 書く hook の名 (1 つの command に 2 つの hook が別々に聞くとき、 記録を消し合わない)。 返り値 = 書いた path"""
    salt = os.urandom(16).hex()
    root = state_dir()
    _sweep(root)
    size = os.path.getsize(transcript) if transcript and os.path.isfile(transcript) else 0
    p = os.path.join(root, "asked", _name(session), _name(call) + (f".{_name(kind)}" if kind else "") + ".json")
    _write(p, {"v": VERSION, "call": call, "at": time.time(), "transcript": transcript or "", "from": size, "salt": salt,
               "sends": [describe(s, salt, background) for s in sends]})
    return p


def key(tool):
    """道具の名 (置き場と .py を外す = 打ち方が違っても同じ道具と読む)"""
    return re.sub(r"\.py$", "", os.path.basename(tool))


def _name(s):
    return re.sub(r"[^\w.-]", "_", s or "")[:120] or "none"


def unread_reasons(sends, background=False):
    """人に聞く前に止める理由 (ENFORCE のときに hook が使う)"""
    return sorted({r for s in sends for r in describe(s, "", background)["unread"]})


# -- 照らす (道具の側) ----------------------------------------------------------------------------
def finished(rec):
    """その command の結果が、 もう会話記録に在るか (= 人が断った・前に終わった)。 子の agent の記録も見る"""
    want = json.dumps(rec["call"])[1:-1].encode()
    t = rec.get("transcript") or ""
    for p, start in [(t, rec.get("from") or 0)] + [(q, 0) for q in _glob.glob(os.path.join(_glob.escape(t[:-6]), "**", "*.jsonl"), recursive=True) if t.endswith(".jsonl")]:
        try:
            with open(p, "rb") as f:
                f.seek(start)
                for ln in f:
                    if want in ln and b'"tool_result"' in ln and re.search(rb'"tool_use_id"\s*:\s*"' + re.escape(want) + b'"', ln):
                        return True
        except OSError:
            continue
    return False


def matches(rec, send, argv, cwd):
    """記録の 1 つの起動と、 届いた引数が同じか。 同じなら ""、 違えばその理由"""
    if send["unread"]:
        return "確認の画面に中身が出ていなかった: " + "、 ".join(send["unread"])
    argv = strip_loose(argv)
    if len(send["args"]) != len(argv):
        return "引数の数が、 確認の画面に出た command と違う"
    for want, got in zip(send["args"], argv):
        if want is not None and digest(rec["salt"], got) not in want:
            return "引数 (宛先・件名など) が、 確認の画面に出た command と違う"
    for want, got in zip(send["args"], argv):
        f = as_file(got, cwd) if want is not None else None
        if f and fingerprint(f, cwd) not in send["files"].get(digest(rec["salt"], got), []):
            return "引数が指す file の中身が、 確認の画面を出した後に変わった"
    return ""


def _take(root, session, call, n, key):
    """この組を使用済みにする。 もう使われていれば False"""
    p = os.path.join(root, "used", _name(session), f"{_name(call)}.{n}.{key}")
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    try:
        os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        return True
    except FileExistsError:
        return False


def look(tool, argv, cwd, session, now=None):
    """記録と照らす。 (通すか, 理由)"""
    if not session:
        return False, "窓の id が読めない"
    root, now = state_dir(), now or time.time()
    why, rank = "この窓に、 確認の画面を通った記録が無い", 0

    def worse(text, r):
        nonlocal why, rank
        if r >= rank:
            why, rank = text, r
    for p in sorted(_glob.glob(os.path.join(_glob.escape(os.path.join(root, "asked", _name(session))), "*.json")), key=os.path.getmtime, reverse=True):
        try:
            with open(p, encoding="utf-8") as f:
                rec = json.load(f)
            sends = [(n, s) for n, s in enumerate(rec["sends"]) if s["tool"] == key(tool)]
        except (OSError, ValueError, KeyError):
            continue
        if not sends:
            continue
        if now - rec["at"] > MAX_AGE_H * 3600:
            worse(f"確認の画面の記録が {MAX_AGE_H} 時間より古い", 1)
            continue
        if finished(rec):
            worse("前の確認は、 もう終わったか断られた command のもの", 2)
            continue
        for n, s in sends:
            bad = matches(rec, s, argv, cwd)
            if bad:
                worse(bad, 3)
            elif _take(root, session, rec["call"], n, digest(rec["salt"], "\0".join(argv))[:16]):
                return True, ""
            else:
                worse("この確認は、 もう 1 回使った", 4)
    return False, why


def open_keys():
    """確認なしで送ってよい宛先 (個人層の send-confirm.json)"""
    p = os.environ.get("SEND_CONFIRM_CONFIG")
    if not p:
        here = os.path.dirname(os.path.realpath(__file__))
        env = os.environ.get("CLAUDE_PERSONAL_LAYER")
        root = os.path.normpath(os.path.join(here, "..", "..", ".."))
        found = [env] if env else [d for d in sorted(_glob.glob(os.path.join(_glob.escape(root), "*"))) if os.path.isfile(os.path.join(d, ".claude-personal-layer"))]
        p = os.path.join(found[0], "send-confirm.json") if len(found) == 1 else ""
    got = set()
    try:
        with open(p, encoding="utf-8") as f:
            conf = json.load(f)
        got |= {str(k) for k in conf.get("open_keys", [])}
        for ref in conf.get("open_keys_from", []):   # "<同じ dir から見た json の file>#<a.b.c>" = id の正本が別の file に在るとき (写しを持たない)
            name, _, keys = ref.partition("#")
            with open(os.path.join(os.path.dirname(p), name), encoding="utf-8") as f:
                x = json.load(f)
            for k in keys.split("."):
                x = x[k]
            got.add(str(x))
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        pass                                         # 読めない分は「確認の要る宛先」 のまま
    return got


def decide(tool, argv, cwd, environ, table, open_key=None):
    """(窓の内外, 判定, 理由)。 判定 = pass / refuse"""
    chain = ancestors(table)
    side = where(environ, chain)
    if side == "outside":
        return side, "pass", ""
    if open_key is not None and str(open_key) in open_keys():
        return side, "pass", "確認の要らない宛先"
    root = state_dir()
    for pid, born, _ in chain:                       # 照らし終えた道具の中から呼ばれた道具 (入口で 1 回だけ照らす)
        try:
            with open(os.path.join(root, "granted", str(pid)), encoding="utf-8") as f:
                if json.load(f)["born"] == born:
                    return side, "pass", "親の道具で確かめ済み"
        except (OSError, ValueError, KeyError):
            continue
    ok, why = look(tool, argv, cwd, environ.get("CLAUDE_CODE_SESSION_ID"))
    if ok and chain:
        _write(os.path.join(root, "granted", str(chain[0][0])), {"born": chain[0][1], "tool": tool})
    return side, "pass" if ok else "refuse", why


def gate(tool, argv=None, open_key=None):
    """道具が、 送ると決まった所で 1 回呼ぶ。 通せないときは理由を出して exit 16 (ENFORCE が False の間は log だけ)"""
    argv = sys.argv[1:] if argv is None else list(argv)
    environ = dict(os.environ)
    try:
        side, verdict, why = decide(tool, argv, os.getcwd(), environ, processes(), open_key)
    except Exception as e:                           # 部品の不調: 窓の外の仕事は止めない。 窓の中は確かめられないので断る
        side = where(environ, [])
        verdict, why = ("pass", "") if side == "outside" else ("refuse", f"確かめる部品が動かない ({type(e).__name__})")
    note(tool=key(tool), where=side, verdict=verdict, why=why, enforce=ENFORCE, session=(environ.get("CLAUDE_CODE_SESSION_ID") or "")[:8])
    if verdict == "refuse" and ENFORCE:
        print(f"[send-confirm] 送らなかった ({tool}): {why}。\n"
              "  直し方: 送信の道具を、 宛先・件名・本文の file を字で書いた 1 つの command で直接起動する。 確認の画面が出て、 許されれば 1 回だけ送れる。\n"
              "  本文の file は先に別の command で書いておく。 人が自分の端末で打つときは、 この確かめは無い。", file=sys.stderr)
        sys.exit(REFUSED)
    return verdict == "pass"


def status(days=14):
    """状態の報告に載せる要約 (この process から見た窓の内外・最後の記録・判定の数)。 宛先も本文も入らない"""
    root = state_dir()
    asked = [os.path.getmtime(p) for p in _glob.glob(os.path.join(_glob.escape(root), "asked", "*", "*.json"))]
    counts, refused = {}, []
    for f in ("log.jsonl.1", "log.jsonl"):
        try:
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                rows = [json.loads(x) for x in fh if x.strip().startswith("{")]
        except (OSError, ValueError):
            continue
        for r in rows:
            if time.time() - r.get("at", 0) < days * 86400:
                k = f"{r.get('tool')}|{r.get('where')}|{r.get('verdict')}"
                counts[k] = counts.get(k, 0) + 1
                if r.get("verdict") != "pass":
                    refused.append([time.strftime("%m-%d %H:%M", time.localtime(r["at"])), r.get("tool"), r.get("where"), r.get("why")])
    return {"v": VERSION, "enforce": ENFORCE, "where": where(dict(os.environ), ancestors(processes())),
            "last_asked": time.strftime("%Y-%m-%dT%H:%M", time.localtime(max(asked))) if asked else "", "counts": counts, "refused": refused[-10:]}


# -- 検査 ----------------------------------------------------------------------------------------
def selftest():
    import tempfile
    bad, total = [], []

    def ck(name, ok):
        total.append(name)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            bad.append(name)
    keep = {k: os.environ.get(k) for k in ("SEND_CONFIRM_STATE", "SEND_CONFIRM_CONFIG")}
    with tempfile.TemporaryDirectory() as td:
        td = os.path.realpath(td)
        os.environ["SEND_CONFIRM_STATE"] = os.path.join(td, "state")
        os.environ["SEND_CONFIRM_CONFIG"] = os.path.join(td, "conf.json")
        body, tr = os.path.join(td, "b.txt"), os.path.join(td, "t.jsonl")

        def put(p, t):
            with open(p, "w", encoding="utf-8") as f:
                f.write(t)
        put(body, "本文")
        put(tr, '{"old": "行"}\n')
        put(os.path.join(td, "ids.json"), '{"a": {"b": "88"}}')
        put(os.environ["SEND_CONFIRM_CONFIG"], '{"open_keys": ["77"], "open_keys_from": ["ids.json#a.b", "ids.json#a.none"]}')
        argv = ["--to", "a@example.com", "--subject", "件名", "--body-file", "b.txt", "--send"]
        inside = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "S1"}
        me = os.getpid()
        table = {me: (50, "T0", "python3"), 50: (1, "T1", "/bin/zsh"), 1: (0, "T2", "/sbin/launchd")}
        n = [0]

        def ask(a=argv, tool="mail.py", session="S1", **kw):
            n[0] += 1
            bg = kw.pop("background", False)
            return write_record(session, f"toolu_{n[0]}", tr, [{"tool": tool, "args": [x if x is None or isinstance(x, (list, dict)) else [x] for x in a], "cwds": [td], **kw}], bg)

        def go(a=argv, tool="mail.py", env=inside, t=table, key=None):
            for f in _glob.glob(os.path.join(td, "state", "granted", "*")):
                os.remove(f)
            return decide(tool, list(a), td, env, t, key)

        def clear():
            for f in _glob.glob(os.path.join(td, "state", "asked", "*", "*")):
                os.remove(f)
        # 窓の内と外
        ck("記録が無ければ、 窓の中では断る", go()[1] == "refuse")
        ck("窓の外は、 記録が無くても通す", go(env={})[:2] == ("outside", "pass"))
        ck("環境変数が無くても、 親に claude が居れば窓の中", go(env={}, t={**table, 50: (60, "T1", "/x/claude"), 60: (1, "T3", "/bin/zsh")})[0] == "inside")
        ck("版の番号の名の claude も窓の中", where({}, [(1, "", "/u/.local/share/claude/versions/2.1.9")]) == "inside")
        ck("アプリそのもの (Claude) だけなら外", where({}, [(1, "", "/Applications/Claude.app/Contents/MacOS/Claude")]) == "outside")
        ck("片方の環境変数だけでも窓の中", where({"CLAUDE_CODE_SESSION_ID": "S"}, []) == "inside" and where({"CLAUDECODE": "1"}, []) == "inside")
        # 通る便は 1 回だけ
        p = ask()
        ck("記録は本人だけが読める", oct(os.stat(p).st_mode & 0o777) == "0o600")
        with open(p, encoding="utf-8") as f:
            raw = f.read()
        ck("記録に宛先・件名の字が無い", "example.com" not in raw and "件名" not in raw)
        ck("確認した便は通る", go()[1] == "pass")
        ck("別の道具には使えない (名の .py は見ない)", go(tool="mail")[2] == "この確認は、 もう 1 回使った")
        ck("2 回目は断る", go()[1:] == ("refuse", "この確認は、 もう 1 回使った"))
        clear()
        # 差し替え
        ask()
        ck("宛先を変えた便は断る", go(["--to", "b@example.com"] + argv[2:])[1] == "refuse")
        ck("引数を足した便は断る", "数" in go(argv + ["--bcc"])[2])
        ck("別の道具には使えない", go(tool="chat.py")[1] == "refuse")
        ck("別の窓には使えない", go(env={**inside, "CLAUDE_CODE_SESSION_ID": "S2"})[1] == "refuse")
        ck("窓の id が無ければ断る", go(env={"CLAUDECODE": "1"})[1] == "refuse")
        put(body, "差し替えた本文")
        ck("画面を出した後に本文を変えた便は断る", "変わった" in go()[2])
        put(body, "本文")
        ck("本文を戻せば通る (断った回は使用済みにしない)", go()[1] == "pass")
        clear()
        # 終わった command・断られた command の記録
        ask()
        with open(tr, "a", encoding="utf-8") as f:
            f.write(json.dumps({"message": {"content": [{"type": "tool_result", "tool_use_id": f"toolu_{n[0]}", "is_error": True}]}}) + "\n")
        ck("結果がもう在る command の記録は使えない", "終わったか断られた" in go()[2])
        ask()
        with open(tr, "a", encoding="utf-8") as f:
            f.write(json.dumps({"message": {"content": [{"type": "tool_use", "id": f"toolu_{n[0]}"}, {"type": "tool_result", "tool_use_id": "toolu_x"}]}}) + "\n")
        ck("別の command の結果は数えない", go()[1] == "pass")
        ask()
        os.makedirs(os.path.join(td, "t", "subagents"))
        put(os.path.join(td, "t", "subagents", "a.jsonl"), json.dumps({"message": {"content": [{"type": "tool_result", "tool_use_id": f"toolu_{n[0]}"}]}}))
        ck("子の agent の記録に結果が在っても使えない", go()[1] == "refuse")
        clear()
        q = ask()
        with open(q, encoding="utf-8") as f:
            rec = json.load(f)
        _write(q, {**rec, "at": time.time() - 25 * 3600})
        ck("1 日より古い記録は使えない", "古い" in go()[2])
        _write(q, {**rec, "at": time.time() - 3 * 3600})
        ck("3 時間待った確認は通る", go()[1] == "pass")
        clear()
        # 読めない引数
        ask(argv[:5] + [None, "--send"])
        ck("本文の file の名が読めなければ断る", "分からない" in go()[2])
        clear()
        ask(argv[:6] + ["--ack-related", None, "--send"])
        ck("--ack-related の値だけ読めない便は通る", go(argv[:6] + ["--ack-related", "T-1", "--send"])[1] == "pass")
        clear()
        ask(argv[:6] + [{"spread": ["", "--ack-related "]}, "--send"])
        ck("--ack-related だけの配列は通る", go(argv[:6] + ["--ack-related", "T-1", "--send"])[1] == "pass")
        clear()
        ask(argv[:6] + [{"spread": ["", "--ack-related "]}, "--send"])
        ck("その配列に宛先が紛れていたら断る", "数" in go(argv[:6] + ["--ack-related", "T-1", "--bcc", "z@example.com", "--send"])[2])
        clear()
        ask(argv[:6] + [{"spread": []}, "--send"])
        ck("中身の分からない配列は断る", "配列" in go(argv)[2])
        clear()
        ask()
        ck("確認した便に --ack-newer=… が付いただけなら通る", go(argv + ["--ack-newer=9"])[1] == "pass")
        clear()
        ask(written={body})
        ck("本文の file を同じ command で書く便は断る", "同じ command" in go()[2])
        clear()
        ask(argv[:5] + ["none.txt", "--send"])
        ck("本文の file がまだ無い便は断る", "まだ無い" in go(argv[:5] + ["none.txt", "--send"])[2])
        clear()
        ask(background=True)
        ck("背景で走らせる便は断る", "背景" in go()[2])
        clear()
        # 輪で送る形と、 一覧で送る形
        ask(["--to", ["a@example.com", "b@example.com"], "--send"])
        two = [go(["--to", t, "--send"])[1] for t in ("a@example.com", "b@example.com", "a@example.com", "c@example.com")]
        ck("輪の便は、 値ごとに 1 回だけ通る", two == ["pass", "pass", "refuse", "refuse"])
        clear()
        for name, text in (("list.json", '[{"to": "a", "body_file": "b.txt"}]'), ("list.yaml", "- to: a\n  body_file: b.txt\n")):
            put(os.path.join(td, name), text)
            ask(["--batch", name, "--send"])
            put(body, "差し替え")
            ck(f"{name} の指す本文を変えたら断る", "変わった" in go(["--batch", name, "--send"])[2])
            put(body, "本文")
            ck(f"{name} がそのままなら通る", go(["--batch", name, "--send"])[1] == "pass")
            clear()
        os.makedirs(os.path.join(td, "sub"))
        put(os.path.join(td, "sub", "list.json"), '[{"to": "a", "body_file": "b.txt"}]')
        put(os.path.join(td, "sub", "b.txt"), "一覧の dir の本文")
        ask(["--batch", "sub/list.json", "--send"])
        put(os.path.join(td, "sub", "b.txt"), "差し替え")
        ck("今の dir に同じ名が在っても、 一覧の dir の本文を替えたら断る", "変わった" in go(["--batch", "sub/list.json", "--send"])[2])
        clear()
        put(os.path.join(td, "flow.yaml"), "- {to: a, attach: [b.txt, c.txt]}\n")
        put(os.path.join(td, "c.txt"), "添付")
        ask(["--batch", "flow.yaml", "--send"])
        put(os.path.join(td, "c.txt"), "差し替え")
        ck("1 行に並べた yaml の添付を替えたら断る", "変わった" in go(["--batch", "flow.yaml", "--send"])[2])
        clear()
        put(os.path.join(td, "list.json"), '[{"to": "a", "inline": "fig=c.txt"}]')
        for name, a in (("一覧の中の 名=path", ["--batch", "list.json", "--send"]), ("引数の 名=path", ["--image", "fig=c.txt", "--send"]), ("引数の 名:path", ["--image", "fig:c.txt", "--send"])):
            ask(a)
            put(os.path.join(td, "c.txt"), "差し替え " + name)
            ck(name + " の画像を替えたら断る", "変わった" in go(a)[2])
            clear()
        split, joined = unicodedata.normalize("NFD", "がぎ.pdf"), unicodedata.normalize("NFC", "がぎ.pdf")
        put(os.path.join(td, split), "添付")
        ask(["--attach", split, "--send"])
        ck("濁点を分けた名の記録に、 合わせた名が届いても通る", split != joined and go(["--attach", joined, "--send"])[1] == "pass")
        clear()
        for name, kw, a in (("後ろに & の付く便は断る", {"back": True}, argv), ("別の file に在る文の便は断る", {"veiled": True}, argv),
                            ("--body-file=… の本文を同じ command で書く便は断る", {"written": {body}}, ["--body-file=b.txt", "--send"]),
                            ("--body-file=… の本文がまだ無い便は断る", {}, ["--body-file=none.txt", "--send"])):
            ask(a, **kw)
            ck(name, "中身が出ていなかった" in go(a)[2])
            clear()
        for k, tool in (("mail", "mail.py"), ("chat", "chat.py")):      # 1 つの command に 2 つの hook
            write_record("S1", "toolu_two", tr, [{"tool": tool, "args": [["--send"]], "cwds": [td]}], kind=k)
        ck("2 つの hook の記録は、 消し合わない", [go(["--send"], tool=t)[1] for t in ("mail.py", "chat.py")] == ["pass", "pass"])
        clear()
        # 確認の要らない宛先・中で呼ぶ道具
        ck("決めた宛先は、 記録が無くても通る", go(key="77")[1] == "pass" and go(key=77)[1] == "pass")
        ck("別の file に在る id の宛先も通る", go(key="88")[1] == "pass")
        ck("決めていない宛先は通らない", go(key="78")[1] == "refuse")
        ask()
        go()
        kid = {**table, me: (40, "T9", "python3"), 40: (50, "T0", "python3")}
        _write(os.path.join(td, "state", "granted", "40"), {"born": "T0"})
        ck("照らし終えた道具の中からの起動は通る", decide("chat.py", ["--send"], td, inside, kid)[1] == "pass")
        _write(os.path.join(td, "state", "granted", "40"), {"born": "前の process"})
        ck("同じ番号の別の process の印は使わない", decide("chat.py", ["--send"], td, inside, kid)[1] == "refuse")
        # gate = 断る印・log
        global ENFORCE
        was, ENFORCE = ENFORCE, False
        env0, os.environ["CLAUDECODE"] = os.environ.get("CLAUDECODE"), "1"
        clear()
        try:
            ck("印が無い間は、 断らずに log だけ", gate("mail.py", argv) is False)
            st = status()
            ck("要約に「断るはずだった」 が出る", st["counts"].get("mail|inside|refuse") == 1 and st["refused"][0][1] == "mail" and st["enforce"] is False)
            ENFORCE = True
            err, sys.stderr = sys.stderr, open(os.devnull, "w")
            try:
                gate("mail.py", argv)
                ck("印が在れば断る", False)
            except SystemExit as e:
                ck("印が在れば断る", e.code == REFUSED)
            finally:
                sys.stderr.close()
                sys.stderr = err
        finally:
            ENFORCE = was
            os.environ.pop("CLAUDECODE") if env0 is None else os.environ.__setitem__("CLAUDECODE", env0)
        ck("process の表が読める", ancestors(processes())[:1] and ancestors(processes())[0][0] == me)
    for k, v in keep.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    print(f"send_confirm selftest: {'ALL PASS' if not bad else str(len(bad)) + ' failed'} ({len(total)} checks)")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    if sys.argv[1:] == ["--status"]:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        sys.exit(0)
    print(__doc__)
    sys.exit(64)
