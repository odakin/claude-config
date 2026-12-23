#!/usr/bin/env python3
"""unattended_stop.py — 無人の書き手が「正しく止めた回」 (関門で書かなかった・push できなかった) と、 同じ仕事に続けて失敗した回を machine-local に記録し、 定期実行の失敗の一覧 (check-cron-health.py) が数える部品。 --selftest 内蔵。

なぜ (実測): 無人の書き手 (定期実行の中で台帳を書く道具) は、 手元が upstream と揃っていない clone では書かずに止まる
(conventions/multi-session-coordination.md#unattended-writer-stale-base)。 止めるのは正しいが、 routine 全体の終了値は 0 のまま
(model がその回を「正常に終えた」 と報告する) で、 定期実行の失敗の一覧は 0 でない終了値と log 末尾の既知の失敗しか見ないので、
6 回続けて止まった間に一度も出なかった。 「止めた = 人が要る」 を失敗の一覧に載せる。

使い方 (書き手の側):
  import unattended_stop as us
  us.mark_stopped("<名前>", "<理由の 1 行>")   # 止めた回。 続いた回数と最初の時刻を数える
  us.clear("<名前>")                            # 書けた回 (関門を通った)。 記録を消す
  us.mark_stopped("<名前>", "<理由>", show_from=2, what="記録に失敗した回", fix="<何をすれば消えるか>")
      # 同じ仕事 (1 通の mail など、 名前に仕事の id を入れる) に失敗した回。 show_from 回続いてから一覧に出す
      # なぜ (実測): 1 通ごとの失敗は「飛ばして次へ」 で routine の終了値は 0 のまま = 同じ理由で何回落ちても一覧に出なかった
読み手 (check-cron-health.py): us.read_all() → [{name, since, last, count, reason, what?, fix?}] (show_from に届かない記録は除く。
  include_quiet=True なら全部 = 書き手が、 片づいた仕事の記録を消すときに読む)
置き場 = ~/.claude/state/unattended-stops/<名前の hash>.json (試験 = CLAUDE_UNATTENDED_STOP_DIR)。 中身は名前・時刻・回数・理由だけ
(path・台帳の中身は書かない = 呼び手が理由に書かない)。
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

STOP_DIR_ENV = "CLAUDE_UNATTENDED_STOP_DIR"


def stop_dir() -> Path:
    return Path(os.environ.get(STOP_DIR_ENV) or (Path.home() / ".claude" / "state" / "unattended-stops"))


def _path(name: str) -> Path:
    return stop_dir() / (hashlib.sha1(name.encode("utf-8")).hexdigest()[:16] + ".json")


def mark_stopped(name: str, reason: str, now: float | None = None, show_from: int = 1, what: str = "", fix: str = "") -> None:
    """止めた回・失敗した回を 1 回足す。 失敗しても黙る (書き手を止めない)。 show_from / what / fix = 冒頭の「使い方」。"""
    now = time.time() if now is None else now
    p = _path(name)
    try:
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        d = {}
    d = {"name": name, "since": int(d.get("since") or now), "last": int(now), "count": int(d.get("count") or 0) + 1,
         "reason": (reason or "")[:300]}
    d.update({k: v for k, v in (("show_from", show_from if show_from > 1 else 0), ("what", what), ("fix", fix)) if v})
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.tmp.{os.getpid()}")
        tmp.write_text(json.dumps(d, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def clear(name: str) -> None:
    try:
        _path(name).unlink()
    except FileNotFoundError:
        pass
    except Exception:
        pass


def read_all(include_quiet: bool = False) -> list[dict]:
    out = []
    try:
        files = sorted(stop_dir().glob("*.json"))
    except Exception:
        return out
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(d, dict) and d.get("name") and isinstance(d.get("last"), (int, float)):
            if include_quiet or int(d.get("count") or 0) >= int(d.get("show_from") or 1):
                out.append(d)
    return sorted(out, key=lambda d: d.get("since") or 0)


def selftest() -> int:
    ok = fail = 0

    def check(cond, label):
        nonlocal ok, fail
        print(("  PASS: " if cond else "  FAIL: ") + label)
        ok, fail = ok + bool(cond), fail + (not cond)

    saved = os.environ.get(STOP_DIR_ENV)
    with tempfile.TemporaryDirectory() as td:
        os.environ[STOP_DIR_ENV] = td
        try:
            check(read_all() == [], "記録が無ければ空")
            mark_stopped("w1", "関門: 遅れ 7", now=1000)
            mark_stopped("w1", "関門: 遅れ 17", now=2000)
            mark_stopped("w2", "push できない", now=1500)
            r = read_all()
            check([d["name"] for d in r] == ["w1", "w2"] and r[0]["count"] == 2 and r[0]["since"] == 1000
                  and r[0]["last"] == 2000 and r[0]["reason"] == "関門: 遅れ 17", f"続いた回数・最初と最後の時刻・最後の理由 ({r})")
            clear("w1")
            check([d["name"] for d in read_all()] == ["w2"], "書けた回で記録を消す")
            clear("never")
            (Path(td) / "broken.json").write_text("{")
            check([d["name"] for d in read_all()] == ["w2"], "壊れた記録は読み飛ばす")
            mark_stopped("job 7", "理由 1", now=3000, show_from=2, what="記録に失敗した回", fix="直せば消える")
            q1 = ([d["name"] for d in read_all()], [d["name"] for d in read_all(include_quiet=True)])
            mark_stopped("job 7", "理由 2", now=4000, show_from=2, what="記録に失敗した回", fix="直せば消える")
            q2 = [d for d in read_all() if d["name"] == "job 7"]
            check(q1 == (["w2"], ["w2", "job 7"]) and len(q2) == 1 and q2[0]["count"] == 2 and q2[0]["reason"] == "理由 2"
                  and q2[0]["what"] == "記録に失敗した回" and q2[0]["since"] == 3000,
                  "show_from=2: 1 回目は一覧に出さず (include_quiet なら読める)、 続けて 2 回目から出す")
        finally:
            if saved is None:
                os.environ.pop(STOP_DIR_ENV, None)
            else:
                os.environ[STOP_DIR_ENV] = saved
    print(f"\n==== RESULT: PASS={ok} FAIL={fail} ====")
    return 0 if fail == 0 else 1


if __name__ == "__main__":  # --selftest
    import sys
    sys.exit(selftest() if "--selftest" in sys.argv[1:] else 2)
