"""Pure-Python deterministic asset inspection & validation tools (Phase G1).

Supports PNG, JPEG, and WebP with zero external ML/imaging dependencies.
All tools return structured dictionaries with explicit error codes.
"""
from __future__ import annotations

import hashlib
import math
import re
import struct
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

from .schemas import GraphicsAssetMetadata, compute_sha256_file, validate_stable_id

SUPPORTED_FORMATS = {"PNG", "JPEG", "WEBP"}
CANONICAL_ASSET_SUBDIRS = ("approved", "concept", "review", "rejected")
MONSTERBOUND_FILENAME_RE = re.compile(
    r"^(CHAR|CREATURE|ENV|PROP|UI|VFX)-\d{3}_[A-Za-z0-9_]+_v\d{2,3}\.(png|jpg|jpeg|webp)$",
    re.IGNORECASE,
)


def _aspect_ratio_str(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        return "0:0"
    g = math.gcd(width, height)
    return f"{width // g}:{height // g}"


_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
MAX_PNG_BYTES = 512 * 1024 * 1024
MAX_PALETTE_BYTES = 32 * 1024 * 1024
# Adam7 passes: x start, y start, x step, y step
_ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


def _png_data_size(width: int, height: int, bits_per_pixel: int, interlace: int) -> int:
    """Exact size of the decompressed scanlines, one filter byte per row included."""

    def size(w: int, h: int) -> int:
        return h * (1 + (w * bits_per_pixel + 7) // 8) if w > 0 and h > 0 else 0

    if not interlace:
        return size(width, height)
    return sum(size((width - x + dx - 1) // dx, (height - y + dy - 1) // dy) for x, y, dx, dy in _ADAM7)


def _inflate_png(compressed: bytes, expected: int) -> bytes:
    """Decompress all pixel data, refusing damaged, short, or oversized streams."""
    if expected > MAX_PNG_BYTES:
        raise ValueError("PNG_TOO_LARGE")
    try:
        raw = zlib.decompressobj().decompress(compressed, expected + 1)
    except zlib.error as exc:
        raise ValueError("CORRUPTED_PNG_DATA") from exc
    if len(raw) != expected:
        raise ValueError("CORRUPTED_PNG_DATA")
    return raw


def _unfilter_row(kind: int, row: bytearray, prev: bytearray, bpp: int) -> None:
    """Undo a PNG row filter in place; stored bytes are differences from neighbours, not colours."""
    if kind == 0:
        return
    if kind == 1:
        for i in range(bpp, len(row)):
            row[i] = (row[i] + row[i - bpp]) & 0xFF
    elif kind == 2:
        row[:] = bytes((x + up) & 0xFF for x, up in zip(row, prev))
    elif kind == 3:
        for i in range(len(row)):
            left = row[i - bpp] if i >= bpp else 0
            row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
    elif kind == 4:
        for i in range(len(row)):
            left, corner = (row[i - bpp], prev[i - bpp]) if i >= bpp else (0, 0)
            up = prev[i]
            d_left, d_up, d_corner = abs(up - corner), abs(left - corner), abs(left + up - 2 * corner)
            nearest = left if d_left <= d_up and d_left <= d_corner else up if d_up <= d_corner else corner
            row[i] = (row[i] + nearest) & 0xFF
    else:
        raise ValueError("CORRUPTED_PNG_DATA")


def _sample_palette(raw: bytes, width: int, height: int, bpp: int) -> list[str]:
    """Most common colours over an even grid of about 32x32 pixels, rounded to 16 levels per channel."""
    stride = width * bpp + 1
    x_step, y_step = max(1, width // 32), max(1, height // 32)
    counts: Counter[tuple[int, int, int]] = Counter()
    prev = bytearray(stride - 1)
    for y in range(height):
        row = bytearray(raw[y * stride + 1 : (y + 1) * stride])
        _unfilter_row(raw[y * stride], row, prev, bpp)
        prev = row
        if y % y_step == 0:
            for px in range(0, width * bpp, x_step * bpp):
                if bpp == 4 and row[px + 3] == 0:
                    continue  # the colour of a fully transparent pixel is meaningless
                counts[(row[px] & 0xF0, row[px + 1] & 0xF0, row[px + 2] & 0xF0)] += 1
    return [f"#{r:02x}{g:02x}{b:02x}" for (r, g, b), _ in counts.most_common(6)]


def _parse_png(data: bytes) -> dict[str, Any]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("INVALID_PNG_SIGNATURE")
    pos = 8
    width = height = 0
    color_type = None
    bit_depth = None
    interlace = 0
    has_trns = False
    palette: list[str] = []
    idat_chunks: list[bytes] = []
    seen_ihdr = False
    seen_iend = False

    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8]
        chunk_start = pos + 8
        chunk_end = chunk_start + length
        if chunk_end + 4 > len(data):
            raise ValueError("CORRUPTED_PNG_TRUNCATED")
        chunk_data = data[chunk_start:chunk_end]
        if zlib.crc32(data[pos + 4 : chunk_end]) != struct.unpack(">I", data[chunk_end : chunk_end + 4])[0]:
            raise ValueError("CORRUPTED_PNG_CRC")
        if chunk_type == b"IHDR":
            if length != 13:
                raise ValueError("CORRUPTED_PNG_IHDR")
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk_data)
            seen_ihdr = True
        elif chunk_type == b"tRNS":
            has_trns = True
        elif chunk_type == b"PLTE" and length % 3 == 0:
            for i in range(0, min(length, 3 * 16), 3):
                palette.append(f"#{chunk_data[i]:02x}{chunk_data[i+1]:02x}{chunk_data[i+2]:02x}")
        elif chunk_type == b"IDAT":
            idat_chunks.append(chunk_data)
        elif chunk_type == b"IEND":
            seen_iend = True
            break
        pos = chunk_end + 4

    if not seen_ihdr or width <= 0 or height <= 0 or not seen_iend:
        raise ValueError("CORRUPTED_PNG_STRUCTURE")

    has_alpha = color_type in (4, 6) or has_trns
    if color_type not in _PNG_CHANNELS or bit_depth not in (1, 2, 4, 8, 16):
        raise ValueError("CORRUPTED_PNG_IHDR")
    bits_per_pixel = _PNG_CHANNELS[color_type] * bit_depth
    pixels = _inflate_png(b"".join(idat_chunks), _png_data_size(width, height, bits_per_pixel, interlace))
    # Colours are sampled for the common case only: 8-bit RGB(A), not interlaced, of a size worth decoding in Python.
    if color_type in (2, 6) and bit_depth == 8 and not interlace and not palette and len(pixels) <= MAX_PALETTE_BYTES:
        palette = _sample_palette(pixels, width, height, bits_per_pixel // 8)

    return {
        "format": "PNG",
        "width": width,
        "height": height,
        "aspect_ratio": _aspect_ratio_str(width, height),
        "has_alpha": has_alpha,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "palette": palette,
    }


def _parse_jpeg(data: bytes) -> dict[str, Any]:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("INVALID_JPEG_SIGNATURE")
    if data[-2:] != b"\xff\xd9":
        # Some JPEGs may have trailing padding; still check SOF marker thoroughly
        pass
    pos = 2
    sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while pos < len(data) - 1:
        if data[pos] != 0xFF:
            raise ValueError("CORRUPTED_JPEG_MARKER")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD8, 0xD9):
            continue
        if marker == 0xDA:  # Start of Scan — image data follows
            break
        if pos + 2 > len(data):
            raise ValueError("CORRUPTED_JPEG_TRUNCATED")
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(data):
            raise ValueError("CORRUPTED_JPEG_SEGMENT")
        if marker in sof_markers:
            if seg_len < 8:
                raise ValueError("CORRUPTED_JPEG_SOF")
            height, width = struct.unpack(">HH", data[pos + 3 : pos + 7])
            if width <= 0 or height <= 0:
                raise ValueError("CORRUPTED_JPEG_DIMENSIONS")
            return {
                "format": "JPEG",
                "width": width,
                "height": height,
                "aspect_ratio": _aspect_ratio_str(width, height),
                "has_alpha": False,
                "palette": [],
            }
        pos += seg_len
    raise ValueError("CORRUPTED_JPEG_NO_SOF")


def _parse_webp(data: bytes) -> dict[str, Any]:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("INVALID_WEBP_SIGNATURE")
    chunk_type = data[12:16]
    width = height = 0
    has_alpha = False
    if chunk_type == b"VP8X":
        flags = data[20]
        has_alpha = bool(flags & 0x10)
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
    elif chunk_type == b"VP8L":
        if data[20] != 0x2F:
            raise ValueError("CORRUPTED_WEBP_VP8L")
        bits = int.from_bytes(data[21:25], "little")
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        has_alpha = bool((bits >> 28) & 0x1)
    elif chunk_type == b"VP8 ":
        if data[23:26] != b"\x9d\x01\x2a":
            raise ValueError("CORRUPTED_WEBP_VP8")
        width = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        height = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        has_alpha = False
    else:
        raise ValueError("UNSUPPORTED_WEBP_CHUNK")

    if width <= 0 or height <= 0:
        raise ValueError("CORRUPTED_WEBP_DIMENSIONS")
    return {
        "format": "WEBP",
        "width": width,
        "height": height,
        "aspect_ratio": _aspect_ratio_str(width, height),
        "has_alpha": has_alpha,
        "palette": [],
    }


def inspect_image(path: str | Path) -> dict[str, Any]:
    """Deterministically inspect PNG, JPEG, or WebP file and return structured metadata."""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "path": str(p), "error": "File does not exist."}
    if not p.is_file():
        return {"ok": False, "error_code": "NOT_A_FILE", "path": str(p), "error": "Path is not a file."}

    try:
        data = p.read_bytes()
    except OSError as exc:
        return {"ok": False, "error_code": "FILE_UNREADABLE", "path": str(p), "error": str(exc)}

    if not data:
        return {"ok": False, "error_code": "EMPTY_FILE", "path": str(p), "error": "File is 0 bytes."}

    sha256 = hashlib.sha256(data).hexdigest()

    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            info = _parse_png(data)
        elif data[:2] == b"\xff\xd8":
            info = _parse_jpeg(data)
        elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            info = _parse_webp(data)
        else:
            return {
                "ok": False,
                "error_code": "UNSUPPORTED_OR_CORRUPTED_FORMAT",
                "path": str(p),
                "bytes": len(data),
                "sha256": sha256,
                "error": "Header does not match PNG, JPEG, or WebP.",
            }
    except ValueError as exc:
        return {
            "ok": False,
            "error_code": str(exc),
            "path": str(p),
            "bytes": len(data),
            "sha256": sha256,
            "error": f"Image validation failed: {exc}",
        }

    return {
        "ok": True,
        "error_code": None,
        "path": str(p),
        "bytes": len(data),
        "sha256": sha256,
        **info,
    }


def detect_duplicates(paths: list[str | Path]) -> dict[str, Any]:
    """Group files with identical SHA-256 digests."""
    by_hash: dict[str, list[str]] = {}
    errors: list[dict[str, str]] = []
    for raw in paths:
        p = Path(raw)
        if not p.is_file():
            errors.append({"path": str(p), "error_code": "FILE_NOT_FOUND"})
            continue
        digest = compute_sha256_file(p)
        by_hash.setdefault(digest, []).append(str(p))

    duplicates = {h: plist for h, plist in by_hash.items() if len(plist) > 1}
    return {
        "ok": len(errors) == 0,
        "total_scanned": len(paths),
        "unique_hashes": len(by_hash),
        "duplicate_groups": duplicates,
        "duplicate_count": sum(len(v) - 1 for v in duplicates.values()),
        "errors": errors,
    }


def validate_asset_naming(filename: str) -> dict[str, Any]:
    """Check filename against MONSTERBOUND/NGS canonical naming conventions."""
    name = Path(filename).name
    stem = Path(filename).stem
    if MONSTERBOUND_FILENAME_RE.match(name) or validate_stable_id(stem):
        return {"ok": True, "error_code": None, "filename": name}
    return {
        "ok": False,
        "error_code": "INVALID_ASSET_NAMING",
        "filename": name,
        "error": "Expected pattern like CHAR-001_ARIS_front_v01.png or CRT-EMBERFOX-001.png",
    }


def validate_asset_directory(dir_path: str | Path) -> dict[str, Any]:
    """Inspect canonical asset subdirectories (approved/concept/review/rejected)."""
    root = Path(dir_path)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error_code": "DIR_NOT_FOUND", "path": str(root)}

    found_subdirs: dict[str, list[str]] = {}
    missing_subdirs: list[str] = []
    for sub in CANONICAL_ASSET_SUBDIRS:
        sub_path = root / sub
        if sub_path.is_dir():
            found_subdirs[sub] = sorted(
                p.name for p in sub_path.iterdir() if p.is_file() and p.name != ".gitkeep"
            )
        else:
            missing_subdirs.append(sub)

    return {
        "ok": len(missing_subdirs) == 0,
        "error_code": None if not missing_subdirs else "MISSING_CANONICAL_SUBDIRS",
        "path": str(root),
        "subdirs": found_subdirs,
        "missing_subdirs": missing_subdirs,
    }


def validate_metadata_object(meta: GraphicsAssetMetadata) -> dict[str, Any]:
    """Return structured validation result for a GraphicsAssetMetadata record."""
    violations = meta.validate()
    return {
        "ok": len(violations) == 0,
        "error_code": None if not violations else "INVALID_METADATA",
        "violations": violations,
    }
