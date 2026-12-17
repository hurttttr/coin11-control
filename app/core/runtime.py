"""运行环境信息 —— 应用版本与部署形态。

版本管理页需要区分两件事：
- 平台自身版本（镜像/源码版本）：Docker 部署下只能通过镜像升级，页面无法自更新；
- 任务脚本仓库（coin11-tb）版本：可在页面内检查与拉取。
"""

import os
import tomllib
from functools import lru_cache
from importlib import metadata
from pathlib import Path


@lru_cache
def app_version() -> str:
    """源码和镜像读同一份项目元数据，独立安装时读取包版本。"""
    manifest = Path(__file__).resolve().parents[2] / "pyproject.toml"
    if manifest.is_file():
        with manifest.open("rb") as stream:
            return str(tomllib.load(stream)["project"]["version"])
    return metadata.version("coin11-control")


def deployment_mode() -> str:
    """部署形态：docker | source。

    镜像构建期显式注入 COIN11_DEPLOYMENT=docker；未注入的自建镜像
    回退检测 /.dockerenv（Docker 默认创建）。
    """
    if os.environ.get("COIN11_DEPLOYMENT", "").strip().lower() == "docker":
        return "docker"
    return "docker" if os.path.exists("/.dockerenv") else "source"
