import json
import sys
from pathlib import Path

from core import local_model_import, model_paths


def test_user_models_root_reads_user_selected_folder(tmp_path, monkeypatch):
    appdata = tmp_path / "Roaming"
    settings_dir = appdata / "MusicRipper"
    settings_dir.mkdir(parents=True)
    chosen = tmp_path / "external_drive" / "MyModels"
    chosen.mkdir(parents=True)
    (settings_dir / "settings.json").write_text(
        json.dumps({"model_folder": str(chosen)}), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("MUSICRIPPER_MODELS_DIR", raising=False)
    assert model_paths.user_models_root() == chosen


def test_environment_override_has_priority_over_settings(tmp_path, monkeypatch):
    appdata = tmp_path / "Roaming"
    settings_dir = appdata / "MusicRipper"
    settings_dir.mkdir(parents=True)
    (settings_dir / "settings.json").write_text(
        json.dumps({"model_folder": str(tmp_path / "from-settings")}), encoding="utf-8"
    )
    override = tmp_path / "from-env"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("MUSICRIPPER_MODELS_DIR", str(override))
    assert model_paths.user_models_root() == override


def test_recursive_scan_finds_t5_vae_and_muscriptor_in_nested_folders(tmp_path, monkeypatch):
    root = tmp_path / "central-models"

    t5 = root / "user-imports" / "text" / "flan-t5-large"
    t5.mkdir(parents=True)
    for name in ("config.json", "tokenizer.json", "spiece.model", "model.safetensors"):
        (t5 / name).write_bytes(b"test")

    vae = root / "audio" / "stable-audio" / "vae"
    vae.mkdir(parents=True)
    (vae / "config.json").write_text("{}", encoding="utf-8")
    (vae / "diffusion_pytorch_model.safetensors").write_bytes(b"test")

    music = root / "misc" / "MuScriptor" / "medium"
    music.mkdir(parents=True)
    (music / "model.safetensors").write_bytes(b"test")

    found = local_model_import.discover_local_model_locations(root)
    assert found["sonicmaster_t5_dir"] == t5
    assert found["sonicmaster_vae_root"] == (root / "audio" / "stable-audio")
    assert found["muscriptor_medium"] == music / "model.safetensors"


def test_sonicmaster_worker_adds_project_root_for_core_imports(monkeypatch):
    from core import sonicmaster_runtime_worker
    expected = Path(sonicmaster_runtime_worker.__file__).resolve().parents[1]
    monkeypatch.setattr(sys, "path", [item for item in sys.path if Path(item or ".").resolve() != expected])
    result = sonicmaster_runtime_worker.ensure_project_import_path()
    assert result == expected
    assert str(expected) in sys.path


def test_recursive_scan_registers_whisper_model_under_custom_folder(tmp_path):
    root = tmp_path / "models"
    whisper_dir = root / "imports" / "whisper-large-v3-turbo"
    whisper_dir.mkdir(parents=True)
    (whisper_dir / "config.json").write_text("{}", encoding="utf-8")
    (whisper_dir / "model.bin").write_bytes(b"whisper-weights")

    found = local_model_import.discover_local_model_locations(root)
    assert found["whisper_large_v3_turbo"] == whisper_dir.resolve()
