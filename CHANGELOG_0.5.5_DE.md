# MusicRipper 0.55

## Modellablage
- Bei der ersten Ausführung muss jeder Benutzer einen eigenen beschreibbaren Modellordner wählen.
- Der Ordner wird unter `%APPDATA%\MusicRipper\settings.json` gespeichert und kann später in den Einstellungen geändert werden.
- Ein Ordnerwechsel verschiebt keine großen Modellbestände automatisch. Vorhandene Modelle können im neuen Ordner eingelesen werden. Private Zugangstoken bleiben von der Modellbibliothek getrennt.

## Stem-Auswahl
- Schnellauswahl vor der Verarbeitung: Instrumental, nur Gesang, Gesang plus Instrumental, alle verfügbaren Stems oder eigene Auswahl.
- Gitarren-/Klavierspuren sind nur mit HT-Demucs 6s auswählbar.
- Transkription kann bei Bedarf eine interne Gesangsspur verwenden, ohne sie als zusätzliche Datei zu exportieren.
- MIDI erhält intern die benötigten sechs Quellen, unabhängig von der öffentlichen Stem-Auswahl.
- PyTorch CPU ist die empfohlene Stem-Engine; ONNX/DirectML bleibt optional.

## Modellverwaltung und Downloads
- Modellkarten zeigen Status, Zweck, lokale Größe, Lizenz und zugehörige Aktion.
- Downloadfortschritt und Benutzerabbruch werden unterstützt. Abgebrochene/teilweise Downloads gelten nicht als vollständige Modelle.
- Der ausgewählte Modellordner wird für Katalogdownloads und zentrale Caches verwendet.

## Transkription und Mastering
- Qwen3-ASR 1.7B/0.6B und Whisper Large-v3-Turbo/Large-v3/Medium sind auswählbar.
- Die Auswahl von ITO-Master und SIREN-MASTER bleibt deaktiviert, solange keine vollständige, getestete Audio-Inferenzkette verfügbar ist. Download vorhandener Kandidatengewichte bedeutet nicht automatisch, dass eine Engine einsatzbereit ist.
- SonicMaster, DAMP ML und DSP bleiben die aktuell auswählbaren Mastering-Optionen, abhängig vom lokalen Installationsstatus.

## Testumfang
- Python-Syntaxprüfung und automatisierte Regressionstests.
- Keine EXE-Kompilierung. Reale Modellinferenz und Audiowiedergabe sind zusätzlich auf dem jeweiligen Windows-PC zu prüfen.
