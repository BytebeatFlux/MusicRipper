from pathlib import Path

import numpy as np
import soundfile as sf

from core import stems


def test_auto_engine_uses_pytorch_cpu_when_onnx_runtime_fails(tmp_path, monkeypatch):
    source = tmp_path / "source.wav"
    sf.write(source, np.zeros((44100, 2), dtype=np.float32), 44100)
    output = tmp_path / "separated"
    cache = tmp_path / "models"

    def fail_onnx(*args, **kwargs):
        raise RuntimeError("broken ONNX SessionOptions")

    def fake_torch(source_path, dest, model, cache_root, allow_download, callback):
        dest.mkdir(parents=True, exist_ok=True)
        result = {}
        for stem in ("vocals", "drums", "bass", "other"):
            path = dest / f"{stem}.wav"
            sf.write(path, np.zeros((44100, 2), dtype=np.float32), 44100)
            result[stem] = path
        mix = dest / "instrumental_full.wav"
        sf.write(mix, np.zeros((44100, 2), dtype=np.float32), 44100)
        result["instrumental_full"] = mix
        return result

    monkeypatch.setattr(stems, "_run_onnx_demucs", fail_onnx)
    monkeypatch.setattr(stems, "_run_torch_demucs", fake_torch)
    monkeypatch.setattr(stems, "export_first_three_minutes", lambda src, dst, **kw: Path(dst).write_bytes(b"mp3"))

    result = stems.separate_song(source, output, model_cache_dir=cache, engine="auto")

    assert result.used_provider == "cpu"
    assert result.fallback_reason and "broken ONNX" in result.fallback_reason
    assert result.vocals_wav.is_file()
    assert result.instrumental_wav.is_file()
    assert result.instrumental_preview_mp3.is_file()


def test_explicit_onnx_engine_does_not_silently_switch(tmp_path, monkeypatch):
    source = tmp_path / "source.wav"
    sf.write(source, np.zeros((44100, 2), dtype=np.float32), 44100)
    monkeypatch.setattr(stems, "_run_onnx_demucs", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ONNX bad")))
    monkeypatch.setattr(stems, "_run_torch_demucs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fallback should not run")))
    try:
        stems.separate_song(source, tmp_path / "out", model_cache_dir=tmp_path / "cache", engine="onnx")
    except stems.StemSeparationError as exc:
        assert "automatischer Engine-Wechsel" in str(exc)
    else:
        raise AssertionError("Expected StemSeparationError")


def test_pytorch_engine_requires_consent_for_missing_model(tmp_path):
    import pytest

    with pytest.raises(stems.StemSeparationError, match="Download wurde nicht freigegeben"):
        stems._run_torch_demucs(
            tmp_path / "missing.wav", tmp_path / "out", "htdemucs_ft",
            tmp_path / "central-models", False, None,
        )


def test_pytorch_backend_writes_stem_outputs_without_onnx(tmp_path, monkeypatch):
    import torch
    import demucs.pretrained
    import demucs.apply
    import demucs.audio

    source = tmp_path / "audio.wav"
    sf.write(source, np.zeros((22050, 2), dtype=np.float32), 44100)
    model = type("MockDemucs", (), {"samplerate": 44100, "audio_channels": 2,
                                    "sources": ["drums", "bass", "other", "vocals"],
                                    "to": lambda self, device: self,
                                    "eval": lambda self: self})()
    monkeypatch.setattr(demucs.pretrained, "get_model", lambda name: model)
    monkeypatch.setattr(demucs.apply, "apply_model", lambda *a, **k: torch.zeros((1, 4, 2, 22050)))
    monkeypatch.setattr(demucs.audio, "convert_audio", lambda mix, *a: mix)

    result = stems._run_torch_demucs(source, tmp_path / "output", "htdemucs_ft",
                                     tmp_path / "central", True, None)
    assert set(result) == {"drums", "bass", "other", "vocals", "instrumental_full"}
    for path in result.values():
        assert path.exists() and path.stat().st_size > 0
