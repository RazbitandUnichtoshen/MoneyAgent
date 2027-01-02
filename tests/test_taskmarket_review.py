import unittest
from datetime import datetime, timezone
from moneyagent.taskmarket_review import review_task

TASK_ID = "0x" + "a" * 64
NOW = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)

def detail(**changes):
    row = {
        "id": TASK_ID, "status": "open", "mode": "bounty", "phase": "active",
        "submissionWindowOpen": True, "taskVisibility": "public",
        "identity": [], "verifiedBy": [], "payoutGate": None,
        "expiryTime": "2026-12-27T10:00:00Z", "reward": "12500000",
        "netReward": "12500000", "platformFeeBps": 0,
        "submissionCount": 2, "recentActivityCount": 1,
    }
    row.update(changes)
    return row

class TaskmarketReviewTests(unittest.TestCase):
    def test_accepts_only_fresh_public_active_bounty(self):
        result = review_task({"id": TASK_ID, "currency": "USDC"}, detail(), NOW)
        self.assertEqual(result["decision"], "eligible_for_manual_review")
        self.assertEqual(result["economics"]["net_reward"], "12.5")
        self.assertIsNone(result["economics"]["hourly_net"])
        self.assertIsNone(result["economics"]["win_probability"])

    def test_rejects_stale_status_with_expired_phase(self):
        result = review_task({"id": TASK_ID}, detail(phase="awaiting_settlement"), NOW)
        self.assertIn("phase_not_active_or_unknown", result["reasons"])

    def test_rejects_deadline_without_timezone_instead_of_crashing(self):
        result = review_task(
            {"id": TASK_ID},
            detail(expiryTime="2026-12-27T10:00:00"),
            NOW,
        )
        self.assertEqual(result["decision"], "reject")
        self.assertIn("deadline_timezone_missing", result["reasons"])

    def test_rejects_closed_submission_window_even_if_status_open(self):
        result = review_task({"id": TASK_ID}, detail(submissionWindowOpen=False), NOW)
        self.assertIn("submission_window_not_open_or_unknown", result["reasons"])

    def test_rejects_private_or_identity_gated_tasks(self):
        result = review_task({"id": TASK_ID}, detail(taskVisibility="private", identity=["erc8004:identity:registered"]), NOW)
        self.assertIn("task_not_confirmed_public", result["reasons"])
        self.assertIn("identity_requirements_present", result["reasons"])

    def test_unknown_fields_are_not_assumed_safe(self):
        result = review_task({"id": TASK_ID}, detail(phase=None, submissionWindowOpen=None, identity=None, verifiedBy=None), NOW)
        self.assertEqual(result["decision"], "reject")
        self.assertIn("identity_unknown", result["reasons"])
        self.assertIsNone(result["economics"]["net_reward"])

    def test_rejects_detail_for_different_task(self):
        result = review_task({"id": TASK_ID}, detail(id="0x" + "b" * 64), NOW)
        self.assertEqual(result["decision"], "reject")
        self.assertEqual(result["reasons"], ["detail_id_mismatch"])


    def test_warns_when_gross_net_and_fee_fields_disagree(self):
        result = review_task(
            {"id": TASK_ID, "currency": "USDC"},
            detail(reward="10000000", netReward="8500000", platformFeeBps=1000),
            NOW,
        )
        self.assertIn("reward_net_fee_fields_inconsistent", result["warnings"])
        self.assertEqual(result["economics"]["net_reward"], "8.5")

    def test_does_not_treat_boolean_fee_as_zero_basis_points(self):
        result = review_task({"id": TASK_ID}, detail(platformFeeBps=True), NOW)
        self.assertIsNone(result["economics"]["platform_fee_bps"])

    def test_report_uses_real_line_breaks_and_lists_reasons(self):
        item = {"task": {"title": "Sample", "url": "https://taskmarket.dev/tasks/" + TASK_ID},
                "review": {"decision": "reject", "reasons": ["deadline_passed"],
                           "economics": {"net_reward": None, "currency": "USDC"}}}
        from moneyagent.taskmarket_review import render_review_report
        report = render_review_report([item])
        self.assertIn("\n## Sample", report)
        self.assertIn("deadline_passed", report)
        self.assertNotIn("\\\\n## Sample", report)


    def test_malformed_or_closed_payout_gate_fails_closed(self):
        for gate in ("unexpected", {}, {"open": False}):
            with self.subTest(gate=gate):
                result = review_task({"id": TASK_ID}, detail(payoutGate=gate), NOW)
                self.assertEqual(result["decision"], "reject")
                self.assertIn("payout_gate_closed_or_unknown", result["reasons"])

    def test_explicit_null_payout_gate_means_no_gate(self):
        result = review_task({"id": TASK_ID}, detail(payoutGate=None), NOW)
        self.assertEqual(result["decision"], "eligible_for_manual_review")

    def test_incomplete_open_payout_gate_fails_closed(self):
        # open=true alone is not enough: the documented object is incomplete.
        result = review_task({"id": TASK_ID}, detail(payoutGate={"open": True}), NOW)
        self.assertEqual(result["decision"], "reject")
        self.assertIn("payout_gate_closed_or_unknown", result["reasons"])

    def test_payout_gate_requires_boolean_state_fields(self):
        gate = {
            "hook": "0x" + "1" * 40, "gatingTaskId": None, "deadline": 1798365600,
            "gatingPaid": "false", "open": True, "maxDeadline": 1813917600,
            "gatingFailed": False, "relinked": False,
        }
        result = review_task({"id": TASK_ID}, detail(payoutGate=gate), NOW)
        self.assertEqual(result["decision"], "reject")
        self.assertIn("payout_gate_closed_or_unknown", result["reasons"])


    def test_payout_gate_rejects_invalid_hook_and_deadline_types(self):
        base = {
            "hook": "0x" + "1" * 40, "gatingTaskId": None,
            "deadline": 1798365600, "maxDeadline": 1813917600,
            "gatingPaid": False, "gatingFailed": False,
            "relinked": False, "open": True,
        }
        for changes in (
            {"hook": "not-an-address"},
            {"deadline": "1798365600"},
            {"deadline": True},
            {"maxDeadline": 1790000000},
            {"gatingTaskId": "0x1234"},
        ):
            with self.subTest(changes=changes):
                gate = {**base, **changes}
                result = review_task({"id": TASK_ID}, detail(payoutGate=gate), NOW)
                self.assertEqual(result["decision"], "reject")
                self.assertIn("payout_gate_closed_or_unknown", result["reasons"])

    def test_missing_payout_gate_is_unknown_and_public_submission_is_warned(self):
        row = detail(submissionVisibility="public", requesterSelfAwardCount=2)
        row.pop("payoutGate")
        result = review_task({"id": TASK_ID}, row, NOW)
        self.assertIn("payout_gate_unknown", result["reasons"])
        self.assertIn("submissions_publicly_visible", result["warnings"])
        self.assertIn("requester_self_awards_present", result["warnings"])

if __name__ == "__main__":
    unittest.main()
