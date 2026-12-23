#!/usr/bin/env python3
"""discord-search.py — bot の居る Discord server の全 channel と thread から、 日付の窓と正規表現で投稿を探す (読むだけ)。

「あの話、 Discord のどこかに出ていたか」 を確かめるたびに、 channel の一覧 → 1 つずつ取得 → 日付で切る → grep の
使い捨て script を書いていた (実測で 2 回)。 1 回で全部を見て、 **見られなかった channel も一緒に出す**。

使い方:
  discord-search.py --token-file <bot token の file> --from 2030-01-10 [--to 2030-01-15] --match '懇親会|会場'
                    [--guild <server id>] [--archived] [--max-per-channel 1000] [--full]
  discord-search.py --selftest

- --from / --to は手元の時刻の日付か日時 (YYYY-MM-DD / YYYY-MM-DDTHH:MM)。 --to は排他 (1 日分なら翌日を渡す)。 省けば今まで。
- --match は本文・添付の file 名・埋め込みの題と説明に当てる (大文字小文字は区別しない)。 省けば窓の中の投稿を全部出す。
- --guild を省くと、 bot の居る server を全部見る。
- --archived は、 閉じた公開 thread も見る (channel ごとに 1 回ずつ余分に聞く。 付けなければ、 見ていないことを最後の行に書く)。
- 既定は 1 投稿 1 行 (改行は ' / ')。 --full で本文を全部出す。

最後の行は、 見た channel の数・読めなかった channel の名・打ち切った channel・見ていない所。 **0 件でも、 この行の範囲で
「無い」 と言えるだけ**。 ⚠️ bot に見えない private channel は、 Discord が一覧から名前ごと外す (実測) = 「読めない 0」 は
「全部見た」 ではない。 個人の DM と消された投稿も、 ここからは分からない。

終了値: 0 = 探し終えた (0 件でも) / 2 = 使い方か token か接続の失敗。 書き込みの API は 1 つも呼ばない (GET だけ)。
rate limit・User-Agent・時刻の直しは discord-post.py の部品を使う (conventions/discord-bot.md)。
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import re
import sys
from pathlib import Path

EPOCH_MS = 1420070400000            # Discord の id (snowflake) の起点 = 2015-01-01 UTC
READABLE = (0, 2, 5, 10, 11, 12, 13)   # 文字・音声の chat・告知・thread・stage の chat
HOLDS_THREADS = (0, 5, 15, 16)      # 閉じた thread を持てる種類 (15 / 16 = forum・media は自分では投稿を持たない)


def _post_module():
    p = Path(__file__).resolve().with_name("discord-post.py")
    spec = importlib.util.spec_from_file_location("discord_post", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_when(s: str) -> datetime.datetime:
    """'YYYY-MM-DD' か 'YYYY-MM-DDTHH:MM' を、 手元の時差つきの時刻にする。"""
    fmt = "%Y-%m-%dT%H:%M" if "T" in s else "%Y-%m-%d"
    return datetime.datetime.strptime(s, fmt).astimezone()


def snowflake(when: datetime.datetime) -> int:
    """その時刻ちょうどの、 いちばん小さい id (時刻の前の投稿の id はこれより小さい)。"""
    return max(0, (int(when.timestamp() * 1000) - EPOCH_MS) << 22)


def searchable(msg: dict) -> str:
    """正規表現を当てる文 = 本文・添付の file 名・埋め込みの題と説明。"""
    parts = [msg.get("content") or ""]
    parts += [a.get("filename") or "" for a in msg.get("attachments") or []]
    for e in msg.get("embeds") or []:
        parts += [e.get("title") or "", e.get("description") or ""]
    return "\n".join(x for x in parts if x)


def scan_channel(get, channel_id: str, lo: int, hi: int, cap: int):
    """窓 [lo, hi) の投稿を古い順に集める。 (投稿の list, 打ち切ったか, エラー) を返す。

    get(path) = (json, err)。 `after` は窓の頭の id の 1 つ前から始め、 返った中のいちばん大きい id を次の起点にする
    (返る順は新しい順でも古い順でもよい形)。
    """
    out, after = [], max(lo - 1, 0)
    while True:
        batch, err = get(f"/channels/{channel_id}/messages?limit=100&after={after}")
        if err:
            return out, False, err
        if not batch:
            return out, False, None
        ids = [int(m["id"]) for m in batch]
        out += [m for m in batch if lo <= int(m["id"]) < hi]
        if len(batch) < 100 or max(ids) >= hi:
            return sorted(out, key=lambda m: int(m["id"])), False, None
        if len(out) >= cap:
            return sorted(out, key=lambda m: int(m["id"])), True, None
        if max(ids) <= after:       # 進まない答え = 回り続けない
            return sorted(out, key=lambda m: int(m["id"])), True, None
        after = max(ids)


def list_places(get, guild_id: str, archived: bool):
    """server の読む場所 [(id, 表示名)] と、 一覧で起きたエラーの行。"""
    chans, err = get(f"/guilds/{guild_id}/channels")
    if err or not isinstance(chans, list):
        return [], [f"server {guild_id} の channel の一覧を読めない ({err[0] if err else '?'})"]
    names = {c["id"]: c.get("name") or c["id"] for c in chans}
    places = [(c["id"], f"#{names[c['id']]}") for c in chans if c.get("type") in READABLE]
    notes = []
    act, err = get(f"/guilds/{guild_id}/threads/active")
    if err:
        notes.append(f"server {guild_id} の開いた thread の一覧を読めない ({err[0]})")
    threads = list((act or {}).get("threads", []))
    if archived:
        for c in chans:
            if c.get("type") not in HOLDS_THREADS:
                continue
            old, err = get(f"/channels/{c['id']}/threads/archived/public?limit=100")
            if err:
                notes.append(f"#{names[c['id']]} の閉じた thread を読めない ({err[0]})")
                continue
            threads += (old or {}).get("threads", [])
            if (old or {}).get("has_more"):
                notes.append(f"#{names[c['id']]} の閉じた thread は新しい 100 本だけ")
    seen = {p[0] for p in places}
    for t in threads:
        if t["id"] not in seen:
            seen.add(t["id"])
            places.append((t["id"], f"#{names.get(t.get('parent_id'), '?')} > {t.get('name') or t['id']}"))
    return places, notes


def run(get, guilds: list[dict], lo: int, hi: int, rx, cap: int, archived: bool, full: bool, ts=lambda x: x) -> list[str]:
    """全部を回して、 出す行の list を返す (API は get だけ = 偽物で試せる)。"""
    lines, seen, denied, cut, notes, hits = [], 0, [], [], [], 0
    for g in guilds:
        places, n = list_places(get, g["id"], archived)
        notes += n
        for cid, label in places:
            msgs, capped, err = scan_channel(get, cid, lo, hi, cap)
            if err:
                (denied if err[0] in (403, 404) else notes).append(label if err[0] in (403, 404) else f"{label} ({err[0]})")
                continue
            seen += 1
            if capped:
                cut.append(label)
            for m in msgs:
                text = searchable(m)
                if rx and not rx.search(text):
                    continue
                hits += 1
                who = (m.get("author") or {}).get("username", "?")
                body = m.get("content") or ""
                att = [a.get("filename") or "" for a in m.get("attachments") or []]
                shown = body if full else re.sub(r"\s*\n\s*", " / ", body)[:200]
                lines.append(f"{ts(m.get('timestamp'))} | {label} | {who} | {shown}" + (f" [添付: {', '.join(att)}]" if att else ""))
                lines.append(f"    https://discord.com/channels/{g['id']}/{cid}/{m['id']}")
    tail = [f"当たり {hits} 件 / 見た channel と thread {seen}"]
    tail.append(f"読めない {len(denied)}" + (f" = {', '.join(denied)}" if denied else ""))
    if cut:
        tail.append(f"件数の上限で打ち切った {len(cut)} = {', '.join(cut)} (--max-per-channel を上げる)")
    if notes:
        tail.append("うまく読めなかった = " + " / ".join(notes))
    tail.append("見ていない = " + ("閉じた private thread・" if archived else "閉じた thread (--archived)・") + "bot に見えない private channel (名前も一覧に出ない)・個人の DM")
    return lines + ["-- " + " | ".join(tail)]


def selftest() -> int:
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
        print(("  PASS: " if cond else "  FAIL: ") + label)

    t0 = datetime.datetime(2030, 1, 10, tzinfo=datetime.timezone.utc)
    lo, hi = snowflake(t0), snowflake(t0 + datetime.timedelta(days=1))
    check((lo >> 22) + EPOCH_MS == int(t0.timestamp() * 1000), "T1: 時刻 → id → 時刻 が元に戻る")

    def msg(i, text, **kw):
        return {"id": str(i), "content": text, "timestamp": "T", "author": {"username": "u"}, **kw}
    store = {
        "c1": [msg(lo - 5, "前日の会場の話"), msg(lo, "会場は 甲"), msg(lo + 7, "別の話"), msg(hi, "翌日の会場の話")],
        "c2": [msg(lo + i, f"n{i}") for i in range(250)],
        "t1": [msg(lo + 1, "", attachments=[{"filename": "会場図.pdf"}])],
        "t9": [msg(lo + 2, "閉じた thread の会場")],
        "c5": [msg(lo + 3, "", embeds=[{"title": "お知らせ", "description": "会場の変更"}])],
    }
    calls: list[str] = []

    def get(path):
        calls.append(path)
        if path.startswith("/guilds/g/channels"):
            return [{"id": "c1", "type": 0, "name": "雑談"}, {"id": "c2", "type": 0, "name": "多い"}, {"id": "c3", "type": 0, "name": "秘密"},
                    {"id": "c4", "type": 4, "name": "区分"}, {"id": "c5", "type": 5, "name": "告知"}], None
        if path.endswith("/threads/active"):
            return {"threads": [{"id": "t1", "parent_id": "c1", "name": "細かい話"}]}, None
        if "/threads/archived/public" in path:
            return {"threads": [{"id": "t9", "parent_id": "c1", "name": "昔の話"}] if "/c1/" in path else []}, None
        cid = path.split("/")[2]
        if cid == "c3":
            return None, (403, "{}")
        after = int(path.rsplit("after=", 1)[1])
        got = sorted((m for m in store[cid] if int(m["id"]) > after), key=lambda m: int(m["id"]))[:100]
        return got[::-1], None      # API と同じ新しい順

    ms, capped, err = scan_channel(get, "c2", lo, hi, 1000)
    check(len(ms) == 250 and not capped and [int(m["id"]) for m in ms] == [lo + i for i in range(250)], "T2: 100 件を越える channel も、 窓の全部を古い順に集める")
    ms, _, _ = scan_channel(get, "c1", lo, hi, 1000)
    check([m["content"] for m in ms] == ["会場は 甲", "別の話"], "T3: 窓は頭を含み、 終わりを含まない")
    ms, capped, _ = scan_channel(get, "c2", lo, hi, 150)
    check(capped and len(ms) == 200, "T4: 上限で打ち切ったら、 打ち切ったと返す")
    out = run(get, [{"id": "g"}], lo, hi, re.compile("会場", re.I), 1000, False, False)
    body = "\n".join(out)
    check("会場は 甲" in body and "前日の" not in body and "翌日の" not in body, "T5: 当たりは窓の中だけ")
    check("会場図.pdf" in body and "#雑談 > 細かい話" in body, "T6: 開いた thread と添付の名も見る")
    check("#告知" in body, "T7: 埋め込みの説明の文も見る")
    check("読めない 1 = #秘密" in out[-1] and "当たり 3 件" in out[-1] and "見た channel と thread 4" in out[-1], "T8: 読めない channel を名前で、 見た数と一緒に最後の行に出す")
    check("閉じた thread (--archived)" in out[-1] and "昔の話" not in body, "T9: 閉じた thread は、 見ていないと書く")
    out2 = run(get, [{"id": "g"}], lo, hi, re.compile("会場"), 1000, True, False)
    check(any("昔の話" in x for x in out2) and "閉じた thread (--archived)" not in out2[-1], "T10: --archived なら閉じた thread も見る")
    check(any("discord.com/channels/g/c1/" + str(lo) in x for x in out), "T11: 当たりごとに link を出す")
    none = run(get, [{"id": "g"}], lo, hi, re.compile("無い語"), 1000, False, False)
    check(len(none) == 1 and none[0].startswith("-- 当たり 0 件"), "T12: 0 件でも、 見た範囲の行は出る")

    def bad(path):
        return ([], None) if path.endswith("/channels") else (None, (500, "{}"))
    check("(500)" in run(bad, [{"id": "g"}], lo, hi, None, 10, False, False)[-1], "T13: 一覧が読めなかったことを黙らせない")
    check(all(not re.search(r"POST|PUT|PATCH|DELETE", c) for c in calls), "T14: 呼ぶのは読む path だけ")
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 1 if fail else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--token-file", help="bot の token の file")
    p.add_argument("--guild", action="append", default=[], help="server の id (繰り返し可。 省けば bot の居る全部)")
    p.add_argument("--from", dest="frm", help="窓の頭 (YYYY-MM-DD か YYYY-MM-DDTHH:MM、 手元の時刻)")
    p.add_argument("--to", help="窓の終わり (排他)。 省けば今まで")
    p.add_argument("--match", help="正規表現 (大文字小文字は区別しない)。 省けば全部")
    p.add_argument("--archived", action="store_true", help="閉じた公開 thread も見る")
    p.add_argument("--max-per-channel", type=int, default=1000, dest="cap")
    p.add_argument("--full", action="store_true", help="本文を全部出す")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if not a.token_file or not a.frm:
        p.error("--token-file と --from が要る")
    try:
        lo = snowflake(parse_when(a.frm))
        hi = snowflake(parse_when(a.to)) if a.to else snowflake(datetime.datetime.now().astimezone() + datetime.timedelta(minutes=1))
        rx = re.compile(a.match, re.I) if a.match else None
    except (ValueError, re.error) as e:
        print(f"❌ {e}", file=sys.stderr)
        return 2
    if hi <= lo:
        print(f"❌ 範囲が空: --from {a.frm} --to {a.to} (--to は排他。 1 日分なら翌日を渡す)", file=sys.stderr)
        return 2
    post = _post_module()
    try:
        token = Path(a.token_file).expanduser().read_text(encoding="utf-8", errors="replace").strip()
    except OSError as e:
        print(f"❌ token の file を読めない: {e}", file=sys.stderr)
        return 2

    def get(path):
        return post._get_retry(post.API + path, token)
    try:
        if a.guild:
            guilds = [{"id": g} for g in a.guild]
        else:
            guilds, err = get("/users/@me/guilds")
            if err:
                print(f"❌ server の一覧を読めない: {err[0]} {json.dumps(err[1])[:200]}", file=sys.stderr)
                return 2
        for line in run(get, guilds, lo, hi, rx, max(1, a.cap), a.archived, a.full, ts=post._ts):
            print(line)
    except OSError as e:
        print(f"❌ 接続の失敗: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
