from __future__ import annotations

import ctypes
import os
import platform
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ResourceSnapshot:
    total_ram_gb: float
    available_ram_gb: float
    used_ram_gb: float
    ram_percent: float
    logical_cores: int
    onnx_providers: tuple[str, ...]
    directml_available: bool
    cuda_available: bool
    gpu_memory_gb: float | None
    gpu_memory_note: str

    def to_dict(self) -> dict:
        return asdict(self)


def _windows_memory() -> tuple[float, float]:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    gb = 1024 ** 3
    return status.ullTotalPhys / gb, status.ullAvailPhys / gb


def _memory() -> tuple[float, float]:
    if os.name == "nt":
        try:
            return _windows_memory()
        except Exception:
            pass
    try:
        import psutil  # optional; no hard dependency
        vm = psutil.virtual_memory()
        return vm.total / (1024 ** 3), vm.available / (1024 ** 3)
    except Exception:
        return 0.0, 0.0


def snapshot() -> ResourceSnapshot:
    total, available = _memory()
    used = max(0.0, total - available)
    percent = (used / total * 100.0) if total > 0 else 0.0
    try:
        import onnxruntime as ort
        providers = tuple(ort.get_available_providers())
    except Exception:
        providers = ()
    # DX12 integrated GPUs share system memory. ONNX Runtime/DirectML does not
    # expose a portable, reliable free-memory counter for that shared pool.
    gpu_memory = None
    gpu_note = (
        "Für DirectML/shared GPU memory ist kein zuverlässiger freier Wert verfügbar."
        if "DmlExecutionProvider" in providers
        else "Kein auslesbarer GPU-Speicherwert."
    )
    return ResourceSnapshot(
        total_ram_gb=round(total, 1),
        available_ram_gb=round(available, 1),
        used_ram_gb=round(used, 1),
        ram_percent=round(percent, 1),
        logical_cores=os.cpu_count() or 1,
        onnx_providers=providers,
        directml_available="DmlExecutionProvider" in providers,
        cuda_available="CUDAExecutionProvider" in providers,
        gpu_memory_gb=gpu_memory,
        gpu_memory_note=gpu_note,
    )


def has_safe_ram_headroom(*, reserve_gb: float = 4.0, required_gb: float = 2.0) -> bool:
    state = snapshot()
    if state.total_ram_gb <= 0:
        return True  # unknown is not treated as a hard failure
    return state.available_ram_gb >= reserve_gb + required_gb


# DirectML on integrated GPUs (such as Radeon 780M) shares system RAM. Windows
# does not expose a reliable cross-vendor free-VRAM counter through ONNX Runtime,
# so MusicRipper uses available physical RAM as a conservative preflight proxy.
_DEMUCS_DML_WORKING_SET_GB = {
    "htdemucs_ft": 5.0,
    "htdemucs_6s": 6.5,
    "htdemucs": 4.5,
}


def directml_demucs_preflight(
    model_name: str, *, reserve_gb: float = 6.0
) -> tuple[bool, str, ResourceSnapshot]:
    """Check shared-RAM headroom before allocating a Demucs DirectML session.

    This is intentionally conservative and never changes the selected model.
    If memory headroom is insufficient, callers should run the same model on CPU.
    """
    state = snapshot()
    estimate = _DEMUCS_DML_WORKING_SET_GB.get(model_name, 6.0)
    reserve = max(2.0, float(reserve_gb))
    required = reserve + estimate
    if state.total_ram_gb <= 0 or state.available_ram_gb <= 0:
        return True, (
            "Freier RAM konnte nicht zuverlässig ermittelt werden; DirectML wird "
            "mit aktivierter Fehlerüberwachung getestet."
        ), state
    if state.available_ram_gb < required:
        return False, (
            f"DirectML vorerst übersprungen: {state.available_ram_gb:.1f} GB RAM frei, "
            f"geschätzt werden {estimate:.1f} GB gemeinsamer GPU-/Systemspeicher plus "
            f"{reserve:.1f} GB Windows-Reserve benötigt. Dasselbe Modell läuft auf CPU."
        ), state
    return True, (
        f"DirectML-Speicherprüfung bestanden: {state.available_ram_gb:.1f} GB RAM frei; "
        f"Schätzung {estimate:.1f} GB plus {reserve:.1f} GB Reserve. "
        "GPU-Speicher der integrierten Radeon wird mit dem Systemspeicher geteilt."
    ), state
