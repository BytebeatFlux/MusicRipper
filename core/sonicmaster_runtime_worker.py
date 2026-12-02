from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path


_PROTOCOL_OUT = sys.stdout


def emit(event: str, **payload) -> None:
    data = {"event": event, **payload}
    _PROTOCOL_OUT.write(json.dumps(data, ensure_ascii=False) + "\n")
    _PROTOCOL_OUT.flush()


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    return parser.parse_args()


def ensure_project_import_path() -> Path:
    """Make the MusicRipper package importable from the isolated runtime."""
    project_root = Path(__file__).resolve().parents[1]
    root_text = str(project_root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    return project_root


def load_local_models(root: Path):
    sys.stdout = sys.stderr
    source_dir = root / "source"
    # This script is launched by absolute path from the separate Python 3.13
    # runtime, with cwd set to the downloaded upstream source directory.
    ensure_project_import_path()
    if str(source_dir) not in sys.path:
        sys.path.insert(0, str(source_dir))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    import torch
    import torchaudio
    import yaml
    import soundfile as sf
    import numpy as np
    from safetensors.torch import load_file
    from diffusers import AutoencoderOobleck
    from model import TangoFlux
    from core.sonicmaster_manager import find_t5_snapshot, find_vae_snapshot, get_sonicmaster_paths

    model_paths = get_sonicmaster_paths()
    t5_snapshot = find_t5_snapshot(model_paths)
    vae_snapshot = find_vae_snapshot(model_paths)
    if t5_snapshot is None:
        raise RuntimeError("Lokaler FLAN-T5-Large-Textencoder fehlt. Bitte Modellverwaltung öffnen.")
    if vae_snapshot is None:
        raise RuntimeError("Lokaler Stable-Audio-VAE fehlt. Bitte Modellverwaltung öffnen.")

    torch.set_num_threads(max(2, min(8, (os.cpu_count() or 4) - 2)))
    try:
        torch.set_num_interop_threads(2)
    except RuntimeError:
        pass
    device = "cuda" if torch.cuda.is_available() else "cpu"
    emit("status", message="Lade FLAN-T5-Large und SonicMaster in den Arbeitsspeicher ...")
    cfg_path = source_dir / "configs" / "tangoflux_config.yaml"
    with cfg_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    # Pass the explicitly registered local FLAN-T5 directory. Without this
    # argument the upstream model constructor falls back to the Hub model ID,
    # which can attempt a network/cache lookup and create Windows symlinks.
    model = TangoFlux(config=config["model"], text_encoder_dir=str(t5_snapshot))
    state = load_file(str(model_paths.checkpoint_path), device="cpu")
    model.load_state_dict(state, strict=False)
    del state
    model.to(device).eval()
    for parameter in model.text_encoder.parameters():
        parameter.requires_grad = False
    model.text_encoder.eval()

    emit("status", message="Lade Stable-Audio-VAE aus lokalem Modellcache ...")
    # Both folders can be registered from an existing local Hugging Face cache
    # or downloaded directly by MusicRipper. Paths are local and no network
    # fallback is permitted during inference.
    vae = AutoencoderOobleck.from_pretrained(
        str(vae_snapshot), subfolder="vae", local_files_only=True,
        use_safetensors=True,
    ).to(device).eval()
    emit("ready", device=device, runtime="CPU" if device == "cpu" else "CUDA")
    return torch, torchaudio, sf, np, model, vae, device


def process_track(torch, torchaudio, sf, np, model, vae, device,
                  input_path: Path, output_path: Path, prompt: str, steps: int):
    import gc
    import torch.nn.functional as F

    if not input_path.is_file():
        raise FileNotFoundError(f"Eingabedatei nicht gefunden: {input_path}")
    if steps not in {10, 15, 20}:
        raise ValueError("Inference-Schritte müssen 10, 15 oder 20 sein.")
    waveform, sample_rate = torchaudio.load(str(input_path))
    if waveform.ndim != 2 or waveform.shape[-1] == 0:
        raise ValueError("Die Eingabe enthält keine gültigen Audiodaten.")
    if waveform.shape[0] == 1:
        waveform = waveform.repeat(2, 1)
    elif waveform.shape[0] > 2:
        waveform = waveform[:2, :]
    target_rate = 44100
    if sample_rate != target_rate:
        waveform = torchaudio.functional.resample(waveform, sample_rate, target_rate)
    original_frames = int(waveform.shape[-1])
    chunk_samples = 30 * target_rate
    overlap_samples = 10 * target_rate
    stride_samples = chunk_samples - overlap_samples
    total_chunks = max(1, (max(0, original_frames - 1) // stride_samples) + 1)

    waveform = waveform.to(device)
    final = None
    previous_condition = None
    alpha = torch.linspace(1.0, 0.0, steps=overlap_samples, device="cpu").view(1, 1, -1)

    with torch.inference_mode():
        chunk_index = 0
        for start in range(0, original_frames, stride_samples):
            chunk_index += 1
            end = min(start + chunk_samples, original_frames)
            source_chunk = waveform[:, start:end]
            valid_samples = int(source_chunk.shape[-1])
            if valid_samples < chunk_samples:
                source_chunk = F.pad(source_chunk, (0, chunk_samples - valid_samples))
            latent = vae.encode(source_chunk.unsqueeze(0)).latent_dist.mode()
            latent = latent[0].unsqueeze(0).transpose(1, 2)
            result_latent = model.inference_flow(
                latent, prompt, audiocond_latents=previous_condition,
                num_inference_steps=steps, timesteps=None,
                guidance_scale=1.0, duration=30, seed=0,
                disable_progress=True, num_samples_per_prompt=1,
                callback_on_step_end=None, solver="Euler",
            )
            decoded = vae.decode(result_latent.transpose(2, 1)).sample.detach().cpu()
            decoded = torch.nan_to_num(decoded).clamp(-1.0, 1.0)
            # Carry the final ten seconds into the next chunk, as in the official
            # full-song example, while encoding only one chunk at a time to limit RAM.
            carry = decoded[:, :, -overlap_samples:].to(device)
            previous_condition = vae.encode(carry).latent_dist.mode().transpose(1, 2)

            if final is None:
                final = decoded
            else:
                previous_tail = final[:, :, -overlap_samples:]
                current_head = decoded[:, :, :overlap_samples]
                blended = previous_tail * alpha + current_head * (1.0 - alpha)
                final = torch.cat(
                    [final[:, :, :-overlap_samples], blended, decoded[:, :, overlap_samples:]],
                    dim=2,
                )
            emit("progress", message=f"KI-Mastering: Audioblock {chunk_index}/{total_chunks}")
            del source_chunk, latent, result_latent, decoded, carry
            gc.collect()

    if final is None:
        raise RuntimeError("SonicMaster hat kein Audiosignal erzeugt.")
    final = final[:, :, :original_frames]
    result = final.squeeze(0).numpy().T.astype(np.float32, copy=False)
    if not np.isfinite(result).all():
        raise RuntimeError("SonicMaster hat ungültige Werte erzeugt; Ergebnis wurde verworfen.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output_path), result, target_rate, subtype="PCM_24", format="WAV")
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError("SonicMaster-Ausgabe konnte nicht gespeichert werden.")
    return {"output": str(output_path), "duration_seconds": original_frames / target_rate,
            "chunks": total_chunks, "device": device, "steps": steps}


def main() -> int:
    args = parse_args()
    root = Path(args.root).resolve()
    try:
        torch, torchaudio, sf, np, model, vae, device = load_local_models(root)
    except BaseException as exc:
        emit("error", message=f"Modell konnte nicht geladen werden: {type(exc).__name__}: {exc}")
        return 2

    try:
        for line in sys.stdin:
            try:
                command = json.loads(line)
            except json.JSONDecodeError:
                continue
            action = command.get("action")
            if action == "close":
                break
            if action != "process":
                continue
            try:
                result = process_track(
                    torch, torchaudio, sf, np, model, vae, device,
                    Path(command["input"]), Path(command["output"]),
                    str(command["prompt"]), int(command.get("steps", 20)),
                )
                emit("done", **result)
            except BaseException as exc:
                emit("error", message=f"{type(exc).__name__}: {exc}")
    finally:
        try:
            del model, vae
        except Exception:
            pass
        try:
            import gc
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
    emit("closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
