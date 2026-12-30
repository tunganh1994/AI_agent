"""Generate a real demonstrable graphics output bundle inside data/demo_graphics/."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from ngs_graphics.studio_ops import encode_png_rgba, generate_idle_animation, run_style_experiments  # noqa: E402


def main() -> None:
    out_root = ROOT / "data" / "demo_graphics"
    out_root.mkdir(parents=True, exist_ok=True)
    src = out_root / "source_creature_raw.png"

    # Build a crisp stylized 64x64 creature silhouette with cel gradient & eyes
    size = 64
    rgba = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            dx, dy = x - 32, y - 36
            in_body = (dx * dx) / (18 * 18) + (dy * dy) / (18 * 18) <= 1.0
            in_ear_l = ((x - 20) ** 2) / 25 + ((y - 16) ** 2) / 100 <= 1.0
            in_ear_r = ((x - 44) ** 2) / 25 + ((y - 16) ** 2) / 100 <= 1.0
            if in_body or in_ear_l or in_ear_r:
                idx = (y * size + x) * 4
                r = min(255, int(250 - max(0, y - 18) * 1.2))
                g = min(255, int(218 - max(0, y - 20) * 1.6))
                b = min(255, int(55 + (x > 36) * 20))
                if (x - 25) ** 2 + (y - 32) ** 2 <= 9 or (x - 39) ** 2 + (y - 32) ** 2 <= 9:
                    r, g, b = 30, 24, 38
                elif (x - 22) ** 2 + (y - 40) ** 2 <= 12 or (x - 42) ** 2 + (y - 40) ** 2 <= 12:
                    r, g, b = 235, 70, 65
                rgba[idx : idx + 4] = bytes((r, g, b, 255))

    encode_png_rgba(src, size, size, rgba)
    exp = run_style_experiments(src, out_root / "experiments", out_root / "generated", "CREATURE-DEMO-001")
    anim = generate_idle_animation(
        exp["promoted_to_generated"], out_root / "generated" / "anim", "CREATURE-DEMO-001", "idle", frame_count=4, amplitude_px=2
    )
    print(json.dumps({"experiment": exp["selected_experiment"], "score": exp["selected_score"], "winner": exp["promoted_to_generated"], "spritesheet": anim["spritesheet"], "spritesheet_sha256": anim["spritesheet_sha256"], "godot_tres": anim["godot_spriteframes"]}, indent=2))


if __name__ == "__main__":
    main()
