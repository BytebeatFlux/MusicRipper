# MusicRipper 0.60 – Änderungen gegenüber 0.55

Schwerpunkte: Fehlerbehebungen aus einer vollständigen Code-Prüfung, überarbeitete Oberfläche (CI unverändert) und neue Funktionen.
Der ausführliche Befund steht in `docs/PRUEFBERICHT_0.60_DE.md`.

## Behobene Fehler
- **UI-Ereignisschleife konnte dauerhaft stehen bleiben:** Eine einzige Ausnahme in einem Ereignis-Handler beendete `_drain_events`; Fortschritt, Statusanzeigen und die Freigabe der Buttons blieben danach aus. Jetzt wird jeder Fehler protokolliert, die Schleife läuft weiter und die Oberfläche wird notfalls entsperrt.
- **Wechsel Whisper ↔ Qwen3-ASR warf einen Fehler** (`StringVar.configure`). Das Modell-Dropdown wird jetzt korrekt aktualisiert und die Auswahl gespeichert.
- **Gespeicherte Whisper-Auswahl wurde bei jedem Start auf Qwen zurückgesetzt.** Die Auswahl bleibt erhalten; Standard ist Qwen nur, wenn es installiert ist.
- **PyTorch-Demucs lehnte zwischengespeicherte Modelle beim zweiten Lauf ab:** Die Hash-Prüfung verglich mit der Signatur statt mit dem Hash-Präfix im Dateinamen. Die Prüfung ist korrigiert und wird zwischengespeichert.
- **Dateiformate:** Die Warteschlange nahm `.wma`/`.aiff` an, die später abgelehnt wurden; MOV/MKV/M4V/AVI/WEBM waren trotz Dokumentation nicht auswählbar. Beides läuft jetzt über eine gemeinsame Formatliste (`core/media_types.py`).
- **Qwen3-ASR bekam ISO-Sprachcodes** (`de`) statt Sprachnamen (`German`); mit Rückfall auf automatische Erkennung.
- **MusicXML/ABC:** Tonart A♯/D♯/G♯-Dur wurde als C-Dur exportiert; überlappende Noten verfälschten den Rhythmus; Notenwerte und Taktgrenzen waren fehlerhaft. Neue Notationsschicht (`core/notation.py`).
- **SRT-Nummerierung** hatte Lücken bei leeren Segmenten.
- **Fortschrittsfenster** zeigte bei erneutem Lauf alte Werte und die Uhr stand still.
- **„Überspringen“** wartete bis zum Ende einer u. U. 30-minütigen Berechnung. Jetzt wird sofort abgebrochen und mit dem nächsten Song fortgefahren.
- **Beenden während der Verarbeitung** konnte bis zu 20 s hängen.
- **Download:** Whisper-large-v3(-turbo)-Modelle erhielten `vocabulary.json` nicht.
- **Build:** Die Spec-Datei verwies auf einen nicht vorhandenen Ordner (`assets/models/demucs`) und brach ab; `tkinterdnd2` fehlte in den Abhängigkeiten (Drag & Drop war nie verfügbar); im EXE ohne PyTorch war die Standard-Engine nicht nutzbar (jetzt automatische ONNX-Wahl).
- Kleinere Punkte: Konsolenfenster-Flackern (PowerShell/FFmpeg), atomares Schreiben der Einstellungen, Mastering-Dialog öffnete sich bei jedem Seitenbesuch, Markenschreibweise „Bytebeat Flux“ in der Oberfläche.

## Neue Funktionen
- **Referenz-Mastering:** Klangbalance an einen Referenzsong angleichen (Terz-EQ, linearphasig, ±3 dB, Stärke = Intensität).
- **Songblatt** pro Song (HTML + Markdown): Eckdaten, Akkorde über dem Text (bei SRT-Zeiten), Liedtext, Dateiübersicht.
- **Beat-genaue Akkorderkennung** mit Downbeat-Schätzung; `akkorde.txt` mit Zeitstempeln; Akkordsymbole in MusicXML/ABC.
- **Partitur:** Stimmen, Haltebögen, Notenschlüssel nach Tonlage, Tonart-gerechte Schreibweise.
- **MIDI:** General-MIDI-Instrumente je Stem und zusätzlich `melody_chords_DAW.mid` mit erkanntem Tempo und Taktart.
- **Transkription:** zusätzlich `.lrc` (Karaoke-Zeitstempel), Whisper ohne Wiederholungsschleifen.
- **Stem-Ausgabeformat:** WAV, FLAC oder MP3.
- **Warteschlange:** Ordnerimport (rekursiv), Drag & Drop für Ordner, Sortieren, Entfernen, Größe/Laufzeit, Ergebnisordner pro Song.
- **Schnellauswahl** (Karaoke, Alle Stems, Noten & Akkorde, Liedtext, Nur mastern, Komplettpaket).
- **Wiederaufnahme** unterbrochener Läufe nach Absturz; Restzeit-Schätzung; „Ergebnisordner öffnen“.
- **Diagnose:** Protokolldatei, Diagnosepaket ohne Zugangsdaten, Fehler in Oberflächen-Callbacks werden protokolliert.
- Option: Eingangspegel-Angleichung (−16 LUFS) abschaltbar; DAMP nutzt die gewählte Intensität.

## Oberfläche
Farben, Logo und Namen der Corporate Identity sind unverändert. Neu: gruppierte Navigation mit aktiver Markierung, Dashboard in drei Schritten, Kennzahlen-Kacheln, anklickbare Schrittkarten, einheitliche Buttons, Umbrüche passen sich der Fenstergröße an.

## Tests
Neu: Notation/Export, Akkorde, Referenz-Mastering (mit echtem FFmpeg), Worker-Skip (echte Prozesse), Wiederaufnahme, Formate, Songblatt/Log, GUI-Smoke-Tests mit Tk-Stub (`tests/fake_tk.py`) und ein Ende-zu-Ende-Lauf der Pipeline.
