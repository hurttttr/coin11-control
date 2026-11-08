"""设备队列启动共享助手

把"按需启动截图流 + 构造日志/状态回调 + 调用 task_engine.start_queue"这三件套
收敛到一个函数，供 tasks / router(批量) / auto_task_runner 三处调用，
避免同一逻辑被复制多份后各自漂移。

截图流按需启动：只有该设备存在 WebSocket 观看者时才采集，
无人观看时保持静默，不与正在跑的脚本争抢手机 CPU 与 WiFi ADB 链路。

截图帧推送回调使用 functools.partial 绑定 device_id，避免循环变量晚绑定
导致截图广播到错误的设备。
"""

import logging
from functools import partial

from app.core.config import get_settings
from app.services.screen_capture import screen_capture
from app.services.task_engine import task_engine
from app.services.websocket_manager import ws_manager

logger = logging.getLogger(__name__)


def screencast_fps(device_id: str) -> float:
    """截图流目标帧率：任务执行中降频，避免与脚本抢设备。

    作为 fps_provider 传给 screen_capture.start_stream，每帧重新求值，
    队列开始时无需重启流即可自动切换到低帧率。
    """
    settings = get_settings()
    if task_engine.is_running(device_id):
        return settings.SCREENCAST_FPS_DURING_TASK
    return settings.SCREENCAST_FPS


async def start_device_queue(device_id: str, *, ensure_screencast: bool = True) -> bool:
    """确保截图流运行并启动设备队列，返回 task_engine.start_queue 的结果。

    - ensure_screencast=True 时，仅在该设备**有 WebSocket 观看者**才启动截图流：
      自动任务通常在无人观看时触发，无条件起流会让 screencap 一直以满负荷
      占用设备与 WiFi ADB 链路，直接把脚本拖慢（实测 screencap 占用率 100%）。
      真正的前端连接由 main.py 的 WS 端点负责起流，这里只是补一次去重。
    - 日志/状态回调统一在此构造，推送到 WebSocket；
    - 并发启动去重由 task_engine.start_queue 自身的 _running 状态保证
      （不在此处缓存 asyncio.Lock——跨事件循环复用会报 "Event loop is closed"）。
    """
    if (
        ensure_screencast
        and device_id not in screen_capture.active_streams
        and ws_manager.has_connections(device_id)
    ):
        await screen_capture.start_stream(
            device_id,
            callback=partial(ws_manager.send_screenshot, device_id),
            fps_provider=screencast_fps,
        )

    async def log_callback(did: str, tid: str, text: str):
        await ws_manager.send_log(did, text, task_id=tid)

    async def status_callback(did: str, tid: str, status: str):
        await ws_manager.send_status(did, tid, status)

    started = await task_engine.start_queue(
        device_id,
        log_callback=log_callback,
        status_callback=status_callback,
    )
    if not started:
        logger.info("队列已在运行中，跳过重复启动: %s", device_id)
    return started
