# Phase 0 report: Foundation

Status: in progress.

| Part | Status |
|---|---|
| CI on GitHub | Passes, and rejects a deliberate lint error |
| Machine validation on both VMs | **PENDING** |

## Machine validation

Each machine must provide Python 3.12 or newer with a working `venv` and `pip`.

**Status: PENDING.** No command output from either VM has been provided yet, so nothing is confirmed here.

| Evidence | Ubuntu VM | AlmaLinux VM |
|---|---|---|
| OS version | PENDING | PENDING |
| Python executable path | PENDING | PENDING |
| Python version | PENDING | PENDING |
| `venv` creation | PENDING | PENDING |
| `pip` version | PENDING | PENDING |
| `pip check` result | PENDING | PENDING |

Only output from the VMs themselves belongs in this table. The local checks below ran in WSL2, and the GitHub jobs ran on GitHub's machines. Neither replaces the VM evidence.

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

## CI runs on GitHub

All runs took place on 2026-12-27 (UTC+4).

| Run | Commit | Purpose | Result |
|---|---|---|---|
| [52012495379](https://github.com/MURADALV/OpsLab/actions/runs/52012495379) | `0393cbd` | First run | **Failed**: dependency scan |
| [52084683388](https://github.com/MURADALV/OpsLab/actions/runs/52084683388) | `3a22bc4` | Run with the `pip` fix | Passed, all 7 jobs |
| [52085279994](https://github.com/MURADALV/OpsLab/actions/runs/52085279994) | `9f4a083` | Deliberate lint error | **Failed**, as intended |
| [52085388101](https://github.com/MURADALV/OpsLab/actions/runs/52085388101) | `5d3bb96` | Lint error reverted | Passed, all 7 jobs |

### First run: dependency scan failure

Results of run 52012495379:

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
- **GitHub confirmation:** all 7 jobs passed in run 52084683388, including the dependency scan and the package build.

### Control test: deliberate lint error

This test checks that the CI lint gate works: a lint error must block the pipeline, and removing the error must let it pass again.

An unused `import os` was added to `tests/unit/test_smoke.py` on the temporary branch `ci-failure-test`, and then removed with `git revert`. The branch was deleted after the test, so these two commits are not part of `phase-0-foundation`:

- `9f4a083`: `test: verify CI rejects lint errors`
- `5d3bb96`: `Revert "test: verify CI rejects lint errors"`

| Job | With the error: `9f4a083` | After the revert: `5d3bb96` |
|---|---|---|
| Python 3.12, 3.13, 3.14 | **Failed** at the `Ruff lint` step | Passed |
| AlmaLinux 10 unit tests | Passed | Passed |
| Dependency scan | Passed | Passed |
| Secret scan | Passed | Passed |
| Package build | Skipped, because it depends on the other jobs | Passed |

- **Conclusion:** CI blocked the deliberate lint error, and the whole pipeline passed after the revert. The lint gate works.
- **Evidence from GitHub:** the failed step, `Ruff lint`, and its exit code 1. The Ruff message itself could not be read from the GitHub logs.
- **Evidence from the local check:** before the push, Ruff reported `F401 os imported but unused` for the same file, and no other error.
- **Limit:** this test covers one lint error. It does not guarantee that CI finds every possible fault.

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

- Record the command output from the Ubuntu VM and the AlmaLinux VM in the machine validation table.
