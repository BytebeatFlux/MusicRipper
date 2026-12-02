from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from huggingface_hub import HfApi

from core.hf_direct_download import (
    download_model_file,
    list_model_files,
    restore_cached_repo_files,
    select_t5_files,
    select_vae_files,
)
from core.model_paths import register_model_path, remove_registered_model_path
from core.sonicmaster_manager import (
    SONICMASTER_WEIGHT_SHA256,
    find_t5_snapshot,
    find_vae_snapshot,
    get_sonicmaster_paths,
)

EXPECTED_SONICMASTER_SHA256 = SONICMASTER_WEIGHT_SHA256
SONICMASTER_REPO = "amaai-lab/SonicMaster"
STABLE_AUDIO_REPO = "stabilityai/stable-audio-open-1.0"
T5_REPO = "google/flan-t5-large"


def _is_valid_checkpoint(path: Path) -> bool:
    if not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().lower() == EXPECTED_SONICMASTER_SHA256


def preflight_access(hf_home: Path, token: str | None, vae_dir: Path | None = None):
    """Authenticate and verify the gated Stable Audio repository before large downloads."""
    del hf_home, vae_dir  # Kept in the signature for compatibility with earlier setup callers.
    print("ASSET|PRÜFE|Hugging-Face-Token und Stable-Audio-Modellfreigabe ...", flush=True)
    if not token:
        raise RuntimeError(
            "Für den Stable-Audio-VAE fehlt ein Hugging-Face-Read-Token. "
            "Füge ihn im MusicRipper-Einrichtungsfenster ein oder binde ein bereits lokal vorhandenes VAE-Modell ein."
        )
    try:
        identity = HfApi(token=token).whoami()
    except Exception as exc:
        raise RuntimeError(
            "Der Hugging-Face-Token konnte nicht authentifiziert werden. "
            "Prüfe, ob er gültig ist und Read-Berechtigung besitzt. "
            f"Technische Meldung: {type(exc).__name__}: {exc}"
        ) from exc
    username = identity.get("name") or identity.get("fullname") or "Hugging-Face-Konto"
    print(f"ASSET|TOKEN_OK|Token authentifiziert für {username}.", flush=True)
    try:
        files = list_model_files(STABLE_AUDIO_REPO, token)
    except Exception as exc:
        text = str(exc)
        if any(value in text.lower() for value in ("403", "401", "gated", "restricted", "authorized list")):
            raise RuntimeError(
                "Der Token ist gültig, aber dein Hugging-Face-Konto hat noch keinen Zugriff auf "
                "stabilityai/stable-audio-open-1.0. Öffne die Modellseite, melde dich mit genau diesem Konto an "
                "und akzeptiere die Stability-AI-Community-Lizenz. Alternativ kannst du einen bereits lokal "
                "vorhandenen VAE-Ordner über 'Vorhandene lokale Modelle einbinden' registrieren. "
                f"Technische Meldung: {type(exc).__name__}: {exc}"
            ) from exc
        raise RuntimeError(
            "Die Zugriffsprüfung für Stable-Audio-VAE ist fehlgeschlagen. "
            f"Technische Meldung: {type(exc).__name__}: {exc}"
        ) from exc
    select_vae_files(files)
    print("ASSET|ACCESS_OK|Zugriff auf Stable-Audio-VAE bestätigt.", flush=True)
    return files


def _download_repo_files(repo_id: str, filenames: list[str], available: dict[str, int | None],
                         destination: Path, token: str | None, label: str) -> None:
    for index, filename in enumerate(filenames, start=1):
        print(f"ASSET|{label}|{index}/{len(filenames)}|{filename}", flush=True)
        download_model_file(
            repo_id,
            filename,
            destination / filename,
            token=token,
            expected_size=available.get(filename),
            progress_prefix="ASSET",
        )


def main() -> int:
    root = Path(os.environ["MUSICRIPPER_SONICMASTER_ROOT"])
    token = os.environ.get("MUSICRIPPER_HF_TOKEN") or None
    paths = get_sonicmaster_paths()
    checkpoint_dir = root / "Hauptmodell"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    paths.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    t5_dir = root / "FLAN-T5-Large"
    vae_dir = root / "Stable-Audio-VAE"

    checkpoint_ready = paths.checkpoint_path.is_file() and _is_valid_checkpoint(paths.checkpoint_path)
    if not checkpoint_ready:
        # Discard a stale external registration so the corrected checkpoint can
        # be downloaded into the standard local MusicRipper model directory.
        remove_registered_model_path("sonicmaster_checkpoint", paths.root.parent)
        paths = get_sonicmaster_paths()
        if paths.checkpoint_path.is_file() and not _is_valid_checkpoint(paths.checkpoint_path):
            paths.checkpoint_path.unlink(missing_ok=True)
        # Recover a complete Hugging Face blob left behind when Windows denied
        # creation of the old cache symlink (WinError 1314). A same-volume hardlink
        # uses no extra model-file space and requires no Developer Mode/admin rights.
        try:
            sonic_files = list_model_files(SONICMASTER_REPO, token)
            restored = restore_cached_repo_files(
                SONICMASTER_REPO, ["model.safetensors"], sonic_files, paths.hf_cache, token=token
            )
            candidate = restored / "model.safetensors" if restored else None
            if candidate and _is_valid_checkpoint(candidate):
                register_model_path("sonicmaster_checkpoint", candidate, paths.root.parent)
                paths = get_sonicmaster_paths()
                checkpoint_ready = True
                print("ASSET|CACHE_REUSE|Vorhandene SonicMaster-Gewichte aus dem lokalen HF-Blob-Cache wiederverwendet.", flush=True)
        except Exception as exc:
            print(f"ASSET|CACHE_RECOVERY_INFO|SonicMaster-Cache konnte nicht automatisch wiederhergestellt werden: {exc}", flush=True)
    t5_snapshot = find_t5_snapshot(paths)
    vae_snapshot = find_vae_snapshot(paths)
    t5_ready = t5_snapshot is not None
    vae_ready = vae_snapshot is not None
    missing_remote = not (checkpoint_ready and t5_ready and vae_ready)

    vae_files = None
    if not vae_ready:
        vae_files = preflight_access(paths.hf_home, token, vae_dir)
    else:
        # No gated repository needs to be accessed. Ignore any stale cached token
        # so a revoked/expired credential cannot block otherwise offline setup.
        token = None

    # All downloads below use direct HTTP streaming into normal files. No
    # Hugging Face cache snapshots or symlinks are created, which avoids
    # Windows WinError 1314 on machines without Developer Mode/admin rights.
    if not checkpoint_ready:
        print("ASSET|1/3|SonicMaster-Modellgewichte – direkter lokaler Download", flush=True)
        sonic_files = list_model_files(SONICMASTER_REPO, token)
        if "model.safetensors" not in sonic_files:
            raise RuntimeError("Im SonicMaster-Repository fehlt model.safetensors.")
        checkpoint = download_model_file(
            SONICMASTER_REPO,
            "model.safetensors",
            paths.checkpoint_path,
            token=token,
            expected_size=sonic_files.get("model.safetensors"),
            progress_prefix="ASSET",
        )
        if not _is_valid_checkpoint(checkpoint):
            raise RuntimeError(
                "SonicMaster-Gewichte haben nicht die erwartete SHA-256-Prüfsumme. "
                "Die Datei wird nicht als installiert markiert. Die Datei kann über den lokalen Modellimport erneut geprüft werden."
            )

    if not t5_ready:
        print("ASSET|2/3|FLAN-T5-Large Textencoder – prüfe vorhandene HF-Downloadreste ...", flush=True)
        t5_files = list_model_files(T5_REPO, token)
        selected_t5 = select_t5_files(t5_files)
        restore_cached_repo_files(T5_REPO, selected_t5, t5_files, paths.hf_cache, token=token)
        t5_snapshot = find_t5_snapshot(paths)
        if t5_snapshot is None:
            print("ASSET|2/3|Lade nur fehlende FLAN-T5-Dateien direkt in den lokalen MusicRipper-Ordner ...", flush=True)
            _download_repo_files(T5_REPO, selected_t5, t5_files, t5_dir, token, "FLAN-T5")
            t5_snapshot = find_t5_snapshot(paths)
            if t5_snapshot is None:
                # Direct destination is independent of HF cache snapshots. Validate
                # it through the same required file set before registering it.
                from core.local_model_import import resolve_t5_folder
                try:
                    t5_snapshot = resolve_t5_folder(t5_dir)
                except Exception:
                    t5_snapshot = None
        if t5_snapshot is None:
            raise RuntimeError("FLAN-T5-Large-Download unvollständig: Gewichte oder Tokenizer-Dateien fehlen.")
        register_model_path("sonicmaster_t5_dir", t5_snapshot, paths.root.parent)

    if not vae_ready:
        print("ASSET|3/3|Stable-Audio-VAE – prüfe vorhandene HF-Downloadreste ...", flush=True)
        if vae_files is None:
            vae_files = list_model_files(STABLE_AUDIO_REPO, token)
        selected_vae = select_vae_files(vae_files)
        restore_cached_repo_files(STABLE_AUDIO_REPO, selected_vae, vae_files, paths.hf_cache, token=token)
        vae_snapshot = find_vae_snapshot(paths)
        if vae_snapshot is None:
            print("ASSET|3/3|Lade nur fehlende VAE-Dateien direkt in den lokalen MusicRipper-Ordner ...", flush=True)
            _download_repo_files(STABLE_AUDIO_REPO, selected_vae, vae_files, vae_dir, token, "Stable-Audio-VAE")
            vae_snapshot = find_vae_snapshot(paths)
            if vae_snapshot is None:
                from core.local_model_import import resolve_vae_root
                try:
                    vae_snapshot = resolve_vae_root(vae_dir)
                except Exception:
                    vae_snapshot = None
        if vae_snapshot is None:
            raise RuntimeError("Stable-Audio-VAE-Download unvollständig: vae/config.json oder Gewichte fehlen.")
        register_model_path("sonicmaster_vae_root", vae_snapshot, paths.root.parent)

    # If the checkpoint was registered outside MusicRipper, keep that path.
    if checkpoint_ready and paths.checkpoint_path.exists():
        register_model_path("sonicmaster_checkpoint", paths.checkpoint_path, paths.root.parent)

    print("ASSET|DONE|Alle benötigten Modellgewichte sind lokal gespeichert. Es wurden keine HF-Cache-Symlinks verwendet.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
