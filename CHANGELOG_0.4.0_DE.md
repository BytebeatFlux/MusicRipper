# MusicRipper 0.4.0 – lokale Modellablage und Windows-Download-Reparatur

## Behobene Probleme
- SonicMaster-Modellgewichte werden direkt in lokale Modellordner gestreamt; es werden keine Hugging-Face-Cache-Symlinks für die großen Dateien benötigt.
- Bereits geladene LFS-Blobs aus einem früheren fehlgeschlagenen Windows-Download können über verifizierte SHA-256-Metadaten als Hardlinks wiederverwendet werden. Das benötigt keine Administratorrechte und dupliziert die großen Dateiinhalte nicht.
- FLAN-T5 und Stable-Audio-VAE werden nach der Wiederherstellung bzw. dem direkten Download in der zentralen Modellregistrierung gespeichert.
- MuScriptor verwendet ebenfalls direkten lokalen Datei-Download statt eines Hugging-Face-Snapshot-Downloads.
- Unvollständige Downloads bleiben als `.part` erhalten und können mit HTTP Range fortgesetzt werden.
- Ein HTTP 401/403 wird als Kontofreigabeproblem für das jeweilige Repository erklärt; ein gültiger Read-Token allein hebt keine Repository-Sperre auf.

## Bedienung
- Tokenfelder haben eine sichtbare Schaltfläche „Einfügen“ und „Anzeigen/Verbergen“.
- Das SonicMaster-Tokenfeld wird nur angezeigt, wenn der Stable-Audio-VAE noch fehlt und ein Token benötigt wird.
- Einrichtungsdialoge bleiben normale minimierbare Fenster.
- Vorhandene Modellordner und einzelne Gewichtsdateien können ohne erneutes Kopieren registriert werden.
- Der Modellordner liegt standardmäßig unter `%LOCALAPPDATA%\MusicRipper\models`.

## Offline-Betrieb
- Modell- und Runtime-Dateien werden einmalig geladen und lokal gespeichert.
- Die eigentliche Audioverarbeitung bleibt lokal; es werden keine Songdaten an Hugging Face übertragen.
