# NODE-01 3D 封装外壳（v2.2 实验室参赛验证版）

> **阶段边界说明**：本目录归档用于**实验室与比赛验证阶段**的 NODE-01 3D 打印封装外壳（**v2.2，银白外壳 + 红色写字勾线**），适配当前主板与现成模块直连结构，**非户外长期防水/防晒定型外壳**（未集成户外电池仓、太阳能供电及 LoRa 外置天线孔）。

## 1. 规格概览

- **外盒尺寸**：`240 × 224 × 95 mm`（壁厚 `3.0 mm`，底部纯平滑内腔 `234 × 218 mm`，无立柱/栅栏）
- **实测外观配色**：**银白外壳 + 红色面板写字与勾线**（支持拓竹 Bambu Lab X2D 双喷嘴双色平印；亦提供 `0.6 mm` 浅凹刻单喷嘴备用版）
- **开孔与盖内安装位**：
  - **西墙（供电）**：`24 × 18 mm` USB-C 供电口
  - **北墙（存储）**：`25 × 10 mm` MicroSD 插拔口 + `90 × 5.0 mm` 插接凸片
  - **东墙（传感器出线）**：2 组 `25 × 20 mm` U 型穿线槽（中心距 `80 mm`）
  - **顶盖面板**：`1.8"` ST7735S TFT 视窗（`31 × 40 mm`，背面 `35.8 × 55.8 mm` PCB 定位框）、`10 mm` 红灯孔（`Ø11.6 mm`，背面 `20.8 × 20.8 mm` 围框）、蜂鸣器音孔与抱箍（`Ø12.6 × 10 mm`），以及盖内防拉扯扎带柱
  - **无物理按键开孔**：已取消 `GPIO21` 物理按键开孔，蜂鸣器消音统一由云端点击触发并由主板回报确认

## 2. 预览与工程图纸

![NODE-01 v2.2 银白红字外壳 3D 四视图](./renders/node01_3d_preview.png)

![NODE-01 v2.2 2D 尺寸核对与热床摆放图](./renders/node01_blueprint_2d.png)

## 3. 目录结构与文件说明

| 路径 | 用途说明 |
| --- | --- |
| `generate_enclosure.py` | CadQuery + Shapely + Trimesh 参数化建模主脚本，可本地生成全部 `.stl`、`.3mf` 及大体积 `.step` |
| `render_and_verify.py` | 网格水密性/尺寸校验脚本，生成 2D 尺寸核对图与 3D 四视图 |
| `render_singlecolor.py` | 单喷嘴 `0.6 mm` 浅凹刻版本预览渲染脚本 |
| `stl/node01_box_bottom.stl` | 第 1 盘：底盒打印模型 |
| `stl/node01_box_lid_dualcolor.3mf` | 第 2 盘：双喷嘴双色顶盖（1 号喷嘴银白，2 号喷嘴正红） |
| `stl/node01_box_lid_main.stl` / `stl/node01_box_lid_accent.stl` | 顶盖双色分体 STL 备用件 |
| `stl/node01_box_lid_singlecolor.stl` | 单喷嘴 `0.6 mm` 浅凹刻顶盖备用件 |
| `docs/打印说明_拓竹X2D切片参数.txt` | 拓竹 Bambu Lab X2D 双喷嘴切片与耗材说明 |
| `docs/打印说明_拓竹X2D单喷嘴版.txt` | 仅用主喷嘴打印的备用参数说明 |

> **关于 `.step` 与交付打包文件**：大体积 `.step` CAD 源文件与打印交付 `.zip` 未直接提交到 Git 历史，以保持仓库轻量；在配置有 `cadquery`、`trimesh`、`shapely`、`numba`、`matplotlib` 的 Python 环境中运行以下脚本即可在本地 `output/` 目录完整复现：
>
> ```bash
> python generate_enclosure.py
> python render_and_verify.py
> python render_singlecolor.py
> ```

## 4. 实物装壳实拍（2026-12-10）

![NODE-01 v2.2 银白红字外壳通电实拍](../../hardware_images/node01_enclosure_powered_front.jpg)

![NODE-01 开盖内部走线实拍](../../hardware_images/node01_internal_wiring_open_box.jpg)

更多实物实拍（含 SANDBOX-01 沙盘实验台全景）见 [hardware_images/README.md](../../hardware_images/README.md)。

## 5. 关联文档

- [NODE-01 主板模块级连接框图、GPIO 映射与实验室电气边界](../../docs/wiring/NODE-01/README.md)
- [实验室硬件实物照片集](../../hardware_images/README.md)
