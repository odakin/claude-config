#!/usr/bin/env python3
"""Exercise the Codex completion gate on isolated Git data.

ReceiptTests runs on state written before the gate recorded tool calls (the whole-repository comparison and the
retired owner acknowledgement, kept for states that still carry it). AttributionTests runs the current gate:
only paths this thread wrote and its own commits are counted."""
from __future__ import annotations

import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("session_touch", Path(__file__).with_name("session_touch.py"))
assert spec is not None and spec.loader is not None
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
TRACK = gate.track


@unittest.skipIf(gate.fcntl is None, "receipt storage requires file locking")
class ReceiptTests(unittest.TestCase):
    LEGACY = True

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "repo"
        self.remote = self.root / "origin.git"
        self.repo.mkdir()
        environment = patch.dict(os.environ, {
            "CODEX_SESSION_TOUCH_STATE_DIR": str(self.root / "state"),
            "GIT_AUTHOR_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            "CODEX_SESSION_TOUCH_ROLLOUT_DIRS": str(self.root / "rollouts"),
            "CODEX_SESSION_TOUCH_TRANSCRIPT_DIRS": str(self.root / "transcripts"),
            "STALE_WORKTREE_LEDGER": str(self.root / "stale-ledger.json"),
        })
        environment.start()
        self.addCleanup(environment.stop)
        if self.LEGACY:
            for name in ("review", "acknowledge"):
                patcher = patch.object(gate, name, getattr(gate, "_legacy_" + name))
                patcher.start()
                self.addCleanup(patcher.stop)
        self.git("init", "-q", "-b", "main")
        for path in ("foreign a", "foreign-b", "ours"):
            (self.repo / path).write_text("base\n")
        self.git("add", "--", "foreign a", "foreign-b", "ours")
        self.git("commit", "-qm", "base")
        self.event = {"cwd": str(self.repo), "session_id": "fixture"}
        self.state = gate.state_path(self.event)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.repo), *args],
                              capture_output=True, text=True, check=True).stdout

    def call(self, fn, **event):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = fn({**self.event, **event})
        if fn is TRACK and self.LEGACY:
            self.strip_calls()
        return code, json.loads(out.getvalue()) if out.getvalue() else {}

    def strip_calls(self):
        """Make the state look written by a hook that did not record tool calls (the legacy comparison)."""
        for path in (self.root / "state").glob("*.json"):
            data = json.loads(path.read_text())
            if any(data.pop(key, None) is not None for key in ("calls", "open_call", "open_ended_from")):
                path.write_text(json.dumps(data, sort_keys=True))

    def track(self, command="git status", tool="Bash"):
        self.call(gate.track, tool_name=tool, hook_event_name="PreToolUse",
                  tool_input={"command": command})

    def fixture(self):
        (self.repo / "foreign a").write_text("other a\n")
        (self.repo / "foreign-b").write_text("other b\n")
        self.track()
        self.git("restore", "--", "foreign-b")

    def review(self, expected=("foreign a",)):
        code, body = self.call(gate.review)
        self.assertEqual(code, 0, body)
        self.assertEqual(tuple(body["paths"]), expected)
        return body["owner_prompt"]

    def acknowledge(self, prompt=None, **kwargs):
        event = {"hook_event_name": "UserPromptSubmit", "prompt": prompt or self.review(), **kwargs}
        _, body = self.call(gate.acknowledge, **event)
        return body.get("hookSpecificOutput", {}).get("additionalContext", "")

    def approved(self):
        self.fixture()
        self.assertIn("Recorded", self.acknowledge())

    def nudge(self):
        return self.call(gate.nudge, hook_event_name="Stop")[1]

    def blocked(self, message):
        result = self.nudge()
        self.assertEqual(result.get("decision"), "block", result)
        self.assertIn(message, result["reason"])
        return result["reason"]

    def bare_remote(self):
        self.git("init", "--bare", "-q", "-b", "main", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-qu", "origin", "main")

    def secondary_checkout(self):
        self.bare_remote()
        work = self.root / "work"
        publisher = self.root / "publisher"
        self.git("init", "-q", "-b", "main", str(work))
        self.git("commit", "-qm", "work", "--allow-empty", cwd=work)
        self.git("clone", "-q", str(self.remote), str(publisher))
        middle = self.advance_checkout(publisher, "middle")
        self.advance_checkout(publisher, "tip")
        self.git("push", "-q", cwd=publisher)
        self.git("fetch", "-q")
        self.event["cwd"] = str(work)
        return publisher, middle

    def advance_checkout(self, checkout, title):
        (checkout / "ours").write_text(title + "\n")
        self.git("commit", "-qm", title, "--", "ours", cwd=checkout)
        return self.git("rev-parse", "HEAD", cwd=checkout).strip()

    def cli_hook(self, action, **event):
        result = subprocess.run(
            [sys.executable, "-B", str(Path(gate.__file__)), action],
            input=json.dumps({**self.event, **event}),
            capture_output=True, text=True, check=True,
        )
        if action == "track" and self.LEGACY:
            self.strip_calls()
        return json.loads(result.stdout) if result.stdout else {}

    def inspect_secondary(self):
        self.track(f"git -C {self.repo} status --short --branch")

    def test_exact_ack_repeats_read_only_with_no_remote(self):
        self.fixture()
        self.blocked("1 unacknowledged current path(s)")
        prompt = self.review()
        self.assertEqual(self.acknowledge(prompt, hook_event_name="PreToolUse"), "")
        self.assertEqual(self.nudge(), {})
        self.assertIn("dirty", gate.repo_issues(self.repo, gate.load_state(self.state)["repos"][str(self.repo)], "fixture")[0])
        self.assertIn("Recorded", self.acknowledge(prompt))
        self.assertEqual(self.nudge(), {})
        self.track("git status --short && git diff --stat")
        self.assertEqual(self.nudge(), {})
        self.assertTrue(self.state.exists())

    def test_same_porcelain_worktree_and_replay(self):
        self.approved()
        prior = self.git("status", "--porcelain=v1")
        (self.repo / "foreign a").write_text("changed\n")
        self.assertEqual(prior, self.git("status", "--porcelain=v1"))
        self.blocked("dirty")
        (self.repo / "foreign a").write_text("other a\n")
        self.assertEqual(self.nudge(), {})
        entry = gate.load_state(self.state)["repos"][str(self.repo)]
        self.assertIn("dirty", gate.repo_issues(self.repo, entry, "fixture")[0])

    def test_same_porcelain_index(self):
        self.fixture()
        self.git("add", "--", "foreign a")
        self.assertIn("Recorded", self.acknowledge())
        prior = self.git("status", "--porcelain=v1")
        (self.repo / "foreign a").write_text("changed staged bytes\n")
        self.git("add", "--", "foreign a")
        self.assertEqual(prior, self.git("status", "--porcelain=v1"))
        self.blocked("dirty")

    def test_worktree_change_before_acceptance(self):
        self.fixture()
        prompt = self.review()
        (self.repo / "foreign a").write_text("changed before approval\n")
        self.assertIn("No exception", self.acknowledge(prompt))
        self.blocked("dirty")

    def test_own_changes_mixed_with_foreign(self):
        self.approved()
        self.track("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch")
        (self.repo / "ours").write_text("owned\n")
        self.blocked("1 unacknowledged current path(s)")
        self.assertIn("Recorded", self.acknowledge())
        self.assertEqual(self.nudge(), {})
        entry = gate.load_state(self.state)["repos"][str(self.repo)]
        self.assertIn("1 unacknowledged current path(s)", gate.repo_issues(self.repo, entry, "fixture")[0])

    def test_same_porcelain_own_edit_of_preexisting_path(self):
        (self.repo / "foreign a").write_text("other a\n")
        self.track("*** Begin Patch\n*** Update File: foreign a\n*** End Patch", "apply_patch")
        prior = self.git("status", "--porcelain=v1")
        (self.repo / "foreign a").write_text("now ours\n")
        self.assertEqual(prior, self.git("status", "--porcelain=v1"))
        self.blocked("dirty")
        self.assertEqual(self.call(gate.review)[0], 2)

    def test_new_path_and_untracked_shell(self):
        self.approved()
        (self.repo / "unseen").write_text("new\n")
        self.blocked("1 unacknowledged current path(s)")
        (self.repo / "unseen").unlink()
        self.track("git status & touch other-file")
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").write_text("residual change after ambiguous shell\n")
        self.blocked("dirty")

    def test_ambiguous_write_outside_repository(self):
        self.approved()
        self.call(gate.track, cwd=str(self.root), tool_name="Bash",
                  hook_event_name="PreToolUse", tool_input={"command": "python3 writes.py"})
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").write_text("residual change from elsewhere\n")
        self.blocked("dirty")

    def test_deleted_path_and_mode_change(self):
        self.approved()
        (self.repo / "foreign a").chmod(0o755)
        self.blocked("dirty")
        (self.repo / "foreign a").unlink()
        self.assertIn("Recorded", self.acknowledge())
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").write_text("present again\n")
        self.blocked("dirty")

    def test_branch_and_wrong_session(self):
        self.fixture()
        prompt = self.review()
        self.assertIn("No exception", self.acknowledge(prompt, session_id="different"))
        self.assertIn("Recorded", self.acknowledge(prompt))
        self.git("switch", "-qc", "other")
        self.blocked("dirty")

    def test_malformed_missing_and_raced_state(self):
        self.approved()
        state = gate.load_state(self.state)
        state["repos"][str(self.repo)]["receipt"] = {"digest": "malformed"}
        gate.save_state(self.state, state)
        self.blocked("dirty")
        self.assertIn("Recorded", self.acknowledge())
        state = gate.load_state(self.state)
        state["repos"][str(self.repo)].pop("receipt")
        gate.save_state(self.state, state)
        self.blocked("dirty")
        self.assertIn("Recorded", self.acknowledge())
        original = gate.status_output
        outputs = 0
        def racing(root):
            nonlocal outputs
            outputs += 1
            if outputs == 2:
                (self.repo / "foreign a").write_text("changed while snapshot was taken\n")
            return original(root)
        with patch.object(gate, "status_output", side_effect=racing):
            self.blocked("dirty")
        self.state.write_text("{bad JSON")
        self.blocked("state could not be read")

    def test_remote_ahead_split_behind_and_read_failure(self):
        self.bare_remote()
        self.approved()
        self.assertEqual(self.nudge(), {})
        self.track("git commit -m own -- ours")
        (self.repo / "ours").write_text("own published candidate\n")
        self.git("commit", "-qm", "own", "--", "ours")
        reason = self.blocked("ahead=1, behind=0")
        self.assertIn("commit and push were split", reason)
        self.git("push", "-q")
        self.assertIn("Recorded", self.acknowledge())
        self.assertEqual(self.nudge(), {})
        clone = self.root / "other"
        self.git("clone", "-q", str(self.remote), str(clone))
        (clone / "ours").write_text("remote progress\n")
        self.git("commit", "-qam", "other", cwd=clone)
        self.git("push", "-q", cwd=clone)
        self.git("fetch", "-q")
        reason = self.blocked("behind=1")
        self.assertNotIn("dirty (", reason)
        self.git("remote", "set-url", "origin", str(self.root / "gone"))
        self.blocked("live remote head could not be verified")

    def test_remote_list_failure_is_not_no_remote(self):
        self.approved()
        original = gate.run_git
        def unavailable(root, *args, **kwargs):
            return None if args == ("remote",) else original(root, *args, **kwargs)
        with patch.object(gate, "run_git", side_effect=unavailable):
            self.blocked("configured remotes could not be read")

    def test_worktree_replacement_invalidates_identity(self):
        self.approved()
        original_dir = self.repo / ".git"
        old_dir = self.root / "old-git-dir"
        original_dir.rename(old_dir)
        shutil.copytree(old_dir, original_dir)
        self.blocked("dirty")

    def test_local_change_during_remote_check(self):
        self.bare_remote()
        self.approved()
        original = gate.live_remote_head
        def racing(*args):
            answer = original(*args)
            (self.repo / "foreign a").write_text("changed during remote lookup\n")
            return answer
        with patch.object(gate, "live_remote_head", side_effect=racing):
            self.blocked("state changed during verification")
        (self.repo / "foreign a").write_text("other a\n")
        self.blocked("dirty")

    def test_only_changed_path_loses_acknowledgement(self):
        self.fixture()
        (self.repo / "foreign-b").write_text("different other work\n")
        prompt = self.review(expected=("foreign a", "foreign-b"))
        self.assertIn("Recorded", self.acknowledge(prompt))
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign-b").write_text("later content\n")
        self.blocked("1 unacknowledged current path(s)")

    def test_legacy_equal_porcelain_with_unreadable_snapshot_stays_loud(self):
        self.fixture()
        prior = {"head": self.git("rev-parse", "HEAD").strip(),
                 "status_hash": hashlib.sha256(self.git("status", "--porcelain=v1").encode()).hexdigest(),
                 "dirty_count": 1}
        gate.save_state(self.state, {"version": 1, "repos": {str(self.repo): {"baseline": prior}}})
        with patch.object(gate, "file_snapshot", side_effect=OSError("unavailable")):
            self.blocked("exact dirty state could not be read")
            self.assertEqual(self.call(gate.review)[0], 2)

    def test_legacy_baseline_requires_explicit_receipt(self):
        self.fixture()
        entry = gate.load_state(self.state)["repos"][str(self.repo)]
        prior = {"head": self.git("rev-parse", "HEAD").strip(),
                 "status_hash": hashlib.sha256(b"").hexdigest(), "dirty_count": 0}
        entry.clear()
        entry["baseline"] = prior
        gate.save_state(self.state, {"version": 1, "repos": {str(self.repo): entry}})
        self.blocked("dirty")
        code, body = self.call(gate.review)
        self.assertEqual(code, 0)
        self.assertTrue(body["tracking_incomplete"])
        self.assertIn("Recorded", self.acknowledge(body["owner_prompt"]))
        self.assertEqual(self.nudge(), {})
        self.assertEqual(gate.load_state(self.state)["repos"][str(self.repo)]["baseline"], prior)
        (self.repo / "foreign a").write_text("new current data\n")
        self.blocked("dirty")


    def test_notice_read_only_unknown_tools_and_replayed_stop(self):
        self.fixture()
        baseline = gate.load_state(self.state)["repos"][str(self.repo)]["baseline"]
        self.blocked("dirty")
        for active, run in ((True, "same"), (False, "same"), (False, "new")):
            self.track("git status --short && git diff --stat")
            self.track("python3 - <<'PY'\nprint('read-only report')\nPY")
            self.assertEqual(self.call(gate.nudge, hook_event_name="Stop",
                                      stop_hook_active=active, hook_run_id=run)[1], {})
        state = gate.load_state(self.state)
        entry = state["repos"][str(self.repo)]
        self.assertEqual(entry["baseline"], baseline)
        self.assertNotIn("receipt", entry)
        self.assertTrue(entry["unknown_write"])
        self.assertIn("dirty", gate.repo_issues(self.repo, entry, "fixture")[0])
        self.assertIn("last_dirty_notice", state)

    def test_notice_same_path_updates_stay_quiet_and_path_set_changes_warn(self):
        self.fixture()
        self.blocked("dirty")
        old_porcelain = self.git("status", "--porcelain=v1")
        (self.repo / "foreign a").write_text("new same-status bytes\n")
        self.assertEqual(self.git("status", "--porcelain=v1"), old_porcelain)
        self.assertEqual(self.nudge(), {})
        self.git("add", "--", "foreign a")
        self.assertEqual(self.nudge(), {})
        old_porcelain = self.git("status", "--porcelain=v1")
        (self.repo / "foreign a").write_text("new staged bytes\n")
        self.git("add", "--", "foreign a")
        self.assertEqual(self.git("status", "--porcelain=v1"), old_porcelain)
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").chmod(0o755)
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").unlink()
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").write_text("new staged bytes\n")
        self.assertEqual(self.nudge(), {})
        (self.repo / "new-path").write_text("new\n")
        self.blocked("2 unacknowledged")
        (self.repo / "new-path").unlink()
        self.blocked("1 unacknowledged")

    def test_notice_own_dirty_publication_refused_same_path_writes_stay_quiet(self):
        self.track("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch")
        (self.repo / "ours").write_text("authorized task work awaiting publication permission\n")
        self.blocked("dirty")
        self.track("git status --short && git diff --stat")
        self.track("python3 - <<'PY'\nprint('read-only publication status')\nPY")
        self.assertEqual(self.nudge(), {})
        self.assertEqual(self.call(gate.nudge, hook_event_name="Stop", stop_hook_active=True)[1], {})
        baseline = gate.load_state(self.state)["repos"][str(self.repo)]["baseline"]
        for command, tool in (("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch"),
                              ("git add -- ours", "Bash"), ("git commit -m retry -- ours", "Bash")):
            self.track(command, tool)
            self.assertEqual(self.nudge(), {})
        entry = gate.load_state(self.state)["repos"][str(self.repo)]
        self.assertEqual(entry["baseline"], baseline)
        self.assertNotIn("receipt", entry)
        self.assertNotIn("notice_write_generation", entry)

    def test_notice_unattributed_patch_same_paths_stay_quiet(self):
        self.fixture()
        self.blocked("dirty")
        for phase in ("PreToolUse", "PostToolUse", "PreToolUse"):
            self.call(gate.track, tool_name="apply_patch", hook_event_name=phase,
                      tool_input={"command": "unrecognized patch target"})
            self.assertEqual(self.nudge(), {})
        self.assertNotIn("notice_write_generation", gate.load_state(self.state)["repos"][str(self.repo)])

    def test_notice_three_paths_tex_pdf_updates_and_same_path_writes_stay_quiet(self):
        names = ("paper.tex", "preview.pdf", "notes.txt")
        for name in names:
            (self.repo / name).write_text("base fixture bytes\n")
        self.git("add", "--", *names)
        self.git("commit", "-qm", "three-path fixture")
        self.bare_remote()
        for known in (False, True):
            self.git("restore", "--", *names)
            (self.repo / "new-path").unlink(missing_ok=True)
            self.event["session_id"] = "three-path-" + str(known)
            self.state = gate.state_path(self.event)
            with self.subTest(known_writer=known):
                patch_text = "*** Begin Patch\n" + "".join("*** Update File: " + p + "\n" for p in names) + "*** End Patch"
                self.track(patch_text if known else "git status", "apply_patch" if known else "Bash")
                for name in names:
                    (self.repo / name).write_text("unresolved fixture bytes\n")
                self.blocked("3 unacknowledged")
                porcelain = self.git("status", "--porcelain=v1")
                for name in names[:2]:
                    (self.repo / name).write_text("new content, same unresolved file\n")
                self.assertEqual(self.git("status", "--porcelain=v1"), porcelain)
                self.track("git status --short")
                self.assertEqual(self.nudge(), {})
                self.track(patch_text, "apply_patch")
                self.assertEqual(self.nudge(), {})
                entry = gate.load_state(self.state)["repos"][str(self.repo)]
                self.assertIn("3 unacknowledged", gate.repo_issues(self.repo, entry, self.event["session_id"])[0])
                (self.repo / "new-path").write_text("additional unresolved path\n")
                self.blocked("4 unacknowledged")
                (self.repo / "new-path").unlink()
                self.blocked("3 unacknowledged")
                for commit in range(2):
                    self.git("commit", "--allow-empty", "-qm", f"new fixture head {commit}")
                    self.git("push", "-q")
                    self.assertEqual(self.nudge(), {})
                with patch.object(gate, "live_remote_head", return_value=(None, "unavailable")):
                    for _ in range(2):
                        self.blocked("live remote head could not be verified")

    def test_parallel_dirt_notice_survives_clean_stop(self):
        self.bare_remote()
        paths = ("foreign a", "foreign-b", "ours")
        for owned in (False, True):
            with self.subTest(owned=owned):
                self.event["session_id"] = "clean-stop-" + str(owned)
                self.state = gate.state_path(self.event)
                self.track()
                for name in paths:
                    (self.repo / name).write_text(f"first parallel change {owned}\n")
                self.blocked("3 unacknowledged")
                self.git("commit", "-qam", "first parallel commit")
                self.git("push", "-q")
                self.assertEqual(self.nudge(), {})
                self.assertEqual(gate.load_state(self.state)["repos"], {})
                self.assertEqual(self.nudge(), {})

                if owned:
                    self.track("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch")
                else:
                    self.track()
                for name in paths:
                    (self.repo / name).write_text("second parallel change\n")
                if owned:
                    self.blocked("3 unacknowledged")
                else:
                    self.assertEqual(self.nudge(), {})
                    self.track("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch")
                    (self.repo / "ours").write_text("this session now writes the same file\n")
                    self.blocked("3 unacknowledged")
                (self.repo / "new-path").write_text("new unresolved change\n")
                self.blocked("4 unacknowledged")
                (self.repo / "new-path").unlink()
                self.git("restore", "--", *paths)

    def test_notice_git_inspection_forms_do_not_rearm(self):
        self.track("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch")
        (self.repo / "ours").write_text("owned dirty state\n")
        self.blocked("dirty")
        for command in ("git branch -a", "git remote show origin", "git stash list",
                        "git apply --check candidate.patch", "git add --dry-run -- ours"):
            with self.subTest(command=command):
                self.track(command)
                self.assertEqual(self.nudge(), {})

    def test_notice_receipt_missing_scope_keys_stays_loud(self):
        self.approved()
        original = gate.load_state(self.state)
        for field in ("session", "worktree", "epoch", "day"):
            with self.subTest(field=field):
                state = json.loads(json.dumps(original))
                receipt = state["repos"][str(self.repo)]["receipt"]
                receipt["manifest"].pop(field)
                receipt["digest"] = gate.digest(receipt["manifest"])
                gate.save_state(self.state, state)
                for _ in range(2):
                    self.blocked("dirty")

    def test_notice_receipt_nul_scope_after_three_paths_report_stays_loud(self):
        self.track()
        for name in ("foreign a", "foreign-b", "ours"):
            (self.repo / name).write_text("unresolved fixture bytes\n")
        self.blocked("3 unacknowledged")
        original = gate.load_state(self.state)
        entry = original["repos"][str(self.repo)]
        reviewed = gate.receipt_manifest("fixture", self.repo, entry,
                                        gate.repo_signature(self.repo, with_identity=True))
        for field in ("session", 0, 3, 6):
            with self.subTest(scope_field=field):
                state = json.loads(json.dumps(original))
                manifest = json.loads(json.dumps(reviewed))
                if field == "session":
                    manifest["session"] = "\x00"
                else:
                    manifest["worktree"][field] += "\x00"
                state["repos"][str(self.repo)]["receipt"] = {
                    "manifest": manifest, "digest": gate.digest(manifest), "invalidated": []}
                gate.save_state(self.state, state)
                for _ in range(2):
                    self.blocked("3 unacknowledged")
                current = gate.load_state(self.state)["repos"][str(self.repo)]
                self.assertEqual(current["baseline"], entry["baseline"])
                self.assertEqual(current["receipt"]["manifest"], manifest)
                self.assertEqual(gate.acknowledged_paths("fixture", self.repo, current,
                                                       gate.repo_signature(self.repo, with_identity=True)), set())

    def test_notice_receipt_nul_path_stays_loud_without_repair(self):
        self.fixture()
        state = gate.load_state(self.state)
        entry = state["repos"][str(self.repo)]
        manifest = gate.receipt_manifest("fixture", self.repo, entry,
                                         gate.repo_signature(self.repo, with_identity=True))
        manifest["paths"] = {"bad\x00name": next(iter(manifest["paths"].values()))}
        entry["receipt"] = {"manifest": manifest, "digest": gate.digest(manifest), "invalidated": []}
        gate.save_state(self.state, state)
        for _ in range(3):
            self.blocked("dirty")
        entry = gate.load_state(self.state)["repos"][str(self.repo)]
        self.assertEqual(entry["receipt"]["manifest"], manifest)
        self.assertEqual(gate.acknowledged_paths("fixture", self.repo, entry,
                                               gate.repo_signature(self.repo, with_identity=True)), set())

    def test_notice_baseline_nul_path_stays_loud_without_repair(self):
        self.fixture()
        state = gate.load_state(self.state)
        baseline = state["repos"][str(self.repo)]["baseline"]
        baseline["paths"]["bad\x00name"] = baseline["paths"].pop("foreign a")
        gate.save_state(self.state, state)
        for _ in range(3):
            self.blocked("dirty")
        self.assertEqual(gate.load_state(self.state)["repos"][str(self.repo)]["baseline"], baseline)

    def test_notice_receipt_invalid_day_stays_loud(self):
        self.approved()
        original = gate.load_state(self.state)
        for day in (None, 42, [], {}, "2026-02-30", "not-a-date"):
            with self.subTest(day=day):
                state = json.loads(json.dumps(original))
                receipt = state["repos"][str(self.repo)]["receipt"]
                receipt["manifest"]["day"] = day
                receipt["digest"] = gate.digest(receipt["manifest"])
                gate.save_state(self.state, state)
                for _ in range(2):
                    self.blocked("dirty")

    def test_notice_invalid_baseline_stays_loud_without_repair(self):
        self.fixture()
        original = gate.load_state(self.state)
        baseline = original["repos"][str(self.repo)]["baseline"]
        variants = ({}, {**baseline, "head": None}, {**baseline, "status_hash": 4},
                    {**baseline, "dirty_count": False}, {**baseline, "paths": None})
        for invalid in variants:
            with self.subTest(baseline=invalid):
                state = json.loads(json.dumps(original))
                state["repos"][str(self.repo)]["baseline"] = invalid
                gate.save_state(self.state, state)
                for _ in range(2):
                    self.blocked("dirty")
                self.assertEqual(gate.load_state(self.state)["repos"][str(self.repo)]["baseline"], invalid)

    def test_notice_scope_branch_day_session_and_worktree(self):
        self.fixture()
        self.blocked("dirty")
        self.assertEqual(self.nudge(), {})
        self.git("switch", "-qc", "other")
        self.blocked("dirty")
        self.assertEqual(self.nudge(), {})
        original_datetime = datetime.datetime
        class Tomorrow(original_datetime):
            @classmethod
            def now(cls, tz=None):
                return original_datetime.now(tz) + datetime.timedelta(days=1)
        with patch.object(gate.datetime, "datetime", Tomorrow):
            self.blocked("dirty")
            self.assertEqual(self.nudge(), {})
        self.blocked("dirty")
        self.assertEqual(self.nudge(), {})
        # A copied notice is still bound to its native session, even if state
        # restoration or a legacy migration copied the enclosing tracker.
        state = gate.load_state(self.state)
        other_event = {**self.event, "session_id": "different"}
        gate.save_state(gate.state_path(other_event), state)
        self.assertEqual(self.call(gate.nudge, **other_event, hook_event_name="Stop")[1].get("decision"), "block")
        gitdir = self.repo / ".git"
        saved_gitdir = self.root / "saved-gitdir"
        gitdir.rename(saved_gitdir)
        shutil.copytree(saved_gitdir, gitdir)
        self.blocked("dirty")

    def test_shared_checkout_dirty_count_does_not_assign_ownership(self):
        self.bare_remote()
        (self.repo / "foreign a").write_text("preserved owner edit\n")
        self.track("python3 synthetic_read.py")
        for n in range(45):
            (self.repo / f"worker-note-{n:02}.md").write_text("candidate\n")
        (self.repo / "foreign-b").write_text("held publication\n")
        self.track("*** Begin Patch\n*** Update File: ours\n*** End Patch", "apply_patch")
        (self.repo / "ours").write_text("task edit\n")
        reason = self.blocked("48 unacknowledged")
        self.assertIn("tracked write attempts: 1 path(s)", reason)
        self.assertIn("ownership of the rest unverified", reason)
        code, body = self.call(gate.review)
        self.assertEqual(code, 0)
        self.assertNotIn("ours", body["paths"])
        self.assertTrue(body["tracking_incomplete"])
        self.assertEqual(self.nudge(), {})

    def test_same_repo_publication_issue_does_not_repeat_dirty_detail(self):
        self.bare_remote()
        self.fixture()
        self.blocked("dirty")
        (self.repo / "ours").write_text("local committed progress\n")
        self.git("commit", "-qm", "ours", "--", "ours")
        self.assertIn("dirty (", self.blocked("ahead=1"))
        self.assertNotIn("dirty (", self.blocked("ahead=1"))
        self.git("push", "-q")
        self.blocked("dirty")
        self.assertEqual(self.nudge(), {})
        with patch.object(gate, "live_remote_head", return_value=(None, "unavailable")):
            self.assertIn("dirty (", self.blocked("live remote head could not be verified"))
            self.assertNotIn("dirty (", self.blocked("live remote head could not be verified"))
            (self.repo / "new-path").write_text("new unresolved work\n")
            self.blocked("2 unacknowledged")
            self.assertNotIn("dirty (", self.blocked("live remote head could not be verified"))

    def test_notice_live_remote_rechecked_and_ahead_behind_stay_loud(self):
        self.bare_remote()
        self.fixture()
        original = gate.live_remote_head
        with patch.object(gate, "live_remote_head", wraps=original) as live:
            self.blocked("dirty")
            self.assertEqual(self.nudge(), {})
            self.assertEqual(live.call_count, 2)
        (self.repo / "ours").write_text("local committed progress\n")
        self.git("commit", "-qm", "ours", "--", "ours")
        for _ in range(2):
            self.blocked("ahead=1")
        self.git("push", "-q")
        self.blocked("dirty")
        self.assertEqual(self.nudge(), {})
        clone = self.root / "remote-writer"
        self.git("clone", "-q", str(self.remote), str(clone))
        (clone / "ours").write_text("remote progress\n")
        self.git("commit", "-qam", "remote", cwd=clone)
        self.git("push", "-q", cwd=clone)
        self.git("fetch", "-q")
        for _ in range(2):
            self.blocked("behind=1")
        with patch.object(gate, "live_remote_head", return_value=(None, "unavailable")):
            for _ in range(2):
                self.blocked("live remote head could not be verified")

    def test_clean_gitlink_mismatch_and_unrelated_dirt_are_independent(self):
        child = self.root / "child"
        child.mkdir()
        self.git("init", "-qb", "main", cwd=child)
        self.git("commit", "--allow-empty", "-qm", "child base", cwd=child)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(child), "sub")
        self.git("commit", "-qam", "record submodule")
        nested = self.repo / "sub"
        self.git("commit", "--allow-empty", "-qm", "local submodule checkout", cwd=nested)
        second = self.root / "second"
        self.git("clone", "-q", str(self.repo), str(second))
        self.git("remote", "remove", "origin", cwd=second)
        self.track(f"git -C {second} status --short")
        reason = self.blocked(f"{self.repo}: dirty (1 unacknowledged")
        self.assertNotIn("exact dirty state could not be read", reason)
        self.assertEqual(self.nudge(), {})
        # Model a persisted baseline from before gitlink snapshots were supported.
        tracked = gate.load_state(self.state)
        tracked["repos"][str(self.repo)]["baseline"].pop("gitlinks", None)
        tracked["repos"][str(self.repo)]["baseline"]["paths"] = None
        tracked.pop("last_dirty_notice", None)
        gate.save_state(self.state, tracked)
        for index in range(22):
            (second / f"entry-{index}").write_text("pending\n")
        reason = self.blocked(f"{self.repo}: dirty (1 unacknowledged")
        self.assertIn(f"{second}: dirty (22 unacknowledged", reason)
        self.assertEqual(self.call(gate.review)[0], 2)
        self.assertEqual(self.nudge(), {})

        self.git("commit", "--allow-empty", "-qm", "different clean checkout", cwd=nested)
        reason = self.blocked(f"{self.repo}: dirty (1 unacknowledged")
        self.assertNotIn(f"{second}: dirty", reason)
        self.assertEqual(self.nudge(), {})

        (nested / "untracked").write_text("new submodule contents\n")
        for _ in range(2):
            reason = self.blocked("exact dirty state could not be read")
            self.assertNotIn(f"{second}: dirty", reason)
        (second / "new").write_text("different unresolved set\n")
        self.blocked(f"{second}: dirty (23 unacknowledged")

    def test_notice_survives_clean_check_while_only_other_repo_errors(self):
        other = self.root / "other"
        self.git("clone", "-q", str(self.repo), str(other))
        self.git("remote", "remove", "origin", cwd=other)
        self.fixture()
        self.track(f"git -C {other} status --short")
        self.blocked(f"{self.repo}: dirty")
        self.git("restore", "--", "foreign a")
        self.git("remote", "add", "broken", str(self.root / "missing.git"), cwd=other)
        (other / "changed").write_text("new file\n")
        self.blocked(f"{other}: remote exists")
        (self.repo / "foreign a").write_text("new parallel change\n")
        reason = self.blocked(f"{other}: remote exists")
        self.assertNotIn(f"{self.repo}: dirty", reason)

    def test_notice_survives_when_only_another_repo_is_tracked(self):
        other = self.root / "other"
        self.git("clone", "-q", str(self.repo), str(other))
        self.git("remote", "remove", "origin", cwd=other)
        self.fixture()
        self.blocked(f"{self.repo}: dirty")
        self.git("restore", "--", "foreign a")
        self.assertEqual(self.nudge(), {})
        self.call(gate.track, cwd=str(other), tool_name="Bash", hook_event_name="PreToolUse",
                  tool_input={"command": "git status"})
        (other / "changed").write_text("new file\n")
        self.blocked(f"{other}: dirty")
        self.track()
        (self.repo / "foreign a").write_text("new parallel change\n")
        self.assertEqual(self.nudge(), {})

    def test_notice_survives_when_other_repo_has_an_acknowledgement(self):
        other = self.root / "other"
        self.git("clone", "-q", str(self.repo), str(other))
        self.git("remote", "remove", "origin", cwd=other)
        self.fixture()
        self.blocked(f"{self.repo}: dirty")
        (other / "foreign a").write_text("first parallel edit\n")
        self.call(gate.track, cwd=str(other), tool_name="Bash", hook_event_name="PreToolUse",
                  tool_input={"command": "git status"})
        (other / "foreign a").write_text("second parallel edit\n")
        code, manifest = self.call(gate.review, cwd=str(other))
        self.assertEqual(code, 0)
        self.call(gate.acknowledge, cwd=str(other), hook_event_name="UserPromptSubmit",
                  prompt=manifest["owner_prompt"])
        self.git("restore", "--", "foreign a")
        self.assertEqual(self.nudge(), {})
        (self.repo / "foreign a").write_text("new parallel change\n")
        self.assertEqual(self.nudge(), {})

    def test_own_write_after_clean_stop_rearms_only_that_repository(self):
        other = self.root / "other"
        self.git("clone", "-q", str(self.repo), str(other))
        self.git("remote", "remove", "origin", cwd=other)
        self.fixture()
        self.track(f"git -C {other} status --short")
        (other / "changed").write_text("parallel change\n")
        self.blocked(f"{self.repo}: dirty")

        self.git("restore", "--", "foreign a")
        self.assertEqual(self.nudge(), {})
        self.call(gate.track, tool_name="apply_patch", hook_event_name="PreToolUse",
                  tool_input={"patch": "*** Begin Patch\n*** Update File: foreign a\n*** End Patch"})
        (self.repo / "foreign a").write_text("own new change\n")
        reason = self.blocked(f"{self.repo}: dirty")
        self.assertNotIn(f"{other}: dirty", reason)
        self.assertEqual(self.nudge(), {})

    def test_notice_unreadable_state_or_snapshot_stays_loud(self):
        self.fixture()
        self.blocked("dirty")
        with patch.object(gate, "file_snapshot", side_effect=OSError("unavailable")):
            for _ in range(2):
                self.blocked("exact dirty state could not be read")
        state = gate.load_state(self.state)
        state["repos"][str(self.repo)]["receipt"] = {"digest": "malformed"}
        gate.save_state(self.state, state)
        for _ in range(2):
            self.blocked("dirty")
        self.state.write_text("{bad JSON")
        for _ in range(2):
            self.blocked("state could not be read")

    def test_notice_concurrent_tracker_and_state_write_failure_stay_loud(self):
        self.fixture()
        self.blocked("dirty")
        original = gate.repo_check
        def tracker_race(*args):
            answer = yield from original(*args)
            self.track("git add -- foreign a")
            return answer
        with patch.object(gate, "repo_check", side_effect=tracker_race):
            self.blocked("state changed during verification")
        # Force a new candidate notice, then fail to persist it. A warning must
        # still be emitted, and an unrecorded notice must never be suppressed.
        (self.repo / "foreign-b").write_text("additional unknown change\n")
        with patch.object(gate, "save_state", side_effect=OSError("read-only state")):
            for _ in range(2):
                self.blocked("state could not be verified")

    def test_notice_snapshot_changed_during_verification_stays_loud(self):
        self.bare_remote()
        self.fixture()
        self.blocked("dirty")
        original = gate.live_remote_head
        def racing(*args):
            result = original(*args)
            (self.repo / "foreign a").write_text("changed during query\n")
            return result
        with patch.object(gate, "live_remote_head", side_effect=racing):
            self.blocked("dirty")
        self.blocked("dirty")
        self.assertEqual(self.nudge(), {})

    def test_notice_malformed_other_repo_and_no_lock_stay_loud(self):
        self.fixture()
        self.blocked("dirty")
        state = gate.load_state(self.state)
        state["repos"]["malformed"] = []
        gate.save_state(self.state, state)
        for _ in range(2):
            self.blocked("repository state is malformed")
        state["repos"].pop("malformed")
        gate.save_state(self.state, state)
        with patch.object(gate, "fcntl", None):
            for _ in range(2):
                self.blocked("dirty")

    def test_secondary_clean_behind_notifies_once_through_separate_hook_processes(self):
        _, middle = self.secondary_checkout()
        command = f"git -C {self.repo} status --short --branch"
        self.cli_hook("track", hook_event_name="PreToolUse", tool_name="Bash",
                      tool_input={"command": command})
        self.git("status", "--short", "--branch")
        self.assertIn(str(self.repo), gate.load_state(self.state)["repos"])
        self.assertEqual(self.cli_hook("nudge", hook_event_name="Stop"), {})
        # A separate actor moves the secondary checkout while it stays behind.
        self.cli_hook("track", hook_event_name="PreToolUse", tool_name="Bash",
                      tool_input={"command": command})
        self.git("status", "--short", "--branch")
        self.git("reset", "--hard", middle)
        self.assertEqual(self.git("status", "--porcelain"), "")
        first = self.cli_hook("nudge", hook_event_name="Stop", stop_hook_active=False)
        self.assertEqual(first.get("decision"), "block", first)
        self.assertIn("ahead=0, behind=1", first["reason"])
        self.assertEqual(self.cli_hook("nudge", hook_event_name="Stop", stop_hook_active=True), {})
        self.inspect_secondary()
        self.assertEqual(self.cli_hook("nudge", hook_event_name="Stop", stop_hook_active=False), {})

    def test_secondary_clean_behind_does_not_suppress_primary_or_post_only(self):
        _, middle = self.secondary_checkout()
        initial = self.git("rev-parse", "HEAD").strip()
        for label, event, action in (
            ("primary", {"cwd": str(self.repo)}, "PreToolUse"),
            ("post-only", {}, "PostToolUse"),
        ):
            with self.subTest(label=label):
                self.git("reset", "--hard", initial)
                self.state.unlink(missing_ok=True)
                self.call(gate.track, **event, tool_name="Bash", hook_event_name=action,
                          tool_input={"command": f"git -C {self.repo} rev-parse HEAD"})
                self.git("reset", "--hard", middle)
                for _ in range(2):
                    self.blocked("ahead=0, behind=1")

    def test_unresolved_primary_checkout_keeps_repeated_behind_notices(self):
        _, middle = self.secondary_checkout()
        initial = self.git("rev-parse", "HEAD").strip()
        self.event["cwd"] = str(self.root)
        self.assertIsNone(gate.git_root(self.root))
        for tool_input in (
            {"command": f"git -C {self.repo} status --short --branch"},
            {"command": "git status --short --branch", "workdir": str(self.repo)},
        ):
            with self.subTest(tool_input=tool_input):
                self.git("reset", "--hard", initial)
                self.state.unlink(missing_ok=True)
                self.call(gate.track, tool_name="Bash", hook_event_name="PreToolUse",
                          tool_input=tool_input)
                self.git("reset", "--hard", middle)
                for _ in range(2):
                    self.blocked("ahead=0, behind=1")

    def test_secondary_workdir_inspections_preserve_exact_notice_across_calls(self):
        _, middle = self.secondary_checkout()
        commands = (["status", "--short", "--branch"], ["rev-parse", "HEAD"],
                    ["ls-remote", "--exit-code", "origin", "refs/heads/main"])
        for args in commands:
            self.cli_hook("track", hook_event_name="PreToolUse", tool_name="Bash",
                          tool_input={"command": "git " + " ".join(args), "workdir": str(self.repo)})
            self.git(*args)
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        chain = " && ".join("git " + " ".join(args) for args in commands)
        self.cli_hook("track", hook_event_name="PreToolUse", tool_name="Bash",
                      tool_input={"command": chain, "workdir": str(self.repo)})
        for args in commands:
            self.git(*args)
        self.assertEqual(self.nudge(), {})
        self.cli_hook("track", hook_event_name="PreToolUse", tool_name="Bash",
                      tool_input={"command": "git status && git fetch origin", "workdir": str(self.repo)})
        for _ in range(2):
            self.blocked("ahead=0, behind=1")

    def test_secondary_stop_rechecks_the_worktree_of_the_event_cwd(self):
        _, middle = self.secondary_checkout()
        initial = self.git("rev-parse", "HEAD").strip()
        for cwd in (str(self.repo), str(self.root), None):
            with self.subTest(cwd=cwd):
                self.git("reset", "--hard", initial)
                self.state.unlink(missing_ok=True)
                self.inspect_secondary()
                self.git("reset", "--hard", middle)
                self.blocked("ahead=0, behind=1")
                self.assertEqual(self.nudge(), {})
                result = self.cli_hook("nudge", cwd=cwd, hook_event_name="Stop", stop_hook_active=False)
                self.assertEqual(result.get("decision"), "block", result)
                self.assertIn("ahead=0, behind=1", result["reason"])
                # Returning to the old cwd cannot resurrect that notice.
                self.blocked("ahead=0, behind=1")

    def test_new_tool_event_cwd_also_ends_secondary_inspection(self):
        _, middle = self.secondary_checkout()
        third = self.root / "third"
        self.git("init", "-q", "-b", "main", str(third))
        self.git("commit", "-qm", "third", "--allow-empty", cwd=third)
        self.inspect_secondary()
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        self.call(gate.track, cwd=str(self.repo), tool_name="Bash", hook_event_name="PreToolUse",
                  tool_input={"command": f"git -C {third} status"})
        self.blocked("ahead=0, behind=1")

    def test_secondary_write_after_inspection_invalidates_notice(self):
        _, middle = self.secondary_checkout()
        self.inspect_secondary()
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        self.track(f"git -C {self.repo} add -- ours")
        (self.repo / "ours").write_text("ours\n")
        self.git("add", "--", "ours")
        self.blocked("1 unacknowledged current path(s); tracked write attempts: 1")
        self.git("restore", "--staged", "--worktree", "--", "ours")
        for _ in range(2):
            self.blocked("ahead=0, behind=1")

    def test_secondary_unclassified_command_invalidates_inspection_even_outside_it(self):
        _, middle = self.secondary_checkout()
        self.inspect_secondary()
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        self.track("python3 unknown.py")
        self.inspect_secondary()
        for _ in range(2):
            self.blocked("ahead=0, behind=1")

    def test_secondary_new_live_head_warns_and_stale_tracking_never_deduplicates(self):
        publisher, middle = self.secondary_checkout()
        self.inspect_secondary()
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        self.advance_checkout(publisher, "new tip")
        self.git("push", "-q", cwd=publisher)
        for _ in range(2):
            self.blocked("local HEAD")
        self.git("fetch", "-q")
        self.blocked("ahead=0, behind=2")
        self.assertEqual(self.nudge(), {})
        self.advance_checkout(self.repo, "unpublished")
        for _ in range(2):
            self.blocked("ahead=1, behind=2")

    def test_secondary_live_failure_and_unconfigured_upstream_stay_loud(self):
        _, middle = self.secondary_checkout()
        self.inspect_secondary()
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        self.git("remote", "set-url", "origin", str(self.root / "missing"))
        for _ in range(2):
            self.blocked("live remote head could not be verified")
        self.git("remote", "set-url", "origin", str(self.remote))
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        self.git("branch", "--unset-upstream")
        for _ in range(2):
            self.blocked("no configured upstream")

    def test_secondary_uncertain_status_and_notice_storage_stay_loud(self):
        _, middle = self.secondary_checkout()
        self.inspect_secondary()
        self.git("reset", "--hard", middle)
        self.blocked("ahead=0, behind=1")
        self.assertEqual(self.nudge(), {})
        original = gate.status_output
        def noisy(root, *, require_quiet=False):
            return None if require_quiet else original(root)
        with patch.object(gate, "status_output", side_effect=noisy):
            for _ in range(2):
                self.blocked("ahead=0, behind=1")
        with patch.object(gate, "save_state", side_effect=OSError("read-only state")):
            for _ in range(2):
                self.blocked("Git gate state could not be verified")
        self.blocked("ahead=0, behind=1")
        with patch.object(gate, "fcntl", None):
            for _ in range(2):
                self.blocked("ahead=0, behind=1")


@unittest.skipIf(gate.fcntl is None, "the gate's state requires file locking")
class AttributionTests(unittest.TestCase):
    """The current gate: a thread is held only for what it wrote (policy 2026-12-09-codex-window-cannot-close)."""
    LEGACY = False
    setUp = ReceiptTests.setUp
    git = ReceiptTests.git
    call = ReceiptTests.call
    strip_calls = ReceiptTests.strip_calls
    track = ReceiptTests.track
    nudge = ReceiptTests.nudge
    blocked = ReceiptTests.blocked
    bare_remote = ReceiptTests.bare_remote

    def setUp(self):  # noqa: F811 - extends the shared fixture
        ReceiptTests.setUp(self)
        self.event["session_id"] = "fixture-thread-0001"   # a thread id long enough to name its rollout
        self.state = gate.state_path(self.event)
        dirs = patch.dict(os.environ, {"CODEX_SESSION_TOUCH_TRANSCRIPT_DIRS":
                                       os.pathsep.join([str(self.root / "transcripts"), str(self.root / "rollouts")])})
        dirs.start()
        self.addCleanup(dirs.stop)
        grace = patch.object(gate, "GRACE_SECONDS", 0.2)
        grace.start()
        self.addCleanup(grace.stop)
        (self.root / "rollouts").mkdir()
        (self.root / "transcripts").mkdir()

    @staticmethod
    def iso(t):
        return datetime.datetime.fromtimestamp(t, tz=datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    def rollout(self, calls, running=()):
        """This thread's rollout with finished calls (start, end) and calls still running."""
        lines = []
        for n, (start, end) in enumerate(calls):
            lines.append({"timestamp": self.iso(start), "type": "response_item",
                          "payload": {"type": "custom_tool_call", "call_id": f"c{n}", "input": "x"}})
            lines.append({"timestamp": self.iso(end), "type": "response_item",
                          "payload": {"type": "custom_tool_call_output", "call_id": f"c{n}",
                                      "output": [{"type": "input_text", "text": "Script completed"}]}})
        for n, start in enumerate(running):
            lines.append({"timestamp": self.iso(start), "type": "response_item",
                          "payload": {"type": "custom_tool_call", "call_id": f"r{n}", "input": "x"}})
        path = self.root / "rollouts" / f"rollout-2099-01-01T00-00-00-{self.event['session_id']}.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))

    def finished_call(self, command="git status"):
        """One tool call that ended before the next writes (its window is in the rollout)."""
        start = time.time()
        self.track(command)
        self.rollout([(start - 0.05, time.time())])
        time.sleep(0.5)

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def test_other_sessions_change_outside_the_calls_does_not_hold(self):
        self.finished_call()
        self.write("foreign a", "other a\n")
        (self.repo / "new from elsewhere").write_text("x\n")
        # Nothing is shown: the app draws a message as a warning box, and an owner read it as a Git error.
        self.assertEqual(self.nudge(), {})
        self.assertIn(f"not counted: {self.repo.name} 2", self.uncounted())
        # The names too: the check that closes a finished thread reads them (scripts/codex-thread-close.py ended_foreign).
        row = json.loads(self.uncounted().splitlines()[1])
        self.assertEqual({Path(k).name: v for k, v in row["paths"].items()}, {self.repo.name: ["foreign a", "new from elsewhere"]})
        self.assertLess(abs(time.time() - row["at"]), 60)

    def test_a_name_that_is_not_text_is_recorded_too(self):
        path = self.root / "x.json"
        gate.record_foreign(path, {str(self.repo): ["bad\udcff"]})
        self.assertEqual(json.loads(path.with_suffix(".foreign").read_text().splitlines()[1])["paths"], {str(self.repo): ["bad\udcff"]})
        self.assertEqual(self.nudge(), {})

    def uncounted(self):
        """What the last Stop kept about other sessions' changes."""
        return "".join(p.read_text() for p in (self.root / "state").glob("*.foreign"))

    def test_other_sessions_change_is_not_shown_after_a_reported_path_either(self):
        start = time.time()
        self.track("python3 tool.py")
        self.write("ours", "script wrote this\n")
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.blocked("changed during its tool calls")
        time.sleep(0.5)
        self.write("foreign a", "other a\n")
        self.assertEqual(self.nudge(), {})   # the path of this thread was reported once; the state is kept
        self.assertIn(f"not counted: {self.repo.name} 1", self.uncounted())

    def test_a_write_during_a_call_holds(self):
        start = time.time()
        self.track("python3 tool.py")
        self.write("ours", "script wrote this\n")
        self.rollout([(start - 0.05, time.time() + 0.05)])
        reason = self.blocked("changed during its tool calls")
        self.assertNotIn("git-gate-ack", reason)

    def test_running_call_and_no_rollout_count_until_now(self):
        self.track("python3 tool.py")
        time.sleep(0.5)
        self.write("ours", "late\n")
        self.blocked("dirty")   # no rollout: the hook window is open until the Stop
        self.rollout([], running=[time.time() - 5])
        self.write("foreign a", "later\n")
        self.blocked("dirty")   # a call without an output yet stays open (a new path re-arms the notice)

    def test_git_apply_during_a_call_holds(self):
        patch_file = self.root / "change.patch"
        self.write("ours", "changed\n")
        patch_file.write_text(self.git("diff"))
        self.git("checkout", "--", "ours")
        time.sleep(0.5)
        start = time.time()
        self.track(f"git apply {patch_file}")
        self.git("apply", str(patch_file))
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.blocked("dirty")

    def test_copy_keeping_an_old_mtime_during_a_call_holds(self):
        source = self.root / "candidate"
        source.write_text("candidate\n")
        os.utime(source, (1_000_000_000, 1_000_000_000))
        start = time.time()
        self.track("cp -p candidate ours")
        shutil.copy2(source, self.repo / "ours")
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.blocked("dirty")

    def test_background_command_keeps_the_window_open(self):
        start = time.time()
        self.track("nohup python3 writer.py > log 2>&1 &")
        self.rollout([(start - 0.05, time.time())])
        time.sleep(0.5)
        self.write("ours", "written after the call returned\n")
        self.blocked("dirty")

    def test_deleted_paths_follow_their_directory(self):
        self.finished_call()
        (self.repo / "foreign-b").unlink()
        self.assertNotEqual(self.nudge().get("decision"), "block")
        start = time.time()
        self.track("rm ours")
        (self.repo / "ours").unlink()
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.blocked("dirty")

    def test_only_own_commits_are_a_publication_duty(self):
        self.bare_remote()
        self.finished_call()
        self.write("foreign a", "other session\n")
        self.git("commit", "-qam", "other\n\nAgent-Session: claude:another-window")
        self.assertNotEqual(self.nudge().get("decision"), "block")
        start = time.time()
        self.track("git commit -m mine")
        self.write("ours", "mine\n")
        self.git("commit", "-qam", "mine\n\nAgent-Session: codex:fixture-thread-0001")
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.blocked("local HEAD")

    def test_ledger_disposition_resolves_own_dirt_for_this_content_only(self):
        start = time.time()
        self.track("python3 tool.py")
        self.write("ours", "kept on purpose\n")
        self.rollout([(start - 0.05, time.time() + 0.05)])
        until = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
        script = Path(gate.__file__).resolve().parents[2] / "scripts" / "stale-worktree-changes.py"
        subprocess.run([sys.executable, str(script), "keep", "--repo", str(self.repo), "--path", "ours",
                        "--until", until, "--reason", "fixture"], check=True, capture_output=True, text=True)
        self.assertNotEqual(self.nudge().get("decision"), "block")
        start = time.time()
        self.track("python3 tool.py")
        self.write("ours", "changed again\n")
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.blocked("dirty")

    def transcript(self, name, command, when):
        record = {"timestamp": self.iso(when), "type": "assistant",
                  "message": {"role": "assistant", "content": [
                      {"type": "tool_use", "name": "Bash", "input": {"command": command}}]}}
        (self.root / "transcripts" / name).write_text(json.dumps(record) + "\n")

    def test_a_path_only_another_session_named_is_not_counted(self):
        start = time.time()
        self.track("python3 slow-test.py")
        self.write("new by other", "x\n")
        self.transcript("other-session.jsonl", f"cp /tmp/x {self.repo / 'new by other'}", time.time())
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.assertNotEqual(self.nudge().get("decision"), "block")

    def test_a_path_this_thread_also_named_stays_its_own(self):
        start = time.time()
        self.track("python3 slow-test.py")
        self.write("new by both", "x\n")
        when = time.time()
        self.transcript("other-session.jsonl", "cat 'new by both'", when)
        self.rollout([(start - 0.05, when + 0.05)])
        rollout = self.root / "rollouts" / f"rollout-2099-01-01T00-00-00-{self.event['session_id']}.jsonl"
        with rollout.open("a") as stream:
            stream.write(json.dumps({"timestamp": self.iso(when), "type": "response_item",
                                     "payload": {"type": "custom_tool_call", "call_id": "own",
                                                 "input": "write 'new by both'"}}) + "\n")
            stream.write(json.dumps({"timestamp": self.iso(when + 0.01), "type": "response_item",
                                     "payload": {"type": "custom_tool_call_output", "call_id": "own",
                                                 "output": "done"}}) + "\n")
        self.blocked("dirty")

    # -- a command that outlived its tool call (a yielded exec session) --

    def yielded(self, start, output_at, exit_at=None, finished_too=False):
        """This thread's rollout: one call whose output names exec session 4242, and optionally that process's exit."""
        body = '{"chunk_id":"a","session_id":4242,"output":""}'
        if finished_too:
            body += ' {"chunk_id":"b","exit_code":0,"output":""}'
        lines = [{"timestamp": self.iso(start), "type": "response_item",
                  "payload": {"type": "custom_tool_call", "call_id": "y", "input": "exec"}},
                 {"timestamp": self.iso(output_at), "type": "response_item",
                  "payload": {"type": "custom_tool_call_output", "call_id": "y",
                              "output": [{"type": "input_text", "text": body}]}}]
        if exit_at is not None:
            lines.append({"timestamp": self.iso(exit_at), "type": "event_msg",
                          "payload": {"type": "item_completed", "completed_at_ms": exit_at * 1000,
                                      "item": {"type": "CommandExecution", "process_id": "4242", "exit_code": 0}}})
        path = self.root / "rollouts" / f"rollout-2099-01-01T00-00-00-{self.event['session_id']}.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))

    def test_a_yielded_command_that_exited_closes_its_window(self):
        start = time.time()
        self.track("python3 board.py inbox")
        self.yielded(start - 0.1, start - 0.05, exit_at=time.time())
        time.sleep(0.5)
        self.write("foreign a", "another window\n")
        self.assertNotEqual(self.nudge().get("decision"), "block")

    def test_a_write_before_the_yielded_command_exits_holds(self):
        start = time.time()
        self.track("python3 slow-writer.py")
        time.sleep(0.5)
        self.write("ours", "written after the call returned\n")
        self.yielded(start - 0.1, start - 0.05, exit_at=time.time())
        self.blocked("changed during its tool calls")

    def test_a_yielded_command_without_an_exit_record_stays_open(self):
        for finished_too in (False, True):
            with self.subTest(another_command_finished=finished_too):
                start = time.time()
                self.track("python3 slow-writer.py")
                self.yielded(start - 0.1, start - 0.05, finished_too=finished_too)
                time.sleep(0.5)
                self.write("ours" if finished_too else "foreign-b", "written while it still runs\n")
                self.blocked("dirty")

    # -- another session writing through a script --

    def claude_calls(self, name, calls, cwd=None):
        """Another session's transcript: (start, end, command) calls."""
        lines = []
        for n, (start, end, command) in enumerate(calls):
            lines.append({"timestamp": self.iso(start), "type": "assistant", "cwd": str(cwd or self.root),
                          "message": {"role": "assistant", "content": [
                              {"type": "tool_use", "id": f"t{n}", "name": "Bash", "input": {"command": command}}]}})
            lines.append({"timestamp": self.iso(end), "type": "user",
                          "message": {"role": "user", "content": [
                              {"type": "tool_result", "tool_use_id": f"t{n}", "content": "ok"}]}})
        (self.root / "transcripts" / name).write_text("".join(json.dumps(line) + "\n" for line in lines))

    def overlapping_write(self, name):
        """A path that changes while this thread's own (unrelated) call runs."""
        start = time.time()
        self.track("python3 slow-test.py")
        self.write(name, "written by a script\n")
        changed = time.time()
        self.rollout([(start - 0.05, changed + 0.05)])
        return changed

    def test_a_path_another_session_wrote_through_a_script_is_not_counted(self):
        for how, named, cwd in (("repository path", f"P = '{self.repo}/generated.json'", None),
                                ("file name, working here", "P = 'generated.json'", self.repo)):
            with self.subTest(how=how):
                (self.repo / "generated.json").unlink(missing_ok=True)
                at = self.overlapping_write("generated.json")
                self.claude_calls("other-session.jsonl", [(at - 60, at - 59, f"cat > /tmp/patch.py: {named}"),
                                                          (at - 0.3, at + 0.3, "python3 /tmp/patch.py")], cwd)
                self.assertNotEqual(self.nudge().get("decision"), "block")

    def test_a_script_write_needs_the_whole_evidence(self):
        ran = "python3 /tmp/patch.py"
        cases = {
            "only the file name, about another repository": lambda at: [
                (at - 60, at - 59, "edit /elsewhere/generated.json"), (at - 0.3, at + 0.3, ran)],
            "named, but no call of its own at that time": lambda at: [
                (at - 60, at - 59, f"write {self.repo}/generated.json")],
            "a call at that time, but named only later": lambda at: [
                (at - 0.3, at + 0.3, ran), (at + 20, at + 21, f"cat {self.repo}/generated.json")],
        }
        for n, (why, calls) in enumerate(cases.items()):
            with self.subTest(why=why):
                self.event["session_id"] = f"fixture-thread-100{n}"
                self.state = gate.state_path(self.event)
                (self.repo / "generated.json").unlink(missing_ok=True)
                at = self.overlapping_write("generated.json")
                self.claude_calls("other-session.jsonl", calls(at))
                self.blocked("changed during its tool calls")

    def test_a_script_write_stays_this_threads_when_it_named_the_file_or_time_ran_out(self):
        for n, own in enumerate((True, False)):
            with self.subTest(own_call_names_it=own):
                self.event["session_id"] = f"fixture-thread-200{n}"
                self.state = gate.state_path(self.event)
                (self.repo / "generated.json").unlink(missing_ok=True)
                at = self.overlapping_write("generated.json")
                self.claude_calls("other-session.jsonl", [(at - 60, at - 59, f"P = '{self.repo}/generated.json'"),
                                                          (at - 0.3, at + 0.3, "python3 /tmp/patch.py")])
                if own:
                    rollout = self.root / "rollouts" / f"rollout-2099-01-01T00-00-00-{self.event['session_id']}.jsonl"
                    with rollout.open("a") as stream:
                        stream.write(json.dumps({"timestamp": self.iso(at - 30), "type": "response_item",
                                                 "payload": {"type": "custom_tool_call", "call_id": "own",
                                                             "input": "cat > /tmp/mine.py: generated.json"}}) + "\n")
                        stream.write(json.dumps({"timestamp": self.iso(at - 29), "type": "response_item",
                                                 "payload": {"type": "custom_tool_call_output", "call_id": "own",
                                                             "output": "done"}}) + "\n")
                    self.blocked("changed during its tool calls")
                else:
                    with patch.object(gate.other_writers, "__defaults__", (0.0,)):
                        self.blocked("changed during its tool calls")

    def test_a_window_that_only_asked_for_help_is_not_held_for_a_parallel_window(self):
        """Measured: the thread's one command here was a script's --help; two paths of another window held it."""
        start = time.time()
        self.track("python3 scripts/roll-call.py --help")
        self.yielded(start - 0.1, start - 0.05, exit_at=time.time())
        time.sleep(0.5)
        self.write("after the help.json", "another window, between this thread's calls\n")
        time.sleep(0.5)
        begun = time.time()
        self.track("python3 board.py note --summary done")
        self.write("during a post.py", "another window, while this thread posts\n")
        at = time.time()
        rollout = self.root / "rollouts" / f"rollout-2099-01-01T00-00-00-{self.event['session_id']}.jsonl"
        with rollout.open("a") as stream:
            for when, kind, body in ((begun - 0.05, "custom_tool_call", {"input": "python3 board.py note"}),
                                     (at + 0.05, "custom_tool_call_output", {"output": "posted"})):
                stream.write(json.dumps({"timestamp": self.iso(when), "type": "response_item",
                                         "payload": {"type": kind, "call_id": "post", **body}}) + "\n")
        self.claude_calls("other-session.jsonl", [(at - 40, at - 39, "cat > /tmp/p.py: open('during a post.py', 'w')"),
                                                  (at - 0.3, at + 0.3, "python3 /tmp/p.py")], self.repo)
        self.assertNotEqual(self.nudge().get("decision"), "block")
        at = time.time()
        self.track("python3 tool.py")
        self.write("ours", "this thread's own change\n")
        with rollout.open("a") as stream:
            for when, kind in ((at, "custom_tool_call"), (time.time() + 0.05, "custom_tool_call_output")):
                stream.write(json.dumps({"timestamp": self.iso(when), "type": "response_item",
                                         "payload": {"type": kind, "call_id": "own", "input": "python3 tool.py",
                                                     "output": "done"}}) + "\n")
        self.blocked("1 unacknowledged current path(s)")

    # -- calls that ended, and calls that cannot write --

    @staticmethod
    def result(number=None, code=None, chunk="c1"):
        """The text of one exec result: a process still running (its number) or ended (its exit code)."""
        fields = {"chunk_id": chunk, "wall_time_seconds": 1.0}
        fields.update({"session_id": number} if number is not None else {"exit_code": code})
        return json.dumps({**fields, "output": ""})

    def records(self, *steps):
        """This thread's rollout: ("call", time, id, input, name) / ("output", time, id, texts) / ("exit", time, number)."""
        lines = []
        for step in steps:
            kind, at = step[0], step[1]
            if kind == "exit":
                payload = {"type": "item_completed", "completed_at_ms": at * 1000,
                           "item": {"type": "CommandExecution", "process_id": str(step[2]), "exit_code": 0}}
            elif kind == "call":
                name = step[4] if len(step) > 4 else "exec"
                payload = {"call_id": step[2], "name": name,
                           **({"type": "function_call", "arguments": step[3]} if name == "wait"
                              else {"type": "custom_tool_call", "input": step[3]})}
            else:
                payload = {"type": "custom_tool_call_output", "call_id": step[2],
                           "output": [{"type": "input_text", "text": text} for text in step[3]]}
            lines.append({"timestamp": self.iso(at), "type": "event_msg" if kind == "exit" else "response_item",
                          "payload": payload})
        lines.sort(key=lambda line: line["timestamp"])
        path = self.root / "rollouts" / f"rollout-2099-01-01T00-00-00-{self.event['session_id']}.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))

    RUN = 'const r=await tools.exec_command({cmd:"python3 tool.py",workdir:"/x"});text(r)'
    RUNNING = "Script running with cell ID g6:147\nWall time 31.0 seconds\nOutput:\n"

    def collected_cell(self, exit_at, collected_at, begun):
        """A code cell that outlived its call; its command ended at exit_at and a later `wait` returned the result,
        which still names the process (it is the result of the moment the command was started)."""
        return (("call", begun, "a", self.RUN), ("output", begun + 0.05, "a", [self.RUNNING]),
                ("exit", exit_at, 4242),
                ("call", collected_at, "w", '{"cell_id":"g6:147","yield_time_ms":1000}', "wait"),
                ("output", collected_at + 0.05, "w", ["Script completed\n", self.result(number=4242)]))

    def test_a_result_collected_after_its_command_ended_does_not_stay_open(self):
        begun = time.time() - 4
        self.track("python3 tool.py")
        self.records(*self.collected_cell(begun + 1, begun + 2, begun))
        time.sleep(0.3)
        self.write("foreign a", "another window, long after\n")
        self.assertEqual(self.nudge(), {})

    def test_a_cell_counts_until_it_is_collected(self):
        begun = time.time() - 1
        self.track("python3 tool.py")
        self.write("ours", "written by the cell between its call and its wait\n")
        self.records(*self.collected_cell(time.time() + 0.1, time.time() + 0.2, begun))
        self.blocked("changed during its tool calls")
        self.records(("call", begun, "a", self.RUN), ("output", begun + 0.05, "a", [self.RUNNING]))
        time.sleep(0.3)
        self.write("foreign-b", "written by a cell nobody collected\n")
        self.blocked("dirty (2 unacknowledged")

    def test_a_process_number_used_again_is_a_new_process(self):
        begun = time.time() - 6
        self.track("python3 tool.py")
        old = self.collected_cell(begun + 1, begun + 2, begun)
        again = (("call", begun + 4, "b", self.RUN), ("output", begun + 4.1, "b", [self.result(number=4242, chunk="c2")]))
        self.records(*old, *again)
        self.write("ours", "written by the second process, still running\n")
        self.blocked("changed during its tool calls")
        self.records(*old, *again, ("exit", begun + 5, 4242))
        self.write("foreign a", "another window, after the second one ended\n")
        (self.repo / "ours").write_text("base\n")
        self.assertEqual(self.nudge(), {})
        self.track("python3 tool.py")   # a turn that ended starts a new tracking period
        self.write("foreign-b", "another window, between the two processes\n")
        at = time.time()
        self.records(*old, ("call", at + 3, "b", self.RUN), ("exit", at + 4, 4242),
                     ("output", at + 3.1, "b", [self.result(number=4242, chunk="c2")]))
        self.assertEqual(self.nudge(), {})

    def test_a_poll_that_returned_the_exit_code_ends_a_command_without_an_exit_record(self):
        begun = time.time() - 4
        poll = 'text(await tools.write_stdin({session_id:4242,chars:"",yield_time_ms:1000}))'
        for ended in (True, False):
            with self.subTest(ended=ended):
                self.track("python3 tool.py")
                self.records(("call", begun, "a", self.RUN), ("output", begun + 0.1, "a", [self.result(number=4242)]),
                             ("call", begun + 1, "p", poll),
                             ("output", begun + 1.1, "p", [self.result(code=0, chunk="c2") if ended
                                                           else self.result(number=4242, chunk="c3")]))
                time.sleep(0.3)
                self.write("foreign a" if ended else "ours", f"later {ended}\n")
                if ended:
                    self.assertEqual(self.nudge(), {})
                else:
                    self.blocked("changed during its tool calls")

    def test_words_that_only_look_like_background_work_do_not_keep_the_window_open(self):
        for command, stays in (("python3 board.py note --summary 'open the gate & wait'", False),
                               ("python3 - <<'PY'\nprint(6 & 3)\nPY", False),
                               ("python3 - <<'PY' &\nprint(6)\nPY", True),
                               ("bash -c 'python3 writer.py &'", True), ("bash <<'E'\nnohup python3 w.py\nE", True),
                               ("open -a Editor ours", True), ("echo 'python3 w.py &' | sh", True),
                               ("ls # what's\npython3 w.py & # it's", True), ("echo it\\'s; ./w & echo it\\'s", True),
                               ("python3 - <<'PY'\nimport subprocess\nsubprocess.Popen('./w &', shell=True)\nPY", True), ("echo 'done' && python3 writer.py &", True)):
            with self.subTest(command=command):
                self.assertEqual(gate.leaves_work_running(command), stays)
        self.track("python3 board.py note --summary 'open the gate & wait'")
        self.rollout([(time.time() - 0.1, time.time())])
        time.sleep(0.5)
        self.write("foreign a", "another window\n")
        self.assertEqual(self.nudge(), {})

    def test_a_call_that_cannot_write_here_opens_no_window(self):
        def run(command, **more):
            return f"const r=await tools.exec_command({json.dumps({'cmd': command, **more})});text(r)".replace('"cmd"', "cmd")
        board = "python3 /base/ai-collaboration/board/board.py show --root {} --request r"
        root = self.repo
        cannot = [run("git push origin main"), run("GIT_OPTIONAL_LOCKS=0 git -C /x status --short && git log -1 2>/dev/null"),
                  run("sed -n '1,20p' a.md | head -3; rg -n 'a > b' c 2>&1"),
                  run("sed -nE '/^## A/,/^## B/p; 3q' a && sed 's/a b/c w d/g' a | sort -u | uniq -c &>/dev/null"), run(board.format("/elsewhere/board")),
                  "const r=await tools.mcp__codex_app__wait_threads({targets:[],timeoutMs:45000});text(r)",
                  json.dumps({"cmd": "git status", "workdir": "/x"}),
                  "const rs=await Promise.allSettled([tools.exec_command({cmd:`git diff -U0 -- \\`x\\``}),"
                  "tools.exec_command({cmd:'ls'})])".replace("\\`x\\`", "x")]
        can = [run("python3 tool.py"), run("git checkout -- ours"), run("git commit -qam x"), run("cat a > ours"),
               run("git diff --output=ours"), run("sed -i '' s/a/b/ ours"), run("sed -ni p ours"),
               run("sed 's/a/b/gw ours' a"), run("sed -n wours a"), run("uniq a ours"), run("sort -uo ours a"),
               run("rg --pre ./tool x"), run("git status;>/dev/null python3 tool.py"), run("ls =(python3 tool.py)"),
               run("for f in a; do rm $f; done"), run("cat a >| ours"), run("cat a &> ours"),
               "const c={cmd:'ls'},cmd=next();await tools.exec_command({cmd})", "await tools.exec_command({cmd:'ls',...next})", run("sed -n 'w ours' a"), run("sort -o ours a"),
               run("find . -name x -delete"), run("ls $(python3 tool.py)"), run("cat <<E\nx\nE"), run("sleep 5 &"),
               run("GIT_EXTERNAL_DIFF=./tool git diff"), run("git -c alias.x=!tool x"), run("ls | xargs rm"),
               run("git status\npython3 tool.py"), run(board.format(root)), run(board.format("/elsewhere/board") + " --launch"), run("python3 /base/other.py --root /x"),
               "const r=await tools.exec_command({cmd:`git show ${name}`})", "await eval(load('run'))('git status')",
               "const c={cmd:'ls'};const r=await tools.exec_command(next)", "[{cmd:'ls'}].map(c=>tools.exec_command(c))", "const x=tools;await x.exec_command({cmd:'ls'})",
               "const r=await tools.exec_command({cmd:'ls'+more})", "await tools.apply_patch('*** Begin Patch')",
               "await tools.mcp__files__write_file({path:'ours'})", "text(1)", "{broken"]
        # Forms that read like a listed command and are not one: each must count as able to write.
        elsewhere = board.format("/elsewhere/board")
        can += [json.dumps({"cmd": command}) for command in (
            "git status # what's changed\npython3 write.py # it's the writer", 'ls # the "old\nrm ours # new" list',
            "echo it\\'s; rm ours; echo it\\'s", "echo $'a\\'' ; rm ours ; echo $'c\\''", "git diff \\\n--output=ours",
            "find . {-name,x} {-delete,-print}", "act=-delete; find . $act", "git diff --outp=ours", "sort --o ours a",
            "git fetch --upload-pack=./tool /x", "git grep -O./tool x", "./git status", "tests/test", "path=/x; ls",
            "rg --hostname-bin ./tool x", f"{elsewhere} --root {root}", f"{elsewhere} --board repo", f"{elsewhere} --laun",
            board.format(root / "board"), "sed p $option a")]
        can += ["await tools.exec_command({cmd:'ls \\x26\\x26 rm ours'})", "await tools.exec_command({cmd:'ls \\u003e ours'})",
                "await tools.exec_command({cmd:'ls','cmd':next})", "await tools.exec_command({cmd:'ls',shell:'./tool'})",
                "const a={cmd:'ls'}; /'/; await tools.exec_command({cmd}) // '", "await tools.exec_command({cmd:'ls'},next)",
                json.dumps({"cmd": "ls", "shell": "./tool"})]
        cannot += [json.dumps({"cmd": command}) for command in (
            "sed -n '1,$p' a", "rg -n '# it|x{2}$' a", "git rev-list --count HEAD..@{u}", "/usr/bin/git log -1")]
        for text in cannot:
            with self.subTest(text=text):
                self.assertTrue(gate.cannot_write(text, root))
        for text in can:
            with self.subTest(text=text):
                self.assertFalse(gate.cannot_write(text, root))
        begun = time.time()
        for text, name, held in ((run("git push origin main"), "foreign a", False), (run("python3 tool.py"), "ours", True)):
            with self.subTest(text=text):
                self.track("git push origin main")
                self.write(name, f"{held}\n")
                self.records(("call", begun, "a", text), ("output", time.time() + 0.1, "a", [self.result(code=0)]))
                if held:
                    self.blocked("changed during its tool calls")
                else:
                    self.assertEqual(self.nudge(), {})

    # -- the live remote query --

    def test_one_slow_remote_leaves_the_others_their_time(self):
        self.committed(push=True)
        second = self.root / "second"
        self.git("clone", "-q", str(self.remote), str(second))
        start = time.time()
        self.track(f"git -C {second} commit -m mine")
        (second / "ours").write_text("mine too\n")
        self.git("commit", "-qam", "mine\n\nAgent-Session: codex:" + self.event["session_id"], cwd=second)
        self.git("push", "-q", "origin", "main", cwd=second)
        self.rollout([(start - 0.05, time.time() + 0.05)])
        self.git("fetch", "-q")
        self.git("merge", "-q", "--ff-only", "origin/main")
        original, asked = gate.live_remote_head, []

        def slow_for(stuck):
            def answer(root, remote, merge_ref, deadline):
                asked.append(root.name)
                if root.name in stuck:
                    time.sleep(max(0.0, deadline - time.monotonic()))
                    return None, "remote query timed out"
                return original(root, remote, merge_ref, deadline)
            return answer
        for stuck, left in ((("repo",), 1), (("second",), 1), (("repo", "second"), 2)):
            with self.subTest(stuck=stuck), patch.object(gate, "STOP_SECONDS", 3.0), \
                    patch.object(gate, "live_remote_head", side_effect=slow_for(stuck)):
                asked.clear()
                began = time.monotonic()
                reason = self.blocked("remote query timed out")
                self.assertEqual(reason.count("could not be verified"), left, reason)
                self.assertNotIn("no time was left", reason)
                self.assertEqual(sorted(asked), ["repo", "second"])
                self.assertLess(time.monotonic() - began, 5)

    def test_a_remote_that_other_sessions_moved_on_does_not_hold_delivered_work(self):
        self.committed(push=True)
        other = self.root / "other"
        self.git("clone", "-q", str(self.remote), str(other))
        (other / "foreign a").write_text("another machine\n")
        self.git("commit", "-qam", "other\n\nAgent-Session: claude:another-window", cwd=other)
        self.git("push", "-q", cwd=other)
        self.assertEqual(self.nudge(), {})          # this HEAD was delivered, the remote moved on since

    def test_a_remote_moved_on_still_holds_undelivered_work_and_a_known_lag(self):
        self.committed(push=True)
        other = self.root / "other"
        self.git("clone", "-q", str(self.remote), str(other))
        (other / "foreign a").write_text("another machine\n")
        self.git("commit", "-qam", "other\n\nAgent-Session: claude:another-window", cwd=other)
        self.git("push", "-q", cwd=other)
        self.git("commit", "-q", "--allow-empty", "-m", "mine, not pushed\n\nAgent-Session: codex:" + self.event["session_id"])
        self.blocked("ahead=1, behind=0")
        self.git("reset", "-q", "--soft", "HEAD~1")
        self.git("fetch", "-q")
        self.blocked("ahead=0, behind=1")

    def slow_remote(self, shared, direct):
        """A git on PATH whose ls-remote behaves per connection: seconds to wait, or None = fail at once."""
        bin_dir = self.root / "bin"
        bin_dir.mkdir(exist_ok=True)
        real = next(str(Path(d) / "git") for d in os.environ["PATH"].split(os.pathsep)
                    if d != str(bin_dir) and (Path(d) / "git").exists())

        def act(value):
            return "echo 'fixture: connection closed' >&2; exit 128" if value is None else f"sleep {value}"
        (bin_dir / "git").write_text(
            "#!/bin/bash\ncase \" $* \" in *' ls-remote '*)\n"
            f"  echo x >> '{self.root}/asked'\n"
            f"  case \"${{GIT_SSH_COMMAND:-}}\" in *ControlPath=none*) {act(direct)};; *) {act(shared)};; esac;;\n"
            f"esac\nexec '{real}' \"$@\"\n")
        (bin_dir / "git").chmod(0o755)
        # macOS checks a new executable at its first run, for seconds on a busy machine: do that before a time limit.
        subprocess.run([str(bin_dir / "git"), "--version"], check=True, capture_output=True)
        original = getattr(self, "query", None) or gate.live_remote_head
        self.query = original

        def asked(*args, **kwargs):
            # Only the remote query sees the slow git: the gate's local reads have a 1 s limit of their own.
            with patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}):
                return original(*args, **kwargs)
        patcher = patch.object(gate, "live_remote_head", side_effect=asked)
        patcher.start()
        self.addCleanup(patcher.stop)

    def committed(self, push):
        self.bare_remote()
        start = time.time()
        self.track("git commit -m mine")
        self.write("ours", "mine\n")
        self.git("commit", "-qam", "mine\n\nAgent-Session: codex:" + self.event["session_id"])
        if push:
            self.git("push", "-q", "origin", "main")
        self.rollout([(start - 0.05, time.time() + 0.05)])

    def released(self):
        result = self.nudge()
        self.assertNotEqual(result.get("decision"), "block", result)

    def test_a_stuck_shared_connection_is_asked_again_directly(self):
        self.committed(push=True)
        for shared in (30, None):
            with self.subTest(shared=shared), patch.object(gate, "HEDGE_SECONDS", 0.3):
                self.slow_remote(shared=shared, direct=0)
                began = time.monotonic()
                head, error = gate.live_remote_head(self.repo, "origin", "refs/heads/main")
                self.assertEqual((head, error), (self.git("rev-parse", "HEAD").strip(), None))
                self.assertLess(time.monotonic() - began, 8)
        self.released()

    def test_a_slow_but_answering_remote_is_waited_for(self):
        self.committed(push=True)
        self.slow_remote(shared=1.5, direct=30)
        with patch.object(gate, "HEDGE_SECONDS", 0.3):
            self.released()

    def test_a_commit_whose_push_is_its_own_next_call_is_released_and_a_missing_push_holds(self):
        self.committed(push=False)
        reason = self.blocked("local HEAD")
        self.assertIn("`git push origin <branch>` alone", reason)
        self.assertIn("`git -C <repository>` on each `git add` and `git commit`", reason)
        self.assertNotIn("same command chain", reason)
        self.track("git push origin main")
        self.git("push", "-q", "origin", "main")
        self.released()

    def test_an_undelivered_commit_still_holds_on_a_slow_remote(self):
        self.committed(push=False)
        self.slow_remote(shared=30, direct=0)
        with patch.object(gate, "HEDGE_SECONDS", 0.3):
            self.blocked("local HEAD")

    def test_no_answer_holds_within_the_stop_check_and_leaves_no_query_behind(self):
        self.committed(push=True)
        wait = f"31.{os.getpid()}"   # one value per test process: pgrep sees every process on the machine
        self.slow_remote(shared=wait, direct=wait)
        began = time.monotonic()
        with patch.object(gate, "HEDGE_SECONDS", 0.3), patch.object(gate, "STOP_SECONDS", 3.0):
            reason = self.blocked("live remote head could not be verified (remote query timed out)")
        self.assertIn("ls-remote --exit-code origin refs/heads/main", reason)
        self.assertLess(time.monotonic() - began, 8)
        self.assertEqual(len((self.root / "asked").read_text().split()), 2)
        left = subprocess.run(["pgrep", "-f", f"sleep {wait}"], capture_output=True, text=True).stdout
        self.assertEqual(left, "")

    def test_an_answer_whose_output_never_ends_does_not_hang_the_check(self):
        """A child that keeps the output open after the query exits: the check ends in its own time, unresolved."""
        self.committed(push=True)
        wait = f"32.{os.getpid()}"
        leaves_a_child = f"0; sleep {wait} & echo \"$(printf 'a%.0s' {{1..40}}) refs/heads/main\"; exit 0"
        self.slow_remote(shared=leaves_a_child, direct=leaves_a_child)
        began = time.monotonic()
        with patch.object(gate, "HEDGE_SECONDS", 0.3):
            self.blocked("the query ended but its output did not")
        self.assertLess(time.monotonic() - began, 8)
        left = subprocess.run(["pgrep", "-f", f"sleep {wait}"], capture_output=True, text=True).stdout
        self.assertEqual(left, "")

    def test_no_time_left_is_not_a_pass(self):
        self.committed(push=True)
        with patch.object(gate, "STOP_SECONDS", 0.0):
            self.blocked("no time was left in this Stop check")

    def test_owner_acknowledgement_is_retired(self):
        self.assertEqual(self.call(gate.review)[0], 2)
        _, body = self.call(gate.acknowledge, hook_event_name="UserPromptSubmit",
                            prompt="git-gate-ack " + "0" * 64)
        self.assertIn("retired", body["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.call(gate.acknowledge, hook_event_name="UserPromptSubmit", prompt="hello")[1], {})


if __name__ == "__main__":
    unittest.main()
