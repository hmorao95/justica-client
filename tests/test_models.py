"""Tests of the catalogue models."""

from __future__ import annotations

import datetime as dt

import pandas as pd

from justica.models import DatasetInfo, _sections, dataset_id_of
from tests.conftest import ANNUAL, QUARTERLY, entry


def test_dataset_id_of():
    """The id is the endpoint's area, source and table; other URLs give None."""
    url = "https://x/OpenData/api/PT/Tribunais/Judiciais1Instancia/JSON/GetInsolvencias"
    assert dataset_id_of(url) == "Tribunais/Judiciais1Instancia/Insolvencias"
    assert dataset_id_of(url + "?a=1") == "Tribunais/Judiciais1Instancia/Insolvencias"
    assert dataset_id_of(url.replace("/JSON/", "/CSV/")) is None
    assert dataset_id_of("https://x/OpenData/api/PT/A/JSON/GetB") is None


def test_sections():
    """Headings split a description; unknown or empty sections are dropped."""
    assert _sections("Plain text") == {"description": "Plain text"}
    text = "Intro\n### Dimensões:\nAno\n### Outra:\nx\n### Métricas\n\n"
    assert _sections(text) == {"description": "Intro", "dimensions": "Ano"}
    assert _sections("###Notes :  \r\nx") == {"notes": "x"}


def test_sections_long_heading():
    """A heading with a very long run of spaces is read in linear time.

    A pattern that backtracks over the spaces would not finish here.
    """
    text = "### Notes" + " " * 200_000 + "x\nbody\n### Metrics:\nCases"
    assert _sections(text) == {"metrics": "Cases"}


def test_from_json_portuguese():
    """Every catalogue field is read; the JSON endpoint gives the id."""
    info = DatasetInfo.from_json(entry(ANNUAL))
    assert info is not None
    assert info.dataset_id == ANNUAL
    assert info.title == "Atos inventados"
    assert info.description == "Atos inventados for tests"
    assert info.dimensions == "Ano, tipo"
    assert info.metrics == "Número"
    assert info.notes == "Made up."
    assert info.frequency == "annual"
    assert (info.first, info.last) == (dt.date(2023, 1, 1), dt.date(2024, 12, 31))
    assert info.modified == pd.Timestamp("2026-09-17")
    assert info.issued == pd.Timestamp("2021-10-29")
    assert info.license == "https://creativecommons.org/licenses/by/4.0/"
    assert info.publisher == "Made-up publisher"
    assert info.keywords == ("Tribunais", "Made up")
    assert info.identifier == "id-pt-NumeroActos"


def test_from_json_english_and_gaps():
    """English headings work; missing or bad values become None."""
    item = entry(QUARTERLY, "en") | {
        "temporal": {"dcat:startDate": "not a date"},
        "modified": "",
        "publisher": "DGPJ",
        "accrualPeriodicity": None,
    }
    del item["dcat:keyword"]
    info = DatasetInfo.from_json(item)
    assert info is not None
    assert info.dimensions == "Ano, tipo"
    assert info.notes is None
    assert (info.first, info.last, info.modified) == (None, None, None)
    assert info.publisher is None
    assert info.frequency is None
    assert info.keywords == ()


def test_from_json_without_endpoint():
    """An entry without a JSON endpoint of the usual shape is skipped."""
    assert DatasetInfo.from_json({"title": "x"}) is None
    bad = {
        "distribution": [{"dcat:mediaType": "application/json", "dcat:accessURL": "x"}]
    }
    assert DatasetInfo.from_json(bad) is None


def test_as_row():
    """A description becomes one catalogue row, keywords joined."""
    info = DatasetInfo.from_json(entry(QUARTERLY))
    assert info is not None
    row = info.as_row()
    assert row["dataset_id"] == QUARTERLY
    assert row["keywords"] == "Tribunais; Made up"
    assert DatasetInfo("A/B/C", "t").as_row()["keywords"] is None
