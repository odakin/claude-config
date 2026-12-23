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
落ちた git の残りの index.lock: auto は、 空で・INDEX_LOCK_DEAD_S より古く・開いている process が無く・その repo で git が動いていない
  lock だけを repo の外の退避の dir (stale_lock_dir) へ移してから続ける (dead_index_lock が確かめ、 どれかを調べられない時は触らない)。
  stage 済みの変更か、 upstream が含まない未 commit の変更が在る repo の lock には触らない。 実測: 作業 tree を書いている途中で殺された
  fast-forward が空の lock と書きかけの file (upstream と同じ中身、 path の順で先頭から) を残し、 lock が在る間は同期の道具が全部
  手を引くので、 人が気づくまで止まり続けた。 規約 = conventions/multi-session-coordination.md#stale-index-lock-blocks-clone。
git の止め方: 本 module が呼ぶ git は run_term で走らせる = 時間切れのときは終了の合図 (SIGTERM) が先、 数秒待って残って
  いれば殺す (部品 = stop_first.py)。 合図で止まった git は lock を自分で消す (実測: 即座に殺すと空の index.lock が残る)。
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
FF_TIMEOUT = 120                       # 作業 tree を書く fast-forward の制限 (読むだけの git より長く。 途中で止めると全部やり直しになる)
INDEX_LOCK_DEAD_S = 3600               # これより古い空の index.lock だけを「落ちた git の残り」 の候補にする (fleet heartbeat の点呼と同じ)
DEFAULT_STALE_LOCK_DIR = Path.home() / ".claude" / "state" / "stale-locks"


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


def _load_stop_first():
    """同じ dir の stop_first.run (subprocess.run と同じ呼び方で、 時間切れは終了の合図 SIGTERM が先)。 読めなければ None。"""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_stop_first", os.path.join(os.path.dirname(os.path.realpath(__file__)), "stop_first.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run
    except Exception:
        return None


_STOP_FIRST_RUN = _load_stop_first()


def run_term(cmd, timeout, **kw):
    """stop_first.run (同じ dir) を timeout を 2 つ目の引数に取る形で呼ぶ。 時間切れは先に終了の合図 (SIGTERM) を送り、
    stop_first.GRACE_S 秒待っても終わらなければ殺し、 subprocess.run と同じく TimeoutExpired を上げる。 呼び元 = 本 module の git()・
    git_rewrite_follow・fleet-heartbeat・個人層の digest。 部品を読めない古い checkout では subprocess.run (従来の止め方)。
    なぜ (実測): 作業 tree を書いている途中の git を即座に殺す (SIGKILL) と、 空の index.lock と書きかけの file が残り、 以後その clone の
    index を書く操作が全部止まる。 終了の合図で止まった git は lock を自分で消す (書きかけの file は残る = auto が同じ中身と確かめて消す)。"""
    if _STOP_FIRST_RUN is None:
        return subprocess.run(cmd, timeout=timeout, **kw)
    return _STOP_FIRST_RUN(cmd, timeout=timeout, **kw)


def git(repo, *args, check=False, binary=False, stdin=None, timeout=None):
    p = run_term(["git", "-C", str(repo), *args], timeout or GIT_TIMEOUT, capture_output=True, env=_env(), input=stdin)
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
    """machine-local の記録に 1 行足す (path・中身は書かない)。 失敗しても黙る。 重なる未 commit の無い回 (verdict = none) は書かないが、
    auto が止まった回・揃えた回は書く (遅れていないだけの回は除く)。 なぜ (実測): untracked の写しと index の lock だけで止まった
    repo は verdict が none のままで、 何日止まっても記録が 1 行も無かった。"""
    if res.get("verdict") == "none" and not (mode == "auto" and res.get("code") not in (None, "not-behind")):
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


# ---------------- 落ちた git の残りの index.lock (auto が退避する) ----------------

def stale_lock_dir() -> Path:
    v = os.environ.get("CLAUDE_STALE_LOCK_DIR")
    return Path(os.path.expanduser(v)) if v else DEFAULT_STALE_LOCK_DIR


def _lock_holders(lk: Path):
    """lk を開いている process の pid の list。 調べられない (lsof が無い・失敗) ときは None。"""
    try:
        p = subprocess.run(["lsof", "-t", "--", str(lk)], capture_output=True, text=True, errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode not in (0, 1):     # lsof の 1 = 開いている process が無い
        return None
    return [x for x in p.stdout.split() if x.isdigit()]


def _git_running_in(root: Path, gd: Path):
    """root の repo で動いている git の pid の list。 調べられないときは None。 見るのは、 名前が git の process のうち、 command 行に
    repo か git dir の path を持つものと、 作業 dir が repo か git dir の中のもの。"""
    try:
        p = subprocess.run(["pgrep", "-x", "git"], capture_output=True, text=True, errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode not in (0, 1):     # pgrep の 1 = 該当なし
        return None
    marks = {os.path.realpath(str(root)), os.path.realpath(str(gd)), str(root), str(gd)}

    def inside(path: str) -> bool:
        rp = os.path.realpath(path)
        return any(rp == m or rp.startswith(m.rstrip("/") + "/") for m in marks)

    found = []
    for pid in [x for x in p.stdout.split() if x.isdigit()]:
        try:
            a = subprocess.run(["ps", "-o", "args=", "-p", pid], capture_output=True, text=True, errors="replace", timeout=15)
            c = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"], capture_output=True, text=True,
                               errors="replace", timeout=15)
        except (OSError, subprocess.SubprocessError):
            return None
        if a.returncode != 0 or not a.stdout.strip():
            continue                   # 調べる間に終わった process
        if c.returncode not in (0, 1):
            return None
        cwd = next((ln[1:] for ln in c.stdout.splitlines() if ln.startswith("n")), "")
        toks = a.stdout.split()
        paths = [tk.split("=", 1)[-1] for tk in toks if tk.startswith("/") or tk.startswith("--git-dir=") or tk.startswith("--work-tree=")]
        paths += [toks[i + 1] for i, tk in enumerate(toks[:-1]) if tk == "-C"]     # 相対の -C は作業 dir から解く
        paths = [pp if os.path.isabs(pp) else os.path.join(cwd, pp) for pp in paths if os.path.isabs(pp) or cwd]
        if any(m in a.stdout for m in marks) or (cwd and inside(cwd)) or any(inside(pp) for pp in paths):
            found.append(pid)
    return found


def dead_index_lock(root: Path, gd: Path, now: float | None = None) -> tuple[int, str]:
    """index.lock が「落ちた git の残り」 と確かめられれば (lock の時刻, "")、 違えば (0, 理由)。 確かめる 4 つ = 空 (index を書き始める
    前に落ちた形。 書き終えた lock は空でない)・INDEX_LOCK_DEAD_S より古い・開いている process が無い・この repo で git が動いていない。
    どれかを調べられない (lsof・pgrep が無い) ときは違う側に倒す = 触らない。"""
    lk = gd / "index.lock"
    try:
        st = lk.lstat()
    except OSError:
        return 0, "lock を読めない"
    if not stat.S_ISREG(st.st_mode) or st.st_size != 0:
        return 0, "lock が空でない = index を書いている途中かもしれない"
    now = time.time() if now is None else now
    if now - st.st_mtime <= INDEX_LOCK_DEAD_S:
        return 0, "lock が新しい"
    holders = _lock_holders(lk)
    if holders is None:
        return 0, "lock を開いている process を調べられない"
    if holders:
        return 0, "lock を開いている process が在る"
    running = _git_running_in(root, gd)
    if running is None:
        return 0, "動いている git を調べられない"
    if running:
        return 0, "この repo で git が動いている"
    return int(st.st_mtime), ""


def _move_dead_lock(root: Path, gd: Path, mtime: int) -> str:
    """落ちた git の残りと確かめた index.lock を repo の外の退避の dir へ移す (消さない)。 移した先の file 名、 移せなければ ""。
    直前にもう一度、 同じ lock (空・同じ時刻) で、 開いている process も動いている git も無いことを確かめる。"""
    again, _ = dead_index_lock(root, gd)
    if again != mtime:
        return ""
    lk = gd / "index.lock"
    try:
        d = stale_lock_dir()
        d.mkdir(parents=True, exist_ok=True)
        base = f"{root.name}-index.lock.{time.strftime('%Y%m%dT%H%M%S', time.localtime(mtime))}"
        dest, n = d / base, 1
        while dest.exists():
            n += 1
            dest = d / f"{base}.{n}"
        try:
            os.rename(lk, dest)
        except OSError:
            # 別の volume には名前を付け替えられない。 空の file なので、 同じ時刻の空の file を退避の dir に作ってから元を外す
            dest.write_bytes(b"")
            os.utime(dest, (mtime, mtime))
            os.unlink(lk)
        return dest.name
    except OSError:
        return ""


# ---------------- auto (同期が呼ぶ。 2026-12-01 の owner の裁定) ----------------

def untracked_copies(root) -> tuple[list, list]:
    """upstream が足す file と同じ名前の untracked の file を (中身が upstream の版と同じ, 違う) に分ける。 比べるのは平文
    (git-crypt の file も復号して比べる)。 規約 = multi-session-coordination.md#origin-worktree-untracked-copy。
    止められた fast-forward の書きかけの末尾 (_killed_ff_tail) は、 中身が無いので同じ側に数える。"""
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
    if len(differ) == 1 and _killed_ff_tail(root, same, differ[0]):
        same.append(differ.pop())
    return same, differ


def _killed_ff_tail(root, same: list, rel: str) -> bool:
    """rel が、 止められた fast-forward の書きかけの末尾か。 git は path の順に file を作り、 作ってから中身を書くので、 その間に
    止まると 0 バイトの file が最後に 1 つ残る (実測: 120 回止めて 1 回。 数えなければ、 その clone の同期は人が消すまで止まる)。
    0 バイトで、 同じ中身の写しがほかに在り、 そのどれよりも path が後ろで、 最後の写しから 60 秒以内に作られたものだけ
    (空の file だけが在る・途中の path が空 = 人が置いたかもしれない = 数えない)。"""
    p = Path(root) / rel
    try:
        st = p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_size or not same or rel.encode() < max(x.encode() for x in same):
            return False
        return abs(st.st_mtime - max((Path(root) / x).stat().st_mtime for x in same)) <= 60
    except OSError:
        return False


def auto(repo, min_age_min: int = MIN_AGE_MIN, held_owner: str | None = None) -> dict:
    """同期 (session 開始の sweep・毎時の heartbeat) が呼ぶ自動の解き方。 解くのは安全と分かる形だけ:
    ① 交差した file がすべて clean で、 しかも upstream が手元の変更を全部含む (subsumed = 書き戻すと upstream の版と同じ)
    ② upstream が足す file と同じ名前の untracked の写しは、 中身が upstream の版と同じものだけ (違えば何もしない)
    ③ 交差した file・写しが min_age_min 分以上書かれていない (持ち主が作業中かもしれない)。
    満たせば、 交差した file を HEAD に戻し写しを消して fast-forward する (通らなければ控えから全部戻す)。 手元にだけ残る変更が無い
    形だけなので、 書き戻しで失うものは無い (手元だけの行が残る clean は自動では解かず、 手の --apply に残す)。
    held_owner = 呼び元 (sweep) が既に持っている lock の owner の文字列。 渡すと lock を取り直さず、 owner が一致する時だけ進む。
    戻り値 = public な結果 + applied + code (applied / not-behind / not-clean / not-subsumed / untracked-differs / young /
    locked / ff-failed / verify-failed / error) + reason。 落ちた git の残りと確かめた index.lock を退避した回は lock_moved (lock の時刻)。
    index.lock が在るとき: dead_index_lock が「落ちた git の残り」 と確かめた lock だけ、 上の ①〜③ を全部みたし、 stage 済みの変更も
    upstream が含まない未 commit の変更も無い時に、 書く直前に repo の外へ移す (遅れているだけで ①② に当たる file が無い repo も
    lock を移して fast-forward する)。 それ以外の lock は locked で止まる (人が見る)。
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
    if gd is None:
        return stop("locked", "git dir を解決できない = 触らない")
    lock_at = 0
    if (gd / "index.lock").exists():
        lock_at, why = dead_index_lock(root, gd, now)
        if not lock_at:
            return stop("locked", f"index の lock がある = 別の git が動いているかもしれない (触らない。 {why})")
        out["index_lock_since"] = lock_at
    files = res.get("_files") or []
    if res["verdict"] not in ("clean", "none"):
        return stop("not-clean", one_line(res) or f"道具では解けない ({res['verdict']})")
    if not all(f.get("subsumed") for _, f in files):
        return stop("not-subsumed", "手元にだけ在る変更が残る file がある = 自動では解かない (持ち主に commit させるか手で --apply)")
    same, differ = untracked_copies(root)
    out["untracked_same"], out["untracked_differ"] = len(same), len(differ)
    if differ:
        return stop("untracked-differs", f"upstream と中身の違う untracked の写しが {len(differ)} 件ある = 人が見る")
    if lock_at:
        # 落ちた git の残りに見える lock でも、 誰かの作業 (stage 済み・upstream が含まない未 commit) が在る repo では触らない
        if git(root, "diff", "--cached", "--quiet")[0] != 0:
            return stop("locked", "index の lock は落ちた git の残りに見えるが、 stage 済みの変更が在る = 人が見る")
        _, wt = git(root, "diff", "--name-only", "-z")
        if set(_z(wt)) - {rel for rel, _ in files}:
            return stop("locked", "index の lock は落ちた git の残りに見えるが、 upstream が含まない未 commit の変更が在る = 人が見る")
    if not files and not same and not lock_at:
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

    moved = ""
    if lock_at:
        moved = _move_dead_lock(root, gd, lock_at)
        if not moved:
            return stop("locked", "落ちた git の残りに見える index.lock を退避できなかった = 触らない")
        out["lock_moved"] = lock_at
        moved = (f"落ちた git が残した空の index.lock ({time.strftime('%m/%d %H:%M', time.localtime(lock_at))}) を repo の外へ移した"
                 f" ({stale_lock_dir()}/{moved})")
    rels = [rel for rel, _ in files]
    if rels and git(root, "checkout", "--", *rels)[0] != 0:
        restore()
        return stop("ff-failed", "交差した file を HEAD に戻せなかった = 控えから戻した (何も変わっていない)" + (f"。 {moved}" if moved else ""))
    for rel in same:
        (root / rel).unlink()
    try:
        ff_ok = git(root, "merge", "--ff-only", "-q", "@{u}", timeout=FF_TIMEOUT)[0] == 0
    except subprocess.TimeoutExpired:
        ff_ok = False                  # 終了の合図で止めた = lock は残らない。 書きかけの file は次の回が同じ中身と確かめて消す
    if not ff_ok:
        restore()
        return stop("ff-failed", "fast-forward が通らなかった = 控えから戻した (何も変わっていない)" + (f"。 {moved}" if moved else ""))
    bad = [rel for rel, f in files if (root / rel).read_bytes() != f["_merged"]]
    bad += [rel for rel in same if (root / rel).read_bytes() != _blob(root, "HEAD", rel)]
    if bad:
        return stop("verify-failed", f"最新化したが、 {len(bad)} つの file が控えと合わない = 手で確かめる")
    parts = ([moved] if moved else []) + \
            ([f"重なった未 commit {len(files)} file は upstream が全部含んでいた"] if files else []) + \
            ([f"upstream と同じ中身の untracked の写し {len(same)} 件を消した"
              + ("(うち 1 件は書きかけの 0 バイト)" if any(not backup[r][0] and _blob(root, "HEAD", r) for r in same) else "")]
             if same else [])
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
        label = r.get("verdict")
        if label == "none" and r.get("code"):
            label = f"none/{r['code']}"   # 重なりの無い回の auto の結果 (locked・young・applied ほか)
        key = (r.get("host", "?"), r.get("repo", "?"), r.get("state") or label)
        s = sit.setdefault(key, {"first": r["at"], "last": r["at"], "n": 0, "verdict": label,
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
