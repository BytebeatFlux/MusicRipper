from __future__ import annotations

import sys
import types

import numpy as np
import soundfile as sf

from core import transcription


def test_qwen_transcription_uses_local_backend_and_writes_txt_srt(tmp_path, monkeypatch):
    source = tmp_path / "audio.wav"
    sf.write(source, np.zeros((16000, 1), dtype=np.float32), 16000)
    models_root = tmp_path / "central"
    monkeypatch.setattr("core.model_paths.user_models_root", lambda: models_root)
    qwen_local = models_root / "Transcription" / "Qwen3-ASR" / "qwen3-asr-0.6b"
    qwen_local.mkdir(parents=True)
    (qwen_local / "config.json").write_text("{}", encoding="utf-8")
    (qwen_local / "tokenizer.json").write_text("{}", encoding="utf-8")
    (qwen_local / "model.safetensors").write_bytes(b"fake-model")

    class FakeTorch:
        float32 = "float32"

    class Result:
        language = "German"
        text = "Testtext aus Qwen"

    class FakeQwen:
        @classmethod
        def from_pretrained(cls, model, **kwargs):
            assert model == str(qwen_local)
            assert kwargs["device_map"] == "cpu"
            return cls()

        def transcribe(self, **kwargs):
            assert kwargs["audio"] == str(source)
            assert kwargs["language"] == "German"  # Qwen erwartet Sprachnamen, keine ISO-Codes
            return [Result()]

    monkeypatch.setitem(sys.modules, "torch", FakeTorch())
    fake_package = types.ModuleType("qwen_asr")
    fake_package.Qwen3ASRModel = FakeQwen
    monkeypatch.setitem(sys.modules, "qwen_asr", fake_package)
    transcription._QWEN_MODEL_CACHE.clear()

    txt, srt = transcription.transcribe_audio(
        source, tmp_path / "out", model_name="qwen3-asr-0.6b",
        engine="qwen3-asr", language="de", allow_model_download=True,
    )
    assert txt.read_text(encoding="utf-8").strip() == "Testtext aus Qwen"
    assert "00:00:00,000 --> 00:00:01,000" in srt.read_text(encoding="utf-8")


def test_qwen_transcription_reports_optional_package_missing(tmp_path, monkeypatch):
    source = tmp_path / "audio.wav"
    sf.write(source, np.zeros((16000, 1), dtype=np.float32), 16000)
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setitem(sys.modules, "qwen_asr", None)
    try:
        transcription.transcribe_audio(
            source, tmp_path / "out", model_name="qwen3-asr-0.6b", engine="qwen3-asr",
        )
    except transcription.TranscriptionError as exc:
        assert "qwen-asr" in str(exc)
    else:
        raise AssertionError("Expected an optional-dependency error")


def test_qwen_model_missing_reports_explicit_download_action(tmp_path, monkeypatch):
    source = tmp_path / "audio.wav"
    sf.write(source, np.zeros((16000, 1), dtype=np.float32), 16000)
    models_root = tmp_path / "central"
    monkeypatch.setattr("core.model_paths.user_models_root", lambda: models_root)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(float32="float32"))
    fake_package = types.ModuleType("qwen_asr")
    fake_package.Qwen3ASRModel = object
    monkeypatch.setitem(sys.modules, "qwen_asr", fake_package)
    try:
        transcription.transcribe_audio(source, tmp_path / "out", model_name="qwen3-asr-1.7b", engine="qwen3-asr")
    except transcription.TranscriptionError as exc:
        assert "nicht vollständig heruntergeladen" in str(exc)
        assert "Modellverwaltung" in str(exc)
    else:
        raise AssertionError("Expected a missing local model error")
