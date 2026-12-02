from core.hardware import recommended_demucs_provider


def test_auto_prefers_available_directml_and_stem_worker_has_cpu_fallback():
    assert recommended_demucs_provider(
        ["AMD Radeon 780M Graphics"],
        ["DmlExecutionProvider", "CPUExecutionProvider"],
    ) == "dml"


def test_auto_uses_cuda_when_directml_is_not_available():
    assert recommended_demucs_provider(
        ["NVIDIA GeForce RTX"],
        ["CUDAExecutionProvider", "CPUExecutionProvider"],
    ) == "cuda"


def test_no_accelerator_uses_cpu():
    assert recommended_demucs_provider(["AMD Radeon 780M"], ["CPUExecutionProvider"]) == "cpu"
