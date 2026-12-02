
from __future__ import annotations

import ctypes
import json
import os
import platform
import subprocess
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class HardwareProfile:
    os_name: str
    os_version: str
    architecture: str
    cpu_name: str
    logical_cores: int
    ram_gb: float
    gpu_names: tuple[str, ...]
    onnxruntime_version: str
    onnx_providers: tuple[str, ...]
    preferred_provider: str
    recommended_demucs_provider: str
    gpu_acceleration: bool
    performance_tier: str
    recommended_demucs_model: str
    recommended_whisper_model: str
    warnings: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def _get_memory_gb() -> float:
    if os.name != "nt":
        return 0.0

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

    try:
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(status)

        if ctypes.windll.kernel32.GlobalMemoryStatusEx(
            ctypes.byref(status)
        ):
            return round(status.ullTotalPhys / (1024 ** 3), 1)
    except (AttributeError, OSError):
        pass

    return 0.0


def _get_windows_inventory() -> dict:
    if os.name != "nt":
        return {}

    script = """
    $ErrorActionPreference = 'Stop'
    $cpu = (Get-CimInstance Win32_Processor |
        Select-Object -First 1 -ExpandProperty Name)
    $gpus = @(Get-CimInstance Win32_VideoController |
        ForEach-Object { $_.Name })
    $os = Get-CimInstance Win32_OperatingSystem
    [pscustomobject]@{
        cpu = $cpu
        gpus = $gpus
        caption = $os.Caption
        version = $os.Version
        architecture = $os.OSArchitecture
    } | ConvertTo-Json -Compress
    """

    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile",
             "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = json.loads(result.stdout.strip())

        if isinstance(data.get("gpus"), str):
            data["gpus"] = [data["gpus"]]

        return data

    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def _get_onnx_info() -> tuple[str, list[str]]:
    try:
        from core.onnx_runtime import ensure_onnxruntime
        ort = ensure_onnxruntime()
        return ort.__version__, ort.get_available_providers()
    except Exception:
        return "nicht verfügbar", []


def recommended_demucs_provider(gpu_names, onnx_providers) -> str:
    """Choose a stable provider for Demucs without changing model quality.

    The Auto policy tests an installed accelerator first. Demucs catches
    supported DirectML/CUDA memory failures and retries the same model on CPU.
    """
    providers = set(onnx_providers or ())
    names = [str(name).lower() for name in (gpu_names or ())]
    # Auto policy: test an available accelerator first. The stem runtime
    # catches DirectML OOM/unsupported-operator errors and retries the exact
    # same model on CPU; it also keeps CPU sticky for the remaining phase.
    if "DmlExecutionProvider" in providers:
        return "dml"
    if "CUDAExecutionProvider" in providers:
        return "cuda"
    return "cpu"


def detect_hardware() -> HardwareProfile:
    """Detect local Windows hardware without network access."""

    inventory = _get_windows_inventory()
    ram = _get_memory_gb()
    cores = os.cpu_count() or 1

    cpu = inventory.get("cpu") or platform.processor() or "Unbekannt"
    gpus = tuple(inventory.get("gpus") or [])

    providers_version, providers = _get_onnx_info()

    # Prefer supported hardware acceleration, otherwise CPU.
    preferred = next(
        (
            name for name in (
                "DmlExecutionProvider",
                "CUDAExecutionProvider",
                "CPUExecutionProvider",
            )
            if name in providers
        ),
        "CPUExecutionProvider",
    )

    accelerated = preferred != "CPUExecutionProvider"
    warnings = []

    if gpus and not accelerated:
        warnings.append(
            "Grafikkarte erkannt, aber kein geeigneter "
            "ONNX-GPU-Provider verfügbar. CPU wird verwendet."
        )
    if accelerated and any("780m" in name.lower() for name in gpus):
        warnings.append(
            "Radeon 780M erkannt: Auto testet DirectML. Bei gemeinsam genutztem "
            "GPU-Speichermangel wird dasselbe Qualitätsmodell für die restliche "
            "Verarbeitungsphase auf CPU ausgeführt."
        )
    elif accelerated and any("integrated" in name.lower() for name in gpus):
        warnings.append(
            "Integrierte GPU erkannt: Bei DirectML-Speicherproblemen wird "
            "dasselbe Demucs-Modell automatisch auf CPU wiederholt."
        )

    if ram < 8:
        warnings.append(
            "Wenig Arbeitsspeicher: kleine Modelle bevorzugen."
        )

    # Conservative recommendations; user can override them.
    # Quality-first default. htdemucs_ft is the fine-tuned four-specialist
    # ensemble; htdemucs_6s is available when dedicated guitar/piano stems
    # matter more than maximum four-stem SDR.
    demucs = "htdemucs_ft" if ram >= 16 else "htdemucs"

    whisper = (
        "large-v3-turbo"
        if ram >= 24 and cores >= 12
        else "medium"
    )

    if ram >= 24 and cores >= 12:
        tier = "high"
    elif ram >= 16 and cores >= 8:
        tier = "balanced"
    else:
        tier = "economical"

    return HardwareProfile(
        os_name=inventory.get("caption") or platform.system(),
        os_version=inventory.get("version") or platform.version(),
        architecture=inventory.get("architecture") or platform.machine(),
        cpu_name=cpu,
        logical_cores=cores,
        ram_gb=ram,
        gpu_names=gpus,
        onnxruntime_version=providers_version,
        onnx_providers=tuple(providers),
        preferred_provider=preferred,
        recommended_demucs_provider=recommended_demucs_provider(gpus, providers),
        gpu_acceleration=accelerated,
        performance_tier=tier,
        recommended_demucs_model=demucs,
        recommended_whisper_model=whisper,
        warnings=tuple(warnings),
    )


if __name__ == "__main__":
    profile = detect_hardware()
    print(json.dumps(profile.to_dict(), indent=2, ensure_ascii=False))
