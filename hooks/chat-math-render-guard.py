#!/usr/bin/env python3
"""chat-math-render-guard.py — Stop: 最終発話の数式 (`\\(…\\)` / `$…$` / `$$…$$` / `\\[…\\]`) のうち desktop の Code タブが生 TeX のまま出す形と、 アプリが知らない TeX の命令を、 本体の判定式を写して見つけ、 直した形を添えて追記させる

何を塞ぐか (正本 = conventions/chat-math-rendering.md#code-tab-katex):
  desktop の Code タブは Markdown の中の数式を KaTeX に渡す前に「数式らしいか」 の guard を通す。
  guard に落ちた式は `\\(` `\\)` のバックスラッシュだけが Markdown のエスケープとして消え、 `_` は強調に取られ、
  `(x_{2},\\dots,x_{N})` が `(x{2},\\dots,x{N})` のような生の文字列になる (赤字にならないので書いた側は気づけない)。
  規則を CLAUDE.md と memory に書いても、 1 つの返事に数十個の式を書く turn では守れなかった (実測) ので、 返事を機械で見る網を置く。

述語 = 本体 19.39161.7 の描画 chunk (`c74e7d391-*.js`・`c51d24e1e-*.js`) の判定式に合わせた写し (conventions/hook-authoring.md#imitate-target-predicate)。
  写しが実物と合うかは、 アプリの部品に描かせた正解 (chat-math-render-guard.truth.json = 一般の式 900 余り) との突き合わせで見る (test の §D)。
  下の関数名 (`Yd` `cn` など) は最初に写した 2.31226.1 のもの、 関数ごとの注釈の名前は 19.9903.1 のもの。 19.39161.7 で変わったのは、
  長い `$…$` の条件と、 表のセルの中の `|`・表の区切りにくっついた式・md で文の行とくっついた `$$…$$` が描かれるようになったこと:
  - 走査: backtick の code span の中は見ない。 `\\(` は同じ行の `\\)` で閉じる (`Yd`)。
    `$` は同じ行の、 直前が空白でなく直後が数字でない `$` で閉じる (`Jd`)。 guard に落ちた `$` は文字として
    1 つ進むので、 閉じの `$` が次の式の開きになる。 guard に落ちた `\\(` は `(` の文字になる。
  - `\\(…\\)` の guard (`tp`): (1) `\\(` の直前 (`*` `_` `~` は飛ばす) が 空白・タブ・改行・`(`・`[` か
    文頭。 (2) 中身 200 文字以内。 (3) 中身に `$`・backtick・`\\(`・`\\` + `| . + * ? 数字` が無い。
    (4) 中身が `-x` / `--x` (空白か文頭の直後) で始まる語を持つなら `\\英字` か `^` も要る (CLI の flag と区別)。
    (5) 中身から「`\\` + 記号」 (`\\,` `\\{` など) を除いた残りに、 `\\ ^ { } = < > | ! +` のどれか、 または `x_1` 形 (英字 `_` 数字、
    前後が英数字でない) の添字が要る (`\\(x\\,y\\)` は落ちる)。
  - `$…$` の guard (`K7`): 隣の字 = 開きの前は文頭・空白・`(`・`[`・半角でない字、 閉じの後は行末・空白・`.,;:!?)]*_~|-` など・
    半角でない字 (`$x$m` `$x$/2` `a$x$` は落ちる)。 中身 60 文字以内 (`{` の続く 2 文字以上の命令か、 `_{` `^{` があれば 200 文字以内)・前後に空白なし・(3)(4) と同じ・末尾が演算子や開き括弧でない・
    code らしい並び (`=~` `&&` `@` `#` `"` `\\\\` 空白の後の `'` 末尾の `!`) でない・`**` `__` `~~` `](` HTML tag でない・
    括弧と `{}` が釣り合う・`|` が偶数個か末尾でない。 その上で「英字 1 文字」 か「数と四則の式 (先頭が数字でない)」 か
    「`\\ ^ { } = < > | ! +` か `a_b` / `x_{` 形の添字を含み、 `{}` の外に英字 4 連続・CJK 2 連続・`%` が無い」。
    `{` で始まる中身は不可、 `(` で始まる中身は数式か `\\英字`/`^` 持ちに限る。
  - 数字で始まる `$…$` は閉じの探索 (`Jd` → `Wd`) で別に絞る: 「数と四則の式 (120 文字以内、 × − · ÷ ≤ ≥ ≠ ≈ とギリシャ
    文字も可)」 か「`\\ { } ^ _ = < >` を含み `{}` の外に英字 4 連続・CJK 2 連続・`%` が無い」。 `5 dollars` 形 (数の後に
    空白と文字) と末尾が演算子の形は不可。 その上で `cn` を通る (= `$1/q$` は閉じは見つかるが `cn` の記号条件で落ちる)。
  - `\\[…\\]` は、 1 行に収まって別の行に在り、 中身に記号があるときだけ描かれる (`mx`)。 文の途中・行をまたぐものは生表示。
  - `$$…$$` は別の行に置く。 1 行に収めたものは記号が要り、 文の途中に置いたものは生表示。
  - 返事全体の gate (`ri`): `\\(`+`\\)` が無く、 `$…$` も `ti` の形 (記号を含む等) で 1 つも無い返事では KaTeX 自体を
    読まないので、 その返事の `$…$` は全部生表示。
  本体に無い検査 (`CODE_SPAN`): inline code (backtick) の中身が丸ごと 1 つの `\\(…\\)` で、 code の外に書けば描かれる式
    (中身が `…` だけの書き方の言及は除く) なら報告する。 本体は code の中を見ないので、 式は生の TeX のまま出る
    (実測: 規則の例の ` \\( … \\)` を backtick ごと写した返事)。 `$…$` の code は見ない (TeX の source の引用が多い)。
  描かれる式の中の、 アプリが知らない命令 (`UNKNOWN_CMD`): 本体は KaTeX を「誤りで止めない・誤りの色 = 周りと同じ」 の設定で呼ぶので、
    KaTeX が知らない命令は**名前だけ**が字で混ざり、 残りは組まれる (赤字にも式全体の生表示にもならない = 書いた側は気づけない)。
    原稿の preamble の独自の命令がこの形になる。 知っている命令の一覧 (`KATEX_NAMES`) は本体の KaTeX から作った = 作り方は
    conventions/chat-math-rendering.md#katex-command-list。 複数行の `$$` block と ```math の中も見る。
  式と code の外の、 `{` の続く参照の命令 (`TEX_REF` = `\\ref{…}` `\\eqref{…}` `\\cite{…}` `\\label{…}` `\\footnote{…}` など): 本体は何もせず、 そのまま字で出る。
    ほかの命令 (`\\hphantom` など) は見ない = 命令の名前の話と、 人の発言の引用がほとんどだった (実測)。
    この 2 つは表示の前に直す書き換え (`fix_line`) の「落ちる式の数」 に数えない (数えると、 長い式の区切りを直した後にこの指摘が
    現れて数が減らず、 直しが取り消される)。 md では、 ノートが原稿の独自の命令を使うので、 知らない命令のうち次だけを見る。
  md の、 本物の命令に次の字がくっついて存在しない名になったもの (`GLUED_CMD` = `\\lambda e` の空白が抜けた `\\lambdae`、 逆斜線の抜けた `\\partialmu`):
    知っている命令 + 1〜2 字か、 知っている命令 + 別の命令の名、 の形で、 その file にも同じ repo の `.tex` などにも定義の無い名 (`glued_commands` と
    `known_macros`)。 別の repo で定義した命令は、 md に `<!-- math-macros: \\名前 -->` と書けば外れる。 くっついた結果が別の本物の命令になる形
    (`\\in t` → `\\int`) は見つからない。 scripts/check-github-md-math.py も同じ関数を使う。
  写していないもの: 複数行の `$$` block と ```math の中身の「数式らしさ」 は見ない (本体も記号を問わず描く)。 数式を含む行の Markdown の
  構造 (見出し・箇条書き・引用) は本体も inline parser に同じ文字列を渡すので区別しない。 guard に落ちた `$` の閉じが
  次の式の開きになって落ちる連鎖は、 本体と同じに走査するが報告はしない (直すのは元の 1 箇所)。 app の式は版で変わる
  = 読んだ版は上に書いた。 見落とす形が 2 つある = 規則の文書の #math-in-md-files の「検査」 の段。 版が上がって合わなくなったら、 正解を作り直して判定式を直す (作り方 = truth.json の `how`)。

fire = session の entrypoint が claude-desktop / claude-desktop-3p (右パネルの Code タブ = KaTeX で描く画面)
     ∧ 今の turn の最終発話 (fenced code block の外) に上の guard に落ちる式が 1 つ以上ある。
数式でない `$` は報告しない (`_non_math_dollar`): 金額 (`$4/$20` `$30 と`)・shell の変数 (`$CACHE/x` `"$file"`)・
  地の文の `$$`・中身が省略記号だけの `$…$`。 生の `$` のまま出るのが書き手の意図 (直すものが無い)。
挙動: fire 時 decision=block + reason (式ごとに 行番号・落ちた理由・直した形・直し方)。 返事の全文は出し直させず、
  崩れた式だけを直した形で並べる追記を書かせる (conventions/hook-authoring.md#stop-hook-addendum-not-reemission)。
  直した形は `fix_text` (意味を変えない書き換え = 区切り・1 文字の添字の `{}`・`\\(` の前の空白) を同じ判定式に通したものだけ出す。
  stop_hook_active=true でも返事を判定する (#stop-hook-active-other-hooks): 今の続きの差し戻しの中にこの hook の差し戻しが
  あれば止めず数だけ記録、 他の hook の差し戻しだけなら 1 回止める、 続きの形が分からなければ黙る。
  表示の hook (hooks/chat-math-display-fix.py = MessageDisplay) がこの session で走った印 ($TMPDIR) があれば、 画面に出た
  直した文で判定する (= 表示で直った式では止めない)。 計器 = ~/.claude/state/chat-math-events.jsonl (差し戻し・差し戻しの
  後に残った式・表示で直した式の数。 2 MB で書くのをやめる。 test は CHAT_MATH_STATE_DIR で置き場を替える)。
  fail-open: transcript の不在・JSON の壊れ・例外は沈黙。 部品は持たない (単一 file。 Windows の copy 配線でも動く。
  表示の hook はこの file を部品として読む)。
窓ごとに 1 回: 表示の hook が全部直した返事は止めない。 ただし、 その窓で最初の 1 回だけは止める。 直るのは画面に送る文だけで、 会話記録は
  元の形のまま残り、 知らせなければ Claude は同じ形で書き続けるため (実測: 直した回の多くは、 同じ窓で 2 回目以降)。
返事が link した md: 返事の本文の link が指す md のうち、 7 日以内に変わったものを同じ判定式で見る (アプリのファイル欄の描画器は返事と同じ)。
  生で出る式があれば、 行・理由・直した形を並べて 1 回止める。 同じ file の同じ中身では、 どの窓でも 2 度は止めない
  (~/.claude/state/chat-math-md-seen.json)。 悪い例をわざと書く file (conventions/・hooks/・scripts/・examples/ の中、 CLAUDE.md・AGENTS.md・
  MEMORY.md、 中に `<!-- math-check: examples -->` がある file) は見ない。 自分の差し戻しの後は md も止めない。
計器には、 知らない命令と参照の命令で止めた数を別の種類 (`unknown_cmd` `tex_ref`) でも足す。
計器の md の数 (`md_block`) には、 くっついた命令も入る。
校正: `--check FILE` (返事の下書きを検査して列挙) / `--check-md FILE...` (md の file を検査して、 直した形つきで列挙。
  scripts/preview-md-math.sh が変換のついでに呼ぶ) / `--calibrate DAYS` (desktop の会話記録 〔全ての設定フォルダ
  ~/.claude*/projects〕 の、 画面に出た全ての版 = 各 turn の最後の文と差し戻された版に当てて、 発火数と内訳を出す)。
test = hooks/chat-math-render-guard.test.sh / 直す部品・追記・差し戻しの後の判定・数式でない `$` = hooks/chat-math-display-fix.test.sh
"""
from __future__ import annotations

import functools
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse

DESKTOP_ENTRYPOINTS = {"claude-desktop", "claude-desktop-3p"}

# ---- 本体の定数 (19.39161.7) ---------------------------------------------------------------------
MT = re.compile(r"[\\^{}=<>|!+]")
FT = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]_\d(?![A-Za-z0-9_])")
NT = re.compile(r"(?<![A-Za-z0-9_])(?:[a-z]_[A-Za-z0-9]|[A-Z]_[a-z0-9])(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])[A-Za-z]_\{")
L_DISPLAY = re.compile(r"[\\^{}=<>+*/()|!]")
UT_FLAG = re.compile(r"(^|\s)-{1,2}[A-Za-z]")
WT_TEX = re.compile(r"\\[a-zA-Z]|\^")
LN_BAD_ESC = re.compile(r"\\[|.+*?0-9]")
QT_TAIL = re.compile(r"(?:(?<![_^])[-+*]|[=<>/^_({\[,:;\\])$")
DOLLAR_T_CODE = re.compile(r"""[=!]~|&&|[@#"]|\\\\|(?:^|[\s(=,])'|[\s'"(/\[=,;]\^(?!\{)|(?:^|[\s({|&])!$""")
EN_MD = re.compile(r"\*\*|__|~~|\]\(|</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>|<[!?]")
_V = r"-?(?:\d+(?:[.,]\d+)*[a-z]{0,2}|[a-z])[!']*"
_TN = r"(?: ?[-+*/:] ?|, )"
_NN = rf"(?:{_V}|\({_V}(?:{_TN}{_V})*\))"
RN_ARITH = re.compile(rf"^{_NN}(?:(?:{_TN}|(?=\()){_NN})*$", re.I)
HT_BEFORE_BS = {" ", "\t", "\n", "(", "["}
PUNCT_ESC = re.compile(r"\\[!-/:-@\[-`{-~]")         # 本体 `w6`: `\` + 記号 (`\,` `\{` `\%`)
QN_AFTER_DOLLAR = set(" \t\r\n.,;:!?)]*_~|-`[<")     # 本体 `QN`: 閉じ `$` の直後に来てよい半角の字
ZT_MARKERS = {"*", "_", "~"}
IT_DOLLAR_MAX = 60
DOLLAR_LONG_MAX = 200
DOLLAR_LONG_OK = re.compile(r"(?:\\[a-zA-Z]{2,}|[_^])\{")     # 本体 `Mu`: 60 文字を超えてもよい形
R_MAX = 1024
VT_LOOKBACK = 64
TI_MSG = re.compile(r"\$(?:[A-Za-z]|(?=[^$\n]*[\\^{}=<>|!+_()*/:,'-])[^\s$][^$\n]*[^\s$])\$(?![A-Za-z0-9$({/=])")
DD_SHEET = re.compile(r"^(\$\w{1,255}!?)?\$?[A-Z]{1,3}\$?[0-9]{1,7}(:(\$\w{1,255}!?)?\$?[A-Z]{1,3}\$?[0-9]{1,7})?")
OD_WORD = 555
# 数字で始まる `$…$` の閉じ (c19e90103-*.js の Wd / Fd / Id / Nd / Bd)
FD_PRICE = re.compile(r"^\d[\d.,]*(?:[a-z]{1,2}|/[a-z]+)?[*_~)\]:;]*\s+[^\W\d_]", re.I)
ID_TAIL = re.compile(r"(?:(?<![_^])[-+*]|[=<>/^_({\[,:\\×−·÷])\s*$")
ND_SYM = re.compile(r"[\\{}^_=<>]")
_LD = r"-?(?:\d+(?:[.,]\d+)*[a-zα-ω]{0,2}|[a-zα-ω])[!°]*"
_RD = r"(?: ?[-+*/:×−·÷≤≥≠≈] ?|, )"
_ZD = rf"(?:{_LD}|\({_LD}(?:{_RD}{_LD})*\))"
BD_ARITH = re.compile(rf"^{_ZD}(?:(?:{_RD}|(?=\()){_ZD})*$", re.I)


def _strip_braces(body: str) -> str:
    """本体 `Ud`: `{}` の中を空白にする。"""
    if "{" not in body:
        return body
    depth, out = 0, []
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
        elif depth == 0:
            out.append(ch)
            continue
        out.append(" ")
    return "".join(out)


def digit_body_ok(body: str) -> bool:
    """本体 `Wd`: 数字で始まる `$…$` の中身が数式として閉じてよいか。"""
    if FD_PRICE.search(body) or ID_TAIL.search(body):
        return False
    if len(body) <= 120 and BD_ARITH.match(body):
        return True
    return bool(ND_SYM.search(body)) and not prose_like(_strip_braces(body))


def _is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF
            or 0xF900 <= o <= 0xFAFF or 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F)


def _is_latin_greek_num(ch: str) -> bool:
    if ch in "$\\" or ch.isdigit():
        return True
    if not ch.isalpha():
        return False
    o = ord(ch)
    return o < 0x250 or 0x370 <= o <= 0x3FF or 0x1E00 <= o <= 0x1FFF


def prose_like(body: str) -> bool:
    """本体 `on`: `{}` の外 (と `\\x` の後) に英字 4 連続・CJK 2 連続・生の `%` があれば散文扱い。"""
    depth, out, i = 0, [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\":
            out.append(body[i:i + 2] if depth == 0 else "  ")
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
        elif depth == 0:
            out.append(ch)
            i += 1
            continue
        out.append(" ")
        i += 1
    s = "".join(out)
    run = 0
    for j, ch in enumerate(s):
        if ch.isalpha():
            run += 1
            if run == 4 and (j - 4 < 0 or s[j - 4] != "\\"):
                return True
        else:
            run = 0
        if ch == "%" and (j == 0 or s[j - 1] != "\\"):
            return True
        if j > 0 and _is_cjk(ch) and _is_cjk(s[j - 1]):
            return True
    return False


def unbalanced(body: str) -> bool:
    """本体 `sn`: 括弧・`{}` の釣り合い、 `|` の奇数個で末尾 `|`。"""
    paren = brace = pipes = 0
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\":
            i += 2
            continue
        if ch in "([":
            paren += 1
        elif ch in ")]":
            paren -= 1
            if paren < 0:
                return True
        elif ch == "{":
            brace += 1
        elif ch == "}":
            brace -= 1
            if brace < 0:
                return True
        elif ch == "|":
            pipes += 1
        i += 1
    return paren != 0 or brace != 0 or (pipes % 2 == 1 and body.endswith("|"))


def has_bad_escape(body: str) -> bool:
    """本体 `un`: `$`・backtick・`\\(`・`\\` + `| . + * ? 数字`。"""
    return "$" in body or "`" in body or "\\(" in body or bool(LN_BAD_ESC.search(body))


def flag_like(body: str) -> bool:
    """本体 `dn` の後半: `-x` の語があって `\\英字` も `^` も無い (CLI の flag と見なす)。"""
    return bool(UT_FLAG.search(body)) and not WT_TEX.search(body)


def char_before(text: str, pos: int):
    """本体 `Gt`: pos の前を `*` `_` `~` を飛ばして見る (64 文字まで)。 文頭なら None。"""
    n, floor = pos - 1, pos - 1 - VT_LOOKBACK
    while n >= 0 and text[n] in ZT_MARKERS:
        if n <= floor:
            return text[n]
        n -= 1
    return text[n] if n >= 0 else None


# ---- アプリが知らない命令・式の外の参照の命令 ---------------------------------------------------------
# 本体 19.39161.7 の KaTeX 0.16.47 が知っている、 英字の命令の名 (作り方 = conventions/chat-math-rendering.md#katex-command-list)
KATEX_NAMES = frozenset("""
AA Alpha And Bbb Bbbk Beta Big Bigg Biggl Biggm Biggr Bigl Bigm Bigr Box Bra Braket Bumpeq Cap Chi Colonapprox Coloneq Coloneqq Colonsim
Complex Cup DOTSB DOTSI DOTSX Dagger Darr Delta Diamond Doteq Downarrow Epsilon Eqcolon Eqqcolon Eta Finv Game Gamma H Harr Huge Im Iota
Join KaTeX Kappa Ket LARGE LaTeX Lambda Large Larr Leftarrow Leftrightarrow Lleftarrow Longleftarrow Longleftrightarrow Longrightarrow
Lrarr Lsh Mu N Nu Omega Omicron Overrightarrow P Phi Pi Pr Psi R Rarr Re Reals Rho Rightarrow Rrightarrow Rsh S Set Sigma Subset Supset
Tau TeX TextOrMath Theta Uarr Uparrow Updownarrow Upsilon Vdash Vert Vvdash Xi Z Zeta aa above acute alef alefsym aleph allowbreak alpha
amalg angl angle angln approx approxcolon approxcoloncolon approxeq arccos arcctg arcsin arctan arctg arg argmax argmin ast asymp atop
backepsilon backprime backsim backsimeq backslash bar barwedge bcancel because begin begingroup beta beth between bf bgroup big bigcap
bigcirc bigcup bigg biggl biggm biggr bigl bigm bigodot bigoplus bigotimes bigr bigsqcup bigstar bigtriangledown bigtriangleup biguplus
bigvee bigwedge binom blacklozenge blacksquare blacktriangle blacktriangledown blacktriangleleft blacktriangleright blue blueA blueB
blueC blueD blueE bm bmod bold boldsymbol bot bowtie boxdot boxed boxminus boxplus boxtimes bra brace brack braket breve bull bullet
bumpeq c cal cancel cap cdot cdotp cdots centerdot cfrac ch char check checkmark chi choose circ circeq circlearrowleft circlearrowright
circledR circledS circledast circledcirc circleddash clap clubs clubsuit cnums colon colonapprox coloncolon coloncolonapprox
coloncolonequals coloncolonminus coloncolonsim coloneq coloneqq colonequals colonminus colonsim color colorbox complement cong coprod
copyright cos cosec cosh cot cotg coth csc ctg cth cup curlyeqprec curlyeqsucc curlyvee curlywedge curvearrowleft curvearrowright dArr
dag dagger daleth darr dashleftarrow dashrightarrow dashv dbinom dblcolon ddag ddagger ddddot dddot ddot ddots def deg degree delta det
dfrac diagdown diagup diamond diamonds diamondsuit digamma dim displaystyle div divideontimes dot doteq doteqdot dotplus dots dotsb
dotsc dotsi dotsm dotso dotsx doublebarwedge doublecap doublecup downarrow downdownarrows downharpoonleft downharpoonright edef egroup
ell emph empty emptyset end endgroup enskip enspace epsilon eqcirc eqcolon eqqcolon eqsim eqslantgtr eqslantless equalscolon
equalscoloncolon equiv errmessage eta eth exist exists exp expandafter fallingdotseq fbox fcolorbox flat footnotesize forall frac frak
frown futurelet gamma gcd gdef ge genfrac geq geqq geqslant gets gg ggg gggtr gimel global gnapprox gneq gneqq gnsim goldA goldB goldC
goldD goldE grave gray grayA grayB grayC grayD grayE grayF grayG grayH grayI green greenA greenB greenC greenD greenE gt gtrapprox
gtrdot gtreqless gtreqqless gtrless gtrsim gvertneqq hArr harr hat hbar hbox hdashline hearts heartsuit hline hom hookleftarrow
hookrightarrow hphantom href hskip hslash hspace htmlClass htmlData htmlId htmlStyle huge iff iiint iint image imageof imath impliedby
implies in includegraphics inf infin infty injlim int intercal intop iota isin it jmath kaBlue kaGreen kappa ker kern ket lArr lBrace
lVert lambda land lang langle large larr lbrace lbrack lceil ldotp ldots le leadsto left leftarrow leftarrowtail leftharpoondown
leftharpoonup leftleftarrows leftrightarrow leftrightarrows leftrightharpoons leftrightsquigarrow leftthreetimes leq leqq leqslant
lessapprox lessdot lesseqgtr lesseqqgtr lessgtr lesssim let lfloor lg lgroup lhd lim liminf limits limsup ll llap llbracket llcorner lll
llless lmoustache ln lnapprox lneq lneqq lnot lnsim log long longleftarrow longleftrightarrow longmapsto longrightarrow looparrowleft
looparrowright lor lozenge lparen lq lrArr lrarr lrcorner lt ltimes lvert lvertneqq maltese mapsto maroonA maroonB maroonC maroonD
maroonE mathbb mathbf mathbin mathcal mathchoice mathclap mathclose mathellipsis mathfrak mathinner mathit mathllap mathnormal mathop
mathopen mathord mathpunct mathrel mathring mathrlap mathrm mathscr mathsf mathsfit mathsterling mathstrut mathtt max measuredangle
medspace message mho mid middle min mintA mintB mintC minuscolon minuscoloncolon minuso mkern mod models mp mskip mu multimap nLeftarrow
nLeftrightarrow nRightarrow nVDash nVdash nabla natnums natural ncong ne nearrow neg negmedspace negthickspace negthinspace neq
newcommand newline nexists ngeq ngeqq ngeqslant ngtr ni nleftarrow nleftrightarrow nleq nleqq nleqslant nless nmid nobreak nobreakspace
noexpand nolimits nonumber normalsize not notag notin notni nparallel nprec npreceq nrightarrow nshortmid nshortparallel nsim nsubseteq
nsubseteqq nsucc nsucceq nsupseteq nsupseteqq ntriangleleft ntrianglelefteq ntriangleright ntrianglerighteq nu nvDash nvdash nwarrow
odot oiiint oiint oint omega omicron ominus operatorname operatornamewithlimits oplus orange ordinarycolon origof oslash otimes over
overbrace overbracket overgroup overleftarrow overleftharpoon overleftrightarrow overline overlinesegment overrightarrow
overrightharpoon overset owns parallel partial perp phantom phase phi pi pink pitchfork plim plusmn pm pmb pmod pod pounds prec
precapprox preccurlyeq preceq precnapprox precneqq precnsim precsim prime prod projlim propto providecommand psi purple purpleA purpleB
purpleC purpleD purpleE qquad quad r rArr rBrace rVert raisebox rang rangle rarr ratio rbrace rbrack rceil real reals red redA redB redC
redD redE relax renewcommand restriction rfloor rgroup rhd rho right rightarrow rightarrowtail rightharpoondown rightharpoonup
rightleftarrows rightleftharpoons rightrightarrows rightsquigarrow rightthreetimes risingdotseq rlap rm rmoustache rparen rq rrbracket
rtimes rule rvert scriptscriptstyle scriptsize scriptstyle sdot searrow sec sect set setminus sf sh sharp shortmid shortparallel show
sigma sim simcolon simcoloncolon simeq sin sinh sixptsize small smallfrown smallint smallsetminus smallsmile smash smile sout space
spades spadesuit sphericalangle sqcap sqcup sqrt sqsubset sqsubseteq sqsupset sqsupseteq square stackrel star sub sube subset subseteq
subseteqq subsetneq subsetneqq substack succ succapprox succcurlyeq succeq succnapprox succneqq succnsim succsim sum sup supe supset
supseteq supseteqq supsetneq supsetneqq surd swarrow tag tan tanh tau tbinom tealA tealB tealC tealD tealE text textbf textcircled
textcolor textcopyright textit textmd textnormal textregistered textrm textsf textstyle texttt textup tfrac tg th therefore theta
thetasym thickapprox thicksim thickspace thinspace tilde times tiny tmspace to top triangle triangledown triangleleft trianglelefteq
triangleq triangleright trianglerighteq tt twoheadleftarrow twoheadrightarrow u uArr uarr ulcorner underbar underbrace underbracket
undergroup underleftarrow underleftrightarrow underline underlinesegment underrightarrow underset unlhd unrhd uparrow updownarrow
upharpoonleft upharpoonright uplus upsilon upuparrows urcorner url utilde v vDash varDelta varGamma varLambda varOmega varPhi varPi
varPsi varSigma varTheta varUpsilon varXi varepsilon varinjlim varkappa varliminf varlimsup varnothing varphi varpi varprojlim varpropto
varrho varsigma varsubsetneq varsubsetneqq varsupsetneq varsupsetneqq vartheta vartriangle vartriangleleft vartriangleright varvdots
vcentcolon vcenter vdash vdots vec vee veebar verb vert vphantom wedge weierp widecheck widehat widetilde wp wr xLeftarrow
xLeftrightarrow xRightarrow xcancel xdef xhookleftarrow xhookrightarrow xi xleftarrow xleftequilibrium xleftharpoondown xleftharpoonup
xleftrightarrow xleftrightharpoons xlongequal xmapsto xrightarrow xrightequilibrium xrightharpoondown xrightharpoonup xrightleftarrows
xrightleftharpoons xtofrom xtwoheadleftarrow xtwoheadrightarrow yen zeta
""".split())
COMMAND = re.compile(r"\\(?:([A-Za-z]+)|[\s\S])")            # `\\\\` (改行) の後の英字を命令に数えない
TEX_REF = re.compile(r"\\(?:[A-Za-z]*ref|cite[A-Za-z]*|label|footnote|index)\*?(?:\[[^\]\n]*\])*\{")
TEX_CODES = {"UNKNOWN_CMD", "TEX_REF", "GLUED_CMD"}
# LaTeX に在るが KaTeX は知らず、 本物の命令 + 字に見える名 (手元の TeX の amsmath・mathtools・stmaryrd・esint・physics・braket・bbm・cancel・textcomp と、
# unicode-math の書体)。 unicode-math だけに在る記号の名 (`\intx` `\sime` など) は入れない = くっついた形と読む方が自然
LATEX_NAMES = frozenset("""
bigcurlyvee bigcurlywedge bigparallel bigsqcap bigtimes cancelto csch dotsint dotsintop flatfrac iintop iiintop Ketbra ketbra leftrightarroweq
llangle mathbbm mathbfit mathbfsf oiintop ointop overunderset sech textbackslash textbar textbullet textdagger textdegree textdiv textdownarrow
textlangle textleftarrow textlnot textmho textmu textpm textrangle textrightarrow textsc textsl textsurd textsw texttimes textuparrow textyen
""".split())
_DEFINERS = r"\\((re)?newcommand|providecommand|DeclareMathOperator|DeclareRobustCommand|(New|Renew|Provide|Declare)DocumentCommand|DeclarePairedDelimiter[A-Za-z]*|[ge]?def|let)"
MACRO_DEF = re.compile(_DEFINERS + r"\*?\s*\{?\s*\\([A-Za-z]+)")
MACROS_MARK = re.compile(r"<!--\s*math-macros:(.*?)-->", re.S)


def unknown_commands(body: str) -> list[str]:
    """描かれる式の中の、 KaTeX が知らない命令 (`\\名前`)。 出た順、 重ねない。"""
    names = [m.group(1) for m in COMMAND.finditer(body) if m.group(1)]
    return ["\\" + n for n in dict.fromkeys(names) if n not in KATEX_NAMES]


def split_glued(name: str) -> str | None:
    """KaTeX が知らない名 (`\\` なし) が、 知っている命令に次の字がくっついた形なら、 直した形。 違えば None。"""
    if name in KATEX_NAMES or name in LATEX_NAMES:
        return None
    for i in range(len(name) - 1, 1, -1):
        head, tail = name[:i], name[i:]
        if head in KATEX_NAMES and (len(tail) <= 2 or tail in KATEX_NAMES):
            # 1 字の残りは、 命令の名 (`\\P` `\\S` など) でも変数と読む
            return "\\%s%s%s" % (head, "\\" if len(tail) > 1 and tail in KATEX_NAMES else " ", tail)
    return None


def glued_commands(body: str) -> list[tuple[str, str]]:
    """式の中の、 くっついて存在しない名になった命令と、 直した形。 定義の有無は見ない (呼び手が `known_macros` で外す)。"""
    return [(n, fix) for n in unknown_commands(body) for fix in [split_glued(n[1:])] if fix]


@functools.lru_cache(maxsize=None)
def _repo_macros(folder: str):
    """folder の在る repo の中で定義された命令の名。 repo の外なら空。 調べられなければ None。"""
    try:
        r = subprocess.run(["git", "-C", folder, "grep", "-hIE", _DEFINERS, "--"]
                           + [":(top)*." + x for x in ("tex", "sty", "cls", "ltx", "md")],
                           capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return frozenset(m[-1] for m in MACRO_DEF.findall(r.stdout.decode("utf-8", "replace")))


def known_macros(text: str, path: str | None):
    """md の中の定義・`math-macros` の注釈・同じ repo の定義にある名。 調べられなければ None (= くっつきを出さない側に倒す)。"""
    names = {m[-1] for m in MACRO_DEF.findall(text)}
    for m in MACROS_MARK.findall(text):
        names.update(re.findall(r"[A-Za-z]+", m))
    repo = _repo_macros(os.path.dirname(os.path.abspath(path))) if path else frozenset()
    return None if repo is None else names | repo


# ---- `\(…\)` ----------------------------------------------------------------------------------

def backslash_guard(text: str, open_at: int, body: str) -> str | None:
    """本体 `tp`。 通れば None、 落ちれば理由コード。"""
    if len(body) > R_MAX or len(body) > 200:
        return "BS_LONG"
    prev = char_before(text, open_at)
    if prev is not None and prev not in HT_BEFORE_BS:
        return "BS_PREV"
    if has_bad_escape(body):
        return "BS_BAD_ESC"
    if flag_like(body):
        return "BS_FLAG"
    core = PUNCT_ESC.sub(" ", body)       # `\(x\,y\)` は記号の無い式と見なされる (`$x\,y$` は通る)
    if not (MT.search(core) or FT.search(core)):
        return "BS_NOSYM"
    return None


def find_backslash_close(text: str, open_at: int):
    """本体 `Yd`: 同じ行の `\\)` (奇数個の `\\`)。 返り値 = `\\)` の `\\` の位置、 空なら 'EMPTY'、 無ければ 'NONE'。"""
    n = open_at + 2
    while n < len(text):
        ch = text[n]
        if ch == "\n":
            return "NONE"
        if ch == ")":
            k, i = 0, n - 1
            while i > open_at + 1 and text[i] == "\\":
                k += 1
                i -= 1
            if k % 2 == 1:
                return "EMPTY" if n - 1 == open_at + 2 else n - 1
        n += 1
    return "NONE"


# ---- `$…$` ------------------------------------------------------------------------------------

def _after_ok(text: str, pos: int) -> bool:
    """本体 `MB`: 閉じ `$` (か引用符) の直後の字。 半角は空白・句読点など `QN` だけ、 半角でない字はよい。"""
    if pos >= len(text):
        return True
    if text[pos] == "\\":
        return pos + 1 >= len(text) or text[pos + 1] in "\r\n"
    return text[pos] in QN_AFTER_DOLLAR or text[pos] > "\x7f"


def dollar_neighbors(text: str, open_at: int, close_at: int) -> str | None:
    """本体 `K7` の前半 (`ES`・`D_`・`MB`): `$…$` のすぐ隣の字。 通れば None。
    前 = 文頭・空白・`(`・`[`・半角でない字 (`*` `_` `~` は飛ばして見る)。 `"$x^2$"` の形は、 引用符が両側で揃い、
    その外側が空白か半角でない字 (前) ・`_after_ok` (後) のとき。 引用符の中の 1 文字 (`"$x$"`) は落ちる。"""
    q = text[open_at - 1] if open_at > 0 else ""
    if q == '"' or q == "'":
        prev = char_before(text, open_at - 1)
        if prev is not None and prev not in " \t\n" and prev <= "\x7f":
            return "DL_PREV"
        if text[close_at + 1:close_at + 2] != q or not _after_ok(text, close_at + 2):
            return "DL_NEXT"
        return "DL_PREV" if close_at - open_at == 2 else None
    prev = char_before(text, open_at)
    if prev is not None and prev not in HT_BEFORE_BS and prev <= "\x7f":
        return "DL_PREV"
    return None if _after_ok(text, close_at + 1) else "DL_NEXT"


def dollar_guard(text: str, open_at: int, close_at: int) -> str | None:
    """本体 `K7`。 通れば None、 落ちれば理由コード (中身の理由を先に見る = 直し方が変わるため)。"""
    return _dollar_body_guard(text, open_at, close_at) or dollar_neighbors(text, open_at, close_at)


def _dollar_body_guard(text: str, open_at: int, close_at: int) -> str | None:
    body = text[open_at + 1:close_at]
    if len(body) > R_MAX:
        return "DL_LONG"
    if len(body) > IT_DOLLAR_MAX and (len(body) > DOLLAR_LONG_MAX or not DOLLAR_LONG_OK.search(body)):
        return "DL_LONG"
    if body == "" or body[0].isspace() or body[-1].isspace():
        return "DL_SPACE"
    if has_bad_escape(body):
        return "DL_BAD_ESC"
    if QT_TAIL.search(body):
        return "DL_TAIL"
    if DOLLAR_T_CODE.search(body):
        return "DL_CODE"
    if EN_MD.search(body):
        return "DL_MD"
    if unbalanced(body):
        return "DL_UNBAL"
    if len(body) == 1:
        arith = bool(re.match(r"[A-Za-z]", body))
    else:
        arith = not body[0].isdigit() and bool(RN_ARITH.match(body))
    if body[0] == "{":
        return "DL_BRACE"
    if body[0] == "(" and not arith and not WT_TEX.search(body):
        return "DL_PAREN"
    if arith:
        return None
    if not (MT.search(body) or NT.search(body)):
        return "DL_NOSYM"
    if not re.search(r"[A-Za-z0-9\\]", body):
        return "DL_NOSYM"
    if prose_like(body):
        return "DL_PROSE"
    return None


def _sheet_ref_blocks(text: str, pos: int) -> bool:
    """本体 `qd`+`Jd`: `$` を含む語が `$A$1` 形の sheet 参照なら数式にしない。"""
    start = pos
    while start > 0 and text[start - 1] not in " \n":
        start -= 1
    if pos - start > OD_WORD:
        return False
    m = DD_SHEET.match(text[start:start + OD_WORD])
    if not m:
        return False
    end = start + len(m.group(0))
    return end > pos and (end >= len(text) or text[end] != "$")


def find_dollar_close(text: str, open_at: int):
    """本体 `Jd`。 返り値 = 閉じ `$` の位置、 無ければ ('NONE', 理由)。"""
    a = text[open_at + 1] if open_at + 1 < len(text) else None
    if a is None or a in " \n$" or (open_at > 0 and text[open_at - 1] == "$"):
        return ("NONE", "DL_OPEN")
    digit = a.isdigit()
    if digit and open_at > 0 and text[open_at - 1].isascii() and text[open_at - 1].isalnum():     # 日本語の字の直後は開きになる (20.3155.1 の部品で確かめた)
        return ("NONE", "DL_OPEN")
    if not digit and _sheet_ref_blocks(text, open_at):
        return ("NONE", "DL_SHEET")
    n = open_at + 1
    while n < len(text):
        ch = text[n]
        if ch == "\n":
            return ("NONE", "DL_NOCLOSE")
        if ch == "$":
            k, i = 0, n - 1
            while i > open_at and text[i] == "\\":
                k += 1
                i -= 1
            if k % 2 == 1:
                n += 1
                continue
            if text[n - 1] == " ":
                return ("NONE", "DL_SPACE")
            body = text[open_at + 1:n]
            if digit and not digit_body_ok(body):
                return ("NONE", "DL_DIGIT")
            nxt = text[n + 1] if n + 1 < len(text) else None
            if nxt is not None and nxt.isdigit():
                return ("NONE", "DL_NEXT")
            if digit and nxt is not None and _is_latin_greek_num(nxt):
                return ("NONE", "DL_NEXT")
            return n
        n += 1
    return ("NONE", "DL_NOCLOSE")


# ---- 走査 ---------------------------------------------------------------------------------------

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
DISPLAY_ONE_LINE = re.compile(r"^\s*(?:>\s?)*\s*\$\$(.+?)\$\$\s*$")     # 引用と箇条書きの中の別の行も含む
DISPLAY_FENCE = re.compile(r"^\s*(?:>\s?)*\s*\$\$\s*$")
BRACKET_LINE = re.compile(r"^\s*\\\[(.+)\\\]\s*$")
DD_SPAN = re.compile(r"\$\$(?!\$)([^$\n]+?)\$\$(?!\$)")


def bracket_line_drawn(line: str) -> bool:
    """本体 `mx`: 1 行に収まって別の行に在る `\\[…\\]` が描かれる形か (`\\` + 記号 を除いた中身に記号が要る)。"""
    m = BRACKET_LINE.match(line)
    if not m or len(m.group(1)) > R_MAX or "\\]" in m.group(1):
        return False
    body = m.group(1)
    return not has_bad_escape(body) and not flag_like(body) and bool(L_DISPLAY.search(PUNCT_ESC.sub(" ", body)))

HINT = {
    "BS_PREV": "`\\(` の直前に半角空白を 1 つ入れる (読点・句点・括弧・日本語の直後は不可)",
    "BS_NOSYM": "中身に記号が無い (`\\,` `\\{` は数えない): 添字は `{}` を付ける (`\\(E_{I}\\)`)、 1 文字と `x\\,y` は `$…$`、 `1/b` `K(t)` は丸ごと `{}` で包む (`\\({1/b}\\)`)、 数は地の文の文字",
    "BS_FLAG": "空白の後の `-x` は CLI の flag と見なされる: `{-}x` と書くか `\\英字` を中に入れる",
    "BS_BAD_ESC": "中身に `$`・backtick・`\\(`・`\\|` `\\.` `\\+` `\\*` `\\?` `\\数字` を入れない (ノルムは `\\lVert v\\rVert`)",
    "BS_LONG": "中身が 200 文字超: 分けるか `$$…$$` に出す",
    "BS_NOCLOSE": "同じ行に `\\)` が無い: 1 行に収める",
    "BS_EMPTY": "中身が空",
    "BRACKET": "`\\[…\\]` は、 1 行に収まって別の行に在り、 記号を含むときしか描かれない: `$$…$$` にする",
    "DL_OPEN": "開き `$` の直後が空白・`$`・行末 (`$ x $` は不可)",
    "DL_SPACE": "`$` の内側に空白を置かない",
    "DL_NOCLOSE": "同じ行に閉じ `$` が無い",
    "DL_PREV": "開き `$` のすぐ前に半角の英数字・`/` `=` `>` などがある (前は空白・`(`・`[`・日本語の字だけ): 前に半角空白を入れる",
    "DL_NEXT": "閉じ `$` のすぐ後に半角の英数字・`/` `=` `(` などがある (後は空白・句読点・`-`・日本語の字だけ): 後に半角空白を入れる",
    "DD_INLINE": "文の途中の `$$…$$` は描かれない: `\\(…\\)` か `$…$` にするか、 別の行に出す",
    "DD_NOSYM": "別の行の `$$…$$` に記号が無い: `$x$` と書くか、 3 行 (`$$`・式・`$$`) に分ける",
    "DL_DIGIT": "数字で始まる `$…$` は「数と四則の式」 か「`\\ { } ^ _ = < >` を含む式」 だけ (`$5 dollars$` 形・末尾演算子は不可): `\\(…\\)` に",
    "DL_SHEET": "`$A$1` 形は表の参照と見なされる",
    "DL_LONG": "中身が 60 文字超 (`_{…}` や `\\cmd{…}` があれば 200 文字まで): `\\(…\\)` にする",
    "DL_BAD_ESC": "中身に `$`・backtick・`\\(`・`\\|` `\\.` `\\+` `\\*` `\\?` `\\数字` を入れない",
    "DL_TAIL": "末尾が演算子・`,`・`:`・開き括弧・`\\`: `\\(…\\)` にするか式を閉じる",
    "DL_CODE": "code らしい並び (`&&` `@` `#` `\"` `=~` 空白後の `'` 末尾 `!`): `\\(…\\)` にする",
    "DL_MD": "`**` `__` `~~` `](` や HTML tag を含む: `\\(…\\)` にする",
    "DL_UNBAL": "括弧・`{}`・`|` が釣り合わない: `\\(…\\)` にするか閉じる",
    "DL_BRACE": "`{` で始まる中身は不可: `\\(…\\)` にする",
    "DL_PAREN": "`(` で始まる中身は数式か `\\英字`/`^` 持ちに限る: `\\(…\\)` にする",
    "DL_NOSYM": "記号が無い (`$P_D$` `$E_I$` `$[0,1]$` `$xy$`): 添字は `{}` を付ける (`$E_{I}$`)、 `1/b` `xy` `[0,1]` は `\\(…\\)` に入れて丸ごと `{}` で包む (`\\({1/b}\\)`。 包まない `\\(1/b\\)` は落ちる)、 数は地の文",
    "DL_PROSE": "`{}` の外に英字 4 連続・CJK・`%` がある: `\\(…\\)` にするか `\\mathrm{…}` で包む",
    "TABLE_PIPE": "表のセルの区切りにくっついた数式の中に `|` がある (ファイル欄ではセルの区切りに取られる): 式の前後に半角空白を入れ、 縦棒は `\\mid` か `\\vert`",
    "UNKNOWN_CMD": "アプリが知らない命令は、 名前がそのまま字で出る: 原稿の独自の命令は標準の命令に開く "
                   "(`\\bs v` → `\\boldsymbol{v}`、 `T_\\tx a` → `T_{\\text{a}}`)。 命令そのものの話なら backtick に入れる",
    "GLUED_CMD": "命令に次の字がくっついて、 存在しない名になっている (名がそのまま字で出る): 空白か `\\` を入れる。 別の repo で定義した命令なら、 "
                 "md に `<!-- math-macros: \\名前 -->` と 1 行書く",
    "TEX_REF": "式の外の参照の命令は、 そのまま字で出る: 読む形に直す (`\\ref` `\\eqref` は番号か節の名、 `\\cite` は著者と年、 `~` は空白)。 "
               "命令そのものの話なら backtick、 source の字のままを見せるなら code block に入れる (そのときの追記は、 その旨の 1 行でよい)",
    "CODE_SPAN": "式が backtick (inline code) の中にある = code の中は描かれず生の TeX のまま出る: backtick を外し、 `\\(` の直前に半角空白を置いて書く (TeX の書き方そのものを code で示したのなら、 追記はその旨の 1 行でよい)",
    "MSG_NO_KATEX": "返事に `\\(…\\)` が無く、 `$…$` も記号を含む形が 1 つも無い: この返事の `$…$` は全部生表示になる",
}


def _is_table_row(line: str) -> bool:
    return line.lstrip().startswith("|")


def scan(text: str, in_file: bool = False) -> list[dict]:
    """Markdown を本体の順で走査し、 生表示になる式と、 字のまま出る命令を列挙する。 in_file = ファイル欄で開く md
    (知らない命令は、 くっついた形だけを `GLUED_CMD` で出す。 参照の命令は見ない)。"""
    findings: list[dict] = []
    lines = text.split("\n")
    in_fence: str | None = None
    in_display = math_fence = False
    offset = 0

    def unknown(body: str, lineno: int, at: int, span: str) -> None:
        names = glued_commands(body) if in_file else unknown_commands(body)
        if names:
            findings.append({"line": lineno, "at": at, "code": "GLUED_CMD" if in_file else "UNKNOWN_CMD", "span": span, "names": names})

    for lineno, line in enumerate(lines, 1):
        start = offset
        offset += len(line) + 1
        m = FENCE.match(line)
        if in_fence is not None:
            if m and m.group(1)[0] == in_fence[0] and len(m.group(1)) >= len(in_fence) and line.strip() == m.group(1):
                in_fence, math_fence = None, False
            elif math_fence:
                unknown(line, lineno, start, line.strip())
            continue
        if m:
            in_fence, math_fence = m.group(1), line.strip()[len(m.group(1)):].strip() == "math"
            continue
        if DISPLAY_FENCE.match(line):
            in_display = not in_display
            continue
        if in_display:
            unknown(line, lineno, start, line.strip())
            continue
        m = DISPLAY_ONE_LINE.match(line)
        if m and "$$" not in m.group(1):
            if not L_DISPLAY.search(m.group(1)):
                findings.append({"line": lineno, "at": start, "code": "DD_NOSYM", "span": line.strip()})
            else:
                unknown(m.group(1), lineno, start, line.strip())
            continue
        if bracket_line_drawn(line):
            unknown(line, lineno, start, line.strip())
            continue
        _scan_inline(text, start, start + len(line), lineno, _is_table_row(line), findings, in_file, unknown)
    # 本体 `oR`: `\(`+`\)` も `\[`+`\]` も display (`$$` の対・1 行の `$$…$$`・```math) も `KI` 形の `$…$` も無い返事は KaTeX を読まない
    if (not ("\\(" in text and "\\)" in text) and not ("\\[" in text and "\\]" in text)
            and not _has_display(text) and not TI_MSG.search(text)
            and any(f["code"].startswith("DL_") for f in findings)):
        findings.append({"line": 0, "code": "MSG_NO_KATEX", "span": ""})
    return findings


def _has_display(text: str) -> bool:
    if re.search(r"(?:`{3}|~{3})math\b", text):
        return True
    for m in re.finditer(r"^ {0,3}\$\$(.*)\$\$\s*$", text, re.M):
        if L_DISPLAY.search(m.group(1)):
            return True
    return len(re.findall(r"^ {0,3}\$\$+\s*$", text, re.M)) >= 2


def code_span_math(content: str):
    """inline code の中身が、 code の外に書けば描かれる 1 つの `\\(…\\)` か。 返り値 = (式, 中身が空白で始まるか) か None。
    中身が `…` だけの `\\(…\\)` (書き方の言及) と、 外に書いても guard に落ちる式 (`\\(K\\)`) は None。"""
    core = content.strip()
    if not (core.startswith("\\(") and core.endswith("\\)")) or core.count("\\(") != 1 or core.count("\\)") != 1:
        return None
    body = core[2:-2]
    if not body.strip() or body.strip() in ELLIPSIS_BODY:
        return None
    if backslash_guard(" " + core, 1, body) is not None:
        return None
    return core, content[:1] == " "


WRAP_TEX = re.compile(r"\\[A-Za-z]|[\^_]")


def _wraps(text: str, u: int, hi: int) -> bool:
    """閉じの無い `$` が、 次の行の `$` で閉じるつもりの数式か (行をまたぐ式は描かれない)。"""
    tail = text[u + 1:hi]
    if not tail or tail[0].isspace() or "`" in tail or not WRAP_TEX.search(tail):
        return False
    end = text.find("\n", hi + 1)
    return "$" in text[hi + 1:end if end != -1 else len(text)]


def _scan_inline(text: str, lo: int, hi: int, lineno: int, table: bool, findings: list[dict], in_file: bool, unknown) -> None:
    u = lo
    skip_bs_until = -1          # 本体 `p`: この行で閉じの無い `\(` を見た後は `\(` を見ない
    remembered_close = -1       # 本体 `v`: guard に落ちた `\(` の閉じを次の `\(` が再利用する
    rejected_closes: set[int] = set()   # guard に落ちた `$…$` の閉じ = 次の開きになるが、 その連鎖は報告しない
    while u < hi:
        ch = text[u]
        if ch == "`":
            k = u
            while k < hi and text[k] == "`":
                k += 1
            run = text[u:k]
            close = text.find(run, k, hi)
            while close != -1 and (close + len(run) < hi and text[close + len(run)] == "`"):
                j = close
                while j < hi and text[j] == "`":
                    j += 1
                close = text.find(run, j, hi)
            if close != -1:
                m = code_span_math(text[k:close])
                if m:
                    findings.append({"line": lineno, "at": u, "code": "CODE_SPAN", "span": text[u:close + len(run)],
                                     "lead": m[1]})
            u = close + len(run) if close != -1 else k
            continue
        if ch == "$":
            m = DD_SPAN.match(text, u, hi) if (u == lo or text[u - 1] != "$") else None
            if m:          # 文の途中の `$$…$$` (別の行に在るものは scan が先に見ている)
                if MATHY.search(m.group(1)) or "=" in m.group(1):
                    findings.append({"line": lineno, "at": u, "code": "DD_INLINE", "span": m.group(0)})
                u = m.end()
                continue
            chained = u in rejected_closes
            r = find_dollar_close(text, u)
            if isinstance(r, tuple):
                # 本体は `$` を文字として 1 つ進む。 閉じが無い等の理由は、 $ の対が意図された形の時だけ報告する
                # (`$ x $` = 開きの直後が空白で、 同じ行に閉じの `$` がある / 閉じの無い `$` の直後が英字か `\`)
                # 数字で始まる `$5` は通貨の形なので、 閉じの事情 (空白の後の `$3` 等) は報告しない
                digit_open = u + 1 < hi and text[u + 1].isdigit()
                open_space = (r[1] == "DL_OPEN" and u + 1 < hi and text[u + 1] == " "
                              and text.find("$", u + 2, hi) != -1 and not chained)
                shell_var = _shell_var_like(text, u, hi)
                if _non_math_dollar(text, u, hi):
                    u += 1
                    continue
                if open_space or (not chained and not digit_open and not shell_var
                                  and (r[1] in ("DL_SPACE", "DL_NEXT")
                                       or (r[1] == "DL_NOCLOSE" and (_looks_like_math_open(text, u, hi)
                                                                     or (in_file and _wraps(text, u, hi)))))) \
                        or (not chained and r[1] == "DL_DIGIT"):
                    findings.append({"line": lineno, "at": u, "code": r[1], "span": text[u:min(hi, u + 40)]})
                u += 1
                continue
            code = dollar_guard(text, u, r)
            if code == "DL_PREV" and table and char_before(text, u) == "|":      # セルの頭は文頭と同じ
                code = "TABLE_PIPE" if in_file and "|" in text[u + 1:r] else None if _after_ok(text, r + 1) else "DL_NEXT"
            span = text[u:r + 1]
            if code:
                if not chained and not _non_math_dollar(text, u, hi, r):
                    findings.append({"line": lineno, "at": u, "code": code, "span": span})
                rejected_closes.add(r)
                u += 1
                continue
            if not chained:
                unknown(text[u + 1:r], lineno, u, span)
            u = r + 1
            continue
        if ch == "\\":
            if u + 1 >= hi:
                u += 1
                continue
            nxt = text[u + 1]
            if nxt == "(" and u >= skip_bs_until:
                r = remembered_close if remembered_close > u + 2 else find_backslash_close(text, u)
                if r == "NONE":
                    skip_bs_until = hi
                    findings.append({"line": lineno, "at": u, "code": "BS_NOCLOSE", "span": text[u:min(hi, u + 40)]})
                    u += 2
                    continue
                if r == "EMPTY":
                    findings.append({"line": lineno, "at": u, "code": "BS_EMPTY", "span": text[u:u + 4]})
                    u += 2
                    continue
                body = text[u + 2:r]
                code = backslash_guard(text, u, body)
                if code == "BS_PREV" and table and char_before(text, u) == "|":
                    code = "TABLE_PIPE" if in_file and "|" in body else backslash_guard(" " + text[u:r + 2], 1, body)
                span = text[u:r + 2]
                if code:
                    extra = {"prev": char_before(text, u)} if code == "BS_PREV" else {}
                    findings.append({"line": lineno, "at": u, "code": code, "span": span, **extra})
                    remembered_close = r
                    u += 2
                    continue
                unknown(body, lineno, u, span)
                u = r + 2
                continue
            if nxt == "[":
                close = text.find("\\]", u + 2, hi)
                findings.append({"line": lineno, "at": u, "code": "BRACKET", "span": text[u:(close + 2 if close != -1 else min(hi, u + 40))]})
                u = close + 2 if close != -1 else u + 2
                continue
            ref = None if in_file else TEX_REF.match(text, u, hi)
            if ref:
                close = text.find("}", ref.end(), hi)
                findings.append({"line": lineno, "at": u, "code": "TEX_REF", "span": text[u:(close + 1 if close != -1 else hi)]})
                u = ref.end()
                continue
            u += 2
            continue
        u += 1


SHELL_VAR = re.compile(r"[A-Za-z_][A-Za-z0-9_]+")


def _shell_var_like(text: str, u: int, hi: int) -> bool:
    """`$` の直後が 2 文字以上の識別子で、 その後が数式の続き (`^` `{` `(` `\\` `_`) でない = shell の変数の形 (`$HOME/x` `$CODE_DIR`)。
    この形の `$` の対・閉じの事情は報告しない (本体の guard に落ちて地の文の文字のまま出る = 直すものが無い)。 1 文字の `$x` は数式として扱う。"""
    m = SHELL_VAR.match(text, u + 1, hi)
    if not m:
        return False
    nxt = text[m.end()] if m.end() < hi else ""
    return nxt not in ("^", "{", "(", "\\")


def _looks_like_math_open(text: str, u: int, hi: int) -> bool:
    """閉じの無い `$` を報告するのは、 数式を書き始めた形のときだけ = 直後が `\\`、 または直後の語 (空白・引用符・`/` まで) に
    `\\` `^` `{` がある (`$\\alpha` `$x^2`)。 通貨の `$5` と、 識別子だけの語 (shell の変数 `$s"` `$HOME/x` `$CODE_DIR`) は拾わない =
    閉じの無い 1 個の `$` は地の文の文字として出るので、 数式の形でなければ直すものが無い (実測: 引用した command の `$s` で誤検出)。"""
    nxt = text[u + 1] if u + 1 < hi else ""
    if not nxt or not (nxt == "\\" or nxt.isalpha()):
        return False
    if nxt == "\\":
        return True
    j = u + 1
    while j < hi and not text[j].isspace() and text[j] not in "\"'`/,;:)]}":
        if text[j] in "\\^{":
            return True
        j += 1
    return False


# ---- 数式でない `$` (金額・shell の変数・地の文の `$$`・書き方の言及) --------------------------------
# 本体の guard に落ちて生の `$` のまま出るのが書き手の意図なので、 報告もせず (Stop)、 書き換えもしない (表示)。

CURRENCY_HEAD = re.compile(r"\$\d[\d.,]*(?:[kKmMbB]n?)?(?=/\$|/\s|/[^\x00-\x7f]|\s+(?:[^\W\d_]{2}|[^\x00-\x7f])|\s*[(（]|[^\x00-\x7f]|[、。,;:)）]|\s*$)")
# 数の後ろに付けた `$` (`40$ to 25$`。 英語の原文の引用に出る): 直前が数字で、 直後が空白・句読点・閉じ括弧・行末
CURRENCY_TAIL_NEXT = set("、。,;:)）」』\"'")
SHELL_UPPER = re.compile(r"[A-Z_][A-Z0-9_]+")
ELLIPSIS_BODY = {"…", "...", "⋯", "……"}


def _non_math_dollar(text: str, u: int, hi: int, close=None) -> bool:
    """位置 u の `$` が数式として書かれていないか。
    - 金額: `$4/$20` `$10/$50 で` `$5 dollars` `$5/月` `$30 と` `$12 (送料込み)` (数の後が `/$`・`/`+空白か日本語の字・空白+語・括弧・日本語・
      句読点・行末)。 数の後ろに付けた `$` (`40$ to 25$`) も金額 (直前が数字で、 直後が空白・句読点・閉じ括弧・行末)。
      `$46.0$` `$30$` (閉じの `$` が続く) は数式として書いた数 = 金額にしない
      (実測: 括弧が続く金額が同じ行の後ろの `$` と組になり、 数の後ろに付けた `$` の開きが空白の前に置かれ、
      どちらも数式として差し戻した)
    - shell の変数: `$CACHE/x` `$CODE_DIR` (大文字の名前で、 最初の `_` までが 3 文字以上) と、 後ろが引用符・`}` の識別子
      (`"$file"`)。 直後が `$` `^` `{` `(` `\\` `_` なら数式 (`$AB$` `$E_I(\\boldsymbol P)…$` `$P_{\\mathrm D}$`)。
      小文字の `$dE/dx$` は数式 (`/` だけでは shell と見なさない)
    - 地の文の `$$`: 隣が `$` で、 その組の後が空白か行末 (`Close $$ and`)。 行の途中の `$$x^2$$` は除く
    - 中身が省略記号だけ: `$…$` (書き方の言及)"""
    if CURRENCY_HEAD.match(text, u, hi):
        return True
    if u > 0 and text[u - 1].isdigit() and (u + 1 >= hi or text[u + 1].isspace() or text[u + 1] in CURRENCY_TAIL_NEXT):
        return True
    m = SHELL_VAR.match(text, u + 1, hi)
    if m:
        ident = m.group(0)
        nxt = text[m.end()] if m.end() < hi else ""
        if nxt not in ("$", "^", "{", "(", "\\", "_"):
            if SHELL_UPPER.fullmatch(ident) and len(ident.split("_")[0]) >= 3:
                return True
            if nxt in ('"', "'", "}"):
                return True
    if (u > 0 and text[u - 1] == "$") or (u + 1 < hi and text[u + 1] == "$"):
        j = u + 2 if (u + 1 < hi and text[u + 1] == "$") else u + 1
        if j >= hi or text[j].isspace():
            return True
    if close is not None and text[u + 1:close].strip() in ELLIPSIS_BODY:
        return True
    return False


# ---- 表示で直す書き換え (MessageDisplay の chat-math-display-fix.py と、 Stop の「直した形」 の案内が使う) ------
# 意味を変えない書き換えだけ: 区切りの付け替え (`$…$` → 直前に空白の `\(…\)`)・1 文字の添字と上付きに `{}`・
# `\(` の前の空白・`\[…\]` を `$$…$$`・数だけの式を地の文へ・記号の無い式 (`1/b`) を丸ごと `{}` で包む・
# `\|` を同じ字の命令へ。 直した行を同じ判定式に通し、
# 良くなるとき (`_progress`) だけ採る。 直せない式と数式でない `$` は触らない。

NUMBER_ONLY = re.compile(r"-?\d+(?:[.,]\d+)*")
SCRIPT_ONE = re.compile(r"(?<!\\)([_^])([A-Za-z0-9])")
FIXABLE = {"DL_LONG", "DL_NOSYM", "DL_SPACE", "DL_OPEN", "DL_NEXT", "DL_PREV", "DD_INLINE", "DL_PROSE", "DL_PAREN", "DL_BRACE", "DL_TAIL",
           "DL_UNBAL", "DL_BAD_ESC", "DL_DIGIT", "DL_MD", "DL_CODE", "BS_PREV", "BS_NOSYM", "BS_BAD_ESC", "BS_FLAG", "BRACKET", "CODE_SPAN"}
MATHY = re.compile(r"[\\^_]")


def brace_scripts(body: str) -> str:
    """`E_I` `m^2` `x_1` の 1 文字の添字・上付きを `{}` で包む (`E_{I}`)。 描かれ方は同じで、 記号の条件を満たす。
    `_\\cmd` は包まない (`_\\mathrm{D}` を `_{\\mathrm}{D}` に壊さない)。"""
    return SCRIPT_ONE.sub(r"\1{\2}", body)


WRAP_NOT = re.compile(r"[A-Za-z]{4,}|[A-Z]{3,}")


def wrap_plain(body: str):
    """記号の無い式 (`1/b` `ee` `[0,1]`) を丸ごと `{}` で包んだ中身。 `\\(…\\)` に入れると記号の条件を満たし、 組まれ方は同じ
    (アプリ 20.3155.1 の返事の部品に 27 の形を描かせて確かめた)。 数式か決められない中身は None = 日本語の字・英字 4 連続 (語)・
    大文字 3 連続 (shell の変数)・釣り合わない `{}`。"""
    bare = COMMAND.sub(" ", body)
    if not body or WRAP_NOT.search(bare) or any(_is_cjk(c) or c in "、。，．・「」（）！？" for c in bare):
        return None
    if bare.count("{") != bare.count("}"):
        return None
    return "{" + body + "}"


def pipe_commands(body: str, table: bool) -> str:
    """`\\|` を同じ字の命令に替える: 表の行では Markdown の `\\|` = 縦棒 1 本 = `\\vert`、 表の外では TeX の `\\|` = 二重の縦棒 = `\\Vert`。"""
    return re.sub(r"(?<!\\)\\\|", lambda m: "\\vert " if table else "\\Vert ", body)


def _line_findings(line: str) -> list[dict]:
    """書き換えの前後で数える、 描かれない式。 字のまま出る命令 (`TEX_CODES`) は入れない: 長い `$…$` を `\\(…\\)` にすると、 描かれた式の中の
    知らない命令がそこで初めて見つかり、 数が減らないとして直しを取り消してしまう。"""
    return [f for f in scan(line) if f.get("line") != 0 and f["code"] not in TEX_CODES]


SPOT = "\0"


def _marks_before(line: str, pos: int) -> str:
    """pos のすぐ前の、 同じ強調の記号の並び (`**` `*` `__` `~~`)。 `\\*` (字の `*`) は記号に数えない。"""
    if pos == 0 or line[pos - 1] not in ZT_MARKERS:
        return ""
    k = pos
    while k > 0 and line[k - 1] == line[pos - 1]:
        k -= 1
    return "" if k > 0 and line[k - 1] == "\\" else line[k:pos]


def _space_before(line: str, pos: int) -> str:
    """`\\(` を pos に置くとき、 前に足すもの: 要らなければ空、 強調の記号のすぐ後なら SPOT、 ほかは空白。"""
    if pos == 0 or line[pos - 1] in HT_BEFORE_BS:
        return ""
    return SPOT if _marks_before(line, pos) else " "


def _raw_candidates(line: str, f: dict, chained: bool = False):
    """(開始, 終了, [置き換えの候補]) か None。 すぐ前が強調の記号 (`**` など) の `\\(…\\)` の候補は、 空白の要る所に SPOT を置いて返す
    (空白をどこに置くかは `_fix_candidates` が決める)。 chained = 同じ行の前の方に直せなかった式がある: その `$` の相手がずれて、 式と式の間の
    文を式と読んでいることがあるので、 `$…$` の中身を丸ごと式にする候補 (`wrap_plain`) を出さない。"""
    code, at, span = f["code"], f.get("at", -1), f["span"]
    if code == "CODE_SPAN":
        # backtick を外すのは、 中身が空白で始まる形 (規則の例 ` \( … \)` を写した形) だけ。 他の code は書き手の意図が読めない
        if at < 0 or not f.get("lead") or line[at:at + len(span)] != span:
            return None
        m = code_span_math(span.strip("`"))
        if not m:
            return None
        return at, at + len(span), [_space_before(line, at) + m[0]]
    if at < 0 or line[at:at + 1] not in ("$", "\\"):
        return None

    if code.startswith("BS_"):
        if not (span.startswith("\\(") and span.endswith("\\)")):
            return None
        body = span[2:-2]
        core = body.strip()
        sp = _space_before(line, at)
        b2 = brace_scripts(body)
        if code == "BS_FLAG":
            b2 = re.sub(r"(^|\s)-", r"\1{-}", b2)
        cands = []
        if NUMBER_ONLY.fullmatch(core):
            cands.append(core)
        if code == "BS_BAD_ESC":
            return at, at + len(span), [sp + "\\(" + pipe_commands(b2, _is_table_row(line)) + "\\)"]
        cands += [sp + "\\(" + b2 + "\\)", sp + "\\(" + body + "\\)", "$" + brace_scripts(core) + "$",
                  "$" + re.sub(r",(?=\S)", ", ", brace_scripts(core)) + "$"]
        wrapped = wrap_plain(core) if code == "BS_NOSYM" else None
        if wrapped:
            cands.append(sp + "\\(" + wrapped + "\\)")
        return at, at + len(span), cands
    if code == "BRACKET":
        if not span.endswith("\\]"):
            return None
        body = span[2:-2].strip()
        if line.strip() == span.strip():
            return at, at + len(span), ["$$" + body + "$$"]
        return at, at + len(span), [_space_before(line, at) + "\\(" + body + "\\)"]
    if code == "DD_INLINE":
        body = span[2:-2].strip()
        return at, at + len(span), [_space_before(line, at) + "\\(" + brace_scripts(body) + "\\)", "$" + brace_scripts(body) + "$"]
    if code == "DL_PREV":
        # 引用符の中の式は、 引用符の外側の字も条件に入る = 中身を `\\(…\\)` に替えても引用符がすぐ前に在って落ちるので触らない
        if at > 0 and line[at - 1] in "\"'":
            return None
        return at, at, [" "]
    if not code.startswith("DL_"):
        return None
    if code == "DL_DIGIT":          # 数と単位 (`$2\,$s`): 末尾の `\,` で閉じの `$` が認められない。 数と空きだけなので、 相手の `$` は決まる
        m = re.match(r"\$(-?\d[\d.]*\\[,;:])\$", line[at:])
        return (at, at + m.end(), [_space_before(line, at) + "\\({" + m.group(1) + "}\\)"]) if m else None
    closed = len(span) >= 2 and span.startswith("$") and span.endswith("$") and code not in ("DL_OPEN", "DL_NEXT")
    if closed:
        start, end, body = at, at + len(span), span[1:-1]
    else:
        close = line.find("$", at + 1)
        if close == -1:
            return None
        if code == "DL_NEXT":
            return close + 1, close + 1, [" "]
        start, end, body = at, close + 1, line[at + 1:close]
    if code in ("DL_TAIL", "DL_UNBAL", "DL_MD", "DL_CODE") and not MATHY.search(body):
        return None
    if code in ("DL_MD", "DL_CODE") and (chained or any(_is_cjk(c) for c in body)):
        return None
    core = body.strip()
    b2 = brace_scripts(core)
    cands = []
    if NUMBER_ONLY.fullmatch(core):
        cands.append(core)
    if code == "DL_BAD_ESC":
        b2 = pipe_commands(b2, _is_table_row(line))
    cands += ["$" + b2 + "$", "$" + re.sub(r",(?=\S)", ", ", b2) + "$", _space_before(line, start) + "\\(" + b2 + "\\)"]
    wrapped = wrap_plain(core) if closed and not chained and code in ("DL_NOSYM", "DL_PAREN") else None
    if wrapped:
        cands.append(_space_before(line, start) + "\\(" + wrapped + "\\)")
    if code == "DL_LONG":           # `$…$` の長さの条件は版で変わった = 長い式は、 どの版でも描かれる `\(…\)` を先に試す
        cands = cands[::-1]
    return start, end, cands


def _fix_candidates(line: str, f: dict, chained: bool = False):
    """`_raw_candidates` の SPOT を、 強調を壊さない空白の置き方に開く。 開きの `**` のすぐ後に空白を置くと、 Markdown が太字と読まず
    `**` の字が画面に出る (実測)。 順に試す: 空白なし (`**` の前が空白か行頭なら描かれる) → 開きの記号の前に空白 → 記号の後に空白
    (閉じの `**` の後の式は、 これで描かれる)。"""
    cand = _raw_candidates(line, f, chained)
    if not cand or not any(o.startswith(SPOT) for o in cand[2]):
        return cand
    start, end, options = cand
    k = start - len(_marks_before(line, start))
    marks = line[k:start]
    leads = [marks]
    earlier = [m for m in re.findall(r"\*+|_+|~+", line[:k]) if m == marks]
    if len(earlier) % 2 == 0 and k > 0:
        leads.append(" " + marks)
    leads.append(marks + " ")
    out = []
    for o in options:
        out += [lead + o[1:] for lead in leads] if o.startswith(SPOT) else [marks + o]
    return k, end, out


def _progress(cur: list[dict], new: list[dict], f: dict, old_piece: str, piece: str, end: int) -> bool:
    """置き換えで良くなったか。 落ちる式の数が減るか、 数が同じでも、 置き換えた所までの数が減る (= 落ちた式の `$` が後ろの式と組になって
    隠れていた式が、 正しい組に戻って見えた。 1 行に落ちる式が 2 つある形)。 `$` の数の偶奇が変わる置き換えは、 後ろの組をずらすので数だけで見る。"""
    if len(new) < len(cur):
        return True
    if (old_piece.count("$") - piece.count("$")) % 2:
        return False
    limit = max(end, f.get("at", 0) + 1)
    moved = limit + len(piece) - len(old_piece)
    return sum(x.get("at", 0) < moved for x in new) < sum(x.get("at", 0) < limit for x in cur)


def fix_line(line: str):
    """1 行の落ちる式を直す。 返り値 = (直した行, 直したもの [{code, old, new, span}], 直せなかった finding)。"""
    fixes, unfixed, tried = [], [], set()
    for _ in range(64):
        cur = _line_findings(line)
        todo = [f for f in cur if (f["code"], f.get("at"), f["span"]) not in tried]
        if not todo:
            break
        f = todo[0]
        cand = _fix_candidates(line, f, chained=bool(unfixed)) if f["code"] in FIXABLE else None
        if cand:
            s, e, options = cand
            for new_piece in options:
                new_line = line[:s] + new_piece + line[e:]
                if _progress(cur, _line_findings(new_line), f, line[s:e], new_piece, e):
                    old = line[s:e]
                    if old[:1] in ZT_MARKERS:           # 強調の記号ごと置き換えた: 案内には式だけを出す
                        old, new_piece = old.lstrip("*_~"), new_piece.lstrip(" *_~")
                    fixes.append({"code": f["code"], "old": old, "new": new_piece, "span": f["span"]})
                    line = new_line
                    break
            else:
                cand = None
        if not cand:
            tried.add((f["code"], f.get("at"), f["span"]))
            unfixed.append(f)
    return line, fixes, unfixed


def fix_text(text: str, state: dict | None = None):
    """返事の Markdown を行ごとに直す (code block・`$$` block の中は触らない)。
    state = {"fence": 開いている code block の印 or None, "display": `$$` block の中か, "bracket": `\\[` を `$$` にした block の中か}
    (行のまとまりごとに呼ぶ対話の端末で、 前のまとまりから引き継ぐ)。 返り値 = (直した文, 直したもの, 直せなかった finding, state)。"""
    st = dict(state or {})
    fence, display, bracket = st.get("fence"), bool(st.get("display")), bool(st.get("bracket"))
    out, fixes, unfixed = [], [], []
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and line.strip() == m.group(1):
                fence = None
            out.append(line)
            continue
        if m:
            fence = m.group(1)
            out.append(line)
            continue
        stripped = line.strip()
        if bracket and stripped == "\\]":
            out.append(line.replace("\\]", "$$", 1))
            bracket = display = False
            fixes.append({"code": "BRACKET", "old": "\\]", "new": "$$", "span": "\\]"})
            continue
        if DISPLAY_FENCE.match(line):
            display = not display
            out.append(line)
            continue
        if display:
            out.append(line)
            continue
        if DISPLAY_ONE_LINE.match(line):
            out.append(line)
            continue
        if stripped == "\\[" and len(line) - len(line.lstrip(" ")) <= 3:
            out.append(line.replace("\\[", "$$", 1))
            bracket = display = True
            fixes.append({"code": "BRACKET", "old": "\\[", "new": "$$", "span": "\\["})
            continue
        new_line, fx, ux = fix_line(line)
        out.append(new_line)
        fixes += fx
        unfixed += ux
    return "\n".join(out), fixes, unfixed, {"fence": fence, "display": display, "bracket": bracket}


# ---- transcript ----------------------------------------------------------------------------------

def _blocks(e: dict) -> list:
    c = (e.get("message") or {}).get("content")
    return c if isinstance(c, list) else []


def _is_real_user(e: dict) -> bool:
    if e.get("type") != "user":
        return False
    return not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in _blocks(e))


def load_entries(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            if isinstance(e, dict):
                out.append(e)
    return out


def entrypoint_of(entries: list[dict]) -> str | None:
    for e in entries:
        ep = e.get("entrypoint")
        if isinstance(ep, str) and ep:
            return ep
    return None


def turn_final_texts(entries: list[dict]) -> list[str]:
    """各 turn (実 user 行で区切る) の最終 assistant text。"""
    out, cur = [], ""
    for e in entries:
        if _is_real_user(e):
            if cur.strip():
                out.append(cur)
            cur = ""
        elif e.get("type") == "assistant":
            for b in _blocks(e):
                if isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip():
                    cur = b["text"]
    if cur.strip():
        out.append(cur)
    return out


def current_turn_text(entries: list[dict]) -> str:
    texts = turn_final_texts(entries)
    for i in range(len(entries) - 1, -1, -1):
        if _is_real_user(entries[i]):
            t = turn_final_texts(entries[i:])
            return t[-1] if t else ""
    return texts[-1] if texts else ""


OWN_MARK = "chat-math-render-guard:"
FEEDBACK_PREFIX = "Stop hook feedback:"
SESSION_ID_OK = re.compile(r"[A-Za-z0-9_-]{1,80}")
EVENTS_MAX_BYTES = 2 * 1024 * 1024


def _user_text(e: dict) -> str:
    c = (e.get("message") or {}).get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _last_user_index(entries: list[dict]):
    for i in range(len(entries) - 1, -1, -1):
        if _is_real_user(entries[i]):
            return i
    return None


def own_block_in_chain(entries: list[dict]):
    """stop_hook_active の Stop で、 今の続きの差し戻しの中に自分の差し戻し (OWN_MARK) があるか
    (conventions/hook-authoring.md#stop-hook-active-other-hooks)。 今の turn が差し戻しの行で始まっていなければ None (= 黙る)。"""
    idx = _last_user_index(entries)
    if idx is None or not _user_text(entries[idx]).lstrip().startswith(FEEDBACK_PREFIX):
        return None
    for i in range(idx, -1, -1):
        e = entries[i]
        if not _is_real_user(e):
            continue
        t = _user_text(e)
        if not t.lstrip().startswith(FEEDBACK_PREFIX):
            return False
        if OWN_MARK in t:
            return True
    return False


def display_marker_path(session_id: str):
    """表示の hook (chat-math-display-fix.py) がこの session で走った印。 同じ engine の下の hook は同じ TMPDIR を見る。"""
    if not isinstance(session_id, str) or not SESSION_ID_OK.fullmatch(session_id):
        return None
    return os.path.join(tempfile.gettempdir(), "chat-math-display-fix", session_id)


def display_hook_ran(session_id: str) -> bool:
    p = display_marker_path(session_id)
    return bool(p) and os.path.exists(p)


def first_time_in_window(session_id: str) -> bool:
    """表示の hook が全部直した返事を、 この窓で初めて止めるか (印を置いて True)。 印が置けなければ False (= 止めない)。"""
    p = display_marker_path(session_id)
    if not p or os.path.exists(p + ".told"):
        return False
    try:
        with open(p + ".told", "w", encoding="utf-8") as f:
            f.write("1")
        return True
    except OSError:
        return False


# ---- 返事が link した md (アプリのファイル欄で開く file) -------------------------------------------------
MD_LINK = re.compile(r"\]\(<?([^()<>\s]+?\.(?:md|markdown))(?::\d+(?:-\d+)?)?(?:#[^)>\s]*)?>?\)", re.I)
MD_MAX_AGE_DAYS = 7
MD_MAX_BYTES = 2_000_000
MD_SEEN_MAX = 500
# md は GitHub でも読まれる (`\\(…\\)` を描かず、 「`\\` + 記号」 の `\\` を落とす) ので、 直し方は返事と違う
MD_HINT = {
    "DL_LONG": "中身が 60 文字を超えている: 別の行に `$$` で置く。 表の中なら、 セルには式の名前を書き、 式は表のすぐ後に置く",
    "BS_LONG": "中身が 200 文字を超えている: 別の行に `$$` で置く",
    "DL_NOCLOSE": "式が行をまたいでいる: 1 行に収めるか、 別の行に `$$` で置く",
    "DL_NOSYM": "記号が無い: 添字は `$E_{I}$`、 組は `$(X, P)$` (コンマの後に空白)、 1 文字は `$x$`、 数は地の文",
    "BS_NOSYM": "記号が無い: `$x$`・`$E_{I}$`・`$(X, P)$` (コンマの後に空白) の形にする。 数は地の文",
    "DL_PAREN": "`(` で始まる式: 組は `$(X, P)$` (コンマの後に空白)。 `(N-1)` のような式は地の文の文字",
    "DL_BAD_ESC": "`\\|` などの「`\\` + 記号」 がある: ノルムは `\\lVert v\\rVert`",
    "BS_BAD_ESC": "`\\|` などの「`\\` + 記号」 がある: ノルムは `\\lVert v\\rVert`",
    "DD_INLINE": "文の途中の `$$…$$` は描かれない: `$…$` にするか、 別の行に出す",
    "BRACKET": "`\\[…\\]` は描かれないことがある: 別の行に `$$` で置く",
}


def md_suggestion(line: str, f: dict):
    """md の直した形 (どの画面でも描ける `$…$` に収まるときだけ)。 無ければ None。"""
    cand = _raw_candidates(line, f)
    span = f["span"]
    body = span[2:-2] if span.startswith(("\\(", "$$", "\\[")) else span[1:-1]
    options = list(cand[2]) if cand else []
    if cand and span[:1] in "$\\" and len(span) > 2 and f["code"] not in ("DL_PREV", "DL_NEXT"):
        options.insert(0, "$" + brace_scripts(body.strip()) + "$")
    before = len([x for x in scan(line) if x["line"]])
    for new in options:
        if "\\(" in new:
            continue
        new_line = line[:cand[0]] + new + line[cand[1]:]
        if len([x for x in scan(new_line) if x["line"]]) < before:
            s, e = max(0, cand[0] - 12), cand[0] + len(new) + 12
            return new if new.strip() else new_line[s:e].strip()
    return None


def md_findings(text: str, path: str | None = None) -> list[dict]:
    """ファイル欄で生になる式 (直した形 `fix` つき)。 code の中の式は、 file では書き方の引用が多いので見ない。
    path = md の場所 (くっついた命令の候補が在るときだけ、 同じ repo の定義を引く)。"""
    lines = text.split("\n")
    out = [f for f in scan(text, in_file=True) if f["line"] and f["code"] != "CODE_SPAN"]
    glued = [f for f in out if f["code"] == "GLUED_CMD"]
    if glued:
        macros = known_macros(text, path)
        for f in glued:
            f["names"] = [] if macros is None else [x for x in f["names"] if x[0][1:] not in macros]
            f["span"], f["fix"] = "・".join(n for n, _ in f["names"]), "・".join(x for _, x in f["names"])
        out = [f for f in out if f["code"] != "GLUED_CMD" or f["names"]]
    for f in out:
        if f["code"] == "GLUED_CMD":
            continue
        line = lines[f["line"] - 1]
        start = sum(len(x) + 1 for x in lines[:f["line"] - 1]) if "at" in f else 0
        f["fix"] = md_suggestion(line, dict(f, at=f["at"] - start)) if "at" in f else None
    return out


def md_lines(findings: list[dict], limit: int = 12) -> list[str]:
    out = []
    for f in findings[:limit]:
        span = f["span"].replace("\n", " ")
        out.append("  - L%d %s: %s%s" % (f["line"], f["code"], span if len(span) <= 70 else span[:67] + "…",
                                         " → " + f["fix"] if f.get("fix") else ""))
    if len(findings) > limit:
        out.append("  - … ほか %d 箇所 (全部 = python3 %s --check-md <file>)" % (len(findings) - limit, os.path.abspath(__file__)))
    for code in dict.fromkeys(f["code"] for f in findings):
        out.append("  直し方 %s: %s" % (code, MD_HINT.get(code) or HINT.get(code, "")))
    return out


def linked_md(text: str, entries: list[dict], cwd) -> list[str]:
    """返事の本文の link が指す、 実在する md の絶対 path。 相対 path は、 session を始めたフォルダ → 今のフォルダの順に探す。"""
    bases = [e.get("cwd") for e in entries if isinstance(e.get("cwd"), str)][:1] + ([cwd] if isinstance(cwd, str) else [])
    out: list[str] = []
    for raw in MD_LINK.findall(CODE_FENCED.sub("", text)):
        if re.match(r"[a-z][a-z0-9+.-]+:", raw, re.I):
            continue
        p = os.path.expanduser(urllib.parse.unquote(raw))
        for q in [p] if os.path.isabs(p) else [os.path.join(b, p) for b in bases]:
            if os.path.isfile(q):
                q = os.path.realpath(q)
                if q not in out:
                    out.append(q)
                break
    return out


CODE_FENCED = re.compile(r"^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}\1[ \t]*$|\Z)", re.M | re.S)


# 悪い例をわざと書く file (規則の文書・道具の索引・見本) は見ない。 ほかの file は、 中に `<!-- math-check: examples -->` を書けば見ない
MD_EXEMPT_DIRS = {"conventions", "hooks", "scripts", "examples"}
MD_EXEMPT_NAMES = {"CLAUDE.md", "AGENTS.md", "MEMORY.md"}
MD_EXEMPT_MARK = "<!-- math-check: examples -->"


def md_exempt(path: str, text: str = "") -> bool:
    return (os.path.basename(path) in MD_EXEMPT_NAMES or bool(MD_EXEMPT_DIRS & set(path.split(os.sep)[:-1]))
            or MD_EXEMPT_MARK in text)


def _md_seen_path():
    d = os.environ.get("CHAT_MATH_STATE_DIR") or os.path.expanduser("~/.claude/state")
    return os.path.join(d, "chat-math-md-seen.json") if os.path.isdir(d) else None


def new_md_problems(paths: list[str], now: float) -> list[tuple[str, list[dict]]]:
    """(path, 生になる式)。 7 日以内に変わった file だけ。 同じ file の同じ中身は 1 回だけ (機械全体で覚える)。"""
    store = _md_seen_path()
    if not store:
        return []
    try:
        with open(store, encoding="utf-8") as f:
            seen = json.load(f)
        if not isinstance(seen, dict):
            seen = {}
    except Exception:
        seen = {}
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            if now - st.st_mtime > MD_MAX_AGE_DAYS * 86400 or st.st_size > MD_MAX_BYTES:
                continue
            with open(p, "rb") as f:
                raw = f.read()
        except OSError:
            continue
        if b"\0" in raw[:64]:
            continue
        digest = hashlib.sha256(raw).hexdigest()[:16]
        if seen.get(p) == digest:
            continue
        body = raw.decode("utf-8", "replace")
        fs = [] if md_exempt(p, body) else md_findings(body, p)
        if fs:
            out.append((p, fs))
            seen.pop(p, None)
            seen[p] = digest
    if out:
        try:
            tmp = store + ".%d.tmp" % os.getpid()
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(list(seen.items())[-MD_SEEN_MAX:]), f, ensure_ascii=False)
            os.replace(tmp, store)
        except OSError:
            return []           # 覚えられないなら止めない (同じ file で止め続けないため)
    return out


def build_md_reason(problems: list[tuple[str, list[dict]]]) -> str:
    n = sum(len(fs) for _, fs in problems)
    out = ["%s この返事が link した md に、 アプリのファイル欄で数式として描かれず、 生の文字で出る式が %d 箇所ある "
           "(本体 19.39161.7 の判定式で検査。 ブラウザで開く表示では描ける)。 自分が直してよい file なら直し、 返事には "
           "「どの file の何を直したか」 を 1 行だけ足す。 直す担当でない窓・検収中の file なら直さず、 "
           "生で出る行があることを 1 行足せば通る。 そのとき user がいま読む返事なら、 ブラウザにも開く (claude-config の "
           "scripts/preview-md-math.sh。 そちらでは描ける)。 user が見ていない窓 (依頼で動く子など) では開かない。 返事の全文は出し直さない:"
           % (OWN_MARK, n)]
    for p, fs in problems:
        out.append("%s (%d 箇所)%s" % (p, len(fs), " = 数が多い。 今回書いた行・直した行だけ直し、 残りがあることを 1 行足す"
                                        if len(fs) > 15 else ""))
        out += md_lines(fs)
    out.append("md の式の書き方の正本 = claude-config/conventions/chat-math-rendering.md#math-in-md-files。 "
               "同じ中身の file では、 もう止めない。")
    return "\n".join(out)


def record_event(session_id: str, kind: str, n: int) -> None:
    """計器: 差し戻し・差し戻しの後に残った式・表示で直した式の数を足す (効いたかの前後比較に使う)。 失敗は黙る。"""
    try:
        d = os.environ.get("CHAT_MATH_STATE_DIR") or os.path.expanduser("~/.claude/state")
        if not os.path.isdir(d):
            return
        p = os.path.join(d, "chat-math-events.jsonl")
        if os.path.exists(p) and os.path.getsize(p) > EVENTS_MAX_BYTES:
            return
        sid = session_id[:8] if isinstance(session_id, str) else ""
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(time.time()), "session": sid, "kind": kind, "n": n}) + "\n")
    except Exception:
        pass


def build_reason(findings: list[dict], suggestions: dict | None = None, told_once: bool = False) -> str:
    suggestions = suggestions or {}
    if told_once:
        head = ("%s この返事の数式のうち次の %d 箇所は、 描けない形で書かれている (本体 19.39161.7 の判定式で検査)。 画面には表示の "
                "hook が直した文を送ったが、 会話記録は元の形のままで、 窓を開き直すと元の形で出る見込みがある。 この窓で知らせるのは "
                "この 1 回だけ = 以後の返事は、 下の直した形で書く。 返事の全文は出し直さない。 崩れた式だけを、 どの文の式かを添えて"
                "直した形で並べる短い追記を書く:")
    else:
        head = ("%s この返事の次の %d 箇所は、 Code タブで TeX の字がそのまま表示された (本体 19.39161.7 の判定式で検査)。 "
                "返事の全文は出し直さない。 崩れた式だけを、 どの文の式かを添えて直した形で並べる短い追記を書く:")
    lines = [head % (OWN_MARK, len(findings))]
    by_code: dict[str, int] = {}
    for f in findings[:40]:
        span = f["span"].replace("\n", " ")
        if len(span) > 60:
            span = span[:57] + "…"
        prev = ""
        if f["code"] == "BS_PREV":
            p = f.get("prev")
            prev = " (直前の文字 = %s)" % ("文頭" if p is None else repr(p))
        if f.get("names"):
            prev = " (知らない命令 = %s)" % " ".join(f["names"][:8])
        fixed = suggestions.get(f["span"])
        tail = " → 直した形 (backtick に入れずにそのまま書く): %s" % fixed.strip() if fixed else ""
        lines.append("  - L%d %s: %s%s%s" % (f["line"], f["code"], span, prev, tail))
        by_code[f["code"]] = by_code.get(f["code"], 0) + 1
    if len(findings) > 40:
        lines.append("  - … ほか %d 箇所" % (len(findings) - 40))
        for f in findings[40:]:
            by_code[f["code"]] = by_code.get(f["code"], 0) + 1
    lines.append("直し方:")
    for code in by_code:
        lines.append("  - %s (%d): %s" % (code, by_code[code], HINT.get(code, "")))
    if TEX_CODES & set(by_code):
        lines.append("原稿の文の引き方 = claude-config/conventions/chat-math-rendering.md#quoting-tex-source")
    lines.append("規則の正本 = claude-config/conventions/chat-math-rendering.md#code-tab-katex。 迷う式は Unicode の地の文で書く。")
    return "\n".join(lines)


def hook_main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return 0
    sid = payload.get("session_id") if isinstance(payload.get("session_id"), str) else ""
    active = bool(payload.get("stop_hook_active"))
    try:
        entries = load_entries(path)
        if entrypoint_of(entries) not in DESKTOP_ENTRYPOINTS:
            return 0
        own = None
        if active:
            own = own_block_in_chain(entries)
            if own is None:
                return 0
        text = current_turn_text(entries)
        if not text:
            return 0
        shown, fixes, _, _ = fix_text(text)
        # 表示の hook がこの session で走っていれば、 画面に出たのは直した文 = 直した文で判定する
        displayed = display_hook_ran(sid)
        findings = scan(shown if displayed else text)
        told_once = False
        if displayed and not findings and not (active and own):
            # 全部直った返事でも、 この窓で最初の 1 回は止める (会話記録と、 この後の書き方を直すため)
            raw = scan(text)
            if raw and first_time_in_window(sid):
                findings, told_once = raw, True
    except Exception:
        return 0
    problems: list[tuple[str, list[dict]]] = []
    if not (active and own):            # 自分の差し戻しの後は md も見ない (差し戻しは 1 回まで)
        try:
            problems = new_md_problems(linked_md(text, entries, payload.get("cwd")), time.time())
        except Exception:
            problems = []
    if not findings and not problems:
        return 0
    if active and own:
        record_event(sid, "after_own_block", len(findings))
        return 0
    reasons = []
    if findings:
        record_event(sid, "block_once" if told_once else "block", len(findings))
        for kind in ("UNKNOWN_CMD", "TEX_REF"):
            n = sum(f["code"] == kind for f in findings)
            if n:
                record_event(sid, kind.lower(), n)
        reasons.append(build_reason(findings, {fx["span"]: fx["new"] for fx in fixes}, told_once))
    if problems:
        record_event(sid, "md_block", sum(len(fs) for _, fs in problems))
        reasons.append(build_md_reason(problems))
    print(json.dumps({"decision": "block", "reason": "\n\n".join(reasons)}, ensure_ascii=False))
    return 0


def displayed_texts(entries: list[dict]) -> list[tuple[str, bool]]:
    """画面に出た版 = 各 turn の最後の text と、 Stop の差し戻しの直前の text (差し戻された版も画面に出ている)。
    返り値 = [(文, この hook が差し戻した版か)]。"""
    out, cur = [], ""
    for e in entries:
        if _is_real_user(e):
            if cur.strip():
                t = _user_text(e)
                out.append((cur, t.lstrip().startswith(FEEDBACK_PREFIX) and OWN_MARK in t))
            cur = ""
        elif e.get("type") == "assistant":
            for b in _blocks(e):
                if isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip():
                    cur = b["text"]
    if cur.strip():
        out.append((cur, False))
    return out


def calibrate(days: float, show: int) -> None:
    """desktop の会話記録 (全ての設定フォルダ ~/.claude*/projects) の、 画面に出た全ての版に当てる。"""
    roots = sorted(glob.glob(os.path.join(os.path.expanduser("~"), ".claude*", "projects")))
    cutoff = time.time() - days * 86400
    versions = fired = own_blocked = 0
    codes: dict[str, int] = {}
    shown = 0
    for root in roots:
        for path in sorted(glob.glob(os.path.join(root, "*", "*.jsonl"))):
            try:
                if os.path.getmtime(path) < cutoff:
                    continue
                entries = load_entries(path)
            except OSError:
                continue
            if entrypoint_of(entries) not in DESKTOP_ENTRYPOINTS:
                continue
            for text, blocked in displayed_texts(entries):
                versions += 1
                own_blocked += blocked
                fs = scan(text)
                if not fs:
                    continue
                fired += 1
                for f in fs:
                    codes[f["code"]] = codes.get(f["code"], 0) + 1
                    if shown < show:
                        shown += 1
                        print("%s  L%d %s: %s" % (os.path.basename(path)[:8], f["line"], f["code"], f["span"].replace("\n", " ")[:80]))
    print("roots=%d displayed=%d fired=%d (%.1f%%) own_blocked=%d" % (
        len(roots), versions, fired, 100.0 * fired / versions if versions else 0.0, own_blocked))
    for c, n in sorted(codes.items(), key=lambda x: -x[1]):
        print("  %s %d" % (c, n))


if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv[:1] == ["--check"] and len(argv) == 2:
        with open(argv[1], encoding="utf-8") as f:
            fs = scan(f.read())
        for f in fs:
            print("L%d %s: %s" % (f["line"], f["code"], f["span"].replace("\n", " ")[:100]))
        print("findings=%d" % len(fs))
        sys.exit(1 if fs else 0)
    if argv[:1] == ["--check-md"] and len(argv) >= 2:
        total = 0
        for path in argv[1:]:
            with open(path, encoding="utf-8", errors="replace") as f:
                fs = md_findings(f.read(), path)
            total += len(fs)
            if fs:
                print("%s: アプリのファイル欄で生の文字になる式 %d 箇所 (本体 19.39161.7 の判定式)" % (path, len(fs)))
                print("\n".join(md_lines(fs, 10 ** 6)))
        sys.exit(1 if total else 0)
    if argv[:1] == ["--calibrate"] and len(argv) in (2, 3):
        calibrate(float(argv[1]), int(argv[2]) if len(argv) == 3 else 40)
        sys.exit(0)
    # 封じた作業場 (盲検の判定の窓) では黙る = conventions/hook-authoring.md#sealed-sandbox-quiet
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "scripts", "lib"))
    try:
        import sealed_sandbox
        if sealed_sandbox.quiet():
            sys.exit(0)
    except ImportError:
        pass
    finally:
        sys.path.pop(0)
    sys.exit(hook_main())
