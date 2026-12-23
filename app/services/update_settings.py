"""版本管理设置 —— 任务脚本仓库地址与跟踪分支的持久化配置。

与 auto_task_settings 同构：JSON 文件 + 进程内缓存。
Docker 部署必须把文件放在持久卷（默认 /app/data/update_settings.json），
否则重建容器后用户在页面上配置的仓库地址会丢失。
"""

import json
import logging
import os
import re
from typing import Any
from urllib.parse import urlparse

from app.core.data_paths import data_file

logger = logging.getLogger(__name__)

# git@github.com:owner/repo.git 这类 scp 风格地址
_SCP_LIKE_RE = re.compile(r"^[\w.-]+@[\w.-]+:[\w./~-]+$")
# 分支名：不允许以 - 开头（会被 git 当成选项），不允许 .. / 结尾斜杠 / .lock
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,255}$")

DEFAULT_AUTO_SYNC_ENABLED = False
DEFAULT_AUTO_SYNC_INTERVAL_MINUTES = 60
MIN_AUTO_SYNC_INTERVAL_MINUTES = 10
MAX_AUTO_SYNC_INTERVAL_MINUTES = 10080  # 7 天


class UpdateSettingsError(ValueError):
    """仓库地址或分支不合法"""


def normalize_repo_url(raw: str) -> str:
    """校验并规范化仓库地址；空串表示"使用 .env 默认值"。

    只接受 http(s)://、ssh://、git@host:path 三种形式：
    - 拒绝 file:// / ext:: 等可读写本地文件或执行命令的协议
    - 拒绝以 - 开头的值（git 会把它解析成命令行选项）
    """
    url = (raw or "").strip()
    if not url:
        return ""
    if any(ch.isspace() for ch in url):
        raise UpdateSettingsError("仓库地址不能包含空白字符")
    if url.startswith("-"):
        raise UpdateSettingsError("仓库地址不合法")
    if _SCP_LIKE_RE.match(url):
        return url

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https", "ssh"):
        raise UpdateSettingsError(
            "仅支持 https://、http://、ssh:// 或 git@host:path 形式的仓库地址"
        )
    if not parsed.netloc or not parsed.path.strip("/"):
        raise UpdateSettingsError("仓库地址缺少主机名或仓库路径")
    return url


def normalize_branch(raw: str) -> str:
    """校验分支名；空串表示自动探测远端默认分支。"""
    branch = (raw or "").strip()
    if not branch:
        return ""
    if (
        not _BRANCH_RE.match(branch)
        or ".." in branch
        or "//" in branch
        or branch.endswith("/")
        or branch.endswith(".lock")
    ):
        raise UpdateSettingsError("分支名不合法（例如含 ..、首字符为 . 或 -）")
    return branch


def normalize_auto_sync_enabled(raw: Any) -> bool:
    """校验定时同步开关；仅接受布尔值。"""
    if isinstance(raw, bool):
        return raw
    raise UpdateSettingsError("定时同步开关必须是布尔值")


def normalize_auto_sync_interval(raw: Any) -> int:
    """校验定时同步间隔（分钟），限制在合理区间避免频繁请求或溢出。"""
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise UpdateSettingsError("同步间隔必须是整数（分钟）")
    if raw < MIN_AUTO_SYNC_INTERVAL_MINUTES or raw > MAX_AUTO_SYNC_INTERVAL_MINUTES:
        raise UpdateSettingsError(
            f"同步间隔必须在 {MIN_AUTO_SYNC_INTERVAL_MINUTES}~{MAX_AUTO_SYNC_INTERVAL_MINUTES} 分钟之间"
        )
    return raw


class UpdateSettingsStore:
    """仓库地址 / 分支 / 定时自动同步配置的读写"""

    def __init__(self) -> None:
        self._cache: dict[str, Any] | None = None
        self._cache_path: str | None = None

    @staticmethod
    def _defaults() -> dict[str, Any]:
        return {
            "repo_url": "",
            "branch": "",
            "auto_sync_enabled": DEFAULT_AUTO_SYNC_ENABLED,
            "auto_sync_interval_minutes": DEFAULT_AUTO_SYNC_INTERVAL_MINUTES,
        }

    def _load(self) -> dict[str, Any]:
        path = str(data_file("update_settings.json"))
        if self._cache is not None and self._cache_path == path:
            return self._cache

        data = self._defaults()
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    data = {
                        "repo_url": normalize_repo_url(str(raw.get("repo_url") or "")),
                        "branch": normalize_branch(str(raw.get("branch") or "")),
                        "auto_sync_enabled": (
                            normalize_auto_sync_enabled(raw["auto_sync_enabled"])
                            if "auto_sync_enabled" in raw
                            else DEFAULT_AUTO_SYNC_ENABLED
                        ),
                        "auto_sync_interval_minutes": (
                            normalize_auto_sync_interval(raw["auto_sync_interval_minutes"])
                            if "auto_sync_interval_minutes" in raw
                            else DEFAULT_AUTO_SYNC_INTERVAL_MINUTES
                        ),
                    }
            except (json.JSONDecodeError, OSError, UpdateSettingsError) as e:
                # 配置损坏不应该让版本管理整体不可用：告警并回退默认值
                logger.warning("读取版本设置失败，回退默认值: %s", e)
        self._cache_path = path
        self._cache = data
        return data

    def get(self) -> dict[str, Any]:
        return dict(self._load())

    @property
    def repo_url(self) -> str:
        return str(self._load()["repo_url"])

    @property
    def branch(self) -> str:
        return str(self._load()["branch"])

    @property
    def auto_sync_enabled(self) -> bool:
        return bool(self._load().get("auto_sync_enabled", DEFAULT_AUTO_SYNC_ENABLED))

    @property
    def auto_sync_interval_minutes(self) -> int:
        raw = self._load().get("auto_sync_interval_minutes", DEFAULT_AUTO_SYNC_INTERVAL_MINUTES)
        return int(raw)

    def save(
        self,
        repo_url: str,
        branch: str,
        *,
        auto_sync_enabled: bool | None = None,
        auto_sync_interval_minutes: int | None = None,
    ) -> dict[str, Any]:
        """校验并原子写入配置（先写临时文件再 replace，避免半截 JSON）。

        auto_sync_* 参数传 None 时保留当前已保存的值，兼容只改仓库/分支的调用方。
        """
        current = self._load()
        enabled_val = (
            bool(current.get("auto_sync_enabled", DEFAULT_AUTO_SYNC_ENABLED))
            if auto_sync_enabled is None
            else normalize_auto_sync_enabled(auto_sync_enabled)
        )
        interval_val = (
            int(current.get("auto_sync_interval_minutes", DEFAULT_AUTO_SYNC_INTERVAL_MINUTES))
            if auto_sync_interval_minutes is None
            else normalize_auto_sync_interval(auto_sync_interval_minutes)
        )
        payload: dict[str, Any] = {
            "repo_url": normalize_repo_url(repo_url),
            "branch": normalize_branch(branch),
            "auto_sync_enabled": enabled_val,
            "auto_sync_interval_minutes": interval_val,
        }
        path = str(data_file("update_settings.json"))
        directory = os.path.dirname(path)
        try:
            if directory:
                os.makedirs(directory, exist_ok=True)
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except OSError as e:
            # 写盘失败时不留下与磁盘不一致的内存缓存
            self._cache = None
            raise UpdateSettingsError(f"保存版本设置失败: {e}") from e
        self._cache_path = path
        self._cache = payload
        return dict(payload)

    def reset_cache(self) -> None:
        """仅用于测试 / 外部修改文件后强制重读"""
        self._cache = None


# 全局单例
update_settings = UpdateSettingsStore()
