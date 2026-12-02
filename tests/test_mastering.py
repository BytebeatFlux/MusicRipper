import json

import numpy as np
import soundfile as sf

from core.mastering import _filters, _mix_metrics, master_audio


def test_spectral_analysis_uses_correct_frequency_axis(tmp_path):
    sample_rate = 44100
    time = np.arange(sample_rate * 4, dtype=np.float32) / sample_rate
    tone = 0.2 * np.sin(2 * np.pi * 8000 * time)
    source = tmp_path / "high_tone.wav"
    sf.write(source, np.column_stack((tone, tone)), sample_rate, subtype="PCM_24")

    metrics = _mix_metrics(source)
    assert metrics["high_band_ratio"] > 0.95
    assert metrics["low_band_ratio"] < 0.01


def test_auto_profile_is_conservative_and_preserves_dynamics():
    # Tonal proportions measured on the user's reference mix: substantial bass,
    # moderate high-frequency share. The old decimation bug falsely boosted bass
    # and cut treble; these corrected values must not trigger those corrections.
    metrics = {
        "peak_dbfs": 3.4,
        "rms_dbfs": -14.8,
        "crest_db": 18.2,
        "low_band_ratio": 0.707,
        "high_band_ratio": 0.065,
    }
    filters, notes = _filters("auto", 0.5, metrics)
    assert not any(item.startswith("bass=") for item in filters)
    assert not any(item.startswith("treble=") for item in filters)
    assert not any(item.startswith("acompressor=") for item in filters)
    assert any("Dynamik erhalten" in note for note in notes)


def test_manual_mastering_controls_are_applied():
    metrics = {
        "peak_dbfs": -2.0,
        "rms_dbfs": -18.0,
        "crest_db": 16.0,
        "low_band_ratio": 0.4,
        "high_band_ratio": 0.08,
    }
    filters, _ = _filters(
        "neutral", 0.5, metrics,
        bass_db=1.0, low_mid_db=-0.5, presence_db=0.8, air_db=0.4,
        stereo_width=1.1, dynamics_mode="preserve",
    )
    assert any(item.startswith("bass=") for item in filters)
    assert any(item.startswith("equalizer=f=220") for item in filters)
    assert any(item.startswith("equalizer=f=3200") for item in filters)
    assert any(item.startswith("treble=") for item in filters)
    assert any(item.startswith("extrastereo=") for item in filters)


def test_mastering_writes_full_wav_mp3_preview_and_report(tmp_path):
    sample_rate = 44100
    time = np.arange(sample_rate * 4, dtype=np.float32) / sample_rate
    signal = 0.18 * np.sin(2 * np.pi * 110 * time) + 0.08 * np.sin(2 * np.pi * 1200 * time)
    stereo = np.column_stack((signal, signal)).astype(np.float32)
    source = tmp_path / "source.wav"
    sf.write(source, stereo, sample_rate, subtype="PCM_24")

    outputs = master_audio(
        source, tmp_path / "master", profile="neutral", intensity=0.5,
        target_lufs=-14.0, true_peak_db=-1.5, mp3_bitrate="320k",
    )
    assert outputs["wav"].is_file()
    assert outputs["mp3"].is_file()
    assert outputs["preview"].is_file()
    assert outputs["report"].is_file()
    assert sf.info(source).frames == sf.info(outputs["wav"]).frames
    assert abs(sf.info(outputs["mp3"]).duration - sf.info(source).duration) < 0.1
    report = json.loads(outputs["report"].read_text(encoding="utf-8"))
    assert report["target_lufs"] == -14.0
    assert report["true_peak_target_dbtp"] == -1.5
    assert "noch kein neuronales KI-Mastering" in report["note"]
    assert source.read_bytes() != b""
