"""Narrow PyInstaller data exclusions for non-product model assets.

This module does not whitelist model files for shipping. It removes known,
unused package/test assets from PyInstaller's data table so the strict model
weight guard can continue to reject every remaining ONNX or other model file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence


def _normal(value: object) -> str:
    return str(value).replace("\\", "/").casefold()


def without_faster_whisper_vad_model(entries: Sequence[tuple]) -> list[tuple]:
    """Remove faster-whisper's bundled Silero VAD weight for on-demand download."""
    kept: list[tuple] = []
    for entry in entries:
        if len(entry) < 2:
            kept.append(entry)
            continue
        destination, source = str(entry[0]), str(entry[1])
        if (
            Path(destination).name.casefold() == "silero_vad_v6.onnx"
            or Path(source).name.casefold() == "silero_vad_v6.onnx"
        ):
            continue
        kept.append(entry)
    return kept


def without_onnxruntime_sample_graphs(entries: Sequence[tuple]) -> list[tuple]:
    """Remove only ONNX Runtime's unused API sample graphs under datasets/."""
    kept: list[tuple] = []
    for entry in entries:
        if len(entry) < 2:
            kept.append(entry)
            continue
        destination, source = _normal(entry[0]), _normal(entry[1])
        if "/onnxruntime/datasets/" in f"/{destination}/" or "/onnxruntime/datasets/" in f"/{source}/":
            continue
        kept.append(entry)
    return kept
