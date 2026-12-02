from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from huggingface_hub import HfApi

USER_AGENT = "MusicRipper/0.55"
CHUNK_SIZE = 8 * 1024 * 1024


def _sibling_size(sibling: Any) -> int | None:
    size = getattr(sibling, "size", None)
    if size is not None:
        try:
            return int(size)
        except (TypeError, ValueError):
            pass
    lfs = getattr(sibling, "lfs", None)
    if lfs is not None:
        lfs_size = getattr(lfs, "size", None)
        if lfs_size is not None:
            try:
                return int(lfs_size)
            except (TypeError, ValueError):
                pass
    return None


def list_model_files(repo_id: str, token: str | None) -> dict[str, int | None]:
    """Read repository metadata only; this does not create a Hub cache or symlink."""
    api = HfApi(token=token or None)
    info = api.model_info(repo_id, revision="main", token=token or None, files_metadata=True)
    siblings = getattr(info, "siblings", None) or []
    result: dict[str, int | None] = {}
    for sibling in siblings:
        filename = getattr(sibling, "rfilename", None)
        if filename:
            result[str(filename)] = _sibling_size(sibling)
    if not result:
        raise RuntimeError(f"Das Repository {repo_id} enthält keine lesbaren Dateiinformationen.")
    return result



def _sibling_hashes(sibling: Any) -> tuple[str | None, str | None]:
    """Return (LFS SHA-256, Git blob id) from Hub sibling metadata."""
    lfs = getattr(sibling, "lfs", None)
    sha256 = getattr(lfs, "sha256", None) if lfs is not None else None
    blob_id = getattr(sibling, "blob_id", None)
    return (str(sha256).lower() if sha256 else None, str(blob_id).lower() if blob_id else None)


def restore_cached_repo_files(
    repo_id: str,
    filenames: list[str],
    available: dict[str, int | None],
    cache_root: str | Path,
    *,
    token: str | None = None,
) -> Path | None:
    """Rebuild missing HF snapshot pointers as hard links from already-downloaded blobs.

    This recovers files left in the Hugging Face `blobs` store when a previous Windows
    download failed while creating a snapshot symlink (WinError 1314). Hard links need
    no Developer Mode and consume no additional file-data space on the same volume.
    """
    cache_root = Path(cache_root)
    repo_cache = cache_root / ("models--" + repo_id.replace("/", "--"))
    blobs = repo_cache / "blobs"
    if not blobs.is_dir():
        return None

    revision_file = repo_cache / "refs" / "main"
    commit = ""
    try:
        commit = revision_file.read_text(encoding="utf-8").strip()
    except OSError:
        snapshots = repo_cache / "snapshots"
        try:
            dirs = [p for p in snapshots.iterdir() if p.is_dir()]
            if dirs:
                commit = max(dirs, key=lambda p: p.stat().st_mtime).name
        except OSError:
            return None
    if not commit:
        return None

    snapshot = repo_cache / "snapshots" / commit
    try:
        snapshot.mkdir(parents=True, exist_ok=True)
        blob_files = [p for p in blobs.iterdir() if p.is_file() and not p.name.endswith(".incomplete")]
    except OSError:
        return None

    # Collect verified LFS SHA-256 or Git blob ids from Hub metadata. Never
    # recover a file using size alone: a size-only match could be the wrong revision.
    try:
        info = HfApi(token=token or None).model_info(
            repo_id, revision="main", token=token or None, files_metadata=True
        )
        sibling_by_name = {getattr(item, "rfilename", ""): item for item in (getattr(info, "siblings", None) or [])}
    except Exception:
        sibling_by_name = {}

    recovered_any = False
    for filename in filenames:
        expected_size = available.get(filename)
        target = snapshot / filename
        if target.is_file() and (expected_size is None or target.stat().st_size == expected_size):
            recovered_any = True
            continue
        if target.is_symlink():
            try:
                target.unlink()
            except OSError:
                continue
        if expected_size is None:
            continue
        sibling = sibling_by_name.get(filename)
        sha256, blob_id = _sibling_hashes(sibling) if sibling is not None else (None, None)
        if sha256:
            candidates = [
                p for p in blob_files
                if p.stat().st_size == expected_size
                and (p.name.lower() == sha256 or _hash_file_sha256(p) == sha256)
            ]
        elif blob_id:
            # Hugging Face caches non-LFS git objects by their git blob id. The
            # exact id comes from the authenticated repo metadata and is safe to use.
            candidates = [p for p in blob_files if p.stat().st_size == expected_size and p.name.lower() == blob_id]
        else:
            continue
        if len(candidates) != 1:
            continue
        source = candidates[0]
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() or target.is_symlink():
            try:
                target.unlink()
            except OSError:
                continue
        try:
            os.link(source, target)
        except OSError:
            # No copy fallback here: the user's explicit goal is to avoid duplicating
            # several GB. If a hard link cannot be made, MusicRipper will download to
            # its normal model folder using the direct-file downloader below.
            continue
        recovered_any = True
        print(f"ASSET|CACHE_REUSE|{repo_id}/{filename} aus vorhandenem Blob übernommen (Hardlink).", flush=True)
    return snapshot if recovered_any else None


def _hash_file_sha256(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().lower()

def _format_size(value: int) -> str:
    return f"{value / (1024 ** 3):.2f} GB" if value >= 1024 ** 3 else f"{value / (1024 ** 2):.1f} MB"


def download_model_file(
    repo_id: str,
    filename: str,
    destination: str | Path,
    *,
    token: str | None,
    expected_size: int | None = None,
    progress_prefix: str = "ASSET",
    session: requests.Session | None = None,
) -> Path:
    """Stream one Hub file directly to its final local folder, without HF cache symlinks.

    A `.part` file is retained on network failure so a later retry can resume with HTTP Range.
    """
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size > 0:
        if expected_size is None or target.stat().st_size == expected_size:
            return target

    partial = target.with_name(target.name + ".part")
    owns_session = session is None
    client = session or requests.Session()
    url = f"https://huggingface.co/{repo_id}/resolve/main/{quote(filename, safe='/')}?download=true"
    base_headers = {"User-Agent": USER_AGENT}
    if token:
        base_headers["Authorization"] = f"Bearer {token.strip()}"

    try:
        for attempt in range(2):
            offset = partial.stat().st_size if partial.is_file() else 0
            headers = dict(base_headers)
            if offset:
                headers["Range"] = f"bytes={offset}-"
            response = client.get(
                url,
                headers=headers,
                stream=True,
                allow_redirects=True,
                timeout=(30, 180),
            )
            if response.status_code == 416:
                response.close()
                if expected_size is not None and partial.is_file() and partial.stat().st_size == expected_size:
                    os.replace(partial, target)
                    return target
                partial.unlink(missing_ok=True)
                if attempt == 0:
                    continue
                raise RuntimeError(f"HTTP 416 beim Fortsetzen des Downloads von {repo_id}/{filename}.")
            if response.status_code in (401, 403):
                response.close()
                raise PermissionError(
                    f"Hugging Face verweigert den Zugriff auf {repo_id}/{filename} (HTTP {response.status_code}). "
                    "Prüfe die Modellfreigabe für genau dieses Repository und verwende einen Read-Token des freigeschalteten Kontos."
                )
            if response.status_code not in (200, 206):
                try:
                    response.raise_for_status()
                finally:
                    response.close()

            append = response.status_code == 206 and offset > 0
            if not append:
                offset = 0
            mode = "ab" if append else "wb"
            content_range = response.headers.get("Content-Range", "")
            range_match = re.search(r"bytes\s+\d+-\d+/(\d+|\*)", content_range, re.IGNORECASE)
            total_size = expected_size
            if total_size is None and range_match and range_match.group(1) != "*":
                total_size = int(range_match.group(1))
            if total_size is None:
                try:
                    content_length = int(response.headers.get("Content-Length", ""))
                    total_size = offset + content_length
                except (TypeError, ValueError):
                    total_size = None

            last_percent = -1
            try:
                with partial.open(mode) as output:
                    received = offset
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        if not chunk:
                            continue
                        output.write(chunk)
                        received += len(chunk)
                        if total_size:
                            percent = max(0, min(100, int(received * 100 / total_size)))
                            if percent != last_percent:
                                if progress_prefix == "MR_PROGRESS":
                                    event = f"{progress_prefix}|{percent}|{filename} ({_format_size(received)} / {_format_size(total_size)})"
                                else:
                                    event = (
                                        f"{progress_prefix}|PROGRESS|{percent}|{filename} "
                                        f"({_format_size(received)} / {_format_size(total_size)})"
                                    )
                                print(event, flush=True)
                                last_percent = percent
                response.close()
            except Exception:
                response.close()
                raise

            final_size = partial.stat().st_size if partial.is_file() else 0
            if expected_size is not None and final_size != expected_size:
                raise RuntimeError(
                    f"Download unvollständig für {filename}: {final_size} von {expected_size} Bytes. "
                    "Die .part-Datei bleibt für einen Fortsetzungsversuch erhalten."
                )
            if final_size <= 0:
                raise RuntimeError(f"Der Download von {filename} hat eine leere Datei geliefert.")
            os.replace(partial, target)
            print(f"{progress_prefix}|FILE_DONE|{filename}", flush=True)
            return target

        raise RuntimeError(f"Download von {repo_id}/{filename} konnte nicht abgeschlossen werden.")
    finally:
        if owns_session:
            client.close()


def select_t5_files(available: dict[str, int | None]) -> list[str]:
    required = ["config.json", "tokenizer.json", "spiece.model"]
    missing = [name for name in required if name not in available]
    if missing:
        raise RuntimeError("FLAN-T5-Large-Repository unvollständig; fehlende Dateien: " + ", ".join(missing))

    optional = [
        "generation_config.json", "special_tokens_map.json", "tokenizer_config.json", "added_tokens.json"
    ]
    selected = list(required)
    selected.extend(name for name in optional if name in available)
    if "model.safetensors" in available:
        selected.append("model.safetensors")
    elif "pytorch_model.bin" in available:
        selected.append("pytorch_model.bin")
    elif "model.safetensors.index.json" in available:
        selected.append("model.safetensors.index.json")
        selected.extend(name for name in available if name.startswith("model-") and name.endswith(".safetensors"))
    elif "pytorch_model.bin.index.json" in available:
        selected.append("pytorch_model.bin.index.json")
        selected.extend(name for name in available if name.startswith("pytorch_model-") and name.endswith(".bin"))
    else:
        raise RuntimeError("FLAN-T5-Large-Repository enthält keine unterstützten Modellgewichte.")
    return list(dict.fromkeys(selected))


def select_vae_files(available: dict[str, int | None]) -> list[str]:
    if "vae/config.json" not in available:
        raise RuntimeError("Stable-Audio-Repository enthält vae/config.json nicht.")
    weights = next((name for name in (
        "vae/diffusion_pytorch_model.safetensors",
        "vae/diffusion_pytorch_model.bin",
    ) if name in available), None)
    if weights is None:
        raise RuntimeError("Stable-Audio-Repository enthält keine unterstützten VAE-Gewichte.")
    return ["vae/config.json", weights]
