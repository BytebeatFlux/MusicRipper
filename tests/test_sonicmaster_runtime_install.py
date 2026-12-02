from pathlib import Path


def test_sonicmaster_runtime_uses_python313_compatible_tokenizers_wheel() -> None:
    source = (Path(__file__).parents[1] / "core" / "sonicmaster_setup.py").read_text(encoding="utf-8")
    assert '"transformers==4.48.3"' in source
    assert '"tokenizers==0.21.1"' in source
    assert '"--only-binary=:all:"' in source
    assert '"--only-binary=tokenizers"' in source


def test_sonicmaster_access_dialog_has_clipboard_paste_and_token_visibility() -> None:
    source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    start = source.index("    def _open_sonicmaster_access_dialog(")
    end = source.index("    def _start_sonicmaster_setup(", start)
    dialog_source = source[start:end]
    assert "clipboard_get()" in dialog_source
    assert 'text="Einfügen"' in dialog_source
    assert 'text="Anzeigen"' in dialog_source
    assert 'token_entry.configure(show=' in dialog_source
    assert "cached_token = self._read_cached_huggingface_token()" in dialog_source


def test_sonicmaster_setup_windows_are_minimizable_and_non_modal() -> None:
    source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    start = source.index("    def _open_sonicmaster_access_dialog(")
    end = source.index("    def _prompt_partitur_setup(", start)
    setup_source = source[start:end]
    assert "dialog.iconify()" in setup_source
    assert "window.iconify()" in setup_source
    assert 'text="Minimieren"' in setup_source
    assert "dialog.grab_set()" not in setup_source
    assert "window.grab_set()" not in setup_source


def test_sonicmaster_access_dialog_shows_paste_action_only_when_gated_vae_is_missing():
    source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    start = source.index("    def _open_sonicmaster_access_dialog(")
    end = source.index("    def _start_sonicmaster_setup(", start)
    dialog_source = source[start:end]
    assert 'text="Einfügen"' in dialog_source
    assert 'if not vae_already_ready:' in dialog_source
    assert "self._read_cached_huggingface_token()" in dialog_source
    assert 'text="Minimieren"' in dialog_source


def test_partitur_access_dialog_has_paste_button_and_minimize_action():
    source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    start = source.index("    def _open_partitur_access_dialog(")
    end = source.index("    def _start_partitur_setup(", start)
    dialog_source = source[start:end]
    assert 'text="Einfügen"' in dialog_source
    assert "clipboard_get()" in dialog_source
    assert 'text="Minimieren"' in dialog_source


def test_sonicmaster_download_assets_use_direct_http_and_cache_recovery():
    source = (Path(__file__).parents[1] / "core" / "sonicmaster_download_assets.py").read_text(encoding="utf-8")
    assert "download_model_file" in source
    assert "restore_cached_repo_files" in source
    assert "snapshot_download" not in source
    assert "hf_hub_download" not in source


def test_partitur_download_uses_direct_http_not_hf_snapshot_symlinks():
    source = (Path(__file__).parents[1] / "core" / "partitur_setup.py").read_text(encoding="utf-8")
    assert "download_model_file" in source
    assert "list_model_files" in source
    assert "snapshot_download" not in source


def test_pyinstaller_includes_external_runtime_source_dependencies_as_files():
    spec = (Path(__file__).parents[1] / "MusicRipper.spec").read_text(encoding="utf-8")
    for filename in (
        "sonicmaster_runtime_worker.py", "sonicmaster_download_assets.py",
        "sonicmaster_manager.py", "model_manager.py", "model_paths.py",
        "local_model_import.py", "hf_direct_download.py",
    ):
        assert f'"{filename}"' in spec


def test_sonicmaster_setup_dialog_supports_determinate_download_progress():
    source = (Path(__file__).parents[1] / "ui" / "app.py").read_text(encoding="utf-8")
    assert 'payload.startswith("ASSET|PROGRESS|")' in source
    assert '"sonicmaster_setup_progress"' in source
    assert 'bar.configure(mode="determinate")' in source
