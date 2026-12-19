"""Tests of :class:`justica.JusticaClient` against made-up answers."""

from __future__ import annotations

import pandas as pd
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
    """A bound is a four-digit year, as an int or text."""
    assert _year_bound(2020, "start") == 2020
    assert _year_bound(" 2021 ", "end") == 2021
    for bad in ("2020-Q1", "20", True, 2020.0):
        with pytest.raises(ValueError, match="must be a year"):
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


@pytest.mark.parametrize("name", ["a.csv", "a.xlsx", "a.parquet", "a.json"])
@responses.activate
def test_to_file(client, tmp_path, name):
    """to_file writes the format the extension names."""
    add_table(QUARTERLY, quarterly_rows())
    path = tmp_path / name
    assert client.to_file(path, QUARTERLY, {"TipoPessoa": "Total"}, start=2024) == 3
    assert path.stat().st_size > 0
