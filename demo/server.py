"""coin11-control —— 在线演示站（模拟后端 + 已构建前端，单端口托管）。

用途：不接真机、不跑真后端，也能把整套界面点通：设备列表、任务队列增删拖拽、
实时画面（Pillow 现画的模拟手机屏）、终端日志流全部是动态数据。

结构：
    server.py           FastAPI：/api/* 假数据 + /ws/device/{id} 推画面与日志 + 托管 web/
    web/                前端构建产物（frontend: npm run build）
    fonts/              中文字体子集（make_demo_font.py 生成，约 70KB）
    requirements.txt    fastapi / uvicorn / pillow

本地运行：
    pip install -r requirements.txt && PORT=8000 python server.py
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import math
import random
import time
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from PIL import Image, ImageDraw, ImageFont

app = FastAPI(title="coin11-control demo mock")

# ---------------------------------------------------------------- 静态数据

DEVICES = [
    {
        "serial": "demo01",
        "model": "小米 13",
        "status": "online",
        "connection_type": "wifi",
        "android_version": "14",
    },
    {
        "serial": "demo02",
        "model": "Redmi Note 12",
        "status": "busy",
        "connection_type": "wifi",
        "android_version": "13",
    },
    {
        "serial": "demo03",
        "model": "Pixel 7",
        "status": "online",
        "connection_type": "usb",
        "android_version": "14",
    },
    {
        "serial": "demo04",
        "model": "vivo X90",
        "status": "offline",
        "connection_type": "wifi",
        "android_version": "13",
    },
]

SCRIPTS = [
    {"name": "taobao_signin", "path": "scripts/taobao_signin.py", "description": "淘宝每日签到领金币"},
    {"name": "alipay_checkin", "path": "scripts/alipay_checkin.py", "description": "支付宝签到 + 蚂蚁森林"},
    {"name": "xianyu_daily", "path": "scripts/xianyu_daily.py", "description": "闲鱼每日擦亮 / 签到"},
    {"name": "taobao_browse", "path": "scripts/taobao_browse.py", "description": "淘宝浏览任务（15 秒/个）"},
    {"name": "jd_signin", "path": "scripts/jd_signin.py", "description": "京东签到（演示用，未接入）"},
]

# 每台设备的任务队列（内存态，restart 即重置）
QUEUES: dict[str, list[dict]] = {}


def _task(tid: str, dev: str, script: str, status: str, pos: int, log: str = "") -> dict:
    return {
        "id": tid,
        "device_id": dev,
        "script_name": script,
        "status": status,
        "position": pos,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "log": log,
    }


QUEUES["demo01"] = [
    _task(
        "t-1001",
        "demo01",
        "taobao_signin",
        "completed",
        0,
        "[00:00:11] 启动 App: com.taobao.taobao\n[00:00:19] 已进入「签到中心」\n[00:00:26] 签到成功，金币 +20",
    ),
    _task(
        "t-1002",
        "demo01",
        "alipay_checkin",
        "running",
        1,
        "[00:00:03] 启动 App: com.eg.android.AlipayGphone\n[00:00:09] 正在定位「签到」入口",
    ),
    _task("t-1003", "demo01", "taobao_browse", "pending", 2),
    _task("t-1004", "demo01", "xianyu_daily", "pending", 3),
    _task("t-1005", "demo01", "jd_signin", "failed", 4, "[00:00:05] 未找到脚本文件，任务终止"),
]
QUEUES["demo02"] = [_task("t-2001", "demo02", "taobao_signin", "running", 0)]
QUEUES["demo03"] = []
QUEUES["demo04"] = []


def all_queues() -> list[dict]:
    return [{"device_id": d["serial"], "tasks": QUEUES.get(d["serial"], [])} for d in DEVICES]


# ---------------------------------------------------------------- 画面渲染

W, H = 540, 1170

# 字体：优先用随包携带的中文字体子集（fonts/cjk-*.ttf，约 70KB，见 make_demo_font.py）。
# 部署环境是 Linux 精简镜像，没有微软雅黑，若不随包携带，PIL 会退回默认字体、
# 中文全部渲染成方框。Windows 本机则退化到系统字体，二者画面一致。
FONT_DIR = Path(__file__).resolve().parent / "fonts"
BUNDLED_FONT = {False: FONT_DIR / "cjk-regular.ttf", True: FONT_DIR / "cjk-bold.ttf"}
SYSTEM_FONT = {
    False: ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhl.ttc", "C:/Windows/Fonts/simhei.ttf"],
    True: ["C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf"],
}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for cand in [BUNDLED_FONT[bold], BUNDLED_FONT[not bold], *SYSTEM_FONT[bold]]:
        try:
            return ImageFont.truetype(str(cand), size)
        except Exception:  # noqa: BLE001 - 字体缺失时退化为默认字体
            continue
    return ImageFont.load_default()


F_SM = _font(22)
F_BASE = _font(26)
F_MD = _font(30, bold=True)
F_LG = _font(38, bold=True)
F_NUM = _font(64, bold=True)

BG = (245, 246, 248)
RED = (255, 68, 51)
ORANGE = (255, 140, 0)
DARK = (32, 36, 44)
GREY = (140, 148, 160)


def _rounded(draw: ImageDraw.ImageDraw, box, radius: int, fill) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def render_frame(device: str, tick: int) -> bytes:
    """画一帧「淘宝签到页」样子的模拟手机画面。"""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    now = datetime.now()
    # ── 状态栏 ──
    d.text((24, 14), now.strftime("%H:%M"), font=F_SM, fill=(255, 255, 255))
    d.text((W - 190, 14), "5G", font=F_SM, fill=(255, 255, 255))
    d.rounded_rectangle((W - 130, 20, W - 60, 38), radius=9, outline=(255, 255, 255), width=2)
    d.rectangle((W - 126, 24, W - 126 + int(58 * (0.55 + 0.4 * math.sin(tick / 9))), 34), fill=(255, 255, 255))
    d.text((W - 52, 14), "84", font=F_SM, fill=(255, 255, 255))

    # ── 顶部红色区 ──
    d.rectangle((0, 0, W, 300), fill=RED)
    d.text((28, 62), "淘宝", font=F_LG, fill=(255, 255, 255))
    _rounded(d, (140, 74, W - 28, 124), 25, (255, 255, 255))
    d.text((164, 84), "搜索：签到领金币", font=F_SM, fill=(180, 180, 190))

    d.text((30, 170), "签到中心", font=F_MD, fill=(255, 255, 255))
    d.text((30, 214), f"连续签到 {7 + tick // 40} 天", font=F_SM, fill=(255, 220, 210))

    # ── 金币卡 ──
    _rounded(d, (24, 268, W - 24, 470), 22, (255, 255, 255))
    d.text((52, 296), "我的金币", font=F_SM, fill=GREY)
    d.text((50, 322), f"{1280 + tick * 3}", font=F_NUM, fill=(255, 120, 0))
    d.text((250, 356), "金币", font=F_SM, fill=GREY)

    # 签到按钮（呼吸动画）—— 宽度按文字实际宽度算，避免中文溢出按钮
    pulse = 0.5 + 0.5 * math.sin(tick / 5)
    btn_color = (255, int(140 + 30 * pulse), 0)
    label = "立即签到"
    label_w = d.textlength(label, font=F_MD)
    btn_x2 = W - 44
    btn_x1 = btn_x2 - int(label_w) - 44
    _rounded(d, (btn_x1, 340, btn_x2, 412), 36, btn_color)
    d.text((btn_x1 + 22, 358), label, font=F_MD, fill=(255, 255, 255))

    # 七日签到格
    labels = ["一", "二", "三", "四", "五", "六", "日"]
    for i, label in enumerate(labels):
        x = 52 + i * 64
        done = i < 4
        _rounded(d, (x, 404, x + 48, 452), 12, (255, 236, 214) if done else (242, 243, 245))
        if done:
            # 用实心圆点代替 ✓：msyh 的 ✓ 字形在部分系统上会渲染成数字
            d.ellipse((x + 18, 422, x + 30, 434), fill=(255, 140, 0))
        else:
            d.text((x + 14, 416), label, font=F_SM, fill=GREY)

    # ── 今日任务列表（随 tick 轻微滚动） ──
    d.text((28, 496), "今日任务", font=F_MD, fill=DARK)
    tasks = [
        ("浏览「百亿补贴」15 秒", "+30", True),
        ("收藏 3 个商品", "+20", True),
        ("分享给好友", "+10", False),
        ("逛一逛「购物车」", "+10", False),
    ]
    offset = int(6 * math.sin(tick / 12))
    for i, (name, reward, done) in enumerate(tasks):
        top = 546 + i * 96 + offset
        _rounded(d, (24, top, W - 24, top + 80), 18, (255, 255, 255))
        _rounded(d, (44, top + 18, 88, top + 62), 12, (255, 244, 235) if not done else (232, 246, 236))
        d.text((54, top + 26), "淘", font=F_SM, fill=RED if not done else (16, 150, 90))
        d.text((104, top + 22), name, font=F_BASE, fill=DARK)
        d.text((104, top + 54), "已完成" if done else "去完成", font=F_SM, fill=GREY if done else ORANGE)
        d.text((W - 108, top + 28), reward, font=F_MD, fill=(255, 120, 0))

    # ── 底部导航 ──
    d.rectangle((0, H - 96, W, H), fill=(255, 255, 255))
    for i, label in enumerate(["首页", "逛逛", "消息", "我的"]):
        x = 68 + i * 132
        d.text((x - 14, H - 68), label, font=F_SM, fill=RED if i == 3 else GREY)

    # ── 演示水印（宽度同样按文字算）──
    wm_font = _font(20)
    wm_text = "DEMO 模拟画面"
    wm_w = d.textlength(wm_text, font=wm_font)
    d.rounded_rectangle((18, H - 140, 18 + int(wm_w) + 24, H - 104), radius=8, fill=(0, 0, 0))
    d.text((30, H - 134), wm_text, font=wm_font, fill=(0, 255, 200))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=68)
    return buf.getvalue()


# ---------------------------------------------------------------- 日志流

LOG_SCRIPTS = {
    "taobao_signin": [
        "\x1b[36m[INFO]\x1b[0m 启动 App: com.taobao.taobao",
        "\x1b[36m[INFO]\x1b[0m 等待启动完成 (1.8s)",
        "\x1b[33m[UI]\x1b[0m 找到控件「签到中心」→ 点击",
        "\x1b[33m[UI]\x1b[0m 检测到签到按钮，执行点击",
        "\x1b[32m[OK]\x1b[0m 签到成功，金币 +20",
    ],
    "alipay_checkin": [
        "\x1b[36m[INFO]\x1b[0m 启动 App: com.eg.android.AlipayGphone",
        "\x1b[33m[UI]\x1b[0m OCR 定位「签到」入口 (0.42)",
        "\x1b[33m[UI]\x1b[0m 进入蚂蚁森林，收取能量 12g",
        "\x1b[32m[OK]\x1b[0m 支付宝签到完成",
    ],
    "taobao_browse": [
        "\x1b[36m[INFO]\x1b[0m 打开「百亿补贴」频道",
        "\x1b[33m[UI]\x1b[0m 模拟滑动 1/3",
        "\x1b[33m[UI]\x1b[0m 模拟滑动 2/3",
        "\x1b[32m[OK]\x1b[0m 浏览任务完成 +30 金币",
    ],
    "xianyu_daily": [
        "\x1b[36m[INFO]\x1b[0m 启动 App: com.taobao.idlefish",
        "\x1b[33m[UI]\x1b[0m 擦亮商品 3 件",
        "\x1b[32m[OK]\x1b[0m 闲鱼每日任务完成",
    ],
}
IDLE_LOGS = [
    "\x1b[90m[ADB]\x1b[0m screencap 帧率 1.4 fps",
    "\x1b[90m[ADB]\x1b[0m 心跳正常 (latency 8ms)",
    "\x1b[36m[INFO]\x1b[0m 设备空闲，等待任务",
]


# ---------------------------------------------------------------- WebSocket

async def push_loop(ws: WebSocket, device_id: str) -> None:
    tick = 0
    log_i = 0
    dev = next((d for d in DEVICES if d["serial"] == device_id), None)
    await ws.send_json(
        {"type": "status", "device_id": device_id, "data": "running" if dev and dev["status"] == "busy" else "idle"}
    )
    while True:
        frame = render_frame(device_id, tick)
        await ws.send_json(
            {
                "type": "screenshot",
                "device_id": device_id,
                "data": base64.b64encode(frame).decode(),
            }
        )
        # 日志节奏与画面错开，观感更像真机
        if tick % 3 == 0:
            running = [t for t in QUEUES.get(device_id, []) if t["status"] == "running"]
            script = running[0]["script_name"] if running else None
            lines = LOG_SCRIPTS.get(script or "", IDLE_LOGS)
            text = lines[log_i % len(lines)]
            log_i += 1
            await ws.send_json(
                {
                    "type": "log",
                    "device_id": device_id,
                    "data": f"\x1b[90m[{datetime.now().strftime('%H:%M:%S')}]\x1b[0m {text}",
                }
            )
        tick += 1
        await asyncio.sleep(0.65)


@app.websocket("/ws/device/{device_id}")
async def ws_device(websocket: WebSocket, device_id: str) -> None:
    await websocket.accept()
    sender = asyncio.create_task(push_loop(websocket, device_id))
    try:
        while True:
            raw = await websocket.receive_text()
            if "ping" in raw:
                await websocket.send_json({"type": "pong", "device_id": device_id, "data": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - 演示服务，任何异常都只结束该连接
        pass
    finally:
        sender.cancel()


# ---------------------------------------------------------------- REST

@app.get("/api/devices")
def list_devices() -> list[dict]:
    return DEVICES


@app.get("/api/devices/network-info")
def network_info() -> dict:
    return {"subnet": "192.168.31", "host_ip": "192.168.31.10"}


@app.post("/api/devices/connect")
def connect_device(payload: dict) -> dict:
    address = str(payload.get("address", ""))
    serial = address or "demo-new"
    if not any(d["serial"] == serial for d in DEVICES):
        DEVICES.append(
            {
                "serial": serial,
                "model": "新接入设备",
                "status": "online",
                "connection_type": "wifi",
                "android_version": "14",
            }
        )
        QUEUES[serial] = []
    return {"success": True, "message": f"已连接 {serial}"}


@app.post("/api/devices/pair")
def pair_device(payload: dict) -> dict:
    return {"success": True, "message": f"{payload.get('address', '')} 配对成功（演示）"}


@app.delete("/api/devices/{serial}")
def disconnect(serial: str) -> dict:
    global DEVICES
    DEVICES = [d for d in DEVICES if d["serial"] != serial]
    return {"success": True}


@app.get("/api/scripts")
def scripts() -> list[dict]:
    return SCRIPTS


@app.get("/api/tasks/history")
def history() -> list[dict]:
    return [
        {"device_id": t["device_id"], "script_name": t["script_name"], "status": t["status"],
         "finished_at": t["created_at"], "duration": 26 if t["status"] == "completed" else 5,
         "attempt": 1}
        for tasks in QUEUES.values() for t in tasks if t["status"] in ("completed", "failed")
    ]


@app.get("/api/tasks")
def tasks() -> list[dict]:
    return all_queues()


@app.get("/api/devices/{device_id}/queue")
def get_queue(device_id: str) -> list[dict]:
    return QUEUES.get(device_id, [])


@app.post("/api/devices/{device_id}/queue")
def enqueue(device_id: str, payload: dict) -> dict:
    queue = QUEUES.setdefault(device_id, [])
    queue.append(
        _task(
            f"t-{random.randint(3000, 9999)}",
            device_id,
            str(payload.get("script_name", "unknown")),
            "pending",
            len(queue),
        )
    )
    return {"success": True}


@app.delete("/api/devices/{device_id}/queue/{task_id}")
def remove_task(device_id: str, task_id: str) -> dict:
    QUEUES[device_id] = [t for t in QUEUES.get(device_id, []) if t["id"] != task_id]
    for i, t in enumerate(QUEUES[device_id]):
        t["position"] = i
    return {"success": True}


@app.put("/api/devices/{device_id}/queue/reorder")
def reorder(device_id: str, payload: dict) -> dict:
    order = payload.get("task_ids", [])
    queue = {t["id"]: t for t in QUEUES.get(device_id, [])}
    QUEUES[device_id] = [queue[i] for i in order if i in queue]
    for i, t in enumerate(QUEUES[device_id]):
        t["position"] = i
    return {"success": True}


@app.post("/api/devices/{device_id}/queue/start")
def start_queue(device_id: str) -> dict:
    """演示语义：有任务在跑就把它推进到已完成，再启动下一个待执行任务。

    真实后端是起一个执行器串行跑完整个队列；这里无法把执行过程推给前端
    （详情页不轮询队列），所以做成「点一次前进一格」，方便体验状态流转。
    """
    queue = QUEUES.get(device_id, [])
    for t in queue:
        if t["status"] == "running":
            t["status"] = "completed"
            t["log"] = (t["log"] + "\n" if t["log"] else "") + "[demo] 任务执行完成"
    for t in queue:
        if t["status"] in ("pending", "failed"):
            t["status"] = "running"
            break
    return {"success": True}


@app.post("/api/devices/{device_id}/queue/stop")
def stop_queue(device_id: str) -> dict:
    for t in QUEUES.get(device_id, []):
        if t["status"] == "running":
            t["status"] = "pending"
    return {"success": True}


@app.post("/api/tasks/batch-enqueue")
def batch_enqueue(payload: dict) -> dict:
    name = str(payload.get("script_name", "unknown"))
    ids = payload.get("device_ids", [])
    for dev in ids:
        QUEUES.setdefault(dev, []).append(
            _task(f"t-{random.randint(3000, 9999)}", dev, name, "pending", len(QUEUES.get(dev, [])))
        )
    return {"succeeded": len(ids), "failed": 0, "errors": []}


@app.post("/api/tasks/batch-start")
def batch_start(payload: dict) -> dict:
    for dev in payload.get("device_ids", []):
        start_queue(dev)
    return {"succeeded": len(payload.get("device_ids", [])), "failed": 0, "errors": []}


@app.post("/api/tasks/batch-stop")
def batch_stop(payload: dict) -> dict:
    for dev in payload.get("device_ids", []):
        stop_queue(dev)
    return {"succeeded": len(payload.get("device_ids", [])), "failed": 0, "errors": []}


@app.get("/api/settings/auto-tasks")
def auto_tasks() -> dict:
    return {"auto_tasks": ["taobao_signin", "alipay_checkin"]}


@app.post("/api/settings/auto-tasks")
def save_auto_tasks(payload: dict) -> dict:
    return {"success": True, "auto_tasks": payload.get("auto_tasks", [])}


# ── 版本管理（演示：永远「已是最新」） ──

@app.get("/api/update/status")
def update_status() -> dict:
    return {
        "repo_url": "https://github.com/hurttttr/coin11-control",
        "origin_url": "https://github.com/hurttttr/coin11-control",
        "repo_url_source": "settings",
        "default_repo_url": "https://github.com/hurttttr/coin11-control",
        "branch": "master",
        "branch_source": "auto",
        "repo_path": "/app",
        "is_git_repo": True,
        "current_commit": "2059b40",
        "remote_commit": "2059b40",
        "commits_behind": 0,
        "dirty": False,
        "dirty_files": [],
        "deployment": "docker",
        "app_version": json.loads((Path(__file__).resolve().parents[1] / "frontend/package.json").read_text(encoding="utf-8"))["version"],
        "repo_status": "ok",
        "repo_error": "",
        "last_checked_at": datetime.now().isoformat(timespec="seconds"),
    }


@app.get("/api/update/settings")
def update_settings() -> dict:
    return {
        "repo_url": "https://github.com/hurttttr/coin11-control",
        "branch": "master",
        "default_repo_url": "https://github.com/hurttttr/coin11-control",
        "effective_repo_url": "https://github.com/hurttttr/coin11-control",
    }


@app.get("/api/update/progress")
def update_progress() -> dict:
    return {
        "id": "",
        "mode": "",
        "status": "idle",
        "stage": "",
        "stage_label": "",
        "progress": 0,
        "message": "",
        "branch": "master",
        "previous_commit": "2059b40",
        "current_commit": "2059b40",
        "commits_pulled": 0,
        "started_at": None,
        "finished_at": None,
        "elapsed_seconds": 0,
        "logs": [],
        "result": None,
    }


@app.get("/api/update/check")
def update_check() -> dict:
    return {
        "has_update": False,
        "current_commit": "2059b40",
        "latest_commit": "2059b40",
        "commits_behind": 0,
        "commit_messages": [],
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "branch": "master",
        "repo_url": "https://github.com/hurttttr/coin11-control",
        "fetch_ok": True,
    }


@app.post("/api/update/pull")
def update_pull() -> dict:
    return {"started": False, "reason": "演示环境不执行真实更新", "job": update_progress()}


@app.post("/api/update/reclone")
def update_reclone() -> dict:
    return {"started": False, "reason": "演示环境不执行真实更新", "job": update_progress()}


# ---------------------------------------------------------------- 静态前端（演示站用）

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC = Path(__file__).resolve().parent / "web"

if (STATIC / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    """SPA history 路由回退：命中真实文件就返回文件，否则返回 index.html。

    /api/* 与 /ws/* 已在上方注册，FastAPI 按注册顺序匹配，不会被这里吞掉；
    未命中的 /api 路径仍保持 404（前端据此展示错误而不是空白页）。
    """
    if full_path.startswith(("api/", "ws/")):
        raise HTTPException(status_code=404, detail="Not Found")
    candidate = (STATIC / full_path).resolve()
    if full_path and candidate.is_file() and STATIC in candidate.parents:
        return FileResponse(candidate)
    return FileResponse(STATIC / "index.html")


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), log_level="info")
