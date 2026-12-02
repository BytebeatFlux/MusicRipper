from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np
import soundfile as sf

from core import stems


def test_directml_memory_error_retries_same_model_on_cpu(tmp_path, monkeypatch):
    source = tmp_path / "source.wav"
    output = tmp_path / "stems"
    monkeypatch.delenv("MUSICRIPPER_DEMUCS_CPU_FALLBACK", raising=False)
    from core import onnx_runtime, resource_monitor
    monkeypatch.setattr(onnx_runtime, "ensure_onnxruntime", lambda: object())
    monkeypatch.setattr(
        resource_monitor, "directml_demucs_preflight",
        lambda model_name, reserve_gb=6.0: (True, "test: enough shared RAM", resource_monitor.snapshot()),
    )
    audio = np.zeros((4410, 2), dtype=np.float32)
    sf.write(source, audio, 44100)

    calls: list[tuple[str, str]] = []

    def fake_separate(input_path, destination, *, providers, **kwargs):
        calls.append((providers, kwargs["model"]))
        if providers == "dml":
            raise RuntimeError(
                "DmlFusedNode failed: 8007000E not enough memory resources"
            )

        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        result = {}
        for name in ("drums", "bass", "other", "vocals", "instrumental_full"):
            path = destination / f"{name}.wav"
            sf.write(path, audio, 44100)
            result[name] = path
        return result

    fake_demucs = types.ModuleType("demucs_onnx")
    fake_demucs.list_models = lambda: ["htdemucs_ft"]
    fake_demucs.separate = fake_separate
    monkeypatch.setitem(sys.modules, "demucs_onnx", fake_demucs)

    def fake_preview(input_path, output_path, *, max_seconds):
        Path(output_path).write_bytes(b"mock-mp3")
        return Path(output_path)

    monkeypatch.setattr(stems, "export_first_three_minutes", fake_preview)

    result = stems.separate_song(
        source,
        output,
        model_cache_dir=tmp_path / "models",
        providers="dml",
        model_name="htdemucs_ft",
    )

    assert calls == [("dml", "htdemucs_ft"), ("cpu", "htdemucs_ft")]
    assert result.model_name == "htdemucs_ft"
    assert result.vocals_wav.is_file()
    assert result.instrumental_wav.is_file()
    assert result.instrumental_preview_mp3.is_file()
