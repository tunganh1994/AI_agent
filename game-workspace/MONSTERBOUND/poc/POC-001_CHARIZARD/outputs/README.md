# POC-001 Charizard Outputs (Local ComfyUI v0.50.0 + DreamShaper_8_pruned.safetensors)

All images below were generated **locally on NVIDIA GeForce GTX 1650 (4 GB VRAM)** using `--listen 127.0.0.1 --port 8188 --lowvram --fp32-vae` (no cloud, no LoRA).

| File | Method | Resolution | Size | Notes |
| --- | --- | --- | --- | --- |
| `CREATURE-006_CHARIZARD_poc001_287d2e84.png` | `txt2img` (`--fp16-vae`) | `512x768` | `2,445 B` | Pure black `#000000` (GTX 1650 Turing FP16 NaN bug; kept for transparency). |
| `CREATURE-006_CHARIZARD_fp32vae_502bc452.png` | `txt2img` (`--fp32-vae`) | `512x768` | `331,452 B` | First real color image; cel-shaded anime style works, but color-swapped (teal body / orange wings) and missing tail flame. |
| `CREATURE-006_CHARIZARD_i2i_d35.png` | `img2img` from official Charizard #006 (`denoise=0.35`) | `512x512` | `175,275 B` | Best canonical reconstruction: orange body, teal wings, exact silhouette, tail flame intact. Left lower wing edge faint. |
| `CREATURE-006_CHARIZARD_i2i_d48.png` | `img2img` from official Charizard #006 (`denoise=0.48`) | `512x512` | `177,414 B` | Sharper cel linework, but horns deformed & tail flame lost. |
| `CREATURE-006_CHARIZARD_i2i_d60.png` | `img2img` from official Charizard #006 (`denoise=0.60`) | `512x512` | `186,674 B` | Strongest anime linework, but drifts from Charizard identity. |
| `CREATURE-006_CHARIZARD_chibi_d25.png` | `img2img` from user chibi benchmark (`denoise=0.25`) | `512x512` | `305,604 B` | Closest match to user's MONSTERBOUND benchmark: cute eyes, bold dark navy outline, orange body, teal wings, tail flame, no watermark. Tiny speck on right tail. |
| `CREATURE-006_CHARIZARD_chibi_d35.png` | `img2img` from user chibi benchmark (`denoise=0.35`) | `512x512` | `303,393 B` | Cleanest overall linework (no speck/watermark), preserves colors/pose/flame; slightly fiercer expression & light horn tips. |
| `CREATURE-006_CHARIZARD_chibi_d45.png` | `img2img` from user chibi benchmark (`denoise=0.45`) | `512x512` | `312,400 B` | Slight drift (forehead tuft, belly center line, left claw artifact). |
