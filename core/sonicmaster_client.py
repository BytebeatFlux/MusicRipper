from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

from core.sonicmaster_manager import get_sonicmaster_paths, sonicmaster_install_status


class SonicMasterError(RuntimeError):
    pass


class SonicMasterClient:
    """Persistent, isolated SonicMaster runtime client for one model phase."""

    def __init__(self, status_callback: Callable[[str], None] | None = None):
        status = sonicmaster_install_status()
        if not status["installed"]:
            raise SonicMasterError(
                "SonicMaster ist nicht vollständig lokal installiert. Es fehlen: "
                + ", ".join(status["missing"])
            )
        self.paths = status["paths"]
        self.process: subprocess.Popen | None = None
        self.events: queue.Queue[dict | None] = queue.Queue()
        self.reader: threading.Thread | None = None
        self._stderr_handle = None
        self.status_callback = status_callback or (lambda _message: None)
        try:
            self._start()
        except BaseException:
            # Do not leave a half-loaded model process resident if initialization fails.
            self.close()
            raise

    def _start(self) -> None:
        worker_script = Path(__file__).with_name("sonicmaster_runtime_worker.py")
        if not worker_script.is_file() and getattr(sys, "frozen", False):
            bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
            worker_script = bundle_root / "core" / "sonicmaster_runtime_worker.py"
        if not worker_script.is_file():
            raise SonicMasterError("Der lokale SonicMaster-Worker fehlt im Projektpaket.")
        env = os.environ.copy()
        env["HF_HOME"] = str(self.paths.hf_home)
        env["HF_HUB_CACHE"] = str(self.paths.hf_cache)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["HF_HUB_DISABLE_TELEMETRY"] = "1"
        env["DO_NOT_TRACK"] = "1"
        env["TOKENIZERS_PARALLELISM"] = "false"
        env["OMP_NUM_THREADS"] = str(max(2, min(8, (os.cpu_count() or 4) - 2)))
        env["MKL_NUM_THREADS"] = env["OMP_NUM_THREADS"]
        env["OPENBLAS_NUM_THREADS"] = env["OMP_NUM_THREADS"]
        self._stderr_handle = self.paths.install_log.open("a", encoding="utf-8", errors="replace")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        self.process = subprocess.Popen(
            [str(self.paths.runtime_python), str(worker_script), "--root", str(self.paths.root)],
            cwd=str(self.paths.source_dir), env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr_handle,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=creationflags,
        )
        self.reader = threading.Thread(target=self._read_stdout, name="SonicMaster-Protocol", daemon=True)
        self.reader.start()
        ready = False
        while not ready:
            event = self._next_event(timeout=900)
            if event is None:
                raise SonicMasterError("SonicMaster wurde während des Ladens beendet.")
            name = event.get("event")
            if name == "status":
                self.status_callback(str(event.get("message", "SonicMaster wird geladen ...")))
            elif name == "ready":
                ready = True
                self.status_callback(
                    f"SonicMaster ist geladen · Rechenmodus {event.get('device', 'CPU')}"
                )
            elif name == "error":
                raise SonicMasterError(str(event.get("message", "Unbekannter Ladefehler")))

    def _read_stdout(self) -> None:
        assert self.process is not None and self.process.stdout is not None
        try:
            for line in self.process.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    # Only JSON protocol messages are accepted; model/library logs
                    # are redirected to the local install log by the worker.
                    continue
                self.events.put(event)
        finally:
            self.events.put(None)

    def _next_event(self, timeout: float = 30.0) -> dict | None:
        try:
            event = self.events.get(timeout=timeout)
        except queue.Empty as exc:
            if self.process is not None and self.process.poll() is not None:
                raise SonicMasterError(
                    f"SonicMaster-Worker wurde mit Exitcode {self.process.returncode} beendet."
                ) from exc
            raise SonicMasterError("Zeitüberschreitung beim Warten auf den SonicMaster-Worker.") from exc
        if event is None and self.process is not None and self.process.poll() is not None:
            raise SonicMasterError(
                f"SonicMaster-Worker wurde mit Exitcode {self.process.returncode} beendet."
            )
        return event

    def process_audio(self, input_path: str | Path, output_path: str | Path, *,
                      prompt: str, steps: int = 20,
                      status_callback: Callable[[str], None] | None = None) -> dict:
        if self.process is None or self.process.poll() is not None or self.process.stdin is None:
            raise SonicMasterError("SonicMaster-Worker ist nicht mehr aktiv.")
        callback = status_callback or self.status_callback
        request = {
            "action": "process", "input": str(Path(input_path).resolve()),
            "output": str(Path(output_path).resolve()), "prompt": prompt,
            "steps": int(steps),
        }
        self.process.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
        self.process.stdin.flush()
        while True:
            event = self._next_event(timeout=7200)
            if event is None:
                raise SonicMasterError("SonicMaster-Worker wurde während der Verarbeitung beendet.")
            event_name = event.get("event")
            if event_name == "status":
                callback(str(event.get("message", "KI-Mastering läuft ...")))
            elif event_name == "progress":
                callback(str(event.get("message", "KI-Mastering läuft ...")))
            elif event_name == "done":
                return dict(event)
            elif event_name == "error":
                raise SonicMasterError(str(event.get("message", "KI-Mastering fehlgeschlagen")))

    def close(self) -> None:
        process = self.process
        if process is None:
            return
        try:
            if process.poll() is None and process.stdin is not None:
                process.stdin.write(json.dumps({"action": "close"}) + "\n")
                process.stdin.flush()
                process.wait(timeout=20)
        except Exception:
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        try:
            if process.stdin:
                process.stdin.close()
            if process.stdout:
                process.stdout.close()
        except Exception:
            pass
        if self._stderr_handle is not None:
            try:
                self._stderr_handle.close()
            except Exception:
                pass
        self.process = None
