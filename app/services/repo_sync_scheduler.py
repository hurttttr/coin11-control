"""脚本仓库定时自动同步服务。

与 mdns_reconnect / auto_task_runner 同构：后台 asyncio 循环，默认关闭，
在「脚本仓库」页开启并设置间隔（分钟）后立即生效，无需重启后端。

同步动作复用 update_job_manager.start("pull", trigger="auto")：
- 保留脏工作区保护、--ff-only 合并、阶段日志与 version_manager 状态刷新；
- 若当前有设备正在执行任务或已有手动更新在跑，本轮安全跳过，避免运行中替换脚本；
- 配置变更时通过 notify_settings_changed() 立即唤醒循环重算下次执行时间。
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from app.services import git_ops
from app.services.task_engine import task_engine
from app.services.update_job import update_job_manager
from app.services.update_settings import update_settings
from app.services.version_manager import version_manager

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class RepoSyncScheduler:
    """定时自动同步任务脚本仓库（幂等 start/stop）。"""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._wake: asyncio.Event | None = None
        self._running = False
        self._last_run_at: str | None = None
        self._next_run_at: datetime | None = None
        self._last_status = "idle"  # idle | running | success | skipped | error
        self._last_message = ""
        self._last_commits_pulled = 0

    def _event(self) -> asyncio.Event:
        if self._wake is None:
            self._wake = asyncio.Event()
        return self._wake

    def snapshot(self) -> dict:
        enabled = update_settings.auto_sync_enabled
        interval = update_settings.auto_sync_interval_minutes
        return {
            "enabled": enabled,
            "interval_minutes": interval,
            "running": self._running,
            "last_run_at": self._last_run_at,
            "next_run_at": (
                self._next_run_at.isoformat(timespec="seconds")
                if enabled and self._next_run_at is not None
                else None
            ),
            "last_status": self._last_status,
            "last_message": self._last_message,
            "last_commits_pulled": self._last_commits_pulled,
        }

    def notify_settings_changed(self) -> None:
        """配置变化后立即重算下次同步时间并唤醒等待循环。"""
        if update_settings.auto_sync_enabled:
            interval = update_settings.auto_sync_interval_minutes
            self._next_run_at = datetime.now() + timedelta(minutes=interval)
        else:
            self._next_run_at = None
        if self._wake is not None:
            self._wake.set()

    async def start(self) -> None:
        """启动后台定时同步循环（幂等）。"""
        if self._task is not None:
            return
        self._wake = asyncio.Event()
        if update_settings.auto_sync_enabled:
            interval = update_settings.auto_sync_interval_minutes
            self._next_run_at = datetime.now() + timedelta(minutes=interval)
        else:
            self._next_run_at = None
        self._task = asyncio.create_task(self._loop(), name="repo-sync-scheduler")
        logger.info(
            "脚本仓库定时同步已启动 (enabled=%s, interval=%smin)",
            update_settings.auto_sync_enabled,
            update_settings.auto_sync_interval_minutes,
        )

    async def stop(self) -> None:
        """停止后台定时同步循环（幂等）。"""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        self._running = False
        self._next_run_at = None
        self._wake = None
        logger.info("脚本仓库定时同步已停止")

    async def _loop(self, loop_count: int | None = None) -> None:
        """主循环。loop_count 仅供测试使用。"""
        iterations = 0
        wake = self._event()
        while loop_count is None or iterations < loop_count:
            if not update_settings.auto_sync_enabled:
                self._next_run_at = None
                wake.clear()
                await wake.wait()
                continue

            now = datetime.now()
            interval = update_settings.auto_sync_interval_minutes
            if self._next_run_at is None:
                self._next_run_at = now + timedelta(minutes=interval)

            remaining = (self._next_run_at - now).total_seconds()
            if remaining > 0:
                wake.clear()
                try:
                    await asyncio.wait_for(wake.wait(), timeout=remaining)
                except TimeoutError:
                    pass
                else:
                    # 配置变更唤醒：重新读取开关与 next_run_at
                    continue

            iterations += 1
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # 单轮失败不能让调度循环退出
                self._last_status = "error"
                self._last_message = f"自动同步异常: {e}"
                self._last_run_at = _now_iso()
                logger.warning("[repo-sync] %s", self._last_message)
            finally:
                if update_settings.auto_sync_enabled:
                    self._next_run_at = datetime.now() + timedelta(
                        minutes=update_settings.auto_sync_interval_minutes
                    )
                else:
                    self._next_run_at = None

    async def run_once(self) -> dict:
        """执行一轮同步检查与拉取，返回最新状态快照。"""
        repo = version_manager.repo_path
        if not git_ops.is_git_repo(repo):
            self._last_run_at = _now_iso()
            self._last_status = "skipped"
            self._last_message = "任务脚本目录不是 Git 仓库，跳过自动同步"
            self._last_commits_pulled = 0
            return self.snapshot()

        if update_job_manager.running:
            self._last_run_at = _now_iso()
            self._last_status = "skipped"
            self._last_message = "已有更新任务正在运行，跳过本轮自动同步"
            self._last_commits_pulled = 0
            return self.snapshot()

        if task_engine.has_any_running():
            self._last_run_at = _now_iso()
            self._last_status = "skipped"
            self._last_message = "有设备任务正在执行，本轮跳过自动同步"
            self._last_commits_pulled = 0
            logger.info("[repo-sync] %s", self._last_message)
            return self.snapshot()

        self._running = True
        self._last_status = "running"
        self._last_message = "正在自动同步脚本仓库"
        try:
            start_res = await update_job_manager.start("pull", trigger="auto")
            if not start_res.get("started"):
                self._last_run_at = _now_iso()
                self._last_status = "skipped"
                self._last_message = "已有更新任务正在运行，跳过本轮自动同步"
                self._last_commits_pulled = 0
                return self.snapshot()

            job_task = update_job_manager._task  # noqa: SLF001 - 等待本次自动触发的任务结束
            if job_task is not None:
                await job_task

            snap = update_job_manager.snapshot()
            self._last_run_at = _now_iso()
            if snap.get("status") == "success":
                pulled = int(snap.get("commits_pulled") or 0)
                self._last_status = "success"
                self._last_commits_pulled = pulled
                self._last_message = snap.get("message") or (
                    f"已同步 {pulled} 个提交" if pulled > 0 else "已是最新版本，无需更新"
                )
            else:
                self._last_status = "error"
                self._last_commits_pulled = 0
                self._last_message = snap.get("message") or "自动同步失败"
            logger.info("[repo-sync] %s: %s", self._last_status, self._last_message)
        finally:
            self._running = False
        return self.snapshot()


# 全局单例
repo_sync_scheduler = RepoSyncScheduler()
