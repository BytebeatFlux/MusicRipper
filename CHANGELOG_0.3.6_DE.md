# MusicRipper 0.3.6 – Transkription und MuScriptor-Zugriff

## Fehlerkorrekturen
- PyAV wird auf Versionen ab 11 und unter 19 begrenzt. faster-whisper 1.2.1 übergibt beim Dekodieren `metadata_errors` an `av.open`; PyAV 19 hat diesen Parameter entfernt.
- Vor Beginn einer Transkription prüft MusicRipper die installierte PyAV-Version und zeigt bei einer inkompatiblen Version eine konkrete Reparaturanweisung statt eines kryptischen TypeErrors.
- `uv sync` installiert automatisch eine kompatible PyAV-Version und behebt damit den gemeldeten Fehler „open() got an unexpected keyword argument 'metadata_errors'“.

## MuScriptor-Einrichtung verständlicher
- Der Partitur-Dialog erklärt jetzt ausdrücklich, dass der Nutzer auf genau `MuScriptor/muscriptor-medium` die Freigabe „Agree to share your Hugging Face information“ / „Agree and access repository“ bestätigen muss.
- Der Hugging-Face-Read-Token muss zum selben Konto gehören, auf dem die Modellfreigabe akzeptiert wurde.
- Bei HTTP 401/403 oder „not in the authorized list“ zeigt MusicRipper konkrete nächste Schritte.
- Die MuScriptor-Freigabe wird ausdrücklich von der separaten Stable-Audio-VAE-Freigabe für SonicMaster unterschieden.
- Keine Audiodateien werden hochgeladen; nur Modellgewichte werden einmalig lokal heruntergeladen.

## Installation
Im Projektordner ausführen:

```cmd
REM PowerShell/CMD im zuvor geöffneten Repository-Ordner ausführen
uv sync
.venv\Scripts\python.exe main.py
```

`uv sync` aktualisiert PyAV und lässt vorhandene Whisper-Modelle, weitere KI-Modelle und Audiodateien unberührt.
