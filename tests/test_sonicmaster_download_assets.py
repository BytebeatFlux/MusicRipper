from pathlib import Path
from types import SimpleNamespace

import pytest

from core import sonicmaster_download_assets as assets


def test_official_sonicmaster_sha256_is_complete_and_matches_hf_file_metadata():
    assert len(assets.EXPECTED_SONICMASTER_SHA256) == 64
    assert assets.EXPECTED_SONICMASTER_SHA256 == (
        "d6af20753f79824321b62a797780ff04ff277590804793f56bd83a2f3b7a5ed4"
    )


def test_preflight_checks_stable_audio_access_before_large_model_download(tmp_path, monkeypatch):
    calls = []

    class FakeApi:
        def __init__(self, token=None):
            calls.append(("api", token))

        def whoami(self):
            calls.append(("whoami",))
            return {"name": "test-user"}

    def fake_list(repo_id, token):
        calls.append(("list", repo_id, token))
        return {
            "vae/config.json": 20,
            "vae/diffusion_pytorch_model.safetensors": 1024,
        }

    monkeypatch.setattr(assets, "HfApi", FakeApi)
    monkeypatch.setattr(assets, "list_model_files", fake_list)
    result = assets.preflight_access(tmp_path, "hf_test_token")
    assert result["vae/config.json"] == 20
    assert calls[:3] == [
        ("api", "hf_test_token"),
        ("whoami",),
        ("list", "stabilityai/stable-audio-open-1.0", "hf_test_token"),
    ]


def test_preflight_explains_missing_gated_access(tmp_path, monkeypatch):
    class FakeApi:
        def __init__(self, token=None):
            pass

        def whoami(self):
            return {"name": "test-user"}

    monkeypatch.setattr(assets, "HfApi", FakeApi)
    monkeypatch.setattr(
        assets,
        "list_model_files",
        lambda *args: (_ for _ in ()).throw(PermissionError("403 gated repository")),
    )
    with pytest.raises(RuntimeError, match="Token ist gültig, aber dein Hugging-Face-Konto hat noch keinen Zugriff"):
        assets.preflight_access(tmp_path, "hf_test_token")
