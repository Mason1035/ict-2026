"""
Parametric CAD generator for "智哨防灾 NODE-01 滑坡监测终端" enclosure (v2.0).
Target printer: Bambu Lab X2D (Dual-Nozzle intersection: 235.5 x 256 x 256 mm).
Option B: 240.0 x 224.0 x 95.0 mm (rotated 90 deg on bed -> 224 x 240 mm).

Cardinal Orientation (Assembled Frame):
  - West  (X = 0):   Left wall — Motherboard power port (24 x 18 mm)
  - North (Y = 224): Rear wall — MicroSD card slot (22 x 10 mm) + North lid-interlock tab
  - East  (X = 240): Right wall — 2x Spaced Sensor Harness U-Notches (each 24 x 18 mm)
  - South (Y = 0):   Front wall — Solid + South lid-interlock tab

v2.0 Updates:
  1. Smooth flat bottom floor (zero fences/rails/standoffs) for easy double-sided tape layout.
  2. Dual-side tab-and-slot lid interlock: protruding 60 x 2.8 x 3.2 mm wall tabs on North/South
     walls insert cleanly into matching 60.8 x 3.6 mm through-slots on the top lid.
  3. Exact user-measured LED module (Ø11.0 base -> Ø11.6 hole; 20 x 20 mm square PCB rim).
  4. Exact user-measured 1.8" TFT module (55 x 35 mm PCB, 46 x 34.5 mm silver bezel).
  5. Colorway: Silver-White (#ECEFF4) + Red lettering & outline accent (#C81E1E).

Exported STLs and 3MF are automatically transformed to PRINT ORIENTATION:
  - Rotated +90 deg around Z so X_bed = 224 mm, Y_bed = 240 mm, centered at (0, 0).
  - Bottom box rests at Z = 0.
  - Top lid is flipped 180 deg around X so the cosmetic dual-color face lies flat at Z = 0.
"""

from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable

import cadquery as cq
import numpy as np
import trimesh
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from shapely.affinity import rotate as shp_rotate
from shapely.affinity import translate as shp_translate
from shapely.geometry import MultiPolygon, Point, Polygon, box as shp_box
from shapely.ops import unary_union


# ==============================================================================
# 1. PARAMETRIC DIMENSIONS (All units in mm — v2.0 measured & layout specs)
# ==============================================================================
PARAMS = {
    # --- Outer Enclosure (Assembled Frame: X=W->E, Y=S->N, Z=Bot->Top) ---
    "outer_l": 240.0,         # 外盒东西向总长 X (打印旋转后为热床 Y=240 <= 256)
    "outer_w": 224.0,         # 外盒南北向总宽 Y (打印旋转后为热床 X=224 <= 235.5)
    "outer_h": 95.0,          # 外盒总高 Z
    "wall_t": 3.0,            # 侧壁厚度
    "floor_t": 3.2,           # 底板厚度
    "lid_t": 3.2,             # 顶盖面板厚度
    "inlay_depth": 0.8,       # 双色平印嵌色深度 (0.2 mm × 4 层)
    "mono_engrave_depth": 0.6,# 单色浅凹刻深度
    "corner_r": 10.0,         # 外轮廓 R10 大圆角
    "outer_chamfer": 1.2,     # 底盒底边 & 顶盖顶边 45° 倒角

    # --- North/South Tab-and-Slot Lid Interlock + Loose Centering Lip ---
    "tab_w": 90.0,            # 盒身南北凸片宽度 (居中 X=120, X∈[75,165])
    "tab_t": 5.0,             # 盒身凸片厚度加厚至 5.0 mm (南侧 Y∈[4.6, 9.6], 北侧 Y∈[214.4, 219.4])
    "tab_h": 3.2,             # 凸片向上伸出盒顶高度 (Z=91.8..95.0, 与顶盖齐平)
    "tab_inset": 4.6,         # 凸片外侧面距盒外壁距离
    "slot_w": 90.8,           # 顶盖插缝宽度 (+0.8 mm 余量)
    "slot_t": 5.8,            # 顶盖插缝厚度 (+0.8 mm 余量)
    "slot_center_inset": 7.1, # 插缝中心距外缘距离 (南 Y=7.1, 北 Y=216.9)
    "lid_skirt_h": 3.5,       # 顶盖低矮辅助止口裙边高度
    "lid_skirt_t": 2.4,       # 止口裙边壁厚
    "fit_tol": 0.45,          # 止口单边宽松配合公差 (方便对准插合与取盖)
    "pry_notch_w": 24.0,      # 西侧/东侧中柱合缝处微抠手斜槽宽度
    "pry_notch_d": 1.6,       # 抠手斜槽进深/高度

    # --- West Wall (X=0): Motherboard Power Port (主板左侧中部供电口) ---
    "west_pwr_y": 112.0,      # 西墙中部
    "west_pwr_z": 16.0,       # Z ∈ [7.0, 25.0]
    "west_pwr_w": 24.0,       # Y方向开窗宽度
    "west_pwr_h": 18.0,       # Z方向开窗高度
    "west_pwr_r": 3.0,

    # --- North Wall (Y=224): MicroSD Card Slot (北面SD卡插拔口, 长 2.5 cm) ---
    "north_sd_x": 54.0,       # X∈[41.5, 66.5], 紧靠西中主板且避开北侧凸片(X=75..165)
    "north_sd_z": 10.5,       # Z ∈ [5.5, 15.5]
    "north_sd_w": 25.0,       # 实测需求 2.5 cm 长
    "north_sd_h": 10.0,       # Z方向开窗高度
    "north_sd_r": 2.5,

    # --- East Wall (X=240): 2x Spaced Sensor Harness U-Notches (各 2.5 × 2.0 cm) ---
    "east_unotch_ys": [72.0, 152.0],  # 东面隔开的两个穿线豁口中心 (中心距 80 mm)
    "unotch_w": 25.0,                 # 实测需求长 2.5 cm
    "unotch_d": 20.0,                 # 实测需求深/宽 2.0 cm (自底盒顶边向下切深)
    "unotch_r": 5.0,                  # 底部圆角

    # --- Top Lid: 1.8" TFT Screen & PCB (实测 5.5×3.5 cm PCB, 4.6×3.45 cm 银框) ---
    "tft_cx": 74.0,
    "tft_cy": 92.0,           # 视窗中心
    "tft_win_w": 31.0,        # 正面视窗宽 (X, 适配 34.5 mm 银框留足两侧胶贴边缘)
    "tft_win_h": 40.0,        # 正面视窗高 (Y, 适配 46.0 mm 银框)
    "tft_win_r": 1.0,
    "tft_bevel": 0.8,         # 正面 45° 倒角
    "tft_pcb_cx": 74.0,
    "tft_pcb_cy": 94.5,       # 含上方排针余边 (+2.5 mm)
    "tft_pcb_w": 35.0,        # 实测 3.5 cm
    "tft_pcb_h": 55.0,        # 实测 5.5 cm
    "tft_silver_w": 34.5,     # 实测 3.45 cm
    "tft_silver_h": 46.0,     # 实测 4.6 cm
    "tft_bay_w": 35.8,        # 背面粘胶定位框内宽 (+0.8 mm)
    "tft_bay_h": 55.8,        # 背面粘胶定位框内高 (+0.8 mm)
    "tft_rim_h": 3.0,
    "tft_rim_t": 2.2,
    "tft_wire_gap": 24.0,     # 顶部排针走线缺口宽

    # --- Top Lid: 10mm LED Module (实测 Ø1.1 cm 圆底 + 2×2 cm 方形底板) ---
    "led_cx": 179.0,
    "led_cy": 124.0,
    "led_hole_d": 11.6,       # 实测 Ø11.0 mm + 0.6 mm 装配间隙
    "led_pcb_size": 20.0,     # 实测 2×2 cm 正方形底板
    "led_bay_size": 20.8,     # 背面方形粘胶框内边长 (+0.8 mm)
    "led_rim_h": 2.5,
    "led_rim_t": 2.2,
    "led_wire_gap": 10.0,     # -X 侧出线缺口

    # --- Top Lid: Active Buzzer Module (实测 Ø1.2 cm × 高 1.0 cm) ---
    "buz_cx": 179.0,
    "buz_cy": 66.0,
    "buz_cradle_id": 12.6,    # 实测 Ø12.0 mm + 0.6 mm 打印间隙
    "buz_cradle_od": 16.6,    # 2.0 mm 抱箍壁厚
    "buz_cradle_h": 10.0,     # 匹配蜂鸣器 10.0 mm 高度
    "buz_slot_w": 6.5,

    # --- Top Lid Underside Hinge Cable-Tie Post ---
    "lid_tie_x": 26.0,
    "lid_tie_y": 185.0,

    # --- Fonts & Output ---
    "font_cn": r"C:\Windows\Fonts\simhei.ttf",
    "font_en": r"C:\Windows\Fonts\arialbd.ttf",
    "out_dir": str(Path(__file__).resolve().parent / "output"),
}


# ==============================================================================
# 2. GEOMETRY HELPERS
# ==============================================================================
def rounded_rect_polygon(cx: float, cy: float, w: float, h: float, r: float) -> Polygon:
    """Create a Shapely rounded rectangle centered at (cx, cy)."""
    r = min(r, 0.49 * min(w, h))
    inner = shp_box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r)
    return inner.buffer(r, resolution=16)


def shapely_to_cq_compound(geom, z0: float, depth: float) -> cq.Compound:
    """Convert a Shapely Polygon/MultiPolygon into an extruded CadQuery Compound."""
    geom = geom.buffer(0)
    if geom.is_empty:
        return cq.Compound.makeCompound([])
    geoms = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    solids = []
    for g in geoms:
        if not isinstance(g, Polygon) or g.is_empty or g.area < 1e-4:
            continue
        ext_pts = list(g.exterior.coords)
        if len(ext_pts) < 4:
            continue
        ext_wire = cq.Wire.makePolygon([cq.Vector(x, y, z0) for x, y in ext_pts])
        hole_wires = []
        for interior in g.interiors:
            ipts = list(interior.coords)
            if len(ipts) >= 4:
                hole_wires.append(cq.Wire.makePolygon([cq.Vector(x, y, z0) for x, y in ipts]))
        face = cq.Face.makeFromWires(ext_wire, hole_wires)
        solid = cq.Solid.extrudeLinear(face, cq.Vector(0, 0, depth))
        solids.append(solid)
    return cq.Compound.makeCompound(solids)


def text_to_shapely(
    text: str, font_path: str, size: float, cx: float, cy: float, angle_deg: float = 0.0
):
    """Convert text string to a cleaned Shapely MultiPolygon centered at (cx, cy)."""
    fp = FontProperties(fname=font_path)
    tp = TextPath((0, 0), text, size=size, prop=fp)
    polys = tp.to_polygons()
    geom = None
    for pts in polys:
        if len(pts) < 3:
            continue
        p = Polygon(pts).buffer(0)
        if p.is_empty or p.area < 1e-5:
            continue
        geom = p if geom is None else geom.symmetric_difference(p)
    if geom is None or geom.is_empty:
        raise ValueError(f"Empty glyph geometry for text: {text!r}")
    geom = geom.buffer(0).simplify(0.03, preserve_topology=True).buffer(0)
    minx, miny, maxx, maxy = geom.bounds
    geom = shp_translate(geom, xoff=cx - 0.5 * (minx + maxx), yoff=cy - 0.5 * (miny + maxy))
    if abs(angle_deg) > 1e-6:
        geom = shp_rotate(geom, angle_deg, origin=(cx, cy))
    return geom


def make_downward_grooved_post(
    cx: float,
    cy: float,
    z_top: float,
    height: float,
    od: float,
    groove_z_offset: float,
    groove_depth: float = 1.1,
    groove_neck_h: float = 2.2,
    chamfer_h: float = 1.1,
) -> cq.Solid:
    """Create a downward-hanging grooved cable-tie post attached at z_top with chamfered bottom tip."""
    r_out = od / 2.0
    r_in = max(1.4, r_out - groove_depth)
    gz = -groove_z_offset
    pts = [
        (0.0, 0.2),
        (r_out, 0.2),
        (r_out, gz + groove_neck_h / 2.0 + chamfer_h),
        (r_in, gz + groove_neck_h / 2.0),
        (r_in, gz - groove_neck_h / 2.0),
        (r_out, gz - groove_neck_h / 2.0 - chamfer_h),
        (r_out, -height + 0.7),
        (r_out - 0.7, -height),
        (0.0, -height),
    ]
    wp = cq.Workplane("XZ", origin=(cx, cy, z_top)).polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))
    return wp.val()


def make_yz_prism_along_x(cx: float, width_x: float, yz_pts: list[tuple[float, float]]) -> cq.Solid:
    """Extrude a closed 2D polygon in the YZ plane along X centered at cx."""
    pts = yz_pts + [yz_pts[0]]
    x0 = cx - width_x / 2.0
    wire = cq.Wire.makePolygon([cq.Vector(x0, y, z) for y, z in pts])
    face = cq.Face.makeFromWires(wire, [])
    return cq.Solid.extrudeLinear(face, cq.Vector(width_x, 0.0, 0.0))


def make_xz_prism_along_y(cy: float, width_y: float, xz_pts: list[tuple[float, float]]) -> cq.Solid:
    """Extrude a closed 2D polygon in the XZ plane along Y centered at cy."""
    pts = xz_pts + [xz_pts[0]]
    y0 = cy - width_y / 2.0
    wire = cq.Wire.makePolygon([cq.Vector(x, y0, z) for x, z in pts])
    face = cq.Face.makeFromWires(wire, [])
    return cq.Solid.extrudeLinear(face, cq.Vector(0.0, width_y, 0.0))


# ==============================================================================
# 3. BUILD BOTTOM BOX (Smooth Flat Floor + 4-Side Cutouts + N/S Wall Tabs)
# ==============================================================================
def build_bottom_box(p: dict) -> cq.Workplane:
    L, W = p["outer_l"], p["outer_w"]
    box_h = p["outer_h"] - p["lid_t"]  # 91.8
    wt, ft = p["wall_t"], p["floor_t"]
    cr = p["corner_r"]

    # 1. Outer shell + 45-deg bottom chamfer
    outer_poly = rounded_rect_polygon(L / 2, W / 2, L, W, cr)
    box = cq.Workplane("XY").add(shapely_to_cq_compound(outer_poly, 0.0, box_h))
    box = box.edges("<Z").chamfer(p["outer_chamfer"])

    # 2. Smooth flat inner cavity (zero fences, zero rails, zero standoffs!)
    inner_poly = rounded_rect_polygon(L / 2, W / 2, L - 2 * wt, W - 2 * wt, cr - wt)
    cavity = shapely_to_cq_compound(inner_poly, ft, box_h - ft + 1.0)
    box = box.cut(cavity)

    # 3. North & South protruding wall tabs with 45-deg support-free internal ramp + top chamfers
    ti = p["tab_inset"]   # 4.6
    tt = p["tab_t"]       # 2.8
    th = p["tab_h"]       # 3.2 -> reaches Z=95.0
    tw = p["tab_w"]       # 60.0
    t_inner = ti + tt     # 7.4
    ramp_dz = t_inner - (wt - 0.2)  # 4.6 mm at 45 deg
    z_top = box_h + th    # 95.0
    z_ramp_top = box_h - 2.2
    z_ramp_bot = z_ramp_top - ramp_dz

    south_tab_yz = [
        (wt - 0.2, z_ramp_bot),
        (t_inner, z_ramp_top),
        (t_inner, z_top - 0.6),
        (t_inner - 0.6, z_top),
        (ti + 0.6, z_top),
        (ti, z_top - 0.6),
        (ti, box_h),
        (wt - 0.2, box_h),
    ]
    north_tab_yz = [(W - y, z) for y, z in south_tab_yz]
    tab_solids = [
        make_yz_prism_along_x(L / 2.0, tw, south_tab_yz),
        make_yz_prism_along_x(L / 2.0, tw, north_tab_yz),
    ]
    box = box.union(cq.Compound.makeCompound(tab_solids))

    # 4. Wall cutouts (mutually disjoint solids)
    hole_solids = []

    # 4a. West Wall (X=0): Motherboard power cutout
    pwr_poly = rounded_rect_polygon(p["west_pwr_y"], p["west_pwr_z"], p["west_pwr_w"], p["west_pwr_h"], p["west_pwr_r"])
    west_plane = cq.Plane(origin=cq.Vector(-1.0, 0.0, 0.0), xDir=cq.Vector(0, 1, 0), normal=cq.Vector(1, 0, 0))
    pwr_wire = cq.Wire.makePolygon([west_plane.toWorldCoords((u, v, 0)) for u, v in pwr_poly.exterior.coords])
    hole_solids.append(cq.Solid.extrudeLinear(cq.Face.makeFromWires(pwr_wire, []), cq.Vector(wt + 3.0, 0, 0)))

    # 4b. North Wall (Y=224): MicroSD card access slot
    sd_poly = rounded_rect_polygon(p["north_sd_x"], p["north_sd_z"], p["north_sd_w"], p["north_sd_h"], p["north_sd_r"])
    north_plane = cq.Plane(origin=cq.Vector(0.0, W - wt - 1.5, 0.0), xDir=cq.Vector(1, 0, 0), normal=cq.Vector(0, 1, 0))
    sd_wire = cq.Wire.makePolygon([north_plane.toWorldCoords((u, v, 0)) for u, v in sd_poly.exterior.coords])
    hole_solids.append(cq.Solid.extrudeLinear(cq.Face.makeFromWires(sd_wire, []), cq.Vector(0, wt + 3.0, 0)))

    # 4c. East Wall (X=240): 2x Spaced Sensor Harness open-top U-notches
    u_z0 = box_h - p["unotch_d"]
    u_h_cut = p["unotch_d"] + 10.0
    east_plane = cq.Plane(origin=cq.Vector(L - wt - 1.5, 0.0, 0.0), xDir=cq.Vector(0, 1, 0), normal=cq.Vector(1, 0, 0))
    for u_cy in p["east_unotch_ys"]:
        u_poly = rounded_rect_polygon(u_cy, u_z0 + u_h_cut / 2.0, p["unotch_w"], u_h_cut, p["unotch_r"])
        u_wire = cq.Wire.makePolygon([east_plane.toWorldCoords((u, v, 0)) for u, v in u_poly.exterior.coords])
        hole_solids.append(cq.Solid.extrudeLinear(cq.Face.makeFromWires(u_wire, []), cq.Vector(wt + 3.0, 0, 0)))

    box = box.cut(cq.Compound.makeCompound(hole_solids))
    return box


# ==============================================================================
# 4. BUILD TOP LID (N/S Tab Slots + Measured TFT & LED Mounts + Dual-Color)
# ==============================================================================
def build_lid_accent_geometry(p: dict, z_top: float, depth: float) -> cq.Compound:
    """Build all dual-color accent inlay solids in assembled coordinates (Z from z_top-depth to z_top)."""
    z0 = z_top - depth
    geoms = []

    # 1. Top Header Graphics
    geoms.append(text_to_shapely("智哨防灾", p["font_cn"], 14.5, 68.0, 195.0))
    geoms.append(text_to_shapely("滑坡监测终端", p["font_cn"], 8.5, 68.0, 177.5))

    badge_outer = rounded_rect_polygon(179.0, 187.0, 76.0, 24.0, 4.5)
    badge_inner = rounded_rect_polygon(179.0, 187.0, 72.8, 20.8, 3.0)
    geoms.append(badge_outer.difference(badge_inner))
    geoms.append(text_to_shapely("NODE-01", p["font_en"], 11.5, 179.0, 187.0))

    geoms.append(shp_box(16.0, 165.25, 224.0, 166.75))

    # 2. Left Instrument Panel (1.8" TFT)
    lp_outer = rounded_rect_polygon(74.0, 92.0, 100.0, 132.0, 6.0)
    lp_inner = rounded_rect_polygon(74.0, 92.0, 97.4, 129.4, 4.7)
    geoms.append(lp_outer.difference(lp_inner))

    tf_outer = rounded_rect_polygon(74.0, 92.0, 41.0, 50.0, 2.5)
    tf_inner = rounded_rect_polygon(74.0, 92.0, 38.8, 47.8, 1.5)
    geoms.append(tf_outer.difference(tf_inner))

    geoms.append(text_to_shapely("1.8\" TFT DISPLAY", p["font_en"], 5.8, 74.0, 138.0))
    geoms.append(text_to_shapely("状态显示", p["font_cn"], 8.5, 74.0, 42.0))

    # 3. Right Alert Panel (LED + Buzzer)
    rp_outer = rounded_rect_polygon(179.0, 92.0, 82.0, 132.0, 6.0)
    rp_inner = rounded_rect_polygon(179.0, 92.0, 79.4, 129.4, 4.7)
    geoms.append(rp_outer.difference(rp_inner))

    led_pt = Point(p["led_cx"], p["led_cy"])
    led_ring = led_pt.buffer(9.3, resolution=32).difference(led_pt.buffer(7.8, resolution=32))
    geoms.append(led_ring)
    geoms.append(text_to_shapely("ALARM", p["font_en"], 7.5, p["led_cx"], 102.0))
    geoms.append(text_to_shapely("BUZZER", p["font_en"], 7.5, p["buz_cx"], 42.0))

    # 4. Cardinal Edge Port Markers (matching West Power, North SD, East Dual Sensors)
    # West: ◄ POWER at Y=112
    geoms.append(text_to_shapely("POWER", p["font_en"], 4.8, 16.5, p["west_pwr_y"], angle_deg=90.0))
    geoms.append(Polygon([(8.5, p["west_pwr_y"]), (12.0, p["west_pwr_y"] + 2.4), (12.0, p["west_pwr_y"] - 2.4)]))

    # North: ▲ SD at X=56 (cleanly left of North tab slot X=90..150 and above title)
    geoms.append(text_to_shapely("SD", p["font_en"], 5.0, p["north_sd_x"], 211.0))
    geoms.append(Polygon([(p["north_sd_x"], 219.5), (p["north_sd_x"] - 2.4, 216.0), (p["north_sd_x"] + 2.4, 216.0)]))

    # East: SENS-1 ► (Y=152) and SENS-2 ► (Y=72)
    for idx, ey in enumerate(p["east_unotch_ys"], 1):
        label = f"SENS-{idx}"
        geoms.append(text_to_shapely(label, p["font_en"], 4.6, 226.5, ey, angle_deg=90.0))
        geoms.append(Polygon([(234.5, ey), (231.0, ey + 2.3), (231.0, ey - 2.3)]))

    combined = unary_union([g.buffer(0) for g in geoms])
    return shapely_to_cq_compound(combined, z0, depth)


def build_top_lid(p: dict) -> tuple[cq.Workplane, cq.Workplane, cq.Workplane]:
    """Return (lid_main, lid_accent, lid_singlecolor) in assembled orientation."""
    L, W = p["outer_l"], p["outer_w"]
    z_bot = p["outer_h"] - p["lid_t"]  # 91.8
    z_top = p["outer_h"]               # 95.0
    wt, tol = p["wall_t"], p["fit_tol"]
    cr = p["corner_r"]

    # 1. Base lid plate
    outer_poly = rounded_rect_polygon(L / 2, W / 2, L, W, cr)
    lid = cq.Workplane("XY").add(shapely_to_cq_compound(outer_poly, z_bot, p["lid_t"]))
    lid = lid.edges(">Z").chamfer(p["outer_chamfer"])

    add_solids = []
    cut_solids = []

    # 2. Low loose-fit centering lip (broken at N/S tab zones & both East U-notches)
    lip_inset = wt + tol  # 3.45 mm
    lip_outer = rounded_rect_polygon(
        L / 2, W / 2, L - 2 * lip_inset, W - 2 * lip_inset, max(1.0, cr - lip_inset)
    )
    lip_inner = rounded_rect_polygon(
        L / 2, W / 2,
        L - 2 * (lip_inset + p["lid_skirt_t"]),
        W - 2 * (lip_inset + p["lid_skirt_t"]),
        max(0.5, cr - lip_inset - p["lid_skirt_t"]),
    )
    lip_geom = lip_outer.difference(lip_inner)
    # Omit across North & South tab zones (X ∈ [84, 156])
    lip_geom = lip_geom.difference(shp_box(L / 2 - p["tab_w"] / 2 - 6.0, -1.0, L / 2 + p["tab_w"] / 2 + 6.0, 12.0))
    lip_geom = lip_geom.difference(shp_box(L / 2 - p["tab_w"] / 2 - 6.0, W - 12.0, L / 2 + p["tab_w"] / 2 + 6.0, W + 1.0))
    # Omit across both East U-notches
    for u_cy in p["east_unotch_ys"]:
        lip_geom = lip_geom.difference(
            shp_box(L - 12.0, u_cy - p["unotch_w"] / 2 - 3.0, L + 1.0, u_cy + p["unotch_w"] / 2 + 3.0)
        )
    add_solids.extend(list(shapely_to_cq_compound(lip_geom, z_bot - p["lid_skirt_h"], p["lid_skirt_h"] + 0.2).Solids()))

    # 3. Underside anti-warp stiffening ribs (2.0 x 4.0 mm, T-unioned in 2D)
    rib_h = 4.0
    rib_2d = shp_box(10.0, 165.0, L - 10.0, 167.0).union(shp_box(131.0, 10.0, 133.0, 166.0))
    add_solids.extend(list(shapely_to_cq_compound(rib_2d, z_bot - rib_h, rib_h + 0.2).Solids()))

    # 4. Underside 1.8" TFT alignment rim (35.8 x 55.8 mm, 24 mm top wire gap)
    tcx, tcy = p["tft_pcb_cx"], p["tft_pcb_cy"]
    tbw, tbh = p["tft_bay_w"], p["tft_bay_h"]
    trt = p["tft_rim_t"]
    tft_rim_outer = shp_box(tcx - tbw / 2 - trt, tcy - tbh / 2 - trt, tcx + tbw / 2 + trt, tcy + tbh / 2 + trt)
    tft_rim_inner = shp_box(tcx - tbw / 2, tcy - tbh / 2, tcx + tbw / 2, tcy + tbh / 2)
    tft_wire_slot = shp_box(tcx - p["tft_wire_gap"] / 2, tcy + tbh / 2 - 1.0, tcx + p["tft_wire_gap"] / 2, tcy + tbh / 2 + trt + 1.0)
    tft_rim_2d = tft_rim_outer.difference(tft_rim_inner).difference(tft_wire_slot)
    add_solids.extend(list(shapely_to_cq_compound(tft_rim_2d, z_bot - p["tft_rim_h"], p["tft_rim_h"] + 0.2).Solids()))

    # 5. Underside 10mm LED 20x20 mm square PCB alignment rim (20.8 x 20.8 mm, -X wire gap)
    lcx, lcy = p["led_cx"], p["led_cy"]
    lbs = p["led_bay_size"]
    lrt = p["led_rim_t"]
    led_rim_outer = shp_box(lcx - lbs / 2 - lrt, lcy - lbs / 2 - lrt, lcx + lbs / 2 + lrt, lcy + lbs / 2 + lrt)
    led_rim_inner = shp_box(lcx - lbs / 2, lcy - lbs / 2, lcx + lbs / 2, lcy + lbs / 2)
    led_wire_slot = shp_box(lcx - lbs / 2 - lrt - 1.0, lcy - p["led_wire_gap"] / 2, lcx - lbs / 2 + 1.0, lcy + p["led_wire_gap"] / 2)
    led_rim_2d = led_rim_outer.difference(led_rim_inner).difference(led_wire_slot)
    add_solids.extend(list(shapely_to_cq_compound(led_rim_2d, z_bot - p["led_rim_h"], p["led_rim_h"] + 0.2).Solids()))

    # 6. Underside Active Buzzer retaining cradle
    cradle_outer = Point(p["buz_cx"], p["buz_cy"]).buffer(p["buz_cradle_od"] / 2.0, resolution=32)
    cradle_inner = Point(p["buz_cx"], p["buz_cy"]).buffer(p["buz_cradle_id"] / 2.0, resolution=32)
    cradle_slot = shp_box(
        p["buz_cx"] - p["buz_cradle_od"],
        p["buz_cy"] - p["buz_slot_w"] / 2.0,
        p["buz_cx"],
        p["buz_cy"] + p["buz_slot_w"] / 2.0,
    )
    cradle_geom = cradle_outer.difference(cradle_inner).difference(cradle_slot)
    add_solids.extend(list(shapely_to_cq_compound(cradle_geom, z_bot - p["buz_cradle_h"], p["buz_cradle_h"] + 0.2).Solids()))

    # 7. Underside hinge-friendly cable-tie post (prevents wire pull when lifting lid)
    add_solids.append(make_downward_grooved_post(p["lid_tie_x"], p["lid_tie_y"], z_bot, 6.5, 7.0, 3.2))

    lid = lid.union(cq.Compound.makeCompound(add_solids))

    # 8. Cutouts: N/S tab through-slots, W/E pry bevels, TFT window + bevel, LED hole, Buzzer grille
    # 8a. North & South enclosed tab through-slots (60.8 x 3.6 mm)
    s_slot = rounded_rect_polygon(L / 2.0, p["slot_center_inset"], p["slot_w"], p["slot_t"], 0.6)
    n_slot = rounded_rect_polygon(L / 2.0, W - p["slot_center_inset"], p["slot_w"], p["slot_t"], 0.6)
    cut_solids.extend(list(shapely_to_cq_compound(s_slot.union(n_slot), z_bot - 1.0, p["lid_t"] + 2.0).Solids()))

    # 8b. West & East discreet 45-deg finger-lift pry bevels (at Y=112)
    pw, pd = p["pry_notch_w"], p["pry_notch_d"]
    cut_solids.append(make_xz_prism_along_y(W / 2.0, pw, [(-0.2, z_bot - 0.2), (pd, z_bot - 0.2), (-0.2, z_bot + pd)]))
    cut_solids.append(make_xz_prism_along_y(W / 2.0, pw, [(L + 0.2, z_bot - 0.2), (L - pd, z_bot - 0.2), (L + 0.2, z_bot + pd)]))

    # 8c. TFT viewing window
    tft_win_poly = rounded_rect_polygon(p["tft_cx"], p["tft_cy"], p["tft_win_w"], p["tft_win_h"], p["tft_win_r"])
    cut_solids.extend(list(shapely_to_cq_compound(tft_win_poly, z_bot - 1.0, p["lid_t"] + 2.0).Solids()))

    # 8d. 10mm Red LED through-hole (Ø11.6 mm)
    led_hole = (
        cq.Workplane("XY")
        .workplane(offset=z_bot - 1.0)
        .center(p["led_cx"], p["led_cy"])
        .circle(p["led_hole_d"] / 2.0)
        .extrude(p["lid_t"] + 2.0)
    )
    cut_solids.append(led_hole.val())

    # 8e. Buzzer plum-blossom acoustic grille
    grille_holes = [(0.0, 0.0, 3.2)]
    for k in range(6):
        ang = np.deg2rad(k * 60.0)
        grille_holes.append((5.5 * np.cos(ang), 5.5 * np.sin(ang), 2.8))
    for k in range(12):
        ang = np.deg2rad(k * 30.0)
        grille_holes.append((9.5 * np.cos(ang), 9.5 * np.sin(ang), 2.2))

    for gx, gy, gd in grille_holes:
        gh = (
            cq.Workplane("XY")
            .workplane(offset=z_bot - 1.0)
            .center(p["buz_cx"] + gx, p["buz_cy"] + gy)
            .circle(gd / 2.0)
            .extrude(p["lid_t"] + 2.0)
        )
        cut_solids.append(gh.val())

    lid_solid = lid.cut(cq.Compound.makeCompound(cut_solids))

    # 8f. 0.8mm 45-deg cosmetic bevel on top face around TFT viewing window
    bv = p["tft_bevel"]
    w_bot = cq.Workplane("XY").workplane(offset=z_top - bv).center(p["tft_cx"], p["tft_cy"]).rect(p["tft_win_w"], p["tft_win_h"])
    w_top = w_bot.workplane(offset=bv + 0.05).rect(p["tft_win_w"] + 2 * (bv + 0.05), p["tft_win_h"] + 2 * (bv + 0.05))
    lid_solid = lid_solid.cut(w_top.loft(combine=True))

    # 9. Dual-color flush accent geometry (0.8 mm) & single-color engraved lid (0.6 mm)
    accent_comp = build_lid_accent_geometry(p, z_top, p["inlay_depth"])
    lid_accent = cq.Workplane("XY").add(accent_comp)
    lid_main = lid_solid.cut(accent_comp)

    mono_comp = build_lid_accent_geometry(p, z_top, p["mono_engrave_depth"])
    lid_singlecolor = lid_solid.cut(mono_comp)

    return lid_main, lid_accent, lid_singlecolor


# ==============================================================================
# 5. PRINT ORIENTATION TRANSFORMS & EXPORTS (STL / STEP / 3MF)
# ==============================================================================
def to_print_bottom(wp: cq.Workplane, p: dict) -> cq.Workplane:
    """Rotate +90° around Z (so X_bed=224, Y_bed=240) and center XY at (0,0) with Z_min=0."""
    L, W = p["outer_l"], p["outer_w"]
    return (
        wp.translate((-L / 2.0, -W / 2.0, 0.0))
        .rotate((0, 0, 0), (0, 0, 1), 90.0)
    )


def to_print_lid(wp: cq.Workplane, p: dict) -> cq.Workplane:
    """Center XY, flip 180° around X so top face sits at Z=0, then rotate +90° around Z."""
    L, W, H = p["outer_l"], p["outer_w"], p["outer_h"]
    return (
        wp.translate((-L / 2.0, -W / 2.0, -H))
        .rotate((0, 0, 0), (1, 0, 0), 180.0)
        .rotate((0, 0, 0), (0, 0, 1), 90.0)
    )


def export_dualcolor_3mf(main_stl: str, accent_stl: str, out_3mf: str) -> None:
    """Package lid_main (Glacier White) + lid_accent (Tech Cobalt Blue) into one Bambu-ready 3MF assembly."""
    mesh_main = trimesh.load(main_stl, force="mesh")
    mesh_accent = trimesh.load(accent_stl, force="mesh")

    ns_core = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    ET.register_namespace("", ns_core)

    model = ET.Element(f"{{{ns_core}}}model", {
        "unit": "millimeter",
        "xml:lang": "en-US",
    })
    resources = ET.SubElement(model, f"{{{ns_core}}}resources")

    basemats = ET.SubElement(resources, f"{{{ns_core}}}basematerials", {"id": "1"})
    ET.SubElement(basemats, f"{{{ns_core}}}base", {"name": "Glacier White", "displaycolor": "#F2F5F9FF"})
    ET.SubElement(basemats, f"{{{ns_core}}}base", {"name": "Tech Cobalt Blue", "displaycolor": "#154C99FF"})

    def add_mesh_object(obj_id: str, name: str, pindex: str, m: trimesh.Trimesh):
        obj = ET.SubElement(resources, f"{{{ns_core}}}object", {
            "id": obj_id,
            "type": "model",
            "name": name,
            "pid": "1",
            "pindex": pindex,
        })
        mesh_el = ET.SubElement(obj, f"{{{ns_core}}}mesh")
        verts_el = ET.SubElement(mesh_el, f"{{{ns_core}}}vertices")
        for x, y, z in m.vertices:
            ET.SubElement(verts_el, f"{{{ns_core}}}vertex", {
                "x": f"{x:.5f}",
                "y": f"{y:.5f}",
                "z": f"{z:.5f}",
            })
        tris_el = ET.SubElement(mesh_el, f"{{{ns_core}}}triangles")
        for v1, v2, v3 in m.faces:
            ET.SubElement(tris_el, f"{{{ns_core}}}triangle", {
                "v1": str(int(v1)),
                "v2": str(int(v2)),
                "v3": str(int(v3)),
            })

    add_mesh_object("2", "node01_lid_main", "0", mesh_main)
    add_mesh_object("3", "node01_lid_accent", "1", mesh_accent)

    asm_obj = ET.SubElement(resources, f"{{{ns_core}}}object", {
        "id": "4",
        "type": "model",
        "name": "NODE01_Lid_DualColor",
    })
    comps = ET.SubElement(asm_obj, f"{{{ns_core}}}components")
    ET.SubElement(comps, f"{{{ns_core}}}component", {"objectid": "2"})
    ET.SubElement(comps, f"{{{ns_core}}}component", {"objectid": "3"})

    build_el = ET.SubElement(model, f"{{{ns_core}}}build")
    ET.SubElement(build_el, f"{{{ns_core}}}item", {"objectid": "4"})

    model_xml = ET.tostring(model, encoding="utf-8", xml_declaration=True)

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-printing.3dprinting.model+xml" />\n'
        '</Types>\n'
    ).encode("utf-8")

    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />\n'
        '</Relationships>\n'
    ).encode("utf-8")

    with zipfile.ZipFile(out_3mf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("3D/3dmodel.model", model_xml)


def main():
    out_dir = Path(PARAMS["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/4] Building Bottom Box (v2.0 Smooth Floor + N/S Tabs + W/N/E Cutouts)...", flush=True)
    box_asm = build_bottom_box(PARAMS)
    box_print = to_print_bottom(box_asm, PARAMS)

    print("[2/4] Building Top Lid (v2.0 N/S Slots + Exact TFT/LED Mounts + Dual-Color)...", flush=True)
    lid_main_asm, lid_accent_asm, lid_mono_asm = build_top_lid(PARAMS)
    lid_main_print = to_print_lid(lid_main_asm, PARAMS)
    lid_accent_print = to_print_lid(lid_accent_asm, PARAMS)
    lid_mono_print = to_print_lid(lid_mono_asm, PARAMS)

    print("[3/4] Exporting STLs & STEPs...", flush=True)
    p_box_stl = str(out_dir / "node01_box_bottom.stl")
    p_lid_main_stl = str(out_dir / "node01_box_lid_main.stl")
    p_lid_accent_stl = str(out_dir / "node01_box_lid_accent.stl")
    p_lid_mono_stl = str(out_dir / "node01_box_lid_singlecolor.stl")

    cq.exporters.export(box_print, p_box_stl, tolerance=0.05, angularTolerance=0.1)
    cq.exporters.export(lid_main_print, p_lid_main_stl, tolerance=0.05, angularTolerance=0.1)
    cq.exporters.export(lid_accent_print, p_lid_accent_stl, tolerance=0.03, angularTolerance=0.08)
    cq.exporters.export(lid_mono_print, p_lid_mono_stl, tolerance=0.05, angularTolerance=0.1)

    cq.exporters.export(box_asm, str(out_dir / "node01_box_bottom.step"))
    cq.exporters.export(lid_main_asm, str(out_dir / "node01_box_lid_main.step"))
    cq.exporters.export(lid_accent_asm, str(out_dir / "node01_box_lid_accent.step"))

    print("[4/4] Packaging Bambu Studio Dual-Color 3MF...", flush=True)
    p_3mf = str(out_dir / "node01_box_lid_dualcolor.3mf")
    export_dualcolor_3mf(p_lid_main_stl, p_lid_accent_stl, p_3mf)

    print("v2.0 generation complete! Files written to:", out_dir, flush=True)


if __name__ == "__main__":
    main()
