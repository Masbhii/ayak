import pathlib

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
    assert int(res.typed.duplicated().sum()) >= 15
    assert int(res.typed["jumlah_penjualan"].isna().sum()) > 0
