"""运行数据隔离、旧版迁移与 Docker 持久卷兼容。"""

import json

import pytest

from app.core import data_paths as paths
from app.services.auto_task_history import AutoTaskHistory
from app.services.auto_task_settings import AutoTaskSettings
from app.services.network_settings import NetworkSettingsStore
from app.services.task_history import RunHistory
from app.services.update_settings import UpdateSettingsStore


@pytest.fixture()
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    for key in ("COIN11_DATA_DIR", *paths.FILES.values()):
        monkeypatch.delenv(key, raising=False)
    return tmp_path


def test_fresh_writes_use_data(root):
    AutoTaskSettings().set_auto_tasks(["sample.py"])
    AutoTaskHistory().record_completed("one", "sample.py")
    NetworkSettingsStore().save({})
    UpdateSettingsStore().save("", "main")
    history = RunHistory()
    history.load()
    assert history.path == root / "data/task_runs.json"
    assert not list(root.glob("*.json"))
    assert {p.name for p in (root / "data").glob("*.json")} == set(paths.FILES) - {"task_runs.json"}


def test_migrate_once_preserves_files(root):
    for name in paths.FILES:
        (root / name).write_bytes(b"{}")
    (root / "task_runs.json").write_bytes(b"[]")
    (root / "auto_task_settings.json").write_bytes(b'{"auto_tasks":["old.py"]}')
    (root / "unrelated.json").write_bytes(b"{}")
    (root / "studio").mkdir()
    (root / "studio/example.json").write_bytes(b"[]")
    (root / "data").mkdir()
    conflict = root / "data/network_settings.json"
    conflict.write_bytes(b'{"existing":true}')
    migrated = paths.migrate_legacy_data()
    assert set(migrated) == (set(paths.FILES) - {conflict.name}) | {"studio/example.json"}
    assert not (root / "data/unrelated.json").exists()
    assert paths.studio_dir().joinpath("example.json").read_bytes() == b"[]"
    store = AutoTaskSettings()
    assert store.get_auto_tasks() == ["old.py"]
    store.set_auto_tasks(["new.py"])
    assert paths.migrate_legacy_data() == []
    assert json.loads((root / "auto_task_settings.json").read_bytes())["auto_tasks"] == ["old.py"]
    assert AutoTaskSettings().get_auto_tasks() == ["new.py"]
    assert conflict.read_bytes() == b'{"existing":true}'


def test_existing_volume_and_file_overrides(root, monkeypatch):
    volume = root / "mounted"
    volume.mkdir()
    (volume / "auto_task_settings.json").write_bytes(b'{"auto_tasks":["mounted.py"]}')
    (root / "update_settings.json").write_bytes(b"{}")
    monkeypatch.setenv("COIN11_DATA_DIR", str(volume))
    assert paths.migrate_legacy_data() == []
    assert AutoTaskSettings().get_auto_tasks() == ["mounted.py"]
    for name in paths.FILES:
        assert paths.data_file(name) == volume / name
    store = UpdateSettingsStore()
    store.save("", "main")
    monkeypatch.setenv("UPDATE_SETTINGS_FILE", "custom/other.json")
    assert store.branch == ""
    store.save("", "dev")
    assert (root / "custom/other.json").is_file()
    assert json.loads((volume / "update_settings.json").read_bytes())["branch"] == "main"


def test_dotenv_and_process_priority(root, monkeypatch):
    (root / ".env").write_text(
        "COIN11_DATA_DIR=local\nAUTO_TASK_SETTINGS_FILE=legacy/settings.json\n", encoding="utf-8"
    )
    assert paths.data_file("network_settings.json") == root / "local/network_settings.json"
    assert paths.data_file("task_runs.json") == root / "legacy/task_runs.json"
    monkeypatch.setenv("COIN11_DATA_DIR", "other")
    monkeypatch.setenv("AUTO_TASK_HISTORY_FILE", "custom/history.json")
    assert paths.data_file("network_settings.json") == root / "other/network_settings.json"
    assert paths.data_file("task_runs.json") == root / "custom/task_runs.json"
    monkeypatch.setenv("TASK_RUNS_FILE", "override.json")
    assert paths.data_file("task_runs.json") == root / "override.json"
