"""网络与加速设置 —— 代理 / GitHub 镜像 / pip 镜像。

统一持久化到 JSON（默认项目根目录 network_settings.json，
Docker 下由 NETWORK_SETTINGS_FILE=/app/data/network_settings.json 指到持久卷），
被三处消费：

- git_ops：所有 git 子进程带上 HTTP(S)_PROXY/NO_PROXY，并把 github.com 地址
  改写成镜像前缀（ghfast.top 这类加速服务的通用用法：前缀 + 原始 URL）；
- runtime_deps：pip 安装脚本依赖时带上同样的代理，索引源按这里的开关决定
  （关掉加速 = 显式用官方 PyPI，覆盖镜像内 /etc/pip.conf 的国内源）；
- API /api/network：页面读写 + 连通性自检。

为什么放在运行时而不是构建期：这三项都是"当前网络环境"的属性（换宽带、换个
NAS、临时开代理），改一次不该重建镜像；且容器内部署的用户只有网页可用。
"""

from __future__ import annotations

import json
import logging
import os
import re
from copy import deepcopy
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# 配置文件路径（可用环境变量覆盖，便于测试隔离；默认: 项目根目录 network_settings.json）
SETTINGS_FILE = os.environ.get(
    "NETWORK_SETTINGS_FILE",
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "network_settings.json",
    ),
)

# 默认排除内网地址：走代理反而连不上局域网里的手机 / NAS
DEFAULT_NO_PROXY = "localhost,127.0.0.1,::1,host.docker.internal"

# GitHub 加速的常见实现（前缀式）：https://ghfast.top/https://github.com/...
DEFAULT_GITHUB_MIRROR = "https://ghfast.top/"

# 与镜像内 /etc/pip.conf 保持一致，页面打开时看到的就是实际生效值
DEFAULT_PIP_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"

# 官方 PyPI：用户关闭"pip 加速"时显式使用它，覆盖镜像内 pip.conf 的国内源
OFFICIAL_PYPI_INDEX = "https://pypi.org/simple"

DEFAULTS: dict = {
    "proxy": {
        "enabled": False,
        "http_proxy": "",
        "https_proxy": "",
        "no_proxy": DEFAULT_NO_PROXY,
    },
    "github": {
        "enabled": False,
        "mirror": DEFAULT_GITHUB_MIRROR,
    },
    "pip": {
        "enabled": True,
        # 留空 = 跟随镜像内 /etc/pip.conf（默认清华源）或环境变量
        "index_url": "",
    },
}

# 页面预设：只列常见、近期仍有维护的服务；是否可用由页面实测延迟决定，不在这里保证。
# GitHub 前缀式镜像用于 clone / raw / GitHub API（系统信息的版本检查走 API）。
GITHUB_MIRROR_PRESETS: tuple[dict[str, str], ...] = (
    {"name": "gh-proxy", "url": "https://gh-proxy.com/"},
    {"name": "gh-proxy 备用", "url": "https://gh-proxy.org/"},
    {"name": "ghfast.top", "url": "https://ghfast.top/"},
    {"name": "ghproxy.net", "url": "https://ghproxy.net/"},
)

# pip 索引预设：清华/阿里/腾讯/中科大是当前主流公共源；官方 PyPI 放最后方便对比。
PIP_INDEX_PRESETS: tuple[dict[str, str], ...] = (
    {"name": "清华 TUNA", "url": "https://pypi.tuna.tsinghua.edu.cn/simple"},
    {"name": "阿里云", "url": "https://mirrors.aliyun.com/pypi/simple/"},
    {"name": "腾讯云", "url": "https://mirrors.cloud.tencent.com/pypi/simple/"},
    {"name": "中科大 USTC", "url": "https://pypi.mirrors.ustc.edu.cn/simple/"},
    {"name": "官方 PyPI", "url": "https://pypi.org/simple"},
)

# 允许的代理协议；host 必须存在。不接受 file:// 之类
_PROXY_SCHEMES = ("http", "https", "socks5", "socks5h")
# no_proxy 只做最基本的字符白名单：逗号分隔的域名/IP/通配，不允许空白与引号
_NO_PROXY_RE = re.compile(r"^[A-Za-z0-9.*,_:\[\]/-]*$")


class NetworkSettingsError(ValueError):
    """代理 / 镜像地址不合法"""


def _normalize_url(raw: str, *, field: str, schemes: tuple[str, ...] = ("http", "https")) -> str:
    """校验并规范化 URL；空串表示未配置。

    - 没写协议时按 https 补全（用户经常只填 ghfast.top）
    - 拒绝空白字符、以 - 开头的值、非白名单协议
    """
    value = (raw or "").strip()
    if not value:
        return ""
    if any(ch.isspace() for ch in value):
        raise NetworkSettingsError(f"{field}不能包含空白字符")
    if value.startswith("-"):
        raise NetworkSettingsError(f"{field}不合法")
    if "://" not in value:
        value = f"https://{value}"
    parsed = urlparse(value)
    if parsed.scheme not in schemes:
        raise NetworkSettingsError(
            f"{field}仅支持 {' / '.join(s + '://' for s in schemes)} 形式"
        )
    if not parsed.netloc:
        raise NetworkSettingsError(f"{field}缺少主机名")
    return value


def normalize_mirror(raw: str) -> str:
    """GitHub 镜像前缀；空串表示未配置。统一补全结尾的 /（前缀拼接依赖它）。"""
    value = _normalize_url(raw, field="GitHub 加速地址")
    if value and not value.endswith("/"):
        value += "/"
    return value


def normalize_pip_index(raw: str) -> str:
    return _normalize_url(raw, field="pip 镜像源")


def normalize_proxy(raw: str, *, field: str) -> str:
    return _normalize_url(raw, field=field, schemes=_PROXY_SCHEMES)


def normalize_no_proxy(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        return ""
    if not _NO_PROXY_RE.match(value):
        raise NetworkSettingsError(
            "不走代理的地址只能包含域名 / IP / 通配符 / 端口，用逗号分隔，不能有空格"
        )
    return value


# 前缀式 GitHub 加速服务支持的域名：仓库、raw、gist 与 API。
# 版本检查用的是 api.github.com，必须一起纳入，否则"开了加速"却仍在直连。
_GITHUB_PROXY_HOSTS = (
    "github.com",
    "www.github.com",
    "api.github.com",
    "raw.githubusercontent.com",
    "gist.github.com",
    "gist.githubusercontent.com",
)


def _is_github_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in _GITHUB_PROXY_HOSTS


class NetworkSettingsStore:
    """代理 / GitHub 加速 / pip 源的读写（JSON 文件 + 进程内缓存）"""

    def __init__(self) -> None:
        self._cache: dict | None = None
        self._cache_path: str | None = None

    # ---------- 路径与读写 ----------

    def _settings_file(self) -> str:
        """运行时读取路径：Docker / 测试会在进程启动后设置 NETWORK_SETTINGS_FILE。"""
        return os.environ.get("NETWORK_SETTINGS_FILE") or SETTINGS_FILE

    def _load(self) -> dict:
        path = self._settings_file()
        if self._cache is not None and self._cache_path == path:
            return self._cache

        data = deepcopy(DEFAULTS)
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    data = self._sanitize(raw)
            except (json.JSONDecodeError, OSError, NetworkSettingsError) as e:
                # 配置损坏不应该让整个应用起不来：告警并回退默认值
                logger.warning("读取网络设置失败，回退默认值: %s", e)
                data = deepcopy(DEFAULTS)
        self._cache = data
        self._cache_path = path
        return data

    def _sanitize(self, raw: dict) -> dict:
        """把磁盘上的 JSON 收敛成完整结构（容忍缺字段 / 多余字段 / 脏值）。"""
        proxy_raw = raw.get("proxy")
        github_raw = raw.get("github")
        pip_raw = raw.get("pip")
        proxy: dict = proxy_raw if isinstance(proxy_raw, dict) else {}
        github: dict = github_raw if isinstance(github_raw, dict) else {}
        pip: dict = pip_raw if isinstance(pip_raw, dict) else {}
        defaults = DEFAULTS
        return {
            "proxy": {
                "enabled": bool(proxy.get("enabled", defaults["proxy"]["enabled"])),
                "http_proxy": normalize_proxy(
                    str(proxy.get("http_proxy") or ""), field="HTTP 代理地址"
                ),
                "https_proxy": normalize_proxy(
                    str(proxy.get("https_proxy") or ""), field="HTTPS 代理地址"
                ),
                "no_proxy": normalize_no_proxy(
                    str(proxy.get("no_proxy", defaults["proxy"]["no_proxy"]))
                ),
            },
            "github": {
                "enabled": bool(github.get("enabled", defaults["github"]["enabled"])),
                "mirror": normalize_mirror(
                    str(github.get("mirror") or defaults["github"]["mirror"])
                ),
            },
            "pip": {
                "enabled": bool(pip.get("enabled", defaults["pip"]["enabled"])),
                "index_url": normalize_pip_index(str(pip.get("index_url") or "")),
            },
        }

    def get(self) -> dict:
        return deepcopy(self._load())

    def save(self, payload: dict) -> dict:
        """校验并原子写入（先写临时文件再 replace，避免半截 JSON）。"""
        data = self._sanitize(payload if isinstance(payload, dict) else {})
        if data["proxy"]["enabled"] and not (
            data["proxy"]["http_proxy"] or data["proxy"]["https_proxy"]
        ):
            raise NetworkSettingsError("启用代理时至少填写 HTTP 或 HTTPS 代理地址")

        path = self._settings_file()
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except OSError as e:
            # 写盘失败时不让内存缓存与磁盘不一致
            self._cache = None
            raise NetworkSettingsError(f"保存网络设置失败: {e}") from e

        self._cache = data
        self._cache_path = path
        return deepcopy(data)

    def reset_cache(self) -> None:
        """仅用于测试 / 外部修改文件后强制重读"""
        self._cache = None

    # ---------- 派生：给子进程 / pip / git 用 ----------

    def proxy_env(self) -> dict[str, str]:
        """子进程代理环境变量；未启用时返回空 dict（等于不干预）。

        同时给大写与小写两种键：git/curl 读小写（http_proxy），
        Python requests / urllib 读大写（HTTPS_PROXY），两边都要有。
        """
        proxy = self._load()["proxy"]
        if not proxy["enabled"]:
            return {}
        http = proxy["http_proxy"] or proxy["https_proxy"]
        https = proxy["https_proxy"] or proxy["http_proxy"]
        env: dict[str, str] = {}
        if http:
            env["HTTP_PROXY"] = env["http_proxy"] = http
        if https:
            env["HTTPS_PROXY"] = env["https_proxy"] = https
        if proxy["no_proxy"]:
            env["NO_PROXY"] = env["no_proxy"] = proxy["no_proxy"]
        return env

    def pip_index_url(self, fallback: str = "") -> str:
        """pip 安装用的 --index-url。

        - 启用加速：用页面配置的镜像源；页面留空则退到 fallback
          （环境变量 RUNTIME_DEPS_PIP_INDEX_URL，再往下是镜像内 /etc/pip.conf）
        - 关闭加速：显式用官方 PyPI，覆盖镜像内 /etc/pip.conf，做到"关了就真的走官方"
        """
        pip = self._load()["pip"]
        if not pip["enabled"]:
            return OFFICIAL_PYPI_INDEX
        return pip["index_url"] or (fallback or "")

    def effective_pip_index(self) -> str:
        """把"留空跟随内置源"解析成具体地址，供页面展示与连通性测试。"""
        from app.core.config import get_settings

        return (
            self.pip_index_url(get_settings().RUNTIME_DEPS_PIP_INDEX_URL or "")
            or DEFAULT_PIP_INDEX
        )

    def proxy_github_url(self, url: str) -> str:
        """把 GitHub 的 http(s) 地址套上镜像前缀（幂等）。

        比 rewrite_github 更通用：除了仓库地址，也覆盖 api.github.com，
        供系统信息读取 tag 列表时使用。git@ / ssh 不做改写（前缀服务只走 HTTPS）。
        """
        value = (url or "").strip()
        if not value:
            return value
        github = self._load()["github"]
        mirror = str(github["mirror"])
        if not github["enabled"] or not mirror:
            return value
        # 已经是镜像地址（重复保存 / 复用 origin）时不要再套一层
        if value.startswith(mirror):
            return value
        if not value.startswith(("http://", "https://")):
            return value
        if not _is_github_url(value):
            return value
        return mirror + value

    def rewrite_github(self, url: str) -> str:
        """兼容旧调用：仓库地址的镜像改写，语义同 proxy_github_url。"""
        return self.proxy_github_url(url)

    def urllib_proxies(self) -> dict[str, str]:
        """urllib 的 ProxyHandler 只认小写键；把代理设置转成它要的格式。"""
        return {
            key.lower(): value
            for key, value in self.proxy_env().items()
            if key.lower() in ("http", "https")
        }

    def snapshot(self) -> dict:
        """供 GET /api/network 展示：设置 + 当前实际生效的值。"""
        data = self._load()
        return {
            "settings": deepcopy(data),
            "effective": {
                "proxy_enabled": data["proxy"]["enabled"],
                "proxy_env": sorted(self.proxy_env().keys()),
                "pip_index_url": self.effective_pip_index(),
                "pip_accelerated": data["pip"]["enabled"],
                "github_mirror": data["github"]["mirror"] if data["github"]["enabled"] else "",
                "defaults": {
                    "github_mirror": DEFAULT_GITHUB_MIRROR,
                    "pip_index_url": DEFAULT_PIP_INDEX,
                    "no_proxy": DEFAULT_NO_PROXY,
                },
            },
            # 预设只做展示；用户仍可自由输入任意地址，保存时照常走同一套校验。
            "presets": {
                "github_mirrors": [dict(item) for item in GITHUB_MIRROR_PRESETS],
                "pip_indexes": [dict(item) for item in PIP_INDEX_PRESETS],
            },
        }


# 全局单例（git_ops / runtime_deps / API 共用）
network_settings = NetworkSettingsStore()
