
from __future__ import annotations

import gc
import os
import shutil
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import soundfile as sf

from core.audio_io import export_first_three_minutes


def _safe_error_text(error: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        try:
            rendered = str(current)
        except Exception:
            rendered = repr(current)
        parts.append(f"{type(current).__name__}: {rendered}")
        current = current.__cause__ or current.__context__
    return " | ".join(parts)


class StemSeparationError(RuntimeError):
    """Raised when local ONNX stem separation fails."""


@dataclass(frozen=True)
class SeparationResult:
    model_name: str
    output_dir: Path
    stem_files: dict[str, Path]
    vocals_wav: Path
    instrumental_wav: Path
    instrumental_preview_mp3: Path
    duration_seconds: float
    sample_rate: int
    used_provider: str
    fallback_reason: str | None = None


def get_project_root() -> Path:
    """Resolve project resources in development and bundled builds."""
    if getattr(sys, "frozen", False):
        bundle_dir = getattr(sys, "_MEIPASS", None)
        if bundle_dir:
            return Path(bundle_dir).resolve()

    return Path(__file__).resolve().parents[1]


_DEMUCS_REPO_LAYOUT: dict[str, tuple[str, str]] = {
    "models--StemSplitio--htdemucs-6s-onnx": ("HT-Demucs-6S", ""),
    "models--StemSplitio--htdemucs-ft-bass-onnx": ("HT-Demucs-FT", "Bass"),
    "models--StemSplitio--htdemucs-ft-drums-onnx": ("HT-Demucs-FT", "Drums"),
    "models--StemSplitio--htdemucs-ft-other-onnx": ("HT-Demucs-FT", "Other"),
    "models--StemSplitio--htdemucs-ft-vocals-onnx": ("HT-Demucs-FT", "Vocals"),
}


def _seed_demucs_model_folders(storage_root: Path) -> None:
    """Copy legacy/bundled HF repository trees into their named model folders.

    The operation is copy-only. Existing central model files are never replaced
    and old locations are deliberately left intact until the user verifies them.
    """
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    legacy_root = local / "MusicRipper" / "models" / "demucs"
    source_roots = (
        get_project_root() / "assets" / "models" / "demucs",
        legacy_root,
        user_models_root_legacy_demucs(storage_root),
    )
    for repo_name, (group, model_folder) in _DEMUCS_REPO_LAYOUT.items():
        model_root = storage_root / group
        if model_folder:
            model_root = model_root / model_folder
        destination = model_root / repo_name
        if (destination / "snapshots").is_dir():
            continue
        for source_root in source_roots:
            source = source_root / repo_name
            if source.is_dir() and source.resolve() != destination.resolve():
                try:
                    def copy_missing_file(src: str, dst: str) -> str:
                        # Preserve the user's cached weights/settings: bundled files
                        # only fill gaps and never overwrite an existing destination.
                        if not Path(dst).exists():
                            shutil.copy2(src, dst)
                        return dst
                    shutil.copytree(source, destination, dirs_exist_ok=True,
                                   copy_function=copy_missing_file)
                except OSError:
                    continue
                if (destination / "snapshots").is_dir():
                    break


def user_models_root_legacy_demucs(storage_root: Path) -> Path:
    """Return the old lowercase demucs cache adjacent to the central model root."""
    return storage_root.parent / "demucs"


def get_model_cache_dir() -> Path:
    """Return the central Demucs root; individual models use dedicated cache dirs."""
    from core.model_paths import user_models_root

    storage_root = user_models_root() / "Demucs"
    try:
        storage_root.mkdir(parents=True, exist_ok=True)
        _seed_demucs_model_folders(storage_root)
    except OSError as exc:
        raise StemSeparationError(
            "Der zentrale Demucs-Modellordner kann nicht beschrieben werden: "
            f"{storage_root} ({exc})"
        ) from exc
    return storage_root


@contextmanager
def _model_specific_demucs_cache(
    inference_module,
    selected_model: str,
    storage_root: Path,
    separation_options: dict,
):
    """Route the ONNX library's HF downloads into the matching per-model folder.

    demucs-onnx accepts one cache_dir for a bag of FT specialists. Its downloader
    functions are wrapped for this call so Bass/Drums/Other/Vocals each receive
    their own cache directory while the inference algorithm remains unchanged.
    """
    original_stem_downloader = getattr(inference_module, "download_stem_model", None)
    original_single_downloader = getattr(inference_module, "download_single_model", None)

    try:
        if selected_model == "htdemucs_ft":
            # Downloader wrapping is an optional cache-routing optimization.
            # Some library versions and test doubles expose inference differently;
            # separation must not fail merely because this helper is unavailable.
            if not callable(original_stem_downloader):
                yield
                return

            stem_folders = {
                "bass": "Bass",
                "drums": "Drums",
                "other": "Other",
                "vocals": "Vocals",
            }

            def download_stem_to_own_folder(name, *args, **kwargs):
                folder = stem_folders.get(str(name).casefold())
                if folder is not None:
                    model_cache = storage_root / "HT-Demucs-FT" / folder
                    model_cache.mkdir(parents=True, exist_ok=True)
                    kwargs["cache_dir"] = model_cache
                return original_stem_downloader(name, *args, **kwargs)

            inference_module.download_stem_model = download_stem_to_own_folder

        elif selected_model == "htdemucs_6s":
            model_cache = storage_root / "HT-Demucs-6S"
            model_cache.mkdir(parents=True, exist_ok=True)
            separation_options["cache_dir"] = model_cache

        elif selected_model == "htdemucs":
            model_cache = storage_root / "HT-Demucs"
            model_cache.mkdir(parents=True, exist_ok=True)
            separation_options["cache_dir"] = model_cache

        yield
    finally:
        if original_stem_downloader is not None:
            inference_module.download_stem_model = original_stem_downloader
        if original_single_downloader is not None:
            inference_module.download_single_model = original_single_downloader



@contextmanager
def _heartbeat(callback, message: str, interval: float = 20.0):
    """Meldet in Intervallen, dass eine lange, nicht unterbrechbare Berechnung noch läuft."""
    import threading
    import time

    stop = threading.Event()
    started = time.monotonic()

    def run():
        while not stop.wait(interval):
            elapsed = int(time.monotonic() - started)
            if callback:
                try:
                    callback(f"{message} · seit {elapsed // 60}:{elapsed % 60:02d} min")
                except Exception:
                    return

    thread = threading.Thread(target=run, name="MusicRipper-Heartbeat", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1.0)


def torch_engine_available() -> bool:
    """True, wenn PyTorch und das offizielle Demucs-Paket importierbar sind."""
    import importlib.util

    return (importlib.util.find_spec("torch") is not None
            and importlib.util.find_spec("demucs") is not None)


def _verify_cached_checkpoints(checkpoints: list[Path], checkpoint_cache: Path) -> None:
    """Prüft bereits vorhandene Demucs-Checkpoints gegen den Hash-Präfix im Dateinamen."""
    import hashlib
    import json as _json
    verified_file = checkpoint_cache / ".musicripper_verified.json"
    try:
        verified: dict[str, int] = _json.loads(verified_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        verified = {}
    for checkpoint in checkpoints:
        if checkpoint.is_file():
            # Demucs-Dateinamen lauten "<Signatur>-<Hash-Präfix>.th". Geprüft wird gegen
            # den Teil NACH dem Bindestrich (so macht es auch torch.hub). Die frühere
            # Version verglich mit der Signatur davor und lehnte dadurch jeden bereits
            # zwischengespeicherten Checkpoint beim zweiten Lauf ab.
            stem_parts = checkpoint.stem.split("-", 1)
            expected_prefix = stem_parts[1].lower() if len(stem_parts) == 2 else ""
            size = checkpoint.stat().st_size
            if verified.get(checkpoint.name) == size:
                continue  # Größe unverändert seit erfolgreicher Prüfung
            if not expected_prefix:
                continue  # kein Hash im Dateinamen -> nichts zu prüfen
            digest = hashlib.sha256()
            with checkpoint.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            if not digest.hexdigest().startswith(expected_prefix):
                raise StemSeparationError(
                    f"Demucs PyTorch-Modellcache ist nicht hash-validiert: {checkpoint}. "
                    "Die Datei wird aus Sicherheitsgründen nicht geladen oder gelöscht."
                )
            verified[checkpoint.name] = size
            try:
                verified_file.write_text(_json.dumps(verified), encoding="utf-8")
            except OSError:
                pass


def _run_torch_demucs(
    source: Path, destination: Path, selected_model: str, cache_root: Path,
    allow_model_download: bool, status_callback: Callable[[str], None] | None,
) -> dict[str, Path]:
    """Independent CPU fallback using official Demucs/PyTorch checkpoints.

    Model downloads are opt-in. The cache is isolated under the central MusicRipper
    model root and Torch Hub verifies the official checkpoint hash on download.
    """
    try:
        import torch
        import soundfile as sf
        from demucs.pretrained import get_model
        from demucs.apply import apply_model
        from demucs.audio import convert_audio
        from demucs.pretrained import _parse_remote_files, REMOTE_ROOT
        from pathlib import Path as _Path
    except Exception as exc:
        raise StemSeparationError(
            "Der unabhängige Demucs-PyTorch-Fallback ist nicht installiert. "
            "Bitte im Projektordner die Stem-PyTorch-Komponente einrichten. "
            f"Details: {type(exc).__name__}: {exc}"
        ) from exc

    destination.mkdir(parents=True, exist_ok=True)
    torch_cache = cache_root / "PyTorch" / "torch-hub"
    torch_cache.mkdir(parents=True, exist_ok=True)
    torch.hub.set_dir(str(torch_cache))
    checkpoint_cache = torch_cache / "checkpoints"
    checkpoint_cache.mkdir(parents=True, exist_ok=True)

    # Resolve the official checkpoint URL locally from the Demucs package list.
    remote_files = _parse_remote_files(_Path(REMOTE_ROOT) / "files.txt")
    bag_yaml = _Path(REMOTE_ROOT) / f"{selected_model}.yaml"
    if not bag_yaml.is_file():
        raise StemSeparationError(f"Demucs PyTorch kennt das Modell '{selected_model}' nicht.")
    import yaml
    signatures = list((yaml.safe_load(bag_yaml.read_text(encoding="utf-8")) or {}).get("models", []))
    checkpoints = [checkpoint_cache / remote_files[signature].rsplit('/', 1)[-1]
                   for signature in signatures if signature in remote_files]
    missing_checkpoints = [path for path in checkpoints if not path.is_file()]
    # Torch Hub's check_hash=True validates newly downloaded files, but cached
    # files are normally trusted without rechecking. Verify Demucs' hash-prefix
    # filenames before loading any cached checkpoint. Never delete user files.
    _verify_cached_checkpoints(checkpoints, checkpoint_cache)
    if missing_checkpoints and not allow_model_download:
        raise StemSeparationError(
            f"Für Demucs PyTorch fehlt das Modell '{selected_model}'. Der Download wurde nicht freigegeben. "
            "Bitte Modell-Download bestätigen; es wird nur von der offiziellen Demucs-Quelle geladen."
        )

    if status_callback:
        status_callback(f"Lade Demucs PyTorch {selected_model} auf CPU ...")
    try:
        # Conservative CPU limits keep the model responsive on mid-range PCs.
        torch.set_num_threads(max(1, min(4, int(os.cpu_count() or 2))))
        model = get_model(selected_model)
        model.to('cpu').eval()
        audio, sample_rate = sf.read(str(source), dtype='float32', always_2d=True)
        mix = torch.from_numpy(audio.T.copy())
        mix = convert_audio(mix, sample_rate, model.samplerate, model.audio_channels)
        # Wie im offiziellen Demucs-CLI: Mix auf Mittelwert 0 / Standardabweichung 1
        # normalisieren und nach der Trennung zurückskalieren (bessere Trennqualität
        # bei sehr leisen/lauten Aufnahmen).
        reference = mix.mean(0)
        ref_mean = float(reference.mean())
        ref_std = float(reference.std())
        if ref_std < 1e-8:
            ref_std = 1.0
        mix = (mix - ref_mean) / ref_std
        if status_callback:
            status_callback("Demucs PyTorch trennt den Song auf der CPU (RAM-schonende Segmentverarbeitung) ...")
        with _heartbeat(status_callback, "Demucs PyTorch trennt weiter"):
            with torch.inference_mode():
                sources = apply_model(
                    model, mix.unsqueeze(0), device='cpu', shifts=0, split=True,
                    overlap=0.25, progress=False, num_workers=0,
                )[0]
        sources = sources * ref_std + ref_mean
        names = list(model.sources)
        result: dict[str, Path] = {}
        for name, audio_tensor in zip(names, sources):
            output = destination / f"{name}.wav"
            data = audio_tensor.detach().cpu().numpy().T
            sf.write(str(output), data, model.samplerate, subtype="PCM_24")
            result[name] = output
        instrumental_names = [name for name in names if name != "vocals"]
        instrumental = sum(sources[names.index(name)] for name in instrumental_names)
        instrumental_path = destination / "instrumental_full.wav"
        sf.write(str(instrumental_path), instrumental.detach().cpu().numpy().T, model.samplerate, subtype="PCM_24")
        result["instrumental_full"] = instrumental_path
        del sources, mix, model
        gc.collect()
        return result
    except StemSeparationError:
        raise
    except Exception as exc:
        raise StemSeparationError(
            f"Demucs PyTorch CPU-Fallback fehlgeschlagen: {_safe_error_text(exc)}"
        ) from exc


def _run_onnx_demucs(
    source: Path, destination: Path, selected_model: str, cache_root: Path,
    active_provider: str, allow_model_download: bool, status_callback: Callable[[str], None] | None,
) -> dict:
    from core.onnx_runtime import ensure_onnxruntime
    ensure_onnxruntime()
    import demucs_onnx
    from demucs_onnx import list_models, separate
    try:
        import demucs_onnx.inference as inference_module
    except (ImportError, ModuleNotFoundError):
        import types
        inference_module = getattr(demucs_onnx, "inference", None) or types.SimpleNamespace()

    registry = list_models()
    supported = {"htdemucs_ft", "htdemucs", "htdemucs_6s"}
    if selected_model not in supported:
        raise StemSeparationError(f"Unbekanntes Demucs-Modell: {selected_model}")
    if selected_model not in registry:
        raise StemSeparationError(f"Das installierte demucs-onnx kennt '{selected_model}'. Bitte die ONNX-Komponente aktualisieren.")
    expected_stems = ("drums", "bass", "other", "vocals", "guitar", "piano") if selected_model == "htdemucs_6s" else ("drums", "bass", "other", "vocals")
    instrumental_stems = tuple(stem for stem in expected_stems if stem != "vocals")
    options = {"model": selected_model, "precision": "fp16weights", "cache_dir": cache_root,
               "verbose": False, "progress": False, "output_format": "wav",
               "mix_stems": instrumental_stems, "mix_output_name": "instrumental_full"}
    with _model_specific_demucs_cache(inference_module, selected_model, cache_root, options):
        if allow_model_download:
            os.environ.pop("HF_HUB_OFFLINE", None)
        else:
            os.environ["HF_HUB_OFFLINE"] = "1"
        try:
            returned = separate(source, destination, providers=active_provider, **options)
        except Exception as first_error:
            error_text = _safe_error_text(first_error).lower()
            retry_cpu = active_provider not in {"cpu", "CPUExecutionProvider"} and any(
                marker in error_text for marker in ("out of memory", "8007000e", "dmlfusednode", "directml", "allocation failed")
            )
            if not retry_cpu:
                raise
            for partial in destination.glob("*.wav"):
                try:
                    partial.unlink()
                except OSError:
                    pass
            if status_callback:
                status_callback("DirectML-/GPU-Speicherfehler. Wiederhole denselben ONNX-Modelllauf auf CPU ...")
            returned = separate(source, destination, providers="cpu", **options)
    expected = ("drums", "bass", "other", "vocals", "guitar", "piano") if selected_model == "htdemucs_6s" else ("drums", "bass", "other", "vocals")
    if not isinstance(returned, dict) or any(
        stem not in returned or not (destination / f"{stem}.wav").is_file()
        for stem in expected
    ) or not (destination / "instrumental_full.wav").is_file():
        raise StemSeparationError("Demucs-ONNX lieferte unvollständige Stem-Dateien; der Automatikmodus kann auf PyTorch wechseln.")
    return returned

def separate_song(
    input_wav: str | Path,
    output_dir: str | Path,
    *,
    model_cache_dir: str | Path | None = None,
    providers: str = "auto",
    model_name: str = "htdemucs_ft",
    engine: str = "auto",
    allow_model_download: bool = False,
    status_callback: Callable[[str], None] | None = None,
    ram_reserve_gb: float = 6.0,
    requested_outputs: tuple[str, ...] | list[str] | None = None,
    preserve_vocals_internal: bool = False,
) -> SeparationResult:
    """
    Separate a normalized WAV into instrumental stems and vocals.

    Uses the fine-tuned four-stem model by default for higher separation
    quality. The six-stem model can be selected when guitar and piano stems
    are required. Model downloads are disabled unless the caller explicitly
    passes ``allow_model_download=True`` after user consent.
    """

    source = Path(input_wav).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    cache_dir = (
        Path(model_cache_dir).expanduser().resolve()
        if model_cache_dir is not None
        else get_model_cache_dir()
    )

    if not source.is_file():
        raise FileNotFoundError(f"Audiodatei nicht gefunden: {source}")

    audio_info = sf.info(str(source))

    if audio_info.channels != 2:
        raise StemSeparationError(
            "Die Eingabedatei muss Stereo sein. "
            "Bitte zuerst audio_io.prepare_audio() ausführen."
        )

    if audio_info.samplerate != 44100:
        raise StemSeparationError(
            "Die Eingabedatei muss 44.1 kHz haben."
        )

    destination.mkdir(parents=True, exist_ok=True)

    # Force consistent UTF-8 behavior in spawned workers on German Windows.
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8:replace")

    # Model downloads are opt-in at the UI level and cached in the writable
    # model directory. A prior DirectML OOM in this worker makes CPU sticky for
    # the rest of the phase, avoiding another predictable GPU allocation failure.
    if os.environ.get("MUSICRIPPER_DEMUCS_CPU_FALLBACK") == "1":
        providers = "cpu"

    engine = (engine or "auto").strip().lower()
    if engine not in {"auto", "onnx", "torch", "pytorch"}:
        raise StemSeparationError(f"Unbekannte Stem-Engine: {engine}")
    requested_provider = providers
    active_provider = providers
    fallback_reason: str | None = None
    if engine in {"torch", "pytorch"} and not torch_engine_available():
        # z. B. im PyInstaller-Build ohne PyTorch: nicht hart abbrechen, sondern
        # die ONNX-Engine auf der CPU verwenden und das dem Benutzer mitteilen.
        engine = "auto"
        providers = "cpu"
        active_provider = "cpu"
        fallback_reason = "PyTorch/Demucs ist in dieser Installation nicht verfügbar – ONNX-CPU wird verwendet."
        if status_callback:
            status_callback(fallback_reason)
    if engine in {"torch", "pytorch"}:
        active_provider = "cpu"
        if status_callback:
            status_callback("PyTorch-Demucs-CPU ausgewählt · ONNX-/DirectML-Runtime wird übersprungen.")
    elif str(providers).lower() in {"dml", "directml", "dmlexecutionprovider"}:
        from core.resource_monitor import directml_demucs_preflight

        allowed, preflight_message, _memory_state = directml_demucs_preflight(
            model_name, reserve_gb=ram_reserve_gb
        )
        if status_callback:
            status_callback(preflight_message)
        if not allowed:
            active_provider = "cpu"
            fallback_reason = preflight_message
            os.environ["MUSICRIPPER_DEMUCS_CPU_FALLBACK"] = "1"
    if allow_model_download:
        os.environ.pop("HF_HUB_OFFLINE", None)
    else:
        os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"

    if status_callback:
        status_callback("Prüfe lokale Demucs-ONNX-Modelle ...")

    selected_model = model_name.strip()
    expected_stems = ("drums", "bass", "other", "vocals", "guitar", "piano") if selected_model == "htdemucs_6s" else ("drums", "bass", "other", "vocals")
    if requested_outputs is None:
        requested_output_set = set(expected_stems) | {"instrumental"}  # backward-compatible API default
    else:
        requested_output_set = {str(item).strip().lower() for item in requested_outputs if str(item).strip()}
        allowed_outputs = set(expected_stems) | {"instrumental"}
        unknown_outputs = requested_output_set - allowed_outputs
        if unknown_outputs:
            raise StemSeparationError("Ungültige Stem-Auswahl: " + ", ".join(sorted(unknown_outputs)))
        if not requested_output_set and not preserve_vocals_internal:
            raise StemSeparationError("Bitte mindestens eine Stem-Ausgabe auswählen.")
        if not requested_output_set and preserve_vocals_internal:
            # Internal-only Vocal extraction is used by automatic lyric
            # transcription. It must not create visible stem exports.
            requested_output_set = set()
    used_engine = "onnx"
    returned = None

    if engine in {"torch", "pytorch"}:
        returned = _run_torch_demucs(source, destination, selected_model, cache_dir, allow_model_download, status_callback)
        used_engine = "pytorch"
        active_provider = "cpu"
    else:
        try:
            if status_callback:
                status_callback("Prüfe ONNX-Runtime und lokale Demucs-Modelle ...")
            returned = _run_onnx_demucs(source, destination, selected_model, cache_dir, active_provider, allow_model_download, status_callback)
        except Exception as onnx_error:
            if engine == "onnx":
                raise StemSeparationError(
                    "Demucs-ONNX ist fehlgeschlagen. Es wurde kein automatischer Engine-Wechsel angefordert.\n"
                    f"Fehler: {_safe_error_text(onnx_error)}"
                ) from onnx_error
            if status_callback:
                status_callback("ONNX-Runtime nicht verfügbar/fehlerhaft. Wechsel auf unabhängige Demucs-PyTorch-CPU-Engine ...")
            for partial_wav in destination.glob("*.wav"):
                try:
                    partial_wav.unlink()
                except OSError:
                    pass
            returned = _run_torch_demucs(source, destination, selected_model, cache_dir, allow_model_download, status_callback)
            used_engine = "pytorch"
            active_provider = "cpu"
            fallback_reason = _safe_error_text(onnx_error)

    if not isinstance(returned, dict):
        raise StemSeparationError(
            "Demucs hat kein gültiges Stem-Ergebnis zurückgegeben."
        )

    # Validate selected files and remove unrequested public outputs. Demucs may
    # calculate all sources internally, but MusicRipper only writes the user's
    # requested set to the visible result folder.
    stem_files: dict[str, Path] = {}
    for stem in expected_stems:
        stem_path = destination / f"{stem}.wav"
        if stem in requested_output_set:
            if not stem_path.is_file() or stem_path.stat().st_size == 0:
                raise StemSeparationError(f"Ausgewählte Stem-Datei fehlt: {stem_path}")
            stem_files[stem] = stem_path
        elif stem_path.exists() and not (stem == "vocals" and preserve_vocals_internal):
            try:
                stem_path.unlink()
            except OSError as exc:
                raise StemSeparationError(f"Nicht ausgewählte Stem-Datei konnte nicht entfernt werden: {stem_path}: {exc}") from exc

    vocals = destination / "vocals.wav"
    if "vocals" not in requested_output_set:
        if preserve_vocals_internal:
            internal_dir = destination / "_internal"
            internal_dir.mkdir(parents=True, exist_ok=True)
            internal_vocals = internal_dir / "vocals.wav"
            if vocals.is_file():
                import shutil
                shutil.move(str(vocals), str(internal_vocals))
            vocals = internal_vocals
        elif vocals.exists():
            vocals.unlink()
    elif not vocals.is_file() or vocals.stat().st_size == 0:
        raise StemSeparationError("Die ausgewählte Vocals-Datei wurde nicht erzeugt.")

    instrumental = destination / "instrumental_full.wav"
    preview = destination / "instrumental_first_3min.mp3"
    if "instrumental" in requested_output_set:
        if not instrumental.is_file() or instrumental.stat().st_size == 0:
            raise StemSeparationError("Der ausgewählte Instrumental-Mix wurde nicht erzeugt.")
        if status_callback:
            status_callback("Erzeuge Instrumental-Referenz (erste 3 Minuten) ...")
        export_first_three_minutes(instrumental, preview, max_seconds=180)
    else:
        for unused in (instrumental, preview):
            if unused.exists():
                unused.unlink()

    if status_callback:
        status_callback("Stem-Separation erfolgreich abgeschlossen · Ausgaben: " + ", ".join(sorted(requested_output_set)))

    instrumental_info = sf.info(str(instrumental)) if instrumental.is_file() else sf.info(str(source))

    return SeparationResult(
        model_name=selected_model,
        output_dir=destination,
        stem_files=stem_files,
        vocals_wav=vocals,
        instrumental_wav=instrumental,
        instrumental_preview_mp3=preview,
        duration_seconds=float(instrumental_info.duration),
        sample_rate=instrumental_info.samplerate,
        used_provider=("cpu" if used_engine == "pytorch" else active_provider),
        fallback_reason=fallback_reason,
    )
