"""任务脚本运行时依赖的按需安装 —— 镜像瘦身机制。

背景
----
coin11-tb 的任务脚本在 `import utils` 阶段就依赖 torch / easyocr / opencv /
ddddocr / onnxruntime / uiautomator2 等重型包（安装后约 1.5 GB）。把这些全部
打进镜像会让镜像接近 2 GB，而它们只在"跑脚本"时才需要：API、设备管理、版本
管理、截图等业务代码（app/）没有任何模块 import 它们。

策略
----
- 镜像只装后端自身依赖（fastapi/uvicorn 等，几十 MB）；
- 首次真正执行任务前，按需求文件把脚本依赖下载到**持久卷**（Docker 下默认
  /app/data/py-deps，跟着 /app/data 一起持久化，重建容器不必重新下载）；
- 安装走 `pip --target`，通过 PYTHONPATH 提供给任务子进程，不改动镜像自带
  site-packages —— 老镜像（WITH_SCRIPT_DEPS=1）与本地 uv 环境探测即通过，
  完全跳过下载；
- 需求文件内容变化（镜像升级）→ 指纹不匹配 → 自动重装到干净目录。

为何不用 venv
-------------
venv 会在 bin/ 下建指向 /usr/local/bin/python 的软链接，Docker Desktop 的
Windows bind mount（docker-compose.windows.yml）建不出这种软链接，会把整套
部署搞挂。`pip --target` + PYTHONPATH 在 bind mount / named volume 上都稳。

需求文件
--------
- requirements-coin11tb-docker.txt：脚本依赖（uv export 生成，torch 除外）
- requirements-torch-cpu.txt：torch / torchvision 的 CPU 构建（单独走 CPU 源）
- RUNTIME_DEPS_EXTRA_REQUIREMENTS：可选的额外需求文件（逗号分隔），用于
  coin11-tb 上游仓库自带 requirements 的场景
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import os
import shutil
import sys
import time
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import datetime

from app.core.config import get_settings
from app.services.network_settings import network_settings

logger = logging.getLogger(__name__)

# 依赖画像名（按"项目"分组；后续接别的上游仓库时新增画像即可）
PROFILE_NAME = "coin11-tb"

# 探测用 import 名：只做 find_spec 路径查找，不真正 import 重型模块
#（torch / easyocr 一旦 import 会占数百 MB 内存，easyocr 还会触发模型下载）
PROBE_MODULES: tuple[str, ...] = (
    "numpy",
    "cv2",
    "PIL",
    "ddddocr",
    "easyocr",
    "torch",
    "torchvision",
    "onnxruntime",
    "skimage",
    "scipy",
    "uiautomator2",
    "uiautodev",
    "pytesseract",
    "selenium",
)

_PROBE_CODE = (
    "import importlib.util as u, json, sys\n"
    "print(json.dumps([m for m in sys.argv[1:] if u.find_spec(m) is None]))\n"
)

# 状态日志内存上限（GET /api/deps 的调试窗口）
_MAX_LOG_LINES = 300
# 单条 pip 输出截断长度（避免超长报错刷屏）
_MAX_LINE = 400
# 安装失败后的冷却时间（秒）：网络故障时不要每个任务都触发一次全量重装
_FAILURE_COOLDOWN = 30.0
# 探测子进程超时（秒）——find_spec 是纯路径查找，正常 <0.5s
_PROBE_TIMEOUT = 60.0

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

LogCallback = Callable[[str], Awaitable[None] | None]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class RuntimeDependencyManager:
    """按项目画像按需安装脚本依赖（模块级单例，进程内共享安装状态）。

    线程/协程安全：安装通过 asyncio.Lock + 独立 task 单飞，多个任务同时触发
    只会跑一次 pip；等待方用 asyncio.shield 等待，被取消（停止队列）不会把
    安装杀在半途。
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._install_task: asyncio.Task[bool] | None = None
        self._subscribers: list[LogCallback] = []
        self._log: deque[str] = deque(maxlen=_MAX_LOG_LINES)
        self._status = "unknown"  # unknown | missing | disabled | ready | installing | error
        self._message = ""
        self._missing: list[str] = []
        self._started_at: str | None = None
        self._finished_at: str | None = None
        self._ready_cached = False
        # 依赖是否由解释器/镜像自带（此时不注入 py-deps 的 PYTHONPATH）
        self._use_builtin = False
        # 用 -inf 而不是 0.0：time.monotonic() 是「开机以来的秒数」，
        # 在刚启动的 CI runner 上可能还不到 _FAILURE_COOLDOWN（30s），
        # 用 0.0 当「从未失败」哨兵会让首次安装被误判成冷却期内而直接失败。
        self._last_failure_at = float("-inf")
        self._last_extra_warning = ""

    # ---------- 路径 ----------

    @property
    def requirements_file(self) -> str:
        """脚本依赖需求文件（镜像内随源码一起打进 /app）。"""
        name = (get_settings().RUNTIME_DEPS_REQUIREMENTS or "").strip()
        if not name:
            name = "requirements-coin11tb-docker.txt"
        return name if os.path.isabs(name) else os.path.join(_PROJECT_ROOT, name)

    @property
    def torch_requirements_file(self) -> str:
        """torch / torchvision 的 CPU 需求文件（不存在时退化为不单独装）。"""
        return os.path.join(_PROJECT_ROOT, "requirements-torch-cpu.txt")

    def _extra_requirements(self) -> list[str]:
        """配置的额外需求文件（RUNTIME_DEPS_EXTRA_REQUIREMENTS，逗号分隔）。

        典型用法：把 coin11-tb 仓库自带的 requirements.txt 一并装进来
        （`coin11_tb/requirements.txt`），这样上游新增依赖时无需重建镜像。
        """
        raw = (get_settings().RUNTIME_DEPS_EXTRA_REQUIREMENTS or "").strip()
        if not raw:
            return []
        result: list[str] = []
        missing: list[str] = []
        for item in raw.split(","):
            item = item.strip()
            if not item:
                continue
            path = item if os.path.isabs(item) else os.path.join(_PROJECT_ROOT, item)
            path = os.path.normpath(path)
            if os.path.isfile(path):
                if path not in result:
                    result.append(path)
            else:
                missing.append(path)
        if missing and ",".join(missing) != self._last_extra_warning:
            # 只在内容变化时告警一次，避免每个任务刷同一行
            self._last_extra_warning = ",".join(missing)
            logger.warning(
                "[依赖] RUNTIME_DEPS_EXTRA_REQUIREMENTS 指定的文件不存在，已忽略: %s",
                ", ".join(missing),
            )
        return result

    def _requirement_files(self) -> list[str]:
        """参与指纹与安装的全部需求文件（仅存在的）。"""
        files: list[str] = []
        torch_req = self.torch_requirements_file
        if os.path.isfile(torch_req):
            files.append(torch_req)
        main_req = self.requirements_file
        if os.path.isfile(main_req):
            files.append(main_req)
        files.extend(self._extra_requirements())
        return files

    @property
    def deps_root(self) -> str:
        """依赖根目录。

        默认跟随 coin11-tb 所在的数据目录：Docker 下是 /app/data/py-deps，
        与 /app/data 同卷（持久化）；本地开发是项目根目录下的 py-deps/。
        """
        configured = (get_settings().RUNTIME_DEPS_DIR or "").strip()
        if configured:
            return os.path.abspath(os.path.expanduser(configured))
        parent = os.path.dirname(os.path.abspath(get_settings().coin11_tb_path_resolved))
        return os.path.join(parent, "py-deps")

    @property
    def lib_dir(self) -> str:
        """pip --target 的安装目录（运行时 PYTHONPATH 指向它）。"""
        return os.path.join(self.deps_root, "site-packages")

    @property
    def marker_path(self) -> str:
        """安装指纹文件：记录"上次成功安装对应的需求文件内容哈希"。"""
        return os.path.join(self.deps_root, "install-state.json")

    # ---------- 子进程环境 ----------

    def env(self) -> dict[str, str]:
        """给任务子进程注入的额外环境变量（安装目录存在时才有意义）。

        预装镜像里依赖已在解释器自己的 site-packages，此时【不注入】PYTHONPATH：
        否则持久卷里"上一代"依赖会盖住镜像内新版（PYTHONPATH 优先级高于
        site-packages），升级镜像后反而跑的是旧版本。
        """
        if self._use_builtin:
            return {}
        lib = self.lib_dir
        if not os.path.isdir(lib):
            return {}
        existing = os.environ.get("PYTHONPATH", "")
        value = lib if not existing else lib + os.pathsep + existing
        return {"PYTHONPATH": value}

    # ---------- 指纹 / 状态文件 ----------

    def _fingerprint(self) -> str:
        """需求文件内容 + 解释器/平台信息的哈希，用于判断"要不要重装"。"""
        digest = hashlib.sha256()
        digest.update(f"{PROFILE_NAME}|{sys.version}|{sys.platform}".encode())
        for path in self._requirement_files():
            digest.update(f"|{os.path.basename(path)}|".encode())
            try:
                with open(path, "rb") as f:
                    digest.update(f.read())
            except OSError:
                digest.update(b"<unreadable>")
        return digest.hexdigest()[:16]

    def _read_marker(self) -> dict | None:
        try:
            with open(self.marker_path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _write_marker(self, fingerprint: str, source: str) -> None:
        payload = {
            "profile": PROFILE_NAME,
            "fingerprint": fingerprint,
            "source": source,  # install | preinstalled
            "python": sys.executable,
            "installed_at": _now(),
        }
        tmp = self.marker_path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.marker_path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.marker_path)
        except OSError as e:
            logger.debug("[依赖] 写入安装指纹失败（不影响使用）: %s", e)

    # ---------- 探测 ----------

    async def probe(self, *, include_lib: bool = True) -> list[str]:
        """返回当前解释器中缺失的模块名。

        Args:
            include_lib: 是否把按需安装目录（py-deps）算进来。传 False 用于判断
                "解释器/镜像自带依赖是否够用"，从而区分依赖来源是镜像还是持久卷。

        探测失败（子进程起不来 / JSON 解析失败）时返回空列表：宁可让脚本自己
        抛 ImportError，也不要在环境异常时贸然触发 1.5 GB 下载。
        """
        extra = self.env() if include_lib else {}
        env = {**os.environ, **extra, "PYTHONUNBUFFERED": "1"}
        if not include_lib:
            # 调用方明确要求"只算解释器自带"，把可能已存在的 PYTHONPATH 摘掉
            env.pop("PYTHONPATH", None)
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                _PROBE_CODE,
                *PROBE_MODULES,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            out, err = await asyncio.wait_for(proc.communicate(), timeout=_PROBE_TIMEOUT)
        except (TimeoutError, OSError) as e:
            logger.warning("[依赖] 探测脚本依赖失败，跳过检查: %s", e)
            return []

        if proc.returncode != 0:
            logger.warning(
                "[依赖] 探测进程退出码 %s: %s",
                proc.returncode,
                err.decode("utf-8", "replace")[:200],
            )
            return []
        try:
            missing = json.loads(out.decode("utf-8", "replace") or "[]")
        except json.JSONDecodeError:
            logger.warning("[依赖] 探测输出无法解析，跳过检查")
            return []
        return [str(m) for m in missing if isinstance(m, str)]

    async def _check_ready(self) -> tuple[bool, str]:
        """探测依赖是否可用，返回 (是否就绪, 原因)。"""
        missing = await self.probe()
        self._missing = missing
        if missing:
            return False, f"缺少 {len(missing)} 个模块"

        # 解释器自带（预装镜像 / 本地 uv 环境）就够用 → 以镜像为准：
        #   - 不把持久卷里的旧依赖注入子进程（PYTHONPATH 会盖住镜像内新版）；
        #   - 忽略卷里可能过期的指纹，避免"升级镜像后白下 1.5 GB"。
        if not await self.probe(include_lib=False):
            self._use_builtin = True
            self._write_marker(self._fingerprint(), "preinstalled")
            return True, "已内置"

        self._use_builtin = False
        fingerprint = self._fingerprint()
        marker = self._read_marker()
        if marker is None:
            # 依赖已在解释器里（镜像 WITH_SCRIPT_DEPS=1 / 本地 uv 环境）：
            # 记录指纹只是为了让"需求文件变了"在下次启动时能被识别，不触发下载。
            self._write_marker(fingerprint, "preinstalled")
            return True, "已内置"
        if marker.get("fingerprint") != fingerprint:
            return False, "需求文件已更新"
        return True, "已就绪"

    # ---------- 安装 ----------

    def _pip_args(self) -> list[str]:
        settings = get_settings()
        args = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-input",
            "--progress-bar",
            "off",
            "--no-warn-script-location",
            "--target",
            self.lib_dir,
            "--upgrade",
        ]
        files = self._requirement_files()
        for path in files:
            args += ["-r", path]
        # torch 的 CPU 轮子只发布在 download.pytorch.org，作为额外源参与解析：
        # PyPI 上的 linux torch 默认带 CUDA 依赖（多占 ~2GB），CPU 构建版本号带
        # +cpu 本地段（2.14.1+cpu > 2.14.1），解析时会被优先选中。
        if settings.RUNTIME_DEPS_TORCH_INDEX_URL:
            args += ["--extra-index-url", settings.RUNTIME_DEPS_TORCH_INDEX_URL]
        # 网页「设置 → 依赖与加速」里的 pip 开关优先：
        #   开 = 用页面配置的镜像源；关 = 显式官方 PyPI（覆盖镜像内 /etc/pip.conf）。
        # 都没配置时留空，pip 会退回 pip.conf（镜像默认国内源）。
        index_url = network_settings.pip_index_url(settings.RUNTIME_DEPS_PIP_INDEX_URL or "")
        if index_url:
            args += ["--index-url", index_url]
        return args

    def _prepare_dirs(self) -> None:
        """清空并重建安装目录（pip --target 对残留的旧版本处理不可靠）。"""
        root = self.deps_root
        os.makedirs(root, exist_ok=True)
        lib = self.lib_dir
        if os.path.isdir(lib):
            shutil.rmtree(lib, ignore_errors=True)
        os.makedirs(lib, exist_ok=True)
        for path in (self.marker_path, self.marker_path + ".tmp"):
            try:
                os.remove(path)
            except OSError:
                pass

    def _strip_torch_extras(self) -> None:
        """剥掉 torch 的 test/ 与 include/（仅编译与测试用，约 150 MB）。"""
        for name in ("test", "include"):
            path = os.path.join(self.lib_dir, "torch", name)
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)

    async def _ensure_pip(self) -> None:
        """确认解释器有 pip；没有就用标准库 ensurepip 引导。

        uv 创建的 venv 可以不带 pip（`uv sync` 默认不装），而本模块靠
        `python -m pip` 安装，所以先探测一次，缺了就 ensurepip 补上。
        """
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "pip",
            "--version",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if await proc.wait() == 0:
            return

        await self._emit("[依赖] 当前解释器没有 pip，使用 ensurepip 引导安装…")
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "ensurepip",
            "--upgrade",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate()
        if proc.returncode != 0:
            detail = out.decode("utf-8", "replace").strip()[-300:]
            raise RuntimeError(
                "当前解释器缺少 pip，且 ensurepip 引导失败"
                f"（{detail or '无输出'}）；请先安装 pip 后重试"
            )

    async def _run_pip(self, args: list[str]) -> int:
        settings = get_settings()
        env = {
            **os.environ,
            **network_settings.proxy_env(),
            "PYTHONUNBUFFERED": "1",
            "PIP_NO_INPUT": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        }
        cache_dir = (settings.RUNTIME_DEPS_PIP_CACHE_DIR or "").strip()
        if cache_dir:
            env["PIP_CACHE_DIR"] = cache_dir

        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
        )

        async def pump() -> None:
            stream = proc.stdout
            assert stream is not None
            while True:
                raw = await stream.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", "replace").strip()
                if line:
                    await self._emit(f"[pip] {line[:_MAX_LINE]}")

        timeout = settings.RUNTIME_DEPS_INSTALL_TIMEOUT_SECONDS
        try:
            await asyncio.wait_for(
                asyncio.gather(pump(), proc.wait()),
                timeout=timeout if timeout and timeout > 0 else None,
            )
        except TimeoutError as e:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
            raise RuntimeError(f"安装超时（>{int(timeout)} 秒）") from e
        return proc.returncode or 0

    async def _install(self) -> bool:
        """真正执行安装（单飞，由 ensure 派发的独立 task 调用）。"""
        self._status = "installing"
        self._message = "正在下载并安装任务脚本依赖"
        self._started_at = _now()
        self._finished_at = None
        self._ready_cached = False
        # 即将往持久卷装东西：从这一刻起依赖来源是卷，必须注入 PYTHONPATH
        self._use_builtin = False
        started = time.monotonic()

        try:
            files = self._requirement_files()
            if self.requirements_file not in files:
                raise RuntimeError(
                    f"需求文件不存在: {self.requirements_file}"
                    "（镜像需包含该文件，或用 RUNTIME_DEPS_REQUIREMENTS 指定）"
                )

            await self._emit(
                f"[依赖] 安装任务脚本依赖到 {self.lib_dir}"
                "（torch/easyocr/opencv 等，约 1.5 GB，视网速 3~15 分钟；仅首次需要）"
            )
            await asyncio.to_thread(self._prepare_dirs)
            await self._ensure_pip()
            args = self._pip_args()
            await self._emit("[依赖] $ " + " ".join(args[1:]))
            rc = await self._run_pip(args)
            if rc != 0:
                raise RuntimeError(f"pip 退出码 {rc}（详见上方 [pip] 输出）")

            await asyncio.to_thread(self._strip_torch_extras)

            # CPU 轮子源不可用时 pip 会退回 PyPI 的 CUDA 构建（附带 nvidia-* 约 2 GB），
            # 功能可用但白占磁盘，这里提示一下怎么换回 CPU 版。
            if os.path.isdir(os.path.join(self.lib_dir, "nvidia")):
                await self._emit(
                    "[依赖] 警告：本次装入的是 CUDA 版 torch（额外 ~2 GB）。"
                    "如需 CPU 版，确认 RUNTIME_DEPS_TORCH_INDEX_URL 可访问后"
                    "执行 POST /api/deps/install?force=true"
                )

            missing = await self.probe()
            if missing:
                self._missing = missing
                raise RuntimeError(
                    "安装完成但仍无法导入: " + ", ".join(missing[:8])
                )

            await asyncio.to_thread(self._write_marker, self._fingerprint(), "install")
            self._missing = []
            self._status = "ready"
            self._ready_cached = True
            self._message = "依赖已就绪"
            await self._emit(
                f"[依赖] 安装完成（{int(time.monotonic() - started)} 秒），"
                "后续任务直接复用，重建容器也不会重复下载"
            )
            return True
        except Exception as e:  # noqa: BLE001 - 任何失败都要落进状态供前端展示
            self._status = "error"
            self._message = str(e)
            self._last_failure_at = time.monotonic()
            logger.exception("[依赖] 安装失败")
            await self._emit(f"[依赖] 安装失败: {e}")
            return False
        finally:
            self._finished_at = _now()

    async def ensure(self, log: LogCallback | None = None, force: bool = False) -> bool:
        """确保脚本依赖可用。

        Args:
            log: 日志回调（async 或 sync 均可），安装过程会实时推送进度；
            force: 忽略探测结果与指纹，强制重装（GET/POST /api/deps 手动触发用）。

        Returns:
            True  = 可以执行脚本；
            False = 依赖不可用（调用方应把任务标记失败，并在日志里给出原因）。
        """
        settings = get_settings()
        if not settings.RUNTIME_DEPS_AUTO_INSTALL and not force:
            # 显式关闭：假定镜像/环境已内置依赖，连探测都跳过（测试环境就是这么跑）
            self._status = "disabled"
            self._message = "自动安装已关闭（RUNTIME_DEPS_AUTO_INSTALL=0）"
            return True

        if log is not None:
            self._subscribers.append(log)
        try:
            if self._ready_cached and not force:
                return True

            if not force:
                await self._emit("[依赖] 检查任务脚本运行时依赖…")
                ready, reason = await self._check_ready()
                if ready:
                    self._status = "ready"
                    self._message = reason
                    self._ready_cached = True
                    return True
                await self._emit(f"[依赖] {reason}，准备下载")

            # 冷却：刚刚失败过就别让每个任务都触发一次全量下载
            if not force and time.monotonic() - self._last_failure_at < _FAILURE_COOLDOWN:
                self._message = (
                    f"依赖安装刚失败过，{int(_FAILURE_COOLDOWN)} 秒内不重试；"
                    "可稍后重试或调用 POST /api/deps/install?force=true"
                )
                return False

            async with self._lock:
                if self._ready_cached and not force:
                    return True
                task = self._install_task
                # 防御：_install_task 必须始终是【安装任务】本身。历史 bug 是
                # start_background_install 把包装 ensure 的 task 存进了这个字段，
                # 于是这里拿到的是【当前协程自己】→ await shield(self) 永久死锁
                # （表现为状态卡在 unknown、无 pip 子进程）。
                if task is None or task.done() or task is asyncio.current_task():
                    task = asyncio.create_task(self._install())
                    self._install_task = task
            # shield：等待方被取消（停止队列）不会把安装杀在半途
            return await asyncio.shield(task)
        finally:
            if log is not None:
                try:
                    self._subscribers.remove(log)
                except ValueError:
                    pass

    # ---------- 日志 ----------

    async def _emit(self, text: str) -> None:
        self._log.append(text)
        logger.info("%s", text)
        for callback in list(self._subscribers):
            try:
                result = callback(text)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                logger.debug("[依赖] 日志回调失败", exc_info=True)

    @property
    def message(self) -> str:
        """最近一次检查/安装的结果说明（失败原因直接写进任务日志）。"""
        return self._message

    # ---------- API ----------

    async def refresh_status(self) -> dict:
        """首次访问状态接口时补一次探测，让页面能直接显示"已就绪 / 未安装"。

        只在状态仍是 unknown 时探测（探一次约 0.3 秒的子进程开销，之后走内存状态），
        且【不会】触发下载——缺依赖时只标记 missing，真正的安装仍由任务或页面按钮发起。
        """
        if self._status == "unknown" and self._install_task is None:
            ready, reason = await self._check_ready()
            if ready:
                self._status = "ready"
                self._message = reason
                self._ready_cached = True
            else:
                self._status = "missing"
                self._message = f"{reason}，首次执行任务时自动下载"
        return self.snapshot()

    def snapshot(self) -> dict:
        """供 GET /api/deps 展示的状态快照。"""
        return {
            "profile": PROFILE_NAME,
            "status": self._status,
            "message": self._message,
            "auto_install": bool(get_settings().RUNTIME_DEPS_AUTO_INSTALL),
            "python": sys.executable,
            "deps_root": self.deps_root,
            "target_dir": self.lib_dir,
            "requirements": [os.path.basename(p) for p in self._requirement_files()],
            "missing": list(self._missing),
            "installing": self._install_task is not None and not self._install_task.done(),
            "started_at": self._started_at,
            "finished_at": self._finished_at,
            "log": list(self._log)[-50:],
        }

    async def start_background_install(self, *, force: bool = False) -> dict:
        """手动触发安装（POST /api/deps/install）：后台执行，立即返回状态。

        注意：这里【不能】用 `create_task(self.ensure(force=...))` 再存进
        `_install_task` —— ensure 内部会把 `_install_task` 当作待等待的安装任务，
        于是它会 await 自己，永久死锁。这里显式做一次就绪探测，必要时直接派发
        `_install()`，让 `_install_task` 始终只指向真正的安装协程。
        """
        task = self._install_task
        if task is not None and not task.done():
            # 已有安装在进行：不重复派发，直接回当前状态
            return {"started": False, "status": self.snapshot()}

        if not force:
            await self._emit("[依赖] 检查任务脚本运行时依赖…")
            ready, reason = await self._check_ready()
            if ready:
                self._status = "ready"
                self._message = reason
                self._ready_cached = True
                return {"started": False, "status": self.snapshot()}
            await self._emit(f"[依赖] {reason}，准备下载")

        self._install_task = asyncio.create_task(self._install())
        self._status = "installing"
        self._message = "正在下载并安装任务脚本依赖"
        return {"started": True, "status": self.snapshot()}


# 全局单例（task_engine 与 API 共用同一份安装状态）
runtime_deps = RuntimeDependencyManager()
