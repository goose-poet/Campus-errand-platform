import unittest
from datetime import datetime, timedelta, timezone

from errand.services.bid_rules import (
    BidRuleViolation, can_view_bid, validate_bid, validate_selection,
)


class BidRulesTests(unittest.TestCase):
    now = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)

    def bid_inputs(self):
        return dict(
            runner_id=21, requester_id=11, runner_status="approved", credit_score=60,
            task_status="open", already_bid=False, now=self.now,
            deadline=self.now + timedelta(minutes=1), reward_cents=500,
            quoted_fee_cents=450, eta_minutes=15,
        )

    def submit(self, **changes):
        return validate_bid(**(self.bid_inputs() | changes))

    def rejected(self, reason, **changes):
        with self.assertRaises(BidRuleViolation) as caught:
            self.submit(**changes)
        self.assertEqual(caught.exception.reason, reason)

    def test_valid_bid_and_inclusive_boundaries(self):
        for eta in (1, 15, 600):
            with self.subTest(eta=eta):
                self.submit(eta_minutes=eta, quoted_fee_cents=500, message="字" * 255)

    def test_runner_eligibility(self):
        self.rejected("self_bid", runner_id=11)
        self.rejected("runner_not_approved", runner_status="pending")
        self.rejected("low_credit", credit_score=59)

    def test_eligible_runner_can_bid_below_reward_without_message(self):
        # B01: the example's 450-cent bid, with the optional message omitted.
        self.submit(credit_score=80, quoted_fee_cents=450)

    def test_duplicate_and_closed_order(self):
        self.rejected("duplicate_bid", already_bid=True)
        for status in ("matched", "purchasing", "delivering", "completed",
                       "cancelled", "expired", "disputed"):
            with self.subTest(status=status):
                self.rejected("task_not_open", task_status=status)

    def test_eta_required_and_in_integer_range(self):
        for eta in (None, 0, 601, True, 1.5):
            with self.subTest(eta=eta):
                self.rejected("invalid_eta", eta_minutes=eta)

    def test_omitting_eta_rejects_bid(self):
        inputs = self.bid_inputs()
        del inputs["eta_minutes"]
        with self.assertRaises(BidRuleViolation) as caught:
            validate_bid(**inputs)
        self.assertEqual(caught.exception.reason, "invalid_eta")

    def test_message_limit(self):
        self.rejected("invalid_message", message="字" * 256)

    def test_quote_must_be_integer_cents_within_reward(self):
        self.rejected("quote_above_reward", quoted_fee_cents=501)
        self.submit(quoted_fee_cents=1)
        for quote in (4.5, True, -1, 0):
            with self.subTest(quote=quote):
                self.rejected("invalid_quote", quoted_fee_cents=quote)

    def test_strictly_after_deadline(self):
        self.rejected("deadline_passed", deadline=self.now - timedelta(microseconds=1))

    def test_strictly_before_deadline_is_still_open_for_bids(self):
        self.submit(deadline=self.now + timedelta(microseconds=1))

    def test_exactly_at_deadline_is_closed(self):
        self.rejected("deadline_passed", deadline=self.now)

    def test_optional_quote_may_be_absent(self):
        inputs = self.bid_inputs()
        del inputs["quoted_fee_cents"]
        validate_bid(**inputs)
        self.submit(quoted_fee_cents=None)

    def test_publisher_sees_both_bids_runner_only_own(self):
        bids = [(701, 21), (702, 22)]
        for viewer, expected in ((11, [701, 702]), (21, [701]), (22, [702]), (23, [])):
            with self.subTest(viewer=viewer):
                visible = [bid for bid, runner in bids if
                           can_view_bid(viewer_id=viewer, requester_id=11, runner_id=runner)]
                self.assertEqual(visible, expected)

    def test_only_publisher_can_select_pending_bid_on_open_task(self):
        valid = dict(viewer_id=11, requester_id=11, task_status="open", bid_status="pending")
        validate_selection(**valid)
        for changes, reason in (({"viewer_id": 22}, "not_requester"),
                                ({"task_status": "matched"}, "task_not_open"),
                                ({"bid_status": "accepted"}, "bid_not_pending"),
                                ({"bid_status": "rejected"}, "bid_not_pending")):
            with self.subTest(changes=changes), self.assertRaises(BidRuleViolation) as caught:
                validate_selection(**(valid | changes))
            self.assertEqual(caught.exception.reason, reason)

    def test_matched_order_cannot_reselect_winner_or_switch_to_loser(self):
        # A02: actual states after selection; do not prescribe check order.
        for status in ("accepted", "rejected"):
            with self.subTest(bid_status=status), self.assertRaises(BidRuleViolation):
                validate_selection(viewer_id=11, requester_id=11,
                                   task_status="matched", bid_status=status)
