from pathlib import Path

import pytest

from core import audio_io


def test_mp4_audio_is_extracted_locally_to_320k_mp3(tmp_path, monkeypatch):
    video = tmp_path / "demo.mp4"
    video.write_bytes(b"local mp4 fixture")
    destination = tmp_path / "output" / "Audioquelle" / "demo_Audio.mp3"
    calls = []

    def fake_run(arguments):
        calls.append(arguments)
        Path(arguments[-1]).parent.mkdir(parents=True, exist_ok=True)
        Path(arguments[-1]).write_bytes(b"valid-mp3-fixture" * 16)

    monkeypatch.setattr(audio_io, "_run_ffmpeg", fake_run)
    result = audio_io.extract_audio_to_mp3(video, destination)

    assert result == destination.resolve()
    assert result.is_file()
    args = calls[0]
    assert "-i" in args and str(video.resolve()) in args
    assert args[args.index("-map") + 1] == "0:a:0"
    assert "-vn" in args and "-sn" in args and "-dn" in args
    assert args[args.index("-c:a") + 1] == "libmp3lame"
    assert args[args.index("-b:a") + 1] == "320k"
    assert args[args.index("-ar") + 1] == "44100"


def test_mp4_without_audio_gives_clear_error_and_removes_partial_file(tmp_path, monkeypatch):
    video = tmp_path / "silent.mp4"
    video.write_bytes(b"video")
    destination = tmp_path / "silent_Audio.mp3"

    def fake_run(_arguments):
        raise audio_io.AudioToolError("Stream map '0:a:0' matches no streams")

    monkeypatch.setattr(audio_io, "_run_ffmpeg", fake_run)
    with pytest.raises(audio_io.AudioToolError, match="enthält keine lesbare Audiospur"):
        audio_io.extract_audio_to_mp3(video, destination)
    assert not destination.exists()


def test_mp4_extraction_rejects_unsupported_video_extension(tmp_path):
    source = tmp_path / "audio.wav"
    source.write_bytes(b"audio")
    with pytest.raises(ValueError, match="Keine unterstützte Videodatei"):
        audio_io.extract_audio_to_mp3(source, tmp_path / "output.mp3")
