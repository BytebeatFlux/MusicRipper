import numpy as np
import soundfile as sf

from core.export_formats import convert_audio_file, convert_stem_folder


def _wav(path):
    t = np.arange(44100) / 44100
    sf.write(path, np.stack([np.sin(2 * np.pi * 440 * t) * 0.3] * 2, axis=1).astype("float32"), 44100, subtype="PCM_24")


def test_convert_stem_folder_to_flac_and_mp3(tmp_path):
    for name in ("vocals", "drums"):
        _wav(tmp_path / f"{name}.wav")
    done = convert_stem_folder(tmp_path, "flac")
    assert sorted(p.name for p in done) == ["drums.flac", "vocals.flac"]
    assert not list(tmp_path.glob("*.wav"))              # WAV-Quellen wurden ersetzt
    _wav(tmp_path / "x.wav")
    mp3 = convert_audio_file(tmp_path / "x.wav", "mp3", remove_source=False)
    assert mp3.suffix == ".mp3" and mp3.stat().st_size > 1000 and (tmp_path / "x.wav").exists()
    assert convert_stem_folder(tmp_path, "wav") == []


def test_unknown_format_is_rejected(tmp_path):
    import pytest
    _wav(tmp_path / "a.wav")
    with pytest.raises(ValueError):
        convert_audio_file(tmp_path / "a.wav", "ogg2")
