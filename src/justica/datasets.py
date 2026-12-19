"""Short names for the datasets most used in economic work, and ``resolve``.

A dataset's id is the path of its endpoint below the API's language folder,
three names joined by ``/``: the area, the source and the table
(``Tribunais/Judiciais1Instancia/InsolvenciasDecretadas``). Every method of
:class:`~justica.JusticaClient` that takes a dataset also accepts one of the
short names below.
"""

from __future__ import annotations

import re
from typing import NamedTuple

__all__ = ["SHORTCUTS", "Shortcut", "resolve"]


class Shortcut(NamedTuple):
    """A short name for one dataset.

    Attributes:
        dataset_id: The dataset's id (area/source/table).
        description: What the dataset holds, in a line.
    """

    dataset_id: str
    description: str


#: Short name to dataset. Checked against the catalogue on 2026-12-19; the
#: first and last periods given are those the catalogue stated that day.
SHORTCUTS: dict[str, Shortcut] = {
    "insolvencies": Shortcut(
        "Tribunais/Judiciais1Instancia/InsolvenciasDecretadas",
        "Insolvencies declared by first instance courts, by type of person and "
        "economic activity (NACE section), quarterly since 2007",
    ),
    "court-cases": Shortcut(
        "Tribunais/Judiciais1Instancia/MovimentoProcessos",
        "Cases opened, closed and pending in first instance courts, by area "
        "and kind of case, quarterly since 2007",
    ),
    "court-performance": Shortcut(
        "Tribunais/Judiciais1Instancia/IndicadoresDesempenho",
        "Disposition time (days) and clearance rate of first instance courts, "
        "by area and kind of case, quarterly since 2007",
    ),
    "case-durations": Shortcut(
        "Tribunais/Judiciais1Instancia/DuracoesMediasProcessosFindos",
        "Average duration (months) of cases closed in first instance courts, "
        "quarterly since 2007",
    ),
    "payment-orders": Shortcut(
        "Tribunais/Judiciais1Instancia/MovimentoProcedimentosInjuncao",
        "Payment orders (injunções) opened, closed and pending, by object, "
        "quarterly since 1995",
    ),
    "payment-order-durations": Shortcut(
        "Tribunais/Judiciais1Instancia/DuracoesMediasProcedimentosInjuncao",
        "Average duration (months) of closed payment orders, by object, "
        "quarterly since 2010",
    ),
    "civil-cases": Shortcut(
        "Tribunais/Judiciais1Instancia/ProcessosCiveisFindos",
        "Civil cases closed in first instance courts, by kind and object of "
        "the case, since 1993",
    ),
    "labour-cases": Shortcut(
        "Tribunais/Judiciais1Instancia/ProcessosLaboraisFindos",
        "Labour cases closed in first instance courts, by kind of case, since 1993",
    ),
    "defendants": Shortcut(
        "Tribunais/Judiciais1Instancia/ArguidosEmProcessosCrime",
        "Defendants in criminal cases in first instance courts, by crime, since 1994",
    ),
    "convictions": Shortcut(
        "Tribunais/Judiciais1Instancia/CondenadosEmProcessosCrimes",
        "People convicted in first instance courts, by crime, since 1994",
    ),
    "tax-court-cases": Shortcut(
        "Tribunais/AdministrativosFiscais1Instancia/MovimentoProcessos",
        "Cases opened, closed and pending in first instance administrative and "
        "tax courts, yearly since 2015",
    ),
    "crimes": Shortcut(
        "Policias/CriminalidadeRegistada/CrimesRegistadosAutoridadesPoliciais",
        "Crimes recorded by the police, by type of crime, yearly since 1993",
    ),
    "property-registry": Shortcut(
        "RegistoNotariado/RegistoPredial/NumeroActos",
        "Acts of the land registry (registrations, mortgages and their "
        "cancellation), yearly since 1993",
    ),
    "commercial-registry": Shortcut(
        "RegistoNotariado/RegistoComercial/NumeroActos",
        "Acts of the commercial registry, yearly since 1993",
    ),
    "legal-persons": Shortcut(
        "RegistoNotariado/RegistoNacionalPessoasColetivas/EntidadesInscritasEm31Dezembro",
        "Legal persons registered on 31 December (active, dissolved, extinct), "
        "by legal form, yearly since 2009",
    ),
    "court-fees": Shortcut(
        "Tribunais/CustasTribunais/CustasPagas",
        "Court costs paid, by type, yearly since 2004 (EUR)",
    ),
    "court-staff": Shortcut(
        "Tribunais/PessoalServico/PessoalTribunais",
        "Court staff on 31 December, by career and sex, yearly since 1991",
    ),
    "lawyers": Shortcut(
        "OutrasEstatisticas/AdvogadosSolicitadores/AdvogadosInscritos",
        "Lawyers and trainee lawyers registered on 31 December, by sex, yearly "
        "since 2006",
    ),
}

# A dataset id: three names of letters and digits joined by "/".
_ID = re.compile(r"[A-Za-z0-9]+/[A-Za-z0-9]+/[A-Za-z0-9]+")


def resolve(dataset: str) -> str:
    """Turn a short name or a dataset id into a dataset id.

    Args:
        dataset: A short name from :data:`SHORTCUTS` or a dataset id.

    Returns:
        The dataset id, trimmed (a short name's id for a short name).

    Raises:
        ValueError: If the text is empty or neither a short name nor shaped
            like a dataset id (``Area/Source/Table``).
    """
    name = dataset.strip().strip("/")
    if not name:
        msg = "Give a dataset id or a short name (see `justica shortcuts`)."
        raise ValueError(msg)
    if name.lower() in SHORTCUTS:
        return SHORTCUTS[name.lower()].dataset_id
    if not _ID.fullmatch(name):
        msg = (
            f"{dataset!r} is neither a short name (see `justica shortcuts`) nor a "
            "dataset id such as 'Tribunais/Judiciais1Instancia/InsolvenciasDecretadas'."
        )
        raise ValueError(msg)
    return name
