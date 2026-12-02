# MusicRipper 0.3.2 – Änderungen

## Qualität und GPU
- HT-Demucs FT ist die Voreinstellung für die bestmögliche Vier-Stem-Trennung; HT-Demucs 6s bleibt für separate Piano- und Gitarrenspuren verfügbar.
- DirectML-/GPU-Speicherfehler (einschließlich Windows HRESULT 8007000E) lösen einen CPU-Fallback mit demselben Modellnamen aus.
- Teilweise erzeugte WAV-Dateien aus einem fehlgeschlagenen GPU-Durchlauf werden vor dem CPU-Retry entfernt.
- Python-Unterprozesse erhalten UTF-8-Umgebungsvariablen, um Zeichensatzfehler unter deutschem Windows zu vermindern.

## Partitur
- MusicXML, ABC-Notation und eine TXT-Notenliste mit Tonart, Tempo, Taktart und erkannten Noten.
- Optionaler MuScriptor-Medium-/Small-Adapter für mehrstimmige Instrumententranskription. Das Modell läuft unter Windows auf CPU und wird nicht mit dem Projekt ausgeliefert.
- Basic Pitch bleibt als integrierte Alternative erhalten.

## Mastering
- Einzelne Mastering-Profile: Auto-Analyse, Bass, Klarheit, Glättung, Wärme, Streaming/Lautheit, Stereo-Breite.
- Original bleibt unangetastet.
- Für Mastering wird eine separate WAV ohne Vor-Normalisierung angelegt, damit der ursprüngliche Dynamikumfang analysiert werden kann.
- Auto-Master ist transparente lokale Signalanalyse plus DSP und kein neuronales Modell.

## Validierung
- Python-Syntaxprüfung erfolgreich.
- 9 automatisierte Tests erfolgreich: Partitur-Export, Mastering, Hardware-Provider-Auswahl und DirectML-zu-CPU-Fallback mit unverändertem Modell.
- Zusätzliche Laufzeittests mit echten Songs und ein Windows-11-/Radeon-780M-Test müssen auf dem Zielrechner erfolgen.
