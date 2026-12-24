#!/usr/bin/env python3
"""stale-worktree-changes.py — 持ち主の決まっていない未 commit の変更を、 path ごとに「この内容をいつから見ているか」 で測る台帳と網。

Why (実測): 並列の AI session が同じ作業ツリーを使う repo で、 commit できない窓 (配送が依頼元の worker) が候補を作業ツリーに
当てて閉じた。 その後の窓はどれも「自分の範囲の外」「中身は別の commit に保存済み」 と書いて閉じ、 差分が持ち主の無いまま座り続けた。
既存の網はどれも拾わなかった: repo 全体の `git status` の集合が 24 時間変わらないときだけ鳴る網は、 ほかの path が絶えず
動く作業ツリーでは鳴らない / session ごとの網はその session が書いた repo だけ / 終了の門は「例外の文」 で抜ける /
最新化を止める差分だけを出す網は、 upstream と重ならない差分を出さない。 規則 = conventions/multi-session-coordination.md#apply-with-commit。

何を測るか:
  - root の下の git repo (深さ 2 まで) で `git --no-optional-locks status --porcelain=v1 -z --untracked-files=normal`
    (index を書かない) を読み、 変更のある path ごとに内容の hash (file = sha256、 symlink = 指す先、 未追跡の dir = 中の
    file の hash の並び、 消えた file = "deleted") を取る。
  - 台帳 (machine-local の JSON) は (repo, path) ごとに {hash, first_seen} を持つ。 新しい hash を初めて見たときの
    first_seen = min(今, file の mtime) (dir は中の最新の mtime)。 同じ hash のままなら first_seen を動かさない = stash と
    pop・checkout で mtime だけが新しくなっても古さは消えない。 内容が変われば古さは測り直し。 変更が消えた path は台帳から外す。
  - 古さの閾値 (config): tracked = 48 時間、 未追跡 = 7 日。 本人の手の path (config の owner_hand の glob) は別の段で
    tracked = 14 日、 未追跡 = 30 日。 値は最初の 1 週の出方を見て直す前提の既定。

消える条件 (= 決めること): commit される・戻される・処置が記録される。 処置は今の hash に結ぶ (内容が変われば効かない):
  - keep --until DATE --reason TEXT: 期日つきで残す (期日を過ぎればまた出る)。 期日の上限 = keep_max_days (本人の手は
    owner_keep_max_days)。 「中身は別の commit に保存済み」 は残す理由でなく戻してよい印 = revert-ok で記録する。
  - handoff --request ID --until DATE: 持ち主を掲示板の依頼として名指す。 依頼の event が board root に在ることを確かめる
    (--no-verify で外す)。 期日を過ぎればまた出る。
  - revert-ok --preserved-in REF: 中身は REF (commit・patch の path) にある = 戻してよい。 一覧からは消えず「戻してよい」 で出る
    (戻すのは持ち主か本人の答えの後。 この道具は作業ツリーを書かない)。

書き手 (分かる範囲): Codex の session-touch の記録 (repo ごとの own_paths、 file 名 = session id の sha256) を、 Codex の
会話記録の file 名の thread id と突き合わせて引く。 Claude の記録は repo 単位なので path の書き手は出さない。

使い方:
  stale-worktree-changes.py scan [--root DIR]... [--config FILE] [--min-interval SEC] [--now EPOCH]
  stale-worktree-changes.py list [--config FILE] [--json] [--now EPOCH] [--scan] [--section agent|owner|all]
  stale-worktree-changes.py keep --repo DIR --path REL --until YYYY-MM-DD --reason TEXT
  stale-worktree-changes.py handoff --repo DIR --path REL --request ID [--until YYYY-MM-DD] [--no-verify]
  stale-worktree-changes.py revert-ok --repo DIR --path REL --preserved-in REF
  stale-worktree-changes.py dispositions --repo DIR [REL...]   (JSON。 閉じるときの門が読む)
  stale-worktree-changes.py --selftest

台帳の場所 = config の ledger か env STALE_WORKTREE_LEDGER (既定 ~/.claude/state/stale-worktree/ledger.json)。
config = --config か env STALE_WORKTREE_CONFIG (JSON。 無ければ下の DEFAULTS)。 この道具は作業ツリーと index を書かない。
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fnmatch
import glob
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULTS = {
    "roots": ["~/Claude"],
    "ledger": "~/.claude/state/stale-worktree/ledger.json",
    "tracked_hours": 48,
    "untracked_days": 7,
    "owner_hand": [],
    "owner_tracked_days": 14,
    "owner_untracked_days": 30,
    "keep_max_days": 30,
    "owner_keep_max_days": 90,
    "handoff_default_days": 7,
    "exclude": [],
    "board_roots": [],
    "codex_state_dir": "~/.codex/state/claude-config-session-touch",
    "codex_sessions": ["~/.codex/sessions", "~/.codex/archived_sessions"],
    "max_rows": 8,
}
DIR_FILE_LIMIT = 2000  # 未追跡の dir の中をこれより多く読まない (古さは読んだ分の最新の mtime の下限)
SCRIPT = "python3 ~/Claude/claude-config/scripts/stale-worktree-changes.py"


# ---------------------------------------------------------------- config and ledger

def load_config(path: str | None = None) -> dict:
    cfg = dict(DEFAULTS)
    p = path or os.environ.get("STALE_WORKTREE_CONFIG") or ""
    if p:
        try:
            cfg.update(json.loads(Path(os.path.expanduser(p)).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    if os.environ.get("STALE_WORKTREE_LEDGER"):
        cfg["ledger"] = os.environ["STALE_WORKTREE_LEDGER"]
    return cfg


def _ledger_path(cfg: dict) -> Path:
    return Path(os.path.expanduser(cfg["ledger"]))


def load_ledger(cfg: dict) -> dict:
    try:
        d = json.loads(_ledger_path(cfg).read_text(encoding="utf-8"))
        if isinstance(d, dict):
            d.setdefault("entries", {})
            d.setdefault("dispositions", {})
            return d
    except (OSError, ValueError):
        pass
    return {"version": 1, "last_scan": 0, "entries": {}, "dispositions": {}}


def save_ledger(cfg: dict, led: dict) -> None:
    p = _ledger_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".ledger.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(led, fh, ensure_ascii=False, sort_keys=True, indent=1)
    os.replace(tmp, p)


def _key(repo: str, rel: str) -> str:
    return f"{os.path.realpath(repo)}\t{rel}"


# ---------------------------------------------------------------- reading the trees

def resolve_repo(cfg: dict, name: str) -> str:
    """--repo as given (a path), or a bare repository name looked up under the roots; SystemExit names the places looked at."""
    p = os.path.expanduser(name)
    tried = [os.path.abspath(p)]
    if os.sep not in name.rstrip(os.sep) and not os.path.isdir(os.path.join(p, ".git")):
        for r in cfg.get("roots") or []:
            root = os.path.expanduser(r)
            tried.append(os.path.join(root, name))
            if os.path.exists(os.path.join(root, name, ".git")):
                return os.path.realpath(os.path.join(root, name))
    if not os.path.isdir(p):
        raise SystemExit(f"repo {name} が見つからない (探した所 = {', '.join(tried)})")
    return os.path.realpath(p)


def find_repos(roots: list[str], exclude: list[str] | None = None) -> list[str]:
    out = []
    for r in roots:
        root = os.path.expanduser(r)
        if os.path.exists(os.path.join(root, ".git")):
            out.append(root)
            continue
        try:
            names = sorted(os.listdir(root))
        except OSError:
            continue
        for name in names:
            p = os.path.join(root, name)
            if not os.path.isdir(p) or os.path.islink(p):
                continue
            if os.path.exists(os.path.join(p, ".git")):
                out.append(p)
                continue
            try:
                subs = sorted(os.listdir(p))
            except OSError:
                continue
            for sub in subs:
                q = os.path.join(p, sub)
                if os.path.isdir(q) and not os.path.islink(q) and os.path.exists(os.path.join(q, ".git")):
                    out.append(q)
    ex = [os.path.expanduser(e) for e in (exclude or [])]
    return [r for r in out if not any(fnmatch.fnmatchcase(r, e) for e in ex)]


def dirty_paths(repo: str) -> list[tuple[str, str]] | None:
    """[(XY, path)] or None when status cannot be read. Renames give the new path."""
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-C", repo, "status", "--porcelain=v1", "-z",
                            "--untracked-files=normal"], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    out, parts, i = [], r.stdout.decode("utf-8", "surrogateescape").split("\0"), 0
    while i < len(parts):
        rec = parts[i]
        i += 1
        if len(rec) < 4:
            continue
        xy, path = rec[:2], rec[3:]
        if xy[0] in "RC":
            i += 1  # the source path of a rename / copy
        out.append((xy, path))
    return out


def _file_hash(p: str) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_state(repo: str, rel: str) -> tuple[str, float | None]:
    """(hash, newest mtime) of the worktree content at rel. A deleted path = ("deleted", None)."""
    full = os.path.join(repo, rel.rstrip("/"))
    try:
        st = os.lstat(full)
    except OSError:
        return "deleted", None
    if os.path.islink(full):
        return "link:" + hashlib.sha256(os.readlink(full).encode("utf-8", "surrogateescape")).hexdigest(), st.st_mtime
    if not os.path.isdir(full):
        try:
            return _file_hash(full), st.st_mtime
        except OSError:
            return "unreadable", st.st_mtime
    if os.path.exists(os.path.join(full, ".git")):  # a submodule: its checked-out commit, aged by that commit's time
        try:
            r = subprocess.run(["git", "--no-optional-locks", "-C", full, "log", "-1", "--format=%H %ct"],
                               capture_output=True, text=True, timeout=20)
            sha, _, ct = r.stdout.strip().partition(" ")
            if r.returncode == 0 and sha:
                return "submodule:" + sha, float(ct) if ct.isdigit() else None
        except (OSError, subprocess.SubprocessError):
            pass
        return "submodule:unreadable", None
    h, newest, n = hashlib.sha256(), None, 0
    for dp, dns, fns in os.walk(full):
        dns.sort()
        for f in sorted(fns):
            n += 1
            if n > DIR_FILE_LIMIT:
                break
            fp = os.path.join(dp, f)
            try:
                m = os.lstat(fp).st_mtime
                fh = "link" if os.path.islink(fp) else _file_hash(fp)
            except OSError:
                continue
            h.update(f"{os.path.relpath(fp, full)}\0{fh}\n".encode("utf-8", "surrogateescape"))
            newest = m if newest is None or m > newest else newest
    return "dir:" + h.hexdigest(), newest


def _stat_sig(repo: str, rel: str) -> list | None:
    """[mtime_ns, size] of a regular file (None for a dir, link or a deleted path = always re-read)."""
    full = os.path.join(repo, rel.rstrip("/"))
    try:
        st = os.lstat(full)
    except OSError:
        return None
    if os.path.islink(full) or os.path.isdir(full):
        return None
    return [st.st_mtime_ns, st.st_size]


def _observe(led: dict, repo: str, rel: str, xy: str, now: float) -> None:
    """Put the path's current content in the ledger: same content keeps its first_seen (a stash and pop or a checkout
    that only refreshes the mtime does not reset the age), new content starts at min(now, mtime)."""
    k, entries = _key(repo, rel), led["entries"]
    old, sig = entries.get(k), _stat_sig(repo, rel)
    if old and sig and old.get("sig") == sig:  # same file, same mtime and size = same content (no re-hash)
        old["last_seen"], old["status"] = now, xy
        return
    h, mtime = content_state(repo, rel)
    if old and old.get("hash") == h:
        old["last_seen"], old["status"], old["sig"] = now, xy, sig
        return
    entries[k] = {"hash": h, "status": xy, "kind": "untracked" if xy == "??" else "tracked",
                  "first_seen": now if mtime is None else min(now, mtime), "last_seen": now, "sig": sig}


def path_status(repo: str, rel: str) -> str | None:
    """The porcelain XY of one path ('' = no change, None = status unreadable)."""
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-C", repo, "status", "--porcelain=v1", "-z",
                            "--untracked-files=normal", "--", rel], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    rec = r.stdout.decode("utf-8", "surrogateescape").split("\0")[0]
    return rec[:2] if len(rec) >= 4 else ""


# ---------------------------------------------------------------- scan

def scan(cfg: dict, now: float | None = None, min_interval: float = 0) -> dict:
    now = time.time() if now is None else now
    led = load_ledger(cfg)
    if min_interval and now - float(led.get("last_scan") or 0) < min_interval:
        return led
    roots = cfg.get("roots") or []
    repos = find_repos(roots, cfg.get("exclude"))
    seen, unreadable = set(), set()
    entries = led["entries"]
    for repo in repos:
        rows = dirty_paths(repo)
        if rows is None:
            unreadable.add(os.path.realpath(repo))
            continue
        for xy, rel in rows:
            seen.add(_key(repo, rel))
            _observe(led, repo, rel, xy, now)
    scanned = {os.path.realpath(r) for r in repos}
    rroots = [os.path.realpath(os.path.expanduser(r)) for r in roots]
    for k in list(entries):
        repo = k.split("\t", 1)[0]
        inside = any(repo == r or repo.startswith(r + os.sep) for r in rroots)
        if (k not in seen and repo in scanned and repo not in unreadable) or not inside or not os.path.isdir(repo):
            del entries[k]  # resolved, or a repo outside the roots / gone (a test repo, a moved checkout)
            led["dispositions"].pop(k, None)
    for k in list(led["dispositions"]):
        if k not in entries:
            del led["dispositions"][k]
    led["last_scan"] = now
    save_ledger(cfg, led)
    return led


# ---------------------------------------------------------------- judgment

def _rel_to_root(cfg: dict, repo: str, rel: str) -> str:
    full = os.path.join(repo, rel)
    for r in cfg.get("roots") or []:
        root = os.path.realpath(os.path.expanduser(r))
        if full.startswith(root + os.sep):
            return full[len(root) + 1:]
    return full


def is_owner_hand(cfg: dict, repo: str, rel: str) -> bool:
    name = _rel_to_root(cfg, repo, rel)
    return any(fnmatch.fnmatchcase(name, g) for g in cfg.get("owner_hand") or [])


def _today(now: float) -> _dt.date:
    return _dt.datetime.fromtimestamp(now).date()


def live_disposition(led: dict, key: str, now: float | None = None) -> dict | None:
    """The disposition that still applies to the content in the ledger now (same hash, not past its date)."""
    now = time.time() if now is None else now
    d, e = led.get("dispositions", {}).get(key), led.get("entries", {}).get(key)
    if not d or not e or d.get("hash") != e.get("hash"):
        return None
    if d.get("type") in ("keep", "handoff"):
        try:
            if _dt.date.fromisoformat(d.get("until", "")) < _today(now):
                return None
        except ValueError:
            return None
    return d


def stale(cfg: dict, led: dict, now: float | None = None, section: str = "all") -> list[dict]:
    """Rows past their threshold that no live keep / handoff covers (revert-ok rows stay listed, marked)."""
    now = time.time() if now is None else now
    rows = []
    for k, e in led.get("entries", {}).items():
        repo, rel = k.split("\t", 1)
        owner = is_owner_hand(cfg, repo, rel)
        if section == "agent" and owner or section == "owner" and not owner:
            continue
        if owner:
            limit = (cfg["owner_untracked_days"] if e["kind"] == "untracked" else cfg["owner_tracked_days"]) * 86400
        else:
            limit = cfg["untracked_days"] * 86400 if e["kind"] == "untracked" else cfg["tracked_hours"] * 3600
        age = now - float(e["first_seen"])
        if age < limit:
            continue
        d = live_disposition(led, k, now)
        if d and d.get("type") in ("keep", "handoff"):
            continue
        rows.append({"repo": repo, "path": rel, "status": e.get("status", ""), "kind": e["kind"], "age_days": age / 86400,
                     "owner_hand": owner, "revert_ok": (d or {}).get("ref", "") if d else ""})
    rows.sort(key=lambda r: -r["age_days"])
    return rows


# ---------------------------------------------------------------- writers (Codex own_paths)

def codex_writers(cfg: dict) -> dict[str, list[str]]:
    """{ledger key: [codex thread id or 'codex:<hash8>']} from the Codex session-touch records (own_paths)."""
    sdir = Path(os.path.expanduser(cfg.get("codex_state_dir") or ""))
    if not sdir.is_dir():
        return {}
    names: dict[str, str] = {}
    for d in cfg.get("codex_sessions") or []:
        for f in glob.glob(os.path.join(os.path.expanduser(d), "**", "rollout-*.jsonl"), recursive=True):
            tid = os.path.basename(f)[:-len(".jsonl")][-36:]
            names[hashlib.sha256(tid.encode()).hexdigest()] = tid
    out: dict[str, list[str]] = {}
    for f in sdir.glob("*.json"):
        try:
            st = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        who = names.get(f.stem, "codex:" + f.stem[:8])
        for repo, v in (st.get("repos") or {}).items():
            for rel in (v or {}).get("own_paths") or []:
                out.setdefault(_key(repo, rel), []).append(who)
    return out


# ---------------------------------------------------------------- dispositions

def _need_entry(cfg: dict, repo: str, rel: str, now: float) -> tuple[dict, str]:
    """The ledger with this path's content as it is now (the disposition binds to that content)."""
    led, xy = load_ledger(cfg), path_status(repo, rel)
    if not xy:
        raise SystemExit(f"{repo}: " + ("git status を読めない (git の repo の path か)" if xy is None else f"{rel} に未 commit の変更が無い"))
    _observe(led, repo, rel, xy, now)
    return led, _key(repo, rel)


def _check_until(cfg: dict, repo: str, rel: str, until: str, now: float) -> str:
    try:
        u = _dt.date.fromisoformat(until)
    except ValueError:
        raise SystemExit(f"--until は YYYY-MM-DD で書く ({until!r})")
    cap = cfg["owner_keep_max_days"] if is_owner_hand(cfg, repo, rel) else cfg["keep_max_days"]
    if u < _today(now):
        raise SystemExit(f"--until {until} が過去")
    if (u - _today(now)).days > cap:
        raise SystemExit(f"--until は今日から {cap} 日まで (長く残すなら期日に見直す)")
    return u.isoformat()


def record(cfg: dict, kind: str, repo: str, rel: str, now: float | None = None, **fields) -> dict:
    now = time.time() if now is None else now
    led, k = _need_entry(cfg, repo, rel, now)
    d = {"type": kind, "hash": led["entries"][k]["hash"], "at": now,
         "by": os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CODEX_THREAD_ID") or ""}
    if kind in ("keep", "handoff"):
        until = fields.get("until") or ""
        if kind == "handoff" and not until:
            until = (_today(now) + _dt.timedelta(days=cfg["handoff_default_days"])).isoformat()
        d["until"] = _check_until(cfg, repo, rel, until, now)
    if kind == "keep":
        reason = (fields.get("reason") or "").strip()
        if not reason:
            raise SystemExit("--reason が要る (なぜ残すか)")
        d["reason"] = reason
    if kind == "handoff":
        d["request"] = fields["request"]
    if kind == "revert-ok":
        d["ref"] = fields["ref"]
    led["dispositions"][k] = d
    save_ledger(cfg, led)
    return d


def board_request_exists(cfg: dict, rid: str) -> bool:
    for root in cfg.get("board_roots") or []:
        if glob.glob(os.path.join(os.path.expanduser(root), "events", "*", "*", f"*{rid}*.json")):
            return True
    return False


def dispositions(cfg: dict, repo: str, rels: list[str], now: float | None = None) -> dict[str, dict | None]:
    """{rel: live disposition or None} for the given paths as they are now. Gates call this, so it only reads: the
    stored record is compared with the path's content now, and nothing is written (a gate's own test repo must not
    land in the machine's ledger = measured: test repos of a close check filled the listing)."""
    now = time.time() if now is None else now
    led, out = load_ledger(cfg), {}
    for rel in rels:
        k = _key(repo, rel)
        d = led["dispositions"].get(k)
        if not d:
            out[rel] = None
            continue
        h, _ = content_state(repo, rel)
        out[rel] = live_disposition({"dispositions": {k: d}, "entries": {k: {"hash": h}}}, k, now)
    return out


# ---------------------------------------------------------------- rows for a listing

def listing_rows(cfg: dict, led: dict, now: float | None = None) -> list[str]:
    now = time.time() if now is None else now
    agent, owner = stale(cfg, led, now, "agent"), stale(cfg, led, now, "owner")
    if not agent and not owner:
        return []
    writers = codex_writers(cfg) if agent else {}
    cap = int(cfg.get("max_rows") or 8)
    out = []

    def row(r: dict) -> str:
        name = os.path.basename(r["repo"])
        w = writers.get(_key(r["repo"], r["path"]))
        tail = f" (書き手 = {', '.join(sorted(set(x[:8] if '-' in x else x for x in w)))})" if w else ""
        if r["revert_ok"]:
            tail += f" ← 戻してよい (中身 = {r['revert_ok']})"
        return f"  📂 {r['age_days']:.1f}日 {name}: {r['status'].strip() or '?'} {r['path']}{tail}"

    if agent:
        out.append(f"📂 持ち主の決まっていない未 commit {len(agent)} 件 — 変更 {cfg['tracked_hours']} 時間・未追跡"
                   f" {cfg['untracked_days']} 日を越え、 処置の記録が無い (path ごと・内容で測る。 古い順)。 配る (commit)・戻す・"
                   f"処置を記録する (`{SCRIPT} keep|handoff|revert-ok --repo … --path …`) のどれかで消える。"
                   " 他の窓の差分なら消す前に持ち主か本人に聞く")
        out += [row(r) for r in agent[:cap]]
        if len(agent) > cap:
            out.append(f"  … 他 {len(agent) - cap} 件 → {SCRIPT} list")
    if owner:
        out.append(f"✍️ 本人の手の path の未 commit {len(owner)} 件 — 変更 {cfg['owner_tracked_days']} 日・未追跡"
                   f" {cfg['owner_untracked_days']} 日を越えたもの (書きかけなら `keep --until` で最長"
                   f" {cfg['owner_keep_max_days']} 日残せる)")
        out += [row(r) for r in owner[:cap]]
    return out


# ---------------------------------------------------------------- selftest

def _selftest() -> int:
    ok = True

    def check(cond: bool, label: str) -> None:
        nonlocal ok
        print(("  ok: " if cond else "  NG: ") + label)
        ok = ok and cond

    def git(repo: str, *args: str) -> None:
        subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True,
                       env=dict(os.environ, GIT_AUTHOR_DATE="2020-01-01T00:00:00Z", GIT_COMMITTER_DATE="2020-01-01T00:00:00Z"))

    def write(p: str, text: str, mtime: float) -> None:
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        Path(p).write_text(text, encoding="utf-8")
        os.utime(p, (mtime, mtime))

    H, D = 3600.0, 86400.0
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "work")
        repo = os.path.join(root, "shared")
        os.makedirs(repo)
        git(repo, "init", "-q")
        git(repo, "config", "user.email", "t@example.invalid")
        git(repo, "config", "user.name", "t")
        for f in ("tool_a.py", "tool_b.py", "notes.md", "log.md", "book/ch1.tex"):
            write(os.path.join(repo, f), f"base {f}\n", 0)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "base")
        board = os.path.join(tmp, "board")
        os.makedirs(os.path.join(board, "events", "proj", "thread-x"))
        Path(board, "events", "proj", "thread-x", "20200101T000000Z--20200101T000000Z-agent-abc123.json").write_text("{}")
        cfg = dict(DEFAULTS, roots=[root], ledger=os.path.join(tmp, "ledger.json"), owner_hand=["shared/book/*"],
                   board_roots=[board], codex_state_dir=os.path.join(tmp, "nostate"), codex_sessions=[])
        t0 = 1_900_000_000.0

        # 今日の形: 書いた窓が 2 file に候補を当てて閉じる。 ほかの path は別の窓が絶えず変える (repo 全体の集合は毎回違う)
        write(os.path.join(repo, "tool_a.py"), "candidate a\n", t0)
        write(os.path.join(repo, "tool_b.py"), "candidate b\n", t0)
        write(os.path.join(repo, "notes.md"), "busy 1\n", t0)
        scan(cfg, t0)
        write(os.path.join(repo, "notes.md"), "busy 2\n", t0 + 24 * H)
        write(os.path.join(repo, "log.md"), "busy 3\n", t0 + 24 * H)
        scan(cfg, t0 + 24 * H)
        # 最新化の stash と pop が同じ内容を書き直す (mtime だけ新しい)
        write(os.path.join(repo, "tool_a.py"), "candidate a\n", t0 + 40 * H)
        led = scan(cfg, t0 + 49 * H)
        names = [r["path"] for r in stale(cfg, led, t0 + 49 * H)]
        check(names[:2] == ["tool_a.py", "tool_b.py"] or sorted(names[:2]) == ["tool_a.py", "tool_b.py"],
              "座った 2 file が 48 時間で出る (ほかの path が動いていても)")
        check("notes.md" not in names and "log.md" not in names, "後から変わった path は出ない (内容で測る)")
        check(stale(cfg, led, t0 + 47 * H) == [], "48 時間より前は出ない")

        # 処置: keep は期日と理由が要る / 期日の後にまた出る
        bad = []
        for args in ({"until": ""}, {"until": "2099-01-01", "reason": "x"}, {"until": _today(t0 + 49 * H).isoformat(), "reason": ""}):
            try:
                record(cfg, "keep", repo, "tool_a.py", t0 + 49 * H, **args)
                bad.append(args)
            except SystemExit:
                pass
        check(bad == [], "keep は期日 (上限つき) と理由が無ければ断る")
        until = (_today(t0 + 49 * H) + _dt.timedelta(days=3)).isoformat()
        record(cfg, "keep", repo, "tool_a.py", t0 + 49 * H, until=until, reason="書きかけ")
        led = load_ledger(cfg)
        check([r["path"] for r in stale(cfg, led, t0 + 50 * H)] == ["tool_b.py"], "keep した path は期日まで消える")
        check("tool_a.py" in [r["path"] for r in stale(cfg, led, t0 + 49 * H + 5 * D)], "期日を過ぎるとまた出る")

        # handoff: 掲示板に依頼が在ることを確かめる (CLI は在らない id を記録の前に断る)
        check(board_request_exists(cfg, "abc123") and not board_request_exists(cfg, "zzz999"), "依頼の event を探せる")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as cf:
            json.dump(cfg, cf)
        rc = main(["--config", cf.name, "handoff", "--repo", repo, "--path", "tool_b.py", "--request", "zzz999"])
        os.unlink(cf.name)
        check(rc == 2 and live_disposition(load_ledger(cfg), _key(repo, "tool_b.py"), t0 + 50 * H) is None,
              "在らない依頼の id は CLI が断り、 何も記録しない")
        # --repo に名だけを渡しても roots の下から見つける / 無い名・git でない dir・掲示板の設定の空は、 それぞれ理由を言う
        check(resolve_repo(cfg, "shared") == os.path.realpath(repo) == resolve_repo(cfg, repo), "repo の名だけでも path でも同じ repo")
        os.makedirs(os.path.join(tmp, "plain"), exist_ok=True)
        for bad, word in (("no-such-repo", "見つからない"), (os.path.join(tmp, "plain"), "git status を読めない")):
            try:
                _need_entry(cfg, resolve_repo(cfg, bad), "x.py", t0)
                said = ""
            except SystemExit as e:
                said = str(e)
            check(word in said and "未 commit の変更が無い" not in said, f"合わない文を出さない: {word}")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as cf:
            json.dump(dict(cfg, board_roots=[]), cf)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = main(["--config", cf.name, "handoff", "--repo", "shared", "--path", "tool_b.py", "--request", "abc123"])
        os.unlink(cf.name)
        check(rc == 2 and "設定 (board_roots) が空" in err.getvalue(), "掲示板の設定が空なら、 依頼が無いと言わずにそう言う")
        record(cfg, "handoff", repo, "tool_b.py", t0 + 50 * H, request="abc123")
        led = load_ledger(cfg)
        check(stale(cfg, led, t0 + 50 * H) == [], "handoff した path は期日まで消える")

        # 内容が変われば処置は効かず、 古さは測り直し
        write(os.path.join(repo, "tool_b.py"), "candidate b edited\n", t0 + 51 * H)
        led = scan(cfg, t0 + 51 * H)
        check(live_disposition(led, _key(repo, "tool_b.py"), t0 + 51 * H) is None, "内容が変わると処置は外れる")
        check("tool_b.py" not in [r["path"] for r in stale(cfg, led, t0 + 52 * H)], "変わった内容の古さは測り直し")

        # revert-ok は消さずに「戻してよい」 で出す / 戻すと台帳から消える
        write(os.path.join(repo, "log.md"), "busy 3\n", t0 + 24 * H)
        led = scan(cfg, t0 + 80 * H)
        record(cfg, "revert-ok", repo, "log.md", t0 + 80 * H, ref="0123abcd")
        led = load_ledger(cfg)
        r = [x for x in stale(cfg, led, t0 + 80 * H) if x["path"] == "log.md"]
        check(r and r[0]["revert_ok"] == "0123abcd", "revert-ok は「戻してよい」 で出続ける")
        git(repo, "checkout", "--", "log.md")
        led = scan(cfg, t0 + 81 * H)
        check(_key(repo, "log.md") not in led["entries"], "戻すと台帳から消える")

        # 本人の手の path は別の段で長い閾値、 未追跡の dir は中の最新の mtime で測る
        write(os.path.join(repo, "book", "ch1.tex"), "draft\n", t0)
        write(os.path.join(repo, "scratch", "a.txt"), "x\n", t0)
        write(os.path.join(repo, "scratch", "b.txt"), "y\n", t0 + 2 * D)
        led = scan(cfg, t0 + 3 * D)
        check(not [x for x in stale(cfg, led, t0 + 6 * D) if x["path"] == "book/ch1.tex"], "本人の手は 48 時間では出ない")
        check([x for x in stale(cfg, led, t0 + 15 * D, "owner") if x["path"] == "book/ch1.tex"], "本人の手は 14 日で別の段に出る")
        un = [x for x in stale(cfg, led, t0 + 8.5 * D) if x["path"].startswith("scratch")]
        check(not un, "未追跡の dir は中の最新の file (2 日目) から 7 日 (8.5 日目はまだ)")
        check([x for x in stale(cfg, led, t0 + 9.5 * D) if x["path"].startswith("scratch")], "9.5 日目に出る")

        # 一覧の行 (本人の手は別の段)、 dispositions の読み
        rows = listing_rows(cfg, led, t0 + 15 * D)
        check(any(x.startswith("📂 持ち主の決まっていない未 commit") for x in rows)
              and any(x.startswith("✍️ 本人の手") for x in rows), "一覧に 2 つの段が出る")
        ds = dispositions(cfg, repo, ["tool_a.py", "tool_b.py"], t0 + 49 * H + 1 * H)
        check(ds["tool_a.py"] and ds["tool_a.py"]["type"] == "keep" and ds["tool_b.py"] is None, "dispositions が今の内容で引く")

        # 門の読みは台帳を書かない / 走査は root の外・消えた repo の行を落とす
        before = Path(cfg["ledger"]).read_bytes()
        other = os.path.join(tmp, "elsewhere")
        os.makedirs(other)
        git(other, "init", "-q")
        write(os.path.join(other, "x.txt"), "x\n", t0)
        dispositions(cfg, other, ["x.txt"], t0 + 49 * H)
        check(Path(cfg["ledger"]).read_bytes() == before, "門の読み (dispositions) は台帳を書かない")
        led = load_ledger(cfg)
        led["entries"][_key(other, "x.txt")] = {"hash": "h", "status": "??", "kind": "untracked", "first_seen": t0,
                                                "last_seen": t0, "sig": None}
        save_ledger(cfg, led)
        led = scan(cfg, t0 + 50 * H)
        check(_key(other, "x.txt") not in led["entries"], "走査は root の外の repo の行を落とす")

        # Codex の書き手: session id の sha256 の file 名と会話記録の file 名を突き合わせる
        sdir, sess = os.path.join(tmp, "codex-state"), os.path.join(tmp, "codex-sessions")
        os.makedirs(sdir)
        os.makedirs(sess)
        tid = "00000000-1111-4222-8333-444444444444"
        Path(sess, f"rollout-2020-01-01T00-00-00-{tid}.jsonl").write_text("")
        Path(sdir, hashlib.sha256(tid.encode()).hexdigest() + ".json").write_text(
            json.dumps({"repos": {repo: {"own_paths": ["tool_a.py"]}}}))
        cfg2 = dict(cfg, codex_state_dir=sdir, codex_sessions=[sess])
        check(codex_writers(cfg2).get(_key(repo, "tool_a.py")) == [tid], "Codex の書き手を thread id で引く")
    print("selftest: " + ("all passed" if ok else "FAILED"))
    return 0 if ok else 1


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("scan")
    s.add_argument("--root", action="append")
    s.add_argument("--min-interval", type=float, default=0)
    s.add_argument("--now", type=float)
    s = sub.add_parser("list")
    s.add_argument("--json", action="store_true")
    s.add_argument("--now", type=float)
    s.add_argument("--scan", action="store_true", help="先に scan する (--min-interval 秒より新しければ読むだけ)")
    s.add_argument("--min-interval", type=float, default=0)
    s.add_argument("--section", choices=("agent", "owner", "all"), default="all")
    for name in ("keep", "handoff", "revert-ok"):
        s = sub.add_parser(name)
        s.add_argument("--repo", required=True)
        s.add_argument("--path", required=True)
        if name in ("keep", "handoff"):
            s.add_argument("--until", default="")
        if name == "keep":
            s.add_argument("--reason", required=True)
        if name == "handoff":
            s.add_argument("--request", required=True)
            s.add_argument("--no-verify", action="store_true")
        if name == "revert-ok":
            s.add_argument("--preserved-in", required=True)
    s = sub.add_parser("dispositions")
    s.add_argument("--repo", required=True)
    s.add_argument("paths", nargs="*")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    cfg = load_config(a.config)
    if a.cmd == "scan":
        if a.root:
            cfg["roots"] = a.root
        led = scan(cfg, a.now, a.min_interval)
        print(f"台帳 {len(led['entries'])} 件 ({_ledger_path(cfg)})")
        return 0
    if a.cmd == "list":
        led = scan(cfg, a.now, a.min_interval) if a.scan else load_ledger(cfg)
        if a.json:
            print(json.dumps(stale(cfg, led, a.now, a.section), ensure_ascii=False, indent=1))
        else:
            print("\n".join(listing_rows(cfg, led, a.now)) or "古い未 commit は無い")
        return 0
    if a.cmd in ("keep", "handoff", "revert-ok"):
        repo, rel = resolve_repo(cfg, a.repo), a.path
        if a.cmd == "handoff" and not a.no_verify and not board_request_exists(cfg, a.request):
            print(f"掲示板に依頼 {a.request} が見つからない (探した所 = {cfg['board_roots']})" if cfg.get("board_roots") else
                  "掲示板の在りかの設定 (board_roots) が空 = 依頼が在るかを確かめられない。 --config か環境変数 STALE_WORKTREE_CONFIG で"
                  "設定を渡す", file=sys.stderr)
            return 2
        fields = {"until": getattr(a, "until", ""), "reason": getattr(a, "reason", ""),
                  "request": getattr(a, "request", ""), "ref": getattr(a, "preserved_in", "")}
        d = record(cfg, a.cmd, repo, rel, **fields)
        print(json.dumps(d, ensure_ascii=False))
        return 0
    if a.cmd == "dispositions":
        print(json.dumps(dispositions(cfg, resolve_repo(cfg, a.repo), a.paths), ensure_ascii=False, indent=1))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
