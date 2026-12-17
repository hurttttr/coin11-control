"""ADB mDNS 自动补连

背景
----
adb 自带 mDNS 自动连接（配合 `_adb-tls-connect._tcp` 广播）在桌面端通常可用，但在容器里
并不可靠：换网回来、无线调试重开、adb server 重启之后，经常出现

    adb mdns services   → 能看到 adb-XXXX _adb-tls-connect._tcp 192.168.1.20:38271
    adb devices         → 空

此时手动 `adb connect 192.168.1.20:38271` 立刻就成，说明发现、配对、授权都没问题，
只是"自动发起连接"这一步没发生。

本模块用最笨但确定的方式补上这一步：周期扫描 mDNS 服务列表，对尚未出现在
`adb devices` 里的地址执行一次 `adb connect`。失败时退避重试，手动断开的地址暂停补连，
每轮都以 adb 的实际设备列表为准，因此换网 / 端口变化 / 重连都能自愈。

顺带产生一个副作用（正是我们想要的）：连接串是 `IP:端口` 形式，设备 ID 不再是
`adb-XXXX._adb-tls-connect._tcp` 这种 mDNS 实例名，前端展示和任务入队都稳定。
"""

import asyncio
import logging
import re
import time

from app.services.device_manager import device_manager

logger = logging.getLogger(__name__)

# 只认 TLS 连接服务；_adb-tls-pairing._tcp 是配对端口，连上去没有意义
_CONNECT_SERVICE = "_adb-tls-connect._tcp"
# adb mdns services 的输出把「服务名 + 类型 + 地址」黏在一起，形如
#   adb-3B15B5012FF00000-2f6Jet_adb-tls-connect._tcp192.168.1.20:38271
_ADDR_RE = re.compile(r"_adb-tls-connect\._tcp\s*(\d{1,3}(?:\.\d{1,3}){3}:\d+)")


def parse_mdns_connect_addrs(stdout: str) -> list[str]:
    """从 `adb mdns services` 输出里提取 `IP:端口` 列表（纯函数，便于单测）"""
    addrs: list[str] = []
    for line in stdout.splitlines():
        if _CONNECT_SERVICE not in line:
            continue
        match = _ADDR_RE.search(line)
        if match:
            addr = match.group(1)
            if addr not in addrs:
                addrs.append(addr)
    return addrs


class MdnsReconnector:
    """周期性把 mDNS 发现到的设备补连进 adb（幂等，可重复 start）"""

    def __init__(self, interval: float = 10.0):
        self.interval = interval
        self._task: asyncio.Task | None = None
        self._last_failed: set[str] = set()
        self._retry: dict[str, tuple[int, float]] = {}
        self._paused: set[str] = set()

    def pause(self, address: str) -> None:
        self._paused.add(address)

    def resume(self, address: str) -> None:
        self._paused.discard(address)
        self._retry.pop(address, None)

    async def start(self) -> None:
        if self._task is not None:
            return
        self._task = asyncio.create_task(self._loop(), name="mdns-reconnector")
        logger.info("ADB mDNS 补连已启动 (interval=%ss)", self.interval)

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        logger.info("ADB mDNS 补连已停止")

    async def _loop(self, loop_count: int | None = None) -> None:
        """主循环。loop_count 仅供测试：传正整数时跑完即返回。"""
        iterations = 0
        while loop_count is None or iterations < loop_count:
            iterations += 1
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # 单轮失败不能让循环退出
                logger.warning("mDNS 补连失败: %s", e)
            await asyncio.sleep(self.interval)

    async def run_once(self) -> list[str]:
        """执行一轮补连，返回本轮新连上的地址（便于测试断言）"""
        stdout, _, rc = await device_manager.run_adb("mdns", "services", timeout=10)
        if rc != 0 or not stdout:
            return []

        candidates = parse_mdns_connect_addrs(stdout)
        devices = await device_manager.get_devices() if candidates else []
        online = {d["serial"] for d in devices}
        pending = [addr for addr in candidates if addr not in online and addr not in self._paused]
        self._last_failed.intersection_update(pending)
        self._retry = {addr: self._retry[addr] for addr in pending if addr in self._retry}
        connected: list[str] = []
        for addr in pending:
            failures, until = self._retry.get(addr, (0, 0.0))
            if time.monotonic() < until or addr in self._paused:
                continue
            out, err, rc = await device_manager.run_adb("connect", addr, timeout=8)
            text = f"{out} {err}".strip()
            if addr in self._paused:
                if rc == 0:
                    await device_manager.disconnect_device(addr)
                continue
            if rc == 0 and text.startswith(("connected", "already connected")):
                self._retry.pop(addr, None)
                connected.append(addr)
                self._last_failed.discard(addr)
                logger.info("mDNS 补连成功: %s", addr)
                # 设备列表缓存要作废，前端下一次轮询立刻能看到
                device_manager.clear_devices_cache()
            else:
                delay = min(300.0, self.interval * 2 ** min(failures, 6))
                self._retry[addr] = (failures + 1, time.monotonic() + delay)
                if addr in self._last_failed:
                    continue
                # 失败只记一次，避免每 10 秒刷同一条
                self._last_failed.add(addr)
                logger.debug("mDNS 补连未成功: %s (%s)", addr, text or f"rc={rc}")
        return connected


mdns_reconnector = MdnsReconnector()
