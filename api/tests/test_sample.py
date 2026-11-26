import pathlib

from ayak.cleaner import CleaningOptions, apply_cleaning
from ayak.loader import load_csv

SAMPLE = pathlib.Path(__file__).parent.parent / "data" / "sample_penjualan.csv"


def test_sample_dataset_loads_cleanly_and_has_things_to_clean() -> None:
    res = load_csv(SAMPLE.read_bytes())
    assert res.types == {
        "produk": "categorical",
        "wilayah": "categorical",
        "tanggal": "datetime",
        "jumlah_penjualan": "numeric",
    }
    assert not [w for w in res.warnings if w["code"] in ("DATE_FORMAT_AMBIGUOUS", "VALUES_COERCED")]
    cleaned = apply_cleaning(res.typed, CleaningOptions(drop_duplicates=True), res.types)
    assert cleaned.report["duplicatesRemoved"] >= 15
    assert res.typed["jumlah_penjualan"].isna().sum() > 0
