from pathlib import Path
import sys
import types

from core import model_downloads, model_manager


def _fake_hub(monkeypatch, file_map):
    class Api:
        def __init__(self, **kwargs):
            pass
        def repo_info(self, repo_id, repo_type, **kwargs):
            return types.SimpleNamespace(siblings=[types.SimpleNamespace(rfilename=name, size=len(data))
                                                 for name, data in file_map.items()])
    def fake_download(repo_id, filename, repo_type, token, local_dir, tqdm_class=None):
        target = Path(local_dir) / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(file_map[filename])
        if tqdm_class:
            bar = tqdm_class(total=len(file_map[filename]), disable=True)
            bar.update(len(file_map[filename]))
            bar.close()
        return str(target)
    fake = types.ModuleType("huggingface_hub")
    fake.HfApi = Api
    fake.hf_hub_download = fake_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake)


def test_catalog_downloads_qwen_selected_model_to_central_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(model_downloads, "user_models_root", lambda: tmp_path / "central")
    files = {"config.json": b"{}", "tokenizer.json": b"{}", "model.safetensors": b"weights"}
    _fake_hub(monkeypatch, files)
    events=[]
    target = model_downloads.download_catalog_model("qwen3-asr:0.6b", status_callback=events.append)
    assert target == tmp_path / "central" / "Transcription" / "Qwen3-ASR" / "qwen3-asr-0.6b"
    assert all((target / name).read_bytes() == data for name, data in files.items())
    assert model_downloads.model_download_state("qwen3-asr:0.6b")[0]
    assert events[-1].startswith("DOWNLOAD_PROGRESS|100|")


def test_removed_mastering_candidates_are_gone_from_catalog_and_downloads(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(model_manager, "_candidate_roots", lambda: [tmp_path])
    monkeypatch.setattr(model_manager, "user_model_root", lambda: tmp_path)
    from core import sonicmaster_manager
    monkeypatch.setattr(sonicmaster_manager, "user_model_root", lambda: tmp_path)
    catalog = {item.model_id for item in model_manager.get_model_catalog()}
    assert not any("ito-master" in model_id or "siren" in model_id for model_id in catalog)
    assert {"dsp"}.issubset(catalog)
    for removed in ("mastering:ito-master", "mastering:ito-master-onnx", "mastering:siren-master"):
        with pytest.raises(ValueError):
            model_downloads.download_catalog_model(removed)
