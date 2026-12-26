"""The HTTP and data layer: :class:`JusticaClient`.

The Direção-Geral da Política de Justiça (DGPJ), which produces Portugal's
official justice statistics, publishes them as open data through a keyless
JSON API (``https://apiestatisticas.justica.gov.pt/OpenData/api``). Each
dataset has one endpoint that sends the whole table, in Portuguese
(``/PT/...``) or English (``/EN/...``), with no query options; a DCAT
catalogue describes them all. The client fetches a table, gives its columns
proper types (counts the DGPJ withholds, shown as ``..``, become missing
values), and filters it locally.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import unicodedata
from collections.abc import Mapping
from contextlib import suppress
from numbers import Integral
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Literal,
    Unpack,
    cast,
    overload,
    override,
)

import pandas as pd
from wrapkit.client import BaseClient
from wrapkit.frames import as_polars as to_polars
from wrapkit.http import RateLimit, RetryPolicy
from wrapkit.io import write_frame
from wrapkit.log import package_logger

from justica.datasets import resolve
from justica.exceptions import (
    BlockedError,
    DatasetNotFoundError,
    JusticaError,
    JusticaHTTPError,
)
from justica.models import DatasetInfo

if TYPE_CHECKING:
    from collections.abc import Iterable

    import polars as pl
    import requests
    from wrapkit.client import ClientOptions

__all__ = ["API_ROOT", "LANGUAGES", "RATE_LIMIT", "JusticaClient", "Language"]

#: The API's root: a language folder (``PT`` or ``EN``) follows.
API_ROOT = "https://apiestatisticas.justica.gov.pt/OpenData/api"

#: The request limit the client keeps to. The API publishes none and sends
#: no rate-limit headers, so one request a second is chosen.
RATE_LIMIT = RateLimit(
    requests_per_second=1.0,
    source="none published (no rate-limit headers); one a second chosen",
)

#: The languages the API serves: Portuguese (the default) and English. The
#: two differ in column names (``Ano``, ``Year``) and labels as well as titles.
type Language = Literal["pt", "en"]
LANGUAGES: tuple[Language, ...] = ("pt", "en")

# The catalogue's path below a language folder.
_CATALOGUE = "MinisterioJustica/Catalogo/JSON/GetDCAT-1-1"

# Names the API in error messages.
_SOURCE = "the DGPJ statistics API"

# The columns of ``datasets``, in order.
_CATALOGUE_COLUMNS = (
    "dataset_id",
    "title",
    "frequency",
    "first",
    "last",
    "modified",
    "dimensions",
    "metrics",
    "license",
    "keywords",
    "description",
    "notes",
)

# The year column, by language.
_YEAR_COLUMNS = ("Ano", "Year")

# Marks of a value that is not given: ``..`` for a count the DGPJ withholds
# (counts below 3 never appear in its tables), or an empty text.
_MISSING = frozenset({"..", ""})

# A number as the API writes one: no thousands separator, a point for
# decimals, no leading zero (so a code such as "01" stays text).
_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?")

# How many values that are not in the table a warning names.
_NAMED = 10

# A year bound.
_YEAR = re.compile(r"\d{4}")


def _language(value: str) -> Language:
    """Check the ``language`` argument.

    Args:
        value: ``pt`` or ``en`` (case ignored).

    Returns:
        The language, lower case.

    Raises:
        ValueError: For any other value.
    """
    lower = str(value).strip().lower()
    for language in LANGUAGES:
        if lower == language:
            return language
    msg = f"language must be 'pt' or 'en', got {value!r}."
    raise ValueError(msg)


def _folded(text: str) -> str:
    """Lower-case a text and strip its accents, for searching.

    Args:
        text: The text.

    Returns:
        The text without accents, lower case.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _year_bound(value: object, name: str) -> int:
    """Read a ``start`` or ``end`` bound: a year.

    Args:
        value: A year as text or a whole number (``2020``), also one taken
            from a table: a numpy integer, or a float such as ``2020.0``.
        name: The argument's name, for the message.

    Returns:
        The year.

    Raises:
        ValueError: If it is not a four-digit year.
    """
    # numpy registers its integers as numbers.Integral; its float64 is a float.
    if (isinstance(value, Integral) and not isinstance(value, bool)) or (
        isinstance(value, float) and value.is_integer()
    ):
        text = str(int(value))
    elif isinstance(value, str):
        text = value.strip()
    else:
        text = ""
    if not _YEAR.fullmatch(text):
        msg = f"{name} must be a year such as 2020, got {value!r}."
        raise ValueError(msg)
    return int(text)


def _typed_column(column: pd.Series) -> pd.Series:
    """Give a column of the API's answer its type.

    The API sends measures as text (``"1398"``, ``"0.7938"``, ``".."``).
    A column whose every value is a number or a missing mark becomes
    numeric: ``Int64`` when every number is whole, else ``float64``; the
    marks become missing values. Other text is trimmed and kept as text, and
    whole-number columns sent as numbers (the year) become ``Int64``.

    Args:
        column: The column as decoded from JSON.

    Returns:
        The typed column.
    """
    if pd.api.types.is_integer_dtype(column):
        return column.astype("Int64")
    # Floats and booleans are already typed; only text needs reading.
    if not (
        pd.api.types.is_object_dtype(column) or pd.api.types.is_string_dtype(column)
    ):
        return column
    values = column.dropna()
    if not all(isinstance(v, str) for v in values):
        return column
    texts = column.map(lambda v: v.strip() if isinstance(v, str) else v)
    present = [t for t in texts.dropna() if t not in _MISSING]
    if not present or not all(_NUMBER.fullmatch(t) for t in present):
        return texts
    numbers = pd.to_numeric(texts.map(lambda t: None if t in _MISSING else t))
    if all("." not in t for t in present):
        return numbers.astype("Int64")
    return numbers.astype("float64")


def _table(rows: object, dataset_id: str) -> pd.DataFrame:
    """Turn the API's answer for a dataset into a typed frame.

    Args:
        rows: The decoded JSON: a list of records (objects).
        dataset_id: The dataset's id, for the message.

    Returns:
        One row per record, one column per key in the API's order; a nested
        object (a map position) becomes columns such as ``Posicao.Lat``.

    Raises:
        JusticaError: If the answer is not a list of objects.
    """
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        msg = f"{_SOURCE} sent {dataset_id} in an unexpected shape: {str(rows)[:200]}"
        raise JusticaError(msg)
    if not rows:
        return pd.DataFrame()
    frame = pd.json_normalize(rows)
    return pd.DataFrame(
        {name: _typed_column(frame[name]) for name in frame.columns},
        index=pd.RangeIndex(len(frame)),
    )


def _values(name: str, given: object) -> list[Any]:
    """Return the values of a filter as a list.

    Args:
        name: The column filtered on, for the message.
        given: One value, or any collection of them: a list, a set, a range,
            an array, a pandas column, an iterator.

    Returns:
        The values, one or more.

    Raises:
        ValueError: If the collection is empty, or holds something other than
            single values (a dict counts as such).
    """
    several = pd.api.types.is_list_like(given) and not isinstance(given, Mapping)
    values = list(cast("Iterable[Any]", given)) if several else [given]
    if not values:
        msg = f"The filter on {name!r} has no values."
        raise ValueError(msg)
    if not all(pd.api.types.is_scalar(v) for v in values):
        msg = f"The filter on {name!r} must be one value or a list of values, got {given!r}."
        raise ValueError(msg)
    return values


def _number(value: object) -> float | str:
    """Read a filter value as a number, to compare it with a number column.

    Args:
        value: A number, or text as the API writes one (``"1"``, ``"0.5"``).

    Returns:
        The number, or the value's text if it is not one (``True`` is none).
    """
    text = str(value).strip()
    for kind in (int, float):  # a long code would lose digits as a float
        with suppress(ValueError):
            return kind(text)
    return text


def _kept(frame: pd.DataFrame, name: str, given: object) -> tuple[pd.Series, list[str]]:
    """Return the rows whose column ``name`` holds one of some values.

    Args:
        frame: The table.
        name: A column of it.
        given: One value, or a collection of them (see :func:`_values`),
            compared as numbers in a number column (``"1"`` matches 1.0) and
            as trimmed text in any other. A missing value matches the empty
            cells.

    Returns:
        A boolean mask, and the values that no row of the table holds.

    Raises:
        ValueError: If the column is missing or the values cannot be used.
    """
    if name not in frame.columns:
        columns = ", ".join(map(str, frame.columns))
        msg = f"No column {name!r} to filter on; the columns are: {columns}."
        raise ValueError(msg)
    values = _values(name, given)
    cells = frame[name]
    number = pd.api.types.is_numeric_dtype(cells.dtype) and cells.dtype != bool
    if not number:
        cells = cells.astype("string").str.strip()
    read = _number if number else lambda v: str(v).strip()
    # None stands for a missing value, in the filter and in the table.
    keys = [None if pd.isna(v) else read(v) for v in values]
    empty = cells.isna()
    held: set[object] = set(cells[~empty])
    mask = cells.isin(held.intersection(keys)) | (empty & (None in keys))
    if empty.any():
        held.add(None)
    absent = [str(v) for v, key in zip(values, keys, strict=True) if key not in held]
    return mask.fillna(value=False).astype(bool), absent


class JusticaClient(BaseClient):
    """Client for the DGPJ's justice statistics API.

    Every method that takes a dataset accepts its id
    (``Tribunais/Judiciais1Instancia/InsolvenciasDecretadas``) or one of the
    short names in :data:`justica.SHORTCUTS` (``insolvencies``).

    The client keeps to :data:`RATE_LIMIT`, one request a second. Answers
    can be cached on disk (off by default) for six hours.

    Example:
        >>> from justica import JusticaClient
        >>> with JusticaClient() as client:  # doctest: +SKIP
        ...     frame = client.records("insolvencies", start=2020)
    """

    distribution: ClassVar[str] = "justica-client"
    project_url: ClassVar[str] = "https://github.com/hmorao95/justica-client"
    default_base_url: ClassVar[str] = API_ROOT
    # The largest tables are a few megabytes of JSON.
    default_timeout: ClassVar[float] = 120.0
    rate_limit = RATE_LIMIT
    retry_policy: ClassVar[RetryPolicy] = RetryPolicy(
        statuses=frozenset({429, 500, 502, 503, 504}),
        retry_after_statuses=frozenset({429, 503}),
    )
    logger = package_logger("justica")
    error_class: ClassVar[type[Exception]] = JusticaError
    default_cache_ttl: ClassVar[float] = 6 * 3600.0
    force_user_agent: ClassVar[bool] = True

    def __init__(self, **options: Unpack[ClientOptions]) -> None:
        """Set the client up; performs no network access.

        Args:
            **options: Keyword-only options of wrapkit's ``BaseClient``:
                ``timeout`` (seconds, default 120), ``session`` (a
                ``requests.Session`` to send through), ``requests_per_second``
                (at most 1), ``max_retries``, ``cache_dir`` (a folder, or
                wrapkit's ``DEFAULT_CACHE_DIR`` for ``~/.cache/justica``;
                ``None``, the default, turns the cache off) and
                ``cache_ttl`` (seconds, default six hours).
        """
        super().__init__(**options)
        # The catalogue already read, by language: it describes every
        # dataset and changes a few times a year.
        self._catalogues: dict[Language, dict[str, DatasetInfo]] = {}

    # ------------------------------------------------------------------ #
    # HTTP
    # ------------------------------------------------------------------ #
    @override
    def _check(self, resp: requests.Response, label: str) -> None:
        """Map a web page or an error status to the package's errors.

        Args:
            resp: The answer.
            label: The request's name, for messages.

        Raises:
            BlockedError: For a web page (the API answers JSON).
            JusticaHTTPError: For a status of 400 or more.
        """
        if "html" in resp.headers.get("Content-Type", "").lower():
            msg = (
                f"{_SOURCE} answered {label} with a web page (HTTP "
                f"{resp.status_code}), not data: a block or maintenance."
            )
            raise BlockedError(msg)
        if resp.status_code < 400:  # ruff: ignore[magic-value-comparison] - the first error status
            return
        url = resp.url.split("?", 1)[0]
        raise JusticaHTTPError(resp.status_code, url, resp.text.strip()[:200])

    def _endpoint(self, language: Language, path: str) -> str:
        """Return the URL of a path below a language folder.

        Args:
            language: ``pt`` or ``en``.
            path: The path, as ``MinisterioJustica/Catalogo/JSON/GetDCAT-1-1``.

        Returns:
            The full URL.
        """
        return f"{self.base_url.rstrip('/')}/{language.upper()}/{path}"

    def _get(self, url: str, label: str) -> Any:
        """Send a GET through the throttle, the retries and the cache.

        Args:
            url: The full URL.
            label: The request's name, for logs and messages.

        Returns:
            The decoded JSON.

        Raises:
            JusticaError: If the answer is not JSON.
        """
        resp = self._send("GET", url, label=label, cache=True)
        try:
            # Decoded here: a byte-order mark would trip requests' own decoder.
            return json.loads(resp.content.decode("utf-8-sig"))
        except ValueError:
            msg = f"{_SOURCE} answered {label} with something other than JSON."
            raise JusticaError(msg) from None

    # ------------------------------------------------------------------ #
    # Catalogue
    # ------------------------------------------------------------------ #
    def _catalogue(self, language: Language) -> dict[str, DatasetInfo]:
        """Read the catalogue once per language.

        Args:
            language: ``pt`` or ``en``.

        Returns:
            Dataset id to description, in the catalogue's order.

        Raises:
            JusticaError: If the catalogue has no ``dataset`` list.
        """
        if language not in self._catalogues:
            data = self._get(
                self._endpoint(language, _CATALOGUE), f"catalogue ({language})"
            )
            items = data.get("dataset") if isinstance(data, dict) else None
            if not isinstance(items, list):
                msg = f"{_SOURCE} sent a catalogue without a dataset list."
                raise JusticaError(msg)
            infos = (DatasetInfo.from_json(i) for i in items if isinstance(i, dict))
            self._catalogues[language] = {
                info.dataset_id: info for info in infos if info is not None
            }
        return self._catalogues[language]

    def datasets(
        self, search: str | None = None, *, language: Language = "pt"
    ) -> pd.DataFrame:
        """List the API's datasets.

        Args:
            search: Words that must all appear in a dataset's id, title,
                description, dimensions, metrics, notes or keywords (case and
                accents ignored); ``None`` lists every dataset.
            language: ``pt`` (default) or ``en``, the catalogue's language.

        Returns:
            One row per dataset: ``dataset_id``, ``title``, ``frequency``,
            ``first`` and ``last`` (days covered), ``modified``,
            ``dimensions``, ``metrics``, ``license``, ``keywords`` (joined by
            ``"; "``), ``description`` and ``notes``, ordered by id.
        """
        infos = self._catalogue(_language(language)).values()
        words = _folded(search or "").split()
        rows = [
            info.as_row() for info in infos if all(w in _haystack(info) for w in words)
        ]
        frame = pd.DataFrame(rows, columns=list(_CATALOGUE_COLUMNS))
        return frame.sort_values("dataset_id", ignore_index=True)

    def dataset(self, dataset: str, *, language: Language = "pt") -> DatasetInfo:
        """Describe a dataset, as the catalogue does.

        Args:
            dataset: A dataset id or short name.
            language: ``pt`` (default) or ``en``.

        Returns:
            The description.

        Raises:
            DatasetNotFoundError: If the catalogue has no such dataset.
        """
        dataset_id = resolve(dataset)
        catalogue = self._catalogue(_language(language))
        found = {key.lower(): info for key, info in catalogue.items()}.get(
            dataset_id.lower()
        )
        if found is None:
            raise DatasetNotFoundError(dataset_id)
        return found

    # ------------------------------------------------------------------ #
    # Records
    # ------------------------------------------------------------------ #
    @overload
    def records(
        self,
        dataset: str,
        filters: Mapping[str, object] | None = ...,
        *,
        start: int | str | None = ...,
        end: int | str | None = ...,
        language: Language = ...,
        as_polars: Literal[False] = ...,
    ) -> pd.DataFrame: ...

    @overload
    def records(
        self,
        dataset: str,
        filters: Mapping[str, object] | None = ...,
        *,
        start: int | str | None = ...,
        end: int | str | None = ...,
        language: Language = ...,
        as_polars: Literal[True],
    ) -> pl.DataFrame: ...

    def records(
        self,
        dataset: str,
        filters: Mapping[str, object] | None = None,
        *,
        start: int | str | None = None,
        end: int | str | None = None,
        language: Language = "pt",
        as_polars: bool = False,
    ) -> pd.DataFrame | pl.DataFrame:
        """Fetch a dataset's table, whole or filtered, as a typed frame.

        The API sends the whole table in one answer; filters and year bounds
        are applied by the client.

        Args:
            dataset: A dataset id or short name.
            filters: Column name to the value, or values, to keep:
                ``{"TipoPessoa": "Pessoa singular", "Trimestre": "Total"}``.
                Any collection counts as several values: a list, a range, an
                array, a pandas column. Labels are compared as trimmed text
                (case and accents count), years and measures as numbers; see
                a column's values with ``frame[col].unique()``. ``None``
                keeps the rows without a value. A warning names the values
                that are nowhere in the table.
            start: The first year kept (``2020``), on the ``Ano`` (``Year``)
                column; ``frame["Ano"].max()`` can be passed as it is.
            end: The last year kept.
            language: ``pt`` (default) for Portuguese column names and labels,
                or ``en`` for English.
            as_polars: Return a polars frame (needs the ``polars`` extra).

        Returns:
            One row per record, in the API's order (newest first), one
            column per field. Measures are ``Int64`` (counts) or ``float64``
            (rates, durations, euros), with counts the DGPJ withholds
            (``..``) and blanks as missing values; the year is ``Int64``;
            labels stay text, trimmed. Totals are rows like any other (a
            ``Total`` label), as published.

        Raises:
            DatasetNotFoundError: If the API has no such dataset.
            ValueError: If a filter names a missing column or has no values,
                a bound is not a year, or bounds are given for a table
                without a year column.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by the helpers
        dataset_id = resolve(dataset)
        lang = _language(language)
        frame = self._fetch(dataset_id, lang)
        mask = pd.Series(data=True, index=frame.index)
        unknown: dict[str, None] = {}  # A dict keeps the order, each name once.
        for name, values in (filters or {}).items():
            rows, absent = _kept(frame, str(name), values)
            mask &= rows
            unknown |= dict.fromkeys(f"{name}={value}" for value in absent)
        if unknown:
            more = len(unknown) - _NAMED
            self.logger.warning(
                "%s has no row with %s%s. Values are compared whole; case and "
                "accents count.",
                dataset_id,
                "; ".join(list(unknown)[:_NAMED]),
                f" and {more} more" if more > 0 else "",
            )
        if start is not None or end is not None:
            year = next((c for c in _YEAR_COLUMNS if c in frame.columns), None)
            if year is None:
                msg = f"Dataset {dataset_id} has no year column, so start and end do not apply."
                raise ValueError(msg)
            if start is not None:
                mask &= (frame[year] >= _year_bound(start, "start")).fillna(value=False)
            if end is not None:
                mask &= (frame[year] <= _year_bound(end, "end")).fillna(value=False)
        result = frame.loc[mask.to_numpy()].reset_index(drop=True)
        return to_polars(result, self.distribution) if as_polars else result

    def _fetch(self, dataset_id: str, language: Language) -> pd.DataFrame:
        """Fetch and type a dataset's whole table.

        Args:
            dataset_id: The dataset's id (``area/source/table``).
            language: ``pt`` or ``en``.

        Returns:
            The typed table.

        Raises:
            DatasetNotFoundError: If the API answers 404.
            JusticaHTTPError: For another error status.
        """
        area, source, table = dataset_id.split("/")
        url = self._endpoint(language, f"{area}/{source}/JSON/Get{table}")
        try:
            rows = self._get(url, dataset_id)
        except JusticaHTTPError as exc:
            if exc.status_code == 404:  # ruff: ignore[magic-value-comparison] - Not Found
                raise DatasetNotFoundError(dataset_id) from exc
            raise
        return _table(rows, dataset_id)

    # ------------------------------------------------------------------ #
    # Files
    # ------------------------------------------------------------------ #
    def to_file(
        self,
        output: str | Path,
        dataset: str,
        filters: Mapping[str, object] | None = None,
        **options: Any,
    ) -> int:
        """Write a dataset's table to a CSV, Excel, Parquet or JSON file.

        The format follows the extension (``.csv``, ``.xlsx``, ``.parquet``,
        ``.json``). Fetching again and writing over the file brings it up to
        date: the API always sends the whole table.

        Args:
            output: The file to write; its folder must exist.
            dataset: A dataset id or short name.
            filters: See :meth:`records`.
            **options: Any other keyword option of :meth:`records` (not
                ``as_polars``).

        Returns:
            The number of rows written.

        Raises:
            ValueError: If no row matches although the file exists and holds
                something else than an empty table. It is left as it was.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by _write
        frame = self.records(dataset, filters, **options, as_polars=False)
        _write(frame, Path(output))
        return len(frame)


def _write(frame: pd.DataFrame, path: Path) -> None:
    """Write a frame to a file, in place of an earlier one once it is complete.

    The file is copied from the private folder that ``write_frame`` works in:
    a file moved out of that one could be opened only by its owner on Windows.

    Args:
        frame: The table.
        path: The file to write.

    Raises:
        OSError: If the file's folder does not exist or takes no new files.
        ValueError: If the frame has no rows and the file holds something else
            than such a table.
    """
    if not path.parent.is_dir():
        msg = f"Cannot save file into a non-existent directory: '{path.parent}'"
        raise OSError(msg)
    folder = path.with_name(f".justica-{secrets.token_hex(8)}")
    # On Windows the mode 0o700 would make this folder private too.
    folder.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    try:
        whole = write_frame(frame, folder / path.name)
        # The same table gives the same bytes, so writing no rows again is fine.
        if frame.empty and path.exists() and path.read_bytes() != whole.read_bytes():
            msg = (
                f"The selection has no rows, so {path} was left as it was; "
                "delete it to write an empty table."
            )
            raise ValueError(msg)
        copy = folder / "copy"
        shutil.copyfile(whole, copy)
        copy.replace(path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _haystack(info: DatasetInfo) -> str:
    """Return the text a catalogue search looks in, folded.

    Args:
        info: A dataset's description.

    Returns:
        Its id, title, description, dimensions, metrics, notes and keywords,
        lower case and without accents.
    """
    parts: Iterable[str | None] = (
        info.dataset_id,
        info.title,
        info.description,
        info.dimensions,
        info.metrics,
        info.notes,
        *info.keywords,
    )
    return _folded(" ".join(p for p in parts if p))
