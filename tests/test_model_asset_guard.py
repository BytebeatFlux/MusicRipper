from pathlib import Path

from tools.model_asset_guard import find_model_payloads, inspect_pyinstaller_toc, is_model_payload


def test_detects_onnx_weights_even_with_generic_name(tmp_path: Path):
    model = tmp_path / "random-name.onnx"
    model.write_bytes(b"not a real model")
    assert find_model_payloads([tmp_path]) == [str(model)]


def test_detects_huggingface_model_bin(tmp_path: Path):
    model = tmp_path / "hub" / "models--Systran--faster-whisper-medium" / "snapshots" / "abc" / "model.bin"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"fake")
    assert is_model_payload(model)
    assert find_model_payloads([tmp_path]) == [str(model)]


def test_detects_common_checkpoint_formats(tmp_path: Path):
    paths = ["weights.safetensors", "checkpoint.pth", "demucs.th", "engine.gguf", "nmp.tflite", "network.h5"]
    for name in paths:
        (tmp_path / name).write_bytes(b"fake")
    found = {Path(value).name for value in find_model_payloads([tmp_path])}
    assert found == set(paths)


def test_ignores_regular_audio_test_fixtures_and_python_sources(tmp_path: Path):
    (tmp_path / "fixture.wav").write_bytes(b"audio")
    (tmp_path / "fixture.mid").write_bytes(b"midi")
    (tmp_path / "module.py").write_text("pass", encoding="utf-8")
    assert find_model_payloads([tmp_path]) == []


def test_source_scan_skips_virtualenv_but_not_project_model_paths(tmp_path: Path):
    venv_model = tmp_path / ".venv" / "Lib" / "site-packages" / "vendor" / "nmp.onnx"
    venv_model.parent.mkdir(parents=True)
    venv_model.write_bytes(b"fake")
    project_model = tmp_path / "assets" / "models" / "demucs" / "model.onnx"
    project_model.parent.mkdir(parents=True)
    project_model.write_bytes(b"fake")
    found = find_model_payloads([tmp_path], source_scan=True)
    assert found == [str(project_model)]


def test_pyinstaller_toc_checks_both_destination_and_source(tmp_path: Path):
    source = tmp_path / "nmp.onnx"
    source.write_bytes(b"fake")
    problems = inspect_pyinstaller_toc(
        [("renamed-resource.dat", str(source), "DATA"), ("models/checkpoint.pth", "safe.txt", "DATA")],
        section="datas",
    )
    assert len(problems) == 2
    assert any("Quelldatei" in value for value in problems)
    assert any("Zielpfad" in value for value in problems)


def test_detects_model_weights_hidden_inside_zip_or_wheel(tmp_path: Path):
    import zipfile

    archive = tmp_path / "dependency.whl"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("vendor/runtime.py", "pass\n")
        bundle.writestr("vendor/assets/nmp.onnx", b"fake-model")

    found = find_model_payloads([tmp_path])
    assert len(found) == 1
    assert found[0].endswith("dependency.whl!/vendor/assets/nmp.onnx")


def test_detects_whisper_and_sharded_pytorch_bin_weight_names(tmp_path: Path):
    paths = [
        "ggml-large-v3-turbo.bin",
        "pytorch_model-00001-of-00002.bin",
        "diffusion_pytorch_model-00001-of-00002.bin",
    ]
    for name in paths:
        (tmp_path / name).write_bytes(b"fake")
    found = {Path(value).name for value in find_model_payloads([tmp_path])}
    assert found == set(paths)
