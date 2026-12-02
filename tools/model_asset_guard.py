"""Fail a MusicRipper source or frozen build if AI model assets are bundled.

This module deliberately uses only the Python standard library so it can run
before the application environment is installed and from a PyInstaller spec.
It is a packaging safety check, not a general-purpose malware scanner.
"""

from __future__ import annotations

import argparse
import os
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Iterable, Sequence

# File formats that represent model/checkpoint payloads in MusicRipper or in
# the model ecosystems it supports. These are never allowed in source control,
# PyInstaller's COLLECT directory, or the user-facing installer.
MODEL_WEIGHT_SUFFIXES = {
    ".safetensors",
    ".onnx",
    ".onnx_data",
    ".pt",
    ".pth",
    ".th",  # Demucs PyTorch checkpoint files
    ".ckpt",
    ".gguf",
    ".tflite",
    ".h5",
    ".pb",
    ".mlmodel",
    ".mlpackage",
    ".engine",
    ".plan",
    ".pt2",
}

# .bin is ambiguous (many packages ship harmless binary resources), so only
# reject it when its name or parent path indicates a model/checkpoint/cache.
MODEL_BIN_NAMES = {
    "model.bin",
    "pytorch_model.bin",
    "adapter_model.bin",
    "diffusion_pytorch_model.bin",
    "weights.bin",
    "checkpoint.bin",
}
MODEL_BIN_PREFIXES = (
    "pytorch_model-",
    "diffusion_pytorch_model-",
    "adapter_model-",
    "ggml-",
    "ggml_model",
    "whisper-",
    "model-",
)
MODEL_PATH_MARKERS = {
    "assets/models",
    "assets/model_cache",
    "assets/model-cache",
    "model_cache",
    "model-cache",
    "checkpoints",
    "weights",
}
IGNORED_SOURCE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "build",
    "dist",
    "installer_output",
}


def _normalise(value: str | os.PathLike[str]) -> str:
    return str(value).replace("\\", "/").casefold().strip("/")


def _path_has_model_marker(value: str | os.PathLike[str]) -> bool:
    normal = _normalise(value)
    parts = normal.split("/")
    joined = "/".join(parts)
    if any(part.startswith("models--") for part in parts):
        return True  # Hugging Face model cache layout
    if any(marker in joined for marker in MODEL_PATH_MARKERS):
        return True
    return any(part in {"models", "model_weights", "model-weights"} for part in parts)


def is_model_payload(path: str | os.PathLike[str]) -> bool:
    """Return True when a path looks like a model/checkpoint payload."""
    candidate = Path(path)
    normal = _normalise(path)
    name = candidate.name.casefold()
    suffix = candidate.suffix.casefold()

    if suffix in MODEL_WEIGHT_SUFFIXES:
        return True
    if name.endswith(".onnx_data"):
        return True
    if suffix == ".bin":
        return (
            name in MODEL_BIN_NAMES
            or name.startswith(MODEL_BIN_PREFIXES)
            or _path_has_model_marker(normal)
        )
    if suffix in {".pkl", ".pickle", ".joblib", ".npz", ".npy"}:
        return name in {"model.pkl", "model.pickle", "model.joblib", "weights.npz", "weights.npy"} or _path_has_model_marker(normal)
    if name.endswith(".index.json") and _path_has_model_marker(normal):
        return True
    return False


def _iter_files(root: Path, *, source_scan: bool) -> Iterable[Path]:
    if root.is_file():
        yield root
        return
    if not root.is_dir():
        return
    for current, dirs, files in os.walk(root, followlinks=False):
        if source_scan:
            dirs[:] = [name for name in dirs if name.casefold() not in IGNORED_SOURCE_DIRS]
        else:
            dirs[:] = [name for name in dirs if not Path(current, name).is_symlink()]
        base = Path(current)
        for name in files:
            path = base / name
            if path.is_file():
                yield path


def _archive_model_members(path: Path) -> list[str]:
    """Inspect archive directory entries without extracting archive contents.

    This catches a model payload hidden inside a ZIP/wheel or tar archive that
    might otherwise pass a source-tree or PyInstaller data-file scan.
    """
    matches: list[str] = []
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    if member.is_dir():
                        continue
                    if is_model_payload(member.filename):
                        matches.append(member.filename)
            return matches
        if tarfile.is_tarfile(path):
            with tarfile.open(path, mode="r:*") as archive:
                for member in archive.getmembers():
                    if member.isfile() and is_model_payload(member.name):
                        matches.append(member.name)
    except (OSError, EOFError, tarfile.TarError, zipfile.BadZipFile):
        # A corrupt/unreadable archive is reported by the normal build tooling;
        # this guard only reports model payloads it can identify.
        return matches
    return matches


def find_model_payloads(paths: Sequence[str | os.PathLike[str]], *, source_scan: bool = False) -> list[str]:
    """Collect forbidden model payloads below the supplied paths and archives."""
    found: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        root = Path(raw)
        for file_path in _iter_files(root, source_scan=source_scan):
            value = str(file_path)
            if is_model_payload(file_path) and value.casefold() not in seen:
                seen.add(value.casefold())
                found.append(value)
            for member in _archive_model_members(file_path):
                archive_value = f"{value}!/{member}"
                if archive_value.casefold() not in seen:
                    seen.add(archive_value.casefold())
                    found.append(archive_value)
    return sorted(found, key=str.casefold)


def inspect_pyinstaller_toc(entries: Sequence[tuple], *, section: str) -> list[str]:
    """Check both PyInstaller's packaged destination and source for each TOC item.

    PyInstaller TOC rows are normally (destination, source, typecode). Checking
    both sides prevents a renamed model payload from escaping the suffix check.
    """
    problems: list[str] = []
    for entry in entries:
        if not isinstance(entry, (tuple, list)) or len(entry) < 2:
            continue
        destination, source = str(entry[0]), str(entry[1])
        if is_model_payload(destination):
            problems.append(f"{section}: Zielpfad enthält Modelldaten: {destination}")
        source_path = Path(source)
        if is_model_payload(source_path):
            problems.append(f"{section}: Quelldatei enthält Modelldaten: {source}")
        elif source_path.is_dir():
            for path in find_model_payloads([source_path]):
                problems.append(f"{section}: Verzeichnis enthält Modelldaten: {path}")
    return problems


def print_report(problems: Sequence[str], *, checked_paths: Sequence[str]) -> int:
    if problems:
        print("FEHLER: MusicRipper darf keine KI-Modellgewichte mitliefern.", file=sys.stderr)
        for item in problems:
            print(f"  - {item}", file=sys.stderr)
        print("Entferne die Modelldatei aus dem Quell-/Build-Paket und lade sie nur über die Modellverwaltung.", file=sys.stderr)
        return 1
    print("Modellgewichte-Prüfung bestanden.")
    for path in checked_paths:
        print(f"  geprüft: {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="Source-Ordner, PyInstaller-dist-Ordner oder einzelne Dateien")
    parser.add_argument("--source", action="store_true", help="Ignoriere typische lokale Build-/Python-Ordner beim Quellcode-Scan")
    args = parser.parse_args(argv)
    problems = find_model_payloads(args.paths, source_scan=args.source)
    return print_report(problems, checked_paths=args.paths)


if __name__ == "__main__":
    raise SystemExit(main())
