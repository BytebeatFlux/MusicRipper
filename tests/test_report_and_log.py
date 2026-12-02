import json
import zipfile

from core import app_log
from core.report import build_song_report, chords_over_lyrics, parse_srt

SRT = """1
00:00:00,000 --> 00:00:03,000
Erste Zeile

2
00:00:03,500 --> 00:00:06,000
Zweite <Zeile> & mehr
"""


def test_srt_parsing_and_chords_over_lyrics():
    entries = parse_srt(SRT)
    assert [e[2] for e in entries] == ["Erste Zeile", "Zweite <Zeile> & mehr"]
    segments = [{"start_seconds": 0, "end_seconds": 2, "chord": "C"},
                {"start_seconds": 2, "end_seconds": 4, "chord": "G"},
                {"start_seconds": 4, "end_seconds": 6, "chord": "N.C."},
                {"start_seconds": 6, "end_seconds": 8, "chord": "Am"}]
    lead = chords_over_lyrics(entries, segments)
    assert lead[0][0] == "C G" and lead[1][0] == "G"


def test_song_report_contains_analysis_lyrics_files_and_escapes_html(tmp_path):
    song = tmp_path / "Song"
    (song / "Transkription").mkdir(parents=True)
    (song / "Transkription" / "x_transkript.srt").write_text(SRT, encoding="utf-8")
    (song / "Transkription" / "x_transkript.txt").write_text("Erste Zeile\nZweite", encoding="utf-8")
    analysis = {"bpm": 98, "meter": "4/4", "key": "A minor", "duration_seconds": 215.0,
                "chord_progression": ["Am", "F"],
                "chord_segments": [{"start_seconds": 0, "end_seconds": 3, "chord": "Am"},
                                   {"start_seconds": 3, "end_seconds": 6, "chord": "F"}]}
    files = build_song_report(song, title="Mein <Song>", source_path="C:/x/lied.mp3",
                              analysis=analysis, tasks=["Stems"], errors=["Warnung <b>"])
    page = files["html"].read_text(encoding="utf-8")
    assert "98 BPM" in page and "A minor" in page and "Am → F" in page
    assert "Mein &lt;Song&gt;" in page and "Warnung &lt;b&gt;" in page
    assert "Zweite &lt;Zeile&gt; &amp; mehr" in page and "lied.mp3" in page
    assert "x_transkript.srt" in page
    markdown = files["markdown"].read_text(encoding="utf-8")
    assert "## Liedblatt" in markdown and "`Am`" in markdown


def test_logging_writes_file_and_diagnostics_hide_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    logger = app_log.get_logger()
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    app_log.setup_logging()
    try:
        raise ValueError("kaputt")
    except ValueError:
        message = app_log.log_exception("Test")
    assert "kaputt" in message
    for handler in logger.handlers:
        handler.flush()
    assert "ValueError" in (app_log.log_dir() / "musicripper.log").read_text(encoding="utf-8")
    bundle = app_log.export_diagnostics(tmp_path / "d.zip", settings={"hf_token": "geheim", "output_folder": "D:/x"})
    with zipfile.ZipFile(bundle) as archive:
        settings = json.loads(archive.read("einstellungen.json"))
        assert settings["hf_token"] != "geheim" and settings["output_folder"] == "D:/x"
        assert "logs/musicripper.log" in archive.namelist()
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)
