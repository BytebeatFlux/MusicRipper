> **Historisches Dokument (0.52).** ITO-Master, ITO-Master ONNX und SIREN-MASTER wurden in 0.61 aus MusicRipper entfernt: Es gab nie eine ausführbare Engine, ITO steht unter CC BY-NC (nicht kommerziell) und SIREN ist ein gesperrtes Repository. Ersatz: eingebautes Referenz-Mastering.

# Mastering-Modellkandidaten – MusicRipper 0.52

Dieser Katalog trennt funktionierende Integrationen von recherchierten Kandidaten. Ein Eintrag bedeutet nicht, dass der Algorithmus bereits im Programm ausführbar integriert oder mit Audio getestet ist.

## DAMP Mastering5 – bereits integriert
- Backend: DAMP `mastering5` mit ML-Soundqualitätsmodell zur Bewertung von Parameterkandidaten.
- Status: vorhandene Integration in MusicRipper; lokale Windows-Runtime/Modelldaten erforderlich.
- Lizenz: AGPL-3.0.
- Quelle: https://github.com/bogware/damp

## SIREN-MASTER – Forschungs-/Integrationskandidat
- Modellkarte: https://huggingface.co/hilarl/siren-master
- Beschreibung: Flow-Matching Audio-to-Audio Mastering; 44.1 kHz Stereo laut Modellkarte.
- Lizenzangabe: Apache-2.0 auf der Modellkarte.
- Einschränkungen: Modellzugriff erfordert Zustimmung zum Teilen von Kontaktinformationen; die sichtbare Modellkarte zeigt nur einen Checkpoint-Ladevorschlag und kein vollständiges Modellarchitektur-/Inference-Rezept. Vor einer Integration müssen Zugriffsfreigabe, Architektur, Gewichtsschema, Output-Validierung und CPU/GPU-Verhalten untersucht werden.
- Status in 0.52: nicht als ausführbare Mastering-Engine aktiviert.

## ITO-Master – Forschungs-/Integrationskandidat
- Offizielles Projekt: https://github.com/SonyResearch/ITO-Master
- Sony-Forschung: https://ai.sony/publications/ito-master-inference-time-optimization-for-audio-effects-modeling-of-music-mastering-processors
- Funktion: referenzbasiertes Mastering/Style Transfer mit Inference-Time Optimization.
- Lizenz: CC BY-NC 4.0 laut Projekt-/Modellangaben; nicht-kommerzielle Bedingungen beachten.
- Status in 0.52: nicht als ausführbare Mastering-Engine aktiviert. Integration benötigt konkrete Referenz-Audio-UI, Paket-/Checkpoint-Setup, Parameterkontrolle und Klangvergleichstests.

## Verbindlicher Teststatus
- Kandidaten werden erst in der Engine-Auswahl freigeschaltet, wenn Installation, offline inference, reproduzierbarer Export und A/B-Tests mit den MusicRipper-Referenzsongs bestanden sind.
