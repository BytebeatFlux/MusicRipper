"""PyInstaller runtime hook: register bundled ONNX Runtime DLL locations early."""
from __future__ import annotations

import os
import sys
from pathlib import Path

if os.name == "nt":
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    handles = []
    for directory in (
        bundle_root,
        bundle_root / "onnxruntime",
        bundle_root / "onnxruntime" / "capi",
    ):
        if directory.is_dir():
            try:
                handles.append(os.add_dll_directory(str(directory)))
            except (AttributeError, OSError):
                pass
    # Keep handles alive for the whole process; closing them removes the DLL search paths.
    sys._musicripper_onnx_dll_handles = handles
