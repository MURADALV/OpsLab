"""Check the files in dist/. Run `python -m build` first."""

import subprocess
import tarfile
import venv
from email.message import Message
from email.parser import Parser
from pathlib import Path
from zipfile import ZipFile

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import opslab

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = REPOSITORY_ROOT / "src"
DIST_INFO = f"opslab-{opslab.__version__}.dist-info"


def find_one(pattern: str) -> Path:
    """Return the only matching file, so an old build cannot be tested by mistake."""
    found = sorted((REPOSITORY_ROOT / "dist").glob(pattern))
    assert len(found) == 1, f"expected exactly one dist/{pattern}, found {found}"
    return found[0]


def runtime_dependencies(requirements: list[str]) -> list[str]:
    """Return the normalized names of all requirements that do not belong to an extra."""
    parsed = [Requirement(item) for item in requirements]
    return [canonicalize_name(item.name) for item in parsed if "extra ==" not in str(item.marker)]


@pytest.fixture
def wheel() -> Path:
    return find_one("*.whl")


@pytest.fixture
def metadata(wheel: Path) -> Message:
    with ZipFile(wheel) as archive:
        return Parser().parsestr(archive.read(f"{DIST_INFO}/METADATA").decode())


def test_wheel_contains_exactly_the_package_source(wheel: Path) -> None:
    expected = {
        path.relative_to(SOURCE_ROOT).as_posix(): path.read_bytes()
        for path in (SOURCE_ROOT / "opslab").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }

    with ZipFile(wheel) as archive:
        packaged = {
            name: archive.read(name)
            for name in archive.namelist()
            if not name.startswith(f"{DIST_INFO}/")
        }

    assert packaged == expected


def test_wheel_metadata(metadata: Message) -> None:
    assert metadata["Name"] == "opslab"
    assert metadata["Version"] == opslab.__version__
    assert metadata["Requires-Python"] == ">=3.12"
    assert metadata["License-Expression"] == "MIT"


def test_psutil_is_the_only_runtime_dependency(metadata: Message) -> None:
    assert runtime_dependencies(metadata.get_all("Requires-Dist", [])) == ["psutil"]


@pytest.mark.parametrize(
    "name", ["psutil-extra", "psutil_extra", "psutil.extra", "psutilextra", "types-psutil"]
)
def test_similar_names_are_not_accepted_as_psutil(name: str) -> None:
    assert runtime_dependencies([f"{name}>=7.2,<8"]) != ["psutil"]


def test_source_distribution_contains_required_files() -> None:
    root = f"opslab-{opslab.__version__}"

    with tarfile.open(find_one("*.tar.gz")) as archive:
        names = set(archive.getnames())

    required = ["LICENSE", "README.md", "pyproject.toml", "src/opslab/__init__.py"]
    assert {f"{root}/{name}" for name in required} <= names


def test_wheel_works_in_a_clean_environment(wheel: Path, tmp_path: Path) -> None:
    environment = tmp_path / "venv"
    venv.create(environment, with_pip=True)
    python = environment / "bin" / "python"
    subprocess.run([python, "-m", "pip", "install", "--quiet", wheel], check=True)

    # -I ignores the current directory and PYTHON* variables, so only the wheel can be imported.
    code = "import opslab, psutil; print(opslab.__version__); print(opslab.__file__)"
    result = subprocess.run(
        [python, "-I", "-c", code], check=True, capture_output=True, text=True, cwd=tmp_path
    )

    version, location = result.stdout.splitlines()
    assert version == opslab.__version__
    assert Path(location).is_relative_to(environment)
