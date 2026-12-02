"""Ende-zu-Ende: GUI -> Pipeline-Thread -> echter Worker-Prozess -> Ergebnisse (DSP-Mastering, ohne KI-Modelle)."""
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_smoke import make_app, teardown  # noqa: E402

soundfile = pytest.importorskip("soundfile")


def _wait_until_idle(app, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app._drain_events()
        if not app.busy and app.worker_thread is not None and not app.worker_thread.is_alive():
            app._drain_events()
            return True
        time.sleep(0.1)
    return False


def _make_song(path, seconds=6, sr=44100):
    t = np.arange(seconds * sr) / sr
    signal = 0.25 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 1760 * t)
    soundfile.write(path, np.stack([signal, signal * 0.9], axis=1).astype("float32"), sr, subtype="PCM_24")


def test_mastering_only_run_produces_master_report_and_unlocks_the_ui(tmp_path, monkeypatch):
    song = tmp_path / "Testlied.wav"
    _make_song(song)
    app, module, handle = make_app(tmp_path, monkeypatch, mastering_engine="dsp", mastering_mode="auto")
    try:
        app._show_page("dashboard")
        app._add_paths([song])
        app._apply_preset("Nur mastern")
        monkeypatch.setattr(app, "_open_mastering_settings", lambda: None)
        monkeypatch.setattr(app, "_open_in_file_manager", lambda path: True)
        app.start_pipeline()
        assert app.busy is True and app.worker_thread is not None
        assert _wait_until_idle(app), "Pipeline wurde nicht rechtzeitig fertig"

        status_label = app.queue_rows[str(song)][0]
        assert status_label.cget("text") == "Fertig", status_label.cget("text")
        song_dir = Path(app.last_song_dirs[str(song)])
        masters = list(song_dir.rglob("*.wav"))
        assert masters, f"kein Master erzeugt: {[p.name for p in song_dir.rglob('*')]}"
        assert (song_dir / "Songblatt.html").is_file() and (song_dir / "Songblatt.md").is_file()
        assert not (song_dir / "_working").exists()               # temporäre Dateien aufgeräumt
        assert app.start_button.cget("state") == "normal" and app.busy is False
        assert "Ausgabeordner jetzt öffnen?" in str(handle.dialogs.calls[-1][1][1])
        assert app.queue_open_buttons[str(song)].cget("state") == "normal"
    finally:
        app.worker_manager.shutdown(force=True)
        teardown(handle)
