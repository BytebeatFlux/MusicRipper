from __future__ import annotations

import sys
import types
from pathlib import Path


def test_whisper_uses_same_local_folder_as_catalog_download(tmp_path, monkeypatch):
    import core.model_paths
    import core.transcription as transcription

    model_folder = tmp_path / "Whisper" / "Large-v3-Turbo"
    model_folder.mkdir(parents=True)
    (model_folder / "model.bin").write_bytes(b"mock-model")
    (model_folder / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(core.model_paths, "user_models_root", lambda: tmp_path)
    monkeypatch.setattr(transcription, "_ensure_pyav_compatible", lambda: "18.1.1")
    # The VAD model is a separate, consent-gated user asset. This test isolates
    # Whisper's model-folder behavior and supplies an already-installed fixture.
    from core import silero_vad_manager
    vad_fixture = tmp_path / "Transcription" / "SileroVAD" / "silero_vad_v6.onnx"
    vad_fixture.parent.mkdir(parents=True, exist_ok=True)
    vad_fixture.write_bytes(b"mock-vad-model")
    monkeypatch.setattr(silero_vad_manager, "ensure_silero_vad_model", lambda *a, **k: vad_fixture)
    monkeypatch.setattr(silero_vad_manager, "configure_faster_whisper_vad", lambda _path: None)
    transcription._WHISPER_MODEL_CACHE.clear()
    seen = {}

    class FakeSegment:
        start = 0.0
        end = 1.0
        text = "Hallo Musik"

    class FakeInfo:
        language = "de"
        language_probability = 0.99

    class FakeWhisperModel:
        def __init__(self, model_source, **kwargs):
            seen["model_source"] = model_source
            seen["kwargs"] = kwargs

        def transcribe(self, audio, **kwargs):
            return iter([FakeSegment()]), FakeInfo()

    fake_module = types.ModuleType("faster_whisper")
    fake_module.WhisperModel = FakeWhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)

    source = tmp_path / "song.wav"
    source.write_bytes(b"mock-audio")
    output = tmp_path / "out"
    transcription.transcribe_audio(
        source, output, model_name="large-v3-turbo", engine="whisper",
        language="de", allow_model_download=False,
    )

    assert seen["model_source"] == str(model_folder)
    assert (output / "song_transkript.txt").read_text(encoding="utf-8").strip() == "Hallo Musik"
    transcription._WHISPER_MODEL_CACHE.clear()
