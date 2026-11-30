"""Generate deterministic test fixtures with ground-truth defect counts (U1.1).

Outputs:
  api/tests/fixtures/berantakan.csv
  api/tests/fixtures/berantakan.truth.json
  api/tests/fixtures/bersih.csv
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def make_berantakan() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2026)

    base_n = 460
    headers = [
        "kode_transaksi",
        "nama",
        "kota",
        "tanggal",
        "harga",
        "skor",
        "catatan_kosong",
        "mata_uang",
    ]

    # Deterministic base rows (no accidental duplicates, clean values before defect injection)
    names_pool = [
        "Budi Santoso",
        "Siti Rahma",
        "Andi Wijaya",
        "Dewi Lestari",
        "Rudi Hartono",
        "Nadia Putri",
        "Fajar Nugroho",
        "Lina Kusuma",
    ]
    cities_clean = ["Bandung", "Surabaya", "Medan", "Makassar"]

    rows: list[list[str]] = []
    # Scores: tight normal around 50 (std 5), so 5 extreme outliers at 300+ are guaranteed outside 1.5*IQR
    scores = np.round(rng.normal(50.0, 4.0, base_n), 1)
    scores = np.clip(scores, 43.0, 57.0)

    for i in range(base_n):
        tx_id = f"TRX-{i + 1:05d}"
        nama = names_pool[i % len(names_pool)]
        kota = cities_clean[i % len(cities_clean)]
        day = (i % 27) + 1
        month = ((i // 27) % 12) + 1
        year = 2024 + (i // 324)
        tanggal = f"{day:02d}/{month:02d}/{year}"
        harga_val = round(float(rng.uniform(1000.0, 9000.0)), 2)
        harga = f"{harga_val:.2f}"
        skor = f"{scores[i]:.1f}"
        rows.append([tx_id, nama, kota, tanggal, harga, skor, "", "IDR"])

    # Defect 1: 12 whitespace values in 'nama' (indices 0..11, never duplicated)
    for i in range(12):
        rows[i][1] = f"  {rows[i][1]} " if i % 2 == 0 else f" {rows[i][1]}"

    # Defect 2: case variants in 'kota' (indices 20..69: 25 'Jakarta', 15 'jakarta', 10 'JAKARTA ')
    # Note: 'JAKARTA ' also adds 10 whitespace cells in 'kota'
    for i in range(20, 45):
        rows[i][2] = "Jakarta"
    for i in range(45, 60):
        rows[i][2] = "jakarta"
    for i in range(60, 70):
        rows[i][2] = "JAKARTA "

    # Defect 3: mixed date formats in 'tanggal' (indices 80..139 -> 60 ISO 'YYYY-MM-DD' vs rest 'DD/MM/YYYY')
    for i in range(80, 140):
        day = (i % 27) + 1
        month = ((i // 27) % 12) + 1
        year = 2024 + (i // 324)
        rows[i][3] = f"{year}-{month:02d}-{day:02d}"

    # Defect 4: mixed number formats in 'harga' (indices 150..209 -> 60 EU '1.234,56' vs rest US '1234.56')
    for i in range(150, 210):
        val = round(float(rng.uniform(1000.0, 9000.0)), 2)
        whole, frac = f"{val:,.2f}".split(".")
        rows[i][4] = f"{whole.replace(',', '.')},{frac}"

    # Defect 5: ~8% missing in 'skor' (37 rows at indices 220..256)
    for i in range(220, 257):
        rows[i][5] = ""

    # Defect 6: 5 extreme outliers in 'skor' (indices 260..264)
    for idx, val in zip(range(260, 265), [310.0, 345.0, 380.0, 415.0, 450.0], strict=True):
        rows[idx][5] = f"{val:.1f}"

    # Defect 7: 37 exact duplicate rows copied from clean rows (indices 300..336)
    dup_source = [list(rows[i]) for i in range(300, 337)]
    rows.extend(dup_source)

    # Defect 8: 3 completely empty rows inserted in the middle (index 280) so they are NOT trailing footers
    empty_row = [""] * len(headers)
    for _ in range(3):
        rows.insert(280, list(empty_row))

    csv_path = FIXTURES_DIR / "berantakan.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)

    truth = {
        "totalRows": len(rows),
        "totalColumns": len(headers),
        "duplicates": 37,
        "emptyColumns": ["catatan_kosong"],
        "emptyRows": 3,
        "constantColumns": ["mata_uang"],
        "idLikeColumns": ["kode_transaksi"],
        "whitespace": {
            "nama": 12,
            "kota": 10,
        },
        "caseVariants": {
            "kota": {
                "groups": 1,
                "rows": 50,
                "variants": {"Jakarta": 25, "jakarta": 15, "JAKARTA": 10},
            }
        },
        "mixedDateFormats": {
            "tanggal": 60,
        },
        "mixedNumberFormats": {
            "harga": 60,
        },
        "missingSkor": 37,
        "outliers": {
            "skor": 5,
        },
    }
    truth_path = FIXTURES_DIR / "berantakan.truth.json"
    truth_path.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")


def make_bersih() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(77)
    n = 200
    headers = ["tanggal", "wilayah", "produk", "unit", "pendapatan"]
    regions = ["Jakarta", "Bandung", "Surabaya", "Medan"]
    products = ["Kopi", "Teh", "Gula", "Susu"]

    rows: list[list[str]] = []
    for i in range(n):
        day = (i % 28) + 1
        month = ((i // 28) % 12) + 1
        year = 2024
        unit = int(rng.integers(10, 40))
        rev = unit * int(rng.integers(20000, 35000))
        rows.append(
            [
                f"{year}-{month:02d}-{day:02d}",
                regions[i % len(regions)],
                products[(i // 4) % len(products)],
                str(unit),
                str(rev),
            ]
        )

    csv_path = FIXTURES_DIR / "bersih.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


if __name__ == "__main__":
    make_berantakan()
    make_bersih()
    print("Generated berantakan.csv, berantakan.truth.json, and bersih.csv")
