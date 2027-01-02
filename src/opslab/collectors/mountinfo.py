"""Parses the mount table and selects the mounts to report. It performs no I/O.

The rules come from "Filesystem selection", "Parsing `mountinfo`" and "Mount selection
rule for stacked mounts" in docs/architecture.md.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from opslab.models import Missing, Reason

SUPPORTED_TYPES = frozenset({"ext2", "ext3", "ext4", "xfs", "btrfs", "vfat", "exfat", "f2fs"})

ROOT = b"/"

_NUMBER = re.compile(rb"[0-9]+")
_DEVICE_NUMBER = re.compile(rb"[0-9]+:[0-9]+")
_ESCAPE = re.compile(rb"\\([0-3][0-7]{2})")


@dataclass(frozen=True, slots=True)
class MountEntry:
    """One line of the table, with decoded fields."""

    mount_id: int
    parent_id: int
    device_number: str
    root: bytes
    mount_point: bytes
    mount_options: bytes
    filesystem_type: str
    source: bytes
    superblock_options: bytes


@dataclass(frozen=True, slots=True)
class SelectedMount:
    """A mount that is not hidden. If `ambiguous`, the table alone cannot confirm that."""

    entry: MountEntry
    ambiguous: bool = False


@dataclass(frozen=True, slots=True)
class MountGroup:
    """All selected mounts of one filesystem, the primary mount first."""

    mounts: tuple[SelectedMount, ...]

    @property
    def primary(self) -> MountEntry:
        return self.mounts[0].entry

    @property
    def supported(self) -> bool:
        return self.primary.filesystem_type in SUPPORTED_TYPES


def parse_mountinfo(table: bytes) -> tuple[MountEntry, ...] | Missing:
    """Parse every line. One malformed line rejects the table, as it could hide a filesystem."""
    # splitlines() would also split at a carriage return, which the kernel does not escape.
    lines = table.removesuffix(b"\n").split(b"\n") if table else []
    entries: dict[int, MountEntry] = {}
    for number, line in enumerate(lines, start=1):
        entry = _parse_line(line)
        if entry is None:
            return Missing(Reason.MOUNT_TABLE_INVALID, f"line {number} is malformed")
        if entry.mount_id in entries:
            return Missing(Reason.MOUNT_TABLE_INVALID, f"line {number} repeats a mount ID")
        entries[entry.mount_id] = entry
    if _has_parent_cycle(entries):
        return Missing(Reason.MOUNT_TABLE_INVALID, "the parent IDs form a cycle")
    return tuple(entries.values())


def _parse_line(line: bytes) -> MountEntry | None:
    # An empty source leaves two spaces in a row, so empty fields must be kept.
    fields = line.split(b" ")
    try:
        separator = fields.index(b"-", 6)
        mount_id, parent_id, device_number, root, mount_point, mount_options = fields[:6]
        # Some filesystems do not escape spaces in their options, which are the last field.
        filesystem_type, source, *superblock_options = fields[separator + 1 :]
    except ValueError:
        return None
    if not (
        _NUMBER.fullmatch(mount_id)
        and _NUMBER.fullmatch(parent_id)
        and _DEVICE_NUMBER.fullmatch(device_number)
        and mount_point.startswith(b"/")
        and mount_options
        and filesystem_type
        and any(superblock_options)
    ):
        return None
    return MountEntry(
        mount_id=int(mount_id),
        parent_id=int(parent_id),
        device_number=device_number.decode("ascii"),
        root=_decode(root),
        mount_point=_decode(mount_point),
        mount_options=_decode(mount_options),
        # A FUSE program chooses part of its type name, so the name can hold any byte.
        filesystem_type=_decode(filesystem_type).decode("utf-8", "backslashreplace"),
        source=_decode(source),
        superblock_options=_decode(b" ".join(superblock_options)),
    )


def _decode(field: bytes) -> bytes:
    """Replace each octal escape once, so `\\134040` becomes the text `\\040`."""
    return _ESCAPE.sub(lambda match: bytes([int(match[1], 8)]), field)


def _has_parent_cycle(entries: Mapping[int, MountEntry]) -> bool:
    for entry in entries.values():
        seen: set[int] = set()
        current: MountEntry | None = entry
        while current is not None and not _is_tree_root(current):
            if current.mount_id in seen:
                return True
            seen.add(current.mount_id)
            current = entries.get(current.parent_id)
    return False


def _is_tree_root(entry: MountEntry) -> bool:
    """The root of a mount namespace is its own parent."""
    return entry.parent_id == entry.mount_id


def select_groups(entries: Iterable[MountEntry]) -> tuple[MountGroup, ...]:
    """Group the visible mounts of supported types, plus any mount at `/`, by device number."""
    groups: dict[str, list[SelectedMount]] = {}
    for mount in select_visible(entries):
        entry = mount.entry
        if entry.filesystem_type in SUPPORTED_TYPES or entry.mount_point == ROOT:
            groups.setdefault(entry.device_number, []).append(mount)
    ordered = (_order(mounts) for mounts in groups.values())
    return tuple(sorted(ordered, key=lambda g: (g.primary.mount_point, g.primary.mount_id)))


def _order(mounts: Sequence[SelectedMount]) -> MountGroup:
    # `/` needs no special rule, because it is the shortest possible path. The mount ID only
    # keeps the order stable if ambiguous mounts share a path.
    primary = min(
        mounts,
        key=lambda m: (len(m.entry.mount_point), m.entry.mount_point, m.entry.mount_id),
    )
    aliases = sorted(
        (mount for mount in mounts if mount is not primary),
        key=lambda m: (m.entry.mount_point, m.entry.mount_id),
    )
    return MountGroup((primary, *aliases))


def select_visible(entries: Iterable[MountEntry]) -> tuple[SelectedMount, ...]:
    """Drop every mount that another one hides. This needs all entries, of any type."""
    by_id = {entry.mount_id: entry for entry in entries}
    children: dict[int, list[MountEntry]] = {}
    for entry in by_id.values():
        if not _is_tree_root(entry):
            children.setdefault(entry.parent_id, []).append(entry)
    selected = (_select(entry, by_id, children) for entry in by_id.values())
    return tuple(mount for mount in selected if mount is not None)


def _select(
    entry: MountEntry,
    by_id: Mapping[int, MountEntry],
    children: Mapping[int, Sequence[MountEntry]],
) -> SelectedMount | None:
    """Return None if the mount is hidden."""
    if any(child.mount_point == entry.mount_point for child in children.get(entry.mount_id, ())):
        return None  # Another mount is stacked on this one.

    ambiguous = False
    current: MountEntry | None = entry
    # Walk up the tree. The walk ends at a parent that is not in the table, which is normal.
    while current is not None and not _is_tree_root(current):
        for sibling in children[current.parent_id]:
            if sibling is current:
                continue
            if sibling.mount_point == current.mount_point:
                ambiguous = True
            elif _is_above(sibling.mount_point, current.mount_point):
                return None
        current = by_id.get(current.parent_id)
    return SelectedMount(entry, ambiguous)


def _is_above(directory: bytes, path: bytes) -> bool:
    """Compare whole components, so `/data` is not above `/data-old`."""
    return directory == ROOT or path.startswith(directory + b"/")
