from pathlib import Path
import types

from core import model_downloads as downloads


def test_qwen_model_download_state_requires_config_tokenizer_and_weights(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "user_models_root", lambda: tmp_path)
    target = downloads.model_local_path("qwen3-asr:1.7b")
    target.mkdir(parents=True)
    (target / "model.safetensors").write_bytes(b"weight")
    assert downloads.model_download_state("qwen3-asr:1.7b")[0] is False
    (target / "config.json").write_text("{}")
    (target / "tokenizer.json").write_text("{}")
    ready, size, detail = downloads.model_download_state("qwen3-asr:1.7b")
    assert ready is True
    assert size > 0
    assert "Vollständig" in detail


def test_catalog_download_qwen_writes_local_files_and_reports_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "user_models_root", lambda: tmp_path)
    siblings = [
        types.SimpleNamespace(rfilename="config.json", size=2),
        types.SimpleNamespace(rfilename="tokenizer.json", size=2),
        types.SimpleNamespace(rfilename="model.safetensors", size=6),
        types.SimpleNamespace(rfilename="README.md", size=999),
    ]
    class Api:
        def __init__(self, **kwargs): pass
        def repo_info(self, **kwargs): return types.SimpleNamespace(siblings=siblings)
    def hf_hub_download(repo_id, filename, repo_type, token, local_dir, tqdm_class=None):
        p = Path(local_dir) / filename
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"{}" if filename.endswith("json") else b"weights")
        if tqdm_class:
            bar = tqdm_class(total=p.stat().st_size, disable=True)
            bar.update(p.stat().st_size)
            bar.close()
        return str(p)
    fake = types.ModuleType("huggingface_hub")
    fake.HfApi = Api
    fake.hf_hub_download = hf_hub_download
    monkeypatch.setitem(__import__("sys").modules, "huggingface_hub", fake)
    events=[]
    path = downloads.download_catalog_model("qwen3-asr:1.7b", status_callback=events.append)
    assert path == tmp_path / "Transcription" / "Qwen3-ASR" / "qwen3-asr-1.7b"
    assert downloads.model_download_state("qwen3-asr:1.7b")[0]
    assert any(msg.startswith("DOWNLOAD_PROGRESS|") for msg in events)
    assert events[-1].startswith("DOWNLOAD_PROGRESS|100|")


def test_catalog_download_cancels_before_network_or_filesystem_work(monkeypatch, tmp_path):
    import threading
    import pytest

    monkeypatch.setattr(downloads, "user_models_root", lambda: tmp_path)
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(downloads.ModelDownloadCancelled, match="abgebrochen"):
        downloads.download_catalog_model("qwen3-asr:1.7b", cancel_event=cancelled)
    assert not list(tmp_path.rglob("*"))


def test_basic_pitch_download_state_checks_hash_and_uses_user_library(tmp_path, monkeypatch):
    import hashlib
    monkeypatch.setattr(downloads, "user_models_root", lambda: tmp_path)
    payload = b"test basic pitch onnx"
    monkeypatch.setattr(downloads, "BASIC_PITCH_MODEL_SIZE", len(payload))
    monkeypatch.setattr(downloads, "BASIC_PITCH_MODEL_SHA256", hashlib.sha256(payload).hexdigest())
    path = downloads.model_local_path("basic_pitch")
    assert path == tmp_path / "BasicPitch" / "ONNX" / "nmp.onnx"
    assert downloads.model_download_state("basic_pitch")[0] is False
    path.parent.mkdir(parents=True)
    path.write_bytes(payload)
    ready, size, detail = downloads.model_download_state("basic_pitch")
    assert ready is True
    assert size == len(payload)
    assert "SHA-256" in detail
    path.write_bytes(b"not the pinned model")
    assert downloads.model_download_state("basic_pitch")[0] is False


def test_basic_pitch_download_verifies_checksum_before_install(tmp_path, monkeypatch):
    import hashlib
    import types

    monkeypatch.setattr(downloads, "user_models_root", lambda: tmp_path)
    payload = b"valid basic pitch payload"
    monkeypatch.setattr(downloads, "BASIC_PITCH_MODEL_SIZE", len(payload))
    monkeypatch.setattr(downloads, "BASIC_PITCH_MODEL_SHA256", hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(downloads, "BASIC_PITCH_MODEL_URL", "https://example.invalid/nmp.onnx")

    class Response:
        headers = {"content-length": str(len(payload))}
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def raise_for_status(self): pass
        def iter_content(self, chunk_size):
            yield payload[:8]
            yield payload[8:]

    fake_requests = types.SimpleNamespace(get=lambda *args, **kwargs: Response())
    monkeypatch.setitem(__import__("sys").modules, "requests", fake_requests)
    events = []
    target = downloads.download_catalog_model("basic_pitch", status_callback=events.append)
    assert target == tmp_path / "BasicPitch" / "ONNX" / "nmp.onnx"
    assert target.read_bytes() == payload
    assert downloads.model_download_state("basic_pitch")[0] is True
    assert events[-1].startswith("DOWNLOAD_PROGRESS|100|")
