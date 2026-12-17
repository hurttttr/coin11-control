"""mDNS 补连模块测试

覆盖两件事：
1. `adb mdns services` 输出解析（真实输出里服务名/类型/地址是黏在一起的）
2. `run_once` 只对「尚未在线」的地址执行 connect，且成功后清设备缓存
"""

import pytest

from app.services import mdns_reconnect as mr

# 实测输出（0.5.2 镜像内的 adb 37）：服务名、类型、地址之间没有空格
REAL_OUTPUT = (
    "List of discovered mdns services\n"
    "adb-3B15B5012FF00000-2f6Jet_adb-tls-pairing._tcp192.168.31.244:38817\n"
    "adb-3B15B5012FF00000-2f6Jet_adb-tls-connect._tcp192.168.31.244:42171\n"
    "adb-3B15B5012FF00000-2f6Jet_adb._tcp192.168.31.244:5555\n"
)

SPACED_OUTPUT = (
    "List of discovered mdns services\n"
    "adb-1f2e _adb-tls-connect._tcp 192.168.1.20:38271\n"
)


def test_parse_mdns_connect_addrs_glued_format():
    assert mr.parse_mdns_connect_addrs(REAL_OUTPUT) == ["192.168.31.244:42171"]


def test_parse_mdns_connect_addrs_spaced_format():
    assert mr.parse_mdns_connect_addrs(SPACED_OUTPUT) == ["192.168.1.20:38271"]


def test_parse_mdns_connect_addrs_skips_pairing_and_empty():
    # 配对端口连上去没有意义，必须排除
    assert mr.parse_mdns_connect_addrs("adb-x _adb-tls-pairing._tcp 192.168.1.5:40000") == []
    assert mr.parse_mdns_connect_addrs("") == []


class _FakeDM:
    """替身：记录 adb 调用，模拟设备列表与 connect 结果"""

    def __init__(self, services: str, online: list[str], connect_ok: bool = True):
        self.services = services
        self.online = online
        self.connect_ok = connect_ok
        self.calls: list[tuple[str, ...]] = []
        self.cache_cleared = 0

    async def run_adb(self, *args, timeout: int = 10):
        self.calls.append(args)
        if args[:2] == ("mdns", "services"):
            return self.services, "", 0
        if args[0] == "connect":
            return ("connected to " + args[1], "", 0) if self.connect_ok else (
                "failed to connect",
                "",
                1,
            )
        return "", "", 1

    async def get_devices(self):
        return [{"serial": s, "model": "X", "status": "online"} for s in self.online]

    def clear_devices_cache(self):
        self.cache_cleared += 1


@pytest.mark.asyncio
async def test_run_once_connects_only_offline(monkeypatch):
    fake = _FakeDM(REAL_OUTPUT, online=["192.168.31.244:42171"])
    monkeypatch.setattr(mr, "device_manager", fake)
    conn = mr.MdnsReconnector()
    assert await conn.run_once() == []
    # 已在线 → 不应发起 connect
    assert all(c[0] != "connect" for c in fake.calls)


@pytest.mark.asyncio
async def test_run_once_connects_when_offline(monkeypatch):
    fake = _FakeDM(REAL_OUTPUT, online=[])
    monkeypatch.setattr(mr, "device_manager", fake)
    conn = mr.MdnsReconnector()
    assert await conn.run_once() == ["192.168.31.244:42171"]
    assert ("connect", "192.168.31.244:42171") in fake.calls
    # 连上后必须让设备列表缓存失效，前端下一轮才看得到
    assert fake.cache_cleared == 1


@pytest.mark.asyncio
async def test_run_once_failure_does_not_raise(monkeypatch):
    fake = _FakeDM(REAL_OUTPUT, online=[], connect_ok=False)
    monkeypatch.setattr(mr, "device_manager", fake)
    conn = mr.MdnsReconnector()
    assert await conn.run_once() == []
    # 失败地址记入 _last_failed，下一轮不再重复打日志（但依然会重试连接）
    assert "192.168.31.244:42171" in conn._last_failed


async def test_retry_backoff_and_manual_pause(monkeypatch):
    fake = _FakeDM(REAL_OUTPUT, online=[], connect_ok=False)
    monkeypatch.setattr(mr, "device_manager", fake)
    conn = mr.MdnsReconnector()
    addr = "192.168.31.244:42171"
    await conn.run_once()
    await conn.run_once()
    assert fake.calls.count(("connect", addr)) == 1
    conn.pause(addr)
    fake.connect_ok = True
    assert await conn.run_once() == []
    conn.resume(addr)
    assert await conn.run_once() == [addr]
    assert not conn._retry
