"""AT-1 to AT-7: compare the collectors with the tools of a real host.

Run as a normal user on an otherwise idle machine. See README.md in this directory.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from statistics import median

import pytest

from opslab.collectors.cpu import collect_cpu
from opslab.collectors.disk import RawFilesystem, collect_filesystems
from opslab.collectors.memory import collect_memory
from opslab.collectors.system import collect_system
from opslab.collectors.uptime import collect_uptime
from opslab.models import Missing

PAIRS = 10

NATIVE_ENVIRONMENT = os.environ | {"LC_ALL": "C"}

# Keeps one CPU busy for the given share of every 50 ms.
WORKER = """
import sys, time
busy = float(sys.argv[1]) * 0.05
while True:
    start = time.perf_counter()
    while time.perf_counter() - start < busy:
        pass
    time.sleep(0.05 - busy)
"""


def require(tool: str) -> None:
    """Fail instead of skipping, so a missing tool cannot hide a missing comparison."""
    if shutil.which(tool) is None:
        pytest.fail(f"{tool} is not installed")


def run(*command: str) -> str:
    require(command[0])
    result = subprocess.run(command, capture_output=True, text=True, env=NATIVE_ENVIRONMENT)
    assert result.returncode == 0, f"{command}: {result.stderr}"
    return result.stdout.strip()


def present[T](value: T | Missing) -> T:
    assert not isinstance(value, Missing), value
    return value


def meminfo(name: str) -> int:
    match = re.search(rf"^{name}:\s+(\d+) kB$", Path("/proc/meminfo").read_text(), re.MULTILINE)
    assert match is not None
    return int(match[1]) * 1024


def os_release() -> dict[str, str]:
    lines = Path("/etc/os-release").read_text().splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line)
    return {key: value.strip("\"'") for key, value in pairs}


def test_environment() -> None:
    """Record the machine. OpsLab must not be tested as root."""
    print(f"{os_release()['PRETTY_NAME']}, kernel {os.uname().release}")
    print(f"Python {sys.version.split()[0]}, {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %z}")
    assert os.getuid() != 0


def test_at1_system_information() -> None:
    system = collect_system()

    same_hostname = system.hostname == run("hostname")
    assert same_hostname, "the host names differ"  # Not printed, because the output is shared.
    assert system.distribution == os_release()["PRETTY_NAME"]
    assert system.kernel == run("uname", "-r")
    assert system.architecture == run("uname", "-m")
    # ADR 0006 replaces the comparison with `nproc --all`, which is only recorded here.
    configured = run("nproc", "--all")
    print(f"{system.architecture}, {system.logical_cpus} CPUs online, {configured} configured")
    assert system.logical_cpus == int(run("getconf", "_NPROCESSORS_ONLN"))


@contextmanager
def cpu_load(share: float) -> Iterator[None]:
    """Use the given share of every CPU."""
    count = (os.cpu_count() or 1) if share else 0
    command = [sys.executable, "-c", WORKER, str(share)]
    workers = [subprocess.Popen(command) for _ in range(count)]
    try:
        time.sleep(2)  # Let the load become steady.
        yield
    finally:
        for worker in workers:
            worker.kill()
        for worker in workers:
            worker.wait()


def sample_with_mpstat() -> tuple[float, float]:
    """Measure the same second with OpsLab and with mpstat."""
    command = ["mpstat", "-o", "JSON", "1", "1"]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, text=True, env=NATIVE_ENVIRONMENT
    ) as process:
        percent = present(collect_cpu().percent)
        output, _ = process.communicate()
    assert process.returncode == 0
    statistics = json.loads(output)["sysstat"]["hosts"][0]["statistics"][0]
    (total,) = [row for row in statistics["cpu-load"] if row["cpu"] == "all"]
    return percent, 100 - total["idle"] - total["iowait"]


@pytest.mark.parametrize(
    ("share", "lowest", "highest"),
    [(0.0, 0, 25), (0.5, 30, 80), (1.0, 90, 100)],
    ids=["idle", "partial", "full"],
)
def test_at2_cpu(share: float, lowest: float, highest: float) -> None:
    require("mpstat")  # Package sysstat.
    with cpu_load(share):
        samples = [sample_with_mpstat() for _ in range(PAIRS)]

    difference = median(abs(ours - theirs) for ours, theirs in samples)
    level = median(theirs for _, theirs in samples)
    print(f"mpstat median {level:.1f}%, median difference {difference:.2f} points")
    assert lowest <= level <= highest, "the machine was not at the intended load"
    assert difference <= 5


def test_at3_total_ram() -> None:
    assert collect_memory().total == meminfo("MemTotal")


def test_at4_available_ram() -> None:
    differences = []
    for _ in range(PAIRS):
        differences.append(abs(present(collect_memory().available) - meminfo("MemAvailable")))
        time.sleep(0.2)

    percent = 100 * median(differences) / meminfo("MemTotal")
    print(f"median difference {percent:.3f}% of total RAM")
    assert percent <= 2


def measured_filesystems() -> list[tuple[str, RawFilesystem]]:
    """Return each measured filesystem with the path of its primary mount."""
    filesystems = [raw for raw in collect_filesystems() if raw.problem is None]
    assert filesystems
    return [(os.fsdecode(raw.filesystem.mounts[0].mount_point), raw) for raw in filesystems]


def df(path: str, *options: str) -> list[str]:
    return run("df", *options, path).splitlines()[1].split()


def test_at5_disk_space() -> None:
    for path, raw in measured_filesystems():
        size, used, percent = df(path, "-B1", "--output=size,used,pcent")
        our_used = present(raw.used_space)
        our_percent = 100 * our_used / (our_used + present(raw.available_space))
        print(f"{path}: {our_percent:.2f}%, df {percent}")
        assert raw.total_space == int(size), path
        assert abs(our_used - int(used)) <= int(size) / 100, path
        # df rounds up to a whole number.
        assert abs(our_percent - int(percent.rstrip("%"))) <= 1, path


def test_at6_inodes() -> None:
    for path, raw in measured_filesystems():
        (percent,) = df(path, "--output=ipcent")
        total = present(raw.total_inodes)
        if percent == "-":
            print(f"{path}: no inode data")
            assert total == 0, path
            continue
        our_percent = 100 * (total - present(raw.free_inodes)) / total
        print(f"{path}: {our_percent:.2f}%, df {percent}")
        assert abs(our_percent - int(percent.rstrip("%"))) <= 1, path


def test_at7_uptime() -> None:
    raw = collect_uptime()
    proc_uptime = float(Path("/proc/uptime").read_text().split()[0])
    booted = datetime.strptime(run("uptime", "-s"), "%Y-%m-%d %H:%M:%S").timestamp()

    uptime_difference = abs(present(raw.seconds) - proc_uptime)
    boot_difference = abs(present(raw.boot_timestamp) - booted)
    print(f"uptime difference {uptime_difference:.2f} s, boot time {boot_difference:.2f} s")
    assert uptime_difference <= 2
    assert boot_difference <= 2
