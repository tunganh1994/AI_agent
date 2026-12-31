"""NGS Reusable Data-Driven Creature Production Pipeline.

Drives end-to-end 2D/HD-2D creature sprite production strictly from a declarative `creature_spec.json`
with ZERO creature-specific hardcoded algorithms:
  Stage 1: Automated Alpha Extraction + Ground-Shadow Removal + Halo Decontamination
  Stage 2: Data-Driven Multi-Part Layer Segmentation & Interior-Only Padding
  Stage 3: 5-Animation Generation (idle, secondary_action, attack, hit, ko) + Elemental Projectile VFX
  Stage 4: Automated Quantitative QA, Contact Sheets, Zoom QA Strips & Preview GIFs
  Stage 5: Mobile-Safe (<=4096x4096) Trimmed Shared Atlas Packing + 58-Frame Pivot/Bleed Audit + Godot .tres Export
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("arialbd.ttf", "DejaVuSans-Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def composite_rgba(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    """Porter-Duff Source-Over RGBA compositing (uint8 -> uint8)."""
    sa = src[:, :, 3:4].astype(np.float32) / 255.0
    da = dst[:, :, 3:4].astype(np.float32) / 255.0
    oa = sa + da * (1.0 - sa)
    safe_oa = np.maximum(oa, 1e-6)
    out_rgb = (src[:, :, :3].astype(np.float32) * sa + dst[:, :, :3].astype(np.float32) * da * (1.0 - sa)) / safe_oa
    out = np.zeros_like(dst)
    out[:, :, :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(oa[:, :, 0] * 255.0, 0, 255).astype(np.uint8)
    return out


def on_bg(rgba: np.ndarray, bg_rgb: tuple[int, int, int]) -> Image.Image:
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    bg = np.array(bg_rgb, dtype=np.float32)[None, None, :]
    comp = rgba[:, :, :3].astype(np.float32) * a + bg * (1.0 - a)
    return Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")


def on_checker(rgba: np.ndarray, tile: int = 12) -> Image.Image:
    h, w, _ = rgba.shape
    yy, xx = np.indices((h, w))
    chk = ((xx // tile) + (yy // tile)) % 2 == 0
    bg = np.where(chk[:, :, None], np.array([224, 228, 236], dtype=np.float32), np.array([176, 182, 194], dtype=np.float32))
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    comp = rgba[:, :, :3].astype(np.float32) * a + bg * (1.0 - a)
    return Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")


def shift_rigid_xy(img: np.ndarray, dx: int, dy: int) -> np.ndarray:
    if dx == 0 and dy == 0:
        return img.copy()
    h, w, _ = img.shape
    out = np.zeros_like(img)
    sx0, sx1 = max(0, -dx), min(w, w - dx)
    sy0, sy1 = max(0, -dy), min(h, h - dy)
    dx0, dy0 = max(0, dx), max(0, dy)
    out[dy0 : dy0 + (sy1 - sy0), dx0 : dx0 + (sx1 - sx0), :] = img[sy0:sy1, sx0:sx1, :]
    return out


def _catmull_rom_closed(pts: list[tuple[float, float]], samples_per_seg: int = 8) -> list[tuple[float, float]]:
    n = len(pts)
    out: list[tuple[float, float]] = []
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        for s in range(samples_per_seg):
            t = s / float(samples_per_seg)
            t2, t3 = t * t, t * t * t
            x = 0.5 * (
                2.0 * p1[0]
                + (-p0[0] + p2[0]) * t
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                2.0 * p1[1]
                + (-p0[1] + p2[1]) * t
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
            )
            out.append((x, y))
    return out


def _rgb_filter_mask(rgb: np.ndarray, flt: dict[str, Any] | None) -> np.ndarray:
    h, w, _ = rgb.shape
    if not flt:
        return np.ones((h, w), dtype=bool)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    m = np.ones((h, w), dtype=bool)
    if "r_min" in flt:
        m &= r >= flt["r_min"]
    if "r_max" in flt:
        m &= r <= flt["r_max"]
    if "g_min" in flt:
        m &= g >= flt["g_min"]
    if "g_max" in flt:
        m &= g <= flt["g_max"]
    if "b_min" in flt:
        m &= b >= flt["b_min"]
    if "b_max" in flt:
        m &= b <= flt["b_max"]
    if "g_minus_b_min" in flt:
        m &= (g.astype(np.int16) - b.astype(np.int16)) >= flt["g_minus_b_min"]
    if "b_minus_r_min" in flt:
        m &= (b.astype(np.int16) - r.astype(np.int16)) >= flt["b_minus_r_min"]
    return m


def _polygon_mask(h: int, w: int, pts: list[list[int]]) -> np.ndarray:
    im = Image.new("L", (w, h), 0)
    ImageDraw.Draw(im).polygon([(int(x), int(y)) for x, y in pts], fill=255)
    return np.array(im) > 0


# ---------------------------------------------------------------------------
# Stage 1: Generic Alpha Extraction & Halo Decontamination
# ---------------------------------------------------------------------------
def extract_alpha_clean(src_rgb: np.ndarray, spec: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    h, w, _ = src_rgb.shape
    cfg = spec.get("alpha_extraction", {})
    bg_dist_thresh = float(cfg.get("bg_dist_thresh", 34.0))
    shadow_dist_thresh = float(cfg.get("shadow_dist_thresh", 92.0))
    shadow_min_y = int(cfg.get("shadow_min_y", 390))
    shadow_max_sat = float(cfg.get("shadow_max_sat", 0.30))
    shadow_min_luma = float(cfg.get("shadow_min_luma", 172.0))

    # Estimate studio background color from 4 image corners
    corners = np.concatenate([
        src_rgb[0:12, 0:12].reshape(-1, 3),
        src_rgb[0:12, -12:].reshape(-1, 3),
        src_rgb[-12:, 0:12].reshape(-1, 3),
        src_rgb[-12:, -12:].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(corners, axis=0).astype(np.float32)

    rgb_f = src_rgb.astype(np.float32)
    dist_bg = np.linalg.norm(rgb_f - bg_med[None, None, :], axis=2)
    cmax = np.max(rgb_f, axis=2)
    cmin = np.min(rgb_f, axis=2)
    sat = (cmax - cmin) / np.maximum(cmax, 1.0)
    luma = 0.299 * rgb_f[:, :, 0] + 0.587 * rgb_f[:, :, 1] + 0.114 * rgb_f[:, :, 2]

    yy, _ = np.indices((h, w))
    # Cool/neutral pale ground shadows (B >= R - 4) cleanly distinguish painted floor shadows from warm cream claws (R > B + 12)!
    is_cool_ground_shadow = (
        (yy >= shadow_min_y)
        & (dist_bg <= shadow_dist_thresh)
        & (sat <= shadow_max_sat)
        & (luma >= shadow_min_luma)
        & (rgb_f[:, :, 2] >= rgb_f[:, :, 0] - 4.0)
    )
    is_bg_candidate = (dist_bg <= bg_dist_thresh) | is_cool_ground_shadow

    # Flood-fill strictly from image perimeter so internal white sclera / cream claws are NEVER eaten!
    labeled, _ = ndimage.label(is_bg_candidate)
    border_labels = set(np.unique(labeled[0, :]).tolist())
    border_labels |= set(np.unique(labeled[-1, :]).tolist())
    border_labels |= set(np.unique(labeled[:, 0]).tolist())
    border_labels |= set(np.unique(labeled[:, -1]).tolist())
    border_labels.discard(0)
    outer_bg = np.isin(labeled, list(border_labels))

    # Optional enclosed pocket cleanup (bright studio background OR enclosed cool ground shadow between legs, strictly outside protected boxes)
    protected = np.zeros((h, w), dtype=bool)
    for box in cfg.get("protected_boxes", []):
        x0, y0, x1, y1 = [int(v) for v in box]
        protected[y0 : y1 + 1, x0 : x1 + 1] = True
    pocket_dist = float(cfg.get("pocket_dist_thresh", 22.0))
    enclosed_pockets = (~outer_bg) & (
        ((~protected) & (dist_bg <= pocket_dist) & (sat <= 0.10) & (luma >= 225.0))
        | (is_cool_ground_shadow & (luma >= 182.0))
    )
    bg_mask = outer_bg | enclosed_pockets

    # Keep only the main foreground creature (drop any stray watermark or 1-3px corner noise!)
    fg_raw = ~bg_mask
    fg_lbl, n_fg = ndimage.label(fg_raw)
    if n_fg > 1:
        sizes = ndimage.sum(fg_raw, fg_lbl, range(1, n_fg + 1))
        main_id = int(np.argmax(sizes)) + 1
        fg_mask = fg_lbl == main_id
    else:
        fg_mask = fg_raw

    # Compute smooth anti-aliased alpha ramp on 1-2px perimeter ring & decontaminate white fringe!
    # Erode 1px for solid opaque core; outer 1px fringe blended softly by distance from bg_med
    core = ndimage.binary_erosion(fg_mask, iterations=1)
    fringe = fg_mask & (~core)
    alpha = np.zeros((h, w), dtype=np.uint8)
    alpha[core] = 255

    # On fringe pixels, keep dark navy outlines opaque; soften bright whitish AA fringe
    fringe_alpha = np.clip((dist_bg - 14.0) / 55.0, 0.0, 1.0)
    fringe_alpha = np.where(luma < 140.0, np.maximum(fringe_alpha, 0.88), fringe_alpha)
    alpha[fringe] = np.clip(fringe_alpha[fringe] * 255.0, 0, 255).astype(np.uint8)

    # Decontaminate semi-transparent fringe RGB toward nearest solid interior pixel (eliminates white halo on dark BG!)
    out_rgb = src_rgb.copy()
    semi = (alpha > 0) & (alpha < 250)
    if semi.any() and core.any():
        _, inds = ndimage.distance_transform_edt(~core, return_indices=True)
        nearest_rgb = src_rgb[inds[0], inds[1]]
        blend = np.where(luma[semi] > 165.0, 0.78, 0.35)[:, None]
        out_rgb[semi] = np.clip(
            src_rgb[semi].astype(np.float32) * (1.0 - blend) + nearest_rgb[semi].astype(np.float32) * blend,
            0,
            255,
        ).astype(np.uint8)

    rgba = np.dstack([out_rgb, alpha])
    ys = np.where(alpha > 20)[0]
    white_halo_px = int((semi & (luma > 215.0) & (alpha > 90)).sum())
    stats = {
        "bg_median_rgb": [round(float(v), 1) for v in bg_med],
        "alpha_coverage_pct": round(float((alpha > 0).mean() * 100.0), 2),
        "opaque_px": int((alpha >= 250).sum()),
        "semi_transparent_px": int(((alpha > 0) & (alpha < 250)).sum()),
        "transparent_px": int((alpha == 0).sum()),
        "enclosed_pockets_removed_px": int(enclosed_pockets.sum()),
        "white_halo_risk_px": white_halo_px,
        "ground_max_y": int(ys.max()) if len(ys) else 0,
    }
    return rgba, stats


# ---------------------------------------------------------------------------
# Stage 2: Generic Multi-Part Layer Segmentation & Interior-Only Padding
# ---------------------------------------------------------------------------
def pad_layer_from_interior(layer: np.ndarray, pad_px: int, pad_direction_y: int = 1, occluder_mask: np.ndarray | None = None) -> np.ndarray:
    """Pad a behind-layer strictly into the hidden overlap zone behind `occluder_mask` using clean interior colors
    (never dark outlines and never hanging outside free petal/leaf/wing tips!) so swaying/rotating NEVER exposes seam gaps.
    """
    if pad_px <= 0:
        return layer.copy()
    a = layer[:, :, 3] > 20
    if not a.any():
        return layer.copy()
    rgb = layer[:, :, :3].astype(np.float32)
    luma = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    interior = ndimage.binary_erosion(a, iterations=2) & (luma > 75.0)
    if not interior.any():
        interior = a

    struct = np.zeros((pad_px * 2 + 1, 9), dtype=bool)
    if pad_direction_y >= 0:
        struct[pad_px:, :] = True
    else:
        struct[: pad_px + 1, :] = True
    expanded = ndimage.binary_dilation(a, structure=struct)
    pad_zone = expanded & (~a)
    if occluder_mask is not None:
        # Restrict padding strictly inside the body/occluder silhouette so free outer tips stay 100% razor-sharp!
        pad_zone &= ndimage.binary_dilation(occluder_mask, iterations=2)

    out = layer.copy()
    if pad_zone.any():
        _, inds = ndimage.distance_transform_edt(~interior, return_indices=True)
        out[pad_zone, :3] = layer[inds[0][pad_zone], inds[1][pad_zone], :3]
        out[pad_zone, 3] = 255
    return out


def segment_rig_parts(rgba: np.ndarray, spec: dict[str, Any]) -> tuple[np.ndarray, list[dict[str, Any]]]:
    h, w, _ = rgba.shape
    a_bin = rgba[:, :, 3] > 0
    rgb = rgba[:, :, :3]
    claimed = np.zeros((h, w), dtype=bool)
    raw_parts: list[tuple[dict[str, Any], np.ndarray]] = []

    for pdef in spec.get("secondary_parts", []):
        pmask = np.zeros((h, w), dtype=bool)
        if "polygon" in pdef:
            pmask = _polygon_mask(h, w, pdef["polygon"]) & a_bin
        elif "box" in pdef:
            x0, y0, x1, y1 = [int(v) for v in pdef["box"]]
            pmask[y0 : y1 + 1, x0 : x1 + 1] = True
            pmask &= a_bin

        if "exclude_rgb_filter" in pdef:
            excl = _rgb_filter_mask(rgb, pdef["exclude_rgb_filter"])
            pmask &= (~excl)

        pmask &= (~claimed)
        lbl, n_c = ndimage.label(pmask)
        clean_mask = np.zeros_like(pmask)
        if n_c > 0:
            sizes = ndimage.sum(pmask, lbl, range(1, n_c + 1))
            for cid, sz in enumerate(sizes, start=1):
                if sz >= int(pdef.get("min_component_px", 40)):
                    clean_mask |= lbl == cid

        claimed |= clean_mask
        raw_parts.append((pdef, clean_mask))

    body_mask = a_bin & (~claimed)
    blbl, bn = ndimage.label(body_mask)
    body_clean = np.zeros_like(body_mask)
    if bn > 0:
        bsizes = ndimage.sum(body_mask, blbl, range(1, bn + 1))
        for cid, sz in enumerate(bsizes, start=1):
            if sz >= 30:
                body_clean |= blbl == cid
    body_layer = np.zeros_like(rgba)
    body_layer[body_clean] = rgba[body_clean]

    parts_out: list[dict[str, Any]] = []
    for pdef, clean_mask in raw_parts:
        layer = np.zeros_like(rgba)
        layer[clean_mask] = rgba[clean_mask]
        occluder = body_clean if pdef.get("z_order", "behind") == "behind" else None
        padded = pad_layer_from_interior(layer, int(pdef.get("pad_px", 14)), int(pdef.get("pad_dir_y", 1)), occluder)
        parts_out.append({
            "spec": pdef,
            "raw_px": int(clean_mask.sum()),
            "layer": padded,
        })
    return body_layer, parts_out


def warp_part_articulated(
    layer: np.ndarray,
    pivot_xy: tuple[float, float],
    angle_deg: float,
    scale_x: float,
    scale_y: float,
    dx: float,
    dy: float,
    wave_amp: float = 0.0,
    wave_phase: float = 0.0,
) -> np.ndarray:
    """Generic smooth articulated part warp (rotation + squash/stretch + optional organic wave around pivot)."""
    if (
        abs(angle_deg) < 1e-3
        and abs(scale_x - 1.0) < 1e-3
        and abs(scale_y - 1.0) < 1e-3
        and abs(dx) < 1e-3
        and abs(dy) < 1e-3
        and abs(wave_amp) < 1e-3
    ):
        return layer.copy()
    h, w, _ = layer.shape
    px, py = pivot_xy
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    yy, xx = np.indices((h, w), dtype=np.float32)
    rx = xx - (px + dx)
    ry = yy - (py + dy)
    if abs(wave_amp) > 1e-3:
        dist = np.hypot(rx, ry) / 140.0
        ry = ry - wave_amp * np.clip(dist, 0.0, 1.5) * np.sin(rx * 0.025 + wave_phase)
    ux = (c * rx + s * ry) / max(0.2, scale_x)
    uy = (-s * rx + c * ry) / max(0.2, scale_y)
    sx = px + ux
    sy = py + uy
    out = np.zeros_like(layer)
    for ch in range(4):
        out[:, :, ch] = np.clip(
            ndimage.map_coordinates(layer[:, :, ch].astype(np.float32), [sy, sx], order=1, mode="constant", cval=0.0),
            0,
            255,
        ).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# Generic Body Deformations (Grounded Breathing, Grounded Lean, Knockback, Collapse)
# ---------------------------------------------------------------------------
def warp_body_grounded_breathe(img: np.ndarray, dy_top: float, upper_y: float, feet_y: float) -> np.ndarray:
    if abs(dy_top) < 1e-3:
        return img.copy()
    h, w, _ = img.shape
    yy, xx = np.indices((h, w), dtype=np.float32)
    t = np.clip((yy - upper_y) / max(1.0, feet_y - upper_y), 0.0, 1.0)
    fac = 0.5 * (1.0 + np.cos(np.pi * t))
    src_y = yy - dy_top * fac
    out = np.zeros_like(img)
    for ch in range(4):
        out[:, :, ch] = np.clip(
            ndimage.map_coordinates(img[:, :, ch].astype(np.float32), [src_y, xx], order=1, mode="constant", cval=0.0),
            0,
            255,
        ).astype(np.uint8)
    return out


def warp_body_grounded_lean(img: np.ndarray, dx_top: float, dx_foot: float, dy_top: float, upper_y: float, feet_y: float) -> np.ndarray:
    if abs(dx_top) < 1e-3 and abs(dx_foot) < 1e-3 and abs(dy_top) < 1e-3:
        return img.copy()
    h, w, _ = img.shape
    yy, xx = np.indices((h, w), dtype=np.float32)
    t = np.clip((yy - upper_y) / max(1.0, feet_y - upper_y), 0.0, 1.0)
    fac = 0.5 * (1.0 + np.cos(np.pi * t))
    src_x = xx - (dx_foot + (dx_top - dx_foot) * fac)
    src_y = yy - (dy_top * fac)
    out = np.zeros_like(img)
    for ch in range(4):
        out[:, :, ch] = np.clip(
            ndimage.map_coordinates(img[:, :, ch].astype(np.float32), [src_y, src_x], order=1, mode="constant", cval=0.0),
            0,
            255,
        ).astype(np.uint8)
    return out


def rotate_collapse_grounded(img: np.ndarray, angle_deg: float, pivot_xy: tuple[float, float], target_max_y: int, shift_x: float = 0.0) -> np.ndarray:
    if abs(angle_deg) < 0.1 and abs(shift_x) < 0.1:
        return img.copy()
    h, w, _ = img.shape
    pad = 128
    big = np.zeros((h + 2 * pad, w + 2 * pad, 4), dtype=np.uint8)
    big[pad : pad + h, pad : pad + w] = img
    bh, bw, _ = big.shape
    px, py = pivot_xy[0] + pad, pivot_xy[1] + pad
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    yy, xx = np.indices((bh, bw), dtype=np.float32)
    rx, ry = xx - px, yy - py
    sx = px + c * rx + s * ry
    sy = py - s * rx + c * ry
    rot = np.zeros_like(big)
    for ch in range(4):
        rot[:, :, ch] = np.clip(
            ndimage.map_coordinates(big[:, :, ch].astype(np.float32), [sy, sx], order=1, mode="constant", cval=0.0),
            0,
            255,
        ).astype(np.uint8)

    ys, xs = np.where(rot[:, :, 3] > 20)
    if len(ys) == 0:
        return np.zeros_like(img)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    crop = rot[y0 : y1 + 1, x0 : x1 + 1]
    ch_h, ch_w, _ = crop.shape
    scale = min(1.0, 480.0 / float(ch_w), 456.0 / float(ch_h))
    if scale < 0.999:
        nw, nh = max(1, int(round(ch_w * scale))), max(1, int(round(ch_h * scale)))
        crop = np.array(Image.fromarray(crop, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS), dtype=np.uint8)
        ch_h, ch_w = nh, nw

    dst_x = max(14, min(w - 14 - ch_w, int(round(w * 0.5 + shift_x - ch_w * 0.5))))
    dst_y = max(8, min(h - ch_h, target_max_y - ch_h + 1))
    out = np.zeros_like(img)
    out[dst_y : dst_y + ch_h, dst_x : dst_x + ch_w] = crop
    return out


# ---------------------------------------------------------------------------
# Generic Skin-Adaptive Expressions (Blink, Pain Wince, Half-Lid, KO X X, Open Mouth)
# ---------------------------------------------------------------------------
def build_harmonic_skin_patch(body: np.ndarray, spec: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, tuple[int, int, int]]:
    h, w, _ = body.shape
    yy, xx = np.indices((h, w))
    rgb = body[:, :, :3].astype(np.float32)
    alpha = body[:, :, 3] > 20

    eye_boxes = np.zeros((h, w), dtype=bool)
    for e in spec["eyes"]:
        x0, y0, x1, y1 = [int(v) for v in e["box"]]
        eye_boxes |= (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1)
    eye_boxes &= alpha

    is_skin = alpha & _rgb_filter_mask(body[:, :, :3], spec["skin_rgb_filter"])
    skin_med = tuple(int(v) for v in np.median(body[is_skin, :3], axis=0)) if is_skin.any() else (120, 180, 180)

    face_interior = ndimage.binary_erosion(alpha, iterations=4)
    eye_mask = ndimage.binary_dilation(eye_boxes & (~is_skin), iterations=1) & eye_boxes & face_interior
    skin_src = is_skin & (~eye_mask)

    filled = rgb.copy()
    for ch in range(3):
        val = np.where(skin_src, rgb[:, :, ch], 0.0)
        wgt = skin_src.astype(np.float32)
        num = ndimage.gaussian_filter(val, sigma=6.0)
        den = ndimage.gaussian_filter(wgt, sigma=6.0)
        est = np.where(den > 1e-4, num / np.maximum(den, 1e-4), float(skin_med[ch]))
        filled[:, :, ch] = np.where(eye_mask, est, rgb[:, :, ch])

    kernel = np.array([[0.0, 0.25, 0.0], [0.25, 0.0, 0.25], [0.0, 0.25, 0.0]], dtype=np.float32)
    boundary_ok = skin_src | eye_mask
    for _ in range(25):
        for ch in range(3):
            safe = np.where(boundary_ok, filled[:, :, ch], float(skin_med[ch]))
            nb = ndimage.convolve(safe, kernel, mode="nearest")
            filled[:, :, ch] = np.where(eye_mask, nb, filled[:, :, ch])

    skin_patch = np.zeros_like(body)
    skin_patch[eye_mask, :3] = np.clip(filled[eye_mask], 0, 255).astype(np.uint8)
    skin_patch[eye_mask, 3] = 255
    return skin_patch, eye_mask, skin_med


def render_generic_expression(
    h: int,
    w: int,
    skin_patch: np.ndarray,
    eye_mask: np.ndarray,
    skin_med: tuple[int, int, int],
    spec: dict[str, Any],
    mode: str,
    amount: float = 1.0,
) -> np.ndarray:
    """Data-driven facial expressions adapting automatically to any creature's eye boxes, mouth box & skin color."""
    if mode == "none" or amount <= 0.02:
        return np.zeros((h, w, 4), dtype=np.uint8)

    navy = tuple(spec.get("outline_rgba", [40, 36, 62, 255]))
    cavity = tuple(spec.get("mouth_cavity_rgba", [112, 34, 52, 255]))
    tongue = tuple(spec.get("tongue_rgba", [235, 102, 118, 255]))
    ss = 4
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    yy, _ = np.indices((h, w))

    if mode == "blink":
        lid_img = np.zeros_like(skin_patch)
        for e in spec["eyes"]:
            x0, y0, x1, y1 = [int(v) for v in e["box"]]
            lid_y = int(round(y0 + (y1 - y0) * (0.25 + 0.72 * amount)))
            m = eye_mask & (yy <= lid_y)
            lid_img[m] = skin_patch[m]
            cy = min(y1 - 2, lid_y)
            lw = 4 if (x1 - x0) > 35 else 3
            d.line([(x0 * ss, (cy - 2) * ss), (((x0 + x1) * 0.5) * ss, (cy + 2) * ss), (x1 * ss, (cy - 2) * ss)], fill=navy, width=lw * ss, joint="curve")
        lines = np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)
        return composite_rgba(lid_img, lines)

    if mode == "half":
        lid_img = np.zeros_like(skin_patch)
        for e in spec["eyes"]:
            x0, y0, x1, y1 = [int(v) for v in e["box"]]
            lid_y = int(round(y0 + (y1 - y0) * 0.56))
            m = eye_mask & (yy <= lid_y)
            lid_img[m] = skin_patch[m]
            lw = 4 if (x1 - x0) > 35 else 3
            d.line([(x0 * ss, lid_y * ss), (((x0 + x1) * 0.5) * ss, (lid_y + 1) * ss), (x1 * ss, (lid_y - 1) * ss)], fill=navy, width=lw * ss, joint="curve")
        lines = np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)
        return composite_rgba(lid_img, lines)

    if mode == "wince":
        for e in spec["eyes"]:
            x0, y0, x1, y1 = [int(v) for v in e["box"]]
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            rx, ry = (x1 - x0) * 0.34, (y1 - y0) * 0.30
            lw = 5 if (x1 - x0) > 35 else 4
            if e.get("side", "right") == "left":
                pts = [(cx - rx, cy - ry), (cx + rx, cy), (cx - rx, cy + ry)]
            else:
                pts = [(cx + rx, cy - ry), (cx - rx, cy), (cx + rx, cy + ry)]
            d.line([(px * ss, py * ss) for px, py in pts], fill=navy, width=lw * ss, joint="curve")

        # Curved clenched pain grimace over creature's mouth box
        mx0, my0, mx1, my1 = [int(v) for v in spec["mouth"]["box"]]
        mcx, mcy = (mx0 + mx1) * 0.5, (my0 + my1) * 0.5
        mw, mh = (mx1 - mx0) * 0.42, (my1 - my0) * 0.36
        mp = [
            ((mcx - mw) * ss, (mcy - mh * 0.4) * ss),
            (mcx * ss, (mcy - mh) * ss),
            ((mcx + mw) * ss, (mcy - mh * 0.5) * ss),
            ((mcx + mw * 0.9) * ss, (mcy + mh * 0.6) * ss),
            (mcx * ss, (mcy + mh) * ss),
            ((mcx - mw * 0.9) * ss, (mcy + mh * 0.6) * ss),
        ]
        d.polygon(mp, fill=(254, 250, 245, 255))
        d.line([((mcx - mw * 0.85) * ss, (mcy + 1) * ss), ((mcx + mw * 0.85) * ss, (mcy - 1) * ss)], fill=navy, width=2 * ss)
        d.line(mp + [mp[0]], fill=navy, width=3 * ss, joint="curve")
        lines = np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)
        return composite_rgba(skin_patch, lines)

    if mode == "ko_x":
        for e in spec["eyes"]:
            x0, y0, x1, y1 = [int(v) for v in e["box"]]
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            rx, ry = (x1 - x0) * 0.28, (y1 - y0) * 0.28
            lw = 5 if (x1 - x0) > 35 else 4
            d.line([((cx - rx) * ss, (cy - ry) * ss), ((cx + rx) * ss, (cy + ry) * ss)], fill=navy, width=lw * ss)
            d.line([((cx + rx) * ss, (cy - ry) * ss), ((cx - rx) * ss, (cy + ry) * ss)], fill=navy, width=lw * ss)
        mx0, my0, mx1, my1 = [int(v) for v in spec["mouth"]["box"]]
        mcx, mcy = (mx0 + mx1) * 0.5, (my0 + my1) * 0.5
        # Soft skin cover over smile corners + small breathless O mouth
        d.ellipse([(mx0 - 2) * ss, (my0 - 2) * ss, (mx1 + 2) * ss, (my1 + 2) * ss], fill=(skin_med[0], skin_med[1], skin_med[2], 255))
        rx, ry = (mx1 - mx0) * 0.22, (my1 - my0) * 0.36
        d.ellipse([(mcx - rx) * ss, (mcy - ry) * ss, (mcx + rx) * ss, (mcy + ry) * ss], fill=cavity, outline=navy, width=3 * ss)
        d.ellipse([(mcx - rx * 0.6) * ss, (mcy) * ss, (mcx + rx * 0.6) * ss, (mcy + ry * 0.85) * ss], fill=tongue)
        lines = np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)
        return composite_rgba(skin_patch, lines)

    if mode == "open_mouth":
        mx0, my0, mx1, my1 = [int(v) for v in spec["mouth"]["box"]]
        mcx = (mx0 + mx1) * 0.5
        mw = (mx1 - mx0) * 0.5
        drop = 12.0 * amount
        # Smooth organic Catmull-Rom curved lower jaw & open anime mouth (zero boxy corners!)
        chin_ctrl = [
            ((mx0 + 2) * ss, (my0 + 7) * ss),
            ((mcx) * ss, (my0 + 3) * ss),
            ((mx1 - 2) * ss, (my0 + 5) * ss),
            ((mcx + mw * 0.68) * ss, (my1 + drop * 0.85 + 4) * ss),
            ((mcx) * ss, (my1 + drop + 6) * ss),
            ((mcx - mw * 0.68) * ss, (my1 + drop * 0.85 + 4) * ss),
        ]
        cp = _catmull_rom_closed(chin_ctrl, 8)
        d.polygon(cp, fill=(skin_med[0], skin_med[1], skin_med[2], 255))
        d.line(cp + [cp[0]], fill=navy, width=3 * ss, joint="curve")

        mp_ctrl = [
            ((mx0 + 6) * ss, (my0 + 8) * ss),
            ((mcx) * ss, (my0 + 3) * ss),
            ((mx1 - 6) * ss, (my0 + 6) * ss),
            ((mcx + mw * 0.62) * ss, (my1 + drop * 0.72) * ss),
            ((mcx) * ss, (my1 + drop * 0.96) * ss),
            ((mcx - mw * 0.62) * ss, (my1 + drop * 0.72) * ss),
        ]
        mp_hi = _catmull_rom_closed(mp_ctrl, 8)
        d.polygon(mp_hi, fill=cavity)
        tp_ctrl = [
            ((mcx - mw * 0.42) * ss, (my1 + drop * 0.38) * ss),
            ((mcx) * ss, (my1 + drop * 0.18) * ss),
            ((mcx + mw * 0.42) * ss, (my1 + drop * 0.38) * ss),
            ((mcx + mw * 0.28) * ss, (my1 + drop * 0.85) * ss),
            ((mcx - mw * 0.28) * ss, (my1 + drop * 0.85) * ss),
        ]
        d.polygon(_catmull_rom_closed(tp_ctrl, 6), fill=tongue)
        for fx in (mx0 + 18, mx1 - 24):
            fang = [(fx * ss, (my0 + 5) * ss), ((fx + 8) * ss, (my0 + 4) * ss), ((fx + 4) * ss, (my0 + 13) * ss)]
            d.polygon(fang, fill=(255, 253, 248, 255), outline=navy)
        d.line(mp_hi + [mp_hi[0]], fill=navy, width=3 * ss, joint="curve")
        return np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)

    return np.zeros((h, w, 4), dtype=np.uint8)


# ---------------------------------------------------------------------------
# Generic Elemental VFX Engine (Grass/Solar, Fire, Water, Electric)
# ---------------------------------------------------------------------------
ELEMENT_PALETTES = {
    "grass_solar": {
        "outline": (28, 92, 34, 255),
        "outer": (66, 188, 72, 255),
        "mid": (152, 232, 74, 255),
        "core": (255, 240, 118, 255),
        "hot": (255, 254, 224, 255),
    },
    "fire": {
        "outline": (148, 30, 18, 255),
        "outer": (238, 62, 26, 255),
        "mid": (255, 138, 28, 255),
        "core": (255, 224, 72, 255),
        "hot": (255, 250, 215, 255),
    },
    "water": {
        "outline": (22, 68, 132, 255),
        "outer": (48, 152, 238, 255),
        "mid": (106, 212, 252, 255),
        "core": (205, 245, 255, 255),
        "hot": (248, 254, 255, 255),
    },
}


def render_element_muzzle_vfx(
    h: int,
    w: int,
    element: str,
    mode: str,
    intensity: float,
    muzzle_xy: tuple[float, float],
    flower_xy: tuple[float, float] | None,
    phase: float,
) -> np.ndarray:
    if mode == "none" or intensity <= 0.02:
        return np.zeros((h, w, 4), dtype=np.uint8)
    pal = ELEMENT_PALETTES.get(element, ELEMENT_PALETTES["grass_solar"])
    ss = 4
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    mx, my = muzzle_xy[0] * ss, muzzle_xy[1] * ss

    # Optional subtle solar/elemental charge glow on dorsal flower center during windup/release!
    if flower_xy is not None and mode in ("charge", "release"):
        fx, fy = flower_xy[0] * ss, flower_xy[1] * ss
        fr1 = int(28.0 * intensity * ss)
        fr2 = int(16.0 * intensity * ss)
        d.ellipse([fx - fr1, fy - fr1, fx + fr1, fy + fr1], fill=(pal["core"][0], pal["core"][1], pal["core"][2], int(105 * intensity)))
        d.ellipse([fx - fr2, fy - fr2, fx + fr2, fy + fr2], fill=(pal["hot"][0], pal["hot"][1], pal["hot"][2], int(155 * intensity)))

    if mode == "charge":
        r0, r1, r2, r3 = int(18 * intensity * ss), int(13 * intensity * ss), int(8.5 * intensity * ss), int(4.5 * intensity * ss)
        d.ellipse([mx - r0, my - r0, mx + r0, my + r0], fill=(pal["mid"][0], pal["mid"][1], pal["mid"][2], int(115 * intensity)))
        d.ellipse([mx - r1, my - r1, mx + r1, my + r1], fill=pal["outer"], outline=pal["outline"], width=2 * ss)
        d.ellipse([mx - r2, my - r2, mx + r2, my + r2], fill=pal["core"])
        d.ellipse([mx - r3, my - r3, mx + r3, my + r3], fill=pal["hot"])
        for k in range(3):
            ang = 2.4 + (k - 1) * 0.75 + math.sin(phase) * 0.18
            dist = (28.0 - 10.0 * intensity) * ss
            sx, sy = mx + math.cos(ang) * dist, my + math.sin(ang) * dist
            sr = 4.0 * intensity * ss
            d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=pal["core"], outline=pal["outline"], width=ss)

    elif mode in ("release", "active"):
        length = (108.0 if mode == "release" else 84.0) * intensity * ss
        spread = (32.0 if mode == "release" else 24.0) * intensity * ss
        w1 = math.sin(phase * 3.0) * 5.0 * ss
        w2 = math.cos(phase * 2.3) * 4.0 * ss
        outer_ctrl = [
            (mx + 10 * ss, my - 4 * ss),
            (mx - length * 0.18, my - spread * 0.65 + w1 * 0.3),
            (mx - length * 0.52, my - spread * 0.96 + w1),
            (mx - length * 0.80, my - spread * 0.52 - w2 * 0.4),
            (mx - length * 1.06, my + w1 * 0.3),
            (mx - length * 0.80, my + spread * 0.56 - w2 * 0.4),
            (mx - length * 0.48, my + spread * 0.92),
            (mx - length * 0.18, my + spread * 0.66),
            (mx + 8 * ss, my + 8 * ss),
        ]
        outer_s = _catmull_rom_closed(outer_ctrl, 8)
        d.polygon(outer_s, fill=pal["outer"])
        d.line(outer_s + [outer_s[0]], fill=pal["outline"], width=2 * ss, joint="curve")

        mid_ctrl = [
            (mx + 6 * ss, my - 2 * ss),
            (mx - length * 0.24, my - spread * 0.48),
            (mx - length * 0.62, my - spread * 0.56 + w1 * 0.5),
            (mx - length * 0.86, my + w2 * 0.2),
            (mx - length * 0.58, my + spread * 0.54),
            (mx - length * 0.22, my + spread * 0.48),
            (mx + 6 * ss, my + 5 * ss),
        ]
        d.polygon(_catmull_rom_closed(mid_ctrl, 8), fill=pal["mid"])

        core_ctrl = [
            (mx + 3 * ss, my - 1 * ss),
            (mx - length * 0.28, my - spread * 0.25),
            (mx - length * 0.56, my),
            (mx - length * 0.28, my + spread * 0.25),
            (mx + 3 * ss, my + 3 * ss),
        ]
        d.polygon(_catmull_rom_closed(core_ctrl, 8), fill=pal["core"])
        d.ellipse([mx - 14 * ss, my - 6 * ss, mx + 6 * ss, my + 7 * ss], fill=pal["hot"])

    elif mode == "embers":
        for ox, oy, rad in [(-20, -10, 4.5), (-40, -2, 3.8), (-30, 12, 3.2)]:
            ex = mx + (ox * (1.35 - 0.25 * intensity)) * ss
            ey = my + (oy - (1.0 - intensity) * 14.0) * ss
            rr = max(2.0, rad * intensity * ss)
            d.ellipse([ex - rr, ey - rr, ex + rr, ey + rr], fill=pal["mid"], outline=pal["outline"], width=ss)
            d.ellipse([ex - rr * 0.5, ey - rr * 0.5, ex + rr * 0.5, ey + rr * 0.5], fill=pal["hot"])

    return np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)


def create_element_projectile(element: str, dest: Path) -> None:
    """Create a 128x128 RGBA cel-shaded elemental projectile matching the creature's element."""
    pal = ELEMENT_PALETTES.get(element, ELEMENT_PALETTES["grass_solar"])
    s, ss = 128, 4
    hi = Image.new("RGBA", (s * ss, s * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)

    # Organic sleek comet / solar-leaf projectile flying LEFT
    outer_ctrl = [
        (14 * ss, 64 * ss),
        (24 * ss, 38 * ss),
        (54 * ss, 24 * ss),
        (86 * ss, 32 * ss),
        (114 * ss, 26 * ss),
        (98 * ss, 48 * ss),
        (120 * ss, 64 * ss),
        (98 * ss, 80 * ss),
        (114 * ss, 102 * ss),
        (84 * ss, 96 * ss),
        (54 * ss, 104 * ss),
        (24 * ss, 90 * ss),
    ]
    outer_s = _catmull_rom_closed(outer_ctrl, 10)
    d.polygon(outer_s, fill=pal["outer"])
    d.line(outer_s + [outer_s[0]], fill=pal["outline"], width=3 * ss, joint="curve")

    mid_ctrl = [
        (22 * ss, 64 * ss),
        (32 * ss, 44 * ss),
        (60 * ss, 36 * ss),
        (96 * ss, 48 * ss),
        (88 * ss, 64 * ss),
        (96 * ss, 80 * ss),
        (60 * ss, 92 * ss),
        (32 * ss, 84 * ss),
    ]
    d.polygon(_catmull_rom_closed(mid_ctrl, 10), fill=pal["mid"])
    d.ellipse([28 * ss, 46 * ss, 74 * ss, 82 * ss], fill=pal["core"])
    d.ellipse([34 * ss, 53 * ss, 58 * ss, 75 * ss], fill=pal["hot"])
    hi.resize((s, s), Image.Resampling.LANCZOS).save(dest)


def render_impact_star(h: int, w: int, cx: float, cy: float, intensity: float, scale: float = 0.80) -> np.ndarray:
    """Compact (-20% per GPT Hit V1 review) cel-shaded anime impact star burst."""
    if intensity <= 0.05:
        return np.zeros((h, w, 4), dtype=np.uint8)
    ss = 4
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    n_pts = 8
    r_out = 42.0 * scale * intensity * ss
    r_in = 14.0 * scale * intensity * ss
    outer, inner = [], []
    for k in range(n_pts * 2):
        ang = k * (math.pi / n_pts) + 0.25
        r = r_out if k % 2 == 0 else r_in
        outer.append((cx * ss + math.cos(ang) * r, cy * ss + math.sin(ang) * r))
        inner.append((cx * ss + math.cos(ang) * (r * 0.62), cy * ss + math.sin(ang) * (r * 0.62)))
    d.polygon(outer, fill=(255, 126, 42, int(235 * intensity)))
    d.line(outer + [outer[0]], fill=(165, 36, 20, int(245 * intensity)), width=2 * ss)
    d.polygon(inner, fill=(255, 246, 175, int(250 * intensity)))
    rc = 9.0 * scale * intensity * ss
    d.ellipse([cx * ss - rc, cy * ss - rc, cx * ss + rc, cy * ss + rc], fill=(255, 255, 245, 255))
    return np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)


def render_ground_dust(h: int, w: int, ground_y: int, intensity: float, spread_t: float) -> np.ndarray:
    if intensity <= 0.05:
        return np.zeros((h, w, 4), dtype=np.uint8)
    ss = 2
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    clusters = [(115 - 24 * spread_t, ground_y - 12 - 10 * spread_t, 1.0), (395 + 24 * spread_t, ground_y - 12 - 10 * spread_t, 0.92)]
    a_fill, a_edge, a_hi = int(205 * intensity), int(155 * intensity), int(230 * intensity)
    for cx, cy, sc in clusters:
        s = sc * (0.75 + 0.42 * spread_t)
        lobes = [(-16 * s, 4 * s, 14 * s), (0, -4 * s, 19 * s), (17 * s, 5 * s, 13 * s)]
        for ox, oy, r in lobes:
            d.ellipse([(cx + ox - r - 2) * ss, (cy + oy - r * 0.78 - 2) * ss, (cx + ox + r + 2) * ss, (cy + oy + r * 0.78 + 2) * ss], fill=(138, 132, 122, a_edge))
        for ox, oy, r in lobes:
            d.ellipse([(cx + ox - r) * ss, (cy + oy - r * 0.78) * ss, (cx + ox + r) * ss, (cy + oy + r * 0.78) * ss], fill=(232, 226, 208, a_fill))
        for ox, oy, r in lobes:
            d.ellipse([(cx + ox - r * 0.65) * ss, (cy + oy - r * 0.55) * ss, (cx + ox + r * 0.45) * ss, (cy + oy + r * 0.25) * ss], fill=(250, 247, 236, a_hi))
    return np.array(hi.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)


# ---------------------------------------------------------------------------
# Stage 3 & 4: Generic 5-Animation Generator + Automated QA & Contact Sheets
# ---------------------------------------------------------------------------
def _compose_layers(h: int, w: int, behind_imgs: list[np.ndarray], body_img: np.ndarray, expr_img: np.ndarray, front_imgs: list[np.ndarray], vfx_img: np.ndarray | None = None) -> np.ndarray:
    comp = np.zeros((h, w, 4), dtype=np.uint8)
    for bi in behind_imgs:
        comp = composite_rgba(comp, bi)
    comp = composite_rgba(comp, body_img)
    comp = composite_rgba(comp, expr_img)
    for fi in front_imgs:
        comp = composite_rgba(comp, fi)
    if vfx_img is not None:
        comp = composite_rgba(comp, vfx_img)
    return comp


def _measure_anim_frame(fr: np.ndarray, skin_flt: dict[str, Any], ref_skin: np.ndarray) -> dict[str, Any]:
    a_bin = fr[:, :, 3] > 20
    _, n_fg = ndimage.label(a_bin)
    ys = np.where(a_bin)[0]
    max_y = int(ys.max()) if len(ys) else 0
    s_mask = a_bin & _rgb_filter_mask(fr[:, :, :3], skin_flt)
    sm = np.median(fr[s_mask, :3], axis=0) if s_mask.any() else ref_skin
    return {
        "max_y": max_y,
        "fg_components": int(n_fg),
        "alpha_coverage_pct": round(float((fr[:, :, 3] > 0).mean() * 100.0), 2),
        "primary_skin_drift_rgb": round(float(np.linalg.norm(sm - ref_skin)), 2),
    }


def _save_contact_sheet(frames: list[np.ndarray], labels: list[str], dest: Path, cols: int, highlight_indices: set[int] | None = None, extra_tile: tuple[np.ndarray, str] | None = None) -> None:
    highlight_indices = highlight_indices or set()
    total = len(frames) + (1 if extra_tile is not None else 0)
    rows = int(math.ceil(total / float(cols)))
    font = load_font(16)
    cw, ch = 410, 446
    cs = Image.new("RGB", (cols * cw, rows * ch), (20, 24, 34))
    cd = ImageDraw.Draw(cs)
    for i, fr in enumerate(frames):
        col, row = i % cols, i // cols
        x, y = col * cw, row * ch
        cs.paste(on_bg(fr, (61, 139, 64)).resize((404, 404), Image.Resampling.LANCZOS), (x + 3, y + 36))
        hdr = (180, 52, 28) if i in highlight_indices else (28, 34, 48)
        cd.rectangle([x, y, x + cw - 1, y + 34], fill=hdr)
        cd.text((x + 8, y + 8), labels[i], fill=(245, 248, 255), font=font)
    if extra_tile is not None:
        idx = len(frames)
        col, row = idx % cols, idx // cols
        x, y = col * cw, row * ch
        cs.paste(on_bg(extra_tile[0], (18, 22, 32)).resize((404, 404), Image.Resampling.LANCZOS), (x + 3, y + 36))
        cd.rectangle([x, y, x + cw - 1, y + 34], fill=(45, 58, 86))
        cd.text((x + 8, y + 8), extra_tile[1], fill=(255, 232, 130), font=font)
    cs.save(dest)


def _save_gif(frames: list[np.ndarray], dest: Path, fps: int = 12, hold_last: int = 0) -> None:
    gframes = [on_bg(fr, (61, 139, 64)) for fr in frames]
    if hold_last > 0:
        gframes += [gframes[-1]] * hold_last
    gframes[0].save(dest, save_all=True, append_images=gframes[1:], duration=int(round(1000 / fps)), loop=0, optimize=False)


# ---------------------------------------------------------------------------
# Stage 5: Generic Trimmed Shared Atlas + Pivot/Bleed Proof + Godot Exporter
# ---------------------------------------------------------------------------
def pack_shared_atlas_and_godot_resources(
    anim_specs: list[dict[str, Any]],
    out_atlas_dir: Path,
    godot_assets_dir: Path | None,
    godot_res_dir: Path | None,
    slug: str,
) -> dict[str, Any]:
    out_atlas_dir.mkdir(parents=True, exist_ok=True)
    gutter = 4
    unique_items: list[dict[str, Any]] = []
    unique_by_key: dict[str, dict[str, Any]] = {}
    anim_map: list[dict[str, Any]] = []
    raw_frames = 0
    dedup_hits = 0

    for anim in anim_specs:
        f_sub_ids: list[str] = []
        for fi, arr in enumerate(anim["frames"]):
            raw_frames += 1
            ys, xs = np.where(arr[:, :, 3] > 0)
            x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
            crop = arr[y0 : y1 + 1, x0 : x1 + 1]
            ch, cw, _ = crop.shape
            key = sha256_bytes(crop.tobytes()) + f"_{x0}_{y0}_{cw}_{ch}"
            if key in unique_by_key:
                dedup_hits += 1
                f_sub_ids.append(unique_by_key[key]["sub_id"])
            else:
                sid = f"Cell_{len(unique_items):02d}"
                it = {"sub_id": sid, "source": f"{anim['name']}_f{fi:02d}", "trim_x0": x0, "trim_y0": y0, "w": cw, "h": ch, "crop": crop}
                unique_by_key[key] = it
                unique_items.append(it)
                f_sub_ids.append(sid)
        anim_map.append({"name": anim["name"], "loop": anim["loop"], "fps": anim["fps"], "frame_count": len(anim["frames"]), "frame_sub_ids": f_sub_ids})

    def _pack(max_w: int) -> tuple[int, int, list[tuple[int, int]]]:
        order = sorted(range(len(unique_items)), key=lambda i: (-unique_items[i]["h"], -unique_items[i]["w"]))
        pos = [(0, 0)] * len(unique_items)
        x, y, row_h, used_w = gutter, gutter, 0, 0
        for idx in order:
            w_i, h_i = unique_items[idx]["w"], unique_items[idx]["h"]
            if x + w_i + gutter > max_w:
                x, y, row_h = gutter, y + row_h + gutter, 0
            pos[idx] = (x, y)
            x += w_i + gutter
            used_w = max(used_w, x)
            row_h = max(row_h, h_i)
        # Round up to multiples of 8 (clean for BC7, ETC2, ASTC 4x4 AND ASTC 8x8!)
        aw = int(math.ceil(used_w / 8.0) * 8)
        ah = int(math.ceil((y + row_h + gutter) / 8.0) * 8)
        return aw, ah, pos

    best = None
    for mw in [3200, 3584, 3840, 4096]:
        aw, ah, pos = _pack(mw)
        if aw <= 4096 and ah <= 4096:
            if best is None or aw * ah < best[0]:
                best = (aw * ah, aw, ah, pos)
    assert best is not None, "Atlas exceeded 4096x4096!"
    _, atlas_w, atlas_h, positions = best

    atlas = np.zeros((atlas_h, atlas_w, 4), dtype=np.uint8)
    for idx, it in enumerate(unique_items):
        ax, ay = positions[idx]
        it["atlas_x"], it["atlas_y"] = ax, ay
        atlas[ay : ay + it["h"], ax : ax + it["w"]] = it["crop"]

    atlas_path = out_atlas_dir / f"{slug}_all5_trimmed_atlas.png"
    Image.fromarray(atlas, mode="RGBA").save(atlas_path, optimize=True)

    # Mathematical 58-frame pivot & zero-bleed proof
    max_pivot_dx = max_pivot_dy = 0.0
    max_recon_diff = 0
    gutter_bleed_px = 0
    by_sid = {it["sub_id"]: it for it in unique_items}
    for anim, am in zip(anim_specs, anim_map):
        for orig, sid in zip(anim["frames"], am["frame_sub_ids"]):
            it = by_sid[sid]
            ax, ay, rw, rh = it["atlas_x"], it["atlas_y"], it["w"], it["h"]
            mx, my = it["trim_x0"], it["trim_y0"]
            top = atlas[max(0, ay - 1), ax : ax + rw, 3]
            bot = atlas[min(atlas_h - 1, ay + rh), ax : ax + rw, 3]
            lft = atlas[ay : ay + rh, max(0, ax - 1), 3]
            rgt = atlas[ay : ay + rh, min(atlas_w - 1, ax + rw), 3]
            gutter_bleed_px += int((top > 0).sum() + (bot > 0).sum() + (lft > 0).sum() + (rgt > 0).sum())
            recon = np.zeros((512, 512, 4), dtype=np.uint8)
            recon[my : my + rh, mx : mx + rw] = atlas[ay : ay + rh, ax : ax + rw]
            max_recon_diff = max(max_recon_diff, int(np.max(np.abs(recon.astype(np.int16) - orig.astype(np.int16)))))
            oy, ox = np.where(orig[:, :, 3] > 20)
            ry, rx = np.where(recon[:, :, 3] > 20)
            max_pivot_dx = max(max_pivot_dx, abs(float(ox.mean()) - float(rx.mean())))
            max_pivot_dy = max(max_pivot_dy, abs(float(oy.mean()) - float(ry.mean())))

    # Export Godot Lossless & GPU VRAM Compressed resources if directories provided
    if godot_assets_dir is not None and godot_res_dir is not None:
        godot_assets_dir.mkdir(parents=True, exist_ok=True)
        godot_res_dir.mkdir(parents=True, exist_ok=True)
        for suffix, cmode, hq in [("lossless", 0, False), ("vram", 2, True)]:
            png_name = f"{slug}_all5_trimmed_atlas_{suffix}.png"
            dst_png = godot_assets_dir / png_name
            Image.fromarray(atlas, mode="RGBA").save(dst_png, optimize=True)
            imp = f"""[remap]

importer="texture"
type="CompressedTexture2D"
path="res://.godot/imported/{png_name}-{slug}{suffix}.ctex"
metadata={{
"vram_texture": {"true" if cmode == 2 else "false"}
}}

[deps]

source_file="res://assets/{png_name}"
dest_files=["res://.godot/imported/{png_name}-{slug}{suffix}.ctex"]

[params]

compress/mode={cmode}
compress/high_quality={"true" if hq else "false"}
compress/high_quality_mode=0
compress/lossy_quality=0.7
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map=0
compress/channel_pack=0
mipmaps/generate=false
mipmaps/limit=-1
mipmaps/preserve_alpha_test_coverage=false
mipmaps/alpha_test_threshold=0.5
roughness/mode=0
roughness/src_normal=""
process/channel_remap/red=0
process/channel_remap/green=1
process/channel_remap/blue=2
process/channel_remap/alpha=3
process/fix_alpha_border=true
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to=0
"""
            (godot_assets_dir / f"{png_name}.import").write_text(imp, encoding="utf-8")

            # Write SpriteFrames .tres
            load_steps = 1 + len(unique_items) + 1
            tlines = [
                f'[gd_resource type="SpriteFrames" load_steps={load_steps} format=3]',
                "",
                f'[ext_resource type="Texture2D" path="res://assets/{png_name}" id="1_atlas"]',
                "",
            ]
            for it in unique_items:
                tlines.extend([
                    f'[sub_resource type="AtlasTexture" id="{it["sub_id"]}"]',
                    'atlas = ExtResource("1_atlas")',
                    f'region = Rect2({it["atlas_x"]}, {it["atlas_y"]}, {it["w"]}, {it["h"]})',
                    f'margin = Rect2({it["trim_x0"]}, {it["trim_y0"]}, {512 - it["w"]}, {512 - it["h"]})',
                ])
            tlines.extend(["", "[resource]"])
            ablocks = []
            for am in anim_map:
                fstr = ", ".join('{\n"duration": 1.0,\n"texture": SubResource("%s")\n}' % sid for sid in am["frame_sub_ids"])
                ablocks.append(f'{{\n"frames": [{fstr}],\n"loop": {"true" if am["loop"] else "false"},\n"name": &"{am["name"]}",\n"speed": {am["fps"]:.1f}\n}}')
            tlines.append("animations = [" + ", ".join(ablocks) + "]")
            (godot_res_dir / f"{slug}_atlas_trimmed_{suffix}.tres").write_text("\n".join(tlines) + "\n", encoding="utf-8")

    manifest = {
        "slug": slug,
        "raw_frames_total": raw_frames,
        "unique_packed_frames": len(unique_items),
        "deduplicated_shared_frames": dedup_hits,
        "atlas_dimensions": [atlas_w, atlas_h],
        "mobile_4096_compliant": (atlas_w <= 4096 and atlas_h <= 4096),
        "multiples_of_8_compliant": (atlas_w % 8 == 0 and atlas_h % 8 == 0),
        "untrimmed_rgba8_mb": round((raw_frames * 512 * 512 * 4) / 1048576.0, 2),
        "trimmed_rgba8_mb": round((atlas_w * atlas_h * 4) / 1048576.0, 2),
        "estimated_4bpp_or_8bpp_vram_mb": {
            "bc7_astc4x4_etc2_mb": round((atlas_w * atlas_h * 1.0) / 1048576.0, 2),
            "astc8x8_mb": round((atlas_w * atlas_h * 0.25) / 1048576.0, 2),
        },
        "atlas_png_disk_mb": round(atlas_path.stat().st_size / 1048576.0, 2),
        "atlas_sha256": sha256_file(atlas_path),
        "pivot_and_bleed_audit": {
            "frames_verified": raw_frames,
            "max_pivot_drift_x_px": round(max_pivot_dx, 4),
            "max_pivot_drift_y_px": round(max_pivot_dy, 4),
            "max_lossless_reconstruction_diff_rgba": max_recon_diff,
            "gutter_bleed_pixels_across_all_cells": gutter_bleed_px,
            "pass": (max_recon_diff == 0 and gutter_bleed_px == 0),
        },
        "animations": anim_map,
    }
    (out_atlas_dir / "atlas_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# End-to-End Pipeline Orchestrator
# ---------------------------------------------------------------------------
def run_creature_pipeline(spec_path: Path) -> dict[str, Any]:
    t_total_start = time.perf_counter()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    base_dir = spec_path.parent
    out_root = base_dir / "outputs"
    out_root.mkdir(parents=True, exist_ok=True)
    slug = str(spec["slug"])
    src_path = (base_dir / spec["input_image"]).resolve()
    src_rgb = np.array(Image.open(src_path).convert("RGB").resize((512, 512), Image.Resampling.LANCZOS), dtype=np.uint8)
    h, w, _ = src_rgb.shape
    timings: dict[str, float] = {}

    # Stage 1: Alpha Extraction
    t0 = time.perf_counter()
    alpha_dir = out_root / "01_alpha_clean"
    alpha_dir.mkdir(parents=True, exist_ok=True)
    rgba, alpha_stats = extract_alpha_clean(src_rgb, spec)
    rgba_path = alpha_dir / f"{spec['asset_id']}_rgba.png"
    Image.fromarray(rgba, mode="RGBA").save(rgba_path)

    # 4-background Alpha QA strip (White | Grass | Dark | Checkerboard)
    font = load_font(17)
    strip = Image.new("RGB", (4 * 360, 396), (20, 24, 34))
    sd = ImageDraw.Draw(strip)
    bgs = [
        ("WHITE (#FFFFFF)", on_bg(rgba, (255, 255, 255))),
        ("GRASS (#3D8B40)", on_bg(rgba, (61, 139, 64))),
        ("DARK (#121620)", on_bg(rgba, (18, 22, 32))),
        ("CHECKERBOARD", on_checker(rgba, 12)),
    ]
    for idx, (lbl, im_bg) in enumerate(bgs):
        x = idx * 360
        sd.rectangle([x, 0, x + 359, 34], fill=(28, 34, 48))
        sd.text((x + 8, 8), lbl, fill=(245, 248, 255), font=font)
        strip.paste(im_bg.resize((354, 354), Image.Resampling.LANCZOS), (x + 3, 39))
    strip.save(alpha_dir / "alpha_4bg_qa.png")
    timings["stage1_alpha_s"] = round(time.perf_counter() - t0, 3)

    # Stage 2: Generic Multi-Part Segmentation & Harmonic Skin Patch
    t0 = time.perf_counter()
    parts_dir = out_root / "02_rig_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    body_layer, sec_parts = segment_rig_parts(rgba, spec)
    Image.fromarray(body_layer, mode="RGBA").save(parts_dir / "layer_body_base.png")
    for p in sec_parts:
        Image.fromarray(p["layer"], mode="RGBA").save(parts_dir / f"layer_{p['spec']['name']}.png")
    skin_patch, eye_mask, skin_med = build_harmonic_skin_patch(body_layer, spec)
    ref_skin = np.array(skin_med, dtype=np.float32)
    timings["stage2_rig_parts_s"] = round(time.perf_counter() - t0, 3)

    upper_y = float(spec["kinematics"]["upper_y"])
    feet_y = float(spec["kinematics"]["feet_y"])
    ground_y = int(alpha_stats["ground_max_y"])
    element = str(spec["element_vfx"]["element"])
    muzzle_base = tuple(float(v) for v in spec["element_vfx"]["muzzle_px"])
    accent_glow_base = tuple(float(v) for v in spec["element_vfx"]["accent_glow_px"]) if spec["element_vfx"].get("accent_glow_px") else None
    sec_action_name = str(spec.get("secondary_action_name", "secondary_action"))
    impact_xy = tuple(float(v) for v in spec["kinematics"].get("impact_xy", [170, 320]))
    ko_pivot = tuple(float(v) for v in spec["kinematics"].get("ko_pivot_xy", [260, 365]))

    def _warp_sec_parts(ang_mul: float, sx: float, sy: float, dx: float, dy: float, wave_amp: float, phase: float) -> tuple[list[np.ndarray], list[np.ndarray]]:
        behind, front = [], []
        for p in sec_parts:
            ps = p["spec"]
            piv = (float(ps["pivot_xy"][0]), float(ps["pivot_xy"][1]))
            ang = ang_mul * float(ps.get("angle_gain", 1.0))
            w_im = warp_part_articulated(p["layer"], piv, ang, sx, sy, dx, dy, wave_amp, phase)
            if ps.get("z_order", "behind") == "front":
                front.append(w_im)
            else:
                behind.append(w_im)
        return behind, front

    # Stage 3: Generate ALL 5 Animations + Elemental Projectile
    t0 = time.perf_counter()
    all_anim_outputs: list[dict[str, Any]] = []
    qa_summary: dict[str, Any] = {}

    # 3.1 IDLE (12f @ 12 FPS, loop=true)
    idle_frames, idle_labels, idle_m = [], [], []
    blink_curve = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.55, 1.0, 0.92, 0.45, 0.0, 0.0]
    for i in range(12):
        th = 2.0 * math.pi * (i / 12.0)
        dy_b = -3.2 * math.sin(th)
        bd = warp_body_grounded_breathe(body_layer, dy_b, upper_y, feet_y)
        ex = shift_rigid_xy(render_generic_expression(h, w, skin_patch, eye_mask, skin_med, spec, "blink", blink_curve[i]), 0, int(round(dy_b)))
        beh, frn = _warp_sec_parts(2.8 * math.sin(th - 0.5), 1.0 + 0.015 * math.sin(th), 1.0 - 0.012 * math.sin(th), 0.0, dy_b, 2.2, th)
        fr = _compose_layers(h, w, beh, bd, ex, frn)
        idle_frames.append(fr)
        idle_labels.append(f"F{i:02d} ({i/12:.2f}s) | {'BLINK' if blink_curve[i] > 0.1 else 'IDLE BREATHE'}")
        idle_m.append(_measure_anim_frame(fr, spec["skin_rgb_filter"], ref_skin))
    d_idle = out_root / "03_anim_idle"
    d_idle.mkdir(parents=True, exist_ok=True)
    _save_contact_sheet(idle_frames, idle_labels, d_idle / "idle_12f_contact_sheet.png", 4)
    _save_gif(idle_frames, d_idle / f"{slug}_idle_12f.gif")
    all_anim_outputs.append({"name": "idle", "loop": True, "fps": 12.0, "frames": idle_frames})
    qa_summary["idle"] = {
        "frame_count": 12,
        "max_y_values": sorted({m["max_y"] for m in idle_m}),
        "max_skin_drift_rgb": max(m["primary_skin_drift_rgb"] for m in idle_m),
    }

    # 3.2 SECONDARY ACTION (e.g. flower_pulse, 12f @ 12 FPS, loop=true)
    sec_frames, sec_labels, sec_m = [], [], []
    sec_phases = ["READY", "LIFT", "BLOOM UP", "PEAK BLOOM", "SWAY RIGHT", "PULSE DOWN", "SQUASH", "REBOUND", "SWAY LEFT", "LIFT", "SETTLE", "LOOP"]
    for i in range(12):
        th = 2.0 * math.pi * (i / 12.0)
        dy_b = -5.5 * math.sin(th) + 1.5 * math.cos(2 * th)
        ang = 8.5 * math.sin(th)
        sx = 1.0 + 0.055 * math.sin(th - 0.3)
        sy = 1.0 + 0.065 * math.sin(th)
        bd = warp_body_grounded_breathe(body_layer, dy_b, upper_y, feet_y)
        ex = np.zeros_like(body_layer)
        beh, frn = _warp_sec_parts(ang, sx, sy, 2.5 * math.sin(th), dy_b - 2.0 * math.sin(th), 5.5, th * 1.5)
        fr = _compose_layers(h, w, beh, bd, ex, frn)
        sec_frames.append(fr)
        sec_labels.append(f"F{i:02d} ({i/12:.2f}s) | {sec_phases[i]}")
        sec_m.append(_measure_anim_frame(fr, spec["skin_rgb_filter"], ref_skin))
    d_sec = out_root / f"04_anim_{sec_action_name}"
    d_sec.mkdir(parents=True, exist_ok=True)
    _save_contact_sheet(sec_frames, sec_labels, d_sec / f"{sec_action_name}_12f_contact_sheet.png", 4)
    _save_gif(sec_frames, d_sec / f"{slug}_{sec_action_name}_12f.gif")
    all_anim_outputs.append({"name": sec_action_name, "loop": True, "fps": 12.0, "frames": sec_frames})
    qa_summary[sec_action_name] = {
        "frame_count": 12,
        "max_y_values": sorted({m["max_y"] for m in sec_m}),
        "max_skin_drift_rgb": max(m["primary_skin_drift_rgb"] for m in sec_m),
    }

    # 3.3 ATTACK (14f @ 12 FPS, loop=false, F05 RELEASE [EVENT]) + Elemental Projectile
    d_atk = out_root / "05_anim_attack"
    d_atk.mkdir(parents=True, exist_ok=True)
    proj_path = d_atk / f"vfx_{slug}_projectile.png"
    create_element_projectile(element, proj_path)
    proj_rgba = np.array(Image.open(proj_path).convert("RGBA"), dtype=np.uint8)

    # (phase, dx_top, dy_top, part_ang, part_sc, mouth_open, vfx_mode, vfx_int)
    atk_tl = [
        ("ANTICIPATION",     2,  1,   3.0, 0.99, 0.00, "none",    0.00),
        ("ANTICIPATION",     5,  3,   6.5, 0.97, 0.25, "none",    0.00),
        ("ANTICIPATION",     7,  3,   9.0, 0.96, 0.55, "charge",  0.50),
        ("WINDUP",           9,  2,  11.5, 1.03, 0.85, "charge",  0.82),
        ("WINDUP PEAK",     10,  2,  13.0, 1.06, 1.00, "charge",  1.00),
        ("RELEASE [EVENT]",-10, -2, -12.0, 1.09, 1.00, "release", 1.00),
        ("ACTIVE",         -10, -2, -10.0, 1.06, 0.95, "active",  0.94),
        ("ACTIVE",          -8, -1,  -7.0, 1.03, 0.85, "active",  0.80),
        ("ACTIVE",          -6, -1,  -4.0, 1.01, 0.65, "active",  0.58),
        ("RECOVERY",        -4,  0,  -1.5, 1.00, 0.40, "embers",  0.80),
        ("RECOVERY",        -2,  0,   1.0, 1.00, 0.15, "embers",  0.45),
        ("RECOVERY",        -1,  0,   1.5, 1.00, 0.00, "none",    0.00),
        ("SETTLE",           0,  0,   0.8, 1.00, 0.00, "none",    0.00),
        ("SETTLE -> IDLE",   0,  0,   0.0, 1.00, 0.00, "none",    0.00),
    ]
    atk_frames, atk_labels, atk_m = [], [], []
    for i, (ph, dx_t, dy_t, p_ang, p_sc, m_op, vm, vi) in enumerate(atk_tl):
        th = 2.0 * math.pi * (i / 14.0)
        bd = warp_body_grounded_lean(body_layer, float(dx_t), 0.0, float(dy_t), upper_y, feet_y)
        ex = shift_rigid_xy(render_generic_expression(h, w, skin_patch, eye_mask, skin_med, spec, "open_mouth", m_op), dx_t, dy_t) if m_op > 0.05 else np.zeros_like(body_layer)
        beh, frn = _warp_sec_parts(p_ang, p_sc, p_sc, float(dx_t), float(dy_t), 4.0 * vi, th)
        m_xy = (muzzle_base[0] + dx_t, muzzle_base[1] + dy_t)
        f_xy = (accent_glow_base[0] + dx_t, accent_glow_base[1] + dy_t) if accent_glow_base else None
        vfx = render_element_muzzle_vfx(h, w, element, vm, vi, m_xy, f_xy, th)
        fr = _compose_layers(h, w, beh, bd, ex, frn, vfx)
        atk_frames.append(fr)
        atk_labels.append(f"F{i:02d} ({i/12:.2f}s) | {ph}")
        atk_m.append(_measure_anim_frame(fr, spec["skin_rgb_filter"], ref_skin))
    _save_contact_sheet(atk_frames, atk_labels, d_atk / "attack_14f_contact_sheet.png", 5, {5}, (proj_rgba, "PROJECTILE VFX (SPAWNED AT F05)"))
    _save_gif(atk_frames, d_atk / f"{slug}_attack_14f.gif", hold_last=4)
    all_anim_outputs.append({"name": "attack", "loop": False, "fps": 12.0, "frames": atk_frames})
    qa_summary["attack"] = {
        "frame_count": 14,
        "max_y_values": sorted({m["max_y"] for m in atk_m}),
        "max_skin_drift_rgb": max(m["primary_skin_drift_rgb"] for m in atk_m),
        "projectile_sha256": sha256_file(proj_path),
    }

    # 3.4 HIT REACTION (8f @ 12 FPS, loop=false — NO baked flash per GPT D.1 guidance!)
    hit_tl = [
        ("IMPACT [EVENT]",  15, 5, 4,  16.0, "wince", 1.00),
        ("PEAK KNOCKBACK",  20, 7, 5,  21.0, "wince", 0.50),
        ("RECOIL HOLD",     16, 6, 3,  14.0, "wince", 0.20),
        ("STAGGER RECOVER", 10, 4, 2,   5.0, "half",  0.00),
        ("STAGGER RECOVER",  5, 2, 1,  -3.5, "half",  0.00),
        ("BALANCE CATCH",    2, 1, 0,  -2.0, "none",  0.00),
        ("BALANCE CATCH",   -1, 0, 0,   1.0, "none",  0.00),
        ("SETTLE -> IDLE",   0, 0, 0,   0.0, "none",  0.00),
    ]
    hit_frames, hit_labels, hit_m = [], [], []
    for i, (ph, dx_t, dx_f, dy_c, p_ang, emode, b_int) in enumerate(hit_tl):
        th = 2.0 * math.pi * (i / 8.0)
        bd = warp_body_grounded_lean(body_layer, float(dx_t), float(dx_f), float(dy_c), upper_y, feet_y)
        ex = shift_rigid_xy(render_generic_expression(h, w, skin_patch, eye_mask, skin_med, spec, emode, 1.0), dx_t, dy_c)
        beh, frn = _warp_sec_parts(p_ang, 1.0, 0.98, float(dx_t), float(dy_c), 3.0 if i < 3 else 0.0, th)
        bv = render_impact_star(h, w, impact_xy[0] + dx_t, impact_xy[1] + dy_c, b_int, scale=0.80) if b_int > 0.05 else None
        fr = _compose_layers(h, w, beh, bd, ex, frn, bv)
        hit_frames.append(fr)
        hit_labels.append(f"F{i:02d} ({i/12:.2f}s) | {ph}")
        hit_m.append(_measure_anim_frame(fr, spec["skin_rgb_filter"], ref_skin))
    d_hit = out_root / "06_anim_hit"
    d_hit.mkdir(parents=True, exist_ok=True)
    _save_contact_sheet(hit_frames, hit_labels, d_hit / "hit_8f_contact_sheet.png", 4, {0})
    _save_gif(hit_frames, d_hit / f"{slug}_hit_8f.gif", hold_last=4)
    all_anim_outputs.append({"name": "hit", "loop": False, "fps": 12.0, "frames": hit_frames})
    qa_summary["hit"] = {
        "frame_count": 8,
        "baked_flash_pct": 0,
        "max_y_values": sorted({m["max_y"] for m in hit_m}),
        "max_skin_drift_rgb": max(m["primary_skin_drift_rgb"] for m in hit_m),
    }

    # 3.5 KO / FAINT (12f @ 12 FPS, loop=false, holds F11)
    ko_tl = [
        ("FATAL HIT [KO_START]", 15, 5, 4,  18.0, 0.98, "wince", 1.00,  0.0, 0.0, 0.00, 0.0),
        ("HEAVY RECOIL",         19, 7, 5,  22.0, 0.96, "wince", 0.50,  5.0, 4.0, 0.00, 0.0),
        ("DIZZY STAGGER",        12, 5, 3,  10.0, 0.94, "ko_x",  0.00, 12.0, 6.0, 0.00, 0.0),
        ("DIZZY SWAY",            8, 3, 2,  -4.0, 0.92, "ko_x",  0.00, 19.0, 6.0, 0.00, 0.0),
        ("LOSING BALANCE",        4, 2, 2, -10.0, 0.90, "ko_x",  0.00, 28.0, 4.0, 0.00, 0.0),
        ("COLLAPSE FALL",         0, 0, 0, -14.0, 0.89, "ko_x",  0.00, 42.0, 2.0, 0.00, 0.0),
        ("COLLAPSE FALL",         0, 0, 0, -16.0, 0.88, "ko_x",  0.00, 56.0, 0.0, 0.00, 0.0),
        ("COLLAPSE FALL",         0, 0, 0, -18.0, 0.88, "ko_x",  0.00, 68.0, 0.0, 0.25, 0.1),
        ("GROUND THUD [EVENT]",   0, 0, 0, -20.0, 0.87, "ko_x",  0.00, 78.0, 0.0, 0.95, 0.3),
        ("BOUNCE SETTLE",         0, 0, 0, -18.0, 0.88, "ko_x",  0.00, 74.0, 0.0, 0.65, 0.65),
        ("SETTLE DOWN",           0, 0, 0, -19.0, 0.87, "ko_x",  0.00, 77.0, 0.0, 0.30, 0.95),
        ("KNOCKED OUT [HOLD]",    0, 0, 0, -20.0, 0.87, "ko_x",  0.00, 78.0, 0.0, 0.00, 1.0),
    ]
    ko_frames, ko_labels, ko_m = [], [], []
    for i, (ph, dx_t, dx_f, dy_c, p_ang, p_sy, emode, b_int, rot_d, sh_x, d_int, d_t) in enumerate(ko_tl):
        bd = warp_body_grounded_lean(body_layer, float(dx_t), float(dx_f), float(dy_c), upper_y, feet_y)
        ex = shift_rigid_xy(render_generic_expression(h, w, skin_patch, eye_mask, skin_med, spec, emode, 1.0), dx_t, dy_c)
        beh, frn = _warp_sec_parts(p_ang, 1.0, p_sy, float(dx_t), float(dy_c), 0.0, 0.0)
        comp = _compose_layers(h, w, beh, bd, ex, frn)
        comp = rotate_collapse_grounded(comp, rot_d, ko_pivot, target_max_y=ground_y, shift_x=sh_x)
        if b_int > 0.05:
            comp = composite_rgba(comp, render_impact_star(h, w, impact_xy[0] + dx_t, impact_xy[1] + dy_c, b_int, scale=0.80))
        if d_int > 0.05:
            comp = composite_rgba(comp, render_ground_dust(h, w, ground_y, d_int, d_t))
        ko_frames.append(comp)
        ko_labels.append(f"F{i:02d} ({i/12:.2f}s) | {ph}")
        ko_m.append(_measure_anim_frame(comp, spec["skin_rgb_filter"], ref_skin))
    d_ko = out_root / "07_anim_ko"
    d_ko.mkdir(parents=True, exist_ok=True)
    _save_contact_sheet(ko_frames, ko_labels, d_ko / "ko_12f_contact_sheet.png", 4, {0, 8})
    _save_gif(ko_frames, d_ko / f"{slug}_ko_12f.gif", hold_last=10)
    all_anim_outputs.append({"name": "ko", "loop": False, "fps": 12.0, "frames": ko_frames})
    qa_summary["ko"] = {
        "frame_count": 12,
        "max_y_values": sorted({m["max_y"] for m in ko_m}),
        "max_skin_drift_rgb": max(m["primary_skin_drift_rgb"] for m in ko_m),
    }

    # Build a single 5-Animation Keyframe + Expression QA Strip on Checkerboard for fast visual inspection!
    qa_panels = [
        ("IDLE F07 BLINK", idle_frames[7]),
        (f"{sec_action_name.upper()} F03", sec_frames[3]),
        ("ATTACK F05 RELEASE", atk_frames[5]),
        ("HIT F00 WINCE", hit_frames[0]),
        ("KO F08 THUD", ko_frames[8]),
    ]
    qstrip = Image.new("RGB", (5 * 320, 356), (20, 24, 34))
    qd = ImageDraw.Draw(qstrip)
    for idx, (lbl, fr) in enumerate(qa_panels):
        x = idx * 320
        qd.rectangle([x, 0, x + 319, 34], fill=(180, 52, 28) if idx in (2, 3) else (30, 38, 54))
        qd.text((x + 8, 8), lbl, fill=(245, 248, 255), font=font)
        qstrip.paste(on_checker(fr, 10).resize((312, 312), Image.Resampling.LANCZOS), (x + 4, 39))
    qstrip.save(out_root / f"{slug}_all5_checkerboard_qa.png")
    timings["stage3_5anims_and_qa_s"] = round(time.perf_counter() - t0, 3)

    # Stage 5: Shared Trimmed Atlas + Pivot/Bleed Audit + Godot Resources
    t0 = time.perf_counter()
    g_assets = (base_dir / spec["godot_export"]["assets_dir"]).resolve() if spec.get("godot_export") else None
    g_res = (base_dir / spec["godot_export"]["resources_dir"]).resolve() if spec.get("godot_export") else None
    if g_assets is not None:
        g_assets.mkdir(parents=True, exist_ok=True)
        # Copy projectile sprite into Godot assets too!
        proj_dst = g_assets / f"vfx_{slug}_projectile.png"
        Image.fromarray(proj_rgba, mode="RGBA").save(proj_dst)
    atlas_manifest = pack_shared_atlas_and_godot_resources(all_anim_outputs, out_root / "08_shared_atlas", g_assets, g_res, slug)
    timings["stage5_atlas_export_s"] = round(time.perf_counter() - t0, 3)
    timings["total_pipeline_s"] = round(time.perf_counter() - t_total_start, 3)

    report = {
        "pipeline_version": "ngs_creature_pipeline_v1.0",
        "asset_id": spec["asset_id"],
        "slug": slug,
        "source_image": str(src_path),
        "source_sha256": sha256_file(src_path),
        "alpha_rgba_sha256": sha256_file(rgba_path),
        "alpha_stats": alpha_stats,
        "secondary_parts_px": {p["spec"]["name"]: p["raw_px"] for p in sec_parts},
        "animations_qa": qa_summary,
        "atlas_summary": {k: v for k, v in atlas_manifest.items() if k != "animations"},
        "timings_seconds": timings,
    }
    (out_root / "pipeline_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
