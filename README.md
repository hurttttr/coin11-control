<div align="center">

# ⛓️ Coin11 Control

**多设备安卓自动化任务控制平台**

[![Version](https://img.shields.io/badge/版本-v0.6.1-00f0ff?style=flat-square)](https://github.com/hurttttr/coin11-control/releases)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)]()
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)]()
[![Vue 3](https://img.shields.io/badge/Frontend-Vue_3-4FC08D?style=flat-square&logo=vue.js&logoColor=white)]()
[![License](https://img.shields.io/badge/许可证-MIT-green?style=flat-square)]()

> 基于 [coin11-tb](https://github.com/czl0325/coin11-tb) 二次开发 · 前端源码在本仓库 [frontend/](frontend/) 目录（monorepo 单服务部署）

</div>

---

## ✨ 功能特性

<table>
<tr>
<td width="50%">

**📱 设备管理**
- 自动发现 USB / Wi-Fi 设备
- ADB 无线调试配对（`adb pair`）
- 网段自动预填（`GET /api/devices/network-info`）
- 远程连接输入优化（IP 末段 + 端口，网段自动预填，端口默认 5555）
- 远程连接 / 断开
- 实时状态监视

**📋 任务队列**
- 每台设备独立 FIFO 队列
- 拖拽重排、清空已完成
- 批量分配 / 启动 / 暂停
- 运行中任务保护

</td>
<td width="50%">

**🤖 自动执行**
- 设备连接自动运行任务 ⭐
- 多脚本多选配置
- WebSocket 实时日志推送
- WebSocket 截图流（2 FPS）
- 任务超时保护（默认 30 分钟）

**🐳 DevOps**
- Docker 多阶段构建
- GitHub Actions 测试 + 自动打包
- 一键启动脚本（`scripts/`：`setup` / `start` / `dev`，含 `.bat` 双击壳）
- 脚本仓库页：更新实时进度 / 日志、仓库地址配置、一键重新克隆
- 设置页：代理 / GitHub 加速 / pip 加速、自动任务、系统信息

**🔒 安全**
- 可选 API Token 鉴权
- WebSocket 连接鉴权
- CORS 白名单校验

</td>
</tr>
</table>

---

## 🖼️ 界面预览

> **🔗 在线演示**：<https://hurttttr.github.io/coin11-control/>
> 托管在 **GitHub Pages**（纯静态，无需后端）：用假设备 / 假任务跑真实前端 —— `fetch` 与
> `WebSocket` 由浏览器内的 mock 接管，右侧画面是 canvas 现画的模拟手机屏，日志持续推送，
> 任务可以新增、拖拽排序、点「开始执行」一步一步推进状态。**不接真机**，别把它当成能操作真机的实例。
> 演示站源码在 [`demo/`](demo/)：静态版跑 mock，另有 `demo/server.py`（FastAPI）可本地起真 WS 服务。

**设备详情页** — 左列任务队列 + 终端日志，右列竖屏画面（v0.5.0 起的布局）：

![设备详情页](docs/screenshots/device-detail.png)

**仪表盘** — 设备状态统计、远程连接 / ADB 配对、任务概览：

![仪表盘](docs/screenshots/dashboard.png)

---

## 🚀 快速开始

### 环境要求

| 依赖 | 说明 |
|------|------|
| **Python** ≥ 3.12 | 推荐使用 [uv](https://docs.astral.sh/uv/) |
| **ADB** | Android Debug Bridge，需在 PATH 或 `.env` 配置 |
| **Git** | coin11-tb 仓库自动拉取 |
| **Node.js** ≥ 20（可选） | 构建前端产物 `frontend-dist/` 或本地开发前端时需要；缺失时 `scripts/setup.bat` / `scripts/start.bat` 会自动跳过并提示 |

### ADB 安装

<details>
<summary>点击展开安装指南</summary>

**Windows**
```bash
# 1. 下载 Platform Tools 并解压
# 2. 将路径加入系统 PATH 或 .env 配置
#    ADB_PATH=D:\platform-tools\adb.exe
# 3. 验证
adb version
```

**macOS**
```bash
brew install android-platform-tools
```

**Linux**
```bash
sudo apt install android-tools-adb
```
</details>

### 安装 & 启动

**新电脑三步走（Windows）**：

1. 安装 [uv](https://docs.astral.sh/uv/)：`winget install astral-sh.uv`（或官方脚本 `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`）
2. 双击 **`scripts\setup.bat`** — 环境一键初始化：`uv sync` 自动安装 CPython 3.12 并创建 .venv（含 coin11-tb 任务脚本全部依赖）→ 构建前端产出 `frontend-dist/`（需 Node 20+，缺失时跳过并给安装指引，之后 `scripts\start.bat` 检测到缺失也会自动补建）→ 检查 adb / tesseract。幂等可重复运行。
3. 双击 **`scripts\start.bat`** — 启动服务并自动打开浏览器。前后端同端口：**http://127.0.0.1:8000**（页面 + API + 文档 `/docs`）。

**开发模式**：双击 `scripts\dev.bat`（并行：后端 uvicorn --reload 8000 + 前端 vite dev 6173，改前端热更新）；或两个终端分别跑 `uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` 与 `cd frontend && npm run dev`。

**生产模式（单端口）**：`scripts\start.bat` / Docker 均为单端口 8000 —— 后端 uvicorn 托管 `frontend-dist/`（SPA history 路由回退 index.html），API 走 `/api/*`、WS 走 `/ws/*`，无需单独起前端服务。

```bash
git clone https://github.com/hurttttr/coin11-control.git
cd coin11-control

# 安装依赖（uv 按 .python-version 自动安装 CPython 3.12 并创建 .venv）
uv sync

# 启动（开发模式）
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问 **http://127.0.0.1:8000/docs** 查看 Swagger 文档。

> Python 钉在 3.12（任务脚本依赖的 torch/easyocr 等二进制 wheel 不支持 3.13+，这是"新电脑跑不起来"的头号原因）；
> 常规依赖走清华镜像，torch/torchvision 走 PyTorch 官方 CPU 源（+cpu 构建，避免数 GB 的 CUDA 轮子）。

---

## 🐳 Docker 部署

项目使用**多阶段构建**，前端编译后与后端打包成单一镜像。仓库提供两份 compose，按宿主机选一份：

| 宿主机 | 文件 | 设备接入方式 |
|--------|------|--------------|
| NAS / Linux | `docker-compose.yml` | 容器内直连。bridge 下需手输 IP；host 网络可自动发现 |
| Windows + Docker Desktop | `docker-compose.windows.yml` | 复用宿主机的 adb server，发现与重连交给 Windows |

> ⚠️ Docker 不支持 USB 设备透传，请使用 Wi-Fi ADB。

> 🧩 **架构支持**：镜像按 **x86_64（amd64）** 设计 —— Google 只为该架构发布 Linux 版
> platform-tools，其中的 adb 带 mDNS 后端，才能自动发现并重连无线调试设备。
> **ARM NAS（aarch64）会自动回退到 Debian 的 adb，该二进制裁掉了 mDNS 后端**，
> 因此 ARM 机器上「自动发现」不可用，只能手输 IP 连接（见[方式一](#方式一nas--linux)末尾说明）。

### 方式一：NAS / Linux

1. 打开 `docker-compose.yml`，把 `LAN_SUBNET_OVERRIDE` 改成 NAS 的 IP 前三段（如 NAS 是 `192.168.31.5` 就填 `192.168.31`）。
2. 启动：

```bash
docker compose up -d
```

3. 浏览器打开 `http://<NAS-IP>:8000`，在「连接」里输入手机 IP 的最后一段与端口完成连接。

**想让手机自动被发现（免手输 IP）？** 在 `services.server` 下加一行 `network_mode: host`，同时删掉 `ports` 段（host 模式下端口映射无效），重启容器即可。容器内的 adb 会通过 mDNS 自动发现并连接已配对设备，手机开关无线调试后也能自动重连。注意：仅 Linux/NAS 有效，且手机需与 NAS 处于同一局域网（同一 VLAN、未开 AP 隔离）。

**ARM NAS（aarch64）用不了自动发现。** 构建日志里会有这一行：

```text
[build] arm64 无官方 platform-tools，回退 Debian adb（无 mDNS 自动发现）
```

Google 没有发布 ARM 版 Linux platform-tools，镜像只能装 Debian 的 `android-tools-adb`（adb 34.x），
它的 mDNS 后端在编译时就被裁掉了：`adb mdns check` 输出空行、`adb mdns services` 永远是空列表，
**加 `network_mode: host` 也不会变好**。这类机器只能手动连接 —— 手机「开发者选项 → 无线调试」
里查看当前端口（或用 `adb tcpip 5555` 固定为 5555），在网页「连接」里填 `IP:端口`；手机重启或
关闭过无线调试后端口会变，需要重新连一次。

### 方式二：Windows + Docker Desktop

Windows 上 `network_mode: host` 拿不到局域网（Docker Desktop 跑在自己的 NAT 虚拟机里，容器只能看到 172.x），所以改由宿主机的 adb server 负责发现与连接，容器只当客户端——等价于「借用 Windows 上本来就能自动连接设备的那套能力」。

1. **让宿主机的 adb server 常驻**（PowerShell，这个窗口别关）：

```powershell
adb kill-server
adb -a nodaemon server    # 必须 -a，否则只监听 127.0.0.1:5037
```

2. **放行 Docker/WSL 网段**（只需执行一次，否则被 Windows 防火墙拦掉）：

```powershell
New-NetFirewallRule -DisplayName "adb 5037 for docker" -Direction Inbound `
  -Protocol TCP -LocalPort 5037 -RemoteAddress 172.16.0.0/12 -Action Allow
```

3. **改 `docker-compose.windows.yml` 两处**：`LAN_SUBNET_OVERRIDE` 改成局域网 IP 前三段；`.android` 挂载路径里的用户名改成你自己的（默认 `C:/Users/Administrator/.android`）。

4. **启动并验证**：

```bash
docker compose -f docker-compose.windows.yml up -d
docker exec coin11-control adb devices    # 应与 Windows 上 adb devices 的输出一致
```

两个注意点：两端 `adb version` 必须一致（不一致时容器内客户端会先杀掉宿主机的 adb server，设备列表瞬间清空）；不要在容器里执行 `adb kill-server`，会连带杀掉 Windows 上那一个。

### 手机没有自动出现？

自动发现要同时满足「host 网络」+「镜像内 adb 支持 mDNS」，逐条排查：

1. `docker exec coin11-control adb mdns check` 应输出 `mdns daemon version [adb discovery ...]`。
   输出为空说明镜像里的 adb 被裁掉了 mDNS 后端（旧镜像用的是 Debian 编译的 adb），需要重建镜像。
2. `docker exec coin11-control adb mdns services` 不是即时返回，实测约 8 秒后才列出设备，别只跑一次就下结论。
3. 手机需 Android 11+ 且与 NAS 在同一 VLAN（访客网络、AP 隔离会挡掉组播）。
4. ARM 架构 NAS 用不了自动发现：镜像会回退到 Debian adb（无 mDNS 后端），见[方式一](#方式一nas--linux)末尾的处理办法。

### 任务脚本报 `PermissionError: '/root/.EasyOCR/model'`？

任务日志里出现 `import utils` 直接失败、堆栈指向 `easyocr.Reader` 与 `/root/.EasyOCR`，
说明进程是以非 root 身份跑的（0.4.4 起入口脚本会降权到 `app`），但 `HOME` 还指向 root 的家目录。

v0.5.2 已在入口脚本里修好。**老镜像临时绕过**：在 compose 的 `environment` 里加两行，然后 `up -d`：

```yaml
      - HOME=/home/app
      - EASYOCR_MODULE_PATH=/app/data/easyocr
```

`/app/data` 是持久卷，模型放这里还能避免每次重建容器都重新下载（约 100MB，jaided.ai 很慢）。

### 通用说明

```bash
# 升级到新版本
docker compose pull && docker compose up -d

# 不用 compose 时直接 docker run
docker run -d --name coin11-control -p 8000:8000 -v coin11-data:/app/data \
  docker.io/hurttttr/coin11-control:latest
```

**镜像默认预装任务脚本依赖**（拉取约 790 MB / 本地解压约 3.1 GB），容器起来就能直接跑任务。
这是权衡后的默认值：

- 预装 = 一次性 790 MB 的**压缩层**拉取，registry 会缓存，升级只拉变化层，且容器启动即可用；
- 不预装 = 镜像只要 141 MB，但首次任务得下 **1.5 GB 的 wheel**（pip 传的是未压缩 wheel，比
  镜像层压缩后还大），国内实测 **18 分钟**，还要求宿主机能访问 PyPI——NAS / 内网 / 无代理环境
  下会直接失败，用户看到的是"任务一启动就报错"。

所以对"部署完就要跑签到脚本"的使用场景，预装的总下载量更小、且零等待。

只做设备管理 / 调 API、不打算在容器里跑任务，或对镜像体积、带宽敏感时，可以构建精简镜像：
脚本依赖改为**首次执行任务时**按需下载到持久卷 `/app/data/py-deps`，之后通过 `PYTHONPATH`
注入任务子进程。

```bash
docker build --build-arg WITH_SCRIPT_DEPS=0 -t coin11-control:slim .
```

- 只开页面看设备、不跑任务 → 永远不会触发下载；
- 下载一次即持久化：重建容器、升级镜像（需求文件未变）都不重复下载；
- 安装进度实时写进任务日志（前端任务面板可见），失败原因也会写清楚；
- 想部署后先预热、别让第一次任务干等十几分钟（实测清华源约 18 分钟），可手动触发：

```bash
curl -X POST "http://127.0.0.1:8000/api/deps/install"   # 后台安装
curl "http://127.0.0.1:8000/api/deps"                   # 状态 + 最近 50 条安装日志
```

（预装镜像下 `GET /api/deps` 直接是 `ready`，上面的预热请求会返回 `started=false`，不会重复下载。）

### pip 加速

镜像里写了一份系统级 `/etc/pip.conf`，对**所有** pip 调用生效（构建期装后端依赖、构建期预装
脚本依赖、运行期按需安装、以及手工 `docker exec pip`）：

```ini
[global]
index-url = https://pypi.tuna.tsinghua.edu.cn/simple
timeout = 30
retries = 5
disable-pip-version-check = true
no-input = true
```

实测（同一网络）：官方 PyPI 约 60 kB/s 且频繁 15 秒 read timeout；清华 / 中科大 / 阿里
镜像都在 MB/s 级。超时故意不设太大——镜像源够快，卡住时宁可靠 retries 尽快换下一个节点，
而不是让安装"看起来卡死十分钟"。

- 海外构建：`docker build --build-arg PYPI_INDEX_URL=https://pypi.org/simple .`
  （CI 的 GitHub runner 在海外，已显式这么传）
- 换镜像源：`--build-arg PYPI_INDEX_URL=https://mirrors.ustc.edu.cn/pypi/simple`

### 运行期网络设置（网页「设置」页）

代理、GitHub 加速、pip 加速都是**运行时设置**——换宽带、换 NAS、临时开代理都不用重建镜像。
三项都落在 `network_settings.json`（Docker 下在 `/app/data` 持久卷内），保存即生效：

| 设置 | 作用范围 | 说明 |
|---|---|---|
| HTTP / SOCKS 代理 | git、pip 子进程 | 同时下发 `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`（大小写两套：git 读小写、Python 读大写） |
| GitHub 加速 | 脚本仓库的 clone / pull | 前缀式镜像：`https://ghfast.top/` + 原始地址。开启后自动改写仓库 `origin`，关闭后还原 |
| pip 加速 | 按需安装脚本依赖 | 开 = 用镜像源（可自定义，留空跟随 `/etc/pip.conf`）；关 = 强制官方 PyPI |

页面上每项都有「测试连通性」：GitHub 走 `git ls-remote`，pip 直接探索引页，配完能立刻验证。
对应的 API：

```bash
curl http://127.0.0.1:8000/api/network              # 读取设置 + 当前生效值
curl -X POST http://127.0.0.1:8000/api/network/test \
  -H 'Content-Type: application/json' -d '{"target":"github"}'   # 或 "pip"
```

> 改 GitHub 加速会改写仓库 `origin`（不是只影响下一次 pull）。如果用的是 ssh 地址
> （`git@github.com:...`），前缀式镜像不支持，会被原样保留。

### 两类版本提示（页面顶部横幅）

两者独立检查、可以同时出现，升级方式完全不同：

| 提示 | 检查对象 | 能做什么 |
|---|---|---|
| **平台镜像有新版本** | 本项目镜像的 tag（默认 `hurttttr/coin11-control`） | 页面**不能**自升级；横幅给「复制升级命令」：`docker compose pull && docker compose up -d` |
| **新版本可用**（脚本仓库） | coin11-tb 仓库的提交 | 页面里可直接「立即更新」（见「脚本仓库」页） |

镜像版本的判定：Docker Hub / GHCR registry API 读 tag 列表（匿名可读公开包），只比较 `x.y.z` 形式
（`0.5`、`latest`、commit sha 不参与），取最大值与当前 `app_version()` 比较。

- 结果缓存 6 小时（`PROJECT_UPDATE_TTL_SECONDS`），避免每次刷新页面都打 registry；
- 离线 / 内网访问不到 registry 时**只记录提示、不弹横幅**，不影响页面其它功能；
- 点横幅的 ✕ 只忽略"当前这个版本"（记在 localStorage），下一个版本发布后会重新提示；
- 「设置 → 系统信息」里有同样的信息 + 「检查镜像更新」按钮（强制刷新缓存）。

```bash
# 只想确认有没有新版
curl http://127.0.0.1:8000/api/update/project            # 走缓存
curl "http://127.0.0.1:8000/api/update/project?force=true"  # 强制重查
# 完全关闭（离线部署）
# PROJECT_UPDATE_CHECK=0
```

torch 走 `download.pytorch.org` 的 CPU 轮子（PyPI 上的 linux `torch` 是 CUDA 构建，会连带
`nvidia-*` 多占 ~2 GB），构建期与运行期都是如此，可用 `RUNTIME_DEPS_TORCH_INDEX_URL` 换源。

离线 / 纯内网机器：直接用默认镜像（已预装依赖）`docker save` 带走即可：

```bash
docker save hurttttr/coin11-control:latest | gzip > coin11.tar.gz
# 拷到离线机器
docker load -i coin11.tar.gz
```

> 升级镜像后若需求文件内容变了（依赖版本调整），首次任务会自动重装到干净目录；
> 依赖本身（`/app/data/py-deps`）在持久卷里，不会因为 `docker compose pull` 丢失。
>
> 上游仓库若自带新增依赖，把它的 requirements 文件加进 `RUNTIME_DEPS_EXTRA_REQUIREMENTS`
> （逗号分隔，相对项目根目录或绝对路径，如 `coin11_tb/requirements.txt`）即可自动一并安装，
> 无需重建镜像。

持久化：两份 compose 都挂载 `./coin11-data:/app/data`（任务脚本与自动任务配置，便于直接查看/备份）。NAS 版另有命名卷 `adb-identity:/home/app/.android` 存 ADB 密钥；Windows 版改为只读挂载宿主机的 `.android` 目录，与 Windows 共用同一套密钥，因此不需要该卷（脚本依赖改挂命名卷 `deps-data:/app/py-deps`，避开 Windows bind mount 上装数万个小文件极慢的问题）。重建容器都不会丢失。

**ADB 配对报 `protocol fault (couldn't read status length): Success`？（NAS 版）**
几乎都是 `adb-identity` 卷权限问题：卷被创建成 `root:root`，容器内 `app(10001)` 写不了，
`adbkey` 生成失败，配对在协议握手前就断开（`Success` 只是 TCP 连上了，不是配对成功）。
镜像已预建 `/home/app/.android` 并由入口脚本在启动时修正旧卷属主，正常无需处理；
若历史卷仍是 root，手动修一次：

```bash
docker run --rm -v coin11-control_adb-identity:/v alpine chown -R 10001:10001 /v
docker compose restart
```

**访问 GitHub / GHCR 超时**：在 compose 的 `environment` 里加 `HTTP_PROXY` / `HTTPS_PROXY`，
并务必让 `NO_PROXY` 排除 `localhost` 与内网网段，否则容器访问局域网手机会被代理劫持，
ADB 连接直接失败（样例见 `docker-compose.yml` 注释）。

---

## 📡 API 文档

所有端点均以 `/api` 为前缀。完整文档见 Swagger UI：`http://127.0.0.1:8000/docs`

> 🔑 若配置了 `API_AUTH_TOKEN`，除 `/api/health` 外所有端点均需携带
> `Authorization: Bearer <token>` 或 `X-API-Token: <token>` 请求头。

### 设备管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/devices` | 获取设备列表 |
| `GET` | `/api/devices/network-info` | 获取局域网网段与本机 IP（`{"subnet":"192.168.1","host_ip":"192.168.1.10"}`） |
| `POST` | `/api/devices/connect` | 远程连接（`{"address":"IP:Port"}`） |
| `POST` | `/api/devices/pair` | ADB 无线配对（`{"address":"IP:Port","code":"123456"}`） |
| `DELETE` | `/api/devices/{serial}` | 断开设备 |

> **🔌 远程连接 / ADB 配对（Android 11+ 无线调试）**
> 1. 前端通过 `GET /api/devices/network-info` 自动探测本机局域网网段（`{"subnet":"192.168.1","host_ip":"192.168.1.10"}`），
>    并在输入框中自动预填网段前缀。`LAN_SUBNET_OVERRIDE` 设置后优先于自动探测——
>    Docker 部署必配：容器内只能探测到虚拟网桥网段，无法得知宿主机真实局域网。
> 2. 远程连接：只需输入 IP 最后一段（如 `100`）与端口（默认 `5555`），前端拼成完整地址
>    `IP:Port` 后调用 `POST /api/devices/connect`；直接粘贴完整地址同样兼容。
> 3. ADB 配对：在配对弹窗输入 IP 最后一段（网段已预填）、配对端口与 6 位配对码，调用
>    `POST /api/devices/pair` 完成 `adb pair`。
> 4. **前提**：手机需开启「开发者选项 → 无线调试」，与电脑处于同一局域网；若需手机访问后端，
>    `HOST` 需为 `0.0.0.0`（`/api/*` 建议同时设置 `API_AUTH_TOKEN`）。

### 任务队列

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | …​/queue | 获取队列 |
| `POST` | …​/queue | 添加任务 |
| `DELETE` | …​/queue/{task_id} | 移除任务 |
| `POST` | …​/queue/start | 启动执行 |
| `POST` | …​/queue/stop | 停止执行 |

### 批量操作

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/tasks/batch-enqueue` | 批量分配任务 |
| `POST` | `/api/tasks/batch-start` | 批量启动队列 |
| `POST` | `/api/tasks/batch-stop` | 批量暂停队列 |

### 自动任务设置

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/settings/auto-tasks` | 获取自动任务脚本列表 |
| `PUT` | `/api/settings/auto-tasks` | 设置自动任务脚本列表 |

### 网络与加速设置

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/network` | 读取代理 / GitHub 加速 / pip 加速设置 + 当前生效值 |
| `PUT` | `/api/network` | 保存并立即生效（GitHub 加速会同步改写仓库 `origin`） |
| `POST` | `/api/network/test` | 连通性自检：`{"target":"github"}` 或 `{"target":"pip"}` |

### 其他

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/health` | 健康检查 |
| `GET` | `/api/scripts` | 可用脚本列表 |
| `GET` | `/api/update/status` | 仓库 / 部署环境信息（不发起网络请求） |
| `GET` | `/api/update/check` | 检查任务脚本仓库（coin11-tb）更新 |
| `GET` | `/api/update/project` | 检查**本项目镜像**是否有新版本（`?force=true` 跳过缓存） |
| `POST` | `/api/update/pull` | 启动异步更新任务（`202`，进度走 `/progress`） |
| `GET` | `/api/update/progress` | 当前 / 最近一次更新任务的进度与日志 |
| `GET` / `PUT` | `/api/update/settings` | 读取 / 保存 GitHub 仓库地址与跟踪分支 |
| `GET` | `/api/deps` | 任务脚本依赖状态 + 最近 50 条安装日志 |
| `POST` | `/api/deps/install` | 后台触发依赖安装（`?force=true` 强制重装） |
| `POST` | `/api/update/reclone` | 备份旧目录并重新克隆（需 `{"confirm":true}`） |

### 脚本仓库（`/updates`）

侧边栏「脚本仓库」页面用于管理任务脚本仓库（coin11-tb）：

> 原先这一页叫「版本管理」，同时塞了平台自身的版本 / 部署信息，与"仓库版本"混在一起。
> 0.6.0 起拆开：**平台信息挪到「设置 → 系统信息」**，本页只讲脚本仓库。

- **实时进度**：更新任务拆成「检查仓库 → 拉取引用 → 比对差异 → 合并更新 → 校验」阶段，
  页面展示进度条、阶段、耗时与逐行日志；任务在后端进程内运行，**刷新页面可继续接上**。
- **失败可见**：fetch / checkout / 本地修改等失败原因会原样展示，不再出现"横幅一闪而过"。
- **仓库地址可配置**：页面可指定任意 GitHub 仓库地址与分支，保存后立即写入现有仓库的
  `origin`，配置持久化到 `UPDATE_SETTINGS_FILE`（Docker 下为 `/app/data/update_settings.json`）。
- **重新克隆**：仓库历史分叉或切换仓库时使用；旧目录会改名备份为 `<路径>.bak-<时间戳>`，
  不会删除。

> 🐳 **Docker 部署**：本页可在容器内更新**任务脚本仓库**（挂载在 `/app/data/coin11_tb`）。
> 平台本体（后端 + 前端镜像）不支持页面自更新：有新版时页面顶部会提示，按 README 的
> Docker 章节重新拉取镜像即可。

> 🪟 **Windows 挂载修复**：Docker Desktop 把 bind mount 中的文件暴露为 `0777`，
> 旧版本会因此把每个脚本都判定为"已修改"，`git pull` 直接失败。现在所有 git 命令
> 都带 `-c core.fileMode=false`，并在启动 / 克隆后写入仓库配置，更新可正常完成。

---

## 📦 版本发布说明

> 版本说明按 `0.x` 系列分组折叠：先展开系列，再展开具体版本。

<details open>
<summary><strong>0.6.x — 网络与加速设置 / 平台镜像版本提示</strong></summary>

<details open>
<summary><strong>v0.6.1 (2026-12-06)</strong> — 🐳 平台镜像托管迁移到 Docker Hub</summary>

**🐳 Docker：**

- 平台镜像从 GHCR 迁移到 **Docker Hub**（`hurttttr/coin11-control`），`docker-compose.yml` / README 里的镜像地址同步更新。
- 默认分支构建现在也会发布 `latest` tag，`docker compose pull` 直接可用；版本检查同时兼容 Docker Hub 与 GHCR registry API。

**🐛 修复：**

- 依赖安装的失败冷却哨兵在刚启动的 CI runner 上会把首次安装误判为「冷却期内刚失败过」，导致打包闸门偶发失败。
- 推送前预检改用 Docker Hub 官方 token 交换流程；探针 tag 固定为 `ci-preflight` 并每次覆盖推送，不再按 commit 生成新 tag、不再累积（也不需要 PAT 的 Delete 权限）。
- 推后 tag 校验改为逐个检查 `metadata-action` 输出的全部 tag（此前只检查了第一个）。

</details>

<details>
<summary><strong>v0.6.0 (2026-12-05)</strong> — 🎛 设置页重构：代理 / GitHub 加速 / pip 加速，平台镜像新版提示</summary>

**✨ 新功能：**

- 🎛 **「设置」页重构** — 原来「版本管理」一页同时承载"脚本仓库版本"和"平台自身信息"，主题混在一起。
  现在拆为：**脚本仓库**（仓库来源 / 版本对比 / 更新 / 重新克隆）与 **设置**（网络与加速 +
  自动任务 + 系统信息）。
- 🌐 **网络代理** — 页面配置 HTTP / SOCKS 代理，作用于 git 与 pip 子进程（同时下发大写与小写
  变量：git 读小写、Python 读大写）；`不走代理` 默认排除回环与 `host.docker.internal`。
- 🚀 **GitHub 加速** — 前缀式镜像（默认 `https://ghfast.top/`），开启后自动改写仓库 `origin`，
  关闭自动还原；ssh 地址（`git@github.com:`）不做改写。
- ⬇ **pip 加速开关** — 开：用镜像源（可自定义，留空跟随镜像内 `/etc/pip.conf`）；关：强制走官方
  PyPI。优先级：页面开关 > `RUNTIME_DEPS_PIP_INDEX_URL` > 镜像内 pip.conf。
- ⬆ **平台镜像版本提示** — 顶部横幅与脚本仓库的更新提示并存：读 GHCR 的 tag 列表判断本项目
  镜像是否有新版（结果缓存 6 小时，离线只降级为提示）；点 ✕ 只忽略"当前这个版本"。
- 📊 **依赖状态可见** — `GET /api/deps` 首次访问补一次探测，设置页直接显示"已就绪 / 未安装"，
  并提供「立即安装 / 重装」。
- 🔌 **ADB mDNS 自动补连** — 换网、无线调试重开、adb server 重启后 `adb devices` 为空但
  `adb mdns services` 能看到设备时，周期性执行一次 `adb connect` 自愈（每轮以 adb 实际设备
  列表为准，不缓存状态）。
- 🧪 **连通性自检** — 代理 / GitHub 加速 / pip 源三项各有一个「测试」按钮（`git ls-remote` 与
  索引页探测），配完立刻能验证。

**🐳 Docker：**

- **脚本依赖默认预装进镜像**（654 MB 拉取 / 2.58 GB 解压）。实测对比：预装 = 一次压缩层拉取 +
  首任务零等待；按需 = 141 MB 镜像 + 首任务下载 1.5 GB **未压缩 wheel**（约 18 分钟，且要求
  宿主机能访问 PyPI）。只做设备管理时可 `--build-arg WITH_SCRIPT_DEPS=0` 构建精简镜像（141 MB）。
- **pip 加速写进镜像** `/etc/pip.conf`（镜像源 + timeout 30 / retries 5），构建期、运行期按需
  安装、手工 `docker exec pip` 全部生效；重型依赖层加 BuildKit 缓存挂载，改其它内容重建不再
  重下 1.5 GB。
- **打包清理** — `tests/`、`demo/`、`docs/`、pytest 临时目录、以及任务运行时落在仓库根目录的
  `tb_*_coin11_launcher.py`（含宿主机绝对路径）不再进入镜像。

**🐛 修复：**

- 预装镜像升级后，持久卷里过期的依赖指纹会触发一次无谓的 1.5 GB 重装，且卷里的旧依赖会通过
  `PYTHONPATH` 盖住镜像内新版 —— 现在区分"依赖来自镜像还是来自卷"，镜像够用时不注入、不重装。
- `opencv-python` 与 `opencv-python-headless` 被同时安装（两份 `.libs` 多占约 200 MB，且 cv2 实际
  加载哪一份取决于安装顺序）—— 统一钉 headless 版本。

</details>

</details>

<details>
<summary><strong>0.5.x — 设备详情页布局重构 / Docker 自动发现</strong></summary>

<details open>
<summary><strong>v0.5.2 (2026-12-05)</strong> — 🔧 修复降权运行导致的 /root 权限错误（任务脚本 import 阶段就失败）</summary>

**🐛 关键修复：**

- 🔧 **任务脚本报 `PermissionError: '/root/.EasyOCR/model'`** — 0.4.4 起主进程由 `setpriv`
  降权到 `app(10001)`，但镜像的 `HOME` 仍是 `/root`（权限 700、属主 root）。easyocr 在
  `coin11_tb/utils.py` **import 期**就创建 `$HOME/.EasyOCR/model`，于是所有任务脚本连
  `import utils` 都过不去（连带 onnxruntime 的 telemetry 写入失败）。入口脚本现在显式
  `export HOME=/home/app`。
- 💾 **OCR 模型落到持久卷** — 未显式设置 `EASYOCR_MODULE_PATH` 时，入口脚本默认指向
  `/app/data/easyocr`，重建容器不再重新下载约 100MB 模型（`/app/data` 只读时自动退回
  `$HOME/.EasyOCR`）。

**📖 文档：** Docker 章节补充该报错的排查与临时绕过办法（老镜像可在 compose 里加
`HOME=/home/app`、`EASYOCR_MODULE_PATH=/app/data/easyocr` 两个环境变量）。

</details>

<details>
<summary><strong>v0.5.1 (2026-12-05)</strong> — 🔌 Docker 内无线调试自动发现（mDNS）</summary>

**🐛 关键修复：**

- 🔌 **容器里手机不会自动出现（只能手输 IP）** — 旧镜像装的是 Debian 的
  `android-tools-adb`(34.0.5)，这个二进制在编译时就裁掉了 mDNS 后端：`adb mdns check`
  输出空行、二进制里连 `_adb-tls-connect._tcp` 字符串都不存在、`adb mdns services`
  永远返回空列表 —— 所以即使开了 `network_mode: host` 也换不来自动发现。现改为安装
  官方 platform-tools 的 adb（37.0.3），`adb mdns check` 输出
  `mdns daemon version [adb discovery 0.0.0]`，配对过的设备会被自动发现并重连。
- 🧩 **架构回退** — Google 只提供 x86_64 版 Linux platform-tools；`arm64` 构建时打印
  `[build] arm64 无官方 platform-tools，回退 Debian adb（无 mDNS 自动发现）` 并装回
  Debian adb，行为与旧版一致（无 mDNS，只能手输 IP）。**x86_64 NAS 是本版本的目标环境**。

**📖 文档：**

- 🧩 **Docker 章节补架构支持说明** — 明确「x86_64 可自动发现 / ARM 不可用」及 ARM 的手动连接办法
- 🔍 **新增「手机没有自动出现？」四步排查** — `mdns check` → `mdns services`（实测约 8 秒后
  才有结果）→ VLAN / AP 隔离 → ARM 回退

</details>

<details>
<summary><strong>v0.5.0 (2026-12-02)</strong> — 🖥️ 设备详情页重排：小屏一屏可见 + 竖屏画面 + 日志占比</summary>

**✨ 界面（对应 Issue #2）：**

- 🖥️ **设备详情页重新分栏** — 左列「任务队列 + 终端日志」上下分，右列「实时设备画面」跨两行
  占满整列高度；整页高度锁定视口（`100dvh - 上下留白`），1366×768 下不再需要整页滚动
  （此前整页约 1088px，日志被挤出屏幕）
- 📱 **画面按竖屏比例自适应** — 去掉写死的 `aspect-ratio: 16/9`：手机截图是 9:19.5 竖屏，
  塞进横向容器后有效画面只占约 1/4、两侧全是黑边；现在容器撑满网格行、图片等比缩放居中
- 📜 **终端日志增加屏占比** — 日志区改为占视口约 30% 且始终完整可见（原来是页面底部一个
  固定 500px 高的区块，小屏上大半看不到）；`LogViewer` 新增 `fill` 模式，其他页面行为不变
- 🪟 **小屏更友好** — 页面留白改为 `clamp()` 随视口收缩；侧栏 ≤1600px 收窄到 232px、
  ≤1180px 收成 76px 图标栏（标签隐藏后补 `aria-label`，不影响读屏）
- 📐 **≤900px 单列堆叠** — 窄屏下任务区 / 画面 / 日志纵向排列，整页恢复自然滚动

**🧹 工程整理：**

- 📁 **启动脚本收进 `scripts/`** — `setup` / `start` / `dev` 六个文件从仓库根移入 `scripts\`，
  根目录只留标准配置与 Docker 文件；`.bat` 双击壳逻辑不变，`.ps1` 自行推导仓库根目录
- 📖 **README 结构描述纠错** — 移除已删除的 `ci.yml` 条目、修正测试目录说明与脚本路径
- 🖼️ **README 增加界面预览与在线演示** — 首页放设备详情 / 仪表盘截图，并附 GitHub Pages
  演示地址（`demo/` 下为演示站源码：静态版用浏览器内 mock，另有 FastAPI 版）

</details>

</details>

<details>
<summary><strong>0.4.x — monorepo 化 / 版本管理页 / Docker 完善</strong></summary>

<details>
<summary><strong>v0.4.4 (2026-12-01)</strong> — 🔌 Docker 下 ADB 配对修复（身份卷权限）</summary>

**🐛 关键修复：**
- 🔌 **Docker 部署 `adb pair` 报 `protocol fault (couldn't read status length): Success`** —
  镜像以 `app(10001)` 运行，但命名卷 `adb-identity:/home/app/.android` 首次创建时挂载点归
  `root:root`，`adb keygen` 报 `Permission denied`、生成不出 `adbkey`，配对于是在 TLS 握手前
  直接断开。末尾的 `Success` 只是错误码残留 —— TCP 确实连上了，但配对并未成功；
  与 ADB 版本、容器网络无关。
- 🐳 **镜像预建 ADB 目录** — `/home/app/.android` 归属 `app`，Docker 创建命名卷时会继承该
  属主，全新部署不再踩坑
- 🚪 **容器入口脚本** — 新增 `docker-entrypoint.sh`：启动时检查 `/app/data` 与
  `/home/app/.android` 属主，非 `10001:10001` 即 `chown -R` 修正，再用 `setpriv` 降权运行
  主进程。已存在的 root 属主旧卷升级后自动修复，不必手工 chown

**🔌 部署：**
- `docker-compose.yml` 精简注释并按「基础配置 / ⚠️必改 / 可选」分段；
  `LAN_SUBNET_OVERRIDE` 改为默认启用（唯一必改项：换成自己的局域网网段）
- 出网代理（`HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`）单独成块、标注可选：
  `NO_PROXY` 必须排除内网网段，否则容器访问手机会被代理劫持，ADB 连接直接失败

**📖 文档：**
- README 补充上述报错的成因、手工修复命令与代理配置注意事项

</details>

<details>
<summary><strong>v0.4.3 (2026-11-08)</strong> — ⏱️ 任务超时可控 + 截图流按需采集</summary>

**✨ 新功能：**
- ⏱️ **任务限额可配置** — `TASK_TIMEOUT_SECONDS`（默认 3600s，`<=0` 不限）取代硬编码的 30 分钟总上限；
  新增 `TASK_IDLE_TIMEOUT_SECONDS`（默认 600s），连续无输出即判定卡死，专治脚本里
  `while True` 转死却既不报错也不打印的情况
- 🖼️ **截图流按需采集** — 只在有 WebSocket 观看者时才采集；页面切到后台自动停流；
  任务执行中自动降频（`SCREENCAST_FPS_DURING_TASK`），不再与脚本争抢手机 CPU 和 WiFi ADB 链路

**🐛 关键修复：**
- 🧾 **"中途超时"假象** — 重跑任务时清空上一轮日志与 `finished_at`，并写入
  `[系统] 第 N 次执行（上次：…）`；不再出现超时标记留在新一轮日志中间，
  或 `finished_at` 早于 `started_at` 的错乱
- 🖼️ **截图控制应答被当成画面帧** — `{"type":"screencast","status":"started"}` 不再写入画面槽，
  消除 `base64 undefined` 破图
- 🐢 **无人观看时 screencap 仍满载** — 自动任务在无人观看时也会起流且永不停止，
  实测占用率 100%，是脚本变慢的主要外因

**🔌 部署：**
- 新增环境变量 `TASK_TIMEOUT_SECONDS` / `TASK_IDLE_TIMEOUT_SECONDS` /
  `SCREENCAST_FPS` / `SCREENCAST_FPS_DURING_TASK`（compose 内已加注释示例）
- 测试增至后端 98 / 前端 201，全部通过

</details>

<details>
<summary><strong>v0.4.2 (2026-10-19)</strong> — 🔄 版本管理页：更新进度可见 + GitHub 仓库地址可配置</summary>

**✨ 新功能：**
- 🖥️ **版本管理页 `/updates`** — 环境/版本信息、GitHub 仓库地址与跟踪分支配置、待更新提交列表
- 📊 **实时更新进度** — 更新任务拆成「检查仓库 → 拉取引用 → 比对差异 → 合并更新 → 校验」五阶段，
  展示进度条、阶段、耗时与逐行日志；任务在后端进程内运行，**刷新页面可继续接上**
- 🧾 **失败可见、可重试** — fetch / 本地修改 / 合并失败等原因原样展示，顶部横幅不再"一闪而过"
- 🧹 **重新克隆** — 旧目录改名备份（`<路径>.bak-<时间戳>`，不删除）后重新 clone，处理历史分叉/切换仓库

**🐛 关键修复：**
- 🪟 **Docker Desktop（Windows 挂载）下更新总是失败** — bind mount 把所有文件暴露为 `0777`，
  git 认为每个脚本都被修改过，`git pull` 拒绝执行。所有 git 命令现在带
  `-c core.fileMode=false`，并在启动/克隆后写入仓库配置
- 🐛 **点击「立即更新」后横幅立即消失、错误被静默吞掉** — 修复 pull 返回值覆盖 `updateInfo`
  的状态污染；更新结果与错误现在会持续展示
- 🌐 **fetch 失败不再伪装成"已是最新"** — 检查结果新增 `fetch_ok` / `warning` 字段

**🔌 API / 部署：**
- 新增 `GET /api/update/status`、`GET/PUT /api/update/settings`、`GET /api/update/progress`；
  `POST /api/update/pull` 改为异步任务（`202`），新增 `POST /api/update/reclone`
- 仓库地址/分支配置持久化到 `UPDATE_SETTINGS_FILE`（Docker 为 `/app/data/update_settings.json`）
- 🔐 ADB 身份持久卷（`adb-identity:/home/app/.android`），重建容器不丢 adb 密钥
- 测试增至后端 94 / 前端 200，全部通过

</details>

<details>
<summary><strong>v0.4.1 (2026-10-04)</strong> — 🐳 Docker WS token 配对 + 局域网网段优先</summary>

- 🔐 WS token 构建期注入，前后端默认配对（避免实时画面/日志静默失效）
- 🌐 `LAN_SUBNET_OVERRIDE` 优先于自动探测，Docker 部署可指定宿主机真实网段
- 🐳 Docker Compose 改为直接拉取 GHCR 镜像（`latest`）

</details>

<details>
<summary><strong>v0.4.0 (2026-10-02)</strong> — 🔀 前端并入 monorepo + 新电脑一键可跑</summary>

- 📦 **前端源码并入仓库内 `frontend/`**，废弃 submodule（原 `sync-frontend-submodule` 工作流删除，CI/Docker 改用仓库内路径）
- 🏃 **一键脚本**：`setup.bat`（环境初始化：uv → Python 3.12 + 依赖 → 前端构建）/ `start.bat`（启动 + 自动开浏览器）/ `dev.bat`（后端 reload + 前端 vite dev 并行）
- 🐍 **Python 钉 3.12**（`.python-version` + `requires-python`）：任务脚本依赖的 torch/easyocr 二进制 wheel 不支持 3.13+，根治"新电脑跑不起来"
- 🧱 **脚本依赖收入 coin11tb 依赖组**（uv 默认安装）：按上游 coin11-tb 钉版对齐，torch 走 PyTorch CPU 源（2.14.1+cpu），常规依赖走清华镜像
- 📄 requirements*.txt 全部改为 `uv export` 生成（pyproject 单一来源）
- 🖥️ **生产单端口 8000**：uvicorn 托管 `frontend-dist/`（vite `outDir` 直产仓库根），Docker 构建还原完整 `npm run build`（含 vue-tsc）
- 🔧 CI 前端 job 还原完整检查链（lint → typecheck → build → test，vue-tsc 已全绿）

</details>

</details>

<details>
<summary><strong>0.3.x — 稳定性与安全加固</strong></summary>

<details>
<summary><strong>v0.3.1 (2026-08-26)</strong> — 🚀 远程连接/ADB 配对输入优化 + 死代码清理</summary>

**✨ 新功能：**
- 🌐 **网段自动预填** — 新增 `GET /api/devices/network-info`，自动探测本机局域网网段并预填到连接/配对输入框；`LAN_SUBNET_OVERRIDE` 可兜底多网卡/探测失败场景
- 🔌 **远程连接输入优化** — 只需输入 IP 最后一段 + 端口（默认 `5555`），前端自动拼成完整地址；直接粘贴完整 `IP:Port` 同样兼容
- 📟 **ADB 配对弹窗优化** — 输入项改为主机末段（网段已预填）+ 配对端口 + 6 位配对码；表单缺字段时红字提示具体原因

**🧹 精简与清理：**
- ♻️ 移除手机扫码二维码配对（前端入口已移除，后端 `pair-qr` API 一并删除，`qrcode` 依赖移除）
- 🗑️ 删除死代码 `state_store.py` 及其测试（生产零引用）

</details>

<details>
<summary><strong>v0.3.0 (2026-08-25)</strong> — 🛠️ 稳定性与安全加固：修复任务停止、孤儿进程、批量截图错发等核心缺陷；测试从 1 个增至 46 个</summary>

**🐛 关键修复：**
- ⏹️ **停止队列真正生效** — 此前取消信号被吞掉，点「停止」后队列仍会继续启动下一个脚本；现在取消会正确终止整个队列
- 💀 **不再遗留孤儿进程** — 此前仅取消了 asyncio 包装任务，`subprocess` 启动的脚本仍在真机上继续操作 App；现在按进程树终止（Windows `taskkill /F /T`、POSIX `killpg`）
- 📸 **批量启动的截图不再错发** — 闭包晚绑定使所有设备的画面都推给最后一台设备，改用 `functools.partial` 绑定
- 🔁 **设备重连后自动任务可再次触发** — 去重集合此前只增不减，掉线重连必须重启后端；现在按连续缺席轮次清理（含 ADB 抖动宽限）
- 🔗 **SPA 深链接刷新不再 404** — 直接访问或刷新 `/tasks`、`/settings`、`/device/xxx` 现在正常返回页面；未命中的 `/api`、`/ws` 路径仍保持 404 JSON
- 🐳 **Docker 镜像可真正执行任务** — 此前未安装 coin11-tb 脚本依赖，容器内所有脚本在 import 阶段即失败
- ⏱️ **任务超时保护** — 挂死的脚本不再永久阻塞设备队列（默认 30 分钟，超时后继续执行下一个任务）
- 🧠 **日志内存上限** — 任务日志改为 `deque(maxlen=2000)`，长跑任务不再无限增长
- 📡 **广播不再被慢客户端阻塞** — WebSocket 推送改为并发发送
- 🔍 **修正设备解析** — 无详细信息的在线设备此前会被正则静默丢弃

**🔒 安全增强：**
- 🔑 **可选 API 鉴权** — 设置 `API_AUTH_TOKEN` 后所有 `/api/*` 需携带 `Authorization: Bearer` 或 `X-API-Token`；`/api/health` 始终豁免。**未设置时行为完全不变**（向后兼容本地单用户场景）
- 🌐 **CORS 合法性** — `CORS_ORIGINS` 含 `"*"` 时自动关闭 `allow_credentials`（该组合被浏览器禁止），并收敛 methods/headers
- 🛡️ **WebSocket 鉴权收紧** — 移除端点上的弱默认 token，缺失 token 即拒绝（close code 4001）
- ⚠️ **暴露风险告警** — 非回环监听且未设置 `API_AUTH_TOKEN` 时启动告警

**✨ 工程质量：**
- 🧪 测试从 **1 → 46 个**，新增 7 个测试文件，覆盖任务引擎、设备解析、自动任务、鉴权、SPA 托管
- 🤖 新增 CI 工作流（`ci.yml`）：后端 pytest + 前端 vitest + ruff/mypy 基线；发布镜像前先过测试闸门
- 📋 统一日志体系（`app/core/logging_config.py`），替换散落各处的 `print`
- 🗑️ 清理死代码：删除无任何引用的 `app/models/`、`app/schemas/task.py`、`task_state.json`
- 🔀 抽出 `git_ops.py` 消除 `repo_manager` / `version_manager` 的重复 git 逻辑，并支持 `master` / `main` 分支自动探测
- 📦 依赖收敛：移除 5 个未使用依赖，拆分 `requirements-dev.txt`（测试依赖不再进入生产镜像）
- 🐋 Docker：非 root 运行、HEALTHCHECK、数据卷持久化、移除危险的 `CORS_ORIGINS=["*"]` 默认值
- 📄 新增 `.env.example` 配置模板

**⚠️ 已知问题（需前端仓库配合修复）：**
- 前端硬编码了 WS token，若 `.env` 中 `WS_AUTH_TOKEN` 被改为其它值，实时画面与日志会**静默失效**（详见「配置说明」）
- 前端将截图与日志混存于同一 2000 条缓冲区，2 FPS 截图约 16 分钟后会把日志挤出
- 前端 WebSocket 重连 5 次耗尽后不会自愈，需刷新页面

</details>

</details>

<details>
<summary><strong>0.2.x — 自动任务 + ADB 无线配对</strong></summary>

<details>
<summary><strong>v0.2.1 (2026-08-14)</strong> — 🐛 修复：设备自动任务不再依赖打开网页，后端启动即自动工作</summary>

**修复：**
- 🤖 **后台设备监视** — 新增 `AutoTaskWatcher` 后台循环，后端启动后每 5 秒自动扫描 ADB 设备，新设备上线自动入队并启动已配置的自动任务，**无需打开网页 / 前端轮询**
- 🧪 新增无头启动回归测试（`tests/integration/test_headless_auto_task.py`），防止自动任务重新退回"必须开网页才执行"

**增强：**
- 🗂️ 自动任务触发逻辑抽离为独立服务 `app/services/auto_task_runner.py`，HTTP 触发与后台触发共用同一去重逻辑

</details>

<details>
<summary><strong>v0.2.0 (2026-07-23)</strong> — 🎉 添加设备连接自动运行任务 + ADB 无线配对</summary>

**新功能：**
- 🤖 **设备连接自动运行任务** — 设置页面配置脚本列表，设备上线时自动入队并启动
- 📟 **ADB 无线配对** — 支持 Android 11+ `adb pair`，仪表盘新增配对弹窗
- ⊞ **批量任务操作** — 批量分配、批量启动、批量暂停
- ⚙️ **设置页面** — 侧边栏新增设置页，支持多选自动运行脚本

**增强：**
- 🐳 Docker 多阶段构建，支持 GitHub Actions 自动推送
- 🏃 一键启动脚本（`start-coin11.bat` / `start-coin11.ps1`，v0.4.0 起改为 `setup.bat` / `start.bat` / `dev.bat`）
- 📝 前端子模块化，`git clone --recursive` 一次拉取全部代码（v0.4.0 起前端并入 monorepo `frontend/`，普通 clone 即可）

</details>

</details>

<details>
<summary><strong>0.1.x — 初始版本</strong></summary>

<details>
<summary><strong>v0.1.0 (2026-07-21)</strong> — 🎬 初始版本</summary>

- 基础设备管理（列表/连接/断开/详情）
- 任务队列编排（入队/出队/拖拽重排/启动/停止）
- WebSocket 实时日志 & 截图流
- coin11-tb 仓库自动拉取与版本更新
- 前端 Vue 3 + Pinia + Vite

</details>

</details>

---

## 🏗️ 项目结构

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
│   │   ├── websocket_manager.py# WS 连接池（并发广播）
│   │   ├── auto_task_settings.py
│   │   ├── git_ops.py          # git 操作共享层
│   │   ├── repo_manager.py
│   │   └── version_manager.py
│   └── schemas/device.py       # Pydantic 模型
├── coin11_tb/                  # coin11-tb 脚本仓库（运行时自动 clone）
├── frontend/                   # 前端源码（monorepo，本仓库内）
├── demo/                       # 演示站（GitHub Pages 静态版 mock + 可选的 FastAPI 版）
├── frontend-dist/              # 前端构建产物（scripts/setup.bat、start.bat 自动构建，已 gitignore）
├── tests/
│   ├── unit/                   # 单元测试（后端）
│   └── integration/
├── .github/workflows/
│   └── docker-build.yml        # 测试闸门 + 镜像构建与推送（tag v* 触发）
├── .env.example
├── requirements.txt            # 运行时依赖（uv export 生成：仅后端依赖）
├── requirements-dev.txt        # 测试/lint 依赖（uv export 生成）
├── requirements-coin11tb-docker.txt  # 任务脚本依赖（uv export 生成：coin11tb 组，torch 除外）
├── requirements-torch-cpu.txt        # torch/torchvision CPU 钉版（构建期与运行时共用）
├── Dockerfile
├── docker-compose.yml
└── scripts/                    # Windows 本地启动脚本（.bat 为双击壳，逻辑在同名 .ps1）
    ├── setup.bat / .ps1        # 环境一键初始化（幂等）
    ├── start.bat / .ps1        # 一键启动（uvicorn 8000 + 自动打开浏览器）
    └── dev.bat / .ps1          # 开发模式（后端 reload + 前端 vite dev）
```

---

## ⚙️ 配置说明

复制 `.env.example` 为 `.env` 后按需修改：

```ini
HOST=0.0.0.0
PORT=8000
ADB_PATH=adb
CORS_ORIGINS=["http://localhost:6173","http://127.0.0.1:6173"]
COIN11_TB_REPO_URL=https://github.com/czl0325/coin11-tb.git

# 局域网网段覆盖值（可选）：自动探测失败或探测到非局域网网段时回退
# LAN_SUBNET_OVERRIDE=192.168.1

# WebSocket 鉴权令牌 —— ⚠️ 见下方警告，勿随意修改
WS_AUTH_TOKEN=coin11-control-token

# API 鉴权令牌（可选）：留空则 /api 完全开放（本地单用户场景）
# 设置后所有 /api/* 需携带 Authorization: Bearer *** 或 X-API-Token
# /api/health 始终豁免，供健康检查使用
API_AUTH_TOKEN=

# 日志级别：DEBUG / INFO / WARNING / ERROR
LOG_LEVEL=INFO
```

### ⚠️ 关于 `WS_AUTH_TOKEN`

前端令牌在**构建期**由 `frontend/.env.local` 的 `VITE_WS_TOKEN` 注入（`frontend/.env.example`
默认 `coin11-control-token`，与后端默认一致）。若两端令牌不一致，后端会拒绝前端的
WebSocket 连接（close code 4001），表现为 **实时设备画面一直「等待画面传输」、日志不刷新**
—— 页面上没有任何错误提示，只在浏览器 console 里有一行日志。

因此：
- **本地使用（`HOST=127.0.0.1`，仅回环监听）**：保持默认值即可
- **对外暴露**：修改 `WS_AUTH_TOKEN` 后，需在 `frontend/.env.local` 设置
  `VITE_WS_TOKEN=<新值>` 并重新构建前端（`cd frontend && npm run build`，或重跑 `scripts/setup.bat`），
  否则实时功能不可用

### 🔒 对外暴露时的建议

本平台可完整控制已连接的安卓设备（执行脚本、读取屏幕），请勿在无鉴权状态下暴露到公网：

| 项目 | 建议 |
|------|------|
| `HOST` | 尽量保持 `127.0.0.1`；需远程访问时置于反向代理之后 |
| `API_AUTH_TOKEN` | 非回环监听时**必须**设置为强随机值 |
| `WS_AUTH_TOKEN` | 改为强随机值，并同步前端 `VITE_WS_TOKEN` 后重新构建（见上节） |
| `CORS_ORIGINS` | 明确列出来源，不要用 `"*"` |

---

## 🤝 贡献

1. Fork 本仓库
2. 创建特性分支（`git checkout -b feat/xxx`）
3. 提交改动（`git commit -m "feat: xxx"`）
4. 推送到分支（`git push origin feat/xxx`）
5. 提交 Pull Request

---

## 📄 许可证

本项目基于 **MIT** 许可证开源。
