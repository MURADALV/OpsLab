"""Check that the installed package can be imported and is the code in this repository."""

from importlib.metadata import version
from pathlib import Path

import opslab

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_import_uses_repository_source() -> None:
    expected = REPOSITORY_ROOT / "src" / "opslab" / "__init__.py"

    assert Path(opslab.__file__).resolve() == expected


def test_installed_metadata_matches_package_version() -> None:
    assert version("opslab") == opslab.__version__
