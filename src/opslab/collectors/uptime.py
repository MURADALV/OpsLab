"""Reads the uptime and the boot time."""

import time
from dataclasses import dataclass

import psutil  # type: ignore[import-untyped]

from opslab.collectors.source import read_source
from opslab.models import Missing


@dataclass(frozen=True, slots=True)
class RawUptime:
    """Seconds since boot, and the boot time in seconds since 1970 (UTC)."""

    seconds: float | Missing
    boot_timestamp: float | Missing


def collect_uptime() -> RawUptime:
    return RawUptime(
        # This clock includes time in suspend, like /proc/uptime.
        seconds=read_source("uptime", lambda: time.clock_gettime(time.CLOCK_BOOTTIME)),
        boot_timestamp=read_source("boot time", psutil.boot_time),
    )
