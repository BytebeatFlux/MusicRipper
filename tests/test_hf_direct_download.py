from __future__ import annotations

import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

from core import hf_direct_download as direct


class FakeResponse:
    def __init__(self, payload: bytes, status_code: int = 200, headers=None):
        self.payload = payload
        self.status_code = status_code
        self.headers = headers or {"Content-Length": str(len(payload))}
        self.closed = False

    def iter_content(self, chunk_size=8192):
        yield self.payload

    def close(self):
        self.closed = True

    def raise_for_status(self):
        raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


def test_direct_download_writes_normal_file_without_hf_cache_symlink(tmp_path):
    payload = b"local-model-file"
    response = FakeResponse(payload)
    session = FakeSession(response)
    target = tmp_path / "models" / "weights.bin"
    result = direct.download_model_file(
        "org/model", "weights.bin", target, token="hf_example", expected_size=len(payload), session=session
    )
    assert result.read_bytes() == payload
    assert not result.is_symlink()
    url, kwargs = session.calls[0]
    assert url.startswith("https://huggingface.co/org/model/resolve/main/weights.bin")
    assert kwargs["headers"]["Authorization"] == "Bearer hf_example"


def test_direct_download_resumes_partial_file_with_http_range(tmp_path):
    payload = b"abcdefghij"
    target = tmp_path / "weights.bin"
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.write_bytes(payload[:4])
    response = FakeResponse(payload[4:], 206, {"Content-Length": "6", "Content-Range": "bytes 4-9/10"})
    session = FakeSession(response)
    direct.download_model_file(
        "org/model", "weights.bin", target, token="hf_example", expected_size=len(payload), session=session
    )
    assert target.read_bytes() == payload
    assert session.calls[0][1]["headers"]["Range"] == "bytes=4-"
    assert not partial.exists()


def test_restore_cached_file_uses_verified_lfs_blob_as_hardlink(tmp_path, monkeypatch):
    payload = b"previously-downloaded-model-blob"
    digest = hashlib.sha256(payload).hexdigest()
    cache = tmp_path / "hub"
    repo = cache / "models--google--flan-t5-large"
    blobs = repo / "blobs"
    blobs.mkdir(parents=True)
    (repo / "refs").mkdir()
    (repo / "refs" / "main").write_text("commit123", encoding="utf-8")
    blob = blobs / digest
    blob.write_bytes(payload)

    class FakeApi:
        def __init__(self, token=None):
            assert token == "hf_example"

        def model_info(self, repo_id, **kwargs):
            assert repo_id == "google/flan-t5-large"
            sibling = SimpleNamespace(
                rfilename="model.safetensors",
                lfs=SimpleNamespace(sha256=digest, size=len(payload)),
            )
            return SimpleNamespace(siblings=[sibling])

    monkeypatch.setattr(direct, "HfApi", FakeApi)
    restored = direct.restore_cached_repo_files(
        "google/flan-t5-large",
        ["model.safetensors"],
        {"model.safetensors": len(payload)},
        cache,
        token="hf_example",
    )
    assert restored is not None
    recovered = restored / "model.safetensors"
    assert recovered.read_bytes() == payload
    assert os.path.samefile(blob, recovered)


def test_t5_file_selection_includes_required_files_and_safetensors():
    available = {
        "config.json": 1,
        "tokenizer.json": 2,
        "spiece.model": 3,
        "model.safetensors": 10,
        "tokenizer_config.json": 4,
    }
    assert direct.select_t5_files(available) == [
        "config.json", "tokenizer.json", "spiece.model", "tokenizer_config.json", "model.safetensors"
    ]


def test_vae_file_selection_requires_config_and_weights():
    files = {"vae/config.json": 10, "vae/diffusion_pytorch_model.safetensors": 20}
    assert direct.select_vae_files(files) == [
        "vae/config.json", "vae/diffusion_pytorch_model.safetensors"
    ]


def test_restore_cached_git_blob_by_verified_blob_id(tmp_path, monkeypatch):
    payload = b"small-config-file"
    blob_id = "a1b2c3d4e5f6"
    cache = tmp_path / "hub"
    repo = cache / "models--example--repo"
    blobs = repo / "blobs"
    blobs.mkdir(parents=True)
    (repo / "refs").mkdir()
    (repo / "refs" / "main").write_text("revision", encoding="utf-8")
    blob = blobs / blob_id
    blob.write_bytes(payload)

    class FakeApi:
        def __init__(self, token=None):
            pass

        def model_info(self, repo_id, **kwargs):
            sibling = SimpleNamespace(rfilename="config.json", blob_id=blob_id, lfs=None)
            return SimpleNamespace(siblings=[sibling])

    monkeypatch.setattr(direct, "HfApi", FakeApi)
    snapshot = direct.restore_cached_repo_files(
        "example/repo", ["config.json"], {"config.json": len(payload)}, cache
    )
    assert snapshot is not None
    restored = snapshot / "config.json"
    assert restored.read_bytes() == payload
    assert os.path.samefile(blob, restored)


def test_partitur_direct_download_progress_uses_ui_percent_protocol(tmp_path, capsys):
    payload = b"12345678"
    response = FakeResponse(payload)
    session = FakeSession(response)
    direct.download_model_file(
        "org/model", "model.safetensors", tmp_path / "model.safetensors",
        token="hf_test", expected_size=len(payload), progress_prefix="MR_PROGRESS", session=session,
    )
    output = capsys.readouterr().out
    assert "MR_PROGRESS|100|model.safetensors" in output
