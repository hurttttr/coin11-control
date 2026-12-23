# 更新日志

记录本项目的所有版本变更，按时间倒序排列。

镜像 tag 见 [Docker Hub](https://hub.docker.com/r/hurttttr/coin11-control/tags)，
自动生成的发行版见 [GitHub Releases](https://github.com/hurttttr/coin11-control/releases)。

---

## [v0.6.9] - 2026-12-23

- 修复脚本仓库与镜像兼容性检测的误报：`script_requires_torch()` 改用 AST 静态分析，忽略注释、docstring、`TYPE_CHECKING` 及 `try/except ImportError` 可选导入。切换至已移除 torch 的仓库（如 `hurttttr/coin11-tb`）后不再误弹「任务脚本与当前镜像不兼容」横幅。
- 「脚本仓库」页新增定时自动同步开关与同步间隔配置（默认关闭；有设备任务执行或工作区脏时自动跳过），仅快进合并；不兼容横幅支持按「平台版本 + 仓库地址 + 提交」持久化静音，推荐仓库地址改为后端返回。
- 改进更新检查网络稳定性：`check_update` 执行 `git fetch --no-tags` 并将超时从 30s 放宽至 60s，超时时提示开启 GitHub 加速或代理；所有 `git` 子进程禁止终端交互提示（`GIT_TERMINAL_PROMPT=0` / `stdin=DEVNULL`）。
- 「设置 → 网络与加速」预设卡片仅在对应开关启用时高亮选中状态，避免关闭加速时误以为已生效。

**升级提示**　Docker 用户请保留原数据卷，运行 `docker compose pull` 和 `docker compose up -d`。源码用户请更新代码后运行 `uv sync --locked`，在 `frontend` 目录运行 `npm ci` 和 `npm run build`，然后重启服务。无需迁移配置文件。

## [v0.6.8] - 2026-12-18

- 修复运行环境的依赖安全问题。Pillow 升至 13.0.0，certifi 升至 2026.11.20，AnyIO 升至 4.14.2，并更新 pydantic-settings。
- 更新 Vue、DOMPurify、Vite、Happy DOM 和 cross-spawn。升级到 Vitest 4，移除对旧版 Tinypool 的间接依赖。
- Docker 预构建新增依赖一致性检查和离线 OCR 测试，验证 PNG、JPEG 图片识别。

**升级提示**　Docker 用户请保留原数据卷，运行 `docker compose pull` 和 `docker compose up -d`。源码用户请更新代码后运行 `uv sync --locked`，在 `frontend` 目录运行 `npm ci` 和 `npm run build`，然后重启服务。无需迁移配置或每日完成记录。

## [v0.6.7] - 2026-12-18

- 修复无线调试更换 IP 或端口后，同一台手机当天已完成的脚本被重复分配的问题。完成记录按手机和脚本保存，后端重启后仍生效，次日重连可重新分配。
- 重连时复用队列中等待、执行中或失败的同名任务，避免重试时重复入队。手动执行不受每日限制。

**升级提示**　继续保留原有数据目录或 Docker 数据卷。无线调试优先使用手机序列号，无法读取时按完整 ADB 地址识别。升级前按地址保存的记录仍可在原地址生效。日期以运行后端的系统或容器为准。

## [v0.6.6] - 2026-12-17

- 仪表盘支持设备搜索、分组和状态筛选，更新移动端布局和明暗主题。
- 新增脚本工作台，可查看淘金币和芭芭农场的执行流程、捕获控件并编辑规则。同步更新[在线演示](https://hurttttr.github.io/coin11-control/)和 README 截图。
- 任务概览通过 WebSocket 实时更新，断线时自动轮询。最近 500 条执行摘要可用于查看成功率和耗时。
- 修复停止队列时子进程启动与取消的竞态，改进重连退避和日志、截图清理。
- 统一版本号来源，发布前自动运行 Windows、Linux 后端检查和前端测试、构建。

**升级提示**　运行数据默认集中在 `data/`，首次启动会导入旧路径的文件，保留已有目标文件。Docker 用户请继续挂载原有数据卷到 `/app/data`。自定义路径仍按环境变量生效。

## [v0.6.5] - 2026-12-15

> 🔧 修复 0.6.3 移除 easyocr 后依赖探测误报（缺 skimage / scipy）

### 🐛 修复

- 🧹 **依赖探测清单移除 `skimage` / `scipy`** — 0.6.3 移除 easyocr 时，这两个作为其传递依赖
  的包已同步从依赖树与镜像中删除，但 `runtime_deps.PROBE_MODULES` 仍保留探测它们：
  每次执行任务前都会误报「缺少 2 个模块」，进而触发整个 `requirements-coin11tb-docker.txt`
  的 pip 全量安装（含 76 MB 的 ddddocr）；网络稍差就卡在下载、任务无法启动。
  任务脚本本身并不直接使用这两个包，移除探测即可恢复「镜像已内置」判定。

## [v0.6.4] - 2026-12-14

> 🚨 脚本仓库与镜像不兼容时给出明确提示

### ✨ 新增提示

- 🚨 **脚本仓库不兼容横幅** — 0.6.3 移除了 torch，但上游 `czl0325/coin11-tb` 的 `utils.py`
  仍依赖它；这种组合下所有任务都会在 import 阶段失败，而页面此前毫无提示。
  现在 `GET /api/update/status` 会返回 `script_requires_torch` / `script_incompatible`，
  页面顶部弹出红色横幅，说明原因并引导切换到「无 torch」的脚本仓库后重新克隆。
- 该横幅优先级高于「有新版本」，不叠加显示；关闭后仅本次会话生效——问题没修好之前
  下次打开仍会提醒。

### 📚 文档

- README 新增「0.6.3 起：脚本仓库必须是『无 torch』版本」，写明原因与两种切换方式
  （页面改地址后重新克隆 / compose 指定 `COIN11_TB_REPO_URL`）。

### 🔧 实现

- 兼容性判断纯静态读取脚本仓库的 `utils.py`（命中 `import torch` / `easyocr.Reader` 即为旧版），
  不 import 任何重型模块；同时检查当前环境是否真的有 torch，避免老镜像误报。

## [v0.6.3] - 2026-12-14

> 🧹 移除 torch/easyocr：任务脚本内存与镜像大幅瘦身

### ⚡ 性能与体积

- 🧹 **OCR 改用 ddddocr，移除 easyocr + torch** — 此前 `utils.py` 在模块顶层构造
  `easyocr.Reader`，任何脚本 `import utils` 都会常驻加载 torch 模型（实测约 540 MB / 56 线程）。
  现在改为 ddddocr（ONNXRuntime）懒加载，不调用 OCR 的脚本零成本；`easy_ocr` /
  `find_text_by_easyocr` 保留原函数名，调用方无需改动。
- 📦 **依赖树瘦身** — `uv.lock` 移除 21 个包（torch、torchvision、scipy、scikit-image 等），
  镜像不再需要数 GB 的 torch CPU 轮子。

### 🐳 Docker

- 构建流程简化：不再分两步从 `download.pytorch.org` 安装 torch/torchvision，也不再剥离
  `torch/test` 与 `torch/include`（约 150 MB）。
- 精简镜像（`--build-arg WITH_SCRIPT_DEPS=0`）的首次按需安装体积同步下降。

### 📚 文档

- 移除 `RUNTIME_DEPS_TORCH_INDEX_URL` 配置项与相关说明。

> ⚠️ 脚本侧改动在 `hurttttr/coin11-tb` 仓库（`utils.py` 去掉 easyocr + 自动同步 workflow）。
> 若脚本仓库仍指向上游 `czl0325/coin11-tb`，`import utils` 依然会加载 torch，
> 需要把仓库地址切到 fork 才能拿到瘦身效果。

## [v0.6.2] - 2026-12-07

> ⏭ 自动任务当日去重 · 网络加速与版本检查可达性

### ✨ 新功能

- ⏭ **自动任务当日完成去重** — 脚本今日成功执行后，设备断开重连、甚至后端重启都不会再次自动分配同一个任务；
  未完成的脚本照常入队，跨天自动恢复。记录按「设备 + 脚本」落盘到 `/app/data/auto_task_history.json`
  （可用 `AUTO_TASK_HISTORY_FILE` 覆盖），失败 / 超时 / 手动停止的任务不算完成。
- 🌐 **网络加速预设 + 一键测速** — 设置页新增 GitHub 与 pip 常用镜像预设，点击即可填入并测延迟，
  也保留自定义地址；支持一次测完全部候选。
- ⚡ **平台版本检查走 GitHub 加速** — 开启加速后优先读取 GitHub tag API，失败再回退 registry，
  解决 `<urlopen error timed out>`；系统信息页会显示本次检查的实际来源。

### 🐳 Docker

- 镜像 tag 清理：默认分支构建只产出 `latest`，预检探针固定为 `ci-preflight` 覆盖推送，
  不再堆积 `master` / commit sha 等中间 tag；Docker Hub Overview 改为从 README 同步。

### 📚 文档

- README 拆分：历史版本说明迁到 `CHANGELOG.md`，部署 / 排障 / 配置说明迁到 `docs/`；
  README 保留门面与快速开始。今后打 tag 会自动用 CHANGELOG 中对应段落作为 GitHub Release 说明。

## [v0.6.1] - 2026-12-06

> 🐳 平台镜像托管迁移到 Docker Hub

### 🐳 Docker

- 平台镜像从 GHCR 迁移到 **Docker Hub**（`hurttttr/coin11-control`），`docker-compose.yml` / README 里的镜像地址同步更新。
- 默认分支构建现在也会发布 `latest` tag，`docker compose pull` 直接可用；版本检查同时兼容 Docker Hub 与 GHCR registry API。

### 🐛 修复

- 依赖安装的失败冷却哨兵在刚启动的 CI runner 上会把首次安装误判为「冷却期内刚失败过」，导致打包闸门偶发失败。
- 推送前预检改用 Docker Hub 官方 token 交换流程；探针 tag 固定为 `ci-preflight` 并每次覆盖推送，不再按 commit 生成新 tag、不再累积（也不需要 PAT 的 Delete 权限）。
- 推后 tag 校验改为逐个检查 `metadata-action` 输出的全部 tag（此前只检查了第一个）。

## [v0.6.0] - 2026-12-05

> 🎛 设置页重构：代理 / GitHub 加速 / pip 加速，平台镜像新版提示

### ✨ 新功能

- 🎛 **「设置」页重构** — 原来「版本管理」一页同时承载"脚本仓库版本"和"平台自身信息"，主题混在一起。
  现在拆为：**脚本仓库**（仓库来源 / 版本对比 / 更新 / 重新克隆）与 **设置**（网络与加速 + 自动任务 + 系统信息）。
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

### 🐳 Docker

- **脚本依赖默认预装进镜像**（654 MB 拉取 / 2.58 GB 解压）。实测对比：预装 = 一次压缩层拉取 +
  首任务零等待；按需 = 141 MB 镜像 + 首任务下载 1.5 GB **未压缩 wheel**（约 18 分钟，且要求
  宿主机能访问 PyPI）。只做设备管理时可 `--build-arg WITH_SCRIPT_DEPS=0` 构建精简镜像（141 MB）。
- **pip 加速写进镜像** `/etc/pip.conf`（镜像源 + timeout 30 / retries 5），构建期、运行期按需
  安装、手工 `docker exec pip` 全部生效；重型依赖层加 BuildKit 缓存挂载，改其它内容重建不再
  重下 1.5 GB。
- **打包清理** — `tests/`、`demo/`、`docs/`、pytest 临时目录、以及任务运行时落在仓库根目录的
  `tb_*_coin11_launcher.py`（含宿主机绝对路径）不再进入镜像。

### 🐛 修复

- 预装镜像升级后，持久卷里过期的依赖指纹会触发一次无谓的 1.5 GB 重装，且卷里的旧依赖会通过
  `PYTHONPATH` 盖住镜像内新版 —— 现在区分"依赖来自镜像还是来自卷"，镜像够用时不注入、不重装。
- `opencv-python` 与 `opencv-python-headless` 被同时安装（两份 `.libs` 多占约 200 MB，且 cv2 实际
  加载哪一份取决于安装顺序）—— 统一钉 headless 版本。

## [v0.5.2] - 2026-12-05

> 🔧 修复降权运行导致的 /root 权限错误（任务脚本 import 阶段就失败）

### 🐛 关键修复

- 🔧 **任务脚本报 `PermissionError: '/root/.EasyOCR/model'`** — 0.4.4 起主进程由 `setpriv`
  降权到 `app(10001)`，但镜像的 `HOME` 仍是 `/root`（权限 700、属主 root）。easyocr 在
  `coin11_tb/utils.py` **import 期**就创建 `$HOME/.EasyOCR/model`，于是所有任务脚本连
  `import utils` 都过不去（连带 onnxruntime 的 telemetry 写入失败）。入口脚本现在显式
  `export HOME=/home/app`。
- 💾 **OCR 模型落到持久卷** — 未显式设置 `EASYOCR_MODULE_PATH` 时，入口脚本默认指向
  `/app/data/easyocr`，重建容器不再重新下载约 100MB 模型（`/app/data` 只读时自动退回
  `$HOME/.EasyOCR`）。

### 📖 文档

Docker 章节补充该报错的排查与临时绕过办法（老镜像可在 compose 里加
`HOME=/home/app`、`EASYOCR_MODULE_PATH=/app/data/easyocr` 两个环境变量）。

## [v0.5.1] - 2026-12-05

> 🔌 Docker 内无线调试自动发现（mDNS）

### 🐛 关键修复

- 🔌 **容器里手机不会自动出现（只能手输 IP）** — 旧镜像装的是 Debian 的
  `android-tools-adb`(34.0.5)，这个二进制在编译时就裁掉了 mDNS 后端：`adb mdns check`
  输出空行、二进制里连 `_adb-tls-connect._tcp` 字符串都不存在、`adb mdns services`
  永远返回空列表 —— 所以即使开了 `network_mode: host` 也换不来自动发现。现改为安装
  官方 platform-tools 的 adb（37.0.3），`adb mdns check` 输出
  `mdns daemon version [adb discovery 0.0.0]`，配对过的设备会被自动发现并重连。
- 🧩 **架构回退** — Google 只提供 x86_64 版 Linux platform-tools；`arm64` 构建时打印
  `[build] arm64 无官方 platform-tools，回退 Debian adb（无 mDNS 自动发现）` 并装回
  Debian adb，行为与旧版一致（无 mDNS，只能手输 IP）。**x86_64 NAS 是本版本的目标环境**。

### 📖 文档

- 🧩 **Docker 章节补架构支持说明** — 明确「x86_64 可自动发现 / ARM 不可用」及 ARM 的手动连接办法
- 🔍 **新增「手机没有自动出现？」四步排查** — `mdns check` → `mdns services`（实测约 8 秒后
  才有结果）→ VLAN / AP 隔离 → ARM 回退

## [v0.5.0] - 2026-12-02

> 🖥️ 设备详情页重排：小屏一屏可见 + 竖屏画面 + 日志占比

### ✨ 界面（对应 Issue #2）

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

### 🧹 工程整理

- 📁 **启动脚本收进 `scripts/`** — `setup` / `start` / `dev` 六个文件从仓库根移入 `scripts\`，
  根目录只留标准配置与 Docker 文件；`.bat` 双击壳逻辑不变，`.ps1` 自行推导仓库根目录
- 📖 **README 结构描述纠错** — 移除已删除的 `ci.yml` 条目、修正测试目录说明与脚本路径
- 🖼️ **README 增加界面预览与在线演示** — 首页放设备详情 / 仪表盘截图，并附 GitHub Pages
  演示地址（`demo/` 下为演示站源码：静态版用浏览器内 mock，另有 FastAPI 版）

## [v0.4.4] - 2026-12-01

> 🔌 Docker 下 ADB 配对修复（身份卷权限）

### 🐛 关键修复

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

### 🔌 部署

- `docker-compose.yml` 精简注释并按「基础配置 / ⚠️必改 / 可选」分段；
  `LAN_SUBNET_OVERRIDE` 改为默认启用（唯一必改项：换成自己的局域网网段）
- 出网代理（`HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`）单独成块、标注可选：
  `NO_PROXY` 必须排除内网网段，否则容器访问手机会被代理劫持，ADB 连接直接失败

### 📖 文档

- README 补充上述报错的成因、手工修复命令与代理配置注意事项

## [v0.4.3] - 2026-11-08

> ⏱️ 任务超时可控 + 截图流按需采集

### ✨ 新功能

- ⏱️ **任务限额可配置** — `TASK_TIMEOUT_SECONDS`（默认 3600s，`<=0` 不限）取代硬编码的 30 分钟总上限；
  新增 `TASK_IDLE_TIMEOUT_SECONDS`（默认 600s），连续无输出即判定卡死，专治脚本里
  `while True` 转死却既不报错也不打印的情况
- 🖼️ **截图流按需采集** — 只在有 WebSocket 观看者时才采集；页面切到后台自动停流；
  任务执行中自动降频（`SCREENCAST_FPS_DURING_TASK`），不再与脚本争抢手机 CPU 和 WiFi ADB 链路

### 🐛 关键修复

- 🧾 **"中途超时"假象** — 重跑任务时清空上一轮日志与 `finished_at`，并写入
  `[系统] 第 N 次执行（上次：…）`；不再出现超时标记留在新一轮日志中间，
  或 `finished_at` 早于 `started_at` 的错乱
- 🖼️ **截图控制应答被当成画面帧** — `{"type":"screencast","status":"started"}` 不再写入画面槽，
  消除 `base64 undefined` 破图
- 🐢 **无人观看时 screencap 仍满载** — 自动任务在无人观看时也会起流且永不停止，
  实测占用率 100%，是脚本变慢的主要外因

### 🔌 部署

- 新增环境变量 `TASK_TIMEOUT_SECONDS` / `TASK_IDLE_TIMEOUT_SECONDS` /
  `SCREENCAST_FPS` / `SCREENCAST_FPS_DURING_TASK`（compose 内已加注释示例）
- 测试增至后端 98 / 前端 201，全部通过

## [v0.4.2] - 2026-10-19

> 🔄 版本管理页：更新进度可见 + GitHub 仓库地址可配置

### ✨ 新功能

- 🖥️ **版本管理页 `/updates`** — 环境/版本信息、GitHub 仓库地址与跟踪分支配置、待更新提交列表
- 📊 **实时更新进度** — 更新任务拆成「检查仓库 → 拉取引用 → 比对差异 → 合并更新 → 校验」五阶段，
  展示进度条、阶段、耗时与逐行日志；任务在后端进程内运行，**刷新页面可继续接上**
- 🧾 **失败可见、可重试** — fetch / 本地修改 / 合并失败等原因原样展示，顶部横幅不再"一闪而过"
- 🧹 **重新克隆** — 旧目录改名备份（`<路径>.bak-<时间戳>`，不删除）后重新 clone，处理历史分叉/切换仓库

### 🐛 关键修复

- 🪟 **Docker Desktop（Windows 挂载）下更新总是失败** — bind mount 把所有文件暴露为 `0777`，
  git 认为每个脚本都被修改过，`git pull` 拒绝执行。所有 git 命令现在带
  `-c core.fileMode=false`，并在启动/克隆后写入仓库配置
- 🐛 **点击「立即更新」后横幅立即消失、错误被静默吞掉** — 修复 pull 返回值覆盖 `updateInfo`
  的状态污染；更新结果与错误现在会持续展示
- 🌐 **fetch 失败不再伪装成"已是最新"** — 检查结果新增 `fetch_ok` / `warning` 字段

### 🔌 API / 部署

- 新增 `GET /api/update/status`、`GET/PUT /api/update/settings`、`GET /api/update/progress`；
  `POST /api/update/pull` 改为异步任务（`202`），新增 `POST /api/update/reclone`
- 仓库地址/分支配置持久化到 `UPDATE_SETTINGS_FILE`（Docker 为 `/app/data/update_settings.json`）
- 🔐 ADB 身份持久卷（`adb-identity:/home/app/.android`），重建容器不丢 adb 密钥
- 测试增至后端 94 / 前端 200，全部通过

## [v0.4.1] - 2026-10-04

> 🐳 Docker WS token 配对 + 局域网网段优先

- 🔐 WS token 构建期注入，前后端默认配对（避免实时画面/日志静默失效）
- 🌐 `LAN_SUBNET_OVERRIDE` 优先于自动探测，Docker 部署可指定宿主机真实网段
- 🐳 Docker Compose 改为直接拉取 GHCR 镜像（`latest`）

## [v0.4.0] - 2026-10-02

> 🔀 前端并入 monorepo + 新电脑一键可跑

- 📦 **前端源码并入仓库内 `frontend/`**，废弃 submodule（原 `sync-frontend-submodule` 工作流删除，CI/Docker 改用仓库内路径）
- 🏃 **一键脚本**：`setup.bat`（环境初始化：uv → Python 3.12 + 依赖 → 前端构建）/ `start.bat`（启动 + 自动开浏览器）/ `dev.bat`（后端 reload + 前端 vite dev 并行）
- 🐍 **Python 钉 3.12**（`.python-version` + `requires-python`）：任务脚本依赖的 torch/easyocr 二进制 wheel 不支持 3.13+，根治"新电脑跑不起来"
- 🧱 **脚本依赖收入 coin11tb 依赖组**（uv 默认安装）：按上游 coin11-tb 钉版对齐，torch 走 PyTorch CPU 源（2.14.1+cpu），常规依赖走清华镜像
- 📄 requirements*.txt 全部改为 `uv export` 生成（pyproject 单一来源）
- 🖥️ **生产单端口 8000**：uvicorn 托管 `frontend-dist/`（vite `outDir` 直产仓库根），Docker 构建还原完整 `npm run build`（含 vue-tsc）
- 🔧 CI 前端 job 还原完整检查链（lint → typecheck → build → test，vue-tsc 已全绿）

## [v0.3.1] - 2026-08-26

> 🚀 远程连接/ADB 配对输入优化 + 死代码清理

### ✨ 新功能

- 🌐 **网段自动预填** — 新增 `GET /api/devices/network-info`，自动探测本机局域网网段并预填到连接/配对输入框；`LAN_SUBNET_OVERRIDE` 可兜底多网卡/探测失败场景
- 🔌 **远程连接输入优化** — 只需输入 IP 最后一段 + 端口（默认 `5555`），前端自动拼成完整地址；直接粘贴完整 `IP:Port` 同样兼容
- 📟 **ADB 配对弹窗优化** — 输入项改为主机末段（网段已预填）+ 配对端口 + 6 位配对码；表单缺字段时红字提示具体原因

### 🧹 精简与清理

- ♻️ 移除手机扫码二维码配对（前端入口已移除，后端 `pair-qr` API 一并删除，`qrcode` 依赖移除）
- 🗑️ 删除死代码 `state_store.py` 及其测试（生产零引用）

## [v0.3.0] - 2026-08-25

> 🛠️ 稳定性与安全加固：修复任务停止、孤儿进程、批量截图错发等核心缺陷；测试从 1 个增至 46 个

### 🐛 关键修复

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

### 🔒 安全增强

- 🔑 **可选 API 鉴权** — 设置 `API_AUTH_TOKEN` 后所有 `/api/*` 需携带 `Authorization: Bearer` 或 `X-API-Token`；`/api/health` 始终豁免。**未设置时行为完全不变**（向后兼容本地单用户场景）
- 🌐 **CORS 合法性** — `CORS_ORIGINS` 含 `"*"` 时自动关闭 `allow_credentials`（该组合被浏览器禁止），并收敛 methods/headers
- 🛡️ **WebSocket 鉴权收紧** — 移除端点上的弱默认 token，缺失 token 即拒绝（close code 4001）
- ⚠️ **暴露风险告警** — 非回环监听且未设置 `API_AUTH_TOKEN` 时启动告警

### ✨ 工程质量

- 🧪 测试从 **1 → 46 个**，新增 7 个测试文件，覆盖任务引擎、设备解析、自动任务、鉴权、SPA 托管
- 🤖 新增 CI 工作流（`ci.yml`）：后端 pytest + 前端 vitest + ruff/mypy 基线；发布镜像前先过测试闸门
- 📋 统一日志体系（`app/core/logging_config.py`），替换散落各处的 `print`
- 🗑️ 清理死代码：删除无任何引用的 `app/models/`、`app/schemas/task.py`、`task_state.json`
- 🔀 抽出 `git_ops.py` 消除 `repo_manager` / `version_manager` 的重复 git 逻辑，并支持 `master` / `main` 分支自动探测
- 📦 依赖收敛：移除 5 个未使用依赖，拆分 `requirements-dev.txt`（测试依赖不再进入生产镜像）
- 🐋 Docker：非 root 运行、HEALTHCHECK、数据卷持久化、移除危险的 `CORS_ORIGINS=["*"]` 默认值
- 📄 新增 `.env.example` 配置模板

### ⚠️ 已知问题（需前端仓库配合修复）

- 前端硬编码了 WS token，若 `.env` 中 `WS_AUTH_TOKEN` 被改为其它值，实时画面与日志会**静默失效**
- 前端将截图与日志混存于同一 2000 条缓冲区，2 FPS 截图约 16 分钟后会把日志挤出
- 前端 WebSocket 重连 5 次耗尽后不会自愈，需刷新页面

## [v0.2.1] - 2026-08-14

> 🐛 修复：设备自动任务不再依赖打开网页，后端启动即自动工作

### 修复

- 🤖 **后台设备监视** — 新增 `AutoTaskWatcher` 后台循环，后端启动后每 5 秒自动扫描 ADB 设备，新设备上线自动入队并启动已配置的自动任务，**无需打开网页 / 前端轮询**
- 🧪 新增无头启动回归测试（`tests/integration/test_headless_auto_task.py`），防止自动任务重新退回"必须开网页才执行"

### 增强

- 🗂️ 自动任务触发逻辑抽离为独立服务 `app/services/auto_task_runner.py`，HTTP 触发与后台触发共用同一去重逻辑

## [v0.2.0] - 2026-07-23

> 🎉 添加设备连接自动运行任务 + ADB 无线配对

### 新功能

- 🤖 **设备连接自动运行任务** — 设置页面配置脚本列表，设备上线时自动入队并启动
- 📟 **ADB 无线配对** — 支持 Android 11+ `adb pair`，仪表盘新增配对弹窗
- ⊞ **批量任务操作** — 批量分配、批量启动、批量暂停
- ⚙️ **设置页面** — 侧边栏新增设置页，支持多选自动运行脚本

### 增强

- 🐳 Docker 多阶段构建，支持 GitHub Actions 自动推送
- 🏃 一键启动脚本（`start-coin11.bat` / `start-coin11.ps1`，v0.4.0 起改为 `setup.bat` / `start.bat` / `dev.bat`）
- 📝 前端子模块化，`git clone --recursive` 一次拉取全部代码（v0.4.0 起前端并入 monorepo `frontend/`，普通 clone 即可）

## [v0.1.0] - 2026-07-21

> 🎬 初始版本

- 基础设备管理（列表/连接/断开/详情）
- 任务队列编排（入队/出队/拖拽重排/启动/停止）
- WebSocket 实时日志 & 截图流
- coin11-tb 仓库自动拉取与版本更新
- 前端 Vue 3 + Pinia + Vite
