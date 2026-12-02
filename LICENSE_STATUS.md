# Lizenzstatus – MusicRipper 0.61

## Entscheidung

Der Rechteinhaber Bytebeat Flux hat **Apache License 2.0 (Apache-2.0)** für den von Bytebeat Flux selbst entwickelten und kontrollierten MusicRipper-Projektcode sowie die dazugehörigen eigenen Dokumentations-, Build- und Konfigurationsdateien festgelegt. Die vollständige Lizenz steht in `LICENSE`; der genaue Geltungsbereich ist in `NOTICE` erläutert.

## Ausdrücklich nicht eingeschlossen

Apache-2.0 für MusicRipper lizenziert ausdrücklich **nicht**:

- KI-Modellgewichte und Modell-Dateien, die Benutzer separat herunterladen;
- externe Modelle und Modell-Repositories, einschließlich gated oder zugangsbeschränkter Modelle;
- Drittanbieter-Python-Pakete, native Bibliotheken und externe Programme, die im Installer mitgeliefert oder später installiert werden;
- fremde Grafiken, Audio-/Testmaterialien oder sonstige Ressourcen, soweit sie nicht Bytebeat Flux gehören.

Für diese Komponenten gelten ausschließlich die jeweiligen Original-Lizenzen, Zugangsvoraussetzungen und Nutzungsbedingungen ihrer Urheber/Anbieter. Benutzer müssen sich vor dem jeweiligen Download oder der Nutzung selbst informieren und die Bedingungen einhalten. `THIRD_PARTY_NOTICES.md` dokumentiert bekannte Komponenten; für den finalen Installer muss zusätzlich ein vollständiges Inventar aller tatsächlich gebündelten Drittanbieter-Pakete mit ihren Lizenztexten erzeugt werden.

## Modellgewichte und Installer

Keine KI-Modellgewichte werden in das Git-Repository, PyInstaller-`dist`, die portable ZIP oder den Windows-Installer aufgenommen. Sie werden bei Bedarf nach ausdrücklicher Auswahl und Zustimmung separat in den vom Benutzer gewählten Modellordner heruntergeladen. Die Modellverwaltung prüft Downloads dort, wo ein fester Upstream-Hash hinterlegt ist.

Der Inno-Setup-Installer zeigt die Apache-2.0-Projektlizenz und einen Hinweis auf den Geltungsbereich sowie bekannte Drittanbieter-Bedingungen an. Die konkrete, vollständige Drittanbieter-Lizenzsammlung wird im Build erzeugt und muss vor dem ersten Release geprüft werden.
