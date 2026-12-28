#!/usr/bin/env python3
"""Build optimized WebP assets and embed the 54-finish manifest into index.html."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parent.parent
REFS = REPO / "source-refs"
RAW = REPO / "raw-outputs"
ASSETS = REPO / "assets"

VAULT_BASE = Path(r"V:\Claude Vault\Personal\Finances\Shopping\Office Chair")
VAULT_CHAIRS = VAULT_BASE / "chairs"
VAULT_SWATCHES = VAULT_BASE / "swatches"

# Updated categories: 533-5360 Hazey moved into Cool Grays / Charcoal / Black
FAMILIES = [
    ("Light Neutrals", ["533-3775", "533-3019", "533-3863", "533-3822", "533-3946", "533-3276", "533-5747"]),
    ("Warm Browns / Tans", ["533-3915", "533-3823", "533-3051", "533-3591", "533-3914", "533-3022", "533-3200", "533-3023", "533-3913"]),
    ("Cool Grays / Charcoal / Black", ["533-3277", "533-6528", "533-5820", "533-5802", "533-5360", "533-5703", "533-5749"]),
    ("Blues & Teals", ["533-3272", "533-2793", "533-2697", "533-2698", "533-2645", "533-2621", "533-2696", "533-2794", "533-2694", "533-2620", "533-2683", "533-9378"]),
    ("Greens & Earthy Moss", ["533-4345", "533-4361", "533-4510", "533-4487", "533-4488", "533-4448", "533-4303", "533-4302"]),
    ("Reds, Pinks & Warm Accents", ["533-3864", "533-6596", "533-8269", "533-8202", "533-8245", "533-1373", "533-1383", "533-1344", "533-1361", "533-9400", "533-3825"]),
]
FAM_OF = {code: fam for fam, codes in FAMILIES for code in codes}


def save_webp(src: Path, dst: Path, size=None, max_side=None, quality=85):
    im = Image.open(src).convert("RGB")
    if size is not None and im.size != size:
        im = im.resize(size, Image.LANCZOS)
    elif max_side is not None and max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, format="WEBP", quality=quality, method=6)


def swatch_mean_hex(sw_path: Path) -> str:
    arr = np.array(Image.open(sw_path).convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    center = arr[h // 4:3 * h // 4, w // 4:3 * w // 4]
    rgb = np.clip(np.round(center.mean(axis=(0, 1))).astype(int), 0, 255)
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def main():
    anchor_path = REFS / "anchor_white.png"
    before_path = REFS / "before_standard_office.png"
    if not anchor_path.exists() or not before_path.exists():
        sys.exit("Missing anchor_white.png or before_standard_office.png in source-refs/")
    room_size = Image.open(anchor_path).size

    room_dir = ASSETS / "room"
    chair_dir = ASSETS / "chair"
    swatch_dir = ASSETS / "swatch"
    for d in (room_dir, chair_dir, swatch_dir):
        d.mkdir(parents=True, exist_ok=True)

    save_webp(before_path, ASSETS / "before-office.webp", size=room_size, quality=85)

    out_files = sorted(RAW.glob("*.png"))
    if len(out_files) != 54:
        sys.exit(f"Expected 54 PNGs in {RAW}, found {len(out_files)}")

    manifest = []
    for f in out_files:
        m = re.match(r"^(533-\d{4})_(.+)\.png$", f.name)
        if not m:
            print("skip:", f.name)
            continue
        code, raw_name = m.group(1), m.group(2)
        name = raw_name.replace("_", " ")
        webp_name = f.stem + ".webp"
        ch_p = VAULT_CHAIRS / f.name
        sw_p = VAULT_SWATCHES / f.name
        if not ch_p.exists() or not sw_p.exists():
            sys.exit(f"Missing vault chair or swatch for {f.name}")

        save_webp(f, room_dir / webp_name, size=room_size, quality=85)
        save_webp(ch_p, chair_dir / webp_name, size=(832, 1248), quality=85)
        save_webp(sw_p, swatch_dir / webp_name, max_side=320, quality=85)

        manifest.append({
            "code": code,
            "name": name,
            "file": webp_name,
            "hex": swatch_mean_hex(sw_p),
            "family": FAM_OF.get(code, "Other"),
        })

    if len(manifest) != 54:
        sys.exit(f"Expected 54 manifest entries, got {len(manifest)}")
    hazey = next((x for x in manifest if x["code"] == "533-5360"), None)
    assert hazey and hazey["family"] == "Cool Grays / Charcoal / Black", f"Hazey category mismatch: {hazey}"

    index_path = REPO / "index.html"
    if not index_path.exists():
        sys.exit(f"Missing {index_path}")
    html = index_path.read_text(encoding="utf-8")
    payload = json.dumps(manifest, indent=1)
    pat = re.compile(r"/\*MANIFEST_START\*/.*?/\*MANIFEST_END\*/", re.S)
    new_html, n = pat.subn(lambda _: "/*MANIFEST_START*/" + payload + "/*MANIFEST_END*/", html)
    if n != 1:
        sys.exit("index.html: manifest markers not found")
    index_path.write_text(new_html, encoding="utf-8")

    # Report tracked-asset size
    asset_bytes = sum(p.stat().st_size for p in ASSETS.rglob("*") if p.is_file())
    print(f"Built site assets for {room_size[0]}x{room_size[1]} room:")
    print(f"  before:      {(ASSETS / 'before-office.webp').stat().st_size // 1024} KB")
    print(f"  room webp:   {len(list(room_dir.glob('*.webp')))}")
    print(f"  chair webp:  {len(list(chair_dir.glob('*.webp')))}")
    print(f"  swatch webp: {len(list(swatch_dir.glob('*.webp')))}")
    print(f"  assets size: {asset_bytes / 1048576:.2f} MB")


if __name__ == "__main__":
    main()
