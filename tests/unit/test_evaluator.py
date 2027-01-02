"""Check thresholds, the read-only rule, UNKNOWN results and the overall status."""

import math
from collections.abc import Callable
from datetime import UTC, datetime
from itertools import combinations

import pytest

from opslab import evaluator
from opslab.models import (
    Filesystem,
    LoadAverage,
    Measurement,
    Missing,
    Mount,
    MountRole,
    Reason,
    Status,
    Unit,
    Uptime,
    Usage,
)
from opslab.validator import validate_inodes, validate_space

OK, WARN, CRIT, UNKNOWN = Status.OK, Status.WARN, Status.CRIT, Status.UNKNOWN
DENIED = Missing(Reason.PERMISSION_DENIED, "/data")
NO_INODES = Missing(Reason.NOT_APPLICABLE, "btrfs reports no inode count")


def usage(percent: float) -> Usage:
    return Usage(total=100, used=50, available=50, percent=percent)


def mount(
    options: bytes = b"rw",
    superblock: bytes = b"rw",
    role: MountRole = MountRole.PRIMARY,
    confirmation_reason: Reason | None = None,
) -> Mount:
    return Mount(b"/data", role, 36, b"/dev/sda1", b"/", options, superblock, confirmation_reason)


def ext4(*mounts: Mount) -> Filesystem:
    return Filesystem("ext4", "8:1", mounts or (mount(),))


# Written out by hand, so that the test does not repeat the logic of the code.
ALL_COMBINATIONS = [
    ({OK}, OK),
    ({WARN}, WARN),
    ({CRIT}, CRIT),
    ({UNKNOWN}, UNKNOWN),
    ({OK, WARN}, WARN),
    ({OK, CRIT}, CRIT),
    ({OK, UNKNOWN}, UNKNOWN),
    ({WARN, CRIT}, CRIT),
    ({WARN, UNKNOWN}, UNKNOWN),
    ({CRIT, UNKNOWN}, CRIT),
    ({OK, WARN, CRIT}, CRIT),
    ({OK, WARN, UNKNOWN}, UNKNOWN),
    ({OK, CRIT, UNKNOWN}, CRIT),
    ({WARN, CRIT, UNKNOWN}, CRIT),
    ({OK, WARN, CRIT, UNKNOWN}, CRIT),
]


def test_the_table_contains_all_15_combinations() -> None:
    expected = {frozenset(c) for size in range(1, 5) for c in combinations(Status, size)}

    assert len(ALL_COMBINATIONS) == 15
    assert {frozenset(statuses) for statuses, _ in ALL_COMBINATIONS} == expected


@pytest.mark.parametrize(("statuses", "overall"), ALL_COMBINATIONS)
def test_overall_status(statuses: set[Status], overall: Status) -> None:
    ordered = sorted(statuses)

    assert evaluator.combine_statuses(ordered) is overall
    assert evaluator.combine_statuses(reversed(ordered)) is overall
    assert evaluator.combine_statuses(ordered * 2) is overall


def test_overall_status_needs_at_least_one_status() -> None:
    with pytest.raises(ValueError, match="at least one status"):
        evaluator.combine_statuses([])


def cpu_status(percent: float) -> Status | None:
    return evaluator.evaluate_cpu(percent).status


def memory_status(percent: float) -> Status | None:
    return evaluator.evaluate_memory(usage(percent)).status


def space_status(percent: float) -> Status | None:
    return evaluator.evaluate_filesystem(ext4(), usage(percent), usage(0)).space.status


def inode_status(percent: float) -> Status | None:
    return evaluator.evaluate_filesystem(ext4(), usage(0), usage(percent)).inodes.status


@pytest.mark.parametrize(
    ("evaluate", "warn", "crit"),
    [(cpu_status, 85, 95), (memory_status, 85, 95), (space_status, 80, 90), (inode_status, 80, 90)],
)
def test_status_around_every_limit(
    evaluate: Callable[[float], Status | None], warn: float, crit: float
) -> None:
    expected = [
        (0, OK),
        (math.nextafter(warn, 0), OK),
        (warn, WARN),
        (math.nextafter(warn, 100), WARN),
        (math.nextafter(crit, 0), WARN),
        (crit, CRIT),
        (math.nextafter(crit, 100), CRIT),
        (100, CRIT),
    ]

    assert [(percent, evaluate(percent)) for percent, _ in expected] == expected


@pytest.mark.parametrize("percent", [math.nan, math.inf, -0.1, 100.1])
def test_invalid_percentage_never_gets_a_status(percent: float) -> None:
    with pytest.raises(ValueError, match="not a valid percentage"):
        evaluator.evaluate_cpu(percent)


@pytest.mark.parametrize(
    ("used", "status"),
    [(5_000, OK), (7_996, OK), (7_999, OK), (8_000, WARN), (8_500, WARN), (9_000, CRIT)],
)
def test_validated_disk_space_is_not_rounded(used: int, status: Status) -> None:
    space = validate_space(10_000, used, 10_000 - used)

    assert evaluator.evaluate_filesystem(ext4(), space, usage(0)).status is status


def test_evaluated_measurement_keeps_value_and_unit() -> None:
    assert evaluator.evaluate_cpu(90.0) == Measurement(
        90.0, Unit.PERCENT, WARN, thresholds_applied=True
    )
    assert evaluator.evaluate_memory(usage(10)) == Measurement(
        usage(10), Unit.BYTES, OK, thresholds_applied=True
    )


def test_uptime_has_no_limits() -> None:
    uptime = Uptime(60.0, datetime(2026, 1, 1, tzinfo=UTC))

    assert evaluator.evaluate_uptime(uptime) == Measurement(uptime, Unit.SECONDS, OK)


@pytest.mark.parametrize(
    "missing",
    [
        Missing(Reason.UNAVAILABLE, "file not found"),
        Missing(Reason.INVALID, "nan is not finite"),
        DENIED,
        Missing(Reason.NOT_APPLICABLE, "unexpected"),
    ],
)
def test_missing_required_measurement_is_unknown(missing: Missing) -> None:
    reason, detail = missing.reason, missing.detail

    assert evaluator.evaluate_cpu(missing) == Measurement(
        None, Unit.PERCENT, UNKNOWN, reason, detail
    )
    assert evaluator.evaluate_memory(missing) == Measurement(
        None, Unit.BYTES, UNKNOWN, reason, detail
    )
    assert evaluator.evaluate_uptime(missing) == Measurement(
        None, Unit.SECONDS, UNKNOWN, reason, detail
    )


def test_informational_value_has_no_status() -> None:
    load = LoadAverage(50.0, 40.0, 30.0)

    assert evaluator.informational(load, Unit.PROCESSES) == Measurement(load, Unit.PROCESSES)
    assert evaluator.informational(DENIED) == Measurement(
        None, reason=DENIED.reason, detail=DENIED.detail
    )


@pytest.mark.parametrize(
    ("space", "inodes", "status"),
    [
        (usage(50), usage(50), OK),
        (usage(85), usage(50), WARN),
        (usage(50), usage(85), WARN),
        (usage(95), usage(85), CRIT),
        (usage(50), usage(95), CRIT),
        (usage(50), NO_INODES, OK),
        (usage(95), NO_INODES, CRIT),
    ],
)
def test_writable_filesystem(space: Usage, inodes: Usage | Missing, status: Status) -> None:
    result = evaluator.evaluate_filesystem(ext4(), space, inodes)

    assert (result.status, result.reason, result.detail) == (status, None, "")
    assert result.filesystem_read_only is False
    assert (result.type, result.device_number) == ("ext4", "8:1")
    assert result.mounts == (mount(),)


def test_inodes_that_do_not_apply_are_not_shown_as_zero() -> None:
    result = evaluator.evaluate_filesystem(ext4(), usage(50), validate_inodes("btrfs", 0, 0))

    assert result.inodes == Measurement(
        None, Unit.INODES, reason=Reason.NOT_APPLICABLE, detail="btrfs reports no inode count"
    )


@pytest.mark.parametrize(
    ("space", "inodes", "status", "reason", "detail"),
    [
        (usage(50), DENIED, UNKNOWN, Reason.PERMISSION_DENIED, "/data"),
        (DENIED, usage(85), UNKNOWN, Reason.PERMISSION_DENIED, "/data"),
        (DENIED, NO_INODES, UNKNOWN, Reason.PERMISSION_DENIED, "/data"),
        (DENIED, Missing(Reason.INVALID, "x"), UNKNOWN, Reason.PERMISSION_DENIED, "/data"),
        (usage(95), DENIED, CRIT, None, ""),
    ],
)
def test_partly_measured_filesystem(
    space: Usage | Missing,
    inodes: Usage | Missing,
    status: Status,
    reason: Reason | None,
    detail: str,
) -> None:
    result = evaluator.evaluate_filesystem(ext4(), space, inodes)

    assert (result.status, result.reason, result.detail) == (status, reason, detail)
    # A failure in one part neither discards the other part nor loses its own reason.
    for part, given in ((result.space, space), (result.inodes, inodes)):
        if isinstance(given, Missing):
            assert (part.value, part.reason, part.detail) == (None, given.reason, given.detail)
        else:
            assert part.value == given


@pytest.mark.parametrize(
    ("options", "superblock", "read_only"),
    [
        (b"rw", b"rw", False),
        (b"ro", b"rw", False),
        (b"ro", b"ro", True),
        (b"rw", b"ro", True),
        (b"rw", b"rw,emergency_ro", True),
        (b"rw", b"rw,errors=remount-ro", False),
    ],
)
@pytest.mark.parametrize("percent", [50, 100])
def test_only_the_superblock_makes_a_filesystem_read_only(
    options: bytes, superblock: bytes, read_only: bool, percent: float
) -> None:
    filesystem = ext4(mount(options, superblock))
    result = evaluator.evaluate_filesystem(filesystem, usage(percent), usage(percent))

    assert result.filesystem_read_only is read_only
    if read_only:
        not_evaluated = Measurement(
            usage(percent), Unit.BYTES, status=None, reason=Reason.READ_ONLY_MOUNT
        )
        assert (result.status, result.reason) == (UNKNOWN, Reason.READ_ONLY_MOUNT)
        assert result.space == not_evaluated
        assert result.inodes.value == usage(percent)
        assert not result.inodes.thresholds_applied
    else:
        assert (result.status, result.reason) == (CRIT if percent == 100 else OK, None)
        assert result.space.thresholds_applied
        assert result.inodes.thresholds_applied


def test_read_only_reason_stays_if_the_values_are_unavailable() -> None:
    result = evaluator.evaluate_filesystem(ext4(mount(b"ro", b"ro")), DENIED, NO_INODES)

    assert (result.status, result.reason) == (UNKNOWN, Reason.READ_ONLY_MOUNT)
    assert (result.space.reason, result.space.detail) == (Reason.PERMISSION_DENIED, "/data")
    assert result.inodes.reason is Reason.NOT_APPLICABLE


@pytest.mark.parametrize(("other", "overall"), [(OK, UNKNOWN), (WARN, UNKNOWN), (CRIT, CRIT)])
def test_read_only_filesystem_counts_in_the_overall_status(other: Status, overall: Status) -> None:
    result = evaluator.evaluate_filesystem(ext4(mount(b"ro", b"ro")), usage(100), usage(100))

    assert evaluator.combine_statuses([result.status, other]) is overall


def test_contradictory_superblock_options_are_unknown() -> None:
    filesystem = ext4(mount(superblock=b"rw"), mount(superblock=b"ro", role=MountRole.ALIAS))
    result = evaluator.evaluate_filesystem(filesystem, usage(50), usage(50))

    assert (result.status, result.reason) == (UNKNOWN, Reason.MOUNT_TABLE_CHANGED)
    assert result.filesystem_read_only is None


@pytest.mark.parametrize("reason", [Reason.MOUNT_NOT_CONFIRMED, Reason.PERMISSION_DENIED])
@pytest.mark.parametrize("superblock", [b"rw", b"ro"])
def test_unconfirmed_primary_mount_is_unknown(reason: Reason, superblock: bytes) -> None:
    filesystem = ext4(mount(superblock=superblock, confirmation_reason=reason))
    result = evaluator.evaluate_filesystem(filesystem, usage(50), usage(50))

    # This reason wins over read_only_mount, and no value of an unconfirmed path is shown.
    assert (result.status, result.reason) == (UNKNOWN, reason)
    assert result.detail == "primary mount"
    assert result.space.value is None
    assert result.inodes.value is None


@pytest.mark.parametrize(
    ("reason", "status", "group_reason"),
    [
        (Reason.PERMISSION_DENIED, OK, None),
        (Reason.MOUNT_NOT_CONFIRMED, UNKNOWN, Reason.MOUNT_NOT_CONFIRMED),
    ],
)
def test_unconfirmed_alias(reason: Reason, status: Status, group_reason: Reason | None) -> None:
    alias = mount(role=MountRole.ALIAS, confirmation_reason=reason)
    result = evaluator.evaluate_filesystem(ext4(mount(), alias), usage(50), usage(50))

    assert (result.status, result.reason) == (status, group_reason)
    assert result.mounts == (mount(), alias)


def test_measured_filesystem_needs_a_mount() -> None:
    with pytest.raises(ValueError, match="at least one mount"):
        evaluator.evaluate_filesystem(Filesystem("ext4", "8:1", ()), usage(50), usage(50))


@pytest.mark.parametrize(
    ("filesystem", "problem", "read_only"),
    [
        (
            Filesystem("overlay", "0:52", (mount(),)),
            Missing(Reason.UNSUPPORTED_FILESYSTEM, "overlay"),
            False,
        ),
        (Filesystem(None, None, ()), Missing(Reason.ROOT_NOT_FOUND), None),
        (Filesystem(None, None, ()), Missing(Reason.MOUNT_TABLE_INVALID, "line 3"), None),
    ],
)
def test_filesystem_that_cannot_be_measured(
    filesystem: Filesystem, problem: Missing, read_only: bool | None
) -> None:
    result = evaluator.unknown_filesystem(filesystem, problem)

    assert (result.status, result.reason, result.detail) == (
        UNKNOWN,
        problem.reason,
        problem.detail,
    )
    assert result.filesystem_read_only is read_only
    assert (result.type, result.mounts) == (filesystem.type, filesystem.mounts)
    for part in (result.space, result.inodes):
        assert (part.value, part.status, part.reason) == (None, UNKNOWN, problem.reason)
