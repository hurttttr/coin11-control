# ============================================
# Stage 1: Build Frontend (Vue 3 + Vite)
# ============================================
FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
# WS token 构建期注入前端 bundle。frontend/.env.local 被 .gitignore/.dockerignore 排除，
# CI 构建时不存在；缺了它前端会以空 token 连 WS → 后端 403（实时画面/日志终端全挂）。
# 必须与 Stage 2 的 WS_AUTH_TOKEN 保持一致。
ARG WS_AUTH_TOKEN=coin11-control-token
ENV VITE_WS_TOKEN=$WS_AUTH_TOKEN
# 完整构建 = vue-tsc 类型检查 + vite build。frontend 已并入 monorepo（frontend/），
# 类型错误由前端侧修复，这里不再用 npx vite build 绕过检查。
RUN npm run build

# ============================================
# Stage 2: Backend (FastAPI)
# ============================================
FROM python:3.12-slim

WORKDIR /app

# 与 Stage 1 注入前端 bundle 的 token 同源，镜像内前后端默认配对（WS 鉴权通过）
ARG WS_AUTH_TOKEN=coin11-control-token
ENV WS_AUTH_TOKEN=${WS_AUTH_TOKEN}

# 系统依赖:
#   git                          -> repo_manager 运行时 clone/更新 coin11-tb 上游仓库
#   curl                         -> 构建期下载官方 platform-tools（见下）
#   libglib2.0-0/libgomp1        -> tesseract / torch 运行时系统库
#   tesseract-ocr                -> pytesseract 只是 Python 包装层，OCR 需要这个二进制
#
# 刻意不装 libgl1：opencv 用的是 headless wheel（见 pyproject coin11tb 组），不需要 GL。
# 装 libgl1 会连带拉入 libgl1-mesa-dri → mesa-libgallium + libllvm19 + libz3-4，
# 实测白吃 190MB 镜像体积。
#
# 刻意不装 android-tools-adb：Debian 编译的 adb 裁掉了 mDNS 后端，
#   `adb mdns check` 输出为空、`adb mdns services` 永远没有设备 —— 容器内无法发现
#   无线调试设备，只能手输 IP。官方 platform-tools 才有 mDNS（无线调试自动发现/重连）。
RUN apt-get update && apt-get install -y --no-install-recommends \
        git \
        curl \
        libglib2.0-0 \
        libgomp1 \
        tesseract-ocr \
    && rm -rf /var/lib/apt/lists/* /usr/share/doc/* /usr/share/man/*

# 官方 platform-tools 的 adb（含 mDNS 发现 → 配对过的手机会自动连接）。
# 注意：Google 只提供 x86_64 版 Linux platform-tools —— amd64 用它，其它架构
# （如 ARM NAS）回退 Debian 的 android-tools-adb（无 mDNS，只能手输 IP 连接）。
# 版本可用 --build-arg PLATFORM_TOOLS_VERSION=37.0.3 固定；不传则取最新。
ARG PLATFORM_TOOLS_VERSION=""
ARG TARGETARCH=""
RUN set -eux; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    if [ "$arch" = "amd64" ]; then \
        url="https://dl.google.com/android/repository/platform-tools-latest-linux.zip"; \
        if [ -n "${PLATFORM_TOOLS_VERSION}" ]; then \
            url="https://dl.google.com/android/repository/platform-tools_r${PLATFORM_TOOLS_VERSION}-linux.zip"; \
        fi; \
        curl -fL --retry 3 --retry-delay 2 -o /tmp/pt.zip "$url"; \
        python -c "import zipfile; zipfile.ZipFile('/tmp/pt.zip').extractall('/opt')"; \
        rm -f /tmp/pt.zip; \
        chmod 0755 /opt/platform-tools/adb; \
        ln -sf /opt/platform-tools/adb /usr/local/bin/adb; \
    else \
        echo "[build] $arch 无官方 platform-tools，回退 Debian adb（无 mDNS 自动发现）"; \
        apt-get update; \
        apt-get install -y --no-install-recommends android-tools-adb; \
        rm -rf /var/lib/apt/lists/*; \
    fi; \
    adb version

# ---- pip 全局加速（构建期 + 运行期共用）----
# 写一份系统级 /etc/pip.conf，对容器内【所有】pip 调用生效：构建期装后端依赖、
# 构建期（可选）预装脚本依赖、运行期 runtime_deps 按需安装、以及手工 docker exec pip。
#
# 为什么写进镜像、而不是只在 RUN 里加 --index-url：
#   国内直连 PyPI 的 files.pythonhosted.org 很常见 read timeout（默认 15 秒），
#   pip 每个包都要重试，一个包含就卡十几秒；实测官方源 60 kB/s 级，镜像源可到
#   数 MB/s。这里换镜像源，同时把超时/重试收敛：
#   timeout=30 / retries=5 —— 单个包卡住最多等 ~2.5 分钟就会放弃重试下一轮，
#   而不是把 1.5 GB 的安装拖成"卡在那里不动"。镜像源本身足够快，不需要更长的超时。
#
# 默认清华源（本项目使用者多在境内）。海外构建或内网 PyPI 覆盖即可：
#   docker build --build-arg PYPI_INDEX_URL=https://pypi.org/simple .
# 运行期仍可用环境变量 RUNTIME_DEPS_PIP_INDEX_URL 覆盖（留空 = 用这份配置）。
ARG PYPI_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"
RUN printf '[global]\nindex-url = %s\ntimeout = 30\nretries = 5\ndisable-pip-version-check = true\nno-input = true\n' \
        "$PYPI_INDEX_URL" > /etc/pip.conf \
    && cat /etc/pip.conf

# 后端运行时依赖（不含测试依赖；requirements-dev.txt 不装入镜像）
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# ---- coin11-tb 脚本运行时依赖 ----
# coin11_tb/ 目录由 repo_manager 在运行时 clone（被 .gitignore 忽略，构建时不存在），
# 因此无法在构建期 COPY 它的 requirements.txt，这里用 requirements-coin11tb-docker.txt
#（由 pyproject.toml 的 coin11tb 依赖组经 uv export 生成，torch 除外）。
#
# ⚠️ 这些依赖是【必需】的，不是可选项：
#    coin11_tb/utils.py 在模块顶层 import cv2/numpy/ddddocr/torch/easyocr/PIL/uiautomator2，
#    且在 import 期就构造 easyocr.Reader(['ch_sim','en'])；
#    全部 14 个任务脚本 + launcher 都 import utils。
#    少装任何一个 → 容器内所有脚本在 import 阶段就 ImportError，任务 100% 失败。
#
# 默认【预装进镜像】（WITH_SCRIPT_DEPS=1）。判断依据是实测总成本：
#   - 预装：镜像拉取约 790 MB（层是压缩的，registry 还会缓存，升级只拉变化层），
#           容器起来即可跑任务，零等待、不依赖宿主机网络。
#   - 按需：镜像 141 MB，但首次任务要下 1.5 GB 的 wheel（pip 传的是未压缩 wheel，
#           比镜像层压缩后大得多），国内实测 18 分钟，且强行要求宿主机能访问
#           PyPI——NAS/内网/无代理环境下会直接失败，用户看到的是"任务一启动就报错"。
# 本项目使用者基本都是"部署后就要跑签到脚本"，脚本依赖属于必需项，所以预装更划算。
#
# 只做设备管理/API、不打算跑任务，或对镜像体积/带宽敏感时，可构建精简镜像
#（脚本依赖改为首次执行任务时按需下载到 /app/data/py-deps，见
#  app/services/runtime_deps.py；该机制在预装镜像下探测即通过，不会重复下载）：
#   docker build --build-arg WITH_SCRIPT_DEPS=0 -t coin11-control:slim .
ARG WITH_SCRIPT_DEPS=1
COPY requirements-coin11tb-docker.txt requirements-torch-cpu.txt ./
# --mount=type=cache 是 BuildKit 的【构建缓存】，不会进镜像层：
# 改 Dockerfile 里的其它内容重建时，1.5 GB 的 wheel 直接从本机缓存取，不用重下。
# 因此这里去掉 --no-cache-dir（缓存落在挂载点上，不进最终镜像）。
# 两步装、而不是一次装：
#   1) torch/torchvision 只从 pytorch 官方 CPU 轮子源装（PyPI 上的 linux torch 是
#      CUDA 构建，连带 nvidia-* 多占 ~2 GB）；
#   2) 其余依赖走 /etc/pip.conf 的镜像源，【不要】再加 --extra-index-url pytorch：
#      否则 pip 会把 jinja2/markupsafe 这类小包也从 pytorch 源拉，实测 30 kB/s 级，
#      整个构建能多花十几分钟。
#   torch/torchvision 已按 +cpu 装好，文件里钉的 ==2.14.1 / ==0.29.1 能被
#   2.14.1+cpu / 0.29.1+cpu 满足（PEP 440：== 不带本地段时忽略本地段），不会重复解析。
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    if [ "$WITH_SCRIPT_DEPS" = "1" ]; then \
        pip install --index-url https://download.pytorch.org/whl/cpu \
            -r requirements-torch-cpu.txt && \
        pip install -r requirements-coin11tb-docker.txt && \
        SITE="$(python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")" && \
        rm -rf "$SITE/torch/test" "$SITE/torch/include" && \
        echo "[build] 已剥离 torch 的 test/ 与 include/（仅编译/测试用，约 150MB）" && \
        echo "[build] WITH_SCRIPT_DEPS=1 —— 脚本依赖已预装，运行时不再下载"; \
    else \
        echo "[build] WITH_SCRIPT_DEPS=0 —— 脚本依赖不进镜像，首次执行任务时自动下载"; \
    fi

# 非 root 运行（容器内只使用 WiFi ADB，无需 USB 透传）
# 必须先建用户，再 chown —— 否则 chown 会因用户不存在而使构建失败。
RUN useradd --create-home --uid 10001 app

# 复制后端代码。注意 frontend/ 必须留在 build context 里（stage 1 要用），
# 所以不能在 .dockerignore 里排除它 —— 这里复制后显式删掉前端源码，
# 后端镜像只需要 stage 1 产出的 frontend-dist/。
COPY . ./
RUN rm -rf frontend

# 复制前端构建产物到 /app/frontend-dist。
# 注意：vite outDir = ../frontend-dist（相对 WORKDIR /app/frontend），
# 所以产物在 builder 阶段的 /app/frontend-dist，不是 /app/frontend/dist。
COPY --from=frontend-builder /app/frontend-dist /app/frontend-dist

# 运行期数据目录：coin11_tb 克隆、auto_task_settings.json 放在这里，
# 由 docker-compose 挂载持久卷（重建容器不丢失）。
RUN mkdir -p /app/data && chown -R app:app /app/data

# 脚本依赖目录（默认 RUNTIME_DEPS_DIR=/app/data/py-deps，可被 compose 覆盖）。
# 预建并归属 app：compose 用命名卷挂到这里时，卷会继承镜像中该目录的属主，
# 否则卷是 root:root，app 用户写不进去（与 /home/app/.android 同理）。
RUN install -d -o app -g app -m 0755 /app/py-deps

# ADB 身份目录：必须预建且归属 app。
# Docker 首次创建【命名卷】时，会把镜像中该挂载点目录的属主/权限复制进卷；
# 镜像里不存在这个目录 → 卷就是 root:root → 容器内 app 生成不了 adbkey →
# `adb pair` 在协议握手阶段直接断开，报 "protocol fault (couldn't read status length): Success"。
RUN install -d -o app -g app -m 700 /home/app/.android

# 入口脚本：以 root 兜底修正【已存在的】旧卷属主，然后降权到 app 启动主进程
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 0755 /usr/local/bin/docker-entrypoint.sh

# 这里以 root 启动只是为了入口脚本能 chown 挂载卷；主进程会被 setpriv
# 立即降权到 app(10001)，不会以 root 身份运行。
USER root
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]

# 生产环境配置
# 注意：CORS_ORIGINS 不要设 "*"（应用层会因此强制关闭 allow_credentials）。
# 请用 compose/.env 覆写为实际来源，例如 ["http://localhost:6173"]。
# WS_AUTH_TOKEN / API_AUTH_TOKEN 同理：务必覆写为强随机值，不要使用应用弱默认值。
#
# RUNTIME_DEPS_* 是"脚本依赖按需下载"的开关与位置（预装镜像下探测即通过，
# 不会触发下载；仅精简镜像 / 上游新增依赖时才真正用到）：
#   - RUNTIME_DEPS_DIR 放在 /app/data 卷内，重建容器/升级镜像都不重复下载；
#   - pip 源不走这里：已写进 /etc/pip.conf（见上方 ARG PYPI_INDEX_URL），
#     需要内网源时用环境变量 RUNTIME_DEPS_PIP_INDEX_URL 覆盖；
#   - EASYOCR_MODULE_PATH：easyocr 首次使用会下载识别模型（~100 MB），
#     放进持久卷避免重建容器后重下。
ENV HOST=0.0.0.0 \
    PORT=8000 \
    ADB_PATH=adb \
    COIN11_TB_PATH=/app/data/coin11_tb \
    AUTO_TASK_SETTINGS_FILE=/app/data/auto_task_settings.json \
    UPDATE_SETTINGS_FILE=/app/data/update_settings.json \
    NETWORK_SETTINGS_FILE=/app/data/network_settings.json \
    COIN11_DEPLOYMENT=docker \
    RUNTIME_DEPS_DIR=/app/data/py-deps \
    RUNTIME_DEPS_AUTO_INSTALL=1 \
    EASYOCR_MODULE_PATH=/app/data/easyocr

# 健康检查：镜像基于 python:3.12-slim 无 curl，用 python 探活（与 docker-compose healthcheck 同款）
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"]

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
