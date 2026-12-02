"""User-facing presets for which Demucs outputs MusicRipper should keep."""
from __future__ import annotations

from typing import Iterable

STEMS_4 = ("vocals", "drums", "bass", "other")
STEMS_6 = STEMS_4 + ("guitar", "piano")
VALID_OUTPUTS = frozenset(STEMS_6 + ("instrumental",))
PRESET_OUTPUTS = {
    "instrumental": ("instrumental",),
    "vocals": ("vocals",),
    "vocals_instrumental": ("vocals", "instrumental"),
}


def available_stems(model_name: str) -> tuple[str, ...]:
    return STEMS_6 if model_name == "htdemucs_6s" else STEMS_4


def resolve_stem_outputs(
    mode: str,
    custom_outputs: Iterable[str] = (),
    model_name: str = "htdemucs_ft",
) -> tuple[str, ...]:
    """Resolve a preset into stable output keys, rejecting unsupported requests."""
    if mode in PRESET_OUTPUTS:
        outputs = PRESET_OUTPUTS[mode]
    elif mode == "all_stems":
        outputs = available_stems(model_name)
    elif mode == "custom":
        outputs = tuple(dict.fromkeys(str(item).strip().lower() for item in custom_outputs))
    else:
        raise ValueError(f"Unbekannte Stem-Auswahl: {mode}")

    if not outputs:
        raise ValueError("Bitte mindestens eine Stem-Ausgabe auswählen.")
    invalid = set(outputs) - VALID_OUTPUTS
    if invalid:
        raise ValueError("Unbekannte Stem-Ausgabe(n): " + ", ".join(sorted(invalid)))
    unavailable = set(outputs) - set(available_stems(model_name)) - {"instrumental"}
    if unavailable:
        raise ValueError(
            "Diese Ausgabe benötigt HT-Demucs 6s: " + ", ".join(sorted(unavailable))
        )
    return tuple(outputs)


def outputs_for_separation_task(
    task: str,
    requested_outputs: Iterable[str] = (),
    *,
    preserve_vocals_internal: bool = False,
) -> tuple[tuple[str, ...], bool]:
    """Return outputs required by a workflow phase, not only UI exports.

    MIDI's six-stem preparation is an internal prerequisite and must always
    retain all six sources. Automatic lyric preparation retains only vocals
    internally, while a normal Stem-Trennung phase follows the user's choices.
    """
    if task == "midi_stems":
        return STEMS_6, False
    selected = tuple(str(item).strip().lower() for item in requested_outputs if str(item).strip())
    if not selected and preserve_vocals_internal:
        return (), True
    return selected, bool(preserve_vocals_internal)
