from __future__ import annotations

import multiprocessing as mp
import queue
import subprocess
import time
from typing import Callable

from core.worker_tasks import phase_worker_main


class WorkerManager:
    """Owns one reusable model worker; model changes terminate the prior process."""

    def __init__(self, idle_unload_seconds: int = 600):
        self.idle_unload_seconds = max(0, int(idle_unload_seconds))
        self.context = mp.get_context("spawn")
        self.process = None
        self.connection = None
        self.status_queue = None
        self.cancel_flag = None
        self.skip_flag = None
        self.pause_flag = None
        self.model_key: str | None = None
        self.last_used = time.monotonic()
        self.running = False

    def _stop_worker(self, *, terminate: bool = False) -> None:
        process = self.process
        if process is None:
            return
        try:
            if process.is_alive() and not terminate and self.connection is not None:
                self.connection.send({"action": "close"})
                process.join(timeout=20)
            if process.is_alive() and terminate:
                # SonicMaster is a separate Python child of the phase worker.
                # On Windows, kill the whole process tree so cancellation cannot
                # leave several GB of model memory resident in an orphan process.
                if __import__("os").name == "nt" and process.pid:
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        capture_output=True, timeout=8, check=False,
                    )
                    process.join(timeout=3)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=2)
            if process.is_alive() and hasattr(process, "kill"):
                process.kill()
                process.join(timeout=2)
        except (OSError, EOFError, BrokenPipeError):
            try:
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=2)
            except Exception:
                pass
        if self.process is not None:
            try:
                self.process.close()
            except Exception:
                pass
        try:
            if self.connection is not None:
                self.connection.close()
        except Exception:
            pass
        try:
            if self.status_queue is not None:
                self.status_queue.close()
                self.status_queue.cancel_join_thread()
        except Exception:
            pass
        self.process = None
        self.connection = None
        self.status_queue = None
        self.cancel_flag = None
        self.skip_flag = None
        self.pause_flag = None
        self.model_key = None
        self.running = False

    def has_model(self, model_key: str) -> bool:
        """Return True when the requested model worker is still resident."""
        return bool(
            self.process is not None
            and self.model_key == model_key
            and self.process.is_alive()
        )

    def prepare_for_model(self, model_key: str) -> None:
        """Unload a previous model phase before measuring RAM for the next one."""
        if self.process is not None and self.model_key != model_key:
            self._stop_worker()
        elif self.process is not None and not self.process.is_alive():
            self._stop_worker(terminate=True)

    def _ensure_worker(self, model_key: str) -> bool:
        self.prepare_for_model(model_key)
        if self.process is not None and self.model_key == model_key and self.process.is_alive():
            return False

        parent_conn, child_conn = self.context.Pipe(duplex=True)
        status_queue = self.context.Queue()
        cancel_flag = self.context.Event()
        skip_flag = self.context.Event()
        pause_flag = self.context.Event()
        pause_flag.set()
        process = self.context.Process(
            target=phase_worker_main,
            args=(child_conn, status_queue, cancel_flag, skip_flag, pause_flag),
            name=f"MusicRipper-{model_key.replace(':', '-')}",
            daemon=False,
        )
        try:
            process.start()
        except BaseException:
            parent_conn.close()
            child_conn.close()
            status_queue.close()
            status_queue.cancel_join_thread()
            raise
        child_conn.close()
        self.process = process
        self.connection = parent_conn
        self.status_queue = status_queue
        self.cancel_flag = cancel_flag
        self.skip_flag = skip_flag
        self.pause_flag = pause_flag
        self.model_key = model_key
        self.last_used = time.monotonic()
        return True

    def run_phase(self, *, stage_id: str, task: str, model_key: str,
                  jobs: list[dict], options: dict,
                  on_event: Callable[[tuple], None],
                  cancel_event, skip_event, pause_event) -> bool:
        if not jobs:
            return True
        worker_created = self._ensure_worker(model_key)
        if worker_created and not model_key.startswith("light:"):
            on_event(("model_loading", model_key))
        elif not worker_created and not model_key.startswith("light:"):
            on_event(("model_reusing", model_key))
        assert self.process is not None and self.connection is not None
        assert self.status_queue is not None
        assert self.cancel_flag is not None and self.skip_flag is not None and self.pause_flag is not None

        self.cancel_flag.clear()
        self.skip_flag.clear()
        self.pause_flag.set() if pause_event.is_set() else self.pause_flag.clear()

        remaining = list(jobs)          # noch nicht abgeschlossene Jobs dieser Phase
        current_source: str | None = None   # Song, dessen Bearbeitung gerade läuft

        def send_phase(phase_jobs: list[dict]) -> None:
            assert self.connection is not None
            try:
                self.connection.send({
                    "action": "run_phase", "stage_id": stage_id, "task": task,
                    "jobs": phase_jobs, "options": options,
                })
            except (OSError, EOFError, BrokenPipeError) as exc:
                self._stop_worker(terminate=True)
                raise RuntimeError("Der KI-Worker konnte die Modellphase nicht annehmen.") from exc

        send_phase(remaining)
        self.running = True
        phase_finished = False
        cancelled = False
        try:
            while self.process.is_alive() and not phase_finished:
                if cancel_event.is_set():
                    cancelled = True
                    self.cancel_flag.set()
                    self._stop_worker(terminate=True)
                    break
                if skip_event.is_set():
                    skip_event.clear()
                    if current_source is not None:
                        # Harte Überspringung: laufende Berechnung sofort abbrechen, den
                        # Worker neu starten und mit den übrigen Songs weitermachen.
                        skipped_job = next((j for j in remaining if j["source_path"] == current_source), None)
                        self._stop_worker(terminate=True)
                        if skipped_job is not None:
                            from core.worker_tasks import cleanup_skipped_output
                            cleanup_skipped_output(task, skipped_job["output_dir"])
                            remaining.remove(skipped_job)
                        on_event(("song_skipped", current_source, stage_id))
                        current_source = None
                        if not remaining:
                            on_event(("phase_done", stage_id))
                            phase_finished = True
                            break
                        if self._ensure_worker(model_key) and not model_key.startswith("light:"):
                            on_event(("model_loading", model_key))
                        self.cancel_flag.clear()
                        self.skip_flag.clear()
                        self.pause_flag.set() if pause_event.is_set() else self.pause_flag.clear()
                        send_phase(remaining)
                        continue
                    self.skip_flag.set()   # zwischen zwei Songs: der Worker überspringt den nächsten
                if pause_event.is_set():
                    self.pause_flag.set()
                else:
                    self.pause_flag.clear()

                try:
                    while True:
                        event = self.status_queue.get_nowait()
                        kind = event[0]
                        if kind == "song_start":
                            current_source = event[1]
                        elif kind in {"song_done", "song_error", "song_skipped"}:
                            remaining = [j for j in remaining if j["source_path"] != event[1]]
                            current_source = None
                        elif kind == "phase_done":
                            phase_finished = True
                        elif kind == "phase_cancelled":
                            cancelled = True
                            phase_finished = True
                        on_event(event)
                except queue.Empty:
                    pass
                if not phase_finished:
                    time.sleep(0.08)

            if not cancelled and not phase_finished and self.process is not None and not self.process.is_alive():
                exitcode = self.process.exitcode
                self._stop_worker(terminate=True)
                raise RuntimeError(
                    f"Der KI-Worker wurde unerwartet beendet (Exitcode {exitcode})."
                )
        finally:
            skip_event.clear()
            if self.process is not None:
                self.running = False
                self.last_used = time.monotonic()
                try:
                    while True:
                        event = self.status_queue.get_nowait()
                        on_event(event)
                except queue.Empty:
                    pass
        return not cancelled

    def unload_if_idle(self) -> bool:
        if self.process is None or self.running:
            return False
        if self.idle_unload_seconds <= 0 or time.monotonic() - self.last_used >= self.idle_unload_seconds:
            self._stop_worker()
            return True
        return False

    def unload_now(self) -> None:
        self._stop_worker()

    def shutdown(self, force: bool = False) -> None:
        """Beende den Worker; ``force=True`` bricht auch eine laufende Berechnung hart ab."""
        self._stop_worker(terminate=bool(force) or self.running)
