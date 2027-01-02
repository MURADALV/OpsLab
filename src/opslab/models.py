"""Domain models shared by all parts of OpsLab.

The models are read-only and depend only on the standard library. They follow the
"Filesystem and mount output model" and "Status Service, Result and Renderer"
sections of docs/architecture.md.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class Status(StrEnum):
    """Health of one measurement or of the whole host.

    The order of the members has no meaning. The evaluator defines the precedence.
    """

    OK = "OK"
    WARN = "WARN"
    CRIT = "CRIT"
    UNKNOWN = "UNKNOWN"


class Reason(StrEnum):
    """Why a value is missing, was not evaluated or could not be trusted."""

    UNAVAILABLE = "unavailable"
    INVALID = "invalid"
    PERMISSION_DENIED = "permission denied"
    NOT_APPLICABLE = "not applicable"
    READ_ONLY_MOUNT = "read_only_mount"
    UNSUPPORTED_FILESYSTEM = "unsupported filesystem type"
    ROOT_NOT_FOUND = "root filesystem not found"
    MOUNT_TABLE_INVALID = "mount table invalid"
    MOUNT_TABLE_CHANGED = "mount table changed"
    MOUNT_NOT_CONFIRMED = "mount selection not confirmed"


class Unit(StrEnum):
    PERCENT = "percent"
    BYTES = "bytes"
    INODES = "inodes"
    SECONDS = "seconds"
    PROCESSES = "processes"
    COUNT = "count"


class MountRole(StrEnum):
    PRIMARY = "primary"
    ALIAS = "alias"


@dataclass(frozen=True, slots=True)
class Missing:
    """Takes the place of a value that does not exist or was rejected."""

    reason: Reason
    detail: str = ""


@dataclass(frozen=True, slots=True)
class Usage:
    """Use of a limited resource.

    The validator calculates `percent`, because its basis differs: disk space leaves out
    blocks reserved for root, so `used + available` can be less than `total`.
    """

    total: int
    used: int
    available: int
    percent: float


@dataclass(frozen=True, slots=True)
class LoadAverage:
    one: float
    five: float
    fifteen: float


@dataclass(frozen=True, slots=True)
class Uptime:
    seconds: float
    boot_time: datetime


@dataclass(frozen=True, slots=True)
class Measurement[T]:
    """One value with its unit, status and reason.

    A status of None means that the measurement does not count toward the overall status:
    it is informational, not applicable, or part of a read-only filesystem.
    """

    value: T | None
    unit: Unit | None = None
    status: Status | None = None
    reason: Reason | None = None
    detail: str = ""
    thresholds_applied: bool = False

    def __post_init__(self) -> None:
        evaluated = self.status not in (None, Status.UNKNOWN)
        if evaluated and self.value is None:
            raise ValueError(f"status {self.status} needs a value")
        if self.thresholds_applied and not evaluated:
            raise ValueError("applied thresholds must give OK, WARN or CRIT")
        if self.reason is None and (self.value is None or self.status is Status.UNKNOWN):
            raise ValueError("a missing or UNKNOWN value needs a reason")


@dataclass(frozen=True, slots=True)
class Mount:
    """One mount point of a filesystem, as listed in /proc/self/mountinfo.

    Text from the mount table stays in bytes, because Linux paths need not be valid UTF-8.
    `confirmation_reason` is None if the kernel check confirmed the mount.
    """

    mount_point: bytes
    role: MountRole
    mount_id: int
    source: bytes
    root: bytes
    mount_options: bytes
    superblock_options: bytes
    confirmation_reason: Reason | None = None

    @property
    def confirmed(self) -> bool:
        return self.confirmation_reason is None

    @property
    def mount_read_only(self) -> bool:
        """Whether writing is blocked through this mount. This does not affect any status."""
        return b"ro" in self.mount_options.split(b",")


@dataclass(frozen=True, slots=True)
class Filesystem:
    """Identity and mounts of one filesystem, before evaluation.

    Fields are None, and `mounts` is empty, if no mount could be identified.
    """

    type: str | None
    device_number: str | None
    mounts: tuple[Mount, ...]

    def __post_init__(self) -> None:
        for index, mount in enumerate(self.mounts):
            if (mount.role is MountRole.PRIMARY) != (index == 0):
                raise ValueError("the first mount, and only the first, must be the primary mount")


@dataclass(frozen=True, slots=True)
class FilesystemResult:
    """Evaluated filesystem. `filesystem_read_only` is None if the state is not known."""

    status: Status
    reason: Reason | None
    detail: str
    filesystem_read_only: bool | None
    type: str | None
    device_number: str | None
    space: Measurement[Usage]
    inodes: Measurement[Usage]
    mounts: tuple[Mount, ...]


@dataclass(frozen=True, slots=True)
class SystemInfo:
    """Facts about the host. A missing one has a reason, but never affects a status."""

    hostname: Measurement[str]
    distribution: Measurement[str]
    kernel: Measurement[str]
    architecture: Measurement[str]
    logical_cpus: Measurement[int]
    total_memory: Measurement[int]


@dataclass(frozen=True, slots=True)
class Result:
    """Everything one run found. Renderers and the exit code use this same object."""

    collected_at: datetime
    version: str
    status: Status
    system: SystemInfo
    cpu: Measurement[float]
    load: Measurement[LoadAverage]
    memory: Measurement[Usage]
    swap: Measurement[Usage]
    uptime: Measurement[Uptime]
    filesystems: tuple[FilesystemResult, ...]

    def __post_init__(self) -> None:
        if self.collected_at.utcoffset() != timedelta(0):
            raise ValueError("collected_at must be in UTC")
