from pathlib import Path

from core import stems


def test_demucs_cache_is_moved_to_per_user_local_storage(tmp_path, monkeypatch):
    project_root = tmp_path / "project"
    bundled = project_root / "assets" / "models" / "demucs"
    bundled.mkdir(parents=True)
    model_file = bundled / "models--StemSplitio--htdemucs-6s-onnx" / "model.onnx"
    model_file.parent.mkdir(parents=True)
    model_file.write_bytes(b"local-model-weights")

    appdata = tmp_path / "localappdata"
    monkeypatch.setenv("LOCALAPPDATA", str(appdata))
    monkeypatch.setattr(stems, "get_project_root", lambda: project_root)
    central_root = tmp_path / "central_models"
    monkeypatch.setattr("core.model_paths.user_models_root", lambda: central_root)

    cache = stems.get_model_cache_dir()

    assert cache == central_root / "Demucs"
    assert (cache / "HT-Demucs-6S" / "models--StemSplitio--htdemucs-6s-onnx" / "model.onnx").read_bytes() == b"local-model-weights"
    assert model_file.exists()  # bundled source remains unchanged


def test_demucs_cache_copies_other_bundled_models_without_overwriting_existing(tmp_path, monkeypatch):
    project_root = tmp_path / "project"
    bundled = project_root / "assets" / "models" / "demucs"
    ft = bundled / "models--StemSplitio--htdemucs-ft-bass-onnx" / "model.onnx"
    six = bundled / "models--StemSplitio--htdemucs-6s-onnx" / "model.onnx"
    ft.parent.mkdir(parents=True)
    six.parent.mkdir(parents=True)
    ft.write_bytes(b"bundled-ft")
    six.write_bytes(b"bundled-6s")

    appdata = tmp_path / "localappdata"
    writable = tmp_path / "central_models" / "Demucs" / "HT-Demucs-FT" / "Bass"
    (writable / "models--StemSplitio--htdemucs-ft-bass-onnx").mkdir(parents=True)
    (writable / "models--StemSplitio--htdemucs-ft-bass-onnx" / "model.onnx").write_bytes(b"newer-user-ft")
    monkeypatch.setenv("LOCALAPPDATA", str(appdata))
    monkeypatch.setattr(stems, "get_project_root", lambda: project_root)
    central_root = tmp_path / "central_models"
    monkeypatch.setattr("core.model_paths.user_models_root", lambda: central_root)

    cache = stems.get_model_cache_dir()

    assert (cache / "HT-Demucs-FT" / "Bass" / "models--StemSplitio--htdemucs-ft-bass-onnx" / "model.onnx").read_bytes() == b"newer-user-ft"
    assert (cache / "HT-Demucs-6S" / "models--StemSplitio--htdemucs-6s-onnx" / "model.onnx").read_bytes() == b"bundled-6s"
