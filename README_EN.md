# MusicRipper 0.61

A local Windows audio toolkit by **Bytebeat Flux** for stem separation, speech/song transcription, MIDI/score workflows, and audio mastering.

[German README](README.md) · [Build instructions](README_BUILD_DE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)


## New in 0.60

Fixes from a full code review (see `docs/PRUEFBERICHT_0.60_DE.md`, German) plus new features: reference-based mastering, per-song report,
beat-aligned chord detection, improved score export (voices, ties, correct key signatures), DAW-ready MIDI, LRC export, stem output formats
(WAV/FLAC/MP3), folder import and queue sorting, presets, crash recovery and a diagnostics bundle. See `CHANGELOG.md`.

## Current status

This repository contains the Python source project, not a prebuilt Windows executable. Automated tests cover code paths and mocked workflows; real model inference and audio quality still need to be validated on the target Windows machine with the actual model weights.

## Main features

- Stem separation with quick choices for instrumental, vocals, vocals + instrumental, all available stems, or a custom selection.
- Transcription using faster-whisper, with optional Qwen3-ASR 0.6B / 1.7B support. Whisper's Silero VAD model is downloaded separately, only after explicit consent, and SHA-256 verified in the user's model folder; Qwen3-ASR does not need it.
- MIDI and score generation with Basic Pitch (separate user-downloaded ONNX model) and optional MuScriptor.
- Local mastering with SonicMaster, DAMP ML, or classic DSP, depending on local engine setup.
- First-run model-folder selection; each user chooses their own model storage path and can change it later in Settings.
- Model weights are downloaded separately and are not committed to this repository.

ITO-Master and SIREN-MASTER were removed in 0.61 (no runnable engine; gated/non-commercial). Mastering offers three ways: Automatic (DSP), Reference-based (built-in, no download) and optional AI engines (SonicMaster, DAMP).

## Requirements

- Windows 10/11 x64
- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Internet access for initial setup and model downloads

## Install and run

Open PowerShell in the cloned repository directory:

```powershell
uv sync --group dev
uv run python main.py
```

Optional components:

```powershell
uv sync --extra qwen-asr
uv sync --extra partitur-ai
```

The application prompts each user to select a writable model-storage folder on first launch. There is no developer-specific model path hard-coded as the default.

## Tests

```powershell
uv run python -m compileall -q core ui main.py tests
uv run python -m pytest -q -p no:cacheprovider
```

The tests do not replace real audio/model validation on Windows.

## License

Original MusicRipper project code and explicitly identified Bytebeat Flux-authored project files are licensed under the **Apache License 2.0**. This project license does **not** cover AI model weights, external models, Python packages, native libraries, or other third-party materials. Those retain their own licenses and access conditions. Model weights are not bundled; users download them separately and must review the applicable terms before doing so. See `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, and `LICENSE_STATUS.md`.
