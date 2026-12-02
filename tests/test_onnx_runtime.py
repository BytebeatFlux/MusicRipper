from __future__ import annotations

import sys
import types

import pytest

from core import onnx_runtime


def test_runtime_fails_clearly_when_sessionoptions_is_missing(monkeypatch):
    broken = types.ModuleType("onnxruntime")
    broken.__version__ = "test-broken"
    broken.InferenceSession = object
    broken.get_available_providers = lambda: ["CPUExecutionProvider"]
    monkeypatch.setitem(sys.modules, "onnxruntime", broken)
    monkeypatch.setattr(onnx_runtime, "installed_runtime_distributions", lambda: {})

    with pytest.raises(RuntimeError, match="SessionOptions") as exc_info:
        onnx_runtime.ensure_onnxruntime()

    assert "Moduldatei" in str(exc_info.value)
    assert "test-broken" in str(exc_info.value)


def test_runtime_constructs_sessionoptions_before_return(monkeypatch):
    calls = []

    class FakeSessionOptions:
        def __init__(self):
            calls.append("created")

    good = types.ModuleType("onnxruntime")
    good.__version__ = "test-good"
    good.SessionOptions = FakeSessionOptions
    good.InferenceSession = object
    good.get_available_providers = lambda: ["CPUExecutionProvider"]
    monkeypatch.setitem(sys.modules, "onnxruntime", good)
    # Die Produktionspruefung verlangt unter Windows DirectML-Metadaten.
    # Fuer dieses kuenstliche Testmodul werden passende Testdaten bereitgestellt.
    monkeypatch.setattr(
        onnx_runtime,
        "installed_runtime_distributions",
        lambda: {"onnxruntime-directml": "test"},
    )

    assert onnx_runtime.ensure_onnxruntime() is good
    assert calls == ["created"]
