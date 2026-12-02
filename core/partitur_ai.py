from __future__ import annotations

import os
from pathlib import Path
from typing import Callable


class PartiturAIError(RuntimeError):
    """Raised when the optional multi-instrument score model cannot run."""


_MUSCRIPTOR_MODEL_CACHE: dict[tuple[str, str], object] = {}


def transcribe_to_midi(
    input_audio: str | Path,
    output_midi: str | Path,
    *,
    model_size: str = "medium",
    status_callback: Callable[[str], None] | None = None,
) -> Path:
    """Run MuScriptor on CPU and save the resulting multi-instrument MIDI.

    MuScriptor is optional because its PyTorch stack and model weights are
    substantial. MusicRipper installs the package and downloads the weights
    through its GUI setup flow after user confirmation. Inference then uses
    the local application model directory and does not download weights.
    """
    source = Path(input_audio).expanduser().resolve()
    destination = Path(output_midi).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Audiodatei nicht gefunden: {source}")
    if model_size not in {"small", "medium"}:
        raise ValueError("MuScriptor unterstützt hier nur 'small' oder 'medium'.")

    if status_callback:
        status_callback(f"Lade MuScriptor {model_size} auf CPU ...")
    try:
        import torch
        from muscriptor import TranscriptionModel
        from core.model_manager import find_partitur_weights
    except ImportError as exc:
        raise PartiturAIError(
            "Das MuScriptor-Modul ist noch nicht eingerichtet. Öffne den Partitur-Bereich "
            "und wähle 'Jetzt einrichten'. MusicRipper übernimmt die lokale Installation."
        ) from exc

    try:
        weights = find_partitur_weights(model_size)
        if weights is None:
            raise PartiturAIError(
                f"MuScriptor {model_size} ist nicht lokal vorhanden. Bitte die Einrichtung "
                "im Partitur-Bereich starten und den Modell-Download bestätigen."
            )
        # Avoid CPU thread oversubscription on mid-range mobile CPUs. This
        # affects throughput only, not the selected model or output precision.
        torch.set_num_threads(max(1, min(os.cpu_count() or 8, 12)))
        cache_key = (model_size, "cpu")
        model = _MUSCRIPTOR_MODEL_CACHE.get(cache_key)
        if model is None:
            model = TranscriptionModel.load_model(weights_path=str(weights), device="cpu")
            _MUSCRIPTOR_MODEL_CACHE[cache_key] = model
        if status_callback:
            status_callback(
                f"Erkenne mehrstimmige Instrumente mit MuScriptor {model_size} (CPU, hohe Qualität) ..."
            )
        midi_bytes, _beat_grid = model.transcribe_and_postprocess(
            str(source), detect_tempo="best-effort"
        )
        if not midi_bytes:
            raise PartiturAIError("MuScriptor hat keine MIDI-Daten zurückgegeben.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(midi_bytes)
        if destination.stat().st_size == 0:
            raise PartiturAIError("Die erzeugte MuScriptor-MIDI-Datei ist leer.")
        if status_callback:
            status_callback("MuScriptor-Transkription abgeschlossen.")
        return destination
    except PartiturAIError:
        raise
    except Exception as exc:
        text = str(exc)
        lowered = text.lower()
        if any(token in lowered for token in ("401", "403", "gated", "access", "token", "unauthorized")):
            hint = (
                " Öffne in MusicRipper den Partitur-Bereich und starte 'KI-Partitur einrichten'. "
                "Dort kannst du die Modellfreigabe öffnen und den Hugging-Face-Zugang hinterlegen."
            )
        else:
            hint = " Prüfe Internetverbindung und den lokalen Modellstatus im KI-Modellmanager."
        raise PartiturAIError(f"MuScriptor konnte die Partitur nicht erstellen: {text}.{hint}") from exc
