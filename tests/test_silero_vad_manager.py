import hashlib
import sys
import types
from pathlib import Path

import pytest

from core import silero_vad_manager as silero


def test_silero_vad_requires_consent_before_download(tmp_path):
    with pytest.raises(silero.SileroVADConsentRequired, match="ausdrücklich erlauben"):
        silero.ensure_silero_vad_model(tmp_path, allow_download=False)
    assert not list(tmp_path.rglob("*.onnx"))


def test_silero_vad_download_is_sha256_checked_and_saved_in_user_library(tmp_path, monkeypatch):
    payload = b"test-only-silero-vad-model-bytes"
    monkeypatch.setattr(silero, "SILERO_VAD_SHA256", hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(silero, "SILERO_VAD_URL", "https://example.invalid/silero_vad.onnx")

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def raise_for_status(self):
            return None
        def iter_content(self, chunk_size):
            yield payload[:9]
            yield payload[9:]

    monkeypatch.setattr(silero.requests, "get", lambda *args, **kwargs: Response())
    events = []

    result = silero.ensure_silero_vad_model(
        tmp_path, allow_download=True, status_callback=events.append
    )

    assert result == tmp_path / "Transcription" / "SileroVAD" / "silero_vad_v6.onnx"
    assert result.read_bytes() == payload
    ready, size, detail, inspected = silero.inspect_silero_vad_model(tmp_path)
    assert ready is True
    assert size == len(payload)
    assert inspected == result
    assert "SHA-256 geprüft" in detail
    assert events and "MIT-Lizenz" in events[0]
    assert not result.with_name(result.name + ".download").exists()


def test_silero_vad_bad_download_is_never_installed(tmp_path, monkeypatch):
    payload = b"wrong model bytes"
    monkeypatch.setattr(silero, "SILERO_VAD_SHA256", "0" * 64)

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def raise_for_status(self): return None
        def iter_content(self, chunk_size): yield payload

    monkeypatch.setattr(silero.requests, "get", lambda *a, **k: Response())
    with pytest.raises(silero.SileroVADError, match="SHA-256"):
        silero.ensure_silero_vad_model(tmp_path, allow_download=True)
    target = silero.silero_vad_path(tmp_path)
    assert not target.exists()
    assert not target.with_name(target.name + ".download").exists()


def test_silero_vad_existing_bad_hash_is_not_accepted(tmp_path, monkeypatch):
    target = silero.silero_vad_path(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(b"not the pinned model")
    monkeypatch.setattr(silero, "SILERO_VAD_SHA256", "1" * 64)

    ready, size, detail, inspected = silero.inspect_silero_vad_model(tmp_path)
    assert ready is False
    assert size == len(b"not the pinned model")
    assert "SHA-256" in detail
    assert inspected == target
    with pytest.raises(silero.SileroVADConsentRequired):
        silero.ensure_silero_vad_model(tmp_path, allow_download=False)


def test_faster_whisper_vad_is_redirected_to_user_model_path(tmp_path, monkeypatch):
    calls = []

    def fake_get_vad_model():
        return "cached"
    fake_get_vad_model.cache_clear = lambda: calls.append("cleared")
    vad_module = types.ModuleType("faster_whisper.vad")
    vad_module.get_assets_path = lambda: "packaged-assets"
    vad_module.get_vad_model = fake_get_vad_model
    package = types.ModuleType("faster_whisper")
    package.__path__ = []
    package.vad = vad_module
    monkeypatch.setitem(sys.modules, "faster_whisper", package)
    monkeypatch.setitem(sys.modules, "faster_whisper.vad", vad_module)

    target = tmp_path / "Transcription" / "SileroVAD" / "silero_vad_v6.onnx"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"present")

    silero.configure_faster_whisper_vad(target)

    assert Path(vad_module.get_assets_path()).resolve() == target.parent.resolve()
    assert calls == ["cleared"]
