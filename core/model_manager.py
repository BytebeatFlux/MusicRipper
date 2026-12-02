from __future__ import annotations

import importlib.util
import os
from core.model_paths import get_registered_model_path, user_models_root as _configured_models_root
from dataclasses import asdict, dataclass
from pathlib import Path

APP_NAME = "MusicRipper"


def user_model_root() -> Path:
    return _configured_models_root()


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _candidate_roots() -> list[Path]:
    legacy_hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    legacy_user_models = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME / "models"
    roots = [
        _project_root() / "assets" / "models",
        user_model_root(),
        legacy_user_models,
        Path(os.environ["HF_HUB_CACHE"]) if os.environ.get("HF_HUB_CACHE") else legacy_hf_cache,
        Path(os.environ["HUGGINGFACE_HUB_CACHE"]) if os.environ.get("HUGGINGFACE_HUB_CACHE") else legacy_hf_cache,
        Path(os.environ["HF_HOME"]) / "hub" if os.environ.get("HF_HOME") else legacy_hf_cache,
        legacy_hf_cache,
    ]
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root.expanduser().resolve()).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(root.expanduser())
    return unique


def _file_size(paths: list[Path]) -> int:
    total = 0
    seen: set[str] = set()
    for path in paths:
        try:
            if path.is_file():
                key = str(path.resolve()).casefold()
                if key not in seen:
                    seen.add(key)
                    total += path.stat().st_size
        except OSError:
            continue
    return total


def _scan_inventory_files() -> list[Path]:
    """Walk all configured local model roots once for the whole inventory."""
    files: list[Path] = []
    seen: set[str] = set()
    scanned_roots: list[Path] = []
    for root in _candidate_roots():
        try:
            resolved_root = root.resolve()
            if any(resolved_root == parent or parent in resolved_root.parents for parent in scanned_roots):
                continue  # an earlier parent directory already covers this root
            if not resolved_root.exists():
                continue
            scanned_roots.append(resolved_root)
            for path in resolved_root.rglob("*"):
                try:
                    if not path.is_file() or path.name.endswith((".lock", ".incomplete")):
                        continue
                    key = str(path.resolve()).casefold()
                    if key not in seen:
                        seen.add(key)
                        files.append(path)
                except OSError:
                    continue
        except (OSError, PermissionError):
            continue
    return files


def _matching_files(files: list[Path], patterns: tuple[str, ...],
                    suffixes: tuple[str, ...] = ()) -> list[Path]:
    normalized = tuple(pattern.casefold().replace("_", "-") for pattern in patterns)
    return [
        path for path in files
        if (not suffixes or path.suffix.casefold() in suffixes)
        and any(pattern in str(path).casefold().replace("_", "-") for pattern in normalized)
    ]


def _scan_matching(patterns: tuple[str, ...], suffixes: tuple[str, ...] = ()) -> list[Path]:
    # Kept as a small helper for callers/tests; the UI inventory uses one scan.
    return _matching_files(_scan_inventory_files(), patterns, suffixes)


def _whisper_path_matches(path: Path, model_name: str) -> bool:
    """Match a Whisper repository/model folder exactly, not by substring.

    In particular, ``faster-whisper-large-v3-turbo`` must never be counted as
    the separate ``large-v3`` model merely because its name starts the same.
    """
    normalized = model_name.casefold().replace("_", "-")
    repo_name = f"faster-whisper-{normalized}"
    for part in (p.casefold().replace("_", "-") for p in path.parts):
        if part in {normalized, repo_name, f"whisper-{normalized}"}:
            return True
        if part.startswith("models--") and part.endswith(f"--{repo_name}"):
            return True
    return False


def _size_label(value: int) -> str:
    if value <= 0:
        return "—"
    units = ("B", "KB", "MB", "GB", "TB")
    number = float(value)
    for unit in units:
        if number < 1024 or unit == units[-1]:
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} TB"


@dataclass(frozen=True)
class ModelStatus:
    model_id: str
    name: str
    purpose: str
    status: str
    size_bytes: int
    size_label: str
    locations: tuple[str, ...]
    license_note: str
    integrated: bool = True

    def to_dict(self) -> dict:
        return asdict(self)



def find_partitur_weights(model_size: str) -> Path | None:
    """Find a locally cached MuScriptor checkpoint without network access."""
    if model_size not in {"small", "medium", "large"}:
        return None
    repo_name = f"muscriptor-{model_size}"
    registered = get_registered_model_path(f"muscriptor_{model_size}", user_model_root())
    candidates = [registered] if registered else []
    candidates.extend([
        user_model_root() / "MuScriptor" / model_size.title() / "model.safetensors",
        user_model_root() / repo_name / "model.safetensors",  # legacy layout
    ])
    hf_home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
    cache_roots = [
        hf_home / "hub",
        Path.home() / ".cache" / "huggingface" / "hub",
    ]
    if os.environ.get("HF_HUB_CACHE"):
        cache_roots.insert(0, Path(os.environ["HF_HUB_CACHE"]))
    if os.environ.get("HUGGINGFACE_HUB_CACHE"):
        cache_roots.insert(0, Path(os.environ["HUGGINGFACE_HUB_CACHE"]))
    for root in cache_roots:
        candidates.extend((root / f"models--MuScriptor--{repo_name}").glob(
            "snapshots/*/model.safetensors"
        ))
    for path in candidates:
        try:
            if path.is_file() and path.stat().st_size > 0:
                return path.resolve()
        except OSError:
            continue
    return None

def get_model_catalog() -> list[ModelStatus]:
    """Inspect local caches only. This function never contacts the network."""
    items: list[ModelStatus] = []
    inventory_files = _scan_inventory_files()

    demucs_specs = [
        ("demucs:htdemucs_ft", "HT-Demucs FT", "Vier-Spur-Qualität", ("htdemucs-ft", "htdemucs_ft")),
        ("demucs:htdemucs_6s", "HT-Demucs 6s", "Piano- und Gitarren-Stems", ("htdemucs-6s", "htdemucs_6s")),
        ("demucs:htdemucs", "HT-Demucs", "Vier-Spur-Alternative", ("htdemucs-onnx", "htdemucs.onnx")),
    ]
    for model_id, name, purpose, patterns in demucs_specs:
        files = _matching_files(inventory_files, patterns, (".onnx",))
        size = _file_size(files)
        locations = tuple(sorted({str(p.parent) for p in files}))
        items.append(ModelStatus(model_id, name, purpose,
                                 "Installiert" if size else "Nicht installiert",
                                 size, _size_label(size), locations,
                                 "Demucs-Modellgewichte; lokal nutzbar."))

    # Independent PyTorch fallback checkpoints, kept separate from the ONNX cache.
    try:
        import yaml
        from demucs.pretrained import REMOTE_ROOT, _parse_remote_files
        torch_checkpoints = user_model_root() / "Demucs" / "PyTorch" / "torch-hub" / "checkpoints"
        remote_files = _parse_remote_files(Path(REMOTE_ROOT) / "files.txt")
        for model_name in ("htdemucs_ft", "htdemucs_6s", "htdemucs"):
            bag_path = Path(REMOTE_ROOT) / f"{model_name}.yaml"
            signatures = list((yaml.safe_load(bag_path.read_text(encoding="utf-8")) or {}).get("models", []))
            expected = [torch_checkpoints / remote_files[sig].rsplit("/", 1)[-1]
                        for sig in signatures if sig in remote_files]
            installed = bool(expected) and all(path.is_file() for path in expected)
            files = [path for path in expected if path.is_file()]
            size = _file_size(files)
            items.append(ModelStatus(
                f"demucs-torch:{model_name}", f"Demucs PyTorch {model_name}",
                "Unabhängige CPU-Engine als ONNX-Ausweichweg",
                "Installiert" if installed else "Nicht installiert", size, _size_label(size),
                tuple(str(path.parent) for path in files),
                "Offizielle Demucs-Checkpoint-Dateien; CPU-Ausführung, hash-geprüfter Download."
            ))
    except Exception as exc:
        items.append(ModelStatus(
            "demucs-torch:htdemucs_ft", "Demucs PyTorch CPU-Fallback",
            "Unabhängige CPU-Engine als ONNX-Ausweichweg",
            f"Statusprüfung fehlgeschlagen: {type(exc).__name__}", 0, "—", (),
            "PyTorch-Demucs-Modellstatus konnte nicht lokal ermittelt werden."
        ))

    for model_name in ("large-v3-turbo", "large-v3", "medium"):
        weight_files = _matching_files(
            inventory_files, ("faster-whisper",), (".bin", ".safetensors")
        )
        files = [p for p in weight_files if _whisper_path_matches(p, model_name)]
        canonical_whisper = user_model_root() / "Whisper" / {
            "large-v3-turbo": "Large-v3-Turbo", "large-v3": "Large-v3", "medium": "Medium"
        }[model_name]
        if canonical_whisper.is_dir():
            files.extend(
                p for p in canonical_whisper.rglob("*")
                if p.is_file() and p.suffix.casefold() in {".bin", ".safetensors"}
            )
        registered_whisper = get_registered_model_path(
            f"whisper_{model_name.replace('-', '_')}", user_model_root()
        )
        if registered_whisper is not None:
            registered_files = ([registered_whisper] if registered_whisper.is_file() else
                                [p for p in registered_whisper.rglob("*") if p.is_file()])
            files.extend(
                p for p in registered_files
                if p.suffix.casefold() in {".bin", ".safetensors"}
                and _whisper_path_matches(p, model_name)
            )
        size = _file_size(files)
        locations = tuple(sorted({str(p.parent) for p in files}))
        items.append(ModelStatus(f"whisper:{model_name}", f"Whisper {model_name}",
                                 "Lokale Sprachtranskription",
                                 "Installiert" if size else "Nicht installiert",
                                 size, _size_label(size), locations,
                                 "Lokal gespeicherte faster-whisper-Modellgewichte."))

    # faster-whisper's wheel normally bundles Silero's ONNX VAD asset.
    # MusicRipper excludes that file from the application/installer and manages
    # a pinned, independently licensed copy in the user's model library.
    from core.silero_vad_manager import SILERO_VAD_VERSION, inspect_silero_vad_model
    silero_ready, silero_size, silero_detail, silero_path = inspect_silero_vad_model(user_model_root())
    items.append(ModelStatus(
        "silero-vad-v6", f"Silero VAD {SILERO_VAD_VERSION}",
        "Spracherkennung innerhalb der Whisper-Transkription",
        "Installiert" if silero_ready else silero_detail,
        silero_size, _size_label(silero_size),
        (str(silero_path.parent),) if silero_path.is_file() else (),
        "Separates Silero-VAD-Modell · MIT-Lizenz · wird nur nach ausdrücklicher Download-Zustimmung geladen; SHA-256-geprüft.",
        integrated=True,
    ))

    qwen_specs = [
        ("qwen3-asr:0.6b", "Qwen3-ASR 0.6B", "Alternative Transkriptions-KI", "Qwen3-ASR-0.6B"),
        ("qwen3-asr:1.7b", "Qwen3-ASR 1.7B", "Alternative Transkriptions-KI · größeres Modell", "Qwen3-ASR-1.7B"),
    ]
    qwen_root = user_model_root() / "Transcription" / "Qwen3-ASR" / "huggingface" / "hub"
    for model_id, name, purpose, repo_suffix in qwen_specs:
        model_folder = qwen_root.parent / model_id.replace(":", "-")
        files = [p for p in inventory_files if repo_suffix.casefold() in str(p).casefold()
                 and p.suffix.casefold() in {".safetensors", ".bin", ".pt", ".pth"}]
        if model_folder.exists():
            files.extend(p for p in model_folder.rglob("*") if p.is_file()
                        and p.suffix.casefold() in {".safetensors", ".bin", ".pt", ".pth"})
        size = _file_size(files)
        locations = tuple(sorted({str(p.parent) for p in files}))
        qwen_package_ready = importlib.util.find_spec("qwen_asr") is not None
        status = ("Installiert" if size and qwen_package_ready else
                  "Gewichte vorhanden · Engine fehlt" if size else "Nicht installiert")
        items.append(ModelStatus(model_id, name, purpose, status, size, _size_label(size), locations,
                                 "Qwen3-ASR-Modelle; die CPU-Engine wird separat nach Zustimmung eingerichtet."))

    # Basic Pitch's upstream Python package ships its own model file. MusicRipper
    # deliberately does not use or collect that package copy: only a separately
    # downloaded, checksum-verified model in the user's model folder counts.
    from core.model_downloads import model_download_state
    bp_ready, bp_size, bp_detail = model_download_state("basic_pitch")
    central_bp = user_model_root() / "BasicPitch" / "ONNX" / "nmp.onnx"
    bp_paths = (str(central_bp),) if central_bp.is_file() else ()
    items.append(ModelStatus(
        "basic_pitch", "Basic Pitch ONNX", "MIDI-Notenerkennung",
        "Installiert" if bp_ready else "Nicht heruntergeladen",
        bp_size, _size_label(bp_size), bp_paths,
        "Spotify Basic Pitch ONNX-Modell (Apache-2.0 auf Upstream-Ebene); separat heruntergeladen, SHA-256-geprüft und nicht im MusicRipper-Installer enthalten.",
        integrated=False,
    ))

    muscriptor_installed = importlib.util.find_spec("muscriptor") is not None
    for size_name in ("medium", "small"):
        # MuScriptor publishes separate HF repositories for each model size.
        # Only actual weight files count; config.json alone is not an installed model.
        hub_files = _matching_files(
            inventory_files,
            (f"muscriptor-{size_name}", f"muscriptor_{size_name}"),
            (".safetensors", ".bin", ".pt", ".pth"),
        )
        local_weight = find_partitur_weights(size_name)
        if local_weight is not None and all(p.resolve() != local_weight for p in hub_files):
            hub_files.append(local_weight)
        hub_size = _file_size(hub_files)
        has_weight_files = any(p.suffix.casefold() in {".safetensors", ".bin", ".pt", ".pth"}
                               and p.is_file() for p in hub_files)
        if muscriptor_installed and has_weight_files:
            muscriptor_status = "Installiert"
        elif has_weight_files:
            # The large model file is already present; only the optional runtime
            # package is missing. Do not imply that the 1.1 GB weights are absent.
            muscriptor_status = "Gewichte vorhanden – Softwarepaket fehlt"
        elif muscriptor_installed:
            muscriptor_status = "Paket installiert – Gewichte fehlen"
        else:
            muscriptor_status = "Paket und Gewichte fehlen"
        items.append(ModelStatus(f"muscriptor:{size_name}", f"MuScriptor {size_name.title()}",
                                 "Mehrstimmige Partitur",
                                 muscriptor_status,
                                 hub_size, _size_label(hub_size),
                                 tuple(sorted({str(p.parent) for p in hub_files})),
                                 "Modellgewichte CC BY-NC 4.0; Lizenzfreigabe erforderlich."))

    # The optional isolated runtime and local model caches are inspected without
    # touching the network. SonicMaster weights are never bundled with the app.
    try:
        from core.sonicmaster_manager import sonicmaster_install_status
        sonic = sonicmaster_install_status()
        sonic_size = int(sonic.get("weight_bytes", 0))
        sonic_locations = tuple(str(value) for value in (
            sonic["paths"].checkpoint_path.parent,
            sonic["paths"].hf_home,
            sonic["paths"].runtime_dir,
        ) if Path(value).exists())
        sonic_note = (
            "Lokal isolierte CPU-Inferenz; Modellgewichte werden nur nach Zustimmung heruntergeladen. "
            "SonicMaster (Apache-2.0), FLAN-T5-Large (Apache-2.0), Stable-Audio-VAE (Stability AI Community License)."
        )
        sonic_status = "Installiert" if sonic["installed"] else "Unvollständig"
        sonic_purpose = "Neuronales KI-Mastering"
        if sonic.get("missing"):
            missing_text = ", ".join(str(value) for value in sonic["missing"])
            sonic_note += " Fehlende Komponenten: " + missing_text + "."
            # The library card displays purpose under the model name. Expose the
            # concrete missing pieces there instead of showing an unexplained
            # generic "Unvollständig" status.
            sonic_purpose += " · Fehlt: " + missing_text
        items.append(ModelStatus("sonicmaster", "SonicMaster", sonic_purpose,
                                 sonic_status,
                                 sonic_size, _size_label(sonic_size), sonic_locations,
                                 sonic_note, integrated=True))
    except Exception as exc:
        items.append(ModelStatus("sonicmaster", "SonicMaster", "Neuronales KI-Mastering",
                                 f"Statusprüfung fehlgeschlagen: {type(exc).__name__}",
                                 0, "—", (),
                                 "Modellstatus konnte nicht geprüft werden.", integrated=True))

    # Optional alternative mastering engine. The catalog check is strictly local;
    # the DAMP release endpoint is contacted only after the user presses Einrichten.
    try:
        from core.damp_manager import damp_install_status
        damp = damp_install_status()
        damp_status = "Installiert" if damp["installed"] else "Nicht installiert"
        damp_size = int(damp.get("size_bytes", 0))
        damp_locations = (str(damp["root"]),) if Path(damp["root"]).exists() else ()
        items.append(ModelStatus(
            "damp_ml", "DAMP ML-Mastering",
            "KI-gestützte Parameteroptimierung · offline · CPU-intensiv",
            damp_status, damp_size, _size_label(damp_size), damp_locations,
            "DAMP mastering5: vortrainiertes ML-Soundqualitätsmodell bewertet Mastering-Kandidaten; keine generative AudiokI. Separates portables Windows-Paket · AGPL-3.0.",
            integrated=True,
        ))
    except Exception as exc:
        items.append(ModelStatus(
            "damp_ml", "DAMP ML-Mastering", "KI-gestützte Mastering-Alternative",
            f"Statusprüfung fehlgeschlagen: {type(exc).__name__}", 0, "—", (),
            "DAMP-Status konnte nicht geprüft werden. Das Modellinventar blieb lokal.", integrated=True,
        ))
    items.append(ModelStatus(
        "dsp", "DSP Mastering", "Klassisches, transparentes Mastering ohne KI-Modell",
        "Installiert", 0, "Integriert", (),
        "In MusicRipper enthalten; keine externen Modellgewichte erforderlich.", integrated=True,
    ))

    return items


def required_model_ids(tasks: list[str], *, stem_model: str,
                       whisper_model: str, score_model: str,
                       transcription_engine: str = "whisper",
                       mastering_engine: str = "sonicmaster",
                       stem_engine: str = "auto") -> list[str]:
    required: list[str] = []
    if "stems" in tasks:
        required.append(f"demucs:{stem_model}")
        if stem_engine in {"auto", "torch"}:
            required.append(f"demucs-torch:{stem_model}")
    if "midi" in tasks:
        required.extend(["demucs:htdemucs_6s", "basic_pitch"])
        if stem_engine in {"auto", "torch"}:
            required.append("demucs-torch:htdemucs_6s")
    if "score" in tasks and score_model.startswith("muscriptor"):
        required.append(f"muscriptor:{'small' if score_model.endswith('small') else 'medium'}")
    if "transcription" in tasks:
        if transcription_engine in {"qwen3-asr", "qwen", "qwen3"}:
            required.append(f"qwen3-asr:{'1.7b' if whisper_model == 'qwen3-asr-1.7b' else '0.6b'}")
        else:
            required.extend([f"whisper:{whisper_model}", "silero-vad-v6"])
    if "mastering" in tasks and mastering_engine == "sonicmaster":
        required.append("sonicmaster")
    elif "mastering" in tasks and mastering_engine == "damp_ml":
        required.append("damp_ml")
    return list(dict.fromkeys(required))


def missing_models(model_ids: list[str]) -> list[ModelStatus]:
    by_id = {item.model_id: item for item in get_model_catalog()}
    missing: list[ModelStatus] = []
    for model_id in model_ids:
        item = by_id.get(model_id)
        if item is not None and item.status != "Installiert":
            missing.append(item)
    return missing


def get_total_model_cache_bytes() -> int:
    roots = _candidate_roots()
    files: list[Path] = []
    for root in roots:
        if root.exists():
            try:
                files.extend(p for p in root.rglob("*") if p.is_file())
            except OSError:
                continue
    return _file_size(files)


def format_size(value: int) -> str:
    return _size_label(value)
