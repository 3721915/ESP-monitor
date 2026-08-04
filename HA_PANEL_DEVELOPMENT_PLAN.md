# ESP32-S3 Home Assistant 智能面板开发计划

## 1. 项目目标

基于现有 ESP32-S3 + 3.5 英寸 480 x 320 触摸屏工程，开发一套可替代 Aqara S1 基础使用场景的墙面控制面板。

首版目标：

- 面板连接家庭 Wi-Fi，并保存网络及 Home Assistant 配置。
- 通过 Home Assistant REST API 和 WebSocket API 获取实体状态、接收状态变化并控制设备。
- 显示接入 Home Assistant 的米家灯、开关、窗帘、传感器、场景等常用实体。
- 接收 Aqara G410 门铃事件，自动亮屏并进入门铃页面。
- 通过 HAOS 上的 go2rtc 将门铃视频转换为 ESP32-S3 可解码的 MJPEG，在面板上显示。
- 支持离线提示、自动重连、看门狗和 OTA 升级。

首版不包含：

- 门铃双向语音和回声消除。
- 在 ESP32-S3 上直接软解 H.264/H.265。
- 完整复刻 Home Assistant Dashboard 或运行网页前端。
- ESP32 直接连接每个米家/Aqara 设备。
- MQTT 通信。后续只有在需要设备自动发现或独立消息总线时再评估 MQTT。

## 2. 已有基础与开发边界

当前 `lvgl_start` 工程已经具备：

- ESP-IDF 5.4.1 工程环境。
- ESP32-S3、16 MB Flash 和 PSRAM 支持。
- LVGL 8 图形界面框架。
- 480 x 320 横屏显示及触摸输入。
- LCD、GT9xxx 触摸、XL9555 等 BSP 驱动。
- LCD DMA 双缓冲显示路径。

因此，LCD 和触摸驱动不再重复开发，只在需要时优化刷新路径。Wi-Fi、蓝牙配网、HTTP、WebSocket、NVS 和 OTA 优先采用 ESP-IDF 官方组件及示例，项目开发重点放在 Home Assistant 协议适配、业务状态管理、UI 和视频播放链路。

建议保留 `projects/lvgl_start` 作为已验证的硬件基线，正式编码时复制为独立的 `projects/ha_panel`，避免影响当前可工作的演示工程。

## 3. 总体架构

```mermaid
flowchart LR
    G410["Aqara G410 门铃"] -->|"RTSP 视频"| GO2RTC["HAOS: go2rtc"]
    G410 -->|"Matter / HomeKit / 集成事件"| HA["HAOS: Home Assistant Core"]
    MI["米家设备"] -->|"Xiaomi Home 集成"| HA
    OTHER["其他智能设备"] -->|"HA 集成"| HA
    HA -->|"REST: 初始状态"| PANEL["ESP32-S3 面板"]
    HA -->|"WebSocket: 状态与控制"| PANEL
    GO2RTC -->|"HTTP MJPEG 480 x 320"| PANEL
    PANEL -->|"call_service"| HA
```

通信分成两条独立链路：

1. **控制链路**：ESP32-S3 连接 Home Assistant 的 `8123` 端口。REST API 获取初始状态，WebSocket API 接收实时变化及调用服务。
2. **视频链路**：ESP32-S3 连接 go2rtc 的 `1984` 端口，按需拉取由 HAOS 转换的 MJPEG 流。

ESP32-S3 不访问 Supervisor API、Home Assistant 数据库或 HAOS 内部容器。HAOS 是设备聚合和自动化平台，面板只作为受限客户端。

## 4. 技术栈

| 层级 | 技术/组件 | 用途 |
| --- | --- | --- |
| HAOS 平台 | Home Assistant Core | 设备、实体、状态、服务和自动化 |
| 米家接入 | Xiaomi Home 集成 | 将支持的米家设备转成 HA 实体 |
| Aqara 接入 | Matter、HomeKit Device 或适用的 HA 集成 | 接收 G410 实体和门铃事件 |
| 视频代理 | go2rtc + FFmpeg | 拉取 G410 RTSP，转换输出 MJPEG |
| 固件框架 | ESP-IDF 5.4.x + FreeRTOS | 网络、任务、存储、OTA、系统管理 |
| UI | LVGL 8.4 | 页面、控件、动画、触摸交互 |
| 网络 | `esp_wifi`、`esp_netif`、`esp_event` | Wi-Fi 连接和重连 |
| 配网 | `wifi_provisioning` + NimBLE/SoftAP | 首次输入 Wi-Fi 信息 |
| HA 通信 | `esp_http_client`、`esp_websocket_client`、cJSON | REST、WebSocket 和 JSON |
| 视频 | `esp_http_client` + `esp_new_jpeg` | MJPEG 接收及 JPEG 到 RGB565 解码 |
| 安全 | mbedTLS、NVS Encryption | HTTPS/WSS 及凭据保存 |
| 升级 | `esp_https_ota` + A/B 分区 | 固件远程升级及失败回滚 |

说明：蓝牙只建议用于首次配网。正常工作后，所有 HA 控制和视频均走 Wi-Fi，避免维护两套业务协议。

## 5. 开源软件与自研范围

### 5.1 直接采用或二次配置

| 项目 | 使用方式 |
| --- | --- |
| Home Assistant OS/Core | 作为中心平台，不修改核心代码 |
| [Xiaomi Home](https://github.com/XiaoMi/ha_xiaomi_home) | 接入支持的米家设备 |
| go2rtc | 管理 G410 RTSP 和面板视频输出 |
| FFmpeg / ffmpeg-rockchip | 在 RK3318 上完成视频转码，优先验证 Rockchip 加速 |
| ESP-IDF / FreeRTOS | 固件框架、网络、存储和 OTA |
| ESP-IDF Wi-Fi Provisioning 示例 | 改造为 BLE 或 SoftAP 配网流程 |
| LVGL 8.4 | UI 控件和渲染 |
| `esp_new_jpeg` | ESP32-S3 JPEG 解码 |
| mbedTLS / cJSON | TLS 和 JSON 解析 |

### 5.2 需要自研

- 面板配置模型：HA 地址、Token、go2rtc 地址、房间、实体白名单和页面顺序。
- Home Assistant 客户端状态机：鉴权、初始同步、事件订阅、服务调用、断线重连。
- HA 实体适配层：将不同 domain 的状态和 attributes 转成统一的面板模型。
- LVGL 页面：主页、房间页、设备控件、场景、门铃页、设置页和错误状态。
- MJPEG multipart 数据解析、JPEG 缓冲、帧丢弃策略和 LCD 输出调度。
- 门铃业务流程：事件去抖、亮屏、弹页、视频启动、超时退出和返回原页面。
- OTA 发布策略、诊断信息和故障恢复逻辑。
- 产品化阶段的 PCB、电源、结构件和安装方案。

## 6. Home Assistant 平台端计划

### 6.1 HAOS 基础准备

1. 为 HAOS 的 RK3318 盒子设置固定 DHCP 地址或局域网 DNS 名称。
2. 新建专用的非管理员用户，例如 `wall_panel`。
3. 为该用户生成 Long-Lived Access Token，不在源码中写死 Token。
4. 整理需要显示的实体 ID，并建立首版白名单。
5. 在 HA 内完成区域/房间分配，保证实体命名稳定。

首版建议只接入 10 到 30 个常用实体，避免 ESP32 拉取全部状态及解析超大 JSON。

注意：面板实体白名单是客户端过滤规则，不是 Home Assistant 服务端的实体级权限控制。普通用户 Token 虽然不能执行管理员操作，但仍可能控制大量普通实体。因此该账号不得复用管理员 Token，敏感门锁等实体默认只读，HAOS 和面板应放在可信局域网或隔离的 IoT VLAN 中。

### 6.2 米家设备接入

优先使用小米官方维护的 Xiaomi Home 集成接入 HA。接入后逐类确认：

- `light`：开关、亮度、色温或颜色。
- `switch`：开关控制。
- `cover`：开、关、停及位置。
- `sensor` / `binary_sensor`：温湿度、人体、门窗等只读状态。
- `scene` / `script`：一键场景。
- `climate`：温控模式、设定温度和当前温度。
- `lock`：只显示状态或在二次确认后控制。

部分蓝牙、红外、虚拟设备或依赖云端的设备可能不能完整接入，应在开发前先形成“实体 ID、domain、支持属性、可调用服务”的清单。

### 6.3 Home Assistant API 设计

#### 初始状态

面板启动或重连后，对白名单内的实体逐个调用：

```http
GET /api/states/light.living_room
Authorization: Bearer <TOKEN>
Content-Type: application/json
```

不建议首版调用 `GET /api/states` 拉取全部实体。

#### 实时状态

连接：

```text
ws://HAOS_IP:8123/api/websocket
```

完成 WebSocket 鉴权后，使用 Home Assistant 公开协议订阅状态事件：

```json
{"type":"auth","access_token":"<TOKEN>"}
```

收到 `auth_ok` 后再发送订阅命令：

```json
{"id":1,"type":"subscribe_events","event_type":"state_changed"}
```

ESP32 收到事件后只处理白名单实体，其余立即丢弃。不要依赖目前未正式文档化的 `subscribe_entities` 压缩协议，降低 HA 升级后的兼容风险。

#### 控制设备

统一通过 WebSocket `call_service` 控制，例如打开灯：

```json
{
  "id": 20,
  "type": "call_service",
  "domain": "light",
  "service": "turn_on",
  "target": {"entity_id": "light.living_room"},
  "service_data": {"brightness": 180}
}
```

按钮应发送明确的 `turn_on` 或 `turn_off`，不使用 `toggle`，避免网络延迟时本地显示与设备实际状态相反。界面发起控制后显示短暂的 pending 状态，最终以 HA 返回的实体状态为准。

原型阶段可先在可信局域网使用 `http://` 和 `ws://`。产品化时优先给 HA 和 go2rtc 配置可信证书并改用 `https://`、`wss://`；如果局域网证书部署受限，至少使用独立 IoT VLAN、禁止公网暴露端口，并限制面板访问目标。

### 6.4 G410 门铃事件

优先使用 G410 接入 HA 后暴露的 `event.*` 实体。面板通过 `state_changed` 识别事件实体的状态或属性变化。

如果 G410 只提供 Device Trigger，不能直接形成稳定的实体状态，则在 HA 中增加一个自动化：

```text
G410 门铃触发
  -> 更新一个 input_datetime/helper 或触发 input_button
  -> ESP32 监听该 helper 的 state_changed
```

事件触发后的面板动作：

1. 背光亮起并退出休眠。
2. 显示门铃弹页和连接状态。
3. 拉取 go2rtc MJPEG 视频。
4. 保持 30 到 60 秒，或由用户提前关闭。
5. 停止 HTTP 视频流并释放 JPEG 缓冲，返回原页面。

### 6.5 go2rtc 视频服务

G410 需要在有线供电并已开启 RTSP 的条件下使用视频流。优先选择门铃提供的低分辨率子码流，不要将 2K 主码流送给 RK3318 后再缩小。

HAOS 可添加 AlexxIT 的 add-on 仓库：

```text
https://github.com/AlexxIT/hassio-addons
```

RK3318 HAOS 通常是社区镜像，应先确认系统架构为 `aarch64`，再尝试 `go2rtc (rockchip)`。示例配置如下，实际 RTSP 路径以 G410 输出为准：

```yaml
streams:
  g410_raw:
    - rtsp://USER:PASSWORD@G410_IP/PATH

  g410_panel:
    - ffmpeg:g410_raw#video=mjpeg#hardware#width=480#height=320#raw=-r 8

api:
  listen: ":1984"
  username: panel
  password: STRONG_PASSWORD
```

面板按需请求：

```text
http://HAOS_IP:1984/api/stream.mjpeg?src=g410_panel
```

实施时按以下顺序验证：

1. 先在另一台电脑浏览器或播放器中确认 `g410_raw` 可用。
2. 确认 `g410_panel` 能稳定输出 480 x 320、8 FPS 左右的 MJPEG。
3. 检查 go2rtc 日志是否真正启用了 Rockchip MPP，而不是只看到配置中存在 `#hardware`。
4. 如果 Rockchip 加速不可用，移除 `#hardware` 使用 CPU 转码并测量负载。

RK3318 2 GB 的目标是同时维持一个 480p、8 到 10 FPS 的门铃转换流。是否可承受不能只看 SoC 规格，必须用实际社区 HAOS 内核、add-on 和 G410 编码参数测试。视频仅在门铃触发或用户手动查看时启动，可显著降低常态 CPU 占用。

## 7. ESP32-S3 固件计划

### 7.1 建议模块

```text
main/
├── app_main.c                 系统启动和模块编排
├── config/                    面板、HA 和实体配置
├── network/
│   ├── wifi_manager           配网、连接、重连和网络状态
│   └── time_sync              SNTP 和证书时间基础
├── ha/
│   ├── ha_rest_client         指定实体的初始状态查询
│   ├── ha_ws_client           鉴权、订阅、心跳和服务调用
│   ├── ha_entity_model        统一实体状态模型
│   └── ha_entity_adapter      HA JSON 到面板模型的转换
├── video/
│   ├── mjpeg_client           HTTP multipart 流解析
│   ├── jpeg_decoder           JPEG 到 RGB565
│   └── video_presenter        帧调度和显示输出
├── doorbell/
│   └── doorbell_controller    门铃事件和页面生命周期
├── ui/
│   ├── ui_task                唯一执行 LVGL API 的任务
│   ├── home_page
│   ├── room_page
│   ├── device_widgets
│   ├── doorbell_page
│   └── settings_page
├── ota/                       A/B OTA 和回滚确认
└── diagnostics/               日志、堆内存、FPS 和重连计数
```

目录只描述职责，可根据当前工程的 `main/APP` 风格适当调整，无需为了目录结构进行无价值重构。

### 7.2 Wi-Fi 与蓝牙配网

建议使用 ESP-IDF 官方 `wifi_provisioning` 组件：

- 首次启动或长按配置键时进入配网模式。
- 首选 BLE + NimBLE，手机通过乐鑫 provisioning 协议发送 SSID 和密码。
- 如果不准备开发手机端配网工具，首版改用 SoftAP + 本地配置页会更容易落地。
- Wi-Fi 凭据、HA URL、Token 和 go2rtc 配置写入 NVS。
- 连接断开后采用指数退避重试，同时 UI 显示离线状态。
- 连续多次失败后保留原配置，不自动清空凭据；用户主动长按才能重新配网。

蓝牙不参与设备控制。这样在完成配网后可以停止 BLE，释放内存给 LVGL 和 JPEG 解码。

### 7.3 HA 客户端状态机

```mermaid
stateDiagram-v2
    [*] --> WIFI_CONNECTING
    WIFI_CONNECTING --> REST_SYNC: Wi-Fi 已连接
    REST_SYNC --> WS_CONNECTING: 白名单状态已加载
    WS_CONNECTING --> WS_AUTH: WebSocket 已连接
    WS_AUTH --> SUBSCRIBED: auth_ok
    SUBSCRIBED --> ONLINE: subscribe result 成功
    ONLINE --> WS_CONNECTING: WebSocket 断开
    REST_SYNC --> BACKOFF: 请求失败
    WS_AUTH --> BACKOFF: 鉴权失败
    BACKOFF --> REST_SYNC: 网络可用且到达重试时间
```

关键要求：

- WebSocket 每条命令使用递增 ID，并跟踪 result/timeout。
- 定时发送 ping 或依赖可观测的连接保活，检测半开连接。
- 断线重连后必须重新 REST 同步白名单实体并重新订阅。
- 网络回调只解析数据并投递消息，不直接调用 LVGL。
- UI 只从单一 UI task 更新，避免 LVGL 跨任务访问导致崩溃。
- JSON 解析设置消息长度上限；超长或未知事件立即丢弃。

### 7.4 实体模型和控件

第一批支持：

| HA domain | 面板控件 | 首版能力 |
| --- | --- | --- |
| `light` | 开关、亮度滑条 | 开关、亮度，色温可放第二版 |
| `switch` | 开关 | 开/关 |
| `cover` | 三键或位置滑条 | 开、关、停，按设备能力显示位置 |
| `sensor` | 数值和单位 | 只读显示 |
| `binary_sensor` | 状态图标和文字 | 只读显示 |
| `scene` / `script` | 场景按钮 | 执行 |
| `climate` | 温度和模式控件 | 第二阶段加入 |
| `lock` | 状态和确认弹窗 | 默认只读，确认后才能执行 |

面板配置只保存稳定标识和展示信息，不尝试在 ESP32 上自动理解 HA 的全部实体能力。首版使用静态白名单最可靠，后续可开发配置生成工具或 HA 自定义集成。

### 7.5 LVGL 页面

1. **主页**：时间、网络/HA 状态、常用场景、关键传感器和房间入口。
2. **房间页**：同一房间内的灯、开关、窗帘和传感器。
3. **设备详情**：亮度、窗帘位置等需要连续调整的控件。
4. **门铃页**：视频、连接状态、关闭按钮；首版不放不可用的接听按钮。
5. **设置页**：网络状态、HA 地址、配网、亮度、版本、OTA 和诊断信息。

480 x 320 屏幕应优先保证大触控目标和一屏常用操作，避免照搬桌面端 HA Dashboard。需要补充当前字库未覆盖的常用中文字符，同时控制字体资源大小。

### 7.6 MJPEG 播放管线

ESP32-S3 不直接解码门铃的 H.264。HAOS 先转换为独立 JPEG 帧组成的 MJPEG，板端流程为：

```text
HTTP multipart 数据
  -> 查找 boundary 和 Content-Length
  -> 写入当前 JPEG 压缩缓冲
  -> 提交完整帧
  -> esp_new_jpeg 解码为 RGB565 分块
  -> LCD DMA / LVGL 视频区域
```

实现约束：

- 准备两个位于 PSRAM 的 JPEG 压缩缓冲，一个接收、一个解码。
- 解码输出优先按 LCD 条带处理，避免长期占用完整 RGB565 帧缓冲。
- 帧队列长度固定为 1；新帧到达时丢弃未显示的旧帧，优先低延迟而不是完整播放每帧。
- 目标分辨率 480 x 320，目标 8 到 12 FPS。
- 限制单帧 JPEG 最大长度，异常帧和 boundary 错误时重新同步流。
- 视频任务不能持有 LVGL 锁执行网络等待。
- 门铃页关闭后立即停止 HTTP 请求并释放视频专用资源。

`esp_new_jpeg` 的 ESP32-S3 基准说明该分辨率具备足够的纯 JPEG 解码余量，但最终 FPS 还取决于 Wi-Fi、PSRAM、LCD DMA 和 LVGL 合成，必须进行端到端测量。

### 7.7 OTA 与分区

当前 `partitions-16MiB.csv` 只有 factory app 分区，不能满足可靠 OTA。正式项目需要改为至少：

- `nvs`
- `otadata`
- `phy_init`
- `ota_0`
- `ota_1`
- 资源或配置分区
- 可选的崩溃转储分区

两个 OTA app 分区必须根据开启网络、TLS、LVGL、字体和 JPEG 后的实际固件尺寸预留空间。第一版先完成有线烧录，功能稳定后再启用 OTA；OTA 上线前必须验证启动确认和失败回滚。

## 8. 硬件开发计划

### 8.1 原型阶段：沿用现有开发板

当前 ESP32-S3 + PSRAM + 480 x 320 屏幕足以验证控制和 MJPEG 方案，暂时不需要为视频更换带 H.264 硬解的 SoC。需要确认或补充：

- 5 V 电源在 Wi-Fi 峰值、LCD 全亮和触摸同时工作时仍有足够余量。
- 背光是否支持 PWM 调光及完全关闭。
- 是否有可用按键用于强制配网/恢复。
- 天线在墙体、金属底盒和屏幕排线附近的 RSSI。
- 长时间视频播放时 ESP32-S3、稳压器和屏幕背光的温升。
- 断电重启、Wi-Fi 路由重启和 HAOS 重启后的恢复行为。

### 8.2 产品化硬件

原型验证通过后再设计专用 PCB：

- ESP32-S3 模组，建议保留 16 MB Flash 和至少 8 MB PSRAM。
- 5 V 输入及满足整机峰值电流的 DC-DC/LDO。
- LCD、触摸、背光 PWM 和必要的 I/O 扩展。
- USB/UART 下载调试接口、BOOT/RESET、量产测试点。
- 独立硬件看门狗或电源复位仅在稳定性测试表明必要时增加。
- 外壳、墙面固定、散热、天线净空和电气安全设计。

如果采用市电墙内供电，220 V AC-DC 电源模块、爬电距离、绝缘、防火和认证必须按产品级要求单独设计，不能直接把开发板电源方案装入墙内。

## 9. 开发阶段与工期

以下为一名熟悉 ESP-IDF/LVGL 的工程师的估算，不包含 G410 无法输出 RTSP、第三方集成失效等外部等待时间。

| 阶段 | 时间 | 交付与完成标准 |
| --- | ---: | --- |
| 0. 平台可行性验证 | 2-3 天 | HA API 可访问；G410 事件可观测；go2rtc 可输出 480 x 320 MJPEG；记录 RK3318 CPU/内存 |
| 1. 新工程与网络基础 | 3 天 | 从 `lvgl_start` 建立 `ha_panel`；屏幕触摸正常；完成配网、NVS 和自动重连 |
| 2. HA API 最小闭环 | 5-7 天 | 查询一个灯的状态；订阅变化；面板可可靠开关该灯；断网后恢复一致 |
| 3. 通用实体与 UI | 5-7 天 | 完成主页、房间页和首批实体控件；支持配置白名单 |
| 4. 门铃与视频 | 5-8 天 | 门铃触发亮屏；MJPEG 8 FPS 以上；可手动关闭和超时退出 |
| 5. OTA、安全和稳定性 | 4-6 天 | A/B OTA、回滚、凭据保护、看门狗和诊断页完成 |
| 6. 产品化硬件（可选） | 2-4 周 | PCB、外壳、电源、样机装配和基础可靠性检查 |

功能 MVP 预计 4 到 6 周。建议先完成阶段 0，再决定是否投入完整 UI 和产品化硬件。

## 10. 分阶段简单验收流程

根据本项目开发约束，不搭建自动化测试用例；每个阶段使用可重复的简单联调流程记录结果。

### 10.1 HA API

1. 启动面板，确认指定实体初始状态与 HA 页面一致。
2. 在 HA 页面操作设备，确认面板在 1 秒级更新。
3. 在面板连续执行开/关，确认设备最终状态和面板一致。
4. 断开 Wi-Fi 30 秒后恢复，确认自动重连、重新同步和重新订阅。
5. 重启 HAOS，确认面板不崩溃并在 HA 恢复后自动上线。

### 10.2 门铃和视频

1. 连续触发 10 次门铃，确认每次能亮屏且不会重复叠加页面。
2. 播放视频 10 分钟，记录 ESP32 剩余堆内存、最低堆内存、FPS 和丢帧数。
3. 同时记录 RK3318 CPU、内存、温度和 go2rtc 日志。
4. 播放中断开门铃或 HAOS 网络，确认页面可退出并能再次打开。
5. 检查从按铃到首帧出现的时间，首版目标不超过 3 秒。

### 10.3 稳定性和升级

1. 连续运行 24 小时，期间多次控制设备及查看门铃。
2. 执行断电重启、路由器重启和 HAOS 重启。
3. 完成一次正常 OTA，再模拟一次无效固件或未确认启动，检查自动回滚。
4. 确认日志和设置页不会显示完整 Token 或 RTSP 密码。

## 11. 风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| G410 未有线供电或 RTSP 能力受固件/地区限制 | 无法获得视频源 | 阶段 0 先验证 RTSP；不通过则暂停视频开发 |
| RK3318 社区 HAOS 无可用 MPP 驱动 | 不能硬件转码 | 先测单路 480p 低码率 CPU 转码；仅按需启动；必要时更换 HA 主机而非面板 SoC |
| MJPEG 占用局域网带宽较高 | 首帧慢、丢帧 | 480 x 320、8-10 FPS、合理 JPEG 质量，只按需播放 |
| HA `state_changed` 事件很多 | ESP32 JSON/CPU 压力 | 静态实体白名单、消息长度上限、快速过滤和队列限长 |
| Long-Lived Token 泄漏 | HA 中的普通实体可能被越权控制 | 专用非管理员用户、敏感控件默认只读、Flash/NVS 加密、日志脱敏和局域网隔离；不能把客户端白名单当作服务端授权 |
| 当前分区无 OTA | 升级风险 | 产品固件切换为 A/B OTA 分区并验证回滚 |
| LVGL、网络和视频跨任务访问 | 偶发崩溃 | 单一 UI task；其他任务通过队列传递数据 |

## 12. 首个实施迭代

第一轮只做最小闭环，不立即开发完整面板：

1. 在 HAOS 中确认一个灯实体、G410 门铃事件和 RTSP。
2. 配置 go2rtc，先从电脑验证 480 x 320 MJPEG 和 RK3318 负载。
3. 从 `lvgl_start` 复制建立 `projects/ha_panel`，保留现有 BSP。
4. 接入 ESP-IDF Wi-Fi 配网和断线重连。
5. 配置 HA 地址和 Token，REST 查询一个灯实体。
6. 完成 WebSocket 鉴权和 `state_changed` 订阅。
7. 在现有 LVGL 界面上增加一个灯的状态与开关，跑通 `call_service`。
8. 最小闭环稳定后，再进入通用 UI 和门铃视频开发。

## 13. 参考资料

- [Home Assistant REST API](https://developers.home-assistant.io/docs/api/rest/)
- [Home Assistant WebSocket API](https://developers.home-assistant.io/docs/api/websocket/)
- [ESP-IDF Wi-Fi Provisioning](https://docs.espressif.com/projects/esp-idf/en/v5.4.1/esp32s3/api-reference/provisioning/wifi_provisioning.html)
- [ESP-IDF HTTP Client](https://docs.espressif.com/projects/esp-idf/en/v5.4.1/esp32s3/api-reference/protocols/esp_http_client.html)
- [ESP WebSocket Client](https://components.espressif.com/components/espressif/esp_websocket_client)
- [Espressif esp_new_jpeg](https://components.espressif.com/components/espressif/esp_new_jpeg)
- [Xiaomi Home Home Assistant integration](https://github.com/XiaoMi/ha_xiaomi_home)
- [go2rtc](https://github.com/AlexxIT/go2rtc)
- [go2rtc Home Assistant add-ons](https://github.com/AlexxIT/hassio-addons)
