import json
import random

import pandas as pd
import pytest

from ayak.errors import AppError
from ayak.loader import (
    MAX_BYTES,
    LoadResult,
    infer_decimal,
    load_csv,
    normalize_columns,
    parse_number,
    reinfer,
)
from ayak.serialize import preview_records


def csv_bytes(text: str, enc: str = "utf-8") -> bytes:
    return text.encode(enc)


def test_normalizes_column_names_and_keeps_originals() -> None:
    names, mapping = normalize_columns([" Product Name ", "product_name", "PRODUK", "Harga (Rp)", ""])
    assert names == ["product_name", "product_name_2", "produk", "harga_rp", "kolom_5"]
    assert mapping["product_name"] == "Product Name"


def test_latin1_file_is_decoded_not_crashed() -> None:
    res = load_csv(csv_bytes("nama,kota\nJosé,São Paulo\nMaría,Bogotá\n", "latin-1"))
    assert res.meta["encoding"] in ("cp1252", "latin-1")
    assert res.raw["nama"].iloc[0] == "José"


def test_semicolon_delimiter_defaults_to_decimal_comma() -> None:
    res = load_csv(csv_bytes("produk;harga\nA;1,5\nB;2,25\nC;3\n"))
    assert res.meta["delimiter"] == ";"
    assert res.types["harga"] == "numeric"
    assert list(res.typed["harga"]) == [1.5, 2.25, 3.0]


def test_european_number_format() -> None:
    res = load_csv(csv_bytes("item;total\nA;1.234,56\nB;10.000,5\nC;7,25\n"))
    assert res.types["total"] == "numeric"
    assert list(res.typed["total"]) == [1234.56, 10000.5, 7.25]


def test_us_number_format() -> None:
    res = load_csv(csv_bytes('item,total\nA,"1,234.56"\nB,"10,000.5"\nC,7.25\n'))
    assert list(res.typed["total"]) == [1234.56, 10000.5, 7.25]


def test_indonesian_dates_day_first_without_warning_when_unambiguous() -> None:
    res = load_csv(csv_bytes("tgl,jumlah\n15/01/2024,1\n20/02/2024,2\n03/03/2024,3\n"))
    assert res.types["tgl"] == "datetime"
    assert res.typed["tgl"].iloc[0] == pd.Timestamp("2024-01-15")
    assert not [w for w in res.warnings if w["code"] == "DATE_FORMAT_AMBIGUOUS"]


def test_ambiguous_dates_default_day_first_and_warn() -> None:
    res = load_csv(csv_bytes("tgl,jumlah\n01/02/2024,1\n03/04/2024,2\n05/06/2024,3\n"))
    assert res.typed["tgl"].iloc[0] == pd.Timestamp("2024-02-01")
    assert any(w["code"] == "DATE_FORMAT_AMBIGUOUS" for w in res.warnings)


def test_iso_dates() -> None:
    res = load_csv(csv_bytes("d,v\n2024-01-15,1\n2024-02-20,2\n"))
    assert res.types["d"] == "datetime"


def test_leading_zero_ids_stay_text() -> None:
    res = load_csv(csv_bytes("kode,v\n00123,1\n00456,2\n00789,3\n"))
    assert res.types["kode"] == "categorical"
    assert res.typed["kode"].iloc[0] == "00123"


def test_na_tokens_become_missing() -> None:
    res = load_csv(csv_bytes("a,b\n1,x\nN/A,y\n,z\n3,-\n"))
    assert int(res.raw["a"].isna().sum()) == 2 and int(res.raw["b"].isna().sum()) == 1


def test_single_column_file() -> None:
    res = load_csv(csv_bytes("nilai\n1\n2\n3\n"))
    assert res.meta["columns"] == 1 and res.types["nilai"] == "numeric"


def test_all_empty_column_is_flagged() -> None:
    res = load_csv(csv_bytes("a,b\n1,\n2,\n"))
    assert any(w["code"] == "EMPTY_COLUMN" and w["column"] == "b" for w in res.warnings)


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"", "EMPTY_FILE"),
        (b"   \n", "EMPTY_FILE"),
        (b"a,b\n", "NO_DATA_ROWS"),
        (b"\x00\x01\x02binary", "NOT_CSV"),
        (b"a,b\n1,2,3,4\n5\n", "CSV_PARSE_FAILED"),
    ],
)
def test_bad_files_raise_friendly_errors(payload: bytes, code: str) -> None:
    with pytest.raises(AppError) as e:
        load_csv(payload)
    assert e.value.code == code


def test_infer_decimal_and_parse_number_edges() -> None:
    assert infer_decimal(["1.234.567"], ".") == (",", False)
    assert infer_decimal(["1.234"], ",") == (",", True)  # ambiguous -> default + flag
    assert parse_number("Rp 1.250.000", ",") == 1250000.0
    assert parse_number("-12,5%", ",") == -12.5
    assert parse_number("2024.01.15", ",") is None  # not a valid thousands grouping
    assert parse_number("abc", ".") is None


def test_preview_is_json_serializable() -> None:
    res = load_csv(csv_bytes("tgl,v,k\n2024-01-15,1.5,a\n2024-01-16,,b\n"))
    json.dumps(preview_records(res.typed))  # must not raise (NaN/NaT/numpy types)


# ---------- Phase 2 extended edge-case tests ----------


def test_utf8_bom_has_no_artifact_in_header() -> None:
    raw = b"\xef\xbb\xbfproduk,jumlah\nKopi,10\nTeh,20\n"
    res = load_csv(raw)
    assert list(res.raw.columns) == ["produk", "jumlah"]
    assert res.original_names["produk"] == "produk"


def test_wide_file_60_columns() -> None:
    headers = ",".join(f"col_{i}" for i in range(60))
    row = ",".join(str(i) for i in range(60))
    res = load_csv(csv_bytes(f"{headers}\n{row}\n"))
    assert res.meta["columns"] == 60
    assert len(res.typed.columns) == 60


def test_duplicate_headers_get_unique_normalized_names() -> None:
    res = load_csv(csv_bytes("Nama,nama,NAMA\nA,B,C\n"))
    assert list(res.raw.columns) == ["nama", "nama_2", "nama_3"]
    assert res.original_names == {"nama": "Nama", "nama_2": "nama", "nama_3": "NAMA"}


def test_oversized_file_rejected_before_parsing() -> None:
    oversized = b"a,b\n" + b"1,2\n" * ((MAX_BYTES // 4) + 10)
    assert len(oversized) > MAX_BYTES
    with pytest.raises(AppError) as e:
        load_csv(oversized)
    assert e.value.code == "FILE_TOO_LARGE"
    assert e.value.status == 413


def test_crlf_line_endings() -> None:
    res = load_csv(csv_bytes("a,b\r\n1,x\r\n2,y\r\n"))
    assert res.meta["rows"] == 2
    assert list(res.typed["a"]) == [1.0, 2.0]


def test_quoted_fields_with_delimiters_and_newlines() -> None:
    csv_text = 'nama,catatan,nilai\n"Budi, S.","baris 1\nbaris 2",100\n"Ani","biasa",200\n'
    res = load_csv(csv_bytes(csv_text))
    assert res.meta["rows"] == 2
    assert res.raw["nama"].iloc[0] == "Budi, S."
    assert res.raw["catatan"].iloc[0] == "baris 1\nbaris 2"
    assert list(res.typed["nilai"]) == [100.0, 200.0]


def test_reinfer_override_to_text_and_back_preserves_raw_strings() -> None:
    res = load_csv(csv_bytes("item;harga\nA;1.234,56\nB;10.000,5\n"))
    assert res.types["harga"] == "numeric"
    # Override to text: original raw string preserved
    df_text, types_text, _ = reinfer(
        res.raw,
        overrides={"harga": "text"},
        day_first=None,
        default_decimal=res.meta["defaultDecimal"],
    )
    assert types_text["harga"] == "text"
    assert list(df_text["harga"]) == ["1.234,56", "10.000,5"]
    # Override back to numeric: re-parses from raw strings accurately
    df_num, types_num, _ = reinfer(
        res.raw,
        overrides={"harga": "numeric"},
        day_first=None,
        default_decimal=res.meta["defaultDecimal"],
    )
    assert types_num["harga"] == "numeric"
    assert list(df_num["harga"]) == [1234.56, 10000.5]


def test_reinfer_day_first_false_flips_ambiguous_dates() -> None:
    res = load_csv(csv_bytes("tgl,jumlah\n01/02/2024,1\n03/04/2024,2\n05/06/2024,3\n"))
    df_us, types_us, warns_us = reinfer(res.raw, overrides=None, day_first=False, default_decimal=".")
    assert types_us["tgl"] == "datetime"
    assert df_us["tgl"].iloc[0] == pd.Timestamp("2024-01-02")
    assert not [w for w in warns_us if w["code"] == "DATE_FORMAT_AMBIGUOUS"]


def test_reinfer_unknown_column_raises_app_error() -> None:
    res = load_csv(csv_bytes("a,b\n1,2\n"))
    with pytest.raises(AppError) as e:
        reinfer(res.raw, overrides={"missing_col": "text"}, day_first=None, default_decimal=".")
    assert e.value.code == "COLUMN_NOT_FOUND"
    assert e.value.status == 404


def test_fuzz_200_random_inputs_never_escape_with_traceback() -> None:
    rng = random.Random(12345)
    for i in range(200):
        if i % 2 == 0:
            payload = bytes(rng.randrange(0, 256) for _ in range(rng.randint(0, 300)))
        else:
            chars = "abc123,;.\t|\n\r\"'/-NA "
            payload = "".join(rng.choice(chars) for _ in range(rng.randint(0, 300))).encode("utf-8")
        try:
            res = load_csv(payload)
            assert isinstance(res, LoadResult)
        except AppError as err:
            assert err.code
            assert err.message


def test_report_csv_with_preamble_footer_and_english_dates() -> None:
    report = (
        b'"Name": ,"ANON USER"\n'
        b'"Address": ,"JAKARTA, INDONESIA"\n'
        b'"Email": ,"anon@example.com"\n'
        b'"Report Period": ,"Sat, Jan 15, 2022 - Wed, Jul 15, 2026"\n'
        b"\n"
        b'"Transaction History Report"\n'
        b"\n"
        b'"Order Date","Order Time","Order Number","Transaction","Asset","Status","Total Amount"\n'
        b'"Mon, Jun 27, 2022","09:14:44",10266873,"Gold","GOLD","SUCCESS",2434\n'
        b'"Sat, Jul 16, 2022","19:12:55",10954267,"Gold","GOLD","SUCCESS",2269\n'
        b'"Tue, Jul 04, 2023","10:43:19",11119946,"Top Up","TOP UP","SUCCESS",10000\n'
        b'"Tue, Jul 04, 2023","10:44:11",30754901,"Crypto","BTC","SUCCESS",10000\n'
        b'"","","","","","",""\n'
        b'"","","","","","",""\n'
        b'"*USD-IDR conversion rate: mid price at transaction time.","","","","","",""\n'
    )

    r = load_csv(report)
    assert len(r.typed) == 4
    assert r.types["order_date"] == "datetime"
    assert r.types["total_amount"] == "numeric"
    assert r.types["transaction"] == "categorical"
    codes = {w["code"] for w in r.warnings}
    assert "PREAMBLE_SKIPPED" in codes
    assert "FOOTER_SKIPPED" in codes
    assert float(r.typed["total_amount"].sum()) == pytest.approx(24703.0)
