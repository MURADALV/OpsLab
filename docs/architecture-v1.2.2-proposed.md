# OpsLab Architecture Design v1.2.2 (proposed)

| | |
|---|---|
| **Date** | 2026-12-27 |
| **Status** | **Proposed.** Correction of [v1.2.1](architecture.md), which applies until this version is approved. No design decision changes |
| **Supersedes** | v1.2.1, once approved |
| **Implementation** | Phase 0 in progress. No monitoring features |
| **Not yet verified** | Resource figures, storage estimates, mount rules on both VMs, and Btrfs grouping on a real Btrfs filesystem |

## 1. Changes

### Changes from v1.2.1

These are corrections of outdated facts and of one instruction that could not be followed. Design decisions, MVP scope, thresholds, exit codes and acceptance tests are unchanged.

| # | Section | Change | Reason |
|---|---|---|---|
| 1 | Header, 7 | Python validation results for WSL2 and both VMs recorded | v1.2.1 said that WSL2 steps 5 to 8 and both VMs were unchecked |
| 2 | 7 | Acceptance platforms named | The VM versions are now confirmed |
| 3 | 7 | Recovery steps for a failed `pip check` | v1.2.1 referred to a lock file, but the project has none |
| 4 | 17 | R7 describes only what is still untested | The VM environments are now recorded; the risk itself stays open |

### Changes from v1.2

| # | Change | Reason | Unit tests (section 11) | Acceptance |
|---|---|---|---|---|
| 1 | Every unsupported type at `/` gives UNKNOWN; behavior listed per type | v1.2 measured an overlay root but gave UNKNOWN for a network root, and did not define the others | Root filesystem | AT-17 |
| 2 | APIs for space and inodes fixed; inode formula and missing data defined | v1.2 did not name the APIs or explain `f_favail` | Inodes, Thresholds | AT-5, AT-6 |
| 3 | Filesystems grouped by the kernel's device number from `mountinfo`, not by device path | Paths can differ for one filesystem, and Btrfs shows only one of its devices | Filesystem grouping | AT-15 |
| 4 | Stacked mounts resolved through the parent ID relationship, using `/proc/self/mountinfo` as the only mount table; the kernel's mount ID confirms the choice | The v1.2 rule "last one listed" gave a wrong answer in 3 test cases | Mount visibility, Mount table | AT-16 |
| 5 | Component diagram shows the Result object between Status Service and Renderer; mount metadata is stored per mount point | v1.2 did not show what the renderers receive, and one shared set of mount options could not describe several mounts | Output, Mount metadata | AT-9, AT-18 |
| 6 | A supported filesystem that is read-only gives UNKNOWN with the reason `read_only_mount`; space and inode thresholds are not applied | A full read-only image caused a false CRIT on WSL2, while ignoring read-only filesystems could hide a real filesystem error | Read-only filesystems, Output | AT-18 |
| 7 | The performance target applies only to responsive local filesystems; no hard time limit is promised | NFR-1 contradicted risk R4: Python cannot interrupt a blocked kernel I/O call | None: performance is measured on real systems | AT-13 |

**Changes from the earlier v1.2.1 drafts**

- `psutil.disk_partitions(all=True)` is no longer used for mount discovery, because it lacks the mount ID and device number needed by changes 3 and 4. psutil still supplies disk space. **Approved by the reviewer (D16).**
- The Btrfs lookup through `/sys` and its unreliable fallback are removed. One rule now covers all supported types.
- The earlier recommendation for risk R1, showing read-only filesystems without a status, was **rejected by the reviewer** and is replaced by change 6.
- Mount selection now uses the **parent ID** relationship across the whole mount tree. The previous draft used the kernel's mount ID as the selector; it is now only a check.
- `mountinfo` parsing rules are specified in full.
- Mount options and superblock options are evaluated separately. A filesystem whose visible mounts are all read-only is **no longer** treated as read-only if its superblock is writable.
- The kernel mount ID check now covers **every reported mount point**, including aliases, not only the primary mount.
- `mount_read_only` belongs to each mount, and `filesystem_read_only` to the filesystem group.
- AT-15 no longer requires every selected path to appear in `psutil.disk_partitions(all=True)`.
- NFR-1, AT-13, R4 and R5 no longer imply guarantees that the design cannot give.

**Unchanged:** MVP scope, status precedence, threshold values, exit codes, security constraints, decisions D16 and D17, and AT-1 to AT-12 and AT-14. AT-13 and AT-15 are updated, and AT-16 to AT-18 are new.

## 2. Scope

### MVP (v0.1)

| ID | Requirement |
|---|---|
| FR-1 | Report hostname, distribution, kernel, architecture, logical CPU count and total RAM |
| FR-2 | Report CPU utilization over a 1-second sample, plus load averages |
| FR-3 | Report RAM and swap usage |
| FR-4 | Report space and inode usage once for each selected local filesystem, as defined in section 4 |
| FR-5 | Report uptime and boot time |
| FR-6 | Provide `opslab status` with OK, WARN, CRIT and UNKNOWN results and defined exit codes |
| FR-7 | Provide `opslab status --json` with the same data |

Unit tests are a required deliverable. JSON output is retained because it lets acceptance tests compare values without parsing display text.

**Excluded from the MVP:** stored data, configuration files, scheduling, reports, logs, service checks, network access, child processes and Docker.

### Later releases

| Feature | Release |
|---|---|
| Configuration, service checks, SQLite history, reporting, scheduling, journald inspection | v0.2 |
| Web dashboard, read-only API, Docker | v0.3 |
| Prometheus, Grafana, Alertmanager | v0.4 |
| Ansible and multiple hosts | v0.5 |

### Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | **Performance target:** under normal conditions, with responsive local filesystems, `status` completes in under 3 s and uses under 100 MB RSS. This is not a hard time limit: a blocked kernel I/O call can delay it indefinitely (risk R4) |
| NFR-2 | One failed collector does not prevent the others from reporting |
| NFR-3 | Runs without root, persists no application data, and opens no network connections. Python's bytecode cache is the only permitted file write (section 4) |
| NFR-4 | Behaves consistently on the supported Ubuntu and AlmaLinux versions |
| NFR-5 | Never presents an unavailable or invalid measurement as healthy |

## 3. Design decisions

| ID | Decision | Rationale | Trade-off | Status |
|---|---|---|---|---|
| D1 | Modular monolith | Simple to test and maintain | Less distributed-systems practice | Kept |
| D2 | Native collection | A container has a different view of mounts, processes and systemd | Docker arrives later | Kept |
| D3 | systemd timer with a one-shot process | No custom daemon to maintain | Not suited to sub-minute sampling | Planned for v0.2 |
| D4 | SQLite history | No database server | Single host only | Planned for v0.2, subject to the benchmark |
| D5 | Inspect logs, do not store them | Limits exposure of sensitive data | No long-term log search | Planned for v0.2 |
| D6 | CI from Phase 0 | Cheap early, costly to retrofit | Slightly longer setup | Kept |
| D7 | psutil is the only MVP runtime dependency | Small attack surface | Some CLI code and the mount table reader written by hand | Kept |
| D8 | Python 3.12 is the minimum, not the only version | Works where a distribution ships something newer | More versions to test | Kept |
| D9 | Fixed thresholds in the MVP | Avoids premature configuration design | Users cannot tune them until v0.2 | Approved |
| D10 | Local filesystems only | A dead network mount can block a process beyond the reach of a Python timeout | NFS and SMB are not monitored | Clarified |
| D11 | Overall status precedence is CRIT > UNKNOWN > WARN > OK | A warning must not hide a failed measurement | An unreadable value can outrank a real warning | Approved |
| D12 | Each filesystem is reported once, under one primary mount point; grouping uses `major:minor` from `mountinfo` | Prevents duplicate warnings; does not depend on device names | Other mount points appear only as aliases | Kept, grouping key changed |
| D13 | Python's default bytecode caching is allowed | It is an interpreter optimization and holds no measurements | The process is not strictly write-free by default | Kept |
| D14 | An unsupported root filesystem type gives UNKNOWN | The most important filesystem must never be skipped or assumed healthy | Hosts with a ZFS root, and containers, always report at least UNKNOWN | **New** |
| D15 | `psutil.disk_usage()` supplies disk space; `os.statvfs()` supplies inodes | psutil does not report inodes, and both work without root or child processes | Space and inodes come from two calls a moment apart | **New** |
| D16 | `/proc/self/mountinfo` is the only mount table; the parent ID relationship selects the visible mount, and the kernel's mount ID confirms it | Neither listing order nor the largest mount ID reliably shows which mount is on top | A small parser and tree check must be written and tested | **Approved** |
| D17 | A supported filesystem with a read-only superblock gives UNKNOWN (`read_only_mount`) and counts toward the overall status | The MVP cannot tell an intended read-only filesystem from a filesystem error | Hosts with an intended read-only filesystem always report at least UNKNOWN | **New**, reviewer decision |

## 4. MVP behavior

### Components

| Component | Responsibility | Must not |
|---|---|---|
| **CLI** | Parse arguments, set exit codes, catch internal errors | Contain monitoring logic |
| **Status Service** | Start collection, isolate failures, build one Result and pass it to the selected renderer | Format output |
| **Collectors** | Read one area of the host | Decide health status |
| **Validator** | Reject impossible values | Silently correct them |
| **Evaluator** | Apply thresholds and the read-only rule, keep UNKNOWN results, combine statuses | Perform I/O |
| **Renderers** | Turn a Result into sanitized text or JSON | Read from the host, change the Result or recalculate a status |

The validator, evaluator and domain models must not import psutil. They can then be fully tested without a real host.

### Measurement definitions

| Measurement | Definition | WARN | CRIT |
|---|---|---|---|
| CPU | Time not spent in idle or I/O wait, over 1 second | ≥ 85% | ≥ 95% |
| RAM | `(MemTotal − MemAvailable) / MemTotal` | ≥ 85% | ≥ 95% |
| Disk space | `used / (used + available to normal users)`, as in `df`, not rounded before evaluation | ≥ 80% | ≥ 90% |
| Inodes | `used / total` | ≥ 80% | ≥ 90% |
| Load, swap, uptime, system information | Informational | None | None |

The disk space and inode thresholds apply only to filesystems with a writable superblock. Read-only filesystems follow their own rule below.

A 1-second CPU sample can flag a harmless spike or miss a short one. This is a known MVP limitation.

### Filesystem selection

**Supported types:** `ext2`, `ext3`, `ext4`, `xfs`, `btrfs`, `vfat`, `exfat` and `f2fs`. Any other type is unsupported.

**Mount table source:** `/proc/self/mountinfo`, as seen by the OpsLab process. `/etc/mtab`, `/etc/fstab`, `/proc/self/mounts` and `df` output are not used.

| Step | Rule |
|---|---|
| 1. Read the table | Parse every line using the parsing rules below |
| 2. Filter | Keep entries with a supported type, plus every entry at `/` |
| 3. Keep visible mounts | Apply the parent ID rule below. It uses **all** entries, including unsupported types, because any mount can hide another |
| 4. Check `/` | If the visible root has an unsupported type, or there is none, apply the root rules below |
| 5. Group | Entries with the same `major:minor` form one group |
| 6. Choose the primary mount | Use `/` if it is in the group; otherwise the shortest path; if lengths are equal, the first in byte order |
| 7. Check read-only state | Decide whether the group is read-only, using the rule below |
| 8. Check with the kernel, then measure | Confirm every mount point in the group with the kernel check below, then query space and inodes once, through the primary mount |
| 9. Confirm | Read the table again. If a relevant entry changed or the kernel check failed, repeat once. If the problem remains, the result is UNKNOWN with the reason "mount table changed" or "mount selection not confirmed" |

**Consequences**

- **Bind mounts, repeated mounts and Btrfs subvolumes** of one filesystem give **one result**. The other paths are listed as aliases, each with its own mount metadata.
- **Different partitions or logical volumes** remain separate, even on the same physical disk.
- **Aliases have no status of their own** and are never counted in the overall status.
- **If the primary mount cannot be read**, the group is UNKNOWN. OpsLab does not switch to an alias, so results stay predictable.

### Parsing `mountinfo`

| Field | Content | Use |
|---|---|---|
| 1 | Mount ID | Identifies the entry |
| 2 | Parent ID | Mount selection |
| 3 | `major:minor` | Grouping |
| 4 | Root of the mount within its filesystem | Metadata only |
| 5 | Mount point | Path to measure |
| 6 | **Mount options**, for this mount only | Metadata only |
| 7 | **Optional fields**, zero or more | Skipped |
| 8 | Separator: a single `-` | Ends the optional fields |
| 9 | Filesystem type | Type filter |
| 10 | Source | Metadata only |
| 11 | **Superblock options**, for the whole filesystem | Read-only rule |

- **Separator:** after the six fixed fields, find the first field that is exactly `-`. The number of optional fields is never assumed. Fields 9 to 11 are read relative to the separator.
- **Escapes:** decode `\040` (space), `\011` (tab), `\012` (newline) and `\134` (backslash). The kernel also writes `#` as `\043` in the source field, so all three-digit octal escapes are decoded.
- **Order:** split into fields first, then decode each field **once**. For example, `\134040` means the text `\040`, not a space.
- **Options:** split at commas and compare whole words. `errors=remount-ro` does **not** mean `ro`.
- **Encoding:** paths are handled as bytes, because Linux paths need not be valid UTF-8. They are sanitized only for output.
- **Malformed line:** all disk results are UNKNOWN with the reason "mount table invalid". Skipping the line could hide a filesystem.

### Mount selection rule for stacked mounts

The **parent ID** relationship selects the visible mount. When a mount is stacked on another at the same path, its parent is the mount underneath.

A mount is visible only if **both** conditions are true:

1. **Nothing is stacked on it.** No other mount has it as parent and uses the same mount point.
2. **Nothing hides its path.** Follow the parent IDs from the mount up to the root. At each step, no other child of the same parent may be mounted at the current mount point or at a directory above it.

- Paths are compared by whole components, so `/data` does not hide `/data-old`.
- The walk ends when the parent has no entry in the table. This is normal for the process's root.
- **Never used:** the last line, the largest mount ID or the listing order. Mount IDs can be reused, and an older mount can be moved on top of a newer one.
- **Ambiguous table:** if two children of one parent have the same mount point, the parent ID cannot decide between them. The result for that path is UNKNOWN with the reason "mount selection not confirmed"; neither entry is silently dropped.
- Condition 2 is necessary. The Linux manual page states that the top mount is accessible only if its path is not itself hidden by a stacked mount.

**Kernel check.** For **every mount point that OpsLab reports**, primary and alias, OpsLab opens the path with `O_PATH` and reads `mnt_id` from `/proc/self/fdinfo/`. This check **never selects** a mount; it only confirms the choice.

| Result | Primary mount | Alias |
|---|---|---|
| IDs match | Confirmed | Confirmed |
| IDs differ, or the path is missing | Repeat once from step 1. If it happens again, the group is UNKNOWN: "mount selection not confirmed" | Same as for the primary mount |
| Permission denied | The group is UNKNOWN: "permission denied" | The alias is shown as **not confirmed**, with the reason "permission denied". The group keeps its status |

- **Why a mismatched alias affects the group:** the table and the kernel disagree, so the path may lead to a different filesystem that would otherwise be missed.
- **Why a permission error on an alias does not:** nothing contradicts the table, and the filesystem is measured through a confirmed primary mount. Otherwise, one private directory could make `/` permanently UNKNOWN for a normal user.
- An unconfirmed alias is never presented as confirmed or left out.
- If a group is both unconfirmed and read-only, "mount selection not confirmed" is the reported reason, because the read-only state depends on the correct selection.

The check is needed because a mount placed over `/` does not change the root of processes that are already running. The table alone cannot show this.

### Root filesystem rules

| Type at `/` | At `/` | At other mount points | Reason |
|---|---|---|---|
| Supported types | Measured | Measured | Local storage with well-defined values |
| `overlay` | UNKNOWN | Excluded | Reports the space of the filesystem behind its writable layer, so the values do not describe the overlay itself |
| Network: `nfs`, `nfs4`, `cifs`, `smb3`, `ceph` | UNKNOWN | Excluded | A dead server can block the query beyond a Python timeout (D10) |
| `squashfs` | UNKNOWN | Excluded | Read-only image, always 100% full; would cause a false CRIT |
| `9p` | UNKNOWN | Excluded | Shared from another system, such as Windows drives in WSL2 |
| `zfs` | UNKNOWN | Excluded | Datasets share pool space, which needs ZFS-specific logic |
| FUSE: `fuse`, `fuseblk`, `fuse.*` | UNKNOWN | Excluded | Depends on a user-space process that can hang or report arbitrary values |
| Anything else, such as `tmpfs` | UNKNOWN | Excluded | Not tested by OpsLab |
| No visible entry for `/` | UNKNOWN | Not applicable | The root cannot be identified |

- **There are no exceptions:** an unsupported type at `/` is never measured.
- Both disk space and inodes are UNKNOWN, with the reason "unsupported filesystem type" and the type name, or "root filesystem not found".
- Space and inodes of an unsupported root are **not queried**.
- The overall status is then UNKNOWN, or CRIT if another result is CRIT. It can never be OK or WARN.
- `status` inside a container normally reports UNKNOWN, because the root is usually `overlay`. This is intended, since collection is native (D2).

### Read-only filesystem rule

This rule applies to supported types, including at `/`. An unsupported root keeps its own rule.

**Two separate levels**

| Level | Source | Meaning | Effect on status |
|---|---|---|---|
| Mount | Field 6, mount options | Writing is blocked through **this mount** | None; reported as metadata |
| Superblock | Field 11, superblock options | The **whole filesystem** is read-only | UNKNOWN |

**A filesystem counts as read-only only if its superblock options contain `ro` or `emergency_ro`.** Newer kernels add `emergency_ro` after an ext4 error, while the same field still starts with `rw`.

| Mount options | Superblock options | Example | Result |
|---|---|---|---|
| `rw` | `rw` | Normal filesystem | Thresholds apply |
| `ro` | `rw` | Read-only bind mount | **Thresholds apply**: the filesystem can still fill up |
| `ro` | `ro` | Filesystem mounted read-only, such as the WSL2 image | UNKNOWN |
| `rw` | `ro` | ext4 after an error on older kernels | UNKNOWN |
| `rw` | `rw,emergency_ro` | ext4 after an error on newer kernels | UNKNOWN |

**Result**

| Aspect | Rule |
|---|---|
| Status | **UNKNOWN**, with the reason `read_only_mount`. One result covers both space and inodes |
| Thresholds | Space and inode WARN and CRIT limits are not applied, even at 100% |
| Overall status | The UNKNOWN **counts**, using CRIT > UNKNOWN > WARN > OK |
| Mount metadata | Always reported, separately for each mount point, using the model below |
| Space and inode values | Reported when available, marked as not evaluated |
| Never allowed | Showing the filesystem as OK, as "n/a", or leaving it out |

If the values cannot be read either, the reason stays `read_only_mount`, because it is known from the mount table.

**Effect on the overall status**

| Read-only filesystem | Highest other result | Overall | Exit code |
|---|---|---|---|
| UNKNOWN | OK | UNKNOWN | 3 |
| UNKNOWN | WARN | UNKNOWN | 3 |
| UNKNOWN | CRIT | CRIT | 2 |

### Filesystem and mount output model

Each filesystem group is one result that contains a list of its mounts. The model is the same for writable and read-only filesystems.

**Filesystem group**

| JSON field | Content |
|---|---|
| `status`, `reason` | Status of the group; the reason is `read_only_mount` for a read-only filesystem |
| `filesystem_read_only` | `true` if the superblock options contain `ro` or `emergency_ro` |
| `type`, `device_number` | Filesystem type and `major:minor` |
| `space`, `inodes` | Measured values, and whether thresholds were applied |
| `mounts` | One entry for each reported mount point |

**Each entry in `mounts`**

| JSON field | Content |
|---|---|
| `mount_point`, `role` | Path, and `primary` or `alias` |
| `mount_id`, `source`, `root` | Kernel mount ID, source, and the directory of the filesystem that is mounted |
| `mount_options`, `mount_read_only` | Options of **this mount**, and whether they contain `ro` |
| `superblock_options` | Raw superblock options from this mount's line |
| `confirmed`, `confirmation_reason` | Result of the kernel check, and the reason if it was not confirmed |

- `mount_read_only` never appears at group level, and `filesystem_read_only` never appears on a mount.
- Raw superblock options are kept per mount, because Btrfs includes the subvolume there and the text can differ. The read-only state must be the same on every line of a group; if it is not, the table is treated as changed.
- Mounts are listed with the primary first, then aliases in byte order.

**Text output** shows the two levels on separate lines. This illustrates the project's WSL2 root filesystem, with an example usage value:

```text
/  ext4  8:48  OK  space 1%
   filesystem: read-write
   mounts:
     /                 primary  read-write  confirmed
     /mnt/wslg/distro  alias    read-only   confirmed
```

The text renderer also shows the source, mount options and superblock options of each mount. It must never describe a filesystem as read-only because one of its mounts is.

### Read-only examples and limitation

**WSL2 example:** the read-only ext4 image under `/usr/src/linux-headers-…` is 100% full. It gives UNKNOWN, not CRIT. If everything else is OK, the overall status is UNKNOWN with exit code 3.

**Limitation:** the MVP **cannot reliably tell** whether read-only mode was intended or caused by a filesystem error. `emergency_ro` points to an error, but its absence proves nothing. See risks R1 and R9.

### Filesystem identity and grouping

**Why resolving symbolic links is not enough**

| Case | Problem with device paths |
|---|---|
| LVM or encrypted volumes | `/dev/mapper/name` and `/dev/dm-0` can both be real device nodes, with no link between them |
| `/dev/root`, or a device node missing in a restricted environment | The path cannot be resolved |
| Device removed and its name reused | An old path can point to a different device, so two filesystems could be merged |
| Multi-device Btrfs | Only one member device is shown, and it can change |

**Rule:** entries with the same `major:minor` value in `mountinfo` belong to one filesystem.

**What `major:minor` means**

- The Linux manual page defines it as **the `st_dev` value of files on that filesystem**.
- It is **not a physical disk identifier**. Two partitions on one disk have different values. LVM, encrypted and RAID volumes have the number of the virtual device, not of the disks below.
- Filesystems without a single block device, such as Btrfs and tmpfs, get a number assigned by the kernel with major number 0.
- **Btrfs exception:** `os.stat()` returns a different `st_dev` for each subvolume, while `mountinfo` shows one value for the whole filesystem. OpsLab therefore reads the value from `mountinfo` and never calculates it with `os.stat()`.

**Reliability and limits**

- The value identifies a filesystem only **while it is mounted**. It can change after a reboot or remount, so it must never be stored as a permanent identity in v0.2.
- In the WSL2 tests, `major:minor` matched `st_dev` on ext4 and tmpfs, a bind mount shared its source's value, and separate filesystems had different values. The Btrfs behavior was confirmed only in Linux source code.
- **It has not been run on a real Btrfs filesystem.** If the Btrfs part of AT-15 fails, Btrfs is removed from the supported types for v0.1: UNKNOWN at `/`, excluded elsewhere.
- Btrfs space is a kernel estimate, especially with RAID profiles or devices of different sizes. OpsLab shows the same view as `df`.
- A missing or failing Btrfs member device is not detected. Array health is outside the MVP scope.

### Disk and inode data sources

| API | Assessment | Use in the MVP |
|---|---|---|
| `psutil.disk_partitions(all=True)` | Lists all mounts, but has no mount ID, parent ID, device number or superblock options. It also reads `/etc/mtab` if that is a regular file, which can be outdated | Replaced by `mountinfo` for discovery. Informational comparison only, never a pass condition |
| `psutil.disk_partitions()` with the default `all=False` | Omits types such as `overlay`, which would hide an unsupported root | Not used |
| `psutil.disk_usage(path)` | Correct byte values, but its `percent` is rounded to one decimal place | Disk space: `total`, `used` and `free` only |
| `os.statvfs(path)` | Provides inode counts, which psutil does not | Inodes |

**Disk space**

- `percentage = used / (used + free) × 100`, where `free` means available to normal users.
- The percentage is not rounded before evaluation. With psutil's rounded value, 79.96% would become 80.0% and trigger WARN.
- If any other block calculation is needed, block counts from `os.statvfs()` are multiplied by `f_frsize`, not `f_bsize`.

**Inodes**

| Field | Meaning | Use |
|---|---|---|
| `f_files` | Total inodes | Total |
| `f_ffree` | Free inodes | Free |
| `f_favail` | Free inodes for unprivileged processes, according to POSIX | **Not used.** On Linux, glibc simply copies `f_ffree` into it |

- `used = f_files − f_ffree`
- `percentage = used / f_files × 100`, the same basis as `df -i`

| Situation | Result |
|---|---|
| `f_files` is 0 on Btrfs, VFAT or exFAT | "n/a" in text and `null` in JSON; no effect on status |
| `f_files` is 0 on ext2/3/4, XFS or F2FS | UNKNOWN, reason "invalid", because these types should report inodes |
| `f_ffree` is greater than `f_files` | UNKNOWN, reason "invalid" |
| `os.statvfs()` fails | UNKNOWN for inodes, reason "unavailable" |

Missing inode information is **never shown as 0% used**. On XFS, the total is a kernel estimate that can change as free space changes.

Space and inodes are read by separate calls. Values from the two calls are never combined, and a failure in one does not discard the other.

### Unavailable and invalid values

| Situation | Example | Result |
|---|---|---|
| Unavailable | A file is missing or permission is denied | UNKNOWN, with a reason |
| Invalid | NaN, a negative value, a percentage above 100, or available RAM above total | UNKNOWN, with a reason |
| Not applicable | No swap, or a Btrfs, VFAT or exFAT filesystem that reports no inode count | Shown as "n/a"; no effect on status |
| Missing system information | No distribution name | Shown as "unavailable"; no effect on status |

CPU, RAM, disk and uptime are **required measurements**: if any is unavailable or invalid, that result is UNKNOWN.

### Overall status

**CRIT > UNKNOWN > WARN > OK**

The overall status is the highest-ranked individual status present.

| Individual results | Overall |
|---|---|
| OK, OK, WARN | WARN |
| OK, WARN, UNKNOWN | UNKNOWN |
| WARN, UNKNOWN, CRIT | CRIT |

This ranking is defined explicitly and does **not** follow the numeric order of the exit codes, where CRIT is 2 and UNKNOWN is 3.

### Exit codes

| Code | Meaning |
|---|---|
| 0 / 1 / 2 / 3 | OK / WARN / CRIT / UNKNOWN |
| 64 | Incorrect command usage (argparse normally uses 2, which would look like CRIT) |
| 70 | Internal OpsLab error |

If Python fails before OpsLab starts, the exit code can still be 1. Automation should therefore also require valid JSON output.

### File-write policy

| Category | Examples | MVP rule |
|---|---|---|
| **Application data** | Measurements, history, logs, configuration, temporary or state files | **Never written** |
| **Python bytecode cache** | `.pyc` files and their `__pycache__` directories, including the temporary file Python renames into place | Permitted; created by the interpreter, contains compiled code only |
| **Standard output and error** | Terminal output, or a file chosen through shell redirection | Permitted; the shell opens the file, not OpsLab |
| **Installation** | Files written by `pip` | Outside the runtime requirement |

- `pip` normally compiles bytecode during installation, so a regular run often writes nothing. A missing or outdated cache can still cause a write.
- OpsLab must work when its installation directory is read-only. Python then continues without updating the cache.
- Users who need no file writes at all can set `PYTHONDONTWRITEBYTECODE=1`. OpsLab does not set it, because that would slow startup when the cache is missing.

## 5. Component architecture diagram

Solid arrows show the MVP data flow. Dashed arrows and the v0.2 group are not part of the MVP.

```mermaid
flowchart TB
    user["User"]

    subgraph mvp["MVP v0.1"]
        cli["CLI: opslab status"]
        service["Status Service"]
        collectors["Collectors: system, CPU, RAM, disk, uptime"]
        validator["Validator"]
        evaluator["Evaluator"]
        result["Result: one read-only object"]
        renderer["Renderer: text or JSON"]
        output["Output: standard output"]
        exitcode["Exit code, set by CLI"]
    end

    subgraph host["Linux host"]
        psutil["psutil"]
        statvfs["Python os.statvfs"]
        kernel["Kernel interfaces and filesystems"]
    end

    subgraph planned["Planned v0.2"]
        timer["systemd timer"]
        config["TOML configuration"]
        checks["Service checks"]
        logs["Journald reader"]
        reports["Reports"]
        storage["Storage module"]
        db[("SQLite")]
    end

    user -->|"runs"| cli
    cli -->|"request"| service
    service -->|"start collection"| collectors
    collectors -->|"raw measurements"| validator
    validator -->|"valid or UNKNOWN"| evaluator
    evaluator -->|"evaluated status"| service
    service -->|"builds"| result
    result -->|"all data"| renderer
    result -->|"overall status"| exitcode
    renderer -->|"sanitized text or JSON"| output

    collectors --> psutil
    collectors -->|"inodes"| statvfs
    collectors --> kernel
    psutil --> kernel
    statvfs --> kernel

    timer -.-> cli
    config -.-> service
    service -.-> checks
    service -.-> storage
    storage -.-> db
    cli -.-> logs
    cli -.-> reports
    reports -.-> storage
```

The arrows describe how data moves, not which module imports which. The Status Service coordinates every step, so collectors, validator and evaluator remain independent of each other.

### Status Service, Result and Renderer

| Step | What happens |
|---|---|
| 1 | The evaluator returns individual statuses and the overall status to the Status Service |
| 2 | The Status Service combines them with the measurements into **one Result** |
| 3 | The selected renderer receives the complete Result and produces text or JSON |
| 4 | The CLI writes the output, then sets the exit code from the overall status in the **same Result** |

The Result contains the collection time in UTC, the OpsLab version, system information, each measurement with its value, unit, status and reason, the mounts of each filesystem group, and the overall status.

It is a domain model, so it does not depend on psutil or on any output format. Because both renderers and the exit code use the same read-only object, they cannot disagree. In v0.2 the storage module can save the same Result.

## 6. Data flow diagram

```mermaid
flowchart LR
    start["opslab status"] --> collect["Collect each measurement"]
    collect --> available{"Available?"}
    available -->|"No"| unknown["UNKNOWN with reason"]
    available -->|"Yes"| valid{"Valid?"}
    valid -->|"No"| unknown
    valid -->|"Yes"| readonly{"Read-only filesystem?"}
    readonly -->|"Yes"| unknown
    readonly -->|"No"| evaluate["Apply thresholds"]
    evaluate --> result["OK, WARN or CRIT"]
    unknown --> combine["Combine: CRIT, UNKNOWN, WARN, OK"]
    result --> combine
    combine --> sanitize["Sanitize host strings"]
    sanitize --> output["Text or JSON output"]
    output --> code["Exit code"]
    combine -.->|"v0.2"| store[("SQLite")]
    store -.->|"v0.2"| report["Reports"]
```

The read-only check applies only to filesystems; other measurements take the "No" path. An UNKNOWN read-only filesystem keeps its mount metadata.

The MVP persists no application data. Measurements are discarded when the command exits.

## 7. Python compatibility

### Policy

1. OpsLab requires Python **3.12 or newer**. CI defines the tested versions, initially 3.12, 3.13 and 3.14. A newer version is unsupported until it is added to CI.
2. Documentation and scripts never assume that `python3` is a suitable version.
3. A versioned interpreter creates a virtual environment. After that, OpsLab always runs through the environment's own path.
4. The system `python3` is never replaced or redirected, because `apt` and `dnf` tooling can depend on it.
5. Packages are never installed into the system Python, and `sudo pip` is never used.
6. **The matrix below is guidance, not proof.** A machine is supported only after it passes the validation steps.

### Platform matrix

Repository metadata was checked on 2026-12-25. The validation steps below were run on 2026-12-27 (UTC+4):

| Machine | OS | Interpreter | Result |
|---|---|---|---|
| WSL2 | Ubuntu 26.04.1 LTS | `python3.14`, 3.14.4 | 8/8 PASS |
| Ubuntu VM | Ubuntu 26.04.1 LTS | `python3.14`, 3.14.4 | 8/8 PASS |
| AlmaLinux VM | AlmaLinux 10.3 | `python3.12`, 3.12.16 | 8/8 PASS |

The evidence is in the [Phase 0 report](phases/phase-0.md#machine-validation). These results match the matrix. The other platforms in it have not been validated.

| Platform | Release status | Default `python3` | Interpreter to validate | Expected packages |
|---|---|---|---|---|
| Ubuntu 26.04 LTS | Current LTS | 3.14 | `python3.14` | `python3.14`, `python3.14-venv` |
| Ubuntu 24.04 LTS | Previous LTS | 3.12 | `python3.12` | `python3.12`, `python3.12-venv` |
| Ubuntu 22.04 LTS | Older LTS | 3.10, too old | None from the standard repositories assumed | Upgrade the VM |
| Ubuntu 26.10 | Current interim release | 3.14 | `python3.14` | Best effort; not an acceptance platform |
| AlmaLinux 10 (10.3) | Current major version | 3.12 | `python3.12` | `python3` from BaseOS |
| AlmaLinux 9 (9.9) | Previous major version | 3.9, too old | `python3.12` | `python3.12`, `python3.12-pip` from AppStream |

- **Alternative on AlmaLinux:** Python 3.14 is also in AppStream for versions 9 and 10. Use 3.12 as the default for consistency.
- **Acceptance platforms:** Ubuntu 26.04 LTS and AlmaLinux 10, the versions confirmed on the VMs.
- **Third-party package repositories** are not a default option, because they add another party to trust.

### Mandatory environment validation

Run every step on WSL2 and on each VM. In the commands, replace `3.12` with the interpreter selected for that machine.

| Step | Command | Pass condition | If it fails |
|---|---|---|---|
| 1. Identify the OS | `cat /etc/os-release` | Platform is in the matrix | Stop: unsupported |
| 2. Query the enabled repositories | Ubuntu: `apt-cache policy python3.12 python3.12-venv`<br>AlmaLinux: `dnf list --showduplicates python3.12 python3.12-pip` | A candidate or installed version is shown | Refresh package metadata and retry; otherwise choose another supported interpreter |
| 3. Find the interpreter | `command -v python3.12` | An absolute path | Install the package confirmed in step 2 |
| 4. Check the real version | `python3.12 --version` | Matches the selected version and is at least 3.12 | Stop and correct the installation |
| 5. Create the environment | `python3.12 -m venv .venv` | Exit code 0 | On Ubuntu, usually a missing `venv` package |
| 6. Check its interpreter | `.venv/bin/python --version` | Same version as step 4 | Delete and recreate it |
| 7. Check pip's target | `.venv/bin/python -m pip --version` | A path inside `.venv` | Stop: wrong environment |
| 8. Check dependencies after installation | `.venv/bin/python -m pip check` | No broken requirements | Follow the recovery steps below |

On AlmaLinux 10, the package is named `python3`, so use `dnf list python3` in step 2. The later commands still use `python3.12`.

The output is saved as Phase 0 evidence with the date, machine, OS version and interpreter path. If the matrix and a machine disagree, **the machine's result wins** and the matrix is corrected.

**Recovery when step 8 fails.** The project has no lock file, so an earlier set of versions cannot be restored exactly:

1. Save the output of `pip check` and `pip freeze` from the environment.
2. Delete only the project's `.venv` and repeat steps 5 to 7.
3. Upgrade `pip`, install the project again and repeat step 8.
4. If it still fails, stop. Correct the version ranges in `pyproject.toml` and let CI test the change. Do not force a package in by hand or with `--no-deps`.

Package metadata also declares the minimum version, so pip refuses unsupported interpreters. On WSL2, keep the repository in the Linux filesystem, not under `/mnt/c`, for better performance and correct permissions.

## 8. Technology stack and repository structure

| Technology | Release | Reason | Alternative considered |
|---|---|---|---|
| Python 3.12+ | v0.1 | Learning goal, strong testing tools | Go: single binary, different learning focus |
| psutil | v0.1 | Mature handling of Linux metrics | Direct `/proc` parsing, used as a test cross-check |
| argparse | v0.1 | Built in | Typer, reconsidered when commands multiply |
| pytest, Ruff, mypy | v0.1 | Tests, style, type safety | None needed |
| GitHub Actions | v0.1 | Integrated with the repository | GitLab CI |
| TOML, Pydantic | v0.2 | Strict configuration validation | YAML, which adds a parser dependency |
| SQLite | v0.2 | Real SQL without a server | PostgreSQL, unnecessary for one host |
| httpx | v0.2 | Detailed timeout and TLS control | `urllib`, easier to misuse |
| Bash, ShellCheck | v0.2 | Install and uninstall automation | Python scripts |

```text
opslab/
├── .github/workflows/
├── src/opslab/
│   ├── cli.py
│   ├── models.py
│   ├── service.py
│   ├── validator.py
│   ├── evaluator.py
│   ├── collectors/        # system, cpu, memory, disk, uptime
│   └── renderers/         # text, json
├── tests/
│   ├── unit/
│   └── acceptance/        # native-tool comparisons
├── docs/
│   ├── architecture.md
│   ├── adr/
│   ├── phases/
│   └── acceptance/        # recorded results per release
├── pyproject.toml
├── CHANGELOG.md
├── SECURITY.md
├── LICENSE
└── README.md
```

Directories for later releases are created only when their work begins.

## 9. Storage plan and benchmark (v0.2)

### Hypothesis

One sample per minute with 20 metrics, kept for 30 days, gives 43,200 runs and **864,000 metric rows**. That arithmetic is certain, but the size is not. The v1.0 estimate of 100–150 MB assumes about 116–174 bytes per row including indexes, and **has not been measured**.

### Benchmark design

| Aspect | Specification |
|---|---|
| Schemas | A: metric names stored in every row. B: names in a lookup table, referenced by ID |
| Metrics per sample | 20, 50 and 100 |
| Interval | 60 s and 15 s |
| Retention | 7, 30 and 90 days |
| Data | Reproducible synthetic values with realistic names, mount points and variation |
| Writes | One transaction per sample, as in real operation |
| Pruning | Fill to the retention limit, then simulate 7 more days of inserts and deletes |
| Platforms | Both VMs, on a native Linux filesystem; WSL2 for information only |
| Repetitions | 3 per configuration; report median and range |

**Method**

1. Run the default configuration (60 s, 20 metrics, 30 days) with both schemas.
2. Vary one factor at a time, then test the largest combination.
3. Collect real samples for 24 hours. Compare bytes per row with a synthetic 24-hour dataset. If they differ by more than 15%, correct the generator and repeat.

**Measurements**

- Database size and peak size including the temporary journal
- Bytes per row, split between tables and indexes
- Size after pruning; SQLite reuses freed space but does not normally shrink the file
- 95th percentile write time
- Query time for 24-hour and full-retention reports

### Decision rules

| Default configuration result | Action |
|---|---|
| ≤ 250 MB, writes ≤ 100 ms, 24-hour report ≤ 1 s | Accept 30-day retention |
| 250–500 MB, or a time limit missed | Adopt schema B or revise indexes, then retest |
| > 500 MB | Reduce retention or aggregate older data |

The 250 MB limit is a **preliminary target**, to be confirmed or revised from the benchmark results. The results are recorded in a decision record **before the schema is finalized**.

## 10. Security design

### Privileges and permissions

| | MVP (v0.1) | v0.2 |
|---|---|---|
| Identity | Invoking user | Dedicated `opslab` system account, no login shell or password |
| Root at runtime | Never required | Never required |
| Root at installation | Only for missing OS packages | Creating the account, directories and systemd units |
| Linux capabilities | None | None |
| Application data paths | None | `/var/lib/opslab` only |
| Configuration | None | Owned by root, readable by the `opslab` group |
| Network | None | Outbound to configured checks only |

In the MVP, Python may update its bytecode cache inside an installation the user already owns, as defined in section 4. In v0.2, the installation is owned by root and read-only to the service account.

An unreadable value becomes UNKNOWN. OpsLab never tries to elevate privileges.

### Subprocess execution

**The MVP starts no child processes.** From v0.2, only `systemctl` and `journalctl` are allowed, under these rules:

- Absolute executable paths and argument lists, never a shell
- Unit names validated against a strict pattern and unable to start with `-`
- Minimal, fixed environment and locale; no standard input
- Output size limited while reading
- Mandatory timeout, after which the whole process group is terminated and reaped
- Timeouts and unexpected exit codes become UNKNOWN

### Timeouts (v0.2)

| Operation | Limit |
|---|---|
| `systemctl` query | 3 s |
| `journalctl` query | 10 s |
| TCP connection | 3 s |
| HTTP connection / full request | 3 s / 10 s |
| Entire collection run | 30 s |
| systemd service limit | 45 s |

These limits cannot interrupt a process that is blocked in uninterruptible kernel I/O. systemd reports the timeout, but the process may remain until the I/O call returns (risk R4).

httpx timeouts apply to individual phases, not the whole request. The 10-second total therefore needs its own deadline, or a slow server could keep a check open.

### HTTP and TLS (v0.2)

- Certificate and hostname verification are always on, with TLS 1.2 as the minimum.
- There is **no option to disable verification**. Private services use a configured CA file.
- Only GET and HEAD are allowed; redirects are off by default.
- Response bodies are limited to 64 KB and never stored.
- Credentials in URLs are rejected, and proxy environment variables are ignored.
- Certificate failures are CRIT, with a specific message.

### Safe output

This applies to hostnames and mount points in the MVP, and to log entries from v0.2.

- Remove terminal escape sequences and control characters.
- Remove Unicode direction overrides, which can disguise text.
- Replace invalid UTF-8 and escape embedded line breaks.
- Limit line length and entry count, and say when output was truncated.
- Generate JSON with a standard encoder.

Automatic secret redaction is not promised, because it cannot be reliable. Users are warned to review output before sharing it.

### Optional journald access (v0.2)

- `opslab logs` runs as the **invoking user** and sees only what that user may already see.
- The `opslab` service account is **not** in the `systemd-journal` group by default.
- Access is needed only for a future scheduled log summary, and then through a separate, documented opt-in.
- Limited permissions produce a "partial results" warning, never "no errors found".
- Raw log content is never stored.

### systemd sandboxing (v0.2)

| Control | Setting | Caution |
|---|---|---|
| Privilege escalation | `NoNewPrivileges=yes`, empty `CapabilityBoundingSet=` | None expected |
| Filesystem | `ProtectSystem=strict`, `StateDirectory=opslab` | Confirm disk values and statuses are unchanged; see risk R10 |
| Home directories | `ProtectHome=read-only` | `yes` could hide a separate `/home` filesystem |
| Temporary files | `PrivateTmp=yes` | Check for duplicate or missing mounts |
| Devices and kernel | `PrivateDevices=yes`, `ProtectKernelTunables=yes`, `ProtectKernelModules=yes`, `ProtectControlGroups=yes` | Test on both distributions |
| Sockets | `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6` | `AF_UNIX` is needed to query systemd |
| System calls | `SystemCallFilter=@system-service` | Test after dependency upgrades |
| Resources | `MemoryMax=`, `TasksMax=`, `TimeoutStartSec=45s` | Set the first two from measured usage |

`ProcSubset=pid` must **not** be used, because it hides `/proc/meminfo` and similar files. The acceptance comparisons must be repeated inside the sandbox, and `systemd-analyze security` results recorded. SELinux stays enforcing on AlmaLinux.

## 11. Testing strategy and MVP acceptance

### Test levels

| Level | Purpose | Location |
|---|---|---|
| Unit | Validation, evaluation, rendering, exit codes, collector failures | Every commit |
| Compatibility | Unit suite across Python versions and in an AlmaLinux container | CI |
| Acceptance | Compare with native tools on real systems | Both VMs before release |

The AlmaLinux container checks packages and libraries, but uses the CI host's kernel. It does not replace the VM test. WSL2 results are recorded, but **both VMs must pass**.

### Required unit test cases

| Area | Cases |
|---|---|
| Unavailable | Missing file, permission denied, collector exception, empty mount table |
| Invalid | NaN, infinity, negative value, percentage above 100, zero RAM or disk total, available above total |
| Not applicable | No swap; zero total inodes on Btrfs, VFAT and exFAT |
| Inodes | Formula with known values; `f_favail` different from `f_ffree` has no effect; zero total on ext4, XFS and F2FS gives UNKNOWN; free above total gives UNKNOWN; `os.statvfs()` failure leaves the space result intact; "n/a" never becomes 0% |
| Thresholds | Just below, exactly at and just above every limit, including 79.96% disk usage staying OK |
| Overall status | All 15 non-empty combinations of the four statuses, checked against CRIT > UNKNOWN > WARN > OK |
| Filesystem filtering | Each supported type kept; `overlay`, network, squashfs, 9p, ZFS, FUSE and tmpfs excluded at mount points other than `/` |
| Root filesystem | Every row of the root table; unsupported types are never queried; overall status with an unsupported root is UNKNOWN, or CRIT when another result is CRIT |
| Disk status, read-write ext4 | Normal usage (50%) gives OK; 85% gives WARN; 95% gives CRIT |
| Read-only filesystems | ext4 at 100% space and 100% inodes gives UNKNOWN, never CRIT, OK or "n/a"; also at 50%; also at `/`; every row of the mount and superblock options table; `errors=remount-ro` alone is not read-only; values unavailable |
| Read-only and overall status | Read-only UNKNOWN combined with OK, WARN and CRIT gives UNKNOWN, UNKNOWN and CRIT, with exit codes 3, 3 and 2 |
| Filesystem grouping | Same number with different device paths gives one group; same path with different numbers gives two; bind and repeated mounts; Btrfs subvolumes and different member devices with one number |
| Mount visibility | Every mount selection case in section 11 rule verification; two children of one parent at the same path give UNKNOWN; parent missing from the table; the last line and largest ID are never preferred |
| Kernel check | Runs for the primary mount and every alias; mismatch and missing path on the primary and on an alias, each resolved by the repeat and not resolved; permission denied on the primary gives UNKNOWN; permission denied on an alias gives an unconfirmed alias and an unchanged group status |
| Mount metadata | One group with a writable and a read-only mount: correct `mount_read_only` for each, one `filesystem_read_only` for the group; different sources and superblock texts kept per mount; conflicting superblock read-only states treated as a changed table |
| Mount table | `\040`, `\011`, `\012`, `\134` and `\043`; single decoding of `\134040`; 0, 1, 2 and 4 optional fields; mount point named `-`; non-UTF-8 path; malformed line, empty or unreadable table |
| Primary mount | `/` preferred, shortest path, equal-length tie, unreadable primary with a readable alias |
| Output | Escape sequences in host strings; text, JSON and exit code agree for one Result; renderers do not change the Result; status, reason, both read-only levels, confirmation and metadata of every mount appear in both JSON and text |

### Acceptance tests

| ID | Test | Method | Pass criterion |
|---|---|---|---|
| AT-1 | System information | Compare with `/etc/os-release`, `uname`, `hostname`, `nproc --all` | Exact match |
| AT-2 | CPU | 10 paired samples with `mpstat 1 1`, at idle, partial load and full load | Median difference ≤ 5 percentage points per level |
| AT-3 | RAM total | Compare with `MemTotal` in `/proc/meminfo` | Exact match after unit conversion |
| AT-4 | RAM available | 10 paired samples with `MemAvailable` | Median difference ≤ 2% of total RAM |
| AT-5 | Disk space | For each **primary mount** reported, compare with `df -B1` given that path | Total exact; used within 1% of total; percentage within 1 point |
| AT-6 | Inodes | For each **primary mount** reported, compare with `df -i` given that path | Percentage within 1 point, or both show no inode data |
| AT-7 | Uptime | Compare with `/proc/uptime` and `uptime -s` | Within 2 seconds |
| AT-8 | Reboot | Run before and after a VM reboot | Uptime resets; boot time is correct |
| AT-9 | Exit codes | Trigger 0, 1, 2, 3, 64 and 70 using controlled inputs in tests | Exact match for all six |
| AT-10 | Real threshold | Fill a small dedicated ext4 test filesystem past 80%, then 90%, with all other results OK | WARN, then CRIT, with matching exit codes |
| AT-11 | Partial failure | Force one collector to fail while another reports WARN | Others still report; failed result and overall status are UNKNOWN |
| AT-12 | File writes and isolation | Three `strace` runs, described below | All conditions met |
| AT-13 | Performance | 20 consecutive runs under the normal conditions described below | Every run under 3 s and 100 MB RSS |
| AT-14 | Unit tests | Full suite with coverage | All pass; ≥ 85% overall; 100% branch coverage for validator and evaluator |
| AT-15 | Filesystem grouping | Compare with `findmnt --kernel`, `mountinfo` and kernel mount IDs, using the fixtures described below | Groups, primary mounts and aliases match exactly |
| AT-16 | Mount visibility | Recreate the stacked-mount and alias cases on each VM, as described below | The visible filesystem is reported and hidden ones never are; every reported mount point is checked with the kernel; the mount over `/` of a running process gives UNKNOWN |
| AT-17 | Unsupported root | Run `status` in a container with an `overlay` root, in CI and on one VM | `/` is UNKNOWN with the type name; overall is UNKNOWN or CRIT, with the matching exit code |
| AT-18 | Read-only and disk status | Mount ext4 fixtures at set usage levels, read-write and read-only, as described below | Status, reason, metadata, overall status and exit code match every row |

### AT-12: file writes and isolation

Run OpsLab directly through the virtual environment as a normal user. Trace the process and any children with `strace -f`, covering file, network and process system calls.

| Run | Setup | File-write condition |
|---|---|---|
| **A. Cache disabled** | `PYTHONDONTWRITEBYTECODE=1` | No attempt to create, modify, rename or delete any file or directory |
| **B. Default, cold cache** | OpsLab's `__pycache__` directories removed first | Every such attempt concerns only a `__pycache__` directory, a `.pyc` file, or Python's temporary file for it |
| **C. Read-only installation** | Installation not writable by the test user; cache removed first | Command succeeds with a normal status code, and no file is created or changed |

**What counts as a write**

- Opening a file with write, create or truncate flags, plus calls such as `mkdir`, `rename` and `unlink`.
- Failed attempts are included in runs A and B. In run C, failed attempts to update the bytecode cache are acceptable.
- Writing to inherited standard output or error is not counted. Neither is opening `/dev/null` or `/dev/tty`.

**Conditions for all three runs**

- No IPv4 or IPv6 socket is created. Local Unix sockets are allowed, because system libraries may use them, but they are recorded.
- No program is executed after the initial interpreter starts, and no child process is created. Threads are allowed.

Run A proves that OpsLab itself writes nothing. Run B proves that the only default writes come from Python's cache. Run C proves that the cache is optional.

### AT-13: performance under normal conditions

AT-13 verifies a target for a healthy, responsive system. It does **not** prove a maximum run time.

**Conditions, checked before the series**

- All filesystems that OpsLab selects are local, and `df` answers promptly for each of them.
- The kernel log shows no new storage errors or blocked-task messages.
- The VM is otherwise idle: no load test, backup or package update is running.

**Rules**

- Record the time and peak memory of all 20 runs, with the median and maximum.
- A slow run may **not** be discarded. If a condition was violated during the series, record the evidence and repeat the whole series.
- A run that exceeds 3 s while the conditions hold is a failure.
- Behavior with a blocked storage device is outside AT-13 and is covered by risk R4.

### AT-15: filesystem grouping

An administrator prepares the fixtures. OpsLab itself still runs as a normal user.

| Fixture | Expected result |
|---|---|
| One ext4 device mounted at two paths of different length | One result; the shorter path is primary, the other an alias |
| A bind mount of a directory on that device | Same result; added as an alias |
| A second ext4 device of equal size | A separate result |
| One LVM volume mounted through `/dev/mapper/` and through its `/dev/dm-` name | One result with one alias |
| A tmpfs mount and a squashfs mount | Neither reported |
| Two-device Btrfs with two subvolumes, each mounted by naming a different member device, on Ubuntu only | One result with one alias |

**Primary verification**

| Source | What it verifies |
|---|---|
| `findmnt --kernel`, with `ID`, `PARENT`, `MAJ:MIN`, `TARGET`, `SOURCE`, `FSTYPE`, `VFS-OPTIONS` and `FS-OPTIONS` | Parsing: every field of each reported mount matches |
| `/proc/self/mountinfo` | Grouping: the expected groups, primary mounts and aliases, derived by applying the section 4 rules |
| Kernel mount IDs from `fdinfo` | Selection: each reported path really leads to the reported mount |

- `findmnt --kernel` normally reads `mountinfo` itself, so it checks the parser but is not an independent source. The kernel mount ID is the independent check.
- `findmnt` can add the mounted directory to the source in brackets. Use `--nofsroot` when comparing sources.
- The remaining system mounts must match too, not only the fixtures.

**Informational only:** differences from `psutil.disk_partitions(all=True)` are recorded, but they never decide whether AT-15 passes.

The Btrfs case is limited to Ubuntu, because kernel support varies across AlmaLinux versions. Unit tests cover it on both.

### AT-16: mount visibility

- Use small ext4 filesystems of **different sizes** in a private mount namespace, so each reported total identifies its filesystem.
- Recreate every mount selection case in the temporary rule verification below, including an older mount moved on top of a newer one and a mount hidden by a parent directory.
- Compare the visible mounts chosen by OpsLab with the kernel's mount ID for every entry in the table.
- Independently check the mount ID of **every reported mount point, including every alias**, against the value in OpsLab's JSON output.

| Alias case | Expected result |
|---|---|
| One filesystem with a primary mount and two aliases | All three mount points confirmed |
| One alias then covered by another filesystem | The covered alias is no longer listed; the covering filesystem has its own result |
| One alias hidden by a mount on a parent directory | The hidden alias is not listed |
| One alias inside a directory the test user cannot enter | Alias shown as not confirmed, "permission denied"; group status unchanged |
| Primary mount inside a directory the test user cannot enter | Group is UNKNOWN, "permission denied" |

A mismatch on an alias is a timing problem that cannot be produced reliably on a real system, so it is covered by unit tests with simulated data.

- Compare the reported total with `df -B1` for the same path, and check that no hidden filesystem is reported.

### AT-18: read-only and disk status

An administrator prepares small ext4 filesystems on both VMs. All other results must be OK before the test, so that the fixtures alone decide the overall status.

| Run | Fixtures | Fixture status | Overall | Exit code |
|---|---|---|---|---|
| A | Read-write, about 50% full | OK | OK | 0 |
| B | Read-write, about 85% full | WARN | WARN | 1 |
| C | Read-write, about 95% full | CRIT | CRIT | 2 |
| D | Read-only, 100% full | UNKNOWN, `read_only_mount` | UNKNOWN | 3 |
| E | D together with B | UNKNOWN and WARN | UNKNOWN | 3 |
| F | D together with C | UNKNOWN and CRIT | CRIT | 2 |
| G | Read-write, about 95% full, with a read-only bind mount | One CRIT result; `filesystem_read_only` false; `mount_read_only` false for the primary and true for the alias | CRIT | 2 |
| H | Same filesystem as G, with only the read-only bind mount left mounted | CRIT; `filesystem_read_only` false; `mount_read_only` true | CRIT | 2 |

- `df` confirms the usage of each fixture before the run, within 1 percentage point.
- In runs D to H, text and JSON must both show the type, `filesystem_read_only` state, and each mount's path, source, options and read-only state. These must match `findmnt --kernel`.
- **WSL2 check:** on the project's WSL2, the read-only image must be reported as UNKNOWN with `read_only_mount`, not CRIT.

### Temporary rule verification (not OpsLab test results)

On 2026-12-26 the D16 rules were tried with a throwaway script on WSL2: Ubuntu 26.04.1, kernel 6.18.58.1, Python 3.14.4, in a private mount namespace. **33 of 33 checks passed.** This was a temporary check of the design rules, **not** a result of OpsLab's unit or acceptance tests.

| Area | Checks | Result | Covered |
|---|---|---|---|
| Parser | 15 | Passed | The four required escapes from recorded lines and from real mounts; `\043`; single decoding; 0, 1, 2 and 4 optional fields; mount point named `-` |
| Mount selection | 9 | Passed | Cases below, plus a comparison of every entry with the kernel's mount ID: 39 system mounts, then 57 with fixtures, no differences |
| Grouping | 4 | Passed | `major:minor` equals `st_dev` on ext4 and tmpfs; bind mount shares it; separate filesystems differ |
| Read-only | 5 | Passed | Read-only bind mount (`ro` / `rw`); read-only filesystem (`ro` / `ro`); WSL2 image; `emergency_ro` from a recorded line; `errors=remount-ro` ignored |

| Mount selection case | Last line | Parent ID, same path only | Parent ID, full rule |
|---|---|---|---|
| Two mounts stacked on one path | Correct | Correct | **Correct** |
| Older mount moved on top of a newer one | Wrong | Correct | **Correct** |
| Hidden by a parent directory; path missing | Not detected | Not detected | **Correct** |
| Hidden by a parent directory; path exists | Wrong | Wrong | **Correct** |
| Same path under a hidden and a visible parent | Correct | Ambiguous | **Correct** |
| `/pa` mounted beside `/pa-b` | Not tested | Not tested | **Correct** |
| Mount placed over `/` of a running process | Wrong | Wrong | Selects the covering mount; **the kernel check detects the mismatch**, giving UNKNOWN |

In the moved-mount case, the largest mount ID was also wrong.

**What these results do not prove**

- They verify the design rules, not OpsLab. No OpsLab code exists, so none of its unit or acceptance tests have been run.
- The checks were run before the final model for per-mount metadata and the handling of unconfirmed aliases were defined, so they do not cover either.
- Not tested: AlmaLinux, Btrfs, LVM, a real ext4 error, or ext4 fixtures at set usage levels. AT-15, AT-16 and AT-18 cover all of these except a real ext4 error.

### Comparison notes

- For AT-2, compare against `100 − idle − iowait` from `mpstat`, and start both samples together under steady load.
- The CPU tolerance of 5 percentage points (AT-2) and the RAM tolerance of 2% of total RAM (AT-4) are **provisional targets**, to be reviewed using the recorded evidence.
- `df` rounds percentages up, which explains the 1-point tolerance.
- `df` without a path applies its own duplicate filtering. AT-5 and AT-6 therefore always pass the primary mount explicitly, and AT-15 and AT-16 test selection separately.
- OpsLab and native tools often read the same kernel data. These tests prove correct collection, units and calculation, not the kernel's own accuracy.

**Evidence:** record the OS version, kernel, Python version, commit, raw values and pass/fail result for each platform. A failed test blocks release. Tolerances may change only through a documented decision, not to make a failing test pass.

## 12. CI/CD and deployment

```mermaid
flowchart LR
    change["Pull request"] --> lint["Lint and type check"]
    change --> unit["Unit tests: Python 3.12 to 3.14"]
    change --> alma["Unit tests: AlmaLinux container"]
    change --> scan["Dependency and secret scan"]
    lint --> build["Build package"]
    unit --> build
    alma --> build
    scan --> build
    build --> review["Review and merge"]
    review --> accept["Manual VM acceptance"]
    accept --> passed{"All tests pass?"}
    passed -->|"No"| fix["Prepare a fix"]
    fix --> change
    passed -->|"Yes"| tag["Version tag"]
    tag --> release["GitHub Release"]
    release -.->|"v0.3"| image["Build, scan and publish image"]
    release -.->|"v0.5"| ansible["Ansible deployment"]
```

- **Pipeline security:** read-only token by default, actions pinned to commit hashes, protected `main` branch, no self-hosted runner on the public repository.
- **MVP deployment:** install the released package into a virtual environment for one user. Uninstalling means deleting that environment.
- **v0.2 deployment:** native installation under `/opt/opslab`, with documented backup and rollback.
- **Docker from v0.3:** used for the web demo and later the observability stack. Collection remains native. Images use a non-root user, pinned base images and vulnerability scanning.

This is continuous delivery: releases are automated, but installation on your machines stays under your control.

## 13. Resource requirements

Planning estimates, to be checked during use:

| Component | RAM | Disk |
|---|---|---|
| Windows 11 with editor and browser | 5–7 GB | Existing |
| WSL2, with an explicit 4 GB limit | 4 GB | 20–30 GB |
| Each VM, without a desktop | 1.5–2 GB | 20–25 GB |

For the MVP, run WSL2 for development and one VM at a time for acceptance. This should stay around 11–13 GB. Running both VMs is not needed until v0.5.

## 14. Implementation roadmap

### MVP phases (v0.1)

| Phase | Deliverable | Exit criterion |
|---|---|---|
| **0. Foundation** | Validated environments, repository, CI, initial decision records | Section 7 evidence recorded for every machine; CI rejects a deliberate fault |
| **1. Core logic** | Models, validator, evaluator | All related unit cases pass; 100% branch coverage |
| **2. Collectors** | System, CPU, RAM, disk, uptime | AT-1 to AT-7, AT-15 and AT-16 pass on both VMs using a development build |
| **3. CLI** | `status`, text and JSON output, exit codes | AT-9 to AT-12, AT-17 and AT-18 pass |
| **4. Release** | README, acceptance evidence, v0.1 package | AT-1 to AT-18 pass from the release build, on both VMs unless a test states otherwise |

Core logic comes before collectors so that invalid and unavailable data is handled by design.

### v0.2 increments

v0.2 is one release. Each increment must pass its own gate before the next begins.

| Order | Increment | Gate |
|---|---|---|
| 1 | Configuration and service checks | Subprocess, timeout and TLS controls tested |
| 2 | Storage benchmark | Schema and retention decision recorded |
| 3 | SQLite history and reports | Gaps, reboots, pruning and migration tested |
| 4 | Service account, timer and sandbox | Measurements remain correct inside the sandbox |
| 5 | Journald inspection | Sanitization and limited permissions tested |

### Later releases

| Release | Focus | Learning outcome |
|---|---|---|
| v0.3 | Dashboard, API, Docker | Web services and containers |
| v0.4 | Prometheus, Grafana, Alertmanager | Observability and alert design |
| v0.5 | Ansible, multiple hosts | Infrastructure automation |
| v0.6 | SBOM, signed releases, hardening | DevSecOps |
| v1.0 | Stable interfaces, upgrade testing, complete demo | Release engineering |

OpsLab remains an educational platform and is not claimed to be production-ready. Kubernetes is not on the roadmap.

### Required in every phase

1. Explanation of what is being built.
2. Reasons for the technology used.
3. Tests with expected and actual results.
4. Security review of the changes.
5. Documentation and changelog updates.

## 15. Risks and alternatives

| Risk | Impact | Response |
|---|---|---|
| v0.2 becomes too large | High | One release with five separately gated increments |
| Scope returns to the MVP | High | Changes to section 2 require a decision record |
| WSL2 differs from a real server | Medium | Only VM results decide acceptance |
| Python packages differ from the matrix | Medium | Mandatory validation in Phase 0; the machine's result wins |
| An unsupported filesystem outside `/` is not reported | Medium | Supported types are documented; additions require tests. An unsupported `/` gives UNKNOWN |
| Mount table parsing or grouping is wrong | High | Unit tests with recorded tables; AT-15 and AT-16 on real systems |
| Fixed thresholds do not suit every host | Low | Documented limitation; configurable in v0.2 |
| CPU comparison is unstable | Medium | Steady load, paired samples and medians |
| Sandboxing changes measurements | High | Repeat acceptance comparisons inside the sandbox |
| SQLite is larger than expected | Medium | Benchmark before finalizing the schema |

| Alternative | Why not selected |
|---|---|
| Prometheus and node_exporter only | Less Python and Linux programming practice; planned for comparison in v0.4 |
| Containerized collector | Needs host mounts and extra privileges for correct data |
| Central server with custom agents | Adds authentication, buffering and retries too early |
| Bash-only implementation | Harder to test for invalid and partial data |

## 16. Reviewer decisions

| Topic | Decision |
|---|---|
| Configurable thresholds | Remain in v0.2 |
| Status precedence | CRIT > UNKNOWN > WARN > OK is approved |
| CPU tolerance | 5 percentage points, provisional |
| RAM tolerance | 2% of total RAM, provisional |
| SQLite size | 250 MB, preliminary benchmark target |
| v0.2 structure | One release with separately gated increments |
| Read-only filesystems | UNKNOWN with `read_only_mount`, counted in the overall status (D17) |
| Mount discovery (D16) | `/proc/self/mountinfo` replaces `psutil.disk_partitions()` |
| Mount selection | Parent ID relationship |
| Filesystem grouping | `major:minor` |
| Disk space and inodes | `psutil.disk_usage()` and `os.statvfs()`, unchanged |
| Read-only check | Mount and superblock levels evaluated separately |
| Performance | 3 s is a target for normal conditions, not a hard limit |
| `psutil.disk_partitions(all=True)` | Informational comparison only |
| Kernel mount ID check | Applies to every reported mount point, including aliases |

No design decisions are waiting for the reviewer. The risks in section 17 remain open.

**Implementation gate:** Phase 0 begins only after this document is approved, the VM operating system versions are confirmed and a repository license is chosen.

## 17. Open risks

| ID | Risk | Effect | Current handling |
|---|---|---|---|
| R1 | **The MVP cannot reliably tell an intended read-only filesystem from one caused by a filesystem error** | Intended read-only filesystems, such as the WSL2 image, keep the overall status at UNKNOWN or CRIT. A real error gets the same reason and could be ignored out of habit | UNKNOWN is always counted and shown with its mount metadata; the administrator checks the cause, for example in the kernel log |
| R2 | Btrfs grouping is confirmed in source code but not on a real filesystem | Subvolumes could appear twice | AT-15; Btrfs is dropped from v0.1 if it fails |
| R3 | A filesystem completely hidden by another mount is not reported | It could be full without a warning | Documented limitation; such a filesystem cannot be measured by path |
| R4 | **A blocked kernel I/O call can stop `status` indefinitely**, for example on a failing local disk. This includes the path lookup used by the kernel check. Python cannot interrupt it | No result is printed, and the 3 s target does not apply | Accepted for the MVP: NFR-1 is a target, not a guarantee. From v0.2 systemd can report a timeout, but may be unable to end the process until the I/O call returns |
| R5 | **Race condition:** a mount can change between reading the table, the kernel check and the measurement | One reading could belong to a different filesystem | Reading the table again **does not fully remove the race**. It only makes an undetected change less likely. A mount that changes and returns to the same state between the reads can still be missed |
| R6 | Hosts with a ZFS root always report UNKNOWN or CRIT | OpsLab is of little use there | Documented limitation |
| R7 | The OS and Python version of both VMs are confirmed, but the D16 rules were tried only on WSL2 with kernel 6.18, using a temporary script. AT-15 and AT-16 have not been run on either VM | Mount selection or grouping could behave differently on the VM kernels, 7.0 and 6.12 | Open. AT-15 and AT-16 must pass on both VMs before Phase 2 ends |
| R8 | CPU, RAM and SQLite targets are provisional | Targets may change | Review with recorded evidence |
| R9 | **Some kernels do not show an ext4 error in the mount table.** `emergency_ro` is read from the superblock options where it exists. In Linux source code, 5.14 and 6.8 switch the filesystem to `ro`; 6.12 does not and shows no marker; 6.18 and 7.0 show `emergency_ro` | On a kernel like 6.12, a filesystem that has stopped accepting writes could still appear as OK | Not solved in the MVP. AlmaLinux 10 is based on 6.12, so its actual kernel must be checked in Phase 0 |
| R10 | In v0.2, `ProtectSystem=strict` makes mounts read-only for the sandboxed service | Expected to affect only mount options, so thresholds should still work. Not tested | Must be confirmed at the v0.2 increment 4 gate. The MVP runs without a sandbox |
| R11 | An alias in a directory the user cannot enter cannot be confirmed | The alias shown may not be the mount actually visible at that path | Shown as not confirmed, with the reason; the measured values come from the confirmed primary mount |

## 18. Sources

Checked on 2026-12-25 and 2026-12-26:

- [Ubuntu series status](https://api.launchpad.net/1.0/ubuntu/series) and `python3-defaults` publication records on Launchpad
- [AlmaLinux 9 AppStream packages](https://repo.almalinux.org/almalinux/9/AppStream/x86_64/os/Packages/) and [BaseOS packages](https://repo.almalinux.org/almalinux/9/BaseOS/x86_64/os/Packages/)
- [AlmaLinux 10 AppStream packages](https://repo.almalinux.org/almalinux/10/AppStream/x86_64/os/Packages/) and [BaseOS packages](https://repo.almalinux.org/almalinux/10/BaseOS/x86_64/os/Packages/)
- Linux manual page: [`/proc/pid/mountinfo`](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html)
- [psutil Linux mount discovery](https://github.com/giampaolo/psutil/blob/master/psutil/_pslinux.py) and [disk usage](https://github.com/giampaolo/psutil/blob/master/psutil/_psposix.py) source code
- Linux source code: [mount table and device number](https://github.com/torvalds/linux/blob/v6.8/fs/proc_namespace.c), [mount ID in `fdinfo`](https://github.com/torvalds/linux/blob/v6.8/fs/proc/fd.c), [mount listing order](https://github.com/torvalds/linux/blob/v6.8/fs/namespace.c) and [Btrfs mounting](https://github.com/torvalds/linux/blob/v7.0/fs/btrfs/super.c), [Btrfs `st_dev`](https://github.com/torvalds/linux/blob/v6.8/fs/btrfs/inode.c)
- Linux ext4 source code for read-only handling: [5.14](https://github.com/torvalds/linux/blob/v5.14/fs/ext4/super.c), [6.8](https://github.com/torvalds/linux/blob/v6.8/fs/ext4/super.c), [6.12](https://github.com/torvalds/linux/blob/v6.12/fs/ext4/super.c), [6.18](https://github.com/torvalds/linux/blob/v6.18/fs/ext4/super.c) and [7.0](https://github.com/torvalds/linux/blob/v7.0/fs/ext4/super.c)
- glibc source code: [`f_favail` handling](https://github.com/bminor/glibc/blob/master/sysdeps/unix/sysv/linux/internal_statvfs.c)
- Rule verification on WSL2, described in section 11

The Ubuntu 26.04 `venv` package was confirmed on WSL2. The Ubuntu 24.04 package name was not confirmed, so validation step 2 checks it.
