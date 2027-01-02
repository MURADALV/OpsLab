"""Turns a failed read into `Missing`."""

from collections.abc import Callable

from opslab.models import Missing, Reason


def read_source[T](name: str, read: Callable[[], T]) -> T | Missing:
    """Call `read`. If it fails, return the reason instead of a value."""
    try:
        return read()
    except PermissionError as error:
        return Missing(Reason.PERMISSION_DENIED, f"{name}: {error.strerror}")
    except OSError as error:
        # The full message is not used, because it can contain an unsanitized path.
        return Missing(Reason.UNAVAILABLE, f"{name}: {error.strerror or type(error).__name__}")
    except (ValueError, LookupError, RuntimeError) as error:
        # psutil and the standard library raise these if a /proc file has unexpected content.
        return Missing(Reason.UNAVAILABLE, f"{name}: {type(error).__name__}")
