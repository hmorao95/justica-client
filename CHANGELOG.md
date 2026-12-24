# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Require wrapkit 0.11 (`wrapkit>=0.11,<0.12`).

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
