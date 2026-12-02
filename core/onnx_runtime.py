from __future__ import annotations

import importlib.metadata as metadata
import os
import sys
from types import ModuleType


_RUNTIME_DISTRIBUTIONS = {
    "onnxruntime",
    "onnxruntime-directml",
    "onnxruntime-gpu",
    "onnxruntime-training",
}


def installed_runtime_distributions() -> dict[str, str]:
    """Return installed ONNX Runtime distributions and versions."""
    found: dict[str, str] = {}
    try:
        distributions = metadata.distributions()
    except Exception:
        return found

    for dist in distributions:
        try:
            name = (dist.metadata.get("Name") or "").strip().lower().replace("_", "-")
            if name in _RUNTIME_DISTRIBUTIONS:
                found[name] = dist.version
        except Exception:
            continue
    return found


def _module_path(module: ModuleType | None) -> str:
    if module is None:
        return "nicht verfügbar"
    return str(getattr(module, "__file__", None) or "Modulpfad unbekannt")


def _add_frozen_onnx_dll_directories() -> None:
    """Register ONNX Runtime DLL folders before the native extension is imported."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return

    root = getattr(sys, "_MEIPASS", None)
    if not root:
        return

    from pathlib import Path

    bundle_root = Path(root)
    candidates = (
        bundle_root,
        bundle_root / "onnxruntime",
        bundle_root / "onnxruntime" / "capi",
    )
    handles = getattr(sys, "_musicripper_onnx_dll_handles", None)
    if handles is None:
        handles = []
        setattr(sys, "_musicripper_onnx_dll_handles", handles)

    for directory in candidates:
        if not directory.is_dir():
            continue
        try:
            handles.append(os.add_dll_directory(str(directory)))
        except (AttributeError, OSError):
            # The official ONNX Runtime loader also registers its package path.
            # Keep this best-effort; the later API check provides the real verdict.
            pass


def ensure_onnxruntime() -> ModuleType:
    """Load and validate ONNX Runtime before Demucs or Basic Pitch use it.

    On Windows, the DirectML distribution is the only supported package for
    this project. Installing the CPU and DirectML distributions together is
    rejected because both provide the same ``onnxruntime`` import package.
    """
    _add_frozen_onnx_dll_directories()

    try:
        import onnxruntime as ort
    except Exception as exc:
        distributions = installed_runtime_distributions()
        raise RuntimeError(
            "ONNX Runtime konnte nicht vollständig geladen werden.\n"
            f"Importfehler: {type(exc).__name__}: {exc}\n"
            f"Installierte Runtime-Pakete: {distributions or 'keine erkannt'}\n"
            "Bitte den MusicRipper-Windows-Build mit build_windows.bat neu erstellen."
        ) from exc

    required_api = ("SessionOptions", "InferenceSession", "get_available_providers")
    missing = [name for name in required_api if not hasattr(ort, name)]
    distributions = installed_runtime_distributions()
    module_path = _module_path(ort)

    if missing:
        raise RuntimeError(
            "ONNX Runtime ist unvollständig geladen; Demucs kann deshalb keine ONNX-Session erstellen.\n"
            f"Fehlende API: {', '.join(missing)}\n"
            f"Moduldatei: {module_path}\n"
            f"Runtime-Version: {getattr(ort, '__version__', 'unbekannt')}\n"
            f"Installierte Runtime-Pakete: {distributions or 'keine erkannt'}\n"
            "Ursache ist die Python-/EXE-Runtime, nicht die Audiodatei oder der Demucs-Modellcache. "
            "Runtime-Pakete bereinigen und die EXE neu bauen."
        )

    if os.name == "nt":
        if "onnxruntime-directml" not in distributions:
            raise RuntimeError(
                "Für den Windows-Build fehlt das Paket onnxruntime-directml.\n"
                f"Gefundene Runtime-Pakete: {distributions or 'keine erkannt'}\n"
                "Bitte build_windows.bat ausführen, damit die passende DirectML-Runtime sauber installiert wird."
            )
        conflicting = sorted(set(distributions) - {"onnxruntime-directml"})
        if conflicting:
            raise RuntimeError(
                "Mehrere ONNX-Runtime-Varianten sind gleichzeitig installiert. "
                "Sie stellen dieselbe Python-Modulstruktur bereit und können sich überschreiben.\n"
                f"Gefunden: {distributions}\n"
                "Bitte die Runtime-Pakete bereinigen und die EXE mit build_windows.bat neu bauen."
            )

    try:
        # Merely finding the attribute is insufficient if its native extension
        # did not initialize. Constructing the empty options object is a cheap test.
        ort.SessionOptions()
        providers = ort.get_available_providers()
        if not isinstance(providers, (list, tuple)):
            raise TypeError(f"Unerwartete Provider-Antwort: {type(providers).__name__}")
    except Exception as exc:
        raise RuntimeError(
            "ONNX Runtime wurde importiert, aber die native Session-API funktioniert nicht.\n"
            f"Ursache: {type(exc).__name__}: {exc}\n"
            f"Moduldatei: {module_path}\n"
            f"Runtime-Version: {getattr(ort, '__version__', 'unbekannt')}\n"
            f"Installierte Runtime-Pakete: {distributions or 'keine erkannt'}\n"
            "Bitte Runtime-Pakete bereinigen und die EXE neu bauen."
        ) from exc

    return ort


def main() -> int:
    try:
        ort = ensure_onnxruntime()
    except Exception as exc:
        print(f"ONNX-Runtime-Prüfung FEHLGESCHLAGEN:\n{exc}")
        return 1

    print("ONNX-Runtime-Prüfung erfolgreich")
    print(f"Version: {getattr(ort, '__version__', 'unbekannt')}")
    print(f"Modul: {_module_path(ort)}")
    print(f"Pakete: {installed_runtime_distributions()}")
    print(f"Provider: {ort.get_available_providers()}")
    print("SessionOptions: verfügbar")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
