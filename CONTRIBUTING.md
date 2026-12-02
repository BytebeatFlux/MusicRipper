# Mitwirken an MusicRipper

Danke für dein Interesse an MusicRipper. Fehlerberichte und überprüfbare Verbesserungen sind willkommen.

## Vor einer Änderung

1. Prüfe vorhandene Issues, damit Fehler nicht doppelt bearbeitet werden.
2. Beschreibe bei größeren Änderungen zuerst das Problem und den vorgesehenen Lösungsweg.
3. Veröffentliche keine persönlichen Audiodateien, Hugging-Face-Tokens, Zugangsdaten, Modellgewichte oder privaten Speicherpfade.
4. Beachte `THIRD_PARTY_NOTICES.md`. Modellgewichte und optionale Komponenten können andere Lizenzen als der MusicRipper-Quellcode haben.

## Entwicklungsumgebung

- Windows 10/11 x64
- Python 3.12
- uv

```powershell
uv sync --group dev
```

Optionale Abhängigkeiten nur dann installieren, wenn du diese Funktionen testest:

```powershell
uv sync --extra qwen-asr
uv sync --extra partitur-ai
```

## Prüfungen vor einem Pull Request

```powershell
uv run python -m compileall -q core ui main.py tests
uv run python -m pytest -q -p no:cacheprovider
```

Bei Änderungen an Audio-Pipelines zusätzlich mit mindestens einer eigenen Testdatei auf Windows testen. Bitte keine privaten Songs in das Repository aufnehmen. Kleine, eigens erstellte oder entsprechend lizenzierte Test-Fixtures sind vorzuziehen.

## Pull Requests

- Ein Pull Request sollte ein klar umrissenes Problem lösen.
- Neue Modell-Downloads müssen eine explizite Benutzerzustimmung respektieren.
- Modellgewichte dürfen nicht in den Quellcode oder das Git-Repository eingebettet werden.
- Benutzerdefinierte Modellpfade müssen plattform- und benutzerneutral bleiben.
- Fehlgeschlagene oder unvollständige Downloads dürfen nicht als „bereit“ markiert werden.
- Bitte Tests für neue Verhaltensweisen ergänzen und die tatsächlichen Einschränkungen dokumentieren.

## Lizenz

Für den MusicRipper-eigenen Quellcode ist in dieser Repository-Ausgabe noch keine Projektlizenz ausgewählt. Bis eine `LICENSE`-Datei ergänzt wird, dürfen Änderungen nicht als unter einer Open-Source-Lizenz freigegeben angenommen werden.
