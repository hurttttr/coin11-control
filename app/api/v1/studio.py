"""工作台只允许按设备租约执行固定动作，规则版本独立于脚本仓库。"""

import asyncio
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services import studio_runtime
from app.services.device_manager import device_manager
from app.services.queue_control import start_device_queue
from app.services.runtime_deps import runtime_deps
from app.services.studio import Lease, Rule, Script, Version, leases, occupied, save, versions
from app.services.task_engine import task_engine

router = APIRouter(prefix="/studio", tags=["studio"])


class Target(BaseModel):
    text: str
    desc: str
    resource: str
    klass: str


class Command(BaseModel):
    action: Literal["acquire", "release", "renew", "capture", "test", "back", "up", "down", "tap"]
    token: str = ""
    rule: Rule | None = None
    target: Target | None = None


def compatibility(script):
    path = Path(task_engine.settings.coin11_tb_path_resolved) / script
    try:
        tree = studio_runtime.adapt(
            path.read_text(encoding="utf8"), script, studio_runtime.Studio([])
        )
        compile(tree, str(path), "exec")
    except FileNotFoundError:
        return "脚本仓库中未找到此文件"
    except (OSError, ValueError, SyntaxError, TypeError) as exc:
        return "脚本结构不兼容，请检查仓库版本。" + str(exc)
    return ""


@router.get("/rules/{script}")
async def read_rules(script: Script):
    try:
        return {"versions": versions(script), "warning": compatibility(script)}
    except (OSError, ValueError) as exc:
        raise HTTPException(409, "规则文件读取失败，请检查工作台数据目录") from exc


@router.put("/rules/{script}")
async def update_rules(script: Script, edit: Version):
    warning = compatibility(script)
    if warning and any(r.enabled for r in edit.rules):
        raise HTTPException(409, warning)
    try:
        return {"versions": save(script, edit), "warning": warning}
    except (OSError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/trace/{serial}")
async def trace(serial: str, script: Script):
    return {
        "run": task_engine.studio_trace(serial, script),
        "busy": task_engine.studio_busy(serial),
        "active": task_engine.active_script(serial),
        "locked": occupied(serial),
    }


async def require_online(serial):
    if not any(d["serial"] == serial for d in await device_manager.get_devices()):
        raise HTTPException(409, "设备不在线，请检查 ADB 连接")


@router.post("/run/{serial}")
async def run(serial: str, script: Script):
    await require_online(serial)
    warning = compatibility(script)
    if warning:
        raise HTTPException(409, warning)
    if occupied(serial) or task_engine.studio_busy(serial):
        raise HTTPException(409, "请先退出调试或等待队列结束")
    queue = await task_engine.get_queue(serial, include_log=False)
    pending = [t for t in queue if t["status"] in ("pending", "failed")]
    if pending and (len(pending) != 1 or pending[0]["script_name"] != script):
        raise HTTPException(
            409, "队列中已有待执行或失败的任务，请到设备详情处理，避免同时运行其他脚本"
        )
    task_id = pending[0]["id"] if pending else (await task_engine.enqueue(serial, script)).id
    try:
        if not await start_device_queue(serial):
            raise ValueError("已有队列启动")
    except ValueError as exc:
        if not pending:
            await task_engine.dequeue(serial, task_id)
        raise HTTPException(409, str(exc)) from exc
    return {"id": task_id}


def execute(serial: str, cmd: Command) -> dict:
    result = subprocess.run(
        [sys.executable, "-X", "utf8", studio_runtime.__file__, serial],
        input=cmd.model_dump_json(),
        capture_output=True,
        encoding="utf8",
        errors="replace",
        env={**os.environ, **runtime_deps.env()},
        timeout=35,
    )
    if result.returncode or not result.stdout.strip():
        raise ValueError("调试进程退出，请检查脚本运行依赖")
    data = json.loads(result.stdout.strip().splitlines()[-1])
    if not isinstance(data, dict):
        raise ValueError("调试进程返回格式异常")
    if "error" in data:
        raise ValueError(data["error"])
    return data


@router.post("/device/{serial}")
async def control(serial: str, cmd: Command):
    if cmd.action == "acquire":
        await require_online(serial)
        if occupied(serial) or task_engine.studio_busy(serial):
            raise HTTPException(409, "设备正在执行任务或已被其他窗口占用")
        leases[serial] = Lease()
        return {"token": leases[serial].token}
    if (
        not occupied(serial)
        or not cmd.token.isascii()
        or not secrets.compare_digest(leases[serial].token, cmd.token)
    ):
        raise HTTPException(403, "调试已过期，请重新进入")
    lease = leases[serial]
    lease.until = time.monotonic() + 90
    if cmd.action == "renew":
        return {"ok": True}
    if lease.busy:
        raise HTTPException(409, "上一个操作仍在进行")
    if cmd.action == "release":
        del leases[serial]
        return {"ok": True}
    if cmd.action == "test" and not cmd.rule:
        raise HTTPException(422, "请先选择控件或填写规则")
    if cmd.action == "tap" and (
        not cmd.target or not (cmd.target.text or cmd.target.desc or cmd.target.resource)
    ):
        raise HTTPException(422, "请选择带定位属性的控件")
    lease.busy = True
    try:
        if not await runtime_deps.ensure():
            raise HTTPException(503, "脚本依赖未就绪，请在脚本仓库检查运行环境")
        await require_online(serial)
        job = asyncio.create_task(asyncio.to_thread(execute, serial, cmd))
        try:
            return await asyncio.shield(job)
        except asyncio.CancelledError:
            await asyncio.gather(job, return_exceptions=True)
            raise
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "设备响应超时，请检查当前画面后再操作") from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        lease.busy = False
        lease.until = time.monotonic() + 90
