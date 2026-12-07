#!/usr/bin/env python3
"""
Stitch the 3 Laravel 11 RBAC dashboard screenshots into a publication-ready
Figure 8 composite for JAIC Section 3.4:
  (a) Administrator Control Center
  (b) Agronomist Threshold, Schedule & Override Console
  (c) Operator Physical Logistics Kanban & Maintenance

Layouts:
  mosaic (default) : (a) top-left, (c) bottom-left, (b) full-height right
                     (best print readability & compact ~5.6 in height, zero cropping)
  stack            : 3x1 vertical stack fitted to single-page width
  row              : 1x3 horizontal strip (compact height, smaller text)

Usage:
  python3 build_figure8.py
  python3 build_figure8.py --layout mosaic --dpi 450
  python3 build_figure8.py admin.png agronomist.png operator.png --out-dir results
"""

import argparse
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image

DEFAULT_PATTERNS = [
    ("*Administrator*.png", "Screenshot 2026-11-29 at 14-46-57 Administrator Control Center — Hydro-Edge-AI.png"),
    ("*Agronomist*.png",    "Screenshot 2026-11-29 at 14-46-46 Agronomist Console — Hydro-Edge-AI.png"),
    ("*Operator*.png",      "Screenshot 2026-11-29 at 14-47-47 Operator Logistics Kanban — Hydro-Edge-AI.png"),
]

LABELS = [
    "(a) Administrator Control Center",
    "(b) Agronomist Threshold, Schedule & Override Console",
    "(c) Operator Physical Logistics Kanban",
]

FIG_WIDTH_IN = 6.50  # 16.51 cm (exact JAIC A4 two-column width)
OUT_STEM = "figure8_rbac_dashboards"


def load_rgb_white_bg(path: Path) -> Image.Image:
    """Open image and flatten any transparency onto pure white."""
    raw = Image.open(path)
    if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
        rgba = raw.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg.convert("RGB")
    return raw.convert("RGB")


def trim_dashboard_gutters(
    img: Image.Image, pad_x: int = 26, pad_bottom: int = 26, diff_thresh: int = 10
) -> Image.Image:
    """
    Trim blank left/right side gutters and empty bottom background while
    preserving the top navbar and ignoring full-width 1px horizontal divider lines.
    """
    arr = np.asarray(img, dtype=np.int16)
    h, w = arr.shape[:2]

    # Compare every pixel against its own row's outer-left margin color
    left_edge = np.median(arr[:, : max(1, min(4, w)), :], axis=1, keepdims=True)
    diff = np.max(np.abs(arr - left_edge), axis=2)
    fg = diff > diff_thresh
    if not fg.any():
        return img

    xs = np.where(fg.any(axis=0))[0]
    ys = np.where(fg.any(axis=1))[0]

    x0 = max(0, int(xs.min()) - pad_x)
    x1 = min(w, int(xs.max()) + pad_x + 1)
    y0 = 0  # Keep full top navigation bar intact
    y1 = min(h, int(ys.max()) + pad_bottom + 1)
    return img.crop((x0, y0, x1, y1))


def resolve_inputs(cli_images: list[str]) -> list[Path]:
    if len(cli_images) == 3:
        paths = [Path(p) for p in cli_images]
    elif len(cli_images) == 0:
        cwd = Path(".")
        paths = []
        for pattern, exact_name in DEFAULT_PATTERNS:
            exact = cwd / exact_name
            if exact.exists():
                paths.append(exact)
                continue
            matches = sorted(cwd.glob(pattern))
            if not matches:
                raise FileNotFoundError(f"Could not find screenshot matching '{pattern}' in {cwd.resolve()}")
            paths.append(matches[-1])
    else:
        raise ValueError("Provide either 0 arguments (auto-detect) or exactly 3 paths: admin agronomist operator.")

    for p in paths:
        if not p.exists():
            raise FileNotFoundError(f"Image not found: {p}")
    return paths


def style_ax(ax: plt.Axes, img: Image.Image, label: str, font_size: float = 8.2) -> None:
    ax.imshow(img, interpolation="lanczos")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor("#CBD5E1")
        spine.set_linewidth(0.65)
    ax.set_xlabel(label, fontsize=font_size, fontweight="bold", labelpad=4, color="#1E293B")


def build_mosaic(admin: Image.Image, agro: Image.Image, oper: Image.Image) -> plt.Figure:
    ra = admin.height / admin.width
    rb = agro.height / agro.width
    rc = oper.height / oper.width

    margin_x = 0.05
    h_gap = 0.16
    top_in = 0.05
    bottom_in = 0.28
    mid_v = 0.34  # Label below (a) + vertical breathing room above (c)

    usable_w = FIG_WIDTH_IN - 2 * margin_x - h_gap
    # Match left stack height (a + mid_v + c) to right full-height panel (b)
    w_left = (usable_w * rb - mid_v) / (ra + rb + rc)
    w_left = float(np.clip(w_left, usable_w * 0.40, usable_w * 0.56))
    w_right = usable_w - w_left

    ha = w_left * ra
    hc = w_left * rc
    hb = w_right * rb

    left_total = ha + mid_v + hc
    content_h = max(left_total, hb)
    fig_h = top_in + content_h + bottom_in

    y_left_base = bottom_in + (content_h - left_total) / 2.0
    y_right_base = bottom_in + (content_h - hb) / 2.0

    fig = plt.figure(figsize=(FIG_WIDTH_IN, fig_h), facecolor="white")
    ax_a = fig.add_axes([margin_x / FIG_WIDTH_IN, (y_left_base + hc + mid_v) / fig_h, w_left / FIG_WIDTH_IN, ha / fig_h])
    ax_c = fig.add_axes([margin_x / FIG_WIDTH_IN, y_left_base / fig_h, w_left / FIG_WIDTH_IN, hc / fig_h])
    ax_b = fig.add_axes([(margin_x + w_left + h_gap) / FIG_WIDTH_IN, y_right_base / fig_h, w_right / FIG_WIDTH_IN, hb / fig_h])

    style_ax(ax_a, admin, LABELS[0], font_size=8.0)
    style_ax(ax_b, agro,  LABELS[1], font_size=8.0)
    style_ax(ax_c, oper,  LABELS[2], font_size=8.0)
    print(f"[INFO] Mosaic panel widths: Admin/Operator={w_left:.2f} in, Agronomist={w_right:.2f} in | Total size={FIG_WIDTH_IN:.2f}x{fig_h:.2f} in")
    return fig


def build_stack(admin: Image.Image, agro: Image.Image, oper: Image.Image, max_h_in: float = 9.0) -> plt.Figure:
    panels = [admin, agro, oper]
    ratios = [p.height / p.width for p in panels]
    top_in, bottom_in, mid_v = 0.05, 0.28, 0.34
    avail_h = max_h_in - top_in - bottom_in - 2 * mid_v
    panel_w = min(FIG_WIDTH_IN - 0.10, avail_h / sum(ratios))
    heights = [panel_w * r for r in ratios]
    fig_h = top_in + sum(heights) + 2 * mid_v + bottom_in
    x0 = (FIG_WIDTH_IN - panel_w) / 2.0

    fig = plt.figure(figsize=(FIG_WIDTH_IN, fig_h), facecolor="white")
    cursor_y = bottom_in
    for panel, h_in, lbl in zip(reversed(panels), reversed(heights), reversed(LABELS)):
        ax = fig.add_axes([x0 / FIG_WIDTH_IN, cursor_y / fig_h, panel_w / FIG_WIDTH_IN, h_in / fig_h])
        style_ax(ax, panel, lbl, font_size=8.2)
        cursor_y += h_in + mid_v
    print(f"[INFO] Stack panel width: {panel_w:.2f} in | Total size={FIG_WIDTH_IN:.2f}x{fig_h:.2f} in")
    return fig


def build_row(admin: Image.Image, agro: Image.Image, oper: Image.Image) -> plt.Figure:
    panels = [admin, agro, oper]
    margin_x, h_gap, top_in, bottom_in = 0.04, 0.10, 0.05, 0.28
    usable_w = FIG_WIDTH_IN - 2 * margin_x - 2 * h_gap
    inv_ratios = [p.width / p.height for p in panels]
    img_h = usable_w / sum(inv_ratios)
    widths = [img_h * ir for ir in inv_ratios]
    fig_h = top_in + img_h + bottom_in

    short_labels = ["(a) Administrator", "(b) Agronomist", "(c) Operator"]
    fig = plt.figure(figsize=(FIG_WIDTH_IN, fig_h), facecolor="white")
    cursor_x = margin_x
    for panel, w_in, lbl in zip(panels, widths, short_labels):
        ax = fig.add_axes([cursor_x / FIG_WIDTH_IN, bottom_in / fig_h, w_in / FIG_WIDTH_IN, img_h / fig_h])
        style_ax(ax, panel, lbl, font_size=7.8)
        cursor_x += w_in + h_gap
    print(f"[INFO] Row panel height: {img_h:.2f} in | Total size={FIG_WIDTH_IN:.2f}x{fig_h:.2f} in")
    return fig


def main() -> None:
    parser = argparse.ArgumentParser(description="Stitch 3 Laravel RBAC screenshots into Figure 8.")
    parser.add_argument("images", nargs="*", help="Optional exact paths: admin.png agronomist.png operator.png")
    parser.add_argument("--layout", choices=("mosaic", "stack", "row"), default="mosaic", help="Composite layout (default: mosaic).")
    parser.add_argument("--dpi", type=int, default=300, help="Output PNG DPI (use 450 for extra-sharp UI text).")
    parser.add_argument("--no-trim", action="store_true", help="Disable automatic blank side/bottom gutter trimming.")
    parser.add_argument("--agronomist-keep", type=float, default=1.0, help="Optional top height fraction of Agronomist panel to keep (e.g., 0.80).")
    parser.add_argument("--out-dir", default=".", help="Output directory.")
    args = parser.parse_args()

    paths = resolve_inputs(args.images)
    imgs = []
    for p, tag in zip(paths, ("Admin", "Agronomist", "Operator")):
        im = load_rgb_white_bg(p)
        orig_sz = im.size
        if not args.no_trim:
            im = trim_dashboard_gutters(im)
        print(f"[{tag}] {p.name}: {orig_sz[0]}x{orig_sz[1]} -> {im.size[0]}x{im.size[1]}")
        imgs.append(im)

    admin, agro, oper = imgs
    if 0.45 <= args.agronomist_keep < 1.0:
        agro = agro.crop((0, 0, agro.width, int(agro.height * args.agronomist_keep)))
        print(f"[Agronomist] Trimmed bottom to {args.agronomist_keep:.2f} -> {agro.size[0]}x{agro.size[1]}")

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "figure.facecolor": "white",
    })

    if args.layout == "mosaic":
        fig = build_mosaic(admin, agro, oper)
    elif args.layout == "stack":
        fig = build_stack(admin, agro, oper)
    else:
        fig = build_row(admin, agro, oper)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / f"{OUT_STEM}_{args.dpi}dpi.png"
    out_pdf = out_dir / f"{OUT_STEM}.pdf"
    fig.savefig(out_png, dpi=args.dpi)
    fig.savefig(out_pdf)
    plt.close(fig)
    print(f"[OK] Saved {out_png}")
    print(f"[OK] Saved {out_pdf}")


if __name__ == "__main__":
    main()