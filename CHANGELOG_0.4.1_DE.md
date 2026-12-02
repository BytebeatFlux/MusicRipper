# MusicRipper 0.4.1

- SonicMaster worker ergänzt den MusicRipper-Projektroot explizit zu `sys.path`; damit funktionieren `core.*`-Imports aus der isolierten Python-3.13-Laufzeit.
- Zentraler KI-Modellordner ist in Einstellungen auswählbar und wird dauerhaft gespeichert.
- Modelle einlesen durchsucht den ausgewählten Ordner rekursiv einschließlich Unterordnern.
- Vorhandene SonicMaster-, FLAN-T5-, Stable-Audio-VAE-, MuScriptor- und faster-whisper-Gewichte können registriert werden, ohne sie zu kopieren.
- Stem-, Whisper-, Partitur- und SonicMaster-Pfade verwenden denselben zentralen Modellordner.
- Seiten werden nach dem ersten Aufbau zwischengespeichert und bei Navigation wiederverwendet.
- Modellinventar und Ressourcenprüfung laufen im Hintergrund, sodass die Oberfläche beim Wechsel nicht blockiert.
