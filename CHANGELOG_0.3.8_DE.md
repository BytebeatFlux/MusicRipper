# MusicRipper 0.3.8 – Korrektur SonicMaster-Einrichtungsdialog

## Behoben
- Entfernt das nicht unterstützte `wraplength`-Argument vom CustomTkinter-`CTkCheckBox`.
- Lizenztext wird jetzt über ein separates, umbrechbares `CTkLabel` dargestellt.
- Die Checkbox-Beschriftung bleibt kurz und unterstützt weiterhin die erforderliche Lizenzbestätigung.
- Damit wird auch der Folgefehler beim Zerstören eines nur teilweise initialisierten Checkbox-Widgets vermieden.

## Hinweis
Diese Version ändert nicht die Hugging-Face-Freigaben oder Token-Rechte. Sie behebt den Absturz beim Öffnen des SonicMaster-Zugangsdialogs.
