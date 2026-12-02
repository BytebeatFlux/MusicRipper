from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.model_paths import user_models_root, validate_model_root


def test_unconfigured_root_uses_neutral_per_user_app_folder(tmp_path: Path, monkeypatch):
    local = tmp_path / "LocalAppData"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.delenv("MUSICRIPPER_MODELS_DIR", raising=False)
    settings = tmp_path / "Roaming" / "MusicRipper" / "settings.json"
    monkeypatch.setattr("core.model_paths.Path.home", lambda: tmp_path / "Home")
    assert user_models_root() == local / "MusicRipper" / "Models"


def test_saved_user_choice_is_used_and_environment_override_wins(tmp_path: Path, monkeypatch):
    appdata = tmp_path / "Roaming"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("MUSICRIPPER_MODELS_DIR", raising=False)
    setting_dir = tmp_path / "MyModelLibrary"
    settings_file = appdata / "MusicRipper" / "settings.json"
    settings_file.parent.mkdir(parents=True)
    settings_file.write_text(json.dumps({"model_folder": str(setting_dir)}), encoding="utf-8")
    assert user_models_root() == setting_dir
    override = tmp_path / "Override"
    monkeypatch.setenv("MUSICRIPPER_MODELS_DIR", str(override))
    assert user_models_root() == override


def test_validate_model_root_creates_and_checks_write_access(tmp_path: Path):
    chosen = tmp_path / "selected" / "models"
    assert validate_model_root(chosen) == chosen.resolve()
    assert chosen.is_dir()
    assert not (chosen / ".musicripper_write_test").exists()


def test_validate_model_root_rejects_regular_file(tmp_path: Path):
    file = tmp_path / "not-a-folder"
    file.write_text("x", encoding="utf-8")
    with pytest.raises((NotADirectoryError, FileExistsError)):
        validate_model_root(file)
