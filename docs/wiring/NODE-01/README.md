# NODE-01 模块级连接框图、GPIO 映射与 3D 封装规范（实验室参赛原型版）

> **状态声明（诚实边界）**：
> - 引脚与总线分配严格对齐最高事实源 [00_TEAM_SHARED_CONTRACT.pdf](../../00_TEAM_SHARED_CONTRACT.pdf)（Baseline 1.0 第 4 节）及固件唯一引脚定义 [board.hpp](../../../firmware/node01/components/node_board/include/node/board.hpp)。
> - **实验室原型直连说明**：当前装置处于**实验室与比赛验证阶段**，采用 ESP32-S3 开发板与成品功能模块**直接接线**（配合盒内按压式分线器），**未额外装配外置滤波电容、防反接/TVS 二极管及保险丝等保护器件**，仅限在实验室受控 USB 5V 供电环境下使用；电源防反接、自恢复保险丝、TVS 浪涌/ESD 保护及去耦电容将在后续定制 PCB 与外场版本中补齐。
> - **已取消物理按键**：当前硬件**未接入任何物理按键**（不装配 `USER_BUTTON / GPIO21`）。蜂鸣器消音统一由**云端网页点击消音按钮 → Windows 现场网关 3.1 下发命令 → 主板关闭 `GPIO6` 输出并回报同号确认 → 网页显示「主板已消音」**。

---

## 一、主板模块级连接框图

### 1. 高清模块级接线总图（PPT / 工程核对用）

![NODE-01 主板模块级连接框图](./figures/node01_module_interconnect.png)

> 可通过本目录下脚本重新渲染该图：`python render_wiring_diagram.py`

### 2. 在线 Mermaid 连接关系图

```mermaid
flowchart LR
    USB["USB-C 5V 受控输入<br/>（实验室供电，无外置保护器件）"]

    subgraph PWR["盒内电源分轨（按压式分线器）"]
        P5V["5V 轨（仅 3 个模块）"]
        P3V3["3.3V 轨（传感器 + TFT）"]
    end

    MCU["ESP32-S3-DevKitC-1 v1.1<br/>WROOM-1 N8R8"]
    CLOUD["Wi-Fi 2.4GHz / MQTT <-> 网关 3.1 <-> 华为云<br/>（遥测 v2 + 蜂鸣器云端按次消音与主板回报确认）"]

    subgraph I2C["I2C 总线 · GPIO8(SDA) / GPIO9(SCL)"]
        IMU1["坡顶 ICM-42688-P<br/>0x68 · INT1=GPIO4"]
        IMU2["坡脚 ICM-42688-P<br/>0x69 · INT1=GPIO5"]
        ADS["ADS1115 (0x48)<br/>A0/A1/A2 接 3×SEN0193 土壤"]
    end

    subgraph SPI["双 SPI 外设"]
        SD["MicroSD 模块 (SDSPI · 板载LDO)<br/>CS=10 · MOSI=11 · SCLK=12 · MISO=13"]
        TFT["1.8 寸 ST7735S TFT (SPI3)<br/>SCLK=1 · MOSI=2 · CS=40 · DC=41 · RST=42"]
    end

    subgraph IO["本地声光告警（2026-12-06 实测 Active-HIGH）"]
        BUZ["MH-FMG 有源蜂鸣器 (NPN)<br/>GPIO6"]
        LED["10mm 高亮红灯 (S8050 NPN)<br/>GPIO14"]
    end

    LORA["预留 LoRa E220 (未装配)<br/>GPIO7/15/16/17/18 高阻"]

    USB --> MCU
    USB --> P5V
    MCU --> P3V3
    MCU <--> CLOUD

    P5V -.-> SD
    P5V -.-> BUZ
    P5V -.-> LED

    P3V3 -.-> IMU1
    P3V3 -.-> IMU2
    P3V3 -.-> ADS
    P3V3 -.-> TFT

    MCU <--> IMU1
    MCU <--> IMU2
    MCU <--> ADS
    MCU <--> SD
    MCU --> TFT
    MCU --> BUZ
    MCU --> LED
    MCU -. 预留 .- LORA
```

---

## 二、实接 GPIO 与总线映射（对齐 `node::board`）

| 功能模块 | 信号名称 | ESP32-S3 GPIO | 总线 / 地址 / 供电与电气说明 | 当前实验室状态 |
|---|---|---:|---|---|
| 坡顶 IMU（`IMU_TOP`） | `INT1` / `SDA` / `SCL` | `GPIO4` / `GPIO8` / `GPIO9` | ICM-42688-P，I2C 地址 `0x68`，**3.3V 供电**，ODR 100 Hz | **已实板长测验证** |
| 坡脚 IMU（`IMU_TOE`） | `INT1` / `SDA` / `SCL` | `GPIO5` / `GPIO8` / `GPIO9` | ICM-42688-P，I2C 地址 `0x69`（`AD0=HIGH`），**3.3V 供电** | **已实板长测验证** |
| 16 位 ADC（`ADS1115`） | `SDA` / `SCL` | `GPIO8` / `GPIO9` | I2C 地址 `0x48`（`ADDR=GND`），**3.3V 供电**，`A0/A1/A2` 接坡顶/坡中/坡脚三支 `SEN0193`（`A3` 预留） | **已实板长测验证** |
| 本地存储（`MicroSD`） | `CS` / `MOSI` / `SCLK` / `MISO` | `GPIO10` / `GPIO11` / `GPIO12` / `GPIO13` | SDSPI 模式，板载 LDO 模块 **5V 供电** / 3.3V 逻辑，闪迪 `SK64G` @ `1.00 MHz` | **已实板长测零错验证** |
| 1.8 寸彩屏（`ST7735S TFT`） | `SCLK` / `MOSI` / `CS` / `DC` / `RST` | `GPIO1` / `GPIO2` / `GPIO40` / `GPIO41` / `GPIO42` | SPI3 `10 MHz`（`128 × 160`），**VCC 与 BLK 背光均接 3.3V 供电** | **PR #39 已集成源码，待联调实测** |
| 本地蜂鸣器（`BUZZER`） | `BUZZER` | `GPIO6` | MH-FMG 有源蜂鸣器（内置 NPN 驱动），**5V 供电**，`Active-HIGH`；支持云端按次消音 | **2026-12-06 台架极性验证** |
| 本地警示灯（`SIREN_OUT`） | `SIREN_OUT` | `GPIO14` | 10 mm 高亮红灯（S8050 NPN 驱动），**5V 供电**，`Active-HIGH` | **2026-12-06 台架极性验证** |
| 预留 LoRa（`E220`） | `AUX` / `M0` / `M1` / `TX` / `RX` | `GPIO7` / `GPIO15` / `GPIO16` / `GPIO17` / `GPIO18` | UART1 9600 8N1 预留；当前固件置输入高阻，未装配模块 | 后续扩展预留 |
| 板级禁占脚 | Flash/PSRAM、Strapping、USB、UART0 | `35–37`、`0/3/45/46`、`19/20`、`43/44` | 由 `board.hpp` `static_assert(assignments_valid())` 编译期硬性隔离（`39` 未启用） | 编译期已锁定 |

> **关于 `GPIO21`（原 `USER_BUTTON` 草案引脚）**：本版硬件**未接入物理按键**，取消本地按键消音设计；固件 `board.hpp` 仅在引脚表保留常量名以维持契约兼容，实际消音操作全部通过云端网页按钮发起，网关下发至主板关闭蜂鸣器输出并回报确认后完成闭环。

---

## 三、供电分轨与实验室电气边界

1. **严格双电源轨分工（盒内按压式分线器汇流 `5V`、`3.3V`、`GND`、`I2C`）**：
   - **`5V` 供电轨（仅 3 个模块）**：**MicroSD 卡模块**、**10 mm 红灯模块**、**MH-FMG 蜂鸣器模块**。将写卡瞬态电流与声光负载隔离在 5V 轨，防止拉跌 3.3V 传感器采样基准。
   - **`3.3V` 供电轨**：**双 `ICM-42688-P` IMU**、**`ADS1115` + 三支 `SEN0193` 土壤探针**（`PGA = ±4096 mV`）、**1.8 寸 `ST7735S TFT` 彩屏（含背光）**。
2. **实验室原型无外置保护器件边界**：
   - 本阶段所有连接均为成品模块直接插接/按压分线，**未装配外置电源滤波电容、防反接/TVS 二极管及保险丝**，必须在实验室稳定 USB 5V 电源下运行，避免带电热拔插或接错极性。
   - 后续迭代到户外长期部署与定制 PCB 时，将统一补齐电源防反接、自恢复保险丝、TVS 浪涌/ESD 保护与去耦滤波网络。

---

## 四、3D 封装外壳（v2.2 银白外壳 + 红色写字勾线）

当前已完成面向**拓竹 Bambu Lab X2D** 的 v2.2 封装外壳建模与切片准备（`240 × 224 × 95 mm`，银白外壳主体 + 红色面板写字勾线，亦含单喷嘴浅凹刻备用版），完整参数化脚本、`.stl` / `.3mf` 模型与打印参数已归档至：

- **[hardware/node01_enclosure/README.md](../../../hardware/node01_enclosure/README.md)**

![NODE-01 v2.2 银白红字外壳 3D 四视图](../../../hardware/node01_enclosure/renders/node01_3d_preview.png)

![NODE-01 v2.2 2D 尺寸核对与热床摆放图](../../../hardware/node01_enclosure/renders/node01_blueprint_2d.png)

> 注：本目录 `./figures/` 下保留的 `node01_3d_topdown_layout_design.jpg` 与 `node01_3d_four_walls_cutout_blueprint.jpg` 为早期 `175 × 130 × 56 mm` 初版蓝图历史记录，当前装盒与打印以 `hardware/node01_enclosure/`（v2.2）为准。

---

## 五、实验室实物实拍（2026-12-10，区别于上方设计与渲染图）

![NODE-01 v2.2 银白红字外壳通电实拍](../../../hardware_images/node01_enclosure_powered_front.jpg)

![NODE-01 开盖内部走线实拍](../../../hardware_images/node01_internal_wiring_open_box.jpg)

![SANDBOX-01 边坡降雨沙盘实验台全景实拍](../../../hardware_images/sandbox01_full_test_rig.jpg)

完整实物照片说明见 [hardware_images/README.md](../../../hardware_images/README.md)。
