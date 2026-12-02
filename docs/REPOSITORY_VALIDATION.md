# Repository validation — MusicRipper 0.61 (pre-upload audit)

Validation performed against the source map supplied for the 0.61 pre-upload review and the model-packaging safety changes in this audit copy.

- Python syntax compilation: passed (`python -m compileall -q core ui tools main.py tests`).
- Automated tests: **196 passed** (`python -m pytest -q -p no:cacheprovider`).
- Source model guard: passed on the project tree; no model-weight payloads were found. ZIP/wheel and tar archive entries are also inspected.
- Negative guard test: passed; a synthetic `.onnx` payload was detected and caused exit code 1.
- PyInstaller spec syntax: parsed successfully as Python source.
- PyInstaller TOC guard: covered by automated tests; it checks both TOC source and destination names.
- Model manager: Basic Pitch now counts only its separately downloaded, SHA-256-verified copy in the user's model library.
- Git ignore rules: added exclusions for local model folders and common model-weight formats.

## Important limitations

- These checks ran in the available Linux validation environment with Python 3.13.5, not on Windows with the project's required Python 3.12.
- A real Windows PyInstaller build and Inno Setup compilation have **not** been run here. The post-build `dist` guard is wired into `build_windows.bat`, but it still needs to pass on the Windows GitHub runner.
- `uv.lock` was not present in the supplied archive. Reproducible dependency locking must be completed before the GitHub release workflow is finalized.
- Optional MuScriptor, Qwen-ASR, and SonicMaster runtime installation still needs a managed runtime solution so a clean end-user PC does not need a separately installed `uv` or Python 3.13. This is a separate release blocker; this audit does not claim those optional engines are ready on a clean Windows PC.
- The complete per-package license inventory for the exact PyInstaller payload still needs to be generated and included in the installer/release.
- The new archive scan detects recognized model payload filenames inside ZIP/wheel and tar archives. It also recognizes GGML/Whisper and sharded PyTorch `.bin` filename patterns. This does not replace a real Windows build-and-install test.

No GitHub repository was created and no project files were uploaded to GitHub during this audit.
