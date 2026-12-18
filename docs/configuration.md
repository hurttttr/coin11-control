# 配置说明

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

## 运行数据目录

源码运行默认使用仓库根目录下的 `data/`。Docker 默认使用容器内的 `/app/data`，两套 Compose 配置均保留 `./coin11-data:/app/data`，已有部署无需移动挂载目录。脚本仓库和按需安装的依赖继续使用各自的目录设置。

| 文件或目录 | 用途 | 可选环境变量 |
|---|---|---|
| `auto_task_settings.json` | 自动分配的任务 | `AUTO_TASK_SETTINGS_FILE` |
| `auto_task_history.json` | 当日完成记录 | `AUTO_TASK_HISTORY_FILE` |
| `task_runs.json` | 最近 500 次执行摘要 | `TASK_RUNS_FILE` |
| `update_settings.json` | 脚本仓库与分支 | `UPDATE_SETTINGS_FILE` |
| `network_settings.json` | 代理与加速设置 | `NETWORK_SETTINGS_FILE` |
| `studio/` | 工作台规则版本 | 跟随当日完成记录所在目录 |

自动分配按后端本地日期、手机和脚本名判断是否完成。脚本成功退出后，当天重连或重启后端都会跳过该脚本。失败或中断的脚本仍可重试，次日重新连接时可再次分配。手动启动不受此限制。

无线调试优先读取手机的 `ro.serialno`，因此换 IP 或端口后仍能识别同一台手机。无法读取有效序列号时，按完整 ADB 地址记录，此时换地址可能重复分配。

- 可在根目录的 `.env` 中设置 `COIN11_DATA_DIR`。同名进程环境变量优先，单文件路径优先于统一目录，相对路径从项目根目录解析。修改后重启服务。
- 兼容旧部署，指定自动任务配置文件时，当日完成记录默认与它同目录。执行摘要和工作台规则默认跟随当日完成记录。单文件路径可单独覆盖。
- 源码版首次使用默认目录时，启动过程会复制根目录已有的上述 JSON 文件及 `studio/*.json`，跳过已存在的目标并保留源文件。也可在根目录运行 `python -m app.core.data_paths` 提前导入。确认读取正常后，可把根目录旧文件移到备份目录，避免删除新文件后旧配置再次被导入。
- 自定义数据目录不会自动导入根目录的文件。切换目录前请停止服务并把所需数据复制到新目录。Docker 改用其他路径时，需同时挂载可写的持久卷。
- `data/` 和 `coin11-data/` 均已排除在 Git 和 Docker 构建上下文之外。备份时请单独保存运行数据。

## 任务与截图调优

| 变量 | 默认值 | 说明 |
|---|---|---|
| `TASK_TIMEOUT_SECONDS` | `3600` | 单次任务总时限，`<=0` 表示不限制 |
| `TASK_IDLE_TIMEOUT_SECONDS` | `600` | 连续无输出即判定卡死，专治脚本里死循环 |
| `SCREENCAST_FPS` | — | 观看WebSocket时的截图帧率 |
| `SCREENCAST_FPS_DURING_TASK` | — | 任务执行中的降频帧率，避免与脚本争抢手机 CPU |
| `PROJECT_UPDATE_TTL_SECONDS` | `21600` | 镜像版本检查结果缓存时长（6 小时） |
| `PROJECT_UPDATE_CHECK` | `1` | 设为 `0` 完全关闭镜像更新检查（离线部署） |
| `RUNTIME_DEPS_PIP_INDEX_URL` | — | 覆盖运行期按需安装脚本依赖的 pip 源 |
| `RUNTIME_DEPS_EXTRA_REQUIREMENTS` | — | 追加上游仓库的 requirements 文件（逗号分隔） |

## ⚠️ 关于 `WS_AUTH_TOKEN`

前端令牌在**构建期**由 `frontend/.env.local` 的 `VITE_WS_TOKEN` 注入（`frontend/.env.example`
默认 `coin11-control-token`，与后端默认一致）。若两端令牌不一致，后端会拒绝前端的
WebSocket 连接（close code 4001），表现为 **实时设备画面一直「等待画面传输」、日志不刷新**
—— 页面上没有任何错误提示，只在浏览器 console 里有一行日志。

因此：

- **本地使用（`HOST=127.0.0.1`，仅回环监听）**：保持默认值即可
- **对外暴露**：修改 `WS_AUTH_TOKEN` 后，需在 `frontend/.env.local` 设置
  `VITE_WS_TOKEN=<新值>` 并重新构建前端（`cd frontend && npm run build`，或重跑 `scripts/setup.bat`），
  否则实时功能不可用

## 🔒 对外暴露时的建议

本平台可完整控制已连接的安卓设备（执行脚本、读取屏幕），请勿在无鉴权状态下暴露到公网：

| 项目 | 建议 |
|------|------|
| `HOST` | 尽量保持 `127.0.0.1`；需远程访问时置于反向代理之后 |
| `API_AUTH_TOKEN` | 非回环监听时**必须**设置为强随机值 |
| `WS_AUTH_TOKEN` | 改为强随机值，并同步前端 `VITE_WS_TOKEN` 后重新构建（见上节） |
| `CORS_ORIGINS` | 明确列出来源，不要用 `"*"` |
