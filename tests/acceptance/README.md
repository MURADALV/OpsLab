# Acceptance tests

These tests compare OpsLab with native tools on a real system. They cover AT-1 to AT-7, AT-15 and AT-16 from section 11 of the [architecture document](../../docs/architecture.md). CI does not run them: they must pass on both VMs.

| File | Covers | Runs as |
|---|---|---|
| `test_native_tools.py` | AT-1 to AT-7 | Normal user |
| `run_mount_tests.sh` | Prepares the fixtures for AT-15 and AT-16, then starts `test_mounts.py` | `sudo`; the tests themselves run as the normal user |

## Before you start

- Take a snapshot of the VM.
- Leave the VM idle: no updates, backups or other load.
- Install the tools. On Ubuntu:

  ```bash
  sudo apt install sysstat lvm2 squashfs-tools btrfs-progs
  ```

  On AlmaLinux:

  ```bash
  sudo dnf install sysstat lvm2 squashfs-tools
  ```

- Create the virtual environment in the repository. Use `python3.14` on Ubuntu 26.04 and `python3.12` on AlmaLinux 10:

  ```bash
  python3.14 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install --editable ".[dev]"
  ```

## Run

AT-1 to AT-7 take about 45 seconds:

```bash
.venv/bin/python -m pytest --no-header -rP tests/acceptance/test_native_tools.py
```

AT-15 and AT-16:

```bash
sudo bash tests/acceptance/run_mount_tests.sh
```

The script starts pytest twice. The second run checks a mount over `/`. The exit code is 0 only if both runs pass.

## What the script changes

- It uses about 1.3 GB of sparse image files in a new directory in `/var/tmp`. They occupy much less real space.
- It attaches loop devices and creates one LVM volume group on one of them. Your own disks and volume groups are not used.
- All mounts are in a private mount namespace. Other processes do not see them.
- It removes everything at the end, also after a failure. If it is killed with `SIGKILL`, restore the snapshot.

## Results

- A missing tool is a failure, not a skipped test.
- The Btrfs fixture is used only on Ubuntu, as defined in AT-15.
- Before sharing the output, check it for user names and host names.
