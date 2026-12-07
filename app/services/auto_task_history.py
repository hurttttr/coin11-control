"""自动任务「当日完成」记录

自动分配的任务今日执行成功后，设备今日再次连接时不再重复分配同一个脚本。
记录按 (设备 serial, 脚本名) 落盘到 JSON，默认与 auto_task_settings.json 同目录
（Docker 下即 /app/data），因此后端重启 / 容器重建后同一天仍然生效；
跨天自动作废，不需要手动清理。

可用 AUTO_TASK_HISTORY_FILE 显式指定文件路径（测试隔离用）。
"""

import json
import logging
import os
from datetime import date

logger = logging.getLogger(__name__)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _history_file() -> str:
    """运行时解析路径：Docker / 测试会在进程启动后设置环境变量，import 期固化会读错位置。"""
    explicit = os.environ.get("AUTO_TASK_HISTORY_FILE")
    if explicit:
        return explicit
    settings_file = os.environ.get("AUTO_TASK_SETTINGS_FILE")
    if settings_file:
        return os.path.join(
            os.path.dirname(os.path.abspath(settings_file)), "auto_task_history.json"
        )
    return os.path.join(_PROJECT_ROOT, "auto_task_history.json")


class AutoTaskHistory:
    """当日完成记录（内存中缓存，落盘持久化；只保留当天数据）"""

    def __init__(self):
        # 日期 -> 无法跨天复用，缓存按当天日期失效
        self._cache: dict[str, set[str]] | None = None  # serial -> 今日已完成的脚本名
        self._cache_path: str | None = None
        self._cache_day: str | None = None

    @staticmethod
    def _today() -> str:
        return date.today().isoformat()

    def _load(self) -> dict[str, set[str]]:
        path = _history_file()
        day = self._today()
        if self._cache is not None and self._cache_path == path and self._cache_day == day:
            return self._cache

        data: dict[str, set[str]] = {}
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                state = raw.get(day, {}) if isinstance(raw, dict) else {}
                if isinstance(state, dict):
                    for serial, scripts in state.items():
                        if isinstance(scripts, list):
                            data[str(serial)] = {str(s) for s in scripts}
            except (json.JSONDecodeError, OSError, ValueError):
                data = {}
        self._cache = data
        self._cache_path = path
        self._cache_day = day
        return data

    def is_completed_today(self, device_id: str, script_name: str) -> bool:
        """该设备今日是否已成功执行过指定脚本"""
        return script_name in self._load().get(device_id, set())

    def record_completed(self, device_id: str, script_name: str) -> bool:
        """记录一次成功完成，返回是否为新增记录。写入失败时仍保留内存记录。"""
        data = self._load()
        scripts = data.setdefault(device_id, set())
        if script_name in scripts:
            return False
        scripts.add(script_name)

        path, day = self._cache_path, self._cache_day
        try:
            parent = os.path.dirname(path or "")
            if parent:
                os.makedirs(parent, exist_ok=True)
            # 只写当天数据，旧日期随下一次写入自然淘汰
            payload = {day: {serial: sorted(names) for serial, names in data.items()}}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logger.warning("保存自动任务当日完成记录失败 %s: %s", path, e)
        return True


# 全局单例
auto_task_history = AutoTaskHistory()
