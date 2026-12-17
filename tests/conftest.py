"""全局测试环境。

关闭"任务脚本依赖自动安装"：CI 只装 requirements.txt + requirements-dev.txt
（不含 coin11-tb 的 torch/easyocr/opencv 等重型依赖，约 1.5 GB），若不关闭，
任务引擎单测在首次执行脚本时就会触发一次真实的全量下载。

需要针对安装逻辑本身写测试时，用 monkeypatch 把 RUNTIME_DEPS_AUTO_INSTALL
改回 "1" 并调用 get_settings.cache_clear()（见 test_runtime_deps.py）。
"""

import os
import tempfile
from pathlib import Path

import pytest

os.environ["RUNTIME_DEPS_AUTO_INSTALL"] = "0"

# pytest 使用独立编号目录，避免多个测试进程复用文件或清理彼此的目录。
_TEMP_ROOT = Path(__file__).resolve().parents[1] / ".test-tmp"
_TEMP_ROOT.mkdir(exist_ok=True)
os.environ.setdefault("PYTEST_DEBUG_TEMPROOT", str(_TEMP_ROOT))


@pytest.fixture(autouse=True)
def _isolate_runtime_files(tmp_path, monkeypatch):
    """临时启动器、子进程临时文件及运行记录均放入单个用例的目录。"""
    # tempfile 会缓存首次解析结果，仅设置 TEMP/TMP 无法改变已缓存的路径。
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    for key in ("TEMP", "TMP", "TMPDIR"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("COIN11_DATA_DIR", str(tmp_path))
    for key in ("AUTO_TASK_SETTINGS_FILE", "UPDATE_SETTINGS_FILE", "TASK_RUNS_FILE"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("NETWORK_SETTINGS_FILE", str(tmp_path / "network_settings.json"))
    monkeypatch.setenv("AUTO_TASK_HISTORY_FILE", str(tmp_path / "auto_task_history.json"))
    yield
