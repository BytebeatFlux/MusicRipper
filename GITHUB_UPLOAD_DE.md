# MusicRipper 0.55 auf GitHub veröffentlichen

Diese Anleitung lädt den Quellcode in ein neues GitHub-Repository hoch. Die Projektmappe selbst enthält absichtlich keine `.git`-Historie und kein fest eingetragenes Remote-Repository.

## 1. Repository auf GitHub anlegen

1. Bei GitHub anmelden und **New repository** wählen.
2. Repository-Name beispielsweise `MusicRipper`.
3. Sichtbarkeit selbst festlegen (Private oder Public).
4. Kein zusätzliches README, keine `.gitignore` und keine Lizenz auf GitHub generieren lassen – diese Projektmappe enthält README und `.gitignore` bereits.
5. Repository erstellen und die angezeigte HTTPS-Remote-Adresse kopieren.

## 2. Projektdateien hochladen

Die ZIP in einen beliebigen Ordner entpacken. PowerShell direkt in diesem entpackten Ordner öffnen und ausführen:

```powershell
git init -b main
git add .
git status --short
git commit -m "Initial project release: MusicRipper 0.55"
git remote add origin https://github.com/<GITHUB-KONTO>/MusicRipper.git
git push -u origin main
```

Ersetze `<GITHUB-KONTO>` durch deinen GitHub-Benutzernamen oder deine Organisation. Falls du einen anderen Repository-Namen gewählt hast, passe die Remote-Adresse an.

## 3. Vor einem öffentlichen Repository prüfen

- `LICENSE_STATUS.md` lesen und die Projektlizenz auswählen.
- Keine privaten Musikdateien, Tokens, lokalen Einstellungen oder Modellgewichte hinzufügen.
- Nach dem Push im Tab **Actions** den Windows-Testworkflow prüfen.
- Erst nach einem echten Windows-Audiotest einen Release-Tag wie `v0.55` veröffentlichen.

## Hinweis zur Lizenz

Die aktuelle Projektmappe enthält absichtlich keine `LICENSE`-Datei, weil die Lizenz des MusicRipper-eigenen Quellcodes noch nicht vom Rechteinhaber ausgewählt wurde. Ohne Lizenz erhalten Besucher nicht automatisch die Erlaubnis, den Code zu verwenden, zu verändern oder weiterzuverbreiten.
