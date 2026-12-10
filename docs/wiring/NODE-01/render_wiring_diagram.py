"""
Render a high-resolution module-level interconnect diagram for NODE-01
(Lab Competition Prototype: 3.3V TFT, 5V-only SD/LED/Buzzer, no physical button,
cloud-confirmed buzzer mute, and no external protection components).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.font_manager import FontProperties


def _load_cn_font() -> FontProperties:
    candidates = [
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
    ]
    for p in candidates:
        if p.exists():
            return FontProperties(fname=str(p))
    return FontProperties()


def _box(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    lines: list[str],
    fp: FontProperties,
    fc: str = "#FFFFFF",
    ec: str = "#334155",
    lw: float = 1.6,
    ls: str = "-",
    header_fc: str | None = None,
    title_color: str = "#0F172A",
    body_color: str = "#334155",
    title_size: float = 10.5,
    body_size: float = 8.6,
    radius: float = 0.6,
):
    patch = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        linestyle=ls,
        zorder=2,
    )
    ax.add_patch(patch)

    if header_fc:
        hdr_h = min(3.4, h * 0.34)
        hdr = patches.FancyBboxPatch(
            (x, y + h - hdr_h),
            w,
            hdr_h,
            boxstyle=f"round,pad=0,rounding_size={radius}",
            facecolor=header_fc,
            edgecolor=ec,
            linewidth=lw,
            linestyle=ls,
            zorder=3,
        )
        ax.add_patch(hdr)
        ax.text(
            x + w / 2,
            y + h - hdr_h / 2,
            title,
            fontproperties=fp,
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            ha="center",
            va="center",
            zorder=4,
        )
        body_top = y + h - hdr_h - 0.6
        body_bot = y + 0.6
    else:
        ax.text(
            x + w / 2,
            y + h - 1.6,
            title,
            fontproperties=fp,
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            ha="center",
            va="center",
            zorder=4,
        )
        body_top = y + h - 3.1
        body_bot = y + 0.5

    if lines:
        n = len(lines)
        cy_start = (body_top + body_bot) / 2 + (n - 1) * 0.95
        step = min(1.9, (body_top - body_bot) / max(n, 1))
        for i, line in enumerate(lines):
            ly = cy_start - i * step
            ax.text(
                x + w / 2,
                ly,
                line,
                fontproperties=fp,
                fontsize=body_size,
                color=body_color,
                ha="center",
                va="center",
                zorder=4,
            )


def _arrow(
    ax,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: str,
    lw: float = 1.8,
    ls: str = "-",
    style: str = "-|>",
    rad: float = 0.0,
    label: str | None = None,
    label_pos: tuple[float, float] | None = None,
    fp: FontProperties | None = None,
):
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops=dict(
            arrowstyle=style,
            color=color,
            lw=lw,
            linestyle=ls,
            connectionstyle=f"arc3,rad={rad}",
            shrinkA=1,
            shrinkB=1,
        ),
        zorder=3,
    )
    if label and label_pos and fp:
        ax.text(
            label_pos[0],
            label_pos[1],
            label,
            fontproperties=fp,
            fontsize=8.0,
            fontweight="bold",
            color=color,
            ha="center",
            va="center",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor=color, lw=0.8, alpha=0.95),
            zorder=5,
        )


def render_diagram(out_path: Path) -> None:
    fp = _load_cn_font()
    fig, ax = plt.subplots(figsize=(18.5, 10.8), dpi=220)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    # ---- Header & Honest Lab Boundary Banner ----
    ax.text(
        50,
        96.6,
        "智哨防灾 NODE-01 主板模块级连接框图（实验室参赛原型版）",
        fontproperties=fp,
        fontsize=17,
        fontweight="bold",
        color="#0F172A",
        ha="center",
        va="center",
    )
    banner = patches.FancyBboxPatch(
        (3.0, 90.4),
        94.0,
        4.0,
        boxstyle="round,pad=0,rounding_size=0.5",
        facecolor="#FEF3C7",
        edgecolor="#D97706",
        linewidth=1.3,
        zorder=2,
    )
    ax.add_patch(banner)
    ax.text(
        50,
        92.4,
        "实验室阶段实接边界：成品模块直连 · 受控 USB 5V 供电 · 未装配外置电容 / 二极管 / 保险丝 · 无物理按键（改由云端点击消音并由主板回报确认）",
        fontproperties=fp,
        fontsize=9.6,
        fontweight="bold",
        color="#92400E",
        ha="center",
        va="center",
        zorder=3,
    )

    # ==========================================================================
    # LEFT COLUMN: POWER RAILS & SPLITTER
    # ==========================================================================
    ax.text(13.5, 87.3, "一、供电与盒内分线轨", fontproperties=fp, fontsize=11.5, fontweight="bold", color="#1E293B", ha="center")

    _box(
        ax,
        3.0,
        75.5,
        21.0,
        9.6,
        "USB-C 5V 受控输入",
        ["实验室 5V 适配器 / 主机 USB", "西面供电口接入 (无外置保护器件)"],
        fp,
        fc="#FFF1F2",
        ec="#DC2626",
        header_fc="#DC2626",
        title_color="#FFFFFF",
    )

    _box(
        ax,
        3.0,
        52.0,
        21.0,
        19.0,
        "5V 供电轨（按压式分线器）",
        [
            "仅供给以下 3 个 5V 模块：",
            "1) MicroSD 存储模块 (板载LDO)",
            "2) 10mm 高亮红灯模块 (NPN)",
            "3) MH-FMG 蜂鸣器模块 (NPN)",
            "（避免写卡/声光拉跌 3.3V 轨）",
        ],
        fp,
        fc="#FEF2F2",
        ec="#DC2626",
        header_fc="#FEE2E2",
        title_color="#991B1B",
        body_color="#7F1D1D",
    )

    _box(
        ax,
        3.0,
        25.5,
        21.0,
        21.5,
        "3.3V 供电轨（板载稳压输出）",
        [
            "供给以下 3.3V 传感器与屏幕：",
            "1) 坡顶 ICM-42688-P (0x68)",
            "2) 坡脚 ICM-42688-P (0x69)",
            "3) ADS1115 + 3×SEN0193 土壤",
            "4) 1.8 寸 ST7735S TFT (含背光)",
        ],
        fp,
        fc="#ECFDF5",
        ec="#059669",
        header_fc="#D1FAE5",
        title_color="#065F46",
        body_color="#064E3B",
    )

    _box(
        ax,
        3.0,
        9.5,
        21.0,
        11.5,
        "共地与后续外场升级预留",
        [
            "全系统 GND 通过分线器共地",
            "后续定制 PCB / 外场阶段补齐：",
            "防反接二极管 · 自恢复保险丝 · TVS",
        ],
        fp,
        fc="#F8FAFC",
        ec="#64748B",
        ls="--",
        title_color="#334155",
        body_color="#475569",
    )

    # ==========================================================================
    # CENTER COLUMN: ESP32-S3 MCU & CLOUD MUTE LINK
    # ==========================================================================
    ax.text(41.0, 87.3, "二、主控节点与网关云端链路", fontproperties=fp, fontsize=11.5, fontweight="bold", color="#1E293B", ha="center")

    _box(
        ax,
        30.0,
        36.0,
        22.0,
        49.0,
        "ESP32-S3-DevKitC-1 v1.1",
        [
            "模组：WROOM-1 N8R8 (8MB Flash / 8MB PSRAM)",
            "最高引脚依据：node::board (board.hpp)",
            "────────────────────────",
            "I2C (400kHz)：SDA=GPIO8  SCL=GPIO9",
            "IMU 中断：TOP=GPIO4  TOE=GPIO5",
            "SDSPI (SPI2)：CS=10 MOSI=11 SCLK=12 MISO=13",
            "TFT (SPI3)：SCLK=1 MOSI=2 CS=40 DC=41 RST=42",
            "声光输出：BUZZER=GPIO6  LED=GPIO14 (Active-H)",
            "────────────────────────",
            "GPIO21 物理按键：未接入（已取消物理按键设计）",
            "LoRa E220 (7/15/16/17/18)：高阻预留未装配",
            "禁占脚：35-37 / 0,3,45,46 / 19-20 / 43-44",
        ],
        fp,
        fc="#EFF6FF",
        ec="#1D4ED8",
        lw=2.0,
        header_fc="#1D4ED8",
        title_color="#FFFFFF",
        body_color="#1E3A8A",
        body_size=8.4,
    )

    _box(
        ax,
        29.0,
        9.5,
        24.0,
        21.0,
        "Wi-Fi / MQTT <-> 网关 3.1 <-> 华为云",
        [
            "2.4 GHz 热点局域网 MQTT (zhifang.telemetry.v2)",
            "Windows 现场网关 3.1 (bbolt 队列 + 多上行)",
            "────────────────────────",
            "云端蜂鸣器提醒与按次消音闭环：",
            "网页点击消音 → 网关下发命令(8s有效) →",
            "主板关闭 GPIO6 并回报同号确认 → 网页显示「主板已消音」",
        ],
        fp,
        fc="#F0F9FF",
        ec="#0284C7",
        lw=1.7,
        header_fc="#0284C7",
        title_color="#FFFFFF",
        body_color="#0C4A6E",
        body_size=8.2,
    )

    # ==========================================================================
    # RIGHT COLUMN: PERIPHERAL MODULES
    # ==========================================================================
    ax.text(79.0, 87.3, "三、实接外设模块（按总线与电源轨划分）", fontproperties=fp, fontsize=11.5, fontweight="bold", color="#1E293B", ha="center")

    # Group 1: I2C Sensors (3.3V)
    i2c_group = patches.FancyBboxPatch(
        (59.0, 58.0),
        38.5,
        27.0,
        boxstyle="round,pad=0,rounding_size=0.6",
        facecolor="#F0FDF4",
        edgecolor="#16A34A",
        linewidth=1.4,
        zorder=1,
    )
    ax.add_patch(i2c_group)
    ax.text(
        78.25,
        83.2,
        "I2C 总线 (GPIO8 SDA · GPIO9 SCL) · 3.3V 供电",
        fontproperties=fp,
        fontsize=9.5,
        fontweight="bold",
        color="#166534",
        ha="center",
        va="center",
        zorder=2,
    )

    _box(
        ax,
        60.5,
        72.0,
        17.0,
        9.5,
        "坡顶 IMU (ICM-42688-P)",
        ["I2C 地址：0x68 (3.3V)", "INT1 = GPIO4 · ODR 100Hz"],
        fp,
        fc="#FFFFFF",
        ec="#16A34A",
        title_size=9.2,
        body_size=8.1,
    )
    _box(
        ax,
        79.0,
        72.0,
        17.0,
        9.5,
        "坡脚 IMU (ICM-42688-P)",
        ["I2C 地址：0x69 (3.3V)", "INT1 = GPIO5 · AD0=HIGH"],
        fp,
        fc="#FFFFFF",
        ec="#16A34A",
        title_size=9.2,
        body_size=8.1,
    )
    _box(
        ax,
        60.5,
        59.5,
        35.5,
        10.5,
        "ADS1115 16位 ADC (0x48 · 3.3V) → 3×SEN0193 土壤湿度探针",
        [
            "A0 = 坡顶土壤   |   A1 = 坡中土壤   |   A2 = 坡脚土壤   |   A3 预留",
            "探针由 3.3V 供电（PGA = ±4096 mV）；东面双传感器U口引出至沙盘",
        ],
        fp,
        fc="#FFFFFF",
        ec="#16A34A",
        title_size=9.2,
        body_size=8.1,
    )

    # Group 2: TFT Display (SPI3, 3.3V)
    _box(
        ax,
        59.0,
        44.5,
        38.5,
        11.5,
        "1.8 寸 ST7735S 彩屏模块 (SPI3 · 128×160 · 3.3V 供电含背光)",
        [
            "SCLK=GPIO1 · MOSI=GPIO2 · CS=GPIO40 · DC=GPIO41 · RST=GPIO42 (10 MHz)",
            "VCC 与 BLK 背光均接 3.3V 轨；实时显示相对倾角、三路土壤湿润度与告警来源",
        ],
        fp,
        fc="#EFF6FF",
        ec="#2563EB",
        header_fc="#DBEAFE",
        title_color="#1E40AF",
        body_color="#1E3A8A",
        title_size=9.5,
        body_size=8.2,
    )

    # Group 3: MicroSD (SPI2, 5V)
    _box(
        ax,
        59.0,
        31.5,
        38.5,
        11.0,
        "MicroSD 卡存储模块 (SDSPI · 板载LDO · 5V 供电 / 3.3V 逻辑)",
        [
            "CS=GPIO10 · MOSI=GPIO11 · SCLK=GPIO12 · MISO=GPIO13 (SanDisk SK64G @ 1 MHz)",
            "由 5V 轨独立供电；北面 SD 开窗插拔，保留离线原始 CSV 记录",
        ],
        fp,
        fc="#FEF2F2",
        ec="#DC2626",
        header_fc="#FEE2E2",
        title_color="#991B1B",
        body_color="#7F1D1D",
        title_size=9.5,
        body_size=8.2,
    )

    # Group 4: Buzzer & LED (5V NPN)
    _box(
        ax,
        59.0,
        18.0,
        18.5,
        11.5,
        "MH-FMG 有源蜂鸣器",
        [
            "信号：GPIO6 (Active-HIGH)",
            "供电：5V 轨 (内置 NPN 驱动)",
            "支持云端按次消音与回报",
        ],
        fp,
        fc="#FEF2F2",
        ec="#DC2626",
        header_fc="#FEE2E2",
        title_color="#991B1B",
        body_color="#7F1D1D",
        title_size=9.3,
        body_size=8.1,
    )
    _box(
        ax,
        79.0,
        18.0,
        18.5,
        11.5,
        "10mm 高亮红灯模块",
        [
            "信号：GPIO14 (Active-HIGH)",
            "供电：5V 轨 (S8050 NPN)",
            "2026-12-06 实测验证极性",
        ],
        fp,
        fc="#FEF2F2",
        ec="#DC2626",
        header_fc="#FEE2E2",
        title_color="#991B1B",
        body_color="#7F1D1D",
        title_size=9.3,
        body_size=8.1,
    )

    # Group 5: Reserved Unmounted
    _box(
        ax,
        59.0,
        6.5,
        38.5,
        9.5,
        "V2 扩展预留（实验室阶段未装配 / 固件高阻隔离）",
        [
            "LoRa E220 远距离链路：AUX=GPIO7 · M0=15 · M1=16 · TX=17 · RX=18 (输入高阻)",
            "物理按键 USER_BUTTON (GPIO21)：已取消接入，统一采用云端网关双向确认消音",
        ],
        fp,
        fc="#F1F5F9",
        ec="#64748B",
        ls="--",
        title_color="#334155",
        body_color="#475569",
        title_size=9.3,
        body_size=8.1,
    )

    # ==========================================================================
    # ARROWS / CONNECTIONS
    # ==========================================================================
    # USB-C 5V -> MCU & 5V Rail
    _arrow(ax, 24.0, 80.3, 30.0, 80.3, "#DC2626", lw=2.2, label="5V VBUS", label_pos=(27.0, 82.2), fp=fp)
    _arrow(ax, 13.5, 75.5, 13.5, 71.0, "#DC2626", lw=2.2)

    # MCU 3.3V -> 3.3V Rail
    _arrow(ax, 30.0, 41.0, 24.0, 41.0, "#059669", lw=2.2, label="3.3V", label_pos=(27.0, 42.8), fp=fp)

    # MCU <-> Gateway/Cloud
    _arrow(ax, 41.0, 36.0, 41.0, 30.5, "#0284C7", lw=2.0, style="<->")

    # MCU <-> Peripheral Bus Groups
    _arrow(ax, 52.0, 72.0, 59.0, 72.0, "#16A34A", lw=2.1, style="<->", label="I2C+INT", label_pos=(55.5, 74.0), fp=fp)
    _arrow(ax, 52.0, 50.2, 59.0, 50.2, "#2563EB", lw=2.1, style="-|>", label="SPI3", label_pos=(55.5, 52.2), fp=fp)
    _arrow(ax, 52.0, 37.0, 59.0, 37.0, "#DC2626", lw=2.1, style="<->", label="SDSPI", label_pos=(55.5, 39.0), fp=fp)
    _arrow(ax, 52.0, 39.0, 59.0, 24.0, "#DC2626", lw=1.8, style="-|>", rad=-0.12, label="GPIO6/14", label_pos=(55.3, 28.5), fp=fp)
    _arrow(ax, 52.0, 36.5, 59.0, 11.5, "#64748B", lw=1.4, ls="--", style="-|>", rad=-0.16)

    # Footer Power Legend
    ax.text(
        50,
        2.5,
        "图例：红色表示 5V 供电/5V 负载模块（仅 MicroSD、10mm 红灯、MH-FMG 蜂鸣器） | 绿色表示 3.3V 传感器与 I2C | 蓝色表示 SPI3 显示与云端通信 | 虚线表示未装配预留接口",
        fontproperties=fp,
        fontsize=8.6,
        color="#475569",
        ha="center",
        va="center",
    )

    plt.tight_layout(pad=0.6)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(out_path), dpi=220)
    plt.close(fig)
    print(f"Saved module interconnect diagram: {out_path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Render NODE-01 module interconnect diagram")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "figures" / "node01_module_interconnect.png",
        help="Output PNG path",
    )
    args = parser.parse_args()
    render_diagram(args.out)


if __name__ == "__main__":
    main()
