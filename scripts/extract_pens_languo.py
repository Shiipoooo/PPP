"""Extract Languo 90 color chart (Languo_90.png) into JSON and review HTML."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from color_utils import generate_review_html, make_pen_entry, sample_median_rgb

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_IMAGE = ROOT_DIR / "Languo_90.png"
OUTPUT_JSON = ROOT_DIR / "public" / "data" / "pens" / "languo-90.json"
OUTPUT_REVIEW = ROOT_DIR / "review_languo.html"

SET_ID = "languo-90"
SET_NAME = "Languo 90"

# 7 rows of 12 + 1 row of 6 = 90 rectangles (row-major)
LANGUO_CODES: list[list[str]] = [
    ["BG-902", "BG-903", "BG-904", "BG-906", "BG-907", "BG-909", "BG-801", "BG-803", "BG-804", "BG-805", "BG-807", "BG-809"],
    ["BG-701", "BG-702", "BG-704", "BG-705", "BG-707", "BG-709", "BG-501", "BG-502", "BG-503", "BG-505", "BG-506", "BG-508"],
    ["BG-601", "BG-602", "BG-603", "BG-604", "BG-606", "BG-609", "BG-111", "BG-112", "BG-113", "BG-114", "BG-116", "BG-117"],
    ["BG-121", "BG-122", "BG-124", "BG-125", "BG-126", "BG-128", "BG-161", "BG-162", "BG-164", "BG-166", "BG-167", "BG-169"],
    ["BG-132", "BG-133", "BG-135", "BG-136", "BG-137", "BG-139", "BG-171", "BG-173", "BG-175", "BG-176", "BG-177", "BG-178"],
    ["BG-181", "BG-183", "BG-184", "BG-185", "BG-187", "BG-189", "BG-151", "BG-152", "BG-154", "BG-155", "BG-157", "BG-158"],
    ["BG-191", "BG-192", "BG-193", "BG-196", "BG-197", "BG-199", "BG-03", "BG-204", "BG-203", "BG-304", "BG-303", "BG-104"],
    ["BG-02", "BG-202", "BG-102", "BG-201", "BG-301", "BG-101"],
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


def extract_languo(
    image_path: Path = INPUT_IMAGE,
    output_json: Path = OUTPUT_JSON,
    output_review: Path = OUTPUT_REVIEW,
) -> dict:
    """Extract all 90 Languo pens, write JSON and review HTML."""
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img, dtype=np.float64)
    h, w, _ = arr.shape

    # Identify non-white swatch areas (threshold < 245 catches pale colors and BG-111 label text)
    non_white = np.min(arr, axis=2) < 245.0
    row_bands = _find_contiguous_bands(non_white.sum(axis=1) > 100, min_len=30)
    if len(row_bands) != 8:
        raise RuntimeError(
            f"Expected 8 rows in {image_path.name}, found {len(row_bands)}"
        )

    # Full-width rows (0..6) define the 12-column horizontal span
    full_rows_mask = np.zeros_like(non_white)
    for y0, y1 in row_bands[:7]:
        full_rows_mask[y0:y1, :] = non_white[y0:y1, :]

    active_cols = np.where(full_rows_mask.sum(axis=0) > 50)[0]
    x_min = int(active_cols[0])
    x_max = int(active_cols[-1]) + 1
    col_width = (x_max - x_min) / 12.0

    pens: list[dict] = []
    review_entries: list[dict] = []
    seen_ids: dict[str, int] = {}

    for r_idx, (y0, y1) in enumerate(row_bands):
        codes_in_row = LANGUO_CODES[r_idx]
        row_h = y1 - y0
        for c_idx, code in enumerate(codes_in_row):
            x0 = int(round(x_min + c_idx * col_width))
            x1 = int(round(x_min + (c_idx + 1) * col_width))
            cell_w = x1 - x0

            # Sample top and bottom strips, avoiding centered code text and side borders
            sx0 = x0 + int(round(0.15 * cell_w))
            sx1 = x0 + int(round(0.85 * cell_w))
            top_y0 = y0 + int(round(0.12 * row_h))
            top_y1 = y0 + int(round(0.28 * row_h))
            bot_y0 = y0 + int(round(0.72 * row_h))
            bot_y1 = y0 + int(round(0.88 * row_h))

            top_pixels = arr[top_y0:top_y1, sx0:sx1].reshape(-1, 3)
            bot_pixels = arr[bot_y0:bot_y1, sx0:sx1].reshape(-1, 3)
            strip_pixels = np.vstack([top_pixels, bot_pixels])

            sampled_rgb = sample_median_rgb(strip_pixels, trim_fraction=0.15)

            base_id = f"{SET_ID}:{code.replace(' ', '')}"
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pen_id = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pen_id = base_id

            pen = make_pen_entry(SET_ID, code, sampled_rgb, tags=[], pen_id=pen_id)
            pens.append(pen)

            crop_box = (max(0, x0 - 2), max(0, y0 - 2), min(w, x1 + 2), min(h, y1 + 2))
            review_entries.append(
                {
                    **pen,
                    "crop_image": img.crop(crop_box),
                    "note": f"R{r_idx + 1} C{c_idx + 1}",
                }
            )

    assert len(pens) == 90, f"Expected 90 pens, got {len(pens)}"
    assert len({p["id"] for p in pens}) == 90, "Duplicate pen IDs detected!"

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
        subtitle=f"Quelle: {image_path.name} | Obere & untere Randstreifen-Sampling (7×12 + 1×6)",
    )
    return payload


if __name__ == "__main__":
    result = extract_languo()
    print(f"Languo: {len(result['pens'])} pens -> {OUTPUT_JSON.relative_to(ROOT_DIR)}")
