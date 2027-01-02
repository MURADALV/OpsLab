# ADR 0005: Hatchling and the src layout

| Part | Status |
|---|---|
| This ADR document | Pending independent review |
| `src/opslab/` layout | Accepted in Architecture v1.2.1 (section 8) |
| Hatchling as the build backend | **Proposed.** Chosen during Phase 0; not named in the architecture |

## Context

OpsLab must be installable with `pip`, and the tests should check the installed package. A build backend turns the source into a package and runs during every build, so it is part of the supply chain.

## Decision

- **Accepted:** the package code is in `src/opslab/`.
- **Proposed:** Hatchling builds the package, limited to `hatchling>=1.27,<2`. It reads the version from `src/opslab/__init__.py`, so the version is defined once.

## Alternatives

| Alternative | Why not selected |
|---|---|
| Package directory in the repository root | Python could import the source directory by accident instead of the installed package |
| setuptools | Mature and also suitable. Hatchling needs less configuration for this layout |

## Consequences

- An editable installation is needed before running the tests.
- Hatchling and its dependencies are scanned by `pip-audit` in their own environment.
- Changing the backend later would affect `pyproject.toml` and the package tests, but not the application code.
