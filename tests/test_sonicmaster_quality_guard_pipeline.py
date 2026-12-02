import json
from pathlib import Path

import numpy as np
import soundfile as sf

from core import sonicmaster_pipeline


def test_sonicmaster_candidate_with_major_drift_falls_back_to_source(tmp_path, monkeypatch):
    sr = 44100
    t = np.arange(sr * 6, dtype=np.float32) / sr
    left = (
        0.20 * np.sin(2 * np.pi * 100 * t)
        + 0.12 * np.sin(2 * np.pi * 450 * t)
        + 0.16 * np.sin(2 * np.pi * 1500 * t)
        + 0.12 * np.sin(2 * np.pi * 3000 * t)
        + 0.06 * np.sin(2 * np.pi * 6500 * t)
    )
    right = (
        0.20 * np.sin(2 * np.pi * 100 * t + 0.08)
        + 0.12 * np.sin(2 * np.pi * 450 * t + 0.18)
        + 0.16 * np.sin(2 * np.pi * 1500 * t + 0.25)
        + 0.12 * np.sin(2 * np.pi * 3000 * t + 0.35)
        + 0.06 * np.sin(2 * np.pi * 6500 * t + 0.50)
    )
    source = tmp_path / "source.wav"
    sf.write(source, np.column_stack([left, right]), sr, subtype="PCM_24")

    # Simulate an AI candidate that suppresses the important presence/treble range
    # and collapses the stereo image, the same kind of degradation seen in testing.
    degraded = tmp_path / "degraded.wav"
    low_left = 0.20 * np.sin(2 * np.pi * 100 * t) + 0.12 * np.sin(2 * np.pi * 450 * t)
    low_right = 0.20 * np.sin(2 * np.pi * 100 * t) + 0.12 * np.sin(2 * np.pi * 450 * t)
    sf.write(degraded, np.column_stack([low_left, low_right]), sr, subtype="PCM_24")

    class FakeProcess:
        @staticmethod
        def poll():
            return None

    class FakeClient:
        process = FakeProcess()

        def process_audio(self, _source, output, **_kwargs):
            Path(output).parent.mkdir(parents=True, exist_ok=True)
            Path(output).write_bytes(degraded.read_bytes())
            return {"device": "cpu", "chunks": 1}

    monkeypatch.setattr(sonicmaster_pipeline, "_CLIENT", FakeClient())
    captured = {}

    def fake_master_audio(input_audio, output_dir, **kwargs):
        captured["input"] = Path(input_audio)
        captured["kwargs"] = kwargs
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        report = out / "master_report.json"
        report.write_text(json.dumps({"note": "placeholder"}), encoding="utf-8")
        wav, mp3, preview = out / "master.wav", out / "master.mp3", out / "preview.mp3"
        wav.write_bytes(b"wav")
        mp3.write_bytes(b"mp3")
        preview.write_bytes(b"preview")
        return {"wav": wav, "mp3": mp3, "preview": preview, "report": report}

    monkeypatch.setattr("core.mastering.master_audio", fake_master_audio)
    result = sonicmaster_pipeline.run_sonicmaster_mastering(
        source, tmp_path / "out", profile="auto", intensity=0.3,
        quality_guard=True, keep_ai_candidate=False,
    )

    assert captured["input"] == source
    assert result["ai_quality_check"]["passed"] is False
    assert result["ai_quality_check"]["action"] == "source_fallback"
    report = json.loads(Path(result["report"]).read_text(encoding="utf-8"))
    assert "rejected by quality guard" in report["mastering_engine"]
    assert report["ai_candidate_saved_to"] is None
