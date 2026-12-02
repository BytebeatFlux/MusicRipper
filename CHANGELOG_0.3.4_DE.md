# MusicRipper 0.3.4 – Partitur-Assistent und Mastering-Export

## Neu
- MuScriptor wird beim ersten Bedarf über einen verständlichen Einrichtungsdialog vorbereitet.
- MusicRipper installiert die optionale Python-Komponente selbstständig im Hintergrund.
- Die offizielle Hugging-Face-Modellseite wird für die einmalige CC BY-NC 4.0-Freigabe geöffnet.
- Ein fehlender Hugging-Face-Read-Token kann im geschützten Dialog eingegeben werden; er wird über die offizielle Hugging-Face-Anmeldung lokal gespeichert und nicht in MusicRipper-Einstellungen geschrieben.
- Modellgewichte werden in `%LOCALAPPDATA%\MusicRipper\models` heruntergeladen und vor der Verarbeitung lokal geprüft.
- Die Partiturverarbeitung verwendet nur lokal vorhandene Gewichte und lädt nicht unbemerkt während der Verarbeitung aus dem Internet nach.
- Wenn die Partitur-Komponente abgelehnt oder nicht eingerichtet wird, bleiben die übrigen Funktionen unabhängig nutzbar.
- Mastering-Einstellungen öffnen sich automatisch beim Aufrufen des Mastering-Bereichs oder beim Aktivieren der Mastering-Auswahl im Dashboard.
- Mastering speichert zusätzlich zur WAV-Datei eine vollständige MP3-Datei. Die MP3-Bitrate ist zwischen 192, 256 und 320 kbit/s auswählbar; 320 kbit/s ist Standard.
- Die bisherige 3-Minuten-MP3-Vorschau und der Textbericht bleiben zusätzlich verfügbar.

## Datenschutz und Offline-Betrieb
- Audiodateien werden für MuScriptor nicht hochgeladen. Nur das Modellpaket und die Modellgewichte werden beim ersten Einrichten aus den jeweiligen offiziellen Quellen geladen.
- Nach erfolgreicher Einrichtung funktioniert die Partitur-Erkennung offline mit der lokalen Gewichtsdatei.
- Das Hugging-Face-Token wird nicht in `settings.json` geschrieben. MusicRipper übergibt es nur an den lokalen Einrichtungsprozess; Hugging Face speichert es im eigenen lokalen Credential-Cache.

## Hinweis
- MuScriptor-Modellgewichte stehen unter CC BY-NC 4.0 (nicht kommerziell). Die Nutzerin/der Nutzer muss die Lizenz- und Zugangsvoraussetzungen selbst auf Hugging Face akzeptieren.
- Auto-Master in dieser Version bleibt die vorhandene lokale DSP-Verarbeitung; ein neuronales SonicMaster-Mastering ist noch nicht integriert.

## Mastering-Überarbeitung anhand eines realen Vorher/Nachher-Vergleichs
- Frequenzanalyse korrigiert: statt fehlerhaftem Sample-Ausdünnen mit unveränderter Sample-Rate wird Welch-PSD mit korrekter Frequenzachse verwendet.
- Auto-Master fügt standardmäßig keine zusätzliche Kompression hinzu und vermeidet unnötige Bass-/Höhenkorrekturen.
- Der eingestellte LUFS-Zielwert wird jetzt auf alle Mastering-Profile angewendet; bisher wurde bei Auto-Master intern fest -16 LUFS verwendet.
- Zwei-Pass-Lautheitsnormalisierung anhand tatsächlicher Messwerte; True-Peak-Ziel ist einstellbar (Standard -1,5 dBTP).
- Mastering-Dialog öffnet sich direkt bei Auswahl der Mastering-Funktion und bietet getrennte Regler für Bass, Low-Mids, Präsenz, Air, Stereo-Breite, Dynamik, Hochpass und True-Peak.
- Profile ergänzt: Referenz bewahren, Stimme nach vorn und Mehr Punch.
- Vollständige MP3-Masterdatei zusätzlich zur WAV; 320 kbit/s als Standard und 3-Minuten-Vorschau separat.
- Mastering-Bericht enthält Eingangs- und Ausgangsmesswerte sowie alle gewählten Einstellungen.
- Die neuronale SonicMaster-Integration ist weiterhin ein eigener nächster Schritt; die DSP-Funktion wird nicht als neuronale KI ausgegeben.

## Messwerte des Referenzbeispiels „Maskenball“
- Referenz-MP3: -12,72 LUFS, +3,47 dBTP, LRA 5,0 LU.
- Bisheriges MusicRipper-Master: -15,09 LUFS, -0,88 dBTP, LRA 3,6 LU.
- Neuer transparenter Test-Render mit -14 LUFS / -1,5 dBTP: gemessen -13,93 LUFS, -1,25 dBTP, LRA 4,4 LU.
- Der Test-Render liegt näher an der Referenzlautheit und erhält mehr Lautheitsdynamik als das bisherige Master. Die sehr hohe True-Peak-Ausgangslage der Referenz bleibt eine technische Einschränkung; ein Master kann Spitzen nicht verlustfrei auf einen sicheren Grenzwert reduzieren.

## Validierung
- `python -m compileall -q core ui main.py`: erfolgreich.
- `python -m pytest -q`: 25 Tests bestanden.
- Realer 3:34-Referenztest mit WAV-, vollständigem MP3-, Vorschau- und Messbericht-Export erfolgreich.
- Der grafische Laufzeittest muss weiterhin auf Windows 11 mit installierten GUI-Abhängigkeiten erfolgen.
