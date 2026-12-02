"""The §4.5 HTTP error envelope, for views to use when they are connected."""

from .services.account_inputs import AccountInputError
from .services.bid_rules import BidRuleViolation
from .services.rules import ActionForbidden, InvalidTransition


_STATUS = {
    "VALIDATION_ERROR": 400, "UNAUTHENTICATED": 401, "FORBIDDEN": 403,
    "NOT_FOUND": 404, "INVALID_STATE": 409, "DUPLICATE": 409,
    "INSUFFICIENT_BALANCE": 422, "RULE_VIOLATION": 422,
}
_BID_ERRORS = {
    "self_bid": ("FORBIDDEN", "不能给自己发布的订单投标。"),
    "duplicate_bid": ("DUPLICATE", "你已对这张订单投过标。"),
    "task_not_open": ("INVALID_STATE", "订单不在招募中。"),
    "bid_not_pending": ("INVALID_STATE", "该投标已失效。"),
    "not_requester": ("FORBIDDEN", "仅发布者可选人。"),
    "invalid_eta": ("VALIDATION_ERROR", "预计时间必须是 1 到 600 的整数分钟。"),
    "invalid_quote": ("VALIDATION_ERROR", "报价格式无效。"),
    "invalid_message": ("VALIDATION_ERROR", "投标留言格式无效或超过 255 字。"),
    "low_credit": ("RULE_VIOLATION", "信用分不足。"),
    "runner_not_approved": ("RULE_VIOLATION", "跑腿员尚未获得认证。"),
    "deadline_passed": ("RULE_VIOLATION", "订单投标已截止。"),
    "quote_above_reward": ("RULE_VIOLATION", "报价超过订单悬赏。"),
}


def error_response(code: str, message: str, *, fields: dict | None = None) -> tuple[int, dict]:
    body = {"code": code, "message": message}
    if fields is not None:
        body["fields"] = fields
    return _STATUS[code], body


def rule_error_response(error: Exception) -> tuple[int, dict] | None:
    """Return None for errors outside the domain contract."""
    if isinstance(error, AccountInputError):
        return error_response("VALIDATION_ERROR", str(error))
    if isinstance(error, BidRuleViolation):
        mapped = _BID_ERRORS.get(error.reason)
        return error_response(*mapped) if mapped else None
    if isinstance(error, InvalidTransition):
        return error_response("INVALID_STATE", str(error))
    if isinstance(error, ActionForbidden):
        return error_response("FORBIDDEN", str(error))
    return None
