from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_NAME = "MusicRipper"


def user_models_root() -> Path:
    """Return the user-selected central model directory.

    The location is read on each call so changing it in the UI immediately
    affects subsequent model discovery and worker launches.
    """
    override = os.environ.get("MUSICRIPPER_MODELS_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    appdata = Path(os.environ.get("APPDATA", Path.home()))
    settings_file = appdata / APP_NAME / "settings.json"
    try:
        import json
        settings = json.loads(settings_file.read_text(encoding="utf-8"))
        configured = str(settings.get("model_folder", "")).strip()
        if configured:
            return Path(configured).expanduser()
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    # Neutral per-user fallback used only before the first-run folder wizard
    # has completed (or by command-line maintenance tools). Never hard-code a
    # developer's personal model path into the application.
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local"))
    return local / APP_NAME / "Models"


def validate_model_root(path: str | Path, *, create: bool = True) -> Path:
    """Create and verify that a selected model root is writable."""
    target = Path(path).expanduser().resolve()
    if create:
        target.mkdir(parents=True, exist_ok=True)
    if not target.is_dir():
        raise NotADirectoryError(f"Der Modellordner ist kein Verzeichnis: {target}")
    probe = target / ".musicripper_write_test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        raise PermissionError(f"Der Modellordner ist nicht beschreibbar: {target} ({exc})") from exc
    return target


def registry_path(root: Path | None = None) -> Path:
    return (root or user_models_root()) / "model_locations.json"


def read_model_locations(root: Path | None = None) -> dict[str, str]:
    try:
        data = json.loads(registry_path(root).read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v.strip()}
    except (OSError, ValueError, TypeError):
        return {}


def get_registered_model_path(key: str, root: Path | None = None) -> Path | None:
    value = read_model_locations(root).get(key)
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.exists() else None


def register_model_path(key: str, path: str | Path, root: Path | None = None) -> Path:
    resolved = Path(path).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Der ausgewählte lokale Modellpfad existiert nicht: {resolved}")
    base = root or user_models_root()
    base.mkdir(parents=True, exist_ok=True)
    target = registry_path(base)
    current = read_model_locations(base)
    current[key] = str(resolved)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(target)
    return resolved


def remove_registered_model_path(key: str, root: Path | None = None) -> None:
    base = root or user_models_root()
    current = read_model_locations(base)
    current.pop(key, None)
    target = registry_path(base)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(target)
