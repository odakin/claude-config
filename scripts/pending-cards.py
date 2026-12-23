#!/usr/bin/env python3
"""pending-cards.py — この session が出した card のうち、 押されないまま返事の上に流れたものを取り下げさせ、 本人が答えるまで締めの箱で聞かせる。 まだ流れていない card には点呼の 1 行を書かせる (Stop hook の本体)。 見張りが card を出した依頼を拾い直さないための照会と、 過去の会話記録での流し直しも持つ

正本 = conventions/multi-session-coordination.md#pending-card-rollcall。 述語 = scripts/lib/pending_cards.py (流れたと数える線も)。

使い方:
  --stop              Stop hook の本体 (stdin = hook の payload)。 次のどれかが成り立てば、 直し方を添えて止める (decision=block):
                        - 前の turn に出した押されていない card が流れた = 取り下げ、 結果を読んでから箱で「始めますか？」 と聞く
                          (出し直さない。 同じ turn に 1 回)
                        - 取り下げて答えを待っている仕事があるのに、 今の turn の箱が聞いていない (箱が別件なら、 返事に
                          「🃏 待っている仕事 N 件」 の行が無い)。 知らせで始まった turn でも同じ (同じ turn に 2 回まで)
                        - 本人が「起こして」 と答えた turn なのに、 その仕事が起きていない = 起こす。 断られたら card を出す
                        - 箱がその仕事を聞いた後の本人の言葉が、 起こす・断りのどちらの形でもなく、 聞き直してもいない = 言葉を
                          見せて、 起こす・やめる・聞き直すを選ばせる (1 つの言葉に 1 回だけ。 何もしなければ、 断りと数えて以後聞かない)
                        - まだ流れていない card があるのに、 最終発話に点呼の行 (「🃏 押されていない card N 枚」) が無い (最初の Stop だけ)
                        - 同じ依頼の card が、 押された・直接起こした後も残っている (押すと 2 人目の worker になる) = 取り下げる
                        - 待っている仕事が無いのに、 箱が card を起こすかを聞いている = 箱の問いを外す (同じ turn に 1 回)
                      読めない記録・例外は黙る (fail-open)。
                      取り下げる card の元の入力は env PENDING_CARDS_STATE_DIR (既定 ~/.claude/state/pending-cards) の
                      <session>/<task_id>.json に写す (「起こして」 の turn で、 そのまま start_session に渡す)。
  --session ID        その session の card の一覧・依頼の鎖・押されていない card が名指す掲示板の request id を JSON で出す
                      (見張りが拾い直さない依頼を引く)。 ID = 会話記録の id (頭 8 字以上) か transcript の path。
  --replay PATH       会話記録の turn ごとに、 その時点でそばに在る card・流れた card と理由・答えを待っている仕事・hook が求める
                      ことを並べる (app の記録は、 その turn の終わりまでにできた session だけを押された印に数える)。
  --selftest          合成の会話記録で鳴る形と黙る形を確かめる。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "lib"))
import pending_cards as pc  # noqa: E402

try:
    import transcript_turns as tt  # noqa: E402
except Exception:  # pragma: no cover
    tt = None

RULE = "claude-config/conventions/multi-session-coordination.md#pending-card-rollcall"
MAX_FEEDBACK = 2  # 同じ turn に「箱で聞け」「起こせ」 を出す回数の上限 (止め続けの輪を作らない)
COPY_KEYS = ("initiation", "title", "prompt", "background", "context", "model", "effort", "name", "use_worktree")


def _final_text(entries: list[dict]) -> str:
    if tt is not None:
        return tt.current_turn_final(entries)[0]
    final = ""
    for e in reversed(entries):
        if e.get("type") == "user" and not pc._is_tool_result_row(e):
            break
        if e.get("type") == "assistant":
            for b in pc._blocks(e):
                if isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip():
                    return b["text"]
    return final


def _maybe_check_dismiss_replies() -> None:
    """app の版か返事の読み分けの file が前に確かめた時と違えば、 返事の表の照合 (scripts/check-dismiss-replies.py) を
    背景で起こす (待たない。 外れは digest の ⚙️ の段に出る)。 毎 turn の費用 = Info.plist と 2 file を読むだけ。
    文は app の版で変わり、 読み分けが黙って外れた (実測)。 env PENDING_CARDS_NO_REPLY_CHECK=1 で起こさない (試験)。"""
    if os.environ.get("PENDING_CARDS_NO_REPLY_CHECK"):
        return
    try:
        import importlib.util
        import subprocess
        chk = os.path.join(os.path.dirname(os.path.realpath(__file__)), "check-dismiss-replies.py")
        spec = importlib.util.spec_from_file_location("check_dismiss_replies", chk)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if mod.needs_check():
            subprocess.Popen([sys.executable, chk, "--if-changed"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        pass


def _state_dir() -> str:
    return os.environ.get("PENDING_CARDS_STATE_DIR") or os.path.expanduser("~/.claude/state/pending-cards")


def save_inputs(session: str, cs: list[dict]) -> dict[str, str]:
    """取り下げる card の元の入力を、 「起こして」 の turn でそのまま渡せる形 (initiation = user_asked) で写す。
    → {task_id: path}。 書けなければ空 (理由の文から写しの path を外すだけ)。"""
    out: dict[str, str] = {}
    sid = "".join(ch for ch in (session or "unknown") if ch.isalnum() or ch in "-_")[:64] or "unknown"
    d = os.path.join(_state_dir(), sid)
    for c in cs:
        inp = {k: v for k, v in (c.get("input") or {}).items() if k in COPY_KEYS}
        inp["initiation"] = "user_asked"
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, c["task_id"] + ".json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(inp, fh, ensure_ascii=False, indent=1)
            out[c["task_id"]] = p
        except OSError:
            continue
    return out


def _card_list(cs: list[dict], copies: dict[str, str] | None = None) -> str:
    parts = []
    for c in cs:
        s = f"{c['task_id']} (「{c['name']}」"
        if copies and copies.get(c["task_id"]):
            s += f"、 元の入力の写し = {copies[c['task_id']]}"
        parts.append(s + ")")
    return "、 ".join(parts)


PRESSED = "もう押されて始まっていた card・別の窓が引き受けていた仕事は起こし直さず、 そのことを 1 行だけ返す"


def _decline_text(jobs: list[dict]) -> str:
    return ("本人が断った・先送りしたなら (どんな言い方でも)、 もう聞かない = "
            f"dismiss_task をもう一度出し、 reason に {pc.SKIP_MARK} と書く (「無い」 旨の返事でよい、 以後この仕事は聞かない): "
            f"{_card_list([ch['latest'] for ch in jobs])}")


def reason_answer(jobs: list[dict], entries: list[dict], copies: dict[str, str] | None = None) -> str:
    """箱の問いの後の本人の言葉を、 1 度だけ読ませて選ばせる文。 何もしなければ聞くのをやめる側に倒れる。"""
    said = " / ".join(dict.fromkeys(" ".join(pc._owner_words(entries[ch["answer"]]).split())[:200] for ch in jobs))
    return "\n".join([
        f"{pc.ANSWER_HEAD}: 箱が{'・'.join('「' + ch['name'] + '」' for ch in jobs)}を始めるかを聞いた後の、 本人の言葉 =「{said}」。 "
        "仕事ごとに 1 つ選ぶ (この知らせは 1 回だけ):",
        "- 断り・先送り・「ここでやって」「それは別の窓の仕事では」 など、 この仕事を今は起こさない意味 = 箱で聞かず、 返事に"
        "「〈仕事の名前〉は、 もう聞きません」 の 1 行を書く (何もしなければ、 これを選んだと数えて以後聞かない)。",
        f"- 起こす意味 = {_start_how(jobs, copies)}。 {PRESSED}。",
        f"- この仕事と関係の無い話か、 問い返し (「何のこと？」) = 話に答えてから、 wrap_up を呼び直して聞く: {_box_spec(jobs)} "
        "(一部だけを聞くなら、 件数と名前から外す)。",
        "  " + _busy_box(jobs)])


def _near_text(n: int) -> str:
    """card が返事のそばに在る turn に添える文。 起こすかを聞く場所は点呼の行だけ = 箱で聞かせる文を入れない。"""
    return (f"締めの箱を出すなら、 要約の 1 文目を「押されていない card が {n} 枚あります」 にする。 箱の問いは別件に空け、 "
            "card の件は入れない (card は返事のそばに在り、 押せば始まる)。 "
            f"本人が「起こして」 と言ったら、 まだ押されていない card だけを start_session の proposal_id で起こし、 {PRESSED}。 "
            f"要らないと言ったら、 dismiss_task で取り下げる (reason に {pc.SKIP_MARK})。")


def reason_double() -> str:
    return (f"{pc.DOUBLE_HEAD}: その仕事は、 card が返事のそばに在るか、 もう始まっているか、 本人が断ったか先送りしたかです。 "
            "ここで聞くと、 本人は同じことを 2 回答え、 2 つめの答えは空振りになります。\n"
            "wrap_up を、 この問いとボタンを外して (要約はそのまま) 呼び直す。 別件の問いが在れば、 それを入れてよい。")


def _box_spec(jobs: list[dict]) -> str:
    n = len(jobs)
    # 1 件のときに「1 件とも」 は日本語にならない
    button = "起こして" if n == 1 else f"{n} 件とも起こして"
    return (f"要約の 1 文目 =「待っている仕事が {n} 件あります」、 問い =「{pc.waiting_ask(jobs)}」、 ボタン =「{button}」「あとで」")


def _busy_box(jobs: list[dict]) -> str:
    return ("箱の問いが別件で要る turn なら、 箱はその件のままにし、 返事の終わりに次の 1 行を書く (箱が空いた最初の turn で聞く):\n"
            f"  {pc.waiting_line(jobs)}")


def reason_flow(due: list[tuple[dict, str]], waiting: list[dict]) -> str:
    """流れた card を取り下げ、 結果を読んでから箱で聞かせる文。"""
    chs = [ch for ch, _ in due]
    why = "、 ".join(f"「{ch['name']}」 = {r}" for ch, r in due)
    withdraw = [c for ch in chs for c in pc.to_withdraw(ch)]
    return "\n".join([
        f"{pc.FLOW_HEAD}: 押されていない card が {len(due)} 枚、 返事の上に流れています ({why})。",
        f"1. この応答では dismiss_task だけを出す (並べてよい。 reason は「流れたので {pc.ASK_MARK}」): {_card_list(withdraw)}",
        f"2. 結果を読んでから、 次の応答で wrap_up を呼び直す: {_box_spec(chs + waiting)}。",
        "   - 聞くのは「withdrawn」 が返った仕事だけ (返らなかった分は、 問いの件数と名前から外す)。",
        "   - 押されていた・起動の途中の返事 (「is no longer pending」「is being started right now」、 旧い app では「already started」「has just clicked Start」) が返った仕事は聞かない (本人が押した = worker が起きている)。",
        "   - 「had already left the queue」 (本人が閉じた・新しい card に押し出された、 旧い app では「already dismissed」)・「No pending task」 (app に card が無い)・「already expired」 (app で期限切れ) が返った仕事も聞かない。",
        "   - 「Not withdrawn: … edited …」 (本人が文を編集した) が返った仕事は聞かず、 card の上で押すか閉じるよう本人に頼む。",
        "   取り下げと箱を同じ応答に並べない (結果を読む前に聞くと、 本人がその間に押した仕事をもう一度聞く)。 card は出し直さない。",
        f"   その仕事をもう別の窓に頼んだなら、 reason に {pc.SKIP_MARK} と書いて取り下げ、 聞かない。",
        _busy_box(chs + waiting)])


def _start_how(jobs: list[dict], copies: dict[str, str] | None) -> str:
    gone = [ch["latest"] for ch in jobs if ch["status"] == "waiting"]
    above = [ch["latest"] for ch in jobs if ch["status"] != "waiting"]
    how = []
    if gone:
        how.append(f"元の入力の写しを Read し、 そのまま start_session に渡す (initiation = user_asked) = {_card_list(gone, copies)}")
    if above:
        how.append(f"start_session に proposal_id だけを渡す = {_card_list(above)}")
    return " / ".join(how)


def reason_ask(jobs: list[dict], copies: dict[str, str] | None = None) -> str:
    """答えを待っている仕事を、 この turn の箱で聞かせる文。"""
    return "\n".join([
        f"{pc.ASK_HEAD}: {'・'.join(ch['name'] for ch in jobs)}。 本人が答えるまで (「起こして」・「あとで」・最初の card から 7 日)、 "
        "返事のたびに箱で聞く (箱は次の turn の箱で置き換わる)。",
        _decline_text(jobs) + "。 答えがまだ無いなら、 次のとおり聞く。",
        f"wrap_up を呼び直す: {_box_spec(jobs)}。 本文は出し直さない。",
        _busy_box(jobs),
        f"本人が「起こして」 と答えた turn で: {_start_how(jobs, copies)}。 {PRESSED}。"])


def reason_start(jobs: list[tuple[dict, int]], copies: dict[str, str] | None = None) -> str:
    """本人が「起こして」 と答えたのに、 まだ起きていない仕事を起こさせる文。 (鎖, この turn に断られた回数)"""
    first = [ch for ch, n in jobs if n == 0]
    again = [ch for ch, n in jobs if n]
    out = [f"{pc.START_HEAD}: まだ起きていない仕事が {len(jobs)} 件あります。 この turn では箱で聞き直さない。"]
    if first:
        out.append(f"- {_start_how(first, copies)}。 {PRESSED}。")
    if again:
        out.append("- 起こすのを断られた仕事は、 同じ入力の card を出す (写しの initiation だけを own_initiative に替える) = "
                   f"{_card_list([ch['latest'] for ch in again], copies)}。 card も断られたら、 なぜ起こせないかを 1 行で伝える。")
    return "\n".join(out)


def reason_for(r: dict, copies: dict[str, str] | None = None) -> str:
    """evaluate の結果から、 止める文を組む。"""
    fresh, n = r["fresh"], len(r["fresh"])
    out = []
    if r["start"]:
        out.append(reason_start(r["start"], copies))
    if r["answer"]:
        out.append(reason_answer(r["answer"], r["entries"], copies))
    if r["due"]:
        out.append(reason_flow(r["due"], [ch for ch in r["waiting"] if ch not in r["answer"]]))
    elif r["ask"]:
        out.append(reason_ask(r["ask"], copies))
    if r["second"]:
        out.append(
            "⚠️ 同じ依頼の worker がもう起きているのに、 card が残っています (押すと同じ依頼の 2 人目の worker になる)。 "
            f"dismiss_task で取り下げる (reason は {pc.SKIP_MARK}): {_card_list(r['second'])}")
    if n and r["need_line"]:
        edited = [ch["latest"] for ch in fresh if ch["status"] == "edited"]
        if edited:
            out.append(
                "本人が文を編集した card は取り下げない (その card だけが本人の書いた文で起こせる = app の返事)。 "
                f"返事で、 card の上で Start を押すか、 要らなければ閉じるよう本人に頼む: {_card_list(edited)}")
        out.append("返事の終わりに次の 1 行をそのまま足す (本文は出し直さない。 既に点呼の行があって数が違うだけなら、 この行の数に直す):\n"
                   f"  {pc.rollcall_line(fresh)}\n" + _near_text(n))
    if r["double"]:
        out.append(reason_double())
    out.append(f"正本 = {RULE}")
    return "\n".join(out)


def evaluate(entries: list[dict], now: float | None = None, app_until: float | None = None,
             stop_hook_active: bool = False) -> dict:
    """turn の終わりの判定。 → {active, fresh (まだ流れていない), due (流れた = 取り下げる、 理由つき), waiting (答えを待っている),
    ask (箱で聞かせる), answer (箱の問いの後の本人の言葉を読ませる), start (「起こして」 と答えたのに起きていない、 断られた
    回数つき), second, need_line, double, block, entries}。"""
    now = time.time() if now is None else now
    chs = pc.chains(entries, now=now, app_until=app_until)
    active, waiting = pc.active_chains(chs), pc.waiting_chains(chs)
    res = {"active": active, "fresh": [], "due": [], "waiting": waiting, "ask": [], "answer": [], "start": [], "second": [],
           "need_line": False, "double": False, "block": False, "entries": entries}
    if not chs:
        return res
    names = [ch["name"] for ch in chs]
    start, owners = pc.current_turn_start(entries), pc.owner_rows(entries)

    def told(head: str) -> int:   # この turn に、 この hook が head の段を出した回数
        return len(pc.feedback_rows(entries, head, start))
    # 本人が「起こして」 と答えた turn = 起こすだけで、 聞き直さない
    said = pc.said_start(entries, names, owners)
    held: list[dict] = []
    if said is not None:
        held = [ch for ch in active + waiting if ch["status"] != "edited" and ch["cards"][0]["row"] < said
                and not (ch["status"] == "pending" and ch["latest"]["row"] > said)
                and pc.start_covers(entries, said, ch["cards"], names)]
        if told(pc.START_HEAD) < MAX_FEEDBACK:
            tries = [(ch, pc.refused_tries(entries, ch, said)) for ch in held]
            res["start"] = [(ch, n) for ch, n in tries if n < 2]
    flowed = [(ch, why) for ch in active if ch not in held for why in [pc.flow_reason(entries, ch, now, owners)] if why]
    res["fresh"] = [ch for ch in active if ch not in held and ch not in [f for f, _ in flowed]]
    # 取り下げは同じ turn に 1 回だけ求める。 求めた後も残る card (取り下げが通らない) は、 そのまま箱で聞く
    asked_withdraw = told(pc.FLOW_HEAD) > 0
    res["due"] = [] if asked_withdraw else flowed
    res["answer"] = [ch for ch in waiting if ch["answer"] is not None and ch not in held]
    jobs = [ch for ch in waiting if ch not in held and ch not in res["answer"] and not pc.just_refused(entries, ch, now)]
    jobs += [ch for ch, _ in flowed] if asked_withdraw else []
    ask, final = pc.box_ask(entries), _final_text(entries)
    if jobs:
        busy = bool(ask) and not pc.asks_about(ask, [ch["name"] for ch in jobs])
        ok = (pc.has_rollcall(final, len(jobs), pc.WAITING_MARK, "件") if busy
              else pc.asks_about(ask, [ch["name"] for ch in jobs], every=True))
        if not ok and told(pc.ASK_HEAD) < MAX_FEEDBACK:
            res["ask"] = jobs
    elif not res["due"] and pc.asks_same(ask, names) and not told(pc.DOUBLE_HEAD):
        res["double"] = True
    if not stop_hook_active and final.strip():
        res["second"] = pc.second_worker_cards(chs, now=now)
        res["need_line"] = bool(res["fresh"]) and not pc.has_rollcall(final, len(res["fresh"]))
    res["block"] = any(res[k] for k in ("due", "ask", "answer", "start", "second", "need_line", "double"))
    return res


def stop_main() -> int:
    try:   # 封じた作業場 (盲検の判定の窓) では黙る = conventions/hook-authoring.md#sealed-sandbox-quiet
        import sealed_sandbox
        if sealed_sandbox.quiet():
            return 0
    except ImportError:
        pass
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    _maybe_check_dismiss_replies()
    path = payload.get("transcript_path")
    if not path or not os.path.isfile(path):
        return 0
    try:
        # card を 1 枚も出していない session (ほぼ全部) は JSON を読まずに戻る (毎 turn の費用を文字列の検索 1 回にする)
        with open(path, encoding="utf-8", errors="replace") as fh:
            if "(task_id: task_" not in fh.read():
                return 0
        entries = pc.load_entries(path)
        active_flag = bool(payload.get("stop_hook_active"))
        r = evaluate(entries, stop_hook_active=active_flag)
        if not r["block"]:
            return 0
        session = payload.get("session_id") or os.path.splitext(os.path.basename(path))[0]
        keep = [ch for ch, _ in r["due"]] + [ch for ch, _ in r["start"]] + r["ask"] + r["answer"]
        copies = save_inputs(session, [ch["latest"] for ch in keep])
        reason = reason_for(r, copies)
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    except Exception:
        return 0
    return 0


def session_main(arg: str) -> int:
    path = arg if os.path.isfile(arg) else pc.find_transcript(arg)
    if not path:
        print(json.dumps({"error": "transcript not found", "session": arg}, ensure_ascii=False))
        return 1
    entries = pc.load_entries(path)
    cs = pc.cards(entries)
    chs = pc.chains(entries, cs=cs)
    out = {"transcript": path,
           "cards": [{k: v for k, v in c.items() if k != "input"} for c in cs],
           "chains": [{"key": ch["key"], "name": ch["name"], "status": ch["status"],
                       "cards": [c["task_id"] for c in ch["cards"]]} for ch in chs],
           "active": [ch["latest"]["task_id"] for ch in pc.active_chains(chs)],
           "waiting": [ch["latest"]["task_id"] for ch in pc.waiting_chains(chs)],
           "pending_request_ids": sorted(pc.pending_request_ids(entries))}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def replay_main(path: str) -> int:
    entries = pc.load_entries(path)
    starters = pc.starter_rows(entries)
    owners = set(pc.owner_rows(entries))
    bounds = starters[1:] + [len(entries)]
    n = {k: 0 for k in ("turn", "due", "ask", "block")}
    print("時刻(UTC)  始め    そばの card  流れた (理由)  待っている仕事  求めること")
    for s, end in zip(starters, bounds):
        part = entries[:end]
        # その turn の最後の返事の時刻 = Stop hook が走る時点 (後ろに付く記録の行の時刻は使わない =
        # 返事を読んでから押された card を、 返事の時点で押されていたと数えてしまう)
        said = [pc._ts(e) for e in entries[s:end] if e.get("type") == "assistant"]
        t_end = (max(said) if said else 0.0) or None
        if t_end is None:
            continue
        r = evaluate(part, now=t_end, app_until=t_end)
        if not (r["active"] or r["waiting"] or r["second"] or r["double"]):
            continue
        n["turn"] += 1
        n["due"] += bool(r["due"])
        n["ask"] += bool(r["ask"])
        n["block"] += r["block"]
        ts = (entries[s].get("timestamp") or "")[11:19]
        kind = "本人" if s in owners else "自動"
        want = [w for k, w in (("due", "取り下げて箱で聞く"), ("ask", "箱で聞く"), ("answer", "本人の言葉を読む"), ("start", "起こす"), ("need_line", "点呼の行"),
                               ("double", "箱の問いを外す"), ("second", "2 人目になる card を取り下げる")) if r[k]]
        print(f"{ts}  {kind}    {len(r['fresh'])}  {'・'.join(ch['name'][:12] + ' (' + w + ')' for ch, w in r['due']) or '-'}  "
              f"{'・'.join(ch['name'][:12] for ch in r['waiting']) or '-'}  {'、 '.join(want) or '-'}")
    print(f"card のある turn = {n['turn']} / 取り下げを求める turn = {n['due']} / 箱で聞くよう求める turn = {n['ask']} / 止める turn = {n['block']}")
    return 0


# ---- selftest ---------------------------------------------------------------------------------------------------

def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))


class _T:
    """合成の会話記録を組む。"""

    def __init__(self, t0: float):
        self.t = t0
        self.rows: list[dict] = []
        self.n = 0

    def _tick(self) -> str:
        self.t += 30
        return _iso(self.t)

    def human(self, text: str):
        self.rows.append({"type": "user", "timestamp": self._tick(), "origin": {"kind": "human"},
                          "message": {"role": "user", "content": text}})

    def event(self, text: str = "<task-notification>done</task-notification>"):
        self.rows.append({"type": "user", "timestamp": self._tick(), "origin": {"kind": "task-notification"},
                          "message": {"role": "user", "content": text}})

    def note(self, text: str):
        self.rows.append({"type": "user", "timestamp": self._tick(),
                          "message": {"role": "user", "content": [{"type": "text", "text": text}]}})

    def feedback(self, text: str = "x"):
        self.rows.append({"type": "user", "timestamp": self._tick(), "isMeta": True,
                          "message": {"role": "user", "content": "Stop hook feedback:\n" + text}})

    def tool(self, name: str, inp: dict, result: str, is_error: bool = False, stamp=()):
        """stamp = 結果の行の構造化した値 (mcpMeta._meta.ccdToolStamp.outcome、 None = null)。 既定 () = 載せない。"""
        self.n += 1
        tid = f"toolu_{self.n:04d}"
        self.rows.append({"type": "assistant", "timestamp": self._tick(),
                          "message": {"role": "assistant", "content": [
                              {"type": "tool_use", "id": tid, "name": name, "input": inp}]}})
        res = {"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": result}]}
        if is_error:
            res["is_error"] = True
        row = {"type": "user", "timestamp": self._tick(), "message": {"role": "user", "content": [res]}}
        if stamp != ():
            row["mcpMeta"] = {"_meta": {"ccdToolStamp": {"outcome": stamp}}}
        self.rows.append(row)

    def parallel(self, calls: list[tuple[str, dict, str, bool]]):
        """1 つの応答に並べた呼び出し (tool_use を全部出してから結果が並ぶ)。"""
        ids = []
        for name, inp, _res, _err in calls:
            self.n += 1
            tid = f"toolu_{self.n:04d}"
            ids.append(tid)
            self.rows.append({"type": "assistant", "timestamp": self._tick(),
                              "message": {"role": "assistant", "content": [
                                  {"type": "tool_use", "id": tid, "name": name, "input": inp}]}})
        for tid, (_name, _inp, result, err) in zip(ids, calls):
            res = {"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": result}]}
            if err:
                res["is_error"] = True
            self.rows.append({"type": "user", "timestamp": self._tick(), "message": {"role": "user", "content": [res]}})

    @staticmethod
    def card_input(title: str, request: str | None = None) -> dict:
        prompt = f"You are the board worker for role `role-x`, request `{request}`, spec" if request else "do it"
        return {"initiation": "own_initiative", "title": title, "prompt": prompt, "background": "bg", "context": "fresh",
                "model": "opus", "effort": "xhigh", "name": "x", "use_worktree": False}

    def card(self, task: str, title: str, request: str | None = None):
        self.tool("mcp__ccd_session__start_session", self.card_input(title, request),
                  f'Proposed "{title}" (task_id: {task}). The user sees a card and nothing runs until they start it.')

    def peer(self, text: str):
        self.rows.append({"type": "user", "timestamp": self._tick(), "origin": {"kind": "peer"}, "isMeta": True,
                          "message": {"role": "user", "content": f"Another Claude session sent a message:\n{text}"}})

    def dismiss(self, task: str, started: bool = False, reason: str = ""):
        # 押されていた返事 = 今の app の文 (旧い文 = 「Task … was already started by the user …」 は (b) の形で試す)
        res = (f"Task {task} is no longer pending, so there is nothing to withdraw: it was started in its own session, "
               "or the user sent it to this one, which starts none." if started
               else f"Task {task} withdrawn — the chip is no longer shown to the user.")
        self.tool("mcp__ccd_session__dismiss_task", {"task_id": task, **({"reason": reason} if reason else {})}, res)

    def box(self, ask: str = "", labels: tuple = ()):
        """締めの箱 (wrap_up)。 ask が空 = 問いの無い箱。"""
        inp = {"recap": "押されていない card が 1 枚あります。"}
        if ask:
            inp.update(ask=ask, actions=[{"label": x} for x in labels])
        self.tool("mcp__ccd_turn__wrap_up", inp, "Wrap-up recorded.")

    def say(self, text: str):
        self.rows.append({"type": "assistant", "timestamp": self._tick(),
                          "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}})

    def write(self, d: str) -> str:
        p = os.path.join(d, f"t{len(self.rows)}_{self.n}_{id(self)}.jsonl")
        with open(p, "w", encoding="utf-8") as fh:
            for r in self.rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return p


def _run_stop(path: str, active: bool = False) -> str:
    import io
    import contextlib
    old = sys.stdin
    sys.stdin = io.StringIO(json.dumps({"transcript_path": path, "stop_hook_active": active, "session_id": "selftest"}))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            stop_main()
    finally:
        sys.stdin = old
    return buf.getvalue()


def _reason(out: str) -> str:
    try:
        return json.loads(out)["reason"]
    except Exception:
        return ""


def selftest() -> int:
    fails = 0
    now = time.time()
    os.environ["PENDING_CARDS_NO_REPLY_CHECK"] = "1"   # 試験の Stop から本物の app の照合を起こさない

    def check(name: str, ok: bool):
        nonlocal fails
        print(("ok   " if ok else "FAIL ") + name)
        fails += 0 if ok else 1

    with tempfile.TemporaryDirectory() as d:
        os.environ["CLAUDE_DESKTOP_SESSIONS_DIR"] = os.path.join(d, "app")
        os.makedirs(os.path.join(d, "app", "acct", "env"))
        board = os.path.join(d, "board")
        os.environ["PENDING_CARDS_BOARD_ROOTS"] = board
        os.environ["PENDING_CARDS_STATE_DIR"] = os.path.join(d, "state")
        mark = pc.ROLLCALL_MARK
        R1, R3 = "20990101T000001Z-claude-aaaa01", "20990101T000003Z-claude-aaaa03"

        # ---- 点呼の行 (今の turn に出した card) ----
        t = _T(now - 3600)
        t.event()
        t.card("task_aaa1", "[local推奨] [model: opus xhigh] 検収係の RCA", R1)
        t.say("card を出しました。")
        out = _run_stop(t.write(d))
        rs = _reason(out)
        check("今の turn の card・点呼なし → 止める (点呼の行だけ、 取り下げは無し)",
              '"block"' in out and "1 枚: 検収係の RCA" in rs and pc.FLOW_HEAD not in rs)
        def asks_in_box(text: str) -> bool:   # 箱で起こすかを聞かせる文が在るか
            return "始めますか" in text or "起こしますか" in text or "ボタン =" in text or "ボタン「" in text
        check("card 1 枚の止める文: 起こす方法は「押す」 だけ、 箱で起こすかを聞かせない",
              "1 枚: 検収係の RCA — 押すと始まります\n" in rs and not asks_in_box(rs)
              and "要約の 1 文目を「押されていない card が 1 枚あります」" in rs)
        t2c = _T(now - 3600)
        t2c.event()
        t2c.card("task_two1", "甲の仕事 [opus]", None)
        t2c.card("task_two2", "乙の仕事 [opus]", None)
        t2c.say("card を 2 枚出しました。")
        rs2 = _reason(_run_stop(t2c.write(d)))
        check("card 2 枚の止める文: 「押すか「全部起こして」」 の 1 行だけ、 箱で起こすかを聞かせない",
              "2 枚: 甲の仕事・乙の仕事 — 押すか「全部起こして」 で始まります\n" in rs2 and not asks_in_box(rs2)
              and "要約の 1 文目を「押されていない card が 2 枚あります」" in rs2)
        check("起こす文は、 もう押された card を起こし直さず 1 行だけ返させる", "起こし直さず" in rs and "起こし直さず" in rs2)
        two = [{"name": "甲の仕事"}, {"name": "乙の仕事"}]
        check("点呼の行の検出は文の末尾の言い方に依らない (1 枚の新しい形も 2 枚の形も見つける)",
              pc.has_rollcall(pc.rollcall_line([{"name": "甲の仕事"}]), 1) and pc.has_rollcall(pc.rollcall_line(two), 2)
              and not pc.has_rollcall(pc.rollcall_line(two), 1))
        t.say(f"card を出しました。\n{mark} 1 枚: 検収係の RCA — 押すと始まります")
        check("今の turn の card・点呼あり → 黙る", _run_stop(t.write(d)) == "")
        check("今の turn の card・続きの Stop → 黙る", _run_stop(t.write(d), active=True) == "")

        # ---- 出した直後は聞かない (次の turn でも、 流れるまでは点呼の行だけ) ----
        ask1 = "見張りの直しを始めますか？"
        yes = ("起こして", "あとで")

        def fresh(name: str = "見張りの直し", ago: int = 240, tid: str = "task_frs1", request: str | None = None):
            """ago 秒前に始まった会話で、 card を 1 枚出した turn が終わったところ。"""
            x = _T(now - ago)
            x.event()
            x.card(tid, f"{name} [opus]", request)
            x.say(f"card を出しました。\n{mark} 1 枚: {name} — 押すと始まります")
            return x
        for label, start_turn in (("自動の知らせ", lambda x: x.event()),
                                  ("別の session の message", lambda x: x.peer("検収が済みました"))):
            x = fresh()
            start_turn(x)
            x.say(f"知らせを受けました。\n{mark} 1 枚: 見張りの直し — 押すと始まります")
            check(f"出した直後に{label}で始まった turn → 取り下げさせず、 箱でも聞かせない",
                  _run_stop(x.write(d)) == "" and _run_stop(x.write(d), active=True) == "")
        x = fresh()
        x.feedback("別の hook の差し戻し")
        x.say("追記です。")
        check("出した turn の差し戻しの後の追記 → 聞かせない (続きの Stop)", _run_stop(x.write(d), active=True) == "")
        x = fresh()
        x.box(ask1, yes)
        rs = _reason(_run_stop(x.write(d)))
        check("出した turn の箱で起こすかを聞いた → 箱の問いを外させる", pc.DOUBLE_HEAD in rs and not asks_in_box(rs))
        x.feedback(rs)
        x.say("直しません。")
        check("箱の問いを外す知らせは同じ turn に 1 回だけ", _run_stop(x.write(d), active=True) == "")
        x = fresh()
        x.event()
        x.box("待っている仕事 1 件を始めますか？", yes)
        x.say(f"追記。\n{mark} 1 枚: 見張りの直し")
        check("出した直後の知らせの turn の箱で聞いた → 外させる", pc.DOUBLE_HEAD in _reason(_run_stop(x.write(d))))
        x = fresh()
        x.box("メールの下書きを送ってよいですか？", ("送って", "待って"))
        x.say(f"別件。\n{mark} 1 枚: 見張りの直し")
        check("箱の問いが別件 → 外させない", _run_stop(x.write(d)) == "")
        check("箱の問いの読み分け: card の件を起こすかだけに当たる",
              all(pc.asks_about(q, ["見張りの直し"]) for q in (
                  ask1, "待っている仕事 2 件 (甲・乙) を始めますか？", "待っている card 1 枚を起こしますか？", "甲の worker のカードを押しますか？"))
              and not any(pc.asks_about(q, ["見張りの直し"]) for q in (
                  "甲の worker を起こしますか？", "card の件は、 実装へ進めますか？", "この仕事もカードにして見える窓で起こしますか？",
                  "押されていないカードを、 一番下に出し直す形にしますか？", "見張りの直しは、 どちらの形にしますか？", "")))

        # ---- 流れた card → 取り下げさせ、 結果を読んでから箱で聞かせる ----
        def flowed_turn(x, text: str = "見張りの結果です。"):
            x.event()
            x.say(f"{text}\n{mark} 1 枚: 見張りの直し")
            return _reason(_run_stop(x.write(d)))
        x = fresh(ago=200)
        rs = flowed_turn(x, "あ" * pc.FLOW_CHARS)
        check("出して 3 分たっていない → 量が積もっても、 まだ取り下げさせず、 箱でも聞かせない", rs == "")
        x = fresh(ago=200)
        x.human("ほかの件だけど、 あれどうなった？")
        x.say(f"説明です。\n{mark} 1 枚: 見張りの直し")
        check("出して 3 分たっていない → 本人が別件を話しても、 まだ聞かせない", _run_stop(x.write(d)) == "")
        rs = flowed_turn(fresh(ago=400), "あ" * pc.FLOW_CHARS)
        check("流れた (後の返事の量) → 取り下げさせ、 結果を読んでから箱で聞かせる",
              pc.FLOW_HEAD in rs and "字積もった" in rs and "dismiss_task だけ" in rs and "task_frs1" in rs
              and f"問い =「{ask1}」、 ボタン =「起こして」「あとで」" in rs and "同じ応答に並べない" in rs and "1 件とも" not in rs)
        check("流れたときの文は card を出し直させない", "card は出し直さない" in rs and "own_initiative" not in rs)
        rs = flowed_turn(fresh(ago=3600))
        check("流れた (出してからの時間) → 取り下げさせる", pc.FLOW_HEAD in rs and "分たった" in rs)
        x = fresh(ago=400)
        x.human("ほかの件だけど、 あれどうなった？")
        x.say(f"説明です。\n{mark} 1 枚: 見張りの直し")
        rs = _reason(_run_stop(x.write(d)))
        check("流れた (card の後に本人が話した) → 取り下げさせる", pc.FLOW_HEAD in rs and "本人が話した" in rs)
        x = fresh()
        x.t = now - 60
        x.event()
        x.say("い" * (pc.FLOW_CHARS - 200))
        check("線の手前の量・時間 → まだ聞かない (点呼の行だけ)",
              pc.FLOW_HEAD not in _reason(_run_stop(x.write(d))) and "押すと始まります" in _reason(_run_stop(x.write(d))))
        x = fresh(ago=3600)
        x.say("う" * 6000)
        check("出した turn の中で後ろに長く積もっても、 その turn では聞かない", _run_stop(x.write(d), active=True) == "")

        def asked(request: str | None = R1, reason: str = "流れたので [箱で聞く]"):
            """流れた card を取り下げた会話 (箱はまだ呼んでいない)。"""
            x = fresh(ago=3600, request=request)
            x.feedback(flowed_turn(x))
            x.dismiss("task_frs1", reason=reason)
            return x
        x = asked()
        x.say("取り下げました。")
        px = x.write(d)
        rs = _reason(_run_stop(px, active=True))
        copy = os.path.join(d, "state", "selftest", "task_frs1.json")
        try:
            with open(copy, encoding="utf-8") as fh:
                cp = json.load(fh)
        except (OSError, ValueError):
            cp = {}
        check("取り下げたのに箱で聞いていない → 続きの Stop で聞かせる", pc.ASK_HEAD in rs and f"問い =「{ask1}」" in rs and copy in rs)
        check("元の入力の写し = 「起こして」 の turn でそのまま渡せる形 (user_asked、 題・prompt・背景が元のまま)",
              cp.get("initiation") == "user_asked" and cp.get("title") == "見張りの直し [opus]" and R1 in cp.get("prompt", "")
              and cp.get("background") == "bg")
        check("取り下げて答えを待っている依頼は、 見張りが拾い直さない側", pc.pending_request_ids(pc.load_entries(px)) == {R1})
        x.box(ask1, yes)
        x.say("お待ちしています。")
        check("箱で聞いた → 黙る", _run_stop(x.write(d), active=True) == "" and _run_stop(x.write(d)) == "")
        for n_ev in range(2):
            x.event()
            x.box()
            x.say("知らせだけの turn。")
            rs = _reason(_run_stop(x.write(d)))
            check(f"知らせだけの turn が続く ({n_ev + 1} 回目) → 毎回、 箱で聞かせる", pc.ASK_HEAD in rs and ask1 in rs)
            x.feedback(rs)
            x.box(ask1, yes)
            x.say("聞きました。")
            check(f"知らせだけの turn ({n_ev + 1} 回目) で聞いた後 → 黙る", _run_stop(x.write(d), active=True) == "")
        x.event()
        check("最終発話の無い知らせの turn でも、 箱で聞かせる", pc.ASK_HEAD in _reason(_run_stop(x.write(d))))
        y = asked()
        for _ in range(2):
            y.feedback(f"{pc.ASK_HEAD}: x")
        y.say("聞きません。")
        check("箱で聞かせる知らせは同じ turn に 2 回まで", MAX_FEEDBACK == 2 and _run_stop(y.write(d), active=True) == "")

        # 箱が別件で埋まる → 返事の 1 行、 空いた最初の turn で聞く
        x = asked()
        x.box("図 2 の軸はどちらにしますか？", ("左", "右"))
        x.say("図の件です。")
        rs = _reason(_run_stop(x.write(d), active=True))
        check("箱の問いが別件 → 返事の終わりに待っている仕事の 1 行を書かせる",
              "🃏 待っている仕事 1 件: 見張りの直し — 「起こして」 の一言で始まります" in rs)
        x.say("図の件です。\n🃏 待っている仕事 1 件: 見張りの直し — 「起こして」 の一言で始まります")
        check("箱が別件で、 1 行を書いた → 黙る", _run_stop(x.write(d), active=True) == "")
        x.event()
        x.box()
        x.say("🃏 待っている仕事 1 件: 見張りの直し")
        check("箱が空いた次の turn → 1 行があっても、 箱で聞かせる", pc.ASK_HEAD in _reason(_run_stop(x.write(d))))

        # 複数枚
        x = _T(now - 3600)
        x.event()
        x.card("task_mlt1", "甲の仕事 [opus]", None)
        x.card("task_mlt2", "乙の仕事 [opus]", None)
        x.say(f"{mark} 2 枚: 甲の仕事・乙の仕事")
        x.event()
        x.say("見張り。")
        rs = _reason(_run_stop(x.write(d)))
        ask2 = "待っている仕事 2 件 (甲の仕事・乙の仕事) を始めますか？"
        check("流れた card が 2 枚 → 2 枚とも取り下げさせ、 1 つの問いで聞かせる",
              "task_mlt1" in rs and "task_mlt2" in rs and f"「{ask2}」、 ボタン =「2 件とも起こして」「あとで」" in rs)
        x.feedback(rs)
        x.dismiss("task_mlt1", reason="流れたので [箱で聞く]")
        x.dismiss("task_mlt2", started=True)
        x.box(ask2, ("2 件とも起こして", "あとで"))
        x.say("聞きました。")
        check("2 枚のうち 1 枚が押されていた → 待っているのは 1 件だけ",
              [ch["name"] for ch in pc.waiting_chains(pc.chains(pc.load_entries(x.write(d))))] == ["甲の仕事"])
        y = asked(request=None)
        y.card("task_mlt9", "別の直し [opus]", None)
        y.dismiss("task_mlt9", reason="[箱で聞く]")
        y.box(ask1, yes)
        y.say("1 件だけ聞きました。")
        check("2 件待っているのに 1 件だけ聞く箱 → 2 件とも聞かせる", "別の直し" in _reason(_run_stop(y.write(d), active=True)))
        x.event()
        x.box("甲の仕事を始めますか？", yes)
        x.card("task_mlt3", "丙の仕事 [opus]", None)
        x.say(f"新しい card。\n{mark} 1 枚: 丙の仕事 — 押すと始まります")
        check("待っている仕事 (箱) とそばの card (点呼の行) が混じる → 黙る (1 件ずつ 1 か所)", _run_stop(x.write(d)) == "")
        x.human("起こして")
        x.say("起こします。")
        rs = _reason(_run_stop(x.write(d)))
        check("箱が名前を挙げて聞いた「起こして」 → その仕事だけを起こさせる",
              pc.START_HEAD in rs and "甲の仕事" in rs.split(pc.START_HEAD)[1].split("。 もう押されて")[0]
              and "丙の仕事" not in rs.split(pc.START_HEAD)[1].split("。 もう押されて")[0])
        check("100 字を越える問いは件数だけにする", len(pc.waiting_ask([{"name": "長い名前の仕事" * 6}] * 3)) <= 100
              and len(pc.waiting_ask([{"name": "長" * 200}])) <= 100)

        # ---- 「起こして」 と答えた後 ----
        def answered(word: str = "起こして"):
            x = asked()
            x.box(ask1, yes)
            x.say("始めますか？")
            x.human(word)
            return x
        x = answered()
        x.say("分かりました。")
        rs = _reason(_run_stop(x.write(d)))
        check("「起こして」 と答えたのに起きていない → 起こさせ、 箱で聞き直させない",
              pc.START_HEAD in rs and "task_frs1.json" in rs and "user_asked" in rs and pc.ASK_HEAD not in rs and not asks_in_box(rs))
        x.tool("mcp__ccd_session__start_session", dict(_T.card_input("見張りの直し [opus]", R1), initiation="user_asked"),
               'Started session "見張りの直し [opus]" (session_id: local_5). It runs on its own.')
        x.say("起こしました。")
        check("箱の「起こして」 で起こした turn → 黙る", _run_stop(x.write(d)) == "" and _run_stop(x.write(d), active=True) == "")
        x.event()
        x.box()
        x.say("知らせ。")
        check("箱の「起こして」 の直後の知らせの turn → もう一度聞かせない", _run_stop(x.write(d)) == "")
        x.event()
        x.box(ask1, yes)
        x.say("始めますか？")
        check("起こした仕事を箱がまた聞いた → 外させる", pc.DOUBLE_HEAD in _reason(_run_stop(x.write(d))))
        x = answered()
        x.tool("mcp__ccd_session__start_session", dict(_T.card_input("見張りの直し [opus]", R1), initiation="user_asked"),
               'Started session "見張りの直し [opus]" (session_id: local_5). It runs on its own.')
        x.say("起こしました。")
        x.event()
        x.box("見張りの直しの実装を始めますか？", yes)
        x.say("方針が出ました。")
        check("始まった仕事の名前を含む次の段の問い → 外させない", _run_stop(x.write(d)) == "")
        x = asked()
        x.card("task_oth9", "図の直し [opus]", None)
        x.dismiss("task_oth9", reason="[聞かない]")
        x.box("図の直しの実装を始めますか？", yes)
        x.say("方針が出ました。\n🃏 待っている仕事 1 件: 見張りの直し — 「起こして」 の一言で始まります")
        check("箱が別の仕事の次の段を聞いている → 別件として、 待っている仕事の 1 行で認める", _run_stop(x.write(d), active=True) == "")
        no_card = ("Nothing was proposed. The user is working over Remote Control and may not see a session card, so do not "
                   "mention a card or suggest a session on this turn; carry on with what you were doing.")
        x = answered("1 件とも起こして")
        x.tool("mcp__ccd_session__start_session", dict(_T.card_input("見張りの直し [opus]", R1), initiation="user_asked"),
               "Not started: The user is working over Remote Control, and this turn didn't begin with a message from them.")
        x.say("断られました。")
        rs = _reason(_run_stop(x.write(d)))
        check("起こすのを断られた → 同じ入力の card を出させる", pc.START_HEAD in rs and "own_initiative" in rs)
        x.tool("mcp__ccd_session__start_session", _T.card_input("見張りの直し [opus]", R1), no_card)
        x.say("card も断られました。")
        check("card も断られた → その turn では求め続けない", _run_stop(x.write(d)) == "")
        last = x.t
        x.event()
        x.say("知らせ。")
        es = pc.load_entries(x.write(d))
        check("断られた直後の turn → まだ聞き直さない / 時間がたてば聞く",
              not evaluate(es, now=last + 120)["ask"] and bool(evaluate(es, now=last + pc.FLOW_SECONDS + 120)["ask"]))
        x = fresh()
        x.human("起こして")
        x.say("分かりました。")
        rs = _reason(_run_stop(x.write(d)))
        check("そばの card への「起こして」 (点呼の行への答え) → proposal_id で起こさせ、 取り下げも箱も求めない",
              pc.START_HEAD in rs and "proposal_id" in rs and pc.FLOW_HEAD not in rs and pc.ASK_HEAD not in rs)
        x = answered("あとで")
        x.say("分かりました。")
        check("箱の「あとで」 → 黙る", _run_stop(x.write(d)) == "")
        x.event()
        x.say("知らせ。")
        check("「あとで」 の後の turn → 二度と聞かせない", _run_stop(x.write(d)) == "" and _run_stop(x.write(d), active=True) == "")
        def silent_after(word: str) -> bool:
            y = answered(word)
            y.say("分かりました。")
            first = _run_stop(y.write(d))
            y.event()
            y.box()
            y.say("知らせ。")
            return first == "" and _run_stop(y.write(d)) == "" and _run_stop(y.write(d), active=True) == ""
        no = ["いらない", "やめて", "それはもういい", "あとでいいよ", "明日やる", "見送り", "今はいい", "今は起こさない", "まだ", "不要です。",
              "起こさなくていい", "また今度", "やめとく", "待って"]
        bad = [w for w in no if not silent_after(w)]
        check("箱への断り・先送りの答え → 以後聞かせない" + (f" (外れ: {bad})" if bad else ""), not bad)
        ok_words = ["いいよ", "はい", "図の色を先に直して", "明日のポスターは刷った？", "まだ止まってない？"]
        bad = [w for w in ok_words if silent_after(w)]
        check("断りでない答え → 断りと数えない" + (f" (外れ: {bad})" if bad else ""), not bad)
        def started_by(word: str) -> bool:
            y = answered(word)
            y.say("分かりました。")
            r = _reason(_run_stop(y.write(d)))
            return pc.START_HEAD in r and pc.ASK_HEAD not in r
        bad = [w for w in ("はい", "いいよ", "お願いします", "OK", "進めて", "1 件とも起こして") if not started_by(w)]
        check("箱への承知の答え → 起こさせ、 聞き直させない" + (f" (外れ: {bad})" if bad else ""), not bad)

        # ---- どちらの形でもない言葉 = 1 度だけ読ませ、 聞き直さなければ断りと数える ----
        other = "それは別の窓の仕事じゃない？"

        def read_once(word: str = other, request: str | None = None):
            """箱の問いに、 どちらの形でもない言葉で答え、 読ませる知らせが出た会話と、 その文。"""
            y = asked(request=request)
            y.box(ask1, yes)
            y.say("始めますか？")
            y.human(word)
            y.say("なるほど。")
            r = _reason(_run_stop(y.write(d)))
            y.feedback(r)
            return y, r

        def next_event(y) -> str:
            y.event()
            y.box()
            y.say("知らせ。")
            return _reason(_run_stop(y.write(d)))
        x, rs = read_once()
        check("形に無い言葉 → 言葉を見せて、 やめる・起こす・聞き直すを選ばせる (箱で聞けとは言わない)",
              pc.ANSWER_HEAD in rs and other in rs and "task_frs1.json" in rs and "もう聞きません" in rs
              and f"問い =「{ask1}」" in rs and pc.ASK_HEAD not in rs)
        x.say("見張りの直しは、 もう聞きません。")
        check("読んで、 聞き直さなかった → その turn でも、 後の turn でも聞かせない",
              _run_stop(x.write(d), active=True) == "" and next_event(x) == "" and next_event(x) == "")
        x.event()
        x.box(ask1, yes)
        x.say("始めますか？")
        check("聞くのをやめた仕事を、 後の turn の箱がまた聞いた → 外させる", pc.DOUBLE_HEAD in _reason(_run_stop(x.write(d))))
        x, rs = read_once()
        x.say("もう聞きません。")
        x.event()
        x.card("task_frs2", "見張りの直し [opus]", None)
        x.say("出し直しました。")
        again = _run_stop(x.write(d))
        x.event()
        x.say("う" * 3000)
        check("聞くのをやめた仕事の card を出し直しても、 点呼にも箱にも戻さない (「あとで」 と同じ)", again == "" and next_event(x) == "")
        x, rs = read_once("図の色を先に直して")
        x.box(ask1, yes)
        x.say("直しました。 始めますか？")
        check("読んで、 箱で聞き直した → 黙り、 後の turn でも聞かせ続ける",
              _run_stop(x.write(d), active=True) == "" and pc.ASK_HEAD in next_event(x))
        x, rs = read_once("図の色を先に直して")
        x.box("図 2 の軸はどちらにしますか？", ("左", "右"))
        x.say("直しました。\n🃏 待っている仕事 1 件: 見張りの直し — 「起こして」 の一言で始まります")
        check("読んで、 箱は別件・1 行で名指した → 黙り、 後の turn でも聞かせ続ける",
              _run_stop(x.write(d), active=True) == "" and pc.ASK_HEAD in next_event(x))
        x = answered("図の色を先に直して")
        x.box(ask1, yes)
        x.say("直しました。 始めますか？")
        check("知らせの前に自分で聞き直していた → 読ませない", _run_stop(x.write(d)) == "" and pc.ASK_HEAD in next_event(x))
        x = answered(other)
        rs = next_event(x)
        check("読ませる前に turn が途切れた → 断りと数えず、 次の turn の終わりに読ませる", pc.ANSWER_HEAD in rs and other in rs)
        x, rs = read_once()
        x.human("明日のポスターは刷った？")
        x.say("刷りました。")
        rs = _reason(_run_stop(x.write(d)))
        check("読ませた turn を本人の次の言葉が切った → 新しい言葉で読ませ直す", pc.ANSWER_HEAD in rs and "ポスター" in rs)
        x = asked()
        x.box("図 2 の軸はどちらにしますか？", ("左", "右"))
        x.say("🃏 待っている仕事 1 件: 見張りの直し — 「起こして」 の一言で始まります")
        x.human(other)
        x.say("なるほど。")
        rs = _reason(_run_stop(x.write(d)))
        check("箱が別件を聞いた後の言葉 → この仕事の答えとして読ませない", pc.ANSWER_HEAD not in rs and pc.ASK_HEAD in rs)
        x, rs = read_once(request=R1)
        x.say("もう聞きません。")
        check("聞くのをやめた依頼は、 見張りが拾い直せる側に戻る (黙って消えない)", pc.pending_request_ids(pc.load_entries(x.write(d))) == set())
        x = _T(now - 3600)
        x.event()
        x.card("task_two1", "甲の仕事 [opus]", None)
        x.card("task_two2", "乙の仕事 [opus]", None)
        x.say("出しました。")
        for t in ("task_two1", "task_two2"):
            x.dismiss(t, reason="[箱で聞く]")
        x.box(ask2, ("2 件とも起こして", "あとで"))
        x.say("始めますか？")
        x.human("甲だけ起こして")
        x.tool("mcp__ccd_session__start_session", dict(_T.card_input("甲の仕事 [opus]"), initiation="user_asked"),
               'Started session "甲の仕事 [opus]" (session_id: local_7). It runs on its own.')
        x.say("甲を起こしました。")
        rs = _reason(_run_stop(x.write(d)))
        check("2 件のうち 1 件だけを起こした → 残りの 1 件だけを読ませる",
              pc.ANSWER_HEAD in rs and "「乙の仕事」を始めるか" in rs and "「甲の仕事」" not in rs)

        # ---- 「待っている仕事」 の行への「起こして」 ----
        def lined(word: str, box=("図 2 の軸はどちらにしますか？", ("左", "右"))) -> str:
            """箱は別件、 返事の行が誘った後の本人の言葉に、 道具が返す文。"""
            y = asked()
            y.box(*box)
            y.say("図の件です。\n🃏 待っている仕事 1 件: 見張りの直し — 「起こして」 の一言で始まります")
            y.human(word)
            y.say("分かりました。")
            return _reason(_run_stop(y.write(d)))
        rs = lined("起こして")
        check("箱は別件で、 1 行が誘った「起こして」 → その仕事を起こさせ、 聞き直させない",
              pc.START_HEAD in rs and "task_frs1.json" in rs and pc.ASK_HEAD not in rs)
        bad = [w for w in ("はい", "いらない", "左") if pc.START_HEAD in lined(w) or pc.ASK_HEAD not in lined(w)]
        check("1 行の後の「はい」「いらない」 → 別件への答えのまま" + (f" (外れ: {bad})" if bad else ""), not bad)
        check("箱の問いも「起こしますか」 か、 ボタンの字と同じ「起こして」 → 箱への答えで、 1 行の仕事は起こさせない",
              pc.START_HEAD not in lined("起こして", ("図の窓を起こしますか？", ("はい", "いいえ")))
              and pc.START_HEAD not in lined("起こして", ("図の窓はどうしますか？", ("起こして", "いいえ"))))
        x = asked()
        x.box("図 2 の軸はどちらにしますか？", ("左", "右"))
        x.say("🃏 待っている仕事 1 件: 別の仕事 — 「起こして」 の一言で始まります")
        x.human("起こして")
        x.say("分かりました。")
        check("1 行が名指していない仕事 → 起こさせない", pc.START_HEAD not in _reason(_run_stop(x.write(d))))

        x = asked()
        x.box()
        x.say("知らせ。")
        rs = _reason(_run_stop(x.write(d), active=True))
        check("箱で聞かせる文は、 どんな言い方の断りでも [聞かない] で取り下げ直す手を渡す",
              pc.ASK_HEAD in rs and pc.SKIP_MARK in rs and "どんな言い方でも" in rs and "task_frs1" in rs)
        x.feedback(rs)
        x.tool("mcp__ccd_session__dismiss_task", {"task_id": "task_frs1", "reason": "本人が断った [聞かない]"},
               "Task task_frs1 had already left the queue (dismissed earlier, or displaced by newer suggestions).")
        x.say("もう聞きません。")
        check("[聞かない] で取り下げ直した → 以後聞かせない", _run_stop(x.write(d), active=True) == "")
        x = fresh(ago=400)
        x.human("いらない")
        x.say(f"図 3 は外します。\n{mark} 1 枚: 見張りの直し")
        check("箱が聞いていないときの「いらない」 → card の断りと決めない", pc.FLOW_HEAD in _reason(_run_stop(x.write(d))))
        for w in ("2つとも起こして", "２つとも起こして", "二つとも起こして", "両方とも起こして", "起こしてください"):
            if not pc.START_WORDS.fullmatch(w):
                bad.append(w)
        check("「起こして」 の言い方の幅 (つとも・漢数字・ください)" + (f" (外れ: {bad})" if bad else ""), not bad)
        x = asked()
        x.box("図 2 の軸はどちらにしますか？", ("左", "あとで"))
        x.say("🃏 待っている仕事 1 件: 見張りの直し")
        x.human("あとで")
        x.say("図は後にします。")
        check("別件の問いへの「あとで」 → 待っている仕事の答えにしない", pc.ASK_HEAD in _reason(_run_stop(x.write(d))))

        # ---- 押した直後 ----
        x = fresh(ago=3600, tid="task_prs1")
        x.event()
        x.box()
        x.say("知らせ。")
        px = x.write(d)
        check("押される前の流れた card → 取り下げさせる (対照)", pc.FLOW_HEAD in _reason(_run_stop(px)))
        with open(os.path.join(d, "app", "acct", "env", "local_p1.json"), "w") as fh:
            json.dump({"sessionId": "local_p1", "createdAt": int(now * 1000),
                       "spawnedFrom": {"sessionId": "local_p", "taskId": "task_prs1", "sideSession": True}}, fh)
        check("押した直後の知らせの turn (押された知らせはまだ届いていない) → app の記録を読んで黙る", _run_stop(px) == "")
        x.box(ask1, yes)
        x.say("始めますか？")
        check("押した直後の turn の箱が聞いている → 外させる", pc.DOUBLE_HEAD in _reason(_run_stop(x.write(d), active=True)))
        x = fresh(ago=3600)
        x.feedback(flowed_turn(x))
        x.dismiss("task_frs1", started=True)
        x.say("押されていました。")
        check("取り下げの返事が「押されていた」 → 聞かせない", _run_stop(x.write(d), active=True) == "")

        # ---- 取り下げが通らない・わざと取り下げた・結果を読まずに並べた ----
        x = fresh(ago=3600)
        x.feedback(flowed_turn(x))
        x.tool("mcp__ccd_session__dismiss_task", {"task_id": "task_frs1"}, "Session not found — cannot look up task task_frs1.")
        x.say("取り下げられませんでした。")
        rs = _reason(_run_stop(x.write(d), active=True))
        check("取り下げが通らない card → 取り下げを求め続けず、 箱で聞かせる (起こすのは proposal_id)",
              pc.ASK_HEAD in rs and pc.FLOW_HEAD not in rs and "proposal_id" in rs and "写しを Read" not in rs)
        x = asked(reason="別の窓に頼み直した [聞かない]")
        x.say("別の窓に頼みました。")
        check("わざと取り下げた ([聞かない]) → 聞かせない", _run_stop(x.write(d), active=True) == "" and _run_stop(x.write(d)) == "")
        x = asked(reason="")
        x.say("取り下げました。")
        check("reason の印を書き忘れても、 差し戻しが名指した card なら聞かせる", pc.ASK_HEAD in _reason(_run_stop(x.write(d), active=True)))
        tw = _T(now - 3600)
        tw.event()
        tw.card("task_www1", "[local推奨] 取り下げる", None)
        tw.dismiss("task_www1")
        tw.say("取り下げました。")
        pw = tw.write(d)
        check("差し戻しと関係なく自分で取り下げた card → 黙る (通常の Stop と続きの Stop)",
              _run_stop(pw) == "" and _run_stop(pw, active=True) == "")
        x = fresh(ago=3600, tid="task_drc1")
        x.human("起こして")
        x.tool("mcp__ccd_session__start_session", dict(_T.card_input("見張りの直し [opus]"), initiation="user_asked"),
               'Started session "x" (session_id: local_6).')
        x.say("起こしました。")
        rs = _reason(_run_stop(x.write(d)))
        check("card を残したまま直接起こした → 残った card を取り下げさせる (押すと 2 人目)", "2 人目" in rs and "task_drc1" in rs)

        # guard の無い所で取り下げと作り直しを並べ、 その間に本人が押した (取り下げが already started) → 後の card を取り下げさせる
        tb = _T(now - 3600)
        tb.event()
        tb.card("task_sss1", "[local推奨] 押された形", R3)
        tb.say(f"{mark} 1 枚: 押された形")
        tb.event()
        tb.parallel([("mcp__ccd_session__dismiss_task", {"task_id": "task_sss1"},
                      "Task task_sss1 was already started by the user — it's no longer pending and can't be withdrawn.", False),
                     ("mcp__ccd_session__start_session", _T.card_input("[local推奨] 押された形", R3),
                      'Proposed "[local推奨] 押された形" (task_id: task_sss2). The user sees a card.', False)])
        tb.say("出し直しました。")
        rs = _reason(_run_stop(tb.write(d)))
        check("押された後に出た同じ依頼の card → 取り下げさせ、 箱では聞かせない",
              "2 人目" in rs and "task_sss2" in rs and pc.FLOW_HEAD not in rs and pc.ASK_HEAD not in rs)
        # その 2 枚目を取り下げたら「had already left the queue」 (本人が閉じていた) → もう押せないので取り下げを求め続けない
        tb.feedback(rs)
        tb.tool("mcp__ccd_session__dismiss_task", {"task_id": "task_sss2"},
                "Task task_sss2 had already left the queue (dismissed earlier, or displaced by newer suggestions); "
                "any copy kept for later is being withdrawn too. Do not re-flag it.")
        tb.say("閉じられていました。")
        tb.event()
        tb.say("次の turn。")
        check("2 人目になる card が閉じられていた返事 → 次の turn で取り下げを求めない",
              _run_stop(tb.write(d)) == "")

        # 今の app の文で押されていたと返る (「is no longer pending」) → 押された card
        tn2 = _T(now - 3600)
        tn2.event()
        tn2.card("task_npn1", "[local推奨] 今の文", None)
        tn2.say(f"{mark} 1 枚: 今の文")
        tn2.event()
        tn2.say("見張り。")
        tn2.feedback(_reason(_run_stop(tn2.write(d))))
        tn2.dismiss("task_npn1", started=True)
        tn2.say("押されていました。")
        pn2 = tn2.write(d)
        check("取り下げが今の文の「is no longer pending」 → 押された",
              _run_stop(pn2, active=True) == "" and pc.chains(pc.load_entries(pn2))[0]["status"] == "started")

        # dismiss_task の返事 (app 本体の表の文、 今の版と旧い版)。 期待 = 鎖の状態 / 箱で聞かせるか
        forms = [
            ("already_dismissed (今の文)", "Task {t} had already left the queue (dismissed earlier, or displaced by newer "
             "suggestions); any copy kept for later is being withdrawn too. Do not re-flag it.", "closed"),
            ("expired", "Task {t} already expired unstarted, so it is no longer shown; any copy kept for later is being "
             "withdrawn too. Do not re-propose it.", "expired"),
            ("spawn_in_flight", "Task {t} is being started right now — it can't be withdrawn while the spawn is in "
             "flight. Nothing was changed.", "started"),
            ("withdrawn", "Task {t} withdrawn. The card is no longer shown to the user. Continue your current work.",
             "withdrawn"),
            ("already_started", "Task {t} is no longer pending, so there is nothing to withdraw: the user started it as a new "
             "session, or sent it to this one, which starts none.", "started"),
            ("already_started (旧い文)", "Task {t} was already started by the user — it's no longer pending and can't be "
             "withdrawn.", "started"),
            ("starting", "The user has just clicked Start on task {t}, so it is being launched and was not withdrawn; if that "
             "launch fails, your withdrawal is applied and the card is removed. Do not re-flag it.", "started"),
            ("edited_start", "Not withdrawn: the user edited the message of {t} and has just clicked Start on it, so it is being "
             "launched with what they wrote.", "started"),
            ("already_dismissed", "Task {t} was already dismissed. Nothing was changed.", "closed"),
            ("not_found", "No pending task with id {t}. Possible causes include it never being queued in this session. "
             "Do not re-flag it. Nothing was changed.", "closed"),
            ("edited", "Not withdrawn: the user edited the message of {t}, so only its card starts it, with what they wrote. "
             "Ask them to press Start there, or to dismiss it if they no longer want it.", "edited"),
            ("edited (app 18.35363 の文)", "Not withdrawn: the user edited the message of {t}, so it stays on its card "
             "until they start or dismiss it. Ask them to press Start there, or to dismiss it if they no longer want it; "
             "don't start the task another way or do it here. If you queued a replacement for it, withdraw that one.",
             "edited"),
        ]
        for k, (label, reply, want) in enumerate(forms):
            tid = f"task_form{k}"
            tf = _T(now - 3600)
            tf.event()
            tf.card(tid, f"[local推奨] 返事の形 {k}", None)
            tf.say(f"{mark} 1 枚: 返事の形 {k}")
            tf.event()
            tf.say("見張り。")
            tf.feedback(_reason(_run_stop(tf.write(d))))
            tf.tool("mcp__ccd_session__dismiss_task", {"task_id": tid}, reply.format(t=tid))
            tf.say(f"{mark} 1 枚: 返事の形 {k}")
            pf = tf.write(d)
            st = pc.chains(pc.load_entries(pf))[0]["status"]
            after = _run_stop(pf, active=True)
            tf.event()
            tf.say("次の turn。")
            nxt = _reason(_run_stop(tf.write(d)))
            if want == "withdrawn":
                ok = st == "waiting" and pc.ASK_HEAD in _reason(after) and pc.ASK_HEAD in nxt
            elif want == "edited":
                ok = (st == "edited" and after == "" and pc.FLOW_HEAD not in nxt and pc.ASK_HEAD not in nxt
                      and "編集した" in nxt and "1 枚: 返事の形" in nxt)
            else:
                ok = st == want and after == "" and nxt == ""
            check(f"取り下げの返事「{label}」 → {want}", ok)

        # 構造化した値 (mcpMeta の outcome) を先に読む: 文がどの読み分けにも当たらなくても分かれる。 期限切れだけは文で分ける。
        # 知らない値・値の無い行は文で読む (今までどおり)
        stamps = [
            ("did・知らない文", "did", "Task {t} went away.", "withdrawn"),
            ("not_done・知らない文", "not_done", "Task {t} cannot be pulled back now.", "started"),
            ("no_change・期限切れの文", "no_change", "Task {t} already expired unstarted, so it is no longer shown.", "expired"),
            ("null・知らない文", None, "Task {t} is gone.", "closed"),
            ("知らない値・取り下げの文", "weird", "Task {t} withdrawn — the chip is no longer shown to the user.", "withdrawn"),
        ]
        for k, (label, stamp, reply, want) in enumerate(stamps):
            tid = f"task_stmp{k}"
            ts = _T(now - 3600)
            ts.event()
            ts.card(tid, f"[local推奨] 値の形 {k}", None)
            ts.say(f"{mark} 1 枚: 値の形 {k}")
            ts.tool("mcp__ccd_session__dismiss_task", {"task_id": tid}, reply.format(t=tid), stamp=stamp)
            st = pc.chains(pc.load_entries(ts.write(d)))[0]["status"]
            check(f"取り下げの構造化した値「{label}」 → {want}", st == want)
        check("dismiss_kind: 版の照合が読む 1 つの文の読み分け",
              [pc.dismiss_kind(f.format(t="task_x1")) for _l, f, _w in forms[:3]] == ["closed", "expired", "started"]
              and pc.dismiss_kind("Session not found — cannot look up task task_x1.") == "")
        te = _T(now - 3600)
        te.event()
        te.card("task_edok", "[local推奨] 編集済み", None)
        te.say("x")
        te.event()
        te.say("見張り。")
        te.feedback(_reason(_run_stop(te.write(d))))
        te.tool("mcp__ccd_session__dismiss_task", {"task_id": "task_edok"}, forms[-1][1].format(t="task_edok"))
        te.event()
        te.say(f"card の上で押してください。\n{mark} 1 枚: 編集済み")
        pe = te.write(d)
        check("編集された card は点呼の行があれば黙る (取り下げも箱の問いも求めない)", _run_stop(pe) == "")
        check("編集された card の依頼は見張りが拾い直さない側 (押されていない card と同じ)",
              [c["status"] for c in pc.cards(pc.load_entries(pe))] == ["edited"])

        # 起きた session を本人が消した後: 押された印は起こした側の app の記録に積まれた知らせだけ
        tg = _T(now - 3600)
        tg.event()
        tg.card("task_ghost1", "[local推奨] 消された子", None)
        tg.say(f"{mark} 1 枚: 消された子")
        tg.event()
        tg.say("見張り。")
        pg = tg.write(d)
        check("起こした側の記録に知らせが無い → 取り下げを求める", pc.FLOW_HEAD in _reason(_run_stop(pg)))
        with open(os.path.join(d, "app", "acct", "env", "local_parent.json"), "w") as fh:
            json.dump({"sessionId": "local_parent", "pendingSystemReminder":
                       "<system-reminder>\nThe user started your proposal task_ghost1 (\"x\") as session local_gone.\n"
                       "</system-reminder>"}, fh)
        check("起こした側の記録に積まれた「started your proposal」 → 押された (起きた session が消された後も)", _run_stop(pg) == "")
        check("流し直し (時刻つき) では積まれた知らせを使わない",
              len(evaluate(pc.load_entries(pg), now=now - 3000, app_until=now - 3000)["active"]) == 1)

        # ---- 聞かない形 ----
        # 「あとで」 = その鎖は以後も聞かない・点呼しない。 その後の新しい card だけを数える
        tl = _T(now - 3600)
        tl.event()
        tl.card("task_lll1", "[local推奨] 道具の直し", None)
        tl.say(f"{mark} 1 枚: 道具の直し")
        tl.human("<system-reminder>x</system-reminder>\nあとで")
        tl.say("分かりました。")
        check("本人の「あとで」 → 黙る", _run_stop(tl.write(d)) == "")
        tl.event()
        tl.say("見張り。")
        check("点呼の行への「あとで」 の後の turn → 黙る", _run_stop(tl.write(d)) == "")
        tl.card("task_lll2", "[local推奨] 数式の件", None)
        tl.say("新しい card。")
        rs = _reason(_run_stop(tl.write(d)))
        check("「あとで」 の後の新しい card → その 1 枚だけで点呼", "1 枚: 数式の件" in rs and pc.FLOW_HEAD not in rs)

        # turn の途中に打った「あとで」 (queued_command) も本人の発言
        tq = _T(now - 3600)
        tq.event()
        tq.card("task_qqq1", "[local推奨] 途中の発言", None)
        tq.say(f"{mark} 1 枚: 途中の発言")
        tq.event()
        tq.rows.append({"type": "attachment", "timestamp": _iso(tq.t + 5), "attachment": {
            "type": "queued_command", "origin": {"kind": "human"},
            "prompt": [{"type": "text", "text": "<system-reminder>x</system-reminder>"}, {"type": "text", "text": "あとで"}]}})
        tq.say("了解。")
        check("turn の途中の本人の「あとで」 → 黙る", _run_stop(tq.write(d)) == "")

        # origin が human でも別 session の message の形の「あとで」 は本人の発言にしない
        tc = _T(now - 3600)
        tc.event()
        tc.card("task_ccc1", "[local推奨] 本人でない human", None)
        tc.say(f"{mark} 1 枚: 本人でない human")
        tc.human('<cross-session-message from="local_x" encoded="1">あとで</cross-session-message>')
        tc.say("受けました。")
        check("別 session の message の「あとで」 → 本人の答えにしない", pc.FLOW_HEAD in _reason(_run_stop(tc.write(d))))

        # 7 日: 最初の card から数える (card を出し直しても延びない)
        t7 = _T(now - 8 * 86400)
        t7.event()
        t7.card("task_777a", "[local推奨] 古い依頼", "20990101T000007Z-claude-aaaa07")
        t7.say(f"{mark} 1 枚: 古い依頼")
        t7.t = now - 600
        t7.event()
        t7.dismiss("task_777a")
        t7.card("task_777b", "[local推奨] 古い依頼", "20990101T000007Z-claude-aaaa07")
        t7.say("出し直し。")
        t7.event()
        t7.say("見張り。")
        check("最初の card から 7 日を過ぎた依頼 → 出し直した card が新しくても黙る", _run_stop(t7.write(d)) == "")

        # request id の無い card は仕事の名前で結ぶ
        tn = _T(now - 3600)
        tn.event()
        tn.card("task_nnn1", "[local推奨] 名前だけ", None)
        tn.dismiss("task_nnn1")
        tn.card("task_nnn2", "[worktree推奨] 名前だけ", None)
        chs = pc.chains(pc.load_entries(tn.write(d)))
        check("request id の無い card は題の tag を外した名前で結ぶ", len(chs) == 1 and len(chs[0]["cards"]) == 2)

        # ---- 押された・片付いた ----
        t2 = _T(now - 3600)
        t2.event()
        t2.card("task_bbb1", "[local推奨] 返事の記録", None)
        t2.say("card を出しました。")
        t2.note("<system-reminder>\nThe user started your proposal task_bbb1 (\"x\") as session local_1.\n</system-reminder>")
        t2.say("押されました。")
        check("「started your proposal」 の知らせ → 黙る", _run_stop(t2.write(d)) == "")

        t3 = _T(now - 3600)
        t3.event()
        t3.card("task_ddd1", "[local推奨] 返事の記録", None)
        t3.human("起こして")
        t3.tool("mcp__ccd_session__start_session", {"proposal_id": "task_ddd1"}, 'Started session "x" (session_id: local_2).')
        t3.say("起こしました。")
        check("proposal_id で起こした → 黙る", _run_stop(t3.write(d)) == "")

        t4 = _T(now - 3600)
        t4.event()
        t4.card("task_eee1", "[local推奨] 検収係", None)
        t4.say("card を出しました。")
        t4.event()
        t4.say("見張り。")
        p4 = t4.write(d)
        with open(os.path.join(d, "app", "acct", "env", "local_9.json"), "w") as fh:
            json.dump({"sessionId": "local_9", "createdAt": int(now * 1000),
                       "spawnedFrom": {"sessionId": "local_p", "taskId": "task_eee1", "sideSession": True}}, fh)
        check("app の記録の spawnedFrom.taskId → 黙る", _run_stop(p4) == "")
        r = evaluate(pc.load_entries(p4), now=now - 3000, app_until=now - 3000)
        check("流し直しでは、 その turn の後にできた記録は数えない", len(r["active"]) == 1)

        tb2 = _T(now - 3600)
        tb2.event()
        tb2.card("task_jjj1", "[local推奨] 別の窓が引き受けた", "20990101T000009Z-claude-aaaa09")
        tb2.say("card を出しました。")
        pb = tb2.write(d)
        th = os.path.join(board, "events", "proj", "2099-01-01-x")
        os.makedirs(th)

        def ev(eid: str, kind: str, at: float):
            with open(os.path.join(th, f"{eid[:16]}--{eid}.json"), "w") as fh:
                json.dump({"event_id": eid, "kind": kind, "request_id": "20990101T000009Z-claude-aaaa09",
                           "created_at": _iso(at)}, fh)
        with open(os.path.join(th, "20990101T000009Z--20990101T000009Z-claude-aaaa09.json"), "w") as fh:
            json.dump({"event_id": "20990101T000009Z-claude-aaaa09", "kind": "request"}, fh)
        check("掲示板に引き受けが無い → 止める", '"block"' in _run_stop(pb))
        ev("20990101T000010Z-claude-bbbb10", "claim", now - 60)
        check("掲示板で引き受け済み → 黙る", _run_stop(pb) == "")
        tw2 = _T(now - 3600)
        tw2.event()
        tw2.card("task_jjj2", "別の窓が引き受けた [opus]", "20990101T000009Z-claude-aaaa09")
        tw2.dismiss("task_jjj2", reason="流れたので [箱で聞く]")
        tw2.say("取り下げました。")
        pw2 = tw2.write(d)
        check("取り下げた後に別の窓が掲示板で引き受けた → 聞かせない", _run_stop(pw2) == "" and _run_stop(pw2, active=True) == "")
        ev("20990101T000011Z-claude-bbbb11", "release", now - 30)
        check("引き受けの後の release → また止める", '"block"' in _run_stop(pb))
        check("取り下げた仕事も、 引き受けの後の release → また箱で聞かせる", pc.ASK_HEAD in _reason(_run_stop(pw2)))

        # ---- 掲示板の request id (見張りが拾い直さない依頼) ----
        check("押されていない card の request id を引く / わざと取り下げた依頼は引かない",
              pc.pending_request_ids(pc.load_entries(fresh(request=R1).write(d))) == {R1}
              and pc.pending_request_ids(pc.load_entries(asked(reason="[聞かない]").write(d))) == set())

        # ---- その他の黙る形 ----
        t8 = _T(now - 3600)
        t8.event()
        t8.card("task_hhh1", "[local推奨] 空", None)
        check("最終発話の無い turn → 黙る", _run_stop(t8.write(d)) == "")
        t9 = _T(now - 3600)
        t9.event()
        t9.card("task_iii1", "[local推奨] 差し戻し", None)
        t9.say("card を出しました。")
        t9.feedback("別の hook の差し戻し")
        t9.say("追記です。")
        check("別の hook の差し戻しの後の追記 → 差し戻しは turn を始めない (点呼が無ければ止める)", '"block"' in _run_stop(t9.write(d)))

    print(f"{'PASS' if fails == 0 else 'FAIL'} ({fails} fail)")
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--stop":
        return stop_main()
    if argv[0] == "--session" and len(argv) > 1:
        return session_main(argv[1])
    if argv[0] == "--replay" and len(argv) > 1:
        return replay_main(argv[1])
    if argv[0] == "--selftest":
        return selftest()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
