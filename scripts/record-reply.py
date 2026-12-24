#!/usr/bin/env python3
"""record-reply.py — mail を thread 単位で台帳に記録する engine (entry に印と索引、 結ぶ項目の現在地。 既定 dry-run)。

台帳の場所・account・自分の address 等は shim (下の層) が CLI option で渡す (本 file に個人の値は無い)。
規約 = conventions/mail-thread-ledger.md (台帳の形・手順・失敗の向き)、 原理 = conventions/email-surface-pattern.md
#single-writer-thread-cursor。 記録済み id の書式 = lib/recorded_ids.py、 項目→thread の link = lib/todo_thread_links.py、
Gmail の読み = lib/gmail_read.py。

なぜ存在するか (一般形):
  返事 1 通の記録に file を 3〜4 触り id を手で写す運用は、 記録が高いので未記録が溜まり、 「記録済みか」 の判定を
  書き手が正しく行うには共有 harvester を呼ぶしかない (1 つの台帳だけ grep して誤る)。 根は書き手にある =
  **id を書くのは道具だけ**にし、 thread 1 つに entry 1 つ、 読んだ位置の印 (`recorded_upto`) と機械が書く索引
  (`messages[]`) で「どこまで記録したか」 を明示する。

何をするか:
  1. 対象 (項目 id / threadId / messageId / entry id) から thread を解決する (項目 → thread は 3 経路 = lib)。
  2. Gmail から thread の全 message を取り (読むだけ)、 **全台帳** の entry と項目から記録済み id を集め、
     message ごとに「この entry に在る / 他所で記録済み / 未記録」 に分ける。 ⚠️ 「他所で記録済み」 は項目の `email_ref` に
     書かれた id も数える = 項目を先に作って `email_ref: threadId:<id>` を書くと、 台帳に entry が無くても「他所済」 と出る
     (`--apply` で home entry は作られる。 未記録の扱いを見たいなら email_ref を書く前に dry-run する)。
  3. dry-run (既定) では未記録の本文 (引用行を除く) と書く予定の差分を出す。 `--apply` で書く。
  4. 書くもの (= この 2 file だけ): 台帳の月 file (thread の home entry を作る or 足す = `threadId` 〔無ければ〕・
     `recorded_upto`・`messages[]`・`related_todo` 〔結ぶ項目が無ければ〕) と、 結ぶ項目 (`status_context` を上書き、
     `updated`、 `--status`、 `email_ref` が無ければ `threadId:<id>` の 1 行)。 `--next` は項目を書くとき必須で、
     渡すのは「→ 次:」 の後ろの一手だけ (日付・相手・件名は template が前に付ける。 現在地の文を丸ごと渡すと日付と出来事が二重になる = 実測)。
  書かないもの: 案件の正本・calendar・Gmail の label と既読・`notes` field・既存 entry の `category`。

失敗の向き:
  - 書いた後に YAML を再 parse して entry 数・対象 entry の field・round-trip (書いた id が harvester で拾われる) を
    確かめ、 外れたら元の text に戻して exit 3 (= 検査不能 / 故障。 違反 = exit 1 と分ける)。
  - Gmail が引けない thread は「引けなかった」 と出して未記録扱いにしない。 認証の無い account は飛ばす。
  - cache (`--cache-dir`) は `--migrate` の一括読み専用。 通常の記録は毎回 Gmail を引く (古い cache が新着を隠す罠)。
    移行でも entry が知っている id が cache の thread に無ければ引き直す。

移行 (`--migrate <ledger>`): 既存 entry に印と索引を**追記**する。 索引に書くのは entry が **message として**記録した id
  (top-level messageId ∪ 全 string の messageId: / mid:) と一致する message だけ。 threadId と同値の root message は
  載せない (threadId は thread の記録であって root を読んだ記録ではない。 載せると message 専用の読み手の集合が
  変わる = 実測)。 散文は 1 字も変えず、 threadId / related_todo も足さない。 `--remigrate` は印のある entry も対象にし、
  規則に外れる root の行だけ外す (通常の記録で足した行は残す)。

使い方 (shim が option を足す):
  record-reply.py <対象> [--todo <id>] [--account <alias>] [--next "<次の一手>"] [--status <enum>]
                  [--summary "<3 行まで>"] [--slug <romaji>|--id <entry id>] [--ledger-for-new <name>] [--no-todo]
                  [--summary-append "<1 行>"] [--replaces <鍵>] [--apply]
  要約に足す (`--summary-append`): 中身のある要約の末尾に 1 行だけ足す (前の行は変えない)。 項目を持たない知らせの thread に
  後の便が来たとき、 その中身を書く口 (`--summary` は空の要約しか埋めない)。 `--summary` と一緒には使わない。
  相手の返事を待っていた項目 (`--reply-status "<待ちの status>=<次の status>"` を shim が渡したとき): 記録する最新の message が
  相手発で、 項目の status が待ちのままなら、 `--status` を渡さない限り次の status に移す (= 番がこちらに移ったのに、 待ちの一覧にも
  こちらの返事を待つ人の一覧にも出ない形を止める。 まだ相手を待つなら `--status <待ち>` と書く)。
  添付の置き場 (`--refuse-temp-dir on` を shim が渡したとき): `--attachments-saved` が一時の dir (/tmp・/var/folders・scratchpad)
  なら止める = その path が entry に残り、 後で開けない。
  現在地の鍵 (`--require-replaces on` を shim が渡したとき): 現在地のある項目を書く `--apply` は、 dry-run が見せる
  「上書きの鍵 = --replaces <8 桁>」 を求める。 鍵が無い・読んだ後に現在地が変わった = 書かずに exit 1、 ✗ の 1 行に
  今の現在地を全文出す (= 記憶から --next を書いて、 別の session が先に記録した手順を消す lost update を止める。 実測は
  replaces_refusal の docstring)。
  record-reply.py --check | --schema | --migrate <ledger> [--remigrate] [--apply] [--limit N] [--only <id>] | --selftest
  record-reply.py --relabel <ledger> [--apply] [--limit N] [--only <id>]
                  (既存の索引の向き・相手を今の規則で Gmail から引き直す。 id と日時は元の行のまま、 下書きの行は外して
                   印が指していれば残る最新へ。 冪等、 cache を使わない)
  設定 option: --root DIR --ledger NAME (複数) --accounts a,b,c --creds-dir DIR --owner-token TOKEN (複数)
              --status-enum a,b,c --category-in / --category-out --tz NAME --cache-dir DIR --month-header "<template>"
              現在地の template (最新の記録 message で選ぶ): --ctx-reply = 相手発で、 thread に自分の先行 message が在る /
              --ctx-new-in = 相手発で、 自分の先行 message が無い (新規の受信・相手の追送) / --ctx-sent = 自分発で、 相手の
              先行 message が在る (返信) / --ctx-new-out = 自分発で、 相手の先行 message が無い (新規の送信・自分の追送)

相手 ({name} と索引の名前): 相手発 = 差出人、 自分発 = 宛先 (To → Cc → Bcc の順に自分の address を除いた最初の人、
  残りは ` +N`)。 自分宛てだけの message は宛先 (= 自分) をそのまま出す。

selftest (= 偽の Gmail + 2 台帳の fixture、 API に触らない): t1 legacy 4 書式から未記録 = 全 message − harvester の集合 /
  t2 片方の台帳にしか無い entry を辿る / t3 書いた id の round-trip / t4 dry-run は byte 不変 / t5 項目の現在地・updated・
  email_ref / t6 --check が印 ≠ 最新を赤に / t7 notes を作らない・summary 4 行目 warn・enum 外を拒む / t8 再 parse 失敗で
  戻す / t9 status_context は 1 行の JSON 文字列 (t9b 日付は message の日、 記録した日でない) / t10 移行は message として記録した id だけ / t11 root を載せない /
  t12 --remigrate は root の行だけ外す / t13 todo/<id>.yaml の項目 / t14 自分発の相手 = 宛先 (索引と現在地)、
  返事でない message (新規・追送・転送) は --ctx-new-out / --ctx-new-in / t15 --relabel (相手の引き直し・下書きの
  行を外して印を戻す・Gmail に無い id は残す・他の field は不変・冪等) / t16 現在地を作る thread = 今回記録する最新を持つ thread /
  t17 途中で止まったらこの実行の書き込みを全部戻す / t18 1 つの entry に複数 thread の行 (別 thread の行が今回より
  前 / 後の日付) = 索引は全行の日付順・印は全行の最新・既存の行を落とさない / t25 相手の返事で待ちの項目の status を移す・
  要約に 1 行足す・一時の dir の添付を断る / t19 閉じた子の thread を辿る /
  t20 現在地の鍵 (鍵なし・古い鍵は止めて ✗ の行に現在地、 正しい鍵なら書く、 既定 off・空の現在地は止めない) /
  t21 空の要約 (印だけの要約は --summary で埋まる、 中身のある要約・inline の要約は変えない、 dry-run は知らせるだけ) /
  t22 結ぶ項目の決定欄 (`--decided-field`) を dry-run に全文出す・送った便を承認した本人の答え (`--asks-ledger` = 問いの台帳) が
  決定欄に無ければ 1 行で知らせる (承認の候補 = 送信の前後の時間内に答えた外への送信の問いで、 key がこの項目を名指すか、
  他の項目を名指さず同じ session が問うたもの。 止めない) / t23 添付 (dry-run に一覧・暗号化 zip・保存の command、 --apply は
  --attachments-saved <dir> 〔全部が名前か中身の sha256 で在る〕 か --attachments-skip '<理由>' が無いと止まる、 entry の
  attachments: に書く、 名前を付け替えて保存した添付は中身で照らして保存先の名前を書く・中身が違えば止まる、
  暗号化 zip の中身が隣に無ければ「未展開」、 人が書いた値の後ろに足す) / t23f フォームのリンク (読んだか読まない理由が無いと止まる、 entry の forms:) / t24 同じ差出人の未記録 (相手から届いた未記録の受信を
  新しい順に、 今記録する thread・別の相手は出さず、 記録済みの thread の後の催促は出す、 既定 off)。
同じ差出人の未記録 (2026-11-24、 規約 = docs/convention-design-principles.md#broadcast-obligation-blind-spot): `--same-sender-days N`
  (shim が渡す) で、 記録する thread の相手 (相手発の From、 無ければ自分の送信の宛先) から届いて台帳に messageId の無い受信を、
  同じ account の受信箱 N 日で dry-run と --apply の両方に「🔎 同じ差出人の未記録 M 通: 件名…」 と出す (知らせるだけ・書かない)。
  照合 = lib/same_sender.py (組織は domain、 大学・公の機関・無料のメール・`--same-sender-own-domain` は address だけ)。
添付 (2026-11-21、 規約 = conventions/mail-thread-ledger.md#attachment-substance): この記録で入る message に添付があれば、
  dry-run は名前・大きさ・暗号化 zip か (zip を読むだけで保存しない) と保存の command (`--attachment-save-hint`、 shim が渡す) を出し、
  `--apply` は `--attachments-saved <dir>` (添付が全部 dir に在る = 名前で照らし、 名前で無ければ Gmail から読んだ中身の sha256 を
  dir の直下の file と照らす。 付け替えた名前は entry に書く) か `--attachments-skip '<理由>'` を求める。 結果は entry の
  `attachments:` (書式 = lib/attachment_record.py)。 添付を開かない決まりの無人の書き手は `--attachments-pending '<理由>'` =
  「未保存」 と書いて記録し、 check-unsaved-attachments.py が拾う人に出し続ける (「保存しない」 と書くと網から外れる)。 署名の画像のような本文に埋めた画像は添付に数えない (lib/gmail_read.attachment_parts)。
フォーム (2026-12-24、 規約 = conventions/mail-thread-ledger.md#forms-behind-link): 相手から届いた、 この記録で入る message の本文に
  Google フォームのリンクがあれば、 dry-run は URL と読む command を出す。 shim が `--forms-gate on` を渡すと、 `--apply` は
  `--forms-read '<様式の在り処、 無ければ「様式は無い」>'` か `--forms-skip '<理由>'` を求める。 無人の書き手は `--forms-pending '<理由>'`。
  結果は entry の `forms:` (書式 = lib/form_links.py)。
下書き: Gmail は未送信の下書きも thread の message として返す。 lib/gmail_read が既定で除く (= 記録しない・返事の
  判定に入れない)。 下書きを記録してしまった既存の行は --relabel が外す。
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import getaddresses
from pathlib import Path

def _yaml_safe_load(stream):  # yaml.safe_load と同じ結果を C 版 (libyaml) で返す = 約 10 倍速 (2026-09-23)
    import yaml
    return yaml.load(stream, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
from recorded_ids import harvest_entry, harvest_message_ids, harvest_thread_ids  # noqa: E402
from todo_thread_links import handover_map, harvest_todo_refs, norm_account, owner_from, resolve_threads, thread_ids  # noqa: E402
# 項目の台帳 = <ledger>/todo/<id>.yaml (1 entry 1 file、 旧 <ledger>/TODO.yaml が残っていればそれも読む) = lib/todo_ledger.py
from todo_ledger import (LEGACY_NAME as TODO_LEGACY_NAME, TodoLedgerError, dedent_entry,  # noqa: E402
                         entry_text as todo_entry_text, indent_entry, load_todos_with_paths)
import gmail_read  # noqa: E402
import attachment_record  # noqa: E402
import form_links  # noqa: E402
import same_sender  # noqa: E402

SUMMARY_MAX_LINES = 3
HEX_RE = re.compile(r"^[0-9a-f]{16,}$")
MSG_LINE_RE = re.compile(r"^mid:([0-9a-f]{16,}) (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) ([←→]) (.*)$")
UPTO_RE = re.compile(r"^messageId:([0-9a-f]{16,}) \((\d{4}-\d{2}-\d{2} \d{2}:\d{2})\)$")
ENTRY_START_RE = re.compile(r'^- id: "?([^"\n]+?)"?\s*(#.*)?$')

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML が必要: pip install pyyaml")


@dataclass
class Config:
    """台帳の場所と、 記録に要る個人の値 (= shim が渡す。 engine に既定の個人値は無い)。"""
    root: Path
    ledgers: list[str]                       # <root>/<name>/inbox/*.yaml + <root>/<name>/todo/<id>.yaml (旧 TODO.yaml も)
    accounts: tuple[str, ...] = ()           # 試す順。 先頭 = 既定
    creds_dir: Path = Path.home() / ".gmail-mcp"
    owner_tokens: tuple[str, ...] = ()       # From にこれを含めば自分発 (→)
    status_enum: set[str] | None = None      # None = 検査しない
    closed_statuses: tuple[str, ...] = ()    # 閉じた項目の status。 渡せば、 項目を target にしたとき、 その項目へ現在地で
                                             # 続きを渡して閉じた項目の thread も辿る (todo_thread_links の handover)。 空 = 辿らない
    category_in: str = "received"
    category_out: str = "sent"
    ctx_reply: str = "{date} reply from {name} ({subj}) → next: {next}"        # 相手発・返事
    ctx_sent: str = "{date} replied to {name} ({subj}) → next: {next}"         # 自分発・返信
    ctx_new_in: str = "{date} mail from {name} ({subj}) → next: {next}"        # 相手発・返事でない
    ctx_new_out: str = "{date} sent to {name} ({subj}) → next: {next}"         # 自分発・返信でない
    tz: str = "local"
    cache_dir: Path = Path.home() / ".cache" / "record-reply"
    month_header: str = "# {year}-{month:02d} mail ledger"
    require_replaces: bool = False           # True = 現在地のある項目を書く --apply に、 dry-run が見せた鍵 (--replaces) を求める
    decided_field: str = "decided"           # 項目の決定欄 (dry-run に全文を出す。 送った便を承認した本人の答えがここにあるかを照らす)
    asks_ledger: Path | None = None          # 本人への問いの台帳 (ai-collaboration board_asks.py の JSON lines)。 None = 照らさない
    attachment_save_hint: str = ""           # 添付を保存する command の形 ({account} / {mid} を埋める。 shim が渡す。 空 = 道具の名を出さない)
    same_sender_days: int = 0                # > 0 = 記録する thread の相手から届いた未記録の受信を、 受信箱のこの日数で並べる (lib/same_sender.py)
    same_sender_own_domains: tuple[str, ...] = ()   # 相手の照合で domain で引かない本人の所属 (shim が渡す)
    reply_status: tuple[str, str] | None = None     # (待ちの status, 相手の返事を記録したら移す status)。 None = 移さない
    refuse_temp_dir: bool = False                   # True = --attachments-saved の一時の dir を断る
    forms_gate: bool = False                        # True = フォームのリンクのある便の --apply に --forms-read / --forms-skip を求める

    def tzinfo(self):
        if self.tz == "local":
            return datetime.now().astimezone().tzinfo
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(self.tz)
        except Exception:
            return timezone.utc


# ============================================================
# 台帳 (全 ledger の inbox + TODO) — 読み
# ============================================================
class Ledger:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.inbox: list[tuple[str, Path, dict]] = []      # (ledger, path, entry)
        self._harv: list[set[str]] = []
        self.todos: dict[str, tuple[str, Path, dict]] = {}  # todo id → (ledger, path, todo)
        self.by_id: dict[str, tuple[str, Path, dict]] = {}
        self.known: set[str] = set()
        self.meta: dict[str, dict] = {}
        self.inverse: dict[str, list[str]] = {}
        self.broken: list[str] = []
        for name in cfg.ledgers:
            d = cfg.root / name / "inbox"
            for p in sorted(d.glob("*.yaml")) if d.exists() else []:
                for e in self._load_list(p):
                    eid = e.get("id")
                    self.inbox.append((name, p, e))
                    self._harv.append(harvest_entry(e))
                    if isinstance(eid, str):
                        self.by_id[eid] = (name, p, e)
                        tid, acct = e.get("threadId"), e.get("account")
                        self.meta[eid] = {"threadId": tid if isinstance(tid, str) else None,
                                          "account": acct if isinstance(acct, str) else None}
                        for t in harvest_todo_refs(e):
                            self.inverse.setdefault(t, []).append(eid)
                    self.known |= self._harv[-1]
            try:
                for tp, t in load_todos_with_paths(cfg.root / name):   # todo/<id>.yaml (+ 旧 TODO.yaml)
                    if isinstance(t.get("id"), str):
                        self.todos[t["id"]] = (name, tp, t)
                    self.known |= harvest_entry(t)
            except TodoLedgerError as e:
                self.broken.append(str(e))

    def _load_list(self, p: Path) -> list[dict]:
        try:
            data = _yaml_safe_load(p.read_text(encoding="utf-8"))
        except Exception as e:
            self.broken.append(f"{p}: {str(e).splitlines()[0] if str(e) else 'parse error'}")
            return []
        return [x for x in (data if isinstance(data, list) else []) if isinstance(x, dict)]

    def entries_for_thread(self, tid: str, msg_ids: set[str]) -> list[tuple[str, Path, dict]]:
        return [(n, p, e) for (n, p, e), h in zip(self.inbox, self._harv)
                if tid in thread_ids(e.get("threadId")) or (h & msg_ids)]


# ============================================================
# Gmail (読むだけ)。 cache は移行専用。 selftest では差し替える
# ============================================================
class Gmail:
    def __init__(self, cfg: Config, use_cache: bool = False):
        self.cfg = cfg
        self.use_cache = use_cache
        self._svc: dict[str, object] = {}

    def service(self, account: str):
        if account not in self._svc:
            self._svc[account] = gmail_read.build_service(gmail_read.load_account_creds(self.cfg.creds_dir, account))
        return self._svc[account]

    def thread(self, account: str, tid: str, full: bool = True, refresh: bool = False,
               include_drafts: bool = False) -> list[dict] | None:
        svc = self.service(account)
        if svc is None:
            return None
        # v2 = labels つき・下書き除外の後 (v1 の cache は下書きを含み labels が無い = 読まない)
        cache = self.cfg.cache_dir / account / f"{tid}.{'full' if full else 'meta'}{'.drafts' if include_drafts else ''}.v2.json"
        self.last_tid = tid   # 呼び手が「本当の thread id」 を知るため (404 → 引き直しで変わる)
        if self.use_cache and not refresh and cache.exists():
            try:
                return json.loads(cache.read_text(encoding="utf-8"))
            except Exception:
                pass
        out = gmail_read.thread_messages(svc, tid, full=full, include_drafts=include_drafts)
        if out is None:
            # 返信の messageId で threads.get すると 404 = 本当の thread を引き直す
            real = gmail_read.thread_of_message(svc, tid)
            if not real or real == tid:
                return None
            return self.thread(account, real, full, refresh, include_drafts)
        if self.use_cache:
            try:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
        return out

    def thread_of_message(self, account: str, mid: str) -> str | None:
        return gmail_read.thread_of_message(self.service(account), mid)

    def attachment_bytes(self, account: str, mid: str, att_id: str) -> bytes | None:
        return gmail_read.attachment_bytes(self.service(account), mid, att_id)


# ============================================================
# 純関数 (表示・生成・判定)
# ============================================================
def stamp(cfg: Config, internal_ms) -> str:
    try:
        return datetime.fromtimestamp(int(internal_ms) / 1000, tz=cfg.tzinfo()).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "0000-00-00 00:00"


def from_display(from_hdr: str) -> str:
    s = (from_hdr or "").strip()
    name = s.split("<")[0].strip().strip('"').strip()
    if name:
        return name
    m = re.search(r"<([^>]+)>", s)
    return (m.group(1) if m else s) or "(unknown)"


def counterpart(cfg: Config, m: dict) -> str:
    """message の相手 = 相手発なら差出人、 自分発なら宛先 (To → Cc → Bcc の順に、 自分の address を除いた最初の人 + ` +N`)。

    自分発に差出人を出すと常に自分の名前になり、 「→ 自分」 が「自分宛て」 に読める (= 索引と現在地の両方で誤読の元)。
    """
    if not owner_from(m.get("from", ""), cfg.owner_tokens):
        return from_display(m.get("from", ""))
    for fld in ("to", "cc", "bcc"):
        people = [(n.strip(), a.strip()) for n, a in getaddresses([m.get(fld) or ""]) if (n or a).strip()]
        others = [(n, a) for n, a in people if not owner_from(f"{n} <{a}>", cfg.owner_tokens)]
        if others:
            n, a = others[0]
            return (n or a) + (f" +{len(others) - 1}" if len(others) > 1 else "")
    return from_display(m.get("to") or m.get("from", ""))   # 自分宛てだけ (控えの自分送り)


FORWARD_SUBJ_RE = re.compile(r"^\s*(?:\[[^\]]*\]\s*)?(?:fwd?|fw|転送)\s*[:：]", re.I)   # 先頭の接頭辞 (ML の [tag] は許す)


def answers_other_side(cfg: Config, msgs: list[dict], m: dict) -> bool:
    """m は返事か = 件名が転送でなく、 m より前に m の差出人と反対側 (自分 ⇔ 相手) の message が thread に在る。

    判定の較正 (実測、 台帳の全索引行 × Gmail の header): thread の順で見る本方式が最も外れない。 In-Reply-To は
    送信の道具が付けない / 道具に渡した「直前の自分の mail」 を指すので使えず、 参加者 (宛先が前に書いたか) は ML
    宛ての返信を外す。 本方式の外れは thread に入った転送だけ = 件名の先頭で外す。 下書きは msgs に来ない (lib が除く)。
    """
    if FORWARD_SUBJ_RE.match(m.get("subject") or ""):
        return False
    ours = owner_from(m.get("from", ""), cfg.owner_tokens)
    for x in msgs:
        if x["id"] == m["id"]:
            return False
        if owner_from(x.get("from", ""), cfg.owner_tokens) != ours:
            return True
    return False


def message_line(cfg: Config, m: dict) -> str:
    arrow = "→" if owner_from(m.get("from", ""), cfg.owner_tokens) else "←"
    return f"mid:{m['id']} {stamp(cfg, m.get('internalDate'))} {arrow} {counterpart(cfg, m)}"


def upto_value(cfg: Config, m: dict) -> str:
    return f"messageId:{m['id']} ({stamp(cfg, m.get('internalDate'))})"


def strip_quotes(body: str, limit: int = 2500) -> str:
    text = "\n".join(l for l in (body or "").splitlines() if not l.lstrip().startswith(">")).strip()
    return text[:limit] + (" …" if len(text) > limit else "")


def classify(msgs: list[dict], entry: dict | None, known: set[str]) -> dict[str, str]:
    in_entry = harvest_entry(entry) if entry else set()
    return {m["id"]: ("entry" if m["id"] in in_entry else ("known" if m["id"] in known else "new")) for m in msgs}


def pick_home(cands: list[tuple[str, Path, dict]], todo_id: str | None) -> tuple[str, Path, dict] | None:
    """home entry = 結ぶ項目に link する entry > 印を持つ entry > id の日付が新しい entry。"""
    if not cands:
        return None

    def key(c):
        e = c[2]
        return (1 if (todo_id and todo_id in harvest_todo_refs(e)) else 0,
                1 if isinstance(e.get("recorded_upto"), str) else 0, str(e.get("id", "")))
    return sorted(cands, key=key, reverse=True)[0]


def yaml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def render_new_entry(cfg: Config, entry_id: str, msgs: list[dict], record_ids: list[str], account: str,
                     todo_ids: list[str], summary: str, tid: str, attachments: str = "", forms: str = "") -> str:
    rec = [m for m in msgs if m["id"] in record_ids]
    anchor, latest = rec[0], rec[-1]
    ours = owner_from(anchor.get("from", ""), cfg.owner_tokens)
    lines = [f'- id: "{entry_id}"', f"  subject: {yaml_str(anchor.get('subject', '') or '(no subject)')}",
             f"  from: {yaml_str(anchor.get('from', ''))}"]
    if anchor.get("to"):
        lines.append(f"  to: {yaml_str(anchor['to'])}")
    if anchor.get("cc"):
        lines.append(f"  cc: {yaml_str(anchor['cc'])}")
    lines += [f"  account: {account}",
              f"  {'sent' if ours else 'received'}: \"{stamp(cfg, anchor.get('internalDate'))}\"",
              f'  threadId: "{tid}"', f'  messageId: "{anchor["id"]}"',
              f"  recorded_upto: {yaml_str(upto_value(cfg, latest))}", "  messages:"]
    lines += [f"    - {yaml_str(message_line(cfg, m))}" for m in rec]
    lines.append(f"  category: {cfg.category_out if owner_from(latest.get('from', ''), cfg.owner_tokens) else cfg.category_in}")
    if attachments:
        lines.append(f"  attachments: {yaml_str(attachments)}")
    if forms:
        lines.append(f"  forms: {yaml_str(forms)}")
    if todo_ids:
        lines.append("  related_todo:")
        lines += [f'    - "{t}"' for t in todo_ids]
    lines.append("  summary: |")
    lines += [f"    {l}" for l in (summary.strip().splitlines() or [SUMMARY_PLACEHOLDER])]
    return "\n".join(lines) + "\n"


SUMMARY_PLACEHOLDER = "(summary not written)"


def summary_is_empty(entry: dict) -> bool:
    """要約が空か、 --summary 無しで作った entry の印だけか (純関数)。"""
    return str((entry or {}).get("summary") or "").strip() in ("", SUMMARY_PLACEHOLDER)


def fill_summary_text(text: str, entry_id: str, summary: str) -> str:
    """既存の entry の空の要約を --summary で埋める (純関数)。 中身のある要約はそのまま返す = 人が書いた要約を上書きしない。

    なぜ (実測): --summary 無しで作った entry は要約が印だけのまま残り、 後で中身を書こうにも道具に口が無く、
    手で台帳を編集するしかなかった。 印のままの entry が溜まっていた。"""
    new = [f"    {l}" for l in summary.strip().splitlines()]
    lines = text.split("\n")
    b = find_block(lines, entry_id)
    if not b or not new:
        return text
    s, e = b
    sp = field_span(lines, s, e, "summary")
    if sp:
        head = lines[sp[0]].split(":", 1)[1].strip()
        body = [l.strip() for l in lines[sp[0] + 1:sp[1]] if l.strip()]
        if head not in ("|", "|-", "") or (body and body != [SUMMARY_PLACEHOLDER]):
            return text
        lines[sp[0]:sp[1]] = ["  summary: |"] + new
    else:
        pos = next((fs[0] for fs in (field_span(lines, s, e, f) for f in ("notes", "log")) if fs), None)
        pos = _block_tail(lines, s, e) if pos is None else pos
        lines[pos:pos] = ["  summary: |"] + new
    return "\n".join(lines)


def append_summary_text(text: str, entry_id: str, line: str) -> str:
    """既存の entry の要約の末尾に 1 行足す (純関数)。 前の行は 1 字も変えない (1 行の値は block に直して中身を保つ)。
    空の要約 (印だけ) は fill_summary_text と同じに置き換える。 同じ行が在れば何もしない。"""
    line = " ".join(line.split())
    lines = text.split("\n")
    b = find_block(lines, entry_id)
    if not b or not line:
        return text
    sp = field_span(lines, b[0], b[1], "summary")
    if not sp:
        return fill_summary_text(text, entry_id, line)
    raw = "\n".join(l[2:] if l.startswith("  ") else l for l in lines[sp[0]:sp[1]])
    try:
        old = str((_yaml_safe_load(raw) or {}).get("summary") or "")
    except Exception:
        return text
    if old.strip() in ("", SUMMARY_PLACEHOLDER):
        return fill_summary_text(text, entry_id, line)
    if line in (l.strip() for l in old.splitlines()):
        return text
    if lines[sp[0]].split(":", 1)[1].strip() in ("|", "|-"):
        end = sp[1]
        while end > sp[0] + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = [f"    {line}"]
    else:
        lines[sp[0]:sp[1]] = ["  summary: |"] + [f"    {l}" for l in old.strip().splitlines()] + [f"    {line}"]
    return "\n".join(lines)


TEMP_DIR_RE = re.compile(r"^(?:/private)?/(?:tmp|var/folders)(?:/|$)|/scratchpad(?:/|$)")


def temp_dir_refusal(cfg: Config, d: Path) -> str | None:
    """添付の保存先が一時の dir なら止める理由 (純関数)。 なぜ (実測): 一時の dir を渡した記録 3 件は、 その path がそのまま
    entry に残り、 後で開けず手で直した。"""
    if not cfg.refuse_temp_dir or not TEMP_DIR_RE.search(str(d)):
        return None
    return (f"--attachments-saved {d} は一時の dir = 後で消えて、 記録の path が開けなくなる。 最後の置き場 (案件の dir) に移して"
            "から、 その dir を渡す (名前を付け替えてもよい = 中身の sha256 で照らす、 exit 1)")


def status_after_reply(cfg: Config, todo: dict | None, plans: list[dict], given: str | None) -> str | None:
    """相手の返事を記録するとき、 待ちのままの項目を移す先の status (純関数)。 移さないなら None。

    なぜ (実測): 返事を記録しても status が待ちのまま残り、 こちらが返していないことが、 待ちの一覧 (相手が黙っている) にも
    こちらの返事を待つ人の一覧にも出ず、 2 週間見落とした。 `--status` を渡した記録はその値が勝つ (まだ相手を待つなら待ちと書く)。"""
    if given or not cfg.reply_status or not todo or not plans:
        return None
    waiting, after = cfg.reply_status
    if str(todo.get("status") or "").strip() != waiting:
        return None
    p = context_plan(plans)
    rec = [m for m in p["msgs"] if m["id"] in p["record"]]
    if not rec or owner_from(rec[-1].get("from", ""), cfg.owner_tokens):
        return None
    return after


def find_block(lines: list[str], entry_id: str) -> tuple[int, int] | None:
    starts = [i for i, l in enumerate(lines) if l.startswith("- id:")]
    for k, i in enumerate(starts):
        m = ENTRY_START_RE.match(lines[i])
        if m and m.group(1).strip() == entry_id:
            return i, (starts[k + 1] if k + 1 < len(starts) else len(lines))
    return None


def field_span(lines: list[str], s: int, e: int, fld: str) -> tuple[int, int] | None:
    pat = re.compile(rf"^  {re.escape(fld)}:(\s|$)")
    for i in range(s, e):
        if pat.match(lines[i]):
            j = i + 1
            while j < e and (lines[j].startswith("    ") or lines[j].startswith("  -") or not lines[j].strip()):
                if not lines[j].strip() and (j + 1 >= e or not (lines[j + 1].startswith("    ") or lines[j + 1].startswith("  -"))):
                    break
                j += 1
            return i, j
    return None


def _block_tail(lines: list[str], s: int, e: int) -> int:
    j = e
    while j > s and not lines[j - 1].strip():
        j -= 1
    return j


def merge_order(lines: list[str]) -> list[str]:
    """索引の行を日付順に並べる (同じ分の行は元の順 = stable)。 読めない行は直前の読める行の日付で並べる (= 位置を保つ)。"""
    keyed, last = [], ""
    for x in lines:
        m = MSG_LINE_RE.match(x)
        last = m.group(2) if m else last
        keyed.append((last, x))
    return [x for _, x in sorted(keyed, key=lambda kx: kx[0])]


def latest_upto(lines: list[str]) -> str | None:
    """索引の全行のうち最新の行 (同じ分なら後の行) を指す recorded_upto の値。 読める行が無ければ None。"""
    best = None
    for x in lines:
        m = MSG_LINE_RE.match(x)
        if m and (best is None or m.group(2) >= best.group(2)):
            best = m
    return f"messageId:{best.group(1)} ({best.group(2)})" if best else None


def update_entry_text(cfg: Config, text: str, entry_id: str, msgs: list[dict], record_ids: list[str],
                      todo_id: str | None, add_thread: bool, tid: str, reset: bool = False) -> str:
    """既存 entry に threadId (無ければ) / recorded_upto / messages / related_todo を書く (置換か挿入)。

    reset=False (通常の記録): 索引 = 既存の行 ∪ この entry が持つ id (threadId と同値の root を含む = agent が今 thread を
      見て記録している) ∪ 今回記録する id。
    reset=True (移行): 索引 = record_ids ∪ 既存の行。 ただし thread の root は record_ids に無ければ載せない。
      残る id が無ければ印と索引を外す。
    どちらも索引は**全行** (今回の thread に無い既存の行 = 別 thread の行を含む) の日付順、 印 = 全行の最新。 1 つの entry が
    複数の thread の home になる (本文の mid で別 thread の message も拾う) ため、 今回の thread の行だけで並べて印を
    決めると、 別 thread の行との順が崩れ印が戻る (= 書き込み時の検査で止まった、 実測)。
    """
    lines = text.split("\n")
    span = find_block(lines, entry_id)
    if span is None:
        raise KeyError(entry_id)
    s, e = span
    entry = _yaml_safe_load("\n".join(lines[s:e])) or [{}]
    entry = entry[0] if isinstance(entry, list) else entry
    by_id = {m["id"]: m for m in msgs}
    existing = [x for x in (entry.get("messages") or []) if isinstance(x, str)]
    have = {MSG_LINE_RE.match(x).group(1) for x in existing if MSG_LINE_RE.match(x)}
    new_lines = [x for x in existing if not any(x.startswith(f"mid:{mid} ") for mid in by_id)]  # thread に無い行は残す
    if reset:
        root = msgs[0]["id"] if msgs else None
        keep = {mid for mid in have if not (mid == root and mid not in record_ids)}
        want_ids = [mid for mid in [m["id"] for m in msgs] if mid in record_ids or mid in keep]
    else:
        own = harvest_entry(entry) & set(by_id)
        want_ids = [mid for mid in [m["id"] for m in msgs] if mid in have or mid in own or mid in record_ids]
    for mid in want_ids:
        old = next((x for x in existing if x.startswith(f"mid:{mid} ")), None)
        new_lines.append(old if old is not None else message_line(cfg, by_id[mid]))
    new_lines = merge_order(new_lines)   # 別 thread の既存の行と今回の行を合わせて日付順
    upto = latest_upto(new_lines)        # 印 = 全行の最新 (今回の thread の最新ではない)
    edits = []
    if reset and not want_ids and not new_lines:
        for f in ("recorded_upto", "messages"):
            fs = field_span(lines, s, e, f)
            if fs:
                edits.append((fs[0], fs[1], []))
        for a, b, rep in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
            lines[a:b] = rep
        return "\n".join(lines)
    upto_line = f"  recorded_upto: {yaml_str(upto)}" if upto else None
    sp = field_span(lines, s, e, "recorded_upto")
    if sp and upto_line:
        edits.append((sp[0], sp[1], [upto_line]))
    msp = field_span(lines, s, e, "messages")
    mblock = ["  messages:"] + [f"    - {yaml_str(x)}" for x in new_lines]
    if msp:
        edits.append((msp[0], msp[1], mblock))
    ins = None
    for f in ("email_ref", "messageId", "dup_messageId", "threadId"):
        fs = field_span(lines, s, e, f)
        if fs and (ins is None or fs[1] > ins):
            ins = fs[1]
    if ins is None:
        for f in ("category", "related_todo", "cross_ref", "summary", "notes", "log"):
            fs = field_span(lines, s, e, f)
            if fs:
                ins = fs[0]
                break
    if ins is None:
        ins = _block_tail(lines, s, e)
    insert_lines = []
    if add_thread and not thread_ids(entry.get("threadId")):
        insert_lines.append(f'  threadId: "{tid}"')
    if not sp and upto_line:
        insert_lines.append(upto_line)
    if not msp:
        insert_lines += mblock
    if insert_lines:
        edits.append((ins, ins, insert_lines))
    if todo_id and todo_id not in harvest_todo_refs(entry):
        rsp = field_span(lines, s, e, "related_todo")
        if rsp and isinstance(entry.get("related_todo"), str):   # 1 行の文字列の欄は list に直してから足す (そのまま足すと YAML が壊れる)
            edits.append((rsp[0], rsp[1], ["  related_todo:", f'    - {yaml_str(entry["related_todo"])}', f'    - "{todo_id}"']))
        elif rsp:
            edits.append((rsp[1], rsp[1], [f'    - "{todo_id}"']))
        else:
            pos = None
            for f in ("cross_ref", "summary", "notes", "log"):
                fs = field_span(lines, s, e, f)
                if fs:
                    pos = fs[0]
                    break
            pos = _block_tail(lines, s, e) if pos is None else pos
            edits.append((pos, pos, ["  related_todo:", f'    - "{todo_id}"']))
    for a, b, rep in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
        lines[a:b] = rep
    return "\n".join(lines)


def update_todo_text(text: str, todo_id: str, context: str, today: str, status: str | None, tid: str | None) -> str:
    lines = text.split("\n")
    span = find_block(lines, todo_id)
    if span is None:
        raise KeyError(todo_id)
    s, e = span
    entry = _yaml_safe_load("\n".join(lines[s:e]))[0]
    edits = []
    ctx_line = f"  status_context: {yaml_str(context)}"
    sp = field_span(lines, s, e, "status_context")
    if sp:
        edits.append((sp[0], sp[1], [ctx_line]))
    else:
        st = field_span(lines, s, e, "status")
        pos = st[1] if st else _block_tail(lines, s, e)
        edits.append((pos, pos, [ctx_line]))
    up = field_span(lines, s, e, "updated")
    up_line = f'  updated: "{today}"'
    if up:
        edits.append((up[0], up[1], [up_line]))
    else:
        cr = field_span(lines, s, e, "created")
        pos = cr[1] if cr else _block_tail(lines, s, e)
        edits.append((pos, pos, [up_line]))
    if status:
        st = field_span(lines, s, e, "status")
        if st:
            edits.append((st[0], st[1], [f"  status: {status}"]))
    er = entry.get("email_ref")
    if tid and (er is None or (isinstance(er, str) and not er.strip())):
        es = field_span(lines, s, e, "email_ref")
        er_line = f'  email_ref: "threadId:{tid}"'
        if es:
            edits.append((es[0], es[1], [er_line]))
        else:
            src = field_span(lines, s, e, "source")
            pos = src[1] if src else _block_tail(lines, s, e)
            edits.append((pos, pos, [er_line]))
    for a, b, rep in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
        lines[a:b] = rep
    return "\n".join(lines)


def append_entry_text(text: str, entry_text: str) -> str:
    base = text.rstrip("\n")
    return (base + "\n\n" if base else "") + entry_text


def check_entry(entry: dict) -> list[str]:
    """印と索引の整合 (--check の 1 entry 分)。 問題の list (空 = OK)。"""
    probs = []
    upto, msgs = entry.get("recorded_upto"), entry.get("messages")
    if upto is None and msgs is None:
        return probs
    if upto is None or msgs is None:
        return ["recorded_upto と messages は対で書く (片方だけ)"]
    um = UPTO_RE.match(str(upto))
    if not um:
        return [f"recorded_upto の書式: {upto!r}"]
    mids, stamps = [], []
    for x in msgs if isinstance(msgs, list) else []:
        m = MSG_LINE_RE.match(str(x))
        if not m:
            probs.append(f"messages 行の書式: {x!r}")
            continue
        mids.append(m.group(1))
        stamps.append(m.group(2))
    if not mids:
        return probs + ["messages が空"]
    if um.group(1) not in mids:
        probs.append("recorded_upto の id が messages に無い")
    if stamps and um.group(2) != max(stamps):
        probs.append(f"recorded_upto {um.group(2)} ≠ messages の最新 {max(stamps)} (印の進め忘れ or 手書き)")
    if stamps != sorted(stamps):
        probs.append("messages が日付順でない")
    if not set(mids) <= harvest_entry(entry):
        probs.append("round-trip: messages の id が harvester で拾われない")
    return probs


# ============================================================
# 書き込み (= 読み直し → 書く → 再 parse → 検証 → 外れたら戻す)
# ============================================================
class WriteFailed(Exception):
    pass


def write_verified(path: Path, new_text: str, verify) -> None:
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_text, encoding="utf-8")
    try:
        data = _yaml_safe_load(path.read_text(encoding="utf-8"))
        why = verify(data if isinstance(data, (list, dict)) else None)   # dict = todo/<id>.yaml (1 file 1 entry)
    except Exception as e:
        why = f"再 parse 失敗: {str(e).splitlines()[0] if str(e) else e}"
    if why:
        path.write_text(old, encoding="utf-8")
        raise WriteFailed(f"{path}: {why} — 元の text に戻した")


def _verify_inbox(entry_id: str, n_before: int, created: bool, want_mids: set[str], want_att: str | None = None,
                  want_forms: str | None = None):
    def v(data):
        if not isinstance(data, list):
            return "list として読めない"
        if len(data) != n_before + (1 if created else 0):
            return f"entry 数が {n_before} → {len(data)} (期待 {n_before + (1 if created else 0)})"
        e = next((x for x in data if isinstance(x, dict) and x.get("id") == entry_id), None)
        if e is None:
            return f"entry {entry_id} が無い"
        probs = check_entry(e)
        if probs:
            return "; ".join(probs)
        if not want_mids <= harvest_entry(e):
            return "round-trip: 書いた mid が harvester で拾われない"
        if want_att and want_att not in str(e.get("attachments") or ""):
            return "attachments が期待と違う"
        if want_forms and want_forms not in str(e.get("forms") or ""):
            return "forms が期待と違う"
        return None
    return v


def _verify_todo(todo_id: str, n_before: int, context: str, today: str, status: str | None):
    def v(data):
        items = data if isinstance(data, list) else ([data] if isinstance(data, dict) else None)   # dict = todo/<id>.yaml
        if items is None or len(items) != n_before:
            return "entry 数が変わった / 読めない"
        t = next((x for x in items if isinstance(x, dict) and x.get("id") == todo_id), None)
        if t is None:
            return f"項目 {todo_id} が無い"
        if t.get("status_context") != context:
            return "status_context が期待と違う"
        if str(t.get("updated")) != today:
            return "updated が期待と違う"
        if status and t.get("status") != status:
            return "status が期待と違う"
        return None
    return v


# ============================================================
# 1 回の記録 (plan → 表示 → apply)
# ============================================================
def resolve_target(cfg: Config, target: str, ledger: Ledger, gmail, account_opt: str | None):
    notes = []
    default = cfg.accounts[0] if cfg.accounts else ""
    if target in ledger.todos:
        _, _, todo = ledger.todos[target]
        handed = ()
        if cfg.closed_statuses:   # 子を「続きは <id> へ」 と閉じた後の返事も、 親を target にして記録できる (見張りと同じ辺)
            closed = set(cfg.closed_statuses)
            handed = handover_map([t for _n, _p, t in ledger.todos.values()],
                                  lambda t: str(t.get("status", "")).strip() not in closed).get(target, ())
        pairs = resolve_threads(todo, ledger.meta, ledger.inverse, known_accounts=cfg.accounts, default_account=default,
                                handed_over=handed)
        if account_opt:
            pairs = [(t, account_opt) for t, _ in pairs]
        if not pairs:
            notes.append(f"項目 {target} からは thread を辿れない (cross_ref の inbox 参照 / email_ref / related_todo の逆引きが空)")
        return pairs, target, notes
    if target in ledger.by_id:
        _, _, e = ledger.by_id[target]
        acct = account_opt or norm_account(e.get("account"), cfg.accounts) or default
        tids = thread_ids(e.get("threadId"))
        if tids:
            return [(t, acct) for t in tids], None, notes
        for mid in sorted(harvest_entry(e)):
            t = gmail.thread_of_message(acct, mid)
            if t:
                return [(t, acct)], None, notes
        notes.append(f"entry {target} に threadId が無く、 id から thread を引けなかった")
        return [], None, notes
    if HEX_RE.match(target):
        for _, _, e in ledger.inbox:
            if target in thread_ids(e.get("threadId")) or target in harvest_entry(e):
                acct = account_opt or norm_account(e.get("account"), cfg.accounts) or default
                if target in thread_ids(e.get("threadId")):
                    return [(target, acct)], None, notes
                t = gmail.thread_of_message(acct, target)
                if t:
                    return [(t, acct)], None, notes
        for acct in ([account_opt] if account_opt else list(cfg.accounts)):
            if gmail.service(acct) is None:
                continue
            t = gmail.thread_of_message(acct, target)
            if t:
                if not account_opt:
                    notes.append(f"account は {acct} と推定 (最初に当たった account。 違えば --account)")
                return [(t, acct)], None, notes
            if gmail.thread(acct, target, full=False):
                if not account_opt:
                    notes.append(f"account は {acct} と推定 (最初に当たった account。 違えば --account)")
                return [(target, acct)], None, notes
        notes.append(f"{target} はどの account でも引けない (項目 id / entry id でもない)")
        return [], None, notes
    notes.append(f"{target} は項目 id / entry id / 16 進 id のどれでもない")
    return [], None, notes


def plan_thread(cfg: Config, tid: str, account: str, msgs: list[dict], ledger: Ledger, todo_id: str | None, args) -> dict:
    ids = {m["id"] for m in msgs}
    cands = ledger.entries_for_thread(tid, ids)
    home = pick_home(cands, todo_id)
    state = classify(msgs, home[2] if home else None, ledger.known)
    new_ids = [m["id"] for m in msgs if state[m["id"]] == "new"]
    known_ids = [m["id"] for m in msgs if state[m["id"]] == "known"]
    record_ids = [m["id"] for m in msgs if state[m["id"]] != "entry"]
    p = {"tid": tid, "account": account, "msgs": msgs, "state": state, "home": home, "cands": cands,
         "new": new_ids, "known_elsewhere": known_ids, "record": record_ids, "warn": [], "create": None}
    if home is None:
        name = args.ledger_for_new or (ledger.todos[todo_id][0] if todo_id and todo_id in ledger.todos else cfg.ledgers[0])
        anchor = next((m for m in msgs if m["id"] in record_ids), msgs[0] if msgs else None)
        if anchor is None:
            return p
        if args.id:
            eid = args.id
        elif args.slug:
            kind = "sent" if owner_from(anchor.get("from", ""), cfg.owner_tokens) else "received"
            slug = re.sub(r"-(?:sent|received)$", "", args.slug)
            if slug != args.slug:
                p["warn"].append(f"--slug の末尾の -sent / -received は道具が付ける = 外した ({args.slug} → {slug})")
            eid = f"{stamp(cfg, anchor.get('internalDate'))[:10]}-{slug}-{kind}"
        else:
            eid = None
            p["warn"].append("新規 entry になる = --slug <romaji> か --id <entry id> が要る (apply しない)")
        if eid and eid in ledger.by_id:
            p["warn"].append(f"entry id {eid} は既に在る (--id で別の id を)")
            eid = None
        if eid:
            p["create"] = {"ledger": name, "path": cfg.root / name / "inbox" / f"{eid[:7]}.yaml", "id": eid}
            if not record_ids:
                p["record"] = [m["id"] for m in msgs]
    return p


def show_plan(cfg: Config, p: dict, out=print) -> None:
    h = p["home"]
    where = (f"{h[0]}/{h[1].name}:{h[2].get('id')}" if h else
             (f"新規 → {p['create']['ledger']}/{p['create']['path'].name}:{p['create']['id']}" if p["create"] else "新規 (id 未定)"))
    out(f"\n● thread {p['tid']} ({p['account']}) — {len(p['msgs'])} 通 / 未記録 {len(p['new'])} / 他所で記録済み {len(p['known_elsewhere'])} / home へ反映 {len(p['record'])} / home = {where}")
    if p["known_elsewhere"] and (p["home"] or p["create"]):
        out("  (他所済も --apply で home の索引へ反映する。 未記録 0 でも反映対象が残る)")
    if len(p["cands"]) > 1:
        out(f"  (この thread の entry は {len(p['cands'])} 件: " + ", ".join(f"{c[0]}:{c[2].get('id')}" for c in p["cands"]) + " — home に足す。 他は触らない)")
    for m in p["msgs"]:
        tag = {"entry": "  記録済 ", "known": "  他所済 ", "new": "★ 未記録 "}[p["state"][m["id"]]]
        out(f"  {tag} {message_line(cfg, m)}  {(m.get('subject') or '')[:60]}")
    for m in p["msgs"]:
        if p["state"][m["id"]] == "new" and m.get("body"):
            out(f"\n  ── 未記録 {m['id']} {from_display(m.get('from', ''))} {stamp(cfg, m.get('internalDate'))} ──")
            out("  " + strip_quotes(m["body"]).replace("\n", "\n  "))
    for w in p["warn"]:
        out(f"  ⚠️ {w}")


# ============================================================
# 添付 (この記録で入る message の添付を一覧し、 保存したか・保存しない理由を求めて entry に書く)
# 規約 = conventions/mail-thread-ledger.md#attachment-substance、 書式と状態 = lib/attachment_record.py
# ============================================================
ZIP_PEEK_MAX = 30 * 1024 * 1024   # これより大きい zip は暗号化を確かめに読まない (読むだけでも重い)


def plan_attachments(p: dict) -> list[dict]:
    """この記録で入る message (p["record"]) の添付 = [{mid, filename, mimeType, size, attachmentId, encrypted}] (純関数)。
    既に entry に在る message の添付は数えない (= 前の記録の時点で扱った)。"""
    rec = set(p.get("record") or [])
    return [dict(a, mid=m["id"], encrypted=None) for m in p.get("msgs") or [] if m["id"] in rec
            for a in (m.get("attachments") or [])]


def peek_encryption(gmail, account: str, atts: list[dict]) -> None:
    """zip の添付を読み (保存しない)、 暗号化の印を a["encrypted"] に入れる。 読めなければ None のまま。"""
    reader = getattr(gmail, "attachment_bytes", None)
    if reader is None:
        return
    for a in atts:
        if gmail_read.is_zip(a) and a.get("attachmentId") and int(a.get("size") or 0) <= ZIP_PEEK_MAX:
            a["encrypted"] = gmail_read.zip_encrypted(reader(account, a["mid"], a["attachmentId"]))


def _human_size(n) -> str:
    n = int(n or 0)
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else (f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} B")


def _att_kind(a: dict) -> str:
    if gmail_read.is_zip(a):
        return {True: "暗号化 zip", False: "zip (暗号化なし)", None: "zip (暗号化か読めなかった)"}[a.get("encrypted")]
    return a.get("mimeType") or "?"


def show_attachments(cfg: Config, p: dict, out=print) -> None:
    atts = p.get("attachments") or []
    if not atts:
        return
    out(f"\n  📎 添付 {len(atts)} 件 (この記録で入る message。 「添付にある」 は記録ではない = 開いて保存し、 当日に要る事実を要約に書く):")
    for a in atts:
        out(f"     - {a.get('filename')}  ({_human_size(a.get('size'))}, {_att_kind(a)})  mid:{a['mid']}")
    for mid in dict.fromkeys(a["mid"] for a in atts):
        if cfg.attachment_save_hint:
            out("     保存: " + cfg.attachment_save_hint.format(account=p["account"], mid=mid))
    out("     取り込む前に検査を通す (ネット由来の file)。 保存したら --attachments-saved <dir>、 保存しないなら --attachments-skip '<理由>'")
    if any(a.get("encrypted") for a in atts):
        out("     🔒 暗号化 zip = パスワードは別便で来る。 まだ届いていなければ、 その便を見張る (項目の watch_query) を立て、 届いた turn で開く")


def _git_place(d: Path) -> tuple[Path, Path] | None:
    """d が git の作業 tree の中なら (その作業 tree の root, 本体の clone の root)。 linked worktree でなければ 2 つは同じ。"""
    r = subprocess.run(["git", "-C", str(d), "rev-parse", "--show-toplevel", "--git-common-dir"], capture_output=True, text=True)
    out = r.stdout.splitlines()
    if r.returncode != 0 or len(out) != 2:
        return None
    top, common = Path(out[0]).resolve(), Path(out[1])
    common = (common if common.is_absolute() else d / common).resolve()
    return top, (common.parent if common.name == ".git" else top)


def _display_dir(cfg: Config, d: Path) -> str:
    """entry に書く保存先 = 後で誰が読んでも開ける path (root からの相対 → home からの相対)。
    origin から切った一時の worktree の中の dir は、 本体の clone の同じ path で書く (worktree は commit の後に消える =
    絶対 path で書くと、 file は repo に在るのに記録の path が開けない。 実測)。 root の外の一時の clone は「<clone の名>/<中の path>」。"""
    d = d.resolve()
    try:
        place = _git_place(d)
    except OSError:   # git の無い機械
        place = None
    if place and place[0] != place[1]:
        d = place[1] / d.relative_to(place[0])
    for base, head in ((cfg.root.resolve(), ""), (Path.home().resolve(), "~/")):
        try:
            return head + str(d.relative_to(base)) + "/"
        except ValueError:
            continue
    if place:
        return str(Path(place[1].name) / d.relative_to(place[1])) + "/"
    return str(d) + "/"


def attachment_fetcher(gmail, account: str):
    """添付の dict → 中身の bytes を返す関数 (読めなければ None)。 gmail が添付を読めなければ None (= 名前だけで照らす)。"""
    reader = getattr(gmail, "attachment_bytes", None)
    if reader is None:
        return None

    def fetch(a: dict):
        if not a.get("attachmentId") or not a.get("mid"):
            return None
        try:
            return reader(account, a["mid"], a["attachmentId"])
        except Exception:
            return None
    return fetch


def attachments_decision(cfg: Config, args, atts: list[dict], fetch=None) -> tuple[str | None, str | None, list[str]]:
    """(entry の attachments: に書く値, --apply を止める理由, 知らせ)。 添付つきの message を記録する --apply は、
    保存した dir (--attachments-saved) か保存しない理由 (--attachments-skip) を求める。 保存先は名前で照らし、
    名前で見つからない添付は fetch (= attachment_fetcher) が返す中身の sha256 で照らす (attachment_record.locate_in_dir)。
    添付を開かない決まりの無人の書き手だけは「未保存」 (--attachments-pending) で記録する = 止めの文には出さない
    (開ける人がここに逃げない。 逃げても網が出し続ける)。

    なぜ (実測): 本文が「詳細は添付」 の便を、 要約に「添付にある」 と書くだけで記録し、 添付 (暗号化 zip、 パスワードは
    別便) を開かなかった。 当日の事実 (服装・担当) を本人が尋ねたとき、 記録のどこにも無かった。 止めを道具に置くのは、
    規則の文だけでは記録の turn に添付が目に入らないため (dry-run が添付を見せていなかった)。"""
    saved = getattr(args, "attachments_saved", None)
    skip = getattr(args, "attachments_skip", None)
    pending = getattr(args, "attachments_pending", None)
    notes: list[str] = []
    if pending is not None and (saved or skip is not None):
        return None, "--attachments-pending は --attachments-saved / --attachments-skip と一緒に使わない (exit 1)", notes
    if pending is not None:   # 無人の書き手は添付の有無を知らずに毎回渡す = 添付が無ければ何も書かない・知らせない
        if not pending.strip():
            return None, "--attachments-pending には、 誰がなぜ開いていないかを書く (exit 1)", notes
        return (attachment_record.value_for(atts, pending_reason=pending) if atts else None), None, notes
    if not atts:
        if saved or skip is not None:
            notes.append("ℹ️ この記録で入る message に添付は無い = --attachments-saved / --attachments-skip は使わない")
        return None, None, notes
    if saved and skip is not None:
        return None, "--attachments-saved と --attachments-skip は片方だけ (exit 1)", notes
    if skip is not None:
        if not skip.strip():
            return None, "--attachments-skip には保存しない理由を書く (exit 1)", notes
        return attachment_record.value_for(atts, skip_reason=skip), None, notes
    if not saved:
        return None, ("添付つきの message を記録する --apply は、 添付を開いて保存した dir を --attachments-saved <dir> で渡すか、"
                      " 保存しない理由を --attachments-skip '<理由>' で書く (exit 1)"), notes
    d = Path(saved).expanduser()
    if not d.is_absolute():
        d = Path.cwd() / d if (Path.cwd() / d).is_dir() else cfg.root / d
    temp = temp_dir_refusal(cfg, d)
    if temp:
        return None, temp, notes
    located = attachment_record.locate_in_dir(atts, d, fetch)
    missing = list(dict.fromkeys(str(a.get("filename") or "?") for a, s in zip(atts, located) if s is None))
    if missing:
        how = ("名前で見つからず、 中身 (sha256) で一致する file も無い。 Gmail から中身を読めなかった添付は名前だけで照らした" if fetch
               else "名前で見つからない (添付の中身を読めない = sha256 では照らしていない)")
        return None, f"--attachments-saved {saved} に無い添付: {', '.join(missing)} ({how}。 保存してから渡す、 exit 1)", notes
    for got, s in attachment_record.renamed(atts, located):
        notes.append(f"ℹ️ 名前の違う添付を中身 (sha256) で見つけた: {got} = 保存先の {s}")
    locked = any(a.get("encrypted") for a in atts) and not attachment_record.extracted_beside(atts, d, located)
    if locked:
        notes.append("🔒 暗号化 zip の中身が保存先に無い = 「未展開」 と書く。 パスワードの便が届いた turn で開き、 要約と attachments: を直す")
    return attachment_record.value_for(atts, saved_dir=_display_dir(cfg, d), locked=locked, saved_as=located), None, notes


def plan_forms(cfg: Config, p: dict) -> list[str]:
    """この記録で入る、 相手から届いた message の本文に在るフォームの URL (純関数)。 自分が送った便と、 entry の forms: に
    もう書いてある URL は数えない。"""
    rec = set(p.get("record") or [])
    done = str((p["home"][2] if p.get("home") else {}).get("forms") or "")
    return [u for u in dict.fromkeys(u for m in p.get("msgs") or [] if m["id"] in rec and not owner_from(m.get("from", ""), cfg.owner_tokens)
                                     for u in (m.get("forms") or [])) if u not in done]


def show_forms(p: dict, out=print) -> None:
    urls = p.get("forms") or []
    if not urls:
        return
    out(f"\n  📝 フォームのリンク {len(urls)} 本 (様式・別紙・対象の一覧がフォームの先のページに在ることがある = 開いて読む。 答えは入れない):")
    for u in urls:
        out(f"     python3 {HERE / 'google-form-outline.py'} {u}")
    out("     読んだら --forms-read '<様式の在り処、 無ければ「様式は無い」>'、 読まないなら --forms-skip '<理由>'")


def forms_decision(cfg: Config, args, urls: list[str]) -> tuple[str | None, str | None, list[str]]:
    """(entry の forms: に書く値, --apply を止める理由, 知らせ)。 形は attachments_decision と同じ。

    なぜ (実測): 本文に「様式はフォームの回答欄から落とす」 とある便を、 フォームを開かずに記録し、 後になるまで誰も様式を
    見なかった。 規則の文だけでは、 記録の turn にフォームの先が目に入らない。"""
    read, skip, pending = (getattr(args, k, None) for k in ("forms_read", "forms_skip", "forms_pending"))
    if pending is not None:   # 無人の書き手は毎回渡す = フォームが無ければ何も書かない
        if read is not None or skip is not None or not pending.strip():
            return None, "--forms-pending には誰がなぜ開いていないかを書き、 ほかの --forms-* と一緒に使わない (exit 1)", []
        return (form_links.value_for(urls, pending_reason=pending) if urls else None), None, []
    given = [v for v in (read, skip) if v is not None]
    if not urls:
        return None, None, ["ℹ️ この記録で入る message にフォームのリンクは無い = --forms-read / --forms-skip は使わない"] if given else []
    if len(given) > 1 or (given and not given[0].strip()):
        return None, "--forms-read (様式の在り処) か --forms-skip (読まない理由) のどちらか 1 つに、 中身を書く (exit 1)", []
    if not given:
        return None, ("フォームのリンクのある便を記録する --apply は、 フォームを読んで --forms-read '<様式の在り処、 無ければ「様式は無い」>' を渡すか、"
                      " 読まない理由を --forms-skip '<理由>' で書く (exit 1)") if cfg.forms_gate else None, []
    return form_links.value_for(urls, read=read, skip_reason=skip), None, []


def set_forms_text(text: str, entry_id: str, value: str) -> str:
    """entry の forms: を書く (純関数)。 欄が無ければ category の後に足し、 在れば後ろに継ぎ足す。"""
    lines = text.split("\n")
    b = find_block(lines, entry_id)
    if not b:
        return text
    s, e = b
    sp = field_span(lines, s, e, "forms")
    if sp:
        try:
            old = str((_yaml_safe_load("\n".join(l[2:] if l.startswith("  ") else l for l in lines[sp[0]:sp[1]])) or {}).get("forms") or "").strip()
        except Exception:
            old = ""
        if value in old:
            return text
        lines[sp[0]:sp[1]] = [f"  forms: {yaml_str(old + form_links.JOIN + value if old else value)}"]
    else:
        pos = next((fs[1] for fs in (field_span(lines, s, e, f) for f in ("attachments", "category")) if fs), None)
        if pos is None:
            pos = next((fs[0] for fs in (field_span(lines, s, e, f) for f in ("summary", "notes")) if fs), _block_tail(lines, s, e))
        lines[pos:pos] = [f"  forms: {yaml_str(value)}"]
    return "\n".join(lines)


def set_attachments_text(text: str, entry_id: str, value: str) -> str:
    """entry の attachments: を書く (純関数)。 欄が無い・「なし」・「未展開」 なら置き換え、 人が書いた別の値があれば後ろに足す。
    「未保存」 は別の message の添付の印 = 置き換えずに足す (前の「未保存」 も、 書く値が「未保存」 のときの前の「未展開」 も残す)。"""
    lines = text.split("\n")
    b = find_block(lines, entry_id)
    if not b:
        return text
    s, e = b
    new_line = f"  attachments: {yaml_str(value)}"
    sp = field_span(lines, s, e, "attachments")
    if sp:
        try:
            old = (_yaml_safe_load("\n".join(l[2:] if l.startswith("  ") else l for l in lines[sp[0]:sp[1]])) or {}).get("attachments")
        except Exception:
            old = None
        old_state = attachment_record.state_of(old)
        if str(old or "") == value or (value in str(old or "") and old_state != "locked"):
            return text
        if old_state not in ("absent", "none", "locked") or (
                old_state == "locked" and attachment_record.state_of(value) == "pending"):
            new_line = f"  attachments: {yaml_str(str(old).strip() + attachment_record.JOIN + value)}"
        lines[sp[0]:sp[1]] = [new_line]
    else:
        pos = next((fs[1] for fs in (field_span(lines, s, e, f) for f in ("category",)) if fs), None)
        if pos is None:
            pos = next((fs[0] for fs in (field_span(lines, s, e, f) for f in ("summary", "notes")) if fs), _block_tail(lines, s, e))
        lines[pos:pos] = [new_line]
    return "\n".join(lines)


def compose_context(cfg: Config, p: dict, today: str, nxt: str) -> str:
    rec = [m for m in p["msgs"] if m["id"] in p["record"]]
    latest = rec[-1] if rec else p["msgs"][-1]
    name, subj = counterpart(cfg, latest), (latest.get("subject") or "")[:40]
    ours, answer = owner_from(latest.get("from", ""), cfg.owner_tokens), answers_other_side(cfg, p["msgs"], latest)
    tpl = (cfg.ctx_sent if answer else cfg.ctx_new_out) if ours else (cfg.ctx_reply if answer else cfg.ctx_new_in)
    # {date} = その message の日 (= 出来事の日)。 記録した日は updated が持つ。 数日遅れて記録すると
    # 「記録した日に返事が来た」 と読める status_context になっていた (実測)
    date = stamp(cfg, latest.get("internalDate"))[:10]
    return tpl.format(date=today if date.startswith("0000") else date, name=name, subj=subj, next=nxt)


def apply_plan(cfg: Config, p: dict, ledger: Ledger, todo_id: str | None, args, today: str, out=print) -> list[Path]:
    written = []
    tid, msgs, rec_ids = p["tid"], p["msgs"], p["record"]
    if p["home"]:
        _, path, entry = p["home"]
        text = path.read_text(encoding="utf-8")  # 書く直前に読み直す (並列 session)
        n_before = len([x for x in (_yaml_safe_load(text) or []) if isinstance(x, dict)])
        new_text = update_entry_text(cfg, text, entry["id"], msgs, rec_ids, todo_id, add_thread=True, tid=tid)
        if args.summary and summary_is_empty(entry):
            new_text = fill_summary_text(new_text, entry["id"], args.summary)
        if getattr(args, "summary_append", None):
            new_text = append_summary_text(new_text, entry["id"], args.summary_append)
        if p.get("att_value"):
            new_text = set_attachments_text(new_text, entry["id"], p["att_value"])
        if p.get("forms_value"):
            new_text = set_forms_text(new_text, entry["id"], p["forms_value"])
        if new_text != text:
            want = set(rec_ids) | (harvest_entry(entry) & {m["id"] for m in msgs})
            write_verified(path, new_text, _verify_inbox(entry["id"], n_before, False, want, p.get("att_value"), p.get("forms_value")))
            written.append(path)
        else:
            out(f"  (entry {entry['id']} は変更なし)")
    elif p["create"]:
        c = p["create"]
        y, mo = int(c["id"][:4]), int(c["id"][5:7])
        text = c["path"].read_text(encoding="utf-8") if c["path"].exists() else cfg.month_header.format(year=y, month=mo) + "\n"
        n_before = len([x for x in (_yaml_safe_load(text) or []) if isinstance(x, dict)])
        entry_text = render_new_entry(cfg, c["id"], msgs, rec_ids, p["account"], [todo_id] if todo_id else [],
                                      args.summary or getattr(args, "summary_append", None) or "", tid,
                                      attachments=p.get("att_value") or "", forms=p.get("forms_value") or "")
        write_verified(c["path"], append_entry_text(text, entry_text),
                       _verify_inbox(c["id"], n_before, True, set(rec_ids), p.get("att_value"), p.get("forms_value")))
        written.append(c["path"])
    return written


def context_plan(plans: list[dict]) -> dict:
    """項目の現在地 (status_context) を作る thread = 今回記録する message の最新を持つ thread (記録が無ければ全体の最新)。
    thread ごとに書くと最後に処理した thread が勝ち、 新着の無い thread の古い送信が現在地になった (実測)。"""
    def last(p, only_rec):
        ms = [m for m in p["msgs"] if not only_rec or m["id"] in p["record"]]
        return int(ms[-1].get("internalDate") or 0) if ms else -1
    with_rec = [p for p in plans if p["record"]]
    return max(with_rec or plans, key=lambda p: last(p, bool(with_rec)))


def apply_todo(cfg: Config, p: dict, ledger: Ledger, todo_id: str, args, today: str) -> list[Path]:
    """結ぶ項目の現在地を 1 回だけ書く (p = context_plan で選んだ thread)。"""
    written = []
    tid = p["tid"]
    _, tpath, _ = ledger.todos[todo_id]
    ctx = compose_context(cfg, p, today, args.next)
    if tpath.name == TODO_LEGACY_NAME:   # 旧 list 形 (移行中に残っている TODO.yaml)
        text = tpath.read_text(encoding="utf-8")   # 書く直前に読み直す (並列 session)
        n_before = len([x for x in (_yaml_safe_load(text) or []) if isinstance(x, dict)])
        write_verified(tpath, update_todo_text(text, todo_id, ctx, today, args.status, tid),
                       _verify_todo(todo_id, n_before, ctx, today, args.status))
    else:   # todo/<id>.yaml (1 file 1 entry): list 形に戻して同じ編集を当て、 mapping に戻す (= 書式を保つ経路を 1 本に)
        text = todo_entry_text(tpath)
        new_text = dedent_entry(update_todo_text(indent_entry(text), todo_id, ctx, today, args.status, tid))
        write_verified(tpath, new_text, _verify_todo(todo_id, 1, ctx, today, args.status))
    written.append(tpath)
    return written


def context_sig(ctx: str) -> str:
    """項目の現在地の鍵 (純関数) = 前後の空白を除いた文の sha1 の先頭 8 桁。 dry-run が見せ、 --apply が照合する。"""
    return hashlib.sha1(str(ctx or "").strip().encode("utf-8")).hexdigest()[:8]


def replaces_refusal(cfg: Config, todo_id: str, old_ctx: str, given: str | None) -> str | None:
    """現在地を上書きする --apply を止める理由の 1 行 (止めないなら None。 純関数)。

    なぜ (実測): 別件の返事を同じ項目に記録した session が、 以前の自分の記憶から --next を書いて --apply を直接打ち、
    出力も ✓ / ✗ の行だけに絞った。 先に別の session が記録していた「相手の問い = こちらの番」 が現在地から
    消え、 項目は「相手の返事待ち」 に見え続けた。 dry-run は上書きされる現在地を見せていたが、 読まれなかった
    = 見せるだけでは足りない。 読んだ印 (鍵) を求め、 読んだ後に変わっていたら止める (楽観的な排他)。
    ✗ の行に今の現在地を全文入れる = ✓ / ✗ だけを拾う絞り込みでも、 消すところだった中身が読み手に届く。
    現在地が空の項目は止めない (失うものが無い)。 cfg.require_replaces が偽でも、 鍵を渡されたら照合する。"""
    old = str(old_ctx or "").strip()
    if not old or not (cfg.require_replaces or given):
        return None
    sig = context_sig(old)
    if not given:
        return (f"✗ 項目 {todo_id} の現在地を読まずに上書きしようとした (exit 1)。 今の現在地 = 「{old}」 → 残っている手順"
                f" (別の相手の返事待ち・こちらが返す問い・未決の点) を --next に入れ直して --replaces {sig} を付ける")
    if given.strip() != sig:
        return (f"✗ 項目 {todo_id} の現在地は鍵 {given.strip()} を読んだ後に変わった (exit 1。 別の記録が先に入った)。"
                f" 今の現在地 = 「{old}」 → これを読んで --next を作り直し、 --replaces {sig} を付ける")
    return None


APPROVAL_BEFORE_S = 24 * 3600   # 送った便の何時間前までの本人の答えをその便の承認とみなすか
APPROVAL_AFTER_S = 3600          # 送信の時刻と答えの記録の時刻のずれ (答えの記録は hook の後で付く)
_ID_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]+")


def _norm_words(s: str) -> str:
    import unicodedata
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))


def answered_outbound(path: Path | None) -> list[dict]:
    """問いの台帳 (board_asks.py の JSON lines) から、 本人が答えた外への送信の問い = [{label, keys, sessions, quote, ts}]。
    答え = binding が label / order / confirmed で defer でない記録。 読めなければ []。"""
    if not path or not Path(path).is_file():
        return []
    asks: dict[str, dict] = {}
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") == "ask" and r.get("ground") == "outbound":
                asks[r.get("label")] = r
            elif r.get("type") == "answer" and r.get("binding") in ("label", "order", "content", "confirmed") and not r.get("defer"):
                try:
                    ts = datetime.fromisoformat(str(r.get("created_at", "")).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    continue
                for lb in r.get("labels") or []:
                    a = asks.get(lb)
                    if a:
                        out.append({"label": lb, "keys": list(a.get("keys") or []), "quote": str(r.get("quote") or ""),
                                    "sessions": {a.get("session"), r.get("session")} - {None, ""}, "ts": ts})
    except OSError:
        return []
    return out


def approval_gaps(cfg: Config, todo_id: str, ledger: Ledger, plans: list[dict], session: str | None = None) -> list[str]:
    """今回記録する自分発の message (送った便) を承認した本人の答え (問いの台帳) が、 項目の決定欄に無ければその行。
    承認の候補 = 送信の APPROVAL_BEFORE_S 前から APPROVAL_AFTER_S 後までに答えた外への送信の問いのうち、 key がこの項目を
    名指すもの、 または key が他の項目を名指さず問うた session がこの記録の session と同じもの。 決定欄にその問いの印か
    本人の語がある = 入っている。 知らせるだけ (止めない)。 実測: 送った言い直しの便の承認が項目の現在地にだけ入り、 決定欄の
    先頭に古い決定が残って、 その間に項目を読んだ窓は古い決定を先頭に読んだ。"""
    answers = answered_outbound(cfg.asks_ledger)
    if not answers or todo_id not in ledger.todos:
        return []
    sent = [m for p in plans for m in p["msgs"] if m["id"] in p["record"] and owner_from(m.get("from", ""), cfg.owner_tokens)]
    if not sent:
        return []
    session = session or os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CODEX_THREAD_ID") or ""
    dec = str((ledger.todos[todo_id][2] or {}).get(cfg.decided_field) or "")
    ndec = _norm_words(dec)
    gaps, seen = [], set()
    for m in sent:
        t = int(m.get("internalDate") or 0) / 1000
        for a in answers:
            if a["label"] in seen or not (t - APPROVAL_BEFORE_S <= a["ts"] <= t + APPROVAL_AFTER_S):
                continue
            named = {tok for k in a["keys"] for tok in _ID_TOKEN_RE.findall(str(k)) if tok in ledger.todos}
            if not (todo_id in named or (not named and session and session in a["sessions"])):
                continue
            q = _norm_words(a["quote"])
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(a['label'])}(?![0-9])", dec) or (q and q in ndec):
                continue
            seen.add(a["label"])
            gaps.append(f"⚠️ 送った便 ({stamp(cfg, m.get('internalDate'))} → {counterpart(cfg, m)}) を承認した本人の答え"
                        f" 〔問 {a['label']}〕「{a['quote'][:80]}」 が、 項目 {todo_id} の決定欄 ({cfg.decided_field}) に無い ="
                        " 決定欄に書く (先頭の決定が古いままだと、 次に読む窓が古い決定を引く)")
    return gaps


def same_sender_report(cfg: Config, plans: list[dict], ledger: Ledger, gmail) -> list[str]:
    """記録する thread の相手から届いて、 まだ記録していない受信 (同じ account の受信箱 cfg.same_sender_days 日) の行。
    相手 = thread の中の相手発の message の From (相手発が無ければ自分の送信の宛先)。 照合の述語と検索 = lib/same_sender.py
    (組織は domain、 大学・公の機関・無料のメール・本人の所属は address の完全一致、 自動送信の address は鍵にしない)。
    記録済み = 台帳の known に messageId がある (thread の一致では落とさない)。 今記録する thread は並べない。
    知らせるだけ (止めない・書かない)。 なぜ (実測): 相手の 1 通を記録して返事を送った turn の時点で、 同じ差出人の未記録の
    一斉の依頼・催促が何通も残っていたのに、 道具は同じ相手を見張る開いた項目しか出さず、 隣の便は読まれなかった
    (docs/convention-design-principles.md#broadcast-obligation-blind-spot)。"""
    if cfg.same_sender_days <= 0 or not plans:
        return []
    by_acct: dict[str, dict] = {}
    for p in plans:
        b = by_acct.setdefault(p["account"], {"fields": [], "tids": set(), "mids": set()})
        others = [m for m in p["msgs"] if not owner_from(m.get("from", ""), cfg.owner_tokens)]
        b["fields"] += [m.get("from", "") for m in others] or [x for m in p["msgs"] for x in (m.get("to", ""), m.get("cc", ""))]
        b["tids"].add(p["tid"])
        b["mids"] |= {m["id"] for m in p["msgs"]}
    out: list[str] = []
    for acct, b in by_acct.items():
        found = same_sender.addresses(*b["fields"])
        own = [a for a in found if owner_from(a, cfg.owner_tokens)]
        addrs, doms, _ = same_sender.keys_for(found, cfg.same_sender_own_domains, own, drop_automated=True)
        if not addrs:
            continue
        try:
            svc = gmail.service(acct)
        except Exception:  # noqa: BLE001 — 知らせるだけの段
            svc = None
        items, err = same_sender.scan(svc, addrs, doms, ledger.known, cfg.same_sender_days, b["tids"], b["mids"])
        items = [x for x in items if not owner_from(x.get("from") or "", cfg.owner_tokens)]   # 本人の address は token で当てる
        out += same_sender.lines(items, cfg.same_sender_days, err=err,
                                 scope=f"相手 = {same_sender.keys_label(addrs, doms)[:80]}、 {acct}")
    return out


def run_record(cfg: Config, args, ledger: Ledger, gmail, today: str, out=print) -> int:
    if ledger.broken:
        for b in ledger.broken:
            out(f"⚠️ 読めない台帳: {b}")
        out("→ 台帳が壊れている間は書かない (exit 3)")
        return 3
    if args.status and cfg.status_enum is not None and args.status not in cfg.status_enum:
        out(f"--status は {sorted(cfg.status_enum)} のどれか (exit 1)")
        return 1
    if args.summary and len(args.summary.strip().splitlines()) > SUMMARY_MAX_LINES:
        out(f"⚠️ summary が {SUMMARY_MAX_LINES} 行を超えている = 事実は案件の正本か項目の notes へ、 entry は pointer に")
    if args.summary and getattr(args, "summary_append", None):
        out("--summary と --summary-append は片方だけ (exit 1)")
        return 1
    pairs, todo_from_target, notes = resolve_target(cfg, args.target, ledger, gmail, args.account)
    todo_id = args.todo or todo_from_target
    for n in notes:
        out(f"  ℹ️ {n}")
    if todo_id and todo_id not in ledger.todos:
        out(f"項目 {todo_id} がどの台帳にも無い (exit 1)")
        return 1
    if not pairs:
        out("thread が決まらない (exit 1)")
        return 1
    plans = []
    seen_roots: set[str] = set()
    for tid, acct in pairs:
        msgs = gmail.thread(acct, tid, full=True)
        if msgs is None:
            out(f"\n● thread {tid} ({acct}) — Gmail から引けなかった (auth / 404 / 一時失敗 / この python に client library が無い = stderr の ⚠️ 行)。 未記録扱いにはしない")
            continue
        if not msgs:
            out(f"\n● thread {tid} ({acct}) — message 0 通")
            continue
        if msgs[0]["id"] in seen_roots:
            continue  # 返信の messageId から引き直した先が既に見た thread (= 同じ thread を 2 度出さない)
        seen_roots.add(msgs[0]["id"])
        tid = getattr(gmail, "last_tid", None) or tid   # 返信の messageId から引き直した場合は本当の thread id
        p = plan_thread(cfg, tid, acct, msgs, ledger, todo_id, args)
        p["attachments"] = plan_attachments(p)
        peek_encryption(gmail, acct, p["attachments"])
        show_plan(cfg, p, out)
        show_attachments(cfg, p, out)
        p["forms"] = plan_forms(cfg, p)
        show_forms(p, out)
        if p["home"]:
            if not summary_is_empty(p["home"][2]):
                if args.summary:
                    out("  ℹ️ home の要約には中身がある = --summary は使わない (変えるのは空の要約と新規 entry だけ。"
                        " 後の便の中身を書くなら --summary-append \"<1 行>\")")
                elif getattr(args, "summary_append", None):
                    out(f"  (--apply で home の要約の末尾に足す = {' '.join(args.summary_append.split())})")
            elif args.summary:
                out("  (home の要約は空 = --apply で --summary の文を入れる)")
            else:
                out("  ℹ️ home の要約が空 = --summary \"<3 行まで>\" を付けると埋まる")
        elif p["create"] and not (args.summary or getattr(args, "summary_append", None)):
            out(f"  ⚠️ --summary が無い = 新規 entry の要約は「{SUMMARY_PLACEHOLDER}」 のまま残る")
        plans.append(p)
    if not plans:
        out("記録できる thread が無い (exit 3)")
        return 3
    if todo_id and not args.no_todo:
        # 現在地は上書き = 前の値に残っていた手順は --next に書き直さないと消える (実測: 返事を記録した --next が
        # その 1 件だけを書き、 前の現在地にあった別の手順が項目から消えた)。 上書きされる値を毎回見せる
        old_ctx = str((ledger.todos[todo_id][2] or {}).get("status_context") or "").strip()
        if old_ctx:
            out(f"\n項目 {todo_id} の今の現在地 (上書きされる。 残っている手順は --next に含める):\n  {old_ctx}")
            if cfg.require_replaces or getattr(args, "replaces", None):
                out(f"  上書きの鍵 = --replaces {context_sig(old_ctx)} (この現在地を読んだ印。 --apply に付ける)")
    if todo_id:
        # 決定欄を全文出す = 推す答えと送る便を組む窓は、 この出力を読んで組む (実測: 現在地だけが出ていた出力から、 前の決定と
        # 額を引かずに推す答えを組み、 食い違う便を外に出した)。 送った便の承認が決定欄に入っていなければ知らせる
        dec = str((ledger.todos[todo_id][2] or {}).get(cfg.decided_field) or "").strip()
        out(f"\n項目 {todo_id} の決定欄 ({cfg.decided_field}。 推す答え・送る便はこの決定と照らす):\n  "
            + (dec.replace("\n", "\n  ") if dec else "(無し)"))
        for g in approval_gaps(cfg, todo_id, ledger, plans):
            out(g)
        moved = None if args.no_todo else status_after_reply(cfg, ledger.todos[todo_id][2], plans, args.status)
        if moved:
            out(f"  📥 相手の返事を記録する = status を {cfg.reply_status[0]} → {moved} に移す"
                f" (まだ相手を待つなら --status {cfg.reply_status[0]} と書く)")
            left = str((ledger.todos[todo_id][2] or {}).get("awaiting") or "").strip()
            if left:
                out(f"     awaiting 欄「{left}」 が残る = 相手の番が終わったなら消す (yaml-set-top-keys.py … --drop awaiting)")
            args.status = moved
    ss_lines = same_sender_report(cfg, plans, ledger, gmail)
    if ss_lines:
        out("")
        for ln in ss_lines:
            out(ln)
    att_refusals: list[str] = []
    form_refusals: list[str] = []
    att_notes: list[str] = []
    for p in plans:
        val, refusal, notes = attachments_decision(cfg, args, p.get("attachments") or [],
                                                   attachment_fetcher(gmail, p["account"]))
        p["att_value"] = val
        att_notes += notes
        if refusal:
            att_refusals.append(refusal)
        elif val:
            out(f"  (--apply で entry の attachments: に書く = {val})")
        p["forms_value"], refusal, notes = forms_decision(cfg, args, p.get("forms") or [])
        att_notes += notes
        if refusal:
            form_refusals.append(refusal)
        elif p["forms_value"]:
            out(f"  (--apply で entry の forms: に書く = {p['forms_value']})")
    for n in dict.fromkeys(att_notes):
        out(f"  {n}")
    for r in dict.fromkeys(att_refusals):
        out(f"\n✗ 添付: {r}")
    for r in dict.fromkeys(form_refusals):
        out(f"\n✗ フォーム: {r}")
    if (att_refusals or form_refusals) and args.apply:
        return 1
    if todo_id and not args.no_todo and not args.next:
        out("\n結ぶ項目の現在地を書くには --next \"<次の一手 1 行>\" が要る (項目を触らないなら --no-todo)")
        if args.apply:
            return 1
    if not args.apply:
        out("\n(dry-run。 書くなら --apply)")
        return 0
    if todo_id and not args.no_todo:
        refusal = replaces_refusal(cfg, todo_id, old_ctx, getattr(args, "replaces", None))
        if refusal:
            out(refusal)
            return 1
    creates = [p for p in plans if p["home"] is None]
    if any(p["create"] is None for p in creates):
        out("新規 entry の id が決まらない thread がある = --slug / --id (exit 1)")
        return 1
    if len(creates) > 1:
        out("新規 entry が 2 つ以上になる = thread を 1 つずつ (threadId を渡す) (exit 1)")
        return 1
    written: list[Path] = []
    # 書く前の姿を全部とっておく = 途中の file で止まったら、 先に書いた file も戻す (前は止まった file だけ戻り、
    # 項目の現在地だけが書き換わって残った = 実測)
    touch = [p["home"][1] if p["home"] else p["create"]["path"] for p in plans]
    if todo_id and not args.no_todo:
        touch.append(ledger.todos[todo_id][1])
    snap = {t: (t.read_text(encoding="utf-8") if t.exists() else None) for t in dict.fromkeys(touch)}
    try:
        for p in plans:
            written += apply_plan(cfg, p, ledger, todo_id, args, today, out)
        if todo_id and not args.no_todo:
            written += apply_todo(cfg, context_plan(plans), ledger, todo_id, args, today)
    except WriteFailed as e:
        for t, old in snap.items():
            if old is None:
                t.unlink(missing_ok=True)
            else:
                t.write_text(old, encoding="utf-8")
        out(f"\n✗ {e} (exit 3。 この実行で書いた file は全部元に戻した)")
        return 3
    for w in dict.fromkeys(written):
        out(f"✓ 書いた: {w}")
    if written:
        # 書いた repo を session の「触った repo」 に載せる = turn の終わりの未 commit の催促 (session-commit-nudge.sh) に乗る。
        # Bash から呼ぶ道具の書き込みは Edit / Write と違って数えられず、 書いたまま別の仕事へ移った session が 1 日以上 commit
        # しなかった (実測 = 未 commit の記録が同期を止め、 別の機械が同じ記録を二重に書いた)
        try:
            import session_touch
            session_touch.register(list(dict.fromkeys(written)))
        except Exception:
            pass
        out("→ 書いた台帳は commit + push までが 1 単位 (書いたまま別の仕事に移ると、 同期が止まり、 別の機械が同じ記録を二重に書く)")
    return 0


# ============================================================
# --check / --schema / --migrate
# ============================================================
def run_check(ledger: Ledger, out=print, quiet: bool = False) -> int:
    """印と索引の整合。 quiet=True (dashboard 用) は問題がある時だけ出力する (= 0 件なら無音)。"""
    n_ok = n_bad = 0
    for name, p, e in ledger.inbox:
        if e.get("recorded_upto") is None and e.get("messages") is None:
            continue
        probs = check_entry(e)
        if probs:
            n_bad += 1
            out(f"🔴 {name}/{p.name}:{e.get('id')}: " + "; ".join(probs))
        else:
            n_ok += 1
    if n_bad or ledger.broken or not quiet:
        out(f"check: 印つき entry {n_ok + n_bad} 件、 問題 {n_bad} 件" + (" (台帳が読めない: " + "; ".join(ledger.broken) + ")" if ledger.broken else ""))
    return 1 if n_bad or ledger.broken else 0


SCHEMA_EXAMPLE = '''- id: "2026-01-15-example-payment-received"      # 命名 = 記録した最初の message の日付 + 相手 + 用件 (+ received / sent)
  subject: "Re: Registration and Payment"
  from: "Example Admin <admin@example.org>"        # 最初に記録した message の差出人
  to: "owner@example.org"
  account: acct-a
  received: "2026-01-15 21:25"
  threadId: "0000000000000001"
  messageId: "0000000000000002"                    # 最初に記録した message (互換)
  recorded_upto: "messageId:0000000000000003 (2026-01-22 16:56)"   # 読んだ位置の印。 道具だけが進める
  messages:                                        # 機械が書く索引 (1 通 1 行、 名前 = 相手: ← 相手発の差出人 / → 自分発の宛先)
    - "mid:0000000000000001 2026-01-03 10:00 → Example Admin"
    - "mid:0000000000000002 2026-01-15 21:25 ← Example Admin"
    - "mid:0000000000000003 2026-01-22 16:56 ← Example Admin"
  category: received                               # message の素性だけ (案件の状態は項目側)
  related_todo:
    - "2026-01-30-example-payment"                 # 裸 id
  summary: |                                       # 3 行まで。 事実の正本は書かない (pointer だけ)
    参加費の支払いと領収書のやりとり (領収書の中身 = 案件の正本が持つ)。
'''


def _without_marks(e: dict) -> dict:
    return {k: v for k, v in e.items() if k not in ("recorded_upto", "messages")}


def run_migrate(cfg: Config, name: str, ledger: Ledger, gmail, apply: bool, limit: int | None, only: str | None,
                out=print, remigrate: bool = False) -> int:
    if name not in cfg.ledgers:
        out(f"台帳は {cfg.ledgers} のどれか")
        return 1
    if ledger.broken:
        out("台帳が壊れている間は書かない: " + "; ".join(ledger.broken))
        return 3
    per_file: dict[Path, list[tuple[dict, list[dict], list[str]]]] = {}
    stats = {"done": 0, "skip_has": 0, "no_ids": 0, "no_match": 0, "fetch_fail": 0}
    n = 0
    for r, p, e in [(r, p, e) for r, p, e in ledger.inbox if r == name and (only is None or e.get("id") == only)]:
        if limit is not None and n >= limit:
            break
        marked = e.get("recorded_upto") is not None or e.get("messages") is not None
        if marked and not remigrate:
            stats["skip_has"] += 1
            continue
        base = _without_marks(e)
        ids = harvest_entry(base)
        msg_ids = harvest_message_ids(base)
        if not ids:
            stats["no_ids"] += 1
            continue
        n += 1
        acct = norm_account(e.get("account"), cfg.accounts)
        accounts = [acct] if acct else list(cfg.accounts)
        tids = thread_ids(e.get("threadId")) or sorted(harvest_thread_ids("\n".join(map(str, base.values()))))
        msgs = None
        for a in accounts:
            if gmail.service(a) is None:
                continue
            cand_tids = list(tids)
            if not cand_tids:
                for mid in sorted(ids):
                    t = gmail.thread_of_message(a, mid)
                    if t:
                        cand_tids.append(t)
                        break
            for t in cand_tids:
                msgs = gmail.thread(a, t, full=False)
                if msgs:
                    have_lines = {MSG_LINE_RE.match(x).group(1) for x in (e.get("messages") or []) if isinstance(x, str) and MSG_LINE_RE.match(x)}
                    known = {k for k in (msg_ids | have_lines) if HEX_RE.match(k)}
                    if known - {m["id"] for m in msgs}:
                        msgs = gmail.thread(a, t, full=False, refresh=True) or msgs
                    acct = a
                    break
            if msgs:
                break
        if not msgs:
            stats["fetch_fail"] += 1
            out(f"  ⚠️ {p.name}:{e.get('id')}: thread を引けなかった (account={acct or '?'} ids={len(ids)})")
            continue
        rec = [m["id"] for m in msgs if m["id"] in msg_ids]
        if not rec and not marked:
            stats["no_match"] += 1
            out(f"  · {p.name}:{e.get('id')}: message として記録した id が thread に無い (threadId だけ?) = 印なし")
            continue
        per_file.setdefault(p, []).append((e, msgs, rec))
        stats["done"] += 1
    out(f"\nmigrate {name}: 追記 {stats['done']} / 既に印あり {stats['skip_has']} / id 無し {stats['no_ids']} / "
        f"一致なし {stats['no_match']} / 引けず {stats['fetch_fail']}")
    if not apply:
        shown = 0
        for p, items in per_file.items():
            text = p.read_text(encoding="utf-8")
            new_text = text
            for e, msgs, rec in items:
                new_text = update_entry_text(cfg, new_text, e["id"], msgs, rec, None, add_thread=False, tid="", reset=True)
            if shown < 2:
                diff = list(difflib.unified_diff(text.split("\n"), new_text.split("\n"), lineterm="", n=1))
                out(f"\n--- 差分の例 {p.name} ({len(items)} entry, 先頭 40 行) ---")
                out("\n".join(diff[:40]))
                shown += 1
        out("\n(dry-run。 書くなら --apply)")
        return 0
    for p, items in per_file.items():
        text = p.read_text(encoding="utf-8")
        n_before = len([x for x in (_yaml_safe_load(text) or []) if isinstance(x, dict)])
        new_text = text
        for e, msgs, rec in items:
            new_text = update_entry_text(cfg, new_text, e["id"], msgs, rec, None, add_thread=False, tid="", reset=True)

        def verify(data, items=items, n_before=n_before):
            if data is None or len(data) != n_before:
                return "entry 数が変わった / 読めない"
            byid = {x.get("id"): x for x in data if isinstance(x, dict)}
            for e, msgs, rec in items:
                x = byid.get(e["id"])
                if x is None:
                    return f"{e['id']} が無い"
                pr = check_entry(x)
                if pr:
                    return f"{e['id']}: " + "; ".join(pr)
                base = _without_marks(e)
                if not (harvest_entry(base) <= harvest_entry(x) <= harvest_entry(e)):
                    return f"{e['id']}: harvest 集合が変わった (追記だけのはず)"
                hm_b, hm_x, hm_e = harvest_message_ids(base), harvest_message_ids(x), harvest_message_ids(e)
                if not (hm_b <= hm_x <= hm_e):
                    return f"{e['id']}: message 集合が変わった (message として記録した id しか索引に書かないはず)"
                root = msgs[0]["id"] if msgs else None
                if root and root in hm_x and root not in hm_b:
                    return f"{e['id']}: threadId 由来の root message が索引に載った"
                if thread_ids(x.get("threadId")) != thread_ids(e.get("threadId")):
                    return f"{e['id']}: threadId が変わった"
            return None
        try:
            write_verified(p, new_text, verify)
        except WriteFailed as ex:
            out(f"✗ {ex} (exit 3)")
            return 3
        out(f"✓ 書いた: {p} ({len(items)} entry)")
    return 0


# ============================================================
# --relabel (= 既存の索引の向きと相手を Gmail から引き直す。 id と日時は元の行のまま)
# ============================================================
def relabel_lines(cfg: Config, old: list[str], found: dict[str, dict]) -> tuple[list[str], list[str], list[str]]:
    """索引の行を引き直す → (新しい行, 外した下書きの id, Gmail に無かった id)。 読めない行と無い id の行はそのまま。"""
    new, drafts, missing = [], [], []
    for x in old:
        m = MSG_LINE_RE.match(x)
        msg = found.get(m.group(1)) if m else None
        if m and msg is None:
            missing.append(m.group(1))
        if msg is None:
            new.append(x)
        elif "DRAFT" in (msg.get("labels") or []):
            drafts.append(m.group(1))   # 下書きは送っていない = 索引から外す
        else:
            arrow = "→" if owner_from(msg.get("from", ""), cfg.owner_tokens) else "←"
            new.append(f"mid:{m.group(1)} {m.group(2)} {arrow} {counterpart(cfg, msg)}")
    return new, drafts, missing


def relabel_entry_text(text: str, entry_id: str, new_lines: list[str], new_upto: str | None) -> str:
    """entry の messages と recorded_upto だけを置き換える (索引が空になれば印と索引を外す)。"""
    lines = text.split("\n")
    s, e = find_block(lines, entry_id)
    edits = []
    msp, usp = field_span(lines, s, e, "messages"), field_span(lines, s, e, "recorded_upto")
    if msp:
        edits.append((msp[0], msp[1], (["  messages:"] + [f"    - {yaml_str(x)}" for x in new_lines]) if new_lines else []))
    if usp:
        edits.append((usp[0], usp[1], [f"  recorded_upto: {yaml_str(new_upto)}"] if new_upto and new_lines else []))
    for a, b, rep in sorted(edits, key=lambda x: x[0], reverse=True):
        lines[a:b] = rep
    return "\n".join(lines)


def _entry_messages(cfg: Config, gmail, e: dict, ids: list[str]) -> dict[str, dict]:
    """entry の id → message (下書き込み)。 entry の threadId から引き、 足りない id は messages.get で thread を探す。"""
    acct = norm_account(e.get("account"), cfg.accounts)
    found: dict[str, dict] = {}
    for a in ([acct] if acct else list(cfg.accounts)):
        if gmail.service(a) is None:
            continue
        seen: set[str] = set()
        todo = list(thread_ids(e.get("threadId")))
        for mid in [None] + ids:
            if mid is not None and mid in found:
                continue
            if mid is not None:
                t = gmail.thread_of_message(a, mid)
                todo = [t] if t else []
            for t in todo:
                if t in seen:
                    continue
                seen.add(t)
                for m in gmail.thread(a, t, full=False, include_drafts=True) or []:
                    found.setdefault(m["id"], m)
        if all(i in found for i in ids):
            break
    return found


def run_relabel(cfg: Config, name: str, ledger: Ledger, gmail, apply: bool, limit: int | None, only: str | None,
                out=print) -> int:
    """既存 entry の索引の向きと相手を今の規則で引き直す (冪等)。 下書きの行は外し、 印が指していれば最新の行へ戻す。"""
    if name not in cfg.ledgers:
        out(f"台帳は {cfg.ledgers} のどれか")
        return 1
    if ledger.broken:
        out("台帳が壊れている間は書かない: " + "; ".join(ledger.broken))
        return 3
    targets = [(p, e) for r, p, e in ledger.inbox if r == name and isinstance(e.get("messages"), list)
               and isinstance(e.get("id"), str) and (only is None or e.get("id") == only)][:limit]
    found_by: dict[str, dict[str, dict]] = {}
    for i, (p, e) in enumerate(targets):
        ids = [m.group(1) for m in (MSG_LINE_RE.match(str(x)) for x in e["messages"]) if m]
        found_by[e["id"]] = _entry_messages(cfg, gmail, e, ids)
        if i and i % 100 == 0:
            out(f"  … {i}/{len(targets)} entry を Gmail で引いた")
    stats = {"entries": len(targets), "changed": 0, "lines": 0, "drafts": 0, "missing": 0}
    shown = 0
    for p in dict.fromkeys(p for p, _ in targets):
        text = p.read_text(encoding="utf-8")   # 書く直前に読み直す (並列 session が足した行も今の text から)
        data = [x for x in (_yaml_safe_load(text) or []) if isinstance(x, dict)]
        want: dict[str, tuple[list[str], str | None, dict]] = {}
        new_text = text
        for e in data:
            eid = e.get("id")
            if eid not in found_by or not isinstance(e.get("messages"), list):
                continue
            old = [str(x) for x in e["messages"]]
            new, drafts, missing = relabel_lines(cfg, old, found_by[eid])
            stats["missing"] += len(missing)
            if new == old:
                continue
            upto = e.get("recorded_upto")
            um = UPTO_RE.match(str(upto)) if upto is not None else None
            if new and um and um.group(1) in drafts:   # 印が下書きを指していた = 残る最新の行へ
                last = max((MSG_LINE_RE.match(x) for x in new if MSG_LINE_RE.match(x)), key=lambda m: m.group(2))
                upto = f"messageId:{last.group(1)} ({last.group(2)})"
            by_old = {m.group(1): x for x in old for m in [MSG_LINE_RE.match(x)] if m}
            pairs = [(by_old[m.group(1)], x) for x in new for m in [MSG_LINE_RE.match(x)] if m and by_old.get(m.group(1)) != x]
            stats["changed"] += 1
            stats["drafts"] += len(drafts)
            stats["lines"] += len(pairs)
            for d in drafts:
                out(f"  ✂️ {p.name}:{eid}: 下書き mid:{d} を索引から外す (送っていない)")
            for a, b in pairs[: max(0, 12 - shown)]:
                out(f"    {a}\n  → {b}")
                shown += 1
            want[eid] = (new, upto if new else None, _without_marks(e))
            new_text = relabel_entry_text(new_text, eid, new, upto if new else None)
        if not want or not apply:
            continue

        def verify(parsed, want=want, n=len(data)):
            rows = [x for x in (parsed or []) if isinstance(x, dict)]
            if len(rows) != n:
                return f"entry 数が {n} → {len(rows)}"
            for x in rows:
                if x.get("id") in want:
                    lines, upto, rest = want[x["id"]]
                    if [str(y) for y in (x.get("messages") or [])] != lines or x.get("recorded_upto") != upto:
                        return f"{x['id']}: 索引か印が期待と違う"
                    if _without_marks(x) != rest:
                        return f"{x['id']}: 索引と印以外が変わった"
                    if lines and check_entry(x):
                        return f"{x['id']}: " + "; ".join(check_entry(x))
            return None
        try:
            write_verified(p, new_text, verify)
        except WriteFailed as ex:
            out(f"✗ {ex} (exit 3)")
            return 3
        out(f"✓ 書いた: {p} ({len(want)} entry)")
    out(f"relabel {name}: entry {stats['entries']} 件中 {stats['changed']} 件を引き直す (行 {stats['lines']}、 下書き {stats['drafts']}、"
        f" Gmail に無い id {stats['missing']} = そのまま)" + ("" if apply else " — dry-run。 書くなら --apply"))
    return 0


# ============================================================
# selftest (= 偽の Gmail + 2 台帳の fixture)
# ============================================================
class FakeGmail:
    def __init__(self, threads: dict[tuple[str, str], list[dict]], accounts=("acct-a", "acct-b"), blobs=None):
        self.threads, self.accounts = threads, set(accounts)
        self.blobs = blobs or {}   # (mid, attachmentId) → bytes (添付の中身)

    def attachment_bytes(self, account, mid, att_id):
        return self.blobs.get((mid, att_id))

    def service(self, account):
        return object() if account in self.accounts else None

    def thread(self, account, tid, full=True, refresh=False, include_drafts=False):
        m = self.threads.get((account, tid))   # lib と同じく下書きは既定で除く
        return [dict(x) for x in m if include_drafts or "DRAFT" not in (x.get("labels") or [])] if m is not None else None

    def thread_of_message(self, account, mid):
        for (a, t), msgs in self.threads.items():
            if a == account and any(m["id"] == mid for m in msgs):
                return t
        return None


def _selftest() -> int:
    import shutil
    fails = 0

    def check(cond, name):
        nonlocal fails
        print(("  PASS: " if cond else "  FAIL: ") + name)
        if not cond:
            fails += 1

    T = 1790035200000  # = 2026-09-22 00:00 UTC の epoch ms (1 時間おきに 5 通)
    OW, CP = "Owner Example <owner@example.org>", "Counter Part <cp@example.org>"

    def msg(mid, ts, frm, subj="Re: test", body="本文\n> 引用", to=None, cc="", bcc="", labels=()):
        # 宛先の既定 = 実際の向き (自分発 → 相手、 相手発 → 自分)。 自分発にも自分を入れると相手の判定が試せない
        return {"id": mid, "internalDate": str(ts), "from": frm, "to": to if to is not None else (CP if frm == OW else OW),
                "cc": cc, "bcc": bcc, "subject": subj, "date": "", "body": body, "labels": list(labels)}

    m1, m2, m3, m4, m5 = "aaaa000000000001", "aaaa000000000002", "aaaa000000000003", "aaaa000000000004", "aaaa000000000005"
    threads = {("acct-a", m1): [msg(m1, T, OW), msg(m2, T + 3600000, CP), msg(m3, T + 7200000, CP),
                                msg(m4, T + 10800000, CP, body="返事の本文です\n> 前の引用"), msg(m5, T + 14400000, OW)],
               ("acct-a", "bbbb000000000001"): [msg("bbbb000000000001", T, CP), msg("bbbb000000000002", T + 1000, CP)]}
    td = Path(tempfile.mkdtemp(prefix="record-reply-selftest-"))
    os.environ["SESSION_TOUCH_STATE_DIR"] = str(td / "session-touch")   # --apply の「触った repo」 を本物の state に書かない
    cfg = Config(root=td, ledgers=["ledger-a", "ledger-b"], accounts=("acct-a", "acct-b"), owner_tokens=("owner@",),
                 status_enum={"open", "waiting", "doing", "done"}, tz="UTC", cache_dir=td / "cache")
    try:
        (td / "ledger-a" / "inbox").mkdir(parents=True)
        (td / "ledger-b" / "inbox").mkdir(parents=True)
        (td / "ledger-a" / "inbox" / "2026-09.yaml").write_text(
            '# ledger\n\n- id: "2026-09-20-e1"\n  subject: "Re: test"\n  account: acct-a\n  threadId: "aaaa000000000001"\n'
            f'  messageId: "{m1}"\n  category: sent\n  related_todo:\n    - "2026-09-30-todo-a"\n  summary: |\n    sent.\n\n'
            '- id: "2026-09-21-e4"\n  subject: "x"\n  account: acct-a\n  category: fyi\n  notes: |\n    same thread (threadId:cccc000000000001).\n',
            encoding="utf-8")
        (td / "ledger-b" / "inbox" / "2026-09.yaml").write_text(
            '- id: "2026-09-21-e3"\n  subject: "Re: test"\n  account: acct-a\n  category: received\n'
            f'  email_ref: "messageId:{m2}"\n  log:\n    - "follow-up (mid:{m3})"\n  summary: |\n    recorded in ledger-b.\n',
            encoding="utf-8")
        (td / "ledger-a" / "TODO.yaml").write_text(
            '- id: "2026-09-30-todo-a"\n  task: |\n    wait for reply\n  source: email\n  email_ref: null\n  deadline: "2026-09-30"\n'
            '  status: waiting\n  priority: mid\n  created: "2026-09-20"\n  updated: "2026-09-20"\n  notes: |\n    history.\n',
            encoding="utf-8")
        (td / "ledger-b" / "TODO.yaml").write_text('- id: "2026-10-01-todo-b"\n  task: "b"\n  status: open\n  priority: mid\n  created: "2026-09-01"\n', encoding="utf-8")
        gm = FakeGmail(threads)
        out_lines: list[str] = []
        pr = out_lines.append
        ns = argparse.Namespace(target="2026-09-30-todo-a", todo=None, account=None, next="read and answer", status=None,
                                summary=None, slug=None, id=None, ledger_for_new=None, no_todo=False, apply=False)
        before = {p: p.read_text(encoding="utf-8") for p in td.rglob("*.yaml")}
        rc = run_record(cfg, ns, Ledger(cfg), gm, "2026-09-22", pr)
        text = "\n".join(out_lines)
        check(rc == 0 and "未記録 2" in text and f"★ 未記録  mid:{m4}" in text and f"★ 未記録  mid:{m5}" in text,
              "t1 legacy 4 書式から未記録 = 全 message − harvester の集合 (m4, m5)")
        check("home = ledger-a/2026-09.yaml:2026-09-20-e1" in text and "entry は 2 件" in text,
              "t2 片方の台帳にしか無い entry (ledger-b の e3) も thread の entry として見つける")
        check("返事の本文です" in text and "> 前の引用" not in text, "dry-run は未記録の本文を引用行抜きで出す")
        check(before == {p: p.read_text(encoding="utf-8") for p in td.rglob("*.yaml")}, "t4 dry-run は file を byte 単位で変えない")
        # 未記録が無くても、 他所済の message は home への反映対象。
        known_gm = FakeGmail({("acct-a", m1): threads[("acct-a", m1)][:3]})
        known_ns = argparse.Namespace(**vars(ns))
        known_ns.no_todo = True
        out_lines.clear()
        check(run_record(cfg, known_ns, Ledger(cfg), known_gm, "2026-09-22", pr) == 0
              and "未記録 0 / 他所で記録済み 2 / home へ反映 2" in "\n".join(out_lines)
              and "他所済も --apply" in "\n".join(out_lines),
              "他所済だけの dry-run も home への反映対象を表示する")
        other_before = (td / "ledger-b" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8")
        known_ns.apply = True
        out_lines.clear()
        check(run_record(cfg, known_ns, Ledger(cfg), known_gm, "2026-09-22", pr) == 0,
              "他所済だけでも apply が exit 0")
        known_home = next(e for e in _yaml_safe_load((td / "ledger-a" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8"))
                          if e["id"] == "2026-09-20-e1")
        check(harvest_entry(known_home) == {m1, m2, m3}
              and {MSG_LINE_RE.fullmatch(row).group(1) for row in known_home.get("messages", [])} == {m1, m2, m3}
              and known_home.get("recorded_upto") == f"messageId:{m3} (2026-09-22 02:00)"
              and (td / "ledger-b" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8") == other_before,
              "他所済を home の索引と印へ反映し、 他所の entry は変えない")
        known_ns.apply = False
        out_lines.clear()
        check(run_record(cfg, known_ns, Ledger(cfg), known_gm, "2026-09-22", pr) == 0
              and "未記録 0 / 他所で記録済み 0 / home へ反映 0" in "\n".join(out_lines)
              and "他所済も --apply" not in "\n".join(out_lines),
              "反映後の dry-run は home への反映 0、 他所済の案内を残さない")
        for path, original in before.items():
            path.write_text(original, encoding="utf-8")  # 元の new + known の apply 検査を保つ
        ns.apply = True
        out_lines.clear()
        check(run_record(cfg, ns, Ledger(cfg), gm, "2026-09-22", pr) == 0, "apply が exit 0")
        eo = _yaml_safe_load((td / "ledger-a" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8"))
        e1 = next(x for x in eo if x["id"] == "2026-09-20-e1")
        check(set(harvest_entry(e1)) >= {m1, m2, m3, m4, m5}, "t3 書いた entry の全 id が harvest_entry で拾われる (round-trip)")
        check(e1.get("recorded_upto") == f"messageId:{m5} (2026-09-22 04:00)", "recorded_upto = 最新の message (tz の刻印)")
        check(e1.get("messages", [None])[0] == f"mid:{m1} 2026-09-22 00:00 → Counter Part" and len(e1.get("messages", [])) == 5,
              "messages = legacy field の id も含めて thread の全 5 通、 日付順、 自分発は → + 宛先")
        check(not check_entry(e1) and "notes" not in e1 and e1.get("category") == "sent" and len(eo) == 2,
              "t7 notes を作らず category を触らない、 entry 数は不変")
        todo = _yaml_safe_load((td / "ledger-a" / "TODO.yaml").read_text(encoding="utf-8"))[0]
        check(todo.get("status_context") == "2026-09-22 replied to Counter Part (Re: test) → next: read and answer",
              "t5 status_context を上書き (最新は相手の後の自分発 = ctx_sent template、 名前は宛先)")
        check(str(todo.get("updated")) == "2026-09-22" and todo.get("email_ref") == "threadId:aaaa000000000001",
              "t5 updated と email_ref (無かったので threadId 1 行)")
        raw_todo = (td / "ledger-a" / "TODO.yaml").read_text(encoding="utf-8")
        ctx_line = next(l for l in raw_todo.splitlines() if l.startswith("  status_context:"))
        check(json.loads(ctx_line.split(":", 1)[1].strip()) == todo["status_context"], "t9 status_context は 1 行の JSON 文字列")
        late = compose_context(cfg, {"msgs": threads[("acct-a", m1)], "record": {m4}}, "2026-09-25", "wait")
        check(late.startswith("2026-09-22 reply from Counter Part"), "t9b 遅れて記録しても status_context の日付は message の日 (記録した日でない)")
        out_lines.clear()
        check(run_record(cfg, ns, Ledger(cfg), gm, "2026-09-22", pr) == 0 and "未記録 0" in "\n".join(out_lines), "2 回目は未記録 0 (冪等)")
        pa = {"msgs": threads[("acct-a", m1)], "record": {m4}}
        pb = {"msgs": [msg("bbbb00000000000x", T + 20000000, OW)], "record": set()}
        pc = {"msgs": [msg("cccc00000000000x", T + 30000000, CP)], "record": {"cccc00000000000x"}}
        check(context_plan([pa, pb]) is pa and context_plan([pa, pb, pc]) is pc and context_plan([pb]) is pb,
              "t16 現在地は今回記録する message の最新を持つ thread から (最後に処理した thread・新着の無い thread でない)")
        m6 = "aaaa000000000006"
        threads[("acct-a", m1)].append(msg(m6, T + 18000000, CP))
        snap = {q: q.read_text(encoding="utf-8") for q in td.rglob("*.yaml")}
        real_apply_todo = globals()["apply_todo"]

        def _fail(*a, **k):
            raise WriteFailed("test: 項目の書き込みで止まる")
        globals()["apply_todo"] = _fail
        try:
            out_lines.clear()
            rc17 = run_record(cfg, ns, Ledger(cfg), gm, "2026-09-22", pr)
        finally:
            globals()["apply_todo"] = real_apply_todo
            threads[("acct-a", m1)].pop()
        check(rc17 == 3 and snap == {q: q.read_text(encoding="utf-8") for q in td.rglob("*.yaml")},
              "t17 途中で止まったら、 先に書いた inbox も含めてこの実行の書き込みを全部戻す")
        p = td / "ledger-a" / "inbox" / "2026-09.yaml"
        good, stale = f"messageId:{m5} (2026-09-22 04:00)", f"messageId:{m4} (2026-09-22 03:00)"
        p.write_text(p.read_text(encoding="utf-8").replace(good, stale), encoding="utf-8")
        out_lines.clear()
        check(run_check(Ledger(cfg), pr) == 1 and "印の進め忘れ" in "\n".join(out_lines), "t6 --check が印 ≠ 最新を赤にする")
        p.write_text(p.read_text(encoding="utf-8").replace(stale, good), encoding="utf-8")
        out_lines.clear()
        check(run_check(Ledger(cfg), pr) == 0, "t6 戻せば --check は緑")
        out_lines.clear()
        check(run_record(cfg, argparse.Namespace(**{**vars(ns), "status": "closed", "apply": False}), Ledger(cfg), gm, "2026-09-22", pr) == 1,
              "t7 enum 外の --status を拒む (exit 1)")
        out_lines.clear()
        run_record(cfg, argparse.Namespace(**{**vars(ns), "summary": "1\n2\n3\n4", "apply": False}), Ledger(cfg), gm, "2026-09-22", pr)
        check("summary が 3 行を超えている" in "\n".join(out_lines), "t7 summary 4 行目で warn")
        out_lines.clear()
        ns4 = argparse.Namespace(target="bbbb000000000001", todo="2026-10-01-todo-b", account="acct-a", next="propose dates", status="doing",
                                 summary="scheduling (facts live elsewhere).", slug=None, id=None, ledger_for_new=None, no_todo=False, apply=True)
        check(run_record(cfg, ns4, Ledger(cfg), gm, "2026-09-22", pr) == 1 and "--slug" in "\n".join(out_lines), "新規 entry は --slug / --id 無しで apply しない")
        ns4.slug = "cp-dates-received"
        out_lines.clear()
        rc = run_record(cfg, argparse.Namespace(**{**vars(ns4), "apply": False}), Ledger(cfg), gm, "2026-09-22", pr)
        check("cp-dates-received → cp-dates" in "\n".join(out_lines), "--slug の末尾の -received は道具が外して知らせる (id が -received-received にならない)")
        ns4.slug = "cp-dates"
        out_lines.clear()
        rc = run_record(cfg, ns4, Ledger(cfg), gm, "2026-09-22", pr)
        ts = _yaml_safe_load((td / "ledger-b" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8"))
        new = next((x for x in ts if str(x.get("id", "")).endswith("-cp-dates-received")), None)
        check(rc == 0 and new is not None and new["threadId"] == "bbbb000000000001" and new["related_todo"] == ["2026-10-01-todo-b"]
              and len(new["messages"]) == 2 and not check_entry(new) and new["category"] == "received",
              "新規 entry を項目の台帳 (ledger-b) の月 file に作る (threadId / related_todo / messages / category)")
        tb = _yaml_safe_load((td / "ledger-b" / "TODO.yaml").read_text(encoding="utf-8"))[0]
        check(tb.get("status") == "doing" and tb.get("email_ref") == "threadId:bbbb000000000001", "--status と email_ref を項目に書く")
        check(new is not None and set(harvest_entry(new)) >= {"bbbb000000000001", "bbbb000000000002"}, "t3 新規 entry も round-trip")
        # todo/<id>.yaml (1 entry 1 file) の台帳: 項目の file だけを書き、 mapping と注釈を保つ
        (td / "ledger-c" / "inbox").mkdir(parents=True)
        (td / "ledger-c" / "todo").mkdir()
        todo_c = td / "ledger-c" / "todo" / "2026-10-02-todo-c.yaml"
        todo_c.write_text('# section note\nid: "2026-10-02-todo-c"\ntask: |\n  split ledger\nstatus: open\ncreated: "2026-09-01"\n'
                          'notes: |\n  keep me\n', encoding="utf-8")
        (td / "ledger-c" / "todo" / "README.md").write_text("# not an entry\n", encoding="utf-8")
        cfg_c = Config(**{**vars(cfg), "ledgers": ["ledger-a", "ledger-b", "ledger-c"]})
        threads[("acct-a", "dddd000000000001")] = [msg("dddd000000000001", T, CP), msg("dddd000000000002", T + 2000, OW)]
        gm = FakeGmail(threads)
        led = Ledger(cfg_c)
        check(not led.broken and led.todos["2026-10-02-todo-c"][1] == todo_c and led.todos["2026-09-30-todo-a"][1].name == "TODO.yaml",
              "t13 台帳は todo/<id>.yaml と旧 TODO.yaml の両方から項目を読む (README は entry でない)")
        ns5 = argparse.Namespace(target="dddd000000000001", todo="2026-10-02-todo-c", account="acct-a", next="reply", status="doing",
                                 summary="c thread.", slug="c-thread", id=None, ledger_for_new=None, no_todo=False, apply=True)
        out_lines.clear()
        rc = run_record(cfg_c, ns5, led, gm, "2026-09-22", pr)
        tc_raw = todo_c.read_text(encoding="utf-8")
        tc = _yaml_safe_load(tc_raw)
        check(rc == 0 and isinstance(tc, dict) and tc["id"] == "2026-10-02-todo-c" and tc["status"] == "doing"
              and tc["email_ref"] == "threadId:dddd000000000001" and str(tc["updated"]) == "2026-09-22"
              and tc["status_context"].startswith("2026-09-22 replied to Counter Part") and tc["notes"] == "keep me\n"
              and tc_raw.startswith("# section note\nid: ") and not tc_raw.startswith("- "),
              "t13 todo/<id>.yaml の項目は mapping のまま (注釈・block scalar を保って status / updated / email_ref / status_context を書く)")
        cin = _yaml_safe_load((td / "ledger-c" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8"))
        check(len(cin) == 1 and cin[0]["related_todo"] == ["2026-10-02-todo-c"] and not (td / "ledger-c" / "TODO.yaml").exists(),
              "t13 新規 entry は項目の台帳 (ledger-c) に、 旧 TODO.yaml は作らない")
        # t14 自分発の新規 thread (宛先は素の address): 索引の → と現在地の名前は宛先、 動詞は「返信」 でなく「送信」
        e_mid = "eeee000000000001"
        threads[("acct-a", e_mid)] = [msg(e_mid, T, OW, subj="new request", to="cp@example.org")]
        gm = FakeGmail(threads)
        todo_e = td / "ledger-c" / "todo" / "2026-10-03-todo-e.yaml"
        todo_e.write_text('id: "2026-10-03-todo-e"\ntask: |\n  ask cp\nstatus: open\ncreated: "2026-09-22"\n', encoding="utf-8")
        ns6 = argparse.Namespace(target=e_mid, todo="2026-10-03-todo-e", account="acct-a", next="wait", status=None,
                                 summary="new request.", slug="new-request", id=None, ledger_for_new=None, no_todo=False, apply=True)
        out_lines.clear()
        rc = run_record(cfg_c, ns6, Ledger(cfg_c), gm, "2026-09-22", pr)
        ne = next((x for x in _yaml_safe_load((td / "ledger-c" / "inbox" / "2026-09.yaml").read_text(encoding="utf-8"))
                   if str(x.get("id", "")).endswith("-new-request-sent")), None)
        te = _yaml_safe_load(todo_e.read_text(encoding="utf-8"))
        check(rc == 0 and ne is not None and ne.get("messages") == [f"mid:{e_mid} 2026-09-22 00:00 → cp@example.org"],
              "t14 新規送信の索引 = → + 宛先 (差出人 = 自分ではない)")
        check(te.get("status_context") == "2026-09-22 sent to cp@example.org (new request) → next: wait",
              "t14 新規送信の現在地 = ctx_new_out (返信 template でない) + 宛先")

        def ctx_of(thread):
            return compose_context(cfg, {"msgs": thread, "record": [thread[-1]["id"]]}, "2026-09-22", "n")
        f1, f2, f3 = "ffff000000000001", "ffff000000000002", "ffff000000000003"
        check(ctx_of([msg(f1, T, OW, subj="s"), msg(f2, T + 1, OW, subj="s")]) == "2026-09-22 sent to Counter Part (s) → next: n",
              "t14 自分の追送 (相手の先行 message が無い) も ctx_new_out")
        check(ctx_of([msg(f1, T, CP, subj="s")]) == "2026-09-22 mail from Counter Part (s) → next: n",
              "t14 相手発の新規 thread は ctx_new_in (「返事」 でない)")
        check(ctx_of([msg(f1, T, OW, subj="s"), msg(f2, T + 1, CP, subj="s")]) == "2026-09-22 reply from Counter Part (s) → next: n",
              "t14 自分の後の相手発は ctx_reply")
        fw = msg(f2, T + 1, OW, subj="Fwd: s", to="Third Person <tp@example.org>")
        check(ctx_of([msg(f1, T, CP, subj="s"), fw]) == "2026-09-22 sent to Third Person (Fwd: s) → next: n"
              and ctx_of([msg(f1, T, OW, subj="s"), msg(f2, T + 1, CP, subj="[ml:12] Fw: s")]).startswith("2026-09-22 mail from")
              and ctx_of([msg(f1, T, OW, subj="s"), msg(f2, T + 1, CP, subj="Re: Fwd: s")]).startswith("2026-09-22 reply from"),
              "t14 thread に入った転送 (件名の先頭が Fwd / Fw、 ML の [tag] の後も) は返事でない。 Re: Fwd: は返事")
        three = f"{OW}, {CP}, Third Person <tp@example.org>"
        check(counterpart(cfg, msg(f3, T, OW, to=three)) == "Counter Part +1"
              and counterpart(cfg, msg(f3, T, OW, to="owner@example.org", bcc=CP)) == "Counter Part"
              and counterpart(cfg, msg(f3, T, OW, to=OW)) == "Owner Example"
              and counterpart(cfg, msg(f3, T, CP)) == "Counter Part",
              "t14 相手 = 自分を除いた最初の宛先 (+N) / To が自分だけなら Bcc / 自分宛てだけは自分 / 相手発は差出人")
        # t15 --relabel: 旧形式 (→ の相手 = 自分) + 下書きを記録した行 + 印が下書き + Gmail に無い id
        g0, g1, g2, g3 = "abcd000000000000", "abcd000000000001", "abcd000000000002", "abcd000000000003"
        threads[("acct-a", g1)] = [msg(g1, T, CP, subj="q"), msg(g2, T + 3600000, OW, subj="Re: q"),
                                   msg(g3, T + 7200000, OW, subj="Re: q", labels=["DRAFT"])]
        gm = FakeGmail(threads)
        (td / "ledger-d" / "inbox").mkdir(parents=True)
        pd = td / "ledger-d" / "inbox" / "2026-09.yaml"
        pd.write_text(
            f'# d\n\n- id: "2026-09-22-q-received"\n  subject: "q"\n  account: acct-a\n  threadId: "{g1}"\n'
            f'  recorded_upto: "messageId:{g3} (2026-09-22 02:00)"\n  messages:\n'
            f'    - "mid:{g0} 2026-09-21 23:00 ← Someone Else"\n    - "mid:{g1} 2026-09-22 00:00 ← Counter Part"\n'
            f'    - "mid:{g2} 2026-09-22 01:00 → Owner Example"\n    - "mid:{g3} 2026-09-22 02:00 → Owner Example"\n'
            f'  category: received\n  related_todo:\n    - "2026-10-09-q"\n  summary: |\n    q.\n\n'
            f'- id: "2026-09-22-other"\n  subject: "o"\n  account: acct-a\n  category: fyi\n  summary: |\n    untouched.\n',
            encoding="utf-8")
        cfg_d = Config(**{**vars(cfg), "ledgers": ["ledger-d"]})
        before_d = pd.read_text(encoding="utf-8")
        out_lines.clear()
        check(run_relabel(cfg_d, "ledger-d", Ledger(cfg_d), gm, False, None, None, pr) == 0
              and pd.read_text(encoding="utf-8") == before_d and "下書き mid:" + g3 in "\n".join(out_lines),
              "t15 --relabel の dry-run は file を変えず、 下書きの行を外す予定を出す")
        out_lines.clear()
        rc = run_relabel(cfg_d, "ledger-d", Ledger(cfg_d), gm, True, None, None, pr)
        rd = _yaml_safe_load(pd.read_text(encoding="utf-8"))
        q = rd[0]
        check(rc == 0 and q["messages"] == [f"mid:{g0} 2026-09-21 23:00 ← Someone Else", f"mid:{g1} 2026-09-22 00:00 ← Counter Part",
                                             f"mid:{g2} 2026-09-22 01:00 → Counter Part"]
              and q["recorded_upto"] == f"messageId:{g2} (2026-09-22 01:00)" and not check_entry(q),
              "t15 → の相手を宛先に引き直し、 下書きの行を外して印を残る最新へ、 Gmail に無い id の行は残す")
        check(q["summary"] == "q.\n" and q["related_todo"] == ["2026-10-09-q"] and rd[1] == {
              "id": "2026-09-22-other", "subject": "o", "account": "acct-a", "category": "fyi", "summary": "untouched.\n"}
              and pd.read_text(encoding="utf-8").startswith("# d\n\n- id: "),
              "t15 索引と印以外は変えない (他の field・他の entry・先頭の注釈)")
        after_d = pd.read_text(encoding="utf-8")
        out_lines.clear()
        check(run_relabel(cfg_d, "ledger-d", Ledger(cfg_d), gm, True, None, None, pr) == 0
              and pd.read_text(encoding="utf-8") == after_d and "0 件を引き直す" in "\n".join(out_lines),
              "t15 --relabel は冪等")
        out_lines.clear()
        ns7 = argparse.Namespace(target=g1, todo=None, account="acct-a", next=None, status=None, summary=None, slug=None,
                                 id=None, ledger_for_new=None, no_todo=True, apply=False)
        run_record(cfg_d, ns7, Ledger(cfg_d), gm, "2026-09-22", pr)
        check(g3 not in "\n".join(out_lines) and "未記録 0" in "\n".join(out_lines),
              "t15 通常の記録は下書きを message として数えない (記録しない・返事の判定に入れない)")
        pth = td / "ledger-a" / "inbox" / "2026-09.yaml"
        orig = pth.read_text(encoding="utf-8")
        try:
            write_verified(pth, orig + "\n- id: [broken\n", lambda d: None)
            check(False, "t8 壊れた YAML で例外")
        except WriteFailed:
            check(pth.read_text(encoding="utf-8") == orig, "t8 再 parse 失敗で元の text に戻す (exit 3 相当)")
        (td / "ledger-a" / "inbox" / "2026-08.yaml").write_text(
            f'- id: "2026-08-01-legacy"\n  subject: "old"\n  account: acct-a\n  email_ref: "messageId:{m2}"\n  category: received\n  summary: |\n    old record.\n',
            encoding="utf-8")
        out_lines.clear()
        rc = run_migrate(cfg, "ledger-a", Ledger(cfg), gm, apply=True, limit=None, only="2026-08-01-legacy", out=pr)
        old = _yaml_safe_load((td / "ledger-a" / "inbox" / "2026-08.yaml").read_text(encoding="utf-8"))[0]
        check(rc == 0 and old.get("messages") == [f"mid:{m2} 2026-09-22 01:00 ← Counter Part"] and "threadId" not in old
              and old.get("recorded_upto") == f"messageId:{m2} (2026-09-22 01:00)" and harvest_entry(old) == {m2},
              "t10 移行は entry 自身の message id だけを索引に書き、 threadId を足さない (harvest 集合は不変)")
        embedded = td / "ledger-a" / "inbox" / "2026-06.yaml"
        embedded.write_text(
            f'- id: "2026-06-01-embedded-thread"\n  account: acct-a\n'
            f'  email_ref: "threadId:{m1} / messageId:{m2}"\n', encoding="utf-8")
        out_lines.clear()
        rc = run_migrate(cfg, "ledger-a", Ledger(cfg), gm, apply=True, limit=None,
                         only="2026-06-01-embedded-thread", out=pr)
        linked = _yaml_safe_load(embedded.read_text(encoding="utf-8"))[0]
        check(rc == 0 and linked.get("messages") == [f"mid:{m2} 2026-09-22 01:00 ← Counter Part"],
              "t10 threadId が email_ref にだけ在る entry も文字列 id で thread を引く")
        out_lines.clear()
        rc = run_migrate(cfg, "ledger-a", Ledger(cfg), gm, apply=True, limit=None, only="2026-08-01-legacy", out=pr)
        check(rc == 0 and "既に印あり 1" in "\n".join(out_lines), "移行は冪等 (印のある entry を飛ばす)")
        (td / "ledger-a" / "inbox" / "2026-07.yaml").write_text(
            f'- id: "2026-07-01-thread-only-root"\n  subject: "r"\n  account: acct-a\n  threadId: "{m1}"\n'
            f'  email_ref: "messageId:{m3}"\n  category: received\n  summary: |\n    root not read.\n', encoding="utf-8")
        out_lines.clear()
        rc = run_migrate(cfg, "ledger-a", Ledger(cfg), gm, apply=True, limit=None, only="2026-07-01-thread-only-root", out=pr)
        pth7 = td / "ledger-a" / "inbox" / "2026-07.yaml"
        tr = _yaml_safe_load(pth7.read_text(encoding="utf-8"))[0]
        check(rc == 0 and tr.get("messages") == [f"mid:{m3} 2026-09-22 02:00 ← Counter Part"] and harvest_message_ids(tr) == {m3},
              "t11 移行は threadId 由来の root を索引に載せない (message 集合が不変)")
        pth7.write_text(pth7.read_text(encoding="utf-8").replace(
            f'  messages:\n    - "mid:{m3} 2026-09-22 02:00 ← Counter Part"',
            f'  messages:\n    - "mid:{m1} 2026-09-22 00:00 → Counter Part"\n    - "mid:{m3} 2026-09-22 02:00 ← Counter Part"\n'
            f'    - "mid:{m4} 2026-09-22 03:00 ← Counter Part"').replace(
            f"messageId:{m3} (2026-09-22 02:00)", f"messageId:{m4} (2026-09-22 03:00)"), encoding="utf-8")
        out_lines.clear()
        rc = run_migrate(cfg, "ledger-a", Ledger(cfg), gm, apply=True, limit=None, only="2026-07-01-thread-only-root", out=pr, remigrate=True)
        tr = _yaml_safe_load(pth7.read_text(encoding="utf-8"))[0]
        check(rc == 0 and tr.get("messages") == [f"mid:{m3} 2026-09-22 02:00 ← Counter Part", f"mid:{m4} 2026-09-22 03:00 ← Counter Part"]
              and tr.get("recorded_upto") == f"messageId:{m4} (2026-09-22 03:00)",
              "t12 --remigrate は root の行だけ外し、 通常の記録で足した行 (m4) は残す")
        out_lines.clear()
        rc = run_migrate(cfg, "ledger-a", Ledger(cfg), gm, apply=True, limit=None, only="2026-07-01-thread-only-root", out=pr, remigrate=True)
        check(rc == 0 and _yaml_safe_load(pth7.read_text(encoding="utf-8"))[0] == tr, "t12 --remigrate は冪等")
        # t18 1 つの entry に 2 thread の行: 別 thread の行が今回の thread より前 / 後の日付でも、 索引は全行の日付順、
        # 印 = 全行の最新、 既存の行を落とさない (前は今回の thread の行を末尾に足し、 印も今回の thread の最新にしていた = 実測)
        x1, y1, y2 = "acac000000000001", "adad000000000001", "adad000000000002"
        z1, z2, w1 = "aeae000000000001", "aeae000000000002", "afaf000000000001"
        threads[("acct-a", x1)] = [msg(x1, T + 10800000, CP, subj="Fwd: x")]
        threads[("acct-a", y1)] = [msg(y1, T + 3600000, OW, subj="y"), msg(y2, T + 14400000, CP, subj="Re: y")]
        threads[("acct-a", z1)] = [msg(z1, T, CP, subj="z"), msg(z2, T + 18000000, OW, subj="Re: z")]
        threads[("acct-a", w1)] = [msg(w1, T + 7200000, CP, subj="w")]
        gm = FakeGmail(threads)
        (td / "ledger-e" / "inbox").mkdir(parents=True)
        (td / "ledger-e" / "todo").mkdir()
        pe = td / "ledger-e" / "inbox" / "2026-09.yaml"
        pe.write_text(
            f'# e\n\n- id: "2026-09-22-fwd-received"\n  subject: "Fwd: x"\n  account: acct-a\n  threadId: "{x1}"\n'
            f'  messageId: "{x1}"\n  recorded_upto: "messageId:{x1} (2026-09-22 03:00)"\n  messages:\n'
            f'    - "mid:{x1} 2026-09-22 03:00 ← Counter Part"\n  category: received\n  related_todo:\n'
            f'    - "2026-10-10-todo-e2"\n  summary: |\n    the earlier send (mid:{y1}) is another thread.\n\n'
            f'- id: "2026-09-22-z-received"\n  subject: "z"\n  account: acct-a\n  threadId: "{z1}"\n'
            f'  recorded_upto: "messageId:{z2} (2026-09-22 05:00)"\n  messages:\n'
            f'    - "mid:{z1} 2026-09-22 00:00 ← Counter Part"\n    - "mid:{z2} 2026-09-22 05:00 → Counter Part"\n'
            f'  category: received\n  summary: |\n    z.\n  log:\n    - "confirmation in another thread (mid:{w1})"\n',
            encoding="utf-8")
        (td / "ledger-e" / "todo" / "2026-10-10-todo-e2.yaml").write_text(
            f'id: "2026-10-10-todo-e2"\ntask: |\n  e2\nemail_ref: "threadId:{y1}"\nstatus: open\ncreated: "2026-09-22"\n',
            encoding="utf-8")
        cfg_e = Config(**{**vars(cfg), "ledgers": ["ledger-e"]})
        ns8 = argparse.Namespace(target="2026-10-10-todo-e2", todo=None, account=None, next=None, status=None, summary=None,
                                 slug=None, id=None, ledger_for_new=None, no_todo=True, apply=True)
        out_lines.clear()
        rc = run_record(cfg_e, ns8, Ledger(cfg_e), gm, "2026-09-22", pr)
        fe = next((x for x in (_yaml_safe_load(pe.read_text(encoding="utf-8")) or []) if x.get("id") == "2026-09-22-fwd-received"), {})
        check(rc == 0 and fe.get("messages") == [f"mid:{y1} 2026-09-22 01:00 → Counter Part", f"mid:{x1} 2026-09-22 03:00 ← Counter Part",
                                                  f"mid:{y2} 2026-09-22 04:00 ← Counter Part"]
              and fe.get("recorded_upto") == f"messageId:{y2} (2026-09-22 04:00)" and not check_entry(fe),
              "t18 1 entry に 2 thread (項目から 2 thread が同じ entry へ): 既存の行 + 今回の行を日付順、 印 = 全行の最新")
        out_lines.clear()
        ns9 = argparse.Namespace(**{**vars(ns8), "target": w1})
        rc = run_record(cfg_e, ns9, Ledger(cfg_e), gm, "2026-09-22", pr)
        ze = next((x for x in (_yaml_safe_load(pe.read_text(encoding="utf-8")) or []) if x.get("id") == "2026-09-22-z-received"), {})
        check(rc == 0 and ze.get("messages") == [f"mid:{z1} 2026-09-22 00:00 ← Counter Part", f"mid:{w1} 2026-09-22 02:00 ← Counter Part",
                                                  f"mid:{z2} 2026-09-22 05:00 → Counter Part"]
              and ze.get("recorded_upto") == f"messageId:{z2} (2026-09-22 05:00)" and not check_entry(ze),
              "t18 別 thread の既存の行が今回の thread より後の日付: 既存の行を落とさず間に挟み、 印は既存の最新のまま")
        out_lines.clear()
        check(run_check(Ledger(cfg_e), pr, quiet=True) == 0, "t18 書いた後の --check は緑")

        # t19 引き継ぎ: 閉じた子の現在地が名指す親を target にすると、 子の thread も辿る (closed_statuses を渡したときだけ)
        (td / "lh" / "todo").mkdir(parents=True)
        (td / "lh" / "todo" / "2030-01-01-parent.yaml").write_text(
            'id: "2030-01-01-parent"\ntask: "p"\nstatus: open\nemail_ref: "threadId:dddd000000000001"\n', encoding="utf-8")
        (td / "lh" / "todo" / "2030-02-01-child.yaml").write_text(
            'id: "2030-02-01-child"\ntask: "c"\nstatus: done\nemail_ref: "threadId:dddd000000000002"\n'
            'status_context: "済。 続きは 2030-01-01-parent へ"\n', encoding="utf-8")
        cfg_h = Config(root=td, ledgers=["lh"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC",
                       cache_dir=td / "cache", closed_statuses=("done",))
        p_on, _t, _n = resolve_target(cfg_h, "2030-01-01-parent", Ledger(cfg_h), gm, None)
        cfg_h0 = Config(root=td, ledgers=["lh"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC", cache_dir=td / "cache")
        p_off, _t, _n = resolve_target(cfg_h0, "2030-01-01-parent", Ledger(cfg_h0), gm, None)
        check([t for t, _a in p_on] == ["dddd000000000001", "dddd000000000002"] and [t for t, _a in p_off] == ["dddd000000000001"],
              "t19 引き継ぎ: closed_statuses を渡すと閉じた子の thread も親の thread (渡さなければ従来どおり)")

        # t20 現在地の鍵 (require_replaces): 読まずに上書きする --apply を止め、 ✗ の行に今の現在地を全文入れる
        (td / "lr" / "inbox").mkdir(parents=True)
        (td / "lr" / "todo").mkdir()
        old_r = "2026-09-21 reply from B (q) → next: answer B's question / still waiting for A"
        todo_r = td / "lr" / "todo" / "2030-03-01-r.yaml"
        todo_r.write_text('id: "2030-03-01-r"\ntask: "r"\nstatus: open\nemail_ref: "threadId:bbbb000000000001"\n'
                          f'status_context: {json.dumps(old_r, ensure_ascii=False)}\n', encoding="utf-8")
        cfg_r = Config(root=td, ledgers=["lr"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC",
                       cache_dir=td / "cache", require_replaces=True)
        ns_r = argparse.Namespace(target="2030-03-01-r", todo=None, account=None, next="wait for A", status=None, summary=None,
                                  slug="r-thread", id=None, ledger_for_new=None, no_todo=False, apply=False, replaces=None)
        sig_r = context_sig(old_r)
        out_lines.clear()
        rc = run_record(cfg_r, ns_r, Ledger(cfg_r), gm, "2026-09-22", pr)
        check(rc == 0 and f"上書きの鍵 = --replaces {sig_r}" in "\n".join(out_lines), "t20 dry-run は上書きの鍵を見せる")
        snap_r = {q: q.read_text(encoding="utf-8") for q in (td / "lr").rglob("*.yaml")}
        for given, label in ((None, "鍵なし"), ("deadbeef", "古い鍵")):
            out_lines.clear()
            rc = run_record(cfg_r, argparse.Namespace(**{**vars(ns_r), "apply": True, "replaces": given}), Ledger(cfg_r), gm, "2026-09-22", pr)
            refusal = [ln for ln in out_lines if ln.startswith("✗")]
            check(rc == 1 and refusal and old_r in refusal[0] and f"--replaces {sig_r}" in refusal[0]
                  and snap_r == {q: q.read_text(encoding="utf-8") for q in (td / "lr").rglob("*.yaml")},
                  f"t20 {label}の --apply は止まり、 ✗ の 1 行に今の現在地と鍵、 file は不変")
        out_lines.clear()
        rc = run_record(cfg_r, argparse.Namespace(**{**vars(ns_r), "apply": True, "replaces": sig_r}), Ledger(cfg_r), gm, "2026-09-22", pr)
        tr = _yaml_safe_load(todo_r.read_text(encoding="utf-8"))
        check(rc == 0 and str(tr.get("status_context", "")).endswith("→ next: wait for A"), "t20 正しい鍵なら書く")
        check(replaces_refusal(Config(root=td, ledgers=["lr"]), "x", old_r, None) is None
              and replaces_refusal(cfg_r, "x", "", None) is None,
              "t20 require_replaces が偽 (既定) なら止めない / 現在地が空の項目は止めない")

        # t21 空の要約: 既存の entry の印だけの要約は --summary で埋まり、 中身のある要約・inline の要約は変えない
        blk = ('- id: "e"\n  subject: "s"\n  category: received\n  summary: |\n    ' + SUMMARY_PLACEHOLDER
               + '\n\n- id: "f"\n  subject: "t"\n  summary: |\n    ' + SUMMARY_PLACEHOLDER + '\n')
        got = fill_summary_text(blk, "e", "line one.\nline two.")
        ents = {x["id"]: x for x in _yaml_safe_load(got)}
        check(ents["e"]["summary"] == "line one.\nline two.\n" and ents["f"]["summary"] == SUMMARY_PLACEHOLDER + "\n"
              and ents["e"]["category"] == "received",
              "t21 印だけの要約は埋まる (同じ file の他の entry と他の field は不変)")
        written_by_hand = '- id: "e"\n  summary: |\n    written by a person.\n'
        inline = '- id: "e"\n  summary: "inline text."\n'
        check(fill_summary_text(written_by_hand, "e", "x.") == written_by_hand and fill_summary_text(inline, "e", "x.") == inline,
              "t21 中身のある要約 (block / inline) は変えない")
        no_field = '- id: "e"\n  subject: "s"\n  notes: |\n    n.\n'
        got2 = _yaml_safe_load(fill_summary_text(no_field, "e", "added."))[0]
        check(got2["summary"] == "added.\n" and got2["notes"] == "n.\n" and summary_is_empty({}) and not summary_is_empty({"summary": "x"}),
              "t21 要約の field が無い entry には notes の前に足す / 空の判定")
        pe = td / "lr" / "inbox" / "2026-09.yaml"
        pe.write_text('- id: "2026-09-22-r-thread"\n  subject: "Re: test"\n  account: acct-a\n'
                      '  threadId: "bbbb000000000001"\n  messageId: "bbbb000000000001"\n  category: received\n'
                      '  summary: |\n    ' + SUMMARY_PLACEHOLDER + '\n', encoding="utf-8")
        ns_s = argparse.Namespace(**{**vars(ns_r), "target": "bbbb000000000001", "account": "acct-a", "no_todo": True,
                                     "next": None, "summary": "filled by the tool.", "apply": False})
        out_lines.clear()
        rc = run_record(cfg_r, ns_s, Ledger(cfg_r), gm, "2026-09-22", pr)
        check(rc == 0 and any("home の要約は空" in ln for ln in out_lines) and SUMMARY_PLACEHOLDER in pe.read_text(encoding="utf-8"),
              "t21 dry-run は空の要約を埋めると知らせ、 file は変えない")
        out_lines.clear()
        rc = run_record(cfg_r, argparse.Namespace(**{**vars(ns_s), "apply": True}), Ledger(cfg_r), gm, "2026-09-22", pr)
        e21 = next(x for x in _yaml_safe_load(pe.read_text(encoding="utf-8")) if x.get("id") == "2026-09-22-r-thread")
        check(rc == 0 and e21["summary"] == "filled by the tool.\n", "t21 --apply で home の空の要約が埋まる")
        out_lines.clear()
        rc = run_record(cfg_r, argparse.Namespace(**{**vars(ns_s), "summary": "second try.", "apply": True}), Ledger(cfg_r), gm, "2026-09-22", pr)
        e21 = next(x for x in _yaml_safe_load(pe.read_text(encoding="utf-8")) if x.get("id") == "2026-09-22-r-thread")
        check(e21["summary"] == "filled by the tool.\n" and any("中身がある" in ln for ln in out_lines),
              "t21 中身が入った後の --summary は使わない (知らせる)")

        # t22 決定欄の表示と、 送った便の承認が決定欄に無いときの知らせ (2026-11-16)
        (td / "lq" / "inbox").mkdir(parents=True)
        (td / "lq" / "todo").mkdir()
        todo_q = td / "lq" / "todo" / "2030-04-01-q.yaml"
        todo_q.write_text('id: "2030-04-01-q"\ntask: "q"\nstatus: open\nemail_ref: "threadId:aaaa000000000001"\n'
                          'decided: |\n  2026-09-20 本人「会場の机で」\n', encoding="utf-8")
        asks = td / "asks.jsonl"
        asks.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in (
            {"type": "ask", "label": "Q7", "ground": "outbound", "keys": ["todo:lq:2030-04-01-q"], "session": "s-a"},
            {"type": "ask", "label": "Q8", "ground": "outbound", "keys": ["session:s-b"], "session": "s-b"},
            {"type": "ask", "label": "Q9", "ground": "outbound", "keys": ["todo:lq:2030-09-09-other"], "session": "s-b"},
            {"type": "ask", "label": "Q10", "ground": "choice", "keys": ["todo:lq:2030-04-01-q"], "session": "s-a"},
            {"type": "answer", "labels": ["Q7", "Q8", "Q9", "Q10"], "quote": "その文で送って", "binding": "label",
             "session": "s-b", "created_at": "2026-09-22T03:00:00Z"})) + "\n", encoding="utf-8")
        (td / "lq" / "todo" / "2030-09-09-other.yaml").write_text('id: "2030-09-09-other"\ntask: "o"\nstatus: open\n', encoding="utf-8")
        cfg_q = Config(root=td, ledgers=["lq"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC",
                       cache_dir=td / "cache", asks_ledger=asks)
        ns_q = argparse.Namespace(target="2030-04-01-q", todo=None, account=None, next=None, status=None, summary=None,
                                  slug="q-thread", id=None, ledger_for_new=None, no_todo=True, apply=False, replaces=None)
        out_lines.clear()
        os.environ["CLAUDE_CODE_SESSION_ID"], saved_sid = "s-zz", os.environ.get("CLAUDE_CODE_SESSION_ID")
        try:
            rc = run_record(cfg_q, ns_q, Ledger(cfg_q), gm, "2026-09-22", pr)
            text = "\n".join(out_lines)
            check(rc == 0 and "項目 2030-04-01-q の決定欄 (decided" in text and "本人「会場の机で」" in text,
                  "t22 dry-run に結ぶ項目の決定欄を全文出す")
            gaps = [ln for ln in out_lines if "を承認した本人の答え" in ln]
            check(len(gaps) == 1 and "〔問 Q7〕" in gaps[0] and "その文で送って" in gaps[0],
                  "t22 送った便を承認した答え (key がこの項目を名指す外への送信の問い) が決定欄に無ければ 1 行で知らせる"
                  " (他の項目を名指す問い・送信でない問い・別の session の問いは数えない)")
            gaps_b = approval_gaps(cfg_q, "2030-04-01-q", Ledger(cfg_q), [plan_thread(cfg_q, m1, "acct-a", threads[("acct-a", m1)],
                                                                                        Ledger(cfg_q), "2030-04-01-q", ns_q)], session="s-b")
            check(sorted(re.findall(r"〔問 (Q\d+)〕", " ".join(gaps_b))) == ["Q7", "Q8"],
                  "t22 key が項目を名指さない問いは、 問うた session が記録の session と同じときだけ承認の候補にする")
            todo_q.write_text(todo_q.read_text(encoding="utf-8").replace("decided: |\n", "decided: |\n  2026-09-22 本人「その文で送って」 (Q7)\n"),
                              encoding="utf-8")
            out_lines.clear()
            run_record(cfg_q, ns_q, Ledger(cfg_q), gm, "2026-09-22", pr)
            check(not [ln for ln in out_lines if "を承認した本人の答え" in ln], "t22 決定欄に印か本人の語があれば知らせない")
            check(approval_gaps(Config(root=td, ledgers=["lq"], owner_tokens=("owner@",)), "2030-04-01-q", Ledger(cfg_q), []) == [],
                  "t22 問いの台帳を渡さなければ照らさない")
        finally:
            if saved_sid is None:
                os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            else:
                os.environ["CLAUDE_CODE_SESSION_ID"] = saved_sid

        # t23 添付 (2026-11-21): 添付つきの message の --apply は、 保存した dir か保存しない理由が無いと止まる
        import io as _io
        import zipfile as _zf
        _b = _io.BytesIO()
        with _zf.ZipFile(_b, "w") as _z:
            _z.writestr("a.txt", "x")
        enc = bytearray(_b.getvalue())
        enc[6] |= 0x1
        enc[enc.find(b"PK\x01\x02") + 8] |= 0x1
        t_tid, t_mid2 = "eeee000000000001", "eeee000000000002"
        att_msg = msg(t_tid, T, CP, subj="案内")
        att_msg["attachments"] = [{"filename": "案内.zip", "mimeType": "application/zip", "size": 2048, "attachmentId": "z1"},
                                  {"filename": "別紙.pdf", "mimeType": "application/pdf", "size": 900, "attachmentId": "p1"}]
        threads_t = dict(threads)
        threads_t[("acct-a", t_tid)] = [att_msg, msg(t_mid2, T + 1000, CP, subj="パスワード")]
        gm_t = FakeGmail(threads_t, blobs={(t_tid, "z1"): bytes(enc)})
        (td / "lt" / "inbox").mkdir(parents=True)
        (td / "lt" / "todo").mkdir()
        (td / "lt" / "todo" / "2030-05-01-t.yaml").write_text(
            f'id: "2030-05-01-t"\ntask: "t"\nstatus: open\nemail_ref: "threadId:{t_tid}"\n', encoding="utf-8")
        cfg_t = Config(root=td, ledgers=["lt"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC",
                       cache_dir=td / "cache", attachment_save_hint="save {account} {mid}")
        ns_t = argparse.Namespace(target="2030-05-01-t", todo=None, account=None, next="read the attachment", status=None,
                                  summary="s", slug="t-thread", id=None, ledger_for_new=None, no_todo=False, apply=False,
                                  replaces=None, attachments_saved=None, attachments_skip=None)
        snap_t = {q: q.read_text(encoding="utf-8") for q in (td / "lt").rglob("*.yaml")}
        out_lines.clear()
        rc = run_record(cfg_t, ns_t, Ledger(cfg_t), gm_t, "2026-09-22", pr)
        text = "\n".join(out_lines)
        check(rc == 0 and "📎 添付 2 件" in text and "案内.zip" in text and "暗号化 zip" in text and "save acct-a " + t_tid in text
              and "✗ 添付:" in text and "--attachments-saved" in text,
              "t23 dry-run は添付の一覧 (名前・大きさ・暗号化 zip か) と保存の command と、 --apply が止まる理由を出す")
        rc = run_record(cfg_t, argparse.Namespace(**{**vars(ns_t), "apply": True}), Ledger(cfg_t), gm_t, "2026-09-22", pr)
        check(rc == 1 and snap_t == {q: q.read_text(encoding="utf-8") for q in (td / "lt").rglob("*.yaml")},
              "t23 --attachments-saved も --attachments-skip も無い --apply は止まり、 台帳は不変")
        rc = run_record(cfg_t, argparse.Namespace(**{**vars(ns_t), "apply": True, "attachments_skip": "  "}), Ledger(cfg_t), gm_t,
                        "2026-09-22", pr)
        check(rc == 1, "t23 理由の空の --attachments-skip は止まる")
        sd = td / "lt" / "docs" / "att"
        sd.mkdir(parents=True)
        (sd / "案内.zip").write_bytes(bytes(enc))
        out_lines.clear()
        rc = run_record(cfg_t, argparse.Namespace(**{**vars(ns_t), "apply": True, "attachments_saved": str(sd)}), Ledger(cfg_t), gm_t,
                        "2026-09-22", pr)
        check(rc == 1 and any("無い添付: 別紙.pdf" in ln for ln in out_lines),
              "t23 --attachments-saved の dir に無い添付があれば止まり、 その名前を出す")
        # 名前を付け替えて保存した添付 (2026-12-10): 名前で見つからない添付は Gmail から読んだ中身の sha256 で照らす
        gm_t.blobs[(t_tid, "p1")] = b"%PDF-1.7 renamed"
        sr = td / "lt" / "docs" / "att-renamed"
        sr.mkdir(parents=True)
        (sr / "案内_改名.zip").write_bytes(bytes(enc))
        (sr / "請求書_改名.pdf").write_bytes(b"%PDF-1.7 renamed")
        out_lines.clear()
        rc = run_record(cfg_t, argparse.Namespace(**{**vars(ns_t), "attachments_saved": str(sr)}), Ledger(cfg_t), gm_t,
                        "2026-09-22", pr)
        text = "\n".join(out_lines)
        check(rc == 0 and "(--apply で entry の attachments: に書く = 保存済み: 案内.zip, 別紙.pdf → lt/docs/att-renamed/ "
              "(案内.zip は 案内_改名.zip の名で、 別紙.pdf は 請求書_改名.pdf の名で) (暗号化 zip・未展開 = パスワードの便を待つ))" in text
              and "名前の違う添付を中身 (sha256) で見つけた: 別紙.pdf = 保存先の 請求書_改名.pdf" in text and "✗ 添付:" not in text,
              "t23 名前を付け替えて保存した添付は中身の sha256 で受け付け、 保存先の名前を書く (付け替えた暗号化 zip は中身と数えない)")
        (sr / "請求書_改名.pdf").write_bytes(b"%PDF-1.7 RENAMED")   # 大きさは同じ・中身が違う
        out_lines.clear()
        rc = run_record(cfg_t, argparse.Namespace(**{**vars(ns_t), "apply": True, "attachments_saved": str(sr)}), Ledger(cfg_t),
                        gm_t, "2026-09-22", pr)
        check(rc == 1 and any("無い添付: 別紙.pdf (名前で見つからず、 中身 (sha256) で一致する file も無い" in ln for ln in out_lines)
              and snap_t == {q: q.read_text(encoding="utf-8") for q in (td / "lt").rglob("*.yaml")},
              "t23 名前も中身も違う file しか無ければ止まり、 台帳は不変")
        check(attachments_decision(cfg_t, argparse.Namespace(attachments_saved=str(sr), attachments_skip=None),
                                   [{"filename": "別紙.pdf", "mid": t_tid, "attachmentId": "p1"}])[1] is not None
              and "sha256 では照らしていない" in attachments_decision(
                  cfg_t, argparse.Namespace(attachments_saved=str(sr), attachments_skip=None),
                  [{"filename": "別紙.pdf", "mid": t_tid, "attachmentId": "p1"}])[1]
              and attachment_fetcher(object(), "acct-a") is None,
              "t23 中身を読む手が無ければ名前だけで照らし、 そう言う (前の挙動)")
        del gm_t.blobs[(t_tid, "p1")]
        (sd / "別紙.pdf").write_bytes(b"%PDF")
        out_lines.clear()
        rc = run_record(cfg_t, argparse.Namespace(**{**vars(ns_t), "apply": True, "attachments_saved": str(sd)}), Ledger(cfg_t), gm_t,
                        "2026-09-22", pr)
        e23 = next(x for f in (td / "lt" / "inbox").glob("*.yaml") for x in (_yaml_safe_load(f.read_text(encoding="utf-8")) or [])
                   if x.get("id") == "2026-09-22-t-thread-received")
        check(rc == 0 and e23.get("attachments") == "保存済み: 案内.zip, 別紙.pdf → lt/docs/att/ (暗号化 zip・未展開 = パスワードの便を待つ)"
              and attachment_record.state_of(e23["attachments"]) == "locked",
              "t23 全部の添付が保存先にあれば書く。 暗号化 zip の中身が隣に無ければ「未展開」")
        pe23 = next((td / "lt" / "inbox").glob("*.yaml"))
        txt23 = pe23.read_text(encoding="utf-8")
        up = set_attachments_text(txt23, "2026-09-22-t-thread-received", "保存済み: 案内.zip, 別紙.pdf → lt/docs/att/")
        e_up = next(x for x in _yaml_safe_load(up) if x.get("id") == "2026-09-22-t-thread-received")
        check(e_up["attachments"] == "保存済み: 案内.zip, 別紙.pdf → lt/docs/att/" and set_attachments_text(up, "2026-09-22-t-thread-received",
              "保存済み: 案内.zip, 別紙.pdf → lt/docs/att/") == up,
              "t23 「未展開」 は開いた後の値で置き換わる・同じ値は二度書かない")
        hand = '- id: "x1"\n  subject: "s"\n  attachments: "a.xlsx (= 参考)"\n  summary: |\n    s\n'
        e_hand = _yaml_safe_load(set_attachments_text(hand, "x1", "保存済み: b.pdf → d/"))[0]
        e_none = _yaml_safe_load(set_attachments_text(hand.replace('"a.xlsx (= 参考)"', "なし"), "x1", "保存済み: b.pdf → d/"))[0]
        check(e_hand["attachments"] == "a.xlsx (= 参考) / 保存済み: b.pdf → d/" and e_none["attachments"] == "保存済み: b.pdf → d/",
              "t23 人が書いた値の後ろには足し、 「なし」 は置き換える")
        # 一時の worktree に保存した添付も、 本体の clone の path で書く (worktree は commit の後に消える)
        gsh = lambda d, *a: subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True)  # noqa: E731
        main_r, wt_r, far_r = td / "ledger-repo", td.parent / f"{td.name}-wt" / "any-name", td.parent / f"{td.name}-far" / "ledger-repo"
        try:
            (main_r / "docs" / "a").mkdir(parents=True)
            (main_r / "docs" / "a" / "f.pdf").write_bytes(b"x")
            gsh(main_r, "init", "-q")
            for k, v in (("user.email", "t@example.org"), ("user.name", "t")):
                gsh(main_r, "config", k, v)
            gsh(main_r, "add", "-A")
            gsh(main_r, "commit", "-q", "-m", "base")
            wt_r.parent.mkdir()
            gsh(main_r, "worktree", "add", "-q", "--detach", str(wt_r))
            far_r.parent.mkdir()
            subprocess.run(["git", "clone", "-q", str(main_r), str(far_r)], capture_output=True)
            shown = [_display_dir(cfg_t, r / "docs" / "a") for r in (main_r, wt_r, far_r)]
            check((wt_r / "docs" / "a").is_dir() and (far_r / "docs" / "a").is_dir() and shown == ["ledger-repo/docs/a/"] * 3,
                  f"t23 保存先の path: 本体・一時の worktree (名前が違っても)・root の外の clone のどれも repo からの相対で書く ({shown})")
            check(_display_dir(cfg_t, far_r.parent) == str(far_r.parent.resolve()) + "/",
                  "t23 保存先の path: repo の外の dir は絶対 path")
        finally:
            shutil.rmtree(wt_r.parent, ignore_errors=True)
            shutil.rmtree(far_r.parent, ignore_errors=True)
        # 無人の書き手 (添付を開かない決まり) = 「未保存」 と書いて記録する。 「保存しない」 ではない (網が出し続ける)
        fresh23 = txt23.replace("  attachments: " + yaml_str(e23["attachments"]) + "\n", "")
        ns_p = {**vars(ns_t), "attachments_pending": "無人の当番は開いていない"}
        val_p, ref_p, notes_p = attachments_decision(cfg_t, argparse.Namespace(**ns_p), att_msg["attachments"])
        check(ref_p is None and notes_p == [] and val_p == "未保存 (無人の当番は開いていない): 案内.zip, 別紙.pdf"
              and attachment_record.state_of(val_p) == "pending"
              and attachments_decision(cfg_t, argparse.Namespace(**ns_p), []) == (None, None, [])
              and attachments_decision(cfg_t, argparse.Namespace(**{**ns_p, "attachments_pending": " "}), att_msg["attachments"])[1]
              and attachments_decision(cfg_t, argparse.Namespace(**{**ns_p, "attachments_skip": "x"}), att_msg["attachments"])[1],
              "t23 --attachments-pending: 「未保存」 と書いて通す。 添付が無ければ何も書かない、 理由が空・ほかの口と一緒なら止まる")
        p_new = _yaml_safe_load(set_attachments_text(fresh23, "2026-09-22-t-thread-received", val_p))[-1]["attachments"]
        p_lock = _yaml_safe_load(set_attachments_text(txt23, "2026-09-22-t-thread-received", "未保存 (x): c.pdf"))[-1]["attachments"]
        p_then = _yaml_safe_load(set_attachments_text(set_attachments_text(fresh23, "2026-09-22-t-thread-received", val_p),
                                                      "2026-09-22-t-thread-received", "保存済み: c.pdf → d/"))[-1]["attachments"]
        check(p_new == val_p and p_lock == e23["attachments"] + " / 未保存 (x): c.pdf" and p_then == val_p + " / 保存済み: c.pdf → d/"
              and attachment_record.state_of(p_then) == "pending",
              "t23 未保存の印は別の message の値で消えない (後ろに足す)・未展開の印を未保存で上書きしない")
        check(not attachments_decision(cfg_t, argparse.Namespace(attachments_saved=None, attachments_skip=None), [])[1]
              and attachments_decision(cfg_t, argparse.Namespace(attachments_saved=str(sd), attachments_skip="x"),
                                       [{"filename": "a"}])[1] is not None
              and attachments_decision(cfg_t, argparse.Namespace(attachments_saved=None, attachments_skip="署名の画像"),
                                       [{"filename": "logo.png"}])[0] == "保存しない (署名の画像): logo.png",
              "t23 添付が無ければ止めない・saved と skip の両方は止める・skip の値")

        # t23f フォームのリンク (2026-12-24): 相手の便の本文に在るフォームは、 読んだ (様式の在り処) か読まない理由が無いと止める
        f_tid, f_url = "eeee00000000f001", "https://forms.gle/syntheticA1"
        f_msg = dict(msg(f_tid, T, CP, subj="回答のお願い"), forms=[f_url])
        f_own = dict(msg("eeee00000000f002", T + 1000, "Owner <owner@x>", subj="Re: 回答のお願い"), forms=["https://forms.gle/mine"])
        gm_f = FakeGmail({("acct-a", f_tid): [f_msg, f_own]})
        (td / "lf" / "inbox").mkdir(parents=True)
        cfg_f = Config(root=td, ledgers=["lf"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC", cache_dir=td / "cache", forms_gate=True)
        ns_f = {**vars(ns_t), "target": f_tid, "no_todo": True, "next": None, "slug": "f-thread"}

        def run_f(cfg=cfg_f, **kw):
            out_lines.clear()
            r = run_record(cfg, argparse.Namespace(**{**ns_f, **kw}), Ledger(cfg), gm_f, "2026-09-22", pr)
            fs = sorted((td / "lf" / "inbox").glob("*.yaml"))
            return r, "\n".join(out_lines), ((_yaml_safe_load(fs[0].read_text(encoding="utf-8")) or [{}])[-1] if fs else {})
        r1, x1, _ = run_f()
        r2, x2, e2 = run_f(apply=True)
        check(r1 == 0 and "📝 フォームのリンク 1 本" in x1 and "google-form-outline.py " + f_url in x1 and "✗ フォーム:" in x1 and "mine" not in x1
              and r2 == 1 and not e2, "t23f dry-run は URL と読む command を出し、 --apply は止まる。 自分が送った便のフォームは数えない")
        r3, _, e3 = run_f(apply=True, forms_read="様式は無い")
        r4, x4, e4 = run_f(apply=True)
        check(r3 == 0 and e3.get("forms") == f"読んだ: {f_url} → 様式は無い" and r4 == 0 and "📝" not in x4 and e4 == e3,
              "t23f --forms-read = entry の forms: に書く・記録済みの便ではもう求めない")
        g_new = [f_url, "https://forms.gle/syntheticB2"]
        p_f = {"record": ["m"], "msgs": [{"id": "m", "from": CP, "forms": g_new}], "home": ("lf", None, e3)}
        base_f = {"forms_read": None, "forms_skip": None, "forms_pending": None}
        fd = lambda cfg=cfg_f, urls=(f_url,), **kw: forms_decision(cfg, argparse.Namespace(**{**base_f, **kw}), list(urls))
        check(plan_forms(cfg_f, p_f) == g_new[1:], "t23f 同じ entry で読んだ URL は、 次の便でもう求めない")
        check(fd()[1] and not fd(Config(root=td, ledgers=["lf"]))[1] and fd(forms_skip=" ")[1] and fd(forms_read="a", forms_skip="b")[1]
              and fd(forms_pending="当番", forms_skip="b")[1] and not fd(urls=())[1] and fd(urls=(), forms_pending="当番") == (None, None, []),
              "t23f 口を渡さない・空・両方は止める。 gate を渡さない台帳とフォームの無い便は止めない")
        v_p = fd(forms_pending="無人の当番は開いていない")[0]
        ftxt = next((td / "lf" / "inbox").glob("*.yaml")).read_text(encoding="utf-8")
        both = _yaml_safe_load(set_forms_text(ftxt, e3["id"], "未読 (x): https://forms.gle/syntheticB2"))[-1]
        check(form_links.state_of(v_p) == "pending" and both["forms"].startswith("読んだ: ") and form_links.state_of(both["forms"]) == "pending"
              and {k: v for k, v in both.items() if k != "forms"} == {k: v for k, v in e3.items() if k != "forms"},
              "t23f 未読の印・別の便の値は後ろに継ぎ足す (ほかの欄は変わらない)")

        # t24 同じ差出人の未記録 (2026-11-24): 記録する thread の相手から届いた未記録の受信を並べる (知らせるだけ)
        s_tid = "ffff000000000001"
        ORG = "Org Desk <desk@example.net>"
        threads_s = dict(threads)
        threads_s[("acct-a", s_tid)] = [msg(s_tid, T, ORG, subj="依頼", to=OW)]
        a1, a2, a3 = "ffff0000000000a1", "ffff0000000000a2", "ffff0000000000a3"
        box = [{"id": a1, "threadId": a1, "from": "Org Office <office@example.net>", "subject": "Urgent: form", "internal_ms": T + 5000},
               {"id": a2, "threadId": a1, "from": "Org Office <office@example.net>", "subject": "Re: Urgent: form", "internal_ms": T + 9000},
               {"id": a3, "threadId": a3, "from": CP, "subject": "別の相手", "internal_ms": T + 7000},
               {"id": s_tid, "threadId": s_tid, "from": ORG, "subject": "依頼", "internal_ms": T}]

        class _Exec:
            def __init__(self, v):
                self.v = v

            def execute(self):
                return self.v

        class _SSvc:
            def users(self):
                return self

            def messages(self):
                return self

            def list(self, **kw):
                return _Exec({"messages": [{"id": m["id"], "threadId": m["threadId"]} for m in box]})

            def get(self, **kw):
                m = next(x for x in box if x["id"] == kw["id"])
                return _Exec({"id": m["id"], "threadId": m["threadId"], "internalDate": str(m["internal_ms"]),
                              "payload": {"headers": [{"name": "From", "value": m["from"]}, {"name": "Subject", "value": m["subject"]}]}})

        class _GmS(FakeGmail):
            def service(self, account):
                return _SSvc()

        (td / "ls" / "inbox").mkdir(parents=True)
        (td / "ls" / "todo").mkdir()
        (td / "ls" / "todo" / "2030-06-01-s.yaml").write_text(
            f'id: "2030-06-01-s"\ntask: "s"\nstatus: open\nemail_ref: "threadId:{s_tid}"\n', encoding="utf-8")
        cfg_s = Config(root=td, ledgers=["ls"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC",
                       cache_dir=td / "cache", same_sender_days=30)
        ns_s = argparse.Namespace(target="2030-06-01-s", todo=None, account=None, next="x", status=None, summary="s", slug="s-thread",
                                  id=None, ledger_for_new=None, no_todo=False, apply=False, replaces=None, attachments_saved=None,
                                  attachments_skip=None)
        out_lines.clear()
        rc = run_record(cfg_s, ns_s, Ledger(cfg_s), _GmS(threads_s), "2026-09-22", pr)
        text = "\n".join(out_lines)
        check(rc == 0 and "🔎 同じ差出人の未記録 2 通 (相手 = example.net、 acct-a、 受信箱 30 日" in text
              and "Re: Urgent: form" in text and "別の相手" not in text and f"{a2}, {a1}" in text,
              "t24 dry-run は記録する thread の相手 (組織 = domain) から届いた未記録の受信を新しい順に出す (今記録する thread・別の相手は出さない)")
        (td / "ls" / "inbox" / "2026-09.yaml").write_text(f'- id: "x-a1"\n  messageId: "{a1}"\n  summary: |\n    x\n', encoding="utf-8")
        out_lines.clear()
        run_record(cfg_s, ns_s, Ledger(cfg_s), _GmS(threads_s), "2026-09-22", pr)
        text = "\n".join(out_lines)
        check("🔎 同じ差出人の未記録 1 通" in text and f"id = {a2})" in text,
              "t24 台帳に messageId がある受信は出さず、 同じ thread の後の催促は出す (thread の一致では落とさない)")
        out_lines.clear()
        run_record(Config(**{**vars(cfg_s), "same_sender_days": 0}), ns_s, Ledger(cfg_s), _GmS(threads_s), "2026-09-22", pr)
        check(not any("🔎" in ln for ln in out_lines), "t24 same_sender_days = 0 (既定) なら出さない")

        # t25 相手の返事で待ちの項目の status を移す / 要約に 1 行足す / 一時の dir の添付を断る (2026-12-23)
        r_tid, r2 = "abcd000000000001", "abcd000000000002"
        thr_r = {("acct-a", r_tid): [msg(r_tid, T, OW, subj="Ask", to=CP), msg(r2, T + 60000, CP, subj="Re: Ask", to=OW)]}
        (td / "lr25" / "inbox").mkdir(parents=True)
        (td / "lr25" / "todo").mkdir()
        rt = td / "lr25" / "todo" / "2030-07-01-r.yaml"
        ib = td / "lr25" / "inbox" / "2026-09.yaml"

        def fresh(status: str, summ: str) -> None:
            rt.write_text(f'id: "2030-07-01-r"\ntask: "r"\nstatus: {status}\nawaiting: "CP (返事)"\nemail_ref: "threadId:{r_tid}"\n', encoding="utf-8")
            ib.write_text(f'- id: "2026-09-20-r-sent"\n  threadId: "{r_tid}"\n  messageId: "{r_tid}"\n{summ}  related_todo: "2030-07-01-r"\n', encoding="utf-8")
        cfg_r = Config(root=td, ledgers=["lr25"], accounts=("acct-a",), owner_tokens=("owner@",), tz="UTC", cache_dir=td / "cache",
                       reply_status=("waiting", "doing"))
        base_r = dict(target="2030-07-01-r", todo=None, account=None, next="answer", status=None, summary=None, slug=None, id=None,
                      ledger_for_new=None, no_todo=False, apply=True, replaces=None, attachments_saved=None, attachments_skip=None,
                      summary_append=None)

        def go(cfg_x, **kw):
            out_lines.clear()
            rc = run_record(cfg_x, argparse.Namespace(**{**base_r, **kw}), Ledger(cfg_x), FakeGmail(thr_r), "2026-09-22", pr)
            return rc, _yaml_safe_load(rt.read_text(encoding="utf-8")), _yaml_safe_load(ib.read_text(encoding="utf-8"))[0], "\n".join(out_lines)
        summ_b = "  summary: |\n    前の要約\n"
        fresh("waiting", summ_b)
        rc, t_r, e_r, text = go(cfg_r)
        check(rc == 0 and t_r["status"] == "doing" and "waiting → doing" in text and "awaiting 欄「CP (返事)」" in text,
              "t25 待ちの項目に相手の返事を記録すると status が移り、 残る awaiting を知らせる")
        fresh("waiting", summ_b)
        rc, t_r, _, text = go(cfg_r, status="waiting")
        check(rc == 0 and t_r["status"] == "waiting" and "→ doing" not in text, "t25 --status を渡せばその値が勝つ (まだ相手を待つ)")
        fresh("open", summ_b)
        rc, t_r, _, _ = go(cfg_r)
        rc2, t_n, _, _ = (fresh("waiting", summ_b), go(Config(**{**vars(cfg_r), "reply_status": None})))[1]
        check(t_r["status"] == "open" and rc2 == 0 and t_n["status"] == "waiting", "t25 待ちでない項目・設定の無い台帳は移さない")
        thr_r[("acct-a", r_tid)].append(msg("abcd000000000003", T + 90000, OW, subj="Re: Ask", to=CP))
        fresh("waiting", summ_b)
        rc, t_r, _, _ = go(cfg_r)
        check(rc == 0 and t_r["status"] == "waiting", "t25 最新が自分の返事なら待ちのまま")
        thr_r[("acct-a", r_tid)].pop()
        fresh("open", summ_b)
        rc, _, e_r, _ = go(cfg_r, no_todo=True, next=None, summary_append="後の便:  会場が  変わった")
        check(rc == 0 and e_r["summary"].splitlines() == ["前の要約", "後の便: 会場が 変わった"] and e_r.get("recorded_upto"),
              "t25 --summary-append は要約の末尾に 1 行足し、 前の行を変えない")
        rc, _, e_r, _ = go(cfg_r, no_todo=True, next=None, summary_append="後の便: 会場が 変わった")
        check(rc == 0 and len(e_r["summary"].splitlines()) == 2, "t25 同じ行は 2 度足さない")
        fresh("open", '  summary: "1 行の: 要約"\n')
        rc, _, e_r, _ = go(cfg_r, no_todo=True, next=None, summary_append="次の行")
        check(rc == 0 and e_r["summary"].splitlines() == ["1 行の: 要約", "次の行"], "t25 1 行の要約は block に直して足す")
        ib_other = ib.read_text(encoding="utf-8").replace('related_todo: "2030-07-01-r"', 'related_todo: "2030-07-09-other"')
        fresh("open", summ_b)
        ib.write_text(ib_other, encoding="utf-8")
        rc, _, e_r, _ = go(cfg_r)
        check(rc == 0 and e_r["related_todo"] == ["2030-07-09-other", "2030-07-01-r"], "t25 1 行の文字列で書いた related_todo にも、 壊さずに足す")
        check(go(cfg_r, summary="x", summary_append="y")[0] == 1, "t25 --summary と --summary-append は一緒に使えない")
        cfg_t2 = Config(root=td, ledgers=["lr25"], refuse_temp_dir=True)
        ns_t2 = argparse.Namespace(attachments_saved="/private/tmp/x/scratchpad/a", attachments_skip=None)
        check("一時の dir" in (attachments_decision(cfg_t2, ns_t2, [{"filename": "a.pdf"}])[1] or "")
              and temp_dir_refusal(cfg_t2, Path("/work/docs/case")) is None
              and temp_dir_refusal(cfg_r, Path("/tmp/a")) is None, "t25 一時の dir の添付は断る (設定の無い台帳は断らない)")
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print(f"selftest: {'ALL PASS' if not fails else f'FAIL {fails}'}")
    return 1 if fails else 0


# ============================================================
# main
# ============================================================
def build_config(args) -> Config:
    cfg = Config(root=Path(args.root).expanduser(), ledgers=list(args.ledger or []),
                 accounts=tuple(x for x in (args.accounts or "").split(",") if x),
                 creds_dir=Path(args.creds_dir).expanduser(), owner_tokens=tuple(args.owner_token or ()),
                 status_enum=(set(x for x in args.status_enum.split(",") if x) if args.status_enum else None),
                 closed_statuses=tuple(x for x in (args.closed_status or "").split(",") if x),
                 category_in=args.category_in, category_out=args.category_out,
                 ctx_reply=args.ctx_reply, ctx_sent=args.ctx_sent, ctx_new_in=args.ctx_new_in,
                 ctx_new_out=args.ctx_new_out, tz=args.tz,
                 cache_dir=Path(args.cache_dir).expanduser(), month_header=args.month_header,
                 require_replaces=str(args.require_replaces or "").strip().lower() in ("on", "1", "true", "yes"),
                 decided_field=getattr(args, "decided_field", None) or "decided",
                 asks_ledger=Path(args.asks_ledger).expanduser() if getattr(args, "asks_ledger", None) else None,
                 attachment_save_hint=getattr(args, "attachment_save_hint", None) or "",
                 same_sender_days=int(getattr(args, "same_sender_days", 0) or 0),
                 same_sender_own_domains=tuple(getattr(args, "same_sender_own_domain", None) or ()),
                 reply_status=_pair(getattr(args, "reply_status", None)),
                 refuse_temp_dir=str(getattr(args, "refuse_temp_dir", "") or "").strip().lower() in ("on", "1", "true", "yes"),
                 forms_gate=str(getattr(args, "forms_gate", "") or "").strip().lower() in ("on", "1", "true", "yes"))
    return cfg


def _pair(v: str | None) -> tuple[str, str] | None:
    a, _, b = (v or "").partition("=")
    return (a.strip(), b.strip()) if a.strip() and b.strip() else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="mail を thread 単位で台帳に記録する (既定 dry-run)")
    ap.add_argument("target", nargs="?", help="項目 id / threadId / messageId / entry id")
    ap.add_argument("--todo", help="結ぶ項目 id (target が項目 id ならそれ)")
    ap.add_argument("--account")
    ap.add_argument("--next", help="次の一手だけ 1 行 (項目の status_context の「→ 次:」 の後ろに入る。 日付・相手・件名は道具が前に付ける = 自分で書くと二重になる)")
    ap.add_argument("--status", help="項目の status (enum を渡していれば検査)")
    ap.add_argument("--summary", help="新規 entry の summary (3 行まで)。 既存の entry では要約が空のとき (= --summary 無しで作った印だけ) だけ埋める = 中身のある要約は変えない")
    ap.add_argument("--summary-append", help="中身のある要約の末尾に 1 行足す (前の行は変えない。 項目を持たない thread に後の便が来たとき)")
    ap.add_argument("--slug", help="新規 entry の id の中央 (romaji)。 末尾の -sent / -received は道具が付ける (slug の末尾に付けて渡しても外して付け直す)")
    ap.add_argument("--id", help="新規 entry の id (完全指定)")
    ap.add_argument("--ledger-for-new", help="新規 entry を置く台帳 (既定 = 項目の台帳、 無ければ最初の台帳)")
    ap.add_argument("--no-todo", action="store_true")
    ap.add_argument("--attachments-saved", metavar="DIR", help="この記録で入る message の添付を開いて保存した dir (添付が全部そこに在るかを、 名前で、 名前で無ければ中身の sha256 で確かめ、 entry の attachments: に書く)")
    ap.add_argument("--attachments-skip", metavar="REASON", help="添付を保存しない理由 (entry の attachments: に「保存しない (<理由>)」 と書く)")
    ap.add_argument("--attachments-pending", metavar="REASON", help="添付を開かない決まりの無人の書き手用: entry の attachments: に「未保存 (<理由>)」 と書いて記録する (check-unsaved-attachments.py が、 拾った人が開いて直すまで出す。 添付が無ければ何も書かない)")
    ap.add_argument("--forms-read", metavar="WHERE", help="本文のフォームを全ページ読んだ印 = 中に在った様式・別紙の在り処 (無ければ「様式は無い」)。 entry の forms: に書く")
    ap.add_argument("--forms-skip", metavar="REASON", help="フォームを読まない理由 (本人が回答済み など)。 entry の forms: に「読まない (<理由>)」 と書く")
    ap.add_argument("--forms-pending", metavar="REASON", help="リンクを開かない決まりの無人の書き手用: entry の forms: に「未読 (<理由>)」 と書いて記録する (check-unsaved-attachments.py が、 拾った人が読むまで出す。 フォームが無ければ何も書かない)")
    ap.add_argument("--replaces", help="上書きする現在地の鍵 (dry-run が「上書きの鍵」 として見せる 8 桁)。 読んだ後に現在地が変わっていたら --apply を止める")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="--check で問題が無ければ何も出さない (dashboard 用)")
    ap.add_argument("--schema", action="store_true")
    ap.add_argument("--migrate", metavar="LEDGER")
    ap.add_argument("--remigrate", action="store_true")
    ap.add_argument("--relabel", metavar="LEDGER", help="既存の索引の向きと相手を Gmail から引き直す (下書きの行は外す、 冪等)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only")
    ap.add_argument("--selftest", action="store_true")
    # 設定 (= shim が足す)
    ap.add_argument("--root", default=".")
    ap.add_argument("--ledger", action="append", help="台帳の dir 名 (root 直下、 複数可)")
    ap.add_argument("--accounts", default="", help="Gmail の account alias を試す順 (comma 区切り、 先頭 = 既定)")
    ap.add_argument("--creds-dir", default=str(Path.home() / ".gmail-mcp"))
    ap.add_argument("--owner-token", action="append", help="From にこれを含めば自分発 (複数可)")
    ap.add_argument("--status-enum", default="", help="項目の status の enum (comma 区切り。 空 = 検査しない)")
    ap.add_argument("--closed-status", default="", help="閉じた項目の status (comma 区切り)。 渡すと、 項目を target にしたとき、"
                    " その項目へ現在地で続きを渡して閉じた項目の thread も辿る。 空 = 辿らない")
    ap.add_argument("--category-in", default="received")
    ap.add_argument("--category-out", default="sent")
    ap.add_argument("--ctx-reply", default=Config.ctx_reply, help="相手発で、 thread に自分の先行 message が在る (返事)")
    ap.add_argument("--ctx-sent", default=Config.ctx_sent, help="自分発で、 thread に相手の先行 message が在る (返信)")
    ap.add_argument("--ctx-new-in", default=Config.ctx_new_in, help="相手発で、 自分の先行 message が無い (新規の受信・追送)")
    ap.add_argument("--ctx-new-out", default=Config.ctx_new_out, help="自分発で、 相手の先行 message が無い (新規の送信・追送)")
    ap.add_argument("--tz", default="local")
    ap.add_argument("--decided-field", default="decided", help="項目の決定欄の field (dry-run に全文を出す)")
    ap.add_argument("--asks-ledger", default="", help="本人への問いの台帳 (board_asks.py の JSON lines)。 渡すと、 送った便を承認した"
                    " 本人の答えが決定欄に無いときに知らせる")
    ap.add_argument("--cache-dir", default=str(Path.home() / ".cache" / "record-reply"))
    ap.add_argument("--month-header", default="# {year}-{month:02d} mail ledger")
    ap.add_argument("--attachment-save-hint", default="", help="添付を保存する command の形 ({account} / {mid} を埋めて dry-run に出す。 shim が渡す)")
    ap.add_argument("--require-replaces", default="off", help="on = 現在地のある項目を書く --apply に --replaces を求める (shim が渡す)")
    ap.add_argument("--reply-status", default="", help="\"<待ちの status>=<次の status>\"。 相手の返事を記録するとき、 待ちのままの項目を移す (shim が渡す)")
    ap.add_argument("--refuse-temp-dir", default="off", help="on = --attachments-saved の一時の dir を断る (shim が渡す)")
    ap.add_argument("--forms-gate", default="off", help="on = フォームのリンクのある便の --apply に --forms-read / --forms-skip を求める (shim が渡す)")
    ap.add_argument("--same-sender-days", type=int, default=0, help="> 0 = 記録する thread の相手から届いた未記録の受信を、"
                    " 同じ account の受信箱のこの日数で並べる (知らせるだけ。 0 = 出さない。 shim が渡す)")
    ap.add_argument("--same-sender-own-domain", action="append", help="相手の照合で domain で引かない本人の所属 (複数可。 shim が渡す)")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if args.schema:
        print(SCHEMA_EXAMPLE, end="")
        return 0
    cfg = build_config(args)
    if not cfg.ledgers:
        ap.error("--ledger を 1 つ以上 (shim が渡す)")
    ledger = Ledger(cfg)
    if args.check:
        return run_check(ledger, quiet=args.quiet)
    if args.relabel:   # 毎回 Gmail を引く (cache は下書きが後で送られたことを隠す)
        return run_relabel(cfg, args.relabel, ledger, Gmail(cfg, use_cache=False), args.apply, args.limit, args.only)
    if args.migrate:
        return run_migrate(cfg, args.migrate, ledger, Gmail(cfg, use_cache=True), args.apply, args.limit, args.only, remigrate=args.remigrate)
    if not args.target:
        ap.print_help()
        return 1
    today = datetime.now(tz=cfg.tzinfo()).strftime("%Y-%m-%d")
    return run_record(cfg, args, ledger, Gmail(cfg, use_cache=False), today)


if __name__ == "__main__":
    sys.exit(main())
