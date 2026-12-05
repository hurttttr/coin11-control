#!/bin/sh
# ============================================================
# 容器入口：修正挂载卷属主 -> 降权到 app(10001) 启动主进程
# ============================================================
# 为什么需要这个脚本：
#   Docker 首次创建【命名卷】时会以 root:root 建立挂载点，而镜像以 uid 10001(app)
#   运行。若 /home/app/.android 不可写，adb 生成不了 adbkey，`adb pair` 会在 TLS
#   握手前直接断开，报错：
#       error: protocol fault (couldn't read status length): Success
#   （"Success" 是误导，它只说明 TCP 连上了，协议层早早被对方/本地 unix socket 打断）
#
# 两道保险：
#   1. Dockerfile 里预建 /home/app/.android 并归属 app —— 新卷创建时 Docker 会
#      把该目录的属主/权限复制进卷，所以全新部署本来就不会再出问题；
#   2. 这个脚本兜底修正【已存在】的 root 属主旧卷（升级场景），免去手动 chown。
#
# 以 root 启动只是为了 chown；主进程立即通过 setpriv 降权，不会一直跑在 root 下。
set -eu

APP_UID=10001
APP_GID=10001

# 已被 compose `user:` 或 `docker run --user` 指定为非 root —— 无需也无法修正属主
if [ "$(id -u)" != "0" ]; then
    exec "$@"
fi

fix_owner() {
    dir="$1"
    [ -d "$dir" ] || return 0
    owner="$(stat -c '%u:%g' "$dir" 2>/dev/null || echo unknown)"
    if [ "$owner" != "$APP_UID:$APP_GID" ]; then
        echo "[entrypoint] 修正 $dir 属主 $owner -> $APP_UID:$APP_GID"
        chown -R "$APP_UID:$APP_GID" "$dir" 2>/dev/null \
            || echo "[entrypoint] 警告：$dir 属主修正失败（只读或网络文件系统），继续启动"
    fi
}

# 运行期数据（coin11_tb 克隆、自动任务配置）与 ADB 身份（adbkey）都必须可写
fix_owner /app/data
fix_owner /home/app/.android

# 降权后 HOME 仍是镜像 ENV 里的 /root（权限 700、属主 root）：任何往 ~ 写缓存的库都会
# Permission denied —— 实测 easyocr 在 utils.py import 期就创建 /root/.EasyOCR/model
# 直接失败（任务脚本连 import 都过不去）。必须显式把 HOME 指到可写的家目录。
export HOME=/home/app

# OCR 模型默认放持久卷，否则每次重建容器都要重下 ~100MB（jaided.ai 速度很慢）。
# /app/data 只读（无 bind 挂载/只读挂载）时不设，退回 $HOME/.EasyOCR 至少能跑起来。
if [ -z "${EASYOCR_MODULE_PATH:-}" ] && [ -w /app/data ]; then
    export EASYOCR_MODULE_PATH=/app/data/easyocr
fi

# setpriv 来自 util-linux，debian slim 基础镜像自带
exec setpriv --reuid="$APP_UID" --regid="$APP_GID" --init-groups "$@"
