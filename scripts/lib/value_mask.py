#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""value_mask.py — 道具の出力に出た本人・他人の値 (電話・口座・生年月日・パスワード・旅券番号など) だけを `‹伏せた値: 種類›` に置き換える共通部品 (値は出さない。 python3 value_mask.py --selftest)

使う側 = hooks/value-index-output-nudge.py (tool の出力が窓に届く前に差し替える) / scripts/search-agent-transcripts.py (会話記録の検索の出力) /
scripts/check-value-index.py (伏せた文を file に書き戻した差分を commit で止める)。
規則 = conventions/confidential-repo-boundary.md#decrypted-echo。

伏せる値は 2 種類:
  索引   = 個人層の value-index.txt が指す、 暗号化 file の節の値 (照合の正本 = check-value-index.py の Matcher)。 書式の揺れも、
           改行で折れた住所も拾う。
  見出し = 索引に無いが、 見出しの語と形で値と分かるもの (下の shape_spans)。 誰の値かは問わない。
見分けられないもの (伏せない) = 途中で切れた値 (下 4 桁・欄ごとに分けた電話)・見出しから離れた値・氏名・学籍番号・画像の中の字。

OS: macOS / Linux / Windows (標準 library だけ)。
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPEN, CLOSE = "‹伏せた値: ", "›"
# 伏せた印。 説明が「…」 だけのもの (= この印を説明する文書の書き方) は印と数えない
MARK_RE = re.compile(re.escape(OPEN) + r"(?!…›)[^›\n]{1,80}" + CLOSE)


def mark(label: str) -> str:
    return OPEN + re.sub(r"[‹›\n]", " ", label).strip()[:60] + CLOSE


# ---- 個人層と索引 --------------------------------------------------------------------------------------
def personal_layer():
    """lib/find-personal-layer.sh と同じ規則 (env が優先、 無ければ作業ルートの直下で印のある dir が 1 つだけのとき)。"""
    env = os.environ.get("CLAUDE_PERSONAL_LAYER")
    if env == "none":
        return None
    root = HERE.parent.parent.parent
    try:
        cands = [Path(env)] if env else [root / d for d in sorted(os.listdir(root))]
    except OSError:
        return None
    found = [d for d in cands if (d / ".claude-personal-layer").is_file() and (d / "CLAUDE.md").is_file()]
    return found[0] if len(found) == 1 else None


def load_engine(path=None):
    spec = importlib.util.spec_from_file_location("check_value_index", str(path or HERE.parent / "check-value-index.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_value_index"] = mod
    spec.loader.exec_module(mod)
    return mod


def load_matcher(engine_path=None):
    """個人層の索引の Matcher。 個人層・設定・索引が無い / 読めない (鍵の無い機械) なら None。"""
    layer = personal_layer()
    config = layer / "value-index.txt" if layer else None
    if not config or not config.is_file():
        return None
    eng = load_engine(engine_path)
    entries, _unreadable = eng.read_index(config)
    return eng.Matcher(entries) if entries else None


# ---- 索引の値 ----------------------------------------------------------------------------------------
def _normal_map(text: str, squash: bool):
    """(1 字ずつ NFKC にした文字列, その各字の元の位置)。 squash = 空白を捨てて casefold (索引の text の比べ方)。"""
    out, pos = [], []
    for i, ch in enumerate(text):
        n = ch if ch < "\x80" else unicodedata.normalize("NFKC", ch)
        if squash:
            n = "".join(c for c in n if not c.isspace()).casefold()
        out.append(n)
        pos.extend([i] * len(n))
    return "".join(out), pos


def index_spans(text: str, matcher):
    """[(始, 終, 説明)] = 元の文字列の中の、 索引の値の位置。"""
    spans = []
    norm = unicodedata.normalize("NFKC", text)
    hits = [(p, lb) for p, lb in matcher.patterns if p.search(norm)]
    if hits:
        flat, pos = _normal_map(text, False)
        for p, lb in hits:
            found = [m for m in p.finditer(flat) if m.end() > m.start()]
            spans += [(pos[m.start()], pos[m.end() - 1] + 1, lb) for m in found]
            # 同じ文字列で一度見つかった値は、 長い語の中 (file 名など) の分も伏せる。 照合の式は語の境で切るので拾わない
            for v in {m.group(0) for m in found if len(m.group(0)) >= 5}:
                spans += [(pos[m.start()], pos[m.end() - 1] + 1, lb) for m in re.finditer(re.escape(v), flat, re.I)]
    sq = re.sub(r"\s+", "", norm).casefold()
    hits = [(t, lb) for t, lb in matcher.texts if t in sq]
    if hits:
        flat, pos = _normal_map(text, True)
        for t, lb in hits:
            i = flat.find(t)
            while i >= 0:
                spans.append((pos[i], pos[i + len(t) - 1] + 1, lb))
                i = flat.find(t, i + len(t))
    return spans


def _label(raw: str) -> str:
    """索引の行の説明 (`digits — 本人の携帯`) から、 比べ方の語と線を外す。"""
    s = re.sub(r"^(?:digits|date|text)\b[\s—–\-:]*", "", raw).strip()
    return (s[1:-1] if s[:1] in "(（" and s[-1:] in ")）" else s) or raw


# ---- 見出しと形で分かる値 ------------------------------------------------------------------------------
# 見出しと値の間 = 注記の括弧 1 つ・区切り・改行 1 つ (値を次の行に書く形も実測) と、 どの切れ目にも入る md の飾り・引用符
_DECO = r"[*_`\"'「」『』]{0,4}"
_GAP = (_DECO + r"[ \t　]*(?:[(（][^)）\n]{0,40}[)）])?" + _DECO + r"[ \t　]*(?:[:：=＝は]|\||\t|\n)[ \t　|:：]*\n?[ \t　>|]*"
        + _DECO + r"[ \t　]*")
# 小文字の pw は code の変数 (頁の幅など) なので見ない。 「パスワ-ド」 = 全角を半角に直した後の長音
_PW_HEAD = r"(?:仮?パスワ[ー\-]ド|暗証番号|\bpass(?:word|code|phrase)\b|\b(?-i:PW)\b)"
# 値の側: 空白の無い ASCII の 1 語。 数字か記号と英字が混ざる 6 字以上か、 数字だけの 4 字以上
_PW_CH = r"A-Za-z0-9!#%&*+\-./?@^_~"
_PW_VALUE = (r"(?P<v>(?=[" + _PW_CH + r"]*[0-9])(?=[" + _PW_CH + r"]*[A-Za-z])[" + _PW_CH + r"]{6,64}|[0-9]{4,12}(?![ ]*[\t:|]))"
             # 数字だけの後ろに tab・コロン = 検索の出力の行番号 / 後ろに括弧 = 関数の呼び出し (どちらも値でない)
             r"(?![" + _PW_CH + r"(\[{$<])")
_PW = re.compile(_PW_HEAD + _GAP + _PW_VALUE, re.I)
_LOGIN = re.compile(r"(?:ログイン|ユ[ー\-]ザ[ー\-]?|申請者|利用者|\blog-?in|\buser)[ \t　_-]*(?:ID|ＩＤ|名|name)" + _GAP
                    + r"(?P<v>[A-Za-z0-9@._\-]{4,64})(?![A-Za-z0-9@._\-(\[{$<])", re.I)
# 日本語の「ログイン ID」 と、 会員番号・職員番号は、 数字を含む 5 字以上の語なら単独でも値 (user_id は番号の列で多すぎるので見ない)
_ID_VALUE = r"(?P<v>(?=[A-Za-z0-9@._\-]*[0-9])[A-Za-z0-9@._\-]{5,64})(?![A-Za-z0-9@_\-(\[{$<])"
_LOGIN_HEAD = r"(?:ログイン[ \t]?ID|\blog-?in ID\b)"
_LOGIN_ID = re.compile(_LOGIN_HEAD + _GAP + _ID_VALUE, re.I)
_LOGIN_ID_WORD = re.compile(_LOGIN_HEAD + r"[ \t]*[:：=＝][ \t]*\**`(?P<v>[A-Za-z0-9@._\-]{4,64})`", re.I)   # 数字の無い ID は ` で囲んだ形だけ
_MEMBER = re.compile(r"(?:会員番号|会員[ \t]?(?:ID|No\.?)|\bmember(?:ship)?[ \t](?:no\.?|number|ID)(?![a-z]))" + _GAP + _ID_VALUE, re.I)
_STAFF = re.compile(r"(?:職員番号|社員番号|従業員番号)" + _GAP + r"(?P<v>[A-Za-z]?[0-9]{5,8})(?![A-Za-z0-9])")
# 鍵 = 名前に TOKEN などの付く環境変数の値 (path と、 ほかの変数・command の埋め込みは値でない) と、 発行元の決まった頭を持つもの
_ENV_SECRET = re.compile(r"\b[A-Z][A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY)(?![A-Z0-9_]*(?:PATH|FILE|DIR|URL|NAME|TTL|LIMIT|COUNT|MAX))"
                         r"[A-Z0-9_]*[ \t]*[=:][ \t]*[\"']?(?P<v>(?=[A-Za-z0-9_\-.+=]*[0-9])(?=[A-Za-z0-9_\-.+=]*[A-Za-z])[A-Za-z0-9_\-.+=]{16,})"
                         r"(?![A-Za-z0-9_\-.+=/(\[{$<])")
_KEY = re.compile(r"(?<![A-Za-z0-9])(?P<v>sk-ant-[A-Za-z0-9_\-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"
                  r"|xox[a-z]-[A-Za-z0-9\-]{20,}|AIza[A-Za-z0-9_\-]{30,}|ya29\.[A-Za-z0-9_\-]{20,}|GOCSPX-[A-Za-z0-9_\-]{20,})")
_PASSPORT_WORD = re.compile(r"passport|旅券|パスポート", re.I)
_PASSPORT_NO = re.compile(r"(?<![A-Za-z0-9])(?P<v>[A-Z]{1,2}[0-9]{7})(?![A-Za-z0-9])")
_MRZ = re.compile(r"(?m)(?<![A-Z0-9<])(?P<v>(?=[A-Z0-9<]*<<)P[A-Z<][A-Z]{3}[A-Z<]{39}|[A-Z0-9<]{9}[0-9][A-Z<]{3}[0-9]{7}[MFX<][0-9]{7}[A-Z0-9<]{14}[0-9<][0-9])(?![A-Z0-9<])")
_ACCOUNT = re.compile(r"(?:口座番号[^0-9０-９\n]{0,12}\n?[^0-9０-９\n]{0,8}"
                      r"|(?:普通|当座)(?:預金|口座)?[ \t　:：|)）]{0,4}\n?[ \t　]*(?:No\.?|番号)?[ \t　:：]{0,2})"
                      r"(?P<v>[0-9０-９]{7})(?![0-9０-９A-Za-z])")
# ゆうちょの記号 (1 で始まる 5 桁) と番号 (口座番号の後ろに 1 が付く)。 「記号番号 1xxxx-xxxxxxx1」 も、 見出しと値が別の行の表も
_YUCHO = re.compile(r"記号[^0-9]{0,24}(?P<k>1[0-9]{4})(?![0-9])[^0-9]{0,40}(?:[0-9]-)?(?P<v>[0-9]{5,8})(?![0-9])")
_BRANCH = re.compile(r"(?:店番号?|支店番号|支店コード)[^0-9\n]{0,12}\n?[^0-9\n]{0,8}(?P<v>[0-9]{3})(?![0-9])")
_MYNUMBER = re.compile(r"(?:マイナンバ[ー\-]|個人番号)[^0-9\n]{0,16}\n?[^0-9\n]{0,8}(?P<v>[0-9]{4}[ \-]?[0-9]{4}[ \-]?[0-9]{4})(?![0-9])")
_DOB = re.compile(r"(?:生年月日|date\s+of\s+birth|birth\s*date|\bDOB\b)[^0-9\n]{0,24}\n?[^0-9\n]{0,12}"
                  r"(?P<v>(?:19|20)[0-9]{2}[ ]?[-/.年][ ]?[0-9]{1,2}[ ]?[-/.月][ ]?[0-9]{1,2}(?:[ ]?日)?"
                  r"|[0-9]{1,2}[ \-/.](?:[0-9]{1,2}|[A-Za-z]{3,9})[ \-/.,]{1,2}(?:19|20)[0-9]{2}"
                  r"|(?:19|20)[0-9]{6}|(?:令和|平成|昭和)[ ]?[0-9元]{1,2}年[ ]?[0-9]{1,2}月[ ]?[0-9]{1,2}日)", re.I)
_MOBILE = re.compile(r"(?<![0-9\-])(?P<v>(?:0[789]0|\+81[ \-]?(?:\(0\))?[789]0)[ \-‐－][0-9]{4}[ \-‐－][0-9]{4})(?![0-9\-])")
_FAKE_MOBILE = re.compile(r"0000")   # 例示に使う架空の番号 (090-0000-…) は値でない


# 全角の英数字・記号 → 半角 (1 字ずつ = 長さが変わらないので、 位置は元の文字列のまま使える)
_HALF = {**{0xFF01 + i: 0x21 + i for i in range(94)}, 0x3000: 0x20, 0x30FC: 0x2D, 0x2212: 0x2D, 0x2010: 0x2D}


_REPEAT = {"パスワード", "ログイン ID", "会員番号", "職員番号", "旅券番号"}


def shape_spans(text: str):
    spans = []
    text = text.translate(_HALF)

    def add(rx, label, ok=None):
        for m in rx.finditer(text):
            if ok is None or ok(m.group("v")):
                spans.append((m.start("v"), m.end("v"), label))

    before = len(spans)
    add(_PW, "パスワード")
    if len(spans) > before:   # ログイン ID はパスワードと並ぶときだけ (ID だけなら公開の語のことが多い)
        add(_LOGIN, "ログイン ID")
    if _PASSPORT_WORD.search(text):
        add(_PASSPORT_NO, "旅券番号")
    add(_MRZ, "旅券の下端の行")
    accounts = [text[m.start("v"):m.end("v")] for m in _ACCOUNT.finditer(text)]
    add(_ACCOUNT, "口座番号")
    for m in _YUCHO.finditer(text):
        spans += [(m.start("k"), m.end("k"), "口座の記号"), (m.start("v"), m.end("v"), "口座番号")]
        accounts.append(m.group("v")[:-1] if len(m.group("v")) == 8 else m.group("v"))
    if accounts:   # 店番は口座番号と並ぶときだけ (3 桁だけでは値にならない)
        add(_BRANCH, "口座の店番")
    add(_LOGIN_ID, "ログイン ID")
    add(_LOGIN_ID_WORD, "ログイン ID")
    add(_MEMBER, "会員番号")
    add(_STAFF, "職員番号")
    add(_ENV_SECRET, "鍵")
    add(_KEY, "鍵")
    # 見出しで分かった値が、 同じ文字列の別の所に見出しなしで出る分 (表の欄・控え。 数字を含む 6 字以上だけ)
    for v, lb in {(text[s:e], lb) for s, e, lb in spans if lb in _REPEAT}:
        if len(v) >= 6 and re.search(r"[0-9]", v):
            spans += [(m.start(), m.end(), lb) for m in
                      re.finditer(r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])", text)]
    # 口座番号は、 後ろに 1 の付いた形 (ゆうちょの番号) も
    for v in {a for a in accounts if len(a) >= 6}:
        spans += [(m.start(), m.end(), "口座番号") for m in re.finditer(r"(?<![0-9])" + v + r"1?(?![0-9])", text)]
    add(_MYNUMBER, "マイナンバー")
    add(_DOB, "生年月日")
    add(_MOBILE, "携帯の番号", lambda v: not _FAKE_MOBILE.search(v))
    return spans


# ---- 置き換え ----------------------------------------------------------------------------------------
def mask(text: str, matcher=None, shapes: bool = True):
    """(伏せた文字列, [説明])。 重なる位置は、 索引の説明を優先して 1 つにまとめる。"""
    if not text:
        return text, []
    spans = [(s, e, _label(lb), 0) for s, e, lb in (index_spans(text, matcher) if matcher else [])]
    if shapes:
        spans += [(s, e, lb, 1) for s, e, lb in shape_spans(text)]
    if not spans:
        return text, []
    spans.sort(key=lambda x: (x[0], x[3], -x[1]))
    merged = []
    for s, e, lb, rank in spans:
        if merged and s < merged[-1][1]:
            p = merged[-1]
            merged[-1] = (p[0], max(p[1], e), lb if rank < p[3] else p[2], min(rank, p[3]))
        else:
            merged.append((s, e, lb, rank))
    out, last, labels = [], 0, []
    for s, e, lb, _ in merged:
        out += [text[last:s], mark(lb)]
        last = e
        if lb not in labels:
            labels.append(lb)
    out.append(text[last:])
    return "".join(out), labels


def output_masker(show_values: bool = False):
    """自分の出力を伏せてから出す道具のための 1 引数の関数 (show_values = そのまま返す)。 索引は 1 回だけ読む。"""
    if show_values:
        return lambda text: text
    matcher = load_matcher()
    return lambda text: mask(text, matcher)[0]


def mask_tree(obj, matcher=None, shapes: bool = True):
    """tool の結果 (文字列・list・dict の入れ子) の文字列だけを伏せる。 形 (key・型) は変えない。 画像の塊は見ない。"""
    labels = []

    def walk(o):
        if isinstance(o, str):
            new, lbs = mask(o, matcher, shapes)
            labels.extend(x for x in lbs if x not in labels)
            return new
        if isinstance(o, list):
            return [walk(x) for x in o]
        if isinstance(o, dict):
            if o.get("type") in ("image", "pdf") or o.get("isImage") is True:
                return o
            return {k: (v if k in ("filePath", "type", "persistedOutputPath") else walk(v)) for k, v in o.items()}
        return o

    return walk(obj), labels


# ---- 自己試験 (値はすべて架空) ------------------------------------------------------------------------
def selftest() -> int:
    ok = True

    def expect(label, cond):
        nonlocal ok
        print(("  ✅ " if cond else "  ❌ ") + label)
        ok = ok and bool(cond)

    eng = load_engine()
    m = eng.Matcher([("digits", "090-1111-1234", "— 見本の携帯"), ("digits", "7654321", "— 見本の口座"),
                     ("date", "1971-02-03", "— 見本の生年月日"),
                     ("text", "架空県架空市試験町9丁目8番7号", "— 見本の住所"), ("text", "98-7a", "— 見本の会員番号")])
    got, lbs = mask("連絡先 ０９０ー１１１１ー１２３４ です\n次の行", m)
    expect("索引: 全角・区切りの揺れでも値だけを置き換え、 前後の文は残る",
           got == "連絡先 ‹伏せた値: 見本の携帯› です\n次の行" and lbs == ["見本の携帯"])
    got, _ = mask("住所 架空県 架空市\n  試験町９丁目8番7号 (自宅)", m)
    expect("索引: 改行で折れた住所を 1 つにまとめて伏せる", got == "住所 ‹伏せた値: 見本の住所› (自宅)")
    got, _ = mask("生まれ 昭和46年2月3日、 口座 7654321、 会員 98-7a。", m)
    expect("索引: 1 行の 3 つの値を別々に伏せる", got.count("‹伏せた値: ") == 3 and "7654321" not in got and "98-7a" not in got)
    expect("索引: 月日年・日月年をハイフンで書いた生年月日も伏せる (見出しなし)",
           all("1971" not in mask(x, m)[0] for x in ("米式 `02-03-1971`", "欧式 `03-02-1971`", "03-FEB-1971", "Feb-03-1971")))
    expect("索引: 長い数字の一部・別の日は触らない", mask("id 1765432100 2026-02-03", m) == ("id 1765432100 2026-02-03", []))
    got, _ = mask("会員番号 98-7a、 領収書 `mihon_98-7a20300102.pdf`", m)
    expect("索引: 同じ出力で見つかった値は、 長い語の中の分も伏せる",
           "98-7a" not in got and got.endswith("20300102.pdf`") and mask("mihon_98-7a20300102.pdf", m)[1] == [])
    expect("2 回かけても変わらない", mask(mask("tel 090-1111-1234", m)[0], m) == ("tel ‹伏せた値: 見本の携帯›", []))
    expect("索引の説明: 括弧の対を崩さない", _label("digits — 口座番号 (見本銀行)") == "口座番号 (見本銀行)" and _label("digits (携帯)") == "携帯")
    s = lambda t: mask(t)[0]  # noqa: E731
    for name, text, secret in [
        ("パスワード: 同じ行", "パスワード：Abc12345\n以上", "Abc12345"),
        ("パスワード: 次の行", "zip のパスワードは\nTk7#pq2026\nです", "Tk7#pq2026"),
        ("パスワード: 注記の括弧つき", "仮パスワード(初回のみ): x9Yz88kk", "x9Yz88kk"),
        ("パスワード: 数字だけ", "Password: 482913", "482913"),
        ("旅券番号: 見出しが離れていても", "PASSPORT NO\nNAME\nTZ7654321\nTARO", "TZ7654321"),
        ("旅券の下端の行", "P<JPNSHIKEN<<TARO<<<<<<<<<<<<<<<<<<<<<<<<<<<<\nTZ76543210JPN7102034M3001017<<<<<<<<<<<<<<04", "7102034"),
        ("口座番号", "みほん銀行 試験支店 普通 1234567 シケンタロウ", "1234567"),
        ("マイナンバー", "個人番号 1234 5678 9012", "5678"),
        ("会員番号", "見本学会 会員番号: `12345-6A`", "12345-6A"),
        ("会員番号: 太字の表", "| 会員番号 | **0012345** |", "0012345"),
        ("ログイン ID: 単独", "見本学会 ログイン ID: `ab12cd34`", "ab12cd34"),
        ("職員番号: 長い注記つき", "見本大学の職員番号 (職員証の 6 桁、 ポータルのログイン ID): `123456`", "123456"),
        ("ログイン ID: 英字だけを囲んだ形", "ログイン ID: `mihonuser`", "mihonuser"),
        ("同じログイン ID が表の欄にも", "ログイン ID: `ab12cd34`\n| 見本学会 | **`ab12cd34`** |", "ab12cd34"),
        ("パスワード: md の飾り", "**パスワード**: `Abc12345`", "Abc12345"),
        ("鍵: 環境変数", "SAMPLE_CODE_OAUTH_TOKEN=" + "aB3" * 8, "aB3aB3"),
        ("鍵: 発行元の頭", "使うのは " + "gh" + "p_" + "aB3" * 12 + " です", "aB3aB3"),
        ("生年月日: 月日年のハイフン (見出しつき)", "生年月日 02-03-1971", "02-03-1971"),
        ("ゆうちょ: 記号", "ゆうちょ銀行\n> 記号：12340\n> 番号：76543211", "12340"),
        ("ゆうちょ: 番号", "ゆうちょ銀行\n> 記号：12340\n> 番号：76543211", "7654321"),
        ("ゆうちょ: 1 行に続ける形", "記号番号 12340-76543211 シケンタロウ", "7654321"),
        ("ゆうちょ: 見出しと値が別の行", "記号\u3000番号\n１２３４０\u3000７６５４３２１１", "７６５４３２１"),
        ("口座番号と並ぶ店番", "【店番】987【預金種目】普通預金【口座番号】7654321", "987"),
        ("同じ番号の別の所", "口座番号：7654321\n控え 7654321 / 他行からは 76543211", "7654321"),
        ("生年月日: 英語の様式", "DATE OF BIRTH: 03/02/1971", "03/02/1971"),
        ("生年月日: 月名とハイフン", "Date of Birth\n03-FEB-1971", "03-FEB-1971"),
        ("生年月日: 和文", "生年月日（西暦）1971年2月3日", "1971年2月3日"),
        ("生年月日: 空白つき", "- **生年月日**: 1971 年 2 月 3 日", "1971"),
        ("携帯の番号", "緊急連絡先 080-1234-5678 (家族)", "1234-5678"),
        ("全角: 口座番号", "普通　１２３４５６７", "１２３４５６７"),
        ("全角: 携帯の番号", "電話　０８０－１２３４－５６７８", "１２３４"),
        ("全角: パスワード", "パスワード：Ａｂｃ１２３４５", "１２３４５"),
        ("全角: 生年月日", "生年月日　１９７１年２月３日", "１９７１"),
    ]:
        g = s(text)
        expect("見出し " + name, secret not in g and "‹伏せた値: " in g)
    expect("英字だけのログイン ID は、 囲みが無ければパスワードと並ぶときだけ伏せる",
           "mihon" not in s("ログインID: mihonuser\n仮パスワード: x9Yz88kk") and "mihonuser" in s("ログインID: mihonuser"))
    for name, text in [
        ("code の代入", 'password = os.environ["APP_PASSWORD"]\npassword: str\npassword=getpass()'),
        ("code の変数の pw", "pw = 1234\nph = 5678"),
        ("口座番号の無い店番", "店番 987 のレジ"),
        ("記号の語だけの文", "記号 12340 は使わない。 番号は後で"),
        ("数式の記号と番号", "記号の一覧は式 (2.13)、 番号は 45 から"),
        ("行番号", "12:# 仮パスワード\n1234:次の行\n「パスワード」\n1235\t次の行"),
        ("関数の呼び出し", "password=sha256(x)\nAPI_TOKEN=load_token2(path)"),
        ("鍵の file の path と設定", "OAUTH_TOKEN_PATH=/home/x/token-2030.json\nMAX_TOKENS=1234567890123456\nTOKEN=$(cat t1)"),
        ("番号の列の user_id", 'user_id: "123456789012345678"'),
        ("会員番号の語だけ", "会員番号とログイン ID は別物。 会員番号の欄は 3 つ"),
        ("文の中の語", "パスワードは次のメールで送ります。\nよろしくお願いします。"),
        ("架空の電話", "例 090-0000-1234"),
        ("固定電話", "代表 03-1234-5678"),
        ("日付の並び", "作成日 2026-12-23 / 更新 2026-12-24"),
        ("旅券の語の無い番号", "型番 TZ7654321"),
        ("commit の id", "普通の変更 1234567a と 12345678"),
    ]:
        expect("伏せない: " + name, s(text) == text)
    tree = {"type": "text", "file": {"filePath": "/x/090-1111-1234.txt", "content": "tel 090-1111-1234", "numLines": 1}}
    got, lbs = mask_tree(tree, m)
    expect("tool の結果: 形を保ち、 path は触らない", got["file"] == {"filePath": "/x/090-1111-1234.txt",
           "content": "tel ‹伏せた値: 見本の携帯›", "numLines": 1} and lbs == ["見本の携帯"])
    img = [{"type": "image", "source": {"data": "7654321"}}, {"type": "text", "text": "普通 7654321"}]
    got, _ = mask_tree(img, m)
    expect("tool の結果: 画像の塊は見ない", got[0] == img[0] and "7654321" not in got[1]["text"])
    expect("印の検出: 説明の書き方 (…) は数えない", MARK_RE.search("‹伏せた値: 見本の携帯›") and not MARK_RE.search("‹伏せた値: …›"))
    old = os.environ.get("CLAUDE_PERSONAL_LAYER")
    os.environ["CLAUDE_PERSONAL_LAYER"] = "none"
    expect("個人層が無ければ索引なし", load_matcher() is None)
    if old is None:
        del os.environ["CLAUDE_PERSONAL_LAYER"]
    else:
        os.environ["CLAUDE_PERSONAL_LAYER"] = old
    print("value_mask selftest:", "ALL PASS" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else (print(__doc__) or 0))
