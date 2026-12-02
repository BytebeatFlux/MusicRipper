import multiprocessing
import os
import sys
from pathlib import Path

# Central model library: one user-owned root for all MusicRipper models.
# The GUI-selected model_folder setting is resolved by user_models_root().
from core.model_paths import user_models_root

_model_root = user_models_root().expanduser().resolve()
_model_root.mkdir(parents=True, exist_ok=True)
# Do not pin MUSICRIPPER_MODELS_DIR here: the UI can change model_folder in
# settings.json, and user_models_root() must reflect that change immediately.

# Put all Hub model-cache files in the central model library. Keep HF_HOME
# at its pre-existing app-specific location so an existing Hugging Face login
# token is not made to appear missing after the model-cache migration.
_hf_root = _model_root / "HuggingFace"
_hf_cache = _hf_root / "hub"
_hf_cache.mkdir(parents=True, exist_ok=True)
_local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
_hf_token_home = _local_app_data / "MusicRipper" / "models" / "huggingface"
_hf_token_home.mkdir(parents=True, exist_ok=True)
os.environ["HF_HOME"] = str(_hf_token_home)
os.environ["HF_HUB_CACHE"] = str(_hf_cache)
os.environ["HUGGINGFACE_HUB_CACHE"] = str(_hf_cache)
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")

# Ensure subprocesses use UTF-8 even on German Windows installations.
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8:replace"

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # PyInstaller launches the same onedir executable as a small installer
    # helper for the separate SonicMaster Python runtime.
    if "--sonicmaster-setup" in sys.argv[1:]:
        from core.sonicmaster_setup import main as sonicmaster_setup_main
        raise SystemExit(sonicmaster_setup_main())

    from ui.app import MusicRipperApp
    app = MusicRipperApp()
    app.mainloop()
