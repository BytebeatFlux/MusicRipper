from __future__ import annotations

import os
from pathlib import Path
from typing import Callable


class TranscriptionError(RuntimeError):
    """Raised when speech transcription fails."""


def _ensure_pyav_compatible() -> str:
    """Reject PyAV 19+, which is incompatible with faster-whisper 1.2.1."""
    try:
        import av
    except ImportError as exc:
        raise TranscriptionError(
            "PyAV fehlt. Bitte MusicRipper-Abhängigkeiten aktualisieren (uv sync)."
        ) from exc

    version = str(getattr(av, "__version__", "0.0.0"))
    try:
        major = int(version.split(".", 1)[0])
    except (TypeError, ValueError):
        major = 0
    if major >= 19:
        raise TranscriptionError(
            f"Inkompatible PyAV-Version {version}: faster-whisper 1.2.1 benötigt PyAV kleiner 19. "
            "Bitte im MusicRipper-Projektordner 'uv sync' ausführen. "
            "Dadurch wird eine kompatible PyAV-Version installiert; deine Modelle und Audiodateien bleiben erhalten."
        )
    return version


# Qwen3-ASR erwartet ausgeschriebene englische Sprachnamen, keine ISO-Codes.
QWEN_LANGUAGE_NAMES = {
    "de": "German", "en": "English", "fr": "French", "es": "Spanish", "it": "Italian",
    "pt": "Portuguese", "nl": "Dutch", "sv": "Swedish", "da": "Danish", "fi": "Finnish",
    "pl": "Polish", "cs": "Czech", "ru": "Russian", "tr": "Turkish", "ja": "Japanese",
    "ko": "Korean", "zh": "Chinese", "ar": "Arabic", "hi": "Hindi", "el": "Greek",
    "hu": "Hungarian", "ro": "Romanian", "id": "Indonesian", "vi": "Vietnamese", "th": "Thai",
}


def qwen_language_name(language: str | None) -> str | None:
    """Übersetze einen UI-Sprachcode ('de') in den von Qwen3-ASR erwarteten Namen ('German')."""
    if language in (None, "", "auto"):
        return None
    code = str(language).strip()
    return QWEN_LANGUAGE_NAMES.get(code.lower(), code if len(code) > 3 else None)


def format_lrc_timestamp(seconds: float) -> str:
    centis = max(0, int(round(seconds * 100)))
    minutes, centis = divmod(centis, 6000)
    return f"[{minutes:02d}:{centis // 100:02d}.{centis % 100:02d}]"


def build_srt_and_lrc(segments, stamp) -> tuple[list[str], list[str], list[str]]:
    """Baue TXT-Zeilen, lückenlos nummerierte SRT-Blöcke und LRC-Zeilen aus (start, end, text)."""
    txt_lines: list[str] = []
    srt_blocks: list[str] = []
    lrc_lines: list[str] = []
    for start, end, text in segments:
        text = (text or "").strip()
        if not text:
            continue
        txt_lines.append(text)
        srt_blocks.append(f"{len(srt_blocks) + 1}\n{stamp(start)} --> {stamp(end)}\n{text}")
        lrc_lines.append(f"{format_lrc_timestamp(start)}{text}")
    return txt_lines, srt_blocks, lrc_lines


# faster-whisper model instances are cached inside one persistent phase worker.
_WHISPER_MODEL_CACHE: dict[tuple[str, str, str], object] = {}
_QWEN_MODEL_CACHE: dict[tuple[str, str], object] = {}


def _transcribe_qwen(source: Path, model_name: str, allow_download: bool, language: str | None,
                     status_callback: Callable[[str], None] | None):
    """Optional Qwen3-ASR path; uses CPU and central HF cache by default."""
    try:
        import torch
        from qwen_asr import Qwen3ASRModel
    except Exception as exc:
        raise TranscriptionError(
            "Qwen3-ASR ist noch nicht eingerichtet. Die optionale Python-Abhängigkeit "
            "'qwen-asr' und PyTorch müssen installiert werden. Whisper bleibt verfügbar."
        ) from exc

    from core.model_paths import user_models_root
    model_ids = {
        "qwen3-asr-0.6b": "Qwen/Qwen3-ASR-0.6B",
        "qwen3-asr-1.7b": "Qwen/Qwen3-ASR-1.7B",
    }
    model_id = model_ids.get(model_name, model_name)
    models_root = user_models_root()
    qwen_root = models_root / "Transcription" / "Qwen3-ASR"
    qwen_root.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(qwen_root / "huggingface")
    os.environ["HF_HUB_CACHE"] = str(qwen_root / "huggingface" / "hub")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"
    if not allow_download:
        os.environ["HF_HUB_OFFLINE"] = "1"
    else:
        os.environ.pop("HF_HUB_OFFLINE", None)

    local_model = qwen_root / model_name
    model_files = list(local_model.rglob("*.safetensors")) + list(local_model.rglob("*.bin")) if local_model.is_dir() else []
    complete = bool(model_files and (local_model / "config.json").is_file() and
                    any((local_model / n).is_file() for n in ("tokenizer.json", "vocab.json", "merges.txt")))
    if not complete and not allow_download:
        raise TranscriptionError(
            f"Qwen3-ASR {model_name} ist nicht vollständig heruntergeladen. "
            "Öffne Transkription → Modellverwaltung und lade das gewählte Modell herunter."
        )
    if not complete and allow_download:
        if status_callback:
            status_callback(f"Qwen-Modell {model_name} fehlt lokal; lade es in die verwaltete Modellablage ...")
        from core.model_downloads import download_catalog_model
        catalog_id = "qwen3-asr:1.7b" if model_name == "qwen3-asr-1.7b" else "qwen3-asr:0.6b"
        download_catalog_model(catalog_id, status_callback=status_callback)
        model_files = list(local_model.rglob("*.safetensors")) + list(local_model.rglob("*.bin"))
        complete = bool(model_files and (local_model / "config.json").is_file() and
                        any((local_model / n).is_file() for n in ("tokenizer.json", "vocab.json", "merges.txt")))
        if not complete:
            raise TranscriptionError(f"Qwen-Modell {model_name} blieb nach Download unvollständig.")
    model_source = str(local_model) if complete else model_id
    key = (model_source, "cpu")
    model = _QWEN_MODEL_CACHE.get(key)
    if model is None:
        if status_callback:
            status_callback(f"Lade Qwen3-ASR {model_name} (CPU, lokales Modell/Download) ...")
        model = Qwen3ASRModel.from_pretrained(
            model_source, device_map="cpu", dtype=torch.float32,
            max_inference_batch_size=1, max_new_tokens=2048,
        )
        _QWEN_MODEL_CACHE[key] = model
    if status_callback:
        status_callback("Qwen3-ASR transkribiert Audio ...")
    forced_language = qwen_language_name(language)
    try:
        outputs = model.transcribe(audio=str(source), language=forced_language)
    except ValueError as exc:
        if forced_language is None:
            raise
        # Falls die installierte qwen-asr-Version den Sprachnamen nicht kennt: automatische Erkennung.
        if status_callback:
            status_callback(f"Qwen3-ASR kennt '{forced_language}' nicht ({exc}); verwende automatische Spracherkennung.")
        outputs = model.transcribe(audio=str(source), language=None)
    if not outputs:
        text = ""
        detected_language = "unbekannt"
    else:
        text = str(getattr(outputs[0], "text", "") or "").strip()
        detected_language = str(getattr(outputs[0], "language", "unbekannt") or "unbekannt")
    return text, detected_language


def transcribe_audio(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    model_name: str = "large-v3-turbo",
    engine: str = "whisper",
    language: str | None = None,
    allow_model_download: bool = False,
    status_callback: Callable[[str], None] | None = None,
) -> tuple[Path, Path]:
    """Transcribe locally with Whisper or optional Qwen3-ASR and write TXT/SRT."""
    source = Path(input_path).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.mkdir(parents=True, exist_ok=True)

    engine = (engine or "whisper").strip().lower()
    if engine in {"qwen", "qwen3", "qwen3-asr"}:
        qwen_text, qwen_language = _transcribe_qwen(
            source, model_name, allow_model_download, language, status_callback
        )
        txt_path = destination / f"{source.stem}_transkript.txt"
        srt_path = destination / f"{source.stem}_transkript.srt"
        txt_path.write_text(qwen_text + ("\n" if qwen_text else ""), encoding="utf-8")
        # Qwen timestamps require a separate forced-aligner model. Until selected,
        # keep SRT valid with one full-file caption rather than inventing timings.
        try:
            duration = float(__import__("soundfile").info(str(source)).duration)
        except Exception:
            duration = 0.0
        def qstamp(value: float) -> str:
            ms = max(0, int(round(value * 1000)))
            hours, ms = divmod(ms, 3_600_000)
            minutes, ms = divmod(ms, 60_000)
            secs, millis = divmod(ms, 1000)
            return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
        srt_text = f"1\n{qstamp(0)} --> {qstamp(duration)}\n{qwen_text}\n" if qwen_text else ""
        srt_path.write_text(srt_text, encoding="utf-8")
        if status_callback:
            status_callback(f"Qwen3-ASR erkannte Sprache: {qwen_language}. SRT hat derzeit einen Gesamtclip-Zeitblock.")
        return txt_path, srt_path

    if engine != "whisper":
        raise TranscriptionError(f"Unbekannte Transkriptionsengine: {engine}")

    try:
        pyav_version = _ensure_pyav_compatible()
        from faster_whisper import WhisperModel
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError(
            "faster-whisper ist nicht installiert. Bitte Abhängigkeiten aktualisieren."
        ) from exc

    # Keep each Whisper size in its own writable folder in the central library.
    from core.model_paths import get_registered_model_path, user_models_root
    from core.silero_vad_manager import configure_faster_whisper_vad, ensure_silero_vad_model
    models_root = user_models_root()
    # faster-whisper ships the Silero VAD ONNX file inside its wheel. MusicRipper
    # excludes that file from PyInstaller and obtains it separately only after
    # the user's model-download consent. Redirect faster-whisper to that user path.
    silero_vad_model = ensure_silero_vad_model(
        models_root, allow_download=allow_model_download, status_callback=status_callback
    )
    configure_faster_whisper_vad(silero_vad_model)
    whisper_folder = {
        "medium": "Medium",
        "large-v3": "Large-v3",
        "large-v3-turbo": "Large-v3-Turbo",
    }.get(model_name, model_name.replace("/", "_"))
    model_root = models_root / "Whisper" / whisper_folder
    model_root.mkdir(parents=True, exist_ok=True)
    registered_model = get_registered_model_path(
        f"whisper_{model_name.replace('-', '_')}", models_root
    )
    # The model catalogue downloads directly into this canonical folder.
    # Do not append a second model-name directory: that made a completed local
    # download invisible to the inference loader and triggered a fresh HF fetch.
    local_whisper = model_root
    local_complete = local_whisper.is_dir() and (local_whisper / "model.bin").is_file() and (local_whisper / "config.json").is_file()
    if not local_complete and allow_model_download:
        if status_callback:
            status_callback(f"Whisper {model_name} fehlt lokal; lade es in die verwaltete Modellablage ...")
        from core.model_downloads import download_catalog_model
        download_catalog_model(f"whisper:{model_name}", status_callback=status_callback)
        local_complete = local_whisper.is_dir() and (local_whisper / "model.bin").is_file() and (local_whisper / "config.json").is_file()
    if local_complete:
        model_source = str(local_whisper)
    else:
        model_source = str(registered_model) if registered_model is not None else model_name
    if not allow_model_download and model_source == model_name:
        # Faster-whisper will try to reach HF unless explicitly offline. Keep the
        # user's setting respected and report an explicit model-download action.
        os.environ["HF_HUB_OFFLINE"] = "1"
    if status_callback:
        status_callback(
            f"Lade Whisper-Modell '{model_name}' · PyAV {pyav_version} "
            "(beim ersten Start ggf. Download) ..."
        )

    cache_key = (model_source, "cpu", "int8")
    model = _WHISPER_MODEL_CACHE.get(cache_key)
    try:
        if model is None:
            if not allow_model_download:
                # faster-whisper/HF Hub obeys HF_HUB_OFFLINE set by the worker.
                os.environ["HF_HUB_OFFLINE"] = "1"
            model = WhisperModel(
                model_source,
                device="cpu",
                compute_type="int8",
                download_root=str(model_root),
            )
            _WHISPER_MODEL_CACHE[cache_key] = model
        segments_iter, info = model.transcribe(
            str(source), language=language, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 1200, "speech_pad_ms": 400},
            beam_size=5, word_timestamps=False,
            # Verhindert Endlosschleifen/Wiederholungs-Halluzinationen bei Gesang.
            condition_on_previous_text=False,
        )
        segments = list(segments_iter)
    except Exception as exc:
        raise TranscriptionError(f"Transkription fehlgeschlagen: {exc}") from exc

    txt_path = destination / f"{source.stem}_transkript.txt"
    srt_path = destination / f"{source.stem}_transkript.srt"

    def stamp(seconds: float) -> str:
        ms = max(0, int(round(seconds * 1000)))
        hours, ms = divmod(ms, 3_600_000)
        minutes, ms = divmod(ms, 60_000)
        secs, millis = divmod(ms, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    txt_lines, srt_blocks, lrc_lines = build_srt_and_lrc(
        ((seg.start, seg.end, seg.text) for seg in segments), stamp
    )
    if status_callback:
        status_callback(f"Transkribiere ... {len(txt_lines)} Textsegmente verarbeitet")
    lrc_path = destination / f"{source.stem}_transkript.lrc"

    txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
    srt_path.write_text("\n\n".join(srt_blocks) + ("\n" if srt_blocks else ""), encoding="utf-8")
    # LRC (zeitgestempelte Liedtext-Datei) – für Karaoke-/Mediaplayer
    lrc_path.write_text("\n".join(lrc_lines) + ("\n" if lrc_lines else ""), encoding="utf-8")
    if status_callback:
        status_callback(f"Erkanntes Sprachmodell: {info.language} ({info.language_probability:.0%})")
    return txt_path, srt_path
