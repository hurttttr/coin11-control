"""运行时依赖管理器单测（不联网、不真正安装）。

覆盖镜像瘦身的核心逻辑：
1. 关闭自动安装时不探测、不下载
2. 依赖已可导入（镜像 WITH_SCRIPT_DEPS=1 / 本地 uv 环境）→ 直接就绪
3. 缺少依赖 / 需求文件变化 → 触发安装（--target 到持久卷目录）
4. pip 失败 → 任务拿到 False，且冷却期内不重复下载
5. 并发任务只触发一次安装（单飞）
"""

import asyncio
import json
import os
import shutil
import sys
import time

import pytest

from app.core.config import get_settings
from app.services.runtime_deps import RuntimeDependencyManager

_WORKSPACE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_TEST_ROOT = os.path.join(_WORKSPACE, ".test-tmp", "unit")


@pytest.fixture()
def manager(monkeypatch):
    """独立临时依赖目录 + 需求文件，避免碰真实 py-deps/ 与网络"""
    base = os.path.join(_TEST_ROOT, f"deps_{os.getpid()}_{time.monotonic_ns()}")
    os.makedirs(base, exist_ok=True)
    req = os.path.join(base, "requirements-test.txt")
    with open(req, "w", encoding="utf-8") as f:
        f.write("numpy==2.5.3\n")

    monkeypatch.setenv("RUNTIME_DEPS_DIR", os.path.join(base, "deps"))
    monkeypatch.setenv("RUNTIME_DEPS_REQUIREMENTS", req)
    monkeypatch.setenv("RUNTIME_DEPS_AUTO_INSTALL", "1")
    monkeypatch.setenv("RUNTIME_DEPS_PIP_INDEX_URL", "")
    monkeypatch.delenv("RUNTIME_DEPS_EXTRA_REQUIREMENTS", raising=False)
    get_settings.cache_clear()
    try:
        yield RuntimeDependencyManager()
    finally:
        get_settings.cache_clear()
        shutil.rmtree(base, ignore_errors=True)


async def test_auto_install_disabled_skips_probe(manager, monkeypatch):
    """RUNTIME_DEPS_AUTO_INSTALL=0：假定镜像已内置依赖，连探测都不做"""
    monkeypatch.setenv("RUNTIME_DEPS_AUTO_INSTALL", "0")
    get_settings.cache_clear()

    probed = []

    async def fake_probe(**_kwargs):
        probed.append(1)
        return ["torch"]

    monkeypatch.setattr(manager, "probe", fake_probe)

    assert await manager.ensure() is True
    assert probed == [], "关闭自动安装时不应探测（否则测试/离线环境会误触发下载）"
    assert manager.snapshot()["status"] == "disabled"


async def test_ready_when_modules_importable(manager, monkeypatch):
    """镜像自带依赖 / 本地 uv 环境：探测通过即就绪，只记指纹不下载"""

    async def fake_probe(**_kwargs):
        return []

    monkeypatch.setattr(manager, "probe", fake_probe)

    logs: list[str] = []
    assert await manager.ensure(log=logs.append) is True

    snap = manager.snapshot()
    assert snap["status"] == "ready"
    assert snap["missing"] == []
    assert any("[依赖]" in line for line in logs)

    with open(manager.marker_path, encoding="utf-8") as f:
        marker = json.load(f)
    assert marker["source"] == "preinstalled"
    assert marker["fingerprint"] == manager._fingerprint()


async def test_install_when_deps_missing(manager, monkeypatch):
    """缺少依赖 → 安装到 --target 目录，并写入 install 指纹"""

    calls = {"n": 0}

    async def fake_probe(**_kwargs):
        # 探测 -> 缺依赖；安装后再探测 -> 齐全
        calls["n"] += 1
        return ["torch", "cv2"] if calls["n"] == 1 else []

    pip_calls: list[list[str]] = []

    async def fake_pip(args):
        pip_calls.append(args)
        return 0

    monkeypatch.setattr(manager, "probe", fake_probe)
    async def fake_ensure_pip():
        return None

    monkeypatch.setattr(manager, "_ensure_pip", fake_ensure_pip)
    monkeypatch.setattr(manager, "_run_pip", fake_pip)

    assert await manager.ensure() is True
    assert len(pip_calls) == 1

    args = pip_calls[0]
    assert "--target" in args
    assert manager.lib_dir in args
    assert "-r" in args and manager.requirements_file in args

    snap = manager.snapshot()
    assert snap["status"] == "ready"

    with open(manager.marker_path, encoding="utf-8") as f:
        marker = json.load(f)
    assert marker["source"] == "install"


async def test_requirement_change_forces_reinstall(manager, monkeypatch):
    """需求文件变化（镜像升级）→ 指纹不匹配 → 重新安装，而不是沿用旧版本。

    这里模拟"依赖来自持久卷"（解释器自带的部分不全），否则镜像已内置新版本，
    本来就不该再下一遍 1.5 GB（另有 test_builtin_ignores_stale_fingerprint 覆盖）。
    """

    async def fake_probe(**kwargs):
        # 只算解释器自带 → 缺；算上 py-deps → 齐全（旧版本可导入但钉版已变）
        return [] if kwargs.get("include_lib", True) else ["torch"]

    monkeypatch.setattr(manager, "probe", fake_probe)

    os.makedirs(manager.deps_root, exist_ok=True)
    with open(manager.marker_path, "w", encoding="utf-8") as f:
        json.dump({"fingerprint": "deadbeef"}, f)

    pip_calls: list[list[str]] = []

    async def fake_pip(args):
        pip_calls.append(args)
        return 0

    async def fake_ensure_pip():
        return None

    monkeypatch.setattr(manager, "_ensure_pip", fake_ensure_pip)
    monkeypatch.setattr(manager, "_run_pip", fake_pip)

    assert await manager.ensure() is True
    assert len(pip_calls) == 1, "指纹变化必须触发重装"
    assert manager.snapshot()["status"] == "ready"


async def test_fresh_manager_not_blocked_by_cooldown(manager, monkeypatch):
    """回归：CI runner 刚开机时 time.monotonic() 很小，不能把 0.0 当「从未失败」。

    把冷却窗口放大到几乎无限，若哨兵仍是 0.0，首次安装就会被误判为冷却期内
    而直接返回 False；正确实现用 -inf，首次安装照常进行。
    """
    monkeypatch.setattr("app.services.runtime_deps._FAILURE_COOLDOWN", 10**9)

    calls = {"n": 0}

    async def fake_probe(**_kwargs):
        calls["n"] += 1
        return ["torch"] if calls["n"] == 1 else []

    async def fake_pip(args):
        return 0

    async def fake_ensure_pip():
        return None

    monkeypatch.setattr(manager, "probe", fake_probe)
    monkeypatch.setattr(manager, "_run_pip", fake_pip)
    monkeypatch.setattr(manager, "_ensure_pip", fake_ensure_pip)

    assert await manager.ensure() is True
    assert manager.snapshot()["status"] == "ready"


async def test_pip_failure_and_cooldown(manager, monkeypatch):
    """pip 失败 → ensure 返回 False（任务应失败），冷却期内不重复下载"""

    async def fake_probe(**_kwargs):
        return ["torch"]

    pip_calls: list[list[str]] = []

    async def fake_pip(args):
        pip_calls.append(args)
        return 1

    monkeypatch.setattr(manager, "probe", fake_probe)
    async def fake_ensure_pip():
        return None

    monkeypatch.setattr(manager, "_ensure_pip", fake_ensure_pip)
    monkeypatch.setattr(manager, "_run_pip", fake_pip)

    assert await manager.ensure() is False
    snap = manager.snapshot()
    assert snap["status"] == "error"
    assert "pip" in snap["message"]

    # 冷却期内再次 ensure：直接失败，不再起第二次 pip
    assert await manager.ensure() is False
    assert len(pip_calls) == 1


async def test_concurrent_tasks_single_flight(manager, monkeypatch):
    """多设备同时开跑：只安装一次，其余等待同一份结果"""

    async def fake_probe(**_kwargs):
        return ["torch"]

    installs = 0

    async def fake_install():
        nonlocal installs
        installs += 1
        await asyncio.sleep(0.2)
        manager._status = "ready"
        manager._ready_cached = True
        return True

    monkeypatch.setattr(manager, "probe", fake_probe)
    monkeypatch.setattr(manager, "_install", fake_install)

    results = await asyncio.gather(manager.ensure(), manager.ensure(), manager.ensure())
    assert results == [True, True, True]
    assert installs == 1, f"并发触发应只安装一次，实际 {installs} 次"


def test_env_only_after_lib_dir_exists(manager):
    """安装目录不存在时不下发 PYTHONPATH（避免子进程多一条无效路径）"""
    assert manager.env() == {}

    os.makedirs(manager.lib_dir, exist_ok=True)
    value = manager.env()["PYTHONPATH"]
    assert value.split(os.pathsep)[0] == manager.lib_dir


def test_fingerprint_tracks_requirements_content(manager):
    """指纹跟着需求文件内容走（决定镜像升级后是否重装）"""
    first = manager._fingerprint()
    with open(manager.requirements_file, "a", encoding="utf-8") as f:
        f.write("torch==2.14.1\n")
    assert manager._fingerprint() != first


def test_pip_args_use_target_and_configured_index(manager, monkeypatch):
    monkeypatch.setenv("RUNTIME_DEPS_PIP_INDEX_URL", "https://mirror.invalid/simple")
    get_settings.cache_clear()

    args = manager._pip_args()
    assert args[:3] == [sys.executable, "-m", "pip"]
    assert args[args.index("--target") + 1] == manager.lib_dir
    assert "https://mirror.invalid/simple" in args
    # torch 的 CPU 轮子源始终作为额外源参与解析（PyPI 上的 linux torch 是 CUDA 构建）
    assert args[args.index("--extra-index-url") + 1] == (
        "https://download.pytorch.org/whl/cpu"
    )


def test_snapshot_shape(manager):
    snap = manager.snapshot()
    for key in ("profile", "status", "auto_install", "deps_root", "requirements", "log"):
        assert key in snap
    assert snap["profile"] == "coin11-tb"


async def test_builtin_deps_do_not_inject_py_deps(manager, monkeypatch):
    """镜像已内置依赖时，不把持久卷里的旧依赖注入任务子进程。

    PYTHONPATH 优先级高于 site-packages：若卷里残留上一代依赖（例如以前跑过精简
    镜像），升级镜像后脚本反而会 import 到旧版本。判定为"已内置"时 env() 应为空。
    """
    os.makedirs(manager.lib_dir, exist_ok=True)

    async def fake_probe(**_kwargs):
        return []

    monkeypatch.setattr(manager, "probe", fake_probe)

    assert await manager.ensure() is True
    assert manager.snapshot()["status"] == "ready"
    assert manager.env() == {}, "镜像已内置时不应注入 PYTHONPATH"


async def test_builtin_ignores_stale_fingerprint(manager, monkeypatch):
    """镜像已内置（且满足当前需求）时，卷里的旧指纹不该再触发 1.5 GB 重装"""

    os.makedirs(manager.deps_root, exist_ok=True)
    with open(manager.marker_path, "w", encoding="utf-8") as f:
        json.dump({"fingerprint": "stale-from-old-image"}, f)

    pip_calls: list[list[str]] = []

    async def fake_probe(**_kwargs):
        return []

    async def fake_pip(args):
        pip_calls.append(args)
        return 0

    async def fake_ensure_pip():
        return None

    monkeypatch.setattr(manager, "probe", fake_probe)
    monkeypatch.setattr(manager, "_run_pip", fake_pip)
    monkeypatch.setattr(manager, "_ensure_pip", fake_ensure_pip)

    assert await manager.ensure() is True
    assert pip_calls == [], "镜像已内置依赖时不应因为卷里旧指纹重装"
    assert manager.snapshot()["status"] == "ready"


async def test_background_install_runs_real_install(manager, monkeypatch):
    """回归：POST /api/deps/install 必须真正派发 _install，且不能 await 自己。

    历史 bug：start_background_install 把包装 ensure 的 task 存进 _install_task，
    ensure 内部又拿 _install_task 当安装任务去 shield 等待 —— 拿到的是自己，
    await shield(self) 永久死锁（容器里表现为状态卡在 unknown、没有 pip 子进程）。
    """
    calls = {"n": 0}

    async def fake_probe(**_kwargs):
        calls["n"] += 1
        return ["torch", "cv2"] if calls["n"] == 1 else []

    async def fake_pip(args):
        return 0

    async def fake_ensure_pip():
        return None

    monkeypatch.setattr(manager, "probe", fake_probe)
    monkeypatch.setattr(manager, "_run_pip", fake_pip)
    monkeypatch.setattr(manager, "_ensure_pip", fake_ensure_pip)

    started = await manager.start_background_install()
    assert started["started"] is True
    task = manager._install_task
    assert task is not None
    # 死锁时这里不会返回，直接超时失败
    assert await asyncio.wait_for(task, timeout=5) is True

    snap = manager.snapshot()
    assert snap["status"] == "ready"
    assert snap["installing"] is False


async def test_background_install_skips_when_ready(manager, monkeypatch):
    """依赖已就绪时手动触发：只回状态，不重新下载 1.5 GB"""

    async def fake_probe(**_kwargs):
        return []

    monkeypatch.setattr(manager, "probe", fake_probe)

    started = await manager.start_background_install()
    assert started["started"] is False
    assert started["status"]["status"] == "ready"
    assert manager._install_task is None


async def test_refresh_status_probes_once(manager, monkeypatch):
    """GET /api/deps 首次访问补一次探测，之后不再重复探测（页面能直接显示状态）"""
    calls = {"n": 0}

    async def fake_probe(**_kwargs):
        calls["n"] += 1
        return []

    monkeypatch.setattr(manager, "probe", fake_probe)

    snap = await manager.refresh_status()
    assert snap["status"] == "ready"
    assert snap["installing"] is False
    first = calls["n"]
    assert first >= 1

    await manager.refresh_status()
    assert calls["n"] == first, "状态已知后不应再起探测子进程"


async def test_refresh_status_reports_missing_without_installing(manager, monkeypatch):
    """缺依赖时只标记 missing，绝不因为一次 GET 就触发 1.5 GB 下载"""

    async def fake_probe(**_kwargs):
        return ["torch", "cv2"]

    monkeypatch.setattr(manager, "probe", fake_probe)

    snap = await manager.refresh_status()
    assert snap["status"] == "missing"
    assert "自动下载" in snap["message"]
    assert manager._install_task is None
