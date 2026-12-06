# coin11-control

基于 coin11-tb 的 Android 设备自动化控制平台：Web 管理界面 + ADB 设备控制 + 淘宝 / 支付宝 / 闲鱼自动签到脚本。

## 快速开始

```bash
docker run -d --name coin11-control \
  -p 8000:8000 \
  -v coin11-data:/app/data \
  hurttttr/coin11-control:latest
```

或使用 compose：

```yaml
services:
  server:
    image: hurttttr/coin11-control:latest
    container_name: coin11-control
    ports:
      - "8000:8000"
    volumes:
      - "coin11-data:/app/data"
```

启动后访问 `http://localhost:8000`。

## 镜像标签

- `latest` / `master`：默认分支最新构建
- `x.y.z` / `x.y`：发布版本
- `<short-sha>`：对应代码提交

## 主要特性

- 镜像内预装任务脚本依赖（torch / easyocr / opencv 等），容器启动后无需等待 1.5 GB 下载
- 多设备 ADB 管理，无线调试断开后可通过 mDNS 自动补连
- 设置页支持 HTTP / SOCKS 代理、GitHub 加速、pip 源加速
- 平台镜像与脚本仓库版本更新提示，依赖状态可视化

## 完整文档

<https://github.com/hurttttr/coin11-control#readme>
