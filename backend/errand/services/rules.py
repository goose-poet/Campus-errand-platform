"""Database-independent order state and print rules (S18–S20)."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class OrderState:
    status: str
    requester_id: int
    runner_id: int | None


@dataclass(frozen=True)
class Viewer:
    """Identity and privileges supplied by the server after authentication."""
    id: int
    is_admin: bool = False


class InvalidTransition(ValueError):
    pass


class ActionForbidden(PermissionError):
    """The viewer lacks the required relationship or role for this action."""


# (source, target) -> (owning action, authorized actor).
_TRANSITIONS = {
    ("open", "matched"): ("accept_bid", "requester"),
    ("open", "cancelled"): ("cancel", "requester"),
    ("open", "expired"): ("expire", "system"),
    ("matched", "purchasing"): ("advance", "runner"),
    ("purchasing", "delivering"): ("advance", "runner"),
    ("delivering", "completed"): ("advance", "requester"),
    ("open", "disputed"): ("open_dispute", "party"),
    ("matched", "disputed"): ("open_dispute", "party"),
    ("purchasing", "disputed"): ("open_dispute", "party"),
    ("delivering", "disputed"): ("open_dispute", "party"),
    ("disputed", "cancelled"): ("resolve_dispute", "admin"),
    ("disputed", "completed"): ("resolve_dispute", "admin"),
}


def assert_transition(from_status: str, to_status: str) -> None:
    """S18: check the state pair only. User-facing services also check the action."""
    if (from_status, to_status) not in _TRANSITIONS:
        raise InvalidTransition(f"Cannot move from {from_status} to {to_status}")


def _authorized(task: OrderState, viewer: Viewer, role: str) -> bool:
    requester = viewer.id == task.requester_id
    runner = task.runner_id is not None and viewer.id == task.runner_id
    return ((role == "requester" and requester) or (role == "runner" and runner)
            or (role == "party" and (requester or runner))
            or (role == "admin" and viewer.is_admin))


def assert_user_action(task: OrderState, viewer: Viewer, action: str, to_status: str) -> None:
    """Validate the server-selected action as well as the caller's relationship to the order."""
    if task.status == "matched" and to_status == "cancelled":
        if action != "cancel":
            raise InvalidTransition("This action cannot cancel the task")
        if viewer.id != task.requester_id:
            raise ActionForbidden("Only the publisher can request cancellation")
    assert_transition(task.status, to_status)
    expected_action, role = _TRANSITIONS[task.status, to_status]
    if action != expected_action:
        raise InvalidTransition("This status change belongs to another action")
    if not _authorized(task, viewer, role):
        raise ActionForbidden("The current user may not perform this action")


def next_statuses(task: OrderState, viewer: Viewer) -> list[str]:
    """S20: only the targets the F13 status stepper may submit for this viewer."""
    return [target for (source, target), (action, role) in _TRANSITIONS.items()
            if source == task.status and action == "advance" and _authorized(task, viewer, role)]


_PRICE_PER_SHEET_CENTS = {
    ("A4", "bw"): 20,
    ("A4", "color"): 80,
    ("A3", "bw"): 40,
    ("A3", "color"): 160,
}
_PRINT_FIELDS = (
    "print_pages", "print_copies", "print_color", "print_duplex",
    "print_paper", "print_price_cents",
)


def validate_print_field_scope(category: str, fields: Mapping[str, object]) -> None:
    """Check field applicability only; zero is a value, not an absent field."""
    if category != "print":
        for field in _PRINT_FIELDS:
            if fields.get(field) is not None:
                raise ValueError(f"{field} only applies to print tasks")


def estimate_print_price(
    pages: int, copies: int, color_mode: str, duplex: int, paper_size: str
) -> int:
    """Return the printing cost in cents, rounding duplex sheets per copy."""
    if type(pages) is not int or not 1 <= pages <= 1000:
        raise ValueError("pages must be an integer between 1 and 1000")
    if type(copies) is not int or not 1 <= copies <= 50:
        raise ValueError("copies must be an integer between 1 and 50")
    if color_mode not in ("bw", "color"):
        raise ValueError("color_mode must be bw or color")
    if not isinstance(duplex, int) or duplex not in (0, 1):
        raise ValueError("duplex must be 0 or 1")
    if paper_size not in ("A4", "A3"):
        raise ValueError("paper_size must be A4 or A3")

    sheets_per_copy = (pages + 1) // 2 if duplex else pages
    return sheets_per_copy * copies * _PRICE_PER_SHEET_CENTS[paper_size, color_mode]
