#!/usr/bin/env python3
"""
Build a publication-ready 300-DPI 3-panel Figure 4 composite for JAIC Section 3.1:
  (a) Plant 1  (b) Plant 2  (c) Plant 3

Usage:
  python3 build_figure4.py <plant1_rosette>.jpg 82513.jpg <plant3_closeup>.jpg
"""

import argparse
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image, ImageOps

DEFAULT_INPUTS = [
    "plant1.jpg",  # Panel (a): rosette + primary mature leaf
    "82513.jpg",   # Panel (b): newest leaf shot
    "plant3.jpg",  # Panel (c): tighter close-up leaf shot
]

# Fractional crop boxes (left, top, right, bottom) in [0.0, 1.0]
CROP_BOXES = [
    (0.00, 0.08, 1.00, 0.78),  
    (0.235, 0.42, 0.935, 0.93), 
    (0.035, 0.00, 1.00, 0.74),  
]

LABELS = ["(a) Plant 1", "(b) Plant 2", "(c) Plant 3"]
PANEL_SIZE = (960, 1200)       # Exact 4:5 portrait resolution per panel
MATCH_WHITE_BALANCE = True     # Global linear gain per panel (set False for raw camera pixels)
OUT_STEM = "figure4_pakcoy_leaves_300dpi"


def gentle_a4_white_balance(img: Image.Image, target_luma: float = 228.0) -> Image.Image:
    """Uniform linear white-point normalization sampled from top-margin A4 paper."""
    arr = np.asarray(img, dtype=np.float32)
    h = arr.shape[0]
    top_strip = arr[: max(1, h // 5), :, :]

    # Neutral bright paper pixels (low RGB channel spread)
    spread = top_strip.max(axis=2) - top_strip.min(axis=2)
    luma = top_strip.mean(axis=2)
    mask = (spread < 38.0) & (luma > 120.0)

    if mask.sum() < 100:
        return img

    bg_rgb = np.median(top_strip[mask], axis=0)
    scale = np.clip(target_luma / np.maximum(bg_rgb, 1.0), 0.88, 1.48)
    balanced = np.clip(arr * scale[None, None, :], 0, 255).astype(np.uint8)
    return Image.fromarray(balanced)


def fit_box_to_aspect(
    w: int, h: int, box: tuple[float, float, float, float], target_ratio: float
) -> tuple[int, int, int, int]:
    """
    Adjust crop box to exact target_ratio (width / height) WITHOUT clipping
    left/right leaf edges. Expands upward into white A4 space first when too wide,
    and trims slightly from the bottom when too tall (avoiding bottom-corner clutter).
    """
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    cw, ch = x1 - x0, y1 - y0
    cur_ratio = cw / ch

    if cur_ratio > target_ratio:
        # Box is wider than 3:4 -> expand height upward into clean paper first
        need_h = cw / target_ratio
        extra = need_h - ch
        take_up = min(extra, y0)
        y0 -= take_up
        rem = extra - take_up
        if rem > 0:
            take_down = min(rem, h - y1)
            y1 += take_down
            rem -= take_down
        if rem > 0:
            # Last resort only if full image height is exhausted
            new_w = (y1 - y0) * target_ratio
            trim = (cw - new_w) / 2.0
            x0 += trim
            x1 -= trim
    elif cur_ratio < target_ratio:
        # Box is taller than 3:4 -> trim gently from bottom to keep headroom & hide corners
        need_h = cw / target_ratio
        y1 = y0 + need_h

    return (int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1)))


def prepare_panel(path: Path, crop_box: tuple[float, float, float, float], tag: str) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    w, h = img.size
    target_ratio = PANEL_SIZE[0] / PANEL_SIZE[1]

    px_box = fit_box_to_aspect(w, h, crop_box, target_ratio)
    x0, y0, x1, y1 = px_box
    print(
        f"[{tag}] {path.name} ({w}x{h}) -> "
        f"final frac ({x0/w:.3f}, {y0/h:.3f}, {x1/w:.3f}, {y1/h:.3f})"
    )

    img = img.crop(px_box)
    if MATCH_WHITE_BALANCE:
        img = gentle_a4_white_balance(img)
    return img.resize(PANEL_SIZE, Image.Resampling.LANCZOS)


def build_figure4(image_paths: list[Path], out_dir: Path) -> None:
    panels = [
        prepare_panel(p, box, lbl)
        for p, box, lbl in zip(image_paths, CROP_BOXES, LABELS)
    ]

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "font.size": 9.5,
        "figure.facecolor": "white",
    })

    fig, axes = plt.subplots(1, 3, figsize=(6.5, 2.95), dpi=300)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.11, wspace=0.05)

    for ax, panel, label in zip(axes, panels, LABELS):
        ax.imshow(panel)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#CCCCCC")
            spine.set_linewidth(0.6)
        ax.set_xlabel(label, fontsize=9.5, fontweight="bold", labelpad=5, color="#222222")

    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / f"{OUT_STEM}.png"
    out_pdf = out_dir / f"{OUT_STEM}.pdf"
    fig.savefig(out_png, dpi=300)
    fig.savefig(out_pdf)
    plt.close(fig)
    print(f"[OK] Saved {out_png} (300 DPI)")
    print(f"[OK] Saved {out_pdf}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stitch 3 Pakcoy leaf photos into 300-DPI Figure 4.")
    parser.add_argument("images", nargs="*", help="Paths to Plant 1, Plant 2, and Plant 3 images.")
    parser.add_argument("--out-dir", default=".", help="Output directory (default: current folder).")
    args = parser.parse_args()

    raw_paths = args.images if len(args.images) == 3 else DEFAULT_INPUTS
    paths = [Path(p) for p in raw_paths]
    for p in paths:
        if not p.exists():
            raise FileNotFoundError(f"Image not found: {p}")

    build_figure4(paths, Path(args.out_dir))


if __name__ == "__main__":
    main()