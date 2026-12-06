"""网络与加速设置单测（不联网）。

覆盖：
1. 默认值 / 持久化往返 / 配置文件损坏时回退默认
2. 合法性校验（代理协议、no_proxy 字符、镜像地址补全协议）
3. GitHub 镜像改写（幂等、只改 github.com 的 http(s) 地址）
4. pip 加速开关语义（关 = 官方 PyPI；开 + 留空 = 跟随内置源）
5. 代理环境变量大小写双份（git 读小写、requests 读大写）
6. 三处消费点：git_ops 子进程 env、runtime_deps 的 --index-url
"""

import json
import os
import shutil
import subprocess
import time

import pytest

from app.core.config import get_settings
from app.services import git_ops
from app.services.network_settings import (
    OFFICIAL_PYPI_INDEX,
    NetworkSettingsError,
    NetworkSettingsStore,
    normalize_mirror,
    normalize_no_proxy,
    normalize_proxy,
)
from app.services.runtime_deps import RuntimeDependencyManager

_TEST_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    ".test-tmp",
    "unit",
)


@pytest.fixture()
def store(monkeypatch):
    """独立临时配置文件，避免碰真实的 network_settings.json"""
    base = os.path.join(_TEST_ROOT, f"net_{os.getpid()}_{time.monotonic_ns()}")
    os.makedirs(base, exist_ok=True)
    monkeypatch.setenv("NETWORK_SETTINGS_FILE", os.path.join(base, "network_settings.json"))
    try:
        yield NetworkSettingsStore()
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_defaults(store):
    data = store.get()
    assert data["proxy"]["enabled"] is False
    assert data["proxy"]["no_proxy"] == "localhost,127.0.0.1,::1,host.docker.internal"
    assert data["github"]["enabled"] is False
    # pip 默认开启加速但源留空 → 跟随镜像内 pip.conf
    assert data["pip"] == {"enabled": True, "index_url": ""}


def test_save_and_reload(store):
    store.save(
        {
            "proxy": {"enabled": True, "http_proxy": "http://192.168.1.2:7890", "https_proxy": "", "no_proxy": "localhost"},
            "github": {"enabled": True, "mirror": "ghfast.top"},
            "pip": {"enabled": True, "index_url": "https://mirrors.ustc.edu.cn/pypi/simple"},
        }
    )
    path = os.environ["NETWORK_SETTINGS_FILE"]
    with open(path, encoding="utf-8") as f:
        on_disk = json.load(f)

    # 协议自动补全 + 镜像前缀补结尾斜杠
    assert on_disk["github"]["mirror"] == "https://ghfast.top/"
    assert on_disk["proxy"]["http_proxy"] == "http://192.168.1.2:7890"

    fresh = NetworkSettingsStore()  # 新实例 = 重新读盘
    assert fresh.get()["github"]["mirror"] == "https://ghfast.top/"


def test_corrupt_file_falls_back_to_defaults(store, monkeypatch):
    path = os.environ["NETWORK_SETTINGS_FILE"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("{not json")
    fresh = NetworkSettingsStore()
    assert fresh.get()["pip"]["enabled"] is True


def test_validation_errors(store):
    with pytest.raises(NetworkSettingsError):
        store.save({"proxy": {"enabled": True, "http_proxy": "", "https_proxy": ""}})
    with pytest.raises(NetworkSettingsError):
        store.save({"proxy": {"enabled": True, "http_proxy": "ftp://x:1"}})
    with pytest.raises(NetworkSettingsError):
        normalize_proxy("http://a b:1", field="代理")
    with pytest.raises(NetworkSettingsError):
        normalize_no_proxy("localhost, 127.0.0.1")  # 有空格
    with pytest.raises(NetworkSettingsError):
        normalize_mirror("-https://x/")

    # 启用加速但镜像地址留空 → 回退到默认镜像，而不是报错（用户可能只想先开开关）
    saved = store.save({"github": {"enabled": True, "mirror": ""}})
    assert saved["github"]["mirror"]


def test_rewrite_github(store):
    store.save({"github": {"enabled": True, "mirror": "https://ghfast.top"}})
    # 普通 github https 地址 → 加前缀
    assert (
        store.rewrite_github("https://github.com/a/b.git")
        == "https://ghfast.top/https://github.com/a/b.git"
    )
    # 幂等：已经是镜像地址不再套一层
    mirrored = store.rewrite_github("https://github.com/a/b.git")
    assert store.rewrite_github(mirrored) == mirrored
    # GitHub API 也走同一前缀（系统信息版本检查依赖它）
    assert (
        store.proxy_github_url("https://api.github.com/repos/a/b/tags")
        == "https://ghfast.top/https://api.github.com/repos/a/b/tags"
    )
    # 非 github 地址 / ssh 地址不动
    assert store.rewrite_github("https://gitee.com/a/b.git") == "https://gitee.com/a/b.git"
    assert store.rewrite_github("git@github.com:a/b.git") == "git@github.com:a/b.git"

    # 关闭加速 → 原样返回
    store.save({"github": {"enabled": False, "mirror": "https://ghfast.top"}})
    assert store.rewrite_github("https://github.com/a/b.git") == "https://github.com/a/b.git"


def test_presets_exposed(store):
    """预设只做页面候选，不能改变用户可自定义地址的权利。"""
    presets = store.snapshot()["presets"]
    assert any(p["url"] == "https://gh-proxy.com/" for p in presets["github_mirrors"])
    assert any(p["url"] == "https://pypi.tuna.tsinghua.edu.cn/simple" for p in presets["pip_indexes"])
    # 自定义地址照常保存
    store.save({"github": {"enabled": True, "mirror": "https://my-proxy.example/"}})
    assert store.get()["github"]["mirror"] == "https://my-proxy.example/"


def test_pip_switch_semantics(store, monkeypatch):
    monkeypatch.setenv("RUNTIME_DEPS_PIP_INDEX_URL", "")
    get_settings.cache_clear()

    # 开 + 留空：跟随内置源（返回空 → pip 用 /etc/pip.conf）
    assert store.pip_index_url() == ""
    assert store.effective_pip_index().startswith("https://")  # 展示用有具体地址

    # 开 + 指定源
    store.save({"pip": {"enabled": True, "index_url": "https://mirrors.ustc.edu.cn/pypi/simple"}})
    assert store.pip_index_url() == "https://mirrors.ustc.edu.cn/pypi/simple"

    # 关：显式官方源（覆盖 pip.conf）
    store.save({"pip": {"enabled": False, "index_url": "https://mirrors.ustc.edu.cn/pypi/simple"}})
    assert store.pip_index_url() == OFFICIAL_PYPI_INDEX
    get_settings.cache_clear()


def test_proxy_env_variants(store):
    assert store.proxy_env() == {}

    store.save(
        {"proxy": {"enabled": True, "http_proxy": "http://p:7890", "https_proxy": "", "no_proxy": "localhost"}}
    )
    env = store.proxy_env()
    # HTTPS 未填时复用 HTTP 代理
    assert env["HTTP_PROXY"] == env["http_proxy"] == "http://p:7890"
    assert env["HTTPS_PROXY"] == env["https_proxy"] == "http://p:7890"
    assert env["NO_PROXY"] == env["no_proxy"] == "localhost"


def test_git_ops_passes_proxy_env(store, monkeypatch):
    """git 子进程必须拿到代理变量（否则页面里配了代理也没用）"""
    monkeypatch.setattr(git_ops, "network_settings", store)
    store.save({"proxy": {"enabled": True, "http_proxy": "http://p:7890"}})

    captured: dict = {}
    real_run = subprocess.run

    def fake_run(cmd, **kwargs):
        captured.update(kwargs)
        return real_run(["git", "--version"], capture_output=True)

    monkeypatch.setattr(git_ops.subprocess, "run", fake_run)

    import asyncio

    asyncio.run(git_ops.run_git(os.getcwd(), "status", timeout=10))
    assert captured["env"]["HTTPS_PROXY"] == "http://p:7890"


def test_runtime_deps_uses_page_pip_setting(store, monkeypatch, tmp_path):
    """pip 安装在页面关掉加速后必须显式走官方源"""
    monkeypatch.setattr("app.services.runtime_deps.network_settings", store)
    monkeypatch.setenv("RUNTIME_DEPS_DIR", str(tmp_path / "deps"))
    monkeypatch.setenv("RUNTIME_DEPS_REQUIREMENTS", str(tmp_path / "req.txt"))
    monkeypatch.setenv("RUNTIME_DEPS_PIP_INDEX_URL", "")
    (tmp_path / "req.txt").write_text("numpy==2.5.3\n", encoding="utf-8")
    get_settings.cache_clear()

    manager = RuntimeDependencyManager()
    store.save({"pip": {"enabled": False, "index_url": ""}})
    args = manager._pip_args()
    assert args[args.index("--index-url") + 1] == OFFICIAL_PYPI_INDEX

    store.save({"pip": {"enabled": True, "index_url": "https://mirrors.ustc.edu.cn/pypi/simple"}})
    args = manager._pip_args()
    assert args[args.index("--index-url") + 1] == "https://mirrors.ustc.edu.cn/pypi/simple"
    get_settings.cache_clear()


async def test_network_test_accepts_unsaved_candidate(monkeypatch):
    """预设/自定义测速不需要先保存；github 候选走版本检查的真实 API 地址。"""
    from fastapi import HTTPException

    from app.api.v1 import network as net_api

    monkeypatch.setenv("PROJECT_UPDATE_IMAGE", "hurttttr/coin11-control")
    get_settings.cache_clear()
    calls: list[str] = []

    async def fake_to_thread(func, *args):
        calls.append(func.__name__)
        return True, "HTTP 200"

    monkeypatch.setattr(net_api.asyncio, "to_thread", fake_to_thread)
    try:
        result = await net_api.test_network(
            net_api.NetworkTestRequest(target="github", url="https://gh-proxy.com/")
        )
    finally:
        get_settings.cache_clear()

    assert calls == ["_test_github_api"]
    assert result["url"] == (
        "https://gh-proxy.com/https://api.github.com/repos/"
        "hurttttr/coin11-control/tags?per_page=100"
    )

    try:
        await net_api.test_network(net_api.NetworkTestRequest(target="pip", url="ftp://bad/simple"))
    except HTTPException as e:
        assert e.status_code == 400
    else:
        raise AssertionError("非法候选地址应返回 400")
