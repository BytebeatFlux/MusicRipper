# GitHub-Veröffentlichungs-Checkliste

Vor dem ersten Push bzw. vor einem öffentlichen Release:

- [ ] `LICENSE_STATUS.md` lesen und die Projektlizenz als Rechteinhaber ausdrücklich auswählen.
- [ ] Falls eine Open-Source-Lizenz gewünscht ist, die passende `LICENSE`-Datei ergänzen.
- [ ] `THIRD_PARTY_NOTICES.md` auf Aktualität prüfen.
- [ ] Sicherstellen, dass keine Modellgewichte, privaten Audiodateien, Tokens oder persönlichen Einstellungen eingecheckt werden.
- [ ] Die Windows-GitHub-Action unter dem Tab **Actions** ausführen lassen und Ergebnis prüfen.
- [ ] Zusätzlich einen realen Test unter Windows mit Stem-Trennung, Transkription und Mastering durchführen.
- [ ] Release-Notizen aus `CHANGELOG_0.5.5_DE.md` erstellen.
- [ ] Erst nach erfolgreichem Windows-Test einen Tag `v0.55` setzen.
- [ ] EXE/portable Build als separates Release-Asset veröffentlichen, nicht in den Source-Ordner mischen.

## Erstes Repository

1. Auf GitHub ein leeres Repository `MusicRipper` anlegen.
2. Nicht zusätzlich ein README, eine LICENSE oder `.gitignore` auf GitHub generieren lassen, weil die Projektmappe diese Dateien selbst verwaltet.
3. Projektdateien aus diesem Ordner committen und pushen.
4. Repositorybeschreibung, Topics und Lizenzstatus ergänzen.
