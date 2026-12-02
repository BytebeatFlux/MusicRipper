from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from core.sonicmaster_client import SonicMasterClient

_CLIENT: SonicMasterClient | None = None


def _prompt_for_profile(profile: str, intensity: float, custom_prompt: str = "") -> str:
    """Build a source-faithful mastering prompt with explicit preservation constraints."""
    base = (
        "Professionally restore and master this existing stereo music mix. "
        "The source mix is the reference and must remain recognizably the same recording. "
        "Preserve the original tonal balance, vocal presence, instrument levels, center image, stereo correlation, "
        "low-mid body, upper-mid clarity, high-frequency detail, transient shape and musical dynamics. "
        "Do not create an exaggeratedly wide stereo image or change the phase relationship. "
        "Do not attenuate the 1–4 kHz presence range unless a clearly audible defect requires it. "
        "Do not boost bass, cut highs, add reverb, de-ess, compress or limit by default. "
        "Do not add, remove, replace or rearrange musical content. Preserve composition, melody, arrangement, "
        "instruments, vocals, rhythm, tempo and timing exactly. "
        "Make only subtle technical restoration where clearly needed; favor transparency over audible transformation."
    )
    profiles = {
        "auto": "Use automatic reference-preserving restoration. Correct only clear technical defects; otherwise leave the mix unchanged.",
        "neutral": "Preserve the source frequency balance and stereo image as closely as possible; avoid creative remastering.",
        "bass": "Improve bass definition only slightly, preserving the original bass-to-kick balance and avoiding boominess.",
        "clarity": "Improve vocal and instrument intelligibility gently; preserve the original upper-mid presence and avoid harshness.",
        "smooth": "Reduce only obvious harshness without suppressing vocal articulation, transients or air.",
        "warm": "Add very subtle body only if the source is objectively thin; do not muddy low mids or alter the tonal reference.",
        "streaming": "Prepare a technically clean source-faithful master; final loudness and true-peak finishing are handled by MusicRipper.",
        "wide": "Preserve the existing stereo image. Only make a small correction if a clear image defect is detected; maintain mono compatibility.",
        "vocal": "Improve vocal intelligibility without lowering the 1–4 kHz presence range of the vocal or moving the vocal unnaturally forward.",
        "punch": "Preserve transients, groove and punch. Do not use heavy compression or pumping.",
    }
    level = "very subtle" if intensity < 0.4 else "subtle" if intensity < 0.7 else "moderate, never aggressive"
    sections = [base, profiles.get(profile, profiles["auto"]), f"Processing intensity: {level}."]
    custom = (custom_prompt or "").strip()
    if custom:
        sections.append("Additional user direction (must not override source-preservation constraints): " + custom[:700])
    return " ".join(sections)


def run_sonicmaster_mastering(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    profile: str = "auto",
    intensity: float = 0.5,
    target_lufs: float = -14.0,
    true_peak_db: float = -1.5,
    mp3_bitrate: str = "320k",
    dynamics_mode: str = "preserve",
    bass_db: float = 0.0,
    low_mid_db: float = 0.0,
    presence_db: float = 0.0,
    air_db: float = 0.0,
    stereo_width: float = 1.0,
    low_cut: bool = False,
    inference_steps: int = 20,
    custom_prompt: str = "",
    quality_guard: bool = True,
    keep_ai_candidate: bool = False,
    output_name: str | None = None,
    status_callback: Callable[[str], None] | None = None,
) -> dict[str, Path]:
    """Run local SonicMaster and then transparent DSP peak/loudness/export finishing."""
    global _CLIENT
    source = Path(input_path).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Eingabedatei nicht gefunden: {source}")
    if inference_steps not in {10, 15, 20}:
        raise ValueError("KI-Qualitätsschritte müssen 10, 15 oder 20 sein.")
    destination.mkdir(parents=True, exist_ok=True)
    report = status_callback or (lambda _message: None)

    if _CLIENT is None or _CLIENT.process is None or _CLIENT.process.poll() is not None:
        report("Starte isolierte SonicMaster-Laufzeit und lade die lokalen KI-Modelle ...")
        _CLIENT = SonicMasterClient(status_callback=report)

    temporary_dir = Path(tempfile.mkdtemp(prefix=".sonicmaster_work_", dir=str(destination)))
    ai_output = temporary_dir / "ai_restored.wav"
    try:
        prompt = _prompt_for_profile(profile, float(intensity), custom_prompt)
        ai_result = _CLIENT.process_audio(
            source, ai_output, prompt=prompt, steps=inference_steps,
            status_callback=report,
        )
        if not ai_output.is_file() or ai_output.stat().st_size <= 44:
            raise RuntimeError("SonicMaster hat keine gültige WAV-Datei erzeugt.")

        report("KI-Restaurierung abgeschlossen · prüfe Klangtreue gegen das Original ...")
        from core.mastering import _mix_metrics, assess_reference_preservation, master_audio
        source_metrics = _mix_metrics(source)
        candidate_metrics = _mix_metrics(ai_output)
        quality_check = assess_reference_preservation(source_metrics, candidate_metrics)
        use_ai_candidate = not quality_guard or bool(quality_check["passed"])
        candidate_copy: Path | None = None
        if not use_ai_candidate:
            quality_check["action"] = "source_fallback"
            report(
                "KI-Klangtreueprüfung: deutliche Abweichung vom Original erkannt. "
                "Sichere Master-Ausgabe wird aus der unveränderten Quelle erstellt."
            )
            if keep_ai_candidate:
                candidate_dir = destination / "KI-Kandidaten"
                candidate_dir.mkdir(parents=True, exist_ok=True)
                candidate_copy = candidate_dir / f"{(output_name or source.stem)}_SonicMaster_Kandidat.wav"
                shutil.copy2(ai_output, candidate_copy)
        else:
            quality_check["action"] = "ai_candidate_accepted"
            report("KI-Klangtreueprüfung bestanden · verwende den KI-Master-Kandidaten.")

        mastering_source = ai_output if use_ai_candidate else source
        # If the neural candidate is rejected, the source goes through a minimal
        # user-controlled DSP finish. This avoids shipping a technically measured
        # but audibly degraded generative result as the final master.
        dsp_profile = "neutral" if use_ai_candidate else profile
        dsp_intensity = 0.0 if use_ai_candidate else float(intensity)
        result = master_audio(
            mastering_source, destination,
            profile=dsp_profile, intensity=dsp_intensity,
            target_lufs=target_lufs, true_peak_db=true_peak_db,
            output_name=output_name or source.stem,
            mp3_bitrate=mp3_bitrate,
            dynamics_mode=dynamics_mode,
            bass_db=bass_db, low_mid_db=low_mid_db,
            presence_db=presence_db, air_db=air_db,
            stereo_width=stereo_width, auto_eq=False,
            low_cut=low_cut, status_callback=report,
        )
        report_path = Path(result["report"])
        try:
            data = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data["mastering_engine"] = (
            "SonicMaster neural AI + local DSP finishing" if use_ai_candidate
            else "Source-preserving DSP fallback (SonicMaster candidate rejected by quality guard)"
        )
        data["sonicmaster_prompt"] = prompt
        data["sonicmaster_steps"] = inference_steps
        data["sonicmaster_device"] = ai_result.get("device", "CPU")
        data["sonicmaster_chunks"] = ai_result.get("chunks")
        data["ai_quality_guard_enabled"] = bool(quality_guard)
        data["ai_quality_check"] = quality_check
        data["ai_source_metrics"] = source_metrics
        data["ai_candidate_metrics"] = candidate_metrics
        data["ai_candidate_saved_to"] = str(candidate_copy) if candidate_copy else None
        data["mastering_source_used"] = str(mastering_source) if not use_ai_candidate else "SonicMaster-Kandidat"
        data["note"] = (
            "MusicRipper prüft den SonicMaster-Kandidaten gegen die Quellaufnahme. Bei deutlicher "
            "Frequenz-, Stereo- oder Dynamikabweichung wird der Kandidat nicht als finaler Master verwendet; "
            "stattdessen wird die Originalquelle transparent mit den gewählten DSP-/Lautheitseinstellungen "
            "gerendert. Das Original bleibt immer unverändert. Ein technischer Guard ersetzt nicht den Hörvergleich."
        )
        report_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        result["compute_device"] = (
            "CUDA-GPU · SonicMaster" if str(ai_result.get("device", "cpu")).lower() == "cuda"
            else "CPU · SonicMaster (offizielle Laufzeit unterstützt CUDA/CPU)"
        )
        result["ai_quality_check"] = quality_check
        if candidate_copy:
            result["ai_candidate"] = candidate_copy
        return result
    finally:
        shutil.rmtree(temporary_dir, ignore_errors=True)


def close_sonicmaster() -> None:
    """Unload the isolated model process and release its RAM."""
    global _CLIENT
    client, _CLIENT = _CLIENT, None
    if client is not None:
        client.close()
