"""Checks raw measurements.

Each function returns either a usable value or `Missing` with the reason. Values are
never corrected. A collector passes `Missing` if it could not read a value, and None if
the source had no value. The evaluator turns `Missing` into UNKNOWN.
"""

import math
from collections.abc import Sequence
from datetime import UTC, datetime

from opslab.models import LoadAverage, Missing, Reason, Uptime, Usage

type RawNumber = float | Missing | None
type RawText = str | Missing | None

# These filesystems normally report zero inodes, because they have no fixed inode count.
TYPES_WITHOUT_INODE_COUNT = frozenset({"btrfs", "vfat", "exfat"})

# The last second that datetime can represent.
MAX_TIMESTAMP = 253_402_300_799


def _invalid(detail: str) -> Missing:
    return Missing(Reason.INVALID, detail)


def _number(name: str, raw: RawNumber) -> float | Missing:
    """Accept a finite number that is not negative."""
    if isinstance(raw, Missing):
        return raw
    if raw is None:
        return Missing(Reason.UNAVAILABLE, f"{name}: no value")
    # The type hints exclude these types, but a wrong value must not look like a measurement.
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return _invalid(f"{name}: not a number")
    if isinstance(raw, float) and not math.isfinite(raw):
        return _invalid(f"{name}: {raw} is not finite")
    if raw < 0:
        return _invalid(f"{name}: {raw} is negative")
    return raw


def _count(name: str, raw: RawNumber) -> int | Missing:
    """Accept a whole number that is not negative."""
    number = _number(name, raw)
    if isinstance(number, float):
        return _invalid(f"{name}: {number} is not a whole number")
    return number


def _all_present[T](values: Sequence[T | Missing]) -> list[T] | Missing:
    """Return all values, or one `Missing` that keeps the reason of every problem."""
    # dict.fromkeys removes duplicates: one failed call can be the cause for several values.
    problems = list(dict.fromkeys(value for value in values if isinstance(value, Missing)))
    if len(problems) == 1:
        return problems[0]
    if problems:
        detail = "; ".join(f"{p.detail} ({p.reason})" if p.detail else p.reason for p in problems)
        return Missing(problems[0].reason, detail)
    return [value for value in values if not isinstance(value, Missing)]


def _percent(part: int, whole: int) -> float:
    # Multiplying first keeps the integers exact, so the result is rounded only once.
    return 100 * part / whole


def validate_cpu(percent: RawNumber) -> float | Missing:
    number = _number("CPU percentage", percent)
    if isinstance(number, Missing):
        return number
    if number > 100:
        return _invalid(f"CPU percentage: {number} is above 100")
    return float(number)


def validate_memory(total: RawNumber, available: RawNumber) -> Usage | Missing:
    counts = _all_present([_count("total RAM", total), _count("available RAM", available)])
    if isinstance(counts, Missing):
        return counts
    total_bytes, available_bytes = counts
    if total_bytes == 0:
        return _invalid("total RAM: 0")
    if available_bytes > total_bytes:
        return _invalid(f"available RAM: {available_bytes} is above the total, {total_bytes}")
    used = total_bytes - available_bytes
    return Usage(total_bytes, used, available_bytes, _percent(used, total_bytes))


def validate_swap(total: RawNumber, used: RawNumber) -> Usage | Missing:
    counts = _all_present([_count("total swap", total), _count("used swap", used)])
    if isinstance(counts, Missing):
        return counts
    total_bytes, used_bytes = counts
    if used_bytes > total_bytes:
        return _invalid(f"used swap: {used_bytes} is above the total, {total_bytes}")
    if total_bytes == 0:
        return Missing(Reason.NOT_APPLICABLE, "no swap")
    return Usage(
        total_bytes, used_bytes, total_bytes - used_bytes, _percent(used_bytes, total_bytes)
    )


def validate_space(total: RawNumber, used: RawNumber, available: RawNumber) -> Usage | Missing:
    """Check disk space. `available` is the space that normal users can still write."""
    counts = _all_present(
        [
            _count("total space", total),
            _count("used space", used),
            _count("available space", available),
        ]
    )
    if isinstance(counts, Missing):
        return counts
    total_bytes, used_bytes, available_bytes = counts
    if total_bytes == 0:
        return _invalid("total space: 0")
    if used_bytes > total_bytes:
        return _invalid(f"used space: {used_bytes} is above the total, {total_bytes}")
    if available_bytes > total_bytes:
        return _invalid(f"available space: {available_bytes} is above the total, {total_bytes}")
    # The sum is not compared with the total, because Btrfs only estimates the available space.
    usable = used_bytes + available_bytes
    if usable == 0:
        return _invalid("used and available space: both 0")
    return Usage(total_bytes, used_bytes, available_bytes, _percent(used_bytes, usable))


def validate_inodes(filesystem_type: str, total: RawNumber, free: RawNumber) -> Usage | Missing:
    counts = _all_present([_count("total inodes", total), _count("free inodes", free)])
    if isinstance(counts, Missing):
        return counts
    total_inodes, free_inodes = counts
    if free_inodes > total_inodes:
        return _invalid(f"free inodes: {free_inodes} is above the total, {total_inodes}")
    if total_inodes == 0:
        if filesystem_type in TYPES_WITHOUT_INODE_COUNT:
            return Missing(Reason.NOT_APPLICABLE, f"{filesystem_type} reports no inode count")
        return _invalid(f"total inodes: 0 on {filesystem_type}")
    used = total_inodes - free_inodes
    return Usage(total_inodes, used, free_inodes, _percent(used, total_inodes))


def validate_load(one: RawNumber, five: RawNumber, fifteen: RawNumber) -> LoadAverage | Missing:
    numbers = _all_present(
        [
            _number("1-minute load", one),
            _number("5-minute load", five),
            _number("15-minute load", fifteen),
        ]
    )
    if isinstance(numbers, Missing):
        return numbers
    return LoadAverage(*numbers)


def validate_uptime(seconds: RawNumber, boot_timestamp: RawNumber) -> Uptime | Missing:
    """Check the uptime and the boot time, given in seconds since 1970 (UTC)."""
    numbers = _all_present([_number("uptime", seconds), _number("boot time", boot_timestamp)])
    if isinstance(numbers, Missing):
        return numbers
    uptime, timestamp = numbers
    if timestamp > MAX_TIMESTAMP:
        return _invalid(f"boot time: {timestamp} is too large")
    return Uptime(uptime, datetime.fromtimestamp(timestamp, UTC))


def validate_positive_count(name: str, raw: RawNumber) -> int | Missing:
    """Check a system fact that cannot be zero, such as the number of CPUs."""
    count = _count(name, raw)
    if count == 0:
        return _invalid(f"{name}: 0")
    return count


def validate_text(name: str, raw: RawText) -> str | Missing:
    """Check a system fact. The text is not sanitized here; the renderers do that."""
    if isinstance(raw, Missing):
        return raw
    if raw is None or not raw.strip():
        return Missing(Reason.UNAVAILABLE, f"{name}: no value")
    return raw
