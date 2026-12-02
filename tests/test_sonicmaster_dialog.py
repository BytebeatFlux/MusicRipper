from __future__ import annotations

import ast
from pathlib import Path


def test_sonicmaster_dialog_does_not_pass_wraplength_to_checkbox() -> None:
    source = Path(__file__).parents[1] / "ui" / "app.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_checkbox = (
            isinstance(func, ast.Attribute)
            and func.attr == "CTkCheckBox"
            and isinstance(func.value, ast.Attribute)
            and func.value.attr == "ctk"
        )
        if is_checkbox:
            assert all(keyword.arg != "wraplength" for keyword in node.keywords)
