# MusicRipper 0.3.3 – lokale Modellphasen und Ressourcenverwaltung

## Neue Architektur

- Großen KI-Modellen wird erst nach Funktionsauswahl ein eigener Worker-Prozess zugewiesen.
- Der Worker wird innerhalb einer Modellphase für mehrere Songs wiederverwendet.
- Beim Wechsel auf ein anderes Modell wird der vorherige Worker-Prozess beendet.
- Der letzte Worker bleibt standardmäßig bis zu 10 Minuten im Leerlauf und wird anschließend entladen.
- Prozessstart, Pipe- und Queue-Ressourcen werden beim Startfehler bzw. Entladen bereinigt.

## Lokalität und Modellverwaltung

- Modellinventar prüft ausschließlich lokale Modellordner und Caches, führt dafür nur einen Dateisystemdurchlauf aus und zählt nur echte Modellgewichte – nicht bloße `config.json`-Dateien.
- MuScriptor Small und Medium werden anhand ihrer getrennten lokalen Modellgewichte separat erkannt.
- Fehlende Modellgewichte lösen eine Abfrage aus; ohne Zustimmung werden keine Modell-Downloads freigegeben.
- Der Demucs-Modellcache liegt unter `%LOCALAPPDATA%\MusicRipper\models\demucs`; neue Hugging-Face-Gewichte werden zentral unter `%LOCALAPPDATA%\MusicRipper\models\huggingface` abgelegt. Ältere Benutzer-Caches werden weiterhin erkannt.
- Bereits enthaltene Demucs-Modelle werden beim ersten Einsatz in den benutzerspezifischen Cache kopiert.
- Die RAM-Sicherheitsreserve (Standard 6 GB; auswählbar 4/6/8/10 GB) wird direkt vor größeren Modellphasen erneut geprüft.
- Bei knapper Speicherreserve fragt MusicRipper, statt die Qualitätsstufe zu reduzieren.
- DirectML/CPU-Providerwahl wird innerhalb eines Demucs-Workers wiederverwendet; nach GPU-Speicherfehlern bleibt CPU-Fallback für den Rest der Phase aktiv.

## Batch und Zwischenergebnisse

- Verarbeitung wird nach Modellphasen gruppiert, statt für jeden Song und jeden Schritt einen neuen Prozess zu starten.
- Stem-Dateien werden lokal gespeichert und bei MIDI/Partitur wiederverwendet.
- Job-Fortschritt wird in einem atomaren JSON-Journal unter `%APPDATA%\MusicRipper\jobs` protokolliert.
- Bereits abgeschlossene Song-Ergebnisse werden bei einem Abbruch nicht gelöscht. Beim Überspringen des MIDI-Schritts bleibt der zuvor erzeugte `_source_stems`-Cache erhalten.

## Start und Wartbarkeit

- Große Analyse-, MIDI-, Stem- und Transkriptionsmodule werden nicht mehr beim GUI-Start importiert.
- Legacy-Task-Prozesse entfernt; die Verarbeitung läuft über den zentralen Worker-Manager.
- PyInstaller-Spec um dynamisch verwendete Core-Module ergänzt.
- Version, Build- und Integrationsdokumentation auf 0.3.3 aktualisiert.

## Bewusste Einschränkungen

- SonicMaster ist in 0.3.3 noch nicht integriert. Das Mastering verwendet weiterhin die dokumentierte lokale DSP-Kette.
- MuScriptor bleibt optional und benötigt eine separate Modelllizenzfreigabe sowie lokalen Gewichtedownload.
- Modell-Updates werden nicht automatisch online abgefragt; die Modellbibliothek bleibt beim Öffnen offline.
- GPU-Speicher der Radeon 780M lässt sich über die verwendeten Runtime-Schnittstellen nicht zuverlässig als freie GB-Zahl auslesen.
- Der Job-Journal speichert Fortschritte; eine grafische Funktion zur Wiederaufnahme abgebrochener Jobs ist noch nicht Teil dieser Version.

## Tests

- 21 automatisierte Unit-Tests bestanden.
- Kompilierung/Syntaxprüfung bestanden.
- Separater Mehrprozess-Smoke-Test: Worker über zwei Analysephasen wiederverwendet, gleicher Prozess-PID.
- Separater Abbruch-Smoke-Test: pausierter Worker-Prozess beendet sich nach Abbruch sofort (Testmessung ca. 0,01–0,03 s).
- GUI und Radeon 780M konnten in der Linux-Testumgebung nicht auf einem echten Windows-System getestet werden.
