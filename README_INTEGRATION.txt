MusicRipper 0.55 – Integrationshinweise

- Qualitätsorientierte Stem-Auswahl: HT-Demucs FT (4 Spuren) oder HT-Demucs 6s (mit Piano/Gitarre).
- Lokale Modellphasen: ein wiederverwendeter Worker pro Modellphase; Modell bleibt über alle Songs derselben Phase geladen.
- Beim Modellwechsel wird der vorherige Worker beendet; der letzte Worker wird nach 10 Minuten Leerlauf entladen.
- Modellgewichte werden unter dem beim ersten Programmstart vom Benutzer ausgewählten Modellordner (später in den Einstellungen änderbar) verwaltet. Fehlende Gewichte werden nur nach ausdrücklicher Zustimmung heruntergeladen.
- Vor großen Modellphasen wird die RAM-Reserve kontrolliert; Standardreserve 6 GB. Die Qualität wird bei knappem RAM nicht automatisch herabgesetzt.
- Stem-Dateien bleiben lokal auf der Festplatte und werden für MIDI/Partitur wiederverwendet.
- DirectML-Speicherfehler werden erkannt; dieselbe Modellstufe wird auf CPU wiederholt.
- UTF-8-Umgebung für Windows-Unterprozesse verhindert typische CP1252/UTF-8-Probleme.
- Partitur-Bereich: MusicXML, ABC-Notation und TXT. MuScriptor wird bei Bedarf aus der GUI installiert; Lizenzfreigabe und Read-Token sind einmalig erforderlich. Basic Pitch benötigt ein separates ONNX-Modell, das nach ausdrücklicher Zustimmung in den gewählten Modellordner heruntergeladen wird.
- Mastering: Der Nutzer wählt zwischen SonicMaster, DAMP ML und DSP. DAMP ML nutzt eine vortrainierte Klangqualitätsbewertung zur Parameteroptimierung (nicht generativ), CPU-intensiv, AGPL-3.0 und wird nur nach Bestätigung separat aus dem offiziellen Windows-Release installiert.
- Mastering-Einstellungen öffnen sich direkt beim Auswählen des Mastering-Schritts. Exporte: WAV, vollständige MP3 (320 kbit/s Standard) und 3-Minuten-Vorschau. Das Original bleibt unverändert.
- SonicMaster verwendet eine separate Python-3.13-Umgebung. Die Modellgewichte (SonicMaster, FLAN-T5-Large und Stable-Audio-VAE) benötigen zusammen ungefähr 7,2 GB; empfohlen sind 14 GB freier Festplattenspeicher.
- SonicMaster nutzt auf der Radeon 780M derzeit CPU, da die offizielle Inferenz CUDA oder CPU unterstützt, aber keinen DirectML-Pfad bereitstellt.
- Die einmalige Einrichtung lädt Laufzeit, Bibliotheken, Quellcode und Gewichte. Nach erfolgreicher Installation läuft die Musikverarbeitung lokal/offline. Songs werden nicht hochgeladen.
- Der SonicMaster-End-to-End-Lauf mit vollständigen Modellgewichten und der Windows-GUI-Test muss auf dem Ziel-PC erfolgen; er wurde nicht in dieser Build-Umgebung durchgeführt.

Starten: PowerShell im geklonten/entpackten Repository-Ordner öffnen, dann `uv sync` und `uv run python main.py` ausführen.

- Verarbeitung 0.55: Gesamtfortschritt und aktueller Phasenfortschritt, Songname, Unterstatus, Laufzeit und Ereignisprotokoll sind in einem minimierbaren Fenster sichtbar.
- MuScriptor Small HTTP 401/403: Kein Umgehen der Repository-Freigabe. MusicRipper kann nach Bestätigung mit bereits lokal installiertem Medium weiterarbeiten oder die Partiturphase überspringen.
- Der vollständige End-to-End-Lauf von SonicMaster und DAMP mit echten Modellen muss auf dem Windows-Zielsystem geprüft werden.


MusicRipper 0.55:
- Beim ersten Start Modellablage auswählen; in den Einstellungen jederzeit änderbar.
- Stem-Auswahl vor der Verarbeitung: Instrumental, Vocals, Vocals + Instrumental, alle Stems oder eigene Auswahl.
- Die öffentliche Stem-Auswahl wird von internen MIDI-/Transkriptionsvoraussetzungen getrennt.
- Modellmanager zeigt Karten, lokale Vollständigkeit, Ausführbarkeit und Downloadstatus; gated Modelle werden als Zugriffsbeschränkung angezeigt.
