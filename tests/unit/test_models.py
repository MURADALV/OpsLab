"""Check the domain models and the rules that they enforce themselves."""

import subprocess
import sys
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone

import pytest

from opslab.models import (
    Filesystem,
    LoadAverage,
    Measurement,
    Mount,
    MountRole,
    Reason,
    Result,
    Status,
    SystemInfo,
    Unit,
    Uptime,
    Usage,
)


def make_mount(
    role: MountRole = MountRole.PRIMARY,
    options: bytes = b"rw,relatime",
    confirmation_reason: Reason | None = None,
) -> Mount:
    return Mount(
        mount_point=b"/data",
        role=role,
        mount_id=36,
        source=b"/dev/sda1",
        root=b"/",
        mount_options=options,
        superblock_options=b"rw",
        confirmation_reason=confirmation_reason,
    )


def make_result(collected_at: datetime) -> Result:
    text = Measurement("example")
    usage = Measurement(Usage(100, 10, 90, 10.0), Unit.BYTES, Status.OK, thresholds_applied=True)
    return Result(
        collected_at=collected_at,
        version="0.1.0",
        status=Status.OK,
        system=SystemInfo(
            hostname=text,
            distribution=text,
            kernel=text,
            architecture=text,
            logical_cpus=Measurement(4, Unit.COUNT),
            total_memory=Measurement(100, Unit.BYTES),
        ),
        cpu=Measurement(10.0, Unit.PERCENT, Status.OK, thresholds_applied=True),
        load=Measurement(LoadAverage(0.1, 0.2, 0.3), Unit.PROCESSES),
        memory=usage,
        swap=Measurement(None, Unit.BYTES, reason=Reason.NOT_APPLICABLE),
        uptime=Measurement(Uptime(60.0, datetime(2026, 1, 1, tzinfo=UTC)), Unit.SECONDS, Status.OK),
        filesystems=(),
    )


def test_core_modules_do_not_import_psutil() -> None:
    # A new process is needed, because another test could already have imported psutil.
    code = (
        "import sys, opslab.models, opslab.validator, opslab.evaluator; "
        "sys.exit('psutil' in sys.modules)"
    )

    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_status_and_reason_texts_match_the_architecture() -> None:
    assert [str(status) for status in Status] == ["OK", "WARN", "CRIT", "UNKNOWN"]
    assert {str(reason) for reason in Reason} == {
        "unavailable",
        "invalid",
        "permission denied",
        "not applicable",
        "read_only_mount",
        "unsupported filesystem type",
        "root filesystem not found",
        "mount table invalid",
        "mount table changed",
        "mount selection not confirmed",
    }


@pytest.mark.parametrize("status", [Status.OK, Status.WARN, Status.CRIT])
def test_evaluated_status_needs_a_value(status: Status) -> None:
    with pytest.raises(ValueError, match="needs a value"):
        Measurement(None, Unit.PERCENT, status, Reason.UNAVAILABLE)


@pytest.mark.parametrize("status", [None, Status.UNKNOWN])
def test_applied_thresholds_need_an_evaluated_status(status: Status | None) -> None:
    with pytest.raises(ValueError, match="applied thresholds"):
        Measurement(50.0, status=status, reason=Reason.INVALID, thresholds_applied=True)


@pytest.mark.parametrize(
    ("value", "status"), [(None, None), (None, Status.UNKNOWN), (50.0, Status.UNKNOWN)]
)
def test_missing_or_unknown_value_needs_a_reason(
    value: float | None, status: Status | None
) -> None:
    with pytest.raises(ValueError, match="needs a reason"):
        Measurement(value, status=status)


def test_zero_is_a_value_and_not_a_missing_value() -> None:
    assert Measurement(0.0, Unit.PERCENT, Status.OK).value == 0.0


@pytest.mark.parametrize(
    ("options", "read_only"),
    [
        (b"ro", True),
        (b"ro,relatime", True),
        (b"nosuid,ro", True),
        (b"rw,relatime", False),
        (b"rw,errors=remount-ro", False),
        (b"", False),
    ],
)
def test_mount_read_only_compares_whole_options(options: bytes, read_only: bool) -> None:
    assert make_mount(options=options).mount_read_only is read_only


def test_mount_is_confirmed_only_without_a_reason() -> None:
    assert make_mount().confirmed
    assert not make_mount(confirmation_reason=Reason.PERMISSION_DENIED).confirmed


@pytest.mark.parametrize(
    "roles",
    [
        [],
        [MountRole.PRIMARY],
        [MountRole.PRIMARY, MountRole.ALIAS, MountRole.ALIAS],
    ],
)
def test_filesystem_accepts_the_primary_mount_first(roles: list[MountRole]) -> None:
    filesystem = Filesystem("ext4", "8:1", tuple(make_mount(role) for role in roles))

    assert [mount.role for mount in filesystem.mounts] == roles


@pytest.mark.parametrize(
    "roles",
    [
        [MountRole.ALIAS],
        [MountRole.ALIAS, MountRole.PRIMARY],
        [MountRole.PRIMARY, MountRole.PRIMARY],
    ],
)
def test_filesystem_rejects_a_wrong_primary_mount(roles: list[MountRole]) -> None:
    with pytest.raises(ValueError, match="primary mount"):
        Filesystem("ext4", "8:1", tuple(make_mount(role) for role in roles))


def test_result_cannot_be_changed() -> None:
    result = make_result(datetime(2026, 1, 1, tzinfo=UTC))

    with pytest.raises(FrozenInstanceError):
        result.status = Status.CRIT  # type: ignore[misc]


@pytest.mark.parametrize(
    "collected_at",
    [
        datetime(2026, 1, 1),
        datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=4))),
    ],
)
def test_result_rejects_a_time_that_is_not_utc(collected_at: datetime) -> None:
    with pytest.raises(ValueError, match="UTC"):
        make_result(collected_at)
