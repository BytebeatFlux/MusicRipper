# MusicRipper 0.3.7 – SonicMaster-Download und Zugriffsprüfung

## Behobene Fehler
- Korrigierte SonicMaster-SHA-256-Prüfsumme: Die bisherige Zeichenfolge war unvollständig und hätte auch einen korrekt heruntergeladenen Checkpoint abgelehnt.
- Token-Authentifizierung und Stable-Audio-VAE-Gated-Zugriff werden vor dem Download des 3,45-GB-SonicMaster-Checkpoints geprüft.
- Bei gültigem Token ohne Stable-Audio-Freigabe zeigt MusicRipper die richtige Modellseite und erklärt, dass der Konto-Zugriff dort persönlich bestätigt werden muss.
- Die Statusmeldung im Einrichtungsfenster unterscheidet jetzt zwischen lokal gefundenem Token und tatsächlich geprüftem Modellzugriff.

## Modellintegrität
Die SHA-256-Prüfsumme des SonicMaster-Checkpoints wurde mit den offiziellen Hugging-Face-Dateimetadaten abgeglichen.

## Hinweis
Der Screenshot mit „lokaler Token erkannt“ beweist nur, dass lokal ein Token gespeichert ist. Er beweist nicht, dass der Token gültig ist oder dass das Konto Zugriff auf das gated Stable-Audio-Repository hat.
