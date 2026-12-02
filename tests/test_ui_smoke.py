"""Display-lose GUI-Tests mit einem strengen tkinter/customtkinter-Fake (siehe tests/fake_tk.py).

Sie fangen genau die Fehlerklasse ab, die statische Prüfer nicht sehen: falsche Methodenaufrufe auf
Widgets/Variablen, vergessene Attribute und Ereignisbehandlung, die bei einem Fehler stehen bleibt.
"""
import importlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_tk import install  # noqa: E402

PAGES = ["dashboard", "stems", "midi", "score", "mastering", "analysis", "transcription",
         "hardware", "models", "settings"]


def make_app(tmp_path, monkeypatch, **settings):
    handle = install()
    appdata = tmp_path / "appdata"
    (appdata / "MusicRipper").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("MUSICRIPPER_MODELS_DIR", raising=False)
    base = {"model_folder": str(tmp_path / "models"), "output_folder": str(tmp_path / "out")}
    base.update(settings)
    (appdata / "MusicRipper" / "settings.json").write_text(json.dumps(base), encoding="utf-8")
    for name in [n for n in sys.modules if n in ("ui.app", "ui.widgets")]:
        del sys.modules[name]
    module = importlib.import_module("ui.app")
    app = module.MusicRipperApp()
    return app, module, handle


def teardown(handle):
    for name in [n for n in sys.modules if n in ("ui.app", "ui.widgets")]:
        del sys.modules[name]
    handle.uninstall()


def test_every_page_builds_and_navigation_marks_the_active_page(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        for page in PAGES:
            app._show_page(page)
            assert app.active_page == page
            assert app.nav_indicators[page].cget("fg_color") == module.CYAN
        app._show_page("dashboard")
        assert app.nav_indicators["models"].cget("fg_color") == "transparent"
        assert set(app.task_cards) == {"stems", "midi", "score", "analysis", "mastering", "transcription"}
    finally:
        teardown(handle)


def test_switching_transcription_engine_updates_the_model_menu(tmp_path, monkeypatch):
    # Regression: früher AttributeError, weil .configure(values=...) auf einer StringVar aufgerufen wurde.
    app, module, handle = make_app(tmp_path, monkeypatch, transcription_engine="whisper")
    try:
        assert app.transcription_engine == "whisper"         # gespeicherte Wahl bleibt erhalten
        app._show_page("transcription")
        app._on_transcription_engine_change("Qwen3-ASR 1.7B · Gesang & Musik (empfohlen)")
        assert app.transcription_engine == "qwen3-asr"
        assert any("Qwen3-ASR" in value for value in app.whisper_model_menu.cget("values"))
        app._on_transcription_engine_change("Whisper · Large-v3-Turbo / Large-v3")
        assert app.transcription_engine == "whisper"
        assert any("Whisper Medium" in value for value in app.whisper_model_menu.cget("values"))
        assert json.loads((tmp_path / "appdata" / "MusicRipper" / "settings.json").read_text())["transcription_engine"] == "whisper"
    finally:
        teardown(handle)


def test_queue_accepts_every_supported_format_and_expands_folders(tmp_path, monkeypatch):
    from core.media_types import SUPPORTED_EXTENSIONS
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        album = tmp_path / "album"
        (album / "cd2").mkdir(parents=True)
        for index, ext in enumerate(sorted(SUPPORTED_EXTENSIONS)):
            (album / f"track{index:02d}{ext}").write_bytes(b"x")
        (album / "cd2" / "bonus.flac").write_bytes(b"x")
        (album / "notes.txt").write_text("kein Audio")
        app._show_page("dashboard")
        app._add_paths([album])
        names = {p.name for p in app.queue_files}
        assert len(app.queue_files) == len(SUPPORTED_EXTENSIONS) + 1
        assert "bonus.flac" in names and "notes.txt" not in names
        assert any(n.endswith(".wma") for n in names) and any(n.endswith(".mkv") for n in names)
        app._add_paths([album])                               # keine Duplikate
        assert len(app.queue_files) == len(SUPPORTED_EXTENSIONS) + 1
    finally:
        teardown(handle)


def test_queue_reorder_remove_and_clear(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        files = []
        for name in ("a.mp3", "b.mp3", "c.mp3"):
            (tmp_path / name).write_bytes(b"x")
            files.append(tmp_path / name)
        app._add_paths(files)
        app.move_file(files[2], -1)
        assert [p.name for p in app.queue_files] == ["a.mp3", "c.mp3", "b.mp3"]
        app.move_file(files[0], -1)                            # an der Spitze: keine Änderung
        assert app.queue_files[0].name == "a.mp3"
        app.remove_file(files[1])
        assert [p.name for p in app.queue_files] == ["a.mp3", "c.mp3"]
        app.clear_queue()
        assert app.queue_files == []
    finally:
        teardown(handle)


def test_presets_switch_steps_and_cards(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._apply_preset("Liedtext")
        assert [k for k, v in app.task_selection.items() if v] == ["transcription"]
        assert app.task_cards["transcription"].cget("border_color") == module.CYAN
        assert app.task_cards["stems"].cget("border_color") == module.BORDER
        app._apply_preset("Karaoke / Instrumental")
        assert app.task_selection["stems"] and app.stem_output_mode == "vocals_instrumental"
        app._apply_preset("Komplettpaket")
        assert all(app.task_selection.values())
        assert app.dashboard_tiles["steps"].cget("text") == "6 von 6"
    finally:
        teardown(handle)


def test_event_loop_survives_a_failing_handler_and_keeps_scheduling(tmp_path, monkeypatch):
    # Regression: eine Ausnahme in einem Handler beendete früher die gesamte Ereignisschleife.
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._after.clear()
        app.events.put(("queue_meta", "unvollständig"))       # falsche Tupel-Länge -> ValueError im Handler
        app._drain_events()                                    # darf nicht werfen
        assert any(func == app._drain_events for _ms, func, _a in app._after.values())
        app.events.put(("status", "weiter geht es"))
        app._drain_events()
        assert app.footer_status.cget("text") == "weiter geht es"
    finally:
        teardown(handle)


def test_pipeline_done_failure_still_unlocks_the_buttons(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app.busy = True
        app.start_button.configure(state="disabled")
        monkeypatch.setattr(app, "_finish_pipeline_progress_window",
                            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kaputt")))
        app.events.put(("pipeline_done", [], False))
        app._drain_events()
        assert app.busy is False and app.start_button.cget("state") == "normal"
    finally:
        teardown(handle)


def test_progress_window_is_reset_when_reused_for_a_second_run(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._open_pipeline_progress_window(total_songs=2, task_labels=["Stems"])
        app._update_pipeline_progress(3, 4)
        assert app.pipeline_detail_percent.cget("text") == "75 %"
        app._finish_pipeline_progress_window([], False)
        assert app.pipeline_open_button is not None            # Ergebnisordner-Button nach dem Lauf
        window = app.pipeline_detail_window
        app._open_pipeline_progress_window(total_songs=1, task_labels=["MIDI"])
        assert app.pipeline_detail_window is window            # Fenster wird wiederverwendet ...
        assert app.pipeline_detail_percent.cget("text") == "0 %"   # ... aber zurückgesetzt
        assert app.pipeline_units_done == 0 and app.pipeline_open_button is None
        assert app.pipeline_detail_after_id is not None        # Uhr läuft wieder
    finally:
        teardown(handle)


def test_interrupted_job_is_offered_for_resume(tmp_path, monkeypatch):
    from core.job_store import JobStore
    song = tmp_path / "rest.mp3"
    song.write_bytes(b"x")
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        store = JobStore()                                    # liegt unter dem Test-APPDATA
        store.create([str(song)], ["transcription"], str(tmp_path / "out"))
        app._show_page("dashboard")
        app._offer_resume_interrupted_jobs()
        assert handle.dialogs.titles("askyesno") == ["Unterbrochene Verarbeitung gefunden"]
        assert [p.name for p in app.queue_files] == ["rest.mp3"]
        assert [k for k, v in app.task_selection.items() if v] == ["transcription"]
    finally:
        teardown(handle)


def test_reference_profile_without_file_blocks_the_start(tmp_path, monkeypatch):
    song = tmp_path / "s.mp3"
    song.write_bytes(b"x")
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._apply_preset("Nur mastern")
        app.mastering_mode, app.mastering_engine, app.mastering_reference_path = "reference", "dsp", ""
        monkeypatch.setattr(app, "_open_mastering_settings", lambda: None)
        app._add_paths([song])
        app.start_pipeline()
        assert "Referenz fehlt" in handle.dialogs.titles("showwarning")
        assert app.busy is False and app.worker_thread is None
    finally:
        teardown(handle)


def test_diagnostics_export_from_settings(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch, hf_token="geheim")
    try:
        app._show_page("settings")
        target = tmp_path / "diag.zip"
        handle.dialogs.answers["asksaveasfilename"] = str(target)
        app.export_diagnostics_dialog()
        with zipfile.ZipFile(target) as archive:
            assert "geheim" not in archive.read("einstellungen.json").decode("utf-8")
            assert "system.json" in archive.namelist()
    finally:
        teardown(handle)


def test_labels_shrink_their_wraplength_on_narrow_windows(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._show_page("stems")
        app.page_host.winfo_width = lambda: 700
        app._apply_wrap_update()
        widths = [w.cget("wraplength") for w in module.iter_widgets(app._active_page_frame)
                  if isinstance(w, module.Label) and w._base_wrap]
        assert widths and max(widths) <= 700 - 110
    finally:
        teardown(handle)


def _find(widgets, text):
    return next(w for w in widgets if getattr(w, "_text", None) == text)


def _click(widget):
    for handler in widget._bindings["<Button-1>"]:
        handler(None)


def _visible(widget):
    return widget.master._pack_info is not None


def test_mastering_dialog_has_three_ways_and_only_shows_the_relevant_details(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._open_mastering_settings()
        widgets = list(module.iter_widgets(app.mastering_dialog))
        texts = {getattr(w, "_text", None) for w in widgets}
        assert {"Automatisch (empfohlen)", "Wie ein Referenzsong", "KI-Mastering (optional)"} <= texts
        # ITO-Master / SIREN gibt es nicht mehr
        assert not any(t and ("ITO" in t or "SIREN" in t) for t in texts if isinstance(t, str))
        reference_title, ai_title, character_title = (_find(widgets, "Referenzsong"), _find(widgets, "KI-Verfahren wählen"),
                                                      _find(widgets, "Klangcharakter"))
        assert not _visible(reference_title) and not _visible(ai_title) and _visible(character_title)   # Standard: Automatisch
        _click(_find(widgets, "Wie ein Referenzsong"))
        assert _visible(reference_title) and not _visible(ai_title) and not _visible(character_title)
        _click(_find(widgets, "KI-Mastering (optional)"))
        assert _visible(ai_title) and _visible(character_title) and not _visible(reference_title)
        assert "KI-Mastering · SonicMaster" in _find_summary(widgets)
        _click(_find(widgets, "DAMP ML / Mastering5"))
        assert "KI-Mastering · DAMP ML / Mastering5" in _find_summary(widgets)
    finally:
        teardown(handle)


def _find_summary(widgets):
    return next(w._text for w in widgets if isinstance(getattr(w, "_text", None), str)
                and w._text.startswith(("Automatisch ·", "Referenz-Mastering ·", "KI-Mastering ·")))


def test_mastering_dialog_reference_way_forces_dsp_and_needs_a_file(tmp_path, monkeypatch):
    reference = tmp_path / "ref.wav"
    reference.write_bytes(b"x")
    app, module, handle = make_app(tmp_path, monkeypatch, mastering_engine="damp_ml")
    try:
        assert app.mastering_engine == "dsp"                  # nicht eingerichtete KI-Engine -> sicherer Standard
        app._open_mastering_settings()
        dialog = app.mastering_dialog
        widgets = list(module.iter_widgets(dialog))
        _click(_find(widgets, "Wie ein Referenzsong"))
        apply_button = _find(widgets, "Übernehmen")
        apply_button.invoke()                                   # ohne Referenzdatei: Warnung, Dialog bleibt offen
        assert handle.dialogs.titles("showwarning")[-1] == "Referenz fehlt"
        assert app.mastering_dialog is dialog and dialog.winfo_exists()
        handle.dialogs.answers["askopenfilename"] = str(reference)
        _find(widgets, "Referenzsong wählen …").invoke()
        assert str(reference.name) in _find_summary(widgets)
        apply_button.invoke()
        assert (app.mastering_mode, app.mastering_engine) == ("reference", "dsp")
        assert app.mastering_reference_path == str(reference)
        saved = json.loads((tmp_path / "appdata" / "MusicRipper" / "settings.json").read_text())
        assert saved["mastering_reference_path"] == str(reference) and saved["mastering_engine"] == "dsp"
        assert saved["mastering_ref_match_loudness"] is True and saved["mastering_ref_match_width"] is True
    finally:
        teardown(handle)


def test_mastering_dialog_auto_and_ai_ways_store_engine_and_character(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        app._open_mastering_settings()
        widgets = list(module.iter_widgets(app.mastering_dialog))
        _click(_find(widgets, "KI-Mastering (optional)"))
        _click(_find(widgets, "DAMP ML / Mastering5"))
        _find(widgets, "Übernehmen").invoke()
        assert (app.mastering_engine, app.mastering_mode) == ("damp_ml", "auto")
        app._open_mastering_settings()
        widgets = list(module.iter_widgets(app.mastering_dialog))
        _click(_find(widgets, "Automatisch (empfohlen)"))
        _find(widgets, "Übernehmen").invoke()
        assert app.mastering_engine == "dsp" and app.mastering_mode == "auto"
    finally:
        teardown(handle)


def test_obsolete_mastering_models_are_offered_for_cleanup_once(tmp_path, monkeypatch):
    leftover = tmp_path / "models" / "Mastering" / "Experimental" / "ITO-Master"
    leftover.mkdir(parents=True)
    (leftover / "w.pt").write_bytes(b"x" * 4096)
    app, module, handle = make_app(tmp_path, monkeypatch)
    try:
        handle.dialogs.answers["askyesno"] = False             # Nutzer lehnt ab
        app._offer_obsolete_model_cleanup()
        assert leftover.exists() and app.obsolete_cleanup_declined is True
        calls = len(handle.dialogs.calls)
        app._offer_obsolete_model_cleanup()                    # wird nicht erneut angeboten
        assert len(handle.dialogs.calls) == calls
        app.obsolete_cleanup_declined = False
        handle.dialogs.answers["askyesno"] = True              # Nutzer stimmt zu
        app._offer_obsolete_model_cleanup()
        assert not leftover.exists()
    finally:
        teardown(handle)


def test_settings_roundtrip_keeps_new_options(tmp_path, monkeypatch):
    app, module, handle = make_app(tmp_path, monkeypatch, stem_export_format="flac", normalize_input=False,
                                   create_song_report=False)
    try:
        assert (app.stem_export_format, app.normalize_input, app.create_song_report) == ("flac", False, False)
        app._show_page("stems")
        app._on_stem_format_change("MP3 · 320 kbit/s (klein, verlustbehaftet)")
        app._show_page("settings")
        app._set_report_option(True)
        saved = json.loads((tmp_path / "appdata" / "MusicRipper" / "settings.json").read_text())
        assert saved["stem_export_format"] == "mp3" and saved["create_song_report"] is True
        assert saved["normalize_input"] is False
    finally:
        teardown(handle)
