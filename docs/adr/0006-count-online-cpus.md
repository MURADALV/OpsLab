# ADR 0006: Count only CPUs that are online

| | Status |
|---|---|
| Decision | Approved by the project owner on 2027-01-02. It changes the method of AT-1 in Architecture v1.2.1 |
| This ADR document | Pending independent review |

## Context

Architecture v1.2.1 compares the logical CPU count with `nproc --all`. That command counts all configured CPUs, including those that are not online.

In the acceptance run of 2027-01-02, both VMware virtual machines reported 128 logical CPUs, and AT-1 passed. The likely cause is that the hypervisor announces empty slots for CPUs that can be added later. The next acceptance run records both numbers and will show whether this is correct.

## Decision

OpsLab reports the CPUs that are online, from `sysconf(_SC_NPROCESSORS_ONLN)`. AT-1 compares the value with `getconf _NPROCESSORS_ONLN` instead of `nproc --all`. The pass criterion is still an exact match.

The text of Architecture v1.2.1 is not changed. This record takes precedence for this one comparison.

## Alternatives

| Alternative | Why not selected |
|---|---|
| Keep `nproc --all` | Can show many more CPUs than the system can use |
| `nproc` without options | Depends on the CPU affinity of the calling process, so it does not describe the host |

## Consequences

- The number matches the CPUs that the CPU utilization is measured on.
- A CPU that an administrator has taken offline is not counted.
- `getconf` uses the same system interface as OpsLab. The test shows that the value is passed on correctly, but it is not an independent source.
- AT-1 must be repeated on both VMs.
