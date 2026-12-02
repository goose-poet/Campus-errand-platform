"""Pure bidding rules for authenticated users. No ORM, HTTP, or wallet operations."""

from datetime import datetime

from .rules import InvalidTransition, OrderState, Viewer, assert_user_action


class BidRuleViolation(ValueError):
    """A confirmed rule failed. The API layer owns the HTTP error mapping."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def validate_bid(
    *,
    runner_id: int,
    requester_id: int,
    runner_status: str,
    credit_score: int,
    task_status: str,
    already_bid: bool,
    now: datetime,
    deadline: datetime,
    reward_cents: int,
    eta_minutes: int | None = None,
    quoted_fee_cents: int | None = None,
    message: str = "",
) -> None:
    """Validate one submission against a snapshot; uniqueness at write time belongs to the DB.

    The caller supplies comparable timestamps in the same time basis. No default
    quote, deadline rounding, or HTTP status is inferred here.
    """
    if runner_id == requester_id:
        raise BidRuleViolation("self_bid")
    if runner_status != "approved":
        raise BidRuleViolation("runner_not_approved")
    if credit_score < 60:
        raise BidRuleViolation("low_credit")
    if task_status != "open":
        raise BidRuleViolation("task_not_open")
    if already_bid:
        raise BidRuleViolation("duplicate_bid")
    if now >= deadline:
        raise BidRuleViolation("deadline_passed")

    # JSON booleans are not amounts or durations, even though bool subclasses int.
    if type(eta_minutes) is not int or not 1 <= eta_minutes <= 600:
        raise BidRuleViolation("invalid_eta")
    if not isinstance(message, str) or len(message) > 255:
        raise BidRuleViolation("invalid_message")
    try:
        message.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise BidRuleViolation("invalid_message") from exc
    if quoted_fee_cents is not None:
        if type(quoted_fee_cents) is not int or quoted_fee_cents <= 0:
            raise BidRuleViolation("invalid_quote")
        if quoted_fee_cents > reward_cents:
            raise BidRuleViolation("quote_above_reward")


def can_view_bid(*, viewer_id: int, requester_id: int, runner_id: int) -> bool:
    """Visibility of a single bid, independent of list or pagination format."""
    return viewer_id == requester_id or viewer_id == runner_id


def validate_selection(
    *, viewer_id: int, requester_id: int, task_status: str, bid_status: str
) -> None:
    """Check selection eligibility; the write must still verify state atomically."""
    try:
        assert_user_action(OrderState(task_status, requester_id, None),
                           Viewer(viewer_id), "accept_bid", "matched")
    except PermissionError as exc:
        raise BidRuleViolation("not_requester") from exc
    except InvalidTransition as exc:
        # Preserve the existing owner-first error for private selection requests.
        reason = "not_requester" if viewer_id != requester_id else "task_not_open"
        raise BidRuleViolation(reason) from exc
    if bid_status != "pending":
        raise BidRuleViolation("bid_not_pending")
