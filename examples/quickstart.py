"""A runnable tour of justica-client (calls the live DGPJ statistics API).

Run with ``uv run python examples/quickstart.py``. It sends four requests,
one a second.
"""

from __future__ import annotations

from justica import JusticaClient

with JusticaClient() as client:
    # Which datasets are about insolvency? (Accents are ignored.)
    print(client.datasets("insolvencias")[["dataset_id", "title", "frequency"]])

    # Insolvencies declared each year, by type of person.
    insolvencies = client.records(
        "insolvencies",
        {"Trimestre": "Total", "AtividadeEconomicaSeccao": "Total"},
        start=2015,
    )
    print(
        insolvencies.pivot(index="Ano", columns="TipoPessoa", values="NumeroProcessos")
    )

    # Payment orders opened, closed and pending, every quarter since 2023.
    orders = client.records("payment-orders", {"ObjectoAccao": "Total"}, start=2023)
    print(orders[orders["Trimestre"] != "Total"])

    # Legal persons registered at the end of each year, in English.
    legal = client.records(
        "legal-persons", {"LegalNature": "Total"}, start=2018, language="en"
    )
    print(legal)
