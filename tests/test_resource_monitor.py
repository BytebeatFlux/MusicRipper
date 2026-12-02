from core import resource_monitor


def _snapshot(available):
    return resource_monitor.ResourceSnapshot(
        total_ram_gb=32.0,
        available_ram_gb=available,
        used_ram_gb=32.0 - available,
        ram_percent=(32.0 - available) / 32.0 * 100.0,
        logical_cores=16,
        onnx_providers=("DmlExecutionProvider", "CPUExecutionProvider"),
        directml_available=True,
        cuda_available=False,
        gpu_memory_gb=None,
        gpu_memory_note="shared RAM",
    )


def test_directml_preflight_allows_gpu_when_ram_headroom_is_sufficient(monkeypatch):
    monkeypatch.setattr(resource_monitor, "snapshot", lambda: _snapshot(20.0))
    allowed, message, state = resource_monitor.directml_demucs_preflight("htdemucs_ft", reserve_gb=6)
    assert allowed is True
    assert "Speicherprüfung bestanden" in message
    assert state.available_ram_gb == 20.0


def test_directml_preflight_falls_back_without_lowering_model_quality(monkeypatch):
    monkeypatch.setattr(resource_monitor, "snapshot", lambda: _snapshot(8.0))
    allowed, message, state = resource_monitor.directml_demucs_preflight("htdemucs_ft", reserve_gb=6)
    assert allowed is False
    assert "Dasselbe Modell läuft auf CPU" in message
    assert state.available_ram_gb == 8.0
