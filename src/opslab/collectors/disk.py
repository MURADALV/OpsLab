"""Reads the local filesystems, with the space and inodes of each.

It follows steps 1 to 9 of "Filesystem selection" in docs/architecture.md. A mount can still
change unnoticed between two reads (risk R5), and a blocked device can delay any of these
calls (risk R4).
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass

import psutil  # type: ignore[import-untyped]

from opslab.collectors.mountinfo import (
    ROOT,
    MountGroup,
    SelectedMount,
    parse_mountinfo,
    select_groups,
)
from opslab.collectors.source import read_source
from opslab.models import Filesystem, Missing, Mount, MountRole, Reason

MOUNT_TABLE = "/proc/self/mountinfo"


@dataclass(frozen=True, slots=True)
class RawFilesystem:
    """One filesystem. If `problem` is set, it has no usable values.

    Space is in bytes, and `available_space` is what normal users can still write.
    """

    filesystem: Filesystem
    problem: Missing | None
    total_space: int | Missing
    used_space: int | Missing
    available_space: int | Missing
    total_inodes: int | Missing
    free_inodes: int | Missing


def collect_filesystems() -> tuple[RawFilesystem, ...]:
    """Collect all filesystems, and repeat once if the mounts were not stable."""
    filesystems, stable = _collect_once()
    if not stable:
        filesystems, _ = _collect_once()
    return filesystems


def _collect_once() -> tuple[tuple[RawFilesystem, ...], bool]:
    before = _read_groups()
    if isinstance(before, Missing):
        return (_unidentified(before),), True

    collected = [(group, _collect_group(group)) for group in before]

    after = _read_groups()
    if isinstance(after, Missing):
        return (_unidentified(after),), False

    # This also finds lines of one filesystem that disagree because it was being remounted.
    changed = Missing(Reason.MOUNT_TABLE_CHANGED)
    filesystems = [
        raw if group in after else _unmeasured(raw.filesystem, changed) for group, raw in collected
    ]
    known = {group.primary.device_number for group in before}
    filesystems += [
        _unmeasured(_describe(group, [changed.reason] * len(group.mounts)), changed)
        for group in after
        if group.primary.device_number not in known
    ]

    mounts = [mount for raw in filesystems for mount in raw.filesystem.mounts]
    if all(mount.mount_point != ROOT for mount in mounts):
        filesystems.insert(0, _unidentified(Missing(Reason.ROOT_NOT_FOUND)))
    confirmed = all(mount.confirmation_reason is not Reason.MOUNT_NOT_CONFIRMED for mount in mounts)
    return tuple(filesystems), before == after and confirmed


def _read_groups() -> tuple[MountGroup, ...] | Missing:
    table = read_source("mount table", _read_mount_table)
    if isinstance(table, Missing):
        return table
    entries = parse_mountinfo(table)
    if isinstance(entries, Missing):
        return entries
    return select_groups(entries)


def _read_mount_table() -> bytes:
    with open(MOUNT_TABLE, "rb") as file:
        return file.read()


def _collect_group(group: MountGroup) -> RawFilesystem:
    filesystem = _describe(group, [_check_with_kernel(mount) for mount in group.mounts])
    if not group.supported:
        problem = Missing(Reason.UNSUPPORTED_FILESYSTEM, group.primary.filesystem_type)
        return _unmeasured(filesystem, problem)

    primary = filesystem.mounts[0]
    if primary.confirmation_reason is not None:
        # The path could lead to another filesystem, even to a network mount that blocks.
        return _unmeasured(filesystem, Missing(primary.confirmation_reason, "primary mount"))

    path = primary.mount_point
    space = read_source("disk space", lambda: psutil.disk_usage(path))
    inodes = read_source("inodes", lambda: os.statvfs(path))
    return RawFilesystem(
        filesystem=filesystem,
        problem=None,
        total_space=space if isinstance(space, Missing) else space.total,
        used_space=space if isinstance(space, Missing) else space.used,
        available_space=space if isinstance(space, Missing) else space.free,
        total_inodes=inodes if isinstance(inodes, Missing) else inodes.f_files,
        free_inodes=inodes if isinstance(inodes, Missing) else inodes.f_ffree,
    )


def _check_with_kernel(mount: SelectedMount) -> Reason | None:
    """Check that the path leads to the selected mount. None means confirmed."""
    if mount.ambiguous:
        return Reason.MOUNT_NOT_CONFIRMED
    try:
        # O_PATH finds the file without opening it, so this needs no read permission.
        descriptor = os.open(mount.entry.mount_point, os.O_PATH)
    except PermissionError:
        return Reason.PERMISSION_DENIED
    except OSError:
        return Reason.MOUNT_NOT_CONFIRMED
    try:
        with open(f"/proc/self/fdinfo/{descriptor}", "rb") as file:
            lines = [line.split() for line in file]
    except OSError:
        return Reason.MOUNT_NOT_CONFIRMED
    finally:
        os.close(descriptor)
    expected = [b"mnt_id:", str(mount.entry.mount_id).encode("ascii")]
    return None if expected in lines else Reason.MOUNT_NOT_CONFIRMED


def _describe(group: MountGroup, confirmation_reasons: Sequence[Reason | None]) -> Filesystem:
    return Filesystem(
        type=group.primary.filesystem_type,
        device_number=group.primary.device_number,
        mounts=tuple(
            Mount(
                mount_point=mount.entry.mount_point,
                role=MountRole.PRIMARY if index == 0 else MountRole.ALIAS,
                mount_id=mount.entry.mount_id,
                source=mount.entry.source,
                root=mount.entry.root,
                mount_options=mount.entry.mount_options,
                superblock_options=mount.entry.superblock_options,
                confirmation_reason=reason,
            )
            for index, (mount, reason) in enumerate(
                zip(group.mounts, confirmation_reasons, strict=True)
            )
        ),
    )


def _unmeasured(filesystem: Filesystem, problem: Missing) -> RawFilesystem:
    return RawFilesystem(filesystem, problem, problem, problem, problem, problem, problem)


def _unidentified(problem: Missing) -> RawFilesystem:
    """Stand in for filesystems that could not be identified, so they are not left out."""
    return _unmeasured(Filesystem(type=None, device_number=None, mounts=()), problem)
