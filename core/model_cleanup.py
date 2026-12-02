"""Entfernt nicht mehr unterstützte, früher heruntergeladene Modelle (ITO-Master, SIREN-MASTER)."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

# (Ordner relativ zum Modellordner, Anzeigename)
OBSOLETE_MODELS = (
    (("Mastering", "Experimental", "ITO-Master"), "ITO-Master"),
    (("Mastering", "Experimental", "ITO-Master-ONNX"), "ITO-Master ONNX"),
    (("Mastering", "Experimental", "SIREN-MASTER"), "SIREN-MASTER"),
)


@dataclass(frozen=True)
class ObsoleteModel:
    name: str
    path: Path
    size_bytes: int


def _folder_size(path: Path) -> int:
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def find_obsolete_models(model_root: str | Path) -> list[ObsoleteModel]:
    root = Path(model_root)
    found = []
    for parts, name in OBSOLETE_MODELS:
        path = root.joinpath(*parts)
        if path.is_dir():
            found.append(ObsoleteModel(name, path, _folder_size(path)))
    return found


def remove_obsolete_models(model_root: str | Path, items: list[ObsoleteModel] | None = None) -> tuple[int, list[str]]:
    """Löscht ausschließlich die bekannten Ordner unterhalb des Modellordners. Gibt (Bytes, Fehler) zurück."""
    root = Path(model_root).resolve()
    allowed = {root.joinpath(*parts).resolve() for parts, _ in OBSOLETE_MODELS}
    freed, errors = 0, []
    for item in (items if items is not None else find_obsolete_models(root)):
        target = Path(item.path).resolve()
        if target not in allowed:          # Sicherheitsnetz: niemals etwas anderes löschen
            errors.append(f"{item.name}: Pfad nicht freigegeben")
            continue
        try:
            shutil.rmtree(target)
            freed += item.size_bytes
        except OSError as exc:
            errors.append(f"{item.name}: {exc}")
    experimental = root / "Mastering" / "Experimental"
    for folder in (experimental, experimental.parent):      # leere Hüllordner mit aufräumen
        try:
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        except OSError:
            pass
    return freed, errors


def size_label(size_bytes: int) -> str:
    return f"{size_bytes / 1_073_741_824:.2f} GB" if size_bytes >= 1_073_741_824 else f"{size_bytes / 1_048_576:.0f} MB"
