"""Command-line interface for the :mod:`justica` package, powered by python-fire.

`Fire <https://github.com/google/python-fire>`_ turns the :class:`JusticaCLI`
class into a CLI: each public method becomes a subcommand and its parameters
become flags. ``--log-level``, ``--log-file``, ``--requests-per-second``,
``--cache-dir``, ``--no-cache`` and ``--language`` are constructor flags
shared by every subcommand.

Examples:
    Find datasets, see the short names, describe one::

        justica datasets insolvências
        justica shortcuts
        justica info insolvencies

    A table to stdout, or to a CSV / Excel / Parquet / JSON file::

        justica data insolvencies --start 2020
        justica data insolvencies --filters "TipoPessoa=Pessoa singular;Trimestre=Total"
        justica --language en data crimes --start 2015
        justica to-file insolvencies.csv insolvencies

    Progress on stderr and a full debug log::

        justica data court-cases --log-level info --log-file justica.log
"""

from __future__ import annotations

import io
import sys
from typing import TYPE_CHECKING, Any

import pandas as pd
import requests
from wrapkit.cli import as_text, literal_keeping_codes, run, set_parse_fns
from wrapkit.http import QuotaExhausted
from wrapkit.log import configure_logging, package_logger

from justica.client import JusticaClient, _language
from justica.datasets import SHORTCUTS
from justica.exceptions import JusticaError

if TYPE_CHECKING:
    from wrapkit.cache import CacheDir

    from justica.client import Language

# The package logger (the client logs to it); the CLI attaches its handlers here.
_log = package_logger("justica")

# Marks the handlers the CLI installs, so reconfiguring replaces them instead of
# stacking duplicates.
_CLI_HANDLER_FLAG = "_justica_cli_handler"

# Boolean flags, pinned to ``True`` so a bare flag works in any position
# (``justica --no-cache info insolvencies``).
_BOOL_FLAGS = ("no_cache",)


def _filters(value: Any) -> dict[str, Any] | None:
    """Read the ``--filters`` flag.

    Two spellings work: a dict, as Fire reads ``{Trimestre: Total}``, and a
    text ``"TipoPessoa=Pessoa singular|Total;Trimestre=Total"`` (columns
    joined by ``;``, values by ``|``, so values may hold commas).

    Args:
        value: What Fire parsed, or ``None``.

    Returns:
        Column name to a value or a list of values, or ``None`` for no filter.

    Raises:
        ValueError: If a text part has no ``=``, or a column is given twice.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, dict):
        return {str(k): v for k, v in value.items()}
    filters: dict[str, Any] = {}
    for part in str(value).split(";"):
        if not part.strip():
            continue
        key, sep, values = part.partition("=")
        if not sep or not key.strip():
            msg = f"--filters must look like 'column=value1|value2;other=value', got {value!r}."
            raise ValueError(msg)
        name = key.strip()
        if name in filters:
            msg = f"--filters gives {name} twice; write its values as {name}=a|b."
            raise ValueError(msg)
        items = [v.strip() for v in values.split("|")]
        filters[name] = items[0] if len(items) == 1 else items
    return filters or None


def _csv(frame: pd.DataFrame) -> str:
    """Write a frame as CSV text without the last line end, which Fire prints.

    Args:
        frame: The frame.

    Returns:
        The CSV text.
    """
    return frame.to_csv(index=False, lineterminator="\n").removesuffix("\n")


class JusticaCLI:
    """Query the Portuguese justice statistics (DGPJ open data API)."""

    def __init__(
        self,
        log_level: str = "WARNING",
        log_file: str | None = None,
        requests_per_second: float | None = None,
        cache_dir: str | None = None,
        no_cache: bool = False,
        language: str = "pt",
    ) -> None:
        """Capture options shared by every subcommand and set up logging.

        Args:
            log_level: Console log threshold: ``DEBUG``, ``INFO``, ``WARNING``
                (default, quiet) or ``ERROR``. Log lines go to stderr, so
                command output on stdout stays clean.
            log_file: Append a full DEBUG log with timestamps to this file.
            requests_per_second: Request rate; by default the most allowed
                (one a second). A slower rate is fine; a faster one is an
                error.
            cache_dir: Cache answers in this directory (off by default).
            no_cache: Do not use a cache, even with ``--cache-dir``.
            language: ``pt`` (default) or ``en``: the language of titles,
                column names and labels.
        """
        configure_logging(
            _log, log_level, str(log_file) if log_file else None, flag=_CLI_HANDLER_FLAG
        )
        # Stored privately so Fire does not expose them as their own subcommands.
        self._requests_per_second = requests_per_second
        self._cache_dir = cache_dir
        self._no_cache = no_cache
        self._language: Language = _language(str(language))

    def _client(self) -> JusticaClient:
        """Build a client configured with the shared options.

        Returns:
            A new :class:`JusticaClient`.
        """
        cache_dir: CacheDir = None
        if self._cache_dir and not self._no_cache:
            cache_dir = str(self._cache_dir)
        return JusticaClient(
            requests_per_second=self._requests_per_second, cache_dir=cache_dir
        )

    def datasets(self, *words: str) -> str:
        """List the datasets, or those matching some words, as CSV.

        Args:
            *words: Words to look for (case and accents ignored); none lists
                every dataset.

        Returns:
            One CSV row per dataset: id, title, frequency, first and last
            day, last change, dimensions, metrics (licence, keywords,
            description and notes left out; see ``info``).
        """
        with self._client() as client:
            frame = client.datasets(
                " ".join(str(w) for w in words) or None, language=self._language
            )
        return _csv(frame.drop(columns=["license", "keywords", "description", "notes"]))

    def shortcuts(self) -> str:  # ruff: ignore[unused-self] - a Fire subcommand
        """List the short names that stand for dataset ids, as CSV.

        Returns:
            One CSV row per short name: name, dataset id, description.
        """
        frame = pd.DataFrame(
            [(name, s.dataset_id, s.description) for name, s in SHORTCUTS.items()],
            columns=["name", "dataset_id", "description"],
        )
        return _csv(frame)

    def info(self, dataset: str) -> dict[str, Any]:
        """Describe a dataset.

        Args:
            dataset: A dataset id or short name.

        Returns:
            Its id, title, description, dimensions, metrics, notes,
            frequency, days covered, last change, licence, publisher and page.
        """
        with self._client() as client:
            meta = client.dataset(str(dataset), language=self._language)
        return {
            "dataset_id": meta.dataset_id,
            "title": meta.title,
            "description": meta.description,
            "dimensions": meta.dimensions,
            "metrics": meta.metrics,
            "notes": meta.notes,
            "frequency": meta.frequency,
            "first": meta.first.isoformat() if meta.first else None,
            "last": meta.last.isoformat() if meta.last else None,
            "modified": meta.modified.isoformat() if meta.modified else None,
            "license": meta.license,
            "publisher": meta.publisher,
            "landing_page": meta.landing_page,
        }

    def data(
        self,
        dataset: str,
        filters: Any = None,
        start: str | None = None,
        end: str | None = None,
    ) -> str:
        """Fetch a dataset's table and return it as CSV text (stdout).

        Args:
            dataset: A dataset id or short name.
            filters: ``"column=value1|value2;other=value"`` or a dict.
            start: The first year kept (``2020``).
            end: The last year kept.

        Returns:
            The rows as CSV text.
        """
        with self._client() as client:
            frame = client.records(
                str(dataset),
                _filters(filters),
                start=as_text(start),
                end=as_text(end),
                language=self._language,
            )
        return _csv(frame)

    def to_file(
        self,
        output: str,
        dataset: str,
        filters: Any = None,
        start: str | None = None,
        end: str | None = None,
    ) -> str:
        """Write a dataset's table to a file (``justica to-file PATH DATASET``).

        The format follows the extension: ``.csv``, ``.xlsx``, ``.parquet`` or
        ``.json``.

        Args:
            output: The file to write.
            dataset: A dataset id or short name.
            filters: See ``data``.
            start: See ``data``.
            end: See ``data``.

        Returns:
            A status line with the number of rows written.
        """
        with self._client() as client:
            rows = client.to_file(
                output,
                str(dataset),
                _filters(filters),
                start=as_text(start),
                end=as_text(end),
                language=self._language,
            )
        return f"Wrote {rows} rows to {output}"


def _filters_arg(text: str) -> object:
    """Parse the raw ``--filters`` text as Fire would, keeping codes as text.

    A dict (``{Trimestre: Total}``) is parsed with leading-zero codes kept as
    text; the ``column=values;...`` spelling is passed on untouched.

    Args:
        text: The argument as typed.

    Returns:
        The parsed dict (or list), or the text itself.
    """
    if text.lstrip()[:1] in {"{", "["}:
        return literal_keeping_codes(text)
    return text


def _text_arg(text: str) -> str:
    """Keep a flag's text as typed (Fire would read ``2024`` as a number).

    Args:
        text: The argument as typed.

    Returns:
        The same text.
    """
    return text


# Keep leading-zero codes ("01") as text inside a dict filter, and bounds as
# typed.
set_parse_fns(
    JusticaCLI,
    {"filters": _filters_arg, "start": _text_arg, "end": _text_arg},
)


def main(argv: list[str] | None = None) -> Any:
    """Entry point for the ``justica`` console script.

    Args:
        argv: Optional argument list; defaults to ``sys.argv`` when ``None``.
            Passing a list lets tests drive the CLI without touching argv.

    Returns:
        Whatever the invoked subcommand returns (also printed by Fire).

    Raises:
        SystemExit: With code 1 after printing a concise message for an expected
            error (API failure, network failure, unknown dataset, invalid
            arguments, an output path that cannot be written).
    """  # ruff: ignore[extraneous-docstring-exception] - raised by wrapkit's run
    return run(
        JusticaCLI,
        name="justica",
        logger=_log,
        expected=(
            JusticaError,
            QuotaExhausted,
            ValueError,
            requests.RequestException,
            OSError,
        ),
        argv=argv,
        bool_flags=_BOOL_FLAGS,
    )


def _utf8_pipes() -> None:
    """Write UTF-8 to stdout and stderr when they are pipes or files.

    On Windows, Python writes to a pipe or a file in the ANSI code page
    (cp1252), so Portuguese text piped to another program or redirected to a
    file could arrive garbled. An interactive console is left alone: Python
    already writes Unicode to it.
    """
    for stream in (sys.__stdout__, sys.__stderr__):
        if isinstance(stream, io.TextIOWrapper) and not stream.isatty():
            stream.reconfigure(encoding="utf-8")


def cli() -> None:
    """Run the ``justica`` console script (and ``python -m justica``).

    The console-script wrapper passes the entry point's return value to
    ``sys.exit``, which would print a command's output a second time, to
    stderr, and exit with status 1. Fire has already printed it, so it is
    dropped here and a successful command exits 0. Piped output is UTF-8.
    """
    _utf8_pipes()
    main()
