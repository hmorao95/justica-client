# Usage

## Getting started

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
