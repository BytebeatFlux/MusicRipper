"""Referenz-Mastering: Spektrum der Quelle nähert sich dem der Referenz an."""
import numpy as np
import pytest
import soundfile as sf
from scipy.signal import butter, sosfilt

from core import mastering
from core.mastering import MasteringError, master_audio, reference_match_curve

SR = 44100


def _noise(seconds, lowpass_hz=None, highpass_hz=None, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(SR * seconds)
    if lowpass_hz:
        x = sosfilt(butter(4, lowpass_hz, "low", fs=SR, output="sos"), x)
    if highpass_hz:
        x = sosfilt(butter(4, highpass_hz, "high", fs=SR, output="sos"), x)
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.4
    return np.stack([x, x], axis=1).astype(np.float32)


def _tilt_db(path):
    """Höhenenergie minus Tiefenenergie in dB (größer = heller)."""
    spectrum = mastering._average_spectrum_db(path)
    centers = np.asarray(mastering._REFERENCE_CENTERS)
    return float(np.mean(spectrum[centers > 4000]) - np.mean(spectrum[centers < 400]))


def test_curve_is_bounded_level_neutral_and_directed(tmp_path):
    dull, bright = tmp_path / "dull.wav", tmp_path / "bright.wav"
    sf.write(dull, _noise(8, lowpass_hz=2500), SR, subtype="PCM_24")
    sf.write(bright, _noise(8, highpass_hz=300, seed=1), SR, subtype="PCM_24")
    curve = reference_match_curve(dull, bright, strength=1.0, limit_db=3.0)
    gains = [g for _, g in curve]
    assert max(gains) <= 3.0 and min(gains) >= -3.0
    high = [g for f, g in curve if f > 4000]
    low = [g for f, g in curve if f < 200]
    assert np.mean(high) > np.mean(low) + 1.0       # Höhen anheben, Tiefen eher absenken
    weak = reference_match_curve(dull, bright, strength=0.02)   # unterhalb der Begrenzung
    assert max(abs(g) for _, g in weak) < 3.0
    assert reference_match_curve(dull, bright, strength=0.0) == [(f, 0.0) for f, _ in curve]


def test_reference_profile_moves_source_toward_reference(tmp_path):
    dull, bright = tmp_path / "dull.wav", tmp_path / "bright.wav"
    sf.write(dull, _noise(10, lowpass_hz=2500), SR, subtype="PCM_24")
    sf.write(bright, _noise(10, highpass_hz=300, seed=1), SR, subtype="PCM_24")
    result = master_audio(dull, tmp_path / "out", profile="reference", intensity=1.0,
                          reference_path=bright)
    mastered = result["wav"]
    assert _tilt_db(mastered) > _tilt_db(dull) + 1.0     # Quelle wurde heller
    assert "reference" in result["report"].read_text(encoding="utf-8")


def test_reference_profile_requires_a_reference_file(tmp_path):
    src = tmp_path / "a.wav"
    sf.write(src, _noise(4), SR, subtype="PCM_24")
    with pytest.raises(MasteringError):
        master_audio(src, tmp_path / "out", profile="reference")


def _stereo_noise(seconds, side_gain, seed=3, level=0.3):
    rng = np.random.default_rng(seed)
    mid = rng.standard_normal(SR * seconds)
    side = rng.standard_normal(SR * seconds) * side_gain
    stereo = np.stack([mid + side, mid - side], axis=1)
    return (stereo / np.max(np.abs(stereo)) * level).astype(np.float32)


def test_reference_match_takes_over_loudness_and_stereo_width(tmp_path):
    from core.mastering import _side_to_mid_ratio, analyze_reference, matched_stereo_width
    narrow, wide = tmp_path / "narrow.wav", tmp_path / "wide.wav"
    sf.write(narrow, _stereo_noise(10, 0.05, level=0.05), SR, subtype="PCM_24")   # leise + schmal
    sf.write(wide, _stereo_noise(10, 1.0, seed=4, level=0.6), SR, subtype="PCM_24")  # laut + breit
    info = analyze_reference(wide)
    assert info["lufs"] is not None and info["side_ratio"] > 0.5
    assert matched_stereo_width(_side_to_mid_ratio(narrow), info["side_ratio"]) > 1.1
    assert matched_stereo_width(None, 0.5) == 1.0 and matched_stereo_width(0.0, 0.5) == 1.0   # Mono bleibt Mono
    result = master_audio(narrow, tmp_path / "out", profile="reference", intensity=1.0, reference_path=wide,
                          reference_match_loudness=True, reference_match_width=True)
    out = analyze_reference(result["wav"])
    assert abs(out["lufs"] - max(-20.0, min(-8.0, info["lufs"]))) < 1.5       # Lautheit der Referenz erreicht
    assert out["side_ratio"] > _side_to_mid_ratio(narrow) * 1.05                # Stereobild breiter
    assert '"matched_stereo_width"' in result["report"].read_text(encoding="utf-8")
