## 0.55 – Modellverwaltung, Transkription und Stem-Auswahl
- Qwen3-ASR 1.7B is now the recommended/default model; 0.6B remains selectable.
- Added explicit download buttons for both model sizes.
- If Qwen runtime is missing, choosing a model download offers runtime setup and then continues to the model download.
- Model dropdown uses clear accuracy/speed labels.

# MusicRipper 0.55 | Bytebeat Flux

## Version 0.55 – Hinweise für den ersten Start

Beim ersten Programmstart wählt jeder Benutzer seinen eigenen KI-Modellordner. Es gibt keinen fest eingebauten Speicherpfad. Die Auswahl wird in den MusicRipper-Einstellungen gespeichert und kann später geändert werden. Ein Wechsel des Speicherorts verschiebt bestehende Modellgewichte nicht automatisch.

Die Stem-Seite bietet vor dem Auftrag die Schnellauswahl Instrumental, nur Gesang, Gesang plus Instrumental, alle verfügbaren Stems oder eigene Auswahl. Wenn MIDI oder Transkription zusätzliche Quellen benötigt, kann MusicRipper diese intern bereitstellen, ohne ungewählte Stem-Dateien zu exportieren.

Die Modellverwaltung zeigt Modellkarten und unterscheidet heruntergeladene Gewichte von einer tatsächlich geprüften, ausführbaren Engine. Downloads können im gemeinsamen Fortschrittsfenster beobachtet und abgebrochen werden. Ein abgebrochener oder unvollständiger Download wird nicht als bereit markiert.


Windows desktop audio toolkit for local, non-commercial music work (Python 3.12).

## Starten

Im Projektordner:

```cmd
REM PowerShell/CMD im zuvor geöffneten Repository-Ordner ausführen
uv sync
.venv\Scripts\python.exe main.py
```

Für das zusätzliche Mehrinstrumenten-Partiturmodell MuScriptor (optional): Wähle im Partitur-Bereich `MuScriptor Medium` und starte die Partitur-Verarbeitung. Wenn die Komponente oder Modellgewichte fehlen, fragt MusicRipper nach deiner Zustimmung und übernimmt Installation sowie Modelldownload im Hintergrund. Die Lizenzbedingungen müssen einmalig persönlich auf der offiziellen Hugging-Face-Modellseite akzeptiert werden; die Anwendung zeigt die nötigen Schritte und ein geschütztes Token-Feld an. Danach liegen die Gewichte lokal und die Inferenz läuft offline. Der MuScriptor-Medium-Modus läuft in MusicRipper bewusst auf CPU; für AMD Radeon 780M wird kein CUDA vorausgesetzt. Für weniger Rechenbedarf kann MuScriptor Small im Partitur-Bereich gewählt werden. Alternativ ist Basic Pitch ohne MuScriptor-Zusatzinstallation verfügbar; sein ONNX-Modell wird separat in den gewählten Modellordner geladen.

## Qualitätseinstellungen

- `htdemucs_ft` ist die Qualitätsvoreinstellung für die Vier-Spur-Trennung (Vocals, Drums, Bass, Other).
- `htdemucs_6s` ist zusätzlich verfügbar, wenn getrennte Piano- und Gitarrenspuren benötigt werden.
- `htdemucs` ist die leichtere Alternative.
- `Automatisch testen` verwendet einen verfügbaren ONNX-Beschleuniger zuerst; bei DirectML-Speicherfehlern wird dasselbe Modell auf CPU wiederholt. `CPU verwenden` kann fest eingestellt werden.
- Bei DirectML-Speicherfehlern (`8007000E`/DML/OOM) versucht MusicRipper dasselbe Modell erneut auf CPU. Das Modell wird dabei nicht absichtlich auf eine niedrigere Qualitätsstufe umgestellt.
- Windows-Textausgabe wird mit UTF-8-Umgebungsvariablen gestartet; bei einem UTF-8-Fehler wird, soweit möglich, derselbe CPU-Fallback versucht.

Die veröffentlichten Demucs-ONNX-Modellbeschreibungen unterscheiden `htdemucs_ft` als feinabgestimmte Vier-Stem-Ensemble-Variante mit den besten SDR-Werten und `htdemucs_6s` als Sechs-Stem-Variante mit zusätzlichem Piano/Gitarren-Ausgang. Das sind unterschiedliche Ziele, nicht einfach eine lineare Qualitätsrangliste.

## Partitur / Notenschrift

- MuScriptor Medium 0.4.0 (optional): mehrstimmige Erkennung der Instrumente, Ausgabe als MIDI und anschließend MusicXML, ABC-Notation und TXT-Notenliste.
- MuScriptor Small (optional): ressourcenschonendere Variante.
- Basic Pitch: separat heruntergeladenes ONNX-Modell im zentralen Benutzer-Modellordner; nicht im Installer enthalten.
- MusicXML kann in MuseScore und anderen Notensatzprogrammen bearbeitet werden.

Automatische Notentranskription bleibt eine Schätzung: Tonart, Taktgrenzen, Notenlängen und Instrumentenlabels müssen besonders bei dicht gemischter Musik gegebenenfalls korrigiert werden.

## Mastering

Beim Aufruf des Mastering-Bereichs oder beim Aktivieren des Mastering-Schritts öffnet sich sofort das Einstellungsfenster. Es stehen drei Engines zur Wahl: SonicMaster (neuronales Audiomodell), DAMP ML (KI-gestützte, nicht-generative Optimierung von Mastering-Parametern) und transparentes DSP-Mastering. Zusätzliche Engine-Dateien werden erst nach ausdrücklicher Zustimmung geladen. Profile: Auto-Master (transparent & Analyse), Transparent/Referenz bewahren, Mehr Bass, Mehr Klarheit, Glättung, Wärme, Streaming/Lautheit, Stereo-Breite, Stimme nach vorn und Mehr Punch.

Erweiterte Optionen: Profil-Intensität, Ziel-Lautheit (LUFS), True-Peak-Grenze, Dynamik erhalten oder leichte/mittlere Parallel-Kompression, Bass-/Low-Mid-/Präsenz-/Air-EQ, Stereo-Breite, optionaler 24-Hz-Hochpass und MP3-Bitrate. WAV und vollständige MP3 werden exportiert; zusätzlich gibt es eine 3-Minuten-Vorschau. Das Original wird nie überschrieben.

Die Mastering-Analyse verwendet das vollständige Frequenzraster mit Welch-Spektrum. Auto-Master arbeitet standardmäßig ohne zusätzlichen Kompressor und nimmt nur sehr zurückhaltende EQ-Korrekturen vor, wenn die Analyse einen deutlichen Ausreißer erkennt. Die Ziellautheit wird für alle Profile angewendet und in zwei Durchgängen mit Messwerten berechnet. Default: -14 LUFS, -1,5 dBTP, Dynamik erhalten.

SonicMaster ist als optionaler neuronaler Mastering-Worker integriert. Das Modell wird nicht mit dem ZIP ausgeliefert: Beim ersten Mastering fragt MusicRipper nach Zustimmung, prüft den freien Speicher, zeigt Lizenzhinweise und richtet die isolierte Python-3.13-Laufzeit sowie die rund 7,2 GB Modellgewichte im Hintergrund ein. Empfohlen sind mindestens 14 GB freier Festplattenspeicher. Die Audiodateien bleiben lokal; nur Code und Modellgewichte werden einmalig geladen. Nach der Einrichtung erfolgt die KI-Inferenz offline. Auf der Radeon 780M verwendet SonicMaster zunächst CPU, da der offizielle SonicMaster-Pfad CUDA oder CPU unterstützt, nicht DirectML.

20 Inferenzschritte sind die MusicRipper-Qualitätsvoreinstellung. 10 und 15 Schritte sind als schnellere Versuchseinstellungen verfügbar; mehr Schritte benötigen mehr Zeit und garantieren keine Klangverbesserung. SonicMaster-Kandidaten werden vor der finalen Ausgabe zusätzlich auf deutliche Frequenz-, Stereo-, Dynamik- und Dauerabweichungen gegenüber der Quelle geprüft; Kandidaten mit zu großer Abweichung werden verworfen und durch ein transparentes DSP-Finishing aus der Originalquelle ersetzt. Das DSP-Finishing übernimmt ausschließlich deine gewählten manuellen Korrekturen, die Ziellautheit und True-Peak-Kontrolle. Das Ergebnis wird immer als neue WAV, vollständige MP3 und 3-Minuten-Vorschau ausgegeben. Generative KI kann Klangdetails verändern; Original und Ausgangsdatei bleiben erhalten und sollten im Vorher/Nachher-Vergleich geprüft werden. SonicMaster wurde hier noch nicht mit den nicht mitgelieferten Gewichten auf einem Windows-PC ausgeführt.

### DAMP ML-Mastering (zusätzliche Wahlmöglichkeit in 0.55)

DAMP verwendet den Modus `mastering5`: Eine Suche über EQ-, Dynamik- und Limiter-Parameter wird von einem vortrainierten ML-Soundqualitätsmodell bewertet. DAMP generiert keine neue Musik und ersetzt nicht die eigentliche Songaufnahme. Der Modus kann CPU-intensiv sein und muss mit eigenen Referenzsongs verglichen werden; bessere Klangqualität ist nicht garantiert. DAMP wird nur nach ausdrücklicher Zustimmung als separates portables Windows-x64-Paket aus dem offiziellen Release geladen, SHA-256-geprüft und unter `Mastering\DAMP` im vom Benutzer gewählten Modellordner abgelegt. Lizenz: AGPL-3.0. Nach der Einrichtung arbeitet es lokal/offline. Quelle und Lizenz werden im Einstellungsfenster angezeigt.

## Verarbeitung und Fortschritt in 0.55

Beim Start eines Auftrags öffnet sich ein Fortschrittsfenster. Es zeigt den Gesamtfortschritt und separat den Fortschritt der aktuellen Phase, den aktuellen Song, den gerade ausgeführten Unterstatus, die verstrichene Zeit und ein fortlaufendes Ereignisprotokoll. Das Fenster kann minimiert werden. Modell-Ladevorgänge, Wiederverwendung und Entladung werden sichtbar protokolliert.

Bei HTTP 401/403 für MuScriptor Small wird die Hugging-Face-Freigabe nicht umgangen. Wenn MuScriptor Medium bereits lokal installiert ist, bietet MusicRipper an, den Auftrag mit Medium fortzusetzen; alternativ kann die KI-Partitur ausgelassen werden, während andere ausgewählte Schritte weiterlaufen.

## MP4-Import (lokal)

MP4-Dateien können direkt in die Warteschlange gezogen oder ausgewählt werden. MusicRipper extrahiert die erste Audiospur lokal mit FFmpeg als Stereo-MP3 (44,1 kHz, standardmäßig 320 kbit/s) in den Song-Unterordner `Audioquelle`. Diese MP3 wird anschließend als Quelle für Stem-Trennung, MIDI, Analyse, Partitur, Transkription und Mastering verwendet. Die MP4-Datei bleibt unverändert; es erfolgt kein Upload.

## ONNX Runtime / DirectML-Prüfung in 0.4.6

Vor der Stem-Trennung validiert MusicRipper die native ONNX-API (`SessionOptions`, `InferenceSession`) und prüft auf doppelt installierte Runtime-Varianten. Der Windows-Build sammelt die native Extension und DirectML-DLLs verpflichtend. Falls die Runtime fehlerhaft ist, wird die Stem-Trennung vor dem Modellstart mit Modulpfad und Paketdiagnose abgebrochen.

## DirectML-Status und MuScriptor-Zugriff

Vor einer Demucs-DirectML-Session prüft MusicRipper den freien Systemspeicher konservativ. Bei Speicherknappheit oder erkanntem DML-OOM wird dasselbe Modell auf CPU wiederholt. Die Statusanzeige unterscheidet ausdrücklich zwischen Provider-Prüfung und tatsächlich verwendetem Gerät. Für die integrierte Radeon 780M kann ONNX Runtime keinen zuverlässigen separaten freien VRAM-Wert liefern; der gemeinsame Systemspeicher wird deshalb überwacht.

Bei MuScriptor-HTTP-401/403 erklärt MusicRipper die erforderliche Freigabe auf der konkreten Hugging-Face-Modellseite und stoppt automatische Wiederholungsversuche, bis der Nutzer die Freigabe ausdrücklich erneut prüfen lässt.

## Funktionen

- Batch-Warteschlange bis zu 20 Songs, sequenzielle Verarbeitung nach Modellphasen
- Ein wiederverwendeter Worker pro Modellphase; das Modell bleibt über alle Songs dieser Phase geladen
- Worker-Wechsel beendet den vorherigen Prozess, damit RAM und GPU-Ressourcen freigegeben werden
- Stem-Ergebnisse werden lokal auf der Festplatte gespeichert und für MIDI/Partitur wiederverwendet
- Eigener Ergebnisordner je Song, persistentes Job-Protokoll und bereits fertige Ergebnisse bleiben bei Abbruch erhalten
- Pause, Überspringen und Abbrechen; laufende KI-Worker sind separat beendbar
- Modellinventar durchsucht ausschließlich lokale Modellordner; fehlende Gewichte werden nur nach Zustimmung geladen
- RAM-Prüfung vor größeren Modellphasen; bei knapper Reserve wird nachgefragt, statt die Modellqualität herunterzustufen
- Beim ersten Start wählt jeder Benutzer seinen eigenen Modellordner. Der Pfad wird gespeichert und kann später in den Einstellungen geändert werden; es gibt keinen fest eingebauten persönlichen Standardpfad.
- Persistenter Ausgabeordner in `%APPDATA%\MusicRipper\settings.json`
- Nach bestätigtem Modelldownload läuft die Inferenz lokal/offline; es gibt keine Cloud-Verarbeitung
- In Version 0.55 können SonicMaster, DAMP ML und DSP explizit als Mastering-Engine gewählt werden

## Lokale Modellverwaltung und GPU-Hinweis

Beim Programmstart werden keine großen KI-Modelle geladen. Erst nach Funktionsauswahl und expliziter Bestätigung fehlender Modellgewichte wird das benötigte Modell gestartet. Modell-Updates werden offline nicht automatisch geprüft. Unter Windows stellt `onnxruntime-directml` den DirectML-Provider bereit; die tatsächliche Nutzung hängt von Treiber und unterstützten Operatoren ab. Die integrierte Radeon 780M verwendet gemeinsam genutzten RAM. Bei DirectML-Speichermangel nutzt MusicRipper denselben Demucs-Modellnamen erneut auf CPU. CPU-Fallback bedeutet keine absichtliche Herabstufung des Modells.

## Drag & Drop

Optional: `uv add tkinterdnd2`. Mehrfachauswahl und Ordnerimport funktionieren auch ohne Drag & Drop.

## Tests und Build

```cmd
uv run python -m compileall core ui main.py
uv run pytest
build_windows.bat
```

Der Build erzeugt `dist\MusicRipper`. Für eine portable ZIP den gesamten Ordner `dist\MusicRipper` packen.

## Lizenzhinweis zu DAMP ML

DAMP wird als separates externes Programm aus dem offiziellen Release von <https://github.com/bogware/damp> geladen. Lizenz: AGPL-3.0. DAMP wird nicht mit MusicRipper ausgeliefert. MusicRipper prüft den vom GitHub-Release angegebenen SHA-256-Wert vor dem Entpacken. Der Lizenztext und der Quellcode-Link werden im Einrichtungsdialog und in `THIRD_PARTY_NOTICES.md` genannt.

## Lizenzhinweis zu MuScriptor

MuScriptor-Code und Modellgewichte haben unterschiedliche Lizenzbedingungen. Das optionale MuScriptor-Modell ist nicht im MusicRipper-ZIP enthalten. Die Modellgewichte stehen unter CC BY-NC 4.0; die Lizenz muss vor Download und Nutzung auf der Modellseite akzeptiert werden. Bei Weitergabe ist dieser Hinweis beizubehalten. MusicRipper ist für nicht-kommerzielle Nutzung vorgesehen.

## KI-Partitur (optional)
MuScriptor wird beim ersten Bedarf direkt aus MusicRipper heraus eingerichtet. MusicRipper fragt vor Installation und Download, öffnet die offizielle Hugging-Face-Modellseite und zeigt eine geschützte Token-Eingabe, falls noch kein lokaler Zugang besteht. Die Gewichte werden lokal gespeichert; Audio bleibt auf dem PC. Die Gewichte stehen unter CC BY-NC 4.0.


## SonicMaster-Lizenzen und Einrichtung

- SonicMaster-Quellcode und Modell: Apache-2.0.
- FLAN-T5-Large: Apache-2.0.
- Stable-Audio-VAE: Stability AI Community License; die persönlichen Zugangs-/Lizenzbedingungen müssen vor dem Download auf Hugging Face akzeptiert werden. MusicRipper kann diese Zustimmung nicht stellvertretend erteilen.
- MusicRipper fragt vor dem Download, zeigt die benötigten Komponenten und speichert den Hugging-Face-Token nicht in den Anwendungseinstellungen.
- Die SonicMaster-Gewichte und die separate Runtime liegen unterhalb des vom Benutzer bei der Ersteinrichtung gewählten Modellordners. Der gewählte Speicherort ist später in den Einstellungen änderbar; nur Zugangstoken verbleiben in der geschützten privaten App-Datenablage.


## SonicMaster-Downloadprüfung (0.3.8)
Vor dem großen Download prüft MusicRipper den Read-Token mit Hugging Face und testet den gated Zugriff auf `stabilityai/stable-audio-open-1.0` anhand der kleinen Datei `vae/config.json`. Erst danach werden die großen Gewichte geladen. Der Nutzer muss auf der Stability-Modellseite mit demselben Konto die Bedingungen bestätigen. Die SHA-256-Prüfsumme des offiziellen SonicMaster-Checkpoints ist auf den offiziellen Hugging-Face-Dateimetadatenstand korrigiert.

## SonicMaster-Setup 0.4.6
- Token-Eingabefeld mit Zwischenablage-Schaltfläche und Anzeigen/Verbergen.
- Minimierbare Zugang- und Installationsfenster; das Setup läuft im Hintergrund weiter.
- Python-3.13-kompatibles Transformers-/Tokenizers-Paar; Tokenizers wird als vorgefertigtes Wheel installiert, ohne Rust-Quellbuild.


## Version 0.4.1 – Central model folder and responsive navigation

- Select a custom central local model directory in Settings.
- Use **Modelle einlesen** to recursively register already downloaded model assets from nested folders.
- SonicMaster's isolated Python runtime now explicitly imports the MusicRipper `core` package from the project root.
- Model inventory scanning runs off the UI thread.
- Navigation pages are cached after their first build to avoid repeated widget construction and greyed-out UI while switching.
- Demucs, Whisper, MuScriptor and SonicMaster use the configured central model root.


## Version 0.55 – Transkriptionsengine-Auswahl

Whisper/faster-whisper bleibt Standard. Optional steht Qwen3-ASR (0.6B oder 1.7B) zur Auswahl. Die Zusatzpakete sind nicht Teil der Standardinstallation, damit die Installation nicht mehrere Gigabyte zusätzliche Laufzeitpakete voraussetzt. Für Entwickler, die Qwen testen möchten, im Projektordner ausführen: `uv sync --extra qwen-asr`. Die Modellgewichte werden beim ersten freigegebenen Lauf in `Transcription\Qwen3-ASR\huggingface` unter dem zentralen Modellordner gespeichert. Qwen-SRTs enthalten ohne Forced-Aligner derzeit einen Zeitblock für den ganzen Clip.

Stem-Cache-Initialisierung ergänzt nur fehlende Dateien und überschreibt vorhandene Modelldateien nicht. Der Statusdialog ist nicht transient und kann in Windows minimiert werden.


## MusicRipper 0.55 – Runtime-Fallback / Transkription

- Stem-Engine `auto`: ONNX/DirectML zuerst; bei Runtime-/Inference-Fehler Wechsel auf die unabhängige Demucs-PyTorch-CPU-Engine.
- Engine-Auswahl: automatisch, PyTorch CPU, ONNX erzwingen.
- PyTorch-Demucs verwendet offizielle, hash-prefix-geprüfte Checkpoints; Cache liegt zentral unter `Demucs\PyTorch\torch-hub`. Downloads nur nach ausdrücklicher Freigabe.
- CPU-Ausführung begrenzt Threads auf höchstens vier; Modellgewichte werden nicht mit der Projekt-ZIP verteilt.
- Transkription: faster-whisper und optional Qwen3-ASR (0.6B/1.7B), jeweils lokal. Qwen benötigt `uv sync --extra qwen-asr`.
- Die Mastering-Kandidaten SIREN-MASTER und ITO-Master sind in 0.55 als Forschungsstatus dokumentiert, aber noch keine ausführbaren Engines. DAMP ML und SonicMaster sind die integrierten KI-Optionen.

## 0.52 Windows repair test (user feedback)

- New/legacy installations prefer Qwen3-ASR 0.6B for transcription. Whisper remains selectable, but is not the default after a reported `onnxruntime.SessionOptions` failure.
- The transcription page includes an explicit, consent-based `uv sync --extra qwen-asr` setup action. Restart MusicRipper after this optional package installation; Qwen model weights are downloaded separately only when the user approves.
- PyTorch Demucs CPU is the default stem engine and skips the ONNX/DirectML runtime check. Automatic/ONNX remains available as an alternative. CPU threads are limited for a more conservative hardware load.
- The Mastering settings label SIREN-MASTER and ITO-Master as not executable in the current build; they are research candidates, not installed engines. Existing executable options are SonicMaster, DAMP ML (after setup), and DSP.


## Version 0.53

Details siehe `CHANGELOG_0.5.3_DE.md`: Modellverwaltung, explizite Modellstatus-/Downloadpfade, Qwen 1.7B und Whisper-Alternativen, Sprachwahl und optionale Vocal-Stem-Transkription.


## MusicRipper 0.55 – Benutzerdefinierte Modellablage und Stem-Auswahl

- Beim ersten Start muss der Benutzer einen beschreibbaren Ordner für KI-Modelle auswählen. Der Dialog erklärt den Zweck und empfiehlt ein Laufwerk mit ausreichend freiem Speicherplatz. Abbrechen beendet den Start, ohne einen persönlichen Ordner stillschweigend anzulegen.
- Der gewählte Ordner wird in `%APPDATA%\MusicRipper\settings.json` unter `model_folder` gespeichert. Er kann jederzeit in den Einstellungen geändert werden. Ein Wechsel verschiebt vorhandene Dateien nicht automatisch; vorhandene Modelle können danach über „Modelle einlesen“ registriert werden.
- Alle neuen Modelldownloads und die zentralen Modell-Caches verwenden den aktuell ausgewählten Pfad. Hugging-Face-Zugangstoken bleiben separat in der privaten Tokenablage.
- Die Modellverwaltung zeigt Modelle als Karten mit Zweck, lokalem Status, Größe, Speicherort, Lizenz und direkter Aktion. Ein Modell wird nur als für die Verarbeitung auswählbar angezeigt, wenn eine ausführbare Integration existiert.
- Downloadfenster zeigen Fortschritt. Ein laufender Katalogdownload kann abgebrochen werden; ein teilweise geladener Download wird nicht als vollständiges Modell markiert. Fortsetzen hängt von den Metadaten und der Resume-Funktion der Downloadquelle ab.
- Stem-Ausgabe: Instrumental, nur Gesang, Gesang plus Instrumental, alle verfügbaren Stems oder eigene Auswahl. HT-Demucs 6s ist erforderlich für separate Gitarre und Klavier.
- Wenn nur die Gesangsspur für Transkription benötigt wird, kann sie intern erzeugt werden, ohne zusätzliche öffentliche Stem-Dateien zu exportieren. Wenn MIDI gleichzeitig aktiv ist, bekommt die MIDI-Vorbereitung unabhängig von der öffentlichen Stem-Auswahl alle benötigten sechs Quellen.
- Transkription: Qwen3-ASR 1.7B/0.6B oder Whisper Large-v3-Turbo/Large-v3/Medium. Sprache kann Deutsch, Englisch oder automatisch erkannt werden. Die Gesangstrennung ist eine optionale zusätzliche CPU-intensive Phase.
- Mastering-Engines werden einzeln als Karten angezeigt. SonicMaster, DAMP ML und DSP sind die unterstützten integrierten Auswahlmöglichkeiten, abhängig vom lokalen Setup. ITO-Master und SIREN-MASTER bleiben experimentelle Downloadkandidaten, solange ihre vollständige Inferenz-/Masteringkette nicht integriert und validiert ist.
- Kein EXE-Build wird im Entwicklungs-/Testpaket erstellt.
