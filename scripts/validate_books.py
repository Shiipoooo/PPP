"""Automated validation checks for Phase 3 book data extraction outputs."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "public" / "data"
MANIFEST_PATH = DATA_DIR / "manifest.json"
HEX_RE = re.compile(r"^#[0-9A-F]{6}$")

LABEL_ORDER = list("1234567890abcdefghijklmnopqrstuvwxyz")
LABEL_INDEX = {ch: idx for idx, ch in enumerate(LABEL_ORDER)}

EXPECTED_BOOKS = {
    "disney-princesses": 100,
    "disney-princesses-tome-2": 74,
    "petites-poupees": 40,
}

REQUIRED_REVIEWS = [
    ROOT_DIR / "review_disney-princesses-tome-2.html",
]

OPTIONAL_REVIEWS = [
    ROOT_DIR / "review_disney-princesses.html",
    ROOT_DIR / "review_petites-poupees.html",
]


def _load_json(path: Path) -> dict:
    assert path.exists(), f"Missing file: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def _labels_of(book: dict, motif_number: int) -> list[str]:
    motif = next(m for m in book["motifs"] if m["number"] == motif_number)
    return [s["label"] for s in motif["swatches"]]


def _swatch_map(book: dict, motif_number: int) -> dict[str, dict]:
    motif = next(m for m in book["motifs"] if m["number"] == motif_number)
    return {s["label"]: s for s in motif["swatches"]}


def validate_all() -> None:
    manifest = _load_json(MANIFEST_PATH)
    assert manifest.get("version") == 1, f"Unexpected manifest version: {manifest.get('version')}"
    books = manifest.get("books", [])
    assert len(books) == len(EXPECTED_BOOKS), (
        f"Expected {len(EXPECTED_BOOKS)} books in manifest, got {len(books)}"
    )

    books_by_id: dict[str, dict] = {}

    for entry in books:
        book_id = entry["id"]
        expected_count = EXPECTED_BOOKS[book_id]
        assert entry["motifCount"] == expected_count, (
            f"Manifest motifCount mismatch for {book_id}: {entry['motifCount']} != {expected_count}"
        )

        book_file = DATA_DIR / entry["file"]
        data = _load_json(book_file)
        assert data["id"] == book_id
        assert data["title"] == entry["title"]

        motifs = data["motifs"]
        assert len(motifs) == expected_count, (
            f"Motif count mismatch in {book_file}: {len(motifs)} != {expected_count}"
        )

        has_spreads = any("endNumber" in m for m in motifs)
        if has_spreads:
            covered_pages: list[int] = []
            for motif in motifs:
                num = motif["number"]
                end_num = motif.get("endNumber")
                if end_num is not None:
                    assert end_num == num + 1, (
                        f"Expected endNumber == {num + 1} in {book_id} #{num}, got {end_num}"
                    )
                    covered_pages.extend([num, end_num])
                else:
                    covered_pages.append(num)
            assert covered_pages == list(range(1, 101)), (
                f"Expected contiguous page coverage 1..100 in {book_id}"
            )
        else:
            for idx, motif in enumerate(motifs, start=1):
                assert motif["number"] == idx, (
                    f"Expected motif number {idx} in {book_id}, got {motif['number']}"
                )

        for motif in motifs:
            idx = motif["number"]
            is_spread = motif.get("endNumber") is not None
            swatches = motif["swatches"]
            min_sw = 20 if is_spread else 10
            max_sw = 75 if is_spread else 46
            assert min_sw <= len(swatches) <= max_sw, (
                f"Implausible swatch count for {book_id} #{idx}: {len(swatches)}"
            )
            assert swatches[0]["label"] == "1", (
                f"Expected first swatch label '1' in {book_id} #{idx}, got '{swatches[0]['label']}'"
            )
            assert swatches[0]["hex"] == "#000000", (
                f"Expected first swatch hex '#000000' in {book_id} #{idx}, got '{swatches[0]['hex']}'"
            )
            assert isinstance(swatches[0]["lab"], list) and len(swatches[0]["lab"]) == 3 and all(v == 0 for v in swatches[0]["lab"]), (
                f"Expected first swatch lab [0, 0, 0] in {book_id} #{idx}, got {swatches[0]['lab']}"
            )

            seen_labels: set[str] = set()
            prev_order_idx = -1
            in_special = False

            for sw in swatches:
                lbl = sw["label"]
                assert isinstance(lbl, str) and len(lbl.strip()) >= 1, (
                    f"Empty label in {book_id} #{idx}"
                )
                assert lbl not in seen_labels, f"Duplicate label '{lbl}' in {book_id} #{idx}"
                seen_labels.add(lbl)

                if book_id == "disney-princesses-tome-2":
                    if lbl in LABEL_INDEX:
                        assert not in_special, (
                            f"Prefix label '{lbl}' after special symbol in {book_id} #{idx}"
                        )
                        order_idx = LABEL_INDEX[lbl]
                        assert order_idx > prev_order_idx, (
                            f"Non-monotone label order in {book_id} #{idx}: '{lbl}' after index {prev_order_idx}"
                        )
                        prev_order_idx = order_idx
                    else:
                        in_special = True
                else:
                    assert lbl in LABEL_INDEX, f"Invalid label '{lbl}' in {book_id} #{idx}"
                    order_idx = LABEL_INDEX[lbl]
                    assert order_idx > prev_order_idx, (
                        f"Non-monotone label order in {book_id} #{idx}: '{lbl}' after index {prev_order_idx}"
                    )
                    prev_order_idx = order_idx

                assert HEX_RE.match(sw["hex"]), f"Invalid hex for {book_id} #{idx}:{lbl}: {sw['hex']}"
                lab = sw["lab"]
                assert isinstance(lab, list) and len(lab) == 3, (
                    f"Invalid lab for {book_id} #{idx}:{lbl}: {lab}"
                )
                assert all(isinstance(v, (int, float)) and math.isfinite(v) for v in lab), (
                    f"Non-finite lab for {book_id} #{idx}:{lbl}: {lab}"
                )
                assert 0.0 <= lab[0] <= 100.0, (
                    f"Out-of-range L* for {book_id} #{idx}:{lbl}: {lab[0]}"
                )

        books_by_id[book_id] = data

    # Spot-checks for Disney Princesses edge-case motifs
    dp = books_by_id["disney-princesses"]
    assert _labels_of(dp, 1) == list("1234567890abcdefghijkmnp"), f"DP #1: {_labels_of(dp, 1)}"
    assert _labels_of(dp, 2) == list("1234567890abcdefghjkmnpq"), f"DP #2: {_labels_of(dp, 2)}"
    assert _labels_of(dp, 3) == list("1234567890abcdefhjkmn"), f"DP #3: {_labels_of(dp, 3)}"
    assert _labels_of(dp, 27) == list("1234567890abcdefghjkm"), f"DP #27: {_labels_of(dp, 27)}"
    assert _labels_of(dp, 83) == list("1234567890abcdefghjkmnpq"), f"DP #83: {_labels_of(dp, 83)}"
    assert _labels_of(dp, 100) == list("1234567890abcefhjkm"), f"DP #100: {_labels_of(dp, 100)}"

    # Spot-check Motiv 83 (PDF p. 86) colors weren't corrupted by text underneath
    m83 = _swatch_map(dp, 83)
    assert m83["1"]["lab"][0] < 25.0, f"DP #83 swatch '1' should be black, got L*={m83['1']['lab'][0]}"
    assert m83["f"]["lab"][2] > 40.0, f"DP #83 swatch 'f' should be yellow, got b*={m83['f']['lab'][2]}"

    # Spot-checks for Petites Poupées (blank white box excluded, near-white swatches included)
    pp = books_by_id["petites-poupees"]
    assert _labels_of(pp, 1) == list("123456789abcdefghijklmnopqrstu"), f"PP #1: {_labels_of(pp, 1)}"
    assert _labels_of(pp, 2) == list("123456789abcdefghijklmnop"), f"PP #2: {_labels_of(pp, 2)}"
    assert _labels_of(pp, 20) == list("123456789abcdefghijkl"), f"PP #20: {_labels_of(pp, 20)}"
    assert _labels_of(pp, 40) == list("123456789abcdefg"), f"PP #40: {_labels_of(pp, 40)}"

    assert _swatch_map(pp, 2)["l"]["lab"][0] > 85.0, "PP #2 near-white swatch 'l' missing or dark"
    assert _swatch_map(pp, 20)["d"]["lab"][0] > 85.0, "PP #20 near-white swatch 'd' missing or dark"

    # Spot-checks for Disney Princesses – Tome 2 (double-page spreads + special symbols)
    dp2 = books_by_id["disney-princesses-tome-2"]
    dp2_by_num = {m["number"]: m for m in dp2["motifs"]}
    assert dp2_by_num[1].get("endNumber") == 2, "DP2 #1 should be spread 1–2"
    assert "endNumber" not in dp2_by_num[3], "DP2 #3 should be single page"
    assert "endNumber" not in dp2_by_num[4], "DP2 #4 should be single page"
    assert dp2_by_num[5].get("endNumber") == 6, "DP2 #5 should be spread 5–6"
    assert dp2_by_num[99].get("endNumber") == 100, "DP2 #99 should be spread 99–100"
    assert _labels_of(dp2, 3) == list("1234567890abcdefhkmnpqrt"), f"DP2 #3: {_labels_of(dp2, 3)}"
    assert len(dp2_by_num[1]["swatches"]) >= 50, f"DP2 #1-2 expected >=50 swatches, got {len(dp2_by_num[1]['swatches'])}"
    assert "z" in _labels_of(dp2, 1) and "#" in _labels_of(dp2, 1), "DP2 #1-2 missing expected z / # labels"
    sw1 = _swatch_map(dp2, 1)["1"]["lab"]
    assert sw1[0] < 55.0 and abs(sw1[1]) < 5.0 and abs(sw1[2]) < 5.0, (
        f"DP2 #1-2 swatch '1' should be dark/neutral gray, got {sw1}"
    )

    # Review HTML files exist and contain embedded strip previews
    for review_file in REQUIRED_REVIEWS:
        assert review_file.exists() and review_file.stat().st_size > 10_000, (
            f"Missing or empty review file: {review_file}"
        )
    for review_file in OPTIONAL_REVIEWS:
        if review_file.exists():
            assert review_file.stat().st_size > 10_000, f"Empty optional review file: {review_file}"

    print(
        "All book validation checks passed "
        "(disney-princesses: 100, disney-princesses-tome-2: 74, petites-poupees: 40)."
    )


if __name__ == "__main__":
    validate_all()
