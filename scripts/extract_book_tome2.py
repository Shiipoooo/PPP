"""Extract color legends from Hachette Disney Princesses – Tome 2 PDF into JSON + review HTML.

Handles:
- 100 coloring pages (PDF pages 6..105, printed pages 1..100)
- 26 verified double-page spreads merged into single motifs (74 motifs total)
- Narrow, tightly packed swatch rectangles on dense pages
- Extended special symbols beyond 'z' with unique per-motif Hungarian assignment
- Rich self-contained HTML review & correction tool with original-crop vs hex comparison
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import extract_book as eb
from color_utils import rgb_to_hex, srgb_to_lab

DEFAULT_PDF = Path("ilide.info-les-princesses-tome-2-pr_47b99fd8ba0b9cf09ee38bcde30148dc.pdf")
DEFAULT_BOOK_ID = "disney-princesses-tome-2"
DEFAULT_TITLE = "Disney Princesses – Tome 2"
DEFAULT_OUT = Path("public/data/books/disney-princesses-tome-2.json")
DEFAULT_REVIEW_OUT = Path("review_disney-princesses-tome-2.html")

# Ground-truth double-page spreads verified visually from solution pages (PDF p.106..130)
DOUBLE_PAGE_PAIRS: dict[int, int] = {
    1: 2,
    5: 6,
    9: 10,
    15: 16,
    21: 22,
    25: 26,
    31: 32,
    35: 36,
    37: 38,
    39: 40,
    43: 44,
    47: 48,
    49: 50,
    53: 54,
    57: 58,
    63: 64,
    67: 68,
    69: 70,
    71: 72,
    75: 76,
    79: 80,
    83: 84,
    87: 88,
    91: 92,
    95: 96,
    99: 100,
}

# Typical skipped characters in Tome 2's 1..9,0,a..z prefix
TOME2_COMMON_SKIPS = {"g", "i", "j", "l", "o", "s", "v"}

# Deterministic seed prototypes: (printed_page, box_idx) -> Unicode symbol
# Seeded directly from spread #15-16, which contains ALL 42 extended symbols in exact verified order:
#   p.15 (boxes 29..35): % ɤ § Ψ ₳ ‡ @
#   p.16 (boxes  0..34): ¥ ȸ ☊ Œ Ж ɮ Ω φ Σ ϟ Ѫ Њ ₪ ≈ $ # ¶ ʒ ʤ Δ ☼ ₼ ≠ ₸ □ ω ꜩ Ɏ £ ◊ ♀ Ʉ ♂ ₩ €
SYMBOL_SEEDS: dict[str, list[tuple[int, int]]] = {
    "%": [(15, 29)],
    "ɤ": [(15, 30)],
    "§": [(15, 31)],
    "Ψ": [(15, 32)],
    "₳": [(15, 33)],
    "‡": [(15, 34)],
    "@": [(15, 35)],
    "¥": [(16, 0)],
    "ȸ": [(16, 1)],
    "☊": [(16, 2)],
    "Œ": [(16, 3)],
    "Ж": [(16, 4)],
    "ɮ": [(16, 5)],
    "Ω": [(16, 6)],
    "φ": [(16, 7)],
    "Σ": [(16, 8)],
    "ϟ": [(16, 9)],
    "Ѫ": [(16, 10)],
    "Њ": [(16, 11)],
    "₪": [(16, 12)],
    "≈": [(16, 13)],
    "$": [(16, 14)],
    "#": [(16, 15)],
    "¶": [(16, 16)],
    "ʒ": [(16, 17)],
    "ʤ": [(16, 18)],
    "Δ": [(16, 19)],
    "☼": [(16, 20)],
    "₼": [(16, 21)],
    "≠": [(16, 22)],
    "₸": [(16, 23)],
    "□": [(16, 24)],
    "ω": [(16, 25)],
    "ꜩ": [(16, 26)],
    "Ɏ": [(16, 27)],
    "£": [(16, 28)],
    "◊": [(16, 29)],
    "♀": [(16, 30)],
    "Ʉ": [(16, 31)],
    "♂": [(16, 32)],
    "₩": [(16, 33)],
    "€": [(16, 34)],
}

SPECIAL_SYMBOL_ORDER: list[str] = list(SYMBOL_SEEDS.keys())


def segment_tome2_boxes(strip: np.ndarray, y_top: int, y_bot: int) -> list[tuple[int, int, int, int]]:
    """Segment horizontal colored boxes (squares or tight tall rectangles) in Tome 2 legend strips."""
    img_h, img_w, _ = strip.shape
    h = max(10, y_bot - y_top)
    margin_x = max(1, int(0.004 * img_w))

    sub_y0 = max(0, int(round(y_top + 0.08 * h)))
    sub_y1 = min(img_h, int(round(y_bot - 0.08 * h)))
    sub = strip[sub_y0:sub_y1].astype(np.float64)

    sat = sub.max(axis=2) - sub.min(axis=2)
    lum = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]

    filled = (lum < 236.0) | (sat > 14.0)
    col_fill = filled.mean(axis=0)
    col_lum = lum.mean(axis=0)

    col_active = (col_fill > 0.42) | ((col_fill > 0.28) & (col_lum < 215.0))
    col_active[:margin_x] = False
    col_active[-margin_x:] = False

    raw_runs = eb._find_contiguous_runs(col_active, min_len=max(8, int(round(0.38 * h))), max_gap=0)
    if not raw_runs:
        return []

    filtered_runs: list[tuple[int, int]] = []
    for x0, x1 in raw_runs:
        w = x1 - x0
        if w > 1.50 * h:
            filtered_runs.append((x0, x1))
            continue
        box_fill = float(filled[:, x0:x1].mean())
        if box_fill >= 0.42:
            filtered_runs.append((x0, x1))

    if not filtered_runs:
        return []

    single_widths = [x1 - x0 for x0, x1 in filtered_runs if 0.40 * h <= (x1 - x0) <= 1.25 * h]
    w_unit = float(np.median(single_widths)) if single_widths else 0.72 * h

    split_runs: list[tuple[int, int]] = []
    for x0, x1 in filtered_runs:
        w = x1 - x0
        if w <= 1.40 * w_unit:
            split_runs.append((x0, x1))
            continue

        k_min = max(2, int(w / (1.28 * w_unit)))
        k_max = max(k_min, int(np.ceil(w / (0.78 * w_unit))))
        best_score = -1.0
        best_bounds = None

        for k_cand in range(k_min, k_max + 1):
            step = w / float(k_cand)
            if not (0.38 * h <= step <= 1.28 * h):
                continue
            search_r = max(3, int(round(0.16 * step)))
            cand_bounds = [x0]
            scores: list[float] = []
            valid = True
            for j in range(1, k_cand):
                x_exp = int(round(x0 + j * step))
                lo = max(cand_bounds[-1] + int(round(0.55 * step)), x_exp - search_r)
                hi = min(x1 - int(round(0.55 * step)), x_exp + search_r)
                if hi < lo:
                    valid = False
                    break
                gap_score = col_lum[lo : hi + 1] - 40.0 * col_fill[lo : hi + 1]
                best_gap = lo + int(np.argmax(gap_score))
                cand_bounds.append(best_gap)
                scores.append(float(col_lum[best_gap]))
            cand_bounds.append(x1)
            if valid and scores:
                mean_s = sum(scores) / len(scores)
                if mean_s > best_score:
                    best_score = mean_s
                    best_bounds = cand_bounds

        if best_bounds is None:
            k_parts = max(2, int(round(w / w_unit)))
            step = w / float(k_parts)
            best_bounds = [x0] + [int(round(x0 + j * step)) for j in range(1, k_parts)] + [x1]

        for b0, b1 in zip(best_bounds, best_bounds[1:]):
            if (b1 - b0) >= 0.35 * h:
                split_runs.append((b0, b1))

    widths = np.array([x1 - x0 for x0, x1 in split_runs], dtype=np.float64)
    w_med = float(np.median(widths))
    candidates = [(x0, x1) for x0, x1 in split_runs if 0.68 * w_med <= (x1 - x0) <= 1.32 * w_med]
    if not candidates:
        return []

    centers = np.array([0.5 * (x0 + x1) for x0, x1 in candidates], dtype=np.float64)
    dxs = np.diff(centers)
    valid_dxs = dxs[(dxs >= 0.90 * w_med) & (dxs <= 1.50 * w_med)]
    pitch = float(np.median(valid_dxs)) if len(valid_dxs) > 0 else 1.15 * w_med

    clusters: list[list[tuple[int, int]]] = [[candidates[0]]]
    for i in range(1, len(candidates)):
        if (centers[i] - centers[i - 1]) > 2.8 * pitch:
            clusters.append([candidates[i]])
        else:
            clusters[-1].append(candidates[i])

    main_idx = int(np.argmax([len(c) for c in clusters]))
    main_cluster = list(clusters[main_idx])
    for side in (-1, 1):
        idx = main_idx + side
        while 0 <= idx < len(clusters):
            other = clusters[idx]
            if len(other) < 3:
                break
            if side == -1:
                gap = (0.5 * (main_cluster[0][0] + main_cluster[0][1])) - (0.5 * (other[-1][0] + other[-1][1]))
                if gap <= 4.5 * pitch:
                    main_cluster = other + main_cluster
                    idx -= 1
                else:
                    break
            else:
                gap = (0.5 * (other[0][0] + other[0][1])) - (0.5 * (main_cluster[-1][0] + main_cluster[-1][1]))
                if gap <= 4.5 * pitch:
                    main_cluster = main_cluster + other
                    idx += 1
                else:
                    break

    w_med = float(np.median([x1 - x0 for x0, x1 in main_cluster]))
    c_arr = np.array([0.5 * (x0 + x1) for x0, x1 in main_cluster], dtype=np.float64)
    if len(c_arr) >= 2:
        dxs = np.diff(c_arr)
        valid_dxs = dxs[(dxs >= 0.90 * w_med) & (dxs <= 1.50 * w_med)]
        pitch = float(np.median(valid_dxs)) if len(valid_dxs) > 0 else pitch
        k_indices = np.rint((c_arr - c_arr[0]) / pitch).astype(np.int64)
        if len(np.unique(k_indices)) >= 2:
            slope, intercept = np.polyfit(k_indices.astype(np.float64), c_arr, 1)
            if 0.90 * w_med <= slope <= 1.60 * w_med:
                pitch = float(slope)
                x_origin = float(intercept)
            else:
                x_origin = float(c_arr[0])
        else:
            x_origin = float(c_arr[0])
    else:
        k_indices = np.array([0], dtype=np.int64)
        x_origin = float(c_arr[0])

    boxes = [(x0, x1, y_top, y_bot) for x0, x1 in main_cluster]
    existing_centers = [0.5 * (b[0] + b[1]) for b in boxes]
    min_k, max_k = int(k_indices.min()), int(k_indices.max())

    def _try_add(k: int) -> bool:
        cx = x_origin + k * pitch
        if cx - 0.5 * w_med < margin_x or cx + 0.5 * w_med > img_w - margin_x:
            return False
        if any(abs(cx - ec) < 0.45 * pitch for ec in existing_centers):
            return False
        if eb._has_centered_glyph(strip, cx, y_top, y_bot, w_med):
            nx0 = max(0, int(round(cx - 0.5 * w_med)))
            nx1 = min(img_w, int(round(cx + 0.5 * w_med)))
            if any((min(nx1, b[1]) - max(nx0, b[0])) > 0.15 * w_med for b in boxes):
                return False
            boxes.append((nx0, nx1, y_top, y_bot))
            existing_centers.append(cx)
            return True
        return False

    for k in range(min_k, max_k + 1):
        _try_add(k)
    for step_out in range(1, 3):
        if not _try_add(min_k - step_out):
            break
    for step_out in range(1, 3):
        if not _try_add(max_k + step_out):
            break

    boxes.sort(key=lambda b: b[0])
    return boxes


def _solve_prefix(scores_full: np.ndarray) -> tuple[int, list[int], list[float]]:
    """Solve monotone 1..z prefix via Viterbi DP and detect where post-'z' symbols start."""
    n, m = scores_full.shape
    z_idx = eb.LABEL_ORDER.index("z")
    max_n = min(n, m)
    neg_inf = -1e9
    dp = np.full((max_n, m), neg_inf, dtype=np.float64)
    back = np.full((max_n, m), -1, dtype=np.int64)

    for c in range(m):
        dp[0, c] = scores_full[0, c] - (0.0 if c == 0 else 0.35 * c)

    gap_pen = np.zeros((m, m), dtype=np.float64)
    for prev_c in range(m):
        for curr_c in range(prev_c + 1, m):
            pen = 0.0
            for skipped in range(prev_c + 1, curr_c):
                pen += 0.02 if eb.LABEL_ORDER[skipped] in TOME2_COMMON_SKIPS else 0.16
            gap_pen[prev_c, curr_c] = pen

    for i in range(1, max_n):
        for curr_c in range(i, m):
            best_val = neg_inf
            best_prev = -1
            for prev_c in range(i - 1, curr_c):
                val = dp[i - 1, prev_c] - gap_pen[prev_c, curr_c]
                if val > best_val:
                    best_val = val
                    best_prev = prev_c
            dp[i, curr_c] = best_val + scores_full[i, curr_c]
            back[i, curr_c] = best_prev

    best_z_i = None
    best_z_sc = -1.0
    for i in range(20, min(n, 34)):
        sc_z = float(scores_full[i, z_idx])
        row_max = float(scores_full[i].max())
        # Require 'z' to actually win (or nearly tie) its own row so 'x'/'y' at the end of a page is never misclassified as 'z'
        if sc_z >= row_max - 0.06 and sc_z > best_z_sc:
            best_z_sc = sc_z
            best_z_i = i

    if best_z_i is not None and best_z_i < n - 1 and best_z_sc >= 0.55:
        L = best_z_i + 1
        c_end = z_idx
    elif n <= 29:
        L = n
        c_end = int(np.argmax(dp[L - 1]))
    else:
        L = max_n
        c_end = int(np.argmax(dp[L - 1]))

    path = [0] * L
    curr = c_end
    for i in range(L - 1, -1, -1):
        path[i] = curr
        curr = int(back[i, curr])

    confs: list[float] = []
    for i, c_idx in enumerate(path):
        best_s = float(scores_full[i, c_idx])
        other_s = float(np.max(np.delete(scores_full[i], c_idx))) if m > 1 else 0.0
        margin = max(0.0, best_s - other_s)
        conf = min(1.0, max(0.0, 0.65 * best_s + 0.35 * min(1.0, margin / 0.18)))
        confs.append(round(conf, 3))

    return L, path, confs


def _hungarian_max_weight(weights: np.ndarray) -> list[int]:
    """Exact maximum-weight assignment (1 row -> 1 unique column) using Hungarian algorithm.

    Requires n_rows <= n_cols. Returns list `cols` of length n_rows with unique column indices.
    """
    n_rows, n_cols = weights.shape
    if n_rows == 0:
        return []
    if n_rows > n_cols:
        raise ValueError(f"Cannot uniquely assign {n_rows} swatches to {n_cols} symbols.")

    cost = -weights.astype(np.float64)
    # 1-indexed classic Kuhn-Munkres / Jonker-Volgenant potential algorithm
    u = np.zeros(n_rows + 1, dtype=np.float64)
    v = np.zeros(n_cols + 1, dtype=np.float64)
    p = np.zeros(n_cols + 1, dtype=np.int64)
    way = np.zeros(n_cols + 1, dtype=np.int64)

    for i in range(1, n_rows + 1):
        p[0] = i
        j0 = 0
        minv = np.full(n_cols + 1, np.inf, dtype=np.float64)
        used = np.zeros(n_cols + 1, dtype=bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = np.inf
            j1 = 0
            for j in range(1, n_cols + 1):
                if not used[j]:
                    cur = cost[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n_cols + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    assignment = [-1] * n_rows
    for j in range(1, n_cols + 1):
        if p[j] != 0:
            assignment[p[j] - 1] = j - 1
    return assignment


def _build_symbol_bank(templates_by_sym: dict[str, list[np.ndarray]]) -> dict:
    """Prepare vectorized shift-tolerant template bank for special symbols."""
    flats: list[np.ndarray] = []
    sym_indices: list[int] = []
    for s_idx, sym in enumerate(SPECIAL_SYMBOL_ORDER):
        for bmp in templates_by_sym.get(sym, []):
            flats.append(bmp.reshape(-1))
            sym_indices.append(s_idx)

    mat = np.stack(flats, axis=0)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    unit = mat / np.maximum(norms, 1e-8)

    zmat = mat - mat.mean(axis=1, keepdims=True)
    znorms = np.linalg.norm(zmat, axis=1, keepdims=True)
    zunit = zmat / np.maximum(znorms, 1e-8)

    return {
        "unit_T": unit.T,
        "zunit_T": zunit.T,
        "sym_indices": np.array(sym_indices, dtype=np.int64),
    }


def _score_special_symbols(
    glyph_feats: list[tuple[np.ndarray | None, float, float]],
    bank: dict,
) -> np.ndarray:
    """Compute (N, S) similarity matrix between post-'z' glyphs and special symbol bank."""
    n = len(glyph_feats)
    s_count = len(SPECIAL_SYMBOL_ORDER)
    scores = np.zeros((n, s_count), dtype=np.float64)
    sym_indices = bank["sym_indices"]

    for i, (bitmap, _, _) in enumerate(glyph_feats):
        if bitmap is None:
            continue
        s_unit, s_zunit = eb._shifted_glyph_matrix(bitmap)
        cos = np.maximum(0.0, s_unit @ bank["unit_T"])
        ncc = np.maximum(0.0, s_zunit @ bank["zunit_T"])
        raw = (0.5 * cos + 0.5 * ncc).max(axis=0)
        for s_idx in range(s_count):
            mask = sym_indices == s_idx
            if mask.any():
                scores[i, s_idx] = float(raw[mask].max())
    return scores


def _encode_png_uri(img: Image.Image) -> str:
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _encode_crop_uri(strip: np.ndarray, box: tuple[int, int, int, int], size: int = 56) -> str:
    x0, x1, y0, y1 = box
    pad = 2
    crop = strip[
        max(0, y0 - pad) : min(strip.shape[0], y1 + pad),
        max(0, x0 - pad) : min(strip.shape[1], x1 + pad),
    ]
    im = Image.fromarray(crop, mode="RGB").resize((size, size), Image.Resampling.LANCZOS)
    return _encode_png_uri(im)


def _generate_tome2_review_html(
    output_path: Path,
    book_id: str,
    title: str,
    motifs_review: list[dict],
) -> None:
    """Generate self-contained, user-friendly HTML color-check & correction tool."""
    flagged_count = sum(1 for m in motifs_review if m["anomalies"])
    spread_count = sum(1 for m in motifs_review if m["endNumber"] is not None)

    initial_payload = {
        "id": book_id,
        "title": title,
        "specialSymbols": SPECIAL_SYMBOL_ORDER,
        "prefixOrder": "".join(eb.LABEL_ORDER),
        "motifs": motifs_review,
    }
    payload_json = json.dumps(initial_payload, ensure_ascii=False).replace("</", "<\\/")

    flagged_buttons = "".join(
        f'<button type="button" class="jump-btn" data-motif="{m["number"]}">'
        f'#{m["number"]}{("–" + str(m["endNumber"])) if m["endNumber"] is not None else ""}</button>'
        for m in motifs_review
        if m["anomalies"]
    )

    symbol_palette_html = "".join(
        f'<button type="button" class="sym-btn" data-sym="{html.escape(s)}" title="{html.escape(s)}">{html.escape(s)}</button>'
        for s in SPECIAL_SYMBOL_ORDER
    )

    doc = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Farb-Check – {html.escape(title)}</title>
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
      padding: 12px 18px;
      box-shadow: 0 2px 10px rgba(15, 23, 42, 0.07);
    }}
    .header-inner {{
      max-width: 1360px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .header-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    h1 {{ margin: 0; font-size: 1.2rem; }}
    .meta {{ font-size: 0.85rem; color: #475569; margin-top: 2px; }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .search-input {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 7px 10px;
      font-size: 0.85rem;
      width: 160px;
    }}
    button {{
      cursor: pointer;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
      background: #ffffff;
      color: #0f172a;
      padding: 7px 12px;
      font-size: 0.84rem;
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
    button.primary:hover {{ background: #1d4ed8; }}
    .jump-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      font-size: 0.78rem;
      color: #475569;
    }}
    .jump-btn {{
      padding: 2px 7px;
      font-size: 0.76rem;
      border-radius: 6px;
      background: #fef3c7;
      border-color: #f59e0b;
      color: #92400e;
    }}
    .symbol-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px;
      font-size: 0.76rem;
      color: #475569;
      padding-top: 2px;
    }}
    .sym-btn {{
      padding: 2px 7px;
      min-width: 28px;
      font-size: 0.92rem;
      font-weight: 600;
      border-radius: 6px;
      background: #f8fafc;
      border: 1px solid #cbd5e1;
    }}
    .sym-btn:hover {{ background: #e2e8f0; }}
    .validation-banner {{
      font-size: 0.82rem;
      font-weight: 600;
      color: #15803d;
    }}
    .validation-banner.has-errors {{ color: #b91c1c; }}
    main {{
      max-width: 1360px;
      margin: 18px auto 52px;
      padding: 0 18px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }}
    .motif-card {{
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 12px;
      padding: 15px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }}
    .motif-card.flagged {{
      border-color: #f59e0b;
      border-width: 2px;
    }}
    .motif-card.hidden {{ display: none; }}
    .motif-head {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 10px;
    }}
    .motif-title {{ font-weight: 700; font-size: 1.05rem; }}
    .motif-sub {{ color: #64748b; font-size: 0.85rem; margin-left: 8px; }}
    .badges {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    .badge {{
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 600;
      background: #fef3c7;
      color: #92400e;
    }}
    .badge.spread {{
      background: #e0f2fe;
      color: #075985;
    }}
    .badge.error {{
      background: #fee2e2;
      color: #991b1b;
    }}
    .strips-wrap {{
      display: flex;
      flex-direction: column;
      gap: 8px;
      margin-bottom: 12px;
    }}
    .strip-box {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 6px 8px;
      overflow-x: auto;
    }}
    .strip-label {{
      font-size: 0.74rem;
      font-weight: 600;
      color: #475569;
      margin-bottom: 4px;
    }}
    .strip-box img {{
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
      width: 104px;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 4px;
      padding: 6px;
      border-radius: 9px;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
    }}
    .swatch-item.low-conf {{
      border-color: #ef4444;
      background: #fef2f2;
    }}
    .compare-row {{
      display: flex;
      gap: 3px;
      width: 100%;
      justify-content: center;
    }}
    .crop-img {{
      width: 42px;
      height: 42px;
      border-radius: 6px;
      border: 1px solid rgba(15, 23, 42, 0.18);
      object-fit: cover;
      background: #fff;
    }}
    .swatch-box {{
      width: 42px;
      height: 42px;
      border-radius: 6px;
      border: 1px solid rgba(15, 23, 42, 0.18);
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 700;
      font-size: 1.05rem;
    }}
    .edit-row {{
      display: flex;
      align-items: center;
      gap: 4px;
      width: 100%;
      justify-content: center;
    }}
    .label-input {{
      width: 42px;
      text-align: center;
      font-weight: 700;
      font-size: 0.96rem;
      padding: 2px;
      border: 1px solid #94a3b8;
      border-radius: 6px;
      background: #ffffff;
    }}
    .color-input {{
      width: 34px;
      height: 26px;
      padding: 0;
      border: 1px solid #94a3b8;
      border-radius: 5px;
      background: #fff;
      cursor: pointer;
    }}
    .hex-text {{
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.68rem;
      color: #334155;
    }}
    .conf-text {{
      font-size: 0.69rem;
      font-weight: 600;
      color: #64748b;
    }}
    .conf-text.warn {{ color: #dc2626; }}
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div class="header-top">
        <div>
          <h1>{html.escape(title)} – Farb-Check</h1>
          <div class="meta">
            {len(motifs_review)} Motive ({spread_count} Doppelseiten, {len(motifs_review) - spread_count} Einzelseiten) ·
            <span id="flaggedCount">{flagged_count}</span> auffällige Motive ·
            Links = PDF-Original, Rechts = extrahierte Farbe
          </div>
        </div>
        <div class="controls">
          <input type="search" id="searchInput" class="search-input" placeholder="Motiv suchen (z. B. 2, 1-2)" />
          <button type="button" id="btnAll" class="active">Alle ({len(motifs_review)})</button>
          <button type="button" id="btnFlagged">Auffällige ({flagged_count})</button>
          <button type="button" id="btnSpreads">Doppelseiten ({spread_count})</button>
          <button type="button" id="btnExport" class="primary">Korrigiertes JSON herunterladen</button>
        </div>
      </div>
      <div class="jump-bar">
        <span>Auffällige Motive:</span>
        {flagged_buttons or '<span style="color:#15803d;">Keine Auffälligkeiten erkannt</span>'}
      </div>
      <div class="symbol-bar">
        <span>Sonderzeichen (in aktives Label-Feld einfügen):</span>
        {symbol_palette_html}
      </div>
      <div id="validationBanner" class="validation-banner"></div>
    </div>
  </header>

  <main id="motifsContainer"></main>

  <script>
    const BOOK_DATA = {payload_json};
    const PREFIX_ORDER = new Map([...BOOK_DATA.prefixOrder].map((ch, idx) => [ch, idx]));
    const HEX_RE = /^#[0-9A-Fa-f]{{6}}$/;

    let activeFilter = "all";
    let searchTerm = "";
    let lastFocusedLabel = null;

    function srgbToLab(hex) {{
      const clean = hex.replace("#", "");
      const r = parseInt(clean.slice(0, 2), 16) / 255;
      const g = parseInt(clean.slice(2, 4), 16) / 255;
      const b = parseInt(clean.slice(4, 6), 16) / 255;
      const lin = (c) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
      const rl = lin(r), gl = lin(g), bl = lin(b);
      const x = (0.4124564 * rl + 0.3575761 * gl + 0.1804375 * bl) / 0.95047;
      const y = (0.2126729 * rl + 0.7151522 * gl + 0.0721750 * bl) / 1.00000;
      const z = (0.0193339 * rl + 0.1191920 * gl + 0.9503041 * bl) / 1.08883;
      const eps = 216 / 24389;
      const kappa = 24389 / 27;
      const f = (t) => (t > eps ? Math.cbrt(t) : (kappa * t + 16) / 116);
      const fx = f(x), fy = f(y), fz = f(z);
      return [
        Math.round((116 * fy - 16) * 100) / 100,
        Math.round((500 * (fx - fy)) * 100) / 100,
        Math.round((200 * (fy - fz)) * 100) / 100,
      ];
    }}

    function contrastColor(hex) {{
      const clean = hex.replace("#", "");
      const r = parseInt(clean.slice(0, 2), 16);
      const g = parseInt(clean.slice(2, 4), 16);
      const b = parseInt(clean.slice(4, 6), 16);
      return (0.299 * r + 0.587 * g + 0.114 * b) > 145 ? "#0F172A" : "#FFFFFF";
    }}

    function formatMotifRange(m) {{
      return m.endNumber != null ? `${{m.number}}–${{m.endNumber}}` : String(m.number);
    }}

    function validateMotif(m) {{
      const issues = [];
      const seen = new Set();
      let prevIdx = -1;
      let inSpecial = false;
      for (const sw of m.swatches) {{
        const lbl = (sw.label || "").trim();
        if (!lbl) {{
          issues.push("Leeres Label");
          continue;
        }}
        if (seen.has(lbl)) {{
          issues.push(`Duplikat "${{lbl}}"`);
        }}
        seen.add(lbl);
        if (!HEX_RE.test(sw.hex)) {{
          issues.push(`Ungültiger Hex "${{sw.hex}}"`);
        }}
        if (PREFIX_ORDER.has(lbl)) {{
          const idx = PREFIX_ORDER.get(lbl);
          if (inSpecial) {{
            issues.push(`Prefix-Zeichen "${{lbl}}" nach Sonderzeichen`);
          }} else if (idx <= prevIdx) {{
            issues.push(`Reihenfolge bei "${{lbl}}"`);
          }}
          prevIdx = idx;
        }} else {{
          inSpecial = true;
        }}
      }}
      return issues;
    }}

    function updateValidation() {{
      const banner = document.getElementById("validationBanner");
      const bad = [];
      for (const m of BOOK_DATA.motifs) {{
        const issues = validateMotif(m);
        const card = document.getElementById(`motif-${{m.number}}`);
        if (card) {{
          const errBadge = card.querySelector(".js-edit-error");
          if (issues.length > 0) {{
            errBadge.textContent = issues.join(" · ");
            errBadge.style.display = "inline-block";
            bad.push(`#${{formatMotifRange(m)}}`);
          }} else {{
            errBadge.style.display = "none";
          }}
        }}
      }}
      if (bad.length > 0) {{
        banner.className = "validation-banner has-errors";
        banner.textContent = `Validierungsfehler in Motiv(en): ${{bad.join(", ")}}`;
      }} else {{
        banner.className = "validation-banner";
        banner.textContent = "Alle 74 Motive: Labels, Reihenfolge und Hex-Werte sind gültig.";
      }}
    }}

    function applyFilters() {{
      const q = searchTerm.trim().replace(/\\s+/g, "").replace(/[–—]/g, "-");
      for (const m of BOOK_DATA.motifs) {{
        const card = document.getElementById(`motif-${{m.number}}`);
        if (!card) continue;
        const isFlagged = m.anomalies.length > 0;
        const isSpread = m.endNumber != null;
        let visible = true;
        if (activeFilter === "flagged" && !isFlagged) visible = false;
        if (activeFilter === "spreads" && !isSpread) visible = false;
        if (q) {{
          const range = formatMotifRange(m).replace(/[–—]/g, "-");
          const hit = range.includes(q) || String(m.number) === q || (m.endNumber != null && String(m.endNumber) === q);
          if (!hit) visible = false;
        }}
        card.classList.toggle("hidden", !visible);
      }}
    }}

    function render() {{
      const container = document.getElementById("motifsContainer");
      container.innerHTML = "";
      for (const m of BOOK_DATA.motifs) {{
        const isFlagged = m.anomalies.length > 0;
        const isSpread = m.endNumber != null;
        const card = document.createElement("section");
        card.id = `motif-${{m.number}}`;
        card.className = `motif-card${{isFlagged ? " flagged" : ""}}`;

        const head = document.createElement("div");
        head.className = "motif-head";
        const pagesText = m.strips.map((s) => s.label).join(" + ");
        head.innerHTML = `<div><span class="motif-title">Motiv #${{formatMotifRange(m)}}</span><span class="motif-sub">${{pagesText}} · ${{m.swatches.length}} Farben</span></div>`;

        const badges = document.createElement("div");
        badges.className = "badges";
        if (isSpread) {{
          const sb = document.createElement("span");
          sb.className = "badge spread";
          sb.textContent = "Doppelseite";
          badges.appendChild(sb);
        }}
        for (const a of m.anomalies) {{
          const b = document.createElement("span");
          b.className = "badge";
          b.textContent = a;
          badges.appendChild(b);
        }}
        const errBadge = document.createElement("span");
        errBadge.className = "badge error js-edit-error";
        errBadge.style.display = "none";
        badges.appendChild(errBadge);
        head.appendChild(badges);
        card.appendChild(head);

        const stripsWrap = document.createElement("div");
        stripsWrap.className = "strips-wrap";
        for (const s of m.strips) {{
          const sb = document.createElement("div");
          sb.className = "strip-box";
          sb.innerHTML = `<div class="strip-label">${{s.label}}</div>`;
          const img = document.createElement("img");
          img.src = s.uri;
          img.alt = `Motiv #${{formatMotifRange(m)}} ${{s.label}}`;
          img.loading = "lazy";
          sb.appendChild(img);
          stripsWrap.appendChild(sb);
        }}
        card.appendChild(stripsWrap);

        const grid = document.createElement("div");
        grid.className = "swatches-grid";
        m.swatches.forEach((sw) => {{
          const item = document.createElement("div");
          const isLow = sw.confidence < 0.68 || sw.margin < 0.06;
          item.className = `swatch-item${{isLow ? " low-conf" : ""}}`;

          const compare = document.createElement("div");
          compare.className = "compare-row";
          const cropImg = document.createElement("img");
          cropImg.className = "crop-img";
          cropImg.src = sw.cropUri;
          cropImg.alt = `Original ${{sw.label}}`;
          cropImg.loading = "lazy";

          const box = document.createElement("div");
          box.className = "swatch-box";
          box.style.backgroundColor = sw.hex;
          box.style.color = sw.textColor;
          box.textContent = sw.label;

          compare.appendChild(cropImg);
          compare.appendChild(box);
          item.appendChild(compare);

          const editRow = document.createElement("div");
          editRow.className = "edit-row";

          const labelInput = document.createElement("input");
          labelInput.type = "text";
          labelInput.className = "label-input";
          labelInput.maxLength = 3;
          labelInput.value = sw.label;
          labelInput.addEventListener("focus", () => {{ lastFocusedLabel = {{ input: labelInput, sw, box }}; }});
          labelInput.addEventListener("input", () => {{
            const val = labelInput.value.trim();
            sw.label = val;
            box.textContent = val;
            updateValidation();
          }});

          const hexEl = document.createElement("div");
          hexEl.className = "hex-text";
          hexEl.textContent = sw.hex;

          const colorInput = document.createElement("input");
          colorInput.type = "color";
          colorInput.className = "color-input";
          colorInput.value = sw.hex.toLowerCase();
          colorInput.addEventListener("input", () => {{
            const upper = colorInput.value.toUpperCase();
            sw.hex = upper;
            sw.lab = srgbToLab(upper);
            sw.textColor = contrastColor(upper);
            box.style.backgroundColor = upper;
            box.style.color = sw.textColor;
            hexEl.textContent = upper;
            updateValidation();
          }});

          editRow.appendChild(labelInput);
          editRow.appendChild(colorInput);
          item.appendChild(editRow);
          item.appendChild(hexEl);

          const confEl = document.createElement("div");
          confEl.className = `conf-text${{isLow ? " warn" : ""}}`;
          confEl.textContent = `${{Math.round(sw.confidence * 100)}}%${{sw.kind === "special" ? " · S" : ""}}`;
          item.appendChild(confEl);

          grid.appendChild(item);
        }});
        card.appendChild(grid);
        container.appendChild(card);
      }}
      updateValidation();
      applyFilters();
    }}

    function setFilter(next) {{
      activeFilter = next;
      document.getElementById("btnAll").classList.toggle("active", next === "all");
      document.getElementById("btnFlagged").classList.toggle("active", next === "flagged");
      document.getElementById("btnSpreads").classList.toggle("active", next === "spreads");
      applyFilters();
    }}

    document.getElementById("btnAll").addEventListener("click", () => setFilter("all"));
    document.getElementById("btnFlagged").addEventListener("click", () => setFilter("flagged"));
    document.getElementById("btnSpreads").addEventListener("click", () => setFilter("spreads"));
    document.getElementById("searchInput").addEventListener("input", (e) => {{
      searchTerm = e.target.value;
      applyFilters();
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

    document.querySelectorAll(".sym-btn").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        const sym = btn.dataset.sym;
        if (lastFocusedLabel) {{
          lastFocusedLabel.input.value = sym;
          lastFocusedLabel.sw.label = sym;
          lastFocusedLabel.box.textContent = sym;
          updateValidation();
          lastFocusedLabel.input.focus();
        }} else if (navigator.clipboard) {{
          navigator.clipboard.writeText(sym).catch(() => {{}});
        }}
      }});
    }});

    document.getElementById("btnExport").addEventListener("click", () => {{
      const exportPayload = {{
        id: BOOK_DATA.id,
        title: BOOK_DATA.title,
        motifs: BOOK_DATA.motifs.map((m) => {{
          const obj = {{ number: m.number }};
          if (m.endNumber != null) {{
            obj.endNumber = m.endNumber;
          }}
          obj.swatches = m.swatches.map((sw) => ({{
            label: sw.label.trim(),
            hex: sw.hex.toUpperCase(),
            lab: sw.lab,
          }}));
          return obj;
        }}),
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


def extract_tome2(
    pdf_path: Path,
    out_path: Path,
    review_path: Path,
    dpi: int = 280,
    qa_dir: Path | None = None,
) -> None:
    doc = pymupdf.open(str(pdf_path))
    try:
        font_templates = eb._render_font_templates()
        font_bank = eb._prepare_template_bank(font_templates)

        pages_by_printed: dict[int, dict] = {}
        for p_num in range(6, 106):
            printed = p_num - 5
            page = doc[p_num - 1]
            y0_pt, y1_pt = eb._detect_legend_band_coarse(page, y_start=0.65, y_end=1.0)
            strip, y_top, y_bot = eb._render_and_refine_legend_band(page, y0_pt, y_bot_pt := y1_pt, dpi=dpi)
            boxes = segment_tome2_boxes(strip, y_top, y_bot)
            if not boxes:
                raise RuntimeError(f"No legend swatches detected on printed page {printed} (PDF p.{p_num}).")

            rgbs = [eb._sample_square_ring_rgb(strip, b) for b in boxes]
            glyph_feats = [eb._extract_glyph_features(strip, b, rgb) for b, rgb in zip(boxes, rgbs)]
            crop_uris = [_encode_crop_uri(strip, b, size=56) for b in boxes]
            strip_uri = eb._encode_strip_base64(strip, y_top, y_bot)

            # Save raw strip thumbnail if QA requested
            qa_strip = None
            if qa_dir is not None:
                h = max(10, y_bot - y_top)
                cy0 = max(0, int(round(y_top - 0.35 * h)))
                cy1 = min(strip.shape[0], int(round(y_bot + 0.75 * h)))
                sub = Image.fromarray(strip[cy0:cy1], mode="RGB")
                if sub.width > 1200:
                    ratio = 1200.0 / float(sub.width)
                    sub = sub.resize((1200, max(1, int(round(sub.height * ratio)))), Image.Resampling.LANCZOS)
                qa_strip = sub

            pages_by_printed[printed] = {
                "printed": printed,
                "pdf_page": p_num,
                "boxes": boxes,
                "rgbs": rgbs,
                "glyph_feats": glyph_feats,
                "crop_uris": crop_uris,
                "strip_uri": strip_uri,
                "qa_strip": qa_strip,
            }
    finally:
        doc.close()

    # Merge into 74 motifs
    skip: set[int] = set()
    motifs_raw: list[dict] = []
    for p_num in range(1, 101):
        if p_num in skip:
            continue
        if p_num in DOUBLE_PAGE_PAIRS:
            q = DOUBLE_PAGE_PAIRS[p_num]
            skip.add(q)
            motifs_raw.append({"number": p_num, "endNumber": q, "pages": [pages_by_printed[p_num], pages_by_printed[q]]})
        else:
            motifs_raw.append({"number": p_num, "endNumber": None, "pages": [pages_by_printed[p_num]]})

    # Pass 1: bootstrap empirical 1..z templates
    emp_buckets: dict[str, list[tuple[float, np.ndarray, float]]] = {ch: [] for ch in eb.LABEL_ORDER}
    for m in motifs_raw:
        all_gf = [gf for p in m["pages"] for gf in p["glyph_feats"]]
        sc = eb._score_against_templates(all_gf, font_templates, _bank_cache=font_bank)
        L, path, _ = _solve_prefix(sc)
        for i, c_idx in enumerate(path):
            ch = eb.LABEL_ORDER[c_idx]
            raw_s = float(sc[i, c_idx])
            bmp, _, yb = all_gf[i]
            if bmp is not None and raw_s >= 0.65:
                emp_buckets[ch].append((raw_s, bmp, yb))

    empirical_prefix: dict[str, tuple[np.ndarray, float]] = {}
    for ch, items in emp_buckets.items():
        if len(items) >= 2:
            items.sort(key=lambda t: t[0], reverse=True)
            top = items[:20]
            empirical_prefix[ch] = (np.mean([t[1] for t in top], axis=0), float(np.median([t[2] for t in top])))

    # Build initial special-symbol prototypes from deterministic seeds
    sym_templates_seed: dict[str, list[np.ndarray]] = {sym: [] for sym in SPECIAL_SYMBOL_ORDER}
    for sym, seeds in SYMBOL_SEEDS.items():
        for p_num, b_idx in seeds:
            bmp, _, _ = pages_by_printed[p_num]["glyph_feats"][b_idx]
            if bmp is not None:
                sym_templates_seed[sym].append(bmp)
    seed_bank = _build_symbol_bank(sym_templates_seed)

    # Pass 2: collect high-confidence empirical special-symbol averages
    sym_buckets: dict[str, list[tuple[float, np.ndarray]]] = {sym: [] for sym in SPECIAL_SYMBOL_ORDER}
    for m in motifs_raw:
        all_gf = [gf for p in m["pages"] for gf in p["glyph_feats"]]
        sc_pre = eb._score_against_templates(all_gf, font_templates, empirical_templates=empirical_prefix, _bank_cache=font_bank)
        L, _, _ = _solve_prefix(sc_pre)
        if L < len(all_gf):
            post_gf = all_gf[L:]
            sc_sym = _score_special_symbols(post_gf, seed_bank)
            assigned = _hungarian_max_weight(sc_sym)
            for i, s_idx in enumerate(assigned):
                sym = SPECIAL_SYMBOL_ORDER[s_idx]
                best_s = float(sc_sym[i, s_idx])
                bmp, _, _ = post_gf[i]
                if bmp is not None and best_s >= 0.84:
                    sym_buckets[sym].append((best_s, bmp))

    sym_templates_final: dict[str, list[np.ndarray]] = {}
    for sym in SPECIAL_SYMBOL_ORDER:
        tmpls = list(sym_templates_seed[sym])
        items = sym_buckets[sym]
        if len(items) >= 2:
            items.sort(key=lambda t: t[0], reverse=True)
            tmpls.append(np.mean([t[1] for t in items[:15]], axis=0))
        sym_templates_final[sym] = tmpls
    final_bank = _build_symbol_bank(sym_templates_final)

    # Final extraction pass
    motifs_json: list[dict] = []
    motifs_review: list[dict] = []
    flagged_summary: list[tuple[str, list[str]]] = []
    qa_items: list[dict] = []

    for m in motifs_raw:
        all_gf = []
        all_rgbs = []
        all_crops = []
        all_boxes = []
        for p in m["pages"]:
            all_gf.extend(p["glyph_feats"])
            all_rgbs.extend(p["rgbs"])
            all_crops.extend(p["crop_uris"])
            all_boxes.extend(p["boxes"])

        sc_pre = eb._score_against_templates(all_gf, font_templates, empirical_templates=empirical_prefix, _bank_cache=font_bank)
        L, path, pre_confs = _solve_prefix(sc_pre)
        pre_labels = [eb.LABEL_ORDER[c] for c in path]
        pre_margins: list[float] = []
        for i, c_idx in enumerate(path):
            best_s = float(sc_pre[i, c_idx])
            other_s = float(np.max(np.delete(sc_pre[i], c_idx)))
            pre_margins.append(round(max(0.0, best_s - other_s), 3))

        post_labels: list[str] = []
        post_confs: list[float] = []
        post_margins: list[float] = []
        if L < len(all_gf):
            post_gf = all_gf[L:]
            sc_sym = _score_special_symbols(post_gf, final_bank)
            assigned = _hungarian_max_weight(sc_sym)
            for i, s_idx in enumerate(assigned):
                sym = SPECIAL_SYMBOL_ORDER[s_idx]
                best_s = float(sc_sym[i, s_idx])
                other_s = float(np.max(np.delete(sc_sym[i], s_idx))) if sc_sym.shape[1] > 1 else 0.0
                margin = max(0.0, best_s - other_s)
                conf = min(1.0, max(0.0, 0.72 * best_s + 0.28 * min(1.0, margin / 0.14)))
                post_labels.append(sym)
                post_confs.append(round(conf, 3))
                post_margins.append(round(margin, 3))

        labels = pre_labels + post_labels
        confs = pre_confs + post_confs
        margins = pre_margins + post_margins
        kinds = ["prefix"] * len(pre_labels) + ["special"] * len(post_labels)

        # Anomaly checks
        anomalies: list[str] = []
        is_spread = m["endNumber"] is not None
        if is_spread and (len(labels) < 25 or len(labels) > 75):
            anomalies.append(f"Feldanzahl ({len(labels)})")
        if (not is_spread) and (len(labels) < 12 or len(labels) > 46):
            anomalies.append(f"Feldanzahl ({len(labels)})")
        if pre_labels and pre_labels[0] != "1":
            anomalies.append(f"Startet bei '{pre_labels[0]}'")
        if len(labels) > L and pre_labels and pre_labels[-1] != "z":
            anomalies.append(f"Prefix endet bei '{pre_labels[-1]}'")

        pre_indices = [eb.LABEL_INDEX[lbl] for lbl in pre_labels]
        unusual_skips: list[str] = []
        for a, b in zip(pre_indices, pre_indices[1:]):
            for s in range(a + 1, b):
                ch = eb.LABEL_ORDER[s]
                if ch not in TOME2_COMMON_SKIPS:
                    unusual_skips.append(ch)
        if unusual_skips:
            anomalies.append(f"Überspringt: {', '.join(unusual_skips)}")

        low_conf = [labels[i] for i, c in enumerate(confs) if c < 0.65]
        if low_conf:
            anomalies.append(f"Niedrige Konfidenz: {', '.join(low_conf)}")

        if len(labels) != len(set(labels)):
            anomalies.append("Duplikat-Label")

        # Per-page width check (left/right page of a spread can have different box widths)
        for p in m["pages"]:
            widths = np.array([b[1] - b[0] for b in p["boxes"]], dtype=np.float64)
            w_med = float(np.median(widths))
            if w_med > 0 and np.any(np.abs(widths - w_med) > 0.22 * w_med):
                anomalies.append(f"Breite S.{p['printed']}")

        swatches_json = []
        swatches_review = []
        for sw_idx, (lbl, rgb, conf, margin, crop_uri, kind) in enumerate(zip(labels, all_rgbs, confs, margins, all_crops, kinds)):
            if sw_idx == 0 and lbl == "1":
                hex_val = "#000000"
                lab_val = [0.0, 0.0, 0.0]
                text_color = "#ffffff"
            else:
                hex_val = rgb_to_hex(rgb)
                lab_val = srgb_to_lab(rgb)
                text_color = eb._contrast_text_color(rgb)
            swatches_json.append({"label": lbl, "hex": hex_val, "lab": lab_val})
            swatches_review.append({
                "label": lbl,
                "hex": hex_val,
                "lab": lab_val,
                "confidence": conf,
                "margin": margin,
                "kind": kind,
                "cropUri": crop_uri,
                "textColor": text_color,
            })

        motif_obj: dict = {"number": m["number"]}
        if m["endNumber"] is not None:
            motif_obj["endNumber"] = m["endNumber"]
        motif_obj["swatches"] = swatches_json
        motifs_json.append(motif_obj)

        strips_review = [
            {
                "label": f"Seite {p['printed']} (PDF S. {p['pdf_page']})",
                "uri": p["strip_uri"],
            }
            for p in m["pages"]
        ]
        motifs_review.append({
            "number": m["number"],
            "endNumber": m["endNumber"],
            "anomalies": anomalies,
            "strips": strips_review,
            "swatches": swatches_review,
        })

        range_str = f"{m['number']}-{m['endNumber']}" if m["endNumber"] is not None else str(m["number"])
        if anomalies:
            flagged_summary.append((range_str, anomalies))
        if qa_dir is not None and (anomalies or m["number"] in (1, 3, 4, 5, 15, 30, 52, 99)):
            qa_items.append({"range": range_str, "anomalies": anomalies, "pages": m["pages"], "labels": labels, "rgbs": all_rgbs})

    out_path.parent.mkdir(parents=True, exist_ok=True)
    book_payload = {
        "id": DEFAULT_BOOK_ID,
        "title": DEFAULT_TITLE,
        "motifs": motifs_json,
    }
    out_path.write_text(json.dumps(book_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _generate_tome2_review_html(review_path, DEFAULT_BOOK_ID, DEFAULT_TITLE, motifs_review)

    print(
        f"Extracted {len(motifs_json)} motifs (26 double-page spreads, 48 single pages) "
        f"-> {out_path} & {review_path}"
    )
    print(f"Flagged motifs ({len(flagged_summary)}):")
    for r, flags in flagged_summary:
        print(f"  Motiv #{r}: {'; '.join(flags)}")

    if qa_dir is not None and qa_items:
        qa_dir.mkdir(parents=True, exist_ok=True)
        row_h = 155
        sheet_w = 1220
        sheet = Image.new("RGB", (sheet_w, len(qa_items) * row_h + 10), (245, 245, 245))
        draw = ImageDraw.Draw(sheet)
        for idx, it in enumerate(qa_items):
            y = 5 + idx * row_h
            title_txt = f"Motiv #{it['range']} (n={len(it['labels'])})  {' | '.join(it['anomalies']) or 'OK (spot-check)'}"
            draw.text((10, y + 2), title_txt, fill=(180, 30, 30) if it["anomalies"] else (20, 110, 40))
            if len(it["pages"]) == 1:
                im = it["pages"][0]["qa_strip"].copy()
                im.thumbnail((1190, 74))
                sheet.paste(im, (15, y + 20))
            else:
                im0 = it["pages"][0]["qa_strip"].copy()
                im1 = it["pages"][1]["qa_strip"].copy()
                im0.thumbnail((590, 74))
                im1.thumbnail((590, 74))
                sheet.paste(im0, (15, y + 20))
                sheet.paste(im1, (615, y + 20))
            # Draw extracted color strip + label summary text
            n_sw = len(it["labels"])
            sw_w = max(14, min(26, 1190 // max(1, n_sw)))
            for j, (lbl, rgb) in enumerate(zip(it["labels"], it["rgbs"])):
                x = 15 + j * sw_w
                fill = tuple(int(np.clip(round(v), 0, 255)) for v in rgb)
                draw.rectangle([x, y + 98, x + sw_w - 2, y + 124], fill=fill, outline=(100, 100, 100))
                tc = (15, 23, 42) if (0.299 * fill[0] + 0.587 * fill[1] + 0.114 * fill[2]) > 145 else (255, 255, 255)
                draw.text((x + 4, y + 105), lbl, fill=tc)
            draw.line([(0, y + row_h - 1), (sheet_w, y + row_h - 1)], fill=(200, 200, 200))
        qa_path = qa_dir / "tome2_qa_flagged.png"
        sheet.save(qa_path)
        print(f"Saved QA sheet: {qa_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract Disney Princesses – Tome 2 PDF.")
    parser.add_argument("--pdf", default=str(DEFAULT_PDF))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--review-out", default=str(DEFAULT_REVIEW_OUT))
    parser.add_argument("--dpi", type=int, default=280)
    parser.add_argument("--qa-dir", default=None)
    args = parser.parse_args()
    extract_tome2(
        pdf_path=Path(args.pdf),
        out_path=Path(args.out),
        review_path=Path(args.review_out),
        dpi=args.dpi,
        qa_dir=Path(args.qa_dir) if args.qa_dir else None,
    )


if __name__ == "__main__":
    main()
