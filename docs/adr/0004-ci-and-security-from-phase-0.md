# ADR 0004: CI and security checks from Phase 0

| Part | Status |
|---|---|
| This ADR document | Pending independent review |
| CI from Phase 0, using GitHub Actions | Accepted in Architecture v1.2.1 (D6 and section 8) |
| Job structure, read-only token, actions pinned to commit hashes, protected `main`, no self-hosted runner | Accepted in Architecture v1.2.1 (section 12) |
| The specific tools and settings under "Proposed" below | **Proposed.** Chosen during Phase 0; not named in the architecture |

## Context

Checks are cheap to add to an empty project and costly to add later. The repository is public, so its workflow must not expose credentials or trust unverified code.

## Decision

**Accepted:** every pull request runs linting and type checks, unit tests on Python 3.12 to 3.14, unit tests on AlmaLinux, and dependency and secret scans. The package is built only after all of these pass.

**Proposed:**

- The checks also run on every push, and linting and type checks run on each Python version.
- `pip-audit` scans the project environment and a separate environment with the build backend.
- Gitleaks scans the whole Git history. Its download is checked against a fixed SHA-256 value.
- The AlmaLinux container image is pinned by digest.
- `pip` is upgraded in every new environment before anything else is installed.
- Checkout does not keep Git credentials (`persist-credentials: false`).

## Alternatives

| Alternative | Why not selected |
|---|---|
| Add CI after the first features | Faults would be found later, and existing code would need corrections |
| GitLab CI | GitHub Actions is integrated with the repository |
| Ignore the vulnerabilities reported in the bundled `pip` | Would hide a real finding; upgrading `pip` removes it |

## Consequences

- A fault in any check blocks the package build.
- Pinned actions, the image and Gitleaks must be updated by hand.
- A newly published vulnerability can make CI fail without a code change.
- **Not in place yet:** `main` is not protected, so GitHub does not require these checks before a merge.
