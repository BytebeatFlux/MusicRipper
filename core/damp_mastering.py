from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from core.audio_io import get_ffmpeg_path
from core.damp_manager import damp_install_status


class DampMasteringError(RuntimeError):
    """Raised when the optional DAMP ML mastering engine cannot render a master."""


def run_damp_mastering(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    target_lufs: float = -14.0,
    true_peak_db: float = -1.5,
    mp3_bitrate: str = "320k",
    output_name: str | None = None,
    allow_model_download: bool = False,
    intensity: float = 0.5,
    status_callback: Callable[[str], None] | None = None,
) -> dict[str, Path | str]:
    """Run DAMP's ML-scored mastering search, then MusicRipper's final export.

    DAMP mastering5 searches processing parameters using a pre-trained sound-quality
    model. It is not a generative audio model. The original source is never modified.
    """
    report = status_callback or (lambda _message: None)
    source = Path(input_path).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Eingabe für DAMP nicht gefunden: {source}")
    if not -20.0 <= float(target_lufs) <= -9.0:
        raise ValueError("DAMP-Ziel-Lautheit muss zwischen -20 und -9 LUFS liegen.")
    if not -3.0 <= float(true_peak_db) <= 0.0:
        raise ValueError("DAMP-True-Peak-Grenze muss zwischen -3 und 0 dBTP liegen.")
    if mp3_bitrate not in {"192k", "256k", "320k"}:
        raise ValueError("MP3-Bitrate muss 192k, 256k oder 320k sein.")

    current = damp_install_status()
    if not current["installed"]:
        if not allow_model_download:
            raise DampMasteringError(
                "DAMP ML ist noch nicht installiert. Öffne Einstellungen → Modelle und wähle "
                "bei DAMP ML Mastering 'Einrichten'."
            )
        report("DAMP ML fehlt · beginne den ausdrücklich freigegebenen Download ...")
        from core.damp_manager import install_damp
        install_damp(status_callback=report)
        current = damp_install_status()
    if not current["installed"]:
        raise DampMasteringError("DAMP ML ist nach der Einrichtung nicht vollständig verfügbar.")

    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise DampMasteringError("FFmpeg wurde nicht gefunden. DAMP wird ohne automatische Zusatzdownloads gestartet.")

    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".damp_ml_work_", dir=str(destination)) as temp_name:
        temp_dir = Path(temp_name)
        candidate = temp_dir / "damp_ml_candidate.wav"
        root = Path(current["root"])
        executable = Path(current["executable"])
        quality_cache = Path(current["quality_cache"])
        try:
            cache_arg = str(quality_cache.relative_to(root)).replace("\\", "/")
        except ValueError:
            cache_arg = str(quality_cache)

        command = [
            str(executable),
            f"--input={source}",
            f"--output={candidate}",
            "--mastering=true",
            "--mastering_mode=mastering5",
            f"--sound_quality2_cache={cache_arg}",
            "--reference_mode=loudness",
            f"--reference={float(target_lufs):.2f}",
            "--ceiling_mode=true_peak",
            f"--ceiling={float(true_peak_db):.2f}",
            "--true_peak_oversample=4",
            "--bit_depth=24",
            "--output_format=wav",
            f"--mastering5_mastering_level={max(0.1, min(1.0, float(intensity))):.2f}",
            f"--worker_count={max(1, min(6, (os.cpu_count() or 4) - 1))}",
            f"--ffmpeg={ffmpeg}",
            "--ffmpeg_auto_download=false",
        ]
        report("DAMP ML: Analysiere den Song und bereite die Klangqualitäts-Optimierung vor ...")
        report("DAMP ML: Suche nach passenden EQ-, Dynamik- und Limiter-Parametern. Dieser Schritt kann CPU-intensiv sein.")
        try:
            process = subprocess.Popen(
                command, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            recent_lines: list[str] = []
            if process.stdout is not None:
                for raw in process.stdout:
                    line = raw.strip()
                    if not line:
                        continue
                    recent_lines.append(line)
                    recent_lines = recent_lines[-12:]
                    report("DAMP ML: " + line[-260:])
            return_code = process.wait()
        except OSError as exc:
            raise DampMasteringError(f"DAMP konnte nicht gestartet werden: {exc}") from exc
        if return_code != 0:
            detail = "\n".join(recent_lines[-8:]) if "recent_lines" in locals() else ""
            raise DampMasteringError(
                f"DAMP ML ist mit Exitcode {return_code} abgebrochen. {detail}".strip()
            )
        if not candidate.is_file() or candidate.stat().st_size <= 44:
            raise DampMasteringError("DAMP ML hat keine gültige WAV-Ausgabe erzeugt.")

        report("DAMP ML: Klangoptimierung abgeschlossen · kontrolliere jetzt Ziellautheit und True Peak ...")
        from core.mastering import master_audio
        result = master_audio(
            candidate, destination,
            profile="neutral", intensity=0.0,
            target_lufs=float(target_lufs), true_peak_db=float(true_peak_db),
            output_name=output_name or source.stem,
            mp3_bitrate=mp3_bitrate,
            dynamics_mode="preserve",
            bass_db=0.0, low_mid_db=0.0, presence_db=0.0, air_db=0.0,
            stereo_width=1.0, auto_eq=False, low_cut=False,
            status_callback=report,
        )

    report_path = Path(result["report"])
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data["mastering_engine"] = "DAMP mastering5 · ML-Sound-Quality-Optimierung + MusicRipper-Export"
    data["damp_version"] = current.get("version", "")
    data["damp_mode"] = "mastering5"
    data["damp_model_description"] = (
        "Differential-Evolution-Suche über Mastering-Parameter, bewertet mit einem vortrainierten "
        "ML-Sound-Quality-Modell. DAMP erzeugt keine neuen musikalischen Inhalte."
    )
    data["damp_license"] = "AGPL-3.0 · separat installierte externe Laufzeit"
    report_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    report("DAMP ML: WAV, vollständige MP3, 3-Minuten-Vorschau und Prüfbericht gespeichert.")
    return {key: (str(value) if isinstance(value, Path) else value) for key, value in result.items()} | {
        "compute_device": "CPU · DAMP ML mastering5",
        "mastering_engine": "damp_ml",
    }
