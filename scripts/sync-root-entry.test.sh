#!/usr/bin/env bash
# sync-root-entry.test.sh — 個人層の無い人の入口が、 git pull だけで新しくなり、 手で直した file は 1 字も変わらないかの test
#
# 使い捨ての repo で、 配る側 (origin) と受け取る側 (<base>/claude-config) を作り、 setup.sh が置くのと同じ post-merge hook を
# 入れて本物の `git pull` を打つ。 固定する性質:
#   - 手で直していない CLAUDE.md・AGENTS.md は、 1 つ前の版からでも、 もっと古い版からでも、 pull だけで今の雛形と同じになる
#   - 手で直した file は 1 字も変わらず、 知らせは 1 回だけ出る。 索引を名指していれば知らせも出ない
#   - 個人層への symlink は symlink のまま・指す先も変わらない
#   - 入口の無い人には作らない / 差し替えの .tmp を残さない
#   - 履歴の無い clone (--depth 1) では、 古い版を「手で直した」 の側に倒す (= 触らない)
#   - setup.sh の裏の呼び方 (--no-link)・--check・別の settings では走らない
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
pass=0; fail=0
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
ok() { pass=$((pass + 1)); }
ng() { fail=$((fail + 1)); echo "FAIL: $1"; [ -n "${2:-}" ] && printf '  got: %s\n' "$2"; }
command -v jq >/dev/null 2>&1 || { echo "SKIP: jq が無い (post-merge hook は jq の在る機でだけ配線の script を呼ぶ)"; exit 0; }

export HOME="$TMP/home" GIT_CONFIG_NOSYSTEM=1
mkdir -p "$HOME/.claude"
git config --global user.name t; git config --global user.email t@example.invalid
git config --global init.defaultBranch main; git config --global pull.rebase false
C="templates/root-CLAUDE.md.default"; A="templates/root-AGENTS.md.default"

# --- 配る側: 雛形を 3 版 (v1 → v2 → v3)。 入口を揃える script は v3 で初めて入る ---
O="$TMP/origin"
mkdir -p "$O/templates" "$O/scripts/lib" "$O/hooks"
git -C "$O" init -q
cp "$ROOT/scripts/lib/merge-hook-event.sh" "$ROOT/scripts/lib/prune-retired-hooks.sh" "$O/scripts/lib/"
cp "$ROOT/hooks/retired-hooks.txt" "$O/hooks/"
printf '{}\n' > "$O/hooks/settings-entries.json"
printf 'x\n' > "$O/CONVENTIONS.md"
printf '#!/bin/sh\nexit 0\n' > "$O/scripts/sync-hook-settings.sh"
release() { printf '%s\n' "$2" > "$O/$C"; printf '%s\n' "$3" > "$O/$A"; git -C "$O" add -A; git -C "$O" commit -qm "$1"; }
release v1 "入口 v1" "entry v1"
V1="$(git -C "$O" rev-parse HEAD)"
release v2 "入口 v2" "entry v1"
V2="$(git -C "$O" rev-parse HEAD)"

# setup.sh が書く post-merge hook の本文そのもの
awk "/<< 'POST_MERGE_EOF'/{on=1; next} /^POST_MERGE_EOF\$/{on=0} on" "$ROOT/setup.sh" > "$TMP/post-merge"
[ -s "$TMP/post-merge" ] && ok || ng "setup.sh から post-merge hook の本文を取り出せる"

person() { # <名前> <手元の版> → $B = その人の base
  B="$TMP/$1"; mkdir -p "$B"
  git clone -q "$O" "$B/claude-config"
  git -C "$B/claude-config" reset -q --hard "$2"
  cp "$TMP/post-merge" "$B/claude-config/.git/hooks/post-merge"; chmod +x "$B/claude-config/.git/hooks/post-merge"
  cp "$B/claude-config/$C" "$B/CLAUDE.md"; cp "$B/claude-config/$A" "$B/AGENTS.md"
  printf '{}\n' > "$HOME/.claude/settings.json"
}
pull() { (cd "$B/claude-config" && git pull 2>&1); }

person old "$V1"; OLD="$B"
person prev "$V2"; PREV="$B"
person mine "$V2"; MINE="$B"; printf '自分の 1 行\n' >> "$MINE/CLAUDE.md"; cp "$MINE/CLAUDE.md" "$TMP/mine.before"
person knows "$V2"; KNOWS="$B"; printf '自分の行: claude-config/conventions/INDEX.md を引く\n' >> "$KNOWS/CLAUDE.md"
person layer "$V2"; LAYER="$B"; mkdir "$LAYER/my-prefs"; printf '私の規約\n' > "$LAYER/my-prefs/CLAUDE.md"
rm "$LAYER/CLAUDE.md"; ln -s my-prefs/CLAUDE.md "$LAYER/CLAUDE.md"
person none "$V2"; NONE="$B"; rm "$NONE/CLAUDE.md" "$NONE/AGENTS.md"

# --- v3 を配る: 入口に索引の案内が入り、 揃える script が届く ---
cp "$ROOT/scripts/sync-hook-settings.sh" "$ROOT/scripts/sync-root-entry.sh" "$O/scripts/"
release v3 "入口 v3 conventions/INDEX.md" "entry v3 conventions/INDEX.md"

for who in "$OLD" "$PREV"; do
  B="$who"; out="$(pull)"
  cmp -s "$B/CLAUDE.md" "$O/$C" && ok || ng "$(basename "$B"): pull だけで CLAUDE.md が今の雛形になる" "$out"
  cmp -s "$B/AGENTS.md" "$O/$A" && ok || ng "$(basename "$B"): pull だけで AGENTS.md が今の雛形になる" "$out"
  case "$out" in *"Updated: "*CLAUDE.md*) ok ;; *) ng "$(basename "$B"): 差し替えたことを 1 行出す" "$out" ;; esac
  [ -z "$(find "$B" -maxdepth 1 -name '*.tmp.*')" ] && ok || ng "$(basename "$B"): .tmp を残さない"
done

B="$MINE"; out="$(pull)"
cmp -s "$B/CLAUDE.md" "$TMP/mine.before" && ok || ng "手で直した CLAUDE.md は 1 字も変わらない"
cmp -s "$B/AGENTS.md" "$O/$A" && ok || ng "同じ人の、 直していない AGENTS.md は揃う"
[ "$(printf '%s\n' "$out" | grep -c '手で書いた file なので触っていない')" = 1 ] && ok || ng "手で直した人に 1 回知らせる" "$out"
release v4 "入口 v4 conventions/INDEX.md" "entry v4 conventions/INDEX.md"
out="$(pull)"
cmp -s "$B/CLAUDE.md" "$TMP/mine.before" && ok || ng "次の pull でも、 手で直した CLAUDE.md は変わらない"
case "$out" in *"手で書いた file"*) ng "知らせは 1 回だけ" "$out" ;; *) ok ;; esac

B="$KNOWS"; cp "$B/CLAUDE.md" "$TMP/knows.before"; out="$(pull)"
cmp -s "$B/CLAUDE.md" "$TMP/knows.before" && ok || ng "索引を名指した手書きの file も変わらない"
case "$out" in *"手で書いた file"*) ng "索引を名指していれば知らせない" "$out" ;; *) ok ;; esac

B="$LAYER"; out="$(pull)"
[ -L "$B/CLAUDE.md" ] && [ "$(cat "$B/my-prefs/CLAUDE.md")" = "私の規約" ] && ok || ng "個人層への symlink と、 指す先は変わらない"

B="$NONE"; out="$(pull)"
[ ! -e "$B/CLAUDE.md" ] && [ ! -e "$B/AGENTS.md" ] && ok || ng "入口の無い人には作らない" "$out"

# --- 履歴の無い clone では、 古い版かを確かめられない = 触らない ---
B="$TMP/shallow"; mkdir -p "$B"
git clone -q --depth 1 "file://$O" "$B/claude-config"
printf '入口 v1\n' > "$B/CLAUDE.md"
bash "$B/claude-config/scripts/sync-root-entry.sh" >/dev/null
[ "$(cat "$B/CLAUDE.md")" = "入口 v1" ] && ok || ng "履歴の無い clone では触らない"

# --- 裏の呼び方では走らない ---
B="$PREV"; git -C "$O" show "$V1:$C" > "$B/CLAUDE.md"
bash "$B/claude-config/scripts/sync-hook-settings.sh" --no-link >/dev/null 2>&1
bash "$B/claude-config/scripts/sync-hook-settings.sh" --check >/dev/null 2>&1
bash "$B/claude-config/scripts/sync-hook-settings.sh" "$TMP/other/settings.json" >/dev/null 2>&1
[ "$(cat "$B/CLAUDE.md")" = "入口 v1" ] && ok || ng "--no-link・--check・別の settings では入口に触らない"
bash "$B/claude-config/scripts/sync-hook-settings.sh" >/dev/null 2>&1
cmp -s "$B/CLAUDE.md" "$B/claude-config/$C" && ok || ng "既定の呼び方では揃える (上の 3 つが走らなかった対照)"

echo "sync-root-entry: pass=$pass fail=$fail"
[ "$fail" -eq 0 ]
