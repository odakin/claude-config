"""printer_media — CUPS の queue の先にある印刷機本体に、 トレイの用紙を IPP で聞く (pdf-print-preflight.py の --printer と --hook が使う)。

なぜ: `lp -o media=A4` や PageSize の指定は、 本体 (操作パネル) の用紙サイズ設定を上書きしない機種がある (実測 = A4 の job が
本体設定どおり別サイズの紙に出た)。 IPP の Get-Printer-Attributes が返す media-ready / media-col-ready は、 本体が自分の
トレイについて持っている用紙サイズ = 機械で読める。 合わない設定のまま刷るのを、 user に確かめてもらう前に機械で止める
(user への確認の代わりにはしない = 下の限界。 conventions/office-automation.md#printer-media-ipp)。

読み方 (限界):
- 報告値は本体の設定であって、 紙を測った値とは限らない (トレイにサイズ検知の無い機種は設定をそのまま返す)。 一致は
  「本体の設定が PDF と同じ」 までで、 トレイの紙が本当にそのサイズかは言わない。 実測は「報告 A4 → A4 で出た」 の一致だけ
  = 本体の設定を変えたときに報告が追従するかは未検証。 違うサイズで出たと言われたら本体を見てもらう、 は変えない。
- queue の device-uri が機種の独自 backend (scheme が ipp / ipps でない) のときは、 URI から host と `/ipp/` の path を拾って
  ipp:// に組み直す (実測 = 独自 backend の queue でも本体は素の ipp:// に答えた)。 `dnssd://` (Bonjour の名前で引く queue) は
  広告名を `ippfind -N <名前> --print` で解いて、 返った URI に聞く (実測 = Bonjour の名前の queue で ipp://<host>.local:631 が返った)。
  組めない・名前が見つからない・答えが無い・ipptool や ippfind が無いときは「未確認」 を返し、 止めない (fail-open)。
  名前が見つからないときは、 広告名が変わって queue が古い名前を探し続けている恐れを ⚪ の行に書く。
- **ただし本体に届いていないと分かるときは止める** (2026-11-04、 conventions/office-automation.md#printer-unreachable): IPP の
  問い合わせが失敗し、 かつ同じ host の port (既定 631) にも TCP で届かないとき = この機械はプリンタの網にいない。 ipp:// の
  queue は job を持ったまま再試行し、 網が戻ったときに遅れて刷る (実測 = 別の網から送った job が「プリンタが応答しません」 で
  残った)。 port に届くなら今までどおり「未確認」 で通す (= 遅いだけの本体を止めない)。
- 両面の既定は、 本体の sides-default と CUPS の queue の既定 (driver 独自の option) が食い違うことがある (実測 = 本体は片面、
  queue は両面)。 紙に効くのは queue の側 = lpoptions -l の既定を併せて出す。
- job が片面で出るか (sidedness) は、 lp の -o の指定 → queue の既定の順に読む。 2 頁以上の PDF を片面で刷る lp を hook が
  止めるのに使う (conventions/office-automation.md#duplex-by-use)。 queue に両面の値が無ければ判定しない (= 片面しか無い機械)。
"""
import os
import re
import socket
import subprocess
import tempfile
from urllib.parse import unquote, urlsplit

TOLERANCE_MM = 2

REQUEST = """{
  OPERATION Get-Printer-Attributes
  GROUP operation-attributes-tag
  ATTR charset attributes-charset utf-8
  ATTR naturalLanguage attributes-natural-language en
  ATTR uri printer-uri $uri
  ATTR keyword requested-attributes media-ready,media-col-ready,media-default,sides-default,printer-state,printer-state-reasons
}
"""

# 寸法 (mm を丸めた短辺・長辺) → 名前 (pdf-print-preflight.PAPER_NAMES と同じ表を持つと drift するので、 呼び元から渡せるようにする)
DEFAULT_NAMES = {(210, 297): "A4", (148, 210): "A5", (297, 420): "A3", (182, 257): "B5 JIS", (176, 250): "B5 ISO",
                 (257, 364): "B4 JIS", (216, 279): "Letter", (100, 148): "はがき"}
ONE_SIDED_VALUES = {"none", "one-sided", "off", "false", "simplex"}


def _run(argv, timeout):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, type(e).__name__
    if r.returncode != 0:
        return None, ((r.stderr or "").strip().splitlines() or [f"rc={r.returncode}"])[0][:120]
    return r.stdout, ""


def device_uri(queue=None, run=_run):
    """queue (None = 既定の送信先) の device-uri。 lpoptions の出力は locale に依らない。"""
    out, why = run(["lpoptions"] + (["-p", queue] if queue else []), 5)
    if out is None:
        return None, f"lpoptions が失敗 ({why})"
    m = re.search(r"(?:^|\s)device-uri=(\S+)", out)
    return (m.group(1), "") if m else (None, "queue に device-uri が無い")


def ipp_uri(dev):
    """device-uri → 本体に直に聞く ipp:// の URI (組めなければ None)。"""
    if not dev:
        return None
    if re.match(r"ipps?://", dev):
        return dev
    if dev.startswith("dnssd://"):
        return None  # Bonjour 名の解決が要る = ここでは聞かない
    m = re.search(r"(?P<host>(?:\d{1,3}\.){3}\d{1,3}|[A-Za-z0-9][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+)*\.local)"
                  r"(?::(?P<port>\d+))?(?P<path>/ipp/[^\s?#]*)?", dev.split("://", 1)[-1])
    if not m:
        return None
    return f"ipp://{m.group('host')}" + (f":{m.group('port')}" if m.group("port") else "") + (m.group("path") or "/ipp/print")


def dnssd_service(dev):
    """dnssd:// の device-uri → (広告名, regtype) (読めなければ None)。 例: dnssd://Some%20Printer._ipp._tcp.local./?uuid=…
    → ("Some Printer", "_ipp._tcp.local.")。 広告名は %XX を decode する (括弧や : を含む名前がある = 実測)。"""
    if not (dev or "").startswith("dnssd://"):
        return None
    m = re.match(r"dnssd://(?P<name>.+?)\.(?P<reg>_ipps?\._tcp)\.(?P<dom>[^/?]*)", dev)
    if not m:
        return None
    return unquote(m.group("name")), f"{m.group('reg')}.{m.group('dom') or 'local.'}"


def resolve_dnssd(dev, run=_run):
    """dnssd:// の queue の本体の URI を Bonjour で引く → (uri, 理由)。 ippfind は -T の秒で自分で終わる
    (dns-sd -L は返ってこない)。 名前が見つからない = 広告名が変わった恐れ (office-automation.md#dnssd-queue-stale-name)。"""
    svc = dnssd_service(dev)
    if not svc:
        return None, f"device-uri から Bonjour の名前を読めない = {dev}"
    name, reg = svc
    out, why = run(["ippfind", "-T", "3", reg, "-N", name, "--print"], 8)
    uris = [x.strip() for x in (out or "").splitlines() if re.match(r"ipps?://", x.strip())]
    if uris:
        return uris[0], ""
    if out is None and why != "rc=1":  # rc=1 = 見つからない (ippfind の約束)、 それ以外 = 道具が無い・失敗
        return None, f"ippfind が失敗 ({why})"
    return None, (f"Bonjour で広告名「{name}」 が見つからない = queue の名前が古い恐れ (dns-sd -B {reg.split('.local')[0]} local."
                  " の今の名前と突き合わせる。 office-automation.md#dnssd-queue-stale-name)")


def parse_attrs(text):
    """ipptool -tv の出力 → {属性名: 値の文字列}。"""
    attrs = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*([a-z][a-z0-9-]*) \([^)]*\) = (.*)$", line)
        if m and m.group(1) != "requested-attributes":
            attrs[m.group(1)] = m.group(2).strip()
    return attrs


UNREACHABLE = "🔴 本体に届いていない"


def port_open(uri, timeout=2.0):
    """ipp:// の URI の host:port (既定 631) に TCP で届くか。 host を読めなければ True (= 判定しない側)。"""
    try:
        u = urlsplit(uri)
        host, port = u.hostname, u.port or 631
    except ValueError:
        return True
    if not host:
        return True
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def query(uri, timeout=4, run=_run):
    """本体に Get-Printer-Attributes を投げる → (attrs, 理由)。 答えが無ければ ({}, 理由)。"""
    d = tempfile.mkdtemp(prefix="printer-media-")
    test = os.path.join(d, "get-printer-attributes.test")
    with open(test, "w") as f:
        f.write(REQUEST)
    try:
        out, why = run(["ipptool", "-T", str(timeout), "-tv", uri, test], timeout + 3)
    finally:
        try:
            os.remove(test); os.rmdir(d)
        except OSError:
            pass
    if out is None:
        return {}, f"ipptool が失敗 ({why})"
    attrs = parse_attrs(out)
    return attrs, ("" if attrs else "本体の答えに属性が無い")


def _collections(value):
    """'{..},{..}' を深さ 0 の collection ごとに分ける。"""
    out, depth, cur = [], 0, ""
    for ch in value or "":
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        cur += ch
        if depth == 0 and ch == "}":
            out.append(cur.strip(", ")); cur = ""
    return out


def ready_sizes(attrs):
    """トレイの用紙 → [(短辺 mm, 長辺 mm, トレイ名)]。 media-col-ready (寸法つき) を優先し、 無ければ media-ready の名前から。"""
    sizes = []
    for col in _collections(attrs.get("media-col-ready", "")):
        m = re.search(r"media-size=\{x-dimension=(\d+) y-dimension=(\d+)\}", col)
        if not m:
            continue
        w, h = int(m.group(1)) / 100, int(m.group(2)) / 100
        src = re.search(r"media-source=([\w-]+)", col)
        sizes.append((min(w, h), max(w, h), src.group(1) if src else ""))
    if sizes:
        return sizes
    for kw in (attrs.get("media-ready") or "").split(","):
        m = re.search(r"_(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(mm|in)$", kw.strip())
        if m:
            k = 25.4 if m.group(3) == "in" else 1
            w, h = float(m.group(1)) * k, float(m.group(2)) * k
            sizes.append((min(w, h), max(w, h), ""))
    return sizes


def _name(short, long_, names):
    for (s, l), nm in names.items():
        if abs(s - short) <= TOLERANCE_MM and abs(l - long_) <= TOLERANCE_MM:
            return nm
    return ""


def _label(short, long_, names, src=""):
    nm = _name(short, long_, names)
    return (nm + " " if nm else "") + f"({round(short)}×{round(long_)} mm" + (f", {src})" if src else ")")


SIDES_KEY = re.compile(r"duplex|sides", re.I)
DUPLEXER_KEY = re.compile(r"duplexer|^option", re.I)  # 両面ユニットの有無の option (値 = True / False) = 面の指定ではない


def duplex_options(queue=None, run=_run):
    """CUPS の queue の両面 option → [(option 名, 既定値か "", [選べる値])] (driver 独自の名前も拾う)。 queue の option を読めなければ None。"""
    out, _ = run(["lpoptions"] + (["-p", queue] if queue else []) + ["-l"], 5)
    if not (out or "").strip():
        return None
    found = []
    for line in out.splitlines():
        head, _, tail = line.partition(":")
        key = head.split("/", 1)[0].strip()
        if SIDES_KEY.search(key):
            values = tail.split()
            found.append((key, next((v[1:] for v in values if v.startswith("*")), ""), [v.lstrip("*") for v in values]))
    return found


def duplex_defaults(queue=None, run=_run):
    """CUPS の queue の両面 option の既定 → [(option 名, 既定値)]。"""
    return [(key, val) for key, val, _ in duplex_options(queue, run) or [] if val]


def lp_option(lp_opts, name):
    """lp の -o の値の並び (1 つの -o に空白区切りで何個も書ける) から name (小文字) の値。 無ければ ""。"""
    for tok in " ".join(lp_opts).split():
        key, eq, val = tok.partition("=")
        if eq and key.lower() == name:
            return val
    return ""


def sidedness(queue, lp_opts=(), run=_run):
    """lp の -o と queue の既定から、 この job がどちらで出るか → (面, 根拠, 長辺綴じの両面にする指定)。
    面 = "one" (片面) / "two" (両面) / "" (queue を読めず -o にも無い、 または queue に両面の値が無い = 判定しない)。
    -o に片面と両面の指定が並んでいれば片面と読む (driver 独自の option と sides のどちらが効くかは機種による)。"""
    options = duplex_options(queue, run)
    options = None if options is None else [o for o in options if not DUPLEXER_KEY.search(o[0])]
    two_sided = "sides=two-sided-long-edge"
    if options is not None:
        can = [(key, val, [v for v in values if v.lower() not in ONE_SIDED_VALUES]) for key, val, values in options]
        can = [c for c in can if c[2]]
        if not can:
            return "", "queue に両面の値が無い", ""
        key, val, values = can[0]
        long_edge = [v for v in values if re.search(r"notumble|long", v, re.I)]
        two_sided = f"{key}={(long_edge or ([val] if val in values else values))[0]}"
    given = [t.partition("=") for t in " ".join(lp_opts).split()]
    given = [(k, v) for k, eq, v in given if eq and SIDES_KEY.search(k) and not DUPLEXER_KEY.search(k)]
    for k, v in given:
        if v.lower() in ONE_SIDED_VALUES:
            return "one", f"-o {k}={v}", two_sided
    if given:
        return "two", f"-o {given[0][0]}={given[0][1]}", two_sided
    for k, v, _ in options or []:
        if v:
            return ("one" if v.lower() in ONE_SIDED_VALUES else "two"), f"queue の既定 {k}={v}", two_sided
    return "", "queue の両面の既定を読めない", two_sided


def check(queue, pdf_sizes, lp_opts=(), names=None, run=_run, attrs=None, probe=None):
    """→ (findings, infos)。 pdf_sizes = {(短辺 mm, 長辺 mm)}。 本体の報告が PDF のどの寸法とも合わなければ 🔴。
    問い合わせが失敗し port にも届かなければ 🔴 本体に届いていない (probe = port の検査、 selftest 用に差し替える)。
    attrs を渡すと本体に聞かない (selftest 用)。"""
    names = names or DEFAULT_NAMES
    findings, infos = [], []
    who = f"queue {queue}" if queue else "既定の queue"
    why = ""
    if attrs is None:
        dev, why = device_uri(queue, run)
        uri = ipp_uri(dev)
        if not uri and (dev or "").startswith("dnssd://"):
            uri, why = resolve_dnssd(dev, run)
        if uri:
            attrs, why = query(uri, run=run)
            if not attrs and why.startswith("ipptool が失敗") and not (probe or port_open)(uri):
                findings.append(f"{UNREACHABLE} ({who}: {uri} への問い合わせが失敗し、 port にも届かない = この機械はプリンタの網にいない)"
                                " — lp に渡すと queue が job を持ったまま再試行し、 網が戻ったときに遅れて刷られる。 網につないでから打ち直す")
                return findings, infos
        else:
            attrs, why = {}, why or f"device-uri から ipp:// を組めない = {dev}"
    sizes = ready_sizes(attrs)
    if not attrs:
        infos.append(f"⚪ 本体の用紙: 未確認 ({who}: {why}) — 本体の用紙サイズとトレイの紙を user に確認")
    elif not sizes:
        infos.append(f"⚪ 本体の用紙: 本体がトレイの用紙を報告しない ({who}) — 本体の用紙サイズとトレイの紙を user に確認")
    else:
        ready = ", ".join(_label(s, l, names, src) for s, l, src in sizes)
        miss = [(s, l) for s, l in pdf_sizes
                if not any(abs(s - rs) <= TOLERANCE_MM and abs(l - rl) <= TOLERANCE_MM for rs, rl, _ in sizes)]
        if miss:
            findings.append(f"🔴 本体の用紙: 本体が報告するトレイの用紙 = {ready} / PDF = "
                            + ", ".join(_label(s, l, names) for s, l in sorted(miss))
                            + " → 本体の用紙サイズ設定とトレイの紙を PDF に合わせてから刷る (lp の media 指定は本体の設定を上書きしない)")
        else:
            infos.append(f"本体の用紙: {ready} ✓ ({who} の本体の報告 = 本体の設定で、 紙の実測ではない → トレイの紙は user に確認)")
    state = attrs.get("printer-state", "")
    reasons = attrs.get("printer-state-reasons", "")
    if (state and state != "idle") or reasons not in ("", "none"):
        infos.append(f"本体の状態: {state or '?'} / {reasons or '?'}")
    if re.search(r"media-(empty|needed)", reasons or ""):
        # 実測: media-empty-report が出ていた本体に送った job は、 本体で processing-stopped (media-needed) になった。
        # media-ready は用紙の設定を返すので、 紙が無くても A4 ✓ と出る
        infos.append("⚠️ 本体が紙切れを報告 (media-empty / media-needed) — 送ると本体で止まり、 紙を入れた時に出る = 刷る前に紙を入れてもらう "
                     "(lpstat は本体で止まった job も「プリント中」 と出す。 出たかは IPP の Get-Jobs の job-state で見る)")
    opts = {o.split("=", 1)[0].lower() for o in lp_opts if "=" in o}
    for key, val in duplex_defaults(queue, run):
        if key.lower() in opts or "sides" in opts:
            continue  # lp で明示している = その指定が効く
        if val.lower() not in ONE_SIDED_VALUES:
            infos.append(f"⚠️ queue の既定は両面 ({key}={val}) — 2 頁以上の読む物はこのまま両面で刷り、 片面が求められる物だけ "
                         f"lp -o {key}=<片面の値> (値は lpoptions{' -p ' + queue if queue else ''} -l で確認。 "
                         "本体の sides-default とは別物。 選び方 = office-automation.md#duplex-by-use)")
    return findings, infos


def _selftest():
    assert ipp_uri("ipp://printer.local:631/ipp/print") == "ipp://printer.local:631/ipp/print"
    assert ipp_uri("vendorbackend://ippSP/10.0.0.10/ipp/print") == "ipp://10.0.0.10/ipp/print"
    assert ipp_uri("socket://10.0.0.11") == "ipp://10.0.0.11/ipp/print"
    assert ipp_uri("dnssd://Some%20Printer._ipp._tcp.local./?uuid=x") is None and ipp_uri(None) is None
    out = ("        requested-attributes (1setOf keyword) = media-ready,media-col-ready\n"
           "        printer-state (enum) = idle\n"
           "        printer-state-reasons (keyword) = none\n"
           "        media-col-ready (1setOf collection) = {media-size={x-dimension=21000 y-dimension=29700} "
           "media-source=tray-1 media-type=stationery},{media-size={x-dimension=18200 y-dimension=25700} media-source=manual}\n"
           "        media-ready (1setOf keyword) = iso_a4_210x297mm,jis_b5_182x257mm\n")
    a = parse_attrs(out)
    assert "requested-attributes" not in a and a["printer-state"] == "idle"
    assert ready_sizes(a) == [(210.0, 297.0, "tray-1"), (182.0, 257.0, "manual")], ready_sizes(a)
    assert tuple(round(x, 1) for x in ready_sizes({"media-ready": "na_letter_8.5x11in"})[0][:2]) == (215.9, 279.4)
    nodup = lambda argv, t: ("", "")  # noqa: E731 - lpoptions -l に両面 option が無い queue
    f, i = check("Q", {(210, 297)}, attrs=a, run=nodup)
    assert not f and any("A4" in x and "✓" in x for x in i), (f, i)
    b5 = parse_attrs("  media-ready (keyword) = jis_b5_182x257mm\n  printer-state (enum) = idle\n")
    f, i = check("Q", {(210, 297)}, attrs=b5, run=nodup)
    assert f and "B5 JIS" in f[0] and "A4" in f[0], f
    f, i = check("Q", {(210, 297)}, attrs={"printer-state": "idle"}, run=nodup)
    assert not f and any(x.startswith("⚪") for x in i), i
    assert not any("紙切れ" in x for x in check("Q", {(210, 297)}, attrs=a, run=nodup)[1])
    empty = dict(a, **{"printer-state-reasons": "toner-low-warning,media-empty-report"})
    f, i = check("Q", {(210, 297)}, attrs=empty, run=nodup)
    assert not f and any("紙切れ" in x for x in i) and any("A4" in x and "✓" in x for x in i), (f, i)
    dup = lambda argv, t: ("VendorDuplex/Print Style: None *DuplexFront\nPageSize/Page Size: *A4 B5\n", "")  # noqa: E731
    _, i = check("Q", {(210, 297)}, attrs=a, run=dup)
    assert any("両面" in x and "VendorDuplex=DuplexFront" in x for x in i), i
    _, i = check("Q", {(210, 297)}, lp_opts=["VendorDuplex=None"], attrs=a, run=dup)
    assert not any("両面" in x for x in i), i
    # 片面で出るか: -o の指定 → queue の既定。 両面の指定は長辺綴じの値を選ぶ。 両面の値の無い queue・読めない queue は判定しない
    assert sidedness("Q", ["VendorDuplex=None"], dup) == ("one", "-o VendorDuplex=None", "VendorDuplex=DuplexFront")
    assert sidedness("Q", ["PageSize=A4 sides=one-sided"], dup)[0] == "one"
    assert sidedness("Q", ["VendorDuplex=DuplexFront"], dup)[0] == "two" and sidedness("Q", ["PageSize=A4"], dup)[0] == "two"
    assert sidedness("Q", ["sides=two-sided-long-edge", "VendorDuplex=None"], dup)[0] == "one"
    std = lambda argv, t: ("Duplex/2-Sided Printing: *None DuplexTumble DuplexNoTumble\n"  # noqa: E731
                           "InstalledDuplexer/Duplexer: *False True\n", "")
    assert sidedness("Q", [], std) == ("one", "queue の既定 Duplex=None", "Duplex=DuplexNoTumble")
    assert sidedness("Q", ["Duplex=None"], lambda argv, t: ("Duplex/2-Sided Printing: *None\n", ""))[0] == ""
    assert sidedness("Q", ["sides=one-sided"], lambda argv, t: ("PageSize/Page Size: *A4 B5\n", ""))[0] == ""
    unread = lambda argv, t: (None, "FileNotFoundError")  # noqa: E731
    assert sidedness("Q", [], unread)[0] == ""
    assert sidedness("Q", ["sides=one-sided"], unread) == ("one", "-o sides=one-sided", "sides=two-sided-long-edge")
    assert lp_option(["PageSize=A4 number-up=2"], "number-up") == "2" and lp_option(["number-up"], "number-up") == ""
    down = lambda argv, t: (None, "TimeoutExpired")  # noqa: E731 - queue を読めない = 未確認で通す
    f, i = check("Q", {(210, 297)}, run=down)
    assert not f and i[0].startswith("⚪"), (f, i)
    # 本体に届いていない (2026-11-04): 問い合わせが時間切れ ∧ port にも届かない = 止める / port に届くなら未確認で通す
    lpo = lambda argv, t: (("device-uri=ipp://10.0.0.9/ipp/print\n", "") if argv[0] == "lpoptions"  # noqa: E731
                           else (None, "TimeoutExpired"))
    f, i = check("Q", {(210, 297)}, run=lpo, probe=lambda u: False)
    assert len(f) == 1 and f[0].startswith(UNREACHABLE) and "遅れて" in f[0] and "10.0.0.9" in f[0], (f, i)
    f, i = check("Q", {(210, 297)}, run=lpo, probe=lambda u: True)
    assert not f and i[0].startswith("⚪"), (f, i)
    assert port_open("ipp://") is True and port_open("ipp://127.0.0.1:9/ipp/print", timeout=0.5) is False
    # dnssd:// の queue (2026-11-09): 広告名を ippfind で解いて聞く / 見つからない = 名前が古い恐れ / ippfind が無い = 未確認
    assert dnssd_service("dnssd://Some%20Printer._ipp._tcp.local./?uuid=x") == ("Some Printer", "_ipp._tcp.local.")
    assert dnssd_service("dnssd://P%20(a2%3A1d)%20(2)._ipps._tcp.local./?uuid=x") == ("P (a2:1d) (2)", "_ipps._tcp.local.")
    assert dnssd_service("ipp://x/ipp/print") is None and dnssd_service("dnssd://nothing-here") is None
    seen = []

    def bonjour(found, why=""):
        def run(argv, t):
            seen.append(argv)
            if argv[0] == "lpoptions" and "-l" not in argv:
                return "device-uri=dnssd://Some%20Printer._ipp._tcp.local./?uuid=x\n", ""
            if argv[0] == "lpoptions":
                return "", ""
            if argv[0] == "ippfind":
                return ("ipp://SOMEHOST.local:631/ipp/print\n", "") if found else (None, why)
            return out, ""  # ipptool = 上の A4 の答え
        return run
    f, i = check("Q", {(210, 297)}, run=bonjour(True), probe=lambda u: True)
    assert not f and any("A4" in x and "✓" in x for x in i), (f, i)
    assert any(a[0] == "ipptool" and "ipp://SOMEHOST.local:631/ipp/print" in a for a in seen), seen
    assert any(a[:1] == ["ippfind"] and a[a.index("-N") + 1] == "Some Printer" for a in seen), seen
    f, i = check("Q", {(210, 297)}, run=bonjour(False, "rc=1"), probe=lambda u: True)
    assert not f and i[0].startswith("⚪") and "見つからない" in i[0] and "dnssd-queue-stale-name" in i[0], (f, i)
    f, i = check("Q", {(210, 297)}, run=bonjour(False, "FileNotFoundError"), probe=lambda u: True)
    assert not f and i[0].startswith("⚪") and "ippfind が失敗" in i[0], (f, i)
    return "printer_media selftest: PASS"
