"""Shared pytest fixtures for the justica test-suite.

The API is never called. Its answers are built here, in the shape it sends
them, from made-up data: a DCAT catalogue of three datasets named after real
ones (a quarterly table, an annual table and a list of places with map
positions), and their tables, with values that follow simple formulas, not
the DGPJ's figures.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
import responses
from wrapkit.testing import cli_logger_fixture

from justica import JusticaClient
from justica.cli import _CLI_HANDLER_FLAG

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

# wrapkit's fixtures: fake sleeps, fresh throttles, an isolated home folder.
pytest_plugins = ["wrapkit.testing"]

# The API root every mocked route is registered under.
BASE = "https://apiestatisticas.justica.gov.pt/OpenData/api"

QUARTERLY = "Tribunais/Judiciais1Instancia/InsolvenciasDecretadas"
ANNUAL = "RegistoNotariado/RegistoPredial/NumeroActos"
PLACES = "MinisterioJustica/Equipamentos/TodosEquipamentos"

CATALOGUE = "MinisterioJustica/Catalogo/JSON/GetDCAT-1-1"


def endpoint(dataset_id: str, lang: str = "pt") -> str:
    """Return the URL of a dataset's JSON table."""
    area, source, table = dataset_id.split("/")
    return f"{BASE}/{lang.upper()}/{area}/{source}/JSON/Get{table}"


def entry(dataset_id: str, lang: str = "pt") -> dict[str, Any]:
    """Return one made-up catalogue entry."""
    pt = lang == "pt"
    headings = (
        ("Descrição", "Dimensões", "Métricas", "Observações")
        if pt
        else ("Description", "Dimensions", "Metrics", "Notes")
    )
    words = {
        QUARTERLY: (
            "Insolvências inventadas" if pt else "Made-up insolvencies",
            "QUARTERLY",
        ),
        ANNUAL: ("Atos inventados" if pt else "Made-up acts", "ANNUAL"),
        PLACES: ("Locais inventados" if pt else "Made-up places", "ANNUAL"),
    }
    title, periodicity = words[dataset_id]
    notes = f"### {headings[3]}:\nMade up.\n" if dataset_id == ANNUAL else ""
    return {
        "@type": "dcat:Dataset",
        "identifier": f"id-{lang}-{dataset_id.rsplit('/', 1)[1]}",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "dcat:landingPage": "https://example.org/report",
        "title": f" {title} ",
        "description": (
            f"### {headings[0]}:\n{title} for tests\n### {headings[1]}:\n"
            f"Ano, tipo\n### {headings[2]}:\nNúmero\n{notes}"
        ),
        "issued": "2021-10-29T00:00:00",
        "modified": "2026-09-17T00:00:00",
        "publisher": {"@type": "foaf:Agent", "foaf:name": "Made-up publisher"},
        "temporal": {
            "@type": "PeriodOfTime",
            "dcat:startDate": "2023-01-01T00:00:00",
            "dcat:endDate": "2024-12-31T23:59:59",
        },
        "accrualPeriodicity": (
            f"http://publications.europa.eu/resource/authority/frequency/{periodicity}"
        ),
        "dcat:keyword": ["Tribunais", "Made up"],
        "distribution": [
            {
                "@type": "dcat:Distribution",
                "dcat:mediaType": "text/csv",
                "dcat:accessURL": endpoint(dataset_id, lang).replace("/JSON/", "/CSV/"),
            },
            {
                "@type": "dcat:Distribution",
                "dcat:mediaType": "application/json",
                "dcat:accessURL": endpoint(dataset_id, lang),
            },
        ],
    }


def catalogue(lang: str = "pt") -> dict[str, Any]:
    """Return the made-up catalogue: three datasets and one without JSON."""
    stray = entry(PLACES, lang) | {"distribution": [{"dcat:mediaType": "text/csv"}]}
    return {
        "@type": "dcat:Catalog",
        "dataset": [entry(d, lang) for d in (QUARTERLY, PLACES, ANNUAL)] + [stray],
    }


def quarterly_rows(lang: str = "pt") -> list[dict[str, Any]]:
    """Return made-up quarterly rows, newest first, with withheld counts."""
    year, quarter, kind, count = (
        ("Ano", "Trimestre", "TipoPessoa", "NumeroProcessos")
        if lang == "pt"
        else ("Year", "Quarter", "PersonType", "NumberCases")
    )
    rows = []
    for y in (2024, 2023):
        for q in ("Total", "2.º trimestre", "1.º trimestre"):
            for k, base in (("Pessoa singular ", 10), ("Total", 30)):
                value = str(base + y - 2023)
                if y == 2023 and k.strip() == "Pessoa singular" and q != "Total":
                    value = ".."
                rows.append({year: y, quarter: q, kind: k, count: value})
    return rows


def annual_rows() -> list[dict[str, Any]]:
    """Return made-up annual rows with a decimal measure and a blank."""
    return [
        {"Ano": 2024, "TipoActoN1": "Descrições", "NumeroActos": "120", "Taxa": "0.5"},
        {"Ano": 2023, "TipoActoN1": "Descrições", "NumeroActos": "", "Taxa": "1"},
        {"Ano": 2022, "TipoActoN1": "Descrições", "NumeroActos": "100", "Taxa": ".."},
    ]


def places_rows() -> list[dict[str, Any]]:
    """Return made-up places with positions, codes and text with digits."""
    return [
        {
            "Nome": "Tribunal Inventado",
            "Codigo": "01",
            "Telefone": "200 000 000",
            "Ordem": 1,
            "Posicao": {"Lat": "38.5", "Lng": "-9.25"},
        },
        {
            "Nome": "Outro Tribunal",
            "Codigo": "12",
            "Telefone": None,
            "Ordem": 2,
            "Posicao": {"Lat": "41.0", "Lng": "-8.5"},
        },
    ]


def add(
    url: str,
    payload: Any,
    *,
    status: int = 200,
    content_type: str = "application/json; charset=utf-8",
    bom: bool = False,
) -> None:
    """Register an answer for a URL (any query)."""
    body = payload if isinstance(payload, str) else json.dumps(payload)
    raw = ("﻿" if bom else "") + body
    responses.add(
        responses.GET,
        url,
        body=raw.encode("utf-8"),
        status=status,
        content_type=content_type,
    )


def add_catalogue(lang: str = "pt") -> None:
    """Register the made-up catalogue in a language."""
    add(f"{BASE}/{lang.upper()}/{CATALOGUE}", catalogue(lang))


def add_table(dataset_id: str, rows: Any, lang: str = "pt", **options: Any) -> None:
    """Register a made-up table."""
    add(endpoint(dataset_id, lang), rows, **options)


@pytest.fixture
def client() -> Iterator[JusticaClient]:
    """Return a client without an on-disk cache."""
    with JusticaClient(cache_dir=None) as instance:
        yield instance


@pytest.fixture(autouse=True)
def _home(isolated_home: Path) -> None:
    """Point the home directory at a temporary folder.

    ``DEFAULT_CACHE_DIR`` means ``~/.cache/justica``; a test that opts in to
    it must not touch the real home directory.
    """


# Undo any CLI logging setup a test made, so tests stay independent.
_reset_package_logger = cli_logger_fixture("justica", _CLI_HANDLER_FLAG)


@pytest.fixture(autouse=True)
def sleeps(wrapkit_fresh_throttles: None, wrapkit_sleeps: list[float]) -> list[float]:
    """Record wrapkit's throttle and retry sleeps instead of sleeping.

    Returns:
        The seconds each sleep asked for, in order.
    """
    return wrapkit_sleeps
