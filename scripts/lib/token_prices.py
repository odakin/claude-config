#!/usr/bin/env python3
"""token_prices.py — the list price of each Claude model by kind of token, and what a response weighs in input-token equivalents (one table, with the day it was read).

Why: the counters (usage-window-report.py, workflow-run-stats.py, model-usage-surge.py) weigh cache reads and writes by
the price ratio. A ratio written into a tool goes stale without a sign: a later model priced cache reads at 1/40 of its
input instead of 1/10, and a count with the old ratio named re-reading as the main cost of windows where it was not
(measured). So the ratios live here, per model, with the page and the day; a model that is not in the table is counted
at the standard ratios and named in the output (`unknown_line`).

To update: read SOURCE, change TABLE and CHECKED together. Prices are US dollars per million tokens. Only the ratios are
used: a model's own input token = 1. ⚠️ How a plan's usage limit counts tokens is not published = a weight is a guide,
and adding the weights of two models adds two different units.
"""
from __future__ import annotations

import re
import sys

SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
CHECKED = "2026-12-26"
KINDS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")
_FABLE_51 = (10, 12.50, 20, 0.25, 50)
_OPUS_45 = (5, 6.25, 10, 0.50, 25)
_OPUS_55 = (4, 5, 8, 0.20, 20)
_SONNET_4 = (3, 3.75, 6, 0.30, 15)
_SONNET_55 = (2, 2.50, 4, 0.10, 10)
TABLE = {
    "fable 5.2": (8, 10, 16, 0.20, 40),
    "fable 5.1": _FABLE_51,
    "fable 5": (10, 12.50, 20, 1, 50),
    "opus 5.6": _OPUS_55,
    "opus 5.5": _OPUS_55,
    "opus 5": _OPUS_45,
    "opus 4.8": _OPUS_45,
    "opus 4.7": _OPUS_45,
    "opus 4.6": _OPUS_45,
    "opus 4.5": _OPUS_45,
    "opus 4.1": (15, 18.75, 30, 1.50, 75),
    "opus 4": (15, 18.75, 30, 1.50, 75),
    "sonnet 5.6": _SONNET_55,
    "sonnet 5.5": _SONNET_55,
    "sonnet 5": (2, 2.50, 4, 0.20, 10),
    "sonnet 4.6": _SONNET_4,
    "sonnet 4.5": _SONNET_4,
    "sonnet 4": _SONNET_4,
    "haiku 5.5": (0.10, 0.125, 0.20, 0.01, 0.50),   # prompts over 100,000 tokens cost five times this, at the same ratios
    "haiku 4.5": (1, 1.25, 2, 0.10, 5),
}
STANDARD = (1.0, 1.25, 2.0, 0.1, 5.0)   # the page's multipliers for "all other models"
_ID = re.compile(r"(fable|mythos|opus|sonnet|haiku)-(\d{1,2})(?!\d)(?:-(\d{1,2})(?!\d))?")


def key(model: str) -> str:
    """'claude-fable-5-2[1m]' -> 'fable 5.2'; '' when the id has no tier and version. Mythos is priced as Fable."""
    m = _ID.search(str(model or ""))
    if not m:
        return ""
    tier = "fable" if m.group(1) == "mythos" else m.group(1)
    return f"{tier} {m.group(2)}" + (f".{int(m.group(3))}" if m.group(3) and int(m.group(3)) else "")


def ratios(model: str) -> tuple[tuple[float, ...], bool]:
    """((input, 5-minute write, 1-hour write, cache read, output) with input = 1, whether the table has the model)."""
    row = TABLE.get(key(model))
    return (tuple(x / row[0] for x in row), True) if row else (STANDARD, False)


def tokens(usage: dict) -> tuple[int, ...]:
    """The five counts of a message.usage. A write without its lifetime counts as a 5-minute one."""
    u = usage or {}
    split = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
    write, hour = int(u.get("cache_creation_input_tokens") or 0), int(split.get("ephemeral_1h_input_tokens") or 0)
    hour = min(hour, write)
    return (int(u.get("input_tokens") or 0), write - hour, hour,
            int(u.get("cache_read_input_tokens") or 0), int(u.get("output_tokens") or 0))


def weight(model: str, counts, override=None) -> float:
    """Input-token equivalents of one response's five counts."""
    return sum(n * r for n, r in zip(counts, override or ratios(model)[0]))


def parse_override(text: str | None):
    """'input,cache_write,cache_read,output' (one write ratio) or five numbers in the order of KINDS -> five ratios."""
    if not text:
        return None
    v = [float(x) for x in text.split(",")]
    if len(v) == 4:
        v = [v[0], v[1], v[1], v[2], v[3]]
    if len(v) != 5:
        raise ValueError("4 つ (input,cache_write,cache_read,output) か 5 つ (" + ",".join(KINDS) + ") の数")
    return tuple(v)


def source_line() -> str:
    return f"比 = 公式の料金表の model ごとの値 ({CHECKED} に確認、 {SOURCE})"


def unknown_line(models) -> str:
    """One warning line for the models the table does not have, or ''."""
    miss = sorted({m for m in models if m and not ratios(m)[1]})
    return (f"⚠️ 料金表に無い model を標準の比 (読み直し 0.1) で数えた: {', '.join(miss)} → "
            f"scripts/lib/token_prices.py の表に足す") if miss else ""


def selftest() -> int:
    fails = 0

    def check(name, got, want):
        nonlocal fails
        ok = got == want
        print(("ok: " if ok else "FAIL: ") + name + ("" if ok else f"  got {got!r}, want {want!r}"))
        fails += not ok

    for mid, want in (("claude-fable-5-2", "fable 5.2"), ("claude-fable-5-2[1m]", "fable 5.2"), ("claude-fable-5", "fable 5"),
                      ("claude-mythos-5-1", "fable 5.1"), ("claude-haiku-4-5-20251001", "haiku 4.5"),
                      ("claude-opus-4-20250514", "opus 4"), ("us.anthropic.claude-opus-5-6", "opus 5.6"),
                      ("claude-3-5-haiku-20241022", ""), ("<synthetic>", ""), (None, "")):
        check(f"key of {mid}", key(mid), want)
    check("a Fable 5.2 cache read is 0.025, a 1-hour write 2", ratios("claude-fable-5-2"), ((1.0, 1.25, 2.0, 0.025, 5.0), True))
    check("an Opus 5.6 cache read is 0.05", ratios("claude-opus-5-6")[0][3], 0.05)
    check("a model outside the table: standard ratios, said so", ratios("claude-fable-9"), (STANDARD, False))
    check("every row: writes 1.25 and 2 times, output 5 times the input",
          [k for k, r in TABLE.items() if [round(r[i] / r[0], 6) for i in (1, 2, 4)] != [1.25, 2.0, 5.0]], [])
    u = {"input_tokens": 1, "cache_creation_input_tokens": 30, "cache_read_input_tokens": 400, "output_tokens": 5,
         "cache_creation": {"ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 20}}
    check("a write is split by its lifetime", tokens(u), (1, 10, 20, 400, 5))
    check("a write without the split is a 5-minute one", tokens({"cache_creation_input_tokens": 7}), (0, 7, 0, 0, 0))
    check("the weight of a response", weight("claude-fable-5-2", tokens(u)), 1 + 12.5 + 40 + 10 + 25)
    check("four override numbers use one write ratio", parse_override("1,1.25,0.1,5"), (1.0, 1.25, 1.25, 0.1, 5.0))
    check("the warning names only the missing model",
          ("claude-fable-9" in unknown_line(["claude-fable-9", "claude-opus-5-6"]), "opus" in unknown_line(["claude-fable-9", "claude-opus-5-6"]),
           unknown_line(["claude-opus-5-6"])), (True, False, ""))
    print("selftest:", "OK" if not fails else f"{fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(selftest())
