# Phase 0 report: Foundation

Status: in progress. The first CI run on GitHub failed, and its fix has not run there yet.

## Machine validation

Each machine must provide Python 3.12 or newer with a working `venv` and `pip`.

| Machine | OS | Python | `venv` | `pip` | `pip check` |
|---|---|---|---|---|---|
| Ubuntu VM | Ubuntu 26.04.1 | 3.14.4 | Passed | Passed | Passed |
| AlmaLinux VM | AlmaLinux 10.3 | 3.12.16 | Passed | Passed | Passed |

Source: results reported by the project owner on 2026-12-27. The command output is not recorded here yet.

## Local CI checks

The `run` commands from `ci.yml` were executed on 2026-12-27 in clean copies of the repository. The GitHub runner and the `checkout` and `setup-python` actions were not part of these checks.

| Job | Environment | Result |
|---|---|---|
| Python 3.12, 3.13, 3.14 | WSL2, Ubuntu 26.04.1 | Passed |
| AlmaLinux 10 unit tests | WSL2, files of the pinned AlmaLinux 10.3 image | Passed |
| Dependency scan, including the build backend | WSL2, Ubuntu 26.04.1 | No known vulnerabilities |
| Secret scan | WSL2, Ubuntu 26.04.1 | No leaks found |
| Package build | WSL2, Ubuntu 26.04.1 | Passed |

Deliberate faults were added to separate copies to confirm that each check fails when it should.

## First CI run on GitHub

[Run 52012495379](https://github.com/MURADALV/OpsLab/actions/runs/52012495379) of commit `0393cbd` failed on 2026-12-27:

| Job | Result |
|---|---|
| Python 3.12, 3.13, 3.14 | Passed |
| AlmaLinux 10 unit tests | Passed |
| Secret scan | Passed |
| Dependency scan | **Failed**: 12 known vulnerabilities reported for `pip` 25.0.1 in each scanned environment |
| Package build | Skipped, because the dependency scan failed |

- **Cause:** Python 3.12.16 puts `pip` 25.0.1 into every new virtual environment.
- **Why local checks missed it:** the Python 3.12 used locally came with a newer `pip`.
- **Fix:** CI and the README now upgrade `pip` before installing anything else. No vulnerability is ignored.
- **Local confirmation:** with `pip` 25.0.1 as the starting version, the old workflow fails in the same way and the corrected one passes.

## Gitleaks checksum

CI downloads Gitleaks 8.30.1 and stops if the file does not match this SHA-256 value:

```text
551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb  gitleaks_8.30.1_linux_x64.tar.gz
```

The same value was found in three places on 2026-12-27:

| Source | How to repeat the check |
|---|---|
| Checksum file of the [official release](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1) | Open `gitleaks_8.30.1_checksums.txt` |
| GitHub API | Read the `digest` field of the release file |
| Downloaded file | Run `sha256sum gitleaks_8.30.1_linux_x64.tar.gz` |

All three come from the same GitHub release. They show that the file is the published one and has not changed since, but they are not an independent signature.

## Remaining work

- Confirm on GitHub that the corrected CI passes, rejects a deliberate fault, and passes again after the fault is removed.
- Record the command output from both VMs, including the interpreter path.
