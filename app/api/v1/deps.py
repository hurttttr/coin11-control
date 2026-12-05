"""任务脚本运行时依赖的状态查询与手动安装端点。

镜像默认不内置 torch/easyocr/opencv 等重型依赖（约 1.5 GB），首次执行任务时
由 task_engine 自动下载到 /app/data/py-deps。这两个端点用于：

- GET  /api/deps           查看依赖状态与安装进度（排查"任务一启动就失败"）
- POST /api/deps/install   手动预热（部署后先下好，避免第一次任务等十几分钟）
"""

from fastapi import APIRouter

from app.services.runtime_deps import runtime_deps

router = APIRouter(prefix="/deps", tags=["deps"])


@router.get("")
async def get_deps_status():
    """获取脚本依赖状态（含最近 50 条安装日志）。

    首次访问时顺手探测一次（仅在状态未知时），这样页面能直接显示
    "已就绪 / 未安装"，而不是一直"未检测"。探测不会触发任何下载。
    """
    return await runtime_deps.refresh_status()


@router.post("/install")
async def install_deps(force: bool = False):
    """后台触发依赖安装（已就绪时立即返回，不重复下载）。

    force=True 时忽略已安装状态强制重装，用于依赖目录损坏的场景。
    """
    return await runtime_deps.start_background_install(force=force)
