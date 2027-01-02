"""Reads CPU utilization and load averages."""

import os
import time
from dataclasses import dataclass
from typing import Any

import psutil  # type: ignore[import-untyped]

from opslab.collectors.source import read_source
from opslab.models import Missing

SAMPLE_SECONDS = 1.0

# `guest` and `guest_nice` are left out, because the kernel already counts them in
# `user` and `nice`.
BUSY_FIELDS = ("user", "nice", "system", "irq", "softirq", "steal")
IDLE_FIELDS = ("idle", "iowait")


@dataclass(frozen=True, slots=True)
class RawCpu:
    percent: float | Missing
    load_one: float | Missing
    load_five: float | Missing
    load_fifteen: float | Missing


def collect_cpu() -> RawCpu:
    percent = read_source("CPU times", _sample_percent)
    load = read_source("load average", os.getloadavg)
    if isinstance(load, Missing):
        return RawCpu(percent, load, load, load)
    return RawCpu(percent, *load)


def _sample_percent() -> float:
    """Measure the share of time not spent in idle or I/O wait.

    `psutil.cpu_percent()` is not used: it rounds the value, which could reach a limit
    too early, and it returns 0.0 if the counters did not advance.
    """
    before = psutil.cpu_times()
    time.sleep(SAMPLE_SECONDS)
    after = psutil.cpu_times()

    busy = sum(_elapsed(before, after, field) for field in BUSY_FIELDS)
    idle = sum(_elapsed(before, after, field) for field in IDLE_FIELDS)
    if busy + idle == 0:
        raise ValueError("the CPU counters did not advance")
    return 100 * (busy / (busy + idle))


def _elapsed(before: Any, after: Any, field: str) -> float:
    # proc(5): the iowait counter can decrease. No time passed in that state then.
    return max(0.0, float(getattr(after, field) - getattr(before, field)))
