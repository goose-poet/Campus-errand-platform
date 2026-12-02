"""F01/F02 input checks. Registration policy, persistence and tokens belong to the API."""

from collections.abc import Callable, Mapping
from typing import TypeVar

_User = TypeVar("_User")


class AccountInputError(ValueError):
    """Safe public message; never include submitted values."""


class InvalidCredentials(AccountInputError):
    """The authentication provider rejected this combination of credentials."""


def _required(payload: Mapping, name: str) -> str:
    value = payload.get(name)
    if not isinstance(value, str) or not value or (name != "password" and not value.strip()):
        raise AccountInputError(f"{name} 必须为非空文本")
    return value


def login_inputs(payload: Mapping) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise AccountInputError("请求体必须为对象")
    return {name: _required(payload, name) for name in ("username", "password")}


def registration_inputs(payload: Mapping) -> dict[str, str]:
    """Extract client-owned registration fields; do not infer school or password policy."""
    result = login_inputs(payload)
    email = _required(payload, "email")
    local, separator, domain = email.partition("@")
    if not separator or not local or not domain or "@" in domain or any(c.isspace() for c in email):
        raise AccountInputError("email 格式无效")
    result["email"] = email
    phone = payload.get("phone")
    if phone is not None:
        if not isinstance(phone, str):
            raise AccountInputError("phone 必须为文本")
        result["phone"] = phone
    return result


def authenticate_login(payload: Mapping, authenticate: Callable[..., _User | None]) -> _User:
    """Use the configured backend's single authentication outcome, without a separate user lookup."""
    user = authenticate(**login_inputs(payload))
    if user is None:
        raise InvalidCredentials("用户名或密码错误")
    return user
