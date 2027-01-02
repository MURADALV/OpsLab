"""Check that usable values pass and that rejected values keep their reason."""

import math
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from opslab import validator
from opslab.models import LoadAverage, Missing, Reason, Uptime, Usage

DENIED = Missing(Reason.PERMISSION_DENIED, "/proc/example")


def validate_ext4_inodes(total: Any, free: Any) -> Usage | Missing:
    return validator.validate_inodes("ext4", total, free)


def validate_cpu_count(raw: Any) -> int | Missing:
    return validator.validate_positive_count("logical CPUs", raw)


# Each function with arguments that it accepts, and the name of each argument in messages.
NUMERIC: list[tuple[Callable[..., Any], list[float], list[str]]] = [
    (validator.validate_cpu, [50.0], ["CPU percentage"]),
    (validator.validate_memory, [100, 40], ["total RAM", "available RAM"]),
    (validator.validate_swap, [100, 40], ["total swap", "used swap"]),
    (validator.validate_space, [100, 40, 50], ["total space", "used space", "available space"]),
    (validate_ext4_inodes, [100, 40], ["total inodes", "free inodes"]),
    (
        validator.validate_load,
        [0.1, 0.2, 0.3],
        ["1-minute load", "5-minute load", "15-minute load"],
    ),
    (validator.validate_uptime, [60.0, 1_000.0], ["uptime", "boot time"]),
    (validate_cpu_count, [4], ["logical CPUs"]),
]

ARGUMENTS = [
    pytest.param(function, arguments, index, name, id=f"{function.__name__}-{name}")
    for function, arguments, names in NUMERIC
    for index, name in enumerate(names)
]

COUNT_ARGUMENTS = [
    parameter
    for parameter in ARGUMENTS
    if parameter.values[0]
    not in (validator.validate_cpu, validator.validate_load, validator.validate_uptime)
]


def call_with(
    function: Callable[..., Any], arguments: list[float], index: int, value: object
) -> object:
    changed: list[object] = list(arguments)
    changed[index] = value
    return function(*changed)


@pytest.mark.parametrize(("function", "arguments", "names"), NUMERIC)
def test_example_arguments_are_valid(
    function: Callable[..., Any], arguments: list[float], names: list[str]
) -> None:
    assert not isinstance(function(*arguments), Missing)


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        (math.nan, "nan is not finite"),
        (math.inf, "inf is not finite"),
        (-math.inf, "-inf is not finite"),
        (-1, "-1 is negative"),
        (True, "not a number"),
        ("50", "not a number"),
    ],
)
@pytest.mark.parametrize(("function", "arguments", "index", "name"), ARGUMENTS)
def test_impossible_number_is_invalid(
    function: Callable[..., Any],
    arguments: list[float],
    index: int,
    name: str,
    value: object,
    problem: str,
) -> None:
    result = call_with(function, arguments, index, value)

    assert result == Missing(Reason.INVALID, f"{name}: {problem}")


@pytest.mark.parametrize(("function", "arguments", "index", "name"), ARGUMENTS)
def test_unavailable_value_keeps_its_reason(
    function: Callable[..., Any], arguments: list[float], index: int, name: str
) -> None:
    assert call_with(function, arguments, index, DENIED) == DENIED
    assert call_with(function, arguments, index, None) == Missing(
        Reason.UNAVAILABLE, f"{name}: no value"
    )


@pytest.mark.parametrize(("function", "arguments", "index", "name"), COUNT_ARGUMENTS)
def test_count_must_be_a_whole_number(
    function: Callable[..., Any], arguments: list[float], index: int, name: str
) -> None:
    result = call_with(function, arguments, index, 40.5)

    assert result == Missing(Reason.INVALID, f"{name}: 40.5 is not a whole number")


def test_different_problems_are_all_reported() -> None:
    result = validator.validate_space(DENIED, -5, Missing(Reason.UNAVAILABLE))

    assert result == Missing(
        Reason.PERMISSION_DENIED,
        "/proc/example (permission denied); used space: -5 is negative (invalid); unavailable",
    )


def test_one_shared_problem_is_reported_once() -> None:
    assert validator.validate_space(DENIED, DENIED, DENIED) == DENIED


@pytest.mark.parametrize("percent", [0, 0.0, 84.999, 100, 100.0])
def test_cpu_accepts_the_whole_range(percent: float) -> None:
    assert validator.validate_cpu(percent) == percent


def test_cpu_above_100_is_invalid() -> None:
    result = validator.validate_cpu(100.1)

    assert result == Missing(Reason.INVALID, "CPU percentage: 100.1 is above 100")


@pytest.mark.parametrize(
    ("total", "available", "expected"),
    [
        (1000, 250, Usage(total=1000, used=750, available=250, percent=75.0)),
        (1000, 0, Usage(total=1000, used=1000, available=0, percent=100.0)),
        (1000, 1000, Usage(total=1000, used=0, available=1000, percent=0.0)),
    ],
)
def test_memory_usage(total: int, available: int, expected: Usage) -> None:
    assert validator.validate_memory(total, available) == expected


@pytest.mark.parametrize(
    ("total", "available", "detail"),
    [
        (0, 0, "total RAM: 0"),
        (1000, 1001, "available RAM: 1001 is above the total, 1000"),
    ],
)
def test_impossible_memory(total: int, available: int, detail: str) -> None:
    assert validator.validate_memory(total, available) == Missing(Reason.INVALID, detail)


@pytest.mark.parametrize(
    ("total", "used", "expected"),
    [
        (1000, 0, Usage(total=1000, used=0, available=1000, percent=0.0)),
        (1000, 1000, Usage(total=1000, used=1000, available=0, percent=100.0)),
        (1000, 1001, Missing(Reason.INVALID, "used swap: 1001 is above the total, 1000")),
        (0, 0, Missing(Reason.NOT_APPLICABLE, "no swap")),
        (0, 1, Missing(Reason.INVALID, "used swap: 1 is above the total, 0")),
    ],
)
def test_swap(total: int, used: int, expected: Usage | Missing) -> None:
    assert validator.validate_swap(total, used) == expected


def test_space_percentage_leaves_out_reserved_blocks() -> None:
    # As in df: 40 / (40 + 40), although the total is 100.
    assert validator.validate_space(100, 40, 40) == Usage(100, 40, 40, 50.0)


def test_space_percentage_is_not_rounded() -> None:
    result = validator.validate_space(10_000, 7_996, 2_004)

    assert isinstance(result, Usage)
    assert result.percent == 79.96


def test_estimated_available_space_can_exceed_the_unused_space() -> None:
    result = validator.validate_space(100, 60, 60)

    assert result == Usage(100, 60, 60, 50.0)


@pytest.mark.parametrize(
    ("total", "used", "available", "percent"), [(100, 100, 0, 100.0), (100, 0, 100, 0.0)]
)
def test_full_and_empty_space(total: int, used: int, available: int, percent: float) -> None:
    assert validator.validate_space(total, used, available) == Usage(
        total, used, available, percent
    )


@pytest.mark.parametrize(
    ("total", "used", "available", "detail"),
    [
        (0, 0, 0, "total space: 0"),
        (100, 101, 0, "used space: 101 is above the total, 100"),
        (100, 0, 101, "available space: 101 is above the total, 100"),
        (100, 0, 0, "used and available space: both 0"),
    ],
)
def test_impossible_space(total: int, used: int, available: int, detail: str) -> None:
    assert validator.validate_space(total, used, available) == Missing(Reason.INVALID, detail)


@pytest.mark.parametrize(
    ("free", "used", "percent"), [(1000, 0, 0.0), (250, 750, 75.0), (0, 1000, 100.0)]
)
def test_inode_usage(free: int, used: int, percent: float) -> None:
    assert validate_ext4_inodes(1000, free) == Usage(1000, used, free, percent)


@pytest.mark.parametrize("filesystem_type", ["btrfs", "vfat", "exfat"])
def test_zero_inodes_can_be_normal(filesystem_type: str) -> None:
    result = validator.validate_inodes(filesystem_type, 0, 0)

    assert result == Missing(Reason.NOT_APPLICABLE, f"{filesystem_type} reports no inode count")


@pytest.mark.parametrize("filesystem_type", ["ext2", "ext3", "ext4", "xfs", "f2fs"])
def test_zero_inodes_can_be_invalid(filesystem_type: str) -> None:
    result = validator.validate_inodes(filesystem_type, 0, 0)

    assert result == Missing(Reason.INVALID, f"total inodes: 0 on {filesystem_type}")


@pytest.mark.parametrize(("filesystem_type", "total"), [("ext4", 1000), ("btrfs", 0)])
def test_free_inodes_above_the_total_are_invalid(filesystem_type: str, total: int) -> None:
    result = validator.validate_inodes(filesystem_type, total, total + 1)

    assert result == Missing(
        Reason.INVALID, f"free inodes: {total + 1} is above the total, {total}"
    )


def test_load_can_be_zero_or_above_100() -> None:
    assert validator.validate_load(0.0, 1.5, 250.0) == LoadAverage(0.0, 1.5, 250.0)


@pytest.mark.parametrize(
    ("timestamp", "boot_time"),
    [
        (0, datetime(1970, 1, 1, tzinfo=UTC)),
        (1_767_225_600, datetime(2026, 1, 1, tzinfo=UTC)),
        (validator.MAX_TIMESTAMP, datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC)),
    ],
)
def test_uptime(timestamp: int, boot_time: datetime) -> None:
    assert validator.validate_uptime(0.5, timestamp) == Uptime(0.5, boot_time)


def test_boot_time_that_no_date_can_represent_is_invalid() -> None:
    timestamp = validator.MAX_TIMESTAMP + 1

    assert validator.validate_uptime(1, timestamp) == Missing(
        Reason.INVALID, f"boot time: {timestamp} is too large"
    )


def test_positive_count() -> None:
    assert validate_cpu_count(1) == 1
    assert validate_cpu_count(0) == Missing(Reason.INVALID, "logical CPUs: 0")


def test_text_is_returned_unchanged() -> None:
    # Sanitizing is the task of the renderers.
    assert validator.validate_text("hostname", " web\x1b[31m ") == " web\x1b[31m "


@pytest.mark.parametrize("raw", [None, "", " \n"])
def test_empty_text_is_unavailable(raw: str | None) -> None:
    assert validator.validate_text("hostname", raw) == Missing(
        Reason.UNAVAILABLE, "hostname: no value"
    )


def test_unavailable_text_keeps_its_reason() -> None:
    assert validator.validate_text("hostname", DENIED) == DENIED
