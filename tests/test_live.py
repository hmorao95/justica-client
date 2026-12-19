"""One optional smoke test against the live DGPJ statistics API.

Deselected by default; run it with ``uv run pytest -m live --no-cov``. It
sends three requests (the catalogue and two tables), spaced one second apart
by the client's throttle.
"""

from __future__ import annotations

import pytest

from justica import JusticaClient


@pytest.mark.live
def test_live_insolvencies_and_registry():
    """The catalogue, yearly insolvency totals and registry acts look sensible."""
    with JusticaClient() as client:
        info = client.dataset("insolvencies")
        totals = client.records(
            "insolvencies",
            {
                "Trimestre": "Total",
                "TipoPessoa": "Total",
                "AtividadeEconomicaSeccao": "Total",
            },
            start=2010,
            end=2024,
        )
        acts = client.records("property-registry", language="en", start=2024, end=2024)
    assert info.frequency == "quarterly"
    assert "creativecommons.org/licenses/by/4.0" in (info.license or "")
    # One total a year, each in the thousands.
    assert sorted(totals["Ano"]) == list(range(2010, 2025))
    assert (totals["NumeroProcessos"] > 1000).all()
    assert set(acts["Year"]) == {2024}
    assert str(acts["NumberActs"].dtype) == "Int64"
    assert (acts["NumberActs"].dropna() >= 0).all()
