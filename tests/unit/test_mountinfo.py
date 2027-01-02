"""Check parsing of the mount table and the choice of mounts, without a real host."""

import pytest

from opslab.collectors.mountinfo import (
    MountEntry,
    parse_mountinfo,
    select_groups,
    select_visible,
)
from opslab.models import Missing, Reason


def line(
    mount_id: int,
    parent_id: int,
    mount_point: str,
    *,
    device: str = "8:1",
    fstype: str = "ext4",
    optional: str = "",
    source: str = "/dev/sda1",
    options: str = "rw",
    super_options: str = "rw",
) -> str:
    middle = f" {optional}" if optional else ""
    return (
        f"{mount_id} {parent_id} {device} / {mount_point} {options}{middle}"
        f" - {fstype} {source} {super_options}\n"
    )


def parse(*lines: str) -> tuple[MountEntry, ...]:
    entries = parse_mountinfo("".join(lines).encode())
    assert not isinstance(entries, Missing)
    return entries


def parse_one(text: str) -> MountEntry:
    (entry,) = parse(text)
    return entry


def visible(*lines: str) -> set[int]:
    """Return the IDs of visible mounts. None of them may be ambiguous."""
    mounts = select_visible(parse(*lines))
    assert not any(mount.ambiguous for mount in mounts)
    return {mount.entry.mount_id for mount in mounts}


def groups(*lines: str) -> list[list[str]]:
    """Return the mount points of each group, the primary one first."""
    return [
        [mount.entry.mount_point.decode() for mount in group.mounts]
        for group in select_groups(parse(*lines))
    ]


# Parsing


def test_all_fields() -> None:
    text = "87 86 8:48 /sub /mnt/distro ro,relatime shared:3 - ext4 /dev/sdd rw,errors=remount-ro\n"
    assert parse_one(text) == MountEntry(
        mount_id=87,
        parent_id=86,
        device_number="8:48",
        root=b"/sub",
        mount_point=b"/mnt/distro",
        mount_options=b"ro,relatime",
        filesystem_type="ext4",
        source=b"/dev/sdd",
        superblock_options=b"rw,errors=remount-ro",
    )


@pytest.mark.parametrize(
    "optional", ["", "shared:1", "shared:1 master:2", "shared:1 master:2 propagate_from:3 new"]
)
def test_any_number_of_optional_fields(optional: str) -> None:
    assert parse_one(line(1, 0, "/a", optional=optional)) == parse_one(line(1, 0, "/a"))


def test_mount_point_named_like_the_separator() -> None:
    assert parse_one(line(1, 0, "/-")).mount_point == b"/-"


@pytest.mark.parametrize(
    ("escaped", "expected"),
    [
        (r"/a\040b", b"/a b"),
        (r"/a\011b", b"/a\tb"),
        (r"/a\012b", b"/a\nb"),
        (r"/a\134b", b"/a\\b"),
        (r"/a\043b", b"/a#b"),
        (r"/a\134040b", b"/a\\040b"),
        (r"/a\999b", b"/a\\999b"),
        ("/a\rb", b"/a\rb"),
    ],
)
def test_escapes_are_decoded_once(escaped: str, expected: bytes) -> None:
    entry = parse_one(line(1, 0, escaped, source=escaped))
    assert (entry.mount_point, entry.source) == (expected, expected)


def test_non_utf8_path_and_type() -> None:
    table = b"1 0 0:5 / /caf\xe9 rw - fuse.\xe9 src rw\n"
    entries = parse_mountinfo(table)
    assert not isinstance(entries, Missing)
    assert (entries[0].mount_point, entries[0].filesystem_type) == (b"/caf\xe9", "fuse.\\xe9")


def test_empty_source_and_space_in_superblock_options() -> None:
    entry = parse_one("1 0 0:5 / /a rw - 9p  rw,path=C:\\My Files\n")
    assert (entry.source, entry.superblock_options) == (b"", b"rw,path=C:\\My Files")


@pytest.mark.parametrize(
    "bad",
    [
        "\n",
        "garbage\n",
        "1 0 8:1 / /a rw ext4 /dev/sda1 rw\n",
        "1 0 8:1 / /a - ext4 /dev/sda1 rw\n",
        "1 0 8:1 / /a rw - ext4 /dev/sda1\n",
        "1 0 8:1 / /a rw - ext4 /dev/sda1 \n",
        "1 0 8:1 / /a rw -  /dev/sda1 rw\n",
        "1 0 8:1 / /a  - ext4 /dev/sda1 rw\n",
        "x 0 8:1 / /a rw - ext4 /dev/sda1 rw\n",
        "+1 0 8:1 / /a rw - ext4 /dev/sda1 rw\n",
        "1 -1 8:1 / /a rw - ext4 /dev/sda1 rw\n",
        "1 0 8 / /a rw - ext4 /dev/sda1 rw\n",
        "1 0 8:1 / a rw - ext4 /dev/sda1 rw\n",
    ],
)
def test_one_malformed_line_rejects_the_table(bad: str) -> None:
    table = (line(50, 0, "/") + bad + line(51, 50, "/b")).encode()
    assert parse_mountinfo(table) == Missing(Reason.MOUNT_TABLE_INVALID, "line 2 is malformed")


def test_repeated_mount_id_and_parent_cycle_reject_the_table() -> None:
    repeated = (line(1, 0, "/") + line(1, 0, "/a")).encode()
    assert parse_mountinfo(repeated) == Missing(
        Reason.MOUNT_TABLE_INVALID, "line 2 repeats a mount ID"
    )
    cycle = (line(1, 2, "/a") + line(2, 1, "/a/b")).encode()
    assert parse_mountinfo(cycle) == Missing(
        Reason.MOUNT_TABLE_INVALID, "the parent IDs form a cycle"
    )


def test_empty_table_has_no_entries() -> None:
    assert parse_mountinfo(b"") == ()


# Visible mounts

ROOT_LINE = line(1, 0, "/")


def test_top_of_a_stack_is_visible_in_any_order() -> None:
    lower, upper = line(2, 1, "/a"), line(3, 2, "/a")
    assert visible(ROOT_LINE, lower, upper) == {1, 3}
    assert visible(upper, lower, ROOT_LINE) == {1, 3}


def test_older_mount_moved_on_top_is_visible() -> None:
    # Mount 2 is older and listed first, but its parent shows that it is on top.
    assert visible(ROOT_LINE, line(2, 3, "/a"), line(3, 1, "/a")) == {1, 2}


def test_mount_hidden_by_a_parent_directory() -> None:
    assert visible(ROOT_LINE, line(2, 1, "/a/b"), line(3, 1, "/a")) == {1, 3}


def test_everything_below_a_hidden_mount_is_hidden() -> None:
    hidden_child = line(3, 2, "/a/b/c")
    assert visible(ROOT_LINE, line(2, 1, "/a/b"), hidden_child, line(4, 1, "/a")) == {1, 4}


def test_same_path_under_a_hidden_and_a_visible_parent() -> None:
    lines = (line(2, 1, "/a"), line(3, 2, "/a/b"), line(4, 2, "/a"), line(5, 4, "/a/b"))
    assert visible(ROOT_LINE, *lines) == {1, 4, 5}


def test_paths_are_compared_by_whole_components() -> None:
    assert visible(ROOT_LINE, line(2, 1, "/data-old"), line(3, 1, "/data")) == {1, 2, 3}


def test_mount_over_root_hides_everything_else() -> None:
    assert visible(ROOT_LINE, line(2, 1, "/a"), line(3, 1, "/")) == {3}


def test_root_that_is_its_own_parent() -> None:
    root = line(1, 1, "/")
    assert visible(root, line(2, 1, "/a")) == {1, 2}
    assert visible(root, line(2, 1, "/a"), line(3, 1, "/")) == {3}


def test_unsupported_type_can_hide_a_supported_mount() -> None:
    assert groups(ROOT_LINE, line(2, 1, "/a/b", device="8:2")) == [["/"], ["/a/b"]]
    hiding = line(3, 1, "/a", device="0:9", fstype="tmpfs")
    assert groups(ROOT_LINE, line(2, 1, "/a/b", device="8:2"), hiding) == [["/"]]


def test_two_children_at_one_path_are_ambiguous() -> None:
    lines = (ROOT_LINE, line(2, 1, "/a"), line(3, 1, "/a"), line(4, 3, "/a/b"), line(5, 1, "/c"))
    mounts = select_visible(parse(*lines))
    assert {m.entry.mount_id: m.ambiguous for m in mounts} == {
        1: False,
        2: True,
        3: True,
        4: True,
        5: False,
    }


# Filter, groups and primary mount


@pytest.mark.parametrize("fstype", "ext2 ext3 ext4 xfs btrfs vfat exfat f2fs".split())
def test_supported_types_are_kept(fstype: str) -> None:
    assert groups(ROOT_LINE, line(2, 1, "/a", device="8:2", fstype=fstype)) == [["/"], ["/a"]]


UNSUPPORTED_TYPES = (
    "overlay nfs nfs4 cifs smb3 ceph squashfs 9p zfs fuse fuseblk fuse.sshfs tmpfs".split()
)


@pytest.mark.parametrize("fstype", UNSUPPORTED_TYPES)
def test_unsupported_types_are_kept_only_at_root(fstype: str) -> None:
    other = line(2, 1, "/a", device="0:5", fstype=fstype)
    assert groups(ROOT_LINE, other) == [["/"]]

    root = line(1, 0, "/", device="0:5", fstype=fstype)
    (group, supported) = select_groups(parse(root, line(2, 1, "/a", device="8:2")))
    assert (group.primary.mount_point, group.supported) == (b"/", False)
    assert supported.supported


def test_grouping_uses_the_device_number_and_not_the_source() -> None:
    same_number = line(2, 1, "/a", source="/dev/mapper/x")
    assert groups(ROOT_LINE, same_number) == [["/", "/a"]]
    same_source = line(2, 1, "/a", device="8:2")
    assert groups(ROOT_LINE, same_source) == [["/"], ["/a"]]


def test_btrfs_subvolumes_on_different_member_devices_are_one_group() -> None:
    first = line(
        2, 1, "/a", device="0:40", fstype="btrfs", source="/dev/sdb", super_options="rw,subvol=/a"
    )
    second = line(
        3, 1, "/b", device="0:40", fstype="btrfs", source="/dev/sdc", super_options="rw,subvol=/b"
    )
    assert groups(ROOT_LINE, first, second) == [["/"], ["/a", "/b"]]


def test_primary_is_the_shortest_path_then_byte_order() -> None:
    lines = [
        line(number, 1, path, device="8:2")
        for number, path in enumerate(["/a/long", "/zz", "/bb", "/a/b"], start=2)
    ]
    assert groups(ROOT_LINE, *lines) == [["/"], ["/bb", "/a/b", "/a/long", "/zz"]]
