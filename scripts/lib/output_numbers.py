#!/usr/bin/env python3
"""output_numbers.py — 実行出力の数値と追跡済みの記録を照合する共通規則。--selftest。

数値照合の規則の唯一の正本。Claude / Codex の締めの道具から使う。
拾う数値は小数点以下が 2 桁以上か指数表記で、重複を除いて出現順に最大 8 個
(呼び手は result_numbers の k で変更可)。前後が語の文字・点・コロン・slash
なら拾わず、直前の hyphen も除く。時刻・版番号・file 名に埋め込まれた数や
arXiv の番号の形 (4 桁 . 4〜5 桁) は除く。指数は 3 桁まで、小数点の無い
指数表記は 7 字以上なら除く (e を 1 つ含む 16 進の id = commit の短い hash
や読んだ印の鍵を数と読んだ、実測)。これは文字の形の判定であり、
計算結果かどうかを意味で判断しない。整数だけ・小数 1 桁だけは拾わない。

記録を探すのは呼び手が渡す repo の追跡済み作業ツリー。対象の拡張子は
md / tex / txt / out / py / yaml / yml / sh / jl / R / wls / log。
json / csv の data や未追跡 file は探さない。数の単位で (前後が語の文字でない
所だけ) 探し、元の表記、末尾の 0 を落とした形、有効数字 4 桁に丸めた形を照合する。
3 桁まで丸めると無関係な数字に一致した (実測)。記録の意味や出所が同じか、
その記録が commit 済みかまでは確かめない。repo の選定は呼び手が担う。

🔢 は「探した範囲で照合できなかった数値」の候補であって、不在の証明では
ない。別の丸め・別の表記・対象外の file・探索上限により取りこぼす。
git の失敗も一致なしとして扱うため、空の結果は検査の成功を意味しない。
呼び手は探索範囲と候補を示し、記録するか、記録しない理由を人が確かめる。
本 module は記録を変更せず、候補の存在で締めを自動停止させない。
"""
import argparse
import os
import re
import subprocess


def _git(args, cwd):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout
    except Exception:
        return 1, ""


NUMBER_RE = re.compile(r"(?<![\w.:/-])[-+]?\d+\.\d{2,}(?:[eE][-+]?\d{1,3})?(?![\w.:/])"
                       r"|(?<![\w.:/-])[-+]?\d+(?:\.\d+)?[eE][-+]?\d{1,3}(?![\w.:/])")

HEX_ID_MIN_LEN = 7     # git の短い hash の長さ。 小数点の無い指数表記がこの長さ以上なら 16 進の id と見る



ARXIV_ID_RE = re.compile(r"\d{4}\.\d{4,5}")



RECORD_PATHSPECS = ["*.md", "*.tex", "*.txt", "*.out", "*.py", "*.yaml", "*.yml", "*.sh", "*.jl", "*.R", "*.wls", "*.log"]



def result_numbers(out, k=8):
    """共通規則に従う (module 冒頭を参照)。"""
    seen = []
    for m in NUMBER_RE.finditer(out or ""):
        v = m.group(0).lstrip("+")
        if ARXIV_ID_RE.fullmatch(v):
            continue
        if "." not in v and len(v.lstrip("-")) >= HEX_ID_MIN_LEN:
            continue
        if v not in seen:
            seen.append(v)
    return seen[:k]



def _variants(num):
    """共通規則に従う (module 冒頭を参照)。"""
    out = {num}
    if "." in num and "e" not in num.lower():
        out.add(num.rstrip("0").rstrip("."))
    try:
        x = float(num)
    except ValueError:
        return out
    digits = len(re.sub(r"[^0-9]", "", num.lower().split("e")[0]).lstrip("0"))
    for sig in (4,):
        if digits > sig and x != 0:
            out.add(("%." + str(sig) + "g") % x)
    return {v for v in out if v}



def tracked_texts(repo, pathspecs=()):
    """repo の追跡済みの file を 1 本ずつ (path, 作業ツリーの bytes) で返す。 binary (頭に NUL) と読めない file は飛ばす。"""
    rc, out = _git(["ls-files", "-z", "--"] + list(pathspecs), repo)
    for name in (out.split("\0") if rc == 0 else []):
        path = os.path.join(repo, name)
        if not name or os.path.islink(path):
            continue
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if b"\0" not in data[:8000]:
            yield name, data


TOKEN_RE = re.compile(rb"(?<!\w)-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?!\w)")


def recorded_tokens(nums, repos):
    """nums の全部の表記を、 記録を 1 回ずつ読むだけで探し、 在った表記の集合を返す。
    呼び手は全部の出力の数を先に集めて 1 回だけ呼び、 結果を numbers_recorded / _number_fields の found に渡す
    (出力ごと・語ごとに git grep で全 repo を探すと、 10 分でも終わらない session があった = 実測。
    git grep は -e を並べても 1 語ずつ各行に当てるので、 1 回にまとめても速くならない)。"""
    pats = {v.encode() for n in nums for v in _variants(n)}
    found = set()
    for repo in repos if pats else ():
        for _name, data in tracked_texts(repo, RECORD_PATHSPECS):
            got = set(TOKEN_RE.findall(data))
            found |= pats & (got | {t[1:] for t in got if t.startswith(b"-")})
    return {t.decode() for t in found}


def numbers_recorded(nums, repos, found=None):
    """共通規則に従う (module 冒頭を参照)。 found = recorded_tokens の結果 (まとめて探した後に使い回す)。"""
    if not nums or not repos:
        return []
    if found is None:
        found = recorded_tokens(nums, repos)
    return [n for n in nums if any(v in found for v in _variants(n))]



def _number_fields(out, repos, found=None):
    nums = result_numbers(out)
    if not nums:
        return {}
    return {"numbers": nums, "recorded": numbers_recorded(nums, repos, found)}


def selftest():
    import tempfile
    from pathlib import Path

    sample = "w 0.23940 0.5615 at 07:46:54.329Z v2.1.287 file 1401.6700.pdf 7.6e-10"
    assert result_numbers(sample) == ["0.23940", "0.5615", "7.6e-10"]
    assert result_numbers("ids 2102.12032 and 1809.04285, value 0.0785") == ["0.0785"]
    assert result_numbers("+0.5615 0.5615 -0.5615 3 0.2") == ["0.5615", "-0.5615"]
    assert result_numbers(" ".join("0.%02d" % n for n in range(10))) == ["0.%02d" % n for n in range(8)]
    # e を 1 つ含む 16 進の id (長い指数 / 7 字以上の整数の仮数) は数と読まない、 普通の指数表記は拾い続ける
    assert result_numbers("key 9e934033 commit 60056e62 then 6e23 1e-10 2.5E+03 1.23e-100") == [
        "6e23", "1e-10", "2.5E+03", "1.23e-100"]
    assert result_numbers("value 1.5e1234") == []
    with tempfile.TemporaryDirectory() as tmp:
        assert _git(["init", "-q"], tmp)[0] == 0
        Path(tmp, "note.md").write_text("weight = 0.2394; rounded = 0.7895; longer = 0.561512\n", encoding="utf-8")
        Path(tmp, "data.json").write_text('{"value": 0.5615}\n', encoding="utf-8")
        Path(tmp, "data.csv").write_text("value\n0.5615\n", encoding="utf-8")
        Path(tmp, "untracked.md").write_text("0.5615\n", encoding="utf-8")
        assert _git(["add", "note.md", "data.json", "data.csv"], tmp)[0] == 0
        assert numbers_recorded(["0.23940", "0.5615", "0.789456"], [tmp]) == ["0.23940", "0.789456"]
        assert _number_fields(sample, [tmp]) == {
            "numbers": ["0.23940", "0.5615", "7.6e-10"], "recorded": ["0.23940"]}
        assert _number_fields("no result", [tmp]) == {}
        # まとめて 1 回で探しても、 出力ごとに探したときと同じ (符号つきの数が在っても、 符号の無い方を落とさない)
        Path(tmp, "signed.md").write_text("value -0.4242 only\n", encoding="utf-8")
        subprocess.run(["git", "add", "signed.md"], cwd=tmp, check=True)
        both = recorded_tokens(["-0.4242", "0.4242", "0.9191"], [tmp])
        assert numbers_recorded(["0.4242"], [tmp], both) == numbers_recorded(["0.4242"], [tmp]) == ["0.4242"]
        assert numbers_recorded(["0.9191"], [tmp], both) == []
        assert numbers_recorded(["0.5615"], []) == []
    print("selftest: PASS (extraction, cap, rounding, tracked records, excluded data and token boundaries)")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if not args.selftest:
        parser.error("use --selftest; import this module from a report reader")
    raise SystemExit(selftest())

