"""自动任务「当日完成」记录测试"""

import json

from app.services.auto_task_history import AutoTaskHistory, _history_file


def test_record_is_per_device_and_per_script(monkeypatch, tmp_path):
    """完成记录按设备 + 脚本区分，重复记录幂等"""
    path = tmp_path / "history.json"
    monkeypatch.setenv("AUTO_TASK_HISTORY_FILE", str(path))
    history = AutoTaskHistory()

    assert not history.is_completed_today("dev-a", "a.py")
    assert history.record_completed("dev-a", "a.py") is True
    assert history.record_completed("dev-a", "a.py") is False
    assert history.is_completed_today("dev-a", "a.py")
    assert not history.is_completed_today("dev-b", "a.py")
    assert not history.is_completed_today("dev-a", "b.py")

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert list(payload) == [history._today()]
    assert payload[history._today()]["dev-a"] == ["a.py"]


def test_persists_across_restart(monkeypatch, tmp_path):
    """新实例（模拟后端重启）仍能看到同一天的完成记录"""
    path = tmp_path / "history.json"
    monkeypatch.setenv("AUTO_TASK_HISTORY_FILE", str(path))
    AutoTaskHistory().record_completed("dev", "x.py")

    restarted = AutoTaskHistory()
    assert restarted.is_completed_today("dev", "x.py")


def test_expires_on_next_day(monkeypatch, tmp_path):
    """跨天后旧记录失效，且写回时淘汰旧日期"""
    path = tmp_path / "history.json"
    monkeypatch.setenv("AUTO_TASK_HISTORY_FILE", str(path))
    history = AutoTaskHistory()
    history.record_completed("dev", "x.py")

    monkeypatch.setattr(history, "_today", lambda: "2099-01-01")
    assert not history.is_completed_today("dev", "x.py")
    history.record_completed("dev", "y.py")

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert list(payload) == ["2099-01-01"], "旧日期应被淘汰"
    assert payload["2099-01-01"]["dev"] == ["y.py"]


def test_default_file_follows_settings_file(monkeypatch, tmp_path):
    """未显式指定时，完成记录与自动任务配置同目录（Docker 下为 /app/data）"""
    monkeypatch.delenv("AUTO_TASK_HISTORY_FILE", raising=False)
    monkeypatch.setenv("AUTO_TASK_SETTINGS_FILE", str(tmp_path / "auto_task_settings.json"))
    assert _history_file() == str(tmp_path / "auto_task_history.json")
