from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from core.sonicmaster_manager import get_sonicmaster_paths


GITHUB_RAW = "https://raw.githubusercontent.com/AMAAI-Lab/SonicMaster/main"


def emit(message: str) -> None:
    print(f"MR_SETUP|{message}", flush=True)


def run_step(command: list[str], *, env: dict[str, str], label: str,
             cwd: Path | None = None) -> None:
    emit(label)
    process = subprocess.Popen(
        command, cwd=str(cwd) if cwd else None, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )
    assert process.stdout is not None
    last_lines: list[str] = []
    for line in process.stdout:
        text = line.strip()
        if not text:
            continue
        last_lines.append(text)
        if len(last_lines) > 8:
            last_lines.pop(0)
        if text.startswith(("ASSET|", "ERROR|")):
            emit(text)
        elif text.startswith(("Downloading ", "Installing ", "Collecting ", "Preparing ")):
            emit(text[:190])
    code = process.wait()
    if code != 0:
        detail = "\n".join(last_lines[-5:])
        raise RuntimeError(f"{label} fehlgeschlagen (Exitcode {code}).\n{detail}")


def download_source_files(source_dir: Path) -> None:
    files = {
        "model.py": f"{GITHUB_RAW}/model.py",
        "utils.py": f"{GITHUB_RAW}/utils.py",
        "configs/tangoflux_config.yaml": f"{GITHUB_RAW}/configs/tangoflux_config.yaml",
        "LICENSE": f"{GITHUB_RAW}/LICENSE",
    }
    for relative, url in files.items():
        target = source_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.stat().st_size > 0:
            continue
        emit(f"Lade offiziellen SonicMaster-Quellcode: {relative}")
        request = urllib.request.Request(url, headers={"User-Agent": "MusicRipper/0.55"})
        with urllib.request.urlopen(request, timeout=60) as response, target.open("wb") as output:
            shutil.copyfileobj(response, output)
        if target.stat().st_size < 100:
            raise RuntimeError(f"Die heruntergeladene Quelldatei ist unvollständig: {relative}")


def setup(token: str) -> None:
    paths = get_sonicmaster_paths()
    paths.root.mkdir(parents=True, exist_ok=True)
    # A failed reinstall must never leave a stale success marker behind.
    (paths.root / "installed.ok").unlink(missing_ok=True)
    paths.hf_home.mkdir(parents=True, exist_ok=True)
    paths.hf_cache.mkdir(parents=True, exist_ok=True)

    # Upstream currently documents Python 3.13. Its requirements pin
    # Torch/TorchAudio 2.4.0, which the official TorchAudio compatibility
    # matrix does not list for Python 3.13. Use the matching 2.6.0 family
    # in a dedicated Python 3.13 environment; MusicRipper's own Python 3.12
    # environment remains untouched.
    uv_exe = shutil.which("uv")
    base_python = None
    if uv_exe:
        run_step([uv_exe, "python", "install", "3.13"], env=os.environ.copy(),
                 label="Installiere die getrennte Python-3.13-Laufzeit für SonicMaster ...")
        found = subprocess.run([uv_exe, "python", "find", "3.13", "--managed-python"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        candidate = found.stdout.strip().splitlines()[-1] if found.stdout.strip() else ""
        if found.returncode == 0 and candidate and Path(candidate).is_file():
            base_python = Path(candidate)
    if base_python is None:
        launcher = shutil.which("py")
        if launcher:
            found = subprocess.run([launcher, "-3.13", "-c", "import sys; print(sys.executable)"],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
            candidate = found.stdout.strip().splitlines()[-1] if found.stdout.strip() else ""
            if found.returncode == 0 and candidate and Path(candidate).is_file():
                base_python = Path(candidate)
    if base_python is None:
        raise RuntimeError(
            "Für SonicMaster wird eine separate Python-3.13-Laufzeit benötigt. "
            "MusicRipper versucht sie über uv zu installieren; uv wurde aber nicht gefunden. "
            "Installiere uv oder Python 3.13 und starte die Einrichtung erneut."
        )

    # Rebuild an incomplete/legacy isolated runtime, never touching the main app venv.
    if paths.runtime_python.is_file():
        version_check = subprocess.run(
            [str(paths.runtime_python), "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if version_check.stdout.strip() != "3.13":
            shutil.rmtree(paths.runtime_dir, ignore_errors=True)
    if not paths.runtime_python.is_file():
        run_step([str(base_python), "-m", "venv", str(paths.runtime_dir)],
                 env=os.environ.copy(), label="Erzeuge isolierte Python-3.13-Umgebung ...")
    if not paths.runtime_python.is_file():
        raise RuntimeError("Die isolierte SonicMaster-Python-Umgebung wurde nicht erstellt.")
    runtime_check = subprocess.run(
        [str(paths.runtime_python), "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if runtime_check.returncode != 0 or runtime_check.stdout.strip() != "3.13":
        raise RuntimeError("Die isolierte SonicMaster-Laufzeit ist nicht Python 3.13.")
    paths.runtime_version_file.write_text("3.13\n", encoding="utf-8")

    env = os.environ.copy()
    env["HF_HOME"] = str(paths.hf_home)
    env["HF_HUB_CACHE"] = str(paths.hf_cache)
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    env["DO_NOT_TRACK"] = "1"
    env["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    env["MUSICRIPPER_SONICMASTER_ROOT"] = str(paths.root)
    env.pop("HF_HUB_OFFLINE", None)
    env.pop("TRANSFORMERS_OFFLINE", None)

    pip = [str(paths.runtime_python), "-m", "pip"]
    run_step(pip + ["install", "--upgrade", "pip"], env=env,
             label="Aktualisiere pip in der getrennten KI-Umgebung ...")

    run_step(
        pip + ["install", "--index-url", "https://download.pytorch.org/whl/cpu",
               "torch==2.6.0", "torchvision==0.21.0", "torchaudio==2.6.0"],
        env=env,
        label="Installiere passende CPU-Versionen von PyTorch, TorchVision und TorchAudio ...",
    )

    # transformers 4.44 pins tokenizers to the 0.19 line. That release has
    # no CPython 3.13 Windows wheel, so pip falls back to building Rust code
    # from source and fails on a normal MusicRipper installation without Rust.
    # Transformers 4.48.3 uses tokenizers>=0.21,<0.22; tokenizers 0.21.1
    # ships a Windows x64 abi3 wheel compatible with CPython 3.13.
    run_step(
        pip + ["install", "--only-binary=:all:", "tokenizers==0.21.1"],
        env=env,
        label="Installiere das fertige Windows-Wheel für Tokenizers (ohne Rust-Build) ...",
    )

    runtime_packages = [
        "transformers==4.48.3", "tokenizers==0.21.1",
        "diffusers==0.30.0", "accelerate==0.34.2",
        "datasets==2.21.0", "librosa==0.11.0", "pandas>=2.2,<3",
        "numpy>=2.1,<3", "safetensors", "sentencepiece", "PyYAML", "soundfile",
        "huggingface_hub==0.25.2", "tqdm",
    ]
    run_step(pip + ["install", "--only-binary=tokenizers", *runtime_packages], env=env,
             label="Installiere die isolierten SonicMaster-Inferenzbibliotheken ...")

    download_source_files(paths.source_dir)
    asset_env = env.copy()
    asset_env["MUSICRIPPER_HF_TOKEN"] = token.strip()
    download_script = Path(__file__).with_name("sonicmaster_download_assets.py")
    if not download_script.is_file() and getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        download_script = bundle_root / "core" / "sonicmaster_download_assets.py"
    if not download_script.is_file():
        raise RuntimeError("Das lokale Modell-Downloadmodul fehlt im Programmordner.")
    run_step(
        [str(paths.runtime_python), str(download_script)],
        env=asset_env,
        label="Lade die lokal benötigten KI-Modellgewichte herunter ...",
        cwd=paths.root,
    )

    # The success marker is written only after packages and all weights have been installed.
    marker = paths.root / "installed.ok"
    marker.write_text("MusicRipper SonicMaster local runtime · Python 3.13 · Torch 2.6.0\n", encoding="utf-8")
    from core.sonicmaster_manager import sonicmaster_install_status
    status = sonicmaster_install_status()
    if not status["installed"]:
        marker.unlink(missing_ok=True)
        raise RuntimeError("Einrichtung unvollständig. Es fehlen: " + ", ".join(status["missing"]))
    emit("FERTIG|SonicMaster ist lokal installiert und kann offline verwendet werden.")


def main() -> int:
    # A token is only required when one or more gated/public model assets are
    # still missing. Fully imported local model sets can install the runtime offline.
    token = os.environ.get("MUSICRIPPER_HF_TOKEN", "").strip()
    try:
        setup(token)
    except Exception as exc:
        emit(f"ERROR|{type(exc).__name__}: {exc}")
        return 1
    finally:
        os.environ.pop("MUSICRIPPER_HF_TOKEN", None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
