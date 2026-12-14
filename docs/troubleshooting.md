# 问题排查

按报错信息或现象查找。涉及部署步骤的见 [Docker 部署](deployment.md)。

## 手机没有自动出现？

自动发现要同时满足「host 网络」+「镜像内 adb 支持 mDNS」，逐条排查：

1. `docker exec coin11-control adb mdns check` 应输出 `mdns daemon version [adb discovery ...]`。
   输出为空说明镜像里的 adb 被裁掉了 mDNS 后端（旧镜像用的是 Debian 编译的 adb），需要重建镜像。
2. `docker exec coin11-control adb mdns services` 不是即时返回，实测约 8 秒后才列出设备，别只跑一次就下结论。
3. 手机需 Android 11+ 且与 NAS 在同一 VLAN（访客网络、AP 隔离会挡掉组播）。
4. ARM 架构 NAS 用不了自动发现：镜像会回退到 Debian adb（无 mDNS 后端），只能手输 IP 连接，
   详见 [Docker 部署 → 方式一](deployment.md#方式一nas--linux) 末尾。

## `PermissionError: '/root/.EasyOCR/model'`（仅 v0.5.2 之前的老镜像）

> 该错误源于 easyocr；脚本已改用 ddddocr 并移除 easyocr + torch，新镜像不再出现此问题。
> 下面仅对仍在使用老镜像（≤ v0.5.1）的部署有意义。

任务日志里出现 `import utils` 直接失败、堆栈指向 `easyocr.Reader` 与 `/root/.EasyOCR`，
说明进程是以非 root 身份跑的（0.4.4 起入口脚本会降权到 `app`），但 `HOME` 还指向 root 的家目录。

v0.5.2 已在入口脚本里修好。**老镜像临时绕过**：在 compose 的 `environment` 里加两行，然后 `up -d`：

```yaml
      - HOME=/home/app
      - EASYOCR_MODULE_PATH=/app/data/easyocr
```

`/app/data` 是持久卷，模型放这里还能避免每次重建容器都重新下载（约 100MB，jaided.ai 很慢）。

## `protocol fault (couldn't read status length): Success`（ADB 配对失败）

几乎都是 `adb-identity` 卷权限问题：卷被创建成 `root:root`，容器内 `app(10001)` 写不了，
`adbkey` 生成失败，配对在协议握手前就断开（`Success` 只是 TCP 连上了，不是配对成功）。
与 ADB 版本、容器网络无关。

镜像已预建 `/home/app/.android` 并由入口脚本在启动时修正旧卷属主，正常无需处理；
若历史卷仍是 root，手动修一次：

```bash
docker run --rm -v coin11-control_adb-identity:/v alpine chown -R 10001:10001 /v
docker compose restart
```

> Windows 版没有 `adb-identity` 卷（直接只读挂载宿主机 `.android`），不会遇到这个问题。

## 访问 GitHub / GHCR 超时

在 compose 的 `environment` 里加 `HTTP_PROXY` / `HTTPS_PROXY`，并务必让 `NO_PROXY` 排除
`localhost` 与内网网段，否则容器访问局域网手机会被代理劫持，ADB 连接直接失败
（样例见 `docker-compose.yml` 注释）。

网页「设置」页的代理 / GitHub 加速是运行时设置，改完立即生效，不用重建镜像 —— 见
[Docker 部署 → 运行期网络设置](deployment.md#运行期网络设置网页设置页)。

## 实时画面一直「等待画面传输」、日志不刷新

前端令牌与后端 `WS_AUTH_TOKEN` 不一致时，后端会拒绝 WebSocket 连接（close code 4001），
但页面上没有任何错误提示，只在浏览器 console 里有一行日志。

前端令牌在**构建期**由 `frontend/.env.local` 的 `VITE_WS_TOKEN` 注入
（`frontend/.env.example` 默认 `coin11-control-token`，与后端默认一致）。

- **本地使用**（`HOST=127.0.0.1`，仅回环监听）：保持默认值即可
- **对外暴露**：修改 `WS_AUTH_TOKEN` 后，需在 `frontend/.env.local` 设置
  `VITE_WS_TOKEN=<新值>` 并重新构建前端（`cd frontend && npm run build`，或重跑 `scripts/setup.bat`），
  否则实时功能不可用

## Docker Desktop（Windows）下脚本更新总是失败

bind mount 把文件暴露为 `0777`，git 认为每个脚本都被修改过，`git pull` 拒绝执行。

v0.4.2 起所有 git 命令都带 `-c core.fileMode=false`，并在启动 / 克隆后写入仓库配置。
若使用旧镜像，升级到新版本即可。

## 新电脑跑不起来 / 任务脚本 import 失败

Python 钉在 3.12（任务脚本依赖的 torch/easyocr 等二进制 wheel 不支持 3.13+，这是"新电脑跑不起来"的头号原因）；
常规依赖走清华镜像，torch/torchvision 走 PyTorch 官方 CPU 源（+cpu 构建，避免数 GB 的 CUDA 轮子）。
推荐用 `scripts/setup.bat` 一键初始化（uv 自动安装 CPython 3.12）。

## 依赖安装很慢或卡住

镜像默认预装脚本依赖，正常不会出现这个问题。按需安装的精简镜像（ `--build-arg WITH_SCRIPT_DEPS=0` ）
首次任务需下载约 1.5 GB wheel，国内实测约 18 分钟。可通过 `/etc/pip.conf` 或
`RUNTIME_DEPS_PIP_INDEX_URL` 换源，具体见 [Docker 部署 → pip 加速](deployment.md#pip-加速)。
