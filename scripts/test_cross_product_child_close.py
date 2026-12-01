"""Isolated Claude parent roll call with Codex children. Native reads and writes are fakes."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


close = load("codex-thread-close")
roll_call = load("child-wrap-check")
PARENT = "11111111-2222-4333-8444-555555555555"
OTHER = "11111111-2222-4333-8444-555555555556"
ONE = "22222222-2222-4333-8444-555555555551"
TWO = "22222222-2222-4333-8444-555555555552"  # intentionally the same prefix
CLAUDE_CHILD = "33333333-2222-4333-8444-555555555555"
HOST = "fixture-host"
PROJECT = {"key": "fixture"}
REVIEWER = "role-reviewer"


def flow(request, tid, *, requester=PARENT, product="claude", host=HOST,
         worker_product="codex", label=None):
    role = "role-" + request

    def event(kind, n, address, agent, **fields):
        return dict(schema_version=2, project=PROJECT, source_policy="ordinary", kind=kind,
                    event_id=request if n == 0 else f"{kind}-{request}", request_id=request,
                    thread_id=request, summary=kind, created_at=f"2026-01-01T00:0{n}:00Z",
                    actor=dict(agent=agent, session_id=address, instance=f"{agent}@{host}", task="workflow"),
                    **fields)

    req = event("request", 0, requester, product, acceptance="result",
                initial_reviewer={"agent": "claude", "session_id": REVIEWER},
                assignee={"agent": "codex", "session_id": role})
    note = event("note", 1, requester, product)
    note["summary"] = f"起動した: Codex thread {tid} ({host}, model effort)。 同じ依頼を別の機械で起こさない"
    claim = event("claim", 2, role, worker_product, lease_until="2026-01-01T02:00:00Z")
    claim["actor"]["task"] = f"{tid if label is None else label} (Codex)"
    submit = event("submit", 3, role, worker_product, reply_to=claim["event_id"], deliverables=["output"])
    accept = event("accept", 4, REVIEWER, "claude", reply_to=submit["event_id"])
    return [req, note, claim, submit, accept]


def turn(prompt, answer="done"):
    return {"status": "completed", "startedAt": close.now_ts() - 1002, "completedAt": close.now_ts() - 1000,
            "items": [{"type": "userMessage", "content": [{"type": "text", "text": prompt}]},
                      {"type": "agentMessage", "text": answer}]}


class CrossProductChildClose(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(close.board_reducer(), "run beside ai-collaboration or set AI_COLLABORATION_DIR")
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.board = self.root / "board with spaces"
        self.board.mkdir()
        (self.board / "board.json").write_text(json.dumps({"audience": "owner"}))
        self.work = self.root / "work"
        self.work.mkdir()
        self.db = {tid: {"id": tid, "source": "appServer", "archived": False} for tid in (ONE, TWO)}
        self.threads = {tid: {"cwd": str(self.work), "turns": [turn("work")]} for tid in self.db}
        for module, name, mock in (
                (close.socket, "gethostname", Mock(return_value=HOST + ".local")),
                (close, "state_rows", lambda ids=None, **kw: [self.db[tid] for tid in ids if tid in self.db]),
                (close, "all_ids", lambda: list(self.db)),
                (close, "read_thread", lambda tid: self.threads[tid]),
                (close, "queued_count", Mock(return_value=0)),
                (close, "held_ids", Mock(return_value=set())),
                (close, "ledger_records", Mock(return_value=[])),
                (close, "ledger_append", Mock()),
                (roll_call, "_codex_close", lambda: close)):
            self.stack.enter_context(patch.object(module, name, mock))
        self.parent = {"local_id": "local_parent", "cli_id": PARENT, "title": ""}
        self.roots = [str(self.board)]

    def write(self, *events):
        for flow_events in events:
            directory = self.board / "events" / "fixture" / flow_events[0]["request_id"]
            directory.mkdir(parents=True, exist_ok=True)
            for event in flow_events:
                (directory / (event["created_at"] + "-" + event["event_id"] + ".json")).write_text(
                    json.dumps(event, ensure_ascii=False), encoding="utf-8")

    def argv(self, command, tid=ONE):
        return [command, tid, "--board-root", str(self.board)]

    def test_existing_claude_point_call_and_the_full_codex_action_sequence(self):
        self.write(flow("first", ONE), flow("second", TWO))
        claude = dict(local="local_child", cli=CLAUDE_CHILD, title="Claude child", archived=False,
                      detached=False, created_ms=0)
        with patch.object(roll_call.ds, "find", return_value=self.parent), \
             patch.object(roll_call, "children_of", return_value=[claude]), \
             patch.object(roll_call.sm, "transcript_path", return_value=""), \
             patch.object(roll_call, "finished_state", return_value={"state": "due"}), \
             patch.object(roll_call, "check_child", return_value={"ok": False, "reasons": []}), \
             patch.object(roll_call, "model_step", return_value=""), \
             patch.object(roll_call, "BG_TASKS", return_value=[]), \
             patch.object(roll_call, "child_commits", return_value=[]):
            plan = roll_call.close_plan(PARENT, self.roots)
        self.assertFalse(plan["closable"])
        self.assertEqual([r["local"] for r in plan["children"]], ["local_child"])
        self.assertEqual({r["thread"] for r in plan["codex_children"]}, {ONE, TWO})
        text = roll_call.render_close_plan(plan)
        for fragment in ("first", "accept-first", "--model sol --effort xhigh", f"wait {ONE}",
                         "文字だけの予約では指定できない"):
            self.assertIn(fragment, text)
        self.assertNotIn(f"archive {ONE}", text)

        output = io.StringIO()
        ledger = []
        send = Mock(return_value=(True, "fixture send"))
        app = Mock()
        app.__enter__ = Mock(return_value=app)
        app.__exit__ = Mock(return_value=False)
        app.mutate.side_effect = lambda method, params: self.db[params["threadId"]].update(archived=True)
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
             patch.object(close, "wrap_model", return_value=("fixture-sol", "")), patch.object(close, "send_wrap", send), \
             patch.object(close, "ledger_append", side_effect=ledger.append), \
             patch.object(close, "ledger_records", return_value=ledger), \
             patch.object(close, "_reader_cls", return_value=(None, Mock(return_value=app))):
            self.assertEqual(close.main(self.argv("archive")), 1)
            app.mutate.assert_not_called()
            self.assertEqual(close.main(self.argv("wrap") + ["--model", "sol", "--effort", "xhigh"]), 0)
            send.assert_called_once_with(ONE, str(self.work), "daemon", "fixture-sol", "xhigh")
            wrapped = turn("$wrap")
            wrapped["startedAt"] = close.now_ts() - 2
            wrapped["completedAt"] = close.now_ts() - 1
            self.threads[ONE]["turns"].append(wrapped)
            self.assertEqual(close.main(self.argv("wait") + ["--timeout", "1"]), 0)
            self.assertEqual(close.main(self.argv("check") + ["--json"]), 0)
            rows = {r["thread"]: r for r in roll_call.codex_children(self.parent, self.roots)}
            steps = "\n".join(rows[ONE]["steps"])
            self.assertIn(f"archive {ONE}", steps)
            self.assertIn("archived=true", steps)
            self.assertNotIn(f"archive {TWO}", "\n".join(rows[TWO]["steps"]))
            self.assertEqual(close.main(self.argv("archive")), 0)
            app.mutate.assert_called_once_with("thread/archive", {"threadId": ONE})
            output.truncate(0)
            output.seek(0)
            self.assertEqual(close.main(self.argv("check") + ["--json"]), 0)
            self.assertTrue(json.loads(output.getvalue())["archived"])
        self.assertEqual([r["thread"] for r in roll_call.codex_children(self.parent, self.roots)], [TWO])

    def test_exclusion_and_hold_need_actual_current_evidence(self):
        direct = flow("direct-peer", ONE)
        stale = flow("stale-acceptance", ONE)
        # A formally returned submission is replaced; an accept of the older submit must not match.
        returned = dict(stale[-1], kind="revise", event_id="return", created_at="2026-01-01T00:04:01Z")
        resubmit = dict(stale[3], event_id="new-submit", created_at="2026-01-01T00:04:02Z")
        old_receipt = dict(stale[-1], created_at="2026-01-01T00:04:03Z")
        self.write(flow("other-parent", ONE, requester=OTHER), flow("other-product", ONE, product="codex"),
                   flow("other-host", ONE, host="other"), [direct[0], *direct[2:]],
                   flow("short-claim", ONE, label=ONE[:8]), flow("other-claimant", ONE, worker_product="claude"),
                   flow("pending-review", TWO)[:-1], [*stale[:-1], returned, resubmit, old_receipt])
        self.assertEqual(len(close.all_ids()), 2)
        rows = roll_call.codex_children(self.parent, self.roots)
        self.assertEqual({r["request"] for r in rows},
                         {"short-claim", "other-claimant", "pending-review", "stale-acceptance"})
        for row in rows:
            self.assertEqual(row["state"], "held")
            self.assertNotIn(" --model ", "\n".join(row["steps"]))
            self.assertNotIn(" archive ", "\n".join(row["steps"]))

    def test_owner_wait_and_untransferred_request_keep_children(self):
        own = flow("old-requester", ONE, requester=ONE, product="codex")[:1]
        self.write(flow("first", ONE), flow("second", TWO), own)
        self.threads[TWO]["turns"] = [turn("work", "承認してください。")]
        rows = {r["thread"]: r for r in roll_call.codex_children(self.parent, self.roots)}
        self.assertEqual(rows[ONE]["state"], "held")
        self.assertIn("old-requester", "\n".join(rows[ONE]["steps"]))
        self.assertEqual(rows[TWO]["state"], "held")
        self.assertIn("本人待ち", "\n".join(rows[TWO]["steps"]))

    def test_archive_readback_alone_does_not_settle_missing_wrap(self):
        self.write(flow("first", ONE))
        self.db[ONE]["archived"] = True
        rows = roll_call.codex_children(self.parent, self.roots)
        self.assertEqual(rows[0]["state"], "held")
        self.assertIn("archive 済みだが、完了した実 wrap を照合できない", "\n".join(rows[0]["steps"]))

    def test_wrapped_and_archived_child_stays_in_parent_plan_while_work_is_open(self):
        own = flow("old-requester", ONE, requester=ONE, product="codex")
        self.write(flow("first", ONE), own[:1])
        self.threads[ONE]["turns"].append(turn("$wrap"))
        self.db[ONE]["archived"] = True
        with patch.object(roll_call.ds, "find", return_value=self.parent), \
             patch.object(roll_call, "children_of", return_value=[]), \
             patch.object(roll_call.sm, "transcript_path", return_value=""), \
             patch.object(roll_call, "BG_TASKS", return_value=[]), \
             patch.object(roll_call, "child_commits", return_value=[]):
            plan = roll_call.close_plan(PARENT, self.roots)
            self.assertFalse(plan["closable"])
            row, = plan["codex_children"]
            self.assertEqual(row["state"], "held")
            self.assertTrue(row["check"]["archived"])
            self.assertFalse(row["check"]["closable"])
            text = roll_call.render_close_plan(plan)
            self.assertIn("old-requester", text)
            self.assertNotIn(f"archive {ONE}", text)
            self.assertNotIn(f"wrap {ONE}", text)

            closed = dict(own[-1], kind="abandoned", event_id="closed-old-requester", reply_to="old-requester")
            self.write([own[0], closed])
            plan = roll_call.close_plan(PARENT, self.roots)
            self.assertTrue(plan["closable"])
            self.assertEqual(plan["codex_children"], [])

    def test_hooks_keep_exact_parent_and_report_each_stage_once(self):
        self.write(flow("due", ONE), flow("foreign", TWO, requester=OTHER))
        stop_state = str(self.root / "stops.json")
        with patch.object(roll_call.ds, "find", return_value=self.parent), \
             patch.object(roll_call, "finished", return_value=[]), \
             patch.object(roll_call, "children_of", return_value=[]), \
             patch.object(roll_call, "_state_file", return_value=stop_state):
            self.assertIn(ONE, roll_call.hook_stop({}, self.roots, "", "block"))
            self.assertEqual(roll_call.hook_stop({}, self.roots, "", "block"), "")
            # Board request IDs must have the real CLI format for the accept hook to select the request.
            rid = "20260101T000000Z-claude-aaaaaa"
            self.write(flow(rid, ONE))
            hook = {"tool_name": "Bash", "tool_input": {"command": f"python3 board.py accept --request {rid}"}}
            self.assertIn(ONE, roll_call.hook_accept(hook, self.roots, ""))
            self.assertNotIn(TWO, roll_call.hook_accept(hook, self.roots, ""))


if __name__ == "__main__":
    unittest.main()
