"""平台镜像版本检查单测（不联网）。

覆盖：
1. 版本解析与镜像地址拆分
2. 有新版本 / 已是最新 / 当前版本不可识别
3. 网络失败只降级为 warning，绝不抛异常（离线 NAS 场景）
4. PROJECT_UPDATE_CHECK=0 时完全不查
5. TTL 缓存：命中缓存不重复请求，force=True 强制刷新
"""

import json
import urllib.error

import pytest

from app.core.config import get_settings
from app.services import project_update as pu
from app.services.project_update import (
    ProjectUpdateChecker,
    _next_link,
    _split_image,
    parse_version,
)


def test_parse_version():
    assert parse_version("0.5.2") == (0, 5, 2)
    assert parse_version("v0.6.0") == (0, 6, 0)
    assert parse_version("latest") is None
    assert parse_version("0.5") is None
    assert parse_version("ac725fa") is None


def test_split_image():
    # Docker Hub: owner/name → registry.hub.docker.com
    assert _split_image("hurttttr/coin11-control") == (
        "registry.hub.docker.com",
        "hurttttr/coin11-control",
    )
    # Docker Hub 显式 docker.io/owner/name
    assert _split_image("docker.io/hurttttr/coin11-control") == (
        "registry.hub.docker.com",
        "hurttttr/coin11-control",
    )
    # GHCR: registry/owner/name
    assert _split_image("ghcr.io/hurttttr/coin11-control") == (
        "ghcr.io",
        "hurttttr/coin11-control",
    )
    with pytest.raises(ValueError):
        _split_image("coin11-control:latest")


def test_next_link():
    header = '<https://ghcr.io/v2/x/y/tags/list?n=100&last=0.5.2>; rel="next"'
    assert _next_link(header) == "https://ghcr.io/v2/x/y/tags/list?n=100&last=0.5.2"
    assert _next_link('') == ""


@pytest.fixture()
def checker(monkeypatch):
    monkeypatch.setenv("PROJECT_UPDATE_IMAGE", "hurttttr/coin11-control")
    monkeypatch.setenv("PROJECT_UPDATE_CHECK", "1")
    monkeypatch.setenv("PROJECT_UPDATE_TTL_SECONDS", "3600")
    get_settings.cache_clear()
    monkeypatch.setattr(pu, "app_version", lambda: "0.5.2")
    try:
        yield ProjectUpdateChecker()
    finally:
        get_settings.cache_clear()


def _fake_tags(checker, monkeypatch, tags: list[str]) -> list[dict]:
    calls: list[dict] = []

    def fake_token(registry, repository, timeout):
        calls.append({"registry": registry, "repository": repository})
        return "tok"

    def fake_list(registry, repository, token, budget):
        calls.append({"token": token, "budget": budget})
        return tags

    monkeypatch.setattr(checker, "_registry_token", fake_token)
    monkeypatch.setattr(checker, "_list_tags", fake_list)
    monkeypatch.setattr(checker, "_release_notes", lambda *a, **k: "")
    return calls


def test_detects_new_version(checker, monkeypatch):
    _fake_tags(checker, monkeypatch, ["0.5.0", "0.5", "latest", "ac725fa", "0.6.0", "0.6"])

    result = checker._check_sync(get_settings())

    assert result["has_update"] is True
    # 只认 x.y.z；0.6（两段）和 sha 不参与比较
    assert result["latest_version"] == "0.6.0"
    assert result["current_version"] == "0.5.2"
    assert result["warning"] == ""


def test_same_version_no_update(checker, monkeypatch):
    _fake_tags(checker, monkeypatch, ["0.5.1", "0.5.2"])
    result = checker._check_sync(get_settings())
    assert result["has_update"] is False
    assert result["latest_version"] == "0.5.2"


def test_docker_hub_uses_anonymous_token(checker, monkeypatch):
    """Docker Hub tags API 已要求 Bearer，匿名 token 也要拿到。"""
    captured: dict = {}

    def fake_http_json(url, *, timeout, headers=None, proxies=None):
        captured["url"] = url
        return {"token": "anon-token"}

    monkeypatch.setattr(pu, "_http_json", fake_http_json)
    token = checker._registry_token("registry.hub.docker.com", "owner/name", 5)
    assert token == "anon-token"
    assert captured["url"].startswith("https://auth.docker.io/token?")
    assert "repository:owner/name:pull" in captured["url"]


def test_network_failure_degrades_to_warning(checker, monkeypatch):
    def boom(*_a, **_k):
        raise urllib.error.URLError("network is unreachable")

    monkeypatch.setattr(checker, "_registry_token", boom)

    result = checker._check_sync(get_settings())

    assert result["has_update"] is False
    assert "无法检查平台版本" in result["warning"]
    assert result["checked_at"], "失败也要记录检查时间，页面才能显示'上次检查'"


def test_github_acceleration_uses_mirror(checker, monkeypatch):
    """开启 GitHub 加速后，版本检查走前缀化的 GitHub API，不再直连 registry。"""
    mirror = "https://gh-proxy.com/"

    class FakeNet:
        def get(self):
            return {"github": {"enabled": True, "mirror": mirror}}

        def urllib_proxies(self):
            return {}

        def proxy_github_url(self, url):
            return url if url.startswith(mirror) else mirror + url

    monkeypatch.setattr(pu, "network_settings", FakeNet())
    monkeypatch.setattr(checker, "_github_tags", lambda repo, budget: ["v0.6.0", "0.5.2"])

    def registry_should_not_run(*_a, **_k):
        raise AssertionError("加速成功时不应回退 registry")

    monkeypatch.setattr(checker, "_registry_token", registry_should_not_run)
    result = checker._check_sync(get_settings())

    assert result["source"] == "github-api"
    assert result["latest_version"] == "v0.6.0"
    assert result["check_url"] == (
        mirror + "https://api.github.com/repos/hurttttr/coin11-control/tags?per_page=100"
    )


def test_github_tags_url_candidate_prefix():
    """页面测速可以传未保存的候选前缀，空串表示直连。"""
    assert pu.github_tags_url("a/b", "gh-proxy.com") == (
        "https://gh-proxy.com/https://api.github.com/repos/a/b/tags?per_page=100"
    )
    assert pu.github_tags_url("a/b", "") == (
        "https://api.github.com/repos/a/b/tags?per_page=100"
    )


def test_missing_semver_tags_warns(checker, monkeypatch):
    _fake_tags(checker, monkeypatch, ["latest", "abcdef1"])
    result = checker._check_sync(get_settings())
    assert result["has_update"] is False
    assert "没有可识别的版本标签" in result["warning"]


async def test_disabled_by_setting(checker, monkeypatch):
    monkeypatch.setenv("PROJECT_UPDATE_CHECK", "0")
    get_settings.cache_clear()

    result = await checker.ensure_fresh()

    assert result["disabled"] is True
    assert "已关闭" in result["warning"]


async def test_ttl_cache_and_force(checker, monkeypatch):
    calls = _fake_tags(checker, monkeypatch, ["0.9.0"])

    first = await checker.ensure_fresh()
    second = await checker.ensure_fresh()
    assert first["latest_version"] == second["latest_version"] == "0.9.0"
    assert len([c for c in calls if "registry" in c]) == 1, "TTL 内应复用缓存"

    await checker.ensure_fresh(force=True)
    assert len([c for c in calls if "registry" in c]) == 2, "force 必须真正重查"


def test_snapshot_before_first_check(checker):
    snap = checker.snapshot()
    assert snap["has_update"] is False
    assert snap["checked_at"] is None
    # 空快照也要能 JSON 序列化（直接返回给前端）
    json.dumps(snap)
