from tools.pyinstaller_asset_policy import (
    without_faster_whisper_vad_model,
    without_onnxruntime_sample_graphs,
)
from tools.model_asset_guard import inspect_pyinstaller_toc


def test_faster_whisper_silero_weight_is_removed_but_other_assets_remain():
    entries = [
        ("faster_whisper/assets/silero_vad_v6.onnx", r"C:\venv\Lib\site-packages\faster_whisper\assets\silero_vad_v6.onnx", "DATA"),
        ("faster_whisper/assets/example.json", r"C:\venv\Lib\site-packages\faster_whisper\assets\example.json", "DATA"),
    ]
    filtered = without_faster_whisper_vad_model(entries)
    assert [entry[0] for entry in filtered] == ["faster_whisper/assets/example.json"]
    assert inspect_pyinstaller_toc(filtered, section="datas") == []


def test_onnxruntime_demo_graphs_are_removed_without_whitelisting_models():
    entries = [
        ("onnxruntime/datasets/logreg_iris.onnx", r"C:\venv\Lib\site-packages\onnxruntime\datasets\logreg_iris.onnx", "DATA"),
        ("onnxruntime/datasets/mul_1.onnx", r"C:\venv\Lib\site-packages\onnxruntime\datasets\mul_1.onnx", "DATA"),
        ("onnxruntime/datasets/sigmoid.onnx", r"C:\venv\Lib\site-packages\onnxruntime\datasets\sigmoid.onnx", "DATA"),
        ("onnxruntime/capi/onnxruntime_providers_shared.dll", r"C:\venv\Lib\site-packages\onnxruntime\capi\onnxruntime_providers_shared.dll", "BINARY"),
    ]
    filtered = without_onnxruntime_sample_graphs(entries)
    assert [entry[0] for entry in filtered] == ["onnxruntime/capi/onnxruntime_providers_shared.dll"]
    assert inspect_pyinstaller_toc(filtered, section="datas") == []


def test_remaining_onnx_model_is_still_blocked():
    model = ("app/models/actual.onnx", r"C:\build\app\models\actual.onnx", "DATA")
    assert inspect_pyinstaller_toc([model], section="datas")
