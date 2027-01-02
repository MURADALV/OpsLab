# ADR 0002: Python minimum version and CI matrix

| | Status |
|---|---|
| Decision | Exists in Architecture v1.2.1 (D8 and section 7). |
| This ADR document | Pending independent review |

## Context

Supported Linux distributions ship different Python versions. Among the validated machines, AlmaLinux 10.3 has 3.12 and Ubuntu 26.04.1 has 3.14. The `python3` command can also point to a version that is too old.

## Decision

- Python 3.12 is the minimum: `requires-python = ">=3.12"`.
- CI defines the tested versions: 3.12, 3.13 and 3.14.
- A newer version is unsupported until it is added to CI, even if it can be installed.
- OpsLab runs from a virtual environment and never installs into the system Python.

## Alternatives

| Alternative | Why not selected |
|---|---|
| Support only 3.12 | Would not work with the Python that Ubuntu 26.04 provides |
| Add an upper limit, `>=3.12,<3.15` | Would block untested versions, but each new Python version would then need a metadata change. The architecture sets only a minimum, and the project owner chose to keep it that way |

## Consequences

- Works with the Python provided by both VM distributions.
- Three versions must be tested for every change.
- `pip` does not stop an installation on an untested newer version, so the README must state which versions are supported.
