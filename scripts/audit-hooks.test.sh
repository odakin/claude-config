#!/usr/bin/env bash
# audit-hooks.test.sh — audit-hooks.sh の、 settings の command から hook の file を取り出す読み方の試験 (偽の HOME で回す)
#
# 検査: python3 / env・VAR=値 / bash と option が先に立つ形でも file を読む (その行が「orphan: python3」 と「not registered」 に
#       化けない) / 登録だけ在って file の無い形は今までどおり orphan / 登録の無い hook は今までどおり not registered
# 実行: bash audit-hooks.test.sh   (全 pass で exit 0)。 依存 = jq・python3 (無ければ SKIP)

set -uo pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/audit-hooks.sh"
command -v jq >/dev/null 2>&1 || { echo "SKIP: jq が無い"; exit 0; }
command -v python3 >/dev/null 2>&1 || { echo "SKIP: python3 が無い"; exit 0; }

PASS=0; FAIL=0
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
ok() { PASS=$((PASS + 1)); echo "  PASS: $1"; }
ng() { FAIL=$((FAIL + 1)); echo "  FAIL: $1"; [ $# -ge 2 ] && printf '%s\n' "$2" | sed 's/^/      /'; }

mkdir -p "$T/.claude/hooks"
for f in by-python.py by-env.sh by-bash.sh plain.sh unlisted.sh; do
  case "$f" in
    *.py) printf '# %s\npass\n' "$f" > "$T/.claude/hooks/$f" ;;
    *)    printf '#!/bin/bash\n# %s\nexit 0\n' "$f" > "$T/.claude/hooks/$f" ;;
  esac
done
cat > "$T/.claude/settings.json" <<'JSON'
{"hooks": {
  "Stop": [{"hooks": [
    {"type": "command", "command": "python3 ~/.claude/hooks/by-python.py --stop"},
    {"type": "command", "command": "env A=1 B=2 ~/.claude/hooks/by-env.sh"},
    {"type": "command", "command": "bash -u ~/.claude/hooks/by-bash.sh x"},
    {"type": "command", "command": "~/.claude/hooks/plain.sh track"},
    {"type": "command", "command": "python3 ~/.claude/hooks/no-such-file.py"}]}]}}
JSON
out="$(HOME="$T" bash "$SELF" 2>&1)"

for w in python3 env bash; do
  grep -q "orphan: $w " <<< "$out" && ng "解釈系の語 ($w) を file と読まない" "$out" || ok "解釈系の語 ($w) を file と読まない"
done
for f in by-python.py by-env.sh by-bash.sh plain.sh; do
  grep -q "$f: not registered" <<< "$out" && ng "$f は登録済みと読む" "$out" || ok "$f は登録済みと読む"
done
grep -q 'orphan: .*/no-such-file.py' <<< "$out" && ok "foil: file の無い登録は orphan" || ng "foil: file の無い登録は orphan" "$out"
grep -q 'unlisted.sh: not registered' <<< "$out" && ok "foil: 登録の無い hook は not registered" || ng "foil: 登録の無い hook は not registered" "$out"

echo "==== RESULT: PASS=$PASS FAIL=$FAIL ===="
[ "$FAIL" -eq 0 ]
