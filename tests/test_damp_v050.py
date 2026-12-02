from pathlib import Path
import zipfile

from core import damp_manager
from core.pipeline_planner import build_pipeline_plan
from core.partitur_setup import installed_fallback_after_access_denied


def test_damp_status_requires_real_ml_cache_payload(tmp_path, monkeypatch):
    root = tmp_path / "models" / "Mastering" / "DAMP"
    paths = {
        "root": root,
        "executable": root / "bin" / "damp.exe",
        "quality_cache": root / "resource" / "sound_quality2_cache",
        "install_info": root / "musicripper-install.json",
    }
    paths["executable"].parent.mkdir(parents=True)
    paths["executable"].write_bytes(b"fake exe")
    paths["quality_cache"].mkdir(parents=True)
    monkeypatch.setattr(damp_manager, "damp_paths", lambda: paths)
    status = damp_manager.damp_install_status()
    assert not status["installed"]
    assert "Sound-Quality-Modellcache" in status["missing"]
    (paths["quality_cache"] / "model.bin").write_bytes(b"weights")
    assert damp_manager.damp_install_status()["installed"]


def test_damp_archive_extraction_rejects_path_traversal(tmp_path):
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escape.txt", "unsafe")
    try:
        damp_manager._safe_extract(archive, tmp_path / "extract")
    except RuntimeError as exc:
        assert "Unsicherer Pfad" in str(exc)
    else:
        raise AssertionError("Path traversal archive was accepted")
    assert not (tmp_path / "escape.txt").exists()


def test_damp_ml_mastering_is_an_explicit_separate_pipeline_phase():
    plan = build_pipeline_plan(["mastering"], stem_model="htdemucs_ft", mastering_engine="damp_ml")
    assert len(plan) == 1
    assert plan[0].task == "mastering_damp"
    assert plan[0].model_id == "light:mastering-damp-ml"
    assert "vortrain" in plan[0].description


def test_http_403_for_small_can_offer_only_an_already_installed_medium():
    assert installed_fallback_after_access_denied(
        "small", medium_package_ready=True, medium_weights_ready=True
    ) == "medium"
    assert installed_fallback_after_access_denied(
        "small", medium_package_ready=True, medium_weights_ready=False
    ) is None
    assert installed_fallback_after_access_denied(
        "medium", medium_package_ready=True, medium_weights_ready=True
    ) is None


def test_ui_contains_clear_v050_mastering_and_processing_progress_choices():
    source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    assert '"damp_ml": "DAMP ML' in source
    assert "_open_pipeline_progress_window" in source
    assert "pipeline_stage_started" in source
    assert "pipeline_song_started" in source
    assert "pipeline_song_finished" in source
    assert "HTTP 401/403" in source
    assert "MuScriptor Medium ist bereits vollständig lokal installiert" in source


def test_damp_mastering_runs_ml_search_then_exports_wav_mp3_and_report(tmp_path, monkeypatch):
    import io
    import json
    import sys
    from types import ModuleType

    from core import damp_mastering, mastering

    source = tmp_path / "source.wav"
    source.write_bytes(b"source-audio")
    engine_root = tmp_path / "Mastering" / "DAMP"
    exe = engine_root / "bin" / "damp.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"fake")
    cache = engine_root / "resource" / "sound_quality2_cache"
    cache.mkdir(parents=True)
    (cache / "quality.bin").write_bytes(b"score-model")

    monkeypatch.setattr(
        damp_mastering, "damp_install_status",
        lambda: {"installed": True, "root": engine_root, "executable": exe,
                 "quality_cache": cache, "version": "test"},
    )
    monkeypatch.setattr(damp_mastering, "get_ffmpeg_path", lambda: "ffmpeg-test")

    popen_calls = {}
    class FakeProcess:
        def __init__(self, command, **kwargs):
            popen_calls["command"] = command
            output_arg = next(item for item in command if item.startswith("--output="))
            output = Path(output_arg.split("=", 1)[1])
            output.write_bytes(b"RIFF" + b"0" * 80)
            self.stdout = io.StringIO("Search started\\nBest candidate found\\n")
        def wait(self):
            return 0

    monkeypatch.setattr(damp_mastering.subprocess, "Popen", FakeProcess)

    def fake_master_audio(input_path, output_dir, **kwargs):
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        wav = output_dir / "test_master.wav"
        mp3 = output_dir / "test_master.mp3"
        preview = output_dir / "test_preview.mp3"
        report_file = output_dir / "test_mastering.json"
        for item in (wav, mp3, preview):
            item.write_bytes(b"audio")
        report_file.write_text(json.dumps({"input": str(input_path)}), encoding="utf-8")
        return {"wav": wav, "mp3": mp3, "preview_mp3": preview, "report": report_file}

    monkeypatch.setattr(mastering, "master_audio", fake_master_audio)
    events = []
    result = damp_mastering.run_damp_mastering(
        source, tmp_path / "out", status_callback=events.append,
    )

    assert "--mastering_mode=mastering5" in popen_calls["command"]
    assert "--ffmpeg_auto_download=false" in popen_calls["command"]
    assert result["mastering_engine"] == "damp_ml"
    assert result["compute_device"] == "CPU · DAMP ML mastering5"
    saved_report = json.loads(Path(result["report"]).read_text(encoding="utf-8"))
    assert saved_report["damp_mode"] == "mastering5"
    assert any("Suche nach passenden EQ" in event for event in events)
