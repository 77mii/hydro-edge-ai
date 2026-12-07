#!/usr/bin/env python3
"""
Stitch climatetree_cm.png and nutrienttree_cm.png side-by-side into a
publication-ready 300-DPI Figure 6 composite for JAIC Section 3.2.

Usage:
  python3 build_figure6.py
  python3 build_figure6.py path/to/climatetree_cm.png path/to/nutrienttree_cm.png --out-dir results
"""

import argparse
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image

DEFAULT_CLIMATE = "climatetree_cm.png"
DEFAULT_NUTRIENT = "nutrienttree_cm.png"
LABELS = ["(a)", "(b)"]  # Change to ["(a) ClimateTree", "(b) NutrientTree"] if preferred
OUT_STEM = "figure6_confusion_matrices_300dpi"
FIG_WIDTH_IN = 6.5       # 16.51 cm (exact JAIC A4 two-column width)
PAD_PX = 14              # Small white margin preserved after auto-trimming


def load_rgb_white_bg(path: Path) -> Image.Image:
    """Open image and flatten any alpha transparency onto solid white."""
    raw = Image.open(path)
    if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
        rgba = raw.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg.convert("RGB")
    return raw.convert("RGB")


def trim_white(img: Image.Image, pad: int = PAD_PX, threshold: int = 248) -> Image.Image:
    """Crop excess near-white border around a matplotlib plot."""
    arr = np.asarray(img, dtype=np.uint8)
    mask = np.any(arr < threshold, axis=2)
    if not mask.any():
        return img
    ys, xs = np.where(mask)
    h, w = arr.shape[:2]
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(w, int(xs.max()) + pad + 1)
    y1 = min(h, int(ys.max()) + pad + 1)
    return img.crop((x0, y0, x1, y1))


def build_figure6(clim_path: Path, nutr_path: Path, out_dir: Path) -> None:
    clim = trim_white(load_rgb_white_bg(clim_path))
    nutr = trim_white(load_rgb_white_bg(nutr_path))

    # Exact layout geometry so both panels share identical rendered height & zero distortion
    left_in, right_in, top_in, bottom_in, gap_in = 0.08, 0.08, 0.08, 0.34, 0.28
    r1 = clim.width / clim.height
    r2 = nutr.width / nutr.height
    img_h = (FIG_WIDTH_IN - left_in - right_in - gap_in) / (r1 + r2)
    w1_in = img_h * r1
    w2_in = img_h * r2
    fig_h = img_h + top_in + bottom_in

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "figure.facecolor": "white",
    })

    fig = plt.figure(figsize=(FIG_WIDTH_IN, fig_h), dpi=300, facecolor="white")
    ax1 = fig.add_axes([left_in / FIG_WIDTH_IN, bottom_in / fig_h, w1_in / FIG_WIDTH_IN, img_h / fig_h])
    ax2 = fig.add_axes([(left_in + w1_in + gap_in) / FIG_WIDTH_IN, bottom_in / fig_h, w2_in / FIG_WIDTH_IN, img_h / fig_h])

    for ax, panel, label in zip((ax1, ax2), (clim, nutr), LABELS):
        ax.imshow(panel, interpolation="lanczos")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_xlabel(label, fontsize=9.5, fontweight="bold", labelpad=6, color="#222222")

    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / f"{OUT_STEM}.png"
    out_pdf = out_dir / f"{OUT_STEM.replace('_300dpi', '')}.pdf"
    fig.savefig(out_png, dpi=300)
    fig.savefig(out_pdf)
    plt.close(fig)
    print(f"[OK] Saved {out_png} (300 DPI)")
    print(f"[OK] Saved {out_pdf}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stitch Figure 6 confusion matrices side-by-side.")
    parser.add_argument("images", nargs="*", help="Paths to climatetree_cm.png and nutrienttree_cm.png.")
    parser.add_argument("--out-dir", default=".", help="Output directory (default: current folder).")
    args = parser.parse_args()

    if len(args.images) == 2:
        clim_path, nutr_path = Path(args.images[0]), Path(args.images[1])
    elif len(args.images) == 0:
        clim_path, nutr_path = Path(DEFAULT_CLIMATE), Path(DEFAULT_NUTRIENT)
    else:
        raise ValueError("Provide either 0 arguments (uses defaults) or exactly 2 image paths.")

    for p in (clim_path, nutr_path):
        if not p.exists():
            raise FileNotFoundError(f"Image not found: {p}")

    build_figure6(clim_path, nutr_path, Path(args.out_dir))


if __name__ == "__main__":
    main()