import unittest

from errand.services.rules import (
    ActionForbidden, InvalidTransition, OrderState, Viewer,
    assert_transition, assert_user_action, next_statuses,
)


class OrderStateTests(unittest.TestCase):
    owner = Viewer(11)
    runner = Viewer(21)
    outsider = Viewer(22)
    admin = Viewer(31, is_admin=True)

    def task(self, status):
        return OrderState(status, requester_id=11, runner_id=None if status == "open" else 21)

    def test_normal_order_flow(self):
        for source, target, action, actor in (
            ("open", "matched", "accept_bid", self.owner),
            ("matched", "purchasing", "advance", self.runner),
            ("purchasing", "delivering", "advance", self.runner),
            ("delivering", "completed", "advance", self.owner),
        ):
            with self.subTest(source=source):
                assert_transition(source, target)
                assert_user_action(self.task(source), actor, action, target)

    def test_stepper_matches_actor_and_stage(self):
        for status, actor, expected in (
            ("matched", self.runner, ["purchasing"]),
            ("purchasing", self.runner, ["delivering"]),
            ("delivering", self.owner, ["completed"]),
        ):
            for viewer in (self.owner, self.runner, self.outsider, self.admin):
                with self.subTest(status=status, viewer=viewer):
                    self.assertEqual(next_statuses(self.task(status), viewer),
                                     expected if viewer == actor else [])
                    if viewer != actor:
                        with self.assertRaises(PermissionError):
                            assert_user_action(self.task(status), viewer, "advance", expected[0])

    def test_reject_skips_backwards_repeated_or_unknown_status(self):
        for source, target in (("open", "completed"), ("matched", "delivering"),
                               ("purchasing", "purchasing"), ("delivering", "matched"),
                               ("new", "matched"), ("matched", "new")):
            with self.subTest(source=source, target=target), self.assertRaises(InvalidTransition):
                assert_transition(source, target)

    def test_terminal_states_have_no_exit(self):
        for source in ("completed", "expired", "cancelled"):
            self.assertEqual(next_statuses(self.task(source), self.owner), [])
            for target in ("open", "matched", "purchasing", "delivering", "completed",
                           "expired", "cancelled", "disputed"):
                with self.subTest(source=source, target=target), self.assertRaises(InvalidTransition):
                    assert_transition(source, target)

    def test_cancellation_expiry_and_selection_have_separate_actions(self):
        task = self.task("open")
        self.assertEqual(next_statuses(task, self.owner), [])
        assert_user_action(task, self.owner, "cancel", "cancelled")
        assert_transition("open", "expired")
        for target in ("matched", "cancelled", "expired"):
            with self.subTest(target=target), self.assertRaises(InvalidTransition):
                assert_user_action(task, self.owner, "advance", target)
        with self.assertRaises(PermissionError):
            assert_user_action(task, self.admin, "expire", "expired")
        for action, target in (("cancel", "cancelled"), ("accept_bid", "matched")):
            with self.assertRaises(PermissionError):
                assert_user_action(task, self.outsider, action, target)

    def test_only_order_parties_can_open_dispute(self):
        for source in ("open", "matched", "purchasing", "delivering"):
            task = self.task(source)
            assert_user_action(task, self.owner, "open_dispute", "disputed")
            if task.runner_id is not None:
                assert_user_action(task, self.runner, "open_dispute", "disputed")
            with self.assertRaises(PermissionError):
                assert_user_action(task, self.outsider, "open_dispute", "disputed")
        with self.assertRaises(InvalidTransition):
            assert_transition("disputed", "disputed")

    def test_dispute_resolution_requires_admin_and_separate_endpoint(self):
        task = self.task("disputed")
        self.assertEqual(next_statuses(task, self.admin), [])
        for target in ("cancelled", "completed"):
            assert_user_action(task, self.admin, "resolve_dispute", target)
            with self.assertRaises(PermissionError):
                assert_user_action(task, self.owner, "resolve_dispute", target)
            with self.assertRaises(InvalidTransition):
                assert_user_action(task, self.admin, "advance", target)

    def test_only_open_orders_can_be_cancelled_by_the_requester(self):
        assert_user_action(self.task("open"), self.owner, "cancel", "cancelled")
        with self.assertRaises(InvalidTransition):
            assert_transition("matched", "cancelled")
        for source in ("matched", "purchasing", "delivering", "completed",
                       "expired", "cancelled", "disputed"):
            with self.subTest(source=source), self.assertRaises(InvalidTransition):
                assert_user_action(self.task(source), self.owner, "cancel", "cancelled")
        with self.assertRaises(ActionForbidden):
            assert_user_action(self.task("matched"), self.outsider, "cancel", "cancelled")
        self.assertNotIn("cancelled", next_statuses(self.task("matched"), self.owner))
