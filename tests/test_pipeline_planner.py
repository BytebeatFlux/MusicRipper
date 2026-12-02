from core.pipeline_planner import build_pipeline_plan


def test_pipeline_runs_model_phases_in_series_and_splits_demucs_from_basic_pitch():
    plan = build_pipeline_plan(
        ["stems", "midi", "analysis", "mastering", "transcription"],
        stem_model="htdemucs_ft",
        whisper_model="large-v3-turbo",
    )
    assert [stage.stage_id for stage in plan] == [
        "stems", "midi_stems", "midi", "analysis", "mastering", "transcription"
    ]
    assert plan[0].model_id == "demucs:htdemucs_ft"
    assert plan[1].model_id == "demucs:htdemucs_6s"
    assert plan[2].model_id == "basic_pitch"
    assert plan[3].model_id.startswith("light:")
    assert plan[4].model_id == "sonicmaster"
    assert plan[4].task == "mastering_ai"
    assert plan[5].model_id == "qwen3-asr:0.6b"


def test_six_stem_results_are_reused_for_midi():
    plan = build_pipeline_plan(["stems", "midi"], stem_model="htdemucs_6s")
    assert [stage.stage_id for stage in plan] == ["stems", "midi"]


def test_basic_pitch_score_adds_export_phase():
    plan = build_pipeline_plan(["midi", "analysis", "score"], stem_model="htdemucs_ft",
                               score_model="basic_pitch")
    assert [stage.stage_id for stage in plan] == ["midi_stems", "midi", "analysis", "score_export"]


def test_dsp_mastering_is_an_explicit_local_fallback():
    plan = build_pipeline_plan(["mastering"], stem_model="htdemucs_ft", mastering_engine="dsp")
    assert len(plan) == 1
    assert plan[0].task == "mastering"
    assert plan[0].model_id == "light:mastering-dsp"


def test_damp_ml_is_a_distinct_local_mastering_phase():
    plan = build_pipeline_plan(["mastering"], stem_model="htdemucs_ft", mastering_engine="damp_ml")
    assert len(plan) == 1
    assert plan[0].stage_id == "mastering"
    assert plan[0].task == "mastering_damp"
    assert plan[0].model_id == "light:mastering-damp-ml"


def test_qwen_asr_is_planned_as_its_own_model_phase():
    plan = build_pipeline_plan(
        ["transcription"], stem_model="htdemucs_ft", score_model="basic_pitch", whisper_model="qwen3-asr-0.6b",
        transcription_engine="qwen3-asr",
    )
    assert len(plan) == 1
    assert plan[0].model_id == "qwen3-asr:0.6b"
    assert "Qwen3-ASR" in plan[0].description


def test_pipeline_planner_maps_qwen_models_to_catalog_ids():
    from core.pipeline_planner import build_pipeline_plan

    plan_small = build_pipeline_plan(["transcription"], stem_model="htdemucs_ft", score_model="basic_pitch", whisper_model="qwen3-asr-0.6b", transcription_engine="qwen3-asr")
    plan_large = build_pipeline_plan(["transcription"], stem_model="htdemucs_ft", score_model="basic_pitch", whisper_model="qwen3-asr-1.7b", transcription_engine="qwen3-asr")
    plan_whisper = build_pipeline_plan(["transcription"], stem_model="htdemucs_ft", score_model="basic_pitch", whisper_model="large-v3-turbo", transcription_engine="whisper")
    assert plan_small[0].model_id == "qwen3-asr:0.6b"
    assert plan_large[0].model_id == "qwen3-asr:1.7b"
    assert plan_whisper[0].model_id == "whisper:large-v3-turbo"


def test_required_model_ids_map_qwen_model_names():
    from core.model_manager import required_model_ids
    assert "qwen3-asr:0.6b" in required_model_ids(["transcription"], stem_model="htdemucs_ft", score_model="basic_pitch", whisper_model="qwen3-asr-0.6b", transcription_engine="qwen3-asr")
    assert "qwen3-asr:1.7b" in required_model_ids(["transcription"], stem_model="htdemucs_ft", score_model="basic_pitch", whisper_model="qwen3-asr-1.7b", transcription_engine="qwen3-asr")


def test_instrumental_only_export_keeps_midi_source_phase_separate():
    # The planner must not reuse a deliberately trimmed public stem export as
    # Basic Pitch input. The UI passes reuse_stems_for_midi=False unless all six
    # public 6s sources were requested.
    plan = build_pipeline_plan(
        ["stems", "midi"], stem_model="htdemucs_6s", reuse_stems_for_midi=False
    )
    assert [stage.stage_id for stage in plan] == ["stems", "midi_stems", "midi"]
