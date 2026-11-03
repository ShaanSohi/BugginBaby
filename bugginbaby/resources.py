"""Resource readings for the adaptive pool (DESIGN §5): local metrics only, no network use.

CPU and RAM via psutil; VRAM via NVIDIA's NVML binding when it can load. VRAM is optional by
design: no GPU, no driver, or a GPU lost mid-run all degrade to vram=None, and the pool never
depends on it. A CPU/RAM reading that fails is None — never 0%, which would look like idle
capacity and make the controller grow the pool.
"""
from collections.abc import Callable
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class ResourceSample:
    cpu: float | None   # percent, averaged since the previous sample
    ram: float | None   # percent of physical memory in use
    vram: float | None  # percent of GPU 0 memory in use; None = unavailable (never blocks the pool)


def _nvml_reader() -> Callable[[], float] | None:
    try:
        import pynvml
        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
    except Exception:  # no binding, no driver, no GPU: VRAM simply isn't a signal here
        return None

    def read() -> float:
        mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
        return 100.0 * mem.used / mem.total
    return read


def _safe(read: Callable[[], float] | None) -> float | None:
    try:
        return None if read is None else float(read())
    except Exception:
        return None


def make_sampler(vram_reader: Callable[[], float] | None = ...) -> Callable[[], ResourceSample]:
    """Build a sampler. CPU % is measured between consecutive calls (primed here)."""
    reader = _nvml_reader() if vram_reader is ... else vram_reader
    _safe(lambda: psutil.cpu_percent(interval=None))  # prime: the first call always returns 0.0

    def sample() -> ResourceSample:
        return ResourceSample(cpu=_safe(lambda: psutil.cpu_percent(interval=None)),
                              ram=_safe(lambda: psutil.virtual_memory().percent),
                              vram=_safe(reader))
    return sample
