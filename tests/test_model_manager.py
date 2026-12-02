from pathlib import Path

from core import model_manager


def test_model_inventory_scans_only_the_configured_local_roots(tmp_path, monkeypatch):
    local_cache = tmp_path / "models"
    model_dir = local_cache / "models--StemSplitio--htdemucs-6s-onnx" / "snapshots" / "abc"
    model_dir.mkdir(parents=True)
    model_file = model_dir / "htdemucs_6s_fp16weights.onnx"
    model_file.write_bytes(b"weights")
    monkeypatch.setattr(model_manager, "_candidate_roots", lambda: [local_cache])
    monkeypatch.setattr(model_manager, "user_model_root", lambda: local_cache)
    monkeypatch.setattr(model_manager.importlib.util, "find_spec", lambda _name: None)
    from core import sonicmaster_manager
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: local_cache)

    catalog = {item.model_id: item for item in model_manager.get_model_catalog()}
    assert catalog["demucs:htdemucs_6s"].status == "Installiert"
    assert catalog["demucs:htdemucs_6s"].size_bytes == len(b"weights")
    assert catalog["demucs:htdemucs_ft"].status == "Nicht installiert"
    assert catalog["sonicmaster"].integrated is True
    assert catalog["sonicmaster"].status == "Unvollständig"


def test_required_models_are_unique_and_only_for_selected_functions():
    required = model_manager.required_model_ids(
        ["stems", "midi", "transcription"],
        stem_model="htdemucs_6s", whisper_model="large-v3-turbo",
        score_model="muscriptor_medium",
    )
    assert required == ["demucs:htdemucs_6s", "demucs-torch:htdemucs_6s", "basic_pitch", "whisper:large-v3-turbo", "silero-vad-v6"]


def test_model_inventory_does_not_treat_config_json_as_weights(tmp_path, monkeypatch):
    local_cache = tmp_path / "models"
    demucs_dir = local_cache / "demucs" / "htdemucs_6s"
    demucs_dir.mkdir(parents=True)
    (demucs_dir / "config.json").write_text("{}", encoding="utf-8")
    whisper_dir = local_cache / "models--Systran--faster-whisper-large-v3-turbo" / "snapshots" / "abc"
    whisper_dir.mkdir(parents=True)
    (whisper_dir / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(model_manager, "_candidate_roots", lambda: [local_cache])
    monkeypatch.setattr(model_manager, "user_model_root", lambda: local_cache)
    monkeypatch.setattr(model_manager.importlib.util, "find_spec", lambda _name: None)
    from core import sonicmaster_manager
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: local_cache)

    catalog = {item.model_id: item for item in model_manager.get_model_catalog()}
    assert catalog["demucs:htdemucs_6s"].status == "Nicht installiert"
    assert catalog["whisper:large-v3-turbo"].status == "Nicht installiert"


def test_muscriptor_sizes_are_detected_separately(tmp_path, monkeypatch):
    local_cache = tmp_path / "models"
    small_dir = local_cache / "models--MuScriptor--muscriptor-small" / "snapshots" / "abc"
    small_dir.mkdir(parents=True)
    (small_dir / "model.safetensors").write_bytes(b"small-weights")
    medium_dir = local_cache / "models--MuScriptor--muscriptor-medium" / "snapshots" / "abc"
    medium_dir.mkdir(parents=True)
    (medium_dir / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(model_manager, "_candidate_roots", lambda: [local_cache])
    monkeypatch.setattr(model_manager, "user_model_root", lambda: local_cache)
    from core import sonicmaster_manager
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: local_cache)
    from types import SimpleNamespace
    monkeypatch.setattr(
        model_manager.importlib.util, "find_spec",
        lambda name: SimpleNamespace(submodule_search_locations=None, origin=None)
        if name == "muscriptor" else None,
    )

    catalog = {item.model_id: item for item in model_manager.get_model_catalog()}
    assert catalog["muscriptor:small"].status == "Installiert"
    assert catalog["muscriptor:small"].size_bytes == len(b"small-weights")
    assert catalog["muscriptor:medium"].status == "Paket installiert – Gewichte fehlen"
    assert model_manager.missing_models(["muscriptor:medium"])[0].model_id == "muscriptor:medium"


def test_find_partitur_weights_from_central_model_folder(tmp_path, monkeypatch):
    model_root = tmp_path / "MusicRipper" / "models"
    model_file = model_root / "muscriptor-medium" / "model.safetensors"
    model_file.parent.mkdir(parents=True)
    model_file.write_bytes(b"fake-weights")
    monkeypatch.setattr(model_manager, "user_model_root", lambda: model_root)

    assert model_manager.find_partitur_weights("medium") == model_file.resolve()


def test_find_partitur_weights_from_legacy_huggingface_cache(tmp_path, monkeypatch):
    hf_home = tmp_path / "hf"
    model_file = (hf_home / "hub" / "models--MuScriptor--muscriptor-small"
                  / "snapshots" / "revision" / "model.safetensors")
    model_file.parent.mkdir(parents=True)
    model_file.write_bytes(b"fake-weights")
    monkeypatch.setenv("HF_HOME", str(hf_home))
    monkeypatch.setattr(model_manager, "user_model_root", lambda: tmp_path / "not-installed")

    assert model_manager.find_partitur_weights("small") == model_file.resolve()


def test_required_model_ids_for_qwen_engine():
    from core.model_manager import required_model_ids
    assert required_model_ids(
        ["transcription"], stem_model="htdemucs_ft", whisper_model="qwen3-asr-1.7b",
        score_model="basic_pitch", transcription_engine="qwen3-asr",
    ) == ["qwen3-asr:1.7b"]


def test_whisper_requires_separately_installed_silero_vad_model(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "_candidate_roots", lambda: [tmp_path])
    monkeypatch.setattr(model_manager, "user_model_root", lambda: tmp_path)
    monkeypatch.setattr(model_manager, "get_registered_model_path", lambda *_args, **_kwargs: None)
    from core import sonicmaster_manager
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: tmp_path)
    monkeypatch.setattr(sonicmaster_manager, "get_registered_model_path", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(model_manager.importlib.util, "find_spec", lambda _name: None)

    catalog = {item.model_id: item for item in model_manager.get_model_catalog()}
    assert catalog["silero-vad-v6"].status == "Nicht heruntergeladen"
    assert "MIT-Lizenz" in catalog["silero-vad-v6"].license_note
    required = model_manager.required_model_ids(
        ["transcription"], stem_model="htdemucs_ft", whisper_model="large-v3-turbo",
        score_model="basic_pitch", transcription_engine="whisper",
    )
    assert required == ["whisper:large-v3-turbo", "silero-vad-v6"]


def test_qwen_transcription_does_not_require_silero_vad():
    required = model_manager.required_model_ids(
        ["transcription"], stem_model="htdemucs_ft", whisper_model="qwen3-asr-0.6b",
        score_model="basic_pitch", transcription_engine="qwen3-asr",
    )
    assert required == ["qwen3-asr:0.6b"]
