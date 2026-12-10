# 智哨防灾 · 实验室硬件实物照片（2026-12-10）

> **照片口径说明**：本目录保存 **NODE-01 与 SANDBOX-01 实验室参赛原型阶段的真实硬件实拍照片**（非 3D 渲染图或设计示意图）。照片已去除相机 EXIF 元数据。

---

## 1. NODE-01 装壳通电实拍（银白红字 v2.2 外壳）

![NODE-01 v2.2 银白红字外壳通电实拍](./node01_enclosure_powered_front.jpg)

- **实拍内容**：NODE-01 主机装入 v2.2 银白外壳（红色面板写字与勾线），通过 USB-C 5V 供电点亮。1.8 寸 ST7735S TFT 屏幕实时显示 `WIFI:OK`、`MQTT:OK`、`SD:OK` 与倾角/湿润度状态（图中 `LED / IMU TOE / MAX: 3.2`），右侧 `10 mm` 红色告警灯点亮；下方为坡顶（`top`）/ 坡脚（`toe`）双 IMU 透明防泥盒及 `SEN0193` 土壤湿度探针。

---

## 2. NODE-01 开盖内部走线实拍

![NODE-01 开盖内部走线实拍](./node01_internal_wiring_open_box.jpg)

- **实拍内容**：底盒纯平滑内腔内放置 ESP32-S3-DevKitC-1 扩展板（USB-C 供电）、MicroSD 存储模块与三组按压式分线器（汇流 `5V`、`3.3V`、`GND` 与 `I2C` 总线），无外置滤波电容、二极管或保险丝。

---

## 3. SANDBOX-01 边坡降雨沙盘实验台全景实拍

![SANDBOX-01 边坡降雨沙盘实验台全景实拍](./sandbox01_full_test_rig.jpg)

- **实拍内容**：边坡沙盘箱体内按坡顶/坡中/坡脚布设三支 `SEN0193` 土壤探针与坡顶/坡脚双 `ICM-42688-P` IMU 防泥盒，经 `ADS1115` 转接引入 NODE-01 主机；左侧为水箱、水泵、PWM 驱动模块及独立运行的 `SANDBOX-01` ESP32 水路控制器。

---

## 关联文档

- [NODE-01 模块级连接框图、GPIO 映射与实验室电气边界](../docs/wiring/NODE-01/README.md)
- [NODE-01 v2.2 3D 封装外壳模型与打印说明](../hardware/node01_enclosure/README.md)
