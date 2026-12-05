import os
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置，从 .env 文件加载"""

    # coin11-tb 内置路径（空字符串表示使用默认内置路径）
    COIN11_TB_PATH: str = ""
    # coin11-tb 远程仓库地址
    COIN11_TB_REPO_URL: str = "https://github.com/czl0325/coin11-tb.git"

    # ADB 可执行文件路径
    ADB_PATH: str = "adb"

    # 服务监听地址
    HOST: str = "127.0.0.1"

    # 服务监听端口
    PORT: int = 8000

    # 局域网网段覆盖值（可选，前三段，如 "192.168.31"）。设置后优先于自动探测。
    # Docker 部署必配：容器内只能探测到虚拟网桥网段，无法得知宿主机真实局域网。
    # 手机扫码配对需后端 0.0.0.0 监听且手机与宿主机同网。
    LAN_SUBNET_OVERRIDE: str = ""

    # CORS 允许的来源（JSON 数组字符串；pydantic-settings 对 list[str] 自动做 JSON 解析）
    CORS_ORIGINS: list[str] = [
        "http://localhost:6173",
        "http://127.0.0.1:6173",
    ]

    # WebSocket 鉴权 Token（本地单用户场景用简单 token）
    # 前端在构建期经 VITE_WS_TOKEN 注入（Dockerfile 用同名 ARG 同时注入两侧保证配对）；
    # 修改此值必须同步重建前端（Docker：--build-arg WS_AUTH_TOKEN=<新值> 重建镜像），
    # 否则 WS 因 token 失配全部 403。
    WS_AUTH_TOKEN: str = "coin11-control-token"

    # API 鉴权 Token（可选，默认关闭以保持向后兼容）
    # 设置后：所有 /api/* 请求必须携带 Authorization: Bearer <token> 或 X-API-Token 头，
    # /api/health 始终豁免（供健康检查使用）。监听非回环地址时强烈建议设置。
    API_AUTH_TOKEN: str | None = None

    # 日志级别（DEBUG / INFO / WARNING / ERROR）
    LOG_LEVEL: str = "INFO"

    # 单任务总时长上限（秒）。脚本耗时波动很大（实测芭芭农场 20~35 分钟），
    # 旧的硬编码 1800s 会让正常推进的任务被腰斩。<=0 表示不限制。
    TASK_TIMEOUT_SECONDS: float = 3600.0

    # 任务"无输出"阈值（秒）：连续这么久没有新的输出行，判定为卡死并终止。
    # 脚本正常工作时会持续打印进度；而 check_verify / find_farm_btn /
    # czl 的"升级赛车"等 while True 循环一旦条件不满足就会永远转下去且不打印，
    # 这才是"中途卡住"的正确检测方式（仅靠总时长只能等它跑满）。
    # <=0 表示关闭空闲检测。
    TASK_IDLE_TIMEOUT_SECONDS: float = 600.0

    # ---- 本项目（平台镜像）版本监控 ----
    # 页面顶部横幅会提示"平台镜像有新版本"，来源是镜像仓库的 tag 列表。
    # 关掉后完全不发起检查（离线部署可设为 0）。
    PROJECT_UPDATE_CHECK: bool = True
    # 镜像地址（GHCR 的 registry API：/token + /tags/list）
    PROJECT_UPDATE_IMAGE: str = "ghcr.io/hurttttr/coin11-control"
    # 检查结果缓存时长（秒）。镜像发版不频繁，6 小时足够，也避免反复打 registry。
    PROJECT_UPDATE_TTL_SECONDS: float = 21600.0
    # 单次检查的网络超时（秒）；离线/内网环境靠它快速失败。
    PROJECT_UPDATE_TIMEOUT_SECONDS: float = 8.0

    # ---- 任务脚本运行时依赖（镜像瘦身：构建期不装，首次执行任务时按需下载）----
    # 依赖安装目录。留空则跟随 coin11-tb 所在的数据目录（Docker 下即
    # /app/data/py-deps，与 /app/data 同卷持久化）。
    RUNTIME_DEPS_DIR: str = ""
    # 是否允许"首次执行任务时自动下载脚本依赖"。
    # Docker 镜像默认 1（镜像不含 torch/easyocr 等重型依赖）；
    # 需要离线/内网部署时可设为 0，改用 WITH_SCRIPT_DEPS=1 构建自带依赖的镜像。
    RUNTIME_DEPS_AUTO_INSTALL: bool = True
    # 脚本依赖需求文件（相对项目根目录或绝对路径）。
    # 由 pyproject.toml 的 coin11tb 依赖组经 uv export 生成，torch 除外。
    RUNTIME_DEPS_REQUIREMENTS: str = "requirements-coin11tb-docker.txt"
    # 额外需求文件（逗号分隔，相对项目根目录或绝对路径）。
    # 例：coin11_tb/requirements.txt —— 让上游仓库新增的依赖也能自动装进来。
    RUNTIME_DEPS_EXTRA_REQUIREMENTS: str = ""
    # pip 主索引。留空 = 用 pip 自己的配置（Docker 镜像内置 /etc/pip.conf，
    # 默认清华源）；只有需要内网源时才填，例如
    # https://pypi.tuna.tsinghua.edu.cn/simple
    RUNTIME_DEPS_PIP_INDEX_URL: str = ""
    # torch 的 CPU 轮子专用源（PyPI 的 linux torch 默认是 CUDA 构建，会多占 ~2 GB）
    RUNTIME_DEPS_TORCH_INDEX_URL: str = "https://download.pytorch.org/whl/cpu"
    # pip 下载缓存目录（留空走容器内默认缓存，重建容器即失效）。
    # 指向持久卷可让"镜像升级后重装依赖"复用已下载的 wheel。
    RUNTIME_DEPS_PIP_CACHE_DIR: str = ""
    # 单次安装超时（秒）；<=0 表示不限制
    RUNTIME_DEPS_INSTALL_TIMEOUT_SECONDS: float = 1800.0

    # 截图流帧率（仅在前端有 WebSocket 观看者时采集）。
    # 任务执行中降频：screencap -p 单帧约 1.7MB / 1.5s，会与 uiautomator2
    # 的元素查询争抢同一台手机的 CPU 和同一条 WiFi ADB 链路，实测能把脚本
    # 拖慢一倍以上。降到 1fps 仍可观察进度，同时把设备让给脚本。
    SCREENCAST_FPS: float = 2.0
    SCREENCAST_FPS_DURING_TASK: float = 1.0

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def coin11_tb_path_resolved(self) -> str:
        """获取 coin11-tb 绝对路径

        如果 COIN11_TB_PATH 非空，直接使用该值；
        否则使用后端项目根目录下的 coin11_tb/ 内置路径
        """
        if self.COIN11_TB_PATH:
            return self.COIN11_TB_PATH
        # 默认：后端项目根目录下的 coin11_tb/
        backend_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(backend_root, "coin11_tb")


@lru_cache
def get_settings() -> Settings:
    """获取全局单例配置"""
    return Settings()
