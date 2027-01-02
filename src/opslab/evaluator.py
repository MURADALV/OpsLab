"""Decides the status of validated measurements. It performs no I/O.

The limits and rules come from "Measurement definitions", "Read-only filesystem rule",
"Mount selection rule for stacked mounts" and "Overall status" in docs/architecture.md.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from opslab.models import (
    Filesystem,
    FilesystemResult,
    Measurement,
    Missing,
    MountRole,
    Reason,
    Status,
    Unit,
    Uptime,
    Usage,
)


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Limits in percent. A value equal to a limit has reached it."""

    warn: float
    crit: float


CPU_THRESHOLDS = Thresholds(warn=85, crit=95)
MEMORY_THRESHOLDS = Thresholds(warn=85, crit=95)
SPACE_THRESHOLDS = Thresholds(warn=80, crit=90)
INODE_THRESHOLDS = Thresholds(warn=80, crit=90)

# Highest rank first. This is not the order of the exit codes.
PRECEDENCE = (Status.CRIT, Status.UNKNOWN, Status.WARN, Status.OK)

READ_ONLY_OPTIONS = frozenset({b"ro", b"emergency_ro"})


def combine_statuses(statuses: Iterable[Status]) -> Status:
    """Return the highest-ranked status: CRIT > UNKNOWN > WARN > OK."""
    present = set(statuses)
    for status in PRECEDENCE:
        if status in present:
            return status
    raise ValueError("at least one status is needed")


def apply_thresholds(percent: float, thresholds: Thresholds) -> Status:
    # Every comparison with NaN is false, so without this check NaN would become OK.
    if not 0 <= percent <= 100:
        raise ValueError(f"not a valid percentage: {percent}")
    if percent >= thresholds.crit:
        return Status.CRIT
    if percent >= thresholds.warn:
        return Status.WARN
    return Status.OK


def _unknown[T](missing: Missing, unit: Unit) -> Measurement[T]:
    return Measurement(None, unit, Status.UNKNOWN, missing.reason, missing.detail)


def _evaluate_usage(
    usage: Usage | Missing, unit: Unit, thresholds: Thresholds
) -> Measurement[Usage]:
    if isinstance(usage, Missing):
        return _unknown(usage, unit)
    status = apply_thresholds(usage.percent, thresholds)
    return Measurement(usage, unit, status, thresholds_applied=True)


def evaluate_cpu(percent: float | Missing) -> Measurement[float]:
    if isinstance(percent, Missing):
        return _unknown(percent, Unit.PERCENT)
    status = apply_thresholds(percent, CPU_THRESHOLDS)
    return Measurement(percent, Unit.PERCENT, status, thresholds_applied=True)


def evaluate_memory(usage: Usage | Missing) -> Measurement[Usage]:
    return _evaluate_usage(usage, Unit.BYTES, MEMORY_THRESHOLDS)


def evaluate_uptime(uptime: Uptime | Missing) -> Measurement[Uptime]:
    """Uptime has no limits, but it is a required measurement, so it can be UNKNOWN."""
    if isinstance(uptime, Missing):
        return _unknown(uptime, Unit.SECONDS)
    return Measurement(uptime, Unit.SECONDS, Status.OK)


def informational[T](value: T | Missing, unit: Unit | None = None) -> Measurement[T]:
    """Wrap load, swap or system information. It never affects the overall status."""
    if isinstance(value, Missing):
        return Measurement(None, unit, reason=value.reason, detail=value.detail)
    return Measurement(value, unit)


def unknown_filesystem(filesystem: Filesystem, problem: Missing) -> FilesystemResult:
    """Build the result for a filesystem that must not be measured or cannot be identified."""
    return FilesystemResult(
        status=Status.UNKNOWN,
        reason=problem.reason,
        detail=problem.detail,
        filesystem_read_only=_read_only_state(filesystem),
        type=filesystem.type,
        device_number=filesystem.device_number,
        space=_unknown(problem, Unit.BYTES),
        inodes=_unknown(problem, Unit.INODES),
        mounts=filesystem.mounts,
    )


def evaluate_filesystem(
    filesystem: Filesystem, space: Usage | Missing, inodes: Usage | Missing
) -> FilesystemResult:
    """Evaluate a filesystem of a supported type.

    An unconfirmed mount is checked first, because the read-only state is only known if
    the correct mount was selected.
    """
    if not filesystem.mounts:
        raise ValueError("a measured filesystem needs at least one mount")

    problem = _confirmation_problem(filesystem)
    if problem is not None:
        return unknown_filesystem(filesystem, problem)

    read_only = _read_only_state(filesystem)
    if read_only is None:
        return unknown_filesystem(
            filesystem,
            Missing(Reason.MOUNT_TABLE_CHANGED, "mounts disagree about the read-only state"),
        )

    if read_only:
        status = Status.UNKNOWN
        reason: Reason | None = Reason.READ_ONLY_MOUNT
        detail = ""
        space_result = _not_evaluated(space, Unit.BYTES)
        inode_result = _not_evaluated(inodes, Unit.INODES)
    else:
        space_result = _evaluate_usage(space, Unit.BYTES, SPACE_THRESHOLDS)
        inode_result = _evaluate_inodes(inodes)
        parts = (space_result, inode_result)
        status = combine_statuses(part.status for part in parts if part.status is not None)
        # Space comes first if both are UNKNOWN. Each part also keeps its own reason.
        decisive = space_result if space_result.status is status else inode_result
        reason, detail = decisive.reason, decisive.detail

    return FilesystemResult(
        status=status,
        reason=reason,
        detail=detail,
        filesystem_read_only=read_only,
        type=filesystem.type,
        device_number=filesystem.device_number,
        space=space_result,
        inodes=inode_result,
        mounts=filesystem.mounts,
    )


def _confirmation_problem(filesystem: Filesystem) -> Missing | None:
    """Find an unconfirmed mount that makes the whole filesystem UNKNOWN."""
    for mount in filesystem.mounts:
        # An alias in a private directory is harmless: the primary mount is measured.
        harmless = (
            mount.role is MountRole.ALIAS and mount.confirmation_reason is Reason.PERMISSION_DENIED
        )
        if mount.confirmation_reason is not None and not harmless:
            return Missing(mount.confirmation_reason, f"{mount.role} mount")
    return None


def _read_only_state(filesystem: Filesystem) -> bool | None:
    """Read the state from the superblock options. None means missing or contradictory."""
    states = {
        not READ_ONLY_OPTIONS.isdisjoint(mount.superblock_options.split(b","))
        for mount in filesystem.mounts
    }
    return states.pop() if len(states) == 1 else None


def _evaluate_inodes(inodes: Usage | Missing) -> Measurement[Usage]:
    if isinstance(inodes, Missing) and inodes.reason is Reason.NOT_APPLICABLE:
        return informational(inodes, Unit.INODES)
    return _evaluate_usage(inodes, Unit.INODES, INODE_THRESHOLDS)


def _not_evaluated(usage: Usage | Missing, unit: Unit) -> Measurement[Usage]:
    """Keep the values of a read-only filesystem without applying thresholds."""
    if isinstance(usage, Missing):
        return informational(usage, unit)
    return Measurement(usage, unit, reason=Reason.READ_ONLY_MOUNT)
