import unittest

from errand.services.rules import OrderState, Viewer
from errand.services.task_detail import detail_viewer_fields


class DetailVisibilityTests(unittest.TestCase):
    bids = [
        {"task_id": 102, "id": 801, "runner_id": 21, "status": "pending"},
        {"task_id": 101, "id": 701, "runner_id": 21, "status": "accepted",
         "internal_note": "not a public field"},
        {"task_id": 101, "id": 702, "runner_id": 22, "status": "rejected"},
    ]

    def detail(self, viewer_id, status="delivering", reviewed=False):
        return detail_viewer_fields(task_id=101, task=OrderState(status, 11, 21),
                                    viewer=Viewer(viewer_id), contact_phone="TEST-PHONE",
                                    bids=self.bids, has_review=reviewed)

    def test_requester_can_confirm_but_has_no_personal_bid(self):
        self.assertEqual(self.detail(11), dict(contact_phone="TEST-PHONE", my_bid=None,
                                               next_statuses=["completed"], has_review=False))

    def test_runner_sees_contact_own_bid_and_next_step(self):
        result = self.detail(21, "matched")
        self.assertEqual(result["contact_phone"], "TEST-PHONE")
        self.assertEqual(result["my_bid"], {"id": 701, "runner_id": 21, "status": "accepted"})
        self.assertEqual(result["next_statuses"], ["purchasing"])

    def test_unsuccessful_bidder_sees_only_personal_bid(self):
        result = self.detail(22)
        self.assertIsNone(result["contact_phone"])
        self.assertEqual(result["my_bid"]["id"], 702)
        self.assertEqual(result["next_statuses"], [])

    def test_unrelated_viewer_has_no_contact_bid_or_actions(self):
        self.assertEqual(self.detail(23), dict(contact_phone=None, my_bid=None,
                                               next_statuses=[], has_review=False))

    def test_review_flag_reflects_the_order_even_after_completion(self):
        for viewer in (11, 21, 22, 23):
            self.assertTrue(self.detail(viewer, "completed", reviewed=True)["has_review"])
            self.assertEqual(self.detail(viewer, "completed")["next_statuses"], [])
