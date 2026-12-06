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
| `RUNTIME_DEPS_TORCH_INDEX_URL` | — | 覆盖 torch 的下载源 |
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
