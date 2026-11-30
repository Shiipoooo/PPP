"""Color conversion, robust pixel sampling, and HTML review helpers."""

from __future__ import annotations

import base64
import html
from io import BytesIO
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from PIL import Image

# CIE D65 / 2-degree standard observer reference white
D65_WHITE_XYZ = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)

# IEC 61966-2-1 sRGB (D65) -> CIE XYZ transformation matrix
_SRGB_TO_XYZ_MATRIX = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)

_LAB_EPSILON = 216.0 / 24389.0  # (6/29)^3
_LAB_KAPPA = 24389.0 / 27.0     # (29/3)^3


def rgb_to_hex(rgb: Sequence[float] | np.ndarray) -> str:
    """Convert an RGB sequence (0..255) into an uppercase #RRGGBB hex string."""
    arr = np.asarray(rgb, dtype=np.float64)
    if arr.shape != (3,):
        raise ValueError(f"Expected 3 RGB components, got shape {arr.shape}")
    clamped = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
    return f"#{clamped[0]:02X}{clamped[1]:02X}{clamped[2]:02X}"


def srgb_to_lab(rgb: Sequence[float] | np.ndarray) -> list[float]:
    """Convert sRGB (0..255) to CIELAB [L*, a*, b*] (D65 / 2° observer), rounded to 2 decimals."""
    arr = np.asarray(rgb, dtype=np.float64)
    if arr.shape != (3,):
        raise ValueError(f"Expected 3 RGB components, got shape {arr.shape}")
    srgb = np.clip(arr / 255.0, 0.0, 1.0)

    # Linearize sRGB (IEC 61966-2-1)
    linear = np.where(
        srgb <= 0.04045,
        srgb / 12.92,
        ((srgb + 0.055) / 1.055) ** 2.4,
    )

    xyz = _SRGB_TO_XYZ_MATRIX @ linear
    rel = xyz / D65_WHITE_XYZ

    f = np.where(
        rel > _LAB_EPSILON,
        np.cbrt(rel),
        (_LAB_KAPPA * rel + 16.0) / 116.0,
    )

    L_star = 116.0 * f[1] - 16.0
    a_star = 500.0 * (f[0] - f[1])
    b_star = 200.0 * (f[1] - f[2])

    return [
        round(float(L_star), 2),
        round(float(a_star), 2),
        round(float(b_star), 2),
    ]


def sample_median_rgb(
    pixels: np.ndarray,
    trim_fraction: float = 0.15,
) -> np.ndarray:
    """Return robust median RGB from (N, 3) pixels after trimming Euclidean outliers."""
    arr = np.asarray(pixels, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 3 or arr.shape[0] == 0:
        raise ValueError(f"Expected non-empty (N, 3) pixel array, got {arr.shape}")

    med0 = np.median(arr, axis=0)
    if trim_fraction <= 0.0 or arr.shape[0] <= 5:
        return med0

    dists = np.linalg.norm(arr - med0, axis=1)
    keep_ratio = max(0.0, min(1.0, 1.0 - trim_fraction))
    cutoff = float(np.quantile(dists, keep_ratio))
    trimmed = arr[dists <= cutoff]

    if trimmed.shape[0] < 5:
        # Keep the 5 closest pixels if quantile tie/truncation was too aggressive
        order = np.argsort(dists)
        trimmed = arr[order[: min(5, arr.shape[0])]]

    return np.median(trimmed, axis=0)


def normalize_white_point(
    rgb: Sequence[float] | np.ndarray,
    paper_white: Sequence[float] | np.ndarray,
    target_white: float = 255.0,
) -> np.ndarray:
    """Scale RGB channels so measured paper_white maps to target_white, clamped to [0, 255]."""
    rgb_arr = np.asarray(rgb, dtype=np.float64)
    white_arr = np.asarray(paper_white, dtype=np.float64)
    if np.any(white_arr <= 0):
        raise ValueError(f"paper_white channels must be positive, got {white_arr}")
    scaled = rgb_arr * (target_white / white_arr)
    return np.clip(scaled, 0.0, 255.0)


def make_pen_entry(
    set_id: str,
    code: str,
    rgb: Sequence[float] | np.ndarray,
    tags: Iterable[str] | None = None,
    pen_id: str | None = None,
) -> dict:
    """Build a standardized pen dictionary matching the SPEC.md JSON schema."""
    clean_id = pen_id if pen_id is not None else f"{set_id}:{code.replace(' ', '')}"
    return {
        "id": clean_id,
        "code": code,
        "hex": rgb_to_hex(rgb),
        "lab": srgb_to_lab(rgb),
        "tags": list(tags) if tags is not None else [],
    }


def _pil_to_base64_png(image: Image.Image, max_size: int = 72) -> str:
    """Encode a PIL image as a base64 PNG data URI, resized cleanly for review HTML."""
    copy = image.convert("RGB")
    copy.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    buf = BytesIO()
    copy.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def generate_review_html(
    output_path: Path | str,
    title: str,
    entries: list[dict],
    subtitle: str = "",
) -> None:
    """Generate a self-contained HTML review table with original crop vs extracted hex swatch.

    Each entry dict expects:
      - code: str
      - id: str
      - hex: str
      - lab: list[float]
      - tags: list[str]
      - crop_image: PIL.Image.Image
      - note: optional str
    """
    out = Path(output_path)
    rows_html: list[str] = []

    for idx, item in enumerate(entries, start=1):
        img_uri = _pil_to_base64_png(item["crop_image"])
        code = html.escape(str(item["code"]))
        pen_id = html.escape(str(item["id"]))
        hex_val = html.escape(str(item["hex"]))
        lab = item["lab"]
        lab_str = f"{lab[0]:.2f}, {lab[1]:.2f}, {lab[2]:.2f}"
        tags = item.get("tags") or []
        tags_html = "".join(
            f'<span class="tag tag-{html.escape(t)}">{html.escape(t)}</span>'
            for t in tags
        )
        note = html.escape(str(item.get("note", "")))
        note_html = f'<div class="note">{note}</div>' if note else ""

        rows_html.append(
            f"""
            <tr>
              <td class="num">{idx}</td>
              <td class="crop"><img src="{img_uri}" alt="{code}" /></td>
              <td class="swatch-cell">
                <div class="swatch" style="background-color: {hex_val};"></div>
              </td>
              <td class="code-cell">
                <div class="code">{code}</div>
                <div class="pen-id">{pen_id}</div>
                {note_html}
              </td>
              <td class="mono">{hex_val}</td>
              <td class="mono">{lab_str}</td>
              <td>{tags_html or '<span class="muted">—</span>'}</td>
            </tr>
            """
        )

    subtitle_html = f"<p class='subtitle'>{html.escape(subtitle)}</p>" if subtitle else ""
    doc = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      color-scheme: light;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    }}
    body {{
      margin: 0;
      padding: 24px;
      background: #f8fafc;
      color: #0f172a;
    }}
    h1 {{
      margin: 0 0 6px;
      font-size: 1.5rem;
    }}
    .subtitle {{
      margin: 0 0 18px;
      color: #475569;
      font-size: 0.95rem;
    }}
    table {{
      width: 100%;
      max-width: 1080px;
      border-collapse: collapse;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      overflow: hidden;
    }}
    th, td {{
      padding: 8px 12px;
      border-bottom: 1px solid #e2e8f0;
      text-align: left;
      vertical-align: middle;
    }}
    th {{
      background: #f1f5f9;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: #475569;
      position: sticky;
      top: 0;
    }}
    .num {{
      color: #64748b;
      font-variant-numeric: tabular-nums;
      width: 40px;
    }}
    .crop img {{
      display: block;
      width: 64px;
      height: 64px;
      object-fit: contain;
      border: 1px solid #e2e8f0;
      border-radius: 6px;
      background: #ffffff;
    }}
    .swatch {{
      width: 64px;
      height: 64px;
      border-radius: 6px;
      border: 1px solid rgba(15, 23, 42, 0.18);
    }}
    .code {{
      font-weight: 700;
      font-size: 1rem;
    }}
    .pen-id {{
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.78rem;
      color: #64748b;
    }}
    .note {{
      margin-top: 2px;
      font-size: 0.75rem;
      color: #475569;
    }}
    .mono {{
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.88rem;
      white-space: nowrap;
    }}
    .tag {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      margin-right: 4px;
      background: #e2e8f0;
      color: #1e293b;
    }}
    .tag-metallic {{
      background: #fef3c7;
      color: #92400e;
    }}
    .tag-neon {{
      background: #fce7f3;
      color: #9d174d;
    }}
    .muted {{
      color: #94a3b8;
    }}
  </style>
</head>
<body>
  <h1>{html.escape(title)}</h1>
  {subtitle_html}
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Original</th>
        <th>Extrahiert</th>
        <th>Code / ID</th>
        <th>Hex</th>
        <th>CIELAB (L*, a*, b*)</th>
        <th>Tags</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>
</body>
</html>
"""
    out.write_text(doc, encoding="utf-8")
