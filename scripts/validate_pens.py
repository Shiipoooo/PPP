"""Automated validation checks for Phase 2 pen data extraction outputs."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "public" / "data"
MANIFEST_PATH = DATA_DIR / "manifest.json"
HEX_RE = re.compile(r"^#[0-9A-F]{6}$")

EXPECTED_COUNTS = {
    "infiart-240": 240,
    "languo-90": 90,
    "ohuhu-120": 120,
    "funnastic-24": 24,
    "guangna-288": 288,
}

EXPECTED_REVIEWS = [
    ROOT_DIR / "review_infiart.html",
    ROOT_DIR / "review_languo.html",
    ROOT_DIR / "review_ohuhu.html",
    ROOT_DIR / "review_funnastic.html",
    ROOT_DIR / "review_guangna.html",
]


def _load_json(path: Path) -> dict:
    assert path.exists(), f"Missing file: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def validate_all() -> None:
    manifest = _load_json(MANIFEST_PATH)
    assert manifest.get("version") == 1, f"Unexpected manifest version: {manifest.get('version')}"
    pen_sets = manifest.get("penSets", [])
    assert len(pen_sets) == len(EXPECTED_COUNTS), (
        f"Expected {len(EXPECTED_COUNTS)} penSets in manifest, got {len(pen_sets)}"
    )

    sets_by_id: dict[str, dict[str, dict]] = {}

    for entry in pen_sets:
        set_id = entry["id"]
        expected_count = EXPECTED_COUNTS[set_id]
        assert entry["count"] == expected_count, (
            f"Manifest count mismatch for {set_id}: {entry['count']} != {expected_count}"
        )

        pen_file = DATA_DIR / entry["file"]
        data = _load_json(pen_file)
        assert data["id"] == set_id
        assert data["name"] == entry["name"]

        pens = data["pens"]
        assert len(pens) == expected_count, (
            f"Pen count mismatch in {pen_file}: {len(pens)} != {expected_count}"
        )

        seen_ids: set[str] = set()
        by_code: dict[str, dict] = {}

        for pen in pens:
            pen_id = pen["id"]
            assert pen_id not in seen_ids, f"Duplicate pen.id: {pen_id}"
            seen_ids.add(pen_id)

            assert HEX_RE.match(pen["hex"]), f"Invalid hex for {pen_id}: {pen['hex']}"
            lab = pen["lab"]
            assert isinstance(lab, list) and len(lab) == 3, f"Invalid lab for {pen_id}: {lab}"
            assert all(isinstance(v, (int, float)) and math.isfinite(v) for v in lab), (
                f"Non-finite lab for {pen_id}: {lab}"
            )
            assert 0.0 <= lab[0] <= 100.0, f"Out-of-range L* for {pen_id}: {lab[0]}"
            assert isinstance(pen["tags"], list), f"Invalid tags for {pen_id}"

            by_code[pen["code"]] = pen

        sets_by_id[set_id] = by_code

    # Spot-check Ohuhu white-point & upper-right mask sampling
    ohuhu = sets_by_id["ohuhu-120"]
    for pale_code in ("R23", "YG00", "101"):
        L_val = ohuhu[pale_code]["lab"][0]
        assert L_val > 75.0, f"Ohuhu pale swatch {pale_code} too dark (L*={L_val}), black half leak?"
    assert ohuhu["120"]["lab"][0] < 25.0, f"Ohuhu 120 should be dark, got L*={ohuhu['120']['lab'][0]}"
    assert ohuhu["CG121"]["lab"][0] < 50.0, f"Ohuhu CG121 should be dark, got L*={ohuhu['CG121']['lab'][0]}"

    # Spot-check Infiart tags & extremes
    infiart = sets_by_id["infiart-240"]
    assert infiart["S 119"]["lab"][0] < 25.0, f"Infiart S 119 should be dark, got L*={infiart['S 119']['lab'][0]}"
    assert infiart["W 01"]["lab"][0] > 95.0, f"Infiart W 01 should be near white, got L*={infiart['W 01']['lab'][0]}"
    for idx in range(1, 13):
        m_code = f"M {idx:02d}"
        assert "metallic" in infiart[m_code]["tags"], f"Missing metallic tag on {m_code}"
    for code, pen in infiart.items():
        prefix = code.split()[0]
        if prefix in {"F", "FP"}:
            assert "neon" in pen["tags"], f"Missing neon tag on {code}"

    # Spot-check Languo extremes
    languo = sets_by_id["languo-90"]
    assert languo["BG-117"]["lab"][0] < 25.0, f"Languo BG-117 should be dark, got L*={languo['BG-117']['lab'][0]}"
    assert languo["BG-111"]["lab"][0] > 90.0, f"Languo BG-111 should be near white, got L*={languo['BG-111']['lab'][0]}"

    # Spot-check Funnastic extremes
    funnastic = sets_by_id["funnastic-24"]
    assert funnastic["626"]["lab"][0] > 85.0, f"Funnastic 626 should be light, got L*={funnastic['626']['lab'][0]}"
    assert funnastic["672"]["lab"][0] < 40.0, f"Funnastic 672 should be dark brown, got L*={funnastic['672']['lab'][0]}"

    # Spot-check Guangna extremes
    guangna = sets_by_id["guangna-288"]
    assert guangna["600"]["lab"][0] > 97.0, f"Guangna 600 should be white, got L*={guangna['600']['lab'][0]}"
    assert guangna["611"]["lab"][0] < 15.0, f"Guangna 611 should be black, got L*={guangna['611']['lab'][0]}"
    assert guangna["760"]["lab"][1] > 60.0, f"Guangna 760 should be vivid red, got a*={guangna['760']['lab'][1]}"

    # Review HTML files exist and are non-empty
    for review_file in EXPECTED_REVIEWS:
        assert review_file.exists() and review_file.stat().st_size > 1024, (
            f"Missing or empty review file: {review_file}"
        )

    print("All Phase 2 pen validation checks passed (240 + 90 + 120 + 24 + 288 = 762 pens).")


if __name__ == "__main__":
    validate_all()
