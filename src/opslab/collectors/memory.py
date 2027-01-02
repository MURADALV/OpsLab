"""Reads RAM and swap, in bytes."""

from dataclasses import dataclass

import psutil  # type: ignore[import-untyped]

from opslab.collectors.source import read_source
from opslab.models import Missing


@dataclass(frozen=True, slots=True)
class RawMemory:
    total: int | Missing
    available: int | Missing
    swap_total: int | Missing
    swap_used: int | Missing


def collect_memory() -> RawMemory:
    ram = read_source("RAM", psutil.virtual_memory)
    swap = read_source("swap", psutil.swap_memory)
    return RawMemory(
        total=ram if isinstance(ram, Missing) else ram.total,
        available=ram if isinstance(ram, Missing) else ram.available,
        swap_total=swap if isinstance(swap, Missing) else swap.total,
        swap_used=swap if isinstance(swap, Missing) else swap.used,
    )
