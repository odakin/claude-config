#!/usr/bin/env python3
"""reviewer-approval-precheck.py — 検収係の承認 (掲示板の approve-edit) が当てる段で断られる形を、 書く前と command を打つ前に、 守りの道具と同じ関数で照らす

なぜ:
  検収係の承認は、 守りの道具 (manuscript-claim-guard.py の verify_reviewer_approval) が当てる段で検収係の会話記録と候補の
  置き場を照らし、 1 つでも外れれば断る。 照らすのが当てる段だけだと、 検収係は断られる承認を書けてしまい、 worker が当てて
  初めて分かる (実測: 読むだけのつもりの command を「書いた」 と数えられた窓・共有の folder の候補・領域の誤り)。 この道具は
  同じ照らしを、 承認を書く前 (board.py の approve-edit) と、 検収所の窓が command を打つ前 (guard-cli-form-guard.py) に回す。
  判定は守りの道具の関数を呼ぶだけで、 ここに数え方の写しを持たない。 この道具が通しても守りの道具は当てる時に全部照らす =
  通るものは増えない。

使い方 (どれも読むだけ。 照らせないときは止めない側に倒し、 理由を出す):
  python3 reviewer-approval-precheck.py check < request.json
      承認を書く前の照らし。 stdin の JSON = {"repo": <当てる repo の絶対 path>, "file": <repo 相対 path>,
      "candidate": <候補の絶対 path>, "native": <検収係の native session id>, "request": <依頼の id>,
      "events": [<同じ thread の event>…], "submission": <提出の event>, "regions": [...], "relax_why": "…", "mode": "100644"}
      stdout = {"problems": ["…"], "skipped": "<照らせなかった理由>"}。 problems が空 = 当てる段で断られる形は見つからない
      (見ていないもの = 引き受けの lease・承認の後に動いた依頼・基準の版 = どれも書いた後に変わる)
  python3 reviewer-approval-precheck.py scope --native <id>
      その窓が検収役で、 検収を待っている提出の候補と当てる file
  python3 reviewer-approval-precheck.py --selftest
hook からは module として読む: approve_edit_form(command, background) / desk_write(native, command)。

検収所の窓の印: 掲示板の道具が、 検収役の役 id で投稿した窓ごとに `<state dir>/<native id>.json`
  ({"roots": {<掲示板の root>: [<役 id>…]}}) を書く (board.py の mark_review_desk)。 印の無い窓では hook は何も読まない。
  state dir = 環境変数 REVIEW_DESK_STATE_DIR、 既定 ~/.claude/state/review-desk。
止める範囲 (desk_write) は 3 つ。 (1) 候補の平らな名 (`<repo>__<dir>__<file>`) を「書いた」 と数えられる形の command は、 検収中か
  どうかに依らず止める = 同じ file の候補は次の提出でも同じ名で、 守りの道具は dir の分からない語を名だけで照らす (実測: 前の
  検収で値を比べただけの command が、 後の依頼の承認を無効にした)。 (2) 番がその窓の役に在る提出 (検収待ち) の、 検収係の承認で当てる候補は全部 (引き受けの前も = 守りの道具は候補の側を会話記録の
  全部で数える)、 当てる file はその窓がその依頼を引き受けた後だけ (守りの道具は対象の側を引き受けの後だけ数える)。 守りの道具が
  止めない file と本人に残した file は、 承認に回らないので入れない (approvable)。 (3) どの file の名にも当たる語を持つ command
  (輪の `case … in` の最後の枝の `*)`・`cp dir/*.py …`・逆斜線や [ ] を含む sed の型 = any_write)。 守りの道具はこれを、 まだ出ていない
  候補にも書いたと数える = 1 回打つと、 その窓は後のどの承認も当てる段で断られる (実測: CI を待つ輪の `*)` 1 つ)。
正本 = ai-collaboration/board/CONTRACT.md#edit-approval、 conventions/agent-rule-ownership.md#reviewer-delegation。
OS: macOS / Linux / Windows (Git Bash) で同じ (標準 library だけ、 git が要る)。
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
GUARD = HERE / "manuscript-claim-guard.py"
PICKUP_HEAD = "引き受けた:"
SCOPE_DAYS = 45  # これより長く動いていない thread の提出は見ない (検収待ちのまま残った古い票で command を止めない)
NATIVE_RE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
FLAT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*__[A-Za-z0-9_.-]*[A-Za-z0-9_]")
NOWHERE = Path("/nowhere")  # 名だけで数えられるかを照らす時の、 どこにも無い dir
ANY_DIR = "zq-no-such-dir"  # まだ出ていない候補の代わりに照らす、 作り物の置き場と名 (末尾の形ごとに 1 つ)
ANY_NAMES = tuple(f"zq-repo__zq-dir__zq-file{s}" for s in (".py", ".sh", ".md", ".json"))
ANY_SIDE = "どの候補の名でも"
OK_MARK = re.compile(r"\[desk-write-ok:\s*[^\]\s][^\]]*\]")
_GUARD = None


def guard():
    """守りの道具の module (1 process に 1 回)。 判定だけに使う = 記録を書く関数は止めておく。"""
    global _GUARD
    if _GUARD is None:
        name = "guard_for_reviewer_precheck"
        spec = importlib.util.spec_from_file_location(name, GUARD)
        g = importlib.util.module_from_spec(spec)
        sys.modules[name] = g
        spec.loader.exec_module(g)
        g.note_exemption = lambda *a, **k: None  # 承認なしで通った追記の記録は、 実際に当てた時の道具が書く
        _GUARD = g
    return _GUARD


def state_dir() -> Path:
    return Path(os.path.expanduser(os.environ.get("REVIEW_DESK_STATE_DIR") or "~/.claude/state/review-desk"))


# ---------------------------------------------------------------- 承認を書く前の照らし

def _changes(g, repo: Path, rel: str, old: str, new: str, mode: str) -> list[dict]:
    """当てる段 (apply_mode) と同じ組み立ての、 保護領域の変更の並び (作業ツリー → 候補と HEAD → 候補)。"""
    target = repo / rel
    baseline = g.head_text(repo, rel)
    cfg = g.load_config(repo)
    changes = list(g.protected_changes(rel, old, new, repo, cfg, authority=True, baseline=baseline, refusal_live=False))
    if baseline != old:
        changes += g.protected_changes(rel, baseline, new, repo, cfg, authority=True, refusal_live=False)
    changes += g.authority_mode_changes(rel, baseline, new, repo, after_mode=mode)
    changes += g.authority_mode_changes(rel, old, new, repo, after_mode=mode,
                                        before_mode=g.worktree_mode(target) if target.exists() else "000000")
    return list({(c["region"], c["kind"], c.get("target_mode")): c for c in changes}.values())


def scope_problems(g, cfg: dict, repo: Path, rel: str, cand: Path, mode: str, regions: list[str],
                   relax_why: str) -> list[str]:
    """委任の範囲・領域・緩めの語の照らし (verify_reviewer_approval の前半と同じ関数)。"""
    target = repo / rel
    new = g.read_text(cand)
    old = g.read_text(target) if target.exists() else ""
    if new is None or old is None:
        return ["候補か当てる file を UTF-8 の text として読めない"]
    changes = _changes(g, repo, rel, old, new, mode)
    head_mode = g._head_mode(repo, rel)
    out = []
    for before, cur, there in ((old, g.worktree_mode(target) if target.exists() else "000000", target.exists()),
                               (g.head_text(repo, rel), head_mode, head_mode != "000000")):
        why = g.reviewer_scope_problem(cfg, repo, rel, changes, before, new, mode, cur, there)
        if why:
            out.append(f"{why} = 検収係の承認では当てられない。 この file は本人の答えで当てる (依頼元に渡す)")
            break
    stopped = sorted({str(c["region"]).split("~", 1)[0] for c in changes})
    missing = [r for r in stopped if r not in regions]
    if missing:
        out.append(f"--region に、 守りの道具が止める領域 {' '.join(missing)} が無い (止まる領域の全部 = {' '.join(stopped)}。"
                   " 当てる段は承認が止まった領域を全部覆うことを求める)")
    if any("緩和の語「" in str(c.get("detail", "")) for c in changes) and not relax_why:
        out.append("緩めの語で止まる変更なのに --relax-why (その語の位置と、 緩めでない理由) が無い")
    return out


def transcript_problem(g, native: str, events: list[dict], request: str, target: Path, cand: Path, rel: str,
                       home: Path) -> str:
    """検収係の会話記録が候補・対象を書いたと数えられるか (verify_reviewer_approval の後半と同じ関数・同じ境)。"""
    path = g._reviewer_transcript(native, home)
    if path is None:
        return f"この窓 ({native[:8]}) の会話記録がこの機械に無い = 当てる段で、 承認を書いた session を確かめられない"
    rows = g._tool_rows(path)
    if rows is None:
        return (f"この窓 ({native[:8]}) の会話記録に読めない行がある = 当てる段で、 書いていないことを確かめられない"
                " (書きかけの行なら、 もう 1 度打つ)")
    uses, results = rows
    targets = [target.resolve(strict=False), cand]
    start = g._pickup_boundary(uses, results, events, request)
    keys = list(uses)
    cand_rels = [rel] if str(cand).endswith("/" + rel) else []
    by_cand = g.reviewer_wrote_target(uses, [cand], cand_rels, results)
    if start is None:
        wrote = g.reviewer_wrote_target(uses, targets, [rel], results)
        if wrote and not by_cand:
            return (f"この窓が当てる file を書いたと数えられる ({wrote})。 ただし、 この窓の会話記録にこの依頼の引き受けの印が"
                    " 無いので、 引き受けの前の command まで数えている = 先に掲示板の pickup をこの依頼に打ってから、"
                    " approve-edit を打ち直す (印の前の command は、 候補の側だけを数える)")
    else:
        wrote = by_cand or g.reviewer_wrote_target({k: uses[k] for k in keys[start:]}, targets, [rel], results)
    if by_cand and g.reviewer_wrote_target(uses, [NOWHERE / cand.name], [], results):
        return (f"この窓が候補を書いたと数えられる ({by_cand}) = 当てる段で断られる。 数えているのは候補の名 ({cand.name}) なので、"
                " 別の dir に出し直しても同じ = この窓ではこの file の承認を出せない。 依頼元に渡す (別の検収係の窓か、 本人の答え)")
    if by_cand:
        return (f"この窓が候補を書いたと数えられる ({by_cand}) = 当てる段で断られる。 提出を差し戻し (revise)、 worker が候補を"
                " 新しい dir に置いて出し直せば、 この窓でも承認できる (数えるのは名指した候補の path)")
    if wrote:
        return (f"この窓が、 引き受けの後に当てる file を書いたと数えられる ({wrote}) = 当てる段で断られる。 この窓では承認できない"
                " = 依頼元に渡す (本人の答えか、 別の検収係の窓)")
    return ""


def check(d: dict) -> dict:
    g = guard()
    home = Path(d.get("home") or Path.home())
    repo, rel = Path(d["repo"]).resolve(), str(d["file"])
    cand = Path(os.path.expanduser(d["candidate"]))
    cand = cand.parent.resolve(strict=False) / cand.name
    cfg, why = g.load_delegation(Path(d["base"]) if d.get("base") else repo.parent)
    if cfg is None:
        return {"problems": [], "skipped": why}
    problems = []
    dirp = g._candidate_dir_problem(cand.resolve(strict=False), d.get("submission") or {})
    if dirp:
        problems.append(dirp)
    problems += scope_problems(g, cfg, repo, rel, cand, str(d.get("mode") or "100644"),
                               [str(r) for r in d.get("regions") or []], str(d.get("relax_why") or ""))
    wrote = transcript_problem(g, str(d["native"]), d.get("events") or [], str(d["request"]), repo / rel,
                               cand.resolve(strict=False), rel, home)
    if wrote:
        problems.append(wrote)
    return {"problems": problems, "skipped": ""}


# ---------------------------------------------------------------- approve-edit の打ち方

def _segments(g, command: str) -> list[list[str]]:
    split = g._split_heredocs(command) if "<<" in command else (command, [])
    toks = g._shell_tokens(split[0] if split else command)
    return [] if toks is None else [g._unwrap(s["words"]) for s in g._shell_split(toks)]


def approve_edit_form(command: str, background: bool = False) -> str:
    """掲示板の approve-edit を、 守りの道具が「承認を書いた」 と数えない形で打とうとしているなら、 その理由 (数える形か
    approve-edit の呼び出しでなければ '')。 数える形かは、 守りの道具の読み手 (_posted_receipt) に「成功して posted が出た」
    結果を渡して聞く = 同じ関数。"""
    if "approve-edit" not in command:
        return ""
    g = guard()
    calls = [w for w in _segments(g, command) if "approve-edit" in w[1:]
             and PurePosixPath(w[0]).name not in g._READ_CMDS and not {"--help", "-h", "--preview"} & set(w)]
    if not calls:
        return ""
    opt = {"--file": "", "--candidate": ""}
    for i, t in enumerate(calls[0]):
        name, eq, val = t.partition("=")
        if name in opt:
            opt[name] = val if eq else (calls[0][i + 1] if i + 1 < len(calls[0]) else "")
    if not opt["--file"] or not opt["--candidate"]:
        return ""  # 掲示板の道具が欄の無いことを断る
    path = lambda s: Path(os.path.expanduser(s)).resolve(strict=False)
    eid = "20000101T000000Z-claude-000000"
    uses = {"x": {"name": "Bash", "main": True, "input": {"command": command}}}
    if not g._posted_receipt(uses, {"x": {"text": f"posted {eid}\n", "error": False}}, eid, path(opt["--file"]),
                             path(opt["--candidate"])):
        return "pipe・`;`・`&&`・`2>&1` の外の redirect・変数・関数・ほかの command が付いている"
    if background:
        return "背景で打っている (結果に `posted <event id>` の行が残らない)"
    return ""


# ---------------------------------------------------------------- 検収所の窓の command

def board_dir() -> Path:
    """掲示板の engine の dir (依頼の状態の畳み方 = board_workflow.py、 候補の名の読み方 = board_candidates.py)。 claude-config の
    隣の clone (試験の写しでは環境変数 BOARD_ENGINE_DIR で渡す)。"""
    return Path(os.environ.get("BOARD_ENGINE_DIR") or HERE.parent.parent / "ai-collaboration" / "board")


def _board(module: str):
    name = module + "_for_precheck"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, board_dir() / (module + ".py"))
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


def _native8(actor: dict) -> str:
    """投稿した窓の native id の頭 8 字 (id の欄が native ならそれ、 役の id なら窓の名の頭)。 印は両方の形で書かれる (実測)。"""
    sid = str(actor.get("session_id") or "")
    return sid[:8] if NATIVE_RE.fullmatch(sid) else str(actor.get("task") or "")[:8]


def approvable(base: Path, repo: Path, rel: str, cand: Path) -> bool:
    """その候補が、 守りの道具に止められ、 検収係の承認で当てられる範囲にあるか。 承認に回らない file (保護されない file・本人に
    残した file) では command を止めない (実測: 文書の束の提出で、 見張りの輪の command まで止めた)。 判定できなければ True。"""
    try:
        g = guard()
        cfg, _ = g.load_delegation(base)
        if cfg is None:
            return False
        target = repo / rel
        old, new = (g.read_text(target) if target.exists() else ""), g.read_text(cand)
        if old is None or new is None:
            return True
        mode = g.worktree_mode(target if target.exists() else cand)
        changes = _changes(g, repo, rel, old, new, mode)
        return bool(changes) and not g.reviewer_scope_problem(cfg, repo, rel, changes, old, new, mode, mode, target.exists())
    except Exception:  # noqa: BLE001
        return True


def _thread_submission(dirp: Path, base: Path) -> dict | None:
    """thread の dir → 検収を待つ提出の {request, reviewer, pickups: [窓の頭 8 字], files: [[候補, 当てる file, rel]]} か None。"""
    events = _board("board_candidates").thread_events(dirp)
    if not any(e.get("kind") == "submit" for e in events):
        return None
    wf = _board("board_workflow")
    import datetime as dt
    st = wf.reduce_workflow(events, dt.datetime.now(dt.timezone.utc))
    if st.get("status") != "submitted" or not st.get("submission"):
        return None
    rid = st["request"]["event_id"]
    files = []
    for repo, rel, p in _board("board_candidates").candidates(st["submission"].get("deliverables"), [base]):
        if approvable(base, repo, rel, p):
            files.append([str(p.parent.resolve(strict=False) / p.name), str(repo / rel), rel])
    pickups = sorted({_native8(e.get("actor") or {}) for e in events
                      if e.get("kind") == "note" and e.get("request_id") == rid
                      and str(e.get("summary") or "").startswith(PICKUP_HEAD)})
    return {"request": rid, "reviewer": (st.get("reviewer") or {}).get("session_id") or "", "pickups": pickups,
            "files": files} if files else None


def waiting(root: Path, cache: Path | None = None, now: float | None = None) -> list[dict]:
    """検収を待っている提出の全部 (掲示板の作業ツリーの event)。 動いた thread だけを読み直す (dir の mtime を控える)。"""
    now = now or time.time()
    base = root.resolve().parent
    old: dict = {}
    if cache is not None:
        try:
            old = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
    new, out = {}, []
    for proj in os.scandir(root / "events"):
        if not proj.is_dir():
            continue
        for th in os.scandir(proj.path):
            if not th.is_dir():
                continue
            m = th.stat().st_mtime
            if now - m > SCOPE_DAYS * 86400:
                continue
            hit = old.get(th.path)
            got = hit[1] if isinstance(hit, list) and hit[0] == m else _thread_submission(Path(th.path), base)
            new[th.path] = [m, got]
            if got:
                out.append(got)
    if cache is not None and new != old:
        try:
            tmp = cache.with_name(cache.name + f".{os.getpid()}")
            tmp.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, cache)
        except OSError:
            pass
    return out


def desk_roots(native: str) -> dict:
    """この窓が検収役で書いた掲示板 {root: [役 id]}。 印の無い窓・読めない印は空 (止めない)。"""
    if not NATIVE_RE.fullmatch(native or ""):
        return {}
    try:
        roots = json.loads((state_dir() / f"{native}.json").read_text(encoding="utf-8")).get("roots")
    except (OSError, ValueError, AttributeError):
        return {}
    return roots if isinstance(roots, dict) else {}


def desk_scope(native: str) -> list[dict]:
    """この窓が検収役の、 検収を待っている提出。"""
    out = []
    for root, roles in desk_roots(native).items():
        if (Path(root) / "events").is_dir():
            key = re.sub(r"[^A-Za-z0-9]+", "-", str(root)).strip("-")[-60:]
            out += [dict(x, picked=native[:8] in x["pickups"]) for x in waiting(Path(root), state_dir() / f"scope-{key}.json")
                    if x["reviewer"] in roles]
    return out


def delegated(base: Path, repo: Path, rel: str) -> bool:
    """その file が、 検収係の承認で当てられる置き場にあるか (変更の中身は見ない)。 判定できなければ True。"""
    try:
        g = guard()
        cfg, _ = g.load_delegation(base)
        if cfg is None:
            return False
        text = g.read_text(repo / rel) or ""
        return not g.reviewer_scope_problem(cfg, repo, rel, [], text, text, "100644", "100644", True)
    except Exception:  # noqa: BLE001
        return True


def name_write(roots: dict, command: str) -> dict | None:
    """command が、 在る file の候補の平らな名を、 名だけで「書いた」 と数えられる形で含むか (止める範囲の 1)。"""
    names = sorted(set(FLAT_NAME.findall(command)))
    for root in roots if names else ():
        base = Path(root).resolve().parent
        for n in names:
            hit = _board("board_candidates").flat_target(n, [base])
            if (hit and (hit[0] / hit[1]).is_file() and delegated(base, *hit)
                    and guard().shell_writes(command, [NOWHERE / n], [])):
                return {"request": "", "file": n, "side": "候補の名"}
    return None


def any_write(roots: dict, command: str) -> dict | None:
    """command が、 まだ出ていない候補でも「書いた」 と数えられる形か (止める範囲の 3)。 掲示板の隣の、 どこにも無い dir に置いた
    作り物の候補の名で照らす (候補の置き場は掲示板と同じ作業ルートの下 = 作業ルートを名指す絶対 path の glob も同じ答えになる)。"""
    g = guard()
    for d in sorted({Path(root).resolve().parent / ANY_DIR for root in roots}):
        for n in ANY_NAMES:
            if g.shell_writes(command, [d / n], []):
                words = [t for kind, t, _ in g._shell_tokens(command) or [] if kind == "w" and g._involves(t, [d / n], [], {d})]
                return {"request": "", "file": "", "side": ANY_SIDE, "words": list(dict.fromkeys(words))[:3]}
    return None


def desk_write(native: str, command: str) -> dict | None:
    """検収所の窓で、 その command が検収中の候補か当てる file、 か候補の名を「書いた」 と数えられるなら {request, file, side}、 でなければ
    None。 まだ出ていない候補でも数えられる command は side が ANY_SIDE で、 words に当たった語が入る。
    数え方 = 守りの道具の shell_writes (reviewer_wrote_target が Bash の呼び出しに使う関数)。"""
    if not command.strip() or OK_MARK.search(command):
        return None
    roots = desk_roots(native)
    if not roots:
        return None
    for x in desk_scope(native):
        g = guard()
        for cand, target, rel in x["files"]:
            c = Path(cand)
            if g.shell_writes(command, [c], [rel] if cand.endswith("/" + rel) else []):
                return {"request": x["request"], "file": cand, "side": "候補"}
            if x["picked"] and g.shell_writes(command, [Path(target).resolve(strict=False), c], [rel]):
                return {"request": x["request"], "file": target, "side": "当てる file"}
    return name_write(roots, command) or any_write(roots, command)


# 止めた文に書く、 通る打ち方 (selftest が 1 つずつ desk_write に通す)。 {cand} {target} {copy} は試験が置く
READ_FORMS = (
    "cat {cand}",
    "sed -n '1,40p' {cand}",
    "grep -n 'x' {target} | head -5",
    "diff {target} {cand}",
    "shasum -a 256 {cand}",
    "cp {cand} {copy}",
    "bash /tmp/review-loop.sh",
)


# どの名にも当たる語で止めた文に書く、 代わりの打ち方 (selftest が 1 つずつ desk_write に通す)
ANY_INSTEAD = (
    "for i in 1 2 3; do gh run list | grep -q in_progress || break; sleep 20; done",
    "bash /tmp/review-loop.sh",
    "grep -n '^## ' /tmp/notes.md",
    "sed -n '10,40p' /tmp/notes.md",
    "find /tmp/tree -type f | grep '/round2/'",
    "ls /tmp/tree",
)


def any_write_message(hit: dict) -> str:
    words = "・".join(f"`{w if len(w) <= 60 else w[:60] + '…'}`" for w in hit.get("words") or [])
    return ("この command には、 どの file の名にも当たる語が在る" + (f" ({words})" if words else "") + " = 打つと、 守りの道具は"
            "「この窓が候補を書いた」 と数え、 この窓はこの先どの file の承認 (approve-edit) も当てる段で断られる (戻す手は無い)。\n"
            "  当たる語になりやすい形: `case … in` の枝の `*)`・`*.py)`、 書く形の command に渡す `*.py`、 逆斜線・[ ]・* を含む sed /"
            " awk の型、 変数と一緒に書いた find の -name / -path。\n"
            "  代わりの形: " + " / ".join(f"`{c}`" for c in ANY_INSTEAD) + "\n"
            "  長い輪と、 型を使う読み取りは、 script の file に書いて `bash <その file の絶対 path>` だけを打つ。\n"
            "  この窓でもう承認を書かないなら、 command に注釈 `# [desk-write-ok: <理由>]` を付けて打つ。")


def desk_write_message(hit: dict) -> str:
    if hit["side"] == ANY_SIDE:
        return any_write_message(hit)
    head = (f"検収中の提出 ({hit['request']}) の{hit['side']}を、 この窓が「書いた」 と数えられる形の command = 打つと、 この窓の承認"
            f" (approve-edit) が当てる段で断られる: {hit['file']}\n" if hit["request"] else
            f"候補の名 {hit['file']} を、 この窓が「書いた」 と数えられる形の command = 同じ file の候補は次の提出でも同じ名なので、"
            " 打つと、 この窓はその file の承認をこの先も出せなくなる。\n")
    return (head +
            "  通る形: Read tool で開く / cat・sed -n '1,40p'・grep・diff・shasum のような読むだけの command に path をそのまま書く"
            " (pipe で繋いでよい) / 試験は `cp <候補> <掲示板・repo の外の写しの木の絶対 path>` で写し、 次の command で写しの木の中の"
            "名だけを書いて回す。\n"
            "  数えられる形: 同じ command の中で、 その path を名指しながら python・bash・sed -i・変数・xargs・heredoc に渡す形"
            " (python3 -c の文の中に path を書く形も)。 試験と読む command を分けて打つ。 長い輪 (見張りの張り直し) は script の"
            " file に書き、 `bash <その file の絶対 path>` だけを打つ (`bash -c '…'` の文に当てる file の repo の path と [ や * が"
            "並ぶと、 見張りでも数えられる = 実測)。\n"
            "  この提出の承認を書かない (本人の答えで当てる・保護されない file だけ) なら、 command に注釈 `# [desk-write-ok: <理由>]`"
            " を付けて打つ。")


# ---------------------------------------------------------------- selftest

def selftest() -> int:
    ok = True
    verbose = bool(os.environ.get("PRECHECK_SELFTEST_VERBOSE"))  # PASS の行も出す (reviewer-approval-precheck.mutants.json が読む)

    def check_(cond, msg):
        nonlocal ok
        if not cond:
            ok = False
            print("FAIL", msg)
        elif verbose:
            print("PASS", msg)

    g = guard()
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid")
    native, worker, requester = ("bbbbbbbb-1111-2222-3333-444444444444", "cccccccc-1111-2222-3333-444444444444",
                                 "aaaaaaaa-1111-2222-3333-444444444444")
    role = "role-work-chore-reviewer"
    with tempfile.TemporaryDirectory() as td:
        base = Path(td).resolve() / "base"
        home, work, prefs, board = base.parent / "home", base / "work", base / "prefs", base / "board"
        sdir = base.parent / "state"
        for d in (home / ".claude" / "projects" / "p", work / "hooks", prefs, board / "events" / "work" / "t1", sdir):
            d.mkdir(parents=True)
        old_env = os.environ.get("REVIEW_DESK_STATE_DIR")
        os.environ["REVIEW_DESK_STATE_DIR"] = str(sdir)

        def git(repo, *a):
            subprocess.run(["git", "-C", str(repo), *a], check=True, env=env, capture_output=True)
        git(work, "init", "-q")
        # 対象の repo: hooks/check.sh を宣言で守る
        (work / ".agent-rule-guard.json").write_text('{"version": 1, "protect_paths": ["hooks/*"]}\n', encoding="utf-8")
        (work / "hooks" / "check.sh").write_text("#!/bin/sh\necho one\n", encoding="utf-8")
        git(work, "add", "-A")
        git(work, "commit", "-qm", "a", "--no-verify")
        git(prefs, "init", "-q")
        (prefs / ".claude-personal-layer").write_text("", encoding="utf-8")
        (prefs / "CLAUDE.md").write_text("# x\n", encoding="utf-8")
        (prefs / g.DELEGATION_REL).write_text(json.dumps({
            "version": 1, "enabled": True, "rule": "x", "owner_ruling": "x", "board_root": "board",
            "reviewer_roles": [role], "repos": ["work"], "owner_paths": ["work:hooks/owner-*"]}), encoding="utf-8")
        git(prefs, "add", "-A")
        git(prefs, "commit", "-qm", "a", "--no-verify")
        cdir = base.parent / "cands" / "r1"
        cdir.mkdir(parents=True)
        cand = cdir / "work__hooks__check.sh"
        cand.write_text("#!/bin/sh\necho one\necho two\n", encoding="utf-8")
        target = work / "hooks" / "check.sh"
        rid, cid, sid, pid = ("20000101T000000Z-claude-r00001", "20000101T000100Z-claude-c00001",
                              "20000101T000200Z-claude-s00001", "20000101T000300Z-claude-p00001")
        mk = lambda eid, kind, at, actor, **kw: dict({
            "schema_version": 2, "event_id": eid, "thread_id": "t1", "project": {"key": "work", "repo": None},
            "actor": actor, "kind": kind, "source_policy": "ordinary", "created_at": at, "lease_until": None,
            "summary": kw.pop("summary", "x"), "references": [], "supersedes": [], "request_id": rid}, **kw)
        desk = {"agent": "claude", "task": f"{native[:8]} (opus)", "session_id": role}
        events = [
            mk(rid, "request", "2000-01-01T00:00:00Z", {"agent": "claude", "task": "x", "session_id": requester},
               assignee={"agent": "claude", "session_id": "role-work-w"}, acceptance="x",
               initial_reviewer={"agent": "claude", "session_id": role}),
            mk(cid, "claim", "2000-01-01T00:01:00Z", {"agent": "claude", "task": f"{worker[:8]} (opus)", "session_id": "role-work-w"},
               lease_until="2099-01-01T00:00:00Z"),
            mk(sid, "submit", "2000-01-01T00:02:00Z", {"agent": "claude", "task": f"{worker[:8]} (opus)", "session_id": "role-work-w"},
               reply_to=cid, deliverables=[str(cand)])]
        pickup = mk(pid, "note", "2000-01-01T00:03:00Z", desk, summary=PICKUP_HEAD + " 検収する")

        def put(evs):
            for f in (board / "events" / "work" / "t1").glob("*.json"):
                f.unlink()
            for e in evs:
                (board / "events" / "work" / "t1" / f"x--{e['event_id']}.json").write_text(json.dumps(e), encoding="utf-8")
            os.utime(board / "events" / "work" / "t1", (time.time() + len(evs), time.time() + len(evs)))
        tr = home / ".claude" / "projects" / "p" / f"{native}.jsonl"

        def transcript(*cmds, picked_at=None):
            rows = []
            for i, c in enumerate(cmds):
                rows.append({"type": "assistant", "message": {"id": f"m{i}", "content": [
                    {"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": c}}]}})
                rows.append({"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": f"t{i}", "content": f"posted {pid}" if i == picked_at else "ok"}]}})
            tr.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        def run(**kw):
            d = dict(repo=str(work), file="hooks/check.sh", candidate=str(cand), native=native, request=rid,
                     events=events + [pickup], submission=events[2], regions=["authority:file"], relax_why="", mode="100644",
                     home=str(home), base=str(base))
            d.update(kw)
            return check(d)
        pick = "python3 /b/board.py pickup --request x"
        # 実測の形 1 = 読むだけのつもりの python -c と、 対象を読む sed を 1 行に繋いだ command
        read_and_code = (f"python3 -I -c \"\nimport json,glob\nprint(1)\n\"; sed -n '/a/,/^#/p' {target} | head -3; ls -la ~/.codex 2>/dev/null")
        # 実測の形 2 = 写しの木を変数で作り、 対象の repo の dir を git で読んで渡す
        var_copy = f"W=/tmp/x/ws; mkdir -p $W/c && cp -R {work}/hooks $W/c && sed -i '' 's/a/b/' $W/c/hooks/check.sh"
        # 実測の形 3 = 対象の名を grep の語に持ち、 別の command に変数を渡す
        pgrep = "pgrep -P 1 -l; for c in $(pgrep -P 1); do pgrep -P $c -l; done; ps -Ao pid,command | grep 'check.sh' | cut -c1-9"
        transcript(pick, f"cat {cand}", picked_at=0)
        r = run()
        check_(r == {"problems": [], "skipped": ""}, f"読むだけの窓の承認は通る {r}")
        for name, cmd in (("python -c と対象を読む command を 1 行に", read_and_code), ("変数の写しの木", var_copy),
                          ("対象の名の grep と変数", pgrep)):
            transcript(pick, cmd, picked_at=0)
            r = run()
            check_(len(r["problems"]) == 1 and "引き受けの後に当てる file を書いた" in r["problems"][0], f"引き受けの後 = 断る: {name} {r}")
            transcript(cmd, pick, picked_at=1)
            r = run()
            check_(r["problems"] == [], f"引き受けの前の対象の側は数えない: {name} {r}")
            transcript(cmd)
            r = run(events=events)
            check_(len(r["problems"]) == 1 and "pickup" in r["problems"][0], f"印が無ければ、 先に pickup を打つと書く: {name} {r}")
            transcript(cmd.replace(str(target), str(cand)).replace(f"{work}/hooks", str(cdir)).replace("'check.sh'", f"'{cand.name}'"),
                       pick, picked_at=1)
            r = run()
            way = "別の dir に出し直しても同じ" if cmd is pgrep else "新しい dir"  # pgrep の形は候補の名だけで数えられる
            check_(len(r["problems"]) == 1 and "候補を書いた" in r["problems"][0] and way in r["problems"][0],
                   f"候補の側は引き受けの前も数える: {name} {r}")
        # 実測の形 4 = 前の検収で、 別の dir の同じ名の候補の値を関数で比べた command が、 後の提出の承認を無効にした
        by_func = (f"C=/tmp/old-review/cand\nchk(){{ a=$(git -C {work.parent}/$1 show \"$2:$3\" | shasum -a 256); b=$(shasum -a 256 < \"$C/$4\");"
                   f" [ \"$a\" = \"$b\" ] && echo same; }}\nchk work abc1234 hooks/check.sh {cand.name}")
        transcript(by_func, pick, picked_at=1)
        r = run()
        check_(len(r["problems"]) == 1 and "別の dir に出し直しても同じ" in r["problems"][0], f"前の検収の同じ名の候補でも断る {r}")
        # 同じ記録を守りの道具そのものに渡した答えと合う (数え方の写しを持たない確かめ)
        transcript(pick, read_and_code, picked_at=0)
        uses, results = g._tool_rows(tr)
        start = g._pickup_boundary(uses, results, events + [pickup], rid)
        same = g.reviewer_wrote_target({k: uses[k] for k in list(uses)[start:]}, [target, cand], ["hooks/check.sh"], results)
        check_(bool(same) and same in run()["problems"][0], "守りの道具の答えをそのまま使う")
        transcript(pick, picked_at=0)
        (cdir / "README.md").write_text("x\n", encoding="utf-8")
        r = run()
        check_(len(r["problems"]) == 1 and "候補の dir" in r["problems"][0], f"候補の置き場に提出の外の file = 断る {r}")
        (cdir / "README.md").unlink()
        r = run(regions=["authority:wiring"])
        check_(len(r["problems"]) == 1 and "authority:file" in r["problems"][0], f"領域の誤り = 断る {r}")
        (work / "hooks" / "owner-x.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        git(work, "add", "-A")
        git(work, "commit", "-qm", "b", "--no-verify")
        oc = cdir.parent / "r2"
        oc.mkdir()
        (oc / "work__hooks__owner-x.sh").write_text("#!/bin/sh\necho 1\n", encoding="utf-8")
        r = run(file="hooks/owner-x.sh", candidate=str(oc / "work__hooks__owner-x.sh"), submission={"deliverables": []})
        check_(any("本人に残した" in p for p in r["problems"]), f"委任の外の file = 断る {r}")
        tr.unlink()
        r = run()
        check_(len(r["problems"]) == 1 and "会話記録がこの機械に無い" in r["problems"][0], f"会話記録が無い = 断る {r}")
        (prefs / g.DELEGATION_REL).unlink()
        git(prefs, "commit", "-qam", "c", "--no-verify")
        r = run()
        check_(r["problems"] == [] and r["skipped"], f"委任の設定が無い = 照らさずに理由を出す {r}")

        git(prefs, "revert", "--no-edit", "HEAD")

        # approve-edit の打ち方
        good = (f"python3 /b/board.py approve-edit --root /b --agent claude --session {role} \\\n  --file {target} --candidate {cand}"
                " --region authority:file --stopped 'a; b' --checked 'x | y' --nothing-lost z")
        check_(approve_edit_form(good) == "" and approve_edit_form(good + " 2>&1") == "", "数えられる形は通す")
        for tail in (" | tail -3", "; echo done", " > /tmp/log", " && true"):
            check_("付いている" in approve_edit_form(good + tail), f"数えられない形 = 止める {tail}")
        check_("付いている" in approve_edit_form("cd /b && " + good), "前に繋いだ形 = 止める")
        check_("付いている" in approve_edit_form("bd() { python3 /b/board.py \"$@\"; }; bd " + good.split("board.py ", 1)[1]),
               "関数で包んだ形 = 止める")
        check_("背景" in approve_edit_form(good, background=True), "背景 = 止める")
        for other in ("grep -n approve-edit board.py | head", "python3 /b/board.py approve-edit --help | head -5",
                      "python3 /b/board.py edit-approvals --root /b | tail -3", "echo 'approve-edit | tail'"):
            check_(approve_edit_form(other) == "", f"呼び出しでない command は止めない {other}")

        # 検収所の窓の command
        if not (board_dir() / "board_candidates.py").is_file():
            print("skip: ai-collaboration が隣に無い = 検収所の窓の command の試験を回していない")
            print("selftest:", "OK" if ok else "FAIL")
            return 0 if ok else 1
        put(events)
        check_(desk_write(native, f"python3 {cand}") is None, "印の無い窓は止めない")
        (sdir / f"{native}.json").write_text(json.dumps({"roots": {str(board): [role]}}), encoding="utf-8")
        hit = desk_write(native, f"python3 -c \"open('{cand}')\"")
        check_(hit and hit["side"] == "候補" and hit["request"] == rid, f"引き受けの前でも候補を書く形は止める {hit}")
        check_(desk_write(native, read_and_code) is None, "引き受けの前の対象の側は止めない")
        put(events + [pickup])
        for cmd in (read_and_code, var_copy, pgrep):
            hit = desk_write(native, cmd)
            check_(hit and hit["side"] == "当てる file", f"引き受けの後は対象の側も止める {cmd[:40]} {hit}")
        put(events + [dict(pickup, actor={"agent": "claude", "task": "workflow", "session_id": native})])
        check_(desk_write(native, read_and_code) is not None, "窓の id で書いた引き受けの印も読む")
        for form in READ_FORMS:
            cmd = form.format(cand=cand, target=target, copy="/tmp/review-copy/check.sh")
            check_(desk_write(native, cmd) is None, f"止めた文に書いた形は通る {cmd}")
            check_(form.split(" ")[0] in desk_write_message(hit), f"止めた文がその形を書いている {form}")
        loop = f"bash -c 'W={work}/scripts/watch.sh; while true; do bash $W x; [ $? -eq 3 ] || exit; done'"
        check_(desk_write(native, loop) is not None, "repo の中の script を変数に入れた見張りの輪も、 守りの道具は数える (実測)")
        check_(desk_write(native, read_and_code + " # [desk-write-ok: 本人の答えで当てる]") is None, "理由つきの印は通す")
        check_(desk_write(native, read_and_code + " # [desk-write-ok: ]") is not None, "理由の無い印は通さない")
        check_(desk_write(native, "ls /tmp") is None, "関係ない command は止めない")
        check_(desk_write(worker, read_and_code) is None, "別の窓は止めない")
        put(events + [pickup, mk("20000101T000400Z-claude-a00001", "accept", "2000-01-01T00:04:00Z", desk, reply_to=sid)])
        check_(desk_write(native, read_and_code) is None, "受け取りの後は止めない")
        hit = desk_write(native, by_func)
        check_(hit and hit["side"] == "候補の名" and "この先も" in desk_write_message(hit), f"検収中でなくても、 候補の名を書く形は止める {hit}")
        check_(desk_write(worker, by_func) is None, "印の無い窓は、 候補の名でも止めない")
        for why, other in (("読むだけ", f"shasum -a 256 /tmp/old-review/cand/{cand.name}"),
                           ("読む command の pipe", f"grep -c x /tmp/old-review/cand/{cand.name} | head -1"),
                           ("在る file の候補でない", by_func.replace(cand.name, "work__hooks__none.sh")),
                           ("本人に残した file", by_func.replace(cand.name, "work__hooks__owner-x.sh")),
                           ("repo でない名", by_func.replace(cand.name, "nowhere__hooks__check.sh")),
                           ("理由つき", by_func + " # [desk-write-ok: 承認を書かない]")):
            check_(desk_write(native, other) is None, f"候補の名を含んでも止めない: {why}")
        # まだ出ていない候補でも数えられる語 (実測の形 5 = CI を待つ輪の `*)`)
        wait = 'for i in 1 2 3; do a=$(gh run list); case "$a" in *in_progress*) sleep 20;; *) break;; esac; done'
        counted = any(g.shell_writes(wait, [NOWHERE / n], []) for n in ANY_NAMES)
        hit = desk_write(native, wait)
        check_(bool(hit) == counted, f"待つ輪の枝の `*)` は、 守りの道具が数えるときだけ止める {counted} {hit}")
        broad = "python3 /tmp/x.py *.py"
        hit = desk_write(native, broad)
        check_(hit and hit["side"] == ANY_SIDE and hit["words"] == ["*.py"], f"どの名にも当たる語は、 検収中の提出が無くても止める {hit}")
        said = desk_write_message(hit) if hit else ""
        check_("`*.py`" in said and "この先どの file の承認" in said, "どの名にも当たる語で止めた文が、 原因の語とその先に起きることを書く")
        for one in ANY_NAMES:
            check_(desk_write(native, f"python3 /tmp/x.py *{Path(one).suffix}") is not None, f"どの名にも当たる語を末尾の形ごとに照らす {one}")
        check_(desk_write(native, f"python3 /tmp/x.py {base}/*/x.md") is not None, "作業ルートの下を名指す絶対 path の glob も止める")
        for form in ANY_INSTEAD:
            check_(desk_write(native, form) is None and form in said, f"代わりの形は通り、 止めた文に出ている {form}")
        check_(desk_write(worker, broad) is None, "印の無い窓は、 どの名にも当たる語でも止めない")
        check_(desk_write(native, broad + " # [desk-write-ok: 承認を書かない]") is None, "どの名にも当たる語でも、 理由つきの印は通す")
        free = cdir / "work__notes.md"
        (work / "notes.md").write_text("a\n", encoding="utf-8")
        free.write_text("b\n", encoding="utf-8")
        ownerc = cdir / "work__hooks__owner-x.sh"
        ownerc.write_text("#!/bin/sh\necho 2\n", encoding="utf-8")
        put([*events[:2], dict(events[2], deliverables=[str(free), str(ownerc)]), pickup])
        check_(desk_write(native, f"python3 {free} {ownerc} {work}/hooks/owner-x.sh") is None,
               "保護されない file と本人に残した file の候補では止めない")
        put([*events[:2], dict(events[2], deliverables=[str(free), str(cand)]), pickup])
        check_(desk_write(native, f"python3 {cand}") is not None, "混ざった提出では、 承認に回る file だけで止める")
        put([dict(events[0], initial_reviewer={"agent": "claude", "session_id": "role-work-other"}), *events[1:], pickup])
        check_(desk_write(native, read_and_code) is None, "検収役が別の役の提出では止めない")
        ho = mk("20000101T000000Z-claude-a00000", "handover", "2000-01-01T00:00:00Z", events[0]["actor"], reply_to=rid,
                handover_role="reviewer", target={"agent": "claude", "session_id": role})
        first = {k: v for k, v in events[0].items() if k != "initial_reviewer"}
        put([ho, first, *events[1:], pickup])
        check_(desk_write(native, read_and_code) is not None, "同じ秒の引き継ぎ (id が依頼より前) でも検収役を読み違えない")
        (board / "events" / "work" / "t1" / "broken.json").write_text("{", encoding="utf-8")
        check_(len(desk_scope(native)) == 1, "壊れた event があっても、 読める event で答える")
        check_(desk_scope("../x") == [] and desk_scope("") == [], "id の形でない窓は読まない")
        if old_env is None:
            os.environ.pop("REVIEW_DESK_STATE_DIR", None)
        else:
            os.environ["REVIEW_DESK_STATE_DIR"] = old_env
    print("selftest:", "OK" if ok else "FAIL")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["--selftest"]:
        return selftest()
    if argv[:1] == ["check"]:
        try:
            out = check(json.load(sys.stdin))
        except Exception as exc:  # noqa: BLE001 (照らせない = 止めずに理由を返す。 当てる段の照らしは残る)
            out = {"problems": [], "skipped": f"照らしの途中で失敗 ({exc.__class__.__name__}: {str(exc)[:160]})"}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if argv[:2] == ["scope", "--native"] and len(argv) == 3:
        print(json.dumps(desk_scope(argv[2]), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 0 if argv[:1] in (["-h"], ["--help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
