"""执行历史只存摘要，同一时间最多一个写盘任务。"""

import asyncio
import json
import logging
import os
from collections import deque
from datetime import datetime
from pathlib import Path

from app.core.data_paths import data_file

logger = logging.getLogger(__name__)


class RunHistory:
    def __init__(self, limit: int = 500):
        self.rows: deque[dict] = deque(maxlen=limit)
        self.path: Path | None = None
        self._writer: asyncio.Task | None = None
        self._dirty = False

    def load(self) -> None:
        self.path = data_file("task_runs.json")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
                raise ValueError("记录格式错误")
            self.rows.clear()
            self.rows.extend(data)
        except FileNotFoundError:
            self.rows.clear()
        except (OSError, ValueError):
            logger.warning("无法读取任务历史", exc_info=True)

    def record(self, task) -> None:
        start = datetime.fromisoformat(task.started_at)
        end = datetime.fromisoformat(task.finished_at)
        self.rows.appendleft({
            "device_id": task.device_id, "script_name": task.script_name,
            "status": task.status, "finished_at": task.finished_at,
            "duration": max(0, round((end - start).total_seconds(), 3)),
            "attempt": task.run_count,
        })
        if self.path:
            self._dirty = True
            if not self._writer or self._writer.done():
                self._writer = asyncio.create_task(self._save())

    @staticmethod
    def _write(path: Path, rows: list[dict]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)

    async def _save(self) -> None:
        while self._dirty and self.path:
            self._dirty = False
            try:
                await asyncio.to_thread(self._write, self.path, list(self.rows))
            except OSError:
                logger.warning("任务历史保存失败，当前记录仍在内存中", exc_info=True)

    async def flush(self) -> None:
        if self._writer:
            await self._writer
