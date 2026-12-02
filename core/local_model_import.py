from __future__ import annotations

import hashlib
import os
from pathlib import Path

from core.model_paths import register_model_path, user_models_root

SONICMASTER_SHA256 = "d6af20753f79824321b62a797780ff04ff277590804793f56bd83a2f3b7a5ed4"


def _find_dir(start: Path, required: tuple[str, ...], max_depth: int = 4) -> Path | None:
    start = start.expanduser().resolve()
    if start.is_file():
        start = start.parent
    queue: list[tuple[Path, int]] = [(start, 0)]
    seen: set[str] = set()
    while queue:
        current, depth = queue.pop(0)
        key = str(current).casefold()
        if key in seen:
            continue
        seen.add(key)
        if all((current / rel).is_file() for rel in required):
            return current
        if depth >= max_depth:
            continue
        try:
            children = [p for p in current.iterdir() if p.is_dir() and not p.name.startswith(".")]
        except OSError:
            continue
        # Prefer likely Hugging Face snapshot / model directories.
        children.sort(key=lambda p: (0 if p.name in {"snapshots", "flan-t5-large", "stable-audio-open-vae", "vae", "muscriptor-medium"} else 1, p.name.casefold()))
        queue.extend((child, depth + 1) for child in children)
    return None


def resolve_t5_folder(folder: str | Path) -> Path:
    required = ("config.json", "tokenizer.json", "spiece.model")
    found = _find_dir(Path(folder), required, max_depth=5)
    if found is None:
        raise ValueError(
            "Der ausgewählte Ordner enthält kein vollständiges FLAN-T5-Large-Modell. "
            "Benötigt werden config.json, tokenizer.json, spiece.model und Modellgewichte."
        )
    has_single = (found / "model.safetensors").is_file() or (found / "pytorch_model.bin").is_file()
    has_shards = (found / "model.safetensors.index.json").is_file() or (found / "pytorch_model.bin.index.json").is_file()
    if not (has_single or has_shards):
        raise ValueError("Im FLAN-T5-Ordner fehlen model.safetensors oder eine gültige Gewichts-Indexdatei.")
    return found


def resolve_vae_root(folder: str | Path) -> Path:
    selected = Path(folder).expanduser().resolve()
    # User may select either the repository root (contains vae/) or vae/ itself.
    if selected.name.casefold() == "vae" and (selected / "config.json").is_file():
        selected = selected.parent
    found = _find_dir(selected, ("vae/config.json", "vae/diffusion_pytorch_model.safetensors"), max_depth=5)
    if found is None:
        # Also accept the selected repository's vae folder and normalize to its parent.
        candidate = selected / "vae"
        if (candidate / "config.json").is_file() and (candidate / "diffusion_pytorch_model.safetensors").is_file():
            return selected
        raise ValueError(
            "Der ausgewählte Ordner enthält keinen vollständigen Stable-Audio-VAE. "
            "Benötigt werden vae/config.json und vae/diffusion_pytorch_model.safetensors."
        )
    return found


def resolve_muscriptor_weights(folder: str | Path) -> Path:
    selected = Path(folder).expanduser().resolve()
    if selected.is_file() and selected.name.casefold().endswith(".safetensors"):
        if selected.stat().st_size <= 0:
            raise ValueError("Die ausgewählte MuScriptor-Datei ist leer.")
        return selected
    found = _find_dir(selected, ("model.safetensors",), max_depth=5)
    if found is None:
        raise ValueError("Im ausgewählten Ordner wurde keine model.safetensors für MuScriptor gefunden.")
    weights = found / "model.safetensors"
    if weights.stat().st_size <= 0:
        raise ValueError("Die gefundene MuScriptor-Modell-Datei ist leer.")
    return weights


def resolve_sonicmaster_checkpoint(file_path: str | Path) -> Path:
    source = Path(file_path).expanduser().resolve()
    if source.is_dir():
        found = _find_dir(source, ("model.safetensors",), max_depth=5)
        if found is None:
            raise ValueError("Im ausgewählten Ordner wurde kein SonicMaster model.safetensors gefunden.")
        source = found / "model.safetensors"
    if not source.is_file():
        raise FileNotFoundError(f"SonicMaster-Gewichtedatei nicht gefunden: {source}")
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest().lower() != SONICMASTER_SHA256:
        raise ValueError(
            "Die ausgewählte Datei ist keine unveränderte offizielle SonicMaster model.safetensors-Datei "
            "(SHA-256 stimmt nicht überein)."
        )
    return source


def register_sonicmaster_checkpoint(file_path: str | Path, root: Path | None = None) -> Path:
    return register_model_path("sonicmaster_checkpoint", resolve_sonicmaster_checkpoint(file_path), root)


def register_sonicmaster_t5(folder: str | Path, root: Path | None = None) -> Path:
    return register_model_path("sonicmaster_t5_dir", resolve_t5_folder(folder), root)


def register_sonicmaster_vae(folder: str | Path, root: Path | None = None) -> Path:
    return register_model_path("sonicmaster_vae_root", resolve_vae_root(folder), root)


def register_muscriptor_weights(folder: str | Path, root: Path | None = None, model_size: str = "medium") -> Path:
    weights = resolve_muscriptor_weights(folder)
    return register_model_path(f"muscriptor_{model_size}", weights, root)


def _candidate_hf_hub_roots() -> list[Path]:
    roots: list[Path] = []
    env = os.environ
    if env.get("HF_HUB_CACHE"):
        roots.append(Path(env["HF_HUB_CACHE"]))
    if env.get("HUGGINGFACE_HUB_CACHE"):
        roots.append(Path(env["HUGGINGFACE_HUB_CACHE"]))
    if env.get("HF_HOME"):
        roots.append(Path(env["HF_HOME"]) / "hub")
    local = Path(env.get("LOCALAPPDATA", Path.home()))
    roots.extend([
        user_models_root() / "SonicMaster" / "HuggingFace" / "hub",
        user_models_root() / "sonicmaster" / "huggingface" / "hub",  # legacy
        Path.home() / ".cache" / "huggingface" / "hub",
        local / "huggingface" / "hub",
        local / "HuggingFace" / "hub",
    ])
    result: list[Path] = []
    seen: set[str] = set()
    for item in roots:
        key = str(item.expanduser()).casefold()
        if key not in seen:
            seen.add(key)
            result.append(item.expanduser())
    return result


def _find_cached_snapshot(repo_root: Path, repo_id: str, required: tuple[str, ...]) -> Path | None:
    snapshots = repo_root / ("models--" + repo_id.replace("/", "--")) / "snapshots"
    try:
        candidates = sorted((p for p in snapshots.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for candidate in candidates:
        if all((candidate / rel).is_file() for rel in required):
            return candidate
    return None


def _walk_model_candidates(root: Path):
    """Yield folders under the selected model root without following symlinks.

    Model files are inspected by name/metadata only first. Large checkpoint
    hashes are calculated only for likely SonicMaster files.
    """
    import os

    root = root.expanduser().resolve()
    skip = {"runtime", "__pycache__", ".git", ".venv", "venv", "tmp", "temp"}
    for current, dirs, files in os.walk(root, followlinks=False):
        current_path = Path(current)
        dirs[:] = [name for name in dirs if name.casefold() not in skip
                   and not name.startswith(".")]
        yield current_path, set(files)


def _discover_recursive(root: Path, found: dict[str, Path]) -> None:
    """Find known model layouts at any nesting depth below the model folder."""
    for folder, names in _walk_model_candidates(root):
        lower_parts = {part.casefold().replace("_", "-") for part in folder.parts}

        # SonicMaster checkpoint: validate the official checksum, not just the filename.
        if "model.safetensors" in names:
            candidate = folder / "model.safetensors"
            try:
                # Official SonicMaster checkpoint is about 3.45 GB. Checksum
                # validation is restricted to files in that size window so a
                # similarly named T5/MuScriptor file is not read unnecessarily.
                size = candidate.stat().st_size
                if 3_200_000_000 <= size <= 3_700_000_000:
                    found.setdefault("sonicmaster_checkpoint", resolve_sonicmaster_checkpoint(candidate))
            except (OSError, ValueError):
                pass

        # FLAN-T5-large: standard Transformers folder, including arbitrary user subfolders.
        if {"config.json", "tokenizer.json", "spiece.model"}.issubset(names):
            try:
                found.setdefault("sonicmaster_t5_dir", resolve_t5_folder(folder))
            except (OSError, ValueError):
                pass

        # Stable Audio VAE may be stored as a repo root containing vae/ or the repo itself.
        vae_config = folder / "vae" / "config.json"
        vae_weights = folder / "vae" / "diffusion_pytorch_model.safetensors"
        if vae_config.is_file() and vae_weights.is_file():
            found.setdefault("sonicmaster_vae_root", folder)
        elif folder.name.casefold() == "vae" and (folder / "config.json").is_file() and (
            folder / "diffusion_pytorch_model.safetensors"
        ).is_file():
            found.setdefault("sonicmaster_vae_root", folder.parent)

        # faster-whisper model folders are commonly named by model family and
        # contain model.bin plus config.json. Register known names in place.
        if "model.bin" in names and "config.json" in names:
            joined = " ".join(lower_parts)
            for whisper_name in ("large-v3-turbo", "large-v3", "medium"):
                if (f"faster-whisper-{whisper_name}" in joined
                        or f"whisper-{whisper_name}" in joined
                        or whisper_name in joined):
                    found.setdefault(f"whisper_{whisper_name.replace('-', '_')}", folder.resolve())

        # MuScriptor: path component or parent directory identifies its repository.
        if "model.safetensors" in names and any("muscriptor" in part for part in lower_parts):
            candidate = folder / "model.safetensors"
            try:
                if candidate.stat().st_size > 0:
                    model_size = "small" if any("small" in part for part in lower_parts) else "medium"
                    found.setdefault(f"muscriptor_{model_size}", candidate.resolve())
            except OSError:
                pass

def discover_local_model_locations(root: Path | None = None) -> dict[str, Path]:
    """Find complete models in MusicRipper locations and common Hugging Face caches."""
    base = root or user_models_root()
    found: dict[str, Path] = {}
    sonic_roots = (base / "SonicMaster", base / "sonicmaster")  # new + legacy
    for sonic_root in sonic_roots:
        direct_checkpoint_candidates = (
            sonic_root / "Hauptmodell" / "model.safetensors",
            sonic_root / "weights" / "model.safetensors",
        )
        for direct_checkpoint in direct_checkpoint_candidates:
            if direct_checkpoint.is_file():
                try:
                    found.setdefault("sonicmaster_checkpoint", resolve_sonicmaster_checkpoint(direct_checkpoint))
                    break
                except (OSError, ValueError):
                    pass

        for direct_t5 in (
            sonic_root / "FLAN-T5-Large",
            sonic_root / "weights" / "flan-t5-large",
        ):
            if direct_t5.is_dir():
                try:
                    found.setdefault("sonicmaster_t5_dir", resolve_t5_folder(direct_t5))
                    break
                except (OSError, ValueError):
                    pass

        for direct_vae in (
            sonic_root / "Stable-Audio-VAE",
            sonic_root / "weights" / "stable-audio-open-vae",
        ):
            if direct_vae.is_dir():
                try:
                    found.setdefault("sonicmaster_vae_root", resolve_vae_root(direct_vae))
                    break
                except (OSError, ValueError):
                    pass

    for model_size, folder_name in (("medium", "Medium"), ("small", "Small")):
        direct_muscriptor = base / "MuScriptor" / folder_name / "model.safetensors"
        if direct_muscriptor.is_file() and direct_muscriptor.stat().st_size > 0:
            found.setdefault(f"muscriptor_{model_size}", direct_muscriptor)
    # Legacy MuScriptor layout.
    direct_muscriptor = base / "muscriptor-medium" / "model.safetensors"
    if direct_muscriptor.is_file() and direct_muscriptor.stat().st_size > 0:
        found.setdefault("muscriptor_medium", direct_muscriptor)

    if base.is_dir():
        _discover_recursive(base, found)

    for cache_root in _candidate_hf_hub_roots():
        if not cache_root.is_dir():
            continue
        if "sonicmaster_checkpoint" not in found:
            snap = _find_cached_snapshot(cache_root, "amaai-lab/SonicMaster", ("model.safetensors",))
            if snap:
                try:
                    found["sonicmaster_checkpoint"] = resolve_sonicmaster_checkpoint(snap / "model.safetensors")
                except (OSError, ValueError):
                    pass
        if "sonicmaster_t5_dir" not in found:
            snap = _find_cached_snapshot(cache_root, "google/flan-t5-large", ("config.json", "tokenizer.json", "spiece.model"))
            if snap:
                try:
                    found["sonicmaster_t5_dir"] = resolve_t5_folder(snap)
                except (OSError, ValueError):
                    pass
        if "sonicmaster_vae_root" not in found:
            snap = _find_cached_snapshot(cache_root, "stabilityai/stable-audio-open-1.0", ("vae/config.json", "vae/diffusion_pytorch_model.safetensors"))
            if snap:
                found["sonicmaster_vae_root"] = snap
        if "muscriptor_medium" not in found:
            snap = _find_cached_snapshot(cache_root, "MuScriptor/muscriptor-medium", ("model.safetensors",))
            if snap and (snap / "model.safetensors").stat().st_size > 0:
                found["muscriptor_medium"] = snap / "model.safetensors"
    return found


def register_discovered_models(root: Path | None = None) -> dict[str, Path]:
    found = discover_local_model_locations(root)
    for key, path in found.items():
        register_model_path(key, path, root)
    return found
