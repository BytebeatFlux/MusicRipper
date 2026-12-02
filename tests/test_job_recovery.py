import json
import os
import time

from core.job_store import JobStore, claim_interrupted_jobs, prune_old_journals, resumable_sources


def test_interrupted_job_is_claimed_once_and_lists_unfinished_existing_songs(tmp_path):
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    store = JobStore(tmp_path / "jobs")
    store.create([str(a), str(b), str(tmp_path / "gone.wav")], ["stems"], str(tmp_path))
    store.set_song_status(str(a), "completed")
    claimed = claim_interrupted_jobs(tmp_path / "jobs")
    assert len(claimed) == 1 and claimed[0]["tasks"] == ["stems"]
    assert resumable_sources(claimed[0]) == [str(b)]      # a fertig, gone.wav existiert nicht mehr
    assert claim_interrupted_jobs(tmp_path / "jobs") == []   # nur einmal anbieten
    saved = json.loads(next((tmp_path / "jobs").glob("*.json")).read_text(encoding="utf-8"))
    assert saved["status"] == "interrupted"


def test_finished_jobs_are_not_claimed_and_old_journals_are_pruned(tmp_path):
    store = JobStore(tmp_path / "jobs")
    store.create([str(tmp_path / "x.wav")], ["stems"], str(tmp_path))
    store.finish()
    assert claim_interrupted_jobs(tmp_path / "jobs") == []
    journal = store.path
    old = time.time() - 90 * 86400
    os.utime(journal, (old, old))
    assert prune_old_journals(tmp_path / "jobs", keep_days=60) == 1
    assert not journal.exists()
