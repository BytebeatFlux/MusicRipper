"""Echtes Überspringen: Eine laufende, lange Berechnung wird sofort abgebrochen."""
import threading
import time

from core.worker_manager import WorkerManager


def _jobs(tmp_path, sleeps):
    jobs = []
    for index, sleep in enumerate(sleeps):
        out = tmp_path / f"out{index}"
        out.mkdir()
        (out / "partial.txt").write_text("halb fertig")
        jobs.append({"source_path": f"song{index}.wav", "output_dir": str(out), "sleep": sleep})
    return jobs


def _run(manager, jobs, skip_after=None, cancel_after=None):
    events = []
    cancel, skip, pause = threading.Event(), threading.Event(), threading.Event()
    pause.set()

    def trigger(event, delay):
        time.sleep(delay)
        event.set()

    if skip_after is not None:
        threading.Thread(target=trigger, args=(skip, skip_after), daemon=True).start()
    if cancel_after is not None:
        threading.Thread(target=trigger, args=(cancel, cancel_after), daemon=True).start()
    started = time.monotonic()
    finished = manager.run_phase(
        stage_id="selftest", task="_selftest_sleep", model_key="light:selftest",
        jobs=jobs, options={}, on_event=events.append,
        cancel_event=cancel, skip_event=skip, pause_event=pause,
    )
    return finished, events, time.monotonic() - started


def test_skip_aborts_running_song_immediately_and_continues_with_next(tmp_path):
    manager = WorkerManager(idle_unload_seconds=0)
    try:
        jobs = _jobs(tmp_path, [60.0, 0.0, 0.0])        # Song 0 würde eine Minute dauern
        finished, events, elapsed = _run(manager, jobs, skip_after=3.0)
        kinds = [(e[0], e[1]) for e in events if e[0].startswith("song_")]
        assert finished is True
        assert elapsed < 40, f"Skip hat nicht sofort gewirkt ({elapsed:.1f}s)"
        assert ("song_skipped", "song0.wav") in kinds
        assert ("song_done", "song1.wav") in kinds and ("song_done", "song2.wav") in kinds
        assert not (tmp_path / "out0").exists()          # unvollständige Ausgabe aufgeräumt
        assert (tmp_path / "out1").exists()
        assert events[-1][0] == "phase_done"
    finally:
        manager.shutdown(force=True)


def test_skipping_the_last_running_song_finishes_the_phase(tmp_path):
    manager = WorkerManager(idle_unload_seconds=0)
    try:
        finished, events, elapsed = _run(manager, _jobs(tmp_path, [60.0]), skip_after=3.0)
        assert finished is True and elapsed < 40
        assert [e[0] for e in events if e[0] in {"song_skipped", "phase_done"}] == ["song_skipped", "phase_done"]
    finally:
        manager.shutdown(force=True)


def test_cancel_still_stops_everything(tmp_path):
    manager = WorkerManager(idle_unload_seconds=0)
    try:
        finished, events, elapsed = _run(manager, _jobs(tmp_path, [60.0, 60.0]), cancel_after=3.0)
        assert finished is False and elapsed < 40
        assert not any(e[0] == "song_done" for e in events)
    finally:
        manager.shutdown(force=True)
