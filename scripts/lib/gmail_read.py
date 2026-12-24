#!/usr/bin/env python3
"""gmail_read.py — Gmail を**読むだけ**の最小 helper (service の組み立て / thread の message 列 / 本文の取り出し)。

なぜ存在するか:
  台帳に mail を記録する道具と、 未記録の返事を見張る検出器は、 同じ「thread を引いて message を日付順に並べ、
  本文を text にする」 を要る。 それぞれが Gmail API の呼び方を持つと、 HTML-only の mail を「本文空」 と読む
  (text/plain が無い = 空、 の飛躍) ような取りこぼしが片方にだけ残る。 読む側の最小の共通部品を 1 か所に置く。

前提 (= 認証の置き場): <creds_dir>/<account>/credentials.json (access/refresh token) と
  <creds_dir>/<account>/gcp-oauth.keys.json (無ければ <creds_dir>/gcp-oauth.keys.json) — OAuth の "installed" client。
  google-api-python-client / google-auth が要る (無い環境では build_service が None を返す = 呼び手は fail-open。
  無いことは stderr に 1 回出す = 呼び手が「認証の失敗」 と取り違えないため)。

使い方:
    from gmail_read import load_account_creds, build_service, service_for, thread_messages, thread_of_message, walk_text
    heads = header_map(msg)          # ヘッダを名前で引く dict (大文字・小文字を区別しない = Outlook の「CC:」 も Cc で引ける)
    svc = build_service(load_account_creds(Path.home() / ".gmail-mcp", "alias"))
    svc = service_for(Path.home() / ".gmail-mcp", "alias", label="my-detector")   # 失敗は stderr に 1 行、 None (検出器向け)
    msgs = thread_messages(svc, thread_id, full=True)   # None = 引けなかった (404 / auth / 一時失敗)。 下書きは除く
    python3 gmail_read.py                                # selftest (API に触らない = 本文の取り出しと並べ替えだけ)
"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

try:
    import form_links
except ImportError:   # path で直に読み込まれたとき (lib/ が sys.path に無い)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import form_links

TOKEN_URI_DEFAULT = "https://oauth2.googleapis.com/token"


def _read_creds(creds_dir: Path, account: str) -> dict:
    """{cred, oauth} を読む (読めなければ例外)。 OAuth client は account の dir に無ければ creds_dir 直下の共有 file、
    形は "installed" (desktop app) でも "web" でも受ける。"""
    d = Path(creds_dir) / account
    cred = json.loads((d / "credentials.json").read_text(encoding="utf-8"))
    kp = d / "gcp-oauth.keys.json"
    if not kp.exists():
        kp = Path(creds_dir) / "gcp-oauth.keys.json"
    data = json.loads(kp.read_text(encoding="utf-8"))
    oauth = data.get("installed") or data.get("web") or {}
    return {"cred": cred, "oauth": oauth}


def load_account_creds(creds_dir: Path, account: str) -> dict | None:
    """{cred, oauth} を読む。 file が無い・読めなければ None (= この machine にその account の認証が無い)。"""
    try:
        return _read_creds(creds_dir, account)
    except Exception:
        return None


_MISSING_LIB_NOTED = False


def _note_missing_library(err: ImportError) -> None:
    """client library が無いことを stderr に 1 process 1 回だけ出す。 黙って None を返すと、 呼び手は
    「Gmail から引けなかった (auth / 404 / 一時失敗)」 としか言えず、 認証を疑って時間を使う (実測: 2 回)。
    PATH の先頭の python3 が依存を持たない別の版に替わったのが原因 = 依存で interpreter を選ぶ
    (正本 = conventions/shell-env.md#job-python-by-capability)。"""
    global _MISSING_LIB_NOTED
    if _MISSING_LIB_NOTED:
        return
    _MISSING_LIB_NOTED = True
    print(f"⚠️  gmail_read: Google の client library がこの python に無い ({sys.executable}: {err})。"
          " 認証の問題ではない = 依存の入った python で回す (conventions/shell-env.md#job-python-by-capability)",
          file=sys.stderr)


def build_service(blob: dict | None):
    """gmail v1 の service。 認証 blob が無い / client library が無い → None (後者は stderr に 1 回 = _note_missing_library)。"""
    if not blob:
        return None
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
    except ImportError as e:
        _note_missing_library(e)
        return None
    cred, oauth = blob["cred"], blob["oauth"]
    scope = cred.get("scope")
    creds = Credentials(token=cred.get("access_token"), refresh_token=cred.get("refresh_token"),
                        token_uri=oauth.get("token_uri") or TOKEN_URI_DEFAULT,
                        client_id=oauth.get("client_id"), client_secret=oauth.get("client_secret"),
                        scopes=scope.split(" ") if isinstance(scope, str) and scope else None)
    if not creds.valid and creds.refresh_token:   # access token が無い / 期限切れと分かっている時だけ先に更新する
        from google.auth.transport.requests import Request
        creds.refresh(Request())
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def service_for(creds_dir: Path, account: str, label: str | None = None, raise_errors: bool = False):
    """検出器向けの 1 行版。 認証 file が無ければ None (= その account はこの machine に無い、 黙って skip)。
    読めない・組み立てに失敗したら stderr に `⚠️  <label>: <account> 認証失敗 (<理由>)` を 1 行出して None
    (= 1 account の失敗で検出器全体を落とさない)。 raise_errors=True なら例外をそのまま上げる (書き込む道具向け)。"""
    if not (Path(creds_dir) / account / "credentials.json").exists():
        return None
    try:
        return build_service(_read_creds(creds_dir, account))
    except Exception as e:
        if raise_errors:
            raise
        print(f"⚠️  {label or 'gmail_read'}: {account} 認証失敗 ({e})", file=sys.stderr)
        return None


class HeaderMap(dict):
    """ヘッダの {名前: 値}。 引くときの名前は大文字・小文字を区別しない (届いたままの綴りは key に残る = 列挙・JSON 化に使える)。

    なぜ: ヘッダの名前は大文字・小文字を区別しない決まりで、 送り手によって綴りが違う (Outlook は「CC:」)。 素の dict に入れて
    `.get("Cc")` で引くと空が返り、 Cc の宛先を黙って見落とす (実測: 「Cc から外れていた」 と誤って伝えた)。
    ヘッダを名前で引く道具は、 自前の内包表記で dict を作らずにこれ (か `header_map(msg)`) を使う。
    同じ名前が 2 回来たら後の値が勝つ (Received など、 全部が要るものは payload の headers を直に読む)。"""

    def __init__(self, items=()):
        super().__init__()
        self._real: dict[str, str] = {}
        for k, v in (items.items() if isinstance(items, dict) else items):
            self[k] = v

    def __setitem__(self, name, value):
        name = str(name)
        old = self._real.get(name.lower())
        if old is not None and old != name:
            super().__delitem__(old)
        self._real[name.lower()] = name
        super().__setitem__(name, value)

    def __getitem__(self, name):
        return super().__getitem__(self._real[str(name).lower()])

    def __delitem__(self, name):
        super().__delitem__(self._real.pop(str(name).lower()))

    def __contains__(self, name):
        return str(name).lower() in self._real

    def get(self, name, default=None):
        return self[name] if name in self else default

    def setdefault(self, name, default=None):
        if name not in self:
            self[name] = default
        return self[name]

    def pop(self, name, *default):
        if name not in self and default:
            return default[0]
        value = self[name]
        del self[name]
        return value

    def update(self, other=(), **kw):
        for k, v in [*(other.items() if isinstance(other, dict) else other), *kw.items()]:
            self[k] = v

    def copy(self):
        return HeaderMap(self)


def header_map(msg: dict) -> HeaderMap:
    """messages.get の応答 (か、 その payload) から HeaderMap を作る。"""
    payload = msg.get("payload") if isinstance(msg.get("payload"), dict) else msg
    return HeaderMap((h.get("name", ""), h.get("value", "")) for h in (payload or {}).get("headers", []) or [])


def header(msg: dict, name: str) -> str:
    for h in msg.get("payload", {}).get("headers", []) or []:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def strip_html(markup: str) -> str:
    """依存なしの最小 de-tag (読める text にするだけ、 描画はしない)。"""
    from html import unescape
    markup = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", markup)
    markup = re.sub(r"(?i)<(?:br|/p|/div|/tr|/li|/h[1-6])\s*/?>", "\n", markup)
    text = unescape(re.sub(r"(?s)<[^>]+>", "", markup))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def walk_text(payload: dict) -> str:
    """payload を再帰して本文を取り出す。 text/plain を優先し、 無ければ text/html を de-tag して返す
    (= HTML-only / S/MIME 署名 mail を「本文空」 と読まない)。"""
    plain: list[str] = []
    html: list[str] = []

    def _walk(p: dict) -> None:
        mime = p.get("mimeType", "")
        data = p.get("body", {}).get("data")
        if data and (mime.startswith("text/plain") or mime.startswith("text/html")):
            try:
                txt = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "ignore")
                txt = txt.replace("\r\n", "\n").replace("\r", "\n")  # text/plain は CRLF で届く = 行末の \r が値と正規表現の $ を壊す (claude-config conventions/mcp.md#gmail-body-crlf)
            except Exception:
                txt = ""
            (plain if mime.startswith("text/plain") else html).append(txt)
        for part in p.get("parts", []) or []:
            _walk(part)

    _walk(payload or {})
    if "\n".join(plain).strip():
        return "\n".join(x for x in plain if x)
    if "\n".join(html).strip():
        return strip_html("\n".join(x for x in html if x))
    return ""


def _part_header(part: dict, name: str) -> str:
    for h in part.get("headers", []) or []:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def attachment_parts(payload: dict) -> list[dict]:
    """payload を辿り、 添付 = file 名を持つ part を [{filename, mimeType, size, attachmentId}] で返す (出現順)。

    本文に埋めた画像 (署名の logo など = Content-ID を持ち、 Content-Disposition が attachment でない image/*) は外す
    (= 外さないと、 署名に画像がある相手の便がすべて「添付あり」 になり、 添付を確かめる止めが形だけになる)。
    小さい part は attachmentId でなく body.data に中身を持つことがある = attachmentId は空文字で返す。"""
    out: list[dict] = []

    def _walk(p: dict) -> None:
        body = p.get("body") or {}
        name = p.get("filename") or ""
        if name and (body.get("attachmentId") or body.get("data")):
            mime = (p.get("mimeType") or "").lower()
            disp = _part_header(p, "Content-Disposition").lower()
            inline_image = mime.startswith("image/") and bool(_part_header(p, "Content-ID")) and not disp.startswith("attachment")
            if not inline_image:
                out.append({"filename": name, "mimeType": mime, "size": int(body.get("size") or 0),
                            "attachmentId": body.get("attachmentId") or ""})
        for c in p.get("parts", []) or []:
            _walk(c)

    _walk(payload or {})
    return out


def is_zip(att: dict) -> bool:
    return att.get("filename", "").lower().endswith(".zip") or att.get("mimeType", "") in (
        "application/zip", "application/x-zip-compressed", "application/x-zip")


def zip_encrypted(data: bytes | None) -> bool | None:
    """zip の中に暗号化された member があるか (general purpose bit 0)。 None = zip として読めない・中身が無い。"""
    if not data:
        return None
    import io
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
    except Exception:
        return None
    return any(i.flag_bits & 0x1 for i in infos)


def attachment_bytes(service, message_id: str, attachment_id: str) -> bytes | None:
    """添付の中身 (読むだけ、 保存しない)。 失敗 = None。"""
    if service is None or not attachment_id:
        return None
    try:
        r = service.users().messages().attachments().get(userId="me", messageId=message_id, id=attachment_id).execute()
        data = r.get("data") or ""
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except Exception:
        return None


def normalize_messages(raw_messages: list[dict], full: bool, include_drafts: bool = False) -> list[dict]:
    """API の thread.messages → [{id, from, to, cc, bcc, subject, date, internalDate, labels, body, attachments}] を internalDate 昇順で。

    attachments = attachment_parts (full のときだけ。 metadata では part が来ないので空)。
    forms = 本文に在る Google フォームの URL (lib/form_links.py、 引用の中は数えない。 full のときだけ)。

    bcc は自分発の控えにだけ残る header (= 宛先が Bcc だけの送信で相手を知る唯一の手がかり)。
    **下書き (label DRAFT) は既定で除く** (threads.get は未送信の下書きも thread の message として返す = 除かないと、
    記録する道具は下書きを「自分が送った」 と書き、 返事を見張る検出器は「最後は自分発 = 返事済み」 と読んで相手の
    未返信の mail を隠す。 実測)。 下書きかどうかを見たい呼び手 (移行の道具) だけ include_drafts=True。
    """
    out = []
    for m in raw_messages or []:
        labels = [x for x in (m.get("labelIds") or []) if isinstance(x, str)]
        if "DRAFT" in labels and not include_drafts:
            continue
        out.append({
            "id": m.get("id"), "internalDate": m.get("internalDate", "0"), "labels": labels,
            "from": header(m, "From"), "to": header(m, "To"), "cc": header(m, "Cc"), "bcc": header(m, "Bcc"),
            "subject": header(m, "Subject") or "(no subject)", "date": header(m, "Date"),
            "body": walk_text(m.get("payload", {})) if full else "",
            "attachments": attachment_parts(m.get("payload", {})) if full else [],
            "forms": form_links.from_payload(m.get("payload", {})) if full else [],
        })
    out.sort(key=lambda x: int(x.get("internalDate") or 0))
    return out


def thread_messages(service, thread_id: str, full: bool = True,
                    metadata_headers=("From", "To", "Cc", "Bcc", "Subject", "Date"),
                    include_drafts: bool = False) -> list[dict] | None:
    """thread の message 列 (昇順、 下書きは既定で除く)。 None = 引けなかった (404 / 認証 / 一時失敗 = 呼び手は「未記録」 に倒さない)。"""
    if service is None:
        return None
    kwargs = {"userId": "me", "id": thread_id, "format": "full" if full else "metadata"}
    if not full:
        kwargs["metadataHeaders"] = list(metadata_headers)
    try:
        raw = service.users().threads().get(**kwargs).execute()
    except Exception:
        return None
    return normalize_messages(raw.get("messages", []) or [], full, include_drafts=include_drafts)


def thread_of_message(service, message_id: str) -> str | None:
    """message id → その message の threadId (失敗 = None)。 返信の messageId で threads.get すると 404 になるので、 その引き直し用。"""
    if service is None:
        return None
    try:
        m = service.users().messages().get(userId="me", id=message_id, format="minimal").execute()
        t = m.get("threadId")
        return t if isinstance(t, str) and t else None
    except Exception:
        return None


def list_all_messages(list_page, *, page_size: int = 500, max_pages: int = 20, **params) -> tuple[list[dict], bool]:
    """Gmail の一覧 (messages.list / threads.list) を nextPageToken が尽きるまで読む。

    list_page(**kw) は 1 頁の応答 dict を返す呼び出し (例 `lambda **kw: service.users().messages().list(**kw).execute()`、
    cache を挟むならその版)。 params (userId・q・labelIds など) に maxResults=page_size と pageToken を足して呼ぶ。
    返り値 = (messages か threads の list、 頁の上限 max_pages で打ち切ったか)。 打ち切ったら呼び出し側が知らせる。
    なぜ: 1 頁だけ取って次の頁を読まない形は、 件数が増えた日に古い便を黙って落とす (実測)。"""
    items: list[dict] = []
    token = None
    for _ in range(max(1, max_pages)):
        kw = dict(params, maxResults=page_size)
        if token:
            kw["pageToken"] = token
        resp = list_page(**kw) or {}
        items.extend(resp.get("messages") or resp.get("threads") or [])
        token = resp.get("nextPageToken")
        if not token:
            return items, False
    return items, True


def messages_list_all(service, *, page_size: int = 500, max_pages: int = 20, **params) -> tuple[list[dict], bool]:
    """service.users().messages().list を頁が尽きるまで読む (= list_all_messages の素の service 版)。"""
    return list_all_messages(lambda **kw: service.users().messages().list(**kw).execute(),
                             page_size=page_size, max_pages=max_pages, **params)


def selftest() -> int:
    fails = []

    def expect(label, cond):
        print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
        if not cond:
            fails.append(label)

    pages = {None: {"messages": [{"id": "m1"}, {"id": "m2"}], "nextPageToken": "p2"},
             "p2": {"messages": [{"id": "m3"}], "nextPageToken": "p3"},
             "p3": {"messages": [{"id": "m4"}]}}
    page_calls: list = []

    def fake_page(**kw):
        page_calls.append(kw)
        return pages[kw.get("pageToken")]

    got, cut = list_all_messages(fake_page, page_size=2, userId="me", q="x")
    expect("list_all_messages: 次の頁を最後まで読む (3 頁 = 4 通)・params に maxResults と pageToken を足す",
           [m["id"] for m in got] == ["m1", "m2", "m3", "m4"] and cut is False
           and page_calls[0] == {"userId": "me", "q": "x", "maxResults": 2} and page_calls[1].get("pageToken") == "p2")
    got2, cut2 = list_all_messages(fake_page, page_size=2, max_pages=2, userId="me", q="x")
    expect("list_all_messages: 頁の上限で打ち切ったら True を返す (黙って落とさない)",
           [m["id"] for m in got2] == ["m1", "m2", "m3"] and cut2 is True)
    expect("list_all_messages: threads.list の応答も読む・空の応答は空",
           list_all_messages(lambda **kw: {"threads": [{"id": "t"}]})[0] == [{"id": "t"}]
           and list_all_messages(lambda **kw: {}) == ([], False))

    def b64(s: str) -> str:
        return base64.urlsafe_b64encode(s.encode("utf-8")).decode("ascii").rstrip("=")

    plain = {"mimeType": "multipart/alternative", "parts": [
        {"mimeType": "text/plain", "body": {"data": b64("本文\n> 引用")}},
        {"mimeType": "text/html", "body": {"data": b64("<p>本文</p>")}}]}
    expect("walk_text: text/plain を優先", walk_text(plain) == "本文\n> 引用")
    html_only = {"mimeType": "text/html", "body": {"data": b64("<div>Hello<br>World</div><style>x{}</style>")}}
    expect("walk_text: HTML-only は de-tag して返す (本文空にしない)", walk_text(html_only) == "Hello\nWorld")
    expect("walk_text: 空 payload は空", walk_text({}) == "")
    raw = [{"id": "b", "internalDate": "200", "payload": {"headers": [{"name": "From", "value": "B <b@x>"}, {"name": "Subject", "value": "s"}]}},
           {"id": "a", "internalDate": "100", "payload": {"headers": [{"name": "from", "value": "A <a@x>"}]}}]
    msgs = normalize_messages(raw, full=False)
    expect("normalize_messages: internalDate 昇順・header 名は大小無視・件名の既定", [m["id"] for m in msgs] == ["a", "b"]
           and msgs[0]["from"] == "A <a@x>" and msgs[0]["subject"] == "(no subject)" and msgs[1]["body"] == "")
    raw_d = [{"id": "s", "internalDate": "100", "labelIds": ["SENT"], "payload": {"headers": [{"name": "From", "value": "O <o@x>"}]}},
             {"id": "d", "internalDate": "200", "labelIds": ["DRAFT"], "payload": {"headers": [{"name": "From", "value": "O <o@x>"}]}}]
    expect("normalize_messages: 下書き (DRAFT) は既定で除き、 include_drafts=True なら labels つきで返す",
           [m["id"] for m in normalize_messages(raw_d, full=False)] == ["s"]
           and [(m["id"], m["labels"]) for m in normalize_messages(raw_d, full=False, include_drafts=True)]
           == [("s", ["SENT"]), ("d", ["DRAFT"])])
    outlook = {"payload": {"headers": [{"name": "From", "value": "A <a@x>"}, {"name": "CC", "value": "C <c@x>"},
                                       {"name": "subject", "value": "s"}]}}
    hm = header_map(outlook)
    expect("header_map: 綴りの違う名前 (CC・subject) を Cc・Subject で引ける・無い名前は既定・in も区別しない",
           hm.get("Cc") == "C <c@x>" and hm["Subject"] == "s" and hm.get("To", "-") == "-" and "cC" in hm and "To" not in hm
           and {h["name"]: h["value"] for h in outlook["payload"]["headers"]}.get("Cc") is None)
    expect("header_map: 列挙と JSON は届いたままの綴り・payload をじかに渡してもよい",
           list(hm) == ["From", "CC", "subject"] and json.loads(json.dumps(hm)) == dict(hm)
           and header_map(outlook["payload"]) == hm)
    hm2 = hm.copy()
    hm2["Cc"] = "D"
    hm2.setdefault("FROM", "zzz")
    hm2.update({"date": "d"})
    expect("header_map: 同じ名前の別の綴りで書くと置き換わる (2 つに増えない)・setdefault と update も同じ・元は変わらない",
           [k for k in hm2 if k.lower() == "cc"] == ["Cc"] and hm2["cc"] == "D" and hm2["From"] == "A <a@x>"
           and hm2.pop("DATE") == "d" and "date" not in hm2 and hm["cc"] == "C <c@x>")
    mixed = {"mimeType": "multipart/mixed", "parts": [
        {"mimeType": "multipart/related", "parts": [
            {"mimeType": "text/html", "body": {"data": b64("<p>本文</p>")}},
            {"mimeType": "image/png", "filename": "logo.png", "headers": [{"name": "Content-ID", "value": "<x@y>"},
                                                                           {"name": "Content-Disposition", "value": "inline"}],
             "body": {"attachmentId": "img1", "size": 900}}]},
        {"mimeType": "application/zip", "filename": "資料.zip", "headers": [{"name": "Content-Disposition", "value": "attachment"}],
         "body": {"attachmentId": "att1", "size": 12345}},
        {"mimeType": "image/jpeg", "filename": "photo.jpg", "headers": [{"name": "Content-ID", "value": "<p@y>"},
                                                                        {"name": "Content-Disposition", "value": "attachment"}],
         "body": {"attachmentId": "att2", "size": 50}}]}
    atts = attachment_parts(mixed)
    expect("attachment_parts: 本文に埋めた画像 (Content-ID + inline) は外し、 添付の zip と attachment の画像は残す",
           [(a["filename"], a["attachmentId"], a["size"]) for a in atts] == [("資料.zip", "att1", 12345), ("photo.jpg", "att2", 50)])
    expect("attachment_parts: 添付の無い payload は空", attachment_parts(plain) == [] and attachment_parts({}) == [])
    expect("is_zip: 拡張子か MIME", is_zip({"filename": "a.ZIP"}) and is_zip({"filename": "a", "mimeType": "application/x-zip-compressed"})
           and not is_zip({"filename": "a.pdf", "mimeType": "application/pdf"}))
    import io
    import zipfile as _zf
    buf = io.BytesIO()
    with _zf.ZipFile(buf, "w") as z:
        z.writestr("a.txt", "x")
    plain_zip = buf.getvalue()
    enc_zip = bytearray(plain_zip)
    # local header (offset 6) と central directory (offset 8) の general purpose bit 0 を立てる = 暗号化 zip の印
    enc_zip[6] |= 0x1
    cd = enc_zip.find(b"PK\x01\x02")
    enc_zip[cd + 8] |= 0x1
    expect("zip_encrypted: 暗号化の印 (bit 0) を読む・平の zip は False・zip でない / 空は None",
           zip_encrypted(bytes(enc_zip)) is True and zip_encrypted(plain_zip) is False
           and zip_encrypted(b"not a zip") is None and zip_encrypted(None) is None)
    expect("normalize_messages: full なら attachments、 metadata なら空",
           normalize_messages([{"id": "m", "internalDate": "1", "payload": mixed}], full=True)[0]["attachments"] == atts
           and normalize_messages([{"id": "m", "internalDate": "1", "payload": mixed}], full=False)[0]["attachments"] == [])
    expect("attachment_bytes: service 無し・id 無しは None", attachment_bytes(None, "m", "a") is None and attachment_bytes(object(), "m", "") is None)
    expect("thread_messages / thread_of_message: service 無しは None", thread_messages(None, "x") is None and thread_of_message(None, "x") is None)
    expect("load_account_creds: 無い account は None", load_account_creds(Path("/nonexistent-dir-for-selftest"), "x") is None)
    import io
    import tempfile
    from contextlib import redirect_stderr
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "acct-a").mkdir()
        (root / "acct-a" / "credentials.json").write_text('{"access_token": "t", "refresh_token": "r"}', encoding="utf-8")
        (root / "gcp-oauth.keys.json").write_text('{"web": {"client_id": "c", "client_secret": "s"}}', encoding="utf-8")
        blob = load_account_creds(root, "acct-a")
        expect("load_account_creds: 共有の OAuth client (web 形) を読む", blob is not None and blob["oauth"].get("client_id") == "c")
        expect("service_for: 認証 file の無い account は黙って None", service_for(root, "acct-missing", label="t") is None)
        (root / "acct-b").mkdir()
        (root / "acct-b" / "credentials.json").write_text("{broken", encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            got = service_for(root, "acct-b", label="selftest")
        expect("service_for: 壊れた認証は stderr に 1 行 + None", got is None and "selftest: acct-b 認証失敗" in err.getvalue())
        raised = False
        try:
            service_for(root, "acct-b", raise_errors=True)
        except Exception:
            raised = True
        expect("service_for: raise_errors=True は例外を上げる", raised)
    print(f"selftest: {'ALL PASS' if not fails else 'FAIL ' + str(len(fails))}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(selftest())
