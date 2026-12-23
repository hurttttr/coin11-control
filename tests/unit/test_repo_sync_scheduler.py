"""repo_sync_scheduler 单元测试 — 验证跳过条件、自动触发拉取、错误处理与配置变更唤醒。"""

import asyncio

from app.services import git_ops
from app.services import repo_sync_scheduler as mod
from app.services.repo_sync_scheduler import RepoSyncScheduler
from app.services.update_settings import update_settings


async def test_run_once_skips_when_not_git_repo(monkeypatch):
    monkeypatch.setattr(git_ops, "is_git_repo", lambda path: False)
    sched = RepoSyncScheduler()
    snap = await sched.run_once()
    assert snap["last_status"] == "skipped"
    assert "Git 仓库" in snap["last_message"]
    assert snap["last_run_at"] is not None


async def test_run_once_skips_when_task_running(monkeypatch):
    monkeypatch.setattr(git_ops, "is_git_repo", lambda path: True)
    monkeypatch.setattr(mod.task_engine, "has_any_running", lambda: True)
    sched = RepoSyncScheduler()
    snap = await sched.run_once()
    assert snap["last_status"] == "skipped"
    assert "任务正在执行" in snap["last_message"]


async def test_run_once_skips_when_update_already_running(monkeypatch):
    monkeypatch.setattr(git_ops, "is_git_repo", lambda path: True)
    monkeypatch.setattr(mod.task_engine, "has_any_running", lambda: False)
    monkeypatch.setattr(
        mod.update_job_manager.__class__,
        "running",
        property(lambda self: True),
    )
    sched = RepoSyncScheduler()
    snap = await sched.run_once()
    assert snap["last_status"] == "skipped"
    assert "已有更新任务" in snap["last_message"]


async def test_run_once_triggers_auto_pull_and_records_success(monkeypatch):
    monkeypatch.setattr(git_ops, "is_git_repo", lambda path: True)
    monkeypatch.setattr(mod.task_engine, "has_any_running", lambda: False)
    calls: list[tuple[str, str]] = []

    async def fake_start(mode="pull", *, trigger="manual"):
        calls.append((mode, trigger))
        mod.update_job_manager._task = asyncio.create_task(asyncio.sleep(0))
        return {"started": True, "reason": "", "job": {}}

    monkeypatch.setattr(mod.update_job_manager, "start", fake_start)
    monkeypatch.setattr(
        mod.update_job_manager,
        "snapshot",
        lambda: {
            "status": "success",
            "commits_pulled": 2,
            "message": "更新完成：aaaa → bbbb（2 个提交）",
        },
    )

    sched = RepoSyncScheduler()
    snap = await sched.run_once()
    assert calls == [("pull", "auto")]
    assert snap["last_status"] == "success"
    assert snap["last_commits_pulled"] == 2
    assert "2 个提交" in snap["last_message"]
    assert snap["running"] is False


async def test_notify_settings_changed_updates_next_run(tmp_path, monkeypatch):
    settings_file = tmp_path / "update_settings.json"
    monkeypatch.setenv("UPDATE_SETTINGS_FILE", str(settings_file))
    update_settings.reset_cache()

    sched = RepoSyncScheduler()
    update_settings.save("", "", auto_sync_enabled=True, auto_sync_interval_minutes=30)
    sched.notify_settings_changed()
    assert sched.snapshot()["next_run_at"] is not None

    update_settings.save("", "", auto_sync_enabled=False, auto_sync_interval_minutes=30)
    sched.notify_settings_changed()
    assert sched.snapshot()["next_run_at"] is None
    update_settings.reset_cache()
