#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""session-timeline.py — 何本かの session の会話記録を、 時刻順の 1 本に並べる (窓をまたいだ受け渡しの RCA 用)。--selftest 内蔵。

用途: 頼みが窓から窓へ渡った件 (本人 → 対話の窓 → 振り分けの窓 → 作業の窓 …) で、 だれがいつ何を言い、 何を送り、 どこで止まったかを
  1 つの表で読む。 search-agent-transcripts.py は 1 つの語を全部の記録に当てる道具で、 発言と道具の呼び出しを一緒には出さない。
  こちらは窓を先に名指し、 種類の違う行を時刻で混ぜて出す。 区間の数え方 = conventions/debugging-discipline.md#delay-rca-critical-path。

使い方:
  session-timeline.py <id8> [<id8> …] --since 2026-01-02T07:20 --until 2026-01-02T08:00    # UTC
  session-timeline.py aaaa1111 bbbb2222 --match '写し|許し'                 # 当たる行だけ (★ 本人の発言は当たらなくても出す)
  session-timeline.py aaaa1111 --kinds owner,sent --width 0                 # 種類を絞る / 本文を切らない

行の種類 (--kinds、 既定 = owner,peer,say,sent):
  owner = 本人の発言 (★) / peer = 別の session から届いた便 / say = その窓の返事 / sent = その窓が送った便 (SendMessage)
  tool  = ほかの道具の呼び出しの入力 / result = 道具の結果 / event = app の知らせ・hook の差し戻し
出力の時刻は UTC (記録のまま)。 最後の行に、 種類ごとの件数と、 --match で落とした件数を出す = 絞った出力を「これで全部」 と読まない。

⚠️ 出力は会話記録の中身 = repo に置かない (記録には、 要る行だけを、 どの command の出力かを添えて書く)。
⚠️ 本人の発言かどうかは search-agent-transcripts.py の読み方 (own_text・途中で打たれた発話・別の session の便の印) に従う。
OS: macOS / Linux / Windows で同じに動く (標準 library だけ)。
"""
import argparse
import collections
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import owner_turn  # noqa: E402 — 本人の発言でない印のある行の判定 (harness_line)

KINDS = ("owner", "peer", "say", "sent", "tool", "result", "event")
DEFAULT_KINDS = "owner,peer,say,sent"
_PEER_RE = re.compile(r"<cross-session-message\b|^\s*Another Claude session sent a message")
_EVENT_RE = re.compile(r"^\s*(?:Stop hook feedback:|\[SYSTEM NOTIFICATION|<task-notification>|This session is being continued)")
_BODY_RE = re.compile(r"<cross-session-message\b[^>]*>\s*(.*?)\s*(?:</cross-session-message>|$)", re.S)
_FROM_RE = re.compile(r'from-name="([^"]*)"')


def _reader():
    spec = importlib.util.spec_from_file_location("search_agent_transcripts", HERE / "search-agent-transcripts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _peer_text(text: str) -> str:
    who, body = _FROM_RE.search(text), _BODY_RE.search(text)
    return (f"[{who.group(1)}] " if who else "") + (body.group(1) if body else text)


def _user_rows(sat, rec, texts):
    """user の側の 1 行 → (種類, 本文)。 本人の発言・別の session の便・app や hook の知らせを分ける。"""
    for tx in texts:
        if _PEER_RE.search(tx[:4000]):
            yield "peer", _peer_text(tx)
            continue
        own = sat.own_text(tx)
        if own is None or owner_turn.harness_line(rec) or _EVENT_RE.search(own):
            yield "event", tx
        else:
            yield "owner", own


def rows_of(sat, agent: str, rec: dict):
    """記録の 1 行 → [(種類, 本文)]"""
    out = []
    a = rec.get("attachment") if rec.get("type") == "attachment" else None
    if isinstance(a, dict) and a.get("type") == "queued_command":
        p = a.get("prompt")
        texts = [p] if isinstance(p, str) else [x.get("text", "") for x in (p or []) if isinstance(x, dict)]
        joined = "\n".join(t for t in texts if t)
        if _PEER_RE.search(joined[:4000]):
            return [("peer", _peer_text(joined))]
        role, own = sat._texts_claude(rec)
        kept = [t for t in own if not _EVENT_RE.search(t)] if role == "user" else []
        return [("owner", t) for t in kept] or ([("event", joined)] if joined else [])
    role, texts = (sat._texts_claude if agent == "claude" else sat._texts_codex)(rec)
    if role == "user":
        out += list(_user_rows(sat, rec, texts))
    elif role == "assistant":
        out += [("say", t) for t in texts]
    names = {}
    if agent == "claude":
        c = (rec.get("message") or {}).get("content")
        names = {x.get("id"): x.get("name", "") for x in c if isinstance(x, dict) and x.get("type") == "tool_use"} if isinstance(c, list) else {}
    for kind, cid, body, _err in sat._tool_items(agent, rec):
        name = names.get(cid, "")
        if kind == "result":
            out.append(("result", body))
        elif name == "SendMessage":
            try:
                d = json.loads(body)
                body = f"→ {d.get('to', '')}: {d.get('message', '')}"
            except ValueError:
                pass
            out.append(("sent", body))
        else:
            out.append(("tool", f"{name} {body}".strip()))
    return out


def timeline(sessions, *, since="", until="", kinds=(), match=None, claude_dir=None, codex_dirs=None, sat=None):
    """(行の list, 落とした件数の Counter, 見つからなかった session)。 行 = (時刻, session, 種類, 本文)"""
    sat = sat or _reader()
    codex = [Path(os.path.expanduser(d)) for d in (sat.DEFAULT_CODEX_DIRS if codex_dirs is None else codex_dirs)]
    out, dropped, found, tally = [], collections.Counter(), set(), collections.Counter()
    for agent, files, _label in sat.iter_files("both", claude_dir, codex):
        if sat._is_subagent(files[0]):
            continue
        sid = sat._session_of(files[0], agent)
        want = next((s for s in sessions if sid.startswith(s)), None)
        if want is None:
            continue
        found.add(want)
        for line in sat._lines(files, tally):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = rec.get("timestamp") or ""
            if not ts or (since and ts < since) or (until and ts[:len(until)] > until):
                continue
            for kind, body in rows_of(sat, agent, rec):
                if kind not in kinds:
                    continue
                if match and kind != "owner" and not match.search(body):
                    dropped[kind] += 1
                    continue
                out.append((ts, want, kind, body))
    uniq = list(dict.fromkeys(out))          # 同じ session の写しが 2 つの設定フォルダに在る形
    return sorted(uniq, key=lambda r: r[0]), dropped, [s for s in sessions if s not in found]


def show(row, width: int) -> str:
    ts, sid, kind, body = row
    body = re.sub(r"\s+", " ", body).strip()
    if width and len(body) > width:
        body = body[:width] + f" …(全 {len(body)} 字)"
    return f"{ts[:19]}  {sid[:8]}  {'★' if kind == 'owner' else ' '}{kind:6}  {body}"


def selftest() -> int:
    def rec(ts, typ, content, **kw):
        return json.dumps(dict({"type": typ, "timestamp": ts, "message": {"content": content}}, **kw), ensure_ascii=False)
    peer = 'Another Claude session sent a message:\n<cross-session-message from="uds:/x" from-name="振り分けの窓">\n一覧を渡します\n</cross-session-message>'
    a = [rec("2026-01-02T01:00:00Z", "user", "論文を取って"),
         rec("2026-01-02T01:00:05Z", "assistant", [{"type": "tool_use", "id": "t1", "name": "SendMessage",
                                                   "input": {"to": "local_b", "message": "本人の頼みです"}}]),
         rec("2026-01-02T01:00:06Z", "assistant", [{"type": "text", "text": "渡しました"}]),
         rec("2026-01-02T01:09:00Z", "user", "Stop hook feedback: 直して", isMeta=True),
         rec("2026-01-02T01:10:00Z", "user", "印の欄が文字列の行", turnOrigin="human")]
    b = [rec("2026-01-02T01:00:10Z", "user", peer),
         rec("2026-01-02T01:03:00Z", "assistant", [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "ls"}}]),
         rec("2026-01-02T01:03:01Z", "user", [{"type": "tool_result", "tool_use_id": "t2", "content": "ok"}]),
         json.dumps({"type": "attachment", "timestamp": "2026-01-02T01:05:00Z",
                     "attachment": {"type": "queued_command", "prompt": "なぜ許しが要るの", "origin": {"kind": "human"}}}, ensure_ascii=False),
         json.dumps({"type": "attachment", "timestamp": "2026-01-02T01:06:00Z",
                     "attachment": {"type": "queued_command", "prompt": peer, "origin": {"kind": "peer"}}}, ensure_ascii=False)]
    checks = []
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "projects" / "p"
        proj.mkdir(parents=True)
        (proj / "aaaa1111-0000-4000-8000-000000000000.jsonl").write_text("\n".join(a) + "\n", encoding="utf-8")
        (proj / "bbbb2222-0000-4000-8000-000000000000.jsonl").write_text("\n".join(b) + "\n", encoding="utf-8")
        go = lambda s, **kw: timeline(s, claude_dir=[Path(td) / "projects"], codex_dirs=[], **kw)
        rows, _, missing = go(["aaaa1111", "bbbb2222"], kinds=DEFAULT_KINDS.split(","), until="2026-01-02T01:08")
        checks.append(("2 本を時刻順に混ぜる", [(r[1][:1], r[2]) for r in rows] ==
                       [("a", "owner"), ("a", "sent"), ("a", "say"), ("b", "peer"), ("b", "owner"), ("b", "peer")]))
        checks.append(("途中で打たれた発話を本人の発言と読み、 同じ形の便は本人にしない",
                       [r[3] for r in rows if r[2] == "owner"] == ["論文を取って", "なぜ許しが要るの"]))
        checks.append(("便は送り手の名と中身だけにする", rows[3][3] == "[振り分けの窓] 一覧を渡します"))
        rows, dropped, _ = go(["aaaa1111", "bbbb2222"], kinds=KINDS, match=re.compile("一覧"), until="2026-01-02T01:08")
        checks.append(("--match は本人の発言を落とさず、 落とした数を数える",
                       [r[2] for r in rows].count("owner") == 2 and dropped["say"] == 1 and dropped["tool"] == 1))
        rows, _, _ = go(["aaaa1111"], kinds=KINDS)
        checks.append(("hook の差し戻しは event", rows[-2][2] == "event"))
        checks.append(("印の欄 (turnOrigin) が文字列でも落ちない", rows[-1][2:] == ("owner", "印の欄が文字列の行")))
        rows, _, _ = go(["bbbb2222"], kinds=KINDS, since="2026-01-02T01:03", until="2026-01-02T01:05")
        checks.append(("--until は書いた桁までを含む", [r[2] for r in rows] == ["tool", "result", "owner"]))
        _, _, missing = go(["aaaa1111", "cccc3333"], kinds=KINDS)
        checks.append(("無い session を名指しで返す", missing == ["cccc3333"]))
    checks.append(("切った行は全体の字数を言う", show(("2026-01-02T01:00:00Z", "aaaa1111", "say", "あ" * 30), 10).endswith("…(全 30 字)")))
    for name, ok in checks:
        print(("PASS" if ok else "FAIL"), name)
    return 0 if all(ok for _, ok in checks) else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="何本かの session の会話記録を時刻順の 1 本に並べる")
    ap.add_argument("session", nargs="*", help="session id の先頭 (8 字ほど)")
    ap.add_argument("--since", default="", help="UTC の YYYY-MM-DDTHH[:MM[:SS]] (その時点を含む)")
    ap.add_argument("--until", default="", help="UTC の YYYY-MM-DDTHH[:MM[:SS]] (書いた桁までを含む)")
    ap.add_argument("--kinds", default=DEFAULT_KINDS, help="カンマ区切り: " + ",".join(KINDS) + " (既定 " + DEFAULT_KINDS + ")、 all = 全部")
    ap.add_argument("--match", help="本文の正規表現 (本人の発言は当たらなくても出す)")
    ap.add_argument("--width", type=int, default=240, help="本文を何字で切るか (0 = 切らない)")
    ap.add_argument("--claude-dir", action="append", help="Claude Code の記録の dir (繰り返し可。 既定 = 全部の設定フォルダ)")
    ap.add_argument("--codex-dir", action="append", help="Codex の記録の dir (繰り返し可)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.session:
        ap.error("session が要る")
    kinds = KINDS if a.kinds == "all" else tuple(k.strip() for k in a.kinds.split(",") if k.strip())
    bad = [k for k in kinds if k not in KINDS]
    if bad:
        ap.error("知らない種類: " + ", ".join(bad))
    rows, dropped, missing = timeline(a.session, since=a.since, until=a.until, kinds=kinds,
                                      match=re.compile(a.match) if a.match else None,
                                      claude_dir=[Path(os.path.expanduser(d)) for d in a.claude_dir] if a.claude_dir else None,
                                      codex_dirs=a.codex_dir)
    for r in rows:
        print(show(r, a.width))
    sys.stdout.flush()
    n = collections.Counter(r[2] for r in rows)
    print("— " + " / ".join(f"{k} {n[k]}" for k in kinds)
          + (f" (--match で落とした: " + " / ".join(f"{k} {v}" for k, v in sorted(dropped.items())) + ")" if dropped else ""), file=sys.stderr)
    for s in missing:
        print(f"⚠️ この機械の記録に無い session: {s}", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
