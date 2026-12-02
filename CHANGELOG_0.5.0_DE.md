# MusicRipper 0.50 – verständlichere Einrichtung, Mastering-Auswahl und Live-Fortschritt

## Bedienung für Einsteiger
- Download- und Einrichtungsfenster erklären die einzelnen Arbeitsschritte, Speicherorte und den Offline-Betrieb direkt im Fenster.
- Geschützte MuScriptor-Repositories werden größenabhängig (Small/Medium/Large) erklärt und geöffnet.
- Bei HTTP 401/403 für MuScriptor Small kann MusicRipper – nur nach Zustimmung – auf ein bereits installiertes MuScriptor Medium umschalten. Die Hugging-Face-Freigabe wird nicht umgangen.

## Mastering-Auswahl
- Drei unabhängig wählbare Engines: SonicMaster (neuronales/generatives Audiomodell), DAMP ML (ML-bewertete Parameteroptimierung, nicht generativ) und transparentes DSP-Mastering.
- DAMP wird ausschließlich nach ausdrücklicher Zustimmung vom offiziellen Windows-x64-Release geladen, SHA-256-geprüft und unter `KI Modelle\Musik\Mastering\DAMP` installiert. Lizenzhinweis AGPL-3.0. Die PyInstaller-Konfiguration enthält die dynamisch geladenen DAMP-Module.
- DAMP verwendet einen vortrainierten Sound-Quality-Scorer, um EQ-/Dynamik-/Limiter-Parameter zu bewerten. Dies ist keine Garantie für bessere Klangqualität; CPU-intensiv und vor Freigabe mit den eigenen Referenzsongs vergleichen.

## Verarbeitungstransparenz
- Neues Verarbeitungsfenster mit Phasenübersicht, aktuellem Song, Unterstatus, Prozentfortschritt, verstrichener Zeit und Ereignisprotokoll.
- Fortschritt wird nach jedem Song-/Phasenschritt aktualisiert; Unterstatus aus den Workern wird live angezeigt.

## Lokale Daten / Sicherheit
- Die vorhandenen SonicMaster-, Demucs-, Whisper-, MuScriptor- und Basic-Pitch-Dateien werden nicht automatisch kopiert, gelöscht oder erneut heruntergeladen.
- DAMP-Status erkennt leere Modellcache-Ordner nicht mehr als vollständige Installation.
- Modellpfad und `model_locations.json` bleiben unverändert.
