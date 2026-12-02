"""Datei-Logging und Diagnosepaket.

Die Anwendung läuft als Fenster-Programm ohne Konsole: Ausnahmen in Tk-Callbacks
und Hintergrundthreads wären sonst unsichtbar. Alle Meldungen landen in einer
rotierenden Logdatei unter ``%APPDATA%/MusicRipper/logs``.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import sys
import traceback
import zipfile
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from core.version import APP_NAME, APP_VERSION

LOGGER_NAME = "musicripper"
_SECRET_MARKERS = ("token", "secret", "password", "key")


def app_data_dir() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME


def log_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)


def setup_logging() -> logging.Logger:
    """Richte das rotierende Logfile ein (idempotent)."""
    logger = get_logger()
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return logger
    logger.setLevel(logging.INFO)
    try:
        handler = RotatingFileHandler(log_dir() / "musicripper.log", maxBytes=1_000_000,
                                      backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())
    logger.info("%s %s gestartet · Python %s · %s", APP_NAME, APP_VERSION,
                platform.python_version(), platform.platform())
    return logger


def log_exception(context: str, exc_type=None, exc_value=None, exc_tb=None) -> str:
    """Protokolliere eine Ausnahme und liefere eine kurze, lesbare Beschreibung."""
    if exc_type is None:
        exc_type, exc_value, exc_tb = sys.exc_info()
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    get_logger().error("%s\n%s", context, text)
    return f"{getattr(exc_type, '__name__', 'Fehler')}: {exc_value}"


def sanitize_settings(settings: dict) -> dict:
    """Entferne alles, was nach Zugangsdaten aussieht, bevor Einstellungen weitergegeben werden."""
    clean = {}
    for key, value in (settings or {}).items():
        if any(marker in str(key).lower() for marker in _SECRET_MARKERS):
            clean[key] = "***entfernt***"
        else:
            clean[key] = value
    return clean


def export_diagnostics(target: str | Path, *, settings: dict | None = None,
                       extra: dict | None = None) -> Path:
    """Packe Logs, bereinigte Einstellungen und Systeminfos in eine ZIP-Datei."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    info = {
        "app": f"{APP_NAME} {APP_VERSION}",
        "created": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version,
        "platform": platform.platform(),
        "frozen": bool(getattr(sys, "frozen", False)),
        **(extra or {}),
    }
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("system.json", json.dumps(info, ensure_ascii=False, indent=2, default=str))
        archive.writestr("einstellungen.json",
                         json.dumps(sanitize_settings(settings or {}), ensure_ascii=False, indent=2, default=str))
        for path in sorted(log_dir().glob("musicripper.log*")):
            try:
                archive.write(path, f"logs/{path.name}")
            except OSError:
                continue
    return target
