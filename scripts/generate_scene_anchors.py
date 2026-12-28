#!/usr/bin/env python3
"""Generate the BodyBilt x ErgoGenesis 4:3 showcase anchor and pixel-aligned 'Before' room.

Usage:
  python scripts/generate_scene_anchors.py --scene anchor
  python scripts/generate_scene_anchors.py --scene before
  python scripts/generate_scene_anchors.py --grid
"""
import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
REFS = REPO / "source-refs"
VAULT_WHITE_CHAIR = Path(r"V:\Claude Vault\Personal\Finances\Shopping\Office Chair\chairs\533-5747_White.png")
DESK_REF = REFS / "series2_desk.jpg"
MOUNT_REF = REFS / "multiflex_mount.jpg"
CPU_REF = REFS / "elevator_cpu.jpg"
ANCHOR_OUT = REFS / "anchor_white.png"
BEFORE_OUT = REFS / "before_standard_office.png"

MODEL = "gemini-nano-banana-3"

ANCHOR_PROMPT = (
    "Create a crisp, photorealistic, magazine-quality architectural interior photograph (4:3 horizontal framing) "
    "of a clean, modern, sunlit executive home office showcasing four exact ergonomic office products arranged "
    "naturally together with zero clutter. Room architecture: warm light-oak hardwood flooring, a simple low-pile "
    "neutral light-gray woven area rug under the desk and chair, clean warm-white architectural walls, a soft "
    "minimal potted green plant in the far back corner, and abundant diffused natural daylight entering gently "
    "from an off-camera front-left window so EVERY product is brightly, evenly, and color-neutrally lit with NO "
    "dark backlighting or harsh glare. "
    "Product 1 (hero subject, center-left foreground, completely unobstructed, angled 3/4 facing right toward the "
    "desk): the exact BodyBilt Executive Ergonomic Chair from Image 1 — preserve its exact smooth contoured "
    "headrest, smooth high backrest with NO horizontal seams or tufting, sculpted contoured seat cushion, "
    "rounded padded armrests, black under-seat mechanism, black 5-star base, and casters, upholstered in clean "
    "Ultrafabrics Brisa White (533-5747) leatherette. "
    "Product 2 (center-right, seated cleanly beside the chair so the viewer sees underneath it clearly): the "
    "exact BodyBilt Series 2 Height-Adjustable Desk from Image 2 — preserve its exact warm-white beveled laminate "
    "desktop, platinum/silver two-leg three-stage electric sit-stand T-legs, flat beveled T-feet, and small black "
    "digital memory keypad mounted under the front-right edge. "
    "Product 3 (mounted along the back edge of the desk, clearly visible): the exact BodyBilt Multi-Flex Monitor "
    "Arm Mounting Rail from Image 3 — a horizontal silver aluminum sliding rail clamped along the back of the "
    "desk supporting dual articulated silver monitor arms holding two sleek thin-bezel black monitors, plus a "
    "clean low-profile wireless keyboard and mouse on the desk surface with zero cable clutter. "
    "Product 4 (clearly visible suspended underneath the right side of the desk, NOT hidden behind the chair): "
    "the exact BodyBilt Elevator Under-Desk CPU Holder from Image 4 — a silver under-desk mounting track with a "
    "breathable dark-gray mesh fabric sling suspending a clean matte-black desktop PC tower several inches off "
    "the floor beneath the right side of the desktop. "
    "Photographed straight-on at comfortable standing eye level with a 35mm architectural lens, natural contact "
    "shadows on the rug and hardwood floor, realistic material textures, accurate neutral white balance, zero "
    "text, zero logos, zero watermarks, zero floating parts."
)

BEFORE_PROMPT = (
    "Edit Image 1 (the sunlit modern executive office photograph) to replace ONLY the ergonomic workstation "
    "furniture with basic, plain, non-ergonomic standard office furniture in the EXACT same footprint and camera "
    "perspective. Keep the room architecture, warm-white walls, baseboards, back-corner plant, warm light-oak "
    "hardwood floor, light-gray woven area rug, lighting direction, exposure, color temperature, shadows, camera "
    "angle, and 4:3 framing 100% PIXEL-IDENTICAL to Image 1. "
    "Changes to make ONLY to the furniture: "
    "(1) Replace the white BodyBilt executive chair with a basic budget black mesh task chair (low-to-mid black "
    "mesh backrest, NO sculpted headrest, flat thin black fabric seat, simple fixed plastic T-armrests, plain "
    "plastic 5-star base) in the exact same position and angle. "
    "(2) Replace the white Series 2 height-adjustable T-leg desk with a plain static medium-dark walnut laminate "
    "boxy desk with straight panel legs and NO sit-stand telescoping columns and NO digital keypad. "
    "(3) Remove the silver Multi-Flex sliding rail and floating articulated monitor arms; set the two monitors on "
    "plain clunky black plastic desk stands directly on the desktop, with a couple of subtle everyday power/video "
    "cables hanging neatly down behind the desk. "
    "(4) Remove the under-desk Elevator CPU sling and mounting track completely, and place the matte-black PC "
    "tower directly on the hardwood floor next to the right desk leg. "
    "Output a single photorealistic architectural interior photograph with no text, labels, logos, or watermarks."
)


def run_gen(prompt, inputs, out_path):
    tmp = out_path.with_name(f"{out_path.stem}.tmp.{os.getpid()}.png")
    if tmp.exists():
        tmp.unlink()
    cmd = [
        "gemini-api", "image", prompt,
        "-m", MODEL,
        "--aspect-ratio", "4:3",
        "--image-size", "1K",
        "--output-mime-type", "image/png",
        "--out", str(tmp),
    ]
    for i in inputs:
        if not Path(i).exists():
            sys.exit(f"Missing input image: {i}")
        cmd += ["-i", str(i)]
    err = ""
    for wait in (5, 15, 30, None):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, out_path)
            im = Image.open(out_path)
            print(f"OK -> {out_path} ({im.size[0]}x{im.size[1]}, {out_path.stat().st_size // 1024} KB)")
            return
        err = (r.stderr or r.stdout or "").strip().replace("\n", " ")[:400]
        if not re.search(r"429|500|502|503|504|timeout|temporar|tls|connection|reset", err, re.I) or wait is None:
            break
        time.sleep(wait)
    if tmp.exists():
        tmp.unlink()
    sys.exit(f"FAILED generating {out_path}: {err}")


def check_before_alignment():
    a = np.array(Image.open(ANCHOR_OUT).convert("RGB"), dtype=np.float32)
    b_im = Image.open(BEFORE_OUT).convert("RGB")
    if b_im.size != (a.shape[1], a.shape[0]):
        print(f"WARNING: size mismatch anchor={a.shape[1]}x{a.shape[0]} vs before={b_im.size}")
        b_im = b_im.resize((a.shape[1], a.shape[0]), Image.LANCZOS)
    b = np.array(b_im, dtype=np.float32)
    h, w = a.shape[:2]
    # Check outer walls / ceiling / top border alignment
    top_strip = float(np.mean(np.abs(a[:int(h * 0.18), :] - b[:int(h * 0.18), :])))
    left_strip = float(np.mean(np.abs(a[:, :int(w * 0.08)] - b[:, :int(w * 0.08)])))
    right_strip = float(np.mean(np.abs(a[:, int(w * 0.92):] - b[:, int(w * 0.92):])))
    print(f"Alignment mean abs diff — top={top_strip:.2f}, left={left_strip:.2f}, right={right_strip:.2f}")


def make_grid(out_grid: Path):
    im = Image.open(ANCHOR_OUT).convert("RGB")
    w, h = im.size
    draw = ImageDraw.Draw(im)
    step = 100
    for x in range(0, w, step):
        col = (255, 60, 60) if x % 200 == 0 else (255, 180, 60)
        draw.line([(x, 0), (x, h)], fill=col, width=1)
        draw.rectangle([x + 2, 2, x + 36, 18], fill=(0, 0, 0))
        draw.text((x + 4, 4), str(x), fill=(255, 255, 255))
    for y in range(0, h, step):
        col = (60, 180, 255) if y % 200 == 0 else (140, 220, 255)
        draw.line([(0, y), (w, y)], fill=col, width=1)
        draw.rectangle([2, y + 2, 36, y + 18], fill=(0, 0, 0))
        draw.text((4, y + 4), str(y), fill=(255, 255, 255))
    out_grid.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_grid, quality=92)
    print(f"Saved coordinate grid ({w}x{h}) -> {out_grid}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", choices=["anchor", "before"])
    ap.add_argument("--grid", help="Write coordinate grid overlay PNG/JPG to this path")
    a = ap.parse_args()
    if a.scene == "anchor":
        run_gen(ANCHOR_PROMPT, [VAULT_WHITE_CHAIR, DESK_REF, MOUNT_REF, CPU_REF], ANCHOR_OUT)
    elif a.scene == "before":
        if not ANCHOR_OUT.exists():
            sys.exit("Run --scene anchor first")
        run_gen(BEFORE_PROMPT, [ANCHOR_OUT], BEFORE_OUT)
        check_before_alignment()
    if a.grid:
        make_grid(Path(a.grid))


if __name__ == "__main__":
    main()
