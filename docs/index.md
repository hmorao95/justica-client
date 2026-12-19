# justica-client

A typed Python wrapper around the open data API of Portugal's official
justice statistics ([apiestatisticas.justica.gov.pt](https://apiestatisticas.justica.gov.pt/swagger)),
published by the Direção-Geral da Política de Justiça (DGPJ).

It lists and describes the 65 datasets (court case flow, durations and
performance, insolvencies, payment orders, criminal cases, recorded crime,
registry acts, legal persons, court costs and staff, lawyers) and fetches
their tables as typed [pandas](https://pandas.pydata.org/) or polars
DataFrames, filtered by column values and years, in Portuguese or English,
with CSV, Excel, Parquet and JSON export, an opt-in on-disk cache and a
[python-fire](https://github.com/google/python-fire) command line. No API key
is required; the data are under CC BY 4.0.

```python
from justica import JusticaClient

with JusticaClient() as client:
    client.datasets("insolvencias")
    client.records("insolvencies", {"Trimestre": "Total"}, start=2015)
```

The import name is `justica`; the distribution is `justica-client`.

```{toctree}
:maxdepth: 2
:caption: Guide

installation
usage
layout
```

```{toctree}
:maxdepth: 2
:caption: Reference

api
changelog
```
