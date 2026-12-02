# Hinweis zum Entwicklungsleitfaden

Diese Datei enthält teilweise historische Hinweise aus früheren MusicRipper-Versionen. Für den aktuellen Funktionsumfang von 0.55 ist `README.md` maßgeblich. Alle Pfade sind Platzhalter: Öffne PowerShell im Ordner, in den du das Repository geklont oder entpackt hast. Der Installations- und Modellpfad wird pro Benutzer in der Anwendung ausgewählt.

---

# MusicRipper 0.55 – Build & Installation (Windows 11)

## ONNX Runtime-Prüfung in 0.4.6

`build_windows.bat` entfernt vor dem Build konkurrierende ONNX-Runtime-Pakete, installiert `onnxruntime-directml==1.24.4` neu und prüft mit `python -m core.onnx_runtime`, ob `SessionOptions` und `InferenceSession` wirklich verfügbar sind. PyInstaller sammelt die Runtime-Submodule verpflichtend und registriert die mitgelieferten DLL-Verzeichnisse. Bei fehlender nativer API wird der Build gestoppt, statt eine fehlerhafte EXE zu erzeugen.

## 1. Voraussetzungen

- Windows 10/11 x64
- Python 3.12
- `uv`
- Empfohlen: 16 GB RAM oder mehr; 32 GB RAM bieten Reserven für längere Musikdateien
- Aktueller AMD- oder NVIDIA-Grafiktreiber für mögliche ONNX-Beschleunigung

## 2. Basisinstallation

```cmd
REM PowerShell/CMD im zuvor geöffneten Repository-Ordner ausführen
uv sync
.venv\Scripts\python.exe main.py
```

## 2a. Hinweis zur Sprachtranskription (faster-whisper)

MusicRipper 0.4.0 begrenzt PyAV automatisch auf Versionen unter 19, weil faster-whisper 1.2.1 den inzwischen entfernten Parameter `metadata_errors` an PyAV übergibt. Wenn eine ältere Installation den Fehler `open() got an unexpected keyword argument 'metadata_errors'` meldet, genügt im Projektordner:

```cmd
REM PowerShell/CMD im zuvor geöffneten Repository-Ordner ausführen
uv sync
```

`uv sync` installiert die kompatible PyAV-Version. Whisper-Modelle, Audio-Dateien und der Modellcache werden dadurch nicht gelöscht.

## 3. Optionales Partitur-KI-Modell (empfohlen für mehrstimmige Transkription)

MuScriptor wird bei Bedarf direkt aus der MusicRipper-Oberfläche eingerichtet. Wähle `MuScriptor Medium` im Partitur-Bereich und starte den Partitur-Schritt. Wenn Paket oder Modellgewichte fehlen, fragt MusicRipper vorab nach Zustimmung. Nach Bestätigung führt die Anwendung die Paketinstallation und den Modelldownload im Hintergrund aus. Auf genau `https://huggingface.co/MuScriptor/muscriptor-medium` muss der Nutzer angemeldet sein und zuerst „Agree to share your Hugging Face information“ bzw. „Agree and access repository“ bestätigen. Der Read-Token muss zu demselben Konto gehören; ein Token allein schaltet den Repository-Zugriff nicht frei. Die CC BY-NC 4.0-Modellbedingungen müssen einmalig akzeptiert werden. Ein persönlicher Read-Token wird lokal über die geschützte Eingabe hinterlegt. Dafür sind keine manuellen CMD-Befehle nötig.

Für geringere CPU-Last steht `MuScriptor Small` bereit. Bereits heruntergeladene Gewichte werden lokal wiederverwendet; die Partitur-Inferenz funktioniert anschließend offline.

Für AMD Radeon 780M ist in dieser Integration explizit CPU eingestellt. Der MuScriptor-Windows-GPU-Pfad setzt CUDA voraus und ist daher für die Radeon nicht vorgesehen. Die Radeon kann weiterhin für Demucs über ONNX Runtime DirectML versucht werden.

Falls MuScriptor noch nicht eingerichtet ist, kannst du `Basic Pitch` verwenden. Das Basic-Pitch-ONNX-Modell wird separat nach deiner Zustimmung heruntergeladen.

## 4. Modellphasen und lokaler Speicher

MusicRipper lädt große Modelle erst nach Funktionsauswahl. Fehlende Modellgewichte werden vor dem Download angezeigt; ohne Zustimmung wird kein Download gestartet. Die Modelle liegen getrennt von der Anwendung unter dem vom Benutzer beim ersten Start ausgewählten Modellordner. Dieser Ordner ist jederzeit in den Einstellungen änderbar. SonicMaster-Dateien werden direkt in Unterordnern dieses Modellverzeichnisses gespeichert; ältere Hugging-Face-Caches werden zusätzlich erkannt und können ohne erneutes Kopieren wiederverwendet werden. Vor jeder größeren Modellphase wird der freie Arbeitsspeicher geprüft. Die RAM-Sicherheitsreserve ist in der Modellverwaltung auf 4, 6, 8 oder 10 GB einstellbar (Standard: 6 GB). Die Qualitätsstufe wird nicht automatisch reduziert.

In einer Batch-Verarbeitung verarbeitet ein Modell alle ausgewählten Songs nacheinander. Die Stem-Ergebnisse werden zwischengespeichert und später von MIDI/Partitur wiederverwendet. Beim Modellwechsel wird der vorherige Worker-Prozess beendet. Der letzte Worker kann 10 Minuten im Leerlauf bleiben und wird danach entladen.

## 5. GPU / DirectML

Im Stem-Bereich kann der Rechenmodus ausgewählt werden:

- `Automatisch testen`: verfügbaren DirectML/CUDA-Provider zuerst testen; bei unterstützten Speicherfehlern wird dasselbe Modell auf CPU wiederholt.
- `CPU verwenden`: immer CPU.

Die Radeon 780M teilt ihren Speicher mit dem Arbeitsspeicher. DirectML kann zwar verfügbar sein, aber bei den großen HT-Demucs-Grafen trotzdem `8007000E` melden. Bei solchen Speicher-/DirectML-Fehlern versucht MusicRipper automatisch dasselbe Modell auf CPU. Die Qualitätseinstellung wird nicht automatisch herabgesetzt. Ein GPU-Treiberupdate kann zusätzlich helfen.

## 6. Abbruchverhalten

Jede Modellphase läuft in einem eigenen, wiederverwendbaren Worker. Alle Songs dieser Phase nutzen denselben Worker. Beim Abbrechen wird der aktive Worker-Prozess beendet; bereits fertiggestellte Ergebnisse bleiben erhalten. Audio-Vorbereitung und einzelne Dateioperationen können noch kurz weiterlaufen.

## 7. Mastering

Beim Aufruf des Mastering-Bereichs bzw. beim Aktivieren des Mastering-Schritts öffnet sich sofort der Einstellungsdialog. Verfügbar sind Auto-Master, Referenz bewahren, Mehr Bass, Mehr Klarheit, Glättung, Wärme, Streaming/Lautheit, Stereo-Breite, Stimme nach vorn und Mehr Punch. Zusätzlich gibt es getrennte Regler für Bass, Low-Mids, Präsenz und Air, eine Dynamikauswahl (Dynamik erhalten / leichte / mittlere Parallel-Kompression), Stereo-Breite, optionalen 24-Hz-Hochpass, True-Peak-Grenze, LUFS-Ziel und MP3-Bitrate.

Die Referenzanalyse vom 22.11.2026 hat einen Fehler in der alten Frequenzmessung aufgedeckt: Das frühere Auto-Profil hat die Audiodaten ausgedünnt, aber die Frequenzachse nicht angepasst. Dadurch wurden Bass und Höhen falsch bewertet. Außerdem wurden automatisch ein Kompressor aktiviert und für Auto-Master intern -16 LUFS verwendet, obwohl die Oberfläche -14 LUFS anzeigte.

Seit 0.3.4 verwendet die Analyse die vollständige Abtastrate mit Welch-Leistungsspektrum. Auto-Master führt standardmäßig keine zusätzliche Kompression aus und verändert den EQ nur bei sehr deutlichen Ausreißern mit kleinen Korrekturen. Der Ziel-LUFS-Wert aus der Oberfläche gilt für alle Profile. Die Lautheitsnormalisierung läuft in zwei Durchgängen mit gemessenen Werten. Der True-Peak-Zielwert ist einstellbar; Standard ist -1,5 dBTP.

Die WAV und die vollständige MP3 werden separat exportiert; zusätzlich bleibt eine auf drei Minuten begrenzte MP3-Vorschau verfügbar. Der MP3-Export läuft mit 320 kbit/s als Standard. Das Original wird nie überschrieben.

In Version 0.52 kann der Nutzer zwischen drei lokalen Mastering-Engines wählen: SonicMaster (neuronales Modell), DAMP ML (nicht-generative, ML-bewertete Parameteroptimierung) und klassisches DSP-Mastering. SonicMaster und DAMP werden nur nach ausdrücklicher Zustimmung eingerichtet. DAMP wird aus dem offiziellen GitHub-Release geholt, SHA-256-geprüft und separat unter dem zentralen Modellordner installiert; Lizenz AGPL-3.0. Der DAMP-Modus ist CPU-intensiv und muss vor einer Qualitätsfreigabe mit echten Referenzsongs auf dem Ziel-PC verglichen werden.

## 8. Neuronales KI-Mastering (SonicMaster)

SonicMaster ist die Standard-Engine im Mastering-Fenster. Bei der ersten Verwendung fragt MusicRipper nach Zustimmung. Die Gewichte werden nicht in der Projekt-ZIP ausgeliefert. Vor dem Download werden Größen und freier Speicher angezeigt. Für die Modellgewichte sind rund 7,2 GB nötig; empfohlen werden 14 GB freier Speicherplatz inklusive Runtime und Abhängigkeiten.

MusicRipper richtet eine separate Python-3.13-Umgebung unter `<gewählter Modellordner>\Mastering\SonicMaster\runtime` ein. Die Hauptanwendung bleibt Python 3.12. SonicMaster dokumentiert Python 3.13; seine veröffentlichte Requirements-Datei pinnt PyTorch 2.4.0, das laut PyTorch-Audio-Kompatibilitätsmatrix nicht für Python 3.13 vorgesehen ist. MusicRipper verwendet deshalb die zueinander passenden CPU-Pakete PyTorch 2.6.0 / TorchAudio 2.6.0 / TorchVision 0.21.0. Diese angepasste Inferenzkombination muss vor der Freigabe auf Windows mit den tatsächlichen Modellgewichten getestet werden.

Für die Radeon 780M wird SonicMaster zunächst auf CPU ausgeführt; sein offizieller Inferenzcode nutzt CUDA oder CPU und nicht DirectML. Der Demucs-Worker kann DirectML separat versuchen. Ein Fehlschlag des KI-Mastering-Modells wird als Fehler angezeigt; die Anwendung wechselt nicht unbemerkt auf ein anderes, schwächeres KI-Modell. DSP-Mastering bleibt als explizit auswählbare Alternative vorhanden.

Das Setup benötigt einen Hugging-Face-Read-Token für die Modellfreigaben. Die Stability-AI-Community-Lizenz muss vom Nutzer persönlich auf der offiziellen Modellseite akzeptiert werden. Der Token wird nur dem einmaligen Downloadprozess übergeben und nicht in `settings.json` gespeichert. Songs werden nie hochgeladen. Nach erfolgreicher Einrichtung wird `HF_HUB_OFFLINE` und `TRANSFORMERS_OFFLINE` für die Inferenz erzwungen.

Die MusicRipper-Voreinstellung für maximale Qualität beträgt 20 Inferenzschritte. 10 und 15 Schritte sind als schnellere Optionen verfügbar; mehr Schritte benötigen mehr Zeit und garantieren nicht automatisch ein besseres Master.

## 9. Build

```cmd
REM PowerShell/CMD im zuvor geöffneten Repository-Ordner ausführen
uv run python -m core.onnx_runtime
uv run pyinstaller MusicRipper.spec
```

Der portable Build liegt in `dist\MusicRipper`. Das optionale MuScriptor-Paket und seine Modellgewichte werden nicht automatisch in den PyInstaller-Build gepackt. Sie müssen in der Zielumgebung separat eingerichtet werden. Der Demucs-Modellcache und weitere Modellgewichte liegen im vom Benutzer gewählten Modellordner und bleiben bei Programmupdates erhalten.

## 10. Tests

```cmd
REM PowerShell/CMD im zuvor geöffneten Repository-Ordner ausführen
uv run python -m compileall core ui main.py
uv run pytest
```

Version 0.52 wurde in dieser Build-Umgebung mit `python -m compileall -q core ui main.py tests` und 92 automatisierten Tests geprüft. Dazu gehören Tests der Modellpfad-Isolierung, des HTTP-403-Fallbacks auf bereits installiertes MuScriptor Medium, des DAMP-Installationsstatus/Archivschutzes und der Mastering-Phasenplanung. Der vollständige End-to-End-Lauf mit den externen SonicMaster-/DAMP-Binärdateien und echter Audioausgabe muss zusätzlich auf Windows 11 durchgeführt werden; diese Build-Umgebung kann die Windows-GUI und die externen Audio-Engines nicht praktisch auf dem Ziel-PC testen.


## SonicMaster-Downloadprüfung in 0.3.8
Die Setup-Routine authentifiziert den HF-Read-Token und prüft den tatsächlichen Zugriff auf `stabilityai/stable-audio-open-1.0` vor dem Download des großen Checkpoints. Bei fehlender Gated-Freigabe zeigt sie die Modellseite und den Kontohinweis an, bevor mehrere GB heruntergeladen werden. Die offizielle SHA-256-Prüfsumme von `model.safetensors` wurde korrigiert.

## Ergänzungen in 0.4.6

- ONNX Runtime wird im separaten Stem-Worker vor Audio-/Numerikbibliotheken initialisiert.
- `SessionOptions`, `InferenceSession` und Provider-API werden geprüft; ein kaputter oder doppelter Runtime-Installationszustand stoppt vor der Modellverarbeitung mit Diagnose.
- Windows-Paketierung nimmt die Runtime-Native-Extension, Untermodule, DirectML-Metadaten und DLL-Suchpfade ausdrücklich auf.
- Der Build bereinigt alte ONNX-Runtime-Varianten, installiert `onnxruntime-directml==1.24.4` frisch und prüft die API vor dem EXE-Build.

## Vorherige Änderungen (0.4.5)

- MP4-Import extrahiert die Tonspur lokal nach `Audioquelle\*_Audio.mp3` (44,1 kHz, 320 kbit/s); alle gewählten Verarbeitungsschritte nutzen anschließend diese Audiospur.
- Demucs-DirectML prüft vor dem Start den verfügbaren gemeinsamen Systemspeicher und meldet nach dem Lauf den tatsächlich verwendeten Provider. Bei OOM wird dasselbe Modell auf CPU wiederholt.
- MuScriptor-HTTP-401/403 stoppt weitere automatische Versuche, bis der Nutzer die Freigabe auf der konkreten Hugging-Face-Modellseite bestätigt und die erneute Prüfung auswählt.
- SonicMaster erhält einen quellentreuen Prompt und einen Qualitätswächter für Spektralbalance, Stereo-Korrelation, Crest-Faktor und Songdauer. Bei deutlicher Abweichung wird der KI-Kandidat verworfen und aus der Originalquelle transparent per DSP gerendert.
- Maximale Qualitätsvoreinstellung: 20 SonicMaster-Schritte; 10/15 sind optionale schnellere Einstellungen, ohne Qualitätsgarantie bei höheren Werten.

## SonicMaster-Setup (Einführung in 0.4.5)

Die separate Python-3.13-Umgebung verwendet jetzt `transformers==4.48.3` und `tokenizers==0.21.1`. Tokenizers wird ausdrücklich nur als fertiges Binary-Wheel installiert (`--only-binary`); dadurch versucht pip auf Windows nicht mehr, Tokenizers aus Rust-Quellcode zu kompilieren.

Im SonicMaster-Zugangsfenster kannst du den Read-Token direkt einfügen. Ein lokaler Token wird maskiert übernommen; „Einfügen“ liest die Zwischenablage und „Anzeigen“ blendet den Token vorübergehend ein. Der Token wird nicht in den MusicRipper-Einstellungen gespeichert.

Das Zugangsfenster sowie das Installations-Fortschrittsfenster sind nicht mehr modal und können über die Windows-Titelleiste oder den Button „Minimieren“ minimiert werden. Die Installation läuft im Hintergrund weiter.


## Lokale Modellgewichte und Windows-Download 0.4.6

Beim ersten Programmstart wählt der Benutzer den Modellordner selbst aus. Dieser Speicherort ist später in den Einstellungen änderbar. Im Fenster **Vorhandene lokale Modelle einbinden** kann MusicRipper bereits heruntergeladene SonicMaster-, FLAN-T5-, Stable-Audio-VAE- oder MuScriptor-Gewichte automatisch suchen oder per Ordner-/Dateiauswahl ohne erneutes Kopieren registrieren.

SonicMaster, FLAN-T5 und Stable-Audio-VAE werden mit direktem HTTP-Streaming in normale lokale Dateien geladen. Dabei wird kein Hugging-Face-Snapshot-Symlink für die großen Gewichtedateien erstellt; das vermeidet den Windows-Fehler `WinError 1314` ohne Administratorrechte oder aktivierten Entwicklermodus. Ein abgebrochener Download bleibt als `.part` erhalten und kann beim nächsten Versuch über HTTP Range fortgesetzt werden. Bereits vollständig geladene, verifizierte Hugging-Face-LFS-Blobs werden – sofern die zugehörige Repository-Metadatei verfügbar ist – als Hardlink wiederverwendet. Das belegt keine zweite Kopie des großen Dateiinhalts.

MuScriptor wird ebenfalls direkt in einen Unterordner des vom Benutzer gewählten Modellordners geladen. Eine HTTP-401/403-Antwort bedeutet weiterhin, dass das Hugging-Face-Konto für genau `MuScriptor/muscriptor-medium` noch nicht freigeschaltet ist; der Token allein kann eine Modellfreigabe nicht ersetzen.

Die SonicMaster- und MuScriptor-Zugangsfenster enthalten eine **Einfügen**-Schaltfläche neben dem Tokenfeld und können minimiert werden. Das SonicMaster-Tokenfeld erscheint nur, wenn der zugriffsbeschränkte VAE noch nicht lokal vorhanden ist.


## MusicRipper 0.4.1 – Änderungen

- In Einstellungen kann jetzt ein zentraler KI-Modellordner ausgewählt werden.
- **Modelle einlesen** durchsucht den gewählten Ordner einschließlich aller Unterordner rekursiv und registriert gefundene lokale Gewichte, ohne sie zu kopieren.
- Der SonicMaster-Worker bindet den MusicRipper-Projektordner explizit in `sys.path` ein; dadurch kann die isolierte Python-3.13-Umgebung `core.*` laden.
- Modellinventar und Ressourcenprüfung laufen im Hintergrund.
- Seiten werden beim ersten Aufruf aufgebaut und bei weiteren Navigationen wiederverwendet.
- Demucs-, Whisper-, MuScriptor- und SonicMaster-Modelle verwenden den zentralen Modellordner.


## 11. Version 0.52 – Bedienung, DAMP ML und Verarbeitungsdetails

- Einrichtungsfenster enthalten eine eingebettete Schritt-für-Schritt-Erklärung: Was wird geprüft, heruntergeladen, verifiziert, wo gespeichert und wie offline verwendet.
- Das Verarbeitungsfenster zeigt einen Gesamtfortschritt und einen getrennten Phasenfortschritt. Im Ereignisprotokoll erscheinen aktuelle Songs, Audio-Vorbereitung, Worker-/Modellstart, wiederverwendete Modelle, Unterstatus aus den Audio-/Mastering-Worker und Modellfreigabe am Ende.
- HTTP 401/403 für MuScriptor Small bleibt eine kontobezogene Sperre und wird nicht umgangen. Wenn Medium bereits lokal bereit ist, kann der Nutzer nach ausdrücklicher Bestätigung auf Medium wechseln oder die Partiturphase auslassen.
- DAMP ML ist als optionale Mastering-Engine auswählbar. Der Modus `mastering5` nutzt ein vortrainiertes ML-Soundqualitätsmodell, um Parameter-Suchläufe zu bewerten. Es ist kein generatives Audio-Modell. Das Ergebnis kann sich je nach Song unterscheiden; Vergleich mit einer Referenz ist erforderlich.
- DAMP wird erst nach Zustimmung installiert. Die Anwendung akzeptiert nur das offizielle Windows-x64-Release mit gültigem SHA-256-Metadatenwert und kontrolliert den Inhalt des Archivs, bevor es unter `Mastering\DAMP` im vom Benutzer gewählten Modellordner gespeichert wird. AGPL-3.0.


## 0.52 – Reparatur der Stem-Runtime

Bei einem fehlerhaften ONNX-Runtime-Import in der Windows-Projektumgebung: PowerShell im Projektordner öffnen und `tools\Repair_Stem_ONNX_Runtime.ps1` ausführen. Das Script führt `uv sync --reinstall-package onnxruntime-directml` aus und prüft danach die ONNX-API. Es greift nicht auf Audio-/Modelldateien zu.

Für Qwen3-ASR-Entwicklertests wird die optionale Abhängigkeit installiert: `uv sync --extra qwen-asr`. Das Extra ist bewusst nicht in der Standardinstallation enthalten, da es PyTorch und Transformers hinzufügt.


## Version 0.55 – Ersteinrichtung und Bedienung

- Der Modellordner wird bei jedem neuen Benutzer beim ersten Start abgefragt und in den Benutzereinstellungen gespeichert. MusicRipper schreibt keine persönlichen Entwicklerpfade in den Programmcode. Der Ordner kann später geändert werden; vorhandene Dateien werden bei einem Wechsel nicht automatisch verschoben.
- Stem-Ausgabe kann vor der Verarbeitung als Instrumental, nur Gesang, Gesang plus Instrumental, alle verfügbaren Stems oder eigene Auswahl festgelegt werden. MIDI-Anforderungen erhalten intern weiterhin alle erforderlichen Quellen.
- Modellverwaltung zeigt Modellkarten mit Status, Download-/Prüfaktion und klarer Trennung von gespeicherten Gewichten und ausführbarer Engine.
- Downloads unterstützen Fortschrittsanzeige und Benutzerabbruch; nach Abbruch wird ein Teil-Download nicht als vollständiges Modell erkannt.
- Diese Build-Anleitung dokumentiert weiterhin einzelne ältere Versionsschritte. Für den aktuellen Funktionsumfang gilt der Abschnitt Version 0.55.
