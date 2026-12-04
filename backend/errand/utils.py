"""Shared infrastructure for the API layer.

Three pieces live here because settings.py points at them:

    BusinessError          the service layer's only way to reject a request
    api_exception_handler  turns every error into {code, message, fields?}
    StandardPagination     turns every list into {count, page, page_size, results}

List selectors and transactional services also share the C16 helpers here.

Identifiers stay English; the user-facing ``message`` is Chinese on purpose - the
API contract in the plan shows Chinese text there, and the SPA renders it as-is.

中文：本模块放三样 settings.py 会引用的基础设施——服务层唯一的拒绝方式 `BusinessError`、
把所有错误统一成 `{code, message, fields?}` 的 `api_exception_handler`、把所有列表统一成
`{count, page, page_size, results}` 的 `StandardPagination`。列表查询和事务服务也从这里复用 C16 工具。
标识符保持英文；面向用户的 `message` 故意用中文——方案里的接口契约就是中文文案，前端直接展示。
"""

from datetime import datetime, timezone as dt_timezone

from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from errand.models import TaskLog
from errand.services.sqlite_retry import retry_on_locked as retry_on_locked

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50

# HTTP status implied by each contract code (see the API section of the plan).
# 中文：契约里的错误码对应的 HTTP 状态码。
DEFAULT_STATUS = {
    'VALIDATION_ERROR': status.HTTP_400_BAD_REQUEST,
    'UNAUTHENTICATED': status.HTTP_401_UNAUTHORIZED,
    'FORBIDDEN': status.HTTP_403_FORBIDDEN,
    'NOT_FOUND': status.HTTP_404_NOT_FOUND,
    'INVALID_STATE': status.HTTP_409_CONFLICT,
    'DUPLICATE': status.HTTP_409_CONFLICT,
    'INSUFFICIENT_BALANCE': status.HTTP_422_UNPROCESSABLE_ENTITY,
    'RULE_VIOLATION': status.HTTP_422_UNPROCESSABLE_ENTITY,
    'RATE_LIMITED': status.HTTP_429_TOO_MANY_REQUESTS,
    'SERVER_ERROR': status.HTTP_500_INTERNAL_SERVER_ERROR,
}


class BusinessError(Exception):
    """A rejected business rule, raised by the service layer.

    Views never build error responses by hand: they call a service and let this
    exception plus ``api_exception_handler`` produce the envelope. Keeping the
    status out of the raising code makes the service functions usable from
    management commands (S17) and tests, where HTTP status is meaningless.

    中文：服务层唯一的拒绝方式。视图不手工拼错误响应，而是调用服务层、由本异常与
    `api_exception_handler` 生成统一信封。把状态码从抛出点移走，是为了让同一批服务函数
    能被管理命令（S17）与测试复用——在那里 HTTP 状态码没有意义。
    """

    def __init__(self, code: str, message: str, fields: dict | None = None,
                 status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fields = fields
        self.status_code = status_code or DEFAULT_STATUS.get(
            code, status.HTTP_400_BAD_REQUEST
        )


class StandardPagination(PageNumberPagination):
    """20 rows per page, client may ask for up to 50 via ?page_size=."""

    page_size = DEFAULT_PAGE_SIZE
    page_size_query_param = 'page_size'
    max_page_size = MAX_PAGE_SIZE


def paginate(page=1, page_size=DEFAULT_PAGE_SIZE):
    """Coerce pagination input into the contract's bounds (1..50 per page)."""
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(page_size)
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE
    page_size = min(max(1, page_size), MAX_PAGE_SIZE)
    return page, page_size


def parse_datetime(value):
    """Read a SQLite UTC timestamp or ISO timestamp as an aware datetime."""
    if value is None or value == '':
        return None
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt_timezone.utc)
    return parsed


def escape_like(text: str) -> str:
    """Escape LIKE wildcards so a user typing % cannot widen the search."""
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def log_event(task_id, actor, from_status, to_status, note=None):
    """Append a transition in the caller's transaction."""
    return TaskLog.objects.create(task_id=task_id, actor=actor, from_status=from_status,
                                  to_status=to_status, note=note)


def _flatten_validation(detail):
    """Turn DRF's nested ValidationError detail into {field: 'first message'}."""
    if not isinstance(detail, dict):
        return {'non_field_errors': str(detail)}
    flat = {}
    for field, messages in detail.items():
        if isinstance(messages, (list, tuple)) and messages:
            flat[field] = str(messages[0])
        else:
            flat[field] = str(messages)
    return flat


def api_exception_handler(exc, context):
    """Render every failure through the one envelope the SPA understands.

    Unknown exceptions return None so Django still produces a 500 and logs the
    traceback - silently swallowing them would hide real bugs.

    中文：所有失败都走同一个信封，前端只需处理一种结构。未识别的异常返回 None，让 Django
    照常抛 500 并记录堆栈——把未知异常吞掉会把真 bug 藏起来。
    """
    if isinstance(exc, BusinessError):
        body = {'code': exc.code, 'message': exc.message}
        if exc.fields:
            body['fields'] = exc.fields
        return Response(body, status=exc.status_code)

    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ValidationError):
        code, message = 'VALIDATION_ERROR', 'Invalid request parameters'
        fields = _flatten_validation(exc.detail)
    elif isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        code, message, fields = 'UNAUTHENTICATED', 'Not signed in or the token has expired', None
    elif isinstance(exc, PermissionDenied):
        code, message, fields = 'FORBIDDEN', 'You do not have permission to do this', None
    elif isinstance(exc, NotFound):
        code, message, fields = 'NOT_FOUND', 'Resource not found', None
    elif isinstance(exc, APIException):
        code = getattr(exc, 'default_code', 'error').upper()
        message, fields = str(exc.detail), None
    else:  # pragma: no cover - defensive, DRF already handled the known types
        code, message, fields = 'SERVER_ERROR', 'Internal server error', None

    body = {'code': code, 'message': message}
    if fields:
        body['fields'] = fields
    response.data = body
    return response
