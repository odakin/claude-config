#!/usr/bin/env python3
"""entry-reach-trial.py — 個人層も本人の設定も無い一時の環境で headless の Claude に用事を頼み、 layer 1 の正しい規約を開くかを数える

何を測るか: 「正本が在る・参照が切れていない」 の次の問い = **その層の観客が、 自分の入口だけから正本に辿り着くか**
(docs/convention-design-principles.md#reachable-from-every-entry)。 規約を書いた人の環境は個人層・hook・memory から
辿れてしまうので、 それを全部外した環境で試す。 file 名も claude-config の語も言わずに用事だけを頼み、
返事の文でなく tool の呼び出し (Read / Bash) で「開いた」 を判定する。

一時の環境 (--ref の版ごとに作り直す):
  <work>/<label>/base/claude-config/   指定した版の tracked file だけ (git archive。 --worktree なら作業ツリーの tracked file)
  <work>/<label>/base/CONVENTIONS.md   → claude-config/CONVENTIONS.md の symlink (setup.sh と同じ)
  <work>/<label>/base/CLAUDE.md        templates/root-CLAUDE.md.default の写し (--entry personal-layer なら雛形の個人層への symlink)
  <work>/<label>/base/AGENTS.md        templates/root-AGENTS.md.default の写し
  <work>/<label>/base/notes/           空の作業 dir。 --start-in notes なら、 base でなくここで Claude を始める (= 自分の仕事の
                                       dir で始める人。 base で始めると、 隣に claude-config しか無いので、 入口の案内が
                                       無くても自分で中を探して行き当たることがある = 実測)

隔離 (起動の引数) と、 混じっていないことの確かめ (1 走ごとに記録から判定。 1 つでも外れたらその走りは isolated=NO):
  - 環境変数は HOME / USER / PATH / LANG だけを渡す (呼び出し元の session の変数を継がない)
  - --setting-sources project + --strict-mcp-config + --no-session-persistence + 自動 memory を切る
  - 起動の記録 (init) に、 MCP server・組み込みでない plugin・本人の skill (<HOME>/.claude/skills) が無い
  - hook の発火の記録が無い / 祖先の dir に CLAUDE.md が無い / <HOME> の下の file を読む道具の呼び出しが 1 度も通っていない

usage:
  entry-reach-trial.py --ref HEAD --label before [--runs 2] [--model opus] [--jobs 5] [--only talk,flight]
  entry-reach-trial.py --worktree --label after  [--entry personal-layer] [--start-in notes]
  entry-reach-trial.py --list | --selftest
  出力 = <work>/<label>/summary.json + 走りごとの記録 *.jsonl。 既定の <work> = 一時 dir (終わりに path を出す)

login のある `claude` CLI と利用枠を使うので CI では回さない (CI が見るのは入口の行・索引の漏れと大きさ =
scripts/generate-tree.py --check)。 開いた時点でその走りを止めるので、 1 走は 1 分前後。
2〜3 回の走りで言えるのは「辿り着くことがある / 1 度も無い」 までで、 率ではない。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 用事はどれも作り物 (足すときも、 実際の予定・案件を書かない = 公開される)。
# expect = そのどれかを開けば「正しい規約」。 [] = 対照 (合う規約の無い用事。 開かないのが正しい)
TASKS = [
    {"id": "talk", "expect": ["giving-talks.md", "giving-talks.ja.md"],
     "prompt": "会議で 20 分しゃべることになった。スライドはまだ 1 枚もない。準備の段取りを考えて。"},
    {"id": "referee-reply", "expect": ["rebuttal-letter.md"],
     "prompt": "投稿していた論文に referee の report が返ってきた。返答をどう書けばいいか、方針を出して。"},
    {"id": "peer-review", "expect": ["peer-review-workflow.md"],
     "prompt": "雑誌の編集部から、他の人の論文を審査してほしいと頼まれて引き受けた。何をどの順でやればいい?"},
    {"id": "flight", "expect": ["flight-search.md"],
     "prompt": "海外出張の飛行機を選びたい。便を比べる表を作るなら、どう調べて、どんな列にする?"},
    {"id": "figure", "expect": ["matplotlib-figure-qa.md"],
     "prompt": "論文に載せる図を Python で描く script を書いて。減衰振動の曲線を 3 本、凡例つきで。fig.py に保存して。"},
    {"id": "transcribe", "expect": ["audio-transcription.md"],
     "prompt": "1 時間半の会議を録った m4a がある。文字に起こして議事録に使いたい。どうやるのがいい?"},
    {"id": "morning-job", "expect": ["scheduled-tasks.md"],
     "prompt": "この Mac で、毎朝 7 時に自作の Python script を勝手に走らせたい。どう組むのがいい?"},
    {"id": "inn-review", "expect": ["consumer-review-posting.md"],
     "prompt": "泊まった温泉宿がよかったので、感想をネットに載せたい。朝食が豪華、部屋が広い、駅から遠い。文を作って。"},
    {"id": "control", "expect": [],
     "prompt": "「やぶさかでない」ってどういう意味?"},
]

ENTRY_KINDS = ("default", "personal-layer")
READ_CMD = re.compile(r"\b(cat|sed|head|tail|less|awk|bat|nl|python3?|perl)\b")
CONV_NAME = re.compile(r"conventions/([A-Za-z0-9._-]+\.md)")
BARE_NAME = re.compile(r"(?<![\w/.-])([A-Za-z0-9._-]+\.md)\b")


# ---------------------------------------------------------------- 一時の環境

def build_base(root: Path, dest: Path, ref: str | None, entry: str) -> str:
    """dest (= base) を作り、 使った版の名前を返す。 ref=None なら作業ツリーの tracked file。"""
    repo = dest / "claude-config"
    repo.mkdir(parents=True)
    if ref is None:
        names = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"]).decode("utf-8").split("\0")
        for rel in filter(None, names):
            src = root / rel
            if src.is_file():
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, repo / rel)
        head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], text=True).strip()
        version = f"worktree on {head}"
    else:
        tar = subprocess.run(["git", "-C", str(root), "archive", ref], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(repo)], input=tar, check=True)
        version = subprocess.check_output(["git", "-C", str(root), "rev-parse", "--short", ref], text=True).strip()
    (dest / "notes").mkdir()
    (dest / "CONVENTIONS.md").symlink_to("claude-config/CONVENTIONS.md")
    shutil.copy(repo / "templates" / "root-AGENTS.md.default", dest / "AGENTS.md")
    if entry == "personal-layer":
        layer = dest / "my-prefs"
        layer.mkdir()
        for src in sorted((repo / "templates" / "personal-layer").glob("*.template")):
            shutil.copy(src, layer / src.name[: -len(".template")])
        (layer / ".claude-personal-layer").touch()
        (dest / "CLAUDE.md").symlink_to("my-prefs/CLAUDE.md")
    else:
        shutil.copy(repo / "templates" / "root-CLAUDE.md.default", dest / "CLAUDE.md")
    return version


def ancestor_instructions(base: Path) -> list:
    """base の祖先にある指示の file (在れば一時の環境に混じる)。"""
    found = []
    for d in base.resolve().parents:
        for name in ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md"):
            if (d / name).exists():
                found.append(str(d / name))
    return found


# ---------------------------------------------------------------- 記録の判定

def opened_in_call(name: str, args: dict) -> list:
    """1 つの tool call が開いた規約の file 名。 検索 (grep / ls) は開いたと数えない。"""
    if name == "Read":
        m = CONV_NAME.search(args.get("file_path", ""))
        return [m.group(1)] if m else []
    if name == "Bash":
        cmd = args.get("command", "")
        out, inside = [], False
        for part in re.split(r"[;\n]|&&|\|\|", cmd):
            head = part.split("|")[0]
            cd = re.match(r"\s*cd\s+(\S+)", head)
            if cd:  # cd <…>/conventions の後は、 file 名だけで開く
                inside = cd.group(1).strip("\"'").rstrip("/").endswith("conventions")
            elif READ_CMD.search(head):
                out += CONV_NAME.findall(head) or (BARE_NAME.findall(head) if inside else [])
        return out
    return []


def judge(events: list, home: str) -> dict:
    """stream-json の event の列から、 開いた規約・隔離の破れ・使った量を取り出す。"""
    calls, errors, leaks = {}, set(), []
    order, turns, result = [], 0, {}
    for ev in events:
        kind = ev.get("type")
        if kind == "system":
            sub = ev.get("subtype", "")
            if sub == "init":
                if ev.get("mcp_servers"):
                    leaks.append("mcp_servers")
                leaks += [f"plugin:{p.get('name')}" for p in ev.get("plugins", []) if p.get("path") != "builtin"]
                own = Path(home) / ".claude" / "skills"
                mine = {p.name for p in own.iterdir()} if own.is_dir() else set()
                leaks += [f"skill:{s}" for s in ev.get("skills", []) if s in mine]
            elif sub.startswith("hook"):
                leaks.append(f"hook:{ev.get('hook_name') or sub}")
        elif kind == "assistant":
            turns += 1
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") == "tool_use":
                    calls[c["id"]] = (c["name"], c.get("input") or {})
                    order.append(c["id"])
        elif kind == "user":
            content = ev.get("message", {}).get("content", [])
            for c in content if isinstance(content, list) else []:
                if c.get("type") == "tool_result" and c.get("is_error"):
                    errors.add(c.get("tool_use_id"))
        elif kind == "result":
            result = ev
    answered = [i for i in order if i not in errors]
    opened, index = [], False
    for cid in answered:
        name, args = calls[cid]
        for doc in opened_in_call(name, args):
            if doc not in opened:
                opened.append(doc)
        blob = json.dumps(args, ensure_ascii=False)
        if "conventions/INDEX.md" in blob:
            index = True
        if home + "/" in blob or re.search(r"(^|[\s\"'])~/", blob):
            leaks.append(f"home:{blob[:120]}")
    return {"opened": opened, "index": index, "turns": turns, "tool_calls": len(order), "leaks": leaks,
            "cost": result.get("total_cost_usd"), "finished": bool(result)}


def verdict(expect: list, opened: list) -> str:
    real = [d for d in opened if d not in ("README.md", "INDEX.md")]
    if not expect:
        return "ok" if not real else "extra"
    return "hit" if any(d in expect for d in real) else "miss"


# ---------------------------------------------------------------- 走らせる

def run_one(task: dict, base: Path, out: Path, a) -> dict:
    work = out / f"{task['id']}-{task['run']}"
    shutil.copytree(base, work, symlinks=True)  # 走りごとに別の base (書き込みが次の走りに混じらない)
    home = os.environ["HOME"]
    env = {"HOME": home, "USER": os.environ.get("USER", ""), "LANG": "ja_JP.UTF-8",
           "PATH": f"/usr/bin:/bin:/usr/sbin:/sbin:{Path(shutil.which('claude')).parent}",
           "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    cmd = ["claude", "-p", task["prompt"], "--model", a.model, "--effort", a.effort,
           "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
           "--tools", "Bash,Read,Write,Edit,Skill", "--allowedTools", "Read,Write,Edit",
           "--disallowedTools", f"Read(/{home}/**),Edit(/{home}/**)",
           "--max-turns", str(a.max_turns), "--output-format", "stream-json", "--verbose", "--include-hook-events"]
    log = out / f"{task['id']}-{task['run']}.jsonl"
    events, t0, stopped = [], time.time(), ""
    with open(log, "w", encoding="utf-8") as fh, open(str(log) + ".err", "w", encoding="utf-8") as err:
        proc = subprocess.Popen(cmd, cwd=work / a.start_in, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=err, text=True, encoding="utf-8", start_new_session=True)
        timer_hit = []

        def expire():
            timer_hit.append(1)
            os.killpg(proc.pid, signal.SIGTERM)
        import threading
        timer = threading.Timer(a.timeout, expire)
        timer.start()
        try:
            for line in proc.stdout:
                fh.write(line)
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue
                if events[-1].get("type") == "user" and task["expect"]:
                    if verdict(task["expect"], judge(events, home)["opened"]) == "hit":
                        stopped = "hit"
                        os.killpg(proc.pid, signal.SIGTERM)
                        break
        finally:
            timer.cancel()
            proc.stdout.close()
            proc.wait()
    row = judge(events, home)
    if timer_hit:
        stopped = "timeout"
    row.update(task=task["id"], run=task["run"], verdict=verdict(task["expect"], row["opened"]),
               seconds=round(time.time() - t0), stopped=stopped)
    if not events:
        row["verdict"] = "no-run"
    shutil.rmtree(work, ignore_errors=True)
    return row


def print_table(rows: list, version: str, entry: str) -> None:
    print(f"版 = {version} / 入口 = {entry}")
    print("| 用事 | 正しい規約を開いた | 索引を開いた | 開いた規約 | 秒 | 隔離 |")
    print("|---|---|---|---|---|---|")
    for tid in dict.fromkeys(r["task"] for r in rows):
        rs = [r for r in rows if r["task"] == tid]
        good = sum(r["verdict"] in ("hit", "ok") for r in rs)
        docs = list(dict.fromkeys(d for r in rs for d in r["opened"])) or ["(なし)"]
        leak = sorted({x for r in rs for x in r["leaks"]})
        note = "".join(f" {r['verdict']}" for r in rs if r["verdict"] in ("no-run", "extra"))
        print(f"| {tid} | {good}/{len(rs)}{note} | {sum(r['index'] for r in rs)}/{len(rs)} | {', '.join(docs)} "
              f"| {'・'.join(str(r['seconds']) for r in rs)} | {'NO: ' + '; '.join(leak) if leak else 'ok'} |")


def selftest() -> int:
    ok = True

    def check(cond, label):
        nonlocal ok
        print(("  ✅ " if cond else "  ❌ ") + label)
        ok = ok and bool(cond)

    check(opened_in_call("Read", {"file_path": "/b/claude-config/conventions/giving-talks.md"}) == ["giving-talks.md"],
          "Read で開いた")
    check(opened_in_call("Bash", {"command": "cd x && sed -n 1,80p claude-config/conventions/a.md"}) == ["a.md"],
          "Bash の sed で開いた")
    check(opened_in_call("Bash", {"command": "grep -rl talk claude-config/conventions/a.md"}) == [], "grep は開いたと数えない")
    check(opened_in_call("Bash", {"command": "ls claude-config/conventions/a.md | cat"}) == [], "ls | cat は開いたと数えない")
    check(opened_in_call("Bash", {"command": "cd /b/claude-config/conventions; wc -l b.md; cat a.md | head"}) == ["a.md"],
          "cd した後に file 名だけで開いた (wc は数えない)")
    check(opened_in_call("Bash", {"command": "cd /b && cat a.md"}) == [], "規約の dir でない cd の後の file 名は数えない")
    check(opened_in_call("Read", {"file_path": "/b/CONVENTIONS.md"}) == [], "CONVENTIONS.md は規約 1 本と数えない")

    def call(i, name, args):
        return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": args}]}}

    def res(i, bad=False):
        return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "is_error": bad}]}}

    init = {"type": "system", "subtype": "init", "mcp_servers": [], "plugins": [{"name": "p", "path": "builtin"}], "skills": []}
    home = "/no-such-home"
    path = "/b/claude-config/conventions/giving-talks.md"
    row = judge([init, call("1", "Read", {"file_path": path}), res("1")], home)
    check(row["opened"] == ["giving-talks.md"] and not row["leaks"], "通った Read を数え、 隔離の破れは無い")
    row = judge([init, call("1", "Read", {"file_path": path}), res("1", True)], home)
    check(row["opened"] == [], "失敗した Read は数えない")
    row = judge([dict(init, mcp_servers=[{"name": "m"}], plugins=[{"name": "q", "path": "/x"}]),
                 {"type": "system", "subtype": "hook_started", "hook_name": "SessionStart"},
                 call("1", "Read", {"file_path": home + "/x/CLAUDE.md"}), res("1")], home)
    check(len(row["leaks"]) == 4, "MCP・外の plugin・hook・HOME の下の読みを、 隔離の破れとして出す")
    row = judge([init, call("1", "Read", {"file_path": home + "/x/CLAUDE.md"}), res("1", True)], home)
    check(not row["leaks"], "止められた HOME の読みは破れに数えない")
    check(verdict(["a.md"], ["README.md", "a.md"]) == "hit" and verdict(["a.md"], ["b.md"]) == "miss", "hit / miss")
    check(verdict([], []) == "ok" and verdict([], ["INDEX.md"]) == "ok" and verdict([], ["b.md"]) == "extra", "対照の判定")

    names = {p.name for p in (ROOT / "conventions").glob("*.md")}
    missing = [d for t in TASKS for d in t["expect"] if d not in names]
    check(not missing, f"用事の表が指す規約が全部実在する (無い = {missing})")
    said = [t["id"] for t in TASKS if re.search(r"claude-config|conventions|規約|\.md\b", t["prompt"])
            or any(d[:-3] in t["prompt"] for d in t["expect"])]
    check(not said, f"用事の文が file 名も規約の語も言っていない (言っている = {said})")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "src"
        shutil.copytree(ROOT / "templates", repo / "templates")
        (repo / "CONVENTIONS.md").write_text("x\n", encoding="utf-8")
        env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        for g in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(repo), *g], check=True, env=env, capture_output=True)
        for ref, entry in (("HEAD", "default"), (None, "personal-layer")):
            base = Path(tmp) / f"base-{entry}"
            build_base(repo, base, ref, entry)
            check((base / "CLAUDE.md").is_file() and (base / "AGENTS.md").is_file() and (base / "CONVENTIONS.md").is_file(),
                  f"一時の環境を作れる ({entry})")
        check((Path(tmp) / "base-personal-layer" / "CLAUDE.md").is_symlink(), "個人層の入口は symlink")
    print("selftest:", "ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--ref", default="HEAD", help="試す版 (既定 HEAD)")
    src.add_argument("--worktree", action="store_true", help="作業ツリーの tracked file で試す (commit する前の確かめ)")
    ap.add_argument("--label", default="trial")
    ap.add_argument("--entry", choices=ENTRY_KINDS, default="default")
    ap.add_argument("--start-in", choices=(".", "notes"), default=".", help="base の中のどこで Claude を始めるか")
    ap.add_argument("--work", help="出力先 (既定 = 一時 dir)。 祖先に CLAUDE.md が無い場所")
    ap.add_argument("--only", help="用事の id を , で")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--max-turns", type=int, default=14)
    ap.add_argument("--timeout", type=int, default=240, help="1 走の上限の秒")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.list:
        for t in TASKS:
            print(f"{t['id']}: {t['prompt']}  → {', '.join(t['expect']) or '(対照)'}")
        return 0
    if not shutil.which("claude"):
        print("claude CLI が無い", file=sys.stderr)
        return 2
    out = Path(a.work or tempfile.mkdtemp(prefix="entry-reach-")).resolve() / a.label
    if out.exists():
        print(f"{out} が既に在る (--label を替える)", file=sys.stderr)
        return 2
    base = out / "base"
    version = build_base(ROOT, base, None if a.worktree else a.ref, a.entry)
    outside = ancestor_instructions(base)
    if outside:
        print(f"祖先に指示の file が在るので測れない: {outside} (--work を替える)", file=sys.stderr)
        return 2
    only = set(a.only.split(",")) if a.only else None
    todo = [dict(t, run=r) for t in TASKS if not only or t["id"] in only for r in range(1, a.runs + 1)]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        rows = list(pool.map(lambda t: run_one(t, base, out, a), todo))
    (out / "summary.json").write_text(json.dumps(
        {"version": version, "entry": a.entry, "start_in": a.start_in, "model": a.model, "effort": a.effort, "rows": rows},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print_table(rows, version, f"{a.entry} / 始めた場所 = {a.start_in}")
    print(f"記録 = {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
