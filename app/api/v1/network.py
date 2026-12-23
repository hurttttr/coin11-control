"""网络与加速设置端点

- GET  /api/network         读取代理 / GitHub 加速 / pip 加速设置与实际生效值
- PUT  /api/network         保存并立即生效（顺带把已有仓库的 origin 同步到新地址）
- POST /api/network/test    连通性自检（GitHub 仓库 / pip 源），配完就能验证

设计取舍：这三项都是"当前网络环境"的属性，改一次不该重建镜像，
因此放在运行时设置 + 持久化 JSON，而不是构建期参数。
"""

import asyncio
import json
import logging
import os
import subprocess
import time
import urllib.request

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import git_ops
from app.services.network_settings import (
    NetworkSettingsError,
    network_settings,
    normalize_pip_index,
)
from app.services.project_update import github_repo_from_image, github_tags_url
from app.services.update_settings import update_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/network", tags=["network"])


class ProxySettingsRequest(BaseModel):
    """代理配置（作用于 git 与 pip 子进程）"""

    enabled: bool = Field(False, description="是否启用代理")
    http_proxy: str = Field("", description="HTTP 代理，如 http://192.168.1.2:7890")
    https_proxy: str = Field("", description="HTTPS 代理；留空则复用 HTTP 代理")
    no_proxy: str = Field("", description="不走代理的地址（逗号分隔）")


class GithubSettingsRequest(BaseModel):
    """GitHub 加速配置（前缀式镜像）"""

    enabled: bool = Field(False, description="是否启用 GitHub 加速")
    mirror: str = Field("", description="镜像前缀，如 https://ghfast.top/")


class PipSettingsRequest(BaseModel):
    """pip 加速配置（脚本依赖按需安装时生效）"""

    enabled: bool = Field(True, description="是否启用 pip 镜像加速")
    index_url: str = Field("", description="镜像源，如 https://pypi.tuna.tsinghua.edu.cn/simple")


class NetworkSettingsRequest(BaseModel):
    """整份设置（前端始终三块一起提交）；缺省块由服务端补默认值。"""

    proxy: ProxySettingsRequest | None = None
    github: GithubSettingsRequest | None = None
    pip: PipSettingsRequest | None = None


class NetworkTestRequest(BaseModel):
    target: str = Field("pip", description="测试目标：github | pip")
    # 不传 = 测当前已保存的设置（github 测仓库 git ls-remote）；
    # 传了 = 测这个候选地址（github 视为镜像前缀，pip 视为索引 URL，空串表示直连/官方源）。
    url: str | None = Field(None, description="待测候选地址（可选，无需先保存）")


async def _repo_info() -> dict:
    """仓库地址三件套：页面配置、默认值、origin 实际地址（含镜像改写）。"""
    from app.core.config import get_settings

    configured = update_settings.repo_url or get_settings().COIN11_TB_REPO_URL
    repo_path = get_settings().coin11_tb_path_resolved
    origin = ""
    if git_ops.is_git_repo(repo_path):
        origin = await git_ops.get_remote_url(repo_path)
    return {
        "repo_url": configured,
        "effective_repo_url": network_settings.rewrite_github(configured),
        "origin_url": origin,
    }


def _version_probe_url(prefix: str | None = None) -> str:
    """系统信息版本检查会打的地址（含当前/候选加速前缀）。"""
    from app.core.config import get_settings

    repo = github_repo_from_image(get_settings().PROJECT_UPDATE_IMAGE)
    return github_tags_url(repo, prefix) if repo else ""


@router.get("")
async def get_network_settings():
    """读取网络设置（含生效值，便于页面显示"当前实际在用什么"）。"""
    snapshot = network_settings.snapshot()
    snapshot["repo"] = await _repo_info()
    snapshot["version_check"] = {
        "enabled": network_settings.get()["github"]["enabled"],
        "url": _version_probe_url(),
    }
    return snapshot


@router.put("")
async def save_network_settings(body: NetworkSettingsRequest):
    """保存并立即生效：代理/pip 下一次子进程就生效，GitHub 加速会改写 origin。"""
    # 缺省的块交给 network_settings 的 sanitize 补默认值（见 DEFAULTS）
    payload = body.model_dump(exclude_none=True)
    try:
        network_settings.save(payload)
    except NetworkSettingsError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    applied: list[str] = []
    try:
        from app.services.version_manager import version_manager

        applied = await version_manager.apply_network_settings()
    except Exception as e:  # noqa: BLE001 - 设置已保存，origin 同步失败不该回滚配置
        logger.warning("[NetworkSettings] 同步 origin 失败: %s", e)
        applied = []

    # 加速开关/前缀变了，系统信息里缓存的版本检查结果立刻过期
    from app.services.project_update import project_update

    project_update.reset_cache()

    # 打日志用"落盘后的实际值"：缺省块已被补上默认值，比请求体更准确
    saved = network_settings.get()
    logger.info(
        "网络设置已更新: 代理=%s GitHub 加速=%s(%s) pip 加速=%s(%s)",
        saved["proxy"]["enabled"],
        saved["github"]["enabled"],
        saved["github"]["mirror"],
        saved["pip"]["enabled"],
        saved["pip"]["index_url"] or "跟随镜像内置源",
    )

    snapshot = network_settings.snapshot()
    snapshot["repo"] = await _repo_info()
    snapshot["version_check"] = {
        "enabled": saved["github"]["enabled"],
        "url": _version_probe_url(),
    }
    snapshot["applied"] = applied
    return snapshot


def _http_get(url: str, timeout: float):
    """带页面代理设置的 GET；未启用代理时沿用进程/系统默认行为。"""
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "coin11-control"})
    proxies = network_settings.urllib_proxies()
    opener = (
        urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
        if proxies
        else None
    )
    return (
        opener.open(request, timeout=timeout)
        if opener
        else urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - 用户显式配置的地址
    )


def _test_pip(url: str, timeout: int = 10) -> tuple[bool, str]:
    """HTTP 探测索引页：4xx/5xx 都算失败，返回状态码便于用户判断。"""
    try:
        with _http_get(url, timeout) as resp:
            return resp.status < 400, f"HTTP {resp.status}"
    except Exception as e:  # noqa: BLE001 - 任何网络异常都要落成可读提示
        return False, f"{type(e).__name__}: {e}"


def _test_github_api(prefix: str, timeout: int = 12) -> tuple[bool, str]:
    """用版本检查的真实地址探测镜像前缀：能读到 tag 才算可用。"""
    url = _version_probe_url(prefix)
    if not url:
        return False, "镜像地址无法对应到 GitHub 仓库"
    try:
        with _http_get(url, timeout) as resp:
            if resp.status >= 400:
                return False, f"HTTP {resp.status}"
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if not isinstance(data, list):
            return False, "返回格式异常（期望 tag 列表）"
        return True, f"HTTP 200，读到 {len(data)} 个 tag"
    except Exception as e:  # noqa: BLE001 - 候选地址可能完全不可用
        return False, f"{type(e).__name__}: {e}"


def _test_github(url: str, timeout: int = 25) -> tuple[bool, str]:
    """git ls-remote 探测：只取分支列表，不写仓库，成功说明鉴权与连通性都正常。"""
    if not url:
        return False, "仓库地址为空"
    # 带上当前进程环境（PATH / HOME / 证书等）再叠代理：不能只给最小 env，
    # 否则 Windows 本地开发或自定义 GIT_* 配置会莫名其妙失败。
    env = {**os.environ, **network_settings.proxy_env()}
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--heads", url],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            env=env,
        )
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", "replace").strip()
            return False, detail[-300:] or f"git 退出码 {result.returncode}"
        branches = [
            line.split("refs/heads/")[-1]
            for line in result.stdout.decode("utf-8", "replace").splitlines()
            if "refs/heads/" in line
        ]
        return True, f"连通，远端分支 {len(branches)} 个" + (
            f"：{', '.join(branches[:5])}" if branches else ""
        )
    except subprocess.TimeoutExpired:
        return False, f"超时（>{timeout}s）"
    except (OSError, ValueError) as e:
        return False, str(e)


@router.post("/test")
async def test_network(body: NetworkTestRequest):
    """连通性自检：验证当前设置，或测一个尚未保存的候选镜像。"""
    target = (body.target or "pip").strip().lower()
    if target not in ("github", "pip"):
        raise HTTPException(status_code=400, detail="target 只支持 github / pip")

    started = time.monotonic()
    try:
        if target == "github":
            if body.url is not None:
                # 候选前缀：用版本检查的真实 API 地址测延迟，不要求先保存
                url = _version_probe_url(body.url)
                ok, detail = await asyncio.to_thread(_test_github_api, body.url)
            else:
                repo = await _repo_info()
                url = repo["effective_repo_url"]
                ok, detail = await asyncio.to_thread(_test_github, url)
        else:
            if body.url is not None:
                url = normalize_pip_index(body.url) or network_settings.effective_pip_index()
            else:
                url = network_settings.effective_pip_index()
            ok, detail = await asyncio.to_thread(_test_pip, url)
    except NetworkSettingsError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {
        "ok": ok,
        "target": target,
        "url": url,
        "elapsed_ms": int((time.monotonic() - started) * 1000),
        "detail": detail,
    }
