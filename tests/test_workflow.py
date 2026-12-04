import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import ThreadingHTTPServer, make_handler
from workflow import RuleError, Store

TODAY = date(2026, 12, 4)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Path(self.folder.name) / "test.sqlite3"
        self.store = Store(self.db, today=lambda: TODAY)
        self.store.initialize()

    def detail(self, case_id=1, actor="alex"):
        return self.store.detail(actor, case_id)

    def action(self, action, case_id=1, actor="alex", **data):
        data.setdefault("version", self.detail(case_id, actor)["version"])
        return self.store.mutate(actor, case_id, {"action": action, **data})

    def test_worklist_and_source_trace(self):
        visible = self.store.listing("alex")["cases"]
        self.assertEqual([1, 2, 4, 5], [case["id"] for case in visible])
        self.assertEqual([1, 2, 5], [case["id"] for case in visible if case["reasons"]])
        self.assertEqual("O-1042", self.detail()["reference"])
        self.assertEqual("2026-12-06", self.detail()["date"])
        self.assertIn("Delivery in 2 day(s)", self.detail()["reasons"])

    def test_missing_contact_and_missing_reference_remain_visible(self):
        case_id = self.store.intake("alex", {"kind": "quote", "customer": "Synthetic"})
        reasons = self.detail(case_id)["reasons"]
        self.assertTrue(any("No contact info" in reason for reason in reasons))
        self.assertIn("Missing upstream reference", reasons)
        self.assertIn(case_id, [case["id"] for case in self.store.listing("morgan")["cases"]])
        with self.assertRaisesRegex(RuleError, "captured contact"):
            self.action("draft", case_id, channel="Outlook email")

    def test_one_contact_enables_only_the_matching_channel(self):
        for field, value, channel, unavailable in (
            ("email", "advisor@example.invalid", "Outlook email", "Store phone"),
            ("phone", "555-0100", "Store phone", "Outlook email"),
        ):
            with self.subTest(field=field):
                case_id = self.store.intake("alex", {
                    "kind": "quote", "customer": "Fictional shopper", field: value
                })
                self.assertFalse(any("No contact info" in reason
                                     for reason in self.detail(case_id)["reasons"]))
                with self.assertRaisesRegex(RuleError, "captured contact"):
                    self.action("draft", case_id, channel=unavailable)
                self.action("draft", case_id, channel=channel)
                self.assertEqual(channel, self.detail(case_id)["draft"]["channel"])

    def test_quote_active_promotion_interest_cutoff_and_customer_timeframe(self):
        self.assertIn("Quote eligible · active promotion", self.detail(2)["reasons"])
        self.assertFalse(self.detail(4)["reasons"])
        self.assertIn("Quote eligible · advisor recorded purchase timeframe", self.detail(5)["reasons"])
        self.action("update_fields", 4, last_interest="2026-11-21")
        self.assertIn("Quote eligible · recent customer interest", self.detail(4)["reasons"])
        self.action("update_fields", 4, last_interest="2026-11-20")
        self.assertFalse(self.detail(4)["reasons"])

    def test_changed_date_and_confirmation(self):
        self.action("update_fields", communicated="2026-12-05")
        self.assertIn("Delivery date changed · notify customer", self.detail()["reasons"])
        self.action("outreach", channel="Outlook email", outcome="Reached", confirm_date=True)
        self.assertEqual([], self.detail()["reasons"])

    def test_draft_is_grounded_and_editable_before_human_log(self):
        self.action("draft", channel="Outlook email")
        draft = self.detail()["draft"]
        self.assertEqual("draft", draft["state"])
        self.assertIn("2026-12-06", draft["body"])
        for value in ["2026-12-07", "Taylor", "Jordan@example.invalid", "202-555-0142"]:
            self.assertNotIn(value, draft["body"])
        self.assertFalse(any(event["action"] == "outreach" for event in self.detail()["history"]))
        self.action("outreach", channel="Outlook email", outcome="Reached", use_draft=True,
                    body="Reviewed wording.")
        self.assertEqual("sent", self.detail()["draft"]["state"])
        self.assertEqual("Reviewed wording.", self.detail()["draft"]["body"])
        self.assertEqual("alex", self.detail()["history"][-1]["actor"])

    def test_channel_failure_leaves_approval_pending_then_discard(self):
        self.action("draft", channel="Outlook email")
        self.action("outreach", channel="Outlook email", outcome="Channel failed",
                    use_draft=True, body="Reviewed wording", note="Simulated Outlook failure")
        self.assertEqual("draft", self.detail()["draft"]["state"])
        self.action("discard")
        self.assertEqual("discarded", self.detail()["draft"]["state"])

    def test_unanswered_store_call_does_not_mark_script_as_sent(self):
        self.action("draft", 3, "sam", channel="Store phone")
        self.action("outreach", 3, "sam", channel="Store phone", outcome="No answer",
                    use_draft=True, body="Reviewed script.")
        self.assertEqual("draft", self.detail(3, "sam")["draft"]["state"])

    def test_drafting_failure_preserves_worklist_and_manual_action(self):
        def unavailable(case, channel):
            raise RuntimeError("simulated generator outage")
        self.store.drafter = unavailable
        with self.assertRaisesRegex(RuleError, "Drafting is unavailable"):
            self.action("draft", channel="Outlook email")
        self.assertIsNone(self.detail()["draft"])
        self.assertEqual(["Delivery in 2 day(s)"], self.detail()["reasons"])
        self.action("outreach", channel="Outlook email", outcome="No answer")
        self.assertEqual("No answer", self.detail()["history"][-1]["detail"]["outcome"])

    def test_coverage_and_repeat_warning(self):
        with self.assertRaisesRegex(RuleError, "outside"):
            self.detail(actor="sam")
        with self.assertRaisesRegex(RuleError, "Supervisor"):
            self.store.coverage("sam", {"owner": "alex", "covering": "sam"})
        self.store.coverage("morgan", {"owner": "alex", "covering": "sam"})
        self.action("outreach", channel="Outlook email", outcome="No answer")
        previous = self.detail(actor="sam")["previous"]
        self.assertEqual("alex", previous["actor"])
        self.assertEqual("Outlook email", previous["detail"]["channel"])
        self.assertTrue(previous["at"])
        with self.assertRaisesRegex(RuleError, "earlier outreach"):
            self.action("outreach", actor="sam", channel="Outlook email", outcome="Reached")
        self.action("outreach", actor="sam", channel="Outlook email", outcome="Reached", acknowledge=True)
        self.assertTrue(self.detail()["history"][-1]["detail"]["duplicate_acknowledged"])
        self.store.coverage("morgan", {"owner": "alex", "covering": ""})
        with self.assertRaisesRegex(RuleError, "outside"):
            self.detail(actor="sam")

    def test_supervisor_policy_changes_are_versioned(self):
        policy = {"lead_days": "1", "rationale": "Demonstrate a smaller window"}
        with self.assertRaisesRegex(RuleError, "Supervisor"):
            self.store.approve_policy("alex", policy)
        self.store.approve_policy("morgan", policy)
        self.assertEqual(2, self.store.listing("morgan")["policy"]["version"])
        self.assertEqual([], self.detail()["reasons"])

    def test_stale_concurrent_writes_and_history_atomicity(self):
        version = self.detail()["version"]
        barrier = threading.Barrier(2)
        def edit(index):
            barrier.wait()
            try:
                self.action("concern", note=str(index), version=version)
                return 200
            except RuleError as exc:
                return exc.status
        with ThreadPoolExecutor(2) as executor:
            self.assertEqual([200, 409], sorted(executor.map(edit, range(2))))
        self.assertEqual(["intake", "concern"], [event["action"] for event in self.detail()["history"]])

    def test_concern_audit_and_case_closure(self):
        self.action("concern", note="Customer reports a missing part.")
        self.action("outreach", channel="Outlook email", outcome="Escalated", note="Supervisor decides next step.")
        self.assertIn("Escalated for supervisor review", self.detail(actor="morgan")["reasons"])
        with self.assertRaisesRegex(RuleError, "resolve"):
            self.action("close", terminal="resolved", note="Premature closure")
        self.action("resolve_concern", note="Advisor verified replacement part.")
        self.action("close", terminal="resolved", note="Customer confirmed resolution.")
        case = self.detail()
        self.assertEqual("closed", case["status"])
        self.assertEqual(["intake", "concern", "outreach", "resolve_concern", "close"],
                         [event["action"] for event in case["history"]])
        self.assertEqual([], Store(self.db).detail("alex", 1)["reasons"])
        with self.assertRaises(sqlite3.IntegrityError):
            with self.store.connection(write=True) as conn:
                conn.execute("DELETE FROM history WHERE case_id=1")

    def test_http_entry_point_role_and_channel_guards(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.store)) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                root = f"http://127.0.0.1:{server.server_port}"
                with urlopen(root) as response:
                    self.assertIn(b"FollowThrough", response.read())
                with self.assertRaises(HTTPError) as err:
                    urlopen(root + "/api/cases/1")
                self.assertEqual(403, err.exception.code)
                err.exception.close()
                bad = Request(root + "/api/cases/1",
                              json.dumps({"action": "outreach", "version": 1, "channel": "Personal phone"}).encode(),
                              {"X-Demo-Role": "alex", "Content-Type": "application/json"})
                with self.assertRaises(HTTPError) as err:
                    urlopen(bad)
                self.assertEqual(400, err.exception.code)
                err.exception.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
