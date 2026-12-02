# Third-party model and component notices

## Spotify Basic Pitch ONNX model (separate download)

Project: https://github.com/spotify/basic-pitch
Pinned upstream source version: Basic Pitch 0.4.0, commit `9991303bba609a3b93089d13ec80d1d495083596`
Model file: `basic_pitch/saved_models/icassp_2022/nmp.onnx`
License: Apache License 2.0, as published by Spotify for Basic Pitch.
SHA-256: `2c3c1d144bfa61ad236e92e169c13535c880469a12a047d4e73451f2c059a0ec`
Expected size: 230,444 bytes.

The ONNX model is **not** bundled with MusicRipper, its source repository, PyInstaller output, or Windows installer. It is downloaded only after the user selects Basic Pitch and confirms the download. MusicRipper verifies the pinned SHA-256 digest before saving the file under the user-selected model library (`BasicPitch/ONNX/nmp.onnx`). The model's upstream license is independent of the MusicRipper project license.

## Silero VAD v6.2.3 (separate download for Whisper VAD)

Project: https://github.com/snakers4/silero-vad
Pinned source revision: `5cd7945676eb32225748052e2e6a0580e4686a08`
Model file: `src/silero_vad/data/silero_vad.onnx` (stored locally as `silero_vad_v6.onnx`)
SHA-256: `1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3`
License: MIT License (Silero Team; the upstream maintainer confirmed MIT for this model revision in GitHub Discussion #817).

The model is **not** bundled with the MusicRipper repository, Python package, PyInstaller output, portable ZIP, or Windows installer. It is downloaded only when Whisper transcription is selected and the user explicitly approves the missing-model download. The file is stored under the user's selected model library at `Transcription/SileroVAD/silero_vad_v6.onnx`; MusicRipper verifies the pinned SHA-256 digest before use. Qwen3-ASR does not require this VAD asset.

Source: https://github.com/snakers4/silero-vad/tree/5cd7945676eb32225748052e2e6a0580e4686a08/src/silero_vad/data
License: https://github.com/snakers4/silero-vad/blob/5cd7945676eb32225748052e2e6a0580e4686a08/LICENSE
License confirmation: https://github.com/snakers4/silero-vad/discussions/817

MIT License

Copyright (c) 2020-present Silero Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## MuScriptor (optional component)

Project: https://github.com/muscriptor/muscriptor

MuScriptor is an optional multi-instrument automatic music transcription component. Its code and its published model weights are distributed under different terms. The published model weights require acceptance of the CC BY-NC 4.0 license on the Hugging Face model page before downloading. MusicRipper does not bundle the MuScriptor weights. On first use, the application asks for user approval, opens the official model page for license acceptance, and can then install the package and download the weights in the background. The user's Hugging Face read token is stored only by the official Hugging Face local credential mechanism and is not written to MusicRipper settings. After setup, inference uses the local weights; audio files are not sent to Hugging Face.

Model page: https://huggingface.co/MuScriptor/muscriptor-medium
License: https://creativecommons.org/licenses/by-nc/4.0/

## Demucs ONNX

Project: https://github.com/StemSplit/demucs-onnx
Model files are downloaded from the upstream model repositories or used from the local cache. MusicRipper does not claim ownership of third-party model weights.


## SonicMaster (optional neural mastering engine)

Project: https://github.com/AMAAI-Lab/SonicMaster
Model: https://huggingface.co/amaai-lab/SonicMaster
License: Apache License 2.0 for the upstream code and SonicMaster model repository. Model weights are not bundled in MusicRipper.

SonicMaster is downloaded and installed only after explicit user consent. Its local inference runtime is isolated from MusicRipper's Python 3.12 environment. The application downloads only the inference source files and model assets needed for local use.

### FLAN-T5-Large text encoder

Repository: https://huggingface.co/google/flan-t5-large
License: Apache License 2.0. Only the safetensors weights and required tokenizer/configuration files are downloaded.

### Stable Audio Open VAE

Repository: https://huggingface.co/stabilityai/stable-audio-open-1.0
License: Stability AI Community License. The repository is gated; the user must personally review and accept the applicable access terms on Hugging Face before MusicRipper can download the VAE. MusicRipper does not claim to accept those terms on the user's behalf.

The user's Hugging Face read token is passed only to the one-time model download process and is not written into MusicRipper settings. Audio tracks are never uploaded; inference is performed locally after download.


## DAMP ML mastering engine (optional, external Windows package)

Project/source: https://github.com/bogware/damp
Release downloads: https://github.com/bogware/damp/releases
License: GNU Affero General Public License version 3 (AGPL-3.0).

DAMP is not bundled with MusicRipper. If the user explicitly selects DAMP ML and confirms setup, MusicRipper downloads the official portable Windows x64 release, checks the release-provided SHA-256 digest, validates the archive layout, and installs it separately under the configured model library. DAMP's `mastering5` mode uses a pretrained machine-learning sound-quality model to score parameter-search candidates; it is not a generative audio model. Refer to the upstream repository and license for source and redistribution obligations.
