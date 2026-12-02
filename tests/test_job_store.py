import json

from core.job_store import JobStore


def test_job_store_persists_atomic_pipeline_progress(tmp_path):
    store = JobStore(tmp_path)
    source = "C:/Audio/song.wav"
    job_id = store.create([source], ["stems", "midi"], "C:/Output")
    store.set_output(source, "C:/Output/song")
    store.set_stage("stems")
    store.complete_stage(source, "stems")

    data = json.loads((tmp_path / f"{job_id}.json").read_text(encoding="utf-8"))
    assert data["status"] == "running"
    assert data["songs"][source]["output_dir"] == "C:/Output/song"
    assert data["songs"][source]["completed_stages"] == ["stems"]

    store.finish(errors=[])
    saved = json.loads((tmp_path / f"{job_id}.json").read_text(encoding="utf-8"))
    assert saved["status"] == "completed"
