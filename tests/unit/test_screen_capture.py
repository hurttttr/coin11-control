"""截图流采集策略单元测试

覆盖:
1. 相同画面不重复推送（静止页面下 WS 流量趋零）
2. fps_provider 每帧重新求值（任务执行中可动态降频）

全部 monkeypatch capture_single，不接触真实 ADB。
"""

import asyncio

import pytest

from app.services.screen_capture import screen_capture as sc_capture


@pytest.fixture(autouse=True)
def _clean_streams():
    """每个用例前后清空流状态，避免单例互相干扰"""
    sc_capture._active_serials.clear()
    sc_capture._stream_tasks.clear()
    yield
    sc_capture._active_serials.clear()
    sc_capture._stream_tasks.clear()


def test_stream_dedupes_identical_frames(monkeypatch):
    """画面无变化时只推送首帧——screencap 每帧 1.7MB，重复帧纯属浪费带宽"""
    frames: list[bytes] = []
    captured: list[bytes] = []

    async def fake_capture(serial):
        frames.append(b"x")
        return b"same-frame"

    async def on_frame(frame):
        captured.append(frame)

    async def run():
        monkeypatch.setattr(sc_capture, "capture_single", fake_capture)
        await sc_capture.start_stream("dev-dedupe", on_frame, fps=50.0)
        await asyncio.sleep(0.15)
        await sc_capture.stop_stream("dev-dedupe")

    asyncio.run(run())

    assert len(frames) > 1, "应采集了多帧才具备去重意义"
    assert captured == [b"same-frame"], "相同画面只能推送一次"


def test_stream_reevaluates_fps_each_frame(monkeypatch):
    """fps_provider 每帧重新求值，队列开始/结束后无需重启流即可切换帧率"""
    probed: list[str] = []

    async def fake_capture(serial):
        return b"frame"

    async def on_frame(frame):
        pass

    def provider(serial: str) -> float:
        probed.append(serial)
        return 50.0

    async def run():
        monkeypatch.setattr(sc_capture, "capture_single", fake_capture)
        await sc_capture.start_stream(
            "dev-fps", on_frame, fps_provider=provider
        )
        await asyncio.sleep(0.12)
        await sc_capture.stop_stream("dev-fps")

    asyncio.run(run())

    assert len(probed) > 1, "provider 应在每帧后重新求值，才能动态降频"
    assert set(probed) == {"dev-fps"}
