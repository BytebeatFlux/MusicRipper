# Changelog

## 0.61

- Whisper/Silero VAD model asset is excluded from packaged dependencies and downloaded separately to the user-selected model library only after consent; SHA-256 is checked before use. ONNX Runtime demo graphs and unused faster-whisper bundled VAD weights are excluded from PyInstaller data.
Mastering redesigned: three ways (Automatic DSP, Reference-based, optional AI), reference matching now includes loudness and stereo width, ITO-Master/SIREN removed (never runnable), DSP is the default engine, cleanup of leftover model folders. See `CHANGELOG_0.6.1_DE.md`.

## 0.60

See `CHANGELOG_0.6.0_DE.md` (German) for the detailed list. Highlights: UI event loop made crash-proof, engine-switch crash fixed,
Demucs checkpoint hash check fixed, shared media format list, correct key signatures and voices in MusicXML/ABC, hard "skip",
reference-based mastering, per-song report, beat-aligned chords, stem export formats (WAV/FLAC/MP3), queue improvements,
diagnostics export, redesigned dashboard/sidebar (CI unchanged), new headless GUI tests.

## 0.55 – 2026-11-29

- First-run user selection of a writable model directory; editable later in Settings.
- Stem output presets: instrumental, vocals, vocals + instrumental, all available stems, and custom selection.
- Internal stem dependencies can be produced for transcription/MIDI without exporting unselected stem files.
- Model cards separate downloaded weights from a validated, executable engine.
- Shared model-download progress and cancellation support.
- Whisper and optional Qwen3-ASR model choices.
- Mastering options document executable engines separately from experimental model candidates.
- Python source project only; no EXE or model weights bundled.

See `CHANGELOG_0.5.5_DE.md` for the detailed German notes and `docs/PROJECT_TECHNICAL_HISTORY_DE.md` for previous project notes.
