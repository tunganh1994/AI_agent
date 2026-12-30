"""Executable Graphics Production Operations for NGS Graphics Agent (pure Python 3.13).

Provides real, deterministic image compositing, cel-shading quantization, anime outline
generation, 2D animation frame synthesis, spritesheet packing, multi-experiment
candidate selection, and Godot 4 SpriteFrames export — keeping experiments/, generated/,
and approved/ strictly separated.
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any

from .asset_tools import inspect_image
from .reconstruction import generate_godot4_spriteframes_tres
from .schemas import compute_sha256_file


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png_rgba(path: str | Path) -> tuple[int, int, bytearray]:
    """Decode an 8-bit non-interlaced RGB or RGBA PNG into a mutable RGBA bytearray."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("INVALID_PNG_SIGNATURE")
    pos = 8
    width = height = bit_depth = color_type = 0
    idat_parts: list[bytes] = []
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        if ctype == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
            interlace = chunk[12]
            if bit_depth != 8 or color_type not in (2, 6) or interlace != 0:
                raise ValueError("UNSUPPORTED_PNG_ENCODING")
        elif ctype == b"IDAT":
            idat_parts.append(chunk)
        elif ctype == b"IEND":
            break
        pos += 12 + length

    raw = zlib.decompress(b"".join(idat_parts))
    bpp = 4 if color_type == 6 else 3
    stride = width * bpp
    recon = bytearray(width * height * bpp)
    src = 0
    for y in range(height):
        ftype = raw[src]
        src += 1
        row_out = y * stride
        prev_out = (y - 1) * stride
        for x in range(stride):
            v = raw[src]
            src += 1
            a = recon[row_out + x - bpp] if x >= bpp else 0
            b = recon[prev_out + x] if y > 0 else 0
            c = recon[prev_out + x - bpp] if (y > 0 and x >= bpp) else 0
            if ftype == 0:
                val = v
            elif ftype == 1:
                val = (v + a) & 0xFF
            elif ftype == 2:
                val = (v + b) & 0xFF
            elif ftype == 3:
                val = (v + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                val = (v + _paeth(a, b, c)) & 0xFF
            else:
                raise ValueError(f"UNSUPPORTED_PNG_FILTER_{ftype}")
            recon[row_out + x] = val

    if color_type == 6:
        return width, height, recon
    rgba = bytearray(width * height * 4)
    for i in range(width * height):
        rgba[i * 4] = recon[i * 3]
        rgba[i * 4 + 1] = recon[i * 3 + 1]
        rgba[i * 4 + 2] = recon[i * 3 + 2]
        rgba[i * 4 + 3] = 255
    return width, height, rgba


def encode_png_rgba(path: str | Path, width: int, height: int, rgba: bytes | bytearray) -> dict[str, Any]:
    """Encode an RGBA pixel buffer to a valid PNG file and return verified metadata."""
    if len(rgba) != width * height * 4:
        raise ValueError("INVALID_RGBA_BUFFER_LENGTH")

    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    stride = width * 4
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        rows.extend(rgba[y * stride : (y + 1) * stride])
    idat = zlib.compress(bytes(rows), level=6)
    png_bytes = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(png_bytes)
    return inspect_image(out)


def apply_cel_shading_and_outline(
    source_path: str | Path,
    output_path: str | Path,
    levels: int = 4,
    add_outline: bool = True,
    outline_rgb: tuple[int, int, int] = (32, 24, 48),
) -> dict[str, Any]:
    """Quantize RGB into clean cel-shading bands and optionally add a 1px dark anime outline."""
    w, h, rgba = decode_png_rgba(source_path)
    out = bytearray(rgba)
    step = 255.0 / max(1, levels - 1)
    for i in range(0, len(out), 4):
        if out[i + 3] > 0:
            out[i] = int(round(round(out[i] / step) * step))
            out[i + 1] = int(round(round(out[i + 1] / step) * step))
            out[i + 2] = int(round(round(out[i + 2] / step) * step))

    if add_outline:
        base = bytes(out)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 4
                if base[idx + 3] == 0:
                    neighbor_opaque = False
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < w and 0 <= ny < h and base[(ny * w + nx) * 4 + 3] > 16:
                            neighbor_opaque = True
                            break
                    if neighbor_opaque:
                        out[idx] = outline_rgb[0]
                        out[idx + 1] = outline_rgb[1]
                        out[idx + 2] = outline_rgb[2]
                        out[idx + 3] = 255

    meta = encode_png_rgba(output_path, w, h, out)
    unique_colors = len(
        {(out[i], out[i + 1], out[i + 2]) for i in range(0, len(out), 4) if out[i + 3] > 16}
    )
    opaque_pixels = sum(1 for i in range(0, len(out), 4) if out[i + 3] > 16)
    return {
        "ok": meta["ok"],
        "output_path": str(output_path),
        "width": w,
        "height": h,
        "levels": levels,
        "outline": add_outline,
        "unique_colors": unique_colors,
        "opaque_ratio": round(opaque_pixels / max(1, w * h), 4),
        "sha256": meta.get("sha256", ""),
    }


def composite_sprite(
    base_path: str | Path,
    overlay_path: str | Path,
    output_path: str | Path,
    offset_x: int = 0,
    offset_y: int = 0,
) -> dict[str, Any]:
    """Alpha-composite an overlay PNG onto a base PNG."""
    bw, bh, base = decode_png_rgba(base_path)
    ow, oh, over = decode_png_rgba(overlay_path)
    canvas = bytearray(base)
    for y in range(oh):
        ty = y + offset_y
        if not (0 <= ty < bh):
            continue
        for x in range(ow):
            tx = x + offset_x
            if not (0 <= tx < bw):
                continue
            si = (y * ow + x) * 4
            sa = over[si + 3] / 255.0
            if sa <= 0:
                continue
            di = (ty * bw + tx) * 4
            da = canvas[di + 3] / 255.0
            out_a = sa + da * (1.0 - sa)
            if out_a <= 0:
                continue
            for c in range(3):
                canvas[di + c] = int(
                    round((over[si + c] * sa + canvas[di + c] * da * (1.0 - sa)) / out_a)
                )
            canvas[di + 3] = int(round(out_a * 255.0))
    return encode_png_rgba(output_path, bw, bh, canvas)


def pack_spritesheet(frame_paths: list[str | Path], output_png: str | Path, output_atlas_json: str | Path | None = None) -> dict[str, Any]:
    """Pack equal-size RGBA PNG frames horizontally into a single spritesheet PNG + atlas metadata."""
    if not frame_paths:
        raise ValueError("NO_FRAMES_PROVIDED")
    decoded = [decode_png_rgba(p) for p in frame_paths]
    fw, fh = decoded[0][0], decoded[0][1]
    for idx, (w, h, _) in enumerate(decoded):
        if w != fw or h != fh:
            raise ValueError(f"FRAME_DIMENSION_MISMATCH at index {idx}: expected {fw}x{fh}, got {w}x{h}")

    sheet_w = fw * len(decoded)
    sheet_h = fh
    sheet = bytearray(sheet_w * sheet_h * 4)
    frames_meta: list[dict[str, Any]] = []
    for idx, (_, _, px) in enumerate(decoded):
        ox = idx * fw
        for y in range(fh):
            src_start = y * fw * 4
            dst_start = (y * sheet_w + ox) * 4
            sheet[dst_start : dst_start + fw * 4] = px[src_start : src_start + fw * 4]
        frames_meta.append({"index": idx, "x": ox, "y": 0, "width": fw, "height": fh, "source": str(frame_paths[idx])})

    meta = encode_png_rgba(output_png, sheet_w, sheet_h, sheet)
    atlas = {
        "spritesheet_path": str(output_png),
        "sheet_width": sheet_w,
        "sheet_height": sheet_h,
        "frame_width": fw,
        "frame_height": fh,
        "frame_count": len(decoded),
        "sha256": meta.get("sha256", ""),
        "frames": frames_meta,
    }
    if output_atlas_json:
        ap = Path(output_atlas_json)
        ap.parent.mkdir(parents=True, exist_ok=True)
        ap.write_text(json.dumps(atlas, indent=2), encoding="utf-8")
    return atlas


def generate_idle_animation(
    base_sprite_path: str | Path,
    output_dir: str | Path,
    asset_id: str,
    action_name: str = "idle",
    frame_count: int = 4,
    amplitude_px: int = 2,
    fps: float = 8.0,
) -> dict[str, Any]:
    """Generate real animated PNG frames, packed spritesheet, atlas JSON, and Godot 4 SpriteFrames .tres."""
    w, h, base = decode_png_rgba(base_sprite_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    frame_paths: list[Path] = []
    res_paths: list[str] = []

    for i in range(frame_count):
        dy = int(round(math.sin((2.0 * math.pi * i) / max(1, frame_count)) * amplitude_px))
        frame = bytearray(w * h * 4)
        for y in range(h):
            sy = y - dy
            if 0 <= sy < h:
                frame[y * w * 4 : (y + 1) * w * 4] = base[sy * w * 4 : (sy + 1) * w * 4]
        fp = out_dir / f"{asset_id}_{action_name}_{i:02d}.png"
        encode_png_rgba(fp, w, h, frame)
        frame_paths.append(fp)
        res_paths.append(f"res://assets/{fp.name}")

    sheet_path = out_dir / f"{asset_id}_{action_name}_spritesheet.png"
    atlas_path = out_dir / f"{asset_id}_{action_name}_atlas.json"
    atlas = pack_spritesheet(frame_paths, sheet_path, atlas_path)

    tres_text = generate_godot4_spriteframes_tres(action_name, res_paths, fps=fps, loop=True)
    tres_path = out_dir / f"{asset_id}_{action_name}.tres"
    tres_path.write_text(tres_text, encoding="utf-8")

    return {
        "ok": True,
        "asset_id": asset_id,
        "action_name": action_name,
        "frames": [str(p) for p in frame_paths],
        "spritesheet": str(sheet_path),
        "atlas": str(atlas_path),
        "godot_spriteframes": str(tres_path),
        "spritesheet_sha256": atlas["sha256"],
    }


def run_style_experiments(
    source_path: str | Path,
    experiments_dir: str | Path,
    generated_dir: str | Path,
    asset_id: str,
    configs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run multiple cel-shading/outline experiments, score deterministically, promote best to generated/."""
    exp_root = Path(experiments_dir)
    gen_root = Path(generated_dir)
    exp_root.mkdir(parents=True, exist_ok=True)
    gen_root.mkdir(parents=True, exist_ok=True)

    candidates = configs or [
        {"name": "cel_3_outline", "levels": 3, "outline": True},
        {"name": "cel_4_outline", "levels": 4, "outline": True},
        {"name": "cel_5_no_outline", "levels": 5, "outline": False},
    ]

    results: list[dict[str, Any]] = []
    for cfg in candidates:
        out_file = exp_root / f"{asset_id}_{cfg['name']}.png"
        res = apply_cel_shading_and_outline(
            source_path=source_path,
            output_path=out_file,
            levels=int(cfg["levels"]),
            add_outline=bool(cfg["outline"]),
        )
        # Deterministic quality score favoring clean cel palette (8..48 colors), outline, and readable silhouette
        colors = res["unique_colors"]
        color_score = 1.0 if 4 <= colors <= 48 else 0.5
        outline_score = 0.25 if res["outline"] else 0.0
        silhouette_score = 0.5 if 0.15 <= res["opaque_ratio"] <= 0.85 else 0.1
        res["name"] = cfg["name"]
        res["score"] = round(color_score + outline_score + silhouette_score, 3)
        results.append(res)

    winner = max(results, key=lambda r: r["score"])
    winner_dest = gen_root / f"{asset_id}_candidate.png"
    winner_dest.write_bytes(Path(winner["output_path"]).read_bytes())

    report = {
        "ok": True,
        "asset_id": asset_id,
        "source_path": str(source_path),
        "source_sha256": compute_sha256_file(Path(source_path)),
        "experiments": results,
        "selected_experiment": winner["name"],
        "selected_score": winner["score"],
        "promoted_to_generated": str(winner_dest),
        "promoted_sha256": compute_sha256_file(winner_dest),
    }
    report_path = gen_root / f"{asset_id}_experiment_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["report_path"] = str(report_path)
    return report
