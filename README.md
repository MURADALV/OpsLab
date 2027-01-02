# OpsLab

[![CI](https://github.com/MURADALV/OpsLab/actions/workflows/ci.yml/badge.svg)](https://github.com/MURADALV/OpsLab/actions/workflows/ci.yml)

OpsLab is an educational Linux server monitoring and DevOps project.

**Status: Phase 0, Foundation.** The repository contains the package skeleton, tests and CI. No monitoring features exist yet, and the project is not production-ready.

## Planned for v0.1

- System information and uptime
- CPU and RAM usage
- Disk space and inode usage
- An `opslab status` command with text and JSON output

## Development setup

You need Linux (or WSL2) and one of the Python versions tested in CI: **3.12, 3.13 or 3.14**.

Python 3.12 is the minimum, and `pip` refuses older versions. A version newer than 3.14 may install, but that does not mean it is supported: a new version is supported only after it is added to CI.

The `python3` command can be an older version, so choose the interpreter by its full name:

| System | `PYTHON` value | Extra package |
|---|---|---|
| Ubuntu 26.04 | `python3.14` | `python3.14-venv` |
| Ubuntu 24.04 | `python3.12` | `python3.12-venv` |
| AlmaLinux 10 | `python3.12` | None |

On Ubuntu, install the extra package first, for example with `sudo apt install python3.14-venv`. The other commands do not need root privileges.

Download the project:

```bash
git clone https://github.com/MURADALV/OpsLab.git
cd OpsLab
```

Choose the interpreter and check its version:

```bash
PYTHON=python3.14  # Change this to match your system.
"$PYTHON" --version
```

If the version is 3.12, 3.13 or 3.14, create the virtual environment, upgrade `pip` and install the project in the same terminal. A new environment can contain an old `pip` with known vulnerabilities.

```bash
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install --editable ".[dev]"
```

From here on, use `.venv/bin/python`, so that every command runs with the interpreter you chose.

## Checks

| Command | Checks |
|---|---|
| `.venv/bin/python -m ruff check .` | Common mistakes and import order |
| `.venv/bin/python -m ruff format --check .` | Formatting |
| `.venv/bin/python -m mypy` | Types |
| `.venv/bin/python -m pytest` | Unit tests |

To build the package and check the result:

```bash
rm -rf build dist
.venv/bin/python -m build
.venv/bin/python -m pytest tests/package
```

CI runs for every push and pull request:

| Job | Purpose |
|---|---|
| Python 3.12, 3.13, 3.14 | The four checks above, on each version |
| AlmaLinux 10 unit tests | Unit tests with the Python that AlmaLinux provides |
| Dependency scan | `pip-audit` looks for known vulnerabilities in the installed packages and the build backend |
| Secret scan | Gitleaks looks for passwords, keys and tokens in the Git history |
| Package build | Builds and checks the package, only after all other jobs pass |

If the version in `src/opslab/__init__.py` changes, run the install command again to update the installed metadata.

## More information

- [Architecture](docs/architecture.md)
- [Architecture decision records](docs/adr/)
- [Phase 0 report](docs/phases/phase-0.md)
- [Changelog](CHANGELOG.md)
- [Security policy](SECURITY.md)

## License

[MIT](LICENSE)
