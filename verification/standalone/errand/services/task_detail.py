"""Viewer-specific fields for F10, independent of ORM or response serialization."""

from collections.abc import Iterable, Mapping

from .bid_rules import can_view_bid
from .rules import OrderState, Viewer, next_statuses


_BID_FIELDS = ("id", "runner_id", "runner_name", "runner_rating",
               "quoted_fee_cents", "eta_minutes", "status")


def detail_viewer_fields(
    *, task_id: int, task: OrderState, viewer: Viewer, contact_phone: str | None,
    bids: Iterable[Mapping], has_review: bool,
) -> dict:
    """Build the four derived fields from server-side order, bid and review data."""
    owner = viewer.id == task.requester_id
    my_bid = None
    # The owner sees all bids through F16 and cannot bid on their own order.
    if not owner:
        for bid in bids:
            if bid["task_id"] == task_id and can_view_bid(
                viewer_id=viewer.id, requester_id=task.requester_id, runner_id=bid["runner_id"]
            ):
                my_bid = {key: bid[key] for key in _BID_FIELDS if key in bid}
                break
    return {
        "contact_phone": contact_phone if owner or viewer.id == task.runner_id else None,
        "my_bid": my_bid,
        "has_review": has_review,
        "next_statuses": next_statuses(task, viewer),
    }
