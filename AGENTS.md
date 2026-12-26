# Agent guide

Instructions for AI coding agents working in this repository. Human contributors
may find it useful too.

## What this is

`justica-client` (import name `justica`, command `justica`) is a small, typed
Python wrapper around the open data API of Portugal's official justice
statistics, published by the Direção-Geral da Política de Justiça (DGPJ)
(`https://apiestatisticas.justica.gov.pt/OpenData/api`; Swagger UI at
`/swagger`, OpenAPI document at `/swagger/v1/swagger.json`). It lists and
describes the datasets from the API's DCAT catalogue and fetches their
tables as typed pandas or polars frames, filtered locally by column values
and years, in Portuguese or English, with file export, an opt-in on-disk
cache and a python-fire CLI.

Layout:

- `src/justica/`: the package.
  - `client.py`: `JusticaClient`, the whole HTTP and data layer (`datasets`,
    `dataset`, `records`, `to_file`), built on wrapkit's `BaseClient`, which
    owns the session (`close`, `with`), the User-Agent, the base URL, the
    timeout, the retries, the disk cache and the throttle. Also the column
    typing (`_typed_column`) and the local filters.
  - `models.py`: the frozen dataclass `DatasetInfo` (one catalogue entry)
    and `dataset_id_of` (a dataset's id from its endpoint URL).
  - `datasets.py`: `SHORTCUTS`, short names for 18 datasets, and `resolve`.
  - `exceptions.py`: `JusticaError` and its subclasses.
  - `cli.py`: the Fire CLI (`JusticaCLI`; `main`, which returns the
    command's value for callers and tests; `cli`, the console-script entry
    point (`justica.cli:cli`), which returns `None` so a successful command
    exits 0 and switches redirected stdout/stderr to UTF-8).
  - `__main__.py`: only runs `cli()`, for `python -m justica`.
  - `__init__.py`: re-exports the public API and defines `__version__`;
    `py.typed` marks the package typed.
- `tests/`: network-mocked pytest suite, one file per module.
  `tests/conftest.py` builds every answer from **made-up** data in the
  API's format (no recorded answers are stored). `test_live.py` is the one
  optional live smoke test (marker `live`, deselected by default).
- `docs/`: the Sphinx site (built in CI, published to GitHub Pages).
- `examples/`: runnable examples (they call the live API).

Shared plumbing comes from [`wrapkit`](https://github.com/hmorao95/wrapkit),
from PyPI (`wrapkit>=0.11,<0.12` in `pyproject.toml`): the client base class
(`wrapkit.client.BaseClient`), the package logger and CLI logging, the CLI
runner (`wrapkit.cli.run`) with `as_text`, `literal_keeping_codes` and
`set_parse_fns`, the disk cache, retries, the throttle and the User-Agent,
polars conversion and every file write (`wrapkit.io.write_frame`; write
files only through it, by way of `_write` in `client.py`, which gives the
file the access rights of its folder on Windows). Fix shared bugs there,
release it to PyPI, then raise the bound here. These stay here: the API's
address and request rate, the catalogue reading, the shortcuts, the column
typing and the filters.

## Setup

Managed with [uv](https://docs.astral.sh/uv/). One command:

```bash
uv sync
```

`.python-version` pins the local environment to Python 3.12, the minimum
supported version. CI sets `UV_PYTHON` for each job (3.12 for the checks,
3.12 and 3.13 for the tests). Keep that variable.

On Windows, deep checkout paths break mypy and deptry ("filename too long"):
run `git config core.longpaths true`, and if needed point uv at a short
environment path with `UV_PROJECT_ENVIRONMENT`.

Run anything through `uv run`:

```bash
uv run justica datasets insolvências
uv run python -m justica --help
```

The API is public: no API key or other secret is needed, for live use or for
the tests.

## Quality gate (must pass before every commit)

CI runs exactly these; run them locally first:

```bash
uv run ruff check .
uv run ruff format --check .
uv run codespell src tests docs README.md CHANGELOG.md
uv run deptry src
uv run interrogate -c pyproject.toml src tests         # docstring coverage >= 95%
uv run mypy                                             # strict
uv run ty check
uv run pytest                                           # also checks pyproject == CITATION == README
uv run python -m wrapkit.layout check                   # the shared wrapper layout
uv run --isolated --python 3.13 --group docs sphinx-build -W --keep-going -b html docs docs/_build/html   # docs build, warnings are errors
uv lock --check
```

`uv run pytest` also enforces test coverage >= 95% (`fail_under` in
`[tool.coverage.report]`) and deselects the live test (`-m 'not live'` in
`addopts`; run it with `uv run pytest -m live --no-cov`, three requests, a few
seconds). The docs build runs in its own workflow
(`.github/workflows/docs.yml`), on Python 3.13: the `docs` group needs it
(`[tool.uv.dependency-groups]`), because Sphinx for 3.12 holds docutils at a
version with known vulnerabilities. `docs/usage.md` mirrors the README from
"Usage" to "Errors": keep them in step when a feature changes.

`uvx pre-commit run --all-files` runs the hooks in `.pre-commit-config.yaml`
(install them once with `uvx pre-commit install`). Besides ruff, codespell,
mypy, ty and the whitespace checks, they validate `pyproject.toml`
(validate-pyproject), keep `uv.lock` in step with it (uv-lock), and check the
workflows with zizmor, actionlint and check-github-workflows. Every hook is
pinned to a commit SHA; the ruff and codespell hooks match the versions in
`uv.lock`.

Do not weaken the gate to make it pass. Fix the code, or if a rule is genuinely
wrong for a case, add a narrowly-scoped ignore with a comment explaining why.

## The API, as found

Checked live on 19 December 2026 (the catalogue in both languages, every
Portuguese table once, a few English ones).

### Limits and terms

- **No published limit:** the answers carry no rate-limit headers and the
  Swagger document states none. `RATE_LIMIT = RateLimit(requests_per_second=1.0)`
  is the client's choice; keep every request behind the throttle and never
  raise it. 429, 500, 502, 503 and 504 are retried with backoff (none was
  seen while probing).
- **Truncated bodies:** one table of 1.27 MB once arrived 33 bytes short of
  its `Content-Length` (`IncompleteRead`); fetched again it was whole.
  wrapkit retries a `ChunkedEncodingError`, which is what requests raises.
- No bot challenge was seen (a Dynatrace cookie is set; ignore it).
  `BlockedError` is raised for any HTML answer; never add code that tries to
  get past a block.
- `robots.txt` on the API host is a 404. The client sends only the requests
  a user asks for; do not add crawling (fetching every table unprompted).
- **Licence:** every one of the 65 catalogue entries has `"license":
  "https://creativecommons.org/licenses/by/4.0/"`. CC BY 4.0 asks for credit,
  a link to the licence and a note of changes; the client changes the form
  (trimmed labels, `..` and blanks to missing, text to numbers), and the
  README says so. Even so, never commit API answers: the tests use made-up
  data, as in every wrapper.

### Endpoints

- **Catalogue:** `/{PT|EN}/MinisterioJustica/Catalogo/JSON/GetDCAT-1-1`, DCAT-US
  1.1 JSON (`{"dataset": [...]}`, 65 entries, about 210 KB). Each entry:
  `identifier` (a UUID, different in PT and EN), `title`, `description`
  (Markdown: `### Descrição:` / `### Dimensões:` / `### Métricas:` and in six
  entries `### Observações:`; `Description`, `Dimensions`, `Metrics`,
  `Notes` in English), `issued`, `modified`, `license`, `publisher`
  (`foaf:name`), `temporal` (`dcat:startDate`, `dcat:endDate`),
  `accrualPeriodicity` (55 `ANNUAL`, 10 `QUARTERLY`), `dcat:keyword`,
  `dcat:landingPage` and `distribution` (JSON and CSV `dcat:accessURL` and
  `dcat:downloadURL`). The id is read from the JSON `accessURL`, so the two
  languages match by id.
- **Tables:** `/{PT|EN}/{area}/{source}/JSON/Get{table}` sends the whole
  table as a JSON list of flat objects, newest year first; no query
  parameters exist. `Download{table}` endpoints exist too (not used);
  `/CSV/` sends CSV with a BOM. The Swagger document lists 534 paths (each
  table under PT and EN, JSON and CSV, Get and Download) and
  `GetMovimentoProcessosNovoMapa`, which the catalogue does not list. It has
  no schemas: column names are the only field metadata.
- Sizes: 66 to 32,574 rows (`EscaloesDuracaoProcessosFindos`); about 60 MB
  for all 65 Portuguese tables.
- **Unknown table:** 404 with an empty body.

### The tables, as found

- The year is a JSON number (`Ano`, `Year`); everything else is text,
  measures included (`"1398"`, `"0.7938"`, `"3286027.68"`).
- `..` stands for a withheld count: in count columns 0, 1 and 2 never
  appear (checked on four tables), 3 and up do. `""` appears 261 times in
  all. Both become missing values (`_MISSING`).
- Quarterly tables (`Trimestre`: `1.º trimestre` ... `4.º trimestre`, and
  `Total`; `2.º Trimestre` capitalised in one table) carry a `Total` row per
  year; the current year's `Total` adds up the quarters published so far.
  18 tables have `Trimestre`, some of them `ANNUAL` in the catalogue.
- Every breakdown has a `Total` label (and often `N.E.`, not specified).
  Some labels end in a space or hold a double space
  (`"Agricultura, produção animal, caça,  floresta e pesca "`); the client
  trims the ends only.
- `MinisterioJustica/Equipamentos/TodosEquipamentos` (2,229 places) has a
  nested `Posicao` object (`Lat`, `Lng` as text), an always-null
  `DadosAtividade`, postcodes with the town (`"2714-556 Sintra"`) and
  phone numbers.
- The English tables rename columns and translate labels; the insolvency
  table had 1,876 rows in English against 1,883 in Portuguese.

## Conventions

- **Docstrings**: Google style: a summary line, an explanatory paragraph where
  useful, then `Args:` / `Returns:` / `Raises:`. `interrogate` and the ruff
  `D`/`DOC` rules enforce this. Comment non-obvious lines.
- **Typing**: `mypy --strict` and `ty check` must pass; annotate everything.
  `from __future__ import annotations` is on. `records` is overloaded on
  `as_polars` so callers get `pd.DataFrame` or `pl.DataFrame`.
- **Exceptions**: assign the message to a `msg` variable, then `raise` (ruff
  `EM`). Package errors derive from `JusticaError`; bad arguments (unknown
  column, a bound that is not a year, an unknown language) are `ValueError`.
- **HTTP**: every request goes through `JusticaClient._get`, which hands it to
  `BaseClient._send` with `cache=True` (cache lookup, retries, the
  throttle) and decodes the bytes as UTF-8 itself (a BOM is skipped).
  `_check` maps a web page or an error status to the package's errors. The
  User-Agent is `BaseClient`'s (`distribution = "justica-client"` and its
  installed version), sent even through a caller's session
  (`force_user_agent`). Do not name a method `_url`: `BaseClient` has one.
- **Types**: `_typed_column` decides a column's type from its values: only
  numbers and missing marks make a number column (`Int64` if all whole,
  else `float64`); a leading zero keeps a code as text. Keep the API's
  column names and order; do not rename, reshape or drop `Total` rows.
- **Filters**: applied locally, on trimmed text for labels and on numbers for
  number columns. Any collection counts as several values and an empty one is
  an error; one warning per call names the values that are not in the table.
  `start` and `end` are years on `Ano` or `Year`.
- **Cache**: off by default (`cache_dir=None`). A caller opts in with a folder
  or wrapkit's `DEFAULT_CACHE_DIR` (`~/.cache/justica`); six-hour TTL. Keep
  the default off.
- **Secrets**: none are needed.
- **Line length**: formatter targets 88; `E501` allows up to 150.
- **Imports**: fire is imported lazily (inside wrapkit's `run`) on purpose.

## Writing for human readers

Code comments, docstrings, docs, changelog entries, commit messages and PR
descriptions are read later by people who were not in the session that wrote
them. Write for those readers.

- Base public text on the final code and on facts you have checked. Describe
  the behaviour a user sees, or the problem being fixed, before the
  implementation, and use the real names of functions, files and parameters.
- Leave out abandoned approaches, intermediate edits, tool use, the local
  commands you ran, branch or draft status and the history of the session,
  unless the reader needs them to understand the change.
- A PR description says what changed and why. Do not list the checks CI
  already runs; do mention what CI cannot show, such as a run against the live
  service or a decision about the data terms.
- Keep existing comments that are still useful; change them only when the
  change makes them wrong.
- Before finishing, reread every text you changed as someone who has none of
  the session's context.

## Code review

- Be thorough: report bugs, regressions, weak or missing tests, unclear code,
  needless complexity and departures from this guide.
- Number the findings and order them by severity. Give the file and line for
  each, and mark it blocking or non-blocking.
- Review the change, not the codebase: do not report unrelated issues that
  were there before it. Do not hold human authors to rules meant only for
  agent sessions.

## Tests

- Never hit the network. HTTP is stubbed with `responses`. Register answers
  through `tests/conftest.py` (`add`, `add_catalogue`, `add_table`);
  unregistered requests fail the test.
- **Test data must be made up.** `conftest.py` builds a catalogue of three
  datasets named after real ones (`entry`, `catalogue`) and their tables
  (`quarterly_rows`, `annual_rows`, `places_rows`) with values from simple
  formulas, `..` marks and blanks. Never store or paste real DGPJ answers or
  values in the repository, even trimmed: the package ships no data.
- CLI tests drive `justica.cli.main([...])` with an argv list.
- `tests/conftest.py` loads `wrapkit.testing` (`pytest_plugins`); its autouse
  fixtures turn on `wrapkit_sleeps` (sleeps recorded, not slept; the
  `sleeps` fixture returns them), `wrapkit_fresh_throttles` and
  `isolated_home` (the default cache lands in a temporary folder), and reset
  the CLI's log handlers after each test. Never patch `wrapkit.http`
  internals.
- Add tests for every new behaviour; keep coverage healthy.

## Dependencies

- Add runtime deps with `uv add <pkg>`; dev/typing deps go in the `dev`/`typing`
  groups in `pyproject.toml`.
- A dependency used only at runtime by pandas (e.g. `pyarrow`) must be added to
  `[tool.deptry.per_rule_ignores] DEP002`, since it is not imported directly.

## Citation and data terms

Keep `CITATION.cff` and the README citation in step with each release (the
author e-mail is the GitHub no-reply address), and keep the README "Data and
terms" section true: the MIT License covers the code only; the data are the
DGPJ's under CC BY 4.0 (credit the DGPJ, link the licence, say what the
client changed); no data is shipped in the package, and the tests use
made-up values only.

## Git and releases

- Work on a branch (`feature/…`, `fix/…`, `chore/…`), open a PR, and squash-merge
  once CI is green. Reference issues with `Closes #N`.
- **Commit as the repo owner.** Do not skip hooks or bypass signing.
- **Releasing** (SemVer): after merging to `main`,
  1. move the `[Unreleased]` changelog items under a new `## [X.Y.Z] - <date>`
     section and update the compare links at the bottom;
  2. bump the version in **`pyproject.toml`**, **`CITATION.cff`** (`version` and
     `date-released`), **`src/justica/__init__.py`** (`__version__`), the README
     citation line, and **`uv.lock`** (`uv lock`);
  3. commit, push, wait for CI;
  4. `git tag -a vX.Y.Z` and `gh release create vX.Y.Z`.
- Releases publish to PyPI as `justica-client`: publishing a GitHub release runs
  `.github/workflows/publish.yml` (there is no manual trigger), which checks
  that the tag, `pyproject`, `CITATION` and `__version__` agree, then builds
  with the locked `build` group. A second job, the only one that can get a
  PyPI upload token, publishes the built files through Trusted Publishing
  (needs the Trusted Publisher and the `pypi` environment). Never build or
  run repository code in that job. Release tags (`v*`) cannot be moved or
  deleted. Actions are pinned to commit SHAs; Dependabot keeps them current.
