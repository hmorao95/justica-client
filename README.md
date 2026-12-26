# justica-client

[![PyPI](https://img.shields.io/pypi/v/justica-client.svg)](https://pypi.org/project/justica-client/)
[![CI](https://github.com/hmorao95/justica-client/actions/workflows/ci.yml/badge.svg)](https://github.com/hmorao95/justica-client/actions/workflows/ci.yml)
[![Docs](https://github.com/hmorao95/justica-client/actions/workflows/docs.yml/badge.svg)](https://github.com/hmorao95/justica-client/actions/workflows/docs.yml)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with mypy](https://img.shields.io/badge/mypy-checked-2a6db2.svg)](https://mypy-lang.org/)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](https://github.com/pre-commit/pre-commit)
[![zizmor](https://img.shields.io/badge/%F0%9F%8C%88-zizmor-white?labelColor=white)](https://zizmor.sh/)
[![Keep a Changelog](https://img.shields.io/badge/changelog-Keep%20a%20Changelog-orange.svg)](https://keepachangelog.com)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://opensource.org/license/mit)

A typed Python wrapper around the open data API of Portugal's official
justice statistics (`https://apiestatisticas.justica.gov.pt`), published by
the Direção-Geral da Política de Justiça (DGPJ) of the Ministry of Justice.

The API serves 65 datasets, most of them yearly since 1993 and some
quarterly since 2007: case flow, durations, disposition times and clearance
rates of the courts, insolvencies by type of person and economic activity,
payment orders (injunções), civil, labour and criminal cases closed,
defendants and convictions, crimes recorded by the police, acts of the land,
commercial, civil and motor-vehicle registries, legal persons by legal form,
court costs, court staff and registered lawyers. Each dataset is one table,
sent whole, in Portuguese or English. This wrapper:

- Lists and searches the datasets (`datasets`), and describes one: what it
  holds, its dimensions and measures, frequency, period covered, last change
  and licence (`dataset`), from the API's DCAT catalogue.
- Accepts short names for the datasets most used in economic work
  (`insolvencies`, `court-cases`, `payment-orders`, `property-registry`...;
  see `SHORTCUTS`).
- Fetches a table (`records(dataset, filters)`) and filters it by column
  values and by year (`start`, `end`).
- Returns typed pandas (or polars) frames: the API sends every measure as
  text, and the wrapper turns counts into `Int64`, rates, durations and euros
  into floats, and the DGPJ's `..` marks (withheld counts) and blanks into
  missing values. Labels stay text, codes such as `"01"` keep their zeros.
- Serves the Portuguese or the English tables (`language="en"`).
- Writes CSV, Excel, Parquet or JSON.
- Sends at most one request a second, retries transient failures and can
  cache answers on disk (off by default).
- Is fully typed (strict `mypy` and `ty`, PEP 561 `py.typed`).

No API key required. The data are under CC BY 4.0: see
[Data and terms](#data-and-terms).

## Installation

Python 3.12 or newer is required.

```bash
uv add justica-client
# or
pip install justica-client
```

The development version installs from GitHub:
`pip install git+https://github.com/hmorao95/justica-client`.

Try it: insolvencies declared each year since 2015, then the cases that came
into the first instance courts last year, in English.

```bash
justica data insolvencies --filters "Trimestre=Total;TipoPessoa=Total;AtividadeEconomicaSeccao=Total" --start 2015
justica --language en data court-cases --filters "Quarter=Total;ProceduralArea=Total" --start 2025 --end 2025
```

For `as_polars=True`, install the `polars` extra:

```bash
pip install "justica-client[polars]"
```

## Usage

```python
from justica import JusticaClient

# Use as a context manager so the HTTP session is closed for you.
with JusticaClient() as client:
    # What is there: one row per dataset, searchable (accents ignored).
    client.datasets("insolvencias")
    info = client.dataset("insolvencies")
    print(info.title, info.dimensions, info.metrics, info.frequency)

    # Insolvencies by quarter and type of person, all activities, since 2020.
    insolvencies = client.records(
        "insolvencies",
        {"AtividadeEconomicaSeccao": "Total"},
        start=2020,
    )

    # Payment orders opened, closed and pending, yearly totals.
    orders = client.records(
        "payment-orders", {"Trimestre": "Total", "ObjectoAccao": "Total"}
    )

    # Any dataset by id, in English.
    acts = client.records(
        "RegistoNotariado/RegistoPredial/NumeroActos", language="en", start=2015
    )
```

A dataset's id is the path of its endpoint, area, source and table:
`Tribunais/Judiciais1Instancia/InsolvenciasDecretadas`. `datasets()` lists
them all.

### Short names

| Short name | Dataset | What it holds |
|---|---|---|
| `insolvencies` | `Tribunais/Judiciais1Instancia/InsolvenciasDecretadas` | Insolvencies declared by first instance courts, by type of person and economic activity (NACE section), quarterly since 2007 |
| `court-cases` | `Tribunais/Judiciais1Instancia/MovimentoProcessos` | Cases opened, closed and pending in first instance courts, by area and kind of case, quarterly since 2007 |
| `court-performance` | `Tribunais/Judiciais1Instancia/IndicadoresDesempenho` | Disposition time (days) and clearance rate of first instance courts, by area and kind of case, quarterly since 2007 |
| `case-durations` | `Tribunais/Judiciais1Instancia/DuracoesMediasProcessosFindos` | Average duration (months) of cases closed in first instance courts, quarterly since 2007 |
| `payment-orders` | `Tribunais/Judiciais1Instancia/MovimentoProcedimentosInjuncao` | Payment orders (injunções) opened, closed and pending, by object, quarterly since 1995 |
| `payment-order-durations` | `Tribunais/Judiciais1Instancia/DuracoesMediasProcedimentosInjuncao` | Average duration (months) of closed payment orders, by object, quarterly since 2010 |
| `civil-cases` | `Tribunais/Judiciais1Instancia/ProcessosCiveisFindos` | Civil cases closed in first instance courts, by kind and object of the case, since 1993 |
| `labour-cases` | `Tribunais/Judiciais1Instancia/ProcessosLaboraisFindos` | Labour cases closed in first instance courts, by kind of case, since 1993 |
| `defendants` | `Tribunais/Judiciais1Instancia/ArguidosEmProcessosCrime` | Defendants in criminal cases in first instance courts, by crime, since 1994 |
| `convictions` | `Tribunais/Judiciais1Instancia/CondenadosEmProcessosCrimes` | People convicted in first instance courts, by crime, since 1994 |
| `tax-court-cases` | `Tribunais/AdministrativosFiscais1Instancia/MovimentoProcessos` | Cases opened, closed and pending in first instance administrative and tax courts, yearly since 2015 |
| `crimes` | `Policias/CriminalidadeRegistada/CrimesRegistadosAutoridadesPoliciais` | Crimes recorded by the police, by type of crime, yearly since 1993 |
| `property-registry` | `RegistoNotariado/RegistoPredial/NumeroActos` | Acts of the land registry (registrations, mortgages and their cancellation), yearly since 1993 |
| `commercial-registry` | `RegistoNotariado/RegistoComercial/NumeroActos` | Acts of the commercial registry, yearly since 1993 |
| `legal-persons` | `RegistoNotariado/RegistoNacionalPessoasColetivas/EntidadesInscritasEm31Dezembro` | Legal persons registered on 31 December (active, dissolved, extinct), by legal form, yearly since 2009 |
| `court-fees` | `Tribunais/CustasTribunais/CustasPagas` | Court costs paid, by type, yearly since 2004 (EUR) |
| `court-staff` | `Tribunais/PessoalServico/PessoalTribunais` | Court staff on 31 December, by career and sex, yearly since 1991 |
| `lawyers` | `OutrasEstatisticas/AdvogadosSolicitadores/AdvogadosInscritos` | Lawyers and trainee lawyers registered on 31 December, by sex, yearly since 2006 |

## Output

`records` returns one row per record, one column per field, in the API's
order (newest first). The column names are the API's: `Ano`, `Trimestre`,
`TipoPessoa`, `NumeroProcessos`... in Portuguese, `Year`, `Quarter`,
`PersonType`, `NumberCases`... in English.

- **Measures** come as text from the API; they become `Int64` (counts) or
  `float64` (rates, durations, euros, map positions).
- **`..`** marks a count the DGPJ does not publish. Counts of 0, 1 or 2
  never appear in its tables, so `..` stands for a count below 3; the
  wrapper returns a missing value (`<NA>`). Blanks are missing too.
- **Totals are rows**, as published: each breakdown has a `Total` label,
  and quarterly tables add a `Total` "quarter" per year. Filter on them
  (`{"Trimestre": "Total"}`) or drop them before summing. The `Total` of the
  current year adds up only the quarters published so far.
- **Labels** stay text, trimmed of outer spaces.
- A nested object (the map position of a court) becomes columns such as
  `Posicao.Lat` and `Posicao.Lng`.

### Filters

`filters` names, for a column, the value or the values to keep:
`{"Trimestre": "Total", "Ano": [2023, 2024]}`. Any collection counts as
several values: a list, a range, an array, a pandas column, so part of
`frame["TipoPessoa"].unique()` can be passed back as it is.

- Labels are compared whole: case and accents count, outer spaces do not.
  Years and measures are compared as numbers, so `1`, `1.0` and `"1"` are the
  same. Decimals have a point, as in the API.
- A warning names the values that are nowhere in the table, such as a
  misspelt label. The other values still select their rows.
- `None` (or `NaN`, `<NA>`) keeps the rows without a value in the column.
- An empty list is a `ValueError`: it does not stand for every row.

`start` and `end` are years, both included. One taken from a table
(`frame["Ano"].max()`) works too.

### Language

The English tables translate the column names and the labels; on 19
December 2026 the English insolvency table had a few rows fewer than the
Portuguese one, so prefer Portuguese for counts that must add up.

### Requests per call

`records` and `to_file` send one request (the whole table, a few kilobytes
to a few megabytes); `datasets` and `dataset` send one per client and
language (the catalogue, then kept in memory).

## Files

```python
with JusticaClient() as client:
    client.to_file("insolvencies.csv", "insolvencies", start=2007)
    client.to_file("acts.xlsx", "property-registry")
    client.to_file("crimes.parquet", "crimes", language="en")
```

The format follows the extension: `.csv`, `.xlsx`, `.parquet` or `.json`.
Since the API always sends the whole table, writing the file again brings it
up to date. A selection without rows never replaces a file: `to_file` raises a
`ValueError` and leaves the file as it was. Delete the file to write the empty
table.

Text is written as the server sends it. A spreadsheet reads a CSV cell that
starts with `=`, `+`, `-` or `@` as a formula, so a label could run as one:
to open the data in Excel, write `.xlsx`, where text stays text.

## Cache

Answers can be kept on disk for six hours: `JusticaClient(cache_dir="cache")`,
or wrapkit's `DEFAULT_CACHE_DIR` for `~/.cache/justica`. The cache is off by
default.

## Request limits

The API publishes no request limit and sends no rate-limit headers. The
client sends at most one request a second (`RATE_LIMIT`; a slower
`requests_per_second` is allowed, a faster one is refused) and retries 429,
500, 502, 503 and 504 answers and dropped connections with backoff.

## Command line

```bash
# What is there
justica datasets
justica datasets insolvências
justica shortcuts
justica info insolvencies

# A table to stdout as CSV: filters (column=a|b;other=c) and years
justica data insolvencies --filters "Trimestre=Total" --start 2020
justica data insolvencies --filters "Ano=2015|2020;Trimestre=Total"
justica data Policias/CriminalidadeRegistada/CrimesRegistadosAutoridadesPoliciais --start 2024

# English tables, a file
justica --language en info crimes
justica to-file payment-orders.csv payment-orders

# Progress on stderr, a full debug log, a cache
justica data court-cases --log-level info --log-file justica.log
justica --cache-dir .cache data court-cases
```

## Logging

The package logs to the `justica` logger (requests at DEBUG, retries at
WARNING). The command line prints warnings to stderr by default; set
`--log-level info` or `debug`, and `--log-file` for a full log.

## Errors

- `DatasetNotFoundError`: the catalogue or the API does not know the dataset.
- `JusticaHTTPError`: the API answered with an error status (`status_code`,
  `url`, `detail`).
- `BlockedError`: the API answered with a web page instead of data.
- `JusticaError`: the base class, also raised for an answer that is not the
  expected JSON.
- `ValueError`: a bad argument (an unknown column or an empty list in
  `filters`, a column given twice in `--filters`, a bound that is not a year,
  an unknown language), or a selection without rows for a file that exists.

The command line prints these as one line and exits with status 1.

## Layout

<!-- docs-layout-start -->

```text
src/justica/
  __init__.py     public API (re-exports) and __version__
  __main__.py     only runs cli.cli, for `python -m justica`
  cli.py          the python-fire CLI and the console-script entry point cli()
  client.py       JusticaClient; the only module that makes HTTP requests
  datasets.py     the short names (SHORTCUTS) and resolve()
  exceptions.py   JusticaError and its subclasses
  models.py       DatasetInfo, read from the DCAT catalogue
tests/
  __init__.py     makes tests a package (tests import conftest's helpers)
  conftest.py     made-up answers in the API's format; HTTP is stubbed
  test_cli.py     the command line
  test_client.py  the client
  test_datasets.py  the short names
  test_exceptions.py  the exception classes
  test_live.py    one live check against the API, deselected by default
  test_metadata.py  versions agree, the package ships typed
  test_models.py  the dataset descriptions
docs/             Sphinx site: index, installation, usage, layout, api, changelog
```

`client.py` imports `datasets`, `exceptions` and `models`, never `cli`. The
client is built on `wrapkit.client.BaseClient`, which owns the session, the
throttle, the retries and the cache.

<!-- docs-layout-end -->

## Documentation

The full documentation (this guide and the API reference) is at
<https://hmorao95.github.io/justica-client/>. It is built with Sphinx from `docs/`:

```bash
uv run --isolated --python 3.13 --group docs sphinx-build docs docs/_build/html
```

## Development

```bash
git clone https://github.com/hmorao95/justica-client.git
cd justica-client
uv sync
uv run pytest                      # never calls the API
uv run pytest -m live --no-cov     # one smoke test against the API
```

The tests serve made-up answers in the API's format; see `AGENTS.md` for
the quality gate and the conventions.

## Citation

If you use this package, please cite it (see CITATION.cff):

> Morão, H. (2026). *justica-client* (version 0.1.0). https://github.com/hmorao95/justica-client

Please also credit the data source, the Direção-Geral da Política de Justiça.

## Data and terms

The MIT License covers this code only, not the data. The data are published
by the Direção-Geral da Política de Justiça (DGPJ), Ministério da Justiça,
as official statistics of the Sistema de Informação das Estatísticas da
Justiça. The API's catalogue gives every dataset the
[Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)
licence (all 65 on 19 December 2026; `DatasetInfo.license` holds it).

CC BY 4.0 lets you share and adapt the data, also commercially, if you
credit the source, link the licence and say whether you changed the data.
This wrapper changes the form, not the figures: it trims labels, turns the
`..` marks and blanks into missing values, and returns measures as numbers.
Say so if you publish data fetched with it.

For example: "Source: Direção-Geral da Política de Justiça, Estatísticas da
Justiça, Insolvências decretadas nos tribunais judiciais de 1.ª instância
(apiestatisticas.justica.gov.pt), accessed on 19 December 2026, CC BY 4.0;
withheld counts shown as missing."

The package ships no data, and its tests use made-up values only. Not
affiliated with or endorsed by the DGPJ or the Ministry of Justice.
