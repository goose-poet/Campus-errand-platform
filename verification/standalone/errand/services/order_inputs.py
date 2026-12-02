"""Local F08/F09/F12 input rules. Persistence and HTTP error mapping belong to callers."""

from collections.abc import Mapping
from datetime import datetime

from .rules import validate_print_field_scope


CATEGORIES = ("food", "medicine", "print", "document", "other")
STATUSES = ("open", "matched", "purchasing", "delivering", "completed", "cancelled", "expired", "disputed")
URGENCIES = ("normal", "urgent")


class QueryPolicyPending(Exception):
    """Ordering or pagination policy not yet fixed by the function specification."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(field)
    return value.strip()


def _integer(value: object, field: str, minimum: int, maximum: int | None = None) -> int:
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        raise ValueError(field)
    return value


def _choice(value: object, field: str, choices: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in choices:
        raise ValueError(field)
    return value


def ordinary_order_escrow(payload: Mapping) -> int:
    """Validate an ordinary new order and return reward + advance budget, in cents.

    The API dispatches print orders to the separate S19 flow. No funds move here.
    """
    title = _text(payload.get("title"), "title")
    if not 2 <= len(title) <= 120:
        raise ValueError("title")
    category = _choice(payload.get("category"), "category", CATEGORIES)
    if category == "print":
        raise ValueError("category: 文印订单须走 S19")
    validate_print_field_scope(category, payload)
    _choice(payload.get("urgency", "normal"), "urgency", URGENCIES)
    for name in ("pickup_location", "dropoff_location"):
        _text(payload.get(name), name)
    for name in ("description", "contact_phone"):
        if payload.get(name) is not None and not isinstance(payload[name], str):
            raise ValueError(name)
    deadline = _text(payload.get("deadline"), "deadline")
    try:
        datetime.fromisoformat(deadline)
    except ValueError as exc:
        raise ValueError("deadline") from exc
    # fromisoformat also accepts a date alone; the contract calls for a datetime.
    if not any(separator in deadline for separator in ("T", "t", " ")):
        raise ValueError("deadline")

    reward = _integer(payload.get("reward_cents"), "reward_cents", 100, 50000)
    budget = _integer(payload.get("est_cost_cents", 0), "est_cost_cents", 0, 200000)
    items = payload.get("items", [])
    if not isinstance(items, list):
        raise ValueError("items")
    for i, item in enumerate(items):
        prefix = f"items[{i}]"
        if not isinstance(item, Mapping):
            raise ValueError(prefix)
        _text(item.get("item_name"), f"{prefix}.item_name")
        _integer(item.get("quantity"), f"{prefix}.quantity", 1, 99)
        _integer(item.get("unit_price_cents"), f"{prefix}.unit_price_cents", 0)
        if item.get("note") is not None and not isinstance(item["note"], str):
            raise ValueError(f"{prefix}.note")
    return reward + budget


def _page_number(value: object, field: str) -> int:
    if isinstance(value, str) and value.removeprefix("-").isascii() and value.removeprefix("-").isdecimal():
        value = int(value)
    if type(value) is not int:
        raise ValueError(field)
    if value < 1:
        raise QueryPolicyPending(f"{field}: 越界收敛策略待确认")
    return value


def _list_filters(params: Mapping) -> dict:
    result = {}
    if "status" in params:
        result["status"] = _choice(params["status"], "status", STATUSES)
    if "page" in params:
        result["page"] = _page_number(params["page"], "page")
    return result


def board_filters(params: Mapping) -> dict:
    """Parse explicit F08 filters; q_like is a bound LIKE fragment using backslash ESCAPE."""
    result = _list_filters(params)
    for key, choices in (("category", CATEGORIES), ("urgency", URGENCIES)):
        if key in params:
            result[key] = _choice(params[key], key, choices)
    if "q" in params:
        keyword = params["q"]
        if not isinstance(keyword, str):
            raise ValueError("q")
        result["q_like"] = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    if "page_size" in params:
        result["page_size"] = _page_number(params["page_size"], "page_size")
    if "sort" in params:
        raise QueryPolicyPending("sort: 可选排序值待确认")
    return result


def mine_filters(params: Mapping) -> dict:
    """F12 resolves identity from the authenticated viewer, not a supplied user ID."""
    return {**_list_filters(params), "role": _choice(params.get("role"), "role", ("requester", "runner"))}


def page_result(count: int, page: int, page_size: int, results: list) -> dict:
    """Format an already-resolved page. The selector supplies count and rows."""
    return {"count": count, "page": page, "page_size": page_size, "results": results}
