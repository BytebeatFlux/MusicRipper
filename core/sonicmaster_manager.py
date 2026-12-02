from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from core.model_manager import user_model_root
from core.model_paths import get_registered_model_path


SONICMASTER_REPO = "AMAAI-Lab/SonicMaster"
T5_REPO = "google/flan-t5-large"
VAE_REPO = "stabilityai/stable-audio-open-1.0"
SONICMASTER_WEIGHT_SHA256 = "d6af20753f79824321b62a797780ff04ff277590804793f56bd83a2f3b7a5ed4"
SONICMASTER_WEIGHT_BYTES = 3_450_000_000  # official Hugging Face file size
T5_WEIGHT_BYTES = 3_130_000_000
VAE_WEIGHT_BYTES = 624_000_000
MODEL_ASSETS_BYTES = SONICMASTER_WEIGHT_BYTES + T5_WEIGHT_BYTES + VAE_WEIGHT_BYTES
RECOMMENDED_FREE_DISK_GB = 14.0


@dataclass(frozen=True)
class SonicMasterPaths:
    root: Path
    runtime_dir: Path
    runtime_python: Path
    source_dir: Path
    config_path: Path
    checkpoint_path: Path
    hf_home: Path
    hf_cache: Path
    install_log: Path
    runtime_version_file: Path


def get_sonicmaster_paths() -> SonicMasterPaths:
    # Dedicated folders inside the user's central Musik model library.
    root = user_model_root() / "SonicMaster"
    runtime_dir = root / "Runtime"
    scripts = runtime_dir / ("Scripts" if os.name == "nt" else "bin")
    python_name = "python.exe" if os.name == "nt" else "python"
    registered_checkpoint = get_registered_model_path("sonicmaster_checkpoint", user_model_root())
    hf_home = root / "HuggingFace"
    return SonicMasterPaths(
        root=root,
        runtime_dir=runtime_dir,
        runtime_python=scripts / python_name,
        source_dir=root / "Source",
        config_path=root / "Source" / "configs" / "tangoflux_config.yaml",
        checkpoint_path=registered_checkpoint or (root / "Hauptmodell" / "model.safetensors"),
        hf_home=hf_home,
        hf_cache=hf_home / "hub",
        install_log=runtime_dir / "sonicmaster_install.log",
        runtime_version_file=runtime_dir / "runtime.version",
    )


def _find_cached_snapshot(cache_root: Path, repo_id: str, required: tuple[str, ...]) -> Path | None:
    repo_dir = cache_root / ("models--" + repo_id.replace("/", "--"))
    snapshots = repo_dir / "snapshots"
    try:
        candidates = sorted((p for p in snapshots.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for candidate in candidates:
        if all((candidate / item).is_file() for item in required):
            return candidate
    return None


def _valid_t5_folder(folder: Path | None) -> bool:
    if folder is None or not folder.is_dir():
        return False
    required = ("config.json", "tokenizer.json", "spiece.model")
    if not all((folder / item).is_file() for item in required):
        return False
    return any((folder / name).is_file() for name in (
        "model.safetensors", "pytorch_model.bin",
        "model.safetensors.index.json", "pytorch_model.bin.index.json",
    ))


def find_t5_snapshot(paths: SonicMasterPaths | None = None) -> Path | None:
    paths = paths or get_sonicmaster_paths()
    registered = get_registered_model_path("sonicmaster_t5_dir", paths.root.parent)
    direct = registered or (paths.root / "FLAN-T5-Large")
    if _valid_t5_folder(direct):
        return direct
    cached = _find_cached_snapshot(
        paths.hf_cache, T5_REPO,
        ("config.json", "tokenizer.json", "spiece.model"),
    )
    return cached if _valid_t5_folder(cached) else None


def find_vae_snapshot(paths: SonicMasterPaths | None = None) -> Path | None:
    paths = paths or get_sonicmaster_paths()
    registered = get_registered_model_path("sonicmaster_vae_root", paths.root.parent)
    direct = registered or (paths.root / "Stable-Audio-VAE")
    if (direct / "vae" / "config.json").is_file() and (
        direct / "vae" / "diffusion_pytorch_model.safetensors"
    ).is_file():
        return direct
    return _find_cached_snapshot(
        paths.hf_cache, VAE_REPO,
        ("vae/config.json", "vae/diffusion_pytorch_model.safetensors"),
    )


def sonicmaster_install_status() -> dict:
    paths = get_sonicmaster_paths()
    t5 = find_t5_snapshot(paths)
    vae = find_vae_snapshot(paths)
    required_files = (
        paths.source_dir / "model.py",
        paths.source_dir / "utils.py",
        paths.config_path,
        paths.checkpoint_path,
    )
    missing = []
    if not (paths.root / "installed.ok").is_file():
        missing.append("abgeschlossene Laufzeitprüfung")
    if not paths.runtime_python.is_file():
        missing.append("isolierte Python-Laufzeit")
    else:
        try:
            runtime_version = paths.runtime_version_file.read_text(encoding="utf-8").strip()
        except OSError:
            runtime_version = ""
        if runtime_version != "3.13":
            missing.append("geprüfte Python-3.13-Laufzeit")
    if any(not path.is_file() for path in required_files):
        missing.append("SonicMaster-Quellcode oder Modellgewichte")
    if t5 is None:
        missing.append("FLAN-T5-Large Textencoder")
    if vae is None:
        missing.append("Stable-Audio-VAE")

    checkpoint_ready = paths.checkpoint_path.is_file()
    t5_ready = t5 is not None
    vae_ready = vae is not None
    assets_ready = checkpoint_ready and t5_ready and vae_ready

    weight_bytes = 0
    for path in (paths.checkpoint_path,):
        try:
            weight_bytes += path.stat().st_size
        except OSError:
            pass
    for folder in (t5, vae):
        if folder:
            for filename in (("model.safetensors",) if folder == t5 else ("vae/diffusion_pytorch_model.safetensors",)):
                try:
                    weight_bytes += (folder / filename).stat().st_size
                except OSError:
                    pass
    return {
        "installed": not missing,
        "assets_ready": assets_ready,
        "checkpoint_ready": checkpoint_ready,
        "t5_ready": t5_ready,
        "vae_ready": vae_ready,
        "status": "Installiert" if not missing else "Nicht vollständig installiert",
        "missing": missing,
        "paths": paths,
        "t5_snapshot": t5,
        "vae_snapshot": vae,
        "weight_bytes": weight_bytes,
        "model_assets_gb": round(MODEL_ASSETS_BYTES / (1024 ** 3), 2),
        "recommended_free_disk_gb": RECOMMENDED_FREE_DISK_GB,
        "device_note": "Offizieller SonicMaster-Inferenzcode nutzt CUDA oder CPU. Die Radeon 780M wird hier vorerst über CPU verarbeitet.",
    }


def get_runtime_base_python() -> Path:
    candidate = getattr(sys, "_base_executable", None) or sys.executable
    path = Path(candidate).resolve()
    if not path.is_file():
        raise FileNotFoundError("Die Basis-Python-Laufzeit für SonicMaster wurde nicht gefunden.")
    return path
