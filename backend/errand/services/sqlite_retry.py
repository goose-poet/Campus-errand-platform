"""Local utilities shared by C's services."""

import sqlite3
from collections.abc import Callable
from time import sleep
from typing import TypeVar

try:
    from django.db.utils import OperationalError as DjangoOperationalError
except ModuleNotFoundError as exc:
    if exc.name != "django":
        raise
    _OPERATIONAL_ERRORS = (sqlite3.OperationalError,)
else:
    _OPERATIONAL_ERRORS = (sqlite3.OperationalError, DjangoOperationalError)

_T = TypeVar("_T")
_LOCK_BACKOFF = (0.05, 0.1, 0.2, 0.4)


def retry_on_locked(operation: Callable[[], _T], *, wait: Callable[[float], None] = sleep) -> _T:
    """Retry a complete SQLite transaction after it has exited and rolled back.

    The callable owns the outermost transaction. Keep non-transactional side
    effects outside the retry loop. The connection's busy timeout is separate.
    """
    attempt = 0
    while True:
        try:
            return operation()
        except _OPERATIONAL_ERRORS as error:
            cause = error if isinstance(error, sqlite3.OperationalError) else error.__cause__
            if not isinstance(cause, sqlite3.OperationalError):
                raise
            # Extended SQLite result codes have the primary result in the low byte.
            primary = getattr(cause, "sqlite_errorcode", 0) & 0xFF
            if primary not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or attempt == len(_LOCK_BACKOFF):
                raise
            wait(_LOCK_BACKOFF[attempt])
            attempt += 1
