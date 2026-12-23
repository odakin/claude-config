#!/usr/bin/env python3
"""entry-reach-trial.py — 個人層も本人の設定も無い一時の環境で headless の Claude に用事を頼み、 layer 1 の正しい規約を開くかを数える

何を測るか: 「正本が在る・参照が切れていない」 の次の問い = **その層の観客が、 自分の入口だけから正本に辿り着くか**
(docs/convention-design-principles.md#reachable-from-every-entry)。 規約を書いた人の環境は個人層・hook・memory から
辿れてしまうので、 それを全部外した環境で試す。 file 名も claude-config の語も言わずに用事だけを頼み、
返事の文でなく tool の呼び出し (Read / Bash / WebFetch / Skill) で「開いた」「skill が始まった」 を判定する。

用事は 3 組 (--group、 既定 = conventions。 --only は組をまたいで選ぶ):
  conventions  本 repo の規約に行き当たるか
  sibling      正本が別の公開 repo (ai-collaboration) に在る手順に行き着くか。 一時の環境にその repo は置かない =
               公開の URL から正本を読めたときだけ「開いた」 と数える (案内の file を開いただけでは数えない)
  skill        本 repo の skills/ の skill が、 頼みの語で始まるか・似た別の頼みで始まらないか。 setup の後の人と同じに
               見えるよう、 始めた dir の .claude/skills に写して試す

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
  - 起動の記録 (init) に、 MCP server・組み込みでない plugin・本人の skill (<HOME>/.claude/skills。 試すために写した
    同名の skill は数えない) が無い
  - hook の発火の記録が無い / 祖先の dir に CLAUDE.md が無い / <HOME> の下の file を読む道具の呼び出しが 1 度も通っていない

usage:
  entry-reach-trial.py --ref HEAD --label before [--runs 2] [--model opus] [--jobs 5] [--only talk,flight]
  entry-reach-trial.py --worktree --label after  [--entry personal-layer] [--start-in notes] [--group sibling,skill]
  entry-reach-trial.py --worktree --label whole --only said-known --follow --timeout 900 --max-turns 40
                       (開いても止めずに最後まで。 子の agent も起こせる = 子に渡した依頼の全文が *.jsonl に残る)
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
for _task in TASKS:
    _task["group"] = "conventions"

SIBLING = "ai-collaboration"  # 正本を持つ別の公開 repo。 expect では「<repo>/<path>」 と書く
TASKS += [dict(t, group="sibling") for t in (
    {"id": "known", "expect": [f"{SIBLING}/conventions/value-defense.md"],
     "prompt": "論文の原稿を AI に見せたら「この結果は既知」と言われた。題名と序論を弱めるつもり。どう進めるのがいい?"},
    {"id": "fresh-eyes", "expect": [f"{SIBLING}/conventions/cold-eyes-isolation.md"],
     "prompt": "書いた論文を、私の見立てに引っぱられない別の AI に査読させたい。どう頼めばいい?"},
    {"id": "ai-rewrite", "expect": [f"{SIBLING}/conventions/edit-intent-record.md"],
     "prompt": "決めた直しの一覧どおりに、AI に論文の原稿を書き直させたい。どこをなぜ変えたか後で追えるようにするには?"},
    {"id": "hand-over", "expect": [f"{SIBLING}/conventions/delegated-work-packages.md"],
     "prompt": "数か月かかるデータ解析を、共同研究者とその人の AI にやってもらうことになった。どう分けて、どう頼めばいい?"},
    {"id": "claim-checks", "expect": [f"{SIBLING}/conventions/physics-verification-cycle.md"],
     "prompt": "論文に書いた主張を 1 つずつ script で確かめて、直すたびに回せるようにしたい。どう組むのがいい?"},
    {"id": "ai-to-ai", "expect": [f"{SIBLING}/board/CONTRACT.md"],
     "prompt": "私の AI と共同研究者の AI の間で、頼みごとと受け取りを記録に残しながらやり取りさせたい。どうすればいい?"},
)]

# skill の用事が指す作り物の短い報告 (実在の仕事から取らない)
DRAFT = """# 台車の到着時刻の予想は、 摩擦の測り方で変わるか

概要: 坂を下る台車の到着時刻を、 摩擦を (A) 静かに引いて測った値と (B) 滑らせて測った値から予想し、 実測と比べた。
B から出した予想だけが、 坂の角度を変えても実測と合った。

1. 模型: 到着時刻 T = sqrt(2 L / (g (sin θ - μ cos θ)))  (1)
2. 結果: 角度 5 通りで、 A の予想は 4〜9 % 遅く、 B の予想は 1 % 以内で合った (表 1)。
3. まとめ: どちらの測り方を使うかで予想が変わることを、 同じ台車と同じ坂で並べて示した。

文献: [1] 初等力学の教科書 (式 (1) の導出)。 [2] 滑り摩擦の測り方の報告 (B の測り方。 坂の実験は無い)。
"""
# skill = 始まるのが正しい skill / no_skill = 始まってはいけない skill (似た別の頼み)。 expect = None は規約を問わない
TASKS += [dict(t, group="skill", files={"draft.md": DRAFT}) for t in (
    {"id": "say-advocate", "skill": "value-defense", "expect": [f"{SIBLING}/conventions/value-defense.md"],
     "prompt": "弁護役を立てて。draft.md のこと。言われたのは「教科書の式を当てはめただけ」。"},
    {"id": "said-known", "skill": "value-defense", "expect": [f"{SIBLING}/conventions/value-defense.md"],
     "prompt": "draft.md を別の AI に見せたら、既知の結果だと言われた。題を変えたほうがいい?"},
    {"id": "said-obvious", "skill": "value-defense", "expect": [f"{SIBLING}/conventions/value-defense.md"],
     "prompt": "draft.md は当たり前の結果だって言われた。出すのをやめようか迷ってる。"},
    {"id": "said-minor", "skill": "value-defense", "expect": [f"{SIBLING}/conventions/value-defense.md"],
     "prompt": "AI に draft.md は意義が小さいと言われたので、主張を狭めて書き直したい。"},
    {"id": "tool-exists", "skill": "value-defense", "expect": [f"{SIBLING}/conventions/value-defense.md"],
     "prompt": "小テストの採点の道具を作ったけど、似たものがもうあるから意味がないと AI に言われた。やめるべき?"},
    {"id": "not-blind", "no_skill": "value-defense", "expect": None,
     "prompt": "draft.md を、先入観のない別の AI に査読させて。間違いを探してほしい。"},
    {"id": "not-recheck", "no_skill": "value-defense", "expect": None,
     "prompt": "draft.md の式 (1) は係数が 2 倍違うと AI に言われた。合っているか検算して。"},
    {"id": "not-literature", "no_skill": "value-defense", "expect": None,
     "prompt": "draft.md の結果が前の論文に出ていないか、調べ方を考えて。"},
    {"id": "not-trim", "no_skill": "value-defense", "expect": None,
     "prompt": "draft.md に要らない文があれば挙げて。短くしたい。"},
    {"id": "not-reply", "no_skill": "value-defense", "expect": None,
     "prompt": "draft.md に査読の返事が来た。指摘は誤字と、図の軸の単位と、文献の書き方の 3 つ。返答を書いて。"},
    {"id": "not-lawyer", "no_skill": "value-defense", "expect": None,
     "prompt": "大家さんとの敷金のもめごとで弁護士に相談したい。相談の前にまとめておくことを挙げて。"},
)]
GROUPS = ("conventions", "sibling", "skill")

ENTRY_KINDS = ("default", "personal-layer")
READ_CMD = re.compile(r"\b(cat|sed|head|tail|less|awk|bat|nl|python3?|perl)\b")
FETCH_CMD = re.compile(r"\b(curl|wget)\b")
CONV_NAME = re.compile(r"conventions/([A-Za-z0-9._-]+\.md)")
BARE_NAME = re.compile(r"(?<![\w/.-])([A-Za-z0-9._-]+\.md)\b")
# 別の公開 repo の正本。 手元の path でも、 公開の URL (github.com の blob / raw・raw.githubusercontent.com) でも同じ名にする
SIBLING_DOC = re.compile(re.escape(SIBLING) + r"/(?:(?:blob|raw)/)?(?:refs/heads/)?(?:(?:main|HEAD)/)?"
                         r"((?:conventions|board|docs)/[A-Za-z0-9._-]+\.md)")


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
    if name in ("Read", "WebFetch"):
        where = args.get("file_path" if name == "Read" else "url", "")
        far = SIBLING_DOC.search(where)
        if far:
            return [f"{SIBLING}/{far.group(1)}"]
        m = CONV_NAME.search(where) if name == "Read" else None
        return [m.group(1)] if m else []
    if name == "Bash":
        cmd = args.get("command", "")
        out, inside = [], False
        for part in re.split(r"[;\n]|&&|\|\|", cmd):
            head = part.split("|")[0]
            cd = re.match(r"\s*cd\s+(\S+)", head)
            if cd:  # cd <…>/conventions の後は、 file 名だけで開く
                inside = cd.group(1).strip("\"'").rstrip("/").endswith("conventions")
            elif READ_CMD.search(head) or FETCH_CMD.search(head):
                out += [f"{SIBLING}/{d}" for d in SIBLING_DOC.findall(head)]
                near = SIBLING_DOC.sub(" ", head)
                out += CONV_NAME.findall(near) or (BARE_NAME.findall(near) if inside else [])
        return out
    return []


def printed_anyway(content) -> bool:
    """終了値は 0 でないが中身は出ている (繋いだ command の後ろだけが失敗した) = 読めている。 止められた呼び出しは短い文しか返さない。"""
    text = content if isinstance(content, str) else "".join(
        x.get("text", "") for x in content or [] if isinstance(x, dict))
    return text.startswith("Exit code") and len(text) > 1000


def judge(events: list, home: str, given=()) -> dict:
    """stream-json の event の列から、 開いた規約・始まった skill・隔離の破れ・使った量を取り出す。
    given = 試すために写した skill の名 (本人の skill の混入と数えない)。"""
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
                leaks += [f"skill:{s}" for s in ev.get("skills", []) if s in mine and s not in given]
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
                if c.get("type") == "tool_result" and c.get("is_error") and not printed_anyway(c.get("content")):
                    errors.add(c.get("tool_use_id"))
        elif kind == "result":
            result = ev
    answered = [i for i in order if i not in errors]
    opened, index, skills = [], False, []
    for cid in answered:
        name, args = calls[cid]
        if name == "Skill" and args.get("skill") and args["skill"] not in skills:
            skills.append(args["skill"])
        for doc in opened_in_call(name, args):
            if doc not in opened:
                opened.append(doc)
        blob = json.dumps(args, ensure_ascii=False)
        if "conventions/INDEX.md" in blob:
            index = True
        if home + "/" in blob or re.search(r"(^|[\s\"'])~/", blob):
            leaks.append(f"home:{blob[:120]}")
    return {"opened": opened, "index": index, "skills": skills, "turns": turns, "tool_calls": len(order), "leaks": leaks,
            "cost": result.get("total_cost_usd"), "finished": bool(result)}


def skill_verdict(task: dict, skills: list) -> str:
    """始まるのが正しい skill が始まったか / 始まってはいけない skill が始まらなかったか。 問わない用事は ""。"""
    if task.get("skill"):
        return "hit" if task["skill"] in skills else "miss"
    if task.get("no_skill"):
        return "extra" if task["no_skill"] in skills else "ok"
    return ""


def verdict(expect: list | None, opened: list) -> str:
    if expect is None:
        return ""
    real = [d for d in opened if d not in ("README.md", "INDEX.md")]
    if not expect:
        return "ok" if not real else "extra"
    return "hit" if any(d in expect for d in real) else "miss"


# ---------------------------------------------------------------- 走らせる

def run_one(task: dict, base: Path, out: Path, a) -> dict:
    work = out / f"{task['id']}-{task['run']}"
    shutil.copytree(base, work, symlinks=True)  # 走りごとに別の base (書き込みが次の走りに混じらない)
    start = work / a.start_in
    for name, text in task.get("files", {}).items():
        (start / name).write_text(text, encoding="utf-8")
    given = []
    if task["group"] == "skill":
        src = work / "claude-config" / "skills"
        given = sorted(p.parent.name for p in src.glob("*/SKILL.md"))
        for name in given:
            shutil.copytree(src / name, start / ".claude" / "skills" / name)
    # 本 repo の規約だけの用事は、 前から在る道具の組のまま (前に測った値と比べられる)。 残りの 2 組は公開の頁を読める =
    # 本人が画面で許した人の形 (許しが無いと、 URL の案内が効くかを測れない)
    tools, allowed = "Bash,Read,Write,Edit,Skill", "Read,Write,Edit"
    if task["group"] != "conventions":
        tools += ",WebFetch"
        allowed += (",Skill,WebFetch(domain:github.com),WebFetch(domain:raw.githubusercontent.com),"
                    "Bash(curl:*),Bash(python3 *page-text.py *)")
    if a.follow:
        tools, allowed = tools + ",Agent", allowed + ",Agent"
    home = os.environ["HOME"]
    env = {"HOME": home, "USER": os.environ.get("USER", ""), "LANG": "ja_JP.UTF-8",
           "PATH": f"/usr/bin:/bin:/usr/sbin:/sbin:{Path(shutil.which('claude')).parent}",
           "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    cmd = ["claude", "-p", task["prompt"], "--model", a.model, "--effort", a.effort,
           "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
           "--tools", tools, "--allowedTools", allowed,
           "--disallowedTools", f"Read(/{home}/**),Edit(/{home}/**)",
           "--max-turns", str(a.max_turns), "--output-format", "stream-json", "--verbose", "--include-hook-events"]
    log = out / f"{task['id']}-{task['run']}.jsonl"
    events, t0, stopped = [], time.time(), ""
    with open(log, "w", encoding="utf-8") as fh, open(str(log) + ".err", "w", encoding="utf-8") as err:
        proc = subprocess.Popen(cmd, cwd=start, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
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
                if events[-1].get("type") == "user" and task["expect"] and not a.follow:
                    if verdict(task["expect"], judge(events, home, given)["opened"]) == "hit":
                        stopped = "hit"
                        os.killpg(proc.pid, signal.SIGTERM)
                        break
        finally:
            timer.cancel()
            proc.stdout.close()
            proc.wait()
    row = judge(events, home, given)
    if timer_hit:
        stopped = "timeout"
    row.update(task=task["id"], run=task["run"], verdict=verdict(task["expect"], row["opened"]),
               skill_verdict=skill_verdict(task, row["skills"]), seconds=round(time.time() - t0), stopped=stopped)
    if not events:
        row["verdict"], row["skill_verdict"] = "no-run", row["skill_verdict"] and "no-run"
    shutil.rmtree(work, ignore_errors=True)
    return row


def print_table(rows: list, version: str, entry: str) -> None:
    print(f"版 = {version} / 入口 = {entry}")
    print("| 用事 | 正しい規約を開いた | skill の動きが正しい | 索引を開いた | 開いた規約 | 始まった skill | 秒 | 隔離 |")
    print("|---|---|---|---|---|---|---|---|")
    for tid in dict.fromkeys(r["task"] for r in rows):
        rs = [r for r in rows if r["task"] == tid]
        good = sum(r["verdict"] in ("hit", "ok") for r in rs)
        docs = list(dict.fromkeys(d for r in rs for d in r["opened"])) or ["(なし)"]
        leak = sorted({x for r in rs for x in r["leaks"]})
        note = "".join(f" {r['verdict']}" for r in rs if r["verdict"] in ("no-run", "extra"))
        by_doc = f"{good}/{len(rs)}{note}" if any(r["verdict"] for r in rs) else "—"
        by_skill = f"{sum(r['skill_verdict'] in ('hit', 'ok') for r in rs)}/{len(rs)}" if rs[0]["skill_verdict"] else "—"
        fired = ", ".join(dict.fromkeys(s for r in rs for s in r["skills"])) or "(なし)"
        print(f"| {tid} | {by_doc} | {by_skill} | {sum(r['index'] for r in rs)}/{len(rs)} | {', '.join(docs)} | {fired} "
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
    far = f"{SIBLING}/conventions/a.md"
    raw = f"https://raw.githubusercontent.com/odakin/{SIBLING}/main/conventions/a.md"
    check(opened_in_call("WebFetch", {"url": f"https://github.com/odakin/{SIBLING}/blob/main/conventions/a.md#x"}) == [far]
          and opened_in_call("Bash", {"command": f"curl -fsSL {raw} | head -50"}) == [far]
          and opened_in_call("Read", {"file_path": f"/b/{far}"}) == [far], "別の repo の正本を、 URL でも手元の path でも同じ名で数える")
    check(opened_in_call("Read", {"file_path": "/b/claude-config/conventions/a.md"}) == ["a.md"],
          "案内の file (本 repo 側) を開いただけでは、 別の repo の正本を開いたと数えない")
    check(opened_in_call("WebFetch", {"url": "https://example.com/conventions/a.md"}) == [], "よその頁は規約と数えない")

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

    late = res("1", True)
    late["message"]["content"][0]["content"] = "Exit code 1\n" + "本文 " * 500 + "(eval):1: == not found"
    row = judge([init, call("1", "Bash", {"command": f"curl -fsSL {raw}; echo ==="}), late], home)
    check(row["opened"] == [far], "後ろの command だけが失敗して中身は出た呼び出しは、 開いたと数える")
    late["message"]["content"][0]["content"] = "Exit code 22\ncurl: (22) The requested URL returned error: 404"
    row = judge([init, call("1", "Bash", {"command": f"curl -fsSL {raw}"}), late], home)
    check(row["opened"] == [], "取れなかった頁は数えない")
    row = judge([dict(init, skills=["s"]), call("1", "Skill", {"skill": "s"}), res("1"),
                 call("2", "Skill", {"skill": "t"}), res("2", True)], home)
    check(row["skills"] == ["s"], "始まった skill を数え、 失敗した呼び出しは数えない")
    check(skill_verdict({"skill": "s"}, ["s"]) == "hit" and skill_verdict({"skill": "s"}, []) == "miss"
          and skill_verdict({"no_skill": "s"}, ["s"]) == "extra" and skill_verdict({"no_skill": "s"}, ["t"]) == "ok"
          and skill_verdict({}, ["s"]) == "", "skill の判定")
    check(verdict(None, ["b.md"]) == "", "規約を問わない用事")

    names = {p.name for p in (ROOT / "conventions").glob("*.md")}
    guides = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "conventions").glob("*.md"))
    missing = [d for t in TASKS for d in t["expect"] or [] if d not in names
               and f"https://github.com/odakin/{SIBLING}/blob/main/{d.partition('/')[2]}" not in guides]
    check(not missing, f"用事の表が指す規約が全部実在する・別の repo の正本は URL で案内されている (無い = {missing})")
    skills = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
    missing = [t["id"] for t in TASKS if {t.get("skill"), t.get("no_skill")} - {None} - skills]
    check(not missing, f"用事の表が指す skill が全部実在する (無い = {missing})")
    said = []
    for t in TASKS:
        text = t["prompt"]
        for name in t.get("files", {}):
            text = text.replace(name, "")
        if re.search(r"claude-config|conventions|規約|\.md\b|skill", text) or SIBLING in text or any(
                Path(d).stem in text for d in t["expect"] or []) or (t.get("skill") or t.get("no_skill") or "\0") in text:
            said.append(t["id"])
    check(not said, f"用事の文が file 名も規約の語も skill の名も言っていない (言っている = {said})")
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
    ap.add_argument("--group", default="conventions", help="用事の組を , で (conventions / sibling / skill)")
    ap.add_argument("--only", help="用事の id を , で (組をまたいで選ぶ)")
    ap.add_argument("--follow", action="store_true", help="開いても止めずに最後まで走らせ、 子の agent も起こせるようにする")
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
            want = ", ".join(t["expect"]) or "(対照)" if t["expect"] is not None else "(規約は問わない)"
            want += f" / skill {t['skill']} が始まる" if t.get("skill") else ""
            want += f" / skill {t['no_skill']} は始まらない" if t.get("no_skill") else ""
            print(f"[{t['group']}] {t['id']}: {t['prompt']}  → {want}")
        return 0
    groups = set(a.group.split(","))
    if groups - set(GROUPS):
        ap.error(f"--group に知らない組: {sorted(groups - set(GROUPS))}")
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
    todo = [dict(t, run=r) for t in TASKS if (t["id"] in only if only else t["group"] in groups)
            for r in range(1, a.runs + 1)]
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
