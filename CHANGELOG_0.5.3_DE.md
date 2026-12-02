# MusicRipper 0.53 – Modellverwaltung und Transkription neu aufgebaut

## Transkription
- Qwen3-ASR 1.7B ist der Qualitätsstandard für Musik/Gesang; 0.6B bleibt als kleinere CPU-Option.
- Whisper Large-v3-Turbo, Large-v3 und Medium sind als unabhängige CTranslate2-Alternativen auswählbar.
- Sprache kann Auto/Deutsch/Englisch fest vorgegeben werden.
- Modelle werden vor der Inferenz vollständig geprüft und bei Zustimmung direkt in die zentrale Modellablage geladen.
- Qwen-/Whisper-Modell-Downloads werden einzeln fortgesetzt, vorhandene vollständige Dateien wiederverwendet und Fortschritt gemeldet.
- Optional kann Demucs automatisch vor der Transkription Gesang isolieren; das ist ein zusätzlicher, CPU-intensiver Schritt.
- Wenn im Auftrag bereits Stem-Trennung aktiv ist, nutzt die Transkription die vorhandene Vocal-Spur.

## Modell-Download/Status
- Einheitlicher Download-Katalog mit offiziellen Quellen, Status, Dateigrößen, Downloadfortschritt und Fehlerdiagnose.
- Qwen-, Whisper-, SIREN-, ITO-Space- und ITO-ONNX-Ziele zentral unter dem vom Benutzer gewählten Modellordner.
- Gated-Zugriff wird als HTTP 403/Freigabeproblem ausgewiesen, nicht als allgemeiner Installationsfehler.
- ITO/SIREN-Downloads sind ausdrücklich von einer ausführbaren Engine getrennt. Das Herunterladen allein macht diese Kandidaten nicht nutzbar.
- ITO ONNX-Export mit Predictor-Komponenten ist als zusätzlicher Downloadkandidat aufgeführt, aber noch nicht als vollständige Mastering-Engine.

## Sicherheit/Tests
- Download von ausgewählten Modell-Dateien, nicht kompletten Beispielen oder Executables.
- Modelldatei-Vollständigkeit wird durch Konfiguration, Tokenizer und Gewichte kontrolliert.
- Tests für Download-State, Fortschrittsmeldungen, Pfade, Qwen-Modelle und fehlende Modellgewichte ergänzt.
- Keine EXE-Kompilierung.
