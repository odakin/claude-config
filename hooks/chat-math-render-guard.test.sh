#!/usr/bin/env bash
# chat-math-render-guard.test.sh — logic + incident-replay selftest
#
# §A incident replay (Code タブで生表示になった実測の形): 読点の直後の `\(` / 記号の無い `\(g\)` /
#     `\(-i\,d/dx\)` (CLI flag 形) / `$P_D$` / `$ x $` / `\[…\]` / `\|` / 60 文字超の `$…$`。
# §B 誤検出の regression: 空白の後の `\(…\)` (`\,` 入りを含む) / `$t$` / `$x-y$` / `$1/N^2$` / 1 行と複数行の `$$` /
#     inline code と fenced block の中 / 強調で包んだ式 / `{-}i` / 通貨の `$5` / CLI の session。
# §C fail-open: stop_hook_active で続きの形が分からない / transcript 不在 / 空入力 = 沈黙。
#    (差し戻しの後の判定・追記の文・数式でない `$`・表示の hook は chat-math-display-fix.test.sh)
# §D アプリの部品に描かせた正解 (chat-math-render-guard.truth.json) との突き合わせ = 見落とし 0・余計 0。
# §E 返事が link した md: 生で出る式があれば 1 回止める / 同じ中身は別の窓でも 2 度止めない / 中身が変われば見直す /
#    7 日より前・規則の文書・印のある file・link でない path・無い file は見ない / 自分の差し戻しの後は止めない / `--check-md`。
# §F 字のまま出る TeX の命令: 描かれる式の中の、 アプリが知らない命令 / 式の外の参照の命令 = 止める。 標準の命令に開いた形・code の中・
#    命令の名前の話と人の発言の引用・link した md = 止めない。
# §G md の、 次の字がくっついて存在しない名になった命令: 直した形つきで出す / 独自の命令・定義の在る名・本物の LaTeX の命令・code の中 = 出さない。

set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
HOOK="${CHAT_MATH_HOOK:-$HERE/chat-math-render-guard.py}"     # 差し替えの口 = 壊した版で試験が落ちるかを見るとき
[ -f "$HOOK" ] || { echo "FAIL: hook not found: $HOOK"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "SKIP: python3 not found"; exit 0; }
command -v jq >/dev/null 2>&1 || { echo "SKIP: jq not found"; exit 0; }

pass=0; fail=0; results=()
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# 計器 (~/.claude/state/chat-math-events.jsonl) と表示の印 ($TMPDIR) を本物に書かない
export CHAT_MATH_STATE_DIR="$TMP/state" TMPDIR="$TMP/tmpdir"
mkdir -p "$CHAT_MATH_STATE_DIR" "$TMPDIR"

# mktranscript path entrypoint final_text
mktranscript() {
  local path="$1" ep="$2" final="$3"
  {
    jq -nc --arg ep "$ep" '{type:"user", entrypoint:$ep, message:{content:"数式を説明して"}}'
    jq -nc '{type:"assistant", message:{content:[{type:"tool_use", name:"Read", input:{file_path:"x"}}]}}'
    jq -nc '{type:"user", message:{content:[{type:"tool_result", content:"ok"}]}}'
    jq -nc --arg t "$final" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'
  } > "$path"
}

mkpayload() { jq -n --arg t "$1" --argjson a "${2:-false}" '{hook_event_name:"Stop", transcript_path:$t, stop_hook_active:$a}'; }

# assert label expect(1/0) payload [needle]
assert() {
  local label="$1" expect="$2" input="$3" needle="${4:-}"
  local out actual=0
  out="$(printf '%s' "$input" | python3 "$HOOK" 2>&1)" || true
  if grep -qF '"decision"' <<< "$out" && grep -qF 'chat-math-render-guard' <<< "$out"; then
    actual=1
  fi
  if [ "$actual" = "$expect" ] && { [ -z "$needle" ] || grep -qF -- "$needle" <<< "$out"; }; then
    pass=$((pass+1)); results+=("✅ $label")
  else
    fail=$((fail+1)); results+=("❌ $label (expect=$expect actual=$actual needle=${needle:-}) :: $(printf '%s' "$out" | head -c 300 | iconv -c -f UTF-8 -t UTF-8)")
  fi
}

# case label entrypoint expect needle final_text
case_() {
  local label="$1" ep="$2" expect="$3" needle="$4" text="$5"
  local t="$TMP/$(printf '%s' "$label" | tr -c 'A-Za-z0-9' '_').jsonl"
  mktranscript "$t" "$ep" "$text"
  assert "$label" "$expect" "$(mkpayload "$t")" "$needle"
}

D=claude-desktop

# ---- §A fire --------------------------------------------------------------------------------------
case_ "A1 読点の直後の \\(" $D 1 "BS_PREV" '開集合、\( x=1 \) とする。'
case_ "A2 記号の無い \\(g\\)" $D 1 "BS_NOSYM" '関数 \( g \) に対して'
case_ "A3 \\(-i\\,d/dx\\) は flag 形" $D 1 "BS_FLAG" '運動量は \(-i\,d/dx\) である。'
case_ "A4 \$P_D\$" $D 1 "DL_NOSYM" '検出器の運動量 $P_D$ を固定する。'
case_ "A5 \$ x \$" $D 1 "DL_OPEN" '変数 $ x $ を取る。'
case_ "A6 \\[…\\]" $D 1 "BRACKET" '次の式 \[ E=mc^2 \] を見よ。'
case_ "A7 \\| in \$…\$" $D 1 "DL_BAD_ESC" 'ノルム $\|v\|$ は有限。'
case_ "A8 60 文字超の \$…\$" $D 1 "DL_LONG" '式 $\langle\varphi_0|H\varphi_0\rangle=E=\langle\psi|H\psi\rangle+\langle\psi|V\psi\rangle$ を使う。'
case_ "A10 句点の直後の \\( (記号あり)" $D 1 "BS_PREV" '微分同相。\( y_{j}:=x_{j+1} \) と置く。'
case_ "A11 desktop-3p でも発火" claude-desktop-3p 1 "BS_NOSYM" '定数 \( K \) を取る。'
case_ "A12 \$[0,1]\$" $D 1 "DL_NOSYM" '区間 $[0,1]$ 上で。'
case_ "A13 閉じの無い \$\\alpha" $D 1 "DL_NOCLOSE" '角度 $\alpha + 1 を取る。'
case_ "B17 引用した command の shell 変数 (閉じの無い \$s)" $D 0 "" 'check "$s" --selftest; を打つ'
case_ "B18 shell 変数 \$HOME/x と \$CODE_DIR" $D 0 "" '置き場は $HOME/x と $CODE_DIR です。'
case_ "A13 \$…\$ だけで記号の無い返事は KaTeX が読まれない" $D 1 "MSG_NO_KATEX" '積 $xy$ と $ab$ の組。'
case_ "A14 数字始まりで記号の無い \$1/|p|\$" $D 1 "DL_DIGIT" '発散は $1/|p|$ の形。'
case_ "A15 規則の例を backtick ごと写した式 (\` \\( … \\)\`)" $D 1 "CODE_SPAN" '分散は ` \( \sigma^{2}=\langle x^{2}\rangle-\langle x\rangle^{2} \)` です。'
case_ "A16 backtick に丸ごと入れた \\(…\\) (空白なし)" $D 1 "CODE_SPAN" '値は `\( x^{2} \)` です。'

# ---- §B silent ------------------------------------------------------------------------------------
case_ "B1 空白の後の \\(…\\)" $D 0 "" '開集合 \( x_{0}\in U \) とする。'
case_ "B2 \\, 入りも空白の後なら描かれる" $D 0 "" '測度 \( a\,\mathrm d^{N}x \) を押し出す。'
case_ "B3 \$t\$ と \$x-y\$" $D 0 "" '時刻 $t$ と差 $x-y$ を取る。'
case_ "B4 数字始まりで ^ を持つ \$1/N^2\$" $D 0 "" '展開は $1/N^2$ の次数で。'
case_ "B5 1 行の \$\$…\$\$ (\\\\0 を含む)" $D 0 "" $'行列は\n$$D\\Phi=\\begin{pmatrix}a&b\\\\0&1\\end{pmatrix}$$\nである。'
case_ "B6 複数行の \$\$ block" $D 0 "" $'次を示す。\n$$\n\\int_{\\mathbb R} b(\\omega)\\,g(\\omega)\\,\\mathrm d\\omega=\\iint a\\,g(h)\n$$\n以上。'
case_ "B7 inline code の中" $D 0 "" '例: `\(K\)` は生表示になる (規約の例示)。'
case_ "B8 fenced block の中" $D 0 "" $'例:\n```\n\\(K\\) と $P_D$\n```\n以上。'
case_ "B9 強調で包んだ式" $D 0 "" '結論は **\( b\in C_0^\infty \)** である。'
case_ "B10 {-}i は flag 形でない" $D 0 "" '運動量は \( {-}i\,\mathrm d/\mathrm dx \) である。'
case_ "B11 通貨の \$5" $D 0 "" '価格は $5 で、 送料は $3 です。'
case_ "B12 CLI の session は見ない" cli 0 "" '関数 \( g \) に対して、\( x=1 \) とする。'
case_ "B13 行頭の \\(" $D 0 "" $'前置き。\n\\( \\omega \\) を固定する。'
case_ "B14 ( の直後の \\(" $D 0 "" '集合 (\( \omega=0 \) の等位面) を見る。'
case_ "B15 添字 x_1 形は記号なしでも可" $D 0 "" '座標 \( x_1 \) を取る。'
case_ "B16 \$\\hat T\$ と \$T_{D}\$" $D 0 "" '演算子 $\hat T$ と $T_{D}$ を比べる。'
case_ "B19 書き方の言及 \` \\( … \\)\` は止めない" $D 0 "" '式は直前に半角空白を置いた ` \( … \)` で書く。'
case_ "B20 code の中の \$…\$ (TeX の source の引用) は見ない" $D 0 "" '原稿の `$\varphi$` を `$\phi$` に直す。'
case_ "B22 表のセルの中の | と、 区切りにくっついた式は描かれる" $D 0 "" $'| 量 | 式 |\n|---|---|\n| 内積 | $\\langle\\psi|\\phi\\rangle$ |\n|幅|$x^{2}$|'
case_ "B23 60 文字を超えても _{…} があれば描かれる" $D 0 "" '式 $a_{1}+a_{2}+a_{3}+a_{4}+a_{5}+a_{6}+a_{7}+a_{8}+a_{9}+a_{10}+a_{11}+a_{12}$ を使う。'
case_ "B21 式を含む command (code の一部だけが \\(…\\)) は見ない" $D 0 "" 'command `grep -F "\( x^{2} \)" a.md` を打つ。'

# ---- §C fail-open ---------------------------------------------------------------------------------
t="$TMP/c1.jsonl"; mktranscript "$t" $D '関数 \( g \) に対して'
assert "C1 stop_hook_active で差し戻しの行が無い (続きの形が分からない) は沈黙" 0 "$(mkpayload "$t" true)"
assert "C2 transcript 不在は沈黙" 0 "$(mkpayload "$TMP/nope.jsonl")"
assert "C3 空入力は沈黙" 0 ""
assert "C4 壊れた JSON は沈黙" 0 "{not json"

# ---- §D 実物の表示との突き合わせ -------------------------------------------------------------------
out="$(python3 - "$HOOK" "$HERE/chat-math-render-guard.truth.json" <<'PY'
import importlib.util, json, sys
sp = importlib.util.spec_from_file_location("g", sys.argv[1]); g = importlib.util.module_from_spec(sp); sp.loader.exec_module(g)
d = json.load(open(sys.argv[2], encoding="utf-8")); miss, extra = [], []
for src, (in_file, in_reply) in d["cases"].items():
    for drawn, kw in ((in_file, {"in_file": True}), (in_reply, {})):
        hit = [f for f in g.scan(d["head"] + src, **kw) if f["line"] and f["code"] not in {"CODE_SPAN", "UNKNOWN_CMD", "TEX_REF"}]
        if not drawn and not hit: miss.append(src)
        if drawn and hit: extra.append((src, hit[0]["code"]))
print("cases=%d miss=%d extra=%d %s" % (len(d["cases"]), len(miss), len(extra), (miss + extra)[:5]))
PY
)"
okng() { if [ "$1" = 0 ]; then pass=$((pass+1)); results+=("✅ $2"); else fail=$((fail+1)); results+=("❌ $2 :: $(printf '%s' "${3:-}" | head -c 300 | iconv -c -f UTF-8 -t UTF-8)"); fi; }
grep -qE '^cases=[0-9]{3,} miss=0 extra=0 ' <<< "$out"; okng $? "D1 アプリの表示を正解にした突き合わせ ($(cut -c1-60 <<< "$out"))" "$out"

# ---- §E 返事が link した md -----------------------------------------------------------------------
N="$TMP/notes"; mkdir -p "$N/conventions"
{ printf '# n\n\n| a | b |\n|---|---|\n'
  printf '%s\n' '| 和 | $\alpha_1+\alpha_2+\alpha_3+\alpha_4+\alpha_5+\alpha_6+\alpha_7+\alpha_8\,\beta$ |'; } > "$N/a.md"
# variant name suffix = a.md に 1 行足した別の中身の file (同じ中身では 2 度止めないので、 試験ごとに中身を変える)
variant() { cp "$N/a.md" "$N/$1"; printf '\n%s\n' "$1" >> "$N/$1"; }
case_ "E1 link した md に描けない式" $D 1 "a.md (1 箇所)" "できました: [a]($N/a.md)"
case_ "E2 同じ中身は別の窓でも 2 度止めない" $D 0 "" "もう一度: [a]($N/a.md#sec)"
printf '\n%s\n' '語 $E_I$ と $x$m' >> "$N/a.md"
case_ "E3 中身が変われば見直し、 直した形を添える" $D 1 'DL_NOSYM: $E_I$ → $E_{I}$' "直しました: [a]($N/a.md:3)"
variant e4.md
case_ "E4 長い式の直し方は md 用 (GitHub で描けない \\( を勧めない)" $D 1 '別の行に `$$` で置く' "[x]($N/e4.md)"
printf '%s\n' 'どの画面でも描ける $\lvert x\rvert$ と $(X, P)$ 。' > "$N/ok.md"
case_ "E5 描ける md は止めない" $D 0 "" "[ok]($N/ok.md)"
variant old.md; touch -t 202001010000 "$N/old.md"
case_ "E6 7 日より前に変わった md は見ない" $D 0 "" "[old]($N/old.md)"
variant conventions/r.md; variant CLAUDE.md
case_ "E7 悪い例を書く規則の文書は見ない" $D 0 "" "[r]($N/conventions/r.md) と [c]($N/CLAUDE.md)"
variant ex.md; echo '<!-- math-check: examples -->' >> "$N/ex.md"
case_ "E8 印のある file は見ない" $D 0 "" "[ex]($N/ex.md)"
variant b.md
case_ "E9 link でない path・code block の中の link・無い file・URL は見ない" $D 0 "" "file = $N/b.md"$'\n```\n[b]('"$N/b.md"$')\n```\n[n]('"$N/none.md) [u](https://example.com/b.md)"
case_ "E10 CLI の session は見ない" cli 0 "" "[b]($N/b.md)"
t="$TMP/e11.jsonl"
{ jq -nc --arg c "$N" '{type:"user", entrypoint:"claude-desktop", cwd:$c, message:{content:"q"}}'
  jq -nc '{type:"assistant", message:{content:[{type:"text", text:"[b](b.md)"}]}}'; } > "$t"
assert "E11 相対 path は session を始めたフォルダから探す" 1 "$(mkpayload "$t")" "b.md"
variant c.md; t="$TMP/e12.jsonl"; mktranscript "$t" $D "[c]($N/c.md)"
jq -nc '{type:"user", message:{content:"Stop hook feedback:\nchat-math-render-guard: x"}}' >> "$t"
jq -nc --arg t "[c]($N/c.md)" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}' >> "$t"
assert "E12 自分の差し戻しの後は md も止めない" 0 "$(mkpayload "$t" true)"
out="$(python3 "$HOOK" --check-md "$N/a.md" "$N/ok.md")"; rc=$?
[ $rc -eq 1 ] && grep -qF 'a.md: アプリのファイル欄で生の文字になる式 3 箇所' <<< "$out" && ! grep -qF 'ok.md' <<< "$out"; okng $? "E13 --check-md" "rc=$rc $out"
grep -q '"kind": "md_block"' "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl"; okng $? "E14 止めた数を計器に足す"

# ---- §F 字のまま出る TeX の命令 --------------------------------------------------------------------
case_ "F1 原稿の文を source のまま引いた返事 (式の中の独自の命令)" $D 1 '知らない命令 = \\foo \\baz' '- **直す文**: 「Appendix~\ref{app:sample} shows that for $\foo=\baz$, $T_\tx a=T_\tx b$, and $\bs v=0$ …」です。'
case_ "F2 同じ返事の式の外の参照" $D 1 'TEX_REF: \\ref{app:sample}' '- **直す文**: 「Appendix~\ref{app:sample} shows that for $\foo=\baz$, $T_\tx a=T_\tx b$, and $\bs v=0$ …」です。'
case_ "F3 \\(…\\) の中" $D 1 'UNKNOWN_CMD' '速度は \( \bs v=0 \) です。'
case_ "F4 別の行の 1 行の \$\$" $D 1 'UNKNOWN_CMD' $'次の式:\n\n$$\\bs v=0$$\n'
case_ "F5 複数行の \$\$ block" $D 1 'UNKNOWN_CMD' $'次の式:\n\n$$\n\\bs v=0\n$$\n'
case_ "F6 math の囲み" $D 1 'UNKNOWN_CMD' $'次の式:\n\n```math\n\\bs v=0\n```\n'
case_ "F7 \\eqref と \\cite[…]{…} と \\footnote" $D 1 'TEX_REF (3)' '式は Eq.~\eqref{eq:a}、文献は \cite[Sec.~2]{Key2020}、注は \footnote{A note.} です。'
case_ "F8 標準の命令に開いた形は止めない" $D 0 "" '- **直す文**: 「Appendix F shows that for \( \sigma_{\text{i}}=\sigma_{\text{o}} \), \( T_{\text{a}}=T_{\text{b}} \), and \( \boldsymbol{v}=0 \) …」です。'
case_ "F9 code の中は止めない" $D 0 "" $'原稿の `$\\bs v=0$` と `\\ref{app:sample}` を直す。\n\n```tex\nAppendix~\\ref{app:sample} shows $\\foo=\\baz$.\n```\n'
case_ "F10 人の発言の引用と、 命令の名前の話は止めない" $D 0 "" '発言は「\alpha とか \beta は？」「\hphantom にして」で、 \tx と \ref の使い方の話です。'
case_ "F11 行列の改行の後の字は命令に数えない" $D 0 "" $'次の式:\n\n$$\\begin{pmatrix}a\\\\b\\\\cd\\end{pmatrix}$$\n'
printf '%s\n' 'ノート: $\bs v=0$ は Eq.~\eqref{eq:a} から。' > "$N/own.md"
case_ "F12 link した md の独自の命令は見ない" $D 0 "" "[own]($N/own.md)"
t="$TMP/f13.jsonl"; mktranscript "$t" $D '速度は $\bs v=0$ です。'
jq -nc '{type:"user", message:{content:"Stop hook feedback:\nchat-math-render-guard: x"}}' >> "$t"
jq -nc '{type:"assistant", message:{content:[{type:"text", text:"追記: 命令 $\\bs v$ の話です。"}]}}' >> "$t"
assert "F13 自分の差し戻しの後は、 もう止めない" 0 "$(mkpayload "$t" true)"
t="$TMP/f14.jsonl"; mktranscript "$t" $D '本文 (式なし)'
jq -nc '{type:"user", message:{content:"Stop hook feedback:\n🧭 返事の本文に原稿の行番号があります: 文の書き出しで言い直す"}}' >> "$t"
jq -nc '{type:"assistant", message:{content:[{type:"text", text:"言い直し: 「Appendix~\\ref{app:sample} shows that for $\\foo=\\baz$ …」です。"}]}}' >> "$t"
assert "F14 他の hook に言い直しを求められた追記は判定して止める" 1 "$(mkpayload "$t" true)" "UNKNOWN_CMD"
grep -q '"kind": "unknown_cmd"' "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl" && grep -q '"kind": "tex_ref"' "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl"; okng $? "F15 種類を分けて計器に足す"

# ---- §G くっついて存在しない名になった命令 (md だけ) -------------------------------------------------
G="$TMP/repo"; mkdir -p "$G/sub"
git -C "$G" init -q 2>/dev/null
printf '%s\n' '\newcommand{\Pih}{\hat\Pi}' '\DeclareMathOperator{\pmag}{mag}' > "$G/macros.tex"
git -C "$G" add macros.tex
# md label expect(空 = 所見なし) 本文 → --check-md の出力に「名 → 直した形」 が在るか
md_() {
  local label="$1" want="$2" out rc
  printf '%s\n' "$3" > "$G/sub/n.md"
  out="$(python3 "$HOOK" --check-md "$G/sub/n.md" 2>&1)"; rc=$?
  if [ -n "$want" ]; then [ $rc -eq 1 ] && grep -qF -- "GLUED_CMD: $want" <<< "$out"; else [ $rc -eq 0 ] && [ -z "$out" ]; fi
  okng $? "$label" "rc=$rc $out"
}
md_ "G1 空白の抜けた命令を、 直した形つきで出す" '\lambdae → \lambda e' '値は $\Gamma_{\mu\nu}^\lambdae_{\lambda}$ です'
md_ "G2 表のセルの中" '\lambdae → \lambda e' $'| a |\n|---|\n| $\\lambdae_{I}$ |'
md_ "G3 複数行の \$\$ block に 3 つ" '\mut・\nut・\lambdat → \mu t・\nu t・\lambda t' $'$$\nA^\\mut_w-B^\\nut_w+C^\\lambdat_w\n$$'
md_ "G4 命令の名と同じ 1 字は、 変数と読んで空白を入れる" '\gammaP → \gamma P' '値は $D_\gammaP_{Q}$ です'
md_ "G5 逆斜線の抜け (残りが命令の名)" '\partialmu → \partial\mu' '値は $\partialmu=0$ です'
md_ "G6 残りが 3 字以上の命令の名" '\alphabeta → \alpha\beta' '値は $\alphabeta=0$ です'
md_ "G7 独自の命令 (くっついた形でない) は出さない" '' '値は $\bs{v}=0$ と $T_{\tx{a}}$ です'
md_ "G8 KaTeX が知っている長い名は出さない" '' '値は $\varepsilon_{I}\cdots\leqslant 1$ です'
md_ "G9 本物の LaTeX の命令は出さない" '' '値は $\llangle x_{1}\bigsqcap y$ です'
md_ "G10 同じ file に定義の在る名は出さない" '' $'$$\n\\newcommand{\\lambdae}{x}\n$$\n\n値は $\\lambdae_{I}$ です'
md_ "G11 同じ repo の .tex に定義の在る名は出さない" '' '値は $\Pih_{t}$ と $\pmag_{1}$ です'
md_ "G12 math-macros の注釈の名は出さない" '' $'<!-- math-macros: \\lambdae -->\n\n値は $\\lambdae_{I}$ です'
md_ "G13 注釈に無い名は出す" '\nut → \nu t' $'<!-- math-macros: \\lambdae -->\n\n値は $\\lambdae_{I}$ と $\\nut_{w}$ です'
md_ "G14 code の中は見ない" '' $'書き方は `$\\lambdae$` です\n\n```\n$\\lambdae$\n```'
md_ "G15 残りが 3 字以上で命令の名でもない形は出さない" '' '値は $\lambdaabc=0$ です'
printf '%s\n' '値は $\lambdae_{I}$ です' > "$TMP/nogit.md"
out="$(python3 "$HOOK" --check-md "$TMP/nogit.md")"; grep -qF '\lambdae → \lambda e' <<< "$out"; okng $? "G16 repo の外の md も見る" "$out"
printf '%s\n' '値は $\lambdae_{I}$ です。' > "$N/glued.md"
case_ "G17 返事が link した md でも止める" $D 1 'GLUED_CMD: \\lambdae → \\lambda e' "[g]($N/glued.md)"
case_ "G18 返事の本文では、 これまでどおり知らない命令として出す" $D 1 'UNKNOWN_CMD' '値は $\lambdae_{I}$ です。'

for r in "${results[@]}"; do echo "$r"; done
echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]
