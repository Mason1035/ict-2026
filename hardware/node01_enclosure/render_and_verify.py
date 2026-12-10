"""
Mesh verification, 2D engineering blueprint, and 4-view 3D Z-buffer renderer
with direct 3D-projected dimension callouts for NODE-01 enclosure v2.0.
"""

from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.font_manager import FontProperties
import numpy as np
from numba import njit
from PIL import Image
import trimesh

from generate_enclosure import PARAMS


# ==============================================================================
# 1. VERIFY EXPORTED STLS & 3MF
# ==============================================================================
def verify_meshes(out_dir: Path) -> dict[str, trimesh.Trimesh]:
    files = {
        "box": out_dir / "node01_box_bottom.stl",
        "lid_main": out_dir / "node01_box_lid_main.stl",
        "lid_accent": out_dir / "node01_box_lid_accent.stl",
        "lid_mono": out_dir / "node01_box_lid_singlecolor.stl",
    }
    meshes = {}
    print("=== MESH VERIFICATION (v2.0) ===", flush=True)
    for key, path in files.items():
        assert path.exists(), f"Missing STL: {path}"
        m = trimesh.load(str(path), force="mesh")
        assert isinstance(m, trimesh.Trimesh), f"{key} is not a Trimesh"
        b = m.bounds
        ext = m.extents
        print(
            f"  {path.name:30s} | tris={len(m.faces):6d} | watertight={str(m.is_watertight):5s} "
            f"| winding={str(m.is_winding_consistent):5s} "
            f"| extents=({ext[0]:.2f}, {ext[1]:.2f}, {ext[2]:.2f}) "
            f"| z=[{b[0,2]:.2f}, {b[1,2]:.2f}]",
            flush=True,
        )
        assert m.is_watertight, f"FAIL: {path.name} is NOT watertight!"
        meshes[key] = m

    # Verify print-orientation bounds against X2D dual-nozzle limits (235.5 x 256 x 260)
    bb_box = meshes["box"].bounds
    ext_box = meshes["box"].extents
    assert abs(ext_box[0] - 224.0) < 0.2 and abs(ext_box[1] - 240.0) < 0.2
    # Protruding N/S tabs reach Z=95.0 mm
    assert abs(bb_box[0, 2] - 0.0) < 0.05 and abs(bb_box[1, 2] - 95.0) < 0.2
    assert ext_box[0] < 235.5 and ext_box[1] < 256.0

    bb_lid = meshes["lid_main"].bounds
    ext_lid = meshes["lid_main"].extents
    assert abs(ext_lid[0] - 224.0) < 0.2 and abs(ext_lid[1] - 240.0) < 0.2
    # lid_t (3.2) + buz_cradle_h (10.0) = 13.2 mm
    assert abs(bb_lid[0, 2] - 0.0) < 0.05 and abs(bb_lid[1, 2] - 13.2) < 0.2

    bb_acc = meshes["lid_accent"].bounds
    assert abs(bb_acc[0, 2] - 0.0) < 0.05 and abs(bb_acc[1, 2] - 0.8) < 0.05
    assert bb_acc[0, 0] >= bb_lid[0, 0] - 0.05 and bb_acc[1, 0] <= bb_lid[1, 0] + 0.05
    assert bb_acc[0, 1] >= bb_lid[0, 1] - 0.05 and bb_acc[1, 1] <= bb_lid[1, 1] + 0.05

    p_3mf = out_dir / "node01_box_lid_dualcolor.3mf"
    assert p_3mf.exists(), f"Missing 3MF: {p_3mf}"
    with zipfile.ZipFile(p_3mf, "r") as zf:
        names = zf.namelist()
        assert "[Content_Types].xml" in names
        assert "_rels/.rels" in names
        assert "3D/3dmodel.model" in names
        root = ET.fromstring(zf.read("3D/3dmodel.model"))
        ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
        objs = root.findall(".//m:object", ns)
        assert len(objs) == 3, f"Expected 3 objects in 3MF, got {len(objs)}"
        for o in objs[:2]:
            tris = o.findall(".//m:triangle", ns)
            assert len(tris) > 0, f"Empty mesh in 3MF object {o.attrib.get('name')}"
        print(f"  {p_3mf.name:30s} | valid ZIP & XML | objects={len(objs)} | OK", flush=True)
    return meshes


# ==============================================================================
# 2. 2D ENGINEERING BLUEPRINT (4-PANEL WITH CARDINAL COMPASS & EXACT SPECS)
# ==============================================================================
def draw_dim_h(ax, x1, x2, y, label, fp, offset=0.0, color="#154C99"):
    ax.annotate("", xy=(x1, y), xytext=(x2, y), arrowprops=dict(arrowstyle="<->", color=color, lw=1.1))
    ax.plot([x1, x1], [y - 2, y + 2], color=color, lw=0.8)
    ax.plot([x2, x2], [y - 2, y + 2], color=color, lw=0.8)
    ax.text((x1 + x2) / 2, y + offset, label, ha="center", va="bottom" if offset >= 0 else "top",
            fontsize=8.2, color=color, fontproperties=fp,
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.88))


def draw_dim_v(ax, x, y1, y2, label, fp, offset=2.5, color="#154C99"):
    ax.annotate("", xy=(x, y1), xytext=(x, y2), arrowprops=dict(arrowstyle="<->", color=color, lw=1.1))
    ax.plot([x - 2, x + 2], [y1, y1], color=color, lw=0.8)
    ax.plot([x - 2, x + 2], [y2, y2], color=color, lw=0.8)
    ax.text(x + offset, (y1 + y2) / 2, label, ha="left" if offset >= 0 else "right", va="center",
            rotation=90, fontsize=8.2, color=color, fontproperties=fp,
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.88))


def draw_compass_labels(ax, L, W, fp):
    """Draw N / S / W / E cardinal markers around a top-down panel."""
    kw = dict(fontproperties=fp, fontsize=8.5, fontweight="bold", color="#475569",
              bbox=dict(boxstyle="round,pad=0.18", facecolor="#E2E8F0", edgecolor="#94A3B8", lw=0.7))
    ax.text(L / 2, W + 20, "北 (North)", ha="center", va="center", **kw)
    ax.text(L / 2, -31, "南 (South)", ha="center", va="center", **kw)
    ax.text(-30, W / 2, "西\n(W)", ha="center", va="center", **kw)
    ax.text(L + 30, W / 2, "东\n(E)", ha="center", va="center", **kw)


def generate_blueprint_2d(p: dict, out_path: Path) -> None:
    fp_cn = FontProperties(fname=r"C:\Windows\Fonts\msyh.ttc")
    fp_en = FontProperties(fname=p["font_en"])

    fig, axes = plt.subplots(2, 2, figsize=(18.5, 14.0), dpi=220)
    fig.patch.set_facecolor("#F8FAFC")
    fig.suptitle(
        "智哨防灾 NODE-01 — v2.2 银白红字双色外壳 · 东西南北开孔与实测尺寸核对图",
        fontproperties=fp_cn, fontsize=15, fontweight="bold", y=0.975, color="#0F172A"
    )

    L, W, H = p["outer_l"], p["outer_w"], p["outer_h"]
    box_h = H - p["lid_t"]
    accent_red = "#C81E1E"
    white_lid = "#ECEFF4"

    # ---- Panel (A): Top Lid Front View ----
    ax = axes[0, 0]
    ax.set_title("(A) 顶盖正面视图（银白外壳+红色字框 · 实测TFT/LED开孔 + 南北插缝）", fontproperties=fp_cn, fontsize=11.5, pad=10, color="#0F172A")
    ax.set_xlim(-44, L + 44)
    ax.set_ylim(-40, W + 30)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.35)
    draw_compass_labels(ax, L, W, fp_cn)

    ax.add_patch(patches.FancyBboxPatch(
        (0, 0), L, W, boxstyle=f"round,pad=0,rounding_size={p['corner_r']}",
        facecolor=white_lid, edgecolor="#475569", linewidth=1.8
    ))

    # Red graphics
    ax.add_patch(patches.FancyBboxPatch((141, 175), 76, 24, boxstyle="round,pad=0,rounding_size=4.5",
                                        facecolor="none", edgecolor=accent_red, linewidth=2.2))
    ax.plot([16, 224], [166, 166], color=accent_red, lw=2.0)
    ax.add_patch(patches.FancyBboxPatch((24, 26), 100, 132, boxstyle="round,pad=0,rounding_size=6",
                                        facecolor="none", edgecolor=accent_red, linewidth=1.8))
    ax.add_patch(patches.FancyBboxPatch((53.5, 67), 41, 50, boxstyle="round,pad=0,rounding_size=2.5",
                                        facecolor="none", edgecolor=accent_red, linewidth=1.5))
    ax.add_patch(patches.FancyBboxPatch((138, 26), 82, 132, boxstyle="round,pad=0,rounding_size=6",
                                        facecolor="none", edgecolor=accent_red, linewidth=1.8))
    ax.add_patch(patches.Circle((p["led_cx"], p["led_cy"]), 8.6, facecolor="none", edgecolor=accent_red, linewidth=2.0))

    ax.text(68, 195, "智哨防灾", fontproperties=fp_cn, fontsize=15, fontweight="bold", color=accent_red, ha="center", va="center")
    ax.text(68, 177.5, "滑坡监测终端", fontproperties=fp_cn, fontsize=9, fontweight="bold", color=accent_red, ha="center", va="center")
    ax.text(179, 187, "NODE-01", fontproperties=fp_en, fontsize=12, color=accent_red, ha="center", va="center")
    ax.text(74, 138, "1.8\" TFT DISPLAY", fontproperties=fp_en, fontsize=6.8, color=accent_red, ha="center", va="center")
    ax.text(74, 42, "状态显示", fontproperties=fp_cn, fontsize=9, fontweight="bold", color=accent_red, ha="center", va="center")
    ax.text(179, 102, "ALARM", fontproperties=fp_en, fontsize=8.5, color=accent_red, ha="center", va="center")
    ax.text(179, 42, "BUZZER", fontproperties=fp_en, fontsize=8.5, color=accent_red, ha="center", va="center")
    ax.text(16.5, p["west_pwr_y"], "◄ POWER", fontproperties=fp_en, fontsize=5.8, color=accent_red, ha="center", va="center", rotation=90)
    ax.text(p["north_sd_x"], 212.5, "▲ SD", fontproperties=fp_en, fontsize=6.0, color=accent_red, ha="center", va="center")
    for idx, ey in enumerate(p["east_unotch_ys"], 1):
        ax.text(226.5, ey, f"SENS-{idx} ►", fontproperties=fp_en, fontsize=5.6, color=accent_red, ha="center", va="center", rotation=90)

    # N/S Tab through-slots (60.8 x 3.6)
    ax.add_patch(patches.Rectangle((L / 2 - p["slot_w"] / 2, p["slot_center_inset"] - p["slot_t"] / 2),
                                   p["slot_w"], p["slot_t"], facecolor="#64748B", edgecolor="#0F172A", lw=1.2))
    ax.add_patch(patches.Rectangle((L / 2 - p["slot_w"] / 2, W - p["slot_center_inset"] - p["slot_t"] / 2),
                                   p["slot_w"], p["slot_t"], facecolor="#64748B", edgecolor="#0F172A", lw=1.2))

    # TFT cutout + silver bezel + PCB dashed outlines
    ax.add_patch(patches.Rectangle(
        (p["tft_cx"] - p["tft_win_w"] / 2, p["tft_cy"] - p["tft_win_h"] / 2),
        p["tft_win_w"], p["tft_win_h"], facecolor="#0F172A", edgecolor="#475569", lw=1.2
    ))
    ax.add_patch(patches.Rectangle(
        (p["tft_cx"] - p["tft_silver_w"] / 2, p["tft_cy"] - p["tft_silver_h"] / 2),
        p["tft_silver_w"], p["tft_silver_h"], facecolor="none", edgecolor="#94A3B8", lw=0.9, ls=":"
    ))
    ax.add_patch(patches.Rectangle(
        (p["tft_pcb_cx"] - p["tft_pcb_w"] / 2, p["tft_pcb_cy"] - p["tft_pcb_h"] / 2),
        p["tft_pcb_w"], p["tft_pcb_h"], facecolor="none", edgecolor="#0284C7", lw=1.0, ls="--"
    ))

    # LED hole + 20x20 square PCB dashed outline
    ax.add_patch(patches.Circle((p["led_cx"], p["led_cy"]), p["led_hole_d"] / 2, facecolor="#DC2626", edgecolor="#7F1D1D", lw=1.0))
    ax.add_patch(patches.Rectangle(
        (p["led_cx"] - p["led_pcb_size"] / 2, p["led_cy"] - p["led_pcb_size"] / 2),
        p["led_pcb_size"], p["led_pcb_size"], facecolor="none", edgecolor="#DC2626", lw=0.9, ls="--"
    ))

    # Buzzer grille
    ax.add_patch(patches.Circle((p["buz_cx"], p["buz_cy"]), 1.6, facecolor="#1E293B"))
    for k in range(6):
        ang = np.deg2rad(k * 60)
        ax.add_patch(patches.Circle((p["buz_cx"] + 5.5 * np.cos(ang), p["buz_cy"] + 5.5 * np.sin(ang)), 1.4, facecolor="#1E293B"))
    for k in range(12):
        ang = np.deg2rad(k * 30)
        ax.add_patch(patches.Circle((p["buz_cx"] + 9.5 * np.cos(ang), p["buz_cy"] + 9.5 * np.sin(ang)), 1.1, facecolor="#1E293B"))

    draw_dim_h(ax, 0, L, W + 8, f"外长 {L:.0f} mm (R10)", fp_cn, offset=1.2)
    draw_dim_v(ax, L + 9, 0, W, f"外宽 {W:.0f} mm", fp_cn, offset=2.0)
    ax.annotate("视窗 31×40 mm\n(银框34.5×46 / PCB35×55)", xy=(58, 72), xytext=(34, -15),
                fontproperties=fp_cn, fontsize=7.6, color="#0284C7",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#BAE6FD", alpha=0.92),
                arrowprops=dict(arrowstyle="->", color="#0284C7", lw=1.0))
    ax.annotate("Ø11.6 LED孔\n(背面20×20方形围框)", xy=(184.5, 127), xytext=(154, 146),
                fontproperties=fp_cn, fontsize=7.6, color="#B91C1C",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#FCA5A5", alpha=0.92),
                arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.0))
    ax.annotate("盖插缝 90.8×5.8 mm\n(北/南各1道)", xy=(165, 216.9), xytext=(164, 203),
                fontproperties=fp_cn, fontsize=7.6, color="#0F172A",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="#F1F5F9", edgecolor="#94A3B8", alpha=0.92),
                arrowprops=dict(arrowstyle="->", color="#0F172A", lw=1.0))

    # ---- Panel (B): Bottom Box Top-Down Layout ----
    ax = axes[0, 1]
    ax.set_title("(B) 底盒俯视布局（纯平滑底面无栅栏 + 西供电/北SD/东双U口/南北凸片）", fontproperties=fp_cn, fontsize=11.5, pad=10, color="#0F172A")
    ax.set_xlim(-46, L + 46)
    ax.set_ylim(-40, W + 30)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.35)
    draw_compass_labels(ax, L, W, fp_cn)

    ax.add_patch(patches.FancyBboxPatch((0, 0), L, W, boxstyle=f"round,pad=0,rounding_size={p['corner_r']}",
                                        facecolor="#CBD5E1", edgecolor="#0F172A", lw=1.5))
    ax.add_patch(patches.FancyBboxPatch((3, 3), L - 6, W - 6, boxstyle=f"round,pad=0,rounding_size={p['corner_r']-3}",
                                        facecolor="#F8FAFC", edgecolor="#475569", lw=1.0))

    ax.text(142, 112, "纯平滑底面\n234 × 218 mm\n（无栅栏 / 无螺柱）", fontproperties=fp_cn, fontsize=10,
            ha="center", va="center", color="#64748B",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#F1F5F9", edgecolor="#CBD5E1", ls="--"))

    # Reference dashed motherboard placement along West-middle
    ax.add_patch(patches.Rectangle((6, 73), 66, 78, facecolor="#16A34A", alpha=0.14, edgecolor="#15803D", lw=1.2, ls="--"))
    ax.text(39, 112, "主板参考位\n(左侧中部)\nUART朝北↑\n供电朝西←", fontproperties=fp_cn, fontsize=8, ha="center", va="center", color="#14532D")

    # N/S Protruding wall tabs (60 x 2.8 mm)
    ax.add_patch(patches.Rectangle((L / 2 - p["tab_w"] / 2, p["tab_inset"]), p["tab_w"], p["tab_t"],
                                   facecolor=accent_red, edgecolor="#0F172A", lw=1.0))
    ax.add_patch(patches.Rectangle((L / 2 - p["tab_w"] / 2, W - p["tab_inset"] - p["tab_t"]), p["tab_w"], p["tab_t"],
                                   facecolor=accent_red, edgecolor="#0F172A", lw=1.0))
    ax.annotate("盒身凸片 90×5.0×高3.2\n(南北各1片，插入顶盖缝隙)", xy=(135, W - 7.1), xytext=(146, 182),
                fontproperties=fp_cn, fontsize=7.8, color=accent_red,
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.9),
                arrowprops=dict(arrowstyle="->", color=accent_red))

    # West power cutout
    ax.add_patch(patches.Rectangle((-2, p["west_pwr_y"] - p["west_pwr_w"] / 2), 6, p["west_pwr_w"], facecolor="#DC2626"))
    ax.annotate("西面供电口\n24×18 mm", xy=(0, p["west_pwr_y"]), xytext=(-44, 152),
                fontproperties=fp_cn, fontsize=7.8, color="#DC2626",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.9),
                arrowprops=dict(arrowstyle="->", color="#DC2626"))

    # North SD slot
    ax.add_patch(patches.Rectangle((p["north_sd_x"] - p["north_sd_w"] / 2, W - 4), p["north_sd_w"], 6, facecolor="#2563EB"))
    ax.annotate("北面SD口\n25×10 mm", xy=(p["north_sd_x"], W), xytext=(10, 190),
                fontproperties=fp_cn, fontsize=7.8, color="#1D4ED8",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.9),
                arrowprops=dict(arrowstyle="->", color="#1D4ED8"))

    # East dual U-notches
    for idx, ey in enumerate(p["east_unotch_ys"], 1):
        ax.add_patch(patches.Rectangle((L - 4, ey - p["unotch_w"] / 2), 6, p["unotch_w"], facecolor="#EA580C"))
    ax.annotate("东面双传感器U口\n各 25×20 (间距80)", xy=(L, 152), xytext=(156, 148),
                fontproperties=fp_cn, fontsize=7.8, color="#C2410C",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.9),
                arrowprops=dict(arrowstyle="->", color="#C2410C"))

    draw_dim_h(ax, 3, L - 3, -9, f"内腔净长 {L-6:.0f} mm (壁厚3.0)", fp_cn, offset=-7)

    # ---- Panel (C): West, North & East Wall Elevations ----
    ax = axes[1, 0]
    ax.set_title("(C) 西墙(供电) · 北墙(SD+凸片) · 东墙(双传感器U口) 正视图", fontproperties=fp_cn, fontsize=11.5, pad=10, color="#0F172A")
    ax.set_xlim(-38, W + L + W + 115)
    ax.set_ylim(-24, H + 32)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.35)

    # 1. West wall (0..W)
    ax.add_patch(patches.Rectangle((0, 0), W, box_h, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.3))
    ax.add_patch(patches.Rectangle((0, box_h), W, p["lid_t"], facecolor=white_lid, edgecolor="#0F172A", lw=1.3))
    ax.add_patch(patches.FancyBboxPatch(
        (p["west_pwr_y"] - p["west_pwr_w"] / 2, p["west_pwr_z"] - p["west_pwr_h"] / 2),
        p["west_pwr_w"], p["west_pwr_h"], boxstyle=f"round,pad=0,rounding_size={p['west_pwr_r']}",
        facecolor="#0F172A", edgecolor="#DC2626", lw=1.4
    ))
    ax.text(W / 2, -14, "西墙 (W): 供电口 24×18", fontproperties=fp_cn, fontsize=8.8, ha="center")
    draw_dim_h(ax, p["west_pwr_y"] - 12, p["west_pwr_y"] + 12, 34, "24×18", fp_cn, offset=1.5, color="#DC2626")
    draw_dim_v(ax, -14, 0, H, f"总高 {H:.0f}", fp_cn, offset=-12)

    # 2. North wall (x0 .. x0+L)
    x_n = W + 36
    ax.add_patch(patches.Rectangle((x_n, 0), L, box_h, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.3))
    ax.add_patch(patches.Rectangle((x_n, box_h), L, p["lid_t"], facecolor=white_lid, edgecolor="#0F172A", lw=1.3))
    # North protruding tab visible in slot (60 x 3.2)
    ax.add_patch(patches.Rectangle((x_n + L / 2 - p["tab_w"] / 2, box_h), p["tab_w"], p["tab_h"],
                                   facecolor=accent_red, edgecolor="#0F172A", lw=1.0))
    # North SD cutout
    ax.add_patch(patches.FancyBboxPatch(
        (x_n + p["north_sd_x"] - p["north_sd_w"] / 2, p["north_sd_z"] - p["north_sd_h"] / 2),
        p["north_sd_w"], p["north_sd_h"], boxstyle=f"round,pad=0,rounding_size={p['north_sd_r']}",
        facecolor="#0F172A", edgecolor="#1D4ED8", lw=1.4
    ))
    ax.text(x_n + L / 2, -14, "北墙 (N): SD卡口 25×10 + 90mm凸片", fontproperties=fp_cn, fontsize=8.8, ha="center")
    draw_dim_h(ax, x_n + p["north_sd_x"] - 12.5, x_n + p["north_sd_x"] + 12.5, 24, "25×10", fp_cn, offset=1.5, color="#1D4ED8")
    draw_dim_h(ax, x_n + L / 2 - 45, x_n + L / 2 + 45, H + 8, "凸片宽90×高3.2", fp_cn, offset=1.5, color=accent_red)

    # 3. East wall (x_e .. x_e+W)
    x_e = x_n + L + 36
    ax.add_patch(patches.Rectangle((x_e, 0), W, box_h, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.3))
    u_bot = box_h - p["unotch_d"]
    ur = p["unotch_r"]
    for ey in p["east_unotch_ys"]:
        ax.add_patch(patches.FancyBboxPatch(
            (x_e + ey - p["unotch_w"] / 2, u_bot), p["unotch_w"], p["unotch_d"] + ur,
            boxstyle=f"round,pad=0,rounding_size={ur}", facecolor="#FFFFFF", edgecolor="#EA580C", lw=1.4
        ))
    ax.add_patch(patches.Rectangle((x_e - 2, box_h), W + 4, p["lid_t"] + ur + 2, facecolor="#F8FAFC", edgecolor="none"))
    ax.add_patch(patches.Rectangle((x_e, box_h), W, p["lid_t"], facecolor=white_lid, edgecolor="#0F172A", lw=1.3))
    ax.text(x_e + W / 2, -14, "东墙 (E): 2× 传感器U口 (各25×20)", fontproperties=fp_cn, fontsize=8.8, ha="center")
    draw_dim_h(ax, x_e + 72, x_e + 152, u_bot - 12, "间距 80 mm", fp_cn, offset=-9, color="#EA580C")

    # ---- Panel (D): Bambu Lab X2D Plate Fit Check ----
    ax = axes[1, 1]
    ax.set_title("(D) 拓竹 Bambu Lab X2D 热床摆放核对 (旋转90°双喷嘴安全区)", fontproperties=fp_cn, fontsize=11.5, pad=10, color="#0F172A")
    ax.set_xlim(-18, 286)
    ax.set_ylim(-18, 278)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.35)

    ax.add_patch(patches.Rectangle((0, 0), 256, 256, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.8))
    ax.add_patch(patches.Rectangle((0, 0), 235.5, 256, facecolor="#DCFCE7", edgecolor="#16A34A", lw=1.4, ls="--"))
    ax.add_patch(patches.Rectangle((235.5, 0), 20.5, 256, facecolor="#FEE2E2", edgecolor="#DC2626", lw=1.0, hatch="///"))
    ax.text(245.75, 128, "副喷嘴不可达区 (20.5 mm)", fontproperties=fp_cn, fontsize=8, rotation=90, ha="center", va="center", color="#991B1B",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.88))

    px0, py0 = 117.75 - W / 2, 128 - L / 2
    ax.add_patch(patches.FancyBboxPatch((px0 - 5, py0 - 5), W + 10, L + 10,
                                        boxstyle="round,pad=0,rounding_size=12",
                                        facecolor="none", edgecolor="#2563EB", lw=1.2, ls=":"))
    ax.add_patch(patches.FancyBboxPatch((px0, py0), W, L,
                                        boxstyle=f"round,pad=0,rounding_size={p['corner_r']}",
                                        facecolor=white_lid, alpha=0.95, edgecolor=accent_red, lw=2.2))
    ax.text(117.75, 128, "NODE-01 v2.2 (旋转90°)\nX_bed = 224.0 mm (≤235.5)\nY_bed = 240.0 mm (≤256.0)\n含 5 mm Brim 安全居内",
            fontproperties=fp_cn, fontsize=9.5, ha="center", va="center", color="#0F172A")

    draw_dim_h(ax, 0, 235.5, 263, "X2D 双喷嘴交集宽 235.5 mm", fp_cn, offset=1.5, color="#15803D")
    draw_dim_v(ax, 266, 0, 256, "X2D 热床深 256 mm", fp_cn, offset=2.5, color="#0F172A")

    plt.tight_layout(rect=[0, 0.01, 1, 0.955])
    fig.savefig(str(out_path), dpi=220)
    plt.close(fig)
    print(f"Saved 2D blueprint: {out_path}", flush=True)


# ==============================================================================
# 3. FAST NUMBA Z-BUFFER 3D RENDERER + DIRECT 3D DIMENSION CALLOUTS
# ==============================================================================
@njit(cache=True)
def _rasterize_tris(
    v0x, v0y, v0z, v1x, v1y, v1z, v2x, v2y, v2z,
    cr, cg, cb, zbuf, img, W, H
):
    n = v0x.shape[0]
    for i in range(n):
        ax, ay, az = v0x[i], v0y[i], v0z[i]
        bx, by, bz = v1x[i], v1y[i], v1z[i]
        cx, cy, cz = v2x[i], v2y[i], v2z[i]

        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if area <= 1e-6:
            continue

        minx = int(max(0, np.floor(min(ax, bx, cx))))
        maxx = int(min(W - 1, np.ceil(max(ax, bx, cx))))
        miny = int(max(0, np.floor(min(ay, by, cy))))
        maxy = int(min(H - 1, np.ceil(max(ay, by, cy))))

        inv_area = 1.0 / area
        r_val, g_val, b_val = cr[i], cg[i], cb[i]

        for py in range(miny, maxy + 1):
            py_c = py + 0.5
            for px in range(minx, maxx + 1):
                px_c = px + 0.5
                w0 = ((bx - px_c) * (cy - py_c) - (by - py_c) * (cx - px_c)) * inv_area
                w1 = ((cx - px_c) * (ay - py_c) - (cy - py_c) * (ax - px_c)) * inv_area
                w2 = 1.0 - w0 - w1
                if w0 >= -1e-4 and w1 >= -1e-4 and w2 >= -1e-4:
                    z = w0 * az + w1 * bz + w2 * cz
                    if z > zbuf[py, px]:
                        zbuf[py, px] = z
                        img[py, px, 0] = r_val
                        img[py, px, 1] = g_val
                        img[py, px, 2] = b_val


def _rot_z(deg: float) -> np.ndarray:
    a = np.deg2rad(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _rot_x(deg: float) -> np.ndarray:
    a = np.deg2rad(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def _transform_mesh_to_assembled(mesh: trimesh.Trimesh, is_lid: bool, H: float) -> tuple[np.ndarray, np.ndarray]:
    """Undo print transform so mesh is back in centered assembled frame: X∈[-120,120], Y∈[-112,112], Z∈[0,95]."""
    v = mesh.vertices.copy()
    v = v @ _rot_z(-90.0).T
    if is_lid:
        v = v @ _rot_x(-180.0).T
        v[:, 2] += H
    return v, mesh.faces


def render_mesh_scene(
    parts: list[tuple[np.ndarray, np.ndarray, tuple[float, float, float]]],
    azim_deg: float,
    elev_deg: float,
    img_w: int = 1120,
    img_h: int = 860,
    bg_rgb: tuple[int, int, int] = (44, 55, 72),
    depth_bias_idx: list[float] | None = None,
    margin: float = 0.16,
):
    """Render colored meshes and return (PIL.Image, project_centered_3d_to_pixel_fn)."""
    az, el = np.deg2rad(azim_deg), np.deg2rad(elev_deg)
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    up_world = np.array([0.0, 0.0, 1.0])
    right = np.cross(up_world, eye)
    if np.linalg.norm(right) < 1e-6:
        right = np.array([1.0, 0.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(eye, right)
    up /= np.linalg.norm(up)
    V_mat = np.vstack([right, up, eye])

    L_key = np.array([-0.45, 0.55, 0.70]); L_key /= np.linalg.norm(L_key)
    L_fill = np.array([0.65, -0.25, 0.65]); L_fill /= np.linalg.norm(L_fill)

    cam_pts_list = [verts @ V_mat.T for verts, _, _ in parts]
    all_cam_concat = np.vstack(cam_pts_list)
    xmin, ymin, _ = all_cam_concat.min(axis=0)
    xmax, ymax, _ = all_cam_concat.max(axis=0)

    span = max((xmax - xmin) / (img_w * (1 - 2 * margin)), (ymax - ymin) / (img_h * (1 - 2 * margin)))
    scale = 1.0 / span
    cx_cam = 0.5 * (xmin + xmax)
    cy_cam = 0.5 * (ymin + ymax)

    zbuf = np.full((img_h, img_w), -1e18, dtype=np.float64)
    img = np.zeros((img_h, img_w, 3), dtype=np.uint8)
    img[:, :, 0] = bg_rgb[0]
    img[:, :, 1] = bg_rgb[1]
    img[:, :, 2] = bg_rgb[2]

    for idx, (verts, faces, base_rgb) in enumerate(parts):
        vc = verts @ V_mat.T
        sx = (vc[:, 0] - cx_cam) * scale + img_w * 0.5
        sy = img_h * 0.5 - (vc[:, 1] - cy_cam) * scale
        sz = vc[:, 2] + (depth_bias_idx[idx] if depth_bias_idx else 0.0)

        p0 = vc[faces[:, 0]]
        p1 = vc[faces[:, 1]]
        p2 = vc[faces[:, 2]]
        normals = np.cross(p1 - p0, p2 - p0)
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        valid = norms[:, 0] > 1e-10
        normals = normals[valid] / norms[valid]
        f_valid = faces[valid]

        front = normals[:, 2] > -0.02
        normals = normals[front]
        f_valid = f_valid[front]

        ndotl1 = np.clip(normals @ L_key, 0.0, 1.0)
        ndotl2 = np.clip(normals @ L_fill, 0.0, 1.0)
        intensity = np.clip(0.38 + 0.48 * ndotl1 + 0.16 * ndotl2, 0.0, 1.02)

        cr = np.clip(base_rgb[0] * intensity, 0, 255).astype(np.uint8)
        cg = np.clip(base_rgb[1] * intensity, 0, 255).astype(np.uint8)
        cb = np.clip(base_rgb[2] * intensity, 0, 255).astype(np.uint8)

        _rasterize_tris(
            sx[f_valid[:, 0]], sy[f_valid[:, 0]], sz[f_valid[:, 0]],
            sx[f_valid[:, 2]], sy[f_valid[:, 2]], sz[f_valid[:, 2]],
            sx[f_valid[:, 1]], sy[f_valid[:, 1]], sz[f_valid[:, 1]],
            cr, cg, cb, zbuf, img, img_w, img_h
        )

    def project_centered(pt_3d: tuple[float, float, float]) -> tuple[float, float]:
        vc = np.array(pt_3d) @ V_mat.T
        px = (vc[0] - cx_cam) * scale + img_w * 0.5
        py = img_h * 0.5 - (vc[1] - cy_cam) * scale
        return float(px), float(py)

    return Image.fromarray(img, mode="RGB"), project_centered


def _callout(ax, proj_fn, pt_asm, L, W, text, text_xy_px, fp, z_flip_H: float | None = None, color="#FDE047"):
    """Draw a crisp dimension callout pill + leader arrow pointing to an exact 3D assembled point."""
    xc, yc, zc = pt_asm[0] - L / 2.0, pt_asm[1] - W / 2.0, pt_asm[2]
    if z_flip_H is not None:
        # Mirror Y and Z for View 4 (underside flip around X + shift +H)
        yc, zc = -yc, z_flip_H - zc
    tx, ty = proj_fn((xc, yc, zc))
    ax.scatter([tx], [ty], s=22, color=color, zorder=5, edgecolors="#0F172A", linewidths=0.7)
    ax.annotate(
        text,
        xy=(tx, ty),
        xytext=text_xy_px,
        fontproperties=fp,
        fontsize=8.3,
        fontweight="bold",
        color="#0F172A",
        ha="center",
        va="center",
        zorder=6,
        bbox=dict(boxstyle="round,pad=0.25", facecolor="#F8FAFC", edgecolor=color, lw=1.3, alpha=0.95),
        arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4, shrinkA=2, shrinkB=3),
    )


def generate_3d_preview(p: dict, meshes: dict[str, trimesh.Trimesh], out_path: Path) -> None:
    L, W, H = p["outer_l"], p["outer_w"], p["outer_h"]
    v_box, f_box = _transform_mesh_to_assembled(meshes["box"], False, H)
    v_lid, f_lid = _transform_mesh_to_assembled(meshes["lid_main"], True, H)
    v_acc, f_acc = _transform_mesh_to_assembled(meshes["lid_accent"], True, H)

    c_box = (214.0, 219.0, 226.0)   # Silver-White bottom box
    c_lid = (236.0, 240.0, 244.0)   # Silver-White top lid
    c_acc = (200.0, 30.0, 36.0)     # Red lettering & outline accent

    iw, ih = 1120, 860

    # View 1: Assembled 3/4 Isometric (East-South view)
    img1, proj1 = render_mesh_scene(
        [(v_box, f_box, c_box), (v_lid, f_lid, c_lid), (v_acc, f_acc, c_acc)],
        azim_deg=-52.0, elev_deg=34.0, img_w=iw, img_h=ih, depth_bias_idx=[0.0, 0.0, 0.08], margin=0.17
    )

    # View 2: Exploded 3/4 Isometric (West-South view, lid lifted +68 mm)
    lift = 68.0
    v_lid_exp = v_lid.copy(); v_lid_exp[:, 2] += lift
    v_acc_exp = v_acc.copy(); v_acc_exp[:, 2] += lift
    img2, proj2 = render_mesh_scene(
        [(v_box, f_box, c_box), (v_lid_exp, f_lid, c_lid), (v_acc_exp, f_acc, c_acc)],
        azim_deg=-128.0, elev_deg=28.0, img_w=iw, img_h=ih, depth_bias_idx=[0.0, 0.0, 0.08], margin=0.17
    )

    # View 3: Bottom Box Interior (South-East-Above angle showing West power, North SD, East dual U-notches, smooth floor)
    img3, proj3 = render_mesh_scene(
        [(v_box, f_box, c_box)],
        azim_deg=-52.0, elev_deg=50.0, img_w=iw, img_h=ih, margin=0.17
    )

    # View 4: Top Lid Underside (flipped 180 deg around X)
    v_lid_under = v_lid @ _rot_x(180.0).T
    v_lid_under[:, 2] += H
    img4, proj4 = render_mesh_scene(
        [(v_lid_under, f_lid, c_lid)],
        azim_deg=-50.0, elev_deg=42.0, img_w=iw, img_h=ih, margin=0.17
    )

    fig, axes = plt.subplots(2, 2, figsize=(17.5, 13.5), dpi=190)
    fig.patch.set_facecolor("#FFFFFF")
    fp_cn = FontProperties(fname=r"C:\Windows\Fonts\msyh.ttc")
    fig.suptitle(
        "智哨防灾 NODE-01 外壳 (v2.2) — 3D 实体四视图与关键尺寸实标（银白外壳+红色字框）",
        fontproperties=fp_cn, fontsize=15.5, fontweight="bold", y=0.975, color="#0F172A"
    )

    # Panel 1
    ax = axes[0, 0]
    ax.imshow(img1)
    ax.set_title("视图 1：合盖总装（实测屏幕/LED孔 + 东面双传感器U口 + 90×5mm插片闭合）", fontproperties=fp_cn, fontsize=11, pad=7, color="#1E293B")
    ax.axis("off")
    _callout(ax, proj1, (74, 92, 95), L, W, "彩屏视窗 31×40 mm\n(适配46×34.5银框)", (185, 290), fp_cn, color="#38BDF8")
    _callout(ax, proj1, (179, 124, 95), L, W, "LED孔 Ø11.6 mm\n(实测Ø11.0+0.6间隙)", (895, 200), fp_cn, color="#F87171")
    _callout(ax, proj1, (120, 7.1, 95), L, W, "南/北盖插缝 90.8×5.8\n(盒凸片插入齐平)", (235, 675), fp_cn, color="#FACC15")
    _callout(ax, proj1, (240, 72, 82), L, W, "东面双U口 各25×20\n(两口中心距 80 mm)", (920, 625), fp_cn, color="#FB923C")
    _callout(ax, proj1, (240, 0, 45), L, W, "外尺寸 240×224×95 mm\n(内高88.6 / 壁厚3.0)", (790, 775), fp_cn, color="#A3E635")

    # Panel 2
    ax = axes[0, 1]
    ax.imshow(img2)
    ax.set_title("视图 2：爆炸装配（西面供电口 + 90×5mm凸片插接导向 + 盖合关系）", fontproperties=fp_cn, fontsize=11, pad=7, color="#1E293B")
    ax.axis("off")
    _callout(ax, proj2, (0, 112, 16), L, W, "西面供电口 24×18 mm\n(中心Z=16 / 主板左侧中部)", (200, 625), fp_cn, color="#F87171")
    _callout(ax, proj2, (120, 7.1, 95), L, W, "盒身凸片 90×5.0×高3.2\n(45°内坡免支撑)", (855, 665), fp_cn, color="#FACC15")
    _callout(ax, proj2, (120, 216.9, 95 + lift), L, W, "北/南顶盖插缝 90.8×5.8\n(单边+0.4mm轻松插拔)", (860, 115), fp_cn, color="#38BDF8")
    _callout(ax, proj2, (0, 112, 91.8 + lift), L, W, "西/东合缝微抠手\n(24×1.6 mm 轻掰开盖)", (185, 390), fp_cn, color="#A3E635")

    # Panel 3
    ax = axes[1, 0]
    ax.imshow(img3)
    ax.set_title("视图 3：底盒内腔（纯平滑底面 + 北面25×10 SD口 + 西供电 + 东双U口）", fontproperties=fp_cn, fontsize=11, pad=7, color="#1E293B")
    ax.axis("off")
    _callout(ax, proj3, (120, 112, 3.2), L, W, "纯平滑底面 234×218 mm\n(无任何栅栏/螺柱，自由粘胶)", (540, 480), fp_cn, color="#A3E635")
    _callout(ax, proj3, (54, 221, 10.5), L, W, "北面SD卡口 25×10 mm\n(X=54, Z=10.5 / 主板UART侧)", (260, 160), fp_cn, color="#38BDF8")
    _callout(ax, proj3, (3, 112, 16), L, W, "西面供电口 24×18", (180, 460), fp_cn, color="#F87171")
    _callout(ax, proj3, (240, 152, 82), L, W, "东面双U口 各25×20\n(中心Y=72 与 Y=152)", (915, 360), fp_cn, color="#FB923C")
    _callout(ax, proj3, (120, 216.9, 95), L, W, "北/南盒身凸片 90×5.0", (825, 165), fp_cn, color="#FACC15")

    # Panel 4
    ax = axes[1, 1]
    ax.imshow(img4)
    ax.set_title("视图 4：顶盖背面（35×55彩屏框 + 20×20 LED框 + Ø12×10蜂鸣器抱箍）", fontproperties=fp_cn, fontsize=11, pad=7, color="#1E293B")
    ax.axis("off")
    _callout(ax, proj4, (74, 94.5, 90.0), L, W, "彩屏粘胶框 35.8×55.8\n(适配实测35×55 PCB)", (240, 240), fp_cn, z_flip_H=H, color="#38BDF8")
    _callout(ax, proj4, (179, 124, 90.0), L, W, "LED粘胶框 20.8×20.8\n(适配实测20×20方形板)", (900, 625), fp_cn, z_flip_H=H, color="#F87171")
    _callout(ax, proj4, (179, 66, 85.0), L, W, "蜂鸣器抱箍 Ø12.6×高10\n(适配实测Ø12×10蜂鸣器)", (900, 275), fp_cn, z_flip_H=H, color="#FB923C")
    _callout(ax, proj4, (120, 7.1, 91.8), L, W, "盖插缝 90.8×5.8\n(此处止口已让位)", (740, 130), fp_cn, z_flip_H=H, color="#FACC15")
    _callout(ax, proj4, (26, 185, 87.5), L, W, "掀盖防拉扯扎带柱", (215, 680), fp_cn, z_flip_H=H, color="#A3E635")

    plt.tight_layout(rect=[0, 0.01, 1, 0.955])
    fig.savefig(str(out_path), dpi=190)
    plt.close(fig)
    print(f"Saved 3D preview with callouts: {out_path}", flush=True)


def main():
    out_dir = Path(PARAMS["out_dir"])
    meshes = verify_meshes(out_dir)
    generate_blueprint_2d(PARAMS, out_path=out_dir / "node01_blueprint_2d.png")
    generate_3d_preview(PARAMS, meshes, out_path=out_dir / "node01_3d_preview.png")
    print("All v2.0 verification & rendering tasks succeeded!", flush=True)


if __name__ == "__main__":
    main()
