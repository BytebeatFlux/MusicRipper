from core.model_cleanup import find_obsolete_models, remove_obsolete_models, size_label


def _make(root, *parts, size=1000):
    folder = root.joinpath(*parts)
    folder.mkdir(parents=True)
    (folder / "w.pt").write_bytes(b"x" * size)
    return folder


def test_find_and_remove_only_known_obsolete_folders(tmp_path):
    _make(tmp_path, "Mastering", "Experimental", "ITO-Master", size=2000)
    _make(tmp_path, "Mastering", "Experimental", "SIREN-MASTER", size=500)
    keep_whisper = _make(tmp_path, "Whisper", "Medium")
    keep_other = _make(tmp_path, "Mastering", "Experimental", "MeinEigenesModell")
    items = find_obsolete_models(tmp_path)
    assert {i.name for i in items} == {"ITO-Master", "SIREN-MASTER"}
    assert sum(i.size_bytes for i in items) == 2500
    freed, errors = remove_obsolete_models(tmp_path, items)
    assert freed == 2500 and errors == []
    assert keep_whisper.exists() and keep_other.exists()          # fremde Ordner bleiben unberührt
    assert not (tmp_path / "Mastering" / "Experimental" / "ITO-Master").exists()


def test_cleanup_refuses_foreign_paths_and_removes_empty_shells(tmp_path):
    from core.model_cleanup import ObsoleteModel
    outside = tmp_path / "wichtig"
    outside.mkdir()
    (outside / "daten.txt").write_text("nicht löschen")
    freed, errors = remove_obsolete_models(tmp_path / "models", [ObsoleteModel("Böse", outside, 10)])
    assert freed == 0 and errors and (outside / "daten.txt").exists()
    _make(tmp_path / "m2", "Mastering", "Experimental", "ITO-Master-ONNX")
    remove_obsolete_models(tmp_path / "m2")
    assert not (tmp_path / "m2" / "Mastering").exists()            # leere Hülle entfernt


def test_size_label():
    assert size_label(700 * 1024 * 1024) == "700 MB" and size_label(int(0.69 * 1024 ** 3)).endswith("MB")
    assert size_label(2 * 1024 ** 3) == "2.00 GB"
