from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class PipelineStage:
    stage_id: str
    label: str
    task: str
    model_id: str
    description: str

    def to_dict(self) -> dict:
        return asdict(self)


def build_pipeline_plan(tasks: list[str], *, stem_model: str,
                        score_model: str = "muscriptor_medium",
                        whisper_model: str = "large-v3-turbo",
                        transcription_engine: str = "qwen3-asr",
                        mastering_engine: str = "sonicmaster",
                        reuse_stems_for_midi: bool = True) -> list[PipelineStage]:
    """Create sequential model phases. Each phase has exactly one model owner."""
    selected = set(tasks)
    stages: list[PipelineStage] = []

    if "stems" in selected:
        stages.append(PipelineStage(
            "stems", "Stem-Trennung aller Songs", "stems", f"demucs:{stem_model}",
            "Ein Demucs-Worker trennt alle Songs nacheinander und behält seine ONNX-Sessions."))

    if "midi" in selected:
        # Only reuse a requested stem job if it produces the required 6 sources.
        can_reuse_6s = ("stems" in selected and stem_model == "htdemucs_6s"
                        and bool(reuse_stems_for_midi))
        if not can_reuse_6s:
            stages.append(PipelineStage(
                "midi_stems", "Instrumentenspuren für MIDI vorbereiten", "midi_stems",
                "demucs:htdemucs_6s",
                "HT-Demucs 6s trennt Piano/Gitarre für alle Songs; danach wird dieser Worker freigegeben."))
        stages.append(PipelineStage(
            "midi", "MIDI-Notenerkennung aller Songs", "midi", "basic_pitch",
            "Basic Pitch verarbeitet die gespeicherten Stems in einem eigenen Worker."))

    if "analysis" in selected or "score" in selected:
        stages.append(PipelineStage(
            "analysis", "Musikanalyse aller Songs", "analysis", "light:analysis",
            "Tempo, Taktart, Tonart und Akkorde lokal bestimmen."))

    if "score" in selected:
        if score_model.startswith("muscriptor"):
            model_size = "small" if score_model.endswith("small") else "medium"
            stages.append(PipelineStage(
                "score", "Partitur-Erkennung aller Songs", "score_ai", f"muscriptor:{model_size}",
                "MuScriptor wird nur für die Partiturphase geladen."))
        else:
            stages.append(PipelineStage(
                "score_export", "Partiturdateien exportieren", "score_export", "light:score-export",
                "MusicXML, ABC und TXT aus der erzeugten MIDI-Datei exportieren."))

    if "mastering" in selected:
        if mastering_engine == "sonicmaster":
            stages.append(PipelineStage(
                "mastering", "Neuronales KI-Mastering aller Songs", "mastering_ai", "sonicmaster",
                "SonicMaster wird einmal lokal geladen und verarbeitet die gesamte Warteschlange nacheinander."))
        elif mastering_engine == "damp_ml":
            stages.append(PipelineStage(
                "mastering", "DAMP ML-Mastering aller Songs", "mastering_damp", "light:mastering-damp-ml",
                "DAMP sucht lokal nach passenden Mastering-Parametern. Ein vortrainiertes Soundqualitätsmodell bewertet die Kandidaten; der Vorgang ist CPU-intensiv und langsamer."))
        else:
            stages.append(PipelineStage(
                "mastering", "Transparentes DSP-Mastering aller Songs", "mastering", "light:mastering-dsp",
                "Lokale, nachvollziehbare DSP-Verarbeitung mit Zwei-Pass-Lautheitskontrolle."))

    if "transcription" in selected:
        stages.append(PipelineStage(
            "transcription", "Sprachtranskription aller Songs", "transcription",
            (f"qwen3-asr:{'1.7b' if whisper_model == 'qwen3-asr-1.7b' else '0.6b'}" if transcription_engine == "qwen3-asr" else f"whisper:{whisper_model}"),
            ("Qwen3-ASR wird einmal geladen und für die gesamte Transkriptionsphase wiederverwendet." if transcription_engine == "qwen3-asr" else "Whisper wird einmal geladen und für die gesamte Transkriptionsphase wiederverwendet.")))

    return stages
