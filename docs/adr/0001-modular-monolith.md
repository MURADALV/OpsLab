# ADR 0001: Modular monolith

| | Status |
|---|---|
| Decision | Exists in Architecture v1.2.1 (D1). |
| This ADR document | Pending independent review |

## Context

OpsLab is a learning project with one maintainer, and v0.1 monitors a single host. Collection, validation, evaluation and output need clear boundaries, so that each part can be tested separately.

## Decision

OpsLab is one Python package and one process, divided into modules with separate responsibilities. The modules are listed in [section 8 of the architecture](../architecture.md#8-technology-stack-and-repository-structure). They do not exist yet: Phase 0 contains only the package skeleton.

## Alternatives

| Alternative | Why not selected |
|---|---|
| Central server with custom agents | Adds authentication, buffering and retries too early |
| Containerized collector | Needs host mounts and extra privileges for correct data |
| Bash-only implementation | Harder to test for invalid and partial data |

## Consequences

- Simple to install, test and maintain.
- Less practice with distributed systems.
- The boundaries between modules depend on review and tests, because no network interface enforces them.
