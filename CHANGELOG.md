# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Require wrapkit 0.11 (`wrapkit>=0.11,<0.12`).
- `filters`: `None` and other missing values keep the rows without a value in
  the column, such as the withheld counts. They matched nothing before.
- `filters`: a warning, one per call, names the values that no row of the
  table holds, such as a misspelt label. A dict, or a list inside a list, as
  the values of a column is a `ValueError`.
- `to_file` and `justica to-file` raise a `ValueError` (exit status 1) when the
  selection has no rows and the file exists, and leave the file as it was. The
  same holds for a table that the API sends without records. A call for a year
  not published yet still writes the column names if there is no file; repeated,
  it is this error until the year has rows.

### Fixed

- A filter given as an array (the result of `frame[col].unique()`), a range, a
  pandas column or index, a frozenset, the keys of a dict or a generator was
  compared as one text and matched no row, without a word; `to_file` then
  replaced an earlier file with a header. Any collection is now read like a
  list, and an empty one is a `ValueError`.
- A filter on a whole value of a decimal measure (`{"Taxa": 1}` or `"1"`)
  matched no row, since the table holds 1.0. Years and measures are now
  compared as numbers, so a year held as a float (`2024.0`) is found too.
- `--filters "Ano=2023;Ano=2024"` kept 2024 only, without a word. A column
  given twice is now an error that shows the form for several values,
  `Ano=2023|2024`.
- `start` and `end` refused a year taken from a table, such as
  `frame["Ano"].max()` or a year held as a float. A missing value is still
  refused.
- The commands `datasets`, `shortcuts` and `data` printed an empty line after
  the CSV.

**Files to fetch again**

These faults were there from the first version. There is no release on PyPI
yet, so this concerns copies installed from GitHub before this change. Files
written without filters hold the right rows. Run the same call or command again
for these files, also those made by redirecting the output of `justica data`; it
now finds the rows, or names the value or column to correct:

- a file with column names and no rows. Its filter was an array or another
  collection that was read as one text, a year held as a float, a whole value
  of a decimal measure, or a label that is not in the table. If the error is
  only that the selection has no rows, the file was right;
- a file whose filter listed several values, if one of them does not occur in
  its column: a whole value of a decimal measure (`["0.5", "1"]` kept the rows
  with 0.5 only) or a misspelt label;
- a file whose filter listed a missing value beside others, such as
  `list(frame[col].unique())`, if the column has no empty cell: the rows
  without a value were left out;
- a file of a command that gave a column twice in `--filters`: the column holds
  the last value only.

## [0.1.0] - 2026-12-20

### Added

- `JusticaClient`, a client of the open data API of the Portuguese justice
  statistics (`https://apiestatisticas.justica.gov.pt/OpenData/api`, published
  by the Direção-Geral da Política de Justiça), built on wrapkit's
  `BaseClient`:
  - `datasets` lists and searches the 65 datasets of the API's DCAT
    catalogue; `dataset` describes one (dimensions, measures, frequency,
    period covered, last change, licence).
  - `records` fetches a dataset's table, in Portuguese or English, filtered
    by column values and years, as typed pandas or polars frames: counts as
    `Int64`, other measures as floats, and the `..` marks of withheld counts
    and blanks as missing values.
  - `to_file` writes CSV, Excel, Parquet or JSON.
  - Short names for 18 datasets (`SHORTCUTS`): insolvencies, court case
    flow, performance and durations, payment orders, civil and labour cases,
    defendants and convictions, recorded crime, registry acts, legal
    persons, court costs and staff, lawyers.
  - One request a second, retries of transient failures, an opt-in on-disk
    cache.
- The `justica` command line (`datasets`, `shortcuts`, `info`, `data`,
  `to-file`, with `--language en`).

[Unreleased]: https://github.com/hmorao95/justica-client/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/hmorao95/justica-client/releases/tag/v0.1.0
