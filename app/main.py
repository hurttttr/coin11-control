"""
Coin11-TB Control API — FastAPI 应用入口
"""
import asyncio
import importlib.util
import logging
import os
import secrets
from collections.abc import MutableMapping
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import router as v1_router
from app.core.config import Settings, get_settings
from app.core.data_paths import migrate_legacy_data
from app.core.logging_config import setup_logging
from app.core.runtime import app_version
from app.services import git_ops
from app.services.auto_task_runner import auto_task_watcher
from app.services.mdns_reconnect import mdns_reconnector
from app.services.network_settings import network_settings
from app.services.queue_control import screencast_fps
from app.services.repo_manager import RepoManager
from app.services.repo_sync_scheduler import repo_sync_scheduler
from app.services.runtime_deps import runtime_deps
from app.services.screen_capture import screen_capture
from app.services.task_engine import task_engine
from app.services.update_settings import update_settings
from app.services.version_manager import version_manager
from app.services.websocket_manager import ws_manager

logger = logging.getLogger(__name__)
settings = get_settings()


# ---------- API 鉴权（可选，默认关闭以保持向后兼容） ----------


def _tokens_equal(provided: str, expected: str) -> bool:
    """常量时间比较两个 token。

    secrets.compare_digest 对含非 ASCII 字符的 str 会抛 TypeError
    （comparing strings with non-ASCII characters is not supported）——
    用户把 token 设成中文时会变成 500 而不是干净地拒绝。先编码为 bytes 再比较。
    """
    if not provided or not expected:
        return False
    return secrets.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def verify_api_token(cfg: Settings | None = None):
    """
    构造 API 鉴权依赖（供 include_router(dependencies=[...]) 使用）。

    返回 Depends 实例（FastAPI 的 dependencies=[...] 列表要求已包装的 Depends，
    而非裸函数）。用法：app.include_router(router, dependencies=[verify_api_token()])

    - cfg.API_AUTH_TOKEN 未设置（None/空）→ 不校验，原行为不变
    - 设置后 → 校验 Authorization: Bearer <token> 或 X-API-Token 请求头
      （secrets.compare_digest 常量时间比较），失败返回 401
    - /api/health 由调用方负责豁免（该路径不挂在带依赖的 router 上）
    """
    if cfg is None:
        cfg = settings

    def _require_token(request: Request) -> None:
        token = cfg.API_AUTH_TOKEN
        if not token:
            return  # 未启用鉴权，放行

        provided = ""
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            provided = auth_header[len("Bearer "):].strip()
        if not provided:
            provided = request.headers.get("X-API-Token", "")

        if not _tokens_equal(provided, token):
            raise HTTPException(
                status_code=401,
                detail="Unauthorized: 缺少或错误的 API Token",
            )

    return Depends(_require_token)


# ---------- CORS 一致性处理 ----------


def build_cors_policy(cfg: Settings | None = None) -> dict:
    """
    计算 CORS 中间件参数。

    浏览器禁止 wildcard origin + credentials 组合；若 CORS_ORIGINS 含 "*"，
    强制关闭 allow_credentials 并告警，同时把 methods/headers 收敛到实际使用的集合。
    """
    if cfg is None:
        cfg = settings

    origins = list(cfg.CORS_ORIGINS or [])
    allow_credentials = True
    if "*" in origins:
        allow_credentials = False
        logger.warning(
            "CORS_ORIGINS 包含 \"*\"，已强制关闭 allow_credentials "
            "（浏览器禁止 wildcard + credentials 组合）"
        )

    return {
        "allow_origins": origins,
        "allow_credentials": allow_credentials,
        "allow_methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Authorization", "Content-Type", "X-API-Token"],
    }


# ---------- SPA 静态托管（frontend-dist） ----------


class SPAStaticFiles(StaticFiles):
    """
    SPA history 路由兼容的静态文件托管。

    与原生 StaticFiles(html=True) 的区别：当请求路径找不到真实文件时，
    回退到 index.html（而非 404），保证前端 createWebHistory 的深链接
    （/tasks、/settings、/device/xxx）刷新可用。

    回退规则：
    - 真实存在的静态资源（assets/*）正常返回
    - 访问目录根路径时优先找 index.html
    - 未命中的路径：
      * 位于静态资源目录（assets/、static/、favicon/ 等）下时返回 404
        （缺失的构建产物不应被 index.html 掩盖，否则浏览器缓存/刷新会拿到错内容）
      * 其余路径视为 SPA history 路由，回退 index.html
      （目录穿越由 Starlette 内部路径规范化保证）
    """

    # 静态资源目录前缀：这些目录下未命中的请求一律 404，不做 SPA 回退
    _STATIC_PREFIXES = ("assets/", "static/", "favicon/", "icons/")
    # 后端命名空间：未命中的 API/WS 路径必须保持 404 JSON，绝不能回退成 index.html。
    # 否则未知端点会返回 200 + HTML，前端的 response.ok 检查永不触发，
    # 转而对 HTML 执行 JSON.parse，把"端点不存在"伪装成解析错误，极难排查。
    _BACKEND_PREFIXES = ("api/", "ws/")

    async def get_response(self, path: str, scope: MutableMapping[str, Any]):
        # 注意：StaticFiles 抛出的是 starlette.exceptions.HTTPException（与 fastapi 的
        # HTTPException 是不同类，后者继承前者但反之不成立），必须用 Starlette 版本捕获。
        try:
            return await super().get_response(path, scope)
        except (StarletteHTTPException, OSError) as e:
            # 只有 404 才回退到 index.html，其它错误（401/405/路径非法等）原样抛出
            if isinstance(e, StarletteHTTPException) and e.status_code != 404:
                raise
            normalized = path.replace(os.sep, "/").lstrip("/")
            if normalized.startswith(self._STATIC_PREFIXES):
                raise  # 静态资源目录下未命中 → 保持 404
            if normalized.startswith(self._BACKEND_PREFIXES):
                raise  # 未知 API/WS 路径 → 保持 404，不伪装成 SPA 页面
            # self.directory 按 StaticFiles 签名可为 PathLike/None，实际由
            # safemount_frontend_dist 传入 str；str() 同时收窄类型并保持原值不变
            index_path = os.path.normpath(os.path.join(str(self.directory), "index.html"))
            if os.path.isfile(index_path):
                from starlette.responses import FileResponse

                return FileResponse(index_path)
            raise


def safemount_frontend_dist(
    app: FastAPI,
    frontend_dist: str | None = None,
) -> bool:
    """
    挂载前端静态目录（存在时）。

    Args:
        app: 目标 FastAPI 应用
        frontend_dist: 前端构建产物目录；None 时按项目根目录下 frontend-dist 推断

    Returns:
        是否成功挂载（false = 开发模式，目录不存在）
    """
    if frontend_dist is None:
        frontend_dist = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "frontend-dist",
        )
    if os.path.isdir(frontend_dist):
        # 注意 mount 的 name 不能为 None/空：Starlette 对无名 Mount 只返回 PARTIAL 匹配，
        # 路由不会落进来；起一个合法名字可强制 FULL 匹配（spa-fallback 属合法标识符）。
        app.mount("/", SPAStaticFiles(directory=frontend_dist, html=True), name="spa-fallback")
        logger.info("生产模式: 前端静态文件已挂载 (%s)", frontend_dist)
        return True
    logger.info("开发模式: 前端静态文件未找到 (%s)", frontend_dist)
    return False


# ---------- 生命周期 ----------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 统一日志配置（幂等；从 LOG_LEVEL 环境变量读取级别）
    setup_logging(settings.LOG_LEVEL)
    await asyncio.to_thread(migrate_legacy_data)

    logger.info("=" * 50)
    logger.info("  Coin11-TB Control API 启动中...")
    logger.info("  内置路径: %s", settings.coin11_tb_path_resolved)
    logger.info("  ADB 路径: %s", settings.ADB_PATH)
    logger.info("  监听地址: %s:%s", settings.HOST, settings.PORT)
    logger.info("=" * 50)

    # 安全检查：监听非回环地址且未设置 API 鉴权 Token 时明确告警
    if not settings.API_AUTH_TOKEN:
        host = (settings.HOST or "").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):
            logger.warning(
                "监听地址 %s 非回环地址且 API_AUTH_TOKEN 未设置："
                "局域网内任何人均可访问 /api/* 控制端点，生产环境必须设置 API_AUTH_TOKEN",
                settings.HOST,
            )
        else:
            logger.info("API 鉴权未启用：仅本机回环地址监听，风险可控")

    # 检查 ADB 是否可用
    def check_adb():
        import subprocess as sp
        try:
            r = sp.run([settings.ADB_PATH, "version"], capture_output=True, text=True, timeout=5)
            return "Android Debug Bridge" in r.stdout
        except Exception:
            return False
    adb_ok = await asyncio.to_thread(check_adb)
    if adb_ok:
        logger.info("  [OK] ADB 可用: %s", settings.ADB_PATH)
    else:
        logger.warning("  [WARN] ADB 未找到 — 设备管理功能将不可用")

    # 脚本依赖策略：默认镜像已预装 opencv/ddddocr 等（WITH_SCRIPT_DEPS=1）；
    # 精简镜像 / 上游新增依赖时，首次执行任务会按需求文件下载到持久卷。
    # 这里只做一次 find_spec 判断（不 import，不触发任何下载），把"当前到底
    # 需不需要等下载"直接写进启动日志，省得用户猜。
    # 探测 ddddocr（脚本 OCR 的唯一重型依赖；此前用 torch，现已移除）。
    if not settings.RUNTIME_DEPS_AUTO_INSTALL:
        logger.info("  脚本依赖: 自动下载已关闭（假定镜像已内置依赖）")
    elif importlib.util.find_spec("ddddocr") is not None:
        logger.info("  脚本依赖: 镜像已内置，无需下载")
    else:
        logger.info(
            "  脚本依赖: 未内置，首次执行任务时下载到 %s",
            runtime_deps.deps_root,
        )

    # 初始化 RepoManager 并自动 clone/更新 coin11-tb 仓库
    import app.services.repo_manager as rm

    coin11_tb_path = settings.coin11_tb_path_resolved
    # 页面配置的仓库地址优先于 .env（配置持久化在 /app/data 卷）
    repo_url = update_settings.repo_url or settings.COIN11_TB_REPO_URL
    repo_mgr = RepoManager(coin11_tb_path, repo_url)
    rm.repo_manager = repo_mgr

    clone_ok = await repo_mgr.ensure_repo()
    if clone_ok:
        # 老版本创建的仓库没有 core.fileMode=false；Docker Desktop 的 Windows
        # bind mount 会把所有文件报成 0777，导致每个文件都显示为已修改、pull 失败。
        await git_ops.disable_file_mode(coin11_tb_path)
        # 把页面里配置的 GitHub 加速同步到已有仓库的 origin（幂等）：
        # 老仓库是直连地址，用户开了加速后不重建克隆也要立刻生效。
        applied = await version_manager.apply_network_settings()
        for line in applied:
            logger.info("  [OK] %s", line)
        logger.info("  [OK] coin11-tb 仓库就绪: %s", coin11_tb_path)
    else:
        logger.warning("  [WARN] coin11-tb 仓库初始化失败: %s", repo_mgr.error_msg)

    # 网络设置概况（代理 / GitHub 加速 / pip 加速）：都是运行时设置，这里只报告
    net = network_settings.get()
    pip_desc = (
        "关（走官方 PyPI）"
        if not net["pip"]["enabled"]
        else (net["pip"]["index_url"] or "跟随镜像内置源")
    )
    logger.info(
        "  网络: 代理=%s GitHub加速=%s pip加速=%s",
        "开" if net["proxy"]["enabled"] else "关",
        "开" if net["github"]["enabled"] else "关",
        pip_desc,
    )

    # WebSocket 默认 Token 告警（前端 submodule 硬编码了默认值，故保留默认配置）
    if settings.WS_AUTH_TOKEN == "coin11-control-token":
        logger.warning(
            "WS_AUTH_TOKEN 仍为默认值，生产环境必须通过 .env 覆盖为强随机值 "
            "(前端 websocket.ts 当前硬编码此默认值，后续应改为构建期环境变量注入)"
        )

    logger.info("  [OK] Coin11-TB Control API 已启动")
    logger.info("=" * 50)

    # 将检查结果存入 app.state
    app.state.adb_available = adb_ok
    app.state.coin11_tb_ready = clone_ok

    # 启动后台设备监视：设备上线自动触发任务，不依赖前端轮询/网页打开
    await asyncio.to_thread(task_engine.history.load)
    await auto_task_watcher.start()

    # 启动 mDNS 补连：adb 自带的 mDNS 自动连接在换网/无线调试重开后经常不触发
    # （能发现服务但 adb devices 为空），这里周期性补一次 adb connect，并且用
    # IP:端口 作为设备 ID（而非 adb-xxx._adb-tls-connect._tcp 这类伪设备名）。
    await mdns_reconnector.start()

    # 启动脚本仓库定时自动同步（默认关闭；在「脚本仓库」页开启后立即生效）
    await repo_sync_scheduler.start()

    yield

    # 关闭时: 停止后台监视 + 清理所有截图流
    await repo_sync_scheduler.stop()
    await mdns_reconnector.stop()
    await auto_task_watcher.stop()
    await task_engine.history.flush()
    for serial in list(screen_capture.active_streams):
        await screen_capture.stop_stream(serial)
    logger.info("Coin11-TB Control API 正在关闭...")
    logger.info("资源已清理")


app = FastAPI(
    title="Coin11-TB Control API",
    description="Coin11-TB 网页控制平台后端 API",
    version=app_version(),
    lifespan=lifespan,
)

# CORS 配置（一致性处理见 build_cors_policy）
app.add_middleware(
    CORSMiddleware,
    **build_cors_policy(settings),
)

# 注册路由（可选 API 鉴权依赖注入；/api/health 单独注册于下方，天然豁免）
app.include_router(v1_router, dependencies=[verify_api_token(settings)])


# ---------- WebSocket 端点 ----------
# 注意：必须先于下方 "/" 静态挂载注册，否则生产模式（frontend-dist 存在）下
# 根路径 Mount 会匹配并吞掉 /ws/* 升级请求。


@app.websocket("/ws/tasks")
async def task_events(websocket: WebSocket, token: str | None = Query(default=None)):
    """只发变更信号，不启动设备截图流。每个连接最多保留一个待处理信号。"""
    if token is None or not _tokens_equal(token, settings.WS_AUTH_TOKEN):
        await websocket.close(code=4001)
        return
    await websocket.accept()
    changed = asyncio.Event()
    task_engine.listeners.add(changed)
    changed.set()
    receive = asyncio.create_task(websocket.receive_text())
    notify = asyncio.create_task(changed.wait())
    try:
        while True:
            done, _ = await asyncio.wait(
                {receive, notify}, timeout=20, return_when=asyncio.FIRST_COMPLETED
            )
            if receive in done:
                receive.result()
                receive = asyncio.create_task(websocket.receive_text())
            if notify in done:
                changed.clear()
                notify = asyncio.create_task(changed.wait())
                await websocket.send_text("changed")
            elif not done:
                await websocket.send_text("ping")
    except WebSocketDisconnect:
        pass
    finally:
        task_engine.listeners.discard(changed)
        receive.cancel()
        notify.cancel()
        await asyncio.gather(receive, notify, return_exceptions=True)


@app.websocket("/ws/device/{device_id}")
async def device_websocket(websocket: WebSocket, device_id: str, token: str | None = Query(default=None)):
    """
    设备实时 WebSocket 连接
    推送: screenshot (base64), log (文本), status (任务状态)
    鉴权: 必须在连接时附带 ?token= 参数，缺失或错误即拒绝（close code 4001）
    截图流在建立连接后自动启动，无需客户端发送 start_screencast
    """
    # 鉴权检查（常量时间比较；token 缺失(None)恒不通过）
    if token is None or not _tokens_equal(token, settings.WS_AUTH_TOKEN):
        await websocket.close(code=4001, reason="Unauthorized: invalid token")
        return

    await ws_manager.connect(device_id, websocket)

    # 回放该设备队列的历史日志（自动任务可能在前端连接前已产生日志）
    # 回放消息带 task_id 标记，前端据此识别历史日志并去重
    try:
        replay = await task_engine.get_replay_logs(device_id)
        if replay:
            await ws_manager.send_replay(device_id, replay)
    except Exception as e:
        logger.warning("回放 %s 历史日志失败: %s", device_id, e)

    # 自动启动截图流（首次连接时启动）
    if device_id not in screen_capture.active_streams:
        await screen_capture.start_stream(
            device_id,
            callback=partial(ws_manager.send_screenshot, device_id),
            fps_provider=screencast_fps,
        )
    await websocket.send_text('{"type":"screencast","status":"started"}')

    try:
        # 保持连接，处理客户端控制指令
        while True:
            data = await websocket.receive_text()
            cmd = data.strip().lower()
            if cmd == "ping":
                await websocket.send_text('{"type":"pong"}')
            elif cmd == "start_screencast":
                if device_id not in screen_capture.active_streams:
                    await screen_capture.start_stream(
                        device_id,
                        callback=partial(ws_manager.send_screenshot, device_id),
                        fps_provider=screencast_fps,
                    )
                await websocket.send_text(
                    '{"type":"screencast","status":"started"}'
                )
            elif cmd == "stop_screencast":
                await screen_capture.stop_stream(device_id)
                await websocket.send_text(
                    '{"type":"screencast","status":"stopped"}'
                )
    except WebSocketDisconnect:
        logger.debug("设备 %s WebSocket 连接断开", device_id)
    except Exception:
        logger.debug("设备 %s WebSocket 处理异常", device_id, exc_info=True)
    finally:
        await ws_manager.disconnect(device_id, websocket)
        # 如果没有其他客户端连接，停止截图流
        if not ws_manager.has_connections(device_id):
            await screen_capture.stop_stream(device_id)

        # 通知其他仍然连接的客户端（如果有的话）截图流已停止
        if ws_manager.has_connections(device_id):
            await ws_manager.broadcast(device_id, "screencast", "stopped")


# ---------- Health Check ----------
# 单独注册（不挂在 v1_router 上），API 鉴权启用时始终豁免（供健康检查使用）


@app.get("/api/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "ok",
        "adb_available": getattr(app.state, "adb_available", False),
        "coin11_tb_ready": getattr(app.state, "coin11_tb_ready", False),
    }


# ---------- 生产模式: 托管前端静态文件 ----------
# 必须最后挂载：根路径 Mount 会匹配一切未命中的路径；/api 与 /ws 已先注册优先命中
safemount_frontend_dist(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
    )
