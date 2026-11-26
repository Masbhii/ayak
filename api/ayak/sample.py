from __future__ import annotations

import pathlib

SAMPLE_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "sample_penjualan.csv"


def load_sample_bytes() -> bytes:
    """Read the bundled sample CSV bytes from disk."""
    return SAMPLE_PATH.read_bytes()
