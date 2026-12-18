#!/usr/bin/env bash
# guard-cli-form-guard.test.sh — guard-cli-form-guard.py の self-test (配信対象外)
#
# 実行: bash hooks/guard-cli-form-guard.test.sh   (exit code = fail 数)

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
HOOK="$HERE/guard-cli-form-guard.py"
REPO="$(cd "$HERE/.." && pwd -P)"
ARG="$REPO/scripts/agent-rule-guard.py"
MCG="$REPO/scripts/manuscript-claim-guard.py"
MCG_HOOK="$REPO/hooks/manuscript-claim-guard.py"
TAB=$'\t'
FAIL=0

payload_of() {
  python3 -c 'import json,sys; print(json.dumps({"tool_name": "Bash", "tool_input": {"command": sys.argv[1]}}))' "$1"
}

run() {  # run <期待する exit> <説明> <command> [env...]
  local want="$1" desc="$2" cmd="$3"; shift 3
  local payload got
  payload=$(payload_of "$cmd")
  got=$(printf '%s' "$payload" | env "$@" python3 "$HOOK" 2>/dev/null; echo $?)
  got="${got##*$'\n'}"
  if [ "$got" = "$want" ]; then
    echo "ok   - $desc"
  else
    echo "FAIL - $desc (want $want, got $got)"
    FAIL=$((FAIL + 1))
  fi
}

says() {  # says <止める文に含むべき語> <説明> <command>
  local want="$1" desc="$2" cmd="$3" err
  err=$(payload_of "$cmd" | python3 "$HOOK" 2>&1 >/dev/null)
  case "$err" in
    *"$want"*) echo "ok   - $desc" ;;
    *) echo "FAIL - $desc (止める文に「${want}」 が無い)"; FAIL=$((FAIL + 1)) ;;
  esac
}

APPLY="python3 $ARG apply --file /x/a.md --candidate /y/a.md --latest"

# 通すもの
run 0 "単独・絶対 path の apply" "python3 $ARG apply --file /x/a.md --candidate /y/a.md --change 'a; b && c | d' --latest"
run 0 "単独・絶対 path の approve (引用に日本語と記号)" "python3 $MCG approve --file /x/a.md --region authority:file --quote '「OK」; ほか'"
run 0 "読むだけ (grep)" "command grep -n foo scripts/manuscript-claim-guard.py"
run 0 "読むだけ (sed と pipe)" "sed -n 1,5p $ARG | head -3"
run 0 "engine に触れない command" "ls -la && git status"
run 0 "解析できない command は通す" "python3 scripts/agent-rule-guard.py --change 'unterminated"
# 通すもの: data と読める heredoc の本文の中の行
run 0 "heredoc の本文 (cat で file に、 区切りを引用)" "cat > /tmp/x.md <<'EOF'
- 当て方: $APPLY
EOF"
run 0 "heredoc の本文 (二重引用の区切り)" "cat > /tmp/x.md <<\"EOF\"
$APPLY
EOF"
run 0 "heredoc の本文 (<<- と tab で字下げした終わりの行)" "cat > /tmp/x.md <<-'EOF'
${TAB}$APPLY
${TAB}EOF"
run 0 "heredoc の本文 (引用しない区切り、 展開なし)" "cat > /tmp/x.md <<EOF
$APPLY
EOF"
run 0 "heredoc の本文 (commit message を -F - で)" "git commit -F - <<'EOF'
fix: $APPLY
EOF"
run 0 "heredoc の本文 (1 行に 2 つ)" "cat <<'A' > /tmp/a <<'B'
$APPLY
A
$APPLY
B"
run 0 "heredoc の本文の後に普通の command" "cat > /tmp/x.md <<'EOF'
$APPLY
EOF
wc -l /tmp/x.md"
# 通すもの: engine の path を代入するだけ
run 0 "代入した path を読むだけ (sed)" "S=$ARG; sed -n 1,5p \"\$S\""
run 0 "代入した path を読むだけ (grep)" "C=$MCG; command grep -n foo \$C"
# 通すもの: hooks/ の同名の守りの hook の --canary / --liveness
run 0 "同名の守りの hook の --canary" "python3 $MCG_HOOK --canary"
run 0 "同名の守りの hook の --canary --caller" "python3 $MCG_HOOK --canary --caller run-all-checks"
run 0 "同名の守りの hook の --liveness" "python3 $MCG_HOOK --liveness"

# 止めるもの
run 2 "cd と繋いだ形" "cd ~/Claude/claude-config && python3 scripts/agent-rule-guard.py apply --file a.md --latest"
run 2 "相対 path" "python3 scripts/agent-rule-guard.py approve --file a.md --latest"
run 2 "変数の代入と ; で繋いだ形" "SP=/tmp/x; python3 $ARG apply --candidate \$SP/a.md --latest"
run 2 "前置きの変数の代入" "FOO=1 python3 $ARG --help"
run 2 "pipe で繋いだ形" "python3 $ARG apply --file /x/a.md --latest 2>&1 | tail -3"
run 2 "改行で繋いだ形" "python3 $ARG --help
ls"
run 2 "python3 以外の interpreter" "/usr/bin/python3 $MCG --help"
run 2 "直接実行" "$ARG --help"
run 2 "別の場所の同名 engine" "python3 /tmp/elsewhere/scripts/agent-rule-guard.py --help"
# 止めるもの: heredoc があっても本文の外の呼び出し・本文が code の形
run 2 "本当の呼び出しに heredoc を stdin で付ける" "$APPLY <<'EOF'
z
EOF"
run 2 "heredoc の後の行の本当の呼び出し" "cat > /tmp/x.md <<'EOF'
z
EOF
python3 scripts/agent-rule-guard.py --help"
run 2 "heredoc の本文と本当の呼び出しの両方" "cat > /tmp/x.md <<'EOF'
$APPLY
EOF
cd /x && $APPLY"
run 2 "引用しない区切りで本文に \$( ) (shell が実行する)" "cat <<EOF
\$(python3 $ARG --help)
EOF"
run 2 "引用しない区切りで本文に backtick (shell が実行する)" "cat <<EOF
\`python3 $ARG --help\`
EOF"
run 2 "終わりの行が無い heredoc" "cat > /tmp/x.md <<'EOF'
$APPLY
"
run 2 "python3 - の heredoc (本文は code)" "python3 - <<'EOF'
python3 $ARG --help
EOF"
run 2 "bash の heredoc (本文は code)" "bash <<'EOF'
$APPLY
EOF"
run 2 "cat の本文を pipe で sh に" "cat <<'EOF' | sh
$APPLY
EOF"
run 2 "引用の外の \$( ) の中の heredoc" "eval \$(cat <<'EOF'
$APPLY
EOF
)"
run 2 "heredoc を含む ( ) を pipe で bash に" "(cat <<'EOF'
$APPLY
EOF
) | bash"
run 2 "heredoc を含む { } を pipe で sh に" "{ cat <<'EOF'
$APPLY
EOF
} | sh"
run 2 "process 置換の中の heredoc (bash <( … ))" "bash <(cat <<'EOF'
$APPLY
EOF
)"
run 2 "受け手が wrapper (arch)" "arch -arm64 bash <<'EOF'
$APPLY
EOF"
run 2 "受け手が wrapper (caffeinate)" "caffeinate -i bash <<'EOF'
$APPLY
EOF"
run 2 "受け手が ssh (本文は向こうの shell の code)" "ssh localhost <<'EOF'
$APPLY
EOF"
run 2 "受け手が list に無い (script の file を渡した python3)" "python3 /x/runner.py <<'EOF'
$APPLY
EOF"
run 2 "heredoc で書いた file を同じ command で bash に" "cat <<'EOF' > /tmp/u12.sh
$APPLY
EOF
bash /tmp/u12.sh"
run 2 "heredoc で書いた file を同じ command で直接実行" "cat > /tmp/u12.sh <<'EOF'
$APPLY
EOF
chmod +x /tmp/u12.sh && /tmp/u12.sh"
run 2 "tee で書いた file を同じ command で source" "tee /tmp/u12.sh <<'EOF' >/dev/null
$APPLY
EOF
source /tmp/u12.sh"
# 止めるもの: 代入した engine の path を呼び出しに使う形
run 2 "代入した path を interpreter の後で使う" "G=$ARG; python3 \$G --help"
run 2 "代入した path を \${NAME} で interpreter の後に" "G=$ARG; python3 \"\${G}\" --help"
run 2 "代入した path を直接実行" "G=$ARG; \"\$G\" --help"
run 2 "代入した path を interpreter の option の後で使う" "G=$ARG; python3 -u \$G approve"
run 2 "engine の絶対 path を interpreter の option の後で使う" "python3 -u $ARG --help"
run 2 "engine を python の値をとる option の後で使う" "python3 -W ignore $ARG --help"
run 2 "語の途中の # (\${x#y}) の後の、 代入した path の呼び出し" "G=$ARG; for fr in 'a|b'; do f=\${fr%%|*}; r=\${fr#*|}; python3 \$G approve --file \"\$f\" --region \"\$r\" --latest; done"
run 2 "語の途中の # の後の相対 path の呼び出し" "x=\${y#z}; python3 scripts/agent-rule-guard.py --help"
run 0 "語の頭の # の comment の中の呼び出しの文字列" "ls # python3 scripts/agent-rule-guard.py --help"
# 止めるもの: 同名の守りの hook の --canary / --liveness 以外の起動
run 2 "同名の守りの hook を別の option で" "python3 $MCG_HOOK --stop"
run 2 "同名の守りの hook の --canary と相対 path の呼び出しを繋ぐ" "python3 $MCG_HOOK --canary && python3 scripts/agent-rule-guard.py --help"

# 止める文
says "名前を変えた写しで避けない" "別の場所の engine で止めた文が写しの改名を禁じる" "python3 /tmp/elsewhere/scripts/agent-rule-guard.py --selftest"
says "python3 と engine の間に option がある" "option を挟んだ呼び出しで止めた文がその形を言う" "python3 -u $ARG --help"
says "Write tool で file に書く" "heredoc を含む command で止めた文が本文の書き方を言う" "python3 - <<'EOF'
python3 $ARG --help
EOF"

# 無効化
run 0 "CLAUDE_GUARD_CLI_FORM_GUARD=0 で止めない" "python3 scripts/agent-rule-guard.py --help" CLAUDE_GUARD_CLI_FORM_GUARD=0

# 検収係の承認の側 (4): approve-edit の打ち方
AE="python3 /b/ai-collaboration/board/board.py approve-edit --root /b/agent-board --agent claude --session role-x-reviewer --request r --file /w/hooks/a.sh --candidate /c/w__hooks__a.sh --region authority:file --stopped 'a; b | c' --checked 'x → y' --nothing-lost z"
run 0 "approve-edit の単純な 1 command" "$AE"
run 0 "approve-edit の末尾の 2>&1" "$AE 2>&1"
run 2 "approve-edit を tail に pipe" "$AE 2>&1 | tail -3"
run 2 "approve-edit の前に cd を繋ぐ" "cd /b && $AE"
run 2 "approve-edit の後に別の command" "$AE; echo done"
run 2 "approve-edit の出力を file に" "$AE > /tmp/out.log"
run 2 "approve-edit を変数の path で" "B=/b/ai-collaboration/board/board.py; ${AE/\/b\/ai-collaboration\/board\/board.py/\$B}"
run 0 "approve-edit の語を探すだけ" "grep -rn approve-edit /b | head"
run 0 "approve-edit の help" "python3 /b/ai-collaboration/board/board.py approve-edit --help | head -20"
says "前景の単純な 1 command" "approve-edit で止めた文が打ち方を言う" "$AE | tail -3"
got=$(python3 -c 'import json,sys; print(json.dumps({"tool_name": "Bash", "tool_input": {"command": sys.argv[1], "run_in_background": True}}))' "$AE" | python3 "$HOOK" 2>/dev/null; echo $?)
if [ "${got##*$'\n'}" = "2" ]; then echo "ok   - 背景の approve-edit は止める"; else echo "FAIL - 背景の approve-edit は止める (got $got)"; FAIL=$((FAIL + 1)); fi

# 検収係の承認の側 (5): 検収所の窓の command (合成の作業ルート = 対象の repo・個人層・掲示板・窓の印)
FX="$(mktemp -d)"
FX="$(cd "$FX" && pwd -P)"
python3 - "$FX" <<'PY'
import json, os, subprocess, sys
from pathlib import Path
fx = Path(sys.argv[1]); base = fx / "base"; role = "role-work-chore-reviewer"
native = "bbbbbbbb-1111-2222-3333-444444444444"
env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
def commit(repo):
    for a in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "a", "--no-verify"]):
        subprocess.run(["git", "-C", str(repo), *a], check=True, env=env, capture_output=True)
put(base / "work/.agent-rule-guard.json", '{"version": 1, "protect_paths": ["hooks/*"]}\n')
put(base / "work/hooks/a.sh", "#!/bin/sh\necho 1\n"); commit(base / "work")
put(base / "prefs/.claude-personal-layer", ""); put(base / "prefs/CLAUDE.md", "# x\n")
put(base / "prefs/reviewer-delegation.json", json.dumps({"version": 1, "enabled": True, "rule": "x", "owner_ruling": "x",
    "board_root": "board", "reviewer_roles": [role], "repos": ["work"], "owner_paths": []})); commit(base / "prefs")
cand = fx / "cand/work__hooks__a.sh"; put(cand, "#!/bin/sh\necho 2\n")
def ev(i, kind, actor, **kw):
    e = {"schema_version": 2, "event_id": f"20000101T00000{i}Z-claude-a0000{i}", "thread_id": "t", "project": {"key": "work", "repo": None},
         "actor": actor, "kind": kind, "source_policy": "ordinary", "created_at": f"2000-01-01T00:00:0{i}Z", "lease_until": None,
         "summary": "x", "references": [], "supersedes": [], "request_id": "20000101T000000Z-claude-a00000", **kw}
    put(base / f"board/events/work/t/{e['event_id']}--{e['event_id']}.json", json.dumps(e))
w = {"agent": "claude", "task": "cccccccc (opus)", "session_id": "role-work-w"}
ev(0, "request", {"agent": "claude", "task": "x", "session_id": "aaaaaaaa-1111-2222-3333-444444444444"}, acceptance="x",
   assignee={"agent": "claude", "session_id": "role-work-w"}, initial_reviewer={"agent": "claude", "session_id": role})
ev(1, "claim", w, lease_until="2099-01-01T00:00:00Z")
ev(2, "submit", w, reply_to="20000101T000001Z-claude-a00001", deliverables=[str(cand)])
put(fx / f"state/{native}.json", json.dumps({"roots": {str(base / "board"): [role]}}))
PY
desk() {  # desk <期待する exit> <説明> <session> <command>
  local got
  got=$(python3 -c 'import json,sys; print(json.dumps({"tool_name": "Bash", "session_id": sys.argv[1], "tool_input": {"command": sys.argv[2]}}))' "$3" "$4" \
    | REVIEW_DESK_STATE_DIR="$FX/state" python3 "$HOOK" 2>/dev/null; echo $?)
  if [ "${got##*$'\n'}" = "$1" ]; then echo "ok   - $2"; else echo "FAIL - $2 (want $1, got $got)"; FAIL=$((FAIL + 1)); fi
}
DESK="bbbbbbbb-1111-2222-3333-444444444444"
if [ ! -f "$REPO/../ai-collaboration/board/board_candidates.py" ]; then
  echo "skip - ai-collaboration が隣に無い = 検収所の窓で止める試験を回していない"
  desk() { :; }
fi
desk 2 "検収所の窓で候補を python に渡す" "$DESK" "python3 $FX/cand/work__hooks__a.sh"
desk 2 "検収所の窓で候補を変数の command に渡す" "$DESK" "F=$FX/cand/work__hooks__a.sh; bash -n \"\$F\""
desk 0 "検収所の窓で候補を読む" "$DESK" "diff $FX/base/work/hooks/a.sh $FX/cand/work__hooks__a.sh | head"
desk 0 "検収所の窓で候補を別の dir へ写す" "$DESK" "cp $FX/cand/work__hooks__a.sh $FX/copy/a.sh"
desk 0 "検収所の窓の関係ない command" "$DESK" "git status && ls"
desk 0 "理由つきの印で通す" "$DESK" "python3 $FX/cand/work__hooks__a.sh  # [desk-write-ok: 本人の答えで当てる]"
desk 0 "印の無い窓は止めない" "cccccccc-1111-2222-3333-444444444444" "python3 $FX/cand/work__hooks__a.sh"
rm -rf "$FX"

# 部品が無い・壊れているときは止めない (fail-open)
TMPR="$(mktemp -d)"; mkdir -p "$TMPR/hooks" "$TMPR/scripts"; cp "$HOOK" "$TMPR/hooks/"
got=$(payload_of "$AE | tail -3" | python3 "$TMPR/hooks/guard-cli-form-guard.py" 2>/dev/null; echo $?)
if [ "${got##*$'\n'}" = "0" ]; then echo "ok   - 部品が無ければ止めない"; else echo "FAIL - 部品が無ければ止めない (got $got)"; FAIL=$((FAIL + 1)); fi
rm -rf "$TMPR"

# 壊れた payload は通す (fail-open)
got=$(printf '{not json' | python3 "$HOOK" 2>/dev/null; echo $?)
if [ "${got##*$'\n'}" = "0" ]; then echo "ok   - 壊れた JSON は通す"; else echo "FAIL - 壊れた JSON は通す (got $got)"; FAIL=$((FAIL + 1)); fi

echo "fail=$FAIL"
exit "$FAIL"
