from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import soundfile as sf
from scipy.signal import welch

from core.audio_io import get_ffmpeg_path


PROFILES = {
    "auto": "Auto-Master (transparent & Analyse)",
    "neutral": "Transparent / Referenz bewahren",
    "bass": "Mehr Bass",
    "clarity": "Mehr Klarheit",
    "smooth": "Glättung",
    "warm": "Wärmerer Klang",
    "streaming": "Streaming / Lautheit",
    "wide": "Stereo-Breite",
    "vocal": "Stimme nach vorn",
    "punch": "Mehr Punch",
    "reference": "Referenz-Klang angleichen",
}


class MasteringError(RuntimeError):
    """Raised when the local mastering render fails."""


def _mix_metrics(source: str | Path) -> dict[str, float]:
    """Measure a track with bounded RAM and a correctly scaled frequency axis.

    The previous implementation thinned the samples but kept the original sample
    rate. That multiplied measured frequencies by the thinning factor and made the
    automatic EQ decisions invalid. Here peak/RMS are accumulated in small blocks,
    while the spectral analysis samples three short windows across the whole song.
    """
    source = Path(source)
    info = sf.info(str(source))
    if info.frames <= 0:
        raise MasteringError("Audiodatei ist leer.")

    # Stream through the whole file in small blocks to avoid loading a long song
    # into RAM merely for a basic peak/RMS analysis.
    total_sq = 0.0
    sample_count = 0
    peak = 0.0
    block_frames = max(1, int(info.samplerate * 5))
    with sf.SoundFile(str(source), mode="r") as handle:
        while True:
            block = handle.read(block_frames, dtype="float32", always_2d=True)
            if block.size == 0:
                break
            peak = max(peak, float(np.max(np.abs(block))))
            total_sq += float(np.sum(np.square(block, dtype=np.float64)))
            sample_count += int(block.size)
    rms = float(np.sqrt(total_sq / max(1, sample_count)))

    # Use up to three 20-second windows: start, middle and end. This captures
    # arrangement changes without retaining the full source audio in memory.
    window_frames = min(info.frames, int(info.samplerate * 20))
    starts = sorted({
        0,
        max(0, (info.frames - window_frames) // 2),
        max(0, info.frames - window_frames),
    })
    mono_windows: list[np.ndarray] = []
    stereo_windows: list[np.ndarray] = []
    with sf.SoundFile(str(source), mode="r") as handle:
        for start_frame in starts:
            handle.seek(start_frame)
            audio = handle.read(window_frames, dtype="float32", always_2d=True)
            if audio.size:
                mono_windows.append(np.mean(audio, axis=1, dtype=np.float32))
                if audio.shape[1] >= 2:
                    # Correlation is stable under decimation; keep a small sample
                    # to avoid increasing memory use on long songs.
                    stereo_windows.append(audio[::8, :2].copy())
    if not mono_windows:
        raise MasteringError("Audiodatei konnte für die Frequenzanalyse nicht gelesen werden.")
    mono = np.concatenate(mono_windows)
    if len(mono) < 256:
        raise MasteringError("Die Audiodatei ist für eine zuverlässige Mastering-Analyse zu kurz.")

    nperseg = min(32768, 2 ** int(np.floor(np.log2(len(mono)))))
    frequencies, power = welch(
        mono, fs=float(info.samplerate), window="hann", nperseg=nperseg,
        noverlap=nperseg // 2, detrend="constant", scaling="spectrum",
        average="mean",
    )
    audible = (frequencies >= 20.0) & (frequencies <= min(20000.0, info.samplerate / 2))
    total = float(np.sum(power[audible])) + 1e-20

    def share(low_hz: float, high_hz: float) -> float:
        high_hz = min(float(high_hz), info.samplerate / 2)
        mask = (frequencies >= low_hz) & (frequencies < high_hz)
        return float(np.sum(power[mask]) / total) if np.any(mask) else 0.0

    band_edges = {
        "20_60": (20.0, 60.0), "60_120": (60.0, 120.0),
        "120_250": (120.0, 250.0), "250_500": (250.0, 500.0),
        "500_1000": (500.0, 1000.0), "1000_2000": (1000.0, 2000.0),
        "2000_4000": (2000.0, 4000.0), "4000_8000": (4000.0, 8000.0),
        "8000_16000": (8000.0, 16000.0),
    }
    band_ratios = {f"band_{name}_ratio": share(*edges) for name, edges in band_edges.items()}
    if stereo_windows:
        stereo = np.concatenate(stereo_windows, axis=0)
        if len(stereo) > 1 and float(np.std(stereo[:, 0])) > 1e-8 and float(np.std(stereo[:, 1])) > 1e-8:
            stereo_correlation = float(np.corrcoef(stereo[:, 0], stereo[:, 1])[0, 1])
        else:
            stereo_correlation = 1.0
    else:
        stereo_correlation = 1.0

    crest_db = 20.0 * np.log10(max(peak, 1e-8)) - 20.0 * np.log10(max(rms, 1e-8))
    return {
        "peak_dbfs": 20.0 * float(np.log10(max(peak, 1e-8))),
        "rms_dbfs": 20.0 * float(np.log10(max(rms, 1e-8))),
        "crest_db": float(crest_db),
        "low_band_ratio": share(20.0, 160.0),
        "high_band_ratio": share(5000.0, min(20000.0, info.samplerate / 2)),
        "sub_band_ratio": share(20.0, 60.0),
        "low_mid_band_ratio": share(120.0, 250.0),
        "presence_band_ratio": share(1000.0, 6000.0),
        "air_band_ratio": share(6000.0, min(20000.0, info.samplerate / 2)),
        "stereo_correlation": stereo_correlation,
        **band_ratios,
        "sample_rate": float(info.samplerate),
        "duration_seconds": float(info.duration),
    }



# -- Referenz-Mastering ("Klang an einen Referenzsong angleichen") ---------------------------

_REFERENCE_CENTERS = tuple(
    round(40.0 * 2 ** (i / 3.0), 1) for i in range(0, 25) if 40.0 * 2 ** (i / 3.0) <= 16000.0
)  # Terzbänder 40 Hz … 16 kHz


def _average_spectrum_db(source: str | Path) -> np.ndarray:
    """Langzeit-Terzspektrum (dB) aus drei 20-s-Fenstern (Anfang, Mitte, Ende)."""
    source = Path(source)
    info = sf.info(str(source))
    if info.frames <= 0:
        raise MasteringError(f"Audiodatei ist leer: {source.name}")
    window = min(info.frames, int(info.samplerate * 20))
    starts = sorted({0, max(0, (info.frames - window) // 2), max(0, info.frames - window)})
    chunks: list[np.ndarray] = []
    with sf.SoundFile(str(source), mode="r") as handle:
        for start in starts:
            handle.seek(start)
            audio = handle.read(window, dtype="float32", always_2d=True)
            if audio.size:
                chunks.append(np.mean(audio, axis=1, dtype=np.float32))
    mono = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    if len(mono) < 4096:
        raise MasteringError(f"'{source.name}' ist für eine Spektralanalyse zu kurz.")
    nperseg = min(16384, 2 ** int(np.floor(np.log2(len(mono)))))
    freqs, power = welch(mono, fs=float(info.samplerate), window="hann", nperseg=nperseg,
                         noverlap=nperseg // 2, scaling="spectrum")
    nyquist = info.samplerate / 2.0
    levels = []
    for center in _REFERENCE_CENTERS:
        low, high = center / 2 ** (1 / 6), center * 2 ** (1 / 6)
        mask = (freqs >= low) & (freqs < min(high, nyquist))
        levels.append(10.0 * np.log10(float(np.sum(power[mask])) + 1e-18) if np.any(mask) else -180.0)
    return np.asarray(levels, dtype=np.float64)


def reference_match_curve(source: str | Path, reference: str | Path, *,
                          strength: float = 0.6, limit_db: float = 3.0
                          ) -> list[tuple[float, float]]:
    """EQ-Kurve (Frequenz Hz, Gain dB), die den Klang der Quelle dem der Referenz annähert.

    Der Pegelunterschied wird herausgerechnet (Lautheit regelt das Mastering separat),
    die Differenz geglättet und auf ±``limit_db`` begrenzt. ``strength`` 0…1 skaliert.
    """
    strength = max(0.0, min(1.0, float(strength)))
    limit_db = max(0.5, min(6.0, float(limit_db)))
    src = _average_spectrum_db(source)
    ref = _average_spectrum_db(reference)
    usable = (src > -150.0) & (ref > -150.0)
    if not np.any(usable):
        raise MasteringError("Quelle oder Referenz enthalten keine auswertbare Energie.")
    diff = np.where(usable, ref - src, 0.0)
    diff = diff - float(np.mean(diff[usable]))            # Pegel herausrechnen
    kernel = np.array([0.25, 0.5, 0.25])
    padded = np.pad(diff, 1, mode="edge")
    smooth = np.convolve(padded, kernel, mode="valid")    # Glättung über Nachbarbänder
    gains = np.clip(smooth * strength, -limit_db, limit_db)
    # Tiefste und höchste Bänder sanft ausblenden (nicht an Extremen "reparieren")
    gains[0] *= 0.5
    gains[-1] *= 0.5
    return [(float(f), round(float(g), 2)) for f, g in zip(_REFERENCE_CENTERS, gains)]


def _side_to_mid_ratio(source: str | Path) -> float | None:
    """Verhältnis Seiten-/Mitte-Energie (Stereobreite). None bei Mono oder Stille."""
    source = Path(source)
    info = sf.info(str(source))
    if info.channels < 2 or info.frames <= 0:
        return None
    window = min(info.frames, int(info.samplerate * 20))
    starts = sorted({0, max(0, (info.frames - window) // 2), max(0, info.frames - window)})
    mid_sq = side_sq = 0.0
    with sf.SoundFile(str(source), mode="r") as handle:
        for start in starts:
            handle.seek(start)
            audio = handle.read(window, dtype="float32", always_2d=True)
            if not audio.size:
                continue
            left, right = audio[:, 0].astype(np.float64), audio[:, 1].astype(np.float64)
            mid_sq += float(np.sum(((left + right) / 2.0) ** 2))
            side_sq += float(np.sum(((left - right) / 2.0) ** 2))
    if mid_sq < 1e-12:
        return None
    return float(np.sqrt(side_sq / mid_sq))


def analyze_reference(reference: str | Path) -> dict[str, float | None]:
    """Lautheit (LUFS) und Stereobreite einer Referenzdatei."""
    ffmpeg = get_ffmpeg_path()
    stats = _measure_output(ffmpeg, Path(reference))
    try:
        lufs = float(stats["input_i"])
    except (KeyError, TypeError, ValueError):
        lufs = None
    if lufs is not None and not np.isfinite(lufs):
        lufs = None
    return {"lufs": lufs, "side_ratio": _side_to_mid_ratio(reference)}


def matched_stereo_width(source_ratio: float | None, reference_ratio: float | None,
                         strength: float = 1.0) -> float:
    """Breitenfaktor (0.8–1.3), der die Stereobreite der Quelle an die Referenz annähert."""
    if source_ratio is None or reference_ratio is None or source_ratio < 1e-3:
        return 1.0          # Mono/keine Seiteninformation: es lässt sich nichts verbreitern
    factor = (reference_ratio / source_ratio) ** 0.5
    factor = 1.0 + (factor - 1.0) * max(0.0, min(1.0, float(strength)))
    return float(max(0.8, min(1.3, factor)))


def _reference_filter(curve: list[tuple[float, float]]) -> str:
    entries = ";".join(f"entry({freq:g},{gain:.2f})" for freq, gain in curve)
    return f"firequalizer=gain_entry='{entries}':zero_phase=on:accuracy=1"


def assess_reference_preservation(
    reference_metrics: dict[str, float], candidate_metrics: dict[str, float],
) -> dict:
    """Reject generative candidates that drift materially from the source mix.

    This is a safety check, not a claim that spectral similarity alone defines
    quality. It prevents a neural pass from removing the song's presence,
    changing stereo stability or reshaping dynamics beyond conservative bounds.
    """
    band_limits = {
        "20_60": 3.5, "60_120": 3.0, "120_250": 2.7,
        "250_500": 2.5, "500_1000": 2.5, "1000_2000": 2.0,
        "2000_4000": 2.0, "4000_8000": 2.5, "8000_16000": 3.0,
    }
    changes: dict[str, float] = {}
    violations: list[str] = []
    epsilon = 1e-8
    for band, limit in band_limits.items():
        key = f"band_{band}_ratio"
        ref_value = float(reference_metrics.get(key, 0.0))
        cand_value = float(candidate_metrics.get(key, 0.0))
        if ref_value <= epsilon or cand_value <= epsilon:
            continue
        delta_db = 10.0 * float(np.log10(cand_value / ref_value))
        changes[band] = round(delta_db, 2)
        if abs(delta_db) > limit:
            violations.append(
                f"Frequenzbereich {band.replace('_', '–')} Hz weicht um {delta_db:+.1f} dB ab (Grenze ±{limit:.1f} dB)"
            )

    ref_corr = float(reference_metrics.get("stereo_correlation", 1.0))
    cand_corr = float(candidate_metrics.get("stereo_correlation", 1.0))
    corr_delta = cand_corr - ref_corr
    if abs(corr_delta) > 0.18:
        violations.append(
            f"Stereo-Korrelation verändert sich um {corr_delta:+.2f} (Referenz {ref_corr:.2f}, Kandidat {cand_corr:.2f})"
        )

    crest_delta = float(candidate_metrics.get("crest_db", 0.0)) - float(reference_metrics.get("crest_db", 0.0))
    if abs(crest_delta) > 3.0:
        violations.append(f"Transienten-/Crest-Faktor verändert sich um {crest_delta:+.1f} dB")

    ref_duration = float(reference_metrics.get("duration_seconds", 0.0))
    cand_duration = float(candidate_metrics.get("duration_seconds", 0.0))
    duration_delta = abs(cand_duration - ref_duration)
    if ref_duration and duration_delta > 0.5:
        violations.append(f"Songdauer weicht um {duration_delta:.2f} Sekunden ab")

    return {
        "passed": not violations,
        "band_delta_db": changes,
        "stereo_correlation_delta": round(corr_delta, 3),
        "crest_delta_db": round(crest_delta, 2),
        "duration_delta_seconds": round(duration_delta, 3),
        "violations": violations,
        "policy": "Preserve source; reject excessive tonal/stereo/dynamic drift",
    }

def _filters(
    profile: str,
    intensity: float,
    metrics: dict[str, float],
    *,
    bass_db: float = 0.0,
    low_mid_db: float = 0.0,
    presence_db: float = 0.0,
    air_db: float = 0.0,
    stereo_width: float = 1.0,
    dynamics_mode: str = "preserve",
    auto_eq: bool = True,
    low_cut: bool = False,
    reference_curve: list[tuple[float, float]] | None = None,
) -> tuple[list[str], list[str]]:
    """Build a conservative, explicit DSP chain; no hidden default compression."""
    amount = max(0.0, min(1.0, float(intensity)))
    filters: list[str] = []
    notes: list[str] = []

    if low_cut:
        filters.append("highpass=f=24:p=1")
        notes.append("Subsonischer Hochpass bei 24 Hz (vom Nutzer aktiviert)")

    if profile == "auto":
        # Do not infer an EQ curve from a single arbitrary ratio. Only apply very
        # small corrections for extreme broadband outliers; otherwise preserve.
        if auto_eq:
            low_ratio = float(metrics.get("low_band_ratio", 0.0))
            high_ratio = float(metrics.get("high_band_ratio", 0.0))
            auto_bass = 0.0
            auto_air = 0.0
            if low_ratio < 0.18:
                auto_bass = min(0.45, (0.18 - low_ratio) * 2.2) * amount
            elif low_ratio > 0.84:
                auto_bass = -min(0.45, (low_ratio - 0.84) * 2.2) * amount
            if high_ratio < 0.025:
                auto_air = min(0.45, (0.025 - high_ratio) * 12.0) * amount
            elif high_ratio > 0.17:
                auto_air = -min(0.45, (high_ratio - 0.17) * 3.0) * amount
            if abs(auto_bass) >= 0.08:
                filters.append(f"bass=g={auto_bass:.2f}:f=105:w=0.7")
                notes.append(f"sehr zurückhaltende automatische Basskorrektur {auto_bass:+.2f} dB")
            if abs(auto_air) >= 0.08:
                filters.append(f"treble=g={auto_air:.2f}:f=9000:w=0.7")
                notes.append(f"sehr zurückhaltende automatische Höhenkorrektur {auto_air:+.2f} dB")
            if not filters or (len(filters) == 1 and low_cut):
                notes.append("Automatische Analyse: keine deutliche EQ-Korrektur nötig; Klangbalance bleibt erhalten")
        else:
            notes.append("Automatische EQ-Korrektur deaktiviert; Referenz-Klangbalance bleibt erhalten")
    elif profile == "neutral":
        notes.append("Keine tonale Klangveränderung; nur Ziellautheit und True-Peak-Schutz")
    elif profile == "bass":
        bass_db += 1.8 * amount
        notes.append("Bass-Profil aktiv")
    elif profile == "clarity":
        presence_db += 1.1 * amount
        air_db += 0.45 * amount
        notes.append("Präsenz und dezente Luftigkeit angehoben")
    elif profile == "smooth":
        air_db -= 1.0 * amount
        presence_db -= 0.35 * amount
        notes.append("Harte Präsenz und Höhen dezent beruhigt; keine automatische Kompression")
    elif profile == "warm":
        bass_db += 0.8 * amount
        low_mid_db += 0.35 * amount
        air_db -= 0.45 * amount
        notes.append("Warme Tiefen-/Mittenbalance mit zurückhaltender Höhenabsenkung")
    elif profile == "streaming":
        notes.append("Streaming-Profil: Ziel-Lautheit und True-Peak-Grenze werden eingehalten")
    elif profile == "wide":
        stereo_width = max(0.8, min(1.2, float(stereo_width)))
        if abs(stereo_width - 1.0) < 0.005:
            stereo_width = 1.0 + 0.15 * amount
        notes.append("Stereo-Breite angepasst; Mono-Kompatibilität im Hörvergleich kontrollieren")
    elif profile == "vocal":
        presence_db += 0.8 * amount
        low_mid_db -= 0.35 * amount
        notes.append("Stimmverständlichkeit durch dezente Präsenz-/Low-Mid-Korrektur unterstützt")
    elif profile == "punch":
        notes.append("Punch-Profil: Dynamik bleibt ohne Kompressor erhalten; True-Peak-Schutz bleibt aktiv")
    elif profile == "reference":
        if not reference_curve:
            raise ValueError("Für das Referenz-Profil wird eine Referenz-Klangkurve benötigt.")
        filters.append(_reference_filter(reference_curve))
        peak_boost = max(reference_curve, key=lambda item: item[1])
        peak_cut = min(reference_curve, key=lambda item: item[1])
        notes.append(
            f"Klang an Referenz angeglichen (Terz-EQ, linearphasig): max. {peak_boost[1]:+.1f} dB bei "
            f"{peak_boost[0]:g} Hz, {peak_cut[1]:+.1f} dB bei {peak_cut[0]:g} Hz"
        )
    else:
        raise ValueError(f"Unbekanntes Mastering-Profil: {profile}")

    # Manual EQ values are additive, each tightly bounded to avoid accidental
    # extreme processing. Sliders are intentionally small mastering moves.
    eq_values = {
        "bass": max(-3.0, min(3.0, float(bass_db))),
        "low_mid": max(-3.0, min(3.0, float(low_mid_db))),
        "presence": max(-3.0, min(3.0, float(presence_db))),
        "air": max(-3.0, min(3.0, float(air_db))),
    }
    eq_filters = [
        ("bass", eq_values["bass"], "bass=g={:.2f}:f=100:w=0.7"),
        ("low_mid", eq_values["low_mid"], "equalizer=f=220:t=q:w=0.8:g={:.2f}"),
        ("presence", eq_values["presence"], "equalizer=f=3200:t=q:w=0.9:g={:.2f}"),
        ("air", eq_values["air"], "treble=g={:.2f}:f=10000:w=0.7"),
    ]
    for key, gain, template in eq_filters:
        if abs(gain) >= 0.05:
            filters.append(template.format(gain))
            notes.append(f"Manuelle EQ-Korrektur {key}: {gain:+.2f} dB")

    stereo_width = max(0.8, min(1.2, float(stereo_width)))
    if abs(stereo_width - 1.0) >= 0.005:
        filters.append(f"extrastereo=m={stereo_width:.3f}:c=0")
        notes.append(f"Stereo-Breite: {stereo_width:.2f}x")

    dynamics_mode = dynamics_mode.lower().strip()
    if dynamics_mode == "light":
        filters.append("acompressor=threshold=0.25:ratio=1.25:attack=35:release=220:makeup=1.0:knee=3:mix=0.70")
        notes.append("Leichte Parallel-Kompression (Nutzerwahl)")
    elif dynamics_mode == "medium":
        filters.append("acompressor=threshold=0.22:ratio=1.6:attack=28:release=180:makeup=1.0:knee=3:mix=0.80")
        notes.append("Mittlere Parallel-Kompression (Nutzerwahl)")
    elif dynamics_mode == "preserve":
        notes.append("Dynamik erhalten: kein zusätzlicher Kompressor")
    else:
        raise ValueError("Dynamikmodus muss preserve, light oder medium sein.")

    if not notes:
        notes.append("Transparente Verarbeitung ohne zusätzliche Klangformung")
    return filters, notes


def _extract_loudnorm_stats(stderr: str) -> dict[str, str]:
    matches = list(re.finditer(r"\{\s*\"input_i\".*?\}", stderr, re.S))
    if not matches:
        tail = stderr[-1500:].strip()
        raise MasteringError("FFmpeg konnte die Lautheitsanalyse nicht auslesen: " + (tail or "keine Messwerte"))
    try:
        return json.loads(matches[-1].group(0))
    except json.JSONDecodeError as exc:
        raise MasteringError("Lautheitsmessung lieferte ungültige JSON-Daten.") from exc


def _run_measurement(ffmpeg: str, source: Path, filters: Iterable[str], target_lufs: float,
                     true_peak_db: float) -> dict[str, str]:
    loudnorm = f"loudnorm=I={target_lufs:.1f}:TP={true_peak_db:.1f}:LRA=11:print_format=json"
    chain = ",".join([*filters, loudnorm]) if filters else loudnorm
    command = [
        ffmpeg, "-hide_banner", "-nostats", "-i", str(source),
        "-map", "0:a:0", "-vn", "-af", chain, "-f", "null", "-",
    ]
    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        raise MasteringError("Lautheitsanalyse fehlgeschlagen: " + (result.stderr or "Unbekannter FFmpeg-Fehler").strip())
    return _extract_loudnorm_stats(result.stderr)


def _render_two_pass(ffmpeg: str, source: Path, destination: Path, filters: Iterable[str],
                     target_lufs: float, true_peak_db: float,
                     status_callback: Callable[[str], None] | None = None) -> dict[str, str]:
    pre_filters = list(filters)
    if status_callback:
        status_callback("1/2: Messe integrierte Lautheit, Dynamik und True Peak ...")
    stats = _run_measurement(ffmpeg, source, pre_filters, target_lufs, true_peak_db)

    loudnorm = (
        f"loudnorm=I={target_lufs:.1f}:TP={true_peak_db:.1f}:LRA=11:"
        f"measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}:"
        f"measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true:print_format=summary"
    )
    chain = ",".join([*pre_filters, loudnorm]) if pre_filters else loudnorm
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
        "-map", "0:a:0", "-vn", "-af", chain,
        "-ar", "44100", "-ac", "2", "-c:a", "pcm_s24le", str(destination),
    ]
    if status_callback:
        status_callback("2/2: Rendere Master mit gemessenen Werten ...")
    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
        raise MasteringError("Mastering-Render fehlgeschlagen: " + (result.stderr or "Unbekannter FFmpeg-Fehler").strip())
    return stats


def _measure_output(ffmpeg: str, source: Path) -> dict[str, str]:
    command = [
        ffmpeg, "-hide_banner", "-nostats", "-i", str(source),
        "-af", "loudnorm=I=-16:TP=-1:LRA=11:print_format=json", "-f", "null", "-",
    ]
    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        return {"measurement_error": (result.stderr or "Messung fehlgeschlagen")[-500:]}
    return _extract_loudnorm_stats(result.stderr)


def master_audio(
    input_wav: str | Path,
    output_dir: str | Path,
    *,
    profile: str = "auto",
    intensity: float = 0.5,
    target_lufs: float = -14.0,
    true_peak_db: float = -1.5,
    output_name: str | None = None,
    mp3_bitrate: str = "320k",
    dynamics_mode: str = "preserve",
    bass_db: float = 0.0,
    low_mid_db: float = 0.0,
    presence_db: float = 0.0,
    air_db: float = 0.0,
    stereo_width: float = 1.0,
    auto_eq: bool = True,
    low_cut: bool = False,
    reference_path: str | Path | None = None,
    reference_strength: float | None = None,
    reference_match_loudness: bool = True,
    reference_match_width: bool = True,
    status_callback: Callable[[str], None] | None = None,
) -> dict[str, Path]:
    """Render a transparent, local master with accurate analysis and two-pass loudness.

    This remains local DSP mastering, not a neural model. The default Auto profile
    no longer inserts a compressor or arbitrary EQ. It preserves dynamics unless
    the user explicitly chooses a dynamics mode.
    """
    source = Path(input_wav).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Audiodatei nicht gefunden: {source}")
    if profile not in PROFILES:
        raise ValueError(f"Unbekanntes Mastering-Profil: {profile}")
    if not -20.0 <= float(target_lufs) <= -9.0:
        raise ValueError("Ziel-Lautheit muss zwischen -20 und -9 LUFS liegen.")
    if not -3.0 <= float(true_peak_db) <= 0.0:
        raise ValueError("True-Peak-Grenze muss zwischen -3 und 0 dBTP liegen.")
    if mp3_bitrate not in {"192k", "256k", "320k"}:
        raise ValueError("MP3-Bitrate muss 192k, 256k oder 320k sein.")
    destination.mkdir(parents=True, exist_ok=True)

    if status_callback:
        status_callback("Analysiere den gesamten Song: Frequenzbalance, Pegel und Dynamik ...")
    metrics = _mix_metrics(source)
    reference_curve = None
    reference_summary: dict[str, float | None] = {}
    if profile == "reference":
        if reference_path is None or not Path(reference_path).expanduser().is_file():
            raise MasteringError("Für 'Referenz-Klang angleichen' fehlt die Referenzdatei oder sie wurde nicht gefunden.")
        if status_callback:
            status_callback(f"Analysiere Referenz '{Path(reference_path).name}' und berechne die Klangangleichung ...")
        strength = intensity if reference_strength is None else reference_strength
        reference_curve = reference_match_curve(source, Path(reference_path).expanduser(), strength=strength)
        reference_info = analyze_reference(Path(reference_path).expanduser())
        if reference_match_loudness and reference_info["lufs"] is not None:
            target_lufs = float(max(-20.0, min(-8.0, reference_info["lufs"])))
        if reference_match_width and stereo_width == 1.0:
            stereo_width = matched_stereo_width(_side_to_mid_ratio(source), reference_info["side_ratio"], strength)
        reference_summary = {"reference_lufs": reference_info["lufs"], "matched_target_lufs": target_lufs,
                             "matched_stereo_width": stereo_width}
    filters, notes = _filters(
        profile, intensity, metrics,
        bass_db=bass_db, low_mid_db=low_mid_db,
        presence_db=presence_db, air_db=air_db,
        stereo_width=stereo_width, dynamics_mode=dynamics_mode,
        auto_eq=auto_eq, low_cut=low_cut, reference_curve=reference_curve,
    )

    base_name = (output_name or source.stem).strip() or source.stem
    base_name = re.sub(r'[<>:"/\\|?*]+', "_", base_name).strip(" ._") or "MusicRipper"
    master_wav = destination / f"{base_name}_Master.wav"
    master_mp3 = destination / f"{base_name}_Master.mp3"
    preview_mp3 = destination / f"{base_name}_Master_Preview.mp3"
    report_path = destination / f"{base_name}_Mastering.txt"
    ffmpeg = get_ffmpeg_path()

    loudnorm_input = _render_two_pass(
        ffmpeg, source, master_wav, filters,
        float(target_lufs), float(true_peak_db), status_callback,
    )

    if status_callback:
        status_callback(f"Erzeuge vollständige MP3-Masterdatei ({mp3_bitrate}) ...")
    mp3_command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(master_wav),
        "-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", mp3_bitrate, str(master_mp3),
    ]
    mp3_result = subprocess.run(mp3_command, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", check=False)
    if mp3_result.returncode != 0 or not master_mp3.is_file() or master_mp3.stat().st_size == 0:
        raise MasteringError(
            "Die WAV-Masterdatei wurde erstellt, aber der vollständige MP3-Export ist fehlgeschlagen: "
            + (mp3_result.stderr or "Unbekannter FFmpeg-Fehler").strip()
        )

    if status_callback:
        status_callback("Erzeuge zusätzlich eine 3-Minuten-MP3-Vorschau ...")
    preview_command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(master_wav),
        "-t", "180", "-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", "256k", str(preview_mp3),
    ]
    preview = subprocess.run(preview_command, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", check=False)
    if preview.returncode != 0 or not preview_mp3.is_file() or preview_mp3.stat().st_size == 0:
        preview_mp3 = master_mp3
        notes.append("MP3-Kurzvorschau konnte nicht erstellt werden; vollständige MP3 ist vorhanden.")

    output_metrics = _measure_output(ffmpeg, master_wav)
    report = {
        "profile": profile,
        "profile_name": PROFILES[profile],
        "intensity": round(float(intensity), 3),
        "target_lufs": float(target_lufs),
        "true_peak_target_dbtp": float(true_peak_db),
        "dynamics_mode": dynamics_mode,
        "manual_eq_db": {
            "bass": float(bass_db), "low_mid": float(low_mid_db),
            "presence": float(presence_db), "air": float(air_db),
        },
        "stereo_width": float(stereo_width),
        "auto_eq": bool(auto_eq),
        "low_cut": bool(low_cut),
        "reference_file": str(reference_path) if reference_curve else None,
        "reference_curve_db": reference_curve,
        "reference_match": reference_summary,
        "measured_input": metrics,
        "loudnorm_pass1": loudnorm_input,
        "measured_output": output_metrics,
        "processing": notes,
        "output_wav": str(master_wav),
        "output_mp3": str(master_mp3),
        "preview_mp3": str(preview_mp3),
        "note": (
            "Diese Version verwendet transparente lokale DSP-Verarbeitung und Zwei-Pass-Lautheitsmessung. "
            "Sie ist noch kein neuronales KI-Mastering-Modell. Bei bereits stark übersteuerten Quellen kann "
            "die True-Peak-Begrenzung hörbare Dynamikreduktion erfordern."
        ),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if status_callback:
        status_callback("Mastering abgeschlossen – vollständige WAV und MP3 wurden gespeichert; Original blieb unverändert.")
    return {"wav": master_wav, "mp3": master_mp3, "preview": preview_mp3, "report": report_path}
