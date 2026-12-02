from pathlib import Path

from core import transcription
from core.worker_tasks import execute_task


def test_transcription_uses_extracted_audio_source_for_video_jobs(tmp_path, monkeypatch):
    video = tmp_path / "clip.mp4"
    extracted = tmp_path / "Audioquelle" / "clip_Audio.mp3"
    video.write_bytes(b"video")
    extracted.parent.mkdir()
    extracted.write_bytes(b"mp3 audio")
    captured = {}

    def fake_transcribe(source, output_dir, **kwargs):
        captured["source"] = Path(source)
        captured["output_dir"] = Path(output_dir)
        return (Path(output_dir) / "text.txt", Path(output_dir) / "text.srt")

    monkeypatch.setattr(transcription, "transcribe_audio", fake_transcribe)
    result = execute_task(
        "transcription",
        {
            "source_path": str(video),
            "audio_source_path": str(extracted),
            "wav_path": str(extracted),
            "output_dir": str(tmp_path / "transcription"),
        },
        {"whisper_model": "medium", "allow_model_download": False},
        lambda _message: None,
    )

    assert captured["source"] == extracted
    assert result["compute_device"] == "CPU · Whisper"
