#!/usr/bin/env bash
# report-beside-operation-guard.test.sh — 述語の selftest + hook の入出力 (並んだ形 = exit 2 と直し方 / 並ばない形・壊れた入力 = 無音で 0)
#
# 正本: claude-config/hooks/report-beside-operation-guard.test.sh

set -uo pipefail

HOOK="$(cd "$(dirname "$0")" && pwd)/report-beside-operation-guard.py"
[ -f "$HOOK" ] || { echo "FAIL: hook が無い: $HOOK"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "SKIP: python3 不在 — selftest 省略"; exit 0; }

pass=0; fail=0
ok() { pass=$((pass+1)); echo "  PASS  $1"; }
ng() { fail=$((fail+1)); echo "  FAIL  $1"; }

echo "=== 述語 (--selftest) ==="
st="$(python3 "$HOOK" --selftest 2>&1)"; rc=$?
printf '%s\n' "$st" | sed 's/^/  /'
[ "$rc" -eq 0 ] && ok "selftest" || ng "selftest rc=$rc"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
python3 - "$TMP/t.jsonl" <<'E'
import json, sys
rows = [("m1", "B1", "Bash", {"command": "python3 ~/x/board/board.py submit --root /r --request q --summary x"}),
        ("m1", "S1", "SendMessage", {"to": "x", "message": "X を提出しました。"}),
        ("m2", "S2", "SendMessage", {"to": "x", "message": "X を提出しました。"})]
with open(sys.argv[1], "w", encoding="utf-8") as f:
    for mid, i, name, inp in rows:
        f.write(json.dumps({"type": "assistant", "message": {"id": mid, "content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}, ensure_ascii=False) + "\n")
E
send() {  # <tool_use_id> → 終了値と stderr
  err="$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"SendMessage","tool_use_id":sys.argv[1],"transcript_path":sys.argv[2],"tool_input":{"to":"x","message":"X を提出しました。"}}))' "$1" "$TMP/t.jsonl" | python3 "$HOOK" 2>&1 >/dev/null)"; rc=$?
}

echo "=== hook 入出力 ==="
send S1; [ "$rc" = 2 ] && [[ "$err" == *"次の応答で同じ便を送る"* ]] && ok "同じ応答に提出が並ぶ → exit 2 + 直し方" || ng "同じ応答に提出が並ぶ (rc=$rc)"
send S2; [ "$rc" = 0 ] && [ -z "$err" ] && ok "次の応答の便 → 無音" || ng "次の応答の便 (rc=$rc)"
err="$(python3 "$HOOK" 2>&1 <<< 'not json')"; rc=$?
[ "$rc" = 0 ] && [ -z "$err" ] && ok "壊れた入力 → 無音で通す" || ng "壊れた入力 (rc=$rc)"

echo "==== RESULT: PASS=$pass FAIL=$fail ===="
[ "$fail" -eq 0 ]
