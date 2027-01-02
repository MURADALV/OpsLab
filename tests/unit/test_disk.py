"""Check the disk collector with a fake host, and the kernel check with the real one."""

import io
import os
from collections.abc import Callable
from types import SimpleNamespace

import pytest

from opslab import evaluator, validator
from opslab.collectors import disk
from opslab.collectors.mountinfo import SelectedMount, parse_mountinfo, select_visible
from opslab.models import FilesystemResult, Missing, MountRole, Reason, Status

ROOT = "1 0 8:1 / / rw - ext4 /dev/sda1 rw,errors=remount-ro\n"
DATA = "2 1 8:2 / /data rw - ext4 /dev/sdb1 rw\n"
ALIAS = "3 1 8:2 /sub /alias ro - ext4 /dev/sdb1 rw\n"
TABLE = ROOT + DATA + ALIAS

NOT_CONFIRMED = Reason.MOUNT_NOT_CONFIRMED
DENIED = PermissionError(13, "Permission denied")
GONE = FileNotFoundError(2, "No such file or directory")


class FakeHost:
    """Answers all system calls of the collector.

    `tables` and the lists in `kernel` hold one answer per read. The last one is repeated.
    """

    def __init__(self) -> None:
        self.tables: list[str | OSError] = [TABLE]
        self.kernel: dict[str, list[int | OSError]] = {"/": [1], "/data": [2], "/alias": [3]}
        self.used: dict[str, int] = {}
        self.failures: dict[str, OSError] = {}
        self.inodes = SimpleNamespace(f_files=100, f_ffree=90, f_favail=5)
        self.measured: list[tuple[str, str]] = []
        self.table_reads = 0
        self.fdinfo: dict[int, bytes | OSError] = {}
        self.open_descriptors: set[int] = set()

    def os_open(self, path: bytes, flags: int) -> int:
        assert flags == os.O_PATH
        answer = self._next(self.kernel[path.decode()])
        if isinstance(answer, OSError):
            raise answer
        descriptor = 100 + len(self.fdinfo)
        self.fdinfo[descriptor] = b"pos:\t0\nflags:\t012000000\nmnt_id:\t%d\nino:\t2\n" % answer
        self.open_descriptors.add(descriptor)
        return descriptor

    def open(self, path: str, mode: str) -> io.BytesIO:
        assert mode == "rb"
        if path == "/proc/self/mountinfo":
            self.table_reads += 1
            table = self._next(self.tables)
            if isinstance(table, OSError):
                raise table
            return io.BytesIO(table.encode())
        directory, _, descriptor = path.rpartition("/")
        assert directory == "/proc/self/fdinfo"
        assert int(descriptor) in self.open_descriptors
        info = self.fdinfo[int(descriptor)]
        assert isinstance(info, bytes)
        return io.BytesIO(info)

    def disk_usage(self, path: bytes) -> SimpleNamespace:
        self._measure("space", path)
        used = self.used.get(path.decode(), 50)
        # A percentage from psutil is rounded, so it must not be used.
        return SimpleNamespace(total=100, used=used, free=100 - used, percent=-1.0)

    def statvfs(self, path: bytes) -> SimpleNamespace:
        self._measure("inodes", path)
        return self.inodes

    def _measure(self, what: str, path: bytes) -> None:
        self.measured.append((what, path.decode()))
        if what in self.failures:
            raise self.failures[what]

    @staticmethod
    def _next[T](answers: list[T]) -> T:
        return answers.pop(0) if len(answers) > 1 else answers[0]


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> FakeHost:
    fake = FakeHost()
    fake_os = SimpleNamespace(
        O_PATH=os.O_PATH,
        open=fake.os_open,
        close=fake.open_descriptors.remove,
        statvfs=fake.statvfs,
    )
    monkeypatch.setattr(disk, "os", fake_os)
    monkeypatch.setattr(disk, "open", fake.open, raising=False)
    monkeypatch.setattr(disk, "psutil", SimpleNamespace(disk_usage=fake.disk_usage))
    return fake


def evaluate(raw: disk.RawFilesystem) -> FilesystemResult:
    """Pass one collected filesystem through the validator and the evaluator."""
    if raw.problem is not None:
        return evaluator.unknown_filesystem(raw.filesystem, raw.problem)
    assert raw.filesystem.type is not None
    space = validator.validate_space(raw.total_space, raw.used_space, raw.available_space)
    inodes = validator.validate_inodes(raw.filesystem.type, raw.total_inodes, raw.free_inodes)
    return evaluator.evaluate_filesystem(raw.filesystem, space, inodes)


def collect() -> dict[str, FilesystemResult]:
    """Return each result under the path of its primary mount, or "" if it has none."""
    results = [evaluate(raw) for raw in disk.collect_filesystems()]
    named = {r.mounts[0].mount_point.decode() if r.mounts else "": r for r in results}
    assert len(named) == len(results)
    return named


def outcome(result: FilesystemResult) -> tuple[Status, Reason | None]:
    return result.status, result.reason


OK = (Status.OK, None)


def test_stable_host_is_measured_once_through_each_primary_mount(host: FakeHost) -> None:
    results = collect()

    assert {path: outcome(result) for path, result in results.items()} == {"/": OK, "/data": OK}
    assert host.measured == [
        ("space", "/"),
        ("inodes", "/"),
        ("space", "/data"),
        ("inodes", "/data"),
    ]
    assert host.table_reads == 2
    assert not host.open_descriptors


def test_metadata_is_kept_for_each_mount(host: FakeHost) -> None:
    result = collect()["/data"]

    assert (result.type, result.device_number) == ("ext4", "8:2")
    assert result.filesystem_read_only is False
    primary, alias = result.mounts
    assert (primary.role, primary.mount_id, primary.root) == (MountRole.PRIMARY, 2, b"/")
    assert (alias.role, alias.mount_id, alias.root) == (MountRole.ALIAS, 3, b"/sub")
    assert (primary.mount_read_only, alias.mount_read_only) == (False, True)
    assert primary.confirmed and alias.confirmed
    assert alias.source == b"/dev/sdb1"


def test_values_are_passed_on_unchanged(host: FakeHost) -> None:
    host.used["/"] = 85
    root, data = disk.collect_filesystems()

    assert (root.total_space, root.used_space, root.available_space) == (100, 85, 15)
    # f_favail differs from f_ffree, so this also shows that it has no effect.
    assert (data.total_inodes, data.free_inodes) == (100, 90)
    assert outcome(evaluate(root)) == (Status.WARN, None)


@pytest.mark.parametrize(("failed", "other"), [("space", "inodes"), ("inodes", "space")])
def test_space_and_inodes_fail_separately(host: FakeHost, failed: str, other: str) -> None:
    host.failures[failed] = OSError(5, "Input/output error")

    result = collect()["/"]

    assert outcome(result) == (Status.UNKNOWN, Reason.UNAVAILABLE)
    assert getattr(result, failed).value is None
    assert getattr(result, other).status is Status.OK


# Kernel check


@pytest.mark.parametrize("wrong", [99, GONE], ids=["other mount", "missing path"])
@pytest.mark.parametrize("path", ["/data", "/alias"])
def test_mismatch_is_resolved_by_the_repeat(
    host: FakeHost, path: str, wrong: int | OSError
) -> None:
    host.kernel[path] = [wrong, *host.kernel[path]]

    assert outcome(collect()["/data"]) == OK
    assert host.table_reads == 4


@pytest.mark.parametrize("wrong", [99, GONE], ids=["other mount", "missing path"])
@pytest.mark.parametrize("path", ["/data", "/alias"])
def test_lasting_mismatch_makes_only_its_filesystem_unknown(
    host: FakeHost, path: str, wrong: int | OSError
) -> None:
    host.kernel[path] = [wrong]

    results = collect()

    assert outcome(results["/data"]) == (Status.UNKNOWN, NOT_CONFIRMED)
    assert outcome(results["/"]) == OK
    unconfirmed = [m.mount_point.decode() for m in results["/data"].mounts if not m.confirmed]
    assert unconfirmed == [path]
    assert host.table_reads == 4


def test_denied_alias_is_shown_but_does_not_change_the_status(host: FakeHost) -> None:
    host.kernel["/alias"] = [DENIED]

    result = collect()["/data"]

    assert outcome(result) == OK
    assert [m.confirmation_reason for m in result.mounts] == [None, Reason.PERMISSION_DENIED]
    assert host.table_reads == 2


def test_denied_primary_is_unknown_even_with_a_readable_alias(host: FakeHost) -> None:
    host.kernel["/data"] = [DENIED]

    assert outcome(collect()["/data"]) == (Status.UNKNOWN, Reason.PERMISSION_DENIED)
    assert {path for _, path in host.measured} == {"/"}


def test_unreadable_fdinfo_is_not_a_confirmation(
    host: FakeHost, monkeypatch: pytest.MonkeyPatch
) -> None:
    def deny_fdinfo(path: str, mode: str) -> io.BytesIO:
        if "fdinfo" in path:
            raise DENIED
        return host.open(path, mode)

    monkeypatch.setattr(disk, "open", deny_fdinfo)

    # The path itself was accessible, so "permission denied" would be wrong here.
    assert outcome(collect()["/data"]) == (Status.UNKNOWN, NOT_CONFIRMED)
    assert host.measured == []
    assert not host.open_descriptors


def test_ambiguous_mounts_are_unknown_and_both_reported(host: FakeHost) -> None:
    host.tables = [ROOT + DATA + "4 1 8:3 / /data rw - ext4 /dev/sdc1 rw\n"]

    results = [evaluate(raw) for raw in disk.collect_filesystems()]

    assert [(r.device_number, *outcome(r)) for r in results] == [
        ("8:1", Status.OK, None),
        ("8:2", Status.UNKNOWN, NOT_CONFIRMED),
        ("8:3", Status.UNKNOWN, NOT_CONFIRMED),
    ]


# Changes while collecting


def test_change_is_resolved_by_the_repeat(host: FakeHost) -> None:
    host.tables = [ROOT, TABLE, TABLE]

    assert {path: outcome(result) for path, result in collect().items()} == {"/": OK, "/data": OK}
    assert host.table_reads == 4


def test_irrelevant_change_is_ignored(host: FakeHost) -> None:
    host.tables = [TABLE, TABLE + "9 1 0:9 / /run/x rw - tmpfs tmpfs rw\n"]

    collect()

    assert host.table_reads == 2


CHANGED = (Status.UNKNOWN, Reason.MOUNT_TABLE_CHANGED)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param(ROOT + DATA, ROOT, id="removed"),
        pytest.param(ROOT, ROOT + DATA, id="added"),
        pytest.param(ROOT + DATA, TABLE, id="new alias"),
        pytest.param(ROOT + DATA, ROOT + DATA.replace("sdb1 rw", "sdb1 ro"), id="remounted"),
    ],
)
def test_lasting_change_makes_only_its_filesystem_unknown(
    host: FakeHost, first: str, second: str
) -> None:
    host.tables = [first, second, first, second]

    results = collect()

    assert {path: outcome(r) for path, r in results.items()} == {"/": OK, "/data": CHANGED}
    assert host.table_reads == 4


def test_filesystem_that_was_never_checked_is_not_shown_as_confirmed(host: FakeHost) -> None:
    host.tables = [ROOT, ROOT + DATA, ROOT, ROOT + DATA]

    (mount,) = collect()["/data"].mounts

    assert not mount.confirmed


def test_failed_second_read_is_resolved_by_the_repeat(host: FakeHost) -> None:
    host.tables = [TABLE, GONE, TABLE]

    assert {path: outcome(result) for path, result in collect().items()} == {"/": OK, "/data": OK}
    assert host.table_reads == 4


# Root filesystem


@pytest.mark.parametrize("fstype", ["overlay", "nfs4", "squashfs", "9p", "zfs", "fuse.x", "tmpfs"])
def test_unsupported_root_is_unknown_and_never_queried(host: FakeHost, fstype: str) -> None:
    host.tables = [f"1 0 0:5 / / rw - {fstype} src rw\n" + DATA]

    results = collect()

    assert outcome(results["/"]) == (Status.UNKNOWN, Reason.UNSUPPORTED_FILESYSTEM)
    assert results["/"].detail == fstype
    assert outcome(results["/data"]) == OK
    assert {path for _, path in host.measured} == {"/data"}


def test_missing_root_is_unknown_and_other_filesystems_are_kept(host: FakeHost) -> None:
    host.tables = [DATA]

    results = collect()

    assert outcome(results[""]) == (Status.UNKNOWN, Reason.ROOT_NOT_FOUND)
    assert outcome(results["/data"]) == OK


@pytest.mark.parametrize(
    ("tables", "reason"),
    [
        ([""], Reason.ROOT_NOT_FOUND),
        ([ROOT + "garbage\n"], Reason.MOUNT_TABLE_INVALID),
        ([GONE], Reason.UNAVAILABLE),
        ([DENIED], Reason.PERMISSION_DENIED),
        ([TABLE, GONE], Reason.UNAVAILABLE),
    ],
    ids=["empty", "malformed", "missing", "denied", "second read fails"],
)
def test_unusable_table_gives_one_unknown_result(
    host: FakeHost, tables: list[str | OSError], reason: Reason
) -> None:
    host.tables = tables

    results = collect()

    assert list(results) == [""]
    assert outcome(results[""]) == (Status.UNKNOWN, reason)


# Read-only filesystems


@pytest.mark.parametrize("options", ["ro", "rw,emergency_ro"])
@pytest.mark.parametrize("failure", [None, OSError(5, "Input/output error")])
def test_read_only_filesystem_is_unknown(
    host: FakeHost, options: str, failure: OSError | None
) -> None:
    host.tables = [ROOT + f"2 1 8:2 / /data ro - ext4 /dev/sdb1 {options}\n"]
    host.used["/data"] = 100
    if failure is not None:
        host.failures = {"space": failure, "inodes": failure}

    assert outcome(collect()["/data"]) == (Status.UNKNOWN, Reason.READ_ONLY_MOUNT)


def test_mounts_that_disagree_about_read_only_are_a_changed_table(host: FakeHost) -> None:
    host.tables = [ROOT + DATA + ALIAS.replace("sdb1 rw", "sdb1 ro")]

    assert outcome(collect()["/data"]) == CHANGED


# The real kernel


def check_path(path: str, change_id: Callable[[int], int]) -> Reason | None:
    """Run the kernel check for an entry with this path and the real mount ID of `/`."""
    descriptor = os.open("/", os.O_PATH)
    try:
        with open(f"/proc/self/fdinfo/{descriptor}", encoding="ascii") as file:
            fields = dict(text.split(":\t") for text in file.read().splitlines())
    finally:
        os.close(descriptor)
    mount_id = change_id(int(fields["mnt_id"]))
    entries = parse_mountinfo(f"{mount_id} 0 8:1 / {path} rw - ext4 src rw\n".encode())
    assert not isinstance(entries, Missing)
    (mount,) = select_visible(entries)
    assert isinstance(mount, SelectedMount)
    return disk._check_with_kernel(mount)


def test_real_kernel_check() -> None:
    assert check_path("/", lambda mount_id: mount_id) is None
    assert check_path("/", lambda mount_id: mount_id + 1) is NOT_CONFIRMED
    assert check_path("/no/such/path", lambda mount_id: mount_id) is NOT_CONFIRMED


def test_every_filesystem_of_this_host_can_be_evaluated() -> None:
    results = collect()

    assert "/" in results
    assert all(result.reason is not Reason.MOUNT_TABLE_INVALID for result in results.values())
