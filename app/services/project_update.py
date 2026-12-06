"""本项目（平台镜像）版本检查 —— 顶部横幅"镜像有新版本"的数据源。

任务脚本仓库（coin11-tb）的版本在页面里可直接更新；而**平台自身**只能通过
重新拉镜像升级（`docker compose pull && docker compose up -d`），页面做不了，
所以这里只负责"告诉用户有新版了 + 怎么升"。

判定依据：先读 GitHub 仓库的 tag（本项目 tag 与镜像 tag 一一对应），
失败或未开启加速时再退回镜像仓库 registry API，与 app_version() 做语义化版本比较：

    1. GitHub:   GET https://api.github.com/repos/<owner>/<name>/tags
       （开启 GitHub 加速时套用页面配置的前缀，与 clone 共用同一条链路）
       Docker Hub: GET https://registry.hub.docker.com/v2/<name>/tags/list
       GHCR:       GET https://ghcr.io/v2/<owner>/<name>/tags/list
    2. 只保留 x.y.z 形式的 tag（`0.5`、`latest`、commit sha 这类不参与比较）
    3. 取最大值与当前版本比较

为什么不用 GitHub Releases：本项目历史上只打 tag 不发 release，
`/releases/latest` 返回 404；tag 才是权威的"镜像有没有新版"。
若将来发了 release，会顺手把它的正文作为更新说明带上（best-effort，失败不影响判定）。

网络不可达（内网 / NAS 无外网）时只返回 warning，绝不抛异常：
这个横幅是锦上添花，不能因为它让页面报错。
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

from app.core.config import get_settings
from app.core.runtime import app_version
from app.services.network_settings import normalize_mirror, network_settings

logger = logging.getLogger(__name__)

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_MAX_TAG_PAGES = 5
_MAX_NOTES_CHARS = 800
_GITHUB_TAGS_PATH = "https://api.github.com/repos/{repo}/tags?per_page=100"


def parse_version(text: str) -> tuple[int, int, int] | None:
    """把 "0.5.2" / "v0.5.2" 解析成 (0, 5, 2)；解析不了返回 None。"""
    match = _SEMVER_RE.match((text or "").strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _http_json(
    url: str,
    *,
    timeout: float,
    headers: dict[str, str] | None = None,
    proxies: dict[str, str] | None = None,
) -> Any:
    request = urllib.request.Request(url, headers=headers or {})
    opener = (
        urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
        if proxies
        else None
    )
    response = (
        opener.open(request, timeout=timeout)
        if opener
        else urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - 固定/可配置的地址
    )
    with response as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def github_repo_from_image(image: str) -> str:
    """镜像名 → GitHub 的 owner/name；不是这种结构时返回空（不猜仓库）。"""
    try:
        _, repository = _split_image(image)
    except ValueError:
        return ""
    parts = repository.split("/")
    return repository if len(parts) == 2 else ""


def github_tags_url(repo: str, mirror: str | None = None) -> str:
    """版本检查实际请求的 GitHub API 地址。

    mirror=None → 使用已保存的加速设置；传入字符串（含空串=直连）→ 按候选前缀拼装，
    供页面"测速"在保存之前就能试任意镜像。
    """
    base = _GITHUB_TAGS_PATH.format(repo=repo)
    if mirror is None:
        return network_settings.proxy_github_url(base)
    prefix = normalize_mirror(mirror)
    if not prefix or base.startswith(prefix):
        return base
    return prefix + base


class ProjectUpdateChecker:
    """镜像版本检查器（带 TTL 缓存，避免每次刷新页面都打 registry）。"""

    def __init__(self) -> None:
        self._cache: tuple[float, dict] | None = None

    # ---------- 对外 ----------

    def snapshot(self) -> dict:
        """最近一次检查结果（可能尚未检查过）。"""
        return self._cache[1] if self._cache else self._empty()

    def reset_cache(self) -> None:
        self._cache = None

    async def ensure_fresh(self, *, force: bool = False) -> dict:
        """需要时发起一次检查；命中 TTL 缓存直接返回。"""
        settings = get_settings()
        if not settings.PROJECT_UPDATE_CHECK:
            result = self._empty()
            result["disabled"] = True
            result["warning"] = "平台版本检查已关闭（PROJECT_UPDATE_CHECK=0）"
            return result

        if not force and self._cache:
            age = time.monotonic() - self._cache[0]
            if age < settings.PROJECT_UPDATE_TTL_SECONDS:
                return self._cache[1]

        import asyncio

        result = await asyncio.to_thread(self._check_sync, settings)
        result["disabled"] = False
        self._cache = (time.monotonic(), result)
        return result

    # ---------- 实现 ----------

    def _empty(self) -> dict:
        return {
            "image": get_settings().PROJECT_UPDATE_IMAGE,
            "current_version": app_version(),
            "latest_version": "",
            "has_update": False,
            "checked_at": None,
            "deployment": "",
            "notes": "",
            "warning": "",
            # 便于页面显示"这次版本检查实际打的是哪个地址"
            "source": "",
            "check_url": "",
        }

    def _check_sync(self, settings) -> dict:
        image = (settings.PROJECT_UPDATE_IMAGE or "").strip()
        # 用"总预算"而不是给每一步各自 timeout：token + tags + release 三步叠加，
        # 各自 8 秒的话最坏要等 16~24 秒，页面横幅会挂很久。这里统一按剩余时间分配。
        budget = _Budget(max(2.0, float(settings.PROJECT_UPDATE_TIMEOUT_SECONDS)))
        result = self._empty()

        try:
            registry, repository = _split_image(image)
            tags: list[str] = []
            source = ""
            check_url = ""
            repo = github_repo_from_image(repository)
            # 开启 GitHub 加速时优先走 GitHub tag API（同一前缀、同一代理），
            # 避免 NAS 直连 Docker Hub / GHCR 超时；失败则退回原来的 registry。
            if repo and network_settings.get()["github"]["enabled"]:
                try:
                    check_url = github_tags_url(repo)
                    tags = self._github_tags(repo, budget)
                    source = "github-api"
                except Exception as e:  # noqa: BLE001 - 加速失败不能让版本检查整体失败
                    logger.info("[ProjectUpdate] GitHub 加速检查失败，回退 registry: %s", e)
                    check_url = ""
            if not tags:
                token = self._registry_token(registry, repository, budget.left())
                tags = self._list_tags(registry, repository, token, budget)
                source = "registry"
                check_url = f"https://{registry}/v2/{repository}/tags/list"
        except Exception as e:  # noqa: BLE001 - 任何网络/解析问题都只降级为提示
            logger.info("[ProjectUpdate] 检查平台镜像版本失败: %s", e)
            result["warning"] = f"无法检查平台版本：{e}"
            result["checked_at"] = _now()
            return result

        result["source"] = source
        result["check_url"] = check_url

        # 显式建列表（不用列表推导 + 过滤）：mypy 才能把这一项收敛成非 Optional，
        # 下面的版本比较才不会被判成 "tuple 与 None 比较"。
        versions: list[tuple[tuple[int, int, int], str]] = []
        for tag in tags:
            parsed = parse_version(tag)
            if parsed is not None:
                versions.append((parsed, tag))
        if not versions:
            result["warning"] = "镜像仓库里没有可识别的版本标签"
            result["checked_at"] = _now()
            return result

        latest_version, latest_tag = max(versions, key=lambda item: item[0])
        current = parse_version(app_version())

        result["latest_version"] = latest_tag
        result["has_update"] = bool(current is None or latest_version > current)
        result["checked_at"] = _now()
        result["notes"] = self._release_notes(repository, latest_tag, budget.left(2.0))
        return result

    def _github_tags(self, repo: str, budget: _Budget) -> list[str]:
        """读取 GitHub tag API（地址已按加速设置改写）。"""
        data = _http_json(
            github_tags_url(repo),
            timeout=budget.left(),
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "coin11-control",
            },
            proxies=network_settings.urllib_proxies(),
        )
        if not isinstance(data, list):
            raise ValueError("GitHub API 返回格式异常")
        tags: list[str] = []
        for entry in data:
            if isinstance(entry, dict) and entry.get("name"):
                tags.append(str(entry["name"]))
        return tags

    def _registry_token(self, registry: str, repository: str, timeout: float) -> str:
        """公开仓库的匿名 token（Docker Hub 的 tags API 现在也要求 Bearer）。"""
        if registry == "ghcr.io":
            url = f"https://{registry}/token?scope=repository:{repository}:pull&service={registry}"
        elif registry == "registry.hub.docker.com":
            url = (
                "https://auth.docker.io/token"
                f"?service=registry.docker.io&scope=repository:{repository}:pull"
            )
        else:
            return ""
        data = _http_json(
            url,
            timeout=timeout,
            proxies=network_settings.urllib_proxies(),
        )
        return str((data or {}).get("token") or "")

    def _list_tags(
        self, registry: str, repository: str, token: str, budget: _Budget
    ) -> list[str]:
        """读取 tag 列表；支持 Link 分页（最多 _MAX_TAG_PAGES 页）。"""
        tags: list[str] = []
        url = f"https://{registry}/v2/{repository}/tags/list?n=1000"
        headers = {"Authorization": f"Bearer {token}"} if token else {}

        proxies = network_settings.urllib_proxies()
        opener = (
            urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
            if proxies
            else None
        )
        for _ in range(_MAX_TAG_PAGES):
            request = urllib.request.Request(url, headers=headers)
            response = (
                opener.open(request, timeout=budget.left())
                if opener
                else urllib.request.urlopen(request, timeout=budget.left())  # noqa: S310
            )
            with response as resp:
                body = json.loads(resp.read().decode("utf-8", "replace"))
                tags.extend(str(t) for t in (body.get("tags") or []))
                link = resp.headers.get("Link") or ""
            next_url = _next_link(link)
            if not next_url or budget.expired():
                break
            url = (
                next_url
                if next_url.startswith("http")
                else f"https://{registry}{next_url}"
            )
        return tags

    def _release_notes(self, repository: str, tag: str, timeout: float) -> str:
        """顺手取 GitHub Release 正文；没发过 release 就返回空（best-effort）。"""
        # repository 形如 hurttttr/coin11-control，与 GitHub 仓库同名
        candidates = [f"v{tag}", tag]
        for tag_name in candidates:
            url = network_settings.proxy_github_url(
                f"https://api.github.com/repos/{repository}/releases/tags/{tag_name}"
            )
            try:
                data = _http_json(
                    url,
                    timeout=timeout,
                    headers={"Accept": "application/vnd.github+json", "User-Agent": "coin11-control"},
                    proxies=network_settings.urllib_proxies(),
                )
            except (urllib.error.HTTPError, urllib.error.URLError, OSError, ValueError):
                continue
            body = str((data or {}).get("body") or "").strip()
            if body:
                return body[:_MAX_NOTES_CHARS]
        return ""


class _Budget:
    """一次检查的总时间预算：后续每一步只拿"剩余时间"，避免各步骤超时叠加。"""

    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def left(self, minimum: float = 1.0) -> float:
        return max(minimum, self._end - time.monotonic())

    def expired(self) -> bool:
        return time.monotonic() >= self._end


def _split_image(image: str) -> tuple[str, str]:
    """镜像地址 → (registry, repository)。

    支持两种格式：
    - GHCR:   ghcr.io/owner/name → ("ghcr.io", "owner/name")
    - Docker Hub: owner/name → ("registry.hub.docker.com", "owner/name")
    - Docker Hub (显式): docker.io/owner/name → ("registry.hub.docker.com", "owner/name")
    """
    parts = [p for p in (image or "").split("/") if p]
    if len(parts) >= 3:
        # registry/owner/name 格式
        registry = parts[0]
        repository = "/".join(parts[1:])
    elif len(parts) == 2:
        # owner/name 格式（Docker Hub 默认）
        registry = "registry.hub.docker.com"
        repository = "/".join(parts)
    else:
        raise ValueError(
            f"镜像地址不合法（需要 owner/name 或 registry/owner/name）: {image}"
        )
    # docker.io 的 registry API 实际在 registry.hub.docker.com
    if registry == "docker.io":
        registry = "registry.hub.docker.com"
    return registry, repository


def _next_link(link_header: str) -> str:
    """从 Link: <...>; rel="next" 里取下一页 URL。"""
    for part in (link_header or "").split(","):
        if 'rel="next"' in part:
            match = re.search(r"<([^>]+)>", part)
            if match:
                return match.group(1)
    return ""


def _now() -> str:
    return datetime.now().isoformat()


# 全局单例（API 与启动预热共用同一份缓存）
project_update = ProjectUpdateChecker()
