"""Generate synthetic transaction report fixture mirroring real-world export quirks (R8).

100% synthetic — contains NO real personal data (PII).
Outputs:
  api/tests/fixtures/transaksi.csv
  api/tests/fixtures/transaksi.truth.json
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def make_transaksi() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1101)

    n = 442
    headers = [
        "Order Date",
        "Order Time",
        "Order Number",
        "Transaction",
        "Transaction Type",
        "Product Name",
        "Order Type",
        "Source",
        "Status",
        "Currency",
        "Order Price",
        "Trigger Price",
        "Quantity",
        "Fees",
        "Taxes",
        "Total Amount",
        "Paid From",
        "Paid To",
        "TP",
        "SL",
        "USD-IDR Conversion Rate*",
    ]

    # Spread 442 transactions across 35 months (2023-07 to 2026-05)
    all_months = pd.date_range("2023-07-01", periods=35, freq="MS")
    # Build deterministic dates across the 35 months
    dates: list[pd.Timestamp] = []
    for i in range(n):
        m = all_months[i % len(all_months)]
        day = (i % 27) + 1
        dates.append(m + pd.Timedelta(days=day - 1))
    dates.sort()

    # Order numbers: 433 unique large integers out of 442 (9 shared pocket batch IDs)
    order_nums = [10_200_000 + i * 173 for i in range(n)]
    for j in range(1, 10):
        order_nums[40 + j] = order_nums[40]

    # Currency: 408 IDR, 34 USD
    currencies = ["IDR"] * 408 + ["USD"] * 34
    rng.shuffle(currencies)

    # Source: 3 values + 151 empty (34.2%). Dominant source ('PT Sumber Utama') ~65% of total_amount.
    # Indices: 0..259 -> PT Sumber Utama (260 rows), 260..279 -> PT Sumber Kedua (20 rows),
    # 280..290 -> PT Sumber Ketiga (11 rows), 291..441 -> "" (151 rows).
    sources = ["PT Sumber Utama"] * 260 + ["PT Sumber Kedua"] * 20 + ["PT Sumber Ketiga"] * 11 + [""] * 151

    # Calibrate total_amount so PT Sumber Utama is ~65% of ALL rows, empty source ~30%, others ~5%
    total_amounts: list[float] = []
    for src in sources:
        if src == "PT Sumber Utama":
            total_amounts.append(round(float(rng.uniform(480_000, 520_000)), 2))  # ~130M
        elif src == "":
            total_amounts.append(round(float(rng.uniform(370_000, 420_000)), 2))  # ~60M
        else:
            total_amounts.append(round(float(rng.uniform(280_000, 350_000)), 2))  # ~10M

    # Fees: sparse (88 rows across 14/35 months; early filled months near 0.01, later ~4500)
    active_fee_months = set(
        all_months[:2].strftime("%Y-%m").tolist() + all_months[23:].strftime("%Y-%m").tolist()
    )
    fees: list[str] = [""] * n
    taxes: list[str] = [""] * n
    fee_filled = 0
    tax_paired = 0
    for i in range(n):
        ym = dates[i].strftime("%Y-%m")
        if ym in active_fee_months and fee_filled < 88:
            if ym in set(all_months[:2].strftime("%Y-%m")):
                f_val = 0.01
            else:
                f_val = round(float(rng.uniform(4200, 4800)), 2)
            fees[i] = f"{f_val:g}"
            fee_filled += 1
            if tax_paired < 65:
                taxes[i] = f"{round(f_val * 0.11, 4):g}"
                tax_paired += 1

    # Quantities: mixed asset scales (0.001 up to 181288 -> max/median > 1000)
    quantities: list[float] = []
    for i in range(n):
        if i % 25 == 0:
            quantities.append(round(float(rng.uniform(50_000, 181_288)), 2))
        else:
            quantities.append(round(float(rng.uniform(0.01, 5.0)), 4))

    rows: list[list[str]] = []
    for i in range(n):
        dt_str = dates[i].strftime("%a, %b %d, %Y")
        tm_str = f"{(i * 3) % 24:02d}:{(i * 7) % 60:02d}:{(i * 11) % 60:02d}"
        tx = "Asset A" if sources[i] else "Transfer"
        tx_type = "BUY" if i % 2 == 0 else "SELL"
        prod = "ITEM-1" if i % 3 == 0 else ("ITEM-2" if i % 3 == 1 else "ITEM-3")
        # Order Type: constant 'MARKET' on 260 rows, empty on 182 rows
        order_type = "MARKET" if sources[i] == "PT Sumber Utama" else ""
        status = "SUCCESS" if i % 15 != 0 else "CANCELLED"
        price = round(float(rng.uniform(15_000, 50_000)), 2)
        conv = "15500" if currencies[i] == "USD" else ""
        rows.append(
            [
                dt_str,
                tm_str,
                str(order_nums[i]),
                tx,
                tx_type,
                prod,
                order_type,
                sources[i],
                status,
                currencies[i],
                f"{price:g}",
                "",  # Trigger Price (100% empty)
                f"{quantities[i]:g}",
                fees[i],
                taxes[i],
                f"{total_amounts[i]:g}",
                "Kas Utama",
                "Rekening Tujuan" if not sources[i] else "",
                "",  # TP (100% empty)
                "",  # SL (100% empty)
                conv,
            ]
        )

    csv_path = FIXTURES_DIR / "transaksi.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        # 7 synthetic preamble lines
        writer.writerow(["Name:", "Nama Contoh"])
        writer.writerow(["Address:", "Kota Contoh, Indonesia"])
        writer.writerow(["Email:", "contoh.pengguna@example.invalid"])
        writer.writerow(["Report Period:", "Sat, Jul 01, 2023 - Sun, May 31, 2026"])
        writer.writerow([])
        writer.writerow(["Transaction History Report"])
        writer.writerow([])
        writer.writerow(headers)
        writer.writerows(rows)
        # 3 trailing blank/footnote lines
        writer.writerow([""] * len(headers))
        writer.writerow([""] * len(headers))
        writer.writerow(
            [
                "*USD-IDR conversion rate: synthetic reference rate for testing report footer trimming.",
                *([""] * (len(headers) - 1)),
            ]
        )

    # Compute ground truth directly from generated values
    total_all = sum(total_amounts)
    utama_sum = sum(v for s, v in zip(sources, total_amounts, strict=True) if s == "PT Sumber Utama")
    empty_src_sum = sum(v for s, v in zip(sources, total_amounts, strict=True) if s == "")

    truth = {
        "rows": n,
        "columns": len(headers),
        "idColumns": ["order_number"],
        "emptyColumns": ["trigger_price", "tp", "sl"],
        "constantColumns": ["order_type", "paid_from", "usd_idr_conversion_rate"],
        "currencyCounts": {"IDR": 408, "USD": 34},
        "sourceEmptyRows": 151,
        "sourceTopShare": round(utama_sum / total_all, 4),
        "sourceEmptyShare": round(empty_src_sum / total_all, 4),
        "derivedPair": ["fees", "taxes"],
        "derivedRatio": 0.11,
        "highDispersionColumns": ["quantity"],
        "feesFilledRows": fee_filled,
    }
    truth_path = FIXTURES_DIR / "transaksi.truth.json"
    truth_path.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    make_transaksi()
    print("Generated transaksi.csv and transaksi.truth.json")
