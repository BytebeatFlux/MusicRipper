# MusicRipper 0.61 – Mastering neu gestaltet

## Warum
ITO-Master lud 0,69 GB herunter, aber MusicRipper enthielt keine Engine, die diese Gewichte ausführt – der Button lud nur immer wieder, und
der Status „Gewichte vorhanden · Engine nicht integriert“ war eine Sackgasse. ITO-ONNX war unvollständig, SIREN-MASTER ist ein gesperrtes
(gated) Repository. Standard-Engine war außerdem die aufwendig einzurichtende KI (SonicMaster).

## Neu
- **Mastering-Dialog komplett neu:** drei klare Wege – *Automatisch* (DSP, sofort bereit), *Wie ein Referenzsong* (sofort bereit, ohne Download),
  *KI-Mastering (optional)* mit SonicMaster/DAMP. Details erscheinen nur für den gewählten Weg; Feinjustierung (EQ, Dynamik, Stereo, True-Peak)
  ist unter „Erweitert“ eingeklappt. Lautheit mit Schnellauswahl (Dynamisch/Streaming/Laut).
- **Referenz-Mastering** übernimmt jetzt Klangbalance, **Lautheit** und **Stereobreite** der Referenz (eigene Implementierung, keine zusätzliche Bibliothek).
- **Standard ist DSP:** Eine nicht eingerichtete KI-Engine wird nicht mehr beibehalten; ohne Einrichtung gibt es keine Installationsabfrage beim Start.
- **Aufräumen:** Früher geladene ITO-/SIREN-Ordner werden erkannt und können nach Rückfrage gelöscht werden (nur genau diese Ordner im Modellordner).

## Entfernt
ITO-Master, ITO-Master ONNX, SIREN-MASTER aus Oberfläche, Modellverwaltung und Download-Katalog.

## Tests
Neu/angepasst: Dialog-Tests (drei Wege, Referenzpflicht, Engine-Speicherung), Referenz-Lautheit/-Stereobreite mit echtem Audio, Aufräum-Modul.
