"""Deterministic sample dataset: python scripts/make_sample.py > data/sample_penjualan.csv"""

import sys

import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
produk = {
    "Kopi Arabika 250g": 68_000,
    "Kopi Robusta 250g": 45_000,
    "Teh Melati 100g": 22_000,
    "Gula Aren 500g": 31_000,
    "Madu Hutan 350ml": 95_000,
    "Minyak Kelapa 500ml": 38_000,
    "Beras Pandan Wangi 5kg": 78_000,
    "Sambal Roa 180g": 29_000,
    "Keripik Tempe 150g": 18_000,
    "Cokelat Batang 80g": 26_000,
}
wilayah = ["Jakarta", "Bandung", "Surabaya", "Medan", "Makassar"]
bobot_wilayah = [0.32, 0.22, 0.2, 0.14, 0.12]
n = 1200
tgl = pd.to_datetime("2023-01-01") + pd.to_timedelta(rng.integers(0, 730, n), unit="D")
nama = rng.choice(list(produk), n)
df = (
    pd.DataFrame(
        {
            "produk": nama,
            "wilayah": rng.choice(wilayah, n, p=bobot_wilayah),
            "tanggal": tgl,
            "jumlah_penjualan": [
                int(produk[p] * rng.integers(1, 40) * (1 + 0.25 * np.sin(d.month / 12 * 2 * np.pi)))
                for p, d in zip(nama, tgl, strict=True)
            ],
        }
    )
    .sort_values("tanggal")
    .reset_index(drop=True)
)
df["tanggal"] = df["tanggal"].dt.strftime("%d/%m/%Y")  # Indonesian format on purpose
df.loc[rng.choice(n, 25, replace=False), "jumlah_penjualan"] = np.nan  # realistic gaps
df.loc[rng.choice(n, 5, replace=False), "wilayah"] = np.nan
df = pd.concat([df, df.sample(15, random_state=1)]).sort_index(kind="stable")  # duplicate rows to clean
df["jumlah_penjualan"] = df["jumlah_penjualan"].astype("Int64")
df.to_csv(sys.stdout, index=False, lineterminator="\n")
