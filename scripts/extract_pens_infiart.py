"""Extract Infiart 240 color chart (Infiart_240.png) into JSON and review HTML."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from color_utils import generate_review_html, make_pen_entry, sample_median_rgb

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_IMAGE = ROOT_DIR / "Infiart_240.png"
OUTPUT_JSON = ROOT_DIR / "public" / "data" / "pens" / "infiart-240.json"
OUTPUT_REVIEW = ROOT_DIR / "review_infiart.html"

SET_ID = "infiart-240"
SET_NAME = "Infiart 240"

# 16 rows x 15 columns (row-major) matching Infiart_240.png
INFIART_CODES: list[list[str]] = [
    ["R 389", "FP 04", "R 409", "Oa 513", "GY 209", "F 02", "G 478", "BG 254", "B 408", "P 436", "P 164", "Y 520", "Na 17", "W 01", "B 153"],
    ["R 264", "Ra 489", "R 207", "O 226", "GY 307", "G 448", "G 176", "BG 165", "B 409", "P 445", "R 546", "O 242", "Y 333", "Y 332", "B 1111"],
    ["R 179", "R 544", "R 121", "O 216", "Y 105", "FP 01", "G 4109", "BG 148", "B 224", "P 348", "Ra 564", "O 305", "Y 160", "Y 169", "P 497"],
    ["R 166", "R 508", "O 323", "O 116", "GYa 411", "GY 213", "BG 5109", "B 425", "B 209", "P 345", "R 344", "Y 405", "O 169", "N 52", "S 119"],
    ["O 538", "Ra 524", "R 108", "Y 415", "GY 409", "G 511", "BG 562", "B 364", "B 222", "P 224", "P 145", "Y 524", "O 186", "B 359", "M 01"],
    ["R 129", "R 525", "O 405", "Y 316", "GY 310", "G 326", "G 425", "B 578", "B 261", "P 207", "P 124", "Y 508", "O 363", "BG 398", "M 02"],
    ["O 548", "R 425", "R 146", "Y 311", "GY 425", "G 328", "BG 446", "B 379", "P 588", "P 223", "P 108", "O 224", "O 479", "P 520", "M 03"],
    ["O 415", "F 06", "O 311", "Ya 213", "GY 224", "G 227", "BG 144", "B 149", "P 548", "P 244", "Y 320", "Y 562", "O 490", "B 105", "M 04"],
    ["R 127", "FP 05", "O 510", "Y 209", "G 545", "G 212", "BG 322", "B 166", "P 455", "P 245", "O 105", "Y 543", "O 1108", "B 244", "M 05"],
    ["O 513", "F 12", "O 411", "Y 208", "GY 362", "G 250", "BG 307", "F 01", "P 471", "F 08", "Y 406", "Y 408", "Y 488", "P 460", "M 06"],
    ["F 05", "Ra 425", "O 308", "Y 109", "GY 578", "G 155", "G 323", "B 126", "P 366", "P 264", "Y 146", "Y 422", "O 388", "P 443", "M 07"],
    ["FP 03", "R 448", "O 522", "F 03", "GY 376", "G 148", "G 108", "B 123", "B 483", "P 270", "Y 442", "Y 123", "O 399", "B 242", "M 08"],
    ["R 209", "F 07", "FP 02", "Y 115", "GY 188", "GB 548", "BG 262", "P 525", "P 489", "P 290", "Y 505", "O 376", "O 299", "BG 342", "M 09"],
    ["R 107", "R 426", "F 04", "GY 510", "GY 107", "G 378", "BG 344", "B 125", "P 579", "Pa 164", "Y 443", "O 587", "O 4109", "GY 504", "M 10"],
    ["R 407", "R 548", "O 111", "GY 411", "G 508", "G 183", "BG 445", "B 124", "P 4100", "P 179", "Y 507", "Y 579", "O 5115", "GY 153", "M 11"],
    ["R 309", "R 327", "Oa 415", "GY 524", "G 325", "BG 390", "BG 425", "P 509", "P 5115", "P 380", "Y 534", "O 289", "O 1115", "GY 404", "M 12"],
]


def _find_contiguous_bands(active: np.ndarray, min_len: int = 12) -> list[tuple[int, int]]:
    """Find [start, end) index intervals where boolean 1D mask is True."""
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


def _tags_for_code(code: str) -> list[str]:
    prefix = code.split()[0]
    if prefix == "M":
        return ["metallic"]
    if prefix in {"F", "FP"}:
        return ["neon"]
    return []


def extract_infiart(
    image_path: Path = INPUT_IMAGE,
    output_json: Path = OUTPUT_JSON,
    output_review: Path = OUTPUT_REVIEW,
) -> dict:
    """Extract all 240 Infiart pens, write JSON and review HTML."""
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img, dtype=np.float64)
    h, w, _ = arr.shape

    # Locate circles by finding pixels darker than the off-white background
    # Note: W 01 has a subtle light-gray outline/shadow and dark text in the middle.
    non_bg = np.max(255.0 - arr, axis=2) > 15.0
    row_bands = _find_contiguous_bands(non_bg.sum(axis=1) > 40, min_len=20)
    col_bands = _find_contiguous_bands(non_bg.sum(axis=0) > 40, min_len=20)

    if len(row_bands) != 16 or len(col_bands) != 15:
        raise RuntimeError(
            f"Expected 16x15 circle grid in {image_path.name}, "
            f"found {len(row_bands)} rows x {len(col_bands)} cols"
        )

    radii = [
        0.5 * ((y1 - y0) + (x1 - x0)) * 0.5
        for (y0, y1) in row_bands
        for (x0, x1) in col_bands
    ]
    radius = float(np.median(radii))

    pens: list[dict] = []
    review_entries: list[dict] = []
    seen_ids: dict[str, int] = {}

    yy, xx = np.ogrid[:h, :w]

    for r_idx, (y0, y1) in enumerate(row_bands):
        for c_idx, (x0, x1) in enumerate(col_bands):
            code = INFIART_CODES[r_idx][c_idx]
            # Refine center within cell bounding box when possible
            cell_mask = non_bg[y0:y1, x0:x1]
            ys, xs = np.nonzero(cell_mask)
            if len(ys) > 20 and code != "W 01":
                cy = y0 + 0.5 * (float(ys.min()) + float(ys.max()))
                cx = x0 + 0.5 * (float(xs.min()) + float(xs.max()))
            else:
                cy = 0.5 * (y0 + y1)
                cx = 0.5 * (x0 + x1)

            dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
            ring_mask = (dist >= 0.68 * radius) & (dist <= 0.88 * radius)
            ring_pixels = arr[ring_mask]
            sampled_rgb = sample_median_rgb(ring_pixels, trim_fraction=0.25)

            base_id = f"{SET_ID}:{code.replace(' ', '')}"
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pen_id = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pen_id = base_id

            tags = _tags_for_code(code)
            pen = make_pen_entry(SET_ID, code, sampled_rgb, tags=tags, pen_id=pen_id)
            pens.append(pen)

            pad = 4
            crop_box = (
                max(0, int(round(cx - radius - pad))),
                max(0, int(round(cy - radius - pad))),
                min(w, int(round(cx + radius + pad))),
                min(h, int(round(cy + radius + pad))),
            )
            review_entries.append(
                {
                    **pen,
                    "crop_image": img.crop(crop_box),
                    "note": f"R{r_idx + 1} C{c_idx + 1}",
                }
            )

    assert len(pens) == 240, f"Expected 240 pens, got {len(pens)}"
    assert len({p["id"] for p in pens}) == 240, "Duplicate pen IDs detected!"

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
        subtitle=f"Quelle: {image_path.name} | Äußeres Ring-Sampling (0.68R–0.88R, R≈{radius:.1f}px)",
    )
    return payload


if __name__ == "__main__":
    result = extract_infiart()
    print(f"Infiart: {len(result['pens'])} pens -> {OUTPUT_JSON.relative_to(ROOT_DIR)}")
