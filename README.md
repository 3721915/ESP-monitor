# ESP Monitor

基于 ESP32-S3 和 LVGL 的 480x320 桌面监控副屏。macOS 端采集 Apple Silicon 的
P-Core、E-Core、内存与 Swap 数据，并读取当前 Codex 任务状态，通过 USB 串口发送到
ESP32-S3 实时显示。

![ESP Monitor 界面预览](lvgl_320x480_ui_resources/preview_480x320.png)

## 功能

- 显示 P-Core / E-Core 平均使用率及最近 12 次采样趋势。
- 显示与 macOS 活动监视器口径接近的已用内存和 Swap。
- 显示 Codex 任务状态、标题、当前阶段和运行时间。
- 支持命令行数据桥，以及带菜单栏状态的 macOS App。
- UI 布局、背景和图标资源可重新生成。

## 技术栈

| 模块 | 技术 |
| --- | --- |
| ESP32-S3 固件 | C、ESP-IDF 5.4.1、FreeRTOS、CMake |
| 图形界面 | LVGL 8.4.0、480x320 RGB565 资源 |
| 数据传输 | UART 115200 8N1、逐行 JSON、cJSON |
| macOS 数据桥 | Python 3.10+、Mach API、`sysctl`、`vm_stat` |
| macOS App | rumps、PyObjC ServiceManagement、PyInstaller |
| UI 资源工具 | Python、ImageMagick |

## 硬件

- 慧勤智远 ESP32-S3 开发板。
- 配套 3.5 英寸 480x320 LCD 和电容触摸屏。
- 板载 ST7796 LCD 驱动、GT 系列触摸控制器和 XL9555 IO 扩展器。
- 一根支持数据传输的 USB 线。

当前 BSP 和引脚定义针对上述开发板，移植到其他 ESP32-S3 屏幕需要调整
`components/BSP/`。XL9555 使用 I2C：SCL 为 GPIO 1，SDA 为 GPIO 2。

## 环境要求

- [ESP-IDF](https://docs.espressif.com/projects/esp-idf/en/v5.4.1/esp32s3/get-started/) 5.4.x。
- macOS Apple Silicon，用于运行当前数据采集器。
- Python 3.10 或更高版本。
- ImageMagick，仅在修改并重新生成 UI 资源时需要。

首次构建时，ESP-IDF Component Manager 会根据 `main/idf_component.yml` 和
`dependencies.lock` 自动下载 LVGL，无需提交 `managed_components/`。

## 编译与烧录

先进入已经加载 ESP-IDF 环境的终端：

```bash
cd ESP-monitor
idf.py build
idf.py -p /dev/cu.usbserial-XXXX flash
```

将串口替换为实际设备，可用 `ls /dev/cu.*` 查看。烧录后应退出 `idf.py monitor`，
否则它会与数据桥争用同一个 UART 设备。

## 运行 macOS 数据桥

采集脚本仅使用 Python 标准库。先检查单次采样：

```bash
python3 tools/mac_monitor_bridge.py --dry-run --once
```

连接开发板后可让脚本自动寻找常见 USB 串口，或显式指定端口：

```bash
python3 tools/mac_monitor_bridge.py
python3 tools/mac_monitor_bridge.py --port /dev/cu.usbserial-XXXX
```

采集器默认按 Apple Silicon 的“E-Core 在前、P-Core 在后”映射逻辑 CPU。如果两组
曲线明显颠倒，可添加 `--core-order p-first`。需要覆盖屏幕上的任务标题时，可添加
`--task-title "Build dashboard"`。

## 构建 macOS App

```bash
bash tools/build_mac_monitor_app.sh
open "dist/ESP32 Monitor.app"
```

脚本会创建 `.venv-mac-app/` 并使用 PyInstaller 输出独立 App。构建后的 App 包含
Python 运行时，不依赖目标 Mac 已安装 Python；其 CPU 架构与构建机器一致，复制时需
保留完整的 `ESP32 Monitor.app`。

App 提供菜单栏状态、数据桥启动/停止、串口选择、登录时启动和日志入口。运行配置与
日志分别位于：

```text
~/Library/Application Support/ESP32 Monitor/config.json
~/Library/Logs/ESP32 Monitor/bridge.log
```

命令行数据桥和 App 不能同时占用同一个串口。

## 串口协议

每秒发送一行 UTF-8 JSON，固件接收缓冲区上限为 512 字节：

```json
{"p":48,"e":23,"mem_gb":31.6,"swap_gb":1.7,"status":"running","task":"Build dashboard","stage":"Using tools","elapsed":768}
```

`status` 支持 `idle`、`running`、`waiting`、`success`、`error` 和 `offline`。
P/E 核百分比会被限制在 0 到 100；无效或被截断的数据包会被丢弃。

## 修改 UI

布局定义与可编辑 PNG/SVG 素材位于 `lvgl_320x480_ui_resources/`。安装 ImageMagick
后可重新生成固件资源、布局头文件和预览图：

```bash
python3 tools/build_dashboard_assets.py
idf.py build
```

生成的固件资源位于 `main/assets/dashboard_generated/`，这些文件会保留在仓库中，
以便克隆后无需 ImageMagick 即可直接编译。

## 项目结构

```text
components/BSP/                 开发板 LCD、触摸和 IO 扩展驱动
main/APP/                       LVGL 仪表盘与 UART 数据解析
main/assets/dashboard_generated 固件直接嵌入的 RGB565 资源
lvgl_320x480_ui_resources/      可编辑 UI 素材、布局和预览
tools/mac_monitor_bridge.py     macOS 命令行数据桥
tools/mac_monitor_app.py        macOS 菜单栏 App
```

## 贡献

欢迎通过 Issue 报告问题，或通过 Pull Request 提交修复。涉及新开发板时，请同时说明
屏幕控制器、分辨率、触摸芯片和引脚连接。

## 许可证

仓库目前尚未附带开源许可证。公开发布前请添加明确的 `LICENSE` 文件；在此之前，源码
默认不授予复制、修改或再分发权利。
