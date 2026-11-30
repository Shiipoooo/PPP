"""Extract Funnastic 24 skin-tone color chart (funnastic_24.png) into JSON and review HTML."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from color_utils import generate_review_html, make_pen_entry, sample_median_rgb

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_IMAGE = ROOT_DIR / "funnastic_24.png"
OUTPUT_JSON = ROOT_DIR / "public" / "data" / "pens" / "funnastic-24.json"
OUTPUT_REVIEW = ROOT_DIR / "review_funnastic.html"

SET_ID = "funnastic-24"
SET_NAME = "Funnastic 24 (Hauttöne)"

# 6 rows of 4 solid color rectangles (row-major)
FUNNASTIC_CODES: list[list[str]] = [
    ["626", "683", "724", "718"],
    ["719", "701", "703", "720"],
    ["656", "684", "618", "672"],
    ["717", "654", "644", "639"],
    ["721", "723", "624", "658"],
    ["716", "625", "704", "667"],
]


def _find_contiguous_bands(active: np.ndarray, min_len: int = 20) -> list[tuple[int, int]]:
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


def extract_funnastic(
    image_path: Path = INPUT_IMAGE,
    output_json: Path = OUTPUT_JSON,
    output_review: Path = OUTPUT_REVIEW,
) -> dict:
    """Extract all 24 Funnastic pens, write JSON and review HTML."""
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img, dtype=np.float64)
    h, w, _ = arr.shape

    # Threshold < 248 catches pale colors like 626 (rich white/yellow) and 724 (light beige).
    # Requiring >= 40% non-white pixels across row width cleanly ignores text captions below swatches.
    non_white = np.min(arr, axis=2) < 248.0
    row_bands = _find_contiguous_bands(non_white.mean(axis=1) > 0.40, min_len=30)
    if len(row_bands) != 6:
        raise RuntimeError(
            f"Expected 6 swatch rows in {image_path.name}, found {len(row_bands)}: {row_bands}"
        )

    swatch_rows_mask = np.zeros_like(non_white)
    for y0, y1 in row_bands:
        swatch_rows_mask[y0:y1, :] = non_white[y0:y1, :]

    col_bands = _find_contiguous_bands(
        swatch_rows_mask.sum(axis=0) > 0.50 * sum(y1 - y0 for y0, y1 in row_bands),
        min_len=30,
    )
    if len(col_bands) != 4:
        raise RuntimeError(
            f"Expected 4 swatch columns in {image_path.name}, found {len(col_bands)}: {col_bands}"
        )

    pens: list[dict] = []
    review_entries: list[dict] = []
    seen_ids: dict[str, int] = {}

    for r_idx, (y0, y1) in enumerate(row_bands):
        codes_in_row = FUNNASTIC_CODES[r_idx]
        rect_h = y1 - y0
        for c_idx, code in enumerate(codes_in_row):
            x0, x1 = col_bands[c_idx]
            rect_w = x1 - x0

            # Sample inner 60% rectangle (20% margin on all sides)
            sx0 = x0 + int(round(0.20 * rect_w))
            sx1 = x0 + int(round(0.80 * rect_w))
            sy0 = y0 + int(round(0.20 * rect_h))
            sy1 = y0 + int(round(0.80 * rect_h))

            pixels = arr[sy0:sy1, sx0:sx1].reshape(-1, 3)
            sampled_rgb = sample_median_rgb(pixels, trim_fraction=0.15)

            base_id = f"{SET_ID}:{code.replace(' ', '')}"
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pen_id = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pen_id = base_id

            pen = make_pen_entry(SET_ID, code, sampled_rgb, tags=[], pen_id=pen_id)
            pens.append(pen)

            crop_box = (max(0, x0 - 4), max(0, y0 - 4), min(w, x1 + 4), min(h, y1 + 4))
            review_entries.append(
                {
                    **pen,
                    "crop_image": img.crop(crop_box),
                    "note": f"R{r_idx + 1} C{c_idx + 1}",
                }
            )

    assert len(pens) == 24, f"Expected 24 pens, got {len(pens)}"
    assert len({p["id"] for p in pens}) == 24, "Duplicate pen IDs detected!"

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
        subtitle=f"Quelle: {image_path.name} | 6×4 Rechteck-Raster (inneres 60%-Median-Sampling)",
    )
    return payload


if __name__ == "__main__":
    result = extract_funnastic()
    print(f"Funnastic: {len(result['pens'])} pens -> {OUTPUT_JSON.relative_to(ROOT_DIR)}")
