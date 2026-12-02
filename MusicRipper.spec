# PyInstaller onedir build. Run on Windows with: uv run pyinstaller MusicRipper.spec
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

ROOT = Path(SPECPATH)
sys.path.insert(0, str(ROOT))
from tools.model_asset_guard import inspect_pyinstaller_toc
from tools.pyinstaller_asset_policy import (
    without_faster_whisper_vad_model, without_onnxruntime_sample_graphs,
)
datas = [
    (str(ROOT / "assets" / "branding"), "assets/branding"),
    # These source files are also executed by the separate Python 3.13
    # SonicMaster runtime. They must exist as physical files beside the EXE;
    # modules stored only inside PyInstaller's PYZ archive are not importable
    # by that external interpreter.
    *[(str(ROOT / "core" / name), "core") for name in (
        "__init__.py", "sonicmaster_runtime_worker.py", "sonicmaster_download_assets.py",
        "sonicmaster_manager.py", "model_manager.py", "model_paths.py",
        "local_model_import.py", "hf_direct_download.py",
    )],
]
# Keine KI-Modellgewichte in die Anwendung aufnehmen. Alle Modellgewichte
# werden ausschließlich nach ausdrücklicher Auswahl in den Benutzer-Modellordner geladen.
binaries = []
hiddenimports = [
    "PIL._tkinter_finder", "faster_whisper", "ctranslate2",
    "core.analysis", "core.audio_io", "core.hardware", "core.mastering",
    "core.midi_synth", "core.model_manager", "core.partitur_ai",
    "core.pipeline_planner", "core.resource_monitor", "core.onnx_runtime", "core.score_export",
    "core.stems", "core.transcription", "core.worker_manager",
    "core.worker_tasks", "core.job_store", "core.sonicmaster_manager",
    "core.sonicmaster_setup", "core.sonicmaster_download_assets",
    "core.sonicmaster_client", "core.sonicmaster_pipeline", "core.hf_direct_download",
    # Optional mastering engine is loaded dynamically in the phase worker.
    "core.damp_manager", "core.damp_mastering", "core.partitur_setup",
    # Neu in 0.60
    "core.version", "core.media_types", "core.notation", "core.midi_tools", "core.report",
    "core.app_log", "core.export_formats", "ui.theme", "ui.widgets",
]
# tkinterdnd2 bringt die tkdnd-Bibliothek als Binärdateien mit (Drag & Drop in der Warteschlange).
for package in ["customtkinter", "tkinterdnd2", "demucs_onnx", "librosa", "soundfile", "imageio_ffmpeg", "faster_whisper", "ctranslate2"]:
    try:
        d, b, h = collect_all(package)
        if package == "faster_whisper":
            d = without_faster_whisper_vad_model(d)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:
        raise SystemExit(f"Abhängigkeiten konnten nicht vollständig gesammelt werden ({package}): {exc}")

# ONNX Runtime must be collected strictly: the Python API depends on its native
# extension and provider DLLs. Silently skipping this package produces an EXE
# where `import onnxruntime` may exist but `SessionOptions` is missing.
try:
    ort_datas, ort_binaries, ort_hidden = collect_all("onnxruntime")
    ort_datas = without_onnxruntime_sample_graphs(ort_datas)
    ort_hidden += collect_submodules("onnxruntime")
except Exception as exc:
    raise SystemExit(f"ONNX Runtime konnte nicht vollständig gesammelt werden: {exc}")
# The pybind11 state is a native extension module, so it is explicitly hidden-imported;
# its .pyd is resolved by PyInstaller's module graph rather than DLL collection.
required_ort_modules = (
    "onnxruntime.capi._pybind_state",
    "onnxruntime.capi.onnxruntime_pybind11_state",
    "onnxruntime.capi.onnxruntime_inference_collection",
)
for module_name in required_ort_modules:
    if module_name not in ort_hidden:
        ort_hidden.append(module_name)
datas += ort_datas
binaries += ort_binaries
hiddenimports += ort_hidden

# Include package metadata used by runtime version checks.
for package in ["demucs-onnx", "ctranslate2", "librosa"]:
    try:
        datas += collect_data_files(package, include_py_files=False)
    except Exception:
        pass

# Keep the distribution metadata so the runtime can detect duplicate ORT wheels.
try:
    datas += copy_metadata("onnxruntime-directml")
except Exception as exc:
    raise SystemExit(f"ONNX Runtime DirectML-Metadaten fehlen im Build: {exc}")

analysis = Analysis(
    [str(ROOT / "main.py")], pathex=[str(ROOT)], binaries=binaries, datas=datas,
    hiddenimports=hiddenimports, hookspath=[], hooksconfig={}, runtime_hooks=[str(ROOT / "hooks" / "rthook_onnxruntime_dll.py")],
    # PyTorch/Demucs-Torch sind bewusst nicht im EXE: die Oberfläche erkennt das und nutzt dann die ONNX-Engine.
    excludes=["tensorflow", "tensorflow_macos", "torch", "torchaudio"],
    noarchive=False, optimize=1,
)

# Inspect the actual PyInstaller TOCs before an executable or COLLECT folder is
# created. This catches model payloads pulled in indirectly by package hooks.
_model_payload_issues = (
    inspect_pyinstaller_toc(analysis.datas, section="datas")
    + inspect_pyinstaller_toc(analysis.binaries, section="binaries")
)
if _model_payload_issues:
    raise SystemExit(
        "PyInstaller-Build abgebrochen: KI-Modellgewichte würden mitgeliefert:\n"
        + "\n".join(f" - {issue}" for issue in _model_payload_issues)
    )
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="MusicRipper", icon=str(ROOT / "assets" / "branding" / "musicripper.ico"), debug=False,
         bootloader_ignore_signals=False, strip=False, upx=False, console=False,
         disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
         codesign_identity=None, entitlements_file=None)
coll = COLLECT(exe, analysis.binaries, analysis.datas, strip=False, upx=False, upx_exclude=[], name="MusicRipper")
