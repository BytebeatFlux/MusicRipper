# MusicRipper 0.3.5 – Neuronales KI-Mastering

## Neu
- SonicMaster ist als separate, lokale neuronale Mastering-Engine integriert und im Mastering-Dialog standardmäßig ausgewählt.
- Beim ersten Einsatz fragt MusicRipper nach Zustimmung, prüft den verfügbaren Festplattenspeicher, zeigt Lizenzbedingungen und richtet die Runtime/Modelldateien im Hintergrund ein.
- SonicMaster, FLAN-T5-Large und Stable-Audio-VAE werden nicht in die Projekt-ZIP gepackt; zusammen rund 7,2 GB Modellgewichte. Empfehlung: mindestens 14 GB freier Festplattenspeicher.
- Isolierte Python-3.13-Laufzeit für SonicMaster; die MusicRipper-Hauptumgebung bleibt Python 3.12. Für Python 3.13 werden zusammenpassende CPU-Pakete PyTorch 2.6.0/TorchAudio 2.6.0/TorchVision 0.21.0 verwendet.
- Der SonicMaster-Worker wird pro Mastering-Phase gestartet und über alle Songs der Warteschlange wiederverwendet. Nach der Leerlaufzeit wird der Worker-Prozess beendet und Speicher freigegeben.
- SonicMaster arbeitet nach dem Download offline; Songs verlassen den PC nicht.
- Die Ausgabe enthält WAV, vollständige MP3 in der ausgewählten Bitrate und 3-Minuten-MP3-Vorschau. Das Original bleibt unverändert.
- Mastering-Einstellungsfenster öffnet sich unmittelbar beim Aufruf/Aktivieren der Mastering-Funktion. Profile, KI-Schritte, Zusatzanweisung, LUFS, True Peak, Dynamik, vier EQ-Bänder, Stereo, optionaler Hochpass und MP3-Bitrate sind verfügbar.
- Explizite DSP-Alternative bleibt vorhanden; DSP-Auto-EQ ist als nur dort wirksame Option beschriftet.
- SonicMaster-Gewichte werden nach Download gegen die offizielle SHA-256-Prüfsumme geprüft.
- Lokaler Hugging-Face-Token wird beim Einrichtungsstart aus dem vorhandenen Benutzer-Credential-Cache gelesen oder über das geschützte Dialogfeld übergeben; er wird nicht in MusicRipper-Einstellungen gespeichert und nur dem Modelldownloadprozess zugänglich gemacht.
- PyInstaller-Setup-Aufruf und externer Worker-Skriptpfad sind für den späteren Onedir-Build vorbereitet.

## Beibehalten aus 0.3.4
- Korrigierte Mastering-Frequenzanalyse.
- Keine automatische Kompression im neutralen Standardprofil.
- Zwei-Pass-LUFS-/True-Peak-Kontrolle.
- WAV plus vollständige MP3 plus 3-Minuten-Vorschau.
- Batch-Modellphasen, lokale Zwischenergebnisse, Abbruch und Speicherfreigabe.

## Hinweise / Grenzen
- SonicMaster upstream dokumentiert Python 3.13; seine veröffentlichte Requirements-Datei pinnt PyTorch/TorchAudio 2.4.0. Diese Versionen werden in MusicRipper nicht für Python 3.13 verwendet, weil die offizielle Kompatibilitätsmatrix diese Kombination nicht aufführt. MusicRipper verwendet dafür die zueinander passenden 2.6.0-Familienpakete. Die angepasste Inferenzkombination ist noch nicht auf einem Windows-PC mit den vollständigen Gewichten getestet.
- Die offizielle SonicMaster-Inferenz unterstützt CUDA oder CPU, nicht DirectML. Auf AMD Radeon 780M wird zunächst CPU verwendet.
- 10 Inferenzschritte entsprechen dem offiziellen Standard. 15/20 sind experimentell; mehr Schritte garantieren keine bessere Klangqualität.
- SonicMaster ist generativ und kann Klangdetails verändern. Vorher/Nachher-Prüfung ist notwendig. Bei Modellfehlern wird nicht still auf DSP umgeschaltet; der Nutzer kann DSP ausdrücklich auswählen.
- Die SonicMaster-/FLAN-T5-Gewichte stehen unter Apache 2.0; der Stable-Audio-VAE unterliegt der Stability AI Community License. Die Nutzerin/der Nutzer muss die gated Lizenz selbst akzeptieren.

## Prüfung
- Python-Syntaxprüfung: bestanden.
- Automatisierte Tests: 31 bestanden.
- ZIP-Build beinhaltet keinen 7,2-GB-Modellcache.
- Echte SonicMaster-Inferenz, Windows-GUI und Radeon-PC-Laufzeittest bleiben auf dem Zielrechner zu prüfen.
