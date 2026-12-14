# Docker 部署

项目使用**多阶段构建**，前端编译后与后端打包成单一镜像。仓库提供两份 compose，按宿主机选一份：

| 宿主机 | 文件 | 设备接入方式 |
|--------|------|--------------|
| NAS / Linux | `docker-compose.yml` | 容器内直连。bridge 下需手输 IP；host 网络可自动发现 |
| Windows + Docker Desktop | `docker-compose.windows.yml` | 复用宿主机的 adb server，发现与重连交给 Windows |

> ⚠️ Docker 不支持 USB 设备透传，请使用 Wi-Fi ADB。

> 🧩 **架构支持**：镜像按 **x86_64（amd64）** 设计 —— Google 只为该架构发布 Linux 版
> platform-tools，其中的 adb 带 mDNS 后端，才能自动发现并重连无线调试设备。
> **ARM NAS（aarch64）会自动回退到 Debian 的 adb，该二进制裁掉了 mDNS 后端**，
> 因此 ARM 机器上「自动发现」不可用，只能手输 IP 连接（见下文）。

## 方式一：NAS / Linux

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

## 方式二：Windows + Docker Desktop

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

## 升级与常规操作

```bash
# 升级到新版本
docker compose pull && docker compose up -d

# 不用 compose 时直接 docker run
docker run -d --name coin11-control -p 8000:8000 -v coin11-data:/app/data \
  docker.io/hurttttr/coin11-control:latest
```

离线 / 纯内网机器：直接用默认镜像（已预装依赖）`docker save` 带走即可：

```bash
docker save hurttttr/coin11-control:latest | gzip > coin11.tar.gz
# 拷到离线机器
docker load -i coin11.tar.gz
```

## 脚本依赖：预装 vs 按需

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

> 升级镜像后若需求文件内容变了（依赖版本调整），首次任务会自动重装到干净目录；
> 依赖本身（`/app/data/py-deps`）在持久卷里，不会因为 `docker compose pull` 丢失。
>
> 上游仓库若自带新增依赖，把它的 requirements 文件加进 `RUNTIME_DEPS_EXTRA_REQUIREMENTS`
> （逗号分隔，相对项目根目录或绝对路径，如 `coin11_tb/requirements.txt`）即可自动一并安装，
> 无需重建镜像。

> 脚本的 OCR 统一用 ddddocr（ONNXRuntime），已移除 easyocr + torch：此前 `import utils`
> 会在模块加载时常驻 torch 模型（约 540 MB 内存 / 56 线程），现在改为懒加载，且镜像不再
> 需要体积巨大的 torch CPU 轮子。

## pip 加速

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

## 运行期网络设置（网页「设置」页）

代理、GitHub 加速、pip 加速都是**运行时设置**——换宽带、换 NAS、临时开代理都不用重建镜像。
三项都落在 `network_settings.json`（Docker 下在 `/app/data` 持久卷内），保存即生效：

| 设置 | 作用范围 | 说明 |
|---|---|---|
| HTTP / SOCKS 代理 | git、pip 子进程 | 同时下发 `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`（大小写两套：git 读小写、Python 读大写） |
| GitHub 加速 | 脚本仓库 clone / pull + 系统信息版本检查 | 前缀式镜像：`https://gh-proxy.com/` + 原始地址。开启后自动改写仓库 `origin`，版本检查也走同一前缀 |
| pip 加速 | 按需安装脚本依赖 | 开 = 用镜像源（可自定义，留空跟随 `/etc/pip.conf`）；关 = 强制官方 PyPI |

GitHub 与 pip 两栏都预置了常见镜像，点预设会**填入地址并同时测一次延迟**；「全部测速」可横向对比。
输入框始终可改成自己的地址，用「测自定义」验证即可，不需要先保存。延迟只是当前网络的一次探测，
不代表大文件下载速度。

「测试连通性」测的是当前已保存配置：GitHub 走 `git ls-remote`，pip 直接探索引页。测候选地址的 API：

```bash
curl http://127.0.0.1:8000/api/network              # 读取设置 + 预设 + 当前生效值
curl -X POST http://127.0.0.1:8000/api/network/test \
  -H 'Content-Type: application/json' -d '{"target":"github","url":"https://gh-proxy.com/"}'
curl -X POST http://127.0.0.1:8000/api/network/test \
  -H 'Content-Type: application/json' -d '{"target":"pip","url":"https://mirrors.aliyun.com/pypi/simple/"}'
```

> 改 GitHub 加速会改写仓库 `origin`（不是只影响下一次 pull）。如果用的是 ssh 地址
> （`git@github.com:...`），前缀式镜像不支持，会被原样保留。

## 两类版本提示（页面顶部横幅）

两者独立检查、可以同时出现，升级方式完全不同：

| 提示 | 检查对象 | 能做什么 |
|---|---|---|
| **平台镜像有新版本** | 本项目镜像的 tag（默认 `hurttttr/coin11-control`） | 页面**不能**自升级；横幅给「复制升级命令」：`docker compose pull && docker compose up -d` |
| **新版本可用**（脚本仓库） | coin11-tb 仓库的提交 | 页面里可直接「立即更新」（见「脚本仓库」页） |

镜像版本的判定：开启 GitHub 加速时先读 GitHub tag API（`api.github.com`，套用页面配置的前缀），
失败或未开启时回退 Docker Hub / GHCR registry API（匿名可读公开包）；只比较 `x.y.z` 形式
（`0.5`、`latest`、commit sha 不参与），取最大值与当前 `app_version()` 比较。
系统信息里会显示本次实际请求的地址，方便确认加速是否生效。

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

## 数据持久化

两份 compose 都挂载 `./coin11-data:/app/data`（任务脚本与自动任务配置，便于直接查看/备份）。NAS 版另有命名卷 `adb-identity:/home/app/.android` 存 ADB 密钥；Windows 版改为只读挂载宿主机的 `.android` 目录，与 Windows 共用同一套密钥，因此不需要该卷（脚本依赖改挂命名卷 `deps-data:/app/py-deps`，避开 Windows bind mount 上装数万个小文件极慢的问题）。重建容器都不会丢失。

遇到连接 / 权限类问题，见 [问题排查](troubleshooting.md)。
