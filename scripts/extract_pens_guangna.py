"""Extract Guangna 288 color chart (Guangna_288.jpg) into JSON and review HTML."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from color_utils import generate_review_html, make_pen_entry, sample_median_rgb

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_IMAGE = ROOT_DIR / "Guangna_288.jpg"
OUTPUT_JSON = ROOT_DIR / "public" / "data" / "pens" / "guangna-288.json"
OUTPUT_REVIEW = ROOT_DIR / "review_guangna.html"

SET_ID = "guangna-288"
SET_NAME = "Guangna 288"

# 18 rows x 16 columns (row-major) matching Guangna_288.jpg
GUANGNA_CODES: list[list[str]] = [
    ["876", "700", "847", "648", "735", "727", "787", "647", "657", "682", "634", "679", "669", "614", "846", "845"],
    ["687", "668", "665", "740", "728", "794", "796", "795", "866", "730", "609", "627", "737", "685", "850", "602"],
    ["653", "722", "799", "695", "609", "800", "797", "858", "707", "775", "851", "696", "641", "622", "792", "642"],
    ["697", "791", "626", "729", "652", "640", "852", "741", "849", "637", "788", "793", "790", "789", "800", "811"],
    ["812", "813", "814", "815", "817", "816", "645", "731", "757", "871", "874", "868", "758", "866", "643", "878"],
    ["821", "628", "822", "601", "650", "621", "659", "617", "746", "824", "608", "673", "736", "841", "842", "843"],
    ["844", "690", "768", "681", "633", "767", "748", "694", "818", "885", "819", "820", "689", "823", "616", "798"],
    ["636", "774", "688", "749", "750", "747", "693", "806", "763", "879", "830", "745", "670", "629", "651", "828"],
    ["742", "743", "607", "678", "764", "734", "880", "744", "698", "635", "623", "699", "833", "832", "613", "778"],
    ["835", "829", "825", "826", "773", "827", "831", "883", "881", "837", "721", "882", "703", "624", "625", "704"],
    ["691", "667", "605", "674", "664", "781", "872", "716", "677", "692", "761", "711", "710", "713", "714", "715"],
    ["760", "836", "838", "723", "873", "658", "655", "612", "606", "666", "671", "726", "719", "701", "720", "702"],
    ["649", "786", "604", "725", "631", "785", "877", "887", "724", "683", "684", "718", "802", "618", "766", "732"],
    ["733", "777", "765", "656", "603", "615", "663", "783", "782", "632", "784", "862", "840", "630", "754", "755"],
    ["756", "619", "875", "869", "672", "780", "834", "839", "772", "739", "675", "705", "738", "752", "771", "770"],
    ["769", "779", "808", "776", "717", "654", "644", "639", "620", "863", "864", "867", "870", "865", "579", "708"],
    ["709", "646", "848", "638", "751", "753", "600", "706", "884", "801", "803", "804", "853", "686", "610", "805"],
    ["861", "857", "860", "679", "680", "807", "611", "855", "856", "662", "859", "661", "854", "712", "762", "660"],
]


def _find_contiguous_bands(active: np.ndarray, min_len: int = 30) -> list[tuple[int, int]]:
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


def extract_guangna(
    image_path: Path = INPUT_IMAGE,
    output_json: Path = OUTPUT_JSON,
    output_review: Path = OUTPUT_REVIEW,
) -> dict:
    """Extract all 288 Guangna pens, write JSON and review HTML."""
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img, dtype=np.float64)
    h, w, _ = arr.shape

    # Locate white canvas below blue header and inside blue border
    white = (arr[:, :, 0] > 240.0) & (arr[:, :, 1] > 240.0) & (arr[:, :, 2] > 240.0)
    ys = np.where(white.mean(axis=1) > 0.5)[0]
    y_top, y_bot = int(ys[0]), int(ys[-1]) + 1
    wsub = white[y_top:y_bot, :]
    xs = np.where(wsub.mean(axis=0) > 0.2)[0]
    x_left, x_right = int(xs[0]), int(xs[-1]) + 1

    canvas = arr[y_top:y_bot, x_left:x_right]
    non_white = np.max(255.0 - canvas, axis=2) > 12.0
    row_bands = _find_contiguous_bands(non_white.sum(axis=1) > 100, min_len=30)
    col_bands = _find_contiguous_bands(non_white.sum(axis=0) > 100, min_len=30)

    if len(row_bands) != 18 or len(col_bands) != 16:
        raise RuntimeError(
            f"Expected 18x16 hexagon grid in {image_path.name}, "
            f"found {len(row_bands)} rows x {len(col_bands)} cols"
        )

    pens: list[dict] = []
    review_entries: list[dict] = []
    seen_ids: dict[str, int] = {}

    for r_idx, (y0, y1) in enumerate(row_bands):
        cy = y_top + 0.5 * (y0 + y1)
        hh = 0.5 * (y1 - y0)
        for c_idx, (x0, x1) in enumerate(col_bands):
            code = GUANGNA_CODES[r_idx][c_idx]
            cx = x_left + 0.5 * (x0 + x1)
            hw = 0.5 * (x1 - x0)

            # Sample clean top and bottom flat strips inside hexagon, avoiding centered text and border
            sx0 = int(round(cx - 0.38 * hw))
            sx1 = int(round(cx + 0.38 * hw))
            top_pixels = arr[int(round(cy - 0.78 * hh)) : int(round(cy - 0.42 * hh)), sx0:sx1].reshape(-1, 3)
            bot_pixels = arr[int(round(cy + 0.42 * hh)) : int(round(cy + 0.78 * hh)), sx0:sx1].reshape(-1, 3)
            sampled_rgb = sample_median_rgb(np.vstack([top_pixels, bot_pixels]), trim_fraction=0.20)

            base_id = f"{SET_ID}:{code.replace(' ', '')}"
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pen_id = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pen_id = base_id

            pen = make_pen_entry(SET_ID, code, sampled_rgb, tags=[], pen_id=pen_id)
            pens.append(pen)

            pad = 4
            crop_box = (
                max(0, int(round(x_left + x0 - pad))),
                max(0, int(round(y_top + y0 - pad))),
                min(w, int(round(x_left + x1 + pad))),
                min(h, int(round(y_top + y1 + pad))),
            )
            review_entries.append(
                {
                    **pen,
                    "crop_image": img.crop(crop_box),
                    "note": f"R{r_idx + 1} C{c_idx + 1}",
                }
            )

    assert len(pens) == 288, f"Expected 288 pens, got {len(pens)}"
    assert len({p["id"] for p in pens}) == 288, "Duplicate pen IDs detected!"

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
        subtitle=f"Quelle: {image_path.name} | 18×16 Hexagon-Raster (Top/Bottom-Strip Median-Sampling)",
    )
    return payload


if __name__ == "__main__":
    result = extract_guangna()
    print(f"Guangna: {len(result['pens'])} pens -> {OUTPUT_JSON.relative_to(ROOT_DIR)}")
