"""
Render a 3-panel 3D preview of the v2.2 Single-Nozzle (0.6 mm engraved) enclosure
from actual exported STLs (node01_box_bottom.stl + node01_box_lid_singlecolor.stl).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import numpy as np
from PIL import Image
import trimesh

from generate_enclosure import PARAMS
from render_and_verify import _rasterize_tris, _transform_mesh_to_assembled


def render_with_groove_ao(
    parts: list[tuple[np.ndarray, np.ndarray, tuple[float, float, float], bool]],
    azim_deg: float,
    elev_deg: float,
    img_w: int = 1120,
    img_h: int = 860,
    bg_rgb: tuple[int, int, int] = (38, 48, 64),
    margin: float = 0.12,
) -> Image.Image:
    az, el = np.deg2rad(azim_deg), np.deg2rad(elev_deg)
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    up_world = np.array([0.0, 0.0, 1.0])
    right = np.cross(up_world, eye)
    right /= np.linalg.norm(right)
    up = np.cross(eye, right)
    up /= np.linalg.norm(up)
    V_mat = np.vstack([right, up, eye])

    # Raking studio light to highlight 0.6mm engraved relief
    L_key = np.array([-0.68, 0.42, 0.60]); L_key /= np.linalg.norm(L_key)
    L_fill = np.array([0.65, -0.35, 0.67]); L_fill /= np.linalg.norm(L_fill)

    all_cam = np.vstack([verts @ V_mat.T for verts, _, _, _ in parts])
    xmin, ymin, _ = all_cam.min(axis=0)
    xmax, ymax, _ = all_cam.max(axis=0)

    span = max((xmax - xmin) / (img_w * (1 - 2 * margin)), (ymax - ymin) / (img_h * (1 - 2 * margin)))
    scale = 1.0 / span
    cx_cam = 0.5 * (xmin + xmax)
    cy_cam = 0.5 * (ymin + ymax)

    zbuf = np.full((img_h, img_w), -1e18, dtype=np.float64)
    img = np.zeros((img_h, img_w, 3), dtype=np.uint8)
    img[:, :, 0] = bg_rgb[0]
    img[:, :, 1] = bg_rgb[1]
    img[:, :, 2] = bg_rgb[2]

    for verts, faces, base_rgb, apply_groove_ao in parts:
        # Compute world normals & centroids for physical AO in 0.6mm engraved grooves
        wp0 = verts[faces[:, 0]]
        wp1 = verts[faces[:, 1]]
        wp2 = verts[faces[:, 2]]
        wnorm = np.cross(wp1 - wp0, wp2 - wp0)
        wnorm_len = np.linalg.norm(wnorm, axis=1, keepdims=True)
        valid = wnorm_len[:, 0] > 1e-10
        wnorm = wnorm[valid] / wnorm_len[valid]
        f_valid = faces[valid]
        w_cent_z = ((wp0[valid, 2] + wp1[valid, 2] + wp2[valid, 2]) / 3.0)

        vc = verts @ V_mat.T
        sx = (vc[:, 0] - cx_cam) * scale + img_w * 0.5
        sy = img_h * 0.5 - (vc[:, 1] - cy_cam) * scale
        sz = vc[:, 2]

        p0 = vc[f_valid[:, 0]]
        p1 = vc[f_valid[:, 1]]
        p2 = vc[f_valid[:, 2]]
        cnorm = np.cross(p1 - p0, p2 - p0)
        cnorm /= np.linalg.norm(cnorm, axis=1, keepdims=True)

        front = cnorm[:, 2] > -0.02
        cnorm = cnorm[front]
        wnorm_f = wnorm[front]
        w_cent_zf = w_cent_z[front]
        f_front = f_valid[front]

        ndotl1 = np.clip(cnorm @ L_key, 0.0, 1.0)
        ndotl2 = np.clip(cnorm @ L_fill, 0.0, 1.0)
        intensity = 0.36 + 0.50 * ndotl1 + 0.16 * ndotl2

        if apply_groove_ao:
            # Darken 0.6mm recessed groove floors (Z≈94.4) and bevel walls (94.4<Z<95.0) naturally
            in_groove_floor = (w_cent_zf > 94.30) & (w_cent_zf < 94.52) & (wnorm_f[:, 2] > 0.85)
            in_groove_wall = (w_cent_zf >= 94.40) & (w_cent_zf <= 94.98) & (np.abs(wnorm_f[:, 2]) < 0.25)
            intensity = np.where(in_groove_floor, intensity * 0.72, intensity)
            intensity = np.where(in_groove_wall, intensity * 0.84, intensity)

        intensity = np.clip(intensity, 0.0, 1.02)
        cr = np.clip(base_rgb[0] * intensity, 0, 255).astype(np.uint8)
        cg = np.clip(base_rgb[1] * intensity, 0, 255).astype(np.uint8)
        cb = np.clip(base_rgb[2] * intensity, 0, 255).astype(np.uint8)

        _rasterize_tris(
            sx[f_front[:, 0]], sy[f_front[:, 0]], sz[f_front[:, 0]],
            sx[f_front[:, 2]], sy[f_front[:, 2]], sz[f_front[:, 2]],
            sx[f_front[:, 1]], sy[f_front[:, 1]], sz[f_front[:, 1]],
            cr, cg, cb, zbuf, img, img_w, img_h
        )

    return Image.fromarray(img, mode="RGB")


def main():
    out_dir = Path(PARAMS["out_dir"])
    H = PARAMS["outer_h"]

    m_box = trimesh.load(str(out_dir / "node01_box_bottom.stl"), force="mesh")
    m_lid = trimesh.load(str(out_dir / "node01_box_lid_singlecolor.stl"), force="mesh")

    v_box, f_box = _transform_mesh_to_assembled(m_box, False, H)
    v_lid, f_lid = _transform_mesh_to_assembled(m_lid, True, H)

    # Panel 1: Matte Glacier White / Mist Light Gray (Single-Color)
    im1 = render_with_groove_ao(
        [(v_box, f_box, (226.0, 232.0, 240.0), False), (v_lid, f_lid, (240.0, 244.0, 248.0), True)],
        azim_deg=-52.0, elev_deg=35.0, margin=0.13
    )

    # Panel 2: Close-up Tilted Top View of Lid Only (showing crisp 0.6mm engraving & 90.8x5.8 slots)
    im2 = render_with_groove_ao(
        [(v_lid, f_lid, (238.0, 242.0, 247.0), True)],
        azim_deg=-72.0, elev_deg=58.0, margin=0.07
    )

    # Panel 3: Matte Dark Space Gray / Charcoal (Single-Color alternative filament)
    im3 = render_with_groove_ao(
        [(v_box, f_box, (88.0, 96.0, 108.0), False), (v_lid, f_lid, (98.0, 106.0, 118.0), True)],
        azim_deg=-52.0, elev_deg=35.0, margin=0.13
    )

    fig, axes = plt.subplots(1, 3, figsize=(19.5, 6.8), dpi=200)
    fig.patch.set_facecolor("#FFFFFF")
    fp_cn = FontProperties(fname=r"C:\Windows\Fonts\msyh.ttc")
    fig.suptitle(
        "智哨防灾 NODE-01 单喷嘴版 (v2.2) — 0.6 mm 浅凹刻文字实打效果预览（仅用主/左喷嘴）",
        fontproperties=fp_cn, fontsize=15, fontweight="bold", y=0.96, color="#0F172A"
    )

    panels = [
        (axes[0], im1, "效果 A：哑光冰川白 / 浅雾灰（清爽科研风，凹槽阴影自然立体）"),
        (axes[1], im2, "顶盖斜俯视特写（0.6 mm 浅凹刻铭牌 + 90.8×5.8 mm 插缝细节）"),
        (axes[2], im3, "效果 B：哑光深空灰（同文件换深色 PLA/PETG 耗材参考效果）"),
    ]
    for ax, im, title in panels:
        ax.imshow(im)
        ax.set_title(title, fontproperties=fp_cn, fontsize=10.5, pad=8, color="#1E293B")
        ax.axis("off")

    plt.tight_layout(rect=[0, 0.01, 1, 0.91])
    out_png = out_dir / "node01_singlecolor_preview_v2_2.png"
    fig.savefig(str(out_png), dpi=200)
    plt.close(fig)
    print(f"Saved single-color preview: {out_png}", flush=True)


if __name__ == "__main__":
    main()
