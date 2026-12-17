"""应用运行数据的路径和旧版根目录文件迁移。"""

import logging
import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger(__name__)

FILES = {
    "auto_task_settings.json": "AUTO_TASK_SETTINGS_FILE",
    "auto_task_history.json": "AUTO_TASK_HISTORY_FILE",
    "network_settings.json": "NETWORK_SETTINGS_FILE",
    "update_settings.json": "UPDATE_SETTINGS_FILE",
    "task_runs.json": "TASK_RUNS_FILE",
}


@lru_cache
def _dotenv(root: Path) -> dict[str, str | None]:
    return dotenv_values(root / ".env", encoding="utf-8")


def _override(key: str) -> Path | None:
    value = os.environ.get(key, _dotenv(ROOT).get(key))
    if not value:
        return None
    return ROOT / Path(value).expanduser()


def data_dir() -> Path:
    return _override("COIN11_DATA_DIR") or ROOT / "data"


def data_file(name: str) -> Path:
    explicit = _override(FILES[name])
    if explicit:
        return explicit
    # 旧部署单独指定自动任务配置时，继续在它旁边保存历史和工作台规则。
    if name == "auto_task_history.json":
        return data_file("auto_task_settings.json").with_name(name)
    if name == "task_runs.json":
        return data_file("auto_task_history.json").with_name(name)
    return data_dir() / name


def studio_dir() -> Path:
    return data_file("auto_task_history.json").parent / "studio"


def migrate_legacy_data() -> list[str]:
    """只为默认目录补齐旧数据。显式路径、现有目标及原文件均不修改。"""
    target = data_dir()
    if target != ROOT / "data":
        return []

    names = [name for name in FILES if data_file(name) == target / name]
    if studio_dir() == target / "studio" and not (ROOT / "studio").is_symlink():
        names.extend(f"studio/{p.name}" for p in (ROOT / "studio").glob("*.json"))

    copied = []
    for name in names:
        src, dst = ROOT / name, target / name
        if not src.is_file() or src.is_symlink() or dst.exists():
            continue
        content = src.read_bytes()
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            stream = dst.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(content)
        except OSError:
            dst.unlink(missing_ok=True)
            raise
        copied.append(name)
        logger.info("已导入旧版数据 %s，保留原文件", name)
    return copied


if __name__ == "__main__":
    print(f"数据目录 {data_dir()}")
    print(f"已复制 {len(migrate_legacy_data())} 个旧文件，未覆盖已有数据")
