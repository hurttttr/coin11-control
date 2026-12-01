# 演示站（Demo）

两种形态，用的是同一份前端产物、同一套假数据语义：

| 形态 | 入口 | 需要后端 | 用途 |
|------|------|----------|------|
| **纯静态版** | `demo/mock/browser-mock.js` + `demo/build-pages.mjs` | ❌ | GitHub Pages 在线演示（`https://hurttttr.github.io/coin11-control/`） |
| **后端版** | `demo/server.py`（FastAPI） | ✅ Python | 本地体验 / 需要真正的 WebSocket 服务端时 |

两者都不接真机：设备、任务、日志都是假的，右侧「实时设备画面」是现画的模拟手机屏。

## 纯静态版（GitHub Pages）

`browser-mock.js` 在应用脚本之前执行，替换掉 `window.fetch` 与 `window.WebSocket`：

- `/api/*` 全部由内存里的假数据应答（设备、队列、脚本、设置、版本管理），
  新增 / 删除 / 拖拽排序 / 开始停止都会真实改变内存状态
- `WebSocket` 用 canvas 每 0.65s 画一帧「淘宝签到页」推 `screenshot` 消息，
  并周期性推 ANSI 彩色日志，消息格式与真后端一致

构建（产物 `demo/.site/`，已 gitignore）：

```bash
node demo/build-pages.mjs                  # 默认 base=/coin11-control/
PAGES_BASE=/ node demo/build-pages.mjs     # 部署在域名根目录时
```

构建脚本会：按 base 打包前端 → 注入 mock.js → 复制 `index.html` 为 `404.html`
（Pages 上 `/device/demo01` 这类深链接刷新时才不会 404）。

发布由 `.github/workflows/pages.yml` 完成：push 到 master 且改动 `demo/**`、`frontend/**`
或该 workflow 时自动构建并部署。仓库首次使用需在
**Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。

## 后端版（FastAPI）

```bash
pip install -r demo/requirements.txt
PORT=8000 python demo/server.py     # http://127.0.0.1:8000
```

接口、WebSocket 协议与真后端一致，只是数据是假的；适合本地对着真前端调试界面。

`demo/fonts/` 里的中文字体子集（约 70KB）是给 Pillow 画画面用的 —— 部署到 Linux
精简镜像时没有中文字体会画成方框。修改画面文案后重新生成：

```bash
pip install fonttools
python demo/make_demo_font.py       # 需要 Windows 的 msyh.ttc / msyhbd.ttc
```

## 与真实部署的关系

演示站只是界面演示：没有 ADB、没有真设备、没有 coin11-tb 脚本。
真实部署见仓库根 README 的「快速开始」。
