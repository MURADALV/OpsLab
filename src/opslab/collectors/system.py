"""Reads facts about the host. The total RAM comes from the memory collector."""

import os
import platform
from dataclasses import dataclass

from opslab.collectors.source import read_source
from opslab.models import Missing


@dataclass(frozen=True, slots=True)
class RawSystem:
    hostname: str | Missing
    distribution: str | Missing
    kernel: str | Missing
    architecture: str | Missing
    logical_cpus: int | Missing


def collect_system() -> RawSystem:
    uname = read_source("uname", os.uname)
    return RawSystem(
        hostname=uname if isinstance(uname, Missing) else uname.nodename,
        distribution=read_source("os-release", _distribution),
        kernel=uname if isinstance(uname, Missing) else uname.release,
        architecture=uname if isinstance(uname, Missing) else uname.machine,
        logical_cpus=read_source("logical CPUs", _logical_cpus),
    )


def _distribution() -> str:
    # If the file has no PRETTY_NAME, Python returns "Linux", the default in os-release(5).
    return platform.freedesktop_os_release()["PRETTY_NAME"]


def _logical_cpus() -> int:
    # Only CPUs that are online. `nproc --all` also counts the empty slots of a virtual
    # machine (ADR 0006).
    return os.sysconf("SC_NPROCESSORS_ONLN")
