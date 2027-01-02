# ADR 0003: psutil as the only runtime dependency

| | Status |
|---|---|
| Decision | Exists in Architecture v1.2.1 (D7). It applies to v0.1. |
| This ADR document | Pending independent review |

## Context

OpsLab needs CPU, memory, disk and uptime data. Every runtime dependency adds code that must be trusted, updated and scanned.

## Decision

psutil is the only runtime dependency of v0.1. Everything else uses the Python standard library, including `argparse` for the command line. Development tools are optional dependencies and are not installed with the package.

## Alternatives

| Alternative | Why not selected |
|---|---|
| Read `/proc` directly for everything | psutil already handles Linux metrics maturely. Direct reading remains useful as a cross-check in tests |
| Typer for the command line | An extra dependency; reconsidered when the number of commands grows |

## Consequences

- Small attack surface and simple installation.
- Some command-line code and the mount table reader must be written by hand.
- A package test fails if the built package declares any other runtime dependency.
- v0.2 plans more dependencies. They need their own decision when that work begins.
