from pathlib import Path

import pytest

from core.partitur_setup import model_page_url, model_repo_id


def test_muscriptor_repository_and_page_are_specific_to_selected_size():
    for size in ("small", "medium", "large"):
        assert model_repo_id(size) == f"MuScriptor/muscriptor-{size}"
        assert model_page_url(size) == f"https://huggingface.co/MuScriptor/muscriptor-{size}"


def test_muscriptor_repository_size_is_validated():
    with pytest.raises(ValueError):
        model_repo_id("turbo")


def test_ui_uses_selected_model_size_and_has_visible_catalog_progress_window():
    app_source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    assert "HF_PARTITUR_MODEL_URL" not in app_source
    assert "MuScriptor/muscriptor-medium" not in app_source
    assert "_partitur_model_url(model_size)" in app_source
    assert "def _show_catalog_model_download_window" in app_source
    assert "ctk.CTkProgressBar(" in app_source
    assert "catalog_model_download_label" in app_source
    assert "def _close_catalog_model_download_window" in app_source
    assert "from core.model_paths import user_models_root" in app_source


def test_partitur_download_uses_the_central_size_specific_folder_and_registers_it(
    tmp_path, monkeypatch
):
    import sys
    from types import ModuleType
    from core import partitur_setup

    model_root = tmp_path / "KI Modelle" / "Musik"
    monkeypatch.setattr(partitur_setup, "user_model_root", lambda: model_root)
    monkeypatch.setattr(
        partitur_setup, "list_model_files",
        lambda repo_id, token: {"model.safetensors": 12, "config.json": 4},
    )
    registered = {}
    monkeypatch.setattr(
        partitur_setup, "register_model_path",
        lambda key, path, root=None: registered.update({key: (Path(path), Path(root))}),
    )

    def fake_download(repo_id, filename, destination, **kwargs):
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"model-weights" if filename == "model.safetensors" else b"{}")
        return destination

    monkeypatch.setattr(partitur_setup, "download_model_file", fake_download)
    fake_hf = ModuleType("huggingface_hub")
    fake_hf.get_token = lambda: "hf_test_token"
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake_hf)

    result = partitur_setup.download_model("small")

    expected = model_root / "MuScriptor" / "Small" / "model.safetensors"
    assert result == expected
    assert result.is_file()
    assert registered["muscriptor_small"] == (expected, model_root)


def test_hugging_face_access_denied_is_recognized():
    from core.partitur_setup import is_hf_access_denied_message

    assert is_hf_access_denied_message(
        "Hugging Face denied access to MuScriptor/muscriptor-small (HTTP 403)"
    )


def test_ui_parses_download_percentage_and_keeps_a_visible_partitur_window():
    app_source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    assert 'line.startswith("MR_PROGRESS|")' in app_source
    assert 'progress.configure(mode="determinate")' in app_source
    assert 'window.title(f"MusicRipper – MuScriptor {model_size.title()} einrichten")' in app_source
    assert 'window.protocol("WM_DELETE_WINDOW", window.iconify)' in app_source
