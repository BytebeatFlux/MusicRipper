# MusicRipper 0.4.6 – ONNX Runtime / Stem-Reparatur

## Ursache in 0.4.5
- Die Stem-Trennung konnte mit `module 'onnxruntime' has no attribute 'SessionOptions'` abbrechen, obwohl die Hardware-Abfrage die Runtime zuvor nicht als fehlerhaft erkannt hatte.
- Das ist ein Problem der geladenen ONNX-Runtime-Python-/Native-API bzw. des Windows-Paket-Builds, nicht des Songs oder des Demucs-Modellcaches.

## Änderungen
- Neue zentrale Runtime-Prüfung: `SessionOptions`, `InferenceSession` und Provider-API müssen vor der Stem-Trennung verfügbar sein; `SessionOptions()` wird testweise instanziiert.
- Unter Windows wird ausschließlich `onnxruntime-directml==1.24.4` akzeptiert. Eine parallel installierte CPU-/andere ONNX-Runtime-Variante wird als Paketkonflikt erkannt.
- Der Worker initialisiert ONNX Runtime vor Hardware-, Audio- und numerischen Bibliotheken.
- PyInstaller sammelt die ONNX-Runtime-Untermodule und nativen Binärdateien verpflichtend; der Build bricht ab, wenn die native Extension fehlt.
- Ein Windows-Runtime-Hook registriert die gebündelten DLL-Verzeichnisse vor dem Import.
- `build_windows.bat` bereinigt beide Runtime-Varianten, installiert die vorgesehene DirectML-Version neu und prüft die echte Session-API vor dem EXE-Build.
- Bei einer fehlerhaften Runtime wird jetzt ein gezielter Diagnosefehler mit Modulpfad, Version und installierten Runtime-Paketen angezeigt.

## Prüfung
- Automatisierte Quellcode- und Mock-Tests werden lokal ausgeführt. Ein erfolgreicher echter DirectML-Lauf muss weiterhin auf Windows 11 mit der Radeon 780M und dem gebündelten EXE verifiziert werden; diese Build-Umgebung kann DirectML nicht ausführen.
