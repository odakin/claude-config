#!/usr/bin/env bash
# chat-math-display-fix.test.sh — 表示の hook (MessageDisplay) と、 chat-math-render-guard の直す部品・追記・差し戻しの後の判定・数式でない `$` の selftest
#
# §A 表示の hook: 崩れる式を描ける形へ (`$E_I$` / 60 文字超 / 読点の直後の `\(E_I\)` / `\[…\]` / 数だけ / 知らない命令のある長い式の区切り)、
#     記号の無い式 (`$1/k$`)・数と単位・`\|`、 触らないもの (code block の中・金額・語・CLI の session)、 行のまとまりをまたぐ code block、 session の印と計器、 copy の配線、 壊れた入力。
# §B Stop の hook: 追記の文と直した形 / 数式でない `$` を報告しない / 本物の式は報告する / 差し戻しの後の判定 (自分の差し戻し
#     の後は止めずに数える・他の hook の差し戻しの後は止める) / 表示の印がある session では直った式で止めない / 校正が差し戻された版を数える。

set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DISP="$HERE/chat-math-display-fix.py"
GUARD="$HERE/chat-math-render-guard.py"
[ -f "$DISP" ] && [ -f "$GUARD" ] || { echo "FAIL: hook not found under $HERE"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "SKIP: python3 not found"; exit 0; }
command -v jq >/dev/null 2>&1 || { echo "SKIP: jq not found"; exit 0; }

pass=0; fail=0; results=()
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export TMPDIR="$TMP/tmpdir"; mkdir -p "$TMPDIR"
# CHAT_MATH_HOOK = 判定の部品を差し替えて回す (直しを外した版の試験 = scripts/chat-math-display-fix.mutants.json)
if [ -n "${CHAT_MATH_HOOK:-}" ]; then
  mkdir -p "$TMP/swap" && cp "$DISP" "$TMP/swap/chat-math-display-fix.py" && cp "$CHAT_MATH_HOOK" "$TMP/swap/chat-math-render-guard.py"
  DISP="$TMP/swap/chat-math-display-fix.py"; GUARD="$TMP/swap/chat-math-render-guard.py"
fi
export CHAT_MATH_STATE_DIR="$TMP/state"; mkdir -p "$CHAT_MATH_STATE_DIR"

ok() { pass=$((pass+1)); results+=("✅ $1"); }
ng() { fail=$((fail+1)); results+=("❌ $1 :: $(printf '%s' "$2" | head -c 300)"); }

# disp label entrypoint delta expect_substring(空 = 出力なし) [index final message_id session]
disp() {
  local label="$1" ep="$2" delta="$3" want="$4" idx="${5:-0}" fin="${6:-true}" mid="${7:-m-1}" sid="${8:-sess-a}"
  local payload out shown
  payload="$(jq -n --arg d "$delta" --argjson i "$idx" --argjson f "$fin" --arg m "$mid" --arg s "$sid" \
    '{hook_event_name:"MessageDisplay", session_id:$s, turn_id:"t", message_id:$m, index:$i, final:$f, delta:$d}')"
  out="$(printf '%s' "$payload" | CLAUDE_CODE_ENTRYPOINT="$ep" python3 "$DISP" 2>&1)"
  if [ -z "$want" ]; then
    [ -z "$out" ] && ok "$label" || ng "$label" "$out"
    return
  fi
  shown="$(printf '%s' "$out" | jq -r '.hookSpecificOutput.displayContent // empty' 2>/dev/null)"
  if grep -qF -- "$want" <<< "$shown"; then ok "$label"; else ng "$label (want=$want)" "$out"; fi
}

D=claude-desktop

# ---- §A 表示の hook ---------------------------------------------------------------------------------
disp "A1 \$E_I\$ は {} を付ける" $D '定義を残す: $E_I$ の件。' '$E_{I}$'
disp "A2 60 文字超の \$…\$ は \\(…\\) へ" $D '展開: $E_I(\boldsymbol P)=|\boldsymbol P|+m_I^2/(2|\boldsymbol P|)+\dots$ を使う。' '\(E_{I}(\boldsymbol P)=|\boldsymbol P|+m_{I}^{2}/(2|\boldsymbol P|)+\dots\)'
disp "A3 読点の直後の \\(E_I\\) は空白と {}" $D '位相、\(E_I\) です。' '位相、 \(E_{I}\) です。'
disp "A4 文中の \\[…\\] は \\(…\\) へ" $D '次の式 \[ E=mc^2 \] を見よ。' '\(E=mc^2\)'
disp "A5 \\[ と \\] だけの行は \$\$ へ" $D $'式:\n\\[\nE=mc^2\n\\]\n以上。' $'$$\nE=mc^2\n$$'
disp "A6 数だけの \$30\$ は地の文" $D '合計 $30$ 個。' '合計 30 個。'
disp "A7 表のセルの | は描かれるので触らない" $D $'| 量 | 式 |\n|---|---|\n| 内積 | $\\langle\\psi|\\phi\\rangle$ |' ''
disp "A8 code block の中は触らない" $D $'例:\n```\n$E_I$ と \\(K\\)\n```\n以上。' ''
disp "A9 金額は触らない" $D 'Opus は $4/$20、 Fable は $10/$50 で、 半額以下です。' ''
disp "A10 描ける式だけの返事は何も出さない" $D '時刻 $t$ と \( x_{0}\in U \) を取る。' ''
disp "A11 CLI の session は見ない" cli '定義を残す: $E_I$ の件。' ''
disp "A18 空白で始まる code の式は backtick を外す" $D '分散は ` \( \sigma^{2}=\langle x^{2}\rangle-\langle x\rangle^{2} \)` です。' '分散は \( \sigma^{2}=\langle x^{2}\rangle-\langle x\rangle^{2} \) です。'
disp "A19 空白で始まらない code の式は触らない (Stop が止める)" $D '値は `\( x^{2} \)` です。' ''
disp "A20 書き方の言及の code は触らない" $D '式は ` \( … \)` で書く。' ''
# 知らない命令は区切りを直しても残る = 「落ちる式の数」 に数えると、 長い式の直しが取り消される
disp "A21 知らない命令のある長い式も、 区切りは直す" $D '展開: $E_I(\bs P)=|\bs P|+m_I^2/(2|\bs P|)+m_I^4/(8|\bs P|^3)+O(m_I^6)$ を使う。' '\(E_{I}(\bs P)=|\bs P|+m_{I}^{2}/(2|\bs P|)+m_{I}^{4}/(8|\bs P|^{3})+O(m_{I}^{6})\)'
disp "A22 知らない命令と参照の命令だけの返事は触らない (Stop が止める)" $D '速度は $\bs v=0$ で、 Appendix~\ref{app:sample} です。' ''
# 記号の無い式 = 丸ごと {} で包んで \(…\) に入れる
disp "A23 数字で始まる割り算" $D '**平均の間隔。** $1/k$ は次の便までの時間で、$k$ は 1 日の本数です。' '**平均の間隔。** \({1/k}\) は次の便までの時間で、$k$ は'
disp "A24 \\(…\\) の中の割り算" $D '傾きは \(1/k\) です。' '傾きは \({1/k}\) です。'
disp "A25 文字だけの積・区間・関数・割合の引き算" $D '力 $qvB$、区間 $[0,1]$、値 \(K(t)\)、残り $1-Z$ です。' '力 \({qvB}\)、区間 \({[0,1]}\)、値 $K(t)$、残り \({1-Z}\) です。'
disp "A26 表の中でも" $D $'| 量 | 式 |\n|---|---|\n| 間隔 | $1/k$ |' '| 間隔 | \({1/k}\) |'
disp "A27 1 文字の添字は今までどおり短い形 (包まない)" $D '値 $P_D$ と \(t\) です。' '値 $P_{D}$ と $t$ です。'
disp "A28 語・大文字 3 連続・日本語の入った中身は包まない" $D '語 $word$ と $ABC$ と $a と b$ です。' ''
disp "A29 前の \$ が直せない行では、 後の中身を包まない (式と式の間の文かもしれない)" $D '所要 $3\,$min、 値は $a\*b$、 積 $xy$ です。' '所要 \({3\,}\)min、 値は $a\*b$、 積 $xy$ です。'
disp "A30 数と単位" $D '時刻 $2\,$s に出る。' '時刻 \({2\,}\)s に出る。'
disp "A31 表の \\| は縦棒 1 本" $D $'| 量 | 式 |\n|---|---|\n| 値 | $\\Gamma\\|_{e}$ |' '| 値 | $\Gamma\vert _{e}$ |'
# 強調の記号のすぐ後の式: 開きの ** の後に空白を置くと、 太字が消えて ** の字が出る
disp "A33 太字の中の式" $D '結論は **$1/k$** です。' '結論は **\({1/k}\)** です。'
disp "A34 太字の頭の式" $D '**$1/k$ の傾き** を見る。' '**\({1/k}\) の傾き** を見る。'
disp "A35 斜体と打ち消し線の中の式" $D '*$1/k$* と ~~$2m$~~ です。' '*\({1/k}\)* と ~~\({2m}\)~~ です。'
disp "A36 読点の直後の太字は、 空白を ** の前に置く" $D '値、**\(E_I\)** です。' '値、 **\(E_{I}\)** です。'
disp "A37 閉じの ** の後の式は、 空白を ** の後に置く" $D '**太字**$1/k$ です。' '**太字** \({1/k}\) です。'
# 1 行に落ちる式が 2 つ: 1 つ目を直すと隠れていた 2 つ目が見えるが、 直しを取り消さない
disp "A38 1 行に落ちる式が 2 つ" $D '**$P_D$** と **$Q_E$** です。' '**$P_{D}$** と **$Q_{E}$** です。'
disp "A39 日本語の字の直後の、 数字で始まる式" $D '待ち時間は$1/k$です。' '待ち時間は \({1/k}\)です。'
disp "A40 日本語の字の直後の金額は触らない" $D '約$200/年（月あたり約$17）で、送料は$30です。' ''
disp "A32 表の外の \\| は二重の縦棒" $D '長さ $\|v\|$ です。' '長さ \(\Vert v\Vert \) です。'
out="$(jq -n '{session_id:"s", index:0, final:true, delta:"定義: $E_I$"}' | env -u CLAUDE_CODE_ENTRYPOINT CHAT_MATH_DISPLAY_FIX_ANY=1 python3 "$DISP" 2>&1)"
grep -qF 'E_{I}' <<< "$out" && ok "A12 CHAT_MATH_DISPLAY_FIX_ANY は entrypoint を問わない" || ng "A12" "$out"
# 行のまとまりをまたぐ code block (対話の端末)
disp "A13a まとまり 0 で code block が開く" $D $'前置き\n```\n' '' 0 false m-fence
disp "A13b まとまり 1 は code block の中 = 触らない" $D $'$E_I$ はそのまま\n' '' 1 false m-fence
disp "A13c まとまり 2 で閉じた後は直す" $D $'```\n後: $E_I$ の件\n' '$E_{I}$' 2 true m-fence
[ ! -e "$TMPDIR/chat-math-display-fix/msg-m-fence" ] && ok "A13d final で引き継ぎの file を消す" || ng "A13d" "残っている"
[ -e "$TMPDIR/chat-math-display-fix/sess-a" ] && ok "A14 session の印を置く" || ng "A14" "$(ls -R "$TMPDIR")"
grep -q '"kind": "display_fix"' "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl" 2>/dev/null && ok "A15 直した数を計器に足す" || ng "A15" "$(cat "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl" 2>/dev/null)"
out="$(printf '{not json' | CLAUDE_CODE_ENTRYPOINT=$D python3 "$DISP" 2>&1; echo "rc=$?")"
[ "$out" = "rc=0" ] && ok "A16 壊れた入力は黙る" || ng "A16" "$out"
mkdir -p "$TMP/copy" && cp "$DISP" "$GUARD" "$TMP/copy/"
out="$(jq -n '{session_id:"s", index:0, final:true, delta:"定義: $E_I$"}' | CLAUDE_CODE_ENTRYPOINT=$D python3 "$TMP/copy/chat-math-display-fix.py" 2>&1)"
grep -qF 'E_{I}' <<< "$out" && ok "A17 copy の配線でも隣の部品を読む" || ng "A17" "$out"

# ---- §B Stop の hook ---------------------------------------------------------------------------------
# mkt path final_text [feedback_line second_text]
mkt() {
  local path="$1" final="$2" fb="${3:-}" second="${4:-}"
  {
    jq -nc '{type:"user", entrypoint:"claude-desktop", message:{content:"数式を説明して"}}'
    jq -nc --arg t "$final" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'
    if [ -n "$fb" ]; then
      jq -nc --arg t "$fb" '{type:"user", isMeta:true, message:{content:$t}}'
      jq -nc --arg t "$second" '{type:"assistant", message:{content:[{type:"text", text:$t}]}}'
    fi
  } > "$path"
}
# stop label expect(1/0) transcript active [needle] [session]
stop() {
  local label="$1" expect="$2" t="$3" active="$4" needle="${5:-}" sid="${6:-sess-b}"
  local out actual=0
  out="$(jq -n --arg t "$t" --argjson a "$active" --arg s "$sid" '{hook_event_name:"Stop", session_id:$s, transcript_path:$t, stop_hook_active:$a}' | python3 "$GUARD" 2>&1)"
  grep -qF '"decision"' <<< "$out" && actual=1
  if [ "$actual" = "$expect" ] && { [ -z "$needle" ] || grep -qF -- "$needle" <<< "$out"; }; then ok "$label"; else ng "$label (expect=$expect actual=$actual needle=$needle)" "$out"; fi
}

t="$TMP/b1.jsonl"; mkt "$t" '定義を残す: $E_I$ の件。'
stop "B1 追記を求め、 全文は出し直させない" 1 "$t" false "返事の全文は出し直さない"
stop "B2 直した形を添える (backtick に入れずに)" 1 "$t" false '直した形 (backtick に入れずにそのまま書く): $E_{I}$'
for case in "B3 金額|Opus は \$4/\$20、 Fable は \$10/\$50 で、 半額以下です。" \
            "B4 shell の変数|消した 1: 「bmps=(\$CACHE/*.bmp(N)) # zsh (N) = nullglob」→「bmps=(\$CACHE/*.png(N))」" \
            "B5 題に入った \$\$|session「Close \$\$ and \\\$ gaps in guard」 を読んだ。" \
            "B6 書き方の言及 \$…\$|注記の中の数式を \$…\$ で書く。" \
            "B3b 括弧が続く金額|見学は午前から、\$12 (送料込み、現地払い) です。別の催し (\$5) も同じです。" \
            "B3c 数の後ろに付けた \$|原文は「the fee changed from 40\$ to 25\$ per item」「see attached」です。"; do
  label="${case%%|*}"; text="${case#*|}"
  t="$TMP/$(printf '%s' "$label" | tr -c 'A-Za-z0-9' '_').jsonl"; mkt "$t" "$text"
  stop "$label は数式でない = 止めない" 0 "$t" false
done
# 金額の形を広げても、 数で始まる数式と閉じの直前が数字の数式は今までどおり報告する (この直しの対照)
t="$TMP/b3d.jsonl"; mkt "$t" '比は $2 x_{1}$ と置く。'
stop "B3d 数で始まり空白と英字が続く式は今までどおり報告 (括弧の形だけを金額に足した)" 1 "$t" false
t="$TMP/b3e.jsonl"; mkt "$t" '式は $a b 2$ と書く。'
stop "B3e 閉じの直前が数字の描けない式 (\$a b 2\$) は今までどおり報告 = 閉じの \$ を数の後ろの \$ に取らない" 1 "$t" false 'DL_NOSYM'
t="$TMP/b7.jsonl"; mkt "$t" '展開: $E_I(\boldsymbol P)=|\boldsymbol P|+m_I^2/(2|\boldsymbol P|)+\dots$ を使う。'
stop "B7 E_I( で始まる長い式は shell と見なさない" 1 "$t" false "DL_LONG"
t="$TMP/b8.jsonl"; mkt "$t" '阻止能 $dE/dx$ を測る。'
stop "B8 小文字の \$dE/dx\$ は数式として報告" 1 "$t" false "DL_NOSYM"
own=$'Stop hook feedback:\nchat-math-render-guard: この返事の数式のうち次の 1 箇所は…'
other=$'Stop hook feedback:\n別の hook: 行が足りない'
t="$TMP/b9.jsonl"; mkt "$t" '定義: $E_I$' "$own" '追記: 崩れた式は \(E_I\) です。'
before="$(grep -c after_own_block "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl" 2>/dev/null || true)"
stop "B9 自分の差し戻しの後は止めない" 0 "$t" true
after="$(grep -c after_own_block "$CHAT_MATH_STATE_DIR/chat-math-events.jsonl" 2>/dev/null || true)"
[ "${after:-0}" -gt "${before:-0}" ] && ok "B10 自分の差し戻しの後に残った式を計器に数える" || ng "B10" "before=$before after=$after"
t="$TMP/b11.jsonl"; mkt "$t" '本文 (式なし)' "$other" '書き直し: 定義 $E_I$ の件。'
stop "B11 他の hook の差し戻しの後の返事は判定して止める" 1 "$t" true "DL_NOSYM"
t="$TMP/b12.jsonl"; mkt "$t" '定義を残す: $E_I$ の件。 積 $a\*b$ も。'
mkdir -p "$TMPDIR/chat-math-display-fix" && : > "$TMPDIR/chat-math-display-fix/sess-shown"
stop "B12 表示の印がある session では直らない式だけで止める" 1 "$t" false 'DL_BAD_ESC: $a' sess-shown
t="$TMP/b13.jsonl"; mkt "$t" '定義を残す: $E_I$ の件。'
stop "B13 表示で全部直る返事でも、 窓で最初の 1 回は止めて直した形を知らせる" 1 "$t" false 'この 1 回だけ' sess-shown
stop "B13b 同じ窓の 2 回目からは止めない" 0 "$t" false "" sess-shown
t="$TMP/b15.jsonl"; mkt "$t" '速度は $\bs v=0$ です。'
stop "B15 表示で直らない知らない命令は、 表示の印のある窓でも毎回止める" 1 "$t" false 'UNKNOWN_CMD' sess-shown
stop "B15b 2 回目も" 1 "$t" false 'UNKNOWN_CMD' sess-shown
# 校正 = 画面に出た全ての版 (差し戻された版も) を数える
mkdir -p "$TMP/home/.claude-x/projects/p" "$TMP/home/.claude/projects/q"
mkt "$TMP/home/.claude-x/projects/p/s1.jsonl" '定義: $E_I$' "$own" '定義: $E_{I}$'
out="$(HOME="$TMP/home" python3 "$GUARD" --calibrate 1 0 2>&1)"
grep -qE 'roots=2 displayed=2 fired=1 .*own_blocked=1' <<< "$out" && ok "B14 校正は全ての設定フォルダの、 差し戻された版も数える" || ng "B14" "$out"

for r in "${results[@]}"; do echo "$r"; done
echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]
