"""AT-15 and AT-16: compare the reported mounts with findmnt and with the kernel.

run_mount_tests.sh prepares the fixtures and then starts these tests as a normal user.
Without it, only the mounts that the host already has are checked.
"""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from opslab import evaluator, validator
from opslab.collectors.disk import RawFilesystem, collect_filesystems
from opslab.collectors.mountinfo import (
    SUPPORTED_TYPES,
    MountEntry,
    parse_mountinfo,
    select_visible,
)
from opslab.models import FilesystemResult, Missing, Mount, Reason, Status

# Mounts of each filesystem that must be reported, the primary one first. The names are
# the ones that run_mount_tests.sh gives to the devices.
GROUPS = {
    "a": ["groups/a", "groups/a-longer", "groups/bind"],
    "b": ["groups/b"],
    "lvm": ["groups/lvm", "groups/lvm-dm"],
}
BTRFS = ["groups/btrfs-a", "groups/btrfs-b"]
VISIBLE = {
    "stacked-top": ["visible/stacked"],
    "moved-older": ["visible/moved"],
    "missing-parent": ["visible/missing"],
    "exists-parent": ["visible/exists"],
    "twice-parent": ["visible/twice"],
    "twice-top": ["visible/twice/sub"],
    "beside": ["visible/pa"],
    "beside-b": ["visible/pa-b"],
    "aliases": ["visible/aliases/1", "visible/aliases/2", "visible/aliases/3"],
    "covered": ["visible/covered/1"],
    "covering": ["visible/covered/2"],
    "below": ["visible/below/1"],
    "private-alias": ["visible/open", "visible/private/alias"],
    "private-primary": ["visible/private/primary"],
}
DENIED = {"visible/private/alias", "visible/private/primary"}


@pytest.fixture
def fixtures() -> Path:
    path = os.environ.get("OPSLAB_FIXTURES")
    if path is None:
        pytest.skip("needs the fixtures of run_mount_tests.sh")
    assert os.getuid() != 0, "OpsLab must be tested as a normal user"
    return Path(path)


def read_table() -> tuple[MountEntry, ...]:
    entries = parse_mountinfo(Path("/proc/self/mountinfo").read_bytes())
    assert not isinstance(entries, Missing)
    return entries


def kernel_mount_id(path: bytes) -> int | Reason | None:
    """Ask the kernel which mount a path leads to. None means that the path is missing."""
    try:
        descriptor = os.open(path, os.O_PATH)
    except PermissionError:
        return Reason.PERMISSION_DENIED
    except FileNotFoundError:
        return None
    try:
        text = Path(f"/proc/self/fdinfo/{descriptor}").read_text()
    finally:
        os.close(descriptor)
    return int(text.split("mnt_id:")[1].split()[0])


def reported_mounts() -> list[Mount]:
    return [mount for raw in collect_filesystems() for mount in raw.filesystem.mounts]


def evaluate(raw: RawFilesystem) -> FilesystemResult:
    if raw.problem is not None:
        return evaluator.unknown_filesystem(raw.filesystem, raw.problem)
    assert raw.filesystem.type is not None
    space = validator.validate_space(raw.total_space, raw.used_space, raw.available_space)
    inodes = validator.validate_inodes(raw.filesystem.type, raw.total_inodes, raw.free_inodes)
    return evaluator.evaluate_filesystem(raw.filesystem, space, inodes)


def below(directory: Path) -> dict[str, tuple[RawFilesystem, list[str]]]:
    """Return the filesystems below a directory by device number, with their relative paths."""
    found = {}
    for raw in collect_filesystems():
        paths = [Path(os.fsdecode(mount.mount_point)) for mount in raw.filesystem.mounts]
        if any(path.is_relative_to(directory) for path in paths):
            assert raw.filesystem.device_number is not None
            relative = [str(path.relative_to(directory.parent)) for path in paths]
            found[raw.filesystem.device_number] = (raw, relative)
    return found


def devices(fixtures: Path) -> dict[str, str]:
    """Read the device number of each fixture, as written by run_mount_tests.sh."""
    lines = (fixtures / "devices").read_text().splitlines()
    return {name: number for name, number in (line.split() for line in lines)}


# All mounts of the host, including the fixtures


def test_at15_every_field_matches_findmnt() -> None:
    columns = "ID,PARENT,MAJ:MIN,TARGET,SOURCE,FSROOT,FSTYPE,VFS-OPTIONS,FS-OPTIONS"
    command = ["findmnt", "--kernel", "--nofsroot", "--list", "--json", "--output", columns]
    output = subprocess.run(command, check=True, capture_output=True).stdout
    rows = json.loads(os.fsdecode(output))["filesystems"]
    native: dict[int, dict[str, Any]] = {int(row["id"]): row for row in rows}
    parsed = {entry.mount_id: entry for entry in read_table()}

    mounts = reported_mounts()
    names = "maj:min target source fsroot fstype vfs-options fs-options".split()
    for mount in mounts:
        entry, row = parsed[mount.mount_id], native[mount.mount_id]
        assert entry.parent_id == int(row["parent"])
        assert [row[name] for name in names] == [
            entry.device_number,
            os.fsdecode(mount.mount_point),
            os.fsdecode(mount.source),
            os.fsdecode(mount.root),
            entry.filesystem_type,
            os.fsdecode(mount.mount_options),
            os.fsdecode(mount.superblock_options),
        ]
    print(f"{len(mounts)} reported mounts match")


def test_at15_groups_match_the_kernel() -> None:
    """Find the visible mounts with the kernel alone, without the parent ID rule."""
    expected: dict[str, set[int]] = {}
    for entry in read_table():
        if entry.filesystem_type in SUPPORTED_TYPES:
            if kernel_mount_id(entry.mount_point) == entry.mount_id:
                expected.setdefault(entry.device_number, set()).add(entry.mount_id)

    reported: dict[str, set[int]] = {}
    for raw in collect_filesystems():
        filesystem = raw.filesystem
        confirmed = {mount.mount_id for mount in filesystem.mounts if mount.confirmed}
        if filesystem.type in SUPPORTED_TYPES and confirmed:
            assert filesystem.device_number is not None
            reported[filesystem.device_number] = confirmed
        paths = [mount.mount_point for mount in filesystem.mounts]
        assert paths[0] == min(paths, key=lambda path: (len(path), path))
        assert paths[1:] == sorted(paths[1:])

    print(f"{len(reported)} filesystems match")
    assert reported == expected


def test_at16_selection_matches_the_kernel_for_every_mount() -> None:
    entries = read_table()
    selected = {mount.entry.mount_id for mount in select_visible(entries)}
    answers = [(entry, kernel_mount_id(entry.mount_point)) for entry in entries]
    checked = [pair for pair in answers if pair[1] is not Reason.PERMISSION_DENIED]

    print(f"{len(checked)} mounts checked, {len(entries) - len(checked)} not accessible")
    wrong = [
        entry
        for entry, answer in checked
        if (answer == entry.mount_id) != (entry.mount_id in selected)
    ]
    assert wrong == []


def test_at16_confirmation_matches_the_kernel_for_every_reported_mount() -> None:
    for mount in reported_mounts():
        expected = mount.confirmation_reason or mount.mount_id
        assert kernel_mount_id(mount.mount_point) == expected


# Fixtures


def test_at15_fixture_groups(fixtures: Path) -> None:
    found = below(fixtures / "groups")
    numbers = devices(fixtures)
    expected = {numbers[name]: paths for name, paths in GROUPS.items()}
    if "btrfs" in numbers:
        # The kernel assigns this number, so the device does not show it.
        (number,) = [n for n, (raw, _) in found.items() if raw.filesystem.type == "btrfs"]
        expected[number] = BTRFS
    print("Btrfs " + ("checked" if "btrfs" in numbers else "NOT checked on this system"))

    # The tmpfs and squashfs fixtures must not be in the result.
    assert {number: paths for number, (_, paths) in found.items()} == expected
    assert all(mount.confirmed for raw, _ in found.values() for mount in raw.filesystem.mounts)


def test_at15_lvm_sources_are_kept_per_mount(fixtures: Path) -> None:
    raw, _ = below(fixtures / "groups")[devices(fixtures)["lvm"]]
    sources = [os.fsdecode(mount.source) for mount in raw.filesystem.mounts]
    print(sources)
    assert sources[0].startswith("/dev/mapper/")
    assert sources[1].startswith("/dev/dm-")


def test_at16_fixture_mounts(fixtures: Path) -> None:
    found = below(fixtures / "visible")
    numbers = devices(fixtures)

    assert {number: paths for number, (_, paths) in found.items()} == {
        numbers[name]: paths for name, paths in VISIBLE.items()
    }
    for raw, paths in found.values():
        for mount, path in zip(raw.filesystem.mounts, paths, strict=True):
            denied = Reason.PERMISSION_DENIED if path in DENIED else None
            assert mount.confirmation_reason is denied, path
    print(f"{len(found)} visible filesystems, hidden ones not reported")


def test_at16_private_directory(fixtures: Path) -> None:
    found = below(fixtures / "visible")
    numbers = devices(fixtures)

    alias = evaluate(found[numbers["private-alias"]][0])
    assert (alias.status, alias.reason) == (Status.OK, None)
    primary = evaluate(found[numbers["private-primary"]][0])
    assert (primary.status, primary.reason) == (Status.UNKNOWN, Reason.PERMISSION_DENIED)


def test_at16_totals_identify_the_visible_filesystem(fixtures: Path) -> None:
    totals = []
    for raw, paths in below(fixtures / "visible").values():
        if raw.problem is not None:
            continue
        command = ["df", "-B1", "--output=size", str(fixtures / paths[0])]
        output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
        assert raw.total_space == int(output.split()[-1]), paths[0]
        totals.append(raw.total_space)
    # Every fixture has another size, so a hidden filesystem could not go unnoticed.
    assert len(set(totals)) == len(totals) == len(VISIBLE) - 1


def test_at16_mount_over_root_of_a_running_process() -> None:
    if "OPSLAB_ROOT_COVERED" not in os.environ:
        pytest.skip("needs the second run of run_mount_tests.sh")
    (raw,) = collect_filesystems()
    (mount,) = raw.filesystem.mounts
    assert mount.mount_point == b"/"
    result = evaluate(raw)
    assert (result.status, result.reason) == (Status.UNKNOWN, Reason.MOUNT_NOT_CONFIRMED)
