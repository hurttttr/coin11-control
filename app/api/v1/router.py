"""
API v1 路由聚合
"""
import logging

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.v1.deps import router as deps_router
from app.api.v1.devices import router as devices_router
from app.api.v1.network import router as network_router
from app.api.v1.studio import router as studio_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.update import router as update_router
from app.schemas.device import BatchDeviceRequest, BatchTaskCreateRequest
from app.services.auto_task_settings import auto_task_settings
from app.services.device_manager import device_manager
from app.services.queue_control import start_device_queue
from app.services.task_engine import task_engine

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

# 注册子路由
router.include_router(devices_router)
router.include_router(tasks_router)
router.include_router(update_router)
router.include_router(deps_router)
router.include_router(network_router)
router.include_router(studio_router)


@router.get("/scripts")
async def list_available_scripts():
    """获取原项目中的可用脚本列表（顶层路径）"""
    return await task_engine.get_available_scripts()


@router.get("/tasks")
async def list_all_tasks(include_log: bool = True):
    """获取所有设备的任务队列汇总"""
    result = []
    devices = await device_manager.get_devices()
    for device in devices:
        serial = device["serial"]
        tasks = await task_engine.get_queue(serial, include_log=include_log)
        result.append({"device_id": serial, "tasks": tasks})
    return result


@router.get("/tasks/history")
async def task_runs():
    return list(task_engine.history.rows)


@router.post("/tasks/batch-enqueue", status_code=201)
async def batch_enqueue_task(req: BatchTaskCreateRequest):
    """将同一个脚本批量分配到多台设备"""
    results = []
    errors = []
    for device_id in req.device_ids:
        try:
            task = await task_engine.enqueue(device_id, req.script_name)
            results.append({
                "device_id": device_id,
                "task_id": task.id,
                "status": "enqueued",
            })
        except ValueError as e:
            errors.append({
                "device_id": device_id,
                "error": str(e),
            })
    return {
        "success": len(errors) == 0,
        "results": results,
        "errors": errors,
        "total": len(req.device_ids),
        "succeeded": len(results),
        "failed": len(errors),
    }


# ---------- 自动任务设置 ----------


class AutoTasksUpdateRequest(BaseModel):
    """自动任务脚本列表更新请求体（校验字段类型）"""

    auto_tasks: list[str] = Field(..., description="自动运行脚本名列表")


@router.get("/settings/auto-tasks")
async def get_auto_tasks():
    """获取自动运行任务脚本列表"""
    return {"auto_tasks": auto_task_settings.get_auto_tasks()}


@router.put("/settings/auto-tasks")
async def set_auto_tasks(body: AutoTasksUpdateRequest):
    """设置自动运行任务脚本列表"""
    auto_task_settings.set_auto_tasks(body.auto_tasks)
    logger.info("自动任务已更新: %s", body.auto_tasks)
    return {"success": True, "auto_tasks": body.auto_tasks}


@router.post("/tasks/batch-start")
async def batch_start_queues(req: BatchDeviceRequest):
    """批量启动设备队列"""
    results = []
    errors = []
    for device_id in req.device_ids:
        try:
            started = await start_device_queue(device_id)
            if started:
                results.append({"device_id": device_id, "status": "started"})
            else:
                errors.append({"device_id": device_id, "error": "队列已在运行中"})
        except Exception as e:
            errors.append({"device_id": device_id, "error": str(e)})
    return {
        "results": results,
        "errors": errors,
        "total": len(req.device_ids),
        "succeeded": len(results),
        "failed": len(errors),
    }


@router.post("/tasks/batch-stop")
async def batch_stop_queues(req: BatchDeviceRequest):
    """批量停止设备队列"""
    results = []
    errors = []
    for device_id in req.device_ids:
        try:
            await task_engine.stop_queue(device_id)
            results.append({"device_id": device_id, "status": "stopped"})
        except Exception as e:
            errors.append({"device_id": device_id, "error": str(e)})
    return {
        "results": results,
        "errors": errors,
        "total": len(req.device_ids),
        "succeeded": len(results),
        "failed": len(errors),
    }
