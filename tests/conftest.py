"""全局测试环境。

关闭"任务脚本依赖自动安装"：CI 只装 requirements.txt + requirements-dev.txt
（不含 coin11-tb 的 torch/easyocr/opencv 等重型依赖，约 1.5 GB），若不关闭，
任务引擎单测在首次执行脚本时就会触发一次真实的全量下载。

需要针对安装逻辑本身写测试时，用 monkeypatch 把 RUNTIME_DEPS_AUTO_INSTALL
改回 "1" 并调用 get_settings.cache_clear()（见 test_runtime_deps.py）。
"""

import os
import tempfile

import pytest

os.environ["RUNTIME_DEPS_AUTO_INSTALL"] = "0"

# 网络与加速设置：默认写到系统临时目录，避免单测读写工作区里的
# network_settings.json（那会污染用户真实配置，也会让测试结果依赖本机设置）。
os.environ.setdefault(
    "NETWORK_SETTINGS_FILE",
    os.path.join(tempfile.gettempdir(), f"coin11-test-network-{os.getpid()}.json"),
)


@pytest.fixture(autouse=True)
def _isolate_auto_task_history(tmp_path, monkeypatch):
    """每个用例使用独立的当日完成记录文件，避免污染真实配置或互相串数据。"""
    monkeypatch.setenv("AUTO_TASK_HISTORY_FILE", str(tmp_path / "auto_task_history.json"))
    yield
