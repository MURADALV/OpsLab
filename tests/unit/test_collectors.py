"""Check the system, CPU, memory and uptime collectors."""

import os
import platform
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import psutil  # type: ignore[import-untyped]
import pytest

from opslab import validator
from opslab.collectors import cpu, memory, system, uptime
from opslab.collectors.source import read_source
from opslab.models import LoadAverage, Missing, Reason, Uptime, Usage


def failing(error: Exception) -> Callable[..., Any]:
    def fail(*_args: object) -> None:
        raise error

    return fail


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            PermissionError(13, "Permission denied", "/x\x1b[31m"),
            Missing(Reason.PERMISSION_DENIED, "RAM: Permission denied"),
        ),
        (
            FileNotFoundError(2, "No such file or directory", "/x\x1b[31m"),
            Missing(Reason.UNAVAILABLE, "RAM: No such file or directory"),
        ),
        (OSError(), Missing(Reason.UNAVAILABLE, "RAM: OSError")),
        (ValueError("bad"), Missing(Reason.UNAVAILABLE, "RAM: ValueError")),
        (KeyError("MemTotal:"), Missing(Reason.UNAVAILABLE, "RAM: KeyError")),
        (NotImplementedError(), Missing(Reason.UNAVAILABLE, "RAM: NotImplementedError")),
    ],
)
def test_failed_read_keeps_its_reason(error: Exception, expected: Missing) -> None:
    assert read_source("RAM", failing(error)) == expected


def test_successful_read_returns_the_value() -> None:
    assert read_source("RAM", lambda: 7) == 7


# System


def test_system_values(monkeypatch: pytest.MonkeyPatch) -> None:
    uname = SimpleNamespace(nodename="host", release="6.18", machine="x86_64")
    sysconf = {"SC_NPROCESSORS_ONLN": 4, "SC_NPROCESSORS_CONF": 128}.__getitem__
    monkeypatch.setattr(system, "os", SimpleNamespace(uname=lambda: uname, sysconf=sysconf))
    monkeypatch.setattr(platform, "freedesktop_os_release", lambda: {"PRETTY_NAME": "Linux X"})

    assert system.collect_system() == system.RawSystem("host", "Linux X", "6.18", "x86_64", 4)


def test_system_sources_fail_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platform, "freedesktop_os_release", failing(FileNotFoundError(2, "gone")))

    raw = system.collect_system()

    assert raw.distribution == Missing(Reason.UNAVAILABLE, "os-release: gone")
    assert raw.hostname == os.uname().nodename
    assert raw.logical_cpus == os.sysconf("SC_NPROCESSORS_ONLN")


def test_failed_uname_gives_no_hostname_kernel_or_architecture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        system, "os", SimpleNamespace(uname=failing(OSError()), sysconf=lambda _name: 4)
    )

    raw = system.collect_system()

    missing = Missing(Reason.UNAVAILABLE, "uname: OSError")
    assert (raw.hostname, raw.kernel, raw.architecture) == (missing, missing, missing)
    assert raw.logical_cpus == 4


# CPU


def cpu_times(**changes: float) -> SimpleNamespace:
    names = "user nice system irq softirq steal idle iowait guest guest_nice".split()
    return SimpleNamespace(**(dict.fromkeys(names, 1000.0) | changes))


def sample(monkeypatch: pytest.MonkeyPatch, after: SimpleNamespace) -> float | Missing:
    """Collect once, with fake counters that only change during the sleep."""
    current = [cpu_times()]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        current[0] = after

    monkeypatch.setattr(cpu, "time", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(cpu, "psutil", SimpleNamespace(cpu_times=lambda: current[0]))
    percent = cpu.collect_cpu().percent
    assert slept == [1.0]
    return percent


@pytest.mark.parametrize("field", ["user", "nice", "system", "irq", "softirq", "steal"])
def test_every_busy_state_counts(monkeypatch: pytest.MonkeyPatch, field: str) -> None:
    assert sample(monkeypatch, cpu_times(**{field: 1001.0, "idle": 1003.0})) == 25.0


def test_idle_and_io_wait_are_not_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    assert sample(monkeypatch, cpu_times(user=1001.0, idle=1001.0, iowait=1002.0)) == 25.0
    assert sample(monkeypatch, cpu_times(idle=1001.0)) == 0.0


def test_guest_time_is_not_counted_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    after = cpu_times(user=1001.0, guest=1001.0, guest_nice=1001.0, idle=1001.0)
    assert sample(monkeypatch, after) == 50.0


def test_cpu_percentage_is_not_rounded(monkeypatch: pytest.MonkeyPatch) -> None:
    # Rounded to one decimal, 94.96% would reach the CRIT limit.
    percent = sample(monkeypatch, cpu_times(user=1094.96, idle=1005.04))
    assert percent == pytest.approx(94.96)
    assert isinstance(percent, float) and percent < 95


def test_decreasing_io_wait_does_not_exceed_100_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    assert sample(monkeypatch, cpu_times(user=1004.0, iowait=999.9)) == 100.0


def test_stopped_cpu_counters_are_not_reported_as_idle(monkeypatch: pytest.MonkeyPatch) -> None:
    assert sample(monkeypatch, cpu_times()) == Missing(Reason.UNAVAILABLE, "CPU times: ValueError")


def test_cpu_and_load_fail_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cpu, "SAMPLE_SECONDS", 0)
    monkeypatch.setattr(os, "getloadavg", lambda: (0.5, 1.5, 2.5))
    monkeypatch.setattr(psutil, "cpu_times", failing(PermissionError(13, "denied")))
    denied = Missing(Reason.PERMISSION_DENIED, "CPU times: denied")
    assert cpu.collect_cpu() == cpu.RawCpu(denied, 0.5, 1.5, 2.5)

    counters = iter([cpu_times(), cpu_times(user=1001.0)])
    monkeypatch.setattr(psutil, "cpu_times", lambda: next(counters))
    monkeypatch.setattr(os, "getloadavg", failing(OSError()))
    missing = Missing(Reason.UNAVAILABLE, "load average: OSError")
    assert cpu.collect_cpu() == cpu.RawCpu(100.0, missing, missing, missing)


# Memory


def test_memory_values(monkeypatch: pytest.MonkeyPatch) -> None:
    # `used` and `percent` of psutil follow another formula, so they must not be used.
    ram = SimpleNamespace(total=100, available=40, used=1, free=2, percent=3.0)
    swap = SimpleNamespace(total=50, used=10, free=40, percent=20.0)
    monkeypatch.setattr(psutil, "virtual_memory", lambda: ram)
    monkeypatch.setattr(psutil, "swap_memory", lambda: swap)

    assert memory.collect_memory() == memory.RawMemory(100, 40, 50, 10)


def test_ram_and_swap_fail_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    missing = Missing(Reason.UNAVAILABLE, "swap: gone")
    with monkeypatch.context() as patch:
        patch.setattr(psutil, "swap_memory", failing(FileNotFoundError(2, "gone")))
        raw = memory.collect_memory()
        assert (raw.swap_total, raw.swap_used) == (missing, missing)
        assert isinstance(raw.total, int) and isinstance(raw.available, int)

    missing = Missing(Reason.UNAVAILABLE, "RAM: KeyError")
    monkeypatch.setattr(psutil, "virtual_memory", failing(KeyError("MemTotal:")))
    monkeypatch.setattr(psutil, "swap_memory", lambda: SimpleNamespace(total=0, used=0))
    assert memory.collect_memory() == memory.RawMemory(missing, missing, 0, 0)


# Uptime


def test_uptime_sources_fail_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(psutil, "boot_time", failing(RuntimeError("no btime")))
    raw = uptime.collect_uptime()
    assert raw.boot_timestamp == Missing(Reason.UNAVAILABLE, "boot time: RuntimeError")
    assert isinstance(raw.seconds, float)

    monkeypatch.setattr(psutil, "boot_time", lambda: 1000.0)
    monkeypatch.setattr(time, "clock_gettime", failing(OSError(22, "Invalid argument")))
    missing = Missing(Reason.UNAVAILABLE, "uptime: Invalid argument")
    assert uptime.collect_uptime() == uptime.RawUptime(missing, 1000.0)


# The real host


def test_validator_accepts_the_values_of_this_host() -> None:
    raw_cpu = cpu.collect_cpu()
    raw_memory = memory.collect_memory()
    raw_uptime = uptime.collect_uptime()
    raw_system = system.collect_system()

    assert isinstance(validator.validate_cpu(raw_cpu.percent), float)
    load = validator.validate_load(raw_cpu.load_one, raw_cpu.load_five, raw_cpu.load_fifteen)
    assert isinstance(load, LoadAverage)
    ram = validator.validate_memory(raw_memory.total, raw_memory.available)
    assert isinstance(ram, Usage)
    boot = validator.validate_uptime(raw_uptime.seconds, raw_uptime.boot_timestamp)
    assert isinstance(boot, Uptime)
    for text in (raw_system.hostname, raw_system.kernel, raw_system.architecture):
        assert isinstance(validator.validate_text("system", text), str)
    assert isinstance(validator.validate_positive_count("CPUs", raw_system.logical_cpus), int)
