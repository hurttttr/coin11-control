<div align="center">

# ⛓️ Coin11 Control

**多设备安卓自动化任务控制平台**

[![Version](https://img.shields.io/badge/版本-v0.6.4-00f0ff?style=flat-square)](https://github.com/hurttttr/coin11-control/releases)
[![Docker Pulls](https://img.shields.io/docker/pulls/hurttttr/coin11-control?style=flat-square&logo=docker&logoColor=white)](https://hub.docker.com/r/hurttttr/coin11-control)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vue 3](https://img.shields.io/badge/Frontend-Vue_3-4FC08D?style=flat-square&logo=vue.js&logoColor=white)](https://vuejs.org/)
[![License](https://img.shields.io/badge/许可证-MIT-green?style=flat-square)](https://opensource.org/license/mit)

> 基于 [coin11-tb](https://github.com/czl0325/coin11-tb) 二次开发 · 前端源码在本仓库 [frontend/](frontend/) 目录（monorepo 单服务部署）

</div>

---

## ✨ 功能特性

<table>
<tr>
<td width="50%" valign="top">

**📱 设备管理**
- 自动发现 USB / Wi-Fi 设备
- ADB 无线调试配对（`adb pair`）
- 网段自动预填 + 连接输入优化（IP 末段 + 端口，默认 5555）
- 远程连接 / 断开、实时状态监视

**🐳 DevOps**
- Docker 多阶段构建 + GitHub Actions 自动打包
- 一键启动脚本（`scripts/` 的 `setup` / `start` / `dev`，含 `.bat` 双击壳）
- 脚本仓库页：实时更新进度 / 日志、仓库地址配置、一键重新克隆
- 设置页：代理 / GitHub 加速 / pip 加速、自动任务、系统信息

</td>
<td width="50%" valign="top">

**📋 任务队列**
- 每台设备独立 FIFO 队列
- 拖拽重排、清空已完成
- 批量分配 / 启动 / 暂停，运行中任务保护

**🤖 自动执行**
- 设备连接自动运行任务 ⭐
- 多脚本多选配置
- WebSocket 实时日志 + 截图流（2 FPS）
- 任务超时保护（默认 30 分钟）

**🔒 安全**
- 可选 API Token 鉴权
- WebSocket 连接鉴权
- CORS 白名单校验

</td>
</tr>
</table>

---

## 🖼️ 界面预览

> **在线演示**：<https://hurttttr.github.io/coin11-control/> —— GitHub Pages 上的纯静态演示，
> 用假设备 / 假任务跑真实前端，**不接真机**。详见 [演示站说明](demo/README.md)。

<table>
<tr>
<td width="50%" valign="top">

**设备详情页** — 任务队列 + 终端日志 + 竖屏画面

<img src="docs/screenshots/device-detail.png" alt="设备详情页" width="100%">

</td>
<td width="50%" valign="top">

**仪表盘** — 设备状态、远程连接 / ADB 配对、任务概览

<img src="docs/screenshots/dashboard.png" alt="仪表盘" width="100%">

</td>
</tr>
</table>

---

## 🚀 快速开始

### 环境要求

| 依赖 | 说明 |
|------|------|
| **Python** ≥ 3.12 | 推荐使用 [uv](https://docs.astral.sh/uv/) |
| **ADB** | Android Debug Bridge，需在 PATH 或 `.env` 配置 |
| **Git** | coin11-tb 仓库自动拉取 |
| **Node.js** ≥ 20（可选） | 构建前端产物或本地开发前端时需要；缺失时启动脚本会自动跳过并提示 |

<details>
<summary>ADB 安装（点击展开）</summary>

| 平台 | 安装方式 |
|---|---|
| Windows | 下载 [platform-tools](https://developer.android.com/tools/releases/platform-tools) 解压，加入 PATH 或在 `.env` 配 `ADB_PATH=D:\platform-tools\adb.exe` |
| macOS | `brew install android-platform-tools` |
| Linux | `sudo apt install android-tools-adb` |

安装后验证：`adb version`。

</details>

### 安装 & 启动

**新电脑三步走（Windows 推荐）**：

1. 安装 [uv](https://docs.astral.sh/uv/)：`winget install astral-sh.uv`（或 `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`）
2. 双击 **`scripts\setup.bat`** — 一键初始化：`uv sync` 装 CPython 3.12 + 全部依赖 → 构建 `frontend-dist/`（Node 20+，缺失时跳过并提示）→ 检查 adb / tesseract。幂等可重复运行。
3. 双击 **`scripts\start.bat`** — 启动并自动打开浏览器：**http://127.0.0.1:8000**（页面 + API + `/docs`）

**手动安装（跨平台）**：

```bash
git clone https://github.com/hurttttr/coin11-control.git
cd coin11-control
uv sync                                                    # 按 .python-version 自动装 CPython 3.12
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**开发模式**：双击 `scripts\dev.bat`（后端 uvicorn --reload 8000 + 前端 vite dev 6173 并行，前端热更新）；或两个终端分别跑上面的 uvicorn 与 `cd frontend && npm run dev`。

**生产模式（单端口）**：`scripts\start.bat` / Docker 均为单端口 8000 —— uvicorn 托管 `frontend-dist/`（SPA history 回退 index.html），API 走 `/api/*`、WS 走 `/ws/*`，无需单独起前端。

> Python 钉在 3.12（任务脚本的 torch/easyocr 二进制 wheel 不支持 3.13+，这是"新电脑跑不起来"的头号原因）；
> 常规依赖走清华镜像，torch/torchvision 走 PyTorch 官方 CPU 源（避免数 GB 的 CUDA 轮子）。

---

## 🐳 Docker 部署

多阶段构建，前端编译后与后端打包成单一镜像。按宿主机选一份 compose：

| 宿主机 | 文件 | 设备接入方式 |
|--------|------|--------------|
| NAS / Linux | `docker-compose.yml` | 容器内直连。bridge 下需手输 IP；host 网络可自动发现 |
| Windows + Docker Desktop | `docker-compose.windows.yml` | 复用宿主机的 adb server，发现与重连交给 Windows |

> ⚠️ Docker 不支持 USB 设备透传，请使用 Wi-Fi ADB。
>
> 🧩 镜像按 **x86_64（amd64）** 设计；ARM NAS 会回退到无 mDNS 的 Debian adb，无法自动发现，只能手输 IP。

**NAS / Linux 三步**：把 `docker-compose.yml` 的 `LAN_SUBNET_OVERRIDE` 改成 NAS 的 IP 前三段 → `docker compose up -d` → 打开 `http://<NAS-IP>:8000` 连接手机。想要 mDNS 自动发现，加 `network_mode: host` 并删掉 `ports` 段。

**Windows**：先让宿主机 adb server 常驻（`adb -a nodaemon server`），放行 5037 端口给 Docker 网段，改 compose 里的网段与 `.android` 路径，再 `docker compose -f docker-compose.windows.yml up -d`。

完整步骤（自动发现排查、离线部署、依赖预装/按需、pip 加速、网络设置、持久化）见 **[Docker 部署指南](docs/deployment.md)**。

遇到报错？先查 **[问题排查](docs/troubleshooting.md)** —— 收录了 mDNS 不发现、`PermissionError`、`protocol fault`、GitHub 超时、实时画面不刷新等高频问题。

### ⚠️ 0.6.3 起：脚本仓库必须是「无 torch」版本

0.6.3 镜像已移除 `torch` / `easyocr`（脚本 OCR 改用 ddddocr），镜像体积和任务内存都大幅下降。
但上游 [czl0325/coin11-tb](https://github.com/czl0325/coin11-tb) 的 `utils.py` 仍在模块顶层
`import torch` —— 在 0.6.3 镜像里用它跑任何任务，都会在 import 阶段报 `ModuleNotFoundError`。

请把脚本仓库指向已改造的版本：[hurttttr/coin11-tb](https://github.com/hurttttr/coin11-tb)
（已去掉 torch/easyocr，并带一个 workflow 定时同步上游、自动重新应用改造）：

- **页面操作**：「脚本仓库」页把地址改成上面的 fork，然后点「重新克隆」；
- **或 compose 里指定**（之后 `docker compose up -d`，目录不存在时会自动 clone）：

  ```yaml
      environment:
        - COIN11_TB_REPO_URL=https://github.com/hurttttr/coin11-tb.git
  ```

页面检测到「脚本依赖 torch、而镜像没有 torch」时会弹红色横幅提示，切换并重新克隆后自动消失。

---

## 📚 文档

- **API 文档（Swagger UI）** — http://127.0.0.1:8000/docs。端点均以 `/api` 为前缀；配置 `API_AUTH_TOKEN` 后除 `/api/health` 外需带 `Authorization: Bearer <token>` 或 `X-API-Token: <token>`
- [Docker 部署指南](docs/deployment.md) — 两种部署方式、自动发现、依赖与网络设置
- [问题排查](docs/troubleshooting.md) — 按报错信息检索的解决方案
- [配置说明](docs/configuration.md) — 环境变量、令牌与对外暴露建议
- [更新日志](CHANGELOG.md) — 全部历史版本的变更记录
- [GitHub Releases](https://github.com/hurttttr/coin11-control/releases) — 打 tag 时自动生成的发行说明

---

## 🏗️ 项目结构

<details>
<summary>展开查看完整目录结构</summary>

```
coin11-control/
├── app/
│   ├── main.py                 # FastAPI 入口 + WebSocket + SPA 托管 + 鉴权
│   ├── core/
│   │   ├── config.py           # 配置（pydantic-settings）
│   │   ├── constants.py
│   │   └── logging_config.py   # 统一日志配置
│   ├── api/v1/
│   │   ├── router.py           # 路由聚合 + 批量/设置端点
│   │   ├── devices.py          # 设备管理（GET 保持幂等）
│   │   ├── tasks.py            # 任务队列端点
│   │   └── update.py           # 更新检查/拉取
│   ├── services/
│   │   ├── device_manager.py   # ADB 设备发现（含短 TTL 缓存）
│   │   ├── task_engine.py      # 任务队列引擎（进程树终止 + 超时）
│   │   ├── queue_control.py    # 队列启动共享助手
│   │   ├── auto_task_runner.py # 自动任务触发 + 后台设备监视
│   │   ├── screen_capture.py   # 截图流服务
│   │   ├── websocket_manager.py # WS 连接池（并发广播）
│   │   ├── auto_task_settings.py
│   │   ├── git_ops.py          # git 操作共享层
│   │   ├── repo_manager.py
│   │   └── version_manager.py
│   └── schemas/device.py       # Pydantic 模型
├── coin11_tb/                  # coin11-tb 脚本仓库（运行时自动 clone）
├── frontend/                   # 前端源码（monorepo，本仓库内）
├── demo/                       # 演示站（GitHub Pages 静态版 mock + 可选的 FastAPI 版）
├── docs/                       # 使用文档与截图
├── frontend-dist/              # 前端构建产物（自动构建，已 gitignore）
├── tests/
│   ├── unit/                   # 单元测试（后端）
│   └── integration/
├── .github/workflows/
│   └── docker-build.yml        # 测试闸门 + 镜像构建推送 + 自动创建 Release（tag v* 触发）
├── .env.example
├── requirements*.txt           # uv export 生成：后端 / 测试 / 脚本依赖 / torch CPU 钉版
├── Dockerfile
├── docker-compose.yml
├── docker-compose.windows.yml
└── scripts/                    # Windows 启动脚本（.bat 双击壳，逻辑在同名 .ps1）
    ├── setup.bat / .ps1        # 环境一键初始化（幂等）
    ├── start.bat / .ps1        # 一键启动（uvicorn 8000 + 自动打开浏览器）
    └── dev.bat / .ps1          # 开发模式（后端 reload + 前端 vite dev）
```

</details>

---

## 🤝 贡献

1. Fork 本仓库，创建特性分支（`git checkout -b feat/xxx`）
2. 提交并推送（`git commit -m "feat: xxx"` → `git push origin feat/xxx`）
3. 提交 Pull Request

---

## 📄 许可证

本项目基于 **MIT** 许可证开源。
