#!/usr/bin/env python3
"""Render all 54 Ultrafabrics Brisa finishes inside the BodyBilt x ErgoGenesis 4:3 office anchor.

Usage:
  python scripts/generate_studio_library.py --codes 533-5360,533-3775,533-8202 --workers 3
  python scripts/generate_studio_library.py --all --workers 4
  python scripts/generate_studio_library.py --audit-only
"""
import argparse
import concurrent.futures
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parent.parent
REFS = REPO / "source-refs"
ANCHOR = REFS / "anchor_white.png"
OUT_DIR = REPO / "raw-outputs"
LOG_DIR = REPO / "logs"
LOG = LOG_DIR / "generation_log.csv"

VAULT_BASE = Path(r"V:\Claude Vault\Personal\Finances\Shopping\Office Chair")
VAULT_CHAIRS = VAULT_BASE / "chairs"
VAULT_SWATCHES = VAULT_BASE / "swatches"
CATALOG_JSON = VAULT_SWATCHES / "catalog.json"

MODEL = "gemini-nano-banana-3"
WHITE_CODE = "533-5747"

# Exact coordinates verified from anchor_grid.jpg (1152 x 864)
EVAL_SIZE = (1152, 864)          # (W, H)
BACKREST_ROI = (295, 415, 215, 305)  # (y0, y1, x0, x1) smooth lit center of chair backrest
CHAIR_BBOX = (140, 810, 160, 540)    # (y0, y1, x0, x1) chair exclusion box

PROMPT_TEMPLATE = (
    "Edit Image 1 (the sunlit BodyBilt ergonomic office photograph) to re-upholster ONLY the BodyBilt executive "
    "chair's upholstered surfaces — the contoured headrest, high backrest, sculpted seat cushion, and padded "
    "armrests — into the exact {name} ({code}) Ultrafabrics Brisa polyurethane leatherette color, hue, brightness, "
    "subtle pebbled grain, and soft matte-satin sheen shown in Image 2 (studio chair) and Image 3 (swatch). Keep "
    "the chair's EXACT position, EXACT size and scale, EXACT smooth BodyBilt silhouette with no added backrest "
    "seams, black 5-star base, casters, contact shadows, and the ENTIRE surrounding BodyBilt office (Series 2 "
    "height-adjustable desk, Multi-Flex monitor mount & dual monitors, Elevator under-desk CPU holder & sling, "
    "walls, window, rug, floor, decor) 100% unchanged from Image 1. Match Image 1's clean, even, color-neutral "
    "natural room lighting — do NOT darken or shift the room; preserve the true brightness and hue of {name} "
    "({code}) from Image 2 and Image 3 with realistic soft shading. Output a single photorealistic interior "
    "photograph with no text, labels, color codes, or watermarks."
)

LOG_LOCK = threading.Lock()


def fname(code, name):
    return f"{code}_{name.strip().replace(' ', '_')}.png"


def _luma(rgb):
    return float(0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2])


def load_anchor_arr():
    im = Image.open(ANCHOR).convert("RGB")
    if im.size != EVAL_SIZE:
        sys.exit(f"Anchor size {im.size} != expected {EVAL_SIZE}")
    return np.array(im, dtype=np.float32)


def _bg_mask():
    m = np.ones((EVAL_SIZE[1], EVAL_SIZE[0]), dtype=bool)
    y0, y1, x0, x1 = CHAIR_BBOX
    m[y0:y1, x0:x1] = False
    return m


BG_MASK = _bg_mask()


def audit_output(out_path: Path, swatch_path: Path, anchor_arr: np.ndarray, is_anchor: bool = False):
    im = Image.open(out_path).convert("RGB")
    size_ok = (im.size == EVAL_SIZE)
    eval_im = im if size_ok else im.resize(EVAL_SIZE, Image.LANCZOS)
    arr = np.array(eval_im, dtype=np.float32)

    bg_diff = float(np.mean(np.abs(arr[BG_MASK] - anchor_arr[BG_MASK])))

    by0, by1, bx0, bx1 = BACKREST_ROI
    rm_med = np.median(arr[by0:by1, bx0:bx1].reshape(-1, 3), axis=0)

    sw = np.array(Image.open(swatch_path).convert("RGB"), dtype=np.float32)
    sh, sw_w = sw.shape[:2]
    sw_med = np.median(sw[sh // 4:3 * sh // 4, sw_w // 4:3 * sw_w // 4].reshape(-1, 3), axis=0)

    sw_L = _luma(sw_med)
    rm_L = _luma(rm_med)
    dL = rm_L - sw_L
    hue_diff = float(np.linalg.norm((rm_med - rm_L) - (sw_med - sw_L)))

    reasons = []
    score = 0.0

    if not size_ok:
        reasons.append(f"size={im.size}")
        score += 50.0
    if bg_diff >= 6.5:
        reasons.append(f"bg={bg_diff:.2f}")
        score += (bg_diff - 6.5) * 6.0 + 10.0

    if not is_anchor:
        # Calibrated against anchor_white.png's real sunlit backrest shading (L=170.8 for sw_L=252.3)
        expected_L = 0.72 * sw_L + 8.0
        dL_cal = rm_L - expected_L
        if abs(dL_cal) > 30.0:
            reasons.append(f"dL_cal={dL_cal:+.1f}")
            score += (abs(dL_cal) - 30.0) + 10.0
        if hue_diff >= 38.0:
            reasons.append(f"hue={hue_diff:.1f}")
            score += (hue_diff - 38.0) + 10.0

    metrics = {
        "size": f"{im.size[0]}x{im.size[1]}",
        "bg": round(bg_diff, 2),
        "sw_L": round(sw_L, 1),
        "rm_L": round(rm_L, 1),
        "dL": round(dL, 1),
        "hue": round(hue_diff, 1),
    }
    return (len(reasons) == 0), round(score, 2), metrics, reasons


def _safe_unlink(p):
    try:
        if p and p.exists():
            p.unlink()
    except OSError:
        pass


def run_gen_to_path(prompt, inputs, dest_path: Path):
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    _safe_unlink(dest_path)
    cmd = [
        "gemini-api", "image", prompt,
        "-m", MODEL,
        "--aspect-ratio", "4:3",
        "--image-size", "1K",
        "--output-mime-type", "image/png",
        "--out", str(dest_path),
    ]
    for i in inputs:
        cmd += ["-i", str(i)]
    err = ""
    for wait in (5, 15, 30, None):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and dest_path.exists() and dest_path.stat().st_size > 0:
            return "OK", ""
        err = (r.stderr or r.stdout or "").strip().replace("\n", " ")[:300]
        transient = re.search(r"429|500|502|503|504|timeout|temporar|tls|connection|reset", err, re.I)
        if r.returncode in (2, 3) or not transient or wait is None:
            break
        time.sleep(wait)
    _safe_unlink(dest_path)
    return "FAILED", err


def log_row(row):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_LOCK:
        new = not LOG.exists()
        with LOG.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["timestamp", "code", "name", "status", "detail"])
            w.writerow(row)


def process(entry, anchor_arr, force=False, qa_retries=3):
    code, name = entry["code"], entry["name"]
    fn = fname(code, name)
    sw_p = VAULT_SWATCHES / fn
    ch_p = VAULT_CHAIRS / fn
    out_p = OUT_DIR / fn

    if not sw_p.exists() or not ch_p.exists():
        msg = f"Missing vault input for {fn}"
        log_row([datetime.now().isoformat(timespec="seconds"), code, name, "FAILED", msg])
        with LOG_LOCK:
            print(f"{code} {name}: FAILED {msg}", flush=True)
        return False

    if code == WHITE_CODE:
        if force or not out_p.exists() or out_p.stat().st_size == 0:
            shutil.copy2(ANCHOR, out_p)
        ok, _, metrics, reasons = audit_output(out_p, sw_p, anchor_arr, is_anchor=True)
        status = "COPIED_ANCHOR" if ok else "QA_WARN"
        detail = f"{metrics} {','.join(reasons)}".strip()
        log_row([datetime.now().isoformat(timespec="seconds"), code, name, status, detail])
        with LOG_LOCK:
            print(f"{code} {name}: {status} {detail}", flush=True)
        return True

    if not force and out_p.exists() and out_p.stat().st_size > 0:
        with LOG_LOCK:
            print(f"{code} {name}: SKIPPED_EXISTS", flush=True)
        return True

    prompt = PROMPT_TEMPLATE.format(name=name, code=code)
    tid = f"{os.getpid()}.{threading.get_ident()}"
    best_p, best_score, best_metrics, best_reasons = None, float("inf"), None, []
    last_err = ""
    attempts = max(1, qa_retries)

    for att in range(1, attempts + 1):
        cand_p = out_p.with_name(f"{out_p.stem}.qa{att}.{tid}.png")
        st, err = run_gen_to_path(prompt, [ANCHOR, ch_p, sw_p], cand_p)
        if st != "OK":
            last_err = err
            continue
        passed, score, metrics, reasons = audit_output(cand_p, sw_p, anchor_arr)
        if score < best_score:
            _safe_unlink(best_p)
            best_p, best_score, best_metrics, best_reasons = cand_p, score, metrics, reasons
        else:
            _safe_unlink(cand_p)
        if passed:
            os.replace(best_p, out_p)
            detail = f"qa=PASS(try={att}/{attempts}) {metrics}"
            log_row([datetime.now().isoformat(timespec="seconds"), code, name, "OK", detail])
            with LOG_LOCK:
                print(f"{code} {name}: OK {detail}", flush=True)
            return True
        last_err = f"try={att}/{attempts} {','.join(reasons)} {metrics}"

    if best_p is not None and best_p.exists():
        os.replace(best_p, out_p)
        detail = f"qa=WARN({','.join(best_reasons)}) {best_metrics}"
        log_row([datetime.now().isoformat(timespec="seconds"), code, name, "QA_WARN", detail])
        with LOG_LOCK:
            print(f"{code} {name}: QA_WARN {detail}", flush=True)
        return True

    log_row([datetime.now().isoformat(timespec="seconds"), code, name, "FAILED", last_err])
    with LOG_LOCK:
        print(f"{code} {name}: FAILED {last_err}", flush=True)
    return False


def run_audit(cat, anchor_arr):
    passed, failed = [], []
    for e in cat:
        code, name = e["code"], e["name"]
        fn = fname(code, name)
        out_p = OUT_DIR / fn
        sw_p = VAULT_SWATCHES / fn
        if not out_p.exists():
            failed.append((code, name, 999.0, {}, ["MISSING"]))
            continue
        ok, score, m, reasons = audit_output(out_p, sw_p, anchor_arr, is_anchor=(code == WHITE_CODE))
        if ok:
            passed.append((code, name, m))
        else:
            failed.append((code, name, score, m, reasons))
    print(f"AUDIT: {len(passed)}/{len(cat)} PASS, {len(failed)} FAIL")
    if failed:
        print("FAILURES:")
        for code, name, score, m, reasons in sorted(failed, key=lambda x: -x[2]):
            print(f"  {code} {name:16s} | reasons={','.join(reasons)} | {m}")
    return len(failed) == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", help="Comma-separated swatch codes")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--qa-retries", type=int, default=3)
    a = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    cat = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    anchor_arr = load_anchor_arr()

    if a.audit_only:
        if a.codes:
            wanted = {c.strip() for c in a.codes.split(",") if c.strip()}
            cat = [c for c in cat if c["code"] in wanted]
        sys.exit(0 if run_audit(cat, anchor_arr) else 1)

    if a.codes:
        wanted = [c.strip() for c in a.codes.split(",") if c.strip()]
        by_code = {c["code"]: c for c in cat}
        missing = [c for c in wanted if c not in by_code]
        if missing:
            sys.exit(f"Unknown codes: {','.join(missing)}")
        cat = [by_code[c] for c in wanted]
    elif not a.all:
        sys.exit("Pass --codes, --all, or --audit-only")

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        ok = sum(ex.map(lambda c: process(c, anchor_arr, force=a.force, qa_retries=a.qa_retries), cat))
    print(f"Done: {ok}/{len(cat)} completed. Log: {LOG}")
    sys.exit(0 if ok == len(cat) else 1)


if __name__ == "__main__":
    main()
