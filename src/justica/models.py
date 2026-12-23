"""Dataset descriptions read from the API's DCAT catalogue: :class:`DatasetInfo`.

The catalogue (``MinisterioJustica/Catalogo/JSON/GetDCAT-1-1``) describes
every dataset in DCAT-US 1.1 JSON. Each description is short Markdown with
three or four sections (``### Descrição:``, ``### Dimensões:``,
``### Métricas:`` and sometimes ``### Observações:``; ``Description``,
``Dimensions``, ``Metrics`` and ``Notes`` in English), which
:class:`DatasetInfo` keeps apart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pandas as pd

if TYPE_CHECKING:
    import datetime as dt

__all__ = ["DatasetInfo", "dataset_id_of"]

# A section heading of a catalogue description, as in "### Dimensões:". The
# spaces and the colon are trimmed in ``_sections``: matching them here would
# take cubic time on a heading with a long run of spaces.
_HEADING = re.compile(r"^###(.+)$", re.MULTILINE)

# Section headings, Portuguese and English, to the attribute they fill.
_SECTIONS = {
    "descrição": "description",
    "description": "description",
    "dimensões": "dimensions",
    "dimensions": "dimensions",
    "métricas": "metrics",
    "metrics": "metrics",
    "observações": "notes",
    "notes": "notes",
}

# The JSON endpoint of a dataset: .../api/<LANG>/<area>/<source>/JSON/Get<table>.
_ENDPOINT = re.compile(
    r"/api/[A-Za-z]{2}/([A-Za-z0-9]+)/([A-Za-z0-9]+)/JSON/Get([A-Za-z0-9]+)/?$"
)


def dataset_id_of(url: str) -> str | None:
    """Read a dataset's id from the URL of its JSON endpoint.

    Args:
        url: A distribution's ``dcat:accessURL``, as in
            ``.../api/PT/Tribunais/Judiciais1Instancia/JSON/GetInsolvenciasDecretadas``.

    Returns:
        ``Tribunais/Judiciais1Instancia/InsolvenciasDecretadas``, or ``None``
        for a URL of another shape.
    """
    found = _ENDPOINT.search(url.split("?", 1)[0])
    return "/".join(found.groups()) if found else None


def _sections(text: str) -> dict[str, str]:
    """Split a catalogue description into its sections.

    Args:
        text: The Markdown description.

    Returns:
        Attribute name (``description``, ``dimensions``, ``metrics``,
        ``notes``) to the section's text, trimmed. Text before the first
        heading, or a description without headings, is the description.
    """
    parts = _HEADING.split(text)
    found: dict[str, str] = {}
    if parts[0].strip():
        found["description"] = parts[0].strip()
    for heading, body in zip(parts[1::2], parts[2::2], strict=True):
        name = _SECTIONS.get(heading.strip().removesuffix(":").rstrip().lower())
        if name and body.strip():
            found[name] = body.strip()
    return found


def _stamp(value: object) -> pd.Timestamp | None:
    """Read a catalogue date and time (``2026-09-17T00:00:00``).

    Args:
        value: The text, or anything else.

    Returns:
        A naive timestamp, or ``None`` for a missing or unreadable value.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return pd.Timestamp(value.strip())
    except ValueError:
        return None


def _day(value: object) -> dt.date | None:
    """Read a catalogue date and keep only the day.

    Args:
        value: The text, or anything else.

    Returns:
        The day, or ``None`` for a missing or unreadable value.
    """
    stamp = _stamp(value)
    return None if stamp is None else stamp.date()


@dataclass(frozen=True)
class DatasetInfo:
    """A dataset as the catalogue describes it.

    Attributes:
        dataset_id: The dataset's id: its endpoint's path, ``area/source/table``.
        title: The title, in the catalogue's language.
        description: What the dataset holds.
        dimensions: The breakdowns, as the catalogue lists them (``Ano,
            trimestre, tipo de pessoa, atividade económica (secção)``).
        metrics: The measures (``Número de processos``).
        notes: The catalogue's remarks, if any.
        frequency: ``annual`` or ``quarterly``, the catalogue's
            ``accrualPeriodicity`` (some annual datasets still carry
            quarters for recent years).
        first: The first day covered.
        last: The last day covered.
        issued: When the dataset was first published.
        modified: When it last changed.
        license: The licence's URL (Creative Commons BY 4.0 for every dataset
            on 19 December 2026).
        publisher: The publisher (the Direção-Geral da Política de Justiça).
        keywords: The catalogue's keywords.
        landing_page: The dataset's page on the statistics portal.
        identifier: The catalogue's identifier (a UUID; the Portuguese and
            English catalogues use different ones).
    """

    dataset_id: str
    title: str
    description: str | None = None
    dimensions: str | None = None
    metrics: str | None = None
    notes: str | None = None
    frequency: str | None = None
    first: dt.date | None = None
    last: dt.date | None = None
    issued: pd.Timestamp | None = None
    modified: pd.Timestamp | None = None
    license: str | None = None
    publisher: str | None = None
    keywords: tuple[str, ...] = ()
    landing_page: str | None = None
    identifier: str | None = None

    @classmethod
    def from_json(cls, item: dict[str, Any]) -> DatasetInfo | None:
        """Build a description from one entry of the catalogue's ``dataset`` list.

        Args:
            item: The entry.

        Returns:
            The description, or ``None`` for an entry without a JSON endpoint
            of the usual shape (it cannot be fetched by id).
        """
        dataset_id = None
        for dist in item.get("distribution") or []:
            if (
                isinstance(dist, dict)
                and dist.get("dcat:mediaType") == "application/json"
            ):
                dataset_id = dataset_id_of(str(dist.get("dcat:accessURL") or ""))
                if dataset_id:
                    break
        if dataset_id is None:
            return None
        sections = _sections(str(item.get("description") or ""))
        temporal = item.get("temporal") or {}
        publisher = item.get("publisher") or {}
        periodicity = str(item.get("accrualPeriodicity") or "")
        return cls(
            dataset_id=dataset_id,
            title=str(item.get("title") or "").strip(),
            description=sections.get("description"),
            dimensions=sections.get("dimensions"),
            metrics=sections.get("metrics"),
            notes=sections.get("notes"),
            frequency=periodicity.rsplit("/", 1)[-1].lower() or None,
            first=_day(temporal.get("dcat:startDate")),
            last=_day(temporal.get("dcat:endDate")),
            issued=_stamp(item.get("issued")),
            modified=_stamp(item.get("modified")),
            license=item.get("license") or None,
            publisher=publisher.get("foaf:name")
            if isinstance(publisher, dict)
            else None,
            keywords=tuple(str(k).strip() for k in item.get("dcat:keyword") or ()),
            landing_page=item.get("dcat:landingPage") or None,
            identifier=item.get("identifier") or None,
        )

    def as_row(self) -> dict[str, Any]:
        """Return the description as one row of :meth:`JusticaClient.datasets`.

        Returns:
            Column name to value; keywords joined by ``"; "``.
        """
        return {
            "dataset_id": self.dataset_id,
            "title": self.title,
            "frequency": self.frequency,
            "first": self.first,
            "last": self.last,
            "modified": self.modified,
            "dimensions": self.dimensions,
            "metrics": self.metrics,
            "license": self.license,
            "keywords": "; ".join(self.keywords) or None,
            "description": self.description,
            "notes": self.notes,
        }
