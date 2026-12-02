# MusicRipper 0.3.9 – SonicMaster-Einrichtung und Tokenizers-Wheel

## Behoben
- SonicMaster-Setup verwendet Transformers 4.48.3 und Tokenizers 0.21.1.
- Tokenizers wird explizit als vorgefertigtes Binary-Wheel installiert (`--only-binary`), sodass auf Windows/Python 3.13 kein Rust-Quellbuild gestartet wird.
- Das Transformers-/Tokenizers-Paar ist aufeinander abgestimmt: Transformers 4.48.3 verlangt Tokenizers >=0.21,<0.22; Version 0.21.1 stellt ein Windows-x64-abi3-Wheel bereit.

## Bedienung
- Das SonicMaster-Zugangsfenster hat ein sichtbares Token-Eingabefeld sowie „Einfügen“ und „Anzeigen/Verbergen“.
- Ein lokal gespeicherter Token wird maskiert in das Feld übernommen und kann ersetzt werden.
- Der Token wird nicht in den MusicRipper-App-Einstellungen gespeichert.
- Das Zugangs- und Fortschrittsfenster sind normale, minimierbare Fenster. Die Installation läuft beim Minimieren weiter.

## Hinweis
Die Modellgewichte und Zugangsfreigaben auf Hugging Face bleiben unverändert erforderlich. Diese Version behebt den lokalen Build-Fehler der Tokenizers-Abhängigkeit; ein erfolgreicher Download hängt weiterhin von den persönlichen Modellfreigaben ab.
