# MusicRipper

**Deine lokale KI-Audio-Workstation für Windows: Musik analysieren, in Einzelspuren zerlegen, Gesang transkribieren, MIDI und Noten erzeugen und Songs professionell vorbereiten.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%2F%2011%20%7C%2064--Bit-0078D6?logo=windows&logoColor=white)](#systemanforderungen)
[![Lokale Verarbeitung](https://img.shields.io/badge/Verarbeitung-lokal%20%26%20offline--fähig-0B8F69)](#lokal-transparent-und-vom-benutzer-kontrolliert)
[![Lizenz](https://img.shields.io/badge/Projektcode-Apache--2.0-green)](LICENSE)

**Von Bytebeat Flux Software** · [Quellcode auf GitHub](https://github.com/BytebeatFlux/MusicRipper) · [Änderungsprotokoll](CHANGELOG.md) · [Englische Übersicht](README_EN.md)

## ⬇ Windows-Downloads

**[Windows-Installer herunterladen (.exe)](https://github.com/BytebeatFlux/MusicRipper/releases/latest/download/MusicRipper-Setup.exe)**

**[Portable Version herunterladen (.zip)](https://github.com/BytebeatFlux/MusicRipper/releases/latest/download/MusicRipper-Portable.zip)**

[SHA-256-Prüfsummen](https://github.com/BytebeatFlux/MusicRipper/releases/latest/download/SHA256SUMS.txt) · [Alle Versionen und ältere Downloads](https://github.com/BytebeatFlux/MusicRipper/releases)

> Die beiden Direktlinks sind auf die jeweils neueste stabile Veröffentlichung ausgelegt. Sie werden mit dem ersten veröffentlichten MusicRipper-Release aktiv. Bis dahin gibt es noch keinen öffentlichen, dauerhaft verfügbaren Installer- oder Portable-Download. Die bisherigen GitHub-Actions-Artefakte sind nur zeitlich begrenzt und kein Ersatz dafür.

## Musikproduktion statt einzelner KI-Funktionen

MusicRipper bündelt die wichtigsten Schritte der modernen KI-gestützten Audiobearbeitung in einer gemeinsamen Windows-Anwendung. Aus einer Musikdatei können auf Wunsch getrennte Instrumentenspuren, ein Gesangstext mit Zeitmarken, musikalische Analysen, Akkorde, MIDI-Daten, eine lesbare Partitur und ein bearbeiteter Master entstehen.

Anstatt für jeden Arbeitsschritt ein anderes Programm oder einen Online-Dienst zu öffnen, stellst du dir in MusicRipper deinen eigenen Ablauf zusammen. Du entscheidest, welche Werkzeuge für einen Song gebraucht werden. Nicht benötigte Schritte bleiben ausgeschaltet. Einzelne Titel oder ganze Warteschlangen lassen sich anschließend nacheinander verarbeiten.

**Die Idee dahinter:** MusicRipper ist weder nur ein Stem-Splitter noch ein reines Transkriptionsprogramm oder eine klassische DAW. Es ist eine lokale Audio-Werkstatt, die Analyse, Aufbereitung und Ausgabe in einem nachvollziehbaren Workflow verbindet.

## Screenshots

Die Aufnahmen zeigen die zentralen Bereiche der Anwendung: vom Song-Workflow über Stem-Trennung und Partitur bis zu Mastering und Transkription.

<p align="center">
  <a href="docs/screenshots/SC1.png"><img src="docs/screenshots/SC1.png" alt="MusicRipper – Audio-Workflow mit Warteschlange und auswählbaren Verarbeitungsschritten" width="49%" /></a>
  <a href="docs/screenshots/SC2.png"><img src="docs/screenshots/SC2.png" alt="MusicRipper – Einstellungen für Qualität, Modell und Stem-Ausgabe" width="49%" /></a>
</p>
<p align="center">
  <a href="docs/screenshots/SC3.png"><img src="docs/screenshots/SC3.png" alt="MusicRipper – Partitur- und Notenexport" width="49%" /></a>
  <a href="docs/screenshots/SC5.png"><img src="docs/screenshots/SC5.png" alt="MusicRipper – Transkriptionsmodelle und Spracheinstellungen" width="49%" /></a>
</p>
<p align="center">
  <a href="docs/screenshots/SC4.png"><img src="docs/screenshots/SC4.png" alt="MusicRipper – Auswahl zwischen automatischem, Referenz- und KI-Mastering" width="32%" /></a>
</p>

## Was kann MusicRipper?

### 1. Songs in einzelne Spuren zerlegen

Mit KI-gestützter Stem-Trennung lassen sich Gesang und Instrumente aus einem fertigen Mix extrahieren. Je nach Modell und gewünschtem Ergebnis stehen unter anderem diese Spuren und Kombinationen zur Verfügung:

- Gesang und Instrumental
- Drums, Bass und übrige Instrumente
- Separate Gitarren- und Klavierspuren mit dem erweiterten 6-Stem-Modell
- Alle verfügbaren Spuren oder eine eigene Auswahl

HT-Demucs FT ist auf eine ausgewogene 4-Stem-Trennung ausgelegt. HT-Demucs 6s kann zusätzlich Gitarre und Klavier getrennt ausgeben. Die Ergebnisse können in WAV, FLAC oder MP3 gespeichert werden.

### 2. Gesang und Sprache transkribieren

MusicRipper wandelt gesungene oder gesprochene Inhalte in Text um. Je nach Einrichtung stehen faster-whisper und optionale Qwen3-ASR-Modelle zur Verfügung.

- Deutsche, englische oder automatisch erkannte Sprache
- Transkription mit Zeitbezug
- TXT-, SRT- und LRC-Ausgabe
- Optional vorherige Gesangstrennung, wenn ein saubereres Vocal-Signal benötigt wird

So entstehen nicht nur Textdateien, sondern auch zeitlich zuordenbare Untertitel und Songtexte.

### 3. Musik analysieren

Die Analyse liefert musikalische Informationen, die bei Arrangement, Nachbearbeitung und Weiterproduktion helfen können:

- Tempo und BPM
- Beat- und Taktinformationen
- Tonart und musikalische Eigenschaften
- Akkord- und Harmonieinformationen

Die Analyse kann als eigener Schritt im Ablauf verwendet werden und muss nicht mit allen anderen Funktionen kombiniert werden.

### 4. MIDI und Noten erstellen

Aus Audiomaterial können weiterverwendbare musikalische Daten entstehen. Basic Pitch unterstützt die Erkennung von Noten und die MIDI-Erstellung. Die optionale MuScriptor-Komponente kann mehrstimmige Partituren erzeugen.

- MIDI-Dateien zur Weiterbearbeitung in einer DAW oder Notationssoftware
- MusicXML und ABC-Notation
- Lesbare Notenlisten und Songblätter
- Mehrere Stimmen und Instrumente, soweit das verwendete Modell sie erkennt

Die Qualität einer automatischen Transkription hängt stark vom Ausgangsmaterial ab. Besonders bei dicht gemischten Arrangements ist eine manuelle Kontrolle sinnvoll.

### 5. Songs mastern

MusicRipper bietet unterschiedliche Wege, das Klangbild eines Songs zu bearbeiten:

- **Automatisches DSP-Mastering:** sofort verfügbarer Signalverarbeitungsweg für Lautheit, True-Peak-Schutz und behutsame Klangkorrektur.
- **Referenz-Mastering:** Klangbalance, Lautheit und Stereobreite an einem Referenzsong ausrichten.
- **KI-Mastering:** optionale Verfahren wie SonicMaster oder DAMP ML / Mastering5, sofern die jeweilige Komponente eingerichtet ist.

Das Original bleibt unverändert. KI-Mastering kann den Klangcharakter stärker beeinflussen und benötigt mehr Rechenzeit; die klassische DSP-Variante ist der direkte Einstieg ohne zusätzlichen Modell-Download.

### 6. Mehrere Songs als Workflow verarbeiten

Der Dashboard-Ablauf verbindet die Werkzeuge zu einer wiederholbaren Bearbeitung:

1. Musikdateien oder ganze Ordner hinzufügen.
2. Pro Song auswählen, welche Verarbeitungsschritte ausgeführt werden sollen.
3. Eine Schnell-Auswahl verwenden oder die Schritte einzeln zusammenstellen.
4. Die Verarbeitung starten und Fortschritt, aktuellen Schritt und Protokoll verfolgen.
5. Die Ergebnisse im Ausgabeordner weiterverwenden.

Die Warteschlange ist für bis zu 50 Songs ausgelegt. Eine Verarbeitung kann pausiert, fortgesetzt oder bei Bedarf abgebrochen werden. Ein Songblatt mit Informationen und Ergebnissen kann als HTML oder Markdown erstellt werden.

## Was unterscheidet MusicRipper von einzelnen Audio-Tools?

Viele Anwendungen sind auf einen bestimmten Zweck spezialisiert: Ein Stem-Splitter trennt Spuren, ein Transkriptionsdienst erstellt Text, eine Notationssoftware arbeitet mit Noten und eine DAW übernimmt Arrangement und Mischung. Diese Werkzeuge können jeweils sehr leistungsfähig sein – sie decken aber nicht automatisch den gesamten Weg von einer fertigen Audiodatei bis zu den verschiedenen Analyse- und Produktionsdaten ab.

MusicRipper setzt genau an dieser Verbindung an:

- **Ein gemeinsamer Arbeitsablauf:** Trennung, Transkription, Analyse, MIDI, Partitur und Mastering sind in einer Oberfläche erreichbar.
- **Du bestimmst den Umfang:** Nur die benötigten Schritte werden aktiviert. Ein Song kann beispielsweise nur transkribiert oder vollständig zerlegt und analysiert werden.
- **Lokale Kontrolle:** Die Verarbeitung findet nach der Einrichtung auf dem eigenen Rechner statt. Musikdateien müssen dafür nicht zu einem Cloud-Dienst hochgeladen werden.
- **Austauschbare Verfahren:** Für einzelne Aufgaben können unterschiedliche Engines und Modelle eingesetzt werden. Klassische Signalverarbeitung und KI-Verfahren ergänzen sich.
- **Offene Weiterverarbeitung:** Die Ergebnisse werden in üblichen Formaten wie WAV, FLAC, MP3, MIDI, MusicXML, ABC, TXT, SRT, LRC, HTML und Markdown ausgegeben.

MusicRipper will keine vollwertige DAW und keine spezialisierte Notationssoftware ersetzen. Es bereitet Material auf, macht musikalische Informationen zugänglich und stellt Ergebnisse bereit, die anschließend in spezialisierten Produktionswerkzeugen weiterbearbeitet werden können. Der Unterschied liegt in der Kombination und im durchgängigen lokalen Workflow – nicht in der Behauptung, dass kein anderes Programm einzelne dieser Funktionen besitzt.

## Lokal, transparent und vom Benutzer kontrolliert

Die Audioverarbeitung ist auf lokale Nutzung ausgelegt. Nach der Einrichtung der benötigten Komponenten können Songs ohne Cloud-Verarbeitung bearbeitet werden. Eine Internetverbindung wird insbesondere für die erstmalige Einrichtung und für ausdrücklich gestartete Modell-Downloads benötigt.

- Beim ersten Start wählst du selbst, wo KI-Modelle gespeichert werden sollen.
- Der Modellordner kann später in den Einstellungen geändert werden.
- Modelle werden nicht ungefragt geladen; Downloads erfolgen nach Auswahl und Bestätigung.
- Modellgewichte werden nicht mit dem Quellcode veröffentlicht.
- Hardware- und Engine-Status helfen dabei, die tatsächlich verfügbare Recheneinheit einzuordnen.
- Die Original-Audiodatei wird bei der Verarbeitung nicht überschrieben.

**Wichtig:** Lokal und offline-fähig bedeutet, dass die eigentliche Verarbeitung lokal erfolgen kann. Für noch nicht installierte Modelle, optionale Komponenten und Updates kann eine Internetverbindung erforderlich sein.

## Systemanforderungen

- Windows 10 oder Windows 11, 64-Bit
- Für den Start aus dem Quellcode: Python 3.12 und uv
- Ausreichend Arbeitsspeicher und freier Speicherplatz für die ausgewählten Modelle
- Internetverbindung für die erste Einrichtung und separat bestätigte Modelldownloads

Die benötigten Modelle unterscheiden sich deutlich in Größe, Speicherbedarf und Lizenzbedingungen. Große Modelle benötigen mehr RAM und Rechenzeit. MusicRipper erkennt verfügbare Hardware und kann je nach Engine auf CPU-Verarbeitung zurückgreifen; die Geschwindigkeit hängt vom Modell und vom jeweiligen System ab.

## Aus dem Quellcode starten

Repository klonen oder als ZIP herunterladen. Im Projektordner PowerShell öffnen:

~~~powershell
uv sync --group dev
uv run python main.py
~~~

Optionale Zusatzkomponenten:

~~~powershell
# Qwen3-ASR
uv sync --extra qwen-asr

# MuScriptor-Partiturkomponente
uv sync --extra partitur-ai
~~~

Die Zusatzpakete bringen zusätzliche Laufzeit- und Modellabhängigkeiten mit. Gated-Modelle können außerdem eine persönliche Zustimmung zu den Nutzungsbedingungen auf der jeweiligen Modellseite verlangen.

## Windows-Build

Ein lokaler Build kann mit dem bereitgestellten Skript gestartet werden:

~~~powershell
.\build_windows.bat
~~~

Die Veröffentlichung eines Installers erfolgt erst nach einem erfolgreichen Windows-Build und einer Prüfung auf einem sauberen Windows-System. Der Quellcode-Start ist derzeit der verfügbare Weg für Interessierte, die MusicRipper bereits ausprobieren möchten.

## Datenschutz und Modellgewichte

Musikdateien und Verarbeitungsergebnisse gehören nicht in öffentliche Commits. KI-Modellgewichte, Hugging-Face-Tokens, lokale Einstellungen, virtuelle Umgebungen, Logs und Build-Ausgaben werden ebenfalls nicht in dieses Repository aufgenommen. Zugangstoken dürfen niemals in Issues, Pull Requests oder Commits veröffentlicht werden.

Die Programmoberfläche verwaltet Downloads und Modellpfade. Für die jeweiligen Modellgewichte, Engines und Drittanbieter-Pakete gelten jedoch deren eigene Lizenz- und Nutzungsbedingungen. Diese sind vor dem Download und der Nutzung zu prüfen.

## Lizenz

Der von Bytebeat Flux entwickelte MusicRipper-Projektcode und die ausdrücklich dazugehörigen eigenen Dateien stehen unter **Apache License 2.0**. Diese Lizenz gilt nicht automatisch für externe Modelle, KI-Modellgewichte, Python-Pakete, native Bibliotheken oder sonstige Drittanbieter-Ressourcen. Diese behalten ihre eigenen Lizenz- und Zugangsvorgaben.

Weitere Informationen: [LICENSE](LICENSE) · [NOTICE](NOTICE) · [Hinweise zu Drittanbieter-Komponenten](THIRD_PARTY_NOTICES.md) · [Lizenzstatus](LICENSE_STATUS.md)

## Mitwirken

Fehlerberichte, Funktionswünsche und Pull Requests sind willkommen. Bitte vor dem Einreichen die Hinweise in CONTRIBUTING.md und SECURITY.md beachten. Niemals private Audiodateien, Zugangstoken oder persönliche Modellordnerpfade in einem Issue veröffentlichen.

---

**Bytebeat Flux Software** · MusicRipper · Lokale Audioverarbeitung und KI-gestützte Musikwerkzeuge für Windows.
