import sys

from bugginbaby.resources import ResourceSample, make_sampler


def test_sampler_reads_cpu_and_ram():
    s = make_sampler()()
    assert isinstance(s, ResourceSample)
    assert 0 <= s.cpu <= 100 and 0 < s.ram <= 100
    assert s.vram is None or 0 <= s.vram <= 100


def test_sampler_without_nvml(monkeypatch):
    """No NVIDIA driver / binding: VRAM is 'unavailable', and the sampler keeps working."""
    monkeypatch.setitem(sys.modules, "pynvml", None)  # makes `import pynvml` raise ImportError
    s = make_sampler()()
    assert s.vram is None and 0 < s.ram <= 100


def test_vram_read_failure_mid_run_degrades_to_none():
    def broken():
        raise RuntimeError("NVML_ERROR_GPU_IS_LOST")
    assert make_sampler(vram_reader=broken)().vram is None


def test_unreadable_cpu_or_ram_is_none_not_zero(monkeypatch):
    """A failed reading must never look like 'idle' (0%) — the controller would grow the pool."""
    import psutil

    def boom(*a, **k):
        raise OSError("counters unavailable")
    monkeypatch.setattr(psutil, "virtual_memory", boom)
    monkeypatch.setattr(psutil, "cpu_percent", boom)
    s = make_sampler(vram_reader=lambda: 50.0)()
    assert s.cpu is None and s.ram is None and s.vram == 50.0
