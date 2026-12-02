# Modellgewichte: Trennung von Quellcode, Build und Installer

## Verbindliche Regel

MusicRipper liefert keine KI-Modellgewichte im Git-Repository, PyInstaller-Build, portablen ZIP-Paket oder Windows-Installer aus. Modellgewichte werden nur nach Auswahl und ausdrücklicher Zustimmung des Benutzers separat bezogen und im vom Benutzer festgelegten Modellordner gespeichert.

Die Apache-2.0-Lizenz des MusicRipper-Projekts erstreckt sich nicht auf heruntergeladene Modelle, externe Pakete oder sonstige Drittanbieter-Komponenten. Für diese gelten die jeweiligen Originalbedingungen. Der Benutzer muss die Bedingungen des ausgewählten Modells vor dessen Download selbst prüfen und akzeptieren.

## Technische Sperren

1. `.gitignore` schließt die lokalen Modellverzeichnisse und bekannte Gewichtsformate aus.
2. `tools/model_asset_guard.py` prüft den Quellbaum und beendet den Check mit Fehler, wenn Modellgewichte gefunden werden.
3. `MusicRipper.spec` prüft die tatsächlichen PyInstaller-`datas`- und `binaries`-TOCs, bevor EXE und COLLECT-Verzeichnis erzeugt werden.
4. `build_windows.bat` prüft den Quellbaum vor dem Build und das fertige `dist/MusicRipper`-Verzeichnis nach PyInstaller erneut.
5. Der Windows-Testworkflow prüft bereits den ausgecheckten Quellcode auf versehentlich enthaltene Modellgewichte.

Der Guard erkennt unter anderem ONNX, SafeTensors, PyTorch-Checkpoints, GGUF, TFLite, HDF5 und TensorRT-Modellformate. Er erkennt außerdem typische Hugging-Face-Cache-Dateien wie `model.bin` in `models--...`-Verzeichnissen sowie erkannte Modell-Dateien in ZIP-/Wheel- und TAR-Archiven.

## Basic Pitch

Das Upstream-Paket `basic-pitch` enthält eigene Modell-Dateien. MusicRipper verwendet diese Paketkopie nicht mehr als Fallback. Das Spotify-Basic-Pitch-ONNX-Modell wird stattdessen separat nach Benutzerzustimmung in `BasicPitch/ONNX/nmp.onnx` gespeichert und vor Verwendung anhand der festgelegten SHA-256-Prüfsumme validiert.

## Whisper / Silero VAD

Das faster-whisper-Paket bringt `silero_vad_v6.onnx` upstream im eigenen Wheel mit. Diese Datei ist ein echtes Silero-VAD-Modell und wird deshalb explizit aus den PyInstaller-Daten entfernt. MusicRipper lädt stattdessen Silero VAD v6.2.3 aus einer festgelegten offiziellen Silero-Revision nach ausdrücklicher Zustimmung in den Benutzer-Modellordner und prüft vor der Verwendung den fest hinterlegten SHA-256-Wert. Der Whisper-VAD-Loader wird zur Laufzeit auf diesen externen Pfad umgeleitet. Die Lizenz (MIT) und die festgelegte Modellrevision stehen in `THIRD_PARTY_NOTICES.md`.

Die drei ONNX-Dateien unter `onnxruntime/datasets/` sind kleine Testgraphen des ONNX-Runtime-Pakets und werden nicht für die Anwendung benötigt; sie werden ebenfalls nicht in die PyInstaller-Ausgabe übernommen. Die strikte Modellgewichtsprüfung bleibt unverändert: jedes weiterhin in den PyInstaller-TOCs gefundene ONNX-Modell führt zum Build-Abbruch.

## Lokale Prüfung

```powershell
uv run --no-sync python tools/model_asset_guard.py . --source
uv run python -m PyInstaller --noconfirm --clean MusicRipper.spec
uv run python tools/model_asset_guard.py dist/MusicRipper
```

Wenn eine Prüfung fehlschlägt, darf die Ausgabe nicht als Installer oder Release veröffentlicht werden.

## Geltungsbereich und aktuelle Grenze

Diese Sperren verhindern das Einpacken der erkannten Modellgewicht-Dateien in den geprüften Quellbaum und in die von PyInstaller ausgewiesenen Dateien bzw. die fertige `dist`-Ausgabe. Ein nativer Windows-Build und ein tatsächlicher Inno-Setup-Installer müssen zusätzlich in GitHub Actions erfolgreich gebaut und anhand des fertigen Release-Archivs geprüft werden. Der hier dokumentierte Code-Check ersetzt diesen Windows-Integrationstest nicht.
