from pathlib import Path

from core import sonicmaster_manager
from core.sonicmaster_pipeline import _prompt_for_profile


def _make_installed_tree(root: Path) -> None:
    # Build the currently configured folder layout instead of hardcoding Windows
    # path names; the unit tests run on Linux as well as Windows.
    paths = sonicmaster_manager.get_sonicmaster_paths()
    paths.runtime_python.parent.mkdir(parents=True)
    paths.runtime_python.write_bytes(b"python")
    paths.runtime_version_file.write_text("3.13\n", encoding="utf-8")
    (paths.root / "installed.ok").write_text("verified\n", encoding="utf-8")
    (paths.source_dir / "configs").mkdir(parents=True)
    (paths.source_dir / "model.py").write_text("# model", encoding="utf-8")
    (paths.source_dir / "utils.py").write_text("# utils", encoding="utf-8")
    paths.config_path.write_text("model: {}", encoding="utf-8")
    paths.checkpoint_path.parent.mkdir(parents=True)
    paths.checkpoint_path.write_bytes(b"sonic-weights")
    t5 = paths.hf_cache / "models--google--flan-t5-large" / "snapshots" / "local"
    t5.mkdir(parents=True)
    for name in ("config.json", "model.safetensors", "tokenizer.json", "spiece.model"):
        (t5 / name).write_bytes(b"t5")
    vae = paths.hf_cache / "models--stabilityai--stable-audio-open-1.0" / "snapshots" / "local" / "vae"
    vae.mkdir(parents=True)
    (vae / "config.json").write_bytes(b"vae config")
    (vae / "diffusion_pytorch_model.safetensors").write_bytes(b"vae weights")


def test_sonicmaster_status_requires_verified_python_313_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: tmp_path / "models")
    paths = sonicmaster_manager.get_sonicmaster_paths()
    paths.runtime_python.parent.mkdir(parents=True)
    paths.runtime_python.write_bytes(b"python")
    # Without the version marker the runtime is deliberately not accepted.
    status = sonicmaster_manager.sonicmaster_install_status()
    assert status["installed"] is False
    assert "geprüfte Python-3.13-Laufzeit" in status["missing"]


def test_sonicmaster_status_accepts_complete_local_offline_assets(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: root)
    _make_installed_tree(root)
    status = sonicmaster_manager.sonicmaster_install_status()
    assert status["installed"] is True
    assert status["missing"] == []
    assert status["weight_bytes"] > 0
    assert status["recommended_free_disk_gb"] == 14.0


def test_sonicmaster_mastering_prompts_preserve_the_existing_song():
    prompt = _prompt_for_profile("auto", 0.5)
    assert "Preserve composition, melody, arrangement" in prompt
    assert "Do not add, remove, replace or rearrange musical content" in prompt
    assert "automatic reference-preserving restoration" in prompt


def test_custom_sonicmaster_instruction_is_bounded_and_included():
    custom = "Improve vocal clarity without changing the melody."
    prompt = _prompt_for_profile("clarity", 0.6, custom)
    assert "Improve vocal and instrument intelligibility gently" in prompt
    assert "Additional user direction (must not override source-preservation constraints): " + custom in prompt


def test_sonicmaster_status_rejects_assets_without_success_marker(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: root)
    _make_installed_tree(root)
    paths = sonicmaster_manager.get_sonicmaster_paths()
    (paths.root / "installed.ok").unlink()
    status = sonicmaster_manager.sonicmaster_install_status()
    assert status["installed"] is False
    assert "abgeschlossene Laufzeitprüfung" in status["missing"]
