# Phase 0 report: Foundation

Status: in progress. The project owner's independent review of this report has not been completed.

| Part | Status |
|---|---|
| CI on GitHub | Passes, and rejects a deliberate lint error |
| Machine validation in WSL2 | 8/8 PASS |
| Machine validation, Ubuntu VM | 8/8 PASS |
| Machine validation, AlmaLinux VM | 8/8 PASS |
| Decision records and security review | Drafted, waiting for independent review |
| Remaining Phase 0 work | Open, see the end of this report |

## Machine validation

[Section 7 of the architecture](../architecture.md#mandatory-environment-validation) requires 8 steps on WSL2 and on each VM. Each machine must provide a Python version tested in CI (3.12, 3.13 or 3.14) with a working `venv` and `pip`. All dates in this report use UTC+4.

### WSL2: the 8 required steps

These steps ran on 2026-12-27 between 16:23:38 and 16:23:56, on kernel `6.18.58.1-microsoft-standard-WSL2`. A new clone of commit `9592343` was used, without `sudo`.

| Step | Result | Status |
|---|---|---|
| 1. Identify the OS | Ubuntu 26.04.1 LTS | PASS |
| 2. Query the repositories | `python3.14` and `python3.14-venv`: 3.14.4-1ubuntu0.2, installed and candidate | PASS |
| 3. Find the interpreter | `/usr/bin/python3.14` | PASS |
| 4. Check its version | 3.14.4 | PASS |
| 5. Create the environment | Exit code 0 | PASS |
| 6. Check the environment's version | 3.14.4 | PASS |
| 7. Check the `pip` path | `$HOME/opslab-wsl-check.1GGP0Q/OpsLab/.venv/lib/python3.14/site-packages/pip`, inside `.venv`. Same path before the upgrade (25.1.1) and after it (26.3.1) | PASS |
| 8. `pip check` after the installation | `No broken requirements found.` | PASS |

### VMs: source and status

**Status: Ubuntu VM 8/8 PASS, AlmaLinux VM 8/8 PASS.**

The project owner ran the checks on the VMs and provided the results on 2026-12-27. They are recorded here as provided. The raw terminal output is not stored in this repository.

For privacy, home directories are shortened to `$HOME`, so user names do not appear in the paths.

### VMs: environment

| Evidence | Ubuntu VM | AlmaLinux VM |
|---|---|---|
| OS version | Ubuntu 26.04.1 LTS | AlmaLinux 10.3 (Mauve Lion) |
| Virtualization | VMware | VMware |
| Kernel | `7.0.0-48-generic` | `6.12.0-264.29.1.el10_3.x86_64` |
| Python executable path | `/usr/bin/python3.14` | `/usr/bin/python3.12` |
| Python version | 3.14.4 | 3.12.16 |
| Python package | `python3.14` 3.14.4-1ubuntu0.2, installed and candidate | `python3.x86_64` 3.12.16-3.el10_3, installed |
| `venv` package | `python3.14-venv` 3.14.4-1ubuntu0.2, installed and candidate | No separate package recorded |
| Package source | APT: `resolute`, `resolute-updates` and `resolute-security` are listed | DNF: installed from `@baseos` |

### VMs: virtual environment and pip

| Evidence | Ubuntu VM | AlmaLinux VM |
|---|---|---|
| `venv` creation | Created | Created |
| `venv` path | `$HOME/opslab-check.mLNYR8` | `$HOME/opslab-check.Bfnpib` |
| Python path in the `venv` | `$HOME/opslab-check.mLNYR8/bin/python` | `$HOME/opslab-check.Bfnpib/bin/python` |
| Python version in the `venv` | 3.14.4 | 3.12.16 |
| `pip` version at first | 25.1.1 | 23.3.2 |
| `pip` version after the upgrade | 26.3.1 | 26.3.1 |
| Step 7 check time | `2026-12-27T16:24:56+04:00` | `2026-12-27T16:26:27+04:00` |
| `pip` path after the upgrade | `$HOME/opslab-check.mLNYR8/lib/python3.14/site-packages/pip` | `$HOME/opslab-check.Bfnpib/lib64/python3.12/site-packages/pip` |
| Step 7: `pip` path is inside the `venv` | PASS | PASS |

### VMs: OpsLab installation and unit tests

| Evidence | Ubuntu VM | AlmaLinux VM |
|---|---|---|
| Repository path | `$HOME/opslab-phase0-check` | `$HOME/opslab-phase0-check` |
| Branch and commit | `phase-0-foundation`, `9592343` | `phase-0-foundation`, `9592343` |
| `git status --short` | Empty, working tree clean | Empty, working tree clean |
| `pip install --editable ".[dev]"` | Passed | Passed |
| Installed OpsLab version | `0.1.0.dev0` | `0.1.0.dev0` |
| `pip check` after the installation | `No broken requirements found.` | `No broken requirements found.` |
| Pytest after the installation | **2 passed** in 0.03s | **2 passed** in 0.02s |

On the Ubuntu VM, `opslab` was imported from `src/opslab/__init__.py` inside the repository path above.

Note: the Ubuntu VM first had a clock synchronization problem. The project owner corrected the clock with `chronyc makestep`, and `apt update` then completed.

The VM tables contain only results from the VMs. The local CI checks below ran in WSL2, and the GitHub jobs ran on GitHub's machines.

### Open risk: mount rules not tested on the VMs (R7)

Risk R7 from the architecture document stays **open**. The OS and Python version of both VMs are confirmed, but the mount selection and grouping rules (D16) were tried only on WSL2, with a temporary script.

AT-15 (filesystem grouping) and AT-16 (mount visibility) have **not been run on either VM**. They need the disk collector, which does not exist yet. Both are exit criteria of Phase 2, not of Phase 0.

### Open risk: ext4 errors on AlmaLinux (R9)

Risk R9 from the architecture document stays **open**. According to the Linux 6.12 source code, that kernel does not show an ext4 error in the mount table, so a filesystem that no longer accepts writes could still look healthy. The AlmaLinux VM runs a 6.12-based kernel. Whether AlmaLinux changes this behavior is not known.

The checks above cover only Python, `pip`, the installation and the unit tests. They do not test or resolve R9.

## Local CI checks

The `run` commands from `ci.yml` were executed on 2026-12-27 in clean copies of the repository. The GitHub runner and the `checkout` and `setup-python` actions were not part of these checks. The three Python versions were installed separately for this purpose, so these results are not part of the WSL2 machine validation above.

| Job | Environment | Result |
|---|---|---|
| Python 3.12, 3.13, 3.14 | WSL2, Ubuntu 26.04.1 | Passed |
| AlmaLinux 10 unit tests | WSL2, files of the pinned AlmaLinux 10.3 image | Passed |
| Dependency scan, including the build backend | WSL2, Ubuntu 26.04.1 | No known vulnerabilities |
| Secret scan | WSL2, Ubuntu 26.04.1 | No leaks found |
| Package build | WSL2, Ubuntu 26.04.1 | Passed |

Deliberate faults were added to separate copies to confirm that each check fails when it should.

## CI runs on GitHub

All runs took place on 2026-12-27. Three of the five passed with all 7 jobs, one failed because of a real fault, and one failed on purpose. The documentation changes made after `9592343` have not run in CI yet.

These runs used GitHub's machines. They are not VM tests: the VM results are recorded separately under [Machine validation](#machine-validation).

| Run | Commit | Purpose | Result |
|---|---|---|---|
| [52012495379](https://github.com/MURADALV/OpsLab/actions/runs/52012495379) | `0393cbd` | First run | **Failed**: dependency scan |
| [52084683388](https://github.com/MURADALV/OpsLab/actions/runs/52084683388) | `3a22bc4` | Run with the `pip` fix | Passed, all 7 jobs |
| [52085279994](https://github.com/MURADALV/OpsLab/actions/runs/52085279994) | `9f4a083` | Deliberate lint error | **Failed**, as intended |
| [52085388101](https://github.com/MURADALV/OpsLab/actions/runs/52085388101) | `5d3bb96` | Lint error reverted | Passed, all 7 jobs |
| [52089141488](https://github.com/MURADALV/OpsLab/actions/runs/52089141488) | `9592343` | GitHub Actions CI for commit `9592343` | Passed, all 7 jobs |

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

## Technology choices

"Accepted" means that the choice is in Architecture v1.2.1. "Proposed" means that it was made during Phase 0 and is waiting for review.

| Tool | Reason | Alternative | Status | Record |
|---|---|---|---|---|
| Python 3.12 minimum; CI-tested versions are 3.12, 3.13 and 3.14. | Learning goal, strong testing tools | Go | Accepted | [ADR 0002](../adr/0002-python-versions.md) |
| psutil | Mature handling of Linux metrics | Reading `/proc` directly | Accepted | [ADR 0003](../adr/0003-psutil-only-runtime-dependency.md) |
| pytest, Ruff, mypy | Tests, style, type safety | None listed in the architecture | Accepted | Section 8 of the architecture |
| GitHub Actions | Integrated with the repository | GitLab CI | Accepted | [ADR 0004](../adr/0004-ci-and-security-from-phase-0.md) |
| `src` layout | Tests use the installed package | Package in the repository root | Accepted | [ADR 0005](../adr/0005-hatchling-and-src-layout.md) |
| Hatchling | Little configuration, one place for the version | setuptools | Proposed | [ADR 0005](../adr/0005-hatchling-and-src-layout.md) |
| `pip-audit` | Finds known vulnerabilities in installed Python packages | OSV-Scanner | Proposed | [ADR 0004](../adr/0004-ci-and-security-from-phase-0.md) |
| Gitleaks | Scans the whole Git history for secrets | TruffleHog | Proposed | [ADR 0004](../adr/0004-ci-and-security-from-phase-0.md) |

The package structure is described in [ADR 0001](../adr/0001-modular-monolith.md).

## Security review

**Status: prepared by the developer, not independently approved.** The project owner's review is still required.

Scope: the package skeleton, its dependencies and the CI workflow at commit `9592343`. There is no monitoring code to review yet.

| Control | Evidence | Remaining risk |
|---|---|---|
| Workflow token is read-only | `permissions: contents: read` in `ci.yml` | None known |
| Workflow uses no repository secrets and no self-hosted runner | No `secrets.` reference; every job uses `ubuntu-24.04` | None known |
| Checkout does not keep credentials | `persist-credentials: false` in all 5 checkouts | None known |
| Third-party actions and the container image are pinned | All 8 `uses:` lines have a commit hash; the AlmaLinux image has a digest | Updates are manual, so a fix can be missed |
| Gitleaks download is verified | SHA-256 check before extraction | The checksum comes from the same release and is not an independent signature |
| Dependencies are scanned | `pip-audit` found no known vulnerabilities in run 52089141488, including the build backend | Only known vulnerabilities, only on Python 3.12, and only when CI runs |
| Secrets are scanned | Gitleaks scans the full history; no leaks in run 52089141488 | Detection is based on patterns and can miss a secret |
| One runtime dependency | A package test accepts only `psutil` | Versions are ranges without hashes, because there is no lock file |
| No root needed for the project setup | WSL2 validation ran without `sudo` | Installing a missing OS package still needs root |

Open security items:

- `main` is not protected, so a change can be merged without passing CI.
- Private vulnerability reporting is off, although `SECURITY.md` tells people to use it.

## Phase 0 exit criteria

| Requirement in the architecture | Status |
|---|---|
| Repository and CI exist | Met |
| CI rejects a deliberate fault | Met: run 52085279994 |
| Section 7 evidence recorded for every machine | Met: 8/8 PASS in WSL2, on the Ubuntu VM and on the AlmaLinux VM |
| Initial decision records | **Not met:** 5 records drafted, not reviewed |
| Explanation and reasons for the technology | Drafted, not reviewed |
| Tests with expected and actual results | Recorded in this report |
| Security review of the changes | **Not met:** prepared, not independently reviewed |
| Documentation and changelog updates | Drafted, not reviewed |

**Phase 0 is not complete.**

## Remaining work

- Complete the independent review of this report, the security review and the decision records in `docs/adr/`.
- Decide on the proposed choices in ADR 0004 and ADR 0005.
- Decide on the [proposed architecture v1.2.2](../architecture-v1.2.2-proposed.md). Until then, [v1.2.1](../architecture.md) applies.
- Enable private vulnerability reporting on GitHub, because `SECURITY.md` refers to it. It was off when checked on 2026-12-27.
- Protect the `main` branch and require all 7 CI jobs. It was not protected when checked on 2026-12-27.
- Keep R7 open until AT-15 and AT-16 pass on both VMs in Phase 2.
- Keep R9 open and check it on the AlmaLinux VM before disk monitoring is accepted.
