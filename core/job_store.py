from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _default_store_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home()))
    return base / "MusicRipper" / "jobs"


class JobStore:
    """Small atomic JSON journal for pipeline recovery and auditability."""

    def __init__(self, directory: str | Path | None = None):
        self.directory = Path(directory) if directory else _default_store_dir()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.job_id: str | None = None
        self.path: Path | None = None
        self.data: dict[str, Any] = {}

    def create(self, sources: list[str], tasks: list[str], output_root: str) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.job_id = f"{stamp}_{uuid.uuid4().hex[:8]}"
        self.path = self.directory / f"{self.job_id}.json"
        self.data = {
            "job_id": self.job_id,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            "status": "running",
            "output_root": output_root,
            "tasks": list(tasks),
            "current_stage": None,
            "songs": {
                source: {"status": "waiting", "output_dir": None, "completed_stages": [], "error": None}
                for source in sources
            },
        }
        self._save()
        return self.job_id

    def set_output(self, source: str, output_dir: str) -> None:
        self.data["songs"][source]["output_dir"] = output_dir
        self._save()

    def set_stage(self, stage_id: str | None) -> None:
        self.data["current_stage"] = stage_id
        self._save()

    def set_song_status(self, source: str, status: str, *, error: str | None = None) -> None:
        if source in self.data.get("songs", {}):
            self.data["songs"][source]["status"] = status
            self.data["songs"][source]["error"] = error
            self._save()

    def complete_stage(self, source: str, stage_id: str) -> None:
        song = self.data.get("songs", {}).get(source)
        if song is not None and stage_id not in song["completed_stages"]:
            song["completed_stages"].append(stage_id)
            self._save()

    def finish(self, *, cancelled: bool = False, errors: list[str] | None = None) -> None:
        self.data["status"] = "cancelled" if cancelled else ("completed_with_errors" if errors else "completed")
        self.data["errors"] = list(errors or [])
        self.data["current_stage"] = None
        self._save()

    def _save(self) -> None:
        if self.path is None:
            return
        self.data["updated_utc"] = datetime.now(timezone.utc).isoformat()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix="job_", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        finally:
            try:
                Path(temp_name).unlink(missing_ok=True)
            except OSError:
                pass

    @classmethod
    def find_incomplete(cls, directory: str | Path | None = None) -> list[dict[str, Any]]:
        root = Path(directory) if directory else _default_store_dir()
        found: list[dict[str, Any]] = []
        if not root.exists():
            return found
        for path in sorted(root.glob("*.json"), reverse=True):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                if item.get("status") == "running":
                    item["journal_path"] = str(path)
                    found.append(item)
            except (OSError, ValueError, TypeError):
                continue
        return found


def claim_interrupted_jobs(directory: str | Path | None = None) -> list[dict[str, Any]]:
    """Markiere beim Programmstart alle noch als "running" geführten Journale als unterbrochen.

    Beim Start kann kein Auftrag laufen; ein "running"-Journal stammt also aus einem
    Absturz, einem Stromausfall oder einem hart beendeten Programm. Die Journale werden
    auf "interrupted" gesetzt, damit sie nur einmal angeboten werden.
    """
    claimed: list[dict[str, Any]] = []
    for item in JobStore.find_incomplete(directory):
        path = Path(item["journal_path"])
        item["status"] = "interrupted"
        try:
            payload = {k: v for k, v in item.items() if k != "journal_path"}
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            continue
        claimed.append(item)
    return claimed


def resumable_sources(job: dict[str, Any]) -> list[str]:
    """Quelldateien eines unterbrochenen Auftrags, die noch existieren und nicht fertig sind."""
    result: list[str] = []
    for source, info in (job.get("songs") or {}).items():
        if info.get("status") == "completed":
            continue
        if Path(source).is_file():
            result.append(source)
    return result


def prune_old_journals(directory: str | Path | None = None, *, keep_days: int = 60) -> int:
    """Lösche abgeschlossene Journale, die älter als ``keep_days`` Tage sind."""
    import time

    root = Path(directory) if directory else _default_store_dir()
    if not root.exists():
        return 0
    cutoff = time.time() - keep_days * 86400
    removed = 0
    for path in root.glob("*.json"):
        try:
            if path.stat().st_mtime >= cutoff:
                continue
            status = json.loads(path.read_text(encoding="utf-8")).get("status")
            if status in {"completed", "completed_with_errors", "cancelled", "interrupted"}:
                path.unlink()
                removed += 1
        except (OSError, ValueError, TypeError):
            continue
    return removed
