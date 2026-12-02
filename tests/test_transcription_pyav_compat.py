from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from core.transcription import TranscriptionError, _ensure_pyav_compatible


def test_pyav_18_is_compatible_with_faster_whisper_121(monkeypatch):
    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(__version__="18.1.0"))
    assert _ensure_pyav_compatible() == "18.1.0"


def test_pyav_19_is_rejected_with_actionable_message(monkeypatch):
    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(__version__="19.0.2"))
    with pytest.raises(TranscriptionError, match="uv sync"):
        _ensure_pyav_compatible()


def test_pyproject_pins_pyav_below_19():
    import tomllib
    from pathlib import Path

    project = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = project["project"]["dependencies"]
    assert any(dep.startswith("av>=11,<19") for dep in dependencies)
