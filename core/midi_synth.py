
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pretty_midi
import soundfile as sf

from core.midi_tools import program_for_stem
from core.audio_io import export_first_three_minutes
from core.stems import separate_song


SAMPLE_RATE = 44100
REFERENCE_SECONDS = 180
RELEASE_SECONDS = 0.30
MAX_RENDER_SECONDS = 1800

# A phase worker handles several songs. Keep Basic Pitch's ONNX model object
# alive in that process so it is constructed once per phase, not once per stem.
_BASIC_PITCH_MODEL_CACHE: dict[str, object] = {}


class MidiSynthesisError(RuntimeError):
    pass


@dataclass(frozen=True)
class MidiResult:
    midi_path: Path
    piano_wav: Path
    piano_preview_mp3: Path
    detected_notes: int
    duration_seconds: float
    sample_rate: int


def _project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def get_basic_pitch_model() -> Path:
    """Return only the separately downloaded model from the user model library.

    No project, PyInstaller bundle, or basic-pitch package model fallback is
    permitted: model weights must remain outside the repository and installer.
    """
    from core.model_paths import user_models_root
    from core.model_downloads import model_download_state

    candidate = user_models_root() / "BasicPitch" / "ONNX" / "nmp.onnx"
    ready, _size, detail = model_download_state("basic_pitch")
    if ready and candidate.is_file():
        return candidate
    raise MidiSynthesisError(
        "Das Basic-Pitch-ONNX-Modell wurde noch nicht heruntergeladen oder die Prüfsumme ist ungültig. "
        "Bitte Basic Pitch in der Modellverwaltung auswählen und nach Zustimmung herunterladen. "
        f"Status: {detail}"
    )


def extract_midi(
    input_wav: str | Path,
    output_midi: str | Path,
    *,
    model_path: str | Path | None = None,
    onset_threshold: float = 0.5,
    frame_threshold: float = 0.3,
    minimum_note_length: float = 80,
    melodia_trick: bool = False,
    status_callback: Callable[[str], None] | None = None,
) -> tuple[Path, pretty_midi.PrettyMIDI, int]:
    """Extract polyphonic notes using the Basic Pitch ONNX backend."""

    source = Path(input_wav).expanduser().resolve()
    destination = Path(output_midi).expanduser().resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    if not 0.0 < onset_threshold <= 1.0:
        raise ValueError("onset_threshold muss zwischen 0 und 1 liegen.")

    if not 0.0 < frame_threshold <= 1.0:
        raise ValueError("frame_threshold muss zwischen 0 und 1 liegen.")

    if minimum_note_length < 0:
        raise ValueError("minimum_note_length darf nicht negativ sein.")

    if status_callback:
        status_callback("Lade Basic-Pitch-ONNX-Modell ...")

    try:
        import basic_pitch
        from basic_pitch.inference import Model, predict

        selected_model = (
            Path(model_path).expanduser().resolve()
            if model_path is not None
            else get_basic_pitch_model()
        )

        if not selected_model.is_file():
            raise FileNotFoundError(selected_model)

        model_key = str(selected_model)
        model = _BASIC_PITCH_MODEL_CACHE.get(model_key)
        if model is None:
            model = Model(model_key)
            _BASIC_PITCH_MODEL_CACHE[model_key] = model

        if status_callback:
            status_callback("Erkenne Melodie und Akkordnoten ...")

        predictions, midi_data, events = predict(
            str(source),
            model,
            onset_threshold=onset_threshold,
            frame_threshold=frame_threshold,
            minimum_note_length=minimum_note_length,
            melodia_trick=melodia_trick,
        )

        if not isinstance(midi_data, pretty_midi.PrettyMIDI):
            raise MidiSynthesisError(
                "Basic Pitch hat kein gültiges MIDI-Ergebnis geliefert."
            )

        count = sum(len(inst.notes) for inst in midi_data.instruments)

        if count == 0:
            raise MidiSynthesisError(
                "Keine MIDI-Noten erkannt. "
                "Bitte eine geeignete Instrumentalspur verwenden."
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        midi_data.write(str(destination))

        if not destination.is_file() or destination.stat().st_size == 0:
            raise MidiSynthesisError("MIDI-Datei wurde nicht gespeichert.")

        return destination, midi_data, count

    except MidiSynthesisError:
        raise
    except Exception as exc:
        raise MidiSynthesisError(
            f"Basic-Pitch-Notenerkennung fehlgeschlagen: {exc}"
        ) from exc


def _adsr(
    time_axis: np.ndarray,
    note_duration: float,
    attack: float = 0.018,
    decay: float = 0.16,
    sustain: float = 0.58,
    release: float = RELEASE_SECONDS,
) -> np.ndarray:
    """Create a smooth attack-decay-sustain-release envelope."""

    decay_end = attack + decay

    envelope = np.ones_like(time_axis)

    attack_mask = time_axis < attack
    envelope[attack_mask] = time_axis[attack_mask] / attack

    decay_mask = (time_axis >= attack) & (time_axis < decay_end)
    decay_progress = (
        time_axis[decay_mask] - attack
    ) / decay

    envelope[decay_mask] = (
        1.0 - decay_progress * (1.0 - sustain)
    )

    sustain_mask = (
        (time_axis >= decay_end)
        & (time_axis < note_duration)
    )
    envelope[sustain_mask] = sustain

    release_mask = time_axis >= note_duration
    release_start = min(1.0, note_duration / attack)

    envelope[release_mask] = (
        sustain
        * release_start
        * np.exp(
            -(time_axis[release_mask] - note_duration) / release
        )
    )

    return envelope.astype(np.float32)


def _piano_note(
    pitch: int,
    velocity: int,
    duration: float,
) -> np.ndarray:
    """Synthesize one polyphonic electric-piano-like note."""

    frequency = 440.0 * (2.0 ** ((pitch - 69) / 12.0))

    note_duration = max(0.035, duration)
    total_duration = note_duration + RELEASE_SECONDS

    samples = int(math.ceil(total_duration * SAMPLE_RATE))
    t = np.arange(samples, dtype=np.float32) / SAMPLE_RATE

    envelope = _adsr(t, note_duration)

    phase = 2.0 * np.pi * frequency * t

    # Fundamental plus soft upper harmonics.
    waveform = (
        np.sin(phase)
        + 0.30 * np.sin(2.0 * phase)
        + 0.12 * np.sin(3.0 * phase)
        + 0.045 * np.sin(4.0 * phase)
    )

    # A gentle bright attack.
    brightness = np.exp(-t * 5.0)
    waveform += 0.055 * brightness * np.sin(5.0 * phase)

    amplitude = velocity / 127.0

    audio = waveform * envelope * amplitude * 0.17

    # Equal-power stereo panning, kept close to the centre.
    pan = max(-0.18, min(0.18, ((pitch % 12) - 5.5) / 35.0))

    left_gain = np.sqrt((1.0 - pan) / 2.0)
    right_gain = np.sqrt((1.0 + pan) / 2.0)

    stereo = np.empty((samples, 2), dtype=np.float32)
    stereo[:, 0] = audio * left_gain
    stereo[:, 1] = audio * right_gain

    return stereo


def synthesize_piano(
    midi_data: pretty_midi.PrettyMIDI,
    output_wav: str | Path,
    *,
    add_reverb: bool = True,
    status_callback: Callable[[str], None] | None = None,
) -> Path:
    """Render a complete MIDI file as a fresh stereo piano WAV."""

    destination = Path(output_wav).expanduser().resolve()

    if not midi_data.instruments:
        raise MidiSynthesisError("Das MIDI enthält keine Instrumente.")

    notes = [
        note
        for instrument in midi_data.instruments
        for note in instrument.notes
    ]

    if not notes:
        raise MidiSynthesisError("Das MIDI enthält keine Noten.")

    duration = max(note.end for note in notes)

    if duration > MAX_RENDER_SECONDS:
        raise MidiSynthesisError(
            "MIDI ist länger als 30 Minuten. "
            "Bitte die Datei vor dem Rendern kürzen."
        )

    destination.parent.mkdir(parents=True, exist_ok=True)

    total_seconds = duration + RELEASE_SECONDS + 0.25
    total_samples = int(math.ceil(total_seconds * SAMPLE_RATE))

    required_mb = total_samples * 2 * 4 / (1024 ** 2)

    if status_callback:
        status_callback(
            f"Erzeuge Piano-Audio: {len(notes)} Noten, "
            f"ca. {required_mb:.1f} MB Arbeitsspeicher ..."
        )

    # Float32 stereo master buffer.
    master = np.zeros((total_samples, 2), dtype=np.float32)

    for index, note in enumerate(notes, start=1):
        if note.end <= note.start:
            continue

        note_audio = _piano_note(
            pitch=note.pitch,
            velocity=note.velocity,
            duration=note.end - note.start,
        )

        start = int(note.start * SAMPLE_RATE)
        end = min(start + len(note_audio), total_samples)

        if start < total_samples and end > start:
            master[start:end] += note_audio[:end - start]

        if status_callback and index % 100 == 0:
            status_callback(
                f"Piano-Synthese: {index}/{len(notes)} Noten ..."
            )

    if add_reverb:
        # Small room ambience with three short stereo reflections.
        wet = master.copy()

        for delay_ms, gain in (
            (83, 0.13),
            (137, 0.075),
            (211, 0.04),
        ):
            delay = int(SAMPLE_RATE * delay_ms / 1000)

            if delay < total_samples:
                wet[delay:] += (
                    master[:-delay] * gain
                )

        master = 0.88 * master + 0.12 * wet

    peak = float(np.max(np.abs(master)))

    if peak > 0:
        master *= 0.89 / peak

    if status_callback:
        status_callback("Speichere Piano-Referenz als WAV ...")

    sf.write(
        str(destination),
        master,
        SAMPLE_RATE,
        subtype="PCM_24",
        format="WAV",
    )

    if not destination.is_file() or destination.stat().st_size == 0:
        raise MidiSynthesisError("Piano-WAV wurde nicht erstellt.")

    return destination


def create_piano_reference(
    midi_path: str | Path,
    output_dir: str | Path,
    *,
    status_callback: Callable[[str], None] | None = None,
) -> tuple[Path, Path]:
    """Create full piano WAV and MP3 preview from the beginning."""

    source = Path(midi_path).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    destination.mkdir(parents=True, exist_ok=True)

    midi_data = pretty_midi.PrettyMIDI(str(source))

    piano_wav = destination / "clean_midi_piano_ref.wav"
    piano_mp3 = destination / "clean_midi_piano_ref_first_3min.mp3"

    if status_callback:
        status_callback("Lese MIDI und bereite Piano-Renderer vor ...")

    synthesize_piano(
        midi_data,
        piano_wav,
        status_callback=status_callback,
    )

    export_first_three_minutes(
        piano_wav,
        piano_mp3,
        max_seconds=REFERENCE_SECONDS,
    )

    return piano_wav, piano_mp3


def process_midi_pipeline(
    input_wav: str | Path,
    output_dir: str | Path,
    *,
    model_path: str | Path | None = None,
    stem_assisted: bool = True,
    stem_model: str = "htdemucs_6s",
    providers: str = "auto",
    precomputed_stem_dir: str | Path | None = None,
    status_callback: Callable[[str], None] | None = None,
) -> MidiResult:
    """Transcribe music, optionally separating sources before note detection.

    Stem-assisted mode runs Basic Pitch on isolated sources rather than on the
    full mix. This reduces masking between vocals, piano, guitar and bass.
    """

    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)

    midi_file = destination / "melody_chords.mid"
    midi_data = pretty_midi.PrettyMIDI(initial_tempo=120)
    note_count = 0

    if stem_assisted:
        stem_dir = destination / "_source_stems"
        if status_callback:
            status_callback(
                "Trenne Instrumente für eine genauere MIDI-Erkennung "
                "(HT-Demucs 6-Stem) ..."
            )
        if precomputed_stem_dir is not None:
            # Reuse the stems already produced by the batch Stem step. This avoids
            # a second, very expensive Demucs inference for the same song.
            existing_dir = Path(precomputed_stem_dir).expanduser().resolve()
            source_order = ("piano", "guitar", "bass", "vocals", "other")
            usable_sources = [
                (name, existing_dir / f"{name}.wav")
                for name in source_order
                if (existing_dir / f"{name}.wav").is_file()
            ]
        else:
            separation = separate_song(
                input_wav,
                stem_dir,
                model_name=stem_model,
                providers=providers,
                status_callback=status_callback,
            )
            source_order = ("piano", "guitar", "bass", "vocals", "other")
            usable_sources = [
                (name, separation.stem_files[name])
                for name in source_order
                if name in separation.stem_files
            ]

        if not usable_sources:
            raise MidiSynthesisError(
                "Die Stem-Trennung lieferte keine geeigneten Spuren für MIDI."
            )

        for stem_name, stem_audio in usable_sources:
            if status_callback:
                status_callback(
                    f"Erkenne Noten in isolierter Spur: {stem_name} ..."
                )
            temp_midi = destination / f"_work_{stem_name}.mid"
            try:
                _, stem_midi, _ = extract_midi(
                    stem_audio,
                    temp_midi,
                    model_path=model_path,
                    onset_threshold=0.55 if stem_name in {"piano", "guitar"} else 0.60,
                    frame_threshold=0.32 if stem_name in {"piano", "guitar"} else 0.36,
                    minimum_note_length=75 if stem_name == "bass" else 85,
                    status_callback=status_callback,
                )
                for instrument in stem_midi.instruments:
                    if not instrument.notes:
                        continue
                    instrument.name = f"{stem_name.title()} – Basic Pitch"
                    instrument.program = program_for_stem(stem_name)
                    midi_data.instruments.append(instrument)
                    note_count += len(instrument.notes)
            except MidiSynthesisError as exc:
                if status_callback:
                    status_callback(
                        f"Spur '{stem_name}' übersprungen: {exc}"
                    )
            finally:
                temp_midi.unlink(missing_ok=True)

        if not midi_data.instruments:
            raise MidiSynthesisError(
                "In den getrennten Spuren wurden keine MIDI-Noten erkannt. "
                "Bitte eine klarere Quelle oder die direkte MIDI-Erkennung "
                "ohne Stem-Modus verwenden."
            )

        midi_data.write(str(midi_file))
    else:
        if status_callback:
            status_callback("Starte direkte MIDI-Notenerkennung ...")
        midi_file, midi_data, note_count = extract_midi(
            input_wav,
            midi_file,
            model_path=model_path,
            status_callback=status_callback,
        )

    piano_wav, piano_mp3 = create_piano_reference(
        midi_file,
        destination,
        status_callback=status_callback,
    )

    info = sf.info(str(piano_wav))

    return MidiResult(
        midi_path=midi_file,
        piano_wav=piano_wav,
        piano_preview_mp3=piano_mp3,
        detected_notes=note_count,
        duration_seconds=float(info.duration),
        sample_rate=info.samplerate,
    )
