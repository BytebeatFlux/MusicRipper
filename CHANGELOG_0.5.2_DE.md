# MusicRipper 0.52 – Reparaturstand

- Stem-Trennung: Auto-Modus probiert Demucs-ONNX und wechselt bei defekter ONNX-Runtime auf unabhängige Demucs-PyTorch-CPU-Engine.
- Neue Stem-Engine-Auswahl: automatisch, PyTorch-CPU oder ONNX erzwingen.
- CPU-Fallback begrenzt PyTorch-Threads auf maximal vier; Modell-Downloads erfolgen nur nach Zustimmung und aus der offiziellen Demucs-Modellquelle.
- Transkription: Whisper/faster-whisper bleibt unabhängig von ONNX; Qwen3-ASR 0.6B und 1.7B bleiben optional auswählbar.
- Statusfenster: kein Topmost-Zwang mehr, normales Windows-Fenster mit Minimieren.
- Mastering-Modellkandidaten werden im UI transparent angezeigt. SIREN-MASTER und ITO-Master sind in diesem Stand noch nicht ausführbare Engines; DAMP ML bleibt die verfügbare zusätzliche KI-Mastering-Engine.
- Tests: Stem-Engine-Fallback, explizites ONNX-Verhalten und Download-Zustimmung ergänzt.


### 0.52 Testkorrektur nach Windows-Rückmeldung
- Stem-Trennung: PyTorch-Demucs-CPU als Standard, ONNX/DirectML optional; eindeutige Geräte-/Fallback-Statusmeldungen.
- Transkription: Qwen3-ASR als Standard-Auswahl für neue Installationen, um den im Nutzer-Test fehlerhaften Whisper-/ONNX-Pfad nicht standardmäßig zu starten. Whisper bleibt optional auswählbar.
- Mastering-Kandidaten im UI klar als nicht ausführbar markiert; keine falsche Behauptung, SIREN/ITO seien bereits Engines.

### Windows-Testkorrektur
- Neue Einstellungen bevorzugen Qwen3-ASR 0.6B statt des auf dem Test-PC fehlgeschlagenen Whisper/ONNX-Pfads.
- Qwen-Setup ist über die Transkriptionsseite und nur mit expliziter Zustimmung ausführbar (`uv sync --extra qwen-asr`); danach Neustart erforderlich.
- PyTorch-Demucs-CPU ist die Standard-Stem-Engine; ONNX/DirectML wird bei dieser Auswahl nicht mehr initialisiert.
- PyTorch-CPU-Geräteanzeige korrigiert; ONNX-Fallback wird korrekt bezeichnet.
- Qwen-Modell-ID-Mapping für 0.6B und 1.7B korrigiert.
- SIREN-MASTER/ITO-Master werden in der Mastering-Oberfläche nicht als ausführbare Engines dargestellt. Eine echte Integration ist noch ausstehend.

### 0.52 – Download-Auswahl und Qwen-Einrichtung nach Nutzer-Test
- Qwen3-ASR: getrennte Schaltflächen für CPU-Engine-Installation und Modellgewichts-Download; ausgewähltes 0.6B/1.7B-Modell lädt in den zentralen Ordner.
- Qwen-Engine-Einrichtung installiert CPU-only PyTorch und qwen-asr/Transformers/Accelerate nach ausdrücklicher Zustimmung.
- Qwen-Modelldownloads werden unter `Transcription/Qwen3-ASR/qwen3-asr-0.6b` bzw. `qwen3-asr-1.7b` gespeichert und direkt aus diesem Ordner geladen.
- SIREN-MASTER und ITO-Master sind in der Modellbibliothek sowie direkt in Mastering-Einstellungen als experimentelle Downloads auswählbar. SIREN erfordert HF-Freigabe/Read-Token; ITO-Master ist CC BY-NC 4.0.
- Modelldownload-Modul ergänzt; Downloads prüfen, ob Gewichtedateien vorhanden sind, und vorhandene Modelle werden nicht überschrieben. Kandidaten sind weiterhin keine ausführbaren Mastering-Engines.
- Download-Fehler bei fehlendem Downloader-Modul behoben.
