# MusicRipper 0.61

**Ein lokales Windows-Audio-Toolkit von Bytebeat Flux** für Stem-Trennung, Transkription, MIDI-/Partitur-Erstellung und Mastering.

[English overview](README_EN.md) · [Änderungsprotokoll](CHANGELOG.md) · [Build-Anleitung](README_BUILD_DE.md) · [Hinweise zu Drittanbieter-Komponenten](THIRD_PARTY_NOTICES.md) · [Validierungsbericht](docs/REPOSITORY_VALIDATION.md) · [Auf GitHub hochladen](GITHUB_UPLOAD_DE.md)

> **Projektstatus:** Version 0.61 ist derzeit als Quellprojekt vorhanden. Ein fertiger Windows-Installer ist noch nicht veröffentlicht. Der Installer soll Python und die erforderlichen Programmbibliotheken selbst mitbringen; KI-Modellgewichte bleiben ausdrücklich außen vor und werden später nur nach Auswahl und Zustimmung separat heruntergeladen. Die automatisierten Tests ersetzen keinen vollständigen Audio- und Windows-Installationstest.

> **Windows-Download:** Der direkte Installer- und Portable-Download wird hier nach dem ersten erfolgreich getesteten GitHub Release ergänzt. Bis dahin gibt es noch keinen veröffentlichten Installer-Link.

## Screenshots

Die folgenden Originalaufnahmen zeigen die Oberfläche von MusicRipper 0.61.

<p align="center">
  <a href="docs/screenshots/SC1.png"><img src="docs/screenshots/SC1.png" alt="MusicRipper 0.61 – Audio-Workflow-Dashboard" width="49%" /></a>
  <a href="docs/screenshots/SC2.png"><img src="docs/screenshots/SC2.png" alt="MusicRipper 0.61 – Einstellungen zur Stem-Trennung" width="49%" /></a>
</p>
<p align="center">
  <a href="docs/screenshots/SC3.png"><img src="docs/screenshots/SC3.png" alt="MusicRipper 0.61 – Partitur und Notenschrift" width="49%" /></a>
  <a href="docs/screenshots/SC4.png"><img src="docs/screenshots/SC4.png" alt="MusicRipper 0.61 – Mastering-Einstellungen" width="49%" /></a>
</p>

## Neu in 0.61

Mastering komplett neu gestaltet: drei klare Wege statt Engine-Liste, Referenz-Mastering übernimmt Klang, Lautheit und Stereobreite, nicht unterstützte Modelle (ITO-Master/SIREN) werden entfernt und können samt Festplattenspeicher aufgeräumt werden; Standard ist das sofort einsatzbereite DSP-Mastering.

## Neu in 0.60

Fehlerbehebungen aus einer vollständigen Code-Prüfung (siehe `docs/PRUEFBERICHT_0.60_DE.md`) und neue Funktionen: Referenz-Mastering,
Songblatt (HTML/Markdown), beat-genaue Akkorde, verbesserte Partitur (Stimmen, Haltebögen, korrekte Tonarten), DAW-taugliche MIDI-Dateien,
LRC-Export, Stem-Ausgabeformat (WAV/FLAC/MP3), Ordnerimport und Sortierung der Warteschlange, Schnellauswahl, Wiederaufnahme nach Absturz,
Diagnosepaket. Details: `CHANGELOG_0.6.0_DE.md`.

## Funktionen

- **Stem-Trennung:** Schnellauswahl für Instrumental, Gesang, Gesang plus Instrumental, alle verfügbaren Stems oder eine eigene Auswahl. HT-Demucs 6s wird für getrennte Gitarren- und Klavierspuren benötigt.
- **Transkription:** faster-whisper sowie optional Qwen3-ASR 0.6B oder 1.7B. Whisper verwendet Silero VAD als separates, SHA-256-geprüftes Modell, das erst nach ausdrücklicher Zustimmung in den persönlichen Modellordner geladen wird; Qwen3-ASR benötigt dieses VAD-Modell nicht. Die Sprachwahl kann auf Deutsch, Englisch oder automatische Erkennung gestellt werden.
- **MIDI und Partitur:** Basic Pitch mit separat heruntergeladenem ONNX-Modell; MuScriptor als optionale, separat einzurichtende Komponente.
- **Mastering:** SonicMaster, DAMP ML und klassisches DSP-Mastering, sofern die jeweilige Engine eingerichtet ist.
- **Modellverwaltung:** Der Benutzer wählt beim ersten Start seinen Modellordner selbst. Der Pfad kann später geändert werden. Downloadstatus und Engine-Verfügbarkeit werden getrennt angezeigt.
- **Lokale Verarbeitung:** Nach dem Download der benötigten Modelle erfolgt die Audioverarbeitung lokal. Die Modelle werden nicht im Git-Repository mitgeliefert.
- **Batch-Verarbeitung:** Mehrere Songs können nacheinander verarbeitet und die Fortschritte im minimierbaren Statusfenster beobachtet werden.

Mastering bietet drei Wege: **Automatisch** (DSP, sofort bereit), **Wie ein Referenzsong** (eingebaut, ohne Download: Klang, Lautheit und Stereobreite) und **KI-Mastering** (optional: SonicMaster, DAMP). ITO-Master und SIREN-MASTER wurden in 0.61 entfernt, weil sie nie ausführbar integriert waren.

## Systemvoraussetzungen

- Windows 10/11, 64-Bit
- Python **3.12**
- [uv](https://docs.astral.sh/uv/) als Paket- und Projektmanager
- Für größere Modelle ausreichend freier RAM und Speicherplatz; 32 GB RAM sind für umfangreiche lokale KI-Workflows hilfreich
- Internetverbindung für die erste Einrichtung und Modelldownloads

Die erforderliche Modellablage wird beim ersten Programmstart in der Anwendung ausgewählt. **Es gibt keinen für alle Benutzer fest vorgegebenen Modellpfad.** Der gewählte Ordner kann später in den Einstellungen geändert werden. Ein Wechsel verschiebt vorhandene Modellgewichte nicht automatisch.

## Installation und Start aus dem Quellcode

Repository klonen oder als ZIP herunterladen. Im entpackten Projektordner PowerShell öffnen:

```powershell
uv sync --group dev
uv run python main.py
```

Für optionale Zusatzkomponenten:

```powershell
# Qwen3-ASR (PyTorch/Transformers zusätzlich installieren)
uv sync --extra qwen-asr

# MuScriptor-Partiturkomponente
uv sync --extra partitur-ai
```

Die Zusatzpakete sind optional, weil sie weitere Laufzeit- und Modellabhängigkeiten mitbringen. Nach dem Einrichten kann der jeweilige Modell-Download aus der Programmoberfläche gestartet werden. Gated-Modelle verlangen gegebenenfalls, dass der Benutzer ihre Bedingungen auf der offiziellen Modellseite persönlich akzeptiert.

## Tests

```powershell
uv run python -m compileall -q core ui main.py tests
uv run python -m pytest -q -p no:cacheprovider
```

Die Tests verwenden überwiegend Mock-Daten und ersetzen keinen vollständigen Test mit realen KI-Gewichten. Auf Windows sollten insbesondere Stem-Trennung, Qwen-/Whisper-Transkription, Modell-Downloads und Mastering zusätzlich mit eigenen Audiodateien geprüft werden.

## Windows-Build

Für einen lokalen PyInstaller-Build:

```powershell
.\build_windows.bat
```

Der Build ist ein separater Schritt und wurde mit dieser Quellcode-Repository-Ausgabe nicht als fertige EXE ausgeliefert. Siehe [README_BUILD_DE.md](README_BUILD_DE.md). Veröffentliche einen Build erst, nachdem er auf einem sauberen Windows-System geprüft wurde.

## Repository-Struktur

```text
MusicRipper/
├── .github/              # GitHub Actions und Issue-Vorlagen
├── assets/branding/      # Logo- und Programmsymbole
├── core/                 # Audio-, Modell-, Worker- und Pipeline-Logik
├── docs/                 # technische Historie und Zusatzdokumentation
├── hooks/                # PyInstaller-Hooks
├── tests/                # automatisierte Tests und kleine Test-Fixtures
├── tools/                # Wartungs- und Diagnosewerkzeuge
├── ui/                   # CustomTkinter-Oberfläche
├── main.py               # Programmeinstieg
├── pyproject.toml        # Projekt- und Abhängigkeitsdefinition
└── build_windows.bat     # Windows-Build-Skript
```

## Datenschutz und Modellgewichte

Musikdateien und Verarbeitungsergebnisse gehören nicht in öffentliche Commits. KI-Modellgewichte, Hugging-Face-Tokens, lokale Einstellungen, `.venv`, Logs und Build-Ausgaben werden ebenfalls nicht in dieses Repository aufgenommen. Modelldownloads erfolgen nur nach Auswahl und Zustimmung des Benutzers. Zugangstoken dürfen niemals in Issues, Pull Requests oder Commits veröffentlicht werden.

## Lizenz

Der von Bytebeat Flux selbst entwickelte MusicRipper-Projektcode und die ausdrücklich dazugehörigen eigenen Dateien stehen unter **Apache License 2.0**. Diese Projektlizenz gilt ausdrücklich **nicht** für KI-Modellgewichte, externe Modelle, Python-Pakete, native Bibliotheken oder sonstige Drittanbieter-Ressourcen. Diese behalten ihre eigenen Lizenz- und Zugangsvorgaben. Modellgewichte werden nicht mitgeliefert; Benutzer laden sie bei Bedarf selbst herunter und müssen sich vorher über die jeweils geltenden Bedingungen informieren. Siehe [LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) und [LICENSE_STATUS.md](LICENSE_STATUS.md).

## Mitwirken

Fehlerberichte, Funktionswünsche und Pull Requests sind willkommen. Bitte vor dem Einreichen `CONTRIBUTING.md` und `SECURITY.md` lesen. Niemals private Audiodateien, Zugangstoken oder persönliche Modellordnerpfade in einem Issue hochladen.
