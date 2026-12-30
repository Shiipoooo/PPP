"""Extract color legends from Hachette Coloriages Mystères PDFs into JSON + review HTML."""

from __future__ import annotations

import argparse
import base64
import html
import json
import sys
from collections import deque
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import pymupdf
except ImportError:  # pragma: no cover - compatibility with older PyMuPDF installs
    import fitz as pymupdf  # type: ignore[no-redef]

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from color_utils import rgb_to_hex, sample_median_rgb, srgb_to_lab

LABEL_ORDER = list("1234567890abcdefghijklmnopqrstuvwxyz")
LABEL_INDEX = {ch: idx for idx, ch in enumerate(LABEL_ORDER)}
COMMON_SKIPS = {"0", "i", "l", "o"}

TEMPLATE_SIZE = 24
TEMPLATE_GLYPH_SPAN = 20

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
]


def _box_mean(mask: np.ndarray, k: int) -> np.ndarray:
    """Compute k x k box-filter mean of a 2D array using an integral image."""
    if k <= 1:
        return mask.astype(np.float64)
    r = k // 2
    padded = np.pad(mask.astype(np.float64), ((r, r), (r, r)), mode="constant", constant_values=0.0)
    integral = np.pad(padded, ((1, 0), (1, 0)), mode="constant", constant_values=0.0)
    cs = integral.cumsum(axis=0).cumsum(axis=1)
    k_eff = 2 * r + 1
    window_sum = cs[k_eff:, k_eff:] - cs[:-k_eff, k_eff:] - cs[k_eff:, :-k_eff] + cs[:-k_eff, :-k_eff]
    return window_sum / float(k_eff * k_eff)


def _find_contiguous_runs(flags: np.ndarray, min_len: int = 1, max_gap: int = 0) -> list[tuple[int, int]]:
    """Return inclusive-exclusive (start, end) runs of True values, bridging small gaps."""
    arr = flags.astype(bool).copy()
    n = len(arr)
    if n == 0:
        return []

    if max_gap > 0:
        # Bridge False gaps of length <= max_gap between True runs
        i = 0
        while i < n:
            if not arr[i]:
                j = i
                while j < n and not arr[j]:
                    j += 1
                if i > 0 and j < n and (j - i) <= max_gap:
                    arr[i:j] = True
                i = j
            else:
                i += 1

    runs: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if arr[i]:
            j = i
            while j < n and arr[j]:
                j += 1
            if (j - i) >= min_len:
                runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def _detect_legend_band_coarse(
    page: pymupdf.Page,
    y_start: float,
    y_end: float,
    coarse_dpi: int = 90,
) -> tuple[float, float]:
    """Locate the vertical legend band (y0_pt, y1_pt) in PDF points via coarse scan."""
    rect = page.rect
    y_clip_top = rect.height * y_start
    y_clip_bot = rect.height * y_end
    clip = pymupdf.Rect(0.0, y_clip_top, rect.width, y_clip_bot)
    pix = page.get_pixmap(dpi=coarse_dpi, clip=clip, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).copy()

    # Ignore 2% left/right scan margins
    margin_x = max(1, int(0.02 * pix.width))
    arr[:, :margin_x] = 255
    arr[:, -margin_x:] = 255

    non_white = (arr.min(axis=2) < 235) | ((arr.max(axis=2).astype(np.int16) - arr.min(axis=2).astype(np.int16)) > 14)
    solid = _box_mean(non_white, 5) > 0.72
    row_score = solid.sum(axis=1)

    px_per_pt = coarse_dpi / 72.0
    min_h_px = max(6, int(round(8.0 * px_per_pt)))
    max_h_px = int(round(45.0 * px_per_pt))

    thresh = max(10.0, 0.04 * pix.width)
    runs = _find_contiguous_runs(row_score >= thresh, min_len=min_h_px, max_gap=1)

    candidates: list[tuple[float, int, int]] = []
    for y0, y1 in runs:
        h = y1 - y0
        if min_h_px <= h <= max_h_px:
            # Score by total solid pixels in the band; prefer bands with wide horizontal span
            total_solid = float(row_score[y0:y1].sum())
            candidates.append((total_solid, y0, y1))

    if not candidates:
        # Fallback: pick peak row and expand around it
        peak_y = int(np.argmax(row_score))
        half_h = int(round(12.0 * px_per_pt))
        y0 = max(0, peak_y - half_h)
        y1 = min(pix.height, peak_y + half_h)
    else:
        candidates.sort(key=lambda t: t[0], reverse=True)
        _, y0, y1 = candidates[0]

    y0_pt = y_clip_top + y0 / px_per_pt
    y1_pt = y_clip_top + y1 / px_per_pt
    return y0_pt, y1_pt


def _render_and_refine_legend_band(
    page: pymupdf.Page,
    y0_pt: float,
    y1_pt: float,
    dpi: int,
) -> tuple[np.ndarray, int, int]:
    """Render tight legend strip at high DPI and refine (y_top, y_bot) pixel rows."""
    rect = page.rect
    h_pt = max(10.0, y1_pt - y0_pt)
    clip_top = max(0.0, y0_pt - 0.5 * h_pt)
    clip_bot = min(rect.height, y1_pt + 0.9 * h_pt)
    clip = pymupdf.Rect(0.0, clip_top, rect.width, clip_bot)
    pix = page.get_pixmap(dpi=dpi, clip=clip, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).copy()

    work = arr.copy()
    margin_x = max(1, int(0.02 * pix.width))
    work[:, :margin_x] = 255
    work[:, -margin_x:] = 255

    non_white = (work.min(axis=2) < 235) | ((work.max(axis=2).astype(np.int16) - work.min(axis=2).astype(np.int16)) > 14)
    solid = _box_mean(non_white, 9) > 0.72
    row_score = solid.sum(axis=1)

    max_score = float(row_score.max()) if row_score.size else 0.0
    if max_score <= 0.0:
        return arr, int(0.25 * pix.height), int(0.65 * pix.height)

    min_band_h = max(14, int(round(8.0 * dpi / 72.0)))
    active = row_score >= 0.25 * max_score
    runs = _find_contiguous_runs(active, min_len=min_band_h, max_gap=2)
    if runs:
        # Pick the vertical band with the highest total solid pixel mass (ignores thin frame lines)
        best_r0, best_r1 = max(runs, key=lambda r: float(row_score[r[0] : r[1]].sum()))
        band_peak = float(row_score[best_r0:best_r1].max())
        # Refine edges tightly at 65% of this band's own peak (excludes text lines under squares like Motiv 83)
        tight_runs = _find_contiguous_runs(
            row_score[best_r0:best_r1] >= 0.65 * band_peak,
            min_len=min_band_h,
            max_gap=2,
        )
        if tight_runs:
            tr0, tr1 = max(tight_runs, key=lambda r: r[1] - r[0])
            return arr, best_r0 + tr0, best_r0 + tr1
        return arr, best_r0, best_r1

    peak_y = int(np.argmax(row_score))
    y_top = peak_y
    while y_top > 0 and row_score[y_top - 1] >= 0.30 * max_score:
        y_top -= 1
    y_bot = peak_y + 1
    while y_bot < pix.height and row_score[y_bot] >= 0.30 * max_score:
        y_bot += 1
    return arr, y_top, y_bot


def _has_centered_glyph(
    strip: np.ndarray,
    cx: float,
    y_top: int,
    y_bot: int,
    w_med: float,
) -> bool:
    """Check whether a missing grid slot contains a valid swatch (dark glyph on light, or white glyph on light gray/pastel)."""
    h = y_bot - y_top
    box_y0 = max(0, int(round(y_top + 0.18 * h)))
    box_y1 = min(strip.shape[0], int(round(y_bot - 0.18 * h)))
    box_x0 = max(0, int(round(cx - 0.28 * w_med)))
    box_x1 = min(strip.shape[1], int(round(cx + 0.28 * w_med)))
    if box_y1 <= box_y0 or box_x1 <= box_x0:
        return False

    patch = strip[box_y0:box_y1, box_x0:box_x1].astype(np.float64)
    lum = 0.299 * patch[:, :, 0] + 0.587 * patch[:, :, 1] + 0.114 * patch[:, :, 2]
    box_area = patch.shape[0] * patch.shape[1]

    # Case A: near-white swatch with centered dark glyph
    dark_count = int((lum < 185.0).sum())
    if 15 <= dark_count <= 0.55 * box_area and float(lum.min()) < 130.0:
        ys, xs = np.where(lum < 185.0)
        cy_rel = float(ys.mean()) / max(1, patch.shape[0])
        cx_rel = float(xs.mean()) / max(1, patch.shape[1])
        if 0.20 <= cy_rel <= 0.80 and 0.20 <= cx_rel <= 0.80:
            return True

    # Case B: very light gray/pastel swatch with centered white glyph (bg noticeably below paper white)
    outer_y0 = max(0, int(round(y_top + 0.14 * h)))
    outer_y1 = min(strip.shape[0], int(round(y_bot - 0.14 * h)))
    outer_x0 = max(0, int(round(cx - 0.38 * w_med)))
    outer_x1 = min(strip.shape[1], int(round(cx + 0.38 * w_med)))
    if outer_y1 > outer_y0 and outer_x1 > outer_x0:
        outer_patch = strip[outer_y0:outer_y1, outer_x0:outer_x1].astype(np.float64)
        outer_lum = 0.299 * outer_patch[:, :, 0] + 0.587 * outer_patch[:, :, 1] + 0.114 * outer_patch[:, :, 2]
        bg_lum = float(np.percentile(outer_lum, 35))
        if bg_lum < 238.0:
            light_mask = (lum - bg_lum) > 12.0
            light_count = int(light_mask.sum())
            if 12 <= light_count <= 0.55 * box_area:
                ys, xs = np.where(light_mask)
                cy_rel = float(ys.mean()) / max(1, patch.shape[0])
                cx_rel = float(xs.mean()) / max(1, patch.shape[1])
                if 0.20 <= cy_rel <= 0.80 and 0.20 <= cx_rel <= 0.80:
                    return True

    return False


def _segment_squares(strip: np.ndarray, y_top: int, y_bot: int) -> list[tuple[int, int, int, int]]:
    """Segment horizontal colored squares along the detected legend row."""
    img_h, img_w, _ = strip.shape
    h = max(10, y_bot - y_top)

    # Ignore 2% left/right edges
    margin_x = max(1, int(0.02 * img_w))

    sub_y0 = max(0, int(round(y_top + 0.10 * h)))
    sub_y1 = min(img_h, int(round(y_bot - 0.10 * h)))
    sub = strip[sub_y0:sub_y1]

    filled = (sub.min(axis=2) < 226) | ((sub.max(axis=2).astype(np.int16) - sub.min(axis=2).astype(np.int16)) > 14)
    col_fill = filled.mean(axis=0)
    col_lum = (0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]).mean(axis=0)

    # Keep columns that are either strongly filled or contain a centered white stroke on a dark square
    col_active = (col_fill > 0.58) | ((col_fill > 0.35) & (col_lum < 205.0))
    col_active[:margin_x] = False
    col_active[-margin_x:] = False

    raw_runs = _find_contiguous_runs(col_active, min_len=max(4, int(round(0.55 * h))), max_gap=1)
    if not raw_runs:
        return []

    # Estimate single-square width from unmerged runs; fallback ~1.06 * h for Princesses-style tight rows
    single_widths = [x1 - x0 for x0, x1 in raw_runs if 0.72 * h <= (x1 - x0) <= 1.28 * h]
    w_unit = float(np.median(single_widths)) if single_widths else 1.06 * h

    # Split wide merged runs (> 1.42 * w_unit) by picking the integer split count k
    # whose internal boundaries maximize mean col_lum (brightest white gaps between squares).
    split_runs: list[tuple[int, int]] = []
    for x0, x1 in raw_runs:
        w = x1 - x0
        if w <= 1.42 * w_unit:
            split_runs.append((x0, x1))
            continue

        k_min = max(2, int(w / (1.30 * h)))
        k_max = max(k_min, int(w / (0.85 * h)) + 1)
        best_score = -1.0
        best_boundaries: list[int] | None = None

        for k_cand in range(k_min, k_max + 1):
            step = w / float(k_cand)
            if not (0.65 * h <= step <= 1.35 * h):
                continue
            search_r = max(3, int(round(0.14 * step)))
            cand_bounds = [x0]
            lum_vals: list[float] = []
            valid = True
            for j in range(1, k_cand):
                x_exp = int(round(x0 + j * step))
                lo = max(cand_bounds[-1] + int(round(0.55 * step)), x_exp - search_r)
                hi = min(x1 - int(round(0.55 * step)), x_exp + search_r)
                if hi < lo:
                    valid = False
                    break
                best_gap = lo + int(np.argmax(col_lum[lo : hi + 1]))
                cand_bounds.append(best_gap)
                lum_vals.append(float(col_lum[best_gap]))
            cand_bounds.append(x1)
            if not valid or not lum_vals:
                continue
            mean_lum = sum(lum_vals) / float(len(lum_vals))
            if mean_lum > best_score:
                best_score = mean_lum
                best_boundaries = cand_bounds

        if best_boundaries is None:
            k_parts = max(2, int(round(w / w_unit)))
            step = w / float(k_parts)
            best_boundaries = [x0] + [int(round(x0 + j * step)) for j in range(1, k_parts)] + [x1]

        for b0, b1 in zip(best_boundaries, best_boundaries[1:]):
            if (b1 - b0) >= 0.55 * h:
                split_runs.append((b0, b1))

    candidates = [(x0, x1) for x0, x1 in split_runs if 0.65 * h <= (x1 - x0) <= 1.35 * h]
    if not candidates:
        return []

    widths = np.array([x1 - x0 for x0, x1 in candidates], dtype=np.float64)
    w_med = float(np.median(widths))
    centers = np.array([(x0 + x1) * 0.5 for x0, x1 in candidates], dtype=np.float64)

    if len(centers) >= 2:
        dxs = np.diff(centers)
        valid_dxs = dxs[(dxs >= 0.95 * w_med) & (dxs <= 1.55 * w_med)]
        pitch = float(np.median(valid_dxs)) if len(valid_dxs) > 0 else 1.15 * w_med
    else:
        pitch = 1.15 * w_med

    # Cluster by gaps > 4.5 * pitch (keeps 2-3 consecutive near-white squares together),
    # and drop tiny isolated margin clusters (<= 2 items separated by > 2.8 * pitch)
    clusters: list[list[tuple[int, int]]] = [[candidates[0]]]
    for i in range(1, len(candidates)):
        gap = centers[i] - centers[i - 1]
        if gap > 4.5 * pitch:
            clusters.append([candidates[i]])
        else:
            clusters[-1].append(candidates[i])

    # Split off small trailing margin artifacts (e.g. motif number '20', '40') separated by > 2.8 * pitch
    refined_clusters: list[list[tuple[int, int]]] = []
    for cl in clusters:
        sub_cl: list[list[tuple[int, int]]] = [[cl[0]]]
        for item in cl[1:]:
            prev_c = 0.5 * (sub_cl[-1][-1][0] + sub_cl[-1][-1][1])
            curr_c = 0.5 * (item[0] + item[1])
            if (curr_c - prev_c) > 2.8 * pitch:
                sub_cl.append([item])
            else:
                sub_cl[-1].append(item)
        # Merge consecutive sub-clusters if both have >= 3 items (legitimate multi-white gap); drop tiny <=2 outliers
        merged = sub_cl[0]
        for nxt in sub_cl[1:]:
            if len(nxt) >= 3 and len(merged) >= 3:
                merged.extend(nxt)
            elif len(nxt) > len(merged):
                merged = nxt
        refined_clusters.append(merged)

    main_cluster = max(refined_clusters, key=len)
    if not main_cluster:
        return []

    # Recompute width and linear grid fit on main cluster
    w_med = float(np.median([x1 - x0 for x0, x1 in main_cluster]))
    c_arr = np.array([(x0 + x1) * 0.5 for x0, x1 in main_cluster], dtype=np.float64)

    if len(c_arr) >= 2:
        dxs = np.diff(c_arr)
        valid_dxs = dxs[(dxs >= 0.95 * w_med) & (dxs <= 1.55 * w_med)]
        pitch = float(np.median(valid_dxs)) if len(valid_dxs) > 0 else pitch

        k_indices = np.rint((c_arr - c_arr[0]) / pitch).astype(np.int64)
        if len(np.unique(k_indices)) >= 2:
            slope, intercept = np.polyfit(k_indices.astype(np.float64), c_arr, 1)
            if 0.95 * w_med <= slope <= 1.65 * w_med:
                pitch = float(slope)
                x_origin = float(intercept)
            else:
                x_origin = float(c_arr[0])
        else:
            x_origin = float(c_arr[0])
    else:
        k_indices = np.array([0], dtype=np.int64)
        x_origin = float(c_arr[0])

    boxes: list[tuple[int, int, int, int]] = [
        (x0, x1, y_top, y_bot) for x0, x1 in main_cluster
    ]

    # Grid-fill missing near-white swatches inside [min_k..max_k] and up to 3 slots on each end
    min_k = int(k_indices.min())
    max_k = int(k_indices.max())
    existing_centers = [0.5 * (b[0] + b[1]) for b in boxes]

    def _try_add_slot(k: int) -> bool:
        cx = x_origin + k * pitch
        if cx - 0.5 * w_med < margin_x or cx + 0.5 * w_med > img_w - margin_x:
            return False
        if any(abs(cx - ec) < 0.45 * pitch for ec in existing_centers):
            return False
        if _has_centered_glyph(strip, cx, y_top, y_bot, w_med):
            nx0 = max(0, int(round(cx - 0.5 * w_med)))
            nx1 = min(img_w, int(round(cx + 0.5 * w_med)))
            if any((min(nx1, b[1]) - max(nx0, b[0])) > 0.15 * w_med for b in boxes):
                return False
            boxes.append((nx0, nx1, y_top, y_bot))
            existing_centers.append(cx)
            return True
        return False

    for k in range(min_k, max_k + 1):
        _try_add_slot(k)
    for step_out in range(1, 4):
        if not _try_add_slot(min_k - step_out):
            break
    for step_out in range(1, 4):
        if not _try_add_slot(max_k + step_out):
            break

    boxes.sort(key=lambda b: b[0])
    return boxes


def _sample_square_ring_rgb(strip: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """Sample median RGB from the square ring excluding 15% outer border and 46% center."""
    x0, x1, y0, y1 = box
    w = x1 - x0
    h = y1 - y0

    ox0 = int(round(x0 + 0.15 * w))
    ox1 = int(round(x1 - 0.15 * w))
    oy0 = int(round(y0 + 0.15 * h))
    oy1 = int(round(y1 - 0.15 * h))

    ix0 = int(round(x0 + 0.27 * w))
    ix1 = int(round(x1 - 0.27 * w))
    iy0 = int(round(y0 + 0.27 * h))
    iy1 = int(round(y1 - 0.27 * h))

    mask = np.zeros((max(1, oy1 - oy0), max(1, ox1 - ox0)), dtype=bool)
    mask[:, :] = True
    mask[max(0, iy0 - oy0) : max(0, iy1 - oy0), max(0, ix0 - ox0) : max(0, ix1 - ox0)] = False

    patch = strip[oy0:oy1, ox0:ox1]
    pixels = patch[mask]
    if pixels.shape[0] < 10:
        pixels = patch.reshape(-1, 3)
    return sample_median_rgb(pixels, trim_fraction=0.15)


def _otsu_threshold(values: np.ndarray, floor: float) -> float:
    """Compute Otsu threshold on continuous non-negative contrast values with a floor."""
    vmax = float(values.max())
    if vmax <= floor:
        return floor
    bins = 64
    hist, edges = np.histogram(values, bins=bins, range=(0.0, vmax))
    hist = hist.astype(np.float64)
    total = hist.sum()
    if total <= 0:
        return floor

    centers = 0.5 * (edges[:-1] + edges[1:])
    weight1 = np.cumsum(hist)
    weight2 = total - weight1
    mean1 = np.cumsum(hist * centers) / np.maximum(weight1, 1e-8)
    total_mean = float((hist * centers).sum() / total)
    mean2 = (total_mean * total - np.cumsum(hist * centers)) / np.maximum(weight2, 1e-8)
    between = weight1 * weight2 * (mean1 - mean2) ** 2
    best_idx = int(np.argmax(between))
    return max(floor, float(centers[best_idx]))


def _normalize_glyph_bitmap(binary: np.ndarray) -> np.ndarray | None:
    """Scale tight binary glyph into a 24x24 float bitmap preserving aspect ratio."""
    ys, xs = np.where(binary)
    if ys.size == 0:
        return None
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    crop = (binary[y0:y1, x0:x1].astype(np.uint8)) * 255

    bh, bw = crop.shape
    scale = TEMPLATE_GLYPH_SPAN / float(max(bh, bw))
    nw = max(1, int(round(bw * scale)))
    nh = max(1, int(round(bh * scale)))

    pil_img = Image.fromarray(crop, mode="L").resize((nw, nh), Image.Resampling.BILINEAR)
    canvas = Image.new("L", (TEMPLATE_SIZE, TEMPLATE_SIZE), 0)
    ox = (TEMPLATE_SIZE - nw) // 2
    oy = (TEMPLATE_SIZE - nh) // 2
    canvas.paste(pil_img, (ox, oy))
    arr = np.asarray(canvas, dtype=np.float64) / 255.0
    return arr


def _extract_glyph_features(
    strip: np.ndarray,
    box: tuple[int, int, int, int],
    ring_rgb: np.ndarray,
) -> tuple[np.ndarray | None, float, float]:
    """Binarize centered character with auto-polarity and return (24x24 bitmap, y_top_rel, y_bot_rel)."""
    x0, x1, y0, y1 = box
    w = x1 - x0
    h = y1 - y0

    cx0 = max(0, int(round(x0 + 0.14 * w)))
    cx1 = min(strip.shape[1], int(round(x1 - 0.14 * w)))
    cy0 = max(0, int(round(y0 + 0.14 * h)))
    cy1 = min(strip.shape[0], int(round(y1 - 0.14 * h)))
    if cx1 <= cx0 or cy1 <= cy0:
        return None, 0.5, 0.5

    crop = strip[cy0:cy1, cx0:cx1].astype(np.float64)
    gray = 0.299 * crop[:, :, 0] + 0.587 * crop[:, :, 1] + 0.114 * crop[:, :, 2]
    bg_lum = 0.299 * float(ring_rgb[0]) + 0.587 * float(ring_rgb[1]) + 0.114 * float(ring_rgb[2])

    ch, cw = gray.shape
    center_sl = (slice(int(0.25 * ch), max(1, int(0.75 * ch))), slice(int(0.25 * cw), max(1, int(0.75 * cw))))

    dark_contrast = np.maximum(0.0, bg_lum - gray)
    light_contrast = np.maximum(0.0, gray - bg_lum)

    dark_p97 = float(np.percentile(dark_contrast[center_sl], 97))
    light_p97 = float(np.percentile(light_contrast[center_sl], 97))
    contrast = dark_contrast if dark_p97 >= light_p97 else light_contrast

    p98 = float(np.percentile(contrast[center_sl], 98))
    thresh = _otsu_threshold(contrast, floor=max(16.0, 0.40 * p98))
    binary = contrast >= thresh

    # Connected-component filtering to remove outer border artifacts and tiny specks
    visited = np.zeros_like(binary, dtype=bool)
    kept = np.zeros_like(binary, dtype=bool)
    neighbors = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]

    for sy in range(ch):
        for sx in range(cw):
            if not binary[sy, sx] or visited[sy, sx]:
                continue
            comp: list[tuple[int, int]] = []
            queue: deque[tuple[int, int]] = deque([(sy, sx)])
            visited[sy, sx] = True
            touches_border = False
            while queue:
                py, px = queue.popleft()
                comp.append((py, px))
                if py == 0 or py == ch - 1 or px == 0 or px == cw - 1:
                    touches_border = True
                for dy, dx in neighbors:
                    ny, nx = py + dy, px + dx
                    if 0 <= ny < ch and 0 <= nx < cw and binary[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = True
                        queue.append((ny, nx))

            if len(comp) < 4:
                continue
            ys_c = [p[0] for p in comp]
            xs_c = [p[1] for p in comp]
            mean_y = sum(ys_c) / float(len(comp) * ch)
            mean_x = sum(xs_c) / float(len(comp) * cw)
            if touches_border and not (0.20 <= mean_y <= 0.80 and 0.20 <= mean_x <= 0.80):
                continue
            if 0.08 <= mean_y <= 0.92 and 0.12 <= mean_x <= 0.88:
                for py, px in comp:
                    kept[py, px] = True

    if not kept.any():
        kept = binary

    ys, xs = np.where(kept)
    if ys.size == 0:
        return None, 0.5, 0.5

    y_top_rel = (cy0 + int(ys.min()) - y0) / float(max(1, h))
    y_bot_rel = (cy0 + int(ys.max()) + 1 - y0) / float(max(1, h))
    bitmap = _normalize_glyph_bitmap(kept)
    return bitmap, float(y_top_rel), float(y_bot_rel)


def _render_font_templates() -> dict[str, list[np.ndarray]]:
    """Render normalized 24x24 character templates across local sans-serif system fonts."""
    templates: dict[str, list[np.ndarray]] = {ch: [] for ch in LABEL_ORDER}
    fonts: list[ImageFont.FreeTypeFont] = []
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            fonts.append(ImageFont.truetype(path, 56))
    if not fonts:
        raise RuntimeError("No TrueType fonts found in C:\\Windows\\Fonts for template generation.")

    for ch in LABEL_ORDER:
        chars_to_render = [ch]
        if ch == "j":
            chars_to_render.append("J")  # Princesses Motiv 1 prints uppercase J
        for glyph in chars_to_render:
            for font in fonts:
                canvas = Image.new("L", (96, 96), 0)
                draw = ImageDraw.Draw(canvas)
                draw.text((24, 16), glyph, fill=255, font=font)
                arr = np.asarray(canvas, dtype=np.uint8) > 127
                norm = _normalize_glyph_bitmap(arr)
                if norm is not None:
                    templates[ch].append(norm)
    return templates


def _prepare_template_bank(templates_by_char: dict[str, list[np.ndarray]]) -> dict:
    """Flatten templates into normalized matrices for vectorized shift-tolerant matching."""
    flats: list[np.ndarray] = []
    char_indices: list[int] = []
    for c_idx, ch in enumerate(LABEL_ORDER):
        for tmpl in templates_by_char[ch]:
            flats.append(tmpl.reshape(-1))
            char_indices.append(c_idx)

    mat = np.stack(flats, axis=0)  # (K, 576)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    unit = mat / np.maximum(norms, 1e-8)

    zmat = mat - mat.mean(axis=1, keepdims=True)
    znorms = np.linalg.norm(zmat, axis=1, keepdims=True)
    zunit = zmat / np.maximum(znorms, 1e-8)

    return {
        "unit_T": unit.T,          # (576, K)
        "zunit_T": zunit.T,        # (576, K)
        "char_indices": np.array(char_indices, dtype=np.int64),
    }


def _shifted_glyph_matrix(bitmap: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (9, 576) unit and zero-mean unit vectors for all (-1..+1) shifts of bitmap."""
    shifts: list[np.ndarray] = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            shifted = np.roll(np.roll(bitmap, dy, axis=0), dx, axis=1)
            if dy == 1:
                shifted[0, :] = 0.0
            elif dy == -1:
                shifted[-1, :] = 0.0
            if dx == 1:
                shifted[:, 0] = 0.0
            elif dx == -1:
                shifted[:, -1] = 0.0
            shifts.append(shifted.reshape(-1))

    s_mat = np.stack(shifts, axis=0)
    s_norms = np.linalg.norm(s_mat, axis=1, keepdims=True)
    s_unit = s_mat / np.maximum(s_norms, 1e-8)

    sz = s_mat - s_mat.mean(axis=1, keepdims=True)
    sz_norms = np.linalg.norm(sz, axis=1, keepdims=True)
    s_zunit = sz / np.maximum(sz_norms, 1e-8)
    return s_unit, s_zunit


def _score_against_templates(
    glyph_feats: list[tuple[np.ndarray | None, float, float]],
    font_templates: dict[str, list[np.ndarray]],
    empirical_templates: dict[str, tuple[np.ndarray, float]] | None = None,
    _bank_cache: dict | None = None,
) -> np.ndarray:
    """Compute (N, 36) similarity matrix between extracted glyphs and ordered alphabet."""
    n = len(glyph_feats)
    m = len(LABEL_ORDER)
    scores = np.zeros((n, m), dtype=np.float64)

    font_bank = _bank_cache if _bank_cache is not None else _prepare_template_bank(font_templates)
    font_cidx = font_bank["char_indices"]

    emp_bank = None
    emp_y_bots = np.zeros(m, dtype=np.float64)
    has_emp = np.zeros(m, dtype=bool)
    if empirical_templates:
        emp_dict: dict[str, list[np.ndarray]] = {ch: [] for ch in LABEL_ORDER}
        for c_idx, ch in enumerate(LABEL_ORDER):
            if ch in empirical_templates:
                emp_dict[ch].append(empirical_templates[ch][0])
                emp_y_bots[c_idx] = empirical_templates[ch][1]
                has_emp[c_idx] = True
        if has_emp.any():
            emp_bank = _prepare_template_bank(emp_dict)

    for i, (bitmap, _, y_bot_rel) in enumerate(glyph_feats):
        if bitmap is None:
            continue
        s_unit, s_zunit = _shifted_glyph_matrix(bitmap)

        cos_f = np.maximum(0.0, s_unit @ font_bank["unit_T"])
        ncc_f = np.maximum(0.0, s_zunit @ font_bank["zunit_T"])
        raw_f = (0.5 * cos_f + 0.5 * ncc_f).max(axis=0)  # (K,)

        font_scores = np.zeros(m, dtype=np.float64)
        for c_idx in range(m):
            mask = font_cidx == c_idx
            if mask.any():
                font_scores[c_idx] = float(raw_f[mask].max())

        if emp_bank is not None:
            cos_e = np.maximum(0.0, s_unit @ emp_bank["unit_T"])
            ncc_e = np.maximum(0.0, s_zunit @ emp_bank["zunit_T"])
            raw_e = (0.5 * cos_e + 0.5 * ncc_e).max(axis=0)

            emp_scores = font_scores.copy()
            for idx_e, c_idx in enumerate(emp_bank["char_indices"]):
                dy = abs(y_bot_rel - emp_y_bots[c_idx])
                y_pen = 0.08 * min(1.0, dy / 0.15) if dy > 0.06 else 0.0
                emp_scores[c_idx] = max(0.0, 0.70 * float(raw_e[idx_e]) + 0.30 * font_scores[c_idx] - y_pen)
            scores[i] = emp_scores
        else:
            scores[i] = font_scores
    return scores


def _solve_monotone_sequence(scores: np.ndarray) -> tuple[list[int], list[float]]:
    """Run Viterbi DP to assign strictly increasing labels in 1..9, 0, a..z."""
    n, m = scores.shape
    if n == 0:
        return [], []
    if n > m:
        # Rare degenerate safety clamp if >36 squares ever detected
        raise ValueError(f"Detected {n} squares, exceeding alphabet size {m}.")

    neg_inf = -1e9
    dp = np.full((n, m), neg_inf, dtype=np.float64)
    back = np.full((n, m), -1, dtype=np.int64)

    for c in range(m):
        start_pen = 0.0 if c == 0 else 0.30 * c
        dp[0, c] = scores[0, c] - start_pen

    # Precompute pairwise gap penalty from prev_c to curr_c
    gap_pen = np.zeros((m, m), dtype=np.float64)
    for prev_c in range(m):
        for curr_c in range(prev_c + 1, m):
            pen = 0.0
            for skipped in range(prev_c + 1, curr_c):
                pen += 0.06 if LABEL_ORDER[skipped] in COMMON_SKIPS else 0.14
            gap_pen[prev_c, curr_c] = pen

    for i in range(1, n):
        for curr_c in range(i, m):
            best_val = neg_inf
            best_prev = -1
            for prev_c in range(i - 1, curr_c):
                val = dp[i - 1, prev_c] - gap_pen[prev_c, curr_c]
                if val > best_val:
                    best_val = val
                    best_prev = prev_c
            dp[i, curr_c] = best_val + scores[i, curr_c]
            back[i, curr_c] = best_prev

    last_c = int(np.argmax(dp[n - 1]))
    path = [0] * n
    curr = last_c
    for i in range(n - 1, -1, -1):
        path[i] = curr
        curr = int(back[i, curr])

    confidences: list[float] = []
    for i, c_idx in enumerate(path):
        best_s = float(scores[i, c_idx])
        other_s = float(np.max(np.delete(scores[i], c_idx))) if m > 1 else 0.0
        margin = max(0.0, best_s - other_s)
        conf = min(1.0, max(0.0, 0.65 * best_s + 0.35 * min(1.0, margin / 0.18)))
        confidences.append(round(conf, 3))

    return path, confidences


def _bootstrap_empirical_templates(
    pages_data: list[dict],
    font_templates: dict[str, list[np.ndarray]],
    font_bank: dict | None = None,
) -> dict[str, tuple[np.ndarray, float]]:
    """Build book-specific average 24x24 bitmaps from high-confidence Pass 1 matches."""
    buckets: dict[str, list[tuple[float, np.ndarray, float]]] = {ch: [] for ch in LABEL_ORDER}
    bank = font_bank if font_bank is not None else _prepare_template_bank(font_templates)

    for page_info in pages_data:
        scores = _score_against_templates(page_info["glyph_feats"], font_templates, _bank_cache=bank)
        path, _ = _solve_monotone_sequence(scores)
        for i, c_idx in enumerate(path):
            ch = LABEL_ORDER[c_idx]
            raw_s = float(scores[i, c_idx])
            bitmap, _, y_bot_rel = page_info["glyph_feats"][i]
            if bitmap is not None and raw_s >= 0.62:
                buckets[ch].append((raw_s, bitmap, y_bot_rel))

    empirical: dict[str, tuple[np.ndarray, float]] = {}
    for ch, items in buckets.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda t: t[0], reverse=True)
        top = items[:15]
        avg_bmp = np.mean([t[1] for t in top], axis=0)
        med_y_bot = float(np.median([t[2] for t in top]))
        empirical[ch] = (avg_bmp, med_y_bot)
    return empirical


def _encode_strip_base64(strip: np.ndarray, y_top: int, y_bot: int) -> str:
    """Encode tight legend strip as a compact base64 PNG data URI for local review HTML."""
    h = max(10, y_bot - y_top)
    crop_y0 = max(0, int(round(y_top - 0.35 * h)))
    crop_y1 = min(strip.shape[0], int(round(y_bot + 0.75 * h)))
    sub = strip[crop_y0:crop_y1]

    img = Image.fromarray(sub, mode="RGB")
    if img.width > 1200:
        ratio = 1200.0 / float(img.width)
        img = img.resize((1200, max(1, int(round(img.height * ratio)))), Image.Resampling.LANCZOS)

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _contrast_text_color(rgb: np.ndarray) -> str:
    """Return #FFFFFF or #0F172A for readable label preview on swatch backgrounds."""
    lum = 0.299 * float(rgb[0]) + 0.587 * float(rgb[1]) + 0.114 * float(rgb[2])
    return "#0F172A" if lum > 145.0 else "#FFFFFF"


def _compute_anomalies(
    labels: list[str],
    confidences: list[float],
    boxes: list[tuple[int, int, int, int]],
) -> list[str]:
    """Detect suspicious gaps, low character confidence, count outliers, or box width anomalies."""
    anomalies: list[str] = []
    if len(labels) < 10 or len(labels) > 32:
        anomalies.append(f"Feldanzahl ({len(labels)})")

    low_conf = [labels[i] for i, c in enumerate(confidences) if c < 0.65]
    if low_conf:
        anomalies.append(f"Niedrige Konfidenz: {', '.join(low_conf)}")

    if boxes:
        widths = np.array([b[1] - b[0] for b in boxes], dtype=np.float64)
        w_med = float(np.median(widths))
        if w_med > 0 and np.any(np.abs(widths - w_med) > 0.20 * w_med):
            anomalies.append("Breiten-Ausreißer")

    if labels:
        indices = [LABEL_INDEX[lbl] for lbl in labels if lbl in LABEL_INDEX]
        if indices:
            start_idx = indices[0]
            if start_idx != 0:
                anomalies.append(f"Startet bei '{LABEL_ORDER[start_idx]}'")
            unusual_skips: list[str] = []
            for a, b in zip(indices, indices[1:]):
                for s in range(a + 1, b):
                    ch = LABEL_ORDER[s]
                    if ch not in COMMON_SKIPS:
                        unusual_skips.append(ch)
            if unusual_skips:
                anomalies.append(f"Überspringt: {', '.join(unusual_skips)}")

    return anomalies


def _generate_book_review_html(
    output_path: Path,
    book_id: str,
    title: str,
    motifs_review: list[dict],
) -> None:
    """Generate self-contained HTML review & correction tool with JSON export."""
    flagged_count = sum(1 for m in motifs_review if m["anomalies"])
    initial_payload = {
        "id": book_id,
        "title": title,
        "motifs": [
            {
                "number": m["number"],
                "page": m["page"],
                "anomalies": m["anomalies"],
                "stripUri": m["strip_uri"],
                "swatches": m["swatches_review"],
            }
            for m in motifs_review
        ],
    }
    payload_json = json.dumps(initial_payload, ensure_ascii=False).replace("</", "<\\/")

    flagged_buttons = "".join(
        f'<button type="button" class="jump-btn" data-motif="{m["number"]}">#{m["number"]}</button>'
        for m in motifs_review
        if m["anomalies"]
    )

    doc = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Review – {html.escape(title)} ({html.escape(book_id)})</title>
  <style>
    :root {{
      color-scheme: light;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: #f1f5f9;
      color: #0f172a;
    }}
    header {{
      position: sticky;
      top: 0;
      z-index: 20;
      background: #ffffff;
      border-bottom: 1px solid #cbd5e1;
      padding: 14px 20px;
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
    }}
    .header-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      max-width: 1280px;
      margin: 0 auto;
    }}
    h1 {{
      margin: 0;
      font-size: 1.25rem;
    }}
    .meta {{
      font-size: 0.88rem;
      color: #475569;
      margin-top: 2px;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }}
    button {{
      cursor: pointer;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      background: #ffffff;
      color: #0f172a;
      padding: 8px 14px;
      font-size: 0.88rem;
      font-weight: 600;
    }}
    button.active {{
      background: #1e293b;
      color: #ffffff;
      border-color: #1e293b;
    }}
    button.primary {{
      background: #2563eb;
      color: #ffffff;
      border-color: #2563eb;
    }}
    button.primary:hover {{
      background: #1d4ed8;
    }}
    .jump-bar {{
      max-width: 1280px;
      margin: 10px auto 0;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      font-size: 0.8rem;
      color: #475569;
    }}
    .jump-btn {{
      padding: 3px 8px;
      font-size: 0.78rem;
      border-radius: 6px;
      background: #fef3c7;
      border-color: #f59e0b;
      color: #92400e;
    }}
    .validation-banner {{
      max-width: 1280px;
      margin: 8px auto 0;
      font-size: 0.84rem;
      font-weight: 600;
      color: #15803d;
    }}
    .validation-banner.has-errors {{
      color: #b91c1c;
    }}
    main {{
      max-width: 1280px;
      margin: 20px auto 48px;
      padding: 0 20px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }}
    .motif-card {{
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 12px;
      padding: 16px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }}
    .motif-card.flagged {{
      border-color: #f59e0b;
      border-width: 2px;
    }}
    .motif-card.hidden {{
      display: none;
    }}
    .motif-head {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 10px;
    }}
    .motif-title {{
      font-weight: 700;
      font-size: 1.05rem;
    }}
    .motif-sub {{
      color: #64748b;
      font-weight: 500;
      font-size: 0.88rem;
      margin-left: 8px;
    }}
    .badges {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }}
    .badge {{
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 600;
      background: #fef3c7;
      color: #92400e;
    }}
    .badge.error {{
      background: #fee2e2;
      color: #991b1b;
    }}
    .strip-wrap {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 8px;
      overflow-x: auto;
      margin-bottom: 12px;
    }}
    .strip-wrap img {{
      display: block;
      max-width: 100%;
      height: auto;
      margin: 0 auto;
    }}
    .swatches-grid {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .swatch-item {{
      width: 62px;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 4px;
      padding: 6px 4px;
      border-radius: 8px;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
    }}
    .swatch-item.low-conf {{
      border-color: #ef4444;
      background: #fef2f2;
    }}
    .swatch-box {{
      width: 44px;
      height: 44px;
      border-radius: 6px;
      border: 1px solid rgba(15, 23, 42, 0.18);
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 700;
      font-size: 1.05rem;
    }}
    .label-input {{
      width: 44px;
      text-align: center;
      font-weight: 700;
      font-size: 0.95rem;
      padding: 3px 2px;
      border: 1px solid #94a3b8;
      border-radius: 6px;
      background: #ffffff;
    }}
    .hex-text {{
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.68rem;
      color: #475569;
    }}
    .conf-text {{
      font-size: 0.7rem;
      font-weight: 600;
      color: #64748b;
    }}
    .conf-text.warn {{
      color: #dc2626;
    }}
  </style>
</head>
<body>
  <header>
    <div class="header-top">
      <div>
        <h1>{html.escape(title)} – Buch-Review</h1>
        <div class="meta">
          ID: <code>{html.escape(book_id)}</code> · {len(motifs_review)} Motive ·
          <span id="flaggedCount">{flagged_count}</span> auffällige Motive
        </div>
      </div>
      <div class="controls">
        <button type="button" id="btnAll" class="active">Alle Motive</button>
        <button type="button" id="btnFlagged">Nur auffällige Motive ({flagged_count})</button>
        <button type="button" id="btnExport" class="primary">Korrigiertes JSON herunterladen</button>
      </div>
    </div>
    <div class="jump-bar">
      <span>Sprung zu auffälligen Motiven:</span>
      {flagged_buttons or '<span style="color:#15803d;">Keine Auffälligkeiten erkannt</span>'}
    </div>
    <div id="validationBanner" class="validation-banner"></div>
  </header>

  <main id="motifsContainer"></main>

  <script>
    const BOOK_DATA = {payload_json};
    const ORDER = "1234567890abcdefghijklmnopqrstuvwxyz";
    const ORDER_MAP = new Map([...ORDER].map((ch, idx) => [ch, idx]));

    let showOnlyFlagged = false;

    function validateMotifSwatches(swatches) {{
      const issues = [];
      const seen = new Set();
      let prevIdx = -1;
      for (const sw of swatches) {{
        const lbl = (sw.label || "").trim().toLowerCase();
        if (!ORDER_MAP.has(lbl)) {{
          issues.push(`Ungültiges Label "${{sw.label}}"`);
          continue;
        }}
        if (seen.has(lbl)) {{
          issues.push(`Duplikat "${{lbl}}"`);
        }}
        seen.add(lbl);
        const idx = ORDER_MAP.get(lbl);
        if (idx <= prevIdx) {{
          issues.push(`Reihenfolge bei "${{lbl}}"`);
        }}
        prevIdx = idx;
      }}
      return issues;
    }}

    function updateGlobalValidation() {{
      const banner = document.getElementById("validationBanner");
      const badMotifs = [];
      for (const m of BOOK_DATA.motifs) {{
        const issues = validateMotifSwatches(m.swatches);
        const card = document.getElementById(`motif-${{m.number}}`);
        if (card) {{
          const errBadge = card.querySelector(".js-edit-error");
          if (issues.length > 0) {{
            errBadge.textContent = issues.join(" · ");
            errBadge.style.display = "inline-block";
            badMotifs.push(`#${{m.number}}`);
          }} else {{
            errBadge.style.display = "none";
          }}
        }}
      }}
      if (badMotifs.length > 0) {{
        banner.className = "validation-banner has-errors";
        banner.textContent = `Validierungsfehler in Motiv(en): ${{badMotifs.join(", ")}}`;
      }} else {{
        banner.className = "validation-banner";
        banner.textContent = "Alle Motive: Reihenfolge und Eindeutigkeit der Labels sind gültig.";
      }}
    }}

    function render() {{
      const container = document.getElementById("motifsContainer");
      container.innerHTML = "";

      for (const motif of BOOK_DATA.motifs) {{
        const isFlagged = motif.anomalies.length > 0;
        const card = document.createElement("section");
        card.id = `motif-${{motif.number}}`;
        card.className = `motif-card ${{isFlagged ? "flagged" : ""}}`;
        if (showOnlyFlagged && !isFlagged) {{
          card.classList.add("hidden");
        }}

        const head = document.createElement("div");
        head.className = "motif-head";

        const titleWrap = document.createElement("div");
        titleWrap.innerHTML = `<span class="motif-title">Motiv #${{motif.number}}</span><span class="motif-sub">PDF S. ${{motif.page}} · ${{motif.swatches.length}} Felder</span>`;

        const badges = document.createElement("div");
        badges.className = "badges";
        for (const a of motif.anomalies) {{
          const b = document.createElement("span");
          b.className = "badge";
          b.textContent = a;
          badges.appendChild(b);
        }}
        const errBadge = document.createElement("span");
        errBadge.className = "badge error js-edit-error";
        errBadge.style.display = "none";
        badges.appendChild(errBadge);

        head.appendChild(titleWrap);
        head.appendChild(badges);
        card.appendChild(head);

        const stripWrap = document.createElement("div");
        stripWrap.className = "strip-wrap";
        const img = document.createElement("img");
        img.src = motif.stripUri;
        img.alt = `Motiv #${{motif.number}} Legende`;
        img.loading = "lazy";
        stripWrap.appendChild(img);
        card.appendChild(stripWrap);

        const grid = document.createElement("div");
        grid.className = "swatches-grid";

        motif.swatches.forEach((sw) => {{
          const item = document.createElement("div");
          const isLow = sw.confidence < 0.65;
          item.className = `swatch-item ${{isLow ? "low-conf" : ""}}`;

          const box = document.createElement("div");
          box.className = "swatch-box";
          box.style.backgroundColor = sw.hex;
          box.style.color = sw.textColor;
          box.textContent = sw.label;

          const input = document.createElement("input");
          input.type = "text";
          input.className = "label-input";
          input.maxLength = 2;
          input.value = sw.label;
          input.addEventListener("input", () => {{
            const val = input.value.trim().toLowerCase();
            sw.label = val;
            box.textContent = val;
            updateGlobalValidation();
          }});

          const hexEl = document.createElement("div");
          hexEl.className = "hex-text";
          hexEl.textContent = sw.hex;

          const confEl = document.createElement("div");
          confEl.className = `conf-text ${{isLow ? "warn" : ""}}`;
          confEl.textContent = `${{Math.round(sw.confidence * 100)}}%`;

          item.appendChild(box);
          item.appendChild(input);
          item.appendChild(hexEl);
          item.appendChild(confEl);
          grid.appendChild(item);
        }});

        card.appendChild(grid);
        container.appendChild(card);
      }}

      updateGlobalValidation();
    }}

    document.getElementById("btnAll").addEventListener("click", () => {{
      showOnlyFlagged = false;
      document.getElementById("btnAll").classList.add("active");
      document.getElementById("btnFlagged").classList.remove("active");
      document.querySelectorAll(".motif-card").forEach((c) => c.classList.remove("hidden"));
    }});

    document.getElementById("btnFlagged").addEventListener("click", () => {{
      showOnlyFlagged = true;
      document.getElementById("btnFlagged").classList.add("active");
      document.getElementById("btnAll").classList.remove("active");
      document.querySelectorAll(".motif-card").forEach((c) => {{
        if (!c.classList.contains("flagged")) {{
          c.classList.add("hidden");
        }}
      }});
    }});

    document.querySelectorAll(".jump-btn").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        const target = document.getElementById(`motif-${{btn.dataset.motif}}`);
        if (target) {{
          target.classList.remove("hidden");
          target.scrollIntoView({{ behavior: "smooth", block: "center" }});
        }}
      }});
    }});

    document.getElementById("btnExport").addEventListener("click", () => {{
      const exportPayload = {{
        id: BOOK_DATA.id,
        title: BOOK_DATA.title,
        motifs: BOOK_DATA.motifs.map((m) => ({{
          number: m.number,
          swatches: m.swatches.map((sw) => ({{
            label: sw.label.trim().toLowerCase(),
            hex: sw.hex,
            lab: sw.lab,
          }})),
        }})),
      }};
      const blob = new Blob([JSON.stringify(exportPayload, null, 2) + "\\n"], {{
        type: "application/json",
      }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${{BOOK_DATA.id}}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }});

    render();
  </script>
</body>
</html>
"""
    output_path.write_text(doc, encoding="utf-8")


def extract_book(
    pdf_path: Path,
    book_id: str,
    title: str,
    start_page: int,
    end_page: int,
    first_motif: int,
    out_path: Path,
    review_path: Path,
    dpi: int = 280,
    y_start: float = 0.65,
    y_end: float = 1.0,
) -> None:
    """Extract all motifs from [start_page..end_page] (1-based inclusive) into JSON + review HTML."""
    doc = pymupdf.open(str(pdf_path))
    try:
        total_pages = len(doc)
        if start_page < 1 or end_page > total_pages or start_page > end_page:
            raise ValueError(
                f"Invalid page range {start_page}..{end_page} for PDF with {total_pages} pages."
            )

        font_templates = _render_font_templates()
        pages_data: list[dict] = []

        for offset, page_num in enumerate(range(start_page, end_page + 1)):
            motif_num = first_motif + offset
            page = doc[page_num - 1]
            y0_pt, y1_pt = _detect_legend_band_coarse(page, y_start=y_start, y_end=y_end)
            strip, y_top, y_bot = _render_and_refine_legend_band(page, y0_pt, y1_pt, dpi=dpi)
            boxes = _segment_squares(strip, y_top, y_bot)
            if not boxes:
                raise RuntimeError(f"No legend swatches detected on page {page_num} (Motif #{motif_num}).")

            rgbs = [_sample_square_ring_rgb(strip, b) for b in boxes]
            glyph_feats = [_extract_glyph_features(strip, b, rgb) for b, rgb in zip(boxes, rgbs)]
            strip_uri = _encode_strip_base64(strip, y_top, y_bot)

            pages_data.append(
                {
                    "number": motif_num,
                    "page": page_num,
                    "boxes": boxes,
                    "rgbs": rgbs,
                    "glyph_feats": glyph_feats,
                    "strip_uri": strip_uri,
                }
            )
    finally:
        doc.close()

    # Pass 2: book-specific empirical template bootstrapping + monotone DP
    font_bank = _prepare_template_bank(font_templates)
    empirical_templates = _bootstrap_empirical_templates(pages_data, font_templates, font_bank=font_bank)

    motifs_json: list[dict] = []
    motifs_review: list[dict] = []
    flagged_summary: list[tuple[int, int, list[str]]] = []

    for page_info in pages_data:
        scores = _score_against_templates(
            page_info["glyph_feats"],
            font_templates,
            empirical_templates=empirical_templates,
            _bank_cache=font_bank,
        )
        path, confidences = _solve_monotone_sequence(scores)
        labels = [LABEL_ORDER[c] for c in path]
        anomalies = _compute_anomalies(labels, confidences, page_info["boxes"])

        swatches_json: list[dict] = []
        swatches_review: list[dict] = []
        for sw_idx, (lbl, rgb, conf) in enumerate(zip(labels, page_info["rgbs"], confidences)):
            if sw_idx == 0 and lbl == "1":
                hex_val = "#000000"
                lab_val = [0.0, 0.0, 0.0]
                text_color = "#ffffff"
            else:
                hex_val = rgb_to_hex(rgb)
                lab_val = srgb_to_lab(rgb)
                text_color = _contrast_text_color(rgb)
            swatches_json.append({"label": lbl, "hex": hex_val, "lab": lab_val})
            swatches_review.append(
                {
                    "label": lbl,
                    "hex": hex_val,
                    "lab": lab_val,
                    "confidence": conf,
                    "textColor": text_color,
                }
            )

        motifs_json.append({"number": page_info["number"], "swatches": swatches_json})
        motifs_review.append(
            {
                "number": page_info["number"],
                "page": page_info["page"],
                "anomalies": anomalies,
                "strip_uri": page_info["strip_uri"],
                "swatches_review": swatches_review,
            }
        )
        if anomalies:
            flagged_summary.append((page_info["number"], page_info["page"], anomalies))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    book_payload = {
        "id": book_id,
        "title": title,
        "motifs": motifs_json,
    }
    out_path.write_text(json.dumps(book_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _generate_book_review_html(review_path, book_id, title, motifs_review)

    print(
        f"Extracted {len(motifs_json)} motifs from '{pdf_path.name}' "
        f"(pages {start_page}..{end_page}) -> {out_path} & {review_path}"
    )
    print(f"Flagged motifs ({len(flagged_summary)}):")
    for num, pg, flags in flagged_summary:
        print(f"  Motif #{num} (p.{pg}): {'; '.join(flags)}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract Hachette Coloriages Mystères palette JSON.")
    parser.add_argument("--pdf", required=True, help="Path to source Hachette PDF")
    parser.add_argument("--book-id", required=True, help="Book ID slug (e.g. disney-princesses)")
    parser.add_argument("--title", required=True, help="Display title of the book")
    parser.add_argument("--start-page", required=True, type=int, help="First motif PDF page (1-based)")
    parser.add_argument("--end-page", required=True, type=int, help="Last motif PDF page (1-based inclusive)")
    parser.add_argument("--first-motif", type=int, default=1, help="Motif number on start-page (default: 1)")
    parser.add_argument("--out", default=None, help="Output JSON path (default: public/data/books/<book-id>.json)")
    parser.add_argument("--review-out", default=None, help="Output HTML review path (default: review_<book-id>.html)")
    parser.add_argument("--dpi", type=int, default=280, help="Rendering DPI for fine legend strip (default: 280)")
    parser.add_argument("--y-start", type=float, default=0.65, help="Vertical search start fraction (default: 0.65)")
    parser.add_argument("--y-end", type=float, default=1.0, help="Vertical search end fraction (default: 1.0)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    out_path = Path(args.out) if args.out else Path("public/data/books") / f"{args.book_id}.json"
    review_path = Path(args.review_out) if args.review_out else Path(f"review_{args.book_id}.html")
    extract_book(
        pdf_path=Path(args.pdf),
        book_id=args.book_id,
        title=args.title,
        start_page=args.start_page,
        end_page=args.end_page,
        first_motif=args.first_motif,
        out_path=out_path,
        review_path=review_path,
        dpi=args.dpi,
        y_start=args.y_start,
        y_end=args.y_end,
    )


if __name__ == "__main__":
    main()
