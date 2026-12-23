#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""subagent-reports.py — ある session が使った agent (subagent) の最終報告を、 会話記録から読み出す。--selftest 内蔵。

用途: agent の最終報告は呼び出した側の context にだけ渡り、 user には見えない。 文脈圧縮のあとや
session の締めの整理 (知見を正本へ移す) で、 委ねた先で分かったことを取りこぼさないために、
記録から報告を引き直す。

読む記録:
  <projects-dir>/<project>/<session id>/subagents/agent-*.jsonl  (Claude Code)
  <projects-dir>/<project>/<session id>/subagents/workflows/<run id>/agent-*.jsonl  (Workflow tool が起こした agent)
  同じ名前の agent-*.meta.json があれば description / agentType を添える。
  報告 = agent が受け渡しの呼び出し (SubagentHandback) で返した本文を**全部、 順に** (再開した agent は再開のたびに
  1 本返す)。 呼び出しが 1 つも無い記録 (古い形) だけ、 最後の assistant 発言の text を報告にする。
  ⚠️ 実測: 受け渡しの呼び出しで返す agent では「最後の text」 は作業途中の一言で、 報告が 2 本とも落ちていた。
  あわせて agent が書いた file (Write / Edit / MultiEdit / NotebookEdit の path) を並べる = 締めの整理で
  「その agent が上げた所」 と照合し、 二重に上げない・上げ漏れを見つけるため。
  ⚠️ agent の「考え中」 は記録に中身が残らない (実測: 40 か所すべて空) = 捨てた案・途中の発見・未検証は、
  委ねる側が spec で「報告か成果物に書け」 と頼んだ分しか後から引けない。

projects-dir の既定 = この機械の全部の設定 dir の projects/ (lib/claude_config_dirs.py):
  - ~/.claude/projects (desktop app の session)
  - 環境変数 CLAUDE_CONFIG_DIR が指す dir の projects/
  - ~/.claude-<名>/projects (アカウント固定の設定 dir = スマホから始めた session・無人 routine)
  --projects-dir を渡すとその dir だけ。 同じ session の写しが 2 つの設定 dir にあれば 1 回 (新しい方)。
  ⚠️ 0 件 = 「その session は agent を使っていない」 か「別のマシンの記録」。 見た dir を出すので読み分ける。

使い方:
  subagent-reports.py <session id か先頭の数文字>       # 既定は環境変数 CLAUDE_CODE_SESSION_ID
  subagent-reports.py abcd1234 --max-chars 2000
  subagent-reports.py abcd1234 --json
  subagent-reports.py abcd1234 --opened --term results.md --term '<その仕事だけの語>'
      # 報告の代わりに、 agent が実際に開いたものを並べる (盲検・札付けを頼んだ agent の受け取りの点検):
      # 道具の回数 / file の道具で触った path / 命令に出た手元の path と URL / 検索の語 /
      # --term・--terms-file の語が、 道具への入力・道具の出力・自動で入った文に出た回数。
      # ⚠️ 命令の中の path と URL は文字として拾う = 命令が呼んだ script の中で開いた物は出ない。 0 件の語も 0 と出す
      # (「出なかった」 は、 渡した語の範囲でだけ言える)。 here-document の本文は path・URL を拾わず、 語だけを数える。

OS: macOS / Linux / Windows (Git Bash・PowerShell) で同じに動く (標準 library だけ、 Python 3.8+、 path は pathlib、
出力は UTF-8 に固定 = Windows の cp932 console で絵文字が UnicodeEncodeError にならない)。
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

try:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
    import claude_config_dirs as _ccd
except Exception:  # pragma: no cover - 古い配置
    _ccd = None


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def candidate_projects_dirs(explicit=None):
    if explicit:
        return [Path(explicit).expanduser()]
    if _ccd is not None:
        return [Path(d) for d in _ccd.projects_dirs()]
    dirs = []
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env:
        dirs.append(Path(env).expanduser() / "projects")
    dirs.append(Path.home() / ".claude" / "projects")
    seen, out = set(), []
    for d in dirs:
        key = str(d.resolve()) if d.exists() else str(d)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


# Workflow tool が起こした agent は subagents/workflows/<run id>/ の下に入る (実測: 直下だけを見て 0 件と出していた)
AGENT_GLOBS = ("subagents/agent-*.jsonl", "subagents/workflows/*/agent-*.jsonl")


def find_agent_files(projects_dirs, session):
    if _ccd is not None:  # 同じ file・同じ session の写しは 1 回
        found = []
        for tail in AGENT_GLOBS:
            pat = "*/" + glob.escape(session) + "*/" + tail
            found.extend(Path(f) for _lab, f in _ccd.transcript_files(pat, roots=[str(d) for d in projects_dirs]))
        return found
    found = []
    for pdir in projects_dirs:
        if not pdir.is_dir():
            continue
        for proj in sorted(pdir.iterdir()):
            if not proj.is_dir():
                continue
            for sdir in sorted(proj.glob(session + "*")):
                sub = sdir / "subagents"
                if sub.is_dir():
                    for tail in AGENT_GLOBS:
                        found.extend(sorted(sub.glob(tail[len("subagents/"):])))
    return found


def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [c.get("text", "") for c in content
                 if isinstance(c, dict) and c.get("type") == "text"]
        return "\n".join(p for p in parts if p)
    return ""


def read_report(path):
    """(meta, reports, last timestamp, files written)。 reports = 受け渡しの本文の list (無ければ最後の text 1 本)。
    壊れた行は飛ばす。"""
    meta = {}
    mpath = path.with_name(path.name[:-len(".jsonl")] + ".meta.json")
    if mpath.is_file():
        try:
            meta = json.loads(mpath.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            meta = {}
    last_text, last_ts = "", ""
    handbacks, files = [], []
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or '"assistant"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("type") != "assistant":
                continue
            content = (rec.get("message") or {}).get("content")
            for x in content if isinstance(content, list) else []:
                if not isinstance(x, dict) or x.get("type") != "tool_use":
                    continue
                inp = x.get("input") or {}
                if x.get("name") == "SubagentHandback" and isinstance(inp.get("message"), str):
                    handbacks.append((inp["message"], rec.get("timestamp", "")))
                elif x.get("name") in FILE_TOOLS:
                    p = inp.get("file_path") or inp.get("notebook_path")
                    if isinstance(p, str) and p not in files:
                        files.append(p)
            text = _text_of(content)
            if text.strip():
                last_text, last_ts = text, rec.get("timestamp", "")
    if handbacks:
        return meta, [h for h, _ in handbacks], handbacks[-1][1], files
    return meta, ([last_text] if last_text else []), last_ts, files


HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?^\s*\2\b", re.S | re.M)
URL_RE = re.compile(r"https?://[^\s\"'\\)>|;]+")
LOCAL_RE = re.compile(r"(?<![\w:/.])(?:~|/[\w.@+-]+)(?:/[\w.@+%-]+)+")


def read_opened(path, terms=()):
    """agent が道具で実際に開いたもの (内容は出さない = path・URL・検索の語と、 渡した語の回数だけ)。"""
    tools, files, urls, local, searches = Counter(), [], [], Counter(), []
    hits = {t: {"input": 0, "output": 0, "injected": 0} for t in terms}

    def count(where, text):
        for t in terms:
            hits[t][where] += text.count(t)

    def keep(seq, x):
        if x and x not in seq:
            seq.append(x)

    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            if rec.get("attachment") is not None:
                count("injected", json.dumps(rec["attachment"], ensure_ascii=False))
            content = (rec.get("message") or {}).get("content")
            for x in content if isinstance(content, list) else []:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "tool_result":
                    count("output", json.dumps(x.get("content"), ensure_ascii=False))
                if x.get("type") != "tool_use":
                    continue
                name, inp = x.get("name") or "?", x.get("input") or {}
                tools[name] += 1
                if name == "SubagentHandback":      # 自分の報告 = 開いたものではない
                    continue
                count("input", json.dumps(inp, ensure_ascii=False))
                for k in ("file_path", "notebook_path", "path"):
                    if isinstance(inp.get(k), str):
                        keep(files, "{}: {}".format(name, inp[k]))
                if isinstance(inp.get("url"), str):
                    keep(urls, inp["url"])
                if isinstance(inp.get("query"), str):
                    keep(searches, "{}: {}".format(name, inp["query"]))
                if isinstance(inp.get("command"), str):
                    cmd = HEREDOC_RE.sub(" ", inp["command"])
                    for u in URL_RE.findall(cmd):
                        keep(urls, u.rstrip(".,"))
                    local.update(LOCAL_RE.findall(URL_RE.sub(" ", cmd)))
    return {"tools": dict(tools.most_common()), "files": files, "command_paths": dict(local.most_common()),
            "urls": urls, "searches": searches, "terms": hits}


def print_opened(op):
    print("  道具: " + (", ".join("{} {}".format(k, v) for k, v in op["tools"].items()) or "無し"))
    for title, seq in (("file の道具で触った path", op["files"]),
                       ("命令に出た手元の path", ["{} ({})".format(k, v) for k, v in op["command_paths"].items()]),
                       ("URL", op["urls"]), ("検索の語", op["searches"])):
        print("  {} ({}):".format(title, len(seq)))
        for x in seq:
            print("    " + x)
    for t, h in op["terms"].items():
        print("  語「{}」: 入力 {} / 出力 {} / 自動で入った文 {}".format(t, h["input"], h["output"], h["injected"]))


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(description="session が使った agent の最終報告を読み出す")
    ap.add_argument("session", nargs="?", default=os.environ.get("CLAUDE_CODE_SESSION_ID", ""),
                    help="session id か先頭の数文字 (既定 = $CLAUDE_CODE_SESSION_ID)")
    ap.add_argument("--projects-dir", default="")
    ap.add_argument("--max-chars", type=int, default=4000, help="1 報告の表示上限 (0 = 全文)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--opened", action="store_true", help="報告の代わりに、 agent が実際に開いたものを並べる")
    ap.add_argument("--term", action="append", default=[], help="--opened: 回数を数える語 (繰り返せる)")
    ap.add_argument("--terms-file", action="append", default=[], help="--opened: 語の一覧の file (1 行 1 語、 # は注記)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.session:
        ap.error("session id を渡す (または CLAUDE_CODE_SESSION_ID を設定)")
    terms = list(args.term)
    for tf in args.terms_file:
        terms += [t for t in (ln.split("#", 1)[0].strip() for ln in Path(tf).read_text(encoding="utf-8").splitlines()) if t]
    if terms and not args.opened:
        ap.error("--term / --terms-file は --opened と一緒に使う")
    pdirs = candidate_projects_dirs(args.projects_dir or None)
    files = find_agent_files(pdirs, args.session)
    rows = []
    for f in files:
        meta, reports, ts, written = read_report(f)
        rows.append({"file": str(f), "agentType": meta.get("agentType", ""),
                     "description": meta.get("description", ""), "timestamp": ts,
                     "reports": reports, "report": "\n\n".join(reports), "files_written": written})
        if args.opened:
            rows[-1]["opened"] = read_opened(f, terms)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    print("見た dir: " + ", ".join(str(d) for d in pdirs))
    print("agent の記録: {} 件 (session {})".format(len(rows), args.session))
    for i, r in enumerate(rows, 1):
        print("\n--- [{}] {} {} {}".format(i, r["agentType"], r["description"], r["timestamp"]).rstrip())
        print("    " + r["file"])
        if args.opened:
            print_opened(r["opened"])
            continue
        if not r["reports"]:
            print("(報告なし)")
        for k, body in enumerate(r["reports"], 1):
            if args.max_chars and len(body) > args.max_chars:
                body = body[:args.max_chars] + "\n… (以下略、 --max-chars 0 で全文)"
            if len(r["reports"]) > 1:
                print("  ── 報告 {}/{}".format(k, len(r["reports"])))
            print(body)
        if r["files_written"]:
            print("  書いた file ({}): {}".format(len(r["files_written"]), " / ".join(r["files_written"])))
    return 0


def selftest():
    import io
    import tempfile
    from contextlib import redirect_stdout
    failures = []

    def check(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            failures.append(name)
            if detail:
                print("     " + detail[:800])

    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "projects"
        sub = root / "-proj" / "abcd1234-0000" / "subagents"
        sub.mkdir(parents=True)
        recs = [
            {"type": "user", "message": {"content": "do it"}},
            {"type": "assistant", "timestamp": "t1", "message": {"content": [{"type": "text", "text": "途中経過"}]}},
            {"type": "assistant", "timestamp": "t2", "message": {"content": [{"type": "text", "text": "最終報告 ✅"}]}},
            {"type": "assistant", "timestamp": "t3", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}},
        ]
        (sub / "agent-x1.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n{broken\n", encoding="utf-8")
        (sub / "agent-x1.meta.json").write_text(json.dumps({"agentType": "opus55", "description": "調べる"}),
                                                encoding="utf-8")
        hb = [
            {"type": "user", "message": {"content": "調べて直して"}},
            {"type": "assistant", "timestamp": "h1", "message": {"content": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/r/a.md"}}]}},
            {"type": "assistant", "timestamp": "h2", "message": {"content": [
                {"type": "tool_use", "name": "SubagentHandback", "input": {"message": "報告その 1"}}]}},
            {"type": "user", "message": {"content": "続けて"}},
            {"type": "assistant", "timestamp": "h3", "message": {"content": [{"type": "text", "text": "途中の一言"}]}},
            {"type": "assistant", "timestamp": "h4", "message": {"content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": "/r/b.py"}},
                {"type": "tool_use", "name": "SubagentHandback", "input": {"message": "報告その 2"}}]}},
        ]
        (sub / "agent-x2.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in hb) + "\n",
                                            encoding="utf-8")
        other = root / "-proj" / "ffff0000" / "subagents"
        other.mkdir(parents=True)
        (other / "agent-y.jsonl").write_text(json.dumps(recs[2]) + "\n", encoding="utf-8")
        wf = sub / "workflows" / "wf_0001"
        wf.mkdir(parents=True)
        (wf / "agent-w1.jsonl").write_text(json.dumps(recs[2], ensure_ascii=False) + "\n", encoding="utf-8")

        out = io.StringIO()
        with redirect_stdout(out):
            rc = main(["abcd", "--projects-dir", str(root), "--json"])
        rows = json.loads(out.getvalue())
        check("prefix で該当 session だけを拾う", rc == 0 and len(rows) == 3, out.getvalue())
        check("Workflow tool の agent (subagents/workflows/<run>/) も拾う",
              any(Path(r["file"]).name == "agent-w1.jsonl" for r in rows), out.getvalue())
        rows_by = {Path(r["file"]).name: r for r in rows}
        r1 = rows_by.get("agent-x1.jsonl", {})
        check("受け渡しの呼び出しが無い記録は、 最後の text 発言を報告にする (tool だけの発言・壊れた行は飛ばす)",
              r1.get("report") == "最終報告 ✅" and r1.get("timestamp") == "t2", out.getvalue())
        r2 = rows_by.get("agent-x2.jsonl", {})
        check("受け渡しの本文を全部、 順に報告にする (途中の一言は報告にしない)",
              r2.get("reports") == ["報告その 1", "報告その 2"] and r2.get("timestamp") == "h4", out.getvalue())
        check("agent が書いた file を並べる", r2.get("files_written") == ["/r/a.md", "/r/b.py"], out.getvalue())
        check("meta の description を添える", r1.get("description") == "調べる", out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            main(["zzzz", "--projects-dir", str(root)])
        check("0 件は 0 件と見た dir を出す", "0 件" in out.getvalue() and str(root) in out.getvalue(),
              out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            main(["abcd", "--projects-dir", str(root), "--max-chars", "3"])
        check("--max-chars で切る", "最終報\n… (以下略" in out.getvalue(), out.getvalue())
        opened = [
            {"type": "user", "attachment": {"type": "instructions", "text": "案件一覧 秘密の語"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Read", "input": {"file_path": "/w/packet.md"}},
                {"type": "tool_use", "name": "WebSearch", "input": {"query": "omega spectrometer"}},
                {"type": "tool_use", "name": "WebFetch", "input": {"url": "https://example.org/a", "prompt": "p"}},
                {"type": "tool_use", "name": "Bash", "input": {"command":
                    "python3 /r/tool.py https://example.org/b.pdf --grep x; cat ~/w/n.txt\ncat > /w/o.py <<'E'\n/body/only/path 秘密の語\nE\n"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "results.md と results.md"}]}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "SubagentHandback", "input": {"message": "results.md は開いていない /z/z"}}]}},
        ]
        op_dir = root / "-proj" / "0pen0000" / "subagents"
        op_dir.mkdir(parents=True)
        (op_dir / "agent-o.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in opened) + "\n{broken\n", encoding="utf-8")
        tf = Path(td) / "terms.txt"
        tf.write_text("# 注記\n秘密の語  # この仕事だけの語\n\n", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            main(["0pen", "--projects-dir", str(root), "--opened", "--term", "results.md", "--terms-file", str(tf), "--json"])
        op = json.loads(out.getvalue())[0]["opened"]
        check("--opened: file の道具・URL・検索の語を並べる",
              op["files"] == ["Read: /w/packet.md"] and op["urls"] == ["https://example.org/a", "https://example.org/b.pdf"]
              and op["searches"] == ["WebSearch: omega spectrometer"], out.getvalue())
        check("--opened: 命令の中の手元の path を拾い、 URL の中と here-document の本文は拾わない",
              sorted(op["command_paths"]) == ["/r/tool.py", "/w/o.py", "~/w/n.txt"], out.getvalue())
        check("--opened: 語を入力・出力・自動で入った文に分けて数え、 自分の報告は数えない",
              op["terms"] == {"results.md": {"input": 0, "output": 2, "injected": 0},
                              "秘密の語": {"input": 1, "output": 0, "injected": 1}}, out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            main(["0pen", "--projects-dir", str(root), "--opened", "--term", "出ない語"])
        check("--opened: 0 件の語も 0 と出し、 報告の本文は出さない",
              "語「出ない語」: 入力 0 / 出力 0 / 自動で入った文 0" in out.getvalue() and "開いていない" not in out.getvalue(),
              out.getvalue())
        if _ccd is not None:  # 既定 = 全部の設定 dir (偽の HOME に既定とアカウント固定の 2 つ)
            home = Path(td) / "home"
            for cfg, sid in ((".claude", "abcd1234-0000"), (".claude-alt", "abcd5678-0000")):
                s = home / cfg / "projects" / "-proj" / sid / "subagents"
                s.mkdir(parents=True)
                (s / "agent-z.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
                                                 encoding="utf-8")
            saved = {k: os.environ.get(k) for k in ("CLAUDE_CONFIG_DIRS_HOME", "CLAUDE_CONFIG_DIR", "CLAUDE_PROJECTS_DIR")}
            try:
                for k in saved:
                    os.environ.pop(k, None)
                os.environ["CLAUDE_CONFIG_DIRS_HOME"] = str(home)
                out = io.StringIO()
                with redirect_stdout(out):
                    main(["abcd", "--json"])
                rows_all = json.loads(out.getvalue())
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            check("既定 = 全部の設定 dir (アカウント固定の dir の session の agent も拾う)",
                  sorted(Path(r["file"]).parts[-6] for r in rows_all) == [".claude", ".claude-alt"], out.getvalue())
    print("\n{}: {} failure(s)".format("FAIL" if failures else "OK", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
