import json

import pytest

from colabconnect.paths import portable_data_dir


def layout(root, config="UserData/config"):
    engine = root / "_cyinstall"
    engine.mkdir()
    (engine / "portable.json").write_text(json.dumps({"portable_format": 1, "app_id": "mrmybal.cycolabconnect"}))
    (engine / "app-install.json").write_text(json.dumps({"app_id": "mrmybal.cycolabconnect", "portable": True,
        "install_dir": ".", "paths": {"config": config}}))


def test_portable_paths_follow_a_moved_copy(tmp_path):
    first = tmp_path / "first"
    first.mkdir()
    layout(first)
    assert portable_data_dir(first) == first / "UserData/config"
    moved = tmp_path / "moved"
    first.rename(moved)
    assert portable_data_dir(moved) == moved / "UserData/config"


@pytest.mark.parametrize("path", ["../outside", ".", "_cyinstall/state"])
def test_portable_paths_reject_escape_and_engine_overlap(tmp_path, path):
    layout(tmp_path, path)
    with pytest.raises(RuntimeError, match="portable layout"):
        portable_data_dir(tmp_path)


def test_regular_installation_keeps_home_storage(tmp_path):
    assert portable_data_dir(tmp_path) is None


def test_portable_marker_requires_matching_receipt(tmp_path):
    layout(tmp_path)
    (tmp_path / "_cyinstall/app-install.json").write_text('{"app_id":"other.app"}')
    with pytest.raises(RuntimeError):
        portable_data_dir(tmp_path)
