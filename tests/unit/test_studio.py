"""工作台回归。全部使用临时仓库和假设备，不发出 ADB 命令。"""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1 import studio as api
from app.core.config import get_settings
from app.services import auto_task_runner
from app.services.studio import Lease, Rule, Version, leases, occupied, save, versions
from app.services.studio_runtime import PACKAGE, SCRIPTS, Studio, hierarchy, prepare, resolve
from app.services.task_engine import TaskEngine

COIN, FARM = SCRIPTS
XML = f"""<hierarchy><node package="{PACKAGE}" text="签到提醒" bounds="[0,0][160,90]">
<node package="{PACKAGE}" text="暂不开启" class="android.widget.Button" bounds="[10,10][50,30]"/>
<node package="{PACKAGE}" text="隐藏" password="true" bounds="[10,10][50,30]"/>
</node></hierarchy>"""
POP = Rule(name="关提醒", kind="popup", guard="签到提醒", text="暂不开启")


def test_unique_guarded_target_and_limit(monkeypatch):
    rows = hierarchy(XML)
    rule = POP.model_dump()
    assert len(rows) == 2 and rows[1]["parent"] == 0
    assert resolve(rows, rule) == rows[1]
    for bad in (
        rows[1:],
        rows + rows,
        [rows[0], dict(rows[1], package="other")],
        [rows[0], dict(rows[1], enabled=False)],
        [rows[0], dict(rows[1], desc="付款")],
    ):
        with pytest.raises(ValueError):
            resolve(bad, rule)
    d = Mock()
    d.app_current.return_value = {"package": PACKAGE}
    d.dump_hierarchy.return_value = XML
    monkeypatch.setattr("app.services.studio_runtime.time.sleep", lambda _: None)
    runner = Studio([rule, dict(rule, enabled=False)])
    for _ in range(6):
        runner.apply(d, "popup")
    assert d.click.call_count == 3
    d.click.assert_called_with(30, 20)
    d.app_current.return_value = {"package": "other"}
    Studio([rule]).apply(d, "popup")
    assert d.click.call_count == 3


def test_version_isolation_conflict_and_rollback():
    old = versions(COIN)[0]
    first = save(COIN, Version(revision=0, rules=[POP]))[0]
    with pytest.raises(ValueError, match="其他窗口"):
        save(COIN, old)
    assert versions(FARM) == [old]
    rollback = save(COIN, Version(revision=1, rules=old.rules))
    assert rollback[0].revision == 2 and not rollback[0].rules
    assert rollback[1] == first
    with pytest.raises(ValidationError):
        Rule(name="bad", kind="popup", text="关闭")
    with pytest.raises(ValidationError):
        Rule(name="bad", kind="button", text="去支付")


def test_exclusive_session_routes(monkeypatch):
    app = FastAPI()
    app.include_router(api.router)
    monkeypatch.setattr(
        api.device_manager, "get_devices", AsyncMock(return_value=[{"serial": "mock"}])
    )
    monkeypatch.setattr(api.runtime_deps, "ensure", AsyncMock(return_value=True))
    execute = Mock(return_value={"nodes": []})
    monkeypatch.setattr(api, "execute", execute)
    with TestClient(app) as client:
        path = "/studio/device/mock"
        token = client.post(path, json={"action": "acquire"}).json()["token"]
        try:
            assert client.post(path, json={"action": "acquire"}).status_code == 409
            assert (
                client.post(path, json={"action": "capture", "token": "wrong"}).status_code == 403
            )
            assert client.post(path, json={"action": "test", "token": token}).status_code == 422
            execute.assert_not_called()
            assert client.post(path, json={"action": "capture", "token": token}).json() == {
                "nodes": []
            }
            assert client.post(path, json={"action": "release", "token": token}).is_success
            assert not occupied("mock")
        finally:
            leases.pop("mock", None)


async def test_lock_blocks_manual_and_auto(monkeypatch):
    device = "studio-lock"
    lease = Lease()
    monkeypatch.setitem(leases, device, lease)
    engine = TaskEngine()
    with pytest.raises(ValueError, match="独占"):
        await engine.start_queue(device)
    await auto_task_runner.run_auto_tasks(device)
    assert not auto_task_runner.is_triggered(device)
    lease.until = 0
    assert not occupied(device)


@pytest.mark.parametrize("script", SCRIPTS)
async def test_instrumented_queue(tmp_path, monkeypatch, script):
    entry, listing = SCRIPTS[script]
    source = f"""
class Mock:
    def __call__(self,**args):
        assert args['textMatches']==r'去逛逛|新\\+任务'
    def click(self):
        print('进入浏览')
d=need_click_view=Mock()
def {entry}(): pass
def {listing}(): pass
def back_to_task(): pass
def task_loop(d,callback): callback()
def check_popup(d): pass
def check_chars_exist(name): return False
{entry}()
{listing}()
while True:
    try:
        check_popup(d)
        to_btn=d(textMatches='去逛逛')
        assert check_chars_exist('邀请好友')
        need_click_view.click()
        task_loop(d,back_to_task)
        break
    except Exception: raise
"""
    (tmp_path / "utils.py").write_text("def set_terminal_title(x): pass", encoding="utf8")
    path = tmp_path / script
    path.write_text(source, encoding="utf8")
    monkeypatch.setenv("COIN11_TB_PATH", str(tmp_path))
    get_settings.cache_clear()
    save(
        script,
        Version(
            revision=0,
            rules=[
                Rule(name="新增按钮", kind="button", text="新+任务"),
                Rule(name="过滤", kind="skip", text="邀请"),
            ],
        ),
    )
    try:
        engine = TaskEngine()
        await engine.enqueue("mock", script)
        assert await engine.start_queue("mock")
        async with asyncio.timeout(10):
            while engine.is_running("mock"):
                await asyncio.sleep(0.02)
        trace = engine.studio_trace("mock", script)
        assert trace and trace["status"] == "completed", trace
        assert [s["index"] for s in trace["stages"]] == [0, 1, 2, 3, 5, 6, 7, 8]
        assert trace["stages"][-1]["round"] == 1
        assert path.read_text(encoding="utf8") == source
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("name", SCRIPTS)
def test_local_scripts_when_present(name):
    path = Path(__file__).resolve().parents[2] / "coin11_tb" / name
    if not path.exists():
        pytest.skip("未安装可选脚本仓库")
    namespace = {}
    prepare(path.read_text(encoding="utf8"), str(path), namespace, [POP.model_dump()], 1)
    assert "_studio" in namespace
    with pytest.raises(RuntimeError, match="已停止"):
        prepare("pass", str(path), {}, [POP.model_dump()], 1)
