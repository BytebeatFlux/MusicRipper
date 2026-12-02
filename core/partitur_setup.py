from __future__ import annotations

import os
import sys
from pathlib import Path

from core.model_manager import user_model_root
from core.model_paths import register_model_path
from core.hf_direct_download import download_model_file, list_model_files


_VALID_MODEL_SIZES = {"small", "medium", "large"}


def model_repo_id(model_size: str) -> str:
    """Return the exact gated Hugging Face repository for one MuScriptor size."""
    normalized = str(model_size).strip().lower()
    if normalized not in _VALID_MODEL_SIZES:
        raise ValueError("Unbekannte MuScriptor-Modellgröße. Erlaubt sind small, medium und large.")
    return f"MuScriptor/muscriptor-{normalized}"


def model_page_url(model_size: str) -> str:
    """Return the matching model card URL; gated access is granted per repository."""
    return f"https://huggingface.co/{model_repo_id(model_size)}"


def is_hf_access_denied_message(message: str) -> bool:
    """Return True for gated/private-repository authorization failures."""
    text = str(message).casefold()
    markers = (
        "http 401", "http 403", "status code 401", "status code 403",
        "not in the authorized list", "not in the authorized",
        "gated repo", "gated repository", "access to model",
        "access is restricted", "repository is restricted",
    )
    return any(marker in text for marker in markers)


def installed_fallback_after_access_denied(
    requested_size: str, *, medium_package_ready: bool, medium_weights_ready: bool,
) -> str | None:
    """Offer the already-installed quality model when the optional Small repo is gated.

    This never bypasses Hugging Face authorization or starts a second download.
    It only returns a selectable local fallback when both the package and weights
    are already available.
    """
    if (str(requested_size).strip().lower() == "small"
            and medium_package_ready and medium_weights_ready):
        return "medium"
    return None

def _selected_muscriptor_files(available: dict[str, int | None]) -> list[str]:
    """Keep the model weights and lightweight metadata used by MuScriptor."""
    if "model.safetensors" not in available:
        raise RuntimeError(
            "Das MuScriptor-Repository enthält keine model.safetensors-Datei. "
            "Bitte Modellgröße und Repository-Freigabe prüfen."
        )
    selected = ["model.safetensors"]
    for filename in ("config.json", "generation_config.json", "model_config.json"):
        if filename in available:
            selected.append(filename)
    return selected


def download_model(model_size: str = "medium") -> Path:
    repo_id = model_repo_id(model_size)

    from huggingface_hub import get_token

    supplied_token = os.environ.pop("MUSICRIPPER_HF_TOKEN", "").strip()
    token = supplied_token or get_token()
    if not token:
        raise RuntimeError(
            "Kein Hugging-Face-Zugang gefunden. Bitte die Zugriffsfreigabe auf der MuScriptor-Modellseite "
            "mit genau diesem Konto akzeptieren und im MusicRipper-Dialog einen Read-Token einfügen."
        )

    model_root = user_model_root().expanduser().resolve()
    target = model_root / "MuScriptor" / model_size.title()
    target.mkdir(parents=True, exist_ok=True)
    print(f"MR_STATUS|Prüfe Modellfreigabe für {repo_id} ...", flush=True)
    try:
        available = list_model_files(repo_id, token)
    except Exception as exc:
        detail = str(exc)
        lowered = detail.lower()
        if any(value in lowered for value in ("403", "401", "gated", "restricted", "authorized list")):
            raise PermissionError(
                f"Hugging Face hat den Zugriff auf {repo_id} verweigert (HTTP 401/403). "
                "Der Read-Token ist möglicherweise gültig, aber dieses Konto ist für genau dieses Repository "
                "noch nicht freigeschaltet. Öffne die Modellseite, akzeptiere 'Agree to share your Hugging Face "
                "information' und die CC BY-NC 4.0-Bedingungen. Danach denselben Token erneut verwenden. "
                "Alternativ kannst du model.safetensors über 'Vorhandene lokale Modelle einbinden' registrieren. "
                f"Technische Meldung: {type(exc).__name__}: {exc}"
            ) from exc
        raise RuntimeError(f"Modellfreigabe konnte nicht geprüft werden: {type(exc).__name__}: {exc}") from exc

    filenames = _selected_muscriptor_files(available)
    print(f"MR_STATUS|Lade MuScriptor {model_size} direkt in den lokalen Modellordner: {target}", flush=True)
    for index, filename in enumerate(filenames, start=1):
        print(f"MR_STATUS|Datei {index}/{len(filenames)}: {filename}", flush=True)
        download_model_file(
            repo_id,
            filename,
            target / filename,
            token=token,
            expected_size=available.get(filename),
            progress_prefix="MR_PROGRESS",
        )

    weight_file = target / "model.safetensors"
    if not weight_file.is_file() or weight_file.stat().st_size == 0:
        raise RuntimeError(
            "Der Modelldownload wurde beendet, aber model.safetensors fehlt. "
            "Prüfe die Modellfreigabe auf Hugging Face."
        )

    # Persist the exact central path so the local library and runtime use the
    # just-downloaded model without scanning legacy directories or redownloading.
    register_model_path(f"muscriptor_{model_size}", weight_file, model_root)
    print(f"MR_DONE|{weight_file}", flush=True)
    return weight_file


def main() -> int:
    size = sys.argv[1] if len(sys.argv) > 1 else "medium"
    try:
        download_model(size)
        return 0
    except Exception as exc:
        print(f"MR_ERROR|{type(exc).__name__}: {exc}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
