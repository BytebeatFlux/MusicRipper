from core.mastering import assess_reference_preservation


def _metrics(**overrides):
    values = {
        "band_20_60_ratio": 0.05,
        "band_60_120_ratio": 0.08,
        "band_120_250_ratio": 0.10,
        "band_250_500_ratio": 0.11,
        "band_500_1000_ratio": 0.12,
        "band_1000_2000_ratio": 0.13,
        "band_2000_4000_ratio": 0.10,
        "band_4000_8000_ratio": 0.08,
        "band_8000_16000_ratio": 0.05,
        "stereo_correlation": 0.60,
        "crest_db": 12.0,
        "duration_seconds": 180.0,
    }
    values.update(overrides)
    return values


def test_candidate_with_major_presence_loss_and_stereo_drift_is_rejected():
    reference = _metrics()
    candidate = _metrics(
        band_1000_2000_ratio=0.13 * 0.30,
        band_2000_4000_ratio=0.10 * 0.30,
        band_4000_8000_ratio=0.08 * 0.50,
        stereo_correlation=0.34,
    )
    result = assess_reference_preservation(reference, candidate)
    assert result["passed"] is False
    assert any("1000–2000" in reason for reason in result["violations"])
    assert any("Stereo-Korrelation" in reason for reason in result["violations"])


def test_small_tonal_and_stereo_changes_are_accepted():
    reference = _metrics()
    candidate = _metrics(
        band_1000_2000_ratio=0.13 * 1.08,
        band_2000_4000_ratio=0.10 * 0.94,
        stereo_correlation=0.56,
        crest_db=12.6,
        duration_seconds=180.05,
    )
    result = assess_reference_preservation(reference, candidate)
    assert result["passed"] is True
    assert result["violations"] == []
