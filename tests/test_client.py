"""Tests of :class:`justica.JusticaClient` against made-up answers."""

from __future__ import annotations

import logging
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - reads access rights
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
import pytest
import responses

from justica import (
    BlockedError,
    DatasetNotFoundError,
    JusticaClient,
    JusticaError,
    JusticaHTTPError,
)
from justica.client import _language, _typed_column, _year_bound
from tests.conftest import (
    ANNUAL,
    BASE,
    CATALOGUE,
    PLACES,
    QUARTERLY,
    add,
    add_catalogue,
    add_table,
    annual_rows,
    endpoint,
    places_rows,
    quarterly_rows,
)

# ---------------------------------------------------------------------- #
# Helpers
# ---------------------------------------------------------------------- #


def test_language():
    """Only pt and en are languages, case ignored."""
    assert _language(" EN ") == "en"
    with pytest.raises(ValueError, match="'pt' or 'en'"):
        _language("fr")


def test_year_bound():
    """A bound is a four-digit year, as a whole number or text."""
    assert _year_bound(2020, "start") == 2020
    assert _year_bound(" 2021 ", "end") == 2021
    for year in (np.int64(2020), np.int32(2020), 2020.0, np.float64(2020)):
        assert _year_bound(year, "start") == 2020
    wrong = ("2020-Q1", "20", True, np.True_, 2020.5, 20.0, 20201)
    missing = (pd.NA, np.nan, pd.NaT, float("inf"))
    for bad in (*wrong, *missing):
        with pytest.raises(ValueError, match="start must be a year such as 2020"):
            _year_bound(bad, "start")


def test_typed_column():
    """Number text becomes numbers; other text is trimmed."""
    whole = _typed_column(pd.Series(["1", "..", "", None, "-3"], dtype=object))
    assert str(whole.dtype) == "Int64"
    assert whole.isna().tolist() == [False, True, True, True, False]
    decimal = _typed_column(pd.Series(["0.5", "2"], dtype=object))
    assert decimal.dtype == "float64"
    # Codes with a leading zero, and words, stay text (trimmed).
    assert _typed_column(pd.Series(["01", "12"], dtype=object)).tolist() == ["01", "12"]
    assert _typed_column(pd.Series([" a ", ".."], dtype=object)).tolist() == ["a", ".."]
    # Only missing marks: kept as text.
    assert _typed_column(pd.Series(["..", ""], dtype=object)).tolist() == ["..", ""]
    # Numbers, floats, booleans and mixed objects are left alone.
    assert str(_typed_column(pd.Series([1, 2])).dtype) == "Int64"
    assert _typed_column(pd.Series([1.5])).dtype == "float64"
    assert _typed_column(pd.Series([True])).dtype == bool
    mixed = pd.Series(["1", 2], dtype=object)
    assert _typed_column(mixed) is mixed


# ---------------------------------------------------------------------- #
# Catalogue
# ---------------------------------------------------------------------- #


@responses.activate
def test_datasets(client):
    """The catalogue becomes one row per fetchable dataset, by id."""
    add_catalogue()
    frame = client.datasets()
    assert list(frame.columns) == [
        "dataset_id",
        "title",
        "frequency",
        "first",
        "last",
        "modified",
        "dimensions",
        "metrics",
        "license",
        "keywords",
        "description",
        "notes",
    ]
    assert frame["dataset_id"].tolist() == [PLACES, ANNUAL, QUARTERLY]
    assert frame.loc[2, "title"] == "Insolvências inventadas"
    assert frame.loc[2, "frequency"] == "quarterly"


@responses.activate
def test_datasets_search(client):
    """Every word must match, accents and case ignored; one request in all."""
    add_catalogue()
    assert client.datasets("INSOLVENCIAS")["dataset_id"].tolist() == [QUARTERLY]
    assert client.datasets("inventad registo")["dataset_id"].tolist() == [ANNUAL]
    assert client.datasets("nothing here").empty
    assert len(responses.calls) == 1


@responses.activate
def test_datasets_in_english(client):
    """language='en' reads the English catalogue."""
    add_catalogue("en")
    frame = client.datasets("insolvencies", language="en")
    assert frame["title"].tolist() == ["Made-up insolvencies"]
    assert "/EN/" in str(responses.calls[0].request.url)


@responses.activate
def test_dataset(client):
    """A short name or an id in any case finds the description."""
    add_catalogue()
    assert client.dataset("insolvencies").dataset_id == QUARTERLY
    assert client.dataset(ANNUAL.upper()).dataset_id == ANNUAL
    with pytest.raises(DatasetNotFoundError, match="A/B/C"):
        client.dataset("A/B/C")


@responses.activate
def test_malformed_catalogue(client):
    """A catalogue without a dataset list is an error."""
    add(f"{BASE}/PT/{CATALOGUE}", {"dataset": "x"})
    with pytest.raises(JusticaError, match="without a dataset list"):
        client.datasets()


# ---------------------------------------------------------------------- #
# Records
# ---------------------------------------------------------------------- #


@responses.activate
def test_records_types(client):
    """Counts are Int64 with withheld values missing; labels are trimmed."""
    add_table(QUARTERLY, quarterly_rows())
    frame = client.records("insolvencies")
    assert len(frame) == 12
    assert str(frame["Ano"].dtype) == "Int64"
    assert str(frame["NumeroProcessos"].dtype) == "Int64"
    assert frame["NumeroProcessos"].isna().sum() == 2
    assert set(frame["TipoPessoa"]) == {"Pessoa singular", "Total"}
    # The API's order is kept.
    assert frame["Ano"].tolist()[:6] == [2024] * 6
    assert responses.calls[0].request.url == endpoint(QUARTERLY)


@responses.activate
def test_records_decimals_and_blanks(client):
    """Decimal measures are floats; blanks and withheld values are missing."""
    add_table(ANNUAL, annual_rows())
    frame = client.records(ANNUAL)
    assert frame["Taxa"].dtype == "float64"
    assert frame["Taxa"].isna().tolist() == [False, False, True]
    assert frame["NumeroActos"].isna().tolist() == [False, True, False]


@responses.activate
def test_records_nested_and_codes(client):
    """Positions become numeric columns; codes keep their zeros."""
    add_table(PLACES, places_rows())
    frame = client.records(PLACES)
    assert frame["Posicao.Lat"].tolist() == [38.5, 41.0]
    assert frame["Codigo"].tolist() == ["01", "12"]
    assert frame["Telefone"].iloc[0] == "200 000 000"
    assert str(frame["Ordem"].dtype) == "Int64"


@responses.activate
def test_records_filters(client):
    """Filters keep rows by trimmed text, one value or several."""
    add_table(QUARTERLY, quarterly_rows())
    frame = client.records(QUARTERLY, {"Trimestre": "Total", "TipoPessoa": "Total"})
    assert frame["NumeroProcessos"].tolist() == [31, 30]
    frame = client.records(
        QUARTERLY, {"Ano": 2023, "Trimestre": ["Total", " 1.º trimestre "]}
    )
    assert len(frame) == 4
    assert len(responses.calls) == 2


@responses.activate
def test_records_bad_filters(client):
    """A missing column or an empty list is a ValueError."""
    add_table(QUARTERLY, quarterly_rows())
    with pytest.raises(ValueError, match=r"No column 'Nope'.*Ano, Trimestre"):
        client.records(QUARTERLY, {"Nope": 1})
    add_table(QUARTERLY, quarterly_rows())
    with pytest.raises(ValueError, match="has no values"):
        client.records(QUARTERLY, {"Ano": []})


YEARS = pd.Series([2023, 2024])


@pytest.mark.parametrize(
    "years",
    [
        (2023, 2024),
        np.array([2023, 2024]),
        range(2023, 2025),
        YEARS,
        YEARS.astype("Int64").unique(),
        pd.Index([2023, 2024]),
        YEARS.value_counts().index,
        frozenset({2023, 2024}),
        {2023: "a", 2024: "b"}.keys(),
        (year for year in (2023, 2024)),
        pl.Series([2023, 2024]),
    ],
    ids=lambda v: type(v).__name__,
)
@responses.activate
def test_records_filter_takes_any_collection(client, caplog, years):
    """Any collection of values selects like a list of them."""
    rows = quarterly_rows()
    add_table(QUARTERLY, [*rows, rows[0] | {"Ano": 2022}])
    frame = client.records(QUARTERLY, {"Ano": years, "Trimestre": "Total"})
    assert frame["Ano"].tolist() == [2024, 2024, 2023, 2023]
    assert not caplog.records


@responses.activate
def test_records_filter_from_the_column_itself(client, caplog):
    """The values of a column, a missing one included, select all its rows."""
    add_table(QUARTERLY, quarterly_rows())
    whole = client.records(QUARTERLY)
    for name in ("Trimestre", "NumeroProcessos"):
        add_table(QUARTERLY, quarterly_rows())
        again = client.records(QUARTERLY, {name: whole[name].unique()})
        pd.testing.assert_frame_equal(again, whole)
    add_table(QUARTERLY, quarterly_rows())
    withheld = client.records(QUARTERLY, {"NumeroProcessos": None})
    assert withheld["NumeroProcessos"].isna().tolist() == [True, True]
    assert not caplog.records


@pytest.mark.parametrize(
    ("values", "message"),
    [
        (np.array([]), "has no values"),
        (pd.Series([], dtype="Int64"), "has no values"),
        (iter(()), "has no values"),
        ({2023: "a"}, "one value or a list of values"),
        ([[2023, 2024]], "one value or a list of values"),
        (np.array(2023), "one value or a list of values"),
    ],
)
@responses.activate
def test_records_filter_without_usable_values(client, values, message):
    """An empty collection, a dict or a list of lists is a ValueError."""
    add_table(QUARTERLY, quarterly_rows())
    with pytest.raises(ValueError, match=message):
        client.records(QUARTERLY, {"Ano": values})


@responses.activate
def test_records_names_filter_values_not_in_the_table(client, caplog):
    """One warning names the values that no row of the table has, and only those."""
    add_table(QUARTERLY, quarterly_rows())
    filters = {"Trimestre": ["Totl", "Total", "Totl"], "Ano": [2023, 2031, None]}
    assert len(client.records(QUARTERLY, filters)) == 2
    (record,) = caplog.records
    assert record.levelno == logging.WARNING
    assert f"{QUARTERLY} has no row with Trimestre=Totl; Ano=2031; Ano=None." in (
        record.getMessage()
    )


@responses.activate
def test_records_shortens_a_long_warning(client, caplog):
    """The warning names ten values and counts the others."""
    add_table(QUARTERLY, quarterly_rows())
    assert client.records(QUARTERLY, {"Ano": range(3000, 3012)}).empty
    (record,) = caplog.records
    assert "Ano=3000; " in record.getMessage()
    assert "; Ano=3009 and 2 more." in record.getMessage()


@responses.activate
def test_records_values_that_never_meet_are_no_mistake(client, caplog):
    """Values that exist, but not in one row, give no rows and no warning."""
    add_table(ANNUAL, annual_rows())
    assert client.records(ANNUAL, {"Ano": 2024, "NumeroActos": 100}).empty
    assert not caplog.records


@pytest.mark.parametrize(
    ("value", "years"),
    [
        ("1", [2023]),
        (1, [2023]),
        (1.0, [2023]),
        (" 1.0 ", [2023]),
        (np.float64(1), [2023]),
        (np.float32(0.5), [2024]),
        (Decimal("0.50"), [2024]),
        (["0.5", "1"], [2024, 2023]),
        ([0.5, None], [2024, 2022]),
    ],
)
@responses.activate
def test_records_filter_on_a_decimal_measure(client, caplog, value, years):
    """A measure is compared as a number: 1 finds what the API sent as "1"."""
    add_table(ANNUAL, annual_rows())
    assert client.records(ANNUAL, {"Taxa": value})["Ano"].tolist() == years
    assert not caplog.records


@pytest.mark.parametrize("value", [2023.0, np.float64(2023), "2023.0", np.int64(2023)])
@responses.activate
def test_records_filter_on_a_year_from_a_table(client, value):
    """A year held as a float, as beside missing values, is still that year."""
    add_table(ANNUAL, annual_rows())
    assert client.records(ANNUAL, {"Ano": [value]})["Ano"].tolist() == [2023]


@pytest.mark.parametrize("value", ["0,5", "nan", "x", True, 0.7])
@responses.activate
def test_records_filter_with_no_such_number(client, caplog, value):
    """Text that is no number, or another number, keeps no row and is named."""
    add_table(ANNUAL, annual_rows())
    assert client.records(ANNUAL, {"Taxa": value}).empty
    assert f"has no row with Taxa={value}." in caplog.text


@responses.activate
def test_records_filter_keeps_codes_apart(client, caplog):
    """1 and 01 stay two codes, and long numbers that differ in the last digit."""
    add_table(PLACES, places_rows())
    assert client.records(PLACES, {"Codigo": 12})["Codigo"].tolist() == ["12"]
    assert not caplog.records
    add_table(PLACES, places_rows())
    assert client.records(PLACES, {"Codigo": 1}).empty
    assert "Codigo=1." in caplog.text
    long = [{"Id": "12345678901234567"}, {"Id": "12345678901234568"}]
    add_table("A/B/C", long)
    kept = client.records("A/B/C", {"Id": ["12345678901234568"]})
    assert kept["Id"].tolist() == [12345678901234568]


@responses.activate
def test_records_year_bounds(client):
    """Start and end keep years on the year column, in either language."""
    add_table(QUARTERLY, quarterly_rows())
    assert set(client.records(QUARTERLY, start=2024)["Ano"]) == {2024}
    add_table(QUARTERLY, quarterly_rows("en"), lang="en")
    frame = client.records(QUARTERLY, end="2023", language="en")
    assert set(frame["Year"]) == {2023}
    assert "NumberCases" in frame.columns


@responses.activate
def test_records_year_bounds_from_a_table(client):
    """The first or last year of a table can be passed on as it is."""
    add_table(QUARTERLY, quarterly_rows())
    years = client.records(QUARTERLY)["Ano"]
    add_table(QUARTERLY, quarterly_rows())
    latest = client.records(QUARTERLY, start=years.max(), end=years.max())
    assert latest["Ano"].tolist() == [2024] * 6
    add_table(QUARTERLY, quarterly_rows())
    first = client.records(QUARTERLY, end=years.astype("float64").min())
    assert first["Ano"].tolist() == [2023] * 6
    # The largest of no years is missing: that is no wish for every year.
    add_table(QUARTERLY, quarterly_rows())
    with pytest.raises(ValueError, match=r"start must be a year.*NA"):
        client.records(QUARTERLY, start=years[years > 2030].max())


@responses.activate
def test_records_bounds_need_a_year(client):
    """Bounds on a table without a year column are refused."""
    add_table(PLACES, places_rows())
    with pytest.raises(ValueError, match="no year column"):
        client.records(PLACES, start=2020)


@responses.activate
def test_records_empty_and_bom(client):
    """An empty table is an empty frame; a byte-order mark is skipped."""
    add_table(ANNUAL, [], bom=True)
    assert client.records(ANNUAL).empty


@responses.activate
def test_records_as_polars(client):
    """as_polars returns a polars frame."""
    add_table(ANNUAL, annual_rows())
    frame = client.records(ANNUAL, as_polars=True)
    assert frame.shape == (3, 4)
    assert type(frame).__module__.startswith("polars")


@responses.activate
def test_unknown_dataset(client):
    """A 404 is an unknown dataset."""
    add_table(ANNUAL, "Not found", status=404, content_type="text/plain")
    with pytest.raises(DatasetNotFoundError):
        client.records(ANNUAL)


@responses.activate
def test_http_error(client):
    """Another error status keeps the API's text."""
    add_table(ANNUAL, "Bad request", status=400, content_type="text/plain")
    with pytest.raises(JusticaHTTPError, match=r"\[400\]: Bad request") as info:
        client.records(ANNUAL)
    assert info.value.url == endpoint(ANNUAL)


@responses.activate
def test_server_errors_are_retried(client, sleeps):
    """A 503 is retried, then the answer is used."""
    add_table(ANNUAL, "busy", status=503, content_type="text/plain")
    add_table(ANNUAL, annual_rows())
    assert len(client.records(ANNUAL)) == 3
    assert len(responses.calls) == 2
    assert sleeps


@responses.activate
def test_web_page_is_blocked(client):
    """An HTML answer is a block, not data."""
    add_table(ANNUAL, "<html>Blocked</html>", content_type="text/html")
    with pytest.raises(BlockedError, match="web page"):
        client.records(ANNUAL)


@responses.activate
def test_not_json(client):
    """An answer that is not JSON is an error."""
    add_table(ANNUAL, "a,b\n1,2", content_type="application/json")
    with pytest.raises(JusticaError, match="other than JSON"):
        client.records(ANNUAL)


@responses.activate
def test_unexpected_shape(client):
    """A table that is not a list of objects is an error."""
    add_table(ANNUAL, {"rows": []})
    with pytest.raises(JusticaError, match="unexpected shape"):
        client.records(ANNUAL)


@responses.activate
def test_user_agent(client):
    """Requests name the package."""
    add_table(ANNUAL, annual_rows())
    client.records(ANNUAL)
    assert "justica-client" in responses.calls[0].request.headers["User-Agent"]


@responses.activate
def test_requests_are_spaced(client, sleeps):
    """The throttle spaces requests one second apart."""
    add_table(ANNUAL, annual_rows())
    add_table(ANNUAL, annual_rows())
    client.records(ANNUAL)
    client.records(ANNUAL)
    assert any(s > 0.5 for s in sleeps)


@responses.activate
def test_cache(tmp_path):
    """With a cache folder an identical request is not sent again."""
    add_table(ANNUAL, annual_rows())
    with JusticaClient(cache_dir=tmp_path) as cached:
        cached.records(ANNUAL)
    with JusticaClient(cache_dir=tmp_path) as cached:
        frame = cached.records(ANNUAL)
    assert len(frame) == 3
    assert len(responses.calls) == 1


def test_faster_rate_refused():
    """A rate above one request a second is an error."""
    with pytest.raises(ValueError, match="exceeds"):
        JusticaClient(requests_per_second=2.0)


# ---------------------------------------------------------------------- #
# Files
# ---------------------------------------------------------------------- #


def _rights(path, *change):
    """Return who may do what with a file: icacls on Windows, else its mode."""
    if os.name != "nt":
        return path.stat().st_mode
    tool = Path(os.environ["SYSTEMROOT"]) / "System32" / "icacls.exe"
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - a fixed program
        [tool, path.name, *change], cwd=path.parent, capture_output=True, check=True
    )
    return done.stdout.removeprefix(path.name.encode()).split()


@pytest.fixture
def folder(tmp_path):
    """Return an empty folder that others may read, on Windows too."""
    path = tmp_path / "shared"
    path.mkdir()
    if os.name == "nt":  # pytest's own folder is private; S-1-1-0 is Everyone
        _rights(path, "/grant", "*S-1-1-0:(OI)(CI)(RX)")
    return path


@pytest.mark.parametrize("name", ["a.csv", "a.xlsx", "a.parquet", "a.json"])
@responses.activate
def test_to_file(client, tmp_path, name):
    """to_file writes the format the extension names."""
    add_table(QUARTERLY, quarterly_rows())
    path = tmp_path / name
    assert client.to_file(path, QUARTERLY, {"TipoPessoa": "Total"}, start=2024) == 3
    assert path.stat().st_size > 0


@pytest.mark.parametrize("name", ["a.csv", "a.xlsx", "a.parquet", "a.json"])
@pytest.mark.parametrize(
    "selection",
    [
        {"filters": {"Trimestre": "Totl"}},
        {"filters": {"Ano": 2024, "NumeroProcessos": 30}},
        {"start": 2042},
    ],
    ids=["unknown value", "values that never meet", "year out of range"],
)
@responses.activate
def test_to_file_without_rows_keeps_a_good_file(client, folder, name, selection):
    """A selection without rows does not replace a file that holds some."""
    add_table(QUARTERLY, quarterly_rows())
    path = folder / name
    client.to_file(path, QUARTERLY)
    before = path.read_bytes()
    add_table(QUARTERLY, quarterly_rows())
    with pytest.raises(ValueError, match=r"no rows.*was left as it was"):
        client.to_file(path, QUARTERLY, **selection)
    assert path.read_bytes() == before
    assert list(folder.iterdir()) == [path]


@pytest.mark.parametrize("name", ["a.csv", "a.xlsx", "a.parquet", "a.json"])
@responses.activate
def test_to_file_without_rows_can_be_repeated(client, folder, name):
    """Rows not published yet are no error, at the first run or later."""
    path = folder / name
    for _ in range(2):
        add_table(QUARTERLY, quarterly_rows())
        assert client.to_file(path, QUARTERLY, start=2025) == 0
    add_table(QUARTERLY, [quarterly_rows()[0] | {"Ano": 2025}])
    assert client.to_file(path, QUARTERLY, start=2025) == 1


@responses.activate
def test_to_file_empty_table_keeps_a_good_file(client, folder):
    """An answer without records does not replace a file that holds some."""
    path = folder / "a.csv"
    add_table(ANNUAL, annual_rows())
    client.to_file(path, ANNUAL)
    before = path.read_bytes()
    add_table(ANNUAL, [])
    with pytest.raises(ValueError, match="was left as it was"):
        client.to_file(path, ANNUAL)
    assert path.read_bytes() == before


@pytest.mark.parametrize("name", ["a.csv", "a.xlsx", "a.parquet", "a.json"])
@responses.activate
def test_to_file_takes_the_rights_of_its_folder(client, folder, name):
    """A written file is open to the same people as one made in its folder."""
    plain = folder / "plain.txt"
    plain.write_text("made here", "utf-8")
    path = folder / name
    for _ in range(2):  # a new file, and one that is replaced
        add_table(ANNUAL, annual_rows())
        client.to_file(path, ANNUAL)
        assert _rights(path) == _rights(plain)
    assert sorted(folder.iterdir()) == [path, plain]


@responses.activate
def test_to_file_where_no_folder_may_be_made(client, folder, monkeypatch):
    """A folder that refuses new entries is told at once; the old file stays."""
    path = folder / "a.csv"
    path.write_text("old", "utf-8")
    refused = []

    def refuse(self, *args, **options):
        refused.append(self)
        raise PermissionError(13, "Access is denied", str(self))

    add_table(ANNUAL, annual_rows())
    monkeypatch.setattr(Path, "mkdir", refuse)
    with pytest.raises(PermissionError, match="Access is denied"):
        client.to_file(path, ANNUAL)
    assert len(refused) == 1
    assert path.read_text("utf-8") == "old"
    assert list(folder.iterdir()) == [path]


@responses.activate
def test_to_file_that_fails_keeps_the_old_file(client, folder, monkeypatch):
    """A write that fails leaves the old file and nothing beside it."""
    path = folder / "a.csv"
    path.write_text("old", "utf-8")

    def full(self, *args, **options):
        raise OSError(28, "No space left on device")

    add_table(ANNUAL, annual_rows())
    monkeypatch.setattr(pd.DataFrame, "to_csv", full)
    with pytest.raises(OSError, match="No space left"):
        client.to_file(path, ANNUAL)
    assert path.read_text("utf-8") == "old"
    assert list(folder.iterdir()) == [path]


@pytest.mark.parametrize(
    ("name", "error", "message"),
    [
        ("missing/a.csv", OSError, "non-existent directory: '.*missing'"),
        ("a.xls", ValueError, r"use a \.xlsx file name"),
    ],
)
@responses.activate
def test_to_file_refuses_a_bad_name(client, folder, name, error, message):
    """A missing folder and the old Excel format are refused in plain words."""
    add_table(ANNUAL, annual_rows())
    with pytest.raises(error, match=message):
        client.to_file(folder / name, ANNUAL)
    assert not list(folder.iterdir())
