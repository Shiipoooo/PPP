"""Extract Ohuhu 120 hand-swatched chart (Ohuhu_120.png) with upper-right diagonal sampling and paper white-point calibration."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from color_utils import (
    generate_review_html,
    make_pen_entry,
    normalize_white_point,
    sample_median_rgb,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_IMAGE = ROOT_DIR / "Ohuhu_120.png"
OUTPUT_JSON = ROOT_DIR / "public" / "data" / "pens" / "ohuhu-120.json"
OUTPUT_REVIEW = ROOT_DIR / "review_ohuhu.html"

SET_ID = "ohuhu-120"
SET_NAME = "Ohuhu 120 (Acryl)"

# 12 rows x 10 columns (row-major), excluding circled P symbol
OHUHU_CODES: list[list[str]] = [
    ["R23", "RV23", "RV25", "RV45", "RV05", "R07", "R68", "RV57", "R312", "R313"],
    ["YR13", "YR16", "YR07", "BR54", "YR66", "YR67", "YR36", "YR511", "YR49", "YR011"],
    ["YG00", "Y61", "Y31", "Y63", "Y54", "Y24", "BR84", "BR810", "Y711", "YGY411"],
    ["G30", "YG86", "YG77", "YG56", "YG65", "YG03", "YG17", "G013", "YG311", "YG513"],
    ["G55", "BG05", "BG29", "BG69", "BG515", "G29", "G410", "BG213", "G516", "G327"],
    ["BG45", "BG93", "BG65", "BG97", "B38", "B58", "BG913", "B416", "BGY315", "BGY319"],
    ["BV14", "BV17", "BV27", "BV311", "B99", "BV114", "B914", "BV118", "B919", "BV518"],
    ["V03", "V19", "RV09", "RV513", "RV59", "RV210", "RV011", "RV013", "R017", "V014"],
    ["BR61", "BR62", "BR66", "BR67", "BR06", "BR613", "BR013", "RG611", "R117", "RV016"],
    ["YGY31", "YGY43", "BR11", "BR38", "BR210", "BR312", "BR413", "BR019", "BR316", "BR222"],
    ["YGY01", "BR74", "YGY03", "GG06", "YGY712", "BGY211", "GG617", "GG411", "CG015", "BV127"],
    ["101", "CG03", "BGY11", "BGY08", "CG010", "CG121", "120", "N06", "N01", "N04"],
]


def _find_contiguous_bands(active: np.ndarray, min_len: int) -> list[tuple[int, int]]:
    bands: list[tuple[int, int]] = []
    in_band = False
    start = 0
    for idx, val in enumerate(active):
        if val and not in_band:
            start = idx
            in_band = True
        elif not val and in_band:
            if idx - start >= min_len:
                bands.append((start, idx))
            in_band = False
    if in_band and len(active) - start >= min_len:
        bands.append((start, len(active)))
    return bands


def extract_ohuhu(
    image_path: Path = INPUT_IMAGE,
    output_json: Path = OUTPUT_JSON,
    output_review: Path = OUTPUT_REVIEW,
) -> dict:
    """Extract all 120 Ohuhu pens, applying upper-right mask sampling and paper white-point calibration."""
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img, dtype=np.float64)
    h, w, _ = arr.shape

    # Grayscale for circle boundary detection (ignores light paper variations and text below circles)
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    dark = gray < 120.0

    # min_len=50 filters out the ~15px tall code text lines beneath each circle
    row_bands = _find_contiguous_bands(dark.sum(axis=1) > 40, min_len=50)
    if len(row_bands) != 12:
        raise RuntimeError(
            f"Expected 12 circle rows in {image_path.name}, found {len(row_bands)}"
        )

    circles_only_mask = np.zeros_like(dark)
    for y0, y1 in row_bands:
        circles_only_mask[y0:y1, :] = dark[y0:y1, :]

    col_bands = _find_contiguous_bands(circles_only_mask.sum(axis=0) > 40, min_len=50)
    if len(col_bands) != 10:
        raise RuntimeError(
            f"Expected 10 circle columns in {image_path.name}, found {len(col_bands)}"
        )

    # First pass: determine exact circle centers and radii per cell
    centers: list[list[tuple[float, float, float]]] = []
    dark_refine = gray < 140.0
    for y0, y1 in row_bands:
        row_centers: list[tuple[float, float, float]] = []
        for x0, x1 in col_bands:
            cell_dark = dark_refine[y0:y1, x0:x1]
            ys, xs = np.nonzero(cell_dark)
            if len(ys) > 50:
                min_y, max_y = float(ys.min()), float(ys.max())
                min_x, max_x = float(xs.min()), float(xs.max())
                cy = y0 + 0.5 * (min_y + max_y)
                cx = x0 + 0.5 * (min_x + max_x)
                r = 0.25 * ((max_y - min_y) + (max_x - min_x))
            else:
                cy = 0.5 * (y0 + y1)
                cx = 0.5 * (x0 + x1)
                r = 0.25 * ((y1 - y0) + (x1 - x0))
            row_centers.append((cx, cy, r))
        centers.append(row_centers)

    median_radius = float(np.median([r for row in centers for (_, _, r) in row]))

    # Measure paper white from 14x14 patches between adjacent columns at circle center height
    paper_patches: list[np.ndarray] = []
    half_patch = 7
    for r_idx in range(12):
        for c_idx in range(9):
            cx1, cy1, _ = centers[r_idx][c_idx]
            cx2, cy2, _ = centers[r_idx][c_idx + 1]
            mx = int(round(0.5 * (cx1 + cx2)))
            my = int(round(0.5 * (cy1 + cy2)))
            patch = arr[
                max(0, my - half_patch) : min(h, my + half_patch),
                max(0, mx - half_patch) : min(w, mx + half_patch),
            ].reshape(-1, 3)
            paper_patches.append(patch)

    paper_pixels = np.vstack(paper_patches)
    paper_white = sample_median_rgb(paper_pixels, trim_fraction=0.20)
    print(
        f"Ohuhu measured paper white: RGB({paper_white[0]:.1f}, {paper_white[1]:.1f}, {paper_white[2]:.1f})"
    )

    # Second pass: sample upper-right half of each circle and normalize against paper_white
    pens: list[dict] = []
    review_entries: list[dict] = []
    seen_ids: dict[str, int] = {}
    sqrt2 = math.sqrt(2.0)

    yy, xx = np.ogrid[:h, :w]

    for r_idx in range(12):
        for c_idx in range(10):
            code = OHUHU_CODES[r_idx][c_idx]
            cx, cy, r = centers[r_idx][c_idx]
            r_eff = median_radius if abs(r - median_radius) > 0.15 * median_radius else r

            dx = xx - cx
            dy = yy - cy
            dist = np.sqrt(dx * dx + dy * dy)
            # Diagonal runs top-left to bottom-right (dx - dy = 0).
            # Upper-right colored sector has (dx - dy) / sqrt(2) > 0.
            diag_offset = (dx - dy) / sqrt2
            sample_mask = (dist <= 0.78 * r_eff) & (diag_offset >= 0.22 * r_eff)

            raw_pixels = arr[sample_mask]
            raw_rgb = sample_median_rgb(raw_pixels, trim_fraction=0.20)
            cal_rgb = normalize_white_point(raw_rgb, paper_white, target_white=255.0)

            base_id = f"{SET_ID}:{code.replace(' ', '')}"
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pen_id = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pen_id = base_id

            pen = make_pen_entry(SET_ID, code, cal_rgb, tags=[], pen_id=pen_id)
            pens.append(pen)

            pad = 6
            crop_box = (
                max(0, int(round(cx - r_eff - pad))),
                max(0, int(round(cy - r_eff - pad))),
                min(w, int(round(cx + r_eff + pad))),
                min(h, int(round(cy + r_eff + pad))),
            )
            review_entries.append(
                {
                    **pen,
                    "crop_image": img.crop(crop_box),
                    "note": (
                        f"R{r_idx + 1} C{c_idx + 1} | "
                        f"raw({int(round(raw_rgb[0]))},{int(round(raw_rgb[1]))},{int(round(raw_rgb[2]))})"
                    ),
                }
            )

    assert len(pens) == 120, f"Expected 120 pens, got {len(pens)}"
    assert len({p["id"] for p in pens}) == 120, "Duplicate pen IDs detected!"

    payload = {
        "id": SET_ID,
        "name": SET_NAME,
        "pens": pens,
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    generate_review_html(
        output_review,
        title=f"{SET_NAME} – Extraktions-Review ({len(pens)} Stifte)",
        entries=review_entries,
        subtitle=(
            f"Quelle: {image_path.name} | Obere rechte Kreishälfte + Papier-Weißabgleich "
            f"(Papierweiß RGB {paper_white[0]:.1f}, {paper_white[1]:.1f}, {paper_white[2]:.1f})"
        ),
    )
    return payload


if __name__ == "__main__":
    result = extract_ohuhu()
    print(f"Ohuhu: {len(result['pens'])} pens -> {OUTPUT_JSON.relative_to(ROOT_DIR)}")
