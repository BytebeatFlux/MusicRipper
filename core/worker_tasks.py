from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Callable


_RESOLVED_DEMUCS_PROVIDER: str | None = None


def cleanup_skipped_output(task: str, output_dir: str | Path) -> None:
    """Remove a skipped task's partial output while preserving reusable MIDI stems."""
    directory = Path(output_dir)
    if not directory.exists():
        return
    if task == "midi":
        # MIDI lives beside its prepared six-stem cache; the latter is an input
        # for a future retry or score-export phase, not disposable MIDI output.
        for child in directory.iterdir():
            if child.name == "_source_stems":
                continue
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                try:
                    child.unlink(missing_ok=True)
                except OSError:
                    pass
        return
    shutil.rmtree(directory, ignore_errors=True)


def _write_chord_timeline(output_dir: Path, data: dict) -> None:
    """Akkorde mit Zeitstempeln als lesbare Textdatei (zum Mitspielen/Prüfen)."""
    segments = data.get("chord_segments") or []
    if not segments:
        return
    lines = [f"Tonart: {data.get('key', '?')} · Tempo: {data.get('bpm', '?')} BPM · Takt: {data.get('meter', '?')}", ""]
    for segment in segments:
        start = float(segment.get("start_seconds", 0.0))
        lines.append(f"{int(start // 60):02d}:{start % 60:05.2f}  Takt {segment.get('bar', '?'):>3}  {segment.get('chord', '')}")
    (output_dir / "akkorde.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_daw_midi(song_dir: Path, data: dict, report) -> None:
    """Falls MIDI vorhanden ist: Kopie mit erkanntem Tempo und Taktart für DAWs."""
    source = song_dir / "MIDI" / "melody_chords.mid"
    bpm = data.get("bpm")
    if not source.is_file() or not bpm:
        return
    try:
        from core.midi_tools import retempo_midi
        target = retempo_midi(source, source.with_name("melody_chords_DAW.mid"),
                              float(bpm), str(data.get("meter") or "4/4"))
        report(f"DAW-MIDI mit {float(bpm):.1f} BPM geschrieben: {target.name}")
    except Exception as exc:  # Zusatzfunktion darf die Analyse nie scheitern lassen
        report(f"DAW-MIDI konnte nicht erzeugt werden: {exc}")


def execute_task(task: str, job: dict, options: dict, report: Callable[[str], None]):
    """Execute one local task. Imported only inside the model-specific worker."""
    if task == "_selftest_sleep":   # Testhaken für Worker-/Skip-/Cancel-Tests (kein Nutzerfeature)
        import time
        time.sleep(float(job.get("sleep", 0.0)))
        report("selftest")
        return {"slept": float(job.get("sleep", 0.0))}
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8:replace")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"
    if options.get("allow_model_download", False):
        os.environ.pop("HF_HUB_OFFLINE", None)
    else:
        os.environ["HF_HUB_OFFLINE"] = "1"

    wav_path = Path(job.get("wav_path") or job["source_path"])
    output_dir = Path(job["output_dir"])
    provider_mode = options.get("provider_mode", "recommended")

    if task in {"stems", "midi_stems"}:
        # Do not hard-require ONNX here: separate_song can switch to the
        # independent PyTorch CPU engine if the DirectML runtime is broken.
        from core.hardware import detect_hardware, recommended_demucs_provider
        from core.stems import separate_song

        global _RESOLVED_DEMUCS_PROVIDER
        if provider_mode == "cpu":
            provider = "cpu"
        elif provider_mode == "directml":
            provider = "dml"
        else:
            if _RESOLVED_DEMUCS_PROVIDER is None:
                hardware = detect_hardware()
                _RESOLVED_DEMUCS_PROVIDER = recommended_demucs_provider(
                    hardware.gpu_names, hardware.onnx_providers
                )
            provider = _RESOLVED_DEMUCS_PROVIDER
        if os.environ.get("MUSICRIPPER_DEMUCS_CPU_FALLBACK") == "1":
            provider = "cpu"
        model_name = options.get("stem_model", "htdemucs_ft") if task == "stems" else "htdemucs_6s"
        report(f"Lade/verwende {model_name} · Rechenmodus {provider}")
        # Internal MIDI preparation is independent of public stem exports.
        from core.stem_selection import outputs_for_separation_task
        selected_outputs, keep_vocals_internal = outputs_for_separation_task(
            task, options.get("stem_outputs") or (),
            preserve_vocals_internal=bool(options.get("stem_keep_vocals_internal", False)),
        )
        result = separate_song(
            wav_path, output_dir, model_name=model_name, providers=provider,
            engine=options.get("stem_engine", "torch"),
            allow_model_download=bool(options.get("allow_model_download", False)),
            status_callback=report,
            ram_reserve_gb=float(options.get("ram_reserve_gb", 6.0)),
            requested_outputs=selected_outputs,
            preserve_vocals_internal=keep_vocals_internal,
        )
        actual_provider = result.used_provider
        if actual_provider in {"dml", "directml", "DmlExecutionProvider"}:
            gpu_name = "AMD-/DirectML-GPU"
            try:
                hardware = detect_hardware()
                gpu_name = next((name for name in hardware.gpu_names
                                 if any(token in name.lower() for token in ("radeon", "amd", "nvidia", "geforce"))), gpu_name)
            except Exception:
                pass
            device_label = f"{gpu_name} · DirectML"
        elif actual_provider in {"cuda", "CUDAExecutionProvider"}:
            device_label = "NVIDIA-GPU · CUDA"
        else:
            device_label = "CPU · PyTorch" + (" (ONNX-Fallback)" if result.fallback_reason else "")
        report(f"Tatsächlich verwendet: {device_label}")
        return {"model_name": result.model_name, "output_dir": str(result.output_dir),
                "used_provider": actual_provider, "compute_device": device_label,
                "fallback_reason": result.fallback_reason}

    if task == "midi":
        from core.model_downloads import download_catalog_model, model_download_state
        ready, _size, detail = model_download_state("basic_pitch")
        if not ready:
            if not options.get("allow_model_download", False):
                raise RuntimeError(
                    "Das Basic-Pitch-ONNX-Modell fehlt oder ist nicht gültig. "
                    "Bitte den Download in der Modellverwaltung bestätigen. " + detail
                )
            report("Basic-Pitch-Modell fehlt. Lade es nach deiner vorherigen Zustimmung separat herunter ...")
            download_catalog_model("basic_pitch", status_callback=report)

        from core.midi_synth import process_midi_pipeline
        precomputed = job.get("precomputed_stem_dir")
        if not precomputed or not Path(precomputed).is_dir():
            raise RuntimeError("Die vorbereiteten 6-Stem-Quelldateien für MIDI fehlen.")
        report("Lade lokal geprüftes Basic-Pitch-Modell und analysiere vorbereitete Instrumentenspuren ...")
        result = process_midi_pipeline(
            wav_path, output_dir, stem_assisted=True,
            precomputed_stem_dir=precomputed, status_callback=report,
        )
        report("Tatsächlich verwendet: CPU · Basic Pitch")
        return {"midi_path": str(result.midi_path), "detected_notes": result.detected_notes,
                "compute_device": "CPU · Basic Pitch"}

    if task == "analysis":
        from core.analysis import analyze_audio
        result = analyze_audio(wav_path)
        data = result.to_dict()
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "analyse.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        _write_chord_timeline(output_dir, data)
        _write_daw_midi(Path(job["song_dir"]), data, report)
        data["compute_device"] = "CPU · Musikanalyse"
        report("Tatsächlich verwendet: CPU · Musikanalyse")
        return data

    if task == "score_ai":
        from core.partitur_ai import transcribe_to_midi
        from core.score_export import export_score_bundle
        score_model = options.get("score_model", "muscriptor_medium")
        model_size = "small" if score_model.endswith("small") else "medium"
        midi_path = output_dir / f"{Path(job['source_path']).stem}_MuScriptor.mid"
        transcribe_to_midi(wav_path, midi_path, model_size=model_size, status_callback=report)
        analysis_data = job.get("analysis_data") or {}
        export_score_bundle(midi_path, output_dir, analysis_data, title=Path(job["song_dir"]).name)
        report("Tatsächlich verwendet: CPU · MuScriptor (derzeit kein AMD-GPU-Backend)")
        return {"midi_path": str(midi_path),
                "compute_device": "CPU · MuScriptor"}

    if task == "score_export":
        from core.score_export import export_score_bundle
        midi_path = Path(job["midi_path"])
        analysis_data = job.get("analysis_data") or {}
        files = export_score_bundle(midi_path, output_dir, analysis_data,
                                    title=Path(job["song_dir"]).name)
        report("Tatsächlich verwendet: CPU · Partitur-Export")
        return {**{key: str(value) for key, value in files.items()},
                "compute_device": "CPU · Partitur-Export"}

    if task == "mastering_ai":
        from core.sonicmaster_pipeline import run_sonicmaster_mastering
        result = run_sonicmaster_mastering(
            Path(job.get("master_wav_path") or wav_path), output_dir,
            profile=options.get("mastering_mode", "auto"),
            intensity=float(options.get("mastering_intensity", 0.5)),
            target_lufs=float(options.get("mastering_target_lufs", -14.0)),
            true_peak_db=float(options.get("mastering_true_peak_db", -1.5)),
            mp3_bitrate=options.get("mastering_mp3_bitrate", "320k"),
            dynamics_mode=options.get("mastering_dynamics_mode", "preserve"),
            bass_db=float(options.get("mastering_bass_db", 0.0)),
            low_mid_db=float(options.get("mastering_low_mid_db", 0.0)),
            presence_db=float(options.get("mastering_presence_db", 0.0)),
            air_db=float(options.get("mastering_air_db", 0.0)),
            stereo_width=float(options.get("mastering_stereo_width", 1.0)),
            low_cut=bool(options.get("mastering_low_cut", False)),
            inference_steps=int(options.get("mastering_ai_steps", 20)),
            custom_prompt=options.get("mastering_ai_custom_prompt", ""),
            quality_guard=bool(options.get("mastering_quality_guard", True)),
            keep_ai_candidate=bool(options.get("mastering_keep_ai_candidate", False)),
            output_name=Path(job["song_dir"]).name, status_callback=report,
        )
        device = str(result.get("compute_device", "CPU · SonicMaster"))
        report(f"Tatsächlich verwendet: {device}")
        return {key: str(value) if not isinstance(value, str) else value for key, value in result.items()}

    if task == "mastering_damp":
        from core.damp_mastering import run_damp_mastering
        report("DAMP ML: Prüfe die lokal installierte DAMP-Laufzeit und den Soundqualitäts-Cache ...")
        result = run_damp_mastering(
            Path(job.get("master_wav_path") or wav_path), output_dir,
            target_lufs=float(options.get("mastering_target_lufs", -14.0)),
            true_peak_db=float(options.get("mastering_true_peak_db", -1.5)),
            mp3_bitrate=options.get("mastering_mp3_bitrate", "320k"),
            output_name=Path(job["song_dir"]).name,
            allow_model_download=False,
            intensity=float(options.get("mastering_intensity", 0.5)),
            status_callback=report,
        )
        report("Tatsächlich verwendet: CPU · DAMP mastering5 (ML-Soundqualitätsbewertung)")
        return {key: str(value) if not isinstance(value, str) else value for key, value in result.items()}

    if task == "mastering":
        from core.mastering import master_audio
        result = master_audio(
            Path(job.get("master_wav_path") or wav_path), output_dir,
            profile=options.get("mastering_mode", "auto"),
            intensity=float(options.get("mastering_intensity", 0.65)),
            target_lufs=float(options.get("mastering_target_lufs", -14.0)),
            true_peak_db=float(options.get("mastering_true_peak_db", -1.5)),
            mp3_bitrate=options.get("mastering_mp3_bitrate", "320k"),
            dynamics_mode=options.get("mastering_dynamics_mode", "preserve"),
            bass_db=float(options.get("mastering_bass_db", 0.0)),
            low_mid_db=float(options.get("mastering_low_mid_db", 0.0)),
            presence_db=float(options.get("mastering_presence_db", 0.0)),
            air_db=float(options.get("mastering_air_db", 0.0)),
            stereo_width=float(options.get("mastering_stereo_width", 1.0)),
            auto_eq=bool(options.get("mastering_auto_eq", True)),
            low_cut=bool(options.get("mastering_low_cut", False)),
            reference_path=options.get("mastering_reference_path") or None,
            reference_match_loudness=bool(options.get("mastering_reference_match_loudness", True)),
            reference_match_width=bool(options.get("mastering_reference_match_width", True)),
            output_name=Path(job["song_dir"]).name, status_callback=report,
        )
        report("Tatsächlich verwendet: CPU · lokales DSP-Mastering")
        return {**{key: str(value) for key, value in result.items()},
                "compute_device": "CPU · DSP-Mastering"}

    if task == "transcription":
        from core.transcription import transcribe_audio
        transcription_source = job.get("audio_source_path") or job["source_path"]
        if options.get("transcription_use_vocals", True):
            stem_root = Path(job.get("song_dir", output_dir)) / "Stemtrennung"
            vocals_candidates = (stem_root / "vocals.wav", stem_root / "_internal" / "vocals.wav")
            vocals_path = next((candidate for candidate in vocals_candidates
                                if candidate.is_file() and candidate.stat().st_size > 0), None)
            if vocals_path is not None:
                transcription_source = str(vocals_path)
                visibility = "interne Gesangsspur" if vocals_path.parent.name == "_internal" else "Gesangsspur"
                report(f"Transkription: Verwende {visibility} statt vollständigem Mix.")
            else:
                report("Transkription: Keine vorbereitete Gesangsspur gefunden; verwende den vollständigen Mix.")
        language = options.get("transcription_language", "de")
        result = transcribe_audio(
            transcription_source, output_dir,
            model_name=options.get("whisper_model", "large-v3-turbo"),
            engine=options.get("transcription_engine", "whisper"),
            language=None if language == "auto" else language,
            allow_model_download=bool(options.get("allow_model_download", False)),
            status_callback=report,
        )
        report(f"Tatsächlich verwendet: CPU · {options.get('transcription_engine', 'whisper')} · Sprache {language or 'auto'}")
        engine_label = "Qwen3-ASR" if str(options.get("transcription_engine", "whisper")).startswith("qwen") else "Whisper"
        return {"txt": str(result[0]), "srt": str(result[1]),
                "compute_device": f"CPU · {engine_label}"}

    raise ValueError(f"Unbekannter Worker-Task: {task}")


def phase_worker_main(connection, status_queue, cancel_flag, skip_flag, pause_flag):
    """Persistent child process; a model's runtime/session cache survives jobs in one phase."""
    try:
        while True:
            if not connection.poll(0.2):
                continue
            command = connection.recv()
            if command.get("action") == "close":
                break
            if command.get("action") != "run_phase":
                continue

            stage_id = command["stage_id"]
            task = command["task"]
            jobs = command["jobs"]
            options = command.get("options", {})
            status_queue.put(("phase_started", stage_id, len(jobs)))
            if task in {"stems", "midi_stems"}:
                # A prior DirectML OOM is sticky only for the remainder of that
                # phase. A later user-started phase gets a fresh GPU preflight.
                os.environ.pop("MUSICRIPPER_DEMUCS_CPU_FALLBACK", None)

            for index, job in enumerate(jobs, start=1):
                if cancel_flag.is_set():
                    status_queue.put(("phase_cancelled", stage_id))
                    break
                if skip_flag.is_set():
                    skip_flag.clear()
                    status_queue.put(("song_skipped", job["source_path"], stage_id))
                    continue
                while not pause_flag.is_set():
                    if cancel_flag.is_set():
                        break
                    import time
                    time.sleep(0.1)
                if cancel_flag.is_set():
                    status_queue.put(("phase_cancelled", stage_id))
                    break

                source = job["source_path"]
                status_queue.put(("song_start", source, stage_id, index, len(jobs)))
                status_queue.put(("status", f"{Path(source).name}: {stage_id} · {index}/{len(jobs)}"))

                def report(message: str, _source=source, _stage=stage_id):
                    status_queue.put(("status", f"{Path(_source).name} · {_stage}: {message}"))

                try:
                    result = execute_task(task, job, options, report)
                    if skip_flag.is_set():
                        skip_flag.clear()
                        cleanup_skipped_output(task, job["output_dir"])
                        status_queue.put(("song_skipped", source, stage_id))
                    else:
                        status_queue.put(("song_done", source, stage_id, result))
                except BaseException as exc:
                    if skip_flag.is_set():
                        skip_flag.clear()
                        cleanup_skipped_output(task, job["output_dir"])
                        status_queue.put(("song_skipped", source, stage_id))
                    else:
                        status_queue.put(("song_error", source, stage_id,
                                          f"{type(exc).__name__}: {exc}"))

            status_queue.put(("phase_done", stage_id))
    except (EOFError, BrokenPipeError, OSError):
        pass
    finally:
        try:
            from core.sonicmaster_pipeline import close_sonicmaster
            close_sonicmaster()
        except Exception:
            pass
        try:
            connection.close()
        except Exception:
            pass
