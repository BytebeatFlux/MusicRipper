# MusicRipper 0.4.5 – Änderungen

## Lokaler MP4-Import
- MP4-Dateien können wie normale Audiodateien zur Warteschlange hinzugefügt werden.
- MusicRipper extrahiert die erste vorhandene Audiospur lokal mit FFmpeg als Stereo-MP3 mit 44,1 kHz und standardmäßig 320 kbit/s.
- Die MP3 wird pro Song unter `Audioquelle` gespeichert und anschließend als Audioquelle für Stem-Trennung, MIDI, Analyse, Partitur, Transkription und Mastering verwendet.
- Die originale MP4-Datei wird nicht verändert und nicht hochgeladen. Fehlt eine lesbare Audiospur, wird der Song mit einer verständlichen Meldung übersprungen.

## Demucs / DirectML und Ressourcen
- Vor einer DirectML-Session wird der verfügbare physische RAM konservativ geprüft. Bei zu wenig gemeinsam nutzbarem Systemspeicher wird das ausgewählte Modell auf CPU ausgeführt.
- Bei einem erkannten DirectML-Speicherfehler wird dasselbe Modell erneut auf CPU gestartet. Die Modellqualität wird nicht automatisch reduziert.
- Nach jedem Schritt meldet MusicRipper den tatsächlich verwendeten Provider. Vor einer Entscheidung wird der Status als Prüfung gekennzeichnet; erst nach dem Lauf wird CPU oder DirectML als tatsächlich verwendet angezeigt.
- Die Radeon 780M teilt Systemspeicher mit Windows. ONNX Runtime stellt dafür keinen verlässlichen separaten freien VRAM-Zähler bereit; die Vorprüfung verwendet deshalb eine konservative RAM-Schätzung.

## MuScriptor-Zugriff
- HTTP 401/403 wird als fehlende Kontofreigabe behandelt, nicht als endlos wiederholbarer Downloadfehler.
- MusicRipper erklärt, dass die Freigabe auf der konkreten Hugging-Face-Modellseite mit demselben Konto erfolgen muss, zu dem der Read-Token gehört.
- Nach einer verweigerten Freigabe wird nicht erneut heruntergeladen, bis der Nutzer ausdrücklich eine erneute Prüfung bestätigt.
- Alle anderen Funktionen bleiben unabhängig von MuScriptor nutzbar.

## Mastering – Klangtreue-Schutz
- SonicMaster erhält einen stärker quellentreuen Prompt: Mitten/Präsenz von 1–4 kHz, Gesang, Center-Image, Transienten, Dynamik und Stereo-Korrelation sollen erhalten bleiben; kreative Änderungen sind begrenzt.
- Standard-Intensität ist zurückhaltend (0,30); Standard-Inferenz sind 20 Schritte. Mehr Schritte sind eine langsamere Option und garantieren keine bessere Klangqualität.
- Vor der finalen Ausgabe vergleicht ein Qualitätswächter den KI-Kandidaten mit dem Original: spektrale Bandanteile, Stereo-Korrelation, Crest-Faktor und Dauer.
- Bei deutlicher Abweichung wird der KI-Kandidat nicht als finaler Master ausgegeben. MusicRipper rendert stattdessen eine transparente DSP-Ausgabe aus der unveränderten Quelle. Auf Wunsch kann der abgelehnte KI-Kandidat separat gespeichert werden.
- Dieser technische Vergleich ist eine Schutzprüfung, ersetzt aber keinen Hörvergleich.

## Allgemeine Verifikation
- 68 automatisierte Tests bestanden. Zusätzlich wurde eine reale MP4-Datei lokal extrahiert und das Ergebnis mit FFprobe als MP3, 44,1 kHz, Stereo und 320 kbit/s geprüft.
- Zusätzliche Tests für MP4-Extraktion, Weitergabe der extrahierten MP3 an Worker, DirectML-RAM-Vorprüfung und CPU-Fallback sowie Mastering-Klangtreue-Schutz.
- SonicMaster-Inferenz mit den nicht im ZIP enthaltenen Modellgewichten und die vollständige Windows-GUI wurden in dieser Build-Umgebung nicht real ausgeführt; dafür bleibt ein Test auf dem Ziel-PC erforderlich.
