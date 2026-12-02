# Prüfbericht MusicRipper 0.55 → 0.60

## 1. Vorgehen und Grenzen
Geprüft wurden alle Module unter `core/` sowie `ui/app.py` (≈ 4 400 Zeilen), Build-Dateien, Tests und Dokumentation.
Methoden: vollständiges Lesen des Codes, eigener statischer Prüfer (undefinierte Namen, `self`-Zugriffe), Ausführung der
bestehenden Tests (Baseline 136/139 grün in der Prüfumgebung), ein **display-loser Tk-/customtkinter-Stub** für die Oberfläche
und neue Tests – teils mit echtem FFmpeg, echten Worker-Prozessen und einem kompletten Pipeline-Lauf (DSP-Mastering).

**Nicht prüfbar in der Prüfumgebung (bitte auf Windows testen):**
- das tatsächliche Aussehen der Oberfläche (kein Display; Layout wurde strukturell, nicht visuell geprüft),
- alle KI-Modelle (Demucs, Basic Pitch, Whisper, Qwen3-ASR, SonicMaster, DAMP), da weder Modelle noch Netzwerk vorhanden waren,
- `librosa`-gestützte Teile der Analyse (die neue Taktaufteilung ist als reine NumPy-Logik getestet, nicht mit echtem Audio),
- PyInstaller-Build und Installer, Drag & Drop mit echtem `tkinterdnd2`.
Die 3 in der Prüfumgebung roten Altests (`torch` fehlt, `capsys` des Mini-Runners) bestehen in der regulären Entwicklungsumgebung.

## 2. Gefundene Fehler (nach Schwere)
| # | Schwere | Ort | Problem | Status |
|---|---|---|---|---|
| 1 | hoch | `ui/app.py` `_drain_events` | Ausnahme in einem Handler beendete die Ereignisschleife (`after` wurde nie neu geplant) → UI eingefroren, `busy` blieb wahr, Buttons gesperrt | behoben + Test |
| 2 | hoch | `core/stems.py` | Hash-Prüfung der Demucs-Checkpoints verglich mit der *Signatur* statt dem *Hash-Präfix* (`<sig>-<hash>.th`) → jeder gecachte Checkpoint wurde ab dem 2. Lauf abgelehnt | behoben + Test |
| 3 | hoch | `ui/app.py` Engine-Wechsel | `StringVar.configure(values=…)` → `AttributeError`; Wechsel Whisper↔Qwen unmöglich | behoben + Test (am Original reproduziert) |
| 4 | mittel | `ui/app.py` Start | Gespeichertes „Whisper“ wurde bei jedem Start auf Qwen überschrieben | behoben |
| 5 | mittel | Queue/`audio_io` | `.wma`/`.aiff` akzeptiert, aber später abgelehnt; MOV/MKV/M4V/AVI/WEBM nicht auswählbar, obwohl dokumentiert; nur `.mp4` wurde als Video behandelt | behoben + Test |
| 6 | mittel | `core/transcription.py` | Qwen3-ASR erwartet Sprachnamen („German“), bekam „de“ (der alte Test zementierte das) | behoben, Test angepasst |
| 7 | mittel | `core/score_export.py` | A♯/D♯/G♯-Dur → C-Dur im MusicXML; überlappende Noten in einer Stimme; Notenwert/Dauer-Mismatch; ABC ohne Taktstriche bei Überlängen; Basslinien im Violinschlüssel | neu geschrieben (`core/notation.py`) + Tests |
| 8 | mittel | Fortschrittsfenster | Bei erneutem Lauf mit offenem Fenster: alte Prozentwerte, stehende Uhr | behoben + Test |
| 9 | mittel | `worker_manager` | „Überspringen“ wirkte erst nach Ende der laufenden Berechnung (bis 30 min) | harter Abbruch + Test mit echten Prozessen |
| 10 | mittel | Build | `MusicRipper.spec` verwies auf nicht vorhandenen Ordner → Build bricht ab; `tkinterdnd2` fehlte (DnD nie verfügbar); Torch-Standard im EXE nicht vorhanden | behoben |
| 11 | niedrig | `model_downloads` | `vocabulary.json` (large-v3/turbo) wurde nicht geladen | behoben |
| 12 | niedrig | diverse | PowerShell-/FFmpeg-Konsolenfenster, nicht-atomares Schreiben von `settings.json`, Beenden bis 20 s hängend, Mastering-Dialog bei jedem Seitenbesuch, SRT-Lücken, DAMP-Intensität/Worker fest verdrahtet, Markenname „Beat Byte Flux“ statt „Bytebeat Flux“ | behoben |
| 13 | niedrig | Layout | Feste Umbruchbreiten (850–920 px) überschritten die Fensterbreite bei Mindestgröße | responsive Labels |

Hinweis: `ui/app.py` enthält toten Code (`_build_mastering_controls` u. a.), der nicht verwendet wird; er wurde bewusst nicht entfernt.

## 3. Funktionserweiterungen
Siehe `CHANGELOG_0.6.0_DE.md`. Wichtigste: Referenz-Mastering, Songblatt, beat-genaue Akkorde, bessere Partitur, GM-Instrumente/DAW-MIDI,
LRC, Stem-Ausgabeformate, Ordnerimport/Sortierung, Schnellauswahl, Wiederaufnahme, Diagnose, ETA.

## 4. Design
Corporate Identity unverändert (`ui/theme.py` enthält exakt die bisherigen Farbwerte, gleiche Logo-Datei, Markenname).
Neu: Designsystem (`ui/widgets.py`), gruppierte Navigation, Dashboard in drei Schritten, Schrittkarten, einheitliche Buttons.

## 5. Empfohlene Abnahme auf Windows
1. `uv sync --group dev` und `uv run python -m pytest -q` (inkl. `tests/test_ui_smoke.py`, `tests/test_pipeline_e2e.py`).
2. App starten: Fenster auf 1120×780 verkleinern, alle Seiten ansehen (Sidebar-Höhe, Textumbrüche).
3. Drag & Drop (Dateien und Ordner), Engine-Wechsel, Referenz-Mastering, „Überspringen“ während Stem-Trennung.
4. Qwen-Sprachwahl „Deutsch“ mit einem echten Song; Whisper-Large-v3-Turbo-Download (vocabulary.json).
5. `build_windows.bat` – Spec, EXE-Start (ONNX-Auswahl ohne PyTorch), Installer.
