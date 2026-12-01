"""intersect_sync.py — 遅れているだけの clone で、 未 commit の変更が upstream の変更と同じ file に当たって最新化できない形を、
相手の変更を保ったまま解く (平文の 3-way + 両側の行の照合 → 交差した file だけ HEAD に戻して ff → 合わせた版を書き戻す)。

正本の手順 = conventions/multi-session-coordination.md#owner-gone-intersect-sync (①〜⑤)。 本 module はその機械化:
  trial(repo)  = 読むだけ。 交差した file ごとに、 作業 tree・HEAD・upstream の 3 版を平文で取り (git-crypt は
                 `git cat-file --filters` = smudge を通す)、 `git merge-file -p` で合わせ、 両側が足した行が合わせた版に
                 残るかを数える。 repo の file・index・ref には触らない (git の optional lock も取らない)。
  apply(repo)  = trial と同じ判定が全部 clean のときだけ、 同期の sweep と同じ lock の内側で ③ 控え → ④ 交差した file を
                 HEAD に戻して `merge --ff-only @{u}` → ⑤ 合わせた版を書き戻す。 ff が通らなければ控えから戻す。
                 作業 tree の file が最近書かれた (持ち主が作業中かもしれない) ときは触らない (min_age_min)。
  auto(repo)   = 同期が呼ぶ自動の解き方 (下の「同期への接続」)。 安全と分かる形 (subsumed の clean・同じ中身の写し) だけ
  record / report = 試走の結果を machine-local の記録 (JSONL) に書き、 期間で集計する。 記録には path を書かない
                 (path の hash と拡張子・数だけ = file 名に人や案件が出る repo がある)。

途中で止まった最新化 (verdict = interrupted): fast-forward が index と作業 tree を upstream のある commit X まで書いた後、
  HEAD を動かす前に止まった形 (未 stage の変更が無く、 stage 済みの集合が HEAD → X の差分とちょうど同じで、 index が X の木と
  同じ)。 apply は旧値を条件に HEAD を X へ進めて仕上げ (index と作業 tree はそのまま)、 続けて `merge --ff-only @{u}`。
  実測: HEAD の更新が並列の git gc の ref の lock とぶつかり、 stage 済みに見える数百の file のために以後の ff が止まり続けた。
扱わない形 (verdict): conflict (同じ所を両側が変えた) / staged (交差した file を誰かが stage している = 戻すと相手の
  stage を消す) / binary / deleted (どちらかが file を消した) / error (平文を読めない = git-crypt の鍵が無い等) /
  ahead (手元にだけ在る commit がある = 通常の分岐、 #ordinary-divergence-replay) / busy (merge・rebase の途中) /
  none (遅れていない・交差が無い = 普通の ff で済む)。
なぜ (実測): 遅れた clone の未 commit が upstream の同じ file に当たると同期の sweep は「持ち主の commit 待ち」 で止まり、
  持ち主の session には届かないまま何時間も止まった。 同じ変更が両側に在る形 (記録を 2 つの機械が書いた・origin の worktree で
  push した後の live copy) は平文の 3-way で衝突なく 1 つになる。
同期への接続 (2026-12-01 の owner の裁定): sweep と fleet heartbeat は auto(repo) を呼ぶ = 交差した file を upstream が
  全部含み (subsumed)・30 分以上書かれておらず、 untracked の写しが upstream と同じ中身の時だけ、 写しを消して fast-forward する
  (手元だけの行が残る clean は書き戻しが要るので自動では解かず、 手の apply に残す)。 根拠 = 試走の記録で、 止まった詰まりが
  止まって 1 時間後から 3 日間すべての回で subsumed の clean だった (RCA = 個人層の 2026-12-01 の記録)。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

LOCK_NAME = "claude-sync-sweep.lock"   # scripts/repo-sync-sweep.sh と同じ lock (= sweep と apply が同時に HEAD を動かさない)
LOCK_STALE_S = int(os.environ.get("CLAUDE_SYNC_SWEEP_LOCK_STALE", "300") or 300)
MIN_AGE_MIN = 30                       # apply: 交差した file がこれより最近書かれていたら触らない (持ち主が作業中かもしれない)
DEFAULT_LOG = Path.home() / ".claude" / "state" / "intersect-sync-trial.jsonl"
GIT_TIMEOUT = 30


def log_path() -> Path:
    v = os.environ.get("CLAUDE_INTERSECT_SYNC_LOG")
    return Path(os.path.expanduser(v)) if v else DEFAULT_LOG


def _env() -> dict:
    e = dict(os.environ)
    e["GIT_OPTIONAL_LOCKS"] = "0"      # 読むだけの git (status 等) が index の lock を取らない = 並列の session の git add を邪魔しない
    e["GIT_TERMINAL_PROMPT"] = "0"
    e.pop("GIT_DIR", None)
    e.pop("GIT_WORK_TREE", None)
    e.pop("GIT_INDEX_FILE", None)
    return e


def git(repo, *args, check=False, binary=False, stdin=None):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=_env(), timeout=GIT_TIMEOUT, input=stdin)
    out = p.stdout if binary else p.stdout.decode("utf-8", "replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return p.returncode, out


def _z(out: str) -> list[str]:
    return [x for x in out.split("\0") if x]


def repo_root(path) -> Path | None:
    rc, out = git(path, "rev-parse", "--show-toplevel")
    return Path(out.strip()) if rc == 0 and out.strip() else None


def path_hash(rel: str) -> str:
    return hashlib.sha1(rel.encode("utf-8")).hexdigest()[:10]


def _git_dir(repo, common=False) -> Path | None:
    rc, out = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir" if common else "--git-dir")
    return Path(out.strip()) if rc == 0 and out.strip() else None


def _busy(repo) -> bool:
    gd = _git_dir(repo)
    return bool(gd) and any((gd / n).exists() for n in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD"))


def repo_state(repo) -> dict:
    """遅れ・手元にだけ在る commit・交差した file (未 commit の変更 ∩ upstream が変えた file)・stage 済みの file。"""
    st = {"behind": 0, "ahead": 0, "overlap": [], "staged": [], "busy": False, "upstream": None}
    rc, up = git(repo, "rev-parse", "--verify", "-q", "@{u}")
    if rc != 0:
        return st
    st["upstream"] = up.strip()
    _, b = git(repo, "rev-list", "--count", "HEAD..@{u}")
    _, a = git(repo, "rev-list", "--count", "@{u}..HEAD")
    st["behind"], st["ahead"] = int(b.strip() or 0), int(a.strip() or 0)
    st["busy"] = _busy(repo)
    if st["behind"] == 0:
        return st
    _, chg = git(repo, "diff", "--name-only", "-z", "HEAD", "@{u}")
    _, wt = git(repo, "diff", "--name-only", "-z")
    _, ix = git(repo, "diff", "--cached", "--name-only", "-z")
    changed, staged = set(_z(chg)), set(_z(ix))
    st["overlap"] = sorted(changed & (set(_z(wt)) | staged))
    st["staged"] = sorted(changed & staged)
    return st


def interrupted_ff(repo, st: dict) -> str:
    """途中で止まった最新化なら index が指す upstream の commit (完全な sha)、 違えば ""。 読むだけ (index の lock も取らない
    = write-tree は使わず、 候補の commit を `git diff --cached --quiet` で index と比べる)。"""
    if not st.get("staged") or st.get("ahead") or st.get("busy") or not st.get("behind"):
        return ""
    if git(repo, "diff", "--quiet")[0] != 0:          # 未 stage の変更がある = 誰かの作業
        return ""
    rc, ix = git(repo, "diff", "--cached", "--name-only", "-z")
    staged = set(_z(ix))
    rc2, log = git(repo, "-c", "core.quotePath=false", "log", "--reverse", "--format=C %H", "--name-only", "HEAD..@{u}")
    if rc or rc2 or not staged:
        return ""
    cands, seen, cur = [], set(), ""
    for line in log.splitlines() + ["C " + "0" * 40]:   # 番兵 = 最後の commit を閉じる
        if line.startswith("C ") and len(line) == 42:
            if cur and seen == staged:
                cands.append(cur)
            cur = line[2:]
        elif line:
            seen.add(line)
    for x in cands:
        if git(repo, "diff", "--cached", "--quiet", x)[0] == 0:
            return x
    return ""


def _blob(repo, rev: str, rel: str) -> bytes | None:
    """rev の rel を平文で (smudge filter を通す = git-crypt の file も鍵があれば平文)。 無ければ None。"""
    rc, out = git(repo, "cat-file", "--filters", f"{rev}:{rel}", binary=True)
    return out if rc == 0 else None


def _encrypted(repo, rel: str) -> bool:
    _, out = git(repo, "check-attr", "filter", "--", rel)
    return out.strip().endswith(": git-crypt")


def _lines(b: bytes) -> list[bytes]:
    return b.splitlines(keepends=False)


def _is_binary(*blobs) -> bool:
    return any(b is not None and b"\0" in b[:8192] for b in blobs)


def _merge(tree: bytes, base: bytes, up: bytes) -> tuple[int, bytes]:
    """git merge-file -p <tree> <base> <upstream> → (衝突の数, 合わせた版)。 一時 file は 0700 の dir に置いて消す。"""
    with tempfile.TemporaryDirectory(prefix="intersect-sync-") as td:
        os.chmod(td, 0o700)
        paths = []
        for name, data in (("tree", tree), ("base", base), ("upstream", up)):
            p = os.path.join(td, name)
            with open(p, "wb") as fh:
                fh.write(data)
            paths.append(p)
        p = subprocess.run(["git", "merge-file", "-p", "-L", "tree", "-L", "HEAD", "-L", "upstream", *paths],
                           capture_output=True, timeout=GIT_TIMEOUT, env=_env())
        if p.returncode < 0:
            raise RuntimeError("git merge-file が失敗した")
        return p.returncode, p.stdout


def lost_lines(base: bytes, tree: bytes, up: bytes, merged: bytes) -> int:
    """② 両側が足した行が合わせた版に残っているかを数える。 欠けた行の数 (0 = 欠けなし)。

    行 L の数の変化 n_tree = tree − base、 n_up = upstream − base。 どちらかが L を足していれば、 合わせた版の L の数は
    下限 = base + max(n_tree, n_up) (両側が足しただけ = 同じ変更なら 1 つに、 別の変更なら両方) / base + n_tree + n_up
    (片側が足し、 もう片側が減らした) 以上のはず。 下限を割った分を数える (保守的 = 別の所に同じ行を足した形は欠けに見える
    ことがあるが、 欠けを見逃す側には倒れない)。"""
    cb, ct, cu, cm = (Counter(_lines(x)) for x in (base, tree, up, merged))
    lost = 0
    for ln in set(ct) | set(cu):
        nt, nu = ct[ln] - cb[ln], cu[ln] - cb[ln]
        if nt <= 0 and nu <= 0:
            continue
        lb = cb[ln] + (max(nt, nu) if nt >= 0 and nu >= 0 else nt + nu)
        lost += max(0, lb - cm[ln])
    return lost


def file_result(repo, rel: str, staged: set, now: float | None = None) -> dict:
    """交差した 1 file の判定 (merged の bytes は '_merged' に入れる = 記録には書かない)。"""
    now = now if now is not None else time.time()
    r = {"h": path_hash(rel), "ext": os.path.splitext(rel)[1].lower()[:8], "verdict": "error"}
    p = Path(repo) / rel
    try:
        r["enc"] = _encrypted(repo, rel)
        if rel in staged:
            r["verdict"] = "staged"
            return r
        base, up = _blob(repo, "HEAD", rel), _blob(repo, "@{u}", rel)
        if not p.exists() or base is None or up is None:
            r["verdict"] = "deleted"
            return r
        if p.is_symlink() or not p.is_file():
            r["verdict"] = "binary"
            return r
        tree = p.read_bytes()
        r["tree_age_min"] = int(max(0, now - p.stat().st_mtime) // 60)
        if _is_binary(base, tree, up):
            r["verdict"] = "binary"
            return r
        conflicts, merged = _merge(tree, base, up)
        r["conflicts"] = conflicts
        nt = Counter(_lines(tree)) - Counter(_lines(base))
        nu = Counter(_lines(up)) - Counter(_lines(base))
        r["tree_added"], r["up_added"] = sum(nt.values()), sum(nu.values())
        r["tree_unique"] = sum((Counter(_lines(tree)) - Counter(_lines(up))).values())
        if conflicts:
            r["verdict"] = "conflict"
            return r
        r["lost"] = lost_lines(base, tree, up, merged)
        r["subsumed"] = merged == up          # 手元の変更を upstream が全部含む (#upstream-subsumes-local)
        r["verdict"] = "clean" if r["lost"] == 0 else "lost"
        r["_merged"], r["_tree"] = merged, tree
    except Exception as exc:  # 1 file の故障を判定として返す (= 他の file と repo の判定を止めない)
        r["verdict"] = "error"
        r["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
    return r


_RANK = ["error", "lost", "conflict", "staged", "deleted", "binary", "clean"]


def trial(repo, now: float | None = None) -> dict:
    """読むだけの判定。 verdict = clean (全部の交差した file が衝突も欠けも無く合わさる) / 最も悪い file の verdict /
    ahead / busy / none。 files は記録に書ける形 (path は hash)。 '_files' に merged 等を含む内部の結果。"""
    root = repo_root(repo)
    res = {"repo": Path(repo).name, "verdict": "none", "files": [], "at": int(now if now is not None else time.time())}
    if root is None:
        res["verdict"] = "error"
        return res
    res["repo"] = root.name
    st = repo_state(root)
    res.update(behind=st["behind"], ahead=st["ahead"], overlap=len(st["overlap"]))
    if st["behind"] == 0 or not st["overlap"]:
        return res
    if st["ahead"]:
        res["verdict"] = "ahead"
        return res
    if st["busy"]:
        res["verdict"] = "busy"
        return res
    target = interrupted_ff(root, st)
    if target:
        res.update(verdict="interrupted", target=target[:12])
        res["_target"] = target
        res["state"] = hashlib.sha1(json.dumps([st["upstream"], git(root, "rev-parse", "HEAD")[1].strip(), target]).encode()
                                    ).hexdigest()[:12]
        return res
    staged = set(st["staged"])
    full = [file_result(root, rel, staged, now) for rel in st["overlap"]]
    res["_files"] = list(zip(st["overlap"], full))
    res["files"] = [{k: v for k, v in f.items() if not k.startswith("_")} for f in full]
    verdicts = [f["verdict"] for f in full]
    res["verdict"] = min(verdicts, key=_RANK.index) if verdicts else "none"
    res["state"] = hashlib.sha1(json.dumps([st["upstream"], git(root, "rev-parse", "HEAD")[1].strip(),
                                            [hashlib.sha1(f.get("_tree", b"")).hexdigest() for f in full]]).encode()
                                ).hexdigest()[:12]
    return res


def public(res: dict) -> dict:
    """記録・表示に出してよい形 (内部の bytes を落とす)。"""
    return {k: v for k, v in res.items() if not k.startswith("_")}


def record(res: dict, mode: str = "trial", source: str = "", path: Path | None = None) -> None:
    """machine-local の記録に 1 行足す (path・中身は書かない)。 失敗しても黙る。"""
    if res.get("verdict") == "none":
        return
    path = path or log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        rec = dict(public(res), mode=mode, source=source, host=os.uname().nodename.split(".")[0])
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception:
        pass


def one_line(res: dict) -> str:
    """sweep の A 行・fleet の行に添える短い日本語 (試走の結果)。"""
    v = res.get("verdict")
    files = res.get("files") or []
    n = len(files)
    if v == "clean":
        sub = sum(1 for f in files if f.get("subsumed"))
        extra = f"、 うち {sub} file は upstream が手元の変更を全部含む" if sub else ""
        return f"試走: 道具なら衝突も欠けも無く解ける見込み ({n} file{extra}。 記録だけ、 書き換えはしない)"
    if v == "interrupted":
        return (f"試走: 途中で止まった最新化 (index と作業 tree は upstream の {res.get('target', '?')} まで進み HEAD だけが残った)"
                " = 道具で仕上げられる見込み (記録だけ、 書き換えはしない。 仕上げ = intersect-sync.py --apply)")
    names = {"conflict": "同じ所を両側が変えている", "staged": "stage 済みの file がある", "binary": "binary の file",
             "deleted": "どちらかが file を消した", "lost": "合わせると行が欠ける", "error": "平文を読めない file がある",
             "ahead": "手元にだけ在る commit がある", "busy": "merge / rebase の途中"}
    if v in names:
        return f"試走: 道具では解けない ({names[v]}) = 人が解く"
    return ""


# ---------------- apply (手で呼ぶ。 同期が呼ぶのは下の auto = 安全と分かる形だけ) ----------------

def _lock(gcd: Path):
    lk = gcd / LOCK_NAME
    owner = f"{os.getpid()} {int(time.time())} {os.urandom(2).hex()}"
    for _ in range(2):
        try:
            lk.mkdir()
            (lk / "owner").write_text(owner + "\n")
            return lk, owner
        except FileExistsError:
            try:
                o = (lk / "owner").read_text().strip()
            except OSError:
                o = ""
            parts = o.split()
            stale = False
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                try:
                    os.kill(int(parts[0]), 0)
                    stale = time.time() - int(parts[1]) > LOCK_STALE_S
                except ProcessLookupError:
                    stale = True
                except PermissionError:
                    stale = False
            if not stale:
                return None, o
            tmp = lk.with_name(f"{LOCK_NAME}.stale.{os.getpid()}")
            try:
                lk.rename(tmp)
                if (tmp / "owner").read_text().strip() == o:
                    for f in tmp.iterdir():
                        f.unlink()
                    tmp.rmdir()
                else:
                    tmp.rename(lk)
                    return None, o
            except OSError:
                return None, o
    return None, ""


def _unlock(lk: Path, owner: str) -> None:
    try:
        if (lk / "owner").read_text().strip() == owner:
            (lk / "owner").unlink()
            lk.rmdir()
    except OSError:
        pass


def _apply_interrupted(root: Path, res: dict, out: dict, min_age_min: int) -> dict:
    """途中で止まった最新化を仕上げる (apply が lock の内側で呼ぶ)。 書くのは HEAD だけ (旧値を条件にした update-ref と ff)。"""
    gd = _git_dir(root)
    if gd is None or (gd / "index.lock").exists():
        out["reason"] = "index の lock がある = 別の git が動いている (触らない)"
        return out
    now = time.time()
    _, ix = git(root, "diff", "--cached", "--name-only", "-z")
    young = [rel for rel in _z(ix) if (root / rel).exists() and now - (root / rel).stat().st_mtime < min_age_min * 60]
    if young:
        out["reason"] = (f"stage 済みの file のうち {len(young)} つが {min_age_min} 分以内に書かれた = 最新化が今進んでいるかも"
                         "しれない (待つ)")
        return out
    target = res["_target"]
    head = git(root, "rev-parse", "HEAD")[1].strip()
    if interrupted_ff(root, repo_state(root)) != target:
        out["reason"] = "判定の後に index か作業 tree が変わった = 触らない"
        return out
    rc, _ = git(root, "update-ref", "-m", f"merge {target}: Fast-forward (completing an interrupted fast-forward)",
                "HEAD", target, head)
    if rc != 0:
        out["reason"] = "HEAD を進められなかった (ref の lock が取れない?) = 何も変わっていない"
        return out
    if git(root, "status", "--porcelain", "--untracked-files=no")[1].strip():
        out["reason"] = f"HEAD を {target[:12]} へ進めたが tracked が clean にならない = 手で確かめる"
        return out
    ff = git(root, "merge", "--ff-only", "-q", "@{u}")[0] == 0
    out["applied"] = True
    out["reason"] = ("最新化した: 途中で止まった最新化を仕上げ (HEAD を index の指す commit へ)、 upstream まで ff した" if ff
                     else f"途中で止まった最新化を仕上げた (HEAD = {target[:12]})。 続く ff は通らなかった = 次の同期で進む")
    return out


def apply(repo, min_age_min: int = MIN_AGE_MIN) -> dict:
    """①〜⑤ を行う。 戻り値 = public な結果 + applied (True/False) + reason。 書くのは交差した file と HEAD (ff) だけ。"""
    root = repo_root(repo)
    if root is None:
        return {"verdict": "error", "applied": False, "reason": "git の repo でない"}
    gcd = _git_dir(root, common=True)
    if gcd is None:
        return {"verdict": "error", "applied": False, "reason": "git dir を解決できない"}
    lk, owner = _lock(gcd)
    if lk is None:
        return {"repo": root.name, "verdict": "error", "applied": False,
                "reason": f"同期の sweep か別の apply がこの repo を処理中 (lock: {owner or '?'})"}
    try:
        res = trial(root)
        out = dict(public(res), applied=False)
        if res["verdict"] == "interrupted":
            return _apply_interrupted(root, res, out, min_age_min)
        if res["verdict"] != "clean":
            out["reason"] = one_line(res) or f"交差が無い・遅れていない ({res['verdict']})"
            return out
        young = [f for _, f in res["_files"] if f.get("tree_age_min", 0) < min_age_min]
        if young:
            out["reason"] = (f"交差した file のうち {len(young)} つが {min_age_min} 分以内に書かれた = 持ち主が作業中かもしれない"
                             f" (待つか、 持ち主に commit させる)")
            return out
        files = res["_files"]
        # ③ 控え (= 作業 tree の版。 書き戻しを確かめたら消す)、 merge に使った版から変わっていないことも確かめる
        backup = {}
        for rel, f in files:
            p = root / rel
            cur = p.read_bytes()
            if cur != f["_tree"]:
                out["reason"] = "判定の後に作業 tree の file が書き換わった = 持ち主が作業中 (触らない)"
                return out
            backup[rel] = (cur, stat.S_IMODE(p.stat().st_mode))
        rels = [rel for rel, _ in files]
        # ④ 交差した file だけ HEAD (= index) に戻して ff
        rc, _ = git(root, "checkout", "--", *rels)
        ok = rc == 0 and git(root, "merge", "--ff-only", "-q", "@{u}")[0] == 0
        if not ok:
            for rel, (data, mode) in backup.items():
                (root / rel).write_bytes(data)
                os.chmod(root / rel, mode)
            out["reason"] = "ff が通らなかった = 控えから作業 tree の版を戻した (何も変わっていない)"
            return out
        # ⑤ 合わせた版を書き戻す = 相手の未 commit は新しい HEAD の上の差分として残る
        bad = []
        for rel, f in files:
            p = root / rel
            p.write_bytes(f["_merged"])
            os.chmod(p, backup[rel][1])
            if p.read_bytes() != f["_merged"]:
                bad.append(rel)
        out["applied"] = not bad
        out["reason"] = ("最新化した: 交差した file は upstream の版 + 手元の未 commit の差分になった" if not bad
                         else f"書き戻しを確かめられない file がある ({len(bad)} つ) = 手で確かめる")
        return out
    finally:
        _unlock(lk, owner)


# ---------------- auto (同期が呼ぶ。 2026-12-01 の owner の裁定) ----------------

def untracked_copies(root) -> tuple[list, list]:
    """upstream が足す file と同じ名前の untracked の file を (中身が upstream の版と同じ, 違う) に分ける。 比べるのは平文
    (git-crypt の file も復号して比べる)。 規約 = multi-session-coordination.md#origin-worktree-untracked-copy。"""
    _, add = git(root, "-c", "core.quotepath=off", "diff", "--name-only", "-z", "--diff-filter=A", "HEAD...@{u}")
    _, oth = git(root, "ls-files", "-z", "--others", "--exclude-standard")
    same, differ = [], []
    for rel in sorted(set(_z(add)) & set(_z(oth))):
        p = Path(root) / rel
        up = _blob(root, "@{u}", rel)
        try:
            ok = p.is_file() and not p.is_symlink() and up is not None and p.read_bytes() == up
        except OSError:
            ok = False
        (same if ok else differ).append(rel)
    return same, differ


def auto(repo, min_age_min: int = MIN_AGE_MIN, held_owner: str | None = None) -> dict:
    """同期 (session 開始の sweep・毎時の heartbeat) が呼ぶ自動の解き方。 解くのは安全と分かる形だけ:
    ① 交差した file がすべて clean で、 しかも upstream が手元の変更を全部含む (subsumed = 書き戻すと upstream の版と同じ)
    ② upstream が足す file と同じ名前の untracked の写しは、 中身が upstream の版と同じものだけ (違えば何もしない)
    ③ 交差した file・写しが min_age_min 分以上書かれていない (持ち主が作業中かもしれない)。
    満たせば、 交差した file を HEAD に戻し写しを消して fast-forward する (通らなければ控えから全部戻す)。 手元にだけ残る変更が無い
    形だけなので、 書き戻しで失うものは無い (手元だけの行が残る clean は自動では解かず、 手の --apply に残す)。
    held_owner = 呼び元 (sweep) が既に持っている lock の owner の文字列。 渡すと lock を取り直さず、 owner が一致する時だけ進む。
    戻り値 = public な結果 + applied + code (applied / not-behind / not-clean / not-subsumed / untracked-differs / young /
    locked / ff-failed / verify-failed / error) + reason。
    なぜ (実測): 無人の書き手の取り残しと別の機械の同じ記録が重なり、 同期・持ち主・人の 3 者が互いを待って 70 時間止まった。
    試走は止まって 1 時間後から全部の回で「upstream が全部含む = 安全に解ける」 と記録していたが、 書き換えはしなかった。"""
    root = repo_root(repo)
    if root is None:
        return {"verdict": "error", "applied": False, "code": "error", "reason": "git の repo でない"}
    gcd = _git_dir(root, common=True)
    if gcd is None:
        return {"repo": root.name, "verdict": "error", "applied": False, "code": "error", "reason": "git dir を解決できない"}
    lk = owner = None
    if held_owner:
        try:
            cur = (gcd / LOCK_NAME / "owner").read_text().strip()
        except OSError:
            cur = ""
        if cur != held_owner.strip():
            return {"repo": root.name, "verdict": "error", "applied": False, "code": "locked",
                    "reason": "呼び元が持つはずの同期の lock を確かめられない = 触らない"}
    else:
        lk, owner = _lock(gcd)
        if lk is None:
            return {"repo": root.name, "verdict": "error", "applied": False, "code": "locked",
                    "reason": f"同期の sweep か別の apply がこの repo を処理中 (lock: {owner or '?'})"}
    try:
        return _auto_locked(root, min_age_min)
    except Exception as exc:   # 呼び元 (同期) を止めない
        return {"repo": root.name, "verdict": "error", "applied": False, "code": "error",
                "reason": f"{type(exc).__name__}: {str(exc)[:120]}"}
    finally:
        if lk is not None:
            _unlock(lk, owner)


def _auto_locked(root: Path, min_age_min: int) -> dict:
    now = time.time()
    res = trial(root, now)
    out = dict(public(res), applied=False, mode="auto")

    def stop(code, reason):
        out.update(code=code, reason=reason)
        return out

    if not res.get("behind"):
        return stop("not-behind", "遅れていない")
    if res.get("ahead"):
        return stop("not-clean", "手元にだけ在る commit がある (通常の分岐は別の手順)")
    if _busy(root):
        return stop("not-clean", "merge / rebase の途中")
    gd = _git_dir(root)
    if gd is None or (gd / "index.lock").exists():
        return stop("locked", "index の lock がある = 別の git が動いている (触らない)")
    files = res.get("_files") or []
    if res["verdict"] not in ("clean", "none"):
        return stop("not-clean", one_line(res) or f"道具では解けない ({res['verdict']})")
    if not all(f.get("subsumed") for _, f in files):
        return stop("not-subsumed", "手元にだけ在る変更が残る file がある = 自動では解かない (持ち主に commit させるか手で --apply)")
    same, differ = untracked_copies(root)
    if differ:
        return stop("untracked-differs", f"upstream と中身の違う untracked の写しが {len(differ)} 件ある = 人が見る")
    if not files and not same:
        return stop("not-clean", "重なる未 commit も同じ中身の写しも無い")
    young = [rel for rel, f in files if f.get("tree_age_min", 0) < min_age_min]
    for rel in same:
        try:
            if now - (root / rel).stat().st_mtime < min_age_min * 60:
                young.append(rel)
        except OSError:
            young.append(rel)
    if young:
        return stop("young", f"{len(young)} つが {min_age_min} 分以内に書かれた = 持ち主が作業中かもしれない (待つ)")
    backup = {}
    for rel, f in files:
        p = root / rel
        cur = p.read_bytes()
        if cur != f["_tree"]:
            return stop("young", "判定の後に作業 tree の file が書き換わった = 持ち主が作業中 (触らない)")
        backup[rel] = (cur, stat.S_IMODE(p.stat().st_mode))
    for rel in same:
        p = root / rel
        backup[rel] = (p.read_bytes(), stat.S_IMODE(p.stat().st_mode))

    def restore():
        for rel, (data, mode) in backup.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            os.chmod(p, mode)

    rels = [rel for rel, _ in files]
    if rels and git(root, "checkout", "--", *rels)[0] != 0:
        restore()
        return stop("ff-failed", "交差した file を HEAD に戻せなかった = 控えから戻した (何も変わっていない)")
    for rel in same:
        (root / rel).unlink()
    if git(root, "merge", "--ff-only", "-q", "@{u}")[0] != 0:
        restore()
        return stop("ff-failed", "fast-forward が通らなかった = 控えから戻した (何も変わっていない)")
    bad = [rel for rel, f in files if (root / rel).read_bytes() != f["_merged"]]
    bad += [rel for rel in same if (root / rel).read_bytes() != backup[rel][0]]
    if bad:
        return stop("verify-failed", f"最新化したが、 {len(bad)} つの file が控えと合わない = 手で確かめる")
    parts = ([f"重なった未 commit {len(files)} file は upstream が全部含んでいた"] if files else []) + \
            ([f"upstream と同じ中身の untracked の写し {len(same)} 件を消した"] if same else [])
    out.update(applied=True, code="applied", reason="最新化した: " + "、 ".join(parts))
    return out


# ---------------- report ----------------

def report(days: int = 7, path: Path | None = None, now: float | None = None) -> str:
    path = path or log_path()
    now = now if now is not None else time.time()
    since = now - days * 86400
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(r, dict) and int(r.get("at", 0)) >= since:
                    rows.append(r)
    except OSError:
        return f"記録が無い ({path})"
    if not rows:
        return f"直近 {days} 日の記録は 0 行 ({path})"
    sit: dict[tuple, dict] = {}
    for r in rows:
        key = (r.get("host", "?"), r.get("repo", "?"), r.get("state") or r.get("verdict"))
        s = sit.setdefault(key, {"first": r["at"], "last": r["at"], "n": 0, "verdict": r.get("verdict"),
                                 "files": len(r.get("files") or []), "sub": 0, "applied": 0, "sources": set()})
        s["first"], s["last"], s["n"] = min(s["first"], r["at"]), max(s["last"], r["at"]), s["n"] + 1
        s["sub"] = max(s["sub"], sum(1 for f in r.get("files") or [] if f.get("subsumed")))
        s["applied"] += 1 if r.get("applied") else 0
        s["sources"].add(r.get("source") or r.get("mode") or "?")
    by = Counter(s["verdict"] for s in sit.values())
    lines = [f"intersect-sync の試走の記録 (直近 {days} 日、 {path}): 詰まり (機械 × repo × 状態) {len(sit)} 件を {len(rows)} 回観測",
             "  verdict ごと: " + " / ".join(f"{k} {v}" for k, v in by.most_common())]
    for (host, repo, _), s in sorted(sit.items(), key=lambda kv: kv[1]["first"]):
        dur = (s["last"] - s["first"]) / 3600
        lines.append(f"  - {time.strftime('%m/%d %H:%M', time.localtime(s['first']))} {host} {repo}: {s['verdict']}"
                     f" ({s['files']} file、 upstream が全部含む {s['sub']}、 {s['n']} 回・{dur:.1f} 時間見えた、"
                     f" 出どころ {'/'.join(sorted(s['sources']))}{'、 apply 済み' if s['applied'] else ''})")
    return "\n".join(lines)
